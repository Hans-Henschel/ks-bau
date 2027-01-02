"""B4 E6/S5: input -> BOT DOUBLE -> actual wrapper -> result/log.
Not the real B5 E5 consumer, bot, schtasks or winget under SYSTEM.
Nearest part-1 tests begin at approval, not an input request file.
"""
import json
import os

import pytest

from _ks_freigabe_hilfe import (Welt, besitzer_sid, ID, REPO, WRAPPER, hash_von, powershell, ps,
                               junction, schreibe_json, system_doppel, umgebung, winget_doppel)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Die Kette Antrag, Freigabe, Wrapper und Protokoll braucht einen echten PowerShell-Prozess.',
    zustaendig='Ticket #4982')


def kette(tmp_path, klasse='sonst', skript=None):
    w = Welt(tmp_path)
    eingang = w.wurzel / 'eingang' / ID
    eingang.mkdir(parents=True)
    (eingang / 'skript.ps1').write_text(skript or w.skript, encoding='utf-8-sig')
    schreibe_json(eingang / 'antrag.json', {'Antrag-Id': ID, 'Art': 'admin', 'Klasse': klasse,
                                         'Skript': 'skript.ps1', 'Rueckgaengig': 'Testordner verwerfen'})
    # Explicit BOT DOUBLE, not review_lage.py; B3 is not on origin/main.
    a = json.loads((eingang / 'antrag.json').read_text())
    w.freigabe(skript=(eingang / a['Skript']).read_text(encoding='utf-8-sig'),
               klasse=a['Klasse'], rueckgaengig=a['Rueckgaengig'])
    return w


# Runde 5 / E9: "Probe: ja, kein Ticket, Ziel ist das feste, harmlose probe_skript.ps1".
# Nachbar: test_probe_freigabe_laeuft_nur_ohne_probe_json_und_mit_dem_hash_des_probe_skripts
# setzt Ticket/Kommentar-Link; nur neu: fehlende bzw. leere Ticket-Metadaten.
@pytest.mark.parametrize('metadaten', ['fehlen', 'leer'])
def test_kette_probe_ohne_ticket_und_kommentar_laeuft_nur_einmal(tmp_path, metadaten):
    w = Welt(tmp_path)
    probe = REPO / 'scripts/freigabe/probe_skript.ps1'
    w.freigabe(probe.read_text(encoding='utf-8-sig'), probe=True)
    (w.ordner / 'skript.ps1').write_bytes(probe.read_bytes())
    (w.wurzel / 'probe_skript.ps1').write_bytes(probe.read_bytes())
    w.daten['sha256'] = hash_von(probe)
    if metadaten == 'fehlen':
        del w.daten['ticket']
        del w.daten['kommentar_url']
    else:
        w.daten.update(ticket=None, kommentar_url='')
    w.speichern()
    w.schalter('aus')
    r = w.lauf()
    assert r['urteil'] == 'ausgefuehrt' and r['exit'] == 0, r
    assert 'probe-ok' in r['ausgabe_ende'] and r['regel'] == 'Probe'
    assert (w.wurzel / 'probe.json').is_file() and not w.datei.exists()
    w.speichern()
    w.abgelehnt('VERBRAUCHT')


# S5 requires ticket/comment for ordinary approvals; the E9 exception is boolean only.
# Nachbar: test_freigabe_mit_fehlenden_feldern_oder_unbekannter_version_laeuft_nicht
# deckt fehlende Felder ab, nicht den Probe-Discriminator und leere Werte.
@pytest.mark.parametrize('probe', [False, 'true', 1])
def test_kette_ticketlose_freigabe_ohne_boolesche_probe_bleibt_abgelehnt(tmp_path, probe):
    w = Welt(tmp_path).freigabe(probe=probe, ticket=None, kommentar_url='')
    w.abgelehnt('FORMAT')
    assert not (w.wurzel / 'probe.json').exists()


# E5b: "Muster-Pruefung des Skripttexts im Wrapper"; Sperrliste nachladen.pruefung:
# "Textpruefung auch fuer gehashte Skript-Abhaengigkeiten."
# Nachbar: test_abhaengigkeit_mit_falschem_hash_laeuft_nicht prueft nur den Hash;
# test_using_module_und_cmd_erlauben_gehashte_quellen prueft keinen Batch-Mustertext.
@pytest.mark.parametrize('endung', ['bat', 'cmd'])
@pytest.mark.parametrize('gesperrt', [True, False])
def test_kette_batch_abhaengigkeit_prueft_muster_ohne_powershell_parse(tmp_path, endung, gesperrt):
    name = 'hilfe.' + endung
    w = Welt(tmp_path)
    w.freigabe('cmd /d /c .\\' + name + '; ' + w.skript, deps={name: 'Platzhalter'})
    # Only a COMMENT contains the forbidden account command; even the old wrapper
    # cannot touch real accounts. ASCII bytes are also valid native cmd input.
    text = ('rem net user\r\n' if gesperrt else '@echo off\r\n') + 'echo batch-ok\r\n'
    (w.ordner / name).write_bytes(text.encode('ascii'))
    w.daten['abhaengigkeiten'][0]['sha256'] = hash_von(w.ordner / name)
    w.speichern()
    if gesperrt:
        r = w.abgelehnt('KONTEN')
        assert r['exit'] is None and 'KONTEN' in w.log()
        assert not w.datei.exists()
    else:
        r = w.erlaubt()
        assert r['exit'] == 0 and 'batch-ok' in r['ausgabe_ende'], r


def test_kette_antrag_freigabe_wrapper_protokoll_durch_die_test_wurzel(tmp_path):
    w = kette(tmp_path)
    r = w.erlaubt()
    assert r['hash'] == w.daten['sha256'] and ID in w.log()


def test_kette_paket_aufruf_mit_gestubbtem_winget_schreibt_hash_und_rueckgaengig_ins_protokoll(tmp_path):
    w = kette(tmp_path, 'paket', 'winget install --id Test.Harmlos --exact')
    env, log = winget_doppel(tmp_path)
    r = w.lauf(system_element=system_doppel(tmp_path), env=env)
    assert r['urteil'] == 'ausgefuehrt' and r['exit'] == 0, r
    assert 'install --id Test.Harmlos --exact' in log.read_text()
    assert r['hash'] == w.daten['sha256'] and r['hash'] in w.log()
    assert w.daten['rueckgaengig'] in w.log()


def test_kette_gesperrter_antrag_laeuft_nicht_und_protokoll_nennt_die_regel(tmp_path):
    w = kette(tmp_path, 'loeschen')
    w.abgelehnt('KLASSE')
    assert 'KLASSE' in w.log()


def test_kette_zweiter_start_derselben_freigabe_laeuft_nicht(tmp_path):
    w = kette(tmp_path)
    w.erlaubt()
    # Preserve the first effect and check no second line, rather than delete it.
    vor = w.marker.stat().st_mtime_ns
    w.speichern()
    r = w.lauf()
    assert r['urteil'] == 'abgelehnt' and r['regel'] == 'VERBRAUCHT'
    assert w.marker.stat().st_mtime_ns == vor


def test_kette_system_antrag_mit_punkt_testdoppel_schreibt_den_punkt_ins_ausgang(tmp_path):
    w = kette(tmp_path, 'system')
    r = w.lauf(system_element=system_doppel(tmp_path))
    assert r['urteil'] == 'ausgefuehrt' and r['punkt'].startswith('angelegt '), r
    assert r['punkt'] in w.log()


# Runde 4: naechster Test test_kette_antrag_freigabe_wrapper_protokoll_durch_die_test_wurzel
# prueft weder native Kommandonamen noch modulqualifizierte Cmdlets.
# E5: "Damit bleibt jede Wirkung ausserhalb der Sperrliste erreichbar."
@pytest.mark.parametrize('befehl', [
    'where.exe cmd.exe | Out-Null',
    'Microsoft.PowerShell.Management\\Get-ChildItem . | Out-Null',
    'Start-Process where.exe -ArgumentList cmd.exe -Wait -NoNewWindow',
    'Microsoft.PowerShell.Management\\Start-Process where.exe -ArgumentList cmd.exe -Wait -NoNewWindow',
])
def test_kette_windows_kommandonamen_und_modulqualifizierte_cmdlets_sind_erlaubt(tmp_path, befehl):
    w = Welt(tmp_path)
    w.freigabe(befehl + '; ' + w.skript)
    r = w.erlaubt()
    assert r['exit'] == 0, r


# E5 / Beispiel 6: "eine ausfuehrbare Quelle von anderswo ... wird abgelehnt".
# Naechster Test test_kette_gesperrter_antrag_laeuft_nicht_und_protokoll_nennt_die_regel
# prueft die Klasse, nicht PATH-Aufloesung oder qualifizierte Loader.
@pytest.mark.parametrize('form', ['path-name', 'qualifizierter-loader'])
def test_kette_namensaufloesung_erlaubt_keine_fremde_ausfuehrbare_quelle(tmp_path, form):
    fremd = tmp_path / 'fremd'
    fremd.mkdir()
    exe = fremd / 'nur-test.exe'
    exe.write_bytes(b'Kein Programm; darf nie gestartet werden')
    env = umgebung()
    env['PATH'] = str(fremd) + os.pathsep + env['PATH']
    w = Welt(tmp_path)
    code = ('nur-test.exe' if form == 'path-name' else
            r'Microsoft.PowerShell.Management\Start-Process -FilePath ' + ps(exe))
    w.freigabe(code + '; ' + w.skript)
    w.abgelehnt('QUELLE', env=env)


# Naechster Test test_endgueltig_abgelehnte_freigabe_wird_verbraucht_zeitweilig_abgelehnte_bleibt_liegen
# prueft SCHALTER, nicht einen echten Sharing-Fehler am Quellhandle.
# F4: "zeitweilige Ablehnung ... laesst sie liegen"; Runde-4-Einwand LESEN.
@pytest.mark.parametrize('teil', ['freigabe', 'skript'])
def test_kette_voruebergehend_gesperrte_quelle_bleibt_liegen_und_laeuft_nach_freigabe(tmp_path, teil):
    w = Welt(tmp_path).freigabe()
    quelle = w.datei if teil == 'freigabe' else w.ordner / 'skript.ps1'
    owner = besitzer_sid(w.datei)
    code = ('$h = [IO.File]::Open(' + ps(quelle) +
            ', [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None); '
            'try { & ' + ps(WRAPPER) + ' -Wurzel ' + ps(w.wurzel) +
            ' -ErwarteterBesitzer ' + ps(owner) + ' } finally { $h.Dispose() }')
    lauf = powershell(['-Command', code])
    assert lauf.returncode == 0, lauf.stderr
    r = json.loads((w.wurzel / 'ausgang' / (ID + '.json')).read_text(encoding='utf-8-sig'))
    assert r['urteil'] == 'abgelehnt' and r['regel'] == 'LESEN', r
    assert not w.marker.exists()
    assert w.datei.exists()
    assert not (w.wurzel / 'verbraucht' / (ID + '.json')).exists()
    w.erlaubt()


# Audit 8a9729c70408 cr-1: Ohne BACKUP_SEMANTICS scheitert schon das Oeffnen eines Ordners an der Dateistelle;
# das darf kein voruebergehendes LESEN sein. Nachbar: test_kette_voruebergehend_gesperrte_quelle_* (echte Sperre).
@pytest.mark.parametrize('art, regel', [('ordner', 'FORMAT'), ('junction', 'REPARSE')])
def test_kette_ordner_oder_verknuepfung_statt_datei_ist_endgueltig(tmp_path, art, regel):
    w = Welt(tmp_path).freigabe()
    stelle = w.ordner / 'skript.ps1'
    stelle.unlink()
    if art == 'ordner':
        stelle.mkdir()
    else:
        ziel = tmp_path / 'ziel'
        ziel.mkdir()
        junction(stelle, ziel)
    w.abgelehnt(regel)
    assert (w.wurzel / 'verbraucht' / (ID + '.json')).is_file() and not w.datei.exists()


# Beispiel 9: „das Skript findet `winget`.“ Der Ordner liegt nicht im PATH des Wrappers.
def test_kette_paket_skript_findet_winget_im_geprueften_ordner(tmp_path):
    w = kette(tmp_path, 'paket', 'winget install --id Test.Harmlos --exact')
    _, log = winget_doppel(tmp_path)  # legt bin\winget.cmd an, die Umgebung bleibt ungenutzt
    env = umgebung()  # nur Windows im PATH: nie das echte winget, auch nicht auf altem Stand
    env['PATH'] = os.path.join(env['SYSTEMROOT'], 'System32')
    r = w.lauf(system_element=system_doppel(tmp_path), env=env)
    assert r['urteil'] == 'ausgefuehrt' and r['exit'] == 0, r
    assert 'install --id Test.Harmlos --exact' in log.read_text()
    assert (w.wurzel / 'arbeit' / ID / 'vorher/winget.txt').read_text() == str(tmp_path / 'bin')
    assert (tmp_path / 'winget-suchen.txt').read_text().split() == ['gesucht']


# R3, Plan „Test:“: „PATH nur bei paket veraendert“.
@pytest.mark.parametrize('klasse', ['paket', 'sonst'])
def test_kette_path_bekommt_den_winget_ordner_nur_bei_paket(tmp_path, klasse):
    marker = tmp_path / 'pfad.txt'
    w = kette(tmp_path, klasse, "Set-Content -LiteralPath " + ps(marker) + " -Value $env:PATH.Split(';')[0]")
    r = w.lauf(system_element=system_doppel(tmp_path))
    assert r['urteil'] == 'ausgefuehrt' and r['exit'] == 0, r
    erster = marker.read_text(encoding='utf-8-sig').strip()
    assert (erster == str(tmp_path / 'bin')) is (klasse == 'paket'), erster


# Beispiel 11: „dann läuft nichts, das Protokoll nennt den Grund „SICHERUNG“, und der Antrag bleibt
# für später liegen.“
@pytest.mark.parametrize('lage', ['ohne-doppel', 'falscher-besitzer'])
def test_kette_paket_ohne_winget_bleibt_liegen(tmp_path, lage):
    w = kette(tmp_path, 'paket')
    element = None
    if lage == 'falscher-besitzer':
        element = system_doppel(tmp_path)
        with element.open('a', encoding='ascii') as f:
            f.write("function Get-WingetOrdner { throw 'SICHERUNG: winget nicht belegt' }\n")
    else:
        element = tmp_path / 'leer.ps1'
        element.write_text('function Save-Vorher($klasse, $ziel) { return $ziel }', encoding='ascii')
    w.abgelehnt('SICHERUNG', system_element=element)
    assert w.datei.exists() and not (w.wurzel / 'verbraucht' / (ID + '.json')).exists()
    assert 'SICHERUNG' in w.log()


# Nachtest 2027-01-02: der echte Wrapper verschiebt die Freigabe nach verbraucht\\; der Bot darf sie nicht neu erteilen.
@pytest.mark.parametrize('ausgang', ['ausgefuehrt', 'abgelehnt'])
def test_kette_bot_wrapper_bot_entscheidet_verbrauchte_freigabe_nicht_neu(tmp_path, monkeypatch, ausgang):
    import review_antrag as ra
    import review_lage as rl
    from _review_stubs import FakeGh, Prozesse, admin_antrag, cswap_stub, frei, modell_stub

    w = Welt(tmp_path)
    (w.wurzel / 'bot').mkdir()
    (w.wurzel / 'bot' / 'ks-review.SOUL.md').write_text('# Rolle (Test)\n', encoding='utf-8')
    monkeypatch.setenv(ra.WURZEL_ENV, str(w.wurzel))
    gh = FakeGh()
    monkeypatch.setattr(ra, 'gh_lauf', gh)
    bot = type('Bot', (), {'modell': []})()
    cswap_stub(monkeypatch, bot)
    modell_stub(monkeypatch, bot, frei())
    gh.antrag(4982, admin_antrag(w.wurzel, ID, klasse='sonst', skript=w.skript.encode('utf-8-sig')))
    assert rl.arbeiter(w.wurzel) == 0
    assert (w.wurzel / 'freigaben' / (ID + '.json')).is_file()
    if ausgang == 'abgelehnt':  # endgültig: die freigegebene Kopie passt nicht mehr zum Prüfwert
        (w.wurzel / 'freigaben' / ID / 'skript.ps1').write_text('Write-Output 1', encoding='utf-8-sig')
    assert w.lauf()['urteil'] == ausgang
    assert (w.wurzel / 'verbraucht' / (ID + '.json')).is_file()
    prozesse = Prozesse(monkeypatch)
    assert rl.tor(w.wurzel)[0] == 0 and prozesse.gestartet == []
    assert rl.arbeiter(w.wurzel) == 0
    assert len(bot.modell) == 1 and len(gh.entscheide(4982)) == 1
