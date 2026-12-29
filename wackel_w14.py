"""Wackeltests vielfach unter Last wiederholen und volle Meldungen sichern (Messung, landet nicht)."""
import concurrent.futures as cf, re, subprocess, sys, time
from pathlib import Path
ziel = Path(sys.argv[1]); ziel.mkdir(parents=True, exist_ok=True); (ziel.parent / "bw").mkdir(exist_ok=True)
T = {"w14": "tests/test_wackler_w14_beispiele.py -k beispiel_2 or beispiel_3 or beispiel_6"}
ende = time.time() + 10 * 60
def lauf(i):
    if time.time() > ende: return None
    art = list(T)[i % 1]
    p = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", *T[art].split(" -k ")[:1], *(["-k", T[art].split(" -k ")[1]] if " -k " in T[art] else []), "-vv", "--tb=long", "-p", "no:cacheprovider",
                        f"--basetemp={ziel.parent / 'bw' / str(i)}"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode: (ziel / f"{art}_{i}.txt").write_text(p.stdout + p.stderr, encoding="utf-8")
    return art, p.returncode, re.findall(r"^E +(assert .*|AssertionError.*)", p.stdout, re.M)[:2]
with cf.ThreadPoolExecutor(8) as ex: erg = [e for e in ex.map(lauf, range(1200)) if e]
for art in T: print(art, "Laeufe", sum(e[0] == art for e in erg), "rot", sum(e[0] == art and e[1] != 0 for e in erg))
for e in erg:
    if e[1]: print(e[0], [m[:300] for m in e[2]])
