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
    assert 'mindestens 5,0 Prozentpunkte' in s and 'mindestens unter 0,1 Prozentpunkte' in s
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
    assert a['listenpreis_median_usd'] == 4 and a['listenpreis_summe_usd'] == 8
    assert a['auftraege_mit_unvollstaendigem_preis'] == 3
    assert a['auftraege_ganz_ohne_preis'] == 1
    assert a['median_nacharbeit'] == 1 and a['nacharbeit_unbekannt'] == 2
    s = run('--ausgangswert', '--von', '2026-12-01', '--bis', '2026-12-01', json_ausgabe=False)
    assert 'Median Listenpreis: mindestens 4,00 Dollar' in s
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
            return ([pr(nr, 100 if nr == 42 else 90, nr), pr(nr, -100, nr+100)]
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
    assert graph == [0, 1, 2]
    assert all(len(t['prs']) == 2 for t in ts)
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
    # Erst berechenbar, dann ein fallender Stand: bekannter Anteil bleibt Mindestwert.
    a['metadata']['kontingent_start'] = stand(0,0)
    h.append(huelle('b', 20, 10, kontingent_start=stand(5,20)))
    h[-1]['output'] = json.dumps(dict(run_status='ok', duration_s=10, kontingent_ende=stand(8,30)))
    preise['spur-b'] = 1
    assert 'mindestens' in run('41', json_ausgabe=False) and 'Rest ungewiss' in run('41', json_ausgabe=False)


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
    assert a['auftraege'] == 1 and a['listenpreis_summe_usd'] == a['listenpreis_median_usd'] == 2
    assert a['ohne_sitzungs_paket'] == 1 and a['anteil_ohne_preis'] == 0
    assert b['fenster']['bis_exklusive'] == '2026-12-02T00:00:00+00:00'
    assert 'ohne Auftrag' in run('41', json_ausgabe=False)
    assert run('--juengste', '1')['auftraege'][0]['nr'] == 41
    for args in (['--juengste', '0'], ['41', '--juengste', '1'], ['--von', '2026-12-01'],
                 ['--ausgangswert'], ['--ausgangswert', '--von', '2026-12-02', '--bis', '2026-12-01']):
        with pytest.raises(SystemExit) as exc:
            az.main(args)
        assert exc.value.code == 2

