"""Z7: echte CLI mit kleinen Markdown-Dateien, kein Bedeutungs-Urteil."""
import hashlib
import json
from pathlib import Path

import pytest

from scripts import regeln_index as ri

KOPF = ('---\nname: Probe\ndescription: Probe\nlagen: [Bau]\n'
        'bindung: P1\nmaschinell geprüft: ""\n---\n')
ZUORDNUNG = Path('docs/belege/4823-regeln-richtung')


def welt(tmp_path, kern='Keine Floskeln.\n', regel='Muss gelten.\n'):
    (tmp_path / 'AGENTS.md').write_text(kern, encoding='utf-8')
    (tmp_path / 'regeln').mkdir()
    (tmp_path / 'regeln/probe.md').write_text(KOPF + regel, encoding='utf-8')
    return tmp_path


def lauf(root, capsys, *args):
    assert ri.main(['zaehlen', '--wurzel', str(root), *args]) == 0
    return capsys.readouterr().out


def daten(root, capsys):
    return json.loads(lauf(root, capsys, '--json'))


def test_beispiele_sind_treffer(tmp_path, capsys):
    # Fehler: fehlendes Verb bzw. Verbotswort-Gruppe verliert abgenommene Beispiele.
    quelltext = (Path(__file__).resolve().parents[1] / 'AGENTS.md').read_text(encoding='utf-8')
    anfaenge = ['**Bei Mehrdeutigkeit fragen', '**Keine Floskeln, keine Devotion',
                'Fehler und Blocker nie verschweigen']
    saetze = [next(z.removeprefix('- ') for z in quelltext.splitlines()
                   if z.removeprefix('- ').startswith(a)) for a in anfaenge]
    result = daten(welt(tmp_path, '\n\n'.join(saetze)), capsys)
    kern = [t for t in result['treffer'] if t['bereich'] == 'Kern']
    assert len(kern) == 3
    # AGENTS.md:74 enthaelt „kein Popup“, aber kein Pflichtwort (nicht = kein Listenwort).
    assert [t['gruppe'] for t in kern] == ['Verbotswort', 'Verbotswort', 'Pflichtwort']
    assert all(t['klasse'] == 'unzugeordnet' for t in kern)


def test_einheiten_und_ausschluesse(tmp_path, capsys):
    # Fehler: doppelte Listen-Eltern, Tabellenzellen statt Zeilen, falsche Herkunfts-Grenzen.
    text = ('# Muss Titel\n\nAbsatz muss\nweitergehen.\n\n- Kein erster.\n\n'
            '  Muss zweiter Absatz.\n\n  - Nie Unterpunkt.\n\n'
            '| Muss Kopf | B |\n|---|---|\n| Keine Zelle | muss auch |\n\n'
            '```\nMuss Code\n```\n\n<div>\nMuss HTML\n</div>\n\n'
            '## Herkunft alt\n\nMuss alt.\n\n### Tiefer\n\nNie alt.\n\n'
            '## Heute\n\nNeutral.\n\n**Herkunft:** Muss alt.\n\nNie alt.\n\n'
            '## Weiter\n\nKein Ende.\n')
    result = daten(welt(tmp_path, text), capsys)
    kern = result['bereiche']['Kern']
    # Nur die Herkunft-Ueberschrift endet bei Heute; der Herkunft-Absatz reicht bis Dateiende.
    assert kern['einheiten'] == 6
    assert kern['summe'] == 5
    assert kern['ohne_treffer'] == 1
    assert kern['ueberschriften'] == 1
    assert kern['herkunft'] == 5
    hits = [t for t in result['treffer'] if t['bereich'] == 'Kern']
    # Quellzeilen der Fixture, nicht um eins versetzte Token-Endpositionen.
    assert [t['zeile'] for t in hits] == [3, 6, 8, 10, 14]
    assert not any('alt' in t['satz'] or 'Code' in t['satz'] for t in hits)
    # Kopf-Offset, ausgeschlossene P2/Papiere/Archive/Wegweiser.
    assert next(t for t in result['treffer'] if t['bereich'] == 'P1')['zeile'] == 8
    for ort, kopf in [('p2.md', KOPF.replace('P1', 'P2')),
                      ('papier.md', '---\nart: vorlage\n---\n'),
                      ('_archive/alt.md', ''), ('_wegweiser/alt.md', '')]:
        p = tmp_path / 'regeln' / ort
        p.parent.mkdir(exist_ok=True)
        p.write_text(kopf + 'Niemals alt.', encoding='utf-8')
    assert daten(tmp_path, capsys)['treffer'] == result['treffer']


def test_herkunft_absatz_reicht_bis_dateiende(tmp_path, capsys):
    # Fehler: archivierte Ueberschriften beenden den Herkunfts-Absatz zu frueh.
    text = ('## Heute\n\nMuss gelten.\n\n'
            '**Herkunft (ungeprüfte Praxis, 2026-04-24):** Muss alt.\n\n'
            '## Gleich hoch\n\nMuss weiterhin alt.\n\n'
            '# Hoeher\n\nNiemals wieder geltend.\n\n'
            '## Herkunft archiviert\n\nKein neuer Regelteil.\n')
    result = daten(welt(tmp_path, text), capsys)
    kern = result['bereiche']['Kern']
    assert kern['einheiten'] == 1
    assert kern['summe'] == 1
    assert kern['herkunft'] == 4
    assert [t['satz'] for t in result['treffer'] if t['bereich'] == 'Kern'] == ['Muss gelten.']


def test_wortgruppen_und_code(tmp_path, capsys):
    # Fehler: Teilwort-Treffer, Code-Treffer oder falsche Prioritaet beider Gruppen.
    pflicht = ['nie', 'NIEMALS', 'muss', 'müssen', 'musst', 'Baupflicht',
               'zwingender', 'ausnahmsloses', 'unverhandelbare']
    verbot = ['darf', 'dürfen', 'verbotene', 'Verbote', 'immer', 'stets',
              'ausschließlich', 'kein', 'keine', 'keinen', 'keinem', 'keiner', 'keines']
    neutral = ['niemands', 'musselin', 'keineswegs', '`muss`', '``nie``', '`kein`',
               '[neutral](https://muss.invalid)', '![neutral](kein.png)']
    text = '\n\n'.join(pflicht + verbot + neutral + ['Kein `muss`.', 'Kein muss.'])
    result = daten(welt(tmp_path, text), capsys)['bereiche']['Kern']
    assert result['pflichtwort'] == len(pflicht) + 1
    assert result['verbotswort'] == len(verbot) + 1
    assert result['ohne_treffer'] == len(neutral)


def test_klasse_aus_zuordnung(tmp_path, capsys):
    # Fehler: Klassen gehen verloren, ungueltige/doppelte Kennungen werden still akzeptiert.
    root = welt(tmp_path, 'Keine Floskeln.\n\nNie weg.\n\nMuss bleiben.\n')
    result = daten(root, capsys)
    assert len(result['fehlende_zuordnungen']) == 2
    hits = [t for t in result['treffer'] if t['bereich'] == 'Kern']
    target = root / ZUORDNUNG / 'ZUORDNUNG_KERN.md'
    target.parent.mkdir(parents=True)
    header = '| Kennung | Fundort | Gruppe | Klasse | Durchsetzer | Satz |\n|---|---|---|---|---|---|\n'
    rows = [f"| {t['kennung']} | x | {t['gruppe']} | {k} | pruefer | {t['satz']} |\n"
            for t, k in zip(hits, ['Hinweis', 'Sperre', 'Pflicht ohne Sperre'])]
    orphan = '| deadbeef1234 | x | Pflichtwort | | | Muss alt. |\n'
    target.write_text(header + ''.join(rows) + orphan, encoding='utf-8')
    result = daten(root, capsys)
    assert [t['klasse'] for t in result['treffer'][:3]] == ['Hinweis', 'Sperre', 'Pflicht ohne Sperre']
    assert result['treffer'][0]['durchsetzer'] == 'pruefer'
    assert result['verwaist'][0]['kennung'] == 'deadbeef1234'
    assert 'verwaist: 1' in lauf(root, capsys)
    for kaputt in [header + rows[0].replace('Hinweis', 'Unsinn'), header + rows[0] * 2]:
        target.write_text(kaputt, encoding='utf-8')
        with pytest.raises(SystemExit) as exc:
            ri.main(['zaehlen', '--wurzel', str(root)])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert 'ZUORDNUNG_KERN.md:3' in err or 'ZUORDNUNG_KERN.md:4' in err


def test_kennung_stabil_und_eindeutig(tmp_path, capsys):
    # Fehler: zeilen-/ordnerabhaengige IDs oder gleiche ID fuer Wiederholungen.
    root = welt(tmp_path, 'Muss   bleiben.\n\nMuss bleiben.\n')
    first = daten(root, capsys)
    hits = first['treffer'][:2]
    basis = hashlib.sha256(b'AGENTS.md\nMuss bleiben.').hexdigest()[:12]
    assert [t['kennung'] for t in hits] == [basis, basis + '-2']
    (root / 'AGENTS.md').write_text('\n\nMuss bleiben.\n\nMuss bleiben.\n', encoding='utf-8')
    (root / 'regeln/neu').mkdir()
    (root / 'regeln/probe.md').rename(root / 'regeln/neu/probe.md')
    second = daten(root, capsys)
    assert [t['kennung'] for t in second['treffer']] == [t['kennung'] for t in first['treffer']]
    assert lauf(root, capsys, '--json') == lauf(root, capsys, '--json')
    # Eigener Export-Leser: Pipes, Backslashes, Code-Zeichen und HTML bleiben verlustfrei.
    (root / 'AGENTS.md').write_text('Muss a \\| b `x_y` &amp; &lt;q&gt;.\n', encoding='utf-8')
    before = daten(root, capsys)['treffer'][0]
    table = lauf(root, capsys, '--tabelle', 'kern')
    assert '| Kennung | Fundort | Gruppe | Klasse | Durchsetzer | Satz |' in table
    assert r'\|' in table
    target = root / ZUORDNUNG / 'ZUORDNUNG_KERN.md'
    target.parent.mkdir(parents=True)
    target.write_text(table.replace('unzugeordnet', 'Hinweis'), encoding='utf-8')
    after = daten(root, capsys)
    assert after['treffer'][0]['satz'] == before['satz']
    assert after['treffer'][0]['klasse'] == 'Hinweis'
    assert after['verwaist'] == []
    target.write_text(table.replace(before['kennung'], 'deadbeef1234'), encoding='utf-8')
    assert daten(root, capsys)['verwaist'][0]['satz'] == before['satz']
    assert 'probe.md' in lauf(root, capsys, '--tabelle', 'regeln')


def test_herkunft_ohne_leerzeile(tmp_path, capsys):
    # Fehler: Herkunft verklebt mit dem Listenpunkt und aendert dessen Kennung/Gruppe.
    root = welt(tmp_path, '- Kein Verlust.\n**Herkunft:** Nie alt.\n\n'
                '## Herkunft archiviert\n\nMuss alt.\n\n## Heute\n\nNie alt.\n')
    result = daten(root, capsys)
    hits = [t for t in result['treffer'] if t['bereich'] == 'Kern']
    assert [(t['satz'], t['gruppe']) for t in hits] == [('Kein Verlust.', 'Verbotswort')]
    assert result['bereiche']['Kern']['herkunft'] == 3
    (root / 'AGENTS.md').write_text('- Kein Verlust.\n', encoding='utf-8')
    assert daten(root, capsys)['treffer'][0]['kennung'] == hits[0]['kennung']
    # Eine Quellzeile im Zaun oder mit Einrueckung startet keinen Herkunftsblock.
    (root / 'AGENTS.md').write_text('```\n**Herkunft:** Nie Code.\n```\n\n'
                                  '    **Herkunft:** Nie Code.\n\nMuss gelten.\n', encoding='utf-8')
    assert daten(root, capsys)['bereiche']['Kern']['summe'] == 1
    (root / 'AGENTS.md').write_text('## Herkunft alt\n\nMuss alt.\n\n'
                                  '### Herkunft Teil\n\nNie alt.\n\n### Wieder\n\nKein alt.\n\n'
                                  '## Heute\n\nMuss gelten.\n', encoding='utf-8')
    result = daten(root, capsys)
    assert result['bereiche']['Kern']['summe'] == 1
    assert result['bereiche']['Kern']['herkunft'] == 3


def test_ueberzaehlige_zellen_gehen_nicht_verloren(tmp_path, capsys):
    # Fehler: markdown-it schneidet Zellen nach der Kopfbreite ab, inklusive Pflichtwort.
    root = welt(tmp_path, '| A | B |\n|---|---|\n| neutral | `a|nie|b` | nie setzen |\n'
                '| neutral | `a|muss|b` | neutral |\n')
    result = daten(root, capsys)
    hits = [t for t in result['treffer'] if t['bereich'] == 'Kern']
    assert len(hits) == 1 and hits[0]['gruppe'] == 'Pflichtwort'
    assert hits[0]['satz'] == 'neutral | a|nie|b | nie setzen'
    assert 'AGENTS.md:3' in '\n'.join(result['hinweise'])
    assert 'AGENTS.md:4' in '\n'.join(result['hinweise'])
    assert 'AGENTS.md:3' in lauf(root, capsys)
    (root / 'AGENTS.md').write_text('| A | B |\n|---|---|\n'
                                  '| neutral | neutral | nie rechts \\|\n', encoding='utf-8')
    assert daten(root, capsys)['treffer'][0]['satz'].endswith('nie rechts |')


def test_von_hand_aufgenommene_einheiten(tmp_path, capsys):
    # Fehler: IDs fehlen fuer wortlose Einheiten/Ueberschriften, Zuordnungen werden verwaist.
    root = welt(tmp_path, '# Muss Titel\n\nVor dem Landen.\n\nMuss bleiben.\n')
    table = lauf(root, capsys, '--tabelle', 'kern', '--alle')
    assert '| Überschrift |' in table and '| ohne Wort |' in table
    target = root / ZUORDNUNG / 'ZUORDNUNG_KERN.md'
    target.parent.mkdir(parents=True)
    target.write_text(table.replace('unzugeordnet', 'Sperre'), encoding='utf-8')
    result = daten(root, capsys)
    kern = result['bereiche']['Kern']
    assert kern['summe'] == 1 and kern['klassen']['Sperre'] == 1
    assert kern['von_hand']['Sperre'] == 2
    assert result['verwaist'] == []
    assert lauf(root, capsys, '--tabelle', 'kern') == table.replace('unzugeordnet', 'Sperre')
    assert 'von Hand' in lauf(root, capsys)
    with pytest.raises(SystemExit) as exc:
        ri.main(['zaehlen', '--wurzel', str(root), '--alle'])
    assert exc.value.code == 2


def test_zuordnungsdatei_von_hand_bearbeitet(tmp_path, capsys):
    # Fehler: fremde Tabellen, Leerzeilen und verschobene/ueberzaehlige Zellen verlieren Klassen.
    root = welt(tmp_path, 'Muss a \\| b.\n\nNie weg.\n')
    table = lauf(root, capsys, '--tabelle', 'kern').replace('unzugeordnet', 'Hinweis')
    header, separator, first, second = table.splitlines()
    target = root / ZUORDNUNG / 'ZUORDNUNG_KERN.md'
    target.parent.mkdir(parents=True)
    edited = (f'{header}\n{separator}\n{first}\n\n## Weitere\n{second}\n'
              '| Satz | Grund |\n|---|---|\n| frei | Text |\n')
    target.write_text(edited, encoding='utf-8')
    assert daten(root, capsys)['bereiche']['Kern']['klassen']['Hinweis'] == 2
    for bad in [first.replace(' | Hinweis |  | ', ' | Hinweis | '),
                first[:-1] + ' extra |',
                first.replace('Muss a', 'Muss anders'), first.replace(first.split('|')[1], ' kaputt ')]:
        target.write_text(f'{header}\n{separator}\n{bad}\n', encoding='utf-8')
        with pytest.raises(SystemExit) as exc:
            ri.main(['zaehlen', '--wurzel', str(root)])
        assert exc.value.code == 2
        assert 'ZUORDNUNG_KERN.md:3' in capsys.readouterr().err
    target.write_text('', encoding='utf-8')
    assert target.relative_to(root).as_posix() in daten(root, capsys)['fehlende_zuordnungen']
    assert 'leer' in lauf(root, capsys)
    target.write_text('Nur Text.\n', encoding='utf-8')
    with pytest.raises(SystemExit) as exc:
        ri.main(['zaehlen', '--wurzel', str(root)])
    assert exc.value.code == 2


def test_ausgabe_datei_behaelt_klassen(tmp_path, capsys):
    # Fehler: Export trunciert vor dem Lesen oder ueberschreibt Handarbeit neben der Tabelle.
    root = welt(tmp_path)
    table = lauf(root, capsys, '--tabelle', 'regeln').replace('unzugeordnet', 'Hinweis')
    target = root / ZUORDNUNG / 'ZUORDNUNG_REGELN.md'
    target.parent.mkdir(parents=True)
    target.write_text(table, encoding='utf-8')
    # Neuer Vertrag: nur neue Exportdateien; bestehende Klassenquelle bleibt byte-gleich.
    vorher = target.read_bytes()
    assert daten(root, capsys)['bereiche']['P1']['klassen']['Hinweis'] == 1
    fresh = tmp_path / 'export.md'
    lauf(root, capsys, '--tabelle', 'regeln', '--ausgabe', str(fresh))
    assert fresh.read_text(encoding='utf-8') == table
    assert target.read_bytes() == vorher
    for outside in ['# Handarbeit\n\n' + table, table + '\nNotiz.\n',
                    table + '\n| Satz | Grund |\n|---|---|\n| frei | Text |\n']:
        target.write_text(outside, encoding='utf-8')
        with pytest.raises(SystemExit) as exc:
            ri.main(['zaehlen', '--wurzel', str(root), '--tabelle', 'regeln', '--ausgabe', str(target)])
        assert exc.value.code == 2
        assert target.read_text(encoding='utf-8') == outside
    with pytest.raises(SystemExit) as exc:
        ri.main(['zaehlen', '--wurzel', str(root), '--ausgabe', str(fresh)])
    assert exc.value.code == 2


@pytest.mark.parametrize('inhalt', ['', 'Nur Notizen.\n',
                                     ('| Kennung | Fundort | Gruppe | Klasse | Durchsetzer | Satz |\n'
                                      '|---|---|---|---|---|---|\n')])
def test_ausgabe_ueberschreibt_nie(tmp_path, capsys, inhalt):
    # Fehler: auch leere oder fremde Exportdateien wurden ersetzt.
    root = welt(tmp_path)
    target = tmp_path / 'export.md'
    target.write_text(inhalt, encoding='utf-8')
    vorher = target.read_bytes()
    with pytest.raises(SystemExit) as exc:
        ri.main(['zaehlen', '--wurzel', str(root), '--tabelle', 'kern', '--ausgabe', str(target)])
    assert exc.value.code == 2
    assert 'neue Datei nennen' in capsys.readouterr().err
    assert target.read_bytes() == vorher


@pytest.mark.parametrize('fall', ['trennlinie', 'gruppe', 'unbeurteilt', 'herkunft', 'kopfbreite',
                                  'verwaist'])
def test_zuordnung_bleibt_bei_kleinen_aenderungen_lesbar(tmp_path, capsys, fall):
    # Fehler: Handpflege verschluckt Zeilen oder zaehlt unbeurteilte Einheiten als von Hand.
    root = welt(tmp_path, '# Muss Titel\n\nNeutral.\n\nMuss bleiben.\n\nNie weg.\n')
    table = lauf(root, capsys, '--tabelle', 'kern', '--alle')
    target = root / ZUORDNUNG / 'ZUORDNUNG_KERN.md'
    target.parent.mkdir(parents=True)
    if fall == 'trennlinie':
        rows = table.replace('unzugeordnet', 'Hinweis').splitlines()
        target.write_text('\n'.join(rows[:3] + ['---'] + rows[3:]) + '\n', encoding='utf-8')
        result = daten(root, capsys)
        assert result['bereiche']['Kern']['klassen']['Hinweis'] == 2
        assert result['bereiche']['Kern']['von_hand']['Hinweis'] == 2
        assert result['verwaist'] == []
    elif fall == 'gruppe':
        # Neue Semantik: reine Gruppen-Abweichung ist Hinweis, Satzabweichung bleibt Fehler.
        target.write_text(table.replace('Pflichtwort', 'Verbotswort').replace(
            'unzugeordnet', 'Hinweis'), encoding='utf-8')
        result = daten(root, capsys)
        hit = next(t for t in result['treffer'] if t['satz'] == 'Muss bleiben.')
        assert hit['gruppe'] == 'Pflichtwort' and hit['klasse'] == 'Hinweis'
        assert 'ZUORDNUNG_KERN.md:5' in '\n'.join(result['hinweise'])
        assert 'Gruppe' in '\n'.join(result['hinweise'])
        target.write_text(table.replace('Muss bleiben.', 'Muss anders.'), encoding='utf-8')
        with pytest.raises(SystemExit) as exc:
            ri.main(['zaehlen', '--wurzel', str(root)])
        assert exc.value.code == 2
        assert 'ZUORDNUNG_KERN.md:5' in capsys.readouterr().err
    elif fall == 'unbeurteilt':
        target.write_text(table, encoding='utf-8')
        result = daten(root, capsys)
        assert sum(result['bereiche']['Kern']['von_hand'].values()) == 0
        assert len([t for t in result['treffer'] if t['bereich'] == 'Kern']) == 2
        short = lauf(root, capsys, '--tabelle', 'kern')
        assert '| Überschrift |' not in short and '| ohne Wort |' not in short
        assert lauf(root, capsys, '--tabelle', 'kern', '--alle') == table
    elif fall == 'herkunft':
        (root / 'AGENTS.md').write_text(
            '**Herkunftsangaben sind Pflicht:** Jetzt.\n\nMuss bleiben.\n\n'
            '## Herkunftsangaben sind Pflicht\n\nNie weg.\n\n'
            '<!--\n**Herkunft:** Muss im Kommentar bleiben.\n-->\n\nKein Verlust.\n',
            encoding='utf-8')
        result = daten(root, capsys)['bereiche']['Kern']
        assert result['summe'] == 4 and result['herkunft'] == 0
        assert result['ueberschriften'] == 1
    elif fall == 'kopfbreite':
        (root / 'AGENTS.md').write_text(
            '- | A | B |\n  |---|---|\n  | neutral | neutral | nie setzen |\n',
            encoding='utf-8')
        result = daten(root, capsys)
        assert result['bereiche']['Kern']['summe'] == 1
        assert result['treffer'][0]['satz'] == 'neutral | neutral | nie setzen'
        assert 'AGENTS.md:3' in '\n'.join(result['hinweise'])
    else:
        target.write_text(table + '| deadbeef1234 | x | Pflichtwort | Sperre | test_x | Muss alt. |\n',
                          encoding='utf-8')
        vorher = target.read_bytes()
        assert ri.main(['zaehlen', '--wurzel', str(root), '--tabelle', 'kern',
                        '--ausgabe', str(tmp_path / 'neu.md')]) == 0
        err = capsys.readouterr().err
        assert 'verwaist' in err and 'deadbeef1234' in err
        assert 'ZUORDNUNG_KERN.md:7' in err
        assert target.read_bytes() == vorher


def test_unmoegliches_datum_im_kopf(tmp_path, capsys):
    # Fehler: YAML-Timestamp wirft ValueError statt Exit 2 mit Dateiname.
    root = welt(tmp_path)
    (root / 'regeln/probe.md').write_text(KOPF.replace('name: Probe', 'name: Probe\nstand: 2026-02-30'),
                                         encoding='utf-8')
    with pytest.raises(SystemExit) as exc:
        ri.main(['zaehlen', '--wurzel', str(root)])
    assert exc.value.code == 2
    assert 'probe.md' in capsys.readouterr().err


def test_rueckzeiger_spalte(tmp_path, capsys):
    # Fehler: Nenner zaehlt nur P0/P1 oder leeres YAML-Zitat als Rueck-Zeiger.
    root = welt(tmp_path)
    (root / 'regeln/p0.md').write_text(KOPF.replace('P1', 'P0').replace('""', 'test_probe') + 'Nie weg.', encoding='utf-8')
    (root / 'regeln/p2.md').write_text(KOPF.replace('P1', 'P2') + 'Muss weg.', encoding='utf-8')
    (root / 'regeln/papier.md').write_text(
        '---\nart: vorlage\nmaschinell geprüft: ""\n---\nNie zählen.', encoding='utf-8')
    result = daten(root, capsys)
    assert result['rueckzeiger'] == {'nichtleer': 1, 'gesamt': 4}
    assert {r['rueckzeiger'] for r in result['regeln']} == {'', 'test_probe'}
    text = lauf(root, capsys)
    assert 'Rück-Zeiger' in text and '1 von 4' in text
    assert '| regeln/p0.md | P0 | 1 | test_probe |' in text
    assert '| regeln/probe.md | P1 | 1 | leer |' in text


@pytest.mark.parametrize('defekt', ['agents', 'null', 'kopf', 'yaml', 'doppelt', 'typ',
                                    'bytes', 'unlesbar', 'parser', 'kernkopf'])
def test_defekte_eingabe_bricht_laut_ab(tmp_path, capsys, monkeypatch, defekt):
    # Fehler: Auslassung oder Traceback statt Exit 2 bei nicht auswertbarer Eingabe.
    root = welt(tmp_path)
    p = root / 'regeln/probe.md'
    if defekt == 'agents':
        (root / 'AGENTS.md').rename(root / 'anders.md')
    elif defekt == 'kernkopf':
        (root / 'AGENTS.md').write_text('---\nname: [\n---\nNie weg.', encoding='utf-8')
    elif defekt == 'null':
        p.write_text(KOPF.replace('P1', 'P2'), encoding='utf-8')
    elif defekt in ('kopf', 'yaml', 'doppelt', 'typ'):
        text = {'kopf': 'Muss ohne Kopf.', 'yaml': '---\nbindung: [\n---\n',
                'doppelt': KOPF.replace('bindung: P1', 'bindung: P1\nbindung: P0'),
                'typ': KOPF.replace('bindung: P1', 'bindung: falsch')}[defekt]
        p.write_text(text, encoding='utf-8')
    elif defekt == 'bytes':
        p.write_bytes(b'\xff')
    elif defekt == 'unlesbar':
        original = Path.read_text

        def lesen(self, *args, **kwargs):
            if self == p:
                raise PermissionError('Fixture gesperrt')
            return original(self, *args, **kwargs)

        monkeypatch.setattr(Path, 'read_text', lesen)
    else:
        import builtins
        original = builtins.__import__

        def laden(name, *args, **kwargs):
            if name == 'markdown_it':
                raise ImportError('Fixture fehlt')
            return original(name, *args, **kwargs)

        monkeypatch.setattr(builtins, '__import__', laden)
    with pytest.raises(SystemExit) as exc:
        ri.main(['zaehlen', '--wurzel', str(root)])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert err.strip()
    if defekt == 'parser':
        assert 'markdown-it-py==4.2.0' in err
    elif defekt != 'null':
        assert ('AGENTS.md' if defekt in ('agents', 'kernkopf') else 'probe.md') in err
