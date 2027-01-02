"""Abnahme-Beispiele der Welle W-A, Orts-Liste (Ticket #5427).

Vor dem Bau geschrieben; Grundlage sind nur die zwei Beispiel-Saetze und die Schnittstellen im Bauplan.
`orte` wird erst im Test importiert, damit sich die Datei auch ohne das Modul sammeln laesst.
Nur tmp_path: nichts auf einem Laufwerk wird angelegt. Hilfen nach `tests/test_ks_ort_abgleich.py`.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.start_hilfe import verborgen_kwargs
from scripts import ks_ort_abgleich as oa

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Das Umzugs-Programm laeuft als echter Kindprozess; ein Aufruf im Prozess belegte die Vorgabe ohne --ziel nicht",
    zustaendig="ticket-5427",
)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(oa.__file__)))
SKRIPT = os.path.join(REPO, "scripts", "ks_ort_abgleich.py")
VORLAGEN = os.path.join(REPO, "tests", "fixtures", "worker_vorlagen")


@pytest.fixture
def ohne_uebersteuerung(monkeypatch):
    """`KS_ORT_<ZWECK>` uebersteuert die Liste; die Umgebung der Sitzung darf das Ergebnis nicht faerben."""
    for name in list(os.environ):
        if name.upper().startswith("KS_ORT_"):
            monkeypatch.delenv(name)


def _vorlagen_repo(tmp_path):
    r = tmp_path / "repo"
    (r / "docs" / "worker").mkdir(parents=True)
    for f in os.listdir(os.path.join(VORLAGEN, "docs", "worker")):
        if f.endswith(".task.xml") or f == "zeitplan.json":
            shutil.copy(os.path.join(VORLAGEN, "docs", "worker", f), r / "docs" / "worker" / f)
    (r / "tools" / "monitoring" / "prometheus").mkdir(parents=True)
    shutil.copy(os.path.join(REPO, oa.PROM_REGELN_REL), r / "tools" / "monitoring" / "prometheus" / "ks_gruppen.rules.yml")
    (r / "scripts").mkdir()
    shutil.copy(os.path.join(REPO, "scripts", "codex_haken_einrichten.py"), r / "scripts" / "codex_haken_einrichten.py")
    shutil.copy(os.path.join(REPO, "utils.py"), r / "utils.py")
    return r


def _gleich(a, b):
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


def _bestand(wurzel):
    """Jede Datei unter `wurzel` mit Inhalt."""
    return {p: p.read_bytes() for p in Path(wurzel).rglob("*") if p.is_file()}


def _pruefe_bestand(vorher, nachher, sicherung):
    geaendert = sorted(str(p) for p in vorher if nachher.get(p) != vorher[p])
    assert not geaendert, "Vorhandene Dateien geaendert oder weg: %s" % geaendert
    neu = set(nachher) - set(vorher)
    assert neu, "Keine neue Datei"
    daneben = sorted(str(p) for p in neu if sicherung not in p.parents)
    assert not daneben, "Neue Dateien ausserhalb von %s: %s" % (sicherung, daneben)


def test_beispiel_1_orte_liste(tmp_path, monkeypatch, ohne_uebersteuerung):
    """Gegeben die Liste: ein Ordner fuer Messdateien; oben neu = nicht vorgesehen, tief im Projekt = frei."""
    from scripts import orte

    ort = tmp_path / "ort"
    (ort / "Bau_System").mkdir(parents=True)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))

    mess = orte.zweck_ordner("mess", ort=str(ort), anlegen=False)
    assert isinstance(mess, str)
    assert _gleich(mess, ort / "Bau_System.messung")

    # "D:" ist hier die Wurzel des Laufwerks, auf dem tmp_path liegt: Eine Zone ohne Laufwerk wird
    # uebersprungen, ein fest verdrahtetes D:/ waere auf einem Rechner ohne D: nicht pruefbar.
    laufwerk = Path(tmp_path.anchor)
    datei = tmp_path / "liste" / "orte.json"
    datei.parent.mkdir()
    datei.write_text(json.dumps({
        "version": 1,
        "zwecke": {"mess": "<Ort>/Bau_System.messung"},
        "zonen": [{"pfad": laufwerk.as_posix(),
                   "eintraege": [{"name": "00_AI_Projekte", "grund": "Projekte"}]}],
    }), encoding="utf-8")
    liste = orte.laden(str(datei))

    oben = orte.beurteile(str(laufwerk / "neu_5427_nicht_gelistet"), liste=liste)
    assert oben is not None and not oben["gelistet"]
    tief = laufwerk / "00_AI_Projekte" / "projekt" / "src" / "teil" / "neu_5427"
    assert orte.beurteile(str(tief), liste=liste) is None


def test_beispiel_2_umzug_ohne_ziel(tmp_path, monkeypatch, ohne_uebersteuerung):
    """Frischer Ort, kein --ziel: Dateien im Sicherungs-Ordner, oben kein nicht gelisteter Eintrag."""
    ort = tmp_path / "ort"
    (ort / "Bau_System").mkdir(parents=True)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    repo = _vorlagen_repo(tmp_path)
    codex = tmp_path / "codex_hooks.json"
    codex.write_text('{"hooks": {}}', encoding="utf-8")
    vorher = set(os.listdir(ort))
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    dateien_vorher = _bestand(tmp_path)

    args = ["erzeugen", "--ort", ort, "--repo", repo, "--codex-datei", codex, "--alt-ort", tmp_path / "alt",
            "--ks-bau-url", tmp_path / "ks-bau.git", "--json"]
    p = subprocess.run([sys.executable, SKRIPT, *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    dateien_nachher = _bestand(tmp_path)

    sicherung = ort / "_sicherung"
    ziel = Path(json.loads(p.stdout)["ziel"])
    assert any(_gleich(eltern, sicherung) for eltern in (ziel, *ziel.parents)), "Ziel ausserhalb von _sicherung: %s" % ziel
    assert (ziel / "handgriffe.md").is_file()
    _pruefe_bestand(dateien_vorher, dateien_nachher, sicherung)

    from scripts import orte

    neu = set(os.listdir(ort)) - vorher
    assert neu
    for name in sorted(neu):
        urteil = orte.beurteile(str(ort / name))
        assert urteil is not None and urteil["gelistet"], (name, urteil)
