"""E7e: offline consumer path; only network and adapter boundaries are faked."""
import argparse
import json
from datetime import UTC, datetime

import pytest
from test_harness_vergleich_paare import (
    antwort,
    arbeitsordner_attrappe,  # noqa: F401 -- reuse OS boundary fixture
    fahren,
    vorbereiten,
)

from scripts import harness_vergleich as hv


# Nachbau cr-1 bis cr-6: nur diese Testdatei und harness_vergleich.py betroffen.
# Abhaengigkeiten: bestehende Datensatz-, Score-, Huellenleser und PR2; unveraendert.
def _snapshot_offline(target, items=(), **kw):
    return hv.schnappschuss_schreiben(
        ['fixture'], target, beispiel_leser=lambda _: list(items),
        score_leser=lambda _: [], huellen_leser=lambda *a, **k: [], **kw)


def test_cr1_schnappschuss_lehnt_baudatensatz_vor_lesen_ab(tmp_path, capsys):
    """cr-1; E7d: "Bau darf nicht als vollständig unterstützt oder kostenlos mitlaufen."

    Faengt Bau-Versprechen; nicht Exportrechte. Naechster: Bestandsleser-Test,
    der nur Pruefdatensaetze liest und deshalb Bau nicht abweist.
    """
    def verboten(*a, **kw):
        pytest.fail('Bau darf keinen Leser starten')

    with pytest.raises(ValueError, match='Bau'):
        hv.schnappschuss_schreiben(['ks-bau-aufgaben'], tmp_path / 's.json',
                                  beispiel_leser=verboten, score_leser=verboten,
                                  huellen_leser=verboten)
    with pytest.raises(SystemExit) as exc:
        hv.main(['schnappschuss', '--help'])
    assert exc.value.code == 0
    helptext = capsys.readouterr().out
    assert 'auch Bau' not in helptext
    assert 'gesperrt' in helptext


def test_cr2_schnappschuss_meldet_unbrauchbare_metadaten(tmp_path, capsys):
    """cr-2; E7a: "fehlt ein Feld, bleibt die Aufgabe ❓ und wird nicht still aufgefüllt."

    Faengt None, fremden Typ und fehlende ID; nicht echte Datenvollstaendigkeit.
    Naechster: Bestandsleser-Test hat nur gueltige Metadaten.
    """
    items = [{'id': 'none', 'metadata': None}, {'id': 'list', 'metadata': []},
             {'id': 'missing', 'metadata': {}}, {'id': 'absent'},
             {'id': 'valid', 'metadata': {'pruefung_id': 'p'}}]
    result = _snapshot_offline(tmp_path / 's.json', items)
    excluded = result['ausgeschlossen']
    assert {e['item_id'] for e in excluded} == {'none', 'list', 'missing', 'absent'}
    assert all(e['grund'] for e in excluded)
    assert result['items'] == items
    assert json.loads((tmp_path / 's.json').read_bytes())['ausgeschlossen'] == excluded
    assert '4' in capsys.readouterr().err


def test_cr3_schnappschuss_schreibt_atomar_ohne_ueberschreiben(tmp_path, monkeypatch):
    """cr-3; E7a Einfrieren: "volle Item-Fassung".

    Faengt Ueberschreiben und direkte Zielschreibweise; nicht Stromausfall.
    Naechster: Byte-Test nutzt ausschliesslich ein frisches Ziel.
    """
    target = tmp_path / 's.json'
    target.write_bytes(b'vorhanden')
    with pytest.raises(FileExistsError):
        _snapshot_offline(target)
    assert target.read_bytes() == b'vorhanden'
    fresh = tmp_path / 'fresh.json'
    replace = hv.os.replace
    calls = []

    def ersetzen(src, dst):
        assert not fresh.exists()
        assert src.parent == fresh.parent and src != fresh
        assert json.loads(src.read_bytes())['items'] == []
        calls.append(dst)
        replace(src, dst)

    monkeypatch.setattr(hv.os, 'replace', ersetzen)
    _snapshot_offline(fresh)
    assert calls == [fresh]
    assert json.loads(fresh.read_bytes())['items'] == []


def test_cr4_rollenfolge_ist_bei_resume_unabhaengig_von_cli(tmp_path):
    """cr-4; E7: "Auswahl, Reihenfolge und Manifest-Hash werden vor dem ersten Lauf festgehalten".

    Faengt Resume-Abbruch durch CLI-Reihenfolge; nicht Modellstarts.
    Naechster: Resume-Test verwendet nur eine Rolle.
    """
    from test_harness_vergleich_manifest import snapshot

    source = snapshot()
    audit = snapshot()
    for item in audit['items']:
        item['id'] = 'audit-' + item['id']
        item['metadata']['pruef_art'] = 'audit'
        item['metadata']['pruefung_id'] = 'audit-' + item['metadata']['pruefung_id']
    for huelle in audit['huellen']:
        huelle['id'] = 'audit-' + huelle['id']
        huelle['extra']['metadata']['pruef_art'] = 'audit'
        huelle['extra']['metadata']['pruefung_id'] = 'audit-' + huelle['extra']['metadata']['pruefung_id']
    for score in audit['scores']:
        score['id'] = 'audit-' + score['id']
        score['subject']['id'] = 'audit-' + score['subject']['id']
    for key in ('items', 'huellen', 'scores'):
        source[key].extend(audit[key])
    root = tmp_path / 'manifest'
    manifest = hv.manifest_bauen(source, root)
    assert manifest['rollen']['audit']['startbar']
    calls = []

    def adapter(*a, **kw):
        calls.append((kw['slot']['fall'], kw['slot']['harness']))
        return antwort()

    journal = tmp_path / 'journal'
    first = fahren(root, journal, adapter,
                   faelle_je_rolle=hv._fallauswahl(['audit=1', 'plan=1']))
    resumed = fahren(root, journal, adapter,
                     faelle_je_rolle=hv._fallauswahl(['plan=1', 'audit=1']))
    assert first['kopf'] == resumed['kopf']
    assert len(calls) == 4


@pytest.mark.parametrize('count', ['1_0', ' 3', '+3', '٣', '３', '03', '3\n'])
def test_cr5_fallzahl_nur_positive_ascii_dezimalzahl(count):
    """cr-5; E7a Reissleine: "Nicht durch Dubletten oder weniger Fälle erfüllen."

    Faengt int-Sonderformen; nicht zu grosse Fallzahlen im Manifest.
    Naechster: Fallauswahl-Test prueft nur null, Text und Dubletten.
    """
    with pytest.raises(argparse.ArgumentTypeError):
        hv._fallauswahl(['plan=' + count])


def test_cr6_zielordner_wird_vor_lesern_vorbereitet(tmp_path):
    """cr-6; E7a Dateien: "Bestehende Datensatz-/Score-Leser aufrufen, nicht duplizieren."

    Faengt spaeten Zielordnerfehler; nicht entfernte Dateisystemfehler.
    Naechster: Byte-Test hat einen bereits vorhandenen Zielordner.
    """
    target = tmp_path / 'neu' / 'tiefer' / 's.json'
    calls = []

    def examples(_):
        assert target.parent.is_dir()
        calls.append('lesen')
        return []

    hv.schnappschuss_schreiben(['fixture'], target, beispiel_leser=examples,
                              score_leser=lambda _: [], huellen_leser=lambda *a, **k: [])
    assert calls == ['lesen'] and target.is_file()
    blocked = tmp_path / 'datei'
    blocked.write_bytes(b'kein Ordner')
    with pytest.raises(OSError):
        hv.schnappschuss_schreiben(['fixture'], blocked / 's.json',
                                  beispiel_leser=examples, score_leser=lambda _: [],
                                  huellen_leser=lambda *a, **k: [])
    assert calls == ['lesen']


def test_faelle_je_rolle_startet_nur_die_ersten_n_in_manifestreihenfolge(tmp_path, monkeypatch):
    """Fängt Starts außerhalb der Probe; nicht echte Modelle oder Kosten.

    Nächster: test_paarbildung_ordnet_laeufe_derselben_aufgabe_zu startet alle Fälle.
    B2 E7 (2): "diesen fünf nach Zulassung eingefrorenen Items"
    """
    root, manifest = vorbereiten(tmp_path)
    calls = []
    real_lauf = hv.lauf

    def adapter(*a, **kw):
        calls.append((kw['slot']['fall'], kw['slot']['harness']))
        return antwort()

    def offline(manifest_datei, journal, **kw):
        return fahren(root, journal, adapter, **kw)

    # Keep real selection, PR2 loader and journal; replace only external boundaries.
    def injected(*args, **kw):
        monkeypatch.setattr(hv, 'lauf', real_lauf)
        kw.pop('messung_leser')
        return offline(*args, **kw)

    monkeypatch.setattr(hv, 'lauf', injected)
    assert hv.main(['lauf', '--manifest', str(root / 'manifest.json'), '--journal',
                    str(tmp_path / 'journal'), '--modell', 'fixture', '--effort', 'high',
                    '--pi-version', 'fixture', '--opencode-version', 'fixture',
                    '--steuercommit', 'fixture', '--budget-usd', '100',
                    '--reservierung-usd', '1', '--faelle-je-rolle', 'plan=2']) == 0
    # Hans-Go Kommentar 7946148988: Probe braucht beide Referenzen.
    order = [next(f for f in manifest['rollen']['plan']['reihenfolge']
                  if next(x for x in manifest['faelle'] if x['fall'] == f)['referenz'] == ref)
             for ref in ('NO-GO', 'GO')]
    assert calls == [(order[0], 'pi'), (order[0], 'opencode'),
                     (order[1], 'opencode'), (order[1], 'pi')]
    assert len(json.loads((tmp_path / 'journal/journal.json').read_bytes())['slots']) == 4


def test_faelle_je_rolle_bewahrt_ab_reihenfolge_und_resume(tmp_path):
    """Fängt verlorene Reihenfolge, Wiederstarts und geänderte Auswahl; nicht Live-Spawns.

    Nächster: test_resume_bewahrt_ab_reihenfolge hat keine Probe-Auswahl.
    B2 E7: "genau ein Paar pro Item, identische Eingabe-Hashes und Modell-/Anbieter-Wege, A-B/B-A-Reihenfolge"
    """
    root, manifest = vorbereiten(tmp_path)
    calls = []

    def adapter(*a, **kw):
        calls.append((kw['slot']['fall'], kw['slot']['harness']))
        return antwort()

    journal = tmp_path / 'journal'
    first = fahren(root, journal, adapter, faelle_je_rolle={'plan': 3}, budget_usd=1.15)
    # Hans 2026-12-22, Kommentar 7930637355: costs no longer truncate selection.
    assert len(calls) == 6 and first['stoppgrund'] is None
    resumed = fahren(root, journal, adapter, faelle_je_rolle={'plan': 3})
    # Hans-Go Kommentar 7946148988: Referenzwechsel und ab N=4 Entkopplung.
    refs = {f['fall']: f['referenz'] for f in manifest['faelle']}
    ids = manifest['rollen']['plan']['reihenfolge']
    nein = [f for f in ids if refs[f] == 'NO-GO']
    ja = [f for f in ids if refs[f] == 'GO']
    order = [nein[0], ja[0], nein[1]]
    assert calls == [(fid, cli) for i, fid in enumerate(order)
                     for cli in (('pi', 'opencode') if (i + i // 2) % 2 == 0 else ('opencode', 'pi'))]
    assert resumed['kopf']['faelle_je_rolle'] == {'plan': 3}
    fahren(root, journal, adapter, faelle_je_rolle={'plan': 3})
    assert len(calls) == 6
    for selection in ({'plan': 2}, None):
        with pytest.raises(ValueError, match='Bedingungen'):
            fahren(root, journal, adapter, faelle_je_rolle=selection)
    assert len(calls) == 6


def test_faelle_je_rolle_lehnt_unbekannte_rolle_und_zu_grosse_zahl_ab(tmp_path):
    """Fängt Auffüllen, unklare Rollen und ungültige Zahlen; nicht echten Bestandsmangel.

    Nächster: test_rollenauswahl_sperrt_bau_bis_e7d hat keine Fallzahlen.
    B2 E7a Reissleine: "Nicht durch Dubletten oder weniger Fälle erfüllen."
    """
    root, manifest = vorbereiten(tmp_path)

    def kein_start(*a, **kw):
        pytest.fail('Ungueltige Auswahl darf keinen Adapter starten')

    for selection in ({'fremd': 1}, {'plan': 31}, {'plan': 0}, {'plan': -1},
                      {'plan': True}, {'plan': 1.5}, {}):
        journal = tmp_path / 'journal'
        with pytest.raises(ValueError, match='Fallauswahl'):
            fahren(root, journal, kein_start, faelle_je_rolle=selection)
        assert not journal.exists()
    with pytest.raises(ValueError, match='Rollen'):
        fahren(root, tmp_path / 'journal', kein_start, faelle_je_rolle={'plan': 1}, rollen=['audit'])
    for values in (['fremd=1'], ['plan=0'], ['plan=x'], ['plan=1', 'plan=2'], ['plan']):
        # CLI parsing owns ArgumentTypeError, not the execution API's ValueError.
        with pytest.raises(argparse.ArgumentTypeError):
            hv._fallauswahl(values)
    assert hv._fallauswahl(['plan=1', 'audit=2', 'kontra=1']) == {
        'plan': 1, 'audit': 2, 'kontra': 1}
    assert manifest['rollen']['plan']['anzahl'] == 30


def test_schnappschuss_nutzt_bestandsleser_und_vollen_huellenpool(tmp_path, monkeypatch):
    """Fängt jüngste statt vollständige Hüllen und doppelte Abfragen; nicht echte Langfuse-Daten.

    Nächster: test_manifest_zaehlt_unabhaengige_faelle injiziert den fertigen Hüllenpool.
    B2 E7a Dateien: "Bestehende Datensatz-/Score-Leser aufrufen, nicht duplizieren."
    """
    from scripts import experiment_backend, langfuse_bewertung, spuren_backend

    calls = []
    moment = datetime(2026, 12, 18, tzinfo=UTC)

    def examples(name):
        calls.append(('items', name))
        return [{'id': name, 'metadata': {'pruefung_id': 'same'}, 'created_at': moment}]

    def scores(name):
        calls.append(('scores', name))
        return [{'id': name, 'at': moment}]

    def observations(pid, limit, *, vollstaendig):
        calls.append(('huellen', pid, limit, vollstaendig))
        assert vollstaendig is True
        return [{'id': 'historisch', 'start_time': moment}, {'id': 'juengste'}]

    monkeypatch.setattr(experiment_backend, 'beispiele_lesen', examples)
    monkeypatch.setattr(langfuse_bewertung, 'go_scores_lesen', scores)
    monkeypatch.setattr(spuren_backend, 'huellen_zu_pruefung', observations)
    target = tmp_path / 'snapshot.json'
    datasets = ['ks-pruefurteil-plan', 'ks-pruefurteil-audit', 'ks-pruefurteil-kontra']
    args = ['schnappschuss', '--ausgabe', str(target)]
    for name in datasets:
        args.extend(['--datensatz', name])
    assert hv.main(args) == 0
    data = json.loads(target.read_bytes())
    assert [h['id'] for h in data['huellen']] == ['historisch', 'juengste']
    assert calls == ([('items', n) for n in datasets]
                     + [('scores', n) for n in hv.SCORE_NAMEN]
                     + [('huellen', 'same', spuren_backend.LANGFUSE_MAX_LAUFE, True)])
    assert data['scores'][0]['at'] == moment.isoformat()
    assert data['huellen'][0]['start_time'] == moment.isoformat()
    assert data['items'][0]['created_at'] == moment.isoformat()


def test_schnappschuss_schreibt_bytegenau_und_ohne_netz_im_test(tmp_path, monkeypatch):
    """Fängt Byte-/CRLF-Änderung und Netzaufrufe; nicht Vollständigkeit des echten Bestands.

    Nächster: test_manifest_bindet_score_an_item_versuch_und_bytehash startet beim fertigen Snapshot.
    B2 E7a Einfrieren: "UTF-8-Bytes mit `write_bytes()`/`read_bytes()` ohne CRLF-Umwandlung hashen"
    """
    import socket

    from test_harness_vergleich_manifest import snapshot

    def kein_netz(*a, **kw):
        pytest.fail('Offline-Test darf kein Netz aufrufen')

    monkeypatch.setattr(socket.socket, 'connect', kein_netz)
    source = snapshot()
    source['items'][0]['input']['prompt'] = 'Zeile eins\r\nGrüße\r\n'
    # Existing schnappschuss_lesen groups scores by SCORE_NAMEN, not item order.
    source['scores'] = [s for name in hv.SCORE_NAMEN for s in source['scores'] if s['name'] == name]
    target = tmp_path / 'snapshot.json'
    hv.schnappschuss_schreiben(
        ['fixture'], target, beispiel_leser=lambda name: source['items'],
        score_leser=lambda name: [s for s in source['scores'] if s['name'] == name],
        # The backend boundary returns only the requested task's pool.
        huellen_leser=lambda pid, *a, **kw: [h for h in source['huellen']
                                          if h['extra']['metadata']['pruefung_id'] == pid])
    assert target.read_bytes() == hv._json_bytes(source)
    manifest = hv.manifest_bauen(json.loads(target.read_bytes()), tmp_path / 'manifest')
    fall = next(f for f in manifest['faelle'] if f['item_id'] == source['items'][0]['id'])
    assert hv.prompt_pruefen(tmp_path / 'manifest', fall) == hv.prompt_bauen(source['items'][0]).encode('utf-8')
