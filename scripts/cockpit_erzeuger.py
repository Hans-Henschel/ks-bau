"""SYS-COCKPIT-01 W3 E2: isolierte, nur lesende Quellen in atomaren Datei-Hüllen.

Keine utils-Importe: auch ein hängender Bestandsimport bleibt im Quellprozess.
"""
import argparse
import errno
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

# Reine Standardbibliothek-Hilfe, ohne utils/WMI: auch taskkill bleibt unsichtbar.
from start_hilfe import verborgen_kwargs

# V2: 120 s, Plan §2 (BAUCH); beendet nur die betroffene Quelle.
ZEITGRENZE_S = 120
# V3: vier Quellen zugleich, Plan §2 (BAUCH); 15 Quellen brauchen höchstens 480 s (4 Wellen).
PARALLEL = 4
# V9-R1 (Auftrag 3d, BAUCH): drei Wiederholungen, je 0,1 s nach
# PermissionError beim atomaren Ersetzen (Windows-Lesegriff von Glance).
# Höchstens 0,3 s Zusatzwartezeit; danach nur diese Quelle ausgefallen,
# Diagnose auf stderr/index.json, letzte Datei bleibt unbeschädigt.
ERSETZEN_WIEDERHOLUNGEN, ERSETZEN_PAUSE_S = 3, 0.1
# V7/V9: Produktion 8080, Probe über eigenen Schalter; keine Ablage-Umlenkung.
PORT = 8080
QUELLEN = ("wartende", "halte", "wiedervorlagen", "routinen", "tests_quarantaene",
           "tests_ci", "system", "leistung", "graph", "tickets", "vergessen", "modelle", "hooks_skripte", "herzschlag",
           "mutation_trend")
ROOT = Path(__file__).resolve().parents[1]
ISO, TAG = "ISO", "TAG"
ZAHL = (float, int)
ARTEN = ("fehler", "kein_ergebnis", "fall", "bericht", "eingeschraenkt")
# E16 V26: 0,05 s wie pruefer_rotation._Schloss; wartet bis zur Freigabe,
# ohne dessen 5-s-Abbruch (der würde eine Laufzeile verlieren).
SPERR_PAUSE_S = 0.05
# E16 V26: alle 5 s Lebenszeichen auf stderr (BAUCH), niemals Abbruch.
SPERR_MELDUNG_S = 5.0


def nullable(schema):
    return (schema, type(None))


# §4: Pflichtfelder aller Quellen schon ab E2; Listen enthalten Element-Schemata.
SCHEMATA = {
    "wartende": {"anzahl": int, "aelteste_tage": nullable(int), "eintraege": [{
        "nr": int, "titel": str, "frage": str, "stand_notiz": nullable(str), "marken": [str],
        "zuletzt_aktiv": nullable(ISO), "alter_tage": nullable(int), "url": str}]},
    "halte": {"offen_gesamt": int, "handgriffe": [{"nr": int, "text": str, "befehl": str,
        "warum_nur_hans": str, "alter_tage": nullable(int), "url": str}], "protokolle": [{
        "nr": int, "halt": str, "stellung": str, "alter_tage": nullable(int), "frage": str,
        "wahl": str, "rueckholweg": str, "url": str}], "nicht_lesbar": [str]},
    "wiedervorlagen": {"stichtag": TAG, "faellig": int, "gesamt": int,
        "laengste_ueberfaelligkeit_tage": nullable(int),
        "nach_quelle": {"bauplan": int, "ticket": int, "register": int}, "messweg_fehlt": int,
        "parks_nach_quelle": {str: int}, "quellen_gelesen": int, "nach_art": {str: int},
        "eintraege": [{"quelle": str, "id": str, "review": TAG, "tage_ueber": int, "ausloeser": str,
                       "datei": str, "zeile": nullable(int)}]},
    "routinen": {"gesamt_ampel": ("rot", "gelb", "gruen"), "anzahl_routinen": int,
        "handlungsbedarf": [{"art": ARTEN, "text": str}], "ausgeblieben": [str], "verspaetet": [str],
        "laeuft": [str], "offen_chats": [str], "routinen": [{"routine": str, "status": str,
        "letzter_lauf": nullable(str), "art": nullable(str), "exit": nullable(int), "eingeschraenkt": bool}],
        "faelle": [{"routine": str, "text": str, "seit": str}]},
    "tests_quarantaene": {"liste_geaendert": nullable(ISO), "datei_zeilen": [{"pfad": str,
        "grund": str, "wieder_rein_wenn": str}], "test_zeilen": [{"pfad": str, "test": str,
        "grund": str, "wieder_rein_wenn": str, "zustaendig": str, "bis": TAG}]},
    "tests_ci": {"zaehlung": {"success": int, "failure": int, "skipped": int, "sonstige": int},
        "laeufe": [{"zeit": ISO, "ergebnis": str, "titel": str, "url": str}],
        "letzter_aussagekraeftiger": nullable({"zeit": ISO, "ergebnis": str, "titel": str, "url": str})},
    "system": {"cpu_prozent": nullable(ZAHL), "zeit_ueber_90_24h_prozent": nullable(ZAHL),
        "cpu_ohne_zuordnung_prozent": nullable(ZAHL), "zeit_ueber_90_7t_prozent": nullable(ZAHL),
        "freier_ram_gb": nullable(ZAHL), "wartende_starts": nullable(ZAHL), "prometheus_serien": nullable(ZAHL),
        "laufwerke": [{"laufwerk": str, "frei_gb": ZAHL}],
        "prometheus_jobs": [{"job": str, "lage": str, "intervall": str, "scrape_s": ZAHL, "info": str}],
        "speicher_commit_prozent": nullable(ZAHL), "ruhe_cpu_24h_prozent": nullable(ZAHL),
        "top_cpu": [{"gruppe": str, "kerne": ZAHL}], "top_ram": [{"gruppe": str, "gb": ZAHL}],
        "dienste": [{"name": str, "lage": ("oben", "unten", "unbekannt"), "info": str}]},
    "leistung": {"wartende_starts": nullable(int), "aeltester_wartender_s": nullable(ZAHL),
        "stelle": nullable(str), "testlaeufe_aktiv": nullable(int), "freier_ram_gb": nullable(ZAHL),
        "ziele": [{"dienst": str, "oben": bool}], "tor": {"liefert": bool, "hinweis": str}},
    "graph": {"worktrees": int, "quittungen": int, "laeufe": [{"welle": str, "quittungen": int,
        "juengster_start": ISO, "stand": ("laeuft", "wartet_am_halt", "fehler", "beendet", "ohne_ende_ungeprueft"),
        "text": str, "ticket": nullable(int)}]},
    "tickets": {"offen": int, "wartend": int, "laeuft": int, "geparkt": int, "zuletzt": [{
        "nr": int, "titel": str, "marken": [str], "zuletzt_aktiv": ISO, "url": str, "text": str,
        "kommentare": [{"id": str, "zeit": ISO, "autor": str, "text": str}]}], "marken_zaehlung": {str: int}},
    "vergessen": {"worker_vorschlaege": nullable(int), "faellige_wiedervorlagen": nullable(int),
        "geparkte_tickets": int, "aufraeum_faelle": nullable(int), "alte_handgriffe": nullable(int),
        "ideen_offen": nullable(int), "hinweise": [str], "aelteste_idee_tage": nullable(int),
        "ideen": [{"nr": int, "titel": str, "angelegt": ISO, "alter_tage": int, "url": str}]},
    "modelle": {"basismodelle": int, "abrufnamen": int, "mit_freigabe": int, "bauer_kandidaten": int,
        "pruefer_kandidaten": int, "matrix": [{"modell": str, "hersteller": str, "staerke": str, "rollen": [str]}],
        "je_programm": {str: int}, "je_zugang": {str: int}},
    "hooks_skripte": {"hook_eintraege": int, "huellen": int, "hooks": [{"ereignis": str,
        "ausloeser": str, "huelle": str, "zweck": str}], "skripte_gesamt": int,
        "python_dateien": int, "hook_dateien": int, "eintraege_gesamt": int,
        "skripte": [{"name": str, "zweck": str}]},
    "herzschlag": {"runner": [{"name": str, "status": ("online", "offline", "unbekannt"), "busy": bool}],
        "wartende": {"anzahl": int, "gekuerzt": bool, "aeltester_s": nullable(ZAHL), "ab_hinweis": int},
        "empfang": nullable({"geprueft": int, "angekommen": int, "gelesen": int,
            "nicht_zugestellt_im_postfach": [{"ticket": str, "kommentar_id": str}],
            "offen_jung": int, "ungelesen": int, "nicht_im_postfach": int, "an_lauf_adressiert": int,
            "nicht_pruefbar": {"anzahl": int, "grund": nullable(str)},
            "nicht_zugestellt": {"anzahl": int, "arten": {str: int}, "juengstes_ticket": nullable(str)},
            "vormerkung_gescheitert_3h": int, "ohne_sitzung_3h": int}),
        "protokoll": {"vorhanden": bool, "pfad": str, "zeilen": nullable(int), "unlesbar": nullable(int),
            "endzeile_unvollstaendig_seit_s": nullable(ZAHL), "letzter_eintrag": nullable(ISO),
            "letzte_zustellung": nullable({"zeit": ISO, "ticket": str, "verzug_s": nullable(ZAHL)}),
            "zaehlung_24h": nullable({"gesendet": int, "eigen": int, "gefiltert": int, "keine_sitzung": int,
                "unzugestellt": int, "fehler": int, "sonstige": int}), "verspaetet_24h": nullable(int)}},
    "mutation_trend": {"artefakt": {"lauf": int, "id": int, "erstellt": ISO, "laeuft_ab": nullable(ISO)},
        "zeilen_gesamt": int, "juengste_zeile": nullable(ISO), "ziele": [{"ziel": str, "im_fenster": int,
        "aelter": int, "eintraege": [{"datum": ISO, "commit": str,
            "status": ("ok", "kein_bericht", "unlesbar", "budget_gesperrt", "job_ausgefallen"),
            "mutanten": nullable(int), "getoetet": nullable(int), "ueberlebt": nullable(int),
            "zeitueberschreitung": nullable(int), "fehler": nullable(int), "quote_text": str,
            "delta_text": str, "dauer_s": nullable(ZAHL)}]}]},
    "test": {"anzahl": int},
}


def pruefe(wert, schema, ort="daten"):
    """Strikte Typen (bool ist keine Zahl), endliche Zahlen, zonierte ISO-Zeiten."""
    if isinstance(schema, tuple):
        for variante in schema:
            try:
                pruefe(wert, variante, ort)
                return
            except ValueError:
                continue
        raise ValueError(f"{ort}: kein erlaubter Wert/Typ")
    if isinstance(schema, dict):
        if type(wert) is not dict:
            raise ValueError(f"{ort}: Objekt erwartet")
        if str in schema:
            for k, v in wert.items():
                pruefe(k, str, ort)
                pruefe(v, schema[str], f"{ort}.{k}")
        else:
            for k, s in schema.items():
                if k not in wert:
                    raise ValueError(f"{ort}.{k}: Pflichtfeld fehlt")
                pruefe(wert[k], s, f"{ort}.{k}")
    elif isinstance(schema, list):
        if type(wert) is not list:
            raise ValueError(f"{ort}: Liste erwartet")
        for i, v in enumerate(wert):
            pruefe(v, schema[0], f"{ort}[{i}]")
    elif schema == ISO:
        if not isinstance(wert, str):
            raise ValueError(f"{ort}: ISO-Text erwartet")
        zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        if zeit.utcoffset() is None:
            raise ValueError(f"{ort}: Zeitzone fehlt")
    elif schema == TAG:
        if not isinstance(wert, str) or date.fromisoformat(wert).isoformat() != wert:
            raise ValueError(f"{ort}: Datum erwartet")
    elif isinstance(schema, type):
        if type(wert) is not schema:
            raise ValueError(f"{ort}: {schema.__name__} erwartet")
        if schema in (float, int) and not math.isfinite(wert):
            raise ValueError(f"{ort}: Zahl nicht endlich")
    elif wert != schema:
        raise ValueError(f"{ort}: {schema!r} erwartet")


def schema_pruefen(quelle, daten):
    if quelle == "tests_quarantaene" and "defekte_anzahl" in daten:
        pruefe(daten, {"defekte_anzahl": int, "defekte_zeilen": [int], "hinweise": [str]})
        if daten["defekte_anzahl"] != len(daten["defekte_zeilen"]) or len(daten["hinweise"]) != daten["defekte_anzahl"]:
            raise ValueError("Quarantäne: widersprüchliche Defekt-Hinweise")
        if daten["defekte_anzahl"] and not (daten["datei_zeilen"] or daten["test_zeilen"]):
            raise ValueError("Quarantäne: keine lesbare Zeile; " + "; ".join(daten["hinweise"]))
    pruefe(daten, SCHEMATA[quelle])
    if quelle == "tickets" and "kommentare_eingeschraenkt" in daten:
        pruefe(daten["kommentare_eingeschraenkt"], bool)
        if daten["kommentare_eingeschraenkt"]:
            for ticket in daten["zuletzt"]:
                if {"wartet-auf-hans", "halte-offen", "laeuft"}.intersection(ticket["marken"]):
                    continue  # E8: aktive Tickets behalten ihre Kommentare.
                if not ticket.get("kommentare_hinweis") or ticket["kommentare"]:
                    raise ValueError("E8: ausgelassene Kommentare brauchen sichtbaren Hinweis")
    if quelle == "mutation_trend":
        from mutation_trend import FENSTER  # nicht neu getippt (Audit R1)
        gezeigt = sum(z["im_fenster"] + z["aelter"] for z in daten["ziele"])
        if daten["zeilen_gesamt"] != gezeigt or any(z["im_fenster"] != len(z["eintraege"]) for z in daten["ziele"]):
            raise ValueError("mutation_trend: Zeilenzahlen widersprechen sich")
        if any(z["im_fenster"] > FENSTER for z in daten["ziele"]):
            raise ValueError("mutation_trend: im_fenster größer als das Fenster")
        datums = [e["datum"] for z in daten["ziele"] for e in z["eintraege"]]
        if (daten["juengste_zeile"] is None) != (daten["zeilen_gesamt"] == 0) or (
                datums and daten["juengste_zeile"] != max(datums)):
            raise ValueError("mutation_trend: juengste_zeile passt nicht zu den Zeilen")
        for z in daten["ziele"]:
            for e in z["eintraege"]:
                if e["status"] != "ok" and (e["quote_text"] != "–" or any(
                        e[k] is not None for k in ("mutanten", "getoetet", "ueberlebt", "zeitueberschreitung", "fehler"))):
                    raise ValueError("mutation_trend: status != ok mit Zahlen")
    if quelle == "halte":
        if daten["nicht_lesbar"] or len(daten["handgriffe"]) + len(daten["protokolle"]) != daten["offen_gesamt"]:
            raise ValueError("halte: unlesbare Zeilen oder Teilzahlen != offen_gesamt")
    if quelle == "wartende" and daten["anzahl"] != len(daten["eintraege"]):
        raise ValueError("wartende: Teilzahl != anzahl")
    if quelle == "wiedervorlagen" and (daten["faellig"] != len(daten["eintraege"])
            or sum(daten["nach_quelle"].values()) != daten["faellig"]):
        raise ValueError("wiedervorlagen: Teilzahlen != faellig")
    if quelle == "tests_ci" and sum(daten["zaehlung"].values()) != len(daten["laeufe"]):
        raise ValueError("tests_ci: Zaehlung != Laeufe")
    if quelle == "routinen":
        h = daten["handlungsbedarf"]
        ampel = "gelb" if h or daten["ausgeblieben"] or daten["verspaetet"] else "gruen"
        if any(e["art"] in ("fehler", "kein_ergebnis") for e in h):
            ampel = "rot"
        if daten["gesamt_ampel"] != ampel or daten["anzahl_routinen"] != len(daten["routinen"]):
            raise ValueError("routinen: Gesamt-Ampel/Anzahl widerspricht E4")


def jetzt_iso():
    return datetime.now().astimezone().isoformat()


def ausgabeort():
    # V9: eigener Schalter; ablage_zustand.ordner ist der vorgegebene Pfad-Vertrag.
    # Dieses kleine Bestandsmodul importiert nur Standardbibliothek, niemals utils.
    gesetzt = os.environ.get("KS_COCKPIT_ORDNER")
    if gesetzt:
        return Path(gesetzt).resolve()
    import ablage_zustand
    return (Path(ablage_zustand.ordner()) / "cockpit").resolve()


@contextmanager
def atomarer_pfad(pfad):
    """V9/V9-R1: erst vollständig schreiben, dann mit Lesegriff-Retry ersetzen."""
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=pfad.parent, prefix=pfad.name + ".", suffix=".tmp")
    os.close(fd)
    try:
        yield temp
        for versuch in range(ERSETZEN_WIEDERHOLUNGEN + 1):
            try:
                os.replace(temp, pfad)
                break
            except PermissionError:
                if versuch == ERSETZEN_WIEDERHOLUNGEN:
                    raise
                print(f"V9-R1: {pfad}: Ersetzen gesperrt; Wiederholung "
                      f"{versuch + 1}/{ERSETZEN_WIEDERHOLUNGEN} nach {ERSETZEN_PAUSE_S} s",
                      file=sys.stderr, flush=True)
                time.sleep(ERSETZEN_PAUSE_S)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)  # nur eigene, nie versionierte Wegwerf-Datei


def atomar(pfad, text):
    with atomarer_pfad(pfad) as temp:
        with open(temp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())


def atomar_kopieren(quelle, ziel):
    """V9: unveränderte Assets bytegenau, niemals direkt ins sichtbare Ziel."""
    with atomarer_pfad(ziel) as temp:
        shutil.copyfile(quelle, temp)


def json_schreiben(pfad, daten):
    atomar(pfad, json.dumps(daten, ensure_ascii=False, allow_nan=False) + "\n")


@contextmanager
def lauf_sperre(ziel):
    """V26: OS-Sperre, auch nach ungeordnetem Prozessende freigegeben."""
    fd = os.open(Path(ziel) / "laeufe.lock", os.O_CREAT | os.O_RDWR)
    with os.fdopen(fd, "r+b") as f:
        # V26: genau ein Sperrbyte (Bestand pruefer_rotation); O_EXCL ist
        # keine Prozesssperre. Windows sperrt auch Bereiche hinter EOF
        # (Microsoft LockFile); initialisiert wird erst unter der Sperre.
        meldung = time.monotonic() + SPERR_MELDUNG_S
        while True:
            try:
                f.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= meldung:
                    print("V26: wartet auf Sperre laeufe.lock", file=sys.stderr, flush=True)
                    meldung = time.monotonic() + SPERR_MELDUNG_S
                time.sleep(SPERR_PAUSE_S)
        try:
            if os.fstat(f.fileno()).st_size == 0:
                f.seek(0)
                f.write(b"L")
                f.flush()
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)


def lauf_protokoll(ziel, zeile):
    """V23/E208: nur anhängen, nie lesen, ersetzen, kürzen oder löschen.

    Betroffen: sammeln/main -> Monatsdatei -> spätere P-Dauer/P-Z3-real.
    Nur eigener Ausgabeort; Browser-Schreibwege, Quellen/Z2/Z3: leer/unberührt.
    """
    monat = datetime.fromisoformat(zeile["start"]).strftime("%Y-%m")
    text = json.dumps(zeile, ensure_ascii=False, allow_nan=False) + "\n"
    with lauf_sperre(ziel), open(
            Path(ziel) / f"laeufe_{monat}.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def ticket_messung_lesen(pfad):
    """E8/V2: der Merkzettel ist eine geprüfte Eingabe nur der Ticket-Quelle."""
    messung = json.loads(Path(pfad).read_text(encoding="utf-8"))
    pruefe(messung, {"reissleine": bool}, "tickets_messung")
    # Der ursprüngliche Timeout-Merkzettel hat noch keinen Vollproben-Zeitpunkt.
    if "vollprobe_um" in messung:
        pruefe(messung["vollprobe_um"], ZAHL, "tickets_messung.vollprobe_um")
    return messung


def quellprozess(befehl, *, stdout, stderr, timeout):
    """V2 umfasst die Kind-Skripte der Quelle, nicht bloß deren Python-Hülle.

    Windows taskkill /T /F: bestehendes Betriebssystem-Werkzeug, kein Notweg.
    Ausgabe-Dateien statt PIPE verhindern Warten auf geerbte Rohre eines Enkels.
    """
    with subprocess.Popen(befehl, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=stdout,
                          stderr=stderr, start_new_session=os.name != "nt", **verborgen_kwargs()) as p:
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                # V2: Grenze für das Aufräum-Werkzeug ebenfalls 120 s; kein Retry.
                ende = subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL, capture_output=True, timeout=ZEITGRENZE_S,
                    **verborgen_kwargs())
                if ende.returncode != 0 and p.poll() is None:
                    p.kill()
                    p.wait()
                    raise OSError("V2: Prozessbaum konnte nicht beendet werden: "
                                  + ende.stderr.decode(errors="replace"))
            else:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    if p.poll() is None:
                        raise
            p.wait()
            raise
        return subprocess.CompletedProcess(befehl, p.returncode)


def sammeln_quelle(quelle, befehl, ziel, *, zeitgrenze=ZEITGRENZE_S, uhr=jetzt_iso):
    pfad = Path(ziel) / "assets" / "daten" / (quelle + ".json")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    alt = None
    alt_fehler = None
    if pfad.exists():
        try:
            kandidat = json.loads(pfad.read_text(encoding="utf-8"))
            if kandidat["schema"] != 1 or kandidat["quelle"] != quelle:
                raise ValueError("unpassende alte Hülle")
            pruefe(kandidat, {"schema": int, "quelle": str, "erzeugt_um": nullable(ISO),
                "versuch_um": ISO, "zustand": ("ok", "ausgefallen"), "dauer_s": ZAHL,
                "fehler": nullable({"art": str, "text": str, "seit": ISO})})
            if kandidat["zustand"] == "ausgefallen" and kandidat["fehler"] is None:
                raise ValueError("ausgefallene alte Hülle ohne Fehler")
            if kandidat["daten"] is not None:
                schema_pruefen(quelle, kandidat["daten"])
                pruefe(kandidat["erzeugt_um"], ISO)
            elif kandidat["erzeugt_um"] is not None or kandidat["zustand"] == "ok":
                raise ValueError("alte Hülle mit widersprüchlicher Erzeugungszeit/Daten")
            alt = kandidat
        except (ValueError, UnicodeError, TypeError, KeyError, OSError) as exc:
            alt_fehler = f"Alte Hülle nicht lesbar: {exc}"
    versuch, start = uhr(), time.monotonic()
    if quelle in ("system", "leistung"):
        # E6/V13: Prometheus exakt zur späteren erzeugt_um-Zeit abfragen,
        # nicht den älteren Schnappschuss gegen ein bewegliches „jetzt“ prüfen.
        befehl = [*befehl, "--zeit", versuch]
    fehler = None
    daten = None
    quarantaene_diagnose = None
    diagnose = ""
    modus = None
    messpfad = Path(ziel) / "tickets_messung.json"
    try:
        if quelle == "tickets" and messpfad.exists():
            modus = ticket_messung_lesen(messpfad)
        if alt_fehler is not None:
            # §4/Z3: beschädigter Bestand ist nur ein Ausfall dieser Quelle.
            # Keine erfundene letzte gute Zahl, kein Abbruch des Laufindex.
            raise ValueError(alt_fehler)
        # V2: quellprozess beendet/wartet bei Timeout den eigenen Prozessbaum.
        # stdout in Datei: Enkel können nach Abschuss keine geerbte PIPE offenhalten.
        # V9: auch die Prozess-Ausgaben bleiben ausschließlich im eigenen Ausgabeort.
        with tempfile.TemporaryFile(dir=pfad.parent) as aus, tempfile.TemporaryFile(dir=pfad.parent) as err:
            p = quellprozess(befehl, stdout=aus, stderr=err, timeout=zeitgrenze)
            aus.seek(0)
            err.seek(0)
            diagnose = err.read().decode("utf-8")
            if diagnose:
                print(f"{quelle}: {diagnose}", end="", file=sys.stderr)
            if p.returncode:
                raise subprocess.CalledProcessError(p.returncode, befehl, stderr=diagnose)
            daten = json.loads(aus.read().decode("utf-8"))
        if quelle == "tests_quarantaene" and isinstance(daten, dict) and "defekte_anzahl" in daten:
            pruefe(daten, {"defekte_anzahl": int, "defekte_zeilen": [int], "hinweise": [str]})
            quarantaene_diagnose = {k: daten[k] for k in ("defekte_anzahl", "defekte_zeilen", "hinweise")}
        schema_pruefen(quelle, daten)
    except subprocess.TimeoutExpired:
        fehler = ("zeitgrenze", f"V2: Quelle nach {zeitgrenze} s beendet")
        if quelle == "tickets":
            # E8/V2: nach belegtem Timeout beim nächsten Lauf nur aktive Kommentare;
            # Vollproben-Termin erhalten, Merkzettel ausschließlich in V9.
            try:
                messung = ticket_messung_lesen(messpfad) if messpfad.exists() else {}
                if "vollprobe_um" not in messung:
                    messung["vollprobe_um"] = time.time()
                json_schreiben(messpfad, {**messung, "reissleine": True})
            except (ValueError, UnicodeError, TypeError, KeyError, OSError) as exc:
                fehler = ("ungueltig", f"Ticket-Merkzettel: {exc}")
    except subprocess.CalledProcessError as exc:
        fehler = ("exit", f"Exit {exc.returncode}: {exc.stderr}")
    except FileNotFoundError as exc:
        fehler = ("fehlt", str(exc))
    except OSError as exc:
        fehler = ("exit", str(exc))
    except (ValueError, UnicodeError, TypeError, KeyError) as exc:
        fehler = ("ungueltig", f"{exc} {diagnose}".strip())
    if quelle == "tickets" and messpfad.exists():
        try:
            modus = ticket_messung_lesen(messpfad)
        except (ValueError, UnicodeError, TypeError, KeyError, OSError) as exc:
            # E8/V2/V9: beschädigter Steuerzustand fällt nur hier aus.
            # Laut neu anlegen, eingeschränkt bis zur nächsten Vollprobe;
            # keine ungemessene schwere Vollabfrage nach einem Formfehler.
            modus = {"reissleine": True, "vollprobe_um": time.time()}
            json_schreiben(messpfad, modus)
            fehler = ("ungueltig", f"Ticket-Merkzettel: {exc}; Merkzettel neu angelegt (Reißleine aktiv)")
    if fehler is None:
        huelle = {"schema": 1, "quelle": quelle,
                  "erzeugt_um": versuch if quelle in ("system", "leistung") else uhr(), "versuch_um": versuch,
                  "zustand": "ok", "fehler": None, "dauer_s": time.monotonic() - start, "daten": daten}
    else:
        seit = versuch
        if alt is not None and alt["zustand"] == "ausgefallen":
            seit = alt["fehler"]["seit"]
        huelle = {"schema": 1, "quelle": quelle, "erzeugt_um": None if alt is None else alt["erzeugt_um"],
                  "versuch_um": versuch, "zustand": "ausgefallen",
                  "fehler": {"art": fehler[0], "text": " ".join(fehler[1].splitlines()), "seit": seit},
                  "dauer_s": time.monotonic() - start, "daten": None if alt is None else alt["daten"]}
    if quarantaene_diagnose is not None:
        # Additive Diagnose der aktuellen Lesung, auch bei letzter guter Zahl.
        huelle.update(quarantaene_diagnose)
    if quelle == "tickets":
        # E8: Einschränkung in der Hülle, auch bei Ausfall/letzter guter Zahl.
        huelle["kommentare_eingeschraenkt"] = (
            bool(huelle["daten"] is not None and huelle["daten"].get("kommentare_eingeschraenkt"))
            or bool(modus is not None and modus["reissleine"]))
    try:
        json_schreiben(pfad, huelle)
    except PermissionError as exc:
        # Die gesperrte Datei kann auch keine Fehlerhülle aufnehmen. Der
        # Rückgabewert und index.json tragen den Ausfall statt job.result()
        # den gesamten Lauf abbrechen zu lassen. Keine erfundene neue Zahl.
        text = f"V9-R1: Quelldatei nach Wiederholungen nicht ersetzbar: {exc}"
        huelle.update(zustand="ausgefallen", erzeugt_um=None if alt is None else alt["erzeugt_um"],
                      daten=None if alt is None else alt["daten"],
                      fehler={"art": "exit", "text": text, "seit": versuch}, schreibfehler=True)
        print(f"{quelle}: {text}", file=sys.stderr, flush=True)
    return huelle


def vorlagen_kopieren(ziel, vorlagen, port):
    """V9: ausschließlich eigene Ausgabe; fehlende E1/E9-Vorlagen sind laut."""
    ziel, vorlagen = Path(ziel), Path(vorlagen)
    if not (vorlagen / "assets").is_dir():
        raise FileNotFoundError(f"Cockpit-Assets fehlen: {vorlagen / 'assets'}")
    assets = (ziel / "assets").resolve().as_posix()
    # V9: nur Platzhalter ersetzen, CRLF/LF der Vorlage unverändert lassen.
    # atomar schreibt mit newline="\n" ebenfalls ohne Zeilenumwandlung.
    with (vorlagen / "glance.yml").open(encoding="utf-8", newline="") as f:
        config = f.read()
    config = config.replace("@@PORT@@", str(port)).replace("@@ASSETS@@", assets)
    json_daten = ziel / "assets" / "daten"
    json_daten.mkdir(parents=True, exist_ok=True)
    schreibfehler = {}
    dateien = [(pfad, ziel / "assets" / pfad.relative_to(vorlagen / "assets"))
               for pfad in (vorlagen / "assets").rglob("*") if pfad.is_file()]
    dateien.append((None, ziel / "glance" / "glance.yml"))
    for pfad, ausgabe in dateien:
        try:
            if pfad is None:
                atomar(ausgabe, config)
            else:
                atomar_kopieren(pfad, ausgabe)
        except OSError as exc:
            # V9: Dateisystem-Grenze; nur diese Seiten-Datei bleibt unverändert.
            name = "seiten/" + ausgabe.relative_to(ziel).as_posix()
            schreibfehler[name] = {"art": "exit", "text": " ".join(str(exc).splitlines()), "seit": jetzt_iso()}
            print(f"{name}: {exc}", file=sys.stderr, flush=True)
    return schreibfehler


def sammeln(ziel, befehle, *, zeitgrenze=ZEITGRENZE_S, parallel=PARALLEL, uhr=jetzt_iso,
            schreibfehler=None, ausloeser="hand"):
    start = time.monotonic()
    start_iso = uhr()
    huellen = {}
    befehle = dict(befehle)
    schreibfehler = {} if schreibfehler is None else dict(schreibfehler)
    abhaengig = "vergessen" in befehle
    if abhaengig and "wiedervorlagen" not in befehle:
        befehle["wiedervorlagen"] = [sys.executable, "scripts/cockpit_quellen.py", "wiedervorlagen"]
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        # V2/V3: Wiedervorlagen zuerst einreihen, Vergessen erst nach deren
        # fertiger Hülle starten (auch bei Timeout). Kein wartender Pool-Slot,
        # kein verschachteltes Zeitbudget; 15 Quellen bleiben vier V2-Wellen.
        reihenfolge = sorted(befehle, key=lambda q: q != "wiedervorlagen")
        jobs = [pool.submit(sammeln_quelle, q, b, ziel, zeitgrenze=zeitgrenze, uhr=uhr)
                for q in reihenfolge if not (abhaengig and q == "vergessen")
                for b in [befehle[q]]]
        for job in as_completed(jobs):
            h = job.result()  # Andere Schreib-/Dateisystemfehler bleiben laut.
            huellen[h["quelle"]] = h
            if h.get("schreibfehler"):
                schreibfehler[h["quelle"]] = h["fehler"]
            if abhaengig and h["quelle"] == "wiedervorlagen":
                vergessen = pool.submit(sammeln_quelle, "vergessen",
                    [*befehle["vergessen"], "--wiedervorlagen-datei",
                     str(Path(ziel) / "assets/daten/wiedervorlagen.json")],
                    ziel, zeitgrenze=zeitgrenze, uhr=uhr)
        if abhaengig:
            h = vergessen.result()
            huellen[h["quelle"]] = h
            if h.get("schreibfehler"):
                schreibfehler[h["quelle"]] = h["fehler"]
    index = {"schema": 1, "sammler_lauf_um": uhr(), "quellen": list(befehle),
              "dauer_s": time.monotonic() - start, "hinweise": []}
    zeile = {"start": start_iso, "ende": index["sammler_lauf_um"], "dauer_s": index["dauer_s"],
             "ausloeser": "takt" if ausloeser == "takt" else "hand",
             "quellen": {q: {"zustand": h["zustand"], **(
                 {"fehler": h["fehler"]} if h["fehler"] is not None else {})}
                 for q, h in huellen.items()}}
    try:
        lauf_protokoll(ziel, zeile)
    except OSError as exc:
        # V23/E170: Quellen bleiben nutzbar; Lücke laut in Index UND stderr.
        text = f"V23: Laufprotokoll nicht geschrieben: {exc}"
        index["hinweise"].append(text)
        print(text, file=sys.stderr, flush=True)
    if schreibfehler:
        index["schreibfehler"] = schreibfehler
    json_schreiben(Path(ziel) / "assets" / "daten" / "index.json", index)
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quellen", nargs="*", choices=(*QUELLEN, "test"))
    parser.add_argument("--ausloeser", default="hand", help="takt für Aufgabenlauf, sonst hand (V25)")
    args = parser.parse_args(argv)
    try:
        ziel = ausgabeort()
        # V7/V9: leere Umgebungsvariable wie ungesetzt, keine zweite Port-Vorgabe.
        gesetzt = os.environ.get("KS_COCKPIT_PORT")
        port = int(gesetzt) if gesetzt else PORT
        try:
            schreibfehler = vorlagen_kopieren(ziel, ROOT / "tools" / "cockpit", port)
        except (OSError, UnicodeError) as exc:
            # V9: auch fehlende/unlesbare Vorlagen verhindern keine Quell-Läufe.
            schreibfehler = {"seiten": {"art": "exit", "text": " ".join(str(exc).splitlines()), "seit": jetzt_iso()}}
            print(f"seiten: {exc}", file=sys.stderr, flush=True)
        quellen = args.quellen if args.quellen else QUELLEN
        sammeln(ziel, {q: [sys.executable, "scripts/cockpit_quellen.py", q] for q in quellen},
                schreibfehler=schreibfehler, ausloeser=args.ausloeser)
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
