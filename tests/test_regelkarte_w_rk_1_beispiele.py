#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Abgenommene Beispiele der Regel-Kopf-Pruefung (Welle W-RK-1).

Quelle: die drei Beispiele aus dem Auftrag, von Hans abgenommen; nicht zu aendern.
Beispiel 2 ist absichtlich ROT, solange das Pruefen der Pflichtfelder noch nicht
gebaut ist. Beispiel 1 und 3 pruefen Verhalten, das heute schon gilt.

Alles laeuft in einem tmp-Baum mit monkeypatch auf regeln_index.REGELN und
regeln_index.INDEX. Echte Dateien in regeln/ werden weder gelesen noch geschrieben.

Lauffaehig via:  python -m pytest tests/test_regelkarte_w_rk_1_beispiele.py -q
"""
import re
import sys
from pathlib import Path

import yaml

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "scripts"))

import regeln_index as ri  # noqa: E402

PROBE = "probe_kopf_vollstaendig.md"

KOPF_VOLLSTAENDIG = (
    "---\n"
    "name: Probe-Regel\n"
    "description: Probe fuer den Kopf-Test.\n"
    "lagen:\n"
    "  - Testlage\n"
    "bindung: P2\n"
    'maschinell gepr\u00fcft: ""\n'
    "---\n"
    "\n"
    "## Regel\n"
    "\n"
    "Ganz normaler Inhalt.\n"
)
KOPF_OHNE_MASCHINELL = (
    "---\n"
    "name: Probe-Regel\n"
    "description: Probe fuer den Kopf-Test.\n"
    "lagen:\n"
    "  - Testlage\n"
    "bindung: P2\n"
    "---\n"
    "\n"
    "## Regel\n"
    "\n"
    "Ganz normaler Inhalt.\n"
)


def _aufbau(tmp_path, monkeypatch, inhalt):
    """Tmp-Regel-Ordner mit Probe-Datei und Index, der die Probe-Datei verlinkt.

    Der Index-Eintrag haelt die Luecke "Datei ohne Index-Zeile" leer, damit nur
    der Kopf-Befund des jeweiligen Beispiels die Ausgabe bestimmt.
    Seit W-RK-5 E3 ist eine flache Regel ein Ort-Befund; die Beispiele hier
    pruefen nur die Kopf-Form, darum erlaubt die Hilfe den flachen Ort.
    """
    regeln = tmp_path / "regeln"
    regeln.mkdir()
    datei = regeln / PROBE
    datei.write_bytes(inhalt.encode("utf-8"))
    index = regeln / "MEMORY.md"
    index.write_text(
        "# Gedaechtnis-Index\n\n- [Probe](%s) \u2014 Probe-Eintrag.\n" % PROBE,
        encoding="utf-8")
    monkeypatch.setattr(ri, "REGELN", regeln)
    monkeypatch.setattr(ri, "INDEX", index)
    monkeypatch.setattr(ri, "FLACH_ERLAUBT", True)
    return datei


def test_beispiel_1_vollstaendiger_kopf_meldet_nichts(tmp_path, monkeypatch, capsys):
    _aufbau(tmp_path, monkeypatch, KOPF_VOLLSTAENDIG)
    code = ri.main(["check"])
    ausgabe = capsys.readouterr().out
    assert code == 0
    assert PROBE not in ausgabe


def test_beispiel_2_fehlendes_feld_maschinell_geprueft_ist_befund(
        tmp_path, monkeypatch, capsys):
    datei = _aufbau(tmp_path, monkeypatch, KOPF_OHNE_MASCHINELL)
    vorher = datei.read_bytes()
    code = ri.main(["check"])
    ausgabe = capsys.readouterr().out
    assert datei.read_bytes() == vorher
    assert code == 1
    assert PROBE in ausgabe
    assert "maschinell gepr\u00fcft" in ausgabe
    assert "befund" in ausgabe.lower()


def test_beispiel_3_kopf_fuer_agent_skills_leser_lesbar(tmp_path, monkeypatch):
    datei = _aufbau(tmp_path, monkeypatch, KOPF_VOLLSTAENDIG)
    text = datei.read_text(encoding="utf-8")
    block = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.S).group(1)
    kopf = yaml.safe_load(block)
    # Name und Beschreibung wie gewohnt auf oberster Ebene
    assert kopf["name"] == "Probe-Regel"
    assert kopf["description"] == "Probe fuer den Kopf-Test."
    # Zusatz-Felder sind vorhanden und stoeren den Leser nicht
    assert kopf["lagen"] == ["Testlage"]
    assert kopf["bindung"] == "P2"
    assert kopf["maschinell gepr\u00fcft"] == ""
    # Das bestehende Kopf-Lesen von regeln_index liefert dieselben Werte
    assert ri._kopf(text) == ("Probe-Regel", "Probe fuer den Kopf-Test.")
