"""W13 E3: namenlose Quellen-Fixtures; kein echtes Orca, kein Home-Zugriff.

Gefangene Fehler vor RED: Konten/Anbieter falsch, Fremdformat als Zahl,
Default falsch zugeordnet, Reset als Null, private Rohfelder, fehlender Anschluss.
"""
from copy import deepcopy
from datetime import datetime
import json
from zoneinfo import ZoneInfo

import cockpit_erzeuger as ce
import cockpit_quellen as cq
import pytest

ZONE = ZoneInfo('Europe/Berlin')
JETZT = datetime(2026, 12, 21, 5, 19, tzinfo=ZONE)
IDS = ('936dce7b-anonym', '233eed11-anonym', 'bb420c33-anonym')


def zeit(text):
    return datetime.fromisoformat('2026-' + text).replace(tzinfo=ZONE).timestamp()


def punkt(text, prozent, reset):
    return [zeit(text), prozent, zeit(reset)]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    reihen = {}
    for ident, punkte in zip(IDS, (
        [punkt('12-13T22:20', 100, '12-17T08:00'),
         punkt('12-20T23:45', 100, '12-24T08:00'), punkt('12-21T01:30', 100, '12-24T08:00')],
        [punkt('12-11T18:17', 100, '12-15T20:00'),
         punkt('12-18T17:10', 100, '12-22T20:00'), punkt('12-18T19:05', 100, '12-22T20:00')],
        [punkt('12-16T20:32', 100, '12-19T10:00'), punkt('12-21T02:22', 8, '12-26T10:00')],
    )):
        reihen[f'local|claude|{ident}|weekly'] = dict(windowMinutes=10080, points=punkte)
    reihen['local|claude|default|weekly'] = dict(windowMinutes=10080, points=[
        punkt('12-21T01:31', 100, '12-24T08:00'),
        punkt('12-18T19:05', 100, '12-22T20:00'), punkt('12-21T02:22', 8, '12-26T10:00')])
    for provider, window in (('codex', 'weekly'), ('opencode-go', 'weekly'),
                             ('opencode-go', 'monthly'), ('antigravity', 'gemini-weekly')):
        reihen[f'local|{provider}|default|{window}'] = dict(windowMinutes=10080,
            points=[punkt('12-20T03:40', 23, '12-26T22:58')])
    def stand(wert, reset):
        return dict(status='ok', error=None, updatedAt=zeit('12-21T04:00') * 1000,
                    weekly=dict(usedPercent=wert, windowMinutes=10080, resetsAt=zeit(reset)*1000))
    rates = dict(claude=stand(21, '12-26T10:00'), codex=stand(22, '12-26T22:58'),
                 opencodeGo=stand(0, '12-28T01:00'), antigravity=stand(99, '12-21T22:27'))
    rates['opencodeGo']['monthly'] = dict(usedPercent=100, windowMinutes=43200,
                                         resetsAt=zeit('12-30T01:00')*1000)
    rates['antigravity']['buckets'] = [dict(id='gemini-weekly', usedPercent=100,
                                           resetsAt=zeit('12-21T22:27')*1000)]
    rates['inactiveClaudeAccounts'] = [dict(accountId=IDS[0], rateLimits=stand(100, '12-24T08:00')),
        dict(accountId=IDS[1], rateLimits=dict(status='error', error='Sign in again to use this account.',
                                             weekly=None, updatedAt=zeit('12-21T04:00')*1000))]
    antwort = dict(result=dict(rateLimits=rates, claude=dict(activeAccountId=IDS[2],
        accounts=[{'id': ident} for ident in (*IDS, 'abcd-anonym')])))
    datei = tmp_path / 'readings.json'
    roh = dict(version=1, series=reihen)
    aufrufe = []
    def lesen(daten=None, kommando=None, jetzt=JETZT, *, verlauf_text=None,
              kommando_text=None, fehlt=False, returncode=0, prozessfehler=None):
        datei.write_text(json.dumps(roh if daten is None else daten)
                         if verlauf_text is None else verlauf_text, encoding='utf-8')
        import cockpit_orca_limits as limits
        monkeypatch.setattr(limits, 'VERLAUF_PFAD', tmp_path / 'fehlt.json' if fehlt else datei)
        monkeypatch.setattr(limits, '_orca_weg', lambda: ['orca-fixture'])
        def lauf(args, **kw):
            from subprocess import CompletedProcess
            aufrufe.append(args)
            assert args == ['orca-fixture', 'account', 'list', '--json']
            assert kw['timeout'] == limits.ORCA_SEKUNDEN
            assert kw['stderr'] == limits.subprocess.DEVNULL
            assert kw['stdout'].fileno() >= 0  # Ausgabe-Datei, kein geerbtes Rohr.
            if prozessfehler is not None:
                raise prozessfehler
            text = json.dumps(antwort if kommando is None else kommando) if kommando_text is None else kommando_text
            kw['stdout'].write(text.encode('utf-8') if isinstance(text, str) else text)
            return CompletedProcess(args, returncode)
        # Neue Prozessgrenze: quellprozess selbst wird im Huellen-Test real geprueft.
        monkeypatch.setattr('cockpit_orca_limits.quellprozess', lauf)
        return limits.lesen(jetzt=jetzt)
    return roh, antwort, lesen, aufrufe


# E5 notwendigkeit: muss. Schreibstellen: Leser, Bewertung, drei Testdateien,
# SCRIPTS.md. Abhaengigkeiten: lesen -> Cockpit (Werte unveraendert) und
# kontingent_stand -> Wahl; _verlauf -> lauf_kosten (Opt-in unveraendert).
# Weitere Schreibstellen: leer. Keine weiteren Aufrufe, Cache oder Merker-Aenderung.
def test_w16_kommando_frist_mit_offener_kind_ausgabe(tmp_path):
    # Beispiel 28; Nachbar: test_w16_konten_zahl_und_anzeige hat nur einen Timeout-Stub.
    # V1: ein Hüllen-Test fuer Windows-Rohre/Prozessbaum ist hier noetig.
    # 1 s = Test-Naht fuer die Produktfrist; 10 s = aeusserer Haenger-Schutz,
    # endet am alten Windows-Code rot und raeumt ausschliesslich eigene Kinder auf.
    import sys
    import cockpit_orca_limits as limits
    from pathlib import Path
    kind = 'import threading; threading.Event().wait()'
    huelle = ('import subprocess,sys,threading; '
              f'subprocess.Popen([sys.executable,"-c",{kind!r}]); '
              'print("bereit",flush=True); threading.Event().wait()')
    probe = ('import sys,subprocess; '
             f'sys.path.insert(0,{str(Path(limits.__file__).parent)!r}); '
             'import cockpit_orca_limits as m; '
             f'm._orca_weg=lambda: [sys.executable,"-c",{huelle!r}]' + chr(10) +
             'try: m._kommando(sekunden=1)' + chr(10) +
             'except subprocess.TimeoutExpired: print("Frist eingehalten")' + chr(10) +
             'else: raise AssertionError("Timeout fehlt")')
    with (tmp_path / 'probe.txt').open('w+b') as aus:
        p = ce.quellprozess([sys.executable, '-c', probe], stdout=aus,
                           stderr=aus, timeout=10)
        aus.seek(0)
        text = aus.read().decode('utf-8')
    assert p.returncode == 0, text
    assert 'Frist eingehalten' in text


def test_w16_konten_zahl_und_anzeige(welt, monkeypatch):
    import cockpit_orca_limits as limits
    from subprocess import TimeoutExpired
    kommando = limits._kommando
    _, antwort, lesen, _ = welt
    # Unbekannte, aber gelistete Kennung: _konto liefert den vollen Schluessel
    # 'Konto abcd'; nur die Anzeige darf dieses Praefix einmal entfernen.
    antwort['result']['claude']['activeAccountId'] = 'abcd-anonym'
    aus = lesen()
    assert any(z['name'].startswith('Claude-Konto abcd') for z in aus['kachel']['konten'])
    vorher = deepcopy(aus['konten'])
    assert all('Konto Konto' not in z['name'] for z in aus['kachel']['tatsache']['zeilen'])
    assert all('Claude-Konto Konto' not in z['name'] for z in aus['kachel']['konten'])
    assert lesen()['konten'] == vorher
    monkeypatch.setattr(limits, '_kommando', lambda **kw: json.dumps(antwort))
    assert limits.konten_zahl() == 4
    def fehler(**kw):
        raise TimeoutExpired('fixture', 10)
    monkeypatch.setattr(limits, '_kommando', fehler)
    assert limits.konten_zahl() is None
    # Echter Kommando-Helfer, nur die Prozessgrenze ist ersetzt: eigene 10-s-Frist.
    from subprocess import CompletedProcess
    def prozess(args, **kw):
        assert kw['timeout'] == limits.KONTEN_FRIST_S == 10
        kw['stdout'].write(json.dumps(antwort).encode('utf-8'))
        return CompletedProcess(args, 0)
    monkeypatch.setattr(limits, '_kommando', kommando)
    monkeypatch.setattr(limits, '_orca_weg', lambda: ['orca-fixture'])
    monkeypatch.setattr(limits, 'quellprozess', prozess)
    assert limits.konten_zahl() == 4
    monkeypatch.setattr(limits, '_kommando', lambda **kw: '{')
    assert limits.konten_zahl() is None


@pytest.mark.parametrize('kommando_aktiv', [False, True])
def test_e5_kurze_fenster_eigenes_feld(welt, kommando_aktiv):
    import cockpit_orca_limits as limits
    roh, antwort, lesen, aufrufe = welt
    vorher = lesen()
    verlauf_vorher = limits._verlauf(roh)
    for provider, window in (('codex', 'session'), ('opencode-go', 'session'),
                             ('antigravity', 'gemini-5h')):
        roh['series'][f'local|{provider}|default|{window}'] = dict(
            windowMinutes=300, points=[punkt('12-21T04:30', 100, '12-21T08:00')])
    if kommando_aktiv:
        rates = antwort['result']['rateLimits']
        for provider in ('codex', 'opencodeGo', 'antigravity'):
            rates[provider]['updatedAt'] = zeit('12-21T04:00') * 1000
            wert = dict(usedPercent=40, windowMinutes=300,
                        resetsAt=zeit('12-21T07:00') * 1000)
            if provider == 'antigravity':
                rates[provider]['buckets'].append(dict(id='gemini-5h', **wert))
            else:
                rates[provider]['session'] = wert
        # Kommandostand juenger als Verlauf: prueft session und Agy-Bucket real.
        for row in list(roh['series'].values())[-3:]:
            row['points'][0][0] = zeit('12-21T03:30')
    aus = lesen()
    assert aus['lesbar']
    assert [z['anbieter'] for z in aus['kurze_fenster']] == [
        'ChatGPT/Codex', 'opencode-go', 'Agy (Gemini)']
    assert all(z['fenster'] == '5 Stunden' for z in aus['kurze_fenster'])
    assert [z['prozent'] for z in aus['kurze_fenster']] == [40 if kommando_aktiv else 100] * 3
    for feld in ('anbieter', 'konten', 'tatsache', 'kachel'):
        assert aus[feld] == vorher[feld]
    assert limits._verlauf(roh) == verlauf_vorher  # Trace liest keine kurzen Reihen.
    assert len(aufrufe) == 2  # Genau ein Abruf pro lesen().


def test_e5_kurzes_fenster_fehlt_ist_unbekannt(welt):
    roh, antwort, lesen, _ = welt
    antwort['result']['rateLimits']['codex']['session'] = None
    aus = lesen()
    assert len(aus['kurze_fenster']) == 3
    assert all(z['prozent'] is None and z['text'] == 'unbekannt'
               for z in aus['kurze_fenster'])
    # Ohne Reset begrenzt das belegte windowMinutes=300 das Alter, nicht 7 Tage.
    key = 'local|opencode-go|default|session'
    roh['series'][key] = dict(windowMinutes=300, points=[[zeit('12-20T23:00'), 100, None]])
    assert lesen()['kurze_fenster'][1]['prozent'] is None
    roh['series'][key]['points'] = [[zeit('12-21T04:00'), 100, None]]
    assert lesen()['kurze_fenster'][1]['prozent'] == 100
    assert lesen(fehlt=True)['kurze_fenster'] == []


# Nachtrag E5 notwendigkeit: muss. Schreibstellen: dieser Test, Leser,
# kontingent_stand und dessen Test; weitere Schreibstellen: leer.
# lesen -> Cockpit/Kontingent-Wahl; _verlauf -> Kosten-Trace bleibt opt-in.
@pytest.mark.parametrize('provider,window,cmd', [
    ('codex', 'session', 'codex'), ('opencode-go', 'session', 'opencodeGo'),
    ('antigravity', 'gemini-5h', 'antigravity')])
@pytest.mark.parametrize('defekt', ['null', 'punkt', 'liste', 'reihe', 'doppelt'])
@pytest.mark.parametrize('gute_seite', [False, True])
def test_e5_kaputtes_kurzes_fenster_laesst_lange_lesbar(
        welt, provider, window, cmd, defekt, gute_seite):
    roh, antwort, lesen, aufrufe = welt
    vorher = lesen()
    daten, kommando = deepcopy(roh), deepcopy(antwort)
    key = f'local|{provider}|default|{window}'
    rate = kommando['result']['rateLimits'][cmd]
    wert = dict(usedPercent=40, resetsAt=zeit('12-21T08:00') * 1000)

    def setze(w):
        if provider == 'antigravity':
            rate['buckets'].append(dict(id=window, **w))
        else:
            rate[window] = w

    if defekt in ('null', 'doppelt'):
        if gute_seite:
            daten['series'][key] = dict(points=[punkt('12-21T04:30', 40, '12-21T08:00')])
        if defekt == 'doppelt' and provider == 'antigravity':
            setze(wert)
            setze(wert)
        else:
            setze(dict(wert, usedPercent=None))
    else:
        # Ein guter Punkt vor dem kaputten darf nicht als Teilreihe bleiben.
        daten['series'][key] = (
            None if defekt == 'reihe' else dict(points={} if defekt == 'liste' else [
                punkt('12-21T04:30', 99, '12-21T08:00'), [1, None, None]]))
        if gute_seite:
            setze(wert)
    aus = lesen(daten, kommando)
    assert aus['lesbar']
    for feld in ('anbieter', 'konten', 'tatsache', 'kachel'):
        assert aus[feld] == vorher[feld]
    index = ('codex', 'opencode-go', 'antigravity').index(provider)
    assert aus['kurze_fenster'][index]['prozent'] == (40 if gute_seite else None)
    assert all(z == vorher['kurze_fenster'][i]
               for i, z in enumerate(aus['kurze_fenster']) if i != index)
    assert len(aufrufe) == 2
    # Allgemeine Anbieterfehler bleiben Fehler der langen Seite.
    for feld, kaputt in [('status', {}), ('error', []), *(
            [('buckets', {})] if provider == 'antigravity' else [])]:
        schlecht = deepcopy(kommando)
        schlecht['result']['rateLimits'][cmd][feld] = kaputt
        assert not lesen(daten, schlecht)['lesbar']
    lang = 'gemini-weekly' if provider == 'antigravity' else 'weekly'
    daten['series'][f'local|{provider}|default|{lang}']['points'] = [[1, None, None]]
    assert not lesen(daten, kommando)['lesbar']


# E5a: Abhaengigkeiten vor Aenderung: _kommando/_antwort/_verlauf -> lesen
# -> _zeile/Reset-Zuordnung/ausgeschoepft -> SCHEMATA.LIMIT_WOCHE.
# Andere Konsumenten bleiben unveraendert; weitere Schreibstellen: leer.
# Alle Tests benutzen nur tmp_path und Prozess-Attrappen als Text-Ziel.


# W13 E8a notwendigkeit: muss. lesen -> ausgewaehlte _zeile -> laufende_woche
# -> Kacheln/Details. Rechenkern, Historie, Schema und Template: leer.
def _e8a_staende(welt, prozent=3, reset='12-27T10:00', normal=False, verlauf_neuer=False):
    roh, antwort, lesen, _ = welt
    roh['series'].pop('local|claude|default|weekly', None)
    roh['series']['local|claude|' + IDS[2] + '|weekly']['points'] = [
        punkt('12-16T20:32', 100, '12-19T10:00'),
        punkt('12-21T02:22', 8 if normal else 100, '12-26T10:00')]
    rates = antwort['result']['rateLimits']
    rates['claude']['weekly'].update(usedPercent=prozent,
        resetsAt=zeit(reset) * 1000 if reset else None)
    if verlauf_neuer:
        roh['series']['local|claude|' + IDS[2] + '|weekly']['points'].append(
            [zeit('12-21T05:00'), 80, None])
    return lesen()


def test_e8a_voll_dann_juengerer_stand_niedrig(welt):
    aus = _e8a_staende(welt)
    c = next(k for k in aus['konten'] if k['konto'] == 'C')
    assert c['prozent'] == 3
    w = aus['tatsache']['konten']['C']['laufende_woche']
    assert w['seit'] is None and w['max_prozent'] == 3
    assert w['reset'] == datetime.fromtimestamp(zeit('12-27T10:00'), ZONE).isoformat()
    assert w['letzte_messung'] == c['stand']
    assert aus['kachel']['text'] == '2 von 3 voll'
    assert aus['tatsache']['konten']['C']['letzte_woche']['seit'] is not None
    assert aus['tatsache']['ausgeschoepft'] == 3
    assert 'höchstens 3 %' in str(aus['kachel'])
    gegenfall = _e8a_staende(welt, prozent=100)
    assert gegenfall['tatsache']['konten']['C']['laufende_woche']['seit'] is not None
    assert aus['tatsache']['konten']['C']['letzte_woche'] == gegenfall['tatsache']['konten']['C']['letzte_woche']
    assert aus['tatsache']['text'] == gegenfall['tatsache']['text']


def test_e8a_ersatzwoche_aus_angezeigtem_stand(welt):
    aus = _e8a_staende(welt, verlauf_neuer=True)
    assert next(k for k in aus['konten'] if k['konto'] == 'C')['prozent'] == 80
    assert aus['tatsache']['konten']['C']['laufende_woche'] is None
    assert 'höchstens 3 %' not in str(aus)


def test_e8a_juengerer_stand_ohne_reset(welt):
    aus = _e8a_staende(welt, reset=None)
    assert aus['tatsache']['konten']['C']['laufende_woche'] is None
    detail = aus['kachel']['detail']
    c = next(e for e in detail['eintraege'] if e['name'] == 'Claude-Konto C')
    # W13 E8a: die letzte volle Woche bleibt absichtlich unveraendert;
    # das Verbot betrifft nur die laufende Woche, nicht deren historische Zeile.
    assert 'laufende Woche: unbekannt' in c['info']
    assert all('voll spätestens seit' not in text for text in c['info']
               if not text.startswith('letzte volle Woche'))


def test_e8a_normalbetrieb_bleibt_unveraendert(welt):
    aus = _e8a_staende(welt, prozent=21, reset='12-26T10:00', normal=True)
    w = aus['tatsache']['konten']['C']['laufende_woche']
    assert w['max_prozent'] == 8 and w['seit'] is None
    assert w['letzte_messung'] == datetime.fromtimestamp(zeit('12-21T02:22'), ZONE).isoformat()
    assert next(k for k in aus['konten'] if k['konto'] == 'C')['prozent'] == 21


@pytest.mark.parametrize('reset_abstand', [0, -1, 0.5, 1])
def test_e8a_gleicher_reset_behaelt_volle_woche(welt, reset_abstand):
    # RED: 95 -> 94 mit gleichem Reset loescht heute die gemessene volle Woche.
    # Toleranzgrenze wird am echten lesen/Kachel-Weg geprueft.
    import cockpit_orca_limits as limits
    roh, antwort, lesen, _ = welt
    roh['series'].pop('local|claude|default|weekly', None)
    punkte = roh['series']['local|claude|' + IDS[2] + '|weekly']['points']
    punkte[:] = [punkt('12-21T02:22', 95, '12-26T10:00')]
    rates = antwort['result']['rateLimits']['claude']
    rates['weekly'].update(usedPercent=95, resetsAt=zeit('12-26T10:00') * 1000)
    vorher = lesen()['tatsache']['konten']['C']['laufende_woche']
    rates['weekly'].update(usedPercent=94,
        resetsAt=(zeit('12-26T10:00') + reset_abstand * limits.RESET_TOLERANZ.total_seconds()) * 1000)
    aus = lesen()
    woche = aus['tatsache']['konten']['C']['laufende_woche']
    assert next(k for k in aus['konten'] if k['konto'] == 'C')['prozent'] == 94
    if abs(reset_abstand) < 1:
        assert woche == vorher
        assert 'voll spätestens seit' in str(aus['kachel'])
    else:
        assert woche['seit'] is None and woche['max_prozent'] == 94


def test_e5h_messpunkt_ohne_reset_nach_reset(welt):
    # RED: frischer Punkt ohne Reset ueberlebt den bekannten Reihen-Reset.
    # Naechster: test_e5e_messpunkt_ohne_reset_veraltet (nur acht Tage alt).
    roh, antwort, lesen, _ = welt
    for row in roh['series'].values():
        row['points'] = [punkt('12-18T04:00', 100, '12-20T08:00'),
                         [zeit('12-19T04:00'), 100, None]]
    rates = antwort['result']['rateLimits']
    rates['claude']['weekly'].update(resetsAt=None, usedPercent=100)
    rates['claude']['updatedAt'] = zeit('12-19T04:00') * 1000
    rates['inactiveClaudeAccounts'] = []
    aus = lesen()
    assert all(k['prozent'] is None and 'unbekannt' in k['text'] for k in aus['konten'])
    assert aus['kachel']['text'] == '0 von 3 voll'


def test_e5e_messpunkt_ohne_reset_veraltet(welt):
    # RED: Ein acht Tage alter Wochen-Messpunkt ohne Reset bleibt 100 %.
    # Naechster: test_e5a_limits_juengster_punkt_ohne_reset (nur frischer Stand).
    roh, antwort, lesen, _ = welt
    for row in roh['series'].values():
        row['points'] = [[zeit('12-13T04:00'), 100, None]]
    rates = antwort['result']['rateLimits']
    rates['claude']['weekly']['resetsAt'] = None
    rates['claude']['weekly']['usedPercent'] = 100
    rates['claude']['updatedAt'] = zeit('12-13T04:00') * 1000
    rates['inactiveClaudeAccounts'] = []
    aus = lesen()
    assert aus['lesbar']
    assert aus['konten']
    assert all(k['prozent'] is None and 'unbekannt' in k['text'] for k in aus['konten'])
    assert aus['kachel']['text'] == '0 von 3 voll'
    assert all(k['wert'] == 'unbekannt' for k in aus['kachel']['konten'])
    # Ein frischer Messpunkt ohne Reset bleibt dagegen nutzbar.
    rates['claude']['updatedAt'] = zeit('12-21T04:00') * 1000
    frisch = lesen()
    konto_c = next(k for k in frisch['konten'] if k['konto'] == 'C')
    assert konto_c['prozent'] == 100
    assert frisch['kachel']['text'] == '1 von 3 voll'


def test_e5a_limits_ausgabe_nicht_utf8(welt, monkeypatch):
    # RED: Bytes werden im Prozess-Thread statt kontrolliert dekodiert.
    # Naechster: test_beispiel05_format_unbekannt (nur dekodierter Nicht-JSON-Text).
    _, antwort, lesen, _ = welt
    import subprocess
    import cockpit_orca_limits as limits
    lesen()  # Fixture stellt den echten Quellenweg mit Prozess-Naht her.
    def lauf(args, **kw):
        assert kw['stdout'].fileno() >= 0
        assert kw.get('stderr') == subprocess.DEVNULL
        assert not kw.get('text') and 'encoding' not in kw
        kw['stdout'].write(ausgabe[0])
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr('cockpit_orca_limits.quellprozess', lauf)
    ausgabe = [b'\xff']
    d = limits.lesen(jetzt=JETZT)
    assert d['hinweis'] == 'Quelle nicht lesbar: Kommando'
    assert not d['lesbar'] and d['konten'] == []
    ausgabe[0] = json.dumps(antwort).encode('utf-8')
    assert limits.lesen(jetzt=JETZT)['lesbar']


def test_e5a_limits_winterzeit_in_utc(welt):
    # RED: 02:50 Sommerzeit wird nach 02:10 Winterzeit als Zukunft verworfen.
    # Naechster: test_limits_e3b_juengerer_stand (keine doppelte Stunde).
    roh, antwort, lesen, _ = welt
    messung = datetime(2026, 10, 25, 2, 50, tzinfo=ZONE, fold=0)
    jetzt = datetime(2026, 10, 25, 2, 10, tzinfo=ZONE, fold=1)
    reset = datetime(2026, 10, 26, 8, tzinfo=ZONE)
    roh['series'] = {f'local|claude|{IDS[0]}|weekly': dict(points=[
        [messung.timestamp(), 99, reset.timestamp()]])}
    rates = antwort['result']['rateLimits']
    rates['inactiveClaudeAccounts'] = []
    rates['claude'].update(updatedAt=messung.timestamp() * 1000,
        usageMetadata={'readingAccount': {'accountId': IDS[0]}})
    rates['claude']['weekly'].update(usedPercent=99, resetsAt=reset.timestamp() * 1000)
    d = lesen(jetzt=jetzt)
    assert d['konten'][0]['prozent'] == 99
    assert d['konten'][0]['stand'] == messung.isoformat()
    w = d['tatsache']['konten']['A']['laufende_woche']
    assert w is not None and w['max_prozent'] == 99
    assert w['seit'].endswith('+02:00')
    assert '02:50' in w['seit_text']
    assert lesen(jetzt=datetime(2026, 10, 26, 9, tzinfo=ZONE))['konten'][0]['prozent'] is None


def test_e5a_limits_anmeldung_am_versuchten_konto(welt):
    # RED: Fehler des versuchten B wird faelschlich Messkonto A gegeben.
    # Naechster: test_limits_e3d_anmeldung_bleibt (kein attemptedAccount).
    _, antwort, lesen, _ = welt
    rates = antwort['result']['rateLimits']
    rates['inactiveClaudeAccounts'] = []
    antwort['result']['claude']['activeAccountId'] = IDS[1]
    rates['claude'].update(error='Sign in again to use this account.',
        usageMetadata={'readingAccount': {'accountId': IDS[0]},
                       'attemptedAccount': {'accountId': IDS[1]}})
    rates['claude']['weekly'].update(usedPercent=77, resetsAt=zeit('12-24T08:00') * 1000)
    d = lesen()
    assert d['konten'][0]['prozent'] == 77
    assert 'Anmeldung abgelaufen' not in d['konten'][0]['text']
    assert d['konten'][1]['text'] == 'Anmeldung abgelaufen, Stand vom 18.12. 19:05: 100 %'
    del rates['claude']['usageMetadata']['attemptedAccount']
    assert lesen()['konten'][1]['text'].startswith('Anmeldung abgelaufen')


@pytest.mark.parametrize('ident', [None, ''])
def test_e5a_limits_leere_messkonto_id(welt, ident):
    # RED: explizit leere ID wird aktivem C gegeben oder Formatfehler.
    # Naechster: test_limits_e3b_gemessenes_konto (readingAccount fehlt ganz).
    _, antwort, lesen, _ = welt
    cmd = antwort['result']['rateLimits']['claude']
    cmd.update(updatedAt=zeit('12-21T05:10') * 1000,
               usageMetadata={'readingAccount': {'accountId': ident}})
    cmd['weekly'].update(usedPercent=77, resetsAt=zeit('12-24T08:00') * 1000)
    d = lesen()
    assert d['lesbar'] and d['konten'][0]['prozent'] == 77
    assert d['konten'][2]['prozent'] == 8
    cmd['weekly']['resetsAt'] = zeit('12-29T08:00') * 1000
    d = lesen()
    assert d['nicht_zugeordnet'] == 1 and d['konten'][2]['prozent'] == 8


def test_e5a_limits_schluesselform_und_unbekanntes_konto(welt):
    # RED: unbekannte Schluesselform als leer akzeptiert; fremder Stand verschwindet.
    # Naechster: test_beispiel05_format_unbekannt (Version/Punkt, nicht Schluessel).
    roh, antwort, lesen, _ = welt
    falsch = {'version': 1, 'series': {'neue-form': {'points': []}}}
    d = lesen(daten=falsch)
    assert not d['lesbar'] and d['hinweis'] == 'Quelle nicht lesbar: Verlauf'
    assert lesen(daten={'version': 1, 'series': {}})['lesbar']
    roh['series']['fremde-form'] = {'points': []}
    cmd = antwort['result']['rateLimits']['claude']
    cmd['usageMetadata'] = {'readingAccount': {'accountId': 'zzzz-unbekannt'}}
    d = lesen()
    assert d['lesbar'] and d['nicht_zugeordnet'] == 1
    assert len(d['konten']) == 3


def test_e5a_limits_woche_nicht_zu_ende_gemessen(welt):
    # RED: unter 95 % und Tage vor Reset beendet bleibt ohne Hinweis.
    # Naechster: test_limits_e3b_vorgezogener_reset_luecke (bereits ausgeschoepft).
    roh, _, lesen, _ = welt
    roh['series']['local|claude|default|weekly']['points'] = []
    roh['series'][f'local|claude|{IDS[0]}|weekly']['points'] = [
        punkt('12-13T22:20', 60, '12-17T08:00')]
    t = lesen()['tatsache']
    assert t['konten']['A']['letzte_woche']['unvollstaendig'] is True
    assert t['ausgeschoepft'] == 2
    assert t['text'].endswith(', 1 nicht bis zum Ende gemessen')
    assert t['konten']['B']['letzte_woche']['unvollstaendig'] is False
    ce.schema_pruefen('limits', lesen())
    roh['series'][f'local|claude|{IDS[0]}|weekly']['points'].append(
        punkt('12-17T07:00', 60, '12-17T08:00'))
    t = lesen()['tatsache']
    assert t['konten']['A']['letzte_woche']['unvollstaendig'] is False
    assert 'nicht bis zum Ende gemessen' not in t['text']


def test_e5a_limits_juengster_punkt_ohne_reset(welt):
    # RED: juengster resetloser Verlaufspunkt wird fuer Anzeige verworfen.
    # Naechster: test_limits_e3b_reset_fehlt (Reset fehlt nur im Kommando sichtbar).
    roh, antwort, lesen, _ = welt
    antwort['result']['rateLimits']['codex']['status'] = 'error'
    roh['series']['local|codex|default|weekly']['points'].append(
        [zeit('12-21T05:10'), 99, None])
    roh['series'][f'local|claude|{IDS[0]}|weekly']['points'].append(
        [zeit('12-21T05:10'), 88, None])
    roh['series']['local|claude|default|weekly']['points'].append(
        [zeit('12-21T05:10'), 90, None])
    d = lesen()
    assert d['anbieter'][0]['prozent'] == 99
    assert d['konten'][0]['prozent'] == 88
    assert d['konten'][0]['reset'] is None
    assert 'Reset unbekannt' in d['anbieter'][0]['pillen']
    assert d['nicht_zugeordnet'] == 0  # Kein Zuordnungsbeleg ohne Reset.
    # W13 E8a: juengerer Stand 88 % ohne Reset ersetzt die alte volle Woche durch unbekannt.
    assert d['tatsache']['konten']['A']['laufende_woche'] is None


# E3b RED-Ziele: frische Woche falsch alt; Uhr vor Aufruf; null-Reset;
# fremdes Konto; alter Kommando-Vorrang; vorgezogene Reset-Luecke;
# entfernte Konten im Nenner; unlesbare Quelle mit Zahlen schema-gueltig.

# E3d Abhaengigkeiten vor Aenderung: lesen -> _antwort/_stand, eigene Reihen
# -> Reset-Zuordnung -> ausgeschoepft/_zeile. Gemeinsame probedaten() versorgt
# Seiten-, Bereich1- und Modellhinweis-Tests. Schema/Rechenkern unveraendert;
# weitere Schreibstellen: leer. Alle drei E3d-Tests muessen vor dem Fix rot sein.


def test_limits_e3d_anmeldung_bleibt(welt):
    # BAUPLAN W13, Beispiel 2:
    # B mit „Anmeldung abgelaufen, Stand vom 18.12. 19:05: 100 %“
    # Naechster: e3b_gemessenes_konto prueft juengere Werte, nicht Fehler-Flags.
    # RED: Platzhalter/ok-Stand verdraengt den separaten Anmelde-Hinweis.
    _, antwort, lesen, _ = welt
    rates = antwort['result']['rateLimits']
    antwort['result']['claude']['activeAccountId'] = IDS[1]
    rates['claude'] = None
    d = lesen()
    assert d['konten'][1]['text'] == 'Anmeldung abgelaufen, Stand vom 18.12. 19:05: 100 %'

    gemessen = deepcopy(rates['inactiveClaudeAccounts'][0]['rateLimits'])
    gemessen['usageMetadata'] = {'readingAccount': {'accountId': IDS[0]}}
    gemessen['updatedAt'] = zeit('12-21T05:10') * 1000
    gemessen['weekly']['usedPercent'] = 77
    rates['claude'] = gemessen
    fehler = deepcopy(rates['inactiveClaudeAccounts'][1]['rateLimits'])
    rates['inactiveClaudeAccounts'][0]['rateLimits'] = fehler
    d = lesen()
    assert d['konten'][0]['prozent'] == 77
    assert 'Anmeldung abgelaufen' in d['konten'][0]['text']
    assert d['konten'][1]['text'] == 'Anmeldung abgelaufen, Stand vom 18.12. 19:05: 100 %'

    # Auch ein juengerer inaktiver Wert darf ein bereits gesetztes Flag nicht tilgen.
    gemessen['error'] = 'Sign in again to use this account.'
    neuer = deepcopy(gemessen)
    neuer.update(error=None, updatedAt=zeit('12-21T05:15') * 1000)
    neuer['weekly']['usedPercent'] = 78
    rates['inactiveClaudeAccounts'][0]['rateLimits'] = neuer
    d = lesen()
    assert d['konten'][0]['prozent'] == 78
    # W13 E5a: ohne attemptedAccount gehoert der Fehler dem aktiven B, nicht A.
    assert 'Anmeldung abgelaufen' not in d['konten'][0]['text']
    assert 'Anmeldung abgelaufen' in d['konten'][1]['text']


def test_limits_e3d_entfernte_reihe_mehrdeutig(welt):
    # BAUPLAN W13, Weitere Messbefunde: Zuordnung daher **über die Reset-Zeit**
    # Naechster: limits_default_ueber_reset prueft nur vorhandene Konten.
    # RED: entfernte Reihen fehlen als Gegenbeleg, Default wird A gutgeschrieben.
    roh, antwort, lesen, _ = welt
    reihen = roh['series']
    reset = '12-24T08:00'
    reihen[f'local|claude|{IDS[0]}|weekly']['points'] = [punkt('12-21T01:30', 20, reset)]
    reihen['local|claude|efgh-anonym|weekly'] = dict(points=[punkt('12-21T01:00', 30, reset)])
    reihen['local|claude|default|weekly']['points'] = [punkt('12-21T03:00', 100, reset)]
    antwort['result']['rateLimits']['inactiveClaudeAccounts'].pop(0)
    d = lesen()
    assert d['nicht_zugeordnet'] == 1
    assert d['entfernte_konten'] == 1
    assert d['konten'][0]['prozent'] == 20
    assert d['tatsache']['konten']['A']['laufende_woche']['seit'] is None
    assert [r['konto'] for r in d['konten']] == ['A', 'B', 'C']

    # Nur die entfernte Reihe passt: auch dann kein Empfaenger.
    reihen[f'local|claude|{IDS[0]}|weekly']['points'] = [
        punkt('12-21T01:30', 20, '12-25T08:00')]
    d = lesen()
    assert d['nicht_zugeordnet'] == 1
    assert d['konten'][0]['prozent'] == 20

    # Derselbe Eindeutigkeits-Beleg gilt fuer einen Kommando-Stand ohne Konto-ID.
    reihen['local|claude|default|weekly']['points'] = []
    antwort['result']['claude']['activeAccountId'] = None
    cmd = antwort['result']['rateLimits']['claude']
    cmd['weekly'].update(usedPercent=100, resetsAt=zeit(reset) * 1000)
    assert lesen()['nicht_zugeordnet'] == 1
    reihen[f'local|claude|{IDS[0]}|weekly']['points'] = [punkt('12-21T01:30', 20, reset)]
    d = lesen()
    assert d['nicht_zugeordnet'] == 1
    assert d['konten'][0]['prozent'] == 20


def test_limits_e3d_accounts_null(welt):
    # BAUPLAN W13, Beispiel 5: **dann** steht „Quelle nicht lesbar“ und keine Zahl.
    # Naechster: e3b_reset_fehlt prueft null bei anderen optionalen Feldern.
    # RED: optionales accounts=null macht die gesamte Quelle unlesbar.
    _, antwort, lesen, _ = welt
    claude = antwort['result']['claude']
    del claude['accounts']
    ohne = lesen()
    claude['accounts'] = None
    assert lesen() == ohne
    assert ohne['lesbar'] is True
    for falsch in (0, '', False, {}, 'ungueltig'):
        claude['accounts'] = falsch
        d = lesen()
        assert d['lesbar'] is False
        assert 'Quelle nicht lesbar' in d['hinweis']
        assert d['konten'] == d['anbieter'] == []
        assert d['tatsache'] is d['nicht_zugeordnet'] is d['entfernte_konten'] is None
        ce.schema_pruefen('limits', d)


def test_limits_e3c_konto_nur_in_liste(welt):
    # Fehler vor RED: accounts allein erzeugt eine Zeile und vergroessert den Nenner.
    # Abhaengigkeiten: lesen -> _antwort/_verlauf -> ausgeschoepft; Erzeuger-Schema
    # und Quellen-Anschluss bleiben unveraendert. Weitere Schreibstellen: leer.
    roh, antwort, lesen, _ = welt
    name = 'Konto abcd'
    d = lesen()
    assert [r['konto'] for r in d['konten']] == ['A', 'B', 'C']
    assert d['tatsache']['gesamt'] == len(IDS)
    assert name not in d['tatsache']['konten']
    assert d['entfernte_konten'] == 0

    schluessel = 'local|claude|abcd-anonym|weekly'
    roh['series'][schluessel] = dict(points=[punkt('12-21T02:22', 8, '12-26T10:00')])
    d = lesen()
    assert d['konten'][-1]['konto'] == name
    assert d['konten'][-1]['prozent'] == 8
    assert d['tatsache']['gesamt'] == len(IDS) + 1
    assert name in d['tatsache']['konten']
    assert d['entfernte_konten'] == 0

    del roh['series'][schluessel]
    antwort['result']['rateLimits']['inactiveClaudeAccounts'].append(dict(
        accountId='abcd-anonym', rateLimits=deepcopy(antwort['result']['rateLimits']['claude'])))
    d = lesen()
    assert d['konten'][-1]['konto'] == name
    assert d['konten'][-1]['prozent'] == 21
    assert d['tatsache']['gesamt'] == len(IDS) + 1
    assert name in d['tatsache']['konten']
    assert d['entfernte_konten'] == 0


def test_limits_e3b_laufende_woche_frisch(welt):
    _, _, lesen, _ = welt
    wochen = lesen()['tatsache']['konten']
    assert 'danach nicht gemessen' not in wochen['A']['laufende_woche']['seit_text']
    assert 'danach nicht gemessen' in wochen['B']['laufende_woche']['seit_text']
    assert 'danach nicht gemessen' in wochen['A']['letzte_woche']['seit_text']


def test_limits_e3b_stand_waehrend_aufruf(welt, monkeypatch):
    _, antwort, lesen, _ = welt
    import cockpit_orca_limits as limits
    from datetime import timedelta
    uhr = {'nach_aufruf': False}
    class Uhr(datetime):
        @classmethod
        def now(cls, tz=None):
            return JETZT + timedelta(seconds=2 if uhr['nach_aufruf'] else 0)
    monkeypatch.setattr(limits, 'datetime', Uhr)
    antwort['result']['rateLimits']['codex']['updatedAt'] = (JETZT.timestamp() + 1) * 1000
    # JSON-Serialisierung der gemockten Antwort findet innerhalb des Aufrufs statt.
    class Antwort(dict):
        def items(self):
            uhr['nach_aufruf'] = True
            return super().items()
    d = lesen(kommando=Antwort(antwort), jetzt=None)
    assert d['anbieter'][0]['prozent'] == 22
    assert 'kein aktueller Stand' not in d['anbieter'][0]['text']


def test_limits_e3b_reset_fehlt(welt):
    roh, antwort, lesen, _ = welt
    antwort['result']['rateLimits']['codex']['weekly']['resetsAt'] = None
    roh['series']['local|codex|default|weekly']['points'].append([JETZT.timestamp(), 99, None])
    d = lesen()
    assert d['lesbar'] is True
    # W13 E5a: juengster resetloser Verlaufspunkt bleibt fuer die Anzeige erhalten.
    assert d['anbieter'][0]['prozent'] == 99
    assert d['anbieter'][0]['reset'] is None
    assert 'Reset unbekannt' in d['anbieter'][0]['pillen']
    for objekt, feld in ((antwort['result']['rateLimits']['antigravity'], 'buckets'),
                          (antwort['result'], 'claude'),
                          (antwort['result']['rateLimits'], 'inactiveClaudeAccounts')):
        alt = objekt[feld]
        objekt[feld] = None
        assert lesen()['lesbar'] is True
        for falsch in (0, '', False):
            objekt[feld] = falsch
            assert lesen()['lesbar'] is False
        objekt[feld] = alt
    for p in ([1, 2], [1, 2, None, 4], ['falsch', 2, None], [1, 'falsch', None]):
        roh['series']['local|codex|default|weekly']['points'] = [p]
        assert lesen()['lesbar'] is False


def test_limits_e3b_gemessenes_konto(welt):
    roh, antwort, lesen, _ = welt
    rates = antwort['result']['rateLimits']
    rates['claude']['usageMetadata'] = {'readingAccount': {'accountId': IDS[0]}}
    rates['claude']['weekly'].update(usedPercent=77, resetsAt=zeit('12-24T08:00') * 1000)
    rates['claude']['updatedAt'] = zeit('12-21T05:00') * 1000
    d = lesen()
    assert d['lesbar'] is True
    assert [r['prozent'] for r in d['konten']] == [77, 100, 8]
    # Dasselbe Konto inaktiv: nur der juengere Stand gilt, kein Formatfehler.
    rates['inactiveClaudeAccounts'][0]['rateLimits']['updatedAt'] = zeit('12-21T05:10') * 1000
    assert lesen()['konten'][0]['prozent'] == 100
    del rates['claude']['usageMetadata']
    assert lesen()['konten'][2]['prozent'] == 77  # Rueckfall auf aktive ID.
    antwort['result']['claude']['activeAccountId'] = None
    rates['inactiveClaudeAccounts'] = []
    assert lesen()['konten'][0]['prozent'] == 77  # Eindeutiger Reset.
    rates['claude']['weekly']['resetsAt'] = zeit('12-29T08:00') * 1000
    assert lesen()['nicht_zugeordnet'] == 1
    rates['claude']['weekly']['resetsAt'] = zeit('12-24T08:00') * 1000
    roh['series'][f'local|claude|{IDS[1]}|weekly']['points'].append(
        punkt('12-21T03:00', 80, '12-24T08:00'))
    # Ein Default-Punkt und der Kommando-Stand sind nun beide mehrdeutig.
    assert lesen()['nicht_zugeordnet'] == 2


def test_limits_e3b_juengerer_stand(welt):
    _, antwort, lesen, _ = welt
    cmd = antwort['result']['rateLimits']['codex']
    cmd['updatedAt'] = zeit('12-18T04:00') * 1000
    cmd['weekly']['resetsAt'] = zeit('12-19T04:00') * 1000
    d = lesen()['anbieter'][0]
    assert d['prozent'] == 23
    assert 'Stand vom 20.12. 03:40' in d['text']
    assert 'kein aktueller Stand' not in d['text']
    cmd['status'] = 'error'
    assert 'kein aktueller Stand' in lesen()['anbieter'][0]['text']


def test_limits_e3b_vorgezogener_reset_luecke(welt):
    roh, _, lesen, _ = welt
    roh['series'][f'local|claude|{IDS[0]}|weekly']['points'] = [
        punkt('12-13T22:20', 100, '12-17T08:00'),
        punkt('12-16T08:00', 10, '12-23T08:00')]
    roh['series']['local|claude|default|weekly']['points'] = []
    w = lesen()['tatsache']['konten']['A']['letzte_woche']
    assert 'danach nicht gemessen' in w['seit_text']
    assert w['letzte_messung'] == '2026-12-13T22:20:00+01:00'
    assert w['reset'] == '2026-12-16T08:00:00+01:00'


def test_limits_e3b_entferntes_konto(welt):
    roh, antwort, lesen, _ = welt
    roh['series']['local|claude|efgh-anonym|weekly'] = dict(points=[
        punkt('12-21T02:22', 8, '12-26T10:00')])
    d = lesen()
    assert [r['konto'] for r in d['konten']] == ['A', 'B', 'C']
    assert d['tatsache']['gesamt'] == 3
    assert d['entfernte_konten'] == 1
    antwort['result']['claude']['accounts'].append({'id': 'efgh-anonym', 'name': 'PRIVAT'})
    assert lesen()['konten'][-1]['konto'] == 'Konto efgh'
    assert lesen()['entfernte_konten'] == 0
    assert 'Konto efgh' in lesen()['tatsache']['unbekannt']
    antwort['result']['claude']['accounts'].pop()
    antwort['result']['claude']['activeAccountId'] = 'efgh-anonym'
    assert lesen()['entfernte_konten'] == 0
    antwort['result']['claude']['activeAccountId'] = IDS[2]
    antwort['result']['rateLimits']['inactiveClaudeAccounts'].append(
        {'accountId': 'efgh-anonym', 'rateLimits': None})
    assert lesen()['entfernte_konten'] == 0


def test_limits_e3b_schema_unlesbar(welt):
    import cockpit_orca_limits as cl
    _, _, lesen, _ = welt
    gut = lesen()
    # Damit RED den fehlenden Inhaltsvertrag belegt, nicht nur das neue Pflichtfeld.
    gut.setdefault('entfernte_konten', 0)
    unlesbar = dict(lesbar=False, hinweis='Quelle nicht lesbar', konten=[], anbieter=[],
                    tatsache=None, nicht_zugeordnet=None, entfernte_konten=None,
                    kachel=cl._unlesbar('Fixture')['kachel'])
    # W13 E5b2: neue Anzeige-Projektion, Inhaltsvertrag bleibt je Abweichung streng.
    ce.schema_pruefen('limits', unlesbar)
    for feld, wert in (('konten', gut['konten']), ('anbieter', gut['anbieter']),
                       ('tatsache', gut['tatsache']), ('nicht_zugeordnet', 0),
                       ('entfernte_konten', 0), ('hinweis', '')):
        with pytest.raises(ValueError):
            ce.schema_pruefen('limits', {**unlesbar, feld: wert})
    for feld in ('tatsache', 'nicht_zugeordnet', 'entfernte_konten'):
        with pytest.raises(ValueError):
            ce.schema_pruefen('limits', {**gut, feld: None})


def test_beispiel02_limits_konten_und_anbieter(welt):
    roh, antwort, lesen, aufrufe = welt
    d = lesen()
    assert d.get('lesbar') is True
    assert [r['konto'] for r in d['konten']] == ['A', 'B', 'C']
    assert [r['prozent'] for r in d['konten']] == [100, 100, 21]
    assert d['konten'][1]['text'] == 'Anmeldung abgelaufen, Stand vom 18.12. 19:05: 100 %'
    assert d['konten'][0]['reset'] == '2026-12-24T08:00:00+01:00'
    assert [r['anbieter'] for r in d['anbieter']] == [
        'ChatGPT/Codex', 'opencode-go', 'opencode-go', 'Agy (Gemini)', 'Command Code']
    assert [r['prozent'] for r in d['anbieter']] == [22, 0, 100, 100, None]
    assert all(r['pillen'] for r in d['anbieter'][:-1])
    assert d['anbieter'][-1]['text'] == 'keine Limit-Quelle'
    t = d['tatsache']
    assert t['text'] == 'Letzte volle Woche: 3 von 3 Claude-Konten ausgeschöpft (ab 95 %)'
    assert t['pillen'] == ['vorläufig, 1 Woche in Orca']
    assert [t['konten'][k]['letzte_woche']['tage_vor_reset'] for k in 'ABC'] == [3.4, 4.1, 2.6]
    assert t['konten']['A']['letzte_woche']['seit_text'].startswith(
        'spätestens seit 13.12. 22:20 · 3,4 Tage vor dem Reset')
    assert all('danach nicht gemessen' in t['konten'][k]['letzte_woche']['seit_text'] for k in 'ABC')
    assert len(aufrufe) == 1
    ce.pruefe(d, ce.SCHEMATA['limits'])


def test_beispiel05_format_unbekannt(welt):
    roh, antwort, lesen, _ = welt
    falsch = deepcopy(roh)
    falsch['version'] = 2
    kurz = deepcopy(roh)
    kurz['series'][f'local|claude|{IDS[0]}|weekly']['points'] = [[1, 2]]
    for daten, cmd, quelle in ((falsch, antwort, 'Verlauf'), (kurz, antwort, 'Verlauf'),
                              (dict(version=1, series=[]), antwort, 'Verlauf'),
                              (roh, dict(result={}), 'Kommando')):
        d = lesen(daten, cmd)
        assert d.get('lesbar') is False
        assert d['hinweis'] == 'Quelle nicht lesbar: ' + quelle
        assert d['konten'] == d['anbieter'] == []
        assert d['tatsache'] is None
        ce.schema_pruefen('limits', d)
    for kw, quelle in ((dict(verlauf_text='kein JSON'), 'Verlauf'),
                       (dict(kommando_text='kein JSON'), 'Kommando'),
                       (dict(fehlt=True), 'Verlauf')):
        d = lesen(**kw)
        assert d['lesbar'] is False
        assert d['hinweis'] == 'Quelle nicht lesbar: ' + quelle
        assert d['konten'] == d['anbieter'] == [] and d['tatsache'] is None


def test_limits_default_ueber_reset(welt):
    roh, _, lesen, _ = welt
    d = lesen()
    assert d.get('nicht_zugeordnet') == 0
    roh['series']['local|claude|default|weekly']['points'].append(punkt('12-21T03:00', 99, '12-29T08:00'))
    d = lesen()
    assert d['nicht_zugeordnet'] == 1
    # Ambiguer Reset darf nicht dem aktiven Konto zugeschlagen werden.
    roh['series'][f'local|claude|{IDS[1]}|weekly']['points'].append(punkt('12-21T03:00', 80, '12-24T08:00'))
    assert lesen()['nicht_zugeordnet'] == 2
    assert len(lesen()['konten']) == 3
    # Unbenoetigte Reihen duerfen auch reset=None tragen, ohne den Leser zu stoeren.
    roh['series']['local|claude|default|fableWeekly'] = dict(points=[[1, 2]])
    roh['series']['local|antigravity|default|3p-5h'] = dict(points=[[1, 2, None]])
    assert lesen()['lesbar'] is True


def test_limits_ohne_aktuellen_stand(welt):
    roh, antwort, lesen, _ = welt
    antwort['result']['rateLimits']['inactiveClaudeAccounts'].pop(0)
    d = lesen()
    assert d.get('konten'), 'Fehlendes Konto muss mit Verlauf erscheinen'
    assert d['konten'][0]['text'] == 'kein aktueller Stand, Stand vom 21.12. 01:31: 100 %'
    d = lesen(jetzt=datetime(2026, 12, 27, tzinfo=ZONE))
    assert d['konten'][1]['prozent'] is None
    assert 'Anmeldung abgelaufen' in d['konten'][1]['text']
    assert 'unbekannt' in d['konten'][1]['text']
    roh['series'] = {}
    antwort['result']['rateLimits']['claude']['weekly'] = None
    assert all(r['prozent'] is None for r in lesen()['konten'])
    # Auch ein ok-Kommando muss seinen alten Stand offen ausweisen.
    antwort['result']['rateLimits']['codex']['updatedAt'] = zeit('12-18T04:00') * 1000
    assert lesen()['anbieter'][0]['text'] == 'Stand vom 18.12. 04:00: 22 %'
    antwort['result']['rateLimits']['codex']['status'] = 'error'
    assert lesen()['anbieter'][0]['prozent'] is None
    assert lesen()['anbieter'][0]['text'] == 'unbekannt'


def test_limits_keine_namen(welt):
    roh, antwort, lesen, _ = welt
    antwort['result'].update(email='private@example.invalid', organization='PRIVATE-ORG',
                             name='PRIVATE-NAME', home='PRIVATE-HOME')
    antwort['result']['rateLimits']['claude']['name'] = 'PRIVATE-NAME'
    roh['series']['local|claude|abcd-anonym|weekly'] = dict(windowMinutes=10080,
        points=[punkt('12-21T02:22', 8, '12-26T10:00')])
    d = lesen()
    assert d.get('konten'), 'Datenschutz-Projektion fehlt'
    assert [r['konto'] for r in d['konten']] == ['A', 'B', 'C', 'Konto abcd']
    text = json.dumps(d)
    assert not any(privat in text for privat in (*IDS, 'abcd-anonym', 'private@', 'PRIVATE-'))
    import subprocess
    with pytest.raises(subprocess.CalledProcessError) as fehler:
        lesen(returncode=1, kommando_text='PRIVATE-STDOUT')
    assert 'PRIVATE-' not in str(fehler.value)
    assert fehler.value.stdout is None and fehler.value.stderr is None
    with pytest.raises(subprocess.TimeoutExpired) as fehler:
        lesen(prozessfehler=subprocess.TimeoutExpired('PRIVATE-CMD', 60, output='PRIVATE-STDOUT'))
    assert 'PRIVATE-' not in str(fehler.value) and fehler.value.stdout is None


def test_limits_quelle_angeschlossen(welt, monkeypatch, capsys):
    _, _, lesen, _ = welt
    assert 'limits' in cq.LESER and 'limits' in ce.QUELLEN and 'limits' in ce.SCHEMATA
    d = lesen()
    import cockpit_orca_limits as limits
    monkeypatch.setattr(limits, 'lesen', lambda: d)
    assert cq.main(['limits']) == 0
    assert json.loads(capsys.readouterr().out) == d
    # Prozessfehler bleiben Exit 1; keine Rohantwort in der Diagnose.
    import subprocess
    def kaputt():
        raise subprocess.CalledProcessError(1, 'orca account list --json')
    monkeypatch.setattr(limits, 'lesen', kaputt)
    assert cq.main(['limits']) == 1
