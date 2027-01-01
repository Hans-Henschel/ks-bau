"""S5/E9/F7/F14: installation in tmp only, ACL checker with constructed lists.
No account/task/ACL writes, even on an elevated runner. Does not prove B5 effects.
Nearest part-1 tests only cover wrapper input provenance, not installer contracts.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
import pytest
from scripts.start_hilfe import verborgen_kwargs
from _ks_freigabe_hilfe import (REPO, besitzer_sid, ps, quell_doppel, skript_funktionen,
                               skript_lauf, hash_von)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Die Einrichtung wird mit einem echten PowerShell-Prozess gegen Testordner und ACL-Doppel geprueft.',
    zustaendig='Ticket #4982')


@pytest.fixture
def quelle(tmp_path):
    quelle = quell_doppel(tmp_path)
    shutil.copyfile(REPO / 'scripts/absender_vormerkung.py', quelle / 'scripts/absender_vormerkung.py')
    return quelle


def element(tmp_path, admin=True, schutz='unbekannt'):
    p = tmp_path / 'pruefung.ps1'
    p.write_text('function Test-IstAdministrator { return $' + str(admin).lower() + ' }\n'
                 'function Get-Computerschutz { return ' + ps(schutz) + ' }', encoding='ascii')
    return p


def installieren(tmp_path, quelle, trocken=False, admin=True, *extra):
    return skript_lauf('einrichten_freigabe.ps1', '-Wurzel', tmp_path / 'ziel', '-Quelle', quelle,
                      '-PruefElement', element(tmp_path, admin), *(['-Trockenlauf'] if trocken else []), *extra)


# Naechster: test_installiert_wrapper_sperrliste_schreibskript_probe_skript_und_antrag_mit_gleichen_bytes
# gibt -Quelle vor und prueft keine abweichende Rollen-Kopie. Plan U1 Beispiel 3:
# „benutzt jedes der vier die Fassung aus der Werkstatt“.
# Naechster: test_ohne_quelle_kommt_die_rolle_vom_auftragsort prueft Schalter aus.
# Plan U6, Testliste | „je übriger Leser ein Fall in seiner vorhandenen Testdatei“.
def test_text_ort_rolle_aus_werkzeug(tmp_path, monkeypatch):
    from test_worker_werte import text_orte
    from test_worker_werte_beispiele import _einrichtung
    w = text_orte(tmp_path, monkeypatch)
    # _einrichtung kopiert das echte Python/PS-Paar nach quelle: dies ist dessen Code-Ort.
    # Erwartung NEBEN wird nur bei wirksamer Ortswahl statt WERKSTATT geliefert.
    assert _einrichtung(w, tmp_path) == 'Rolle NEBEN'


# Nachbesserung 3/5: der normale Rollen-Orts-Test prueft weder Ticket-Sperre noch Ausgabe beim Schreiben.
# V1: PowerShell/Python-Prozessgrenze ist hier Gegenstand der Pruefung.
def test_text_ort_ticket_rolle_nur_anzeigen(tmp_path, monkeypatch):
    import os
    from test_worker_werte import text_orte
    from test_worker_werte_beispiele import _einrichtung
    from _ks_freigabe_hilfe import powershell
    w = text_orte(tmp_path, monkeypatch)
    assert _einrichtung(w, tmp_path) == 'Rolle NEBEN'
    monkeypatch.setenv('PYTHONPATH', os.pathsep.join((str(REPO / 'scripts'), str(REPO))))
    neben = tmp_path / 'quelle'
    normal = powershell(['-File', str(neben / 'scripts/freigabe/einrichten_freigabe.ps1'),
                         '-Wurzel', str(tmp_path / 'normal-ziel'),
                         '-PruefElement', str(tmp_path / 'pruefung.ps1'), '-Python', sys.executable])
    assert normal.returncode == 0, normal.stderr
    assert ('Text-Ort: ' + str(neben)) in normal.stdout.decode(errors='replace')
    ticket = tmp_path / 'ks-bau/7'
    ticket.parent.mkdir()
    shutil.move(str(tmp_path / 'quelle'), ticket)
    monkeypatch.setenv('PYTHONPATH', os.pathsep.join((str(REPO / 'scripts'), str(REPO))))
    ziel = tmp_path / 'ticket-ziel'
    args = ['-File', str(ticket / 'scripts/freigabe/einrichten_freigabe.ps1'),
            '-Wurzel', str(ziel), '-PruefElement', str(tmp_path / 'pruefung.ps1'),
            '-Python', sys.executable]
    r = powershell([*args, '-Trockenlauf'])
    assert r.returncode == 0, r.stderr
    assert str(ticket) in r.stdout.decode(errors='replace')
    assert not ziel.exists()
    r = powershell(args)
    assert r.returncode != 0, r.stdout
    assert b'Ticket-Ordner' in r.stderr
    assert not ziel.exists()


def test_ohne_quelle_kommt_die_rolle_vom_auftragsort(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from test_worker_werte_beispiele import _einrichtung
    werkstatt = tmp_path / 'werkstatt'
    monkeypatch.delenv('KS_AUFTRAG_ORT', raising=False)
    monkeypatch.setenv('REPO_ROOT', str(werkstatt))
    assert _einrichtung(SimpleNamespace(werkstatt=werkstatt), tmp_path) == 'WERKSTATT'
    from _ks_freigabe_hilfe import powershell
    # Wie im Beispiel: die isolierte Programm-Kopie importiert gemeinsame
    # Python-Abhaengigkeiten aus dem Test-Code-Repo, nie aus der Werkstatt.
    import os
    monkeypatch.setenv('PYTHONPATH', os.pathsep.join((str(REPO / 'scripts'), str(REPO))))
    neben = tmp_path / 'quelle'
    ziel = tmp_path / 'test-wurzel'
    # Beispiel 3 prueft nur die Rolle. Skripte muessen neben dem Programm
    # bleiben, obwohl es in der Werkstatt gar keine Skripte gibt.
    for rel, target in (('scripts/review_lage.py', 'bot/review_lage.py'),
                        ('scripts/review_antrag.py', 'bot/review_antrag.py'),
                        ('scripts/freigabe/ks_freigabe_wrapper.ps1', 'ks_freigabe_wrapper.ps1')):
        assert (ziel / target).read_bytes() == (neben / rel).read_bytes()
        assert not (werkstatt / rel).exists()
    args = ['-File', str(neben / 'scripts/freigabe/einrichten_freigabe.ps1'),
            '-Wurzel', str(tmp_path / 'trocken'), '-PruefElement', str(tmp_path / 'pruefung.ps1'),
            '-Python', sys.executable, '-Trockenlauf']
    rolle = 'docs/worker/bots/ks-review.SOUL.md'
    for extra, rollenort in (([], werkstatt), (['-Quelle', str(neben)], neben)):
        r = powershell([*args, *extra])
        assert r.returncode == 0, r.stderr
        assert str(rollenort / rolle) in r.stdout.decode(errors='replace')
        assert not (tmp_path / 'trocken').exists()
    r = powershell([*args[:-1], '-Quelle', str(neben)])
    assert r.returncode == 0, r.stderr
    assert (tmp_path / 'trocken/bot/ks-review.SOUL.md').read_bytes() == (neben / rolle).read_bytes()


# Naechster: test_trockenlauf_aendert_nichts_und_nennt_alle_schritte: kein Wert fehlt.
# Plan U1 Leser: „Fertiger Text liegt vor der ersten Änderung vor“.
def test_fehlender_wert_bricht_vor_der_ersten_aenderung_ab(tmp_path, quelle):
    (quelle / 'docs/worker/bots/ks-review.SOUL.md').write_bytes(b'@@{UNBEKANNT}')
    for trocken in (False, True):
        r = installieren(tmp_path, quelle, trocken, True, '-Python', sys.executable)
        assert r.returncode != 0, r.stdout
        assert b'UNBEKANNT' in r.stderr
        assert not (tmp_path / 'ziel').exists()


# Naechster: test_ohne_quelle_kommt_die_rolle_vom_auftragsort nutzt absolute Wege.
# Plan Leser U1 | „mit -Quelle von dort“.
def test_relative_quelle_und_python_gelten_ab_startordner(tmp_path, quelle, monkeypatch):
    import os
    monkeypatch.chdir(tmp_path)
    # Interpreter relativ zum bewusst gesetzten Startordner, nicht zum Skript.
    python_rel = os.path.relpath(sys.executable, tmp_path)
    for quelle_arg, python_arg in (('quelle', sys.executable), (str(quelle), python_rel), ('quelle', python_rel)):
        r = installieren(tmp_path, quelle_arg, True, True, '-Python', python_arg)
        assert r.returncode == 0, (r.stdout + r.stderr).decode(errors='replace')
        plan = r.stdout.decode(errors='replace')
        bot = next(zeile for zeile in plan.splitlines() if 'KS-Review-Bot alle 15 Minuten' in zeile)
        assert str(Path(sys.executable).resolve()) in bot, bot
        assert not (tmp_path / 'ziel').exists()


# Naechster: test_relative_quelle_und_python_gelten_ab_startordner;
# der nutzt einen einzelnen Interpreter, nicht mehrere echte PATH-Treffer.
def test_mehrere_python_im_pfad_nehmen_das_erste(tmp_path, quelle):
    import os
    import venv
    from _ks_freigabe_hilfe import powershell, umgebung
    venv.EnvBuilder(with_pip=False).create(tmp_path / 'python-erster')
    erster = tmp_path / 'python-erster/Scripts/python.exe'
    env = umgebung()
    env['PATH'] = os.pathsep.join((str(erster.parent), str(Path(sys.executable).parent), env['PATH']))
    r = powershell(['-File', str(REPO / 'scripts/freigabe/einrichten_freigabe.ps1'),
                    '-Wurzel', str(tmp_path / 'ziel'), '-Quelle', str(quelle),
                    '-PruefElement', str(element(tmp_path)), '-Trockenlauf', '-Python', 'python'], env=env)
    assert r.returncode == 0, (r.stdout + r.stderr).decode(errors='replace')
    bot = next(z for z in r.stdout.decode(errors='replace').splitlines() if 'KS-Review-Bot alle 15 Minuten' in z)
    assert str(erster) in bot
    assert str(Path(sys.executable)) not in bot
    assert not (tmp_path / 'ziel').exists()


# Naechster: test_ohne_quelle_kommt_die_rolle_vom_auftragsort;
# dessen Startordner enthaelt keinen fremden Standardbibliotheks-Namen.
# V1: Echter PowerShell-/Python-Start ist hier die gepruefte Systemgrenze.
def test_startordner_liefert_keinen_fremden_python_code(tmp_path, monkeypatch):
    from _ks_freigabe_hilfe import powershell, umgebung
    monkeypatch.chdir(tmp_path)
    marker = tmp_path / 'fremd-gelaufen.txt'
    (tmp_path / 'json.py').write_text(
        'from pathlib import Path\nPath(' + repr(str(marker)) + ').write_text("fremd")\n'
        'raise RuntimeError("FREMDER-STARTORDNER")\n', encoding='utf-8')
    # Vollstaendige Skript-Abhaengigkeiten explizit wie in Beispiel 3, aber
    # eigener Werte-Index: nur so wird KS_ABLAGE_ORDNER wirklich gelesen.
    import os
    neben = quell_doppel(tmp_path)
    for datei in (REPO / 'scripts/freigabe').iterdir():
        if datei.is_file():
            shutil.copyfile(datei, neben / 'scripts/freigabe' / datei.name)
    shutil.copyfile(REPO / 'scripts/worker_werte.py', neben / 'scripts/worker_werte.py')
    shutil.copyfile(REPO / 'scripts/absender_vormerkung.py', neben / 'scripts/absender_vormerkung.py')
    (neben / 'config').mkdir(exist_ok=True)
    (neben / 'config/worker_werte.json').write_text(json.dumps({
        'version': 1, 'werte': {'PROBE_NAME': {'zweck': 'Kunstwert', 'vorgabe': None}}}), encoding='utf-8')
    ablage = tmp_path / 'ablage'
    ablage.mkdir()
    (ablage / 'worker_werte_rechner.json').write_text(json.dumps({
        'version': 1, 'werte': {'PROBE_NAME': 'Erika Beispiel'}}), encoding='utf-8')
    rolle = 'docs/worker/bots/ks-review.SOUL.md'
    for variable in ('REPO_ROOT', 'KS_AUFTRAG_ORT'):
        werkstatt = tmp_path / variable
        (werkstatt / rolle).parent.mkdir(parents=True)
        (werkstatt / rolle).write_text('Rolle @@{PROBE_NAME}', encoding='utf-8')
        env = umgebung()
        for name in ('REPO_ROOT', 'KS_AUFTRAG_ORT', 'KS_SYSTEM_ORT'):
            env.pop(name, None)
        env[variable] = str(werkstatt)
        env['KS_ABLAGE_ORDNER'] = str(ablage)
        env['PYTHONPATH'] = os.pathsep.join((str(REPO / 'scripts'), str(REPO)))
        r = powershell(['-File', str(neben / 'scripts/freigabe/einrichten_freigabe.ps1'),
                        '-Wurzel', str(tmp_path / 'ziel'), '-PruefElement', str(element(tmp_path)),
                        '-Trockenlauf', '-Python', sys.executable], env=env)
        assert not marker.exists(), (r.stdout + r.stderr).decode(errors='replace')
        assert r.returncode == 0, (r.stdout + r.stderr).decode(errors='replace')
        assert str(werkstatt / rolle) in r.stdout.decode(errors='replace')
        assert not (tmp_path / 'ziel').exists()


def acl(tmp_path, zusatz='', besitzer='S-1-5-18', bereich='freigaben'):
    writers = ['S-1-5-18', 'S-1-5-21-999'] if bereich != 'bot' else ['S-1-5-18', 'S-1-5-32-544']
    entries = ','.join("@{sid=%s;rechte='Modify';typ='Allow'}" % ps(x) for x in writers)
    code = ('Test-FreigabeAcl -Eintraege @(' + entries + zusatz + ') -Besitzer ' + ps(besitzer) +
            ' -Schreiber @(' + ','.join(map(ps, writers)) + ') -Bereich ' + ps(bereich))
    return skript_funktionen(tmp_path, 'einrichten_freigabe.ps1', code)


# Runde 4 / F2: "Bei der echten Wurzel verweigert ... jeden Test-Parameter".
# Naechster Test: test_testparameter_bei_der_echten_wurzel_werden_abgelehnt
# deckt nur den Wrapper ab, nicht die drei PruefElement-Einstiege.
@pytest.mark.parametrize('name', ['einrichten_freigabe.ps1', 'probe_konto.ps1', 'probe_nutzer.ps1'])
def test_pruefelement_an_echter_wurzel_vor_jedem_zugriff_abgelehnt(tmp_path, name):
    marker = tmp_path / 'doppel-geladen.txt'
    dopp = tmp_path / 'darf-nicht-laufen.ps1'
    dopp.write_text('Set-Content -LiteralPath ' + ps(marker) + " -Value geladen; throw 'DOPPEL-GELADEN'", encoding='ascii')
    # Only the refusal path, before production filesystem or account access.
    r = skript_lauf(name, '-Wurzel', r'C:\ProgramData\KS-Freigabe\.', '-PruefElement', dopp)
    assert r.returncode != 0
    # Write-Error may wrap its message to the console width in Windows PS 5.1.
    assert b'Testparameter an echter Wurzel abgelehnt' in b' '.join((r.stdout + r.stderr).split())
    assert not marker.exists()
    assert b'DOPPEL-GELADEN' not in r.stdout + r.stderr


# Runde 5 / F2: Test doubles must not work through a production UNC alias.
# Nachbar test_pruefelement_an_echter_wurzel_vor_jedem_zugriff_abgelehnt tests DOS,
# not localhost/admin-share or extended UNC. These are REFUSAL-only calls, after
# implementing the lexical guard; never run this selection against the old guard.
@pytest.mark.parametrize('name', ['ks_freigabe_wrapper.ps1', 'einrichten_freigabe.ps1',
                                  'probe_konto.ps1', 'probe_nutzer.ps1'])
@pytest.mark.parametrize('wurzel', [r'\\localhost\C$\ProgramData\KS-Freigabe',
                                    r'\\?\UNC\localhost\C$\ProgramData\KS-Freigabe'])
def test_unc_wurzel_wird_ohne_netzwerk_oder_doppel_abgelehnt(tmp_path, name, wurzel):
    marker = tmp_path / 'doppel-geladen.txt'
    dopp = tmp_path / 'doppel.ps1'
    dopp.write_text('Set-Content -LiteralPath ' + ps(marker) + ' -Value geladen', encoding='ascii')
    parameter = '-SystemElement' if name == 'ks_freigabe_wrapper.ps1' else '-PruefElement'
    r = skript_lauf(name, '-Wurzel', wurzel, parameter, dopp)
    assert r.returncode != 0
    assert b'Wurzel abgelehnt: UNC/Geraetepfad' in b' '.join((r.stdout + r.stderr).split()), r.stderr
    assert not marker.exists()


def test_trockenlauf_aendert_nichts_und_nennt_alle_schritte(tmp_path, quelle):
    r = installieren(tmp_path, quelle, True)
    assert r.returncode == 0, r.stderr
    assert not (tmp_path / 'ziel').exists()
    text = r.stdout.decode(errors='replace')
    for wort in ('Konto', 'Ordner', 'ACL', 'Dateien', 'KS-Freigabe-Lauf', 'KS-Review-Bot', 'Computerschutz'):
        assert wort in text
    assert 'w' in text and 'rde:' in text


def test_trockenlauf_fragt_kein_kennwort_und_schreibt_keines(tmp_path, quelle):
    r = installieren(tmp_path, quelle, True)
    assert r.returncode == 0, r.stderr
    assert not (tmp_path / 'ziel').exists()
    assert b'SecureString' not in r.stdout


def test_acl_pruefung_bricht_ab_wenn_authentifizierte_benutzer_noch_eingetragen_sind(tmp_path):
    assert acl(tmp_path, ",@{sid='S-1-5-11';rechte='ReadAndExecute';typ='Allow'}").returncode != 0


def test_acl_pruefung_bricht_ab_wenn_gruppe_benutzer_noch_eingetragen_ist(tmp_path):
    assert acl(tmp_path, ",@{sid='S-1-5-32-545';rechte='ReadAndExecute';typ='Allow'}").returncode != 0


def test_acl_pruefung_bricht_ab_bei_falschem_besitzer(tmp_path):
    assert acl(tmp_path, besitzer='S-1-5-21-999').returncode != 0


def test_acl_pruefung_gruen_beim_sollzustand(tmp_path):
    r = acl(tmp_path)
    assert r.returncode == 0, r.stderr


def test_aufgaben_werden_mit_den_festen_befehlszeilen_aus_s5_geplant(tmp_path):
    code = "Get-AufgabenPlan -Wurzel 'C:\\ProgramData\\KS-Freigabe' -Konto SYSTEM -Python 'C:\\Python\\python.exe' | ConvertTo-Json -Depth 10"
    r = skript_funktionen(tmp_path, 'einrichten_freigabe.ps1', code)
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout.decode('utf-8-sig'))
    assert d['wrapper']['konto'] == 'SYSTEM' and d['wrapper']['parallel'] is False
    assert d['wrapper']['argumente'].endswith('ks_freigabe_wrapper.ps1"')
    assert '-Wurzel' not in d['wrapper']['argumente']
    assert d['bot']['konto'] == 'ks-review' and d['bot']['minuten'] == 15 and d['bot']['parallel'] is True
    assert d['bot']['argumente'].endswith('bot\\review_lage.py"')


def test_aufgabe_ks_review_bot_wird_per_schtasks_xml_mit_rp_stern_registriert_und_haelt_kein_kennwort(tmp_path):
    code = "function Invoke-Schtasks($Argumente) { $Argumente | ConvertTo-Json }; Register-BotAufgabe -Xml 'C:\\erfunden.xml'"
    r = skript_funktionen(tmp_path, 'einrichten_freigabe.ps1', code)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.decode()) == ['/Create', '/TN', 'KS-Review-Bot', '/XML', 'C:\\erfunden.xml', '/RU', 'ks-review', '/RP', '*']
    text = (REPO / 'scripts/freigabe/einrichten_freigabe.ps1').read_text(encoding='utf-8-sig')
    assert 'ConvertFrom-SecureString' not in text and 'Register-ScheduledTask -Password' not in text


def test_parameter_konto_hat_vorgabe_system_und_nimmt_eine_alternative(tmp_path, quelle):
    r = installieren(tmp_path, quelle, True, True, '-Konto', 'anderes-konto')
    assert r.returncode == 0 and b'anderes-konto' in r.stdout, r.stderr


def test_scharfer_lauf_ohne_administrator_wird_verweigert(tmp_path, quelle):
    r = installieren(tmp_path, quelle, admin=False)
    assert r.returncode != 0 and not (tmp_path / 'ziel').exists()
    assert b'Administrator' in r.stderr


def test_computerschutz_wird_gemeldet_nicht_veraendert(tmp_path, quelle):
    r = installieren(tmp_path, quelle, True)
    assert r.returncode == 0 and b'Computerschutz unbekannt' in r.stdout, r.stderr
    text = (REPO / 'scripts/freigabe/einrichten_freigabe.ps1').read_text(encoding='utf-8-sig')
    assert 'Enable-ComputerRestore' not in text and 'Disable-ComputerRestore' not in text


def test_computerschutz_meldung_ist_dreiwertig_an_aus_unbekannt_ueber_aufrufpunkt(tmp_path, quelle):
    for schutz in ('an', 'aus', 'unbekannt'):
        r = skript_lauf('einrichten_freigabe.ps1', '-Wurzel', tmp_path / 'ziel', '-Quelle', quelle,
                        '-Trockenlauf', '-PruefElement', element(tmp_path, schutz=schutz))
        assert r.returncode == 0 and ('Computerschutz ' + schutz).encode() in r.stdout, r.stderr


def test_installiert_wrapper_sperrliste_schreibskript_probe_skript_und_antrag_mit_gleichen_bytes(tmp_path, quelle):
    r = installieren(tmp_path, quelle)
    assert r.returncode == 0, r.stderr
    for name in ('ks_freigabe_wrapper.ps1', 'sperrliste.json', 'schalter_schreiben.ps1', 'probe_skript.ps1', 'probe_antrag.json'):
        ziel = tmp_path / 'ziel' / ('bot/probe_antrag.json' if name == 'probe_antrag.json' else name)
        assert ziel.read_bytes() == (quelle / 'scripts/freigabe' / name).read_bytes()
    assert hash_von(tmp_path / 'ziel/probe_skript.ps1').encode() in r.stdout
    assert 'hash' not in (tmp_path / 'ziel/bot/probe_antrag.json').read_text().lower()


def test_fehlende_bot_quelle_bricht_trockenlauf_und_scharfen_lauf_mit_klarer_meldung_ab(tmp_path, quelle):
    for rel in ('scripts/review_lage.py', 'scripts/review_antrag.py', 'docs/worker/bots/ks-review.SOUL.md'):
        datei = quelle / rel
        backup = datei.with_suffix('.weg')
        datei.rename(backup)
        try:
            for trocken in (True, False):
                r = installieren(tmp_path, quelle, trocken)
                assert r.returncode != 0 and not (tmp_path / 'ziel').exists()
                assert datei.name.encode() in r.stderr and b'B3 (#4980)' in r.stderr
        finally:
            backup.rename(datei)


def test_bot_kopien_review_lage_review_antrag_und_soul_vollstaendig_mit_gleichen_bytes(tmp_path, quelle):
    r = installieren(tmp_path, quelle)
    assert r.returncode == 0, r.stderr
    for rel in ('scripts/review_lage.py', 'scripts/review_antrag.py', 'docs/worker/bots/ks-review.SOUL.md'):
        assert (tmp_path / 'ziel/bot' / Path(rel).name).read_bytes() == (quelle / rel).read_bytes()


def test_bot_kopien_allein_importierbar(tmp_path):
    text = (REPO / 'scripts/freigabe/einrichten_freigabe.ps1').read_text(encoding='utf-8-sig')
    copies = text.split('$copies = [ordered]@{', 1)[1].split('}', 1)[0]
    for quelle, ziel in re.findall(r"'([^']+)'\s*=\s*'bot\\([^']+\.py)'", copies):
        shutil.copyfile(REPO / quelle, tmp_path / ziel)
    # V1: Echter isolierter Prozess prueft die Installation, nicht die Repo-Importumgebung.
    code = '''import sys
sys.path.insert(0, sys.argv[1])  # Nur Bot-Ordner zusaetzlich zur isolierten Standardbibliothek.
import review_lage, review_antrag, absender_vormerkung
from datetime import UTC, datetime
assert review_antrag.kopf_parsen("X\\nA: 1", "X", ["A"]) == {"A": "1"}
assert absender_vormerkung.sitzungsmarke("t") == "\\n\\n<!-- ks-sitzung t -->"
u = dict(urteil="ja", grund="", begruendung="Test", rueckgaengig="")
assert "<!-- ks-sitzung bot-review-" in review_lage._entscheid_text(
    "4984-t", u, [], datetime(2026, 1, 1, tzinfo=UTC))
'''
    # H6: 30 s (grosszuegige Test-Wahl); ein haengender Import ohne Ausgabe wird rot.
    r = subprocess.run([sys.executable, '-I', '-c', code, str(tmp_path)], cwd=tmp_path,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False, **verborgen_kwargs())
    assert r.returncode == 0, (r.stdout, r.stderr)


def test_alle_ordner_angelegt_bevor_eine_acl_gesetzt_wird():
    # Statisch: PruefElement an Testwurzeln ueberspringt ACL; keine echten Rechte aendern.
    text = (REPO / 'scripts/freigabe/einrichten_freigabe.ps1').read_text(encoding='utf-8-sig')
    block = text.split('CreateDirectory($Wurzel)', 1)[1].split('foreach ($source in $copies.Keys)', 1)[0]
    acls = [m.start() for m in re.finditer(r'Set-BereichAcl', block)]
    anlagen = [m.start() for m in re.finditer(r'CreateDirectory', block)]
    assert len(acls) == 2 and len(anlagen) == 1, 'je ein ACL-Aufruf fuer Wurzel und Unterordner, eine Anlage-Schleife'
    wurzel_acl, unter_acl = acls
    assert wurzel_acl < anlagen[0], 'Wurzel-ACL vor dem Anlegen der Unterordner'
    assert anlagen[0] < unter_acl, 'alle Unterordner angelegt, bevor die erste Unterordner-ACL gesetzt wird'
    liste = re.search(r"\$(\w+)\s*=\s*@\(('eingang'[^)]*)\)", text)
    assert liste and r'stempel\entscheide' in liste.group(2)
    rueckwaerts = r'\$' + liste.group(1) + r'\[\(\$' + liste.group(1) + r'\.Count - 1\)\.\.0\]'
    assert re.search(rueckwaerts, block[anlagen[0]:unter_acl]), 'Unterordner-ACLs umgekehrt (Kinder vor Eltern)'


def test_stempel_entscheide_wird_angelegt_und_hat_die_acl_von_stempel(tmp_path, quelle):
    r = installieren(tmp_path, quelle)
    assert r.returncode == 0 and (tmp_path / 'ziel/stempel/entscheide').is_dir(), r.stderr
    code = "Get-AclSchreiber -Bereich stempel -BotSid bot -HansSid hans | ConvertTo-Json; Get-AclSchreiber -Bereich 'stempel\\entscheide' -BotSid bot -HansSid hans | ConvertTo-Json"
    r = skript_funktionen(tmp_path, 'einrichten_freigabe.ps1', code)
    text = r.stdout.decode().strip()
    assert r.returncode == 0 and text[:len(text)//2].strip() == text[len(text)//2:].strip(), (r.stdout, r.stderr)


def test_acl_pruefung_bricht_ab_wenn_entscheide_fuer_andere_schreibbar_ist(tmp_path):
    assert acl(tmp_path, ",@{sid='S-1-1-0';rechte='Modify';typ='Allow'}", bereich='stempel\\entscheide').returncode != 0


def test_aufgabe_ks_review_bot_setzt_keine_umgebungsvariable_ks_freigabe_wurzel(tmp_path):
    r = skript_funktionen(tmp_path, 'einrichten_freigabe.ps1', "New-BotAufgabenXml -Wurzel 'C:\\Test' -Python python")
    assert r.returncode == 0 and b'review_lage.py' in r.stdout, r.stderr
    assert b'KS_FREIGABE_WURZEL' not in r.stdout


def test_einrichtung_bricht_ab_wenn_bot_ordner_fuer_nicht_administratoren_schreibbar_ist(tmp_path):
    assert acl(tmp_path, ",@{sid='S-1-5-21-999';rechte='Modify';typ='Allow'}", bereich='bot').returncode != 0


# Hans' Probe (d): ohne Leserecht endet schtasks mit "Zugriff verweigert". Nur die Aufgabe ist ersetzt.
def test_aufgabe_ks_freigabe_lauf_gibt_hans_lesen_und_ausfuehren(tmp_path):
    code = r'''function New-Object { param($TypeName, $ArgumentList, $ComObject)
  if (-not $ComObject) { return Microsoft.PowerShell.Utility\New-Object -TypeName $TypeName -ArgumentList $ArgumentList }
  $task = [pscustomobject]@{}
  $task | Add-Member ScriptMethod GetSecurityDescriptor { 'D:(A;;FA;;;BA)' }
  $task | Add-Member ScriptMethod SetSecurityDescriptor { $global:sddl = $args[0] }
  $folder = [pscustomobject]@{task=$task}
  $folder | Add-Member ScriptMethod GetTask { $this.task }
  $service = [pscustomobject]@{folder=$folder}
  $service | Add-Member ScriptMethod Connect {}
  $service | Add-Member ScriptMethod GetFolder { $this.folder }
  return $service }
Set-AufgabeExecute ([Security.Principal.WindowsIdentity]::GetCurrent().Name)
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
$sd = [Security.AccessControl.RawSecurityDescriptor]::new($global:sddl)
$sd.DiscretionaryAcl | Where-Object { $_.SecurityIdentifier -eq $sid } | ForEach-Object { '{0:X8}' -f $_.AccessMask }'''
    r = skript_funktionen(tmp_path, 'einrichten_freigabe.ps1', code)
    assert r.returncode == 0 and r.stdout.strip() == b'A0000000', (r.stdout, r.stderr)


def stand(tmp_path, wrapper='$w', bot='$b', vorher=''):
    code = ("$plan = Get-AufgabenPlan 'C:\\W' SYSTEM 'C:\\P\\python.exe'\n"
            "$w = @{konto='SYSTEM'; argumente=$plan.wrapper.argumente; befehl='powershell.exe'; aktionen=1}\n"
            "$b = @{konto='ks-review'; argumente=$plan.bot.argumente; befehl='C:\\P\\python.exe'; aktionen=1}\n" + vorher +
            "\ntry { Get-LaufArt $plan " + wrapper + ' ' + bot + " 'S-1-5-21-7' 'RECHNER' }"
            ' catch { $_.Exception.Message }')
    r = skript_funktionen(tmp_path, 'einrichten_freigabe.ps1', code)
    assert r.returncode == 0, r.stderr
    return r.stdout.decode(errors='replace').strip()


# R7, Plan „Test:“: „Entscheidungs-Funktion mit Aufgaben-Doppeln: keine, beide passend, eine,
# falsches Konto, falsche Argumente“.
def test_lauf_art_keine_oder_beide_passende_aufgaben(tmp_path):
    assert stand(tmp_path, '$null', '$null') == 'erster'
    assert stand(tmp_path) == 'zweiter'


@pytest.mark.parametrize('wer, konto', [('w', 'NT AUTHORITY\\SYSTEM'), ('w', 'S-1-5-18'),
                                        ('b', 'RECHNER\\ks-review'), ('b', 'S-1-5-21-7')])
def test_lauf_art_kennt_die_schreibweisen_der_konten(tmp_path, wer, konto):
    assert stand(tmp_path, vorher=f'${wer}.konto = ' + ps(konto)) == 'zweiter'


@pytest.mark.parametrize('wrapper, bot, vorher', [
    ('$null', '$b', ''), ('$w', '$null', ''),
    ('$w', '$b', "$w.konto = 'hans'"), ('$w', '$b', "$b.konto = 'hans'"),
    ('$w', '$b', "$b.konto = 'SYSTEM'"), ('$w', '$b', "$w.konto = 'ks-review'"),
    ('$w', '$b', "$w.argumente += ' -Wurzel x'"), ('$w', '$b', "$b.argumente = 'boese.py'")])
def test_lauf_art_bricht_bei_halber_oder_fremder_aufgabe_ab(tmp_path, wrapper, bot, vorher):
    assert stand(tmp_path, wrapper, bot, vorher).startswith('Aufgabe')


# R7, Plan: „Uebersprungen wird nur, wenn Konto (SYSTEM oder `ks-review`) und Argumente zum Plan passen,
# sonst Abbruch.“ Genau eine Aktion je Aufgabe; beim Wrapper auch das Programm.
@pytest.mark.parametrize('vorher', [
    '$w.aktionen = 2', '$b.aktionen = 2', '$w.aktionen = 0', "$w.befehl = 'cmd.exe'",
    "$w.befehl = 'C:\\Temp\\powershell.exe'", "$w.befehl = '.\\powershell.exe'"])
def test_lauf_art_bricht_bei_fremder_aktion_ab(tmp_path, vorher):
    assert stand(tmp_path, vorher=vorher).startswith('Aufgabe')


@pytest.mark.parametrize('programm', [
    'PowerShell.exe', '%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe',
    os.environ.get('SystemRoot', r'C:\Windows') + '\\System32\\WindowsPowerShell\\v1.0\\powershell.exe'])
def test_lauf_art_nimmt_powershell_auch_mit_vollem_system_pfad(tmp_path, programm):
    assert stand(tmp_path, vorher='$w.befehl = ' + ps(programm)) == 'zweiter'


# Zwei Aktionen, deren Argumente zusammengesetzt passen: die echte Abfrage zaehlt sie.
def test_zusammengesetzte_argumente_aus_zwei_aktionen_brechen_ab(tmp_path):
    vorher = r"""$teile = $plan.wrapper.argumente -split ' ', 2
function Get-ScheduledTask { [CmdletBinding()] param()
  [pscustomobject]@{TaskName='KS-Freigabe-Lauf'; TaskPath='\'; Principal=@{UserId='SYSTEM'}
    Actions=@([pscustomobject]@{Execute='powershell.exe'; Arguments=$teile[0]},
              [pscustomobject]@{Execute=''; Arguments=$teile[1]})} }
$w = Get-VorhandeneAufgabe 'KS-Freigabe-Lauf'
$w.befehl = 'powershell.exe'"""
    assert stand(tmp_path, vorher=vorher).startswith('Aufgabe')


# R7: die echte Abfrage, nur das Windows-Cmdlet ersetzt.
def test_aufgaben_abfrage_liefert_konto_argumente_und_programm(tmp_path):
    code = r"""function Get-ScheduledTask { [CmdletBinding()] param()
  [pscustomobject]@{TaskName='KS-Review-Bot'; TaskPath='\fremd\'; Principal=@{UserId='x'}; Actions=@()}
  [pscustomobject]@{TaskName='KS-Review-Bot'; TaskPath='\'; Principal=@{UserId='ks-review'}
    Actions=@([pscustomobject]@{Execute='py.exe'; Arguments='"a.py"'})} }
Get-VorhandeneAufgabe 'KS-Review-Bot' | ConvertTo-Json
if ($null -eq (Get-VorhandeneAufgabe 'KS-Freigabe-Lauf')) { 'fehlt' }"""
    r = skript_funktionen(tmp_path, 'einrichten_freigabe.ps1', code)
    assert r.returncode == 0, r.stderr
    objekt, rest = r.stdout.decode().rsplit('}', 1)
    assert json.loads(objekt + '}') == {'konto': 'ks-review', 'argumente': '"a.py"', 'befehl': 'py.exe',
                                          'aktionen': 1}
    assert rest.strip() == 'fehlt'


def zweites_element(tmp_path, zusatz=''):
    """Beide Aufgaben vorhanden; jede aendernde Funktion schreibt nur eine Spur."""
    p = element(tmp_path)
    spur = tmp_path / 'verboten.txt'
    text = p.read_text(encoding='ascii') + r"""
function Get-VorhandeneAufgabe($Name) {
    $plan = Get-AufgabenPlan $Wurzel $Konto $Python
    if ($Name -eq 'KS-Freigabe-Lauf') { return @{konto='SYSTEM'; argumente=$plan.wrapper.argumente; befehl='powershell.exe'; aktionen=1} }
    return @{konto='ks-review'; argumente=$plan.bot.argumente; befehl='C:\Bot\python.exe'; aktionen=1}
}
"""
    for name in ('Set-BereichAcl', 'Set-AufgabeExecute', 'Register-ScheduledTask', 'Register-BotAufgabe',
                 'Invoke-Schtasks', 'Read-Host', 'New-LocalUser', 'Add-LocalGroupMember', 'Set-Acl'):
        text += 'function ' + name + ' { Add-Content -LiteralPath ' + ps(spur) + ' -Value ' + name + ' }\n'
    p.write_text(text + zusatz, encoding='ascii')
    return p


def bestand(wurzel):
    return {str(p.relative_to(wurzel)): p.read_bytes() for p in sorted(wurzel.rglob('*')) if p.is_file()}


NEUN = {'ks_freigabe_wrapper.ps1': 'scripts/freigabe/ks_freigabe_wrapper.ps1',
        'sperrliste.json': 'scripts/freigabe/sperrliste.json',
        'schalter_schreiben.ps1': 'scripts/freigabe/schalter_schreiben.ps1',
        'probe_skript.ps1': 'scripts/freigabe/probe_skript.ps1',
        'bot/probe_antrag.json': 'scripts/freigabe/probe_antrag.json',
        'bot/review_lage.py': 'scripts/review_lage.py',
        'bot/review_antrag.py': 'scripts/review_antrag.py',
        'bot/absender_vormerkung.py': 'scripts/absender_vormerkung.py',
        'bot/ks-review.SOUL.md': 'docs/worker/bots/ks-review.SOUL.md'}


def eingerichtet(tmp_path, quelle):
    r = installieren(tmp_path, quelle)
    assert r.returncode == 0, r.stderr
    ziel = tmp_path / 'ziel'
    for rel in ('freigaben/a.json', 'abnahmen/b.json', 'verbraucht/c.json', 'stempel/d.json'):
        (ziel / rel).write_bytes(b'{"bleibt": true}')
    for rel in NEUN.values():
        (quelle / rel).write_bytes((quelle / rel).read_bytes() + b'\r\n# neu\r\n')
    return ziel


def zweiter_lauf(tmp_path, quelle, zusatz=''):
    return skript_lauf('einrichten_freigabe.ps1', '-Wurzel', tmp_path / 'ziel', '-Quelle', quelle,
                       '-Python', sys.executable, '-PruefElement', zweites_element(tmp_path, zusatz))


# Beispiel 20: „dann sind die neun Dateien neu, und Konto, Kennwort, Aufgaben, Schalter, Freigaben und
# Abnahmen sind unverändert.“
def test_zweiter_lauf_erneuert_nur_die_neun_dateien(tmp_path, quelle):
    ziel = eingerichtet(tmp_path, quelle)
    vorher = bestand(ziel)
    r = zweiter_lauf(tmp_path, quelle)
    assert r.returncode == 0, (r.stdout + r.stderr).decode(errors='replace')
    nachher = bestand(ziel)
    assert set(nachher) == set(vorher)
    assert {k.replace('\\', '/') for k in vorher if vorher[k] != nachher[k]} == set(NEUN)
    for name, rel in NEUN.items():
        assert (ziel / name).read_bytes() == (quelle / rel).read_bytes()
    assert not (tmp_path / 'verboten.txt').exists()
    text = r.stdout.decode(errors='replace')
    assert text.count('vorhanden, nicht neu angelegt') == 2 and 'C:\\Bot\\python.exe' in text
    assert 'cswap login' in text and 'CLAUDE_CODE_OAUTH_TOKEN' not in text and 'probe_konto' not in text


# Beispiel 21: „Gegeben der Schalter ist an, eine Quelle fehlt oder ein Ordner hat andere Rechte als
# vorgesehen [...] dann ändert es nichts und sagt warum.“
@pytest.mark.parametrize('lage, wort', [
    ('schalter-an', b'Schalter'), ('schalter-fehlt', b'Schalter'), ('quelle', b'review_antrag.py'),
    ('ordner-rechte', b'ACL'), ('datei-rechte', b'ACL'), ('datei-fehlt', b'Datei fehlt'),
    ('ordner-fehlt', b'Ordner fehlt'), ('eine-aufgabe', b'Aufgabe'), ('hardlink', b'HARDLINK')])
def test_zweiter_lauf_bricht_vor_der_ersten_kopie_ab(tmp_path, quelle, lage, wort):
    ziel = eingerichtet(tmp_path, quelle)
    zusatz = ''
    if lage == 'schalter-an':
        r = skript_lauf('schalter_schreiben.ps1', '-Wurzel', ziel, '-Stand', 'an')
        assert r.returncode == 0, r.stderr
    elif lage == 'schalter-fehlt':
        (ziel / 'vertretung.json').rename(tmp_path / 'weg.json')
    elif lage == 'quelle':
        (quelle / 'scripts/review_antrag.py').rename(tmp_path / 'weg.py')
    elif lage in ('ordner-rechte', 'datei-rechte'):
        # Die spaeteste Pruefstelle: alle Pruefungen muessen vor der ersten Kopie liegen.
        muster = '*\\abnahmen' if lage == 'ordner-rechte' else '*\\ks-review.SOUL.md'
        zusatz = ("function Assert-BereichAcl($Pfad, $Schreiber) { if ($Pfad -like '" + muster +
                  "') { throw ('ACL: fremdes Schreibrecht ' + $Pfad) } }\n")
    elif lage == 'datei-fehlt':
        (ziel / 'bot/ks-review.SOUL.md').rename(tmp_path / 'weg.md')
    elif lage == 'ordner-fehlt':
        (ziel / 'eingang').rmdir()
    elif lage == 'eine-aufgabe':
        zusatz = ("function Get-VorhandeneAufgabe($Name) { if ($Name -eq 'KS-Review-Bot') "
                  "{ return @{konto='ks-review'; argumente='x'; befehl='y'} }; return $null }\n")
    elif lage == 'hardlink':
        import os
        os.link(ziel / 'bot/ks-review.SOUL.md', tmp_path / 'zweiter.md')
    vorher = bestand(ziel)
    r = zweiter_lauf(tmp_path, quelle, zusatz)
    assert r.returncode != 0, r.stdout
    assert wort in b''.join(r.stderr.split(b'\r\n')), r.stderr
    assert bestand(ziel) == vorher
    assert not (tmp_path / 'verboten.txt').exists()
    assert (ziel / 'eingang').is_dir() is (lage != 'ordner-fehlt')


# R7: „der vorhandene Pruefteil (Test-FreigabeAcl(), Vererbung aus) als eigene Funktion“.
@pytest.mark.parametrize('geschuetzt', [True, False])
def test_acl_bestand_wird_nur_gelesen_und_verlangt_vererbung_aus(tmp_path, geschuetzt):
    code = r"""function Set-Acl { throw 'DARF-NICHT-SCHREIBEN' }
function Get-Acl { param($LiteralPath)
  $a = [pscustomobject]@{AreAccessRulesProtected=$""" + str(geschuetzt).lower() + r"""}
  $a | Add-Member ScriptMethod GetAccessRules { [pscustomobject]@{IdentityReference=@{Value='S-1-5-18'}; FileSystemRights='FullControl'; AccessControlType='Allow'} }
  $a | Add-Member ScriptMethod GetOwner { @{Value='S-1-5-18'} }
  return $a }
try { Assert-BereichAcl 'C:\x' @('S-1-5-18'); 'ok' } catch { $_.Exception.Message }"""
    r = skript_funktionen(tmp_path, 'einrichten_freigabe.ps1', code)
    assert r.returncode == 0, r.stderr
    text = r.stdout.decode().strip()
    assert text == 'ok' if geschuetzt else text.startswith('ACL: Vererbung offen'), text


# R7: der zweite Lauf prueft dieselben Ordner, die der erste anlegt.
def test_zweiter_lauf_prueft_dieselben_ordner_wie_der_erste_anlegt():
    text = (REPO / 'scripts/freigabe/einrichten_freigabe.ps1').read_text(encoding='utf-8-sig')
    assert len(re.findall(r"@\('eingang'[^)]*\)", text)) == 1, 'eine gemeinsame Quelle'
    assert 'foreach ($bereich in @(\'\') + $FreigabeOrdner)' in text
    assert 'foreach ($bereich in $FreigabeOrdner) { $null = [IO.Directory]::CreateDirectory' in text


def halter(args):
    """Echter zweiter Prozess: meldet 'da', haelt die Sperre bis stdin schliesst."""
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, **verborgen_kwargs())
    assert p.stdout.readline().strip() == b'da'
    return p


def lauf_sperren(ziel):
    sperren = [ziel / 'arbeit/wrapper.lock', ziel / 'stempel/arbeiter.lock']
    for p in sperren:
        p.write_bytes(b'')
    return sperren


# Beispiel 21: „dann ändert es nichts und sagt warum.“ Hier: ein schon gestarteter Lauf arbeitet noch.
@pytest.mark.parametrize('lauf', ['bot', 'administrator'])
def test_zweiter_lauf_bricht_ab_solange_ein_lauf_arbeitet(tmp_path, quelle, lauf):
    ziel = eingerichtet(tmp_path, quelle)
    wrapper, arbeiter = lauf_sperren(ziel)
    if lauf == 'bot':
        # Die echte Arbeiter-Sperre (msvcrt, Byte 0).
        code = ('import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; import review_lage as r; '
                'h = r.sperre_nehmen(Path(sys.argv[2])); assert h; print("da", flush=True); sys.stdin.read()')
        p = halter([sys.executable, '-c', code, str(REPO / 'scripts'), str(ziel)])
        wort = b'Bot-Lauf'
    else:
        exe = Path(os.environ['SYSTEMROOT']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        p = halter([str(exe), '-NoProfile', '-NonInteractive', '-Command',
                    '$h = [IO.File]::Open(' + ps(wrapper) + ", 'Open', 'ReadWrite', 'None'); "
                    "[Console]::Out.WriteLine('da'); $null = [Console]::In.ReadToEnd()"])
        wort = b'Administrator-Lauf'
    try:
        gesperrt = arbeiter if lauf == 'bot' else wrapper
        vorher = {k: v for k, v in bestand_ohne(ziel, gesperrt).items()}
        r = zweiter_lauf(tmp_path, quelle)
        assert r.returncode != 0, r.stdout
        fehler = b''.join(r.stderr.split(b'\r\n'))
        assert wort in fehler and b'wiederholen' in fehler, r.stderr
        assert bestand_ohne(ziel, gesperrt) == vorher
    finally:
        p.communicate()
    assert zweiter_lauf(tmp_path, quelle).returncode == 0


def bestand_ohne(ziel, gesperrt):
    """Die gehaltene Sperr-Datei ist nicht lesbar."""
    return {str(p.relative_to(ziel)): p.read_bytes() for p in sorted(ziel.rglob('*'))
            if p.is_file() and p != gesperrt}


# Waehrend des Kopierens: der echte Arbeiter endet sofort, der Wrapper kaeme nicht an seine Sperre.
def test_zweiter_lauf_haelt_beide_sperren_bis_nach_der_letzten_kopie(tmp_path, quelle):
    ziel = eingerichtet(tmp_path, quelle)
    wrapper, arbeiter = lauf_sperren(ziel)
    rechte = [(besitzer_sid(p), p.stat().st_mtime_ns) for p in (wrapper, arbeiter)]
    probe = tmp_path / 'probe.py'
    # arbeiter() laeuft nur, wenn die Sperre wirklich belegt ist: nie ein echter Lauf.
    probe.write_text(
        'import sys\nsys.path.insert(0, ' + repr(str(REPO / 'scripts')) + ')\n'
        'from pathlib import Path\nimport review_lage as r\nw = Path(' + repr(str(ziel)) + ')\n'
        'h = r.sperre_nehmen(w)\nassert h is None, "Arbeiter-Sperre frei"\n'
        'code = r.arbeiter(w)\n'
        'try:\n    open(w / "arbeit/wrapper.lock", "r+b")\n    frei = "frei"\n'
        'except OSError:\n    frei = "belegt"\n'
        'Path(' + repr(str(tmp_path / 'probe.txt')) + ').write_text(f"{code} {frei}")\n', encoding='utf-8')
    zusatz = ('function Assert-BereichAcl($Pfad, $Schreiber) { if ($Pfad -like "*SOUL.md" -and '
              '[IO.File]::ReadAllText($Pfad).Contains("# neu")) { & ' + ps(sys.executable) + ' ' + ps(probe) +
              ' | Out-Null } }\n')
    r = zweiter_lauf(tmp_path, quelle, zusatz)
    assert r.returncode == 0, (r.stdout + r.stderr).decode(errors='replace')
    assert (tmp_path / 'probe.txt').read_text() == '0 belegt'
    assert 'Arbeiter endet sofort' in (ziel / 'stempel/tor.log').read_text(encoding='utf-8')
    assert [(besitzer_sid(p), p.stat().st_mtime_ns) for p in (wrapper, arbeiter)] == rechte
    assert wrapper.read_bytes() == b'' and arbeiter.read_bytes() == b''


# Die Schalter-Pruefung laeuft nach dem Nehmen der Sperren noch einmal.
def test_zweiter_lauf_prueft_den_schalter_nach_den_sperren_erneut(tmp_path, quelle):
    ziel = eingerichtet(tmp_path, quelle)
    zusatz = ('function Assert-BereichAcl($Pfad, $Schreiber) { if ($Pfad -like "*SOUL.md") { & ' +
              ps(REPO / 'scripts/freigabe/schalter_schreiben.ps1') + ' -Wurzel ' + ps(ziel) + ' -Stand an } }\n')
    vorher = bestand(ziel)
    r = zweiter_lauf(tmp_path, quelle, zusatz)
    assert r.returncode != 0 and b'Schalter' in r.stderr, (r.stdout, r.stderr)
    nachher = bestand(ziel)
    assert {k for k in vorher if vorher[k] != nachher[k]} == {'vertretung.json'}


# R7, Plan „Test:“: „beide Texte ohne CLAUDE_CODE_OAUTH_TOKEN“.
def test_anmelde_text_nennt_cswap_statt_der_token_variable(tmp_path, quelle):
    for trocken in (True, False):
        r = installieren(tmp_path, quelle, trocken)
        assert r.returncode == 0, r.stderr
        assert b'cswap login' in r.stdout and b'GH_TOKEN' in r.stdout
        assert b'CLAUDE_CODE_OAUTH_TOKEN' not in r.stdout
        assert (b'probe_konto' in r.stdout) is not trocken
