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
    return dict(number=number, headRefName=f'ticket/{nr}-beispiel', mergedAt=stamp(merge))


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

