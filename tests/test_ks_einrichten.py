"""E3/E4: PS5.1-Prozess, nur Attrappen; Registry und TEMP als Systemgrenze ersetzt.
Betroffen: PS -> Soll grund/winget/Path/portable Links; auszug -> Arbeitsstand.
Hooks/Settings/Home/Netz: leer. notwendigkeit: muss.
V1: PS hat kein Python-main. H6: 120 s Testschutz wie Export-Tests, kein Produkt-Limit.
"""
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
import zipfile

import pytest
from scripts.start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
SKRIPT = ROOT / 'scripts/ks_einrichten.ps1'
PS = shutil.which('powershell')
IDS = ['Git.Git', 'GitHub.cli', 'Gitleaks.Gitleaks', 'Anthropic.ClaudeCode']
E2_HASH = 'DD22BB5834D4BAC15DAD00C678B005126B3A1A50E2B3C5662C9ADDC117FFA6774D3CE9F6FF312031C64A65DC5F9A85D047EA6F3F6BD0F88FF42874D940DCC36B'
E2_SEARCH = ['search', '--id', 'Git.Git', '--exact', '--source', 'winget',
             '--accept-source-agreements', '--disable-interactivity']
E2_FILES = ['Microsoft.WinGet.Client.psd1', r'net48\Microsoft.WinGet.Client.Cmdlets.dll',
            r'net48\DirectDependencies\Microsoft.WinGet.Client.Engine.dll',
            r'net48\SharedDependencies\Microsoft.WinGet.SharedLib.dll']
pytestmark = pytest.mark.schwer(warum_nicht_leichter='Echter PS5.1-Prozess mit cmd-Attrappen', zustaendig='#4647 E3')
FAKE = r"""
import ctypes, json, msvcrt, os, pathlib, sys
root = pathlib.Path(os.environ['FAKE_ROOT'])
a = sys.argv[1:]
get_type = ctypes.windll.kernel32.GetFileType
get_type.argtypes = [ctypes.c_void_p]
# Win32 FILE_TYPE_DISK=1, FILE_TYPE_PIPE=3: echte OS-Grenze statt Quelltextsuche.
kind = get_type(msvcrt.get_osfhandle(sys.stdout.fileno()))
with (root / 'stdout.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps({'args': a, 'type': kind, 'stderr_encoding': sys.stderr.encoding,
                        'utf8': sys.flags.utf8_mode}) + '\n')
if a[0] == '--probe':
    with (root / 'proben.txt').open('a', encoding='ascii') as f:
        f.write(' '.join(a[1:]) + '\n')
    print('VERSION-' + a[1])
    sys.exit(0)
if '-c' in a:
    if (root / 'python-fehler').exists():
        sys.stderr.write('Pr\u00fcfung fehlgeschlagen\n')
        sys.exit(9)
    sys.stdout.buffer.write('3.12.10\nPr\u00fcfung\n'.encode('utf-8'))
    sys.exit(0)
with (root / 'aufrufe.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(a) + '\n')
szenen = json.loads((root / 'szenen.json').read_text(encoding='utf-8'))
if a[0] in ('search', '--version'):
    cfg = json.loads((root / 'e2.json').read_text())
    if a[0] == '--version':
        code = cfg.get('version_code', 0)
        print('v1.30.999')
    else:
        count = root / 'search-count.txt'
        n = int(count.read_text()) if count.exists() else 0
        codes = cfg.get('search', [0])
        code = codes[min(n, len(codes)-1)]
        count.write_text(str(n+1))
        print('search-result')
    sys.exit(code if code < 2**31 else code - 2**32)
id = a[a.index('--id') + 1]
s = szenen.get(id, {})
state = root / (id + '.da')
if a[0] == 'list':
    code = s.get('list', 0 if state.exists() else 0x8A150014)
    if code == 0:
        text = 'Name\u00a0' + s.get('spalte', id) + '\u00a01.0  winget\n'
        sys.stdout.buffer.write(text.encode('utf-8'))
else:
    versuch = root / (id + '.versuch')
    n = int(versuch.read_text()) if versuch.exists() else 0
    codes = s.get('install', [0])
    code = codes[min(n, len(codes)-1)]
    versuch.write_text(str(n+1))
    if code in (0, 0x8A150061, 0x8A150109, 0x8A15010B):
        state.touch()
        if id == 'Python.Python.3.12' and s.get('python_da', True):
            (root / 'python-hkcu.json').write_text(json.dumps({'ExecutablePath': str(root / 'python.cmd')}))
        if 'probe_ort' in s and s['probe_ort'] != 'normal':
            ort = s['probe_ort']
            ziel = root / ('local/Microsoft/WinGet/Links' if ort == 'portable' else ort)
            ziel.mkdir(parents=True, exist_ok=True)
            (root / 'bin/gh.cmd').rename(ziel / 'gh.cmd')
            if ort != 'portable':
                (root / (ort + '-path.txt')).write_text(str(ziel), encoding='utf-8')
sys.exit(code if code < 2**31 else code - 2**32)
"""

@pytest.fixture(scope='session')
def venv_vorlage(tmp_path_factory):
    ziel = tmp_path_factory.mktemp('ks-venv-attrappe') / 'python.exe'
    # V2: Eine .NET-Exe pro Sitzung, einzelne Tests bekommen eine Kopie.
    typ = (r'public class Probe { public static int Main(string[] a) { '
           r'var p = new System.Diagnostics.ProcessStartInfo(); '
           f'p.FileName = @"{sys.executable}"; '
           r'p.UseShellExecute = false; '
           r'var f = System.IO.Path.Combine(System.Environment.GetEnvironmentVariable("FAKE_ROOT"), "python_ks.py"); '
           r'p.Arguments = "\"" + f + "\" " + string.Join(" ", System.Array.ConvertAll(a, x => "\"" + x + "\"")); '
           r'var c = System.Diagnostics.Process.Start(p); c.WaitForExit(); return c.ExitCode; } }')
    r = subprocess.run([PS, '-NoProfile', '-NonInteractive', '-Command',
        f"Add-Type -TypeDefinition '{typ}' -OutputAssembly '{ziel}' -OutputType ConsoleApplication"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    assert r.returncode == 0, r.stdout + r.stderr
    return ziel


@pytest.fixture
def welt(tmp_path, venv_vorlage):
    assert PS is not None, 'Windows PowerShell 5.1 erforderlich'
    bin = tmp_path / 'bin'
    bin.mkdir()
    fake = tmp_path / 'winget_fake.py'
    fake.write_text(FAKE, encoding='ascii')
    winget = bin / 'winget.cmd'
    winget.write_text(f'@"{sys.executable}" "{fake}" %*\n@exit /b %errorlevel%\n', encoding='ascii')
    for name in ['git', 'gh', 'gitleaks', 'claude']:
        (bin / f'{name}.cmd').write_text(
            f'@echo {name} %*>>"{tmp_path / "proben.txt"}"\n@exit /b 0\n', encoding='ascii')
    (tmp_path / 'python.cmd').write_text(
        f'@echo %*>>"{tmp_path / "python-proben.txt"}"\n@echo 3.12.10\n@exit /b 0\n', encoding='ascii')
    with zipfile.ZipFile(tmp_path / 'modul-vorrat.zip', 'w') as paket:
        for name in E2_FILES:
            paket.writestr(name.replace('\\', '/'), 'test-module-file')
    driver = tmp_path / 'treiber.ps1'
    driver.write_text(r"""
param([string]$Skript, [string]$Soll, [string]$Winget, [string]$Bin)
$ErrorActionPreference = 'Stop'
$env:Path = $Bin
$FensterPfad = Join-Path $env:FAKE_ROOT 'fenster-path.txt'
if (Test-Path -LiteralPath $FensterPfad) { $env:Path = Get-Content -LiteralPath $FensterPfad -Raw }
# V4: UNC-Quelle nur an der Dateisystem-Grenze darstellen, nie Netz anfassen.
if (Test-Path -LiteralPath (Join-Path $env:FAKE_ROOT 'unc-quelle')) {
    function Split-Path {
        param([string]$Path, [switch]$Parent)
        if ($Path -eq (Join-Path $env:FAKE_ROOT 'quelle\scripts')) { return '\\server\freigabe\quelle' }
        Microsoft.PowerShell.Management\Split-Path @PSBoundParameters
    }
    function Test-Path {
        param([string]$LiteralPath, [string]$PathType)
        if ($LiteralPath -like '\\server\*') { return ($LiteralPath -like '*integrity_check.py') }
        Microsoft.PowerShell.Management\Test-Path @PSBoundParameters
    }
}
# Nur die zwei Umgebungs-Registry-Zweige ersetzen, kein Produkt-Schutz ersetzt.
function Get-ItemProperty {
    param([string]$LiteralPath, [string]$Name, [string]$ErrorAction)
    if ($LiteralPath -like '*Software\Python\PythonCore\3.12\InstallPath') {
        $Art = if ($LiteralPath.StartsWith('HKCU:')) { 'hkcu' } else { 'hklm' }
        $Datei = Join-Path $env:FAKE_ROOT ('python-' + $Art + '.json')
        if (Test-Path -LiteralPath $Datei) {
            return (Get-Content -LiteralPath $Datei -Raw | ConvertFrom-Json)
        }
        throw [System.Management.Automation.ItemNotFoundException]::new('Testschluessel fehlt')
    }
    if ($LiteralPath -notin @(
        'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment',
        'HKCU:\Environment')) { throw 'Fremder Registry-Zugriff im Test' }
    $Art = if ($LiteralPath.StartsWith('HKLM:')) { 'machine' } else { 'user' }
    $Datei = Join-Path $env:FAKE_ROOT ($Art + '-path.txt')
    $Pfad = if (Test-Path -LiteralPath $Datei) { Get-Content -LiteralPath $Datei -Raw -Encoding UTF8 } else { $Bin }
    return [pscustomobject]@{Path=$Pfad}
}
# V4: Dateisystem-Grenze; reproduzierbarer Zugriffsfehler ohne Host-ACL-Aenderung.
function Get-ChildItem {
    [CmdletBinding()]
    param([string]$LiteralPath, [string]$Filter, [switch]$File, [switch]$Recurse, [switch]$Force)
    if (Test-Path -LiteralPath (Join-Path $env:FAKE_ROOT 'ordner-unlesbar')) {
        $Fehler = [System.Management.Automation.ErrorRecord]::new(
            [System.UnauthorizedAccessException]::new('Ordner gesperrt: unlesbar'),
            'TestZugriff', [System.Management.Automation.ErrorCategory]::PermissionDenied,
            (Join-Path $LiteralPath 'unlesbar'))
        $PSCmdlet.WriteError($Fehler)
    }
    Microsoft.PowerShell.Management\Get-ChildItem @PSBoundParameters
}
# Absichtlich nicht UTF-8: das Produkt muss gelesenes UTF-8 selbst behandeln.
if (-not $env:FAKE_OHNE_KONSOLE) {
    [Console]::OutputEncoding = [System.Text.Encoding]::GetEncoding(437)
} else {
    # DETACHED_PROCESS beendet PS5.1 hier vor dem ersten Skript-Befehl (Exit 0).
    # Ehrlicher Ersatz: die echte Konsole nach dem Host-Start abtrennen.
    Add-Type -TypeDefinition 'using System.Runtime.InteropServices; public class TestKonsole { [DllImport("kernel32.dll")] public static extern bool FreeConsole(); [DllImport("kernel32.dll")] public static extern uint GetConsoleCP(); }'
    if (-not [TestKonsole]::FreeConsole()) { throw 'FreeConsole fehlgeschlagen' }
    if ([TestKonsole]::GetConsoleCP() -ne 0) { throw 'Konsole noch vorhanden' }
    function Write-Host([string]$Object) {
        Add-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'host.txt') -Value $Object -Encoding UTF8
    }
}
# E2: nur Systemgrenzen ersetzen, niemals echte Downloads/Appx/Reparaturen.
$global:E2 = Get-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'e2.json') -Raw | ConvertFrom-Json
function Write-E2([string]$Art, $Argumente) {
    @{art=$Art; argumente=@($Argumente)} | ConvertTo-Json -Compress -Depth 5 |
        Add-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'e2.jsonl') -Encoding UTF8
}
function Add-AppxPackage {
    param([switch]$RegisterByFamilyName, [string]$MainPackage, [string]$ErrorAction)
    Write-E2 'register' @([bool]$RegisterByFamilyName, $MainPackage)
    if ($global:E2.register -in @('find', 'throw_find')) {
        Copy-Item (Join-Path $env:FAKE_ROOT 'winget-vorrat.cmd') (Join-Path $Bin 'winget.cmd')
    }
    if ($global:E2.register -in @('throw', 'throw_find')) { throw 'register-testfehler' }
}
function Get-AppxPackage {
    param([string]$Name, [string]$ErrorAction)
    Write-E2 'package' @($Name)
    if (Test-Path -LiteralPath (Join-Path $env:FAKE_ROOT 'repaired')) {
        if ($Name -eq $global:E2.publisher_name) {
            if ($global:E2.publisher -eq 'throw') { throw 'publisher-query-testfehler' }
            if ($global:E2.publisher -eq 'missing') { return }
            return [pscustomobject]@{Publisher=$global:E2.publisher}
        }
        return [pscustomobject]@{Publisher='CN=Microsoft Corporation, O=Microsoft Corporation'}
    }
    if ($global:E2.package -eq 'throw') { throw 'package-testfehler' }
    if ($global:E2.package -eq 'present') {
        return [pscustomobject]@{Version='99.0.0'; Publisher='CN=Microsoft Corporation, O=Microsoft Corporation'}
    }
}
function Invoke-WebRequest {
    param([switch]$UseBasicParsing, [string]$Uri, [string]$OutFile, [string]$ErrorAction)
    Write-E2 'download' @($Uri, $ProgressPreference)
    if ($global:E2.zip_kaputt) {
        Set-Content -LiteralPath $OutFile -Value 'not-a-zip' -Encoding ASCII
    } else {
        Copy-Item -LiteralPath (Join-Path $env:FAKE_ROOT 'modul-vorrat.zip') -Destination $OutFile
    }
}
function Get-FileHash {
    param([string]$LiteralPath, [string]$Algorithm, [string]$ErrorAction)
    Write-E2 'hash' @($Algorithm)
    if (Test-Path -LiteralPath (Join-Path (Split-Path $LiteralPath -Parent) 'modul')) {
        throw 'Modul vor Pruefsumme entpackt'
    }
    return [pscustomobject]@{Hash=$global:E2.hash}
}
function Expand-Archive {
    param([string]$LiteralPath, [string]$DestinationPath, [string]$ErrorAction)
    Write-E2 'expand' @($DestinationPath)
    throw 'ArchiveResources.psd1 fehlt: Expand-Archive darf nicht benutzt werden'
}
function Get-AuthenticodeSignature {
    param([string]$LiteralPath, [string]$ErrorAction)
    if (-not (Test-Path -LiteralPath $LiteralPath -PathType Leaf)) {
        throw 'Signatur vor Entpacken angefragt'
    }
    if ($LiteralPath.EndsWith('Microsoft.WinGet.Client.psd1')) {
        Write-E2 'extracted' @((Split-Path $LiteralPath -Parent))
    }
    Write-E2 'signature' @($LiteralPath)
    $Status = 'Valid'; $Subject = 'CN=Microsoft Corporation, O=Microsoft Corporation'
    if ($global:E2.bad_file -and $LiteralPath.EndsWith($global:E2.bad_file)) {
        $Status = $global:E2.signature_status; $Subject = $global:E2.subject
    }
    return [pscustomobject]@{Status=$Status; SignerCertificate=[pscustomobject]@{Subject=$Subject}}
}
function Import-Module {
    param([string]$Name, [switch]$Global, [string]$ErrorAction)
    Write-E2 'import' @($Name, [bool]$Global)
}
function Repair-WinGetPackageManager {
    param([string]$Version, [switch]$Latest, [string]$ErrorAction)
    Write-E2 'repair' @($Version, [bool]$Latest, $env:Path)
    if ($global:E2.repair -eq 'throw') { throw 'repair-testfehler' }
    New-Item -ItemType File -Path (Join-Path $env:FAKE_ROOT 'repaired') | Out-Null
    if ($global:E2.repair -eq 'remove') {
        Move-Item (Join-Path $Bin 'winget.cmd') (Join-Path $env:FAKE_ROOT 'winget-entfernt.cmd')
    } elseif ($global:E2.repair -ne 'missing') {
        Copy-Item (Join-Path $env:FAKE_ROOT 'winget-vorrat.cmd') (Join-Path $Bin 'winget.cmd') -Force
    }
}
# PSVersionTable ist Constant/AllScope; nur das Ausgabefeld an der Host-Grenze ersetzen.
$EditionVorher = $PSVersionTable.PSEdition
if ($global:E2.edition -eq 'Core') {
    $PSVersionTable.PSEdition = 'Core'
}
if ($global:E2.search_throw) {
    function Get-Command {
        param([string]$Name, [string]$CommandType, [string]$ErrorAction)
        if ($Name -eq 'winget') { return [pscustomobject]@{Source=(Join-Path $env:FAKE_ROOT 'winget-throw.ps1')} }
        Microsoft.PowerShell.Core\Get-Command @PSBoundParameters
    }
}
if ($env:FAKE_ENGLISH) {
    [Threading.Thread]::CurrentThread.CurrentUICulture = [Globalization.CultureInfo]::GetCultureInfo('en-US')
    [Threading.Thread]::CurrentThread.CurrentCulture = [Globalization.CultureInfo]::GetCultureInfo('en-US')
    try { Microsoft.PowerShell.Core\Get-Command -Name ks-e2-language-probe-missing -ErrorAction Stop | Out-Null }
    catch { $_.Exception.Message | Set-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'sprache.txt') -Encoding UTF8 }
}
$Aufruf = @{Soll=$Soll}
if ($Winget) { $Aufruf.Winget = $Winget }
$Vorher = [Console]::OutputEncoding.CodePage
$Hive = [IntPtr]::Zero
if ($global:E2.registry_sandbox) {
    # Win32-Doku RegLoadAppKeyW: fehlende Datei erzeugt einen leeren App-Hive.
    # REG_PROCESS_APPKEY=1, KEY_ALL_ACCESS=0xF003F; kein echter HKCU-Schluessel.
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class E2Registry {
    [DllImport("advapi32.dll", CharSet=CharSet.Unicode)]
    public static extern int RegLoadAppKey(string file, out IntPtr key, int access, int options, int reserved);
    [DllImport("advapi32.dll")]
    public static extern int RegOverridePredefKey(IntPtr key, IntPtr replacement);
    [DllImport("advapi32.dll")]
    public static extern int RegCloseKey(IntPtr key);
}
'@
    $Status = [E2Registry]::RegLoadAppKey((Join-Path $env:FAKE_ROOT 'user.hive'), [ref]$Hive, 0xF003F, 1, 0)
    if ($Status -ne 0) { throw "RegLoadAppKey: $Status" }
    $Status = [E2Registry]::RegOverridePredefKey([IntPtr](-2147483647), $Hive)
    if ($Status -ne 0) { [E2Registry]::RegCloseKey($Hive) | Out-Null; throw "RegOverridePredefKey: $Status" }
    # PS-Provider neu oeffnen, damit kein vor der Umlenkung geoeffneter Griff bleibt.
    Remove-PSDrive HKCU
    New-PSDrive -Name HKCU -PSProvider Registry -Root HKEY_CURRENT_USER | Out-Null
    $Key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
    try { $Key.SetValue('Path', 'e2-isolated-user-path') } finally { $Key.Dispose() }
    if ([Environment]::GetEnvironmentVariable('Path', 'User') -cne 'e2-isolated-user-path' -or
        (Microsoft.PowerShell.Management\Get-ItemProperty -LiteralPath 'HKCU:\Environment').Path -cne 'e2-isolated-user-path') {
        throw 'Benutzer-PATH nicht isoliert'
    }
}
try {
    if (Test-Path -LiteralPath (Join-Path $env:FAKE_ROOT 'stderr-host')) {
        # PS5.1-Systemgrenze: native stderr als ErrorRecord unter Stop.
        & $Skript @Aufruf 2>&1 | ForEach-Object { $_ }
    } else {
        & $Skript @Aufruf
    }
    $Code = $LASTEXITCODE
} finally {
    if ($Hive -ne [IntPtr]::Zero) {
        try {
            $Unveraendert = [Environment]::GetEnvironmentVariable('Path', 'User') -ceq 'e2-isolated-user-path'
            $Unveraendert | Set-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'user-path-unveraendert.txt') -Encoding ASCII
        } finally {
            Remove-PSDrive HKCU
            $Status = [E2Registry]::RegOverridePredefKey([IntPtr](-2147483647), [IntPtr]::Zero)
            [E2Registry]::RegCloseKey($Hive) | Out-Null
            if ($Status -ne 0) { throw "HKCU wiederherstellen: $Status" }
        }
    }
    $PSVersionTable.PSEdition = $EditionVorher
    # Nur die vom Test selbst erfundenen Werte vergleichen, niemals echte Tokens.
    $Gleich = $true
    foreach ($Name in @('GH_TOKEN', 'GITHUB_TOKEN')) {
        if ($env:FAKE_TEST_TOKENS -split ',' -contains $Name) {
            if ([Environment]::GetEnvironmentVariable($Name) -cne ('invented-test-value-' + $Name)) { $Gleich = $false }
        }
    }
    $Gleich | Set-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'tokens-unveraendert.txt') -Encoding ASCII
    $env:Path | Set-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'prozess-path.txt') -Encoding UTF8
    @($Vorher, [Console]::OutputEncoding.CodePage) | ConvertTo-Json |
        Set-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'kodierung.json') -Encoding ASCII
}
exit $Code
""", encoding='ascii')
    return SimpleNamespace(root=tmp_path, bin=bin, winget=winget, driver=driver, venv_vorlage=venv_vorlage)


def umgebung_ohne_tokens():
    # Erst Namen filtern, dann Werte lesen: keine echten Token-Werte kopieren.
    return {k: os.environ[k] for k in os.environ if k not in ('GH_TOKEN', 'GITHUB_TOKEN')}


def lauf(welt, ids=None, szenen=None, roh=None, winget=None, direkt=False, ohne_konsole=False,
         automatisch=False, e2=None, tokens=None):
    ids = IDS if ids is None else ids
    soll = welt.root / 'soll.json'
    daten = {'_schema': 1, 'schichten': {
        'grund': {'programme': [{'id': 'programm:' + id, 'soll': 'vorhanden'} for id in ids]},
        'verbund': {'programme': [{'id': 'programm:FingerWeg'}]}}}
    soll.write_text(json.dumps(daten) if roh is None else roh, encoding='utf-8')
    (welt.root / 'szenen.json').write_text(json.dumps(szenen or {}), encoding='utf-8')
    cfg = dict(register='find', package='empty', repair='ok', search=[0], version_code=0,
               hash=E2_HASH, bad_file='', signature_status='Valid',
               subject='CN=Microsoft Corporation', publisher='CN=Microsoft Corporation, O=Microsoft Corporation',
               edition='Desktop', search_throw=False, registry_sandbox=False,
               publisher_name='Microsoft.DesktopAppInstaller', zip_kaputt=False)
    cfg.update(e2 or {})
    (welt.root / 'e2.json').write_text(json.dumps(cfg), encoding='ascii')
    if not (welt.root / 'winget-vorrat.cmd').exists():
        shutil.copyfile(welt.winget, welt.root / 'winget-vorrat.cmd')
    # H5: Nie aus dem Arbeitsstand starten oder einen echten KS-Ort erben.
    quelle = welt.quelle if hasattr(welt, 'quelle') else welt.root / 'quelle'
    (quelle / 'scripts').mkdir(parents=True, exist_ok=True)
    skript = quelle / 'scripts/ks_einrichten.ps1'
    shutil.copyfile(SKRIPT, skript)
    profil = welt.root / 'profil'
    profil.mkdir(exist_ok=True)
    # Keine echten Token-Werte lesen oder erben, nur Namen filtern.
    geerbt = umgebung_ohne_tokens()
    env = dict(geerbt, PATH=str(welt.bin), FAKE_ROOT=str(welt.root), LOCALAPPDATA=str(welt.root / 'local'),
               TEMP=str(welt.root), TMP=str(welt.root), USERPROFILE=str(profil),
               PIP_NO_INDEX='1', PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_CONFIG_FILE=os.devnull,
               GIT_CONFIG_GLOBAL=str(welt.root / 'git-global.test'), GIT_CONFIG_NOSYSTEM='1')
    env.update(tokens or {})  # Ausschliesslich erfundene Testwerte.
    env['FAKE_TEST_TOKENS'] = ','.join(tokens or {})
    env.pop('KS_SYSTEM_ORT', None)
    if hasattr(welt, 'ks_ort'):
        env['KS_SYSTEM_ORT'] = str(welt.ks_ort)
    argumente = [PS, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File',
        str(welt.driver), '-Skript', str(skript), '-Soll', str(soll),
        '-Bin', str(welt.bin)]
    if not automatisch:
        argumente += ['-Winget', str(welt.winget if winget is None else winget)]
    if ohne_konsole:
        env['FAKE_OHNE_KONSOLE'] = '1'
        r = subprocess.run(argumente, cwd=welt.root, env=env, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=120, **verborgen_kwargs())
        kodierung = json.loads((welt.root / 'kodierung.json').read_text())
        assert kodierung[0] == kodierung[1], kodierung
        r.stdout = (welt.root / 'host.txt').read_text(encoding='utf-8-sig')
        r.stderr = r.stderr.decode('utf-8', errors='replace')
        return r
    if direkt:
        # Eine echte Datei erbt der native Prozess nur ohne PowerShell-Leitung.
        ausgabe = welt.root / 'fenster.txt'
        with ausgabe.open('wb') as datei:
            r = subprocess.run(argumente, cwd=welt.root, env=env, stdin=subprocess.DEVNULL,
                stdout=datei, stderr=subprocess.PIPE, timeout=120, **verborgen_kwargs())
        assert json.loads((welt.root / 'kodierung.json').read_text()) == [437, 437]
        r.stdout = ausgabe.read_text(encoding='cp437', errors='replace')
        r.stderr = r.stderr.decode('utf-8', errors='replace')
        return r
    r = subprocess.run(argumente, cwd=welt.root, env=env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, errors='replace', timeout=120, **verborgen_kwargs())
    assert json.loads((welt.root / 'kodierung.json').read_text()) == [437, 437]
    if env.get('FAKE_ENGLISH'):
        assert 'is not recognized' in (welt.root / 'sprache.txt').read_text(encoding='utf-8-sig')
    return r


def aufrufe(welt, art=None, id=None):
    p = welt.root / 'aufrufe.jsonl'
    a = [json.loads(z) for z in p.read_text(encoding='utf-8').splitlines()] if p.exists() else []
    return [x for x in a if (art is None or x[0] == art) and (id is None or id in x)]


def proben(welt):
    p = welt.root / 'proben.txt'
    return p.read_text(encoding='ascii').splitlines() if p.exists() else []


def test_vorhandenes_wird_nicht_installiert(welt):
    r = lauf(welt, szenen={id: {'list': 0} for id in IDS})
    assert r.returncode == 0, r.stdout + r.stderr
    assert not aufrufe(welt, 'install') and len(proben(welt)) == 4
    assert 'vorhanden' in r.stdout and 'schon da' in r.stdout
    assert 'gh auth login' in r.stdout and 'Anmeldung in Claude Code' in r.stdout
    for a in aufrufe(welt):
        assert '--scope' not in a
        assert a[-4:] == ['--source', 'winget', '--accept-source-agreements', '--disable-interactivity']


@pytest.mark.parametrize('ort', ['normal', 'machine', 'user', 'portable'])
def test_erster_versuch_nur_fuer_konto(welt, ort):
    # Neu gegen Bestands-Abgleich: Installation und danach frischer Registry-/Links-Pfad.
    r = lauf(welt, ['GitHub.cli'], {'GitHub.cli': {'probe_ort': ort}})
    assert r.returncode == 0, r.stdout + r.stderr
    a, = aufrufe(welt, 'install')
    assert a == ['install', '--id', 'GitHub.cli', '--exact', '--source', 'winget', '--no-upgrade',
        '--scope', 'user', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity']
    assert 'GitHub.cli | installiert |' in r.stdout and proben(welt) == ['gh --version']


def _zweiter(welt, code):
    r = lauf(welt, ['GitHub.cli'], {'GitHub.cli': {'install': [code, 0]}})
    assert r.returncode == 0, r.stdout + r.stderr
    a, b = aufrufe(welt, 'install')
    assert a[a.index('--scope')+1] == 'user'
    assert b == a[:a.index('--scope')] + a[a.index('--scope')+2:]
    assert 'zweiter Versuch' in r.stdout and f'0x{code:08X}' in r.stdout


def test_zweiter_versuch_nur_nach_kein_passender_installer(welt):
    _zweiter(welt, 0x8A150010)


def test_anderer_fehlschlag_genau_ein_zweiter_versuch(welt):
    _zweiter(welt, 27)


@pytest.mark.parametrize('code,text', [(0x8A15010C, 'Administrator-Abfrage abgelehnt'),
    (0x8A150006, 'Installer gescheitert oder Administrator-Abfrage abgebrochen'),
    (0x800704C7, 'Administrator-Abfrage abgelehnt')])
def test_abgelehnte_abfrage_fragt_nicht_noch_einmal(welt, code, text):
    r = lauf(welt, ['GitHub.cli', 'Gitleaks.Gitleaks'], {'GitHub.cli': {'install': [code]}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install', 'GitHub.cli')) == 1
    assert len(aufrufe(welt, 'install', 'Gitleaks.Gitleaks')) == 1
    assert text in r.stdout and f'0x{code:08X}' in r.stdout
    assert 'GitHub.cli | fehler |' in r.stdout


def test_install_meldet_schon_da(welt):
    r = lauf(welt, ['GitHub.cli'], {'GitHub.cli': {'install': [0x8A150061]}})
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install')) == 1 and proben(welt) == ['gh --version']
    assert 'vorhanden' in r.stdout and 'schon da' in r.stdout


def test_beide_versuche_scheitern_naechste_zeile_laeuft(welt):
    r = lauf(welt, ['GitHub.cli', 'Gitleaks.Gitleaks'], {'GitHub.cli': {'install': [7, 9]}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install', 'GitHub.cli')) == 2
    assert proben(welt) == ['gitleaks version']
    assert 'Versuch 1: 7' in r.stdout and 'Versuch 2: 9' in r.stdout


@pytest.mark.parametrize('code,spalte', [(7, 'GitHub.cli'), (0, 'GitHub.cliExtra')])
def test_list_mit_anderem_exit_ist_fehler(welt, code, spalte):
    r = lauf(welt, ['GitHub.cli'], {'GitHub.cli': {'list': code, 'spalte': spalte}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert not aufrufe(welt, 'install') and not proben(welt)
    assert 'GitHub.cli | fehler |' in r.stdout


def test_zweiter_aufruf_installiert_nichts(welt):
    r = lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    vorher = aufrufe(welt)
    r = lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    nachher = aufrufe(welt)[len(vorher):]
    assert len(nachher) == 5 and sum(a[0] == 'list' for a in nachher) == 4
    assert [a for a in nachher if a[0] != 'list'] == [E2_SEARCH]
    assert len(proben(welt)) == 8


def test_unbekannte_id_bricht_vorher_ab(welt):
    r = lauf(welt, ['GitHub.cli', 'Unbekannt.Paket'])
    assert r.returncode == 2, r.stdout + r.stderr
    assert not aufrufe(welt) and not proben(welt)
    assert 'Fehler:' in r.stdout


def test_verbund_wird_nie_angefasst(welt):
    r = lauf(welt, ['GitHub.cli'])
    assert r.returncode == 0, r.stdout + r.stderr
    assert [a for a in aufrufe(welt) if a[0] == 'search'] == [E2_SEARCH]
    assert all(a[a.index('--id')+1] == 'GitHub.cli' for a in aufrufe(welt) if a[0] != 'search')


@pytest.mark.parametrize('vorhanden', [False, True])
def test_installiert_aber_startet_nicht(welt, vorhanden):
    (welt.bin / 'gh.cmd').write_text('@exit /b 9\n', encoding='ascii')
    r = lauf(welt, ['GitHub.cli'], {'GitHub.cli': {'list': 0}} if vorhanden else {})
    assert r.returncode == 1, r.stdout + r.stderr
    assert 'GitHub.cli | fehler |' in r.stdout and 'startet nicht' in r.stdout


PYTHON = 'Python.Python.3.12'


def python_registry(welt, hive='hkcu', wert='ExecutablePath', pfad=None):
    (welt.root / f'python-{hive}.json').write_text(
        json.dumps({wert: str(welt.root / 'python.cmd' if pfad is None else pfad)}), encoding='utf-8')


@pytest.mark.parametrize('hive,wert', [('hkcu', 'ExecutablePath'), ('hklm', 'ExecutablePath'),
                                      ('hkcu', '(default)'), ('hklm', '(default)')])
def test_python_laeuft_schon(welt, hive, wert):
    pfad = welt.root / 'python.cmd'
    if wert == '(default)':
        pfad = welt.root / 'installation'
        pfad.mkdir()
        # Defaultwert nennt einen Ordner: dafuer eine reine .NET-Exe-Attrappe,
        # kein kopierter Interpreter mit Zugriff auf echte Python-Installationen.
        quelle = 'public class Probe { public static void Main() { System.Console.WriteLine("3.12.10"); } }'
        exe = str(pfad / 'python.exe').replace("'", "''")
        gebaut = subprocess.run([PS, '-NoProfile', '-NonInteractive', '-Command',
            f"Add-Type -TypeDefinition '{quelle}' -OutputAssembly '{exe}' -OutputType ConsoleApplication"],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
        assert gebaut.returncode == 0, gebaut.stdout + gebaut.stderr
    python_registry(welt, hive, wert, pfad)
    r = lauf(welt, [PYTHON])
    assert r.returncode == 0, r.stdout + r.stderr
    assert aufrufe(welt) == [E2_SEARCH] and 'vorhanden' in r.stdout


@pytest.mark.parametrize('code', [0, 0x8A150061])
def test_python_exit_null_aber_probe_scheitert(welt, code):
    (welt.root / 'python.cmd').write_text('@exit /b 9\n', encoding='ascii')
    python_registry(welt)  # Scheiternde Vorprobe darf die Installation nicht verhindern.
    log_alt = welt.root / 'Python.Python.3.12.alt.log'
    log_alt.touch()
    os.utime(log_alt, (1, 1))
    log = welt.root / 'Python.Python.3.12.neu.log'
    log.touch()
    r = lauf(welt, [PYTHON], {PYTHON: {'install': [code]}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install')) == 1
    assert 'Probe:' in r.stdout and '9' in r.stdout and str(log) in r.stdout
    assert 'Versuch 2: -' in r.stdout and str(log_alt) not in r.stdout


def test_python_schon_da_mit_laufender_probe(welt):
    r = lauf(welt, [PYTHON], {PYTHON: {'install': [0x8A150061]}})
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install')) == 1
    assert 'vorhanden' in r.stdout and 'schon da' in r.stdout


def test_python_anderer_exit_wird_gemeldet(welt):
    r = lauf(welt, [PYTHON], {PYTHON: {'install': [7, 9]}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert 'Versuch 1: 7' in r.stdout and 'Versuch 2: 9' in r.stdout
    assert 'Probe:' in r.stdout and 'kein Python-Installer-Protokoll gefunden' in r.stdout


@pytest.mark.parametrize('code', [0x8A150010, 27])
def test_python_zweiter_versuch_nach_regel_e3(welt, code):
    r = lauf(welt, [PYTHON], {PYTHON: {'install': [code, 0]}})
    assert r.returncode == 0, r.stdout + r.stderr
    a, b = aufrufe(welt, 'install')
    assert a[a.index('--scope') + 1] == 'user'
    assert b == a[:a.index('--scope')] + a[a.index('--scope') + 2:]
    assert 'zweiter Versuch' in r.stdout and f'0x{code:08X}' in r.stdout
    assert r.stdout.index('20 Minuten') < r.stdout.index('zweiter Versuch')
    assert 'Fenster offen' in r.stdout


@pytest.mark.parametrize('code', [0x8A15010C, 0x8A150006, 0x800704C7])
def test_python_abgelehnt_genau_ein_install(welt, code):
    r = lauf(welt, [PYTHON], {PYTHON: {'install': [code]}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install')) == 1
    assert f'0x{code:08X}' in r.stdout and f'{PYTHON} | fehler |' in r.stdout
    assert 'Probe:' in r.stdout and 'kein Python-Installer-Protokoll gefunden' in r.stdout


@pytest.mark.parametrize('ids', [[PYTHON, *IDS], [IDS[0], PYTHON, *IDS[1:]]])
def test_python_install_ist_letzter_aufruf(welt, ids):
    r = lauf(welt, ids)
    assert r.returncode == 0, r.stdout + r.stderr
    assert aufrufe(welt)[-1][0:3] == ['install', '--id', PYTHON]
    assert (welt.root / 'python-proben.txt').exists()
    assert 'import venv, ensurepip' in (welt.root / 'python-proben.txt').read_text()


def test_python_fehler_nach_allen_anderen(welt):
    r = lauf(welt, [PYTHON, *IDS], {PYTHON: {'install': [0], 'python_da': False}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert [a[2] for a in aufrufe(welt, 'install')] == [IDS[1], IDS[2], IDS[3], IDS[0], PYTHON]
    assert len(proben(welt)) == 4 and f'{PYTHON} | fehler |' in r.stdout


def test_store_platzhalter_zaehlt_nicht(welt):
    store = welt.root / 'WindowsApps'
    store.mkdir()
    fake = store / 'python.cmd'
    shutil.copyfile(welt.root / 'python.cmd', fake)
    python_registry(welt, pfad=fake)
    r = lauf(welt, [PYTHON])
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install')) == 1
    assert len((welt.root / 'python-proben.txt').read_text().splitlines()) == 1


@pytest.mark.parametrize('fall', ['falsche_version', 'datei_fehlt', 'module_fehlen', 'hkcu_defekt_hklm_gut'])
def test_python_registry_probe_entscheidet(welt, fall):
    # Fehler gegen test_python_laeuft_schon: eine Registry-Zeile allein reicht nie.
    python_registry(welt)
    if fall == 'datei_fehlt':
        python_registry(welt, pfad=welt.root / 'fehlt.exe')
    elif fall == 'falsche_version':
        (welt.root / 'python.cmd').write_text('@echo 3.13.10\n@exit /b 0\n', encoding='ascii')
    elif fall == 'module_fehlen':
        (welt.root / 'python.cmd').write_text('@echo ModuleNotFoundError: ensurepip\n@exit /b 1\n', encoding='ascii')
    else:
        python_registry(welt, pfad=welt.root / 'fehlt.exe')
        python_registry(welt, hive='hklm')
    r = lauf(welt, [PYTHON])
    if fall == 'hkcu_defekt_hklm_gut':
        assert r.returncode == 0, r.stdout + r.stderr
        assert aufrufe(welt) == [E2_SEARCH]
    else:
        assert len(aufrufe(welt, 'install')) == 1
        assert r.returncode == (0 if fall == 'datei_fehlt' else 1), r.stdout + r.stderr
        if fall != 'datei_fehlt':
            assert 'Probe:' in r.stdout
            assert ('3.13.10' if fall == 'falsche_version' else 'ensurepip') in r.stdout


def test_installer_protokoll_im_winget_ordner(welt):
    # Gegen TEMP-Test: winget-Ort hat Vorrang auch vor einem neueren TEMP-Log.
    diag = welt.root / 'local/Packages/Microsoft.DesktopAppInstaller_8wekyb3d8bbwe/LocalState/DiagOutputDir'
    diag.mkdir(parents=True)
    log = diag / 'Python.Python.3.12.installer.log'
    log.touch()
    os.utime(log, (1, 1))
    temp_log = welt.root / 'Python.Python.3.12.temp.log'
    temp_log.touch()
    r = lauf(welt, [PYTHON], {PYTHON: {'install': [7, 9]}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert str(log) in r.stdout and str(temp_log) not in r.stdout


@pytest.mark.parametrize('code', [0, 9])
def test_python_warnung_auf_stderr_ist_kein_fehler(welt, code):
    # Gegen laufende Probe: stderr darf stdout nicht ersetzen oder den Aufruf abbrechen.
    (welt.root / 'python.cmd').write_text(
        f'@echo warnung-eins 1>&2\n@echo warnung-zwei 1>&2\n@echo 3.12.10\n@exit /b {code}\n', encoding='ascii')
    python_registry(welt)
    r = lauf(welt, [PYTHON], {PYTHON: {'install': [0]}})
    assert r.returncode == (0 if code == 0 else 1), r.stdout + r.stderr
    if code == 0:
        assert aufrufe(welt) == [E2_SEARCH], r.stdout + r.stderr
        assert f'{PYTHON} | vorhanden |' in r.stdout
    else:
        assert len(aufrufe(welt, 'install')) == 1
        assert 'warnung-eins' in r.stdout and 'warnung-zwei' in r.stdout
        assert '3.12.10' in r.stdout and 'Exit 9' in r.stdout


def test_protokoll_suche_ueberlebt_unlesbaren_ordner(welt):
    # Gegen reine TEMP-Suche: ein Zugriffsfehler darf lesbare Treffer nicht verdecken.
    (welt.root / 'ordner-unlesbar').touch()
    log = welt.root / 'Python.Python.3.12.lesbar.log'
    log.touch()
    r = lauf(welt, [PYTHON], {PYTHON: {'install': [7, 9]}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert str(log) in r.stdout and 'unlesbar' in r.stdout


@pytest.mark.parametrize('id', [PYTHON, 'GitHub.cli'])
@pytest.mark.parametrize('code', [0x8A150109, 0x8A15010A, 0x8A15010B])
@pytest.mark.parametrize('startet', [True, False])
def test_neustart_noetig_ist_kein_fehlschlag(welt, id, code, startet):
    # Gegen Exit-0/Abbruch-Tests: amtliche Neustart-Exits nie erneut installieren.
    if not startet:
        pfad = welt.root / 'python.cmd' if id == PYTHON else welt.bin / 'gh.cmd'
        pfad.write_text('@exit /b 9\n', encoding='ascii')
    r = lauf(welt, [id], {id: {'install': [code, 0]}})
    erfolg = code != 0x8A15010A and startet
    assert len(aufrufe(welt, 'install')) == 1, r.stdout + r.stderr
    assert r.returncode == (0 if erfolg else 1), r.stdout + r.stderr
    assert f'0x{code:08X}' in r.stdout and 'Neustart' in r.stdout
    if erfolg:
        assert f'{id} | installiert, Neustart noetig |' in r.stdout
    else:
        assert f'{id} | fehler |' in r.stdout
        assert 'nach dem Neustart' in r.stdout
    if id == 'GitHub.cli':
        assert bool(proben(welt)) == (code != 0x8A15010A and startet)
    elif code != 0x8A15010A and startet:
        assert (welt.root / 'python-proben.txt').exists()


@pytest.mark.parametrize('art', ['list', 'install', 'probe'])
def test_andere_native_warnung_ist_kein_fehler(welt, art):
    if art == 'probe':
        (welt.bin / 'gh.cmd').write_text('@echo warnung 1>&2\n@exit /b 0\n', encoding='ascii')
    else:
        fake = welt.root / 'winget_fake.py'
        fake.write_text(FAKE.replace("if a[0] == 'list':", "if a[0] == '" + art + "': print('warnung', file=sys.stderr)\nif a[0] == 'list':"), encoding='ascii')
    r = lauf(welt, ['GitHub.cli'])
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install')) == 1


def test_python_ohne_zusatz(welt):
    r = lauf(welt, [PYTHON])
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install')) == 1
    assert all('--custom' not in a and not any('InstallLauncherAllUsers' in x for x in a) for a in aufrufe(welt))


def test_alles_da_exit_null(welt):
    python_registry(welt)
    r = lauf(welt, [*IDS, PYTHON], {id: {'list': 0} for id in IDS})
    assert r.returncode == 0, r.stdout + r.stderr
    assert not aufrufe(welt, 'install') and len(proben(welt)) == 4


@pytest.mark.parametrize('name', ['git', 'gh', 'claude', 'winget'])
def test_zwei_treffer_im_pfad_ist_kein_fehler(welt, name):
    zweit = welt.root / 'zweiter-pfad'
    zweit.mkdir()
    # Erster Treffer muss laufen; der zweite wuerde mit 71 scheitern.
    (zweit / f'{name}.cmd').write_text('@exit /b 71\n', encoding='ascii')
    if name == 'claude':
        (welt.bin / name).write_text('nicht ausfuehrbarer npm-Begleiter', encoding='ascii')
    pfad = str(welt.bin) + ';' + str(zweit)
    (welt.root / 'machine-path.txt').write_text(pfad, encoding='utf-8')
    # Auch der initiale Suchpfad (winget) bekommt beide Treffer.
    welt.bin = Path(pfad)
    id = {'git': 'Git.Git', 'gh': 'GitHub.cli', 'claude': 'Anthropic.ClaudeCode', 'winget': 'GitHub.cli'}[name]
    r = lauf(welt, [id], winget='winget')
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install')) == 1 and len(proben(welt)) == 1


def test_git_angekuendigt_direkt_vor_python(welt):
    # E4 ersetzt den absichtlich offenen Python-Schritt durch eine echte Startprobe.
    r = lauf(welt, ['Git.Git', 'Python.Python.3.12', 'GitHub.cli', 'Anthropic.ClaudeCode'])
    assert r.returncode == 0, r.stdout + r.stderr
    assert [a[2] for a in aufrufe(welt, 'install')] == ['GitHub.cli', 'Anthropic.ClaudeCode', 'Git.Git', PYTHON]
    assert proben(welt) == ['gh --version', 'claude --version', 'git --version']
    assert r.stdout.index('Windows kann gleich nach dem Administrator fragen') < r.stdout.index('Git.Git | installiert') < r.stdout.index('Python.Python.3.12 |')
    assert 'Nein' in r.stdout and 'Rest' in r.stdout
    assert all('--custom' not in a for a in aufrufe(welt))


@pytest.mark.parametrize('fall', ['json', 'form', 'winget'])
def test_abbruch_vor_der_ersten_aktion(welt, fall):
    r = lauf(welt, roh='{' if fall == 'json' else ('{}' if fall == 'form' else None),
             winget=welt.root / 'fehlt.cmd' if fall == 'winget' else None)
    assert r.returncode == 2, r.stdout + r.stderr
    assert not aufrufe(welt) and not proben(welt)
    assert 'Fehler:' in r.stdout


@pytest.mark.parametrize('id', ['GitHub.cli', PYTHON])
def test_winget_schreibt_direkt_ins_fenster(welt, id):
    r = lauf(welt, [id], {id: {'install': [27, 0]}}, direkt=True)
    assert r.returncode == 0, r.stdout + r.stderr
    daten = [json.loads(z) for z in (welt.root / 'stdout.jsonl').read_text().splitlines()]
    installs = [z for z in daten if z['args'][0] == 'install']
    assert len(installs) == 2
    assert [z['type'] for z in installs] == [1, 1], installs


def test_startprobe_und_python_probe_ohne_leitung_oder_erklaert(welt):
    for name in ['git', 'gh', 'gitleaks', 'claude']:
        (welt.bin / f'{name}.cmd').write_text(
            f'@"{sys.executable}" "{welt.root / "winget_fake.py"}" --probe {name} %*\n@exit /b %errorlevel%\n',
            encoding='ascii')
    (welt.root / 'python.cmd').write_text(
        f'@"{sys.executable}" "{welt.root / "winget_fake.py"}" %*\n@exit /b %errorlevel%\n', encoding='ascii')
    r = lauf(welt, [*IDS, PYTHON], direkt=True)
    assert r.returncode == 0, r.stdout + r.stderr
    daten = [json.loads(z) for z in (welt.root / 'stdout.jsonl').read_text().splitlines()]
    probes = [z for z in daten if z['args'][0] == '--probe']
    assert len(probes) == 4
    assert [z['type'] for z in probes] == [1] * 4, probes
    for name in ['git', 'gh', 'gitleaks', 'claude']:
        # V7: ganze Zeile statt Teilstring; git darf nicht gitleaks treffen.
        zeilen = r.stdout.splitlines()
        assert zeilen.index(f'Probe: {name} startet') < zeilen.index('VERSION-' + name)
    python = [z for z in daten if '-c' in z['args']]
    assert len(python) == 1 and python[0]['type'] == 3
    assert 'Pr\u00fcfung' in r.stdout  # gelesenes UTF-8, nicht cp437-Mojibake
    assert 'Python-Probe: Version und Module werden gelesen' in r.stdout
    assert 'eigenes englisches Fenster' in r.stdout and 'nicht abbrechen' in r.stdout
    assert 'neues Fenster' in r.stdout and '20 Minuten' in r.stdout


def test_meldung_ohne_winget_sagt_was_zu_tun_ist(welt):
    r = lauf(welt, winget=welt.root / 'fehlt.cmd')
    assert r.returncode == 2 and not aufrufe(welt) and not proben(welt)
    assert 'winget fehlt' in r.stdout
    assert 'App-Installer' in r.stdout and 'Microsoft Store' in r.stdout
    assert 'neu starten' in r.stdout
    assert 'CommandNotFound' not in r.stdout + r.stderr
    assert 'not recognized' not in r.stdout + r.stderr and not r.stderr


@pytest.mark.parametrize('liste', [0, 0x8A150014, 7])
def test_ergebniszeile_ohne_scheinfehler(welt, liste):
    r = lauf(welt, ['GitHub.cli', PYTHON], {'GitHub.cli': {'list': liste}})
    assert r.returncode == (1 if liste == 7 else 0), r.stdout + r.stderr
    zeilen = [z for z in r.stdout.splitlines() if z.startswith(('GitHub.cli |', PYTHON + ' |'))]
    assert len(zeilen) == 2
    for zeile in zeilen:
        assert all(feld.strip() for feld in zeile.split('|')), zeile
        assert 'Versuch 1:' in zeile and 'Versuch 2:' in zeile
    assert ('list:' in zeilen[0]) == (liste == 7), zeilen[0]
    if liste == 7:
        assert 'list: 7 (0x00000007)' in zeilen[0]
    assert '0x8A150014' not in '\n'.join(zeilen)


@pytest.mark.parametrize('art', ['cmd', 'exe'])
def test_ohne_konsole_laeuft_die_einrichtung(welt, art):
    # Gegen test_alles_da_exit_null: echte Windows-Grenze ohne Konsolen-Handle.
    if art == 'exe':
        ordner = welt.root / 'python mit abstand'
        ordner.mkdir()
        pfad = ordner / 'python.exe'
        argumente = str(welt.root / 'exe-argumente.txt').replace('"', '""')
        quelle = ('public class Probe { public static void Main(string[] args) { '
                  f'System.IO.File.WriteAllLines(@"{argumente}", args); '
                  'System.Console.OutputEncoding = new System.Text.UTF8Encoding(false); '
                  'System.Console.WriteLine("3.12.10"); } }')
        gebaut = subprocess.run([PS, '-NoProfile', '-NonInteractive', '-Command',
            f"Add-Type -TypeDefinition '{quelle}' -OutputAssembly '{pfad}' -OutputType ConsoleApplication"],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
        assert gebaut.returncode == 0, gebaut.stdout + gebaut.stderr
        python_registry(welt, pfad=pfad)
    else:
        python_registry(welt)
    r = lauf(welt, [*IDS, PYTHON], {id: {'list': 0} for id in IDS}, ohne_konsole=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(proben(welt)) == 4 and not aufrufe(welt, 'install')
    assert f'{PYTHON} | vorhanden |' in r.stdout
    assert r.stdout.count('Keine Konsole:') == 1, r.stdout
    assert 'gh auth login' in r.stdout
    if art == 'exe':
        args = (welt.root / 'exe-argumente.txt').read_text(encoding='utf-8-sig').splitlines()
        assert args[:3] == ['-X', 'utf8', '-c'] and len(args) == 4
        assert 'import venv, ensurepip' in args[3]


@pytest.mark.parametrize('id', ['GitHub.cli', PYTHON])
def test_kodierung_wird_auch_nach_fehler_zurueckgestellt(welt, id):
    # Gegen test_list_mit_anderem_exit_ist_fehler: Kodierung nach beiden Lesepfaden.
    python_registry(welt)
    (welt.root / 'python.cmd').write_text('@echo fehler 1>&2\n@exit /b 9\n', encoding='ascii')
    r = lauf(welt, [id, 'Gitleaks.Gitleaks'], {id: {'list': 7}})
    assert r.returncode == 1, r.stdout + r.stderr
    assert f'{id} | fehler |' in r.stdout
    assert 'Gitleaks.Gitleaks | installiert |' in r.stdout
    assert json.loads((welt.root / 'kodierung.json').read_text()) == [437, 437]


@pytest.mark.parametrize('ohne_konsole', [False, True])
def test_python_fehlertext_mit_umlaut(welt, monkeypatch, ohne_konsole):
    # Gegen stderr-Warnung: echtes Python bestimmt die Leitungs-Kodierung per -X.
    monkeypatch.setenv('PYTHONUTF8', '0')
    monkeypatch.delenv('PYTHONIOENCODING', raising=False)
    (welt.root / 'python-fehler').touch()
    # Die Attrappe ersetzt -c samt Code, reicht aber -X an den Interpreter durch.
    (welt.root / 'python.cmd').write_text(
        f'@if "%~1"=="-X" ("{sys.executable}" %1 %2 "{welt.root / "winget_fake.py"}" %*) '
        f'else ("{sys.executable}" "{welt.root / "winget_fake.py"}" %*)\n@exit /b %errorlevel%\n', encoding='ascii')
    python_registry(welt)
    # Datei wie Fenster-Test: cp437 bleibt am aeusseren Host erhalten.
    r = lauf(welt, [PYTHON], {PYTHON: {'install': [7, 9]}}, direkt=True, ohne_konsole=ohne_konsole)
    assert r.returncode == 1, r.stdout + r.stderr
    assert 'Pr\u00fcfung fehlgeschlagen' in r.stdout, r.stdout
    daten = [json.loads(z) for z in (welt.root / 'stdout.jsonl').read_text().splitlines()]
    python = [z for z in daten if '-c' in z['args']]
    assert len(python) == 2
    assert all(z['args'][:3] == ['-X', 'utf8', '-c'] for z in python)
    assert all(z['utf8'] == 1 and z['stderr_encoding'] == 'utf-8' for z in python)


# E2: Systemgrenzen bleiben echt (PS, git, Python), nur winget/Registry sind Attrappen.
# 120 s aus lauf(): Test-Haengerschutz, kein neues Produkt-Limit.
def git_programm():
    pfad = Path(shutil.which('git'))
    # Git Bash kann eine interne <Architektur>/bin-Exe zuerst finden; bei
    # isoliertem PATH brauchen Kindprozesse den installierten cmd-Launcher.
    # Das aeussere bin hat cmd direkt daneben, interne bin-Ordner nicht.
    if pfad.parent.name == 'bin' and not (pfad.parent.parent / 'cmd').is_dir():
        pfad = pfad.parents[2] / 'cmd/git.exe'
    assert pfad.is_file()
    return str(pfad)


@pytest.mark.parametrize('ordner', ['mingw64', 'ucrt64', 'clangarm64', 'cmd', 'bin'])
def test_git_programm_nimmt_den_installierten_launcher(tmp_path, monkeypatch, ordner):
    installation = tmp_path / 'Git'
    launcher = installation / 'cmd/git.exe'
    launcher.parent.mkdir(parents=True)
    launcher.touch()
    intern = ordner not in ('cmd', 'bin')
    fund = installation / ordner / 'bin/git.exe' if intern else installation / ordner / 'git.exe'
    fund.parent.mkdir(parents=True, exist_ok=True)
    fund.touch()
    monkeypatch.setattr(shutil, 'which', lambda name: str(fund) if name == 'git' else None)

    assert Path(git_programm()) == (launcher if intern else fund)
    if intern:
        launcher.rename(launcher.with_suffix('.fehlt'))
        # Kein stiller Rueckfall auf die interne Exe bei fehlendem Starter.
        with pytest.raises(AssertionError):
            git_programm()


def git_mini(ort, *args):
    env = dict(umgebung_ohne_tokens(), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    return subprocess.run([git_programm(), '-C', str(ort), *args], env=env,
        capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL,
        timeout=120, **verborgen_kwargs())


def mini_quelle(welt, *, echt_venv=False, pruef_exit=0):
    quelle = welt.root / 'quelle'
    (quelle / 'scripts').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SKRIPT, quelle / 'scripts/ks_einrichten.ps1')
    (quelle / 'requirements-adapter.txt').write_text('', encoding='ascii')
    (quelle / 'integrity_check.py').write_text(
        f'print("MINI-PRUEFUNG")\nraise SystemExit({pruef_exit})\n', encoding='ascii')
    for args in [('init',), ('add', '.'), ('-c', 'user.name=Mini', '-c',
            'user.email=mini@invalid', 'commit', '-m', 'Mini')]:
        r = git_mini(quelle, *args)
        assert r.returncode == 0, r.stderr
    # Der Fund der Git-Startprobe (cmd) reicht an echtes git weiter und schreibt mit.
    git_exe = git_programm()
    git_fake = welt.root / 'git_ks.py'
    git_fake.write_text(
        'import json, pathlib, subprocess, sys\n'
        f'with pathlib.Path({str(welt.root / "git-aufrufe.txt")!r}).open("a", encoding="utf-8") as f:\n'
        '    f.write(json.dumps(sys.argv[1:], ensure_ascii=True) + "\\n")\n'
        f'sys.exit(subprocess.call([{git_exe!r}, *sys.argv[1:]], stdin=subprocess.DEVNULL, timeout=120))\n', encoding='ascii')
    (welt.bin / 'git.cmd').write_text(
        f'@"{sys.executable}" "{git_fake}" %*\n@exit /b %errorlevel%\n', encoding='ascii')
    fake = welt.root / 'python_ks.py'
    fake.write_text(r'''
import json, os, pathlib, subprocess, sys
root = pathlib.Path(os.environ['FAKE_ROOT'])
a = sys.argv[1:]
with (root / 'ks-python.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(a) + '\n')
if 'venv' in a:
    if (root / 'venv-fehler').exists():
        sys.exit(9)
    ziel = pathlib.Path(a[-1])
    (ziel / 'Scripts').mkdir(parents=True, exist_ok=True)
    (ziel / 'Scripts/Activate.ps1').touch()
    (ziel / 'pyvenv.cfg').write_text("prompt = 'ks-bau-system'\n", encoding='ascii')
    # Die .NET-Attrappe startet diesen Treiber via cmd, kein echter venv noetig.
    import shutil
    shutil.copyfile(root / 'venv-probe.exe', ziel / 'Scripts/python.exe')
    sys.exit(0)
if 'pip' in a:
    if '--version' in a:
        print('MINI-PIP-VERSION', flush=True)
        sys.exit(0)
    print('MINI-PIP', flush=True)
    sys.exit(7 if (root / 'pip-fehler').exists() else 0)
if any(x.endswith('integrity_check.py') for x in a):
    sys.exit(subprocess.call([sys.executable, *a], stdin=subprocess.DEVNULL, timeout=120))
print('3.12.10')
''', encoding='ascii')
    if echt_venv:
        (welt.root / 'python.cmd').write_text(
            f'@"{sys.executable}" %*\n@exit /b %errorlevel%\n', encoding='ascii')
    else:
        (welt.root / 'python.cmd').write_text(
            f'@"{sys.executable}" "{fake}" %*\n@exit /b %errorlevel%\n', encoding='ascii')
        shutil.copyfile(welt.venv_vorlage, welt.root / 'venv-probe.exe')
    python_registry(welt)
    welt.ks_ort = welt.root / 'ks-ort'
    return quelle


def ks_lauf(welt, **kwargs):
    return lauf(welt, [*IDS, PYTHON], **kwargs)


def test_auszug_legt_ks_nicht_ab(welt):
    r = lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'KS NICHT abgelegt: nur der Auszug, ganze Kopie noetig' in r.stdout
    assert not (welt.root / 'profil/KS').exists()


@pytest.mark.parametrize('vorgabe', [False, True])
def test_klon_am_ort_aus_variable_und_vorgabe(welt, vorgabe):
    quelle = mini_quelle(welt)
    ort = welt.ks_ort
    if vorgabe:
        del welt.ks_ort
        ort = welt.root / 'profil/KS'
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (ort / 'Bau_System/.git').is_dir()
    assert str(quelle) in r.stdout and str(ort) in r.stdout
    assert 'KS_SYSTEM_ORT' in r.stdout
    assert "prompt = 'ks-bau-system'" in (ort / 'venv/pyvenv.cfg').read_text()


@pytest.mark.parametrize('fall', ['junction', 'belegt', 'kein_head', 'falsche_dateiart', 'relativ', 'quelle', 'unterquelle', 'laufwerkrelativ', 'wurzelrelativ'])
def test_belegtes_ziel_oder_falscher_ort_haelt_vorher(welt, fall):
    quelle = mini_quelle(welt)
    if fall == 'junction':
        ziel = welt.ks_ort / 'Bau_System'
        ziel.parent.mkdir()
        original = welt.root / 'junction-original'
        original.mkdir()
        r = subprocess.run([PS, '-NoProfile', '-NonInteractive', '-Command',
            f"New-Item -ItemType Junction -Path '{ziel}' -Target '{original}'"],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
        assert r.returncode == 0, r.stdout + r.stderr
    elif fall in ('belegt', 'kein_head', 'falsche_dateiart'):
        ziel = welt.ks_ort / 'Bau_System'
        ziel.mkdir(parents=True)
        (ziel / 'eigenes').write_text('bleibt', encoding='ascii')
        if fall != 'belegt':
            assert git_mini(ziel, 'init').returncode == 0
            (ziel / 'requirements-adapter.txt').touch()
            if fall == 'falsche_dateiart':
                (ziel / 'integrity_check.py').mkdir()
            else:
                (ziel / 'integrity_check.py').touch()
    else:
        welt.ks_ort = {'relativ': 'relativ', 'quelle': quelle, 'unterquelle': quelle / 'innen',
                       'laufwerkrelativ': 'C:relativ', 'wurzelrelativ': r'\relativ'}[fall]
    r = ks_lauf(welt)
    assert r.returncode == 2, r.stdout + r.stderr
    assert not aufrufe(welt) and not proben(welt)
    assert 'KS_SYSTEM_ORT' in r.stdout
    if fall == 'junction':
        assert ziel.is_junction() and original.is_dir()
        assert str(ziel) in r.stdout
    elif fall in ('belegt', 'kein_head', 'falsche_dateiart'):
        assert (ziel / 'eigenes').read_text() == 'bleibt'


def test_kaputtes_git_im_ziel_zaehlt_nicht_als_kopie(welt):
    # Gegen kein_head: leeres .git darf nie den HEAD des umgebenden Repos lesen.
    quelle = mini_quelle(welt)
    welt.ks_ort = quelle / 'ablage'
    ziel = welt.ks_ort / 'Bau_System'
    ziel.mkdir(parents=True)
    (ziel / '.git').mkdir()
    for name in ('integrity_check.py', 'requirements-adapter.txt'):
        (ziel / name).touch()
    # Quelle und Ort getrennt halten; nur das Ziel liegt im echten Eltern-Repo.
    welt.quelle = welt.root / 'andere-quelle'
    shutil.copytree(quelle, welt.quelle)
    vorher = {p.relative_to(ziel): p.read_bytes() for p in ziel.rglob('*') if p.is_file()}
    r = ks_lauf(welt)
    assert r.returncode == 2, r.stdout + r.stderr
    assert not aufrufe(welt) and not proben(welt)
    assert 'keine gueltige KS-Kopie' in r.stdout
    assert 'KS_SYSTEM_ORT' in r.stdout
    assert not (welt.ks_ort / 'venv').exists()
    assert (ziel / '.git').is_dir() and not list((ziel / '.git').iterdir())
    assert {p.relative_to(ziel): p.read_bytes() for p in ziel.rglob('*') if p.is_file()} == vorher


def test_kopie_ohne_git_ist_fehler(welt):
    quelle = welt.root / 'quelle'
    quelle.mkdir()
    (quelle / 'integrity_check.py').write_text('', encoding='ascii')
    r = ks_lauf(welt)
    assert r.returncode == 1, r.stdout + r.stderr
    assert 'der git-Ordner fehlt' in r.stdout
    assert not (welt.root / 'profil/KS').exists()


def test_zweiter_aufruf_laesst_eigenes_stehen(welt):
    mini_quelle(welt)
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    ziel = welt.ks_ort / 'Bau_System'
    eigenes = ziel / 'eigenes.txt'
    eigenes.write_text('eigener Stand', encoding='ascii')
    for args in [('add', '.'), ('-c', 'user.name=Mini', '-c', 'user.email=mini@invalid', 'commit', '-m', 'Eigenes')]:
        assert git_mini(ziel, *args).returncode == 0
    head = git_mini(ziel, 'rev-parse', 'HEAD').stdout
    (ziel / 'integrity_check.py').write_text('print("EIGENE-PRUEFUNG")\n', encoding='ascii')
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'schon da' in r.stdout and 'EIGENE-PRUEFUNG' in r.stdout
    assert eigenes.read_text() == 'eigener Stand'
    assert git_mini(ziel, 'rev-parse', 'HEAD').stdout == head
    assert sum('clone' in json.loads(z) for z in (welt.root / 'git-aufrufe.txt').read_text().splitlines()) == 1


@pytest.mark.parametrize('code', [0, 1, 2])
def test_nur_pruefung_mit_exit_null_ist_erfolg(welt, code):
    mini_quelle(welt, echt_venv=True, pruef_exit=code)
    r = ks_lauf(welt)
    assert r.returncode == (0 if code == 0 else 1), r.stdout + r.stderr
    assert 'MINI-PRUEFUNG' in r.stdout
    assert ('KS | erfolgreich' in r.stdout) == (code == 0)
    if code:
        assert f'Exit {code}' in r.stdout


@pytest.mark.parametrize('kaputt', [False, True])
def test_umgebung_wird_nachgeholt_und_nie_geloescht(welt, kaputt):
    quelle = mini_quelle(welt)
    ziel = welt.ks_ort / 'Bau_System'
    ziel.parent.mkdir()
    assert git_mini(quelle, 'clone', str(quelle), str(ziel)).returncode == 0
    venv = welt.ks_ort / 'venv'
    if kaputt:
        venv.mkdir()
        (venv / 'pyvenv.cfg').write_text("prompt = 'ks-bau-system'\n", encoding='ascii')
        (venv / 'bleibt').write_text('bleibt', encoding='ascii')
    if kaputt:
        # Auch die Wiederholung bleibt hier kaputt: Nachweis fuer den Ausweg.
        (welt.root / 'venv-fehler').touch()
    r = ks_lauf(welt)
    assert r.returncode == (1 if kaputt else 0), r.stdout + r.stderr
    if kaputt:
        assert (venv / 'bleibt').read_text() == 'bleibt'
        assert 'Umgebung' in r.stdout and 'fehler' in r.stdout
        assert str(venv) in r.stdout and 'selbst entfernen' in r.stdout
    else:
        assert (venv / 'Scripts/python.exe').exists()


def test_schlussliste_nennt_vier_punkte(welt):
    # V7: Vier Punkte setzen jetzt eine wirklich fertig eingerichtete KS-Kopie voraus (R4).
    mini_quelle(welt)
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    for punkt in ['gh auth login', 'Anmeldung in Claude Code', 'git config --global user.name',
                  'git config --global user.email', r'venv\Scripts\Activate.ps1', '(ks-bau-system)']:
        assert punkt in r.stdout


@pytest.mark.parametrize('fehler', ['gh', 'git', 'python'])
def test_programm_fehler_und_ks_schritt(welt, fehler):
    mini_quelle(welt)
    pfad = welt.root / 'python.cmd' if fehler == 'python' else welt.bin / f'{fehler}.cmd'
    pfad.write_text('@exit /b 9\n', encoding='ascii')
    r = ks_lauf(welt)
    assert r.returncode == 1, r.stdout + r.stderr
    assert (welt.ks_ort / 'Bau_System/.git').exists() == (fehler == 'gh')
    assert ('KS | uebersprungen' in r.stdout) == (fehler != 'gh')


def test_satz_zur_festen_version_steht_vor_pip(welt):
    mini_quelle(welt)
    for vorhanden in (False, True):
        r = ks_lauf(welt)
        assert r.returncode == 0, r.stdout + r.stderr
        # Fachliche Aenderung R3: nur die bereits vorhandene Umgebung wird zurueckgesetzt.
        if vorhanden:
            assert r.stdout.index('feste Version zurueckgesetzt') < r.stdout.index('MINI-PIP')
        else:
            assert 'feste Version zurueckgesetzt' not in r.stdout


def test_klon_traegt_safe_directory_nur_fuer_den_aufruf(welt):
    quelle = mini_quelle(welt)
    neu = quelle.with_name('Quelle mit \u00fc und Abstand')
    quelle.rename(neu)
    # Den Quellnamen setzt lauf ueber welt.quelle, nie den echten Arbeitsstand.
    welt.quelle = neu
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    zeilen = [json.loads(z) for z in (welt.root / 'git-aufrufe.txt').read_text(encoding='utf-8').splitlines()]
    klon, = [z for z in zeilen if 'clone' in z]
    assert klon[:3] == ['-c', f'safe.directory={neu.as_posix()}/.git', 'clone']
    ziel = welt.ks_ort / 'Bau_System'
    assert git_mini(ziel, 'config', '--local', '--get-all', 'safe.directory').returncode == 1
    assert not (welt.root / 'profil/.gitconfig').exists()
    assert not (welt.root / 'git-global.test').exists()
    assert all('config' not in a for a in zeilen)


@pytest.mark.parametrize('schritt', ['venv', 'pip'])
def test_venv_oder_pip_fehler_ist_kein_erfolg(welt, schritt):
    mini_quelle(welt)
    fehler = welt.root / f'{schritt}-fehler'
    fehler.touch()
    r = ks_lauf(welt)
    assert r.returncode == 1, r.stdout + r.stderr
    assert ('pip: Exit 7' if schritt == 'pip' else 'venv Exit 9') in r.stdout
    assert 'MINI-PRUEFUNG' not in r.stdout
    cfg = welt.ks_ort / 'venv/pyvenv.cfg'
    assert cfg.exists() == (schritt == 'pip')
    # Zweiter Lauf heilt den Abbruch; vorhandene Umgebung/Kopie bleibt stehen.
    fehler.rename(welt.root / f'{schritt}-fehler-erledigt')
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    protokoll = [json.loads(z) for z in (welt.root / 'ks-python.jsonl').read_text().splitlines()]
    assert sum('venv' in a for a in protokoll) == (1 if schritt == 'pip' else 2)
    assert 'MINI-PRUEFUNG' in r.stdout


@pytest.mark.parametrize('kennung', [None, "prompt = 'fremd'\n"])
def test_fremde_umgebung_haelt_vorher(welt, kennung):
    mini_quelle(welt)
    venv = welt.ks_ort / 'venv'
    venv.mkdir(parents=True)
    if kennung is not None:
        (venv / 'pyvenv.cfg').write_text(kennung, encoding='ascii')
    (venv / 'pakete').write_text('fremde Pakete', encoding='ascii')
    vorher = {p.name: p.read_bytes() for p in venv.iterdir()}
    r = ks_lauf(welt)
    assert r.returncode == 2, r.stdout + r.stderr
    assert not aufrufe(welt) and not proben(welt)
    assert {p.name: p.read_bytes() for p in venv.iterdir()} == vorher
    assert not (welt.ks_ort / 'Bau_System').exists()


def test_halbe_umgebung_ohne_pip_wird_geheilt(welt):
    # Gegen pip-Installationsfehler: echtes venv nach Abbruch vor ensurepip.
    mini_quelle(welt, echt_venv=True)
    venv = welt.ks_ort / 'venv'
    r = subprocess.run([sys.executable, '-m', 'venv', '--without-pip', '--prompt',
        'ks-bau-system', str(venv)], capture_output=True, text=True,
        stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    assert r.returncode == 0, r.stdout + r.stderr
    python = venv / 'Scripts/python.exe'
    probe = subprocess.run([str(python), '-m', 'pip', '--version'], capture_output=True,
        text=True, stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    assert probe.returncode != 0 and 'No module named pip' in probe.stderr
    bleibt = venv / 'bleibt.txt'
    bleibt.write_text('eigene Datei', encoding='ascii')
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'pip fehlt' in r.stdout and 'erneut' in r.stdout
    assert 'MINI-PRUEFUNG' in r.stdout and bleibt.read_text() == 'eigene Datei'
    probe = subprocess.run([str(python), '-m', 'pip', '--version'], capture_output=True,
        text=True, stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    assert probe.returncode == 0, probe.stdout + probe.stderr


def test_zweiter_aufruf_im_selben_fenster_findet_git(welt):
    # Gleicher geerbter PATH wie beim ersten Kindprozess; Git jetzt nur in Registry.
    mini_quelle(welt)
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    neu = welt.root / 'git-neu'
    neu.mkdir()
    (welt.bin / 'git.cmd').rename(neu / 'git.cmd')
    (welt.root / 'machine-path.txt').write_text(
        str(welt.bin) + ';' + str(neu), encoding='utf-8')
    vorher = len(aufrufe(welt))
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'KS-Kopie schon da' in r.stdout and 'MINI-PRUEFUNG' in r.stdout
    assert [a for a in aufrufe(welt)[vorher:] if a[0] != 'list'] == [E2_SEARCH]
    assert len(aufrufe(welt)[vorher:]) == 5


@pytest.mark.parametrize('fehlt', ['.git', 'integrity_check.py', 'requirements-adapter.txt', None])
def test_belegtes_ziel_ohne_git_meldet_klartext(welt, fehlt):
    mini_quelle(welt)
    ziel = welt.ks_ort / 'Bau_System'
    ziel.mkdir(parents=True)
    for name in ['.git', 'integrity_check.py', 'requirements-adapter.txt']:
        if name != fehlt:
            (ziel / name).touch()
    (welt.bin / 'git.cmd').rename(welt.bin / 'git-weg.cmd')
    r = ks_lauf(welt)
    # V7: R6 hebt nur den Git-Halt auf; fehlende Dateien bleiben Exit 2 vor winget.
    assert r.returncode == (2 if fehlt else 1), r.stdout + r.stderr
    assert not r.stderr
    if fehlt:
        assert not aufrufe(welt) and not proben(welt)
        assert f'{fehlt} fehlt' in r.stdout
        assert 'Vor der ersten Aktion abgebrochen' in r.stdout
    else:
        # R6: Unabhaengige Programme laufen jetzt; die Attrappe stellt Git hier nicht bereit.
        assert proben(welt) == ['gh --version', 'gitleaks version', 'claude --version']
        assert aufrufe(welt, 'install', 'Git.Git')
        assert 'Git.Git | fehler |' in r.stdout and 'KS | uebersprungen' in r.stdout
        assert 'Programm startet nicht: Befehl nicht gefunden' in r.stdout
        assert 'KS-Git-Probe fehlgeschlagen: Befehl nicht gefunden' in r.stdout
    assert 'CommandNotFound' not in r.stdout and 'not recognized' not in r.stdout


def test_einschaltzeile_laeuft_trotz_restricted(welt):
    # V1: Beide aeusseren Shells sind die zu pruefende Windows-Systemgrenze.
    mini_quelle(welt, echt_venv=True)
    welt.ks_ort = welt.root / 'KS mit \u00fc und Abstand'
    r = ks_lauf(welt, direkt=True)
    assert r.returncode == 0, r.stdout + r.stderr
    # V7: R7 nennt je Shell einen eigenen Befehl; beide weiter echt ausfuehren.
    befehle = [z for z in r.stdout.splitlines() if z.startswith('powershell -NoExit ')]
    assert len(befehle) == 2, r.stdout
    python = welt.ks_ort / 'venv/Scripts/python.exe'
    # NoExit bleibt nur fuer Hans offen; Test beendet die Shell ueber stdin.
    eingabe = "python -c \"import sys; print('AKTIV='+sys.executable.encode('utf-8').hex())\"\nexit\n"
    env = dict(umgebung_ohne_tokens(), PSExecutionPolicyPreference='Restricted',
               USERPROFILE=str(welt.root / 'profil'))
    # cmd /c nimmt eine rohe Befehlszeile; list2cmdline liefert hier falsche Quotes.
    for shell in ([PS, '-NoProfile', '-NonInteractive', '-Command', befehle[0]],
                  f'"{os.environ["COMSPEC"]}" /d /c {befehle[1]}'):
        r = subprocess.run(shell, input=eingabe, capture_output=True, text=True,
            errors='replace', env=env, cwd=welt.root, timeout=120, **verborgen_kwargs())
        assert r.returncode == 0, r.stdout + r.stderr
        assert 'AKTIV=' + str(python).encode('utf-8').hex() in r.stdout, r.stdout + r.stderr
        assert not r.stderr, r.stderr


def test_kopie_pruefung_traegt_safe_directory(welt, monkeypatch):
    mini_quelle(welt)
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    ziel = welt.ks_ort / 'Bau_System'
    # Git-eigene Probe erzwingt echte Eigentumspruefung, ohne Host-ACL zu aendern.
    monkeypatch.setenv('GIT_TEST_ASSUME_DIFFERENT_OWNER', '1')
    # V7: R7 prueft das Commit-Objekt statt nur die Ref; Eigentumsprobe bleibt echt.
    unsicher = git_mini(ziel, 'cat-file', '-e', 'HEAD~0')
    assert unsicher.returncode != 0 and 'dubious ownership' in unsicher.stderr
    sicher = git_mini(ziel, '-c', f'safe.directory={ziel.as_posix()}',
                      'cat-file', '-e', 'HEAD~0')
    assert sicher.returncode == 0, sicher.stderr
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    zeilen = [json.loads(z) for z in (welt.root / 'git-aufrufe.txt').read_text(encoding='utf-8').splitlines()]
    proben = [a for a in zeilen if 'cat-file' in a]
    # R4 prueft jetzt auch den Zwischenordner vor dem Umbenennen; beide Zielproben bleiben.
    assert len(proben) == 3
    assert len([a for a in proben if a[3] == str(ziel)]) == 2
    assert all(a[:4] == ['-c', f'safe.directory={Path(a[3]).as_posix()}', '-C', a[3]] for a in proben)
    assert all(a[4:] == [f'--git-dir={Path(a[3]).as_posix()}/.git',
                         'cat-file', '-e', 'HEAD~0'] for a in proben)
    assert not (welt.root / 'git-global.test').exists()
    assert not (welt.root / 'profil/.gitconfig').exists()
    assert git_mini(ziel, '-c', f'safe.directory={ziel.as_posix()}',
                    'config', '--local', '--get-all', 'safe.directory').returncode == 1
    assert all('config' not in a for a in zeilen)


def test_abgebrochener_klon_gilt_nie_als_schon_da(welt):
    mini_quelle(welt)
    treiber = welt.root / 'git_ks.py'
    text = treiber.read_text(encoding='ascii')
    # CLI-Grenze: echtes Repo mit HEAD und Wurzeldateien, dann Checkout-Abbruch.
    text = text.replace('sys.exit(subprocess.call(', 'code = subprocess.call(')
    text = text.replace('timeout=120))', 'timeout=120)')
    text += ('\nif "clone" in sys.argv and (pathlib.Path(__file__).parent / "klon-abbruch").exists():\n'
             '    sys.stderr.write("Clone succeeded, but checkout failed\\n")\n'
             '    sys.exit(9)\nsys.exit(code)\n')
    treiber.write_text(text, encoding='ascii')
    marker = welt.root / 'klon-abbruch'
    marker.touch()
    r = ks_lauf(welt)
    assert r.returncode == 1, r.stdout + r.stderr
    ziel = welt.ks_ort / 'Bau_System'
    assert not ziel.exists(), r.stdout + r.stderr
    reste = list(welt.ks_ort.glob('KSneu-*'))  # R4: neuer gleich langer Zwischenname.
    assert len(reste) == 1 and (reste[0] / '.git').exists()
    assert str(reste[0]) in r.stdout and 'entfernen' in r.stdout
    marker.rename(welt.root / 'klon-erledigt')
    # Ein leeres Ziel muss unmittelbar vor dem Umbenennen weichen, kein Overwrite.
    ziel.mkdir()
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'KS-Kopie schon da' not in r.stdout
    assert (ziel / 'scripts/ks_einrichten.ps1').is_file()
    assert reste[0].is_dir() and str(reste[0]) in r.stdout
    klone = [json.loads(z) for z in (welt.root / 'git-aufrufe.txt').read_text().splitlines() if '"clone"' in z]
    assert len(klone) == 2 and klone[0][-1] != klone[1][-1]


@pytest.mark.parametrize('fehlt', ['python', 'start', 'activate', 'leer'])
def test_unvollstaendige_umgebung_wird_wiederholt(welt, fehlt):
    mini_quelle(welt)
    venv = welt.ks_ort / 'venv'
    scripts = venv / 'Scripts'
    if fehlt == 'leer':
        venv.mkdir(parents=True)
    else:
        scripts.mkdir(parents=True)
        (venv / 'pyvenv.cfg').write_text("prompt = 'ks-bau-system'\n", encoding='ascii')
        (venv / 'bleibt').write_text('eigener Inhalt', encoding='ascii')
        if fehlt != 'python':
            shutil.copyfile(welt.venv_vorlage, scripts / 'python.exe')
        if fehlt != 'activate':
            (scripts / 'Activate.ps1').touch()
        if fehlt == 'start':
            # Defekte native Exe laesst sich starten, liefert aber Exit 9.
            # Fuer diesen Fall zwei getrennte OS-Programme statt globaler Attrappe.
            exe = scripts / 'python.exe'
            exe.rename(scripts / 'alt.exe')
            r = subprocess.run([PS, '-NoProfile', '-NonInteractive', '-Command',
                f"Add-Type -TypeDefinition 'public class Defekt {{ public static int Main() {{ return 9; }} }}' -OutputAssembly '{exe}' -OutputType ConsoleApplication"],
                capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
            assert r.returncode == 0, r.stdout + r.stderr
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (scripts / 'python.exe').is_file() and (scripts / 'Activate.ps1').is_file()
    if fehlt != 'leer':
        assert (venv / 'bleibt').read_text() == 'eigener Inhalt'
    a = [json.loads(z) for z in (welt.root / 'ks-python.jsonl').read_text().splitlines()]
    assert sum('venv' in z for z in a) == 1
    assert all('--clear' not in z for z in a)
    assert 'MINI-PRUEFUNG' in r.stdout


@pytest.mark.parametrize('vorhanden', [False, True])
def test_programm_nur_im_fenster_pfad_wird_gefunden(welt, vorhanden):
    quelle = mini_quelle(welt)
    if vorhanden:
        ziel = welt.ks_ort / 'Bau_System'
        ziel.parent.mkdir()
        assert git_mini(quelle, 'clone', str(quelle), str(ziel)).returncode == 0
    leer = welt.root / 'registry-pfad'
    leer.mkdir()
    for art in ('machine', 'user'):
        (welt.root / (art + '-path.txt')).write_text(str(leer), encoding='utf-8')
    r = ks_lauf(welt, winget='winget')
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'KS | erfolgreich' in r.stdout
    assert len(aufrufe(welt, 'install')) == 4


@pytest.mark.parametrize('art', ['git', 'venv', 'pip', 'pruefung', 'head'])
@pytest.mark.parametrize('code', [0, 9])
def test_stderr_text_ist_kein_fehler(welt, art, code):
    quelle = mini_quelle(welt)
    (welt.root / 'stderr-host').touch()
    warnung = 'NORMALER-STDERR-' + art
    if art in ('git', 'head'):
        p = welt.root / 'git_ks.py'
        text = p.read_text(encoding='ascii')
        # V7: HEAD-Probe ist seit R7 cat-file; stderr/Exit unveraendert testen.
        bedingung = "'clone' in sys.argv" if art == 'git' else "'cat-file' in sys.argv"
        text = text.replace('sys.exit(subprocess.call(',
            f'if {bedingung}:\n    sys.stderr.write({warnung!r} + "\\n")\n'
            + (f'    sys.exit({code})\n' if code else '') + 'sys.exit(subprocess.call(')
        p.write_text(text, encoding='ascii')
        if art == 'head':
            ziel = welt.ks_ort / 'Bau_System'
            ziel.parent.mkdir()
            assert git_mini(quelle, 'clone', str(quelle), str(ziel)).returncode == 0
    else:
        p = welt.root / 'python_ks.py'
        text = p.read_text(encoding='ascii')
        bedingung = {'venv': "'venv' in a", 'pip': "'pip' in a", 'pruefung': "any(x.endswith('integrity_check.py') for x in a)"}[art]
        text = text.replace("if 'venv' in a:",
            f'if {bedingung}:\n    sys.stderr.write({warnung!r} + "\\n")\n'
            + (f'    sys.exit({code})\n' if code else '') + "if 'venv' in a:")
        p.write_text(text, encoding='ascii')
    r = ks_lauf(welt)
    assert r.returncode == (0 if code == 0 else (2 if art == 'head' else 1)), r.stdout + r.stderr
    assert warnung in r.stdout + r.stderr
    assert ('KS | erfolgreich' in r.stdout) == (code == 0)


def test_ausgabe_lesbar_ohne_hash_mit_ks_ordner(welt):
    mini_quelle(welt)
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'feste Version zurueckgesetzt' not in r.stdout
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    head = git_mini(welt.ks_ort / 'Bau_System', 'rev-parse', 'HEAD').stdout.strip()
    assert head not in r.stdout
    schluss = r.stdout.split('Noch bei dir:', 1)[1]
    assert str(welt.ks_ort / 'Bau_System') in schluss
    assert 'feste Version zurueckgesetzt' in r.stdout
    if 'erhoehte Rechte' in r.stdout:
        assert 'Dieses Fenster hat erhoehte Rechte.' in r.stdout


def test_prozess_pfad_waechst_nicht(welt):
    # Gegen Fenster-Pfad-Test: Mehrfach-Ergaenzung und bereits geerbte Dubletten.
    fenster = welt.root / 'fenster'
    maschine = welt.root / 'maschine'
    benutzer = welt.root / 'benutzer'
    for p in (fenster, maschine, benutzer):
        p.mkdir()
    initial = [str(welt.bin), str(fenster), str(welt.bin).upper() + '\\']
    (welt.root / 'fenster-path.txt').write_text(';'.join(initial), encoding='ascii')
    (welt.root / 'machine-path.txt').write_text(
        ';'.join([str(welt.bin).upper(), str(maschine), str(fenster) + '\\']), encoding='ascii')
    (welt.root / 'user-path.txt').write_text(
        ';'.join([str(maschine).upper() + '\\', str(benutzer)]), encoding='ascii')
    r = lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    pfad = (welt.root / 'prozess-path.txt').read_text(encoding='utf-8-sig').strip().split(';')
    norm = [p.rstrip('\\').casefold() for p in pfad]
    assert len(norm) == len(set(norm)), pfad
    assert pfad == [str(welt.bin), str(fenster), str(maschine), str(benutzer),
                    str(welt.root / 'local/Microsoft/WinGet/Links')]


@pytest.mark.parametrize('fall', ['relativ', 'quelle', 'unterquelle', 'junction', 'belegt', 'freigabe'])
def test_auszug_prueft_keinen_ks_ort(welt, fall):
    # Gegen Auszug-Test: unbenutzter, ungueltiger oder fremd belegter KS-Ort.
    quelle = welt.root / 'quelle'
    welt.ks_ort = {'relativ': 'relativ', 'quelle': quelle, 'unterquelle': quelle / 'innen',
                   'junction': welt.root / 'ks', 'belegt': welt.root / 'ks',
                   'freigabe': r'\\server\freigabe\ks'}[fall]
    if fall in ('junction', 'belegt'):
        ziel = welt.ks_ort / 'Bau_System'
        ziel.parent.mkdir()
        if fall == 'junction':
            original = welt.root / 'original'
            original.mkdir()
            r = subprocess.run([PS, '-NoProfile', '-NonInteractive', '-Command',
                f"New-Item -ItemType Junction -Path '{ziel}' -Target '{original}'"],
                capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
            assert r.returncode == 0, r.stdout + r.stderr
        else:
            ziel.mkdir()
            (ziel / 'eigenes').write_text('bleibt', encoding='ascii')
        venv = welt.ks_ort / 'venv'
        venv.mkdir()
        (venv / 'eigenes').touch()
    r = lauf(welt, ['GitHub.cli'])
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install')) == 1 and proben(welt) == ['gh --version']
    assert 'KS NICHT abgelegt' in r.stdout
    if fall == 'junction':
        assert ziel.is_junction() and original.is_dir()
    elif fall == 'belegt':
        assert (ziel / 'eigenes').read_text() == 'bleibt'


@pytest.mark.parametrize('fall', ['leer', 'datei_fehlt', 'kein_head'])
def test_klon_ohne_ks_dateien_kommt_nie_ans_ziel(welt, fall):
    # Gegen Klon-Abbruch-Test: git clone liefert trotz unvollstaendiger Quelle Exit 0.
    quelle = mini_quelle(welt)
    if fall == 'leer':
        quelle.rename(welt.root / 'alte-quelle')
        (quelle / 'scripts').mkdir(parents=True)
        for name in ('integrity_check.py', 'requirements-adapter.txt'):
            (quelle / name).touch()
        assert git_mini(quelle, 'init').returncode == 0
    elif fall == 'datei_fehlt':
        assert git_mini(quelle, 'rm', '--cached', 'requirements-adapter.txt').returncode == 0
        assert git_mini(quelle, '-c', 'user.name=Mini', '-c', 'user.email=mini@invalid',
                        'commit', '-m', 'Ohne Paketliste').returncode == 0
    else:
        p = welt.root / 'git_ks.py'
        text = p.read_text(encoding='ascii').replace('sys.exit(subprocess.call(',
            # V7: R7 liest Commit-Objekte; derselbe simulierte HEAD-Fehler.
            'if "cat-file" in sys.argv:\n    sys.exit(9)\nsys.exit(subprocess.call(')
        p.write_text(text, encoding='ascii')
    r = ks_lauf(welt)
    assert r.returncode == 1, r.stdout + r.stderr
    assert not (welt.ks_ort / 'Bau_System').exists(), r.stdout + r.stderr
    klon, = [json.loads(z) for z in (welt.root / 'git-aufrufe.txt').read_text().splitlines() if '"clone"' in z]
    rest = Path(klon[-1])
    assert rest.is_dir() and str(rest) in r.stdout
    assert 'Quelle unvollstaendig' in r.stdout and 'selbst entfernen' in r.stdout
    assert not (welt.ks_ort / 'venv').exists()


@pytest.mark.parametrize('seite', ['quelle', 'ort'])
def test_netzwerk_freigabe_haelt_vorher(welt, seite):
    # V4: keine echte Freigabe; Quelle an der Dateisystem-Grenze simuliert.
    quelle = welt.root / 'quelle'
    quelle.mkdir()
    (quelle / 'integrity_check.py').touch()
    if seite == 'quelle':
        (welt.root / 'unc-quelle').touch()
    else:
        welt.ks_ort = r'\\server\freigabe\ks'
    r = lauf(welt, ['GitHub.cli'])
    assert r.returncode == 2, r.stdout + r.stderr
    assert not aufrufe(welt) and not proben(welt)
    assert 'eigenes Laufwerk' in r.stdout and 'Vor der ersten Aktion abgebrochen' in r.stdout
    assert 'KS_SYSTEM_ORT' in r.stdout
    assert not (welt.root / 'profil/KS').exists()


@pytest.mark.parametrize('seite', ['quelle', 'ort'])
@pytest.mark.parametrize('ganz', [True, False])
def test_netzlaufwerk_mit_buchstaben_haelt_vorher(welt, monkeypatch, seite, ganz):
    # V4: nur die DriveInfo-Abfrage ersetzen, nie ein echtes Netzlaufwerk verbinden.
    if ganz:
        mini_quelle(welt)
    else:
        welt.ks_ort = welt.root / 'ks-ort'
    text = SKRIPT.read_text(encoding='ascii')
    ersatz = r'''function Get-KSLaufwerkTyp([string]$Pfad) {
    Add-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'laufwerk-proben.txt') -Value $Pfad -Encoding ASCII
    if ($Pfad -eq (Join-Path $env:FAKE_ROOT 'SEITE')) { return [IO.DriveType]::Network }
    return [IO.DriveType]::Fixed
}'''.replace('SEITE', 'quelle' if seite == 'quelle' else 'ks-ort')
    # Ohne die neue Naht bleibt der alte Stand unveraendert: RED am Verhalten.
    text = re.sub(r'(?ms)^function Get-KSLaufwerkTyp\b.*?^}', lambda _: ersatz, text)
    skript = welt.root / 'netzlaufwerk-probe.ps1'
    skript.write_text(text, encoding='ascii')
    monkeypatch.setattr(sys.modules[__name__], 'SKRIPT', skript)
    r = lauf(welt, ['GitHub.cli'])
    assert r.returncode == (2 if ganz else 0), r.stdout + r.stderr
    probe = welt.root / 'laufwerk-proben.txt'
    if ganz:
        assert not aufrufe(welt) and not proben(welt)
        assert 'Netzwerk-Freigabe' in r.stdout and 'eigenes Laufwerk' in r.stdout
        assert 'KS_SYSTEM_ORT' in r.stdout and 'Vor der ersten Aktion abgebrochen' in r.stdout
        assert str(welt.root / ('quelle' if seite == 'quelle' else 'ks-ort')) in probe.read_text()
    else:
        assert not probe.exists()
        assert len(aufrufe(welt, 'install')) == 1 and proben(welt) == ['gh --version']
        assert 'KS NICHT abgelegt' in r.stdout
    assert not welt.ks_ort.exists()
    assert not (welt.root / 'profil/KS').exists()


def test_zwischenordner_nicht_laenger_als_ziel(welt):
    mini_quelle(welt)
    welt.ks_ort.mkdir()
    # V4: An der Dateisystem-Grenze den ersten gezogenen Namen belegen;
    # kein Assert auf einen zufaelligen Wert, keine echte GUID-Funktion ersetzen.
    welt.driver.write_text(welt.driver.read_text(encoding='ascii').replace(
        "$Vorher = [Console]::OutputEncoding.CodePage", r'''
$global:Kollision = $false
function Test-Path {
    [CmdletBinding()]
    param([string]$LiteralPath, [string]$PathType)
    if (-not $global:Kollision -and (Split-Path $LiteralPath -Leaf) -like 'KSneu-*') {
        $global:Kollision = $true
        [IO.Directory]::CreateDirectory($LiteralPath) | Out-Null
        Set-Content -LiteralPath (Join-Path $LiteralPath 'eigenes') -Value 'bleibt' -Encoding ASCII
        Set-Content -LiteralPath (Join-Path $env:FAKE_ROOT 'kollision.txt') -Value $LiteralPath -Encoding ASCII
    }
    Microsoft.PowerShell.Management\Test-Path @PSBoundParameters
}
$Vorher = [Console]::OutputEncoding.CodePage'''), encoding='ascii')
    rest = welt.ks_ort / 'KSneu-alt0'
    rest.mkdir()
    (rest / 'eigenes').write_text('bleibt', encoding='ascii')
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    klon, = [json.loads(z) for z in (welt.root / 'git-aufrufe.txt').read_text().splitlines() if '"clone"' in z]
    zwischen = Path(klon[-1])
    ziel = welt.ks_ort / 'Bau_System'
    assert zwischen.name.startswith('KSneu-') and len(zwischen.name) == 10
    kollision = Path((welt.root / 'kollision.txt').read_text(encoding='ascii').strip())
    assert zwischen != kollision and (kollision / 'eigenes').read_text().strip() == 'bleibt'
    assert zwischen.parent == welt.ks_ort and len(str(zwischen)) == len(str(ziel)), zwischen
    assert not zwischen.exists() and (ziel / '.git').is_dir()
    assert str(rest) in r.stdout and (rest / 'eigenes').read_text() == 'bleibt'


@pytest.mark.parametrize('fall', ['auszug', 'git', 'venv', 'pip', 'pruefung'])
def test_schlussliste_ohne_ks_nennt_keinen_ks_ordner(welt, fall):
    if fall != 'auszug':
        mini_quelle(welt, pruef_exit=9 if fall == 'pruefung' else 0)
        if fall == 'git':
            (welt.bin / 'git.cmd').write_text('@exit /b 9\n', encoding='ascii')
        elif fall in ('venv', 'pip'):
            (welt.root / f'{fall}-fehler').touch()
    r = ks_lauf(welt)
    assert r.returncode == (0 if fall == 'auszug' else 1), r.stdout + r.stderr
    schluss = r.stdout.split('Noch bei dir:', 1)[1]
    assert 'KS-Ordner:' not in schluss and 'Activate.ps1' not in schluss and 'KS-Umgebung einschalten' not in schluss
    assert 'denselben Befehl' in schluss and 'noch einmal' in schluss
    assert all(p in schluss for p in ('gh auth login', 'Anmeldung in Claude Code',
                                     'git config --global user.name', 'git config --global user.email'))


def test_kopie_schon_am_ort_ohne_git_richtet_ein(welt):
    # Gegen den Klartext-Test: echte Mini-Kopie ist zugleich Quelle und Ziel.
    quelle = mini_quelle(welt)
    ziel = welt.ks_ort / 'Bau_System'
    ziel.parent.mkdir()
    quelle.rename(ziel)
    welt.quelle = ziel
    head = git_mini(ziel, 'rev-parse', 'HEAD').stdout
    eigenes = ziel / 'eigenes.txt'
    eigenes.write_text('bleibt', encoding='ascii')
    (welt.bin / 'git.cmd').rename(welt.bin / 'git-bereit.cmd')
    fake = welt.root / 'winget_fake.py'
    fake.write_text(fake.read_text(encoding='ascii').replace(
        '        state.touch()',
        "        state.touch()\n        if id == 'Git.Git':\n"
        "            (root / 'bin/git-bereit.cmd').rename(root / 'bin/git.cmd')"), encoding='ascii')
    r = ks_lauf(welt)
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(aufrufe(welt, 'install', 'Git.Git')) == 1
    assert 'KS-Kopie schon da' in r.stdout and 'MINI-PRUEFUNG' in r.stdout
    assert (welt.ks_ort / 'venv/Scripts/python.exe').is_file()
    assert eigenes.read_text() == 'bleibt' and git_mini(ziel, 'rev-parse', 'HEAD').stdout == head
    git = [json.loads(z) for z in (welt.root / 'git-aufrufe.txt').read_text().splitlines()]
    # V7: R7 prueft den lesbaren Commit mit cat-file, weiterhin erst nach Git-Start.
    assert git[0] == ['--version'] and sum('cat-file' in a for a in git) == 1
    assert not any('clone' in a for a in git)
    assert not (welt.root / 'profil/KS').exists()


@pytest.mark.parametrize('fall', ['pip', 'neustart', 'neustart_zuerst', 'python_neustart', 'winget'])
@pytest.mark.parametrize('eigener_ort', [True, False])
def test_neustart_rat_nennt_eigenen_ort(welt, fall, eigener_ort):
    # Gegen Neustart-Exit-Tests: jeder Rat bewahrt den nur im Fenster gesetzten Ort.
    mini_quelle(welt)
    welt.ks_ort = welt.root / "KS mit ' und Abstand"
    ort = welt.ks_ort
    if not eigener_ort:
        del welt.ks_ort
    szenen = {}
    optionen = {}
    if fall == 'pip':
        (welt.root / 'pip-fehler').touch()
    elif fall == 'winget':
        optionen['winget'] = welt.root / 'fehlt.cmd'
    else:
        id = PYTHON if fall == 'python_neustart' else 'GitHub.cli'
        if id == PYTHON:
            (welt.root / 'python-hkcu.json').rename(welt.root / 'python-registry-weg.json')
        szenen[id] = {'install': [0x8A15010A if fall == 'neustart_zuerst' else 0x8A150109]}
    r = ks_lauf(welt, szenen=szenen, **optionen)
    assert r.returncode == (2 if fall == 'winget' else (1 if fall in ('pip', 'neustart_zuerst') else 0)), r.stdout + r.stderr
    rat = [z for z in r.stdout.splitlines() if 'Befehl' in z and
           ('noch einmal starten' in z or 'neu starten' in z)]
    assert rat, r.stdout
    setzen = "$env:KS_SYSTEM_ORT = '" + str(ort).replace("'", "''") + "'"
    # V7: R7 fordert eine alleinstehende kopierbare Zeile neben jedem Rat,
    # nicht mehr denselben Satz. Jeder Rat behaelt seine eigene Orts-Zeile.
    zeilen = r.stdout.splitlines()
    for zeile in rat:
        index = zeilen.index(zeile)
        assert (setzen in zeilen[index + 1:index + 3]) == eigener_ort, zeile
    assert (setzen in zeilen) == eigener_ort
    if eigener_ort:
        assert not (welt.root / 'profil/KS').exists()


@pytest.mark.parametrize('fall', ['zwischenordner', 'auszug', 'vorab_halt'])
def test_meldungen_ohne_widerspruch(welt, monkeypatch, fall):
    # Gegen die vorhandenen Ergebnis-Tests: richtige Ursache statt widersprechendem Rat.
    if fall != 'auszug':
        quelle = mini_quelle(welt)
        if fall == 'zwischenordner':
            assert git_mini(quelle, 'rm', '--cached', 'requirements-adapter.txt').returncode == 0
            assert git_mini(quelle, '-c', 'user.name=Mini', '-c', 'user.email=mini@invalid',
                            'commit', '-m', 'Ohne Paketliste').returncode == 0
        else:
            welt.ks_ort = 'relativ'
            # V4: Nur das OS-Ergebnis fuer erhoehte Rechte ersetzen, nie den Vorab-Halt.
            text = SKRIPT.read_text(encoding='ascii').replace(
                '$Prinzipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)', '$true')
            skript = welt.root / 'erhoehte-rechte-probe.ps1'
            skript.write_text(text, encoding='ascii')
            monkeypatch.setattr(sys.modules[__name__], 'SKRIPT', skript)
    r = ks_lauf(welt)
    assert r.returncode == {'zwischenordner': 1, 'auszug': 0, 'vorab_halt': 2}[fall], r.stdout + r.stderr
    if fall == 'zwischenordner':
        assert 'Quelle unvollstaendig' in r.stdout
        assert 'Ziel belegt' not in r.stdout
    elif fall == 'auszug':
        schluss = r.stdout.split('Noch bei dir:', 1)[1]
        assert 'Nach Behebung' not in schluss
        assert 'Fuer KS' in schluss and 'ganze Kopie' in schluss
    else:
        assert 'Einrichtung laeuft weiter' not in r.stdout
        assert not aufrufe(welt)


@pytest.mark.parametrize('linktyp', ['', 'Junction', 'SymbolicLink'])
def test_cloud_ordner_ist_keine_verknuepfung(welt, linktyp):
    # Gegen Junction-Test: ReparsePoint allein ist auch bei Cloud-Ordnern gesetzt.
    mini_quelle(welt)
    ziel = welt.ks_ort / 'Bau_System'
    ziel.mkdir(parents=True)
    # V4: Nur Get-Item an der Dateisystem-Grenze; kein echter Cloud-Dienst.
    welt.driver.write_text(welt.driver.read_text(encoding='ascii').replace(
        '$Vorher = [Console]::OutputEncoding.CodePage', r'''
function Get-Item {
    [CmdletBinding()]
    param([string]$LiteralPath, [switch]$Force)
    if ($LiteralPath -eq (Join-Path $env:KS_SYSTEM_ORT 'Bau_System')) {
        return [pscustomobject]@{Attributes=[IO.FileAttributes]::ReparsePoint; LinkType='LINKTYP'}
    }
    Microsoft.PowerShell.Management\Get-Item @PSBoundParameters
}
$Vorher = [Console]::OutputEncoding.CodePage'''.replace('LINKTYP', linktyp)), encoding='ascii')
    r = ks_lauf(welt)
    assert r.returncode == (2 if linktyp else 0), r.stdout + r.stderr
    if linktyp:
        assert not aufrufe(welt) and not proben(welt)
        assert 'Verknuepfung' in r.stdout and ziel.is_dir() and not list(ziel.iterdir())
    else:
        assert 'KS | erfolgreich' in r.stdout and (ziel / '.git').is_dir()


def test_fehlendes_commit_objekt_ist_keine_gueltige_kopie(welt):
    # Gegen leeres .git: HEAD ist aufloesbar, aber sein Commit fehlt wirklich.
    quelle = mini_quelle(welt)
    ziel = welt.ks_ort / 'Bau_System'
    ziel.parent.mkdir()
    assert git_mini(quelle, 'clone', str(quelle), str(ziel)).returncode == 0
    ref = git_mini(ziel, 'symbolic-ref', 'HEAD').stdout.strip()
    (ziel / '.git' / ref).write_text('1' * 40 + '\n', encoding='ascii')
    assert git_mini(ziel, 'rev-parse', '--verify', 'HEAD').returncode == 0
    assert git_mini(ziel, 'cat-file', '-e', 'HEAD~0').returncode != 0
    vorher = {p.relative_to(ziel): p.read_bytes() for p in ziel.rglob('*') if p.is_file()}
    r = ks_lauf(welt)
    assert r.returncode == 2, r.stdout + r.stderr
    assert not aufrufe(welt) and not proben(welt)
    assert 'keine gueltige KS-Kopie' in r.stdout and 'KS_SYSTEM_ORT' in r.stdout
    assert not (welt.ks_ort / 'venv').exists()
    assert {p.relative_to(ziel): p.read_bytes() for p in ziel.rglob('*') if p.is_file()} == vorher


@pytest.mark.parametrize('szene', [{'list': 7}, {'install': [0x800704C7]}, {'install': [7, 9]}])
def test_laufendes_git_reicht_fuer_ks_schritt(welt, szene):
    # Gegen Programm-Fehler-Test: Git selbst startet, nur winget scheitert.
    mini_quelle(welt)
    r = ks_lauf(welt, szenen={'Git.Git': szene})
    assert r.returncode == 1, r.stdout + r.stderr
    assert 'Git.Git | fehler |' in r.stdout
    assert 'KS | erfolgreich' in r.stdout and 'KS | uebersprungen' not in r.stdout
    assert (welt.ks_ort / 'Bau_System/.git').is_dir()
    assert (welt.ks_ort / 'venv/Scripts/python.exe').is_file()
    git = [json.loads(z) for z in (welt.root / 'git-aufrufe.txt').read_text().splitlines()]
    assert ['--version'] in git and any('clone' in a for a in git)


@pytest.mark.parametrize('fall', ['einschalten', 'winget', 'pip', 'neustart',
                                 'neustart_zuerst', 'python_neustart', 'auszug'])
def test_ausgegebene_zeilen_mit_sonderzeichen_laufen(welt, fall, monkeypatch):
    # Gegen Restricted-/Neustart-Tests: komplette Zeile unveraendert ausfuehren,
    # mit allen verlangten Zeichen, nicht nur nach einem Pfad-Teilstring suchen.
    # Native pip --version nennt seinen Pfad: auch ohne Konsole muss Python
    # U+201B ausgeben koennen (cp1252 kennt dieses Zeichen nicht).
    monkeypatch.setenv('PYTHONIOENCODING', 'utf-8')
    mini_quelle(welt, echt_venv=(fall == 'einschalten'))
    welt.ks_ort = welt.root / "KS $dollar `gravis ' \u2018\u2019\u201a\u201b mit \u00fc und Abstand"
    if fall == 'auszug':
        (welt.root / 'quelle/integrity_check.py').rename(welt.root / 'pruefung-weg.py')
    if fall == 'pip':
        (welt.root / 'pip-fehler').touch()
    szene = {}
    if fall in ('neustart', 'neustart_zuerst', 'python_neustart'):
        id = PYTHON if fall == 'python_neustart' else 'GitHub.cli'
        if id == PYTHON:
            (welt.root / 'python-hkcu.json').rename(welt.root / 'registry-weg.json')
        szene[id] = {'install': [0x8A15010A if fall == 'neustart_zuerst' else 0x8A150109]}
    # V7: Host-Text als UTF-8 wie beim vorhandenen Test ohne Konsole lesen;
    # cp437 bei direkt=True kann U+2018..U+201B nicht unverfaelscht ausgeben.
    # Die ausgegebenen Zeilen werden weiterhin komplett in beiden Shells ausgefuehrt.
    r = ks_lauf(welt, szenen=szene, ohne_konsole=True,
                **({'winget': welt.root / 'fehlt.cmd'} if fall == 'winget' else {}))
    assert r.returncode == (2 if fall == 'winget' else
                           1 if fall in ('pip', 'neustart_zuerst') else 0), r.stdout + r.stderr
    if fall == 'einschalten':
        befehle = [z for z in r.stdout.splitlines() if z.startswith('powershell -NoExit ')]
        # Alter Stand druckt den Befehl noch im Erklaersatz: auch ihn wirklich
        # ausfuehren, damit Verify RED die Expansion statt nur das Format belegt.
        if not befehle:
            alt, = [z for z in r.stdout.splitlines() if z.startswith('4. KS-Umgebung einschalten: ')]
            befehl = alt.split(': ', 1)[1].split('; danach', 1)[0]
            befehle = [befehl, befehl]
        assert len(befehle) == 2, r.stdout
        python = welt.ks_ort / 'venv/Scripts/python.exe'
        env = dict(umgebung_ohne_tokens(), PSExecutionPolicyPreference='Restricted',
                   USERPROFILE=str(welt.root / 'profil'))
        eingabe = "python -c \"import sys; print('AKTIV='+sys.executable.encode('utf-8').hex())\"\nexit\n"
        for shell in ([PS, '-NoProfile', '-NonInteractive', '-Command', befehle[0]],
                      f'"{os.environ["COMSPEC"]}" /d /c {befehle[1]}'):
            aktiv = subprocess.run(shell, input=eingabe, capture_output=True, text=True,
                errors='replace', env=env, cwd=welt.root, timeout=120, **verborgen_kwargs())
            assert aktiv.returncode == 0, aktiv.stdout + aktiv.stderr
            assert 'AKTIV=' + str(python).encode('utf-8').hex() in aktiv.stdout, aktiv.stdout + aktiv.stderr
            assert not aktiv.stderr
    else:
        setzen = "$env:KS_SYSTEM_ORT = '" + ''.join(
            c * 2 if c in "'\u2018\u2019\u201a\u201b" else c for c in str(welt.ks_ort)) + "'"
        zeilen = [z for z in r.stdout.splitlines() if '$env:KS_SYSTEM_ORT = ' in z]
        assert zeilen and all(z == setzen for z in zeilen), r.stdout
        for zeile in zeilen:
            probe = subprocess.run([PS, '-NoProfile', '-NonInteractive', '-Command', zeile +
                '; [BitConverter]::ToString([Text.Encoding]::UTF8.GetBytes($env:KS_SYSTEM_ORT))'],
                capture_output=True, text=True, cwd=welt.root, stdin=subprocess.DEVNULL,
                timeout=120, **verborgen_kwargs())
            assert probe.returncode == 0 and not probe.stderr, probe.stdout + probe.stderr
            assert probe.stdout.strip() == str(welt.ks_ort).encode('utf-8').hex('-').upper()


@pytest.fixture
def freies_laufwerk():
    # Win32-Mutex fuer alle Prozesse dieser Sitzung, auch bei xdist worksteal.
    # INFINITE wartet auf Freigabe statt einer lastabhaengigen Stoppuhr;
    # Windows gibt den Besitz auch beim Tod eines Workers frei (WAIT_ABANDONED).
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.WaitForSingleObject.restype = ctypes.c_uint32
    kernel.ReleaseMutex.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    griff = kernel.CreateMutexW(None, False, r'Local\KS-Test-ks-einrichten-Laufwerk')
    assert griff, ctypes.get_last_error()
    besitzt = False
    try:
        status = kernel.WaitForSingleObject(griff, 0xFFFFFFFF)
        assert status in (0, 0x80), (status, ctypes.get_last_error())
        besitzt = True
        belegt = {p.upper().rstrip('\\/') for p in os.listdrives()}
        yield next(b + ':' for b in 'ZYXWVUTSRQPONMLKJIHGFED' if b + ':' not in belegt)
    finally:
        if besitzt:
            assert kernel.ReleaseMutex(griff), ctypes.get_last_error()
        assert kernel.CloseHandle(griff), ctypes.get_last_error()


def test_quelle_im_laufwerksstamm_bleibt_stamm(welt, freies_laufwerk):
    # Naechster: test_klon_traegt_safe_directory_nur_fuer_den_aufruf (Klon-Quelle);
    # neu: echter Laufwerksstamm, absolute Quelle und genau ein Git-Trenner.
    quelle = mini_quelle(welt)
    laufwerk = freies_laufwerk
    subst = str(Path(os.environ['SystemRoot']) / 'System32/subst.exe')
    def zuordnen(*args):
        return subprocess.run([subst, laufwerk, *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    try:
        r = zuordnen(str(quelle))
        assert r.returncode == 0, r.stdout + r.stderr
        welt.quelle = Path(laufwerk + '\\')
        r = ks_lauf(welt)
        assert r.returncode == 0, r.stdout + r.stderr
        assert f'KS: Quelle {laufwerk}\\ | Ort ' in r.stdout, r.stdout
        zeilen = [json.loads(z) for z in (welt.root / 'git-aufrufe.txt').read_text().splitlines()]
        klon, = [z for z in zeilen if 'clone' in z]
        # V7: Nur absoluter Stamm ist Vertrag, nicht die Git-Schreibweise X:/.;
        # X: bleibt verboten, X:/ und X:/. erfuellen denselben Quell-Vertrag.
        assert klon[:3] == ['-c', f'safe.directory={laufwerk}/.git', 'clone'], klon
        assert klon[3].startswith(laufwerk + '/'), klon
        assert 'KS | erfolgreich' in r.stdout and 'MINI-PRUEFUNG' in r.stdout
        assert (welt.ks_ort / 'Bau_System/integrity_check.py').is_file()
    finally:
        r = zuordnen('/D')
        assert r.returncode == 0, r.stdout + r.stderr
    assert laufwerk not in {p.upper().rstrip('\\/') for p in os.listdrives()}


@pytest.mark.parametrize('ganz', [True, False])
def test_fehlendes_laufwerk_haelt_vorher(welt, ganz, freies_laufwerk):
    # Gegen Network-Test: echtes nicht vorhandenes Laufwerk, keine DriveInfo-Attrappe.
    if ganz:
        mini_quelle(welt)
    welt.ks_ort = freies_laufwerk + '\\KS-Test'
    r = lauf(welt, ['GitHub.cli'])
    assert r.returncode == (2 if ganz else 0), r.stdout + r.stderr
    if ganz:
        assert not aufrufe(welt) and not proben(welt)
        assert 'Laufwerk' in r.stdout and 'KS_SYSTEM_ORT' in r.stdout
        assert 'Vor der ersten Aktion abgebrochen' in r.stdout
    else:
        assert len(aufrufe(welt, 'install')) == 1 and proben(welt) == ['gh --version']
        assert 'KS NICHT abgelegt' in r.stdout
    assert not (welt.root / 'profil/KS').exists()


# E2: laut Auftrag nur diese Datei, seriell ohne -n; neue Tests einzeln mit -k.
# Testnummern entsprechen E2/Tests im geprueften RV-5-W1-Plan.
def e2_spur(welt, art=None):
    p = welt.root / 'e2.jsonl'
    zeilen = [json.loads(z) for z in p.read_text(encoding='utf-8-sig').splitlines()] if p.exists() else []
    return [z for z in zeilen if art is None or z['art'] == art]


def e2_ohne(welt, windowsapps=False):
    shutil.copyfile(welt.winget, welt.root / 'winget-vorrat.cmd')
    if windowsapps:
        ort = welt.root / 'local/Microsoft/WindowsApps'
        ort.mkdir(parents=True)
        welt.winget.rename(ort / 'winget.cmd')
    else:
        welt.winget.rename(welt.root / 'winget-aus.cmd')


def e2_keine_module(welt):
    assert not [z for z in e2_spur(welt) if z['art'] in
                ('download', 'hash', 'expand', 'extracted', 'signature', 'import', 'repair')]


def e2_halt(welt, r, rat='alias'):
    assert r.returncode == 1, r.stdout + r.stderr
    if rat == 'alias':
        assert 'App-Ausfuehrungsalias' in r.stdout and 'Microsoft Store' in r.stdout
        assert 'neu starten' in r.stdout
    else:
        assert rat in ('herausgeber', 'token', 'core')
        assert 'App-Ausfuehrungsalias' not in r.stdout and 'Microsoft Store' not in r.stdout
        assert '60 Anfragen je Stunde' not in r.stdout
        if rat == 'herausgeber':
            assert 'neu starten' not in r.stdout and 'Neustart' not in r.stdout
        else:
            assert 'neu starten' in r.stdout
            assert 'Ein Werkzeug von Microsoft wird geladen' not in r.stdout
    assert not aufrufe(welt, 'list') and not aufrufe(welt, 'install') and not proben(welt)
    assert 'KS |' not in r.stdout and 'KS NICHT' not in r.stdout
    assert len(e2_spur(welt, 'repair')) <= 1


def test_e2_01_normalfall(welt):
    r = lauf(welt, ['GitHub.cli'], automatisch=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert aufrufe(welt, 'search') == [E2_SEARCH]
    assert not e2_spur(welt, 'register')
    e2_keine_module(welt)
    assert len(aufrufe(welt, 'install')) == 1


def test_e2_02_windowsapps_ohne_rueckstufung(welt):
    e2_ohne(welt, windowsapps=True)
    # Echte OS-Grenze im Kindprozess umgelenkt: beide Schreibwege treffen den Hive.
    # Der Elternprozess liest nur zum Vergleich, er schreibt den echten PATH nie.
    import winreg
    def benutzer_path():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
                return winreg.QueryValueEx(key, 'Path')
        except FileNotFoundError:
            # Fehlender Schluessel/Wert ist nicht dasselbe wie ein leerer PATH.
            return None

    vorher = benutzer_path()
    try:
        r = lauf(welt, ['GitHub.cli'], automatisch=True,
                 e2={'package': 'present', 'registry_sandbox': True})
    finally:
        unveraendert = benutzer_path() == vorher
        assert unveraendert, 'Echter Benutzer-PATH veraendert (Wert wird nicht ausgegeben)'
    assert r.returncode == 0, r.stdout + r.stderr
    assert not e2_spur(welt, 'register')
    e2_keine_module(welt)
    assert aufrufe(welt, 'search') == [E2_SEARCH]
    assert len(aufrufe(welt, 'install')) == 1
    assert (welt.root / 'user-path-unveraendert.txt').read_text().strip() == 'True', 'Skript schreibt Benutzer-PATH'
    assert str(welt.root / 'local/Microsoft/WindowsApps') in (welt.root / 'prozess-path.txt').read_text(encoding='utf-8-sig')


@pytest.mark.parametrize('code', [0, 0x8A15000F])
def test_e2_03_registrieren(welt, code):
    e2_ohne(welt)
    r = lauf(welt, ['GitHub.cli'], automatisch=True, e2={'search': [code, 0]})
    assert r.returncode == 0, r.stdout + r.stderr
    assert [z['argumente'] for z in e2_spur(welt, 'register')] == [[True, 'Microsoft.DesktopAppInstaller_8wekyb3d8bbwe']]
    if code == 0:
        e2_keine_module(welt)
    else:
        a, = e2_spur(welt, 'repair')
        assert a['argumente'][:2] == ['', False]
    assert len(aufrufe(welt, 'search')) == (1 if code == 0 else 2)
    assert len(aufrufe(welt, 'install')) == 1


def test_e2_04_fehlendes_winget(welt):
    e2_ohne(welt)
    r = lauf(welt, ['GitHub.cli'], automatisch=True, e2={'register': 'throw'})
    assert r.returncode == 0, r.stdout + r.stderr
    a, = e2_spur(welt, 'repair')
    assert a['argumente'][:2] == ['v1.30.320', False]
    assert str(welt.root / 'local/Microsoft/WindowsApps') in a['argumente'][2]
    assert len(aufrufe(welt, 'install')) == 1
    assert [z['art'] for z in e2_spur(welt) if z['art'] not in ('register', 'package')] == [
        'download', 'hash', 'extracted', 'signature', 'signature', 'signature', 'signature', 'import', 'repair']
    assert e2_spur(welt, 'download')[0]['argumente'] == [
        'https://www.powershellgallery.com/api/v2/package/Microsoft.WinGet.Client/1.30.320', 'SilentlyContinue']
    assert e2_spur(welt, 'hash')[0]['argumente'] == ['SHA512']
    assert e2_spur(welt, 'import')[0]['argumente'][1] is True
    signatures = [z['argumente'][0] for z in e2_spur(welt, 'signature')]
    assert all(p.endswith(f) for p, f in zip(signatures, E2_FILES, strict=True))
    modul = Path(e2_spur(welt, 'extracted')[0]['argumente'][0])
    ordner = modul.parent
    assert ordner.parent == welt.root and ordner.name.startswith('ks-winget-')
    assert modul == ordner / 'modul'
    assert signatures == [str(modul / f) for f in E2_FILES]
    assert e2_spur(welt, 'import')[0]['argumente'][0] == str(modul / E2_FILES[0])
    assert ordner.is_dir() and str(ordner) in r.stdout


@pytest.mark.parametrize('kaputt', [False, True])
def test_e2_16_entpacken_ohne_archive_modul(welt, kaputt):
    # Gegen e2_04: echtes Zip und defektes Paket, Archive-Modul wirft immer.
    # V1: PS5.1 hat kein Python-main; der echte Ablauf muss das Zip entpacken.
    r = lauf(welt, ['GitHub.cli'], automatisch=True,
             e2={'search': [0x8A15000F, 0], 'zip_kaputt': kaputt})
    assert not e2_spur(welt, 'expand'), r.stdout + r.stderr
    if kaputt:
        e2_halt(welt, r)
        assert 'winget | fehler | Modul entpacken:' in r.stdout
        assert [z['art'] for z in e2_spur(welt)] == ['download', 'hash']
        assert not e2_spur(welt, 'signature')
        assert not e2_spur(welt, 'import') and not e2_spur(welt, 'repair')
    else:
        assert r.returncode == 0, r.stdout + r.stderr
        modul = Path(e2_spur(welt, 'extracted')[0]['argumente'][0])
        assert modul.name == 'modul' and modul.parent.parent == welt.root
        assert (modul.parent / 'modul.zip').is_file()
        for name in E2_FILES:
            assert (modul / name).read_text(encoding='ascii') == 'test-module-file'
        assert len(e2_spur(welt, 'signature')) == 4
        assert len(e2_spur(welt, 'import')) == len(e2_spur(welt, 'repair')) == 1
        assert len(aufrufe(welt, 'install')) == 1


@pytest.mark.parametrize('register,package', [('none', 'empty'), ('throw', 'present'), ('throw', 'throw')])
def test_e2_05_unklar_ist_nicht_fehlend(welt, register, package):
    e2_ohne(welt)
    r = lauf(welt, ['GitHub.cli'], automatisch=True, e2={'register': register, 'package': package})
    e2_halt(welt, r)
    e2_keine_module(welt)
    assert ('register-testfehler' if register == 'throw' else 'winget') in r.stdout
    if package == 'throw':
        assert 'package-testfehler' in r.stdout


def test_e2_06_explizites_winget_nicht_reparieren(welt):
    r = lauf(welt, ['GitHub.cli'], e2={'search': [0x8A15000F]})
    assert r.returncode == 0, r.stdout + r.stderr
    assert '0x8A15000F' in r.stdout
    assert not e2_spur(welt, 'register')
    e2_keine_module(welt)
    assert aufrufe(welt, 'search') == [E2_SEARCH] and len(aufrufe(welt, 'install')) == 1


@pytest.mark.parametrize('code', [0x8A150001, 0x8A150014, 'throw'])
def test_e2_07_suchwackler_laeuft_weiter(welt, code):
    if code == 'throw':
        # V4: nativer Start ist Systemgrenze; PS-Attrappe wirft nur fuer search.
        (welt.root / 'winget-throw.ps1').write_text(
            "if ($args[0] -eq 'search') { throw 'search-start-testfehler' }\n"
            "& (Join-Path $env:FAKE_ROOT 'bin/winget.cmd') @args\n", encoding='ascii')
    cfg = {'search_throw': True} if code == 'throw' else {'search': [code]}
    r = lauf(welt, ['GitHub.cli'], automatisch=True, e2=cfg)
    assert r.returncode == 0, r.stdout + r.stderr
    assert ('search-start-testfehler' if code == 'throw' else f'0x{code:08X}') in r.stdout
    e2_keine_module(welt)
    assert len(aufrufe(welt, 'install')) == 1


@pytest.mark.parametrize('version_code', [0, 9])
def test_e2_08_quelle_ohne_versionswechsel(welt, version_code):
    r = lauf(welt, ['GitHub.cli'], automatisch=True,
             e2={'search': [0x8A15000F, 0], 'version_code': version_code})
    assert aufrufe(welt, '--version') == [['--version']]
    if version_code:
        e2_halt(welt, r)
        e2_keine_module(welt)
        assert '9 (0x00000009)' in r.stdout
    else:
        assert r.returncode == 0, r.stdout + r.stderr
        a, = e2_spur(welt, 'repair')
        assert a['argumente'][:2] == ['', False]
        assert aufrufe(welt, 'search') == [E2_SEARCH, E2_SEARCH]


@pytest.mark.parametrize('datei,fehler', [(None, 'hash')] + [(f, s) for f in E2_FILES for s in ('status', 'subject')])
def test_e2_09_modul_vertrauen_vor_import(welt, datei, fehler):
    cfg = {'search': [0x8A15000F]}
    if fehler == 'hash':
        cfg['hash'] = '00'
    else:
        cfg.update(bad_file=datei, signature_status='NotSigned' if fehler == 'status' else 'Valid',
                   subject='CN=Foreign Corporation' if fehler == 'subject' else 'CN=Microsoft Corporation')
    r = lauf(welt, ['GitHub.cli'], automatisch=True, e2=cfg)
    e2_halt(welt, r)
    assert not e2_spur(welt, 'import') and not e2_spur(welt, 'repair')
    assert ('Pruefsumme' if fehler == 'hash' else 'Signatur') in r.stdout
    if datei:
        assert datei in r.stdout


@pytest.mark.parametrize('fall', ['A', 'B'])
@pytest.mark.parametrize('fehler', ['throw', 'missing', 'search'])
def test_e2_10_reparatur_hoechstens_einmal(welt, fall, fehler):
    cfg = {'repair': fehler if fehler != 'search' else 'ok'}
    if fall == 'A':
        e2_ohne(welt)
        cfg.update(register='throw', search=[0x8A15000F] if fehler == 'search' else [0])
    else:
        cfg['search'] = [0x8A15000F, 0x8A15000F if fehler == 'search' else 0]
        if fehler == 'missing':
            cfg['repair'] = 'remove'
    r = lauf(welt, ['GitHub.cli'], automatisch=True, e2=cfg)
    e2_halt(welt, r)
    assert len(e2_spur(welt, 'repair')) == 1
    assert ('repair-testfehler' if fehler == 'throw' else ('winget' if fehler == 'missing' else '0x8A15000F')) in r.stdout
    if fall == 'A':
        assert '60 Anfragen je Stunde' in r.stdout and '403' in r.stdout and '429' in r.stdout


@pytest.mark.parametrize('fall', ['A', 'B'])
@pytest.mark.parametrize('paket', ['Microsoft.DesktopAppInstaller', 'Microsoft.Winget.Source'])
@pytest.mark.parametrize('publisher', ['CN=Microsoft Corporation, O=Microsoft Corporation',
                                      'CN=Foreign Corporation', 'CN=Microsoft Corporation X', 'missing', 'throw'])
def test_e2_11_herausgeber_genau(welt, publisher, paket, fall):
    cfg = {'publisher': publisher, 'publisher_name': paket}
    if fall == 'A':
        e2_ohne(welt)
        cfg['register'] = 'throw'
    else:
        cfg['search'] = [0x8A15000F, 0]
    r = lauf(welt, ['GitHub.cli'], automatisch=True, e2=cfg)
    if publisher == 'CN=Microsoft Corporation, O=Microsoft Corporation':
        assert r.returncode == 0, r.stdout + r.stderr
        vorab = ['Microsoft.DesktopAppInstaller'] if fall == 'A' else []
        assert [z['argumente'][0] for z in e2_spur(welt, 'package')] == vorab + [
            'Microsoft.DesktopAppInstaller', 'Microsoft.Winget.Source']
    else:
        e2_halt(welt, r, rat='herausgeber')
        assert 'Herausgeber' in r.stdout
        assert 'winget nicht benutzen' in r.stdout
        assert 'Befehl nicht noch einmal starten' in r.stdout and 'bevor das Paket geprueft ist' in r.stdout
        assert f'Get-AppxPackage -Name {paket} | Select-Object Name, Publisher, PackageFullName' in r.stdout
        assert 'CN=Microsoft Corporation' in r.stdout
        if publisher == 'throw':
            assert 'publisher-query-testfehler' in r.stdout


@pytest.mark.parametrize('namen', [('GH_TOKEN',), ('GITHUB_TOKEN',), ('GH_TOKEN', 'GITHUB_TOKEN')])
@pytest.mark.parametrize('fall', ['A', 'B', 'Z1', 'Z2'])
def test_e2_12_token_nur_vorhandensein(welt, namen, fall):
    cfg = {}
    if fall in ('A', 'Z2'):
        e2_ohne(welt)
        cfg['register'] = 'throw' if fall == 'A' else 'find'
    if fall == 'B':
        cfg['search'] = [0x8A15000F]
    tokens = {name: 'invented-test-value-' + name for name in namen}
    r = lauf(welt, ['GitHub.cli'], automatisch=True, e2=cfg, tokens=tokens)
    e2_keine_module(welt)
    assert not any(v in r.stdout + r.stderr for v in tokens.values())
    assert (welt.root / 'tokens-unveraendert.txt').read_text().strip() == 'True'
    if fall in ('A', 'B'):
        e2_halt(welt, r, rat='token')
        assert 'Fenster ohne diese Variablen' in r.stdout
        assert 'Windows PowerShell 5.1' not in r.stdout
        for name in namen:
            assert name in r.stdout and f'Remove-Item Env:{name}' in r.stdout
    else:
        assert r.returncode == 0, r.stdout + r.stderr
        assert len(aufrufe(welt, 'install')) == 1


@pytest.mark.parametrize('fall', ['soll', 'ziel'])
def test_e2_13_eingaben_vor_bereitstellung(welt, fall):
    if fall == 'ziel':
        mini_quelle(welt)
        welt.ks_ort = welt.root / 'ks-ort'
        ziel = welt.ks_ort / 'Bau_System'
        ziel.mkdir(parents=True)
        (ziel / 'fremd.txt').write_text('nicht anfassen', encoding='ascii')
    e2_ohne(welt)
    r = lauf(welt, ['GitHub.cli'], automatisch=True, roh='{' if fall == 'soll' else None)
    assert r.returncode == 2, r.stdout + r.stderr
    assert not e2_spur(welt) and not aufrufe(welt) and not proben(welt)
    assert 'Vor der ersten Aktion abgebrochen' in r.stdout


@pytest.mark.parametrize('fall', ['fehlt', 'quelle', 'gesund'])
def test_e2_14_core_nur_gesund(welt, fall):
    cfg = {'edition': 'Core'}
    if fall == 'fehlt':
        e2_ohne(welt)
    elif fall == 'quelle':
        cfg['search'] = [0x8A15000F]
    r = lauf(welt, ['GitHub.cli'], automatisch=True, e2=cfg)
    e2_keine_module(welt)
    assert not e2_spur(welt, 'register')
    if fall == 'gesund':
        assert r.returncode == 0, r.stdout + r.stderr
        assert len(aufrufe(welt, 'install')) == 1
    else:
        e2_halt(welt, r, rat='core')
        assert "powershell -NoProfile -ExecutionPolicy Bypass -File '" in r.stdout
        assert 'Windows PowerShell 5.1' in r.stdout
        assert 'Remove-Item Env:' not in r.stdout


@pytest.mark.parametrize('code', [0, 0x8A15000F])
def test_e2_15_registrieren_wirft_winget_trotzdem_da(welt, code):
    # Naechster Bestand: e2_03 kennt nur gelungenes Registrieren, e2_05 kein winget.
    # Nur dieser Test faengt die Paket-Abfrage/feste Reparatur trotz gefundenem winget.
    e2_ohne(welt)
    r = lauf(welt, ['GitHub.cli'], automatisch=True,
             e2={'register': 'throw_find', 'package': 'throw', 'search': [code, 0]})
    assert r.returncode == 0, r.stdout + r.stderr
    assert [z['argumente'] for z in e2_spur(welt, 'register')] == [
        [True, 'Microsoft.DesktopAppInstaller_8wekyb3d8bbwe']]
    assert 'Hinweis: register-testfehler' in r.stdout
    if code == 0:
        e2_keine_module(welt)
        assert not e2_spur(welt, 'package')
        assert aufrufe(welt, 'search') == [E2_SEARCH]
    else:
        # Paket-Abfragen sind nur NACH der normalen Fall-B-Reparatur erlaubt.
        # Die Attrappe wirft davor; danach beantwortet sie die Herausgeber-Pruefung.
        a, = e2_spur(welt, 'repair')
        assert a['argumente'][:2] == ['', False]
        spur = [z['art'] for z in e2_spur(welt)]
        assert spur.index('repair') < spur.index('package')
        assert aufrufe(welt, 'search') == [E2_SEARCH, E2_SEARCH]
        assert aufrufe(welt, '--version') == [['--version']]
    assert len(aufrufe(welt, 'install')) == 1

