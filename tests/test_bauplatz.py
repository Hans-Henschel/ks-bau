"""E1/E2: echte Ordner/Sperren/Prozesse; Versand ausschliesslich Test-Naht.

V1-Abweichung: Prozessende, ruhende Aufrufe und Prozessketten sind das Testziel.
V3: Nur Test-Takt 0.2 s / Puls 0.08 s (Takt-Zyklustest 0.4/0.2 s) statt 5/300 s,
damit dieselbe Lebenszeichen- und Taktformel ohne minutenlangen Test beobachtbar
ist. Kein Produkt-Timer; die echten Konstanten 5 s / 300 s pinnt
test_produktwerte_takt_und_lebenszeichen.
V5: Nachbardatei/Lastprobe bleibt dem Delegator; Auftrag erlaubt nur diese Datei.
Vorab gefangene Fehler T1-T18: siehe TESTLISTE; kein vorhandener Bauplatz-Test.
E9 (T23-T58, Lauf-Huelle): tests/test_bauplatz_lauf.py; die gemeinsamen Helfer (Welt,
RUNNER-Familie, until, acquired) bleiben hier und werden von dort importiert.
E1c (Beispiel 15, Befund 196): freigeben --fuer <B> --erzwingen --grund loeschte
bisher den Warteplatz einer fremden lebenden Sitzung; jetzt Exit 2 mit Hinweis,
nur --warteplatz loest ihn (Ereignis erzwungen mit Vermerk Warteplatz, Zeile).
E8 (#4833, Auftrag #1358, Hans' "ja" 2026-12-24): Routine-Ereignisse (belegt,
wartet, frei, fremd-frei, tot-frei) schreiben keinen Kommentar mehr an #1358;
nur der erzwungene Eingriff sendet genau eine Zeile. Die vier reinen
Versand-Warteschleifen-Tests der E1-Zeit sind entfallen, weil _belegen() nichts
mehr versendet; T22 prueft die Ablage im alten Format (alte Zeilen mit `zeile`
bleiben lesbar und werden nie nachgesendet).
Suchbeleg: grep -rl bauplatz tests/ -> test_graph_stufe1_e4_invarianten.py,
test_graph_teile_beispiele.py (Graph-Bauplatz, keine Sitzungs-Platz-Sperre).
Nachbesserung Pruefrunde 1: erzwungener Eingriff gegen einen Warteplatz bleibt
im Protokoll und zaehlt in auswerten; eine eigene Belegung vor einer aktiven
mess-Spitze ist Exit 2 statt eines unendlichen Selbst-Staus.
Code-Review E1c: (cr-1) --warteplatz loest nur wartet-Eintraege, ein inzwischen
belegter Eintrag ist Exit 2 mit Hinweis; (cr-2) Zeile "Warteplatz geloest"
statt "frei"; (cr-3) ein laufender Warte-Aufruf eines per --warteplatz
geloesten Platzes reiht sich nicht neu ein und endet mit Exit 6.
Audit E1c Runde 2 (cr-e24889576e8a-36c3dd6-1): --warteplatz beschraenkt die
Kandidaten auf wartet-Eintraege, auch wenn dasselbe Ticket an derselben Stelle
einen belegten Eintrag hat; Ziel ist die kleinste wartende Nummer.
Merge-Queue PR #5092: ein ungesperrter Lese-Handle des Tests auf zustand.json
waehrend os.replace des Produkts liess unter Windows WinError 5 (Exit 1)
entstehen; Test-Leser lesen zustand.json unter derselben kurzen Ordner-Sperre
wie das Produkt.
Audit E8 Runde 3 (cr-e58d21c31e09-8e81144-2): fehler.jsonl ist wieder eine
vorhandene Ablage (ein protokoll-/versand-fehler beweist einen Zustand; belegen
endet Exit 1 ohne neuen Zustand); auswerten auf leerer Ablage schreibt darum
keinen fehler.jsonl-Eintrag und legt nichts an (Exit 1 laut).
Audit E8 Runde 3 (cr-e58d21c31e09-8e81144-1): bei Unterbrechung nennt nur
belegen den Warteplatz; jeder andere Befehl meldet neutral "Aufruf beendet;
Stand mit zeigen pruefen" (kein "freigeben").
"""
import json
import os
import statistics
import subprocess
import sys
import time
from itertools import pairwise
from pathlib import Path

import psutil
import pytest
from filelock import FileLock
from start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "bauplatz.py"
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Echte Prozess-Lebensdauer, FIFO und prozessuebergreifende FileLock-Sperre',
    zustaendig='Ticket #4833',
)
TESTLISTE = {
    "T1": "Ausschluss und gedrosselte Lebenszeichen",
    "T2": "toter Sitzungs-Halter wird frei",
    "T3": "FIFO B C D",
    "T4": "Exit 3 und persistente Nummer",
    "T5": "mess gegen bau/gui und Vorrang",
    "T6": "Exit 4 und Ereignis statt zweitem Eintrag",
    "T7": "ohne Agent-Kette Exit 2",
    "T8": "JSON zeigt Halter und Wartende",
    "T9": "fremde Tot-Freigabe mit Aufrufer",
    "T10": "Versandfehler laut im Aufruf und gezaehlt, Sperre bleibt",
    "T11": "kaputte Ablage fail-closed",
    "T12": "Warteplatz gehoert der Sitzung (Uebergabe an lebende Sitzung, tote faellt weg)",
    "T13": "PID mit falscher Startzeit ist tot",
    "T14": "zwei Helfer derselben obersten Sitzung",
    "T15": "lebender fremder Halter geschuetzt, Zwang mit Grund",
    "T16": "Wochen/Intervalle/Exit4/Zwang/seit/offene Intervalle",
    "T17": "Beispiel 14: Uebergabe an ruhenden Wartenden, C wartet, B Exit 4",
    "T18": "Beispiel 15: fremder lebender Warteplatz nur mit --warteplatz",
    "T22": "Ablage im alten Format: Freigabe uebergibt, alte Zeilen nie nachgesendet",
    "T68": "Pannenhilfe #5899: Zustand und Protokoll vor dem Ersetzen auf die Platte gezwungen; fsync-Fehler laesst Altstand; unlesbare Ablage nennt Ordner und Doku",
}
# Jeder Aufruf bleibt ein echter Python-Unterprozess. Nur der Bildname an der
# OS-Grenze wird fuer die echten langlebigen Python-Sitzungen als Agent benannt;
# Elternkette, PID, create_time, FileLock und Ordner bleiben echt.
RUNNER = r'''
import json, os, subprocess, sys, time
# T14: echter Zwischen-Helfer als tieferer Agent; der aeussere Agent muss gewinnen.
if '__nested__' in json.loads(sys.argv[2]):
    names = json.loads(sys.argv[2])
    del names['__nested__']
    names[str(os.getpid())] = 'codex.exe'
    command = [sys.executable, '-c', sys.argv[5], sys.argv[1], json.dumps(names),
               sys.argv[3], sys.argv[4], sys.argv[5]]
    sys.exit(subprocess.run(command, stdin=subprocess.DEVNULL, timeout=15).returncode)
sys.path.insert(0, sys.argv[1])
import bauplatz as b
import psutil
names = json.loads(sys.argv[2])
original = psutil.Process.name
psutil.Process.name = lambda p: names.get(str(p.pid), original(p))
# Lebensdauer-Proben nutzen den echten externen Sitzungs-Prozess; T7/T14
# treiben dagegen die echte Elternsuche (inklusive oberstem Agenten).
if len(names) == 1:
    session_pid = int(next(iter(names)))
    b._sitzung = lambda: b._ident(session_pid)
b.WARTETAKT_S = .2
b.LEBENSZEICHEN_S = .08
original_output = b._ausgabe
def output(text, *, fehler=False):
    if str(text).startswith('Lebenszeichen:'):
        print('PULS-MONO:' + str(time.monotonic()), file=sys.stderr, flush=True)
    original_output(text, fehler=fehler)
b._ausgabe = output
sent = []
def send(nr, text):
    if sys.argv[3] == 'fail':
        raise OSError('simulierter Netzausfall')
    if (b.ordner().parent / 'netz-block').exists():
        (b.ordner().parent / 'netz-begonnen').touch()
        # Barriere statt Stoppuhr: nur der Test gibt die Netzantwort frei.
        while not (b.ordner().parent / 'netz-frei').exists():
            time.sleep(.01)
    with open(sys.argv[3], 'a', encoding='utf-8') as f:
        f.write(json.dumps({'nr': nr, 'text': text}) + '\n')
    # Fertig-Marke: der Send-Aufruf ist durch (nicht nur begonnen); die Zeile
    # selbst entsteht erst nach der netz-block-Barriere.
    with open(b.ordner().parent / 'versand-fertig.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps({'nr': nr, 'text': text}) + '\n')
b._kommentar_senden = send
sys.exit(b.main(json.loads(sys.argv[4])))
'''

# E9: Aufrufer mit ExitProcess (grosse Exit-Codes, z. B. 0xC0000005, kommen
# unverfaelscht an) und Test-Naht fuer die Huelle: ohne Umgebungsvariable startet
# `laufen` die echte WMI-Huelle; KS_T_HUELLEPATCH startet die Huelle als normalen
# Unterprozess mit einem Patch-Skript (Seams in bauplatz_lauf), KS_T_KEINE_HUELLE
# startet gar keine (Startbeleg-Kappe, verkuerzt auf KS_T_KAPPE Sekunden).
EXIT_RUNNER = RUNNER.replace('sys.exit(b.main(json.loads(sys.argv[4])))', """
# V3-Abweichung (E9 Runde 4): Folge-Takt des Rufers 0,05 s statt 0,25 s. Er ist reiner Takt, mit
# dem der Rufer ende.json abfragt (nur Datei-Stat); jeder laufen-/nachsehen-Aufruf endet im Mittel
# 0,1 s frueher, ueber alle E9-Tests einige Sekunden, ohne dass eine Pruefung etwas anderes
# sieht. Der Produktwert 0,25 s steht in bauplatz_lauf; kein Produkt-Timer.
import bauplatz_lauf as _L0
_L0.FOLGE_TAKT_S = 0.05
b._exit(b.main(json.loads(sys.argv[4])))""")
PATCH_RUNNER = EXIT_RUNNER.replace('b._exit(b.main(', """
import bauplatz_lauf as L
L.START_BELEG_KAPPE_S = float(os.environ.get('KS_T_KAPPE', L.START_BELEG_KAPPE_S))
# V3-Abweichung (E9 Runde 3): Abbruch-Frist des Rufers auf Test-Mass; Produktwert 15 s (Quelle und
# Konsequenz am Wert in bauplatz_lauf), sonst waere jeder Hart-Beenden-Test 15 s lang.
if os.environ.get('KS_T_ABBRUCH_FRIST'):
    L.ABBRUCH_FRIST_S = float(os.environ['KS_T_ABBRUCH_FRIST'])
if os.environ.get('KS_T_RUFERPATCH'):
    exec(open(os.environ['KS_T_RUFERPATCH']).read())
if os.environ.get('KS_T_KEINE_HUELLE'):
    L._starte_huelle = lambda lauf: None
elif os.environ.get('KS_T_HUELLEPATCH'):
    def eigene_huelle(lauf):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import bauplatz as b, bauplatz_lauf as L; "
                "import os, json; exec(open(sys.argv[3]).read()); b._exit(L.huelle_main(sys.argv[2]))")
        subprocess.Popen([sys.executable, '-c', code, sys.argv[1], str(lauf),
                          os.environ['KS_T_HUELLEPATCH']], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    L._starte_huelle = eigene_huelle
    if os.environ.get('KS_T_START_FEHLER'):
        _echt = L._starte_huelle
        def _mit_fehler(lauf):
            _echt(lauf)
            while not os.path.exists(os.environ['KS_T_START_FEHLER']):
                time.sleep(.02)
            raise L.StartFehler('WMI-Start simuliert (Fehler nach dem Anlegen der Huelle)')
        L._starte_huelle = _mit_fehler
b._exit(b.main(""")
assert PATCH_RUNNER != EXIT_RUNNER
# Unterbrechung nach dem Stand (Beispiel 29): _belegen bricht sofort ab.
INTR_RUNNER = RUNNER.replace(
    'sys.exit(b.main(json.loads(sys.argv[4])))',
    'b._belegen = lambda *a: (_ for _ in ()).throw(KeyboardInterrupt())\n'
    'sys.exit(b.main(json.loads(sys.argv[4])))')
assert INTR_RUNNER != RUNNER


def _lesen_text(path, *, fehlt_ok=False):
    # Audit Runde 1 (Rand): das Produkt tauscht zustand.json und ereignisse.jsonl
    # per os.replace aus; ein ungesperrter Leser trifft unter Windows auf
    # PermissionError. Kurz wiederholen statt zu flaken (kein Abschwaechen:
    # der Inhalt selbst wird unveraendert geprueft).
    ende = time.monotonic() + 2
    while True:
        try:
            return path.read_text(encoding='utf-8')
        except FileNotFoundError:
            if fehlt_ok:
                return None
            raise
        except PermissionError:
            if time.monotonic() > ende:
                raise
            time.sleep(.005)


UNTIL_FRIST_S = 10.0


def _zeitablauf_text(message, beobachte):
    # E9 Pannenhilfe T23: lebt der beobachtete Aufruf beim Zeitablauf noch, nennt die Meldung, was
    # im Lauf-Ordner liegt (huelle.json, ausgabe.log, ende.json), dessen Ausgabe (letzte 2000
    # Zeichen) und das Alter. Kein communicate() auf den lebenden Prozess (es wuerde blockieren).
    text = message
    if beobachte is None or beobachte.poll() is not None:
        return text
    alter = time.monotonic() - getattr(beobachte, 'gestartet', time.monotonic())
    text += f' - Aufruf lebt noch (Alter {alter:.1f} s)'
    ordner = getattr(beobachte, 'lauf_ordner', None)
    if ordner is None:
        return text + '; Lauf-Ordner unbekannt'
    namen = ('huelle.json', 'ausgabe.log', 'ende.json')
    da = []
    for n in namen:
        try:
            if (ordner / n).exists():
                da.append(n)
        except OSError:
            pass
    fehlt = [n for n in namen if n not in da]
    # Die Diagnose darf nie an der Ausgabe scheitern: Bytes lesen, mit errors='replace' dekodieren
    # (der Befehl darf in der lokalen Codepage schreiben); eine gesperrte Datei ergibt nur einen Hinweis.
    try:
        log = (ordner / 'ausgabe.log').read_bytes().decode('utf-8', errors='replace')
    except FileNotFoundError:
        log = ''
    except OSError as exc:
        log = f'<nicht lesbar: {type(exc).__name__}>'
    text += f'; im Lauf-Ordner da: {da}, fehlt: {fehlt}; ausgabe.log (letzte 2000 Zeichen): {log[-2000:]!r}'
    return text


def until(fn, message, beobachte=None, frist=None):
    # 10 s Test-Deckel (H2/H6), kein Ablauf-Timer fuer Belegungen.
    # frist: nur fuer die Tests T66/T67 (Naht, verkleinert); sonst gilt UNTIL_FRIST_S.
    # beobachte: der laufen-Aufruf (Popen), dessen Fehler-Ende die Bedingung unerreichbar macht.
    # Ist er schon mit Exit != 0 zu Ende und die Bedingung (nach einer letzten Pruefung, weil
    # sie zwischen beiden Blicken eintreten kann) nicht da, bricht der Test sofort mit seiner
    # Ausgabe ab, statt die 10 s auszusitzen. Kein Skip, kein Versions-Schalter: auf dem Kopf
    # gilt dieselbe Pruefung, sie ist dort nur schneller.
    end = time.monotonic() + (UNTIL_FRIST_S if frist is None else frist)
    while time.monotonic() < end:
        value = fn()
        if value:
            return value
        if beobachte is not None and beobachte.poll() not in (None, 0):
            value = fn()
            if value:
                return value
            out, err = beobachte.communicate(timeout=10)
            pytest.fail(f'{message} - beobachteter Aufruf endete vorher mit Exit '
                        f'{beobachte.returncode}: {out!r} {err!r}')
        time.sleep(.01)
    pytest.fail(_zeitablauf_text(message, beobachte))


class Welt:
    def __init__(self, path):
        self.path = path
        self.store = path / 'ablage'
        self.sent = path / 'versand.jsonl'
        self.processes = []
        self.fremd = []  # (PID, Startzeit) selbst gestarteter Hilfsprozesse des Tests

    def session(self):
        p = subprocess.Popen([sys.executable, '-c', 'import sys; sys.stdin.read()'],
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, **verborgen_kwargs())
        self.processes.append(p)  # Popen haelt den Prozessgriff bis zum Teardown.
        return p

    def start(self, session, *args, ticket=4567, send='ok', names=None, runner=None,
              cwd=None, env_extra=None):
        env = dict(os.environ, KS_BAUPLATZ_TEST_DIR=str(self.store), **(env_extra or {}))
        if names is None:
            names = {str(session.pid): 'claude.exe'} if session else {}
        if '--' in args:  # E9: --ticket gehoert vor das "--" von laufen
            i = args.index('--')
            argv = list(args[:i]) + ['--ticket', str(ticket)] + list(args[i:])
        else:
            argv = list(args) + ['--ticket', str(ticket)]
        p = subprocess.Popen([sys.executable, '-c', runner or RUNNER,
                              str(ROOT / 'scripts'), json.dumps(names),
                              str(self.sent) if send == 'ok' else send,
                              json.dumps(argv), runner or RUNNER],
                             cwd=cwd or ROOT, env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding='utf-8', **verborgen_kwargs())
        p.gestartet = time.monotonic()
        self.processes.append(p)
        return p

    def run(self, session, *args, **kw):
        p = self.start(session, *args, **kw)
        out, err = p.communicate(timeout=15)
        return p.returncode, out, err

    def show(self):
        rc, out, err = self.run(None, 'zeigen', '--json')
        assert rc == 0, (out, err)
        return json.loads(out)

    def sent_lines(self):
        text = _lesen_text(self.sent, fehlt_ok=True)
        if text is None:
            return []
        return [json.loads(x)['text'] for x in text.splitlines()]

    def fertig_lines(self):
        text = _lesen_text(self.path / 'versand-fertig.jsonl', fehlt_ok=True)
        if text is None:
            return []
        return [json.loads(x)['text'] for x in text.splitlines()]

    def zustand(self):
        # Windows: ein offener Lese-Handle auf zustand.json verweigert dem
        # Produkt os.replace (WinError 5, Exit 1). Wie das Produkt unter der
        # kurzen Ordner-Sperre lesen.
        if not self.store.exists():
            return None
        with FileLock(str(self.store / 'kurz.lock')):
            text = _lesen_text(self.store / 'zustand.json', fehlt_ok=True)
        if text is None:
            return None
        return json.loads(text)

    def events(self):
        text = _lesen_text(self.store / 'ereignisse.jsonl', fehlt_ok=True)
        if text is None:
            return []
        return [json.loads(x) for x in text.splitlines()]

    def queue(self, count):
        return until(lambda: (s if len(s['bau']['wartende']) == count else None)
                     if (s := self.show()) else None,
                     'Warte-Reihe nicht erreicht')

    def stop(self, p):
        p.kill()
        p.wait(timeout=10)
        assert p.poll() is not None

    # ---- E9: Laeufe -------------------------------------------------------
    @property
    def laeufe(self):
        return self.path / 'ablage_laeufe'

    def lauf(self, session, stelle, *befehl, ticket=4567, env=('KS_BAUPLATZ_TEST_DIR',),
             runner=None, opts=(), **kw):
        args = ['laufen', stelle, '--ohne-zeile']
        for name in env:
            args += ['--env', name]
        # E9 Runde 3 (cr-5): im Ticket-Ordner gilt dessen Nummer, ein abweichendes --ticket wird
        # abgelehnt; die Tests laufen darum ausserhalb eines Ticket-Ordners (Test-Ordner).
        kw.setdefault('cwd', self.path)
        return self.start(session, *args, *opts, '--', *befehl, ticket=ticket,
                          runner=runner or EXIT_RUNNER, **kw)

    def lauf_ids(self):
        return sorted(d.name for d in self.laeufe.iterdir()) if self.laeufe.exists() else []

    def lauf_starten(self, session, stelle, code, **kw):
        vorher = self.lauf_ids()
        p = self.lauf(session, stelle, sys.executable, '-c', code, **kw)
        lid = until(lambda: next((i for i in self.lauf_ids() if i not in vorher), None),
                    'Lauf-Ordner fehlt', beobachte=p)
        ordner = self.laeufe / lid
        p.lauf_ordner = ordner
        # E9 Pannenhilfe T23: der Lauf-Ordner entsteht VOR dem Start der Huelle; die 10 s von
        # until() gelten dem Befehl, nicht PowerShell-/WMI-/Huellen-Kaltstart. Darum erst die
        # Huelle abwarten (huelle.json oder ende.json da, oder der Aufruf ist zu Ende - auch mit
        # Fehler, damit Tests mit absichtlich fehlender/spaeter Huelle ihr Verhalten behalten).
        # Begruendungszeile (V7/V8): Frist = die des Programms (WMI_KAPPE_S + START_BELEG_KAPPE_S,
        # aus dem Modul gelesen); das Programm endet selbst frueher mit 125, sie greift nur bei einem
        # echten Haenger. Die 10-s-Frist fuer den Befehl bleibt unveraendert.
        import bauplatz_lauf
        until(lambda: (ordner / 'huelle.json').exists() or (ordner / 'ende.json').exists()
              or p.poll() is not None, 'Huelle meldet sich nicht', beobachte=p,
              frist=bauplatz_lauf.WMI_KAPPE_S + bauplatz_lauf.START_BELEG_KAPPE_S)
        return p, lid

    def lauf_log(self, lid):
        return _lesen_text(self.laeufe / lid / 'ausgabe.log', fehlt_ok=True) or ''

    def ende(self, lid):
        text = _lesen_text(self.laeufe / lid / 'ende.json', fehlt_ok=True)
        return json.loads(text) if text else None

    def huelle_ident(self, lid):
        return until(lambda: (json.loads(t) if (t := _lesen_text(
            self.laeufe / lid / 'huelle.json', fehlt_ok=True)) else None), 'huelle.json fehlt')

    def merke(self, pid):
        self.fremd.append((pid, psutil.Process(pid).create_time()))

    def tot(self, pid):
        # Prozess weg oder PID neu vergeben (Startzeit abweichend).
        ident = next((i for i in self.fremd if i[0] == pid), None)
        try:
            q = psutil.Process(pid)
        except psutil.NoSuchProcess:
            return True
        return ident is not None and abs(q.create_time() - ident[1]) > .01

    def kill_huelle(self, lid):
        h = self.huelle_ident(lid)
        subprocess.run(['taskkill', '/F', '/PID', str(h['pid'])], check=False, capture_output=True,
                       **verborgen_kwargs())
        until(lambda: not self._lebt_noch(h), 'Huelle lebt noch')

    @staticmethod
    def _lebt_noch(ident):
        try:
            return abs(psutil.Process(ident['pid']).create_time() - ident['start']) < .01
        except psutil.NoSuchProcess:
            return False

    def _toeten(self, pid, start):
        try:
            q = psutil.Process(pid)
            if abs(q.create_time() - start) < .01:
                q.kill()
        except psutil.Error:
            pass

    def close(self):
        (self.path / 'netz-frei').touch()
        # Nur eigene Huellen (Lauf-Ordner dieses Tests) und selbst gestartete
        # Prozesse (PID + Startzeit) beenden; die Huelle zuerst, damit ihr Job
        # den Befehlsbaum mitnimmt.
        if self.laeufe.exists():
            for f in self.laeufe.glob('*/huelle.json'):
                try:
                    h = json.loads(f.read_text(encoding='utf-8'))
                    self._toeten(h['pid'], h['start'])
                except (OSError, ValueError, KeyError, TypeError):
                    pass
        for pid, start in self.fremd:
            self._toeten(pid, start)
        for p in reversed(self.processes):
            if p.poll() is None:
                p.kill()
            p.communicate(timeout=10)


@pytest.fixture
def w(tmp_path):
    world = Welt(tmp_path)
    try:
        yield world
    finally:
        world.close()


def acquired(p):
    out, err = p.communicate(timeout=15)
    assert p.returncode == 0, (out, err)
    return out, err


def test_T1(w):
    a, b = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    waiter = w.start(b, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    assert waiter.poll() is None
    # Diese Wartezeit IST das Gepruefte: Pulse werden ueber 0.25 s gedrosselt.
    time.sleep(.25)
    assert waiter.poll() is None
    assert w.run(a, 'freigeben', 'bau')[0] == 0
    _, err = acquired(waiter)
    pulses = [x for x in err.splitlines() if 'Lebenszeichen' in x]
    # V7-Begruendung: feste Zahl 5 unterstellte konstante Python-Startzeit;
    # stattdessen staerker den tatsaechlichen Mindestabstand jedes Pulses pruefen.
    stamps = [float(x.split(':', 1)[1]) for x in err.splitlines() if x.startswith('PULS-MONO:')]
    assert len(pulses) == len(stamps) and len(pulses) >= 1, err
    assert all(b - a >= .08 for a, b in pairwise(stamps)), err
    assert all('Platz' in x for x in pulses)
    assert w.show()['bau']['halter']['ticket'] == 4505
    # E8: Routine (belegt, wartet, frei) schreibt keine Zeile an #1358.
    assert w.sent_lines() == [], w.sent_lines()


def test_T2(w):
    # V3-Begruendung: verkuerzter Takt 0.2 s statt 5 s, weil dieselbe
    # Taktformel laeuft und test_wartetakt_zyklus_start_zu_start die
    # Start-zu-Start-Zusage misst; test_produktwerte_takt_und_lebenszeichen
    # pinnt die echten Produktwerte 5 s / 300 s.
    a, b = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    waiter = w.start(b, 'belegen', 'bau')
    w.queue(1)
    start = time.monotonic()
    if os.name == 'nt':
        # Verlangter echter Windows-Abschusspfad, kein Ersatz durch kill().
        result = subprocess.run(['taskkill', '/F', '/PID', str(a.pid)],
                                check=False, stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=10, **verborgen_kwargs())
        assert result.returncode == 0, result.stderr
        a.wait(timeout=10)
    else:
        w.stop(a)  # POSIX-Abnahme ergaenzt, ersetzt nicht den Windows-Pfad.
    acquired(waiter)
    assert time.monotonic() - start < 5
    assert any(e['ereignis'] == 'tot-frei' for e in w.events())
    # E8: tot-frei und die Uebergabe schreiben keine Zeile an #1358.
    assert w.sent_lines() == [], w.sent_lines()


def test_T3(w):
    a = w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    waiting = []
    for i in range(3):
        s = w.session()
        waiting.append((s, w.start(s, 'belegen', 'bau', ticket=4500+i)))
        w.queue(i+1)
    assert w.run(a, 'freigeben', 'bau')[0] == 0
    for i, (s, p) in enumerate(waiting):
        acquired(p)
        assert all(q.poll() is None for _, q in waiting[i+1:])
        assert w.run(s, 'freigeben', 'bau')[0] == 0
    assert [e['ticket'] for e in w.events() if e['ereignis'] == 'belegt'] == [4567, 4500, 4501, 4502]


def test_T4(w):
    a, b = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    rc, out, _ = w.run(b, 'belegen', 'bau', '--nicht-warten', ticket=4505)
    assert rc == 3 and 'Halter' in out and 'Platz' in out
    # Cr-58ca36d6d069-ae5c26a-2: die Exit-3-Meldung nennt den verbleibenden
    # Warteplatz und die automatische Zuteilung an die Sitzung.
    assert 'Warteplatz bleibt' in out
    assert 'automatisch zugeteilt' in out
    nr = w.show()['bau']['wartende'][0]['nr']
    assert w.run(b, 'belegen', 'bau', '--nicht-warten', ticket=4505)[0] == 3
    assert w.show()['bau']['wartende'][0]['nr'] == nr
    assert len([e for e in w.events() if e['ereignis'] == 'wartet']) == 1
    assert w.run(a, 'freigeben', 'bau')[0] == 0
    # E1b: der Warteplatz gehoert der lebenden Sitzung; die Freigabe uebergibt
    # B den Platz mit derselben Nummer. Ein spaeterer neuer belegen-Aufruf ist
    # Exit 4 (Beispiel 6/13/14), nicht noch einmal Erfolg.
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4505 and view['halter']['nr'] == nr
    assert view['wartende'] == []
    rc, out, _ = w.run(b, 'belegen', 'bau', ticket=4505)
    assert rc == 4 and 'schon von dieser Sitzung belegt' in out
    # Cr-e58d21c31e09-8e81144-1/2: bei der Unterbrechung eines belegen-Aufrufs
    # nennt die Meldung den verbleibenden Warteplatz und die automatische
    # Zuteilung (Wortlaut-Randdetails sichert der eigene Unterbrechungstest).
    c = w.session()
    runner = RUNNER.replace('sys.exit(b.main(json.loads(sys.argv[4])))', '''
def interrupt(_seconds):
    raise KeyboardInterrupt
b.time.sleep = interrupt
sys.exit(b.main(json.loads(sys.argv[4])))''')
    interrupted = w.start(c, 'belegen', 'bau', ticket=4509, runner=runner)
    out_i, err_i = interrupted.communicate(timeout=15)
    text_i = out_i + err_i
    assert interrupted.returncode == 2, text_i
    assert 'Warteplatz bleibt' in text_i
    assert 'automatisch zugeteilt' in text_i
    assert w.show()['bau']['wartende'][0]['ticket'] == 4509


def test_T5(w):
    a, gui, m, b = [w.session() for _ in range(4)]
    assert w.run(a, 'belegen', 'bau')[0] == 0
    assert w.run(gui, 'belegen', 'gui')[0] == 0
    mp = w.start(m, 'belegen', 'mess')
    until(lambda: w.show()['mess']['wartende'], 'mess fehlt')
    bp = w.start(b, 'belegen', 'bau')
    w.queue(1)
    assert w.run(a, 'freigeben', 'bau')[0] == 0
    assert mp.poll() is None and bp.poll() is None
    assert w.run(gui, 'freigeben', 'gui')[0] == 0
    acquired(mp)
    assert bp.poll() is None
    assert w.run(gui, 'belegen', 'gui', '--nicht-warten')[0] == 3
    assert w.run(m, 'freigeben', 'mess')[0] == 0
    acquired(bp)
    # E1b: auch der ruhende gui-Wartende (Sitzung lebt) erhaelt die freie Stelle.
    assert w.show()['gui']['halter']['halter']['pid'] == gui.pid
    rc, out, _ = w.run(gui, 'belegen', 'gui')
    assert rc == 4 and 'schon von dieser Sitzung belegt' in out


def test_T6(w):
    a = w.session()
    assert w.run(a, 'belegen', 'bau', '--paket', 'P1')[0] == 0
    rc, out, _ = w.run(a, 'belegen', 'bau')
    assert rc == 4 and 'schon von dieser Sitzung belegt' in out
    assert 'P1' in out
    assert not w.show()['bau']['wartende']
    assert len([e for e in w.events() if e['ereignis'] == 'schon-belegt']) == 1


def test_T7(w):
    # Alle echten Vorfahren an der Namensgrenze neutralisieren: unabhaengig vom Harness.
    names = {str(p.pid): 'python' for p in psutil.Process().parents() + [psutil.Process()]}
    rc, out, err = w.run(None, 'belegen', 'bau', names=names)
    assert rc == 2 and 'kein Sitzungs-Prozess gefunden' in out + err
    assert w.show()['bau']['halter'] is None


def test_T8(w):
    a, b = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau', '--paket', 'P')[0] == 0
    assert w.run(b, 'belegen', 'bau', '--nicht-warten', ticket=4505)[0] == 3
    s = w.show()['bau']
    assert s['halter']['ticket'] == 4567 and s['halter']['paket'] == 'P'
    assert s['halter']['halter']['pid'] == a.pid
    assert s['halter']['alter_s'] >= 0 and s['halter']['lebt'] is True
    assert s['wartende'][0]['ticket'] == 4505 and s['wartende'][0]['nr'] > 0


def test_T9(w):
    a, planner = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    w.stop(a)
    assert w.run(planner, 'freigeben', 'bau', '--fuer', '4567', ticket=1358)[0] == 0
    e = next(e for e in w.events() if e['ereignis'] == 'fremd-frei')
    assert e['aufrufer_ticket'] == 1358 and e['grund'] == 'Halter tot'
    assert w.show()['bau']['halter'] is None
    # E8: fremd-frei bei totem Halter schreibt keine Zeile an #1358.
    assert w.sent_lines() == [], w.sent_lines()


def test_T10(w):
    a, b, planner = w.session(), w.session(), w.session()
    rc, out, err = w.run(a, 'belegen', 'bau', send='fail')
    assert rc == 0 and 'belegt' in out
    # E8: belegen schreibt keine Zeile; ein Netzausfall bleibt still und
    # zaehlt keinen Versandfehler.
    assert 'Zeile an #1358 nicht geschrieben' not in err
    assert not w.sent.exists()
    assert not (w.store / 'fehler.jsonl').exists()
    assert w.run(b, 'belegen', 'bau', '--nicht-warten', ticket=4505)[0] == 3
    assert w.show()['bau']['halter']['halter']['pid'] == a.pid
    # Beispiel 10: das erzwungene Loesen gibt trotzdem frei, meldet laut und
    # zaehlt genau einen Versandfehler.
    rc, out, err = w.run(planner, 'freigeben', 'bau', '--fuer', '4567', '--erzwingen',
                         '--grund', 'bewusst', ticket=1358, send='fail')
    assert rc == 0 and 'frei' in out
    assert 'Zeile an #1358 nicht geschrieben' in err
    errors = [json.loads(x) for x in (w.store / 'fehler.jsonl').read_text().splitlines()]
    assert len(errors) == 1 and errors[0]['ereignis'] == 'versand-fehler'
    assert not w.sent.exists()
    # Die Uebergabe an den Wartenden schreibt keine zweite Zeile.
    assert w.show()['bau']['halter']['ticket'] == 4505


def test_T11(w):
    a = w.session()
    w.store.mkdir()
    (w.store / 'zustand.json').write_text('unlesbares JSON', encoding='utf-8')
    rc, _, err = w.run(a, 'belegen', 'bau')
    assert rc == 1 and 'Ablage' in err
    assert (w.store / 'zustand.json').read_text() == 'unlesbares JSON'
    assert not w.sent.exists()


def test_T68(w):
    # Beispiel 11: "Gegeben die Ablage des Programms ist unlesbar; wenn A `belegen bau` ruft,
    # dann endet der Aufruf mit Exit 1 und dem Grund; es wird nie stillschweigend "frei" angenommen."
    # Faengt: Ersetzen vor dem Erzwingen auf die Platte (Absturz laesst Nullen), fsync-Fehler, der
    # den Altstand zerstoert oder still bleibt, Meldung ohne Ordner und Doku-Verweis.
    a = w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    marke = w.path / 'folge.json'
    runner = RUNNER.replace('sent = []', """
import json as _j, atexit
_folge = []
_orig_fsync, _orig_replace, _orig_open = b.os.fsync, b.os.replace, b.Path.open
_fd_pfad = {}
def _open(self, *a, **k):
    f = _orig_open(self, *a, **k)
    _fd_pfad[f.fileno()] = str(self)
    return f
def fsync(fd):
    # Inhalt der Zwischendatei im Augenblick des fsync, von der Platte/aus dem Dateisystem gelesen:
    # ohne flush stuende hier noch nichts (der Puffer wuerde erst beim Schliessen geschrieben).
    pfad = _fd_pfad.get(fd, '?')
    try:
        inhalt = open(pfad, 'rb').read().decode('utf-8')
    except OSError:
        inhalt = None
    _folge.append(['fsync', pfad, inhalt])
    if os.environ.get('KS_T68_FEHLER'):
        raise OSError('fsync absichtlich gestoert')
    return _orig_fsync(fd)
def replace(src, dst):
    _folge.append(['replace', str(src), None])
    return _orig_replace(src, dst)
b.Path.open, b.os.fsync, b.os.replace = _open, fsync, replace
atexit.register(lambda: open(os.environ['KS_T68_MARKE'], 'w').write(_j.dumps(_folge)))
sent = []""")

    def lauf(fehler, *args):
        env = dict(os.environ, KS_BAUPLATZ_TEST_DIR=str(w.store), KS_T68_MARKE=str(marke))
        if fehler:
            env['KS_T68_FEHLER'] = '1'
        marke.unlink(missing_ok=True)
        return subprocess.run([sys.executable, '-c', runner, str(ROOT / 'scripts'),
                               json.dumps({str(a.pid): 'claude.exe'}), str(w.sent),
                               json.dumps(list(args)), runner],
                              check=False, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=30, **verborgen_kwargs())

    p = lauf(False, 'freigeben', 'bau', '--ticket', '4567')
    assert p.returncode == 0, (p.stdout, p.stderr)
    folge = json.loads(marke.read_text())
    for name, endung in (('zustand', '.json'), ('ereignisse', '.jsonl')):
        # dieselbe Zwischendatei: erst fsync, danach replace
        i_fsync = next((i for i, (art, x, _) in enumerate(folge)
                        if art == 'fsync' and x.endswith(name + '.tmp')), None)
        i_repl = next((i for i, (art, x, _) in enumerate(folge)
                       if art == 'replace' and x.endswith(name + '.tmp')), None)
        assert i_fsync is not None and i_repl is not None and i_fsync < i_repl, (name, folge)
        assert folge[i_fsync][1] == folge[i_repl][1], (name, folge)
        # Inhalt beim fsync: vollstaendig, gueltig und gleich der spaeteren Datei (ein fehlendes
        # flush liesse die Zwischendatei hier leer oder halb).
        inhalt = folge[i_fsync][2]
        assert inhalt, (name, 'Zwischendatei beim fsync leer: flush fehlt', folge)
        if name == 'zustand':
            assert set(json.loads(inhalt)) == {'nummern', 'eintraege', 'ereignisse'}, inhalt
        else:
            assert all(json.loads(z) for z in inhalt.splitlines()), inhalt
        assert inhalt == (w.store / (name + endung)).read_bytes().decode('utf-8'), name
    # fsync-Fehler: laut, Exit 1, beide Dateien bleiben unveraendert, keine Zwischendatei bleibt.
    nach = {n: (w.store / n).read_bytes() for n in ('zustand.json', 'ereignisse.jsonl')}
    p = lauf(True, 'belegen', 'bau', '--ticket', '4567')
    assert p.returncode == 1 and 'fsync absichtlich gestoert' in p.stderr, (p.stdout, p.stderr)
    assert nach == {n: (w.store / n).read_bytes() for n in nach}
    assert not list(w.store.glob('*.tmp')), list(w.store.glob('*.tmp'))
    # Kaputte huelle.json bei gesunder zustand.json: keine Neuanlage-Anleitung (sie fuehrte zum
    # Wegraeumen einer gesunden Ablage und damit zur Doppelbelegung), nur die bisherige Meldung.
    lid = '1-abcdef'
    (w.laeufe / lid).mkdir(parents=True)
    (w.laeufe / lid / 'auftrag.json').write_text('{}', encoding='utf-8')
    (w.laeufe / lid / 'huelle.json').write_text('Nullen', encoding='utf-8')
    rc, _, err = w.run(None, 'nachsehen', lid)
    assert rc == 125 and 'Ablage gestoert' in err and '12f_bauplatz.md' not in err, (rc, err)
    assert 'Ablage unlesbar' not in err, err
    # Unlesbare zustand.json: Exit 1, Ordner und Doku-Verweis, nichts ueberschrieben.
    (w.store / 'zustand.json').write_text('Nullen', encoding='utf-8')
    rc, _, err = w.run(a, 'belegen', 'bau')
    assert rc == 1 and str(w.store) in err and '12f_bauplatz.md' in err, err
    assert (w.store / 'zustand.json').read_text() == 'Nullen'
    # Ablauf der Doku: alles ausser kurz.lock wegschieben (auch fehler.jsonl, *.tmp); das
    # naechste belegen legt die Ablage neu an.
    weg = w.path / 'weggeschoben'
    weg.mkdir()
    (w.store / 'liegengeblieben.tmp').write_text('x', encoding='utf-8')
    for datei in list(w.store.iterdir()):
        if datei.name != 'kurz.lock':
            datei.replace(weg / datei.name)
    assert {d.name for d in weg.iterdir()} >= {'zustand.json', 'ereignisse.jsonl', 'fehler.jsonl',
                                               'liegengeblieben.tmp'}, list(weg.iterdir())
    rc, _, err = w.run(a, 'belegen', 'bau')
    assert rc == 0, err
    assert w.zustand()['eintraege'][0]['stelle'] == 'bau'


def test_lesefehler_zustand_ohne_wegraeum_hinweis(w, monkeypatch, capsys):
    # Pannenhilfe E9 (Audit a2c279b4a4f9): ein Lesefehler (OSError, z. B. gesperrte Datei) heisst,
    # die Datei ist heil; der Wegraeum-Hinweis liesse laufende Belegungen verschwinden.
    # Faengt: Hinweis "Ablage unlesbar" bei OSError statt nur bei unlesbarem Inhalt.
    a = w.session()
    rc, _, err = w.run(a, 'belegen', 'bau')
    assert rc == 0, err
    monkeypatch.setenv('KS_BAUPLATZ_TEST_DIR', str(w.store))
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    import bauplatz as b

    def gesperrt(_p):
        raise PermissionError('gesperrt (Test)')

    monkeypatch.setattr(b, '_lesen', gesperrt)
    rc = b.main(['zeigen'])
    err = capsys.readouterr().err
    assert rc == 1 and 'Ablage gestoert' in err and 'PermissionError' in err, (rc, err)
    assert 'Ablage unlesbar' not in err and '12f_bauplatz.md' not in err, err


def test_zustand_fehlt_trotz_protokoll_fail_closed(w):
    # Fehler: fehlendes zustand.json wurde als leere Ablage neu angelegt und
    # das vorhandene Ereignis-Protokoll still ueberschrieben.
    w.store.mkdir()
    log = w.store / 'ereignisse.jsonl'
    log.write_text('{"alt": 1}\n', encoding='utf-8')
    a = w.session()
    rc, _, err = w.run(a, 'belegen', 'bau')
    assert rc == 1 and 'zustand.json fehlt' in err
    assert log.read_text(encoding='utf-8') == '{"alt": 1}\n'
    assert not (w.store / 'zustand.json').exists()
    assert not w.sent.exists()


def test_auswerten_auf_leerer_ablage_sperrt_belegen_nicht_aus(w):
    # Fehler (cr-58ca36d6d069-ae5c26a-1): auswerten auf leerer Ablage zaehlte
    # den Ablagefehler in fehler.jsonl; _transaktion hielt fehler.jsonl fuer
    # eine vorhandene Ablage und wies danach jeden Aufruf mit Exit 1 ab.
    # Cr-e58d21c31e09-8e81144-2: fehler.jsonl gilt wieder als vorhandene Ablage
    # (ein protokoll-/versand-fehler beweist einen Zustand, Exit 1); darum
    # schreibt auswerten auf einer leeren Ablage (kein zustand.json, kein
    # ereignisse.jsonl) keinen Eintrag und legt nichts an ausser hoechstens
    # kurz.lock. Es endet weiter laut mit Exit 1, nie mit einer Null, und
    # belegen danach bleibt moeglich (Exit 0).
    a = w.session()
    rc, out, err = w.run(None, 'auswerten', '--seit', '2026-12-07', '--json')
    assert rc == 1 and out == '' and 'Ablage' in err, (rc, out, err)
    assert not (w.store / 'fehler.jsonl').exists()
    assert not (w.store / 'zustand.json').exists()
    assert not (w.store / 'ereignisse.jsonl').exists()
    rest = ([p.name for p in w.store.iterdir() if p.name != 'kurz.lock']
            if w.store.exists() else [])
    assert rest == [], rest
    rc, out, err = w.run(a, 'belegen', 'bau')
    assert rc == 0, (out, err)
    assert w.show()['bau']['halter']['halter']['pid'] == a.pid


def test_fehlerprotokoll_ohne_zustand_sperrt_belegen_aus(w):
    # Fehler (cr-e58d21c31e09-8e81144-2): _transaktion nahm fehler.jsonl wie
    # kurz.lock als nicht vorhandene Ablage; ein protokoll-fehler darin beweist
    # aber, dass es schon einen Zustand gab. belegen legt darum keinen neuen an,
    # sondern endet mit Exit 1.
    a = w.session()
    w.store.mkdir()
    fehler = w.store / 'fehler.jsonl'
    protokoll = {'zeit': '2026-12-24T10:00:00+00:00', 'ereignis': 'protokoll-fehler',
                 'typ': 'OSError'}
    fehler.write_text(json.dumps(protokoll) + '\n', encoding='utf-8')
    rc, out, err = w.run(a, 'belegen', 'bau')
    assert rc == 1 and 'Ablage' in err, (out, err)
    assert not (w.store / 'zustand.json').exists()
    assert not (w.store / 'ereignisse.jsonl').exists()
    assert json.loads(fehler.read_text(encoding='utf-8').splitlines()[0]) == protokoll


@pytest.mark.parametrize(('argv', 'mit_warteplatz_hinweis'), [
    (['belegen', 'bau', '--ticket', '4567'], True),
    (['freigeben', 'bau', '--ticket', '4567'], False),
    (['zeigen'], False),
    (['auswerten', '--seit', '2026-12-07'], False),
])
def test_unterbrochener_aufruf_empfiehlt_freigeben_nur_beim_belegen(
        w, monkeypatch, capsys, argv, mit_warteplatz_hinweis):
    # Fehler (cr-e58d21c31e09-8e81144-1): main() empfahl bei jeder Unterbrechung
    # ein "freigeben <stelle>", auch wenn der Befehl gar keinen Warteplatz
    # hielt (zeigen, auswerten, freigeben). Nur belegen nennt den Warteplatz;
    # alle anderen melden neutral "Aufruf beendet; Stand mit zeigen pruefen".
    monkeypatch.setenv('KS_BAUPLATZ_TEST_DIR', str(w.store))
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    import bauplatz as b

    def unterbrochen(*_args, **_kwargs):
        raise KeyboardInterrupt

    # Die Unterbrechung trifft main() dort, wo jeder Befehl seine Ablage holt;
    # kein Test-Aufruf beruehrt so einen Ordner.
    monkeypatch.setattr(b, 'ordner', unterbrochen)
    monkeypatch.setattr(b, '_sitzung', lambda: b._ident(os.getpid()))
    rc = b.main(list(argv))
    err = capsys.readouterr().err
    assert rc == 2, err
    if mit_warteplatz_hinweis:
        assert 'Warteplatz bleibt' in err, err
        assert 'automatisch zugeteilt' in err, err
        assert 'freigeben bau' in err, err
    else:
        assert 'Aufruf beendet; Stand mit zeigen pruefen' in err, err
        assert 'freigeben' not in err, err


def test_T12(w):
    # E1b (Befund 184): Warteplatz gehoert der Sitzung, nicht dem Warte-Aufruf.
    # Wartender B mit beendetem Aufruf und lebender Sitzung erhaelt bei A's
    # Freigabe den Platz vor dem spaeter anfragenden C; Ereignis uebergeben,
    # Zeile belegt (#B). Ein Wartender mit toter Sitzung faellt weg.
    a, dead, b, c = [w.session() for _ in range(4)]
    assert w.run(a, 'belegen', 'bau')[0] == 0
    assert w.run(dead, 'belegen', 'bau', '--nicht-warten', ticket=4504)[0] == 3
    waiter = w.start(b, 'belegen', 'bau', ticket=4505)
    w.queue(2)
    nr_b = next(e['nr'] for e in w.show()['bau']['wartende'] if e['ticket'] == 4505)
    w.stop(dead)
    w.stop(waiter)
    s = until(lambda: next((e for e in w.show()['bau']['wartende']
                            if e['ticket'] == 4505 and e['aktiv']), None),
              'Warteplatz der lebenden Sitzung nicht aktiv')
    assert s['nr'] == nr_b
    assert not any(e['ticket'] == 4504 for e in w.show()['bau']['wartende'])
    e = next(e for e in w.events() if e['ereignis'] == 'warte-ende')
    assert e['ticket'] == 4504 and e['grund'] == 'Sitzung beendet'
    assert w.run(a, 'freigeben', 'bau')[0] == 0
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4505 and view['halter']['nr'] == nr_b
    assert view['halter']['halter']['pid'] == b.pid
    assert view['wartende'] == []
    handed = next(e for e in w.events()
                  if e['ereignis'] == 'belegt' and e.get('uebergeben'))
    assert handed['ticket'] == 4505 and handed['halter']['pid'] == b.pid
    # E8: die Uebergabe schreibt keine Zeile an #1358.
    assert w.sent_lines() == [], w.sent_lines()
    assert w.run(c, 'belegen', 'bau', '--nicht-warten', ticket=4506)[0] == 3
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4505 and view['wartende'][0]['ticket'] == 4506
    assert view['wartende'][0]['nr'] > nr_b
    # Laeuft der Warte-Aufruf noch, endet er bei der Uebergabe mit Exit 0
    # (kein Exit 4); Exit 4 gilt nur fuer einen spaeteren, neuen Aufruf.
    p, q = w.session(), w.session()
    assert w.run(p, 'belegen', 'gui')[0] == 0
    running = w.start(q, 'belegen', 'gui', ticket=4510)
    until(lambda: any(e['ticket'] == 4510 for e in w.show()['gui']['wartende']),
          'gui-Wartender fehlt')
    assert w.run(p, 'freigeben', 'gui')[0] == 0
    out, err = running.communicate(timeout=10)
    assert running.returncode == 0, (out, err)
    assert 'belegt gui' in out
    assert not any(e['ereignis'] == 'schon-belegt' and e['ticket'] == 4510
                   for e in w.events())
    assert w.show()['gui']['halter']['ticket'] == 4510
    # E8: auch die gui-Uebergabe am Testende schreibt keine Zeile.
    assert w.sent_lines() == [], w.sent_lines()


def test_T13(w):
    a, b = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    path = w.store / 'zustand.json'
    state = json.loads(path.read_text())
    state['eintraege'][0]['halter']['start'] -= 100
    path.write_text(json.dumps(state), encoding='utf-8')
    assert w.run(b, 'belegen', 'bau')[0] == 0
    assert any(e['ereignis'] == 'tot-frei' for e in w.events())


def test_T14(w):
    # Helfer sind echte Kinder dieser Test-Sitzung; ein tieferer Agent darf
    # nicht gewinnen. Namen der echten Kette werden allein am OS-Rand gesetzt.
    names = {str(p.pid): 'python' for p in psutil.Process().parents()}
    names[str(os.getpid())] = 'opencode.exe'
    names['__nested__'] = True
    assert w.run(None, 'belegen', 'bau', names=names)[0] == 0
    rc, out, _ = w.run(None, 'belegen', 'bau', names=names)
    assert rc == 4 and 'schon von dieser Sitzung belegt' in out
    assert w.show()['bau']['halter']['halter']['pid'] == os.getpid()
    assert not w.show()['bau']['wartende']
    assert any(e['ereignis'] == 'schon-belegt' for e in w.events())


def test_T15(w):
    a, planner, b = w.session(), w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    # Ein Wartender mit lebender Sitzung, damit die Zeilenzahl auch die
    # Uebergabe abdeckt (Beispiel 9a).
    waiter = w.start(b, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    rc, out, _ = w.run(planner, 'freigeben', 'bau', '--fuer', '4567', ticket=1358)
    assert rc == 5 and 'Halter lebt (Sitzung' in out
    assert w.show()['bau']['halter']['halter']['pid'] == a.pid
    assert w.run(planner, 'freigeben', 'bau', '--fuer', '4567', '--erzwingen', ticket=1358)[0] == 2
    assert w.run(planner, 'freigeben', 'bau', '--fuer', '4567', '--erzwingen', '--grund', 'bewusst', ticket=1358)[0] == 0
    e = next(e for e in w.events() if e['ereignis'] == 'erzwungen')
    assert e['grund'] == 'bewusst' and e['halter_lebte'] is True and e['aufrufer_ticket'] == 1358
    assert 'frei (erzwungen: bewusst)' in w.sent.read_text(encoding='utf-8')
    # E8: genau eine Zeile an #1358, auch die Uebergabe an B schreibt keine.
    assert len(w.sent_lines()) == 1, w.sent_lines()
    assert w.show()['bau']['halter']['ticket'] == 4505
    out, err = waiter.communicate(timeout=10)
    assert waiter.returncode == 0, (out, err)
    assert len(w.sent_lines()) == 1, w.sent_lines()


@pytest.mark.parametrize(('held', 'requested'),
                         [('bau', 'mess'), ('gui', 'mess'), ('mess', 'bau'), ('mess', 'gui')])
def test_eigene_inkompatible_belegung_wartet_nicht_auf_sich_selbst(w, held, requested):
    # Fehler: mess/bau/gui der eigenen Sitzung warten unendlich aufeinander.
    a = w.session()
    assert w.run(a, 'belegen', held)[0] == 0
    rc, out, _ = w.run(a, 'belegen', requested)
    assert rc == 2 and 'eigene Belegung' in out
    view = w.show()
    assert view[held]['halter']['halter']['pid'] == a.pid
    assert view[requested]['halter'] is None and not view[requested]['wartende']



def test_eigener_warteplatz_freigeben_ohne_frei_zeile(w):
    # Fehler: Freigabe eines eigenen Warteplatzes schrieb eine falsche
    # "frei"-Zeile an #1358, obwohl die Stelle weiter belegt ist.
    a, b = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    waiter = w.start(b, 'belegen', 'bau')
    w.queue(1)
    w.stop(waiter)
    # E8: weder das Warten noch die Warteplatz-Freigabe schreibt eine Zeile.
    assert w.sent_lines() == [], w.sent_lines()
    rc, out, _ = w.run(b, 'freigeben', 'bau')
    assert rc == 0 and 'Warteplatz freigegeben' in out
    e = next(e for e in w.events() if e['ereignis'] == 'warte-ende')
    assert e['grund'] == 'freigegeben'
    assert w.sent_lines() == [], w.sent_lines()
    assert w.show()['bau']['halter']['halter']['pid'] == a.pid
    assert not w.show()['bau']['wartende']


@pytest.mark.parametrize('operation', ['belegen', 'freigeben'])
def test_protokollfehler_nach_commit_exit_folgt_sperrzustand(w, operation):
    # Fehler: Protokoll-Schreibfehler nach Zustands-Commit meldete Exit 1,
    # obwohl der Platz gehalten bzw. freigegeben war.
    a = w.session()
    if operation == 'freigeben':
        assert w.run(a, 'belegen', 'bau')[0] == 0
    runner = RUNNER.replace('sent = []', '''
original_replace = b.os.replace
def replace(src, dst):
    if str(dst).endswith('ereignisse.jsonl'):
        raise OSError('Protokoll absichtlich gestoert')
    return original_replace(src, dst)
b.os.replace = replace
sent = []''')
    env = dict(os.environ, KS_BAUPLATZ_TEST_DIR=str(w.store))
    p = subprocess.run([sys.executable, '-c', runner, str(ROOT / 'scripts'),
                        json.dumps({str(a.pid): 'claude.exe'}), str(w.sent),
                        json.dumps([operation, 'bau', '--ticket', '4567']), runner],
                       check=False, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=15, **verborgen_kwargs())
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert 'Ereignis-Protokoll nicht geschrieben' in p.stderr
    errors = [json.loads(x) for x in (w.store / 'fehler.jsonl').read_text().splitlines()]
    assert any(e['ereignis'] == 'protokoll-fehler' for e in errors)
    if operation == 'belegen':
        assert w.show()['bau']['halter']['halter']['pid'] == a.pid
    else:
        assert w.show()['bau']['halter'] is None


@pytest.mark.parametrize('tot', [True, False])
def test_fremdfreigabe_bevorzugt_halter_vor_ruhendem_ticket(w, tot):
    # Fehler: --fuer waehlt alten Warteplatz statt spaeterem Halter desselben Tickets.
    holder, dormant, planner = [w.session() for _ in range(3)]
    assert w.run(holder, 'belegen', 'bau')[0] == 0
    assert w.run(dormant, 'belegen', 'bau', '--nicht-warten')[0] == 3
    if tot:
        w.stop(holder)
        assert w.run(planner, 'freigeben', 'bau', '--fuer', '4567', ticket=1358)[0] == 0
        kind = 'fremd-frei'
    else:
        rc, out, _ = w.run(planner, 'freigeben', 'bau', '--fuer', '4567', ticket=1358)
        assert rc == 5 and str(holder.pid) in out
        assert w.show()['bau']['halter']['halter']['pid'] == holder.pid
        assert w.run(planner, 'freigeben', 'bau', '--fuer', '4567', '--erzwingen',
                     '--grund', 'bewusst', ticket=1358)[0] == 0
        kind = 'erzwungen'
    event = next(e for e in w.events() if e['ereignis'] == kind)
    assert event['halter']['pid'] == holder.pid
    # E1b: der freigewordene Platz geht an den aeltesten Wartenden mit lebender
    # Sitzung (dormant), nicht an einen spaeteren Aufruf.
    assert w.show()['bau']['halter']['halter']['pid'] == dormant.pid


@pytest.mark.parametrize('operation', ['belegen', 'freigeben'])
def test_ereignis_nicht_vor_zustandscommit(w, operation):
    # Fehler: os.replace scheitert, aber das Log behauptet Belegung/Freigabe.
    a = w.session()
    if operation == 'freigeben':
        assert w.run(a, 'belegen', 'bau')[0] == 0
    path = w.store / 'zustand.json'
    log = w.store / 'ereignisse.jsonl'
    before_state = path.read_bytes() if path.exists() else None
    before_log = log.read_text() if log.exists() else ''
    before_sent = w.sent.read_text() if w.sent.exists() else ''
    runner = RUNNER.replace('sent = []', '''
original_replace = b.os.replace
def replace(src, dst):
    if str(dst).endswith('zustand.json'):
        raise OSError('Commit absichtlich gestoert')
    return original_replace(src, dst)
b.os.replace = replace
sent = []''')
    env = dict(os.environ, KS_BAUPLATZ_TEST_DIR=str(w.store))
    # E8: der Freigabe-Fall ist das erzwungene Loesen; nur dieser Weg wuerde
    # eine Zeile senden, und der gescheiterte Commit muss sie verhindern.
    argv = ([operation, 'bau', '--fuer', '4567', '--erzwingen', '--grund', 'bewusst',
             '--ticket', '4567'] if operation == 'freigeben'
            else [operation, 'bau', '--ticket', '4567'])
    p = subprocess.run([sys.executable, '-c', runner, str(ROOT / 'scripts'),
                        json.dumps({str(a.pid): 'claude.exe'}), str(w.sent),
                        json.dumps(argv), runner],
                       check=False, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=15, **verborgen_kwargs())
    assert p.returncode == 1, (p.stdout, p.stderr)
    assert (log.read_text() if log.exists() else '') == before_log
    assert (path.read_bytes() if path.exists() else None) == before_state
    assert (w.sent.read_text() if w.sent.exists() else '') == before_sent


def test_abbruch_nach_commit_stellt_protokoll_wieder_her(w):
    # Fehler: Zustand ist schon ersetzt, JSONL fehlt nach Prozessabbruch.
    # Die Zeile ging mit dem Abbruch vor dem synchronen Versand verloren;
    # keine Doppelzeile, keine Doppelzaehlung (dokumentierte Grenze).
    a = w.session()
    runner = RUNNER.replace('sent = []', '''
original_replace = b.os.replace
def replace(src, dst):
    original_replace(src, dst)
    if str(dst).endswith('zustand.json'):
        os._exit(91)
b.os.replace = replace
sent = []''')
    p = subprocess.run([sys.executable, '-c', runner, str(ROOT / 'scripts'),
                        json.dumps({str(a.pid): 'claude.exe'}), str(w.sent),
                        json.dumps(['belegen', 'bau', '--ticket', '4567']), runner],
                       check=False, cwd=ROOT, env=dict(os.environ, KS_BAUPLATZ_TEST_DIR=str(w.store)),
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=15,
                       **verborgen_kwargs())
    assert p.returncode == 91
    assert not w.sent.exists()
    assert w.show()['bau']['halter']['halter']['pid'] == a.pid
    assert [e['ereignis'] for e in w.events()] == ['belegt']
    assert not w.sent.exists()
    assert len(w.events()) == 1


def test_gleichzeitiger_start_auf_leerem_platz(w):
    # Fehler: zwei leere Zustandslesungen ohne gemeinsamen atomaren Einlass.
    # Beide echte Aufrufe warten an derselben Start-Barriere, kein sleep-Start.
    a, b = w.session(), w.session()
    gate = w.path / 'start-frei'
    runner = RUNNER.replace('sys.exit(b.main(json.loads(sys.argv[4])))', '''
if json.loads(sys.argv[4])[0] != '_versand':
    (b.ordner().parent / ('bereit-' + str(os.getpid()))).touch()
    while not (b.ordner().parent / 'start-frei').exists():
        time.sleep(.01)
sys.exit(b.main(json.loads(sys.argv[4])))''')
    processes = []
    for session in (a, b):
        p = subprocess.Popen([sys.executable, '-c', runner, str(ROOT / 'scripts'),
                              json.dumps({str(session.pid): 'claude.exe'}), str(w.sent),
                              json.dumps(['belegen', 'bau', '--nicht-warten', '--ticket', '4567']), runner],
                             cwd=ROOT, env=dict(os.environ, KS_BAUPLATZ_TEST_DIR=str(w.store)),
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             **verborgen_kwargs())
        w.processes.append(p)
        processes.append(p)
    until(lambda: len(list(w.path.glob('bereit-*'))) == 2, 'Start-Barriere nicht erreicht')
    gate.touch()
    for p in processes:
        p.communicate(timeout=15)
    assert sorted(p.returncode for p in processes) == [0, 3]
    view = w.show()['bau']
    assert view['halter'] is not None and len(view['wartende']) == 1
    assert len([e for e in w.events() if e['ereignis'] == 'belegt']) == 1


def test_produktwerte_takt_und_lebenszeichen():
    # Die verkuerzten Test-Takte ersetzen nicht die echten Produktwerte.
    p = subprocess.run([sys.executable, '-c',
                        ('import sys; sys.path.insert(0, sys.argv[1]); import bauplatz as b; '
                         'print(b.WARTETAKT_S, b.LEBENSZEICHEN_S)'),
                        str(ROOT / 'scripts')],
                       check=False, cwd=ROOT, capture_output=True, text=True, timeout=15,
                       **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    assert p.stdout.split() == ['5.0', '300.0']


def test_wartetakt_zyklus_start_zu_start(w):
    # V3-Begruendung: verkuerzter Takt 0.4 s statt 5 s, weil im Produkt dieselbe
    # Formel rest = WARTETAKT_S - Verarbeitung laeuft; 0.2 s Verarbeitung macht
    # den Unterschied zwischen vollem Schlaf (0.6+ s) und Taktgrenze (0.4 s)
    # messbar, ohne 5-s-Zyklen abzuwarten.
    a, b = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    runner = RUNNER.replace('b.WARTETAKT_S = .2', 'b.WARTETAKT_S = .4')
    runner = runner.replace('sys.exit(b.main(json.loads(sys.argv[4])))', r'''
import contextlib
original_einlass = b._einlass
def delayed_einlass(entries, own):
    time.sleep(.2)
    return original_einlass(entries, own)
b._einlass = delayed_einlass
original_transaktion = b._transaktion
@contextlib.contextmanager
def timed_transaktion(*args, **kwargs):
    with open(b.ordner().parent / 'zyklus.log', 'a', encoding='utf-8') as f:
        f.write(str(time.monotonic()) + '\n')
    with original_transaktion(*args, **kwargs) as state:
        yield state
b._transaktion = timed_transaktion
sys.exit(b.main(json.loads(sys.argv[4])))''')

    def cycles():
        p = w.path / 'zyklus.log'
        return len(p.read_text(encoding='utf-8').splitlines()) if p.exists() else 0

    waiter = w.start(b, 'belegen', 'bau', runner=runner)
    until(lambda: cycles() >= 6, 'Wartetakt-Zyklen nicht beobachtet')
    w.stop(a)
    acquired(waiter)
    stamps = [float(x) for x in (w.path / 'zyklus.log').read_text(encoding='utf-8').splitlines()]
    diffs = [b - a for a, b in pairwise(stamps)]
    # Median statt Maximum: eine einzelne Betriebssystem-Pause soll die
    # Zusage "Takt Start-zu-Start" nicht schein-rot machen; voller Schlaf
    # (Takt + Verarbeitung) laege in allen Zyklen ueber der Schwelle.
    assert len(diffs) >= 4, stamps
    assert statistics.median(diffs) <= .5, diffs


def test_T17(w):
    # Beispiel 14: A haelt bau, B wartet, B's Warte-Aufruf endet, B's Sitzung
    # lebt; A gibt frei, danach fragt C an. B erhaelt den Platz (Zeile belegt
    # (#B), zeigen Halter B), C wartet hinter B, B's naechstes belegen Exit 4.
    a, b, c = [w.session() for _ in range(3)]
    assert w.run(a, 'belegen', 'bau')[0] == 0
    waiter = w.start(b, 'belegen', 'bau', ticket=4505)
    nr_b = w.queue(1)['bau']['wartende'][0]['nr']
    w.stop(waiter)
    assert w.run(a, 'freigeben', 'bau')[0] == 0
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4505 and view['halter']['nr'] == nr_b
    assert view['halter']['halter']['pid'] == b.pid and view['wartende'] == []
    event = next(e for e in w.events()
                 if e['ereignis'] == 'belegt' and e.get('uebergeben'))
    assert event['ticket'] == 4505 and event['halter']['pid'] == b.pid
    # E8: die Uebergabe schreibt keine Zeile an #1358.
    assert w.sent_lines() == [], w.sent_lines()
    cp = w.start(c, 'belegen', 'bau', ticket=4506)
    until(lambda: any(e['ticket'] == 4506 for e in w.show()['bau']['wartende']),
          'C wartet nicht hinter B')
    assert cp.poll() is None
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4505
    assert view['wartende'][0]['ticket'] == 4506 and view['wartende'][0]['nr'] > nr_b
    rc, out, _ = w.run(b, 'belegen', 'bau', ticket=4505)
    assert rc == 4 and 'schon von dieser Sitzung belegt' in out
    assert w.show()['bau']['halter']['ticket'] == 4505
    assert len(w.show()['bau']['wartende']) == 1


def test_T16(w):
    w.store.mkdir()
    events = []

    def ev(day, kind, nr, **kw):
        events.append(dict(zeit=f'2026-12-{day}', ereignis=kind, stelle='bau',
                           rechner='testrechner', nr=nr, **kw))

    ev('07T10:00:00+00:00', 'belegt', 1)
    ev('07T11:00:00+00:00', 'belegt', 2)
    ev('07T12:00:00+00:00', 'frei', 1)
    ev('07T13:00:00+00:00', 'erzwungen', 2, halter_lebte=True)
    ev('07T14:00:00+00:00', 'schon-belegt', 2)
    ev('08T10:00:00+00:00', 'belegt', 3)
    ev('08T11:00:00+00:00', 'erzwungen', 3, halter_lebte=False)
    ev('14T10:00:00+00:00', 'belegt', 4)
    ev('14T11:00:00+00:00', 'frei', 4)
    ev('14T12:00:00+00:00', 'belegt', 5)  # offen bis jetzt
    log = w.store / 'ereignisse.jsonl'
    log.write_text(''.join(json.dumps(e)+'\n' for e in events), encoding='utf-8')
    rc, out, err = w.run(None, 'auswerten', '--seit', '2026-12-07', '--json')
    assert rc == 0, err
    rows = json.loads(out)
    week = {r['woche']: r for r in rows}
    assert week['2026-W50']['ueberlappungen'] == 1
    assert week['2026-W51']['ueberlappungen'] == 0
    assert week['2026-W50']['exit4'] == 1
    assert week['2026-W50']['erzwungen'] == 2
    assert week['2026-W50']['doppelbelegungen'] == 2
    assert week['2026-W51']['doppelbelegungen'] == 0
    rc, out, _ = w.run(None, 'auswerten', '--seit', '2026-12-14', '--json')
    assert rc == 0 and all(r['woche'] >= '2026-W51' for r in json.loads(out))
    # Ein vor --seit begonnenes, noch offenes Intervall bleibt wirksam.
    ev('14T13:00:00+00:00', 'belegt', 6)
    log.write_text(''.join(json.dumps(e)+'\n' for e in events), encoding='utf-8')
    rc, out, _ = w.run(None, 'auswerten', '--seit', '2026-12-15', '--json')
    assert rc == 0 and any(r['ueberlappungen'] == 1 for r in json.loads(out))
    assert w.run(None, 'auswerten', '--seit', 'kein-datum')[0] == 2
    log.write_text('kaputt', encoding='utf-8')
    assert w.run(None, 'auswerten', '--seit', '2026-12-07')[0] == 1


def test_erzwungener_eingriff_gegen_warteplatz_bleibt_im_protokoll(w):
    # Einwand Pruefrunde 1 (claude): freigeben --fuer --erzwingen --grund gegen
    # einen nur wartenden, lebenden Eintrag verlor Aufrufer-Ticket, "erzwungen"
    # und den Grund im Protokoll und wurde in auswerten nicht gezaehlt.
    # E1c: der lebende fremde Warteplatz braucht jetzt den ausdruecklichen
    # Schalter --warteplatz (ohne ihn Exit 2, s. test_T18).
    a, c, planner = [w.session() for _ in range(3)]
    assert w.run(a, 'belegen', 'bau')[0] == 0
    assert w.run(c, 'belegen', 'bau', '--nicht-warten', ticket=4505)[0] == 3
    before_lines = len(w.sent_lines())
    rc, out, err = w.run(planner, 'freigeben', 'bau', '--fuer', '4505', '--erzwingen',
                         '--grund', 'bewusst', '--warteplatz', ticket=1358)
    assert rc == 0, (out, err)
    e = next(e for e in w.events() if e['ereignis'] == 'erzwungen')
    assert e['aufrufer_ticket'] == 1358 and e['grund'] == 'bewusst'
    assert e['halter_lebte'] is True and e['von_warteplatz'] is True
    assert not w.show()['bau']['wartende']
    assert w.show()['bau']['halter']['halter']['pid'] == a.pid
    # Cr-2: der Warteplatz war kein Halter; die Zeile nennt "Warteplatz
    # geloest" statt "frei", keine Doppelbelegung, der Eingriff ist gezaehlt.
    lines = w.sent_lines()[before_lines:]
    assert any(' Stelle bau Warteplatz geloest (#4505, erzwungen: bewusst)' in t
               and t.endswith(' \u2014 bauplatz') for t in lines), lines
    assert not any(' Stelle bau frei' in t for t in lines), lines
    rc, out, err = w.run(None, 'auswerten', '--seit', '2000-01-01', '--json')
    assert rc == 0, err
    rows = json.loads(out)
    assert sum(r['erzwungen'] for r in rows) == 1
    assert sum(r['doppelbelegungen'] for r in rows) == 0


def test_T18(w):
    # Beispiel 15 (E1c, Befund 196): --fuer <B> --erzwingen --grund gegen den
    # Warteplatz einer fremden lebenden Sitzung wird mit Exit 2 und Hinweis
    # abgewiesen (kein Ereignis "erzwungen", Warteplatz bleibt); mit
    # --warteplatz geloest (Ereignis erzwungen mit Vermerk Warteplatz, Zeile an
    # #1358, keine Doppelbelegung); tote Sitzung ohne Schalter loesbar.
    a, b, dead = [w.session() for _ in range(3)]
    assert w.run(a, 'belegen', 'bau', ticket=4567)[0] == 0
    waiter = w.start(b, 'belegen', 'bau', ticket=4505)
    nr_b = w.queue(1)['bau']['wartende'][0]['nr']
    w.stop(waiter)  # Warteplatz gehoert der lebenden Sitzung b
    assert until(lambda: next((e for e in w.show()['bau']['wartende']
                               if e['ticket'] == 4505 and e['aktiv']), None),
                 'Warteplatz der lebenden Sitzung nicht aktiv')['nr'] == nr_b
    sent_before = len(w.sent_lines())
    rc, out, err = w.run(a, 'freigeben', 'bau', '--fuer', '4505', '--erzwingen',
                         '--grund', 'x', ticket=4567)
    assert rc == 2, (out, err)
    text = out + err
    assert f'Warteplatz nr {nr_b} von #4505' in text, text
    assert 'Belegung von #4567?' in text, text
    assert not any(e['ereignis'] == 'erzwungen' for e in w.events())
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4567
    assert [e['nr'] for e in view['wartende']] == [nr_b]
    assert len(w.sent_lines()) == sent_before
    rc, out, err = w.run(None, 'auswerten', '--seit', '2000-01-01', '--json')
    assert rc == 0, err
    rows = json.loads(out)
    assert sum(r['erzwungen'] for r in rows) == 0
    assert sum(r['doppelbelegungen'] for r in rows) == 0
    # Mit --warteplatz geloest: Ereignis, Zeile, A haelt weiter.
    rc, out, err = w.run(a, 'freigeben', 'bau', '--fuer', '4505', '--erzwingen',
                         '--grund', 'x', '--warteplatz', ticket=4567)
    assert rc == 0, (out, err)
    e = next(e for e in w.events() if e['ereignis'] == 'erzwungen')
    assert e['nr'] == nr_b and e['grund'] == 'x' and e['aufrufer_ticket'] == 4567
    assert e['von_warteplatz'] is True and e['halter_lebte'] is True
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4567 and view['wartende'] == []
    lines = w.sent_lines()[sent_before:]
    assert len(lines) == 1, lines
    assert any(' Stelle bau Warteplatz geloest (#4505, erzwungen: x)' in t
               and t.endswith(' \u2014 bauplatz') for t in lines), lines
    assert not any(' Stelle bau frei' in t for t in lines), lines
    rc, out, err = w.run(None, 'auswerten', '--seit', '2000-01-01', '--json')
    assert rc == 0, err
    rows = json.loads(out)
    assert sum(r['erzwungen'] for r in rows) == 1
    assert sum(r['doppelbelegungen'] for r in rows) == 0
    # Fremder Warteplatz mit toter Sitzung bleibt ohne Schalter loesbar.
    assert w.run(dead, 'belegen', 'bau', '--nicht-warten', ticket=4509)[0] == 3
    w.stop(dead)
    rc, out, err = w.run(a, 'freigeben', 'bau', '--fuer', '4509', ticket=4567)
    assert rc == 0, (out, err)
    ende = next(e for e in w.events()
                if e['ereignis'] == 'warte-ende' and e['ticket'] == 4509)
    assert ende['grund'] == 'Halter tot'
    assert w.show()['bau']['wartende'] == []
    # E8: warte-ende schreibt keine Zeile; es bleibt bei der einen Zwangs-Zeile.
    assert len(w.sent_lines()) == 1, w.sent_lines()
    # --warteplatz ohne --fuer ist Eingabefehler Exit 2.
    rc, out, err = w.run(a, 'freigeben', 'bau', '--warteplatz', ticket=4567)
    assert rc == 2 and '--warteplatz braucht --fuer' in (out + err)


def test_warteplatz_schalter_loest_nur_einen_wartenden_eintrag(w):
    # Code-Review E1c cr-1: --warteplatz darf nur einen Eintrag im Zustand
    # wartet loesen. Ist das Ziel inzwischen belegt (Uebergabe im
    # Sekundenfenster), endet der Aufruf mit Exit 2 und Hinweis statt einer
    # stillen Zwangs-Freigabe der Belegung.
    a, b = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau', ticket=4567)[0] == 0
    assert w.run(b, 'belegen', 'bau', '--nicht-warten', ticket=4505)[0] == 3
    # A gibt frei: B uebernimmt den Platz (belegt).
    assert w.run(a, 'freigeben', 'bau', ticket=4567)[0] == 0
    assert w.show()['bau']['halter']['ticket'] == 4505
    before_events = len(w.events())
    before_lines = len(w.sent_lines())
    rc, out, err = w.run(a, 'freigeben', 'bau', '--fuer', '4505', '--erzwingen',
                         '--grund', 'x', '--warteplatz', ticket=4567)
    assert rc == 2, (out, err)
    text = out + err
    assert 'Eintrag ist inzwischen belegt' in text, text
    assert 'ohne --warteplatz erneut aufrufen' in text, text
    assert w.show()['bau']['halter']['ticket'] == 4505
    assert not any(e['ereignis'] == 'erzwungen' for e in w.events())
    assert len(w.events()) == before_events
    assert len(w.sent_lines()) == before_lines


def test_warteplatz_schalter_trifft_den_wartenden_statt_des_belegten_eintrags(w):
    # Audit E1c Runde 2 (cr-e24889576e8a-36c3dd6-1): --warteplatz meint den
    # Warteplatz, auch wenn dasselbe Ticket an derselben Stelle zusaetzlich
    # einen belegten Eintrag hat. S1 (#4505) haelt bau, S2 (#4505, andere
    # Sitzung) wartet; --fuer 4505 --erzwingen --grund x --warteplatz muss S2s
    # Warteplatz loesen (nicht an S1s Belegung scheitern und erst recht nicht
    # S1s Belegung per Zwang loesen); S1 haelt weiter, keine Doppelbelegung.
    s1, s2, planner = [w.session() for _ in range(3)]
    assert w.run(s1, 'belegen', 'bau', ticket=4505)[0] == 0
    waiter = w.start(s2, 'belegen', 'bau', ticket=4505)
    nr2 = w.queue(1)['bau']['wartende'][0]['nr']
    w.stop(waiter)  # Warteplatz gehoert der lebenden Sitzung s2
    assert until(lambda: next((e for e in w.show()['bau']['wartende']
                               if e['ticket'] == 4505 and e['aktiv']), None),
                 'Warteplatz der lebenden Sitzung nicht aktiv')['nr'] == nr2
    sent_before = len(w.sent_lines())
    rc, out, err = w.run(planner, 'freigeben', 'bau', '--fuer', '4505', '--erzwingen',
                         '--grund', 'x', '--warteplatz', ticket=1358)
    assert rc == 0, (out, err)
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4505 and view['halter']['nr'] != nr2
    assert view['halter']['halter']['pid'] == s1.pid
    assert view['halter']['zustand'] == 'belegt'
    assert view['wartende'] == []
    e = next(e for e in w.events() if e['ereignis'] == 'erzwungen')
    assert e['nr'] == nr2 and e['ticket'] == 4505 and e['stelle'] == 'bau'
    assert e['von_warteplatz'] is True and e['halter_lebte'] is True
    assert e['grund'] == 'x' and e['aufrufer_ticket'] == 1358
    lines = w.sent_lines()[sent_before:]
    assert any(' Stelle bau Warteplatz geloest (#4505, erzwungen: x)' in t
               and t.endswith(' — bauplatz') for t in lines), lines
    assert not any(' Stelle bau frei' in t for t in lines), lines
    rc, out, err = w.run(None, 'auswerten', '--seit', '2000-01-01', '--json')
    assert rc == 0, err
    rows = json.loads(out)
    assert sum(r['erzwungen'] for r in rows) == 1
    assert sum(r['doppelbelegungen'] for r in rows) == 0


def test_warteplatz_schalter_beendet_laufenden_warteaufruf_mit_exit_6(w):
    # Code-Review E1c cr-3: ein laufender belegen-Aufruf, dessen Warteplatz
    # per --warteplatz geloest wurde, reiht sich nicht neu ein; er erkennt
    # das Ereignis und endet mit Exit 6 und der Meldung an den Aufrufer.
    a, b, planner = [w.session() for _ in range(3)]
    assert w.run(a, 'belegen', 'bau', ticket=4567)[0] == 0
    waiter = w.start(b, 'belegen', 'bau', ticket=4505)
    w.queue(1)
    assert waiter.poll() is None
    rc, out, err = w.run(planner, 'freigeben', 'bau', '--fuer', '4505', '--erzwingen',
                         '--grund', 'x', '--warteplatz', ticket=1358)
    assert rc == 0, (out, err)
    try:
        out, err = waiter.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        out, err = '', ''
    assert waiter.returncode == 6, (out, err)
    text = out + err
    assert 'Warteplatz wurde von #1358 geloest: x' in text, text
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4567
    assert view['wartende'] == []
    assert sum(1 for e in w.events() if e['ereignis'] == 'wartet') == 1
    assert any(' Stelle bau Warteplatz geloest (#4505, erzwungen: x)' in t
               for t in w.sent_lines())


def test_halterin_bekommt_kein_zweites_belegen_im_selbststau_mit_mess_vorwart(w):
    # Einwand Pruefrunde 1 (claude): haelt eine Sitzung bau und wartet eine
    # fremde Sitzung vorne auf mess, wartete ein weiteres belegen gui derselben
    # Sitzung endlos auf sich selbst (mess wartet auf ihr bau).
    a, m = w.session(), w.session()
    assert w.run(a, 'belegen', 'bau')[0] == 0
    mp = w.start(m, 'belegen', 'mess', ticket=4505)
    until(lambda: w.show()['mess']['wartende'], 'mess wartet nicht')
    p = w.start(a, 'belegen', 'gui')
    out, err = p.communicate(timeout=10)
    assert p.returncode == 2, (out, err)
    assert 'eigene Belegung' in out
    assert w.show()['gui']['halter'] is None and not w.show()['gui']['wartende']
    assert w.show()['bau']['halter']['halter']['pid'] == a.pid
    assert mp.poll() is None
    assert w.run(a, 'freigeben', 'bau')[0] == 0
    acquired(mp)


def test_T22(w):
    # E8 (Beispiel 19): eine Ablage im alten Format (Ereignisse mit `zeile`,
    # ein Halter und ein Wartender vom alten Programm-Stand) bleibt fuer den
    # alten Stand lesbar; der neue Stand gibt frei, uebergibt an den lebenden
    # Wartenden und sendet keine alte Zeile nach.
    a, b = w.session(), w.session()
    halter_a = {'pid': a.pid, 'start': psutil.Process(a.pid).create_time()}
    halter_b = {'pid': b.pid, 'start': psutil.Process(b.pid).create_time()}
    old_events = [
        {'nr': 1, 'stelle': 'bau', 'ticket': 4567, 'paket': '', 'halter': halter_a,
         'aufruf': {'pid': 9001, 'start': 1.0}, 'seit': '2026-12-24T10:00:00+00:00',
         'zustand': 'belegt', 'zeit': '2026-12-24T10:00:00+00:00', 'ereignis': 'belegt',
         'rechner': 'altrechner',
         'zeile': 'Rechner altrechner Stelle bau belegt (#4567) \u2014 bauplatz'},
        {'nr': 2, 'stelle': 'bau', 'ticket': 4505, 'paket': 'P9', 'halter': halter_b,
         'aufruf': {'pid': 9002, 'start': 1.0}, 'seit': '2026-12-24T10:00:01+00:00',
         'zustand': 'wartet', 'zeit': '2026-12-24T10:00:01+00:00', 'ereignis': 'wartet',
         'rechner': 'altrechner',
         'zeile': 'Rechner altrechner Stelle bau wartet (#4505, P9) \u2014 bauplatz'},
    ]
    state = {
        'nummern': {'bau': 2, 'gui': 0, 'mess': 0},
        'eintraege': [
            {'nr': 1, 'stelle': 'bau', 'ticket': 4567, 'paket': '', 'halter': halter_a,
             'aufruf': {'pid': 9001, 'start': 1.0},
             'seit': '2026-12-24T10:00:00+00:00', 'zustand': 'belegt'},
            {'nr': 2, 'stelle': 'bau', 'ticket': 4505, 'paket': 'P9', 'halter': halter_b,
             'aufruf': {'pid': 9002, 'start': 1.0},
             'seit': '2026-12-24T10:00:01+00:00', 'zustand': 'wartet'},
        ],
        'ereignisse': old_events,
    }
    w.store.mkdir()
    (w.store / 'zustand.json').write_text(json.dumps(state), encoding='utf-8')
    (w.store / 'ereignisse.jsonl').write_text(
        ''.join(json.dumps(e) + '\n' for e in old_events), encoding='utf-8')
    rc, out, err = w.run(a, 'freigeben', 'bau')
    assert rc == 0, (out, err)
    view = w.show()['bau']
    assert view['halter']['ticket'] == 4505 and view['halter']['nr'] == 2
    assert view['wartende'] == []
    # Oberste Schluessel unveraendert: alter und neuer Stand teilen die Ablage.
    state2 = w.zustand()
    assert set(state2) == {'nummern', 'eintraege', 'ereignisse'}
    assert set(state2['nummern']) == {'bau', 'gui', 'mess'}
    # Alte Ereignisse stehen unveraendert im Protokoll (ihre `zeile` bleibt
    # lesbar); die neuen Ereignisse tragen keine Zeile, und gesendet wurde nie.
    events = w.events()
    assert events[:2] == old_events
    # Beispiel 19 verlangt die Uebergabe an B und kein Nachsenden alter Zeilen,
    # nicht eine festgeschriebene Ereignisfolge.
    assert any(e['ereignis'] == 'belegt' and e.get('uebergeben')
               and e['ticket'] == 4505 for e in events[2:])
    assert all('zeile' not in e for e in events[2:])
    assert w.sent_lines() == [], w.sent_lines()
    assert not w.sent.exists()
