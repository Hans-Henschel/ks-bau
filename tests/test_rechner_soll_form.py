"""RV-4 (#4646): Form-Pruefung der Soll-Datei und der Abweichungs-Liste.

Fangen Form-Fehler der Daten (fehlende Felder, unbekannter Rechner, Abweichung ohne Grund oder
ohne Bezug, fehlende Pflichtzeilen). Ob ein Soll-Wert in der Wirklichkeit stimmt, prueft erst der
spaetere Abgleich, nicht dieser Test.

Die Pruef-Funktionen stehen seit RV-4-W2-1 im Lader scripts/ks_abgleich_rechner.py (nicht doppelt);
dieser Test ruft ihn auf den echten Dateien und auf Kopien in tmp_path.
"""
import copy
import json
from pathlib import Path

from scripts import ks_abgleich_rechner as kar

WURZEL = Path(__file__).resolve().parents[1]
SOLL = WURZEL / "config" / "rechner_soll.json"
ABW = WURZEL / "config" / "rechner_abweichungen.json"
RECHNER = WURZEL / "config" / "rechner.json"


def _lade(pfad):
    return json.loads(pfad.read_text(encoding="utf-8"))


def _soll():
    soll, fehler = kar.lade_soll(SOLL, RECHNER)
    assert fehler == []
    return soll


def _abw_fehler(tmp_path, abw):
    """Fehler der Abweichungs-Kopie `abw` gegen die echte Soll-Datei."""
    pfad = tmp_path / "abw.json"
    pfad.write_text(json.dumps(abw), encoding="utf-8")
    return kar.lade_abweichungen(pfad, _soll())[1]


def test_soll_datei_form():
    soll, fehler = kar.lade_soll(SOLL, RECHNER)
    assert fehler == []
    assert soll["_schema"] == 1


def test_rechner_namen_wie_rechner_json():
    namen = set(_lade(RECHNER)["rechner"])
    assert set(_lade(SOLL)["rechner"]) == namen
    assert set(_lade(ABW)["rechner"]) == namen


def test_jede_abweichung_hat_grund_und_quelle():
    fehler = kar.pruefe(SOLL, ABW, RECHNER)
    assert [f for f in fehler if f.art in (kar.ART_GRUND, kar.ART_QUELLE)] == []


def test_abweichung_zeigt_auf_soll_zeile():
    assert kar.pruefe(SOLL, ABW, RECHNER) == []


def test_pflichtzeilen_rv4_vorhanden():
    soll, abw = _soll(), _lade(ABW)
    mini = {e["id"]: e for e in abw["rechner"]["hans-mini"]}
    for dienst in ("mcp:blender", "mcp:comfy-mcp", "mcp:higgsfield"):
        assert mini[dienst]["grund"] == "Orca ohne Anlege-Befehl, Hans-Entscheid 2026-12-18"
    assert mini["einstellung:autoCompactWindow"]["bis"] == "RV-6"
    assert mini["ablage:worktrees"]["quelle"].find("ABWEICHUNGEN_RV-3.md") >= 0
    assert "raeum_orte.json:7" in mini["ablage:worktrees"]["ist"]
    # W2-5: razer fuehrt genau vier begruendete Abweichungen (Hans 2026-12-22: Dienste am Razer nicht in Orca eingetragen, reicht uebergangsweise)
    razer = {e["id"]: e for e in abw["rechner"]["razer"]}
    assert sorted(razer) == ["mcp:blender", "mcp:comfy-mcp", "mcp:higgsfield", "mcp:magnific-job"]
    assert len(abw["rechner"]["razer"]) == 4 and {e["ist"] for e in razer.values()} == {"fehlt"}
    for name in soll["rechner"]:
        ids = {z["id"] for z in kar.soll_zeilen(soll, name)}
        assert {"einstellung:autoCompactWindow", "ablage:worktrees", "ablage:fremd"} <= ids
    auto = [z for z in kar.soll_zeilen(soll, "hans02") if z["id"] == "einstellung:autoCompactWindow"][0]
    assert auto["soll"] == 1000000
    assert auto["ort"] == "%USERPROFILE%\\.claude\\settings.json"


def test_unbegruendete_abweichung_wird_abgewiesen(tmp_path):
    abw = copy.deepcopy(_lade(ABW))
    attrappe = {"id": "mcp:blender", "ist": "fehlt", "quelle": "x", "bis": None}
    abw["rechner"]["hans-mini"].append(attrappe)
    # Eintrag ohne grund: Feld fehlt (und nebenbei die doppelte id des echten Eintrags).
    fehler = _abw_fehler(tmp_path, abw)
    assert any(f.art == kar.ART_FELD_FEHLT and f.id == "mcp:blender" for f in fehler)
    abw["rechner"]["hans-mini"][-1] = dict(attrappe, grund="  ")
    assert any(f.art == kar.ART_GRUND for f in _abw_fehler(tmp_path, abw))
    abw["rechner"]["hans-mini"][-1] = {"id": "mcp:gibtsnicht", "ist": "x", "grund": "g", "quelle": "q", "bis": None}
    assert any(f.art == kar.ART_ABW_ID for f in _abw_fehler(tmp_path, abw))
    abw["rechner"]["unbekannt"] = []
    assert any(f.art == kar.ART_RECHNER_UNBEKANNT for f in _abw_fehler(tmp_path, abw))
    abw["rechner"]["hans-mini"][-1] = {"id": "mcp:blender", "ist": "x", "grund": None, "quelle": None, "bis": None}
    arten = {f.art for f in _abw_fehler(tmp_path, abw)}
    assert {kar.ART_GRUND, kar.ART_QUELLE} <= arten
