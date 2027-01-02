"""KO-2: erfundene Daten, echte Form/CLI, gh ausschliesslich als Attrappe."""
import json
from time import perf_counter

import pytest
import ereignis as e


class Github:
    """Externe gh-Grenze; kein Netz, keine echten Kommentare."""
    def __init__(self):
        self.kommentare = []
        self.eltern = {}
        self.fassungen = {}
        self.schreibungen = 0

    def __call__(self, args, zeit=None, eingabe=None):
        assert zeit is None
        if args[:2] == ['api', 'graphql']:
            if any(a.startswith('nr=') for a in args):
                nr = int(next(a[3:] for a in args if a.startswith('nr=')))
                parent = self.eltern.get(nr)
                if parent is not None:
                    parent = {'repository': {'nameWithOwner': e._repo()}, **parent}
                return json.dumps({'data': {'repository': {'issue': {'parent': parent}}}}), None
            node = next(a[5:] for a in args if a.startswith('node='))
            nodes = self.fassungen.get(node, [])
            return json.dumps([{'data': {'node': {'userContentEdits': {
                'totalCount': len(nodes), 'nodes': nodes,
                'pageInfo': {'hasNextPage': False, 'endCursor': None}}}}}]), None
        path = args[1]
        nr = int(path.split('/issues/')[1].split('/')[0])
        if path.endswith('/comments') and '--method' in args:
            self.schreibungen += 1
            c = kommentar(json.loads(eingabe)['body'], len(self.kommentare) + 1, nr)
            self.kommentare.append(c)
            return json.dumps(c), None
        if path.endswith('/comments?per_page=100'):
            return json.dumps([[c for c in self.kommentare if c['ticket'] == nr]]), None
        if path.endswith('/parent'):
            return json.dumps(self.eltern.get(nr)), None
        return json.dumps({'comments': sum(c['ticket'] == nr for c in self.kommentare)}), None


def kommentar(body, nr=1, ticket=7):
    return {'id': nr, 'node_id': 'node' + str(nr), 'body': body, 'ticket': ticket,
            'created_at': '2026-12-25T10:00:%02dZ' % nr,
            'updated_at': '2026-12-25T10:00:%02dZ' % nr}


@pytest.fixture
def welt(monkeypatch, tmp_path):
    from test_ereignis_leser import datenbank
    path = datenbank(tmp_path, [('i1', 'muss nicht so vorsichtig sein', {})])
    monkeypatch.setenv('ORCA_AGENT_SESSION_ID', 's1')
    monkeypatch.setattr(e, 'journal_pfad', lambda: path)
    gh = Github()
    monkeypatch.setattr(e, '_gh', gh)
    # KO-4b: Modell-Grenze hier aus; den Abgleich selbst prueft test_ereignis_abgleich.py.
    monkeypatch.setattr(e, '_abgleich_beim_anhaengen', lambda *a: None, raising=False)
    return gh


def argv(*zusatz):
    return ['anhaengen', '7', '--gewicht', 'Auftrag mit Deutung',
            '--zitat', 'muss nicht so vorsichtig sein', '--rolle', 'Planer',
            '--lesart', 'Weniger technische Rueckfragen', '--gilt-fuer', '#7', *zusatz]


def text(welt, capsys, *zusatz):
    assert e.main(argv('--trocken', *zusatz)) == 0
    return capsys.readouterr().out.strip()


def test_beispiel_1_ereignis_traegt_zitat_fundstelle_und_getrennte_lesart(welt, capsys, monkeypatch):
    """RED: Ereigniswerkzeug fehlt; Beispiel 1 verliert Zitat und getrennte Lesart."""
    start = perf_counter()
    body = text(welt, capsys)
    print('anhaengen --trocken (Attrappe): %.6f s' % (perf_counter() - start))
    parsed = e.ereignis_parsen(body)
    assert not parsed['fehler']
    assert parsed['felder']['Hans (wörtlich)'] == 'muss nicht so vorsichtig sein'
    assert parsed['felder']['Fundstelle'].startswith('orca:s1#i1')
    assert parsed['felder']['Lesart Planer'] == 'Weniger technische Rueckfragen'
    assert welt.schreibungen == 0
    capsys.readouterr()
    lesung = e.ChatLesung(True, '', [
        e.Nachricht('i1', '2026-12-25T10:00:00Z', 'muss nicht so vorsichtig sein', True, 'unmarkiert'),
        e.Nachricht('i2', '2026-12-25T11:00:00Z', 'muss  nicht so\nvorsichtig sein', True, 'unmarkiert'),
        e.Nachricht('i3', '2026-12-25T12:00:00Z', 'muss nicht so vorsichtig sein', False, 'body.from')], 's1')
    monkeypatch.setattr(e, 'journal_lesen', lambda: lesung)
    assert e.main(argv('--trocken')) == 0
    output = capsys.readouterr()
    assert '2 Treffer' in output.err and '--item <item_id>' in output.err
    assert '#i2' in e.ereignis_parsen(output.out.strip())['felder']['Fundstelle']
    assert e.main(argv('--trocken', '--item', 'i1')) == 0
    output = capsys.readouterr()
    assert not output.err and '#i1' in e.ereignis_parsen(output.out.strip())['felder']['Fundstelle']


@pytest.mark.parametrize('feld', ['gewicht', 'zitat', 'rolle', 'lesart', 'gilt-fuer',
                                 'chat-auszug', 'aussenblick', 'rueckspiegelung',
                                 'gewicht-wert', 'ersetzt', 'secret',
                                 *['form:' + gewicht + ':' + feld for gewicht in e.GEWICHTE
                                   for feld in ('Kopf', 'Hans (wörtlich)', 'Fundstelle', 'Chat-Auszug',
                                                'Lesart Planer', 'Gilt für', 'Fingerabdruck')],
                                 'form:Idee:Außenblick', 'form:Idee:Rückspiegelung'])
def test_formfehler_schreibt_nichts(welt, capsys, feld):
    """RED: Fehlende Pflichtfelder/Gewicht/Ersetzt ohne Ziel gehen ungeprueft durch."""
    a = argv()
    if feld.startswith('form:'):
        _, gewicht, fehlt = feld.split(':')
        fields = {'Hans (wörtlich)': 'Probe', 'Fundstelle': 'orca:s1#i1 · 2026-12-25',
                  'Chat-Auszug': 'Probe', 'Lesart Planer': 'keine Deutung', 'Gilt für': '#7'}
        if gewicht == 'Idee':
            fields.update({'Außenblick': 'Probequelle', 'Rückspiegelung': 'Probe?'})
        if fehlt in fields:
            del fields[fehlt]
        body = e.ereignis_bauen(1, '2026-12-25', gewicht, fields)
        if fehlt == 'Kopf':
            body = body.replace('## Ereignis', '## Kaputt', 1)
        if fehlt == 'Fingerabdruck':
            body = body.rsplit('Fingerabdruck:', 1)[0].rstrip(' ·\\n')
        welt.kommentare = [kommentar(body)]
        assert e.ereignis_parsen(body)['fehler']
        assert e.main(['pruefen', '7', '--kommentar', '1']) == 2
        assert welt.schreibungen == 0
        return
    if feld == 'secret':
        # Erfundenes Muster, kein echter Zugang; Scan darf auch im Trockenlauf nichts ausgeben.
        geheim = 'ghp_' + 'Ab9Cd2' * 6
        a += ['--chat-auszug', geheim, '--trocken']
        assert e.main(a) == 2
        output = capsys.readouterr()
        assert geheim not in output.out + output.err and welt.schreibungen == 0
        return
    if feld in ('aussenblick', 'rueckspiegelung'):
        a[a.index('--gewicht') + 1] = 'Idee'
        anderes = 'rueckspiegelung' if feld == 'aussenblick' else 'aussenblick'
        a += ['--' + anderes, 'Probe']
    elif feld == 'chat-auszug':
        a += ['--chat-auszug', '']
    elif feld == 'gewicht-wert':
        a[a.index('--gewicht') + 1] = 'unbekannt'
    elif feld == 'ersetzt':
        a += ['--ersetzt', 'E99']
    else:
        i = a.index('--' + feld)
        del a[i:i+2]
    assert e.main(a) == 2
    assert welt.schreibungen == 0
    assert capsys.readouterr().err


@pytest.mark.parametrize('gewicht,option,wert,lesart,erlaubt', [
    *[(gewicht, option, wert, 'keine Deutung', False)
      for gewicht in ('Kleinigkeit', 'Auftrag mit Deutung')
      for option in ('--aussenblick', '--rueckspiegelung') for wert in ('Probe', '')],
    ('Kleinigkeit', '--chat-auszug', 'Vorlauf Probeauftrag Nachlauf', 'keine Deutung', False),
    ('Kleinigkeit', '--chat-auszug', ' Probeauftrag ', 'keine Deutung', False),
    ('Kleinigkeit', '--chat-auszug', 'Probeauftrag', 'keine Deutung', True),
    ('Kleinigkeit', '--chat-auszug', 'Vorlauf Probeauftrag Nachlauf', 'Eigene Lesart', True),
    ('Idee', '--aussenblick', 'Probequelle', 'Eigene Lesart', True),
])
def test_nicht_passende_option_wird_abgewiesen(
        welt, monkeypatch, capsys, gewicht, option, wert, lesart, erlaubt):
    """Formfehler vor Journal/GitHub; erlaubte Eingaben bleiben verlustfrei."""
    nachricht = 'Vorlauf Probeauftrag Nachlauf'
    lesungen = []

    def journal():
        lesungen.append(True)
        return e.ChatLesung(True, '', [e.Nachricht(
            'probe-id', '2026-12-25T10:00:00Z', nachricht, True, 'unmarkiert')], 's1')

    monkeypatch.setattr(e, 'journal_lesen', journal)
    a = argv(option, wert)
    for flag, inhalt in (('--gewicht', gewicht), ('--zitat', 'Probeauftrag'), ('--lesart', lesart)):
        a[a.index(flag) + 1] = inhalt
    if gewicht == 'Idee':
        a += ['--rueckspiegelung', 'Probefrage']
    assert e.main(a) == (0 if erlaubt else 2)
    out = capsys.readouterr()
    if erlaubt:
        assert welt.schreibungen == 1
        felder = e.ereignis_parsen(welt.kommentare[0]['body'])['felder']
        if option == '--chat-auszug':
            assert felder['Chat-Auszug'] == wert
        else:
            assert felder['Außenblick'] == wert
    else:
        assert not out.out and 'nichts geschrieben' in out.err
        assert option in out.err and gewicht in out.err
        assert welt.schreibungen == 0 and not welt.kommentare
        assert not lesungen


@pytest.mark.parametrize('zustand', ['journal', 'rueckfall-treffer', 'rueckfall-ohne', 'rueckfall-unlesbar'])
@pytest.mark.parametrize('gewicht', [*e.GEWICHTE, 'Anhebung'])
@pytest.mark.parametrize('option', [
    'basis', 'frei', 'item-passend', 'item-falsch', 'item-frei', 'item-leer',
    'item-anderer-text', 'item-maschine', 'auszug', 'ersetzt',
    'aussenblick', 'rueckspiegelung', 'trocken'])
def test_keine_option_geht_still_verloren(welt, monkeypatch, capsys, zustand, gewicht, option):
    """RED: freie Fundstelle und nicht belegte Kennung verschwinden im Rueckfall."""
    zitat = 'Probeauftrag'
    frei = 'Probechat · 2026-12-25 · Planer'
    nachrichten = [e.Nachricht('probe-id', '2026-12-25', zitat, True, 'unmarkiert'),
                  e.Nachricht('andere-id', '2026-12-25', 'Anderer Probetext', True, 'unmarkiert'),
                  e.Nachricht('maschinen-id', '2026-12-25', zitat, False, 'Marke')]
    journal = e.ChatLesung(zustand == 'journal', 'Chat nicht prüfbar: Probe',
                          nachrichten if zustand == 'journal' else [], 's1')
    monkeypatch.setattr(e, 'journal_lesen', lambda: journal)
    rueckfall_aufrufe = []

    def rueckfall(sitzung):
        rueckfall_aufrufe.append(sitzung)
        return e.ChatLesung(False, 'Rückfall: synthetische Probe',
                            nachrichten if zustand == 'rueckfall-treffer' else [], sitzung)

    monkeypatch.setattr(e, 'zitat_rueckfall', rueckfall)
    # Vorhandenes gueltiges Ersetzt-Ziel, ausschliesslich an der GitHub-Attrappe.
    fields = {'Hans (wörtlich)': 'Probe', 'Fundstelle': 'Probechat', 'Chat-Auszug': 'Probe',
              'Lesart Planer': 'keine Deutung', 'Gilt für': '#7'}
    welt.kommentare = [kommentar(e.ereignis_bauen(1, '2026-12-25', 'Kleinigkeit', fields))]
    a = argv()
    for flag, wert in (('--zitat', zitat), ('--rolle', 'Proberolle'),
                       ('--lesart', 'keine Deutung' if gewicht == 'Kleinigkeit' else 'Probelesart'),
                       ('--gilt-fuer', 'Vorhaben'),
                       ('--gewicht', 'Kleinigkeit' if gewicht == 'Anhebung' else gewicht)):
        a[a.index(flag) + 1] = wert
    if gewicht == 'Idee':
        a += ['--aussenblick', 'Probequelle', '--rueckspiegelung', 'Probefrage']
    ohne_treffer = zustand in ('rueckfall-ohne', 'rueckfall-unlesbar')
    if ohne_treffer or option in ('frei', 'item-frei'):
        a += ['--fundstelle-frei', frei]
    kennung = {'item-passend': 'probe-id', 'item-falsch': 'fehlt-id',
               'item-frei': 'fehlt-id', 'item-leer': '',
               'item-anderer-text': 'andere-id', 'item-maschine': 'maschinen-id'}.get(option)
    if kennung is not None:
        a += ['--item', kennung]
    if option == 'auszug':
        a += ['--chat-auszug', zitat]
    if option == 'ersetzt':
        a += ['--ersetzt', 'E1']
    if option in ('aussenblick', 'rueckspiegelung') and gewicht != 'Idee':
        a += ['--' + option, 'Zusatzprobe']
    if option == 'trocken':
        a += ['--trocken']
    falsche_kennung = kennung is not None and (kennung != 'probe-id' or ohne_treffer)
    freie_abgewiesen = '--fundstelle-frei' in a and not ohne_treffer
    falsches_gewicht = option in ('aussenblick', 'rueckspiegelung') and gewicht != 'Idee'
    abgewiesen = falsche_kennung or freie_abgewiesen or falsches_gewicht
    assert e.main(a) == (2 if abgewiesen else 0)
    out = capsys.readouterr()
    assert welt.schreibungen == (0 if abgewiesen or option == 'trocken' else 1)
    if abgewiesen:
        assert not out.out
        assert zitat not in out.err and 'Anderer Probetext' not in out.err
        if falsches_gewicht:
            assert '--' + option in out.err
        elif falsche_kennung:
            assert '--item' in out.err and 'Kennung' in out.err
        else:
            assert '--fundstelle-frei' in out.err
            if zustand == 'rueckfall-treffer':
                assert 'maschinell gefunden' in out.err
        assert len(welt.kommentare) == 1
    else:
        body = out.out.strip() if option == 'trocken' else welt.kommentare[-1]['body']
        parsed = e.ereignis_parsen(body)
        assert not parsed['fehler'] and parsed['nummer'] == 2
        assert parsed['gewicht'] == ('Auftrag mit Deutung' if gewicht == 'Anhebung' else gewicht)
        felder = parsed['felder']
        assert felder['Hans (wörtlich)'] == zitat and felder['Chat-Auszug'] == zitat
        assert felder['Lesart Proberolle'] == ('keine Deutung' if gewicht == 'Kleinigkeit' else 'Probelesart')
        assert felder['Gilt für'] == 'Vorhaben'
        if ohne_treffer:
            assert felder['Fundstelle'] == frei + ' (nicht maschinell prüfbar)'
        else:
            assert ('#' if zustand == 'journal' else '~') + 'probe-id' in felder['Fundstelle']
        if option == 'ersetzt':
            assert felder['Ersetzt'] == 'E1'
        if gewicht == 'Idee':
            assert felder['Außenblick'] == 'Probequelle' and felder['Rückspiegelung'] == 'Probefrage'
        if gewicht == 'Anhebung':
            assert 'angehoben' in out.err
    assert len(rueckfall_aufrufe) <= 1


@pytest.mark.parametrize('rueckfall', [False, True])
@pytest.mark.parametrize('explizit', [False, True])
@pytest.mark.parametrize('zitat,nachricht,erlaubt', [
    *[('1', t, False) for t in ('KO-1', '1-KO', '#1', '1#KO', 'KO/1', '1/KO',
                               'KO_1', '1_KO', '1.5', '5.1', '1,5', '5,1',
                               '1:5', '5:1', 'x1', '1x')],
    *[('1', t, True) for t in ('1', '1.', '1, dann', '(1)', 'KO- 1', '1 -KO',
                              'KO-1 und (1)', '#1 und 1.', '1.5 und 1, dann')],
    ('ja', 'ja, mach', True), ('ja', 'bejaht', False), ('ja', 'KO-ja', False),
    ('KO-1', 'KO-1', True), ('1.5', '1.5', True),
])
def test_kurzes_zitat_trifft_nicht_in_kennung_oder_zahl(
        welt, monkeypatch, capsys, rueckfall, explizit, zitat, nachricht, erlaubt):
    """RED: Kennungs-/Zahlenteile werden als allein stehende Hans-Antwort versandt."""
    lesung = e.ChatLesung(not rueckfall, 'Chat nicht prüfbar: Probe', [
        e.Nachricht('probe-id', '2026-12-25', nachricht, True, 'unmarkiert')], 's1')
    monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(
        False, 'Chat nicht prüfbar: Probe', [], 's1') if rueckfall else lesung)
    monkeypatch.setattr(e, 'zitat_rueckfall', lambda sitzung: lesung)
    a = argv()
    a[a.index('--zitat') + 1] = zitat
    if explizit:
        a += ['--chat-auszug', nachricht]
    assert e.main(a) == (0 if erlaubt else 2)
    out = capsys.readouterr()
    assert welt.schreibungen == int(erlaubt)
    if erlaubt:
        felder = e.ereignis_parsen(welt.kommentare[-1]['body'])['felder']
        assert felder['Hans (wörtlich)'] == zitat and felder['Chat-Auszug'] == nachricht
        # Auch das automatische Fenster muss ein spaeteres gueltiges Vorkommen nehmen.
        lang = 'KO-' + zitat + ' ' + 'Vorlauf ' * 100 + '(' + zitat + ')' + ' Nachlauf' * 100
        fenster = e._auszug_fenster(lang, zitat)
        assert '(' + zitat + ')' in fenster and len(fenster) <= e.AUSZUG_MAX
    else:
        assert not out.out and not welt.kommentare
        assert out.err


@pytest.mark.parametrize('rueckfall', [False, True])
@pytest.mark.parametrize('explizit', [False, True])
@pytest.mark.parametrize('zitat,nachricht', [
    *[('Probeauftrag', nachricht)
      for ende in ('a', '7', '_', '-')
      for trenner in ('\n', '\r\n', '\t', ' ')
      for nachricht in ('Vorlauf' + ende + trenner + 'Probeauftrag',
                        'Probeauftrag' + trenner + 'Nachlauf' + ende)],
    ('fertig.', 'fertig.Und'), ('(1)', 'Punkt(1)'),
    ('fertig.', 'Vorlauf\nfertig.Und'), ('(1)', 'Punkt(1)\nNachlauf'),
])
def test_zitat_an_zeilengrenze_und_mit_satzzeichen_wird_gefunden(
        welt, monkeypatch, capsys, tmp_path, rueckfall, explizit, zitat, nachricht):
    """RED: Zeilenrandschluss und Satzzeichen verwerfen wirklich vorhandene Zitate."""
    from test_ereignis_leser import datenbank

    if rueckfall:
        monkeypatch.setattr(e, 'journal_pfad', lambda: tmp_path / 'fehlt.db')
        monkeypatch.setattr(e, 'orca_lauf', lambda args: (0, json.dumps({
            'ok': True, 'result': {'entries': [
                {'kind': 'message', 'role': 'user', 'text': nachricht}]}}), ''))
    else:
        ordner = tmp_path / 'zeilengrenze'
        ordner.mkdir()
        pfad = datenbank(ordner, [('zeilen-id', nachricht, {})])
        monkeypatch.setattr(e, 'journal_pfad', lambda: pfad)
    a = argv()
    a[a.index('--zitat') + 1] = zitat
    if explizit:
        a += ['--chat-auszug', nachricht]
    assert e.main(a) == 0
    capsys.readouterr()
    assert welt.schreibungen == 1
    gelesen = e.ereignis_parsen(welt.kommentare[0]['body'])
    assert not gelesen['fehler']
    assert gelesen['felder']['Hans (wörtlich)'] == zitat
    assert gelesen['felder']['Chat-Auszug'] == nachricht
    assert ('orca:s1~' if rueckfall else 'orca:s1#zeilen-id') in gelesen['felder']['Fundstelle']
    assert gelesen['felder']['Lesart Planer'] == 'Weniger technische Rueckfragen'
    assert e.main(['pruefen', '7', '--kommentar', '1']) == 0
    assert capsys.readouterr().out.strip() == 'gültig'


@pytest.mark.parametrize('rueckfall', [False, True])
def test_mehrere_treffer_nennen_ihre_kennungen(welt, monkeypatch, capsys, rueckfall):
    """Trefferliste gibt Texte nie aus, Kennungen dagegen in Reihenfolge."""
    import hashlib

    texte = ['Vorlauf Probeauftrag Nachlauf A', 'Vorlauf Probeauftrag Nachlauf B',
             'Vorlauf Probeauftrag Nachlauf C']
    if rueckfall:
        monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(
            False, 'Chat nicht prüfbar: synthetische Probe', [], 's1'))
        monkeypatch.setattr(e, 'orca_lauf', lambda args: (0, json.dumps({
            'ok': True, 'result': {'entries': [
                {'kind': 'message', 'role': 'user', 'text': t} for t in texte]}}), ''))
        ids = [hashlib.sha256(t.encode('utf-8')).hexdigest()[:12] for t in texte]
        # Im Rueckfall gibt es nur das Abrufdatum; Gleichstand behaelt Eintragsfolge.
        class Uhr(e.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 25)

        monkeypatch.setattr(e, 'datetime', Uhr)
        zeiten = ['2026-12-25'] * 3
        gewaehlt = ids[-1]
        marker = '~'
    else:
        ids = ['probe-alt', 'probe-mitte', 'probe-neu']
        zeiten = ['2026-12-25T09:00:00+00:00', '2026-12-25T10:00:00+00:00',
                  '2026-12-25T11:00:00+00:00']
        nachrichten = [e.Nachricht(i, z, t, True, 'unmarkiert')
                       for i, z, t in zip(ids, zeiten, texte)]
        monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(
            True, '', [nachrichten[2], nachrichten[0], nachrichten[1]], 's1'))
        gewaehlt = ids[-1]
        marker = '#'
    a = argv('--trocken')
    a[a.index('--zitat') + 1] = 'Probeauftrag'
    assert e.main(a) == 0
    out = capsys.readouterr()
    zeilen = out.err.splitlines()
    hinweis = '3 Treffer, jüngste Nachricht gewählt; gezielt mit --item <item_id>'
    assert hinweis in zeilen
    liste = zeilen[zeilen.index(hinweis) + 1:]
    assert liste == [f'{i} · {z}' + (' · gewählt' if i == gewaehlt else '')
                     for i, z in zip(ids, zeiten)]
    assert all(t not in out.err for t in texte)
    assert 'Probeauftrag' not in out.err
    assert marker + gewaehlt in e.ereignis_parsen(out.out.strip())['felder']['Fundstelle']
    assert welt.schreibungen == 0
    # Jede angezeigte Kennung ist wirklich ueber den unveraenderten --item-Pfad waehlbar.
    for kennung, nachricht in zip(ids, texte):
        assert e.main([*a, '--item', kennung]) == 0
        einzeln = capsys.readouterr()
        felder = e.ereignis_parsen(einzeln.out.strip())['felder']
        assert marker + kennung in felder['Fundstelle']
        assert felder['Chat-Auszug'] == nachricht
        assert 'Treffer' not in einzeln.err


@pytest.mark.parametrize('zitat', ['nie gesagt', 'Muss nicht', 'ja', 'beja'])
def test_zitat_nie_gefallen_exit_2(welt, capsys, zitat, monkeypatch):
    """RED: Nicht vorkommendes, falsch grosses oder im Wort liegendes Zitat wird akzeptiert."""
    if zitat in ('ja', 'beja'):
        monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(True, '', [
            e.Nachricht('i1', '2026-12-25T10:00:00Z', 'Jahr und bejaht', True, 'unmarkiert')], 's1'))
    a = argv()
    a[a.index('--zitat') + 1] = zitat
    assert e.main(a) == 2
    assert 'Zitat nicht im eigenen Chat gefunden' in capsys.readouterr().err
    assert welt.schreibungen == 0


def test_fundstelle_frei_nur_bei_nicht_pruefbarem_chat(welt, capsys, monkeypatch):
    """RED: Freitext kann einen pruefbaren Chat umgehen."""
    a = argv('--fundstelle-frei', 'Probechat · 2026-12-25 · Planer', '--trocken')
    assert e.main(a) == 2
    capsys.readouterr()
    monkeypatch.delenv('ORCA_AGENT_SESSION_ID')
    assert e.main(a) == 0
    out = capsys.readouterr()
    assert '(nicht maschinell prüfbar)' in out.out
    assert 'Chat nicht prüfbar' in out.err
    assert welt.schreibungen == 0


def test_kleinigkeit_mit_deutung_wird_angehoben(welt, capsys):
    """RED: Kleinigkeit umgeht mit Deutung die gewichtigere Form."""
    a = argv('--trocken')
    a[a.index('--gewicht') + 1] = 'Kleinigkeit'
    assert e.main(a) == 0
    out = capsys.readouterr()
    assert 'angehoben' in out.err
    assert e.ereignis_parsen(out.out.strip())['gewicht'] == 'Auftrag mit Deutung'
    a[a.index('--lesart') + 1] = 'keine Deutung'
    assert e.main(a) == 0
    body = capsys.readouterr().out.strip().split('\n\n<!--')[0]
    assert len(body.splitlines()) == 1
    assert not e.ereignis_parsen(body)['fehler']


def test_auszug_wird_sichtbar_gekuerzt(welt, capsys, monkeypatch):
    """RED: Lange Auszuege werden abgelehnt oder unsichtbar abgeschnitten."""
    # #5614 Nachbesserung 5 Punkt 3: explizite Auszuege muessen nun das Zitat tragen;
    # die Kuerzungspruefung bleibt erhalten, die Eingabe erfuellt den neuen Vertrag.
    auszug = 'muss nicht so vorsichtig sein ' + 'x' * 701
    monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(True, '', [
        e.Nachricht('i1', '2026-12-25T10:00:00Z', auszug, True, 'unmarkiert')], 's1'))
    parsed = e.ereignis_parsen(text(welt, capsys, '--chat-auszug', auszug))
    assert parsed['felder']['Chat-Auszug'] == auszug[:599] + '…'
    assert '#i1' in parsed['felder']['Fundstelle']


@pytest.mark.parametrize('art', ['ohne-zitat', 'teilwort', 'teilwort-nachricht', 'fenster'])
def test_auszug_enthaelt_das_zitat(welt, monkeypatch, capsys, art):
    """RED: Auszug ohne Zitat/mit Teilwort wird akzeptiert; Kuerzung verliert Zitat."""
    zitat = 'Erfundene Probe'
    auszug = {'ohne-zitat': 'Anderer Kontext', 'teilwort': 'Erfundene Proben',
              'teilwort-nachricht': zitat,
              'fenster': 'Vorlauf ' * 100 + zitat + ' Nachlauf' * 100}[art]
    nachricht = ('x' + auszug + 'n ' + zitat + 'n' if art == 'teilwort-nachricht'
                 else auszug + ' ' + zitat)
    if art == 'teilwort-nachricht':
        # Das Zitat hat einen echten Treffer, der laengere Auszug nur Teilwort-Treffer.
        zitat = 'Erfundene'
    monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(True, '', [
        e.Nachricht('i1', '2026-12-25T10:00:00Z', nachricht, True, 'unmarkiert')], 's1'))
    a = argv('--chat-auszug', auszug, '--trocken')
    a[a.index('--zitat') + 1] = zitat
    assert e.main(a) == (0 if art == 'fenster' else 2)
    out = capsys.readouterr()
    assert welt.schreibungen == 0
    if art == 'fenster':
        fenster = e.ereignis_parsen(out.out.strip())['felder']['Chat-Auszug']
        assert zitat in fenster and len(fenster) <= 600
        assert fenster.startswith('…') and fenster.endswith('…')
    else:
        assert not out.out and 'Auszug' in out.err


@pytest.mark.parametrize('stabil_ab', [2, 3, None])
def test_gleichzeitiger_fremder_kommentar_wird_nachgelesen(welt, monkeypatch, capsys, stabil_ab):
    """RED: Gleichzeitiger fremder Kommentar verursacht statt Nachlesen einen Fehlalarm."""
    anzahl_abrufe = []
    def gh(args, zeit=None, eingabe=None):
        if args[1].endswith('/issues/7'):
            anzahl_abrufe.append(1)
            if stabil_ab is None or len(anzahl_abrufe) < stabil_ab:
                return json.dumps({'comments': 0}), None
            return json.dumps({'comments': 1}), None
        return welt(args, zeit, eingabe)
    welt.kommentare = [kommentar('Erfundener fremder Kommentar')]
    monkeypatch.setattr(e, '_gh', gh)
    assert e.main(argv('--trocken')) == (1 if stabil_ab is None else 0)
    out = capsys.readouterr()
    assert len(anzahl_abrufe) == (3 if stabil_ab is None else stabil_ab)
    assert welt.schreibungen == 0
    if stabil_ab is None:
        assert not out.out and 'nicht vollständig lesbar' in out.err
    else:
        assert not out.err and not e.ereignis_parsen(out.out.strip())['fehler']


def test_widerspruechliche_frueheste_fassungen_sind_unbestimmbar(welt, capsys):
    """RED: Gleicher fruehester Zeitpunkt mit anderem Text waehlt beliebige Erstfassung."""
    body = text(welt, capsys)
    c = kommentar(body)
    c['updated_at'] = '2026-12-26T10:00:00Z'
    welt.kommentare = [c]
    welt.fassungen[c['node_id']] = [
        {'editedAt': c['created_at'], 'diff': body},
        {'editedAt': c['created_at'], 'diff': 'Erfundene andere Fassung'}]
    assert e.erstfassung_lesen(c) is None
    assert e.main(['lesen', '7', '--json']) == 0
    out = capsys.readouterr()
    assert 'bearbeitet, Erstfassung nicht abrufbar' in out.err
    assert not json.loads(out.out)[0]['gueltig']


def test_kopf_und_abrufdatum_sind_oertlich(welt, monkeypatch, capsys):
    """RED: UTC-Datum weicht am Tageswechsel vom oertlichen Datum ab."""
    from datetime import datetime, timedelta, timezone
    class Uhr(datetime):
        @classmethod
        def now(cls, tz=None):
            lokal = cls(2026, 12, 26, 0, 30, tzinfo=timezone(timedelta(hours=2)))
            return lokal.replace(tzinfo=None) if tz is None else lokal.astimezone(tz)
    monkeypatch.setattr(e, 'datetime', Uhr)
    body = text(welt, capsys)
    assert body.startswith('## Ereignis E1 · 2026-12-26 ·')
    monkeypatch.setattr(e, 'orca_lauf', lambda args: (0, json.dumps({
        'ok': True, 'result': {'entries': [
            {'kind': 'message', 'role': 'user', 'text': 'Erfundene Probe'}]}}), ''))
    lesung = e.zitat_rueckfall('s1')
    assert len(lesung.nachrichten) == 1
    assert lesung.nachrichten[0].zeitpunkt == '2026-12-26'


@pytest.mark.parametrize('rennen', ['normal', 'rennen', 'unvollstaendig'])
@pytest.mark.parametrize('zitat', ['muss nicht so vorsichtig sein', 'ja · Fundstelle: „zwei“\n"drei"'])
def test_schreiben_und_lesen_ergeben_dasselbe(welt, monkeypatch, capsys, zitat, rennen):
    """RED: Feldtrenner, Quotes oder Umbruch zerlegen das woertliche Zitat beim Ruecklesen."""
    nachricht = e.Nachricht('i1', '2026-12-25T10:00:00+00:00', zitat, True, 'unmarkiert')
    monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(True, '', [nachricht], 's1'))
    a = argv()
    a[a.index('--zitat') + 1] = zitat
    if rennen == 'unvollstaendig':
        def unvollstaendig(args, zeit=None, eingabe=None):
            if args[1].endswith('/issues/7'):
                return json.dumps({'comments': 2}), None
            return welt(args, zeit, eingabe)
        monkeypatch.setattr(e, '_gh', unvollstaendig)
        assert e.main(a) == 1
        assert welt.schreibungen == 0
        assert 'nicht vollständig lesbar' in capsys.readouterr().err
        return
    if rennen == 'rennen':
        def gh(args, zeit=None, eingabe=None):
            antwort = welt(args, zeit, eingabe)
            if '--method' in args:
                vorher = kommentar(welt.kommentare[0]['body'], nr=99)
                vorher['created_at'] = vorher['updated_at'] = '2026-12-25T09:00:00Z'
                welt.kommentare.append(vorher)
            return antwort
        monkeypatch.setattr(e, '_gh', gh)
        assert e.main(a) == 1
        assert 'E1 doppelt vergeben, erneut anhängen' in capsys.readouterr().err
        events = e.ereignisse_lesen(7)
        assert events[0]['gueltig'] and not events[1]['gueltig']
        return
    assert e.main(a) == 0
    assert welt.schreibungen == 1
    event = e.ereignis_parsen(welt.kommentare[0]['body'])
    assert not event['fehler']
    assert event['felder']['Hans (wörtlich)'] == zitat
    assert e.main(['pruefen', '7', '--kommentar', '1']) == 0
    capsys.readouterr()
    assert e.main(['lesen', '7', '--json']) == 0
    assert json.loads(capsys.readouterr().out)[0]['felder'] == event['felder']


@pytest.mark.parametrize('art', ['hash-falsch', 'neu-gehasht', 'kopf-weg', 'nummer'])
def test_bearbeitung_ist_laut_ungueltig_erstfassung_gilt(welt, capsys, art):
    """RED: Neu gehashte Bearbeitung ueberschreibt die Erstfassung still, auch ohne Kopf."""
    alt = text(welt, capsys)
    neu = alt.replace('Weniger', 'Mehr')
    if art == 'neu-gehasht':
        fields = e.ereignis_parsen(neu)['felder']
        del fields['Fingerabdruck']
        neu = e.ereignis_bauen(1, '2026-12-25', 'Auftrag mit Deutung', fields)
    elif art == 'kopf-weg':
        neu = 'Nur noch ein anderer Kommentar'
    elif art == 'nummer':
        neu = neu.replace('E1', 'E9', 1)
    welt.kommentare = [kommentar(neu)]
    welt.kommentare[0]['updated_at'] = '2026-12-26T10:00:00Z'
    welt.fassungen['node1'] = [{'editedAt': '2026-12-25T10:00:01Z', 'diff': alt}]
    assert e.main(['lesen', '7', '--json']) == 0
    out = capsys.readouterr()
    event = json.loads(out.out)[0]
    assert 'ungültig' in out.err
    assert event['massgebliche_erstfassung']['felder']['Lesart Planer'].startswith('Weniger')
    assert not event['gueltig']
    assert e.main(['pruefen', '7', '--kommentar', '1']) == 2


def test_bearbeitung_ohne_abrufbare_erstfassung_laut(welt, capsys):
    """RED: Fehlender Bearbeitungsverlauf wird als gueltig oder still behandelt."""
    body = text(welt, capsys)
    welt.kommentare = [kommentar(body)]
    welt.kommentare[0]['updated_at'] = '2026-12-26T10:00:00Z'
    assert e.main(['lesen', '7']) == 0
    assert 'bearbeitet, Erstfassung nicht abrufbar' in capsys.readouterr().err


def test_entfernter_kopf_ohne_erstfassung_wird_laut_gemeldet(welt, capsys):
    """RED: Zwei kopflose Bearbeitungen verschwinden ohne Verlauf still aus lesen."""
    body = text(welt, capsys)
    welt.kommentare = [kommentar(body), kommentar('', nr=2),
                       kommentar('Ersetzt: E1', nr=3),
                       kommentar('Gewoehnlicher Kommentar, bearbeitet', nr=4)]
    for c in welt.kommentare[1:]:
        c['updated_at'] = '2026-12-26T10:00:00Z'
    welt.fassungen['node4'] = [{'editedAt': welt.kommentare[3]['created_at'],
                               'diff': 'Gewoehnlicher Kommentar, Erstfassung'}]
    mangel = ('bearbeitet, Erstfassung nicht abrufbar; '
              'ob es ein Ereignis war, ist unbekannt')

    assert e.main(['lesen', '7', '--json']) == 0
    out = capsys.readouterr()
    events = json.loads(out.out)
    assert [ev['kommentar'] for ev in events] == [1, 2, 3]
    assert events[0]['gueltig'] and events[0]['unbestimmt'] is False
    assert events[0]['ersetzt_durch'] is None
    for ev in events[1:]:
        assert ev['nummer'] is None and not ev['gueltig']
        assert ev['unbestimmt'] is True
        assert ev['massgebliche_erstfassung'] is None
        assert ev['ersetzt_durch'] is None
        assert ev['fehler'] == [mangel]
        assert f'Kommentar {ev["kommentar"]} ungültig: {mangel}' in out.err
    assert len(out.err.splitlines()) == 2
    assert 'doppelt' not in out.err

    assert e.main(['lesen', '7']) == 0
    out = capsys.readouterr()
    assert out.out.count('#7 unbestimmt · ungültig') == 2
    assert '#7 E1 · gültig' in out.out and 'ENone' not in out.out
    assert len(out.err.splitlines()) == 2

    # Nur die externe gh-Grenze schreibt in die Attrappe, nie einen echten Kommentar.
    assert e.main(argv()) == 0
    out = capsys.readouterr()
    assert welt.schreibungen == 1
    assert e.ereignis_parsen(welt.kommentare[-1]['body'])['nummer'] == 2
    for nr in (2, 3):
        assert f'Kommentar {nr} ungültig: {mangel}' in out.err
    assert len(out.err.splitlines()) == 2 and 'doppelt' not in out.err


def test_ersetzte_markiert_und_altform_gelesen(welt, capsys):
    """RED: Altform wird uebersehen, ungueltiges Ereignis ersetzt trotzdem."""
    welt.kommentare = [kommentar('## Entscheidung E4\nHans (wörtlich): „Probe“\n'
        'Fundstelle: claude:s#u\nEntschieden: Test\nOffen (Lesart Planer): nichts')]
    assert e.main(argv('--ersetzt', 'E4')) == 0
    # V7: Ausgabe des Schreib-Befehls vor dem getrennten JSON-Lesebefehl abholen.
    capsys.readouterr()
    assert e.main(['lesen', '7', '--json']) == 0
    events = json.loads(capsys.readouterr().out)
    assert events[0]['altform'] and events[0]['ersetzt_durch'] == 5
    assert events[1]['nummer'] == 5
    welt.kommentare[1]['body'] += ' kaputt'
    assert e.main(['lesen', '7', '--json']) == 0
    events = json.loads(capsys.readouterr().out)
    assert events[0]['ersetzt_durch'] is None


@pytest.mark.parametrize('offen', [True, False])
@pytest.mark.parametrize('datum', ['', ' · 20.12.'])
def test_altform_mit_datum_im_kopf_und_ohne_offen_zeile(welt, capsys, offen, datum):
    """RED: E4/E5-Altform mit Datum oder ohne freiwillige Offen-Zeile ist ungueltig."""
    body = ('## Entscheidung E4' + datum + '\nHans (wörtlich): „Erfundene Probe“\n'
            'Fundstelle: claude:probe#i1\nEntschieden: Erfundene Entscheidung')
    if offen:
        body += '\nOffen (Lesart Planer): nichts'
    welt.kommentare = [kommentar(body)]
    parsed = e.ereignis_parsen(body)
    assert parsed['altform'] and parsed['nummer'] == 4 and not parsed['fehler']
    assert e.main(['pruefen', '7', '--kommentar', '1']) == 0
    assert capsys.readouterr().out.strip() == 'gültig'
    assert e.main(['lesen', '7', '--json']) == 0
    assert json.loads(capsys.readouterr().out)[0]['gueltig']
    for pflicht in ('Hans (wörtlich): „Erfundene Probe“', 'Fundstelle: claude:probe#i1',
                    'Entschieden: Erfundene Entscheidung'):
        assert e.ereignis_parsen(body.replace('\n' + pflicht, ''))['fehler']


@pytest.mark.parametrize('gewicht', ['Kleinigkeit', 'Auftrag mit Deutung'])
def test_zitat_bleibt_im_kommentar_lesbar(welt, monkeypatch, capsys, gewicht):
    """RED: JSON-/Unicode-Escapes machen Quotes unlesbar statt nur Formzeichen zu schuetzen."""
    zitat = 'Erfundene „Probe“ mit "geraden" Quotes\\Pfad\n · Fundstelle: Ende\t\r'
    monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(True, '', [
        e.Nachricht('i1', '2026-12-25T10:00:00Z', zitat, True, 'unmarkiert')], 's1'))
    a = argv('--trocken')
    a[a.index('--zitat') + 1] = zitat
    a[a.index('--gewicht') + 1] = gewicht
    a[a.index('--lesart') + 1] = 'keine Deutung'
    assert e.main(a) == 0
    body = capsys.readouterr().out.strip('\n')
    # V7: Auftrag Nachbesserung 8 verlangt geschuetztes CR statt rohem CR;
    # sichtbare Darstellung und verlustfreies Ruecklesen bleiben Pflicht.
    lesbar = 'Erfundene \\„Probe\\“ mit "geraden" Quotes\\\\Pfad\\n · Fundstelle: Ende\t\\r'
    assert 'Hans (wörtlich): „' + lesbar + '“' in body
    assert 'Chat-Auszug: „' + lesbar + '“' in body
    assert r'\u201e' not in body and r'\u201c' not in body and r'\"' not in body
    parsed = e.ereignis_parsen(body)
    assert not parsed['fehler']
    assert parsed['felder']['Hans (wörtlich)'] == zitat
    assert parsed['felder']['Chat-Auszug'] == zitat
    assert welt.schreibungen == 0


@pytest.mark.parametrize('gewicht', ['Kleinigkeit', 'Auftrag mit Deutung', 'Idee'])
@pytest.mark.parametrize('freie_fundstelle', [False, True])
def test_zitat_loest_auf_github_nichts_aus(welt, monkeypatch, capsys, gewicht, freie_fundstelle):
    """RED: Erfundene Erwähnungen/HTML bleiben aktiv; Schutzzeichen gehen beim Lesen verloren."""
    probe = 'Probe @probe <span> <!-- verborgen --> \\< \\ @\u200bprobe \u200b \\\u200b'
    zitat = probe + ' „innen“'
    rolle = probe
    lesart = 'keine Deutung' if gewicht == 'Kleinigkeit' else probe
    fundstelle = probe + ' · 2026-12-25 · Probe'
    lesung = e.ChatLesung(not freie_fundstelle, 'Chat nicht prüfbar: Testattrappe', [
        e.Nachricht('i1', '2026-12-25T10:00:00Z', zitat, True, 'unmarkiert')], 's1')
    monkeypatch.setattr(e, 'journal_lesen', lambda: lesung)
    if freie_fundstelle:
        monkeypatch.setattr(e, 'zitat_rueckfall', lambda _: e.ChatLesung(
            False, 'Rückfall nicht prüfbar: Testattrappe', [], 's1'))
    a = argv('--chat-auszug', zitat)
    for flag, wert in [('--gewicht', gewicht), ('--zitat', zitat), ('--rolle', rolle), ('--lesart', lesart)]:
        a[a.index(flag) + 1] = wert
    if freie_fundstelle:
        a += ['--fundstelle-frei', fundstelle]
    if gewicht == 'Idee':
        a += ['--aussenblick', probe, '--rueckspiegelung', probe]
    assert e.main(a) == 0
    capsys.readouterr()
    assert welt.schreibungen == 1
    body = welt.kommentare[0]['body']
    # V7: Nur Freitext pruefen; die unveraenderte maschinelle Sitzungs-Endmarke ist HTML.
    from absender_vormerkung import marke_abtrennen
    form_body, _ = marke_abtrennen(body)
    for i, char in enumerate(form_body):
        if char == '@':
            assert form_body[i + 1:i + 2] == '\u200b'
        if char == '<':
            # HTML/Kommentare duerfen nicht beginnen: ungerade Zahl Schutz-Backslashes.
            davor = form_body[:i]
            assert (len(davor) - len(davor.rstrip('\\'))) % 2 == 1
    parsed = e.ereignis_parsen(body)
    assert not parsed['fehler']
    assert parsed['felder']['Hans (wörtlich)'] == zitat
    assert parsed['felder']['Chat-Auszug'] == zitat
    assert parsed['felder']['Lesart ' + rolle] == lesart
    if freie_fundstelle:
        assert parsed['felder']['Fundstelle'] == fundstelle + ' (nicht maschinell prüfbar)'
    if gewicht == 'Idee':
        assert parsed['felder']['Außenblick'] == probe
        assert parsed['felder']['Rückspiegelung'] == probe
    assert e.ereignisse_lesen(7)[0]['gueltig']
    alt = e.ereignis_parsen('## Entscheidung E4\nHans (wörtlich): „' + probe +
                            '“\nFundstelle: ' + probe + '\nEntschieden: ' + probe)
    assert not alt['fehler']
    assert alt['felder']['Hans (wörtlich)'] == probe
    assert alt['felder']['Fundstelle'] == alt['felder']['Entschieden'] == probe


@pytest.mark.parametrize('sichtbar_nach', [0, 1, 2, None])
def test_nachlesen_wartet_auf_den_eigenen_kommentar(welt, monkeypatch, capsys, sichtbar_nach):
    """RED: Vollstaendige, aber verzoegerte Liste fuehrt sofort zum Fehlalarm nach POST."""
    pausen, abrufe = [], []
    monkeypatch.setattr(e, 'sleep', pausen.append, raising=False)

    def gh(args, zeit=None, eingabe=None):
        result = welt(args, zeit, eingabe)
        if welt.schreibungen and '/comments?' in args[1]:
            abrufe.append(len(pausen))
            if sichtbar_nach is None or len(pausen) < sichtbar_nach:
                # Zaehlbeweis bleibt erfuellt, aber der eigene Kommentar fehlt noch.
                fremder = kommentar('Erfundener fremder Kommentar', nr=2)
                return json.dumps([[fremder]]), None
        return result

    monkeypatch.setattr(e, '_gh', gh)
    assert e.main(argv()) == (1 if sichtbar_nach is None else 0)
    out = capsys.readouterr()
    erwartet = 2 if sichtbar_nach is None else sichtbar_nach
    assert pausen == [1] * erwartet  # Auftragsgrenze: nur zwei Pausen zu je 1 s.
    assert abrufe == list(range(erwartet + 1))
    assert welt.schreibungen == 1
    if sichtbar_nach is None:
        assert 'E1 geschrieben, Kommentar 1, Nachprüfung fehlgeschlagen' in out.err
        assert 'Geschriebener Kommentar nicht nachlesbar' in out.err
    else:
        assert not out.err
        assert 'E1 angehängt, Kommentar 1' in out.out


@pytest.mark.parametrize('ort', ['umbruch', 'grenze', 'ausserhalb', 'zitat', 'lesart', 'auszug'])
@pytest.mark.parametrize('trocken', [False, True])
def test_geheimnis_im_rohtext_sperrt_den_versand(welt, monkeypatch, capsys, ort, trocken):
    """RED: Escape/Kuerzung verdeckt das synthetische Scanner-Muster vor dem Versand."""
    geheim = 'ghp_' + 'Ab9Cd2' * 6  # Erfunden, kein Zugang.
    zitat = 'Erfundene Probe'
    nachricht = zitat + '\n' + geheim
    a = argv(*(['--trocken'] if trocken else []))
    if ort == 'grenze':
        nachricht = zitat + ' ' + 'x' * (569 - len(zitat)) + ' ' + geheim
    elif ort == 'ausserhalb':
        a += ['--chat-auszug', zitat]
    elif ort == 'zitat':
        zitat = nachricht
    elif ort == 'lesart':
        nachricht = zitat
        a[a.index('--lesart') + 1] = geheim
    elif ort == 'auszug':
        a += ['--chat-auszug', nachricht]
    a[a.index('--zitat') + 1] = zitat
    monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(True, '', [
        e.Nachricht('i1', '2026-12-25T10:00:00Z', nachricht, True, 'unmarkiert')], 's1'))
    assert e.main(a) == 2
    out = capsys.readouterr()
    assert 'Geheimnis-Prüfung' in out.err
    assert geheim not in out.out + out.err and not out.out
    assert welt.schreibungen == 0


@pytest.mark.parametrize('fehler', ['post', 'antwort', 'nachlesen', 'fehlt'])
def test_schreibwirkung_wird_ehrlich_gemeldet(welt, monkeypatch, capsys, fehler):
    """RED: Fehlender POST-Beleg/Nachabruf verschweigt unbekannte bzw. erfolgte Wirkung."""
    # Die neue Produktpause wird hier ersetzt; dieser Test prueft nur die Schreibwirkung.
    monkeypatch.setattr(e, 'sleep', lambda _: None, raising=False)

    def gh(args, zeit=None, eingabe=None):
        if '--method' in args and fehler == 'post':
            return None, 'Erfundener Ausfall'
        result = welt(args, zeit, eingabe)
        if '--method' in args and fehler == 'antwort':
            return '{}', None
        if welt.schreibungen and '/comments?' in args[1]:
            if fehler == 'nachlesen':
                return '[[]]', None  # Issue-Zahl und Seiten passen nicht zusammen.
            if fehler == 'fehlt':
                c = dict(welt.kommentare[0], id=99)
                return json.dumps([[c]]), None
        return result
    monkeypatch.setattr(e, '_gh', gh)
    assert e.main(argv()) == 1
    out = capsys.readouterr()
    assert 'nichts geschrieben' not in out.err
    if fehler in ('post', 'antwort'):
        assert 'Wirkung unbekannt' in out.err and 'lesen 7' in out.err
    else:
        assert 'E1 geschrieben, Kommentar 1, Nachprüfung fehlgeschlagen' in out.err


@pytest.mark.parametrize('art', ['erfunden', 'leerraum', 'fenster'])
def test_auszug_stammt_aus_der_gefundenen_nachricht(welt, monkeypatch, capsys, art):
    """RED: Erfundenes Zitat-Umfeld oder ein Fenster fern vom Treffer wird uebernommen."""
    nachricht = 'Anfang ' * 150 + 'muss  nicht so\nvorsichtig sein' + ' Ende' * 200
    monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(True, '', [
        e.Nachricht('i1', '2026-12-25T10:00:00Z', nachricht, True, 'unmarkiert')], 's1'))
    extra = [] if art == 'fenster' else ['--chat-auszug', (
        'Erfundener Auftrag' if art == 'erfunden' else 'muss nicht so vorsichtig sein')]
    assert e.main(argv('--trocken', *extra)) == (2 if art == 'erfunden' else 0)
    out = capsys.readouterr()
    assert welt.schreibungen == 0
    if art == 'erfunden':
        assert not out.out and 'Auszug' in out.err
    else:
        auszug = e.ereignis_parsen(out.out.strip())['felder']['Chat-Auszug']
        assert 'muss nicht so vorsichtig sein' in ' '.join(auszug.split())
        if art == 'fenster':
            assert len(auszug) <= 600 and auszug.startswith('…') and auszug.endswith('…')
            assert auszug[1:-1] in nachricht


@pytest.mark.parametrize('original', ['notiz', 'fehlt', 'ungueltig'])
def test_bearbeiteter_kommentar_nimmt_keinem_ereignis_die_nummer(welt, capsys, original):
    """RED: Sichtbare Bearbeitung stiehlt E1; fehlerhafte Erstfassung verliert E5."""
    body = text(welt, capsys)
    welt.kommentare = [kommentar(body), kommentar(body, nr=2)]
    welt.kommentare[0]['updated_at'] = '2026-12-26T10:00:00Z'
    if original != 'fehlt':
        welt.fassungen['node1'] = [{'editedAt': welt.kommentare[0]['created_at'],
            'diff': 'Notiz' if original == 'notiz' else '## Ereignis E5 · fehlerhaft'}]
    assert e.main(['lesen', '7', '--json']) == 0
    out = capsys.readouterr()
    events = json.loads(out.out)
    assert events[0]['nummer'] == (5 if original == 'ungueltig' else None)
    assert not events[0]['gueltig'] and events[1]['gueltig']
    assert 'doppelt' not in out.err
    assert e.main(argv()) == 0
    capsys.readouterr()
    assert e.ereignis_parsen(welt.kommentare[-1]['body'])['nummer'] == (
        6 if original == 'ungueltig' else 2)


@pytest.mark.parametrize('befehl', ['lesen', 'pruefen', 'anhaengen'])
def test_github_ausfall_ist_kein_fehlender_verlauf(welt, monkeypatch, capsys, befehl):
    """RED: Netzwerkfehler im Verlauf wird als fehlende Erstfassung verschluckt."""
    welt.kommentare = [kommentar('Kopf entfernt')]
    welt.kommentare[0]['updated_at'] = '2026-12-26T10:00:00Z'
    def gh(args, zeit=None, eingabe=None):
        return (None, 'Ausfall') if args[:2] == ['api', 'graphql'] else welt(args, zeit, eingabe)
    monkeypatch.setattr(e, '_gh', gh)
    a = argv() if befehl == 'anhaengen' else [befehl, '7']
    if befehl == 'pruefen':
        a += ['--kommentar', '1']
    assert e.main(a) == 1
    out = capsys.readouterr()
    assert 'Erstfassung nicht abrufbar' not in out.err
    assert not out.out and welt.schreibungen == 0


@pytest.mark.parametrize('art', ['zitat', 'bearbeitet', 'altform'])
def test_ersetzt_ziel_wie_beim_leser(welt, capsys, art):
    """RED: Versand akzeptiert ein Schein-Ziel; Altform-Ersetzt kann den Leser abstuerzen."""
    body = text(welt, capsys)
    if art == 'altform':
        welt.kommentare = [kommentar('## Entscheidung E4\nHans (wörtlich): „Probe“\n'
            'Fundstelle: probe\nEntschieden: Probe\nErsetzt: E1 und E2')]
        assert e.main(['lesen', '7', '--json']) == 0
        out = capsys.readouterr()
        assert not json.loads(out.out)[0]['gueltig'] and 'Ersetzt ungültig' in out.err
        assert e.main(argv()) == 0  # Ein Formfehler blockiert nicht den ganzen Leser.
    else:
        welt.kommentare = [kommentar('Bericht\n## Ereignis E9 · Beispiel')]
        if art == 'bearbeitet':
            welt.kommentare[0]['body'] = body.replace('E1', 'E9', 1)
            welt.kommentare[0]['updated_at'] = '2026-12-26T10:00:00Z'
            welt.fassungen['node1'] = [{'editedAt': welt.kommentare[0]['created_at'], 'diff': body}]
        assert e.main(argv('--ersetzt', 'E9')) == 2
        assert welt.schreibungen == 0
        assert 'Ersetzt ohne vorhandenes Ziel' in capsys.readouterr().err
        if art == 'bearbeitet':
            assert e.main(argv('--ersetzt', 'E1')) == 0
            capsys.readouterr()
            assert e.ereignisse_lesen(7)[-1]['gueltig']


@pytest.mark.parametrize('zustand', ['geloescht', 'bearbeitet', 'kopf-weg'])
def test_nachfolger_bleibt_gueltig_wenn_ziel_verschwindet(welt, capsys, zustand):
    """RED: Verschwundener Vorgaenger macht einen unveraenderten Nachfolger ungueltig."""
    fields = {'Hans (wörtlich)': 'Erfundene Probe', 'Fundstelle': 'probe#1',
              'Chat-Auszug': 'Erfundene Probe', 'Lesart Planer': 'Probeauslegung',
              'Gilt für': '#7'}
    ziel = kommentar(e.ereignis_bauen(1, '2026-12-25', 'Auftrag mit Deutung', fields))
    nachfolger = kommentar(e.ereignis_bauen(2, '2026-12-25', 'Auftrag mit Deutung',
                                          {**fields, 'Ersetzt': 'E1'}), nr=2)
    welt.kommentare = [ziel, nachfolger]
    vorher = e.ereignisse_lesen(7)
    assert vorher[0]['ersetzt_durch'] == 2 and vorher[1]['gueltig']
    if zustand == 'geloescht':
        welt.kommentare = [nachfolger]
    else:
        ziel['updated_at'] = '2026-12-26T10:00:00Z'
        if zustand == 'kopf-weg':
            ziel['body'] = 'Erfundener bearbeiteter Kommentar'
    warnung = 'ersetztes E1 nicht auffindbar (gelöscht oder bearbeitet)'
    assert e.main(['lesen', '7', '--json']) == 0
    out = capsys.readouterr()
    events = json.loads(out.out)
    event = next(ev for ev in events if ev['nummer'] == 2)
    assert event['gueltig'] and event['fehler'] == []
    assert event['warnungen'] == [warnung] and warnung in out.err
    assert all(isinstance(ev['warnungen'], list) for ev in events)
    assert e.main(['pruefen', '7', '--kommentar', '2']) == 0
    out = capsys.readouterr()
    assert out.out.strip() == 'gültig' and warnung in out.err
    assert e.main(['lesen', '7']) == 0
    out = capsys.readouterr()
    assert '#7 E2 · gültig' in out.out and warnung in out.err
    assert e.main(argv('--ersetzt', 'E1')) == 2
    assert 'Ersetzt ohne vorhandenes Ziel' in capsys.readouterr().err
    assert welt.schreibungen == 0
    for unzulaessig in ('E2', 'E3'):
        welt.kommentare = [kommentar(e.ereignis_bauen(
            2, '2026-12-25', 'Auftrag mit Deutung', {**fields, 'Ersetzt': unzulaessig}), nr=2)]
        event = e.ereignisse_lesen(7)[0]
        assert not event['gueltig'] and event['fehler']
        assert event['warnungen'] == []


def test_doppelt_ersetztes_ziel_wird_laut_gemeldet(welt, capsys):
    """RED: Zwei gueltige Nachfolger bleiben still; letzter ueberschreibt den ersten."""
    fields = {'Hans (wörtlich)': 'Erfundene Probe', 'Fundstelle': 'probe#1',
              'Chat-Auszug': 'Erfundene Probe', 'Lesart Planer': 'Probeauslegung',
              'Gilt für': '#7'}
    welt.kommentare = [kommentar(e.ereignis_bauen(
        nr, '2026-12-25', 'Auftrag mit Deutung',
        fields if nr == 1 else {**fields, 'Ersetzt': 'E1'}), nr=nr) for nr in (1, 2, 3)]
    warnung = 'E1 mehrfach ersetzt: E2, E3'
    assert e.main(['lesen', '7', '--json']) == 0
    out = capsys.readouterr()
    events = json.loads(out.out)
    assert all(ev['gueltig'] and not ev['fehler'] for ev in events)
    assert events[1]['warnungen'] == events[2]['warnungen'] == [warnung]
    assert events[0]['warnungen'] == [] and events[0]['ersetzt_durch'] == 2
    assert out.err.count(warnung) == 2
    for nr in (2, 3):
        assert e.main(['pruefen', '7', '--kommentar', str(nr)]) == 0
        assert warnung in capsys.readouterr().err
    assert e.main(argv('--ersetzt', 'E1')) == 2
    out = capsys.readouterr()
    assert 'bereits durch E2 ersetzt' in out.err and not out.out
    assert welt.schreibungen == 0
    # Auch ein einzelner geltender Nachfolger sperrt erneutes Anhaengen.
    welt.kommentare = welt.kommentare[:2]
    assert e.main(argv('--ersetzt', 'E1')) == 2
    assert 'bereits durch E2 ersetzt' in capsys.readouterr().err
    assert welt.schreibungen == 0
    # Ungueltiger Text ohne belegte Erstfassung ersetzt kein Ziel.
    welt.kommentare[1]['body'] += ' kaputt'
    events = e.ereignisse_lesen(7)
    assert events[0]['ersetzt_durch'] is None
    assert all(ev['warnungen'] == [] for ev in events)


def test_nur_kopf_am_anfang_ist_ein_ereignis(welt, capsys):
    """RED: Wochenueberschrift und zitierte Koepfe erscheinen als Ereignisse/reservieren Nummern."""
    body = text(welt, capsys)
    welt.kommentare = [kommentar('## Ereignisse der Woche'),
        kommentar('Bericht\n' + body.replace('E1', 'E99', 1), nr=2),
        kommentar('## Entscheidung Eigenbau', nr=3),
        kommentar('\n\n' + body, nr=4)]
    assert e.main(['lesen', '7', '--json']) == 0
    out = capsys.readouterr()
    events = json.loads(out.out)
    assert len(events) == 1 and events[0]['nummer'] == 1 and events[0]['gueltig']
    assert not out.err
    assert e.main(argv()) == 0
    capsys.readouterr()
    assert e.ereignis_parsen(welt.kommentare[-1]['body'])['nummer'] == 2


def test_vorfahre_in_fremdem_repo_bricht_laut_ab(welt, capsys):
    """RED: Gleiche Issue-Nummer im fremden Repository wird im eigenen Repo gelesen."""
    welt.eltern = {7: {'number': 8, 'repository': {'nameWithOwner': 'fremd/probe'}}}
    assert e.main(['lesen', '--vorfahren', '7', '--json']) == 1
    out = capsys.readouterr()
    assert not out.out and 'Vorfahren' in out.err


@pytest.mark.parametrize('fall', [
    'crlf', 'cr', 'gemischt', 'veraendert', 'neu-signiert', 'endzeilen',
    'anzahl-eins', 'anzahl-zwei', 'anzahl-fehlt',
])
def test_windows_umbruch_und_nachpruefung_des_eigenen_eintrags(
        welt, monkeypatch, capsys, fall):
    """RED: CR geht verloren; eigener Text wird nicht geprueft; Zaehldifferenz bricht sofort ab."""
    wortlaut = {'crlf': 'Probe\r\nAuftrag', 'cr': 'Probe\rAuftrag',
                'gemischt': 'Probe\r\nAuftrag\rEnde\\r\\n'}.get(fall, 'Probeauftrag')
    monkeypatch.setattr(e, 'journal_lesen', lambda: e.ChatLesung(True, '', [
        e.Nachricht('i1', '2026-12-25T10:00:00Z', wortlaut, True, 'unmarkiert')], 's1'))
    pausen, gesendet = [], []
    monkeypatch.setattr(e, 'sleep', pausen.append)

    def gh(args, zeit=None, eingabe=None):
        antwort = welt(args, zeit, eingabe)
        if '--method' in args:
            body = json.loads(eingabe)['body']
            gesendet.append(body)
            if fall == 'veraendert':
                body = body.replace('Probeauftrag', 'Andererauftrag')
            elif fall == 'neu-signiert':
                from absender_vormerkung import marke_abtrennen, mit_sitzungsmarke
                original, _ = marke_abtrennen(body)
                prefix, _, _ = original.rpartition('\nFingerabdruck: ')
                prefix = prefix.replace('Probeauftrag', 'Andererauftrag')
                body = mit_sitzungsmarke(prefix + '\nFingerabdruck: ' + e.fingerabdruck(prefix))
                assert not e.ereignis_parsen(body)['fehler']
            elif fall == 'endzeilen':
                body = body.rstrip('\r\n') + '\r\n\r\n'
            # GitHubs Normalisierung darf kein rohes CR aus einem Feld verschlucken.
            welt.kommentare[-1]['body'] = body.replace('\r\n', '\n').replace('\r', '\n')
        elif welt.schreibungen and fall.startswith('anzahl-') and not '/comments?' in args[1]:
            benoetigt = {'anzahl-eins': 1, 'anzahl-zwei': 2, 'anzahl-fehlt': 3}[fall]
            if len(pausen) < benoetigt:
                return json.dumps({'comments': 0}), None
        return antwort

    monkeypatch.setattr(e, '_gh', gh)
    code = e.main(argv('--zitat', wortlaut))
    out = capsys.readouterr()
    assert welt.schreibungen == 1
    assert '\r' not in gesendet[0]
    fehler = fall in ('veraendert', 'neu-signiert', 'anzahl-fehlt')
    assert code == (1 if fehler else 0)
    assert pausen == [1] * {'anzahl-eins': 1, 'anzahl-zwei': 2, 'anzahl-fehlt': 2}.get(fall, 0)
    if fall in ('veraendert', 'neu-signiert'):
        assert 'E1 geschrieben, Kommentar 1, aber verändert gespeichert' in out.err
        assert not out.out
    elif fall == 'anzahl-fehlt':
        assert 'E1 geschrieben, Kommentar 1, Nachprüfung fehlgeschlagen' in out.err
        assert not out.out
    else:
        assert not out.err and 'E1 angehängt, Kommentar 1' in out.out
        gelesen = e.ereignis_parsen(welt.kommentare[0]['body'])
        assert not gelesen['fehler']
        assert gelesen['felder']['Hans (wörtlich)'] == wortlaut
        assert gelesen['felder']['Chat-Auszug'] == wortlaut
        assert e.main(['pruefen', '7', '--kommentar', '1']) == 0
        assert capsys.readouterr().out.strip() == 'gültig'


def test_lesen_vorfahren(welt, capsys):
    """RED: Eltern-Kette fehlt, Kreise/Luecken erscheinen als vollstaendige Teilliste."""
    body = text(welt, capsys)
    welt.kommentare = [kommentar(body, ticket=9)]
    welt.eltern = {7: {'number': 8}, 8: {'number': 9}}
    assert e.main(['lesen', '--vorfahren', '7', '--json']) == 0
    assert json.loads(capsys.readouterr().out)[0]['ticket'] == 9
    welt.eltern[9] = {'number': 7}
    assert e.main(['lesen', '--vorfahren', '7', '--json']) == 1
    assert capsys.readouterr().out == ''
    welt.eltern = {n: {'number': n + 1} for n in range(7, 15)}
    assert e.main(['lesen', '--vorfahren', '7', '--json']) == 0
    capsys.readouterr()
    welt.eltern[15] = {'number': 16}
    assert e.main(['lesen', '--vorfahren', '7', '--json']) == 1
    assert capsys.readouterr().out == ''
    def kaputt(args, zeit=None, eingabe=None):
        return None, 'Probe: nicht lesbar'
    # Der echte Leser muss Fehler statt einer Teilliste liefern.
    from unittest.mock import patch
    with patch.object(e, '_gh', kaputt):
        assert e.main(['lesen', '--vorfahren', '7', '--json']) == 1
    assert capsys.readouterr().out == ''
