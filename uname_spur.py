"""Wer fragt im Mini-Projekt platform.uname ab? WMI aus, Aufrufer mitschreiben (Messung, landet nicht)."""
import os, site, subprocess, sys
from pathlib import Path
ziel = Path(sys.argv[1]).resolve(); ziel.mkdir(parents=True, exist_ok=True)
sp = Path(next(p for p in site.getsitepackages() if p.endswith("site-packages")))
(sp / "wmi_spur.py").write_text('''
import os, sys
_f = open(os.path.join(os.environ["SPUR_ZIEL"], f"spur_{os.getpid()}.txt"), "w", encoding="utf-8") if os.environ.get("SPUR_ZIEL") else None
if _f:
    import platform, traceback
    def _aus(*a, **k): raise OSError("WMI aus")
    platform._wmi_query = _aus
    _echt = platform.uname
    def uname():
        print("ARGV", sys.argv, file=_f); traceback.print_stack(file=_f); _f.flush()
        return _echt()
    platform.uname = uname
''', encoding="utf-8")
(sp / "zz_wmi_spur.pth").write_text("import wmi_spur\n")
env = dict(os.environ, SPUR_ZIEL=str(ziel))
for t in ("tests/test_ks_bau_lauf_messung.py::test_failure_diagnostics_and_headline",):
    p = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", t, "-q", "-p", "no:cacheprovider"], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("SPUR", p.returncode, p.stdout[-1500:])
for f in sorted(ziel.glob("spur_*.txt")):
    s = f.read_text(encoding="utf-8")
    if s: print("SPUR ====", f.name); print("\n".join("SPUR " + z for z in s.splitlines()))
subprocess.run([sys.executable, "-m", "pip", "list"]); print("SPUR env", {k: v for k, v in os.environ.items() if k.startswith("PYTEST")})
