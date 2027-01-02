"""RPC-Systemgrenze ersetzt; niemals pi oder echte Anmeldedaten starten."""
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path

import pytest

with pytest.MonkeyPatch.context() as importe:
    importe.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import commandcode_kontingent as cc

JETZT = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
TEXT = '''Credits
  Remaining: $0.10 of $182.13
  Used: $182.03
  100% used
Sources: monthly $0.00 / purchased $0.10
Plan: individual goat (active) · renews Jan 16 (17d)

Usage (billing period)
  Cost: $182.03
  Requests: 140,027
  Tokens: 17.6B

Account
  KONTONAME ZUGANGSWERT

Usage windows:
  5-hour: 0.00 / 14.00 credits (0% used) (resets soon)
  Weekly: 0.00 / 35.00 credits (0% used) (resets soon)

Full detail: https://commandcode.ai/usage
'''


@pytest.fixture
def rpc(monkeypatch):
    daten = dict(text=TEXT, art='info', kaputt=False, beendet=[], gestartet=[],
                 events=None, gelesen=[], empfangen=[])
    original_queue = cc.queue.Queue
    class Ereignisse(original_queue):
        def get(self, *args, **kw):
            wert = super().get(*args, **kw)
            daten['empfangen'].append(wert)
            return wert
    monkeypatch.setattr(cc.queue, 'Queue', Ereignisse)
    class Prozess:
        def __init__(self, argv, **kw):
            daten['gestartet'].append((argv, kw))
            if daten['kaputt']:
                raise OSError('KONTONAME ZUGANGSWERT')
            self.returncode = None
            self.stdin = io.StringIO()
            events = daten['events']
            if events is None:
                events = [dict(type='extension_ui_request', method='notify',
                               notifyType=daten['art'], message=daten['text'])]
            class Ausgabe(io.StringIO):
                def __next__(self):
                    zeile = super().__next__()
                    daten['gelesen'].append(json.loads(zeile))
                    return zeile
            self.stdout = Ausgabe(''.join(json.dumps(e) + '\n' for e in events))
        def poll(self):
            return self.returncode
        def kill(self):
            self.returncode = -9
        def wait(self, timeout=None):
            assert timeout is not None
            return self.returncode
    monkeypatch.setattr(cc.cli_adapter, '_resolve_bin', lambda name: ('node', 'pi.js'))
    monkeypatch.setattr(cc.subprocess, 'Popen', Prozess)
    def beenden(proc):
        daten['befehl'] = json.loads(proc.stdin.getvalue())
        daten['beendet'].append(proc)
        proc.returncode = -9
    monkeypatch.setattr(cc.cli_adapter, '_kill_tree', beenden)
    return daten


@pytest.mark.parametrize('vorlauf', [False, True])
def test_volle_ausgabe_wird_zu_zeilen(rpc, vorlauf):
    if vorlauf:
        rpc['events'] = [
            dict(type='response', id='anderer', success=False),
            dict(type='response', id='q', success=True, data=dict(disposition='handled')),
            dict(type='extension_ui_request', method='notify', notifyType='info',
                 message='KONTONAME ZUGANGSWERT'),
            dict(type='extension_ui_request', method='notify', notifyType='info', message=TEXT)]
    wert = cc.lesen(jetzt=JETZT)
    assert wert['hinweis'] == ''
    assert wert['anbieter'] == [
        dict(anbieter='Command Code', fenster='Monat', prozent=100,
             stand=JETZT.isoformat(), reset='2027-01-16T23:59:59.999999+00:00'),
        dict(anbieter='Command Code', fenster='Woche', prozent=0,
             stand=JETZT.isoformat(), reset=(JETZT + timedelta(days=7)).isoformat())]
    assert wert['kurze_fenster'] == [dict(anbieter='Command Code', fenster='5 Stunden',
        prozent=0, stand=JETZT.isoformat(), reset=(JETZT + timedelta(hours=5)).isoformat())]
    argv, kw = rpc['gestartet'][0]
    # Nur tragende Optionen, nicht ihre Reihenfolge oder Zusatzoptionen festlegen.
    assert argv[argv.index('--mode') + 1] == 'rpc'
    assert {'--no-session', '--no-context-files', '--no-extensions', '--no-mcp'} <= set(argv)
    assert argv[argv.index('--extension') + 1] == cc.cli_adapter.PI_COMMANDCODE_ERWEITERUNG
    assert rpc['befehl'] == dict(id='q', type='prompt', message='/commandcode-quota')
    assert kw['stderr'] == cc.subprocess.DEVNULL
    assert len(rpc['beendet']) == 1


def test_ausgabe_traegt_nie_konto_oder_zugangswert(rpc, capsys):
    wert = cc.lesen(jetzt=JETZT)
    assert cc.main(['--json']) == 0
    aus = json.dumps(wert) + ''.join(capsys.readouterr())
    for verboten in ('KONTONAME', 'ZUGANGSWERT', 'individual goat', 'Full detail', '$182'):
        assert verboten not in aus


@pytest.mark.parametrize('fehler', ['start', 'error', 'warning', 'ungueltig', 'timeout'])
def test_ausfall_liefert_ungewiss_ohne_rohtext(rpc, monkeypatch, capsys, fehler):
    if fehler == 'start':
        rpc['kaputt'] = True
    elif fehler == 'ungueltig':
        rpc['text'] = 'KONTONAME ZUGANGSWERT'
    elif fehler == 'timeout':
        monkeypatch.setattr(cc, 'WARTEZEIT_S', 0)
    else:
        rpc['art'] = fehler
    wert = cc.lesen(jetzt=JETZT)
    assert wert['hinweis'] == cc.FEHLER
    assert wert['anbieter'][0]['prozent'] is None
    assert wert['anbieter'][0]['stand'] == JETZT.isoformat()
    assert cc.main(['--json']) == 1
    aus = json.dumps(wert) + ''.join(capsys.readouterr())
    assert 'KONTONAME' not in aus and 'ZUGANGSWERT' not in aus


@pytest.mark.parametrize('reset,used,stunden', [
    ('in 42m', '1.00', .7), ('in 3h 20m', '1.00', 10/3),
    ('in 3h', '1.00', 3), ('in 1 day', '1.00', 48),
    ('in 3 days', '1.00', 96), ('soon', '1.00', None),
    (None, '0.00', 5), (None, '1.00', None)])
def test_reset_liest_spaeteste_zeit(rpc, reset, used, stunden):
    suffix = '' if reset is None else ' (resets ' + reset + ')'
    rpc['text'] = TEXT.replace('0.00 / 14.00 credits (0% used) (resets soon)',
                               used + ' / 14.00 credits (7% used)' + suffix)
    z = cc.lesen(jetzt=JETZT)['kurze_fenster'][0]
    assert z['reset'] == (None if stunden is None else
                          (JETZT + timedelta(hours=stunden)).isoformat())


@pytest.mark.parametrize('teil', ['credits', 'usage', 'credits, subscription, usage'])
def test_fehlender_teil_verwirft_monatsprozent(rpc, teil):
    rpc['text'] = TEXT + '\nUnavailable: ' + teil
    assert cc.lesen(jetzt=JETZT)['anbieter'][0]['prozent'] is None


# Audit-Korrektur der Fachanforderung, keine Gruen-Reparatur: today ist
# erreicht; eine unpassende Tagesdistanz darf kein neues Jahr erfinden.
@pytest.mark.parametrize('datum,jetzt,reset', [
    ('renews Dec 31 (today)', JETZT, None),
    ('renewed Dec 30', JETZT, None),
    ('renews Jan 16 (17d)', datetime(2027, 1, 17, tzinfo=timezone.utc), None)])
def test_verlaengerung_und_jahreswechsel(rpc, datum, jetzt, reset):
    rpc['text'] = TEXT.replace('renews Jan 16 (17d)', datum)
    assert cc.lesen(jetzt=jetzt)['anbieter'][0]['reset'] == reset


@pytest.mark.parametrize('prozent,erwartet', [('99.4', 99.4), ('99.5', 100), ('100', 100)])
def test_rundung_gilt_ab_99_5_als_voll(rpc, prozent, erwartet):
    rpc['text'] = TEXT.replace('  100% used', '  ' + prozent + '% used')
    assert cc.lesen(jetzt=JETZT)['anbieter'][0]['prozent'] == erwartet


@pytest.mark.parametrize('prozent', ['-1', '101'])
@pytest.mark.parametrize('fenster', ['Monat', 'Woche', '5 Stunden'])
def test_ungueltige_prozente_werden_nicht_voll_gerundet(rpc, prozent, fenster):
    """Audit d0a267c1: 101 bleibt voll; nur negative Parserwerte fehlen.

    Fachkorrektur statt Abschwaechung: Ueberzug darf die Leer-Sperre nicht
    aufheben; Rundung ab 99,5 bleibt unveraendert (Stand a3da51f5).
    """
    if fenster == 'Monat':
        rpc['text'] = TEXT.replace('  100% used', '  ' + prozent + '% used')
    elif fenster == 'Woche':
        rpc['text'] = TEXT.replace('35.00 credits (0% used)', '35.00 credits (' + prozent + '% used)')
    else:
        rpc['text'] = TEXT.replace('14.00 credits (0% used)', '14.00 credits (' + prozent + '% used)')
    wert = cc.lesen(jetzt=JETZT)
    zeilen = wert['anbieter'] if fenster != '5 Stunden' else wert['kurze_fenster']
    ziel = [z for z in zeilen if z['fenster'] == fenster]
    if prozent == '101':
        assert len(ziel) == 1 and ziel[0]['prozent'] == 100
    else:
        assert all(z['prozent'] is None for z in ziel)


@pytest.mark.parametrize('datum,jetzt,reset', [
    ('Dec 31 (today)', JETZT, None),
    ('Jan 1 (1d)', JETZT, '2027-01-01T23:59:59.999999+00:00'),
    ('Dec 31 (365d)', JETZT, '2027-12-31T23:59:59.999999+00:00'),
    ('Jan 1 (365d)', JETZT, None),
    ('Feb 29 (1d)', datetime(2027, 2, 28, 12, tzinfo=timezone.utc), None),
    ('Feb 29 (1d)', datetime(2028, 2, 28, 12, tzinfo=timezone.utc),
     '2028-02-29T23:59:59.999999+00:00'),
    ('Dec 31 (1d)', JETZT, '2026-12-31T23:59:59.999999+00:00')])
def test_today_ist_erreicht_und_jahr_folgt_der_tagesangabe(rpc, datum, jetzt, reset):
    rpc['text'] = TEXT.replace('Jan 16 (17d)', datum)
    wert = cc.lesen(jetzt=jetzt)
    assert wert['hinweis'] == ''  # Auch 29. Februar verwirft nicht die anderen Zahlen.
    assert wert['anbieter'][0]['reset'] == reset
    assert wert['kurze_fenster'][0]['prozent'] == 0


@pytest.mark.parametrize('fall', ['baum_haengt', 'baum_wirft', 'lebt', 'leser_haengt', 'kill_wirft'])
def test_aufraeumen_haengt_nie_und_beendet_prozess(rpc, monkeypatch, capsys, fall):
    # Systemgrenzen statt interner Thread-Namen; Events loesen alle Helfer
    # auch bei rotem Test wieder aus. Kurze Budget-Naht, keine feste Wartezeit.
    import threading
    import time
    freigabe = threading.Event()
    baum_fertig = threading.Event()
    leser_fertig = threading.Event()
    kills, prozesse = [], []
    popen = cc.subprocess.Popen
    def starten(*args, **kw):
        proc = popen(*args, **kw)
        prozesse.append(proc)
        if fall == 'leser_haengt':
            original = proc.stdout
            class Ausgabe:
                def __iter__(self):
                    try:
                        yield from original
                        assert freigabe.wait(2), 'Testfreigabe fehlt'
                    finally:
                        leser_fertig.set()
                def close(self):
                    original.close()
            proc.stdout = Ausgabe()
        def kill():
            kills.append(proc)
            if fall == 'kill_wirft':
                raise OSError('KONTONAME ZUGANGSWERT')
            proc.returncode = -9
        proc.kill = kill
        return proc
    def baum(proc):
        try:
            if fall == 'baum_haengt':
                assert freigabe.wait(2), 'Testfreigabe fehlt'
            if fall == 'baum_wirft':
                raise OSError('KONTONAME ZUGANGSWERT')
            # Erfolgloses taskkill ohne Fehlermeldung.
        finally:
            baum_fertig.set()
    monkeypatch.setattr(cc.subprocess, 'Popen', starten)
    monkeypatch.setattr(cc.cli_adapter, '_kill_tree', baum)
    monkeypatch.setattr(cc, 'AUFRAEUMZEIT_S', .1)
    anfang = time.monotonic()
    try:
        wert = cc.lesen(jetzt=JETZT)
        assert time.monotonic() - anfang < 1  # Deckel mit Scheduler-Reserve.
        assert kills == prozesse and len(kills) == 1
        assert prozesse[0].poll() is not None or fall == 'kill_wirft'
        assert wert['hinweis'] == ''
        assert wert['anbieter'][0]['prozent'] == 100
        aus = json.dumps(wert) + ''.join(capsys.readouterr())
        assert 'KONTONAME' not in aus and 'ZUGANGSWERT' not in aus
    finally:
        freigabe.set()
        assert baum_fertig.wait(2), 'Aufraeumhelfer blieb stehen'
        if fall == 'leser_haengt':
            assert leser_fertig.wait(2), 'Leser blieb stehen'


@pytest.mark.parametrize('windows', [False, True])
def test_start_ohne_schluessel_und_ohne_fenster(rpc, monkeypatch, windows):
    import start_hilfe
    # Nur selbst gesetzte Attrappenwerte; keine echten Umgebungswerte lesen.
    monkeypatch.setattr(cc.os, 'environ', {'PATH': 'probe', 'PRIVATE_API_KEY': 'NICHT_ERBEN'})
    monkeypatch.setattr(start_hilfe, '_NT', windows)
    wert = cc.lesen(jetzt=JETZT)
    assert wert['hinweis'] == ''
    _, kw = rpc['gestartet'][0]
    assert kw['env'] == {'PATH': 'probe'}
    assert kw.get('creationflags', 0) == (start_hilfe.CREATE_NO_WINDOW if windows else 0)
    assert kw['start_new_session'] == (cc.os.name != 'nt')


@pytest.mark.parametrize('disposition', ['started', 'queued'])
def test_unbekannter_befehl_startet_keinen_modelllauf(rpc, disposition):
    rpc['events'] = [dict(type='response', id='q', success=True,
                          data=dict(disposition=disposition)),
                     dict(type='extension_ui_request', method='notify',
                          notifyType='info', message=TEXT)]
    wert = cc.lesen(jetzt=JETZT)
    assert wert['hinweis'] == cc.FEHLER
    assert wert['anbieter'][0]['prozent'] is None
    assert len(rpc['empfangen']) == 1, 'Nach Modellstart weiter ausgewertet'
    assert '--no-tools' in rpc['gestartet'][0][0]
    assert rpc['beendet'][0].poll() is not None


@pytest.mark.parametrize('event', [
    dict(type='response', id='q', success=False, error='KONTONAME ZUGANGSWERT'),
    dict(type='extension_error', error='KONTONAME ZUGANGSWERT')])
def test_absage_beendet_sofort(rpc, event, capsys):
    rpc['events'] = [event, dict(type='extension_ui_request', method='notify',
                                notifyType='info', message=TEXT)]
    wert = cc.lesen(jetzt=JETZT)
    assert wert['hinweis'] == cc.FEHLER
    assert len(rpc['empfangen']) == 1, 'Nach Absage weiter ausgewertet'
    assert rpc['beendet'][0].poll() is not None
    aus = json.dumps(wert) + ''.join(capsys.readouterr())
    assert 'KONTONAME' not in aus and 'ZUGANGSWERT' not in aus


def test_gelesene_zahlen_bleiben_bei_aufraeumfehler(rpc, monkeypatch, capsys):
    def kaputt(proc):
        raise OSError('KONTONAME ZUGANGSWERT')
    monkeypatch.setattr(cc.cli_adapter, '_kill_tree', kaputt)
    wert = cc.lesen(jetzt=JETZT)
    assert wert['hinweis'] == ''
    assert wert['anbieter'][0]['prozent'] == 100
    assert wert['anbieter'][0]['reset'] is not None
    aus = capsys.readouterr()
    assert aus.out == ''
    assert aus.err == 'Prozess-Ende nicht bestaetigt\n'


def test_blockiertes_stdin_haelt_lesegrenze_ein(rpc, monkeypatch, capsys):
    import threading
    import time
    schreibt = threading.Event()
    freigabe = threading.Event()
    fertig = threading.Event()
    prozesse = []
    popen = cc.subprocess.Popen
    class Eingabe(io.StringIO):
        def write(self, text):
            schreibt.set()
            try:
                assert freigabe.wait(2), 'Testfreigabe fehlt'
                return super().write(text)
            finally:
                fertig.set()
    def starten(*args, **kw):
        proc = popen(*args, **kw)
        proc.stdin = Eingabe()
        prozesse.append(proc)
        return proc
    def beenden(proc):
        proc.kill()
        freigabe.set()
    monkeypatch.setattr(cc.subprocess, 'Popen', starten)
    monkeypatch.setattr(cc.cli_adapter, '_kill_tree', beenden)
    monkeypatch.setattr(cc, 'WARTEZEIT_S', .05)
    monkeypatch.setattr(cc, 'AUFRAEUMZEIT_S', .1)
    anfang = time.monotonic()
    try:
        wert = cc.lesen(jetzt=JETZT)
        assert time.monotonic() - anfang < 1  # Deckel mit Scheduler-Reserve.
        assert schreibt.is_set()
        assert wert['hinweis'] == cc.FEHLER
        assert prozesse[0].poll() is not None
        assert 'KONTONAME' not in json.dumps(wert) + ''.join(capsys.readouterr())
    finally:
        freigabe.set()
        assert fertig.wait(2), 'Schreiber blieb stehen'


def test_leerer_topf_gibt_keine_monatszahl(rpc):
    rpc['text'] = TEXT.replace('Remaining: $0.10 of $182.13',
                               'Remaining: $0.00 of $0.00').replace('  100% used', '  0% used')
    wert = cc.lesen(jetzt=JETZT)
    assert wert['anbieter'][0]['prozent'] is None
    assert wert['anbieter'][1]['prozent'] == 0
    assert wert['kurze_fenster'][0]['prozent'] == 0


def test_verbrauch_ohne_abrechnungszeitraum_gibt_keine_monatszahl(rpc):
    rpc['text'] = TEXT.replace('Usage (billing period)', 'Usage')
    wert = cc.lesen(jetzt=JETZT)
    assert wert['anbieter'][0]['prozent'] is None
    assert wert['anbieter'][1]['prozent'] == 0
    assert wert['kurze_fenster'][0]['prozent'] == 0
