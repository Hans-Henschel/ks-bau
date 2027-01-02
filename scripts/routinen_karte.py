"""Ein Dach E2/E4: Orca lesen, Termine bewerten; keine Cockpit-Anbindung.

Abhaengigkeiten (unveraendert): worker_automationen.orca_lauf, cronsim wie
worker_tafel, Windows PowerShell/Get-WinEvent. Keine Schreiboperationen.
"""
import argparse
import json
import re
import subprocess
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

from worker_systemzustand import (AUFGABEN_LISTE_PS, Aussen, NichtMessbar, PS_ZEIT_S,
                                 ERG_KEIN_FEHLER, ERG_LAEUFT, ERG_NIE, ERG_BEENDET,
                                 ERG_OHNE_ZEITPLAN, aufgaben_aus_json, nur_lesen)

from cronsim import CronSim, CronSimError
from start_hilfe import verborgen_kwargs
from worker_ablage import WorkerFehler
from worker_automationen import orca_lauf

# Plan Ein Dach F11:223 / E2: 10 min, genaue Zahl BAUCH; nur Beschriftung.
PUENKTLICH_MIN = 10
# Plan F11 E4 Wirkender Wert: 60 min, BAUCH (2 x 30 min Messstreuung).
# Konsequenz: kein Nachholalarm vor U + 60 min.
NACHHOLFRIST_MIN = 60
# Plan F11:373 / E4 Lauf-Abruf: 7 Tage, BAUCH, nur Anzeigefenster.
ZEITRAUM_TAGE = 7
# E4 verlangt Puenktlichkeits-Grenze plus Streuung. Gemessene Streuung:
# 30 min (E4 Wirkender Wert); konservativ auch fuer regulaere Starts benutzt.
STREUUNG_MIN = 30


def _zeit(ms):
    """Orcas Epoch-Millisekunden; fehlend bleibt unbekannt."""
    if not isinstance(ms, (int, float)) or isinstance(ms, bool):
        return None
    try:
        return datetime.fromtimestamp(ms / 1000, UTC)
    except (ValueError, OverflowError, OSError):
        return None


class AppFenster(list):
    """Listenvertrag der Beispiele plus Standby-Messbeleg."""
    nach_standby = False


def arbeitsfenster(start, schlafzeiten, protokoll_vollstaendig):
    """S und belegte (Schlafbeginn, Aufwachen)-Paare -> arbeitsfaehige Fenster."""
    fenster = AppFenster()
    if start is None or not protokoll_vollstaendig:
        return fenster
    von = start
    for schlafen, wach in sorted(schlafzeiten):
        if wach <= start:
            continue
        if schlafen > von:
            fenster.append((von, schlafen))
        von = max(von, wach)
        fenster.nach_standby = True
    fenster.append((von, None))
    return fenster


def _ergebnis(name, lauf):
    snapshot = lauf.get("outputSnapshot")
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("content"), str):
        return "unbekannt", "Ergebnis unbekannt"
    muster = re.compile(r"^ERGEBNIS · " + re.escape(name) + r" · Exit (\d+) · (.+)$", re.MULTILINE)
    treffer = [m for m in muster.finditer(snapshot["content"])
               if "abgekoppelt gestartet" not in m[2]]
    if not treffer:
        return "unbekannt", "Ergebnis unbekannt"
    letzte = treffer[-1]
    if snapshot.get("truncated") is True and letzte.end() == len(snapshot["content"]):
        return "unbekannt", "Ergebnis unbekannt (abgeschnittene Zeile)"
    return ("gelungen" if int(letzte[1]) == 0 else "gescheitert"), letzte[0]


def _grund(lauf):
    pre = lauf.get("precheckResult")
    teile = []
    if isinstance(pre, dict):
        teile = [pre[k].strip() for k in ("stdout", "error")
                 if isinstance(pre.get(k), str) and pre[k].strip()]
    if teile:
        text = "\n".join(teile)
        if re.search(r"Hauptordner\s+\S+\s+steht nicht auf origin/main", text):
            return "übersprungen: Hauptordner steht nicht auf origin/main"
        return "übersprungen: " + text
    return lauf.get("error")


def termine_bewerten(routine, termine, laeufe, app_fenster, jetzt):
    """Reiner Kern: Signatur und Schluessel aus Beispiel-Test-Moduldocstring.

    laeufe gehoeren zu genau dieser Routine (Leseschicht trennt automationId).
    Optionales historie_seit ist der explizite Deckungsbeleg der Leseschicht.
    [] bei app_fenster bedeutet unbekannt, geschlossene Fenster 'wartet auf Orca'.
    """
    zuordnung = {}
    for lauf in laeufe:
        t = _zeit(lauf.get("scheduledFor"))
        if t is not None and lauf.get("trigger") != "manual":
            zuordnung.setdefault(t, []).append(lauf)
    offen = [von for von, bis in app_fenster if bis is None and von <= jetzt]
    u = max(offen) if offen else None
    deckung = routine.get("historie_seit")
    # run_once_within_grace bestimmt den juengsten Soll-Termin, unabhaengig
    # davon, ob dieser inzwischen nachgeholt oder uebersprungen wurde.
    verpasst = [t for t in termine if u is not None and t < u
                and (deckung is None or t >= deckung)]
    juengster = max(verpasst) if verpasst else None
    ausgabe = []
    for t in termine:
        e = {"termin": t, "zustand": "nicht_messbar", "grund": None,
             "dauer_ms": None, "start": None, "ergebnis": None}
        kandidaten = zuordnung.get(t, [])
        if kandidaten:
            lauf = max(kandidaten, key=lambda r: r.get("startedAt") or 0)
            pre = lauf.get("precheckResult")
            if isinstance(pre, dict):
                e["dauer_ms"] = pre.get("durationMs")
            start = _zeit(lauf.get("startedAt"))
            if start is None and isinstance(pre, dict):
                start = _zeit(pre.get("startedAt"))  # dokumentierter Orca-Fall
            e["start"] = start
            status = lauf.get("status")
            if status == "completed":
                e["ergebnis"], e["grund"] = _ergebnis(routine["name"], lauf)
                if e["ergebnis"] == "gescheitert":
                    e["zustand"] = "fehlgeschlagen"
                elif e["ergebnis"] == "gelungen" and start is not None:
                    e["zustand"] = ("puenktlich" if start <= t + timedelta(minutes=PUENKTLICH_MIN)
                                    else "nachgeholt")
                elif e["ergebnis"] == "gelungen":
                    e["grund"] = "Startzeit nicht messbar"
            elif status == "skipped_precheck":
                e["zustand"], e["grund"] = "uebersprungen", _grund(lauf)
            elif status in ("dispatch_failed", "error"):
                e["zustand"], e["grund"] = "fehlgeschlagen", lauf.get("error")
            elif status in ("running", "dispatched", "pending"):
                e["zustand"] = "laeuft"
            else:
                e["grund"] = "Orca-Status nicht messbar"
        elif deckung is not None and t < deckung:
            e["grund"] = "Historie reicht nicht bis zum Termin"
        elif t > jetzt:
            e["zustand"] = "ausstehend"
        elif u is None:
            if app_fenster and all(bis is not None and bis <= t for _, bis in app_fenster):
                e["zustand"] = "wartet_auf_orca"
            e["grund"] = "wird beim Öffnen nachgeholt; Arbeitsfähigkeit nicht messbar"
        elif u > t and t != juengster:
            e["grund"] = "Mehrere verpasste Termine; nur jüngster sicher nachzuholen"
        else:
            frist = (u + timedelta(minutes=NACHHOLFRIST_MIN) if u > t
                     else t + timedelta(minutes=PUENKTLICH_MIN + STREUUNG_MIN))
            e["zustand"] = "ausgeblieben" if jetzt >= frist else "ausstehend"
            if u > t and getattr(app_fenster, "nach_standby", False):
                e["grund"] = "nach Standby"
        ausgabe.append(e)
    return ausgabe


def _orca_json(args):
    rc, aus, fehler = orca_lauf(args)
    if rc:
        # Das oeffentliche Fehlerpraefix setzt allein karte_lesen().
        raise WorkerFehler(fehler or aus)
    try:
        d = json.loads(aus)
        if d["ok"] is not True or not isinstance(d["result"], dict):
            raise ValueError("Orca meldet keinen Erfolg")
        return d["result"]
    except (ValueError, TypeError, KeyError) as exc:
        raise WorkerFehler("JSON unlesbar: " + str(exc)) from exc


class LaufHistorie(list):
    """Laufdaten mit belegter unterer Zeitgrenze, nicht mit erfundener Deckung."""

    def __init__(self, rows, historie_seit):
        super().__init__(rows)
        self.historie_seit = historie_seit


def laeufe_lesen(seit, bis):
    """CLI erledigt Paging ohne --limit/--cursor (live --help bestaetigt).

    scheduledFor ist bei Nachholungen nicht monoton zur CLI-Sortierung:
    alle Zeilen filtern, niemals am ersten alten T abbrechen. Kein Laufdeckel.
    """
    daten = _orca_json(["automations", "runs", "--json"])
    if not isinstance(daten.get("runs"), list):
        raise WorkerFehler("Orca nicht erreichbar: runs fehlt")
    rows = daten["runs"]
    if not all(isinstance(r, dict) for r in rows):
        raise WorkerFehler("Orca nicht erreichbar: Lauf ist kein Objekt")
    sollzeiten = [_zeit(r.get("scheduledFor")) for r in rows if r.get("trigger") != "manual"]
    # Fehlende Soll-Zeit oder leere Historie beweist keine Abdeckung.
    deckung = max(seit, min(sollzeiten)) if sollzeiten and None not in sollzeiten else bis
    return LaufHistorie([r for r in rows
                         if ((t := _zeit(r.get("scheduledFor"))) is not None and seit <= t <= bis)
                         or ((s := _zeit(r.get("startedAt"))) is not None and seit <= s <= bis)],
                        deckung)


# Fester read-only Text; MaxEvents 1 liest NUR den aeltesten Logeintrag als
# Reichweitenbeleg, kein Ereignisdeckel. Alle Ereignisse seit S werden gelesen.
_LEBENSZEICHEN_PS = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$p=Get-Process -Id __PID__
$s=$p.StartTime.ToUniversalTime()
$old=Get-WinEvent -LogName System -Oldest -MaxEvents 1
try {
 $systemEvents=@(Get-WinEvent -FilterHashtable @{LogName='System';StartTime=$s})
} catch {
 # Leere Ergebnismenge ist kein Lesefehler. Zugriff/Logfehler bleiben fatal.
 if ($_.FullyQualifiedErrorId -notmatch '^NoMatchingEventsFound(,|$)'){throw}
 $systemEvents=@()
}
$events=@($systemEvents |
 Where-Object {($_.ProviderName -eq 'Microsoft-Windows-Power-Troubleshooter' -and $_.Id -eq 1) -or
 ($_.ProviderName -eq 'Microsoft-Windows-Kernel-Power' -and $_.Id -in 42,107,506,507)} |
 ForEach-Object {
   [xml]$x=$_.ToXml(); $fields=@{}
   foreach($d in $x.Event.EventData.Data){$fields[[string]$d.Name]=[string]$d.'#text'}
   @{id=$_.Id;provider=$_.ProviderName;time=$_.TimeCreated.ToUniversalTime().ToString('o');data=$fields}
 })
if ((Get-Process -Id __PID__).StartTime.ToUniversalTime() -ne $s){throw 'Prozess gewechselt'}
@{start=$s.ToString('o');oldest=$old.TimeCreated.ToUniversalTime().ToString('o');events=$events} |
 ConvertTo-Json -Depth 6 -Compress
"""


def _iso(text):
    d = datetime.fromisoformat(text)
    if d.tzinfo is None:
        raise ValueError("Zeit ohne Zeitzone")
    return d


def lebenszeichen_aus_json(daten):
    """Logabdeckung + PT1-Schlafpaare, sonst KP42/107; Unwissen bleibt []."""
    start = _iso(daten["start"])
    if _iso(daten["oldest"]) > start:
        return arbeitsfenster(start, [], False)
    # Primaerquelle zuerst vollstaendig lesen: die redundanten Kernel-Ereignisse
    # duerfen ein gueltiges PT1-Paar nicht wegen fehlender 42/107 verwerfen.
    primaer = [e for e in daten["events"]
               if e["provider"] == "Microsoft-Windows-Power-Troubleshooter" and e["id"] == 1]
    paare = [(_iso(e["data"]["SleepTime"]), _iso(e["data"]["WakeTime"])) for e in primaer]
    if any(b < a for a, b in paare):
        return arbeitsfenster(start, [], False)
    kp_paare = []
    schlaf = None
    for e in sorted(daten["events"], key=lambda e: _iso(e["time"])):
        if e["provider"] == "Microsoft-Windows-Kernel-Power":
            if e["id"] in (506, 507):
                return arbeitsfenster(start, [], False)  # Modern Standby ungemessen
            t = _iso(e["time"])
            if e["id"] == 42:
                # Nur ein vollstaendiges primaeres Paar zwischen beiden
                # Beginnen kann den ersten Schlaf abschliessen.
                if schlaf is not None and not any(schlaf <= a <= b <= t for a, b in paare):
                    return arbeitsfenster(start, [], False)
                schlaf = t
            elif e["id"] == 107:
                if schlaf is None:
                    # Ein einzelnes 107 darf das letzte PT1-Aufwachen bestaetigen.
                    # Zuordnung nach Ereignisfolge, keine erfundene Sekundenfrist.
                    vorher = [b for a, b in paare if b <= t]
                    if not vorher:
                        return arbeitsfenster(start, [], False)
                else:
                    kp_paare.append((schlaf, t))
                    schlaf = None
    if schlaf is not None and not any(schlaf <= a for a, b in paare):
        return arbeitsfenster(start, [], False)
    for a, b in kp_paare:
        if not any(a <= w and b >= s for s, w in paare):
            paare.append((a, b))
    if any(b < a for a, b in paare):
        return arbeitsfenster(start, [], False)
    return arbeitsfenster(start, paare, True)


def app_fenster_lesen(status):
    if status["app"].get("running") is not True:
        return AppFenster(), "App zu; wird beim Öffnen nachgeholt"
    pid = status["app"].get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return AppFenster(), "Prozessstart nicht messbar"
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            _LEBENSZEICHEN_PS.replace("__PID__", str(pid))],
                           check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", **verborgen_kwargs())
        if p.returncode:
            raise ValueError(p.stderr)
        fenster = lebenszeichen_aus_json(json.loads(p.stdout.lstrip("\ufeff")))
        return fenster, None if fenster else "Ereignisprotokoll nicht ausreichend messbar"
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return AppFenster(), "Lebenszeichen nicht messbar: " + str(exc)


def _termine(routine, seit, jetzt):
    zoniert = seit.astimezone(ZoneInfo(routine["timezone"]))
    cron = CronSim(routine["rrule"], zoniert - timedelta(microseconds=1))
    termine = []
    for t in cron:
        if t > jetzt:
            break
        termine.append(t)
    return termine


def karte_lesen(jetzt):
    seit = jetzt - timedelta(days=ZEITRAUM_TAGE)
    erreichbar = None  # E21/D23: nur ein boolescher Check belegt Erreichbarkeit.
    try:
        status = _orca_json(["status", "--json"])
        if not isinstance(status.get("app"), dict) or not isinstance(status.get("runtime"), dict):
            raise WorkerFehler("Statusfelder app/runtime fehlen")
        wert = status["runtime"].get("reachable")
        erreichbar = wert if type(wert) is bool else None
        if status["runtime"].get("reachable") is not True:
            raise WorkerFehler("runtime.reachable != true")
        routinen = _orca_json(["automations", "list", "--json"])["automations"]
        if not isinstance(routinen, list) or not all(isinstance(r, dict) for r in routinen):
            raise WorkerFehler("automations ist keine Objektliste")
        laeufe = laeufe_lesen(seit, jetzt)
    except (WorkerFehler, KeyError, TypeError) as exc:
        return {"zustand": "nicht_messbar", "grund": "Orca nicht erreichbar: " + str(exc),
                "routinen": None, "erreichbar": erreichbar}
    fenster, warnung = app_fenster_lesen(status)
    zeilen = []
    for r in routinen:
        try:
            name = r["name"].removeprefix("KS-Worker-")
            zugehoerig = [l for l in laeufe if l.get("automationId") == r["id"]]
            kostenlaeufe = [l for l in zugehoerig
                            if (s := _zeit(l.get("startedAt"))) is not None and seit <= s <= jetzt]
            # Orca: skipped_precheck/dispatch_failed mit usage:null haben keinen
            # KI-Lauf; nur dort ist null ein belegtes Nullkosten-Ergebnis.
            kosten = [0 if l.get("usage") is None and l.get("status") in (
                "skipped_precheck", "dispatch_failed") else
                l["usage"].get("estimatedCostUsd") if isinstance(l.get("usage"), dict)
                else None for l in kostenlaeufe]
            # Orca dtstart begrenzt die aktuelle rrule nach Taktwechseln
            # (L0_orca_list.json: chef-wache); createdAt ist kein Taktbeginn.
            ab = max(seit, _zeit(r["createdAt"]))
            if "dtstart" in r:
                taktstart = _zeit(r["dtstart"])
                if taktstart is None:
                    raise ValueError("dtstart nicht messbar")
                ab = max(ab, taktstart)
            ts = _termine(r, ab, jetzt) if r["enabled"] else []
            bewertung = termine_bewerten({"name": name, "historie_seit": laeufe.historie_seit}, ts,
                                        zugehoerig, fenster, jetzt)
            zeilen.append({"name": name, "nächster_lauf": _zeit(r.get("nextRunAt")),
                           "nachholfrist_min": r.get("missedRunGraceMinutes"),
                           "kosten_usd_7d": (sum(kosten) if kosten and
                                             all(type(k) in (int, float) for k in kosten)
                                             else None), "termine": bewertung})
        except (CronSimError, ValueError, KeyError, TypeError) as exc:
            zeilen.append({"name": r.get("name"), "zustand": "nicht_messbar", "grund": str(exc)})
    return {"zustand": "gelesen", "grund": warnung, "seit": seit, "routinen": zeilen,
            "erreichbar": erreichbar}


# E1/E3: Karte -> feste lesende Quellen -> Bewertung, unabhaengig von Orca.
# --limit 3: Plan E3; zeigt nur drei juengste GitHub-Laeufe, keine Deckungsaussage.
from worker_tafel import werkstatt_wurzel
from wurzeln import WurzelFehler

# Optionaler Ersatzpfad; die Werkstatt wird erst beim Lesen bestimmt.
KARTEN_PFAD = None


def karten_pfad():
    """Aktueller Karten-Ort, ohne Ortsabfrage beim Laden des Moduls."""
    if KARTEN_PFAD is not None:
        return Path(KARTEN_PFAD)
    return werkstatt_wurzel() / 'docs/worker/routinen_ausserhalb.json'


GITHUB_WORKFLOWS = frozenset({'ks-modell-hinweise.yml', 'ks-schwer-messung.yml',
                              'ks-mutation-trend.yml'})
DESKTOP_INVENTAR = frozenset({'ks-probe-worker', 'magnific-credits-taeglich',
                             'magnific-credits-dashboard'})


def karte_pruefen(daten):
    """E1-Schema; lesen wird gegen die zustaendige Quelle aufloesbar geprueft.

    Desktop bleibt bewusst nur Inventar (Plan: nicht anfassen, keine Live-Quelle).
    Optionale einzige Erweiterung: angekuendigt als bool fuer Windows-Aufgaben.
    """
    pflicht = {'id', 'welt', 'name', 'takt_text', 'zweck', 'ticket',
               'warum_ausserhalb', 'lesen'}
    if not isinstance(daten, list):
        raise ValueError('Karte ist keine Liste')
    ids = set()
    leseziele = set()
    for r in daten:
        if not isinstance(r, dict) or set(r) - (pflicht | {'angekuendigt'}):
            raise ValueError('Unbekannte Kartenfelder')
        if any(not isinstance(r.get(k), str) or not r[k].strip() for k in pflicht):
            raise ValueError('Karten-Pflichtfelder fehlen oder sind leer')
        if r['id'] in ids:
            raise ValueError('Doppelte id: ' + r['id'])
        ids.add(r['id'])
        welt, ziel = r['welt'], r['lesen']
        if (welt, ziel) in leseziele:
            raise ValueError('Doppeltes Leseziel: ' + ziel)
        leseziele.add((welt, ziel))
        if 'angekuendigt' in r and (type(r['angekuendigt']) is not bool or welt != 'windows'):
            raise ValueError('angekuendigt nur als Windows-Boolean')
        quelle = ((welt == 'windows' and re.fullmatch(r'(?:KS|KS_|PO-)[A-Za-z0-9 ._-]*', ziel))
                  or (welt == 'github' and ziel in GITHUB_WORKFLOWS)
                  or (welt == 'dienst' and ziel == 'actions.runner.*')
                  or (welt == 'claude-desktop' and ziel in DESKTOP_INVENTAR))
        if not quelle:
            raise ValueError('lesen ohne Quelle oder unbekannte welt: ' + welt + '/' + ziel)
    return daten


def _lese_prozess(argv, zeit):
    """Systemgrenze mit Aufrufer-Zeitgrenze; Fehler werden niemals zu leeren Daten."""
    try:
        p = subprocess.run(argv, check=False, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding='utf-8', errors='replace', timeout=zeit,
                           **verborgen_kwargs())
    except subprocess.TimeoutExpired as exc:
        raise NichtMessbar(f'{argv[0]}: Zeitgrenze {zeit} s') from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise NichtMessbar(str(exc)) from exc
    if p.returncode:
        raise NichtMessbar(f'{argv[0]} Exit {p.returncode}: {p.stderr or p.stdout}')
    return p.stdout.lstrip('\ufeff')


def windows_liste_lesen():
    argv = ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', AUFGABEN_LISTE_PS]
    nur_lesen(argv)
    try:
        # 30 s: worker_systemzustand.PS_ZEIT_S (Bestand, BAUCH fuer kalten Start).
        # Verhindert blockiertes Cockpit; Ueberschreitung wird NichtMessbar, nie [].
        roh = _lese_prozess(argv, PS_ZEIT_S)
        d = json.loads(roh)
        rows = d['aufgaben']
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError('aufgaben ist keine Objektliste')
        namen = [r['name'] for r in rows]
        if len(set(namen)) != len(namen):
            raise ValueError('Aufgabenname mehrdeutig (mehrere TaskPaths)')
        if not all(isinstance(n, str) and n.startswith(('KS', 'PO-')) for n in namen):
            raise ValueError('Aufgabe ausserhalb der Praefixe')
        _, aufgaben = aufgaben_aus_json(roh, namen)
        for r in aufgaben.values():
            if (r['status'] != 'ok' or type(r['ergebnis']) is not int or
                    type(r['aktiv']) is not bool or not isinstance(r['zustand'], str) or
                    not isinstance(r['takt'], list)):
                raise ValueError('Aufgabenfelder unlesbar')
            for k in ('letzte', 'naechste'):
                if r[k] is not None:
                    _iso(r[k])
        return aufgaben
    except (ValueError, KeyError, TypeError) as exc:
        raise NichtMessbar('Windows-Liste unlesbar: ' + str(exc)) from exc


def github_lesen(workflow):
    if workflow not in GITHUB_WORKFLOWS:
        raise ValueError('Workflow ohne Quelle: ' + workflow)
    try:
        # 120 s: cockpit_quellen.py ZEITGRENZE_S / aufruf fuer Netz-Abfragen.
        # Verhindert blockiertes Cockpit; Ueberschreitung wird NichtMessbar, nie [].
        d = json.loads(_lese_prozess(['gh', 'run', 'list', '--workflow', workflow, '--limit', '3',
                                    '--json', 'createdAt,conclusion,status,url'], 120))
        if not isinstance(d, list) or not d:
            raise ValueError('keine Lauf-Historie')
        for r in d:
            if not isinstance(r, dict) or any(not isinstance(r[k], str) for k in
                                              ('createdAt', 'conclusion', 'status', 'url')):
                raise ValueError('Lauffelder unlesbar')
            _iso(r['createdAt'])
        return d
    except (ValueError, KeyError, TypeError) as exc:
        raise NichtMessbar('GitHub-Antwort unlesbar: ' + str(exc)) from exc


def _windows_bewerten(r):
    code = r['ergebnis']
    if not r['aktiv'] or r['zustand'] == 'Disabled':
        return 'deaktiviert'
    if code in ERG_OHNE_ZEITPLAN:
        return 'ohne Zeitplan'
    if code == ERG_NIE:
        return 'nie gelaufen'
    if r['zustand'] == 'Running' or code in ERG_LAEUFT:
        return 'laeuft'
    if code == ERG_BEENDET:
        return 'vom Benutzer beendet'
    if code not in ERG_KEIN_FEHLER:
        return 'fehlgeschlagen'
    if r['letzte'] is None:
        return 'nicht_messbar'
    return 'gelungen'


def routinen_lesen(pfad=None):
    """E1/E3-Nachbarfunktion: Quellenfehler isoliert; keine falsche Fehl-Drift."""
    try:
        pfad = karten_pfad() if pfad is None else Path(pfad)
        karte = karte_pruefen(json.loads(pfad.read_text(encoding='utf-8')))
    except (OSError, ValueError, WurzelFehler) as exc:
        return {'zustand': 'nicht_messbar', 'grund': 'Karte: ' + str(exc), 'routinen': None}
    zeilen = []
    fehler = []
    try:
        live = windows_liste_lesen()
    except NichtMessbar as exc:
        live = None
        fehler.append('Windows: ' + str(exc))
    bekannte = {r['lesen'] for r in karte if r['welt'] == 'windows'}
    for r in karte:
        row = dict(r, zustand='nicht_messbar', grund=None, letzter_lauf=None,
                   naechster_lauf=None, takt=None, ergebnis=None)
        welt, ziel = r['welt'], r['lesen']
        try:
            if welt == 'windows':
                if live is None:
                    row['grund'] = fehler[0]
                elif ziel not in live:
                    row['zustand'] = ('angekündigt, fehlt' if r.get('angekuendigt') is True
                                      else 'fehlt')
                else:
                    t = live[ziel]
                    row.update(zustand=_windows_bewerten(t), letzter_lauf=t['letzte'],
                               naechster_lauf=t['naechste'], takt=t['takt'], ergebnis=t['ergebnis'])
                    if row['zustand'] == 'nicht_messbar':
                        row['grund'] = 'Letzte Laufzeit nicht messbar'
            elif welt == 'github':
                laeufe = github_lesen(ziel)
                t = laeufe[0]
                if t['status'] in ('queued', 'in_progress', 'waiting', 'pending', 'requested'):
                    status = 'laeuft' if t['status'] == 'in_progress' else 'wartet'
                elif t['status'] == 'completed' and t['conclusion']:
                    status = 'gelungen' if t['conclusion'] == 'success' else 'fehlgeschlagen'
                else:
                    raise NichtMessbar('GitHub-Status nicht bewertbar')
                row.update(zustand=status, letzter_lauf=t['createdAt'], ergebnis=t['conclusion'],
                           laeufe=laeufe)
            elif welt == 'dienst':
                dienste = Aussen().windows_dienste()
                row.update(zustand='laeuft' if all(c == 4 for c, _ in dienste.values())
                           else 'gestoppt', dienste=dienste)
            else:
                row.update(zustand='nur Inventar', grund='Claude-Desktop nur aufgelistet; nicht gemessen')
        except NichtMessbar as exc:
            row.update(zustand='nicht_messbar', grund=str(exc))
            fehler.append(ziel + ': ' + str(exc))
        zeilen.append(row)
    if live is not None:
        for name in sorted(set(live) - bekannte):
            zeilen.append({'welt': 'windows', 'name': name, 'zustand': 'unbekannte Aufgabe',
                           'grund': 'Live-Aufgabe fehlt in der Routinen-Karte', 'daten': live[name]})
    return {'zustand': 'nicht_messbar' if fehler else 'gelesen',
            'grund': '; '.join(fehler) if fehler else None, 'routinen': zeilen}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="JSON-Ausgabe (nur lesend)")
    parser.parse_args(argv)
    daten = karte_lesen(datetime.now(UTC))
    daten['ausserhalb'] = routinen_lesen()
    print(json.dumps(daten, ensure_ascii=True,
                     default=lambda d: d.isoformat(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
