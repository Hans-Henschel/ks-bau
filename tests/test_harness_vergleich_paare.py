"""E7b offline: real PR2 single-attempt runner, fake adapter and telemetry only."""
import json

import pytest
from test_harness_vergleich_manifest import snapshot

from scripts import harness_vergleich as hv


@pytest.fixture(autouse=True)
def arbeitsordner_attrappe(tmp_path, monkeypatch):
    """OS workspace boundary only: no real harness/process or cross-drive policy probe.

    Real PR2 evaluation, logs and single-attempt execution remain in the path.
    Cross-drive admission is NOT claimed by these offline tests.
    """
    import uuid

    from scripts.bench.gobias import gobias_messung as pr2

    def bauen(*args, **kwargs):
        folder = tmp_path / uuid.uuid4().hex
        workspace = folder / 'ws'
        workspace.mkdir(parents=True)
        return folder, workspace, {'attrappe': True}

    monkeypatch.setattr(pr2, 'pr2_baue_arbeitsordner', bauen)
    # E7h: export boundary uses the same synthetic commit as the rule fixture.
    stand = tmp_path / 'eingabestand'
    stand.mkdir()
    monkeypatch.setattr(hv._StandCache, 'hole', lambda self, quelle: (stand, {
        'stand_commit': quelle['commit'], 'stand_baum': 'fixture-tree',
        'stand_dateien': 0, 'export_ausgeschlossen': []}))
    monkeypatch.setenv('KS_SPUREN_AN', '1')
    monkeypatch.delenv('OTEL_EXPORTER_OTLP_ENDPOINT', raising=False)
    monkeypatch.delenv('OTEL_EXPORTER_OTLP_TRACES_ENDPOINT', raising=False)
    # E7g: source checkout is an OS boundary; synthetic manifest commit is not real.
    monkeypatch.setattr(hv, '_eingefrorene_regeln', lambda stand: {
        'regeln/_wegweiser/gilt-immer.md': b'frozen rules\r\n'})


def vorbereiten(tmp_path):
    root = tmp_path / 'manifest'
    manifest = hv.manifest_bauen(snapshot(), root)
    return root, manifest


def fahren(root, journal, adapter, **kw):
    options = {'budget_usd': 100, 'reservierung_usd': 1, 'modell': 'test-model', 'effort': 'high',
               'versionen': {'pi': 'fixture-pi', 'opencode': 'fixture-oc'},
               # E7h: offline service proof, never a collector start.
               'dienst_pruefer': lambda: {'zustand': 'passt', 'pid': 123,
                   'adresse': 'http://127.0.0.1:4318', 'konfiguration': 'fixture.yaml',
                   'erwartete_konfiguration': 'fixture.yaml'},
               'steuercommit': 'fixture-commit', 'adapter': adapter,
               'sitzung_leser': lambda *a, **k: ({'spur_gelesen': True}, []),
               'messung_leser': lambda slot: [{'huelle_id': slot['kennung'],
                                            'trace_id': 'trace-' + slot['kennung'],
                                            'kosten_usd': 0.1}]}
    options.update(kw)
    return hv.lauf(root / 'manifest.json', journal, **options)


def test_paarbildung_ordnet_laeufe_derselben_aufgabe_zu(tmp_path):
    """Fängt falsche Paare/Doppelstarts; nicht die historische Referenzwahrheit.

    Nächster Bestand: test_manifest_zaehlt_unabhaengige_faelle (nur Zulassung).
    E7b Paarvertrag: "stabiler Schlüssel aus Manifest-Hash, Fall-ID, Harness und explizitem Versuch".
    """
    root, manifest = vorbereiten(tmp_path)
    calls = []

    def adapter(cli, model, prompt, *, slot, **options):
        saved = json.loads((tmp_path / 'journal' / 'journal.json').read_bytes())
        assert next(s for s in saved['slots'] if s['schluessel'] == slot['schluessel'])['status'] == 'gestartet'
        assert prompt == hv.prompt_pruefen(root, next(f for f in manifest['faelle'] if f['fall'] == slot['fall']))
        assert options['timeout_s'] == 0
        calls.append((slot['fall'], cli, slot['versuch']))
        # Healthy adapters report both exits; missing returncode is a PR2 outage.
        return 'VERDICT: GO', {'meta': {'adapter_exit': 0, 'returncode': 0, 'run_status': 'ok'}}

    result = fahren(root, tmp_path / 'journal', adapter)
    order = manifest['rollen']['plan']['reihenfolge']
    expected = [(fid, cli, 1) for i, fid in enumerate(order)
                for cli in (('pi', 'opencode') if i % 2 == 0 else ('opencode', 'pi'))]
    assert calls == expected
    assert len({s['pruefung_id'] for s in result['slots']}) == 60
    assert all(s['status'] == 'abgeschlossen' and s['huelle_id'] and s['trace_id'] for s in result['slots'])
    assert {(s['fall'], s['harness'], s['versuch']) for s in result['slots']} == set(expected)
    fahren(root, tmp_path / 'journal', adapter)
    assert calls == expected


def antwort(*args, **kwargs):
    return 'VERDICT: GO', {'meta': {'adapter_exit': 0, 'returncode': 0, 'run_status': 'ok'}}


def test_resume_nach_spawn_startet_unbekannten_slot_nicht_neu(tmp_path):
    """Fängt Nachbezahlen nach unklarem Start; nicht realen Anbietertod.

    Nächster: test_wiederaufnahme_ueberspringt_fertige_und_reicht_nachfahren_durch
    in test_pr2_r1_start.py (nur Gruppenstatus, kein vor Spawn reservierter Slot).
    E7b Resume: "Bereits gestarteter, aber unklarer Slot bleibt `unbekannt`, niemals automatisch erneut bezahlen".
    """
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    calls = []

    def absturz(*a, **k):
        calls.append(k['slot']['schluessel'])
        raise RuntimeError('Prozesszustand nach Spawn unklar')

    with pytest.raises(RuntimeError, match='unklar'):
        fahren(root, journal, absturz)
    seen = []
    result = fahren(root, journal, absturz, prozess_leser=lambda s: seen.append(s) or 'lebt')
    assert len(calls) == 1 and len(seen) == 1
    assert result['slots'][0]['status'] == 'unbekannt'
    assert result['slots'][0]['prozesszustand'] == 'lebt'
    assert result['stoppgrund'] == 'Unbekannter Startstatus'
    # E7h: no post-check after an ambiguous spawn; even measured cost is unconfirmed.
    assert result['kosten_fehlend'] == 1


def test_unbekannter_slot_wird_nur_ausdruecklich_als_neuer_versuch_freigegeben(tmp_path):
    """E7b Resume: "nach Ursachenklärung expliziter neuer Versuch, alter bleibt mit Ausfall und Kosten erhalten".
    Fängt stille Freigabe und verlorene Historie; nicht die Ursachenklärung selbst.
    Nächster: test_resume_nach_spawn_startet_unbekannten_slot_nicht_neu erlaubt nie Freigabe.
    """
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    calls = []

    def crash(*a, **k):
        calls.append(k['slot']['versuch'])
        raise RuntimeError('unklar')

    with pytest.raises(RuntimeError, match='unklar'):
        fahren(root, journal, crash)
    blocked = fahren(root, journal, antwort, versuch=2)
    old = blocked['slots'][0]
    assert len(blocked['slots']) == 1 and old['status'] == 'unbekannt'
    with pytest.raises(ValueError, match='Freigabe'):
        fahren(root, journal, antwort, freigaben={old['schluessel']: 'Ursache geklaert'})
    released = fahren(root, journal, antwort, versuch=2,
                      freigaben={old['schluessel']: 'Anbieterabbruch bestaetigt'},
                      prozess_leser=lambda s: 'tot')
    assert len(released['slots']) == 61
    kept = released['slots'][0]
    # E7h: an attempt without a recorded matching post-check keeps unknown cost.
    assert kept['status'] == 'unbekannt' and kept['kosten_usd'] is None
    assert kept['freigaben'] == [{'grund': 'Anbieterabbruch bestaetigt', 'neuer_versuch': 2}]
    assert all(s['versuch'] == 2 for s in released['slots'][1:])
    assert calls == [1]


def test_resume_behaelt_gemessene_kosten_ohne_neue_messung(tmp_path):
    """E7b Resume: "Hüllen-Ingestion/Anreicherung wiederholen darf keinen Modell-Neustart auslösen".
    Fängt verlorene Kosten sowie stille Kostenkorrektur, nicht Preisfrische.
    Nächster: test_abgeschlossener_slot_wird_nur_angereichert liefert immer neue Messung.
    """
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    # Hans 2026-12-22, Kommentar 7930637355: budget is display only.
    first = fahren(root, journal, antwort, budget_usd=1.15, faelle_je_rolle={'plan': 1})
    assert len(first['slots']) == 2

    def kein_start(*a, **k):
        pytest.fail('Modell darf ohne neues Budget nicht starten')

    resumed = fahren(root, journal, kein_start, budget_usd=1.15, messung_leser=lambda s: [],
                     faelle_je_rolle={'plan': 1})
    assert [s['kosten_usd'] for s in resumed['slots']] == [0.1, 0.1]
    assert resumed['kosten_fehlend'] == 0
    conflict = fahren(root, journal, kein_start, faelle_je_rolle={'plan': 1}, messung_leser=lambda s: [{
        'huelle_id': s['huelle_id'], 'trace_id': s['trace_id'], 'kosten_usd': 0.2}])
    assert conflict['stoppgrund'] is None
    assert all(s['kosten_usd'] == 0.1 and s['kostenkonflikt'] for s in conflict['slots'])


def test_resume_bewahrt_ab_reihenfolge(tmp_path):
    """Fängt umgedrehte Reihenfolge nach Resume; nicht Harness-Scheduler intern.

    Nächster: test_paarbildung_ordnet_laeufe_derselben_aufgabe_zu (ununterbrochen).
    E7b Paarvertrag: "Reihenfolge auch nach Wiederaufnahme unverändert."
    """
    root, manifest = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    calls = []

    def adapter(*a, **k):
        calls.append((k['slot']['fall'], k['slot']['harness']))
        return antwort()

    # Hans 2026-12-22, Kommentar 7930637355: small budget does not truncate order.
    first = fahren(root, journal, adapter, budget_usd=1.15)
    assert len(first['slots']) == 60
    fahren(root, journal, adapter)
    order = manifest['rollen']['plan']['reihenfolge']
    assert calls == [(fid, cli) for i, fid in enumerate(order)
                     for cli in (('pi', 'opencode') if i % 2 == 0 else ('opencode', 'pi'))]


@pytest.mark.parametrize('messungen', [[], [{'huelle_id': 'h', 'trace_id': 't'}],
                                       [{'huelle_id': 'h', 'trace_id': 't', 'kosten_usd': None}],
                                       [{'huelle_id': 'h', 'trace_id': 't', 'kosten_usd': -1}],
                                       [{'huelle_id': 'h', 'trace_id': 't', 'kosten_usd': float('nan')}],
                                       [{'huelle_id': 'h', 'trace_id': 't', 'kosten_usd': 0.1}] * 2])
def test_budget_blockiert_bei_fehlenden_kosten(tmp_path, messungen):
    """Fängt Nullersatz/mehrdeutige Hüllen; nicht sicheren maximalen Spend.

    Nächster: test_resume_bewahrt_ab_reihenfolge (nur bekannte Kosten).
    Hans 2026-12-22, Kommentar 7930637355: fehlende Kosten zaehlen, nur Huelle sperrt.
    """
    root, _ = vorbereiten(tmp_path)
    calls = []

    def adapter(*a, **k):
        calls.append(k['slot']['kennung'])
        return antwort()

    for _ in range(2):
        result = fahren(root, tmp_path / 'journal', adapter, messung_leser=lambda s: messungen)
        # Hans 2026-12-22, Kommentar 7930637355: only identity gaps block.
        ambiguous = not messungen or len(messungen) != 1
        assert len(calls) == (1 if ambiguous else 60)
        assert result['kosten_fehlend'] == len(calls)
        assert all(s['kosten_usd'] is None for s in result['slots'])
        assert bool(result['stoppgrund']) == ambiguous


def test_laufende_lebenszeichen_werden_nicht_durch_wartefrist_beendet(tmp_path):
    """Fängt UI-Warteende als Lauf-Abbruch; nicht echten Telemetrieverlust.

    Nächster: test_resume_nach_spawn_startet_unbekannten_slot_nicht_neu (toter Aufrufer).
    E7b Zeitgrenze: "Aufsicht muss mit Lebenszeichen weiterlaufen; Ende eines UI-Warteaufrufs darf sie nicht mitreißen".
    """
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    root, _ = vorbereiten(tmp_path)
    gestartet, weiter = Event(), Event()
    pulses = []

    def adapter(*a, **k):
        assert k['timeout_s'] == 0
        pulses.append('arbeitet')
        gestartet.set()
        # Test-only safety bound, NOT the product lifetime (H2/H6).
        assert weiter.wait(10), 'Testfreigabe fehlt'
        pulses.append('fertig')
        return antwort()

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(fahren, root, tmp_path / 'journal', adapter, budget_usd=1)
        try:
            assert gestartet.wait(10), 'Adapter wurde nicht erreicht'
            # UI returns immediately while the supervisor remains alive.
            assert not future.done()
            assert pulses == ['arbeitet']
        finally:
            weiter.set()
        result = future.result(timeout=10)
    # Hans 2026-12-22, Kommentar 7930637355: all 60 slots now run, not just one.
    assert pulses == ['arbeitet', 'fertig'] * 60
    assert all(s['status'] == 'abgeschlossen' for s in result['slots'])


@pytest.mark.parametrize('budget,reservierung', [(None, 1), (100, None), (-1, 1),
                                               (float('inf'), 1), (0.5, 1)])
def test_ohne_explizites_budget_keine_reservierung(tmp_path, budget, reservierung):
    """Hans 2026-12-22, Kommentar 7930637355: budget is display only.

    Faengt alte Budget-Startsperre; nicht laufenden Spend.
    Naechster: test_budget_blockiert_bei_fehlenden_kosten prueft Messwerte.
    """
    root, _ = vorbereiten(tmp_path)

    # Hans 2026-12-22, Kommentar 7930637355: missing budget permits starts.
    result = fahren(root, tmp_path / 'journal', antwort,
                    budget_usd=budget, reservierung_usd=reservierung)
    assert len(result['slots']) == 60 and result['stoppgrund'] is None


def test_resume_verweigert_geaenderte_bedingungen(tmp_path):
    """E7b Kopfvergleich; fängt Modellmischung, nicht Versions-Lüge des Aufrufers.

    Nächster: test_pr2_wiederaufnahme_mit_anderen_werten_im_kopf_wird_abgewiesen
    (PR2-Kopf statt E7-Journalbedingungen).
    E7b Dateien: "tatsächliche CLI-Version/Denkstufe und Steuercommit einfrieren".
    """
    root, _ = vorbereiten(tmp_path)
    fahren(root, tmp_path / 'journal', antwort, budget_usd=0)
    with pytest.raises(ValueError, match='Bedingungen'):
        fahren(root, tmp_path / 'journal', antwort, modell='fremdes-modell')


def test_abgeschlossener_slot_wird_nur_angereichert(tmp_path):
    """E7b Resume; fängt Modellstart bei Ingestion-Wiederholung, nicht Netzverlust.

    Nächster: test_pr2_wiederaufnahme_und_mischung_verweigert (keine Ingestion).
    E7b Resume: "Hüllen-Ingestion/Anreicherung wiederholen darf keinen Modell-Neustart auslösen."
    """
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    calls = []

    def adapter(*a, **k):
        calls.append(k['slot']['kennung'])
        return antwort()

    result = fahren(root, journal, adapter, messung_leser=lambda s: [])
    assert len(calls) == 1 and result['slots'][0]['status'] == 'abgeschlossen'
    # Hans 2026-12-22, Kommentar 7930637355: resume enriches, then continues.
    old_id = result['slots'][0]['kennung']
    result = fahren(root, journal, adapter, budget_usd=1)
    assert len(calls) == 60 and calls.count(old_id) == 1 and result['kosten_fehlend'] == 0
    assert result['slots'][0]['kosten_usd'] == 0.1


def test_pr2_betriebsfehler_wird_nicht_automatisch_wiederholt(tmp_path):
    """E7b Restlücke: fängt PR2-Autoretry und verlorenen Serien-Stopp; keine Anbieterprobe.

    Nächster: test_pr2_betriebsfehler_genau_eine_wiederholung (PR2 wiederholt bewusst).
    E7b Restlücke: "Wiederholung ausdrücklich separat, Rohhistorie erhalten."
    """
    from scripts.bench.gobias.gobias_messung import PR2_SERIEN_STOPP
    root, _ = vorbereiten(tmp_path)
    calls = []

    def fehler(*a, **k):
        calls.append(k['slot']['schluessel'])
        return '', {'meta': {'adapter_exit': 1, 'run_status': 'fehler'}}

    result = fahren(root, tmp_path / 'journal', fehler)
    assert len(calls) == len(set(calls)) == 2 * PR2_SERIEN_STOPP - 1
    assert result['stoppgrund'].startswith('PR2 Serien-Stopp:')
    assert all(s['versuch'] == 1 for s in result['slots'])


def test_resume_findet_gesicherten_abschluss_ohne_neustart(tmp_path):
    """E7b Resume: fängt Crash zwischen Abschlussdatei und Journal; keine kaputte Platte.

    Nächster: test_pr2_wiederaufnahme_und_mischung_verweigert (nur endgültige Sätze).
    E7b Resume: "reserviert/gestartet ohne Abschluss zuerst Prozesszustand, Rohdatei und eindeutige Hülle über gespeicherte Kennung abgleichen."
    """
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'
    result = fahren(root, journal, antwort, budget_usd=1)
    result['slots'][0]['status'] = 'gestartet'
    del result['slots'][0]['ergebnis']
    (journal / 'journal.json').write_text(json.dumps(result), encoding='utf-8')

    def verboten(*a, **k):
        pytest.fail('Gesicherter Abschluss darf nicht erneut starten')

    result = fahren(root, journal, verboten, budget_usd=1,
                    prozess_leser=lambda s: 'tot')
    # Hans 2026-12-22, Kommentar 7930637355: first run completes all slots.
    assert len(result['slots']) == 60 and result['slots'][0]['status'] == 'abgeschlossen'
    assert result['slots'][0]['roh_vorhanden']


def test_journalsperre_verhindert_zweiten_koordinator(tmp_path):
    """E7b Reservierung: fängt parallele Doppelstarts; nicht Netzwerk-Dateisysteme.

    Nächster: test_pr2_voller_lauf_urteil_rauschblock_und_kopf (kein zweiter Koordinator).
    E7b Kosten-Reissleine: "Ein Offline-Journal verhindert Doppelreservierung".
    """
    from filelock import Timeout
    root, _ = vorbereiten(tmp_path)
    journal = tmp_path / 'journal'

    def adapter(*a, **k):
        with pytest.raises(Timeout):
            fahren(root, journal, antwort)
        return antwort()

    # Hans 2026-12-22, Kommentar 7930637355: budget does not cap lock probes.
    result = fahren(root, journal, adapter, budget_usd=1)
    assert len(result['slots']) == 60


@pytest.mark.parametrize('freigabe', [set(), {'routing'}, {'pruefung'}])
def test_adapter_transport_traegt_identitaet_und_unveraenderte_bytes(tmp_path, monkeypatch, freigabe):
    """E7b Paar-/Zeitvertrag: fängt falsches argv/CRLF/Timeout; nicht echten Harnessstart.

    Nächster: test_argv_aufruf_vorlage in test_pr2_r1_start.py (nur Gruppenstarter).
    E7b Paarvertrag: "Separate neue `pruefung_id` je tatsächlichem Prüflauf".
    E7b Zeitgrenze: "kein `communicate(timeout=...)` um einen lebendigen Adapter."
    """
    from pathlib import Path
    from types import SimpleNamespace
    import modellkarte
    monkeypatch.setattr(modellkarte, 'kategorie_quelle', lambda: {
        ('pi', 'test-model'): {'freigabe': freigabe}})
    lauf_rolle = 'pruefer-audit' if 'pruefung' in freigabe else 'messung'
    prompt = b'eingefroren\r\nSECRET-ONLY-IN-FIXTURE'
    slot = {'anlass': 'pruefung', 'lauf_rolle': 'pruefer-audit', 'rolle': 'audit',
            'pruefung_id': 'eigene-pruefung', 'welle_id': 'eigene-welle',
            'harness': 'pi', 'versuch': 2, 'roh_stdout': str(tmp_path / 'stdout'),
            # E7h: the adapter's no-start path is anchored in the journal directory.
            'roh_stderr': str(tmp_path / 'stderr'), 'roh_datei': str(tmp_path / 'roh.json')}
    seen = []

    def prozess(argv, **kwargs):
        seen.append(argv)
        assert 'timeout' not in kwargs and kwargs['stdin'] == hv.subprocess.DEVNULL
        assert Path(argv[argv.index('--prompt-file') + 1]).read_bytes() == prompt
        expected = {'--timeout': '0', '--pruefung-id': slot['pruefung_id'],
                    '--welle-id': slot['welle_id'], '--anlass': 'pruefung',
                    '--pruef-art': 'audit', '--lauf-rolle': lauf_rolle,
                    '--pruef-versuch': '2', '--rolle': 'ks-pruefer', '--effort': 'high'}
        assert all(argv[argv.index(flag) + 1] == value for flag, value in expected.items())
        assert ('--freigabe-ausnahme' in argv) == (lauf_rolle == 'messung')
        if lauf_rolle == 'messung':
            assert argv[argv.index('--freigabe-ausnahme') + 1] == 'Harness-Vergleich: audit'
        return SimpleNamespace(stdout=b'{"raw_output":"GO","meta":{}}\n', stderr=b'roh', returncode=0)

    monkeypatch.setattr(hv.subprocess, 'run', prozess)
    answer, envelope = hv._adapter('pi', 'test-model', prompt, slot=slot,
                                   timeout_s=0, effort='high', workspace_root=str(tmp_path),
                                   prompt_ordner=tmp_path)
    assert len(seen) == 1 and answer == 'GO' and envelope['meta']['adapter_exit'] == 0
    assert (tmp_path / 'stderr').read_bytes() == b'roh'
    assert json.loads((tmp_path / 'stdout').read_bytes())['raw_output'] == 'GO'


def test_rollenauswahl_sperrt_bau_bis_e7d(tmp_path):
    """Fängt Bau als Read-only-Prüflauf; nicht den E7d-Bauanschluss selbst.

    Nächster: test_manifest_bau_bindet_huelle_ohne_erfundene_produzentenfelder
    (nur Zulassung, keine Lauf-/Schreibrolle).
    Bauplan E7d: "Das ist kein Bau-Erstaudit."
    """
    root, manifest = vorbereiten(tmp_path)
    # Synthetic second role isolates dispatcher admission, not E7a admission.
    manifest['rollen']['bau'] = {'startbar': True, 'reihenfolge': []}
    data = hv._json_bytes(manifest)
    (root / 'manifest.json').write_bytes(data)
    (root / 'manifest.sha256').write_text(hv._sha(data), encoding='ascii')
    with pytest.raises(ValueError, match='E7d'):
        fahren(root, tmp_path / 'blocked', antwort)
    assert not (tmp_path / 'blocked' / 'journal.json').exists()
    result = fahren(root, tmp_path / 'checks', antwort, rollen=['plan'], budget_usd=0)
    # Hans 2026-12-22, Kommentar 7930637355: zero display budget permits plan.
    assert result['kopf']['rollen'] == ['plan'] and len(result['slots']) == 60
