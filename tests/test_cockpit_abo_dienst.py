"""E8c-2: echte HTTP-Grenze, echte Ablage, Netz/Orca nur aus Quelldaten-Fixture.

H1/H4/H5: alle Threads/Sockets in finally, nur tmp_path und monkeypatch.
V1: Dienst im Prozess, Portbeleg ueber main und genau ein Programm-Huellentest.
V5-Abweichung: Auftrag
fordert dateiweise Parallelitaet <=3, keine xdist-Probe. Keine festen Ports.
Nachbarn: Speicher test_w16_vorpruefung_unter_dem_schloss und Quelle
 test_realkosten_quelle_angeschlossen pruefen KEINE HTTP-Grenze. Jeder hiesige
Test bindet den echten Dienst oder faehrt dessen Nachzug/Start-Einstieg.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta
import json
from pathlib import Path
import socket
import threading
from types import SimpleNamespace

import pytest

import ablage_zustand as az
import cockpit_abo_dienst as ad
import cockpit_erzeuger as ce
import cockpit_realkosten as rk
import cockpit_realkosten_quelle as rq
import langfuse_modelle as lm
from test_cockpit_realkosten_quelle import daten as daten
from test_cockpit_claude_verbrauch import JETZT

_LADER, _GESPERRT = rk.lade_preisliste, rk.lade_preisliste_gesperrt
__all__ = ['daten']
# Grosszuegige reine Test-Deckel, keine Produktions-Wartezeit/Synchronisation.
# Auftrag / Review s1-v0-2: oberhalb der Produkt-Verbindungsfrist, kein
# Gruen-Reparaturwert; Synchronisation weiterhin nur ueber Ereignisse.
TEST_DECKEL_S = ad.VERBINDUNG_S + 5


@pytest.fixture
def welt(tmp_path, monkeypatch, daten):
    # Quelldaten-Fixture setzt einen eigenen, dort nur gelesenen Ablageort;
    # echte Schreibtests nutzen den durch conftest bewachten Test-Ort.
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setattr(rk, 'lade_preisliste', _LADER)
    monkeypatch.setattr(rk, 'lade_preisliste_gesperrt', _GESPERRT)
    monkeypatch.setattr(rk, '_jetzt', lambda: JETZT.isoformat())
    # Dieselbe Uhr fuer den Preisteil des Sammlers, sonst kippen die
    # Dezember-Erwartungen am Monatswechsel.
    preisteil = rq.preisteil
    monkeypatch.setattr(rq, 'preisteil', lambda *, jetzt=None, **kw: preisteil(jetzt=JETZT if jetzt is None else jetzt, **kw))
    liste = rk._leer()
    liste['abos'] = [dict(anbieter='Claude', bezeichnung='A', betrag=10, ab=None, bis=None),
                     dict(anbieter='Command Code', bezeichnung='Abo', betrag=7, ab=None, bis=None)]
    liste['aufladbar'] = ['Command Code']
    assert az.aendere(rk.ABLAGE_NAME, lambda d: deepcopy(liste), lambda t: pytest.fail(t))
    ziel = tmp_path / 'cockpit'
    pfad = ziel / 'assets/daten/realkosten.json'
    voll = daten[0]()
    ce.json_schreiben(pfad, dict(schema=1, quelle='realkosten', erzeugt_um=JETZT.isoformat(),
        versuch_um=JETZT.isoformat(), zustand='ok', dauer_s=0.1, fehler=None, daten=voll))
    for name in lm.UMGEBUNG:
        monkeypatch.delenv(name)
    code = tmp_path / 'code.py'
    code.write_text('# alt', encoding='utf-8')
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        cockpit_port = s.getsockname()[1]
    dienst = ad.Dienst(ziel, port=0, cockpit_port=cockpit_port, code_dateien=[code])
    thread = threading.Thread(target=dienst.serve_forever, kwargs={'poll_interval': 0.01})
    thread.start()
    w = SimpleNamespace(ziel=ziel, pfad=pfad, dienst=dienst, thread=thread, code=code,
        host=f'127.0.0.1:{dienst.server_port}', origin=f'http://127.0.0.1:{cockpit_port}',
        liste=Path(az.pfad(rk.ABLAGE_NAME)), voll=voll)
    try:
        yield w
    finally:
        dienst.shutdown()
        thread.join(TEST_DECKEL_S)
        dienst.server_close()
        assert not thread.is_alive()


def anfrage(w, methode='GET', pfad='/stand', *, daten=None, kopf=None, roh=None):
    body = b'' if daten is None else json.dumps(daten).encode('utf-8')
    if roh is not None:
        body = roh
    headers = [('Host', w.host), ('Origin', w.origin)]
    if methode == 'POST':
        headers += [('Content-Type', 'application/json'), ('X-KS-Merkmal', w.dienst.merkmal),
                    ('Content-Length', str(len(body)))]
    if kopf is not None:
        headers = kopf(headers)
    text = methode + ' ' + pfad + ' HTTP/1.1\r\n'
    text += ''.join(k + ': ' + v + '\r\n' for k, v in headers) + '\r\n'
    with socket.create_connection(('127.0.0.1', w.dienst.server_port), TEST_DECKEL_S) as s:
        s.settimeout(TEST_DECKEL_S)
        s.sendall(text.encode() + body)
        s.shutdown(socket.SHUT_WR)  # Auch fehlerhafte Laengen haben ein echtes EOF.
        teile = []
        while True:
            teil = s.recv(65536)
            if not teil:
                break
            teile.append(teil)
    head, payload = b''.join(teile).split(b'\r\n\r\n', 1)
    lines = head.decode().split('\r\n')
    return int(lines[0].split()[1]), dict(l.split(': ', 1) for l in lines[1:]), json.loads(payload)


def zahlung(**kw):
    return dict(aktion='aufladung', anbieter='Command Code', betrag='25',
                datum=JETZT.date().isoformat(), bestaetigt='nein', **kw)


ANGRIFFE = [
    ('GET', 'origin_fremd'), ('GET', 'origin_fehlt'), ('GET', 'origin_null'),
    ('GET', 'origin_doppelt'), ('GET', 'origin_angehaengt'), ('GET', 'host_fremd'), ('GET', 'host_doppelt'),
    ('POST', 'origin_fremd'), ('POST', 'origin_fehlt'), ('POST', 'origin_null'),
    ('POST', 'origin_doppelt'), ('POST', 'origin_angehaengt'), ('POST', 'origin_port'),
    ('POST', 'host_fremd'), ('POST', 'host_doppelt'), ('POST', 'host_fehlt'),
    ('POST', 'typ_falsch'), ('POST', 'typ_doppelt'), ('POST', 'merkmal_falsch'),
    ('POST', 'merkmal_fehlt'), ('POST', 'merkmal_doppelt'), ('POST', 'pfad'),
    ('POST', 'laenge_gross'), ('POST', 'laenge_fehlt'), ('POST', 'laenge_negativ'),
    ('POST', 'laenge_doppelt'), ('POST', 'chunked'), ('POST', 'kaputt'),
    ('POST', 'utf8'), ('POST', 'tief'), ('POST', 'liste'), ('POST', 'zahl'),
    ('POST', 'steuerzeichen'), ('POST', 'feld_lang'), ('POST', 'json_doppelt'),
    ('OPTIONS', 'origin_fremd'), ('OPTIONS', 'pfad')]


@pytest.mark.parametrize('methode,fall', ANGRIFFE, ids=[m + '-' + f for m, f in ANGRIFFE])
def test_w16_fremde_anfrage_abgewiesen(welt, methode, fall):
    vor = welt.liste.read_bytes()
    body = json.dumps(zahlung()).encode()
    pfad = '/eingabe' if methode != 'GET' else '/stand'
    if fall == 'pfad':
        pfad = '/eingabe?frei=ja'
    if fall in {'kaputt', 'utf8', 'tief', 'liste', 'json_doppelt'}:
        body = {'kaputt': b'{', 'utf8': b'\xff', 'tief': b'[' * 1500,
                'liste': b'[]', 'json_doppelt': b'{"aktion":"keine","aktion":"keine","anbieter":"Command Code"}'}[fall]
    if fall in {'zahl', 'steuerzeichen', 'feld_lang'}:
        d = zahlung()
        d['betrag'] = {'zahl': 25, 'steuerzeichen': '\x00', 'feld_lang': '1' * 81}[fall]
        body = json.dumps(d).encode()
    def kopf(h):
        feld = fall.split('_')[0]
        namen = {'origin': 'Origin', 'host': 'Host', 'typ': 'Content-Type',
                 'merkmal': 'X-KS-Merkmal', 'laenge': 'Content-Length'}
        if feld in namen:
            name = namen[feld]
            alt = next((v for k, v in h if k == name), '')
            h = [(k, v) for k, v in h if k != name]
            if fall.endswith('_fehlt'):
                return h
            if fall.endswith('_doppelt'):
                return h + [(name, alt), (name, alt)]
            neu = {'origin_fremd': 'http://fremd.invalid', 'origin_null': 'null',
                   'origin_angehaengt': welt.origin + '.fremd.invalid', 'origin_port': 'http://127.0.0.1:1',
                   'host_fremd': 'fremd.invalid', 'typ_falsch': 'text/plain',
                   'merkmal_falsch': 'falsch', 'laenge_gross': '2049', 'laenge_negativ': '-1'}[fall]
            return h + [(name, neu)]
        return h + ([('Transfer-Encoding', 'chunked')] if fall == 'chunked' else [])
    status, headers, aus = anfrage(welt, methode, pfad, roh=body, kopf=kopf)
    erwartet = (403 if fall.startswith(('host_', 'origin_')) else
                404 if fall == 'pfad' else 415 if fall.startswith('typ_') else
                409 if fall.startswith('merkmal_') else 413 if fall == 'laenge_gross' else
                411 if fall.startswith('laenge_') or fall == 'chunked' else 400)
    assert status == erwartet
    assert welt.liste.read_bytes() == vor
    assert 'merkmal' not in aus and aus['stand'] is None
    if fall.startswith(('host_', 'origin_')):
        assert 'Access-Control-Allow-Origin' not in headers


def test_w16_eigene_seite_darf_schreiben(welt, monkeypatch):
    # Gegenprobe zu den Angriffen: exakte Freigabe und wirklich eine Zahlung.
    for origin in [welt.origin, welt.origin.replace('127.0.0.1', 'localhost')]:
        status, headers, aus = anfrage(welt, kopf=lambda h: [(k, origin if k == 'Origin' else v) for k, v in h])
        assert status == 200 and aus['merkmal'] == welt.dienst.merkmal
        assert headers['Access-Control-Allow-Origin'] == origin
    status, headers, _ = anfrage(welt, 'OPTIONS', '/eingabe')
    assert status == 200 and headers['Access-Control-Allow-Origin'] == welt.origin
    zeiten = []
    def uhr():
        zeiten.append(1)
        return '2026-12-20T23:30:00+00:00'  # Berlin bereits 21., Vorpruefung auch.
    monkeypatch.setattr(rk, '_jetzt', uhr)
    status, headers, aus = anfrage(welt, 'POST', '/eingabe', daten=zahlung())
    assert zeiten == [1], 'Mehr als ein Zeitpunkt fuer dieselbe Eingabe'
    assert status == 200 and aus['art'] == 'gespeichert'
    assert aus['meldung'] == 'Gespeichert'
    assert headers['Access-Control-Allow-Origin'] == welt.origin
    assert len(_LADER()['aufladungen']) == 1
    assert aus['stand']['summe'] == 42 and 'merkmal' not in aus['stand']
    assert aus['stand']['verlauf'][0]['zeit'] == aus['gespeichert']['zeit']


@pytest.mark.parametrize('aktion,felder,befehl', [
    ('preis', dict(anbieter='Claude', name='A', betrag='12', ab='2026-12-01'), ['preis', 'Claude', 'A', '12', 'ab', '2026-12-01']),
    ('erstpreis', dict(anbieter='Claude', name='A', betrag='12', ab='2026-12-01'), ['preis', 'Claude', 'A', '12', 'ab', '2026-12-01']),
    ('ende', dict(anbieter='Claude', name='A', bis='2026-12-31'), ['ende', 'Claude', 'A', '2026-12-31']),
    ('weiter', dict(anbieter='Claude', name='A'), ['weiter', 'Claude', 'A']),
    ('neu', dict(anbieter='Claude', name='B', betrag='12', ab='2026-12-01', aufladbar='ja'), ['abo', 'Claude', 'B', '12', 'neu', 'ab', '2026-12-01', 'aufladbar']),
    ('aufladung', dict(anbieter='Command Code', betrag='25', datum='2026-12-21', bestaetigt='nein'), ['aufladung', 'Command Code', '2026-12-21', '25']),
    ('keine', dict(anbieter='Command Code', monat='2026-12'), ['keine-aufladung', 'Command Code', '2026-12']),
    ('zuruecknehmen', dict(zeit='kennung'), ['zuruecknehmen', 'kennung']),
])
def test_w16_jede_aktion_genau_ein_befehl(welt, monkeypatch, aktion, felder, befehl):
    aufrufe = []
    def ausfuehren(argv, **kwargs):
        aufrufe.append(argv)
        return 2, [], ['Abgewiesen fuer Befehlsprobe']
    # Nur die Schreib-Systemgrenze ersetzt, HTTP/Feldschutz bleiben echt.
    monkeypatch.setattr(rk, 'ausfuehren', ausfuehren)
    d = dict(aktion=aktion, **felder)
    assert anfrage(welt, 'POST', '/eingabe', daten=d)[0] == 422
    assert aufrufe == [befehl]
    for kaputt in [dict(d, zusatz='frei'), dict(d, aktion='kurs')]:
        assert anfrage(welt, 'POST', '/eingabe', daten=kaputt)[0] == 400
    assert aufrufe == [befehl]


def test_w16_doppelzahlung_fragt_nach(welt):
    d = zahlung()
    assert anfrage(welt, 'POST', '/eingabe', daten=d)[0] == 200
    vor = welt.liste.read_bytes()
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=d)
    assert status == 409 and aus['art'] == 'doppelt'
    assert 'Noch einmal gezahlt?' in aus['meldung']
    # Nein bedeutet keine weitere Schreibanfrage. Ein erneutes unbestaetigtes
    # Senden darf ebenfalls nicht buchen.
    assert anfrage(welt, 'POST', '/eingabe', daten=d)[0] == 409
    assert welt.liste.read_bytes() == vor
    d['bestaetigt'] = 'ja'
    assert anfrage(welt, 'POST', '/eingabe', daten=d)[0] == 200
    assert len(_LADER()['aufladungen']) == 2
    vor = welt.liste.read_bytes()
    d['datum'] = '2099-01-01'
    assert anfrage(welt, 'POST', '/eingabe', daten=d)[0] == 422
    assert welt.liste.read_bytes() == vor


@pytest.mark.parametrize('zeit', ['vorher', 'vorbereitung', 'schreiben', 'stand', 'uebersicht', 'nachzug', 'protokoll'])
def test_w16_fehler_vor_und_nach_dem_schreiben(welt, monkeypatch, zeit):
    vor = welt.liste.read_bytes()
    def wirft(*args, **kwargs):
        raise OSError('Erfundener Ausfall')
    if zeit == 'vorher':
        monkeypatch.setattr(rk, 'ausfuehren', lambda *a, **k: (3, [], ['Ablage nicht schreibbar']))
    elif zeit == 'vorbereitung':
        monkeypatch.setattr(rk, '_jetzt', wirft)
    elif zeit == 'protokoll':
        monkeypatch.setattr(welt.dienst, '_protokoll', wirft)
    elif zeit == 'schreiben':
        monkeypatch.setattr(rk, 'ausfuehren', wirft)
    elif zeit == 'nachzug':
        monkeypatch.setattr(welt.dienst.nachzug, 'anstossen', wirft)
    else:
        monkeypatch.setattr(ad, zeit if zeit == 'stand' else 'uebersicht_sofort', wirft)
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=zahlung())
    if zeit in {'vorher', 'vorbereitung'}:
        assert status == 503 and aus['art'] == 'nicht_gespeichert'
        assert aus['meldung'].startswith('Nicht gespeichert.')
        assert welt.liste.read_bytes() == vor
    elif zeit == 'schreiben':
        assert status == 503 and aus['art'] == 'unklar'
        assert aus['meldung'] == 'Unklar, ob gespeichert, bitte unter Letzte Eingaben nachsehen'
    elif zeit == 'protokoll':
        assert status == 200 and aus['art'] == 'gespeichert'
        assert aus['hinweise'] == ['Das Dienst-Protokoll ist nicht schreibbar.']
        assert len(_LADER()['aufladungen']) == 1
    else:
        assert status == 200 and aus['art'] == 'anzeige'
        assert aus['meldung'] == 'Gespeichert, aber die Anzeige ließ sich nicht erneuern'
        assert len(_LADER()['aufladungen']) == 1
        if zeit != 'stand':
            assert aus['stand']['summe'] == 42


def test_w16_haengende_verbindung_blockiert_nicht(welt):
    with socket.create_connection(('127.0.0.1', welt.dienst.server_port), TEST_DECKEL_S) as s:
        s.sendall(b'POST /eingabe HTTP/1.1\r\n')
        status, _, aus = anfrage(welt)
        assert status == 200 and aus['merkmal']
        assert anfrage(welt, 'POST', '/eingabe', daten=zahlung())[0] == 200


def test_w16_unlesbare_liste_bleibt(welt):
    welt.liste.write_bytes(b'{kaputt')
    vor = welt.liste.read_bytes()
    assert anfrage(welt)[0] == 503
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=zahlung())
    assert status == 422 and aus['art'] == 'nicht_gespeichert'
    assert welt.liste.read_bytes() == vor


def test_w16_uebersicht_neu_waehrend_quellenlauf(welt, monkeypatch):
    # Nachbar: test_w16_antwort_waehrend_nachrechnen prueft nur die HTTP-Summe.
    # Neu: die echte Uebersichtsdatei muss VOR Ende der Quelle aktuell sein.
    import subprocess
    drin, frei = threading.Event(), threading.Event()
    def prozess(befehl, **kw):
        d = rq.lesen(jetzt=JETZT)
        drin.set()
        assert frei.wait(TEST_DECKEL_S), 'Quelle nicht freigegeben'
        kw['stdout'].write(json.dumps(d).encode('utf-8'))
        return subprocess.CompletedProcess(befehl, 0)
    monkeypatch.setattr(ce, 'quellprozess', prozess)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(ce.sammeln_quelle, 'realkosten', ['Test-Quelle'], welt.ziel)
        try:
            assert drin.wait(TEST_DECKEL_S)
            status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=zahlung())
            assert status == 200 and aus['art'] == 'gespeichert'
            assert aus['stand']['summe'] == 42
            d = json.loads(welt.pfad.read_text(encoding='utf-8'))['daten']
            assert d['preisliste']['kosten']['bekannt_eur'] == 42
            assert d['kacheln']['rk_zahlt']['text'] == '42 €'
            assert ad.PREIS_WARNUNG in d['kacheln']['rk_bringt']['pillen']
            assert ad.PREIS_WARNUNG in d['kacheln']['rk_bringt']['detail']['hinweise']
            assert not job.done(), 'Probe muss waehrend des Quellenlaufs lesen'
        finally:
            frei.set()
        assert job.result(TEST_DECKEL_S)['zustand'] == 'ok'


def test_w16_uebersicht_sofort_gleich(welt):
    # Nachbar: Quelle prueft die Kachel, neu: echter POST + index bytegleich.
    index = welt.ziel / 'assets/daten/index.json'
    index.write_bytes(b'{"bleibt":"gleich"}')
    vor = index.read_bytes()
    assert anfrage(welt, 'POST', '/eingabe', daten=zahlung())[0] == 200
    d = json.loads(welt.pfad.read_text(encoding='utf-8'))['daten']
    p = rq.preisteil(jetzt=JETZT, konten=d['konten_orca'])
    assert d['kacheln']['rk_zahlt'] == rq.preiskachel(p, d['konten_orca'])
    assert index.read_bytes() == vor
    assert ad.PREIS_WARNUNG in d['kacheln']['rk_bringt']['pillen']
    assert ad.PREIS_WARNUNG in d['kacheln']['rk_bringt']['detail']['hinweise']


def test_w16_ohne_langfuse_bleibt_ertrag_stehen(welt, monkeypatch):
    vor = deepcopy(welt.voll['kacheln']['rk_bringt'])
    assert anfrage(welt, 'POST', '/eingabe', daten=zahlung())[0] == 200
    nach = json.loads(welt.pfad.read_text(encoding='utf-8'))['daten']['kacheln']['rk_bringt']
    nach['pillen'].remove(ad.PREIS_WARNUNG)
    nach['detail']['hinweise'].remove(ad.PREIS_WARNUNG)
    assert nach == vor
    assert welt.dienst.nachzug.thread is None
    # Eine Zeit wird nur versprochen, wenn der letzte Lauf hoechstens einen Takt alt ist.
    assert 'rechnet in spätestens 15 Minuten nach' in welt.dienst.nachzug.lage(JETZT)['meldung']
    assert 'rechnet später nach' in welt.dienst.nachzug.lage(JETZT + timedelta(minutes=16))['meldung']
    # Mit Anschluss: eine laufende Arbeit und genau ein Folgelauf, auch bei
    # vielen Eingaben. Ereignisse statt Schlafen steuern beide Arbeitsphasen.
    for n in lm.UMGEBUNG:
        monkeypatch.setenv(n, 'erfundener-testzugang')
    drin, frei = threading.Event(), threading.Event()
    aufrufe = []
    def sammeln(*a, **k):
        aufrufe.append(1)
        drin.set()
        assert frei.wait(TEST_DECKEL_S)
        return dict(zustand='ok')
    monkeypatch.setattr(ce, 'sammeln_quelle', sammeln)
    n = ad.Nachzug(welt.ziel, lambda e: None)
    try:
        n.anstossen()
        assert drin.wait(TEST_DECKEL_S)
        for _ in range(20):
            n.anstossen()
        assert n.lage()['laeuft']
        frei.set()
        with n.cv:
            assert n.cv.wait_for(lambda: len(aufrufe) == 2 and not n.aktiv and not n.folge, TEST_DECKEL_S)
        assert aufrufe == [1, 1]
    finally:
        frei.set()
        n.schliessen()


def test_w16_code_aenderung_beendet_dienst(welt, monkeypatch):
    drin, frei = threading.Event(), threading.Event()
    echt = ad.uebersicht_sofort
    def wartet(*a, **k):
        drin.set()
        assert frei.wait(TEST_DECKEL_S)
        return echt(*a, **k)
    monkeypatch.setattr(ad, 'uebersicht_sofort', wartet)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(anfrage, welt, 'POST', '/eingabe', daten=zahlung())
        try:
            assert drin.wait(TEST_DECKEL_S)
            welt.code.write_text('# neuer code', encoding='utf-8')
            # Dienst erkennt die Aenderung ueber denselben echten Monitor.
            welt.dienst.service_actions()
            welt.thread.join(TEST_DECKEL_S)
            assert not welt.thread.is_alive()
            assert not job.done(), 'Laufende Anfrage wurde abgerissen'
        finally:
            frei.set()
        status, _, aus = job.result(TEST_DECKEL_S)
        assert status == 200 and aus['art'] == 'gespeichert'


def test_w16_port_belegt_meldet_grund(welt, monkeypatch):
    monkeypatch.setenv('KS_COCKPIT_ORDNER', str(welt.ziel))
    monkeypatch.setenv('KS_ABO_PORT', str(welt.dienst.server_port))
    monkeypatch.setenv('KS_ORCA_BIN', 'test-orca')  # main darf nur testweise aendern.
    assert ad.main([]) == 1
    logs = list(welt.ziel.glob('abo_dienst_*.jsonl'))
    assert len(logs) == 1
    z = json.loads(logs[0].read_text(encoding='utf-8').splitlines()[-1])
    assert z['ereignis'] == 'start_fehler'
    assert z['grund'] == 'Port bereits belegt. Dienst startet nicht.'


def test_w16_protokoll_ohne_betraege(welt):
    d = zahlung()
    d['betrag'] = '12345,67'  # Erfunden, als Ereignistext eindeutig erkennbar.
    d['betrag_bestaetigt'] = 'ja'  # Ueber der Rueckfrage-Grenze.
    assert anfrage(welt, 'POST', '/eingabe', daten=d)[0] == 200
    logs = list(welt.ziel.glob('abo_dienst_*.jsonl'))
    assert len(logs) == 1
    zeilen = [json.loads(z) for z in logs[0].read_text().splitlines()]
    assert zeilen and all(set(z) == {'zeit', 'ereignis'} for z in zeilen)
    assert all('12345' not in z['ereignis'] for z in zeilen)
    assert 'Command Code' not in str(zeilen)
    assert all(z['ereignis'].isidentifier() for z in zeilen)


def _liste_setzen(welt, abos, *, journal=None, aufladbar=None):
    d = rk._leer()
    d['abos'] = [dict(anbieter='Claude', bezeichnung='A', betrag=b, ab=a, bis=e)
                 for a, e, b in abos]
    d['journal'] = [] if journal is None else journal
    d['aufladbar'] = [] if aufladbar is None else aufladbar
    assert az.aendere(rk.ABLAGE_NAME, lambda alt: d, lambda t: pytest.fail(t))


def test_w16_antwort_waehrend_nachrechnen(welt, monkeypatch):
    # Stoerfall: ein fremder Schreiber haelt die Dateisperre laenger.
    # Normale Quellen halten sie NICHT mehr; das prueft der echte Sammlertest.
    # Die Antwort und weitere Eingaben duerfen auch im Stoerfall nicht haengen.
    drin, frei = threading.Event(), threading.Event()
    def quelle(*a, **k):
        with ce.lauf_sperre(welt.ziel, 'realkosten.lock'):
            drin.set()
            assert frei.wait(TEST_DECKEL_S)
        return {'zustand': 'ok'}
    monkeypatch.setattr(ce, 'sammeln_quelle', quelle)
    welt.dienst.nachzug.angeschlossen = True
    with ThreadPoolExecutor(max_workers=1) as pool:
        welt.dienst.nachzug.anstossen()
        try:
            assert drin.wait(TEST_DECKEL_S)
            for betrag, summe in [('25', 42), ('30', 72)]:
                d = zahlung()
                d['betrag'] = betrag
                job = pool.submit(anfrage, welt, 'POST', '/eingabe', daten=d)
                status, _, aus = job.result(TEST_DECKEL_S)
                assert not frei.is_set(), 'Antwort muss vor Ende der Quelle kommen'
                assert status == 200 and aus['art'] == 'gespeichert'
                assert aus['stand']['summe'] == summe
                assert aus['stand']['uebersicht']['meldung'] == 'Die Übersicht rechnet gerade nach.'
        finally:
            frei.set()
    # Zweite Eingabe waehrend die erste nur noch ihre Anzeige erneuert:
    # Das Schreibschloss darf diese Phase nicht umfassen. Die eigene
    # Bestaetigung darf nicht versehentlich zur zweiten Zahlung gehoeren.
    angehalten, weiter = threading.Event(), threading.Event()
    echt = ad.uebersicht_sofort
    def anzeigen(*a, **k):
        if k.get('jetzt') is not None and not angehalten.is_set():
            angehalten.set()
            assert weiter.wait(TEST_DECKEL_S)
        return echt(*a, **k)
    monkeypatch.setattr(ad, 'uebersicht_sofort', anzeigen)
    with ThreadPoolExecutor(max_workers=2) as pool:
        d1, d2 = zahlung(), zahlung()
        d1['betrag'], d2['betrag'] = '35', '40'
        erste = pool.submit(anfrage, welt, 'POST', '/eingabe', daten=d1)
        try:
            assert angehalten.wait(TEST_DECKEL_S)
            zweite = pool.submit(anfrage, welt, 'POST', '/eingabe', daten=d2).result(TEST_DECKEL_S)
            assert zweite[0] == 200 and zweite[2]['stand']['summe'] == 147
            assert not erste.done(), 'Erste Anfrage ist noch im Anzeigeschritt'
        finally:
            weiter.set()
        aus = erste.result(TEST_DECKEL_S)[2]
        assert '35 €' in aus['gespeichert']['text']
        assert aus['gespeichert']['zeit'] != zweite[2]['gespeichert']['zeit']
    welt.dienst.nachzug.schliessen()
    assert json.loads(welt.pfad.read_text(encoding='utf-8'))['daten']['preisliste']['kosten']['bekannt_eur'] == 147


@pytest.mark.parametrize('segmente,preis,notizen', [
    ([(None, '2026-12-14', 137), ('2026-12-15', None, 200)], '200', ['bis 14. Dezember 137 €', 'ab 15. Dezember 200 €']),
    ([(None, '2026-12-14', 137)], '137', ['endete am 14. Dezember']),
    ([(None, '2026-09-30', 170), ('2026-10-01', '2026-10-31', 137)], '137', ['Zurzeit kein laufendes Abo', 'endete am 31. Oktober']),
    ([(None, '2026-12-10', 137), ('2026-12-25', None, 200)], '200', ['Zurzeit kein laufendes Abo', 'ab 25. Dezember 200 €', 'kein Abo vom 11. Dezember bis 24. Dezember']),
    ([(None, '2026-12-10', 137), ('2026-12-15', None, 200)], '200', ['kein Abo vom 11. Dezember bis 14. Dezember']),
    ([(None, '2026-10-31', 137), ('2027-02-01', None, 200)], '200', ['Zurzeit kein laufendes Abo', 'ab 1. Februar 2027 200 €']),
    ([('2027-01-01', None, 200)], '200', ['beginnt am 1. Januar 2027']),
    ([(None, '2026-12-04', 137), ('2026-12-05', '2026-12-14', 190), ('2026-12-15', '2026-12-31', 200), ('2027-01-01', None, 210)], '200', ['bis 4. Dezember 137 €', 'ab 5. Dezember 190 €', 'ab 15. Dezember 200 €', 'ab 1. Januar 2027 210 €']),
])
def test_w16_stand_je_abo_zeile(welt, segmente, preis, notizen):
    # Nachbar: test_w16_uebersicht_sofort_gleich prueft nur Summen, keine Zeile.
    _liste_setzen(welt, segmente)
    st = ad.stand(welt.ziel, welt.dienst.nachzug, jetzt=JETZT)
    zeile = next(p for p in st['anbieter'] if p['name'] == 'Claude')['abos'][0]
    assert zeile['preis'] == preis
    for text in notizen:
        assert text in zeile['notiz']


@pytest.mark.parametrize('beginn,ende', [(None, '2026-12-14'), ('2026-11-01', '2026-12-14'), ('2027-01-01', '2027-01-31')])
def test_w16_erstpreis_trifft_die_richtige_stelle(welt, beginn, ende):
    # Nachbar: jede_aktion prueft nur Befehlsform, nicht welchen Abschnitt sie trifft.
    folge = '2027-02-01' if beginn == '2027-01-01' else '2026-12-15'
    _liste_setzen(welt, [(beginn, ende, None), (folge, None, 200)])
    status, _, st = anfrage(welt)
    assert status == 200
    aufgabe = next(x for x in st['aufgaben'] if x['art'] == 'erstpreis')
    assert aufgabe['ab'] == beginn
    d = dict(aktion='erstpreis', anbieter='Claude', name='A', betrag='137', ab=beginn or '')
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=d)
    assert status == 200 and aus['art'] == 'gespeichert'
    assert [(a['ab'], a['bis'], a['betrag']) for a in _LADER()['abos']] == [(beginn, ende, 137), (folge, None, 200)]
    # Alte Aufgaben duerfen nach fremdem Preis-Nachtrag nichts ueberschreiben.
    vor = welt.liste.read_bytes()
    assert anfrage(welt, 'POST', '/eingabe', daten=d)[0] == 422
    assert welt.liste.read_bytes() == vor


@pytest.mark.parametrize('roh', [b'{kaputt', b'{"daten":{}}', b'{"daten":' + b'[' * 1100 + b'0' + b']' * 1100 + b'}'], ids=['json', 'schema', 'tief'])
def test_w16_uebersicht_kaputt_sperrt_eingabe_nicht(welt, roh):
    # Nachbar: unlesbare_liste; neu: nur abgeleitete Datei defekt, auch zu tief.
    welt.pfad.write_bytes(roh)
    status, _, aus = anfrage(welt)
    assert status == 200 and aus['merkmal']
    assert aus['konten_orca'] is None
    assert 'Übersicht' in aus['uebersicht']['meldung']
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=zahlung())
    assert status == 200 and len(_LADER()['aufladungen']) == 1
    assert 'Preisliste' not in aus['meldung']


def test_w16_neues_abo_mit_laufendem_namen(welt):
    # Nachbar: jede_aktion; neu: Zeit-Ueberschneidung unter dem Ablage-Schloss.
    d = dict(aktion='neu', anbieter='Claude', name='A', betrag='100', ab='2026-12-21', aufladbar='nein')
    vor = welt.liste.read_bytes()
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=d)
    assert status == 422 and 'anderen Namen' in aus['meldung']
    assert welt.liste.read_bytes() == vor
    _liste_setzen(welt, [(None, '2026-10-31', 137)])
    assert anfrage(welt, 'POST', '/eingabe', daten=d)[0] == 200
    assert len(_LADER()['abos']) == 2


@pytest.mark.parametrize('segmente,erwartet', [
    ([(None, '2026-10-31', 10)], False),
    ([('2027-01-01', None, 10)], False),
    ([(None, None, 10)], True), ([], True),
])
def test_w16_aufladungsfrage_nur_bei_laufendem_abo(welt, segmente, erwartet):
    # Nachbar: doppelzahlung; neu: gleiche Aktivitaets-Regel wie monatskosten.
    _liste_setzen(welt, segmente, aufladbar=['Claude'])
    st = ad.stand(welt.ziel, welt.dienst.nachzug, jetzt=JETZT)
    assert any(x['art'] == 'aufladung' and x['anbieter'] == 'Claude' for x in st['aufgaben']) is erwartet
    assert any('Aufladungen Claude unbekannt' == x for x in st['kosten']['gruende']) is erwartet


@pytest.mark.parametrize('alt', ['betrag', 'kennung', 'unbekannt', 'datum'])
def test_w16_altes_journal_sperrt_nicht(welt, alt):
    # Nachbar: unlesbare_liste; neu: vom Listenleser erlaubtes altes Journal.
    vorher = rk._stand(_LADER())
    journal = [dict(zeit=f'2026-12-{i:02}T12:00:00+00:00', eingabe=['kurs', '1.2', 'usd-je-eur', '2026-12-01'], vorher=deepcopy(vorher)) for i in range(1, 10)]
    if alt == 'betrag':
        journal[0]['eingabe'] = ['aufladung', 'Claude', '2026-12-01', 'alter Betrag']
    elif alt == 'kennung':
        journal[1]['zeit'] = journal[0]['zeit']
    elif alt == 'unbekannt':
        journal[-1]['eingabe'] = ['alter-befehl', 'geheim']
    else:
        journal[-1]['eingabe'] = ['ende', 'Claude', 'A', 'kein Datum']
    assert az.aendere(rk.ABLAGE_NAME, lambda d: {**d, 'journal': journal})
    status, _, st = anfrage(welt)
    assert status == 200 and len(st['verlauf']) == 8
    if alt in {'unbekannt', 'datum'}:
        assert st['verlauf'][0]['text'] == 'Eingabe im Cockpit'
        assert not st['verlauf'][0]['ruecknehmbar']
    if alt == 'kennung':
        assert not any(z['ruecknehmbar'] for z in st['verlauf'])


@pytest.mark.parametrize('fehler', ['merkmal', 'herkunft', 'pfad', 'typ', 'laenge'])
def test_w16_ablehnung_kommt_an(welt, monkeypatch, fehler):
    # Nachbar: fremde_anfrage schickt alles gemeinsam; neu: Header/Body getrennt.
    import http.client
    gelesen = threading.Event()
    echt = ad.Anfrage.do_POST
    senden = ad.Anfrage.send_response
    class Leser:
        def __init__(self, quelle):
            self.quelle, self.zahl = quelle, 0
        def __getattr__(self, name):
            return getattr(self.quelle, name)
        def read1(self, n):
            teil = self.quelle.read1(n)
            self.zahl += len(teil)
            return teil
        def read(self, n):
            teil = self.quelle.read(n)
            self.zahl += len(teil)
            return teil
    def post(self):
        self.rfile = Leser(self.rfile)
        gelesen.set()
        return echt(self)
    def antwort(self, code, *a, **k):
        if self.command == 'POST':
            assert self.rfile.zahl > 0, 'Ablehnung vor dem Lesen des getrennten Koerpers'
        return senden(self, code, *a, **k)
    monkeypatch.setattr(ad.Anfrage, 'do_POST', post)
    monkeypatch.setattr(ad.Anfrage, 'send_response', antwort)
    body = json.dumps(zahlung()).encode()
    headers = {'Host': welt.host, 'Origin': welt.origin, 'Content-Type': 'application/json',
               'Content-Length': str(len(body)), 'X-KS-Merkmal': welt.dienst.merkmal}
    pfad = '/eingabe'
    if fehler == 'merkmal':
        headers['X-KS-Merkmal'] = 'alter-dienst'
    elif fehler == 'herkunft':
        headers['Origin'] = 'http://fremd.invalid'
    elif fehler == 'pfad':
        pfad = '/falsch'
    elif fehler == 'typ':
        headers['Content-Type'] = 'text/plain'
    else:
        body = b'x' * (ad.MAX_ANFRAGE_BYTE + 1)
        headers['Content-Length'] = str(len(body))
    c = http.client.HTTPConnection('127.0.0.1', welt.dienst.server_port, timeout=TEST_DECKEL_S)
    try:
        c.putrequest('POST', pfad, skip_host=True)
        for k, v in headers.items():
            c.putheader(k, v)
        c.endheaders()
        assert gelesen.wait(TEST_DECKEL_S)
        c.send(body)
        antwort = c.getresponse()
        aus = json.loads(antwort.read())
        assert antwort.status == {'merkmal': 409, 'herkunft': 403, 'pfad': 404, 'typ': 415, 'laenge': 413}[fehler]
        assert aus['gespeichert'] is None
    finally:
        c.close()
    if fehler == 'merkmal':
        assert anfrage(welt)[2]['merkmal'] == welt.dienst.merkmal
        assert anfrage(welt, 'POST', '/eingabe', daten=zahlung())[0] == 200
        assert len(_LADER()['aufladungen']) == 1


def test_w16_meldungen_in_alltagssprache(welt, monkeypatch):
    # Nachbar: fehler_vor_und_nach; neu: CLI-Fehler an echter HTTP-Produktgrenze.
    texte = ['Kein laufender Eintrag; nutze abo mit ab <Datum>',
             'Eine spätere Eingabe baut darauf auf: preis Claude A 999 ab 2026-12-01',
             'Voraussetzung fehlt für abo Claude A 999: Fehler', 'UNBEKANNTER BEFEHL preis 999']
    protokoll = []
    monkeypatch.setattr(welt.dienst, '_protokoll', protokoll.append)
    for text in texte:
        monkeypatch.setattr(rk, 'ausfuehren', lambda *a, **k: (2, [], [text]))
        status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=zahlung())
        assert status == 422
        assert all(wort not in aus['meldung'] for wort in ['abo ', 'preis ', '999', '<Datum>', 'UNBEKANNTER'])
    assert 'meldung_unbekannt' in protokoll


def test_w16_start_und_ende_echt(tmp_path, monkeypatch):
    # V1: ein Hüllen-Test fuer __main__; geordnetes Ende durch Code-Nachzug.
    import os
    import subprocess
    import sys
    import time
    code = tmp_path / 'scripts'
    code.mkdir()
    for modul in (ad, rk, rq, ce):
        (code / Path(modul.__file__).name).write_bytes(Path(modul.__file__).read_bytes())
    quelle = code / 'cockpit_abo_dienst.py'
    env = dict(os.environ, KS_ABLAGE_ORDNER=str(tmp_path / 'ablage_zustand'),
               KS_COCKPIT_ORDNER=str(tmp_path / 'cockpit'),
               PYTHONPATH=os.pathsep.join([str(ce.ROOT / 'scripts'), str(ce.ROOT)]))
    for n in lm.UMGEBUNG:
        env.pop(n, None)
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        cockpit_port = s.getsockname()[1]
    env.update(KS_ABO_PORT=str(port), KS_COCKPIT_PORT=str(cockpit_port))
    with subprocess.Popen([sys.executable, str(quelle)], env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as p:
        try:
            ende = time.monotonic() + TEST_DECKEL_S
            while True:
                assert p.poll() is None, 'Dienst vor erster Antwort beendet'
                try:
                    w = SimpleNamespace(dienst=SimpleNamespace(server_port=port), host=f'127.0.0.1:{port}', origin=f'http://127.0.0.1:{cockpit_port}')
                    status, _, st = anfrage(w)
                    break
                except OSError:
                    if time.monotonic() >= ende:
                        pytest.fail('Dienst antwortet nicht')
                    threading.Event().wait(0.01)  # Zustandspoll, kein Verdachtsschlaf.
            assert status == 200 and st['merkmal']
            quelle.write_bytes(quelle.read_bytes() + b'\n# Code-Nachzug\n')
            assert p.wait(timeout=TEST_DECKEL_S) == 0
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=TEST_DECKEL_S)
    logs = list((tmp_path / 'cockpit').glob('abo_dienst_*.jsonl'))
    ereignisse = [json.loads(z)['ereignis'] for z in logs[0].read_text().splitlines()]
    assert ereignisse[0] == 'start' and ereignisse[-1] == 'ende'
    assert 'code_geaendert' in ereignisse


def test_w16_verbindungsfrist_auch_bei_troepfeln(welt, monkeypatch):
    # Nachbar: test_w16_haengende_verbindung_blockiert_nicht; dauernd neue Bytes.
    # Der 0.02-s-Takt ist der Angriff selbst, keine Schlaf-Synchronisation (H2).
    monkeypatch.setattr(ad, 'VERBINDUNG_S', 0.15)
    ende = threading.Event()
    with socket.create_connection(('127.0.0.1', welt.dienst.server_port), TEST_DECKEL_S) as s:
        s.settimeout(1)  # Test-Haengerdeckel deutlich ueber der gestellten Produktfrist.
        s.sendall(b'GET /stand HTTP/1.1\r\nX-Test: ')
        def tropfen():
            while not ende.wait(0.02):
                try:
                    s.sendall(b'x')
                except OSError:
                    return
        thread = threading.Thread(target=tropfen)
        thread.start()
        try:
            try:
                s.recv(65536)  # Antwort oder EOF belegt das Ende trotz weiterer Bytes.
            except ConnectionResetError:
                pass
        finally:
            ende.set()
            thread.join(TEST_DECKEL_S)
            assert not thread.is_alive()


def test_w16_kontenzahl_verbraucht_kein_langfuse_budget(daten, monkeypatch):
    # Nachbar: test_w16_ohne_langfuse_bleibt_ertrag_stehen; Budgetbeginn vor Netz.
    import cockpit_orca_limits as limits
    import cockpit_quellen as cq
    uhr, fristen = [100.0], []
    monkeypatch.setattr(rq, 'monotonic', lambda: uhr[0])
    def konten():
        uhr[0] += 7
        return 1
    monkeypatch.setattr(limits, 'konten_zahl', konten)
    indiz = rq._indiz
    def pruefe(jetzt, ende, *a):
        fristen.append(ende - uhr[0])
        return indiz(jetzt, ende, *a)
    monkeypatch.setattr(rq, '_indiz', pruefe)
    daten[0]()
    assert fristen == [cq.LF_BUDGET_S]


def test_w16_abhaengige_eingabe_wird_genannt(welt):
    # Nachbar: test_w16_doppelzahlung_fragt_nach; hier scheitert gezielte Ruecknahme.
    neu = dict(aktion='neu', anbieter='Testdienst', name='Abo', betrag='20',
               ab=JETZT.date().isoformat(), aufladbar='ja')
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=neu)
    assert code == 200
    zeit = aus['gespeichert']['zeit']
    p = zahlung()
    p['anbieter'] = 'Testdienst'
    assert anfrage(welt, 'POST', '/eingabe', daten=p)[0] == 200
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=dict(aktion='zuruecknehmen', zeit=zeit))
    assert code == 422
    assert 'Testdienst heute mit 25 € aufgeladen' in aus['meldung']
    assert '21. Dezember' in aus['meldung']
    assert aus['blockierende_eingabe']['eingabe'] == ['aufladung', 'Testdienst', '2026-12-21', '25']


def test_w16_beenden_nennt_weggefallene_preise(welt):
    # Nachbar: test_w16_jede_aktion_genau_ein_befehl prueft nicht die Verlustmeldung.
    assert rk.ausfuehren(['abo', 'Claude', 'A', '20', 'ab', '2027-02-01'])[0] == 0
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=dict(
        aktion='ende', anbieter='Claude', name='A', bis='2026-12-31'))
    assert code == 200
    assert '20 €' in aus['gespeichert']['text']
    assert '1. Februar' in aus['gespeichert']['text']
    assert 'weggefallen' in aus['gespeichert']['text']


def _uhr_stellen(monkeypatch, jetzt=JETZT):
    """Nur die Uhr des Standes stellen; HTTP, Rechnen und Schreiben bleiben echt."""
    zeit = [jetzt]
    echt = ad.stand
    monkeypatch.setattr(ad, 'stand', lambda z, n, **kw: echt(z, n, **{**kw, 'jetzt': zeit[0]}))
    return zeit


def _abo(anbieter, name, betrag, ab=None, bis=None):
    return dict(anbieter=anbieter, bezeichnung=name, betrag=betrag, ab=ab, bis=bis)


def _monatsliste(welt, abos, *, aufladungen=(), keine=()):
    d = rk._leer()
    d['abos'] = abos
    d['aufladbar'] = ['Command Code']
    d['aufladungen'] = [dict(anbieter='Command Code', datum=t, betrag=b) for t, b in aufladungen]
    if keine:
        d['keine_aufladung'] = [dict(anbieter='Command Code', monat=m) for m in keine]
    assert az.aendere(rk.ABLAGE_NAME, lambda alt: d, lambda t: pytest.fail(t))


def _im_monat(welt, *monate, methode='GET', **kw):
    pfad = '/stand' if methode == 'GET' else '/eingabe'
    return anfrage(welt, methode, pfad, kopf=lambda h: h + [('X-KS-Monat', m) for m in monate], **kw)


def _zeilen(stand, anbieter):
    return {z['name']: z for p in stand['anbieter'] if p['name'] == anbieter for z in p['abos']}


def test_w16_stand_je_monat(welt, monkeypatch):
    # Nachbar: test_w16_stand_je_abo_zeile prueft nur den laufenden Monat.
    _uhr_stellen(monkeypatch)
    _monatsliste(welt, [_abo('Claude', 'A', 137), _abo('Claude', 'B', 83, '2026-12-01'),
                        _abo('Command Code', 'Abo', 17)],
                 aufladungen=[('2026-11-12', 7), ('2026-12-05', 29)])
    code, _, st = _im_monat(welt, '2026-11')
    assert code == 200
    assert st['summe'] == 161
    assert (st['gezeigt'], st['gezeigt_name'], st['lage']) == ('2026-11', 'November', 'vergangen')
    assert st['heute'] == JETZT.date().isoformat() and st['monat'] == 'Dezember'
    assert list(_zeilen(st, 'Claude')) == ['A']
    cc = next(p for p in st['anbieter'] if p['name'] == 'Command Code')
    assert (cc['summe'], cc['aufladungen']['zahl'], cc['aufladungen']['summe']) == ('24 €', 1, '7 €')
    assert [z['datum'] for z in cc['aufladungen']['eintraege']] == ['2026-11-12']
    assert not [a for a in st['aufgaben'] if a['art'] != 'aufladung']
    assert anfrage(welt)[2]['summe'] == 266


def test_w16_monat_grenzen(welt, monkeypatch):
    # Nachbar: test_w16_stand_je_monat waehlt nur einen erreichbaren Monat.
    uhr = _uhr_stellen(monkeypatch)
    _monatsliste(welt, [_abo('Claude', 'A', 137)])
    def grenzen(monat):
        st = _im_monat(welt, monat)[2]
        return st['gezeigt'], st['lage'], st['zurueck'], st['vor']
    assert grenzen('2026-11') == ('2026-11', 'vergangen', None, '2026-12')
    assert grenzen('2027-01') == ('2027-01', 'kommend', '2026-12', None)
    for draussen in ('2026-10', '2027-02', '0000-01'):
        assert grenzen(draussen) == ('2026-12', 'laufend', '2026-11', '2027-01')
    assert anfrage(welt)[2]['gezeigt'] == '2026-12'
    # Jede Art Eintrag verschiebt die fruehe Grenze, ein Abo ohne Beginn nicht.
    for kw in (dict(aufladungen=[('2026-10-05', 7)]), dict(keine=['2026-10'])):
        _monatsliste(welt, [_abo('Claude', 'A', 137)], **kw)
        assert grenzen('2026-10') == ('2026-10', 'vergangen', None, '2026-11')
    _monatsliste(welt, [_abo('Claude', 'A', 137, '2026-09-15')])
    assert grenzen('2026-09') == ('2026-09', 'vergangen', None, '2026-10')
    # Ueber den Jahreswechsel.
    uhr[0] = datetime.fromisoformat('2027-01-02T12:00:00+01:00')
    _monatsliste(welt, [_abo('Claude', 'A', 137)])
    st = _im_monat(welt, '2026-12')[2]
    assert (st['gezeigt'], st['gezeigt_name'], st['zurueck'], st['vor_name']) == ('2026-12', 'Dezember 2026', None, 'Januar')
    assert grenzen('2027-02') == ('2027-02', 'kommend', '2027-01', None)
    assert grenzen('2026-11') == ('2027-01', 'laufend', '2026-12', '2027-02')


def test_w16_monat_kopfzeile_geprueft(welt, monkeypatch):
    # Nachbar: test_w16_fremde_anfrage_abgewiesen kennt die Monats-Kopfzeile nicht.
    _uhr_stellen(monkeypatch)
    status, headers, _ = anfrage(welt, 'OPTIONS', '/stand')
    assert status == 200 and 'X-KS-Monat' in headers['Access-Control-Allow-Headers']
    vor = welt.liste.read_bytes()
    for monate in (['2026-13'], ['2026-1'], ['2026-11-01'], [''], ['2026-11', '2026-11']):
        assert _im_monat(welt, *monate)[0] == 400, monate
        code, _, aus = _im_monat(welt, *monate, methode='POST', daten=zahlung())
        assert code == 400 and aus['stand'] is None, monate
        assert welt.liste.read_bytes() == vor
    # Gueltig: Die Antwort zeigt den Monat, geschrieben wird dasselbe wie ohne.
    code, _, aus = _im_monat(welt, '2026-11', methode='POST', daten=zahlung())
    assert code == 200 and aus['stand']['gezeigt'] == '2026-11'
    assert _LADER()['aufladungen'] == [dict(anbieter='Command Code', datum=JETZT.date().isoformat(), betrag=25)]


def test_w16_keine_aufladung_nicht_im_kommenden_monat(welt, monkeypatch):
    # Nachbar: test_w16_jede_aktion_genau_ein_befehl prueft nur den laufenden Monat.
    _uhr_stellen(monkeypatch)
    vor = welt.liste.read_bytes()
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=dict(
        aktion='keine', anbieter='Command Code', monat='2027-01'))
    assert code == 422
    assert aus['art'] == 'monat'
    assert 'Monat' in aus['meldung']
    assert welt.liste.read_bytes() == vor
    assert anfrage(welt, 'POST', '/eingabe', daten=dict(
        aktion='keine', anbieter='Command Code', monat='2026-11'))[0] == 200
    assert _LADER()['keine_aufladung'] == [dict(anbieter='Command Code', monat='2026-11')]
    assert not [a for a in _im_monat(welt, '2026-11')[2]['aufgaben'] if a['art'] == 'aufladung']
    assert [a for a in anfrage(welt)[2]['aufgaben'] if a['art'] == 'aufladung']


def test_w16_vorschau_ohne_vorgemerkte_aufladung(welt, monkeypatch):
    # Nachbar: test_w16_stand_je_monat hat keine Aufladung im kommenden Monat. W13 Beispiel 55.
    _uhr_stellen(monkeypatch)
    _monatsliste(welt, [_abo('Claude', 'A', 137, None, '2026-12-31'), _abo('Claude', 'A', 83, '2027-01-01'),
                        _abo('Command Code', 'Abo', 17)],
                 aufladungen=[('2027-01-05', 29)])
    st = _im_monat(welt, '2027-01')[2]
    cc = next(p for p in st['anbieter'] if p['name'] == 'Command Code')
    assert (st['lage'], st['summe'], st['kosten']['bekannt_eur']) == ('kommend', 100, 100)
    assert (cc['summe'], cc['anteil']) == ('17 €', 17)
    assert (cc['aufladungen']['zahl'], cc['aufladungen']['summe'], cc['aufladungen']['eintraege']) == (0, '0 €', [])


def test_w16_zeile_passt_zur_monatssumme(welt, monkeypatch):
    # Nachbar: test_w16_stand_je_monat; hier mehrere Abschnitte desselben Abos.
    _uhr_stellen(monkeypatch)
    _monatsliste(welt, [
        _abo('Claude', 'A', 137, None, '2026-11-15'), _abo('Claude', 'A', 83, '2026-12-01'),
        _abo('Claude', 'B', 29, '2027-01-15'),
        _abo('Claude', 'C', 17, None, '2026-11-09'), _abo('Claude', 'C', 7, '2026-11-10', '2026-11-15')])
    st = _im_monat(welt, '2026-11')[2]
    zeilen = _zeilen(st, 'Claude')
    assert {n: z['preis'] for n, z in zeilen.items()} == {'A': '137', 'C': '17'}
    assert st['kosten']['anbieter']['Claude']['abo_eur'] == 137 + 17
    assert 'kein Abo vom 16. November bis 30. November' in zeilen['A']['notiz']
    assert 'Preiswechsel im Monat: für November zählt 17 €' in zeilen['C']['notiz']
    assert 'endete am 15. November' in zeilen['C']['notiz']
    st = _im_monat(welt, '2027-01')[2]
    zeilen = _zeilen(st, 'Claude')
    assert {n: z['preis'] for n, z in zeilen.items()} == {'A': '83', 'B': '29'}
    assert st['kosten']['anbieter']['Claude']['abo_eur'] == 83 + 29
    assert 'ab 15. Januar 2027 29 €' in zeilen['B']['notiz']


def test_w16_konto_ohne_preis_nur_eine_aufgabe(welt):
    # Nachbar: test_w16_stand_je_abo_zeile; Konto existiert, nur sein Preis fehlt.
    def luecke(d):
        d['abos'][0]['betrag'] = None
        return d
    assert az.aendere(rk.ABLAGE_NAME, luecke, lambda t: pytest.fail(t))
    h = json.loads(welt.pfad.read_text(encoding='utf-8'))
    h['daten']['konten_orca'] = 1
    ce.json_schreiben(welt.pfad, h)
    code, _, aus = anfrage(welt)
    assert code == 200
    assert len([a for a in aus['aufgaben'] if a['anbieter'] == 'Claude']) == 1
    assert next(a for a in aus['aufgaben'] if a['anbieter'] == 'Claude')['art'] == 'erstpreis'


def test_w16_anbieter_andere_schreibweise(welt):
    # Nachbar: test_w16_neues_abo_mit_laufendem_namen; Anbieter ohne Abo.
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=dict(aktion='neu',
        anbieter='agy', name='Abo', betrag='17', ab='2026-12-01', aufladbar='nein'))
    assert code == 200
    assert any(a['anbieter'] == 'Agy' for a in rk.lade_preisliste()['abos'])
    assert not any(a['anbieter'] == 'agy' for a in rk.lade_preisliste()['abos'])
    assert not any(a['anbieter'] == 'Agy' and a['art'] == 'neu' for a in aus['stand']['aufgaben'])


@pytest.mark.parametrize('aktion', ['erstpreis', 'preis'])
def test_w16_erster_preis_ist_kein_verlust(welt, aktion):
    # Nachbar: test_w16_beenden_nennt_weggefallene_preise ist ein echter Verlust.
    _liste_setzen(welt, [(None, None, None)])
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=dict(
        aktion=aktion, anbieter='Claude', name='A', betrag='90',
        ab='' if aktion == 'erstpreis' else JETZT.date().isoformat()))
    assert code == 200
    assert 'weggefallen' not in aus['gespeichert']['text']
    assert [a['betrag'] for a in _LADER()['abos'] if a['bezeichnung'] == 'A'][-1] == 90


def test_w16_ruecknahme_nennt_die_eingabe(welt):
    # Nachbar: test_w16_eigene_seite_darf_schreiben liest keinen Ruecknahme-Text.
    assert anfrage(welt, 'POST', '/eingabe', daten=zahlung())[0] == 200
    zeit = _LADER()['journal'][-1]['zeit']
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=dict(aktion='zuruecknehmen', zeit=zeit))
    assert code == 200
    erwartet = 'Zurückgenommen: Aufladung Command Code 25 € '
    assert aus['gespeichert']['text'] == erwartet + 'von heute'
    for tage, wann in [(0, 'von heute'), (1, 'von gestern'), (20, 'vom 21. Dezember 2026')]:
        st = ad.stand(welt.ziel, welt.dienst.nachzug, jetzt=JETZT + timedelta(days=tage))
        assert st['verlauf'][0]['text'] == erwartet + wann
    zeit = _LADER()['journal'][-1]['zeit']
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=dict(aktion='zuruecknehmen', zeit=zeit))
    assert code == 200
    assert aus['stand']['verlauf'][0]['text'] == 'Wiederhergestellt: Aufladung Command Code 25 € von heute'


def test_w16_hoher_betrag_fragt_einmal(welt):
    # Nachbar: test_w16_doppelzahlung_fragt_nach fragt nur bei gleicher Zahlung.
    vor = welt.liste.read_bytes()
    d = dict(aktion='preis', anbieter='Claude', name='A', betrag='2001', ab=JETZT.date().isoformat())
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=d)
    assert code == 409 and aus['art'] == 'hoch' and welt.liste.read_bytes() == vor
    assert anfrage(welt, 'POST', '/eingabe', daten=dict(d, betrag_bestaetigt='ja'))[0] == 200
    assert anfrage(welt, 'POST', '/eingabe', daten=dict(d, betrag='2000'))[0] == 200


def test_w16_ende_hat_frist(welt, monkeypatch):
    # Nachbar: test_w16_code_aenderung_beendet_dienst gibt den Nachzug immer frei.
    drin, frei = threading.Event(), threading.Event()
    def haengt(*a, **k):
        drin.set()
        frei.wait(TEST_DECKEL_S * 2)
    monkeypatch.setattr(ad, 'uebersicht_sofort', haengt)
    monkeypatch.setattr(ad, 'NACHZUG_ENDE_S', 0.05, raising=False)
    ereignisse = []
    n = ad.Nachzug(welt.ziel, ereignisse.append)
    n.vormerken()
    n.anstossen()
    assert drin.wait(TEST_DECKEL_S)
    with ThreadPoolExecutor(max_workers=1) as pool:
        ende = pool.submit(n.schliessen)
        try:
            ende.result(TEST_DECKEL_S)
            assert ereignisse == ['nachzug_ende_unbestimmt']
        finally:
            frei.set()
            n.thread.join(TEST_DECKEL_S)


@pytest.mark.parametrize('einheit,wert', [('usd-je-eur', '1.0704'), ('eur-je-usd', '0.9342')])
def test_w16_kurs_im_verlauf_lesbar(welt, einheit, wert):
    # Nachbar: test_w16_altes_journal_sperrt_nicht nutzt nur den Kurs 1.2, den
    # auch die Betragspruefung (hoechstens zwei Nachkommastellen) durchlaesst.
    assert rk.ausfuehren(['kurs', wert, einheit, '2026-12-18'])[0] == 0
    _, _, st = anfrage(welt)
    zeile = st['verlauf'][0]
    assert zeile['text'] == 'Wechselkurs geändert' and zeile['ruecknehmbar']
    _, _, antwort = anfrage(welt, 'POST', '/eingabe', daten=dict(aktion='zuruecknehmen', zeit=zeile['zeit']))
    assert antwort['art'] == 'gespeichert' and rk.lade_preisliste()['kurs'] is None


def test_w16_altes_journal_ruecknahme_sagt_nicht_gespeichert(welt, monkeypatch):
    # Nachbar: test_w16_altes_journal_sperrt_nicht[datum] liest nur den Stand.
    vorher = rk._stand(_LADER())
    zeit = '2026-12-01T12:00:00+00:00'
    journal = [dict(zeit=zeit, eingabe=['ende', 'Claude', 'A', 'kein Datum'], vorher=deepcopy(vorher))]
    assert az.aendere(rk.ABLAGE_NAME, lambda d: {**d, 'journal': journal})
    liste = rk.lade_preisliste()
    def pruefen(daten):
        status, _, antwort = anfrage(welt, 'POST', '/eingabe', daten=daten)
        assert antwort['art'] == 'nicht_gespeichert', (status, antwort)
        assert antwort['meldung'].startswith('Nicht gespeichert')
        assert rk.lade_preisliste() == liste
    pruefen(dict(aktion='zuruecknehmen', zeit=zeit))
    # Auch ein Programmfehler vor dem Schreiben ist sicher nicht gespeichert.
    def kaputt(*a, **kw):
        raise ValueError('vor dem Schreiben')
    monkeypatch.setattr(rk, '_anwenden', kaputt)
    pruefen(dict(aktion='zuruecknehmen', zeit=zeit))


def test_w16_alte_blockierende_eingabe_bekommt_antwort(welt, monkeypatch):
    # Nachbar: test_w16_abhaengige_eingabe_wird_genannt nennt eine deutbare,
    # altes_journal_ruecknahme eine Abweisung ohne blockierende Eingabe.
    vorher = rk._stand(_LADER())
    erste, zweite = '2026-12-01T12:00:00+00:00', '2026-12-02T12:00:00+00:00'
    journal = [dict(zeit=erste, eingabe=['ende', 'Claude', 'A', 'kein Datum'], vorher=deepcopy(vorher)),
               dict(zeit=zweite, eingabe=['zuruecknehmen', erste], vorher=deepcopy(vorher))]
    assert az.aendere(rk.ABLAGE_NAME, lambda d: {**d, 'journal': journal})
    liste = welt.liste.read_bytes()
    def pruefen():
        status, _, antwort = anfrage(welt, 'POST', '/eingabe',
                                     daten=dict(aktion='zuruecknehmen', zeit=zweite))
        assert status == 422 and antwort['art'] == 'nicht_gespeichert', (status, antwort)
        assert antwort['meldung'].startswith('Nicht gespeichert. ')
        assert welt.liste.read_bytes() == liste
        return antwort['meldung']
    assert 'eine ältere Eingabe (Eingabe vom 1. Dezember 2026)' in pruefen()
    # Auch ein Fehler beim Formulieren selbst darf die Antwort nicht verschlucken.
    def kaputt(*a, **kw):
        raise TypeError('beim Formulieren')
    monkeypatch.setattr(ad, 'alltag', kaputt)
    pruefen()


@pytest.mark.parametrize('lage', ['datei_fehlt', 'daten_null'])
def test_w16_uebersicht_fehlt_noch_ist_kein_fehler(welt, lage):
    # Nachbar: test_w16_uebersicht_kaputt_sperrt_eingabe_nicht; hier ist nichts kaputt.
    if lage == 'datei_fehlt':
        welt.pfad.unlink()
    else:
        h = json.loads(welt.pfad.read_text(encoding='utf-8'))
        ce.json_schreiben(welt.pfad, {**h, 'zustand': 'ausgefallen', 'erzeugt_um': None, 'daten': None,
            'fehler': {'art': 'exit', 'text': 'erfunden', 'seit': JETZT.isoformat()}})
    vor = welt.pfad.read_bytes() if welt.pfad.exists() else None
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=zahlung())
    assert status == 200 and aus['art'] == 'gespeichert', aus
    assert aus['stand']['summe'] == 42
    assert (welt.pfad.read_bytes() if welt.pfad.exists() else None) == vor


def test_w16_nachrechnen_fehler_verschwindet_nach_gutem_lauf(welt, monkeypatch):
    # Nachbar: test_w16_ohne_langfuse_bleibt_ertrag_stehen prueft nur gute Laeufe.
    for name in lm.UMGEBUNG:
        monkeypatch.setenv(name, 'erfundener-testzugang')
    monkeypatch.setattr(ce, 'sammeln_quelle', lambda *a, **k: dict(zustand='ausgefallen'))
    h = json.loads(welt.pfad.read_text(encoding='utf-8'))
    ce.json_schreiben(welt.pfad, {**h, 'erzeugt_um': ce.jetzt_iso()})  # Gut, aber VOR dem Fehler.
    n = ad.Nachzug(welt.ziel, lambda e: None)
    try:
        n.anstossen()
        with n.cv:
            assert n.cv.wait_for(lambda: not n.aktiv and not n.folge, TEST_DECKEL_S)
        assert n.lage()['meldung'] == 'Die Übersicht konnte nicht nachrechnen.'
        spaeter = (datetime.now(rk.ANZEIGE_ZONE) + timedelta(seconds=1)).isoformat()
        ce.json_schreiben(welt.pfad, {**h, 'erzeugt_um': spaeter})
        lage = n.lage()
        assert lage['fehler'] is None and 'konnte nicht' not in lage['meldung']
    finally:
        n.schliessen()


def test_w16_schreibfehler_der_uebersicht_wird_nachgeholt(welt, monkeypatch):
    # Nachbar: test_w16_fehler_vor_und_nach_dem_schreiben prueft nur die Antwort.
    echt, ausfaelle = ce.json_schreiben, []
    def schreiben(pfad, daten):
        if Path(pfad) == welt.pfad and not ausfaelle:
            ausfaelle.append(1)
            raise PermissionError('erfunden: Datei gehalten')
        echt(pfad, daten)
    monkeypatch.setattr(ce, 'json_schreiben', schreiben)
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=zahlung())
    assert status == 200 and aus['art'] == 'anzeige' and ausfaelle == [1]
    n = welt.dienst.nachzug
    assert n.thread is not None, 'niemand holt nach'
    with n.cv:
        assert n.cv.wait_for(lambda: not n.aktiv and not n.folge, TEST_DECKEL_S)
    d = json.loads(welt.pfad.read_text(encoding='utf-8'))['daten']
    assert d['kacheln']['rk_zahlt']['text'] == '42 €'


def test_w16_preis_aendern_trifft_das_laufende_abo(welt):
    # Nachbar: test_w16_erstpreis_trifft_die_richtige_stelle; dort die Aktion
    # `erstpreis`, hier `preis` mit einem Tag im leeren Abschnitt davor.
    _liste_setzen(welt, [(None, '2026-12-14', None), ('2026-12-15', None, 20)])
    d = dict(aktion='preis', anbieter='Claude', name='A', betrag='25', ab='2026-12-01')
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten=d)
    assert status == 200 and aus['art'] == 'gespeichert', aus
    liste = _LADER()
    assert [(a['ab'], a['bis'], a['betrag']) for a in liste['abos']] == [
        (None, '2026-12-14', None), ('2026-12-15', None, 25)]
    assert liste['journal'][-1]['eingabe'][-1] == '2026-12-15'
    assert 'ab 15. Dezember' in aus['gespeichert']['text']
    assert any(a['art'] == 'erstpreis' for a in aus['stand']['aufgaben'])


def test_w16_stoerung_endet_ohne_langfuse(welt, monkeypatch):
    # Nachbar: test_w16_nachrechnen_fehler_verschwindet_nach_gutem_lauf; dort
    # belegt ein Quellenlauf das Ende, ohne Langfuse laeuft keiner.
    echt, gehalten = ce.json_schreiben, [True]
    def schreiben(pfad, daten):
        if Path(pfad) == welt.pfad and gehalten:
            raise PermissionError('erfunden: Datei gehalten')
        echt(pfad, daten)
    monkeypatch.setattr(ce, 'json_schreiben', schreiben)
    assert anfrage(welt, 'POST', '/eingabe', daten=zahlung())[2]['art'] == 'anzeige'
    n = welt.dienst.nachzug
    with n.cv:
        assert n.cv.wait_for(lambda: not n.aktiv and not n.folge, TEST_DECKEL_S)
    assert anfrage(welt)[2]['uebersicht']['meldung'] == 'Die Übersicht konnte nicht nachrechnen.'
    gehalten.clear()
    status, _, aus = anfrage(welt, 'POST', '/eingabe', daten={**zahlung(), 'betrag': '30'})
    assert status == 200 and aus['art'] == 'gespeichert', aus
    assert aus['stand']['uebersicht']['fehler'] is None
    assert 'konnte nicht' not in aus['stand']['uebersicht']['meldung']


def test_w16_lesen_stoert_speichern_nicht(welt, monkeypatch):
    # Nachbar: test_w16_antwort_waehrend_nachrechnen; dort liest niemand waehrend
    # des Austauschs. Rot ohne Schloss nur unter Windows (os.replace).
    offen, weiter = threading.Event(), threading.Event()

    def laden(fh):
        daten = json.load(fh)
        if not offen.is_set():  # Nur der erste Leser haelt die Datei offen.
            offen.set()
            assert weiter.wait(TEST_DECKEL_S)
        return daten

    monkeypatch.setattr(az, 'json', SimpleNamespace(load=laden, dump=json.dump, dumps=json.dumps))
    rot = az._rotation()
    betreten = rot._Schloss.__enter__

    def enter(self):
        # Wartet der Schreiber am Schloss, darf der Leser fertig werden.
        if offen.is_set() and self.timeout > 0:
            probe = rot._Schloss(self.path.removesuffix('.lock'), 0)
            betreten(probe)
            belegt = not probe.hat
            probe.__exit__(None, None, None)
            if belegt:
                weiter.set()
        return betreten(self)

    monkeypatch.setattr(rot._Schloss, '__enter__', enter)
    with ThreadPoolExecutor(max_workers=2) as pool:
        lesen = pool.submit(anfrage, welt)
        try:
            assert offen.wait(TEST_DECKEL_S)
            schreiben = pool.submit(anfrage, welt, 'POST', '/eingabe', daten=zahlung())
            schreiben.add_done_callback(lambda _: weiter.set())
            status, _, aus = schreiben.result(TEST_DECKEL_S)
        finally:
            weiter.set()
        assert lesen.result(TEST_DECKEL_S)[0] == 200
    assert (status, aus['art']) == (200, 'gespeichert'), aus['meldung']


def test_w16_ohne_laufendes_abo_null_euro(welt):
    # Nachbar: test_w16_stand_je_abo_zeile prueft nur die Zeile, keine Summe.
    def setzen(bis, betrag=17):
        d = rk._leer()
        d['abos'] = [dict(anbieter=a, bezeichnung='Abo', betrag=betrag, ab=None, bis='2026-11-30')
                     for a in rk.BEKANNTE_ANBIETER]
        d['abos'][0]['bis'] = bis
        assert az.aendere(rk.ABLAGE_NAME, lambda alt: d, lambda t: pytest.fail(t))
        return ad.stand(welt.ziel, welt.dienst.nachzug, jetzt=JETZT)

    st = setzen('2026-11-30')
    assert (st['summe'], st['abos_jetzt'], st['abos_naechst']) == (0, 0, 0)
    st = setzen('2026-12-31')  # Das letzte laufende Abo endet zum Monatsende.
    assert (st['summe'], st['abos_jetzt'], st['abos_naechst']) == (17, 17, 0)
    st = setzen(None, None)  # Laeuft ohne Preis: wirklich noch offen.
    assert st['abos_naechst'] is None


def test_w16_preis_korrektur_klingt_nicht_nach_verlust(welt):
    # Nachbar: test_w16_beenden_nennt_weggefallene_preise (echter Verlust ohne
    # Ersatz); hier ersetzt der neue Preis genau den alten. W13 Beispiel 41.
    def preis(betrag, ab):
        code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=dict(
            aktion='preis', anbieter='Claude', name='A', betrag=betrag, ab=ab))
        assert code == 200, aus
        return aus['gespeichert']['text']
    preis('200', '2026-12-01')
    text = preis('190', '2026-12-01')
    assert text.endswith('(vorher 200 €)'), text
    assert 'weggefallen' not in text
    # Anderer Zeitraum: Der Dezember-Preis faellt weg, ohne genau ersetzt zu sein.
    text = preis('150', '2026-11-01')
    assert 'Dabei weggefallen: Claude A 190 € ab 1. Dezember' in text
    assert 'vorher' not in text


# Rueckverfolgung: W13 Beispiel 47 („dann passiert nichts, und die Seite sagt, dass
# dort inzwischen etwas geaendert wurde“). Nachbar:
# test_w16_beenden_nennt_weggefallene_preise beendet bewusst; hier „Doch nicht“.
def test_w16_absagen_beendet_kein_laufendes_abo(welt):
    def absagen():
        return anfrage(welt, 'POST', '/eingabe', daten=dict(
            aktion='absagen', anbieter='Claude', name='B', bis='2026-12-31'))
    # Die Seite zeigte B noch ab Januar; inzwischen laeuft es seit Dezember.
    assert rk.ausfuehren(['abo', 'Claude', 'B', '29', 'ab', '2026-12-01'])[0] == 0
    vor = welt.liste.read_bytes()
    code, _, aus = absagen()
    assert code == 422 and aus['art'] == 'nicht_gespeichert', aus
    assert aus['meldung'] == 'Nicht gespeichert. Dieses Abo läuft inzwischen. Bitte neu ansehen.'
    assert welt.liste.read_bytes() == vor
    # Noch ganz in der Zukunft: derselbe Knopf schreibt den Befehl `ende`.
    assert rk.ausfuehren(['zurueck'])[0] == 0
    assert rk.ausfuehren(['abo', 'Claude', 'B', '29', 'ab', '2027-01-01'])[0] == 0
    code, _, aus = absagen()
    assert code == 200 and aus['gespeichert']['text'] == 'Abgesagt: Claude B', aus
    assert _LADER()['journal'][-1]['eingabe'] == ['ende', 'Claude', 'B', '2026-12-31']
    assert [a['bezeichnung'] for a in _LADER()['abos']] == ['A', 'Abo']


def test_w16_monatsname_mit_jahr(welt, monkeypatch):
    # Nachbar: test_w16_keine_aufladung_nicht_im_kommenden_monat prueft keinen Text. W13 Beispiel 56.
    jetzt = datetime.fromisoformat('2027-01-02T12:00:00+01:00')
    _uhr_stellen(monkeypatch, jetzt)
    monkeypatch.setattr(rk, '_jetzt', lambda: jetzt.isoformat())
    code, _, aus = anfrage(welt, 'POST', '/eingabe', daten=dict(
        aktion='keine', anbieter='Command Code', monat='2026-11'))
    assert code == 200
    assert aus['gespeichert']['text'] == 'Command Code im November 2026 nicht aufgeladen'
    assert aus['stand']['verlauf'][0]['text'] == 'Command Code im November 2026 nicht aufgeladen'
    code, _, zurueck = anfrage(welt, 'POST', '/eingabe', daten=dict(
        aktion='zuruecknehmen', zeit=aus['gespeichert']['zeit']))
    assert code == 200
    assert zurueck['meldung'] == 'Zurückgenommen: „Keine Aufladung“ für Command Code im November 2026'


def test_e8c9_frage_und_hinweis(welt, monkeypatch):
    # Nachbar: test_w16_konto_ohne_preis_nur_eine_aufgabe kennt nur laufende Abos. W13 Beispiele 58, 59.
    _uhr_stellen(monkeypatch)
    laufend = [_abo('Claude', 'Claude ' + n, 137) for n in 'ABC']
    ende = [_abo('Claude', 'Claude D', 83, None, '2026-10-31'),
            _abo('Claude', 'Claude D', 137, '2026-11-01', '2026-11-30')]  # Zwei Abschnitte, ein Abo.

    def bei(konten, abos, monat=None):
        _monatsliste(welt, abos)
        h = json.loads(welt.pfad.read_text(encoding='utf-8'))
        h['daten']['konten_orca'] = konten
        ce.json_schreiben(welt.pfad, h)
        st = (anfrage(welt) if monat is None else _im_monat(welt, monat))[2]
        return [a['text'] for a in st['aufgaben'] if a['anbieter'] == 'Claude'], st['konten_hinweis']

    hinweis = ('4 Claude-Konten in Orca, 3 Abos laufen. Nicht laufend: „Claude D“ (beendet am 30. November). '
               'Ist doch ein Konto neu, trag es über „Neues Abo“ ein.')
    assert bei(4, laufend + ende) == ([], hinweis)
    assert bei(3, laufend + ende) == ([], None)
    assert bei(None, laufend + ende) == ([], None)
    frage = '{} Claude-Konten in Orca, 3 Preise in der Liste, dazu 1 Abo, das gerade nicht läuft. '
    assert bei(5, laufend + ende) == ([frage.format(5) + 'Was kostet das fehlende?'], None)
    assert bei(6, laufend + ende) == ([frage.format(6) + 'Was kosten die 2 fehlenden?'], None)
    assert bei(4, laufend) == (['4 Claude-Konten in Orca, 3 Preise in der Liste. Was kostet das fehlende?'], None)
    # Geplant und pausiert laufen heute ebenfalls nicht.
    ruhend = [_abo('Claude', 'Claude E', 29, '2027-01-01'), _abo('Claude', 'Claude F', 17, None, '2026-12-14'),
              _abo('Claude', 'Claude F', 17, '2027-01-05')]
    fragen, text = bei(5, laufend + ruhend)
    assert fragen == []
    assert '„Claude E“ (geplant ab 1. Januar 2027), „Claude F“ (pausiert, wieder ab 5. Januar 2027)' in text
    # Ein laufendes Abo ohne Preis behaelt seine Preis-Frage.
    ohne_preis = laufend[:2] + [_abo('Claude', 'Claude C', None)]
    assert bei(4, ohne_preis + ende) == (['Claude C: Was kostet es?'], hinweis)
    # Ein anderer Monat hat weder Frage noch Satz.
    for monat in ('2026-11', '2027-01'):
        assert bei(4, laufend + ende, monat) == ([], None)
