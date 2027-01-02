"""E7d offline contracts; no export/model/audit process is started."""
import json

import pytest

from scripts import harness_vergleich as hv


def test_baupaar_braucht_zulaessigen_export_und_eindeutiges_erstaudit(tmp_path):
    """E7d Tests: erster roter Test.

    Nächster: test_rollenauswahl_sperrt_bau_bis_e7d (nur Prüfrollen-Sperre).
    Fängt fehlenden Bauvertrag, unsichere Ziele und Selbstprüfung vor Start;
    fängt nicht reale Exportrechte oder Modellgüte.
    """
    assert callable(getattr(hv, 'baupaar', None)), 'Bau-Paar-Vertrag fehlt'
    calls = []
    options = {'ticket': tmp_path, 'laufwurzel': tmp_path / 'laeufe',
               'vorher_commit': 'abc', 'auftrag': b'fix\r\n', 'modell': 'bauer',
               'bauer_familie': 'builder', 'effort': 'high',
               'audit_fassung': {'pruefer': [{'familie': 'a', 'modell': 'a1'},
                                           {'familie': 'b', 'modell': 'b1'}],
                                'auftrag': 'Audit', 'lesefassung': 'diff',
                                'freigabe_beleg': 'offline-fixture'},
               'export_rechte_nachweis': None,
               'exporteur': lambda *a: calls.append(a),
               'adapter': lambda **k: calls.append(k),
               'gegencheck': lambda **k: calls.append(k),
               'huellen_leser': lambda w: [], 'bewerter': lambda w: None,
               'score_leser': lambda w: []}
    with pytest.raises(ValueError, match='Export'):
        hv.baupaar(**options)
    options['export_rechte_nachweis'] = 'offline-fixture: kein Live-Nachweis'
    for root in (tmp_path, tmp_path.parent / 'fremd', tmp_path / '.git' / 'lauf',
                 tmp_path / '..' / 'fremd'):
        with pytest.raises(ValueError, match='Ziel'):
            hv.baupaar(**dict(options, laufwurzel=root))
    options['audit_fassung']['pruefer'][0]['familie'] = 'builder'
    with pytest.raises(ValueError, match='Selbstpruefung'):
        hv.baupaar(**options)
    options['audit_fassung']['pruefer'][0]['familie'] = 'b'
    with pytest.raises(ValueError, match='Familien'):
        hv.baupaar(**options)
    assert calls == []
    foreign = tmp_path / 'foreign'
    (foreign / '.git').mkdir(parents=True)
    with pytest.raises(ValueError, match='Ziel'):
        hv.baupaar(**dict(options, ticket=foreign, laufwurzel=foreign / 'lauf'))
    assert calls == []


def welt(tmp_path, monkeypatch, *, urteile=('GO', 'GO'), fehler=None):
    """Only process/export/round-book/backend boundaries are faked."""
    import pruef_runden

    from scripts import langfuse_bewertung as lb

    rows, scores, events = {}, {}, []

    def huelle(oid, wid, start, meta, verdict=None):
        return {'id': oid, 'trace_id': 'trace-' + oid, 'start_time': start,
                'extra': {'metadata': dict(meta, welle_id=wid)},
                'feedback_stats': {'pruef_urteil': {'values': {verdict: 1}}}
                if verdict else {}}

    def export(commit, ziel):
        assert commit == 'before'
        assert not list(ziel.iterdir())
        (ziel / 'code.py').write_bytes(b'old\r\n')
        (ziel / 'binary').write_bytes(b'\x00\xff')
        events.append(('export', ziel))

    def adapter(**kw):
        events.append(('adapter', kw))
        workspace = kw['workspace_root']
        assert (workspace / 'code.py').read_bytes() == b'old\r\n'
        assert (workspace / 'binary').read_bytes() == b'\x00\xff'
        assert not (workspace / 'ergebnis.diff').exists()
        assert kw['prompt_file'].read_bytes() == b'fix\r\n'
        assert kw['timeout'] == 0
        wid = kw['welle_id']
        rows[wid] = [huelle('build-' + kw['cli'], wid, '2026-12-17T10:00:00Z',
                           {'anlass': 'bau', 'model': 'builder'})]
        (workspace / 'code.py').write_bytes(kw['cli'].encode() + b'\r\n')
        return {'meta': {'run_status': 'ok', 'adapter_exit': 0}, 'raw_output': 'done'}

    def audit(**kw):
        events.append(('audit', kw))
        assert kw['stufe'] == 'mittel'
        assert kw['rundenbuch'].parent.parent == kw['workspace_root'].parent
        assert kw['diff'].is_file()
        wid = kw['welle_id']
        if fehler == 'ausfall':
            raise OSError('audit offline')
        # Use the real round-book writer/reader. Only the canonical location is
        # redirected to tmp_path; _audit_sollplaetze itself is NOT replaced.
        book = pruef_runden.Buch(
            'audit', [kw['diff']], kw['diff'], kw['pruefung_id'], '',
            orte=(tmp_path, kw['rundenbuch'].parent), stufe='mittel',
            uhr=lambda: '2026-12-17T10:01:00Z')
        book.schreiben()
        monkeypatch.setattr(pruef_runden, 'git_orte',
                            lambda: (tmp_path, kw['rundenbuch'].parent))
        for i, verdict in enumerate(urteile):
            meta = {'anlass': 'pruefung', 'pruef_art': 'audit',
                    'pruefung_id': kw['pruefung_id'], 'pruef_platz': str(i),
                    'pruef_versuch': '1', 'model': kw['fassung']['pruefer'][i]['modell']}
            rows[wid].append(huelle('audit-' + wid + str(i), wid,
                                   '2026-12-17T10:01:00Z', meta, verdict))
        if fehler == 'welle':
            rows[wid][-1]['extra']['metadata']['welle_id'] = 'fremd'
        if fehler == 'zeit':
            for h in rows[wid][1:]:
                h['start_time'] = '2026-12-17T09:00:00Z'
        if fehler == 'rundenbuch':
            rows[wid][-1]['extra']['metadata']['pruefung_id'] = 'fremd'
        if fehler == 'modell':
            rows[wid][-1]['extra']['metadata']['model'] = 'builder'
        if fehler == 'nachbessern':
            (kw['workspace_root'] / 'code.py').write_bytes(b'repaired before score')

    def bewerten(wid):
        events.append(('bewerten', wid))
        # Fake scorer output, NOT a second evaluation algorithm.
        scores[wid] = [{'id': wid + '-score', 'name': lb.AUDIT_GO_NAME,
                        'subject': {'kind': 'observation', 'id': rows[wid][0]['id']},
                        'value': urteile == ('GO', 'GO'),
                        'comment': lb.AUDIT_ZUORDNUNG_MARKE}]
        if fehler == 'score':
            scores[wid][0]['subject']['id'] = 'other-build'

    options = {'ticket': tmp_path, 'laufwurzel': tmp_path / 'laeufe',
               'vorher_commit': 'before', 'auftrag': b'fix\r\n', 'modell': 'builder',
               'bauer_familie': 'builder-family', 'effort': 'high',
               'audit_fassung': {'pruefer': [{'familie': 'a', 'modell': 'a1'},
                                           {'familie': 'b', 'modell': 'b1'}],
                                'auftrag': 'Audit first diff', 'lesefassung': 'frozen',
                                'freigabe_beleg': 'offline-fixture'},
               'export_rechte_nachweis': 'offline-fixture: kein Live-Nachweis',
               'exporteur': export, 'adapter': adapter, 'gegencheck': audit,
               'huellen_leser': lambda w: rows[w], 'bewerter': bewerten,
               'score_leser': lambda w: scores[w],
               'manifest_sha256': 'manifest', 'fall': 'task', 'versuch': 1}
    return options, events


def test_baupaar_hat_identischen_start_und_getrennte_ergebnisse(tmp_path, monkeypatch):
    """E7d Dateien: 'Startbaum/Prompt bytegleich, Ergebnisse/Audits gegenseitig unsichtbar'.

    Nächster: test_adapter_transport_traegt_identitaet_und_unveraenderte_bytes
    (Prüfprompt, kein Startbaum). Fängt Ergebnis-Leak in den zweiten Start und
    vermischte Artefakte; fängt nicht reale CLI-Leserechte auf Geschwisterordner.
    """
    options, events = welt(tmp_path, monkeypatch)
    result = hv.baupaar(**options)
    a, b = result['slots']
    assert [s['status'] for s in result['slots']] == ['abgeschlossen'] * 2
    assert a['start_hashes'] == b['start_hashes']
    assert a['prompt_sha256'] == b['prompt_sha256'] == hv._sha(b'fix\r\n')
    assert a['end_hashes'] != b['end_hashes']
    assert a['welle_id'] != b['welle_id']
    assert a['audit_id'] != b['audit_id']
    assert [kind for kind, _ in events] == [
        'export', 'export', 'adapter', 'audit', 'bewerten', 'adapter', 'audit', 'bewerten']
    adapters = [v for k, v in events if k == 'adapter']
    audits = [v for k, v in events if k == 'audit']
    assert adapters[0]['workspace_root'] != adapters[1]['workspace_root']
    assert audits[0]['fassung'] == audits[1]['fassung']
    for slot, args in zip(result['slots'], adapters):
        side = args['workspace_root'].parent
        assert json.loads((side / 'kontrollstand.json').read_bytes())['end_hashes'] == slot['end_hashes']
        assert hv._sha((side / 'ergebnis.diff').read_bytes()) == slot['diff_sha256']
        assert slot['schluessel'] == hv._sha(hv._json_bytes([
            'manifest', 'task', slot['harness'], 1]))
    assert json.loads((options['laufwurzel'] / 'journal.json').read_bytes()) == result
    with pytest.raises(ValueError, match='frisch'):
        hv.baupaar(**options)
    with pytest.raises(ValueError, match='live'):
        hv.baupaar(**dict(options, offline=False))
    old_export = options['exporteur']

    def wechselnder_export(commit, ziel):
        old_export(commit, ziel)
        if ziel.parent.name == 'opencode':
            (ziel / 'binary').write_bytes(b'changed source')

    previous_starts = len([e for e in events if e[0] == 'adapter'])
    with pytest.raises(ValueError, match='Startbaum'):
        hv.baupaar(**dict(options, laufwurzel=tmp_path / 'wechsel', exporteur=wechselnder_export))
    assert len([e for e in events if e[0] == 'adapter']) == previous_starts


@pytest.mark.parametrize('urteile,fehler', [
    (('GO',), None), ((None, 'GO'), None), (('GO', 'GO'), 'ausfall'),
    (('GO', 'GO'), 'zeit'), (('GO', 'GO'), 'welle'),
    (('GO', 'GO'), 'rundenbuch'), (('GO', 'GO'), 'modell'),
    (('GO', 'GO'), 'nachbessern'),
])
def test_audit_ausfall_bleibt_unbekannt(tmp_path, monkeypatch, urteile, fehler):
    """E7d Audit-Zuordnung konkret: 'ausgefallenes/unvollständiges Audit → unbekannt, nicht 0'.

    Nächster: test_budget_blockiert_bei_fehlenden_kosten (fehlende Kosten,
    nicht Audit). Fängt Ausfall/fehlenden Platz/fremde Welle/falsche Zeit;
    fängt nicht echte Audit-CLI-Ausfälle oder Rundenbuch-Schreibrechte.
    """
    options, events = welt(tmp_path, monkeypatch, urteile=urteile, fehler=fehler)
    result = hv.baupaar(**options)
    assert result['slots']
    assert all(s['audit_go_runde1'] is None for s in result['slots'])
    assert all(s['audit_grund'] for s in result['slots'])
    assert not [e for e in events if e[0] == 'bewerten']


@pytest.mark.parametrize('urteile,fehler,expected', [
    (('GO', 'GO'), None, 1), (('NO-GO', 'GO'), None, 0),
    (('GO', 'GO'), 'score', None),
])
def test_baupaar_score_gehoert_zur_richtigen_huelle(tmp_path, monkeypatch, urteile, fehler, expected):
    """E7d Audit-Zuordnung konkret: 'Score via `werte_fuer_welle()` im Starter an exakt diese Bau-Hülle'.

    Nächster: test_manifest_bau_bindet_huelle_ohne_erfundene_produzentenfelder
    (historischer Score, kein neuer Bau). Fängt vertauschte Bau-Score-Subjects
    und Adapter-Exit als GO; fängt nicht reale Score-Schreibrechte/Backend.
    """
    options, events = welt(tmp_path, monkeypatch, urteile=urteile, fehler=fehler)
    result = hv.baupaar(**options)
    assert all(s['audit_go_runde1'] == expected for s in result['slots'])
    assert [v for k, v in events if k == 'bewerten'] == [s['welle_id'] for s in result['slots']]
    if expected is not None:
        for slot in result['slots']:
            assert slot['audit_scores'][0]['subject']['id'] == slot['huelle_id']
    else:
        assert 'Score' in result['slots'][0]['audit_grund']
