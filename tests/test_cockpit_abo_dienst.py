"""E8c-2: echte HTTP-Grenze, echte Ablage, Netz/Orca nur aus Quelldaten-Fixture.

H1/H4/H5: alle Threads/Sockets in finally, nur tmp_path und monkeypatch.
V1: Dienst im Prozess, ein Portbeleg-Smoke ueber main. V5-Abweichung: Auftrag
fordert dateiweise Parallelitaet <=3, keine xdist-Probe. Keine festen Ports.
Nachbarn: Speicher test_w16_vorpruefung_unter_dem_schloss und Quelle
 test_realkosten_quelle_angeschlossen pruefen KEINE HTTP-Grenze. Jeder hiesige
Test bindet den echten Dienst oder faehrt dessen Nachzug/Start-Einstieg.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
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

_LADER = rk.lade_preisliste
__all__ = ['daten']
# Grosszuegige reine Test-Deckel, keine Produktions-Wartezeit/Synchronisation.
TEST_DECKEL_S = 10


@pytest.fixture
def welt(tmp_path, monkeypatch, daten):
    # Quelldaten-Fixture setzt einen eigenen, dort nur gelesenen Ablageort;
    # echte Schreibtests nutzen den durch conftest bewachten Test-Ort.
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setattr(rk, 'lade_preisliste', _LADER)
    monkeypatch.setattr(rk, '_jetzt', lambda: JETZT.isoformat())
    liste = rk._leer()
    liste['abos'] = [dict(anbieter='Claude', bezeichnung='A', betrag=10, ab=None, bis=None),
                     dict(anbieter='Command Code', bezeichnung='Abo', betrag=10, ab=None, bis=None)]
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
    assert aus['stand']['summe'] == 45 and 'merkmal' not in aus['stand']
    assert aus['stand']['verlauf'][0]['zeit'] == aus['gespeichert']['zeit']


@pytest.mark.parametrize('aktion,felder,befehl', [
    ('preis', dict(anbieter='Claude', name='A', betrag='12', ab='2026-12-01'), ['preis', 'Claude', 'A', '12', 'ab', '2026-12-01']),
    ('erstpreis', dict(anbieter='Claude', name='A', betrag='12'), ['abo', 'Claude', 'A', '12']),
    ('ende', dict(anbieter='Claude', name='A', bis='2026-12-31'), ['ende', 'Claude', 'A', '2026-12-31']),
    ('weiter', dict(anbieter='Claude', name='A'), ['weiter', 'Claude', 'A']),
    ('neu', dict(anbieter='Claude', name='B', betrag='12', ab='2026-12-01', aufladbar='ja'), ['abo', 'Claude', 'B', '12', 'neu', 'ab', '2026-12-01', 'aufladbar']),
    ('aufladung', dict(anbieter='Command Code', betrag='25', datum='2026-12-21', bestaetigt='nein'), ['aufladung', 'Command Code', '2026-12-21', '25']),
    ('keine', dict(anbieter='Command Code'), ['keine-aufladung', 'Command Code', '2026-12']),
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
            assert aus['stand']['summe'] == 45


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
    assert 'beim nächsten Durchlauf' in welt.dienst.nachzug.lage()['meldung']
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
    assert ad.main([]) == 1
    logs = list(welt.ziel.glob('abo_dienst_*.jsonl'))
    assert len(logs) == 1
    z = json.loads(logs[0].read_text(encoding='utf-8').splitlines()[-1])
    assert z['ereignis'] == 'start_fehler'
    assert z['grund'] == 'Port bereits belegt. Dienst startet nicht.'


def test_w16_protokoll_ohne_betraege(welt):
    assert anfrage(welt, 'POST', '/eingabe', daten=zahlung())[0] == 200
    logs = list(welt.ziel.glob('abo_dienst_*.jsonl'))
    assert len(logs) == 1
    zeilen = [json.loads(z) for z in logs[0].read_text().splitlines()]
    assert zeilen and all(set(z) == {'zeit', 'ereignis'} for z in zeilen)
    assert all(z['ereignis'] in {'antwort_200'} for z in zeilen)
    assert 'Command Code' not in str(zeilen)
    assert all(z['ereignis'].isidentifier() for z in zeilen)
