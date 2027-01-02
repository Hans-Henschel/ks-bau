"""Losgeloester Waechter: Belege alle 15 s auf einen eigenen Zweig. Nur Namen/Nummern, keine Befehlszeilen."""
import os, shutil, subprocess, sys, time
import psutil
Z = "D:/diag6512"; R = Z + "/repo"; zweig = sys.argv[1]
LOG = open(Z + "/waechter.log", "a", encoding="utf-8", buffering=1)
def log(t): LOG.write(time.strftime("%H:%M:%S ") + t + "\n")
def git(*a):
    r = subprocess.run(["git", "-c", "user.name=ks-runner", "-c", "user.email=ks-runner@ks-pc.invalid", *a],
                       cwd=R, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    if r.returncode: log(f"git {a[0]} rc={r.returncode} {r.stderr[-200:]}")
    return r.returncode
log(f"Waechter pid={os.getpid()} Eltern={psutil.Process().ppid()}")
git("checkout", "-q", "--orphan", zweig); git("rm", "-rfq", "--cached", ".")
os.makedirs(R + "/belege", exist_ok=True)
psutil.cpu_percent()
alt, ende = {}, None
while ende is None or time.time() - ende < 20:
    try:
        neu, zeilen = {}, []
        for p in psutil.process_iter():
            try:
                with p.oneshot():
                    neu[(p.pid, p.create_time())] = (p.pid, p.ppid(), p.name(), p.status(),
                        round(p.memory_info().rss / 1e6), round(sum(p.cpu_times()[:2])), p.num_threads())
            except psutil.Error: pass
        m, s = psutil.virtual_memory(), psutil.swap_memory()
        t = time.strftime("%H:%M:%S")
        runner = {v[2]: (v[0], v[3], v[5]) for v in neu.values() if v[2].startswith("Runner.")}
        with open(R + "/belege/verlauf.txt", "a", encoding="utf-8") as f:
            f.write(f"{t} cpu={psutil.cpu_percent()} frei_mb={m.available//10**6} swap%={s.percent} n={len(neu)} runner={runner}\n")
            for k in alt.keys() - neu.keys():
                if alt[k][2] not in ("git.exe", "conhost.exe"): f.write(f"   weg {alt[k]}\n")
            for k, v in neu.items():
                if v[3] == "stopped" and (k not in alt or alt[k][3] != "stopped"): f.write(f"   angehalten {v}\n")
        with open(R + "/belege/prozesse.txt", "w", encoding="utf-8") as f:
            f.write(t + " pid ppid name status rss_mb cpu_s threads\n" + "\n".join(map(str, sorted(neu.values()))))
        alt = neu
        for n in os.listdir(Z):
            if n.startswith("spur-") or n in ("pytest.txt", "waechter.log", "ENDE"): shutil.copy(Z + "/" + n, R + "/belege/" + n)
        git("add", "-f", "belege"); git("commit", "-qm", t); git("push", "-q", "origin", "HEAD:refs/heads/" + zweig)
        if ende is None and os.path.exists(Z + "/ENDE"): ende = time.time()
    except Exception as e: log(f"{type(e).__name__}: {e}")
    time.sleep(15)
