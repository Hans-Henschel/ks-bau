"""KO-6: erfundene Texte, echte main(), nur gh als Systemgrenzen-Attrappe."""
import json

import pytest
import ereignis as e
from test_ereignis_form import Github, kommentar


class StandGithub(Github):
    def __init__(self):
        super().__init__()
        self.kinder = [[]]
        self.lesungen = 0
        self.fehler = False

    def __call__(self, args, zeit=None, eingabe=None):
        assert '--method' not in args and eingabe is None
        if self.fehler:
            return None, 'erfundener Lesefehler'
        if '/sub_issues?' in args[1]:
            assert args[-2:] == ['--paginate', '--slurp']
            return json.dumps(self.kinder), None
        if '/comments?' in args[1]:
            self.lesungen += 1
        return super().__call__(args, zeit, eingabe)


@pytest.fixture
def gh(monkeypatch):
    gh = StandGithub()
    monkeypatch.setattr(e, '_gh', gh)
    return gh


def ereignis(n=1, gewicht='Auftrag mit Deutung', rolle='Planer', lesart='Probelesart',
             fundstelle='orca:probe#i1', gilt='Vorhaben', ersetzt=None):
    fields = {'Hans (wörtlich)': 'Erfundener Wortlaut', 'Fundstelle': fundstelle,
              'Chat-Auszug': 'Erfundener Wortlaut', 'Lesart ' + rolle: lesart, 'Gilt für': gilt}
    if ersetzt is not None:
        fields['Ersetzt'] = ersetzt
    if gewicht == 'Idee':
        fields.update({'Außenblick': 'Probequelle', 'Rückspiegelung': 'Probefrage'})
    return e.ereignis_bauen(n, '2026-12-30', gewicht, fields)


def abgleich(n=1, gegenstand='Lesart', urteil='umgedeutet', grund=None):
    lines = [f'## Abgleich zu E{n} · 2026-12-30', 'Modell: Probemodell', 'Gegenstand: ' + gegenstand]
    lines += ['Urteil: ' + urteil, 'Beleg: Erfundenes Gegenbeispiel'] if grund is None else [
        'Abgleich nicht gelaufen: ' + grund]
    return '\n'.join([*lines, 'Zustand: offen'])


def lauf(capsys, json_ausgabe=True):
    code = e.main(['stand', '7', *(['--json'] if json_ausgabe else [])])
    out = capsys.readouterr()
    return code, json.loads(out.out) if json_ausgabe and out.out else out.out, out.err


@pytest.mark.parametrize('json_ausgabe', [False, True])
@pytest.mark.parametrize('art', ['pflicht', 'kopf', 'doppelt', 'ersetzt', 'erstfassung'])
def test_formfehler_bricht_ab_mit_kommentar_nummern(gh, capsys, json_ausgabe, art):
    """RED: Formfehler zweier Kommentare duerfen keinen Teilstand liefern."""
    body = ereignis()
    bad = body.replace('Fundstelle:', 'Unbekannt:').rsplit('Fingerabdruck:', 1)[0].rstrip()
    if art == 'kopf':
        bad = body.replace('## Ereignis', '## Kaputt')
    elif art == 'doppelt':
        bad = body
    elif art == 'ersetzt':
        bad = ereignis(2, ersetzt='E99')
    gh.kommentare = [kommentar(body), kommentar(bad, 2), kommentar(bad, 3)]
    if art == 'erstfassung':
        for c in gh.kommentare[1:]:
            c['body'] = ereignis(c['id'])
            c['updated_at'] = '2026-12-30T12:00:00Z'
            gh.fassungen[c['node_id']] = [{'editedAt': c['created_at'], 'diff': bad}]
    code, stand, err = lauf(capsys, json_ausgabe)
    assert code == 2 and 'Kommentar 2' in err and 'Kommentar 3' in err
    if json_ausgabe:
        assert {f['kommentar'] for f in stand['formfehler']} == {2, 3}
        assert all(v is None for k, v in stand.items() if k not in ('vorhaben', 'formfehler'))
    else:
        assert stand == ''
    assert gh.schreibungen == 0


def test_ersetztes_ereignis_faellt_aus_dem_stand(gh, capsys):
    """RED: Ersetzte Ereignisse duerfen keine offenen/ungeprueften Befunde erzeugen."""
    gh.kommentare = [kommentar(ereignis()), kommentar(abgleich(), 2),
                     kommentar(ereignis(2, ersetzt='E1'), 3), kommentar('## Entscheidung · Freigabe', 4)]
    code, stand, err = lauf(capsys)
    assert code == 0 and not err
    assert stand['ereignisse'][0]['ersetzt_durch'] == 'E2'
    assert not stand['offen'] and [x['id'] for x in stand['ungeprueft']] == ['E2']
    code, text, _ = lauf(capsys, False)
    assert code == 0 and 'Ersetzt: 1' in text and 'Gilt (1)' in text


def test_kind_ohne_beruehrung_wird_gemeldet(gh, capsys):
    """RED: Nicht beruehrt und schweigende offene Kinder muessen getrennt sichtbar sein."""
    gh.kinder = [[{'number': n, 'state': state, 'title': 'Probekind',
                   'repository_url': 'https://api.github.com/repos/' + e._repo()}
                  for n, state in [(8, 'open'), (9, 'open'), (10, 'closed')]],
                 [{'number': 11, 'state': 'open', 'title': 'Fremd',
                   'repository_url': 'https://api.github.com/repos/fremd/probe'}]]
    gh.kommentare = [kommentar(ereignis()), kommentar(abgleich(gegenstand='Kind #8', urteil='nicht berührt'), 2),
                     kommentar(abgleich(gegenstand='Kind #99', urteil='nicht berührt'), 3)]
    code, stand, err = lauf(capsys)
    assert code == 0 and '11' in err and 'fremd/probe' in err
    assert {x['kind'] for x in stand['nicht_beruehrt']} == {8, 99}
    assert [(x['kind'], x['id']) for x in stand['kinder_ungeprueft']] == [(9, 'E1')]
    assert gh.lesungen == 1 and gh.schreibungen == 0


@pytest.mark.parametrize('art', ['erstfassung', 'ohne', 'fingerabdruck', 'unbestimmt'])
def test_bearbeitetes_ereignis_wird_gemeldet(gh, capsys, art):
    """RED: Ungueltiges bleibt laut; nur belegte gueltige Erstfassung wird gerechnet."""
    body = ereignis()
    c = kommentar(body)
    if art == 'fingerabdruck':
        c['body'] = body[:-1] + ('0' if body[-1] != '0' else '1')
    else:
        c['updated_at'] = '2026-12-30T12:00:00Z'
        c['body'] = 'Kopf entfernt' if art == 'unbestimmt' else ereignis(lesart='Veraenderte Probe')
    if art == 'erstfassung':
        gh.fassungen[c['node_id']] = [{'editedAt': c['created_at'], 'diff': body}]
    gh.kommentare = [c]
    code, stand, err = lauf(capsys)
    assert code == 0 and 'ungültig' in err
    assert stand['ungueltig'][0]['massgeblich'] == (art == 'erstfassung')
    assert len(stand['ereignisse']) == (1 if art == 'erstfassung' else 0)
    if art == 'erstfassung':
        assert stand['ereignisse'][0]['lesart'] == 'Probelesart'


@pytest.mark.parametrize('art', ['Auftrag mit Deutung', 'Idee', 'alt', 'nicht_gelaufen', 'Kleinigkeit'])
def test_ohne_abgleich_ungeprueft_nie_treu(gh, capsys, art):
    """RED: Fehlender/nicht gelaufener Abgleich darf niemals treu ergeben."""
    body = ereignis(gewicht=art if art in e.GEWICHTE else 'Auftrag mit Deutung',
                    lesart='keine Deutung' if art == 'Kleinigkeit' else 'Probelesart')
    if art == 'alt':
        body = '## Entscheidung E1\nHans (wörtlich): \u201eErfundener Wortlaut\u201c\nFundstelle: Probechat\nEntschieden: Probebeschluss'
    gh.kommentare = [kommentar(body)]
    if art == 'nicht_gelaufen':
        gh.kommentare.append(kommentar(abgleich(grund='Probeausfall'), 2))
    code, stand, err = lauf(capsys)
    assert code == 0 and not err
    ev = stand['ereignisse'][0]
    assert ev['abgleich'] == ('entfällt' if art == 'Kleinigkeit' else 'ungeprüft')
    assert len(stand['ungeprueft']) == (0 if art == 'Kleinigkeit' else 1)
    if art == 'alt':
        assert ev['rolle'] is None and ev['gewicht'] is None and ev['gilt_fuer'] is None
    if art == 'nicht_gelaufen':
        assert stand['ungeprueft'][0]['grund'] == 'Probeausfall'


@pytest.mark.parametrize('art', ['gueltig', 'rolle', 'nummer', 'vorher', 'kind', 'neuer', 'nicht_gelaufen'])
def test_abweichung_bleibt_offen_bis_zur_abnahme(gh, capsys, art):
    """RED: Nur passende spaetere Abnahme schliesst eine Lesart, niemals ein Kind-Urteil."""
    annahme = ereignis(2, rolle='Bauleiter' if art == 'rolle' else 'Planer',
                       lesart='Lesart Planer gilt' if art == 'nummer' else 'Lesart Planer gilt (E1)')
    bodies = [ereignis(), abgleich(), annahme]
    if art == 'vorher':
        bodies = [bodies[0], bodies[2], bodies[1]]
    if art == 'kind':
        bodies[1] = abgleich(gegenstand='Kind #8')
    if art == 'neuer':
        bodies.append(abgleich(urteil='erweitert'))
    if art == 'nicht_gelaufen':
        bodies.append(abgleich(grund='Probeausfall'))
    gh.kommentare = [kommentar(b, i) for i, b in enumerate(bodies, 1)]
    code, stand, err = lauf(capsys)
    assert code == 0 and not err
    offen = [x for x in stand['offen'] if x['id'] == 'E1']
    assert bool(offen) == (art not in ('gueltig', 'nicht_gelaufen'))
    assert stand['ereignisse'][0]['abnahme'] == ('E2' if art in ('gueltig', 'nicht_gelaufen') else None)
    code, text, _ = lauf(capsys, False)
    assert code == 0 and text.index('Erfundener Wortlaut') < text.index('Probelesart')
    if art not in ('gueltig', 'nicht_gelaufen'):
        assert 'nicht abgenommen' in text


@pytest.mark.parametrize('art', ['kopf', 'modell', 'gegenstand', 'urteil', 'beleg', 'zustand', 'unbekannt', 'bearbeitet'])
def test_fehlerhafter_abgleich_ist_formfehler(gh, capsys, art):
    """RED: Kaputter Abgleich darf nicht verschwinden, bearbeiteter zaehlt nicht."""
    substitutions = {'kopf': ('2026-12-30', '2026-99-99'), 'modell': ('Modell: Probemodell', ''),
                     'gegenstand': ('Gegenstand: Lesart', 'Gegenstand: Probe'),
                     'urteil': ('Urteil: umgedeutet', 'Urteil: nicht berührt'),
                     'beleg': ('Beleg: Erfundenes Gegenbeispiel', ''),
                     'zustand': ('Zustand: offen', 'Zustand: erledigt'), 'unbekannt': ('zu E1', 'zu E99')}
    body = abgleich()
    if art in substitutions:
        body = body.replace(*substitutions[art])
    c = kommentar(body, 2)
    if art == 'bearbeitet':
        c['updated_at'] = '2026-12-30T12:00:00Z'
    gh.kommentare = [kommentar(ereignis()), c]
    code, stand, err = lauf(capsys)
    assert code == (0 if art == 'bearbeitet' else 2) and 'Kommentar 2' in err
    if art == 'bearbeitet':
        assert stand['ereignisse'][0]['abgleich'] == 'ungeprüft' and stand['ungueltig']
    else:
        assert stand['formfehler'][0]['kommentar'] == 2


@pytest.mark.parametrize('quelle,status', [('orca:probe#i1', None),
    ('orca:probe~abcd', 'eingeschränkt prüfbar'), ('Probechat', 'nicht prüfbar')])
def test_fundstelle_ohne_pruefbare_quelle_wird_genannt(gh, capsys, quelle, status):
    """RED: Freie/instabile Fundstellen duerfen nicht als pruefbar verschwinden."""
    gh.kommentare = [kommentar(ereignis(fundstelle=quelle))]
    code, stand, _ = lauf(capsys)
    assert code == 0
    assert [x['status'] for x in stand['nicht_pruefbar']] == ([] if status is None else [status])
    code, text, _ = lauf(capsys, False)
    assert code == 0 and 'Chats ganz ohne Ereignis' in text


@pytest.mark.parametrize('art', ['netz', 'kinder', 'nummer'])
def test_lesefehler_exit_1_und_kein_schreiben(gh, capsys, art):
    """RED: Lesefehler/kaputte Kinder duerfen keinen erfolgreichen Teilstand liefern."""
    gh.fehler = art == 'netz'
    if art == 'kinder':
        gh.kinder = [{'number': 8}]
    code = e.main(['stand', '0' if art == 'nummer' else '7', '--json'])
    out = capsys.readouterr()
    assert code == (2 if art == 'nummer' else 1)
    assert out.err and not out.out and gh.schreibungen == 0
