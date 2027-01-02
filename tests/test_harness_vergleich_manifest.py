"""Offline E7a contract: no network, historical inputs only."""
import copy
import hashlib
import importlib
import json
from pathlib import Path

import pytest


def api():
    return importlib.import_module('scripts.harness_vergleich')


def snapshot(n=30, role='plan'):
    items, scores, huellen = [], [], []
    for i in range(n):
        pid, hid = f'p{i:03}', f'h{i:03}'
        verdict = 'NO-GO' if i % 2 == 0 else 'GO'
        meta = {'pruefung_id': pid, 'pruef_platz': '1', 'pruef_versuch': '1',
                    'model': 'test-model', 'pruef_art': role, 'commit': 'a' * 40,
                    'stand': 'sauber', 'rekonstruierbar': 'voll'}
        text = f'Auftrag {i}\r\nUnverkuerzt ä'
        paper = 'Historischer Text\r\n'
        items.append({'id': f'i{i:03}', 'created_at': '2026-12-01T00:00:00Z',
                          'metadata': meta, 'expected': {'verdict': verdict, 'begruendung': 'SECRET'},
                          'input': {'prompt': text, 'papier': [{'name': 'plan.md', 'text': paper,
                          'sha256': hashlib.sha256(paper.encode()).hexdigest()}]}})
        name = 'fund_bestaetigt' if verdict == 'NO-GO' else 'go_nachpruefung'
        scores.append({'id': f'{pid}-1-{name}', 'name': name,
                           'subject': {'kind': 'observation', 'id': hid},
                           'value': 1 if verdict == 'NO-GO' else 'stimmte'})
        huellen.append({'id': hid, 'extra': {'metadata': copy.deepcopy(meta)}})
    return {'items': items, 'scores': scores, 'huellen': huellen}


def test_manifest_bindet_score_an_item_versuch_und_bytehash(tmp_path):
    """Fängt fremdes Subject/Versuch, Leak, Byteänderung; nicht historische Wahrheit."""
    hv = api()
    # Regression R1: actual harvested Kontra expected has no befundreferenz.
    kontra = hv.manifest_bauen(snapshot(role='kontra'), tmp_path / 'kontra')
    assert kontra['rollen']['kontra']['startbar']
    loaded_kontra = hv.pruefgut_exportieren(kontra, tmp_path / 'kontra', 'kontra')
    assert len(loaded_kontra['faelle']) == 30
    assert {f['soll'] for f in loaded_kontra['faelle']} == {'GO', 'NO-GO'}
    data = snapshot()
    data['scores'][0]['subject']['id'] = 'h001'
    result = hv.manifest_bauen(data, tmp_path / 'bad')
    assert not result['rollen']['plan']['startbar']
    assert any('Bindung' in x['grund'] for x in result['ausgeschlossen'])
    data = snapshot()
    data['huellen'][0]['extra']['metadata']['pruef_versuch'] = '2'
    assert not hv.manifest_bauen(data, tmp_path / 'versuch')['rollen']['plan']['startbar']
    data = snapshot()
    data['huellen'].append(copy.deepcopy(data['huellen'][0]))
    assert not hv.manifest_bauen(data, tmp_path / 'duplicate')['rollen']['plan']['startbar']
    data = snapshot()
    data['scores'].append(copy.deepcopy(data['scores'][0]))
    assert not hv.manifest_bauen(data, tmp_path / 'score-duplicate')['rollen']['plan']['startbar']
    data = snapshot()
    result = hv.manifest_bauen(data, tmp_path / 'ok')
    case = result['faelle'][0]
    prompt = (tmp_path / 'ok' / case['prompt_datei']).read_bytes()
    assert b'SECRET' not in prompt and b'\r\n' in prompt
    assert hashlib.sha256(prompt).hexdigest() == case['prompt_sha256']
    assert json.loads((tmp_path / 'ok' / case['item_datei']).read_bytes()) == data['items'][0]
    assert hv.prompt_pruefen(tmp_path / 'ok', case) == prompt
    manifest_bytes = (tmp_path / 'ok' / 'manifest.json').read_bytes()
    assert (tmp_path / 'ok' / 'manifest.sha256').read_bytes().strip() == hashlib.sha256(manifest_bytes).hexdigest().encode()
    (tmp_path / 'ok' / 'manifest.json').write_bytes(manifest_bytes + b' ')
    with pytest.raises(ValueError, match='Hashabweichung: Manifest'):
        hv.pruefgut_exportieren(result, tmp_path / 'ok', 'plan')
    (tmp_path / 'ok' / case['prompt_datei']).write_bytes(prompt.replace(b'\r\n', b'\n'))
    with pytest.raises(ValueError, match='Hash'):
        hv.prompt_pruefen(tmp_path / 'ok', case)


def test_manifest_bau_bindet_huelle_ohne_erfundene_produzentenfelder(tmp_path):
    """Fängt erfundenes aufgabe_id in Hüllen; keine historische Aufgabenrekonstruktion."""
    hv = api()
    data = snapshot(role='bau')
    for i, (item, huelle, score) in enumerate(zip(data['items'], data['huellen'], data['scores'])):
        # _trace_felder() emits welle_id/model, never aufgabe_id/huelle_id.
        huelle['extra']['metadata'] = {'welle_id': 'welle-1', 'model': 'test-model',
                                     'rolle': 'bauer', 'pruef_art': 'unbekannt'}
        # Task assignment is explicit snapshot evidence, NOT an adapter field.
        item['metadata'].update(welle_id='welle-1', huelle_id=huelle['id'],
                                aufgabe_id=f'etappe-{i}')
        score.update(id=f"welle-1-{huelle['id']}-audit_go_runde1",
                     name='audit_go_runde1', value=i % 2)
    result = hv.manifest_bauen(data, tmp_path / 'bau')
    assert result['rollen']['bau']['startbar']
    assert len(hv.pruefgut_exportieren(result, tmp_path / 'bau', 'bau')['faelle']) == 30
    assert {f['unabhaengige_id'] for f in result['faelle']} == {f'etappe-{i}' for i in range(30)}
    # No guessing of task identity from wave/model/observation.
    del data['items'][0]['metadata']['aufgabe_id']
    data['scores'][1]['subject']['id'] = 'fremde-huelle'
    data['huellen'][2]['extra']['metadata']['model'] = 'fremdes-modell'
    data['huellen'][3]['extra']['metadata']['welle_id'] = 'fremde-welle'
    result = hv.manifest_bauen(data, tmp_path / 'invalid')
    assert not result['rollen']['bau']['startbar']
    assert {r['item_id'] for r in result['ausgeschlossen']} == {'i000', 'i001', 'i002', 'i003'}
    # Multiple historical attempts of one task never become independent cases.
    data = snapshot(role='bau')
    for i, (item, huelle, score) in enumerate(zip(data['items'], data['huellen'], data['scores'])):
        item['metadata'].update(welle_id='welle-1', huelle_id=huelle['id'], aufgabe_id='eine-etappe')
        huelle['extra']['metadata'] = {'welle_id': 'welle-1', 'model': 'test-model'}
        score.update(id=f"welle-1-{huelle['id']}-audit_go_runde1", name='audit_go_runde1', value=i % 2)
    result = hv.manifest_bauen(data, tmp_path / 'dedup')
    assert result['rollen']['bau']['anzahl'] == 1
    assert not result['rollen']['bau']['startbar']


@pytest.mark.parametrize('bad_metadata', [None, {}, {'pruef_art': 'nicht-zugelassen'}])
def test_manifest_meldet_fehlende_oder_ungueltige_rolle(tmp_path, bad_metadata):
    """Fängt Abbruch statt Einzelausschluss; nicht beliebig kaputtes Snapshot-JSON."""
    data = snapshot()
    invalid = copy.deepcopy(data['items'][0])
    invalid['id'] = 'invalid'
    if bad_metadata is None:
        del invalid['metadata']
    else:
        invalid['metadata'] = bad_metadata
    data['items'].append(invalid)
    result = api().manifest_bauen(data, tmp_path)
    assert result['rollen']['plan']['startbar']
    assert set(result['rollen']) == {'plan'}
    assert len(result['ausgeschlossen']) == 1
    rejected = result['ausgeschlossen'][0]
    assert rejected['item_id'] == 'invalid' and rejected['grund']


def test_manifest_korrigierte_urteile_und_unentscheidbar(tmp_path):
    """Fängt bestätigungs-only Filter und offene Korrektur; nicht Router-Wahrheit."""
    hv = api()
    data = snapshot(36)
    data['scores'][0]['value'] = 0  # NO-GO rejected -> GO
    data['scores'][1]['value'] = 'uebersehen'
    correction = copy.deepcopy(data['scores'][1])
    correction.update(id='p001-1-go_sichtung', name='go_sichtung', value='bestaetigt')
    data['scores'].append(correction)  # GO corrected -> NO-GO
    data['scores'][2]['value'] = 'unentscheidbar'
    data['scores'][3]['value'] = 'uebersehen'  # no confirmed correction
    result = hv.manifest_bauen(data, tmp_path)
    refs = {f['item_id']: f['referenz'] for f in result['faelle']}
    assert refs['i000'] == 'GO' and refs['i001'] == 'NO-GO'
    assert 'i002' not in refs and 'i003' not in refs
    assert len(result['ausgeschlossen']) >= 2
    corrected = next(f for f in result['faelle'] if f['item_id'] == 'i001')
    assert corrected['ursprung'] == 'GO' and len(corrected['wertung']) == 2
    assert corrected['huelle']['id'] == 'h001'
    assert result['rollen']['plan']['startbar']
    audit = snapshot(role='audit')
    audit['items'].append(copy.deepcopy(audit['items'][0]))
    audit['items'][-1]['expected']['verdict'] = 'GO'
    res = hv.manifest_bauen(audit, tmp_path / 'audit')
    assert not res['rollen']['audit']['startbar']
    assert any('Unterzeilen' in x['grund'] for x in res['ausgeschlossen'])


def test_manifest_prueft_finale_promptgroesse(tmp_path):
    """Fängt finale Zeichen/Byte-Verwechslung und fehlende Papiere; kein CLI-Kontexttest."""
    hv = api()
    data = snapshot(32)
    overhead = len(hv.prompt_bauen(data['items'][0])) - len(data['items'][0]['input']['prompt'])
    data['items'][0]['input']['prompt'] = 'ä' * (60000 - overhead)
    data['items'][1]['input']['prompt'] = 'ä' * (59999 - overhead)
    result = hv.manifest_bauen(data, tmp_path)
    assert any(x['item_id'] == 'i000' and '60000' in x['grund'] for x in result['ausgeschlossen'])
    case = next(f for f in result['faelle'] if f['item_id'] == 'i001')
    assert case['prompt_zeichen'] == 59999
    assert case['prompt_bytes'] > 60000
    data = snapshot()
    del data['items'][0]['input']['papier'][0]['text']
    assert not hv.manifest_bauen(data, tmp_path / 'missing')['rollen']['plan']['startbar']


def test_manifest_zaehlt_unabhaengige_faelle(tmp_path):
    """Fängt Wiederholungen, Auswahlreihenfolge und ungültigen PR2-Block; keine Live-Historie."""
    hv = api()
    data = snapshot()
    duplicate = copy.deepcopy(data['items'][0])
    duplicate['id'] = 'z-neuer'
    duplicate['created_at'] = '2026-12-02T00:00:00Z'
    data['items'].append(duplicate)
    result = hv.manifest_bauen(data, tmp_path / 'ok')
    assert result['rollen']['plan']['anzahl'] == 30
    assert result['faelle'][0]['item_id'] == 'z-neuer'
    assert result['faelle'][1]['item_id'] == 'i001'  # stable ID tie-break
    loaded = hv.pruefgut_exportieren(result, tmp_path / 'ok', 'plan')
    expected = {f['fall']: f for f in result['faelle']}
    assert {f['fall'] for f in loaded['faelle']} == set(expected)
    assert [f['fall'] for f in loaded['faelle']] == result['rollen']['plan']['reihenfolge']
    assert loaded['block'] == result['rollen']['plan']['fruehabbruch_block']
    for f in loaded['faelle']:
        assert f['soll'] == expected[f['fall']]['referenz']
        assert f['fall_sha256'] == expected[f['fall']]['prompt_sha256']
        assert hashlib.sha256(Path(f['fall_datei']).read_bytes()).hexdigest() == f['fall_sha256']
        assert 'alt' not in f['schluessel']
        assert list(Path(f['stand_ordner']).iterdir()) == [Path(f['fall_datei'])]
        assert b'SECRET' not in Path(f['fall_datei']).read_bytes()
    assert sum(f['soll'] == 'NO-GO' for f in loaded['faelle'][:20]) == 12
    assert sum(f['soll'] == 'GO' for f in loaded['faelle'][:20]) == 8
    kenn_path = tmp_path / 'ok' / 'pr2-plan' / 'kennliste_r1.json'
    kenn = json.loads(kenn_path.read_bytes())
    kenn['fruehabbruch_block'] = kenn['fruehabbruch_block'][:19]
    kenn_path.write_bytes(json.dumps(kenn).encode())
    from scripts.bench.gobias.gobias_messung import pr2_lade_pruefgut
    with pytest.raises(ValueError, match='Fruehabbruch'):
        pr2_lade_pruefgut(1, belege=kenn_path.parent.resolve())
    outside_go = next(i for i, fid in enumerate(kenn['reihenfolge'])
                      if i >= 20 and expected[fid]['referenz'] == 'GO')
    kenn['reihenfolge'][0], kenn['reihenfolge'][outside_go] = (
        kenn['reihenfolge'][outside_go], kenn['reihenfolge'][0])
    kenn['fruehabbruch_block'] = kenn['reihenfolge'][:20]
    kenn_path.write_bytes(json.dumps(kenn).encode())
    with pytest.raises(ValueError, match='Fehler'):
        pr2_lade_pruefgut(1, belege=kenn_path.parent.resolve())
    data['items'] = data['items'][:-2] + [duplicate]
    res = hv.manifest_bauen(data, tmp_path / 'short')
    assert not res['rollen']['plan']['startbar']
    with pytest.raises(ValueError, match='Zulassungsluecke'):
        hv.pruefgut_exportieren(res, tmp_path / 'short', 'plan')
    snap_path = tmp_path / 'snapshot.json'
    snap_path.write_bytes(json.dumps(snapshot()).encode())
    assert hv.main(['manifest', '--schnappschuss', str(snap_path),
                    '--ausgabe', str(tmp_path / 'cli')]) == 0
    assert (tmp_path / 'cli' / 'pr2-plan' / 'kennliste_r1.json').exists()
    with pytest.raises(ValueError, match='leer'):
        hv.main(['manifest', '--schnappschuss', str(snap_path),
                 '--ausgabe', str(tmp_path / 'cli')])
    # The injected readers stand at the network boundary, admission remains real.
    data = snapshot()
    calls = []
    def score_reader(name):
        calls.append(name)
        return [s for s in data['scores'] if s['name'] == name]
    read = hv.schnappschuss_lesen(['fixture'], lambda items: data['huellen'],
                                beispiel_leser=lambda name: data['items'], score_leser=score_reader)
    # Reader concatenates score-name batches; source interleaving is not contractual.
    assert read['items'] == data['items'] and read['huellen'] == data['huellen']
    assert sorted(read['scores'], key=lambda s: s['id']) == sorted(data['scores'], key=lambda s: s['id'])
    assert calls == list(hv.SCORE_NAMEN)
    empty_path = tmp_path / 'empty.json'
    empty_path.write_bytes(json.dumps({'items': [], 'scores': [], 'huellen': []}).encode())
    assert hv.main(['manifest', '--schnappschuss', str(empty_path),
                    '--ausgabe', str(tmp_path / 'empty')]) == 2


def test_manifest_ausfaelle_zaehlen_spaete_ausschluesse(tmp_path):
    """Fängt unvollständige Ausfallzählung; nicht historische Rollenzulassung.

    Nächster: test_manifest_zaehlt_unabhaengige_faelle (keine Ausfallzählung).
    E7a Vertrag: "tatsächliche Verteilung und Ausfälle der Zulassung ausweisen".
    """
    data = snapshot(34)
    duplicate = copy.deepcopy(data['items'][0])
    duplicate['id'] = 'duplicate'
    data['items'].append(duplicate)
    result = api().manifest_bauen(data, tmp_path)
    counts = result['rollen']['plan']['ausfaelle']
    assert counts['Doppeltes unabhaengiges Ereignis'] == 1
    assert counts['Nicht ausgewaehlt: Fallzahl/Schichtung'] == 4
    assert sum(counts.values()) == len(result['ausgeschlossen']) == 5


@pytest.mark.parametrize('feld', ['input', 'expected'])
def test_manifest_audit_item_ohne_input_wird_ausgeschlossen(tmp_path, feld):
    """Fängt Audit-Vorabscan-Abbruch; nicht beliebig kaputte Snapshot-Skalare.

    Nächster: test_manifest_meldet_fehlende_oder_ungueltige_rolle (nur Metadaten).
    E7a Vertrag: "`unentscheidbar` oder uneindeutige Korrektur bleibt ausgeschlossen mit Grund, nicht in eine binäre Antwort raten".
    """
    data = snapshot(role='audit')
    invalid = copy.deepcopy(data['items'][0])
    invalid['id'] = 'audit-invalid'
    del invalid[feld]
    data['items'].append(invalid)
    result = api().manifest_bauen(data, tmp_path)
    assert result['rollen']['audit']['startbar']
    assert len(result['ausgeschlossen']) == 1
    rejected = result['ausgeschlossen'][0]
    assert rejected['item_id'] == 'audit-invalid' and feld in rejected['grund']
