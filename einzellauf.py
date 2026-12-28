"""Jede Testdatei einmal allein in einem frischen pytest-Prozess (Messung, landet nicht)."""
import concurrent.futures as cf, json, os, re, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
import ci_teststufe as ct
teil, teile, ziel = int(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
auswahl, _ = ct._auswahl_liste(None)
gruppen, _ = ct.teile_nach_dauer(auswahl, ct.lies_dauern(), teile)
ziel.mkdir(parents=True, exist_ok=True)
(ziel.parent / "bt").mkdir(exist_ok=True)
def lauf(datei):
    start = time.time()
    name = Path(datei).stem
    p = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", datei, "-q", "-ra", "--tb=short", "-p", "no:cacheprovider", "-p", "umkehr",
                        "--timeout=900", "--timeout-method=thread", f"--basetemp={ziel.parent / 'bt' / name}"],
                       cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    aus = p.stdout + "\n--- stderr\n" + p.stderr
    rot = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", p.stdout, re.M)))
    if p.returncode not in (0, 5):
        (ziel / f"{name}.txt").write_text(aus[-60000:], encoding="utf-8")
    print(f"{'ok ' if p.returncode in (0, 5) else 'ROT'} exit {p.returncode} {time.time()-start:6.1f}s {datei} {rot}", flush=True)
    return dict(datei=datei, exit=p.returncode, sekunden=round(time.time() - start, 1), rot=rot)
dauern = ct.lies_dauern()
reihe = sorted(gruppen[teil - 1], key=lambda d: -dauern.get(d, 0))
with cf.ThreadPoolExecutor(int(os.environ.get("EINZEL_PARALLEL", "4"))) as ex:
    erg = list(ex.map(lauf, reihe))
(ziel / f"ergebnis_{teil}.json").write_text(json.dumps(erg, indent=1), encoding="utf-8")
rote = [e for e in erg if e["exit"] not in (0, 5)]
print(f"Teil {teil}/{teile}: {len(erg)} Dateien, allein rot: {len(rote)}")
for e in rote: print("  ", e["exit"], e["datei"], *e["rot"])
