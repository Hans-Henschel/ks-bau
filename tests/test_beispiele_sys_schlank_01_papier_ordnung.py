"""Beispiel-Tests SYS-SCHLANK-01, Etappe E3 (Ablage-Werkzeug), Beispiele 1, 2 und 3.

Geschrieben vor dem Bau (Test-Schreiber, nicht Bauer). Bis E3 gebaut ist, laufen
sie ROT - erwartet. Beispiele 4 (E4), 5 (E1) und 6 (E5a) gehoeren nicht hierher.

Geprueft wird nur ueber oeffentliche Einstiege: `scripts/papier_pfade.py`
(Klassifikation), `scripts/papier_check.py --gate` (CLI im Wegwerf-Repo unter
tmp_path) und `scripts/gate_vorflug.py skelett` (CLI). Das echte Repo bleibt
unberuehrt.

Annahme an E3 (neue Schnittstelle, noch nicht im Plan benannt; der Bauer
liefert sie, oder der Router aendert diese Datei vor dem Bau):
  papier_pfade.plan_pfad(nr, name, datei, marken=()) -> str
    * reine Pfad-Logik wie der Rest des Moduls: kein Datei-IO, legt nichts an;
    * Rueckgabe repo-relativ, POSIX: `<Vorhaben>/<bereich>/<nr>-<name>/<datei>`;
    * `<bereich>`: traegt `marken` (Liste von Ticket-Marken) genau eine Marke
      `projekt:<produkt>`, dann `<produkt>` (bei `ks-bau`: `bau-system`);
      sonst `bau-system`.
  Neue Tiefe (Plan Z.176): genau `<Vorhaben>/<bereich>/<nr>-<name>/<datei>`
  ist eine aktive Vorhaben-Doc (`ist_aktive_papier_doc`, `doc_typ`), jede andere
  Tiefe nicht. Ausnahmen bleiben flach: `<Vorhaben>/RENOVATION_PLAN.md`,
  `<Vorhaben>/RENOVATION_ARCHIV.md`.
  papier_check --gate: ein Manifest-Pfad unter `<Vorhaben>/`, der als Datei
  existiert, aber in keiner gueltigen Tiefe liegt, wird laut genannt (Pfad im
  Text) und endet mit Exit != 0, nicht mit "0 aktive Docs".
  W7-E6: gate_vorflug skelett mit --ticket verlinkt Zeile 1 auf das Ticket.
  Hans-Neu-Abnahme Ticket-Kommentar 7299233409, Chat „ja“ (2026-12-01).
  Die vorherige Fassung liegt unverändert unter <Archiv>/tests/.

Nicht E3, Handpruefung: Beispiel 3, Teil "ins Produkt kommt nur Code,
README.md, ERKLAERUNG.md" (Inhalt des Produkt-Repos). Hier nur der E3-Teil:
Ort des Plans im Bau-System-Repo; der Pfad-Rechner legt keinen Ordner an
("ohne Plan-Papier entsteht kein Ordner").
Nicht geprueft: Plan in `<Vorhaben>/bauplaene/` "nach dem letzten Zug" - der
alte Pfad-Zweig faellt erst in E5e, in E3 gilt er uebergangsweise weiter.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(warum_nicht_leichter="Beispiele/Nachbesserung starten echte Teil-pytest-Kinder (>150 s)", zustaendig="ticket-1397")

WURZEL = Path(__file__).resolve().parents[1]
SCRIPTS = WURZEL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import papier_pfade  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

GATE_VORFLUG = SCRIPTS / "gate_vorflug.py"
ZEITGRENZE_S = 120  # je CLI-Aufruf; haengt einer, soll der Test rot enden, nicht offen bleiben


def _plan_pfad(*args, **kwargs):
    """Annahme an E3: `papier_pfade.plan_pfad` (siehe Kopf)."""
    assert hasattr(papier_pfade, "plan_pfad"), (
        "E3 liefert papier_pfade.plan_pfad(nr, name, datei, marken=()) noch nicht")
    return papier_pfade.plan_pfad(*args, **kwargs)


# ---------------------------------------------------------------------------
# Wegwerf-Repo fuer papier_check --gate
# ---------------------------------------------------------------------------

@pytest.fixture
def wegwerf_repo(tmp_path):
    """Kopie der Werkzeuge + leere Vorhaben-Welt unter tmp_path (eigenes git-Repo,
    weil `wurzeln.py` beim Import den Hauptordner per git bestimmt)."""
    repo = tmp_path / "repo"
    shutil.copytree(
        SCRIPTS, repo / "scripts",
        ignore=shutil.ignore_patterns("__pycache__", "_archive", "bench", "bench_data"))
    for py in WURZEL.glob("*.py"):  # bauplan_lookup.py u. a. liegen in der Wurzel
        shutil.copy2(py, repo / py.name)
    (repo / "agents").mkdir()  # Marker der Repo-Wurzel (code_root)
    (repo / _ort_wurzeln.REL_VORHABEN).mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, timeout=ZEITGRENZE_S)
    return repo


def _datei(repo, rel, text="# Plan\n"):
    pfad = repo / rel
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf-8", newline="\n")
    return pfad


def _gate(repo, *dateien):
    cmd = [sys.executable, str(repo / "scripts" / "papier_check.py"), "--gate"]
    if dateien:
        cmd += ["--files", *dateien]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env,
                       timeout=ZEITGRENZE_S)
    return p.returncode, p.stdout + p.stderr


# ---------------------------------------------------------------------------
# Beispiel 1 - Plan eines neuen Bau-System-Tickets: neue Tiefe, Pruefer finden ihn
# ---------------------------------------------------------------------------

def test_b1_plan_pfad_bau_system_neue_tiefe():
    """B1: Ticket #1500 fuers Bau-System (keine Projekt-Marke) -> Plan unter
    `<Vorhaben>/bau-system/1500-<name>/`."""
    pfad = _plan_pfad(1500, "probe", "BAUPLAN_SYS-PROBE-01_Probe.md", marken=["bug"])
    assert pfad == (_REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_SYS-PROBE-01_Probe.md")


def test_b1_neue_tiefe_ist_aktive_doc_und_bauplan():
    """B1: die Pruefer (Klassifikation `papier_pfade`) finden den Plan in neuer Tiefe
    und lesen ihn als Bauplan; Konzept und Memo gleichermassen."""
    pfad = _plan_pfad(1500, "probe", "BAUPLAN_SYS-PROBE-01_Probe.md")
    assert papier_pfade.ist_aktive_papier_doc(pfad)
    assert papier_pfade.doc_typ(pfad) == "bauplan"
    assert papier_pfade.ist_papier_bauplan(pfad)
    for datei, typ in (("KONZEPT_SYS-PROBE-01.md", "konzept"),
                       ("MEMO_SYS-PROBE-01_Notiz.md", "memo")):
        rel = _plan_pfad(1500, "probe", datei)
        assert papier_pfade.ist_aktive_papier_doc(rel), rel
        assert papier_pfade.doc_typ(rel) == typ, rel


@pytest.mark.parametrize("rel", [
    # Tiefe genau `<bereich>/<nr>-<name>/<datei>` (Plan Z.176); alles andere nicht.
    _REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_X.md",            # richtig
])
def test_b1_tiefe_genau_positiv(rel):
    assert papier_pfade.ist_aktive_papier_doc(rel)


@pytest.mark.parametrize("rel", [
    _REL_VORHABEN + "/bau-system/BAUPLAN_X.md",                        # Ticket-Ordner fehlt
    _REL_VORHABEN + "/bau-system/1500-probe/unter/BAUPLAN_X.md",       # eine Ebene zu tief
    _REL_VORHABEN + "/bau-system/probe/BAUPLAN_X.md",                  # Ordner ohne Ticket-Nummer
    _REL_VORHABEN + "/bau-system/1500-probe/_BAUPLAN_X.md",            # `_`-Praefix bleibt nicht aktiv
    _REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_X.txt",            # keine .md
])
def test_b1_tiefe_genau_negativ(rel):
    """Gegenprobe zu `positiv`: nur die genaue Tiefe zaehlt. Zusammen mit `positiv`
    rot (heute ist auch die genaue Tiefe nicht aktiv)."""
    assert not papier_pfade.ist_aktive_papier_doc(rel)
    # Nicht still verschluckt: im selben Test muss die richtige Tiefe aktiv sein,
    # sonst waere "nicht aktiv" hier kein Beleg fuer eine genaue Tiefen-Regel.
    assert papier_pfade.ist_aktive_papier_doc(
        _REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_X.md")


def test_b1_ausnahmen_bleiben_flach_aktiv():
    """B1/Plan Z.176: die zwei Uebersichts-Anker liegen weiter flach und sind aktiv,
    neben der neuen Tiefe (nicht stattdessen)."""
    assert papier_pfade.ist_aktive_papier_doc(_REL_VORHABEN + "/RENOVATION_PLAN.md")
    assert papier_pfade.ist_aktive_papier_doc(_REL_VORHABEN + "/RENOVATION_ARCHIV.md")
    assert papier_pfade.ist_aktive_papier_doc(
        _REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_X.md")


@pytest.mark.parametrize("bereich", ["bau-system", "po"])
def test_b1_gate_findet_plan_in_neuer_tiefe(wegwerf_repo, bereich):
    """B1: `papier_check --gate` (CLI, Wegwerf-Repo) findet den Plan in neuer Tiefe.
    Heute: "OK - 0 aktive Docs geprueft" (die Blind-Stelle der Plan-Tabelle)."""
    rel = (_REL_VORHABEN + "/%s/1500-probe/BAUPLAN_SYS-PROBE-01_Probe.md") % bereich
    _datei(wegwerf_repo, rel)
    _rc, text = _gate(wegwerf_repo, rel)
    assert "0 aktive Docs" not in text, text
    assert re.search(r"\b1 aktive Docs", text), text


def test_b1_gate_vollscan_findet_plan_in_neuer_tiefe(wegwerf_repo):
    """B1: auch der Vollscan sieht ihn - kein 0-Doc-Alarm (Exit 1) und nicht
    "0 aktive Docs"."""
    _datei(wegwerf_repo, _REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_SYS-PROBE-01_Probe.md")
    rc, text = _gate(wegwerf_repo)
    assert "0-Doc-Alarm" not in text, text
    assert "0 aktive Docs" not in text, text
    assert rc != 1, text


def test_b1_skelett_ruecklink_in_neuer_tiefe_zeigt_auf_uebersicht(tmp_path):
    """W7-E6/P1: Zeile 1 des --ticket-Gerüsts ist der echte Ticket-Link.

    Hans-Neu-Abnahme Ticket-Kommentar 7299233409, Chat „ja“ (2026-12-01).
    V1: Die bestehende Beispiel-Abnahme fährt bewusst weiterhin die echte CLI.
    """
    ordner = tmp_path / _ort_wurzeln.REL_VORHABEN / "bau-system" / "1500-probe"
    ziel = ordner / "BAUPLAN_probe.md"
    p = subprocess.run(
        [sys.executable, str(GATE_VORFLUG), "--repo-root", str(tmp_path), "skelett",
         "--doc-typ", "hauptplan", "--ticket", "1500", "--name", "probe", "--marken-json", "[]"],
        cwd=str(tmp_path), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=ZEITGRENZE_S, stdin=subprocess.DEVNULL,
        **verborgen_kwargs())
    assert p.returncode == 0, p.stdout + p.stderr
    text = ziel.read_text(encoding="utf-8")
    assert text.splitlines()[0] == (
        "> ⬆ **Übersicht:** [Ticket #1500](https://github.com/Hans-Henschel/kalter-stern/issues/1500)")
    assert "**Ticket:** #1500" in text


# ---------------------------------------------------------------------------
# Beispiel 2 - unbekannte Tiefe: laut mit Datei, nie "0 aktive Docs, gruen"
# ---------------------------------------------------------------------------

UNBEKANNT = _REL_VORHABEN + "/bau-system/1500-probe/zu/tief/BAUPLAN_SYS-PROBE-01_Probe.md"


def test_b2_gate_meldet_unbekannte_tiefe_laut_mit_datei(wegwerf_repo):
    """B2: ein Plan in unbekannter Tiefe im Manifest -> `--gate` nennt den Pfad und
    endet nicht gruen. Heute: stiller Skip, Exit 0, "OK - 0 aktive Docs"."""
    _datei(wegwerf_repo, UNBEKANNT)
    rc, text = _gate(wegwerf_repo, UNBEKANNT)
    assert UNBEKANNT in text.replace("\\", "/"), text
    assert rc != 0, text
    assert "OK — 0 aktive Docs" not in text, text


def test_b2_gate_vollscan_meldet_unbekannte_tiefe_mit_datei(wegwerf_repo):
    """B2: im Vollscan nennt `--gate` die Datei in unbekannter Tiefe, auch wenn
    daneben ein gueltiger Plan liegt (sonst ginge sie in dessen Treffer unter)."""
    _datei(wegwerf_repo, _REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_SYS-PROBE-01_Probe.md")
    _datei(wegwerf_repo, UNBEKANNT)
    rc, text = _gate(wegwerf_repo)
    assert UNBEKANNT in text.replace("\\", "/"), text
    assert rc != 0, text


def test_b2_gate_gueltiger_plan_neben_unbekanntem_bleibt_gefunden(wegwerf_repo):
    """B2: die laute Meldung ersetzt den gueltigen Treffer nicht: im Manifest mit
    beiden Pfaden zaehlt der Lauf 1 aktive Doc und nennt zusaetzlich die unbekannte."""
    gut = _REL_VORHABEN + "/bau-system/1500-probe/BAUPLAN_SYS-PROBE-01_Probe.md"
    _datei(wegwerf_repo, gut)
    _datei(wegwerf_repo, UNBEKANNT)
    rc, text = _gate(wegwerf_repo, gut, UNBEKANNT)
    assert re.search(r"\b1 aktive Docs", text), text
    assert UNBEKANNT in text.replace("\\", "/"), text
    assert rc != 0, text


# ---------------------------------------------------------------------------
# Beispiel 3 - fremdes Projekt: Bereich ueber die Marke projekt:<name>
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("marke, bereich", [("projekt:po", "po"), ("projekt:hmdi", "hmdi")])
def test_b3_marke_waehlt_bereich(marke, bereich):
    """B3: Marke `projekt:<name>` -> Plan unter `<Vorhaben>/<produkt>/<nr>-<name>/`,
    unabhaengig von weiteren Marken und deren Reihenfolge."""
    soll = (_REL_VORHABEN + "/%s/1501-fremd/BAUPLAN_PO-PROBE-01.md") % bereich
    assert _plan_pfad(1501, "fremd", "BAUPLAN_PO-PROBE-01.md", marken=[marke]) == soll
    assert _plan_pfad(1501, "fremd", "BAUPLAN_PO-PROBE-01.md",
                      marken=["wartet-auf-hans", marke, "grund:aktivierung"]) == soll
    assert papier_pfade.ist_aktive_papier_doc(soll)
    assert papier_pfade.doc_typ(soll) == "bauplan"


def test_b3_ohne_projekt_marke_bleibt_bau_system():
    """B3 Gegenprobe: ohne `projekt:`-Marke (auch mit fremden Marken, die nur so
    aehnlich beginnen) waehlt das Werkzeug `bau-system`."""
    for marken in ([], ["bug"], ["grund:aktivierung", "wartet-auf-hans"]):
        assert _plan_pfad(1501, "x", "BAUPLAN_X.md", marken=marken).startswith(
            _REL_VORHABEN + "/bau-system/1501-x/"), marken


def test_b3_plan_liegt_im_bau_system_repo_nicht_im_produkt():
    """B3 (E3-Teil): der Plan eines fremden Projekts liegt im Bau-System-Repo unter
    `<Vorhaben>/`, nie in einem Produkt-Ordner oder unter `plan/`. Was ins
    Produkt-Repo kommt (Code, README.md, ERKLAERUNG.md), ist nicht E3: Handpruefung."""
    pfad = _plan_pfad(1501, "fremd", "BAUPLAN_X.md", marken=["projekt:po"])
    assert pfad.startswith(_REL_VORHABEN + "/po/1501-fremd/")
    assert not os.path.isabs(pfad)
    assert "plan/" not in pfad.replace(_REL_VORHABEN + "/", "")


def test_b3_pfad_rechnen_legt_keinen_ordner_an(tmp_path, monkeypatch):
    """B3: "ohne Plan-Papier entsteht kein Ordner" - das Pfad-Modul rechnet nur
    (Vertrag: kein Datei-IO); nach dem Aufruf gibt es weder Ordner noch Datei."""
    monkeypatch.chdir(tmp_path)
    pfad = _plan_pfad(1501, "fremd", "BAUPLAN_X.md", marken=["projekt:po"])
    assert not (tmp_path / "docs").exists()
    assert not (tmp_path / pfad).exists()
    assert list(tmp_path.iterdir()) == []
