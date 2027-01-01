"""S5/F2/F4/F17: echte Prozess- und Dateiergebnisse statt Ausdruckstests."""
import hashlib
import json
import os
from pathlib import Path
import re

import pytest

from _ks_freigabe_hilfe import (ID, WRAPPER, Welt, besitzer_sid, hash_von, junction, powershell, ps,
                               schreibe_json, skript_funktionen)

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


# R3, Plan „Test:“: reine Auswahl-Funktion mit Ordnernamen als Eingabe.
def test_winget_auswahl_nimmt_nur_die_hoechste_version_des_echten_herausgebers(tmp_path):
    echt = 'Microsoft.DesktopAppInstaller_%s_x64__8wekyb3d8bbwe'
    namen = [echt % '1.9.0.0', echt % '1.30.0.0',
             'Microsoft.DesktopAppInstaller_9.0.0.0_x64__abcdefghjkmnp',
             'Microsoft.DesktopAppInstaller_9.0.0.0_arm64__8wekyb3d8bbwe',
             (echt % '9.0.0.0') + '.alt', 'X' + (echt % '9.0.0.0'),
             'Microsoft.DesktopAppInstallerPreview_9.0.0.0_x64__8wekyb3d8bbwe']
    code = ('Select-WingetOrdner @(' + ','.join(map(ps, namen)) + ')\n'
            "if ($null -eq (Select-WingetOrdner @())) { 'leer' }")
    r = skript_funktionen(tmp_path, 'ks_freigabe_wrapper.ps1', code)
    assert r.returncode == 0, r.stderr
    assert r.stdout.decode().split() == [echt % '1.30.0.0', 'leer']


WINGET = 'Microsoft.DesktopAppInstaller_1.2.3.4_x64__8wekyb3d8bbwe'


# R3, Plan „Test:“: „falscher Besitzer und Verknuepfung abgelehnt“.
@pytest.mark.parametrize('lage', ['gut', 'besitzer', 'ordner-verknuepfung', 'hardlink', 'fehlt', 'kein-ordner'])
def test_winget_ordner_wird_nur_mit_belegter_herkunft_genommen(tmp_path, lage):
    basis = tmp_path / 'apps'
    ordner = basis / WINGET
    if lage == 'kein-ordner':
        basis.mkdir()
    elif lage == 'ordner-verknuepfung':
        basis.mkdir()
        (tmp_path / 'ziel').mkdir()
        (tmp_path / 'ziel/winget.exe').write_bytes(b'kein Programm')
        junction(ordner, tmp_path / 'ziel')
    else:
        ordner.mkdir(parents=True)
        if lage != 'fehlt':
            (ordner / 'winget.exe').write_bytes(b'kein Programm')
        if lage == 'hardlink':
            os.link(ordner / 'winget.exe', tmp_path / 'zweiter.exe')
    owner = 'S-1-5-19' if lage == 'besitzer' else besitzer_sid(basis)
    code = ('try { Get-WingetOrdner -Basis ' + ps(basis) + ' -Besitzer ' + ps(owner) +
            ' } catch { $_.Exception.Message }')
    r = skript_funktionen(tmp_path, 'ks_freigabe_wrapper.ps1', code)
    assert r.returncode == 0, r.stderr
    text = r.stdout.decode(errors='replace').strip()
    if lage == 'gut':
        assert text == str(ordner)
    else:
        assert text.startswith('SICHERUNG:'), text


# R3: ohne Test-Naht gilt der echte Ort und der Besitzer SYSTEM.
def test_winget_vorgaben_sind_windowsapps_und_system():
    text = WRAPPER.read_text(encoding='ascii')
    assert re.search(r"function Get-WingetOrdner\(\[string\]\$Basis = 'C:\\Program Files\\WindowsApps', "
                     r"\[string\]\$Besitzer = 'S-1-5-18'\)", text)


# Beispiel 9: „dann liegt vorher eine Paketliste in der Sicherung“. Beispiel 11: „die Paketliste scheitert“.
@pytest.mark.parametrize('lage', ['gut', 'exit', 'fehlt', 'leer', 'nur-stderr'])
def test_paketliste_kommt_vom_vollen_pfad_mit_zustimmung_trotz_stderr(tmp_path, lage):
    ordner = tmp_path / 'winget ordner'
    ordner.mkdir()
    if lage != 'fehlt':
        # 'leer'/'nur-stderr': Exit 0, aber keine Liste auf stdout.
        aus = '' if lage in ('leer', 'nur-stderr') else 'System.Console.WriteLine(string.Join(" ", a)); '
        fehler = '' if lage == 'leer' else 'System.Console.Error.WriteLine("hinweis"); '
        quelle = ('class P { static int Main(string[] a) { ' + aus + fehler +
                  'return ' + ('7' if lage == 'exit' else '0') + '; } }')
        bau = powershell(['-Command', 'Add-Type -TypeDefinition ' + ps(quelle) + ' -OutputAssembly ' +
                          ps(ordner / 'winget.exe') + ' -OutputType ConsoleApplication'])
        assert bau.returncode == 0, bau.stderr
    ziel = tmp_path / 'vorher'
    # Kein echtes winget, auch nicht auf altem Stand: nur Windows im PATH.
    code = ("$env:PATH = $env:SystemRoot + '\\System32'\n"
            "try { $null = Save-Vorher 'paket' " + ps(ziel) + ' ' + ps(ordner) +
            "; 'ok' } catch { $_.Exception.Message }")
    r = skript_funktionen(tmp_path, 'ks_freigabe_wrapper.ps1', code)
    assert r.returncode == 0, r.stderr
    text = r.stdout.decode(errors='replace').strip()
    liste_datei = ziel / 'paketliste.txt'
    if lage == 'gut':
        assert text == 'ok', text
        inhalt = liste_datei.read_text(encoding='utf-8-sig')
        assert 'list --accept-source-agreements --disable-interactivity' in inhalt and 'hinweis' in inhalt
    else:
        assert text.startswith('SICHERUNG:'), text
        assert not liste_datei.exists()


# R3, Plan „Test:“: „Textvergleich von Check-Source vorher/nachher“ (Stand 9c7861e5be).
def test_check_source_ist_zeichen_fuer_zeichen_unveraendert():
    text = WRAPPER.read_text(encoding='ascii').replace('\r\n', '\n')
    block = text[text.index('function Check-Source('):text.index('function Source-Value(')]
    assert hashlib.sha256(block.encode()).hexdigest() == '2fd8b96b1b5d062f103e0ad3bdba1051025d133bdbb72fa1915fd65a7c9faaf9'
