"""RV-4-W2-1 (#4646): Lader und Pruefer fuer Soll-Datei und Abweichungs-Liste.

Fangen Form- und Inhaltsfehler der beiden Daten-Dateien (Plan, Tests PT-1 bis PT-8). Ob ein Rechner
dem Soll entspricht, prueft erst der spaetere Abgleich (W2-2 bis W2-5), nicht dieser Test.
Alle Fehlerfaelle laufen auf Kopien in tmp_path; die echten Dateien werden nur gelesen.
"""
import _thread
import copy
import importlib.metadata
import io
import json
import os
import re
import shutil
import site
import threading
import subprocess
import sys
import types
from pathlib import Path
from subprocess import Popen as EchtesPopen  # das echte Popen; subprocess.Popen wird in den Tests ersetzt

import pytest

from scripts import ks_abgleich_rechner as kar
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Exit-Code und Ausgabe-Kodierung des echten Programms lassen sich nur im eigenen Prozess pruefen (subprocess.run in drei Tests) und der Sammler laeuft als eigener python -c Prozess (W2-2)",
    zustaendig="#4646",
)

WURZEL = Path(__file__).resolve().parents[1]
SOLL = WURZEL / "config" / "rechner_soll.json"
ABW = WURZEL / "config" / "rechner_abweichungen.json"
RECHNER = WURZEL / "config" / "rechner.json"
KLON = "config/rechner.json:klon"


def _echt(pfad):
    return json.loads(pfad.read_text(encoding="utf-8"))


def test_razer_ohne_runner_namen():
    # Faengt erneut eingetragene Razer-Namen in Daten, Regel-Regex oder Erfassung.
    from scripts import runner_namen

    razer = _echt(RECHNER)["rechner"]["razer"]
    for feld in ("runner_test", "runner_vortest", "runner_gate"):
        assert razer[feld] == []
    assert razer["runner_praefix"] == "ks-razer-"
    regeln = (WURZEL / "tools/monitoring/prometheus/ks_gruppen.rules.yml").read_text(encoding="utf-8")
    regex = regeln.split('runner=~"', 1)[1].split('"', 1)[0]
    assert "ks-razer-" not in regex
    assert "ks-razer-" not in runner_namen.erfassung_regex()


def _schreibe(tmp_path, soll=None, abw=None, rechner=None):
    """Schreibt Kopien (None = echte Daten) und gibt die drei Pfade zurueck."""
    soll = _echt(SOLL) if soll is None else soll
    abw = _echt(ABW) if abw is None else abw
    rechner = _echt(RECHNER) if rechner is None else rechner
    pfade = []
    for name, daten in (("soll.json", soll), ("abw.json", abw), ("rechner.json", rechner)):
        p = tmp_path / name
        p.write_text(json.dumps(daten), encoding="utf-8")
        pfade.append(p)
    return tuple(pfade)


def _pruefe(tmp_path, soll=None, abw=None, rechner=None):
    s, a, r = _schreibe(tmp_path, soll, abw, rechner)
    return kar.pruefe(soll_pfad=s, abw_pfad=a, rechner_pfad=r)


def _arten(fehler):
    return [f.art for f in fehler]


def _zeilen(soll):
    """(rechner oder None, block, zeile) fuer jede Soll-Zeile der Kopie."""
    for schicht in soll["schichten"].values():
        for block, liste in schicht.items():
            for z in liste:
                yield None, block, z
    for name, bloecke in soll["rechner"].items():
        for block, liste in bloecke.items():
            if block == "rollen":
                continue
            for z in liste:
                yield name, block, z


def _zeile(soll, zid, rechner):
    return next(z for r, _, z in _zeilen(soll) if z["id"] == zid and (rechner is None or r == rechner))


def test_server_zeilen_nur_mit_rolle_server(tmp_path):
    # Faengt fehlende Rollen-Auswahl und als Zeilen gelesene Rollen; alte Schicht-Tests pruefen nur Namen.
    soll = _echt(SOLL)
    server = {"id": "routine:server_probe", "soll": "vorhanden", "quelle": "Test"}
    soll["schichten"]["server"] = {"routinen": [server]}
    for name in soll["rechner"]:
        soll["rechner"][name]["rollen"] = ["worker"]
    soll["rechner"]["hans-mini"]["rollen"] = ["server", "worker"]
    assert server in kar.soll_zeilen(soll, "hans-mini")
    assert server not in kar.soll_zeilen(soll, "hans02")
    del soll["rechner"]["razer"]["rollen"]
    assert server not in kar.soll_zeilen(soll, "razer")
    assert _pruefe(tmp_path, soll=soll) == []
    # Metadaten duerfen auch bei kaputter Form niemals als Soll-Zeilen durchrutschen.
    soll["rechner"]["hans02"]["rollen"] = [{"id": "routine:keine_zeile"}]
    assert {"id": "routine:keine_zeile"} not in kar.soll_zeilen(soll, "hans02")
    soll["rechner"]["hans02"]["rollen"] = ["worker"]
    for block, zeile, art in (
        ("routinen", {"id": "routine:x", "soll": "vorhanden"}, "quelle"),
        ("routinen", {"id": "routine:x", "quelle": "q"}, "soll"),
        ("routinen", "kein Objekt", "zeile"),
        ("rollen", "server", "block_unbekannt"),
    ):
        soll["schichten"]["server"] = {block: [zeile]}
        assert _arten(_pruefe(tmp_path, soll=soll)) == [art]
    soll["schichten"]["server"] = {"routinen": [server, server]}
    assert [(f.art, f.rechner) for f in _pruefe(tmp_path, soll=soll)] == [("id_doppelt", "hans-mini")]


@pytest.mark.parametrize("rollen", [
    None, "", "server", 1, True, {}, [], ["unbekannt"], ["worker", "worker"],
    [None], [1], [True], [["server"]], [{"id": "routine:keine_zeile"}],
])
def test_rollen_feld_fehlform_ist_fehler(tmp_path, rollen):
    # Faengt Rollen-Fehlformen einschliesslich unhashbarer Werte, nicht nur unbekannte Bloecke.
    soll = _echt(SOLL)
    soll["rechner"]["hans02"]["rollen"] = rollen
    fehler = _pruefe(tmp_path, soll=soll)
    assert [(f.art, f.rechner, f.id) for f in fehler] == [("rollen", "hans02", "rollen")]
    s, a, _ = _schreibe(tmp_path, soll=soll)
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 5


@pytest.mark.parametrize("server", ["fehlt", None, [], "server", 1])
def test_rolle_server_ohne_schicht_server_ist_fehler(tmp_path, server):
    # Faengt die bedingte Pflicht statt nur der bisher festen Schichten grund/verbund.
    soll = _echt(SOLL)
    for eintrag in soll["rechner"].values():
        eintrag.pop("rollen", None)
    soll["schichten"].pop("server", None)
    assert _pruefe(tmp_path, soll=soll) == []  # optional ohne Server-Rolle
    soll["rechner"]["hans-mini"]["rollen"] = ["server"]
    if server != "fehlt":
        soll["schichten"]["server"] = server
    fehler = _pruefe(tmp_path, soll=soll)
    assert [(f.art, f.id) for f in fehler] == [("schicht", "server")]
    s, a, _ = _schreibe(tmp_path, soll=soll)
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 5


def test_fehlende_schicht_ist_fehler_kein_keyerror(tmp_path):
    # PT-1: frueher KeyError in pruefe_soll bei fehlender Schicht.
    soll = _echt(SOLL)
    del soll["schichten"]["grund"]
    del soll["schichten"]["verbund"]
    fehler = _pruefe(tmp_path, soll=soll)
    assert sorted((f.art, f.id) for f in fehler) == [("schicht", "grund"), ("schicht", "verbund")]
    soll2 = _echt(SOLL)
    del soll2["schichten"]
    # RV-6: mit Server-Rolle ist auch server Pflicht, wenn alle Schichten fehlen.
    assert sorted((f.art, f.id) for f in _pruefe(tmp_path, soll=soll2)) == [
        ("schicht", "grund"), ("schicht", "server"), ("schicht", "verbund")]
    s, a, r = _schreibe(tmp_path, soll=soll)
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 5


def test_fehlerart_nicht_aus_freitext(tmp_path):
    # PT-2: frueher Filter `"grund" in f or "quelle" in f` auf dem Fehlertext.
    abw = _echt(ABW)
    abw["rechner"]["hans02"].append(
        {"id": "mcp:blender", "grund": "g", "quelle": "hier steht das Wort grund und quelle", "bis": None})
    fehler = _pruefe(tmp_path, abw=abw)
    assert _arten(fehler) == ["feld_fehlt"]
    assert fehler[0].rechner == "hans02" and fehler[0].id == "mcp:blender"
    assert all(isinstance(f, kar.Fehler) for f in fehler)
    abw["rechner"]["hans02"][-1] = {"id": "mcp:blender", "ist": "fehlt", "grund": None, "quelle": "q", "bis": None}
    assert _arten(_pruefe(tmp_path, abw=abw)) == ["grund"]


def test_doppelte_abweichung_je_rechner(tmp_path):
    # PT-3: zwei Eintraege gleicher id bei einem Rechner: Fehler; bei zwei Rechnern: kein Fehler.
    abw = _echt(ABW)
    eintrag = dict(abw["rechner"]["hans-mini"][0])
    abw["rechner"]["hans-mini"].append(copy.deepcopy(eintrag))
    fehler = _pruefe(tmp_path, abw=abw)
    assert [(f.art, f.rechner, f.id) for f in fehler] == [("id_doppelt", "hans-mini", eintrag["id"])]
    abw = _echt(ABW)
    abw["rechner"]["hans02"].append(copy.deepcopy(eintrag))
    assert _pruefe(tmp_path, abw=abw) == []


@pytest.mark.parametrize("datei", ["soll", "abw"])
def test_kopf_und_ist_inhaltlich(tmp_path, datei):
    # PT-4: _zweck leer, _schema != 1 (auch true), ist leer oder Nicht-Text: je ein Fehler, beide Dateien.
    def lauf(aendere):
        daten = _echt(SOLL if datei == "soll" else ABW)
        aendere(daten)
        return _pruefe(tmp_path, **{("soll" if datei == "soll" else "abw"): daten})

    for leer in ("", "   ", None, 5):
        assert _arten(lauf(lambda d, leer=leer: d.__setitem__("_zweck", leer))) == ["kopf_zweck"]
    for schief in (2, True, "1", None, 1.0):
        assert _arten(lauf(lambda d, schief=schief: d.__setitem__("_schema", schief))) == ["kopf_schema"]
    if datei == "abw":
        for schlecht in ("", "  ", None, 5, ["fehlt"]):
            fehler = lauf(lambda d, schlecht=schlecht: d["rechner"]["hans-mini"][0].__setitem__("ist", schlecht))
            assert _arten(fehler) == ["ist"]


def test_quelle_und_grund_null(tmp_path):
    # PT-5: frueher passierte `quelle: null` (str(None) ist nicht leer).
    for schlecht in (None, 5, "", ["x"]):
        soll = _echt(SOLL)
        _zeile(soll, "programm:Git.Git", None)["quelle"] = schlecht
        assert _arten(_pruefe(tmp_path, soll=soll)) == ["quelle"]
    for feld in ("grund", "quelle"):
        for schlecht in (None, 5, "  "):
            abw = _echt(ABW)
            abw["rechner"]["hans-mini"][0][feld] = schlecht
            assert _arten(_pruefe(tmp_path, abw=abw)) == [feld]


def test_feste_stellen_grund_quelle_doppelt(tmp_path):
    for feld in ("fundstelle", "art", "grund", "quelle", "stand"):
        for schlecht in (None, "", "  ", 3):
            abw = _echt(ABW)
            abw["feste_stellen"][0][feld] = schlecht
            assert _arten(_pruefe(tmp_path, abw=abw)) == ["fs_" + feld]
    abw = _echt(ABW)
    del abw["feste_stellen"][2]["grund"]
    assert _arten(_pruefe(tmp_path, abw=abw)) == ["fs_grund"]
    abw = _echt(ABW)
    abw["feste_stellen"][5]["fundstelle"] = abw["feste_stellen"][4]["fundstelle"]
    assert _arten(_pruefe(tmp_path, abw=abw)) == ["fundstelle_doppelt"]
    abw = _echt(ABW)
    del abw["feste_stellen"]
    assert _arten(_pruefe(tmp_path, abw=abw)) == ["feste_stellen"]
    abw["feste_stellen"] = {"a": 1}
    assert _arten(_pruefe(tmp_path, abw=abw)) == ["feste_stellen"]
    abw["feste_stellen"] = ["kein objekt"]
    assert _arten(_pruefe(tmp_path, abw=abw)) == ["feste_stellen"]


def test_pfad_zeilen(tmp_path):
    soll = _echt(SOLL)
    pfade = {n: b["pfade"] for n, b in soll["rechner"].items()}
    assert [(z["id"], z["art"]) for z in pfade["hans02"]] == [("pfad:hauptklon", "ordner")]
    assert pfade["hans02"][0]["soll"] == "D:/00_AI_Projekte/01_Bau_System/Bau_System"
    assert pfade["hans-mini"][0]["soll"] == "C:/ks/Bau_System"
    assert pfade["razer"][0]["soll_aus"] == KLON and "soll" not in pfade["razer"][0]
    assert soll["schichten"]["grund"]["pfade"] == []

    def fehlerart(aendere, rechner=None):
        s = _echt(SOLL)
        aendere(s["rechner"]["hans02"]["pfade"][0])
        return _arten(_pruefe(tmp_path, soll=s, rechner=rechner))

    assert fehlerart(lambda z: z.__setitem__("art", "link")) == ["pfad"]
    # soll und soll_aus zugleich; hans02 bekommt einen klon, damit nur die Doppelung den Fehler macht
    mit_klon = _echt(RECHNER)
    mit_klon["rechner"]["hans02"]["klon"] = "D:\\ks\\hans02"
    assert fehlerart(lambda z: z.__setitem__("soll_aus", KLON), rechner=mit_klon) == ["pfad"]
    assert fehlerart(lambda z: (z.pop("soll"), z.__setitem__("soll_aus", "config/rechner.json:fern_zugang"))) == ["pfad"]
    assert fehlerart(lambda z: z.pop("soll")) == ["pfad"]  # keines von beiden
    assert fehlerart(lambda z: z.__setitem__("id", "ordner:hauptklon")) == ["pfad"]
    for schlecht in ("relativ/pfad", "", "  ", 5, "D:", "/nur/schraegstrich"):
        assert fehlerart(lambda z, w=schlecht: z.__setitem__("soll", w)) == ["pfad"], schlecht
    for gut in ("D:/x", "C:\\ks\\Bau_System", "e:/y/z"):
        assert fehlerart(lambda z, w=gut: z.__setitem__("soll", w)) == []
    assert fehlerart(lambda z: z.__setitem__("art", "datei")) == []
    # doppelte id je Rechner
    s = _echt(SOLL)
    s["rechner"]["hans02"]["pfade"].append(copy.deepcopy(s["rechner"]["hans02"]["pfade"][0]))
    assert [(f.art, f.rechner) for f in _pruefe(tmp_path, soll=s)] == [("id_doppelt", "hans02")]
    # razer: soll_aus ohne klon in der Rechner-Attrappe, und mit klon
    rechner = _echt(RECHNER)
    del rechner["rechner"]["razer"]["klon"]
    fehler = _pruefe(tmp_path, rechner=rechner)
    assert [(f.art, f.rechner) for f in fehler] == [("pfad", "razer")]
    rechner["rechner"]["razer"]["klon"] = "D:\\ks\\anders"
    assert _pruefe(tmp_path, rechner=rechner) == []
    # kaputte rechner.json: ein Fehler der Art datei, kein Traceback
    s, a, r = _schreibe(tmp_path)
    r.write_text("{kaputt", encoding="utf-8")
    fehler = kar.pruefe(soll_pfad=s, abw_pfad=a, rechner_pfad=r)
    assert [(f.art, f.datei) for f in fehler] == [("datei", "rechner.json")]
    # soll_aus in der Grund-Schicht (kein Rechner) ist ein Fehler
    s2 = _echt(SOLL)
    s2["schichten"]["grund"]["pfade"] = [{"id": "pfad:x", "art": "ordner", "soll_aus": KLON, "quelle": "q"}]
    assert _arten(_pruefe(tmp_path, soll=s2)) == ["pfad"]


@pytest.mark.parametrize("zid,rechner", [
    ("programm:Git.Git", None),
    ("mcp:fal", None),
    ("routine:KS_wartezeit", None),  # RV-6: Worker-Zeile jetzt in verbund statt hans02-Zusatz
    ("einstellung:autoCompactWindow", None),
    ("anmeldung:gh", None),
    ("ablage:worktrees", "hans02"),
    ("pfad:hauptklon", "hans02"),
])
def test_null_nur_mit_ungemessen(tmp_path, zid, rechner):
    # Plan: soll null ohne Quelle 'ungemessen: ...' ist ein Datenfehler (Exit 5), fuer jede Soll-Art.
    soll = _echt(SOLL)
    z = _zeile(soll, zid, rechner)
    z["soll"] = None
    z["quelle"] = "irgendein Beleg"
    assert _arten(_pruefe(tmp_path, soll=soll)) == ["soll_null"]
    s, a, r = _schreibe(tmp_path, soll=soll)
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 5
    z["quelle"] = "ungemessen: noch nicht abgefragt"
    assert _pruefe(tmp_path, soll=soll) == []
    s, a, r = _schreibe(tmp_path, soll=soll)
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 0


def _rechner_arten(fehler):
    return sorted((f.art, f.rechner, f.id) for f in fehler)


@pytest.mark.parametrize("schlecht", ["", "   ", [], {}, ["x"], True, False, 1.5])
def test_soll_wert_leer_oder_falscher_typ(tmp_path, schlecht):
    # Runde 4 a: leerer oder falsch typisierter soll ausserhalb pfade passierte bis Exit 0.
    soll = _echt(SOLL)
    _zeile(soll, "programm:Git.Git", None)["soll"] = schlecht
    fehler = _pruefe(tmp_path, soll=soll)
    assert [(f.art, f.id) for f in fehler] == [("soll", "programm:Git.Git")]
    s, a, r = _schreibe(tmp_path, soll=soll)
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 5
    # echte Werte: Text und int bleiben gueltig
    for gut in ("vorhanden", 7, 0):
        _zeile(soll, "programm:Git.Git", None)["soll"] = gut
        assert _pruefe(tmp_path, soll=soll) == []


def test_unbekannte_schicht_und_block(tmp_path):
    # Runde 4 b: Namen ausserhalb der festen Menge wurden still ignoriert.
    soll = _echt(SOLL)
    soll["schichten"]["tippfehler"] = {"programme": []}
    assert [(f.art, f.id) for f in _pruefe(tmp_path, soll=soll)] == [("schicht_unbekannt", "tippfehler")]
    soll = _echt(SOLL)
    soll["schichten"]["grund"]["programmee"] = [{"id": "programm:x", "soll": "vorhanden", "quelle": "q"}]
    assert [(f.art, f.id) for f in _pruefe(tmp_path, soll=soll)] == [("block_unbekannt", "programmee")]
    soll = _echt(SOLL)
    soll["rechner"]["hans02"]["zusatz"] = [{"id": "routine:x", "soll": "vorhanden", "quelle": "q"}]
    fehler = _pruefe(tmp_path, soll=soll)
    assert [(f.art, f.rechner, f.id) for f in fehler] == [("block_unbekannt", "hans02", "zusatz")]
    # Notiz-Schluessel mit fuehrendem _ sind in den echten Dateien nicht vorhanden, also kein Freibrief
    soll = _echt(SOLL)
    soll["schichten"]["_notiz"] = {"x": []}
    assert _arten(_pruefe(tmp_path, soll=soll)) == ["schicht_unbekannt"]
    # id ab pfad: ausserhalb des Blocks pfade
    soll = _echt(SOLL)
    soll["rechner"]["hans02"]["zusaetze"].append({"id": "pfad:versteckt", "soll": "vorhanden", "quelle": "q"})
    fehler = _pruefe(tmp_path, soll=soll)
    assert [(f.art, f.rechner, f.id) for f in fehler] == [("pfad", "hans02", "pfad:versteckt")]


def test_doppelter_json_schluessel(tmp_path):
    # Runde 4 c: json.loads nimmt bei doppeltem Schluessel still den letzten.
    s, a, r = _schreibe(tmp_path)
    text = s.read_text(encoding="utf-8")
    s.write_text(text.replace('"_schema": 1', '"_schema": 1, "_schema": 1', 1), encoding="utf-8")
    fehler = kar.pruefe(soll_pfad=s, abw_pfad=a, rechner_pfad=r)
    assert [(f.art, f.datei) for f in fehler] == [("schluessel_doppelt", "soll.json")]
    s, a, r = _schreibe(tmp_path)
    text = a.read_text(encoding="utf-8")
    a.write_text(text.replace('"_schema": 1', '"_schema": 1, "_schema": 1', 1), encoding="utf-8")
    fehler = kar.pruefe(soll_pfad=s, abw_pfad=a, rechner_pfad=r)
    assert [(f.art, f.datei) for f in fehler] == [("schluessel_doppelt", "abw.json")]
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 5


def test_ausgabe_cp1252_bleibt_exit_5(tmp_path):
    # Runde 4 d: ein Fehlertext mit Zeichen ausserhalb cp1252 (Pfeil) liess print() mit Exit 1 abstuerzen.
    soll = _echt(SOLL)
    _zeile(soll, "programm:Git.Git", None)["id"] = "programm:A\u2192B"
    soll["schichten"]["grund"]["programme"][0]["quelle"] = ""
    s, a, r = _schreibe(tmp_path, soll=soll)
    umgebung = dict(os.environ, PYTHONIOENCODING="cp1252")
    umgebung.pop("PYTHONUTF8", None)
    lauf = subprocess.run(
        [sys.executable, str(WURZEL / "scripts" / "ks_abgleich_rechner.py"), "pruefen",
         "--soll", str(s), "--abweichungen", str(a)],
        cwd=WURZEL, capture_output=True, stdin=subprocess.DEVNULL, env=umgebung,
        timeout=60, **verborgen_kwargs())  # H6: Haenger endet als roter Test
    assert lauf.returncode == 5, lauf.stdout + lauf.stderr
    assert b"Traceback" not in lauf.stderr
    assert "programm:A\u2192B".encode("utf-8") in lauf.stdout


def test_klon_relativ_ist_fehler(tmp_path):
    # Runde 4 e: der ueber soll_aus gelesene klon muss das Pfad-Muster erfuellen.
    for schlecht in ("relativ/pfad", "ks\\Bau_System", "/nur/schraegstrich", "D:"):
        rechner = _echt(RECHNER)
        rechner["rechner"]["razer"]["klon"] = schlecht
        fehler = _pruefe(tmp_path, rechner=rechner)
        assert [(f.art, f.rechner, f.id) for f in fehler] == [("pfad", "razer", "pfad:hauptklon")], schlecht
    rechner = _echt(RECHNER)
    rechner["rechner"]["razer"]["klon"] = "D:\\ks\\Bau_System"
    assert _pruefe(tmp_path, rechner=rechner) == []


def test_gegenpruefung_trotz_kaputter_rechner_json(tmp_path):
    # Runde 4 f: eine unlesbare rechner.json schaltete die Gegenpruefung der Abweichungen ab.
    abw = _echt(ABW)
    abw["rechner"]["hans-mini"][0]["id"] = "mcp:gibtsnicht"
    s, a, r = _schreibe(tmp_path, abw=abw)
    r.write_text("{kaputt", encoding="utf-8")
    fehler = kar.pruefe(soll_pfad=s, abw_pfad=a, rechner_pfad=r)
    assert sorted((f.art, f.datei, f.id) for f in fehler) == [
        ("abweichung_id", "abw.json", "mcp:gibtsnicht"), ("datei", "rechner.json", None)]


@pytest.mark.parametrize("schlecht", ["", "  ", 5, True, ["RV-6"], {"a": 1}])
def test_bis_null_oder_text(tmp_path, schlecht):
    # Runde 4 g: bis ist null oder nicht leerer Text; alles andere ist ein Fehler.
    abw = _echt(ABW)
    abw["rechner"]["hans-mini"][0]["bis"] = schlecht
    fehler = _pruefe(tmp_path, abw=abw)
    assert [(f.art, f.rechner, f.id) for f in fehler] == [("bis", "hans-mini", abw["rechner"]["hans-mini"][0]["id"])]
    for gut in (None, "RV-6"):
        abw["rechner"]["hans-mini"][0]["bis"] = gut
        assert _pruefe(tmp_path, abw=abw) == []


def test_rechner_fehlt_in_abweichungsliste(tmp_path):
    # Runde 4 h: ein Rechner der Soll-Datei ohne Eintrag in der Abweichungs-Liste ist ein Fehler.
    abw = _echt(ABW)
    del abw["rechner"]["razer"]
    fehler = _pruefe(tmp_path, abw=abw)
    assert [(f.art, f.rechner) for f in fehler] == [("rechner_fehlt", "razer")]
    abw = _echt(ABW)
    abw["rechner"]["razer"] = []  # leere Liste ist gueltig
    assert _pruefe(tmp_path, abw=abw) == []


def test_pruefen_exit_codes(tmp_path, capsys):
    assert kar.main(["pruefen"]) == 0
    s, a, r = _schreibe(tmp_path)
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 0
    # unbegruendete Abweichung (grund leer): Exit 5, Fehlerart steht in der Ausgabe
    abw = _echt(ABW)
    abw["rechner"]["hans-mini"][0]["grund"] = ""
    s, a, r = _schreibe(tmp_path, abw=abw)
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 5
    assert "grund" in capsys.readouterr().out
    # fehlende Datei und kaputtes JSON: Exit 5 statt Traceback
    assert kar.main(["pruefen", "--soll", str(tmp_path / "gibtsnicht.json"), "--abweichungen", str(a)]) == 5
    s.write_text("{kaputt", encoding="utf-8")
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 5
    s.write_text("[1, 2]", encoding="utf-8")
    assert kar.main(["pruefen", "--soll", str(s), "--abweichungen", str(a)]) == 5
    # unbekannter Unterbefehl: 2 bleibt argparse
    with pytest.raises(SystemExit) as ende:
        kar.main(["gibtsnicht"])
    assert ende.value.code == 2
    # echter Aufruf als Programm auf den echten Dateien
    lauf = subprocess.run([sys.executable, str(WURZEL / "scripts" / "ks_abgleich_rechner.py"), "pruefen"],
                          cwd=WURZEL, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          timeout=60, **verborgen_kwargs())  # H6: Hänger endet als roter Test
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr


def test_ausgabe_ersatzzeichen_bleibt_exit_5(tmp_path):
    # Runde 5 j: ein einzelnes Ersatzzeichen (\ud800) in einer id liess print() mit Exit 1 abstuerzen.
    soll = _echt(SOLL)
    _zeile(soll, "programm:Git.Git", None)["id"] = "programm:A\ud800B"
    soll["schichten"]["grund"]["programme"][0]["quelle"] = ""
    s, a, r = _schreibe(tmp_path, soll=soll)
    lauf = subprocess.run(
        [sys.executable, str(WURZEL / "scripts" / "ks_abgleich_rechner.py"), "pruefen",
         "--soll", str(s), "--abweichungen", str(a)],
        cwd=WURZEL, capture_output=True, stdin=subprocess.DEVNULL,
        timeout=60, **verborgen_kwargs())  # H6: Haenger endet als roter Test
    assert lauf.returncode == 5, lauf.stdout + lauf.stderr
    assert b"Traceback" not in lauf.stderr
    assert b"programm:A" in lauf.stdout


def test_soll_datei_heisst_wie_rechner_json(tmp_path):
    # Runde 5 k: eine Soll-Datei namens rechner.json galt als Quelle des Lesefehlers der echten rechner.json
    # und schaltete die Gegenpruefung der Abweichungen ab.
    ordner_soll = tmp_path / "soll"
    ordner_cfg = tmp_path / "cfg"
    ordner_soll.mkdir()
    ordner_cfg.mkdir()
    abw = _echt(ABW)
    abw["rechner"]["hans-mini"][0]["id"] = "mcp:gibtsnicht"
    soll_pfad = ordner_soll / "rechner.json"
    soll_pfad.write_text(json.dumps(_echt(SOLL)), encoding="utf-8")
    abw_pfad = tmp_path / "abw.json"
    abw_pfad.write_text(json.dumps(abw), encoding="utf-8")
    rechner_pfad = ordner_cfg / "rechner.json"
    rechner_pfad.write_text("{kaputt", encoding="utf-8")
    fehler = kar.pruefe(soll_pfad=soll_pfad, abw_pfad=abw_pfad, rechner_pfad=rechner_pfad)
    assert sorted(f.art for f in fehler) == ["abweichung_id", "datei"]


# --------------------------------------------------------------------------- #
# RV-4-W2-2 (#4646): Ist-Erhebung am eigenen Rechner. Alle Programme (winget, powershell, gh, orca) sind
# Ersatz-Funktionen fuer subprocess.run; die echte Einstellungs-Datei wird nie geoeffnet (Attrappe in tmp_path).
# Bau-Schritt 0 (echte Antworten): docs/belege/rechnerverbund/rv4_w2/bau_schritt0.md
# --------------------------------------------------------------------------- #
# H4: kein eigenes sys.path-Einfuegen; das Modul scripts.ks_abgleich_rechner (oben importiert) legt scripts/ selbst auf sys.path.
import worker_systemzustand as wz  # noqa: E402

GEHEIM = "GEHEIM-PLATZHALTER-4646"
NICHTS_GEFUNDEN = 2316632084  # 0x8A150014, bau_schritt0.md (a): winget list ohne Treffer
WINGET_TREFFER = "Name Id      Version Available Source\r\n-------------------------------------\r\nGit  Git.Git 2.54.0  2.56.1.2  winget\r\n"


def _fragen(**teile):
    # RV-6-W4 E1: anmeldung ist eine Liste von Programm-Namen (Ja/Nein wird Liste); RV-6-W2 E3: befehle ist eine Liste.
    fragen = {"programme": [], "befehle": [], "aufgaben": [], "pfade": [], "einstellungen": [], "ablage": False, "anmeldung": []}
    fragen.update(teile)
    return fragen


class Prozess:
    """Attrappe fuer subprocess.Popen: fester Exit-Code, stdout nur bei PIPE (als BytesIO)."""

    def __init__(self, argv, code, roh, kw):
        self.args = argv
        self.returncode = code
        self.stdout = io.BytesIO(roh or b"") if kw.get("stdout") == subprocess.PIPE else None

    def wait(self, timeout=None):
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        pass


def _ersatz(monkeypatch, antworten):
    """Ersetzt subprocess.Popen: antworten[programmname](argv) -> (exit, stdout-Text oder None) oder wirft OSError."""
    aufrufe = []

    def fake(argv, **kw):
        aufrufe.append((list(argv), kw))
        code, text = antworten[Path(argv[0]).stem.lower()](list(argv))
        return Prozess(argv, code, None if text is None else text.encode("utf-8"), kw)

    monkeypatch.setattr(subprocess, "Popen", fake)
    return aufrufe


def _ersatz_anmeldung(monkeypatch, antworten, pfade=None):
    """Ersetzt subprocess.Popen und shutil.which (nie ein echtes Programm): antworten[programm](argv) ->
    (exit, stdout-Text, stderr-Text); stderr haengt nur dann an stdout, wenn der Aufruf stderr=subprocess.STDOUT
    verlangt. `pfade[programm]` ist der which-Treffer (Vorgabe C:/ersatz/<name>.CMD), None = nicht gefunden."""
    aufrufe = []
    pfade = {} if pfade is None else pfade

    def which(name):
        return pfade.get(name, "C:/ersatz/%s.CMD" % name)

    def fake(argv, **kw):
        aufrufe.append((list(argv), kw))
        programm = Path(argv[0]).stem.lower()
        assert programm in antworten, "unerwarteter Programmaufruf: " + programm
        code, aus, fehl = antworten[programm](list(argv))
        text = "" if aus is None else aus
        if kw.get("stderr") is subprocess.STDOUT and fehl:
            text += fehl
        return Prozess(argv, code, text.encode("utf-8"), kw)

    monkeypatch.setattr(subprocess, "Popen", fake)
    monkeypatch.setattr(shutil, "which", which)
    return aufrufe


def _ist(ergebnis):
    return {z["id"]: z["ist"] for z in ergebnis}


def _kein_geheimnis(ergebnis, capsys):
    gesehen = capsys.readouterr()
    assert GEHEIM not in json.dumps(ergebnis) + gesehen.out + gesehen.err


def test_programm_ist_je_zeile(monkeypatch):
    # Faengt: Treffer nur an Exit 0 festgemacht, ID-Teilstring statt eigener Spalte, fehlendes --exact.
    def winget(argv):
        pid = argv[argv.index("--id") + 1]
        if pid == "Git.Git":
            return 0, WINGET_TREFFER
        if pid == "Teil.Treffer":
            return 0, "Name Id\r\n--------\r\nX  Git.Git.Extra 1\r\n"  # Exit 0, ID nur als Teil einer anderen Spalte
        return NICHTS_GEFUNDEN, "No installed package found matching input criteria.\r\n"

    aufrufe = _ersatz(monkeypatch, {"winget": winget})
    ergebnis = kar.sammle(_fragen(programme=["Git.Git", "GitHub.cli"]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"programm:Git.Git": "vorhanden", "programm:GitHub.cli": "fehlt"}
    assert [z["lage"] for z in ergebnis] == ["gemessen", "gemessen"]
    for argv, _ in aufrufe:
        assert argv[:2] == ["winget", "list"]
        assert {"--exact", "--accept-source-agreements", "--disable-interactivity"} <= set(argv)
    # ID nur als Teil einer anderen Spalte, Exit 0: kein Treffer, aber auch kein "fehlt" (Messfehler)
    ergebnis = kar.sammle(_fragen(programme=["Teil.Treffer"]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"programm:Teil.Treffer": None}


def test_winget_messfehler_ist_nie_fehlt(monkeypatch):
    # Faengt: unbekannter Exit, nicht startbares winget oder leere Ausgabe als "fehlt" (Lehre Stufe 0, Lauf 10/#24).
    def winget_exit1(argv):
        pid = argv[argv.index("--id") + 1]
        return (0, WINGET_TREFFER) if pid == "Git.Git" else (1, "irgendein Fehler")

    def winget_weg(argv):
        raise FileNotFoundError("winget")

    for ersatz in (winget_exit1, winget_weg, lambda argv: (0, "")):
        _ersatz(monkeypatch, {"winget": ersatz})
        ergebnis = kar.sammle(_fragen(programme=["Git.Git", "GitHub.cli"]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"programm:Git.Git": None, "programm:GitHub.cli": None}, ersatz
        assert {z["lage"] for z in ergebnis} == {"nicht_messbar"}
        assert all(z["hinweis"] for z in ergebnis)


def test_aufgaben_ist_aus_bestand(monkeypatch, capsys):
    # Faengt: eigene Get-ScheduledTask-Abfrage statt Bestand, Status "fehler" als "fehlt", Fehlertext im Ergebnis,
    # Vertragsbruch der Ausgabe als Urteil.
    namen = ["KS-A", "KS-B", "KS-C"]
    eintrag = {"zustand": "Ready", "aktiv": True, "batterie_sperre": False, "letzte": None, "ergebnis": 0, "fehler": None}
    antwort = {"anmeldung": None, "aufgaben": [
        {"name": "KS-A", "status": "ok", **eintrag},
        {"name": "KS-B", "status": "fehlt", **eintrag},
        {"name": "KS-C", "status": "fehler", **{**eintrag, "fehler": GEHEIM}},
    ]}
    aufrufe = _ersatz(monkeypatch, {"powershell": lambda argv: (0, json.dumps(antwort))})
    ergebnis = kar.sammle(_fragen(aufgaben=namen), wurzel=WURZEL)
    assert _ist(ergebnis) == {"routine:KS-A": "vorhanden", "routine:KS-B": "fehlt", "routine:KS-C": None}
    assert wz.abfrage_text(namen) in aufrufe[0][0]
    _kein_geheimnis(ergebnis, capsys)
    for ersatz in (lambda argv: (0, "kein json"), lambda argv: (1, json.dumps(antwort)),
                   lambda argv: (0, json.dumps({"anmeldung": None, "aufgaben": []}))):
        _ersatz(monkeypatch, {"powershell": ersatz})
        ergebnis = kar.sammle(_fragen(aufgaben=namen), wurzel=WURZEL)
        assert set(_ist(ergebnis).values()) == {None}


def test_mcp_ist_nur_namen(monkeypatch, capsys):
    # Faengt: Uebernahme von mehr als den Dienst-Namen aus der Antwort von `orca mcp list --json`.
    server = [{"id": GEHEIM + "-id", "name": "fal", "transport": GEHEIM + "-transport", "pluginKey": GEHEIM, "agentsOff": [GEHEIM],
               "enabledForNewWorkspaces": True, "enabledWorkspaceCount": 1, "disabledWorkspaceCount": 0},
              {"id": "x2", "name": "notion", "transport": "http", GEHEIM: GEHEIM}]
    antwort = {"id": "r", "ok": True, "result": {"servers": server}, "_meta": {"runtimeId": GEHEIM}}
    soll = {"schichten": {"grund": {}, "verbund": {"mcp": [
        {"id": "mcp:fal", "soll": "vorhanden", "quelle": "q"}, {"id": "mcp:gibtsnicht", "soll": "vorhanden", "quelle": "q"}, {"id": "mcp:http", "soll": "fehlt", "quelle": "q"}, {"id": "mcp:x2", "soll": "fehlt", "quelle": "q"}]}},
        "rechner": {"x": {}}}
    aufrufe = _ersatz(monkeypatch, {"orca": lambda argv: (0, json.dumps(antwort))})
    ergebnis = kar.ist_lokal(soll, "x", wurzel=WURZEL)
    assert _ist(ergebnis) == {"mcp:fal": "vorhanden", "mcp:gibtsnicht": "fehlt", "mcp:http": "fehlt", "mcp:x2": "fehlt"}  # http/x2 stehen nur in transport/id
    assert Path(aufrufe[0][0][0]).stem.lower() == "orca"  # voller Pfad je nach Suchweg (siehe test_mcp_orca_suchweg)
    assert aufrufe[0][0][1:] == ["mcp", "list", "--environment", "local", "--json"]
    _kein_geheimnis(ergebnis, capsys)
    for ersatz in (lambda argv: (0, "kein json"), lambda argv: (0, json.dumps({"ok": False})),
                   lambda argv: (1, json.dumps(antwort)), lambda argv: (0, json.dumps({"ok": True, "result": {}}))):
        _ersatz(monkeypatch, {"orca": ersatz})
        assert set(_ist(kar.ist_lokal(soll, "x", wurzel=WURZEL)).values()) == {None}


def test_einstellung_datei_fehlt_und_unlesbar(tmp_path, monkeypatch):
    # Fehlen ist messbar; Verzeichnis und kaputtes JSON sind Messfehler.
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    kaputt = tmp_path / "kaputt.json"
    kaputt.write_text('{"autoCompactWindow":', encoding="utf-8")
    for ort, ist, lage in ((tmp_path / "fehlt.json", "fehlt", "gemessen"),
                           (tmp_path, None, "nicht_messbar"),
                           (kaputt, None, "nicht_messbar")):
        frage = _fragen(einstellungen=[{"id": "einstellung:autoCompactWindow", "ort": str(ort),
                                        "schluessel": "autoCompactWindow"}])
        zeile = kar.sammle(frage, wurzel=WURZEL)[0]
        assert zeile["ist"] == ist
        assert zeile["lage"] == lage


def test_einstellung_nur_der_wert(tmp_path, monkeypatch, capsys):
    # Faengt: Ausgabe von env-Block, Dateiinhalt oder Parser-Fehlertext (Auflage Halt 2); Attrappe, nie die echte Datei.
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)  # sonst gewinnt die Prozess-Umgebung vor der Attrappe
    datei = tmp_path / "settings.json"

    def frage(ort):
        return _fragen(einstellungen=[{"id": "einstellung:autoCompactWindow", "ort": str(ort), "schluessel": "autoCompactWindow"}])

    # Attrappe ohne env-Block (Bau-Auflage): ein neutraler Schluessel mit Platzhalterwert darf nirgends erscheinen
    datei.write_text(json.dumps({"fremder_schluessel": GEHEIM, "autoCompactWindow": 1000000}), encoding="utf-8")
    ergebnis = kar.sammle(frage(datei), wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": 1000000}
    _kein_geheimnis(ergebnis, capsys)
    datei.write_text(json.dumps({"fremder_schluessel": GEHEIM}), encoding="utf-8")  # lesbar, Schluessel fehlt
    ergebnis = kar.sammle(frage(datei), wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": "fehlt"}
    assert ergebnis[0]["lage"] == "gemessen"
    _kein_geheimnis(ergebnis, capsys)
    datei.write_text(json.dumps({"autoCompactWindow": {"tief": GEHEIM}}), encoding="utf-8")  # Wert kein einfacher Wert
    ergebnis = kar.sammle(frage(datei), wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": None}
    _kein_geheimnis(ergebnis, capsys)
    datei.write_text('{"fremder_schluessel": "%s"' % GEHEIM, encoding="utf-8")  # abgeschnitten, kein JSON
    ergebnis = kar.sammle(frage(datei), wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": None}
    _kein_geheimnis(ergebnis, capsys)
    # Plan RV-6-W5 E1: fehlende Datei ist kein Messfehler.
    ergebnis = kar.sammle(frage(tmp_path / "gibtsnicht.json"), wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": "fehlt"}
    # Umgebungsvariable im Ort wird am Rechner aufgeloest; unaufgeloest bleibt es nicht messbar
    datei.write_text(json.dumps({"autoCompactWindow": 5}), encoding="utf-8")
    monkeypatch.setenv("KS_TEST_PROFIL", str(tmp_path))
    ergebnis = kar.sammle(frage("%KS_TEST_PROFIL%" + os.sep + "settings.json"), wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": 5}
    monkeypatch.delenv("KS_TEST_PROFIL")
    ergebnis = kar.sammle(frage("%KS_TEST_PROFIL%" + os.sep + "settings.json"), wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": None}


def test_compact_umgebung_vor_datei(tmp_path, monkeypatch, capsys):
    # Faengt: Datei-Schluessel schlaegt die Prozess-Umgebung; "1M" wird nicht als 1000000 gelesen.
    datei = tmp_path / "settings.json"
    datei.write_text(json.dumps({"autoCompactWindow": 7}), encoding="utf-8")
    frage = _fragen(einstellungen=[{"id": "einstellung:autoCompactWindow", "ort": str(datei),
                                    "schluessel": "autoCompactWindow"}])
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1M")
    ergebnis = kar.sammle(frage, wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": 1000000}
    assert ergebnis[0]["lage"] == "gemessen"
    _kein_geheimnis(ergebnis, capsys)
    # Umgebung gewinnt auch ohne lesbare Datei
    ergebnis = kar.sammle(_fragen(einstellungen=[{"id": "einstellung:autoCompactWindow",
                                                    "ort": str(tmp_path / "gibtsnicht.json"),
                                                    "schluessel": "autoCompactWindow"}]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": 1000000}
    assert ergebnis[0]["lage"] == "gemessen"


def test_compact_nur_datei_und_nirgends(tmp_path, monkeypatch):
    # Faengt: leerer Umgebungswert gilt als gesetzter Wert; ohne Umgebung kein Datei-Schluessel gelesen;
    # der Datei-Wert wird unveraendert gemeldet (kein Nachlesen der Form); fehlender Schluessel meldet "fehlt".
    datei = tmp_path / "settings.json"
    frage = _fragen(einstellungen=[{"id": "einstellung:autoCompactWindow", "ort": str(datei),
                                    "schluessel": "autoCompactWindow"}])
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    datei.write_text(json.dumps({"autoCompactWindow": "1M"}), encoding="utf-8")
    ergebnis = kar.sammle(frage, wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": "1M"}
    assert ergebnis[0]["lage"] == "gemessen"
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "")  # leer = nicht gesetzt, Datei gilt
    assert _ist(kar.sammle(frage, wurzel=WURZEL)) == {"einstellung:autoCompactWindow": "1M"}
    datei.write_text(json.dumps({"fremder_schluessel": GEHEIM}), encoding="utf-8")  # Schlüssel nirgends gesetzt
    ergebnis = kar.sammle(frage, wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": "fehlt"}
    assert ergebnis[0]["lage"] == "gemessen"


def test_compact_ungueltig_nie_fehlt(tmp_path, monkeypatch, capsys):
    # Faengt: ungueltige Umgebungsform faellt still auf die Datei zurueck oder meldet "fehlt"; falsch typisierter
    # Datei-Wert (kein int, Text oder bool) wird gemeldet oder "fehlt"; der Hinweis nennt die Quelle und gibt keinen
    # ungueltigen Wert weiter.
    datei = tmp_path / "settings.json"
    frage = _fragen(einstellungen=[{"id": "einstellung:autoCompactWindow", "ort": str(datei),
                                    "schluessel": "autoCompactWindow"}])
    datei.write_text(json.dumps({"autoCompactWindow": 1000000}), encoding="utf-8")
    for roh in (GEHEIM, "1.5", "0", "2M"):
        monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", roh)
        ergebnis = kar.sammle(frage, wurzel=WURZEL)
        assert _ist(ergebnis) == {"einstellung:autoCompactWindow": None}, roh
        assert ergebnis[0]["lage"] == "nicht_messbar" and ergebnis[0]["hinweis"]
        assert "Umgebung" in ergebnis[0]["hinweis"] and "Datei" not in ergebnis[0]["hinweis"]
        _kein_geheimnis(ergebnis, capsys)
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    for wert in (1.5, None, [1], {"tief": GEHEIM}):
        datei.write_text(json.dumps({"autoCompactWindow": wert}), encoding="utf-8")
        ergebnis = kar.sammle(frage, wurzel=WURZEL)
        assert _ist(ergebnis) == {"einstellung:autoCompactWindow": None}, wert
        assert ergebnis[0]["lage"] == "nicht_messbar" and "Datei" in ergebnis[0]["hinweis"]
        _kein_geheimnis(ergebnis, capsys)


def test_compact_dateiwert_unveraendert(tmp_path, monkeypatch, capsys):
    # Nachtrag Runde 2: Der Wert aus settings.json kommt unveraendert als Ist an (int, Text, bool) und ergibt im
    # Vergleich gegen das Soll 1000000 eine unbegruendete Abweichung, nie "gleich" und nie "nicht messbar".
    # Fehlt der Leser im Klon, misst eine leere Umgebung die Datei weiter; nur der Umgebungs-Zweig verliert die Zeile.
    datei = tmp_path / "settings.json"
    frage = _fragen(einstellungen=[{"id": "einstellung:autoCompactWindow", "ort": str(datei),
                                    "schluessel": "autoCompactWindow"}])
    zeilen = [{"id": "einstellung:autoCompactWindow", "soll": 1000000, "quelle": "q"}]
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    for wert in ("1000000", "1M", 2000000, 0, True):
        datei.write_text(json.dumps({"autoCompactWindow": wert}), encoding="utf-8")
        ergebnis = kar.sammle(frage, wurzel=WURZEL)
        assert _ist(ergebnis) == {"einstellung:autoCompactWindow": wert}, wert
        assert ergebnis[0]["lage"] == "gemessen" and ergebnis[0]["hinweis"] is None
        rows, hinweise, anmeldungen = kar._vergleiche(zeilen, ergebnis, {}, {})
        assert rows[0]["status"] == "unbegruendet", wert
        assert hinweise == [] and anmeldungen == []
        _kein_geheimnis(ergebnis, capsys)
    datei.write_text(json.dumps({"autoCompactWindow": 1000000}), encoding="utf-8")
    monkeypatch.setitem(sys.modules, "kontext_fuellstand", None)  # alter Klon ohne den Leser
    for umgebung in ("", None):
        if umgebung is None:
            monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
        else:
            monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", umgebung)
        ergebnis = kar.sammle(frage, wurzel=WURZEL)
        assert _ist(ergebnis) == {"einstellung:autoCompactWindow": 1000000}
        assert ergebnis[0]["lage"] == "gemessen"
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1M")
    ergebnis = kar.sammle(frage, wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": None}
    assert ergebnis[0]["lage"] == "nicht_messbar"
    assert "Umgebung" in ergebnis[0]["hinweis"] and "1M" not in ergebnis[0]["hinweis"]
    _kein_geheimnis(ergebnis, capsys)


def test_compact_nur_ein_schluessel_angefasst(tmp_path, monkeypatch, capsys):
    # Faengt (Bau-Auflage Halt 2): Lesen des env-Blocks oder eines fremden Schluessels aus settings.json.
    # Attrappe ohne env-Block; json.load liefert ein Objekt, das jeden Zugriff mitschreibt und Durchlaufen abweist.
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    zugegriffe = []

    class Protokoll(dict):
        def __contains__(self, schluessel):
            zugegriffe.append(("in", schluessel))
            return dict.__contains__(self, schluessel)

        def __getitem__(self, schluessel):
            zugegriffe.append(("[]", schluessel))
            return dict.__getitem__(self, schluessel)

        def __iter__(self):
            raise AssertionError("Datei durchlaufen")

        def keys(self):
            raise AssertionError("Datei durchlaufen")

        def items(self):
            raise AssertionError("Datei durchlaufen")

        def values(self):
            raise AssertionError("Datei durchlaufen")

        def get(self, schluessel, *args):
            zugegriffe.append(("get", schluessel))
            return dict.get(self, schluessel, *args)

    daten = Protokoll({"fremder_schluessel": GEHEIM, "autoCompactWindow": 1000000})
    assert "env" not in dict.keys(daten)  # Attrappe ohne env-Block
    datei = tmp_path / "settings.json"
    datei.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(kar.json, "load", lambda datei: daten)
    frage = _fragen(einstellungen=[{"id": "einstellung:autoCompactWindow",
                                    "ort": str(datei), "schluessel": "autoCompactWindow"}])
    ergebnis = kar.sammle(frage, wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:autoCompactWindow": 1000000}
    arten = {art for art, _ in zugegriffe}
    assert zugegriffe and {schluessel for _, schluessel in zugegriffe} == {"autoCompactWindow"}
    assert arten and arten <= {"in", "[]", "get"}  # jede korrekte Zugriffsart erlaubt, kein anderer Schluessel
    _kein_geheimnis(ergebnis, capsys)


def test_gh_anmeldung_nur_exit_code(monkeypatch, capsys):
    # Faengt: Lesen oder Weitergeben der gh-Ausgabe; Exit 1 ohne Abmelde-Text als "Anmeldung offen" (Plan Abschnitt f).
    # RV-6-W4 E1: anmeldung ist eine Liste; gh liest beide Stroeme zusammen im Speicher, nur Exit 1 mit Abmelde-Text ist offen.
    for code, text, erwartet, hinweis in ((0, "Logged in " + GEHEIM, "vorhanden", None),
                                          (1, "Logged in " + GEHEIM, None, kar.HINWEIS_ANTWORT_UNPASSEND)):
        aufrufe = _ersatz(monkeypatch, {"gh": lambda argv, c=code, t=text: (c, t)})
        ergebnis = kar.sammle(_fragen(anmeldung=["gh"]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"anmeldung:gh": erwartet}
        assert ergebnis[0]["lage"] == ("gemessen" if erwartet else "nicht_messbar")
        assert ergebnis[0]["hinweis"] == hinweis
        argv, kw = aufrufe[0]
        assert argv == ["gh", "auth", "status"]
        assert kw["stdout"] is subprocess.PIPE and kw["stderr"] is subprocess.STDOUT
        _kein_geheimnis(ergebnis, capsys)


def test_ablage_ort_aus_bestand(tmp_path, monkeypatch):
    # Faengt: eine zweite Ortsableitung statt basis() und _ablage() aus ticket_sitzung (#4611).
    import ticket_sitzung
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "wt"))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "fremd"))
    ergebnis = kar.sammle(_fragen(ablage=True), wurzel=WURZEL)
    assert _ist(ergebnis) == {"ablage:worktrees": (tmp_path / "wt").resolve().as_posix(),
                              "ablage:fremd": (tmp_path / "fremd").resolve().as_posix()}
    assert _ist(ergebnis)["ablage:fremd"] == ticket_sitzung._ablage().as_posix()
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "anders"))
    assert _ist(kar.sammle(_fragen(ablage=True), wurzel=WURZEL))["ablage:worktrees"] == (tmp_path / "anders").resolve().as_posix()


def test_pfad_ist(tmp_path):
    # Faengt: Ordner/Datei verwechselt, Fehlen als Fehler, falsche Art als "vorhanden".
    (tmp_path / "ordner").mkdir()
    (tmp_path / "datei.txt").write_text("x", encoding="utf-8")

    def pfad(name, art, rel):
        return {"id": "pfad:" + name, "art": art, "pfad": str(tmp_path / rel)}

    fragen = _fragen(pfade=[pfad("o_ok", "ordner", "ordner"), pfad("o_weg", "ordner", "weg"),
                            pfad("o_datei", "ordner", "datei.txt"), pfad("d_ok", "datei", "datei.txt"),
                            pfad("d_weg", "datei", "weg.txt"), pfad("d_ordner", "datei", "ordner")])
    ergebnis = kar.sammle(fragen, wurzel=WURZEL)
    assert _ist(ergebnis) == {"pfad:o_ok": "vorhanden", "pfad:o_weg": "fehlt", "pfad:o_datei": "ist datei",
                              "pfad:d_ok": "vorhanden", "pfad:d_weg": "fehlt", "pfad:d_ordner": "ist ordner"}
    assert {z["lage"] for z in ergebnis} == {"gemessen"}


def test_befehl_vorhanden_und_fehlt(monkeypatch):
    # Faengt: falsches "vorhanden"/"fehlt" eines Befehls; ein Programmstart statt shutil.which.
    # Nicht gefangen: ob der Befehl auf einem echten Rechner im PATH liegt oder laeuft.
    aufrufe = _ersatz(monkeypatch, {})  # jeder Popen-Aufruf waere hier ein Fehler

    def which(name):
        return {"codex": "C:/ersatz/codex.CMD"}.get(name)

    monkeypatch.setattr(shutil, "which", which)
    ergebnis = kar.sammle(_fragen(befehle=["codex", "cswap"]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"befehl:codex": "vorhanden", "befehl:cswap": "fehlt"}
    assert {z["lage"] for z in ergebnis} == {"gemessen"}
    assert aufrufe == []


# --------------------------------------------------------------------------- #
# RV-6-W2 E4 (#4648): Python-Pakete gegen requirements-worker.txt
# --------------------------------------------------------------------------- #
def _python_im_path(monkeypatch):
    # Ersetzt shutil.which fuer die Paket-Zeile: "python" trifft sys.executable, andere Namen fehlen.
    monkeypatch.setattr(shutil, "which", lambda name: sys.executable if name == "python" else None)


def _paket_fragen(pakete, zid="pypaket:requirements-worker.txt"):
    return _fragen(pakete=[{"id": zid, "pakete": pakete}])


def test_pypaket_fehlt_und_anders(monkeypatch):
    # Faengt: falsches "vorhanden"/"fehlt", fremde Version im Text, unsaubere Version mit Text, Paket fehlt in der
    # Meldung, falsche Reihenfolge (anders vor fehlt). Nicht gefangen: ob Pakete sich laden lassen.
    _python_im_path(monkeypatch)
    versionen = {"anderspkg": "2.0", "frei": "9.0", "filelock": "3.32.6", "plus": "1.0+abc", "schmutz": "5.0; x",
                 "datei": "1.0"}

    def version(name):
        if name not in versionen:
            raise importlib.metadata.PackageNotFoundError(name)
        return versionen[name]

    monkeypatch.setattr(importlib.metadata, "version", version)
    ergebnis = kar.sammle(_paket_fragen([
        {"name": "anderspkg", "pin": "1.0"},
        {"name": "tzdata", "pin": "2026.3"},
        {"name": "frei", "pin": None},
        {"name": "weg2", "pin": "1.1"},
        {"name": "filelock", "pin": "4.3.0"},
        {"name": "plus", "pin": "1.0"},
        {"name": "schmutz", "pin": "5.0"},
        {"name": "datei", "pin": "1.0"},
    ]), wurzel=WURZEL)
    erwartet = "fehlt: tzdata, weg2; anders: anderspkg 2.0, filelock 3.32.6, plus 1.0+abc, schmutz"
    assert _ist(ergebnis) == {"pypaket:requirements-worker.txt": erwartet}
    assert ergebnis[0]["lage"] == "gemessen" and ergebnis[0]["hinweis"] is None
    # Festlegung 2: der Ist-Text kommt unveraendert durch _fern_ist_form().
    roh = kar._fern_ist_form([{"id": "pypaket:requirements-worker.txt", "ist": erwartet, "lage": "gemessen",
                              "hinweis": None}])
    assert roh["pypaket:requirements-worker.txt"]["ist"] == erwartet
    # alles da und in der Pin-Fassung, ein ungepinntes Paket zaehlt als vorhanden
    monkeypatch.setattr(importlib.metadata, "version", lambda name: {"alpha": "1.0", "beta": "2.0"}[name])
    ergebnis = kar.sammle(_paket_fragen([{"name": "alpha", "pin": "1.0"}, {"name": "beta", "pin": None}]),
                          wurzel=WURZEL)
    assert _ist(ergebnis) == {"pypaket:requirements-worker.txt": "vorhanden"}
    assert ergebnis[0]["lage"] == "gemessen" and ergebnis[0]["hinweis"] is None


def test_pypaket_fremde_form_oder_datei_nicht_messbar(tmp_path, monkeypatch):
    # Faengt: fremde Form, fehlende/unlesbare/leere Datei oder falscher Dateiname als "vorhanden"; Inhalt der Datei
    # im Hinweis; anderer Fehler oder eine Version, die kein Text ist, als "fehlt" oder mit Fremdtext.
    monkeypatch.setattr(kar, "WURZEL", tmp_path)

    def soll_mit(*ids):
        return {"schichten": {"grund": {}, "verbund": {"programme": [
            {"id": zid, "soll": "vorhanden", "quelle": "q"} for zid in ids]}}, "rechner": {"x": {}}}

    for zid in ("pypaket:pakete.txt", "pypaket:../requirements-worker.txt", "pypaket:requirements-fehlt.txt"):
        fragen, vorab = kar.fragen_aus_soll(soll_mit(zid), "x", RECHNER)
        assert fragen["pakete"] == [] and set(vorab) == {zid}, zid
        assert vorab[zid] and GEHEIM not in vorab[zid], zid
    # unlesbar: ein Ordner statt Datei
    (tmp_path / "requirements-ordner.txt").mkdir()
    fragen, vorab = kar.fragen_aus_soll(soll_mit("pypaket:requirements-ordner.txt"), "x", RECHNER)
    assert fragen["pakete"] == [] and set(vorab) == {"pypaket:requirements-ordner.txt"}
    # fremde Form: Inline-Kommentar, Vergleichszeichen, Text davor, Leerzeichen um ==, doppelte ==, fremdes Zeichen
    datei = tmp_path / "requirements-worker.txt"
    for roh in ("vulture==2.16 # " + GEHEIM, "vulture>=2.16", "-r requirements-other.txt",
                "vulture == 2.16", "vulture==2.16 extra", "vulture==2.16==3", "fremd==1.0@x"):
        datei.write_text(roh + "\n", encoding="utf-8")
        fragen, vorab = kar.fragen_aus_soll(soll_mit("pypaket:requirements-worker.txt"), "x", RECHNER)
        assert fragen["pakete"] == [], roh
        assert set(vorab) == {"pypaket:requirements-worker.txt"} and GEHEIM not in vorab["pypaket:requirements-worker.txt"]
    # Datei ohne Paket-Zeile (nur Kommentare und Leerzeilen) ist nicht messbar, nie "vorhanden"
    datei.write_text("# Kommentar " + GEHEIM + "\n\n   \n\t# noch einer\n", encoding="utf-8")
    fragen, vorab = kar.fragen_aus_soll(soll_mit("pypaket:requirements-worker.txt"), "x", RECHNER)
    assert fragen["pakete"] == [] and set(vorab) == {"pypaket:requirements-worker.txt"}
    assert "Paket-Zeile" in vorab["pypaket:requirements-worker.txt"]
    assert GEHEIM not in vorab["pypaket:requirements-worker.txt"]
    # Festlegung 4: anderer Fehler und Version, die kein Text ist, machen die Zeile nicht messbar, nur der Typname;
    # der Fehler bleibt auf diese Zeile begrenzt.
    _python_im_path(monkeypatch)

    def version(name):
        if name == "kaputt":
            raise RuntimeError(GEHEIM)
        return "1.0"

    monkeypatch.setattr(importlib.metadata, "version", version)
    fragen = _fragen(pakete=[
        {"id": "pypaket:requirements-a.txt", "pakete": [{"name": "kaputt", "pin": "1.0"}]},
        {"id": "pypaket:requirements-b.txt", "pakete": [{"name": "gut", "pin": "1.0"}]},
    ])
    ergebnis = kar.sammle(fragen, wurzel=WURZEL)
    assert _ist(ergebnis) == {"pypaket:requirements-a.txt": None, "pypaket:requirements-b.txt": "vorhanden"}
    assert ergebnis[0]["lage"] == "nicht_messbar"
    assert "RuntimeError" in ergebnis[0]["hinweis"] and GEHEIM not in ergebnis[0]["hinweis"]
    monkeypatch.setattr(importlib.metadata, "version", lambda name: 123)
    ergebnis = kar.sammle(_paket_fragen([{"name": "x", "pin": "1.0"}]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"pypaket:requirements-worker.txt": None}
    assert ergebnis[0]["lage"] == "nicht_messbar"
    assert "int" in ergebnis[0]["hinweis"] and "123" not in ergebnis[0]["hinweis"]


def test_pypaket_namen_kommen_aus_der_datei(tmp_path, monkeypatch):
    # Faengt: fest verdrahtete Paket-Liste statt Lesen der Datei aus WURZEL; Pin verloren oder falsch getrennt;
    # nur requirements-worker.txt lesbar statt jeder Datei requirements-*.txt im Wurzelordner.
    monkeypatch.setattr(kar, "WURZEL", tmp_path)
    (tmp_path / "requirements-worker.txt").write_text(
        "# Kopf\n\nalpha==1.2\nbeta\n  # ganze Zeile\n\ngamma==3.0\n", encoding="utf-8")
    (tmp_path / "requirements-zusatz.txt").write_text("delta==4.0\n", encoding="utf-8")
    soll = {"schichten": {"grund": {}, "verbund": {"programme": [
        {"id": "pypaket:requirements-worker.txt", "soll": "vorhanden", "quelle": "q"},
        {"id": "pypaket:requirements-zusatz.txt", "soll": "vorhanden", "quelle": "q"}]}}, "rechner": {"x": {}}}
    fragen, vorab = kar.fragen_aus_soll(soll, "x", RECHNER)
    assert vorab == {}
    assert fragen["pakete"] == [
        {"id": "pypaket:requirements-worker.txt", "pakete": [
            {"name": "alpha", "pin": "1.2"}, {"name": "beta", "pin": None}, {"name": "gamma", "pin": "3.0"}]},
        {"id": "pypaket:requirements-zusatz.txt", "pakete": [{"name": "delta", "pin": "4.0"}]},
    ]
    _python_im_path(monkeypatch)
    versionen = {"alpha": "1.2", "beta": "9.9", "gamma": "3.0", "delta": "4.0"}
    monkeypatch.setattr(importlib.metadata, "version", lambda name: versionen[name])
    assert _ist(kar.sammle(fragen, wurzel=WURZEL)) == {
        "pypaket:requirements-worker.txt": "vorhanden", "pypaket:requirements-zusatz.txt": "vorhanden"}


def test_pypaket_anderer_interpreter_nicht_messbar(monkeypatch):
    # Faengt: Urteil oder "fehlt" aus dem laufenden Interpreter, wenn python im PATH fehlt oder anderswohin zeigt;
    # Paketabfrage laeuft trotz falschem Interpreter; Interpreter-Hinweis erscheint fern statt "am Rechner nicht messbar".
    fragen = _paket_fragen([{"name": "alpha", "pin": "1.2"}])
    aufrufe = []

    def version(name):
        aufrufe.append(name)
        return "1.2"

    monkeypatch.setattr(importlib.metadata, "version", version)
    anderer = os.path.join(os.path.dirname(sys.executable), "anderer-python")
    for treffer in (None, anderer):
        monkeypatch.setattr(shutil, "which", lambda name, t=treffer: t if name == "python" else None)
        ergebnis = kar.sammle(fragen, wurzel=WURZEL)
        assert _ist(ergebnis) == {"pypaket:requirements-worker.txt": None}, treffer
        assert ergebnis[0]["lage"] == "nicht_messbar"
        assert ergebnis[0]["hinweis"] == "laufender Interpreter ist nicht das python im PATH"
        assert aufrufe == [], treffer
    roh = kar._fern_ist_form([{"id": "pypaket:requirements-worker.txt", "ist": None, "lage": "nicht_messbar",
                              "hinweis": "laufender Interpreter ist nicht das python im PATH"}])
    assert roh["pypaket:requirements-worker.txt"]["hinweis"] == kar.HINWEIS_NICHT_MESSBAR
    _python_im_path(monkeypatch)
    ergebnis = kar.sammle(fragen, wurzel=WURZEL)
    assert _ist(ergebnis) == {"pypaket:requirements-worker.txt": "vorhanden"}
    assert ergebnis[0]["lage"] == "gemessen" and aufrufe == ["alpha"]


def test_sammler_pfad_nimmt_umgebung_vor_standard(tmp_path, monkeypatch):
    # Faengt: falscher Vorrang der Variable (Standardpfad vor KS_OTELCOL_EXE) oder _exe() des Klons nicht benutzt.
    # Kein Test liest den echten Benutzerordner als Erwartung: Standardpfad zeigt auf tmp_path.
    import otel_collector as otel
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "otel_collector.yaml").write_text("x", encoding="utf-8")
    standard = tmp_path / "standard.exe"
    standard.write_text("x", encoding="utf-8")
    umgebung = tmp_path / "umgebung.exe"
    monkeypatch.setattr(otel, "os", type("Os", (), {"name": "nt", "environ": os.environ})())
    monkeypatch.setattr(otel, "DEFAULT_EXE", str(standard))
    frage = {"id": "pfad:otelcol", "art": "datei", "pfad": "scripts/otel_collector.py:_exe()",
             "soll_aus": "scripts/otel_collector.py:_exe"}
    monkeypatch.setenv("KS_OTELCOL_EXE", str(umgebung))
    assert _ist(kar.sammle(_fragen(pfade=[frage]), wurzel=tmp_path)) == {"pfad:otelcol": "fehlt"}
    umgebung.write_text("x", encoding="utf-8")
    assert _ist(kar.sammle(_fragen(pfade=[frage]), wurzel=tmp_path)) == {"pfad:otelcol": "vorhanden"}
    monkeypatch.delenv("KS_OTELCOL_EXE")
    assert _ist(kar.sammle(_fragen(pfade=[frage]), wurzel=tmp_path)) == {"pfad:otelcol": "vorhanden"}


def test_sammler_modul_nicht_ladbar_nicht_messbar(tmp_path, monkeypatch):
    # Faengt: Ladefehler (auch SystemExit) als "fehlt", Fremdtext im Hinweis, KS_MAIN_ROOT nicht wiederhergestellt.
    # Nicht gefangen: ob ein echtes Modul am Zielrechner ladbar ist.
    frage = {"id": "pfad:otelcol", "art": "datei", "pfad": "scripts/otel_collector.py:_exe()",
             "soll_aus": "scripts/otel_collector.py:_exe"}
    for i, vorher in enumerate((None, "C:/anderer/root")):
        klon = tmp_path / ("k%d" % i)
        (klon / "scripts").mkdir(parents=True)
        (klon / "config").mkdir()
        (klon / "config" / "otel_collector.yaml").write_text("x", encoding="utf-8")
        (klon / "scripts" / "otel_collector.py").write_text("raise SystemExit(%r)\n" % GEHEIM, encoding="utf-8")
        with monkeypatch.context() as m:
            if vorher is None:
                m.delenv("KS_MAIN_ROOT", raising=False)
            else:
                m.setenv("KS_MAIN_ROOT", vorher)
            m.setattr(sys, "path", list(sys.path))
            m.delitem(sys.modules, "otel_collector", raising=False)
            ergebnis = kar.sammle(_fragen(pfade=[frage]), wurzel=klon)
            if vorher is None:
                assert "KS_MAIN_ROOT" not in os.environ
            else:
                assert os.environ.get("KS_MAIN_ROOT") == vorher
        assert _ist(ergebnis) == {"pfad:otelcol": None}, vorher
        assert ergebnis[0]["lage"] == "nicht_messbar"
        assert "SystemExit" in ergebnis[0]["hinweis"] and GEHEIM not in ergebnis[0]["hinweis"]
    # ohne config/otel_collector.yaml im Klon: nicht messbar, ohne Import (sonst startete _haupt_ordner() git)
    klon = tmp_path / "ohne_yaml"
    (klon / "scripts").mkdir(parents=True)
    marke = klon / "importiert.txt"
    (klon / "scripts" / "otel_collector.py").write_text(
        "from pathlib import Path\nPath(%r).write_text('x', encoding='utf-8')\ndef _exe():\n    return 'C:/x'\n"
        % str(marke), encoding="utf-8")
    with monkeypatch.context() as m:
        m.setattr(sys, "path", list(sys.path))
        m.delitem(sys.modules, "otel_collector", raising=False)
        ergebnis = kar.sammle(_fragen(pfade=[frage]), wurzel=klon)
    assert _ist(ergebnis) == {"pfad:otelcol": None}
    assert ergebnis[0]["lage"] == "nicht_messbar"
    assert not marke.exists()


def test_sammler_pfad_startet_keinen_unterprozess(tmp_path, monkeypatch):
    # Faengt: Import von otel_collector startet git (Unterprozess), statt KS_MAIN_ROOT nur fuer den Import zu setzen.
    # Nicht gefangen: ob ein echtes git fehlt oder ob am Ziel Orca denselben PATH sieht.
    __import__("wurzeln")  # wie der Ablage-Block, der vor dem Pfad-Block laeuft
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "otel_collector.yaml").write_text("x", encoding="utf-8")
    exe = tmp_path / "otelcol.exe"
    exe.write_text("x", encoding="utf-8")
    monkeypatch.setenv("KS_OTELCOL_EXE", str(exe))
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.delitem(sys.modules, "otel_collector", raising=False)

    def kein_popen(*args, **kw):
        raise RuntimeError("Unterprozess beim Messen")

    monkeypatch.setattr(subprocess, "Popen", kein_popen)
    frage = {"id": "pfad:otelcol", "art": "datei", "pfad": "scripts/otel_collector.py:_exe()",
             "soll_aus": "scripts/otel_collector.py:_exe"}
    ergebnis = kar.sammle(_fragen(pfade=[frage]), wurzel=tmp_path)
    assert _ist(ergebnis) == {"pfad:otelcol": "vorhanden"}
    assert ergebnis[0]["lage"] == "gemessen"


def test_otelcol_zeile_bewertet_ohne_keyerror(tmp_path):
    # Faengt: KeyError in _bewerte()/_vergleiche(), weil fragen_aus_soll fuer pfad:otelcol keinen Eintrag in
    # fragen["pfade"] anlegt.
    soll = {"schichten": {"grund": {}, "verbund": {"pfade": [
        {"id": "pfad:otelcol", "art": "datei", "soll_aus": "scripts/otel_collector.py:_exe", "quelle": "q"}]}},
        "rechner": {"x": {}}}
    fragen, vorab = kar.fragen_aus_soll(soll, "x", RECHNER)
    rd = kar._RechnerDaten(RECHNER, [])
    abw = {"rechner": {"x": []}}
    for ist, erwartet in (("vorhanden", "gleich"), ("fehlt", "unbegruendet")):
        mess = {"rechner": "x", "zustand": "erhoben", "hinweis": None, "warnungen": [], "abgebrochen": False,
                "ist": [{"id": "pfad:otelcol", "ist": ist, "lage": "gemessen", "hinweis": None}]}
        ergebnis = kar._bewerte(soll, abw, "x", mess, rd)
        zeile = ergebnis["zeilen"][0]
        assert zeile["id"] == "pfad:otelcol" and zeile["status"] == erwartet
        assert zeile["soll"] == "scripts/otel_collector.py:_exe()"
    assert vorab == {} and [p["id"] for p in fragen["pfade"]] == ["pfad:otelcol"]


def test_fragen_aus_soll():
    # Faengt: Soll-Datei im Sammler statt Fragen vom Aufrufer; MCP in der Fern-Frage; soll_aus nicht aufgeloest.
    # RV-6-W4 E1: anmeldung ist eine Liste der sieben Namen in Soll-Reihenfolge, je Rechner.
    # RV-6-W2 E3: befehle ist eine Liste der fuenf Namen; pfad:otelcol steht vor pfad:hauptklon.
    soll, fehler = kar.lade_soll()
    assert fehler == []
    otelcol = {"id": "pfad:otelcol", "art": "datei", "pfad": "scripts/otel_collector.py:_exe()",
               "soll_aus": "scripts/otel_collector.py:_exe"}
    befehle = ["codex", "opencode", "pi", "cswap", "pwsh"]
    fragen, vorab = kar.fragen_aus_soll(soll, "hans02")
    # RV-5-W1: Node im Verbund, Claude Code in grund; weiterhin exakt.
    assert fragen["programme"] == ["Git.Git", "GitHub.cli", "Python.Python.3.12", "Gitleaks.Gitleaks", "Anthropic.ClaudeCode",
                                   "StablyAI.Orca", "Tailscale.Tailscale", "OpenJS.NodeJS.LTS"]
    assert fragen["befehle"] == befehle
    assert fragen["aufgaben"][:2] == ["KS-Herzschlag-Anmeldung", "KS_windows_exporter"]
    assert fragen["aufgaben"] == [
        "KS-Herzschlag-Anmeldung", "KS_windows_exporter", "KS_lastwaechter", "KS_wartezeit",
        "KS_cswap_auto", "KS-Links-Dienst", "KS_kurzlebig"]
    assert fragen["pfade"] == [otelcol, {"id": "pfad:hauptklon", "art": "ordner", "pfad": "D:/00_AI_Projekte/01_Bau_System/Bau_System"}]
    codex = "%ProgramData%/OpenAI/Codex/config.toml"
    assert fragen["einstellungen"] == [
        {"id": "einstellung:autoCompactWindow", "ort": "%USERPROFILE%\\.claude\\settings.json",
         "schluessel": "autoCompactWindow"},
        {"id": "einstellung:model_context_window", "ort": codex, "schluessel": "model_context_window", "soll": 1000000},
        {"id": "einstellung:model_auto_compact_token_limit", "ort": codex,
         "schluessel": "model_auto_compact_token_limit", "soll": 850000}]
    assert fragen["ablage"] is True and fragen["anmeldung"] == ["gh", "claude", "codex", "opencode", "pi", "agy", "tailscale"]
    assert "mcp" not in json.dumps(fragen) and vorab == {}
    # RV-6-W2 E5b: hans02 hat bewusst keine Runner; der Eintrag bleibt eine Frage mit leerer Namensliste.
    assert fragen["runner"] == [{"id": "runner:namen", "namen": []}]
    # RV-6-W2 E4: genau eine Paket-Frage je Rechner, Namen und Pins aus requirements-worker.txt (filelock 4.3.0).
    razer, _ = kar.fragen_aus_soll(soll, "razer")
    # RV-6-W2 E5c: Auch der Razer hat bewusst keine Runner.
    assert razer["runner"] == [{"id": "runner:namen", "namen": []}]
    assert razer["befehle"] == befehle
    assert razer["pfade"] == [otelcol, {"id": "pfad:hauptklon", "art": "ordner", "pfad": _echt(RECHNER)["rechner"]["razer"]["klon"]}]
    assert razer["ablage"] is True
    assert razer["anmeldung"] == ["gh", "claude", "codex", "opencode", "pi", "agy", "tailscale"]
    mini, _ = kar.fragen_aus_soll(soll, "hans-mini")
    assert mini["runner"] == [{"id": "runner:namen", "namen": [
        "ks-mini-test-1", "ks-mini-test-2", "ks-mini-test-3", "ks-mini-test-4", "ks-mini-test-5", "ks-mini-test-6",
        "ks-mini-vortest-1", "ks-mini-vortest-2",
        "ks-mini-gate-1", "ks-mini-gate-2", "ks-mini-gate-3", "ks-mini-gate-4", "ks-mini-gate-5",
        "ks-mini-gate-6", "ks-mini-gate-7", "ks-mini-gate-8", "ks-mini-gate-9", "ks-mini-gate-10",
        "ks-mini-org-1", "ks-mini-org-2", "ks-mini-org-3", "ks-mini-org-4"]}]
    assert mini["befehle"] == befehle
    assert mini["pfade"] == [otelcol, {"id": "pfad:hauptklon", "art": "ordner", "pfad": "C:/ks/Bau_System"}]
    assert mini["anmeldung"] == ["gh", "claude", "codex", "opencode", "pi", "agy", "tailscale"]
    for fr in (fragen, razer, mini):
        assert len(fr["pakete"]) == 1
        assert fr["pakete"][0]["id"] == "pypaket:requirements-worker.txt"
        assert [p for p in fr["pakete"][0]["pakete"] if p["name"] == "filelock"] == [{"name": "filelock", "pin": "4.3.0"}]
    for name in ("hans02", "hans-mini", "razer"):
        assert [z["id"] for z in kar.soll_zeilen(soll, name) if z["id"].startswith("anmeldung:")] == [
            "anmeldung:" + n for n in ("gh", "claude", "codex", "opencode", "pi", "agy", "tailscale")]
    assert mini["aufgaben"] == [
        "KS-Herzschlag-Anmeldung", "KS_windows_exporter", "KS_lastwaechter", "KS_wartezeit",
        "KS_cswap_auto", "KS-Links-Dienst", "KS_prometheus", "KS_set_phase", "KS-Modell-Hinweise",
        "KS_cockpit_takt", "KS_cockpit_tafel", "KS_cockpit_glance"]
    json.dumps(fragen)  # muss als Text in den Quelltext des Sammlers passen


def _gepackt(fragen):
    """Der python-Text, wie der Fern-Weg ihn sendet (zlib): roh passt der Quelltext seit T6109 E9 nicht mehr in eine
    Windows-Befehlszeile."""
    befehl = kar._fern_befehl(str(WURZEL), fragen)
    return re.search(r"python -c '(.*)'; \$ksExit", befehl).group(1).replace("''", "'")


def test_sammler_zeile_aus_quelltext(tmp_path, monkeypatch):
    # Faengt: Sammler, der Modul-Namen der Datei braucht (Quelltext laeuft allein per python -c), mehr als eine
    # KS_ABGLEICH_IST-Zeile auf stdout, Dateiinhalt in der Ausgabe.
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)  # der Kind-Prozess erbt die Umgebung
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"fremder_schluessel": GEHEIM, "autoCompactWindow": 7}), encoding="utf-8")
    (tmp_path / "ordner").mkdir()
    fragen = _fragen(pfade=[{"id": "pfad:o", "art": "ordner", "pfad": str(tmp_path / "ordner")}],
                     einstellungen=[{"id": "einstellung:autoCompactWindow", "ort": str(settings), "schluessel": "autoCompactWindow"}],
                     ablage=True)
    lauf = subprocess.run([sys.executable, "-c", _gepackt(fragen)], cwd=WURZEL, capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())  # H6: Haenger endet als roter Test
    aus, fehl = lauf.stdout.decode("utf-8"), lauf.stderr.decode("utf-8", "replace")
    assert lauf.returncode == 0, aus + fehl
    zeilen = aus.splitlines()
    assert len(zeilen) == 1 and zeilen[0].startswith("KS_ABGLEICH_IST ")
    ist = _ist(json.loads(zeilen[0][len("KS_ABGLEICH_IST "):]))
    assert ist["pfad:o"] == "vorhanden" and ist["einstellung:autoCompactWindow"] == 7
    assert set(ist) == {"pfad:o", "einstellung:autoCompactWindow", "ablage:worktrees", "ablage:fremd"}
    assert GEHEIM not in aus + fehl
    assert "KS_ABGLEICH_SCHRITT" in fehl


def test_worker_modul_systemexit_nur_routinen(tmp_path, monkeypatch):
    # Faengt: ein worker_systemzustand im Klon, das beim Laden SystemExit wirft (nur ImportError gefangen): der Sammler
    # brach ab, statt die Routinen-Zeilen auf "nicht messbar" zu setzen und alle anderen Zeilen weiter zu messen.
    # Ersatz-Modul in tmp_path; sys.path und sys.modules nur ueber monkeypatch.
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "worker_systemzustand.py").write_text("raise SystemExit(%r)\n" % GEHEIM, encoding="utf-8")
    (tmp_path / "ordner").mkdir()
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.delitem(sys.modules, "worker_systemzustand", raising=False)
    fragen = _fragen(aufgaben=["KS-A", "KS-B"], pfade=[{"id": "pfad:o", "art": "ordner", "pfad": str(tmp_path / "ordner")}])
    ergebnis = kar.sammle(fragen, wurzel=tmp_path)
    assert _ist(ergebnis) == {"routine:KS-A": None, "routine:KS-B": None, "pfad:o": "vorhanden"}
    routinen = [z for z in ergebnis if z["id"].startswith("routine:")]
    assert {z["lage"] for z in routinen} == {"nicht_messbar"}
    assert all("SystemExit" in z["hinweis"] and GEHEIM not in z["hinweis"] for z in routinen)  # nur der Typname
    assert [z for z in ergebnis if z["id"] == "pfad:o"][0]["lage"] == "gemessen"


def test_prozess_ohne_eingabe_mit_fortschritt(monkeypatch, capsys):
    # Faengt: Prozess, der auf Eingabe wartet (stdin), Zeitkappe (Auflage: keine Stoppuhr), fehlendes Fenster-Verbot,
    # stille Schritte ohne Fortschrittszeile.
    aufrufe = _ersatz(monkeypatch, {
        "winget": lambda argv: (0, WINGET_TREFFER),
        "powershell": lambda argv: (0, json.dumps({"anmeldung": None, "aufgaben": [
            {"name": "KS-A", "status": "ok", "zustand": None, "aktiv": None, "batterie_sperre": None, "letzte": None,
             "ergebnis": None, "fehler": None}]})),
        "gh": lambda argv: (0, None),
        "orca": lambda argv: (0, json.dumps({"ok": True, "result": {"servers": []}})),
    })
    soll = {"schichten": {"grund": {"programme": [{"id": "programm:Git.Git", "soll": "vorhanden", "quelle": "q"}],
                                   "pfade": []},
                          "verbund": {"mcp": [{"id": "mcp:fal", "soll": "vorhanden", "quelle": "q"}],
                                      "routinen": [{"id": "routine:KS-A", "soll": "vorhanden", "quelle": "q"}],
                                      "anmeldungen": [{"id": "anmeldung:gh", "soll": "vorhanden", "quelle": "q"}]}},
            "rechner": {"x": {}}}
    kar.ist_lokal(soll, "x", wurzel=WURZEL)
    assert sorted(Path(a[0]).stem for a, _ in aufrufe) == ["gh", "orca", "powershell", "winget"]
    for argv, kw in aufrufe:
        assert kw["stdin"] is subprocess.DEVNULL, argv
        assert "timeout" not in kw, argv
        assert kw.get("creationflags") == verborgen_kwargs().get("creationflags"), argv
    fehl = capsys.readouterr().err
    assert fehl.count("KS_ABGLEICH_SCHRITT") >= len(aufrufe)


def test_einstellung_fremder_schluessel_nicht_erlaubt(tmp_path, capsys):
    # Faengt: Sammler, der jeden Schluessel aus der Frage liest (nicht fest autoCompactWindow); ein fremder Schluessel
    # (hier mit Platzhalterwert in einer Attrappe ohne env-Block) darf weder gelesen noch ausgegeben werden.
    datei = tmp_path / "settings.json"
    datei.write_text(json.dumps({"fremder_schluessel": GEHEIM, "autoCompactWindow": 3}), encoding="utf-8")
    fragen = _fragen(einstellungen=[{"id": "einstellung:fremder_schluessel", "ort": str(datei), "schluessel": "fremder_schluessel"}])
    ergebnis = kar.sammle(fragen, wurzel=WURZEL)
    assert _ist(ergebnis) == {"einstellung:fremder_schluessel": None}
    assert ergebnis[0]["lage"] == "nicht_messbar" and ergebnis[0]["hinweis"] == "Schluessel nicht erlaubt"
    _kein_geheimnis(ergebnis, capsys)


def test_pfad_nicht_pruefbar_nie_fehlt(monkeypatch):
    # Faengt: Zugriffsfehler oder anderer OS-Fehler beim Pruefen als "fehlt" (Path.is_dir/is_file schlucken OSError).
    def stat_fehler(fehler):
        def fake(pfad, *a, **kw):
            raise fehler
        return fake

    pfad = [{"id": "pfad:x", "art": "ordner", "pfad": "C:/ks/x"}]
    for fehler in (PermissionError(13, "Zugriff"), OSError(21, "WinError 21"), ValueError("embedded null")):
        monkeypatch.setattr(os, "stat", stat_fehler(fehler))
        ergebnis = kar.sammle(_fragen(pfade=pfad), wurzel=WURZEL)
        assert _ist(ergebnis) == {"pfad:x": None}, fehler
        assert ergebnis[0]["lage"] == "nicht_messbar"
    monkeypatch.setattr(os, "stat", stat_fehler(FileNotFoundError(2, "weg")))
    assert _ist(kar.sammle(_fragen(pfade=pfad), wurzel=WURZEL)) == {"pfad:x": "fehlt"}
    monkeypatch.setattr(os, "stat", stat_fehler(NotADirectoryError(20, "kein Ordner")))
    assert _ist(kar.sammle(_fragen(pfade=pfad), wurzel=WURZEL)) == {"pfad:x": "fehlt"}


def test_mcp_orca_suchweg(tmp_path, monkeypatch):
    # Faengt: festes "orca" ohne den Suchweg des Bestands (KS_ORCA_BIN, PATH, %LOCALAPPDATA%-Installation); Messfehler
    # beim Suchweg als "fehlt".
    ordner = tmp_path / "Programs" / "orca" / "resources" / "bin"
    ordner.mkdir(parents=True)
    exe = ordner / "orca.exe"
    exe.write_text("x", encoding="utf-8")
    soll = {"schichten": {"grund": {}, "verbund": {"mcp": [{"id": "mcp:fal", "soll": "vorhanden", "quelle": "q"}]}},
            "rechner": {"x": {}}}
    antwort = json.dumps({"ok": True, "result": {"servers": [{"name": "fal"}]}})
    leer = str(tmp_path / "leerer_path")
    # 1. KS_ORCA_BIN gewinnt
    monkeypatch.setenv("KS_ORCA_BIN", str(exe))
    monkeypatch.setenv("PATH", leer)
    aufrufe = _ersatz(monkeypatch, {"orca": lambda argv: (0, antwort)})
    assert _ist(kar.ist_lokal(soll, "x", wurzel=WURZEL)) == {"mcp:fal": "vorhanden"}
    assert aufrufe[0][0][0] == str(exe)
    # 2. ohne KS_ORCA_BIN und ohne PATH-Treffer: Installation unter LOCALAPPDATA
    monkeypatch.delenv("KS_ORCA_BIN")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    aufrufe = _ersatz(monkeypatch, {"orca": lambda argv: (0, antwort)})
    assert _ist(kar.ist_lokal(soll, "x", wurzel=WURZEL)) == {"mcp:fal": "vorhanden"}
    assert aufrufe[0][0][0] == str(exe)
    # 3. kaputtes KS_ORCA_BIN (kein Text in der Liste): nicht messbar, nie "fehlt"
    monkeypatch.setenv("KS_ORCA_BIN", "[1]")
    _ersatz(monkeypatch, {"orca": lambda argv: (0, antwort)})
    ergebnis = kar.ist_lokal(soll, "x", wurzel=WURZEL)
    assert _ist(ergebnis) == {"mcp:fal": None} and ergebnis[0]["lage"] == "nicht_messbar"


def test_gh_nicht_startbar_nicht_messbar(monkeypatch):
    # Faengt: nicht startbares gh als "Anmeldung offen" (Messfehler als Urteil); Exit 2 ist "Alles andere: nicht messbar"
    # (Plan Abschnitt f). RV-6-W4 E1: anmeldung ist eine Liste.
    def gh_weg(argv):
        raise FileNotFoundError("gh")

    _ersatz(monkeypatch, {"gh": gh_weg})
    ergebnis = kar.sammle(_fragen(anmeldung=["gh"]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"anmeldung:gh": None}
    assert ergebnis[0]["lage"] == "nicht_messbar" and ergebnis[0]["hinweis"]
    _ersatz(monkeypatch, {"gh": lambda argv: (2, None)})
    ergebnis = kar.sammle(_fragen(anmeldung=["gh"]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"anmeldung:gh": None}
    assert ergebnis[0]["lage"] == "nicht_messbar" and ergebnis[0]["hinweis"] == kar.HINWEIS_ANTWORT_UNPASSEND


# --------------------------------------------------------------------------- #
# RV-6-W4 E1 (#4648): Anmelde-Status von sieben Programmen, eine Schluss-Liste, rollen in --json.
# Alle Programme sind Ersatz-Funktionen fuer subprocess.Popen und shutil.which; Ausgaben sind erfunden.
# --------------------------------------------------------------------------- #
def test_anmeldung_exit_null_ist_vorhanden(monkeypatch):
    # Faengt: Programm fehlt in der Befehls-Tabelle oder verlangt bei Exit 0 ein Merkmal.
    for name in ("gh", "claude", "codex", "pi", "agy"):
        _ersatz_anmeldung(monkeypatch, {name: lambda argv: (0, "", "")})
        ergebnis = kar.sammle(_fragen(anmeldung=[name]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"anmeldung:" + name: "vorhanden"}, name
        assert ergebnis[0]["lage"] == "gemessen" and ergebnis[0]["hinweis"] is None, name


def test_anmeldung_ausdruecklich_abgemeldet_ist_offen(monkeypatch):
    # Faengt: stderr wird bei gh/codex/agy verworfen; ausdrueckliche Abmeldung gilt nicht als offen.
    faelle = {
        "gh": (1, "", "You are not logged into any GitHub hosts. Run gh auth login to authenticate.\n"),
        "claude": (1, '{"loggedIn": false}', ""),
        "codex": (1, "", "Not logged in\n"),
        "agy": (1, "", "Error: not signed in; run 'agy.exe login' to sign in\n"),
    }
    for name, antwort in faelle.items():
        _ersatz_anmeldung(monkeypatch, {name: lambda argv, a=antwort: a})
        ergebnis = kar.sammle(_fragen(anmeldung=[name]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"anmeldung:" + name: "Anmeldung offen"}, name
        assert ergebnis[0]["lage"] == "gemessen" and ergebnis[0]["hinweis"] == "nicht angemeldet", name


def test_anmeldung_abgemeldet_bei_exit_null_ist_offen(monkeypatch):
    # Faengt: Exit 0 gilt als "vorhanden", auch wenn die Antwort die Abmeldung ausdruecklich nennt (claude, pi).
    # Faengt nicht: ob ein echtes Programm die Abmeldung unter einem anderen Feldnamen meldet.
    faelle = {
        "claude": ('{"loggedIn": false}', '{"loggedIn": true}'),
        "pi": ('{"status": "not_ready"}', '{"status": "ready"}'),
    }
    for name, (abgemeldet, angemeldet) in faelle.items():
        _ersatz_anmeldung(monkeypatch, {name: lambda argv, t=abgemeldet: (0, t, "")})
        ergebnis = kar.sammle(_fragen(anmeldung=[name]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"anmeldung:" + name: "Anmeldung offen"}, name
        assert ergebnis[0]["lage"] == "gemessen" and ergebnis[0]["hinweis"] == "nicht angemeldet", name
        _ersatz_anmeldung(monkeypatch, {name: lambda argv, t=angemeldet: (0, t, "")})
        ergebnis = kar.sammle(_fragen(anmeldung=[name]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"anmeldung:" + name: "vorhanden"}, name
        assert ergebnis[0]["lage"] == "gemessen" and ergebnis[0]["hinweis"] is None, name


def test_anmeldung_programm_fehlt_ist_nicht_messbar(monkeypatch):
    # Faengt: fehlendes Programm gilt als "offen" oder wird trotzdem gestartet.
    namen = ["claude", "codex", "opencode", "pi", "agy", "tailscale"]
    aufrufe = _ersatz_anmeldung(monkeypatch, {n: lambda argv: (0, "", "") for n in namen}, {n: None for n in namen})
    ergebnis = kar.sammle(_fragen(anmeldung=namen), wurzel=WURZEL)
    assert aufrufe == []
    assert _ist(ergebnis) == {"anmeldung:" + n: None for n in namen}
    assert [z["lage"] for z in ergebnis] == ["nicht_messbar"] * len(namen)
    assert {z["hinweis"] for z in ergebnis} == {"Programm nicht gefunden"}


@pytest.mark.parametrize("name,antwort", [
    ("claude", (3, '{"loggedIn": true}', "")),
    ("claude", (1, "{}", "")),
    ("claude", (1, '{"loggedIn": ', "")),
    ("codex", (3, "", "")),
    ("pi", (1, '{"status": "ready"}', "")),
    ("pi", (1, "kein json", "")),
    ("opencode", (1, "[]", "")),
    ("opencode", (0, '{"nicht": "eine Liste"}', "")),
    ("tailscale", (0, "[]", "")),
    ("tailscale", (0, "kein json", "")),
])
def test_anmeldung_unerwartete_antwort_ist_nicht_messbar(monkeypatch, name, antwort):
    # Faengt: ein Merkmal wird nicht verlangt oder kaputtes JSON wirft.
    _ersatz_anmeldung(monkeypatch, {name: lambda argv, a=antwort: a})
    ergebnis = kar.sammle(_fragen(anmeldung=[name]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"anmeldung:" + name: None}, antwort
    assert ergebnis[0]["lage"] == "nicht_messbar" and ergebnis[0]["hinweis"] == "Antwort passt nicht"


def test_anmeldung_opencode_nur_credential_zaehlt(monkeypatch):
    # Faengt: jede Verbindung zaehlt; der Aufruf traegt --standalone.
    faelle = [
        ("[]", "Anmeldung offen"),
        ('[{"connections": [{"type": "env"}]}]', "Anmeldung offen"),
        ('[{"connections": [{"type": "env"}, {"type": "credential"}]}]', "vorhanden"),
    ]
    for text, erwartet in faelle:
        aufrufe = _ersatz_anmeldung(monkeypatch, {"opencode": lambda argv, t=text: (0, t, "")})
        ergebnis = kar.sammle(_fragen(anmeldung=["opencode"]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"anmeldung:opencode": erwartet}, text
        assert ergebnis[0]["lage"] == "gemessen"
        argv = aufrufe[0][0]
        assert "--standalone" in argv and "--format" in argv and "json" in argv, argv


def test_anmeldung_pi_aufruf_ohne_erneuern(monkeypatch):
    # Faengt: Aufruf kann Zugang erneuern (fehlendes --no-refresh oder PI_OFFLINE).
    aufrufe = _ersatz_anmeldung(monkeypatch, {"pi": lambda argv: (1, '{"status": "not_ready"}', "")})
    ergebnis = kar.sammle(_fragen(anmeldung=["pi"]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"anmeldung:pi": "Anmeldung offen"}
    argv, kw = aufrufe[0]
    assert "--no-refresh" in argv and argv[argv.index("--provider") + 1] == "openai-codex"
    assert kw["env"]["PI_OFFLINE"] == "1"


def test_anmeldung_tailscale_backend_state(monkeypatch):
    # Faengt: Exit-Code statt BackendState als Merkmal.
    faelle = [
        ((0, '{"BackendState": "NeedsLogin"}', ""), "Anmeldung offen"),
        ((0, '{"BackendState": "Running"}', ""), "vorhanden"),
        ((1, '{"BackendState": "Running"}', ""), "vorhanden"),
        ((0, '{"BackendState": "Stopped"}', ""), None),
        ((1, "", ""), None),
    ]
    for antwort, erwartet in faelle:
        _ersatz_anmeldung(monkeypatch, {"tailscale": lambda argv, a=antwort: a})
        ergebnis = kar.sammle(_fragen(anmeldung=["tailscale"]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"anmeldung:tailscale": erwartet}, antwort


def test_anmeldung_starter_defekt_nie_offen(monkeypatch):
    # Faengt: Teiltext zaehlt als Abmeldung; ein Startfehler bricht alle ab.
    faelle = (("codex", (1, "fremder Fehler", "")),
              ("codex", (1, "xx Not logged in yy", "")),
              ("agy", (1, "fremder Fehler", "")),
              ("agy", (1, "Fehler vor Freude", "")))
    for name, antwort in faelle:
        _ersatz_anmeldung(monkeypatch, {name: lambda argv, a=antwort: a})
        ergebnis = kar.sammle(_fragen(anmeldung=[name]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"anmeldung:" + name: None}, antwort
        assert ergebnis[0]["lage"] == "nicht_messbar" and ergebnis[0]["hinweis"] == "Antwort passt nicht"

    def wirft(argv):
        raise OSError("kaputter Starter")

    aufrufe = _ersatz_anmeldung(monkeypatch, {"codex": wirft, "agy": lambda argv: (0, "", "")})
    ergebnis = kar.sammle(_fragen(anmeldung=["codex", "agy"]), wurzel=WURZEL)
    assert _ist(ergebnis) == {"anmeldung:codex": None, "anmeldung:agy": "vorhanden"}
    assert ergebnis[0]["lage"] == "nicht_messbar" and ergebnis[0]["hinweis"] == "Programm nicht startbar"
    assert [Path(a[0]).stem.lower() for a, _ in aufrufe] == ["codex", "agy"]


def test_anmeldung_gh_offen_nur_mit_abmelde_text(monkeypatch):
    # Faengt: jeder Exit 1 gilt als offen.
    faelle = [
        ((1, "error connecting to api.github.com: Netz", ""), None),
        ((1, "", "HTTP 401: Bad credentials\n"), None),
        ((1, "", "You are not logged into any GitHub hosts. Run gh auth login to authenticate.\n"), "Anmeldung offen"),
    ]
    for antwort, erwartet in faelle:
        _ersatz_anmeldung(monkeypatch, {"gh": lambda argv, a=antwort: a})
        ergebnis = kar.sammle(_fragen(anmeldung=["gh"]), wurzel=WURZEL)
        assert _ist(ergebnis) == {"anmeldung:gh": erwartet}, antwort


def test_anmeldung_kind_ohne_ordner_zeiger(monkeypatch):
    # Faengt: Ordner-Zeiger/Schluessel bleiben in der Umgebung des Kindes; die eigene Umgebung wird geaendert.
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "PI_CODING_AGENT_DIR",
                 "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN",
                 "GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, "wert-" + name)
    vorher = dict(os.environ)
    antworten = {
        "gh": lambda argv: (0, "", ""),
        "claude": lambda argv: (0, "", ""),
        "codex": lambda argv: (0, "", ""),
        "opencode": lambda argv: (0, "[]", ""),
        "pi": lambda argv: (0, "", ""),
        "agy": lambda argv: (0, "", ""),
        "tailscale": lambda argv: (0, '{"BackendState": "Running"}', ""),
    }
    aufrufe = _ersatz_anmeldung(monkeypatch, antworten)
    kar.sammle(_fragen(anmeldung=list(kar.ANMELDE_PROGRAMME)), wurzel=WURZEL)
    assert len(aufrufe) == 7
    for argv, kw in aufrufe:
        env = kw["env"]
        assert env is not None and env is not os.environ
        for var in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "PI_CODING_AGENT_DIR"):
            assert var not in env, (argv, var)
        if Path(argv[0]).stem.lower() == "claude":
            for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"):
                assert var not in env, var
            assert env["DISABLE_AUTOUPDATER"] == "1"
        if Path(argv[0]).stem.lower() == "gh":
            for var in ("GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR"):
                assert var not in env, var
        if Path(argv[0]).stem.lower() == "opencode":
            for var in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
                assert var not in env, var
    assert dict(os.environ) == vorher


def test_anmeldung_fragen_namen_und_unbekannter_name():
    # Faengt: unbekannter Name wird still geschluckt oder wirft in sammle().
    def zeile(zid):
        return {"id": zid, "soll": "vorhanden", "quelle": "q"}

    soll = {"schichten": {"grund": {}, "verbund": {"anmeldungen": [
        zeile("anmeldung:claude"), zeile("anmeldung:claude"), zeile("anmeldung:pi"), zeile("anmeldung:unbekannt")]}},
        "rechner": {"x": {}}}
    fragen, vorab = kar.fragen_aus_soll(soll, "x")
    assert fragen["anmeldung"] == ["claude", "pi"]
    assert vorab == {"anmeldung:unbekannt": "Anmelde-Programm unbekannt"}


def test_anmeldung_sammler_quelltext_traegt_texte(monkeypatch, capsys):
    # Faengt: Konstante fehlt im gesendeten Text (NameError am Zielrechner).
    antworten = {
        "gh": lambda argv: (1, "fremder Text", ""),
        "claude": lambda argv: (1, '{"loggedIn": false}', ""),
        "codex": lambda argv: (1, "fremder Fehler", ""),
    }
    pfade = {"claude": "C:/ersatz/claude.CMD", "codex": "C:/ersatz/codex.CMD",
             "opencode": None, "pi": None, "agy": None, "tailscale": None}
    _ersatz_anmeldung(monkeypatch, antworten, pfade)
    fragen = _fragen(anmeldung=list(kar.ANMELDE_PROGRAMME))
    exec(kar.sammler_quelltext(fragen), {})
    zeilen = [z for z in capsys.readouterr().out.splitlines() if z.startswith("KS_ABGLEICH_IST ")]
    assert len(zeilen) == 1
    ergebnis = json.loads(zeilen[0][len("KS_ABGLEICH_IST "):])
    assert [z["id"] for z in ergebnis] == ["anmeldung:" + n for n in kar.ANMELDE_PROGRAMME]
    ist = {z["id"]: z["ist"] for z in ergebnis}
    assert ist == {"anmeldung:gh": None, "anmeldung:claude": "Anmeldung offen", "anmeldung:codex": None,
                   "anmeldung:opencode": None, "anmeldung:pi": None, "anmeldung:agy": None, "anmeldung:tailscale": None}
    hinweise = {z["id"]: z["hinweis"] for z in ergebnis}
    assert hinweise["anmeldung:claude"] == "nicht angemeldet"
    assert hinweise["anmeldung:gh"] == "Antwort passt nicht" and hinweise["anmeldung:codex"] == "Antwort passt nicht"
    assert {hinweise["anmeldung:" + n] for n in ("opencode", "pi", "agy", "tailscale")} == {"Programm nicht gefunden"}


# --------------------------------------------------------------------------- #
# RV-4-W2-5 (#4646): Kindprogramme sind mit Strg-C unterbrechbar (ohne Zeitkappe) und der Helfer steht im gesendeten Quelltext
# --------------------------------------------------------------------------- #
KIND = [sys.executable, "-c", "import time; time.sleep(30)"]  # echter Kindprozess; 30 s ist nur seine Laufzeit, kein Abbruchwert des Produkts


@pytest.mark.parametrize("weg", ["helfer_pipe", "helfer_devnull", "orca_json", "sammle_gh"])
def test_kind_strg_c_beendet_kind(monkeypatch, weg):
    # Faengt: subprocess.run blockiert unter Windows im Lesen und Warten, Strg-C kommt erst an, wenn das Kind selbst endet
    # (Kind laeuft dann bis zum Ende: Exit 0). Richtig: KeyboardInterrupt nach ~1 s und das Kind ist beendet (Exit != 0).
    # Nicht gefangen: ein echtes Strg-C an der Konsole (hier nur _thread.interrupt_main), Enkel-Prozesse am Rohr.
    kinder = []
    taskkills = []

    def merk_popen(argv, **kw):
        if argv and argv[0] == "taskkill":
            # Begruendung: der Abbruch-Zweig ruft jetzt taskkill; die Attrappe erkennt den Aufruf getrennt, prueft die
            # eigene Kind-PID und laesst nie ein echtes Fremdprogramm gegen eine fremde PID laufen.
            assert argv[1:] == ["/T", "/F", "/PID", str(kinder[0].pid)], argv
            taskkills.append(argv)
            return _TaskkillAttrappe(argv)
        assert kw["stdin"] is subprocess.DEVNULL and "timeout" not in kw
        p = EchtesPopen(KIND if argv[0] == "gh" else argv,  # das gh-argv wird gegen das Kind getauscht
                         stdin=subprocess.DEVNULL, stdout=kw["stdout"], stderr=subprocess.DEVNULL, **verborgen_kwargs())
        kinder.append(p)
        return p

    monkeypatch.setattr(subprocess, "Popen", merk_popen)
    aktion = {
        "helfer_pipe": lambda: kar._kind(KIND, True),
        "helfer_devnull": lambda: kar._kind(KIND, False),
        "orca_json": lambda: kar._orca_json(KIND, ["x"]),
        "sammle_gh": lambda: kar.sammle(_fragen(anmeldung=["gh"]), wurzel=WURZEL),  # RV-6-W4 E1: anmeldung ist Liste
    }[weg]
    timer = threading.Timer(1.0, _thread.interrupt_main)
    zustand = []
    timer.start()
    try:
        with pytest.raises(KeyboardInterrupt):
            aktion()
        zustand = [(k.poll(), k.returncode) for k in kinder]  # vor dem Aufraeumen: der Fix selbst muss das Kind beenden
    finally:
        timer.cancel()
        for k in kinder:
            if k.poll() is None:
                k.kill()
            k.wait()
    assert len(kinder) == 1 and len(zustand) == 1
    beendet, code = zustand[0]
    assert beendet is not None and code != 0
    if os.name == "nt":
        assert len(taskkills) == 1, taskkills  # Begruendung: der Abbruch muss den Baum ueber taskkill beenden (eigene Kind-PID)


def test_sammler_quelltext_traegt_kind_helfer(monkeypatch, capsys):
    # Faengt: der Kind-Helfer steht nicht im gesendeten Quelltext (NameError am Zielrechner, der Sammler hat nur sammle()).
    # RV-6-W4 E1: anmeldung ist eine Liste von Programm-Namen.
    _ersatz(monkeypatch, {"gh": lambda argv: (0, None)})
    exec(kar.sammler_quelltext(_fragen(anmeldung=["gh"])), {})
    zeilen = [z for z in capsys.readouterr().out.splitlines() if z.startswith("KS_ABGLEICH_IST ")]
    assert len(zeilen) == 1
    assert _ist(json.loads(zeilen[0][len("KS_ABGLEICH_IST "):])) == {"anmeldung:gh": "vorhanden"}


# --------------------------------------------------------------------------- #
# RV-4-W2-5 Runde 2 (#4646): Fortschrittszeile ohne stderr, Fadenstart, Zeitkappe, Lesefehler
# --------------------------------------------------------------------------- #
class _Zaehlprozess:
    """Popen-Attrappe, die kill() und wait() zaehlt und die wait()-Argumente merkt; stdout kann werfen."""

    def __init__(self, roh=b"", lese_fehler=None):
        self.returncode = 0
        self.kills = 0
        self.waits = []
        self.pid = 424242  # Begruendung: der Abbruch ruft taskkill mit p.pid; die Attrappe faengt den Aufruf ab, kein echtes Ziel

        class _Rohr:
            def read(self):
                if lese_fehler is not None:
                    raise lese_fehler
                return roh

        self.stdout = _Rohr()

    def wait(self, *args, **kw):
        self.waits.append((args, kw))
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        self.kills += 1


class _TaskkillAttrappe:
    """Popen-Ersatz fuer den taskkill-Aufruf im Abbruch-Zweig (subprocess.run nutzt Popen als Kontextmanager)."""

    def __init__(self, args):
        self.args = args
        self.returncode = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def communicate(self, input=None, timeout=None):
        return None, None

    def poll(self):
        return self.returncode

    def kill(self):
        pass

    def wait(self, *args, **kw):
        return self.returncode


def _popen_ersatz(monkeypatch, prozess):
    taskkills = []

    def popen_ersatz(argv, **kw):
        if argv and argv[0] == "taskkill":
            # Begruendung: der Abbruch-Zweig ruft jetzt taskkill; die Attrappe erkennt den Aufruf getrennt, prueft die
            # Attrappe-PID und laesst nie ein echtes Fremdprogramm gegen eine fremde PID laufen.
            assert argv[1:] == ["/T", "/F", "/PID", str(prozess.pid)], argv
            taskkills.append(argv)
            return _TaskkillAttrappe(argv)
        return prozess

    monkeypatch.setattr(subprocess, "Popen", popen_ersatz)
    return taskkills


@pytest.mark.parametrize("strom", ["none", "geschlossen"])
def test_sammler_schritt_ohne_stderr(monkeypatch, capsys, strom):
    # Faengt: Fortschrittszeile aus sammle() bei sys.stderr None (print nach stdout, bricht --json) oder geschlossenem
    # stderr (ValueError im Messen). Nicht gefangen: ein stderr, dessen write() Fremdtext wirft.
    _ersatz(monkeypatch, {"gh": lambda argv: (0, None)})
    if strom == "none":
        monkeypatch.setattr(sys, "stderr", None)
    else:
        zu = io.StringIO()
        zu.close()
        monkeypatch.setattr(sys, "stderr", zu)
    ergebnis = kar.sammle(_fragen(anmeldung=["gh"]), wurzel=WURZEL)  # RV-6-W4 E1: anmeldung ist eine Liste
    assert capsys.readouterr().out == ""
    assert _ist(ergebnis) == {"anmeldung:gh": "vorhanden"}


def test_kind_abbruch_beim_fadenstart_beendet_kind(monkeypatch):
    # Faengt: Strg-C (Ausnahme) in Thread.start() ausserhalb des geschuetzten Bereichs; das Kind lief dann weiter.
    p = _Zaehlprozess()
    taskkills = _popen_ersatz(monkeypatch, p)

    def start_wirft(self):
        raise KeyboardInterrupt

    monkeypatch.setattr(threading.Thread, "start", start_wirft)
    with pytest.raises(KeyboardInterrupt):
        kar._kind(["x"], True)
    assert p.kills == 1 and len(p.waits) == 1
    if os.name == "nt":
        assert len(taskkills) == 1, taskkills  # Begruendung: der Abbruch muss den Baum ueber taskkill beenden (Attrappe-PID)


@pytest.mark.parametrize("mit_ausgabe", [True, False])
def test_kind_ohne_zeitkappe(monkeypatch, mit_ausgabe):
    # Faengt: eine Zeitkappe in wait() (timeout als Argument), auch im Lese-Faden. Nicht gefangen: Zeitkappe auf anderem Weg.
    p = _Zaehlprozess(b"x")
    _popen_ersatz(monkeypatch, p)
    kar._kind(["x"], mit_ausgabe)
    assert p.waits and all(args == () and kw == {} for args, kw in p.waits)


def test_kind_lesefehler_erreicht_hauptfaden(monkeypatch):
    # Faengt: ein verschluckter Lesefehler (leerer Text als Ergebnis, Messfehler als Urteil). Richtig: OSError im Hauptfaden, Kind beendet.
    p = _Zaehlprozess(lese_fehler=OSError("lesen"))
    _popen_ersatz(monkeypatch, p)
    with pytest.raises(OSError):
        kar._kind(["x"], True)
    assert p.kills == 1


@pytest.mark.skipif(os.name != "nt", reason="taskkill, .cmd-Starter und Prozessbaum gibt es nur unter Windows")
def test_kind_abbruch_beendet_enkel_hinter_cmd(tmp_path):
    # Faengt: p.kill() trifft nur cmd.exe; das Programm hinter dem .cmd-Starter laeuft ohne Fenster weiter.
    # Nicht gefangen: ein echtes Strg-C an der Konsole, Programme, die sich selbst vom Prozessbaum loesen.
    # Naechster: test_kind_strg_c_beendet_kind (startet das Programm direkt, ohne .cmd dazwischen).
    # 120 s sind nur die Laufzeit des Enkel-Skripts (Testreiz), kein Abbruchwert des Produkts; sie liegen sicher
    # ueber den Wartezeiten des Tests (15 s PID, 10 s Ende), sonst gaelte sein eigenes Ende als Abbruch.
    from _prozess import LEBT, TOT, griffe_bis_testende, halte_kopie
    from _warten import warte_bis
    import prozess_kennung as pk

    pid_datei = tmp_path / "enkel.pid"
    skript = tmp_path / "enkel.py"
    skript.write_text(
        "import os, time\n"
        "from pathlib import Path\n"
        "Path(%s).write_text(str(os.getpid()), encoding='utf-8')\n"
        "time.sleep(120)\n" % json.dumps(str(pid_datei)),
        encoding="utf-8")
    cmd = tmp_path / "starter.cmd"
    cmd.write_text('@echo off\r\n"%s" "%s"\r\n' % (sys.executable, skript), encoding="utf-8")

    roh = []

    def beobachte():
        try:
            warte_bis(lambda: pid_datei.exists() and pid_datei.stat().st_size > 0,
                      15, "Enkel hinter .cmd schreibt keine PID")
            nummer = int(pid_datei.read_text(encoding="utf-8"))
            roh.append(pk._win_handle(nummer, pk._PROCESS_TERMINATE | pk._SYNCHRONIZE
                                      | pk._PROCESS_QUERY_LIMITED_INFORMATION))
        finally:
            _thread.interrupt_main()

    with griffe_bis_testende():
        griff = None
        threading.Thread(target=beobachte, daemon=True).start()
        try:
            with pytest.raises(KeyboardInterrupt):
                kar._kind([str(cmd)], True)
            assert roh and roh[0], "Enkel hinter .cmd nicht auffindbar"
            griff = halte_kopie(roh[0])
            # taskkill fordert das Ende nur an, Windows vollzieht es unter Last kurz nach der Rueckkehr von _kind()
            # (ks-bau Lauf 52498909242: 'lebt' == 'tot'); darum warten statt sofort pruefen.
            try:
                warte_bis(lambda: griff.zustand() == TOT, 10, "Enkel ueberlebt den Abbruch")
            except AssertionError as ende:
                raise AssertionError(griff.meldung()) from ende  # Zustand vom Ende der Wartezeit
        finally:
            if griff is not None and griff.zustand() == LEBT:
                griff.beenden(0)
                warte_bis(lambda: griff.zustand() == TOT, 10, griff.meldung())
            if roh and roh[0]:
                pk._win_api()["k"].CloseHandle(roh[0])


# --------------------------------------------------------------------------- #
# RV-6-W2 E5 (#4648): Zeile runner:namen gegen die Dienste actions.runner.*
# --------------------------------------------------------------------------- #
def test_runner_namen_gegen_dienste(monkeypatch, capsys):
    # Festlegungen 2 und 4. Faengt: Vergleich am falschen Namensteil, Gross/klein empfindlich, Dienste ausserhalb
    # der Frage gemeldet, fehlende Namen unsortiert, erfolgreicher Aufruf ohne Treffer als Messfehler, Daten aus der
    # Frage im Befehl, sichtbares Fenster.
    frage = _fragen(runner=[{"id": "runner:namen", "namen": ["ks-vortest-1", "ks-pc-2"]}])
    dienste = ("actions.runner.acme.ks-pc-2\r\nactions.runner.acme.fremd-9\r\n"
               "actions.runner.acme.KS-VORTEST-1\r\nKS_RUNNER_ENDE\r\n")
    aufrufe = _ersatz(monkeypatch, {"powershell": lambda argv: (0, dienste)})
    ergebnis = kar.sammle(frage, wurzel=WURZEL)
    assert _ist(ergebnis) == {"runner:namen": "vorhanden"}
    assert ergebnis[0]["lage"] == "gemessen"
    argv, kw = aufrufe[0]
    befehl = argv[argv.index("-Command") + 1]
    assert "actions.runner.*" in befehl and "KS_RUNNER_ENDE" in befehl
    assert "ks-vortest-1" not in befehl and "ks-pc-2" not in befehl
    assert kw["stdin"] is subprocess.DEVNULL
    assert kw.get("creationflags") == verborgen_kwargs().get("creationflags")
    # Gross/klein egal; fehlender Name einzeln, Dienste ausserhalb der Frage nicht gemeldet
    _ersatz(monkeypatch, {"powershell": lambda argv: (0, "actions.runner.acme.KS-PC-2\r\nKS_RUNNER_ENDE\r\n")})
    assert _ist(kar.sammle(frage, wurzel=WURZEL)) == {"runner:namen": "fehlt: ks-vortest-1"}
    # erfolgreicher Aufruf ohne Treffer: alle Namen fehlen, sortiert
    _ersatz(monkeypatch, {"powershell": lambda argv: (0, "KS_RUNNER_ENDE\r\n")})
    assert _ist(kar.sammle(frage, wurzel=WURZEL)) == {"runner:namen": "fehlt: ks-pc-2, ks-vortest-1"}
    # Frage ohne Schluessel runner: keine Runner-Zeile, kein Aufruf
    aufrufe = _ersatz(monkeypatch, {})
    assert kar.sammle(_fragen(), wurzel=WURZEL) == [] and aufrufe == []


def test_runner_abfrage_fehler_nie_fehlt(tmp_path, monkeypatch, capsys):
    # Festlegungen 1 und 3. Faengt: Abfragefehler (Exit, fehlende/falsche Schlussmarke, fremde Zeile, nicht
    # startbares PowerShell) als "fehlt" oder "vorhanden"; Programmausgabe in Ist oder Hinweis; Rechner ohne Eintrag
    # als messbar; ein Eintrag mit leeren Listen ist eine Frage mit leerer Namensliste (nie vorab).
    frage = _fragen(runner=[{"id": "runner:namen", "namen": ["ks-pc-1"]}])

    def weg(argv):
        raise FileNotFoundError("powershell")

    faelle = [
        lambda argv: (1, "KS_RUNNER_ENDE\r\n"),
        lambda argv: (0, "actions.runner.acme.ks-pc-1\r\n"),
        lambda argv: (0, "fremde Zeile\r\nKS_RUNNER_ENDE\r\n"),
        lambda argv: (0, "KS_RUNNER_ENDE\r\nactions.runner.acme.ks-pc-1\r\n"),
        lambda argv: (0, "actions.runner.acme.ks-pc-1\r\nKS_RUNNER_ENDE\r\n" + GEHEIM + "\r\n"),
        lambda argv: (0, GEHEIM + "\r\nKS_RUNNER_ENDE\r\n"),
        weg,
    ]
    for antwort in faelle:
        _ersatz(monkeypatch, {"powershell": antwort})
        ergebnis = kar.sammle(frage, wurzel=WURZEL)
        assert _ist(ergebnis) == {"runner:namen": None}, antwort
        assert ergebnis[0]["lage"] == "nicht_messbar"
        assert ergebnis[0]["hinweis"] == "Runner-Dienste nicht messbar"
        _kein_geheimnis(ergebnis, capsys)
    voll = {"runner_praefix": "p", "runner_test": ["x"], "runner_vortest": [], "runner_gate": []}
    for name, daten in (("unbekannt", {"_zweck": "x", "rechner": {"anders": voll}}),
                        ("leer", {"_zweck": "x", "rechner": {"leer": dict(voll, runner_test=[])}})):
        pfad = tmp_path / "rechner.json"
        pfad.write_text(json.dumps(daten), encoding="utf-8")
        soll = {"schichten": {"grund": {}, "verbund": {
                    "zusaetze": [{"id": "runner:namen", "soll": "vorhanden", "quelle": "q"}]}},
                "rechner": {name: {}}}
        fragen, vorab = kar.fragen_aus_soll(soll, name, pfad)
        if name == "unbekannt":
            assert fragen["runner"] == [] and vorab.get("runner:namen") == "keine Runner-Namen in config/rechner.json"
        else:
            # V7: Erwartung geaendert nach Festlegung 1 (E5b, #4648) und Planer-Kommentar: ein Eintrag mit bewusst
            # leeren Namenslisten ist keine Abweichung mehr, sondern eine Frage mit leerer Liste (vorher vorab).
            assert fragen["runner"] == [{"id": "runner:namen", "namen": []}]
            assert "runner:namen" not in vorab


def test_runner_leere_listen_vorhanden_ohne_aufruf(tmp_path, monkeypatch, capsys):
    # Festlegung 1 (E5b, #4648). Faengt: ein Rechner mit bewusst leeren Namenslisten (ein fehlendes runner_org zaehlt
    # als leer) bleibt "nicht messbar" oder loest einen PowerShell-Aufruf aus, lokal wie fern.
    # Faengt nicht: ob ein Rechner ohne Eintrag doch Dienste hat oder Prometheus die Regel geladen hat.
    rechner = {"_zweck": "x", "rechner": {"leer": {
        "runner_praefix": "p", "runner_test": [], "runner_vortest": [], "runner_gate": []}}}
    pfad = tmp_path / "rechner.json"
    pfad.write_text(json.dumps(rechner), encoding="utf-8")
    soll = {"schichten": {"grund": {}, "verbund": {"zusaetze": [
                {"id": "runner:namen", "soll": "vorhanden", "quelle": "q"}]}},
            "rechner": {"leer": {}}}
    aufrufe = _ersatz(monkeypatch, {})  # jeder Popen-Aufruf waere hier ein Fehler
    fragen, vorab = kar.fragen_aus_soll(soll, "leer", pfad)
    assert fragen["runner"] == [{"id": "runner:namen", "namen": []}]
    assert vorab == {}
    ergebnis = kar.sammle(fragen, wurzel=WURZEL)
    assert _ist(ergebnis) == {"runner:namen": "vorhanden"}
    assert ergebnis[0]["lage"] == "gemessen" and ergebnis[0]["hinweis"] is None
    assert aufrufe == []
    ist = kar.ist_lokal(soll, "leer", pfad, wurzel=WURZEL)
    assert _ist(ist) == {"runner:namen": "vorhanden"}
    assert ist[0]["lage"] == "gemessen" and ist[0]["hinweis"] is None
    assert aufrufe == []
    # Fern-Weg: der mitgesendete Sammler-Quelltext liefert dasselbe ohne Aufruf.
    exec(kar.sammler_quelltext(fragen), {})
    zeilen = [z for z in capsys.readouterr().out.splitlines() if z.startswith("KS_ABGLEICH_IST ")]
    assert len(zeilen) == 1
    fern = json.loads(zeilen[0][len("KS_ABGLEICH_IST "):])
    assert _ist(fern) == {"runner:namen": "vorhanden"}
    assert fern[0]["lage"] == "gemessen" and aufrufe == []


# --------------------------------------------------------------------------- #
# T6109 E3: Soll-Art haken. Alle Dateien sind Attrappen unter tmp_path (System-Datei, ~/.codex, Orca-Ordner,
# Werkzeug-Klon, Hauptordner); keine echte Benutzer-Datei wird gelesen.
# --------------------------------------------------------------------------- #
HAKEN_NAMEN = ["gate", "helferstart", "marke", "wieder", "nachzug-start", "nachzug", "nachzug-abruf",
               "disziplin", "nachzug-stop", "nachzug-bericht", "selbstanklage"]
ALLE_FEHLEN = "fehlt: " + ", ".join(HAKEN_NAMEN)
ORCA_GRUPPE = {"hooks": [{"type": "command", "command": "C:/x/orca/agent-hooks/codex-hook.cmd"}]}


def _haken_soll(*zeilen):
    return {"schichten": {"grund": {}, "verbund": {"haken": list(zeilen)}}, "rechner": {"x": {}}}


def _schreibe_json(pfad, daten):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps(daten), encoding="utf-8")


class _HakenWelt:
    def __init__(self, tmp_path, monkeypatch):
        basis = tmp_path.resolve()
        self.system = basis / "system" / "hooks.json"
        self.benutzer = basis / "heim" / ".codex" / "hooks.json"
        self.orca = basis / "appdata" / "orca"
        self.klon = basis / "fremd" / "ks-bau" / "_haupt"
        for name in ("USERPROFILE", "HOME"):
            monkeypatch.setenv(name, str(basis / "heim"))
        monkeypatch.setenv("APPDATA", str(basis / "appdata"))
        monkeypatch.setenv("KS_FREMD_ABLAGE", str(basis / "fremd"))
        for name in ("KS_SYSTEM_ORT", "KS_MAIN_ROOT", "MAIN_ROOT"):
            monkeypatch.delenv(name, raising=False)
        for name in ("codex_user_einstieg.py", "absender_marke_adapter.py"):
            _schreibe_json(self.klon / "scripts" / "hooks" / name, "Attrappe")
        self.zeile = {"id": "haken:codex", "soll": "vorhanden", "ort": self.system.as_posix(),
                      "auch_suchen_in": "codex_dateien", "erwartet_aus": "scripts/codex_haken_einrichten.py:ks_gruppen", "quelle": "q"}

    def richtig(self):
        return {"hooks": kar.ks_gruppen((self.klon / "scripts" / "hooks" / "codex_user_einstieg.py").as_posix())}

    def fragen(self):
        fragen, vorab = kar.fragen_aus_soll(_haken_soll(self.zeile), "x")
        assert vorab == {}
        return fragen

    def messen(self):
        ergebnis = kar.sammle(self.fragen(), wurzel=WURZEL)
        assert [e["id"] for e in ergebnis] == ["haken:codex"]
        return ergebnis[0]


def _gruppe(daten, ziel):
    """(Ereignis, Gruppe, Haken) des Eintrags mit diesem Ziel."""
    return next((ereignis, g, h) for ereignis, gruppen in daten["hooks"].items() for g in gruppen
                for h in g["hooks"] if h["command"].endswith(" " + ziel))


def _nur(daten, ziel):
    ereignis, gruppe, haken = _gruppe(daten, ziel)
    return {"hooks": {ereignis: [dict(gruppe, hooks=[haken])]}}


def _ohne(daten, ziel):
    _, gruppe, haken = _gruppe(daten, ziel)
    gruppe["hooks"].remove(haken)
    return daten


def test_haken_datei_fehlt(tmp_path, monkeypatch):
    # Faengt: fehlende System-Datei gilt als gleich oder nicht messbar, Namen fehlen, Lauf endet ohne Fehler.
    welt = _HakenWelt(tmp_path, monkeypatch)
    zeile = welt.messen()
    assert (zeile["ist"], zeile["lage"]) == (ALLE_FEHLEN + " (Datei fehlt)", "gemessen")
    rows, _, _ = kar._vergleiche([welt.zeile], [zeile], {}, {})
    assert rows[0]["status"] == "unbegruendet"
    assert kar._gesamt_exit([kar._rechner_urteil(kar.ERHOBEN, rows)], False) == 1


def test_haken_nur_orca_eintraege(tmp_path, monkeypatch):
    # Faengt: "Datei da" gilt als gleich, obwohl nur Orca-Eintraege darin stehen (Bestandsaufnahme beider Rechner).
    welt = _HakenWelt(tmp_path, monkeypatch)
    nur_orca = {"hooks": {"Stop": [ORCA_GRUPPE], "PreToolUse": [ORCA_GRUPPE]}}
    _schreibe_json(welt.system, nur_orca)
    _schreibe_json(welt.benutzer, nur_orca)
    assert welt.messen()["ist"] == ALLE_FEHLEN


def test_haken_falscher_filter_doppelt_skript_fehlt(tmp_path, monkeypatch):
    # Faengt: falscher Filter, doppelter Eintrag (auch unter fremdem Ereignis) oder fehlendes Skript gilt als gleich.
    welt = _HakenWelt(tmp_path, monkeypatch)
    _schreibe_json(welt.system, welt.richtig())
    assert welt.messen()["ist"] == "vorhanden"
    daten = welt.richtig()
    _gruppe(daten, "gate")[1]["matcher"] = "^(Bash)$"
    ereignis, gruppe, _ = _gruppe(daten, "helferstart")
    daten["hooks"][ereignis].append(gruppe)
    daten["hooks"]["Stop"] += _nur(daten, "wieder")["hooks"]["SessionStart"]
    _schreibe_json(welt.system, daten)
    (welt.klon / "scripts" / "hooks" / "absender_marke_adapter.py").unlink()
    assert welt.messen()["ist"] == ("anders: gate (Filter), helferstart (doppelt), marke (Skript fehlt), "
                                    "wieder (doppelt)")


def test_haken_zeitgrenze_kleiner_oder_fehlend_ist_anders(tmp_path, monkeypatch):
    # Faengt: eine zu kurze oder fehlende Zeitgrenze (Schutz bricht ab) gilt als gleich.
    welt = _HakenWelt(tmp_path, monkeypatch)
    daten = welt.richtig()
    _gruppe(daten, "gate")[2]["timeout"] = 9
    del _gruppe(daten, "wieder")[2]["timeout"]
    _schreibe_json(welt.system, daten)
    assert welt.messen()["ist"] == "anders: gate (Zeitgrenze), wieder (Zeitgrenze)"


def test_haken_zeitgrenze_groesser_ist_gleich(tmp_path, monkeypatch):
    # Faengt: Fehlalarm bei groesserer Grenze oder bei einer Grenze, wo keine erwartet wird.
    welt = _HakenWelt(tmp_path, monkeypatch)
    daten = welt.richtig()
    _gruppe(daten, "gate")[2]["timeout"] = 11
    _gruppe(daten, "nachzug")[2]["timeout"] = 1
    _schreibe_json(welt.system, daten)
    assert welt.messen()["ist"] == "vorhanden"


def test_haken_anderer_ort_ist_anders(tmp_path, monkeypatch):
    # Faengt: ein Eintrag, der eine alte Fassung des Skripts an anderem Ort startet, gilt als gleich.
    welt = _HakenWelt(tmp_path, monkeypatch)
    daten = welt.richtig()
    haken = _gruppe(daten, "gate")[2]
    haken["command"] = haken["command"].replace("/ks-bau/_haupt/", "/alt/")
    _schreibe_json(welt.system, daten)
    assert welt.messen()["ist"] == "anders: gate (Ort)"


def test_haken_nur_in_benutzer_datei_ist_ort(tmp_path, monkeypatch):
    # Faengt: ein laufender Schutz aus der Benutzer-Datei wird als fehlend gemeldet oder gilt als gleich.
    welt = _HakenWelt(tmp_path, monkeypatch)
    _schreibe_json(welt.system, _ohne(welt.richtig(), "gate"))
    _schreibe_json(welt.benutzer, _nur(welt.richtig(), "gate"))
    assert welt.messen()["ist"] == "anders: gate (Ort)"


def test_haken_system_und_benutzer_ist_doppelt(tmp_path, monkeypatch):
    # Faengt: der Doppellauf aus System- und Benutzer-Datei gilt als gleich.
    welt = _HakenWelt(tmp_path, monkeypatch)
    _schreibe_json(welt.system, welt.richtig())
    _schreibe_json(welt.benutzer, _nur(welt.richtig(), "gate"))
    assert welt.messen()["ist"] == "anders: gate (doppelt)"


def test_haken_mehrere_codex_ordner_mit_gattung(tmp_path, monkeypatch):
    # Faengt: ein KS-Haken in einem Orca-Ordner bleibt unbemerkt oder ist nicht als Orca erkennbar.
    welt = _HakenWelt(tmp_path, monkeypatch)
    _schreibe_json(welt.system, welt.richtig())
    _schreibe_json(welt.orca / "codex-runtime-home" / "home" / "hooks.json", _nur(welt.richtig(), "wieder"))
    for konto in ("konto-a", "konto-b"):
        _schreibe_json(welt.orca / "codex-accounts" / konto / "home" / "hooks.json", _nur(welt.richtig(), "gate"))
    assert welt.messen()["ist"] == ("Orca-Laufordner: anders: wieder (doppelt); "
                                    "Orca-Profil: anders: gate (doppelt)")


def test_haken_meldung_ohne_konto_kennung(tmp_path, monkeypatch, capsys):
    # Faengt: die Konto-Kennung aus dem Orca-Pfad steht in Ergebnis oder Ausgabe; gesperrter Ordner gilt als leer.
    import codex_haken_einrichten
    welt = _HakenWelt(tmp_path, monkeypatch)
    kennung = "kennung-7f3a9"
    _schreibe_json(welt.orca / "codex-accounts" / kennung / "home" / "hooks.json", _nur(welt.richtig(), "gate"))
    zeile = welt.messen()
    assert zeile["ist"].endswith("Orca-Profil: anders: gate (Ort)")
    assert kennung not in json.dumps(zeile)

    def gesperrt(pfad):
        raise PermissionError(str(pfad))

    monkeypatch.setattr(codex_haken_einrichten, "_vorhanden", gesperrt)
    zeile = welt.messen()
    assert (zeile["ist"], zeile["lage"]) == (None, "nicht_messbar")
    aus = capsys.readouterr()
    assert kennung not in json.dumps(zeile) + aus.out + aus.err


@pytest.mark.parametrize("inhalt", [
    "{kaputt GEHEIM-HAKEN", '["GEHEIM-HAKEN"]', '{"hooks": []}', '{"hooks": {"Stop": {}}}',
    '{"hooks": {"Stop": ["GEHEIM-HAKEN"]}}', '{"hooks": {"Stop": [{"hooks": ["GEHEIM-HAKEN"]}]}}',
])
@pytest.mark.parametrize("ziel", ["system", "benutzer"])
def test_haken_unlesbar_ist_nicht_messbar(tmp_path, monkeypatch, capsys, inhalt, ziel):
    # Faengt: Lesefehler oder fremde Form wird zu "fehlt" oder "vorhanden"; Datei-Inhalt kommt in die Ausgabe.
    welt = _HakenWelt(tmp_path, monkeypatch)
    _schreibe_json(welt.system, welt.richtig())
    pfad = getattr(welt, ziel)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt, encoding="utf-8")
    zeile = welt.messen()
    assert (zeile["ist"], zeile["lage"]) == (None, "nicht_messbar")
    assert "GEHEIM" not in json.dumps(zeile) + capsys.readouterr().err


def test_haken_ausgabe_ohne_befehlstext(tmp_path, monkeypatch, capsys):
    # Faengt: Befehl oder Argument aus der Datei steht im Ist-Wert; fern kommt Fremdtext als Ist-Wert durch.
    welt = _HakenWelt(tmp_path, monkeypatch)
    daten = welt.richtig()
    haken = _gruppe(daten, "gate")[2]
    haken["command"] += " --token GEHEIM-HAKEN"
    _schreibe_json(welt.system, daten)
    _schreibe_json(welt.benutzer, _nur(welt.richtig(), "wieder"))
    zeile = welt.messen()
    assert zeile["ist"] == "anders: gate (Ort), wieder (doppelt)"
    assert "GEHEIM" not in json.dumps(zeile) + capsys.readouterr().err

    def fern(ist):
        return kar._fern_ist_form([{"id": "haken:codex", "ist": ist, "lage": "gemessen", "hinweis": None}],
                                  {"haken:codex": HAKEN_NAMEN})

    for gut in ("vorhanden", zeile["ist"], ALLE_FEHLEN + " (Datei fehlt)",
                "fehlt: gate; anders: wieder (Skript fehlt); Orca-Profil: anders: gate (doppelt)"):
        assert fern(gut)["haken:codex"]["ist"] == gut
    for schlecht in ("fehlt", "fehlt: GEHEIM-HAKEN", "anders: gate (GEHEIM-HAKEN)", "vorhanden; GEHEIM-HAKEN",
                     "GEHEIM-HAKEN: anders: gate (Ort)", "fehlt: gate, python x.py", True):
        assert fern(schlecht) is None, schlecht


def test_haken_erwartung_kommt_aus_einrichter(tmp_path, monkeypatch):
    # Faengt: eine zweite, hier nachgeschriebene Haken-Liste, die dem Einrichter nicht folgt.
    welt = _HakenWelt(tmp_path, monkeypatch)
    assert [e["name"] for e in welt.fragen()["haken"][0]["erwartet"]] == HAKEN_NAMEN
    befehl = 'python "x/scripts/hooks/codex_user_einstieg.py" neuziel'
    monkeypatch.setattr(kar, "ks_gruppen", lambda pfad: {"Stop": [{"hooks": [{"command": befehl, "timeout": 7}]}]})
    assert [(e["name"], e["ereignis"], e["zeitgrenze"]) for e in welt.fragen()["haken"][0]["erwartet"]] == [
        ("neuziel", "Stop", 7)]
    assert welt.messen()["ist"] == "fehlt: neuziel (Datei fehlt)"


def _claude_settings(*skripte):
    return {"hooks": {"UserPromptSubmit": [{"hooks": [
        {"type": "command", "command": 'bash "$CLAUDE_PROJECT_DIR/scripts/hooks/%s"' % skript}
        for skript in skripte]}]}}


def _claude_zeile(zid, ort):
    return {"id": zid, "soll": "vorhanden", "ort": ort, "erwartet_aus": ".claude/settings.json:disziplin_melder.sh",
            "quelle": "q"}


def _claude_ordner(ordner, *skripte):
    _schreibe_json(ordner / ".claude" / "settings.json", _claude_settings(*skripte))
    _schreibe_json(ordner / "scripts" / "hooks" / "disziplin_melder.sh", "Attrappe")


def test_haken_claude_erwartung_aus_eigener_projekt_datei(tmp_path, monkeypatch):
    # Faengt: die Claude-Erwartung steht fest im Code oder nimmt fremde Skripte mit; fehlt der Eintrag in der
    # eigenen Projekt-Datei, laeuft der Abgleich weiter statt mit Datenfehler.
    welt = _HakenWelt(tmp_path, monkeypatch)
    projekt = tmp_path / "projekt"
    _claude_ordner(projekt, "anderes.sh", "disziplin_melder.sh")
    monkeypatch.setattr(kar, "WURZEL", projekt)
    soll = _haken_soll(_claude_zeile("haken:claude-code", "werkzeug:.claude/settings.json"))
    fragen, vorab = kar.fragen_aus_soll(soll, "x")
    assert vorab == {} and [e["name"] for e in fragen["haken"][0]["erwartet"]] == ["disziplin_melder"]
    _claude_ordner(welt.klon, "disziplin_melder.sh")
    assert kar.sammle(fragen, wurzel=WURZEL)[0]["ist"] == "vorhanden"
    _claude_ordner(welt.klon, "anderes.sh")
    assert kar.sammle(fragen, wurzel=WURZEL)[0]["ist"] == "fehlt: disziplin_melder"
    pfad = tmp_path / "soll.json"
    _schreibe_json(pfad, dict(soll, _zweck="z", _schema=1))
    assert [f.art for f in kar.lade_soll(pfad, RECHNER)[1]] == []
    _claude_ordner(projekt, "anderes.sh")
    assert [(f.art, f.id) for f in kar.lade_soll(pfad, RECHNER)[1]] == [("haken", "haken:claude-code")]


def test_haken_code_und_papier_klon_getrennt(tmp_path, monkeypatch):
    # Faengt: beide Claude-Zeilen pruefen denselben Ordner (lokal ist `wurzel` der Code-Klon).
    import wurzeln
    welt = _HakenWelt(tmp_path, monkeypatch)
    papier = tmp_path / "papier"
    monkeypatch.setattr(wurzeln, "systemorte", lambda: types.SimpleNamespace(hauptordner=str(papier)))
    _claude_ordner(tmp_path / "projekt", "disziplin_melder.sh")
    monkeypatch.setattr(kar, "WURZEL", tmp_path / "projekt")
    fragen, vorab = kar.fragen_aus_soll(_haken_soll(
        _claude_zeile("haken:claude-papier", ".claude/settings.json"),
        _claude_zeile("haken:claude-code", "werkzeug:.claude/settings.json")), "x")
    assert vorab == {}

    def ist():
        return _ist(kar.sammle(fragen, wurzel=welt.klon))

    _claude_ordner(welt.klon, "disziplin_melder.sh")
    assert ist() == {"haken:claude-papier": "fehlt: disziplin_melder (Datei fehlt)", "haken:claude-code": "vorhanden"}
    _claude_ordner(papier, "disziplin_melder.sh")
    _claude_ordner(welt.klon, "anderes.sh")
    assert ist() == {"haken:claude-papier": "vorhanden", "haken:claude-code": "fehlt: disziplin_melder"}

def test_haken_claude_zeile_wortgleich(tmp_path, monkeypatch, capsys):
    # Faengt: eine Claude-Zeile mit anderem Wortlaut (Claude fuehrt sie dann doppelt aus, oder sie tut nichts) gilt
    # als "vorhanden"; der Befehlstext steht im Ergebnis; der Fern-Weg verwirft den Grund.
    import wurzeln
    welt = _HakenWelt(tmp_path, monkeypatch)
    papier = tmp_path / "papier"
    monkeypatch.setattr(wurzeln, "systemorte", lambda: types.SimpleNamespace(hauptordner=str(papier)))
    echt = json.loads((WURZEL / ".claude" / "settings.json").read_text(encoding="utf-8"))
    (haken,) = [h for g in echt["hooks"]["UserPromptSubmit"] for h in g["hooks"] if "disziplin_melder" in h["command"]]
    zeile = haken["command"]
    fragen, vorab = kar.fragen_aus_soll(_haken_soll(
        _claude_zeile("haken:claude-code", "werkzeug:.claude/settings.json")), "x")
    assert vorab == {}
    _schreibe_json(welt.klon / "scripts" / "hooks" / "disziplin_melder.sh", "Attrappe")
    anders = "anders: disziplin_melder (Wortlaut)"
    for fall, befehl, soll in (
            ("gleich", zeile, "vorhanden"),
            ("davor", "exit 0; " + zeile, anders),
            ("Leerzeichen am Ende", zeile + " ", anders),
            ("doppelt innen", zeile.replace(" || ", "  || ", 1), anders),
            ("ohne Anfuehrungszeichen", zeile.replace('"', ""), anders),
            ("ein Anfuehrungszeichen fehlt", zeile.replace('bash "$f"', 'bash "$f'), anders),
            ("Gross/Klein", zeile.replace('bash "$f"', 'BASH "$f"'), anders),
            ("Gross/Klein im Pfad", zeile.replace("disziplin_melder", "Disziplin_Melder"), anders)):
        haken["command"] = befehl
        _schreibe_json(welt.klon / ".claude" / "settings.json", echt)
        ergebnis = kar.sammle(fragen, wurzel=WURZEL)
        assert [e["ist"] for e in ergebnis] == [soll], fall
        aus = capsys.readouterr()
        assert "CLAUDE_PROJECT_DIR" not in json.dumps(ergebnis) + aus.out + aus.err, fall
        assert kar._fern_ist_form(ergebnis, {"haken:claude-code": ["disziplin_melder"]}) is not None, fall



def _extra(daten, *befehle):
    daten["hooks"].setdefault("Stop", []).append({"hooks": [{"type": "command", "command": b} for b in befehle]})
    return daten


def test_haken_unerwarteter_ks_eintrag_ist_anders(tmp_path, monkeypatch):
    # Faengt: ein zurueckgebliebener oder neuer KS-Eintrag ausserhalb der Erwartung gilt als gleich; sein Name
    # steht in der Ausgabe.
    welt = _HakenWelt(tmp_path, monkeypatch)
    alt = 'python "x/scripts/hooks/codex_user_einstieg.py" GEHEIM-ALTZIEL'
    for system, benutzer, orca, soll in (
            (True, False, False, "anders: unbekannter KS-Haken"),
            (False, True, False, "anders: unbekannter KS-Haken"),
            (False, False, True, "Orca-Profil: anders: unbekannter KS-Haken")):
        _schreibe_json(welt.system, _extra(welt.richtig(), alt) if system else welt.richtig())
        _schreibe_json(welt.benutzer, _extra({"hooks": {}}, alt) if benutzer else {"hooks": {}})
        _schreibe_json(welt.orca / "codex-accounts" / "konto-a" / "home" / "hooks.json",
                       _extra({"hooks": {}}, alt) if orca else {"hooks": {}})
        zeile = welt.messen()
        assert zeile["ist"] == soll
        assert "GEHEIM" not in json.dumps(zeile)
        assert kar._fern_ist_form([zeile], {"haken:codex": HAKEN_NAMEN})["haken:codex"]["ist"] == soll


@pytest.mark.parametrize("befehl", [
    ["scripts/hooks/codex_user_einstieg.py"], None, 7,
    'python "x/scripts/hooks/codex_user_einstieg.py gate',
])
@pytest.mark.parametrize("ziel", ["system", "benutzer"])
def test_haken_falsch_geformter_befehl_ist_nicht_messbar(tmp_path, monkeypatch, befehl, ziel):
    # Faengt: ein falsch typisierter oder nicht zerlegbarer KS-Befehl wird still uebergangen und die Datei gilt als
    # gleich; Eintraege ohne command und fremde Befehle bleiben erlaubt.
    welt = _HakenWelt(tmp_path, monkeypatch)
    daten = _extra(welt.richtig(), 'fremd "offen')
    daten["hooks"]["Stop"].append({"hooks": [{"type": "prompt"}]})
    _schreibe_json(welt.system, daten)
    assert welt.messen()["ist"] == "vorhanden"
    _schreibe_json(getattr(welt, ziel), _extra(welt.richtig() if ziel == "system" else {"hooks": {}}, befehl))
    zeile = welt.messen()
    assert (zeile["ist"], zeile["lage"]) == (None, "nicht_messbar")


@pytest.mark.parametrize("programm", ['"C:/Program Files/x/python.exe"', "py -3"])
def test_haken_name_unabhaengig_vom_programm(tmp_path, monkeypatch, programm):
    # Faengt: ein Programm in Anfuehrungszeichen mit Leerzeichen oder eine Option vor dem Skript verfaelscht Name
    # oder Ort.
    welt = _HakenWelt(tmp_path, monkeypatch)
    daten = welt.richtig()
    for gruppen in daten["hooks"].values():
        for gruppe in gruppen:
            for haken in gruppe["hooks"]:
                haken["command"] = programm + haken["command"].removeprefix("python")
    _schreibe_json(welt.system, daten)
    assert welt.messen()["ist"] == "vorhanden"


def test_haken_ort_im_werkzeug_klon_ist_nicht_messbar(tmp_path, monkeypatch):
    # Faengt: ohne KS_SYSTEM_ORT gilt der Werkzeug-Klon als Hauptordner und es wird gegen falsche Ordner geprueft.
    import wurzeln
    welt = _HakenWelt(tmp_path, monkeypatch)
    for name in ("KS_FREMD_ABLAGE", "KS_SYSTEM_ORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(wurzeln, "systemorte", lambda **kw: types.SimpleNamespace(
        hauptordner=str(welt.klon), fremd_ordner=str(tmp_path / "falsch")))
    _claude_ordner(tmp_path / "projekt", "disziplin_melder.sh")
    monkeypatch.setattr(kar, "WURZEL", tmp_path / "projekt")
    fragen, vorab = kar.fragen_aus_soll(_haken_soll(
        welt.zeile, _claude_zeile("haken:claude-papier", ".claude/settings.json")), "x")
    assert vorab == {}
    assert [(e["ist"], e["lage"], e["hinweis"]) for e in kar.sammle(fragen, wurzel=WURZEL)] == [
        (None, "nicht_messbar", "Haken-Ort nicht bestimmbar")] * 2


# --------------------------------------------------------------------------- #
# T6109 E9: Codex-Fenstergroesse und abgeschaltete Haken. Alle Dateien sind Attrappen unter tmp_path.
# --------------------------------------------------------------------------- #
FENSTER = {"model_context_window": 1000000, "model_auto_compact_token_limit": 850000}


@pytest.fixture
def _konto_unter_tmp(tmp_path, monkeypatch):
    """ProgramData, Home und APPDATA unter tmp_path: nie die echten Codex-Ordner."""
    userbase = site.getuserbase()   # vor dem Umbiegen gemessen
    basis = tmp_path / "_konto"
    for name, teil in (("ProgramData", "programdata"), ("USERPROFILE", "heim"), ("HOME", "heim"),
                       ("APPDATA", "appdata")):
        (basis / teil).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name, str(basis / teil))
    monkeypatch.setenv("PYTHONUSERBASE", userbase)   # Benutzer-Pakete des Kindprozesses bleiben auffindbar
    return types.SimpleNamespace(
        system=basis / "programdata" / "OpenAI" / "Codex" / "config.toml",
        benutzer=basis / "heim" / ".codex" / "config.toml",
        orca=basis / "appdata" / "orca" / "codex-accounts" / "kennung-7f3a9" / "home" / "config.toml")


def _toml(pfad, text, kodierung="utf-8"):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(text.encode(kodierung))


def _werte_text(werte):
    return "".join("%s = %s\n" % paar for paar in werte.items())


def _fenster_fragen():
    return _fragen(einstellungen=[{"id": "einstellung:" + k, "ort": "%ProgramData%/OpenAI/Codex/config.toml",
                                   "schluessel": k, "soll": v} for k, v in FENSTER.items()])


def _fenster_ist(fenster, grenze):
    return {"einstellung:model_context_window": fenster, "einstellung:model_auto_compact_token_limit": grenze}


def test_fenster_datei_fehlt(_konto_unter_tmp):
    # Faengt: stille Luecke - ohne System-Datei gelten die Benutzer-Werte als "gleich".
    _toml(_konto_unter_tmp.benutzer, _werte_text(FENSTER))
    ergebnis = kar.sammle(_fenster_fragen(), wurzel=WURZEL)
    assert _ist(ergebnis) == _fenster_ist("fehlt", "fehlt")
    assert {z["lage"] for z in ergebnis} == {"gemessen"}
    _toml(_konto_unter_tmp.system, "[x]\na = 1\n")   # Datei da, Werte fehlen
    assert _ist(kar.sammle(_fenster_fragen(), wurzel=WURZEL)) == _fenster_ist("fehlt", "fehlt")


def test_fenster_ohne_tomllib_nicht_messbar(_konto_unter_tmp, monkeypatch):
    # Faengt: ohne jede config.toml meldet ein Python ohne tomllib "fehlt" statt "nicht messbar".
    monkeypatch.setitem(sys.modules, "tomllib", None)   # Import wirft wie vor Python 3.11
    ergebnis = kar.sammle(_fenster_fragen(), wurzel=WURZEL)
    assert {z["lage"] for z in ergebnis} == {"nicht_messbar"} and len(ergebnis) == 2
    assert all("tomllib fehlt" in str(z) for z in ergebnis)


def test_fenster_benutzer_wert_ueberstimmt(_konto_unter_tmp, monkeypatch):
    # Faengt: falsches Ist - ein Benutzer-Wert ueberstimmt unbemerkt, oder er verdeckt einen falschen System-Wert.
    welt = _konto_unter_tmp
    _toml(welt.system, _werte_text(FENSTER))
    assert _ist(kar.sammle(_fenster_fragen(), wurzel=WURZEL)) == _fenster_ist(1000000, 850000)
    _toml(welt.orca, "model_context_window = 300000\n")
    vorher = welt.orca.read_bytes()
    assert _ist(kar.sammle(_fenster_fragen(), wurzel=WURZEL)) == _fenster_ist(300000, 850000)
    assert welt.orca.read_bytes() == vorher
    _toml(welt.system, _werte_text(dict(FENSTER, model_context_window=5)))
    _toml(welt.orca, _werte_text(FENSTER))
    assert _ist(kar.sammle(_fenster_fragen(), wurzel=WURZEL)) == _fenster_ist(5, 850000)
    _toml(welt.system, "\ufeff" + _werte_text(FENSTER).replace("\n", "\r\n"))
    assert _ist(kar.sammle(_fenster_fragen(), wurzel=WURZEL)) == _fenster_ist(1000000, 850000)
    for pfad, text, kodierung in ((welt.orca, "kaputt [", "utf-8"), (welt.system, _werte_text(FENSTER), "utf-16")):
        _toml(pfad, text, kodierung)
        ergebnis = kar.sammle(_fenster_fragen(), wurzel=WURZEL)
        assert {(z["ist"], z["lage"]) for z in ergebnis} == {(None, "nicht_messbar")}
        _toml(welt.orca, "")
        _toml(welt.system, _werte_text(FENSTER))
    monkeypatch.setenv("ProgramData", "")   # Ort nicht aufloesbar: nie "fehlt"
    assert _ist(kar.sammle(_fenster_fragen(), wurzel=WURZEL)) == _fenster_ist(None, None)


def test_fenster_mehrere_abweichende_benutzer_werte(_konto_unter_tmp):
    # Faengt: die Begruendung fuer einen Benutzer-Wert verdeckt einen zweiten, anderen falschen Wert.
    welt = _konto_unter_tmp
    zid = "einstellung:model_context_window"
    zeilen = [{"id": zid, "soll": 1000000, "quelle": "q"}]
    eintraege = {zid: {"id": zid, "ist": "300000", "grund": "begruendet", "quelle": "q"}}

    def urteil():
        ergebnis = kar.sammle(_fenster_fragen(), wurzel=WURZEL)
        assert kar._fern_ist_form(ergebnis) is not None
        return _ist(ergebnis)[zid], kar._vergleiche(zeilen, ergebnis, eintraege, {})[0][0]["status"]

    _toml(welt.system, _werte_text(FENSTER))
    _toml(welt.benutzer, "model_context_window = 300000\n")
    assert urteil() == (300000, "begruendet")
    _toml(welt.orca, "model_context_window = 300000\n")   # gleicher Wert: bleibt eine Zahl
    assert urteil() == (300000, "begruendet")
    _toml(welt.orca, "model_context_window = 5000\n")
    assert urteil() == ("300000, 5000", "unbegruendet")
    _toml(welt.orca, 'model_context_window = "%s"\n' % GEHEIM)
    assert urteil() == ("300000, str", "unbegruendet")


def test_fenster_ausgabe_nur_zahlen(_konto_unter_tmp, capsys):
    # Faengt: fremder Datei-Inhalt (Werte, Parser-Text) in Ergebnis oder Ausgabe; NameError im gesendeten Quelltext.
    welt = _konto_unter_tmp
    _toml(welt.system, _werte_text(FENSTER) + 'fremd = "%s"\n' % GEHEIM)
    _toml(welt.benutzer, 'model_context_window = "%s"\n[x]\ny = "%s"\n' % (GEHEIM, GEHEIM))
    ergebnis = kar.sammle(_fenster_fragen(), wurzel=WURZEL)
    assert _ist(ergebnis) == _fenster_ist("str", 850000)
    _kein_geheimnis(ergebnis, capsys)
    assert kar._fern_ist_form(ergebnis) is not None
    lauf = subprocess.run([sys.executable, "-c", _gepackt(_fenster_fragen())], cwd=WURZEL,
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    aus, fehl = lauf.stdout.decode("utf-8"), lauf.stderr.decode("utf-8", "replace")
    assert lauf.returncode == 0, aus + fehl
    assert _ist(json.loads(aus[len("KS_ABGLEICH_IST "):])) == _fenster_ist("str", 850000)
    assert GEHEIM not in aus + fehl
    _toml(welt.benutzer, 'x = "%s' % GEHEIM)
    ergebnis = kar.sammle(_fenster_fragen(), wurzel=WURZEL)
    assert _ist(ergebnis) == _fenster_ist(None, None)
    _kein_geheimnis(ergebnis, capsys)


def test_haken_abgeschaltet_ist_anders(tmp_path, monkeypatch, _konto_unter_tmp):
    # Faengt: hooks = false in einer benutzten config.toml meldet "gleich"; der Fern-Weg verwirft die Meldung.
    welt = _HakenWelt(tmp_path, monkeypatch)
    _schreibe_json(welt.system, welt.richtig())
    namen = [e["name"] for e in welt.fragen()["haken"][0]["erwartet"]]
    system = welt.system.parent / "config.toml"
    benutzer = welt.benutzer.parent / "config.toml"
    orca = welt.orca / "codex-accounts" / "kennung-7f3a9" / "home" / "config.toml"
    for pfad in (system, benutzer, orca):
        _toml(pfad, "[features]\nhooks = true\n")
    assert welt.messen()["ist"] == "vorhanden"
    for pfad in (system, benutzer, orca):
        _toml(pfad, "[features]\n")
    # Audit 8ddd4863a931: der Benutzer-Wert gewinnt; der System-Wert zaehlt nur in Ordnern ohne eigenen Wert.
    beide = "anders: Haken abgeschaltet; Orca-Profil: anders: Haken abgeschaltet"
    for pfad, soll in ((system, beide), (benutzer, "anders: Haken abgeschaltet"),
                       (orca, "Orca-Profil: anders: Haken abgeschaltet")):
        _toml(pfad, "\ufeff[features]\r\nhooks = false\r\n")
        zeile = welt.messen()
        assert (zeile["ist"], zeile["lage"]) == (soll, "gemessen")
        assert "kennung-7f3a9" not in json.dumps(zeile)
        assert kar._fern_ist_form([zeile], {"haken:codex": namen}) is not None
        _toml(pfad, "[features]\n")
        assert welt.messen()["ist"] == "vorhanden"
    for pfad in (system, benutzer):
        _toml(pfad, "[features]\nhooks = false\n")
    _toml(orca, "[features]\nhooks = true\n")
    assert welt.messen()["ist"] == "anders: Haken abgeschaltet"   # ohne Doppelnennung
    _toml(orca, "kaputt [")
    zeile = welt.messen()
    assert (zeile["ist"], zeile["lage"]) == (None, "nicht_messbar")


def _schalter_welt(tmp_path, monkeypatch):
    """(welt, system, benutzer, orca): richtige System-Haken, dazu die drei config.toml-Orte."""
    welt = _HakenWelt(tmp_path, monkeypatch)
    _schreibe_json(welt.system, welt.richtig())
    return (welt, welt.system.parent / "config.toml", welt.benutzer.parent / "config.toml",
            welt.orca / "codex-accounts" / "kennung-7f3a9" / "home" / "config.toml")


def test_haken_abgeschaltet_benutzer_wert_gewinnt(tmp_path, monkeypatch, _konto_unter_tmp):
    # Faengt: falscher Alarm, obwohl jeder Codex-Ordner die System-Abschaltung mit true ueberstimmt.
    welt, system, benutzer, orca = _schalter_welt(tmp_path, monkeypatch)
    _toml(system, "[features]\nhooks = false\n")
    for pfad in (benutzer, orca):
        _toml(pfad, "[features]\nhooks = true\n")
    assert welt.messen()["ist"] == "vorhanden"
    _toml(orca, "[features]\n")   # ohne eigenen Wert gilt der System-Wert
    assert welt.messen()["ist"] == "Orca-Profil: anders: Haken abgeschaltet"


def test_haken_abgeschaltet_mischt_erst_die_dateien(tmp_path, monkeypatch, _konto_unter_tmp):
    # Faengt: Schalter je Datei statt gemischt - "hooks" der System-Datei geht vor "codex_hooks" des Benutzers.
    welt, system, benutzer, orca = _schalter_welt(tmp_path, monkeypatch)
    _toml(system, "[features]\nhooks = false\n")
    for pfad in (benutzer, orca):
        _toml(pfad, "[features]\ncodex_hooks = true\n")
    assert welt.messen()["ist"] == "anders: Haken abgeschaltet; Orca-Profil: anders: Haken abgeschaltet"
    _toml(system, "[features]\nhooks = true\n")
    for pfad in (benutzer, orca):
        _toml(pfad, "[features]\ncodex_hooks = false\n")
    assert welt.messen()["ist"] == "vorhanden"


def test_haken_abgeschaltet_alter_name(tmp_path, monkeypatch, _konto_unter_tmp):
    # Faengt: der alte Schalter-Name codex_hooks schaltet ab und der Abgleich meldet "vorhanden".
    welt, system, benutzer, _orca = _schalter_welt(tmp_path, monkeypatch)
    for pfad in (system, benutzer):
        _toml(pfad, "[features]\ncodex_hooks = false\n")
        assert welt.messen()["ist"] == "anders: Haken abgeschaltet"
        _toml(pfad, "[features]\ncodex_hooks = false\nhooks = true\n")   # beide: hooks gilt
        assert welt.messen()["ist"] == "vorhanden"
        _toml(pfad, "[features]\ncodex_hooks = 0\n")   # kein Wahrheitswert
        assert welt.messen()["ist"] == "vorhanden"
        _toml(pfad, "[features]\n")


def test_soll_claude_zeilen_und_projekt_eintrag_zusammen(tmp_path, monkeypatch):
    # Faengt: die echte Soll-Zeile passt nicht zum echten Projekt-Eintrag (Datenfehler, nie "vorhanden") oder
    # ein abweichender Wortlaut im Ziel gilt als gleich.
    import wurzeln
    welt = _HakenWelt(tmp_path, monkeypatch)
    soll, fehler = kar.lade_soll()
    assert fehler == []
    zeilen = [z for z in soll["schichten"]["verbund"]["haken"] if z["id"].startswith("haken:claude-")]
    assert [(z["id"], z["ort"]) for z in zeilen] == [("haken:claude-papier", ".claude/settings.json"),
                                                    ("haken:claude-code", "werkzeug:.claude/settings.json"),
                                                    ("haken:claude-persoenlich", "claude_dateien")]
    echt = json.loads((WURZEL / ".claude" / "settings.json").read_text(encoding="utf-8"))
    papier = tmp_path / "papier"
    monkeypatch.setattr(wurzeln, "systemorte", lambda: types.SimpleNamespace(hauptordner=str(papier)))
    fragen, vorab = kar.fragen_aus_soll(_haken_soll(*zeilen), "x")
    assert vorab == {}
    for ordner in (papier, welt.klon):
        _schreibe_json(ordner / "scripts" / "hooks" / "disziplin_melder.sh", "Attrappe")
        _schreibe_json(ordner / ".claude" / "settings.json", echt)
    (eintrag,) = [h for g in echt["hooks"]["UserPromptSubmit"] for h in g["hooks"] if "disziplin_melder" in h["command"]]
    _schreibe_json(welt.benutzer.parent.parent / ".claude" / "settings.json",
                   {"hooks": {"UserPromptSubmit": [{"hooks": [eintrag]}]}})
    assert [e["ist"] for e in kar.sammle(fragen, wurzel=WURZEL)] == ["vorhanden"] * 3
    haken = next(h for g in echt["hooks"]["UserPromptSubmit"] for h in g["hooks"]
                 if "disziplin_melder" in h["command"])
    haken["command"] = haken["command"].replace('|| bash "$f"', '||  bash  -x "$f"')
    _schreibe_json(welt.klon / ".claude" / "settings.json", echt)
    assert [e["ist"] for e in kar.sammle(fragen, wurzel=WURZEL)] == [
        "vorhanden", "anders: disziplin_melder (Wortlaut)", "vorhanden"]
    projekt = tmp_path / "projekt"
    _claude_ordner(projekt, "anderes.sh")
    datei = kar.SOLL_DATEI
    monkeypatch.setattr(kar, "WURZEL", projekt)
    assert [(f.art, f.id) for f in kar.lade_soll(datei, RECHNER)[1]] == [
        ("haken", "haken:claude-papier"), ("haken", "haken:claude-code"), ("haken", "haken:claude-persoenlich")]


# --------------------------------------------------------------------------- #
# T6109 E6: Klon am neuen oder alten Ort, persoenliche Claude-Dateien. Alles unter tmp_path.
# --------------------------------------------------------------------------- #
def _melder_eintrag():
    daten = json.loads((WURZEL / ".claude" / "settings.json").read_text(encoding="utf-8"))
    (eintrag,) = [h for g in daten["hooks"]["UserPromptSubmit"] for h in g["hooks"] if "disziplin_melder" in h["command"]]
    return eintrag


def _mitgesendet(fragen, capsys):
    """Fuehrt den Quelltext des Fern-Wegs aus und liefert seine Ist-Zeilen."""
    exec(kar.sammler_quelltext(fragen), {})
    (zeile,) = [z for z in capsys.readouterr().out.splitlines() if z.startswith("KS_ABGLEICH_IST ")]
    return json.loads(zeile[len("KS_ABGLEICH_IST "):])


def test_klon_ort_ohne_ticket_sitzung_beide_orte(tmp_path, monkeypatch, capsys):
    # Faengt: der mitgesendete Sammler laedt ticket_sitzung (fern ohne psutil: "nicht messbar"), findet den
    # umgezogenen Klon oder Hauptordner nicht, oder erwartet die Haken am falschen Ort.
    welt = _HakenWelt(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "path", list(sys.path))                  # der Quelltext traegt scripts/ ein
    monkeypatch.setitem(sys.modules, "ticket_sitzung", None)          # Attrappe: jeder Import bricht ab
    ort = tmp_path.resolve() / "ort"
    ort.mkdir()
    for name in ("KS_FREMD_ABLAGE", "KS_WORKTREES_ROOT", "KS_TICKET_WORKTREES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    echt = json.loads((WURZEL / ".claude" / "settings.json").read_text(encoding="utf-8"))

    def klon(ordner, einstellungen=True):
        (ordner / ".git").mkdir(parents=True)
        for name in ("codex_user_einstieg.py", "absender_marke_adapter.py", "disziplin_melder.sh"):
            _schreibe_json(ordner / "scripts" / "hooks" / name, "Attrappe")
        if einstellungen:
            _schreibe_json(ordner / ".claude" / "settings.json", echt)
        return ordner

    fragen, vorab = kar.fragen_aus_soll(_haken_soll(
        welt.zeile, _claude_zeile("haken:claude-papier", ".claude/settings.json"),
        _claude_zeile("haken:claude-code", "werkzeug:.claude/settings.json")), "x")
    assert vorab == {}

    def haken_auf(ordner):
        _schreibe_json(welt.system, {"hooks": kar.ks_gruppen(
            (ordner / "scripts" / "hooks" / "codex_user_einstieg.py").as_posix())})

    def ist():
        return [e["ist"] for e in _mitgesendet(fragen, capsys)]

    alt = klon(ort / "Bau_System.fremd" / "ks-bau" / "_haupt")
    klon(ort / "Bau_System")
    haken_auf(alt)
    assert ist() == ["vorhanden"] * 3
    neu = klon(ort / "ks-bau" / "_haupt", einstellungen=False)
    klon(ort / "kalter-stern" / "_haupt", einstellungen=False)
    assert ist() == ["vorhanden"] * 3                                 # stehen beide, gilt der alte
    for ordner in (alt, ort / "Bau_System"):
        (ordner / ".git").rmdir()
    codex, papier, code = ist()                                       # steht nur der neue, dieser
    assert codex.startswith("anders: ") and "gate (Ort)" in codex
    assert papier == code == "fehlt: disziplin_melder (Datei fehlt)"
    haken_auf(neu)
    assert ist()[0] == "vorhanden"
    (neu / "scripts" / "hooks" / "absender_marke_adapter.py").unlink()
    assert ist()[0] == "anders: marke (Skript fehlt)"


def test_klon_ort_gleiche_regel_wie_einrichter(tmp_path, monkeypatch, capsys):
    # Faengt: stehen beide Klone, erwartet der Abgleich die Haken am neuen Ort, der Einrichter schreibt den alten;
    # oder ein verknuepfter KS_SYSTEM_ORT ergibt "(Ort)", weil nur der Einrichter den Pfad aufloest.
    import wurzeln
    welt = _HakenWelt(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "path", list(sys.path))
    for name in ("KS_FREMD_ABLAGE", "KS_WORKTREES_ROOT", "KS_TICKET_WORKTREES"):
        monkeypatch.delenv(name, raising=False)
    ort, link = tmp_path.resolve() / "ort", tmp_path.resolve() / "link"
    ort.mkdir()
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(ort), str(link))                   # ohne Administrator
    else:
        link.symlink_to(ort, target_is_directory=True)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(link))
    alt, neu = ort / "Bau_System.fremd" / "ks-bau" / "_haupt", ort / "ks-bau" / "_haupt"
    for ordner in (alt, neu, ort / "Bau_System"):
        (ordner / ".git").mkdir(parents=True)
        for name in ("codex_user_einstieg.py", "absender_marke_adapter.py"):
            _schreibe_json(ordner / "scripts" / "hooks" / name, "Attrappe")
    fragen, vorab = kar.fragen_aus_soll(_haken_soll(welt.zeile), "x")
    assert vorab == {}

    def pruefe(erwartet):
        einrichter = Path(wurzeln.code_grundkopie(wurzeln.systemorte().fremd_ordner)).resolve()
        assert einrichter == erwartet
        _schreibe_json(welt.system, {"hooks": kar.ks_gruppen(
            (einrichter / "scripts" / "hooks" / "codex_user_einstieg.py").as_posix())})
        assert [e["ist"] for e in _mitgesendet(fragen, capsys)] == ["vorhanden"]

    pruefe(alt)                                                       # beide stehen
    (alt / ".git").rmdir()
    pruefe(neu)                                                       # nur der neue


def _persoenlich_welt(tmp_path, monkeypatch):
    welt = _HakenWelt(tmp_path, monkeypatch)
    basis = tmp_path.resolve()
    fragen, vorab = kar.fragen_aus_soll(_haken_soll(_claude_zeile("haken:claude-persoenlich", "claude_dateien")), "x")
    assert vorab == {}
    benutzer = basis / "heim" / ".claude" / "settings.json"
    _schreibe_json(welt.klon / "scripts" / "hooks" / "disziplin_melder.sh", "Attrappe")

    def profil(name):
        return basis / "appdata" / "orca" / "claude-profiles" / name / "home" / "settings.json"

    return welt, fragen, benutzer, profil


def _einstellungen(*befehle, ereignis="UserPromptSubmit"):
    eintrag = _melder_eintrag()
    return {"hooks": {ereignis: [{"hooks": [dict(eintrag, command=b) for b in befehle]}]}}


def _fern_persoenlich(ist):
    zid = "haken:claude-persoenlich"
    return kar._fern_ist_form([{"id": zid, "ist": ist, "lage": "gemessen", "hinweis": None}],
                              {zid: ["disziplin_melder"]}, {zid})


def test_persoenliche_zeile_fehlt_oder_anders(tmp_path, monkeypatch, capsys):
    # Faengt: eine persoenliche Datei ohne, mit abweichendem oder doppeltem Eintrag gilt als gleich; ein Profil
    # wird uebersehen; unlesbar oder gesperrt wird zu "fehlt"; der Fern-Weg verwirft die neuen Formen.
    import claude_haken_einrichten
    _, fragen, benutzer, profil = _persoenlich_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "path", list(sys.path))
    zeile = _melder_eintrag()["command"]

    def ist():
        (e,) = kar.sammle(fragen, wurzel=WURZEL)
        assert _mitgesendet(fragen, capsys) == [e]                     # fern derselbe Wert
        if e["ist"] is not None:
            assert _fern_persoenlich(e["ist"]) is not None, e["ist"]
        return e["ist"]

    assert ist() == "Claude-Benutzer: fehlt: disziplin_melder (Datei fehlt)"
    _schreibe_json(benutzer, {"model": "m"})
    assert ist() == "Claude-Benutzer: fehlt: disziplin_melder"
    _schreibe_json(benutzer, _einstellungen(zeile))
    assert ist() == "vorhanden"
    benutzer.write_bytes(b"\xef\xbb\xbf" + benutzer.read_bytes())
    assert ist() == "vorhanden"
    for daten, grund in ((_einstellungen(zeile + " "), "(Wortlaut)"), (_einstellungen(zeile, zeile), "(doppelt)"),
                         (_einstellungen(zeile, ereignis="Stop"), "(Ort)")):
        _schreibe_json(benutzer, daten)
        assert ist() == "Claude-Benutzer: anders: disziplin_melder " + grund
    _schreibe_json(benutzer, _einstellungen(zeile))
    profil("a").parent.mkdir(parents=True)                              # ohne Einstellungs-Datei: zaehlt nicht
    assert ist() == "vorhanden"
    _schreibe_json(profil("b"), {})
    assert ist() == "Orca-Profil: fehlt: disziplin_melder"
    _schreibe_json(profil("c"), _einstellungen(zeile + " "))
    assert ist() == ("Orca-Profil 1: fehlt: disziplin_melder; "
                     "Orca-Profil 2: anders: disziplin_melder (Wortlaut)")
    profil("c").write_text("{kaputt", encoding="utf-8")
    assert ist() is None
    profil("c").write_text("{}", encoding="utf-8")

    def gesperrt(pfad):
        raise PermissionError(str(pfad))

    monkeypatch.setattr(claude_haken_einrichten, "_vorhanden", gesperrt)
    (e,) = kar.sammle(fragen, wurzel=WURZEL)
    assert (e["ist"], e["lage"]) == (None, "nicht_messbar")


def test_persoenliche_zeile_fremder_befehl_zaehlt_nicht(tmp_path, monkeypatch, capsys):
    # Faengt: ein fremder Befehl, der den Melder-Pfad nur nennt, macht eine richtig eingerichtete Datei "anders"
    # oder gilt selbst als (abweichender) Melder.
    _, fragen, benutzer, _profil = _persoenlich_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "path", list(sys.path))
    zeile = _melder_eintrag()["command"]
    fremd = "echo scripts/hooks/disziplin_melder.sh geprueft"
    for befehle, soll in (((zeile, fremd), "vorhanden"), ((fremd,), "Claude-Benutzer: fehlt: disziplin_melder")):
        _schreibe_json(benutzer, _einstellungen(*befehle))
        (e,) = kar.sammle(fragen, wurzel=WURZEL)
        assert e["ist"] == soll
        assert _mitgesendet(fragen, capsys) == [e]


def test_persoenliche_zeile_ohne_inhalt_und_kennung(tmp_path, monkeypatch, capsys):
    # Faengt: Befehlstext, Datei-Inhalt, Profil-Kennung oder Pfad in Ergebnis oder Ausgabe; fern kommt Fremdtext durch.
    _, fragen, benutzer, profil = _persoenlich_welt(tmp_path, monkeypatch)
    # Eingabe geaendert: eine Zeile mit Zusatz-Argumenten ist fuer den Einrichter kein Melder (dann "fehlt"); das
    # Geheimnis steht deshalb in einem abweichenden echten Melder.
    _schreibe_json(benutzer, dict(_einstellungen("bash GEHEIM-HAKEN/scripts/hooks/disziplin_melder.sh"),
                                   env={"A": "GEHEIM-HAKEN"}))
    _schreibe_json(profil("kennung-7f3a9"), _einstellungen("bash GEHEIM-HAKEN/scripts/hooks/disziplin_melder.sh"))
    ergebnis = kar.sammle(fragen, wurzel=WURZEL)
    aus = capsys.readouterr()
    text = json.dumps(ergebnis) + aus.out + aus.err
    assert ergebnis[0]["ist"] == ("Claude-Benutzer: anders: disziplin_melder (Wortlaut); "
                                  "Orca-Profil: anders: disziplin_melder (Wortlaut)")
    for verboten in ("GEHEIM", "kennung-7f3a9", "CLAUDE_PROJECT_DIR", tmp_path.name):
        assert verboten not in text, verboten
    for schlecht in ("fehlt: disziplin_melder", "Claude-Benutzer: fehlt: GEHEIM",
                     "Orca-Profil kennung: fehlt: disziplin_melder", "Orca-Profil 0: fehlt: disziplin_melder",
                     "Claude-Benutzer 2: fehlt: disziplin_melder", "Claude-Benutzer: anders: disziplin_melder (GEHEIM)",
                     "vorhanden; GEHEIM", "Claude-Benutzer: anders: Haken abgeschaltet"):
        assert _fern_persoenlich(schlecht) is None, schlecht
    # Die neuen Formen gelten nur fuer die persoenliche Zeile.
    assert kar._fern_ist_form([{"id": "haken:codex", "ist": "Orca-Profil: fehlt: gate", "lage": "gemessen",
                                "hinweis": None}], {"haken:codex": HAKEN_NAMEN}) is None


def test_persoenliche_zeile_skript_fehlt(tmp_path, monkeypatch, capsys):
    # Faengt: der persoenliche Eintrag ist wortgleich, im Klon fehlt aber das Melder-Skript, und der Abgleich meldet
    # "vorhanden"; oder bei unbestimmbarem Klon-Ort wird geurteilt.
    import wurzeln
    welt, fragen, benutzer, profil = _persoenlich_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "path", list(sys.path))
    zeile = _melder_eintrag()["command"]
    _schreibe_json(benutzer, _einstellungen(zeile))
    _schreibe_json(profil("b"), _einstellungen(zeile))
    (welt.klon / "scripts" / "hooks" / "disziplin_melder.sh").unlink()
    (e,) = kar.sammle(fragen, wurzel=WURZEL)
    assert e["ist"] == ("Claude-Benutzer: anders: disziplin_melder (Skript fehlt); "
                        "Orca-Profil: anders: disziplin_melder (Skript fehlt)")
    assert _mitgesendet(fragen, capsys) == [e]
    assert _fern_persoenlich(e["ist"]) is not None
    monkeypatch.delenv("KS_FREMD_ABLAGE")                   # Hauptordner = Werkzeug-Klon: Ort unbestimmbar
    ort = str(welt.klon)
    monkeypatch.setattr(wurzeln, "systemorte",
                        lambda **_: types.SimpleNamespace(hauptordner=ort, fremd_ordner=str(tmp_path / "fremd")))
    (e,) = kar.sammle(fragen, wurzel=WURZEL)
    assert (e["ist"], e["lage"]) == (None, "nicht_messbar")


def test_klon_ort_mit_ablage_und_alter_wurzeln(tmp_path, monkeypatch, capsys):
    # Faengt: mit KS_FREMD_ABLAGE ruft der mitgesendete Sammler eine Funktion, die der wurzeln.py eines aelteren
    # Papier-Klons fehlt ("nicht bestimmbar"); oder er waehlt dabei einen anderen Klon als mit der neuen.
    import wurzeln
    welt = _HakenWelt(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "path", list(sys.path))
    ort = tmp_path.resolve() / "ort"
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ort / "Bau_System.fremd"))
    # Attrappe der aelteren wurzeln.py: ohne code_grundkopie() und grundkopie_ort().
    alte = types.SimpleNamespace(ENV_SYSTEM_ORT=wurzeln.ENV_SYSTEM_ORT, systemorte=wurzeln.systemorte)
    fragen, vorab = kar.fragen_aus_soll(_haken_soll(welt.zeile), "x")
    assert vorab == {}

    def klon(ordner):
        (ordner / ".git").mkdir(parents=True)
        for name in ("codex_user_einstieg.py", "absender_marke_adapter.py"):
            _schreibe_json(ordner / "scripts" / "hooks" / name, "Attrappe")
        return ordner

    def pruefe(haken_in):
        _schreibe_json(welt.system, {"hooks": kar.ks_gruppen(
            (haken_in / "scripts" / "hooks" / "codex_user_einstieg.py").as_posix())})
        for modul in (alte, wurzeln):
            monkeypatch.setitem(sys.modules, "wurzeln", modul)
            assert [e["ist"] for e in _mitgesendet(fragen, capsys)] == ["vorhanden"]

    alt = klon(ort / "Bau_System.fremd" / "ks-bau" / "_haupt")
    neu = klon(ort / "ks-bau" / "_haupt")
    pruefe(alt)                                             # beide stehen: der alte
    (alt / ".git").rmdir()
    pruefe(neu)                                             # nur der neue, abgeleitete Ablage
    eigene = tmp_path.resolve() / "eigen" / "ks-bau" / "_haupt"
    for name in ("codex_user_einstieg.py", "absender_marke_adapter.py"):
        _schreibe_json(eigene / "scripts" / "hooks" / name, "Attrappe")
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "eigen"))
    pruefe(eigene)                                          # eigene Ablage: nie der neue Ort
