"""#5115 E4 — Zusatz-Tests fuer Teile, die tests/test_5115_beispiele.py nicht abdeckt.

Je Test steht oben, was er faengt und was nicht. Die Beispiel-Tests selbst bleiben unveraendert.
"""
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import tor_metrik  # noqa: E402
import worker_ablage  # noqa: E402
import worker_start  # noqa: E402

ALT = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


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


def _e2_repariert():
    with worker_ablage._verbindung(schreiben=True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS reparatur_stand("
                   "schluessel TEXT PRIMARY KEY, status TEXT, zeit_utc TEXT)")
        db.execute("INSERT OR REPLACE INTO reparatur_stand VALUES('e2','repariert','x')")


def test_start_haelt_markensperre_waehrend_des_laufs_und_gibt_sie_danach_frei(ablage):
    """Faengt: Sperre je Start fehlt, wird zu frueh/zu spaet freigegeben oder die Kennung des Laufs weicht ab.
    Faengt nicht: das Verhalten beim Tod des Halters (OS-Handle, nur in Beispiel 18 mit echten Prozessen)."""
    gesehen = {}

    def lauf():
        gesehen["kennung"] = worker_start._lauf_kennung()
        fh, grund = worker_ablage.sperre_nehmen(gesehen["kennung"], worker_ablage.MARKEN_SPERRE_PRAEFIX)
        gesehen["waehrend"] = grund
        tor_metrik._sperre_freigeben(fh)
        return 0

    assert worker_start._echt_start("runner", lauf, ausgabe=lambda *a, **k: None, mit_einlass=False) == 0
    assert gesehen["kennung"] and gesehen["waehrend"] == tor_metrik.SPERRE_BELEGT
    fh, grund = worker_ablage.sperre_nehmen(gesehen["kennung"], worker_ablage.MARKEN_SPERRE_PRAEFIX)
    assert grund == tor_metrik.SPERRE_ERWORBEN
    tor_metrik._sperre_freigeben(fh)
    assert worker_start._lauf_kennung() is None          # Kontext nach dem Lauf zurueckgesetzt


def test_gestoerte_markensperre_vermerkt_ohne_sperre_und_der_lauf_geht_weiter(ablage, monkeypatch):
    """Faengt: der Rueckfall-Modus bleibt unsichtbar (kein `ohne_sperre`) oder der Lauf bricht ab.
    Faengt nicht: eine gestoerte Routinen-Sperre (eigener Test in test_5115_beispiele, 5b)."""
    echt = worker_ablage.sperre_nehmen

    def gestoert_fuer_marke(name, praefix=worker_ablage.SPERRE_PRAEFIX):
        if praefix == worker_ablage.MARKEN_SPERRE_PRAEFIX:
            return None, tor_metrik.SPERRE_GESTOERT
        return echt(name, praefix)

    monkeypatch.setattr(worker_ablage, "sperre_nehmen", gestoert_fuer_marke)
    zeilen, kennung = [], []

    def lauf():
        kennung.append(worker_start._lauf_kennung())
        return 0

    assert worker_start._echt_start("runner", lauf, ausgabe=lambda *a, **k: zeilen.append(" ".join(map(str, a))),
                                    mit_einlass=False) == 0
    assert any("Marken-Sperre" in z for z in zeilen), zeilen
    marke = _zeilen(ablage, "SELECT * FROM lauf_marke WHERE kennung=?", kennung[0])
    assert marke and marke[0]["quelle"] == "ohne_sperre" and marke[0]["lauf_id"] is None


def test_nachtrag_sperre_gestoert_ueberspringt_den_durchgang_laut_und_holt_spaeter_nach(ablage, tmp_path, monkeypatch):
    """Faengt: eine GESTOERTE (nicht belegte) Nachtrag-Sperre laesst den Nachtrag ungesperrt weiterlaufen (zwei
    Nachtraege koennten gleichzeitig Markensperren pruefen) oder bricht ihn ab; Meldung nennt den Grund `gestoert`.
    Faengt nicht: die BELEGTE Nachtrag-Sperre und das Zusammenspiel zweier Prozesse (Beispiel 18; H8: dort geprueft,
    kein Doppel hier)."""
    # Eigene Eingabe statt echtem Worker-Papier (plan_luecke6, Regel 1);
    # der echte zeitplan_pfad()/JSON-Leseweg und alle Zusicherungen bleiben.
    werkstatt = tmp_path / "werkstatt"
    zeitplan = werkstatt / "docs/worker/zeitplan.json"
    zeitplan.parent.mkdir(parents=True)
    # 240 min wie in test_worker_ablage_reparatur._wegwerf_werkstatt:
    # Mindestalter der Marke, keine Wartezeit/Timeout-Erhoehung (V7/V8).
    zeitplan.write_text(json.dumps({"lauf_frist_min": 240}), encoding="utf-8")
    monkeypatch.setenv("REPO_ROOT", str(werkstatt))
    _e2_repariert()
    worker_ablage.start_schreiben("runner", gestartet=ALT, kennung="knachtrag")
    echt = worker_ablage.sperre_nehmen

    def gestoert_fuer_nachtrag(name, praefix=worker_ablage.SPERRE_PRAEFIX):
        if name == "nachtrag":
            return None, tor_metrik.SPERRE_GESTOERT
        return echt(name, praefix)

    monkeypatch.setattr(worker_ablage, "sperre_nehmen", gestoert_fuer_nachtrag)
    meldung = worker_ablage.ausfaelle_nachtragen()
    assert meldung and "Nachtrag-Sperre" in meldung[0] and tor_metrik.SPERRE_GESTOERT in meldung[0]
    assert _zeilen(ablage, "SELECT * FROM laeufe WHERE art='fehler'") == []
    monkeypatch.setattr(worker_ablage, "sperre_nehmen", echt)
    assert worker_ablage.ausfaelle_nachtragen()           # danach laeuft er
    assert len(_zeilen(ablage, "SELECT * FROM laeufe WHERE art='fehler'")) == 1


def test_fruehere_fehler_und_lage_ohne_tabelle_lauf_marke(ablage):
    """Faengt: Absturz der Filter auf einer Ablage ohne `lauf_marke` (aeltere Datei, nur lesend geoeffnet).
    Faengt nicht: die Filter selbst (Beispiel 20)."""
    ablage.mkdir(parents=True)
    db = sqlite3.connect(ablage / "worker.sqlite")
    db.execute("CREATE TABLE laeufe(id INTEGER PRIMARY KEY, routine TEXT, lauf_datum TEXT, gestartet TEXT, "
               "beendet TEXT, art TEXT, exit_code INTEGER, modell TEXT, handlung INTEGER, body TEXT, "
               "eingeschraenkt TEXT NOT NULL DEFAULT '[]')")
    db.execute("CREATE TABLE faelle(routine TEXT, schluessel TEXT, text TEXT, erstmals_lauf_id INTEGER, "
               "zuletzt_lauf_id INTEGER, offen INTEGER, PRIMARY KEY(routine, schluessel))")
    for i, (art, start) in enumerate([("fehler", "2026-12-20T10:00:00+00:00"), ("bericht", "2026-12-20T10:10:00+00:00")], 1):
        db.execute("INSERT INTO laeufe(id,routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?)", (i, "pakete", "2026-12-20", start, start, art, 0, "ohne", 0, "x"))
    db.execute("PRAGMA user_version=2")
    db.commit()
    db.close()
    frueher = worker_ablage.fruehere_fehler(datetime(2026, 12, 20, 0, 0, tzinfo=timezone.utc))
    assert [f["gestartet"] for f in frueher] == ["2026-12-20T10:00:00+00:00"]
    assert worker_ablage.lage_lesen()["laeufe"][0]["id"] == 2


def test_pid_seitendatei_traegt_kennung_und_toter_worker_ohne_kennung_bleibt_wie_frueher(ablage, tmp_path, monkeypatch):
    """Faengt: `_toter_worker()` mit einer Seitendatei aus der Zeit vor E4 (ohne Kennung) bricht ab oder schreibt
    nichts. Faengt nicht: den Weg mit Kennung (Beispiel 11)."""
    logs = tmp_path / "logs"
    logs.mkdir()
    log = logs / "newsfeed_20261201-060000-000000.log"
    log.write_text("Start\n", encoding="utf-8")
    log.with_name(log.stem + ".pid.json").write_text(json.dumps({"pid": 4242, "start": "x"}), encoding="utf-8")
    assert worker_start._seitendatei_kennung(log) is None
    rc = worker_start._toter_worker("newsfeed", log, 4242, ausgabe=lambda *a, **k: None)
    assert rc == worker_start.EXIT_FEHLSCHLAG
    zeilen = _zeilen(ablage, "SELECT body, art FROM laeufe")
    assert len(zeilen) == 1 and zeilen[0]["art"] == "fehler" and "ohne kennung" in zeilen[0]["body"]


# --- Audit-Einwaende 1-4 (Schritt nach 6e27dbe512) -------------------------------------------------------------


class _AussenAttrappe:
    """Ersatz fuer `Aussen`: `start-eintragen` schreibt in die tmp-Ablage, alles andere meldet `rc`."""

    def __init__(self, rc=0):
        self.rc = rc
        self.aufrufe = []
        self.letzte_zeilen = ["fertig"]
        self.aeltere_zeilen = 0

    def durchreichen(self, argv):
        self.aufrufe.append(list(argv))
        if "start-eintragen" in argv:
            worker_ablage.start_schreiben(argv[argv.index("start-eintragen") + 1],
                                          kennung=argv[argv.index("--kennung") + 1])
            return 0
        return self.rc


@pytest.mark.parametrize("routine", ["go-nachpruefung", "langfuse-sicherung", "langfuse-preise"])
def test_gekapselter_abgekoppelter_lauf_schreibt_keine_zweite_starts_zeile(ablage, routine):
    """Faengt: das abgekoppelte Kind ruft fuer die drei gekapselten Routinen erneut `start-eintragen --kennung K`
    auf (zweite starts-Zeile). Faengt nicht: den echten Kindprozess (nur Eltern-Weg + Routine in einem Prozess)."""
    kennung = worker_ablage.neue_kennung()
    worker_start.start_marke_schreiben(routine, kennung=kennung)    # wie der Eltern-Weg
    aussen = _AussenAttrappe()
    with worker_start._lauf_kontext(kennung, True):
        worker_start.GEKAPSELTE_ROUTINEN[routine](aussen)
    assert [z["kennung"] for z in _zeilen(ablage, "SELECT kennung FROM starts")] == [kennung]
    assert not any("start-eintragen" in a for a in aussen.aufrufe)


def test_gekapselter_direkter_lauf_schreibt_weiter_genau_eine_marke(ablage):
    """Faengt: der Direktweg (Marke steht nicht) verliert durch die Aenderung seine eigene Marke.
    Faengt nicht: die Doppelmarke beim abgekoppelten Weg (Test davor)."""
    aussen = _AussenAttrappe()
    worker_start.langfuse_preise(aussen)
    zeilen = _zeilen(ablage, "SELECT kennung FROM starts WHERE routine='langfuse-preise'")
    assert len(zeilen) == 1
    assert sum("start-eintragen" in a for a in aussen.aufrufe) == 1


def test_lage_zeigt_ergebnis_statt_ueberholtem_ausfall_bei_zeitversatz(ablage):
    """Faengt: `lage_lesen()`/`fruehere_fehler()` waehlen die ueberholte Ausfall-Zeile als juengsten Lauf, weil ihr
    `gestartet` (Markenzeit 10:05) nach dem Vordergrund-Zeitpunkt des Ergebnisses (10:00) liegt.
    Faengt nicht: die Auswahl ohne Zeitversatz (Beispiel 13/20)."""
    kennung = worker_ablage.neue_kennung()
    marke = datetime(2026, 12, 20, 10, 5, tzinfo=timezone.utc)
    vordergrund = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
    worker_ablage.start_schreiben("pakete", gestartet=marke, kennung=kennung)
    ausfall = worker_ablage.ausfall_schreiben(kennung, "pakete", "kind tot", "ausfall", gestartet=marke)
    ergebnis = worker_ablage.lauf_schreiben("pakete", "bericht", "ok", [], False, gestartet=vordergrund,
                                            kennung=kennung)
    assert ergebnis != ausfall
    assert _zeilen(ablage, "SELECT ersetzt_lauf_id FROM lauf_marke WHERE kennung=?", kennung)[0][
        "ersetzt_lauf_id"] == ausfall
    assert [l["id"] for l in worker_ablage.lage_lesen()["laeufe"]] == [ergebnis]
    assert worker_ablage.fruehere_fehler(datetime(2026, 12, 1, tzinfo=timezone.utc)) == []


def test_abgekoppelter_start_mit_unbeschreibbarem_log_ordner_meldet_sofort_fehlgeschlagen(ablage, tmp_path, monkeypatch):
    """Faengt: `log_ordner.mkdir()` ausserhalb des Fehlerpfads (OSError bricht den Start ohne Ausfall-Zeile ab).
    Faengt nicht: andere Popen-Fehler (Beispiel 17)."""
    datei = tmp_path / "keine_ordner"
    datei.write_text("x", encoding="utf-8")
    monkeypatch.setattr(worker_start, "_log_ordner", lambda: datei / "worker_laeufe")
    zeilen = []
    rc = worker_start._abgekoppelt_starten("newsfeed", ausgabe=lambda *a, **k: zeilen.append(" ".join(map(str, a))))
    assert rc == worker_start.EXIT_FEHLSCHLAG
    assert any("abgekoppelter Start fehlgeschlagen" in z for z in zeilen)
    faelle = _zeilen(ablage, "SELECT body FROM laeufe")
    assert len(faelle) == 1 and "abgekoppelter start fehlgeschlagen" in faelle[0]["body"]


def test_echtes_ergebnis_ersetzt_einen_alt_ausfall_von_e2_ohne_loeschung(ablage):
    """Faengt: ein spaeter eintreffendes echtes Ergebnis zur Kennung bleibt neben dem E2-Alt-Ausfall (`alt:e2`)
    stehen statt ihn zu ersetzen (`ersetzt_lauf_id`, Text „überholt durch Lauf <id>“). Faengt nicht: die Ersetzung
    der Quellen `ausfall`/`ueber_frist` (Beispiele 14/16) und den Alt-Ausfall der Reparatur selbst (Beispiel 19)."""
    kennung = worker_ablage.neue_kennung()
    worker_ablage.start_schreiben("pakete", gestartet=ALT, kennung=kennung)
    alt = worker_ablage.ausfall_schreiben(kennung, "pakete", "ergebnis ausgeblieben (nachtrag 5115, alt)", "alt:e2")
    ergebnis = worker_ablage.lauf_schreiben("pakete", "bericht", "ok", [], False, kennung=kennung)
    marke = _zeilen(ablage, "SELECT lauf_id, quelle, ersetzt_lauf_id FROM lauf_marke WHERE kennung=?", kennung)[0]
    assert marke == {"lauf_id": ergebnis, "quelle": "ergebnis", "ersetzt_lauf_id": alt}
    zeile = _zeilen(ablage, "SELECT body FROM laeufe WHERE id=?", alt)
    assert zeile and zeile[0]["body"].endswith("überholt durch Lauf %d" % ergebnis)      # Zeile bleibt, nichts geloescht


def test_lauf_eintragen_zaehlt_nur_neu_entstandene_zuordnung(ablage, capsys):
    """Faengt: eine schon vor dem Aufruf vorhandene Zuordnung (alter Ausfall derselben Kennung) gilt als 'neue
    Ablage-Zeile', obwohl `lauf-eintragen` nichts Neues schrieb. Faengt nicht: den Erfolgsweg (Beispiel 12)."""
    kennung = worker_ablage.neue_kennung()
    worker_ablage.start_schreiben("pakete", kennung=kennung)
    worker_ablage.ausfall_schreiben(kennung, "pakete", "kind tot", "ausfall")
    aussen = _AussenAttrappe()
    aussen.durchreichen = lambda argv: 0    # lauf-eintragen meldet Erfolg, schreibt aber keine neue Zeile
    ende = worker_start._lauf_eintragen(aussen, "tafel", "pakete", 0, 0, "text", kennung=kennung)
    assert ende == 0
    assert "neue Ablage-Zeile nicht nachweisbar" in capsys.readouterr().out
