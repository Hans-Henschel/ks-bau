#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer scripts/einordnung.py — Einordnungs-Kern (Ticket #1307, W-RG-2; seit RB-E10 #2916 drei Muster).

Geprueft wird Verhalten laut Vertrag (Plan W-RG-4 und BAUPLAN_SYS-DECISION-LAYER-01_RB.md), keine Implementierung.
Die frueheren Ticket-Regel-Tests liegen wortgleich in
der Skript-Archiv-Akte decision_layer_rueckbau_2916, entfernte_testfaelle.md.

Vertrag in Kurzform:
  lade_regeln(pfad=None) -> list[dict]     (Standard scripts/einordnung_regeln.json)
  urteile(lage, regeln) -> dict            (urteil, treffer, unklar, unklar_regeln, fehler, regelstand)
  protokolliere(lage, ergebnis, pfad)      (haengt eine JSON-Zeile an)
  Rangfolge anhalten > hans_jetzt > hans_gesammelt > weiter; kein Treffer -> weiter.

Lauffaehig:  python -m pytest tests/test_einordnung.py -q
"""
from __future__ import annotations

import json
import os
import re
import sys

import pytest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "scripts"))

import einordnung  # noqa: E402

DREI_IDS = ["loeschen", "kern_regel_pfad", "ziel_karte_feld"]


def _werkzeug_lage(**kw):
    lage = {"aktionsart": "werkzeug", "werkzeug": "Edit", "pfade": [],
            "loescht": [], "ziel_karte_aenderung": False, "lesefehler": None}
    lage.update(kw)
    return lage


def _zusatz(rid, urteil):
    return {"id": rid, "aktionsarten": ["werkzeug"], "bedingung": {"art": "feld_gesetzt", "feld": "loescht"},
            "urteil": urteil, "bei_unklar": urteil}


# ---------------------------------------------------------------- Regel-Datei und Muster

def test_die_drei_regeln_vorhanden():
    assert [r["id"] for r in einordnung.lade_regeln()] == DREI_IDS


def test_regel_loeschen():
    for wert in (["datei.py"], None):
        erg = einordnung.urteile(_werkzeug_lage(loescht=wert), einordnung.lade_regeln())
        assert erg["urteil"] == "hans_jetzt"
        assert erg["treffer"] == ["loeschen"]
        assert erg["unklar"] is (wert is None)
    assert einordnung.urteile(_werkzeug_lage(), einordnung.lade_regeln())["urteil"] == "weiter"


def test_regel_kern_regel_pfad():
    for pfad in ("AGENTS.md", ".CLAUDE\\test.md", ".claude/x", ".opencode/x",
                 ".codex/x", ".pi/x", "scripts/hooks/x"):
        erg = einordnung.urteile(_werkzeug_lage(pfade=[pfad]), einordnung.lade_regeln())
        assert erg["urteil"] == "hans_jetzt"
        assert erg["treffer"] == ["kern_regel_pfad"]
    n21 = "regeln/bei-regel-kern-und-memory-pflege/regel_regelhaltung_hinterfragen_halt4_2026-11-15_ticket-1978.md"
    erg = einordnung.urteile(_werkzeug_lage(pfade=[n21]), einordnung.lade_regeln())
    assert erg["urteil"] == "hans_jetzt"
    assert erg["treffer"] == ["kern_regel_pfad"]
    for pfad in ("regeln/x.md", "AGENTS.md.bak", ".claude-and-more/x"):
        assert einordnung.urteile(_werkzeug_lage(pfade=[pfad]), einordnung.lade_regeln())["urteil"] == "weiter"


def test_regel_ziel_karte_feld():
    for wert in (True, None):
        erg = einordnung.urteile(_werkzeug_lage(ziel_karte_aenderung=wert), einordnung.lade_regeln())
        assert erg["urteil"] == "hans_jetzt"
        assert erg["treffer"] == ["ziel_karte_feld"]
        assert erg["unklar"] is (wert is None)


# ---------------------------------------------------------------- Kern-Mechanik

def test_beispiel_6_kaputte_regel_anhalten():
    kaputt = {"id": "kaputt_test", "aktionsarten": ["werkzeug"], "bedingung": {"art": "gibt_es_nicht_xyz"},
              "urteil": "hans_jetzt", "bei_unklar": None, "quelle": "AGENTS.md",
              "beispiel": "test_beispiel_6_kaputte_regel_anhalten"}
    regeln = einordnung.lade_regeln() + [kaputt]
    erg = einordnung.urteile(_werkzeug_lage(), regeln)
    assert erg["urteil"] == "anhalten"
    assert any(f.get("regel") == "kaputt_test" for f in erg["fehler"])


def test_rangfolge_strengeres_urteil_gewinnt():
    regeln = [_zusatz("zusatz_gesammelt", "hans_gesammelt")] + einordnung.lade_regeln()
    erg = einordnung.urteile(_werkzeug_lage(loescht=["a.py"]), regeln)
    assert erg["treffer"] == ["zusatz_gesammelt", "loeschen"]
    assert erg["urteil"] == "hans_jetzt"


def test_rangfolge_anhalten_vor_hans_jetzt():
    regeln = einordnung.lade_regeln() + [_zusatz("zusatz_anhalten", "anhalten")]
    erg = einordnung.urteile(_werkzeug_lage(loescht=["a.py"]), regeln)
    assert erg["treffer"] == ["loeschen", "zusatz_anhalten"]
    assert erg["urteil"] == "anhalten"


def test_unbekannte_aktionsart_anhalten():
    # "ticket" ist seit RB-E10 eine unbekannte Aktionsart wie jede andere.
    for art in ("pull_request", "ticket"):
        erg = einordnung.urteile(_werkzeug_lage(aktionsart=art), einordnung.lade_regeln())
        assert erg["urteil"] == "anhalten", art
        assert erg["fehler"] == [{"feld": "aktionsart", "grund": "unbekannte Aktionsart"}], art


def test_ergebnis_hat_alle_felder_und_regelstand():
    erg = einordnung.urteile(_werkzeug_lage(), einordnung.lade_regeln())
    for feld in ("urteil", "treffer", "unklar", "unklar_regeln", "fehler", "regelstand"):
        assert feld in erg
    assert isinstance(erg["regelstand"], str) and erg["regelstand"]
    assert erg["urteil"] == "weiter"


def test_urteile_ist_rein():
    lage = _werkzeug_lage(loescht=["a.py"], pfade=["AGENTS.md"])
    kopie = json.loads(json.dumps(lage))
    regeln = einordnung.lade_regeln()
    regeln_kopie = json.loads(json.dumps(regeln))
    einordnung.urteile(lage, regeln)
    assert lage == kopie
    assert regeln == regeln_kopie


def test_protokolliere_schreibt_gueltige_jsonzeile(tmp_path):
    pfad = tmp_path / "protokoll.jsonl"
    lage = _werkzeug_lage(loescht=["a.py"])
    erg = einordnung.urteile(lage, einordnung.lade_regeln())
    einordnung.protokolliere(lage, erg, str(pfad))
    einordnung.protokolliere(lage, erg, str(pfad))  # haengt an, ueberschreibt nicht
    zeilen = pfad.read_text(encoding="utf-8").splitlines()
    assert len(zeilen) == 2
    eintrag = json.loads(zeilen[0])
    for feld in ("zeit", "lage", "urteil", "treffer", "unklar", "unklar_regeln",
                 "fehler", "regelstand"):
        assert feld in eintrag
    assert eintrag["urteil"] == erg["urteil"]
    assert eintrag["lage"] == lage


@pytest.mark.parametrize("feld", ("aktionsart", "werkzeug", "pfade", "loescht", "ziel_karte_aenderung", "lesefehler"))
def test_werkzeug_pflichtfelder(feld):
    lage = _werkzeug_lage()
    del lage[feld]
    erg = einordnung.urteile(lage, einordnung.lade_regeln())
    assert erg["urteil"] == "anhalten"
    assert any(f.get("feld") == feld for f in erg["fehler"])


@pytest.mark.parametrize("kw", [{"werkzeug": "Read"}, {"pfade": "x"}, {"pfade": [1]},
                               {"loescht": True}, {"ziel_karte_aenderung": "ja"}])
def test_werkzeug_unbekannt_oder_typfehler(kw):
    assert einordnung.urteile(_werkzeug_lage(**kw), einordnung.lade_regeln())["urteil"] == "anhalten"


def test_werkzeug_keine_ticket_regel_liest_labels():
    erg = einordnung.urteile(_werkzeug_lage(), einordnung.lade_regeln())
    assert erg["fehler"] == []
    assert erg["treffer"] == []


@pytest.mark.parametrize("arten", ["werkzeug", ["unbekannt"], [None]])
def test_ungueltige_aktionsarten_auch_vor_ueberspringen(arten):
    regeln = einordnung.lade_regeln()
    regeln[1]["aktionsarten"] = arten
    erg = einordnung.urteile(_werkzeug_lage(), regeln)
    assert erg["urteil"] == "anhalten"
    assert erg["fehler"][0]["regel"] == regeln[1]["id"]


# --------------------------------------------------- Abdeckung: Regel <-> Test

def test_jede_regel_hat_laufendes_beispiel():
    # Eine Regel ohne Test faellt hier auf (Pruefung im Test, nicht beim Laden).
    for regel in einordnung.lade_regeln():
        for feld in ("id", "bedingung", "urteil", "bei_unklar", "quelle", "beispiel"):
            assert feld in regel, f"Regel {regel.get('id')}: Feld {feld} fehlt"
        assert "art" in regel["bedingung"], f"Regel {regel['id']}: bedingung.art fehlt"
        name = regel["beispiel"]
        fn = globals().get(name)
        assert callable(fn) and name.startswith("test_"), (
            f"Regel {regel['id']}: beispiel {name!r} ist keine Testfunktion in diesem Modul")


# ----------------------------------------------- Verweis-Test (Dach-Vertrag #1299)

_QUELLE = re.compile(r"^(?P<pfad>[^:#]+?)(?:(?::(?P<von>\d+)(?:-(?P<bis>\d+))?)|(?:#(?P<kopf>.+)))?$")


def _zeilen(pfad):
    with open(pfad, encoding="utf-8") as f:
        return f.read().splitlines()


def test_verweis_quelle_zeigt_auf_vorhandenen_text_ort():
    for regel in einordnung.lade_regeln():
        quelle = regel["quelle"]
        m = _QUELLE.match(quelle)
        assert m, f"Regel {regel['id']}: quelle {quelle!r} hat nicht die Form pfad | pfad:N | pfad:N-M | pfad#Ueberschrift"
        pfad = os.path.join(_REPO_ROOT, m["pfad"])
        assert os.path.isfile(pfad), f"Regel {regel['id']}: Pfad {m['pfad']!r} existiert nicht im Repo"
        if m["von"]:
            bis = int(m["bis"] or m["von"])
            assert int(m["von"]) >= 1 and bis >= int(m["von"]), f"Regel {regel['id']}: Zeilenbereich ungueltig"
            assert len(_zeilen(pfad)) >= bis, f"Regel {regel['id']}: {m['pfad']} hat weniger als {bis} Zeilen"
        if m["kopf"]:
            koepfe = [re.sub(r"^#+\s*", "", z).strip() for z in _zeilen(pfad) if z.lstrip().startswith("#")]
            assert m["kopf"].strip() in koepfe, (
                f"Regel {regel['id']}: Ueberschrift {m['kopf']!r} steht nicht als Markdown-Ueberschrift in {m['pfad']}")


def test_verweis_rueckrichtung_vermerk_nennt_vorhandene_regel():
    # Vermerk "maschinell geprüft: <id>" in regeln/**/*.md und docs/**/*.md.
    # Stand der Abfassung: es gibt keinen echten Vermerk (nur Platzhalter "<Kern-Kennung>" im Bauplan,
    # die nicht mit einem Kleinbuchstaben beginnen) — dann laeuft der Test leer durch, bis #1299
    # die Kopfzeilen-Form liefert.
    vermerk = re.compile(r"maschinell geprüft:\s*`?([a-z][a-z0-9_]*)`?")
    ids = {r["id"] for r in einordnung.lade_regeln()}
    for wurzel in ("regeln", "docs"):
        for ordner, _dirs, dateien in os.walk(os.path.join(_REPO_ROOT, wurzel)):
            for datei in dateien:
                if not datei.endswith(".md"):
                    continue
                pfad = os.path.join(ordner, datei)
                with open(pfad, encoding="utf-8", errors="replace") as f:
                    text = f.read()
                for m in vermerk.finditer(text):
                    assert m.group(1) in ids, (
                        f"{os.path.relpath(pfad, _REPO_ROOT)}: Vermerk nennt unbekannte Regel {m.group(1)!r}")


def test_beispiel_17_kern_kennt_den_classifier_nicht():
    # Der Kern importiert kein Modell-, Netz- oder Classifier-Modul.
    import ast
    with open(os.path.join(_REPO_ROOT, "scripts", "einordnung.py"), encoding="utf-8") as f:
        baum = ast.parse(f.read())
    namen = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            namen.update(a.name.split(".")[0] for a in knoten.names)
        elif isinstance(knoten, ast.ImportFrom):
            namen.add((knoten.module or "").split(".")[0])
    verboten = {"classifier", "jev_client", "cli_adapter", "langchain_typesafe", "pydantic", "subprocess",
                "requests", "urllib", "http", "socket", "grauzone_mitschrift", "zu_hans"}
    assert not (namen & verboten), namen & verboten
    assert not any(n in vars(einordnung) for n in ("classifier", "jev_client", "cli_adapter"))
    # die Regel-Datei nennt kein Modell (der Bauplan-Titel in `quelle` ist nur ein Papier-Verweis)
    with open(einordnung.REGEL_DATEI, encoding="utf-8") as f:
        text = f.read()
    assert "agy/" not in text and "jev" not in text.lower()
