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
# Nachbesserung 3: reine Doppelnummer wird unten als ungueltig geprueft; weitere Maengel bleiben Formfehler.
@pytest.mark.parametrize('art', ['pflicht', 'kopf', 'doppelt_mit_mangel', 'ersetzt', 'erstfassung'])
def test_formfehler_bricht_ab_mit_kommentar_nummern(gh, capsys, json_ausgabe, art):
    """RED: Formfehler zweier Kommentare duerfen keinen Teilstand liefern."""
    body = ereignis()
    bad = body.replace('Fundstelle:', 'Unbekannt:').rsplit('Fingerabdruck:', 1)[0].rstrip()
    if art == 'kopf':
        bad = body.replace('## Ereignis', '## Kaputt')
    elif art == 'doppelt_mit_mangel':
        pass  # Fehlendes Pflichtfeld trotz doppelter E1 weiterhin pruefen.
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
    # Nachbesserung 2 Punkte 1/3: heutiger Kopf belegt ohne Erstfassung keine Nummer.
    assert stand['ungueltig'][0]['id'] == ('E1' if art in ('kopf', 'beleg') else None)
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
        # V7 (Nachbesserung Runde 4, Punkt 2): eine Abnahme wird nie abgeglichen, also „entfällt“.
        assert fund['abnahme_abgleich'] == 'entfällt'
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


@pytest.mark.parametrize('aenderung', ['kopf', 'nummer', 'gegenstand', 'abnahme'])
@pytest.mark.parametrize('fall', ['treu', 'abweichung', 'abnahme_davor', 'abnahme_danach', 'gesperrt', 'neuer', 'abweichung_vor_treu'])
def test_ungeklaerter_kommentar_entlastet_nichts(gh, capsys, aenderung, fall):
    """RED: Unbelegter neuerer Text entlastete treu/Abnahmen oder loeschte Abweichungen."""
    abweichend = fall in ('abweichung', 'abnahme_davor', 'abnahme_danach', 'gesperrt', 'abweichung_vor_treu')
    bodies = [ereignis(), abgleich(urteil='umgedeutet' if abweichend else 'treu'),
              abgleich(gegenstand='Kind #8', urteil='nicht berührt' if abweichend else 'treu')]
    annahme = ereignis(2, lesart='Lesart Planer gilt (E1)')
    if fall in ('abnahme_davor', 'gesperrt'):
        bodies.append(annahme)
    if fall == 'gesperrt':
        bodies.append(abgleich(2))
    if fall == 'abweichung_vor_treu':
        bodies.extend([abgleich(urteil='treu'), abgleich(gegenstand='Kind #8', urteil='treu')])
    bodies.append({'kopf': 'Erfundene kopflose Notiz', 'nummer': abgleich(99),
                   'gegenstand': abgleich(gegenstand='Kind #99'), 'abnahme': abgleich(2)}[aenderung])
    unklar = len(bodies)
    if fall == 'abnahme_danach':
        bodies.append(annahme)
    if fall == 'neuer':
        bodies.extend([abgleich(urteil='treu'), abgleich(gegenstand='Kind #8', urteil='treu')])
    gh.kommentare = [kommentar(b, i) for i, b in enumerate(bodies, 1)]
    gh.kommentare[unklar - 1]['updated_at'] = '2026-12-30T12:00:00Z'
    gh.kinder = [[{'number': 8, 'state': 'open', 'title': 'Probekind',
                  'repository_url': 'https://api.github.com/repos/' + e._repo()}]]
    code, stand, err = lauf(capsys)
    assert code == 0 and not stand['formfehler'] and f'Kommentar {unklar}' in err
    assert all(x['id'] is None and not x['massgeblich'] for x in stand['ungueltig'])
    ev = stand['ereignisse'][0]
    assert ev['abgleich'] == ('umgedeutet' if abweichend else 'treu' if fall == 'neuer' else 'ungeprüft')
    assert ev['abnahme'] == ('E2' if fall == 'abnahme_danach' else None)
    assert bool([x for x in stand['offen'] if x['id'] == 'E1']) == (abweichend and fall != 'abnahme_danach')
    assert bool(stand['abgenommen']) == (fall == 'abnahme_danach')
    if abweichend:
        assert [(x['id'], x['kind']) for x in stand['nicht_beruehrt']] == [('E1', 8)]
    if fall == 'gesperrt':
        assert stand['ereignisse'][1]['abgleich'] == 'umgedeutet'
        assert any(x['id'] == 'E2' for x in stand['offen'])
    for gruppe in ('ungeprueft', 'kinder_ungeprueft'):
        fund = [x for x in stand[gruppe] if x['id'] == 'E1']
        assert bool(fund) == (not abweichend and fall != 'neuer')
        if fund:
            assert str(unklar) in fund[0]['grund'] and 'Erstfassung' in fund[0]['grund']
    assert gh.schreibungen == 0 and gh.lesungen == 1


@pytest.mark.parametrize('art', ['notiz_ereignis', 'notiz_abgleich', 'unbelegt_ereignis',
                                 'unbelegt_abgleich', 'gleiche_sekunde'])
def test_umgeschriebener_kommentar_wird_gemeldet(gh, capsys, art):
    """RED: Notiz/unbelegte ersetzte Nummer verschwand; Sekundengleichstand sperrte."""
    original = ereignis(3) if art == 'gleiche_sekunde' else 'Erfundene gewoehnliche Notiz'
    aktuell = abgleich() if art.endswith('abgleich') else ereignis()
    if art == 'gleiche_sekunde':
        aktuell = original.replace('Fundstelle:', 'Weg:')
    c = kommentar(aktuell, 3)
    if art != 'gleiche_sekunde':
        c['updated_at'] = '2026-12-30T12:00:00Z'
    if not art.startswith('unbelegt'):
        gh.fassungen[c['node_id']] = [{'editedAt': c['created_at'], 'diff': original}]
    gh.kommentare = [kommentar(ereignis()), kommentar(ereignis(2, ersetzt='E1'), 2), c]
    code, stand, err = lauf(capsys)
    assert code == 0 and not stand['formfehler'] and 'Kommentar 3' in err
    fund = next(x for x in stand['ungueltig'] if x['kommentar'] == 3)
    assert fund['id'] == ('E3' if art == 'gleiche_sekunde' else None)
    assert fund['massgeblich'] == (art == 'gleiche_sekunde') and fund['maengel']
    assert [x['id'] for x in stand['ereignisse']] == (['E1', 'E2', 'E3'] if art == 'gleiche_sekunde' else ['E1', 'E2'])
    assert gh.schreibungen == 0


@pytest.mark.parametrize('art', ['alt', 'kleinigkeit'])
@pytest.mark.parametrize('annahme', ['ohne', 'passend', 'falsche_eigenrolle'])
def test_jedes_urteil_ist_abnehmbar(gh, capsys, art, annahme):
    """RED: Altform/Kleinigkeit ignorierten Abnahme oder zeigten trotz Urteil entfaellt."""
    original = chr(10).join(['## Entscheidung E1', 'Hans (wörtlich): ' + chr(0x201e) + 'Erfundener Wortlaut' + chr(0x201c),
        'Fundstelle: Probechat', 'Entschieden: Probebeschluss']) if art == 'alt' else ereignis(
            gewicht='Kleinigkeit', lesart='keine Deutung')
    bodies = [original, abgleich()]
    if annahme != 'ohne':
        rolle = 'Bauleiter' if art == 'alt' else 'Planer'
        bodies.append(ereignis(2, rolle=rolle,
            lesart=f'Lesart {rolle if annahme == "passend" else "Andere"} gilt (E1)'))
    gh.kommentare = [kommentar(b, i) for i, b in enumerate(bodies, 1)]
    code, stand, err = lauf(capsys)
    assert code == 0 and not err
    ev = stand['ereignisse'][0]
    assert ev['abgleich'] == 'umgedeutet'
    assert ev['abnahme'] == ('E2' if annahme == 'passend' else None)
    assert bool(stand['offen']) == (annahme != 'passend')
    assert bool(stand['abgenommen']) == (annahme == 'passend')
    assert not any(x['id'] == 'E1' for x in stand['ungeprueft'])
    assert gh.schreibungen == 0


@pytest.mark.parametrize('neu_angehaengt', [False, True])
def test_doppelte_nummer_sperrt_den_stand_nicht(gh, capsys, neu_angehaengt):
    """RED: Gleichzeitige E1 sperrten stand auch nach erneutem Anhaengen als E2."""
    erstes = kommentar(ereignis(lesart='Fruehere Probe'))
    zweites = kommentar(ereignis(lesart='Spaetere Probe'), 2)
    zweites['created_at'] = zweites['updated_at'] = erstes['created_at']
    # Absichtlich umgekehrte API-Reihenfolge: bei Zeitgleichstand entscheidet die REST-ID.
    gh.kommentare = [zweites, erstes]
    if neu_angehaengt:
        gh.kommentare.append(kommentar(ereignis(2, lesart='Spaetere Probe'), 3))
    code, stand, err = lauf(capsys)
    assert code == 0 and not stand['formfehler'] and 'Kommentar 2' in err
    assert [x['id'] for x in stand['ereignisse']] == (['E1', 'E2'] if neu_angehaengt else ['E1'])
    assert stand['ereignisse'][0]['lesart'] == 'Fruehere Probe'
    assert len(stand['ungueltig']) == 1
    fund = stand['ungueltig'][0]
    assert fund['kommentar'] == 2 and fund['id'] is None and fund['massgeblich'] is False
    assert any('E1' in m and 'doppelt' in m for m in fund['maengel'])
    code, text, err = lauf(capsys, False)
    assert code == 0 and 'Fruehere Probe' in text and 'Kommentar 2' in err
    assert gh.lesungen == 2 and gh.schreibungen == 0


@pytest.mark.parametrize('art', ['grund_neuer', 'grund_ohne_urteil', 'grund_nur_unklar',
    'alt', 'alt_unlesbar', 'alt_ohne', 'kind_schreibweise'])
def test_grund_und_altform_felder_bleiben_sichtbar(gh, capsys, art):
    """RED: Grenzgrund verdeckte Ausfall/fehlendes Urteil, Altformfelder und Kinder verschwanden."""
    gh.kinder = [[{'number': 8, 'state': 'open', 'title': 'Probekind',
                  'repository_url': 'https://api.github.com/repos/' + (
                      e._repo().swapcase() if art == 'kind_schreibweise' else e._repo())}]]
    bodies = [ereignis(gilt='#8')]
    if art.startswith('grund_'):
        if art == 'grund_neuer':
            bodies.extend([abgleich(urteil='treu'), abgleich(gegenstand='Kind #8', urteil='treu')])
        bodies.append('Erfundene ungeklaerte Notiz')
        unklar = len(bodies)
        if art != 'grund_nur_unklar':
            bodies.extend([abgleich(grund='Probeausfall neuer'),
                           abgleich(gegenstand='Kind #8', grund='Probeausfall Kind neuer')])
    elif art.startswith('alt'):
        bodies = ['## Entscheidung E1\nHans (wörtlich): \u201eErfundener Wortlaut\u201c\n'
                  'Fundstelle: Probechat\nEntschieden: Probebeschluss']
        if art != 'alt_ohne':
            bodies[0] += '\nOffen (Lesart Planer): Offene Probe\nGilt für: ' + (
                'unlesbare Geltung' if art == 'alt_unlesbar' else '#8')
    gh.kommentare = [kommentar(b, i) for i, b in enumerate(bodies, 1)]
    if art.startswith('grund_'):
        gh.kommentare[unklar - 1]['updated_at'] = '2026-12-30T12:00:00Z'
    code, stand, err = lauf(capsys)
    assert code == 0 and not stand['formfehler']
    ev = stand['ereignisse'][0]
    if art.startswith('grund_'):
        assert ev['abgleich'] == 'ungeprüft'
        assert stand['ungeprueft'][0]['grund'] == (None if art == 'grund_nur_unklar' else 'Probeausfall neuer')
        assert stand['kinder_ungeprueft'][0]['grund'] == (None if art == 'grund_nur_unklar' else 'Probeausfall Kind neuer')
        assert 'Kommentar ' + str(unklar) in err
    else:
        assert not err
        assert ev['offene_lesart'] == ('Offene Probe' if art in ('alt', 'alt_unlesbar') else None)
        if art.startswith('alt'):
            assert ev['rolle'] is None and ev['gewicht'] is None and ev['lesart'] == 'Probebeschluss'
        gilt = art in ('alt', 'kind_schreibweise')
        assert ev['gilt_fuer'] == ([8] if gilt else None)
        assert [x['kind'] for x in stand['kinder_ungeprueft']] == ([8] if gilt else [])
        code, text, err = lauf(capsys, False)
        assert code == 0 and not err
        if art in ('alt', 'alt_unlesbar'):
            assert 'Offen (Lesart Planer): Offene Probe' in text
            assert text.index('Erfundener Wortlaut') < text.index('Offene Probe')
        else:
            assert 'Offen (Lesart Planer):' not in text
    assert gh.schreibungen == 0


def test_abnahme_und_keine_deutung_sind_nicht_ungeprueft(gh, capsys):
    """RED: Nie Abgeglichenes (Abnahme, „keine Deutung“) steht dauerhaft als ungeprueft im Stand."""
    gh.kinder = [[{'number': 8, 'state': 'open', 'title': 'Probekind',
                   'repository_url': 'https://api.github.com/repos/' + e._repo()}]]
    gh.kommentare = [kommentar(ereignis()), kommentar(ereignis(2, lesart='Lesart Planer gilt (E1)'), 2),
                     kommentar(ereignis(3, lesart='keine Deutung'), 3)]
    code, stand, err = lauf(capsys)
    assert code == 0 and not err
    assert [x['abgleich'] for x in stand['ereignisse']] == ['ungeprüft', 'entfällt', 'entfällt']
    assert [x['id'] for x in stand['ungeprueft']] == ['E1']
    # „keine Deutung“ hat keine Lesart, der Wortlaut wird aber gegen das Kind-Ziel geprueft.
    assert [x['id'] for x in stand['kinder_ungeprueft']] == ['E1', 'E3']
    # Ein vorhandenes Urteil bleibt sichtbar.
    gh.kommentare += [kommentar(abgleich(2), 4), kommentar(abgleich(3), 5)]
    code, stand, err = lauf(capsys)
    assert code == 0 and [x['abgleich'] for x in stand['ereignisse']] == ['ungeprüft', 'umgedeutet', 'umgedeutet']
    assert [x['id'] for x in stand['offen']] == ['E2', 'E3']


@pytest.mark.parametrize('fall', ['passt', 'anderes_ziel', 'ohne_pruefwert', 'ausfall', 'ohne_body',
                                  'ohne_body_ausfall', 'abweichung_alt', 'unberuehrt_alt'])
def test_kind_treu_zu_altem_ziel_ist_ungeprueft(gh, capsys, fall):
    """RED: Ein „treu“ zu einem anderen Ziel oder vor einem Ausfall deckte das Kind weiter ab."""
    kind = {'number': 8, 'state': 'open', 'title': 'Probekind', 'body': '## Ziel\nHeutiges Probeziel\n',
            'repository_url': 'https://api.github.com/repos/' + e._repo()}
    if fall.startswith('ohne_body'):
        del kind['body']
    gh.kinder = [[kind]]
    urteil = {'abweichung_alt': 'umgedeutet', 'unberuehrt_alt': 'nicht berührt'}.get(fall, 'treu')
    ziel = 'Heutiges Probeziel' if fall in ('passt', 'ausfall') else 'Altes Probeziel'
    body = abgleich(gegenstand='Kind #8', urteil=urteil)
    if fall != 'ohne_pruefwert':
        body = body.replace('Gegenbeispiel', 'Gegenbeispiel · Ziel: ' + e.fingerabdruck(ziel))
    gh.kommentare = [kommentar(ereignis()), kommentar(body, 2)]
    if fall.endswith('ausfall'):
        gh.kommentare.append(kommentar(abgleich(gegenstand='Kind #8', grund='Probeausfall'), 3))
    code, stand, err = lauf(capsys)
    assert code == 0 and not err
    offen = [(x['kind'], x['id']) for x in stand['kinder_ungeprueft']]
    assert offen == ([(8, 'E1')] if fall in ('anderes_ziel', 'ohne_pruefwert', 'ausfall', 'ohne_body_ausfall')
                     else [])
    if fall.endswith('ausfall'):
        assert stand['kinder_ungeprueft'][0]['grund'] == 'Probeausfall'
    elif offen:
        assert 'Ziel-Stand' in stand['kinder_ungeprueft'][0]['grund']
    assert bool(stand['offen']) == (fall == 'abweichung_alt')
    assert bool(stand['nicht_beruehrt']) == (fall == 'unberuehrt_alt')


@pytest.mark.parametrize('fall', ['passend', 'andere_rolle', 'davor', 'ersetzt', 'ungeklaert', 'mit_inhalt'])
def test_blosse_zustimmung_ist_abnehmbar(gh, capsys, fall):
    """RED: Zu blosser Zustimmung gibt es nie ein Urteil, sie blieb fuer immer ungeprueft."""
    satz = 'Ja, aber nur lesen' if fall == 'mit_inhalt' else 'Ja zu allen.'
    ziel = e.ereignis_bauen(1, '2026-12-30', 'Auftrag mit Deutung', {
        'Hans (wörtlich)': satz, 'Fundstelle': 'orca:probe#i1', 'Chat-Auszug': satz,
        'Lesart Planer': 'Probelesart', 'Gilt für': 'Vorhaben'})
    rolle = 'Bauleiter' if fall == 'andere_rolle' else 'Planer'
    bodies = [ziel, ereignis(2, rolle=rolle, lesart=f'Lesart {rolle} gilt (E1)')]
    if fall == 'ersetzt':
        bodies.append(ereignis(3, ersetzt='E2'))
    if fall == 'ungeklaert':
        bodies.append('Erfundene ungeklaerte Notiz')
    gh.kommentare = [kommentar(b, i) for i, b in enumerate(bodies, 1)]
    if fall == 'davor':
        gh.kommentare[1]['created_at'] = gh.kommentare[1]['updated_at'] = '2026-12-01T00:00:00Z'
    if fall == 'ungeklaert':
        gh.kommentare[-1]['updated_at'] = '2026-12-31T12:00:00Z'
    code, stand, _ = lauf(capsys)
    assert code == 0 and not stand['formfehler']
    ev = next(x for x in stand['ereignisse'] if x['id'] == 'E1')
    assert ev['abgleich'] == 'ungeprüft'
    assert ev['abnahme'] == ('E2' if fall == 'passend' else None)
    assert any(x['id'] == 'E1' for x in stand['ungeprueft']) == (fall != 'passend')
def test_ab1_ereignis_kandidat_ohne_bilanz():
    wartet_marke = pytest.importorskip("wartet_marke")
    kopf = ("## Stand 2027-01-01 (ticket-7) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)\n"
            "Wartet auf Hans: Nichts")
    zitat = "Gebaut. · Hans (wörtlich): ja · Fingerabdruck: sha:abc"
    assert e._stand_ereigniskandidat(wartet_marke.bilanz_anhaengen(kopf, 7, zitat)) is False
    assert e._stand_ereigniskandidat("## Kopf · Hans (wörtlich): ja · Fingerabdruck: sha:abc") is True
