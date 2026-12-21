"""W11-E1: Maschinenweites Worker-Gedächtnis, ohne Ticket oder Ersatzort.

Nur pfad()/ordner() der JSON-Ablage werden benutzt. SQLite-Fehler bleiben laut.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import uuid

import ablage_zustand
from pruefer_rotation import SCHLOSS_TIMEOUT_S

# 5,0 s: pruefer_rotation.SCHLOSS_TIMEOUT_S (W11-Plan); danach lauter
# Fehlschlag statt still verworfenem Lauf. Kein zweiter Speicherort.
# 2 (W11/#1846): Schema 1 wird beim naechsten Schreiben auf 2 gebracht (Spalte
# `eingeschraenkt`). Die W12-Tabelle `ideen_vorschlaege` entsteht additiv beim ersten
# Schreiben und hebt die Version NICHT an (E13), damit aeltere Arbeitsbaeume dieselbe
# maschinenweite Ablage weiter lesen koennen. Ebenso additiv (W13/#2807): `wackler_lauf`, `wackler_test`,
# `wackler_fix`.
SCHEMA = 2

# Die vier Zustaende eines Ideen-Vorschlags. Nur die drei Uebergaenge in
# UEBERGAENGE sind erlaubt; alles andere ist ein lauter Fehler (W12 E1).
STATUS = ("offen", "in_annahme", "angenommen", "abgelehnt")
UEBERGAENGE = {("offen", "in_annahme"), ("in_annahme", "angenommen"), ("offen", "abgelehnt")}
VORSCHLAG_FELDER = ("schluessel", "routine", "titel", "text", "lauf_datum")


class WorkerFehler(Exception):
    """Ein laut zu meldender Worker-Fehler mit erhaltener Ursache."""


def eingeschraenkt_pruefen(wert):
    """W11-Fix S1/S2: keine Kappe, keine Textkuerzung, nur der feste Vertrag."""
    if wert is None:
        return []
    if type(wert) is not list:
        raise WorkerFehler("eingeschraenkt: Liste erwartet")
    for eintrag in wert:
        if (not isinstance(eintrag, dict)
                or set(eintrag) != {"quelle", "grund", "auswirkung"}
                or any(not isinstance(v, str) or not v.strip() for v in eintrag.values())):
            raise WorkerFehler("eingeschraenkt: quelle, grund und auswirkung als nichtleere Texte erwartet")
    return wert


def utc_text(wert):
    """Öffentliche Zeitnaht: nur zonierte Zeit, dauerhaft als UTC-ISO-Text."""
    if isinstance(wert, str):
        wert = datetime.fromisoformat(wert.replace("Z", "+00:00"))
    if wert.tzinfo is None or wert.utcoffset() is None:
        raise WorkerFehler("Ablage: Zeit ohne Zeitzone")
    return wert.astimezone(timezone.utc).isoformat()


@contextmanager
def _verbindung(schreiben=False):
    ziel = Path(ablage_zustand.pfad("worker.sqlite"))
    db = None
    try:
        if schreiben:
            ziel.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(ziel, timeout=SCHLOSS_TIMEOUT_S, isolation_level=None)
        else:
            # Lesen (auch --trocken) erzeugt weder Ordner noch Datenbank.
            db = sqlite3.connect(ziel.as_uri() + "?mode=ro", uri=True,
                                 timeout=SCHLOSS_TIMEOUT_S, isolation_level=None)
        db.row_factory = sqlite3.Row
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA:
            raise WorkerFehler("Ablage: Schema-Version %d ist neuer als %d" % (version, SCHEMA))
        if schreiben:
            # WAL + BEGIN IMMEDIATE: SQLite-Standardverfahren (W11-Plan),
            # Leser sehen niemals einen halben Lauf samt halben Fällen.
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
            # S4: erst unter der Schreibsperre entscheiden; ein anderer Schreiber
            # kann seit der Vorab-Lesung bereits migriert haben.
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA:
                raise WorkerFehler("Ablage: Schema-Version %d ist neuer als %d" % (version, SCHEMA))
            db.execute("""CREATE TABLE IF NOT EXISTS laeufe(
                id INTEGER PRIMARY KEY, routine TEXT, lauf_datum TEXT,
                gestartet TEXT, beendet TEXT,
                art TEXT CHECK(art IN ('bericht','fehler')), exit_code INTEGER,
                modell TEXT, handlung INTEGER, body TEXT,
                eingeschraenkt TEXT NOT NULL DEFAULT '[]')""")
            db.execute("""CREATE TABLE IF NOT EXISTS faelle(
                routine TEXT, schluessel TEXT, text TEXT, erstmals_lauf_id INTEGER,
                zuletzt_lauf_id INTEGER, offen INTEGER,
                PRIMARY KEY(routine, schluessel))""")
            db.execute("""CREATE TABLE IF NOT EXISTS ideen_vorschlaege(
                id INTEGER PRIMARY KEY, schluessel TEXT UNIQUE, routine TEXT, titel TEXT,
                text TEXT, status TEXT CHECK(status IN ('offen','in_annahme','angenommen','abgelehnt')),
                lauf_datum TEXT, ticket_nr INTEGER, entschieden_am TEXT)""")
            # T5 (#1846): Start-Marke am Beginn eines Laufs; additiv, ohne Schema-Anhebung,
            # damit ältere Leser dieselbe Datei weiter lesen. Anlage beim ersten Schreiben.
            db.execute("""CREATE TABLE IF NOT EXISTS starts(
                id INTEGER PRIMARY KEY, routine TEXT NOT NULL, gestartet TEXT NOT NULL,
                kennung TEXT NOT NULL)""")
            # W13 (#2807): Wackler-Gedaechtnis ueber das 7-Tage-Fenster hinaus; additiv, ohne Schema-Anhebung
            # (wie `ideen_vorschlaege` und `starts`). Nichts wird je geloescht.
            db.execute("""CREATE TABLE IF NOT EXISTS wackler_lauf(
                lauf_id INTEGER, versuch INTEGER NOT NULL DEFAULT 1, head_sha TEXT, baum TEXT, zeit TEXT,
                ergebnis TEXT CHECK(ergebnis IN ('success','failure')), art TEXT,
                eintraege TEXT NOT NULL DEFAULT '[]', tests TEXT NOT NULL DEFAULT '[]',
                PRIMARY KEY(lauf_id, versuch))""")
            # Rohbeleg je roter Beobachtung (urspruengliche Fehlerzeile fuer den spaeteren Gegenstueck-Abgleich); eigene
            # additive Tabelle, damit `wackler_lauf` unveraendert bleibt.
            db.execute("""CREATE TABLE IF NOT EXISTS wackler_roh(
                lauf_id INTEGER, versuch INTEGER NOT NULL DEFAULT 1, test TEXT, roh TEXT,
                PRIMARY KEY(lauf_id, versuch, test))""")
            db.execute("""CREATE TABLE IF NOT EXISTS wackler_test(
                test TEXT, lauf_id INTEGER, versuch INTEGER NOT NULL DEFAULT 1,
                ergebnis TEXT CHECK(ergebnis IN ('rot','gruen')), quelle TEXT CHECK(quelle IN ('log','junit')),
                einziger INTEGER, PRIMARY KEY(test, lauf_id, versuch))""")
            db.execute("""CREATE TABLE IF NOT EXISTS wackler_fix(
                test TEXT PRIMARY KEY, fix_zeit TEXT, fix_commit TEXT, gesetzt TEXT)""")
            # #3028 Welle 1: Weltzustand, keine Gemeldet-Marke; additiv ohne Versionssprung.
            db.execute("""CREATE TABLE IF NOT EXISTS runner_episoden(
                art TEXT NOT NULL, beginn_utc TEXT NOT NULL, ende_utc TEXT,
                PRIMARY KEY(art, beginn_utc))""")
            # #3028 W3-E12: Termin-Zustand je Soll-Termin eines externen Workflows (eine Zeile je Termin);
            # additiv ohne Versionssprung. `termin` = JJJJMMTT, `lauf_id` leer bei `ausgeblieben`,
            # `urteil` nur nach geprüftem Artefakt (an die `lauf_id` gebunden).
            db.execute("""CREATE TABLE IF NOT EXISTS runner_workflow_pruefung(
                workflow TEXT NOT NULL, termin INTEGER NOT NULL,
                zustand TEXT NOT NULL CHECK(zustand IN ('läuft','ausgeblieben','fehlgeschlagen','artefakt-fehler','ok')),
                lauf_id INTEGER, urteil TEXT CHECK(urteil IN ('ok','mess_job_ausgefallen')),
                geprueft_utc TEXT NOT NULL, PRIMARY KEY(workflow, termin))""")
            # #3028 W2: Marke "verarbeitet bis" der Routine `schlange`; additiv ohne Versionssprung,
            # eine Zeile je Bericht-Lauf, gültig ist die Zeile mit der höchsten `lauf_id`.
            db.execute("""CREATE TABLE IF NOT EXISTS schlange_marke(
                lauf_id INTEGER PRIMARY KEY, bis_utc TEXT NOT NULL)""")
            # #4085: Chef-Meldestand und Tor-Zustand, additiv ohne Versionssprung.
            db.execute("""CREATE TABLE IF NOT EXISTS chef_gemeldet(
                schluessel TEXT PRIMARY KEY, klasse TEXT NOT NULL, stand TEXT NOT NULL,
                urteil TEXT NOT NULL CHECK(urteil IN ('gemeldet','still','erledigt')),
                stufe INTEGER NOT NULL DEFAULT 0, erstmals_utc TEXT NOT NULL,
                zuletzt_utc TEXT NOT NULL, quelle TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS chef_nachzug(
                id INTEGER PRIMARY KEY CHECK(id=1), lauf_id TEXT, laeuft_seit_utc TEXT,
                pid INTEGER, start_utc TEXT, zeit_utc TEXT, art TEXT, grund TEXT, ok_utc TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS chef_weckbefund(
                schluessel TEXT PRIMARY KEY, lauf_utc TEXT NOT NULL, klasse TEXT NOT NULL,
                stand TEXT NOT NULL, quelle TEXT NOT NULL, daten TEXT NOT NULL)""")
            if version == 1:
                db.execute("ALTER TABLE laeufe ADD COLUMN eingeschraenkt TEXT NOT NULL DEFAULT '[]'")
            if version < SCHEMA:
                db.execute("PRAGMA user_version=%d" % SCHEMA)
        elif version not in (1, SCHEMA):
            raise WorkerFehler("Ablage: Schema-Version %d statt %d" % (version, SCHEMA))
        yield db
        if schreiben:
            db.commit()
    except (sqlite3.Error, OSError) as exc:
        raise WorkerFehler("Ablage nicht beschreibbar: %s" % exc) from exc
    finally:
        # close rollt eine noch offene Transaktion zurück, auch bei WorkerFehler.
        if db is not None:
            db.close()


def _chef_lesen(tabelle):
    """Fehlende Datei/Tabelle ist der ausdrueckliche additive Erstzustand; Fehler bleiben laut."""
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return []
    with _verbindung() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabelle,)).fetchone() is None:
            return []
        # tabelle kommt ausschliesslich aus den drei lokalen Aufrufern, nicht aus CLI-Eingaben.
        return [dict(z) for z in db.execute("SELECT * FROM " + tabelle)]


def chef_gemeldet_lesen():
    return {z["schluessel"]: z for z in _chef_lesen("chef_gemeldet")}


def chef_vermerken(schluessel, klasse, stand, urteil, quelle, *, zeit=None):
    if urteil not in ("gemeldet", "still", "erledigt"):
        raise WorkerFehler("Chef: unbekanntes Urteil %r" % urteil)
    zeit = utc_text(datetime.now(timezone.utc) if zeit is None else zeit)
    with _verbindung(schreiben=True) as db:
        alt = db.execute("SELECT * FROM chef_gemeldet WHERE schluessel=?", (schluessel,)).fetchone()
        fortsetzen = alt is not None and alt["stand"] == stand and alt["urteil"] != "erledigt"
        stufe = alt["stufe"] + 1 if fortsetzen and urteil == "gemeldet" else 0
        erstmals = alt["erstmals_utc"] if fortsetzen else zeit
        db.execute("""INSERT INTO chef_gemeldet VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(schluessel) DO UPDATE SET klasse=excluded.klasse, stand=excluded.stand,
            urteil=excluded.urteil, stufe=excluded.stufe, erstmals_utc=excluded.erstmals_utc,
            zuletzt_utc=excluded.zuletzt_utc, quelle=excluded.quelle""",
            (schluessel, klasse, stand, urteil, stufe, erstmals, zeit, quelle))


def chef_weckbefund_lesen():
    return [json.loads(z["daten"]) for z in _chef_lesen("chef_weckbefund")]


def chef_weckbefund_schreiben(punkte, *, zeit):
    with _verbindung(schreiben=True) as db:
        # Ersetzt nur den kurzlebigen Weckbefund, niemals chef_gemeldet.
        db.execute("DELETE FROM chef_weckbefund")
        db.executemany("INSERT INTO chef_weckbefund VALUES(?,?,?,?,?,?)", [
            (p["schluessel"], utc_text(zeit), p["klasse"], p["stand"], p["quelle"],
             json.dumps(p, ensure_ascii=False)) for p in punkte])


def chef_nachzug_lesen():
    zeilen = _chef_lesen("chef_nachzug")
    return zeilen[0] if zeilen else None


def chef_nachzug_reservieren(lauf_id, *, zeit, vor):
    with _verbindung(schreiben=True) as db:
        db.execute("INSERT OR IGNORE INTO chef_nachzug(id) VALUES(1)")
        return db.execute("""UPDATE chef_nachzug SET lauf_id=?, laeuft_seit_utc=?,
            pid=NULL, start_utc=NULL WHERE id=1 AND
            (laeuft_seit_utc IS NULL OR laeuft_seit_utc < ?)""",
            (lauf_id, utc_text(zeit), utc_text(vor))).rowcount == 1


def chef_nachzug_beginn(lauf_id, *, zeit, pid):
    with _verbindung(schreiben=True) as db:
        return db.execute("UPDATE chef_nachzug SET start_utc=?, pid=? WHERE id=1 AND lauf_id=?",
                          (utc_text(zeit), pid, lauf_id)).rowcount == 1


def chef_nachzug_ende(lauf_id, art, grund, *, zeit):
    with _verbindung(schreiben=True) as db:
        return db.execute("""UPDATE chef_nachzug SET art=?, grund=?, zeit_utc=?,
            ok_utc=CASE WHEN ?='ok' THEN ? ELSE ok_utc END,
            lauf_id=NULL, laeuft_seit_utc=NULL WHERE id=1 AND lauf_id=?""",
            (art, grund, utc_text(zeit), art, utc_text(zeit), lauf_id)).rowcount == 1


def fall_schluessel(fall):
    if "kennung" in fall:
        return (str(fall["kennung"]), "", "")
    return (str(fall["nr"]), str(fall["grund"]), str(fall.get("detail", "")))


def lauf_schreiben(routine, art, body, melden, handlung, *, lauf_datum=None,
                   gestartet=None, beendet=None, exit_code=0, modell="ohne", eingeschraenkt=None,
                   vorschlaege=None, beobachtungen=None, schliessen=None, marke_bis=None):
    """Ein Lauf und seine Fälle atomar; Fehlerläufe lassen ALLE Fälle unverändert.

    Optionale Zeitfelder sind die öffentliche Test-/Handeintrag-Naht; ohne Angabe
    gilt der aktuelle Zeitpunkt. melden hat die bestehende Worker-Fallform.

    Wer schließt wann: nur über `schliessen` (hier, in derselben Transaktion) oder fall_erledigt; der Starter schließt von sich aus nie. Ein Bericht mit Fall-Liste
    (melden ist eine Liste) legt gemeldete Fälle an oder schreibt sie fort (offen=1);
    ein per fall_erledigt geschlossener Fall, der wieder gemeldet wird, öffnet sich
    erneut. Geschlossen wird nur per fall_erledigt (Tafel-Befehl fall-erledigt
    oder durch die Routine selbst nach erfolgreicher Chef-Wache, #3028).
    melden=None heißt "keine Fall-Aussage" (Text-Bericht, Handeintrag). Fehlerläufe
    lassen alle Fälle unverändert. `eingeschraenkt` wird gespeichert, spielt fürs
    Schließen keine Rolle.

    W12 E1: `vorschlaege` (Liste aus schluessel/routine/titel/text/lauf_datum) wird
    in DERSELBEN Transaktion wie der Bericht eingetragen (`INSERT OR IGNORE` auf den
    eindeutigen Schluessel). Ein Bericht ohne seine Vorschläge ist damit unmöglich,
    und zwei gleichzeitige Läufe können denselben Schluessel nicht doppelt anlegen.
    Ein entschiedener Vorschlag bleibt entschieden: OR IGNORE lässt den Status stehen.
    Nur ein Bericht trägt Vorschläge; ein Fehlerlauf mit Vorschlägen ist ein Fehler.

    W13 E3: `beobachtungen` ({laeufe: [...], tests: [...]}, Wackler-Gedaechtnis) werden in
    DERSELBEN Transaktion eingetragen (`INSERT OR IGNORE`: jeder gesehene Versuch nur einmal).
    Ein Fehlerlauf (art != "bericht") mit nicht leeren Beobachtungen ist ein Fehler: er wird
    VOR jedem Schreibvorgang laut abgewiesen (WorkerFehler, keine `laeufe`-Zeile, Gedaechtnis
    unveraendert). `None`/leer bleibt erlaubt. Der Starter reicht bei Fehlerlaeufen keine durch.

    #3028 W2: `schliessen` (Liste von `kennung`-Texten) schliesst die genannten OFFENEN Faelle in
    DERSELBEN Transaktion (nach dem Upsert der Faelle); ein schon geschlossener Schluessel ist ein No-op,
    ein unbekannter ebenfalls, wird aber als Hinweiszeile an den gespeicherten Bericht gehaengt.
    `marke_bis` (UTC-Zeit) setzt die Marke `schlange_marke` in derselben Transaktion. Beide gelten nur
    bei art='bericht'; bei einem Fehlerlauf mit gesetztem Feld gibt es WorkerFehler vor jedem Schreiben.
    Ohne die Felder bleibt das Verhalten unveraendert.
    """
    eingeschraenkt = eingeschraenkt_pruefen(eingeschraenkt)
    if art == "fehler":
        eingeschraenkt = []
    vorschlaege = vorschlaege_pruefen(vorschlaege, art)
    beobachtungen = beobachtungen_pruefen(beobachtungen)
    if art != "bericht" and (beobachtungen["laeufe"] or beobachtungen["tests"]):
        raise WorkerFehler("Ablage: nur ein Bericht traegt Beobachtungen (art=%s)" % art)
    if schliessen is None:
        schliessen = []
    if (type(schliessen) is not list
            or any(not isinstance(k, str) or not k for k in schliessen)):
        raise WorkerFehler("Ablage: schliessen braucht eine Liste nichtleerer Texte")
    if art != "bericht" and (schliessen or marke_bis is not None):
        raise WorkerFehler("Ablage: nur ein Bericht traegt schliessen/marke_bis (art=%s)" % art)
    marke_text = None if marke_bis is None else utc_text(marke_bis)
    jetzt = datetime.now(timezone.utc)
    start = utc_text(jetzt if gestartet is None else gestartet)
    ende = utc_text(jetzt if beendet is None else beendet)
    datum = start[:10] if lauf_datum is None else str(lauf_datum)
    with _verbindung(schreiben=True) as db:
        lauf_id = db.execute("""INSERT INTO laeufe
            (routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body,eingeschraenkt)
            VALUES (?,?,?,?,?,?,?,?,?,?)""", (routine, datum, start, ende, art,
                                           exit_code, modell, int(handlung), body,
                                           json.dumps(eingeschraenkt, ensure_ascii=False))).lastrowid
        if art == "bericht" and melden is not None:
            for fall in melden:
                schluessel = json.dumps(fall_schluessel(fall), ensure_ascii=False)
                if fall.get("beendet"):
                    # #3028 Audit b: erst ab der Ablage kann die Chef-Wache den
                    # Ende-Text sehen. Diesen Zeitpunkt beim Weiterführen NICHT
                    # verschieben; Messzeit und vom Skript gelieferte Marken
                    # sind kein Zustellbeleg. ende ist die öffentliche Uhr-Naht.
                    vorher = db.execute(
                        "SELECT text FROM faelle WHERE routine=? AND schluessel=?",
                        (routine, schluessel)).fetchone()
                    alt = json.loads(vorher["text"]) if vorher else {}
                    abgelegt = (alt.get("beendet_abgelegt_utc")
                                if alt.get("beendet") == fall["beendet"] else None)
                    fall = dict(fall, beendet_abgelegt_utc=abgelegt or ende)
                text = json.dumps(fall, ensure_ascii=False)
                db.execute("""INSERT INTO faelle VALUES (?,?,?,?,?,1)
                    ON CONFLICT(routine,schluessel) DO UPDATE SET
                    text=excluded.text, zuletzt_lauf_id=excluded.zuletzt_lauf_id, offen=1""",
                           (routine, schluessel, text, lauf_id, lauf_id))
        for kennung in schliessen:
            schluessel = json.dumps(fall_schluessel({"kennung": kennung}), ensure_ascii=False)
            zeile = db.execute("SELECT offen FROM faelle WHERE routine=? AND schluessel=?",
                               (routine, schluessel)).fetchone()
            if zeile is None:
                db.execute("UPDATE laeufe SET body = body || ? WHERE id=?", (
                    "\nHinweis: schliessen-Schlüssel %s unbekannt, nichts geschlossen" % kennung, lauf_id))
            elif zeile["offen"] == 1:
                fall_erledigt(routine, {"kennung": kennung}, db=db)
        if marke_text is not None:
            db.execute("INSERT INTO schlange_marke(lauf_id,bis_utc) VALUES (?,?)", (lauf_id, marke_text))
        for v in vorschlaege:
            db.execute("""INSERT OR IGNORE INTO ideen_vorschlaege
                (schluessel,routine,titel,text,status,lauf_datum) VALUES (?,?,?,?,'offen',?)""",
                       (v["schluessel"], v["routine"], v["titel"], v["text"], v["lauf_datum"]))
        for b in beobachtungen["laeufe"]:
            db.execute("""INSERT OR IGNORE INTO wackler_lauf
                (lauf_id,versuch,head_sha,baum,zeit,ergebnis,art,eintraege,tests) VALUES (?,?,?,?,?,?,?,?,?)""",
                       (b["lauf_id"], b["versuch"], b.get("head_sha"), b.get("baum"), b.get("zeit"),
                        b["ergebnis"], b.get("art"), json.dumps(b.get("eintraege") or [], ensure_ascii=False),
                        json.dumps(b.get("tests") or [], ensure_ascii=False)))
            for test, roh in (b.get("roh") or {}).items():
                db.execute("INSERT OR IGNORE INTO wackler_roh(lauf_id,versuch,test,roh) VALUES (?,?,?,?)",
                           (b["lauf_id"], b["versuch"], test, roh))
        for b in beobachtungen["tests"]:
            db.execute("""INSERT OR IGNORE INTO wackler_test
                (test,lauf_id,versuch,ergebnis,quelle,einziger) VALUES (?,?,?,?,?,?)""",
                       (b["test"], b["lauf_id"], b["versuch"], b["ergebnis"], b["quelle"], int(bool(b.get("einziger")))))
        return lauf_id


def beobachtungen_pruefen(wert):
    """W13 E3: fester Vertrag der Beobachtungen; None = keine. Fehler sind laut, nichts wird still zurechtgebogen."""
    if wert is None:
        return {"laeufe": [], "tests": []}
    if (not isinstance(wert, dict) or not isinstance(wert.get("laeufe", []), list)
            or not isinstance(wert.get("tests", []), list)):
        raise WorkerFehler("Ablage: beobachtungen braucht {laeufe: Liste, tests: Liste}")
    laeufe, tests = wert.get("laeufe", []), wert.get("tests", [])
    for b in laeufe:
        if (not isinstance(b, dict) or type(b.get("lauf_id")) is not int or type(b.get("versuch")) is not int
                or b.get("ergebnis") not in ("success", "failure")):
            raise WorkerFehler("Ablage: beobachtungen.laeufe braucht lauf_id, versuch (Zahlen) und ergebnis success|failure")
    for b in tests:
        if (not isinstance(b, dict) or not isinstance(b.get("test"), str) or not b["test"]
                or type(b.get("lauf_id")) is not int or type(b.get("versuch")) is not int
                or b.get("ergebnis") not in ("rot", "gruen") or b.get("quelle") not in ("log", "junit")):
            raise WorkerFehler("Ablage: beobachtungen.tests braucht test, lauf_id, versuch, ergebnis rot|gruen, quelle log|junit")
    return {"laeufe": laeufe, "tests": tests}


def _hat_tabelle(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def gedaechtnis_export():
    """W13 E3: das Wackler-Gedaechtnis fuers Skript (rein lesend, legt nichts an).

    {laeufe, tests, fixes, abschluesse}: ohne Datei oder ohne die additiven Tabellen leere Listen.
    `abschluesse` = [{test, abgeschlossen}] der per fall-erledigt geschlossenen Verdachts-Faelle
    (nr 0, Grund wackler-verdacht): Zeitpunkt = `laeufe.beendet` des letzten Berichts, der den Verdacht
    noch meldete (`zuletzt_lauf_id`; Schluessel mit fall_schluessel gebaut)."""
    leer = {"laeufe": [], "tests": [], "fixes": [], "abschluesse": []}
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return leer
    with _verbindung() as db:
        db.execute("BEGIN")
        laeufe = tests = fixes = []
        if _hat_tabelle(db, "wackler_lauf"):
            laeufe = [dict(row, eintraege=json.loads(row["eintraege"]), tests=json.loads(row["tests"]))
                      for row in db.execute("SELECT * FROM wackler_lauf ORDER BY lauf_id, versuch")]
            if _hat_tabelle(db, "wackler_roh"):
                rohe = {}
                for row in db.execute("SELECT lauf_id, versuch, test, roh FROM wackler_roh"):
                    rohe.setdefault((row["lauf_id"], row["versuch"]), {})[row["test"]] = row["roh"]
                for z in laeufe:
                    if (z["lauf_id"], z["versuch"]) in rohe:
                        z["roh"] = rohe[(z["lauf_id"], z["versuch"])]
        if _hat_tabelle(db, "wackler_test"):
            tests = [dict(row, einziger=bool(row["einziger"]))
                     for row in db.execute("SELECT * FROM wackler_test ORDER BY lauf_id, versuch, test")]
        if _hat_tabelle(db, "wackler_fix"):
            fixes = [dict(row) for row in db.execute("SELECT * FROM wackler_fix ORDER BY test")]
        abschluesse = []
        if _hat_tabelle(db, "faelle"):
            vorne = list(fall_schluessel({"nr": 0, "grund": "wackler-verdacht"}))[:2]
            for row in db.execute("""SELECT f.schluessel, l.beendet FROM faelle f
                    LEFT JOIN laeufe l ON l.id=f.zuletzt_lauf_id
                    WHERE f.routine='wackler' AND f.offen=0 ORDER BY f.schluessel"""):
                teile = json.loads(row["schluessel"])
                if teile[:2] != vorne:
                    continue
                abschluesse.append({"test": teile[2], "abgeschlossen": row["beendet"]})
        return {"laeufe": laeufe, "tests": tests, "fixes": fixes, "abschluesse": abschluesse}


def fall_fix(test, commit):
    """W13 E5: setzt den Fix-Zeitpunkt eines Tests (`wackler_fix`) von Hand; ohne Tafel, ohne Bericht.

    Der Commit wird ueber `ticket_sitzung._gh` aufgeloest (Zeitpunkt = Commit-Datum, UTC); ein unbekannter
    Commit ist ein lauter Fehler und schreibt nichts."""
    import ticket_sitzung as ts
    if not isinstance(test, str) or not test.strip() or not isinstance(commit, str) or not commit.strip():
        raise WorkerFehler("fall-fix: Test und Commit angeben")
    try:
        text = ts._gh("api", "repos/{owner}/{repo}/commits/" + commit)
    except SystemExit as exc:
        raise WorkerFehler("fall-fix: Commit %r unbekannt oder nicht lesbar: %s" % (commit, exc.code)) from None
    try:
        daten = json.loads(text)
        sha = daten["sha"]
        zeit = utc_text(daten["commit"]["committer"]["date"])
    except (ValueError, KeyError, TypeError) as exc:
        raise WorkerFehler("fall-fix: Antwort zu Commit %r unbrauchbar: %s" % (commit, exc)) from exc
    with _verbindung(schreiben=True) as db:
        db.execute("INSERT OR REPLACE INTO wackler_fix (test,fix_zeit,fix_commit,gesetzt) VALUES (?,?,?,?)",
                   (test, zeit, sha, utc_text(datetime.now(timezone.utc))))
    return sha, zeit


def vorschlaege_pruefen(wert, art="bericht"):
    """W12 E1: der feste Vertrag eines Ideen-Vorschlags; weitere Schluessel sind erlaubt."""
    if wert is None:
        return []
    if type(wert) is not list:
        raise WorkerFehler("Ablage: vorschlaege muss eine Liste sein")
    if art != "bericht":
        raise WorkerFehler("Ablage: Vorschlaege nur zusammen mit einem Bericht")
    for v in wert:
        if (not isinstance(v, dict)
                or any(not isinstance(v.get(f), str) or not v[f].strip() for f in VORSCHLAG_FELDER)):
            raise WorkerFehler("Ablage: vorschlag braucht %s als nichtleere Texte"
                               % ", ".join(VORSCHLAG_FELDER))
    return wert


def _hat_ideen_tabelle(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ideen_vorschlaege'"
                      ).fetchone() is not None


def vorschlaege_lesen(status):
    """W12 E1: Vorschlaege eines Zustands, aelteste zuerst; Lesen legt nichts an.

    Eine Ablage ohne Tabelle `ideen_vorschlaege` liefert in JEDER Version leer; die
    Tabelle entsteht erst beim naechsten Schreiben (E13). Das Ergebnis ist damit
    "keine Vorschlaege", nie ein Fehler - anders als beim Entscheiden, das laut endet.
    """
    if status not in STATUS:
        raise WorkerFehler("Ablage: unbekannter Vorschlags-Status %r" % (status,))
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return []
    with _verbindung() as db:
        if not _hat_ideen_tabelle(db):
            return []
        return [dict(row) for row in db.execute(
            "SELECT * FROM ideen_vorschlaege WHERE status=? ORDER BY id", (status,))]


def vorschlag_entscheiden(id, neu, ticket_nr=None):
    """W12 E1: genau die drei erlaubten Uebergaenge, je ein einziges UPDATE mit Status-Vergleich.

    Der Wechsel gilt nur bei genau einer geaenderten Zeile; ein anderer oder
    gleichzeitiger Uebergang endet laut. `angenommen` braucht die Ticket-Nummer.
    Eine Ablage ohne die Vorschlags-Zeile (auch ohne Tabelle, E13) endet laut als
    "Vorschlag unbekannt"; es wird nie still ein Vorschlag angelegt.
    """
    if neu not in STATUS:
        raise WorkerFehler("Ablage: unbekannter Vorschlags-Status %r" % (neu,))
    if neu == "angenommen":
        if type(ticket_nr) is not int or ticket_nr <= 0:
            raise WorkerFehler("Ablage: 'angenommen' braucht eine positive Ticket-Nummer")
    elif ticket_nr is not None:
        raise WorkerFehler("Ablage: Ticket-Nummer nur beim Uebergang nach 'angenommen'")
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        raise WorkerFehler("Ablage: kein Vorschlag %s (keine Ablage)" % (id,))
    with _verbindung(schreiben=True) as db:
        zeile = db.execute("SELECT status FROM ideen_vorschlaege WHERE id=?", (id,)).fetchone()
        if zeile is None:
            raise WorkerFehler("Ablage: kein Vorschlag %s (unbekannt)" % (id,))
        alt = zeile["status"]
        if (alt, neu) not in UEBERGAENGE:
            raise WorkerFehler("Ablage: Vorschlag %s darf nicht von %r nach %r" % (id, alt, neu))
        treffer = db.execute("""UPDATE ideen_vorschlaege SET status=?, ticket_nr=?, entschieden_am=?
            WHERE id=? AND status=?""",
                             (neu, ticket_nr, utc_text(datetime.now(timezone.utc)), id, alt)).rowcount
        if treffer != 1:
            raise WorkerFehler("Ablage: Vorschlag %s gleichzeitig von %r weggewechselt" % (id, alt))


def start_schreiben(routine, *, gestartet=None, kennung=None):
    """T5: Start-Marke eines Worker-Laufs (Routine, Startzeit UTC, Lauf-Kennung); gibt die Kennung zurück.

    Entsteht am Anfang des Laufs, nicht an dessen Ende wie die Zeile in `laeufe`; so kann die Tafel
    einen Langläufer von einem ausgebliebenen Lauf unterscheiden.
    """
    start = utc_text(datetime.now(timezone.utc) if gestartet is None else gestartet)
    kennung = uuid.uuid4().hex[:12] if kennung is None else str(kennung)
    with _verbindung(schreiben=True) as db:
        db.execute("INSERT INTO starts (routine,gestartet,kennung) VALUES (?,?,?)", (routine, start, kennung))
    return kennung


def marke_lesen():
    """#3028 W2: `bis_utc` der Marken-Zeile mit der höchsten `lauf_id`, sonst None; nur lesend."""
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return None
    with _verbindung() as db:
        if not _hat_tabelle(db, "schlange_marke"):
            return None
        zeile = db.execute("SELECT bis_utc FROM schlange_marke ORDER BY lauf_id DESC LIMIT 1").fetchone()
        return None if zeile is None else zeile["bis_utc"]


def aeltester_start(routine, vor=None, eigenen_ausnehmen=False):
    """#3028 W2: kleinstes `gestartet` der Routine aus `starts` und `laeufe` (UTC-Text), None ohne Eintrag.

    Mit `vor` zählen nur Starts davor (strikt früher). Mit `eigenen_ausnehmen` zählt die neueste Start-Marke
    nicht mit, wenn kein Lauf der Routine danach geendet hat: das ist die Marke des eigenen laufenden Laufs
    (der Starter schreibt sie vor dem Skript; ein früherer, beendeter Lauf hat eine `laeufe`-Zeile danach).
    """
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return None
    grenze = None if vor is None else datetime.fromisoformat(utc_text(vor))
    with _verbindung() as db:
        kandidaten, starts, enden = [], [], []
        for tabelle in ("starts", "laeufe"):
            if _hat_tabelle(db, tabelle):
                zeilen = [r["gestartet"] for r in db.execute(
                    "SELECT gestartet FROM %s WHERE routine=? AND gestartet IS NOT NULL" % tabelle, (routine,))]
                kandidaten += zeilen
                if tabelle == "starts":
                    starts = zeilen
                else:
                    enden = [r["beendet"] for r in db.execute(
                        "SELECT beendet FROM laeufe WHERE routine=?", (routine,))]
    gueltig = [(datetime.fromisoformat(k), k) for k in kandidaten]
    if eigenen_ausnehmen and starts:
        neueste = max(datetime.fromisoformat(k) for k in starts)
        if not any(e is not None and datetime.fromisoformat(e) >= neueste for e in enden):
            gueltig = [g for g in gueltig if not (g[0] == neueste and g[1] in starts)]
    if grenze is not None:
        gueltig = [g for g in gueltig if g[0] < grenze]
    return min(gueltig)[1] if gueltig else None


def fall_erledigt(routine, fall, *, db=None):
    """Schließt genau diesen offenen Fall atomar; unbekannt oder schon zu: WorkerFehler."""
    schluessel = json.dumps(fall_schluessel(fall), ensure_ascii=False)
    if db is not None:
        treffer = db.execute("UPDATE faelle SET offen=0 WHERE routine=? AND schluessel=? AND offen=1",
                            (routine, schluessel)).rowcount
        if treffer != 1:
            raise WorkerFehler(f"Kein offener Fall {schluessel} bei Routine {routine!r}")
        return
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        raise WorkerFehler(f"Kein offener Fall {schluessel} bei Routine {routine!r}")
    with _verbindung(schreiben=True) as db:
        fall_erledigt(routine, fall, db=db)


def faelle_lesen(routine):
    """#3028: alle Fälle plus letzte Ablagezeit, auch geschlossene; nur lesend.

    abgelegt_utc sichert ältere Ende-Texte ohne beendet_abgelegt_utc ab:
    lieber auf eine weitere Wache warten als vor Sichtbarkeit schließen.
    """
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return []
    with _verbindung() as db:
        return [dict(row) for row in db.execute(
            """SELECT f.schluessel,f.text,f.offen,l.beendet AS abgelegt_utc
               FROM faelle f JOIN laeufe l ON l.id=f.zuletzt_lauf_id
               WHERE f.routine=? ORDER BY f.schluessel""", (routine,))]


def berichte(routine):
    """Drop-in für die frühere Kommentarliste; älteste zuerst, nur Berichte."""
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return []
    with _verbindung() as db:
        return [dict(row) for row in db.execute(
            "SELECT body, beendet AS created_at FROM laeufe WHERE routine=? AND art='bericht' ORDER BY id",
            (routine,))]


def lage_lesen():
    """Ein konsistenter Lese-Schnappschuss: letzte Läufe, offene Fälle mit Beginn und Start-Marken."""
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return {"laeufe": [], "faelle": []}
    with _verbindung() as db:
        db.execute("BEGIN")
        laeufe = [dict(row) for row in db.execute("""SELECT * FROM laeufe
            WHERE id IN (SELECT MAX(id) FROM laeufe GROUP BY routine) ORDER BY routine""")]
        for lauf in laeufe:
            lauf.setdefault("eingeschraenkt", "[]")  # S4: Version 1 bleibt nur lesend.
        faelle = [dict(row) for row in db.execute("""SELECT f.*, l.gestartet AS seit
            FROM faelle f JOIN laeufe l ON l.id=f.erstmals_lauf_id
            WHERE f.offen=1 ORDER BY f.routine, f.schluessel""")]
        # Ältere Ablage ohne Tabelle `starts`: kein Fehler, aber sichtbar (starts_tabelle False).
        tabelle = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='starts'").fetchone()
        starts = [] if tabelle is None else [dict(row) for row in db.execute(
            "SELECT routine, gestartet, kennung FROM starts ORDER BY id")]
        return {"laeufe": laeufe, "faelle": faelle, "starts": starts,
                "starts_tabelle": tabelle is not None}


def workflow_pruefung_lesen(workflow):
    """Gespeicherte Termin-Zustände eines externen Workflows, ältester Termin zuerst. Nur lesend, ohne Anlage.

    Fehlt Datei oder Tabelle, ist noch nichts bewertet worden: leere Liste (kein Fehler).
    """
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return []
    with _verbindung() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='runner_workflow_pruefung'").fetchone() is None:
            return []
        return [dict(r) for r in db.execute(
            "SELECT * FROM runner_workflow_pruefung WHERE workflow=? ORDER BY termin", (workflow,))]


def fruehere_fehler(seit_utc):
    """Fehlerläufe mit Start ab `seit_utc` (einschließlich), die nicht der jüngste Lauf ihrer Routine sind.

    Je Zeile zusätzlich Art und Start des jüngsten Laufs aus derselben Abfrage; je Routine
    älteste zuerst. Nur lesend.
    """
    seit = datetime.fromisoformat(utc_text(seit_utc))
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return []
    with _verbindung() as db:
        zeilen = [dict(row) for row in db.execute("""SELECT f.routine, f.gestartet, f.body,
            j.art AS juengste_art, j.gestartet AS juengster_start
            FROM laeufe f JOIN laeufe j
              ON j.id=(SELECT MAX(id) FROM laeufe WHERE routine=f.routine)
            WHERE f.art='fehler' AND f.id<>j.id ORDER BY f.routine, f.id""")]
    # Zeitvergleich in Python: eine unlesbare Zeit bricht laut ab, statt in SQL still herauszufallen.
    return [z for z in zeilen if datetime.fromisoformat(utc_text(z["gestartet"])) >= seit]
