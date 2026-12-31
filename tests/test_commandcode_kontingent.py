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
    daten = dict(text=TEXT, art='info', kaputt=False, beendet=[], gestartet=[])
    class Prozess:
        def __init__(self, argv, **kw):
            daten['gestartet'].append((argv, kw))
            if daten['kaputt']:
                raise OSError('KONTONAME ZUGANGSWERT')
            self.returncode = None
            self.stdin = io.StringIO()
            self.stdout = io.StringIO(json.dumps(dict(type='extension_ui_request',
                method='notify', notifyType=daten['art'], message=daten['text'])) + '\n')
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


def test_volle_ausgabe_wird_zu_zeilen(rpc):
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
def test_aufraeumen_haengt_nie_und_beendet_prozess(rpc, monkeypatch, fall):
    # Nur die OS-/Thread-Grenze simulieren: kein sleep, kein echter Prozess.
    joins, kills, prozesse = [], [], []
    popen = cc.subprocess.Popen
    def starten(*args, **kw):
        proc = popen(*args, **kw)
        prozesse.append(proc)
        def kill():
            kills.append(proc)
            if fall == 'kill_wirft':
                raise OSError('KONTONAME ZUGANGSWERT')
            proc.returncode = -9
        proc.kill = kill
        return proc
    def baum(proc):
        if fall == 'baum_wirft':
            raise OSError('KONTONAME ZUGANGSWERT')
        # Simuliert ein erfolgloses taskkill, das selbst keinen Fehler meldet.
    class Thread:
        def __init__(self, *, target, daemon):
            self.target = target
            self.name = target.__name__
            self.lebendig = False
        def start(self):
            if self.name != 'baum_beenden':
                self.target()
            elif fall == 'baum_haengt':
                self.lebendig = True
            else:
                self.target()
            if self.name == 'pump' and fall == 'leser_haengt':
                self.lebendig = True
        def join(self, timeout=None):
            assert timeout is not None, 'Unbegrenztes join'
            assert 0 <= timeout <= 5
            joins.append(timeout)
        def is_alive(self):
            return self.lebendig
    monkeypatch.setattr(cc.subprocess, 'Popen', starten)
    monkeypatch.setattr(cc.cli_adapter, '_kill_tree', baum)
    monkeypatch.setattr(cc.threading, 'Thread', Thread)
    wert = cc.lesen(jetzt=JETZT)
    assert kills == prozesse and len(kills) == 1
    assert joins
    assert prozesse[0].poll() is not None or fall == 'kill_wirft'
    if fall in ('baum_haengt', 'baum_wirft', 'leser_haengt', 'kill_wirft'):
        assert wert['hinweis'] == cc.FEHLER
    if fall == 'leser_haengt':
        assert not prozesse[0].stdout.closed
    assert 'KONTONAME' not in json.dumps(wert)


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


def test_verbrauch_ohne_abrechnungszeitraum_gibt_keine_monatszahl(rpc):
    rpc['text'] = TEXT.replace('Usage (billing period)', 'Usage')
    wert = cc.lesen(jetzt=JETZT)
    assert wert['anbieter'][0]['prozent'] is None
    assert wert['anbieter'][1]['prozent'] == 0
    assert wert['kurze_fenster'][0]['prozent'] == 0
