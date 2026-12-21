"""S5/F2/F4/F17: echte Prozess- und Dateiergebnisse statt Ausdruckstests."""
import json
from pathlib import Path

import pytest

from _ks_freigabe_hilfe import ID, WRAPPER, Welt, hash_von, powershell, ps, schreibe_json

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='S5 prueft echten PowerShell-Prozess, Kopie, Ergebnis und Schalter am Testordner.',
    zustaendig='Ticket #4982')


def test_schalter_aus_fehlend_oder_unlesbar_fuehrt_nichts_aus(tmp_path):
    for i, text in enumerate(('aus', None, '{kaputt', '{"version":1,"verlauf":[]}')):
        w = Welt(tmp_path / str(i)).freigabe()
        p = w.wurzel / 'vertretung.json'
        if text == 'aus':
            w.schalter('aus')
        elif text is None:
            p.rename(w.wurzel / 'weg.json')
        else:
            p.write_text(text, encoding='utf-8')
        w.abgelehnt('SCHALTER')
        assert w.datei.exists()


def test_schalter_an_fuehrt_harmloses_skript_aus_und_aendert_datei_ausserhalb_der_sperrliste(tmp_path):
    Welt(tmp_path).freigabe().erlaubt()


def test_ausgefuehrt_wird_die_kopie_im_arbeitsordner_nicht_das_original(tmp_path):
    w = Welt(tmp_path)
    ort = tmp_path / 'ausfuehrungsort.txt'
    w.freigabe('Set-Content -LiteralPath ' + ps(ort) + ' -Value $PSCommandPath; ' + w.skript)
    w.erlaubt()
    assert Path(ort.read_text(encoding='utf-8-sig').strip()) == w.wurzel / 'arbeit' / ID / 'skript.ps1'


def test_freigabe_liegt_beim_start_des_skripts_schon_in_verbraucht(tmp_path):
    w = Welt(tmp_path)
    # Kein eigener Dienstpfad im Skript: Test beobachtet ueber den Arbeitsordner.
    w.freigabe("$root = Split-Path (Split-Path $PSScriptRoot); "
               "$name = Split-Path $PSScriptRoot -Leaf; "
               "if (-not [IO.File]::Exists((Join-Path $root ('verbraucht/' + $name + '.json')))) {exit 9}; " + w.skript)
    w.erlaubt()


def test_abhaengigkeit_mit_falschem_hash_laeuft_nicht(tmp_path):
    w = Welt(tmp_path).freigabe(deps={'hilfe.ps1': 'Write-Output vorher'})
    (w.ordner / 'hilfe.ps1').write_text('Write-Output nachher', encoding='utf-8-sig')
    w.abgelehnt('HASH')


def test_protokoll_und_ausgang_tragen_hash_begruendung_ausgabe_und_exit(tmp_path):
    w = Welt(tmp_path)
    w.freigabe(w.skript + '; 1..25 | ForEach-Object {Write-Output "zeile-$_"}; exit 7')
    r = w.erlaubt()
    # Teil-2-Vertrag punkt, Bau-Auftrag Teil 2 E5
    assert r['exit'] == 7 and r['hash'] == w.daten['sha256'] and r['punkt'] == 'keiner (Klasse sonst)'
    assert len(r['ausgabe_ende']) == 20 and r['ausgabe_ende'][-1] == 'zeile-25'
    log = w.log()
    for text in ('harmloser Test', w.daten['sha256'], 'zeile-1', 'zeile-25', '"exit":7', 'skript.ps1'):
        assert text in log
    w2 = Welt(tmp_path / 'stderr')
    w2.freigabe(w2.skript + "; [Console]::Error.WriteLine('erfundene-fehlermeldung'); exit 8")
    r2 = w2.erlaubt()
    assert r2['exit'] == 8
    assert 'erfundene-fehlermeldung' in r2['ausgabe_ende']
    assert 'erfundene-fehlermeldung' in w2.log()


def test_probe_freigabe_laeuft_nur_ohne_probe_json_und_mit_dem_hash_des_probe_skripts(tmp_path):
    for i, (stand, marker, gleich, probe) in enumerate((('aus', False, True, True),
              ('aus', True, True, True), ('aus', False, False, True),
              ('aus', False, True, False), ('an', True, True, True))):
        w = Welt(tmp_path / str(i)).freigabe(probe=probe)
        w.schalter(stand)
        (w.wurzel / 'probe_skript.ps1').write_bytes((w.ordner / 'skript.ps1').read_bytes() if gleich else b'anders')
        if marker:
            schreibe_json(w.wurzel / 'probe.json', {'hash': 'vorher'})
        if probe and gleich and not marker:
            w.erlaubt()
            assert 'Probe' in w.log()
            assert json.loads((w.wurzel / 'probe.json').read_text(encoding='utf-8-sig'))['hash'] == w.daten['sha256']
        else:
            w.abgelehnt()


def test_testparameter_bei_der_echten_wurzel_werden_abgelehnt(tmp_path):
    # ProgramData ist ausschliesslich die abzuweisende Konstante; kein Schreibzugriff.
    assert WRAPPER.is_file()
    lauf = powershell(['-File', str(WRAPPER), '-Wurzel', r'C:\ProgramData\KS-Freigabe\.',
                       '-ErwarteterBesitzer', 'S-1-5-18'])
    assert lauf.returncode != 0
    assert b'Testparameter an echter Wurzel abgelehnt' in lauf.stdout + lauf.stderr


def test_freigabe_mit_fehlenden_feldern_oder_unbekannter_version_laeuft_nicht(tmp_path):
    for i, feld in enumerate(('version', 'ticket', 'klasse', 'ordner', 'sha256', 'abhaengigkeiten',
                              'begruendung', 'rueckgaengig', 'zeit', 'kommentar_url')):
        w = Welt(tmp_path / str(i)).freigabe()
        del w.daten[feld]
        w.speichern()
        w.abgelehnt('FORMAT')
    w = Welt(tmp_path / 'version').freigabe(version=2)
    w.abgelehnt('FORMAT')


def test_antrag_id_mit_pfad_zeichen_oder_falscher_form_wird_abgelehnt(tmp_path):
    for i, wert in enumerate(('../fremd', 'x/y', 'x\\y', 'C:x', 'X', 'x.y', '')):
        w = Welt(tmp_path / str(i)).freigabe(antrag_id=wert)
        w.abgelehnt('FORMAT')
        assert not (tmp_path / 'fremd').exists()


def test_abhaengigkeit_mit_pfad_im_dateinamen_wird_abgelehnt(tmp_path):
    for i, name in enumerate(('../x.ps1', 'x/y.ps1', 'x\\y.ps1', 'x:strom', '..', 'skript.ps1')):
        w = Welt(tmp_path / str(i)).freigabe()
        w.daten['abhaengigkeiten'] = [{'datei': name, 'sha256': hash_von(w.ordner / 'skript.ps1')}]
        w.speichern()
        w.abgelehnt('FORMAT')


def test_endgueltig_abgelehnte_freigabe_wird_verbraucht_zeitweilig_abgelehnte_bleibt_liegen(tmp_path):
    w = Welt(tmp_path / 'endgueltig').freigabe(klasse='loeschen')
    w.abgelehnt('KLASSE')
    assert not w.datei.exists()
    assert (w.wurzel / 'verbraucht' / (ID + '.json')).exists()
    assert (w.wurzel / 'verbraucht' / (ID + '.ergebnis.json')).exists()
    w = Welt(tmp_path / 'zeitweilig').freigabe()
    w.schalter('aus')
    w.abgelehnt('SCHALTER')
    assert w.datei.exists()
    w.schalter('an')
    w.erlaubt()


def test_nicht_aufloesbarer_erwarteter_besitzer_wird_mit_eigener_regel_abgelehnt(tmp_path):
    # Rueckverfolgung: CI-Lauf 50485658836 PRUEFFEHLER (Runner-Konto: USERDOMAIN\USERNAME nicht aufloesbar).
    # Gefangener Fehler: Namens-Aufloesung warf eine Fremd-Ausnahme und wurde als PRUEFFEHLER verbucht.
    Welt(tmp_path).freigabe().abgelehnt('BESITZER', besitzer='KS-GIBT-ES-NICHT\niemand')
