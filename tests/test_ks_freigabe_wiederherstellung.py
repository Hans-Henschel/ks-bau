"""E6/F5/F16: real wrapper decisions, OS access replaced only at SystemElement.
Catches uncovered execution, a second point inside 24h and missing backup.
Does not prove Checkpoint-Computer, registry status or backups under SYSTEM.
"""
import json
import pytest

from _ks_freigabe_hilfe import Welt, system_doppel

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Die Wiederherstellungspunkt-Logik laeuft ueber echte PowerShell-Aufrufe mit Systemdoppel.',
    zustaendig='Ticket #4982')


def test_klasse_system_ohne_vorhandenen_punkt_legt_einen_an_und_schreibt_die_messzeile(tmp_path):
    w = Welt(tmp_path).freigabe(klasse='system')
    r = w.lauf(system_element=system_doppel(tmp_path))
    assert w.marker.exists() and r['punkt'].startswith('angelegt '), r
    # JSONL escapes > as \\u003e in PS5.1; assert decoded field, not formatting.
    zeilen = [json.loads(line) for line in w.log().splitlines()]
    messung = next(line['messzeile'] for line in zeilen if 'messzeile' in line)
    assert all(x in messung for x in ('Messung Punkt:', 'Computerschutz=an', 'Dauer=', 'Platz=100->100', 'Zeit='))


def test_klasse_dienst_wird_wie_system_behandelt(tmp_path):
    w = Welt(tmp_path).freigabe(klasse='dienst')
    assert w.lauf(system_element=system_doppel(tmp_path))['punkt'].startswith('angelegt ')


def test_klassen_paket_firewall_aufgabe_sonst_legen_keinen_punkt_an_und_nennen_den_rueckgaengig_weg(tmp_path):
    for klasse in ('paket', 'firewall', 'aufgabe', 'sonst'):
        p = tmp_path / klasse
        p.mkdir()
        w = Welt(p).freigabe(klasse=klasse)
        r = w.lauf(system_element=system_doppel(p))
        assert r['punkt'] == f'keiner (Klasse {klasse})'
        assert not (p / 'system-aufrufe.txt').exists()
        assert w.daten['rueckgaengig'] in w.log()
        if klasse != 'sonst':
            vorher = w.wurzel / 'arbeit/4982-test/vorher'
            assert (vorher / 'zustand.txt').read_text() == klasse
            assert 'vorher' in w.log()


def test_computerschutz_aus_oder_anlegen_scheitert_fuehrt_system_nicht_aus_und_laesst_freigabe_liegen(tmp_path):
    for schutz, fehler in [('aus', False), ('an', True)]:
        p = tmp_path / schutz
        p.mkdir()
        w = Welt(p).freigabe(klasse='system')
        r = w.abgelehnt(system_element=system_doppel(p, schutz=schutz, fehler=fehler))
        assert w.datei.exists() and r['punkt'].startswith('ungedeckt:'), r
        assert 'ungedeckt:' in w.log()


def test_computerschutz_unbekannt_fuehrt_system_nicht_aus_und_laesst_freigabe_liegen(tmp_path):
    # Verify RED without a new parameter: old wrapper executes system unprotected.
    w = Welt(tmp_path).freigabe(klasse='system')
    r = w.lauf()
    assert not w.marker.exists(), 'Systemeingriff ohne belegte Punkt-Deckung ausgefuehrt'
    assert r['punkt'] == 'ungedeckt: Computerschutz unbekannt'
    assert w.datei.exists() and 'Computerschutz unbekannt' in w.log()


def test_system_element_wird_bei_der_echten_wurzel_verweigert(tmp_path):
    from _ks_freigabe_hilfe import skript_lauf
    r = skript_lauf('ks_freigabe_wrapper.ps1', '-SystemElement', system_doppel(tmp_path))
    assert r.returncode == 2
    assert b'Testparameter an echter Wurzel abgelehnt' in r.stdout
