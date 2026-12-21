"""RV-4 (#4646): Form-Pruefung der Soll-Datei und der Abweichungs-Liste.

Fangen Form-Fehler der Daten (fehlende Felder, unbekannter Rechner, Abweichung ohne Grund oder
ohne Bezug, fehlende Pflichtzeilen). Ob ein Soll-Wert in der Wirklichkeit stimmt, prueft erst der
spaetere Abgleich, nicht dieser Test.
"""
import copy
import json
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
SOLL = WURZEL / "config" / "rechner_soll.json"
ABW = WURZEL / "config" / "rechner_abweichungen.json"
RECHNER = WURZEL / "config" / "rechner.json"


def _lade(pfad):
    return json.loads(pfad.read_text(encoding="utf-8"))


def _zeilen(bloecke):
    """Alle Zeilen (Objekte) aus einem Dict von Listen."""
    for liste in bloecke.values():
        yield from liste


def soll_zeilen(soll, rechner):
    """Zeilen, die fuer einen Rechner gelten: Schicht grund + verbund + eigener Block."""
    zeilen = list(_zeilen(soll["schichten"]["grund"]))
    zeilen += list(_zeilen(soll["schichten"]["verbund"]))
    zeilen += list(_zeilen(soll["rechner"][rechner]))
    return zeilen


def pruefe_soll(soll):
    fehler = []
    for schlüssel in ("_zweck", "_schema", "schichten", "rechner"):
        if schlüssel not in soll:
            fehler.append("Soll: Schluessel fehlt: %s" % schlüssel)
    if fehler:
        return fehler
    for schicht in ("grund", "verbund"):
        if schicht not in soll["schichten"]:
            fehler.append("Soll: Schicht fehlt: %s" % schicht)
    for name in soll["rechner"]:
        ids = set()
        for z in soll_zeilen(soll, name):
            for feld in ("id", "soll", "quelle"):
                if feld not in z:
                    fehler.append("Soll %s: Feld %s fehlt in %r" % (name, feld, z))
            if "id" not in z or "quelle" not in z:
                continue
            if z["id"] in ids:
                fehler.append("Soll %s: id doppelt: %s" % (name, z["id"]))
            ids.add(z["id"])
            if not str(z["quelle"]).strip():
                fehler.append("Soll %s: quelle leer: %s" % (name, z["id"]))
            if z.get("soll") is None and not str(z["quelle"]).startswith("ungemessen:"):
                fehler.append("Soll %s: Wert null ohne 'ungemessen:' in quelle: %s" % (name, z["id"]))
    return fehler


def _text(wert):
    """Nur ein nicht leerer String zaehlt als Angabe (null und Leerzeichen nicht)."""
    return isinstance(wert, str) and bool(wert.strip())


def pruefe_abweichungen(soll, abw):
    fehler = []
    if "rechner" not in abw:
        return ["Abweichungen: Schluessel rechner fehlt"]
    for name, eintraege in abw["rechner"].items():
        if name not in soll["rechner"]:
            fehler.append("Abweichung: unbekannter Rechner %s" % name)
            continue
        ids = {z["id"] for z in soll_zeilen(soll, name) if "id" in z}
        for e in eintraege:
            for feld in ("id", "ist", "grund", "quelle", "bis"):
                if feld not in e:
                    fehler.append("Abweichung %s: Feld %s fehlt in %r" % (name, feld, e))
            if not _text(e.get("grund")):
                fehler.append("Abweichung %s/%s: unbegruendet (grund leer)" % (name, e.get("id")))
            if not _text(e.get("quelle")):
                fehler.append("Abweichung %s/%s: quelle leer" % (name, e.get("id")))
            if e.get("id") not in ids:
                fehler.append("Abweichung %s: zeigt auf keine Soll-Zeile: %s" % (name, e.get("id")))
    return fehler


def test_soll_datei_form():
    soll = _lade(SOLL)
    assert pruefe_soll(soll) == []
    assert soll["_schema"] == 1


def test_rechner_namen_wie_rechner_json():
    namen = set(_lade(RECHNER)["rechner"])
    assert set(_lade(SOLL)["rechner"]) == namen
    assert set(_lade(ABW)["rechner"]) == namen


def test_jede_abweichung_hat_grund_und_quelle():
    fehler = pruefe_abweichungen(_lade(SOLL), _lade(ABW))
    assert [f for f in fehler if "grund" in f or "quelle" in f] == []


def test_abweichung_zeigt_auf_soll_zeile():
    assert pruefe_abweichungen(_lade(SOLL), _lade(ABW)) == []


def test_pflichtzeilen_rv4_vorhanden():
    soll, abw = _lade(SOLL), _lade(ABW)
    mini = {e["id"]: e for e in abw["rechner"]["hans-mini"]}
    for dienst in ("mcp:blender", "mcp:comfy-mcp", "mcp:higgsfield"):
        assert mini[dienst]["grund"] == "Orca ohne Anlege-Befehl, Hans-Entscheid 2026-12-18"
    assert mini["einstellung:autoCompactWindow"]["bis"] == "RV-6"
    assert mini["ablage:worktrees"]["quelle"].find("ABWEICHUNGEN_RV-3.md") >= 0
    assert "raeum_orte.json:7" in mini["ablage:worktrees"]["ist"]
    assert "razer" in abw["rechner"] and abw["rechner"]["razer"] == []
    for name in soll["rechner"]:
        ids = {z["id"] for z in soll_zeilen(soll, name)}
        assert {"einstellung:autoCompactWindow", "ablage:worktrees", "ablage:fremd"} <= ids
    auto = [z for z in soll_zeilen(soll, "hans02") if z["id"] == "einstellung:autoCompactWindow"][0]
    assert auto["soll"] == 1000000
    assert auto["ort"] == "%USERPROFILE%\\.claude\\settings.json"


def test_unbegruendete_abweichung_wird_abgewiesen():
    soll = _lade(SOLL)
    abw = copy.deepcopy(_lade(ABW))
    attrappe = {"id": "mcp:blender", "ist": "fehlt", "quelle": "x", "bis": None}
    abw["rechner"]["hans-mini"].append(attrappe)
    fehler = pruefe_abweichungen(soll, abw)
    assert any("unbegruendet" in f or "Feld grund fehlt" in f for f in fehler)
    abw["rechner"]["hans-mini"][-1] = dict(attrappe, grund="  ")
    assert any("unbegruendet" in f for f in pruefe_abweichungen(soll, abw))
    abw["rechner"]["hans-mini"][-1] = {"id": "mcp:gibtsnicht", "ist": "x", "grund": "g", "quelle": "q", "bis": None}
    assert any("zeigt auf keine Soll-Zeile" in f for f in pruefe_abweichungen(soll, abw))
    abw["rechner"]["unbekannt"] = []
    assert any("unbekannter Rechner" in f for f in pruefe_abweichungen(soll, abw))
    abw["rechner"]["hans-mini"][-1] = {"id": "mcp:blender", "ist": "x", "grund": None, "quelle": None, "bis": None}
    f = pruefe_abweichungen(soll, abw)
    assert any("unbegruendet" in x for x in f) and any("quelle leer" in x for x in f)
