#!/usr/bin/env python3
"""Nomad 2.1.1: Batch-Auftragsliste und Einrichtung im Benutzerkonto.

Netzgrenze: keine System-Proxys, keine fremden HTTP-Inhalte in Diagnosen.
Die Einrichtung wird nur ausdruecklich ueber die Kommandozeile ausgeloest.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
from contextlib import contextmanager
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import ProxyHandler, Request, build_opener
import zipfile

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
BEGRENZER = ('<<<~', '~>>>')
ABLEHNUNGEN = {75: 'Last-Warteschlange voll', 76: 'Holen oder Anlegen gescheitert',
               77: 'Einrichtung des Workers unbrauchbar'}
REGEL = 'namespace "default" { capabilities = ["list-jobs", "read-job", "submit-job"] }'


class NomadFehler(RuntimeError):
    """Nur selbst erzeugte, inhaltsfreie Diagnosen."""


class NomadHTTPAussetzer(OSError):
    """HTTP-Antwort eines lebenden, voruebergehend unbereiten Dienstes."""


class NomadHTTPFehler(NomadFehler):
    def __init__(self, status):
        self.status = status
        super().__init__('auftragsliste_http_fehler: HTTP ' + str(status))


def einstellungen():
    pfad = Path(os.environ['KS_VERTEILER_CONFIG']) if 'KS_VERTEILER_CONFIG' in os.environ else ROOT / 'config/verteiler.json'
    try:
        config = json.loads(pfad.read_text(encoding='utf-8'))
    except (OSError, ValueError, UnicodeError):
        raise NomadFehler('Nomad-Einstellung fehlt, ist nicht lesbar oder ungueltig') from None
    if not isinstance(config, dict):
        raise NomadFehler('Nomad-Einstellung ist kein Objekt')
    # Optionales Feld an der Konfigurationsgrenze, Grundstellung laut E2-Vertrag.
    return config.get('nomad', {'adresse': 'http://127.0.0.1:4646', 'ordner': None})


def _ordner(config):
    if config['ordner'] is not None:
        p = Path(config['ordner'])
    else:
        if 'LOCALAPPDATA' not in os.environ:
            raise NomadFehler('Nomad-Ordner fehlt: LOCALAPPDATA oder nomad.ordner setzen')
        p = Path(os.environ['LOCALAPPDATA']) / 'ks-verteiler'
    if not p.is_absolute():
        raise NomadFehler('Nomad-Ordner muss absolut sein')
    return p


class Liste:
    def __init__(self, config=None):
        self.config = einstellungen() if config is None else config
        self.adresse = self.config['adresse'].rstrip('/')
        self.ordner = _ordner(self.config)
        self.netz = build_opener(ProxyHandler({}))

    def _token(self, name):
        try:
            token = (self.ordner / name).read_text(encoding='utf-8').strip()
        except (OSError, UnicodeError):
            raise NomadFehler('Nomad-Zugang fehlt oder ist nicht lesbar; einrichten pruefen') from None
        if not token:
            raise NomadFehler('Nomad-Zugang unvollstaendig; Einrichtung pruefen')
        return token

    def anfrage(self, methode, pfad, daten=None, *, token=None, neu=False):
        if token is None:
            token = self._token('einreich_token')
        kopf = {'Content-Type': 'application/json'}
        if token:
            kopf['X-Nomad-Token'] = token
        roh = None if daten is None else json.dumps(daten).encode('utf-8')
        req = Request(self.adresse + pfad, data=roh, headers=kopf, method=methode)
        try:
            try:
                # 30 s je Socket-Abfrage, Quelle: Auftrag (BAUCH; gemessene
                # Antworten < 1 s). Nur die Abfrage endet; als Verbindungsfehler
                # wird sie wiederholt, niemals der lebende Auftrag beendet.
                with self.netz.open(req, timeout=30) as antwort:
                    inhalt = antwort.read()
            except HTTPError as exc:
                # Nomad 2.1.1, gemessen am 29.12.: CAS-Konflikt und
                # Job-Validierung beide 500; Bootstrap bereits vergeben 400.
                # Nur klassifizieren, niemals fremden Antworttext weitergeben.
                with exc:
                    fehlertext = exc.read()
                if methode == 'POST' and pfad == '/v1/jobs' and exc.code == 500:
                    if neu and b'Enforcing job modify index 0: job already exists' in fehlertext:
                        return None
                    if re.match(rb'(?:1 error|[0-9]+ errors) occurred\b', fehlertext):
                        raise NomadFehler('Nomad lehnt den Auftrag als unzulässig ab') from None
                if (methode == 'POST' and pfad == '/v1/acl/bootstrap' and exc.code == 400
                        and fehlertext.startswith(b'ACL bootstrap already done')):
                    raise NomadFehler('Bootstrap bereits vergeben; Verwaltungs-Zugang fehlt; nichts ueberschrieben') from None
                if exc.code == 429 or 500 <= exc.code < 600:
                    raise NomadHTTPAussetzer('auftragsliste_nicht_erreichbar: Nomad voruebergehend nicht bereit') from None
                raise NomadHTTPFehler(exc.code) from None
        except NomadHTTPAussetzer:
            raise
        except (URLError, OSError, HTTPException):
            raise OSError('auftragsliste_nicht_erreichbar: Nomad nicht erreichbar') from None
        try:
            return json.loads(inhalt) if inhalt else None
        except (ValueError, UnicodeError):
            raise NomadFehler('Nomad-Antwort ist kein gueltiges JSON') from None

    def erreichbar(self):
        return bool(self.anfrage('GET', '/v1/status/leader'))

    def einreichen(self, auftrag, angaben):
        try:
            quelle = (ROOT / 'scripts/verteiler_worker.py').read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            raise NomadFehler('Worker-Quelltext fehlt oder ist nicht lesbar; nicht eingereicht') from None
        daten = json.dumps(angaben, ensure_ascii=True)
        if any(b in text for text in (quelle, daten) for b in BEGRENZER):
            raise NomadFehler('Nomad-Template-Begrenzer in Worker oder Angaben; nicht eingereicht')
        vorlagen = [{'EmbeddedTmpl': text, 'DestPath': 'local/' + name,
                     'LeftDelim': BEGRENZER[0], 'RightDelim': BEGRENZER[1]}
                    for name, text in (('worker.py', quelle), ('angaben.json', daten))]
        job = {'ID': auftrag, 'Name': auftrag, 'Type': 'batch', 'Datacenters': ['dc1'],
               'TaskGroups': [{'Name': 'bau', 'Count': 1,
                   'RestartPolicy': {'Attempts': 0, 'Mode': 'fail'},
                   'ReschedulePolicy': {'Attempts': 0, 'Interval': 0, 'Unlimited': True,
                                        'Delay': 5000000000, 'DelayFunction': 'constant'},
                   'Constraints': [{'LTarget': '${meta.ks_klon}', 'Operand': 'is_set'}],
                   'Tasks': [{'Name': 'worker', 'Driver': 'raw_exec',
                       'Config': {'command': '${meta.ks_python}',
                                  'args': ['${NOMAD_TASK_DIR}/worker.py', '${NOMAD_TASK_DIR}/angaben.json']},
                       'Env': {'KS_WORKER_KLON': '${meta.ks_klon}',
                               'KS_WORKER_ARBEIT': '${meta.ks_arbeit}'},
                       'Resources': {'CPU': 100, 'MemoryMB': 300}, 'Templates': vorlagen}]}]}
        # Zuordnung fuer den Ticket-Abbruch; ohne Ticket-Zweig kein Feld.
        if angaben.get('ticket_nr') is not None:
            job['Meta'] = {'ticket': angaben['ticket_nr']}
        return self.anfrage('POST', '/v1/jobs',
                            {'Job': job, 'EnforceIndex': True, 'JobModifyIndex': 0}, neu=True)

    def lage(self, auftrag):
        pfad = '/v1/job/' + quote(auftrag, safe='')
        stand = {'zustand': 'unbekannt', 'zuweisung': None, 'rechner': None, 'ablehnungen': [], 'grund': ''}
        try:
            job = self.anfrage('GET', pfad)
        except NomadHTTPFehler as exc:
            if exc.status == 404:
                return stand
            raise
        zuweisungen = self.anfrage('GET', pfad + '/allocations')
        zuweisungen = sorted(zuweisungen or [], key=lambda a: a['CreateIndex'])
        for a in zuweisungen:
            code = None
            ereignis = None
            treiber_ereignis = None
            for task in (a.get('TaskStates') or {}).values():
                for event in task.get('Events') or []:
                    ereignis = event['Type']
                    # Nomad 2.1.1 structs.TaskDriverFailure/TaskSetupFailure;
                    # nachfolgendes Not Restarting darf die Ursache nicht verdecken.
                    if event['Type'] in ('Driver Failure', 'Setup Failure'):
                        treiber_ereignis = event['Type']
                    if event['Type'] == 'Terminated':
                        code = event.get('ExitCode')
            if a['ClientStatus'] in ('lost', 'failed') or code in ABLEHNUNGEN:
                if a['ClientStatus'] == 'lost':
                    grund = 'Rechner ausgefallen'
                elif code in ABLEHNUNGEN:
                    grund = ABLEHNUNGEN[code]
                else:
                    grund = 'Worker-Programm nicht startbar' if code is None else 'Worker unerwartet beendet'
                ablehnung = {'rechner': a.get('NodeName') or a['NodeID'],
                             'zuweisung': a['ID'], 'exit_code': code, 'grund': grund}
                if code is None and a['ClientStatus'] == 'failed':
                    ablehnung['ereignis_typ'] = treiber_ereignis if treiber_ereignis is not None else ereignis
                stand['ablehnungen'].append(ablehnung)
        # Nur DesiredStatus run UND complete kann ein Ergebnis autorisieren.
        gueltig = [a for a in zuweisungen if a['DesiredStatus'] == 'run' and a['ClientStatus'] == 'complete']
        laufend = [a for a in zuweisungen if a['DesiredStatus'] == 'run' and a['ClientStatus'] == 'running']
        # Vor `Stop`: ein kurz vor dem Abbruch fertig gewordenes Ergebnis bleibt
        # abholbar. Abgebrochene Zuweisungen tragen DesiredStatus stop.
        if gueltig:
            a = gueltig[-1]
            stand.update(zustand='fertig', zuweisung=a['ID'], rechner=a.get('NodeName') or a['NodeID'])
        elif job.get('Stop'):
            stand['zustand'] = 'abgebrochen'
        elif laufend:
            a = laufend[-1]
            stand.update(zustand='laeuft', zuweisung=a['ID'], rechner=a.get('NodeName') or a['NodeID'])
        else:
            stand['zustand'] = 'wartet'
            gruende = []
            for evaluation in self.anfrage('GET', pfad + '/evaluations') or []:
                for gruppe, fehler in (evaluation.get('FailedTGAllocs') or {}).items():
                    for constraint, anzahl in (fehler.get('ConstraintFiltered') or {}).items():
                        gruende.append(str(gruppe) + ': ' + str(constraint) + ' (' + str(anzahl) + ')')
                    if fehler.get('NodesAvailable') == {} or fehler.get('NodesEvaluated') == 0:
                        gruende.append(str(gruppe) + ': kein passender Rechner')
                    if fehler.get('NodesExhausted'):
                        gruende.append(str(gruppe) + ': Rechner ohne freie Mittel')
            stand['grund'] = '; '.join(dict.fromkeys(gruende))
        return stand

    def abbrechen(self, auftrag):
        pfad = '/v1/job/' + quote(auftrag, safe='')
        try:
            self.anfrage('GET', pfad)
        except NomadHTTPFehler as exc:
            if exc.status == 404:
                raise NomadFehler('Unbekannter Auftrag; nichts abgebrochen') from None
            raise
        return self.anfrage('DELETE', pfad)

    def auftraege(self, ticket_nr):
        """Nicht beendete Jobs mit Meta.ticket (list-jobs genuegt)."""
        jobs = self.anfrage('GET', '/v1/jobs?meta=true') or []
        return [j['ID'] for j in jobs
                if (j.get('Meta') or {}).get('ticket') == ticket_nr and j['Status'] != 'dead']

    def zuweisungen(self, auftrag):
        pfad = '/v1/job/' + quote(auftrag, safe='') + '/allocations'
        try:
            antwort = self.anfrage('GET', pfad)
        except NomadHTTPFehler as exc:
            if exc.status == 404:
                return None
            raise
        if not antwort:  # Nomad antwortet auch fuer unbekannte Jobs mit 200 [].
            try:
                self.anfrage('GET', '/v1/job/' + quote(auftrag, safe=''))
            except NomadHTTPFehler as exc:
                if exc.status == 404:
                    return None
                raise
        return [{'rechner': a.get('NodeName') or a['NodeID'], 'status': a['ClientStatus']}
                for a in sorted(antwort or [], key=lambda a: a['CreateIndex'])]


def einreichen(auftrag, angaben):
    return Liste().einreichen(auftrag, angaben)


def lage(auftrag):
    return Liste().lage(auftrag)


def abbrechen(auftrag):
    return Liste().abbrechen(auftrag)


def auftraege(ticket_nr):
    return Liste().auftraege(ticket_nr)


def zuweisungen(auftrag):
    return Liste().zuweisungen(auftrag)


def erreichbar():
    return Liste().erreichbar()


def _programm(argv):
    try:
        p = subprocess.run(list(map(str, argv)), stdin=subprocess.DEVNULL,
                           capture_output=True, **verborgen_kwargs())
    except OSError:
        raise NomadFehler('Programm nicht startbar: ' + Path(argv[0]).name) from None
    if p.returncode:
        raise NomadFehler('Programm fehlgeschlagen: ' + Path(argv[0]).name)
    # icacls liefert lokalisierte Ausgabe in der Windows-Codepage.
    # Nur der Exit ist relevant; die Ausgabe wird weder benutzt noch dekodiert.
    if str(argv[0]).lower() == 'icacls':
        return ''
    # whoami liefert unter Windows die lokale Codepage; nur die ASCII-SID
    # wird verwendet. Ein Umlaut im verworfenen Benutzernamen darf nicht scheitern.
    fehler = 'replace' if str(argv[0]).lower() == 'whoami' else 'strict'
    return p.stdout.decode('utf-8', errors=fehler).strip()


def _atomar_schreiben(ziel, inhalt):
    """Nur vollstaendige EXE/HCL sichtbar machen; Tempdatei auf demselben Laufwerk."""
    datei = tempfile.NamedTemporaryFile(dir=ziel.parent, prefix=ziel.name + '.',
                                       suffix='.tmp', delete=False)
    temp = Path(datei.name)
    try:
        with datei:
            datei.write(inhalt)
            datei.flush()
            os.fsync(datei.fileno())
        os.replace(temp, ziel)
    finally:
        temp.unlink(missing_ok=True)


def _installieren(ordner, archiv, sha256):
    if archiv is None or sha256 is None:
        raise NomadFehler('--nomad-zip und --sha256 sind Pflicht')
    roh = Path(archiv).read_bytes()
    if hashlib.sha256(roh).hexdigest().lower() != sha256.lower():
        raise NomadFehler('Nomad-ZIP: SHA256 stimmt nicht')
    with zipfile.ZipFile(archiv) as z:
        # Nur die EXE lesen: kein extractall und keine fremden ZIP-Pfade.
        exe = z.read('nomad.exe')
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / 'nomad.exe'
    if ziel.exists() and ziel.read_bytes() != exe:
        raise NomadFehler('Andere Nomad-EXE vorhanden; nichts ersetzt')
    if not ziel.exists():
        _atomar_schreiben(ziel, exe)
    if _programm([ziel, 'version']).partition('\n')[0] != 'Nomad v2.1.1':
        raise NomadFehler('Nomad 2.1.1 erforderlich')


def _vorlage(rolle, ordner, werte):
    text = (ROOT / 'config/nomad' / (rolle + '.hcl')).read_text(encoding='utf-8')
    for name, wert in werte.items():
        text = text.replace('@' + name + '@', json.dumps(str(wert)))
    _atomar_schreiben(ordner / (rolle + '.hcl'), text.encode('utf-8'))


def _startzeit(k, h):
    zeiten = [wintypes.FILETIME() for _ in range(4)]
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    if not k.GetProcessTimes(h, *(ctypes.byref(z) for z in zeiten)):
        raise NomadFehler('Prozess-Startzeit nicht pruefbar; keine Instanz angefasst')
    return (zeiten[0].dwHighDateTime << 32) | zeiten[0].dwLowDateTime


@contextmanager
def _prozess(pid, programm, startzeit=None):
    """Windows-Griff bleibt von Bildpruefung bis Terminierung offen (kein PID-Rennen)."""
    if os.name != 'nt':
        raise NomadFehler('Agent-Verwaltung benoetigt Windows')
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.OpenProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    h = k.OpenProcess(0x100000 | 0x1000 | 1, False, pid)
    if not h:
        # 87: PID existiert nicht mehr. 5: kein eigener Prozess dieses Benutzers;
        # eigene Agenten sind oeffenbar. Eine neu vergebene PID ist kein Agent.
        if ctypes.get_last_error() in (87, 5):
            yield None
            return
        raise NomadFehler('Prozesskennung nicht pruefbar; keine Instanz angefasst')
    try:
        if k.WaitForSingleObject(h, 0) == 0:
            yield None
            return
        # Windows-Maximalpfad, Quelle Win32 QueryFullProcessImageNameW.
        laenge = wintypes.DWORD(32768)
        bild = ctypes.create_unicode_buffer(laenge.value)
        if not k.QueryFullProcessImageNameW(h, 0, bild, ctypes.byref(laenge)):
            raise NomadFehler('Programmpfad nicht pruefbar; keine Instanz angefasst')
        if os.path.normcase(str(Path(bild.value).resolve())) != os.path.normcase(str(programm.resolve())):
            yield None
            return
        if startzeit is not None and _startzeit(k, h) != startzeit:
            yield None
            return
        yield (k, h)
    finally:
        k.CloseHandle(h)


def _pid(ordner, rolle):
    p = ordner / (rolle + '.pid')
    return json.loads(p.read_text(encoding='ascii')) if p.exists() else None


def _laeuft(ordner, rolle):
    kennung = _pid(ordner, rolle)
    if kennung is None:
        return False
    with _prozess(kennung['pid'], ordner / 'nomad.exe', kennung['startzeit']) as griff:
        return griff is not None


def _http_port(text):
    ports = re.search(r'(?m)^ports\s*\{([^}]+)\}', text)
    http = None if ports is None else re.search(r'\bhttp\s*=\s*(\d+)\b', ports[1])
    if http is None or not 1 <= int(http[1]) <= 65535:
        raise NomadFehler('Agent-Konfiguration braucht einen ausdruecklichen HTTP-Port')
    return int(http[1])


def _server_adresse_pruefen(liste, text):
    try:
        adresse = urlsplit(liste.adresse)
        gueltig = (adresse.scheme == 'http' and adresse.hostname == '127.0.0.1' and
                   adresse.port == _http_port(text) and adresse.username is None and
                   adresse.password is None and adresse.path in ('', '/') and
                   not adresse.query and not adresse.fragment)
    except ValueError:
        gueltig = False
    if not gueltig:
        raise NomadFehler('Server-Adresse muss 127.0.0.1 und dem HTTP-Port der server.hcl entsprechen')


def starten(ordner, rolle):
    if _laeuft(ordner, rolle):
        print(rolle + ' laeuft bereits')
        return
    config = ordner / (rolle + '.hcl')
    if not config.is_file():
        raise NomadFehler('Agent nicht eingerichtet')
    # Eigene erzeugte HCL-Vorlagen: ausdruecklichen HTTP-Port lesen, kein
    # stiller Nomad-Standardport (Client und Server laufen auf demselben Rechner).
    text = config.read_text(encoding='utf-8')
    http = _http_port(text)
    liste = Liste({'adresse': 'http://127.0.0.1:' + str(http), 'ordner': str(ordner)})
    try:
        liste.anfrage('GET', '/v1/agent/health', token='')
    except NomadHTTPAussetzer:
        raise NomadFehler('HTTP-Port bereits belegt; kein Agent gestartet') from None
    except OSError:
        pass
    except NomadFehler:
        # Auch eine ablehnende/ungueltige HTTP-Antwort belegt einen fremden Dienst.
        raise NomadFehler('HTTP-Port bereits belegt; kein Agent gestartet') from None
    else:
        raise NomadFehler('HTTP-Port bereits belegt; kein Agent gestartet')
    logs = ordner / 'logs'
    logs.mkdir(parents=True, exist_ok=True)
    p = None
    try:
        with (logs / (rolle + '.log')).open('ab') as log:
            p = subprocess.Popen([str(ordner / 'nomad.exe'), 'agent', '-config=' + str(config)],
                cwd=ordner, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                close_fds=True, **verborgen_kwargs(subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0))
        with _prozess(p.pid, ordner / 'nomad.exe') as griff:
            if griff is None:
                raise NomadFehler('Agent bereits vor Speicherung seiner Kennung beendet; Log: ' + str(logs / (rolle + '.log')))
            k, h = griff
            kennung = {'pid': p.pid, 'startzeit': _startzeit(k, h)}
            (ordner / (rolle + '.pid')).write_text(json.dumps(kennung), encoding='ascii')
    except BaseException as exc:
        # Auch Pruef-/Startzeit-/Kontextfehler duerfen keinen unregistrierten
        # Agenten hinterlassen. Popen haelt den eigenen Griff, keine PID-Suche.
        if p is not None:
            try:
                if p.poll() is None:
                    p.terminate()
                    p.wait()
            except OSError:
                raise NomadFehler('Start fehlgeschlagen; Ende des eigenen Agenten nicht bestaetigt') from None
        if isinstance(exc, (NomadFehler, KeyboardInterrupt, SystemExit)):
            raise
        raise NomadFehler('Agent-Start oder Speicherung seiner Kennung fehlgeschlagen; eigenen Start beendet') from None
    # Takt 0,5 s laut Start-Vertrag; keine Frist fuer einen lebenden Prozess.
    _bereit(liste, ordner, rolle, pfad='/v1/agent/health', prozess=p, takt=0.5)
    print(rolle + ' gestartet')


def stoppen(ordner, rolle):
    kennung = _pid(ordner, rolle)
    if kennung is None:
        print(rolle + ' nicht gestartet')
        return
    with _prozess(kennung['pid'], ordner / 'nomad.exe', kennung['startzeit']) as griff:
        if griff is None:
            print(rolle + ' nicht gestartet')
            return
        k, h = griff
        if not k.TerminateProcess(h, 0):
            raise NomadFehler('Eigener Agent konnte nicht gestoppt werden')
        # Derselbe gepruefte Griff, keine spaetere PID-Abfrage und keine Stoppuhr.
        if k.WaitForSingleObject(h, 0xFFFFFFFF) != 0:
            raise NomadFehler('Ende des eigenen Agenten nicht bestaetigt')
    print(rolle + ' gestoppt')


def _geschuetzte_datei(pfad):
    # Erst leere Datei exklusiv anlegen, DACL vor JEDEM Inhalt setzen.
    try:
        fd = os.open(pfad, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        if pfad.is_symlink() or not pfad.is_file():
            raise NomadFehler('Zugangspfad ist keine regulaere Datei') from None
    else:
        os.close(fd)
    if os.name == 'nt':
        # SID statt lokalisierter Benutzer-/Gruppennamen; Token niemals im argv.
        import csv
        zeile = next(csv.reader([_programm(['whoami', '/user', '/fo', 'csv', '/nh'])]))
        sid = zeile[1]
        _programm(['icacls', pfad, '/inheritance:r', '/grant:r', '*' + sid + ':(F)'])
    else:
        os.chmod(pfad, 0o600)


def _bereit(liste, ordner, rolle, *, pfad='/v1/status/leader', prozess=None, takt=5):
    # Keine Stoppuhr. Bootstrap behaelt den Verteiler-Puls von 5 s;
    # starten prueft alle 0,5 s den eigenen Popen-Griff und Agent-Health.
    def lebt():
        return _laeuft(ordner, rolle) if prozess is None else prozess.poll() is None

    while lebt():
        try:
            if liste.anfrage('GET', pfad, token='') and lebt():
                return
        except OSError:
            pass
        except NomadHTTPFehler as exc:
            # Laut Nomad-Agent-API: Health liefert 500, solange ungesund.
            if exc.status != 500:
                raise
        if lebt():
            time.sleep(takt)
    raise NomadFehler('Agent vor Erreichbarkeit beendet; Log: ' + str(ordner / 'logs' / (rolle + '.log')))


def einrichten_server(liste, *, nomad_zip=None, sha256=None):
    ordner = liste.ordner
    pfade = [ordner / n for n in ('verwaltung_token', 'einreich_token')]
    config = ordner / 'server.hcl'
    text = (config if config.exists() else ROOT / 'config/nomad/server.hcl').read_text(encoding='utf-8')
    _server_adresse_pruefen(liste, text)
    inhalte = [p.read_text(encoding='utf-8').strip() if p.exists() else '' for p in pfade]
    if not (ordner / 'nomad.exe').exists() or nomad_zip is not None:
        _installieren(ordner, nomad_zip, sha256)
    if not config.exists():
        ip = _programm(['tailscale', 'ip', '-4'])
        _vorlage('server', ordner, {'DATEN': ordner / 'daten-server', 'RPC_IP': ip})
    for p, inhalt in zip(pfade, inhalte):
        if not inhalt:
            _geschuetzte_datei(p)
    starten(ordner, 'server')
    _bereit(liste, ordner, 'server')
    for token, typ in zip(inhalte, ('management', 'client')):
        if token:
            info = liste.anfrage('GET', '/v1/acl/token/self', token=token)
            if info['Type'] != typ:
                raise NomadFehler('Vorhandener Server-Zugang ungueltig; nichts ueberschrieben')
    verwaltung = inhalte[0]
    if not verwaltung:
        try:
            verwaltung = liste.anfrage('POST', '/v1/acl/bootstrap', {}, token='')['SecretID']
        except NomadHTTPFehler as exc:
            if exc.status == 403:
                raise NomadFehler('Bootstrap bereits vergeben; Verwaltungs-Zugang fehlt; nichts ueberschrieben') from None
            raise
        # Unmittelbar persistieren; kein weiterer API-Aufruf davor.
        pfade[0].write_text(verwaltung, encoding='utf-8')
    if not inhalte[1]:
        liste.anfrage('POST', '/v1/acl/policy/ks-einreichen',
                      {'Name': 'ks-einreichen', 'Description': 'KS Auftragsliste', 'Rules': REGEL}, token=verwaltung)
        einreich = liste.anfrage('POST', '/v1/acl/token',
                    {'Name': 'ks-einreichen', 'Type': 'client', 'Policies': ['ks-einreichen']}, token=verwaltung)['SecretID']
        pfade[1].write_text(einreich, encoding='utf-8')
    # Erst die gespeicherten Zugaenge pruefen, dann RPC im Tailnet freigeben.
    # Auch ein Wiederholungsaufruf holt eine fehlgeschlagene Freigabe nach.
    for pfad, typ in zip(pfade, ('management', 'client')):
        token = liste._token(pfad.name)
        info = liste.anfrage('GET', '/v1/acl/token/self', token=token)
        if info['Type'] != typ:
            raise NomadFehler('Server-Zugang ungueltig; keine Freigabe')
    _programm(['tailscale', 'serve', '--bg', '--yes', '--tcp=4647', 'tcp://127.0.0.1:4647'])
    print('Server bereits eingerichtet' if all(inhalte) else 'Server eingerichtet; Zugang nur in geschuetzten Dateien')


def einrichten_worker(liste, *, server_adresse, klon_quelle, zweig=None, nomad_zip=None, sha256=None):
    ordner = liste.ordner
    _installieren(ordner, nomad_zip, sha256)
    klon = ordner / 'klon'
    if klon.exists():
        if not (klon / '.git').exists():
            raise NomadFehler('Worker-Klon-Ort ist kein Klon; nichts ersetzt')
        if _programm(['git', '-C', klon, 'remote', 'get-url', 'origin']) != klon_quelle:
            raise NomadFehler('Worker-Klon hat eine andere Quelle; nichts ersetzt')
        # Stummer Abruf (< 1 Byte/s ueber 60 s, BAUCH, git-config-Doku) endet laut.
        _programm(['git', '-c', 'http.lowSpeedLimit=1', '-c', 'http.lowSpeedTime=60',
                   '-C', klon, 'fetch', 'origin'])
        ziel = 'origin/' + zweig if zweig is not None else '@{upstream}'
        if zweig is not None:
            _programm(['git', '-C', klon, 'checkout', zweig])
        _programm(['git', '-C', klon, 'merge', '--ff-only', ziel])
        if zweig is not None and (_programm(['git', '-C', klon, 'rev-parse', 'HEAD']) !=
                                  _programm(['git', '-C', klon, 'rev-parse', ziel])):
            raise NomadFehler('Worker-Klon weicht vom angeforderten Zweig ab; nichts zurueckgesetzt')
    else:
        args = ['git', 'clone']
        if zweig is not None:
            args += ['--branch', zweig]
        _programm([*args, '--', klon_quelle, klon])
    arbeit = ordner / 'arbeit'
    arbeit.mkdir(exist_ok=True)
    _vorlage('client', ordner, {'DATEN': ordner / 'daten-client', 'SERVER': server_adresse,
                               'KLON': klon, 'ARBEIT': arbeit, 'PYTHON': sys.executable})
    print('Worker eingerichtet; Start nur mit starten --worker')


def stand(liste):
    ergebnis = {'server': _laeuft(liste.ordner, 'server'), 'client': _laeuft(liste.ordner, 'client'),
                'erreichbar': False, 'rechner_bereit': [], 'grund': ''}
    try:
        ergebnis['erreichbar'] = bool(liste.anfrage('GET', '/v1/status/leader', token=''))
        # Node-Liste ist absichtlich nur fuer den Verwaltungs-Zugang sichtbar.
        nodes = liste.anfrage('GET', '/v1/nodes', token=liste._token('verwaltung_token'))
        ergebnis['rechner_bereit'] = [n['ID'] for n in nodes or [] if n['Status'] == 'ready' and n['SchedulingEligibility'] == 'eligible']
    except (OSError, NomadFehler) as exc:
        ergebnis['grund'] = str(exc)
    return ergebnis


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--adresse')
    p.add_argument('--ordner')
    unter = p.add_subparsers(dest='befehl', required=True)
    for name in ('einreichen', 'lage', 'abbrechen'):
        sub = unter.add_parser(name)
        sub.add_argument('auftrag')
        if name == 'einreichen':
            sub.add_argument('angaben')
    for name in ('einrichten', 'starten', 'stoppen'):
        sub = unter.add_parser(name)
        rolle = sub.add_mutually_exclusive_group(required=True)
        rolle.add_argument('--server', action='store_true')
        rolle.add_argument('--worker', action='store_true')
        if name == 'einrichten':
            sub.add_argument('--nomad-zip')
            sub.add_argument('--sha256')
            sub.add_argument('--server-adresse')
            sub.add_argument('--klon-quelle')
            sub.add_argument('--zweig')
    unter.add_parser('stand').add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    try:
        config = einstellungen()
        if a.adresse is not None:
            config['adresse'] = a.adresse
        if a.ordner is not None:
            config['ordner'] = a.ordner
        liste = Liste(config)
        if a.befehl == 'einrichten':
            if a.server:
                einrichten_server(liste, nomad_zip=a.nomad_zip, sha256=a.sha256)
            else:
                if not a.server_adresse or not a.klon_quelle:
                    raise NomadFehler('--server-adresse und --klon-quelle sind Pflicht')
                einrichten_worker(liste, server_adresse=a.server_adresse, klon_quelle=a.klon_quelle,
                                  zweig=a.zweig, nomad_zip=a.nomad_zip, sha256=a.sha256)
        elif a.befehl in ('starten', 'stoppen'):
            (starten if a.befehl == 'starten' else stoppen)(liste.ordner, 'server' if a.server else 'client')
        elif a.befehl == 'stand':
            info = stand(liste)
            print(json.dumps(info) if a.json else 'Server: {server}; Client: {client}; erreichbar: {erreichbar}; bereite Rechner: {rechner_bereit}; {grund}'.format(**info))
        elif a.befehl == 'einreichen':
            liste.einreichen(a.auftrag, json.loads(Path(a.angaben).read_text(encoding='utf-8')))
        elif a.befehl == 'lage':
            print(json.dumps(liste.lage(a.auftrag)))
        else:
            liste.abbrechen(a.auftrag)
        return 0
    except (OSError, ValueError, KeyError, NomadFehler, zipfile.BadZipFile) as exc:
        # Keine fremden Ausnahme-Inhalte, keine Request-Objekte oder Token.
        print(str(exc) if isinstance(exc, NomadFehler) else 'Nomad-Befehl fehlgeschlagen: ' + type(exc).__name__, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
