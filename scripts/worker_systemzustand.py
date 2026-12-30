#!/usr/bin/env python3
"""Worker-Routine `systemzustand` (SYS-WORKER-01 W6-E1): lokale Dienste lesen und Stoerungen melden.

Sechs lesende Pruefungen (nichts wird gestartet, gestoppt, geaendert oder geloescht):
  P1 Docker      die sechs erwarteten Langfuse-Behaelter (`docker ps -a`, `docker inspect` nur fuer die Startzeit)
  P2 Adressen    sieben lokale Antwort-Adressen (HTTP GET): antwortet nicht / falscher Code / langsam
  P3 Verlauf     Prometheus: Ausfaelle der Scrape-Ziele im Fenster, Messung des PC-Dienstes am Zeitlimit
  P4 Platten     C: und G: frei in Prozent (Prometheus; bei Prometheus-Ausfall `shutil.disk_usage`)
  P5 Runner      GitHub-Runner (Repo und Organisation, `gh api`) gegen die lokalen `actions.runner.*`-Dienste
  P6 Aufgaben    benannte Windows-Aufgaben (SYS-WORKER-01 W6b, zuerst `PO-Ablage-Sicherung`): fehlt / deaktiviert /
                 letzter Lauf mit Fehler / zu lange nicht gelaufen; ein fester, lesender PowerShell-Aufruf

Aufruf: python scripts/worker_systemzustand.py [--stunden N] [--json] [--nur-pruefen]
`--nur-pruefen` wird angenommen und aendert nichts (das Skript liest ohnehin nur).
Ausgabe mit --json: ein Objekt `{routine, fenster, nur_pruefen, zaehlung, geraeumt, uebersprungen, melden, warnungen}`
im Vertrag des Starters `worker_start.py`; `nr` ist immer 0, der Wiederholungsschluessel ist `(0, grund, detail)`.
Was nicht gemessen werden kann, steht als `warnungen`-Eintrag mit Ursache ("nicht messbar"), nie als 0.
Exit 0 = Lauf durchgelaufen (auch mit Stoerungen: eine Stoerung ist ein Befund, kein Fehlschlag);
Exit 1 nur, wenn das Skript selbst nicht arbeiten kann (ungueltiges Fenster, unerwartete Ausnahme), Text auf stderr.

Alle Zugriffe auf die Aussenwelt laufen ueber die Klasse `Aussen` (Tests ersetzen die Nahtstellen
`_prozess`, `_http`, `gh`, `plattenplatz` und `jetzt`). Kein Wiederholen, kein Ersatzweg ausser dem Platten-Rueckfall.
"""
import argparse
import datetime
import http.client
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from start_hilfe import verborgen_kwargs
import laufwerke
import wurzeln

# --------------------------------------------------------------------------- #
# Werte (Wert - Quelle - Konsequenz: BAUPLAN_SYS-WORKER-01-W6.md, "Pipeline-Werte")
# --------------------------------------------------------------------------- #
FENSTER_STUNDEN = 26.0            # 24 h Rhythmus + 2 h Puffer (BAUCH); --stunden aendert es
AUSFALL_SCHWELLE_S = 600          # 10 Minuten zusammengerechnet je Ziel (BAUCH)
ABSCHNITT_MIN_MINUTEN = 2         # Abschnitte ab 2 zusammenhaengenden Minuten bekommen eine Zeitspanne (BAUCH)
ABSCHNITTE_MAX = 3                # je Ziel hoechstens die 3 juengsten Abschnitte einzeln (Plan P3)
LANGSAM_S = 2.0                   # Bestand lastsicht.py HTTP_TIMEOUT_SEKUNDEN
LIMIT_ANTEIL = 0.8                # 99-%-Scrape-Dauer ab 80 % des gelesenen scrape_timeout (BAUCH)
PLATTE_HINWEIS_PROZENT = 15.0     # (BAUCH)
PLATTE_DRINGEND_PROZENT = 5.0     # (BAUCH)
# Eine Quelle für die überwachten Laufwerke: C: (Systemplatte; Bestand
# lastsicht.py:407), das Laufwerk des System-Orts (wurzeln.systemorte(); ohne
# Laufwerksbuchstaben, z. B. POSIX, nur C:) und die Zusatz-Laufwerke aus
# laufwerke.py (Wert-Quelle-Konsequenz dort; ein fehlendes Laufwerk liefert in
# Prometheus nur keine Reihe, pruefe_platten meldet es als nicht messbar).
LAUFWERKE = laufwerke.laufwerke_fuer(wurzeln.systemorte().system_ort)
HTTP_ZEIT_S = 5.0                 # Zeitgrenze je HTTP-Abruf (BAUCH, 2,5-fach ueber LANGSAM_S)
DOCKER_ZEIT_S = 60                # Bestand langfuse_verlust_bericht.DOCKER_TIMEOUT_S
SC_ZEIT_S = 10                    # lokale Abfrage ohne Netz (BAUCH; E1-Probe: 0,27 s)
PROM_MAX_PUNKTE = 10000           # Bestand langfuse_verlust_bericht.PROM_MAX_PUNKTE
STEP_S = 60                       # Schrittweite der Zeitspannen-Abfrage
PROMETHEUS_URL = os.environ.get("KS_PROMETHEUS_URL", "http://127.0.0.1:9090")
DOCKER_PROJEKT = "ks-langfuse"
ERWARTETE_BEHAELTER = tuple("ks-langfuse-%s-1" % n for n in
                            ("clickhouse", "langfuse-web", "langfuse-worker", "postgres", "redis", "minio"))
# Dienst, URL, Behaelter, dessen Ausfall dieselbe Ursache waere (kein zweiter Eintrag)
ADRESSEN = (
    ("langfuse-web", "http://127.0.0.1:3100/api/public/health", "ks-langfuse-langfuse-web-1"),
    ("langfuse-worker", "http://127.0.0.1:23030/api/health", "ks-langfuse-langfuse-worker-1"),
    ("clickhouse", "http://127.0.0.1:28123/ping", "ks-langfuse-clickhouse-1"),
    ("prometheus", "http://127.0.0.1:9090/-/ready", None),
    ("grafana", "http://127.0.0.1:3000/api/health", None),
    ("otelcol", "http://127.0.0.1:8888/metrics", None),
    ("windows", "http://127.0.0.1:9182/health", None),
    ("cockpit-glance", "http://127.0.0.1:8080", None),
)
RUNNER_DIENST_PRAEFIX = "actions.runner."
ORG_RUNNER_PRAEFIX = "ks-org-"
SC_LAEUFT = 4                     # sc query: STATE 4 = RUNNING

# --- P6 Windows-Aufgaben (W6b, BAUPLAN_SYS-WORKER-01_W6b_Windows-Aufgaben.md, "Pipeline-Werte") ---------------------
# Aufgabe: Name, max. Alter der letzten Laufzeit (h), harmlose Ergebnis-Codes (ausser 0), Hinweistext je bekanntem Code.
# Hinweise: Exit-Codes von `po_daten.py sichern` (Plugin; PoFehler 2, EXIT_BELEGT 3, EXIT_WARTUNG 4); 3 steht auch fuer eine
# gescheiterte Kopie, daher ist nichts harmlos (`harmlos` leer). Weitere Aufgabe = eine Zeile hier plus ein Test.
ALTER_SCHWELLE_H = 24             # Vorschlag Auftrag #2531; Takt der PO-Aufgabe 30 min -> 24 h = 48 ausgefallene Laeufe
WINDOWS_AUFGABEN = (
    {"name": "PO-Ablage-Sicherung", "max_alter_h": ALTER_SCHWELLE_H, "harmlos": (),
     "hinweise": {2: "Sicherung misslungen, Ziel fehlt oder Kopie fehlerhaft",
                  3: "Ablage belegt; einmalig harmlos, dauerhaft heißt: keine Sicherung",
                  4: "Ablage in Wartung (Rückspiel läuft oder Sperrdatei verwaist); bleibt es stehen, läuft keine Sicherung"}},
)
AUFGABEN_NAME_MUSTER = re.compile(r"[A-Za-z0-9 ._-]{1,80}")   # Schreibgrenze: kein Anfuehrungszeichen, `$`, Semikolon, `\`
ANMELDE_WARTEZEIT_MIN = 60        # (BAUCH) zwei Takte a 30 min; StartWhenAvailable=False (gemessen 2026-11-18)
PS_ZEIT_S = 30                    # (BAUCH) gemessen 1,8-2,3 s (2026-11-18), Faktor ueber zehn fuer kalten Start
UHR_TOLERANZ_S = 300             # ⚠ BAUCH, Uhr-Abweichung zwischen Aufgabenplanung und Python; darueber (letzte Laufzeit in der Zukunft) nicht messbar
FEHLT_KENNUNG = "CmdletizationQuery_NotFound"     # Teilstring der Fehlerkennung von Get-ScheduledTask (gemessen)
# Bedeutung von `LastTaskResult` (Microsoft: Task Scheduler error and success constants; Abruf 2026-11-18)
ERG_KEIN_FEHLER = frozenset({0, 0x41300, 0x41302, 0x41308})     # in Ordnung / bereit / deaktiviert (State bewertet) / ereignisgesteuert
ERG_LAEUFT = frozenset({0x41301, 0x41325})                      # laeuft gerade / angefragt: Ergebnis nicht bewertbar
ERG_NIE = 0x41303                                               # noch nie gelaufen
ERG_BEENDET = 0x41306                                           # vom Benutzer beendet
ERG_OHNE_ZEITPLAN = frozenset({0x41304, 0x41305, 0x41307})      # kein gueltiger Zeitplan mehr

ERLAUBTE_DOCKER = ("ps", "inspect")     # Lese-Verben, alles andere wird am Aufruf abgelehnt
ERLAUBTE_SC = ("query",)


class NichtMessbar(Exception):
    """Abruf an der Systemgrenze gescheitert; der Text ist die Ursache (kommt als Warnung, nie als 0)."""


# --------------------------------------------------------------------------- #
# Aussenwelt
# --------------------------------------------------------------------------- #
def abfrage_text(namen):
    """Fester PowerShell-Text (nur lesend: Get-ScheduledTask, Get-ScheduledTaskInfo, Get-Process, ConvertTo-Json).
    Nur einfache Anfuehrungszeichen (doppelte werden beim Uebergeben an powershell.exe verstuemmelt). Namen muessen
    AUFGABEN_NAME_MUSTER erfuellen, sonst bricht schon der Aufbau ab."""
    namen = list(namen)
    for n in namen:
        if not isinstance(n, str) or not AUFGABEN_NAME_MUSTER.fullmatch(n):
            raise ValueError("Aufgabenname nicht erlaubt: %r" % (n,))
    liste = ",".join("'%s'" % n for n in namen)
    return (
        "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "$a=$null;"
        "try{$s=(Get-Process -Id $PID).SessionId;"
        "$x=Get-Process -Name explorer|Where-Object{$_.SessionId -eq $s}|Sort-Object StartTime|Select-Object -First 1;"
        "$a=$x.StartTime.ToUniversalTime().ToString('s')+'Z'}catch{$a=$null};"
        "$r=@();"
        "foreach($n in @(" + liste + ")){"
        "$o=[ordered]@{name=$n;status='ok';zustand=$null;aktiv=$null;batterie_sperre=$null;letzte=$null;ergebnis=$null;fehler=$null};"
        "try{$t=@(Get-ScheduledTask -TaskName $n);"
        "if($t.Count -ne 1){throw ('Aufgabe nicht eindeutig: '+$t.Count+' Treffer')};"
        "$t=$t[0];$i=Get-ScheduledTaskInfo -InputObject $t;"
        "$o.zustand=[string]$t.State;$o.aktiv=[bool]$t.Settings.Enabled;"
        "$o.batterie_sperre=[bool]$t.Settings.DisallowStartIfOnBatteries;"
        "$o.ergebnis=[int64]$i.LastTaskResult;"
        "if($i.LastRunTime -and $i.LastRunTime.Year -gt 2000){$o.letzte=$i.LastRunTime.ToUniversalTime().ToString('s')+'Z'}"
        "}catch{"
        "if($_.FullyQualifiedErrorId -like '*" + FEHLT_KENNUNG + "*'){$o.status='fehlt'}"
        "else{$o.status='fehler';$o.fehler=[string]$_.Exception.Message}};"
        "$r+=[pscustomobject]$o};"
        "@{anmeldung=$a;aufgaben=$r}|ConvertTo-Json -Depth 4 -Compress"
    )


# Ein Dach E3: zweiter fester Lese-Text. Takt ausschliesslich aus Triggers,
# keine Namensparameter und keine Schreib-Verben. JSON-Tiefe 6 umfasst Trigger.
AUFGABEN_LISTE_PS = (
    "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    "$r=@(Get-ScheduledTask|Where-Object{$_.TaskName -match '^(KS|KS_|PO-)'}|ForEach-Object{"
    "$t=$_;$i=Get-ScheduledTaskInfo -InputObject $t;"
    "$l=$null;$n=$null;"
    "if($i.LastRunTime -and $i.LastRunTime.Year -gt 2000){$l=$i.LastRunTime.ToUniversalTime().ToString('s')+'Z'};"
    "if($i.NextRunTime -and $i.NextRunTime.Year -gt 2000){$n=$i.NextRunTime.ToUniversalTime().ToString('s')+'Z'};"
    "[ordered]@{name=$t.TaskName;pfad=$t.TaskPath;status='ok';zustand=[string]$t.State;"
    "aktiv=[bool]$t.Settings.Enabled;letzte=$l;naechste=$n;ergebnis=[int64]$i.LastTaskResult;"
    "takt=@($t.Triggers|ForEach-Object{[ordered]@{art=$_.CimClass.CimClassName;"
    "intervall=$_.Repetition.Interval;start=$_.StartBoundary;aktiv=$_.Enabled}})}});"
    "@{aufgaben=$r}|ConvertTo-Json -Depth 6 -Compress"
)


def _ps_argv(namen):
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", abfrage_text(namen)]


def nur_lesen(argv):
    """Schreibgrenze fuer Kindprozesse: `docker ps|inspect`, `sc query`, die unten
    festgelegten `schtasks /query`-Aufrufe und zwei feste PowerShell-Formen:
    `_ps_argv` mit den Namen aus WINDOWS_AUFGABEN und die feste Listenform
    AUFGABEN_LISTE_PS fuer Praefixe KS, KS_, PO- (jeweils Argumentgleichheit
    Zeichen fuer Zeichen). Alles andere ist ein Programmfehler."""
    programm = os.path.basename(str(argv[0])).lower()
    verb = str(argv[1]) if len(argv) > 1 else ""
    if programm in ("docker", "docker.exe") and verb in ERLAUBTE_DOCKER:
        return
    if programm in ("sc", "sc.exe") and verb in ERLAUBTE_SC:
        return
    if programm in ("schtasks", "schtasks.exe") and list(argv[1:]) in (
            ["/query", "/tn", "KS_cockpit_glance"], ["/query", "/tn", "KS_cockpit_takt"]):
        return
    if programm in ("powershell", "powershell.exe") and len(argv) == 5 and \
            [str(a) for a in argv[1:]] in (
                _ps_argv([a["name"] for a in WINDOWS_AUFGABEN])[1:],
                ["-NoProfile", "-NonInteractive", "-Command", AUFGABEN_LISTE_PS]):
        return
    raise ValueError("nicht lesender Aufruf abgelehnt: %s" % " ".join(map(str, argv[:3])))


class Aussen:
    """Alle Zugriffe auf Docker, Windows-Dienste, HTTP, Prometheus, GitHub und Platten."""

    def jetzt(self):
        return datetime.datetime.now(datetime.timezone.utc)

    # -- Nahtstellen (Tests ersetzen sie) ------------------------------------
    def _prozess(self, argv, zeit):
        return subprocess.run(argv, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=zeit, stdin=subprocess.DEVNULL, **verborgen_kwargs())

    def _http(self, methode, url, zeit, body=False):
        """Ein GET; Rueckgabe (Code, Daten, Sekunden). Nicht erreichbar: URLError/OSError (Aufrufer faengt)."""
        if methode != "GET":
            raise ValueError("nur GET erlaubt, nicht %s" % methode)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # lokale Adressen, nie ueber Proxy
        t0 = time.monotonic()
        try:
            with opener.open(urllib.request.Request(url, method="GET"), timeout=zeit) as antwort:  # noqa: S310 - Lokale Monitoring-Endpunkte aus eigener Konfiguration
                code = antwort.status
                daten = antwort.read() if body else b""
        except urllib.error.HTTPError as exc:
            code, daten = exc.code, b""
            exc.close()
        return code, daten, time.monotonic() - t0

    def gh(self, *args):
        """Eine gh-Abfrage ueber die Naht von ticket_sitzung (endet bei Fehler mit SystemExit). Nur `api <Pfad>`."""
        if len(args) != 2 or args[0] != "api" or str(args[1]).startswith("-"):
            raise ValueError("nur `gh api <Pfad>` (GET) erlaubt: %r" % (args,))
        import ticket_sitzung as ts
        return ts._gh(*args)

    def plattenplatz(self, laufwerk):
        gesamt, _belegt, frei = shutil.disk_usage(laufwerk + "\\")
        return gesamt, frei

    # -- Abrufe mit Ursache ---------------------------------------------------
    def http_get(self, url, zeit=HTTP_ZEIT_S, body=False):
        """(Code|None, Sekunden|None, Fehlertext, Daten). Code None = nicht erreicht, Ursache im Text."""
        try:
            code, daten, sek = self._http("GET", url, zeit, body)
        except TimeoutError:
            return None, None, "Zeitgrenze %g s" % zeit, b""
        except urllib.error.URLError as exc:
            ursache = exc.reason if isinstance(exc.reason, BaseException) else exc
            if isinstance(ursache, TimeoutError):
                return None, None, "Zeitgrenze %g s" % zeit, b""
            return None, None, _ursache(ursache), b""
        except (OSError, http.client.HTTPException) as exc:     # u. a. RemoteDisconnected, IncompleteRead
            return None, None, _ursache(exc), b""
        return code, sek, "", daten

    def prom(self, pfad, **params):
        """Ein lesender Prometheus-Aufruf; Rueckgabe `data`. Scheitern = NichtMessbar mit Ursache."""
        url = PROMETHEUS_URL.rstrip("/") + "/api/v1/" + pfad
        if params:
            url += "?" + urllib.parse.urlencode(params)
        code, _sek, fehler, daten = self.http_get(url, HTTP_ZEIT_S, body=True)
        if code is None:
            raise NichtMessbar("Prometheus nicht erreichbar: %s" % fehler)
        if code != 200:
            raise NichtMessbar("Prometheus antwortet mit HTTP %s" % code)
        try:
            antwort = json.loads(daten.decode("utf-8"))
        except ValueError as exc:
            raise NichtMessbar("Prometheus-Antwort unlesbar (%s)" % exc) from None
        if not isinstance(antwort, dict) or antwort.get("status") != "success" or "data" not in antwort:
            raise NichtMessbar("Prometheus-Antwort ohne success")
        return antwort["data"]

    def docker_behaelter(self):
        """{Name: {zustand, health, status}} der Compose-Gruppe; NichtMessbar mit Ursache."""
        argv = ["docker", "ps", "-a", "--filter", "label=com.docker.compose.project=" + DOCKER_PROJEKT,
                "--format", "{{json .}}"]
        p = self._docker(argv)
        behaelter = {}
        for zeile in p.stdout.splitlines():
            if not zeile.strip():
                continue
            try:
                d = json.loads(zeile)
                status = str(d.get("Status", ""))
                health = str(d.get("HealthStatus") or "").lower()
                if health in ("", "none"):
                    m = re.search(r"\((unhealthy|healthy|health: starting)\)", status)
                    health = m.group(1) if m else "none"
                behaelter[str(d["Names"])] = {"zustand": str(d["State"]).lower(), "health": health, "status": status}
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                raise NichtMessbar("Docker-Ausgabe unlesbar (%s)" % exc) from None
        return behaelter

    def docker_startzeiten(self, namen):
        """{Name: Startzeit (UTC)} ueber `docker inspect` (nur State.StartedAt)."""
        argv = ["docker", "inspect", "--format", "{{.Name}}|{{.State.StartedAt}}", *namen]
        p = self._docker(argv)
        zeiten = {}
        for zeile in p.stdout.splitlines():
            name, _, roh = zeile.strip().partition("|")
            zeit = _zeit_parsen(roh)
            if name and zeit:
                zeiten[name.lstrip("/")] = zeit
        return zeiten

    def _docker(self, argv):
        nur_lesen(argv)
        try:
            p = self._prozess(argv, DOCKER_ZEIT_S)
        except FileNotFoundError:
            raise NichtMessbar("docker nicht ausführbar") from None
        except subprocess.TimeoutExpired:
            raise NichtMessbar("Zeitgrenze %d s" % DOCKER_ZEIT_S) from None
        except (OSError, subprocess.SubprocessError) as exc:      # z. B. PermissionError beim Prozessstart
            raise NichtMessbar("docker nicht startbar: %s" % _ursache(exc)) from None
        if p.returncode != 0:
            raise NichtMessbar("docker %s endete mit Exit %s: %s" % (argv[1], p.returncode, _erste_zeile(p.stderr or p.stdout)))
        return p

    def windows_dienste(self):
        """{Dienstname: (Statuscode, Statuswort)} aller Windows-Dienste (`sc query`), nur `actions.runner.*`."""
        argv = ["sc.exe", "query", "type=", "service", "state=", "all"]
        nur_lesen(argv)
        try:
            p = self._prozess(argv, SC_ZEIT_S)
        except FileNotFoundError:
            raise NichtMessbar("sc nicht ausführbar") from None
        except subprocess.TimeoutExpired:
            raise NichtMessbar("Zeitgrenze %d s" % SC_ZEIT_S) from None
        except (OSError, subprocess.SubprocessError) as exc:
            raise NichtMessbar("sc nicht startbar: %s" % _ursache(exc)) from None
        if p.returncode != 0:
            raise NichtMessbar("sc query endete mit Exit %s" % p.returncode)
        return dienste_aus_sc(p.stdout)

    def windows_aufgaben(self, namen):
        """(anmeldung|None, [Eintrag]) der benannten Windows-Aufgaben (ein fester, lesender PowerShell-Aufruf).
        Eintrag: {name, status ok|fehlt|fehler, zustand, aktiv, batterie_sperre, letzte, ergebnis, fehler}."""
        argv = _ps_argv(namen)
        nur_lesen(argv)
        try:
            p = self._prozess(argv, PS_ZEIT_S)
        except FileNotFoundError:
            raise NichtMessbar("powershell nicht ausführbar") from None
        except subprocess.TimeoutExpired:
            raise NichtMessbar("Zeitgrenze %d s" % PS_ZEIT_S) from None
        except (OSError, subprocess.SubprocessError) as exc:
            raise NichtMessbar("powershell nicht startbar: %s" % _ursache(exc)) from None
        if p.returncode != 0:
            raise NichtMessbar("powershell endete mit Exit %s: %s" % (p.returncode, _erste_zeile(p.stderr or p.stdout)))
        return aufgaben_aus_json(p.stdout, namen)

    def cockpit_aufgabe(self, name):
        """E209/E211: nur Existenz lesen, keine neue Altersregel für Aufgaben."""
        argv = ["schtasks", "/query", "/tn", name]
        nur_lesen(argv)
        try:
            p = self._prozess(argv, SC_ZEIT_S)  # 10 s: bestehende lokale Abfragegrenze.
        except (OSError, subprocess.SubprocessError) as exc:
            raise NichtMessbar(f"{name}: {exc}") from exc
        if p.returncode not in (0, 1):
            raise NichtMessbar(f"{name}: schtasks Exit {p.returncode}: {p.stderr}")
        return p.returncode == 0

    def cockpit_daten(self):
        """V9/E211: reine Dateilesung; gleiches Ausgabeort-Verfahren wie Sammler.

        Betroffen: ADRESSEN/pruefe_adressen und lauf -> Frische -> melden;
        Leser: worker_start-Fallschlüssel (0, cockpit-daten, quellen).
        Quellenbestand: cockpit_erzeuger.QUELLEN (nur Konstantenimport);
        index.quellen bezeichnet nur den letzten, ggf. teilweisen Lauf.
        WINDOWS_AUFGABEN/bewerte_aufgabe, Browser/Z2/Z3/Z5: unberührt.
        """
        gesetzt = os.environ.get("KS_COCKPIT_ORDNER")
        if gesetzt:
            ziel = Path(gesetzt).resolve()
        else:
            import ablage_zustand
            ziel = (Path(ablage_zustand.ordner()) / "cockpit").resolve()
        daten = ziel / "assets/daten"
        index = daten / "index.json"
        if not index.exists():
            return {"ausgabeort": ziel.is_dir(), "index": None, "quellen": {}}
        try:
            from cockpit_erzeuger import QUELLEN

            i = json.loads(index.read_text(encoding="utf-8"))
            quellen = {}
            quellen_fehler = {}
            # E16/V21: alle 15 Quellen aus dem Sammler-Bestand prüfen, nicht
            # nur den letzten Handlauf. Zusätzliche beauftragte Quellen (test)
            # bleiben enthalten; ein Teilindex kann keine alte Hülle verdecken.
            for q in dict.fromkeys((*QUELLEN, *i["quellen"])):
                if not isinstance(q, str) or not re.fullmatch(r"[a-z_]+", q):
                    raise ValueError("ungültiger Quellenname")
                # Eine defekte Hülle darf lesbare, veraltete Quellen nicht
                # verdecken. Optionales Diagnosefeld, kein Ersatz-Datensatz.
                try:
                    quellen[q] = json.loads((daten / (q + ".json")).read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    quellen_fehler[q] = f"{type(exc).__name__}: {exc}"
            return {"ausgabeort": True, "index": i, "quellen": quellen,
                    "quellen_fehler": quellen_fehler}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise NichtMessbar(f"Cockpit-Dateien nicht lesbar: {exc}") from exc


def _erste_zeile(text):
    zeilen = [z.strip() for z in (text or "").splitlines() if z.strip()]
    return zeilen[0][:200] if zeilen else "ohne Ausgabe"


def _ursache(exc):
    if isinstance(exc, ConnectionRefusedError):
        return "Verbindung verweigert"
    text = str(exc).strip()
    return "%s%s" % (type(exc).__name__, ": " + text[:120] if text else "")


def _zeit_parsen(roh):
    """Docker-Zeit `2026-11-14T14:00:14.390156955Z` -> aware UTC (Nanosekunden werden auf Mikrosekunden gekuerzt)."""
    m = re.match(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?Z?$", roh.strip())
    if not m or m.group(1).startswith("0001"):     # 0001-01-01: Behaelter nie gestartet
        return None
    mikro = (m.group(2) or "0")[:6].ljust(6, "0")
    try:
        return datetime.datetime.fromisoformat("%s.%s+00:00" % (m.group(1), mikro))
    except ValueError:
        raise NichtMessbar("Startzeit unlesbar (%r)" % roh.strip()[:40]) from None


def dienste_aus_sc(text):
    """`sc query`-Ausgabe -> {Name: (Code, Wort)}; nur Dienste `actions.runner.*`. Gemessen nur mit englischer `sc`-Ausgabe; gelesen werden die Statuswoerter (RUNNING, STOPPED, ...), nicht die Bezeichner davor. Unlesbar = NichtMessbar."""
    dienste, gesehen = {}, 0
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        name = re.search(r"SERVICE_NAME:\s*(\S+)", block)
        status = re.search(r":\s*(\d+)\s+(STOPPED|START_PENDING|STOP_PENDING|RUNNING|CONTINUE_PENDING|"
                           r"PAUSE_PENDING|PAUSED)\b", block)
        if name and name.group(1).lower().startswith(RUNNER_DIENST_PRAEFIX):
            gesehen += 1
            if status:
                dienste[name.group(1)] = (int(status.group(1)), status.group(2))
    if not dienste:
        raise NichtMessbar("keine Runner-Dienste `actions.runner.*` in der `sc query`-Ausgabe gefunden "
                           "(Ausgabe unlesbar oder keine eingerichtet)")
    if len(dienste) != gesehen:
        raise NichtMessbar("`sc query`-Ausgabe unlesbar: bei %d von %d Runner-Diensten fehlt der Zustand"
                           % (gesehen - len(dienste), gesehen))
    return dienste


def _ps_zeit(roh):
    """`2026-11-18T16:32:01Z` -> aware UTC; None = leer; anderes = NichtMessbar."""
    if roh is None:
        return None
    if not isinstance(roh, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", roh):
        raise NichtMessbar("Zeitangabe unlesbar (%r)" % (str(roh)[:40],))
    try:
        return datetime.datetime.fromisoformat(roh[:-1] + "+00:00")
    except ValueError:
        raise NichtMessbar("Zeitangabe unlesbar (%r)" % roh[:40]) from None


def aufgaben_aus_json(text, namen):
    """PowerShell-Ausgabe -> (Anmeldezeit|None, {Name: Eintrag}); jede Abweichung vom Vertrag = NichtMessbar mit Ursache."""
    try:
        daten = json.loads(text)
    except ValueError as exc:
        raise NichtMessbar("PowerShell-Ausgabe kein JSON (%s)" % exc) from None
    if not isinstance(daten, dict) or "aufgaben" not in daten:
        raise NichtMessbar("PowerShell-Ausgabe ohne `aufgaben`")
    liste = daten["aufgaben"]
    if isinstance(liste, dict):
        liste = [liste]
    if liste is None:
        liste = []
    if not isinstance(liste, list):
        raise NichtMessbar("PowerShell-Ausgabe: `aufgaben` ist keine Liste")
    anmeldung = _ps_zeit(daten.get("anmeldung"))
    eintraege = {}
    for r in liste:
        if not isinstance(r, dict) or not isinstance(r.get("name"), str) or r.get("status") not in ("ok", "fehlt", "fehler"):
            raise NichtMessbar("PowerShell-Ausgabe: unbrauchbarer Aufgaben-Eintrag (%s)" % str(r)[:80])
        eintraege[r["name"]] = r
    if set(eintraege) != set(namen):
        raise NichtMessbar("PowerShell-Ausgabe nennt andere Aufgaben als angefragt (%s)" % ", ".join(sorted(eintraege))[:120])
    return anmeldung, eintraege


# --------------------------------------------------------------------------- #
# Ergebnis
# --------------------------------------------------------------------------- #
def _minute(zeit):
    if isinstance(zeit, (int, float)):
        zeit = datetime.datetime.fromtimestamp(zeit, datetime.timezone.utc)
    return zeit.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M")


class Ergebnis:
    def __init__(self, stunden, jetzt, nur_pruefen):
        self.stunden = stunden
        self.bis = _minute(jetzt)
        self.nur_pruefen = nur_pruefen
        self.zaehlung = {"dienste_ok": 0, "dienste_gestoert": 0, "nicht_messbar": 0, "ausfall_unter_schwelle": 0}
        self.uebersprungen = []
        self.melden = []
        self.warnungen = []

    def stoerung(self, grund, detail, text, wert=None, grenze=None, quelle=None, **extra):
        eintrag = {"nr": 0, "grund": grund, "detail": detail, "wert": wert, "grenze": grenze, "quelle": quelle,
                   "text": text}
        eintrag.update(extra)
        self.melden.append(eintrag)

    def info(self, grund, detail, zeit=""):
        self.uebersprungen.append({"nr": 0, "grund": grund, "detail": detail, "zeit": zeit})

    def nicht_messbar(self, text):
        self.zaehlung["nicht_messbar"] += 1
        self.warnungen.append({"text": text})

    def hinweis(self, text):
        self.warnungen.append({"text": text})

    def als_dict(self):
        return {"routine": "systemzustand", "fenster": {"stunden": self.stunden, "bis": self.bis},
                "nur_pruefen": self.nur_pruefen, "zaehlung": dict(self.zaehlung), "geraeumt": [],
                "uebersprungen": self.uebersprungen, "melden": self.melden, "warnungen": self.warnungen,
                "eingeschraenkt": [{"quelle": "Messungen", "grund": "nicht messbar",
                    "auswirkung": "%d Messungen nicht ausgeführt" % self.zaehlung["nicht_messbar"]}]
                if self.zaehlung["nicht_messbar"] else []}


# --------------------------------------------------------------------------- #
# P1 Docker
# --------------------------------------------------------------------------- #
def docker_zustand(b):
    """Lesbarer Stoerungszustand eines Behaelters oder None (laeuft, nicht unhealthy)."""
    z = b["zustand"]
    if z == "running":
        return "unhealthy" if b["health"] == "unhealthy" else None
    if z == "restarting":
        return "startet-neu"
    if z == "paused":
        return "pausiert"
    return "beendet"      # exited, dead, created, removing


def pruefe_docker(aussen, e, jetzt, fenster_s):
    """Gibt die Menge der Behaelter zurueck, die als Stoerung gemeldet sind (P2 nennt dieselbe Ursache nicht doppelt)."""
    try:
        behaelter = aussen.docker_behaelter()
    except NichtMessbar as exc:
        e.nicht_messbar("Docker: nicht messbar (%s)" % exc)
        return set()
    gestoert = set()
    for name in ERWARTETE_BEHAELTER:
        if name not in behaelter:
            gestoert.add(name)
            e.stoerung("dienst-fehlt", "docker:" + name, "Behälter %s fehlt in `docker ps -a` ganz." % name,
                       wert="fehlt", grenze="vorhanden", quelle="docker ps")
            e.zaehlung["dienste_gestoert"] += 1
            continue
        zustand = docker_zustand(behaelter[name])
        if zustand is None:
            e.zaehlung["dienste_ok"] += 1
            continue
        gestoert.add(name)
        e.stoerung("dienst-aus", "docker:%s|%s" % (name, zustand),
                   "Behälter %s: %s (Docker-Status: %s)." % (name, zustand, behaelter[name]["status"] or "?"),
                   wert=zustand, grenze="running", quelle="docker ps")
        e.zaehlung["dienste_gestoert"] += 1
    for name in sorted(set(behaelter) - set(ERWARTETE_BEHAELTER)):
        e.hinweis("Docker: unbekannter zusätzlicher Behälter %s im Projekt %s (nicht geprüft)" % (name, DOCKER_PROJEKT))
    laufende = [n for n in ERWARTETE_BEHAELTER if n in behaelter and n not in gestoert]
    if laufende:
        try:
            zeiten = aussen.docker_startzeiten(laufende)
        except NichtMessbar as exc:
            e.nicht_messbar("Docker: Startzeiten nicht messbar (%s)" % exc)
            return gestoert
        for name in laufende:
            start = zeiten.get(name)
            if start is None:
                e.nicht_messbar("Docker: Startzeit von %s nicht messbar (nicht in der `docker inspect`-Antwort)" % name)
            elif (jetzt - start).total_seconds() <= fenster_s:
                e.info("neu-gestartet", "docker:" + name, _minute(start))
    return gestoert


# --------------------------------------------------------------------------- #
# P2 Antwort-Adressen
# --------------------------------------------------------------------------- #
def pruefe_adressen(aussen, e, docker_gestoert):
    for dienst, url, behaelter in ADRESSEN:
        if dienst == "cockpit-glance":
            try:
                vorhanden = aussen.cockpit_aufgabe("KS_cockpit_glance")
            except NichtMessbar as exc:
                e.nicht_messbar(f"cockpit-glance: nicht messbar ({exc})")
                continue
            if not vorhanden:
                e.nicht_messbar("cockpit-glance: nicht messbar (Aufgabe fehlt, nicht in Betrieb)")
                continue
        if behaelter in docker_gestoert:
            e.info("folge-von-dienst-aus", dienst)
            continue
        code, sek, fehler, _ = aussen.http_get(url)
        if code is None:
            e.stoerung("antwortet-nicht", dienst, "%s antwortet nicht (%s)." % (dienst, fehler),
                       wert=fehler, grenze=HTTP_ZEIT_S, quelle="http " + url)
            e.zaehlung["dienste_gestoert"] += 1
        elif code != 200:
            e.stoerung("antwort-fehler", "%s|%s" % (dienst, code), "%s antwortet mit HTTP %s statt 200." % (dienst, code),
                       wert=code, grenze=200, quelle="http " + url)
            e.zaehlung["dienste_gestoert"] += 1
        elif sek > LANGSAM_S:
            e.stoerung("langsam", dienst, "%s antwortet, aber langsam: %.1f s (Grenze %g s)." % (dienst, sek, LANGSAM_S),
                       wert=round(sek, 2), grenze=LANGSAM_S, quelle="http " + url)
            e.zaehlung["dienste_gestoert"] += 1
        else:
            e.zaehlung["dienste_ok"] += 1


# --------------------------------------------------------------------------- #
# P3 Prometheus-Verlauf
# --------------------------------------------------------------------------- #
def dauer_s(text):
    """`15s`, `1m30s`, `500ms` -> Sekunden; None, wenn nichts erkannt wird."""
    teile = re.findall(r"(\d+(?:\.\d+)?)(ms|s|m|h)", text or "")
    if not teile:
        return None
    faktor = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
    return sum(float(z) * faktor[einheit] for z, einheit in teile)


def konfig_lesen(data):
    """`/api/v1/status/config` -> {Job: {"intervall": s, "timeout": s}} (Job ohne eigenen Wert erbt den globalen)."""
    text = str(data.get("yaml", "")) if isinstance(data, dict) else ""
    glob = re.search(r"^global:\n((?:[ \t]+.*\n?)+)", text, re.M)
    block = glob.group(1) if glob else ""

    def feld(txt, name):
        m = re.search(r"^[ \t]+%s: (\S+)" % name, txt, re.M)
        return dauer_s(m.group(1)) if m else None
    std = {"intervall": feld(block, "scrape_interval"), "timeout": feld(block, "scrape_timeout")}
    jobs = {}
    for teil in re.split(r"^- job_name: ", text, flags=re.M)[1:]:
        name = teil.split("\n", 1)[0].strip().strip("'\"")
        jobs[name] = {"intervall": feld(teil, "scrape_interval") or std["intervall"],
                      "timeout": feld(teil, "scrape_timeout") or std["timeout"]}
    return jobs


def zahl(roh):
    """Prometheus-Wert (String oder Zahl) -> endliche Zahl, sonst None (NaN, Inf, nicht numerisch)."""
    try:
        z = float(roh)
    except (TypeError, ValueError, OverflowError):
        return None
    return z if math.isfinite(z) else None


def serien_schluessel(metriken, label="job"):
    """Schluessel je Serie: das Label, bei mehreren Serien desselben Labelwerts `<wert>@<instance>`,
    damit nichts still ueberschrieben wird. Serie ohne Label = NichtMessbar."""
    werte = []
    for m in metriken:
        if not isinstance(m, dict) or not m.get(label):
            raise NichtMessbar("Prometheus-Serie ohne Label `%s`" % label)
        werte.append(str(m[label]))
    erg = []
    for m, w in zip(metriken, werte):
        erg.append(w if werte.count(w) == 1 else "%s@%s" % (w, m.get("instance", "?")))
    if len(set(erg)) != len(erg):
        raise NichtMessbar("Prometheus-Serien nicht unterscheidbar (gleiches `%s` und `instance`)" % label)
    return erg


def basis_name(ziel):
    return ziel.split("@", 1)[0]


def _jobs_ohne_serie(konfig, schluessel):
    """Konfig-Jobs, zu denen die Antwort gar keine Serie (auch nicht `job@instance`) enthaelt."""
    vorhanden = {basis_name(k) for k in schluessel}
    return {j for j in konfig if j not in vorhanden}


def ergebnis_liste(data):
    if not isinstance(data, dict) or not isinstance(data.get("result"), list):
        raise NichtMessbar("Prometheus-Antwort ohne `result`-Liste")
    return data["result"]


def vektor(aussen, abfrage, label="job"):
    """Instant-Abfrage -> {Schluessel: Zahl|None}. None = Wert fehlt im Eintrag oder ist NaN/Inf/nicht numerisch."""
    serien = ergebnis_liste(aussen.prom("query", query=abfrage))
    schluessel = serien_schluessel([r.get("metric") if isinstance(r, dict) else None for r in serien], label)
    erg = {}
    for k, r in zip(schluessel, serien):
        v = r.get("value")
        erg[k] = zahl(v[1]) if isinstance(v, (list, tuple)) and len(v) == 2 else None
    return erg


def abschnitte_aus_werten(werte):
    """[[t, "0"|"1"], ...] -> Abschnitte aufeinanderfolgender Null-Minuten [{von, bis, minuten, ts_bis}].
    Fehlende Punkte (PC aus) sind keine Nullen und trennen Abschnitte."""
    erg, laufend = [], None
    for t, wert in werte:
        t = float(t)
        if str(wert) == "0":
            if laufend is not None and t - laufend[1] == STEP_S:
                laufend[1] = t
                laufend[2] += 1
            else:
                if laufend is not None:
                    erg.append(laufend)
                laufend = [t, t, 1]
        elif laufend is not None:
            erg.append(laufend)
            laufend = None
    if laufend is not None:
        erg.append(laufend)
    return [{"von": _minute(a), "bis": _minute(b), "minuten": n, "ts_bis": b} for a, b, n in erg]


def zeitspannen_lesen(aussen, start, ende):
    """query_range -> {Ziel: [[t, "0"|"1"], ...]}; unlesbare Punkte = NichtMessbar (nie still weglassen)."""
    serien = ergebnis_liste(aussen.prom("query_range", query="min_over_time(up[1m])", start=start, end=ende,
                                        step=STEP_S))
    schluessel = serien_schluessel([r.get("metric") if isinstance(r, dict) else None for r in serien])
    erg = {}
    for k, r in zip(schluessel, serien):
        punkte = r.get("values")
        if not isinstance(punkte, list):
            raise NichtMessbar("Zeitreihe %s ohne `values`-Liste" % k)
        sauber = []
        for pt in punkte:
            t = zahl(pt[0]) if isinstance(pt, (list, tuple)) and len(pt) == 2 else None
            v = zahl(pt[1]) if t is not None else None
            if t is None or abs(t) > 4e9 or v not in (0.0, 1.0):
                raise NichtMessbar("Zeitreihe %s enthaelt einen unlesbaren Punkt (%r)" % (k, pt))
            sauber.append([t, "0" if v == 0.0 else "1"])
        erg[k] = sorted(sauber)
    return erg


def pruefe_verlauf(aussen, e, jetzt, stunden):
    fenster_s = round(stunden * 3600)
    fenster = "%ds" % fenster_s
    ende = int(jetzt.timestamp()) // STEP_S * STEP_S           # Gitter auf vollen UTC-Minuten
    start = ende - fenster_s // STEP_S * STEP_S
    try:
        konfig = konfig_lesen(aussen.prom("status/config"))
    except NichtMessbar as exc:
        e.nicht_messbar("Prometheus: nicht messbar (%s); Verlauf der Dienste nicht geprüft" % exc)
        return
    if not konfig:
        e.nicht_messbar("Prometheus: nicht messbar (Konfiguration nennt keine Scrape-Ziele)")
    # Ausfall-Sekunden = (Messungen - Messungen mit up=1) * Scrape-Intervall, ohne Teilabfrage `[26h:15s]`
    # (E1-Probe 2026-11-14: Teilabfrage 8,1 s, diese Form 0,5 s, gleiche Summe).
    try:
        anzahl = vektor(aussen, "count_over_time(up[%s])" % fenster)
        oben = vektor(aussen, "sum_over_time(up[%s])" % fenster)
    except NichtMessbar as exc:
        anzahl = oben = None
        e.nicht_messbar("Ausfall-Summen: nicht messbar (%s)" % exc)
    try:
        werte = zeitspannen_lesen(aussen, start, ende)
    except NichtMessbar as exc:
        werte = None
        e.nicht_messbar("Ausfall-Zeitspannen: nicht messbar (%s)" % exc)
    if anzahl is not None and not anzahl and not werte and werte is not None:
        e.nicht_messbar("Verlauf nicht messbar: Prometheus lieferte im Fenster weder Summen noch Zeitreihen")
    elif anzahl is not None:
        ziele = set(anzahl) | set(werte or {}) | _jobs_ohne_serie(konfig, set(anzahl) | set(werte or {}))
        for ziel in sorted(ziele):
            _ziel_verlauf(e, ziel, konfig, anzahl, oben, None if werte is None else werte.get(ziel), ende,
                          zeitreihen_fehlen_ganz=werte is None)
    try:
        q99 = vektor(aussen, "quantile_over_time(0.99, scrape_duration_seconds[%s])" % fenster)
    except NichtMessbar as exc:
        e.nicht_messbar("Scrape-Dauer: nicht messbar (%s)" % exc)
        return
    if not konfig and not q99:
        e.nicht_messbar("Scrape-Dauer: nicht messbar (Prometheus lieferte weder Ziele noch Werte)")
    for ziel in sorted(set(q99) | _jobs_ohne_serie(konfig, set(q99))):
        limit = (konfig.get(basis_name(ziel)) or {}).get("timeout")
        if ziel not in q99:
            e.nicht_messbar("Scrape-Dauer %s: nicht messbar (kein Wert in der Prometheus-Antwort)" % ziel)
        elif q99[ziel] is None:
            e.nicht_messbar("Scrape-Dauer %s: nicht messbar (Wert fehlt oder ist keine Zahl)" % ziel)
        elif not limit:
            e.nicht_messbar("Scrape-Dauer %s: nicht messbar (scrape_timeout nicht aus Prometheus lesbar)" % ziel)
        elif q99[ziel] >= LIMIT_ANTEIL * limit:
            e.stoerung("messung-am-limit", ziel,
                       "Die Messung des Ziels %s dauert im 99-%%-Wert %.1f s bei erlaubten %g s (ab %d %% gilt es als am Limit)."
                       % (ziel, q99[ziel], limit, round(LIMIT_ANTEIL * 100)),
                       wert=round(q99[ziel], 2), grenze=limit, quelle="prometheus",
                       zeitlimit_sekunden=limit, scrape_dauer_p99_sekunden=round(q99[ziel], 2))
            e.zaehlung["dienste_gestoert"] += 1


def _ziel_verlauf(e, ziel, konfig, anzahl, oben, werte, ende, zeitreihen_fehlen_ganz=False):
    """werte: [[t, "0"|"1"], ...] des Ziels oder None, wenn fuer dieses Ziel keine Zeitreihe vorliegt."""
    if ziel not in anzahl and not werte:
        e.nicht_messbar("%s: nicht messbar: keine Messpunkte im Fenster" % ziel)
        return
    if anzahl.get(ziel) is None or oben.get(ziel) is None:
        fehlt = "Anzahl der Messungen" if anzahl.get(ziel) is None else "Summe der erfolgreichen Messungen"
        e.nicht_messbar("%s: nicht messbar: %s fehlt in der Prometheus-Antwort oder ist keine Zahl" % (ziel, fehlt))
        return
    if anzahl[ziel] == 0 and not werte:
        e.nicht_messbar("%s: nicht messbar: keine Messpunkte im Fenster" % ziel)
        return
    intervall = (konfig.get(basis_name(ziel)) or {}).get("intervall")
    if not intervall:
        e.nicht_messbar("%s: nicht messbar: Scrape-Intervall nicht aus Prometheus lesbar" % ziel)
        return
    if anzahl[ziel] < 0 or oben[ziel] < 0 or oben[ziel] > anzahl[ziel]:
        e.nicht_messbar("%s: nicht messbar (Zählerstände unplausibel: Messungen=%g, davon erfolgreich=%g)"
                        % (ziel, anzahl[ziel], oben[ziel]))
        return
    summe_s = round((anzahl[ziel] - oben[ziel]) * intervall)
    if summe_s < AUSFALL_SCHWELLE_S:
        if summe_s > 0:
            e.zaehlung["ausfall_unter_schwelle"] += 1
        e.zaehlung["dienste_ok"] += 1
        return
    e.zaehlung["dienste_gestoert"] += 1
    gemeinsam = dict(summe_sekunden=summe_s, wert=summe_s, grenze=AUSFALL_SCHWELLE_S, quelle="prometheus")
    if not werte:
        # Summe ueber der Schwelle, aber keine Zeitreihe: Summe melden, Zeitspannen nicht messbar.
        # Schluessel `<Ziel>|ohne-zeitspanne` (eigener Schluessel, solange der Zustand anhaelt; kein Beginn/Ende bekannt).
        e.nicht_messbar("%s: Zeitspannen nicht messbar (%s)" % (
            ziel, "Abfrage der Zeitreihen fehlgeschlagen" if zeitreihen_fehlen_ganz and werte is None
            else "Prometheus lieferte für dieses Ziel keine Zeitreihe"))
        e.stoerung("ausfall-im-verlauf", "%s|ohne-zeitspanne" % ziel,
                   "%s war im Fenster zusammen %d Minuten ausgefallen (Schwelle %d Minuten); wann, ist nicht messbar."
                   % (ziel, round(summe_s / 60), AUSFALL_SCHWELLE_S // 60),
                   abschnitte=[], zeitspannen="nicht messbar", **gemeinsam)
        return
    abschnitte = abschnitte_aus_werten(werte)
    lang = [a for a in abschnitte if a["minuten"] >= ABSCHNITT_MIN_MINUTEN]
    einzeln = sum(1 for a in abschnitte if a["minuten"] < ABSCHNITT_MIN_MINUTEN)
    gemeinsam["einzelne_aussetzer"] = einzeln
    if not lang:
        e.stoerung("ausfall-im-verlauf", "%s|aussetzer" % ziel,
                   "%s hat im Fenster %d einzelne Aussetzer (zusammen %d Minuten, Schwelle %d Minuten), keiner ab %d Minuten am Stück."
                   % (ziel, einzeln, round(summe_s / 60), AUSFALL_SCHWELLE_S // 60, ABSCHNITT_MIN_MINUTEN),
                   abschnitte=[], **gemeinsam)
        return
    juengste = lang[-ABSCHNITTE_MAX:]
    for a in juengste:
        # laufend nur, wenn der Abschnitt an den juengsten Rasterpunkten (ende und ende-60 s) selbst noch 0 ist und
        # danach KEIN Punkt mehr kam (weder 1 noch Luecke bis jetzt: fehlende Punkte = PC aus = Trenner, kein Ausfall)
        offen = a["ts_bis"] >= ende - STEP_S and not any(float(t) > a["ts_bis"] for t, _v in werte)
        detail = "%s|laufend" % ziel if offen else "%s|bis %s" % (ziel, a["bis"])
        text = ("%s ist seit %s UTC ausgefallen und noch nicht wieder da (im Fenster %d Minuten)." % (ziel, a["von"], a["minuten"])
                if offen else
                "%s war von %s bis %s UTC ausgefallen (%d Minuten)." % (ziel, a["von"], a["bis"], a["minuten"]))
        extra = dict(gemeinsam)
        if len(lang) > len(juengste):
            extra["weitere_abschnitte"] = len(lang) - len(juengste)
        e.stoerung("ausfall-im-verlauf", detail, text,
                   abschnitte=[{"von": a["von"], "bis": a["bis"], "minuten": a["minuten"]}], **extra)


# --------------------------------------------------------------------------- #
# P4 Platten
# --------------------------------------------------------------------------- #
def platten_stufe(prozent_frei):
    if prozent_frei < PLATTE_DRINGEND_PROZENT:
        return "dringend", PLATTE_DRINGEND_PROZENT
    if prozent_frei < PLATTE_HINWEIS_PROZENT:
        return "hinweis", PLATTE_HINWEIS_PROZENT
    return None, None


def _volumes(aussen, abfrage):
    return vektor(aussen, abfrage, label="volume")


def pruefe_platten(aussen, e):
    frei_gesamt, quelle = {}, "prometheus"
    try:
        buchstaben = "".join(lw.rstrip(":") for lw in LAUFWERKE)
        frei = _volumes(aussen, 'windows_logical_disk_free_bytes{volume=~"[%s]:"}' % buchstaben)
        groesse = _volumes(aussen, 'windows_logical_disk_size_bytes{volume=~"[%s]:"}' % buchstaben)
        for lw in LAUFWERKE:
            f, g = frei.get(lw), groesse.get(lw)
            if f is None or g is None or g <= 0 or f < 0 or f > g:
                e.nicht_messbar("Platte %s nicht messbar (Prometheus liefert keinen brauchbaren Wert: frei=%r, Größe=%r)"
                                % (lw, f, g))
            else:
                frei_gesamt[lw] = (f, g)
    except NichtMessbar:
        quelle = "lokal"           # Systemgrenze: Prometheus aus -> shutil.disk_usage (P3 meldet den Ausfall selbst)
        for lw in LAUFWERKE:
            try:
                gesamt, frei = aussen.plattenplatz(lw)
            except (OSError, ValueError) as exc:
                e.nicht_messbar("Platte %s nicht messbar (%s)" % (lw, _ursache(exc)))
                continue
            if gesamt <= 0 or frei < 0 or frei > gesamt:
                e.nicht_messbar("Platte %s nicht messbar (lokale Werte unbrauchbar: frei=%r, Größe=%r)" % (lw, frei, gesamt))
                continue
            frei_gesamt[lw] = (frei, gesamt)
    for lw, (frei, gesamt) in frei_gesamt.items():
        roh = 100.0 * frei / gesamt           # Stufe aus dem ungerundeten Wert, gerundet wird nur fuer die Anzeige
        prozent = round(roh, 1)
        stufe, grenze = platten_stufe(roh)
        if stufe is None:
            e.zaehlung["dienste_ok"] += 1
            continue
        e.zaehlung["dienste_gestoert"] += 1
        e.stoerung("platte", "%s|%s" % (lw, stufe),
                   "Platte %s: nur noch %.1f %% frei (%s, Grenze %g %%; %.0f GB von %.0f GB; Quelle %s)."
                   % (lw, prozent, stufe, grenze, frei / 1e9, gesamt / 1e9, quelle),
                   wert=prozent, grenze=grenze, quelle=quelle, stufe=stufe)
    return bool(frei_gesamt)


# --------------------------------------------------------------------------- #
# P5 Runner
# --------------------------------------------------------------------------- #
def _gh_ursache(exc):
    text = str(exc.code if isinstance(exc, SystemExit) else exc)
    m = re.search(r"HTTP (\d{3})", text)
    if m:
        return m.group(1)
    if "ohne Antwort" in text:
        return "Zeitgrenze"
    if "nicht gefunden" in text:
        return "gh nicht gefunden"
    return " ".join(text.replace("ABBRUCH:", "").split())[:160]


def runner_von_github(aussen, pfad):
    """{Name: online?} oder NichtMessbar(Ursache); SystemExit der gh-Naht wird hier einzeln gefangen (Systemgrenze)."""
    try:
        roh = aussen.gh("api", pfad)
    except SystemExit as exc:
        raise NichtMessbar(_gh_ursache(exc)) from None
    except (OSError, subprocess.SubprocessError) as exc:
        raise NichtMessbar("gh nicht startbar: %s" % _ursache(exc)) from None
    try:
        liste = json.loads(roh)["runners"]
        if not isinstance(liste, list):
            raise TypeError("`runners` ist keine Liste")
        erg = {}
        for r in liste:
            # online -> True, offline -> False, alles andere (fehlt, unbekannt) -> None = Status nicht lesbar
            erg[str(r["name"])] = {"online": True, "offline": False}.get(r.get("status"))
        return erg
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise NichtMessbar("unlesbare Antwort (%s)" % exc) from None


def pruefe_runner(aussen, e):
    """Gibt zurueck, ob mindestens eine Quelle gemessen wurde."""
    lokal = None
    try:
        lokal = {n.rsplit(".", 1)[-1]: c for n, (c, _w) in aussen.windows_dienste().items()}
    except NichtMessbar as exc:
        e.nicht_messbar("Windows-Dienste: nicht messbar (%s)" % exc)
    github = {}
    from welle_merge import TICKET_REPO     # ausdruecklich, nie aus dem Arbeitsordner
    for gruppe, titel, pfad in (("repo", "Repo-Runner", "repos/%s/actions/runners?per_page=100" % TICKET_REPO),
                                ("org", "Organisations-Runner",
                                 "orgs/%s/actions/runners?per_page=100" % TICKET_REPO.split("/")[0])):
        try:
            github[gruppe] = runner_von_github(aussen, pfad)
        except NichtMessbar as exc:
            github[gruppe] = None
            zusatz = ""
            if str(exc) == "403":
                zusatz = ", Recht admin:org fehlt"
            lokal_org = ""
            if gruppe == "org" and lokal is not None:
                org = [c for n, c in lokal.items() if n.startswith(ORG_RUNNER_PRAEFIX)]
                lokal_org = "; lokal laufen %d von %d Diensten `%s*`" % (sum(1 for c in org if c == SC_LAEUFT), len(org),
                                                                          ORG_RUNNER_PRAEFIX)
            e.nicht_messbar("%s: nicht messbar (%s%s)%s" % (titel, exc, zusatz, lokal_org))
    if lokal is not None:
        for gruppe in ("repo", "org"):
            if github[gruppe] is not None:
                for n in sorted(n for n in lokal if n.startswith(ORG_RUNNER_PRAEFIX) == (gruppe == "org")):
                    if n not in github[gruppe]:
                        e.hinweis("Runner %s: lokaler Dienst vorhanden, bei GitHub (%s) nicht gelistet" % (n, gruppe))
    gemessen = lokal is not None or any(v is not None for v in github.values())
    for gruppe in ("repo", "org"):
        namen = set(github[gruppe] or {})
        if lokal is not None:
            namen |= {n for n in lokal if n.startswith(ORG_RUNNER_PRAEFIX) == (gruppe == "org")}
        for name in sorted(namen):
            dienst_aus = lokal is not None and name in lokal and lokal[name] != SC_LAEUFT
            gh_status = (github[gruppe] or {}).get(name, True)
            if gh_status is None:
                e.nicht_messbar("Runner %s: nicht messbar (GitHub liefert keinen lesbaren Status)" % name)
            gh_offline = gh_status is False
            if gh_offline and dienst_aus:
                zustand, text = "beides", "GitHub sieht ihn offline, und der lokale Dienst ist nicht gestartet"
            elif gh_offline:
                zustand = "github-offline"
                text = ("Dienst läuft, GitHub sieht ihn offline" if lokal is not None and name in lokal
                        else "GitHub sieht ihn offline (lokaler Dienst nicht gefunden oder nicht messbar)")
            elif dienst_aus:
                zustand, text = "dienst-gestoppt", "Der lokale Dienst ist nicht gestartet"
            else:
                if gh_status is not None:
                    e.zaehlung["dienste_ok"] += 1
                continue
            e.zaehlung["dienste_gestoert"] += 1
            e.stoerung("runner", "%s|%s" % (name, zustand), "Runner %s: %s." % (name, text),
                       wert=zustand, grenze="online und Dienst läuft", quelle="gh api + sc query")
    return gemessen


# --------------------------------------------------------------------------- #
# P6 Windows-Aufgaben (W6b)
# --------------------------------------------------------------------------- #
def _stunden(sekunden):
    return "%.1f" % (sekunden / 3600.0)


def bewerte_aufgabe(eintrag, jetzt, anmeldung, spec=None):
    """Reine Bewertung einer Aufgabe. Rueckgabe `(stoerung|None, infos, nicht_messbar|None)`:
    stoerung = (art, text, wert, grenze), infos = [(detail-art, zeit)], nicht_messbar = Ursache (Text).
    Genau eine Stoerung je Aufgabe, Rangfolge fehlt > deaktiviert > ohne-zeitplan > ergebnis > nie-gelaufen > veraltet."""
    name = eintrag["name"]
    if spec is None:
        spec = next((a for a in WINDOWS_AUFGABEN if a["name"] == name), {"max_alter_h": ALTER_SCHWELLE_H, "harmlos": (), "hinweise": {}})
    infos = []
    if eintrag["status"] == "fehlt":
        return ("fehlt", "Windows-Aufgabe %s: fehlt (in der Aufgabenplanung nicht gefunden)." % name, "fehlt", "vorhanden"), infos, None
    if eintrag["status"] == "fehler":
        return None, infos, "%s: nicht messbar (%s)" % (name, str(eintrag.get("fehler") or "ohne Text")[:160])
    zustand, aktiv, ergebnis = eintrag.get("zustand"), eintrag.get("aktiv"), eintrag.get("ergebnis")
    sperre, letzte_roh = eintrag.get("batterie_sperre"), eintrag.get("letzte")
    if (not isinstance(zustand, str) or not isinstance(aktiv, bool) or isinstance(ergebnis, bool)
            or not isinstance(ergebnis, int) or not isinstance(sperre, (bool, type(None)))):
        return None, infos, "%s: nicht messbar (Aufgaben-Eintrag unvollständig oder unlesbar)" % name
    try:
        letzte = _ps_zeit(letzte_roh)
    except NichtMessbar as exc:
        return None, infos, "%s: nicht messbar (letzte Laufzeit: %s)" % (name, exc)
    if not aktiv or zustand.lower() == "disabled":
        return ("deaktiviert", "Windows-Aufgabe %s: deaktiviert (Zustand %s)." % (name, zustand), zustand, "aktiv"), infos, None
    if ergebnis in ERG_OHNE_ZEITPLAN:
        return ("ohne-zeitplan", "Windows-Aufgabe %s: hat keinen gültigen Zeitplan mehr und läuft nie wieder (Ergebnis %d, 0x%X)."
                % (name, ergebnis, ergebnis), ergebnis, "gültiger Zeitplan"), infos, None
    harmlos = set(spec["harmlos"])
    if ergebnis not in ERG_KEIN_FEHLER and ergebnis not in ERG_LAEUFT and ergebnis not in (ERG_NIE, ERG_BEENDET) \
            and ergebnis not in harmlos:
        hinweis = spec["hinweise"].get(ergebnis)
        text = "%s: letzter Lauf endete mit Fehler %d (0x%X)" % (name, ergebnis, ergebnis)
        if hinweis:
            text += "; bekannte Ursache: " + hinweis
        text += "; wiederholt sich der Fehler nicht, erledigt sich die Meldung von selbst"
        return ("ergebnis:%d" % ergebnis, text, ergebnis, 0), infos, None
    # Ab hier ohne Ergebnis-Fehler: "nie gelaufen" und "Alter" brauchen die Anmeldedauer
    angemeldet_min = None if anmeldung is None else (jetzt - anmeldung).total_seconds() / 60.0
    if ergebnis == ERG_NIE:
        if angemeldet_min is None:
            return None, infos, "%s: nicht messbar (noch nie gelaufen, aber Anmeldezeit nicht lesbar)" % name
        if angemeldet_min < ANMELDE_WARTEZEIT_MIN:
            infos.append(("nie-gelaufen-nicht-bewertet", ""))
            return None, infos, None
        return ("nie-gelaufen", "Windows-Aufgabe %s: ist noch nie gelaufen, obwohl Du seit %s Stunden angemeldet bist."
                % (name, _stunden(angemeldet_min * 60)), "nie gelaufen", "gelaufen"), infos, None
    if ergebnis == ERG_BEENDET:
        infos.append(("vom-benutzer-beendet", _minute(letzte) if letzte else ""))
    if letzte is None:
        return None, infos, "%s: nicht messbar (keine letzte Laufzeit gemeldet)" % name
    alter_s = (jetzt - letzte).total_seconds()
    if alter_s < -UHR_TOLERANZ_S:
        return None, infos, "%s: nicht messbar (letzte Laufzeit liegt in der Zukunft)" % name
    if alter_s > spec["max_alter_h"] * 3600:
        if angemeldet_min is None:
            return None, infos, "%s: nicht messbar (letzte Laufzeit %s Stunden her, aber Anmeldezeit nicht lesbar)" % (name, _stunden(alter_s))
        if angemeldet_min < ANMELDE_WARTEZEIT_MIN:
            infos.append(("alter-nicht-bewertet", _minute(letzte)))
            return None, infos, None
        text = ("Windows-Aufgabe %s: veraltet, letzter Lauf vor %s Stunden (Grenze %g Stunden), Du bist seit %s Stunden angemeldet."
                % (name, _stunden(alter_s), spec["max_alter_h"], _stunden(angemeldet_min * 60)))
        if sperre:
            text += " Die Aufgabe startet nicht im Akkubetrieb (Batterie-Sperre gesetzt); auf einem Laptop kann das die Ursache sein."
        return ("veraltet", text, round(alter_s / 3600.0, 1), spec["max_alter_h"]), infos, None
    return None, infos, None


def pruefe_cockpit_frische(aussen, e, jetzt):
    """V21: 24 h je letzter guter Quelle; 96 ausgefallene 15-min-Takte.

    Quelle: E16 V21/E211; frischer Index allein entwarnt ausgefallene Quellen nie.
    Genau ein stabiler Fallschlüssel, Alter im Text, älteste Quelle zuerst.
    """
    try:
        d = aussen.cockpit_daten()
        index = d["index"]
        in_betrieb = bool(index is not None and index.get("sammler_lauf_um"))
        if not in_betrieb:
            in_betrieb = aussen.cockpit_aufgabe("KS_cockpit_takt")
        if not in_betrieb:
            e.nicht_messbar("cockpit-daten: nicht messbar (weder Aufgabe noch index.json mit sammler_lauf_um)")
            return
        fehler = []
        if not d["ausgabeort"]:
            fehler.append((float("inf"), "Ausgabeort fehlt"))
        elif index is None:
            fehler.append((float("inf"), "index.json fehlt"))
        else:
            alter_liste = []
            # Optionales Diagnosefeld des Dateilesers: fehlende Hüllen sind
            # nicht messbar, aber kein Grund, andere Quellen zu überspringen.
            quellen_unmessbar = False
            for q, ursache in d.get("quellen_fehler", {}).items():
                e.nicht_messbar(f"cockpit-daten {q}: Hülle nicht lesbar ({ursache})")
                quellen_unmessbar = True
            for q, h in d["quellen"].items():
                try:
                    roh = h["erzeugt_um"]
                    zeit = None if roh is None else datetime.datetime.fromisoformat(roh)
                    if zeit is not None and zeit.utcoffset() is None:
                        raise NichtMessbar("erzeugt_um ohne Zeitzone")
                except (NichtMessbar, ValueError, KeyError, TypeError) as exc:
                    e.nicht_messbar(f"cockpit-daten {q}: Hülle nicht auswertbar ({exc})")
                    quellen_unmessbar = True
                    continue
                if roh is None:
                    fehler.append((float("inf"), f"{q}: Alter unbekannt (erzeugt_um null)"))
                    alter_liste.append(fehler[-1])
                    continue
                alter = (jetzt - zeit).total_seconds() / 3600
                alter_liste.append((alter, f"{q}: {alter:.1f} Stunden alt"))
                if alter > ALTER_SCHWELLE_H:
                    fehler.append(alter_liste[-1])
            if fehler:
                fehler = alter_liste
            elif quellen_unmessbar:
                return  # Keine gemessene Störung, aber auch kein stilles Grün.
        if not fehler:
            e.zaehlung["dienste_ok"] += 1
            return
        anmeldung, _ = aussen.windows_aufgaben([a["name"] for a in WINDOWS_AUFGABEN])
        if anmeldung is None:
            raise NichtMessbar("Anmeldezeit nicht lesbar")
        if (jetzt - anmeldung).total_seconds() / 60 < ANMELDE_WARTEZEIT_MIN:
            e.info("cockpit-daten", "alter-nicht-bewertet")
            return
        text = "; ".join(t for _, t in sorted(fehler, key=lambda x: -x[0]))
        e.stoerung("cockpit-daten", "quellen", text, grenze=ALTER_SCHWELLE_H, quelle="Cockpit-Dateien")
        e.zaehlung["dienste_gestoert"] += 1
    except (NichtMessbar, ValueError, KeyError, TypeError) as exc:
        e.nicht_messbar(f"cockpit-daten: nicht messbar ({exc})")


def pruefe_aufgaben(aussen, e, jetzt):
    """P6: gibt zurueck, ob gemessen wurde."""
    namen = [a["name"] for a in WINDOWS_AUFGABEN]
    try:
        anmeldung, eintraege = aussen.windows_aufgaben(namen)
    except NichtMessbar as exc:
        e.nicht_messbar("Windows-Aufgaben: nicht messbar (%s)" % exc)
        return False
    for spec in WINDOWS_AUFGABEN:
        name = spec["name"]
        stoerung, infos, unklar = bewerte_aufgabe(eintraege[name], jetzt, anmeldung, spec)
        for art, zeit in infos:
            e.info("windows-aufgabe", "%s|%s" % (name, art), zeit)
        if unklar is not None:
            e.nicht_messbar("Windows-Aufgaben: " + unklar)
        elif stoerung is None:
            e.zaehlung["dienste_ok"] += 1
        else:
            art, text, wert, grenze = stoerung
            e.zaehlung["dienste_gestoert"] += 1
            e.stoerung("windows-aufgabe", "%s|%s" % (name, art), text, wert=wert, grenze=grenze,
                       quelle="powershell Get-ScheduledTaskInfo")
    return True


# --------------------------------------------------------------------------- #
# Lauf
# --------------------------------------------------------------------------- #
def _gekapselt(e, name, pruefung, *args):
    """Jede Pruefung steht fuer sich: eine unerwartete Ausnahme macht nur sie `nicht messbar` (mit Ursache), der Rest laeuft."""
    try:
        return pruefung(*args)
    except Exception as exc:     # Pruefungsgrenze, nie still: Ursache steht in warnungen
        e.nicht_messbar("%s: nicht messbar (unerwartete Ausnahme %s: %s)" % (name, type(exc).__name__, str(exc)[:160]))
        return None


def lauf(aussen, stunden=FENSTER_STUNDEN, nur_pruefen=False):
    if not stunden or stunden <= 0 or round(stunden * 3600) // STEP_S + 1 > PROM_MAX_PUNKTE:
        raise ValueError("Fenster ungültig: %r Stunden (erlaubt: über 0 bis %d)"
                         % (stunden, (PROM_MAX_PUNKTE - 1) * STEP_S // 3600))
    jetzt = aussen.jetzt()
    e = Ergebnis(stunden, jetzt, nur_pruefen)
    gestoert = _gekapselt(e, "Docker", pruefe_docker, aussen, e, jetzt, round(stunden * 3600)) or set()
    _gekapselt(e, "Antwort-Adressen", pruefe_adressen, aussen, e, gestoert)
    _gekapselt(e, "Prometheus-Verlauf", pruefe_verlauf, aussen, e, jetzt, stunden)
    _gekapselt(e, "Platten", pruefe_platten, aussen, e)
    _gekapselt(e, "Runner", pruefe_runner, aussen, e)
    _gekapselt(e, "Windows-Aufgaben", pruefe_aufgaben, aussen, e, jetzt)
    _gekapselt(e, "Cockpit-Datenfrische", pruefe_cockpit_frische, aussen, e, jetzt)
    return e.als_dict()


def klartext(b):
    z = b["zaehlung"]
    zeilen = ["Systemzustand (Fenster %g h bis %s UTC): %d in Ordnung, %d gestört, %d nicht messbar, %d Ausfall(e) unter der Schwelle"
              % (b["fenster"]["stunden"], b["fenster"]["bis"], z["dienste_ok"], z["dienste_gestoert"],
                 z["nicht_messbar"], z["ausfall_unter_schwelle"])]
    for f in b["melden"]:
        zeilen.append("STÖRUNG: [%s %s] %s" % (f["grund"], f["detail"], f["text"]))
    for u in b["uebersprungen"]:
        zeilen.append("Information: %s %s %s" % (u["grund"], u["detail"], u.get("zeit", "")))
    for w in b["warnungen"]:
        zeilen.append("NICHT MESSBAR / HINWEIS: %s" % w["text"])
    return "\n".join(zeilen)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stunden", type=float, default=FENSTER_STUNDEN, help="Fenster in Stunden (Standard 26)")
    ap.add_argument("--json", action="store_true", help="genau ein JSON-Objekt auf stdout")
    ap.add_argument("--nur-pruefen", action="store_true", help="wird angenommen, ändert nichts (das Skript liest nur)")
    args = ap.parse_args(argv)
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(encoding="utf-8", errors="replace")
    try:
        bericht = lauf(Aussen(), args.stunden, args.nur_pruefen)
    except ValueError as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 1
    except Exception as exc:     # Lauf-Grenze: unerwartete Ausnahme endet laut mit Exit 1, nie mit falschem Bericht
        print("FEHLER: unerwartete Ausnahme %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    print(json.dumps(bericht, ensure_ascii=True) if args.json else klartext(bericht))
    return 0


if __name__ == "__main__":
    sys.exit(main())
