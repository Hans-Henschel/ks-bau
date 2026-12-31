"""W-MW-1b: erfundene Antworten an echten gh-/Langfuse-Systemgrenzen.

Faengt Zuordnung, Doppelzaehlung, stille Nullen und falsche Anteile; nicht
Formatwechsel oder Vollstaendigkeit des echten Langfuse-/GitHub-Dienstes.
"""
import json
from datetime import datetime, timezone

import pytest
from scripts import annahme_zeile as az

mb = az.mb
START = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)


def stamp(sekunden):
    return datetime.fromtimestamp(START.timestamp()+sekunden, timezone.utc).isoformat()


def huelle(i, start=0, dauer=10, **meta):
    metadata = dict(set_id='ticket-41', model='erfunden-klein', konto='erfunden', kostenart='abo')
    metadata.update(meta)
    return dict(id=i, traceId='spur-'+i, name='cli_adapter.run', startTime=stamp(start),
                endTime=stamp(start+dauer), metadata=metadata,
                output=json.dumps(dict(run_status='ok', duration_s=dauer)))


def pr(nr=41, merge=100, number=1):
    return dict(number=number, headRefName=f'ticket/{nr}-beispiel', mergedAt=stamp(merge), updatedAt=stamp(merge))


@pytest.fixture
def welt(monkeypatch, capsys):
    h, preise = [], {}
    prs = {'code': [pr()], 'papier': []}
    anfragen = []
    monkeypatch.setattr(az, '_projekt_repo', lambda p: 'erfunden/'+('code' if p == az.WERKZEUG_PROJEKT else 'papier'))
    def gh(args, cwd):
        anfragen.append(args)
        if args[:2] == ['pr', 'view']:
            return {'statusCheckRollup': [dict(name='ks-vortest', status='COMPLETED', conclusion='SUCCESS')]}, ''
        if args[:2] == ['pr', 'list']:
            repo = args[args.index('--repo')+1].split('/')[1]
            return prs[repo], ''
        assert args[:2] == ['api', 'graphql']
        repo = next(a[5:] for a in args if a.startswith('name='))
        return {'data': {'repository': {'pullRequests': {'nodes': prs[repo], 'pageInfo': {
            'hasNextPage': False, 'endCursor': None}}}}}, ''
    monkeypatch.setattr(az, '_gh_json', gh)
    def api(method, path, params=None, body=None):
        assert method == 'GET' and body is None
        anfragen.append(params)
        if path.endswith('/metrics'):
            q = json.loads(params['query'])
            ids = q['filters'][0]['value']
            return {'data': [dict(traceId=t, sum_totalCost=p) for t, p in preise.items() if t in ids]}
        assert path.endswith('/observations')
        assert params['fields'] == 'core,basic,time,metadata,io'
        rows = list(h)
        for f in json.loads(params['filter']):
            if f['column'] == 'metadata':
                rows = [r for r in rows if r['metadata'].get(f['key']) == f['value']]
        if 'fromStartTime' in params:
            rows = [r for r in rows if az.zeit(r['startTime']) >= az.zeit(params['fromStartTime'])]
        if 'toStartTime' in params:
            rows = [r for r in rows if az.zeit(r['startTime']) < az.zeit(params['toStartTime'])]
        return {'data': rows, 'meta': {'cursor': None}}
    monkeypatch.setattr(az.sb, '_anfrage', api)
    def run(*args, json_ausgabe=True):
        rc = az.main([*args, *(['--json'] if json_ausgabe else [])], uhr=lambda: START)
        ausgabe = capsys.readouterr().out
        assert rc == 0, ausgabe
        return json.loads(ausgabe) if json_ausgabe else ausgabe
    return h, preise, prs, anfragen, run


@pytest.mark.parametrize('paket', [False, True])
def test_auftrag_ohne_erfasste_laeufe_hat_unbekannte_runden(welt, paket):
    """Verify RED: leere Erfassung wird als null Runden im Median gezählt.
    Betroffen: annahme_zeile.py, dieser Test, Doku 14; Abhängigkeiten:
    mb-Leser, lauf_kosten-Modellregel, gh-GraphQL; weitere leer.
    Nächster: test_pruefrunden_ohne_kennung_sind_nie_null hat Prüfläufe.
    """
    h, _, _, _, run = welt
    if paket:
        h.append(huelle('paket', anlass='sitzung', verbrauch_von=stamp(0),
                        verbrauch_bis=stamp(10), verbrauch_nachrichten=1))
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    z, a = b['auftraege'][0], b['ausgangswert']
    assert all(z['pruefrunden_unvollstaendig'].values())
    assert z['nacharbeit_unvollstaendig'] and z['nacharbeit'] is None
    assert a['median_audit_runden'] is None and a['audit_runden_unvollstaendig'] == 1
    assert not a['listenpreis_summe_mindestwert']
    assert not z['listenpreis_mindestwert']
    s = run('41', json_ausgabe=False)
    assert 'Audit unbekannt Runden' in s and 'Nacharbeit unbekannt' in s


@pytest.mark.parametrize('teilweise', [False, True])
def test_doppelt_gesendetes_paket_wird_gemeldet_und_einmal_gezaehlt(welt, teilweise):
    """Verify RED: zwei ok-Exporte derselben Nachrichten verdoppeln den Preis.
    Nächster: test_gescheiterter_paketversand_zaehlt_nicht_als_paket hat run_error.
    """
    h, preise, _, _, run = welt
    for i, von, bis in [('a', 0, 20), ('b', 10 if teilweise else 0, 30 if teilweise else 20)]:
        h.append(huelle(i, 40, anlass='sitzung', rolle='hauptsitzung',
                        verbrauch_von=stamp(von), verbrauch_bis=stamp(bis),
                        verbrauch_nachrichten='2' if i == 'b' else 2))
        preise['spur-'+i] = 3
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    z = b['auftraege'][0]
    assert z['sitzungs_pakete'] == (2 if teilweise else 1)
    assert z['sitzungs_nachrichten'] == (4 if teilweise else 2)
    assert z['listenpreis_usd'] == b['ausgangswert']['listenpreis_summe_usd'] == (6 if teilweise else 3)
    assert z['doppelte_pakete'] == (0 if teilweise else 1)
    assert z['moegliche_doppelungen'] == (1 if teilweise else 0)
    assert ('mögliche Doppelung: 1' if teilweise else 'doppelte Pakete: 1') in run('41', json_ausgabe=False)


def test_agy_ohne_gemini_verbraucht_kein_gemini_fenster(welt):
    """Verify RED: fremdes agy-Modell halbiert Geminis Anteil.
    Nächster: test_kontingent_anteil_nach_listenpreis_und_reset_getrennt kennt nur ein Modell.
    """
    h, preise, _, _, run = welt
    for i, modell in [('g', 'agy/gemini-erfunden'), ('c', 'agy/claude-erfunden')]:
        r = messlauf(i, 0, 10, 0, 0, 10, 10, konto='agy', model=modell)
        r['metadata']['kontingent_start'] = r['metadata']['kontingent_start'].replace(':weekly', ':gemini-weekly')
        r['output'] = r['output'].replace(':weekly', ':gemini-weekly')
        h.append(r)
        preise['spur-'+i] = 1
    qs = {q['id']: q for q in run('41')['auftraege'][0]['kontingent']}
    assert qs['g']['anteile'][0]['prozentpunkte'] == 10
    assert qs['c']['anteile'] == []
    assert 'kein Kontingent-Stand für dieses Modell' in qs['c']['ungewiss']


def test_kontingent_rechnet_je_auftrag_nur_die_eigene_zeitspanne(monkeypatch):
    """Verify RED: je Auftrag werden sämtliche Konto-Punkte erneut gelesen.
    Nächster: test_kontingent_mangel_trifft_nur_ueberlappende_laeufe prüft Werte, keine Zugriffe.
    V4: Instrumentierung zählt echte Parser-/Laufzugriffe, ersetzt keine Rechnung.
    """
    laeufe = [az.lauf(messlauf(str(i), i*100, 10, 0, i*100, 1, i*100+10),
                       {'spur-'+str(i): 1}) for i in range(200)]
    parser = az.punkte
    aufrufe = []
    def zaehlen(text):
        aufrufe.append(text)
        return parser(text)
    monkeypatch.setattr(az, 'punkte', zaehlen)
    index = az.KontingentIndex(laeufe)
    einmal = len(aufrufe)
    assert einmal == 2*len(laeufe)
    class Zugriff(dict):
        zugriffe = 0
        def __getitem__(self, key):
            type(self).zugriffe += 1
            return super().__getitem__(key)
    # Index hält dieselben Laufobjekte; die weitere Rechnung muss lokal bleiben.
    laeufe = [Zugriff(r) for r in laeufe]
    index = az.KontingentIndex(laeufe)
    aufrufe.clear()
    Zugriff.zugriffe = 0
    for r in laeufe[:10]:
        q = az.kontingent([r], laeufe, True, index=index)
        assert q[0]['anteile'][0]['prozentpunkte'] == 1
    assert not aufrufe
    assert Zugriff.zugriffe < len(laeufe)*10


@pytest.mark.parametrize('dauerhaft', [False, True])
def test_abbruch_mitten_in_der_antwort_wird_wiederholt_und_benannt(welt, monkeypatch, capsys, dauerhaft):
    """Verify RED: IncompleteRead entkommt als Traceback.
    Nächster: test_netz_aussetzer_wird_einmal_laut_wiederholt benutzt OSError.
    """
    from http.client import IncompleteRead
    echt = az.sb._anfrage
    ereignisse = []
    def lesen(*args, **kwargs):
        ereignisse.append('lesen')
        if dauerhaft or ereignisse.count('lesen') == 1:
            raise IncompleteRead(b'', 7)
        return echt(*args, **kwargs)
    monkeypatch.setattr(az.sb, '_anfrage', lesen)
    monkeypatch.setattr(az.time, 'sleep', lambda s: ereignisse.append(s))
    rc = az.main(['41', '--json'], uhr=lambda: START)
    aus = capsys.readouterr()
    assert rc == (1 if dauerhaft else 0)
    assert 5 in ereignisse and 'wiederholt' in aus.err
    if dauerhaft:
        b = json.loads(aus.out)
        assert not b['vollstaendig'] and 'HTTPException' in b['fehler']


def test_genannte_nummer_findet_die_frische_landung(welt, monkeypatch):
    """Verify RED: explizite Nummer verlässt sich allein auf verzögerten Suchindex.
    Nächster: test_frisch_gelandeter_pr_fehlt_im_suchindex_und_bleibt_doch nutzt --juengste.
    """
    h, _, _, anfragen, run = welt
    h.append(huelle('frisch', 150))
    echt = az._gh_json
    def gh(args, cwd):
        if args[:2] == ['pr', 'list']:
            return ([pr()] if args[args.index('--repo')+1].endswith('/code') else []), ''
        if args[:2] == ['api', 'graphql']:
            anfragen.append(args)
            rows = [pr(merge=200, number=2)] if 'name=papier' in args else [pr()]
            return {'data': {'repository': {'pullRequests': {'nodes': rows, 'pageInfo': {
                'hasNextPage': True, 'endCursor': 'nicht-weiter'}}}}}, ''
        return echt(args, cwd)
    monkeypatch.setattr(az, '_gh_json', gh)
    z = run('41')['auftraege'][0]
    assert z['landung'] == stamp(200) and z['anzahl'] == 1
    assert z['nach_der_landung']['anzahl'] == 0
    graph = [a for a in anfragen if isinstance(a, list) and a[:2] == ['api', 'graphql']]
    assert len(graph) == 2 and not any('after=' in x for a in graph for x in a)


@pytest.mark.parametrize('fall', ['fehlstart', 'offen', 'einzelpaket'])
def test_kontingent_begrenzt_offene_laeufe_und_erkennt_nichtstarter(welt, fall):
    """Verify RED: Fehlstart/offener Altlauf blockiert; Einzelnachricht verschwindet.
    Nächster: test_kontingent_mangel_trifft_nur_ueberlappende_laeufe kennt keine dieser Formen.
    """
    h, preise, _, _, run = welt
    h.append(messlauf('ziel', 0, 10, 0, 0, 10, 10))
    preise['spur-ziel'] = 1
    if fall == 'fehlstart':
        r = huelle('fremd', 2, 1, set_id='42')
        r['output'] = json.dumps(dict(run_status='run_error', duration_s=0))
    elif fall == 'offen':
        r = huelle('fremd', -az.KONTO_VORLAUF.total_seconds(), set_id='42')
        r.pop('endTime')
        r['output'] = json.dumps(dict(run_status='ok'))
    else:
        r = huelle('fremd', 5, anlass='sitzung', set_id='42',
                   verbrauch_von=stamp(5), verbrauch_bis=stamp(5), verbrauch_nachrichten=1)
    h.append(r)
    q = run('41')['auftraege'][0]['kontingent'][0]
    assert bool(q['anteile']) is (fall != 'einzelpaket')
    if q['anteile']:
        assert q['anteile'][0]['prozentpunkte'] == 10
    else:
        assert any('Laufzeit' in g for g in q['ungewiss'])


@pytest.mark.parametrize('abdeckung', ['luecke', 'ganz', 'stillstand'])
def test_kontingent_heisst_geschaetzt_und_nie_mindestens(welt, abdeckung):
    """Verify RED: kurze Laufzeit bekommt den ganzen Anstieg als Untergrenze.
    Naechster Auftrag-Anteiltest hat keine ungemessene Nutzung im Intervall.
    Betroffen: scripts/annahme_zeile.py, dieser Test, Doku 14; Abhaengigkeiten:
    gh/_gh_json, mb.huellen_holen/kosten_holen unveraendert; weitere leer.
    """
    h, preise, _, _, run = welt
    start, dauer = (0, 60) if abdeckung == 'ganz' else (30, 10)
    anstieg = 0 if abdeckung == 'stillstand' else 10
    h.append(messlauf('kurz', start, dauer, 10, 0, 10+anstieg, 60))
    preise['spur-kurz'] = 1
    args = ('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    b = run(*args)
    q = b['auftraege'][0]['kontingent'][0]
    assert q['anteile'][0]['prozentpunkte'] == anstieg
    assert q['ungewiss'] == (['nicht erfasste Nutzung möglich'] if abdeckung == 'luecke' else [])
    s = run(*args, '--laeufe', json_ausgabe=False)
    fensterzeilen = [z for z in s.splitlines() if 'Reset ' in z]
    assert len(fensterzeilen) == 3  # Lauf, Auftrag, Ausgangswert.
    assert all('geschätzt ' in z and 'mindestens ' not in z for z in fensterzeilen)
    assert 'nicht erfasste Nutzung' in s
    # Ohne jeden Preis bleibt die Ausgangswert-Summe unbekannt, nie Untergrenze.
    preise.clear()
    s = run(*args, json_ausgabe=False)
    assert 'Summe Listenpreis: unbekannt' in s
    assert 'mindestens unbekannt' not in s


@pytest.mark.parametrize('abstand', [1, az.RESET_TOLERANZ, az.RESET_TOLERANZ+1])
def test_ausgangswert_fasst_dasselbe_fenster_trotz_reset_schwankung_zusammen(welt, abstand):
    """Verify RED: ticketlokale Anker desselben Fensters ergeben zwei Zeilen.
    Naechster Ausgangswert-Fenstertest hat identische Anker, keinen Jitter.
    """
    h, preise, prs, _, run = welt
    prs['code'] = [pr(41), pr(42, number=2)]
    h.extend([messlauf('a', 0, 10, 0, 0, 2, 10),
              # Fremder Messpunkt trennt die ticketlokalen Startanker.
              messlauf('punkt', 20, 0, 2, 20, 2, 20, reset=1000+abstand, set_id='99'),
              messlauf('b', 30, 10, 2, 30, 5, 40, reset=1000+abstand, set_id='42')])
    preise.update({r['traceId']: 1 for r in h})
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    anteile = b['ausgangswert']['kontingent_summe']['anteile']
    assert [a['prozentpunkte'] for a in anteile] == ([5] if abstand <= az.RESET_TOLERANZ else [2, 3])
    assert anteile[0]['reset'] == START.timestamp()+1000


@pytest.mark.parametrize('grenze', [None, 50])
def test_pr_der_waehrend_der_abfrage_nach_vorn_rueckt_geht_nicht_verloren(monkeypatch, grenze):
    """Verify RED: UPDATED_AT-Verschiebung vor den Cursor verliert einen PR.
    Naechster juengste-Test hat statische Seiten, keinen verschobenen PR.
    Auch Nachlesen ueber mehrere Seiten, inklusive Startzeit und Entdoppelung.
    """
    class Uhr(datetime):
        @classmethod
        def now(cls, tz=None):
            return az.zeit(stamp(200))
    monkeypatch.setattr(az, 'datetime', Uhr)
    anfragen = []
    vorne = 0
    def gh(args, cwd):
        nonlocal vorne
        after = next((a for a in args if a.startswith('after=')), None)
        anfragen.append(after)
        if after is None:
            vorne += 1
            rows = ([dict(pr(number=1), updatedAt=stamp(190))] if vorne == 1 else
                    [dict(pr(42, number=2), updatedAt=stamp(201))])
            cursor, weiter = 'erste', True
        elif after == 'after=erste':
            rows = ([pr(43, 40, 3)] if vorne == 1 else
                    [dict(pr(number=1), updatedAt=stamp(200))])
            cursor, weiter = 'zweite', vorne != 1
        else:
            assert vorne == 2 and after == 'after=zweite'
            rows, cursor, weiter = [pr(43, 40, 3)], None, False
        return {'data': {'repository': {'pullRequests': {'nodes': rows, 'pageInfo': {
            'hasNextPage': weiter, 'endCursor': cursor}}}}}, ''
    monkeypatch.setattr(az, '_gh_json', gh)
    rows = az.prs_holen('erfunden/code', [], von=az.zeit(stamp(grenze)) if grenze else None)
    assert {p['number'] for p in rows} == {1, 2, 3}
    assert len(rows) == 3
    assert anfragen == [None, 'after=erste', None, 'after=erste', 'after=zweite']


def test_planer_und_testschreiber_sind_keine_nacharbeit(welt):
    """Verify RED: anlass=bau zaehlt Plan/Test als Nachbau und Stufenluecke.
    Naechster Nacharbeits-Test prueft ungebundene Audits statt Bau-Rollen.
    Posten Bau bleibt inklusive Testschreiber, alle Laeufe bleiben sichtbar.
    """
    h, _, _, _, run = welt
    h.extend([huelle('audit', pruef_art='audit', pruefung_id='r1'),
              huelle('plan', 20, anlass='bau', rolle='planer'),
              huelle('test', 30, anlass='bau', rolle='test-schreiber'),
              huelle('bau', 40, anlass='bau', rolle='bauer')])
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    z = b['auftraege'][0]
    assert z['nacharbeit'] == z['bau_stufe_nicht_erfasst'] == 1
    assert b['ausgangswert']['median_nacharbeit'] == 1
    assert not z['nacharbeit_unvollstaendig']
    assert {r['id'] for r in z['laeufe']} == {'audit', 'plan', 'test', 'bau'}
    assert next(p['anzahl'] for p in z['posten'] if p['name'] == 'Bau') == 2


@pytest.mark.parametrize('art', ['audit', 'plan', 'kontra', 'treue'])
@pytest.mark.parametrize('mit_ok', [False, True])
def test_runde_mit_unlesbarem_status_ist_weder_gescheitert_noch_null(welt, art, mit_ok):
    """Fehler: unbekannte Runde gilt als gescheitert und vollstaendig.
    Naechster Ausfallrundentest kennt nur lesbare Statuswerte; hier bleibt
    auch Nacharbeit nach einer spaeteren ok-Runde samt Median unsicher.
    """
    h, _, _, _, run = welt
    h.append(huelle('unlesbar', pruef_art=art, pruefung_id='r1'))
    h[0]['output'] = 'nicht lesbares erfundenes Format'
    h.append(huelle('bau', 20, anlass='bau'))
    if mit_ok:
        h.append(huelle('ok', 40, pruef_art=art, pruefung_id='r2'))
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    z, a = b['auftraege'][0], b['ausgangswert']
    assert z['gescheiterte_pruefrunden'][art] == 0
    assert z['pruefrunden'][art] == int(mit_ok)
    assert z['pruefrunden_unvollstaendig'][art]
    assert az.rundentext(z, art) == ('mindestens 1' if mit_ok else 'unbekannt')
    if art == 'audit':
        assert z['nacharbeit_unvollstaendig']
        assert a['median_audit_runden'] is a['median_nacharbeit'] is None
        assert a['audit_runden_unvollstaendig'] == a['nacharbeit_unbekannt'] == 1


@pytest.mark.parametrize('zahl', [None, 'unbekannt', 'kaputt'])
@pytest.mark.parametrize('bekannt', [False, True])
def test_paket_ohne_nachrichtenzahl_ist_mindestwert(welt, zahl, bekannt):
    """Fehler: fehlende Nachrichtenzahl ohne verbrauch_unlesbar wird sichere null.
    Naechster Teilpakettest hat lesbare Nachrichten; keine neuen API-Formate.
    """
    h, _, _, _, run = welt
    h.append(huelle('ohne', anlass='sitzung', verbrauch_nachrichten=zahl))
    if bekannt:
        h.append(huelle('mit', anlass='sitzung', verbrauch_nachrichten='20'))
    z = run('41')['auftraege'][0]
    assert z['sitzungs_nachrichten'] == (20 if bekannt else None)
    # Auftrag letzte Nachbesserung: Mindestwert nur bei bekannter Summe;
    # unbekannte Nachrichtenzahl bleibt None, nicht eine sichere Null.
    assert z['sitzungs_nachrichten_mindestwert'] is bekannt
    assert ('Nachrichten mindestens 20' if bekannt else 'Nachrichten unbekannt') in run('41', json_ausgabe=False)


@pytest.mark.parametrize('grund', ['connectex: A connection attempt failed',
    'wsarecv: An existing connection was forcibly closed', 'forcibly closed',
    'gh-Aufruf nach 60s abgebrochen'])
@pytest.mark.parametrize('dauerhaft', [False, True])
def test_windows_verbindungsabbruch_wird_nach_pause_wiederholt(monkeypatch, capsys, grund, dauerhaft):
    """Fehler: Windows/gh-Zeitablauf ohne Retry; alter Netztest nur Unix.
    Die Pause selbst ist geprueft, nicht Synchronisation: keine echte Wartezeit.
    """
    ablauf = []
    def gh(args, cwd):
        ablauf.append('lesen')
        return (None, grund) if dauerhaft or ablauf.count('lesen') == 1 else ({'number': 1}, '')
    monkeypatch.setattr(az, '_gh_json', gh)
    monkeypatch.setattr(az.time, 'sleep', lambda sekunden: ablauf.append(sekunden))
    if dauerhaft:
        with pytest.raises(az.QuellenFehler, match=grund):
            az.gh(['pr', 'view', '1'])
    else:
        assert az.gh(['pr', 'view', '1']) == {'number': 1}
    assert ablauf == ['lesen', 5, 'lesen']
    err = capsys.readouterr().err
    assert err.count('genau einmal wiederholt') == 1 and '5 Sekunden' in err


@pytest.mark.parametrize('bekannt', [False, True])
def test_teilsumme_der_dauer_heisst_mindestens(welt, bekannt):
    """Fehler: Modell/Konto und Ausgangswert geben Teildauer als volle Dauer.
    Naechster Rundungstest hat keine fehlende Bau-Dauer; keine echte Uhr.
    """
    h, _, _, _, run = welt
    h.append(huelle('ohne', anlass='bau'))
    h[0]['output'] = json.dumps(dict(run_status='ok'))
    if bekannt:
        h.append(huelle('mit', dauer=60, anlass='bau'))
    args = ('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    b = run(*args)
    z = b['auftraege'][0]
    p = next(p for p in z['posten'] if p['name'] == 'Bau')
    for summe in (p, p['modelle_konten'][0], b['ausgangswert']['posten']['Bau']):
        assert summe['ohne_dauer'] == 1
        assert summe['dauer_s'] == (60 if bekannt else None)
    s = run(*args, json_ausgabe=False)
    zeilen = [s for s in s.splitlines() if 'Bau:' in s or 'Modell erfunden-klein' in s]
    assert len(zeilen) == 3
    assert all(('mindestens 1,0 min' if bekannt else 'unbekannt') in s for s in zeilen)


def test_unlesbare_zeilen_werden_nicht_je_paket_vervielfacht(welt):
    """Fehler: derselbe Lesezaehler wird pro Paket addiert; alter Test nur ein Paket."""
    h, _, prs, _, run = welt
    prs['code'] = [pr(41), pr(42, number=2)]
    for ticket, werte in [(41, [3, 3, 2]), (42, [4, 4])]:
        for i, wert in enumerate(werte):
            h.append(huelle(f'{ticket}-{i}', set_id=str(ticket), anlass='sitzung',
                            verbrauch_unlesbar=str(wert), verbrauch_nachrichten='1'))
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    assert {z['nr']: z['verbrauch_unlesbar'] for z in b['auftraege']} == {41: 3, 42: 4}
    assert b['ausgangswert']['verbrauch_unlesbar'] == 7
    s = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01', json_ausgabe=False)
    assert 'Unlesbare Verbrauchszeilen: 7' in s


@pytest.mark.parametrize('lesen', [False, True])
def test_ausgangswert_nennt_kontingent_je_konto_und_fenster(welt, lesen):
    """Fehler: Ausgangswert ohne Kontingentsumme; alter Anteiltest nur ein Auftrag.
    Erfundene Punkte: zwei Auftraege teilen denselben Reset; andere Konten,
    Kuerzel, Fenster und Resets bleiben getrennt. Kein echter Dienstlauf.
    """
    h, preise, prs, _, run = welt
    prs['code'] = [pr(41), pr(42, number=2)]
    h.extend([messlauf('a', 0, 10, 0, 0, 2, 10),
              messlauf('b', 10, 10, 2, 10, 5, 20, set_id='42'),
              messlauf('reset', 30, 10, 0, 30, 4, 40, reset=2000),
              messlauf('konto', 0, 10, 0, 0, 6, 10, konto='anderes'),
              messlauf('code', 50, 10, 0, 50, 7, 60),
              messlauf('fenster', 70, 10, 0, 70, 8, 80),
              huelle('rest', 90, set_id='42')])
    for r, alt, neu in [(h[4], 'defa:', 'zweit:'), (h[5], ':weekly=', ':daily=')]:
        r['metadata']['kontingent_start'] = r['metadata']['kontingent_start'].replace(alt, neu)
        r['output'] = r['output'].replace(alt, neu)
    preise.update({r['traceId']: 1 for r in h})
    args = ('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01',
            *([] if lesen else ['--ohne-kontingent']))
    b = run(*args)
    q = b['ausgangswert']['kontingent_summe']
    assert b['ausgangswert']['kontingent_abgefragt'] is lesen
    assert q['laeufe'] == 7
    if lesen:
        summen = {(a['konto'], a['kuerzel'], a['fenster'], a['reset']): a['prozentpunkte'] for a in q['anteile']}
        assert summen == {('erfunden', 'defa', 'weekly', START.timestamp()+1000): 5,
                          ('erfunden', 'defa', 'weekly', START.timestamp()+2000): 4,
                          ('anderes', 'defa', 'weekly', START.timestamp()+1000): 6,
                          ('erfunden', 'zweit', 'weekly', START.timestamp()+1000): 7,
                          ('erfunden', 'defa', 'daily', START.timestamp()+1000): 8}
        assert q['rest_ungewiss_laeufe'] == 1
    else:
        assert q['anteile'] == []
    s = run(*args, json_ausgabe=False)
    if lesen:
        assert 'Ausgangswert Kontingent Konto erfunden/defa:weekly Reset' in s
        # Runde 4: Kontingent ist eine Schaetzung, keine Untergrenze.
        assert 'geschätzt 5,0 Prozentpunkte' in s
        assert 'Ausgangswert Kontingent Rest ungewiss: 1 von 7 Läufen' in s
    else:
        assert 'Ausgangswert Kontingent: nicht abgefragt' in s


def test_erfassungs_luecken_zaehlen_zugeordnete_reviews_nicht(welt):
    """Fehler: gebundener Review steht als Luecke da; alter Zuordnungstest nur Rundenzahl."""
    h, _, _, _, run = welt
    h.extend([huelle('audit', pruef_art='audit', pruefung_id='r1'),
              huelle('review', 20, rolle='pruefer-audit'),
              huelle('offen', 90, rolle='pruefer-audit')])
    z = run('41')['auftraege'][0]
    assert z['code_reviews_zeitlich_zugeordnet'] == 1
    assert z['pruefungen_ohne_kennung'] == z['pruefungen_ohne_art'] == 1
    assert 'Prüfungen ohne Kennung: 1, ohne Prüfart: 1' in run('41', json_ausgabe=False)


def test_pr_suche_wechselt_vor_kappung_zum_cursor(monkeypatch, capsys):
    """Fehler: 960->1920 kaschiert 1000er-Kappung; alter Seitentest nur Cursor.
    Erfundene 1001 PRs, jeweils volle Suchseiten; letzter PR nur per Cursor.
    """
    anfragen = []
    rows = [pr(number=i) for i in range(1, 1002)]
    def gh(args, cwd):
        anfragen.append(args)
        if args[:2] == ['pr', 'list']:
            limit = int(args[args.index('--limit')+1])
            return rows[:min(limit, 1000)], ''
        assert args[:2] == ['api', 'graphql']
        return {'data': {'repository': {'pullRequests': {'nodes': rows, 'pageInfo': {
            'hasNextPage': False, 'endCursor': None}}}}}, ''
    monkeypatch.setattr(az, '_gh_json', gh)
    assert len(az.prs_holen('erfunden/code', [41])) == 1001
    assert all(int(a[a.index('--limit')+1]) <= 1000 for a in anfragen if '--limit' in a)
    assert any(a[:2] == ['api', 'graphql'] for a in anfragen)
    assert 'vollstaendiger Cursor-Abruf' in capsys.readouterr().err


@pytest.mark.parametrize('abstand', [0, 60])
@pytest.mark.parametrize('audit_status', ['ok', 'run_error'])
@pytest.mark.parametrize('review_status', ['ok', 'run_error'])
def test_code_review_direkt_nach_der_runde_gehoert_zu_ihr(welt, abstand, audit_status, review_status):
    """Verify RED: Code-Review macht bisher Rundenzahl/Nacharbeit unsicher.
    Naechster Ausfallrundentest kennt keine Code-Reviews; faengt hier auch
    Wiederbelebung einer gescheiterten Runde und falschen Nacharbeitsbeginn.
    Zahlen sind erfundene Sekunden: 60 ist die inklusive Auftragsgrenze.
    Betroffen: annahme_zeile.py (zeile/text), dieser Test, Doku 14;
    Abhaengigkeiten: langfuse_modell_bericht unveraendert, weitere leer.
    """
    h, preise, prs, _, run = welt
    prs['code'] = [pr(merge=400)]
    review_start = 15 + abstand
    h.extend([huelle('a1', pruef_art='audit', pruefung_id='r1'),
              huelle('a2', 5, pruef_art='audit', pruefung_id='r1'),
              huelle('review1', review_start, 20, rolle='pruefer-audit'),
              huelle('waehrend', review_start + 1, anlass='bau'),
              huelle('danach', review_start + 21, anlass='bau'),
              huelle('b1', 200, pruef_art='audit', pruefung_id='r2'),
              huelle('review2', 220, rolle='pruefer-audit'),
              huelle('paket', anlass='sitzung')])
    for r, status in [(h[0], audit_status), (h[1], 'run_error'), (h[2], review_status)]:
        r['output'] = json.dumps(dict(run_status=status, duration_s=10))
    preise.update({r['traceId']: 1.234567 for r in h})
    # Absichtlich nicht chronologisch: Zuordnung haengt nicht an API-Reihenfolge.
    h.reverse()
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    z, a = b['auftraege'][0], b['ausgangswert']
    assert z['tests'] == 'grün'
    assert z['pruefrunden']['audit'] == (2 if audit_status == 'ok' else 1)
    assert z['gescheiterte_pruefrunden']['audit'] == (0 if audit_status == 'ok' else 1)
    assert not any(z['pruefrunden_unvollstaendig'].values())
    assert z['nacharbeit'] == (1 if audit_status == 'ok' else 0)
    assert not z['nacharbeit_unvollstaendig']
    assert z['code_reviews_zeitlich_zugeordnet'] == 2
    assert a['audit_runden_unvollstaendig'] == a['nacharbeit_unbekannt'] == 0
    assert a['median_nacharbeit'] == z['nacharbeit']
    assert z['anzahl'] == sum(p['anzahl'] for p in z['posten']) == len(h)
    assert {r['id'] for r in z['laeufe']} == {r['id'] for r in h}
    s = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01', json_ausgabe=False)
    assert 'Code-Reviews zeitlich zugeordnet: 2' in s
    assert 'Ohne Sitzungs-Paket: keine' in s
    assert 'Median Listenpreis: 9,9 Dollar' in s
    assert 'Median Listenpreis mit Sitzungs-Paket: 9,9 Dollar' in s
    # V7: Nur Mediane muessen einstellig sein; Auftragssummen bleiben zweistellig.
    assert all(az.dezimal(z['listenpreis_usd'], 2) not in zeile
               for zeile in s.splitlines() if 'Median' in zeile)


@pytest.mark.parametrize('fall', ['spaet', 'viel_spaeter', 'ueberlappt', 'ohne_ende',
                                 'fremder_auftrag', 'ohne_audit', 'keine_kette'])
def test_spaeter_audit_lauf_ohne_kennung_bleibt_unsicher(welt, fall):
    """Faengt Verschlucken ungebundener Laeufe; alter Kennungstest hat keine Zeitgrenze.
    Erfundene Sekunden: 61 knapp ausserhalb, 277 spaeter Messfall; keine Wartezeit.
    Kein Test hier prueft den Ablauf von gegencheck.py oder echte Dienstformate.
    """
    h, _, prs, _, run = welt
    prs['code'] = [pr(merge=500)]
    h.append(huelle('audit', pruef_art='audit', pruefung_id='r1'))
    start = 71
    if fall == 'viel_spaeter':
        start = 287
    elif fall == 'ueberlappt':
        start = 9
    elif fall == 'ohne_ende':
        h[0].pop('endTime')
        h[0]['output'] = json.dumps(dict(run_status='ok'))
        start = 20
    elif fall == 'fremder_auftrag':
        h[0]['metadata']['set_id'] = '42'
        start = 20
    elif fall == 'ohne_audit':
        h.clear()
        start = 20
    elif fall == 'keine_kette':
        h.append(huelle('echter_review', 20, 50, rolle='pruefer-audit'))
        start = 80  # Nah am Review-Ende, aber nicht am Ende der Pruefer-Laeufe.
    h.extend([huelle('ohne', start, rolle='pruefer-audit'),
              huelle('bau', start + 11, anlass='bau')])
    z = run('41')['auftraege'][0]
    assert z['pruefrunden_unvollstaendig']['audit']
    assert z['nacharbeit_unvollstaendig']
    assert az.rundentext(z, 'audit') == ('unbekannt' if fall in ('fremder_auftrag', 'ohne_audit') else 'mindestens 1')
    assert z['code_reviews_zeitlich_zugeordnet'] == (1 if fall == 'keine_kette' else 0)
    assert 'ohne' in {r['id'] for r in z['laeufe']}
    a = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')['ausgangswert']
    assert a['audit_runden_unvollstaendig'] == a['nacharbeit_unbekannt'] == 1
    assert a['median_audit_runden'] is a['median_nacharbeit'] is None


@pytest.mark.parametrize('bau_start, erwartet', [(20, 0), (50, 1)])
def test_nacharbeit_ist_mindestwert_wenn_ein_audit_ohne_kennung_vorliegt(welt, bau_start, erwartet):
    """Fehler vor Fix: exakte Nacharbeit trotz unbekannter erster Runde.
    Naechster Rundentest markiert nur Runden, nicht Nacharbeit oder deren Median.
    """
    h, _, prs, _, run = welt
    prs['code'] = [pr(41), pr(42, number=2)]
    h.extend([huelle('ohne', pruef_art='audit'),
              huelle('bekannt', 30, pruef_art='audit', pruefung_id='r2'),
              huelle('bau', bau_start, anlass='bau'),
              huelle('voll', 30, set_id='42', pruef_art='audit', pruefung_id='r1')])
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    z = next(z for z in b['auftraege'] if z['nr'] == 41)
    assert b['ausgangswert']['nacharbeit_unbekannt'] == 1
    assert b['ausgangswert']['median_nacharbeit'] == 0
    assert z['nacharbeit'] == erwartet and z['nacharbeit_unvollstaendig'] is True
    assert ('Nacharbeit mindestens 1' if erwartet else 'Nacharbeit unbekannt') in run('41', json_ausgabe=False)


def test_gescheiterte_audit_runde_zaehlt_nicht_als_runde(welt):
    """Fehler: reine Ausfaelle beginnen Nacharbeit; alter Postentest hat erfolgreiche Audits."""
    h, _, _, _, run = welt
    h.extend([huelle('fehler', pruef_art='audit', pruefung_id='r1'),
              huelle('bau', 20, anlass='bau'),
              huelle('gut', 40, pruef_art='audit', pruefung_id='r2'),
              huelle('retry', 41, pruef_art='audit', pruefung_id='r2')])
    for r in (h[0], h[-1]):
        r['output'] = json.dumps(dict(run_status='run_error', duration_s=10))
    z = run('41')['auftraege'][0]
    assert z['pruefrunden']['audit'] == 1 and z['nacharbeit'] == 0
    assert z['gescheiterte_pruefrunden']['audit'] == 1
    assert z['nacharbeit_unvollstaendig'] is False
    assert 'gescheiterte Prüfrunden: Audit 1' in run('41', json_ausgabe=False)


@pytest.mark.parametrize('art, rolle, unsicher', [
    *[(a, None, set()) for a in ('go_nachpruefung', 'go_sichtung', 'beispiel', 'holdout', 'smoke')],
    *[(None, r, {a}) for r, a in [('pruefer-audit', 'audit'), ('pruefer-plan', 'plan'),
                                 ('kontra', 'kontra'), ('treue', 'treue')]],
    (None, 'pruefer', {'audit', 'plan', 'kontra', 'treue'})])
def test_andere_bekannte_pruefarten_machen_die_runden_nicht_unsicher(welt, art, rolle, unsicher):
    """Fehler: bekannte Fremdart vergiftet alle Runden; alter Kennungstest kennt keine Fremdart.
    Faengt auch die Eingrenzung fehlender Arten durch eindeutige Rollen, keine neuen Adapter-Arten.
    """
    h, _, _, _, run = welt
    h.extend([huelle('a', pruef_art='audit', pruefung_id='r1'),
              huelle('b', 20, pruef_art='audit', pruefung_id='r2'),
              # 91: erfundener Start, 61 s nach Rundenende; kein gebundener Review.
              huelle('anders', 91, anlass='pruefung', pruef_art=art, rolle=rolle)])
    z = run('41')['auftraege'][0]
    assert z['pruefrunden']['audit'] == 2
    assert {a for a, u in z['pruefrunden_unvollstaendig'].items() if u} == unsicher
    assert z['nacharbeit_unvollstaendig'] == ('audit' in unsicher)
    assert az.rundentext(z, 'audit') == ('mindestens 2' if 'audit' in unsicher else '2')


def test_neues_fenster_nach_unbekanntem_reset_steht_getrennt(welt):
    """Fehler: alter Anker ueberlebt unbekannt; alter Reset-Test springt direkt zwischen Resets."""
    h, preise, _, _, run = welt
    h.append(messlauf('lang', 0, 40, 50, 0, 5, 40))
    h[0]['output'] = json.dumps(dict(run_status='ok', duration_s=40, kontingent_ende=stand(5, 40, 2000)))
    h.extend([huelle('punkt1', 10, set_id='42', kontingent_start=stand(52, 10)),
              huelle('unbekannt', 20, set_id='42', kontingent_start=f'defa:weekly=1@{START.timestamp()+20}/unbekannt'),
              huelle('punkt2', 30, set_id='42', kontingent_start=stand(2, 30, 2000))])
    preise.update({r['traceId']: 1 for r in h})
    q = run('41')['auftraege'][0]['kontingent'][0]
    assert {a['reset'] for a in q['anteile']} == {START.timestamp()+1000, START.timestamp()+2000}
    assert 'Reset unbekannt' in q['ungewiss']
    # Neues Intervall: langer Lauf Gewicht 1*10/40, Punkttraeger 1*10/10.
    assert sum(a['prozentpunkte'] for a in q['anteile']) == pytest.approx(2 + 3/5)


def test_langes_fenster_wird_in_zeitbloecken_gelesen(welt, monkeypatch):
    """Fehler: Monatsabfrage laeuft in Seitengrenze; alter Abschneidetest prueft nur lauten Abbruch.
    Faengt Umfeld/Konten, Grenzen, Entdoppelung und Parallelitaet, keine echte Dienstdichte.
    """
    from threading import Lock
    h, preise, prs, _, run = welt
    tag = 24*60*60  # Erfundener UTC-Testtag in Sekunden.
    prs['code'] = [pr(merge=30*tag)]
    h.extend([huelle('anfang'), huelle('grenze', 7*tag), huelle('ende', 30*tag)])
    preise.update({r['traceId']: 1 for r in h})
    h.append(huelle('ohne', 14*tag, set_id='unbekannt', anlass='pruefung'))
    preise['spur-ohne'] = 7
    alt = az.sb._anfrage
    anfragen, aktiv, maximum = [], 0, 0
    schloss = Lock()
    def api(method, path, params=None, body=None):
        nonlocal aktiv, maximum
        if path.endswith('/observations') and 'fromStartTime' in params:
            with schloss:
                aktiv += 1
                maximum = max(maximum, aktiv)
            try:
                von, bis = az.zeit(params['fromStartTime']), az.zeit(params['toStartTime'])
                assert bis-von <= az.TAG*7, 'ungeteilter Monatsabruf trifft Seitengrenze'
                anfragen.append(params)
                result = alt(method, path, params, body)
                # Externe Grenze kann inklusive sein: dieselbe Huelle nie zweimal zaehlen.
                result['data'].extend(r for r in h if az.zeit(r['startTime']) == bis)
                return result
            finally:
                with schloss:
                    aktiv -= 1
        return alt(method, path, params, body)
    monkeypatch.setattr(az.sb, '_anfrage', api)
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-31')
    assert b['auftraege'][0]['anzahl'] == 3 and b['auftraege'][0]['listenpreis_usd'] == 3
    assert b['ohne_auftrag']['anzahl'] == 1 and b['ohne_auftrag']['listenpreis_usd'] == 7
    assert maximum <= 3
    for konto in (False, True):
        spans = sorted((az.zeit(a['fromStartTime']), az.zeit(a['toStartTime'])) for a in anfragen
                       if any(f.get('key') == 'konto' for f in json.loads(a['filter'])) == konto
                       and not any(f.get('key') == 'attributes.langsmith.metadata.konto' for f in json.loads(a['filter'])))
        assert len(spans) > 1
        assert all(a[1] == b[0] for a, b in zip(spans, spans[1:]))


def test_paket_mit_unlesbaren_zeilen_ist_mindestwert(welt):
    """Fehler: Teilpaket wirkt vollstaendig; alter Exporttest behandelt nur ganz gescheiterte Pakete."""
    h, preise, _, _, run = welt
    h.append(huelle('paket', anlass='sitzung', verbrauch_nachrichten=20, verbrauch_unlesbar='5'))
    preise['spur-paket'] = 12
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    z = b['auftraege'][0]
    assert z['verbrauch_unlesbar'] == z['laeufe'][0]['verbrauch_unlesbar'] == 5
    assert z['listenpreis_mindestwert'] and z['sitzungs_nachrichten_mindestwert']
    assert z['sitzungs_nachrichten'] == 20 and z['listenpreis_usd'] == 12
    assert b['ausgangswert']['auftraege_mit_unvollstaendigem_preis'] == 1
    s = run('41', '--laeufe', json_ausgabe=False)
    assert 'mindestens 12,00 Dollar' in s and 'Nachrichten mindestens 20' in s
    assert 'unlesbare Verbrauchszeilen 5' in s
    assert 'nach der Landung (nicht in Summe): keine' in s and '**ohne Auftrag**: keine' in s
    s = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01', json_ausgabe=False)
    assert 'Ausgangswert Bau: keine' in s
    assert 'Läufe ohne Preis: 0,0 Prozent; ohne Konto: 0,0 Prozent' in s


def test_kontingent_nimmt_den_stand_vor_dem_ersten_start_mit(welt):
    """Fehler: erster Anstieg fehlt; alter Verteilungstest misst erst am Start.
    Faengt vergangene Orca-Punkte mit 3 Punkten Verbrauch, keine neuen Formate.
    """
    h, preise, _, _, run = welt
    r = huelle('a', 2, 8, kontingent_start=stand(10, 0))
    r['output'] = json.dumps(dict(run_status='ok', duration_s=8, kontingent_ende=stand(13, 9)))
    h.append(r)
    preise['spur-a'] = 1
    q = run('41')['auftraege'][0]['kontingent'][0]
    assert q['anteile'][0]['prozentpunkte'] == 3
    # Runde 4: vor dem Lauf liegt zugleich ungemessene Nutzung im Intervall.
    assert q['ungewiss'] == ['Laufzeit nicht ganz abgedeckt', 'nicht erfasste Nutzung möglich']


def messlauf(i, start, dauer, p0, t0, p1, t1, reset=1000, **meta):
    r = huelle(i, start, dauer, kontingent_start=stand(p0, t0, reset), **meta)
    r['output'] = json.dumps(dict(run_status='ok', duration_s=dauer,
                                  kontingent_ende=stand(p1, t1, reset)))
    return r


@pytest.mark.parametrize('spaeter', [False, True])
def test_kontingent_nennt_jede_nicht_abgedeckte_laufzeit(welt, spaeter):
    """Fehler: ein Intervall behauptet volle Deckung; alter Reset-Test hat exakte Enden."""
    h, preise, _, anfragen, run = welt
    h.append(messlauf('a', 0, 30, 10, 0, 12, 20))
    if spaeter:
        h.append(messlauf('nachbar', 31, 10, 15, 31, 15, 41, set_id='42'))
    preise['spur-a'] = 1
    q = run('41')['auftraege'][0]['kontingent'][0]
    assert sum(a['prozentpunkte'] for a in q['anteile']) == (5 if spaeter else 2)
    # Spaeterer Punkt schliesst die Messluecke, aber 30..31 hat keinen erfassten Lauf.
    assert q['ungewiss'] == (['nicht erfasste Nutzung möglich'] if spaeter else ['Laufzeit nicht ganz abgedeckt'])
    konten = [a for a in anfragen if isinstance(a, dict) and 'filter' in a and
              any(f.get('key') == 'konto' for f in json.loads(a['filter']))]
    assert len(konten) == 1
    assert az.zeit(konten[0]['fromStartTime']) == START-az.KONTO_VORLAUF


@pytest.mark.parametrize('mangel', ['preis', 'reset', 'stillstand', 'anmeldung', 'einzelanmeldung'])
def test_kontingent_mangel_trifft_nur_ueberlappende_laeufe(welt, mangel):
    """Fehler: Fremdintervall vergiftet alle; alter Ungewiss-Test hat nur einen Lauf."""
    h, preise, _, _, run = welt
    h.extend([messlauf('a', 0, 10, 0, 0, 2, 10),
              messlauf('mitte', 20, 10, 2, 20, 4, 30, set_id='42'),
              messlauf('b', 40, 10, 4, 40, 6, 50)])
    preise.update({'spur-a': 1, 'spur-b': 1})
    if mangel == 'reset':
        h[1]['output'] = json.dumps(dict(run_status='ok', duration_s=10,
                                         kontingent_ende=stand(4, 30, 2000)))
        h[2] = messlauf('b', 40, 10, 4, 40, 6, 50, reset=2000)
        preise['spur-mitte'] = 1
    elif mangel == 'stillstand':
        h[1] = messlauf('mitte', 20, 10, 2, 20, 2, 30, set_id='42')
        h[2] = messlauf('b', 40, 10, 2, 40, 4, 50)
        # Stillstand ist auch ohne Preis null, nicht ungewiss.
        h[1]['metadata']['set_id'] = '41'
    elif mangel in ('anmeldung', 'einzelanmeldung'):
        h[1]['metadata']['set_id'] = '41'
        h[1]['metadata']['kontingent_start'] += ';'+stand(0, 20, code='andere')
        if mangel == 'anmeldung':
            out = json.loads(h[1]['output'])
            out['kontingent_ende'] += ';'+stand(1, 30, code='andere')
            h[1]['output'] = json.dumps(out)
        preise['spur-mitte'] = 1
    qs = {q['id']: q for q in run('41')['auftraege'][0]['kontingent']}
    assert qs['a']['ungewiss'] == qs['b']['ungewiss'] == []
    assert qs['a']['anteile'][0]['prozentpunkte'] == qs['b']['anteile'][0]['prozentpunkte'] == 2
    if mangel in ('anmeldung', 'einzelanmeldung'):
        assert 'mehrere Anmeldungen fuer weekly' in qs['mitte']['ungewiss']
    if mangel == 'stillstand':
        assert qs['mitte']['ungewiss'] == []
        assert sum(a['prozentpunkte'] for a in qs['mitte']['anteile']) == 0
    # Ein Ziel-Lauf ueber den Reset behaelt den bekannten Rest UND den Grund.
    if mangel == 'reset':
        h[0] = messlauf('lang', 0, 50, 0, 0, 6, 50, reset=2000)
        h[0]['metadata']['kontingent_start'] = stand(0, 0)
        preise['spur-lang'] = 1
        q = next(q for q in run('41')['auftraege'][0]['kontingent'] if q['id'] == 'lang')
        assert 'Reset im Messintervall' in q['ungewiss'] and q['anteile']


def test_vortest_abgebrochen_und_erfolgreich_ist_gruen(welt, monkeypatch):
    """Fehler: CANCELLED schlaegt SUCCESS; alter Postentest hat nur einen Check."""
    h, _, _, _, run = welt
    h.append(huelle('a'))
    alt = az._gh_json
    def gh(args, cwd):
        if args[:2] == ['pr', 'view']:
            return {'statusCheckRollup': [dict(name='ks-vortest', status='COMPLETED', conclusion=c)
                                          for c in ('CANCELLED', 'SUCCESS')]}, ''
        return alt(args, cwd)
    monkeypatch.setattr(az, '_gh_json', gh)
    assert run('41')['auftraege'][0]['tests'] == 'grün'
    assert az.vortest_status([dict(statusCheckRollup=[dict(name='ks-vortest', conclusion='FAILURE')])]) == 'rot'
    assert az.vortest_status([dict(statusCheckRollup=[dict(name='ks-vortest', conclusion='CANCELLED')])]) != 'grün'


def test_pruefrunden_ohne_kennung_sind_nie_null(welt):
    """Fehler: fehlende Erfassung senkt Median; alter Rundentest hat volle Kennungen."""
    h, preise, prs, _, run = welt
    prs['code'] = [pr(41), pr(42, number=2)]
    h.extend([huelle('a', pruef_art='audit', pruefung_id='r1'),
              huelle('b', pruef_art='audit'),
              huelle('c', set_id='42', rolle='pruefer-audit')])
    preise.update({r['traceId']: 1 for r in h})
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    zs = {z['nr']: z for z in b['auftraege']}
    assert az.rundentext(zs[41], 'audit') == 'mindestens 1'
    assert az.rundentext(zs[42], 'audit') == 'unbekannt'
    assert b['ausgangswert']['median_audit_runden'] is None
    assert b['ausgangswert']['audit_runden_unvollstaendig'] == 2
    h[1]['metadata']['pruefung_id'] = 'r2'
    a = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')['ausgangswert']
    assert a['median_audit_runden'] == 2 and a['audit_runden_unvollstaendig'] == 1


def test_gescheiterter_paketversand_zaehlt_nicht_als_paket(welt):
    """Fehler: Retry verdoppelt Nachrichten; alter Pakettest hat nur Erfolge."""
    h, preise, prs, _, run = welt
    prs['code'] = [pr(41), pr(42, number=2)]
    h.append(huelle('ohnepaket', set_id='42'))
    preise['spur-ohnepaket'] = 7
    h.extend([huelle(i, anlass='sitzung', verbrauch_von=stamp(0), verbrauch_bis=stamp(10),
                     verbrauch_nachrichten=50) for i in ('fehl', 'gut')])
    h[1]['output'] = json.dumps(dict(run_status='run_error', duration_s=10))
    preise['spur-gut'] = 3
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    z, a = next(z for z in b['auftraege'] if z['nr'] == 41), b['ausgangswert']
    assert z['anzahl'] == z['sitzungs_pakete'] == 1 and z['sitzungs_nachrichten'] == 50
    assert z['ohne_preis'] == 0 and z['listenpreis_usd'] == 3
    assert z['gescheiterte_paket_exporte'] == a['gescheiterte_paket_exporte'] == 1
    assert [r['id'] for r in z['kontingent']] == ['gut']
    assert a['listenpreis_median_mit_paket_bekannter_anteil_usd'] == 3
    assert a['listenpreis_median_mit_paket_fallzahl'] == 1
    assert a['listenpreis_median_bekannter_anteil_usd'] == 5
    assert a['listenpreis_median_fallzahl'] == 2
    assert a['auftraege_ohne_sitzungs_paket'] == [42]
    assert 'gescheiterte Paket-Exporte 1' in run('41', json_ausgabe=False)


def test_lauf_mit_zwei_ticketkennungen_zaehlt_einmal(welt):
    """Fehler: Vereinigung zaehlt Preis doppelt; alter Kennungstest hat gleiche Nummern."""
    h, preise, prs, _, run = welt
    prs['code'] = [pr(41), pr(42, number=2)]
    h.extend([huelle('a', welle_id='ticket-42'), huelle('b', set_id='unbekannt', welle_id='42')])
    preise.update({'spur-a': 5, 'spur-b': 2})
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    assert {z['nr']: z['listenpreis_usd'] for z in b['auftraege']} == {41: 5, 42: 2}
    assert b['ausgangswert']['listenpreis_summe_usd'] == 7
    assert sum(z['anzahl'] for z in b['auftraege']) == 2
    assert b['doppelte_kennungen'] == b['ausgangswert']['doppelte_kennungen'] == 1


@pytest.mark.parametrize('quelle', ['gh', 'langfuse'])
@pytest.mark.parametrize('fehler', ['netz', 'dauerhaft', 'anmeldung', 'format', 'limit'])
def test_netz_aussetzer_wird_einmal_laut_wiederholt(welt, monkeypatch, capsys, quelle, fehler):
    """Fehler: sporadisches Netz beendet Ausgabe; alter Quellentest prueft keinen Retry."""
    h, preise, _, _, run = welt
    # H2: Retry-Pause separat geprueft, hier keine echte Wartezeit am Netz-Fake.
    monkeypatch.setattr(az.time, 'sleep', lambda sekunden: None)
    h.append(huelle('a'))
    preise['spur-a'] = 1
    n = []
    grenze = az if quelle == 'gh' else az.sb
    name = '_gh_json' if quelle == 'gh' else '_anfrage'
    alt = getattr(grenze, name)
    grund = {'netz': 'connection reset', 'dauerhaft': 'connection reset',
             'anmeldung': 'HTTP 401', 'format': 'Antwort ist kein JSON', 'limit': 'Seiten-Grenze'}[fehler]
    def kaputt(*args, **kwargs):
        n.append(1)
        if len(n) == 1 or fehler != 'netz':
            if quelle == 'gh':
                return None, grund
            raise az.sb.SpurenBackendFehler('Langfuse nicht erreichbar' if fehler in ('netz', 'dauerhaft') else grund)
        return alt(*args, **kwargs)
    monkeypatch.setattr(grenze, name, kaputt)
    if fehler == 'netz':
        assert run('41')['auftraege'][0]['listenpreis_usd'] == 1
        # run() entnimmt stdout/stderr; der direkte Grenzaufruf belegt genau 2 Versuche.
        n.clear()
    else:
        assert az.main(['41', '--json']) == 1
        aus = capsys.readouterr()
        assert ('genau einmal wiederholt' in aus.err) == (fehler == 'dauerhaft')
        # Parallel laufende Ticket-Abfragen koennen weitere eigene Versuche haben.
        n.clear()
    if quelle == 'gh':
        lesen = lambda: az.gh(['pr', 'view', '1', '--repo', 'erfunden/code', '--json', 'statusCheckRollup'])
    else:
        lesen = lambda: az.langfuse_anfrage('GET', '/api/public/v2/observations',
                                           {'fields': 'core,basic,time,metadata,io', 'filter': '[]'})
    if fehler == 'netz':
        lesen()
    else:
        with pytest.raises((az.QuellenFehler, az.sb.SpurenBackendFehler)):
            lesen()
    assert len(n) == (2 if fehler in ('netz', 'dauerhaft') else 1)
    assert capsys.readouterr().err.count('genau einmal wiederholt') == (1 if fehler in ('netz', 'dauerhaft') else 0)


def test_frisch_gelandeter_pr_fehlt_im_suchindex_und_bleibt_doch(welt, monkeypatch):
    """Fehler: Liste wird durch Suchindex ersetzt; alter Seitentest findet alles in Suche."""
    h, preise, prs, _, run = welt
    h.append(huelle('a', 110))
    preise['spur-a'] = 5
    prs['code'] = [pr(41, 120, 1)]
    alt = az._gh_json
    def gh(args, cwd):
        if args[:2] == ['pr', 'list']:
            return ([pr(41, 100, 2)] if args[args.index('--repo')+1].endswith('/code') else []), ''
        return alt(args, cwd)
    monkeypatch.setattr(az, '_gh_json', gh)
    z = run('--juengste', '1')['auftraege'][0]
    assert z['landung'] == stamp(120) and z['listenpreis_usd'] == 5
    assert z['tests'] == 'grün' and z['nach_der_landung']['anzahl'] == 0
    monkeypatch.setattr(az, '_gh_json', lambda args, cwd: ([], '') if args[:2] == ['pr', 'list'] else alt(args, cwd))
    assert run('--juengste', '1')['auftraege'][0]['landung'] == stamp(120)


def test_platzhalter_unbekannt_macht_keinen_lauf_zur_pruefung(welt):
    """Fehler: echter Platzhalter macht Bau zu Pruefung; alter Postentest hat ihn nicht."""
    h, _, _, _, run = welt
    h.extend([huelle('bau', anlass='bau', rolle='test-schreiber', pruef_art='unbekannt'),
              huelle('plan', anlass='bau', rolle='planer', pruef_art='unbekannt'),
              huelle('paket', anlass='sitzung', pruef_art='unbekannt'),
              huelle('audit', rolle='pruefer-audit', anlass='unbekannt', pruef_art='unbekannt'),
              huelle('smoke', pruef_art='smoke')])
    # Vorab gefangener Fehler: bool('unbekannt') zaehlt diesen Bau als Pruefung.
    assert az.lauf(h[0], {})['posten'] == 'Bau'
    # Ein echter Collector-Wert gewinnt gegen den direkten Platzhalter.
    h[0]['metadata']['attributes.langsmith.metadata.pruef_art'] = 'unbekannt'
    h[0]['metadata']['attributes.langsmith.metadata.konto'] = 'unbekannt'
    h[1]['metadata']['anlass'] = 'unbekannt'
    h[1]['metadata']['attributes.langsmith.metadata.anlass'] = 'bau'
    z = run('41')['auftraege'][0]
    rs = {r['id']: r for r in z['laeufe']}
    assert rs['bau']['posten'] == 'Bau' and not rs['bau']['pruefung']
    assert rs['plan']['posten'] == 'Planung' and rs['plan']['bau']
    assert not rs['paket']['pruefung']
    assert rs['audit']['posten'] == 'Prüfung' and rs['audit']['pruef_art'] is None
    assert rs['smoke']['posten'] == 'Übriges' and not rs['smoke']['pruefung']
    assert z['pruefungen_ohne_kennung'] == z['pruefungen_ohne_art'] == 1
    assert az.merkmal(dict(metadata={'konto': 'unbekannt',
        'attributes.langsmith.metadata.konto': 'erfunden'}), 'konto') == 'erfunden'


def test_ausgabe_ist_kurz_und_gerundet_einzelne_laeufe_nur_auf_wunsch(welt):
    """Fehler: Lauf-Flut, None und Rohpraezision; alter Abo-Test prueft nur Kostenart."""
    h, preise, _, _, run = welt
    h.extend([huelle('winzig', dauer=74.163925724987, anlass='bau'),
              huelle('paket', anlass='sitzung')])
    preise['spur-winzig'] = 0.001234567
    s = run('41', json_ausgabe=False)
    assert 'Lauf winzig' not in s and 'Lauf paket' not in s
    assert 'None' not in s and '74.163925724987' not in s
    assert 'unter 0,01 Dollar' in s and '1,2 min' in s
    assert '10:01:40' not in s and '2026-12-01 10:01' in s
    for name in ('Planung', 'Bau', 'Prüfung', 'Fehlversuche', 'Hochstufen'):
        assert name+':' in s
    assert 'Planung: keine' in s and 'Abo' in s and 'Rest ungewiss' in s
    details = run('41', '--laeufe', json_ausgabe=False)
    assert 'Lauf winzig' in details and 'Lauf paket' in details and 'None' not in details
    assert run('41')['auftraege'][0]['listenpreis_usd'] == 0.001234567


def test_kontingent_steht_je_auftrag_mit_mindestwert_und_rest(welt):
    """Fehler: nur Laufanteile statt Auftrag; alter Reset-Test summiert nicht."""
    h, preise, _, _, run = welt
    for i, start, p0, p1, reset in [('a', 0, 0, 2, 1000), ('b', 10, 2, 5, 1001),
                                   ('c', 30, 0, 0.04, 2000)]:
        r = huelle(i, start, 10, kontingent_start=stand(p0, start, reset))
        r['output'] = json.dumps(dict(run_status='ok', duration_s=10,
                                      kontingent_ende=stand(p1, start+10, reset)))
        h.append(r)
        preise[r['traceId']] = 1
    h.append(huelle('ohne', 60, 10))
    z = run('41')['auftraege'][0]
    q = z['kontingent_summe']
    assert [a['prozentpunkte'] for a in q['anteile']] == pytest.approx([5, 0.04])
    assert len({a['reset'] for a in q['anteile']}) == 2
    assert q['rest_ungewiss_laeufe'] == 1
    assert q['gruende'] == {'Stand fehlt oder ist unlesbar': 1}
    s = run('41', json_ausgabe=False)
    # Runde 4: gleicher Rechenwert, ehrlich als Schaetzung benannt.
    assert 'geschätzt 5,0 Prozentpunkte' in s and 'geschätzt unter 0,1 Prozentpunkte' in s
    assert 'Rest ungewiss: 1' in s and 'Stand fehlt oder ist unlesbar: 1' in s


def test_ausgangswert_hat_median_auch_bei_laeufen_ohne_listenpreis(welt):
    """Fehler: ein fehlender Preis vernichtet Median; alter Baseline-Test hat nur volle Preise."""
    h, preise, prs, _, run = welt
    prs['code'] = [pr(41), pr(42, number=2), pr(43, number=3)]
    h.extend([huelle('a', anlass='bau'), huelle('agya'),
              huelle('b', set_id='42', anlass='bau'), huelle('agyb', set_id='42'),
              huelle('c', set_id='43'),
              huelle('audit', 20, set_id='42', pruef_art='audit', pruefung_id='r'),
              huelle('nach', 40, set_id='42', anlass='bau')])
    preise.update({'spur-a': 2, 'spur-b': 6})
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    a = b['ausgangswert']
    assert a['listenpreis_median_bekannter_anteil_usd'] == 4 and a['listenpreis_summe_usd'] == 8
    assert a['listenpreis_median_fallzahl'] == 2
    assert a['listenpreis_summe_mindestwert'] is True
    assert a['listenpreis_median_mit_paket_bekannter_anteil_usd'] is None
    assert a['listenpreis_median_mit_paket_fallzahl'] == 0
    assert a['auftraege_ohne_sitzungs_paket'] == [43, 42, 41]
    assert a['auftraege_mit_unvollstaendigem_preis'] == 3
    assert a['auftraege_ganz_ohne_preis'] == 1
    assert a['median_nacharbeit'] == 1 and a['nacharbeit_unbekannt'] == 2
    s = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01', json_ausgabe=False)
    assert 'Median Listenpreis: 4,0 Dollar' in s
    assert 'Median Listenpreis: mindestens' not in s and 'Fallzahl 2' in s
    assert 'Summe Listenpreis: mindestens 8,00 Dollar' in s
    assert 'Nacharbeit: Median 1' in s and 'unbekannt 2' in s
    assert 'Befehl:' in s and 'Stand' in s and 'Ausgangswert: {' not in s


@pytest.mark.parametrize('modus', ['juengste', 'fenster'])
def test_juengste_beendet_die_pr_abfrage_sobald_nichts_neueres_kommen_kann(monkeypatch, modus):
    """Fehler: Vollhistorie oder Abbruch nach PR- statt Ticketzahl; alter Cursortest prueft nur Fehler."""
    graph, gesucht = [], []
    # Viele kuerzlich geaenderte alte PRs sind KEINE jungen Landungen.
    seiten = [[dict(pr(41, 90, 1), updatedAt=stamp(300)),
               dict(pr(41, 80, 2), updatedAt=stamp(290))],
              [dict(pr(99, 10, 3), updatedAt=stamp(280)),
               dict(pr(42, 100, 4), updatedAt=stamp(200))],
              [dict(pr(43, 40, 5), updatedAt=stamp(50))]]
    def gh(args, cwd):
        repo = args[args.index('--repo')+1] if '--repo' in args else None
        if args[:2] == ['pr', 'list']:
            nr = int(args[args.index('--search')+1].split('/')[1].split('-')[0])
            gesucht.append((repo, nr))
            # Gleiche PR-Identitaeten wie die Liste, plus ein alter PR je Ticket.
            return (([pr(42, 100, 4), pr(42, -100, 142)] if nr == 42 else
                     [pr(41, 90, 1), pr(41, 80, 2), pr(41, -100, 141)])
                    if repo.endswith('/code') else []), ''
        assert 'orderBy:{field:UPDATED_AT,direction:DESC}' in next(a for a in args if a.startswith('query='))
        name = next(a for a in args if a.startswith('name='))
        if name.endswith('papier'):
            rows, more, cursor = [], False, None
        else:
            after = next((a for a in args if a.startswith('after=')), None)
            index = 0 if after is None else int(after.split('=')[1])
            assert index < 3, 'Abfrage haette schon enden muessen'
            graph.append(index)
            rows, more, cursor = seiten[index], True, str(index+1)
        return {'data': {'repository': {'pullRequests': {'nodes': rows, 'pageInfo': {
            'hasNextPage': more, 'endCursor': cursor}}}}}, ''
    monkeypatch.setattr(az, '_gh_json', gh)
    monkeypatch.setattr(az, '_projekt_repo', lambda p: 'erfunden/'+('code' if p == az.WERKZEUG_PROJEKT else 'papier'))
    von = az.zeit(stamp(60)) if modus == 'fenster' else None
    ts = az.auftraege_holen([], 2, von, az.zeit(stamp(150)) if von else None)
    assert [t['nr'] for t in ts] == [42, 41]
    # Runde 4: eine Kopfseite nachlesen; keine weitere Vollhistorie.
    assert graph == [0, 1, 2, 0]
    # Listenfunde werden seit Audit-Runde 1 behalten; nichts wird verworfen.
    assert [{p['number'] for p in t['prs']} for t in ts] == [{4, 142}, {1, 2, 141}]
    assert set(gesucht) == {(f'erfunden/{repo}', nr) for repo in ('code', 'papier') for nr in (41, 42)}


def test_abgeschnittene_abfrage_ist_fehler_statt_kleiner_summe(monkeypatch):
    """Fehler: Metrics-Limit wird als vollstaendige kleinere Summe ausgegeben.
    Naechster: test_huellen_seitengrenze_bricht_laut_ab prueft nur Beobachtungen.
    Faengt Kosten-Abschneiden, nicht Aenderungen am echten Serverformat.
    """
    monkeypatch.setattr(mb, "_metrics", lambda q: [
        {"traceId": "t", "sum_totalCost": 1} for _ in range(mb.ZEILEN_LIMIT)])
    with pytest.raises(mb.BerichtFehler, match="Limit|abgeschnitten"):
        mb.kosten_holen([{"traceId": "t", "startTime": "2026-12-01T10:00:00Z"}])
    monkeypatch.setattr(mb, '_metrics', lambda q: [])
    monkeypatch.setattr(az, '_gh_json', lambda args, cwd: (None, 'Quelle fehlt: gh'))
    assert az.main(['41', '--json']) == 1
    monkeypatch.setattr(az.sb, '_anfrage', lambda *args: {'data': [], 'meta': {'cursor': 'wiederholt'}})
    with pytest.raises(mb.BerichtFehler, match='Seiten-Grenze|Cursor'):
        mb.huellen_holen(metadaten={'set_id': '41'})
    # Volle gh-Trefferseite ist kein Ende. Zweite Abfrage liefert den 31. PR.
    seiten = []
    def volle_seite(args, cwd):
        # Neue Kopfseite an der gh-Grenze; die 31-Treffer-Prüfung bleibt.
        if args[:2] == ['api', 'graphql']:
            return {'data': {'repository': {'pullRequests': {'nodes': [], 'pageInfo': {
                'hasNextPage': False, 'endCursor': None}}}}}, ''
        limit = int(args[args.index('--limit')+1])
        seiten.append(limit)
        n = 30 if limit == 30 else 31
        return [pr(number=i+1) for i in range(n)], ''
    monkeypatch.setattr(az, '_gh_json', volle_seite)
    assert len(az.prs_holen('erfunden/code', [41])) == 31
    assert seiten == [30, 60]
    # GraphQL: fehlender Fortschritt am Cursor bleibt ein Quellenfehler.
    monkeypatch.setattr(az, '_gh_json', lambda args, cwd: ({'data': {'repository': {
        'pullRequests': {'nodes': [], 'pageInfo': {'hasNextPage': True, 'endCursor': 'gleich'}}}}}, ''))
    with pytest.raises(az.QuellenFehler, match='Cursor'):
        az.prs_holen('erfunden/code', [])


def test_zeile_trennt_posten_und_zaehlt_jeden_lauf_einmal(welt):
    """Beispiel 1: ein Posten je Lauf, zwei Audits, Nacharbeit und Modell/Konto.
    Naechster test_kosten_je_spur_mittel: keine Ticket-Posten und keine Nacharbeit.
    """
    h, preise, _, _, run = welt
    h.extend([huelle('plan', rolle='planer'), huelle('bau', 15, anlass='bau'),
              huelle('a1', 30, anlass='pruefung', pruef_art='audit', pruefung_id='runde-a'),
              huelle('a2', 31, anlass='pruefung', pruef_art='audit', pruefung_id='runde-a'),
              huelle('nach', 50, anlass='bau'),
              huelle('b1', 70, anlass='pruefung', pruef_art='audit', pruefung_id='runde-b'),
              huelle('hoch', 80, anlass='bau', bau_stufe=1), huelle('fehler', 90, anlass='bau', bau_stufe=1)])
    h[-1]['output'] = json.dumps(dict(run_status='run_error', duration_s=10))
    preise.update({r['traceId']: 2 for r in h})
    z = run('41')['auftraege'][0]
    posten = {p['name']: p for p in z['posten']}
    assert z['anzahl'] == sum(p['anzahl'] for p in z['posten']) == 8
    assert z['listenpreis_usd'] == 16
    assert posten['Planung']['anzahl'] == posten['Hochstufen']['anzahl'] == posten['Fehlversuche']['anzahl'] == 1
    assert posten['Prüfung']['anzahl'] == 3
    assert z['tests'] == 'grün' and z['pruefrunden']['audit'] == 2 and z['nacharbeit'] == 3
    assert z['bau_stufe_nicht_erfasst'] == 2
    assert posten['Bau']['modelle_konten'][0]['modell'] == 'erfunden-klein'
    assert posten['Bau']['modelle_konten'][0]['konto'] == 'erfunden'
    h[0]['output'] = 'nicht lesbar'
    z = run('41')['auftraege'][0]
    assert z['status_unlesbar'] == 1
    assert next(p for p in z['posten'] if p['name'] == 'Fehlversuche')['anzahl'] == 1


def test_ticketkennungen_werden_vereinigt_und_sitzungspakete_bleiben(welt):
    """Beispiel 1: beide Kennungen/Schreibweisen/Praefixe, keine Doppelzaehlung.
    Naechster test_sitzungs_pakete_zaehlen_nicht_als_laeufe trennt Pakete nur im Modellbericht.
    """
    h, preise, _, anfragen, run = welt
    for i, key, value in [('a','set_id','41'), ('b','welle_id','ticket-41'),
                          ('c','attributes.langsmith.metadata.set_id','ticket-41'),
                          ('d','attributes.langsmith.metadata.welle_id','41')]:
        r = huelle(i)
        r['metadata'].pop('set_id')
        r['metadata'][key] = value
        h.append(r)
    h.append(huelle('paket', 150, anlass='sitzung', rolle='hauptsitzung',
                    verbrauch_von=stamp(-100), verbrauch_bis=stamp(150), verbrauch_nachrichten=370))
    preise.update({r['traceId']: 1 for r in h})
    z = run('41')['auftraege'][0]
    assert z['anzahl'] == 5 and z['sitzungs_pakete'] == 1 and z['sitzungs_nachrichten'] == 370
    assert z['nach_der_landung']['anzahl'] == 0 and z['listenpreis_usd'] == 5
    assert z['posten'][0]['dauer_s'] is None
    assert run('41')['fenster']['von'] == stamp(-100)
    keys = {f['key'] for a in anfragen if isinstance(a, dict) and 'filter' in a
            for f in json.loads(a['filter']) if f['column'] == 'metadata'}
    assert keys == {'set_id', 'welle_id', 'attributes.langsmith.metadata.set_id',
                    'attributes.langsmith.metadata.welle_id', 'konto', 'attributes.langsmith.metadata.konto'}
    # Alter Leser-Aufruf behaelt Felder und Filter unveraendert.
    mb.huellen_holen(START, az.zeit(stamp(100)))
    assert anfragen[-1] == {'fields': 'core,basic,time,metadata,io', 'limit': az.sb.SEITE_LIMIT,
                           'fromStartTime': START.isoformat(), 'toStartTime': stamp(100),
                           'filter': json.dumps([{'type': 'string', 'column': 'name',
                                                  'operator': '=', 'value': mb.HUELLE}])}


def test_laeufe_nach_der_letzten_landung_stehen_getrennt(welt):
    """Beispiel 1: spaeteste von zwei Repos, spaete Kosten nicht im Nenner.
    Naechster test_sitzungs_pakete_zaehlen_nicht_als_laeufe kennt keine Landung.
    """
    h, preise, prs, _, run = welt
    prs['papier'] = [pr(merge=120, number=2)]
    h.extend([huelle('davor', 110), huelle('danach', 130)])
    preise.update({'spur-davor': 2, 'spur-danach': 8})
    z = run('41')['auftraege'][0]
    assert z['landung'] == stamp(120)
    assert z['anzahl'] == 1 and z['listenpreis_usd'] == 2
    assert z['nach_der_landung']['anzahl'] == 1 and z['nach_der_landung']['listenpreis_usd'] == 8


def test_abo_ohne_betrag_heisst_abo_und_nie_null(welt):
    """Beispiel 2: Abo bei unbekanntem Preis, nie still null.
    Naechster test_abo_ohne_betrag_ist_nicht_preis_fehlt kennt keine Annahme-Zeile.
    """
    h, _, _, _, run = welt
    h.append(huelle('abo'))
    z = run('41')['auftraege'][0]
    assert z['listenpreis_usd'] is None and z['ohne_preis'] == 1
    ausgabe = run('41', json_ausgabe=False)
    assert 'Abo' in ausgabe and 'Listenpreis unbekannt' in ausgabe and 'ungewiss' in ausgabe
    assert 'Preis fehlt' not in ausgabe and '0.0000 Dollar' not in ausgabe
    assert run('41', '--ohne-kontingent')['auftraege'][0]['kontingent'][0]['ungewiss'] == ['nicht abgefragt']


def stand(p, sekunde, reset=1000, code='defa'):
    return f'{code}:weekly={p}@{START.timestamp()+sekunde}/{START.timestamp()+reset}'


def test_kontingent_anteil_nach_listenpreis_und_reset_getrennt(welt):
    """Ebene B: handgerechnet 10*(2*1)/(2*1+6*.5)=4; Mitlauf bekommt 6.
    Naechster test_abo_ohne_betrag_ist_nicht_preis_fehlt rechnet keine Anteile.
    """
    h, preise, _, _, run = welt
    h.extend([huelle('a', 0, 10, kontingent_start=stand(10, 0)),
              huelle('mitlauf', -5, 20, set_id='ticket-42', kontingent_start=stand(20, 10))])
    h[0]['output'] = json.dumps(dict(run_status='ok', duration_s=10, kontingent_ende=stand(20,10,1001)))
    h[1]['output'] = json.dumps(dict(run_status='ok', duration_s=10, kontingent_ende=stand(22,15,1002)))
    preise.update({'spur-a': 2, 'spur-mitlauf': 6})
    q = run('41')['auftraege'][0]['kontingent'][0]
    assert q['anteile'][0]['prozentpunkte'] == pytest.approx(4)
    assert not q['ungewiss']
    # Reset-Sprung: 20->1 ist keine negative Nutzung; 1->3 im neuen Fenster separat.
    h.append(huelle('neu', 20, 10, kontingent_start=stand(1,20,2000)))
    h[-1]['output'] = json.dumps(dict(run_status='ok', duration_s=10, kontingent_ende=stand(3,30,2001)))
    preise['spur-neu'] = 1
    z = run('41')['auftraege'][0]
    qs = {q['id']: q for q in z['kontingent']}
    assert qs['a']['anteile'][0]['reset'] != qs['neu']['anteile'][0]['reset']
    assert qs['neu']['anteile'][0]['prozentpunkte'] == pytest.approx(2)


def test_kontingent_ungewiss_bei_fehlendem_preis_oder_mehreren_anmeldungen(welt):
    """Ebene B: fehlende Preise, Claude-Kuerzel, fallender Stand und Teilwerte.
    Naechster test_abo_ohne_betrag_ist_nicht_preis_fehlt prueft keine Verteilung.
    """
    h, preise, _, _, run = welt
    a = huelle('a', 0, 10, kontingent_start=stand(10,0))
    a['output'] = json.dumps(dict(run_status='ok', duration_s=10, kontingent_ende=stand(20,10)))
    h.append(a)
    assert any('Listenpreis' in g for g in run('41')['auftraege'][0]['kontingent'][0]['ungewiss'])
    preise['spur-a'] = 2
    a['metadata']['kontingent_start'] += ';'+stand(10,0,code='zweite')
    a['output'] = json.dumps(dict(run_status='ok', duration_s=10, kontingent_ende=stand(20,10)+';'+stand(20,10,code='zweite')))
    q = run('41')['auftraege'][0]['kontingent'][0]
    assert any('mehrere Anmeldungen' in g for g in q['ungewiss']) and not q['anteile']
    a['metadata']['kontingent_start'] = stand(20,0)
    a['output'] = json.dumps(dict(run_status='ok', duration_s=10, kontingent_ende=stand(10,10)))
    assert any('faellt' in g for g in run('41')['auftraege'][0]['kontingent'][0]['ungewiss'])
    # Erst berechenbar, dann fallender Stand: Anteil bleibt geschaetzt (Runde 4).
    a['metadata']['kontingent_start'] = stand(0,0)
    h.append(huelle('b', 20, 10, kontingent_start=stand(5,20)))
    h[-1]['output'] = json.dumps(dict(run_status='ok', duration_s=10, kontingent_ende=stand(8,30)))
    preise['spur-b'] = 1
    assert 'geschätzt' in run('41', json_ausgabe=False) and 'Rest ungewiss' in run('41', json_ausgabe=False)


def test_pruefung_ohne_auftrag_bleibt_sichtbar(welt):
    """Beispiel 3 und Ausgangswert: fehlende Kennung bleibt sichtbar, Kalender UTC.
    Naechster test_ohne_kosten_heisst_nicht_abgefragt hat keine Ticket-Auswahl.
    """
    h, preise, _, _, run = welt
    h.extend([huelle('bau', anlass='bau'), huelle('ohne', 50, anlass='pruefung', set_id='unbekannt')])
    preise.update({'spur-bau': 2, 'spur-ohne': 7})
    b = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01')
    assert b['ohne_auftrag']['anzahl'] == b['ohne_auftrag']['pruefungen'] == 1
    assert b['ohne_auftrag']['listenpreis_usd'] == 7
    a = b['ausgangswert']
    assert a['auftraege'] == 1 and a['listenpreis_summe_usd'] == a['listenpreis_median_bekannter_anteil_usd'] == 2
    assert a['ohne_sitzungs_paket'] == 1 and a['anteil_ohne_preis'] == 0
    assert b['fenster']['bis_exklusive'] == '2026-12-02T00:00:00+00:00'
    assert 'ohne Auftrag' in run('41', json_ausgabe=False)
    assert run('--juengste', '1')['auftraege'][0]['nr'] == 41
    for args in (['--juengste', '0'], ['41', '--juengste', '1'], ['--von', '2026-12-01'],
                 ['--ausgangswert'], ['--ausgangswert', '--von', '2026-12-02', '--bis', '2026-12-01']):
        with pytest.raises(SystemExit) as exc:
            az.main(args)
        assert exc.value.code == 2

