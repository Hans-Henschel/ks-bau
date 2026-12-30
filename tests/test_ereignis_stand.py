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
        # Nachbesserung: ein geloeschtes frueheres Ziel warnt nur; hoeheres Ziel bleibt Formfehler.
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
    # Nachbesserung Punkt 4: unbekanntes Ziel ist ungueltig, kein sperrender Formfehler.
    assert code == (0 if art in ('bearbeitet', 'unbekannt') else 2) and 'Kommentar 2' in err
    if art == 'unbekannt':
        assert not stand['formfehler'] and stand['ungueltig']
    elif art == 'bearbeitet':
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


@pytest.mark.parametrize('art', ['kopf', 'feld', 'fingerabdruck', 'abgleich'])
def test_bearbeitung_aendert_den_stand_nicht(gh, capsys, art):
    """RED: Aktuelle Formmaengel/Abgleich-Kopf verdraengen die gueltige Erstfassung."""
    original = ereignis()
    bodies = {'kopf': original.split('\n', 1)[1],
              'feld': original.replace('Fundstelle:', 'Entfernt:'),
              'fingerabdruck': original.rsplit('\nFingerabdruck:', 1)[0],
              'abgleich': abgleich()}
    c = kommentar(bodies[art])
    c['updated_at'] = '2026-12-30T12:00:00Z'
    gh.fassungen[c['node_id']] = [{'editedAt': c['created_at'], 'diff': original}]
    gh.kommentare = [c]
    code, stand, err = lauf(capsys)
    assert code == 0 and not stand['formfehler'] and 'Kommentar 1' in err
    assert stand['ereignisse'][0]['lesart'] == 'Probelesart'
    assert stand['ungueltig'][0]['massgeblich'] is True
    assert [x['id'] for x in stand['ungeprueft']] == ['E1']


@pytest.mark.parametrize('body', ['## Entscheidung Eigenbau', '## Rückfrage E5',
    '## Ereignis-Bericht KW 52', '## Abgleich zu Eigenbau',
    '## Formbeispiel\n```text\n' + ereignis() + '\n```'])
def test_gewoehnliche_ueberschrift_ist_kein_ereignis(gh, capsys, body):
    """RED: Gewoehnliche E-Woerter/E-Nummern wurden als Ereignis-Formfehler gesperrt."""
    gh.kommentare = [kommentar(ereignis()), kommentar(body, 2)]
    code, stand, err = lauf(capsys)
    assert code == 0 and not err
    assert [x['id'] for x in stand['ereignisse']] == ['E1']
    assert not stand['formfehler'] and not stand['ungueltig']


@pytest.mark.parametrize('art', ['kopf', 'beleg', 'ohne', 'gegenstand_unlesbar', 'neuer'])
def test_bearbeiteter_abgleich_bleibt_sichtbar(gh, capsys, art, monkeypatch):
    """RED: Bearbeiteter Abgleich verschwand oder liess ein aelteres treu wieder gelten."""
    original = abgleich()
    body = original.split('\n', 1)[1] if art == 'kopf' else original.replace('Gegenbeispiel', 'Neuer Beleg')
    if art == 'gegenstand_unlesbar':
        body = body.replace('Gegenstand: Lesart', 'Gegenstand: unlesbar')
    c = kommentar(body, 3)
    c['updated_at'] = '2026-12-30T12:00:00Z'
    if art in ('kopf', 'beleg'):
        gh.fassungen[c['node_id']] = [{'editedAt': c['created_at'], 'diff': original}]
    gh.kommentare = [kommentar(ereignis()), kommentar(abgleich(urteil='treu'), 2), c]
    if art == 'neuer':
        gh.kommentare.append(kommentar(abgleich(urteil='treu'), 4))
    verlauf = []
    gh_call = gh.__class__.__call__
    def zaehlen(args, zeit=None, eingabe=None):
        if 'graphql' in args and any('userContentEdits' in arg for arg in args):
            verlauf.append(next(arg for arg in args if arg.startswith('node=')))
        return gh_call(gh, args, zeit, eingabe)
    # Nur die Netzgrenze wird instrumentiert; Leser und Cache bleiben echt.
    monkeypatch.setattr(e, '_gh', zaehlen)
    code, stand, err = lauf(capsys)
    assert code == 0 and 'Kommentar 3' in err
    assert verlauf == ['node=' + c['node_id']]
    assert stand['ungueltig'][0]['id'] == 'E1'
    assert stand['ungueltig'][0]['massgeblich'] == (art in ('kopf', 'beleg'))
    erwartet = 'umgedeutet' if art in ('kopf', 'beleg') else ('treu' if art == 'neuer' else 'ungeprüft')
    assert stand['ereignisse'][0]['abgleich'] == erwartet
    assert bool(stand['offen']) == (erwartet == 'umgedeutet')
    if erwartet == 'ungeprüft':
        assert 'bearbeitet' in stand['ungeprueft'][0]['grund']


@pytest.mark.parametrize('art', ['aelter', 'geloescht', 'ohne_erstfassung'])
def test_abgleich_zaehlt_nur_fuer_sein_ereignis(gh, capsys, art):
    """RED: Altes treu galt fuer neu vergebenes E2, fehlendes Ziel sperrte als Formfehler."""
    c = kommentar(ereignis(2), 3)
    gh.kommentare = [kommentar(ereignis()), kommentar(abgleich(2, urteil='treu'), 2)]
    if art != 'geloescht':
        gh.kommentare.append(c)
    if art == 'ohne_erstfassung':
        c['updated_at'] = '2026-12-30T12:00:00Z'
    code, stand, err = lauf(capsys)
    assert code == 0 and not stand['formfehler'] and 'Kommentar 2' in err
    fund = next(x for x in stand['ungueltig'] if x['kommentar'] == 2)
    assert fund['id'] == 'E2' and fund['maengel']
    assert not any(x['abgleich'] == 'treu' for x in stand['ereignisse'])
    if art == 'aelter':
        assert 'E2' in [x['id'] for x in stand['ungeprueft']]


@pytest.mark.parametrize('art', ['sichtbar', 'eigener_abgleich'])
def test_abnahme_zeigt_hans_wortlaut(gh, capsys, art):
    """RED: Geschlossene Abweichung verlor Hans-Zitat; umgedeutete Abnahme schloss dennoch."""
    annahme = ereignis(2, lesart='Lesart Planer gilt (E1)')
    gh.kommentare = [kommentar(ereignis()), kommentar(abgleich(), 2), kommentar(annahme, 3)]
    if art == 'eigener_abgleich':
        gh.kommentare.append(kommentar(abgleich(2), 4))
    code, stand, err = lauf(capsys)
    assert code == 0 and not err
    if art == 'sichtbar':
        fund = stand['abgenommen'][0]
        assert fund['id'] == 'E1' and fund['abnahme'] == 'E2'
        assert fund['abnahme_wortlaut'] == 'Erfundener Wortlaut'
        assert fund['abnahme_fundstelle'] == 'orca:probe#i1'
        assert fund['abnahme_abgleich'] == 'ungeprüft'
        assert not stand['offen']
    else:
        assert not stand['abgenommen']
        assert stand['ereignisse'][0]['abnahme'] is None
        assert 'E1' in [x['id'] for x in stand['offen']]
    code, text, _ = lauf(capsys, False)
    assert code == 0 and text.index('Offen (') < text.index('Abgenommen (') < text.index('Ungeprüft (')
    if art == 'sichtbar':
        assert 'Erfundener Wortlaut' in text.split('Abgenommen (1):', 1)[1].split('Ungeprüft (', 1)[0]


@pytest.mark.parametrize('art', ['fingerabdruck', 'erstfassung', 'geloescht'])
def test_ersetzen_heilt_ungueltiges_ereignis(gh, capsys, art):
    """RED: Ungueltiges/geloeschtes Ziel sperrte Nachfolger; ersetzte Befunde blieben laut."""
    original = ereignis()
    c = kommentar(original[:-1] + ('0' if original[-1] != '0' else '1'))
    if art == 'erstfassung':
        c['updated_at'] = '2026-12-30T12:00:00Z'
        c['body'] = 'Kopf entfernt'
        gh.fassungen[c['node_id']] = [{'editedAt': c['created_at'], 'diff': original}]
    gh.kommentare = ([] if art == 'geloescht' else [c]) + [
        kommentar(abgleich(), 2), kommentar(ereignis(2, ersetzt='E1'), 3)]
    # Nachbesserung Punkt 5: fehlendes frueheres Ziel bleibt gueltig mit Leser-Warnung.
    code, stand, err = lauf(capsys)
    assert code == 0 and not stand['formfehler'] and not stand['ungueltig']
    assert not stand['offen'] and [x['id'] for x in stand['ungeprueft']] == ['E2']
    assert ('Warnung:' in err) == (art == 'geloescht')
    assert 'ungültig' not in err
    assert gh.schreibungen == 0
