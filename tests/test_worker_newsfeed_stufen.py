# W7-Fix2c Nachtrag: Notion-Stufe ausgebaut; ihre Tests sind abgemeldet (Commit-Trailer).
"""W7-E5 examples 25-32: full starter chain, stub adapter, no model/network.

The stub implements the pending #2171 profile contract, including probe before
sending data. This does not certify the still unavailable production profiles.
"""
import copy
import datetime as dt
import json
import re
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import worker_newsfeed as wn
import worker_start as ws
from _worker_ablage import AblageAussen

ROOT = Path(__file__).resolve().parents[1]
NOW = dt.datetime(2026, 11, 15, 12, tzinfo=dt.timezone.utc)
REFERENCE = 'Repo Testprojekt Ticket #1902'
CONTEXT = REFERENCE + ' Geheimkontext niemals ins Web'
# Generated synthetic input, deliberately not a production topic list. Seit #2759 F1 ist die
# Beobachtungsliste nur Anregung; ob ein Begriff einen Listen-Namen traegt, entscheidet nichts mehr.
WORDS = ['Claude Code Thema ' + chr(65 + i) for i in range(10)]
def o_api(text):
    """#2759 E1: 'Notion API' steht jetzt als Beobachtungs-Name in den Prompts; geprueft wird die ausgebaute Notion-STUFE, nicht das Wort."""
    return re.sub(r'(?i)notion api', '', text)


NOTION_PROFIL = '--nur-notion-lesen'   # Notion-Stufe ist ausgebaut; nur noch als Gegenprobe (kein Aufruf)
PROFILES = {ws.ADAPTER_PROFIL_NUR_WEB: ['WebSearch', 'WebFetch'],
            ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE: []}


def themen():
    return {'suchliste': [{'block': 'seitlich' if i < 3 else 'direkt',
                          'suchbegriff': w, 'anlass': 'Privater Anlass ' + REFERENCE}
                         for i, w in enumerate(WORDS)], 'kontext': CONTEXT}


def fund(**extra):
    k = {'id': 'web1', 'titel': 'Neue Werkzeuge', 'url': 'https://example.org/web',
         'datum': '2026-11-14', 'auszug': 'Datierter Seiteninhalt.'}
    k.update(extra)
    return k


class Attrappe(AblageAussen):
    def __init__(self, root):
        super().__init__(root)
        self.profile = set(PROFILES)
        self.tools = copy.deepcopy(PROFILES)
        self.calls = []
        self.data_calls = []
        self.comments = []
        self.memory = []
        self.marken = []
        self.steps = []
        self.responses = []
        self.failed = set()
        self.funde = [fund()]
        self.gh_writes = []
        self.prompt_writer = None
        self.notion_profil_aufrufe = []
        self.label_argv = []
        self.fenster_aufrufe = []      # #2585 E8: fenster_stunden je festes_skript-Aufruf (None = Stufe 1)
        self.schreiber_plan = []       # je Schreiber-Aufruf 'ok' | 'leer' | 'verworfen' (Standard 'ok')
        # #2759 E5: Standard-Erfolgsfall liefert 3 Meldungen auch ohne Websuche;
        # Quelle: ausgelieferte Schwelle 3. Folge: Ketten-Tests bleiben Ein-Stufen-Laeufe,
        # Schwellen-/Dubletten-Tests setzen ihre kleineren Eingaben ausdruecklich.
        self.extra_kandidaten = 2
        self.ok_meldungen = 3
        self.deckel = []               # je festes_skript-Aufruf: Summe nicht_gelesen der Quellenstatistik

    def git(self, *args):
        if args[0] == 'show':
            return self.card
        return 'a' * 40

    @property
    def card(self):
        return ('---\nroutine: newsfeed\nskript: scripts/worker_newsfeed.py\n'
                'modell: ja\nbericht: text\nworker_ticket: 1963\n---\nSchreibe das Briefing.')

    def kandidaten(self):
        return [{'cli': 'pi', 'model': 'engine-a'}, {'cli': 'agy', 'model': 'engine-b'}]

    def routing_freigegebene(self):
        return [('pi', 'engine-a'), ('agy', 'engine-b')]

    def berichte(self, routine):
        return self.vorberichte(routine, self.memory)

    def bericht_ablegen(self, routine, art, body, melden, handlung, **meta):
        nr = super().bericht_ablegen(routine, art, body, melden, handlung, **meta)
        self.comments.append(body)
        if handlung:
            self.marken.append(True)
        return nr

    def festes_skript(self, pfad, nur_pruefen, *, berichte=None, fenster_stunden=None):
        self.steps.append(0)
        self.empfangene_berichte = berichte
        self.fenster_aufrufe.append(fenster_stunden)
        # Real E2 memory and window calculation, but no HTTP/git/gh process.
        repos = wn.lesen(ROOT / 'tests/fixtures/worker/newsfeed.repos.json')
        quellen = wn.lesen(ROOT / 'tests/fixtures/worker/newsfeed.quellen.json')
        b = wn.lauf(repos, quellen, berichte, [], [], set(), True, NOW, fenster_stunden)
        aufruf = len(self.fenster_aufrufe) - 1
        if aufruf < len(self.deckel) and self.deckel[aufruf]:
            b['quellen'] = [{'quelle': 'feed', 'nicht_gelesen': self.deckel[aufruf]}]
        b['repos'] = [{'name': REFERENCE, 'push': NOW.isoformat()}]
        b['kandidaten'] = [{'id': 'fest1', 'titel': 'Release', 'url': 'https://example.org/fest',
                            'datum': '2026-11-14', 'quelle': 'Fester Feed', 'bild': None}]
        # #2759 E5: genug feste Kandidaten fuer den Standard-Erfolgsfall (3 Meldungen).
        for i in range(self.extra_kandidaten):
            b['kandidaten'].append({'id': 'extra%d' % i, 'titel': 'Release extra %d' % i,
                                    'url': 'https://example.org/extra%d' % i, 'datum': '2026-11-13',
                                    'quelle': 'Fester Feed', 'bild': None})
        self.daten = b
        return b

    def adapter(self, argv):
        if argv == ['run', '--help']:
            return 0, ' '.join(sorted(self.profile)), ''
        if NOTION_PROFIL in argv:
            self.notion_profil_aufrufe.append(argv)
            return 0, json.dumps({'meta': {'run_status': 'run_error', 'stderr_tail': 'Notion ausgebaut'}}), ''
        profil = next(p for p in PROFILES if p in argv)
        prompt = Path(argv[argv.index('--prompt-file') + 1]).read_text(encoding='utf-8')
        self.calls.append((argv, profil))
        # E6: Themen-KI und Schreiber laufen beide ohne Werkzeuge; die Themen-KI traegt "Pruefhinweis:".
        label = profil
        if profil == ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE and 'Pruefhinweis:' in prompt:
            label = 'themen'
        self.label_argv.append((label, argv))
        # #2171 contract: harmless probe yields system.tools before data turn.
        if self.tools[profil] != PROFILES[profil] or label in self.failed:
            return 0, json.dumps({'meta': {'run_status': 'run_error',
                                         'stderr_tail': 'werkzeuge: Profil verweigert'}}), ''
        self.data_calls.append((label, prompt))
        if label == 'themen':
            self.steps.append(1)
            output = self.responses.pop(0) if self.responses else themen()
        elif profil == ws.ADAPTER_PROFIL_NUR_WEB:
            self.steps.append(2)
            output = self.funde
        else:
            self.steps.append(3)
            self.prompt_writer = prompt
            # The real renderer must take source URLs from candidates, not the AI.
            payload = json.JSONDecoder().raw_decode(prompt[prompt.index('{"kontext"'):])[0]
            k = payload['kandidaten'][-1]
            self.writer_data = payload
            plan = self.schreiber_plan.pop(0) if self.schreiber_plan else 'ok'
            meldung = {'id': k['id'], 'block': 'direkt', 'bezug': REFERENCE,
                       'headline': 'Werkzeuggrenzen', 'zusammenfassung': 'Neue Trennung.',
                       'warum_ks': 'Lesen und Web bleiben getrennt.', 'einordnung': 'vergleich'}
            if plan == 'verworfen':    # der Renderer verwirft jede Meldung ohne tragenden Bezug
                meldungen = [dict(meldung, id=c['id'], bezug='Unbekannter Bezug %d' % i)
                             for i, c in enumerate(payload['kandidaten'][:3])]
            else:
                meldungen = ([dict(meldung, id=c['id']) for c in payload['kandidaten'][-self.ok_meldungen:]]
                         if plan == 'ok' else [])
            output = {'meldungen': meldungen, 'drift': [], 'wenig_los': plan == 'leer',
                      'auffaelligkeiten': []}
        raw = output if isinstance(output, str) else json.dumps(output)
        return 0, json.dumps({'raw_output': raw, 'meta': {'run_status': 'ok'}}), ''


@pytest.fixture
def fake(tmp_path, monkeypatch):
    (tmp_path / '.git').mkdir()
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts/worker_start.py').write_text('# stub', encoding='utf-8')
    (tmp_path / 'scripts/worker_newsfeed.py').write_text('# stub', encoding='utf-8')
    (tmp_path / 'docs/worker').mkdir(parents=True)
    for name in ['newsfeed.themen.md', 'newsfeed.suche.md', 'newsfeed.quellen.json', 'newsfeed.beobachtung.json']:
        (tmp_path / 'docs/worker' / name).write_bytes((ROOT / 'tests/fixtures/worker' / name).read_bytes())
    f = Attrappe(tmp_path)
    (tmp_path / 'docs/worker/newsfeed.md').write_text(f.card, encoding='utf-8')
    f.hn = []
    f.grep_calls = []
    f.grep_result = SimpleNamespace(returncode=0, stdout='scripts/beispiel.py\n', stderr='')

    def git_grep(argv, **kw):
        assert argv[:5] == ['git', 'grep', '-F', '-l', '-e']
        assert argv[-1] == '--'
        assert kw['cwd'] == f.root
        f.grep_calls.append(argv[5])
        return f.grep_result

    monkeypatch.setattr(wn.subprocess, 'run', git_grep)

    def hn(q, http, begriffe, seit, jetzt, urls, geaendert, b):
        f.hn.append(list(begriffe))
    monkeypatch.setattr(wn, 'kandidaten', hn)
    return f


def lauf(fake):
    output = []
    rc = ws.starten('newsfeed', root=fake.root, main_root=fake.root, aussen=fake,
                    heute=NOW.date(), ausgabe=output.append)
    return rc, '\n'.join(output)


def test_25_26_31_trennung_komplette_aufrufkette(fake):
    rc, out = lauf(fake)
    assert rc == 0
    assert fake.steps == [0, 1, 2, 3]
    assert len(fake.data_calls) == 3
    assert fake.notion_profil_aufrufe == []
    for argv, profil in fake.calls:
        assert argv[argv.index('--lauf-rolle') + 1] == 'worker'
        assert argv[argv.index('--cli') + 1] == 'pi'
        assert argv[argv.index('--model') + 1] == 'engine-a'
        assert sum(p in argv for p in PROFILES) == 1
    prompts = dict(fake.data_calls)
    web = prompts[ws.ADAPTER_PROFIL_NUR_WEB]
    assert CONTEXT not in web and REFERENCE not in web
    assert 'anlass' not in web and 'kontext' not in web and 'Repo-Auszug' not in web
    assert all(s in web for s in WORDS)
    payload = json.loads(web[web.index('{"suchbegriffe"'):])
    assert set(payload) == {'suchbegriffe', 'fenster_seit', 'fenster_bis'}
    assert CONTEXT in prompts[ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE]
    assert CONTEXT not in prompts['themen']
    assert 'notion' not in o_api(prompts['themen']).lower() and 'notion' not in web.lower()
    assert fake.hn == [WORDS]
    assert fake.grep_calls == WORDS
    assert fake.daten['grep'] == [
        {'stichwort': w, 'dateien': ['scripts/beispiel.py'], 'dateien_nicht_gelesen': 0} for w in WORDS]
    assert 'scripts/beispiel.py' in fake.writer_data['kontext']
    assert set(fake.writer_data) == {'kontext', 'kandidaten', 'beobachtung', 'fehler', 'kandidaten_nicht_gelesen'}
    assert 'scripts/beispiel.py' not in web
    assert 'https://example.org/' in out
    assert '## Betrifft uns direkt' in out and '## Offene Fehler' in out
    assert 'Themen-KI pi/engine-a' in out and 'Such-KI pi/engine-a' in out
    assert 'Notion' not in out
    assert not fake.marken


@pytest.mark.parametrize('gleiche_url', [True, False])
def test_zusammenfuehren_feed_und_such_ki_zaehlt_dubletten(fake, monkeypatch, gleiche_url):
    import hashlib
    fake.extra_kandidaten, fake.ok_meldungen = 0, 1
    sammeln = fake.festes_skript
    url = fund()['url']
    kennung = hashlib.sha256(('web:' + url).encode()).hexdigest()

    def festes_skript(*args, **kwargs):
        daten = sammeln(*args, **kwargs)
        # Same URL is the normal overlap; same ID with a different URL also
        # exercises the explicit identifier invariant at the merge boundary.
        daten['kandidaten'][0].update(
            id='feed-id' if gleiche_url else kennung,
            url=url if gleiche_url else 'https://example.org/anderer-feed')
        return daten

    monkeypatch.setattr(fake, 'festes_skript', festes_skript)
    fake.funde = [fund(), fund()]
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 2, 3] + [0, 2, 3] * 3
    assert len(fake.daten['kandidaten']) == 1
    assert fake.daten['such_funde_verworfen'] == {'bekannt/doppelt': 2}
    assert len(fake.writer_data['kandidaten']) == 1
    assert 'bekannt/doppelt' in out and '2 Kandidaten verworfen' in out
    assert not fake.marken


def test_26_gesaeuberte_adapter_umgebung(fake, monkeypatch):
    from types import SimpleNamespace
    calls = []
    monkeypatch.setenv('FAKE_API_TOKEN', 'synthetischer-testwert')
    monkeypatch.setenv('FAKE_SECRET', 'synthetischer-testwert')
    monkeypatch.setattr(ws, '_lauf', lambda argv, cwd, **kw:
                        calls.append((argv, kw)) or SimpleNamespace(returncode=0, stdout='', stderr=''))
    for profil in PROFILES:
        ws.Aussen(fake.root).adapter(['run', profil])
    for argv, kw in calls:
        env = kw['env']
        assert env['ENABLE_CLAUDEAI_MCP_SERVERS'] == 'false'
        # clean_child_env explicitly preserves this public numeric setting;
        # it is not a credential. Do not mistake a token *budget* for a token.
        assert not any('TOKEN' in k or 'SECRET' in k or 'KEY' in k for k in env
                       if k != 'OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX')
        assert 'FAKE_API_TOKEN' not in env and 'FAKE_SECRET' not in env
        assert argv[-1] in PROFILES


@pytest.mark.parametrize('profil', list(PROFILES))
def test_25_zusatzwerkzeug_verweigert_vor_daten(fake, profil):
    fake.tools[profil].append('WebSearch' if profil != ws.ADAPTER_PROFIL_NUR_WEB else 'notion-read')
    rc, out = lauf(fake)
    assert not any(p == profil for p, _ in fake.data_calls)
    if profil == ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE:
        assert rc == 1 and fake.marken and 'FEHLER' in out
        assert not any('## Betrifft' in b for b in fake.comments)
    else:
        assert rc == 0 and 'werkzeuge:' in out


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize('begriff', [pytest.param('X:/privat', id='laufwerkspfad'), 'https://example.org', 'Ticket 1902', '#1902',
                                     'token', 'password', 'secret', 'notes.md', 'a' * 81, 'Frage?',
                                     'foo.xyz', 'example.bar'])
def test_27_sperrmuster_ein_neuaufruf_dann_teilbefund(fake, begriff):
    bad = themen()
    bad['suchliste'][0]['suchbegriff'] = begriff
    fake.responses = [bad, bad]
    rc, out = lauf(fake)
    assert rc == 0
    assert fake.steps == [0, 1, 1, 3]
    assert not fake.hn and not fake.grep_calls
    assert not any(p == ws.ADAPTER_PROFIL_NUR_WEB for p, _ in fake.data_calls)
    assert 'Suchliste' in out and 'Repo-Auszug' in fake.prompt_writer
    errors = out.split('## Offene Fehler', 1)[1]
    assert 'Websuche nicht gelaufen' in errors
    assert any(e['quelle'] == 'Websuche nicht gelaufen'
               for e in fake.writer_data['fehler'])


@pytest.mark.parametrize('n', [0, 9, 21])
def test_27_anzahl(fake, n):
    bad = themen()
    bad['suchliste'] = [{'block': 'seitlich' if i < 3 else 'direkt',
                         'suchbegriff': 'Test ' + chr(65+i), 'anlass': 'synthetisch'} for i in range(n)]
    fake.responses = [bad, bad]
    assert lauf(fake)[0] == 0
    assert fake.steps == [0, 1, 1, 3]


@pytest.mark.parametrize('rc', [1, 128])
def test_lokaler_dateibeleg_ohne_treffer_oder_git_fehler(fake, rc):
    fake.grep_result = SimpleNamespace(returncode=rc, stdout='', stderr='git Lesefehler')
    status, out = lauf(fake)
    assert status == 0 and fake.steps == [0, 1, 2, 3]
    assert fake.grep_calls == WORDS
    if rc == 1:
        assert fake.daten['grep'] == [
            {'stichwort': w, 'dateien': [], 'dateien_nicht_gelesen': 0} for w in WORDS]
        assert not any(e['quelle'] == 'git grep' for e in fake.writer_data['fehler'])
    else:
        assert fake.daten['grep'] == []
        assert 'git Lesefehler' in out.split('## Offene Fehler', 1)[1]


def test_lokaler_dateibeleg_entfaellt_im_trockenlauf(fake):
    output = []
    assert ws.starten('newsfeed', trocken=True, root=fake.root, main_root=fake.root,
                      aussen=fake, heute=NOW.date(), ausgabe=output.append) == 0
    assert not fake.grep_calls and not fake.hn
    assert not fake.notion_profil_aufrufe
    assert fake.daten['ideen'] == [] and 'notion_seiten' not in fake.daten


def test_27_neuaufruf_repariert_liste(fake):
    bad = themen()
    bad['suchliste'][0]['suchbegriff'] = 'secret'
    fake.responses = [bad, themen()]
    assert lauf(fake)[0] == 0
    assert fake.steps == [0, 1, 1, 2, 3]
    assert 'secret' not in dict(fake.data_calls)[ws.ADAPTER_PROFIL_NUR_WEB]


def memory(words, datum=NOW - dt.timedelta(days=1), urls=()):
    return {'body': '<!-- worker-newsfeed: ' + json.dumps(
        {'stand': datum.isoformat(), 'urls': list(urls), 'suchbegriffe': words}) + ' -->'}


def test_28_gedaechtnis_markiert_bekannt_ohne_neuaufruf(fake):
    # #2759 E1: "mindestens 30 Prozent neu" entfaellt; das Gedaechtnis markiert nur `bekannt`.
    fake.memory = [memory(WORDS[:8])]
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 2, 3]
    assert 'Suchliste wenig neu' not in out
    assert sum(e['bekannt'] for e in fake.daten['suchbegriffe']) == 8
    assert [b['body'] for b in fake.empfangene_berichte] == [b['body'] for b in fake.memory]
    assert fake.writer_data['kontext'].startswith(CONTEXT)


def jargon(t, n):
    """Die ersten n Begriffe der Themen-Antwort ohne Beobachtungs-Namen (Repo-Jargon)."""
    for i in range(n):
        t['suchliste'][i]['suchbegriff'] = 'shadow modus entscheidungsschicht pruefung ' + chr(65 + i)
    return t


def test_f1_jargon_liste_ohne_neuaufruf(fake):
    # #2759 F1 Beispiel 1: ohne Listen-Namen in der Liste gibt es keinen Neuaufruf mehr.
    fake.responses = [jargon(themen(), 10)]
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 2, 3]
    assert [e['suchbegriff'] for e in fake.daten['suchbegriffe']] == [
        'shadow modus entscheidungsschicht pruefung ' + chr(65 + i) for i in range(10)]
    assert len(fake.data_calls) == 3                       # Themen-KI, Such-KI, Schreiber: kein zweiter Themen-Aufruf


def test_beispiel_1_beobachtung_treffer_bleibt_jargon_liste_gueltig():
    beob = wn.beobachtung_pruefen(wn.lesen(ROOT / 'tests/fixtures/worker/newsfeed.beobachtung.json'))
    assert wn.beobachtung_treffer('shadow modus entscheidungsschicht pruefung', beob) is None
    assert wn.beobachtung_treffer('Claude Code Releases', beob) == 'Claude Code'
    assert wn.beobachtung_treffer('claude-code', beob) == 'Claude Code'
    assert wn.beobachtung_treffer('Codexxx', beob) is None          # Wortgrenze
    # #2759 F1: die Beobachtungsliste ist Anregung; eine reine Jargon-Liste haelt die uebrigen Grenzen ein.
    assert len(wn.pruefe_suchliste(jargon(themen(), 10), [])) == 10


def test_beispiel_3_themen_prompt_ohne_haelfte_pflicht():
    # #2759 F1/C: Mindestanteil aus der Beobachtungsliste entfaellt; Jargon-Verbot bleibt Text an die KI.
    text = (ROOT / 'tests/fixtures/worker/newsfeed.themen.md').read_text(encoding='utf-8')
    assert 'Mindestens die Hälfte' not in text
    assert 'Anregung' in text and 'beobachtung' in text
    assert 'nie Repo-Jargon' in text


def test_beispiel_1_beobachtungsliste_fehlt_oder_ungueltig_bricht_vor_dem_modell_ab(fake):
    pfad = fake.root / 'docs/worker/newsfeed.beobachtung.json'
    pfad.unlink()
    rc, out = lauf(fake)
    assert rc != 0 and 'Beobachtungsliste fehlt oder ungueltig' in out      # laut, nicht als Teilbefund
    assert fake.calls == [] and all('FEHLER' in c for c in fake.comments)
    pfad.write_text('{"namen": []}', encoding='utf-8')
    rc, out = lauf(fake)
    assert rc != 0 and 'Beobachtungsliste fehlt oder ungueltig' in out
    assert fake.calls == [] and all('FEHLER' in c for c in fake.comments)


def test_28_gedaechtnis_aelter_als_14_tage_zaehlt_nicht(fake):
    fake.memory = [memory(WORDS, NOW - dt.timedelta(days=15))]
    assert lauf(fake)[0] == 0
    assert fake.steps == [0, 1, 2, 3]
    assert not any(e['bekannt'] for e in fake.daten['suchbegriffe'])


def test_f3_stufe2_gedaechtnis_liest_berichte_der_letzten_14_tage():
    # #2759 F3 / Beispiel 7(c): Stufe 1 nimmt nur die letzten 7 Berichte, die Stufen 2 bis 4 alle
    # Berichte der letzten 14 Tage (worker_newsfeed.MAX_FENSTER).
    befund = {'fehler': []}
    neuere = [memory(['Wort %d' % i], datum=NOW - dt.timedelta(days=1, hours=i),
                     urls=['https://example.org/neu%d' % i]) for i in range(8)]
    zehn = memory(['Wort alt'], datum=NOW - dt.timedelta(days=10), urls=['https://example.org/zehn'])
    assert 'https://example.org/zehn' not in wn.gedaechtnis(neuere + [zehn], NOW, befund)[0]
    assert 'https://example.org/zehn' in wn.gedaechtnis(neuere + [zehn], NOW, befund, fenster_stunden=72)[0]
    fuenfzehn = memory(['Wort alt'], datum=NOW - dt.timedelta(days=15), urls=['https://example.org/fuenfzehn'])
    assert 'https://example.org/fuenfzehn' not in wn.gedaechtnis([fuenfzehn], NOW, befund, fenster_stunden=72)[0]
    assert befund['fehler'] == []


@pytest.mark.parametrize('profil,fehler', [
    (ws.ADAPTER_PROFIL_NUR_WEB, 'Websuche nicht gelaufen')])
@pytest.mark.parametrize('modus', ['run_error', 'profil_fehlt'])
def test_29_teilbefund(fake, profil, fehler, modus):
    if modus == 'run_error':
        fake.failed.add(profil)
    else:
        fake.profile.remove(profil)
    rc, out = lauf(fake)
    assert rc == 0 and fehler in out.replace('\\', '') and not fake.marken
    assert 'fest1' in fake.prompt_writer
    assert CONTEXT in fake.prompt_writer
    assert 'Notion' not in o_api(fake.prompt_writer)


def test_29_themen_ki_ausfall_teilbefund_ohne_notion_satz(fake):
    fake.failed.add('themen')
    rc, out = lauf(fake)
    assert rc == 0 and 'Themen-KI nicht gelaufen' in out.replace('\\', '') and not fake.marken
    assert 'Notion' not in o_api(fake.prompt_writer)
    assert 'Themen-KI Teilbefund; Such-KI nicht gelaufen' in fake.daten['modelle_stufen']


def test_29_schreiber_profil_fehlt_kein_modell_keine_daten(fake):
    fake.profile.remove(ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE)
    rc, out = lauf(fake)
    assert rc == 1 and 'wartet auf Adapter-Schalter' in out
    assert not fake.calls and fake.marken


def test_30_datum_fenster_zaehler(fake):
    fake.extra_kandidaten, fake.ok_meldungen = 0, 1
    fake.funde = [fund(datum=None), fund(datum=''), fund(datum='unbekannt'),
                  fund(datum='2026-10-01'), fund(datum='2026-12-01'), fund()]
    rc, out = lauf(fake)
    assert rc == 0
    assert len(fake.writer_data['kandidaten']) == 2
    assert fake.daten['such_funde_verworfen'] == {
        'ohne belegtes Datum': 3, 'Datum ausserhalb Fenster': 2}
    assert '3 Kandidaten verworfen' in out and '2 Kandidaten verworfen' in out


def test_30_gedaechtnis_urls_und_begriffe_im_merkmal(fake):
    fake.extra_kandidaten, fake.ok_meldungen = 0, 1
    fake.memory = [memory([], urls=['https://example.org/web'])]
    rc, out = lauf(fake)
    assert rc == 0
    assert len(fake.writer_data['kandidaten']) == 1
    assert wn.MARKER.search(out) is None  # Chat zeigt keine versteckten Merkmale.
    m = json.loads(wn.MARKER.search(fake.laeufe[-1]['body']).group(1))
    assert m['suchbegriffe'] == WORDS
    assert m['urls'] == ['https://example.org/fest']


@pytest.mark.parametrize('n', [0, 2, 6])
def test_32_seitlich_oder_begruendung(fake, n):
    bad = themen()
    for i, e in enumerate(bad['suchliste']):
        e['block'] = 'seitlich' if i < n else 'direkt'
    fake.responses = [bad, bad]
    rc, out = lauf(fake)
    assert rc == 0 and '3 bis 5 seitliche Begriffe' in out and 'zu wenig Stoff' in out
    assert fake.steps == [0, 1, 1, 3]


def test_32_gueltige_grenzen_und_bekannt_markierung():
    # #2759 E1: der Neuheitsanteil (NEU_MIN) entfaellt; das Gedaechtnis markiert nur `bekannt`.
    assert not hasattr(wn, 'NEU_MIN')
    for seitlich in (3, 5):
        t = themen()
        for i, e in enumerate(t['suchliste']):
            e['block'] = 'seitlich' if i < seitlich else 'direkt'
        begriffe = wn.pruefe_suchliste(t, WORDS[:7])
        assert sum(b['bekannt'] for b in begriffe) == 7
    t['suchliste'][0]['suchbegriff'] = 'Claude Code ' + 'a' * 68
    assert len(wn.pruefe_suchliste(t, [])) == 10


def test_standard_rotation_je_stufe(fake):
    original = fake.adapter

    def adapter(argv):
        if '--model' in argv and argv[argv.index('--model')+1] == 'engine-a':
            return 2, json.dumps({'meta': {'run_status': 'run_error'}}), ''
        return original(argv)
    fake.adapter = adapter
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 2, 3]
    assert 'Schreiber agy/engine-b' in out
    assert 'Themen-KI agy/engine-b' in out and 'Such-KI agy/engine-b' in out


def test_such_funde_schema_und_limit_kein_stiller_cut(fake):
    fake.funde = [fund(url='http://example.org'), fund(auszug='a' * 601)] + [
        fund(id=str(i), url='https://example.org/' + str(i)) for i in range(25)]
    rc, out = lauf(fake)
    assert rc == 0
    assert fake.daten['such_funde_verworfen'] == {'ungueltig': 2, 'ueber 25': 2}
    assert 'ueber 25' in out


def test_themen_kontext_schema_budget_retry(fake):
    bad = themen()
    bad['kontext'] = 'x' * 6001
    fake.responses = [bad, bad]
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 1, 3]
    assert '6000' in out


def test_e6_newsfeed_ruft_keine_notion_stufe_bericht_ohne_notion(fake):
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 2, 3]
    assert fake.notion_profil_aufrufe == []                       # Attrappe zaehlt: nie --nur-notion-lesen
    assert not any(NOTION_PROFIL in argv for argv, _ in fake.calls)
    assert 'notion_seiten' not in fake.daten
    assert 'Notion' not in out and 'Notion' not in o_api(fake.prompt_writer)
    assert not any('Teilbefund' in m for m in fake.daten['modelle_stufen'])
    assert [m.split(' ')[0] for m in fake.daten['modelle_stufen']] == ['Themen-KI', 'Such-KI']
    assert not hasattr(ws, 'notion_stufe') and not hasattr(ws, 'pruefe_notion_antwort')



def test_suchbegriffe_versionsnummern_sind_keine_ticketnummern():
    assert wn.suchbegriffe({'suchliste': [{'suchbegriff': 'Werkzeug 2.1.323'}]}) == ['Werkzeug 2.1.323']
    with pytest.raises(ValueError):
        wn.suchbegriffe({'suchliste': [{'suchbegriff': '1902'}]})
    with pytest.raises(ValueError):
        wn.suchbegriffe({'suchliste': [{'suchbegriff': 'example.org'}]})


def test_themen_prompt_budget_nicht_still():
    halb = wn.THEMEN_PROMPT_ZEICHEN // 2 + 1000
    daten = {'repos': [{'push': '2026-11-15', 'text': 'a' * halb},
                       {'push': '2026-11-14', 'text': 'b' * halb}],
             'beobachtung': [], 'fehler': [], 'gedaechtnis': {'urls': [], 'suchbegriffe': []}}
    prompt = ws.themen_prompt('Testauftrag', daten, 'keiner')
    assert len(prompt) <= wn.THEMEN_PROMPT_ZEICHEN
    assert '"repos_nicht_gelesen": 1' in prompt
    assert 'b' * halb not in prompt
    assert daten['fehler'] == [{'quelle': 'Themen-Prompt',
                                'grund': 'Budget %d Zeichen' % wn.THEMEN_PROMPT_ZEICHEN,
                                'auswirkung': '1 Repos nicht gelesen'}]


@pytest.mark.parametrize('url', [123, None, [], {}, True])
def test_30_nicht_textuelle_url_teilbefund(fake, url):
    fake.extra_kandidaten, fake.ok_meldungen = 0, 1
    fake.funde = [fund(url=url), fund()]
    rc, out = lauf(fake)
    assert rc == 0 and not fake.marken
    assert fake.daten['such_funde_verworfen'] == {'ungueltig': 1}
    assert len(fake.writer_data['kandidaten']) == 2
    assert '1 Kandidaten verworfen' in out


def test_29_e1b_grosser_repo_rueckfall(fake):
    original = fake.festes_skript

    def sammeln(*args, **kwargs):
        daten = original(*args, **kwargs)
        daten['repos'][0].update({
            'commit_titel': ['Commit %d ' % i + 'x' * 160 for i in range(2801)],
            'haeufigkeit': {'wort%d' % i: 1 for i in range(2801)},
            'issues_prs': [{'nummer': i, 'titel': 'y' * 500} for i in range(400)]})
        return daten

    fake.festes_skript = sammeln
    fake.failed.add('themen')
    rc, out = lauf(fake)
    assert rc == 0 and not fake.marken
    assert 'Notion' not in fake.writer_data['kontext']
    assert len(fake.prompt_writer) <= ws.TEXT_PROMPT_MAX
    assert len(fake.writer_data['kontext']) <= wn.REPO_AUSZUG_ZEICHEN
    assert REFERENCE in fake.writer_data['kontext']
    assert 'Commit 0 ' in fake.writer_data['kontext']
    assert 'Commit 2800 ' not in fake.prompt_writer
    assert 'nicht gelesen' in out and 'Themen-KI nicht gelaufen' in out.replace('\\', '')
    assert not {'repos', 'quellen', 'grep', 'gedaechtnis'} & fake.writer_data.keys()


def test_grep_viele_dateien_budget_zaehlt_alle_auslassungen(fake):
    dateien = ['docs/datei_%05d.md' % i for i in range(10000)]
    fake.grep_result.stdout = '\n'.join(dateien) + '\n'
    rc, out = lauf(fake)
    assert rc == 0 and not fake.marken
    grep = fake.daten['grep']
    assert sum(len(json.dumps(p, ensure_ascii=False)) + 2
               for e in grep for p in e['dateien']) <= wn.GREP_ZEICHEN
    for e in grep:
        assert len(e['dateien']) + e['dateien_nicht_gelesen'] == len(dateien)
        assert e['dateien_nicht_gelesen'] > 0
    assert 'Dateibeleg-Budget 6000 Zeichen' in out.replace('\\', '')
    assert len(fake.prompt_writer) <= ws.TEXT_PROMPT_MAX
    assert 'Lokale Dateibelege' in fake.writer_data['kontext']
    assert 'datei_09999' not in fake.prompt_writer


def test_berichtsverlauf_ausfall_ist_laut(fake):
    def fehler(*args):
        raise ws.WorkerFehler('Ablage nicht beschreibbar: Zugriff ausgefallen')
    fake.berichte = fehler
    rc, out = lauf(fake)
    assert rc == 1 and not fake.calls
    assert out.startswith('FEHLER · Ablage nicht beschreibbar: Zugriff ausgefallen')


def test_smoke_markdown(fake):
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 2, 3]
    assert '## Betrifft uns direkt' in out
    print(out)

# W11 (#2124): test_berichtsverlauf_ausfall_bleibt_teilbefund entfiel, Berichtsverlauf kommt seit E2 aus der Ablage statt aus GitHub-Kommentaren.


# ---- #2585 E1: Themen-Antwort lesbar (Zaun, Vorsatz), Rohtext-Anfang im fehler-Grund ----

@pytest.mark.parametrize('form', ['zaun', 'vorsatz', 'nackt'])
def test_e1_themen_antwort_mit_zaun_und_vorsatz_ergibt_dieselbe_suchliste(fake, form):
    text = json.dumps(themen())
    fake.responses = [{'zaun': '```json\n' + text + '\n```',
                       'vorsatz': 'Ich habe die Unterlagen gelesen. Hier ist die Liste: ' + text,
                       'nackt': text}[form]]
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 2, 3]
    assert fake.daten['suchbegriffe'] == [{'suchbegriff': w, 'bekannt': False} for w in WORDS]
    assert any(s.startswith('Such-KI ') for s in fake.daten['modelle_stufen'])
    assert not any(e['quelle'] == 'Websuche nicht gelaufen' for e in fake.daten['fehler'])


def test_e1_unlesbare_antwort_fehlereintrag_mit_rohtext_anfang_ohne_absturz(fake):
    roh = 'Ich kann das nicht.\x07\x00\n' + 'x' * 600
    fake.responses = [roh, roh]
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 1, 3]
    fehler = [e for e in fake.daten['fehler'] if e['quelle'] == 'Suchliste']
    assert len(fehler) == 1 and set(fehler[0]) == {'quelle', 'grund', 'auswirkung'}
    grund = fehler[0]['grund']
    assert grund.startswith('Themen-KI: kein gueltiges JSON; Rohtext-Anfang: Ich kann das nicht.')
    anfang = grund.split('Rohtext-Anfang: ', 1)[1]
    assert len(anfang) <= 300 and anfang.endswith('x')
    assert not any(ord(c) < 32 for c in grund)
    assert 'Schreiber:' not in grund
    # Neuaufruf-Prompt traegt die Meldung, nie den Rohtext.
    zweiter = [p for label, p in fake.data_calls if label == 'themen'][1]
    assert 'Pruefhinweis: Themen-KI: kein gueltiges JSON' in zweiter and 'Rohtext-Anfang' not in zweiter


def test_e1_mehrere_zaeune_oder_json_liste_sind_fehlereintrag_kein_absturz(fake):
    fake.responses = ['```json\n{}\n```\n```json\n{}\n```', '[1, 2]']
    rc, out = lauf(fake)
    assert rc == 0
    fehler = [e for e in fake.daten['fehler'] if e['quelle'] == 'Suchliste']
    assert len(fehler) == 1 and 'Rohtext-Anfang: [1, 2]' in fehler[0]['grund']


def test_e1_roh_anfang_unit():
    assert ws._roh_anfang('a\tb\r\nc\x00d') == 'a b  cd'
    assert len(ws._roh_anfang('y' * 1000)) == ws.ROHTEXT_ANFANG_ZEICHEN == 300


def test_e1_text_json_praefix_schreiber_bleibt_standard():
    with pytest.raises(ws.WorkerFehler, match='^Schreiber: kein gueltiges JSON'):
        ws._text_json('nichts')
    with pytest.raises(ws.WorkerFehler, match='^Themen-KI: kein gueltiges JSON'):
        ws._text_json('nichts', 'Themen-KI')


# ---- #2585 E4: haeufigkeit gekappt, Meldung einmal je Lauf, getrennte Zaehlung im Repo-Auszug ----

def test_e4_themen_prompt_kappt_haeufigkeit_je_repo():
    woerter = {'wort%03d' % i: 1000 - i for i in range(100)}
    daten = {'repos': [{'push': '2026-11-15', 'name': 'a', 'haeufigkeit': dict(woerter)}],
             'beobachtung': [], 'fehler': [], 'gedaechtnis': {'urls': [], 'suchbegriffe': []}}
    prompt = ws.themen_prompt('Auftrag', daten, 'keiner')
    eingabe = json.loads(prompt.split('Daten:\n', 1)[1])
    h = eingabe['repos'][0]['haeufigkeit']
    assert len(h) == wn.HAEUFIGKEIT_WOERTER == 30
    assert set(h) == {'wort%03d' % i for i in range(30)}  # die haeufigsten
    assert len(daten['repos'][0]['haeufigkeit']) == 100  # Eingabedaten bleiben unveraendert


def test_e4_budget_meldung_einmal_je_lauf_auch_bei_neuaufruf():
    halb = wn.THEMEN_PROMPT_ZEICHEN // 2 + 1000
    daten = {'repos': [{'push': '2026-11-15', 'text': 'a' * halb}, {'push': '2026-11-14', 'text': 'b' * halb}],
             'beobachtung': [], 'fehler': [], 'gedaechtnis': {'urls': [], 'suchbegriffe': []}}
    ws.themen_prompt('Auftrag', daten, 'keiner')
    ws.themen_prompt('Auftrag', daten, 'Themen-KI: kein gueltiges JSON')
    assert [e['quelle'] for e in daten['fehler']].count('Themen-Prompt') == 1
    assert str(wn.THEMEN_PROMPT_ZEICHEN) in daten['fehler'][0]['grund']


def test_e4_themen_prompt_ohne_repo_passt_nicht_meldet_aus_konstante():
    daten = {'repos': [], 'beobachtung': [], 'fehler': [], 'gedaechtnis': {'urls': [], 'suchbegriffe': []}}
    with pytest.raises(ws.WorkerFehler, match=str(wn.THEMEN_PROMPT_ZEICHEN)):
        ws.themen_prompt('x' * (wn.THEMEN_PROMPT_ZEICHEN + 1), daten, 'keiner')


def test_e4_repo_auszug_trennt_vorab_gekappt_von_budget_verworfen():
    assert wn.REPO_AUSZUG_ZEICHEN == 30000 and wn.KONTEXT_ZEICHEN == 6000
    daten = {'repos': [{'repo': 'a/b', 'push': '2026-11-15',
                        'commit_titel': ['T%02d ' % i + 'x' * 600 for i in range(60)],
                        'commits_nicht_gelesen': 7, 'issues_prs': [], 'issues_nicht_gelesen': 3}],
             'fehler': []}
    kontext = ws.repo_rueckfall_kontext(daten)
    assert len(kontext) <= wn.REPO_AUSZUG_ZEICHEN and len(kontext) > wn.KONTEXT_ZEICHEN
    (f,) = daten['fehler']
    assert f['quelle'] == 'Repo-Auszug' and str(wn.REPO_AUSZUG_ZEICHEN) in f['grund']
    treffer = re.fullmatch(r'(\d+) Zeilen vorab gekappt; (\d+) Zeilen durch Zeichenbudget nicht gelesen',
                           f['auswirkung'])
    assert treffer and int(treffer.group(1)) == 10  # 7 Commit-Titel + 3 Issues, vor dem Budget gekappt
    assert int(treffer.group(2)) > 0                # Rest durch Zeichenbudget


def test_e4_repo_auszug_ohne_auslassung_keine_meldung():
    daten = {'repos': [{'repo': 'a/b', 'push': '2026-11-15', 'commit_titel': ['T'], 'issues_prs': []}],
             'fehler': []}
    ws.repo_rueckfall_kontext(daten)
    assert daten['fehler'] == []


# ---- #2585 E6: Themen-KI ohne Werkzeuge, Ideen-Tickets, Kopf ----

def test_e6_themen_prompt_traegt_ideen_nie_wegen_budget_und_hat_kein_notion_feld():
    halb = wn.THEMEN_PROMPT_ZEICHEN // 2 + 1000
    daten = {'repos': [{'push': '2026-11-15', 'text': 'a' * halb}, {'push': '2026-11-14', 'text': 'b' * halb}],
             'beobachtung': [], 'fehler': [], 'gedaechtnis': {'urls': [], 'suchbegriffe': []},
             'ideen': [{'nummer': 7, 'titel': 'Idee sieben', 'text': 'Text'}]}
    prompt = ws.themen_prompt('Auftrag', daten, 'keiner')
    eingabe = json.loads(prompt.split('Daten:\n', 1)[1])
    assert eingabe['ideen'] == daten['ideen'] and 'notion_seiten' not in eingabe
    assert eingabe['repos_nicht_gelesen'] == 1 and len(eingabe['repos']) == 1   # zuerst Repos fallen
    leer = ws.themen_prompt('Auftrag', {'repos': [], 'beobachtung': [], 'fehler': [], 'gedaechtnis': {}}, 'keiner')
    assert '"ideen": []' in leer and 'notion' not in o_api(leer).lower()


def test_e6_themen_prosa_ohne_notion_lesen_und_ideenbox():
    text = (ROOT / 'tests/fixtures/worker/newsfeed.themen.md').read_text(encoding='utf-8')
    assert 'Ideen-Inbox' not in text and 'Ideenbox' not in text
    assert 'notion' not in text.lower() and 'ideen' in text
    schreiber = (ROOT / 'tests/fixtures/worker/newsfeed.md').read_text(encoding='utf-8')
    assert 'notion' not in o_api(schreiber).lower() and 'Ideen-Ticket' in schreiber


def test_e6_ideen_tickets_erreichen_den_themen_prompt_und_den_kopf(fake):
    original = fake.festes_skript

    def mit_ideen(*args, **kwargs):
        daten = original(*args, **kwargs)
        daten['ideen'] = [{'nummer': 2700, 'titel': 'Idee Eins', 'text': 'Beschreibung der Idee'}]
        return daten

    fake.festes_skript = mit_ideen
    rc, out = lauf(fake)
    assert rc == 0
    themen_prompt_text = dict(fake.data_calls)['themen']
    assert 'Idee Eins' in themen_prompt_text and '2700' in themen_prompt_text
    assert 'Ideen-Tickets 1' in out and 'Notion' not in out


# --- #2585 E8 "News sind Pflicht": Fenster-Stufen, FEHLER statt "Wenig los" (Beispiele 1-5, 7, 8, 10) ---

def labels(fake):
    return [label for label, _ in fake.data_calls]


def test_e8_b4_stufe_1_mit_einer_meldung_weitere_stufen(fake):
    fake.extra_kandidaten, fake.ok_meldungen = 0, 1
    fake.memory = [memory([], NOW - dt.timedelta(hours=2))]
    rc, out = lauf(fake)
    assert rc == 0
    assert fake.fenster_aufrufe == [None, 72, 168, 336]
    assert 'Stufe 4 · Fenster 14 Tage' in out
    assert labels(fake).count(ws.ADAPTER_PROFIL_NUR_WEB) == 4
    assert fake.laeufe[0]['body'].count('### ') == 1


def test_e5_ausgelieferte_mindestzahl_meldungen():
    assert ws.MIN_MELDUNGEN == 3


@pytest.mark.parametrize('meldungen', [1, 2])
def test_beispiel_5_unter_drei_meldungen_laeuft_stufe_2_bis_hoechstens_4(fake, meldungen):
    fake.extra_kandidaten, fake.ok_meldungen = 1, meldungen
    fake.schreiber_plan = ['ok', 'ok', 'ok', 'ok']
    rc, out = lauf(fake)
    assert rc == 0
    assert fake.fenster_aufrufe == [None, 72, 168, 336]                 # nie ueber Stufe 4 hinaus
    assert [l['art'] for l in fake.laeufe] == ['bericht']
    assert fake.laeufe[0]['body'].count('### ') == meldungen


def test_beispiel_5_drei_meldungen_keine_weitere_stufe(fake):
    fake.extra_kandidaten, fake.ok_meldungen = 1, 3
    rc, out = lauf(fake)
    assert rc == 0
    assert fake.fenster_aufrufe == [None]
    assert fake.laeufe[0]['body'].count('### ') == 3


def test_beispiel_5_stufe_2_bringt_drei_dann_ende(fake):
    fake.extra_kandidaten, fake.ok_meldungen = 1, 3
    fake.schreiber_plan = ['leer', 'ok']
    rc, out = lauf(fake)
    assert rc == 0 and fake.fenster_aufrufe == [None, 72]
    assert 'Stufe 2' in fake.laeufe[0]['body'] and fake.laeufe[0]['body'].count('### ') == 3


def test_beispiel_5_bester_bericht_nach_stufe_4_exit_0(fake):
    # Stufe 2 hat 2 Meldungen, die anderen 0: nach Stufe 4 wird der Bericht der Stufe 2 abgelegt, kein FEHLER.
    fake.extra_kandidaten, fake.ok_meldungen = 1, 2
    fake.schreiber_plan = ['leer', 'ok', 'leer', 'leer']
    rc, out = lauf(fake)
    assert rc == 0
    assert fake.fenster_aufrufe == [None, 72, 168, 336]
    assert [l['art'] for l in fake.laeufe] == ['bericht']
    body = fake.laeufe[0]['body']
    assert 'Stufe 2 · Fenster 3 Tage' in body and body.count('### ') == 2


def test_beispiel_5_gleichstand_nimmt_die_spaetere_stufe(fake):
    fake.extra_kandidaten, fake.ok_meldungen = 1, 2
    fake.schreiber_plan = ['ok', 'leer', 'ok', 'leer']
    rc, out = lauf(fake)
    assert rc == 0 and 'Stufe 3 · Fenster 7 Tage' in fake.laeufe[0]['body']


def test_beispiel_5_null_meldungen_in_allen_stufen_bleibt_fehler(fake):
    fake.schreiber_plan = ['leer'] * 4
    rc, out = lauf(fake)
    assert rc == 1 and 'Newsfeed: keine relevante Meldung nach Stufen 1–4' in out
    assert [l['art'] for l in fake.laeufe] == ['fehler']


@pytest.mark.parametrize('rahmen', ['Ich habe gesucht und folgendes gefunden:\n```json\n%s\n```',
                                    'Ich habe gesucht [siehe unten]. Treffer:\n%s\nEnde.'])
def test_beispiel_3_such_ki_antwort_mit_vorrede_mit_und_ohne_codeblock(fake, rahmen):
    fake.funde = rahmen % json.dumps([fund(id='w1', url='https://example.org/vorrede')])
    rc, out = lauf(fake)
    assert rc == 0
    assert any(k['url'] == 'https://example.org/vorrede' for k in fake.daten['kandidaten'])
    assert not any(e['quelle'] == 'Websuche nicht gelaufen' for e in fake.daten['fehler'])


def test_beispiel_3_antwort_ohne_array_bleibt_websuche_nicht_gelaufen(fake):
    fake.funde = 'Leider habe ich nichts gefunden.'
    rc, out = lauf(fake)
    assert rc == 0
    assert any(e['quelle'] == 'Websuche nicht gelaufen' for e in fake.daten['fehler'])
    assert 'Such-KI Teilbefund' in fake.daten['modelle_stufen']


def test_e3_text_json_array_regeln():
    arr = [{'a': 1}]
    assert ws._text_json('Vorrede [x] ' + json.dumps(arr), 'Such-KI', anfang='[') == arr
    assert ws._text_json('```json\n[]\n```', 'Such-KI', anfang='[') == []
    with pytest.raises(ws.WorkerFehler):
        ws._text_json('```json\n[]\n```\n```json\n[]\n```', 'Such-KI', anfang='[')     # zwei Codebloecke
    with pytest.raises(ws.WorkerFehler):
        ws._text_json('{"a": 1}', 'Such-KI', anfang='[')
    with pytest.raises(ws.WorkerFehler):
        ws._text_json('kein json', 'Such-KI', anfang='[')


def test_e3_text_json_kaputter_codeblock_sucht_array_im_uebrigen_text():
    assert ws._text_json('Vorrede\n```json\n{schief\n```\n[{"a":1}]',
                         'Such-KI', anfang='[') == [{'a': 1}]
    with pytest.raises(ws.WorkerFehler, match='Such-KI: kein gueltiges JSON-Array'):
        ws._text_json('Vorrede\n```json\n{schief\n```\nkein Array', 'Such-KI', anfang='[')


def test_e3_text_json_codeblock_array_hat_vorrang():
    assert ws._text_json('[1]\n```json\n[2]\n```\n[3]', 'Such-KI', anfang='[') == [2]


def test_e3_gueltiges_leeres_array_heisst_null_funde_im_fenster(fake):
    fake.funde = []
    rc, out = lauf(fake)
    assert rc == 0
    eintraege = ws.eingeschraenkt_aus_fehler(fake.daten)
    assert any(e['grund'] == 'Websuche: 0 Funde im Fenster' for e in eintraege)
    assert not any(e['grund'] == 'keine brauchbare Websuch-Antwort' for e in eintraege)


def test_e1_themen_prompt_traegt_beobachtung_namen(fake):
    rc, out = lauf(fake)
    eingabe = json.loads(dict(fake.data_calls)['themen'].split('Daten:\n', 1)[1])
    assert 'Claude Code' in eingabe['beobachtung'] and 'Notion API' in eingabe['beobachtung']
    assert all(isinstance(n, str) for n in eingabe['beobachtung'])


@pytest.mark.parametrize('plan', [['leer', 'leer', 'ok'], ['verworfen', 'verworfen', 'ok']])
def test_e8_b4_meldung_erst_in_stufe_3_stufen_folge(fake, plan):
    # "verworfen": der Schreiber liefert 3 Meldungen, der Renderer verwirft alle -> zaehlt als 0.
    fake.schreiber_plan = list(plan)
    fake.extra_kandidaten, fake.ok_meldungen = 1, 3
    rc, out = lauf(fake)
    assert rc == 0
    assert fake.fenster_aufrufe == [None, 72, 168]
    assert 'Stufe 3 · Fenster 7 Tage' in fake.laeufe[0]['body']
    assert not fake.marken
    assert [l['art'] for l in fake.laeufe] == ['bericht']         # nur der letzte Bericht wird abgelegt
    assert fake.laeufe[0]['body'].count('### ') == 3              # Schwelle erst in Stufe 3 erreicht


def test_e8_b5_keine_uebersprungene_stufe_und_fehler_nach_stufe_4(fake):
    fake.memory = [memory([], NOW - dt.timedelta(days=10))]      # Stufe 1: 10 Tage, groesser als Stufen 2 und 3
    fake.schreiber_plan = ['leer'] * 4
    rc, out = lauf(fake)
    assert rc == 1
    assert fake.fenster_aufrufe == [None, 72, 168, 336]
    for teil in ('Newsfeed: keine relevante Meldung nach Stufen 1–4',
                 'Stufe 1: 10 Tage', 'Stufe 2: 3 Tage', 'Stufe 3: 7 Tage', 'Stufe 4: 14 Tage'):
        assert teil in out
    web = labels(fake).count(ws.ADAPTER_PROFIL_NUR_WEB)
    schreiber = labels(fake).count(ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE)
    assert (web, schreiber) == (4, 4)
    assert [l['art'] for l in fake.laeufe] == ['fehler']
    assert fake.laeufe[0]['exit_code'] == 1


def test_e8_b7_durchgaenge_je_stufe_ohne_notion_und_themen(fake):
    fake.schreiber_plan = ['leer'] * 4
    rc, _ = lauf(fake)
    assert rc == 1
    gezaehlt = labels(fake)
    assert gezaehlt.count(NOTION_PROFIL) == 0 and fake.notion_profil_aufrufe == []
    assert gezaehlt.count('themen') == 1
    # 4 Such-KI + 4 Schreiber, davon die Durchgaenge von Stufe 1 abgezogen = 6 zusaetzliche
    assert gezaehlt.count(ws.ADAPTER_PROFIL_NUR_WEB) + gezaehlt.count(ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE) - 2 == 6


def test_e8_b7_rotation_bleibt_in_der_kandidatenliste(fake):
    original = fake.adapter

    def adapter(argv):
        if '--model' in argv and argv[argv.index('--model') + 1] == 'engine-a':
            return 2, json.dumps({'meta': {'run_status': 'run_error'}}), ''
        return original(argv)
    fake.adapter = adapter
    fake.schreiber_plan = ['leer'] * 4
    rc, _ = lauf(fake)
    assert rc == 1
    assert len(fake.calls) <= 2 * len(fake.data_calls)            # je Durchgang hoechstens die 2 Kandidaten
    assert len(fake.data_calls) == 1 + 4 + 4                      # Themen-KI, 4 x Such-KI, 4 x Schreiber


def test_e8_b3_such_ki_ausfall_teilbefund_im_fehlergrund(fake):
    fake.failed.add(ws.ADAPTER_PROFIL_NUR_WEB)
    fake.schreiber_plan = ['leer'] * 4
    rc, out = lauf(fake)
    assert rc == 1
    assert out.count('Such-KI Teilbefund') >= 4


def test_e8_b8_trockenlauf_ohne_stufen(fake):
    fake.schreiber_plan = ['leer']
    output = []
    rc = ws.starten('newsfeed', True, root=fake.root, main_root=fake.root, aussen=fake,
                    heute=NOW.date(), ausgabe=output.append)
    out = '\n'.join(output)
    assert rc == 0
    assert fake.fenster_aufrufe == [None]
    assert 'Wenig los' in out and 'Stufe 1 · Fenster' in out
    gezaehlt = labels(fake)
    assert [gezaehlt.count(x) for x in ('themen', ws.ADAPTER_PROFIL_NUR_WEB,
                                         ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE)] == [1, 1, 1]
    assert fake.notion_profil_aufrufe == []
    assert not fake.laeufe


@pytest.mark.parametrize('deckel,erwartet', [([0, 5], True), ([0, 0], False)])
def test_e8_b10_feed_deckel_laut(fake, deckel, erwartet):
    fake.deckel = deckel
    fake.schreiber_plan = ['leer', 'ok']
    rc, out = lauf(fake)
    assert rc == 0
    zeile = 'Feed-Deckel: 5 Einträge über 20 je Quelle nicht gelesen (Stufe 2)'
    assert (zeile in out.replace('\\', '')) is erwartet
    if not erwartet:
        assert 'Feed-Deckel' not in out.replace('\\', '')


def test_e8_festes_skript_reicht_fenster_stunden_durch(tmp_path, monkeypatch):
    gesehen = []
    monkeypatch.setattr(ws, '_lauf', lambda argv, cwd, **kw:
                        gesehen.append(argv) or SimpleNamespace(returncode=0, stdout='{}', stderr=''))
    ws.Aussen(tmp_path).festes_skript(tmp_path / 'worker_newsfeed.py', False, fenster_stunden=72)
    ws.Aussen(tmp_path).festes_skript(tmp_path / 'worker_newsfeed.py', False)
    assert gesehen[0][gesehen[0].index('--fenster-stunden') + 1] == '72'
    assert '--fenster-stunden' not in gesehen[1]


# ---- #2585 W7-Fix2d: Zusatzfelder der Themen-Antwort werden ignoriert und laut gezaehlt ----

def test_fix2d_zusatzfelder_ignoriert_gemeldet_nie_weitergereicht(fake):
    t = themen()
    t['quellen'] = 'GEHEIM-ZUSATZ'
    t['hinweis'] = ['x']
    fake.responses = [json.dumps(t)]
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 2, 3]
    assert fake.daten['suchbegriffe'] == [{'suchbegriff': w, 'bekannt': False} for w in WORDS]
    assert not any(e['quelle'] == 'Websuche nicht gelaufen' for e in fake.daten['fehler'])
    zeilen = [e for e in fake.daten['fehler'] if e['quelle'] == 'Suchliste']
    assert len(zeilen) == 1 and zeilen[0]['grund'] == 'Themen-Antwort: 2 Zusatzfelder ignoriert: hinweis, quellen'
    assert 'GEHEIM-ZUSATZ' not in json.dumps(fake.daten, ensure_ascii=False)


def test_fix2d_pflichtfelder_fehlen_bleibt_fehler(fake):
    t = themen()
    del t['kontext']
    t['extra'] = 1
    fake.responses = [json.dumps(t), json.dumps(t)]
    rc, out = lauf(fake)
    assert rc == 0 and fake.steps == [0, 1, 1, 3]
    fehler = [e for e in fake.daten['fehler'] if e['quelle'] == 'Suchliste']
    assert len(fehler) == 1 and 'suchliste und kontext sind Pflicht' in fehler[0]['grund']
    # Diagnose: Schluessel der Antwort stehen zusaetzlich zum Rohtext-Anfang im Grund.
    assert 'Antwort-Schluessel: suchliste, extra' in fehler[0]['grund'] and 'Rohtext-Anfang: ' in fehler[0]['grund']


def test_fix2d_schluessel_diagnose_unit():
    assert ws._antwort_schluessel('nichts') == ''
    assert ws._antwort_schluessel('[1]') == ''
    assert ws._antwort_schluessel('{"a": 1, "b": 2}') == 'a, b'


def test_fix2d_zusatzfelder_namen_gekuerzt():
    namen = wn.zusatzfelder({'suchliste': [], 'kontext': 'k', **{'f%03d' % i: 1 for i in range(100)}})
    assert len(namen) == 100
    grund = wn.zusatzfelder_grund(namen)
    assert grund.startswith('Themen-Antwort: 100 Zusatzfelder ignoriert: f000, f001') and grund.endswith('...')
    assert len(grund) < 200
    assert wn.zusatzfelder({'suchliste': [], 'kontext': 'k'}) == [] and wn.zusatzfelder([]) == []
