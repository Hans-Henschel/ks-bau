"""Lauf-Huelle des Bau-Platzes, SYS-BAUPLATZ-01 E9 (#4833): der Platz haengt am Lauf.

`bauplatz.py laufen <stelle> -- <befehl>` startet eine losgeloeste Huelle (WMI),
die den Platz holt, den Befehl in einem Job-Objekt startet und den Platz beim
Ende des Befehls UND aller unbekannten Nachfahren im Job zurueckgibt. Der Rufer
folgt nur der Ausgabe; `nachsehen` und `abbrechen` arbeiten ueber den
Lauf-Ordner `<Ablage>_laeufe/<id>/` (Auftrag, ausgabe.log, huelle.json,
ende.json, abbruch). Ablage-Format unveraendert: Zusatzfelder `art`, `lauf`,
`sitzung`, `ueberlebende` nur am Eintrag.
Gerufen wird das Modul von `bauplatz.py` (Befehle) und per `python
bauplatz_lauf.py huelle <ordner>` (nur durch den WMI-Start).
"""
import contextlib
import ctypes
import json
import locale
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import bauplatz as b
import psutil
from job_objekt import Job
from start_hilfe import verborgen_kwargs

# 20 s / graph_starter._START_BELEG_KAPPE_S / meldet sich die Huelle so lange nicht:
# Abbruch-Marke und Exit 125; eine spaete Huelle startet dann nichts.
START_BELEG_KAPPE_S = 20.0
# 60 s / graph_starter._starte_lauf (timeout=60) / danach 125.
WMI_KAPPE_S = 60.0
# 10 s und 0,02 s / graph_starter._ERSETZ_KAPPE_S/_ERSETZ_PAUSE_S / ein lesender
# Rufer blockiert os.replace unter Windows kurz; danach lauter Fehler.
ERSETZ_KAPPE_S = 10.0
ERSETZ_PAUSE_S = 0.02
# 0,25 s / Rufer liest die Ausgabe fortlaufend (nur Datei-Stat, kein Prozess-Durchlauf).
FOLGE_TAKT_S = 0.25
# 0,1 s / Huelle wartet auf das Befehlsende, ohne den Takt abzuwarten.
BEFEHL_TAKT_S = 0.1
# 15 s / Huelle-Takt hoechstens 1 s (MARKE_TAKT_S) + laengste bekannte Blockade der Huelle
# (ERSETZ_KAPPE_S, 10 s Datei-Sperre) + 4 s Reserve / so lange wartet `abbrechen` auf die
# Antwort `abbruch-gesehen` der Huelle; ohne Antwort wird sie hart beendet. Zu kurz: eine
# arbeitende Huelle stirbt ohne Ordnung (Job schliesst, notierte Prozesse werden trotzdem
# abgewartet); zu lang: abbrechen wartet laenger bei haengender Huelle.
ABBRUCH_FRIST_S = 15.0
# 1 s / Spec E9 Runde 3 / hoechster Abstand, in dem die Huelle die Abbruch-Marke prueft.
MARKE_TAKT_S = 1.0
# Exit 125 / 127: Konvention GNU timeout/env; liefert der Befehl selbst diese
# Codes, entscheidet die Zeile `lauf-ende`.
EXIT_FEHLER = 125
EXIT_NICHT_GEFUNDEN = 127
# Dienste, die nach einem Lauf bleiben und den Platz NICHT halten (exakte
# Namen, klein). Quelle: Probe e9_unity_probe.md und Epic "Trace in Unreal
# Engine 5". Jeder andere Prozess im Job haelt den Platz (sicherer Fehler).
AUSNAHME_NAMEN = frozenset({
    'unity.licensing.client.exe', 'unitypackagemanager.exe', 'unitycrashhandler64.exe',
    'unityautoquitter.exe', 'conhost.exe', 'unrealtraceserver.exe'})
ID_MUSTER = re.compile(r'[0-9]+-[0-9a-f]{6}')

_WMI_PS1 = """\
param([string]$ParamFile)
$ErrorActionPreference = 'Stop'
try {
    $p = Get-Content -LiteralPath $ParamFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $si = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]$p.show_window }
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = [string]$p.commandline; CurrentDirectory = [string]$p.cwd; ProcessStartupInformation = $si }
    Write-Output ('ReturnValue={0} ProcessId={1}' -f $r.ReturnValue, $r.ProcessId)
} catch {
    Write-Output ('FEHLER: ' + $_.Exception.Message)
    exit 1
}
"""
_WMI_ANTWORT = re.compile(r'ReturnValue=(\d+) ProcessId=(\d+)')


# ---------------------------------------------------------------- Dateien

def laeufe_ordner(root=None):
    root = root or b.ordner()
    return root.with_name(root.name + '_laeufe')


def _ersetzen(src, dst):
    beginn = time.monotonic()
    versuche = 0
    while True:
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:
            versuche += 1
            if time.monotonic() - beginn >= ERSETZ_KAPPE_S:
                raise OSError(f'{Path(dst).name} nach {ERSETZ_KAPPE_S:g} s nicht ersetzbar '
                              f'({versuche} Versuche)') from exc
            time.sleep(ERSETZ_PAUSE_S)


def _json_schreiben(pfad, wert):
    pfad = Path(pfad)
    # E9 Runde 6 cr-3: eigener Zwischenname je Schreibvorgang (PID und Zufallsteil), damit zwei
    # gleichzeitige Aufrufe (Huelle und abbrechen) sich nicht ueber eine gemeinsame Zwischendatei
    # stoeren; bei jedem Fehlschlag bleibt keine Zwischendatei liegen.
    tmp = pfad.with_name(f'{pfad.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp')
    try:
        tmp.write_text(json.dumps(wert, ensure_ascii=True), encoding='utf-8')
        _ersetzen(tmp, pfad)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise


def _json_lesen(pfad):
    ende = time.monotonic() + 2
    while True:
        try:
            return json.loads(Path(pfad).read_text(encoding='utf-8'))
        except FileNotFoundError:
            return None
        except PermissionError:
            if time.monotonic() > ende:
                raise
            time.sleep(.005)


def _schreib(text, *, fehler=False):
    b._ausgabe(text, fehler=fehler)


# ---------------------------------------------------------------- Prozess-Nahtstellen

def _sitzung_lebt(auftrag, wo):
    """Test-Naht `wo`: 'warten' (Takt) oder 'start' (unmittelbar vor dem Start)."""
    return auftrag.get('sitzung') is None or b._lebt(auftrag['sitzung'])


def _prozess_name(pid):
    return psutil.Process(pid).name()


def _prozess_kommandozeile(pid):
    return psutil.Process(pid).cmdline()


def haelt_nicht(name, kommandozeile):
    """True, wenn der Prozess ein bekannter Dienst ist und den Platz nicht haelt.
    `kommandozeile()` wird nur bei dotnet.exe und MSBuild.exe gerufen, nur auf
    die Kennzeichen geprueft und nie ausgegeben; unlesbar = haelt."""
    if not name:
        return False
    n = name.lower()
    if n in AUSNAHME_NAMEN or n == 'vbcscompiler.exe':
        return True
    if n not in ('dotnet.exe', 'msbuild.exe'):
        return False
    try:
        teile = [t.lower() for t in kommandozeile()]
    except (psutil.Error, OSError):
        return False
    knoten = any('/nodemode:' in t for t in teile)
    if n == 'msbuild.exe':
        return knoten
    return (any('vbcscompiler.dll' in t for t in teile)
            or (knoten and any('msbuild.dll' in t for t in teile)))


def _ueberlebende(job, befehl_pid):
    """(halten, dienste). Ein leeres `halten` gilt nur nach einem Durchgang ohne
    verschwundene PID (E9 Runde 2, cr-3): sonst wird der Job erneut gefragt."""
    while True:
        halten, dienste, verschwunden = [], [], False
        for pid in job.pids():
            if pid == befehl_pid:
                continue
            try:
                name = _prozess_name(pid)
            except psutil.NoSuchProcess:
                verschwunden = True
                continue
            except (psutil.Error, OSError):
                name = None
            if haelt_nicht(name, lambda pid=pid: _prozess_kommandozeile(pid)):
                dienste.append((name, pid))
            else:
                halten.append((name or '?', pid))
        if halten or not verschwunden:
            return halten, dienste
        time.sleep(BEFEHL_TAKT_S)


def _fenster_titel(pids):
    """Titel der sichtbaren Fenster der Prozesse `pids` (user32, keine neue Abhaengigkeit)."""
    if os.name != 'nt':
        return []
    from ctypes import wintypes
    u = ctypes.WinDLL('user32', use_last_error=True)
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows.argtypes = [proc, wintypes.LPARAM]
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    titel = []

    def seite(hwnd, _):
        pid = wintypes.DWORD(0)
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            if n > 0:
                puffer = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(hwnd, puffer, n + 1)
                titel.append(puffer.value)
        return True

    u.EnumWindows(proc(seite), 0)
    return titel


class StartFehler(OSError):
    pass


def _starte_huelle(lauf_dir):
    """Einzige Start-Naht: Huelle per WMI loesgeloest starten (Baustein aus
    graph_starter._WMI_START_PS1). Die Huelle erbt die Umgebung nicht."""
    kommandozeile = subprocess.list2cmdline(
        [sys.executable, str(Path(__file__).resolve()), 'huelle', str(lauf_dir)])
    with tempfile.TemporaryDirectory(prefix='ks_bauplatz_') as tmp:
        ps1, param = os.path.join(tmp, 'start.ps1'), os.path.join(tmp, 'param.json')
        with open(ps1, 'w', encoding='utf-8-sig') as f:
            f.write(_WMI_PS1)
        with open(param, 'w', encoding='utf-8') as f:
            json.dump({'commandline': kommandozeile, 'cwd': str(Path(__file__).resolve().parent.parent),
                       'show_window': 0}, f)
        try:
            r = subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                 '-File', ps1, param],
                check=False, capture_output=True, text=True, encoding='utf-8', errors='replace',
                timeout=WMI_KAPPE_S, **verborgen_kwargs())
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise StartFehler(f'WMI-Start nicht moeglich ({type(exc).__name__})') from exc
    treffer = _WMI_ANTWORT.search(r.stdout or '')
    if r.returncode != 0 or not treffer or treffer.group(1) != '0':
        raise StartFehler(f'WMI-Start fehlgeschlagen (Exit {r.returncode}): '
                          f'{(r.stdout or "").strip()[:200]}')


# ---------------------------------------------------------------- Aufruf aus dem Lauf

def aus_lauf():
    """Id des eigenen Laufs, wenn dieser Aufruf aus einem laufenden Lauf kommt
    (Umgebung KS_BAUPLATZ_LAUF oder Huelle in der Elternkette), sonst None."""
    lid = os.environ.get('KS_BAUPLATZ_LAUF')
    laeufe = laeufe_ordner()
    if lid and ID_MUSTER.fullmatch(lid):
        try:
            h = _json_lesen(laeufe / lid / 'huelle.json')
            if h and b._lebt(h):
                return lid
        except (OSError, ValueError, KeyError, TypeError) as exc:
            _schreib(f'Lauf-Ordner {lid} uebersprungen (huelle.json unbrauchbar: '
                     f'{type(exc).__name__})', fehler=True)
    if not laeufe.is_dir():
        return None
    try:
        kette = {p.pid: p.create_time() for p in psutil.Process().parents()}
    except psutil.Error:
        return None
    for d in laeufe.iterdir():
        if (d / 'ende.json').exists():
            continue
        try:
            h = _json_lesen(d / 'huelle.json')
            if h and h['pid'] in kette and abs(kette[h['pid']] - h['start']) < b.START_TOLERANZ:
                return d.name
        except (OSError, ValueError, KeyError, TypeError) as exc:
            # E9 Runde 3 cr-3: ein beschaedigter Ordner sperrt nie andere Sitzungen.
            _schreib(f'Lauf-Ordner {d.name} uebersprungen (huelle.json unbrauchbar: '
                     f'{type(exc).__name__})', fehler=True)
    return None


def lauf_abweisung(befehl, stelle, lid):
    """(Exit, Text) fuer belegen/freigeben/laufen/abbrechen aus einem Lauf heraus."""
    if befehl == 'abbrechen':
        return 2, (f'aus dem eigenen Lauf heraus wird nicht abgebrochen (Lauf {lid}); '
                   'der Lauf endet mit seinem Befehl')
    auftrag = _json_lesen(laeufe_ordner() / lid / 'auftrag.json') or {}
    eigene = auftrag.get('stelle')
    gehalten = set(b.STELLEN) if eigene == 'mess' else {eigene}
    if befehl == 'freigeben':
        return 2, f'gibt der Lauf selbst frei (Lauf {lid})'
    if stelle in gehalten:
        return (4 if befehl == 'belegen' else EXIT_FEHLER), \
            f'haelt der eigene Lauf schon (Lauf {lid}, Stelle {eigene})'
    return (2 if befehl == 'belegen' else EXIT_FEHLER), \
        (f'aus einem Lauf heraus wird nichts belegt (Lauf {lid} haelt {eigene}); '
         'mehrere Stellen: "laufen mess"')


# ---------------------------------------------------------------- Rufer

def _ticket_bestimmen(args, streng=False):
    """(ticket, fehlertext) fuer laufen und abbrechen nach derselben Regel: im Ticket-Ordner
    gilt dessen Nummer (E9 Runde 3 cr-5), ausserhalb --ticket. `streng` (laufen): ein
    abweichendes --ticket wird abgelehnt, damit ein Lauf nie unter einer Nummer liegt, aus
    der ihn dieselbe Regel nicht mehr abbrechen laesst; abbrechen ignoriert es wie bisher."""
    from set_schalter import ticket_kennung_aus_cwd
    kennung = ticket_kennung_aus_cwd(str(Path.cwd()))
    if kennung is None:
        return args.ticket, None
    nr = int(kennung.removeprefix('ticket-'))
    if streng and args.ticket is not None and args.ticket != nr:
        return None, (f'--ticket {args.ticket} widerspricht dem Ticket-Ordner (#{nr}); '
                      '--ticket nur ausserhalb eines Ticket-Ordners')
    return nr, None


def _dekodieren(daten, ende=False):
    """(text, rest). UTF-8 (die Huelle setzt PYTHONIOENCODING=utf-8); was nicht UTF-8 ist,
    wird zeilenweise ueber die lokale Codepage gelesen (E9 Runde 3 cr-7). Ein am Ende
    abgeschnittenes Zeichen bleibt als `rest` fuer den naechsten Lesevorgang."""
    rest = b''
    try:
        return daten.decode('utf-8'), rest
    except UnicodeDecodeError as exc:
        if not ende and exc.reason == 'unexpected end of data' and exc.end == len(daten):
            daten, rest = daten[:exc.start], daten[exc.start:]
            try:
                return daten.decode('utf-8'), rest
            except UnicodeDecodeError:
                pass
    codepage = locale.getpreferredencoding(False)
    text = ''
    for zeile in daten.splitlines(keepends=True):
        try:
            text += zeile.decode('utf-8')
        except UnicodeDecodeError:
            text += zeile.decode(codepage, 'replace')
    return text, rest


class _Ausgabe:
    """Folgt `ausgabe.log`; schreibt ohne doppelte Zeilenumbrueche (cr-8): \r\n des
    Befehls wird zu \n, das Textende von stdout macht daraus genau einmal \r\n."""

    def __init__(self, pfad):
        self.pfad, self.pos, self.rest, self.cr = pfad, 0, b'', ''

    def holen(self):
        try:
            with open(self.pfad, 'rb') as f:
                f.seek(self.pos)
                daten = f.read()
        except FileNotFoundError:
            return
        self.pos += len(daten)
        if daten:
            self._schreiben(daten, False)

    def abschluss(self):
        self.holen()
        if self.rest or self.cr:
            self._schreiben(b'', True)

    def _schreiben(self, daten, ende):
        text, self.rest = _dekodieren(self.rest + daten, ende)
        text = self.cr + text
        self.cr = ''
        if text.endswith('\r') and not ende:
            text, self.cr = text[:-1], '\r'
        text = text.replace('\r\n', '\n')
        if text:
            sys.stdout.write(text.encode('ascii', 'backslashreplace').decode('ascii'))
            sys.stdout.flush()


def _folgen(lauf):
    """Ausgabe fortlaufend zeigen, bis ende.json da ist; Exit-Code des Befehls."""
    ausgabe = _Ausgabe(lauf / 'ausgabe.log')
    start = time.time()
    while True:
        ende = _json_lesen(lauf / 'ende.json')
        ausgabe.holen()
        if ende is not None:
            ausgabe.abschluss()
            return int(ende['exit'])
        h = _json_lesen(lauf / 'huelle.json')
        if h is not None and not b._lebt(h):
            if (lauf / 'ende.json').exists():
                continue
            ausgabe.abschluss()
            _schreib(f'bauplatz: Huelle tot ohne ende.json (Lauf {lauf.name}); Exit {EXIT_FEHLER}',
                     fehler=True)
            return EXIT_FEHLER
        if h is None and ((lauf / 'abbruch').exists()
                          or time.time() - start > START_BELEG_KAPPE_S + WMI_KAPPE_S):
            _schreib(f'bauplatz: Huelle von Lauf {lauf.name} hat sich nie gemeldet', fehler=True)
            return EXIT_FEHLER
        time.sleep(FOLGE_TAKT_S)


def _lauf_ordner_von(args):
    lid = args.lauf
    if not ID_MUSTER.fullmatch(lid):
        _schreib(f'Lauf-Nummer ungueltig: {lid}', fehler=True)
        return None
    lauf = laeufe_ordner() / lid
    if not (lauf / 'auftrag.json').exists():
        _schreib(f'Lauf {lid} unbekannt', fehler=True)
        return None
    return lauf


def laufen(args):
    if os.name != 'nt':
        _schreib('laufen gibt es nur unter Windows', fehler=True)
        return EXIT_FEHLER
    lid_ein = aus_lauf()
    if lid_ein:
        rc, text = lauf_abweisung('laufen', args.stelle, lid_ein)
        _schreib(text, fehler=True)
        return rc
    befehl = list(args.lauf_befehl or [])
    if not befehl:
        _schreib('Befehl hinter "--" fehlt', fehler=True)
        return 2
    try:
        sitzung = b._sitzung()
    except (ValueError, psutil.Error) as exc:
        sitzung = None
        _schreib(f'ACHTUNG: {exc}; der Lauf startet ohne Sitzungs-Pruefung (Sitzungsende '
                 'und Selbst-Verklemmung werden nicht erkannt)', fehler=True)
    ticket, fehler = _ticket_bestimmen(args, streng=True)
    if fehler:
        _schreib(fehler, fehler=True)
        return 2
    if ticket is None:
        _schreib('Ticket nicht erkannt; --ticket angeben', fehler=True)
        return 2
    if ticket <= 0:
        _schreib('Ticket muss positiv sein', fehler=True)
        return 2
    exe = shutil.which(befehl[0])
    if exe is None:
        _schreib(f'Befehl nicht gefunden: {befehl[0]}', fehler=True)
        return EXIT_NICHT_GEFUNDEN
    exe = os.path.abspath(exe)  # E9 Runde 2 cr-1: die Huelle startet aus anderem Arbeitsordner
    env = {}
    for name in args.env or []:
        if name not in os.environ:
            _schreib(f'--env {name}: Variable nicht gesetzt', fehler=True)
            return EXIT_FEHLER
        env[name] = os.environ[name]
    root = b.ordner()
    lid = f'{ticket}-{secrets.token_hex(3)}'
    lauf = laeufe_ordner(root) / lid
    lauf.mkdir(parents=True)
    auftrag = {
        'id': lid, 'stelle': args.stelle, 'ticket': ticket, 'paket': args.paket,
        'sitzung': sitzung, 'befehl': [exe] + befehl[1:], 'cwd': os.getcwd(), 'env': env,
        'ablage': str(root), 'ohne_zeile': bool(args.ohne_zeile), 'zeit': b._zeit(),
        'takt_s': b.WARTETAKT_S, 'lebenszeichen_s': b.LEBENSZEICHEN_S}
    _json_schreiben(lauf / 'auftrag.json', auftrag)
    try:
        _starte_huelle(lauf)
    except OSError as exc:
        # E9 Runde 3 cr-1: ein gemeldeter Startfehler beweist nicht, dass die Huelle fehlt
        # (WMI kann nach dem Anlegen scheitern). Marke setzen; lebt die Huelle schon, wird
        # sie ordentlich abgebrochen, erst dann heisst es "nicht gestartet".
        (lauf / 'abbruch').write_text(b._zeit(), encoding='utf-8')
        zusatz = ''
        try:
            h = _json_lesen(lauf / 'huelle.json')
            if h is not None and b._lebt(h):
                rc = _lauf_beenden(lauf, auftrag, ticket)
                zusatz = '; die Huelle lief schon und wurde abgebrochen'
                if rc != 0:
                    zusatz += f' (abbrechen Exit {rc})'
        except (OSError, ValueError, KeyError, TypeError) as exc2:
            zusatz = f'; Huelle nicht pruefbar ({type(exc2).__name__})'
        _schreib(f'Lauf {lid} nicht gestartet: {exc}{zusatz}', fehler=True)
        return EXIT_FEHLER
    ende = time.monotonic() + START_BELEG_KAPPE_S
    while not (lauf / 'huelle.json').exists() and not (lauf / 'ende.json').exists():
        if time.monotonic() > ende:
            (lauf / 'abbruch').write_text(b._zeit(), encoding='utf-8')
            _schreib(f'Lauf {lid}: Huelle meldete sich nicht binnen {START_BELEG_KAPPE_S:g} s; '
                     'Abbruch-Marke gesetzt, nichts startet', fehler=True)
            return EXIT_FEHLER
        time.sleep(.05)
    b._ausgabe(f'bauplatz: lauf {lid} (nachsehen {lid} / abbrechen {lid})')
    return _folgen(lauf)


def nachsehen(args):
    # E9 Runde 6 cr-1: aus dem eigenen Lauf heraus auf die eigene Lauf-Nummer wuerde die Ausgabe
    # in sich selbst kopieren und auf das eigene Ende warten; fremde Nummern bleiben lesbar.
    lid_ein = aus_lauf()
    if lid_ein and args.lauf == lid_ein:
        _schreib(f'nachsehen auf den eigenen Lauf {lid_ein} aus dem Lauf heraus wird abgelehnt '
                 '(er wuerde seine Ausgabe in sich selbst kopieren)', fehler=True)
        return EXIT_FEHLER
    lauf = _lauf_ordner_von(args)
    if lauf is None:
        return 2
    return _folgen(lauf)


def abbrechen(args):
    lid_ein = aus_lauf()
    if lid_ein:
        rc, text = lauf_abweisung('abbrechen', None, lid_ein)
        _schreib(text, fehler=True)
        return rc
    lauf = _lauf_ordner_von(args)
    if lauf is None:
        return 2
    auftrag = _json_lesen(lauf / 'auftrag.json')
    ticket, fehler = _ticket_bestimmen(args)
    if fehler:
        _schreib(fehler, fehler=True)
        return 2
    try:
        sitzung = b._sitzung()
    except (ValueError, psutil.Error):
        sitzung = None
    if ticket is None and sitzung is None:
        _schreib('Ticket nicht erkannt; --ticket angeben', fehler=True)
        return 2
    erlaubt = ((sitzung is not None and sitzung == auftrag.get('sitzung'))
               or (ticket is not None and ticket == auftrag['ticket']))
    if not erlaubt:
        _schreib(f"Lauf {lauf.name} gehoert #{auftrag['ticket']}; abbrechen nur aus dessen "
                 'Sitzung oder Ticket', fehler=True)
        return 5
    ende = _json_lesen(lauf / 'ende.json')
    if ende is not None:
        b._ausgabe(f"Lauf {lauf.name} war schon beendet (Exit {ende['exit']})")
        return 0
    rc = _lauf_beenden(lauf, auftrag, ticket)
    if rc == 0:
        ende = _json_lesen(lauf / 'ende.json')
        if (ende is not None and 'grund' not in ende
                and not (lauf / 'abbruch-gesehen').exists()):
            # Die Huelle hat die Marke nie gesehen und ist von selbst zu Ende gelaufen.
            b._ausgabe(f"Lauf {lauf.name} endete gleichzeitig von selbst (Exit {ende['exit']})")
            return 0
        b._ausgabe(f'Lauf {lauf.name} abgebrochen')
    return rc


def abbruch_wartet(root, lid):
    """Wartet gerade ein lebendes `abbrechen` auf die Prozesse dieses Laufs? (`abbruch-wartet`
    traegt PID und Startzeit des Rufers; stirbt er, gilt die Marke nicht mehr.)"""
    try:
        ident = _json_lesen(laeufe_ordner(root) / str(lid) / 'abbruch-wartet')
        return bool(ident) and b._lebt(ident)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _prozess_lebt(ident):
    """Test-Naht: lebt der Prozess (PID und Startzeit) noch?"""
    return b._lebt(ident)


def _job_liste_lesen(lauf):
    try:
        liste = _json_lesen(lauf / 'job.json') or []
        return [{'pid': int(x['pid']), 'start': float(x['start'])} for x in liste]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _schreib(f'job.json von Lauf {lauf.name} unbrauchbar ({type(exc).__name__}); '
                 'notierte Prozesse unbekannt', fehler=True)
        return []


def _ist_dienst(ident):
    """Ist der notierte Prozess ein bekannter Hilfsdienst, den ein normales Lauf-Ende bewusst
    leben laesst (haelt_nicht)? Nicht bestimmbar = kein Dienst (sicherer Fehler: warten)."""
    try:
        pid = ident['pid']
        return haelt_nicht(_prozess_name(pid), lambda: _prozess_kommandozeile(pid))
    except (psutil.Error, OSError, KeyError, TypeError):
        return False


def _warte_auf_prozesse(liste, text):
    """Wartet, bis keiner der notierten Prozesse (PID und Startzeit) mehr lebt, ausser den
    bekannten Hilfsdiensten (die lebt ein normales Ende bewusst weiter); Lebenszeichen
    statt Stoppuhr."""
    letzter = time.monotonic()
    while True:
        lebende = [x for x in liste if _prozess_lebt(x) and not _ist_dienst(x)]
        if not lebende:
            return
        if time.monotonic() - letzter >= b.LEBENSZEICHEN_S:
            b._ausgabe(f'Lebenszeichen: warte auf das Ende von {len(lebende)} Prozess(en) {text}',
                       fehler=True)
            letzter = time.monotonic()
        time.sleep(.05)


def _huelle_hart_beenden(h):
    """Huelle (PID und Startzeit geprueft) und ihre direkten Kinder beenden. Die Kinder
    werden vorher notiert und mit beendet, damit auch ein zwischen Popen und
    Job-Zuweisung angehaltener Befehl nie als haengender Prozess bleibt (cr-4).
    Liefert die Kinder (PID und Startzeit)."""
    kinder = []
    try:
        p = psutil.Process(h['pid'])
        if abs(p.create_time() - h['start']) >= b.START_TOLERANZ:
            return kinder
        with contextlib.suppress(psutil.Error):
            kinder = [{'pid': k.pid, 'start': k.create_time()} for k in p.children()]
        p.kill()
    except psutil.NoSuchProcess:
        pass
    for k in kinder:
        with contextlib.suppress(psutil.Error):
            q = psutil.Process(k['pid'])
            if abs(q.create_time() - k['start']) < b.START_TOLERANZ:
                q.kill()
    return kinder


def _lauf_beenden(lauf, auftrag, ticket):
    """Gemeinsamer Abbruch-Weg (abbrechen und Startfehler von laufen). Erst die Marke;
    die Huelle beendet Job, wartet auf dessen Prozesse, gibt frei und schreibt ende.json
    selbst (cr-2/4). Antwortet sie nicht binnen ABBRUCH_FRIST_S (kein `abbruch-gesehen`),
    wird sie hart beendet; dann wartet dieser Aufruf auf die vorher aus dem Job notierten
    Prozesse, bevor der Eintrag faellt und der Platz weitergeht. Exit 0 oder 1."""
    marke = lauf / 'abbruch'
    if not marke.exists():
        marke.write_text(b._zeit(), encoding='utf-8')
    # Solange dieser Aufruf lebt, gibt kein anderer Aufruf den Platz einer toten Huelle weiter.
    _json_schreiben(lauf / 'abbruch-wartet', b._ident())
    h = _json_lesen(lauf / 'huelle.json')
    zusatz = []
    if h is not None and b._lebt(h):
        beginn = time.monotonic()
        while (b._lebt(h) and not (lauf / 'abbruch-gesehen').exists()
               and time.monotonic() - beginn < ABBRUCH_FRIST_S):
            time.sleep(.05)
        if b._lebt(h) and not (lauf / 'abbruch-gesehen').exists():
            _schreib(f'Huelle {h["pid"]} antwortet nicht binnen {ABBRUCH_FRIST_S:g} s; '
                     'sie wird hart beendet', fehler=True)
            try:
                zusatz = _huelle_hart_beenden(h)
            except psutil.Error as exc:
                _schreib(f'Huelle {h["pid"]} nicht beendbar: {type(exc).__name__}', fehler=True)
                return 1
        letzter = time.monotonic()
        while b._lebt(h):
            if time.monotonic() - letzter >= b.LEBENSZEICHEN_S:
                b._ausgabe(f'Lebenszeichen: warte auf das Ende von Huelle {h["pid"]}', fehler=True)
                letzter = time.monotonic()
            time.sleep(.05)
    _warte_auf_prozesse(_job_liste_lesen(lauf) + zusatz, 'des abgebrochenen Laufs')
    pending = []
    root = Path(auftrag['ablage'])
    with b._transaktion(root, pending, True) as state:
        for e in list(state['eintraege']):
            if e.get('lauf') == lauf.name:
                kind = 'frei' if e['zustand'] == 'belegt' else 'warte-ende'
                b._ereignis(root, pending, e, kind, grund='abgebrochen', aufrufer_ticket=ticket)
                state['eintraege'].remove(e)
        b._bereinigen(root, state, pending)
        b._vergeben(root, state['eintraege'], pending)
    if _json_lesen(lauf / 'ende.json') is None:
        _json_schreiben(lauf / 'ende.json', {'exit': EXIT_FEHLER, 'grund': 'abgebrochen',
                                             'zeit': b._zeit()})
    with contextlib.suppress(OSError):
        (lauf / 'abbruch-wartet').unlink()
    return 0


# ---------------------------------------------------------------- Huelle

class _Stand:
    def __init__(self):
        self.nr = None
        self.frei = False
        self.halten = False  # Job nicht beendbar: Platz bleibt gehalten, bis die Huelle endet
        self.code = None     # Exit-Code des Befehls, sobald bekannt
        self.lauf = None     # Lauf-Ordner (Marke, job.json)
        self.job_pids = None  # zuletzt in job.json notierte PIDs
        self.abbruch = False  # Abbruch-Marke gesehen


def _abbruch_da(lauf):
    """Abbruch-Marke gesetzt? Beim ersten Sehen antwortet die Huelle mit `abbruch-gesehen`;
    daran erkennt `abbrechen`, dass sie reagiert (sonst wird sie nach ABBRUCH_FRIST_S hart beendet)."""
    lauf = Path(lauf)
    if not (lauf / 'abbruch').exists():
        return False
    gesehen = lauf / 'abbruch-gesehen'
    if not gesehen.exists():
        with contextlib.suppress(OSError):
            gesehen.write_text(b._zeit(), encoding='utf-8')
    return True


def _schlafen(lauf, sekunden):
    """Schlaeft hoechstens MARKE_TAKT_S am Stueck und prueft dazwischen die Marke. True = Marke da."""
    ende = time.monotonic() + sekunden
    while True:
        if _abbruch_da(lauf):
            return True
        rest = ende - time.monotonic()
        if rest <= 0:
            return False
        time.sleep(min(rest, MARKE_TAKT_S))


def _job_merken(st, job):
    """Prozesse des Jobs (PID und Startzeit) in job.json notieren, nur bei Aenderung; nie fatal.
    `abbrechen` wartet nach hartem Ende der Huelle auf genau diese Prozesse (cr-2)."""
    try:
        pids = sorted(job.pids())
        if pids == st.job_pids:
            return
        liste = []
        for pid in pids:
            with contextlib.suppress(psutil.Error):
                liste.append({'pid': pid, 'start': psutil.Process(pid).create_time()})
        _json_schreiben(st.lauf / 'job.json', liste)
        st.job_pids = pids
    except Exception:  # noqa: BLE001 - die Notiz darf keinen Lauf beenden
        return


def _selbstverklemmung(entries, auftrag):
    sitzung, stelle = auftrag.get('sitzung'), auftrag['stelle']
    if sitzung is None:
        return None
    hand = [e for e in entries if e['halter'] == sitzung and e['zustand'] == 'belegt'
            and e.get('art') != 'lauf']
    if any(e['stelle'] == stelle or 'mess' in (stelle, e['stelle']) for e in hand):
        return (f'erst freigeben: diese Sitzung haelt {", ".join(sorted({e["stelle"] for e in hand}))} '
                f'von Hand, das laesst {stelle} nie dran')
    if (stelle in ('bau', 'gui') and any(e['stelle'] in ('bau', 'gui') for e in hand)
            and b._vorn(entries, 'mess') is not None):
        return 'erst freigeben: ein mess wartet vorne und diese Sitzung haelt bau/gui von Hand'
    return None


def _grund_weg(state, nr, stelle):
    for ev in reversed(state['ereignisse']):
        if ev.get('nr') == nr and ev.get('stelle') == stelle and ev.get('ereignis') in (
                'erzwungen', 'warte-ende', 'fremd-frei', 'frei', 'tot-frei'):
            von = ev.get('aufrufer_ticket')
            return (f"Warteplatz wurde von #{von} geloest: {ev.get('grund')}" if von
                    else f"Eintrag nicht mehr da ({ev.get('ereignis')}: {ev.get('grund')})")
    return 'Eintrag nicht mehr da'


def _entfernen(root, auftrag, st, grund):
    """Den eigenen Warteplatz/Platz mit Ereignis entfernen (nie fremde Eintraege)."""
    if st.nr is None or st.frei:
        return
    pending = []
    with b._transaktion(root, pending, auftrag.get('ohne_zeile')) as state:
        for e in list(state['eintraege']):
            if e['nr'] == st.nr and e['stelle'] == auftrag['stelle'] and e.get('lauf') == auftrag['id']:
                b._ereignis(root, pending, e, 'frei' if e['zustand'] == 'belegt' else 'warte-ende',
                            grund=grund)
                state['eintraege'].remove(e)
        b._bereinigen(root, state, pending)
        b._vergeben(root, state['eintraege'], pending)
    st.frei = True


def _warte_runde(root, auftrag, me, st, erste):
    """Eine Transaktion des Wartens. (ergebnis, meldung, gehalten)."""
    stelle = auftrag['stelle']
    pending, ergebnis, meldung = [], None, None
    with b._transaktion(root, pending, auftrag.get('ohne_zeile')) as state:
        b._bereinigen(root, state, pending)
        entries = state['eintraege']
        own = next((e for e in entries if e.get('lauf') == auftrag['id']), None)
        problem = _selbstverklemmung(entries, auftrag)
        if own is None and st.nr is not None:
            ergebnis, meldung = 6, _grund_weg(state, st.nr, stelle)
            st.frei = True
        elif problem:
            if own is not None:
                if own['zustand'] == 'belegt':
                    # E9 Runde 2 (gemini): inzwischen uebergeben = normaler Freigabe-Weg
                    b._ereignis(root, pending, own, 'frei', grund=problem)
                    entries.remove(own)
                    b._vergeben(root, entries, pending)
                else:
                    b._ereignis(root, pending, own, 'warte-ende', grund=problem)
                    entries.remove(own)
                st.frei = True
            ergebnis, meldung = EXIT_FEHLER, problem
        else:
            if erste and auftrag.get('sitzung') is not None:
                for e in list(entries):
                    if (e['halter'] == auftrag['sitzung'] and e['zustand'] == 'wartet'
                            and e['stelle'] == stelle and e.get('art') != 'lauf'):
                        b._ereignis(root, pending, e, 'warte-ende', grund='durch laufen ersetzt')
                        entries.remove(e)
            if own is None:
                state['nummern'][stelle] += 1
                own = {'nr': state['nummern'][stelle], 'stelle': stelle,
                       'ticket': auftrag['ticket'], 'paket': auftrag['paket'], 'halter': me,
                       'aufruf': me, 'seit': b._zeit(), 'zustand': 'wartet',
                       'art': 'lauf', 'lauf': auftrag['id'], 'sitzung': auftrag.get('sitzung')}
                entries.append(own)
                st.nr = own['nr']
                b._ereignis(root, pending, own, 'wartet')
            b._vergeben(root, entries, pending, ausnahme=own)
            if own['zustand'] == 'wartet' and b._einlass(entries, own):
                own['zustand'] = 'belegt'
                own['seit'] = b._zeit()
                b._ereignis(root, pending, own, 'belegt')
            if own['zustand'] == 'belegt':
                return None, None, True
            halter = [f"#{e['ticket']} {e['stelle']}" for e in entries if e['zustand'] == 'belegt']
            meldung = f'wartet {stelle} Platz {own["nr"]}; Halter: {", ".join(halter)}'
    return ergebnis, meldung, False


def _warten(root, lauf, auftrag, me, say, st):
    """Reihe, Selbst-Verklemmung, Einlass. None = Platz gehalten, sonst Exit-Code.
    Eine kurze Datei-Sperre (PermissionError) wird begrenzt wiederholt wie in
    _setzen_melden; der Platz in der Reihe bleibt (E9 Runde 3 cr-6)."""
    erste, gesagt = True, False
    letzter_puls = time.monotonic()
    while True:
        zyklus = time.monotonic()
        if _abbruch_da(lauf):
            _entfernen(root, auftrag, st, 'abgebrochen')
            say('Abbruch-Marke: nichts gestartet')
            return EXIT_FEHLER
        if not _sitzung_lebt(auftrag, 'warten'):
            _entfernen(root, auftrag, st, 'Sitzung beendet')
            say('Sitzung beendet: der Platz wird nicht gehalten, nichts gestartet')
            return EXIT_FEHLER
        merk, beginn = (st.nr, st.frei), None
        while True:
            try:
                ergebnis, meldung, gehalten = _warte_runde(root, auftrag, me, st, erste)
                break
            except PermissionError:
                st.nr, st.frei = merk  # nicht festgeschriebene Runde: Stand zuruecknehmen
                beginn = beginn or time.monotonic()
                if time.monotonic() - beginn >= ERSETZ_KAPPE_S:
                    raise
                time.sleep(ERSETZ_PAUSE_S)
        if gehalten:
            return None
        erste = False
        if ergebnis is not None:
            say(meldung)
            return ergebnis
        if not gesagt or time.monotonic() - letzter_puls >= b.LEBENSZEICHEN_S:
            say(('Lebenszeichen: ' if gesagt else '') + meldung)
            gesagt = True
            letzter_puls = time.monotonic()
        _schlafen(lauf, b.WARTETAKT_S - (time.monotonic() - zyklus))


def _vorstart(root, lauf, auftrag, st):
    """Unmittelbar vor dem Start: Abbruch-Marke, Sitzung, eigener Eintrag. Kurze
    Datei-Sperren werden begrenzt wiederholt (cr-6); Marke und Sitzung werden in jedem
    Versuch und zuletzt nach der Eintrags-Pruefung erneut geprueft (Runde 5), denn eine
    Sperre verzoegert den Start, waehrend Sitzung oder Marke sich aendern koennen."""
    def _grund():
        if _abbruch_da(lauf):
            return 'Abbruch-Marke: nichts gestartet'
        if not _sitzung_lebt(auftrag, 'start'):
            return 'Sitzung beendet: Platz wird zurueckgegeben, nichts gestartet'
        return None

    beginn = None
    while True:
        grund = _grund()
        if grund:
            return grund
        try:
            with b._transaktion(root, [], auftrag.get('ohne_zeile')) as state:
                if not any(e['nr'] == st.nr and e['stelle'] == auftrag['stelle']
                           and e.get('lauf') == auftrag['id'] and e['zustand'] == 'belegt'
                           for e in state['eintraege']):
                    return 'eigener Eintrag nicht mehr da: nichts gestartet'
            return _grund()
        except PermissionError:
            beginn = beginn or time.monotonic()
            if time.monotonic() - beginn >= ERSETZ_KAPPE_S:
                raise
            time.sleep(ERSETZ_PAUSE_S)


def _ueberlebende_setzen(root, auftrag, st, liste):
    with b._transaktion(root, [], auftrag.get('ohne_zeile')) as state:
        for e in state['eintraege']:
            if e['nr'] == st.nr and e['stelle'] == auftrag['stelle'] and e.get('lauf') == auftrag['id']:
                if liste:
                    e['ueberlebende'] = [{'name': n, 'pid': p} for n, p in liste]
                else:
                    e.pop('ueberlebende', None)


def _puls(job, say, text):
    """Lebenszeichen. Nie fatal (E9 Runde 2 cr-7): ein Fehler bei Job-Frage oder
    Fenstertitel laesst nur die Zusatzzeile weg."""
    try:
        pids = set(job.pids())
    except Exception:  # noqa: BLE001 - Lebenszeichen darf keinen Lauf beenden
        pids = set()
    say(text)
    try:
        titel = _fenster_titel(pids) if pids else []
    except Exception:  # noqa: BLE001
        titel = []
    if titel:
        say('Fenster: ' + ' | '.join(repr(t) for t in titel))


def _liste(paare):
    return ', '.join(f'{n} (PID {p})' for n, p in paare)


def _env_zusammen(basis, *teile):
    """Umgebung ohne Ruecksicht auf Gross-/Kleinschreibung zusammenfuehren (Windows):
    spaeter genannte Namen ersetzen fruehere, nie ein doppelter Schluessel."""
    env = dict(basis)
    for teil in teile:
        for name, wert in teil.items():
            for alt in [k for k in env if k.upper() == name.upper()]:
                del env[alt]
            env[name] = wert
    return env


def _setzen_melden(root, auftrag, st, liste, say):
    """Zusatzfeld `ueberlebende` setzen. Kurze Datei-Sperren werden wie im Bestand
    wiederholt, jeder Fehler wird gemeldet und beendet nie den Lauf (cr-2)."""
    beginn = time.monotonic()
    while True:
        try:
            _ueberlebende_setzen(root, auftrag, st, liste)
            return
        except PermissionError as exc:
            if time.monotonic() - beginn >= ERSETZ_KAPPE_S:
                say(f'Zusatzfeld ueberlebende nicht gesetzt (PermissionError nach '
                    f'{ERSETZ_KAPPE_S:g} s: {exc}); der Lauf geht weiter')
                return
            time.sleep(ERSETZ_PAUSE_S)
        except Exception as exc:  # noqa: BLE001 - Zusatzfeld, nie fatal
            say(f'Zusatzfeld ueberlebende nicht gesetzt ({type(exc).__name__}: {exc}); '
                'der Lauf geht weiter')
            return


def _notbremse(job, say, st):
    """Job beenden und auf das Ende seiner Prozesse warten. True = leer; False = der Job
    ist nicht beendbar/abfragbar: der Platz bleibt gehalten, bis die Huelle endet."""
    try:
        job.beenden()
    except Exception as exc:  # noqa: BLE001
        st.halten = True
        say(f'Job nicht beendbar ({type(exc).__name__}: {exc}); der Platz bleibt gehalten, '
            'bis die Huelle endet')
        return False
    letzter = time.monotonic()
    while True:
        try:
            pids = job.pids()
        except Exception as exc:  # noqa: BLE001
            st.halten = True
            say(f'Job nicht abfragbar ({type(exc).__name__}: {exc}); der Platz bleibt gehalten, '
                'bis die Huelle endet')
            return False
        if not pids:
            return True
        if time.monotonic() - letzter >= b.LEBENSZEICHEN_S:
            say(f'Lebenszeichen: warte auf das Ende von {len(pids)} Prozess(en) des beendeten Jobs')
            letzter = time.monotonic()
        time.sleep(BEFEHL_TAKT_S)


def _abbruch_im_lauf(job, say, st):
    """Abbruch-Marke waehrend des Laufs: Job beenden, auf dessen Prozesse warten; die
    Huelle gibt danach auf dem normalen Weg frei (cr-2/4)."""
    st.abbruch = True
    say('Abbruch-Marke: der Lauf wird beendet')
    if _notbremse(job, say, st):
        with contextlib.suppress(Exception):
            job.schliessen()
    if st.code is not None:
        # E9 Runde 6 cr-4: der Befehl war schon zu Ende, abgebrochen wurden nur Ueberlebende;
        # sein Exit-Code kommt an (Rufer, ende.json, nachsehen). Ist der Befehl nicht zu Ende: 125.
        say(f'Befehl war mit Exit {st.code} zu Ende; Ueberlebende abgebrochen')
        return st.code
    return EXIT_FEHLER


def _beobachten(root, auftrag, job, proc, st, say):
    """Nach dem Start: auf den Befehl und alle unbekannten Nachfahren warten."""
    say(f'Lauf {auftrag["id"]} gestartet; Platz {auftrag["stelle"]} Nr {st.nr}')
    letzter = time.monotonic()
    while True:
        try:
            proc.wait(timeout=BEFEHL_TAKT_S)
            break
        except subprocess.TimeoutExpired:
            pass
        _job_merken(st, job)
        if _abbruch_da(st.lauf):
            return _abbruch_im_lauf(job, say, st)
        if time.monotonic() - letzter >= b.LEBENSZEICHEN_S:
            with contextlib.suppress(Exception):  # Lebenszeichen beendet nie einen Lauf
                _puls(job, say, f'Lebenszeichen: Lauf {auftrag["id"]} laeuft, Platz '
                                f'{auftrag["stelle"]} Nr {st.nr}')
            letzter = time.monotonic()
    code = st.code = proc.returncode & 0xFFFFFFFF
    say(f'lauf-ende exit={code}')
    gemeldet, letzter = None, time.monotonic()
    while True:
        halten, dienste = _ueberlebende(job, proc.pid)
        _job_merken(st, job)
        if not halten:
            break
        schluessel = tuple(sorted(p for _, p in halten))
        if schluessel != gemeldet:
            say(f'Platz {auftrag["stelle"]} bleibt gehalten, es laeuft noch: {_liste(halten)}')
            _setzen_melden(root, auftrag, st, halten, say)
            gemeldet, letzter = schluessel, time.monotonic()
        elif time.monotonic() - letzter >= b.LEBENSZEICHEN_S:
            with contextlib.suppress(Exception):
                _puls(job, say, f'Lebenszeichen: Platz {auftrag["stelle"]} gehalten wegen '
                                f'{_liste(halten)}')
            letzter = time.monotonic()
        if _schlafen(st.lauf, b.WARTETAKT_S):
            return _abbruch_im_lauf(job, say, st)
    if gemeldet is not None:
        _setzen_melden(root, auftrag, st, [], say)
    if dienste:
        say(f'Dienste laufen weiter (halten den Platz nicht): {_liste(dienste)}')
    job.entschaerfen()
    job.schliessen()
    return code


def _lauf(root, lauf, auftrag, log, say, st):
    job = proc = None
    try:
        env = _env_zusammen(os.environ, {'PYTHONIOENCODING': 'utf-8'}, auftrag.get('env', {}),
                            {'PYTHONUNBUFFERED': '1', 'KS_BAUPLATZ_LAUF': auftrag['id']})
        job = Job()
        cwd = auftrag['cwd']
        if not os.path.isdir(cwd):
            raise OSError(f'Arbeitsordner fehlt: {cwd}')  # kein FileNotFoundError (cr-9)
        try:
            proc = subprocess.Popen(auftrag['befehl'], cwd=cwd, env=env,
                                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=0x00000004 | 0x08000000)  # CREATE_SUSPENDED | CREATE_NO_WINDOW
        except FileNotFoundError as exc:
            if not os.path.isdir(cwd):
                raise OSError(f'Arbeitsordner fehlt: {cwd}') from exc
            say(f'Befehl nicht gefunden: {auftrag["befehl"][0]}')
            return EXIT_NICHT_GEFUNDEN
        job.zuweisen(proc.pid)
        _job_merken(st, job)
        grund = _vorstart(root, lauf, auftrag, st)
        if grund:
            st.abbruch = grund.startswith('Abbruch-Marke')
            _notbremse(job, say, st)
            say(grund)
            return EXIT_FEHLER
        psutil.Process(proc.pid).resume()
    except Exception as exc:  # noqa: BLE001 - Start nicht sicher: nichts laeuft ungeschuetzt
        if proc is not None and proc.poll() is None:
            proc.kill()
        if job is not None and proc is not None:
            _notbremse(job, say, st)
        say(f'Start nicht moeglich ({type(exc).__name__}: {exc}); nichts laeuft ungeschuetzt')
        return EXIT_FEHLER
    try:
        return _beobachten(root, auftrag, job, proc, st, say)
    except Exception as exc:  # noqa: BLE001 - nach dem Start: erst Job beenden, dann freigeben
        say(f'Fehler nach dem Befehlsstart ({type(exc).__name__}: {exc}); der Job wird beendet, '
            'danach wird der Platz freigegeben')
        if _notbremse(job, say, st):
            with contextlib.suppress(Exception):
                job.schliessen()
        return st.code if st.code is not None else EXIT_FEHLER


def _huelle(lauf, auftrag, log, say):
    root = Path(auftrag['ablage'])
    b.WARTETAKT_S = float(auftrag.get('takt_s', b.WARTETAKT_S))
    b.LEBENSZEICHEN_S = float(auftrag.get('lebenszeichen_s', b.LEBENSZEICHEN_S))
    if _abbruch_da(lauf):
        say('Abbruch-Marke vor dem Start: nichts gestartet')
        return EXIT_FEHLER
    me = b._ident()
    _json_schreiben(lauf / 'huelle.json', me)
    st = _Stand()
    st.lauf = lauf
    try:
        rc = _warten(root, lauf, auftrag, me, say, st)
        if rc is not None:
            return rc
        return _lauf(root, lauf, auftrag, log, say, st)
    finally:
        if st.halten:
            say('Platz bleibt gehalten, bis die Huelle endet; der naechste Aufruf bereinigt (Huelle tot)')
        else:
            try:
                _entfernen(root, auftrag, st, 'abgebrochen' if st.abbruch else 'Lauf beendet')
            except Exception as exc:  # noqa: BLE001 - Huelle endet; der naechste Aufruf bereinigt
                say(f'Platz nicht zurueckgegeben ({type(exc).__name__}); wird beim naechsten Aufruf '
                    'bereinigt (Huelle tot)')


def huelle_main(lauf_dir):
    lauf = Path(lauf_dir)
    rc = EXIT_FEHLER
    log = None

    def say(text):
        # Ein gescheitertes Schreiben beendet nie einen Lauf (E9 Runde 2 cr-7).
        try:
            log.write(('bauplatz: ' + str(text) + '\n').encode('ascii', 'backslashreplace'))
        except (OSError, ValueError, AttributeError):
            pass

    try:
        auftrag = _json_lesen(lauf / 'auftrag.json')
        with open(lauf / 'ausgabe.log', 'ab', buffering=0) as datei:
            log = datei
            try:
                rc = _huelle(lauf, auftrag, log, say)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                say(f'Ablage gestoert: {type(exc).__name__}: {exc}')
                if isinstance(exc, b._ZustandKaputt):
                    # Gleicher Hinweis wie bei den anderen Befehlen (nur bei unlesbarem
                    # Zustands-INHALT); Exit bleibt 125. Der Rufer gibt ausgabe.log aus.
                    say(b.ABLAGE_HINWEIS.format(ordner=auftrag.get('ablage', b.ordner())))
                rc = EXIT_FEHLER
            except Exception as exc:  # noqa: BLE001
                say(f'Huelle gescheitert: {type(exc).__name__}: {exc}')
                rc = EXIT_FEHLER
    except Exception:  # noqa: BLE001 - Auftrag/Log unlesbar: ende.json wird trotzdem versucht
        rc = EXIT_FEHLER
    finally:
        # ende.json auf jedem Weg versuchen; scheitert es, wird es gemeldet (Rufer sieht Huelle tot -> 125).
        try:
            _json_schreiben(lauf / 'ende.json', {'exit': rc, 'zeit': b._zeit()})
        except Exception as exc:  # noqa: BLE001
            say(f'ende.json nicht geschrieben ({type(exc).__name__}: {exc})')
    return rc


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'huelle':
        b._exit(huelle_main(sys.argv[2]))
    print('nur durch bauplatz.py laufen gerufen', file=sys.stderr)
    sys.exit(2)
