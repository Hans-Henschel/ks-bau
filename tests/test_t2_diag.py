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
    teile = os.environ.get("PATH", "").split(os.pathsep)
    print("PATH (%d Eintraege):" % len(teile))
    for i, t in enumerate(teile):
        if "python" in t.lower() or "venv" in t.lower() or i < 8 or os.path.exists(os.path.join(t, "python.exe")):
            print("  ", i, repr(t), "python.exe" if os.path.exists(os.path.join(t, "python.exe")) else "")
    venv = os.path.dirname(sys.executable)
    r = subprocess.run([shutil.which("node"), str(REPO / "tests/opencode_alltag.test.mjs")], cwd=REPO,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=300, env=dict(os.environ, PATH=venv + os.pathsep + os.environ["PATH"]), **verborgen_kwargs())
    print("===== Gegenprobe: venv vorn, JS-Suite rc", r.returncode, (r.stdout.strip().splitlines() or [""])[-1][:200])
    print("\n".join(z for z in r.stdout.splitlines() if "ERGEBNIS" in z))
    return
    for name, extra in (("wie Test", verborgen_kwargs()), ("ohne verborgen", {})):
        r = subprocess.run([shutil.which("node"), "-e", NODE], cwd=REPO, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300, **extra)
        print("=====", name, "rc", r.returncode, "\n" + r.stdout + r.stderr)
    r = subprocess.run([shutil.which("node"), str(REPO / "tests/opencode_alltag.test.mjs")], cwd=REPO,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=300, **verborgen_kwargs())
    print("===== JS-Suite rc", r.returncode)
    print("\n".join(z for z in (r.stdout + r.stderr).splitlines() if "FAIL" in z or "DIAG" in z or "ERGEBNIS" in z)[:6000])


KSOPEN = r"""
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class T2Open {
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] static extern IntPtr CreateFileW(string p,uint a,uint s,IntPtr sa,uint c,uint f,IntPtr t);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
  public static string Probe(string p, uint access, uint flags) {
    IntPtr h = CreateFileW(p, access, 1U, IntPtr.Zero, 3, flags, IntPtr.Zero);
    if(h == new IntPtr(-1)) return "access=" + access.ToString("X8") + " flags=" + flags.ToString("X8") + " -> Fehler " + Marshal.GetLastWin32Error();
    CloseHandle(h); return "access=" + access.ToString("X8") + " flags=" + flags.ToString("X8") + " -> OFFEN trotz Sperre";
  }
}
'@
"""


def test_t2_sperre(tmp_path):
    for teil, aus in (("skript", []), ("skript", ["SeBackupPrivilege", "SeRestorePrivilege"]), ("freigabe", [])):
        basis = tmp_path / f"{teil}{len(aus)}"
        basis.mkdir()
        w = Welt(basis).freigabe()
        quelle = w.datei if teil == "freigabe" else w.ordner / "skript.ps1"
        owner = besitzer_sid(w.datei)
        probe = "".join("Write-Output ([T2Open]::Probe(%s, [uint32]%d, [uint32]%d)); " % (ps(quelle), a, f)
                        for a, f in ((0x80020000, 0x02200000), (0x80020000, 0x00200000), (0x80000000, 0x02200000),
                                     (0x80000000, 0x00000080), (0x00020000, 0x02200000), (0x80030000, 0x02200000)))
        code = (KSOPEN + (PRIV if aus else "") + "\n" + "".join(f"Write-Output ([T2Priv]::Aus('{p}'))\n" for p in aus)
                + "$h = [IO.File]::Open(" + ps(quelle) + ", [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None)\n"
                + "try { " + probe + "& " + ps(WRAPPER) + " -Wurzel " + ps(w.wurzel)
                + " -ErwarteterBesitzer " + ps(owner) + " } finally { $h.Dispose() }")
        datei = basis / "lauf.ps1"
        datei.write_text(code, encoding="utf-8-sig")
        lauf = powershell(["-File", datei])
        print(f"\n===== teil={teil} Rechte aus={aus} rc={lauf.returncode}")
        for strom in (lauf.stdout, lauf.stderr):
            print(strom if isinstance(strom, str) else strom.decode("utf-8", "replace"))
        a = w.wurzel / "ausgang" / (ID + ".json")
        print("Ausgang:", a.read_text(encoding="utf-8-sig")[:400] if a.exists() else "fehlt")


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
            "& \"$env:SystemRoot\\System32\\whoami.exe\"; & \"$env:SystemRoot\\System32\\whoami.exe\" /priv | Select-String 'SeBackup|SeRestore|SeTakeOwn|SeSecurity'; & \"$env:SystemRoot\\System32\\whoami.exe\" /groups | Select-String 'Mandatory|Administrators'\n"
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


def test_t2_loesch_echter_test(tmp_path, monkeypatch):
    """Der unveraenderte Test, einmal nur mit abgeschalteten Rechten vor seinem Code."""
    import test_ks_freigabe_probe as T
    echt = T.skript_funktionen
    for name, aus in (("unveraendert", []), ("ohne Backup/Restore", ["SeBackupPrivilege", "SeRestorePrivilege"])):
        vor = (PRIV + "\n" + "".join(f"$null = [T2Priv]::Aus('{p}')\n" for p in aus)) if aus else ""
        monkeypatch.setattr(T, "skript_funktionen", lambda t, s, c, vor=vor: echt(t, s, vor + c))
        ziel = tmp_path / str(len(aus))
        ziel.mkdir()
        try:
            T.test_schreibprobe_bleibt_wahr_wenn_nur_das_loeschen_verweigert_ist(ziel)
            print("\nECHTER TEST", name, ": GRUEN")
        except AssertionError as exc:
            print("\nECHTER TEST", name, ": ROT", str(exc)[:200])
