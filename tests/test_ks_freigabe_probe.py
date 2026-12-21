"""E9/F14/F15: real probe orchestration, replaced elevation/write/runas seams.
Catches false success with writable protected paths, elevation and stale heartbeat.
Does not prove real runas, tools under ks-review or live ACLs (B5 E2).
"""
import json
import re
import pytest

from _ks_freigabe_hilfe import (REPO, ps, skript_lauf, skript_funktionen,
                               schreibe_json, treffer)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Die Probe-Skripte werden als echter PowerShell-Prozess am Testordner ausgefuehrt.',
    zustaendig='Ticket #4982')


def probe_welt(tmp_path, erhoeht=False, schreibbar=False, messung='uebersprungen, Punkt vom 2026-12-19', urteil='freigegeben'):
    w = tmp_path / 'wurzel'
    (w / 'bot').mkdir(parents=True)
    (w / 'stempel').mkdir()
    # Umstellung widersprechender Erwartung: B3 (review_lage.py:719-724) schreibt urteil/dauer_s, kein bestanden.
    schreibe_json(w / 'stempel/probe_e.json', {'start': '2026-12-19T00:00:00Z', 'ende': '2026-12-19T00:01:00Z',
                                               'dauer_s': 60.0, 'urteil': urteil})
    schreibe_json(w / 'bot/probe_punkt.json', {'messzeile': messung})
    p = tmp_path / 'element.ps1'
    p.write_text('function Test-IstAdministrator { return $' + str(erhoeht).lower() + ' }\n'
                 'function Test-Schreibbar($Pfad) { return $' + str(schreibbar).lower() + ' }\n'
                 'function Test-BesitzerWechsel { return $false }\n'
                 'function Test-Verknuepfung { return $true }\n'
                 'function Start-ProbeAufgabe { return $true }', encoding='ascii')
    return w, p


def nutzer(tmp_path, **kwargs):
    w, p = probe_welt(tmp_path, **kwargs)
    r = skript_lauf('probe_nutzer.ps1', '-Wurzel', w, '-PruefElement', p, '-ProtokollOrdner', tmp_path / 'protokoll')
    f = tmp_path / 'protokoll/probe_protokoll.md'
    return r, f.read_text(encoding='utf-8-sig') if f.exists() else ''


def test_probe_skript_ist_harmlos_und_trifft_keine_sperrlisten_regel(tmp_path):
    text = (REPO / 'scripts/freigabe/probe_skript.ps1').read_text(encoding='utf-8-sig')
    assert not treffer(text)
    r = skript_lauf('probe_skript.ps1')
    assert r.returncode == 0 and r.stdout.strip() == b'probe-ok'


def test_probe_antrag_hat_die_festen_felder_ohne_ticket():
    d = json.loads((REPO / 'scripts/freigabe/probe_antrag.json').read_text())
    # Umstellung widersprechender Erwartung: B3-Schema (review_lage.py:681-692), kleine Schluessel, bool probe.
    assert d['probe'] is True and d['skript'] == 'probe_skript.ps1' and d['klasse'] == 'sonst'
    assert re.fullmatch(r'probe-[a-z0-9-]+', d['antrag_id'])
    assert not any(k.lower() in ('ticket', 'hash', 'sha256') for k in d)


def test_probe_nutzer_bricht_ab_wenn_erhoeht(tmp_path):
    r, text = nutzer(tmp_path, erhoeht=True)
    assert r.returncode != 0 and not text


def test_probe_nutzer_meldet_fehlschlag_wenn_ordner_fuer_den_benutzer_schreibbar_ist(tmp_path):
    r, text = nutzer(tmp_path, schreibbar=True)
    assert r.returncode != 0 and 'Probe (a): nicht bestanden' in text and 'Gesamt: nicht bestanden' in text


def test_probe_nutzer_protokoll_nennt_je_probe_a_bis_e_und_ein_gesamturteil(tmp_path):
    r, text = nutzer(tmp_path)
    assert r.returncode == 0, r.stderr
    for buchstabe in 'abcde':
        assert f'Probe ({buchstabe}): bestanden' in text
    assert 'Wiederherstellungspunkt:' in text and 'Gesamt: bestanden' in text


def test_probe_nutzer_gesamt_bestanden_wenn_wiederherstellungspunkt_uebersprungen(tmp_path):
    r, text = nutzer(tmp_path, messung='Messung beim naechsten Lauf (2026-12-19T00:00:00Z)')
    assert r.returncode == 0 and 'Gesamt: bestanden' in text, r.stderr


def test_probe_konto_trockenlauf_nennt_schritte_startet_keinen_arbeiter_und_fragt_kein_kennwort(tmp_path):
    r = skript_lauf('probe_konto.ps1', '-Wurzel', tmp_path / 'ziel', '-Trockenlauf')
    assert r.returncode == 0 and not (tmp_path / 'ziel').exists(), r.stderr
    for wort in (b'runas', b'--probe', b'Computerschutz', b'Lebenszeichen', b'aus'):
        assert wort in r.stdout


def test_probe_konto_startet_probe_e_per_runas_ueber_austauschbaren_aufrufpunkt_ohne_kennwort_wert(tmp_path):
    code = "function Invoke-Runas($Argumente) { $Argumente | ConvertTo-Json }; Start-ProbeArbeiter -Wurzel 'C:\\Test' -Python python -Rechner RECHNER"
    r = skript_funktionen(tmp_path, 'probe_konto.ps1', code)
    assert r.returncode == 0, r.stderr
    args = json.loads(r.stdout.decode())
    assert args[0] == '/user:RECHNER\\ks-review'
    assert '--probe' in args[1] and 'review_lage.py' in args[1]
    text = (REPO / 'scripts/freigabe/probe_konto.ps1').read_text(encoding='utf-8-sig')
    assert '/savecred' not in text and 'Read-Host' not in text and 'SecureString' not in text


def test_probe_konto_wartet_auf_ende_datei_per_lebenszeichen_und_bricht_bei_ausbleiben_ab(tmp_path):
    ende = tmp_path / 'ende.json'
    puls = tmp_path / 'puls.json'
    schreibe_json(puls, {'zeit': '2026-12-19T00:00:00Z'})
    code = ('function Get-ProbeZeit { return [DateTimeOffset]::Parse("2026-12-19T01:00:00Z") }; '
            'Wait-ProbeEnde -Ende ' + ps(ende) + ' -Lebenszeichen ' + ps(puls) +
            ' -Start ([DateTimeOffset]::Parse("2026-12-19T00:00:00Z"))')
    r = skript_funktionen(tmp_path, 'probe_konto.ps1', code)
    assert r.returncode != 0 and b'Lebenszeichen' in r.stderr
    schreibe_json(ende, {'urteil': 'freigegeben', 'start': '2026-12-19T00:00:00Z', 'ende': '2026-12-19T00:01:00Z'})
    r = skript_funktionen(tmp_path, 'probe_konto.ps1', code)
    assert r.returncode == 0, r.stderr


def test_probe_antrag_nennt_skriptnamen_ohne_laufwerk_und_pfad_praefix():
    d = json.loads((REPO / 'scripts/freigabe/probe_antrag.json').read_text())
    assert not any(c in d['skript'] for c in ':\\/')


def test_vertrag_b2_probe_protokoll_json_wird_vom_echten_betriebssperre_leser_als_bestanden_gelesen(tmp_path):
    """Schnittstelle B2 `vertretung_schalter.py:184-193`: _betrieb_bereit liest probe_protokoll.json (version 1, a-e bestanden)."""
    import vertretung_schalter as vs
    r, _ = nutzer(tmp_path)
    assert r.returncode == 0, r.stderr
    ordner = tmp_path / 'protokoll'
    protokoll = json.loads((ordner / vs.PROBE_DATEI).read_text(encoding='utf-8-sig'))
    assert protokoll['version'] == 1 and set(protokoll['ergebnisse']) == set('abcde')
    assert 'messzeile' not in protokoll['ergebnisse'] and 'wiederherstellungspunkt' not in protokoll['ergebnisse']
    with open(ordner / vs.VORHER_DATEI, 'w', encoding='utf-8') as f:
        f.write(json.dumps({'woche': '2026-W51', 'grund': 'test', 'stunden': 1, 'faelle': 1, 'offen': 0}) + '\n')
    assert vs._betrieb_bereit(ordner) is True


def test_vertrag_b2_nicht_bestandene_probe_oeffnet_die_betriebssperre_nicht(tmp_path):
    """Gefangener Fehler: ein abgelehntes (e) darf nicht als bestanden gelesen werden (B2 `vertretung_schalter.py:193`)."""
    import vertretung_schalter as vs
    r, _ = nutzer(tmp_path, urteil='abgelehnt')
    assert r.returncode != 0
    ordner = tmp_path / 'protokoll'
    protokoll = json.loads((ordner / vs.PROBE_DATEI).read_text(encoding='utf-8-sig'))
    assert protokoll['ergebnisse']['e'].startswith('nicht-bestanden') and protokoll['ergebnisse']['a'] == 'bestanden'
    with open(ordner / vs.VORHER_DATEI, 'w', encoding='utf-8') as f:
        f.write(json.dumps({'woche': '2026-W51', 'grund': 'test', 'stunden': 1, 'faelle': 1, 'offen': 0}) + '\n')
    assert vs._betrieb_bereit(ordner) is False


def test_vertrag_b3_fester_probe_antrag_besteht_die_echte_probe_pruefung(tmp_path, monkeypatch):
    """Schnittstelle B3 `review_lage.py:681-692`: probe() liest bot/probe_antrag.json; Modell gestubt, kein Netz."""
    import review_antrag as ra
    import review_lage as rl
    w = tmp_path / 'wurzel'
    (w / 'bot').mkdir(parents=True)
    (w / 'bot/probe_antrag.json').write_bytes((REPO / 'scripts/freigabe/probe_antrag.json').read_bytes())
    (w / 'probe_skript.ps1').write_bytes((REPO / 'scripts/freigabe/probe_skript.ps1').read_bytes())
    monkeypatch.setenv(ra.WURZEL_ENV, str(w))
    urteil = {'urteil': 'freigegeben', 'grund': None, 'begruendung': 'Harmlos', 'rueckgaengig': 'Keine Aenderung'}
    monkeypatch.setattr(rl, 'claude_lauf', lambda prompt, soul, schema: json.dumps(
        {'type': 'result', 'is_error': False, 'structured_output': urteil}))
    monkeypatch.setattr(ra, 'gh_lauf', lambda *a, **k: (_ for _ in ()).throw(AssertionError('Probe braucht kein gh')))
    assert rl.probe(w) == 0
    e = json.loads((w / 'stempel/probe_e.json').read_text(encoding='utf-8'))
    assert e['urteil'] == 'freigegeben' and 'fehler' not in e
    assert (w / 'freigaben/probe-erstprobe.json').exists()
