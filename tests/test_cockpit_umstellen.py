"""W14 E16: `scripts/cockpit_umstellen.py` gegen einen nachgebildeten Aufgabenplaner.

Faengt: falsche Reihenfolge, verlorene/ueberschriebene Sicherung, stehen gebliebene oder
deaktivierte Aufgaben nach Abbruch/Strg+C, Schreiben bei `--pruefen`. Faengt NICHT den echten
Aufgabenplaner, die echte Prozessliste und echte Daten (Trockenlauf und Live-Beleg).

SCHNITTSTELLE (bindend fuer den Bau):
  main(argv) -> int   argv = [] (umstellen) | ['--pruefen'] | ['--zurueck']; 0 = Erfolg, sonst != 0.
                      Strg+C (KeyboardInterrupt) faengt main selbst ab und gibt != 0 zurueck.
  Naehte = Modul-Attribute, zur AUFRUFZEIT nachgeschlagen (nie als Vorgabewert gebunden):
    schtasks(args: list[str]) -> str      einziger Weg zum Aufgabenplaner, args ohne 'schtasks'
                                          (Vorgabe: ks_ort_abgleich._schtasks). Benutzt:
                                          /query /fo csv /nh | /query /tn N /xml |
                                          /change /tn N /disable|/enable | /run /tn N |
                                          /create /tn N /xml DATEI /f
    prozessliste() -> list[dict]          alle Prozesse: name, pid, befehlszeile, sekunden (int);
                                          das Skript filtert selbst nach den drei Skriptnamen.
    uhr() -> float                       monotone Sekunden, nur fuer Lebenszeichen, keine Zeitgrenze.
    warten(sekunden) -> None              einziger Warteschritt (kein direktes time.sleep).
                                          Schritt 2: je Runde erst je Prozess eine
                                          Zeile (Skriptname, PID, Laufzeit in Sekunden), dann warten(10).
    aufgabe_startzeit(name) -> int        LastRunTime.Ticks vor /run (Get-ScheduledTaskInfo).
    aufgabe_ergebnis(name, nach=None) -> int | None
                                          Exit-Code nur bei LastRunTime.Ticks > nach und beendet;
                                          None = noch nicht neu gestartet oder laeuft noch.
                                          nach=None liest ohne Frischefilter (Attrappen-Altvertrag).
    git(args: list[str], ordner) -> str   Vorpruefung: ['rev-parse','--abbrev-ref','HEAD'],
                                          ['--no-optional-locks','status','--porcelain'], ['rev-parse','HEAD'],
                                          ['rev-parse','origin/main'] (['fetch', ...] erlaubt).
  Kopie = Elternordner von scripts/ aus `__file__`. Alter Ort = wurzeln.systemorte().hauptordner.
  Sicherung = %LOCALAPPDATA%/ks-bau/cockpit_umstellung/sicherung/<Name>.xml, UTF-16 mit BOM
  (Pfad wie ks_ort_abgleich.rueckweg_aufgabe(name, <...>/cockpit_umstellung)).
  Die an /create uebergebene Datei ist UTF-16 mit BOM.
  Nach /run kann der Prozess verzoegert erscheinen oder vor der ersten Abfrage enden.
  Startsuche: warten(0.5), Lebenszeichen alle 10 Sekunden, ohne Gesamtzeitgrenze.
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape, unescape

import pytest

SKRIPTE = Path(__file__).resolve().parents[1] / 'scripts'
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))
import ks_ort_abgleich  # noqa: E402
# Diese Importe rufen git auf: vor der Prozess-Sperre der Fixture laden.
import cockpit_kurz  # noqa: E402,F401
import wurzeln  # noqa: E402,F401

NAMEN = ('KS_cockpit_takt', 'KS_cockpit_tafel')
# Selbst gesetzte, unverwechselbare Werte (H3): sie duerfen in keinem Temp-Pfad zufaellig vorkommen.
FREMDE_PID = 740011
LAUFZEIT = 432117
# Notbremse der Attrappe gegen Endlosschleifen, keine Grenze des Skripts.
NOTBREMSE = 20000


def _xml(haupt, name):
    zusatz = ' --tafel' if name.endswith('tafel') else ''
    intervall = 'PT1M' if name.endswith('tafel') else 'PT15M'
    argumente = escape(f'"{haupt}\\scripts\\cockpit_takt_start.py"{zusatz}')
    return ('<?xml version="1.0" encoding="UTF-16"?>\n'
            '<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
            f'  <Triggers><TimeTrigger><Repetition><Interval>{intervall}</Interval></Repetition>'
            '<StartBoundary>2026-01-01T00:00:00</StartBoundary></TimeTrigger></Triggers>\n'
            # Settings-Form aus echter schreibgeschuetzter Windows-Abfrage;
            # keine echten Namen, Konten oder Pfade uebernommen. Aktiv: Enabled fehlt.
            '  <Settings><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>'
            '<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><ExecutionTimeLimit>PT0S</ExecutionTimeLimit>'
            '<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>'
            '<IdleSettings><Duration>PT10M</Duration><WaitTimeout>PT1H</WaitTimeout>'
            '<StopOnIdleEnd>true</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>'
            '<UseUnifiedSchedulingEngine>true</UseUnifiedSchedulingEngine></Settings>\n'
            '  <Actions><Exec><Command>C:\\Python\\pythonw.exe</Command>'
            f'<Arguments>{argumente}</Arguments>'
            f'<WorkingDirectory>{escape(str(haupt))}</WorkingDirectory></Exec></Actions>\n'
            '</Task>\n')


def _kern(xml):
    """Programm, Argumente, Arbeitsordner, Takt."""
    werte = []
    for feld in ('Command', 'Arguments', 'WorkingDirectory', 'Interval'):
        werte.append(unescape(re.search(f'<{feld}>(.*?)</{feld}>', xml, re.S)[1], {'&quot;': '"'}))
    return tuple(werte)


def _decode(roh):
    return roh.decode('utf-16' if roh[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig')


class Welt:
    """Aufgabenplaner, Prozessliste, Uhr und Git als Attrappe."""

    def __init__(self, tmp_path):
        self.ort = tmp_path / 'ort'
        self.haupt = self.ort / 'Bau_System'
        self.kopie = self.ort / 'Bau_System.fremd' / 'ks-bau' / '_haupt'
        self.local = tmp_path / 'local'
        self.sicherung = self.local / 'ks-bau' / 'cockpit_umstellung' / 'sicherung'
        for ordner in ('docs/vorhaben', 'docs/worker', 'scripts'):
            (self.haupt / ordner).mkdir(parents=True)
        (self.kopie / 'scripts').mkdir(parents=True)
        for wurzel in (self.haupt, self.kopie):
            (wurzel / 'scripts/cockpit_takt_start.py').write_text('', encoding='utf-8')
        self.aufgaben = {n: dict(xml=_xml(self.haupt, n), aktiv=True) for n in NAMEN}
        self.alt = self.stand()
        self.ereignisse = []
        self.fremde = []
        self.laeufe = {}
        self.gestartet = set()
        self.startzeiten = dict.fromkeys(NAMEN, 1)
        self.exit = {}
        self.fehler = {}
        self.warte = []
        self.zeit = 0
        self.verboten = []
        self.schmutzig = ''
        self.pfad_beim_lauf = None
        self.sicherung_vor_erster_aenderung = None
        self.schritte = 0

    # -- Beobachtung --------------------------------------------------------
    def stand(self):
        return {n: (_kern(a['xml']), a['aktiv']) for n, a in self.aufgaben.items()}

    def neu(self):
        """Erwarteter Zustand nach der Umstellung."""
        return {n: (_kern(_xml(self.kopie, n)), True) for n in NAMEN}

    def sicherungen(self):
        if not self.sicherung.is_dir():
            return {}
        return {p.stem: p.read_bytes() for p in sorted(self.sicherung.glob('*.xml'))}

    def aendernde(self):
        return [e for e in self.ereignisse if e[0] in ('disable', 'enable', 'create', 'run')]

    def stellen(self, art, name=None):
        return [i for i, e in enumerate(self.ereignisse)
                if e[0] == art and (name is None or e[1] == name)]

    def fremd(self, pid, ordner, skript, runden, sekunden=LAUFZEIT):
        self.fremde.append(dict(name='python.exe', pid=pid, sekunden=sekunden, runden=runden,
                                befehlszeile=f'python.exe "{ordner}\\scripts\\{skript}"'))

    # -- Fehler-Einspeisung -------------------------------------------------
    def _schritt(self, schluessel=None):
        self.schritte += 1
        if self.schritte > NOTBREMSE:
            raise RuntimeError('Attrappe: Notbremse, das Skript dreht sich im Kreis')
        if schluessel in self.fehler:
            raise self.fehler.pop(schluessel)  # genau einmal

    def _tick(self):
        for name in list(self.laeufe):
            self.laeufe[name]['runden'] -= 1
            if self.laeufe[name]['runden'] <= 0:
                del self.laeufe[name]

    # -- Naehte -------------------------------------------------------------
    def schtasks(self, args):
        args = [str(a) for a in args]
        befehl = args[0].lower()
        name = args[args.index('/tn') + 1].lstrip('\\') if '/tn' in args else None
        if befehl == '/query':
            if '/xml' in args:
                self._schritt(('query', name))
                a = self.aufgaben[name]
                xml = a['xml'].replace('<Enabled>false</Enabled>', '').replace('<Enabled>true</Enabled>', '')
                if not a['aktiv']:
                    xml = xml.replace('</Settings>', '<Enabled>false</Enabled></Settings>')
                return xml
            self._schritt()
            return ''.join(f'"\\{n}","N/A","Ready"\n' for n in self.aufgaben)
        if befehl == '/change':
            art = 'disable' if '/disable' in [a.lower() for a in args] else 'enable'
        elif befehl in ('/run', '/create'):
            art = befehl[1:]
        else:
            self.verboten.append(args)
            raise RuntimeError(f'Attrappe: unerwarteter Planer-Befehl {args}')
        if self.sicherung_vor_erster_aenderung is None:
            self.sicherung_vor_erster_aenderung = self.sicherungen()
        self._schritt((art, name))
        if art == 'create':
            assert '/f' in args
            roh = Path(args[args.index('/xml') + 1]).read_bytes()
            assert roh[:2] in (b'\xff\xfe', b'\xfe\xff'), 'an /create geht eine UTF-16-Datei'
            self.ereignisse.append(('create', name, len(self._cockpit_prozesse())))
            if ('ignorieren', name) in self.fehler:
                del self.fehler['ignorieren', name]
                return ''
            xml = _decode(roh)
            self.aufgaben[name] = dict(xml=xml.replace('<Enabled>false</Enabled>', ''),
                                       aktiv='<Enabled>false<' not in xml)
            return ''
        self.ereignisse.append((art, name))
        if art == 'run':
            if not self.aufgaben[name]['aktiv']:
                raise RuntimeError('Attrappe: deaktivierte Aufgabe laesst sich nicht starten')
            kern = _kern(self.aufgaben[name]['xml'])
            zeile = self.pfad_beim_lauf or f'"{kern[0]}" {kern[1]}'
            self.gestartet.add(name)
            self.startzeiten[name] += 1
            if name == NAMEN[1]:
                (self.daten / 'tafel.json').write_text(json.dumps({
                    'zustand': 'ok', 'versuch_um': f'lauf-{self.startzeiten[name]}', 'fehler': None}), encoding='utf-8')
            self.laeufe[name] = dict(name='pythonw.exe', pid=7000 + NAMEN.index(name),
                                     befehlszeile=zeile, sekunden=1, runden=3)
        else:
            self.aufgaben[name]['aktiv'] = art == 'enable'
        return ''

    def _cockpit_prozesse(self):
        muster = ('cockpit_takt_start.py', 'cockpit_erzeuger.py', 'cockpit_quellen.py')
        return [p for p in self.fremde if any(m in p['befehlszeile'] for m in muster)]

    def prozessliste(self):
        self._schritt('prozessliste')
        liste = [{k: v for k, v in p.items() if k != 'runden'}
                 for p in [*self.fremde, *self.laeufe.values()]]
        self._tick()
        return liste

    def uhr(self):
        return self.zeit

    def warten(self, sekunden):
        self._schritt('warten')
        self.zeit += sekunden
        assert sekunden > 0
        self.warte.append((sekunden, bool(self._cockpit_prozesse())))
        for p in list(self.fremde):
            if p['runden'] is not None:
                p['runden'] -= 1
                if p['runden'] <= 0:
                    self.fremde.remove(p)
        self._tick()

    def aufgabe_startzeit(self, name):
        self._schritt(('startzeit', name))
        return self.startzeiten[name]

    def aufgabe_ergebnis(self, name, nach=None):
        self._schritt(('ergebnis', name))
        laeuft = name in self.laeufe
        self._tick()
        if laeuft or name not in self.gestartet:
            return None
        if nach is not None and self.startzeiten[name] <= nach:
            return None
        return self.exit.get(name, 0)

    def git(self, args, ordner):
        self._schritt('git')
        args = [str(a) for a in args]
        assert Path(ordner).resolve() == self.kopie.resolve(), 'Vorpruefung gilt der Kopie'
        if args == ['rev-parse', '--abbrev-ref', 'HEAD']:
            return 'main\n'
        if args == ['--no-optional-locks', 'status', '--porcelain']:
            return self.schmutzig
        if args in (['rev-parse', 'HEAD'], ['rev-parse', 'origin/main']):
            return 'a' * 40 + '\n'
        if args[0] == 'fetch':
            return ''
        raise RuntimeError(f'Attrappe: unerwarteter git-Aufruf {args}')


@pytest.fixture
def welt(tmp_path, monkeypatch):
    quelle = SKRIPTE / 'cockpit_umstellen.py'
    assert quelle.is_file(), 'scripts/cockpit_umstellen.py fehlt'
    w = Welt(tmp_path)
    for name in ('KS_PAPIER_ROOT', 'KS_STATE_ROOT', 'REPO_ROOT'):
        monkeypatch.setenv(name, 'x')
        monkeypatch.delenv(name)
    monkeypatch.setenv('KS_SYSTEM_ORT', str(w.ort))
    monkeypatch.setenv('LOCALAPPDATA', str(w.local))
    w.daten = tmp_path / 'cockpit/assets/daten'
    w.daten.mkdir(parents=True)
    (w.daten / 'tickets.json').write_text(json.dumps(dict(zustand='ok', daten={})), encoding='utf-8')
    (w.daten / 'tafel.json').write_text(json.dumps({
        'zustand': 'ok', 'versuch_um': 'alt', 'fehler': None}), encoding='utf-8')
    # Ausgabe ist eine Systemgrenze: kein Shell-Override, den die Vorpruefung verbietet.
    import cockpit_erzeuger
    monkeypatch.delenv('KS_COCKPIT_ORDNER', raising=False)
    monkeypatch.setattr(cockpit_erzeuger, 'ausgabeort', lambda: w.daten.parent.parent)
    # Das Skript liegt in der Kopie: so leitet es sie aus __file__ ab.
    ziel = w.kopie / 'scripts/cockpit_umstellen.py'
    shutil.copyfile(quelle, ziel)
    spec = importlib.util.spec_from_file_location('cockpit_umstellen_e16', ziel)
    modul = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, modul)
    spec.loader.exec_module(modul)
    w.ergebnis_echt = modul.aufgabe_ergebnis
    w.info_echt = modul._aufgabe_info
    monkeypatch.setattr(modul, '_aufgabe_info', lambda name: dict(
        start=w.startzeiten[name], laeuft=name in w.laeufe, exit=w.exit.get(name, 0)))
    for naht in ('schtasks', 'prozessliste', 'warten', 'uhr',
                 'aufgabe_startzeit', 'aufgabe_ergebnis', 'git'):
        monkeypatch.setattr(modul, naht, getattr(w, naht))
    def powershell(code):
        assert 'Export-ScheduledTask' in code, code
        name = next(n for n in NAMEN if n in code)
        return w.schtasks(['/query', '/tn', name, '/xml'])

    monkeypatch.setattr(modul, '_powershell', powershell)
    # ks_ort_abgleich.registrierte_abfragen() geht an dieselbe Attrappe.
    monkeypatch.setattr(ks_ort_abgleich, '_schtasks', w.schtasks)
    if 'scripts.ks_ort_abgleich' in sys.modules:
        monkeypatch.setattr(sys.modules['scripts.ks_ort_abgleich'], '_schtasks', w.schtasks)

    # Sperre: kein Weg am Test vorbei zum echten Planer, Prozess oder zur echten Uhr.
    def verboten(*args, **kwargs):
        w.verboten.append(args)
        raise RuntimeError(f'Test: echter Prozess/Schlaf verboten: {args}')

    monkeypatch.setattr(subprocess, 'run', verboten)
    monkeypatch.setattr(subprocess, 'Popen', verboten)
    monkeypatch.setattr(time, 'sleep', verboten)
    w.modul = modul
    yield w
    assert w.verboten == []


def _lauf(welt, capsys, *argv):
    try:
        rc = welt.modul.main(list(argv))
    except KeyboardInterrupt:
        pytest.fail('main faengt Strg+C nicht selbst ab')
    aus = capsys.readouterr()
    return rc, aus.out + aus.err


def _wie_vorher(welt, vorher):
    assert welt.stand() == vorher
    assert all(aktiv for _, aktiv in welt.stand().values())


@pytest.mark.parametrize('code', ['0x800710E0', '2147946720', '-2147020576'])
@pytest.mark.parametrize('fehler', [None, 'abgleich', 'prozess', 'anderer'])
def test_abgelehnter_start_wartet_auf_laufenden(welt, capsys, monkeypatch, fehler, code):
    original = welt.modul.schtasks
    def planer(args):
        if args[0] == '/run' and args[-1] == NAMEN[0]:
            if fehler == 'anderer':
                # Echter Startfehler ohne laufende/neue Instanz bleibt ein Abbruch.
                raise ks_ort_abgleich.AbgleichFehler('Zugriff verweigert')
            original(args)  # Planung gewinnt das Rennen unmittelbar vor /run.
            if fehler == 'abgleich':
                raise ks_ort_abgleich.AbgleichFehler(f'schtasks /run endete mit Exit 1: {code}')
            if fehler == 'prozess':
                raise subprocess.CalledProcessError(1, ['schtasks', *args], stderr=code)
            return code
        return original(args)
    monkeypatch.setattr(welt.modul, 'schtasks', planer)
    rc, text = _lauf(welt, capsys)
    if fehler == 'anderer':
        assert rc != 0 and welt.stand() == welt.alt
        assert not welt.stellen('run', NAMEN[0])
    else:
        assert rc == 0, text
        assert welt.stand() == welt.neu()
        assert all(f'{n}: {welt.kopie}, exit=0' in text for n in NAMEN)
        assert not welt.laeufe
        assert len(welt.stellen('run', NAMEN[0])) == 1


@pytest.mark.parametrize('zweiter_exit', [0, 7])
def test_quellen_aussetzer_bekommt_zweiten_takt(welt, capsys, monkeypatch, zweiter_exit):
    planer = welt.modul.schtasks
    ergebnis = welt.modul.aufgabe_ergebnis
    pfad = welt.daten / 'tickets.json'
    starts = []
    def starten(args):
        result = planer(args)
        if args[0] == '/run' and args[-1] == NAMEN[0]:
            starts.append(welt.startzeiten[NAMEN[0]])
            if len(starts) == 2:
                welt.exit[NAMEN[0]] = zweiter_exit
        return result
    def lesen(name, nach=None):
        code = ergebnis(name, nach)
        if name == NAMEN[0] and code is not None:
            pfad.write_text(json.dumps({'zustand': 'fehler' if len(starts) == 1 else 'ok'}),
                            encoding='utf-8')
        return code
    monkeypatch.setattr(welt.modul, 'schtasks', starten)
    monkeypatch.setattr(welt.modul, 'aufgabe_ergebnis', lesen)
    rc, text = _lauf(welt, capsys)
    assert len(starts) == 2, text
    assert starts[1] > starts[0]
    assert 'tickets' in text and 'Aussetzer' in text
    assert text.count('KS_cockpit_takt: Prozess ') == 2
    if zweiter_exit:
        assert rc != 0 and 'exit=7' in text
        _wie_vorher(welt, welt.alt)
        assert not welt.stellen('run', NAMEN[1])
    else:
        assert rc == 0, text
        assert welt.stand() == welt.neu()
        assert 'Quellen ok: 1' in text
        assert len(welt.stellen('run', NAMEN[1])) == 1


@pytest.mark.parametrize('zweite_lesung', [False, True])
def test_tafel_huelle_zwischen_den_lesungen(welt, capsys, monkeypatch, zweite_lesung):
    startzeit = welt.modul.aufgabe_startzeit
    ergebnis = welt.modul.aufgabe_ergebnis
    planer = welt.modul.schtasks
    schlafen = welt.modul.warten
    pfad = welt.daten / 'tafel.json'
    erster_fertig = False
    eingeschoben = False
    def zeit(name):
        nonlocal eingeschoben
        alt = startzeit(name)
        if name == NAMEN[1] and not eingeschoben and (erster_fertig or not zweite_lesung):
            eingeschoben = True
            # Ein kompletter planmaessiger Lauf zwischen den zwei Lesungen.
            planer(['/run', '/tn', name])
            welt.ereignisse[-1] = ('plan', name)
            welt.laeufe.pop(name)
        return alt
    def lesen(name, nach=None):
        nonlocal erster_fertig
        code = ergebnis(name, nach)
        if name == NAMEN[1] and code is not None and zweite_lesung and not erster_fertig:
            erster_fertig = True
            pfad.write_text(json.dumps({'zustand': 'fehler', 'versuch_um': 'erster-fehler'}),
                            encoding='utf-8')
            return 1
        return code
    def warten(sekunden):
        # Die Attrappe liefert keinen weiteren Lauf: unfrisch darf nicht warten.
        assert welt.zeit < 5, 'Heiler eingeschobener Lauf als nicht frisch verworfen'
        schlafen(sekunden)
    monkeypatch.setattr(welt.modul, 'aufgabe_startzeit', zeit)
    monkeypatch.setattr(welt.modul, 'aufgabe_ergebnis', lesen)
    monkeypatch.setattr(welt.modul, 'warten', warten)
    rc, text = _lauf(welt, capsys)
    assert eingeschoben
    assert rc == 0, text
    assert welt.stand() == welt.neu()
    assert 'nicht frisch' not in text
    assert len(welt.stellen('plan', NAMEN[1])) == 1
    assert len(welt.stellen('run', NAMEN[1])) == int(zweite_lesung)


@pytest.mark.parametrize('fehler', ['abgleich', 'prozess'])
@pytest.mark.parametrize('laufzustand', ['laeuft', 'beendet', 'kein_lauf'])
def test_run_fehler_mit_neuem_lauf_wartet(welt, capsys, monkeypatch, fehler, laufzustand):
    planer = welt.modul.schtasks
    def starten(args):
        if args[0] == '/run' and args[-1] == NAMEN[0]:
            if laufzustand != 'kein_lauf':
                planer(args)
                if laufzustand == 'beendet':
                    welt.laeufe.clear()
                else:
                    # Auch Running allein ist Beleg, LastRunTime kann noch alt sein.
                    welt.startzeiten[NAMEN[0]] = 1
            if fehler == 'abgleich':
                raise ks_ort_abgleich.AbgleichFehler('Die Anforderung wurde abgelehnt')
            raise subprocess.CalledProcessError(1, ['schtasks', *args],
                                               stderr='Die Anforderung wurde abgelehnt')
        return planer(args)
    schlafen = welt.modul.warten
    def warten(sekunden):
        if NAMEN[0] in welt.gestartet:
            welt.startzeiten[NAMEN[0]] = 2
        schlafen(sekunden)
    monkeypatch.setattr(welt.modul, 'schtasks', starten)
    monkeypatch.setattr(welt.modul, 'warten', warten)
    rc, text = _lauf(welt, capsys)
    if laufzustand == 'kein_lauf':
        assert rc != 0 and 'Die Anforderung wurde abgelehnt' in text
        _wie_vorher(welt, welt.alt)
    else:
        assert rc == 0, text
        assert welt.stand() == welt.neu()
        assert '/run' in text and 'abwarten' in text
        assert not welt.laeufe
        assert len(welt.stellen('run', NAMEN[0])) == 1


def test_tafel_quelle_zaehlt_nicht_beim_vergleich(welt, capsys, monkeypatch):
    tafel = welt.daten / 'tafel.json'
    tafel.write_text(json.dumps(dict(zustand='ok')), encoding='utf-8')
    original = welt.modul.schtasks
    def planer(args):
        if args[0] == '/run':
            tafel.write_text(json.dumps(dict(zustand='fehler')), encoding='utf-8')
        return original(args)
    monkeypatch.setattr(welt.modul, 'schtasks', planer)
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert 'Quellen ok: 1' in text
    assert welt.modul._quellenstand() == {'tickets': 'ok'}


def test_bereits_laufend_meldet_nur_alle_zehn_sekunden(welt, capsys, monkeypatch):
    original = welt.modul._aufgabe_info
    meldungen = []
    def info(name):
        if name == NAMEN[0] and welt.stellen('enable', name) and welt.zeit < 21:
            return dict(start=1, laeuft=True, exit=267009)
        return original(name)
    warten = welt.modul.warten
    def schritt(sekunden):
        text = capsys.readouterr().out
        if 'Aufgabe laeuft bereits' in text:
            meldungen.append(welt.zeit)
        warten(sekunden)
    monkeypatch.setattr(welt.modul, '_aufgabe_info', info)
    monkeypatch.setattr(welt.modul, 'warten', schritt)
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert len(meldungen) == 3
    assert all(b - a >= 10 for a, b in zip(meldungen, meldungen[1:]))


@pytest.mark.parametrize('wert', ['probe', '', '   '])
def test_vorpruefung_verbietet_cockpit_ordner(welt, capsys, monkeypatch, wert):
    monkeypatch.setenv('KS_COCKPIT_ORDNER', wert)
    rc, text = _lauf(welt, capsys)
    assert rc != 0
    assert 'KS_COCKPIT_ORDNER' in text and 'Probe-Ordner' in text
    assert not welt.aendernde() and not welt.sicherungen()


def test_index_datei_ist_keine_quellenhuelle(welt, capsys):
    (welt.daten / 'index.json').write_text(json.dumps(dict(schema=1, quellen=['tickets'],
        sammler_lauf_um='2026-12-28T10:00:00Z')), encoding='utf-8')
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert 'Quellen ok: 1' in text
    assert welt.stand() == welt.neu()


def _tafel_folgen(welt, monkeypatch, folgen):
    """Nur Planer/Dateigrenze ersetzen; zweiter Lauf entsteht durch die Planung."""
    planer = welt.modul.schtasks
    ergebnis = welt.modul.aufgabe_ergebnis
    schlafen = welt.modul.warten
    pfad = welt.daten / 'tafel.json'
    alter_text = pfad.read_text(encoding='utf-8') if pfad.exists() else None
    fertig = {}
    ende = None

    def starten(args):
        result = planer(args)
        if args[0] == '/run' and args[-1] == NAMEN[1]:
            if alter_text is None:
                pfad.unlink(missing_ok=True)
            else:
                pfad.write_text(alter_text, encoding='utf-8')
        return result

    def lesen(name, nach=None):
        nonlocal ende
        code = ergebnis(name, nach)
        if name != NAMEN[1] or code is None:
            return code
        start = welt.startzeiten[name]
        if start not in fertig:
            nummer = len(fertig)
            assert nummer < len(folgen), 'unerwarteter weiterer Tafel-Lauf'
            exit_code, zustand, frisch = folgen[nummer]
            fertig[start] = exit_code
            if frisch:
                pfad.write_text(json.dumps({'zustand': zustand,
                    'versuch_um': f'versuch-{start}', 'fehler': 'TAFEL-TESTFEHLER'}), encoding='utf-8')
            if ende is None:
                ende = welt.zeit
        return fertig[start]

    def warten(sekunden):
        schlafen(sekunden)
        if ende is not None and welt.zeit - ende >= 22 and len(fertig) == 1:
            # Ein nachgebildeter planmaessiger Start, kein zweites /run.
            name = NAMEN[1]
            if welt.startzeiten[name] in fertig:
                welt.ereignisse.append(('plan', name))
                welt.startzeiten[name] += 1
                welt.laeufe[name] = {'name': 'pythonw.exe', 'pid': 7001, 'sekunden': 1,
                    'befehlszeile': f'pythonw.exe "{welt.kopie}/scripts/cockpit_takt_start.py" --tafel',
                    'runden': 3}

    monkeypatch.setattr(welt.modul, 'schtasks', starten)
    monkeypatch.setattr(welt.modul, 'aufgabe_ergebnis', lesen)
    monkeypatch.setattr(welt.modul, 'warten', warten)
    return fertig


@pytest.mark.parametrize('erneut', [False, True])
@pytest.mark.parametrize('vorzustand', ['ok', 'fehler', 'fehlt', 'unlesbar'])
def test_tafel_aussetzer_wartet_naechsten_lauf(welt, capsys, monkeypatch, erneut, vorzustand):
    if erneut:
        rc, text = _lauf(welt, capsys)
        assert rc == 0, text
        welt.ereignisse.clear()
    sicherung = welt.sicherungen()
    pfad = welt.daten / 'tafel.json'
    if vorzustand == 'fehlt':
        pfad.unlink()
    elif vorzustand == 'unlesbar':
        pfad.write_text('{kaputt', encoding='utf-8')
    else:
        pfad.write_text(json.dumps({'zustand': vorzustand, 'versuch_um': 'vorher'}), encoding='utf-8')
    # Auch ein vorher kranker Stand braucht einen frischen Lauf, nicht nur Exit 0.
    folgen = [(1, 'fehler', vorzustand == 'ok'),
              (0, 'ok', True) if vorzustand == 'ok' else (1, 'fehler', True)]
    fertig = _tafel_folgen(welt, monkeypatch, folgen)
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert len(fertig) == 2, 'Erfolg ohne den zweiten planmaessigen Lauf'
    assert welt.stand() == welt.neu()
    assert 'exit=1' in text and 'zustand=' in text and 'Aussetzer' in text
    assert len(welt.stellen('run', NAMEN[1])) == 1
    assert len(welt.stellen('plan', NAMEN[1])) == 1
    assert len(welt.stellen('create', NAMEN[0])) == (0 if erneut else 1)
    assert text.count('KS_cockpit_tafel: Warten:') >= 3
    if vorzustand != 'ok':
        assert 'vorher nicht ok' in text
    if erneut:
        assert welt.sicherungen() == sicherung


@pytest.mark.parametrize('erneut', [False, True])
@pytest.mark.parametrize('code,zustand,frisch', [(1, 'fehler', True), (0, 'fehler', True),
                                               (1, 'ok', False)])
def test_tafel_bleibt_aus_rollt_zurueck(welt, capsys, monkeypatch, erneut, code, zustand, frisch):
    if erneut:
        rc, text = _lauf(welt, capsys)
        assert rc == 0, text
        welt.ereignisse.clear()
    vorher = welt.stand()
    fertig = _tafel_folgen(welt, monkeypatch, [(code, zustand, frisch)] * 2)
    rc, text = _lauf(welt, capsys)
    assert rc != 0, text
    assert len(fertig) == 2
    _wie_vorher(welt, vorher)
    assert f'exit={code}' in text and f'zustand={zustand}' in text
    assert 'TAFEL-TESTFEHLER' in text if frisch else 'nicht frisch' in text
    assert '--zurueck' in text
    assert len(welt.stellen('run', NAMEN[1])) == 1


def test_unlesbare_fremde_befehlszeile_zaehlt_nicht(welt, capsys, monkeypatch):
    fremd = {'name': 'python.exe', 'pid': FREMDE_PID, 'sekunden': 1,
             'befehlszeile': 'python -c "cockpit_quellen.py'}
    original = welt.modul.prozessliste
    monkeypatch.setattr(welt.modul, 'prozessliste', lambda: [fremd, *original()])
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert welt.modul._prozess_argumente(fremd) == []
    assert welt.stand() == welt.neu()
    assert len(welt.stellen('create', NAMEN[0])) == 1
    assert str(FREMDE_PID) not in text


@pytest.mark.parametrize('zustand', ['ausgefallen', 'ungueltig', 'fehlt'])
@pytest.mark.parametrize('beim_aktivieren', [False, True])
def test_quelle_faellt_nach_umstellung_aus(welt, capsys, monkeypatch, zustand, beim_aktivieren):
    original = welt.modul.aufgabe_ergebnis
    planer = welt.modul.schtasks
    def ausfall():
        p = welt.daten / 'tickets.json'
        if zustand == 'fehlt':
            p.unlink(missing_ok=True)
        else:
            p.write_text(json.dumps(dict(zustand=zustand, daten=None)), encoding='utf-8')
    def ergebnis(name, nach=None):
        code = original(name, nach)
        if name == NAMEN[0] and code == 0 and not beim_aktivieren:
            ausfall()
        return code
    def schtasks(args):
        result = planer(args)
        if beim_aktivieren and '/enable' in args:
            ausfall()  # Planmaessiger Takt darf sofort nach Aktivierung enden.
        return result
    monkeypatch.setattr(welt.modul, 'schtasks', schtasks)
    monkeypatch.setattr(welt.modul, 'aufgabe_ergebnis', ergebnis)
    rc, text = _lauf(welt, capsys)
    assert rc != 0, text
    _wie_vorher(welt, welt.alt)
    assert 'tickets' in text
    assert len(welt.stellen('run', NAMEN[0])) == 2
    assert not welt.stellen('run', NAMEN[1])


@pytest.mark.parametrize('fremdstart', [False, True])
def test_start_waehrend_eigener_takt_laeuft(welt, capsys, monkeypatch, fremdstart):
    original = welt.modul.schtasks
    info = welt.modul._aufgabe_info
    abfragen = 0
    def zustand(name):
        nonlocal abfragen
        if name == NAMEN[0] and welt.stellen('enable', name) and not welt.stellen('run', name):
            abfragen += 1
            if abfragen <= 2:
                if fremdstart:
                    welt.startzeiten[name] = 2
                    welt.gestartet.add(name)
                return dict(start=welt.startzeiten[name], laeuft=True, exit=267009)
        return info(name)
    def planer(args):
        if args[0] == '/run' and args[-1] == NAMEN[0]:
            assert abfragen >= 3, 'run vor Ende der bereits laufenden Instanz'
        return original(args)
    monkeypatch.setattr(welt.modul, '_aufgabe_info', zustand)
    monkeypatch.setattr(welt.modul, 'schtasks', planer)
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert welt.stand() == welt.neu()
    assert len(welt.stellen('run', NAMEN[0])) == (0 if fremdstart else 1)


@pytest.mark.parametrize('mit_klammer', [False, True])
def test_rueckweg_zeile_ist_kopierbar(welt, capsys, monkeypatch, mit_klammer):
    if mit_klammer:
        welt.local = welt.local / 'Ordner (alt)'
        welt.sicherung = welt.local / 'ks-bau/cockpit_umstellung/sicherung'
        monkeypatch.setenv('LOCALAPPDATA', str(welt.local))
    original = welt.modul.schtasks
    def planer(args):
        if args[0] == '/create':
            raise RuntimeError('dauerhaft')
        return original(args)
    monkeypatch.setattr(welt.modul, 'schtasks', planer)
    rc, text = _lauf(welt, capsys)
    assert rc != 0
    zeilen = [z for z in text.splitlines() if z.startswith('schtasks /create')]
    assert len(zeilen) == 2
    assert all(z.endswith(' /f') and ' (stellt' not in z for z in zeilen)
    assert 'stellt die gesicherte Definition wieder her' in text


@pytest.mark.parametrize('papier', ['', '   '])
def test_vorpruefung_leerer_papier_ort(welt, capsys, monkeypatch, papier):
    monkeypatch.setenv('KS_PAPIER_ROOT', papier)
    rc, text = _lauf(welt, capsys, '--pruefen')
    assert rc == 0, text
    assert welt.aendernde() == []


def test_reihenfolge_und_beleg(welt, capsys):
    """E16-1: ein Befehl; sichern, deaktivieren, warten, umschreiben, aktivieren, starten."""
    welt.fremd(FREMDE_PID, r'X:\anderswo', 'cockpit_erzeuger.py', 400)  # > 1 h Warten
    welt.fremd(4002, welt.kopie, 'cockpit_quellen.py', 3)
    welt.fremd(4003, welt.haupt, 'cockpit_takt_start.py', 1)
    welt.fremd(9999, welt.haupt, 'anderes.py', None)  # darf das Warten nicht halten

    rc, text = _lauf(welt, capsys)

    assert rc == 0, text
    assert welt.stand() == welt.neu()  # nur Argument und Arbeitsordner auf die Kopie
    # Sicherung beider Aufgaben steht VOR der ersten Aenderung und zeigt den alten Stand.
    assert set(welt.sicherung_vor_erster_aenderung) == set(NAMEN)
    for name, roh in welt.sicherungen().items():
        assert roh[:2] in (b'\xff\xfe', b'\xfe\xff')
        assert _kern(_decode(roh)) == welt.alt[name][0]
    disable = [welt.stellen('disable', n)[0] for n in NAMEN]
    create = [welt.stellen('create', n) for n in NAMEN]
    assert all(len(c) == 1 for c in create)
    enable = [welt.stellen('enable', n) for n in NAMEN]
    run = [welt.stellen('run', n) for n in NAMEN]
    assert all(len(r) == 1 for r in run)
    assert max(disable) < min(c[0] for c in create)
    assert max(c[0] for c in create) < min(e[0] for e in enable)
    assert all(e[0] < r[0] for e, r in zip(enable, run))
    # Beim Umschreiben lief kein Cockpit-Prozess mehr.
    assert [welt.ereignisse[c[0]][2] for c in create] == [0, 0]
    # Ohne Stoppuhr, alle zehn Sekunden je Prozess eine Zeile mit Name, PID, Laufzeit.
    beim_warten = [s for s, cockpit in welt.warte if cockpit]
    assert len(beim_warten) == 400 and set(beim_warten) == {10}
    zeilen = [z for z in text.splitlines() if str(FREMDE_PID) in z]
    assert len(zeilen) >= 400
    assert all('cockpit_erzeuger.py' in z and str(LAUFZEIT) in z for z in zeilen)
    assert 'anderes.py' not in text
    # Am Ende steht da: beide Aufgaben laufen aus der neuen Kopie.
    assert str(welt.kopie).lower() in text.lower()
    assert all(n in text for n in NAMEN)


@pytest.mark.parametrize('kurzer_lauf', [False, True])
def test_start_wartet_auf_prozess(welt, capsys, monkeypatch, kurzer_lauf):
    """Plan E16, Beispiel 1: Prozess spaeter sichtbar oder bereits erfolgreich beendet."""
    original = welt.modul.prozessliste
    abfragen = dict.fromkeys(NAMEN, 0)

    def prozesse():
        if not welt.gestartet:
            return original()
        name = next(reversed(welt.ereignisse))[1]
        abfragen[name] += 1
        if abfragen[name] == 1 and not kurzer_lauf:
            welt.laeufe[name]['runden'] = 30
        if kurzer_lauf:
            welt.laeufe.pop(name, None)
            return []
        if abfragen[name] <= 3:
            return []  # Noch kein CIM-Treffer, der neue Lauf ist weiterhin aktiv.
        return original()

    monkeypatch.setattr(welt.modul, 'prozessliste', prozesse)
    rc, text = _lauf(welt, capsys)

    assert rc == 0, text
    assert welt.stand() == welt.neu()
    assert all(f'{n}: {welt.kopie}, exit=0' in text for n in NAMEN)
    if kurzer_lauf:
        assert 'Aufgaben-Definition' in text and 'neue Startzeit' in text
        assert ': Prozess ' not in text
    else:
        assert all(anzahl >= 4 for anzahl in abfragen.values())
        assert ': Prozess ' in text


@pytest.mark.parametrize('startet', [True, False])
def test_altes_ergebnis_zaehlt_nicht(welt, capsys, monkeypatch, startet):
    """Plan E16, Beispiel 1: altes Exit 0 ist weder Erfolg noch neuer Lauf."""
    planer = welt.modul.schtasks
    schlafen = welt.modul.warten
    wartend = []
    runden = []

    def schtasks(args):
        if args[0] == '/run':
            wartend.append(args)
            return ''  # Planer hat nur angenommen; LastRunTime bleibt alt.
        return planer(args)

    def prozesse():
        # Passender Prozess der anderen Aufgabe darf den alten Exit 0 nicht adeln.
        if wartend and all(a['aktiv'] for a in welt.aufgaben.values()):
            return [dict(name='pythonw.exe', pid=7001, sekunden=1,
                         befehlszeile=f'pythonw.exe "{welt.kopie}/scripts/cockpit_takt_start.py" --tafel')]
        return []

    def powershell(code):
        # Echte Ergebnis-Auswertung, nur die PowerShell-Systemgrenze ist ersetzt.
        name = next(n for n in NAMEN if n in code)
        if 'Export-ScheduledTask' in code:
            return welt.schtasks(['/query', '/tn', name, '/xml'])
        neu = welt.startzeiten[name] > 1
        return json.dumps(dict(start=welt.startzeiten[name], laeuft=False,
                               exit=7 if neu else 0))

    def warten(sekunden):
        if wartend:
            runden.append(sekunden)
            if sum(runden) >= 11:
                if not startet:
                    raise KeyboardInterrupt()
                planer(wartend.pop())
                welt.laeufe.clear()
        schlafen(sekunden)

    monkeypatch.setattr(welt.modul, 'schtasks', schtasks)
    monkeypatch.setattr(welt.modul, 'prozessliste', prozesse)
    monkeypatch.setattr(welt.modul, 'aufgabe_ergebnis', welt.ergebnis_echt)
    monkeypatch.setattr(welt.modul, '_aufgabe_info', welt.info_echt)
    monkeypatch.setattr(welt.modul, '_powershell', powershell)
    monkeypatch.setattr(welt.modul, 'warten', warten)
    rc, text = _lauf(welt, capsys)

    assert rc != 0, text
    _wie_vorher(welt, welt.alt)
    assert 'noch nicht neu gestartet' in text
    assert '--zurueck' in text
    assert 'exit=7' in text if startet else 'Strg+C' in text
    assert sum(runden) >= 11


ABBRUECHE = ['vorpruefung', 'sichern', 'deaktivieren', 'prozessliste', 'anlegen_erste',
             'anlegen_zweite', 'ruecklesen', 'aktivieren', 'starten', 'exit_code', 'falscher_pfad',
             'branch', 'head', 'origin_fehlt', 'system_fehlt', 'system_unbekannt',
             'haupt_fehlt', 'vorhaben_fehlt', 'worker_fehlt', 'papier_override_fehlt']
VORPRUEFUNGEN = {'vorpruefung', 'branch', 'head', 'origin_fehlt', 'system_fehlt',
                 'system_unbekannt', 'haupt_fehlt', 'vorhaben_fehlt', 'worker_fehlt',
                 'papier_override_fehlt'}


@pytest.mark.parametrize('stelle', ABBRUECHE)
def test_abbruch_je_schritt_stellt_alten_zustand_her(welt, capsys, stelle, monkeypatch):
    """E16-4: jeder Schritt scheitert einmal; danach alte Aufgaben, aktiv, Rueckweg genannt."""
    takt, tafel = NAMEN
    grund = f'E16-ATTRAPPE-{stelle}'
    wurf = {'sichern': ('query', tafel), 'deaktivieren': ('disable', tafel),
            'prozessliste': 'prozessliste', 'anlegen_erste': ('create', takt),
            'anlegen_zweite': ('create', tafel), 'aktivieren': ('enable', tafel),
            'starten': ('run', takt)}
    if stelle in wurf:
        welt.fehler[wurf[stelle]] = ks_ort_abgleich.AbgleichFehler(grund)
    elif stelle == 'vorpruefung':
        welt.schmutzig = ' M scripts/x.py\n'
    elif stelle in {'branch', 'head', 'origin_fehlt'}:
        # E16 C0: sauber allein reicht nicht; falscher Branch/Stand/fehlende Referenz
        # sind eigene Fehler. Systemgrenze Git, keine Ersetzung der Vorpruefung.
        original = welt.modul.git

        def git(args, ordner):
            if stelle == 'branch' and args == ['rev-parse', '--abbrev-ref', 'HEAD']:
                return 'ticket/123-probe\n'
            if stelle == 'head' and args == ['rev-parse', 'origin/main']:
                return 'b' * 40 + '\n'
            if stelle == 'origin_fehlt' and args == ['rev-parse', 'origin/main']:
                raise subprocess.CalledProcessError(128, args, stderr='origin/main fehlt')
            return original(args, ordner)

        monkeypatch.setattr(welt.modul, 'git', git)
    elif stelle == 'system_fehlt':
        monkeypatch.delenv('KS_SYSTEM_ORT')
    elif stelle == 'system_unbekannt':
        monkeypatch.setenv('KS_SYSTEM_ORT', str(welt.ort / 'nicht_vorhanden'))
    elif stelle == 'haupt_fehlt':
        welt.haupt.rename(welt.ort / 'papier_verschoben')
    elif stelle in {'vorhaben_fehlt', 'worker_fehlt'}:
        # E16 C0: beide Papier-Teilordner einzeln pruefen, nicht nur den Dachordner.
        teil = 'vorhaben' if stelle == 'vorhaben_fehlt' else 'worker'
        (welt.haupt / 'docs' / teil).rename(welt.haupt / 'docs' / (teil + '_verschoben'))
    elif stelle == 'papier_override_fehlt':
        monkeypatch.setenv('KS_PAPIER_ROOT', str(welt.ort / 'papier_nicht_vorhanden'))
    elif stelle == 'ruecklesen':
        welt.fehler['ignorieren', takt] = True
    elif stelle == 'exit_code':
        welt.exit[takt] = 1
    else:
        welt.pfad_beim_lauf = f'pythonw.exe "{welt.haupt}\\scripts\\cockpit_takt_start.py"'

    rc, text = _lauf(welt, capsys)

    assert rc != 0, text
    assert not [k for k in welt.fehler if k[0] != 'ignorieren'], 'Fehlerstelle nie erreicht'
    _wie_vorher(welt, welt.alt)
    for name, roh in welt.sicherungen().items():
        assert _kern(_decode(roh)) == welt.alt[name][0]
    if stelle == 'origin_fehlt':
        assert 'origin/main fehlt' in text  # Fehlertext des Programms, nicht nur Exit 128.
    if stelle in VORPRUEFUNGEN:
        assert welt.aendernde() == [] and welt.sicherungen() == {}
        return
    assert '--zurueck' in text
    if stelle in wurf:
        assert grund in text


@pytest.mark.parametrize('stelle', ['beim_warten', 'beim_umschreiben', 'beim_aktivieren', 'beim_starten'])
def test_strg_c_aktiviert_alte_aufgaben(welt, capsys, stelle):
    """E16-4: Strg+C vor und nach dem Umschreiben."""
    takt, tafel = NAMEN
    welt.fremd(FREMDE_PID, welt.haupt, 'cockpit_takt_start.py', 3)
    schluessel = {'beim_warten': 'warten', 'beim_umschreiben': ('create', tafel),
                  'beim_aktivieren': ('enable', tafel), 'beim_starten': ('run', takt)}[stelle]
    welt.fehler[schluessel] = KeyboardInterrupt()

    rc, text = _lauf(welt, capsys)

    assert rc != 0, text
    assert schluessel not in welt.fehler, 'Fehlerstelle nie erreicht'
    _wie_vorher(welt, welt.alt)
    if stelle == 'beim_warten':
        assert welt.stellen('create') == []  # noch nichts umgeschrieben
    assert '--zurueck' in text


def test_zweiter_aufruf_aendert_nichts(welt, capsys):
    """E16-5: zweiter Aufruf; Sicherung des alten Stands bleibt, auch beim Abbruch darin."""
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    sicherung = welt.sicherungen()
    assert set(sicherung) == set(NAMEN)

    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    _wie_vorher(welt, welt.neu())
    assert welt.sicherungen() == sicherung

    # Abbruch im zweiten Lauf: "wie vorher" ist jetzt der Stand aus der Kopie.
    welt.fehler['run', NAMEN[0]] = ks_ort_abgleich.AbgleichFehler('E16-ATTRAPPE')
    rc, text = _lauf(welt, capsys)
    assert rc != 0, text
    _wie_vorher(welt, welt.neu())
    assert welt.sicherungen() == sicherung

    # Halber Stand: nur die noch alte Aufgabe wird neu gesichert.
    takt, tafel = NAMEN
    welt.aufgaben[tafel]['xml'] = _xml(welt.haupt, tafel)
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    _wie_vorher(welt, welt.neu())
    assert welt.sicherungen()[takt] == sicherung[takt]
    assert _kern(_decode(welt.sicherungen()[tafel])) == welt.alt[tafel][0]


def test_zurueck_spielt_sicherung_ein(welt, capsys):
    """Rueckweg: deaktivieren, warten, Sicherung einspielen, aktivieren."""
    # Ohne Sicherung: laut, nichts angefasst.
    rc, text = _lauf(welt, capsys, '--zurueck')
    assert rc != 0, text
    _wie_vorher(welt, welt.alt)
    assert welt.stellen('create') == []

    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    sicherung = welt.sicherungen()

    # Abbruch im Rueckweg: Stand wie vor dem Aufruf.
    welt.fehler['create', NAMEN[1]] = ks_ort_abgleich.AbgleichFehler('E16-ATTRAPPE')
    rc, text = _lauf(welt, capsys, '--zurueck')
    assert rc != 0, text
    _wie_vorher(welt, welt.neu())
    assert welt.sicherungen() == sicherung

    welt.ereignisse.clear()
    welt.warte.clear()
    welt.fremd(FREMDE_PID, welt.kopie, 'cockpit_takt_start.py', 2)
    rc, text = _lauf(welt, capsys, '--zurueck')

    assert rc == 0, text
    _wie_vorher(welt, welt.alt)
    assert welt.sicherungen() == sicherung
    disable = [welt.stellen('disable', n)[0] for n in NAMEN]
    create = [welt.stellen('create', n)[0] for n in NAMEN]
    enable = [welt.stellen('enable', n)[-1] for n in NAMEN]
    assert max(disable) < min(create) and max(create) < min(enable)
    assert [welt.ereignisse[i][2] for i in create] == [0, 0]
    assert [s for s, cockpit in welt.warte if cockpit] == [10, 10]
    # Notweg fuer eine kaputte Kopie: je Aufgabe die schtasks-Zeile mit der Sicherung.
    for name in NAMEN:
        datei = str(welt.sicherung / f'{name}.xml')
        assert any('schtasks /create' in z and name in z and datei.lower() in z.lower()
                   for z in text.splitlines()), name


def test_pruefen_aendert_nichts(welt, capsys):
    """Plan E16, A3: `--pruefen` meldet "bereit" und schreibt nirgends."""
    rc, text = _lauf(welt, capsys, '--pruefen')
    assert rc == 0, text
    assert 'bereit' in text
    assert welt.aendernde() == []
    _wie_vorher(welt, welt.alt)
    assert not welt.local.exists() or not [p for p in welt.local.rglob('*') if p.is_file()]

    welt.schmutzig = ' M scripts/x.py\n'
    rc, text = _lauf(welt, capsys, '--pruefen')
    assert rc != 0, text
    assert welt.aendernde() == []
    _wie_vorher(welt, welt.alt)


def test_vorher_deaktivierte_aufgabe_wird_aktiv(welt, capsys):
    """E16-1: explizites Enabled=false vor dem Aufruf, danach beide aktiv."""
    for a in welt.aufgaben.values():
        a['aktiv'] = False
        a['xml'] = a['xml'].replace('</Settings>', '<Enabled>false</Enabled></Settings>')
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert welt.stand() == welt.neu()


def test_rueckrollen_scheitert_dauerhaft_aktiviert_trotzdem(welt, capsys, monkeypatch):
    original = welt.modul.schtasks
    versuche = []

    def planer(args):
        if args[0] == '/create':
            versuche.append(args[args.index('/tn') + 1])
            raise RuntimeError('dauerhaftes Schreibproblem')
        return original(args)

    monkeypatch.setattr(welt.modul, 'schtasks', planer)
    rc, text = _lauf(welt, capsys)
    assert rc != 0
    assert all(a['aktiv'] for a in welt.aufgaben.values()), text
    assert set(versuche) == set(NAMEN)
    assert 'wiederhergestellt' not in text
    for n in NAMEN:
        assert any(n in z and 'schtasks /create' in z and str(welt.sicherung / f'{n}.xml') in z
                   for z in text.splitlines()), text
        assert any(n in z and 'aktiv' in z and str(welt.haupt) in z for z in text.splitlines())


def test_zweites_strg_c_beim_rueckrollen(welt, capsys, monkeypatch):
    original = welt.modul.schtasks
    anzahl = 0

    def planer(args):
        nonlocal anzahl
        if args[0] == '/create':
            anzahl += 1
            if anzahl in (2, 3):
                raise KeyboardInterrupt()
        return original(args)

    monkeypatch.setattr(welt.modul, 'schtasks', planer)
    rc, text = _lauf(welt, capsys)
    assert rc != 0
    assert anzahl >= 4, text
    assert all(a['aktiv'] for a in welt.aufgaben.values()), text
    assert not any(NAMEN[0] in z and 'wiederhergestellt' in z for z in text.splitlines())
    assert any(NAMEN[0] in z and 'Rueckrollen unvollstaendig' in z for z in text.splitlines())
    assert 'schtasks /create' in text


def test_zurueck_ohne_saubere_kopie(welt, capsys, monkeypatch):
    welt.sicherung.mkdir(parents=True)
    for n in NAMEN:
        (welt.sicherung / f'{n}.xml').write_text(_xml(welt.haupt, n), encoding='utf-16')
        welt.aufgaben[n]['xml'] = _xml(welt.kopie, n)
    welt.schmutzig = ' M reparatur.py'
    monkeypatch.delenv('KS_SYSTEM_ORT')
    monkeypatch.setenv('KS_PAPIER_ROOT', str(welt.ort / 'fehlt'))
    rc, text = _lauf(welt, capsys, '--zurueck')
    assert rc == 0, text
    assert welt.stand() == welt.alt


@pytest.mark.parametrize('code', [267009, 267011, 0x800710E0, 0x800710E0 - 2**32])
def test_laeuft_code_ist_kein_fehler(welt, monkeypatch, code):
    monkeypatch.setattr(welt.modul, '_aufgabe_info', welt.info_echt)
    monkeypatch.setattr(welt.modul, '_powershell', lambda _: json.dumps(
        dict(start=2, laeuft=False, exit=code)))
    assert welt.ergebnis_echt(NAMEN[0], 1) is None


def test_fremde_prozesse_zaehlen_nicht(welt, capsys, monkeypatch):
    fremde = [dict(name=name, pid=i, sekunden=1, befehlszeile=zeile)
              for i, (name, zeile) in enumerate([
                  ('python.exe', 'python.exe -m pytest tests/test_cockpit_quellen.py'),
                  ('editor.exe', 'editor.exe cockpit_erzeuger.py'),
                  ('cmd.exe', 'cmd.exe /c python cockpit_takt_start.py'),
                  ('python.exe', 'python.exe anderes.py cockpit_erzeuger.py'),
                  ('python.exe', 'python.exe -c "print(1)" cockpit_takt_start.py')])]
    original = welt.modul.prozessliste
    monkeypatch.setattr(welt.modul, 'prozessliste', lambda: fremde + original())
    schlafen = welt.modul.warten

    def warten(sekunden):
        assert sekunden != 10, 'Fremder Prozess haelt das Warten'
        schlafen(sekunden)

    monkeypatch.setattr(welt.modul, 'warten', warten)
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert welt.stand() == welt.neu()
    assert 'anderes.py' not in text and 'editor.exe' not in text


def test_umgestellt_aber_deaktiviert_wird_aktiviert(welt, capsys):
    welt.sicherung.mkdir(parents=True)
    for n in NAMEN:
        (welt.sicherung / f'{n}.xml').write_text(_xml(welt.haupt, n), encoding='utf-16')
        welt.aufgaben[n] = dict(xml=_xml(welt.kopie, n), aktiv=False)
    sicherung = welt.sicherungen()
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert welt.stand() == welt.neu()
    assert welt.sicherungen() == sicherung
    assert not welt.stellen('create')
    assert all(welt.stellen('enable', n)[0] < welt.stellen('run', n)[0] for n in NAMEN)


def test_umlaute_bleiben_erhalten(welt, capsys, monkeypatch):
    for n in NAMEN:
        welt.aufgaben[n]['xml'] = welt.aufgaben[n]['xml'].replace(
            '<Settings>', '<RegistrationInfo><Description>Grüße für später</Description></RegistrationInfo><Settings>')
    original = welt.modul.schtasks

    def planer(args):
        text = original(args)
        # Alte Konsolen-Lesung ist verlustbehaftet; Export-Naht bleibt Unicode.
        return text.replace('Grüße', 'Gr�ße') if '/query' in args and '/xml' in args else text

    monkeypatch.setattr(welt.modul, 'schtasks', planer)
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert all('Grüße für später' in a['xml'] for a in welt.aufgaben.values())
    assert all('Grüße für später' in _decode(b) for b in welt.sicherungen().values())
    rc, text = _lauf(welt, capsys, '--zurueck')
    assert rc == 0, text
    assert all('Grüße für später' in a['xml'] for a in welt.aufgaben.values())
    welt.ereignisse.clear()
    welt.aufgaben[NAMEN[0]]['xml'] = welt.aufgaben[NAMEN[0]]['xml'].replace('Grüße', 'Gr�ße')
    rc, text = _lauf(welt, capsys)
    assert rc != 0
    assert welt.aendernde() == []


def test_geaenderte_alte_aufgabe_neu_gesichert(welt, capsys):
    welt.sicherung.mkdir(parents=True)
    for n in NAMEN:
        (welt.sicherung / f'{n}.xml').write_text(_xml(welt.haupt, n), encoding='utf-16')
        welt.aufgaben[n]['xml'] = _xml(welt.haupt, n).replace('PT15M', 'PT17M').replace('PT1M', 'PT2M')
    alte_sicherungen = welt.sicherungen()
    geaendert = welt.stand()
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert len(welt.sicherungen()) == 4
    assert all(welt.sicherungen()[n] == b for n, b in alte_sicherungen.items())
    neu = welt.sicherungen()
    rc, text = _lauf(welt, capsys)
    assert rc == 0, text
    assert welt.sicherungen() == neu
    rc, text = _lauf(welt, capsys, '--zurueck')
    assert rc == 0, text
    assert welt.stand() == geaendert
