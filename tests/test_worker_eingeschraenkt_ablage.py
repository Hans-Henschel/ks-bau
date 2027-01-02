"""W11-Fix S2/S4: echter v1-Bestand und deterministisch erzeugter Wettlauf."""
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from threading import Barrier, Event, Lock

import pytest
import worker_ablage as wa


E = {"quelle": "Test", "grund": "fehlt", "auswirkung": "nicht gelesen"}


def alt(pfad):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(pfad) as db:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE laeufe(id INTEGER PRIMARY KEY, routine TEXT, lauf_datum TEXT,
                gestartet TEXT, beendet TEXT, art TEXT CHECK(art IN ('bericht','fehler')),
                exit_code INTEGER, modell TEXT, handlung INTEGER, body TEXT);
            CREATE TABLE faelle(routine TEXT, schluessel TEXT, text TEXT,
                erstmals_lauf_id INTEGER, zuletzt_lauf_id INTEGER, offen INTEGER,
                PRIMARY KEY(routine, schluessel));
            INSERT INTO laeufe VALUES(1,'alt','2026-11-19','2026-11-19T00:00:00Z',
                '2026-11-19T00:00:00Z','bericht',0,'ohne',0,'alter Bericht');
            PRAGMA user_version=1;
        """)


@pytest.fixture
def pfad():
    from pathlib import Path
    import ablage_zustand
    return Path(ablage_zustand.pfad("worker.sqlite"))


@pytest.mark.parametrize("wert", [(), {}, "[]", 1, [None], [dict(E, extra="x")],
                                  [{"quelle": "x", "grund": " "}], [dict(E, grund=1)]])
def test_s2_ungueltig_schreibt_nichts(pfad, wert):
    with pytest.raises(wa.WorkerFehler, match="eingeschraenkt"):
        wa.lauf_schreiben("test", "bericht", "Text", [], False, eingeschraenkt=wert)
    assert not pfad.exists()


def test_v1_lesen_migration_rundlauf_und_fehler(pfad):
    alt(pfad)
    assert wa.lage_lesen()["laeufe"][0]["eingeschraenkt"] == "[]"
    with sqlite3.connect(pfad) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        vorher = db.execute("SELECT * FROM laeufe").fetchone()
    wa.lauf_schreiben("test", "bericht", "Text", [], False, eingeschraenkt=[E])
    assert json.loads(wa.lage_lesen()["laeufe"][1]["eingeschraenkt"]) == [E]
    with sqlite3.connect(pfad) as db:
        assert db.execute("SELECT * FROM laeufe WHERE id=1").fetchone() == (*vorher, "[]")
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    wa.lauf_schreiben("test", "fehler", "Fehler", [], True, exit_code=1, eingeschraenkt=[E])
    assert wa.lage_lesen()["laeufe"][1]["eingeschraenkt"] == "[]"
    assert len(wa.berichte("alt")) == len(wa.berichte("test")) == 1


@pytest.mark.parametrize("defekt", [False, True], ids=["erneut-lesen", "gegenprobe-vorab-version"])
def test_migration_wettlauf_mit_gegenprobe(pfad, monkeypatch, defekt):
    alt(pfad)
    verbinden = sqlite3.connect
    beide = Barrier(2)
    a_fertig = Event()
    lock = Lock()
    vorab, unter_sperre, fehler = [], [], []
    # 10 s je Ereignis: Plan Test-Abschnitt; 30 s je Future: BAUCH fuer
    # Ereignisfolge plus Schreiben. Beides Testdeckel, kein Betriebs-Limit.
    # Alle Synchronisationen liegen vor BEGIN: SQLite wartet hier nicht auf B.
    class Proxy:
        def __init__(self, db, name):
            object.__setattr__(self, "db", db)
            object.__setattr__(self, "name", name)
            object.__setattr__(self, "gesperrt", False)
            object.__setattr__(self, "version", None)

        def __setattr__(self, key, wert):
            if key == "row_factory":
                self.db.row_factory = wert
            else:
                object.__setattr__(self, key, wert)

        def execute(self, sql, *args):
            if sql == "BEGIN IMMEDIATE":
                beide.wait(timeout=10)
                if self.name == "B":
                    assert a_fertig.wait(10), "A hat nicht geschlossen"
                cursor = self.db.execute(sql, *args)
                self.gesperrt = True
                return cursor
            if sql == "PRAGMA user_version":
                if self.gesperrt and defekt:
                    # Gegenprobe derselben Naht: Migrationsentscheidung nutzt
                    # die Vorab-Version statt der erneuten Abfrage unter Sperre.
                    return self.db.execute("SELECT ?", (self.version,))
                version = self.db.execute(sql).fetchone()[0]
                with lock:
                    (unter_sperre if self.gesperrt else vorab).append(version)
                if not self.gesperrt:
                    self.version = version
                return self.db.execute("SELECT ?", (version,))
            return self.db.execute(sql, *args)

        def commit(self):
            self.db.commit()

        def close(self):
            self.db.close()
            if self.name == "A":
                a_fertig.set()

    def schreiben(name):
        from threading import current_thread
        current_thread().worker_name = name
        try:
            wa.lauf_schreiben(name, "bericht", name, [], False, eingeschraenkt=[E])
        except wa.WorkerFehler as exc:
            fehler.append(str(exc))

    def connect(*args, **kw):
        from threading import current_thread
        return Proxy(verbinden(*args, **kw), current_thread().worker_name)

    with monkeypatch.context() as m:
        m.setattr(wa.sqlite3, "connect", connect)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(schreiben, "A")
            b = pool.submit(schreiben, "B")
            a.result(timeout=30)
            b.result(timeout=30)
    assert vorab == [1, 1], "Wettlauf nicht erzeugt: beide muessen v1 vorab sehen"
    if defekt:
        assert len(fehler) == 1 and "duplicate column name" in fehler[0]
    else:
        assert unter_sperre == [1, 2]
        assert fehler == []
        assert {l["routine"] for l in wa.lage_lesen()["laeufe"]} == {"alt", "A", "B"}
    with verbinden(pfad) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert [r[1] for r in db.execute("PRAGMA table_info(laeufe)")].count("eingeschraenkt") == 1
