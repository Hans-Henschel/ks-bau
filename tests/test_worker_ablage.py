"""W11 E1: echte SQLite-Dateien, einschließlich atomarer Prozess-Konkurrenz."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest
import worker_ablage as wa

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 7 prüft zwei unabhängige SQLite-Schreiber",
    zustaendig="#2124 W11")


@pytest.fixture(autouse=True)
def ablage(tmp_path):
    # conftest setzt KS_ABLAGE_ORDNER und bewacht genau diesen Wegwerf-Ordner.
    return Path(os.environ["KS_ABLAGE_ORDNER"]) / "worker.sqlite"


def schreibe(faelle=(), art="bericht", **kw):
    return wa.lauf_schreiben("test", art, "Text <!-- Merkmal -->", faelle, bool(faelle), **kw)


def test_lesen_erzeugt_nichts(ablage):
    assert wa.berichte("test") == []
    assert wa.lage_lesen() == {"laeufe": [], "faelle": []}
    assert not ablage.exists()


def test_chef_tabellen_additiv_und_lesen_schreibt_nicht(ablage):
    assert wa.chef_gemeldet_lesen() == {}
    assert wa.chef_nachzug_lesen() is None
    assert wa.chef_weckbefund_lesen() == []
    assert not ablage.exists()
    schreibe()
    with sqlite3.connect(ablage) as db:
        namen = {z[0] for z in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"chef_gemeldet", "chef_nachzug", "chef_weckbefund"} <= namen
        assert db.execute("PRAGMA user_version").fetchone()[0] == wa.SCHEMA
    vorher = wa.gedaechtnis_export()
    wa.chef_vermerken("probe", "Ausfall", "fehler", "gemeldet", "tafel")
    assert wa.gedaechtnis_export() == vorher


def test_fall_fortschreiben_schliessen_und_fehler(ablage):
    a, b = {"nr": 1, "grund": "offen"}, {"kennung": "b"}
    eins = schreibe([a, b])
    zwei = schreibe([a, b])
    lage = wa.lage_lesen()
    assert len(lage["faelle"]) == 2
    assert all(f["erstmals_lauf_id"] == eins and f["zuletzt_lauf_id"] == zwei for f in lage["faelle"])
    schreibe([], art="fehler", exit_code=1)
    assert wa.lage_lesen()["faelle"] == lage["faelle"]
    assert len(wa.berichte("test")) == 2
    drei = schreibe([a])
    assert len(wa.lage_lesen()["faelle"]) == 2   # Lauf ohne b schliesst b nicht
    wa.fall_erledigt("test", b)
    assert len(wa.lage_lesen()["faelle"]) == 1
    with sqlite3.connect(ablage) as db:
        assert db.execute("SELECT offen FROM faelle WHERE zuletzt_lauf_id=?", (zwei,)).fetchall() == [(0,)]
        assert db.execute("SELECT zuletzt_lauf_id FROM faelle WHERE offen=1").fetchone()[0] == drei
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    assert wa.berichte("test")[0]["body"] == "Text <!-- Merkmal -->"


def test_ungueltiger_lauf_rollt_zurueck(ablage):
    schreibe([{"kennung": "bleibt"}])
    vorher = wa.lage_lesen()
    with pytest.raises(wa.WorkerFehler) as fehler:
        schreibe(art="unbekannt")
    assert isinstance(fehler.value.__cause__, sqlite3.Error)
    assert wa.lage_lesen() == vorher


def test_kaputt_und_zu_neues_schema_bleiben_unberuehrt(ablage):
    ablage.parent.mkdir(parents=True)
    ablage.write_bytes(b"keine Datenbank")
    with pytest.raises(wa.WorkerFehler, match="Ablage"):
        schreibe()
    assert ablage.read_bytes() == b"keine Datenbank"


def test_schema_neuer_als_programm(ablage):
    ablage.parent.mkdir(parents=True)
    with sqlite3.connect(ablage) as db:
        db.execute("PRAGMA user_version=4")
    with pytest.raises(wa.WorkerFehler, match="neuer"):
        schreibe()
    with sqlite3.connect(ablage) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4


def test_sperre_laut(ablage, monkeypatch):
    schreibe()
    # V3: die öffentliche Schloss-Zeitnaht verkürzt den Test, nicht den Produktwert.
    monkeypatch.setattr(wa, "SCHLOSS_TIMEOUT_S", 0.02)
    with sqlite3.connect(ablage) as db:
        db.execute("BEGIN EXCLUSIVE")
        with pytest.raises(wa.WorkerFehler, match="locked"):
            schreibe()
    assert len(wa.berichte("test")) == 1


def test_zwei_prozesse_eine_transaktion(ablage):
    schreibe()
    repo = Path(__file__).resolve().parents[1]
    code = ("import sys; sys.path.insert(0, 'scripts'); import worker_ablage as w; "
            "w.lauf_schreiben('kind','bericht','kind',[{'kennung':'kind'}],True)")
    # 60 s: großzügiger Testdeckel nach H6, kein Produkt-Timeout; kein Terminal.
    kind = subprocess.Popen([sys.executable, "-c", code], cwd=repo, env=dict(os.environ),
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        schreibe([{"kennung": "eltern"}])
        out, err = kind.communicate(timeout=60)
        assert kind.returncode == 0, (out, err)
    finally:
        if kind.poll() is None:
            kind.kill()
            kind.communicate(timeout=60)
    lage = wa.lage_lesen()
    assert {l["routine"] for l in lage["laeufe"]} == {"kind", "test"}
    assert {f["routine"] for f in lage["faelle"]} == {"kind", "test"}


ESK = [{"quelle": "Quelle", "grund": "Ausfall", "auswirkung": "Treffer fehlen"}]


def _offen():
    return len(wa.lage_lesen()["faelle"])


def test_eingeschraenkter_bericht_ohne_treffer_laesst_fall_offen(ablage):
    schreibe([{"nr": 1, "grund": "offen"}])
    schreibe([], eingeschraenkt=ESK)
    assert _offen() == 1


def test_eingeschraenkter_bericht_schreibt_gemeldete_fort_ohne_zu_schliessen(ablage):
    a, b = {"nr": 1, "grund": "offen"}, {"kennung": "b"}
    schreibe([a, b])
    zwei = schreibe([a], eingeschraenkt=ESK)
    lage = wa.lage_lesen()["faelle"]
    assert len(lage) == 2
    assert [f["zuletzt_lauf_id"] for f in lage if f["schluessel"].startswith('["1"')] == [zwei]


def test_lauf_ohne_den_fall_laesst_ihn_offen(ablage):
    schreibe([{"nr": 1, "grund": "offen"}])
    schreibe([])
    assert _offen() == 1


def test_melden_none_ist_keine_fall_aussage(ablage):
    schreibe([{"nr": 1, "grund": "offen"}])
    vorher = wa.lage_lesen()["faelle"]
    wa.lauf_schreiben("test", "bericht", "Text", None, False)
    assert wa.lage_lesen()["faelle"] == vorher


def test_nur_fall_erledigt_schliesst_und_erneute_meldung_oeffnet(ablage):
    a, b = {"nr": 1, "grund": "offen"}, {"kennung": "b"}
    schreibe([a, b])
    schreibe([b])
    assert _offen() == 2
    wa.fall_erledigt("test", a)
    assert [f["schluessel"] for f in wa.lage_lesen()["faelle"]] == ['["b", "", ""]']
    schreibe([a, b])  # a wird wieder gemeldet: offen
    assert _offen() == 2


def test_fall_erledigt_unbekannt_oder_schon_zu_ist_laut(ablage):
    schreibe([{"nr": 1, "grund": "offen"}])
    with pytest.raises(wa.WorkerFehler, match="Kein offener Fall"):
        wa.fall_erledigt("test", {"nr": 2, "grund": "offen"})
    with pytest.raises(wa.WorkerFehler, match="Kein offener Fall"):
        wa.fall_erledigt("andere", {"nr": 1, "grund": "offen"})
    wa.fall_erledigt("test", {"nr": 1, "grund": "offen"})
    with pytest.raises(wa.WorkerFehler, match="Kein offener Fall"):
        wa.fall_erledigt("test", {"nr": 1, "grund": "offen"})


def test_fall_erledigt_auf_leerer_ablage_legt_keine_datei_an(ablage):
    with pytest.raises(wa.WorkerFehler, match="Kein offener Fall"):
        wa.fall_erledigt("test", {"nr": 1, "grund": "offen"})
    assert not ablage.exists()


def test_lesen_ohne_vorschlagstabelle_ist_leer_und_entscheiden_laut(ablage):
    ablage.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(ablage) as db:
        db.executescript("""
            CREATE TABLE laeufe(id INTEGER PRIMARY KEY, routine TEXT, lauf_datum TEXT,
              gestartet TEXT, beendet TEXT, art TEXT CHECK(art IN ('bericht','fehler')),
              exit_code INTEGER, modell TEXT, handlung INTEGER, body TEXT,
              eingeschraenkt TEXT NOT NULL DEFAULT '[]');
            CREATE TABLE faelle(routine TEXT, schluessel TEXT, text TEXT,
              erstmals_lauf_id INTEGER, zuletzt_lauf_id INTEGER, offen INTEGER,
              PRIMARY KEY(routine,schluessel));
            PRAGMA user_version=2;
        """)
    assert wa.vorschlaege_lesen("offen") == []
    with pytest.raises(wa.WorkerFehler, match="unbekannt"):
        wa.vorschlag_entscheiden(1, "abgelehnt")


def test_aelterer_leser_sieht_die_zusatztabelle_nicht(ablage):
    wa.lauf_schreiben("test", "bericht", "Text", [], False,
                      vorschlaege=[{"schluessel": "pakete:p==1", "routine": "pakete",
                                    "titel": "Titel", "text": "Kerninhalt",
                                    "lauf_datum": "2026-11-16"}])
    with sqlite3.connect(ablage) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == wa.SCHEMA == 2
        assert {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")} >= {
            "laeufe", "faelle", "starts", "ideen_vorschlaege"}
    assert wa.berichte("test")[0]["body"] == "Text"
    assert wa.lage_lesen()["laeufe"][0]["routine"] == "test"


def test_t5_start_marke_additiv_und_anlage_beim_ersten_schreiben(ablage):
    # Version-2-Datei ohne Tabelle `starts` (Stand vor T5): lesen geht, Schreiben legt sie an.
    schreibe([])
    with sqlite3.connect(ablage) as db:
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("DROP TABLE starts")
    lage = wa.lage_lesen()
    assert lage["starts"] == [] and lage["starts_tabelle"] is False
    kennung = wa.start_schreiben("test", gestartet="2026-11-16T03:00:00Z")
    lage = wa.lage_lesen()
    assert lage["starts_tabelle"] is True
    assert lage["starts"] == [{"routine": "test", "gestartet": "2026-11-16T03:00:00+00:00", "kennung": kennung}]
    with sqlite3.connect(ablage) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2     # keine Schema-Anhebung
    with pytest.raises(wa.WorkerFehler):
        wa.start_schreiben("test", gestartet="2026-11-16T03:00:00")      # Zeit ohne Zeitzone bleibt laut


# --- #3028 W2 E1: Schliessen und Marke atomar mit dem Bericht ---------------------------------------------
def _e1_offen(ablage, routine="schlange"):
    with sqlite3.connect(ablage) as db:
        return dict(db.execute("SELECT schluessel, offen FROM faelle WHERE routine=?", (routine,)).fetchall())


def _e1_zahl(ablage, tabelle):
    with sqlite3.connect(ablage) as db:
        return db.execute("SELECT COUNT(*) FROM %s" % tabelle).fetchone()[0]


def test_e1_lauf_schreiben_schliessen_marke(ablage):
    a, b = {"kennung": "a", "nr": 0}, {"kennung": "b", "nr": 0}
    wa.lauf_schreiben("schlange", "bericht", "b0", [a, b], True)
    assert wa.marke_lesen() is None
    schluessel_a = '["a", "", ""]'
    assert _e1_offen(ablage) == {schluessel_a: 1, '["b", "", ""]': 1}
    laeufe = _e1_zahl(ablage, "laeufe")

    # Fehlerlauf: schliesst nichts, setzt keine Marke, ist vor jedem Schreiben laut abgewiesen.
    for kw in ({"schliessen": ["a"]}, {"marke_bis": "2026-12-10T10:00:00Z"}):
        with pytest.raises(wa.WorkerFehler):
            wa.lauf_schreiben("schlange", "fehler", "f", [], True, exit_code=1, **kw)
    assert _e1_zahl(ablage, "laeufe") == laeufe and _e1_offen(ablage)[schluessel_a] == 1
    assert wa.marke_lesen() is None
    wa.lauf_schreiben("schlange", "fehler", "f", [], True, exit_code=1, schliessen=[], marke_bis=None)
    assert _e1_offen(ablage)[schluessel_a] == 1 and wa.marke_lesen() is None

    # Ungueltige Felder sind laut, ohne Schreibvorgang.
    for kw in ({"schliessen": "a"}, {"schliessen": [""]}, {"schliessen": [3]}, {"marke_bis": "2026-12-10T10:00:00"}):
        with pytest.raises(wa.WorkerFehler):
            wa.lauf_schreiben("schlange", "bericht", "x", [], False, **kw)
    assert _e1_zahl(ablage, "laeufe") == laeufe + 1

    # Erfolgreicher Lauf: Fall a zu, Fall b offen (neu gemeldet), Marke gesetzt, alles unter einer lauf_id.
    lauf = wa.lauf_schreiben("schlange", "bericht", "b1", [b], True,
                             schliessen=["a"], marke_bis="2026-12-10T10:00:00Z")
    assert _e1_offen(ablage) == {schluessel_a: 0, '["b", "", ""]': 1}
    assert wa.marke_lesen() == "2026-12-10T10:00:00+00:00"
    with sqlite3.connect(ablage) as db:
        assert db.execute("SELECT lauf_id FROM schlange_marke").fetchall() == [(lauf,)]
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2     # additiv, keine Schema-Anhebung
    assert wa.berichte("schlange")[-1]["body"] == "b1"

    # Schon geschlossen: No-op ohne Hinweis. Unbekannt: Hinweiszeile im Bericht, Lauf erfolgreich.
    wa.lauf_schreiben("schlange", "bericht", "b2", [b], True, schliessen=["a"])
    assert wa.berichte("schlange")[-1]["body"] == "b2" and _e1_offen(ablage)[schluessel_a] == 0
    wa.lauf_schreiben("schlange", "bericht", "b3", [b], True, schliessen=["gibt-es-nicht"])
    assert wa.berichte("schlange")[-1]["body"] == (
        "b3\nHinweis: schliessen-Schlüssel gibt-es-nicht unbekannt, nichts geschlossen")
    assert _e1_offen(ablage) == {schluessel_a: 0, '["b", "", ""]': 1}
    assert wa.marke_lesen() == "2026-12-10T10:00:00+00:00"     # ohne marke_bis rueckt die Marke nicht

    # Lauf ohne neue Faelle setzt die Marke ebenfalls; die Zeile mit hoechster lauf_id gilt.
    wa.lauf_schreiben("schlange", "bericht", "b4", [], False, marke_bis="2026-12-10T10:30:00+00:00")
    assert wa.marke_lesen() == "2026-12-10T10:30:00+00:00"

    # Fremde Routine: gleiche kennung wird nicht geschlossen.
    wa.lauf_schreiben("andere", "bericht", "x", [{"kennung": "b", "nr": 0}], True)
    wa.lauf_schreiben("schlange", "bericht", "b5", [], False, schliessen=["b"])
    assert _e1_offen(ablage, "andere") == {'["b", "", ""]': 1}
    assert _e1_offen(ablage)['["b", "", ""]'] == 0

    # Scheiternde Ablage (Fall ohne Schluessel): alles zurueckgerollt, Marke und Schliessung bleiben stehen.
    c = {"kennung": "c", "nr": 0}
    wa.lauf_schreiben("schlange", "bericht", "b6", [c], True)
    vorher = (_e1_zahl(ablage, "laeufe"), _e1_zahl(ablage, "schlange_marke"), wa.marke_lesen())
    with pytest.raises(KeyError):
        wa.lauf_schreiben("schlange", "bericht", "b7", [{"unfug": 1}], True,
                          schliessen=["c"], marke_bis="2026-12-11T00:00:00Z")
    assert (_e1_zahl(ablage, "laeufe"), _e1_zahl(ablage, "schlange_marke"), wa.marke_lesen()) == vorher
    assert _e1_offen(ablage)['["c", "", ""]'] == 1


def test_e1_marke_lesen_ohne_tabelle_und_datei(ablage):
    assert wa.marke_lesen() is None and not ablage.exists()      # Lesen erzeugt nichts
    wa.lauf_schreiben("schlange", "bericht", "b", [], False, marke_bis="2026-12-10T10:00:00Z")
    with sqlite3.connect(ablage) as db:
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("DROP TABLE schlange_marke")
    assert wa.marke_lesen() is None                               # aeltere Datei ohne die Tabelle


def test_e1_aeltester_start_vor(ablage):
    assert wa.aeltester_start("r") is None and not ablage.exists()
    wa.start_schreiben("r", gestartet="2026-12-10T09:00:00Z")
    wa.start_schreiben("r", gestartet="2026-12-10T08:00:00Z")
    wa.start_schreiben("fremd", gestartet="2026-12-10T07:00:00Z")
    assert wa.aeltester_start("r") == "2026-12-10T08:00:00+00:00"
    assert wa.aeltester_start("ohne-eintrag") is None
    # `vor`: nur Starts strikt davor; der eigene laufende Lauf zaehlt nicht mit.
    assert wa.aeltester_start("r", vor="2026-12-10T08:00:00Z") is None
    assert wa.aeltester_start("r", vor="2026-12-10T09:00:00+00:00") == "2026-12-10T08:00:00+00:00"
    assert wa.aeltester_start("r", vor="2026-12-10T10:00:00+02:00") is None    # 08:00 UTC, nicht strikt davor
    # Fehlerlauf in `laeufe` zaehlt mit (Start-Marke kann dort fehlen).
    wa.lauf_schreiben("r", "fehler", "f", [], True, exit_code=1, gestartet="2026-12-09T20:00:00Z")
    assert wa.aeltester_start("r") == "2026-12-09T20:00:00+00:00"
    assert wa.aeltester_start("r", vor="2026-12-09T20:00:00Z") is None
    assert wa.aeltester_start("r", vor="2026-12-09T21:00:00Z") == "2026-12-09T20:00:00+00:00"
    with pytest.raises(wa.WorkerFehler):
        wa.aeltester_start("r", vor="2026-12-09T21:00:00")                      # Zeit ohne Zeitzone bleibt laut


# --- W13 (#2807): Wackler-Gedaechtnis, additiv, Schema bleibt 2 ------------------------------------------
def _w13_lauf(nr, ergebnis="failure", versuch=1):
    return {"lauf_id": nr, "versuch": versuch, "head_sha": "s%d" % nr, "baum": "b%d" % nr,
            "zeit": "2026-11-19T08:00:00Z", "ergebnis": ergebnis, "art": "test", "eintraege": [], "tests": ["t::a"]}


def test_w13_beobachtungen_additiv_doppelschutz_und_fehlerlauf():
    assert wa.SCHEMA == 2 and wa.gedaechtnis_export() == {"laeufe": [], "tests": [], "fixes": [], "abschluesse": []}
    beob = {"laeufe": [_w13_lauf(1), _w13_lauf(1, "success", 2)],
            "tests": [{"test": "t::a", "lauf_id": 1, "versuch": 1, "ergebnis": "rot", "quelle": "log", "einziger": True}]}
    for _ in range(2):
        wa.lauf_schreiben("wackler", "bericht", "b", [], False, beobachtungen=beob)
    vorher = len(wa.gedaechtnis_export()["laeufe"])
    with pytest.raises(wa.WorkerFehler):
        wa.lauf_schreiben("wackler", "fehler", "f", [], True, beobachtungen={"laeufe": [_w13_lauf(9)], "tests": []})
    wa.lauf_schreiben("wackler", "fehler", "f", [], True, beobachtungen={"laeufe": [], "tests": []})
    assert len(wa.gedaechtnis_export()["laeufe"]) == vorher
    export = wa.gedaechtnis_export()
    assert [(z["lauf_id"], z["versuch"]) for z in export["laeufe"]] == [(1, 1), (1, 2)]
    assert export["tests"][0]["einziger"] is True and len(export["tests"]) == 1
    with sqlite3.connect(Path(os.environ["KS_ABLAGE_ORDNER"]) / "worker.sqlite") as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    with pytest.raises(wa.WorkerFehler):
        wa.lauf_schreiben("wackler", "bericht", "b", [], False, beobachtungen={"laeufe": [{"lauf_id": 1}], "tests": []})


def test_w13_abschluss_nur_fuer_geschlossenen_verdacht():
    fall = {"nr": 0, "grund": "wackler-verdacht", "detail": "t::a"}
    wa.lauf_schreiben("wackler", "bericht", "b", [fall], True)
    assert wa.gedaechtnis_export()["abschluesse"] == []          # offen: nicht enthalten
    wa.fall_erledigt("wackler", fall)
    assert [a["test"] for a in wa.gedaechtnis_export()["abschluesse"]] == ["t::a"]


def test_w13_fall_fix_unbekannter_commit_ist_laut(monkeypatch):
    import ticket_sitzung as ts

    def gh(*args):
        raise SystemExit("HTTP 404 nicht gefunden")
    monkeypatch.setattr(ts, "_gh", gh)
    with pytest.raises(wa.WorkerFehler, match="unbekannt"):
        wa.fall_fix("t::a", "abc")
    assert wa.gedaechtnis_export()["fixes"] == []


def test_e1_aeltester_start_eigenen_ausnehmen(ablage):
    # Die neueste Start-Marke ohne danach beendeten Lauf ist die des laufenden Takts und zählt nicht (R56, Prüfung R1).
    wa.start_schreiben("r", gestartet="2026-12-10T08:00:00Z")
    assert wa.aeltester_start("r", eigenen_ausnehmen=True) is None
    wa.start_schreiben("r", gestartet="2026-12-10T09:00:00Z")
    assert wa.aeltester_start("r", eigenen_ausnehmen=True) == "2026-12-10T08:00:00+00:00"
    wa.lauf_schreiben("r", "bericht", "b", [], False, gestartet="2026-12-10T09:00:00Z", beendet="2026-12-10T09:05:00Z")
    assert wa.aeltester_start("r", eigenen_ausnehmen=True) == "2026-12-10T08:00:00+00:00"
