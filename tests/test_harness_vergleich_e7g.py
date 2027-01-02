"""E7g regressions: offline, real readers and workspace setup, fake CLI and network."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_harness_vergleich_messen import huelle, journal
from test_harness_vergleich_paare import (
    antwort,
    arbeitsordner_attrappe,  # noqa: F401 -- shared OS boundary
    fahren,
    vorbereiten,
)

from scripts import harness_vergleich as hv
from scripts.bench.gobias import gobias_messung as gm
from scripts.bench.tempo_1169 import tempo_lauf as tempo

FIXTURE = Path(__file__).with_name('fixtures_opencode_export_224.json')
WORKSPACE_BUILDER = gm.pr2_baue_arbeitsordner


def cli_attrappe(ws, calls):
    def run(argv, **kwargs):
        calls.append(argv[1:])
        if argv[1:3] == ['session', 'list']:
            return SimpleNamespace(stdout=json.dumps([{'id': 's', 'directory': str(ws)}]), returncode=0)
        assert argv[1:] == ['session', 'export', 's']
        return SimpleNamespace(stdout=FIXTURE.read_text(encoding='utf-8'), returncode=0)
    return run


def test_opencode_export_224_liest_token_kosten_und_werkzeuge(tmp_path, monkeypatch):
    """Catch flat 2.4.4 messages; not future schema changes. Nearest: old nested reader test."""
    monkeypatch.setattr(gm, '_pr2_opencode_exe', lambda: 'opencode')
    monkeypatch.setattr(gm.subprocess, 'run', cli_attrappe(tmp_path, []))
    usage, tools = gm._pr2_sitzung_opencode(tmp_path)
    assert usage['gesamt'] == 19117 + 161 + 21 + 5376
    assert usage['kosten_usd'] == 0.0029928779999999996
    assert usage['spur_gelesen'] is True
    assert usage['gesamt_harness'] is None  # 2.4.4 does not export tokens.total.
    assert tools[0]['werkzeug'] == 'read'
    assert 'gilt-immer.md' in tools[0]['eingabe']
    assert tools[0]['abgewiesen'] is False


def test_tempo_lauf_nutzt_session_export(tmp_path):
    """Catch obsolete CLI and flat tool loss; not real compaction markers."""
    calls = []
    result = tempo.lese_opencode_sitzung(tmp_path, run=cli_attrappe(tmp_path, calls),
                                        which=lambda _: 'opencode')
    assert ['session', 'export', 's'] in calls
    assert result['tokens']['eingabe'] == 19117
    assert result['werkzeug_aufrufe'] == 1


def test_lauf_startet_ohne_budget_und_zaehlt_fehlende_kosten(tmp_path):
    """Catch cost starts barrier, not identity ambiguity. Nearest: budget missing-cost test."""
    root, _ = vorbereiten(tmp_path)
    state = fahren(root, tmp_path / 'j', antwort, budget_usd=None, reservierung_usd=None,
                   faelle_je_rolle={'plan': 1}, messung_leser=lambda s: [{
                       'huelle_id': s['kennung'], 'trace_id': s['kennung'], 'kosten_usd': None}])
    assert len(state['slots']) == 2
    assert state['kosten_fehlend'] == 2
    assert all(s['kosten_usd'] is None for s in state['slots'])
    assert state['stoppgrund'] is None


def test_lauf_unbekannter_start_sperrt_weiter(tmp_path):
    """Catch lost double-start protection without budget; not a provider failure."""
    root, _ = vorbereiten(tmp_path)
    calls = []

    def crash(*a, **k):
        calls.append(1)
        raise RuntimeError('unklar')

    with pytest.raises(RuntimeError, match='unklar'):
        fahren(root, tmp_path / 'j', crash, budget_usd=None, reservierung_usd=None)
    state = fahren(root, tmp_path / 'j', crash, budget_usd=None, reservierung_usd=None)
    assert calls == [1]
    assert state['stoppgrund'] == 'Unbekannter Startstatus'


def test_arbeitsordner_enthaelt_eingefrorene_regeln_beider_harnesses(tmp_path, monkeypatch):
    """Catch missing or unequal frozen bytes; not filesystem security policy."""
    # OS drive policy is not under test; temp workspace shares the repo drive.
    monkeypatch.setattr(gm, 'pr2_opencode_sperren', lambda *a: [])
    files = {'regeln/_wegweiser/gilt-immer.md': b'frozen\r\n', 'regeln/lage.md': b'\x00exact'}
    hashes = []
    for harness in ('pi', 'opencode'):
        ws = tmp_path / harness
        ws.mkdir()
        result = gm.pr2_richte_arbeitsordner_ein(
            ws, harness, b'role', hashlib.sha256(b'role').hexdigest(), tmp_path,
            zusatzdateien=files)
        for path, data in files.items():
            assert (ws / path).read_bytes() == data
            assert result[path] == hashlib.sha256(data).hexdigest()
        hashes.append({p: result[p] for p in files})
    assert hashes[0] == hashes[1]


@pytest.mark.parametrize('fehlend', [True, False])
def test_opencode_224_fehlende_kosten_und_abweisung(tmp_path, monkeypatch, fehlend):
    """Catch fabricated zero cost and lost flat denial text; not provider pricing."""
    data = json.loads(FIXTURE.read_bytes())
    m = data['messages'][0]
    if fehlend:
        del m['cost']
    else:
        m['cost'] = 0
    m['content'][0]['state'] = {'status': 'error', 'input': {'path': 'outside'},
                               'content': [{'type': 'text', 'text': 'rejected permission'}]}
    base = cli_attrappe(tmp_path, [])

    def run(argv, **kwargs):
        if argv[1:3] == ['session', 'list']:
            return base(argv, **kwargs)
        return SimpleNamespace(stdout=json.dumps(data), returncode=0)

    monkeypatch.setattr(gm, '_pr2_opencode_exe', lambda: 'opencode')
    monkeypatch.setattr(gm.subprocess, 'run', run)
    usage, tools = gm._pr2_sitzung_opencode(tmp_path)
    assert usage['kosten_usd'] == (None if fehlend else 0)
    assert tools[0]['abgewiesen'] is True


def test_lauf_uebergibt_regelbytes_und_slot_hashes(tmp_path, monkeypatch):
    """Catch disconnected setup parameter in the real PR2 path; not drive admission."""
    root, _ = vorbereiten(tmp_path)
    files = {'regeln/_wegweiser/gilt-immer.md': b'frozen\r\n', 'regeln/lage.md': b'\x00exact'}
    monkeypatch.setattr(hv, '_eingefrorene_regeln', lambda stand: files)
    monkeypatch.setattr(gm, 'pr2_baue_arbeitsordner', WORKSPACE_BUILDER)
    monkeypatch.setattr(gm, 'pr2_opencode_sperren', lambda *a: [])
    seen = []

    def adapter(cli, model, prompt, *, slot, workspace_root, **kw):
        ws = Path(workspace_root)
        assert {p: (ws / p).read_bytes() for p in files} == files
        assert slot['regeln_sha256'] == {p: hashlib.sha256(b).hexdigest() for p, b in files.items()}
        seen.append(cli)
        return antwort()

    state = fahren(root, tmp_path / 'j', adapter, faelle_je_rolle={'plan': 1})
    assert seen == ['pi', 'opencode']
    for slot in state['slots']:
        actual = slot['ergebnis']['arbeitsordner']['zusatz_sha256']
        assert {p: actual[p] for p in files} == slot['regeln_sha256']


@pytest.mark.parametrize('andere_huelle', [False, True])
def test_lauf_alter_kostenkonflikt_sperrt_nur_bei_anderer_huelle(tmp_path, andere_huelle):
    """Catch old journals retaining cost barrier; not live ingestion ambiguity."""
    root, _ = vorbereiten(tmp_path)
    target = tmp_path / 'j'
    state = fahren(root, target, antwort, faelle_je_rolle={'plan': 1})
    slot = state['slots'][0]
    old = {k: slot[k] for k in ('huelle_id', 'trace_id', 'kosten_usd')}
    slot['messkonflikt'] = {'bisher': old, 'neu': [dict(
        old, kosten_usd=0.2, huelle_id='other' if andere_huelle else old['huelle_id'])]}
    (target / 'journal.json').write_bytes(hv._json_bytes(state))
    resumed = fahren(root, target, antwort, faelle_je_rolle={'plan': 1}, versuch=2,
                     messung_leser=lambda s: [] if s['versuch'] == 1 else [{
                         'huelle_id': s['kennung'], 'trace_id': s['kennung'], 'kosten_usd': None}])
    assert len(resumed['slots']) == (2 if andere_huelle else 4)
    assert bool(resumed['stoppgrund']) == andere_huelle
    assert resumed['slots'][0].get('messkonflikt' if andere_huelle else 'kostenkonflikt')


def test_lauf_fehlende_regeln_sperren_vor_start(tmp_path, monkeypatch):
    """Catch starting a case without its frozen rules; not real missing git objects."""
    root, _ = vorbereiten(tmp_path)

    def missing(stand):
        raise ValueError('regeln/ fehlt im Eingabe-Commit')

    def forbidden(*a, **k):
        pytest.fail('Modell darf ohne Regeln nicht starten')

    monkeypatch.setattr(hv, '_eingefrorene_regeln', missing)
    state = fahren(root, tmp_path / 'j', forbidden)
    assert state['slots'] == []
    assert 'regeln/' in state['stoppgrund']
    assert state['fall_blockiert']


def generation(trace):
    return {'traceId': trace, 'type': 'GENERATION', 'endTime': '2026-12-21T10:01:00Z',
            'usageDetails': {'input': 10, 'output': 5, 'total': 15}, 'totalCost': 0.02}


@pytest.mark.parametrize('preis', [0.02, 0.0])
def test_messen_stabiler_kostenwert_ohne_fehlalarm(tmp_path, preis):
    """Catch false conflict from metrics rounding; not wrong list prices."""
    root = journal(tmp_path, {'a': {'kennung': 'a'}})
    metrik = preis + 1e-15 if preis else 0.0
    result = hv.messen(root, tmp_path / 'm.json',
                       huellen_leser=lambda *a, **k: [huelle('h', 't')],
                       beobachtungen_leser=lambda *a: [dict(generation('t'), totalCost=preis)],
                       # Existing metrics reader omits zero totals; priced generations prove zero.
                       kosten_leser=lambda hs: {'t': metrik} if preis else {})
    assert result['a'][0]['kosten_usd'] == preis
    slot = {'huelle_id': 'h', 'trace_id': 't', 'kosten_usd': metrik}
    hv._anreichern(slot, lambda s: result['a'])
    assert not slot.get('messkonflikt')


def test_messen_liest_beobachtungen_einmal_je_lauf(tmp_path):
    """Catch repeated project scans and rereading confirmed slots; not pagination implementation."""
    root = journal(tmp_path, {'a': {'kennung': 'a'}, 'b': {'kennung': 'b'},
                              'c': {'kennung': 'c', 'huelle_id': 'hc', 'trace_id': 'tc',
                                    'kosten_usd': 0.02}})
    calls, ids = [], []

    def envelopes(ident, *a, **kw):
        ids.append(ident)
        return [huelle('h' + ident, 't' + ident)]

    def observations(*args):
        calls.append(args)
        return [generation('ta'), generation('tb')]

    hv.messen(root, tmp_path / 'm.json', huellen_leser=envelopes,
              beobachtungen_leser=observations,
              kosten_leser=lambda hs: {h['traceId']: 0.02 for h in hs})
    assert len(calls) == 1
    assert set(ids) == {'a', 'b'}
