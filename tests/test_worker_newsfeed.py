"""W7-E2: Beispiele 4-10, ohne Netz; Sammel-Aufrufe als Attrappen.
Beispiel 9 richtet zusaetzlich einen echten temporaeren Git-Arbeitsbaum ein.

Atom-Form: plan/_runtime/W7_E1_roh/anthropics_claude_code.raw, E1 2026-11-14.
GitHub-Formen: gh repo list --help, REST commits/issues (echter Smoke im Bau).
"""
from datetime import datetime, timedelta, timezone
import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from _ort_hilfe import PROBE_LAUFWERK  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 9 startet einen echten git-Kindprozess in einem temporaeren Arbeitsbaum; geprueft wird gerade der echte Git-Aufruf",
    zustaendig="Ticket #1902 W7-E2",
)

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('worker_newsfeed', ROOT / 'scripts/worker_newsfeed.py')
n = importlib.util.module_from_spec(spec)
spec.loader.exec_module(n)
JETZT = datetime(2026, 11, 15, tzinfo=timezone.utc)
ATOM = b'''<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><id>test</id><title>Release notes</title>
<updated>2026-11-13T20:39:41Z</updated><entry><id>release</id>
<updated>2026-11-13T20:40:01Z</updated><title>v2.1.325</title>
<link rel="alternate" href="https://example.org/release"/>
<summary type="html">A &amp; B</summary></entry></feed>'''
RSS = b'''<rss version="2.0"><channel><title>News</title><link>https://example.org</link>
<description>News</description><item><title>Neu</title><link>https://example.org/rss</link>
<pubDate>Fri, 13 Nov 2026 20:40:01 GMT</pubDate><description>Hallo</description>
</item></channel></rss>'''


@pytest.fixture(autouse=True)
def kein_echtes_io(monkeypatch):
    def nein(*a, **kw):
        raise AssertionError('echte Netz-/Prozessgrenze im Test')
    monkeypatch.setattr(n.requests, 'get', nein)
    monkeypatch.setattr(n.subprocess, 'run', nein)


def konfig():
    return n.lesen(ROOT / 'tests/fixtures/worker/newsfeed.repos.json')


def quellen(*namen):
    return {'mindestabstand_host_s': {}, 'quellen': [
        {'id': name, 'url': 'https://example.org/' + name, 'art': 'feed'} for name in namen]}


def lauf(monkeypatch, qs=None, berichte=None, begriffe=None, geaendert=None, pruefen=False, fenster_stunden=None):
    monkeypatch.setattr(n, 'repo_aktivitaet', lambda *a: None)
    monkeypatch.setattr(n, 'ideen_tickets', lambda *a: None)
    return n.lauf(konfig(), quellen('eins') if qs is None else qs,
                  [] if berichte is None else berichte, [] if begriffe is None else begriffe,
                  [], set() if geaendert is None else geaendert, pruefen, JETZT, fenster_stunden)


def http_antwort(inhalt, status=200, location=None):
    def raise_status():
        if status >= 400:
            raise requests.HTTPError('HTTP %s' % status)
    return SimpleNamespace(content=inhalt, is_redirect=location is not None,
                           headers={'Location': location}, raise_for_status=raise_status,
                           close=lambda: None)


def repos_fake(monkeypatch, commits=2, issues=0):
    aufrufe = []
    def fake(argv, **kw):
        aufrufe.append(argv)
        assert kw['cwd'] == n.ROOT
        if argv[:3] == ['gh', 'repo', 'list']:
            return SimpleNamespace(returncode=0, stderr='', stdout=json.dumps([
                {'nameWithOwner': 'a/aktiv', 'isEmpty': False,
                 'pushedAt': (JETZT - timedelta(days=10)).isoformat()},
                {'nameWithOwner': 'a/alt', 'isEmpty': False,
                 'pushedAt': (JETZT - timedelta(days=20)).isoformat()},
                {'nameWithOwner': 'a/leer', 'isEmpty': True, 'pushedAt': None},
                {'nameWithOwner': 'a/verboten', 'isEmpty': False, 'pushedAt': JETZT.isoformat()}]))
        assert argv[:4] == ['gh', 'api', '--method', 'GET']
        if '/sub_issues?' in argv[4]:   # E6c: Ideen-Tickets, hier leer (eigene Tests unten)
            return SimpleNamespace(returncode=0, stderr='', stdout='[]')
        if 'verboten' in argv[4]:
            return SimpleNamespace(returncode=1, stderr='HTTP 403', stdout='')
        assert 'alt' not in argv[4] and 'leer' not in argv[4]
        page = int(parse_qs(urlsplit(argv[4]).query)['page'][0])
        if '/commits?' in argv[4]:
            alle = [{'commit': {'message': 'fix runtime %d\nBody' % i,
                               'committer': {'date': '2026-11-14T12:00:00Z'}}} for i in range(commits)]
        else:
            alle = [{'number': i, 'title': 'issue %d' % i, 'state': 'open',
                     'updated_at': '2026-11-14T12:00:00Z'} for i in range(issues)]
        daten = alle[(page-1)*n.API_SEITE:page*n.API_SEITE]
        return SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(daten))
    monkeypatch.setattr(n.subprocess, 'run', fake)
    return aufrufe


def test_5_2801_commits_verdichten_zaehlen(monkeypatch):
    repos_fake(monkeypatch, commits=2801, issues=45)
    k = konfig()
    k['konten'] = ['a']
    b = {'repos': [], 'fehler': []}
    n.repo_aktivitaet(k, JETZT, b)
    r = b['repos'][0]
    assert len(r['commit_titel']) == 60
    assert r['commits_gesamt'] == 2801 and r['commits_nicht_gelesen'] == 2741
    assert r['haeufigkeit']['runtime'] == 2801
    assert len(r['issues_prs']) == 40 and r['issues_nicht_gelesen'] == 5
    assert '2741 Commit-Titel nicht gelesen' in r['hinweis']


def test_6_quellen_umbenannt_ph_aufgenommen_reddit_entfernt_ohne_feste_hn_suche():
    q = n.lesen(ROOT / 'tests/fixtures/worker/newsfeed.quellen.json')
    n.pruefe_konfig(konfig(), q)
    ids = {e['id'] for e in q['quellen']}
    assert {'anomalyco/opencode', 'aaif-goose/goose', 'OpenHands/OpenHands',
            'earendil-works/pi', 'a2aproject/A2A'} <= ids
    alte_namen = {'sst/opencode', 'block/goose', 'All-Hands-AI/OpenHands',
                  'badlogic/pi-mono', 'google/A2A'}
    assert not alte_namen & ids
    quellen_text = json.dumps(q['quellen']).casefold()
    assert all(alt.casefold() not in quellen_text for alt in alte_namen)
    # Vollstaendiger Release-Kreis statt blosser Teilmengenpruefung:
    # auch alte Namen unter neuer ID oder zusaetzliche Alt-Repos fallen auf.
    release_repos = {
        'anthropics/claude-code', 'openai/codex', 'anomalyco/opencode',
        'aaif-goose/goose', 'OpenHands/OpenHands', 'google-gemini/gemini-cli',
        'earendil-works/pi', 'agentclientprotocol/agent-client-protocol',
        'modelcontextprotocol/modelcontextprotocol', 'a2aproject/A2A'}
    releases = [e for e in q['quellen'] if urlsplit(e['url']).hostname == 'github.com']
    assert {e['id'] for e in releases} == release_repos
    assert len(releases) == len(release_repos)
    assert all(e['url'] == 'https://github.com/' + e['id'] + '/releases.atom'
               for e in releases)
    feeds = {e['url'] for e in q['quellen']
             if urlsplit(e['url']).hostname in n.NUR_FEED_HOSTS}
    # #2585 E2: Reddit hat die RSS-Feeds abgeschaltet; nur Product Hunt bleibt.
    assert feeds == {
        'https://www.producthunt.com/feed',
        'https://www.producthunt.com/feed?category=artificial-intelligence'}
    assert not any('reddit' in e['url'].casefold() for e in q['quellen'])
    assert not any('reddit' in host for host in q['mindestabstand_host_s'])
    assert not any('reddit' in host for host in n.NUR_FEED_HOSTS)
    for beleg in ('2026-11-19', '2026-11-13', 'abgeschaltet', 'HTTP 404', 'techrepublic.com'):
        assert beleg in q['hinweis']
    assert all(q['mindestabstand_host_s'][urlsplit(u).hostname] == n.REDDIT_ABSTAND == 70
               for u in feeds)
    bericht = (ROOT / 'tests/fixtures/worker/newsfeed.quellen_bericht.md').read_text(encoding='utf-8')
    urteil = next(zeile for zeile in bericht.splitlines() if zeile.startswith('| Reddit / Product Hunt |'))
    for beleg in ('aufgenommen auf Hans-Entscheid 2026-11-15', 'Bedingungslage:',
                  'issuecomment-6896817380', 'Product-Hunt-ToS nicht lesbar', 'keine Nutzungserlaubnis',
                  'Reddit: entfernt am 2026-11-19', '2026-11-13', 'techrepublic.com'):
        assert beleg in urteil
    hn = [e for e in q['quellen'] if e['art'] == 'hn']
    assert len(hn) == 1 and not urlsplit(hn[0]['url']).query
    assert q['mindestabstand_host_s']['www.producthunt.com'] == 70


def pruefe_quellenbelege(q, bericht):
    """Beispiel 6: Einzelbilanz und datierte URL-genaue Feed-Nachweise."""
    anbieter = {
        'Google', 'OpenAI', 'Runway', 'Luma', 'Pika', 'Kling', 'Seedance',
        'Black Forest Labs', 'MiniMax', 'Higgsfield', 'fal.ai', 'Replicate',
        'Midjourney-Wrapper', 'Fable', 'Agent One', 'Artlist Studio',
        'Utopai Studios', 'Uisato Studio', 'Sequencer.media', 'Morphic',
    }
    bilanz = {}
    anbieter_abschnitt = bericht.split('## Nachbesserung Runde 2', 1)[0]
    for zeile in anbieter_abschnitt.splitlines():
        if zeile.startswith('| '):
            zellen = [z.strip() for z in zeile.strip('|').split('|')]
            if zellen[0] in anbieter:
                assert zellen[0] not in bilanz, 'Doppelte Anbieterbilanz'
                bilanz[zellen[0]] = zellen[1]
    assert set(bilanz) == anbieter, 'Anbieterbilanz unvollstaendig'
    for name, befund in bilanz.items():
        assert ('kein Feed gefunden' in befund or re.search(
            r'abgerufen am \d{4}-\d{2}-\d{2}, .*Status HTTP 200 / '
            r'(?:RSS|Atom) gültig, \d+ Einträge', befund)), name

    nachweise = {}
    for zeile in bericht.splitlines():
        treffer = re.fullmatch(
            r'\| (https://\S+) \| (\d{4}-\d{2}-\d{2}) \| HTTP 200 \| '
            r'(RSS|Atom) gültig \| (\d+) \|', zeile)
        if treffer:
            url, datum, art, anzahl = treffer.groups()
            datetime.strptime(datum, '%Y-%m-%d')
            assert url not in nachweise, 'Doppelter Feed-Nachweis: ' + url
            nachweise[url] = (datum, art, int(anzahl))
    feeds = {e['url'] for e in q['quellen'] if e['art'] == 'feed'}
    assert set(nachweise) == feeds, 'Feed-URL ohne Nachweis oder veralteter Nachweis'


def test_6_anbieterbilanz_und_alle_feed_urls_belegt():
    q = n.lesen(ROOT / 'tests/fixtures/worker/newsfeed.quellen.json')
    bericht = (ROOT / 'tests/fixtures/worker/newsfeed.quellen_bericht.md').read_text(encoding='utf-8')
    pruefe_quellenbelege(q, bericht)


@pytest.mark.parametrize('mutation', ['anbieter_fehlt', 'anbieter_ohne_befund',
                                    'feed_unbelegt', 'nachweis_fehlt',
                                    'nachweis_fehlerstatus'])
def test_6_nachweis_luecken_werden_erkannt(mutation):
    q = n.lesen(ROOT / 'tests/fixtures/worker/newsfeed.quellen.json')
    bericht = (ROOT / 'tests/fixtures/worker/newsfeed.quellen_bericht.md').read_text(encoding='utf-8')
    if mutation == 'anbieter_fehlt':
        bericht = '\n'.join(z for z in bericht.splitlines() if not z.startswith('| Runway |'))
    elif mutation == 'anbieter_ohne_befund':
        bericht = '\n'.join('| Runway | offen |' if z.startswith('| Runway |') else z
                            for z in bericht.splitlines())
    elif mutation == 'feed_unbelegt':
        q['quellen'].append({'id': 'Unbelegt', 'art': 'feed',
                             'url': 'https://example.org/neuer-feed'})
    elif mutation == 'nachweis_fehlt':
        bericht = '\n'.join(z for z in bericht.splitlines()
                            if not z.startswith('| https://blog.google/rss/ |'))
    elif mutation == 'nachweis_fehlerstatus':
        bericht = bericht.replace('| https://blog.google/rss/ | 2026-11-15 | HTTP 200 |',
                                  '| https://blog.google/rss/ | 2026-11-15 | HTTP 503 |')
    with pytest.raises(AssertionError):
        pruefe_quellenbelege(q, bericht)


@pytest.mark.parametrize('status', [429, 503])
def test_6_mindestabstand_gilt_auch_retry_redirect(monkeypatch, status):
    uhr = [0.0]
    pausen = []
    monkeypatch.setattr(n.time, 'monotonic', lambda: uhr[0])
    def sleep(s):
        pausen.append(s)
        uhr[0] += s
    monkeypatch.setattr(n.time, 'sleep', sleep)
    antworten = [http_antwort(b'', status), http_antwort(ATOM), http_antwort(ATOM)]
    monkeypatch.setattr(n.requests, 'get', lambda *a, **kw: antworten.pop(0))
    h = n.Http({'example.org': 70})
    assert h.get('https://example.org/eins') == ATOM
    assert h.get('https://example.org/zwei') == ATOM
    assert pausen == [70, 70]


def test_6_zwei_feeds_hostabstand_retry_und_keine_seiten_scrapes(monkeypatch):
    q = n.lesen(ROOT / 'tests/fixtures/worker/newsfeed.quellen.json')
    q['quellen'] = [e for e in q['quellen']
                    if urlsplit(e['url']).hostname in n.NUR_FEED_HOSTS]
    uhr = [0.0]
    aufrufe = []
    monkeypatch.setattr(n.time, 'monotonic', lambda: uhr[0])
    monkeypatch.setattr(n.time, 'sleep', lambda s: uhr.__setitem__(0, uhr[0] + s))

    def get(url, **kw):
        assert url in {e['url'] for e in q['quellen']}  # Nur Feed-GET, keine Artikel.
        assert kw['headers']['User-Agent'] == 'KS-worker-newsfeed/1.0 (RSS reader)'
        assert kw['allow_redirects'] is False
        aufrufe.append((url, uhr[0]))
        # Erste Quelle bleibt nach genau einer Wiederholung ausgefallen.
        return http_antwort(b'', 429) if url == q['quellen'][0]['url'] else http_antwort(ATOM)

    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch, q)
    assert len(aufrufe) == 3
    assert [t for _, t in aufrufe] == [0, 70, 140]
    for host in ('www.producthunt.com',):
        zeiten = [t for url, t in aufrufe if urlsplit(url).hostname == host]
        assert all(neu - alt >= 70 for alt, neu in zip(zeiten, zeiten[1:]))
    assert len(b['kandidaten']) == 1
    assert all(e['bild'] is None for e in b['kandidaten'])
    assert len(b['fehler']) == 1 and '429' in b['fehler'][0]['grund']
    assert b['fehler'][0]['quelle'] == q['quellen'][0]['id']
    assert [e['gelesen'] for e in b['quellen']] == [0, 1]


@pytest.mark.parametrize('abstand', [None, 0, 69])
def test_6_plattform_ohne_mindestabstand_abgelehnt(abstand):
    q = n.lesen(ROOT / 'tests/fixtures/worker/newsfeed.quellen.json')
    if abstand is None:
        del q['mindestabstand_host_s']['www.producthunt.com']
    else:
        q['mindestabstand_host_s']['www.producthunt.com'] = abstand
    with pytest.raises(ValueError, match='mindestens 70 s'):
        n.pruefe_konfig(konfig(), q)


def merkmal(tage, urls, begriffe):
    return {'created_at': (JETZT - timedelta(days=tage)).isoformat(),
            'body': '<!-- worker-newsfeed: ' + json.dumps({
                'stand': (JETZT - timedelta(days=tage)).isoformat(), 'urls': urls,
                'suchbegriffe': begriffe}) + ' -->'}


def test_8_gedaechtnis_url_und_bekannter_begriff(monkeypatch):
    monkeypatch.setattr(n.Http, 'get', lambda *a: ATOM)
    berichte = [merkmal(1, ['https://example.org/release'], ['Runtime'])]
    b = lauf(monkeypatch, berichte=berichte, begriffe=['runtime'])
    assert b['kandidaten'] == [] and b['suchbegriffe'][0]['bekannt']
    b = lauf(monkeypatch, berichte=berichte, geaendert={'https://example.org/release'})
    assert len(b['kandidaten']) == 1 and b['kandidaten'][0]['substanziell_geaendert']


def test_f3_hn_treffer_mit_gemeldeter_adresse_wird_uebersprungen(monkeypatch):
    # #2759 F3 Beispiel 7(a): Hacker News laeuft durch denselben Bekannt-Zweig wie die Feeds.
    def get(self, url, ursprung=None):
        if url == 'https://example.org/hn':
            return b'<html></html>'
        return json.dumps({'nbHits': 1, 'hits': [{'title': 'Beispiel',
                          'url': 'https://example.org/gemeldet',
                          'created_at': '2026-11-14T00:00:00Z'}]}).encode()
    monkeypatch.setattr(n.Http, 'get', get)
    q = {'mindestabstand_host_s': {}, 'quellen': [
        {'id': 'HN', 'art': 'hn', 'url': 'https://hn.algolia.com/api/v1/search_by_date'}]}
    berichte = [merkmal(1, ['https://example.org/gemeldet'], [])]
    b = lauf(monkeypatch, q, berichte=berichte, begriffe=['Suchwort'])
    assert b['kandidaten'] == []
    assert b['quellen'][0]['bekannt'] == 1


def test_8_sieben_berichte_vierzehn_tage(monkeypatch):
    berichte = [merkmal(i, ['https://example.org/%d' % i], ['Wort%d' % i]) for i in range(1, 17)]
    b = lauf(monkeypatch, quellen(), berichte=berichte)
    assert len(b['gedaechtnis']['urls']) == 7
    assert len(b['gedaechtnis']['suchbegriffe']) == 14
    assert 'wort15' not in b['gedaechtnis']['suchbegriffe']


def test_fenster_erster_lauf_und_obergrenze(monkeypatch):
    b = lauf(monkeypatch, quellen())
    assert n.zeit(b['fenster_seit']) == JETZT - timedelta(days=7)
    b = lauf(monkeypatch, quellen(), berichte=[merkmal(20, [], [])])
    assert b['fenster_begrenzt'] and n.zeit(b['fenster_seit']) == JETZT - timedelta(days=14)


def test_10_leere_suchliste_keine_hn_suche(monkeypatch):
    q = {'mindestabstand_host_s': {}, 'quellen': [
        {'id': 'HN', 'art': 'hn', 'url': 'https://hn.algolia.com/api/v1/search_by_date'}]}
    b = lauf(monkeypatch, q, begriffe=n.suchbegriffe({'suchliste': []}))
    assert b['kandidaten'] == [] and b['fehler'] == []


def test_10_hn_nur_uebergebene_suchbegriffe_limits_laut(monkeypatch):
    urls = []
    def get(self, url, ursprung=None):
        if url == 'https://example.org/hn':
            return b'<html></html>'
        urls.append(url)
        return json.dumps({'nbHits': 25, 'hits': [{'title': 'Beispiel', 'url': 'https://example.org/hn',
                          'created_at': '2026-11-14T00:00:00Z'}]}).encode()
    monkeypatch.setattr(n.Http, 'get', get)
    q = {'mindestabstand_host_s': {}, 'quellen': [
        {'id': 'HN', 'art': 'hn', 'url': 'https://hn.algolia.com/api/v1/search_by_date'}]}
    # #2759 E2: Deckel HN_ABRUFE = 20 (vorher 10); 22 Begriffe -> 20 Abrufe, 2 laut nicht gelesen.
    b = lauf(monkeypatch, q, begriffe=['Suchwort %d' % i for i in range(22)])
    assert len(urls) == 20
    assert [parse_qs(urlsplit(u).query)['query'][0] for u in urls] == ['Suchwort %d' % i for i in range(20)]
    assert b['quellen'][0]['suchbegriffe_nicht_gelesen'] == 2
    assert b['quellen'][0]['nicht_gelesen'] == 480


def test_beispiel_2_hn_sucht_alle_20_begriffe_ohne_deckel(monkeypatch):
    urls = []
    def get(self, url, ursprung=None):
        if url == 'https://example.org/hn':
            return b'<html></html>'
        urls.append(url)
        return json.dumps({'nbHits': 1, 'hits': [{'title': 'Beispiel', 'url': 'https://example.org/hn',
                          'created_at': '2026-11-14T00:00:00Z'}]}).encode()
    monkeypatch.setattr(n.Http, 'get', get)
    q = {'mindestabstand_host_s': {}, 'quellen': [
        {'id': 'HN', 'art': 'hn', 'url': 'https://hn.algolia.com/api/v1/search_by_date'}]}
    b = lauf(monkeypatch, q, begriffe=['Suchwort %d' % i for i in range(20)])
    assert n.HN_ABRUFE == 20
    assert len(urls) == 20
    assert b['quellen'][0]['suchbegriffe_nicht_gelesen'] == 0
    import worker_start as ws
    assert not any(e['grund'] == 'Deckel erreicht' for e in ws.eingeschraenkt_aus_fehler(b))


@pytest.mark.parametrize('wort', [None, 42, True, [], {}, 'https://beispiel.org', PROBE_LAUFWERK + '/datei', '#1902', 'token', 'a'*81, 'datei.py'])
def test_suchliste_ungueltig(wort):
    with pytest.raises(ValueError):
        n.suchbegriffe({'suchliste': [{'suchbegriff': wort}]})


@pytest.mark.parametrize('inhalt', [ATOM, RSS])
def test_feed_fixture_atom_und_rss(monkeypatch, inhalt):
    monkeypatch.setattr(n.Http, 'get', lambda *a: inhalt)
    b = lauf(monkeypatch)
    c = b['kandidaten'][0]
    assert set(c) == {'id', 'titel', 'url', 'datum', 'quelle', 'auszug', 'bild', 'substanziell_geaendert'}
    assert c['bild'] is None and len(c['auszug']) <= 600 and not b['fehler']


@pytest.mark.parametrize('quelle', ['Product Hunt', 'Product Hunt AI'])
def test_producthunt_doppelte_kennung_regression(monkeypatch, quelle):
    inhalt = (ROOT / 'tests/fixtures/worker_newsfeed_producthunt_doppelt.atom').read_bytes()
    monkeypatch.setattr(n.Http, 'get', lambda *a: inhalt)
    monkeypatch.setattr(n, 'repo_aktivitaet', lambda *a: None)
    monkeypatch.setattr(n, 'ideen_tickets', lambda *a: None)
    q = {'id': quelle, 'url': 'https://www.producthunt.com/feed', 'art': 'feed'}
    b = n.lauf(konfig(), {'mindestabstand_host_s': {'www.producthunt.com': 70}, 'quellen': [q]},
               [], [], [], set(), False, datetime(2026, 11, 18, tzinfo=timezone.utc))
    assert len(b['kandidaten']) == 1
    assert b['kandidaten'][0]['titel'] == 'GPT-6.2 Astra'
    assert b['kandidaten'][0]['url'] == 'https://www.producthunt.com/products/openai'
    assert b['quellen'][0]['gelesen'] == 2
    assert b['quellen'][0]['kandidaten'] == 1
    assert b['quellen'][0]['doppelt'] == 1
    assert b['fehler'] == [{'quelle': quelle, 'grund': 'doppelt',
                            'auswirkung': '1 Kandidaten verworfen'}]
    # A second collection into the same result must not reassign an existing ID.
    n.kandidaten(q, n.Http({}), [], JETZT, datetime(2026, 11, 18, tzinfo=timezone.utc),
                 set(), set(), b)
    assert len(b['kandidaten']) == 1
    assert b['quellen'][1]['doppelt'] == 2
    assert b['fehler'][-1]['auswirkung'] == '2 Kandidaten verworfen'


def test_datumsbeleg_und_kandidatencut_laut(monkeypatch):
    daten = [{'titel': str(i), 'url': 'https://example.org/%d' % i,
              'datum': JETZT - timedelta(days=1), 'auszug': 'a'*701} for i in range(25)]
    daten += [{'titel': 'ohne', 'url': 'https://example.org/ohne', 'datum': None, 'auszug': ''},
              {'titel': 'alt', 'url': 'https://example.org/alt', 'datum': JETZT-timedelta(days=20), 'auszug': ''}]
    monkeypatch.setattr(n.Http, 'get', lambda *a: b'attrappe')
    monkeypatch.setattr(n, 'feed_daten', lambda *a: (daten, len(daten)))
    b = lauf(monkeypatch)
    s = b['quellen'][0]
    assert len(b['kandidaten']) == 20 and s['nicht_gelesen'] == 5
    assert s['ohne_datum'] == 1 and s['ausserhalb'] == 1
    assert s['auszug_zeichen_nicht_gelesen'] == 20*101


def test_kaputtes_xml_ist_keine_gepruefte_quelle(monkeypatch):
    monkeypatch.setattr(n.Http, 'get', lambda *a: b'<html>Kein Feed</html>')
    b = lauf(monkeypatch)
    assert not b['kandidaten'] and b['fehler'][0]['quelle'] == 'eins'


def test_git_grep_wort_als_daten_keine_option(monkeypatch):
    def run(argv, **kw):
        assert argv == ['git', 'grep', '-F', '-l', '-e', '--option', '--']
        return SimpleNamespace(returncode=0, stdout='scripts/beispiel.py\n', stderr='')
    monkeypatch.setattr(n.subprocess, 'run', run)
    monkeypatch.setattr(n, 'repo_aktivitaet', lambda *a: None)
    monkeypatch.setattr(n, 'ideen_tickets', lambda *a: None)
    b = n.lauf(konfig(), quellen(), [], [], ['--option'], set(), False, JETZT)
    assert b['grep'] == [{'stichwort': '--option', 'dateien': ['scripts/beispiel.py'],
                          'dateien_nicht_gelesen': 0}]


def test_redirects_bleiben_get_mit_hostabstand(monkeypatch):
    aufrufe = []
    def get(url, **kw):
        aufrufe.append(url)
        if len(aufrufe) == 1:
            return http_antwort(b'', 302, 'https://zweiter.example/feed')
        return http_antwort(RSS)
    monkeypatch.setattr(n.requests, 'get', get)
    assert n.Http({}).get('https://erster.example/feed') == RSS
    assert len(aufrufe) == 2


def test_haupt_repo_remote_dateien_ohne_inhalte(monkeypatch):
    calls = []
    def gh(*args):
        calls.append(args)
        assert args[:3] == ('api', '--method', 'GET')
        if '/git/commits/' in args[3]:
            return {'tree': {'sha': 'basis'}}
        baum = [
            {'type': 'blob', 'path': f'{_REL_VORHABEN}/bau-system/1839-sys-worker-01/BAUPLAN_geaendert.md', 'sha': 'alt'},
            {'type': 'blob', 'path': 'regeln/bestehend.md', 'sha': 'alt'}]
        if 'neu?' in args[3]:
            baum[0]['sha'] = 'neu'
            baum[1]['sha'] = 'neu'  # bestehende geaenderte Regeln nicht als NEU ausgeben
            baum.extend([{'type': 'blob', 'path': 'regeln/neu.md', 'sha': 'x'},
                         {'type': 'blob', 'path': f'{_REL_VORHABEN}/bau-system/1839-sys-worker-01/BAUPLAN_neu.md', 'sha': 'v'},
                         {'type': 'blob', 'path': f'{_REL_VORHABEN}/bauplaene/BAUPLAN_alt.md', 'sha': 'y'},  # Altform: nicht gemeldet
                         {'type': 'blob', 'path': 'anderes.md', 'sha': 'z'}])
        return {'tree': baum, 'truncated': False}
    monkeypatch.setattr(n, 'gh', gh)
    commits = [{'commit': {'tree': {'sha': 'neu'}}, 'parents': [{'sha': 'vorher'}]}]
    assert n.haupt_dateien(commits, 'a/b') == [
        {'status': 'M', 'pfad': f'{_REL_VORHABEN}/bau-system/1839-sys-worker-01/BAUPLAN_geaendert.md'},
        {'status': 'A', 'pfad': f'{_REL_VORHABEN}/bau-system/1839-sys-worker-01/BAUPLAN_neu.md'},
        {'status': 'A', 'pfad': 'regeln/neu.md'}]
    assert len(calls) == 3


@pytest.mark.parametrize('seite, erwartet', [
    (b'<meta property="og:image" content="https://cdn.example/bild.png">',
     'https://cdn.example/bild.png'),
    (b'<META content="../bild.png?a=1&amp;b=2" PROPERTY="og:image">',
     'https://example.org/bild.png?a=1&b=2'),
    (b'<meta property="og:image" content="//cdn.example/bild.png">',
     'https://cdn.example/bild.png'),
    (b'<script>"<meta property=og:image content=/falsch.png>"</script>', None),
    (b'<meta name="twitter:image" content="/kein-og.png">', None),
    (b'<html>Kein Bild</html>', None),
])
def test_artikel_og_image_nur_metadaten_get_kein_bild_download(monkeypatch, seite, erwartet):
    aufrufe = []
    def get(url, **kw):
        aufrufe.append(url)
        return http_antwort(ATOM if url.endswith('/eins') else seite)
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch)
    assert b['kandidaten'][0]['bild'] == erwartet
    assert aufrufe == ['https://example.org/eins', 'https://example.org/release']
    assert not b['fehler']


@pytest.mark.parametrize('bild', ['http://cdn.example/b.png', 'javascript:alert(1)',
                                 'data:image/png;base64,abc', 'https://user:pass@cdn.example/b.png'])
def test_artikel_unsichere_bild_url_teilbefund(monkeypatch, bild):
    def get(url, **kw):
        return http_antwort(ATOM if url.endswith('/eins') else
                            ('<meta property="og:image" content="%s">' % bild).encode())
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch)
    assert len(b['kandidaten']) == 1 and b['kandidaten'][0]['bild'] is None
    assert len(b['fehler']) == 1
    assert b['fehler'][0]['quelle'] == 'https://example.org/release'
    assert 'ungueltige og:image-URL' in b['fehler'][0]['grund']


def test_artikel_ausfall_behaelt_kandidaten_und_weitere_quellen(monkeypatch):
    aufrufe = []
    def get(url, **kw):
        aufrufe.append(url)
        if url.endswith('/release'):
            return http_antwort(b'', 503)
        return http_antwort(ATOM)
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch, quellen('eins', 'zwei'))
    assert len(b['kandidaten']) == 2 and all(e['bild'] is None for e in b['kandidaten'])
    assert len(b['fehler']) == 2
    assert aufrufe.count('https://example.org/release') == 4  # je Kandidat GET + Retry


@pytest.mark.parametrize('ziel', [
    'https://127.0.0.1/admin', 'https://[::1]/admin',
    'https://10.0.0.1/admin', 'https://169.254.169.254/latest',
    'https://intern.local/admin', 'https://fremd.example/artikel',
    'https://example.org:8443/admin', 'https://user:pass@example.org/admin',
    'https://example.org.fremd.example/admin',
])
def test_feed_artikel_darf_keinen_neuen_ursprung_abrufen(monkeypatch, ziel):
    aufrufe = []
    def get(url, **kw):
        aufrufe.append(url)
        return http_antwort(ATOM.replace(b'https://example.org/release', ziel.encode()))
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch)
    assert aufrufe == ['https://example.org/eins']
    assert len(b['kandidaten']) == 1 and b['kandidaten'][0]['bild'] is None
    assert len(b['fehler']) == 1 and 'Quellen-Ursprungs' in b['fehler'][0]['grund']


@pytest.mark.parametrize('ziel', ['https://127.0.0.1/admin', 'https://[::1]/admin',
                                 'https://intern.local/admin', '//fremd.example/admin',
                                 'https://example.org:8443/admin'])
def test_artikel_redirect_kann_ursprungssperre_nicht_umgehen(monkeypatch, ziel):
    aufrufe = []
    def get(url, **kw):
        aufrufe.append(url)
        if url.endswith('/eins'):
            return http_antwort(ATOM)
        assert url == 'https://example.org/release'
        return http_antwort(b'', 302, ziel)
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch)
    assert aufrufe == ['https://example.org/eins'] + ['https://example.org/release'] * 2
    assert len(b['kandidaten']) == 1 and b['kandidaten'][0]['bild'] is None
    assert len(b['fehler']) == 1 and 'Quellen-Ursprungs' in b['fehler'][0]['grund']


def test_artikel_redirect_am_selben_ursprung_erlaubt(monkeypatch):
    aufrufe = []
    def get(url, **kw):
        aufrufe.append(url)
        if url.endswith('/eins'):
            return http_antwort(ATOM)
        if url.endswith('/release'):
            return http_antwort(b'', 302, '/neu')
        assert url == 'https://example.org/neu'
        return http_antwort(b'<meta property="og:image" content="/bild.png">')
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch)
    assert len(aufrufe) == 3 and not b['fehler']
    assert b['kandidaten'][0]['bild'] == 'https://example.org/bild.png'


def test_haupt_repo_abgeschnittener_baum_ist_fehler(monkeypatch):
    monkeypatch.setattr(n, 'gh', lambda *a: {'tree': [], 'truncated': True})
    with pytest.raises(ValueError, match='abgeschnitten'):
        n.haupt_dateien([{'commit': {'tree': {'sha': 'neu'}}, 'parents': []}], 'a/b')


# ---- #2585 E3: Bild aus dem Feed-Eintrag, Ursprungsregel mit uebergebener Erlaubnisliste ----

def rss_mit(eintrag_xml, link='https://example.org/release'):
    return ('<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/" '
            'xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><title>N</title>'
            '<link>https://example.org</link><description>N</description><item><title>Neu</title>'
            '<link>' + link + '</link><pubDate>Fri, 13 Nov 2026 20:40:01 GMT</pubDate>'
            + eintrag_xml + '</item></channel></rss>').encode()


@pytest.mark.parametrize('xml, erwartet', [
    ('<media:thumbnail url="https://cdn.example/t.png"/>', 'https://cdn.example/t.png'),
    ('<media:content url="https://cdn.example/m.jpg" type="image/jpeg"/>', 'https://cdn.example/m.jpg'),
    ('<media:content url="https://cdn.example/ohne-typ.jpg"/>', 'https://cdn.example/ohne-typ.jpg'),
    ('<media:content url="https://cdn.example/v.mp4" type="video/mp4"/>', None),
    ('<enclosure url="https://cdn.example/e.png" type="image/png" length="1"/>', 'https://cdn.example/e.png'),
    ('<enclosure url="https://cdn.example/a.mp3" type="audio/mpeg" length="1"/>', None),
    ('<description>&lt;p&gt;Text &lt;img src="https://cdn.example/i.png"&gt;&lt;/p&gt;</description>',
     'https://cdn.example/i.png'),
    ('<content:encoded><![CDATA[<p><img alt="x" src="/relativ.png"></p>]]></content:encoded>',
     'https://example.org/relativ.png'),
    ('<media:thumbnail url="http://cdn.example/unsicher.png"/>', None),
    ('<media:thumbnail url="https://user:pw@cdn.example/zugang.png"/>', None),
    ('<description>&lt;img src="http://cdn.example/unsicher.png"&gt;</description>', None),
    ('', None),
])
def test_e3_feed_daten_liest_bild_aus_dem_eintrag(xml, erwartet):
    daten, _ = n.feed_daten(rss_mit(xml))
    assert daten[0]['bild'] == erwartet


def test_e3_feed_bild_vor_artikel_ohne_artikelabruf_und_statistik(monkeypatch):
    aufrufe = []
    def get(url, **kw):
        aufrufe.append(url)
        return http_antwort(rss_mit('<media:thumbnail url="https://cdn.example/t.png"/>'))
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch)
    assert aufrufe == ['https://example.org/eins']  # kein Artikelabruf
    assert b['kandidaten'][0]['bild'] == 'https://cdn.example/t.png'
    s = b['quellen'][0]
    assert s['mit_bild'] == 1 and s['bild_aus_feed'] == 1 and not b['fehler']


def test_e3_ohne_feed_bild_artikel_og_image_zaehlt_mit_bild_nicht_aus_feed(monkeypatch):
    def get(url, **kw):
        return http_antwort(ATOM if url.endswith('/eins')
                            else b'<meta property="og:image" content="https://cdn.example/og.png">')
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch)
    s = b['quellen'][0]
    assert s['mit_bild'] == 1 and s['bild_aus_feed'] == 0
    assert b['kandidaten'][0]['bild'] == 'https://cdn.example/og.png'


def quellenliste(*urls):
    return {'quellen': [{'id': 'q%d' % i, 'art': 'feed', 'url': u} for i, u in enumerate(urls)]}


@pytest.mark.parametrize('ziel, ok', [
    ('https://www.latent.test/p/a', True),      # Host der Quelle
    ('https://latent.test/p/a', True),          # www.-Zwilling der Quelle
    ('https://other.test/p/b', True),           # Host einer anderen konfigurierten Quelle
    ('https://blog.other.test:8443/x', True),   # andere Quelle mit eigenem Port
    ('https://evil.test/p', False),             # Host nur aus Feed-Daten
    ('https://sub.latent.test/p', False),       # Subdomain, keine Wildcard
    ('http://latent.test/p', False),            # kein HTTPS
    ('https://latent.test:8443/p', False),      # fremder Port am erlaubten Host
    ('https://user:pw@latent.test/p', False),   # Zugangsdaten
])
def test_e3_pruefe_artikel_ziel_mit_uebergebener_erlaubnisliste(ziel, ok):
    q = quellenliste('https://www.latent.test/feed', 'https://other.test/feed',
                     'https://blog.other.test:8443/rss')
    erlaubt = n.quellen_ursprunge(q)
    if ok:
        n.pruefe_artikel_ziel(ziel, 'https://www.latent.test/feed', erlaubt)
    else:
        with pytest.raises(ValueError, match='Quellen-Ursprungs'):
            n.pruefe_artikel_ziel(ziel, 'https://www.latent.test/feed', erlaubt)


def test_e3_ohne_erlaubnisliste_nur_quelle_und_www_zwilling():
    n.pruefe_artikel_ziel('https://latent.test/a', 'https://www.latent.test/feed')
    with pytest.raises(ValueError):
        n.pruefe_artikel_ziel('https://other.test/a', 'https://www.latent.test/feed')


LEERER_FEED = b'<rss version="2.0"><channel><title>x</title><link>https://other.test</link></channel></rss>'


def test_e3_hosts_kommen_aus_der_uebergebenen_quellenliste_nicht_aus_der_datei(monkeypatch):
    # Temporaere Quellenliste bestimmt die Hosts: other.test ist nur in ihr erlaubt.
    q = quellenliste('https://www.latent.test/feed', 'https://other.test/feed')
    assert n.quellen_ursprunge(q) == {('www.latent.test', 443), ('other.test', 443)}
    aufrufe = []
    def get(url, **kw):
        aufrufe.append(url)
        if url == 'https://www.latent.test/feed':
            return http_antwort(rss_mit('', link='https://other.test/p/b'))
        if url == 'https://other.test/feed':
            return http_antwort(LEERER_FEED)
        return http_antwort(b'<meta property="og:image" content="https://cdn.example/b.png">')
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch, {'mindestabstand_host_s': {}, 'quellen': q['quellen']})
    assert 'https://other.test/p/b' in aufrufe
    assert b['kandidaten'][0]['bild'] == 'https://cdn.example/b.png'
    # Gegenprobe: ohne die zweite Quelle in der Liste ist derselbe Host gesperrt.
    aufrufe.clear()
    b2 = lauf(monkeypatch, {'mindestabstand_host_s': {}, 'quellen': q['quellen'][:1]})
    assert 'https://other.test/p/b' not in aufrufe
    assert b2['kandidaten'][0]['bild'] is None and 'Quellen-Ursprungs' in b2['fehler'][0]['grund']


def test_e3_redirect_auf_konfigurierte_quelle_erlaubt_fremde_gesperrt(monkeypatch):
    q = quellenliste('https://www.latent.test/feed', 'https://blog.other.test/rss')
    aufrufe = []
    def get(url, **kw):
        aufrufe.append(url)
        if url == 'https://www.latent.test/feed':
            return http_antwort(rss_mit('', link='https://latent.test/p/a'))
        if url == 'https://blog.other.test/rss':
            return http_antwort(LEERER_FEED)
        if url == 'https://latent.test/p/a':
            return http_antwort(b'', 302, 'https://blog.other.test/p/a')   # konfigurierte Quelle
        if url == 'https://blog.other.test/p/a':
            return http_antwort(b'<meta property="og:image" content="https://cdn.example/r.png">')
        raise AssertionError(url)
    monkeypatch.setattr(n.requests, 'get', get)
    b = lauf(monkeypatch, {'mindestabstand_host_s': {}, 'quellen': q['quellen']})
    assert b['kandidaten'][0]['bild'] == 'https://cdn.example/r.png' and not b['fehler']
    aufrufe.clear()
    def get2(url, **kw):
        aufrufe.append(url)
        if url == 'https://www.latent.test/feed':
            return http_antwort(rss_mit('', link='https://latent.test/p/a'))
        if url == 'https://blog.other.test/rss':
            return http_antwort(LEERER_FEED)
        return http_antwort(b'', 302, 'https://evil.test/p')
    monkeypatch.setattr(n.requests, 'get', get2)
    b = lauf(monkeypatch, {'mindestabstand_host_s': {}, 'quellen': q['quellen']})
    assert 'https://evil.test/p' not in aufrufe
    assert b['kandidaten'][0]['bild'] is None and 'Quellen-Ursprungs' in b['fehler'][0]['grund']


# ---- #2585 E6c: Ideen-Tickets (Unter-Tickets des Sammel-Tickets mit Marke `idee`) ----

def _idee(nr, state='open', marken=('idee',), body='Text'):
    return {'number': nr, 'title': 'Idee %d' % nr, 'state': state, 'body': body,
            'labels': [{'name': m} for m in marken]}


def test_e6c_ideen_zwei_seiten_filter_und_kuerzung(monkeypatch):
    seiten = {1: [_idee(i) for i in range(1, n.API_SEITE - 1)] + [_idee(1000, state='closed'),
                                                                   _idee(1001, marken=('anderes',))],
              2: [_idee(2000, body='x' * (n.IDEEN_TEXT_ZEICHEN + 50)), _idee(2001, body=None)]}
    pfade = []

    def gh(*args):
        assert args[:3] == ('api', '--method', 'GET')
        pfade.append(args[3])
        pfad, query = args[3].split('?', 1)
        assert pfad == 'repos/Hans-Henschel/kalter-stern/issues/2618/sub_issues'
        return seiten[int(parse_qs(query)['page'][0])]
    monkeypatch.setattr(n, 'gh', gh)
    b = {'fehler': [], 'ideen': []}
    n.ideen_tickets(konfig(), b)
    assert len(pfade) == 2
    nummern = [i['nummer'] for i in b['ideen']]
    assert nummern == list(range(1, n.API_SEITE - 1)) + [2000, 2001]   # beide Seiten, ohne geschlossen/ohne Marke
    assert set(b['ideen'][0]) == {'nummer', 'titel', 'text'}
    assert len(b['ideen'][-2]['text']) == n.IDEEN_TEXT_ZEICHEN == 600
    assert b['ideen'][-1]['text'] == ''
    assert b['fehler'] == [{'quelle': 'Ideen-Tickets', 'grund': 'Text ueber 600 Zeichen',
                            'auswirkung': '1 Ideen-Texte gekuerzt'}]


def test_e6c_ideen_lesefehler_genau_eine_zeile_lauf_geht_weiter(monkeypatch):
    def gh(*args):
        raise RuntimeError('gh api --method: HTTP 404')
    monkeypatch.setattr(n, 'gh', gh)
    monkeypatch.setattr(n, 'repo_aktivitaet', lambda *a: None)
    b = n.lauf(konfig(), quellen(), [], [], [], set(), False, JETZT)
    assert [f['quelle'] for f in b['fehler']] == ['Ideen-Tickets']
    assert '404' in b['fehler'][0]['grund'] and b['fehler'][0]['auswirkung'] == 'Ideen fehlen in diesem Lauf'
    assert b['ideen'] == [] and 'notion_seiten' not in b


def test_e6c_ideen_lesefehler_grund_einzeilig_auf_200_gekuerzt(monkeypatch):
    def gh(*args):
        raise RuntimeError('gh api: ' + ('x\n' * 300))
    monkeypatch.setattr(n, 'gh', gh)
    b = {'fehler': [], 'ideen': []}
    n.ideen_tickets(konfig(), b)
    grund = b['fehler'][0]['grund']
    assert len(grund) <= n.IDEEN_FEHLER_GRUND_ZEICHEN == 200 and '\n' not in grund


def test_e6c_nur_pruefen_belegt_ideen_leer_ohne_notion_seiten():
    b = n.lauf(konfig(), quellen(), [], [], [], set(), True, JETZT)
    assert b['ideen'] == [] and 'notion_seiten' not in b


def test_e6c_sammel_ticket_steht_in_der_konfig_und_wird_geprueft():
    assert konfig()['ideen_sammel_ticket'] == 2618
    for schlecht in (0, -1, '2618', None, True, 1.5):
        k = konfig()
        k['ideen_sammel_ticket'] = schlecht
        with pytest.raises(ValueError, match='ideen_sammel_ticket'):
            n.pruefe_konfig(k, quellen())


def stunden_bericht(stunden):
    return {'created_at': (JETZT - timedelta(hours=stunden)).isoformat(),
            'body': '<!-- worker-newsfeed: ' + json.dumps({
                'stand': (JETZT - timedelta(hours=stunden)).isoformat(), 'urls': [], 'suchbegriffe': []}) + ' -->'}


@pytest.mark.parametrize('alter,erwartet', [(0, 24), (6, 24), (23.9, 24), (30, 30), (48, 48)])
def test_e8_b6_stufe_1_mindestens_24_stunden(monkeypatch, alter, erwartet):
    b = lauf(monkeypatch, quellen(), berichte=[stunden_bericht(alter)])
    assert n.zeit(b['fenster_seit']) == JETZT - timedelta(hours=erwartet)
    assert not b['fenster_begrenzt']


@pytest.mark.parametrize('stunden', [72, 168, 336, 1])
def test_e8_b6_fenster_stunden_ist_jetzt_minus_n(monkeypatch, stunden):
    b = lauf(monkeypatch, quellen(), berichte=[stunden_bericht(2)], fenster_stunden=stunden)
    assert n.zeit(b['fenster_seit']) == JETZT - timedelta(hours=stunden)


@pytest.mark.parametrize('stunden', [337, 10000, 0, -5])
def test_e8_b6_fenster_stunden_ueber_max_fenster_abgelehnt(monkeypatch, stunden):
    with pytest.raises(ValueError, match='fenster-stunden'):
        lauf(monkeypatch, quellen(), fenster_stunden=stunden)


def test_e8_b9_gedaechtnis_breite_stufen_alle_berichte_der_14_tage(monkeypatch):
    berichte = [merkmal(i, ['https://example.org/%d' % i], []) for i in range(1, 17)]
    b = lauf(monkeypatch, quellen(), berichte=berichte, fenster_stunden=72)
    assert len(b['gedaechtnis']['urls']) == 14                    # Tage 1 bis 14, nicht nur 7
    b = lauf(monkeypatch, quellen(), berichte=berichte)
    assert len(b['gedaechtnis']['urls']) == n.URL_BERICHTE == 7
