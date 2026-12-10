"""SYS-COCKPIT-01 W3: lesende Quellen, JSON auf stdout, Fehler laut auf stderr.

Alter der Wartenden = Näherung: Tage seit letzter Ticket-Änderung, nicht Wartebeginn.
gh-Vertrag: cli.github.com/manual/gh_run_list und gh_issue_list, Abruf 2026-11-29.
"""
import argparse
import ast
from collections import Counter
from contextlib import closing, contextmanager, redirect_stdout
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from start_hilfe import verborgen_kwargs
from testgate_klassen import _parse_ausnahmen

ROOT = Path(__file__).resolve().parents[1]
# V17: 1000 (Plan §2, BAUCH); voller Abruf ist ungültig statt still abgeschnitten.
TICKET_LIMIT = 1000
# V12: zehn Läufe (Plan §2, BAUCH), dazu jüngster abgeschlossener nicht-skipped Lauf.
TEST_LIMIT = 10
# V2: jede Quelle läuft außen höchstens 120 s; auch direkte Aufrufe sind begrenzt.
ZEITGRENZE_S = 120
ALTER = r"(?:(?P<tage>\d+) Tage alt|Alter unbekannt)"
HANDGRIFF = re.compile(
    r"^- #(?P<nr>\d+) · Handgriff: (?P<text>.*?) · Befehl: `(?P<befehl>.*?)`"
    r" · Warum nur Hans: (?P<warum_nur_hans>.*?) · " + ALTER + r" · \[Link\]\((?P<url>[^\n]+)\)$")
PROTOKOLL = re.compile(
    r"^- #(?P<nr>\d+) · Halt (?P<halt>\S+) · Stellung (?P<stellung>\S+) · " + ALTER
    + r" · Frage: (?P<frage>.*?) · Wahl: (?P<wahl>.*?) · Rückholweg: (?P<rueckholweg>.*?)"
    r" · \[Link\]\((?P<url>[^\n]+)\)$")


def aufruf(args, *, timeout=ZEITGRENZE_S):
    p = subprocess.run(args, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", timeout=timeout, **verborgen_kwargs())
    if p.stderr:
        print(p.stderr, end="", file=sys.stderr)  # Bestandswarnungen bleiben sichtbar.
    p.check_returncode()
    return p.stdout


def skript(name, *args):
    return [sys.executable, str(ROOT / "scripts" / name), *args]


def halte_parse(text):
    zeilen = text.splitlines()
    if not zeilen or not re.fullmatch(r"Offen in der Abhak-Ansicht: \d+", zeilen[0]):
        raise ValueError("halte: Kopfzeile fehlt/ungültig")
    daten = {"offen_gesamt": int(zeilen[0].rsplit(": ", 1)[1]), "handgriffe": [],
             "protokolle": [], "nicht_lesbar": []}
    for zeile in zeilen[1:]:
        for muster, ziel in ((HANDGRIFF, "handgriffe"), (PROTOKOLL, "protokolle")):
            match = muster.fullmatch(zeile)
            if match:
                e = match.groupdict()
                e["nr"] = int(e["nr"])
                tage = e.pop("tage")
                e["alter_tage"] = None if tage is None else int(tage)
                daten[ziel].append(e)
                break
        else:
            daten["nicht_lesbar"].append(zeile)
    return daten


def halte():
    daten = halte_parse(aufruf(skript("halte_tafel.py", "offen")))
    # Nur Literale lesen: kein Import mit Nebenwirkungen, keine zweite Halte-Liste.
    namen = {"SCHLUESSEL", "FESTE_SCHLUESSEL", "GRUND_STELLUNG"}
    baum = ast.parse((ROOT / "scripts/halte_tafel.py").read_text(encoding="utf-8"))
    konstanten = {node.targets[0].id: ast.literal_eval(node.value)
                 for node in baum.body if isinstance(node, ast.Assign)
                 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in namen}
    daten["grundstellung"] = {"schalter": list(konstanten["SCHLUESSEL"]),
        "fest_an": list(konstanten["FESTE_SCHLUESSEL"]), "stellung": konstanten["GRUND_STELLUNG"]}
    return daten


def wartende(*, jetzt=None):
    if jetzt is None:
        jetzt = datetime.now(timezone.utc)
    liste = json.loads(aufruf(skript("wartet_liste.py")))
    aktiv = json.loads(aufruf(["gh", "issue", "list", "--state", "open", "--limit", str(TICKET_LIMIT),
                           "--json", "number,updatedAt,labels,url"]))
    if len(aktiv) >= TICKET_LIMIT:
        raise ValueError("V17: Ticket-Limit erreicht; Quelle ungueltig")
    nach_nr = {t["number"]: t for t in aktiv}
    eintraege = []
    for e in liste:
        t = nach_nr[e["nr"]]  # Drift/Formfehler wird laut; kein erfundenes Ticket.
        zeit = t["updatedAt"]
        alter = None if zeit is None else max(0, (jetzt - datetime.fromisoformat(zeit.replace("Z", "+00:00"))).days)
        eintraege.append({"nr": e["nr"], "titel": e["titel"], "frage": e["frage"],
            "stand_notiz": e["stand_notiz"], "marken": [l["name"] for l in t["labels"]],
            "zuletzt_aktiv": zeit, "alter_tage": alter, "url": t["url"]})
    alter = [e["alter_tage"] for e in eintraege if e["alter_tage"] is not None]
    return {"anzahl": len(eintraege), "aelteste_tage": max(alter) if alter else None, "eintraege": eintraege}


def wiedervorlagen():
    roh = json.loads(aufruf(skript("park_wiedervorlage.py", "--json", "--alle")))
    if any(q["status"] != "gelesen" for q in roh["quellen"]):
        raise ValueError("wiedervorlagen: mindestens eine Quell-Datei nicht lesbar")
    namen = {"bauplan": "bauplan", "github_ticket": "ticket", "park_register": "register"}
    eintraege, nach_quelle = [], {"bauplan": 0, "ticket": 0, "register": 0}
    for e in roh["eintraege"]:
        if e["art"] == "review_faellig":
            quelle = namen[e["quelle"]]
            nach_quelle[quelle] += 1
            eintraege.append({"quelle": quelle, "id": e["id"], "review": e["review"],
                              "datei": e["datei"], "zeile": e["zeile"],
                              "tage_ueber": e["tage_ueber"],
                              # §4: String-Vertrag erhalten; fehlender Quelltext wird
                              # sichtbar gemeldet, niemals ein Auslöser erfunden.
                              "ausloeser": "Quelle fehlt: Auslöser" if e["ausloeser"] is None else e["ausloeser"]})
    return {"stichtag": roh["stichtag"], "faellig": len(eintraege), "gesamt": len(roh["parks"]),
        "laengste_ueberfaelligkeit_tage": max((e["tage_ueber"] for e in eintraege), default=None),
        "nach_quelle": nach_quelle,
        "parks_nach_quelle": dict(Counter(namen[e["quelle"]] for e in roh["parks"])),
        "quellen_gelesen": len(roh["quellen"]),
        "nach_art": {art: sum(e["art"] == art for e in roh["eintraege"]) for art in (
            "review_faellig", "messweg_fehlt", "review_fehlt", "review_unlesbar",
            "ausloeser_fehlt", "messweg_unlesbar", "messweg_ungemessen")},
        "messweg_fehlt": sum(e["art"] == "messweg_fehlt" for e in roh["eintraege"]), "eintraege": eintraege}


def routinen():
    d = json.loads(aufruf(skript("worker_tafel.py", "lage", "--json")))
    return {"gesamt_ampel": d["gesamt_ampel"], "anzahl_routinen": len(d["routinen"]),
        "handlungsbedarf": d["handlung"], "ausgeblieben": d["ausgeblieben"], "verspaetet": d["verspaetet"],
        "laeuft": d["laeuft"], "offen_chats": d["offen_chats"], "routinen": d["routinen"],
        # JSON aus der Ablage ist schon im Fachpfad gelesen; keine Textzerlegung.
        "faelle": [{"routine": f["routine"], "text": " · ".join(f"{k}: {v}" for k, v in f["text"].items()),
                    "seit": f["seit"]} for f in d["faelle"]]}


def quarantaene_parse(text, geaendert):
    # Besitzer-Vertrag: testgate_klassen.py:276-342 (Frist :260-273).
    # Keine zweite Formatannahme; defekte Einzelzeilen bleiben laute Hinweise,
    # ohne die gültigen Einträge der ganzen Quelle zu verwerfen.
    liste = _parse_ausnahmen(text)
    defekte_zeilen, hinweise, gesehen = [], [], set()
    for nummer, zeile in enumerate(text.splitlines(), 1):
        einzeln = _parse_ausnahmen(zeile)
        kennungen = set(einzeln.gueltig) | set(einzeln.tests)
        gruende = [grund for _, grund in einzeln.defekt]
        if kennungen & gesehen:
            gruende.append("doppelter Eintrag: " + zeile.strip())
        gesehen.update(kennungen)
        if gruende:
            defekte_zeilen.append(nummer)
            hinweise.append(f"Quarantäne Zeile {nummer}: " + "; ".join(gruende))
    for kennung, grund in liste.defekt:
        print(f"Quarantäne Hinweis: {kennung}: {grund}", file=sys.stderr)
    dateien = [{"pfad": pfad, "grund": grund, "wieder_rein_wenn": wieder}
               for pfad, (grund, wieder) in liste.gueltig.items()]
    tests = [{"pfad": e.datei, "test": e.kennung.split("::", 1)[1],
              "grund": e.grund, "wieder_rein_wenn": e.wieder,
              "zustaendig": e.zustaendig, "bis": e.bis.isoformat()}
             for e in liste.tests.values()]
    return {"liste_geaendert": geaendert, "datei_zeilen": dateien, "test_zeilen": tests,
            "defekte_anzahl": len(defekte_zeilen), "defekte_zeilen": defekte_zeilen,
            "hinweise": hinweise}


def tests_quarantaene(*, pfad=ROOT / "scripts" / "testgate_ausnahmen.txt"):
    zeit = aufruf(["git", "log", "-1", "--format=%cI", "--", "scripts/testgate_ausnahmen.txt"]).strip()
    return quarantaene_parse(Path(pfad).read_text(encoding="utf-8"), zeit if zeit else None)


def ci_parse(roh):
    zaehlung = {"success": 0, "failure": 0, "skipped": 0, "sonstige": 0}
    laeufe, aussage = [], []
    for r in sorted(roh, key=lambda r: r["createdAt"], reverse=True):
        ergebnis = r["conclusion"] if r["status"] == "completed" else r["status"]
        e = {"zeit": r["createdAt"], "ergebnis": ergebnis, "titel": r["displayTitle"], "url": r["url"]}
        laeufe.append(e)
        zaehlung[ergebnis if ergebnis in ("success", "failure", "skipped") else "sonstige"] += 1
        if r["status"] == "completed" and ergebnis != "skipped":
            aussage.append(e)
    return {"zaehlung": zaehlung, "laeufe": laeufe, "letzter_aussagekraeftiger": aussage[0] if aussage else None}


def tests_ci():
    return ci_parse(json.loads(aufruf(["gh", "run", "list", "--workflow", "ks-tests-pc.yml",
        "--limit", str(TEST_LIMIT), "--json", "createdAt,conclusion,status,displayTitle,url"])))


# E6: dieselben Ausdrücke wie ks_last_und_tor.json; keine erfundenen Nullzahlen.
SYSTEM_QUERIES = {
    "cpu_prozent": "ks:host_cpu_prozent",
    "zeit_ueber_90_24h_prozent": "100 * avg_over_time(ks:host_cpu_ueber_90[24h])",
    "speicher_commit_prozent": "100 * ks:speicher_commit_anteil",
    "ruhe_cpu_24h_prozent": "avg_over_time(ks:host_cpu_prozent_ruhe[24h])",
    # Entwurf Bereich 8: dieselben Bestandsreihen; leere Reihe bleibt null (§4).
    "cpu_ohne_zuordnung_prozent": "ks:cpu_ohne_zuordnung_anteil_prozent",
    "zeit_ueber_90_7t_prozent": "100 * avg_over_time(ks:host_cpu_ueber_90[7d])",
    "freier_ram_gb": "max(windows_memory_available_bytes) / 1024^3",
    "wartende_starts": "sum(ks_start_wartend)",
    "prometheus_serien": "prometheus_tsdb_head_series",
}
LEISTUNG_QUERIES = {
    "wartende_starts": "sum(ks_start_wartend)",
    # E6: Anzahl aus windows_process_info (ks_gruppen.rules.yml), nicht bool-Merker.
    "testlaeufe_aktiv": 'count(windows_process_info{ks_rolle="tests"})',
    "freier_ram_gb": "max(windows_memory_available_bytes) / 1024^3",
}
# Health-Pfade: tools/monitoring/README.md und Langfuse public health (ohne Schlüssel).
HEALTH = {"Prometheus": "http://127.0.0.1:9090/-/healthy",
          "Grafana": "http://127.0.0.1:3000/api/health",
          "Langfuse": "http://127.0.0.1:3100/api/public/health"}


def http_get(url, *, timeout=ZEITGRENZE_S):
    # V2: 120 s an der HTTP-Grenze; der Sammler begrenzt die ganze Quelle.
    with urlopen(url, timeout=timeout) as antwort:
        return antwort.status, antwort.read()


def prom_query(query, zeit):
    # E6/V13: time gehört zur API, Doku-Abruf 2026-11-29:
    # https://prometheus.io/docs/prometheus/latest/querying/api/#instant-queries
    status, body = http_get("http://127.0.0.1:9090/api/v1/query?" + urlencode({"query": query, "time": zeit}))
    roh = json.loads(body)
    if status != 200 or roh["status"] != "success" or roh["data"]["resultType"] != "vector":
        raise ValueError("Prometheus: erfolgreiche Vektor-Antwort erwartet")
    for warnung in roh.get("warnings", []):  # optionales API-Feld, keine Ersatzdaten
        print(f"Prometheus Warnung: {warnung}", file=sys.stderr)
    reihen = roh["data"]["result"]
    if not isinstance(reihen, list):
        raise ValueError("Prometheus: result ist keine Liste")
    for r in reihen:
        if not isinstance(r["metric"], dict) or len(r["value"]) != 2:
            raise ValueError("Prometheus: ungültige Reihe")
        wert = float(r["value"][1])
        if not math.isfinite(wert):
            raise ValueError("Prometheus: nicht endlicher Wert")
    return reihen


def einzelwert(query, zeit):
    reihen = prom_query(query, zeit)
    if not reihen:
        return None  # §4: ausschließlich eine fehlende Reihe ist null, nie 0.
    if len(reihen) != 1:
        raise ValueError(f"Prometheus: mehrere Reihen für Einzelwert {query}")
    return float(reihen[0]["value"][1])


def dienste():
    ergebnis = []
    # V2: drei Health-Aufrufe teilen 3/4 des 120-s-Budgets (je 30 s,
    # BAUCH, abgeleitet aus V2); 1/4 bleibt für die Prometheus-Abfragen.
    # Schaden ohne Unterbudget: ein hängender Dienst verhindert sein „unten“.
    timeout = ZEITGRENZE_S / (len(HEALTH) + 1)
    for name, url in HEALTH.items():
        try:
            status, body = http_get(url, timeout=timeout)
            lage = "oben" if status == 200 else "unten"
            info = f"GET {url}: HTTP {status} · {body.decode('utf-8')}"
        except (URLError, TimeoutError, ConnectionError) as exc:
            lage, info = "unten", f"GET {url}: {exc}"
        ergebnis.append({"name": name, "lage": lage, "info": info})
    return ergebnis


def system(*, zeit=None):
    if zeit is None:
        zeit = datetime.now(timezone.utc).isoformat()
    daten = {name: einzelwert(q, zeit) for name, q in SYSTEM_QUERIES.items()}
    for feld, query, einheit, teiler in (
            ("top_cpu", "ks:gruppe_cpu_kerne", "kerne", 1),
            ("top_ram", "ks:gruppe_ram_bytes", "gb", 1024**3)):
        # Keine neue Top-N-Kappe: alle gelieferten Gruppen, nach Last sortiert.
        daten[feld] = sorted([{"gruppe": r["metric"]["gruppe"], einheit: float(r["value"][1]) / teiler}
                              for r in prom_query(query, zeit)], key=lambda r: r[einheit], reverse=True)
    daten["dienste"] = dienste()
    # Größen aus dem Entwurf; kein künstliches Top-N und keine Laufwerksauswahl.
    daten["laufwerke"] = [{"laufwerk": r["metric"]["volume"], "frei_gb": float(r["value"][1]) / 1024**3}
                          for r in prom_query("windows_logical_disk_free_bytes", zeit)]
    # Öffentliche Targets-API (Prometheus-Doku via context7, 2026-11-29):
    # tatsächlicher Intervall-/Scrape-Stand, nicht der Sollwert einer lokalen YAML.
    status, body = http_get("http://127.0.0.1:9090/api/v1/targets?state=active")
    targets = json.loads(body)
    if status != 200 or targets["status"] != "success":
        raise ValueError("Prometheus: Targets-Antwort nicht erfolgreich")
    daten["prometheus_jobs"] = [{"job": t["labels"]["job"], "lage": t["health"],
                                "intervall": t["scrapeInterval"], "scrape_s": t["lastScrapeDuration"],
                                "info": t["lastError"]} for t in targets["data"]["activeTargets"]]
    return daten


def leistung(*, zeit=None):
    if zeit is None:
        zeit = datetime.now(timezone.utc).isoformat()
    daten = {name: einzelwert(q, zeit) for name, q in LEISTUNG_QUERIES.items()}
    if daten["testlaeufe_aktiv"] is None:
        # E6/V13: count liefert ohne Testprozesse keinen Vektor. Nur ein
        # zum selben Zeitpunkt erreichbarer Windows-Exporter belegt die Null;
        # fehlender/ausgefallener Exporter bleibt die Messlücke null (§4).
        if einzelwert('min(up{job="windows"})', zeit) == 1:
            daten["testlaeufe_aktiv"] = 0.0
    for feld in ("wartende_starts", "testlaeufe_aktiv"):
        wert = daten[feld]
        if wert is not None:
            if not wert.is_integer() or wert < 0:
                raise ValueError(f"Prometheus: {feld} ist keine Anzahl")
            daten[feld] = int(wert)
    reihen = prom_query("max by (stelle) (ks_start_aeltester_wartender_sekunden)", zeit)
    aelteste = max(reihen, key=lambda r: float(r["value"][1])) if reihen else None
    daten["aeltester_wartender_s"] = None if aelteste is None else float(aelteste["value"][1])
    # E6: eine Stelle bezeichnet einen wartenden Start, keine leere Queue.
    daten["stelle"] = None if aelteste is None or daten["wartende_starts"] == 0 else aelteste["metric"]["stelle"]
    # E6/le_dienste: alle Prometheus-Jobs, daneben die zwei Health-Dienste.
    daten["ziele"] = [{"dienst": r["metric"]["job"], "oben": float(r["value"][1]) == 1}
                      for r in prom_query("min by (job) (up)", zeit)]
    daten["ziele"] += [{"dienst": d["name"], "oben": d["lage"] == "oben"}
                       for d in dienste() if d["name"] in ("Grafana", "Langfuse")]
    endmarken = prom_query("ks_tor_ende_zeitpunkt_sekunden", zeit)
    # Plan P2: die Tor-Messung liefert nicht. Eine persistierte Endmarke ist
    # kein Nachweis einer laufenden Messung; keine erfundene Frische-Grenze.
    daten["tor"] = {"liefert": False, "hinweis": (
        "Nur historische Tor-Endmarken vorhanden; keine laufende Tor-Messung belegt"
        if endmarken else "Quelle liefert dazu nichts")}
    return daten


# P6 (Audit): Arbeitsordner je Lauf `<ziel>/.cockpit_arbeit/<quelle>-<pid>-<zufall>`. Ein harter Kill (V2) laesst ihn
# liegen; der naechste Lauf raeumt nur NACHWEISLICH verwaiste Geschwister: Besitzer-PID tot UND Ordner aelter als
# VERWAIST_ALTER_S. Wert 2 x ZEITGRENZE_S = 240 s, Quelle V2 (cockpit_erzeuger.ZEITGRENZE_S) · Konsequenz: eine
# wiederverwendete PID haelt einen Rest hoechstens bis zum Alter, ein junger Ordner toter PID bleibt bis zum naechsten
# Lauf stehen; ein lebender oder fremder Lauf wird nie beruehrt (kein geteilter Ordner, keine Sperre noetig).
ARBEIT_WURZEL = ".cockpit_arbeit"
VERWAIST_ALTER_S = 240
_ARBEIT_NAME = re.compile(r"^.+-(\d+)-[A-Za-z0-9_]+$")


def _pid_lebt_windows(pid, kernel, letzter_fehler):
    """Nur ein NACHGEWIESENES Ende heisst tot: OpenProcess-Fehler 87 (ERROR_INVALID_PARAMETER, Prozess existiert nicht;
    Quelle: Win32-Doku OpenProcess) oder GetExitCodeProcess erfolgreich mit Code != 259 (STILL_ACTIVE).
    Jeder andere Zustand (Zugriff verweigert, sonstiger Fehler, GetExitCodeProcess scheitert) gilt als lebend ·
    Konsequenz: ein Rest bleibt eher liegen, als dass eine aktive Kopie geloescht wird."""
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return letzter_fehler() != 87
    try:
        import ctypes
        code = ctypes.c_ulong()
        if not kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code)):
            return True
        return code.value == 259
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def _pid_lebt(pid):
    """Lebt der Prozess? Unbekannter Zustand zaehlt als lebend (siehe _pid_lebt_windows); sonst os.kill(pid, 0)."""
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        return _pid_lebt_windows(pid, kernel, ctypes.GetLastError)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _verwaiste_raeumen(wurzel, jetzt=None):
    jetzt = time.time() if jetzt is None else jetzt
    for ordner in wurzel.iterdir():
        treffer = _ARBEIT_NAME.match(ordner.name)
        if not treffer or not ordner.is_dir() or _pid_lebt(int(treffer.group(1))):
            continue
        try:
            if jetzt - ordner.stat().st_mtime <= VERWAIST_ALTER_S:
                continue
            shutil.rmtree(ordner)
        except FileNotFoundError:
            continue  # ein paralleler Raeumer war schneller: Erfolgsfall, kein Fehler
        except OSError as exc:  # laut, aber ein fremder Rest bricht diesen Lauf nicht ab
            print(f"Arbeitsordner {ordner} nicht geraeumt: {exc}", file=sys.stderr)


@contextmanager
def arbeitsordner(ziel, quelle):
    """Eigener Arbeitsordner dieses Laufs; raeumt zu Beginn verwaiste Geschwister, am Ende den eigenen (Fehler laut)."""
    wurzel = Path(ziel) / ARBEIT_WURZEL
    wurzel.mkdir(parents=True, exist_ok=True)
    _verwaiste_raeumen(wurzel)
    eigen = Path(tempfile.mkdtemp(prefix=f"{quelle}-{os.getpid()}-", dir=wurzel))
    try:
        yield eigen
    finally:
        shutil.rmtree(eigen)


def graph_halt(q, root):
    """Endstatus nach graph_starter.status, ausschließlich auf eigener Kopie."""
    try:
        return graph_checkpoint_ende(q, root)
    except Exception as exc:
        # E7: Grenze zu den fremden Checkpoint-/Faden-Lesern. Auch deren
        # Laufzeit-/Formfehler betreffen nur diesen Lauf, niemals Ersatz-Erfolg.
        return "ohne_ende_ungeprueft", f"Checkpoint/Faden nicht lesbar ({type(exc).__name__}): {exc}"


def graph_checkpoint_ende(q, root):
    import cockpit_erzeuger
    import graph_starter
    db = Path(q["checkpoint_db"]) if q.get("checkpoint_db") else root / "_runtime/graph_checkpoints.sqlite"
    if not db.is_absolute():
        db = root / db
    if not db.is_file():
        return "ohne_ende_ungeprueft", "Checkpoint-Datei fehlt; Ende/Halt nicht belegbar"
    ziel = cockpit_erzeuger.ausgabeort()
    ziel.mkdir(parents=True, exist_ok=True)
    with arbeitsordner(ziel, "graph") as temp:
        kopie = Path(temp) / "checkpoint.sqlite"
        # Z5: auch SQLite-Schema-Setup des Graph-Lesers nur auf eigener Kopie.
        with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as quelle:
            with closing(sqlite3.connect(kopie)) as ausgabe:
                quelle.backup(ausgabe)
        with redirect_stdout(sys.stderr):
            gp = graph_starter._gp()
        vorher, build = gp.REPO_ROOT, gp.build_graph
        gebaut = []

        def auf_kopie(pfad):
            compiled = build(pfad)
            gebaut.append(compiled)
            return compiled

        try:
            gp.REPO_ROOT, gp.build_graph = Path(temp), auf_kopie
            with redirect_stdout(sys.stderr):
                stand = gp.checkpoint_stand(str(kopie), q["welle_id"])
                steuere = gp.faden_steuere_stand(str(kopie), q["welle_id"])
            if stand["fehler"]:
                return "ohne_ende_ungeprueft", f"Checkpoint nicht lesbar: {stand['fehler']}"
            if steuere["fehler"]:
                return "ohne_ende_ungeprueft", f"Faden nicht lesbar: {steuere['fehler']}"
            eigen = stand["vorhanden"] and graph_starter._stand_gehoert_zum_lauf(
                stand, q["started_at"], q["ende"]["finished_at"])
            rc = q["ende"]["exit_code"]
            if rc == 2:
                return ("wartet_am_halt" if eigen and steuere["next"] else "fehler",
                        "Nächster Knoten: " + ", ".join(steuere["next"]))
            # Exit 0: nur Graph-Ende, geordnetes Teil-Ende oder kein eigener
            # Checkpoint erlauben Erfolg (graph_starter.status:2904-2937).
            if not eigen or stand["ende"]:
                return "beendet", "Eigener Abschluss; Graph-Ende oder kein eigener Checkpoint"
            werte = steuere.get("werte")  # optional im Bestands-Faden
            teil = werte.get("teil") if werte else None
            if teil and teil.get("ende_vor") and list(steuere["next"]) == [teil["ende_vor"]]:
                return "beendet", f"Geordnetes Teil-Ende vor {teil['ende_vor']}"
            return "fehler", "Exit 0, aber eigener Graph-Checkpoint hat sein Ende nicht erreicht"
        finally:
            gp.REPO_ROOT, gp.build_graph = vorher, build
            for compiled in gebaut:
                compiled.checkpointer.conn.close()


def graph(*, hauptordner=None, arbeitsordner=None):
    import prozess_kennung
    import wurzeln
    main = Path(wurzeln.DEFAULT_MAIN_ROOT if hauptordner is None else hauptordner)
    basis = main.parent / (main.name + ".worktrees") if arbeitsordner is None else Path(arbeitsordner)
    # E7: Hauptordner ausdrücklich dabei, unabhängig davon, wo der Sammler läuft.
    nicht_lesbar = []

    def melden(pfad, exc):
        text = f"{pfad}: {type(exc).__name__}: {exc}"
        nicht_lesbar.append(text)
        print(f"graph ungeprüft: {text}", file=sys.stderr)

    try:
        worktrees = sorted(p for p in basis.iterdir() if p.is_dir())
    except OSError as exc:
        melden(basis, exc)
        worktrees = []  # Unbekannter Bestand ausdrücklich in nicht_lesbar, nicht als Erfolg verschwiegen.
    gruppen, anzahl = {}, 0
    for root in [main, *worktrees]:
        laufdir = root / "_runtime/graph_laeufe"
        try:
            pfade = sorted(p for p in laufdir.iterdir() if p.suffix == ".json")
        except FileNotFoundError:
            continue  # Ordner ohne jemals gestarteten Graph hat keine Quittungen.
        except OSError as exc:
            melden(laufdir, exc)
            continue
        for pfad in pfade:
            anzahl += 1
            try:
                q = json.loads(pfad.read_text(encoding="utf-8"))
                welle = q["welle_id"]
                if not isinstance(welle, str):
                    raise ValueError("welle_id ist kein Text")
                start = q["started_at"] if q["started_at"] is not None else q["angelegt_at"]
                zeit = datetime.fromisoformat(start.replace("Z", "+00:00"))
                if zeit.utcoffset() is None:
                    raise ValueError("Quittungszeit ohne Zeitzone")
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                # Keine erfundene Welle/Startzeit für unzuordenbare Dateien.
                # Diagnose bleibt im JSON und auf stderr; andere Läufe bleiben.
                melden(pfad, exc)
                continue
            # Erst nach Ordner/Welle auswählen: historische Endmarken werden
            # weder ausgewertet noch gegen den heutigen Checkpoint geprüft.
            gruppen.setdefault((str(root), welle), []).append((start, q, root))
    laeufe = []
    for (_, welle), quittungen in sorted(gruppen.items()):
        juengste = max(quittungen, key=lambda e: datetime.fromisoformat(e[0].replace("Z", "+00:00")))
        for start, q, root in quittungen:
            # §4/graph_starter: keine Prozessnummer ist noch kein laufender Prozess.
            try:
                ziel = "unknown" if q["pid"] is None else prozess_kennung._marker_target_status(
                    q["pid"], q["started_at"], tolerance_seconds=0.5)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                ziel = "unknown"
                melden(root, exc)
            # 0.5 s: unverändert graph_starter._STATUS_STARTZEIT_TOLERANZ_S, E7.
            # E7: auch ältere lebende Läufe sichtbar halten, insbesondere in
            # anderen Ordnern; teurer Checkpoint-Blick nur für die jüngste.
            if q is not juengste[1] and ziel != "confirmed_same":
                continue
            if ziel == "confirmed_same":
                stand, text = "laeuft", "Prozess lebt, Startzeit passt"
            else:
                stand, text = "ohne_ende_ungeprueft", f"Keine sichere eigene Beendigung; Prozessprüfung: {ziel}"
                try:
                    ende = q.get("ende")  # optional; nur eigene run_id gilt.
                    eigen = isinstance(ende, dict) and ende.get("run_id") == q["run_id"] and bool(q["run_id"])
                    if ziel in ("dead", "unsafe") and eigen:
                        rc = ende["exit_code"]
                        if type(rc) is not int:
                            raise ValueError("Endmarke exit_code ist keine Ganzzahl")
                        stand = "beendet" if rc == 0 else "fehler"
                        text = f"Eigene Endmarke: Exit {rc}"
                        if rc in (0, 2):
                            stand, beleg = graph_halt(q, root)
                            text += "; " + beleg
                except (ValueError, TypeError, KeyError) as exc:
                    stand, text = "ohne_ende_ungeprueft", f"Quittung nicht lesbar: {exc}"
            ticket = re.fullmatch(r"ticket-(\d+)", welle)
            # §4: jüngster Start der Welle, unabhängig davon, welche ältere
            # noch lebende Quittung diese Zeile repräsentiert (auch worktreeübergreifend).
            wellenstart = max((e[0] for (_, w), es in gruppen.items() if w == welle for e in es),
                             key=lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")))
            laeufe.append({"welle": welle, "quittungen": len(quittungen), "juengster_start": wellenstart,
                           "stand": stand, "text": f"{root}: {text}", "ticket": int(ticket[1]) if ticket else None})
    daten = {"worktrees": len(worktrees), "quittungen": anzahl, "laeufe": laeufe}
    if nicht_lesbar:
        # Erweiterungsfeld: unzuordenbare Dateien/Ordner sind keine erfundenen
        # Läufe. Der Konsument muss die unvollständige Bestandsaufnahme zeigen.
        daten["nicht_lesbar"] = nicht_lesbar
    return daten


# V11: 1500 Textzeichen, drei Kommentare mit je 500 Zeichen (Plan §2, BAUCH).
TEXT_ZEICHEN, KOMMENTARE, KOMMENTAR_ZEICHEN = 1500, 3, 500
# E210: 50 Tickets/Labels je Seite, Router-Vortest 2026-12-03:
# 164 Tickets = 4 Seiten, 4,7 s / 0,73 MB; wächst linear. Labels darüber: laut ungültig.
TICKET_SEITE = 50
# E8 Reißleine: 5 MB (dezimal, BAUCH), gemessen an der gekürzten Quelldatei.
TICKET_BYTES = 5_000_000
# E8/V2: Router-Vorgabe, 24 h BAUCH zwischen Vollproben; verhindert Pendeln
# bei dauernder Überlast. Erst eine gemessene kleine Vollprobe hebt sie auf.
VOLLPROBE_ABSTAND_S = 24 * 60 * 60


def ticket_liste(*, marke=None, kommentare=True):
    if marke is None:
        query = '''query($owner: String!, $repo: String!, $endCursor: String) {
          repository(owner: $owner, name: $repo) {
            issues(first: TICKET_SEITE, states: OPEN, after: $endCursor) {
              totalCount pageInfo { hasNextPage endCursor }
              nodes { number title updatedAt url body
                labels(first: TICKET_SEITE) { totalCount nodes { name } }
                KOMMENTAR_FELDER
              }
            }
          }
        }'''.replace('TICKET_SEITE', str(TICKET_SEITE)).replace('KOMMENTAR_FELDER',
                f'comments(last: {KOMMENTARE}) {{ totalCount nodes {{ id createdAt body author {{ login }} }} }}'
                if kommentare else '')
        roh = aufruf(['gh', 'api', 'graphql', '--paginate', '--slurp',
                      '-F', 'owner={owner}', '-F', 'repo={repo}', '-f', 'query=' + query])
        seiten = json.loads(roh)
        if not isinstance(seiten, list) or not seiten:
            raise ValueError('E210: GraphQL-Seiten fehlen')
        liste, nummern, gesamt = [], set(), None
        for i, seite in enumerate(seiten):
            if seite.get('errors'):
                raise ValueError('E210: GraphQL-Fehler: ' + str(seite['errors']))
            verbindung = seite['data']['repository']['issues']
            if gesamt is None:
                gesamt = verbindung['totalCount']
            if verbindung['totalCount'] != gesamt:
                raise ValueError('E210: Ticket-Gesamtzahl während Abruf geändert')
            if gesamt >= TICKET_LIMIT:
                raise ValueError('V17: Ticket-Limit erreicht')
            info = verbindung['pageInfo']
            if info['hasNextPage'] != (i < len(seiten) - 1) or (info['hasNextPage'] and not info['endCursor']):
                raise ValueError('E210: unvollständige Ticket-Seiten')
            for t in verbindung['nodes']:
                if t is None or t['number'] in nummern:
                    raise ValueError('E210: Ticket fehlt oder doppelt')
                nummern.add(t['number'])
                labels = t['labels']
                if labels['totalCount'] > TICKET_SEITE or len(labels['nodes']) != labels['totalCount']:
                    raise ValueError(f"E210: Labels von #{t['number']} unvollständig (Grenze {TICKET_SEITE})")
                t = dict(t, labels=labels['nodes'])
                if kommentare:
                    connection = t['comments']
                    if len(connection['nodes']) != min(KOMMENTARE, connection['totalCount']):
                        raise ValueError(f"E210: Kommentare von #{t['number']} unvollständig")
                    t['comments'] = connection['nodes']
                liste.append(t)
        if len(liste) != gesamt:
            raise ValueError('E210: Ticket fehlt; Gesamtzahl stimmt nicht')
        return liste, len(roh.encode('utf-8'))
    felder = "number,title,labels,updatedAt,url,body"
    if kommentare:
        felder += ",comments"
    args = ["gh", "issue", "list", "--state", "open", "--limit", str(TICKET_LIMIT), "--json",
            felder if marke is None else ("number,title,createdAt,url" if marke == "idee" else "number")]
    if marke is not None:
        args += ["--label", marke]
    roh = aufruf(args)
    liste = json.loads(roh)
    if not isinstance(liste, list) or len(liste) >= TICKET_LIMIT:
        raise ValueError("V17: ungültige Liste oder Ticket-Limit erreicht")
    return liste, len(roh.encode("utf-8"))


def ticket_metadaten():
    """E8-Reißleine: alle Metadaten per REST-GET, ohne Kommentar-Inhalte.

    So bleibt es auch eingeschränkt bei genau einem gh-Listen-Aufruf (V11).
    100 ist die externe REST-Seitengröße, keine Gesamtkappe; --paginate liest
    alle Seiten. V17 wird auf die Gesamtzahl echter Issues angewendet.
    REST liefert auch PRs: dokumentiertes pull_request-Feld ausschließen.
    """
    roh = aufruf(["gh", "api", "--method", "GET", "--paginate", "--slurp",
                 "repos/{owner}/{repo}/issues?state=open&per_page=100"])
    seiten = json.loads(roh)
    liste = [{"number": t["number"], "title": t["title"], "labels": t["labels"],
              "updatedAt": t["updated_at"], "url": t["html_url"], "body": t["body"]}
             for seite in seiten for t in seite if "pull_request" not in t]
    if len(liste) >= TICKET_LIMIT:
        raise ValueError("V17: Ticket-Limit erreicht (REST-Metadaten)")
    return liste, len(roh.encode("utf-8"))


def tickets(*, uhr=time.monotonic, epoch=time.time, vollprobe=False):
    import cockpit_erzeuger
    # E210: regulär GraphQL-Seiten; E8 eingeschränkt: REST-Metadaten und aktive Kommentare einzeln.
    messpfad = cockpit_erzeuger.ausgabeort() / "tickets_messung.json"
    eingeschraenkt = False
    reissleine_bisher = False
    jetzt = epoch()
    letzte_vollprobe = jetzt
    if messpfad.exists():
        messung = cockpit_erzeuger.ticket_messung_lesen(messpfad)
        eingeschraenkt = messung["reissleine"]
        reissleine_bisher = eingeschraenkt
        # Alter Timeout-Merkzettel ohne Zeit: ab jetzt messen, nicht raten.
        if "vollprobe_um" in messung:
            letzte_vollprobe = messung["vollprobe_um"]
            if type(letzte_vollprobe) not in (int, float) or not math.isfinite(letzte_vollprobe):
                raise ValueError("E8: ungültige Vollproben-Zeit")
        if eingeschraenkt:
            cockpit_erzeuger.json_schreiben(messpfad, {
                **messung, "vollprobe_um": letzte_vollprobe})
            if jetzt - letzte_vollprobe >= VOLLPROBE_ABSTAND_S:
                eingeschraenkt = False
            elif vollprobe:
                print("E8: Vollprobe vor Ablauf von 24 h nicht erneut erlaubt", file=sys.stderr)
    if not eingeschraenkt:
        letzte_vollprobe = jetzt
        # Vor dem Abruf sichern: auch Fehler/äußerer V2-Abbruch darf nicht
        # sofort eine weitere schwere Vollprobe auslösen.
        cockpit_erzeuger.json_schreiben(messpfad, {
            "reissleine": reissleine_bisher, "vollprobe_um": letzte_vollprobe})
    start = uhr()
    liste, groesse = ticket_metadaten() if eingeschraenkt else ticket_liste()
    if eingeschraenkt:
        print("E8 Reißleine: Kommentare nur für wartet-auf-hans, halte-offen, laeuft", file=sys.stderr)
    zaehlung, zuletzt, nachlesen = Counter(), [], 0
    nachlese_start = uhr()
    for t in sorted(liste, key=lambda t: t["updatedAt"], reverse=True):
        marken = [m["name"] for m in t["labels"]]
        zaehlung.update(marken)
        ausgelassen = eingeschraenkt and not {"wartet-auf-hans", "halte-offen", "laeuft"}.intersection(marken)
        kommentare = [] if eingeschraenkt else t["comments"]
        if eingeschraenkt and not ausgelassen:
            # V2: serielle Einzelansichten im äußeren Quellenbudget, kein Sammelabruf.
            args = ["gh", "issue", "view", str(t["number"]), "--json", "number,comments"]
            rest = ZEITGRENZE_S - (uhr() - start)
            if rest <= 0:
                raise subprocess.TimeoutExpired(args, ZEITGRENZE_S)
            ansicht = json.loads(aufruf(args, timeout=rest))
            if ansicht["number"] != t["number"] or not isinstance(ansicht["comments"], list):
                raise ValueError("E8: aktive Ansicht liefert anderes Ticket/keine Kommentarliste")
            kommentare = ansicht["comments"]
            nachlesen += 1
        zuletzt.append({"nr": t["number"], "titel": t["title"], "marken": marken,
            # GitHub REST erlaubt body:null (leerer Issue-Text).
            "zuletzt_aktiv": t["updatedAt"], "url": t["url"], "text": ("" if t["body"] is None else t["body"])[:TEXT_ZEICHEN],
            "kommentare": [{"id": k["id"], "zeit": k["createdAt"],
                # GitHub: gelöschter Account hat author=null, als solcher sichtbar.
                "autor": "[gelöscht]" if k["author"] is None else k["author"]["login"],
                "text": k["body"][:KOMMENTAR_ZEICHEN]}
                for k in sorted(kommentare, key=lambda k: k["createdAt"], reverse=True)[:KOMMENTARE]]})
        if ausgelassen:
            # Erweiterungsfeld: bleibt in der gespeicherten Quelldatei sichtbar,
            # anders als stderr. [] heißt hier ausdrücklich nicht „keine“.
            zuletzt[-1]["kommentare_hinweis"] = "E8 Reißleine: Kommentare nicht abgefragt"
    daten = {"offen": len(liste), "wartend": zaehlung["wartet-auf-hans"], "laeuft": zaehlung["laeuft"],
             "geparkt": zaehlung["geparkt"], "zuletzt": zuletzt, "marken_zaehlung": dict(zaehlung)}
    if eingeschraenkt:
        daten["kommentare_eingeschraenkt"] = True
    datei_bytes = len((json.dumps(daten, ensure_ascii=False) + "\n").encode("utf-8"))
    dauer = uhr() - start
    # E8/V2: nur eine gemessene Vollprobe unter BEIDEN Grenzen setzt zurück.
    reissleine = eingeschraenkt or dauer >= ZEITGRENZE_S or datei_bytes >= TICKET_BYTES
    if reissleine and not eingeschraenkt:
        print("E8 Reißleine gemessen: nur aktive Kommentare; nächste Vollprobe nach 24 h", file=sys.stderr)
    cockpit_erzeuger.json_schreiben(messpfad, {"reissleine": reissleine,
        "vollprobe_um": letzte_vollprobe,
        "liste_bytes": groesse, "datei_bytes": datei_bytes,
        "dauer_s": dauer, "nachlesen": nachlesen, "nachlese_s": uhr() - nachlese_start})
    print(json.dumps({"messung": "P-Ticketlast/V20", "liste_bytes": groesse,
        "datei_bytes": datei_bytes, "dauer_s": dauer,
        "nachlesen": nachlesen, "nachlese_s": uhr() - nachlese_start}), file=sys.stderr)
    return daten


def worker_faelle():
    import ablage_zustand
    import worker_ablage
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return None  # §4: keine Ablage ist keine gemessene Null.
    return worker_ablage.lage_lesen()["faelle"]  # SQLite mode=ro, keine neue Ablage.


def vergessen(*, jetzt=None, wiedervorlagen_datei=None):
    if jetzt is None:
        jetzt = datetime.now(timezone.utc)
    faelle = worker_faelle()
    parks, _ = ticket_liste(marke="geparkt")
    # E8/§5: #2618 benennt selbst `gh issue list --label idee --state open`.
    ideen, _ = ticket_liste(marke="idee")
    ideen_zeilen = [{"nr": e["number"], "titel": e["title"], "angelegt": e["createdAt"],
                     "alter_tage": max(0, (jetzt - datetime.fromisoformat(e["createdAt"].replace("Z", "+00:00"))).days),
                     "url": e["url"]} for e in ideen]
    hinweise = ["Worker-Vorschläge: offene Fälle der Routine vorschlaege",
                "Alte Handgriffe: keine abgenommene Alters-Schwelle; Zahl nicht definiert",
                "Offene Ideen: Marke idee, Liste der Sammelstelle #2618"]
    if faelle is None:
        hinweise.append("Worker-Ablage fehlt: keine Fallzahlen verfügbar")
    try:
        if wiedervorlagen_datei is None:
            faellige_wiedervorlagen = wiedervorlagen()["faellig"]
        else:
            # V2/V3: Sammler übergibt den abgeschlossenen Lauf dieser Quelle.
            # Keine zweite 120-s-Abfrage innerhalb eines 120-s-Quellprozesses.
            h = json.loads(Path(wiedervorlagen_datei).read_text(encoding="utf-8"))
            if h["quelle"] != "wiedervorlagen" or h["schema"] != 1:
                raise ValueError("Unpassende Wiedervorlagen-Hülle")
            if h["zustand"] != "ok":
                raise ValueError(h["fehler"]["text"])
            faellige_wiedervorlagen = h["daten"]["faellig"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        # §4: nur der nullable Einzelwert dieser externen Quelle fehlt.
        # Wurzel: ihre Abfrage darf unabhängige Vergessen-Zähler nicht ausfällen.
        faellige_wiedervorlagen = None
        hinweise.append(f"Quelle Wiedervorlagen ausgefallen: {exc}")
    return {"worker_vorschlaege": None if faelle is None else sum(f["routine"] == "vorschlaege" for f in faelle),
            "faellige_wiedervorlagen": faellige_wiedervorlagen, "geparkte_tickets": len(parks),
            "aufraeum_faelle": None if faelle is None else sum(f["routine"] == "aufraeumen" for f in faelle),
            # §4: dafür kein belegter Zähler in Worker-Ablage; nicht 0 erfinden.
            "alte_handgriffe": None, "ideen_offen": len(ideen),
            "ideen": ideen_zeilen,
            "aelteste_idee_tage": max((e["alter_tage"] for e in ideen_zeilen), default=None),
            "hinweise": hinweise}


def modell_tabellen(text):
    import modellkarte
    zeilen = text.splitlines()
    try:
        a = modellkarte._parse_tabelle(zeilen, modellkarte._finde_header(zeilen, "basismodell", "hersteller"))
        b = modellkarte._parse_tabelle(zeilen, modellkarte._finde_header(zeilen, "cli", "model"))
    except modellkarte.ModellkarteError as exc:
        raise ValueError(f"Modell-Referenz ungueltig: {exc}") from exc
    if not a or not b:
        raise ValueError("Modell-Referenz: leere Tabelle A/B")
    return a, b


def modell_kandidaten():
    # E9/V2: Import und Kandidatensuche leben im isolierten Quellprozess.
    # Z5: Registry-Cache ausschalten; Rotation nur als Kopie im V9-Ausgabeort,
    # denn lies_sperren kann alte Achsen beim Lesen migrieren (Bestand :287-290).
    import cockpit_erzeuger
    vorher = os.environ.get("KS_MODELLE_OHNE_ABLAGE")
    os.environ["KS_MODELLE_OHNE_ABLAGE"] = "1"
    try:
        import eskalation
        import model_registry
        import pruefer_rotation
        ziel = cockpit_erzeuger.ausgabeort()
        ziel.mkdir(parents=True, exist_ok=True)
        with arbeitsordner(ziel, "rotation") as temp:
            kopie = Path(temp) / "rotation.json"
            original = Path(pruefer_rotation.speicher_pfad())
            if original.exists():
                kopie.write_bytes(original.read_bytes())
            meldungen = []

            def melden(text):
                meldungen.append(text)
                print(text, file=sys.stderr)

            # Fremd-Importe dürfen stdout nicht mit Log-Zeilen statt JSON füllen.
            with redirect_stdout(sys.stderr):
                # Derselbe echte Pool für beide Rollen; Registry-Meldungen über
                # ihre öffentliche Melder-Naht mitlesen, damit ein Bestands-
                # Rückfall nicht unbemerkt zu scheinbar gültigen Zahlen wird.
                pool = model_registry.alle_kandidaten(melder=melden)
                bauer = eskalation.kandidaten("bauer", kandidaten_fn=lambda: pool,
                    melder=melden, rotation_pfad=str(kopie))
                pruefer = eskalation.kandidaten("pruefer", kandidaten_fn=lambda: pool,
                    melder=melden, rotation_pfad=str(kopie))
            if any("AUSFALL" in m or "FEHLER" in m for m in meldungen):
                raise ValueError("Modelle: Kandidaten-Suche meldet Ausfall; keine Ersatzliste")
            return bauer, pruefer
    finally:
        if vorher is None:
            os.environ.pop("KS_MODELLE_OHNE_ABLAGE")
        else:
            os.environ["KS_MODELLE_OHNE_ABLAGE"] = vorher


def modelle():
    a, b = modell_tabellen((ROOT / "docs/referenz/REFERENZ_Modell-Kategorien-v0.md").read_text(encoding="utf-8"))
    bauer, pruefer = modell_kandidaten()
    freigegeben = [r for r in a if r["freigabe"] not in ("", "—")]
    return {"basismodelle": len(a), "abrufnamen": len(b),
        "mit_freigabe": len(freigegeben),
        "bauer_kandidaten": len(bauer), "pruefer_kandidaten": len(pruefer),
        "matrix": [{"modell": r["basismodell"], "hersteller": r["hersteller"], "staerke": r["stärke"],
                    "rollen": [rolle.strip() for rolle in r["freigabe"].split(",")]} for r in freigegeben],
        "je_programm": dict(Counter(r["cli"] for r in b)), "je_zugang": dict(Counter(r["abo"] for r in b))}


def hook_kopf(pfad):
    """E9: dokumentierter Zweck aus dem Kopf der referenzierten Hülle."""
    text = pfad.read_text(encoding="utf-8")
    if pfad.suffix == ".py":
        doc = ast.get_docstring(ast.parse(text))
        if doc:
            return doc.strip()
    kommentare = []
    for zeile in text.splitlines():
        if zeile.startswith("#!") or not zeile.strip():
            continue
        if not zeile.lstrip().startswith("#"):
            break
        kommentare.append(zeile.lstrip().lstrip("#").strip())
    return " ".join(kommentare).strip()


def katalog_zwecke(katalog):
    """Zweck gehört seinem Abschnitt, nie allen Namen eines ganzen Blatts."""
    index = katalog.read_text(encoding="utf-8")
    namen_re = re.compile(r"`(?:scripts/)?([\w-]+\.py)(?:\s[^`]*)?`")
    blaetter, eigentuemer = [(katalog, [])], []
    for zeile in index.splitlines():
        if zeile.startswith("#"):
            eigentuemer = namen_re.findall(zeile)
        verweis = re.fullmatch(r"Text: `(docs/tech/scripts/[^`]+\.md)`", zeile)
        if verweis:
            blaetter.append((ROOT / verweis[1], eigentuemer))
    # E9: Der Index ist kein vollständiges Verzeichnis der Katalog-Blätter.
    verlinkt = {blatt for blatt, _ in blaetter}
    blaetter.extend((blatt, []) for blatt in sorted((katalog.parent / "scripts").glob("*.md"))
                    if blatt not in verlinkt)
    gefunden = {}

    def merken(namen, zweck, rang):
        for name in namen:
            if name not in gefunden or rang > gefunden[name][0]:
                gefunden[name] = (rang, zweck)

    for blatt, namen in blaetter:
        zeilen = blatt.read_text(encoding="utf-8").splitlines()
        if not zeilen:
            raise ValueError(f"Skriptkatalog: leeres Blatt {blatt}")
        # Die eigene Einzel-Fundstelle im Index ist maßgeblicher als eine
        # Teilfunktion in einem fremden Blatt (z.B. ticket_sitzung/Lande-Messung).
        abschnitte = [(0, namen, 5 if len(namen) == 1 else 2)]
        for nummer, zeile in enumerate(zeilen):
            header = re.match(r"^(#{1,6})\s+(.+)$", zeile)
            if header:
                tiefe, titel = len(header[1]), header[2]
                while abschnitte[-1][0] >= tiefe:
                    abschnitte.pop()
                eigene = namen_re.findall(titel)
                eltern = abschnitte[-1]
                rang = (6 if set(eigene).intersection(namen) else 3) if eigene else eltern[2]
                abschnitte.append((tiefe, eigene if eigene else eltern[1], rang))
                if len(namen) == 1 and not eigene and blatt != katalog:
                    merken(namen, titel, 1)
                if tiefe >= 2 and re.match(r"^Zweck\b", titel):
                    # E9: erster Textabsatz unter „Zweck …“, keine Befehle,
                    # Folgeabschnitte oder beiläufig darin erwähnte Skripte.
                    absatz = []
                    for folge in zeilen[nummer + 1:]:
                        if not folge.strip():
                            if absatz:
                                break
                            continue
                        if folge.startswith(("#", "```", "- ")):
                            break
                        absatz.append(folge.strip())
                    if absatz:
                        merken(abschnitte[-1][1], " ".join(absatz), abschnitte[-1][2])
            zweck = re.match(r"^\s*- \*\*Zweck:\*\*\s*(.+)$", zeile)
            if zweck:
                _, zugehoerig, rang = abschnitte[-1]
                merken(zugehoerig, zweck[1], rang)
            eintrag = re.match(r"^- `(?:python )?scripts/([\w-]+\.py)[^`]*`: (.+)$", zeile)
            if eintrag:
                merken([eintrag[1]], eintrag[2], 4 if blatt != katalog else 1)
    return {name: eintrag[1] for name, eintrag in gefunden.items()}


def hooks_skripte():
    einstellungen = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    hooks = []
    for ereignis, gruppen in einstellungen["hooks"].items():
        for gruppe in gruppen:
            for hook in gruppe["hooks"]:
                befehl = hook["command"]
                pfade = re.findall(r"scripts/hooks/([\w.-]+)", befehl)
                for pfad in pfade:
                    if not (ROOT / "scripts/hooks" / pfad).is_file():
                        raise ValueError(f"Hook-Hülle fehlt: {pfad}")
                # statusMessage ist Lauf-Wartetext, keine Zweck-Dokumentation.
                koepfe = [hook_kopf(ROOT / "scripts/hooks" / p) for p in pfade]
                zweck = " · ".join(k for k in koepfe if k)
                hooks.append({"ereignis": ereignis, "ausloeser": gruppe.get("matcher", "(alle)"),
                              "huelle": befehl, "zweck": zweck if zweck else "Zweck nicht dokumentiert"})
    # Gefrorener Index verweist auf die Katalog-Blätter; pro dokumentiertem
    # Python-Skript genau ein Eintrag, nicht eine Überschrift als „Skript“ zählen.
    gefunden = katalog_zwecke(ROOT / "docs/tech/SCRIPTS.md")
    skripte = []
    for pfad in sorted((ROOT / "scripts").glob("*.py")):
        eintrag = {"name": pfad.name, "zweck": gefunden[pfad.name] if pfad.name in gefunden else "Zweck nicht dokumentiert"}
        skripte.append(eintrag)
    python_dateien = len(skripte)
    enthalten = {e["name"] for e in skripte}
    skripte.extend({"name": name, "zweck": gefunden[name]} for name in sorted(gefunden) if name not in enthalten)
    if not skripte:
        raise ValueError("Skriptkatalog: keine Abschnitte gefunden")
    return {"hook_eintraege": len(hooks), "huellen": len(list((ROOT / "scripts/hooks").glob("*.sh"))),
            "python_dateien": python_dateien,
            "hook_dateien": sum(p.is_file() for p in (ROOT / "scripts/hooks").iterdir()),
            "eintraege_gesamt": len(skripte),
            "hooks": hooks, "skripte_gesamt": len(skripte), "skripte": skripte}


# E18 (Plan Abschnitt 6, Zeile E18): Herzschlag-Kachel, reine Lesung ohne Schreibaufruf.
# Wert: 24 h · Quelle: Wert übernommen aus scripts/herzschlag.py KEINE_SITZUNG_FENSTER_S, Bedeutung
# neu (Zählung je ergebnis und Fenster der Stichprobe; Set-Wahl) · Folge: eine spätere Änderung dort
# verschiebt die Kachel nicht.
ZAEHL_FENSTER_S = 24 * 3600
# Wert: 3 h (⚠ BAUCH, Set-Wahl, rückholbar) · Quelle: Plan E18 „Konstanten“ · Folge: ein Zustellfehler
# färbt die Empfangszeile höchstens 3 h rot, die 24-h-Zählung zeigt ihn weiter.
FEHLER_FENSTER_S = 3 * 3600
# Wert: 5 jüngste gesendet-Zeilen (Router-Entscheid) · Folge: der Empfang ist eine Stichprobe.
STICHPROBE_K = 5
# Wert: 1000 Zeilen (⚠ BAUCH, R10-Messung 2026-12-08: 24 h = 256 Zeilen, rund 3,9-faches Polster) und
# 8 s (⚠ BAUCH, gut das Neunfache des Höchstwerts 0,85 s) · Folge: Worst Case 60 s + 8 s unter V2.
EMPFANG_LIMIT = 1000
EMPFANG_SEKUNDEN = 8
KOMMENTAR_URL = "https://github.com/Hans-Henschel/kalter-stern/issues/{ticket}#issuecomment-{kommentar_id}"
ZAEHL_ERGEBNISSE = ("gesendet", "eigen", "gefiltert", "keine_sitzung", "unzugestellt", "fehler")
ZUSTELLFEHLER = ("fehler", "unzugestellt")


def _zahl_oder_none(wert):
    return float(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) else None


def _iso(sekunden):
    return datetime.fromtimestamp(sekunden, timezone.utc).isoformat()


def herzschlag_protokoll_lesen(pfad, jetzt_s, endzeile_s):
    """Tolerante Zeilenlesung (R12 Punkt 1): (Objekt-Zeilen, unlesbar, Endzeile-unvollständig-seit_s).

    Eine mit \\n abgeschlossene, ungültige Zeile wird gezählt und übersprungen; eine letzte Zeile ohne
    \\n gilt als in Schreibung (still), solange die Datei jünger als `endzeile_s` ist.
    """
    teile = pfad.read_bytes().decode("utf-8", errors="replace").split("\n")
    rest = teile.pop()
    zeilen, unlesbar = [], 0
    for roh in teile:
        if not roh.strip():
            continue
        try:
            daten = json.loads(roh)
        except ValueError:
            unlesbar += 1
            continue
        if not isinstance(daten, dict):
            unlesbar += 1
        else:
            zeilen.append(daten)
    seit = None
    if rest.strip():
        alter = jetzt_s - pfad.stat().st_mtime
        if alter > endzeile_s:
            seit = alter
    return zeilen, unlesbar, seit


def _herzschlag_runner(hz, wr, gh_befehl, jetzt):
    def gh(*args):
        return hz._lauf([*gh_befehl, *args], hz.GH_SEKUNDEN, "gh api").stdout

    liste = wr.Leser(gh, jetzt).liste(wr.REPO + "actions/runners", "runners")
    runner = []
    for r in liste:
        if "ks-herzschlag" not in wr.labels(r):
            continue
        if type(r.get("busy")) is not bool:
            raise ValueError("Runner: busy nicht lesbar")
        status = r.get("status")
        runner.append({"name": str(r.get("name")), "busy": r["busy"],
                       "status": status if status in ("online", "offline") else "unbekannt"})
    return runner


def _herzschlag_wartende(hz):
    laeufe = hz._sorte_nach_alter(hz._wartende_laeufe())
    return {"anzahl": len(laeufe), "gekuerzt": len(laeufe) >= hz.QUEUE_LIMIT,
            "aeltester_s": laeufe[0]["alter_s"] if laeufe else None,
            "ab_hinweis": sum(l["alter_s"] >= hz.WARTEND_HINWEIS_S for l in laeufe)}


def _herzschlag_empfang_lesen(hz):
    """Eine lesende Abfrage des Postfachs; (Nachrichten, None) oder ([], Grund)."""
    befehl = [*hz._orca_weg(), "orchestration", "inbox", "--limit", str(EMPFANG_LIMIT), "--full", "--json"]
    try:
        p = hz._lauf(befehl, EMPFANG_SEKUNDEN, "orca orchestration inbox")
    except hz.HerzschlagFehler as exc:
        return [], str(exc)
    try:
        roh = json.loads(p.stdout)
        if roh.get("ok") is False:
            raise ValueError("ok=false")
        nachrichten = roh["result"]["messages"]
        if not isinstance(nachrichten, list) or not all(isinstance(n, dict) for n in nachrichten):
            raise TypeError("keine Nachrichtenliste")
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return [], "orca orchestration inbox: Ausgabe unlesbar (%s)" % exc
    return nachrichten, None


def _herzschlag_zeit(text):
    """ISO-Text -> Sekunden (ohne Zone gilt UTC); None, wenn unlesbar (keine Zuordnung)."""
    try:
        zeit = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except (ValueError, AttributeError, TypeError):
        return None
    return (zeit if zeit.tzinfo else zeit.replace(tzinfo=timezone.utc)).timestamp()


def herzschlag_empfang_bewerten(zeile, nachrichten, jetzt_s, offen_s):
    """Eine Stichproben-Zeile gegen das Postfach: Art in angekommen/offen_alt/offen_jung/lauf/fehlt.

    Drei Bedingungen (R14): URL streng gleich (erste body-Zeile ENDET damit), to_handle = Sitzung der
    Protokollzeile, created_at nicht vor `empfangen` (auf Sekunden abgerundet).
    """
    url = KOMMENTAR_URL.format(ticket=zeile.get("ticket"), kommentar_id=zeile.get("kommentar_id"))
    ende = " - " + url
    sitzung, empfangen = zeile.get("sitzung"), _herzschlag_zeit(zeile.get("empfangen"))
    if not isinstance(sitzung, str) or not sitzung or empfangen is None:
        return "fehlt", None
    ab = math.floor(empfangen)
    eigene, lauf = [], False
    for n in nachrichten:
        body = n.get("body")
        if not isinstance(body, str) or not body.split("\n", 1)[0].rstrip().endswith(ende):
            continue
        erstellt = _herzschlag_zeit(n.get("created_at"))
        if erstellt is None or erstellt < ab:
            continue
        ziel = n.get("to_handle")
        if ziel == "orca_session_id:" + sitzung:
            eigene.append((erstellt, n))
        elif isinstance(ziel, str) and ziel.startswith("run:"):
            lauf = True
    if eigene:
        erstellt, n = min(eigene, key=lambda e: e[0])
        if n.get("delivered_at"):
            return "angekommen", bool(n.get("read"))
        return ("offen_alt" if jetzt_s - erstellt > offen_s else "offen_jung"), None
    return ("lauf" if lauf else "fehlt"), None


def _herzschlag_empfang(hz, zeilen, jetzt_s):
    fenster = [z for z in zeilen if jetzt_s - z["_s"] <= FEHLER_FENSTER_S]
    arten = Counter(z.get("ergebnis") for z in fenster if z.get("ergebnis") in ZUSTELLFEHLER)
    juengste = [z for z in fenster if z.get("ergebnis") in ZUSTELLFEHLER]
    empfang = {"geprueft": 0, "angekommen": 0, "gelesen": 0, "nicht_zugestellt_im_postfach": [],
               "offen_jung": 0, "ungelesen": 0, "nicht_im_postfach": 0, "an_lauf_adressiert": 0,
               "nicht_pruefbar": {"anzahl": 0, "grund": None},
               "nicht_zugestellt": {"anzahl": sum(arten.values()), "arten": dict(arten),
                                    "juengstes_ticket": str(juengste[-1].get("ticket")) if juengste else None},
               "vormerkung_gescheitert_3h": sum(z.get("ergebnis") == "vormerkung_fehler" for z in fenster),
               "ohne_sitzung_3h": sum(z.get("ergebnis") == "keine_sitzung" for z in fenster)}
    probe = sorted((z for z in zeilen if z.get("ergebnis") == "gesendet"
                    and jetzt_s - z["_s"] <= ZAEHL_FENSTER_S), key=lambda z: z["_s"])[-STICHPROBE_K:]
    if not probe:
        return empfang
    nachrichten, grund = _herzschlag_empfang_lesen(hz)
    if grund is not None:
        empfang["nicht_pruefbar"] = {"anzahl": len(probe), "grund": grund}
        return empfang
    empfang["geprueft"] = len(probe)
    for z in probe:
        art, gelesen = herzschlag_empfang_bewerten(z, nachrichten, jetzt_s, hz.VERSPAETUNG_S)
        if art == "angekommen":
            empfang["angekommen"] += 1
            empfang["gelesen" if gelesen else "ungelesen"] += 1
        elif art == "offen_alt":
            empfang["nicht_zugestellt_im_postfach"].append(
                {"ticket": str(z.get("ticket")), "kommentar_id": str(z.get("kommentar_id"))})
        elif art == "offen_jung":
            empfang["offen_jung"] += 1
        elif art == "lauf":
            empfang["an_lauf_adressiert"] += 1
        else:
            empfang["nicht_im_postfach"] += 1
    return empfang


def herzschlag():
    """Kachel „Herzschlag“ (E18): Runner, wartende Läufe, Zustell-Protokoll, Empfang. Nur lesend."""
    import herzschlag as hz
    import worker_runner as wr
    from worker_ablage import WorkerFehler

    jetzt = hz._jetzt()
    jetzt_s = jetzt.timestamp()
    try:
        runner = _herzschlag_runner(hz, wr, hz._bin_naht(hz.GH_BIN_ENV, "gh"), jetzt)
        wartende = _herzschlag_wartende(hz)
    except (hz.HerzschlagFehler, WorkerFehler) as exc:
        raise OSError(str(exc)) from None
    pfad = hz._protokoll_pfad()
    protokoll = {"vorhanden": pfad.is_file(), "pfad": str(pfad), "zeilen": None, "unlesbar": None,
                 "endzeile_unvollstaendig_seit_s": None, "letzter_eintrag": None,
                 "letzte_zustellung": None, "zaehlung_24h": None, "verspaetet_24h": None}
    empfang = None
    if protokoll["vorhanden"]:
        roh, unlesbar, seit = herzschlag_protokoll_lesen(pfad, jetzt_s, hz.VERSPAETUNG_S)
        zeilen = []
        for z in roh:
            try:
                z["_s"] = hz._epoch(z.get("zeit"), "Protokollzeit")
            except hz.HerzschlagFehler:
                unlesbar += 1  # gültiges Objekt, aber ohne lesbare Zeit: nicht einordenbar
                continue
            zeilen.append(z)
        frisch = [z for z in zeilen if jetzt_s - z["_s"] <= ZAEHL_FENSTER_S]
        zaehlung = {k: 0 for k in (*ZAEHL_ERGEBNISSE, "sonstige")}
        for z in frisch:
            zaehlung[z.get("ergebnis") if z.get("ergebnis") in ZAEHL_ERGEBNISSE else "sonstige"] += 1
        gesendet = [z for z in zeilen if z.get("ergebnis") == "gesendet"]
        letzte = gesendet[-1] if gesendet else None
        protokoll.update(
            zeilen=len(zeilen), unlesbar=unlesbar, endzeile_unvollstaendig_seit_s=seit,
            letzter_eintrag=_iso(zeilen[-1]["_s"]) if zeilen else None,
            letzte_zustellung=None if letzte is None else {
                "zeit": _iso(letzte["_s"]), "ticket": str(letzte.get("ticket")),
                "verzug_s": _zahl_oder_none(letzte.get("verzug_s"))},
            zaehlung_24h=zaehlung,
            verspaetet_24h=sum(z.get("ergebnis") == "gesendet"
                               and (_zahl_oder_none(z.get("verzug_s")) or 0) > hz.VERSPAETUNG_S for z in frisch))
        empfang = _herzschlag_empfang(hz, zeilen, jetzt_s)
    return {"runner": runner, "wartende": wartende, "empfang": empfang, "protokoll": protokoll}


# E20: Mutations-Trend. Zeitgrenze je gh-Aufruf 30 s (Quelle: gemessene Höchstwerte 0,87 s Liste, 2,13 s Abruf;
# wie herzschlag.GH_SEKUNDEN; Konsequenz: Worst Case 2 x 30 s unter der V2-Grenze). Fenster: mt.FENSTER (importiert).
MUTATION_GH_SEKUNDEN = 30
MUTATION_ARTEFAKT = "mutation-trend"


def mutation_trend(lauf_id=None):
    """Kachel „Mutations-Trend“ (E20): jüngstes nicht abgelaufenes Artefakt `mutation-trend`, nur lesend.

    #3028 W3-E12: mit `lauf_id` wird das frische Artefakt genau dieses Laufs gelesen, über
    `actions/runs/<Id>/artifacts` (höchstens die Artefakte eines Laufs; die 100er-Grenze der Repo-Liste greift nicht).
    Ohne `lauf_id` bleibt alles wie bisher. Ein Lauf ohne frisches Artefakt ist ein OSError, nie ein anderes Artefakt.
    """
    import cockpit_erzeuger
    import herzschlag as hz
    import mutation_trend as mt

    gh = hz._bin_naht(hz.GH_BIN_ENV, "gh")
    if lauf_id is None:
        liste = json.loads(aufruf([*gh, "api", "repos/{owner}/{repo}/actions/artifacts?name=%s&per_page=100"
                                   % MUTATION_ARTEFAKT], timeout=MUTATION_GH_SEKUNDEN))
    else:
        liste = json.loads(aufruf([*gh, "api", "repos/{owner}/{repo}/actions/runs/%s/artifacts?name=%s&per_page=100"
                                   % (lauf_id, MUTATION_ARTEFAKT)], timeout=MUTATION_GH_SEKUNDEN))
    artefakte = liste["artifacts"]
    if liste["total_count"] == 0:
        raise OSError("kein Artefakt %s vorhanden" % MUTATION_ARTEFAKT if lauf_id is None
                      else "kein frisches Artefakt für Lauf %s (keines vorhanden)" % lauf_id)
    if liste["total_count"] > len(artefakte):
        raise OSError("Liste unvollständig: total_count %d, geliefert %d" % (liste["total_count"], len(artefakte)))
    frisch = [a for a in artefakte if a["name"] == MUTATION_ARTEFAKT and a["expired"] is False]
    if lauf_id is not None:
        frisch = [a for a in frisch if str(a["workflow_run"]["id"]) == str(lauf_id)]
        if not frisch:
            raise OSError("kein frisches Artefakt für Lauf %s" % lauf_id)
    if not frisch:
        raise OSError("alle %d Artefakte %s abgelaufen (jüngstes created_at %s)"
                      % (len(artefakte), MUTATION_ARTEFAKT, max(a["created_at"] for a in artefakte)))
    jung = max(frisch, key=lambda a: a["created_at"])
    with arbeitsordner(cockpit_erzeuger.ausgabeort(), "mutation_trend") as temp:
        aufruf([*gh, "run", "download", str(jung["workflow_run"]["id"]), "-n", MUTATION_ARTEFAKT, "-D", str(temp)],
               timeout=MUTATION_GH_SEKUNDEN)
        datei = Path(temp) / "verlauf.jsonl"
        if not datei.is_file():
            raise OSError("Artefakt %s ohne verlauf.jsonl" % MUTATION_ARTEFAKT)
        try:
            eintraege = mt.verlauf_lesen(datei)
        except mt.VerlaufFehler as exc:
            raise OSError(str(exc)) from None
    for e in eintraege:  # jede Zeile, nicht nur das Fenster: ein ungültiges Datum ist Fehlerweg F (ungueltig)
        cockpit_erzeuger.pruefe(e["datum"], cockpit_erzeuger.ISO, "datum")
    ziele = []
    for ziel in sorted({e["ziel"] for e in eintraege}):
        reihe = sorted((e for e in eintraege if e["ziel"] == ziel), key=lambda e: e["datum"])
        start = max(0, len(reihe) - mt.FENSTER)
        zeilen = []
        for i in range(start, len(reihe)):
            e = reihe[i]
            vorher = reihe[i - 1]["quote"] if i > 0 else None
            zeilen.append({"datum": e["datum"], "commit": e["commit"][:10], "status": e["status"],
                           **{k: e[k] for k in mt.ZAHL_FELDER}, "quote_text": mt._prozent(e["quote"]),
                           "delta_text": mt._delta(e["quote"], vorher), "dauer_s": e["dauer_s"]})
        ziele.append({"ziel": ziel, "im_fenster": len(zeilen), "aelter": start, "eintraege": zeilen})
    return {"artefakt": {"lauf": jung["workflow_run"]["id"], "id": jung["id"], "erstellt": jung["created_at"],
                         "laeuft_ab": jung.get("expires_at")},
            "zeilen_gesamt": len(eintraege), "juengste_zeile": max((e["datum"] for e in eintraege), default=None),
            "ziele": ziele}


LESER = {"wartende": wartende, "halte": halte, "handgriffe": halte,
         "wiedervorlagen": wiedervorlagen, "routinen": routinen,
         "tests_quarantaene": tests_quarantaene, "tests_ci": tests_ci,
         "system": system, "leistung": leistung, "graph": graph, "tickets": tickets,
         "vergessen": vergessen, "modelle": modelle, "hooks_skripte": hooks_skripte,
         "herzschlag": herzschlag, "mutation_trend": mutation_trend}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quelle", choices=(*LESER, "test"))
    parser.add_argument("--fall", choices=("gut", "muell", "haengt", "fehlt"), default="gut")
    parser.add_argument("--zeit", help="E6/V13: gemeinsamer Prometheus-Abfragezeitpunkt (ISO mit Zone)")
    parser.add_argument("--wiedervorlagen-datei", type=Path,
                        help="V2: abgeschlossene Wiedervorlagen-Hülle desselben Sammler-Laufs")
    parser.add_argument("--tickets-vollprobe", action="store_true",
                         help="E8: Vollmessung nach Reißleine, frühestens 24 h nach letzter Probe (auch automatisch)")
    args = parser.parse_args(argv)
    try:
        if args.quelle == "test":
            if args.fall == "haengt":
                threading.Event().wait()  # Attrappe: Sammler muss diesen Prozess nach V2 beenden.
            if args.fall == "fehlt":
                print("Test-Quelle fehlt", file=sys.stderr)
                return 2
            if args.fall == "muell":
                print("kein JSON")
                return 0
            daten = {"anzahl": 1}
        elif args.quelle in ("system", "leistung") and args.zeit is not None:
            if datetime.fromisoformat(args.zeit.replace("Z", "+00:00")).utcoffset() is None:
                raise ValueError("E6: Abfragezeit ohne Zeitzone")
            daten = LESER[args.quelle](zeit=args.zeit)
        elif args.quelle == "tickets" and args.tickets_vollprobe:
            daten = tickets(vollprobe=True)
        elif args.quelle == "vergessen" and args.wiedervorlagen_datei is not None:
            daten = vergessen(wiedervorlagen_datei=args.wiedervorlagen_datei)
        else:
            daten = LESER[args.quelle]()
        print(json.dumps(daten, ensure_ascii=False, allow_nan=False))
        return 0
    except (ValueError, KeyError, TypeError) as exc:
        # §4: lesbarer Prozess, aber ungültige Daten => Exit 0, ungültiges Quell-Schema.
        # Kein Ersatzwert: der Sammler weist diese Ausgabe als ungueltig zurück.
        print(f"FEHLER: {exc}", file=sys.stderr)
        print(json.dumps(str(exc), ensure_ascii=False))
        return 0
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
