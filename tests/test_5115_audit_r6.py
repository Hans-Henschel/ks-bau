"""#5115 — Tests zu den Funden der Code-Pruefung R6 (cr-4b2f7a8151d2-6a9183e-1 bis -5).

Je Test steht oben, was er faengt und was nicht. Alles in einer Wegwerf-Ablage (KS_ABLAGE_ORDNER = tmp_path).
"""
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import worker_ablage  # noqa: E402
import worker_ablage_reparatur as rep  # noqa: E402
import worker_start  # noqa: E402
import worker_tafel  # noqa: E402

Z = timezone.utc
LECK = "2026-12-01T09:00:00+00:00"


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    ordner = tmp_path / "ablage_zustand"
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(ordner))
    return ordner


def _zeilen(ablage, sql, *args):
    db = sqlite3.connect((ablage / "worker.sqlite").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        return [dict(z) for z in db.execute(sql, args)]
    finally:
        db.close()


def _lauf_zeile(id, routine, gestartet, beendet, body, datum="2026-12-10"):
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("INSERT INTO laeufe(id,routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body) "
                   "VALUES(?,?,?,?,?,'bericht',0,'ohne',0,?)", (id, routine, datum, gestartet, beendet, body))


def _rep(argv):
    zeilen = []
    rc = rep.main(argv, ausgabe=zeilen.append)
    return rc, "\n".join(zeilen)


# ---------------------------------------------------------------------------- Punkt 1 (cr-1)

def test_r6_1_marke_nicht_geschrieben_gibt_ergebnis_block_aus(ablage, monkeypatch):
    """Faengt: scheitert `start_marke_schreiben`, endet der abgekoppelte Start nur mit FEHLER-Zeile, ohne
    `ERGEBNIS ·`-Block; `warten` liest dann das Ergebnis des vorigen Laufs. Faengt nicht: den Kindstart-Fehler
    (Popen, Beispiel 17) und das Verhalten des Wecker-Chats selbst."""
    def kaputt(*a, **k):
        raise worker_start.WorkerFehler("Ablage gesperrt")
    monkeypatch.setattr(worker_start, "start_marke_schreiben", kaputt)
    zeilen = []
    rc = worker_start._abgekoppelt_starten("newsfeed", ausgabe=lambda *a, **k: zeilen.append(" ".join(map(str, a))))
    assert rc == worker_start.EXIT_FEHLSCHLAG
    assert "ERGEBNIS · newsfeed · Exit %d · Start-Marke nicht geschrieben · Lauf nicht gespeichert" \
        % worker_start.EXIT_FEHLSCHLAG in zeilen, zeilen


# ---------------------------------------------------------------------------- Punkt 2 (cr-2)

def test_r6_2_saubere_ablage_bleibt_zeile_fuer_zeile_gleich_und_steht_auf_repariert(ablage):
    """Faengt: `plan_berechnen` haelt jede Zeile mit id <= 1150 fuer beschaedigt und schreibt echte Zeilen einer
    Ablage ohne Leck um (Handeintrag -> unbekannt, `beendet` -> `gestartet`). Faengt nicht: die echte Ablage
    (nur gemessen, nie geoeffnet) und gemischte Ablagen (naechster Test)."""
    _lauf_zeile(1, "pakete", "2026-12-10T05:00:00+00:00", "2026-12-10T05:03:00+00:00", "Handeintrag ohne Praefix")
    _lauf_zeile(2, "andere", "2026-12-10T06:00:00+00:00", "2026-12-10T06:05:00+00:00", "Notiz")
    vorher = _zeilen(ablage, "SELECT * FROM laeufe ORDER BY id")
    rc, text = _rep(["--ausfuehren"])
    assert rc == 0, text
    assert _zeilen(ablage, "SELECT * FROM laeufe ORDER BY id") == vorher
    assert _zeilen(ablage, "SELECT status FROM reparatur_stand WHERE schluessel='e2'") == [{"status": "repariert"}]
    assert _zeilen(ablage, "SELECT COUNT(*) AS n FROM reparatur_5115")[0]["n"] == 0


def test_r6_2_gemischte_ablage_aendert_nur_die_leck_zeilen(ablage):
    """Faengt: eine saubere Zeile mit id <= 1150 wird mitrepariert, oder eine Leck-Zeile bleibt unrepariert.
    Faengt nicht: die Gruppen-/Marken-Schaetzung (tests/test_worker_ablage_reparatur.py)."""
    _lauf_zeile(1, "pakete", "2026-12-10T05:00:00+00:00", "2026-12-10T05:03:00+00:00", "pakete · Lauf 2026-12-10 · ok")
    _lauf_zeile(2, "andere", LECK, LECK, "newsfeed · Lauf 2026-12-10 · ok")
    _lauf_zeile(3, "prueftermin", "2026-12-15T09:00:00+00:00", "2026-12-15T09:00:00+00:00", "Handeintrag")
    sauber_vorher = _zeilen(ablage, "SELECT * FROM laeufe WHERE id=1")
    rc, text = _rep(["--ausfuehren"])
    assert rc == 0, text
    assert _zeilen(ablage, "SELECT * FROM laeufe WHERE id=1") == sauber_vorher
    assert [z["id"] for z in _zeilen(ablage, "SELECT id FROM reparatur_5115 ORDER BY id")] == [2, 3]
    assert _zeilen(ablage, "SELECT routine FROM laeufe WHERE id=2")[0]["routine"] == "newsfeed"
    assert _zeilen(ablage, "SELECT routine FROM laeufe WHERE id=3")[0]["routine"] == "unbekannt"


# ---------------------------------------------------------------------------- Punkt 3 (cr-3)

def test_r6_3_spaet_nachgetragener_ausfall_steht_im_meldefenster(ablage):
    """Faengt: `fruehere_fehler` wertet fuer Ausfall-Zeilen `gestartet` (= Markenzeit) und laesst einen Ausfall, dessen
    Marke bei Eintrag schon > 24 h alt ist, sofort aus dem Fenster fallen. Faengt nicht: das Fenster fuer
    gewoehnliche Fehlerzeilen (bleibt `gestartet`, Beispiel 20)."""
    jetzt = datetime.now(Z)
    worker_ablage.start_schreiben("pakete", kennung="Kalt", gestartet=jetzt - timedelta(days=3))
    ausfall = worker_ablage.ausfall_schreiben("Kalt", "pakete", "kind tot", "ausfall")
    assert ausfall is not None
    worker_ablage.lauf_schreiben("pakete", "bericht", "ok", [], False)          # neuerer Erfolg: der Ausfall ist nicht der juengste
    assert _zeilen(ablage, "SELECT eingetragen FROM lauf_marke WHERE kennung='Kalt'")[0]["eingetragen"]
    frueher = worker_ablage.fruehere_fehler(jetzt - timedelta(hours=24))
    assert [f["body"].split(" · ")[:3] for f in frueher] == [["AUSFALL", "pakete", "kind tot"]], frueher
    # Gegenprobe: eine gewoehnliche alte Fehlerzeile bleibt ausserhalb (Fenster nach `gestartet`).
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("INSERT INTO laeufe(routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body,eingeschraenkt) "
                   "VALUES('andere','2026-01-01','2026-01-01T00:00:00+00:00','2026-01-01T00:00:00+00:00','fehler',1,'x',1,'alt','[]')")
        db.execute("INSERT INTO laeufe(routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body,eingeschraenkt) "
                   "VALUES('andere','2026-12-01','2026-12-01T00:00:00+00:00','2026-12-01T00:00:00+00:00','bericht',0,'x',0,'neu','[]')")
    assert [f["routine"] for f in worker_ablage.fruehere_fehler(jetzt - timedelta(hours=24))] == ["pakete"]


# ---------------------------------------------------------------------------- Punkt 4 (cr-4)

def test_r6_4_alte_offene_hand_marke_nimmt_kein_neues_ergebnis_an(ablage):
    """Faengt: `offene_hand_kennung` gibt eine noch offene Hand-Marke jeden Alters zurueck; ein Ergebnis ohne
    `--kennung` wuerde die zehn Tage alte Marke erledigen. Faengt nicht: das 24-h-Fenster der schon
    ausgewiesenen Hand-Marke (Beispiel 15)."""
    jetzt = datetime(2026, 12, 20, 12, tzinfo=Z)
    worker_ablage.start_schreiben("pakete", kennung="Kalt", gestartet=jetzt - timedelta(days=10), quelle="hand")
    worker_ablage.start_schreiben("pakete", kennung="Kjung", gestartet=jetzt - timedelta(hours=23), quelle="hand")
    assert worker_ablage.offene_hand_kennung("pakete", jetzt) == "Kjung"
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("DELETE FROM lauf_marke WHERE kennung='Kjung'")        # nur die alte offene Marke bleibt
    assert worker_ablage.offene_hand_kennung("pakete", jetzt) is None


# ---------------------------------------------------------------------------- Punkt 5 (cr-5)

def test_r6_5_tafel_nimmt_zugeordnete_marke_als_fertig_auch_bei_frueherem_beendet(ablage):
    """Faengt: `lage_daten` vergleicht nur `beendet` mit der juengsten Marke; eine E2-geschaetzte Zeile mit
    `beendet` vor der Marke laesst die Tafel „gestartet, kein Ergebnis“ zeigen. Faengt nicht: eine Marke ohne
    `lauf_id` (bleibt rot, Beispiel 6) und die Rechnung der Reparatur selbst."""
    marke = datetime(2026, 11, 16, 4, 10, tzinfo=Z)
    worker_ablage.start_schreiben("pakete", kennung="K1", gestartet=marke)
    _lauf_zeile(1, "pakete", "2026-11-16T03:00:00+00:00", "2026-11-16T03:00:00+00:00", "pakete · Lauf 2026-11-16 · ok",
                datum="2026-11-16")
    plan = {"chats": {"system": {"ticket": None}}, "toleranz_min": 120, "lauf_frist_min": 240,
            "erneuern": "0 8 * * 1,3,5",
            "routinen": [{"routine": "pakete", "gruppe": "system", "cron": "0 5 * * *", "befehl": "x",
                          "lang": False, "seit": "2026-11-16", "aktiv": True}]}
    jetzt = datetime(2026, 11, 16, 12, tzinfo=ZoneInfo("Europe/Berlin"))
    assert "pakete · gestartet, kein Ergebnis" in worker_tafel.lage(plan, gruppe="system", jetzt=jetzt)
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("INSERT INTO lauf_marke(kennung, lauf_id, quelle) VALUES ('K1', 1, 'zuordnung:e2:geschaetzt')")
    assert "gestartet, kein Ergebnis" not in worker_tafel.lage(plan, gruppe="system", jetzt=jetzt)


# ---------------------------------------------------------------------------- R7 Fund 1 (cr-1)

def test_r7_1_echtes_fehler_ergebnis_ersetzt_alten_ausfall_und_steht_im_meldefenster(ablage):
    """Faengt: `_ergebnis_zuordnen` laesst `lauf_marke.eingetragen` des ersetzten Ausfalls stehen; ein echtes
    Fehler-Ergebnis im Fenster wird dann nach der alten Eintragszeit (> 24 h) gewertet und faellt aus
    `fruehere_fehler()`. Faengt nicht: das Fenster fuer Ausfall-Zeilen ohne Ergebnis (test_r6_3)."""
    jetzt = datetime.now(Z)
    worker_ablage.start_schreiben("pakete", kennung="Kalt", gestartet=jetzt - timedelta(days=3))
    assert worker_ablage.ausfall_schreiben("Kalt", "pakete", "kind tot", "ausfall") is not None
    with worker_ablage._verbindung(schreiben=True) as db:      # Ausfall wurde vor mehr als 24 h eingetragen
        db.execute("UPDATE lauf_marke SET eingetragen=? WHERE kennung='Kalt'",
                   (worker_ablage.utc_text(jetzt - timedelta(days=2)),))
    fehler_id = worker_ablage.lauf_schreiben("pakete", "fehler", "echter Fehler", [], False,
                                             gestartet=jetzt - timedelta(hours=2), kennung="Kalt")
    worker_ablage.lauf_schreiben("pakete", "bericht", "ok", [], False, gestartet=jetzt - timedelta(hours=1))
    marke = _zeilen(ablage, "SELECT quelle, eingetragen FROM lauf_marke WHERE kennung='Kalt'")[0]
    assert marke["quelle"] == "ergebnis" and marke["eingetragen"] is None, marke
    frueher = worker_ablage.fruehere_fehler(jetzt - timedelta(hours=24))
    assert [f["body"] for f in frueher] == ["echter Fehler"], (frueher, fehler_id)
