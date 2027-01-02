"""E7f offline measurement join. Only reader boundaries are replaced."""
import json
import socket
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import harness_vergleich as hv
from scripts import langfuse_modell_bericht as bericht
from scripts import langfuse_modelle, spuren_backend
from scripts.bench.gobias import gobias_messung as gm

# Betroffene Dateien: scripts/harness_vergleich.py, dieser neue Test.
# Abhaengigkeiten unveraendert: spuren_backend.huellen_zu_pruefung,
# langfuse_modell_bericht.kosten_holen, lauf und _anreichern; weitere leer.
# Verify RED: bisher fehlt messen; die CLI erzeugt keine konsumierbare Join-Datei.
# Nachbau cr-1: echte _als_lauf-Form scheitert am Kosten-Leser-Vertrag.
# Betroffen: scripts/harness_vergleich.py und diese Datei; neue Dateien: leer.
# Abhaengigkeiten: _als_lauf, kosten_holen, beobachtungen_holen, FileLock,
# _anreichern und CLI; deren Quelldateien bleiben unveraendert.


@pytest.fixture(autouse=True)
def kein_netz(monkeypatch):
    def verboten(*args, **kwargs):
        pytest.fail('Netz im Offline-Test')
    monkeypatch.setattr(socket.socket, 'connect', verboten)
    monkeypatch.setattr(langfuse_modelle, 'beobachtungen_holen', lambda *a: [
        {'id': 'g-' + trace, 'traceId': trace, 'type': 'GENERATION',
         'endTime': '2026-12-21T10:01:00Z',
         'usageDetails': {'input': 10, 'output': 5, 'total': 15},
         # ta's reader reports 0.03; generations must describe the same price.
         'totalCost': 0.03 if trace == 'ta' else 0.02}
        for trace in ('t', 'ta', 't1', 't2')])


def journal(tmp_path, slots):
    root = tmp_path / 'journal'
    root.mkdir()
    # Corrected audit fixture: completeness belongs to pi, not every harness.
    for slot in slots.values():
        slot.setdefault('harness', 'pi')
        slot.setdefault('status', 'abgeschlossen')
        slot.setdefault('ergebnis', {'verbrauch': gm._pr2_pi_verbrauch({'meta': {
            'pi_verbrauch': {'anfragen': 1, 'token_vollstaendig': True,
                            'eingabe': 10, 'cache_lesen': 0, 'cache_schreiben': 0,
                            'ausgabe': 5}}})})
    (root / 'journal.json').write_text(json.dumps({'slots': list(slots.values())}), encoding='utf-8')
    return root


def huelle(ident, trace):
    return spuren_backend._als_lauf({'id': ident, 'traceId': trace,
                                    'startTime': '2026-12-21T10:00:00Z'})


def echter_verbrauch(monkeypatch, tmp_path, harness, *, cache=False, denken=0):
    """Use production journal producers; replace only opencode's CLI boundary."""
    # Source: read-only probe journal, pi totals copied, no runtime dependency.
    eingabe, ausgabe, lesen, schreiben = (177258, 43944, 6128640, 0) if cache else (10, 5, 0, 0)
    if harness == 'pi':
        verbrauch = gm._pr2_pi_verbrauch({'meta': {'pi_verbrauch': {
            'anfragen': 74 if cache else 1, 'eingabe': eingabe, 'ausgabe': ausgabe,
            'cache_lesen': lesen, 'cache_schreiben': schreiben,
            'token_vollstaendig': True}}})
    else:
        schreiben = 7 if cache else 0  # Exercise both Langfuse cache types.
        daten = {'messages': [{'info': {'role': 'assistant', 'cost': 0.02,
                 'tokens': {'input': eingabe, 'output': ausgabe, 'reasoning': denken,
                            'cache': {'read': lesen, 'write': schreiben},
                            'total': eingabe + ausgabe + denken + lesen + schreiben}},
                              'parts': []}]}
        monkeypatch.setattr(gm, '_pr2_opencode_exe', lambda: 'offline-opencode')

        def cli(argv, **kwargs):
            if argv[1:3] == ['session', 'list']:
                return SimpleNamespace(stdout=json.dumps([{'id': 's', 'directory': str(tmp_path)}]))
            # opencode 2.4.4, Kommentar 7930831229: session owns export now.
            assert argv[1:] == ['session', 'export', 's']
            return SimpleNamespace(stdout=json.dumps(daten))

        monkeypatch.setattr(gm.subprocess, 'run', cli)
        verbrauch, _ = gm._pr2_sitzung_opencode(tmp_path)
        assert 'token_vollstaendig' not in verbrauch
    # Source: e2_vorab_messung.md, normalize_generic_usage subtracts cache from input.
    generation = {'id': 'g', 'traceId': 't', 'type': 'GENERATION',
                  'endTime': '2026-12-21T10:01:00Z', 'totalCost': 0.02,
                  'usageDetails': {'input': eingabe, 'input_cached_tokens': lesen,
                                   'input_cache_creation': schreiben,
                                   'output': ausgabe + denken, 'total': verbrauch['gesamt']}}
    return verbrauch, generation


def messen_und_lauf_lesen(tmp_path, harness, verbrauch, generation, *, kosten=0.02):
    root = journal(tmp_path, {'s': {'kennung': 'k', 'harness': harness,
                                  'ergebnis': {'verbrauch': verbrauch}}})
    target = tmp_path / 'm.json'
    hv.messen(root, target, huellen_leser=lambda *a, **k: [huelle('h', 't')],
              beobachtungen_leser=lambda *a: [generation], kosten_leser=lambda hs: {'t': kosten})
    slot = {'kennung': 'k', 'status': 'abgeschlossen', 'kosten_usd': None}
    # Same closure used by main(lauf --messungen), not just the writer return value.
    hv._anreichern(slot, lambda s: json.loads(target.read_bytes()).get(s['kennung'], []))
    return slot


def test_r3_cr1_opencode_ohne_pi_flag(tmp_path, monkeypatch):
    """Catch opencode's missing pi flag, not reasoning or cache normalization."""
    v, g = echter_verbrauch(monkeypatch, tmp_path, 'opencode')
    slot = messen_und_lauf_lesen(tmp_path, 'opencode', v, g)
    assert slot['kosten_usd'] == 0.02
    assert (slot['huelle_id'], slot['trace_id']) == ('h', 't')


@pytest.mark.parametrize('harness', ['pi', 'opencode'])
def test_r3_cr2_cache_ist_eingabe(tmp_path, monkeypatch, harness):
    """Catch cache subtypes lost in both comparisons, not live ingestion."""
    v, g = echter_verbrauch(monkeypatch, tmp_path, harness, cache=True,
                           denken=3 if harness == 'opencode' else 0)
    slot = messen_und_lauf_lesen(tmp_path, harness, v, g)
    assert slot['kosten_usd'] == 0.02
    assert (slot['huelle_id'], slot['trace_id']) == ('h', 't')


@pytest.mark.parametrize('kosten', [0.01, 0.02 + 1e-12, 0.02 - 1e-12])
def test_r3_cr3_kosten_nach_generationen_abgleichen(tmp_path, monkeypatch, capsys, kosten):
    """Catch lagging metrics and read order, not price-table correctness."""
    v, g = echter_verbrauch(monkeypatch, tmp_path, 'pi')
    root = journal(tmp_path, {'s': {'kennung': 'k', 'ergebnis': {'verbrauch': v}}})
    calls = []
    # Two priced generations, not just equality against one observation's price.
    g = dict(g, totalCost=0.012, usageDetails={'input': 6, 'output': 3, 'total': 9})
    g2 = dict(g, id='g2', totalCost=0.008,
              usageDetails={'input': 4, 'output': 2, 'total': 6})

    def generationen(*args):
        calls.append('generationen')
        return [g, g2]

    def preise(hs):
        calls.append('kosten')
        return {'t': kosten}

    target = tmp_path / 'm.json'
    hv.messen(root, target, huellen_leser=lambda *a, **k: [huelle('h', 't')],
              beobachtungen_leser=generationen, kosten_leser=preise)
    slot = {'kennung': 'k', 'kosten_usd': None}
    hv._anreichern(slot, lambda s: json.loads(target.read_bytes())[s['kennung']])
    # E7g cr-1: write the stable generation sum, not noisy metrics.
    assert slot['kosten_usd'] == (None if kosten == 0.01 else 0.02)
    assert calls == ['generationen', 'kosten']
    if kosten == 0.01:
        assert 'Kostensumme' in capsys.readouterr().out


def test_r3_cr4_opencode_reasoning_ist_ausgabe(tmp_path, monkeypatch):
    """Catch reasoning assigned to input, independently of cache."""
    v, g = echter_verbrauch(monkeypatch, tmp_path, 'opencode', denken=3)
    slot = messen_und_lauf_lesen(tmp_path, 'opencode', v, g)
    assert slot['kosten_usd'] == 0.02
    assert (slot['huelle_id'], slot['trace_id']) == ('h', 't')


@pytest.mark.parametrize('ergebnis', [None, {'verbrauch': None}, {}])
@pytest.mark.parametrize('hat_huelle', [True, False])
def test_r3_cr5_unbekannt_braucht_handmessung(tmp_path, capsys, ergebnis, hat_huelle):
    """Catch missing manual recovery guidance, never derive unproven usage."""
    root = journal(tmp_path, {'s': {'kennung': 'k', 'status': 'unbekannt',
                                  'ergebnis': ergebnis}})
    result = hv.messen(root, tmp_path / 'm.json',
                       huellen_leser=lambda *a, **k: [huelle('h', 't')] if hat_huelle else [],
                       kosten_leser=lambda hs: {'t': 0.02},
                       beobachtungen_leser=lambda *a: pytest.fail('Unbelegter Verbrauch'))
    if hat_huelle:
        assert result['k'][0]['kosten_usd'] is None
    else:
        assert result['k'] == []
    out = capsys.readouterr().out
    assert 'von Hand' in out and 'unbekannt' in out and 'Verbrauch' in out


def test_cr1_messen_uebersetzt_echte_backend_form(tmp_path):
    """cr-1: echte Backend-Form muss den bestehenden Kostenleser erreichen."""
    root = journal(tmp_path, {'s': {'kennung': 'k'}})
    huelle = spuren_backend._als_lauf({
        'id': 'h', 'traceId': 't', 'startTime': '2026-12-21T10:00:00Z'})
    gesehen = []

    def kosten(hs):
        gesehen.extend(hs)
        assert hs[0]['traceId'] == 't'
        assert bericht._hstart(hs[0]).year == 2026
        return {}

    result = hv.messen(root, tmp_path / 'm.json',
                       huellen_leser=lambda *a, **k: [huelle], kosten_leser=kosten)
    assert gesehen
    assert result['k'] == [{'huelle_id': 'h', 'trace_id': 't', 'kosten_usd': None}]


@pytest.mark.parametrize('fall', ['teil_ingestiert', 'teil_bepreist', 'offen',
                                  'token_unvollstaendig', 'vollstaendig'])
def test_cr2_messen_verwirft_teilsummen(tmp_path, monkeypatch, capsys, fall):
    """cr-2: nur vollstaendige, bepreiste Generationen duerfen Starts entsperren."""
    # E7h: completeness includes explicitly proven unused cache in the journal.
    verbrauch = {'token_vollstaendig': fall != 'token_unvollstaendig',
                 'eingabe': 10, 'ausgabe': 5, 'gesamt': 15,
                 'cache_lesen': 0, 'cache_schreiben': 0}
    root = journal(tmp_path, {'s': {'kennung': 'k',
                                  'status': 'aktiv' if fall == 'offen' else 'abgeschlossen',
                                  'ergebnis': {'verbrauch': verbrauch}}})
    hs = [spuren_backend._als_lauf({'id': 'h', 'traceId': 't',
                                  'startTime': '2026-12-21T10:00:00Z'})]
    generationen = [{'id': 'g', 'traceId': 't', 'type': 'GENERATION',
                     'endTime': '2026-12-21T10:01:00Z',
                     'usageDetails': {'input': 10, 'output': 5, 'total': 15},
                     'totalCost': 0.02}]
    if fall == 'teil_ingestiert':
        generationen[0]['usageDetails'] = {'input': 4, 'output': 1, 'total': 5}
    if fall == 'teil_bepreist':
        generationen[0]['totalCost'] = None
    monkeypatch.setattr(langfuse_modelle, 'beobachtungen_holen', lambda *a: generationen)
    target = tmp_path / 'm.json'
    hv.messen(root, target, huellen_leser=lambda *a, **k: hs,
              kosten_leser=lambda hs: {'t': 0.02})
    rows = json.loads(target.read_bytes())['k']
    assert rows[0]['kosten_usd'] == (0.02 if fall == 'vollstaendig' else None)
    slot = {'kennung': 'k', 'kosten_usd': None, 'status': 'abgeschlossen'}
    hv._anreichern(slot, lambda s: rows)
    assert slot['kosten_usd'] == rows[0]['kosten_usd']
    assert slot['huelle_id'] == 'h' and slot['trace_id'] == 't'
    if fall != 'vollstaendig':
        assert 'Grund:' in capsys.readouterr().out


@pytest.mark.parametrize('name', ['journal.json', 'journal.lock', 'roh/antwort.json'])
def test_cr3_messen_schuetzt_journaldateien(tmp_path, name):
    """cr-3: abgeleitete Messungen duerfen keine Journal-Datei ersetzen."""
    root = journal(tmp_path, {'s': {'kennung': 'k'}})
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if name != 'journal.json':
        target.write_bytes(b'Beleg')
    before = target.read_bytes()

    def verboten(*a, **k):
        pytest.fail('Leser vor Pfadpruefung aufgerufen')

    with pytest.raises(ValueError, match='Ausgabe.*Journal'):
        hv.messen(root, target.parent / '.' / target.name,
                  huellen_leser=verboten, kosten_leser=verboten)
    assert target.read_bytes() == before


def test_cr4_messen_respektiert_journalsperre(tmp_path):
    """cr-4: ein laufender Treiber darf nicht ohne Sperre gelesen werden."""
    from filelock import FileLock

    root = journal(tmp_path, {})
    target = tmp_path / 'm.json'
    with (FileLock(str(root / 'journal.lock'), timeout=0),
          pytest.raises(ValueError, match='Journal.*belegt')):
        hv.messen(root, target, huellen_leser=lambda *a, **k: [], kosten_leser=lambda hs: {})
    assert not target.exists()


def test_cr4_messen_liest_gesperrt_gibt_vor_netz_frei(tmp_path, monkeypatch):
    """cr-4: kurzer echter OS-Lock nur um den Journal-Snapshot, nie ums Netz."""
    from filelock import FileLock, Timeout

    root = journal(tmp_path, {'s': {'kennung': 'k'}})
    original = Path.read_bytes
    gelesen = []

    def lesen(path):
        if path == root / 'journal.json':
            with pytest.raises(Timeout), FileLock(str(root / 'journal.lock'), timeout=0):
                pytest.fail('Journal ohne Sperre gelesen')
            gelesen.append(path)
        return original(path)

    def huellen(*a, **k):
        with FileLock(str(root / 'journal.lock'), timeout=0):
            assert gelesen
        return []

    monkeypatch.setattr(Path, 'read_bytes', lesen)
    hv.messen(root, tmp_path / 'm.json', huellen_leser=huellen, kosten_leser=lambda hs: {})
    assert len(gelesen) == 1


def test_messen_schreibt_format_das_lauf_liest(tmp_path, monkeypatch):
    """B2 E7b Paarvertrag: "externe Join-Tabelle verknüpft damit Manifest/Fall/Harness und eindeutige Hüllen-/Trace-ID."

    Faengt unlesbaren Join; nicht echte Ingestion. Naechster: test_abgeschlossener_slot_wird_nur_angereichert
    verwendet fertige Messungen, erzeugt aber keine Datei durch die CLI.
    """
    root = journal(tmp_path, {'s': {'kennung': 'k', 'status': 'abgeschlossen'}})
    target = tmp_path / 'messungen.json'
    monkeypatch.setattr(spuren_backend, 'huellen_zu_pruefung',
                        lambda *a, **k: [huelle('h', 't')])
    monkeypatch.setattr(bericht, 'kosten_holen', lambda hs: {'t': 0.02})
    assert hv.main(['messen', '--journal', str(root), '--ausgabe', str(target)]) == 0
    slot = {'kennung': 'k', 'status': 'abgeschlossen', 'kosten_usd': None}
    hv._anreichern(slot, lambda s: json.loads(target.read_bytes()).get(s['kennung'], []))
    assert slot['kosten_usd'] == 0.02
    assert slot['huelle_id'] == 'h' and slot['trace_id'] == 't'
    assert 'messkonflikt' not in slot


def test_messen_nutzt_bestandsleser_je_kennung_vollstaendig(tmp_path, monkeypatch, capsys):
    """B2 E7a Dateien: "Bestehende Datensatz-/Score-Leser aufrufen, nicht duplizieren."

    Faengt falschen oder gekappten Leser und ausgelassene Slots; nicht API-Paginierung.
    Naechster: test_schnappschuss_nutzt_bestandsleser_und_vollen_huellenpool
    prueft den Schnappschuss, nicht den Journal- und Kostenanschluss.
    """
    root = journal(tmp_path, {'a': {'kennung': 'a'}, 'b': {'kennung': 'b'},
                              'reserviert': {'status': 'reserviert'}})
    target = tmp_path / 'neu' / 'm.json'
    calls = []
    pools = {'a': [huelle('ha', 'ta')], 'b': []}

    def huellen(kennung, limit, *, vollstaendig):
        assert target.parent.is_dir()
        assert limit == spuren_backend.LANGFUSE_MAX_LAUFE and vollstaendig is True
        calls.append(('huellen', kennung))
        return pools[kennung]

    def kosten(hs):
        calls.append(('kosten', hs))
        return {'ta': 0.03}

    monkeypatch.setattr(spuren_backend, 'huellen_zu_pruefung', huellen)
    monkeypatch.setattr(bericht, 'kosten_holen', kosten)
    before = (root / 'journal.json').read_bytes()
    assert hv.main(['messen', '--journal', str(root), '--ausgabe', str(target)]) == 0
    # E7g cr-2: discover all envelopes before the common observation scan.
    assert calls == [('huellen', 'a'), ('huellen', 'b'),
                     ('kosten', [dict(pools['a'][0], traceId='ta',
                                      startTime=pools['a'][0]['start_time'])]), ('kosten', [])]
    assert json.loads(target.read_bytes())['b'] == []
    assert (root / 'journal.json').read_bytes() == before
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2 and 'a: 1 Huellen' in lines[0] and 'b: 0 Huellen' in lines[1]


def test_messen_fehlende_kosten_bleiben_none_nie_null(tmp_path):
    """B2 E7b Kosten-Reissleine: "Fehlender Preis/Verbrauch oder nicht abschätzbarer laufender Verbrauch → keine weiteren Starts, separat fehlend zählen, nie Null."

    Faengt erfundene Nullkosten; nicht Preisrichtigkeit.
    Naechster: test_budget_blockiert_bei_fehlenden_kosten konsumiert nur Attrappen.
    """
    root = journal(tmp_path, {'s': {'kennung': 'k'}})
    target = tmp_path / 'm.json'
    hv.messen(root, target, huellen_leser=lambda *a, **k: [huelle('h', 't')],
              kosten_leser=lambda hs: {})
    assert json.loads(target.read_bytes())['k'][0]['kosten_usd'] is None
    slot = {'kennung': 'k', 'kosten_usd': None}
    hv._anreichern(slot, lambda s: json.loads(target.read_bytes())[s['kennung']])
    assert slot['kosten_usd'] is None


def test_messen_mehrdeutige_huellen_werden_alle_gemeldet(tmp_path, capsys):
    """B2 E7b Reissleine: "unbekannter Start-/Kostenstatus oder mehrdeutiger Hüllen-Link → keine neuen Starts bis geklärt"

    Faengt stilles Latest-Auswaehlen; nicht echte Ingestionsverzoegerung.
    Naechster: test_abgeschlossener_slot_wird_nur_angereichert liefert fertigen Konflikt.
    """
    root = journal(tmp_path, {'s': {'kennung': 'k'}})
    target = tmp_path / 'm.json'
    pools = [huelle('alt', 't1'), huelle('neu', 't2')]
    hv.messen(root, target, huellen_leser=lambda *a, **k: pools,
              kosten_leser=lambda hs: {'t1': 0.01, 't2': 0.02})
    rows = json.loads(target.read_bytes())['k']
    assert {r['huelle_id'] for r in rows} == {'alt', 'neu'}
    slot = {'kennung': 'k'}
    hv._anreichern(slot, lambda s: rows)
    assert slot['messkonflikt']['neu'] == rows
    assert 'k: 2 Huellen' in capsys.readouterr().out


def test_messen_schreibt_atomar_ohne_netz_im_test(tmp_path, monkeypatch):
    """B2 E7b Paarvertrag: "vor Spawn reservieren und atomar journalisieren, Ausgabe/Abschluss sofort je Lauf sichern."

    Faengt halbe Dateien und Netzaufrufe; nicht Stromausfall.
    Naechster: test_cr3_schnappschuss_schreibt_atomar_ohne_ueberschreiben
    erlaubt kein Ersetzen, messen muss abgeleitete Dateien ersetzen koennen.
    """
    root = journal(tmp_path, {'s': {'kennung': 'k'}})
    target = tmp_path / 'm.json'
    target.write_bytes(b'alter Stand')
    replace = hv.os.replace
    calls = []

    def ersetzen(src, dst):
        src, dst = Path(src), Path(dst)
        assert src.parent == dst.parent and src != dst
        assert target.read_bytes() == b'alter Stand'
        assert json.loads(src.read_bytes()) == {'k': []}
        calls.append(dst)
        replace(src, dst)

    monkeypatch.setattr(hv.os, 'replace', ersetzen)
    hv.messen(root, target, huellen_leser=lambda *a, **k: [], kosten_leser=lambda hs: {})
    assert calls == [target] and json.loads(target.read_bytes()) == {'k': []}
    assert list(tmp_path.glob('m.json.*.tmp')) == []

    def fehler(*args, **kwargs):
        raise RuntimeError('Leserfehler')

    with pytest.raises(RuntimeError, match='Leserfehler'):
        hv.messen(root, target, huellen_leser=fehler, kosten_leser=lambda hs: {})
    assert json.loads(target.read_bytes()) == {'k': []}
    assert list(tmp_path.glob('m.json.*.tmp')) == []
