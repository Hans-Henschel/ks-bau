"""B4: echte 5.1/NTFS-Pruefung, Bot-Doppel nur an tmp_path.

V1-Abweichung: PowerShell/Win32-Handle sind die zu pruefende Systemgrenze.
H6-Abweichung: kein Zeitlimit laut B4 E2; alle Skripte sind feste Testdaten,
stdin ist geschlossen. Keine interaktiven oder echten Administrator-Befehle.
Gefangene Fehler: geaenderte/fremde/verlinkte Freigaben, Doppellauf,
ungebundenes Nachladen und gesperrte Klassen duerfen nicht laufen.
"""
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from scripts.start_hilfe import verborgen_kwargs

REPO = Path(__file__).resolve().parents[1]
WRAPPER = REPO / 'scripts/freigabe/ks_freigabe_wrapper.ps1'
LISTE = REPO / 'scripts/freigabe/sperrliste.json'
KATALOG = REPO / 'docs/belege/4643_rechnerverbund/E_tafel_katalog.md'
BELEGE = REPO / 'docs/belege/4982_reviewbot_b4'
ID = '4982-test'


def ps(text):
    return "'" + str(text).replace("'", "''") + "'"


def besitzer_sid(pfad):
    """SID-Text des Dateibesitzers. CI-Runner laufen als Dienstkonto (Domaene und Benutzername sind
    dort kein aufloesbarer Kontoname, Dateien gehoeren dort ggf. SYSTEM/Administratoren): der
    erwartete Besitzer ist darum der echte Besitzer der vom Test selbst angelegten Datei."""
    advapi = ctypes.WinDLL('advapi32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    advapi.GetNamedSecurityInfoW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD,
                                             ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
                                             ctypes.c_void_p, ctypes.c_void_p,
                                             ctypes.POINTER(ctypes.c_void_p)]
    advapi.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    owner, sd, text = ctypes.c_void_p(), ctypes.c_void_p(), wintypes.LPWSTR()
    assert advapi.GetNamedSecurityInfoW(str(pfad), 1, 1, ctypes.byref(owner), None, None, None,
                                        ctypes.byref(sd)) == 0, 'Besitzer nicht lesbar'
    try:
        assert advapi.ConvertSidToStringSidW(owner, ctypes.byref(text)), 'SID nicht lesbar'
        try:
            return text.value
        finally:
            kernel.LocalFree(text)
    finally:
        kernel.LocalFree(sd)


def umgebung():
    env = os.environ.copy()
    # Nur die mit Windows gelieferte 5.1-Modulablage, keine geerbten 7-Typdaten.
    env['PSModulePath'] = str(Path(env['SYSTEMROOT']) / 'System32/WindowsPowerShell/v1.0/Modules')
    return env


def powershell(args, env=None):
    exe = Path(os.environ['SYSTEMROOT']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    assert exe.is_file(), 'Windows PowerShell 5.1 erforderlich, kein Skip'
    return subprocess.run([str(exe), '-NoProfile', '-NonInteractive', '-ExecutionPolicy',
                           'Bypass', *args], env=env or umgebung(), stdin=subprocess.DEVNULL,
                          capture_output=True, **verborgen_kwargs())


def schreibe_json(pfad, wert):
    pfad.write_text(json.dumps(wert, ensure_ascii=True), encoding='utf-8')


def hash_von(pfad):
    return hashlib.sha256(pfad.read_bytes()).hexdigest()


class Welt:
    def __init__(self, tmp_path):
        self.wurzel = tmp_path / 'test-wurzel'
        for name in ('freigaben', 'verbraucht', 'arbeit', 'ausgang', 'protokoll'):
            (self.wurzel / name).mkdir(parents=True)
        self.marker = tmp_path / 'wirkung.txt'
        self.skript = 'Set-Content -LiteralPath ' + ps(self.marker) + " -Value 'gelaufen'"
        self.schalter('an')

    def schalter(self, stand):
        schreibe_json(self.wurzel / 'vertretung.json', {
            'version': 1, 'verlauf': [{'zeit': '2020-01-01T00:00:00Z', 'stand': stand}]})

    def freigabe(self, skript=None, deps=None, **werte):
        self.ordner = self.wurzel / 'freigaben' / ID
        self.ordner.mkdir(exist_ok=True)
        (self.ordner / 'skript.ps1').write_text(skript or self.skript, encoding='utf-8-sig')
        abhaengigkeiten = []
        for name, text in (deps or {}).items():
            pfad = self.ordner / name
            pfad.write_text(text, encoding='utf-8-sig')
            abhaengigkeiten.append({'datei': name, 'sha256': hash_von(pfad)})
        self.daten = dict(version=1, antrag_id=ID, ticket=4982, klasse='sonst',
                          ordner=f'freigaben\\{ID}\\', sha256=hash_von(self.ordner / 'skript.ps1'),
                          abhaengigkeiten=abhaengigkeiten, begruendung='harmloser Test',
                          rueckgaengig='Testordner verwerfen', zeit='2020-01-01T00:00:00Z',
                          kommentar_url='https://example.invalid/test')
        self.daten.update(werte)
        self.datei = self.wurzel / 'freigaben' / (ID + '.json')
        self.speichern()
        return self

    def speichern(self):
        schreibe_json(self.datei, self.daten)

    def lauf(self, besitzer=None, wrapper=WRAPPER, system_element=None, env=None):
        assert wrapper.is_file(), 'Wrapper fehlt: kein Herkunfts-/Hash-/Einmal-Schutz vorhanden'
        owner = besitzer or besitzer_sid(self.wurzel)
        args = ['-File', str(wrapper), '-Wurzel', str(self.wurzel),
                '-ErwarteterBesitzer', owner]
        if system_element:
            args += ['-SystemElement', str(system_element)]
        lauf = powershell(args, env=env)
        assert lauf.returncode == 0, (lauf.stdout + lauf.stderr).decode(errors='replace')
        return json.loads((self.wurzel / 'ausgang' / (ID + '.json')).read_text(encoding='utf-8-sig'))

    def abgelehnt(self, regel=None, **kwargs):
        ergebnis = self.lauf(**kwargs)
        assert not self.marker.exists(), ergebnis
        assert ergebnis['urteil'] == 'abgelehnt', ergebnis
        if regel:
            assert ergebnis['regel'] == regel, ergebnis
        return ergebnis

    def erlaubt(self):
        ergebnis = self.lauf()
        assert ergebnis['urteil'] == 'ausgefuehrt', ergebnis
        assert self.marker.read_text(encoding='utf-8-sig').strip() == 'gelaufen'
        return ergebnis

    def log(self):
        return '\n'.join(p.read_text(encoding='utf-8-sig') for p in (self.wurzel / 'protokoll').glob('*.log'))


def skript_lauf(name, *args):
    return powershell(['-File', str(REPO / 'scripts/freigabe' / name), *map(str, args)])


def system_doppel(tmp_path, schutz='an', alter=30, fehler=False):
    """Replaces only OS operations; restoration decision stays in the wrapper."""
    pfad = tmp_path / 'system.ps1'
    aufrufe = tmp_path / 'system-aufrufe.txt'
    pfad.write_text('''
function Get-Computerschutz { return %s }
function Get-LetzterPunkt { if (Test-Path %s) { return [DateTimeOffset]::UtcNow };
    return [DateTimeOffset]::UtcNow.AddHours(-%s) }
function New-SystemPunkt($id) {
    Add-Content -LiteralPath %s -Value 'punkt'
    %s
}
function Get-PunktPlatz { return 100 }
function Save-Vorher($klasse, $ziel, $winget) {
    [IO.Directory]::CreateDirectory($ziel) | Out-Null
    [IO.File]::WriteAllText((Join-Path $ziel 'zustand.txt'), $klasse)
    [IO.File]::WriteAllText((Join-Path $ziel 'winget.txt'), [string]$winget)
    return $ziel
}
function Get-WingetOrdner {
    Add-Content -LiteralPath %s -Value 'gesucht'
    return %s
}
''' % (ps(schutz), ps(tmp_path / 'angelegt'), alter, ps(aufrufe),
       "throw 'Testfehler'" if fehler else
       '[IO.File]::WriteAllText(%s, "ja")' % ps(tmp_path / 'angelegt'),
       ps(tmp_path / 'winget-suchen.txt'), ps(tmp_path / 'bin')), encoding='ascii')
    return pfad


def skript_funktionen(tmp_path, name, ausdruck):
    datei = tmp_path / 'aufruf.ps1'
    datei.write_text('. ' + ps(REPO / 'scripts/freigabe' / name) + '\n' + ausdruck,
                     encoding='utf-8-sig')
    return powershell(['-File', str(datei)])


def quell_doppel(tmp_path):
    root = tmp_path / 'quelle'
    for rel in ('scripts/review_lage.py', 'scripts/review_antrag.py',
                'docs/worker/bots/ks-review.SOUL.md'):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'# Test-Doppel, kein Bot-Beleg\r\n')
    for name in ('ks_freigabe_wrapper.ps1', 'sperrliste.json', 'schalter_schreiben.ps1',
                 'probe_skript.ps1', 'probe_antrag.json'):
        p = root / 'scripts/freigabe' / name
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / 'scripts/freigabe' / name, p)
    return root


def winget_doppel(tmp_path):
    ordner = tmp_path / 'bin'
    ordner.mkdir()
    log = tmp_path / 'winget-argumente.txt'
    (ordner / 'winget.cmd').write_text('@echo off\n echo %* >> "' + str(log) + '"\nexit /b 0\n', encoding='ascii')
    env = umgebung()
    env['PATH'] = str(ordner) + os.pathsep + env['PATH']
    return env, log


def liste():
    return json.loads(LISTE.read_text(encoding='utf-8'))


def treffer(text):
    return [r['id'] for r in liste()['muster'] if re.search(r['regex'], text, re.I)]


def katalog():
    return [[x.strip() for x in line.strip().strip('|').split('|')]
            for line in KATALOG.read_text(encoding='utf-8').splitlines()
            if '| G-ADMIN-EINR |' in line or '| G-ADMIN-EINZEL |' in line]


def junction(link, ziel):
    lauf = powershell(['-Command', 'New-Item -ItemType Junction -Path ' + ps(link) + ' -Target ' + ps(ziel)])
    assert lauf.returncode == 0, lauf.stderr.decode(errors='replace')


def kopiere_wrapper(tmp_path):
    ziel = tmp_path / 'wrapper.ps1'
    shutil.copyfile(WRAPPER, ziel)
    shutil.copyfile(LISTE, tmp_path / 'sperrliste.json')
    return ziel
