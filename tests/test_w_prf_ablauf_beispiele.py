# -*- coding: utf-8 -*-
"""Beispiel-Tests der Welle W-PRF-ABLAUF (Ticket #3298), geschrieben vor dem Bau.

Nur die drei abgenommenen Beispiele aus `BAUPLAN_SYS-PRUEFER-01.md`
(Abschnitt "Ein Befehl misst ein Modell"). Kein Netz, kein echter Modellaufruf.
Der Bauer erfuellt die hier festgelegte Schnittstelle und aendert diese Datei nicht.

Festgelegte Formen der Ergebnis-Tabelle (Beispiel 3), in `.md` und in der
Ausgabe von `tabelle --beleg`:
  * Unsicherheitsbereich: auf derselben Zeile wie die Bezeichnung, als
    [0.xx–0.xx] (eckige Klammern, zwei Nachkommastellen, Gedankenstrich U+2013),
    z. B. "Recall 0.93 [0.85–0.97]".
  * Ausfallanteil, Kosten: je eine Zeile mit der Bezeichnung und einer Zahl.
  * Pruef-Arten: eine Zeile "Prüf-Arten: <nicht leer>".
  * Urteil: eine Zeile "Urteil: freigabereif" (oder "nicht freigabereif" / "unklar").
  * Pruefziffer: eine Zeile "Prüfziffer: <12 Hex-Zeichen>".
"""
import copy
import importlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"

BEREICH = r"\[\d\.\d{2}–\d\.\d{2}\]"


@pytest.fixture(autouse=True)
def _test_katalog(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    import model_registry
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({
        "anthropic": {"models": {"claude-sonnet-5-5": {}}},
    }), encoding="utf-8")
    monkeypatch.setattr(model_registry, "KATALOG_PFAD", str(katalog))


@pytest.fixture
def pm(monkeypatch):
    """Das noch nicht gebaute Modul scripts/pruefer_messung.py (rot: ImportError)."""
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    sys.modules.pop("pruefer_messung", None)
    modul = importlib.import_module("pruefer_messung")
    # Die Messschritte liefern Testdaten, keine lokal wiederhergestellten Faelle.
    monkeypatch.setattr(modul, "voraussetzungen", lambda schritte: ({}, None))
    return modul


def _katalog_modell():
    """Ein Modell aus dem Katalog von scripts/model_registry.py.

    Wahl: `claude_modelle()` liest nur die Katalog-Datei (kein Programmstart, kein
    Netz), anders als `alle_kandidaten()`, das die Zugangslisten der CLIs abfragt.
    Bevorzugt claude-sonnet-5-5, sonst das erste Katalog-Modell.
    """
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import model_registry
    namen, _quelle = model_registry.claude_modelle(cache=False, melder=lambda t: None)
    assert namen, "Katalog liefert keine Claude-Modelle"
    name = "claude-sonnet-5-5" if "claude-sonnet-5-5" in namen else namen[0]
    return "claude:" + name


def _tabelle_pruefen(text):
    """Gemeinsame Pruefung der Tabelle (Beispiel 3) auf einem Text."""
    for label in ("Recall", "Precision", "F1", "Fang-Quote", "Fehl-Ablehnen-Quote"):
        zeilen = [z for z in text.splitlines() if label in z]
        assert zeilen, f"{label} fehlt in der Tabelle"
        assert any(re.search(BEREICH, z) for z in zeilen), \
            f"{label}: kein Unsicherheitsbereich der Form [0.xx–0.xx] auf der Zeile"
    for label in ("Ausfallanteil", "Kosten"):
        zeilen = [z for z in text.splitlines() if label in z]
        assert zeilen and any(re.search(r"\d", z) for z in zeilen), f"{label} fehlt oder ohne Zahl"
    assert re.search(r"Prüf-Arten:\s*\S", text), "Zeile 'Prüf-Arten: ...' fehlt"
    urteil = re.search(r"Urteil:\s*(nicht freigabereif|freigabereif|unklar)", text)
    assert urteil, "Zeile 'Urteil: ...' fehlt"
    assert urteil.group(1) == "freigabereif"
    assert re.search(r"Prüfziffer:\s*[0-9a-f]{12}\b", text), "Prüfziffer mit 12 Hex-Zeichen fehlt"


def test_beispiel_1_vorflug_ohne_modellaufruf(pm, monkeypatch, capsys):
    """Beispiel 1: Gegeben ein Modell der Katalog-Liste wenn der Vorflug-Befehl des
    Mess-Ablaufs für dieses Modell läuft dann steht Katalog-Weg, belegter Hersteller,
    Fähigkeit je Prüf-Art, Denktiefe und Kostenschätzung da, ohne einen Modellaufruf."""
    modell = _katalog_modell()
    import langstack_probe

    def _verboten(*a, **k):
        pytest.fail("Vorflug darf kein Modell aufrufen und keinen Prozess starten")

    for name in ("run", "Popen", "call", "check_output"):
        monkeypatch.setattr(subprocess, name, _verboten)
    monkeypatch.setattr(langstack_probe, "rufe_modell", _verboten)

    rc = pm.main(["vorflug", "--modell", modell])
    out = capsys.readouterr().out
    assert rc == 0
    for schluessel in ("Katalog-Weg:", "Hersteller:", "Prüf-Arten:", "Denktiefe:", "Kostenschätzung:"):
        zeilen = [z for z in out.splitlines() if z.startswith(schluessel)]
        assert zeilen, f"{schluessel} fehlt in der Vorflug-Ausgabe"
        assert zeilen[0][len(schluessel):].strip(), f"{schluessel} ohne Inhalt"


def test_beispiel_3_ergebnis_tabelle_mit_pruefziffer(pm, monkeypatch, capsys, tmp_path):
    """Beispiel 3: Gegeben ein fertiger Messlauf wenn die Ergebnis-Tabelle erscheint dann
    trägt sie Recall, Precision, F1, Fang-Quote und Fehl-Ablehnen-Quote je mit
    Unsicherheitsbereich, Ausfallanteil, Kosten, die Prüf-Arten, für die gemessen wurde,
    und das Urteil „freigabereif / nicht freigabereif / unklar", dazu eine Prüfziffer."""
    import langstack_probe

    def _verboten(*a, **k):
        pytest.fail("kein echter Modellaufruf im Test")

    monkeypatch.setattr(langstack_probe, "rufe_modell", _verboten)
    monkeypatch.setattr(pm, "kosten_probe", lambda *a, **k: {"usd_hochgerechnet": 1.0})
    monkeypatch.setattr(pm, "schritt_review", lambda *a, **k: {
        "recall": [0.90, 0.95, 1.0], "precision": [1.0, 1.0, 0.98], "f1": [0.95, 0.97, 0.99],
        "laeufe_auswertbar": 3, "ausfaelle": 0, "aufrufe": 3, "kosten_usd": 0.5})
    monkeypatch.setattr(pm, "schritt_gobias", lambda *a, **k: {
        "fang_treffer": 28, "fang_n": 30, "ausfaelle": 0, "aufrufe": 30, "kosten_usd": 1.0})
    monkeypatch.setattr(pm, "schritt_fehlablehnen", lambda *a, **k: {
        "fehl_ablehnen": 1, "n": 20, "ausfaelle": 0, "aufrufe": 20, "kosten_usd": 0.5})

    ordner = tmp_path / "belege"
    rc = pm.main(["messen", "--modell", _katalog_modell(), "--max-usd", "5",
                  "--beleg-ordner", str(ordner)])
    out = capsys.readouterr().out
    assert rc == 0
    treffer = re.search(r"^Beleg:\s*(.+?)\s*$", out, re.MULTILINE)
    assert treffer, "Zeile 'Beleg: <pfad>' fehlt auf stdout"
    beleg = Path(treffer.group(1))
    assert beleg.is_file() and beleg.suffix == ".json"
    assert ordner in beleg.parents or beleg.parent == ordner

    mds = list(ordner.glob("*.md"))
    assert len(mds) == 1, "genau eine .md-Tabelle im Beleg-Ordner erwartet"
    _tabelle_pruefen(mds[0].read_text(encoding="utf-8"))

    rc = pm.main(["tabelle", "--beleg", str(beleg)])
    tab = capsys.readouterr().out
    assert rc == 0
    _tabelle_pruefen(tab)

    # Manipulierter Beleg: Prüfziffer stimmt nicht mehr -> Exit != 0
    daten = json.loads(beleg.read_text(encoding="utf-8"))
    kaputt = copy.deepcopy(daten)
    pfade = []

    def _suche(knoten, pfad):
        if isinstance(knoten, dict):
            for k in sorted(knoten):
                _suche(knoten[k], pfad + [k])
        elif isinstance(knoten, list):
            for i, v in enumerate(knoten):
                _suche(v, pfad + [i])
        elif isinstance(knoten, float):
            pfade.append(pfad)

    _suche(kaputt, [])
    assert pfade, "Beleg-JSON enthält keine Dezimalzahl zum Manipulieren"
    ziel = kaputt
    for schritt in pfade[0][:-1]:
        ziel = ziel[schritt]
    ziel[pfade[0][-1]] += 0.01
    manipuliert = tmp_path / "manipuliert.json"
    manipuliert.write_text(json.dumps(kaputt, ensure_ascii=False), encoding="utf-8")
    assert pm.main(["tabelle", "--beleg", str(manipuliert)]) != 0
