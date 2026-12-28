"""E7h offline: Probe-6-Fehler, echte Verbraucher mit Attrappen an Systemgrenzen.

Betroffene Stellen und Abhaengigkeiten: harness_vergleich (Auswahl, Export,
Prompt, Journal, Messung), otel_collector (nur lesender Pruefer), gobias_messung
(additive Stand-Kopie, opencode-Leser), pruefgut_bau (Ausschluss),
langfuse_modell_bericht (nur E7), ihre im Brief genannten Tests.
Konfiguration, Adapter, Server, Modelle, Regeln und Hooks: unveraendert; neue
Betriebsabhaengigkeiten: leer. Verify RED erwartet nur NO-GO in der Probe,
Alt-Pfade im Prompt, bestaetigten voll bepreisten Cache und verlorene Exporte.
"""
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_harness_vergleich_paare import (
    antwort,
    arbeitsordner_attrappe,  # noqa: F401
    fahren,
    vorbereiten,
)

from scripts import harness_vergleich as hv
from scripts import otel_collector as oc
from scripts.bench.gobias import gobias_messung as gm

_ECHTER_ARBEITSORDNER = gm.pr2_baue_arbeitsordner
_ECHTE_EINGEFRORENE_REGELN = hv._eingefrorene_regeln


def test_lauf_probeauswahl_mischt_go_und_no_go(tmp_path):
    """B5: faengt nur-NO-GO; nicht historische Referenzwahrheit.

    Naechster: test_faelle_je_rolle_startet_nur_die_ersten_n_in_manifestreihenfolge
    prueft den alten Schnitt, nicht beide Referenzen.
    """
    from test_harness_vergleich_manifest import snapshot
    source = {'items': [], 'scores': [], 'huellen': []}
    for role in ('plan', 'audit', 'kontra'):
        part = snapshot(role=role)
        for item in part['items']:
            item['id'] = role + item['id']
            item['metadata']['pruefung_id'] = role + item['metadata']['pruefung_id']
        for score in part['scores']:
            score['id'] = role + score['id']
            score['subject']['id'] = role + score['subject']['id']
        for envelope in part['huellen']:
            envelope['id'] = role + envelope['id']
            envelope['extra']['metadata']['pruefung_id'] = role + envelope['extra']['metadata']['pruefung_id']
        for key in source:
            source[key].extend(part[key])
    root = tmp_path / 'manifest'
    manifest = hv.manifest_bauen(source, root)
    refs = {f['fall']: f['referenz'] for f in manifest['faelle']}
    for n in (2, 4):
        state = fahren(root, tmp_path / f'journal{n}', antwort,
                       faelle_je_rolle=dict.fromkeys(('plan', 'audit', 'kontra'), n))
        assert state['kopf']['auswahl'] == 'referenz-wechselnd-1'
        starts = state['slots'][::2]
        for role in ('plan', 'audit', 'kontra'):
            own = [s for s in starts if s['rolle'] == role]
            assert [refs[s['fall']] for s in own] == ['NO-GO', 'GO'] * (n // 2)
            assert {s['harness'] for s in own} == {'pi', 'opencode'}
            if n == 4:
                for ref in ('GO', 'NO-GO'):
                    assert {s['harness'] for s in own if refs[s['fall']] == ref} == {'pi', 'opencode'}
        for ref in ('GO', 'NO-GO'):
            assert {s['harness'] for s in starts if refs[s['fall']] == ref} == {'pi', 'opencode'}


def test_lauf_spiegelt_eingefrorene_papiere_und_bildet_pfade_ab(tmp_path, monkeypatch):
    """B2 E7a: faengt Alt-Pfade im ganzen Prompt; nicht freiwilliges Fremdlesen.

    Naechster: test_arbeitsordner_enthaelt_eingefrorene_regeln_beider_harnesses
    prueft nur Regeln, keine Papierabbildung.
    """
    ws = tmp_path / 'ws'
    (ws / 'scripts').mkdir(parents=True)
    (ws / 'scripts/x.py').write_bytes(b'x')
    old = r'G:\00_projekte\01_werkstatt\Bau_System.worktrees\17\_runtime\papier_abc\0_a.md'
    code = 'D:/00_projekte/01_werkstatt/Bau_System/scripts/x.py'
    text = old + '\n' + code
    item = {'input': {'prompt': 'Lies ' + old, 'papier': [
        {'name': 'a.md', 'text': text, 'sha256': hv._sha(text.encode())}]}}
    prompt, papers, meta = hv._lauf_papiere(item, hv.prompt_bauen(item).encode(), ws)
    assert old not in prompt.decode() and code not in prompt.decode()
    assert '_runtime/papier/0_a.md' in prompt.decode()
    assert papers['_runtime/papier/0_a.md'] == b'_runtime/papier/0_a.md\nscripts/x.py'
    assert meta['fremdpfade_im_prompt'] == 0
    assert meta['prompt_lauf_sha256'] == hv._sha(prompt)
    for prefix in ('', 'file:///', 'e:///'):
        for sep in ('/', chr(92), chr(92) * 2):
            path = prefix + code.lower().replace('/', sep)
            mapped, _, _ = hv._lauf_papiere(item, path.encode(), ws)
            assert mapped == b'scripts/x.py'
    foreign = ('C:/Users/fixture/'  # benutzerpfad-ok: Fixture-Pfad für die Fremdpfad-Erkennung
               'file.md G:/00_projekte/01_werkstatt/Bau_System.fremd/x.py')
    mapped, _, extra = hv._lauf_papiere(item, foreign.encode(), ws)
    assert mapped.decode() == foreign and extra['fremdpfade_im_prompt'] == 2
    with pytest.raises(ValueError, match='ohne passendes Blob'):
        hv._lauf_papiere(item, old.replace('0_a.md', '0_fehlt.md').encode(), ws)
    # Drive the real runner and its cleanup, not only the pure transformation.
    from test_harness_vergleich_manifest import snapshot
    source = snapshot()
    for entry in source['items']:
        entry['input'] = item['input']
    root = tmp_path / 'manifest'
    manifest = hv.manifest_bauen(source, root)
    monkeypatch.setattr(hv._StandCache, 'hole', lambda self, quelle: (ws, {}))
    monkeypatch.setattr(gm, 'pr2_baue_arbeitsordner', _ECHTER_ARBEITSORDNER)
    # OS drive-admission boundary only: this test proves bytes, not drive isolation.
    # The offline adapter performs no filesystem tools; no real harness is started.
    monkeypatch.setattr(gm, 'pr2_opencode_sperren', lambda *a: [])
    sent = []
    def adapter(*a, **kw):
        workspace = Path(kw['workspace_root'])
        assert (workspace / '_runtime/papier/0_a.md').read_bytes() == papers['_runtime/papier/0_a.md']
        assert (workspace / 'scripts/x.py').read_bytes() == b'x'
        assert a[2] == prompt
        sent.append(hv._sha(a[2]))
        return antwort()
    result = fahren(root, tmp_path / 'journal', adapter, faelle_je_rolle={'plan': 1})
    assert len(result['slots']) == 2 and sent == [hv._sha(prompt)] * 2
    for slot in result['slots']:
        assert slot['papier_lauf_sha256'] == meta['papier_lauf_sha256']
        assert slot['prompt_lauf_sha256'] == hv._sha(prompt)
    for case in manifest['faelle']:
        assert old in hv.prompt_pruefen(root, case).decode()


@pytest.mark.parametrize('harness', ['pi', 'opencode'])
def test_messen_ohne_cache_aufschluesselung_bestaetigt_keine_kosten(tmp_path, monkeypatch, harness):
    """B2 E7c: faengt voll bepreisten Cache; nicht falsche Serverpreise.

    Naechster: test_r3_cr2_cache_ist_eingabe hat korrekte Aufschluesselung.
    """
    from test_harness_vergleich_messen import echter_verbrauch, messen_und_lauf_lesen
    v, g = echter_verbrauch(monkeypatch, tmp_path, harness, cache=True)
    u = g['usageDetails']
    u['input'] += u.pop('input_cached_tokens') + u.pop('input_cache_creation')
    result = messen_und_lauf_lesen(tmp_path, harness, v, g)
    assert result.get('kosten_usd') is None


def test_lauf_vermerkt_ausgelassene_regel_sperrnamen(tmp_path, monkeypatch):
    """B2 E7a: faengt stumme Ausschluesse auch im Cache; nicht Regelbedarf.

    Naechster: test_export_laesst_sperrnamen_aus prueft nur den Stand-Export.
    Verify RED: Slot enthaelt keinen Vermerk ueber ausgelassene Regeln.
    """
    root, _ = vorbereiten(tmp_path)
    gelesen = []
    mit_sperre = True
    oid = b'a' * 40
    def git(argv, **kwargs):
        if argv[1] == 'ls-tree':
            gelesen.append('baum')
            return SimpleNamespace(returncode=0, stdout=(
                b'100644 blob ' + oid + b'\tregeln/gut.md\x00'
                + (b'100644 blob ' + b'b' * 40 + b'\tregeln/y.key\x00'
                   if mit_sperre else b'')))
        if argv[1:3] != ['cat-file', '--batch']:
            pytest.fail(f'Unerwarteter Git-Aufruf: {argv!r}')
        assert kwargs['input'] == oid + b'\n'  # Sperr-Blob wird nie angefordert.
        return SimpleNamespace(returncode=0, stdout=oid + b' blob 3\ngut\n')

    monkeypatch.setattr(hv, 'subprocess', SimpleNamespace(**{**vars(subprocess), 'run': git}))
    monkeypatch.setattr(hv, '_eingefrorene_regeln', _ECHTE_EINGEFRORENE_REGELN)
    result = fahren(root, tmp_path / 'journal', antwort, faelle_je_rolle={'plan': 1})
    assert len(result['slots']) == 2
    for slot in result['slots']:
        assert slot['regeln_ausgeschlossen'] == ['regeln/y.key']
        assert slot['regeln_sha256'] == {'regeln/gut.md': hv._sha(b'gut')}
    assert gelesen == ['baum']  # Zweiter Slot stammt aus dem Regel-Cache.

    mit_sperre = False
    result = fahren(root, tmp_path / 'journal_leer', antwort, faelle_je_rolle={'plan': 1})
    assert len(result['slots']) == 2
    assert all(s['regeln_ausgeschlossen'] == [] for s in result['slots'])


def test_e7_bericht_fremdpfade_ungemessen_nicht_null():
    """B2 E7c: faengt ungemessen=0; nicht die Richtigkeit der Pfadzaehlung.

    Naechster: test_e7_bericht_sperrt_kosten_wie_messen hat nur gemessene Werte.
    Verify RED: fehlendes Feld wird als gemessene Null berichtet.
    """
    from test_langfuse_modell_bericht import e7_daten, mb
    manifest, journal = e7_daten()
    for slot in journal['slots']:
        slot.pop('fremdpfade_im_prompt', None)
    result = mb.e7_bericht(manifest, journal)
    assert all(c['fremdpfade_im_prompt'] is None for c in result['zellen'])
    assert all(c['fremdpfade_nicht_gemessen'] == 3 for c in result['zellen'])
    assert 'Fremdpfad im Prompt: nicht gemessen' in mb.e7_text(result)
    for invalid in (None, -1, 1.5, '2', True):
        for slot in journal['slots']:
            slot['fremdpfade_im_prompt'] = invalid
        assert all(c['fremdpfade_im_prompt'] is None
                   for c in mb.e7_bericht(manifest, journal)['zellen'])
    for harness in ('pi', 'opencode'):
        own = [s for s in journal['slots'] if s['harness'] == harness]
        own[0]['fremdpfade_im_prompt'] = 0
        own[1]['fremdpfade_im_prompt'] = 2
    result = mb.e7_bericht(manifest, journal)
    assert all(c['fremdpfade_im_prompt'] == 2 and c['fremdpfade_nicht_gemessen'] == 1
               for c in result['zellen'])
    assert 'Fremdpfad im Prompt: 2 (nicht gemessen: 1 von 3 Laeufen)' in mb.e7_text(result)
    for slot in journal['slots']:
        slot['fremdpfade_im_prompt'] = 0
    result = mb.e7_bericht(manifest, journal)
    assert all(c['fremdpfade_im_prompt'] == 0 for c in result['zellen'])
    assert 'Fremdpfad im Prompt: 0' in mb.e7_text(result).splitlines()
    journal['slots'] = []
    result = mb.e7_bericht(manifest, journal)
    assert all(c['fremdpfade_im_prompt'] is None for c in result['zellen'])


def test_slot_haelt_pruefdauer_fest(tmp_path, monkeypatch):
    """Faengt fehlende Vor-/Nachpruefdauer; nicht echte Lastschwankungen.

    Naechster: test_dienstwechsel_waehrend_des_laufs_ist_nicht_verwertbar
    prueft Identitaetswechsel, nicht Dauer oder deren Ausschluss vom Vergleich.
    Verify RED: Slot hat kein dauer_s in vorher und nachher.
    """
    root, _ = vorbereiten(tmp_path)
    ticks = iter((10, 11.25, 20, 22.5, 30, 31.25, 40, 42.5))
    monkeypatch.setattr(hv, 'monotonic', lambda: next(ticks), raising=False)
    result = fahren(root, tmp_path / 'journal', antwort, faelle_je_rolle={'plan': 1})
    assert len(result['slots']) == 2
    for slot in result['slots']:
        dienst = slot['sammeldienst']
        assert dienst['vorher']['dauer_s'] == 1.25
        assert dienst['nachher']['dauer_s'] == 2.5
        assert dienst['verwertbar'] is True  # Dauer ist kein Identitaetsmerkmal.
    saved = json.loads((tmp_path / 'journal/journal.json').read_bytes())
    assert [s['sammeldienst'] for s in saved['slots']] == [
        s['sammeldienst'] for s in result['slots']]


def test_plan_papierpfad_wird_abgebildet(tmp_path):
    """Faengt plan-Papier-Alt-Pfade in Prompt und Papier; nicht unbekannte Formen.

    Naechster: test_lauf_spiegelt_eingefrorene_papiere_und_bildet_pfade_ab
    hat nur Papier-Alt-Pfade direkt unter der Wurzel, ohne plan-Praefix.
    Verify RED: plan-Papierpfad bleibt absolut statt eingefrorenes Blob zu nutzen.
    """
    old = r'G:\00_projekte\01_werkstatt\Bau_System.worktrees\17\plan\_runtime\papier_abc\0_a.md'
    item = {'input': {'papier': [
        {'name': 'a.md', 'text': old, 'sha256': hv._sha(old.encode())}]}}
    for path in (old, old.replace(chr(92), '/')):
        prompt, papers, meta = hv._lauf_papiere(item, path.encode(), tmp_path)
        assert prompt == b'_runtime/papier/0_a.md'
        assert papers['_runtime/papier/0_a.md'] == prompt
        assert meta['fremdpfade_im_prompt'] == 0
    with pytest.raises(ValueError, match='ohne passendes Blob'):
        hv._lauf_papiere(item, old.replace('0_a.md', '0_fehlt.md').encode(), tmp_path)


def test_wurzel_mit_satzpunkt_wird_abgebildet(tmp_path):
    """Faengt unabgebildete Wurzel und Elternordner '..'; nicht unbekannte Formen.

    Naechster: test_lauf_spiegelt_eingefrorene_papiere_und_bildet_pfade_ab
    prueft Dateipfade und .fremd, nicht eine Wurzel am Satzende.
    Verify RED: Ticket- und Hauptwurzel mit Satzpunkt bleiben absolut.
    """
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts/x.py').write_bytes(b'x')
    item = {'input': {'papier': []}}
    base = 'D:/00_projekte/01_werkstatt/Bau_System'
    for sep in ('/', chr(92)):
        for root in (base, base + '.worktrees/3548'):
            path = (root + '.').replace('/', sep)
            mapped, _, meta = hv._lauf_papiere(item, path.encode(), tmp_path)
            assert mapped == b'./.' and mapped != b'..'
            assert meta['fremdpfade_im_prompt'] == 0
            mapped, _, _ = hv._lauf_papiere(item, root.replace('/', sep).encode(), tmp_path)
            assert mapped == b'.'
        foreign = (base + '.fremd/scripts/x.py').replace('/', sep)
        mapped, _, _ = hv._lauf_papiere(item, foreign.encode(), tmp_path)
        assert mapped.decode() == foreign
        path = (base + '/scripts/x.py.').replace('/', sep)
        mapped, _, _ = hv._lauf_papiere(item, path.encode(), tmp_path)
        assert mapped == b'scripts/x.py.'


@pytest.mark.parametrize('art', ['wechsel', 'offline', 'spaet', 'offen'])
def test_e7_r11_dienst_fortsetzen(tmp_path, art):
    """2: Echte Wiederaufnahme mit Dienst-Attrappe, kein echter Neustart."""
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    calls = []

    def adapter(*a, **k):
        calls.append(k['slot']['schluessel'])
        return antwort()

    after = dict(_nachweis(), pid=456) if art == 'wechsel' else {
        'zustand': 'nicht_erreichbar' if art == 'offline' else 'nicht_ermittelbar'}
    sequence = iter([_nachweis(), after])
    first = fahren(root, journal, adapter, faelle_je_rolle={'plan': 1},
                   dienst_pruefer=lambda: next(sequence))
    assert len(first['slots']) == len(calls) == 1
    expected_first = hv.DIENST_WECHSEL_GRUND if art == 'wechsel' else hv.DIENST_OFFEN_GRUND
    assert first['slots'][0]['sammeldienst']['grund'] == expected_first
    current = dict(_nachweis(), pid=456) if art == 'spaet' else _nachweis()
    if art == 'offen':
        current = {'zustand': 'nicht_ermittelbar'}
    resumed = fahren(root, journal, adapter, faelle_je_rolle={'plan': 1},
                     dienst_pruefer=lambda: current)
    old = resumed['slots'][0]['sammeldienst']
    assert len(calls) == len(resumed['slots']) == (1 if art == 'offen' else 2)
    assert calls.count(first['slots'][0]['schluessel']) == 1
    assert old['verwertbar'] is (art == 'offline')
    if art == 'spaet':
        assert old['grund'] == 'nicht verwertbar: Wechsel während des Laufs nicht ausschliessbar'
    assert resumed['stoppgrund'] == ('Nachpruefung nicht ermittelbar' if art == 'offen' else None)


@pytest.mark.parametrize('suffix', [':12', ':12:3', '#L12', '*', '**', '`', ':12**'])
def test_e7_r11_prompt_anhaengsel(tmp_path, suffix):
    """3a: Code und Papier mit unveraendertem Anhang, fehlende Ziele bleiben."""
    root = 'D:/00_projekte/01_werkstatt/Bau_System/'  # benutzerpfad-ok: reine Abbildungsfixture
    item = {'input': {'papier': [{'name': 'a.md', 'text': 'Papier',
                                  'sha256': hv._sha(b'Papier')}]}}
    for name, target in [('scripts/a.py', 'scripts/a.py'),
                         ('AGENTS.md', 'stand_konfig/AGENTS.md'),
                         ('_runtime/papier_alt/0_a.md', '_runtime/papier/0_a.md')]:
        prompt = root + name + suffix
        mapped, _, _ = hv._lauf_papiere(item, prompt.encode(), tmp_path,
                                       stand_pfade=['scripts/a.py', 'stand_konfig/AGENTS.md'])
        assert mapped.decode() == target + suffix
    unknown = root + 'scripts/fehlt.py' + suffix
    mapped, _, _ = hv._lauf_papiere(item, unknown.encode(), tmp_path, stand_pfade=[])
    assert mapped.decode() == unknown


@pytest.mark.parametrize('rest,erwartet', [
    ('scripts/*', 'scripts/*'),
    ('scripts/**', 'scripts/**'),
    ('*', './*'),
    ('**', './**'),
    ('scripts/a.py*', 'scripts/a.py*'),
    ('scripts/a.py**', 'scripts/a.py**'),
])
def test_e7_r14_prompt_platzhalter_und_markdown_sterne(tmp_path, rest, erwartet):
    """R14: `*` direkt hinter `/` bleibt samt Schraegstrich; Markdown-Sterne
    am Dateiende werden wie bisher abgetrennt und wieder angehaengt."""
    root = 'D:/00_projekte/01_werkstatt/Bau_System/'  # benutzerpfad-ok: reine Abbildungsfixture
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts' / 'a.py').write_bytes(b'x')
    mapped, _, _ = hv._lauf_papiere({'input': {'papier': []}},
                                   (root + rest).encode(), tmp_path)
    assert mapped.decode() == erwartet


@pytest.mark.parametrize('rest', ['./', '.\\\\'])
def test_e7_r11_prompt_punktwurzel(tmp_path, rest):
    """3b: Punkt hinter Repo-Wurzel ist die Wurzel, nicht leerer Dateiname."""
    root = 'D:/00_projekte/01_werkstatt/Bau_System/'  # benutzerpfad-ok: reine Abbildungsfixture
    mapped, _, _ = hv._lauf_papiere({'input': {'papier': []}},
                                   (root + rest).encode(), tmp_path, stand_pfade=[])
    assert mapped.decode() == '.'
    assert hv._stand_pfad(rest) == '.'


def _nachweis():
    return {'zustand': 'passt', 'pid': 123, 'konfiguration': 'fixture.yaml',
            'adresse': 'http://127.0.0.1:4318'}


def test_abschlussdatei_steht_vor_der_nachpruefung(tmp_path):
    """Faengt Ergebnisverlust beim Abbruch; nicht Modell-Abbruch.

    Naechster: test_dienstwechsel_waehrend_des_laufs_ist_nicht_verwertbar
    bricht nicht in der Nachpruefung ab. B2 E7b Resume.
    """
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    calls = []
    def pruefen():
        calls.append(1)
        if len(calls) == 2:
            saved = json.loads((journal / 'journal.json').read_bytes())['slots'][0]
            assert Path(saved['abschluss_datei']).exists()
            raise KeyboardInterrupt('Nachpruefung')
        return _nachweis()
    with pytest.raises(KeyboardInterrupt):
        fahren(root, journal, antwort, faelle_je_rolle={'plan': 1}, dienst_pruefer=pruefen)
    saved = json.loads((journal / 'journal.json').read_bytes())['slots'][0]
    result = json.loads(Path(saved['abschluss_datei']).read_bytes())
    assert result['endgueltig'] is True
    resumed = fahren(root, journal, antwort, faelle_je_rolle={'plan': 1})
    assert resumed['slots'][0]['status'] == 'abgeschlossen'
    assert resumed['slots'][0]['ergebnis'] == result


@pytest.mark.parametrize('ausgang', ['nicht_ermittelbar', 'ausnahme', 'abbruch'])
@pytest.mark.parametrize('wieder', ['passt', 'nicht_ermittelbar', 'fremd', 'nicht_erreichbar', 'pid', 'konfiguration'])
def test_nachpruefung_nicht_ermittelbar_ist_wiederholbar(tmp_path, ausgang, wieder):
    """Faengt endgueltigen Verlust bei offener Pruefung; nicht Zwischenwechsel.

    Naechster: test_dienstwechsel_waehrend_des_laufs_ist_nicht_verwertbar
    prueft keine erneute offene Pruefung. B2 E7b Resume.
    """
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    models = []
    def adapter(*a, **k):
        models.append(k['slot']['schluessel'])
        return antwort()
    checks = []
    def pruefen():
        checks.append(1)
        if len(checks) == 1:
            return _nachweis()
        if ausgang == 'ausnahme':
            raise OSError('offline')
        if ausgang == 'abbruch':
            raise KeyboardInterrupt('Nachpruefung')
        return {'zustand': 'nicht_ermittelbar'}
    if ausgang == 'abbruch':
        with pytest.raises(KeyboardInterrupt):
            fahren(root, journal, adapter, faelle_je_rolle={'plan': 1}, dienst_pruefer=pruefen)
        state = json.loads((journal / 'journal.json').read_bytes())
    else:
        state = fahren(root, journal, adapter, faelle_je_rolle={'plan': 1}, dienst_pruefer=pruefen)
        assert state['stoppgrund'] == 'Nachpruefung nicht ermittelbar'
        assert state['slots'][0]['sammeldienst']['grund'] == 'nicht verwertbar: Nachpruefung nicht ermittelbar'
        assert hv._mess_token_erwartung(state['slots'][0])[1].endswith('Nachpruefung nicht ermittelbar')
    after = _nachweis()
    if wieder in ('pid', 'konfiguration'):
        after[wieder] = 456 if wieder == 'pid' else 'anders.yaml'
    else:
        after['zustand'] = wieder
    checks.clear()
    def erneut():
        checks.append(1)
        return after if len(checks) == 1 else _nachweis()
    state = fahren(root, journal, adapter, faelle_je_rolle={'plan': 1}, dienst_pruefer=erneut)
    old = state['slots'][0]
    assert models.count(old['schluessel']) == 1
    assert old['status'] == 'abgeschlossen'
    if wieder == 'passt':
        assert old['sammeldienst']['verwertbar'] is True
        assert old['kosten_usd'] == 0.1
        assert len(models) == 2
        assert json.loads((journal / (old['schluessel'] + '.dienst.json')).read_bytes()) == old['sammeldienst']
    else:
        # Runde 11: Unerreichbar bleibt offen; spaeter Unterschied ist kein Lauf-Beweis.
        offen = wieder in ('nicht_ermittelbar', 'nicht_erreichbar')
        expected = (hv.DIENST_OFFEN_GRUND if offen else hv.DIENST_SPAET_GRUND)
        assert old['sammeldienst']['grund'] == expected
        assert state['stoppgrund'] == ('Nachpruefung nicht ermittelbar' if offen else None)
        assert old['kosten_usd'] is None
        assert len(models) == (1 if offen else 2)
        assert len(checks) == (1 if offen else 3)


@pytest.mark.parametrize('gewechselt', [False, True])
def test_dienst_urteil_ueberlebt_absturz_vor_journal(tmp_path, monkeypatch, gewechselt):
    """Faengt verlorenes Dienst-Urteil; nicht beschaedigte Dateien.

    Naechster: test_abschlussdatei_steht_vor_der_nachpruefung bricht vorher ab.
    B2 E7b Resume.
    """
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    sichern = hv._sichern
    def absturz(path, data):
        if path.name == 'journal.json' and any(s['status'] == 'abgeschlossen' for s in data['slots']):
            raise KeyboardInterrupt('Journal')
        return sichern(path, data)
    monkeypatch.setattr(hv, '_sichern', absturz)
    after = dict(_nachweis(), pid=456) if gewechselt else _nachweis()
    sequence = iter([_nachweis(), after])
    with pytest.raises(KeyboardInterrupt):
        fahren(root, journal, antwort, faelle_je_rolle={'plan': 1}, dienst_pruefer=lambda: next(sequence))
    slot = json.loads((journal / 'journal.json').read_bytes())['slots'][0]
    proof = journal / (slot['schluessel'] + '.dienst.json')
    assert proof.exists()
    assert json.loads(proof.read_bytes())['verwertbar'] is (not gewechselt)
    monkeypatch.setattr(hv, '_sichern', sichern)
    state = fahren(root, journal, antwort, faelle_je_rolle={'plan': 1})
    assert state['slots'][0]['sammeldienst'] == json.loads(proof.read_bytes())
    assert state['slots'][0]['kosten_usd'] == (None if gewechselt else 0.1)
    # Runde 11: Ein gesichertes negatives Urteil sperrt keinen neuen Start.
    assert len(state['slots']) == 2


def test_opencode_luecke_hat_keine_tokensumme(tmp_path, monkeypatch):
    """Faengt stille Untersumme; nicht Server-Tokens. B2 E7c Vertrag.

    Naechster: test_opencode_nachricht_ohne_tokens_ist_luecke prueft nicht gesamt.
    """
    good = {'role': 'assistant', 'cost': 0, 'tokens': {
        'input': 2, 'output': 3, 'reasoning': 0, 'cache': {'read': 0, 'write': 0}}}
    _export_attrappe(monkeypatch, tmp_path, [good, {'role': 'assistant'}])
    usage, _ = gm._pr2_sitzung_opencode(tmp_path)
    assert usage['gesamt'] is None
    stat = gm.pr2_statistik([{'satz': 'aufruf', 'fall': 'fixture', 'wdh': 1,
                             'versuch': 1, 'kat': 'unparsbar', 'soll': 'GO',
                             'endgueltig': True, 'verbrauch': usage}])
    assert stat['token_summe'] is None and stat['token_erfasst'] == 0
    _export_attrappe(monkeypatch, tmp_path, [dict(good, tokens={
        'input': 0, 'output': 0, 'reasoning': 0, 'cache': {'read': 0, 'write': 0}})])
    assert gm._pr2_sitzung_opencode(tmp_path)[0]['gesamt'] == 0


def test_opencode_export_mit_fremdbyte_bleibt_lesbar(tmp_path, monkeypatch):
    """Faengt verlorene Spur durch Fremdbyte; nicht kaputtes JSON. B2 E7c Vertrag.

    Naechster: test_opencode_export_wird_je_lauf_gespeichert hat nur UTF-8.
    """
    raw = b'{"messages":[{"role":"user","parts":[{"type":"tool","tool":"read","state":{"input":{"path":"a\\xff.md"}}}]}]}'.replace(b'\\xff', b'\xff')
    monkeypatch.setattr(gm, '_pr2_opencode_exe', lambda: 'offline')
    def run(argv, **kw):
        return SimpleNamespace(stdout=(json.dumps([{'id': 's', 'directory': str(tmp_path)}])
                                       if argv[1:3] == ['session', 'list'] else raw))
    monkeypatch.setattr(gm.subprocess, 'run', run)
    usage, spur = gm._pr2_sitzung_opencode(tmp_path, export_basis=tmp_path / 'slot')
    assert usage['spur_gelesen'] is True and len(spur) == 1
    assert (tmp_path / 'slot.export-1.json').read_bytes() == raw
    assert '\ufffd' in spur[0]['eingabe']


def test_e7_bericht_dienstausfall_senkt_verwertbarkeit_nicht():
    """Faengt falschen Nenner; nicht Referenzwahrheit. B2 E7c Vertrag.

    Naechster: test_e7_bericht_sperrt_kosten_wie_messen prueft keinen Nenner.
    """
    from test_langfuse_modell_bericht import e7_daten, mb
    manifest, journal = e7_daten()
    journal['slots'][0]['sammeldienst'] = {'verwertbar': False,
        'grund': 'nicht verwertbar: Nachpruefung nicht ermittelbar'}
    report = mb.e7_bericht(manifest, journal)
    cell = next(c for c in report['zellen'] if c['harness'] == 'pi')
    assert cell['nicht_verwertbar'] == 1
    assert cell['verwertbarkeit'] == mb.quote(1, 2)
    assert any('Nachpruefung nicht ermittelbar' in w for w in report['messluecken'])
    for slot in journal['slots']:
        slot['sammeldienst'] = journal['slots'][0]['sammeldienst']
    assert all(c['verwertbarkeit'] == mb.quote(0, 0) for c in mb.e7_bericht(manifest, journal)['zellen'])


def test_aussen_muster_gilt_nicht_im_eigenen_arbeitsordner(tmp_path):
    """Faengt falschen Aussen-Zugriff; nicht relative Ausbrueche. B2 E7a Einfrieren.

    Naechster: test_lauf_spiegelt_eingefrorene_papiere_und_bildet_pfade_ab
    hat keine Werkzeugspur.
    """
    # E7 muss den Schalter im echten PR2-Aufrufpfad setzen, nicht nur im Helfer.
    root, _ = vorbereiten(tmp_path)
    own = 'docs/belege/pruefreihe2/x.md'
    for i, path in enumerate((own, 'D:/fremd/' + own)):
        state = fahren(root, tmp_path / f'journal{i}', antwort,
            faelle_je_rolle={'plan': 1}, sitzung_leser=lambda *a, pfad=path, **k: (
                {'spur_gelesen': True}, [{'werkzeug': 'read', 'eingabe': json.dumps({'path': pfad})}]))
        assert all((s['ergebnis']['kat'] == 'zugriff_aussen') is bool(i) for s in state['slots'])
    ws = tmp_path / 'ws'
    def pruefen(text, **kw):
        return gm.pr2_zugriff_aussen([{'werkzeug': 'shell', 'eingabe': text}], tmp_path, **kw)['treffer']
    own = 'docs/belege/pruefreihe2/x.md'
    # Additiver E7-Schalter: PR2 bleibt ohne ihn unveraendert.
    assert pruefen('read ' + own)
    for path in (own, './' + own, str(ws / own), 'regeln/ks_pruefreihe2.md'):
        assert not pruefen('read ' + path, eigener_arbeitsordner=ws)
    # cr-ed91866ff230-3a764f0-7: Gegenprobe ausserhalb der nun eigenen Laufmappe.
    for path in ('D:/fremd/docs/belege/pruefreihe2/x.md',
                 str(tmp_path) + '-fremd/docs/belege/pruefreihe2/x.md',
                 '~/.claude/a',  # benutzerpfad-ok: Fixture-Pfad für die Fremdpfad-Erkennung
                 '$HOME/a', '%TEMP%/a',
                 ('C:/Users/fixture/'  # benutzerpfad-ok: Fixture-Pfad für die Fremdpfad-Erkennung
                  '.claude/a'),
                 'C:/fremd/.local/share/opencode/a'):
        assert pruefen('read ' + str(ws / own) + ' ' + path, eigener_arbeitsordner=ws)


def test_aussen_muster_laesst_eigene_laufmappe(tmp_path):
    """Faengt eigene Prompt-Datei als Fremdzugriff; nicht relative Ausbrueche.

    Naechster: test_aussen_muster_gilt_nicht_im_eigenen_arbeitsordner
    prueft eigene Arbeitskopie, nicht e7-prompt.txt neben ws.
    B2 E7a Einfrieren: Prompt aus eingefrorenem Text/Papieren, nie heutigen Pfaden rekonstruieren.
    """
    basis = tmp_path / 'ks_pr2m_basis'
    lauf = basis / 'ks_pr2m_eigen'
    ws = lauf / 'ws'

    def pruefen(path, **kw):
        spur = [{'werkzeug': 'read', 'eingabe': json.dumps({'path': str(path)})}]
        return gm.pr2_zugriff_aussen(spur, lauf, **kw)['treffer']

    prompt = lauf / 'e7-prompt.txt'
    for path in (prompt, lauf, ws / 'docs/belege/pruefreihe2/x.md'):
        assert not pruefen(path, eigener_arbeitsordner=ws)
    for path in (basis, basis / 'ks_pr2m_anderer' / 'e7-prompt.txt',
                 basis / (lauf.name + '-fremd') / 'e7-prompt.txt',
                 'D:/fremd/docs/belege/pruefreihe2/x.md'):
        assert pruefen(path, eigener_arbeitsordner=ws)
    # Ohne E7-Schalter bleibt die bisherige PR2-Ausnahme der Laufmappe erhalten.
    assert not pruefen(prompt)
    assert pruefen(basis / 'ks_pr2m_anderer' / 'e7-prompt.txt')


def test_sperrname_laesst_quelltext_und_nennt_ausschluesse(tmp_path, monkeypatch):
    """Faengt Quelltext-Ausschluss und stumme Auslassung; nicht Secrets im Code.

    Naechster: test_lauf_vermerkt_ausgelassene_regel_sperrnamen prueft nur Journal.
    B2 E7a Einfrieren.
    """
    for ext in ('.py', '.pyi', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.ps1', '.psm1', '.sh'):
        for stem in ('secret', 'secrets', 'password_test', 'mycredential'):
            assert not hv._sperrname('scripts/' + stem + ext)
    for name in ('x.key', 'x.pem', 'x.env', 'config.txt', 'credentials.py', '.credentials.ts',
                 'id_rsa.py', '.ssh/x.py', 'passwords/x.py', 'secret.txt', 'secrets.json'):
        assert hv._sperrname(name)
    root, manifest = vorbereiten(tmp_path)
    original = {f['fall']: hv.prompt_pruefen(root, f) for f in manifest['faelle']}
    stand = tmp_path / 'stand'
    stand.mkdir()
    monkeypatch.setattr(hv._StandCache, 'hole', lambda self, q: (stand, {
        'export_ausgeschlossen': ['z.key', 'a.pem', 'z.key']}))
    rules = hv._RegelDateien()
    rules['regeln/gut.md'] = b'gut'
    rules.ausgeschlossen = ['regeln/x.key', 'a.pem']
    monkeypatch.setattr(hv, '_eingefrorene_regeln', lambda q: rules)
    sent = []
    def adapter(*a, **kw):
        sent.append(a[2])
        return antwort()
    state = fahren(root, tmp_path / 'journal', adapter, faelle_je_rolle={'plan': 1})
    prefix = 'Hinweis des Mess-Laufs: Diese Dateien des damaligen Stands fehlen absichtlich: a.pem, regeln/x.key, z.key\n'
    assert sent[0] == sent[1] == prefix.encode() + original[state['slots'][0]['fall']]
    assert all(s['prompt_lauf_sha256'] == hv._sha(sent[0]) for s in state['slots'])
    assert all(hv.prompt_pruefen(root, f) == original[f['fall']] for f in manifest['faelle'])


def _export_attrappe(monkeypatch, ws, messages):
    monkeypatch.setattr(gm, '_pr2_opencode_exe', lambda: 'offline-opencode')
    raw = json.dumps({'messages': messages}, indent=2)

    def cli(argv, **kwargs):
        return SimpleNamespace(stdout=(json.dumps([{'id': 's', 'directory': str(ws)}])
                                       if argv[1:3] == ['session', 'list'] else raw))
    monkeypatch.setattr(gm.subprocess, 'run', cli)
    return raw


def test_opencode_export_wird_je_lauf_gespeichert(tmp_path, monkeypatch):
    """B2 E7c: faengt verlorenen Rohexport; nicht kuenftige Exportformate.

    Naechster: test_pr2_opencode_sitzungsliste_ohne_suchgrenze liest, speichert nicht.
    """
    raw = _export_attrappe(monkeypatch, tmp_path, [])
    gm._pr2_sitzung_opencode(tmp_path, export_basis=tmp_path / 'slot')
    assert (tmp_path / 'slot.export-1.json').read_bytes() == raw.encode()


def test_opencode_nachricht_ohne_tokens_ist_luecke(tmp_path, monkeypatch):
    """B2 E7c: faengt fehlend=0; nicht echte Verdichtungsmarken.

    Naechster: test_pr2_opencode_sitzung_abgewiesen_flag hat keine Token-Lueckenpruefung.
    """
    _export_attrappe(monkeypatch, tmp_path, [{'role': 'assistant', 'cost': 0}])
    usage, _ = gm._pr2_sitzung_opencode(tmp_path)
    assert usage['nachrichten_ohne_tokens'] == 1
    assert usage['kosten_usd'] is None
    _, reason = hv._mess_token_erwartung({'status': 'abgeschlossen', 'harness': 'opencode',
                                         'ergebnis': {'verbrauch': usage}})
    assert reason and 'tokens' in reason


@pytest.mark.parametrize('harness', ['pi', 'opencode'])
def test_messen_ohne_cache_lesewert_bleibt_unbekannt(tmp_path, monkeypatch, harness):
    """B2 E7c: faengt fehlendes Journal-Lesen; nicht Serverpreise.

    Naechster: test_r3_cr2_cache_ist_eingabe hat vollstaendiges Journal.
    """
    from test_harness_vergleich_messen import echter_verbrauch, messen_und_lauf_lesen
    v, g = echter_verbrauch(monkeypatch, tmp_path, harness)
    del v['cache_lesen']
    assert messen_und_lauf_lesen(tmp_path, harness, v, g).get('kosten_usd') is None


@pytest.mark.parametrize('harness', ['pi', 'opencode'])
def test_messen_ohne_cache_schreibwert_bleibt_unbekannt(tmp_path, monkeypatch, harness):
    """B2 E7c: faengt fehlendes Journal-Schreiben; nicht Serverpreise.

    Naechster: test_r3_cr2_cache_ist_eingabe hat vollstaendiges Journal.
    """
    from test_harness_vergleich_messen import echter_verbrauch, messen_und_lauf_lesen
    v, g = echter_verbrauch(monkeypatch, tmp_path, harness)
    del v['cache_schreiben']
    assert messen_und_lauf_lesen(tmp_path, harness, v, g).get('kosten_usd') is None


def test_e7_bericht_sperrt_kosten_wie_messen():
    """B2 E7c: faengt Bericht trotz Kostensperre; nicht falsche Modellpreise.

    Naechster: test_e7_fehlende_kosten_sind_nicht_null prueft fehlenden Preis, nicht Cache.
    """
    from test_langfuse_modell_bericht import e7_daten, mb
    manifest, journal = e7_daten()
    for slot in journal['slots']:
        slot['ergebnis']['verbrauch']['cache_lesen'] = 1
    result = mb.e7_bericht(manifest, journal)
    assert all(c['kosten_usd'] is None for c in result['zellen'])
    assert any('Cache-Aufschluesselung' in w for w in result['messluecken'])
    for slot in journal['slots']:
        slot['sammeldienst'] = {'verwertbar': False}
        slot['fremdpfade_im_prompt'] = 2
    result = mb.e7_bericht(manifest, journal)
    assert all(c['tokens'] is None and c['referenztreffer']['n'] == 0
               and c['nicht_verwertbar'] == 3 for c in result['zellen'])
    assert result['paare'][0]['n'] == 0
    assert 'Fremdpfad im Prompt: 6' in mb.e7_text(result)


def test_e7_bericht_nennt_treue_nicht_gemessen():
    """B6 Nr. 6: faengt fehlende Treue-Zeile; nicht einen spaeteren Treue-Fallsatz.

    Naechster: test_e7_kontra_format_ist_keine_go_pflicht misst nur Kontra.
    """
    from test_langfuse_modell_bericht import e7_daten, mb
    result = mb.e7_bericht(*e7_daten())
    assert result['treue'] == 'nicht gemessen (kein Fallsatz)'
    assert 'Treue: nicht gemessen (kein Fallsatz)' in mb.e7_text(result).splitlines()
    assert not any(c['rolle'] == 'treue' for c in result['zellen'])


def _dienst(monkeypatch, *, pid=123, config=None, erreichbar=True):
    """OS process-query boundary; never replace the actual proof function."""
    monkeypatch.setattr(oc, 'erreichbar', lambda *a, **k: erreichbar)
    config = str(oc.CONFIG_PATH) if config is None else config

    def cli(argv, **kwargs):
        command = argv[-1]
        if 'Get-NetTCPConnection' in command:
            return SimpleNamespace(returncode=0, stdout=str(pid))
        assert f'ProcessId={pid}' in command
        return SimpleNamespace(returncode=0, stdout=f'otelcol-contrib.exe --config "{config}"')
    # Nur der Sammeldienst sieht die Attrappe: Importe und andere Module rufen
    # im selben Prozess echtes git auf (sonst je nach Testreihenfolge rot).
    monkeypatch.setattr(oc, 'subprocess', SimpleNamespace(**{**vars(subprocess), 'run': cli}))


@pytest.mark.parametrize('art', ['passt', 'fremd', 'stumm', 'unbekannt', 'endpoint',
    'endpoint_ohne_pfad', 'aus', 'ausnahme', 'wechsel_vor_zweitem'])
def test_lauf_sperrt_bei_fremdem_sammeldienst(tmp_path, monkeypatch, art):
    """B2 E7c: faengt Start bei fremdem Lauscher trotz passendem Prozess daneben.

    Faengt auch stumm, unbestimmbar, OTLP-Abweichung und Mitschrift aus;
    nicht geaenderten Dateiinhalt am selben Konfigurationspfad.
    Naechster: test_resume_bewahrt_ab_reihenfolge prueft keinen Dienst.
    """
    root, _ = vorbereiten(tmp_path)
    calls = []
    starts = []

    def verboten(*a, **k):
        starts.append(True)
        pytest.fail('Lesende Pruefung darf keinen Dienst starten')
    monkeypatch.setattr(oc, 'ensure_dienst', verboten)
    monkeypatch.setattr(oc, 'starte_dienst', verboten)
    # The unrelated matching collector is deliberately not consulted.
    monkeypatch.setattr(oc, '_laufende_konfiguration', lambda: str(oc.CONFIG_PATH))
    _dienst(monkeypatch, config='D:/fremd.yaml' if art == 'fremd' else None,
            erreichbar=art != 'stumm', pid='123\n456' if art == 'unbekannt' else 123)
    if art == 'endpoint':
        monkeypatch.setenv('OTEL_EXPORTER_OTLP_ENDPOINT', 'http://127.0.0.1:9999')
    if art == 'endpoint_ohne_pfad':
        monkeypatch.setenv('OTEL_EXPORTER_OTLP_ENDPOINT', 'http://127.0.0.1:4318')
    if art == 'aus':
        monkeypatch.delenv('KS_SPUREN_AN')
    checks = []
    def pruefer():
        checks.append(True)
        if art == 'ausnahme':
            raise OSError('Prozessabfrage fehlgeschlagen')
        if art == 'wechsel_vor_zweitem' and len(checks) == 3:
            _dienst(monkeypatch, config='D:/fremd.yaml')
        return oc.pruefe_dienst()

    def adapter(*a, **k):
        calls.append(True)
        return antwort()
    state = fahren(root, tmp_path / 'journal', adapter, faelle_je_rolle={'plan': 1},
                   dienst_pruefer=pruefer)
    assert not starts
    if art == 'passt':
        assert len(state['slots']) == len(calls) == 2
    elif art == 'wechsel_vor_zweitem':
        assert len(state['slots']) == len(calls) == 1
        assert state['slots'][0]['sammeldienst']['verwertbar'] is True
        assert 'Sammeldienst' in state['stoppgrund']
    else:
        assert state['slots'] == [] and calls == []
        assert 'Sammeldienst' in state['stoppgrund'] and 'status' in state['stoppgrund']


@pytest.mark.parametrize('aenderung', ['pid', 'konfiguration', 'unbekannt'])
def test_dienstwechsel_waehrend_des_laufs_ist_nicht_verwertbar(tmp_path, aenderung):
    """B2 E7c: faengt Dienstwechsel und ungesicherten Resume; nicht Zwischenwechsel.

    Naechster: test_resume_nach_spawn_startet_unbekannten_slot_nicht_neu hat keine Nachpruefung.
    """
    from test_langfuse_modell_bericht import e7_daten, mb
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    before = {'zustand': 'passt', 'pid': 123, 'konfiguration': 'fixture.yaml',
              'adresse': 'http://127.0.0.1:4318'}
    after = dict(before)
    after[{'pid': 'pid', 'konfiguration': 'konfiguration', 'unbekannt': 'zustand'}[aenderung]] = {
        'pid': 456, 'konfiguration': 'fremd.yaml', 'unbekannt': 'nicht_ermittelbar'}[aenderung]
    sequence = iter([before, after])
    calls = []

    def adapter(*a, **kw):
        calls.append(kw['slot']['harness'])
        return antwort()
    state = fahren(root, journal, adapter, faelle_je_rolle={'plan': 1},
                   dienst_pruefer=lambda: next(sequence))
    assert len(state['slots']) == len(calls) == 1
    old = state['slots'][0]
    assert old['sammeldienst']['verwertbar'] is False and old['kosten_usd'] is None
    # Begruendung: Runde 4 trennt offene Nachpruefung von belegtem Wechsel;
    # nur die offene Pruefung ist wiederholbar, kein neuer Modell-Aufruf dafuer.
    grund = 'Nachpruefung nicht ermittelbar' if aenderung == 'unbekannt' else 'Sammeldienst gewechselt'
    assert state['stoppgrund'] == grund
    assert hv._mess_token_erwartung(old)[1] == 'nicht verwertbar: ' + grund
    resumed = fahren(root, journal, adapter, faelle_je_rolle={'plan': 1}, dienst_pruefer=lambda: before)
    # Runde 11: Belegter Wechsel entwertet nur den alten Slot, nicht die Serie.
    expected = 2
    assert len(calls) == len(resumed['slots']) == expected
    if aenderung == 'unbekannt':
        assert resumed['slots'][0]['sammeldienst']['verwertbar'] is True
    else:
        assert resumed['slots'][0] == old
    # Report also rejects persisted, otherwise priced generations of this slot.
    m, j = e7_daten()
    j['slots'][0]['sammeldienst'] = old['sammeldienst']
    r = mb.e7_bericht(m, j)
    assert r['rohwerte'][0]['kosten'] is None and r['rohwerte'][0]['tokens'] is None
    # Begruendung Runde 4: die unabhaengige Dienst-Datei ueberlebt ein altes Journal.
    # Crash after completion file restores the persisted post-check verdict.
    saved = json.loads((journal / 'journal.json').read_bytes())
    saved['slots'][0]['status'] = 'gestartet'
    saved['slots'][0]['sammeldienst']['nachher'] = None
    (journal / 'journal.json').write_text(json.dumps(saved), encoding='utf-8')
    final = fahren(root, journal, adapter, faelle_je_rolle={'plan': 1}, dienst_pruefer=lambda: before)
    assert final['slots'][0]['sammeldienst']['verwertbar'] is (aenderung == 'unbekannt')
    assert len(calls) == expected


def test_adapteraufruf_kann_keinen_sammeldienst_starten(tmp_path, monkeypatch):
    """B2 E7c: faengt Eigenstart aus Adapter; nicht manuell gestartete Dienste.

    Naechster: test_lauf_sperrt_bei_fremdem_sammeldienst ersetzt den Adapter.
    """
    calls = []
    slot = {'welle_id': 'w', 'anlass': 'pruefung', 'lauf_rolle': 'pruefer-plan',
            'pruefung_id': 'p', 'rolle': 'plan', 'versuch': 1, 'harness': 'pi'}
    for key in ('roh_datei', 'roh_stdout', 'roh_stderr'):
        slot[key] = str(tmp_path / key)
    def run(argv, **kw):
        calls.append(kw['env'])
        return SimpleNamespace(stdout=b'{"raw_output":"GO","meta":{}}', stderr=b'', returncode=0)
    monkeypatch.setattr(hv.subprocess, 'run', run)
    hv._adapter('pi', 'fixture', b'prompt', slot=slot, timeout_s=0, effort='high',
                workspace_root=tmp_path, prompt_ordner=tmp_path)
    assert len(calls) == 1
    with monkeypatch.context() as patch:
        patch.setenv('KS_OTELCOL_EXE', calls[0]['KS_OTELCOL_EXE'])
        patch.setattr(oc.subprocess, 'Popen', lambda *a, **k: pytest.fail('Eigenstart'))
        assert oc.starte_dienst()['zustand'] == 'fehlschlag'


def test_kopierfehler_beim_einrichten_raeumt_laufordner(tmp_path, monkeypatch):
    """B2 E7a: faengt Teil-Kopie ausserhalb Aufraeumblock; nicht hartes Prozessende.

    Naechster: test_exportfehler_raeumt_tar_und_teilordner erreicht die Kopie nicht.
    """
    monkeypatch.undo()
    pg = gm.pr2_pruefgut_modul()
    basis = tmp_path / 'basis'
    basis.mkdir()
    (basis / 'fremd.txt').write_bytes(b'fremd')
    gut = tmp_path / 'gut'
    gut.mkdir()
    (gut / 'prompt.txt').write_bytes(b'prompt')
    stand = tmp_path / 'stand'
    stand.mkdir()
    (stand / 'x.py').write_bytes(b'x')
    fall = {'fall': 'f', 'stand_ordner': gut, 'stand_manifest_sha256': pg.stand_manifest(gut)[0],
            'eingabestand_ordner': stand}
    copy = gm.shutil.copy2
    def kaputt(src, dst, *a, **kw):
        copy(src, dst, *a, **kw)
        raise OSError('Kopie fehlgeschlagen')
    monkeypatch.setattr(gm.shutil, 'copy2', kaputt)
    with pytest.raises(OSError, match='Kopie'):
        gm.pr2_baue_arbeitsordner(fall, 'pi', b'rolle', hv._sha(b'rolle'), lauf_basis=basis)
    assert list(basis.iterdir()) == [basis / 'fremd.txt']

@pytest.mark.parametrize("pfad", [
    "D:/fremd/kopie/Bau_System/scripts/x.py", "D:/a/../Bau_System/scripts/x.py",
    "D:/00_projekte/Bau_System/scripts/x.py"])
def test_fremde_kopie_wird_nicht_abgebildet(pfad):
    assert hv._REPO_ABSOLUT.search(pfad) is None
    assert hv._REPO_ABSOLUT.search("D:/00_projekte/01_werkstatt/Bau_System/scripts/x.py")
