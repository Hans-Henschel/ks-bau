"""W11-E1: Maschinenweites Worker-Gedächtnis, ohne Ticket oder Ersatzort.

Nur pfad()/ordner() der JSON-Ablage werden benutzt. SQLite-Fehler bleiben laut.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import uuid

import ablage_zustand
import tor_metrik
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
            # #5115 E4: Zuordnung Start-Marke -> Ablage-Zeile (Ergebnis oder benannter Ausfall); additiv ohne
            # Versionssprung, eine Zeile je Kennung. `lauf_id` NULL = offen (Quelle `hand`, `ohne_sperre`).
            db.execute("""CREATE TABLE IF NOT EXISTS lauf_marke(
                kennung TEXT PRIMARY KEY, lauf_id INTEGER, quelle TEXT, ersetzt_lauf_id INTEGER,
                eingetragen TEXT)""")
            # `eingetragen` (UTC-Text): Zeit, zu der der Nachtrag die Ausfall-Zeile schrieb; Melde-Fenster der Ausfall-Zeile
            # (R6-3). Die Tabelle ist aus #5115 und nie gelandet, daher keine Migration.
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
        return [dict(z) for z in db.execute("SELECT * FROM " + tabelle)]  # noqa: S608 - Tabellenname ausschliesslich aus festen lokalen Aufrufern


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
                   vorschlaege=None, beobachtungen=None, schliessen=None, marke_bis=None, kennung=None):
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

    #5115 E4: `kennung` (Start-Marke dieses Laufs) traegt die Zeile in `lauf_marke` ein (Quelle `ergebnis`), in
    DERSELBEN Transaktion. Hat die Kennung schon einen Ausfall-Eintrag (`ausfall`, `ausfall_ungeprueft`,
    `ueber_frist`, `abgelehnt`), gewinnt das echte Ergebnis: `ersetzt_lauf_id` = die Ausfall-Zeile, an deren Text
    " · überholt durch Lauf <id>" haengt; keine Zeile wird geloescht. Ein zweites Ergebnis zur selben Kennung laesst
    den ersten Eintrag stehen.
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
        for zu_schliessen in schliessen:    # nicht `kennung`: das ist der Parameter fuer _ergebnis_zuordnen
            schluessel = json.dumps(fall_schluessel({"kennung": zu_schliessen}), ensure_ascii=False)
            zeile = db.execute("SELECT offen FROM faelle WHERE routine=? AND schluessel=?",
                               (routine, schluessel)).fetchone()
            if zeile is None:
                db.execute("UPDATE laeufe SET body = body || ? WHERE id=?", (
                    "\nHinweis: schliessen-Schlüssel %s unbekannt, nichts geschlossen" % zu_schliessen, lauf_id))
            elif zeile["offen"] == 1:
                fall_erledigt(routine, {"kennung": zu_schliessen}, db=db)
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
        if kennung is not None:
            _ergebnis_zuordnen(db, str(kennung), lauf_id)
        return lauf_id


# Quellen von `lauf_marke`, die ein echtes Ergebnis ersetzt (Ausfall-Eintraege und offene Marken).
# `alt:e2` = von E2 eingetragener Alt-Ausfall: kommt spaeter doch ein echtes Ergebnis, ersetzt es ihn (ohne Loeschung).
_ERSETZBAR = ("ausfall", "ausfall_ungeprueft", "ueber_frist", "abgelehnt", "alt:e2")


def _ergebnis_zuordnen(db, kennung, lauf_id):
    """E4 (c)/(g): in der Transaktion des Ergebnisses `lauf_marke` zur Kennung setzen oder den Ausfall ersetzen."""
    alt = db.execute("SELECT lauf_id, quelle FROM lauf_marke WHERE kennung=?", (kennung,)).fetchone()
    if alt is None:
        db.execute("INSERT INTO lauf_marke(kennung, lauf_id, quelle, ersetzt_lauf_id) VALUES (?,?,'ergebnis',NULL)",
                   (kennung, lauf_id))
        return
    if alt["lauf_id"] is not None and alt["quelle"] not in _ERSETZBAR:
        return      # schon ein Ergebnis oder eine Zuordnung zu dieser Kennung: der erste Eintrag bleibt
    # `eingetragen` auf NULL: das echte Ergebnis wird in `fruehere_fehler()` nach seiner eigenen Zeit (`gestartet`)
    # gewertet, nicht nach der (alten) Eintragszeit des ersetzten Ausfalls (R7).
    db.execute("UPDATE lauf_marke SET lauf_id=?, quelle='ergebnis', ersetzt_lauf_id=?, eingetragen=NULL WHERE kennung=?",
               (lauf_id, alt["lauf_id"], kennung))
    if alt["lauf_id"] is not None:
        db.execute("UPDATE laeufe SET body = body || ? WHERE id=? AND art='fehler' AND body LIKE 'AUSFALL · %'",
                   (" · überholt durch Lauf %d" % lauf_id, alt["lauf_id"]))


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

    Der Commit wird ueber `ticket_sitzung._gh` aufgeloest (Zeitpunkt = Commit-Datum, UTC): erst im Ticket-Repo,
    dann im Repo des laufenden Skripts (`{owner}/{repo}`). Nur "No commit found" fuehrt zum zweiten Repo;
    jeder andere Fehler und ein in beiden unbekannter Commit sind laut und schreiben nichts."""
    import ticket_sitzung as ts
    if not isinstance(test, str) or not test.strip() or not isinstance(commit, str) or not commit.strip():
        raise WorkerFehler("fall-fix: Test und Commit angeben")
    for repo in (ts.TICKET_REPO, "{owner}/{repo}"):
        try:
            text = ts._gh("api", "repos/%s/commits/%s" % (repo, commit))
            break
        except SystemExit as exc:
            # Wortlaut von `gh` bei HTTP 422 (gemessen am echten Ticket-Repo); 404/Netz/Anmeldung bleiben laut.
            if repo == ts.TICKET_REPO and "No commit found for SHA" in str(exc.code):
                continue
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


def neue_kennung():
    """Kennung eines Starts (12 Hex-Zeichen); der ausfuehrende Prozess erzeugt sie VOR der Marke (#5115 E4 a)."""
    return uuid.uuid4().hex[:12]


def start_schreiben(routine, *, gestartet=None, kennung=None, quelle=None):
    """T5: Start-Marke eines Worker-Laufs (Routine, Startzeit UTC, Lauf-Kennung); gibt die Kennung zurück.

    Entsteht am Anfang des Laufs, nicht an dessen Ende wie die Zeile in `laeufe`; so kann die Tafel
    einen Langläufer von einem ausgebliebenen Lauf unterscheiden.

    #5115 E4: `quelle` ('hand') legt in DERSELBEN Transaktion die offene Zuordnung `lauf_marke(K, NULL, quelle)` an
    (Hand-Marke ohne eigene Kennung); ohne `quelle` entsteht kein Eintrag, den setzt erst das Ergebnis oder der Nachtrag.
    """
    start = utc_text(datetime.now(timezone.utc) if gestartet is None else gestartet)
    kennung = neue_kennung() if kennung is None else str(kennung)
    with _verbindung(schreiben=True) as db:
        db.execute("INSERT INTO starts (routine,gestartet,kennung) VALUES (?,?,?)", (routine, start, kennung))
        if quelle is not None:
            db.execute("INSERT OR IGNORE INTO lauf_marke(kennung, lauf_id, quelle) VALUES (?,NULL,?)",
                       (kennung, quelle))
    return kennung


def marke_offen_vermerken(kennung, quelle):
    """E4 (b): offene Zuordnung `lauf_marke(K, NULL, quelle)` (z. B. `ohne_sperre`); ein vorhandener Eintrag bleibt."""
    with _verbindung(schreiben=True) as db:
        db.execute("INSERT OR IGNORE INTO lauf_marke(kennung, lauf_id, quelle) VALUES (?,NULL,?)",
                   (str(kennung), quelle))


def lauf_id_zu_kennung(kennung):
    """E4 (c): die Ablage-Zeile (`lauf_id`), die `lauf_marke` zur Kennung führt; None ohne Eintrag oder offen. Nur lesend."""
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return None
    with _verbindung() as db:
        if not _hat_tabelle(db, "lauf_marke"):
            return None
        zeile = db.execute("SELECT lauf_id FROM lauf_marke WHERE kennung=?", (str(kennung),)).fetchone()
        return None if zeile is None else zeile["lauf_id"]


HAND_FENSTER_H = 24     # = worker_tafel.FENSTER_H: so lange steht der Ausfall einer Hand-Marke im Melde-Fenster (Plan E4 c)


def offene_hand_kennung(routine, jetzt=None):
    """E4 (c): Kennung der jüngsten offenen Hand-Marke der Routine (`lauf_marke.quelle='hand'`, `lauf_id` NULL), sonst None.

    Eine Hand-Marke nimmt ein spaeteres Ergebnis ohne `--kennung` nur an, wenn ihr `gestartet` hoechstens
    `HAND_FENSTER_H` vor `jetzt` liegt, gleich ob noch offen oder schon vom Nachtrag als Ausfall ausgewiesen; eine
    aeltere Marke wird nicht rueckwirkend zugeordnet oder "ueberholt" (das Ergebnis wird ein eigener Lauf)."""
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return None
    jetzt = datetime.fromisoformat(utc_text(datetime.now(timezone.utc) if jetzt is None else jetzt))
    grenze = jetzt - timedelta(hours=HAND_FENSTER_H)
    with _verbindung() as db:
        if not _hat_tabelle(db, "lauf_marke") or not _hat_tabelle(db, "starts"):
            return None
        # Offen (`hand`, `lauf_id` NULL) oder vom Nachtrag schon als Hand-Marke ausgewiesen: Quelle `ausfall_ungeprueft`
        # UND Ausfall-Zeile mit dem Zustand "hand-marke, ergebnis ausgeblieben" (nur Hand-Marken tragen ihn; die Zeile
        # nennt ausserdem die eigene Kennung, `body LIKE '% · Marke <K>'` verhindert Verwechslung mit anderen Starts).
        zeile = db.execute("""SELECT s.kennung, s.gestartet, m.quelle FROM starts s JOIN lauf_marke m ON m.kennung=s.kennung
            LEFT JOIN laeufe a ON a.id=m.lauf_id
            WHERE s.routine=? AND ((m.quelle='hand' AND m.lauf_id IS NULL)
               OR (m.quelle='ausfall_ungeprueft' AND a.art='fehler'
                   AND instr(a.body, 'AUSFALL · ' || ? || ' · hand-marke, ergebnis ausgeblieben · Marke ' || s.kennung) = 1))
            ORDER BY s.gestartet DESC, s.id DESC""", (routine, routine)).fetchall()
        for z in zeile:
            if datetime.fromisoformat(utc_text(z["gestartet"])) >= grenze:
                return z["kennung"]
        return None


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
                    "SELECT gestartet FROM %s WHERE routine=? AND gestartet IS NOT NULL" % tabelle, (routine,))]  # noqa: S608 - Tabellenname aus festem Tupel starts/laeufe, routine parametrisiert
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
        # E4 (f): jüngster Lauf je Routine nach `gestartet` (bei Gleichstand höchste id), nicht nach `MAX(id)`: ein
        # nachgetragener Ausfall eines älteren Starts hat eine höhere id als ein neuerer Erfolg.
        # Ein ueberholter Ausfall (`lauf_marke.ersetzt_lauf_id`) ist kein Lauf mehr: das Ergebnis seiner Kennung gewinnt,
        # auch wenn dessen `gestartet` (Vordergrund-Zeitpunkt) vor der Markenzeit der Ausfall-Zeile liegt.
        # Ein abgelehnter Doppelstart (`lauf_marke.quelle='abgelehnt'`) ist kein Lauf der Routine und verdraengt keinen.
        # Eine einzige Fenster-Abfrage statt korrelierter Unterabfragen je Zeile (gemessen: 1500 Laeufe 8,4 s -> siehe Bericht);
        # die `IN`-Teilabfragen werden einmal aufgebaut, brauchen keinen Index.
        ausschluss = ("WHERE l.id NOT IN (SELECT ersetzt_lauf_id FROM lauf_marke WHERE ersetzt_lauf_id IS NOT NULL) "
                      "AND l.id NOT IN (SELECT lauf_id FROM lauf_marke WHERE quelle='abgelehnt' AND lauf_id IS NOT NULL)"
                      if _hat_tabelle(db, "lauf_marke") else "")
        laeufe = [dict(row) for row in db.execute("""SELECT * FROM (
            SELECT l.*, ROW_NUMBER() OVER (PARTITION BY l.routine ORDER BY l.gestartet DESC, l.id DESC) AS _rang
            FROM laeufe l %s) WHERE _rang=1 ORDER BY routine""" % ausschluss)]  # noqa: S608 - nur feste SQL-Bausteine (ausschluss), kein Wert von aussen
        for lauf in laeufe:
            del lauf["_rang"]
            lauf.setdefault("eingeschraenkt", "[]")  # S4: Version 1 bleibt nur lesend.
        faelle = [dict(row) for row in db.execute("""SELECT f.*, l.gestartet AS seit
            FROM faelle f JOIN laeufe l ON l.id=f.erstmals_lauf_id
            WHERE f.offen=1 ORDER BY f.routine, f.schluessel""")]
        # Ältere Ablage ohne Tabelle `starts`: kein Fehler, aber sichtbar (starts_tabelle False).
        tabelle = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='starts'").fetchone()
        # E4 (f): die Marke eines abgelehnten Doppelstarts ist kein Start der Routine (sonst "laeuft", spaeter "kein Ergebnis").
        ohne_abgelehnt = (" WHERE kennung NOT IN (SELECT kennung FROM lauf_marke WHERE quelle='abgelehnt')"
                          if _hat_tabelle(db, "lauf_marke") else "")
        # R6-5: `zugeordnet` = die Marke traegt in `lauf_marke` eine `lauf_id` (Ergebnis, Ausfall oder E2-Zuordnung):
        # die Tafel nimmt sie als erledigt, auch wenn `beendet` der zugeordneten Zeile (E2-Schaetzung) vor der Marke liegt.
        # Ohne Tabelle `lauf_marke` (aeltere Ablage) bleibt es bei False.
        starts = [] if tabelle is None else [dict(row) for row in db.execute(
            "SELECT routine, gestartet, kennung FROM starts%s ORDER BY id" % ohne_abgelehnt)]  # noqa: S608 - nur fester SQL-Baustein (ohne_abgelehnt), kein Wert von aussen
        zugeordnet = ([z["kennung"] for z in db.execute("SELECT kennung FROM lauf_marke WHERE lauf_id IS NOT NULL")]
                      if _hat_tabelle(db, "lauf_marke") else [])
        return {"laeufe": laeufe, "faelle": faelle, "starts": starts,
                "starts_tabelle": tabelle is not None, "zugeordnet": zugeordnet}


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
        # E4 (f)/(f2): jüngster Lauf nach `gestartet`; überholte Ausfälle (`ersetzt_lauf_id`) und Alt-Zeilen aus E2
        # (Quelle `alt:e2…`) sind keine früheren Fehler. Ohne Tabelle `lauf_marke` (ältere Ablage) entfallen die Filter.
        # Eine Fenster-Abfrage statt korrelierter Unterabfragen je Zeile (kein Index noetig, gemessen siehe Bericht).
        # Dieselbe Rangfolge wie `lage_lesen()`: ueberholte Ausfaelle und `abgelehnt`-Zeilen zaehlen nicht als jueng-
        # ster Lauf; die `abgelehnt`-Zeile selbst bleibt hier ein frueherer Fehler, auch ohne anderen Lauf der Routine
        # (LEFT JOIN: dann sind `juengste_art`/`juengster_start` leer).
        filter_sql, ausschluss = "", ""
        if _hat_tabelle(db, "lauf_marke"):
            ueberholt = "SELECT ersetzt_lauf_id FROM lauf_marke WHERE ersetzt_lauf_id IS NOT NULL"
            ausschluss = ("WHERE id NOT IN (%s) AND id NOT IN "  # noqa: S608 - nur fester SQL-Baustein (ueberholt), kein Wert von aussen
                          "(SELECT lauf_id FROM lauf_marke WHERE quelle='abgelehnt' AND lauf_id IS NOT NULL)" % ueberholt)
            filter_sql = (" AND f.id NOT IN (%s) AND f.id NOT IN "  # noqa: S608 - nur fester SQL-Baustein (ueberholt), kein Wert von aussen
                          "(SELECT lauf_id FROM lauf_marke WHERE lauf_id IS NOT NULL AND quelle LIKE 'alt:e2%%')" % ueberholt)
        # R6-3: Fenster einer Ausfall-Zeile nach `lauf_marke.eingetragen` (Eintragszeit), nicht nach der Markenzeit in
        # `gestartet`; sonst faellt ein spaet nachgetragener Ausfall sofort aus dem Fenster. Andere Zeilen: `gestartet`.
        eingetragen = ("(SELECT m.eingetragen FROM lauf_marke m WHERE m.lauf_id=f.id AND m.eingetragen IS NOT NULL "
                       "LIMIT 1)" if _hat_tabelle(db, "lauf_marke") else "NULL")
        zeilen = [dict(row) for row in db.execute("""WITH k AS (SELECT id, routine, art, gestartet,
              ROW_NUMBER() OVER (PARTITION BY routine ORDER BY gestartet DESC, id DESC) AS rang
              FROM laeufe %s)
            SELECT f.routine, f.gestartet, f.body, j.art AS juengste_art, j.gestartet AS juengster_start,
              %s AS eingetragen
            FROM laeufe f LEFT JOIN k j ON j.rang=1 AND j.routine IS f.routine
            WHERE f.art='fehler' AND f.id IS NOT j.id""" % (ausschluss, eingetragen)  # noqa: S608 - nur feste SQL-Bausteine (ausschluss, eingetragen), kein Wert von aussen
            + filter_sql + " ORDER BY f.routine, f.id")]
    # Zeitvergleich in Python: eine unlesbare Zeit bricht laut ab, statt in SQL still herauszufallen.
    gefiltert = [z for z in zeilen
                 if datetime.fromisoformat(utc_text(z["eingetragen"] or z["gestartet"])) >= seit]
    for z in gefiltert:
        del z["eingetragen"]
    return gefiltert


# --------------------------------------------------------------------------- #
# #5115 E4: Jeder Start bekommt ein Ergebnis. Eine Regel: nach Ablauf der Lauf-Frist bekommt jede Start-Marke ohne
# Ergebnis genau eine Zeile mit benanntem Zustand; ein spaeter eintreffendes echtes Ergebnis ersetzt sie (ohne Loeschen).
# --------------------------------------------------------------------------- #
SPERREN_ORDNER = "worker_start_sperren"
MARKEN_SPERRE_PRAEFIX = "ks_worker_marke"
SPERRE_PRAEFIX = "ks_worker"        # ks_worker_nachtrag.lock
HINWEIS_WARTET_AUF_E2 = "Nachtrag wartet auf E2"

# 120 s · Quelle: Marke (Eltern-Weg) und Log-Name (`<routine>_<lokale Zeit>.log`) entstehen im selben Start-Aufruf,
# wenige Sekunden auseinander (Log-Name nach der Marke, Popen danach). Konsequenz: nur der Log-Hinweis im
# Ausfall-Text haengt daran; ein Treffer ausserhalb bleibt aus dem Text, am Urteil "kind tot" aendert sich nichts.
LOG_ZUORDNUNG_S = 120


def sperre_nehmen(name, praefix=SPERRE_PRAEFIX):
    """(OS-Handle-Sperre oder None, Grund) `<praefix>_<name>.lock` im Ordner `worker_start_sperren` der Ablage.

    Grund wie `tor_metrik._sperre_erwerben_mit_grund`: erworben · belegt · gestoert. Ordner nicht anlegbar: gestoert.
    """
    try:
        ordner = Path(ablage_zustand.pfad(SPERREN_ORDNER))
        ordner.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None, tor_metrik.SPERRE_GESTOERT
    return tor_metrik._sperre_erwerben_mit_grund(str(ordner), name, praefix)


def lauf_frist_min():
    """`lauf_frist_min` aus dem gemeinsamen Zeitplan (`docs/worker/zeitplan.json`); fehlt/ungueltig: lauter Fehler."""
    import worker_tafel
    try:
        plan = json.loads(Path(worker_tafel.zeitplan_pfad()).read_text(encoding="utf-8"))
        frist = plan["lauf_frist_min"]
    except (OSError, ValueError, KeyError, TypeError, WorkerFehler) as exc:
        raise WorkerFehler("Nachtrag: lauf_frist_min nicht lesbar: %s" % exc) from exc
    if type(frist) is not int or frist <= 0:
        raise WorkerFehler("Nachtrag: lauf_frist_min muss eine positive Ganzzahl sein")
    return frist


def ausfall_text(routine, zustand, kennung, log=None):
    """Text der Ausfall-Zeile: `AUSFALL · <routine> · <zustand> · Marke <K>` (optional ` · Log <name>`)."""
    text = "AUSFALL · %s · %s · Marke %s" % (routine, zustand, kennung)
    return text if not log else text + " · Log %s" % log


def _marke_start(db, kennung, routine=None):
    zeile = db.execute("SELECT routine, gestartet FROM starts WHERE kennung=? ORDER BY id LIMIT 1",
                       (kennung,)).fetchone()
    return (routine, None) if zeile is None else (routine or zeile["routine"], zeile["gestartet"])


def _ausfall_in(db, kennung, routine, zustand, quelle, *, gestartet=None, log=None, jetzt=None):
    """Ausfall-Zeile + `lauf_marke` in der laufenden Transaktion; None, wenn die Kennung schon eine Zeile hat."""
    alt = db.execute("SELECT lauf_id FROM lauf_marke WHERE kennung=?", (kennung,)).fetchone()
    if alt is not None and alt["lauf_id"] is not None:
        return None
    routine, marke = _marke_start(db, kennung, routine)
    jetzt = datetime.now(timezone.utc) if jetzt is None else jetzt
    start = utc_text(gestartet) if gestartet is not None else (marke or utc_text(jetzt))
    # `beendet` = Zeit der Marke, nicht jetzt: ein nachgetragener Ausfall eines aelteren Starts darf einen laufenden
    # NEUEREN Start derselben Routine nicht als beendet erscheinen lassen (Tafel und Rueckfall vergleichen `beendet`
    # mit der juengsten Marke). Das echte Ende des Laufs ist unbekannt.
    lauf_id = db.execute("""INSERT INTO laeufe
        (routine,lauf_datum,gestartet,beendet,art,exit_code,modell,handlung,body,eingeschraenkt)
        VALUES (?,?,?,?, 'fehler', 1, 'ohne Starter', 1, ?, '[]')""",
                         (routine, start[:10], start, start,
                          ausfall_text(routine, zustand, kennung, log))).lastrowid
    db.execute("""INSERT INTO lauf_marke(kennung, lauf_id, quelle, eingetragen) VALUES (?,?,?,?)
        ON CONFLICT(kennung) DO UPDATE SET lauf_id=excluded.lauf_id, quelle=excluded.quelle,
            eingetragen=excluded.eingetragen""",
               (kennung, lauf_id, quelle, utc_text(jetzt)))
    return lauf_id


def ausfall_schreiben(kennung, routine, zustand, quelle, *, gestartet=None, log=None, jetzt=None):
    """Genau eine `fehler`-Zeile `AUSFALL · <routine> · <zustand> · Marke <K>` und `lauf_marke(K, id, quelle)`.

    `gestartet` = `beendet` = Zeit der Marke (aus `starts`, sonst jetzt). Hat die Kennung schon eine Zeile
    (Ergebnis oder Ausfall), schreibt es nichts und gibt None zurueck: wiederholte Aufrufe sind folgenlos.
    """
    with _verbindung(schreiben=True) as db:
        return _ausfall_in(db, str(kennung), routine, zustand, quelle, gestartet=gestartet, log=log, jetzt=jetzt)


def _e2_repariert(db):
    if not _hat_tabelle(db, "reparatur_stand"):
        return False
    zeile = db.execute("SELECT status FROM reparatur_stand WHERE schluessel='e2'").fetchone()
    return zeile is not None and zeile["status"] == "repariert"


def _kandidaten(db, grenze):
    """Marken aller Routinen, aelter als `grenze`, ohne Zeile (`lauf_id`) oder mit Quelle `ueber_frist`."""
    if not _hat_tabelle(db, "starts"):
        return []
    if _hat_tabelle(db, "lauf_marke"):
        sql = ("SELECT s.kennung, s.routine, s.gestartet, m.lauf_id, m.quelle FROM starts s "
               "LEFT JOIN lauf_marke m ON m.kennung=s.kennung "
               "WHERE (m.kennung IS NULL OR m.lauf_id IS NULL OR m.quelle='ueber_frist') ORDER BY s.gestartet, s.id")
    else:
        sql = ("SELECT s.kennung, s.routine, s.gestartet, NULL AS lauf_id, NULL AS quelle FROM starts s "
               "ORDER BY s.gestartet, s.id")
    gesehen, ergebnis = set(), []
    for z in db.execute(sql):
        if z["kennung"] in gesehen:
            continue
        gesehen.add(z["kennung"])
        if datetime.fromisoformat(utc_text(z["gestartet"])) < grenze:
            ergebnis.append(dict(z))
    return ergebnis


def _log_hinweis(routine, kennung, gestartet):
    """Name des Lauf-Logs zur Marke (abgekoppelte Laeufe), sonst None. Nur ein Hinweis im Ausfall-Text."""
    import worker_start
    try:
        return worker_start.log_zu_kennung(routine, kennung, gestartet, LOG_ZUORDNUNG_S)
    except OSError:
        return None


class _E2Zu(Exception):
    """In der Schreib-Transaktion steht `reparatur_stand.e2` nicht (mehr) auf `repariert` (z. B. ein `--zurueck` dazwischen)."""


def _nachtragen_eine(kand, jetzt):
    """Eine Marke nach der Regel behandeln; Rueckgabe = Meldezeile oder None (nichts geschrieben).

    Wirft `_E2Zu`, wenn E2 in der Schreib-Transaktion nicht `repariert` ist (Plan E4 d, Audit R5)."""
    kennung, routine, gestartet = kand["kennung"], kand["routine"], kand["gestartet"]
    vorher = kand["quelle"]
    schloss = None
    try:
        if vorher == "hand":
            zustand, quelle = "hand-marke, ergebnis ausgeblieben", "ausfall_ungeprueft"
        elif vorher == "ohne_sperre":
            zustand, quelle = "nachweis gestoert, ergebnis ausgeblieben", "ausfall_ungeprueft"
        else:
            # `belegt` an der Markensperre dieses Starts beweist allein, dass genau dieser Lauf lebt.
            schloss, grund = sperre_nehmen(kennung, MARKEN_SPERRE_PRAEFIX)
            if grund == tor_metrik.SPERRE_BELEGT:
                if vorher == "ueber_frist":
                    return None
                zustand, quelle = "laeuft noch ueber frist", "ueber_frist"
            elif grund == tor_metrik.SPERRE_GESTOERT:
                if vorher == "ueber_frist":
                    return None
                zustand, quelle = "nachweis gestoert, ergebnis ausgeblieben", "ausfall_ungeprueft"
            else:
                zustand, quelle = "kind tot", "ausfall"
        log = _log_hinweis(routine, kennung, gestartet) if zustand == "kind tot" else None
        with _verbindung(schreiben=True) as db:
            if not _e2_repariert(db):
                raise _E2Zu()
            if vorher == "ueber_frist":
                # Nachpruefung unter BEGIN IMMEDIATE: noch dieselbe offene Ueber-Frist-Zeile?
                zeile = db.execute("SELECT lauf_id, quelle FROM lauf_marke WHERE kennung=?", (kennung,)).fetchone()
                if zeile is None or zeile["quelle"] != "ueber_frist":
                    return None
                db.execute("UPDATE laeufe SET body = body || ? WHERE id=?",
                           (" · danach: kind tot %s" % utc_text(jetzt), zeile["lauf_id"]))
                db.execute("UPDATE lauf_marke SET quelle='ausfall' WHERE kennung=?", (kennung,))
                lauf_id = zeile["lauf_id"]
            else:
                lauf_id = _ausfall_in(db, kennung, routine, zustand, quelle, log=log, jetzt=jetzt)
                if lauf_id is None:
                    return None
        return "AUSFALL nachgetragen · %s · %s · Marke %s · Zeile %d" % (routine, zustand, kennung, lauf_id)
    finally:
        tor_metrik._sperre_freigeben(schloss)


def ausfaelle_nachtragen(*, jetzt=None, frist_min=None):
    """E4 (d): fuer jede Marke ohne Ergebnis nach Ablauf der Lauf-Frist genau eine Ausfall-Zeile; Rueckgabe = Meldezeilen.

    Offen sind Marken aller Routinen, aelter als `lauf_frist_min` (Mindestalter, keine Stoppuhr), ohne `lauf_marke`
    mit `lauf_id` oder mit Quelle `ueber_frist`. Zustand je Marke: Markensperre frei = `kind tot`; belegt = `laeuft noch
    ueber frist` (die Zeile wird bei spaeterem Tod um „danach: kind tot“ ergaenzt); gestoert, `ohne_sperre` =
    `nachweis gestoert, ergebnis ausgeblieben` (keine Todes-Behauptung); `hand` = `hand-marke, ergebnis ausgeblieben`.
    Laeuft nur bei `reparatur_stand.e2`='repariert' (sonst Meldung „Nachtrag wartet auf E2“, nichts geschrieben).
    Nachtraege untereinander sperrt `ks_worker_nachtrag.lock` (belegt/gestoert: dieser Durchgang entfaellt).
    """
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return [HINWEIS_WARTET_AUF_E2]
    jetzt = datetime.now(timezone.utc) if jetzt is None else jetzt
    with _verbindung() as db:
        if not _e2_repariert(db):
            return [HINWEIS_WARTET_AUF_E2]
    frist = lauf_frist_min() if frist_min is None else frist_min
    grenze = jetzt - timedelta(minutes=frist)
    with _verbindung() as db:
        if not _kandidaten(db, grenze):
            return []
    schloss, grund = sperre_nehmen("nachtrag")
    if schloss is None:
        return ["Nachtrag übersprungen: Nachtrag-Sperre %s (der laufende Nachtrag oder der nächste Lauf erledigt es)" % grund]
    meldungen = []
    try:
        with _verbindung() as db:
            kandidaten = _kandidaten(db, grenze)       # unter der Sperre neu lesen: ein anderer Nachtrag war evtl. schneller
        for kand in kandidaten:
            try:
                zeile = _nachtragen_eine(kand, jetzt)
            except _E2Zu:
                return meldungen + [HINWEIS_WARTET_AUF_E2]      # ein --zurueck kam nach der Vorab-Pruefung dazwischen
            if zeile:
                meldungen.append(zeile)
    finally:
        tor_metrik._sperre_freigeben(schloss)
    return meldungen
