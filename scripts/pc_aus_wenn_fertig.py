#!/usr/bin/env python3
"""Vordergrund-Wächter: nur Metadaten der Haupt-Verläufe, niemals deren Inhalt.

Ohne --nur-pruefen wird Windows nach zwei ruhigen Prüfungen ausgeschaltet.
Optional gelten Frist (--spaetestens/--nach-minuten) und Sitzungs-Schwelle
(--unter) als ODER-Bedingungen; vor erzwungenem Aus kommen Rundruf und Stand-Sicherung.
ACHTUNG: Windows erzwingt bei /t > 0 das Schließen ungespeicherter Programme.
OpenCode-/Pi-Oberprozesse zählen bis M3 nicht als Arbeit (Leerlauf ungemessen).
Mit --spaetestens HH:MM wird beim Start der nächste Zeitpunkt dieser Tageszeit
(heute oder morgen) festgelegt und mit Datum ausgegeben; ab ihm kommt das Aus
auch bei laufender Arbeit.
"""

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time

# Haus-Muster wie ks_burst.py: direkter Skriptstart und Paket-Import.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.start_hilfe import verborgen_kwargs


# Wert · Quelle · Konsequenz: BAUPLAN_W-AUTOAUS-1.md, Zahlenblock Z. 246–258.
INTERVALL = 300  # 300 s · X, BAUCH/M1 · Abstand zwischen Prüfungen.
RUHIGE_PRUEFUNGEN = 2  # 2 · Hans 2026-10-23 · eine Messung genügt nicht.
VORWARNUNG = 120  # 120 s · BAUCH/Hans · Abbruch mit shutdown /a möglich.
# 1 h (3600 s) · N · Quelle: Hans 2026-10-28 ("1 · Wegwerf raus, 1 h"), vorher 6 h BAUCH; am selben Tag
# Hans: "Jetzt baust du schon wieder die 6h Frist ein." und "Der Rechner soll einfach noch ein bisschen
# arbeiten, wenn ich ins Bett gehe. Im Prinzip soll er nur drauf schauen, ob ein Router oder ein Helfer
# noch arbeitet. Bei allem anderen, also unbekannt, zählt das einfach nicht rein, sonst ... geht er nie
# aus." · Konsequenz: "nicht ruhig" kommt NUR aus (A) laufendem Arbeitsprozess, (B) Router arbeitet:
# Haupt-Verlauf später als Marke + T, oder Schreibung seit der vorigen Prüfung (E3); bei der ersten
# Prüfung zählt eine Sitzung ohne Marke nur mit Hauptdatei-Schreibung innerhalb INTERVALL, (C) Helfer
# arbeitet: Marke meldet background_tasks > 0 und die Sitzung war innerhalb von 1 h aktiv (Haupt- oder
# Subagent-Datei). Alles andere ist ruhig: Sitzung ohne Marke ohne frische Schreibung, "wartet" ohne
# Zahl (Darf-ich-Frage), unbekanntes Ereignis, unlesbare Marke; eine länger als 1 h stille Sitzung zählt
# nie. Rest-Risiko (von Hans so gewollt): Arbeit, die weder als Prozess erkannt wird noch schreibt,
# wird übersehen (zum Beispiel Hintergrund-Arbeit ohne Schreibspur über 1 h oder nach dem letzten Stopp
# gestartet).
SITZUNGSALTER = 60 * 60
# Wert · Quelle · Konsequenz: BAUPLAN_W-AUTOAUS-1.md Nachtrag W-AUTOAUS-3, E1: ein Projektordner
# mit diesem Namensteil ist ein Wegwerf-Lauf (Headless-Läufe in AppData\Local\Temp); er schreibt
# keine Fertig-Marke und zählt nicht als Sitzung. Laufende Starter blockieren über ARBEIT.
WEGWERF_TEIL = '-appdata-local-temp-'
# E5b (BAUPLAN GL-19, Bau-Schritt 1): liegt TEMP auf D:\Temp, heisst der Projektordner eines Wegwerf-Laufs
# `D--Temp-...` (Claude kodiert den Pfad mit `--` fuer `:\`). Wert `d--temp-` nur am Namensanfang
# (kleingeschrieben verglichen) · Quelle: Plan E5b und Muster `C--Users-x-AppData-Local-Temp-...` in den Tests ·
# Konsequenz: Laeufe unter D:\Temp zaehlen nicht als Sitzung; echte Repos auf D: (`D--00-AI-...`) bleiben Sitzungen.
WEGWERF_ANFANG = ('d--temp-',)
# E1c (Plan-Beleg): gobias_messung.py (ks_pr2m/ks_pruefreihe2) und holdout_probe.py (ks_holdout)
# starten Wegwerf-Läufe ohne eigenen gegencheck.py-Prozess; sie blockieren, solange sie laufen.
TOLERANZ = 5  # 5 s · T, M1 0 s + BAUCH-Puffer · spätere Aktivität blockiert.
PYTEST_ALTER = 90 * 60  # 90 min · P, Lauf K 54–71 min · ältere pytest ignoriert.
# #6072: P gilt nur für lokale Läufe. Läuft ein GitHub-Runner-Job (Runner.Worker), ist nie ruhig,
# gleich wie alt; Runner.Listener und RunnerService laufen dauerhaft und zählen nicht.
RUNNER_JOB = 'runner.worker.exe'
# 20 s · BAUCH · geprüft wird bis so lange vor dem spätesten Aus. Restfenster offen: ein Job, der in den
# letzten höchstens rund 35 s (20 s plus Dauer der letzten Abfrage, höchstens 15 s) startet, wird nicht gesehen.
LETZTE_PRUEFUNG = 20
# 15 s · BAUCH · Zeitlimit je Abfrage der Vorwarnzeit; Ablauf zählt als laufender Job, das Aus wird zurückgenommen.
ABFRAGE_HOECHSTENS = 15
# 5 s · BAUCH · Reserve für shutdown /a: keine Abfrage läuft in die letzten 5 s vor dem frühesten Aus.
ABBRUCH_RESERVE = 5
# Wert · Quelle · Konsequenz: ⚠ BAUCH — die Prozessliste dauert normal Sekunden; 60 s Puffer.
# Folge bei Überschreitung: Prüfung „nicht ruhig — Prozessliste nicht lesbar (Zeitlimit)“, nie ruhig.
PROZESS_TIMEOUT = 60  # 60 s · BAUCH · hängende PowerShell-Auswertung bricht ab, statt stumm zu blocken.
TAKT = 15  # 15 s · ⚠ BAUCH, #3111 · Schlafscheiben und Abbruchprüfung.
SCHWELLE_PRUEFUNGEN = 2  # 2 · analog Ruhe, ⚠ BAUCH · ein Unterschreiten genügt nicht.
RUNDRUF_GESAMT = 60  # 60 s · ⚠ BAUCH (Orca gemessen 0,45–0,65 s) · harte Gesamtgrenze.
RUNDRUF_PARALLEL = 8  # 8 · Auftrag #3111 · höchstens acht gleichzeitige Sendungen.
MIN_WARTEZEIT = 180  # 180 s · ⚠ BAUCH · Stand-Notiz; Messweg: Probe-Rundruf.
HOECHST_WARTEZEIT = 600  # 600 s · ⚠ BAUCH, Hans' Vorschlag · danach trotz Landen aus.
ORCA_TIMEOUT = 30  # 30 s · ⚠ BAUCH (gemessen 0,45–0,65 s) · unlesbar bei Überschreitung.
# 945 s · Auftrag #3111 · aus denselben Grenzen wie die tatsächliche Kette abgeleitet.
FRIST_BIS_AUS = TAKT + PROZESS_TIMEOUT + ORCA_TIMEOUT + RUNDRUF_GESAMT + HOECHST_WARTEZEIT + PROZESS_TIMEOUT + VORWARNUNG
RUNDRUF_BETREFF = 'PC-AUS-RUNDRUF'
STOPP_DATEI = Path(__file__).resolve().parents[1] / '_runtime' / 'pc_aus_stopp.flag'
LANDEN = re.compile(
    r'(?<![\w.-])(?:ticket_sitzung\.py["\s]+landen\b|welle_merge\.py\b|'
    r'git(?:\.exe)?["\s]+[^\r\n]*?\b(?:push|merge|rebase|commit|pull|cherry-pick)\b)', re.IGNORECASE)
_rundruf_kontext = threading.local()
ZEITFORMAT = "%Y-%m-%dT%H:%M:%SZ"
ARBEIT = re.compile(
    r"(?<![\w.-])(build\.py|gegencheck\.py|cli_adapter\.py|"
    r"welle_merge\.py|kontra\.py|gobias_messung\.py|holdout_probe\.py|"
    r"pytest(?:\.exe)?)(?![\w.-])",
    re.IGNORECASE,
)
PYTHON = re.compile(r"^python(?:w|\d+(?:\.\d+)*)?(?:\.exe)?$", re.IGNORECASE)
# PowerShell ToString('o') liefert bis zu 7 Nachkommastellen; vor Python 3.11
# verwarft datetime.fromisoformat den Wert sonst als zu viele Stellen.
ISO_BRUCH = re.compile(r"(\.\d{6})\d+")


def startzeit(text):
    """PowerShell-ISO-Startzeit robust einlesen; Bruchteil auf 6 Stellen gekürzt."""
    zeit = datetime.fromisoformat(ISO_BRUCH.sub(r"\1", text.replace('Z', '+00:00')))
    if zeit.utcoffset() is None:
        raise ValueError("Startzeit ohne Zeitzone")
    return zeit


def alter_messen(prozess, jetzt):
    """Alter aus CreationDate; Fehler wirft die Funktion an den Aufrufer."""
    start = startzeit(prozess['CreationDate'])
    alter = (jetzt - start).total_seconds()
    if alter < 0:
        raise ValueError("Startzeit in der Zukunft")
    return alter


def marken_lesen(ordner):
    """Liest ausschließlich A1-JSON-Marken; Fehler bleiben sichtbar."""
    with os.scandir(ordner) as eintraege:
        pfade = sorted(Path(e.path) for e in eintraege if e.name.endswith('.json'))
    return [json.loads(p.read_text(encoding="utf-8")) for p in pfade]


class Verlaeufe(list):
    """Liste von (sid, haupt_mtime, aktivitaet_mtime); `uebersprungen` zählt Wegwerf-Ordner."""

    uebersprungen = 0


def verlaeufe_finden(ordner):
    """Nur projects/<projekt>/*.jsonl und <sid>/subagents/*.jsonl; nur Metadaten.

    Wegwerf-Ordner (Name enthält WEGWERF_TEIL oder beginnt mit WEGWERF_ANFANG) liefern nichts und werden gezählt.
    aktivitaet_mtime = max(Hauptdatei, Subagent-Dateien); haupt_mtime allein für die
    Regel „Haupt-Verlauf später als Marke + T“.
    """
    ergebnis = Verlaeufe()
    with os.scandir(ordner) as projekte:
        for projekt in projekte:
            if not projekt.is_dir(follow_symlinks=False):
                continue
            name = projekt.name.lower()
            if WEGWERF_TEIL in name or name.startswith(WEGWERF_ANFANG):
                ergebnis.uebersprungen += 1
                continue
            with os.scandir(projekt.path) as dateien:
                for datei in dateien:
                    if datei.name.endswith('.jsonl') and datei.is_file(follow_symlinks=False):
                        sid = Path(datei.path).stem
                        haupt = datei.stat().st_mtime
                        aktivitaet = haupt
                        sub = Path(projekt.path) / sid / 'subagents'
                        try:
                            with os.scandir(sub) as kinder:
                                for kind in kinder:
                                    if kind.name.endswith('.jsonl') and kind.is_file(follow_symlinks=False):
                                        aktivitaet = max(aktivitaet, kind.stat().st_mtime)
                        except (FileNotFoundError, NotADirectoryError):
                            pass
                        ergebnis.append((sid, haupt, aktivitaet))
    return ergebnis


def prozesse_holen():
    """Ein CIM-Aufruf; Startzeit wird in PowerShell explizit als UTC ausgegeben."""
    befehl = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        "$ErrorActionPreference='Stop'; "
        "$p=@(Get-CimInstance Win32_Process | ForEach-Object { "
        "[pscustomobject]@{ProcessId=$_.ProcessId; Name=$_.Name; "
        "CommandLine=$_.CommandLine; CreationDate=$(if ($_.CreationDate) {"
        "$_.CreationDate.ToUniversalTime().ToString('o')} else {$null})} }); "
        "ConvertTo-Json -InputObject $p -Compress"
    )
    fertig = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", befehl],
        capture_output=True, text=True, check=True,
        encoding="utf-8", errors="replace",
        timeout=getattr(_rundruf_kontext, 'prozess_timeout', PROZESS_TIMEOUT),
        **verborgen_kwargs(),
    )
    daten = json.loads(fertig.stdout)
    if not isinstance(daten, list) or not all(isinstance(p, dict) for p in daten):
        raise ValueError("Prozessliste ist keine JSON-Liste von Objekten")
    return daten


def ausschalten():
    return subprocess.run(
        ["shutdown", "/s", "/t", str(VORWARNUNG), "/c",
         "Agenten fertig oder Zeitgrenze erreicht. Abbruch mit shutdown /a"],
        capture_output=True, text=True, check=False,
        **verborgen_kwargs(),
    )


def utc_jetzt():
    return datetime.now(timezone.utc)


def shutdown_abbrechen():
    return subprocess.run(['shutdown', '/a'], capture_output=True, text=True, check=False,
                          **verborgen_kwargs())


def stopp_lesen(pfad=STOPP_DATEI):
    try:
        return startzeit(pfad.read_text(encoding='utf-8').strip())
    except FileNotFoundError:
        return None


def _orca_prozess(*argumente):
    rest = ORCA_TIMEOUT
    if hasattr(_rundruf_kontext, 'ende'):
        rest = min(rest, _rundruf_kontext.ende - time.monotonic())
    if rest <= 0:
        raise subprocess.TimeoutExpired('orca', 0)
    # Dateien statt Leitungen: Orca-Kinder können geerbte Leitungen offen halten
    # (orca_ticket.Naht.prozess). run darf beim Timeout nicht auf deren EOF warten.
    argv = ['orca', *argumente]
    with tempfile.TemporaryFile() as aus, tempfile.TemporaryFile() as fehler:
        fertig = subprocess.run(argv, stdout=aus, stderr=fehler, check=False,
                                stdin=subprocess.DEVNULL, timeout=rest, **verborgen_kwargs())
        aus.seek(0)
        fehler.seek(0)
        fertig.stdout = aus.read().decode('utf-8', errors='replace')
        fertig.stderr = fehler.read().decode('utf-8', errors='replace')
    fertig.check_returncode()
    return fertig


def _orca_aufruf(*argumente):
    fertig = _orca_prozess(*argumente)
    daten = json.loads(fertig.stdout)
    if not isinstance(daten, dict) or daten.get('ok') is not True:
        raise ValueError(f'Orca meldet Fehler: {daten}')
    return daten


def orca_liste_holen():
    return _orca_aufruf('agent', 'list', '--json')


def orca_nachricht(sitzungs_id, betreff, text):
    try:
        _orca_prozess('orchestration', 'send', '--to', f'orca_session_id:{sitzungs_id}',
                      '--subject', betreff, '--body', text)
        return None
    except (OSError, ValueError, subprocess.SubprocessError) as fehler:
        details = (fehler.stderr or fehler.stdout or '') if isinstance(fehler, subprocess.CalledProcessError) else ''
        return ' '.join((details or str(fehler)).splitlines())


def _lokale_agenten(daten):
    # orca_ticket hat skriptlokale Imports; sowohl `python scripts/...` als auch
    # `from scripts import ...` funktionieren, ohne einen sys.path-Eintrag zu hinterlassen.
    pfad = str(Path(__file__).resolve().parent)
    alt = sys.path[:]
    try:
        sys.path.insert(0, pfad)
        from orca_ticket import agenten_aus
    finally:
        sys.path[:] = alt
    if not isinstance(daten, dict) or daten.get('ok') is not True:
        raise ValueError('Orca-Hülle: ok ist nicht true')
    result = daten.get('result')
    if not isinstance(result, dict):
        raise ValueError('Orca-Hülle: result ist kein Objekt')
    agenten = agenten_aus(result, 'PC-Aus-Schwelle nicht erfüllt', lokal=True)
    scope = result['hostScope']
    if (not isinstance(scope.get('hostIds'), list) or 'local' not in scope['hostIds']
            or 'local' in scope['omittedHostIds']):
        raise ValueError('local fehlt oder ist ausgelassen')
    lokal = []
    for a in agenten:
        if not isinstance(a, dict):
            raise ValueError('Agent ist kein Objekt')
        if 'hostId' not in a and scope['omittedHostIds']:
            raise ValueError('hostId fehlt bei unvollständiger Fremd-Liste')
        if 'hostId' in a and (not isinstance(a['hostId'], str) or not a['hostId']):
            raise ValueError('hostId ist kein nichtleerer Text')
        if a.get('hostId', 'local') != 'local':
            continue
        if (not isinstance(a.get('orcaSessionId'), str) or not a['orcaSessionId']
                or a.get('state') not in ('working', 'blocked', 'waiting', 'done')
                or type(a.get('updatedAt')) not in (int, float)
                or not math.isfinite(a['updatedAt'])):
            raise ValueError('Agent-Schema nicht lesbar')
        lokal.append(a)
    return lokal


def orca_sitzungen(naehte):
    """Aktive lokale Sitzungen; None bedeutet ausdrücklich nicht lesbar, nie null."""
    try:
        agenten = _lokale_agenten(naehte.orca_liste())
        jetzt = naehte.jetzt().timestamp()
        return sum(a['state'] == 'working'
                   and 0 <= jetzt - a['updatedAt'] / 1000 < SITZUNGSALTER for a in agenten)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError,
            subprocess.SubprocessError) as fehler:
        naehte.ausgabe(f'Orca-Sitzungen nicht lesbar: {fehler}')
        return None


class Abgebrochen(Exception):
    """Interner Kontrollfluss für einen Knopfdruck, ohne Aus-Wirkung."""


def abbruch_pruefen(naehte, start, ausgabe=None):
    ausgabe = ausgabe or naehte.ausgabe
    try:
        stopp = naehte.stopp_da()
        if stopp is None:
            return False
        if stopp.utcoffset() is None:
            raise ValueError('Stopp-Zeitstempel ohne Zeitzone')
        if stopp > start:
            ausgabe('abgebrochen auf Knopfdruck')
            return True
        if stopp != naehte._alter_stopp:
            ausgabe('Stopp-Datei alt, ignoriert')
            naehte._alter_stopp = stopp
        return False
    except (OSError, ValueError, TypeError, AttributeError) as fehler:
        ausgabe(f'Stopp-Datei nicht lesbar: {fehler}; kein gültiger Knopfdruck, ignoriert')
        return False


def _weiter(naehte, start):
    if abbruch_pruefen(naehte, start):
        raise Abgebrochen


def _schlafen_bis(naehte, start, ende):
    while True:
        _weiter(naehte, start)
        rest = (ende - naehte.jetzt()).total_seconds()
        if rest <= 0:
            return
        naehte.schlafen(min(TAKT, rest))


def rundruf_text(bezugszeit):
    spaetestens = bezugszeit + timedelta(seconds=FRIST_BIS_AUS)
    if spaetestens.second or spaetestens.microsecond:
        spaetestens = spaetestens.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return (f'PC geht spätestens um {spaetestens.astimezone():%H:%M} aus '
            f'(Frist/Schwelle, #3111). Du hast mindestens {MIN_WARTEZEIT / 60:g} Minuten: Stand-Notiz schreiben, '
            'laufendes Landen zu Ende führen, nichts Neues starten.')


def rundruf(naehte, bezugszeit, start):
    """Harte Wandzeitgrenze, einschließlich Listenabruf; keine wartenden Executor-Threads.

    Daemon-Worker bekommen dieselbe Deadline; an der echten Prozessgrenze wird
    die Restzeit an subprocess gegeben. Nach Ablauf werden keine weiteren Ziele gestartet.
    """
    ende = time.monotonic() + RUNDRUF_GESAMT
    uhr_ende = naehte.jetzt() + timedelta(seconds=RUNDRUF_GESAMT)
    aus = threading.Event()
    antworten = queue.Queue()

    def restzeit():
        return min(ende - time.monotonic(), (uhr_ende - naehte.jetzt()).total_seconds())

    def abruf():
        _rundruf_kontext.ende = ende
        try:
            antworten.put(('liste', _lokale_agenten(naehte.orca_liste()), None))
        except Exception as fehler:  # externe Naht; Einzelfehler bleiben Material
            antworten.put(('liste', None, fehler))

    def empfangen():
        while restzeit() > 0:
            _weiter(naehte, start)
            try:
                return antworten.get(timeout=min(TAKT, max(0, restzeit())))
            except queue.Empty:
                continue
        return None

    _weiter(naehte, start)
    threading.Thread(target=abruf, daemon=True).start()
    try:
        liste = empfangen()
        if liste is not None and isinstance(liste[2], AssertionError):
            raise liste[2]  # Test-Schutz auch über die Worker-Grenze erhalten.
        if liste is None or liste[2]:
            naehte.ausgabe('Rundruf: Liste nicht lesbar: ' +
                          (str(liste[2]) if liste else 'Gesamtzeit abgelaufen'))
            return
        ziele = {a['orcaSessionId'] for a in liste[1]
                 if a['state'] in ('working', 'blocked', 'waiting')}
        offen = set(ziele)
        auftraege = queue.Queue()
        for sid in sorted(ziele):
            auftraege.put(sid)
        text = rundruf_text(bezugszeit)

        def senden():
            _rundruf_kontext.ende = ende
            while not aus.is_set() and restzeit() > 0:
                try:
                    gestoppt = abbruch_pruefen(naehte, start)
                except Abgebrochen:
                    gestoppt = True
                if gestoppt:
                    aus.set()
                    return
                try:
                    sid = auftraege.get_nowait()
                except queue.Empty:
                    return
                try:
                    fehler = naehte.orca_senden(sid, RUNDRUF_BETREFF, text)
                except Exception as exc:  # Grenze: jede einzelne Sendung meldet ihren Fehler
                    fehler = exc
                antworten.put((sid, None, fehler))

        for _ in range(min(RUNDRUF_PARALLEL, len(ziele))):
            threading.Thread(target=senden, daemon=True).start()
        while offen:
            antwort = empfangen()
            if antwort is None:
                break
            sid, _, fehler = antwort
            if isinstance(fehler, AssertionError):
                raise fehler
            offen.discard(sid)
            naehte.ausgabe(f'Rundruf {sid}: {fehler or "zugestellt"}')
        for sid in sorted(offen):
            naehte.ausgabe(f'Rundruf {sid}: nicht rechtzeitig gesendet (Gesamtzeit abgelaufen)')
    finally:
        aus.set()


def auf_landen_warten(naehte, start, *, mit_mindestzeit=False):
    beginn = naehte.jetzt()
    ende = beginn + timedelta(seconds=HOECHST_WARTEZEIT)
    zustand = 'unbekannt'
    if mit_mindestzeit:
        _schlafen_bis(naehte, start, beginn + timedelta(seconds=MIN_WARTEZEIT))
    while True:
        _weiter(naehte, start)
        if naehte.jetzt() >= ende:
            naehte.ausgabe(f'Landen {zustand}, Wartezeit abgelaufen')
            return
        try:
            prozesse = naehte.prozesse()
            _weiter(naehte, start)
            if not isinstance(prozesse, list):
                raise ValueError('Prozessliste fehlt')
            aktiv = False
            for p in prozesse:
                if not isinstance(p, dict) or not isinstance(p.get('Name'), str):
                    raise ValueError('Prozessname nicht lesbar')
                if not isinstance(p.get('CommandLine'), str):
                    # Eigene Landen-Prozesse haben lesbare Kommandozeilen; fremde überspringen.
                    continue
                aktiv = aktiv or bool(LANDEN.search(p['CommandLine']))
            if not aktiv:
                return
            zustand = 'noch aktiv'
        except (OSError, ValueError, TypeError, AttributeError,
                subprocess.SubprocessError) as fehler:
            zustand = 'unbekannt'
            naehte.ausgabe(f'Landen unbekannt: {fehler}')
        _schlafen_bis(naehte, start, min(ende, naehte.jetzt() + timedelta(seconds=TAKT)))


def pruefjob_da(naehte):
    """#6072: Nachpruefung auf Runner.Worker; Meldetext bei Job oder unlesbarer Liste (fail-closed), sonst None.

    Schreibt selbst nichts: der Aufrufer nimmt erst das Aus zurueck und meldet danach.
    """
    try:
        da = any(p['Name'].lower() == RUNNER_JOB for p in naehte.prozesse())
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as fehler:
        return f'Prozessliste nicht lesbar: {fehler}; kein Aus'
    return 'Prüfjob läuft: kein Aus, weiter prüfen' if da else None


def _uhr(naehte):
    """Sekunden fuer die Vorwarnzeit: echt monoton, mit Test-Uhr deren Zeit."""
    return time.monotonic() if naehte.jetzt is utc_jetzt else naehte.jetzt().timestamp()


def vorwarnzeit_bewachen(naehte, start, frueh, meldungen):
    """'stopp' (Knopf), 'job' (Pruefjob oder keine Zeit zum Pruefen) oder None; Texte nach `meldungen`.

    Das Aus liegt zwischen `frueh` (Uhr vor shutdown + Vorwarnung) und `spaet` (nach Rueckkehr).
    """
    spaet = _uhr(naehte) + VORWARNUNG
    keine_zeit = 'Keine Zeit mehr zum Prüfen (shutdown-Aufruf zu langsam); kein Aus'
    # Der Schlaf reicht bis spaet - LETZTE_PRUEFUNG; das muss noch vor frueh - ABBRUCH_RESERVE liegen.
    if spaet - frueh >= LETZTE_PRUEFUNG - ABBRUCH_RESERVE:
        meldungen.append(keine_zeit)
        return 'job'
    while (rest := spaet - _uhr(naehte)) > LETZTE_PRUEFUNG:
        naehte.schlafen(min(TAKT, rest - LETZTE_PRUEFUNG))
        if abbruch_pruefen(naehte, start, meldungen.append):
            return 'stopp'
        zeit = frueh - _uhr(naehte) - ABBRUCH_RESERVE
        if zeit <= 0:
            meldungen.append(keine_zeit)
            return 'job'
        _rundruf_kontext.prozess_timeout = min(ABFRAGE_HOECHSTENS, zeit)
        try:
            job = pruefjob_da(naehte)
        finally:
            del _rundruf_kontext.prozess_timeout
        if job:
            meldungen.append(job)
            return 'job'
    return None


def aus_ausfuehren(naehte, start, erzwungen):
    """shutdown samt Bewachung. Rueckgabe: Exit-Code, oder None = Aus zurueckgenommen, weiter pruefen.

    Zwischen shutdown und Ruecknahme wird nichts ausgegeben (eine blockierende Konsole liesse den
    Countdown ablaufen); die Texte sammeln sich in `meldungen`.
    """
    meldungen = []

    def melden():
        for text in meldungen:
            naehte.ausgabe(text)

    frueh = _uhr(naehte) + VORWARNUNG
    try:
        try:
            rueckgabe = naehte.shutdown()
        except (OSError, subprocess.SubprocessError) as fehler:
            naehte.ausgabe(f'shutdown fehlgeschlagen: {fehler}')
            return 1
        gestoppt = abbruch_pruefen(naehte, start, meldungen.append)
        if not gestoppt:
            meldungen.append(f'shutdown Rückgabe {rueckgabe.returncode}: '
                             f'{rueckgabe.stdout.strip()} {rueckgabe.stderr.strip()}')
            grund = None
            if rueckgabe.returncode == 0 and not erzwungen:
                grund = vorwarnzeit_bewachen(naehte, start, frueh, meldungen)
            if grund is None:
                melden()
                return 0 if rueckgabe.returncode == 0 else 1
            gestoppt = grund == 'stopp'
        abbruch, fehlschlag, strg_c = _zuruecknehmen(naehte)
    except KeyboardInterrupt:
        if erzwungen:
            raise
        abbruch, fehlschlag, _ = _zuruecknehmen(naehte)
        strg_c = True
    if strg_c:  # auch während shutdown /a: wer Strg+C drückt, will kein neues Aus
        gestoppt = True
        if fehlschlag is None and abbruch.returncode in (0, 1116):
            meldungen.append('Strg+C: Aus wird zurückgenommen')
    melden()
    if fehlschlag is not None:
        naehte.ausgabe(f'Rücknahme gescheitert: {fehlschlag} — PC kann ausgehen')
        return 1
    # 1116 = kein Herunterfahren geplant (schon abgebrochen, z. B. durch den Fenster-Knopf).
    if abbruch.returncode not in (0, 1116):
        naehte.ausgabe(f'Rücknahme gescheitert: shutdown /a Rückgabe {abbruch.returncode} '
                       f'— PC kann ausgehen: {abbruch.stdout.strip()} {abbruch.stderr.strip()}')
        return 1
    naehte.ausgabe(f'Aus zurückgenommen: shutdown /a Rückgabe {abbruch.returncode}: '
                   f'{abbruch.stdout.strip()} {abbruch.stderr.strip()}')
    return 0 if gestoppt or abbruch.returncode == 1116 else None


def _zuruecknehmen(naehte):
    """(Ergebnis, Fehler, Strg+C gesehen) von shutdown /a; ohne Ausgabe."""
    strg_c = False
    for _ in range(4):  # erster Aufruf plus höchstens 3 Wiederholungen bei Strg+C
        try:
            return naehte.shutdown_abbrechen(), None, strg_c
        except KeyboardInterrupt:
            strg_c = True
        except (OSError, subprocess.SubprocessError) as fehler:
            return None, fehler, strg_c
    return None, 'shutdown /a wiederholt durch Strg+C unterbrochen', strg_c


def berechne_frist(lokal_start, uhr):
    """Fester Spätestens-Zeitpunkt: nächstes Vorkommen von HH:MM nach dem Start.

    Liegt HH:MM heute noch vor uns, gilt heute, sonst morgen (nachts gestartet
    mit 07:00 heißt also morgen 07:00, nicht sofortiges Aus). Verglichen wird
    die lokale Wanduhr ohne Zeitzonen-Objekt, nicht nur die Uhrzeit.
    """
    kandidat = lokal_start.replace(hour=uhr.hour, minute=uhr.minute,
                                   second=0, microsecond=0, tzinfo=None)
    if kandidat <= lokal_start.replace(tzinfo=None):
        kandidat += timedelta(days=1)
    return kandidat


@dataclass
class Naehte:
    marken: object = marken_lesen
    verlaeufe: object = verlaeufe_finden
    prozesse: object = prozesse_holen
    jetzt: object = utc_jetzt
    schlafen: object = time.sleep
    shutdown: object = ausschalten
    ausgabe: object = print
    orca_liste: object = orca_liste_holen
    orca_senden: object = orca_nachricht
    stopp_da: object = stopp_lesen
    shutdown_abbrechen: object = shutdown_abbrechen
    _alter_stopp: object = field(default=None, init=False, repr=False)


@dataclass
class Pruefung:
    ruhig: bool
    gruende: list
    hinweise: list
    aktivitaet: list = field(default_factory=list)


def pruefen(marken_ordner, projekte_ordner, jetzt, naehte, seit=None):
    """`seit` = Zeitpunkt der vorigen Prüfung (None bei der ersten: keine Aktivitäts-Regel)."""
    gruende, hinweise, aktivitaet = [], [], []
    marken = {}
    # Hans 2026-10-28: unlesbare, widersprüchliche oder zukünftige Marken zählen nicht als Blocker.
    try:
        for marke in naehte.marken(marken_ordner):
            try:
                sid = marke['session_id']
                if not isinstance(sid, str) or not sid:
                    raise ValueError("session_id fehlt")
                zeit = datetime.strptime(marke['zeit_utc'], ZEITFORMAT).replace(tzinfo=timezone.utc)
                if zeit > jetzt:
                    raise ValueError(f"Marke {sid} liegt in der Zukunft")
            except (ValueError, KeyError, TypeError, AttributeError) as fehler:
                hinweise.append(f"Marke ignoriert: {fehler}")
                continue
            if sid not in marken or zeit > marken[sid][0]:
                marken[sid] = (zeit, marke)
            elif zeit == marken[sid][0] and marke != marken[sid][1]:
                hinweise.append(f"widersprüchliche Marken für {sid} ignoriert")
    except (OSError, ValueError, KeyError, TypeError) as fehler:
        hinweise.append(f"Marken nicht lesbar, ignoriert: {fehler}")
    try:
        verlaeufe = naehte.verlaeufe(projekte_ordner)
        wegwerf = getattr(verlaeufe, 'uebersprungen', 0)
        if wegwerf:
            hinweise.append(f"{wegwerf} Wegwerf-Ordner übersprungen")
        for sid, mtime, akt_mtime in verlaeufe:
            if (not math.isfinite(mtime) or mtime > jetzt.timestamp()
                    or not math.isfinite(akt_mtime) or akt_mtime > jetzt.timestamp()):
                gruende.append(f"Sitzung {sid}: Verlaufszeit nicht messbar")
                continue
            # E3: Aktivität seit der vorigen Prüfung, unabhängig vom Alter der Sitzung.
            if seit is not None and akt_mtime > seit.timestamp() and sid not in aktivitaet:
                aktivitaet.append(sid)
            eintrag = marken.get(sid)
            if eintrag is None:
                # B (erste Prüfung): Sitzung ohne Marke zählt nur bei Schreibung im letzten Prüfabstand.
                if seit is None and jetzt.timestamp() - mtime < INTERVALL:
                    gruende.append(f"Sitzung {sid}: ohne Marke, Hauptdatei innerhalb {INTERVALL} s geschrieben")
                continue
            if jetzt.timestamp() - akt_mtime >= SITZUNGSALTER:
                continue
            zeit, marke = eintrag
            tasks = marke.get('background_tasks')
            if type(tasks) is int and tasks > 0:
                # C: Helfer arbeitet (Marke meldet bg > 0, Sitzung innerhalb 1 h aktiv).
                gruende.append(f"Sitzung {sid}: background_tasks={tasks}")
            elif mtime > zeit.timestamp() + TOLERANZ:
                # B: Zug läuft (Haupt-Verlauf später als Marke + T).
                gruende.append(f"Sitzung {sid}: Haupt-Verlauf später als Marke + T")
            else:
                hinweise.append(f"Sitzung {sid}: ruhig")
    except (OSError, ValueError, TypeError) as fehler:
        gruende.append(f"Verläufe nicht messbar: {fehler}")
    if seit is not None:
        for sid, (zeit, _) in marken.items():
            if zeit > seit and sid not in aktivitaet:
                aktivitaet.append(sid)
    try:
        prozesse = naehte.prozesse()
        if not isinstance(prozesse, list):
            raise ValueError("Prozessliste fehlt")
        # Hans-Entscheid 2026-10-25: Python-Prozesse ohne lesbare Kommandozeile
        # unterliegen statt einer Abstammungs-Ausnahme derselben Altersgrenze P
        # wie pytest: jünger als P zählt als Arbeit, älter wird ignoriert und
        # gesammelt gemeldet. Stand seit W-GRAPH-FENSTER-1: der Bau-Graph startet
        # Läufe über WMI als python.exe mit ShowWindow=0 (versteckte Konsole,
        # scripts/graph_starter.py:603-618), nicht mehr als pythonw.exe; die Arbeit
        # eines Graph-Laufs erkennt die ARBEIT-Suche an den Kind-Prozessen
        # (build.py, gegencheck.py, pytest ...). Die Altersgrenze bleibt als
        # Sicherheitsnetz für jeden Python-Prozess ohne lesbare Kommandozeile.
        ohne_kommandozeile = 0
        for prozess in prozesse:
            name = prozess.get('Name', '')
            cmd = prozess.get('CommandLine')
            # Name stammt vom Betriebssystem, nicht aus beliebigen Argumenten.
            if not isinstance(name, str) or not name:
                raise ValueError("Prozessname fehlt")
            pid = prozess.get('ProcessId', '?')
            if name.lower() == RUNNER_JOB:
                gruende.append(f"Prüfjob läuft: Runner.Worker PID {pid}")
                continue
            # Audit R2: Windows-Launcher-Exes starten pytest auch ohne Python-Prozessnamen.
            if name.lower() in ('pytest.exe', 'py.test.exe'):
                treffer = ['pytest']
            else:
                if not PYTHON.fullmatch(name):
                    continue
                if not isinstance(cmd, str) or not cmd:
                    try:
                        alter = alter_messen(prozess, jetzt)
                    except (KeyError, TypeError, ValueError, AttributeError) as fehler:
                        gruende.append(f"Python PID {pid}: Alter nicht messbar ({fehler})")
                        continue
                    if alter > PYTEST_ALTER:
                        ohne_kommandozeile += 1
                        continue
                    gruende.append(f"Python PID {pid}: Kommandozeile nicht lesbar, jünger als P")
                    continue
                treffer = ARBEIT.findall(cmd)
            if not treffer:
                continue
            if all(t.lower().startswith('pytest') for t in treffer):
                try:
                    alter = alter_messen(prozess, jetzt)
                except (KeyError, TypeError, ValueError, AttributeError) as fehler:
                    gruende.append(f"pytest PID {pid}: Alter nicht messbar ({fehler})")
                    continue
                if alter > PYTEST_ALTER:
                    hinweise.append(f"pytest älter als P ignoriert: PID {pid}, Alter {alter:.0f} s (P={PYTEST_ALTER} s)")
                    continue
            gruende.append(f"Arbeitsprozess PID {pid}: {', '.join(treffer)}")
        if ohne_kommandozeile:
            hinweise.append(
                f"{ohne_kommandozeile} Python-Prozess(e) ohne lesbare Kommandozeile "
                f"älter als P ignoriert (P={PYTEST_ALTER} s)"
            )
    except subprocess.TimeoutExpired:
        # Wert · Quelle · Konsequenz: PROZESS_TIMEOUT oben (⚠ BAUCH); die Prüfung meldet
        # dasselbe laut, statt still zu warten — „nicht ruhig“ immer.
        gruende.append("Prozessliste nicht lesbar (Zeitlimit)")
    except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError) as fehler:
        gruende.append(f"Prozessliste nicht messbar: {fehler}")
    return Pruefung(not gruende, gruende, hinweise, aktivitaet)


def uhrzeit(text):
    if not re.fullmatch(r"\d{2}:\d{2}", text):
        raise argparse.ArgumentTypeError("Zeit muss HH:MM sein")
    try:
        return datetime.strptime(text, '%H:%M').time()
    except ValueError as fehler:
        raise argparse.ArgumentTypeError(str(fehler)) from fehler


def intervall(text):
    wert = float(text)
    if not math.isfinite(wert) or wert <= 0:
        raise argparse.ArgumentTypeError("Intervall muss endlich und größer als 0 sein")
    return wert


def positiv(text):
    if not re.fullmatch(r'[0-9]+', text) or int(text) <= 0:
        raise argparse.ArgumentTypeError('ganze Zahl größer als 0 erforderlich')
    return int(text)


def main(argv=None, *, naehte=None, plattform=None, umgebung=None):
    naehte = naehte if naehte is not None else Naehte()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--intervall', type=intervall, default=INTERVALL)
    parser.add_argument('--nur-pruefen', action='store_true')
    parser.add_argument('--einmal', action='store_true', help='eine Prüfung, niemals ausschalten')
    parser.add_argument('--spaetestens', type=uhrzeit,
                        help='lokale Tageszeit; nächstes Vorkommen nach dem Start, ab dann Aus trotz Arbeit')
    parser.add_argument('--nach-minuten', type=positiv, help='feste Frist ab Start in Minuten')
    parser.add_argument('--unter', type=positiv, help='Aus nach zwei Prüfungen mit weniger aktiven Orca-Sitzungen')
    parser.add_argument('--ohne-rundruf', action='store_true', help='nur Sendungen abschalten, nicht die Wartezeit')
    parser.add_argument('--start-zeit', type=startzeit, help=argparse.SUPPRESS)
    parser.add_argument('--marken-ordner', type=Path)
    parser.add_argument('--projekte-ordner', type=Path)
    args = parser.parse_args(argv)
    if (sys.platform if plattform is None else plattform) != 'win32':
        naehte.ausgabe('Fehler: PC-Aus ist nur unter Windows verfügbar.')
        return 2
    env = os.environ if umgebung is None else umgebung
    marken = args.marken_ordner or env.get('KS_RUHIG_DIR')
    if not marken:
        if not env.get('LOCALAPPDATA'):
            naehte.ausgabe('Fehler: LOCALAPPDATA fehlt; --marken-ordner oder KS_RUHIG_DIR setzen.')
            return 2
        marken = Path(env['LOCALAPPDATA']) / 'Temp' / 'ks_ruhig'
    projekte = args.projekte_ordner
    if projekte is None:
        if not env.get('USERPROFILE'):
            naehte.ausgabe('Fehler: USERPROFILE fehlt; --projekte-ordner setzen.')
            return 2
        projekte = Path(env['USERPROFILE']) / '.claude' / 'projects'
    # Das Fenster stempelt unmittelbar VOR Popen: auch ein Klick während des
    # Python-Starts muss jünger als dieser Start gelten, nicht als Datei von gestern.
    start = args.start_zeit if args.start_zeit is not None else naehte.jetzt()
    if start > naehte.jetzt():
        naehte.ausgabe('Fehler: Startzeit liegt in der Zukunft.')
        return 2
    naehte._alter_stopp = None
    frist = None
    if args.spaetestens is not None:
        frist = berechne_frist(start.astimezone(), args.spaetestens)
    if args.nach_minuten is not None:
        dauer = start.astimezone().replace(tzinfo=None) + timedelta(minutes=args.nach_minuten)
        frist = min(frist, dauer) if frist is not None else dauer
    if frist is not None:
        naehte.ausgabe(f'Spätestens-Zeitpunkt: {frist.isoformat(timespec="seconds")} lokale Zeit; '
                       'ab dann Aus auch bei laufender Arbeit.')
    zaehler = 0
    schwelle = 0
    vorige = None
    ergebnis = Pruefung(False, [], [])
    try:
        while True:
            _weiter(naehte, start)
            jetzt = naehte.jetzt()
            lokal = jetzt.astimezone()
            frist_erreicht = frist is not None and lokal.replace(tzinfo=None) >= frist
            if not frist_erreicht:
                ergebnis = pruefen(marken, projekte, jetzt, naehte, seit=vorige)
                _weiter(naehte, start)
                vorige = jetzt
                zaehler = zaehler + 1 if ergebnis.ruhig and not ergebnis.aktivitaet else 0
                details = ergebnis.gruende + ergebnis.hinweise
                if ergebnis.aktivitaet:
                    details.append('Aktivität seit vorheriger Prüfung: Sitzung '
                                   + ', '.join(ergebnis.aktivitaet))
                naehte.ausgabe(f"{lokal.isoformat(timespec='seconds')}: "
                              f"{'ruhig' if ergebnis.ruhig else 'nicht ruhig'} "
                              f"({zaehler}/{RUHIGE_PRUEFUNGEN}); " + '; '.join(details))
                if args.unter is not None:
                    anzahl = orca_sitzungen(naehte)
                    _weiter(naehte, start)
                    schwelle = schwelle + 1 if anzahl is not None and anzahl < args.unter else 0
                    naehte.ausgabe(f'Orca-Schwelle: {anzahl} < {args.unter} ({schwelle}/{SCHWELLE_PRUEFUNGEN})')
            # Wanduhr gegen den festen Zeitpunkt mit Datum, nicht nur die Uhrzeit
            # (Audit R1: Start 23:00 mit --spaetestens 07:00 darf nicht sofort auslösen).
            frist_erreicht = frist is not None and naehte.jetzt().astimezone().replace(tzinfo=None) >= frist
            schwelle_erreicht = schwelle >= SCHWELLE_PRUEFUNGEN
            if frist_erreicht or zaehler >= RUHIGE_PRUEFUNGEN or schwelle_erreicht:
                if frist_erreicht:
                    naehte.ausgabe('Spätestens-Zeit erreicht: Aus trotz Arbeit; ' +
                                   ('; '.join(ergebnis.gruende) or 'keine laufende Arbeit erkannt'))
                if args.nur_pruefen or args.einmal:
                    naehte.ausgabe(f'würde ausschalten (Vorwarnung {VORWARNUNG} s; Abbruch mit shutdown /a)')
                    return 0
                erzwungen = frist_erreicht or (schwelle_erreicht and zaehler < RUHIGE_PRUEFUNGEN)
                if erzwungen:
                    bezug = (frist.astimezone() if frist_erreicht else naehte.jetzt())
                    if not args.ohne_rundruf:
                        rundruf(naehte, bezug, start)
                    _weiter(naehte, start)
                auf_landen_warten(naehte, start, mit_mindestzeit=erzwungen)
                _weiter(naehte, start)
                if not erzwungen and (job := pruefjob_da(naehte)):
                    naehte.ausgabe(job)
                    zaehler = schwelle = 0
                    continue
                _weiter(naehte, start)
                code = aus_ausfuehren(naehte, start, erzwungen)
                if code is not None:
                    return code
                zaehler = schwelle = 0
                continue
            if args.einmal:
                naehte.ausgabe('Einmal-Prüfung beendet; kein Aus (zwei ruhige Prüfungen erforderlich).')
                return 0
            schlaf_ende = naehte.jetzt() + timedelta(seconds=args.intervall)
            if frist is not None:
                rest = (frist - naehte.jetzt().astimezone().replace(tzinfo=None)).total_seconds()
                schlaf_ende = min(schlaf_ende, naehte.jetzt() + timedelta(seconds=max(0, rest)))
            _schlafen_bis(naehte, start, schlaf_ende)
    except Abgebrochen:
        return 0
    except KeyboardInterrupt:
        naehte.ausgabe('Mit Strg+C beendet; kein weiterer Aus-Aufruf.')
        return 0


if __name__ == '__main__':
    sys.exit(main())
