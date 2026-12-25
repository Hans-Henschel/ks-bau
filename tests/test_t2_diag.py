"""Wegwerf-Diagnose #5572 T2 (nur Zweig probe/5572-t2, nie nach main). Gibt Werte aus, prueft nichts."""
import json
import os
import shutil
import subprocess
import sys

from _ks_freigabe_hilfe import ID, REPO, WRAPPER, Welt, besitzer_sid, powershell, ps
from start_hilfe import verborgen_kwargs
from test_ks_freigabe_probe import skript_funktionen

NODE = r"""
const {execFile}=require('child_process');
const zeig=(name,args)=>new Promise(r=>execFile('python',args,{windowsHide:true,encoding:'utf8',timeout:60000},(e,o,s)=>{
  console.log('--- '+name+' code='+(e?e.code:0)+' signal='+(e?e.signal:'')+'\n'+o+s);r();}));
(async()=>{
 console.log('PATH-Kopf', (process.env.PATH||process.env.Path||'').split(';').slice(0,4));
 console.log('Env-Namen mit path:', Object.keys(process.env).filter(k=>/^path$/i.test(k)));
 await zeig('wer', ['-c','import sys,importlib.util as u;print(sys.executable);print(sys.prefix);print(sys.base_prefix);print(sys.version);print("tzdata",getattr(u.find_spec("tzdata"),"origin",None))']);
 await zeig('zone', ['-c','from zoneinfo import ZoneInfo;print(ZoneInfo("Europe/Berlin"))']);
 await zeig('compose', ['-c','import sys;sys.path.insert(0,"scripts");import session_label as s;print(s.compose_label("G:/01_Agent","2026-01-15T20:46:00.000Z"))']);
 const t=Date.now(); await zeig('bruecke', ['scripts/session_label.py','--cwd','G:\\01_Agent','--zeit-override','2026-01-15T20:46:00.000Z']);
 console.log('bruecke ms', Date.now()-t);
})();
"""


def test_t2_titel():
    print("\npytest-Python", sys.executable, "| which python:", shutil.which("python"), "| node:", shutil.which("node"))
    for name, extra in (("wie Test", verborgen_kwargs()), ("ohne verborgen", {})):
        r = subprocess.run([shutil.which("node"), "-e", NODE], cwd=REPO, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300, **extra)
        print("=====", name, "rc", r.returncode, "\n" + r.stdout + r.stderr)
    r = subprocess.run([shutil.which("node"), str(REPO / "tests/opencode_alltag.test.mjs")], cwd=REPO,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=300, **verborgen_kwargs())
    print("===== JS-Suite rc", r.returncode)
    print("\n".join(z for z in (r.stdout + r.stderr).splitlines() if "FAIL" in z or "DIAG" in z or "ERGEBNIS" in z)[:6000])


def test_t2_sperre(tmp_path):
    for teil, stop in (("skript", False), ("skript", True), ("freigabe", True)):
        basis = tmp_path / f"{teil}{int(stop)}"
        basis.mkdir()
        w = Welt(basis).freigabe()
        quelle = w.datei if teil == "freigabe" else w.ordner / "skript.ps1"
        owner = besitzer_sid(w.datei)
        probe = (
            "Write-Output ('h=' + [string]$h.GetType().Name + ' CanRead=' + $h.CanRead); "
            "try { $z=[IO.File]::Open(" + ps(quelle) + ",'Open','Read','Read'); Write-Output 'Zweitoeffnen im selben Prozess: GELUNGEN'; $z.Dispose() } "
            "catch { Write-Output ('Zweitoeffnen: ' + $_.Exception.Message) }; "
            "cmd /c type " + ps(quelle) + " 2>&1 | Select-Object -First 2; ")
        code = (("$ErrorActionPreference='Stop'; " if stop else "")
                + "Write-Output ('Pfadlaenge ' + " + ps(quelle) + ".Length); "
                + "$h = [IO.File]::Open(" + ps(quelle) + ", [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None); "
                + "try { " + probe + "& " + ps(WRAPPER) + " -Wurzel " + ps(w.wurzel)
                + " -ErwarteterBesitzer " + ps(owner) + " } finally { $h.Dispose() }")
        lauf = powershell(["-Command", code])
        print(f"\n===== teil={teil} Stop={stop} rc={lauf.returncode} quelle={quelle}")
        for strom in (lauf.stdout, lauf.stderr):
            print(strom if isinstance(strom, str) else strom.decode("utf-8", "replace"))
        aus = w.wurzel / "ausgang" / (ID + ".json")
        print("Ausgang:", aus.read_text(encoding="utf-8-sig")[:900] if aus.exists() else "fehlt")


PRIV = r"""
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class T2Priv {
  [StructLayout(LayoutKind.Sequential, Pack=1)] public struct TP { public int Count; public long Luid; public int Attr; }
  [DllImport("advapi32.dll", SetLastError=true)] static extern bool OpenProcessToken(IntPtr p, int a, out IntPtr t);
  [DllImport("advapi32.dll", SetLastError=true, CharSet=CharSet.Unicode)] static extern bool LookupPrivilegeValueW(string s, string n, out long l);
  [DllImport("advapi32.dll", SetLastError=true)] static extern bool AdjustTokenPrivileges(IntPtr t, bool d, ref TP n, int len, IntPtr p, IntPtr r);
  [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
  public static string Aus(string name) {
    IntPtr t; if(!OpenProcessToken(GetCurrentProcess(), 0x28, out t)) return "token " + Marshal.GetLastWin32Error();
    TP tp = new TP(); tp.Count = 1; tp.Attr = 0; if(!LookupPrivilegeValueW(null, name, out tp.Luid)) return "lookup " + Marshal.GetLastWin32Error();
    bool ok = AdjustTokenPrivileges(t, false, ref tp, 0, IntPtr.Zero, IntPtr.Zero); return name + " aus: ok=" + ok + " err=" + Marshal.GetLastWin32Error();
  }
}
'@
"""


def test_t2_loesch(tmp_path):
    for name, aus in (("unveraendert", []), ("ohne Backup/Restore", ["SeBackupPrivilege", "SeRestorePrivilege"])):
        ordner = tmp_path / ("ziel" + str(len(aus)))
        ordner.mkdir()
        code = (PRIV if aus else "") + "".join(f"Write-Output ([T2Priv]::Aus('{p}'))\n" for p in aus) + (
            "whoami; whoami /priv; whoami /groups | Select-String 'Mandatory|Administrators'\n"
            "$d = " + ps(ordner) + "\n"
            "$sid = '*' + [Security.Principal.WindowsIdentity]::GetCurrent().User.Value\n"
            "icacls.exe $d /deny ($sid + ':(DC)') ($sid + ':(OI)(IO)(DE)')\n"
            "try {\n"
            "  $f = Join-Path $d 'eigen.txt'; 'x' | Set-Content -LiteralPath $f; icacls.exe $d; icacls.exe $f\n"
            "  try { [IO.File]::Delete($f); 'direktes Loeschen: GELUNGEN' } catch { 'direktes Loeschen: ' + $_.Exception.Message }\n"
            "  $out = @(Test-Schreibbar $d 3>&1); $rest = @(Get-ChildItem -LiteralPath $d)\n"
            "  'ERGEBNIS {0}|{1}' -f $out[-1], $rest.Count\n"
            "} finally { $null = icacls.exe $d /remove:d $sid }")
        r = skript_funktionen(tmp_path, "probe_nutzer.ps1", code)
        print(f"\n===== {name} rc={r.returncode}")
        print(r.stdout.decode("cp850", "replace"), r.stderr.decode("cp850", "replace"))
