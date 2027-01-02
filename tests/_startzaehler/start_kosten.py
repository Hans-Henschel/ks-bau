# -*- coding: utf-8 -*-
"""Nutzen-Messung weniger Programmstarts (SYS-PCLAST-01 W5, Messung 2026-11-12). Nur Windows.

    python tests/_startzaehler/start_kosten.py kosten  --aus <Befunde>/w5_messung/start_kosten.json
    python tests/_startzaehler/start_kosten.py volllauf --aus <Befunde>/w5_messung/volllauf_starts.json
    python tests/_startzaehler/start_kosten.py plan     [--pruefen]

`kosten`: CPU-ms je Befehlsaufruf (Start plus Arbeit des Befehls; git rev-parse HEAD, git status, python -c pass,
python -c "import subprocess" sowie die im Volllauf haeufigsten "sonst"-Programme tasklist, powershell, gitleaks, node,
cmd, sh in Mini-Aufrufform), 1 und 6 gleichzeitige Starter. Gemessen werden die Wanduhr, die CPU
des Kindbaums (Job Object nur zum Zaehlen, kein Limit) und die systemweite CPU-Zeit (psutil.cpu_times
vorher/nachher, abzueglich einer 30-s-Ruhe-Basis; erfasst auch Virenschutz und Kernel ausserhalb des Baums).
`volllauf`: ein voller Lauf der Bau-Auswahl wie im S10-Nachbau (ci_teststufe.py, KS_TEILE=2, beide Teile
gleichzeitig, -n 6) mit dem vorhandenen Zaehler (sitecustomize.py) in einem frischen Baum von HEAD (git archive, git init -b main,
1 Commit wie s10_nachbau.json); dazu CPU des Testbaums (Job Object) und Starts je Testdatei (Zuordnung ueber PYTEST_CURRENT_TEST in
einer zusaetzlichen Huelle, die nur im Temp-Ordner liegt - der Zaehler selbst bleibt unveraendert).
`plan`: rendert den Unterabschnitt (Tabellen und Ergebnis-Satz) im Plan aus den JSON; `--pruefen` vergleicht den
gesamten Block zwischen Anfangs- und Endmarke byte-gleich mit dem frisch gerenderten Text (Exit 1 bei jeder Abweichung).

Werte (Wert | Quelle | Folge):
  N = 500 Starts je Messung | Vorgabe Auftrag W5-Messung | bei 1 Starter 10-25 s je Messung: lang genug fuer die
      CPU-Zeit-Aufloesung (rund 15 ms), kuerzer als die Schwankung des Hintergrunds; mehr hilft dem
      Rauschverhaeltnis nicht (Rauschen waechst mit der Dauer mit).
  Parallel 1 und 6 | Auftrag; 6 = -n 6 je Teil im S10-Nachbau | 1 = Reinkosten, 6 = Betrieb unter Wettbewerb.
  Wiederholungen 3, Median + Spanne | Auftrag | drei Punkte zeigen nur die Spanne, keine Verteilung.
  Ruhe-Basis 30 s je Wiederholungsrunde | Auftrag | Hintergrundlast wird als CPU-s je s abgezogen; schwankt die
      Last waehrend der Messung, bleibt Rauschen (steht in der Spanne).
  Abtastung | keine: Job-Object-Zaehler und cpu_times sind Summen, keine Proben | kurze Prozesse fehlen nicht
      (anders als die 1-s-Abtastung im S10-Nachbau).
  Zeitgrenze | keine Stoppuhr, jeder Lauf endet mit seinem Programm (Lebenszeichen-Regel).
"""
import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
import wurzeln  # noqa: E402  (die Quelle der Papier-Namen)

_REL_BEFUNDE = wurzeln.REL_BEFUNDE

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parents[1]
PAPIER = Path(wurzeln.papier_basis())  # Papier-Basis (KS_PAPIER_ROOT, sonst Arbeitsbaum), nie der Code-Ort
BEFUNDE = PAPIER / wurzeln.REL_BEFUNDE / "w5_messung"
PLAN = PAPIER / wurzeln.REL_VORHABEN / "bau-system" / "1321-sys-pclast-01" / "BAUPLAN_SYS-PCLAST-01.md"
N_STARTS = 500
N_SONST = 200
PARALLEL = (1, 6)
WIEDERHOLUNGEN = 3
RUHE_S = 30
MARKE_ANFANG = "<!-- NUTZEN-MESSUNG-2026-11-12:anfang -->"
MARKE_ENDE = "<!-- NUTZEN-MESSUNG-2026-11-12:ende -->"
# Programm-Name im Zaehler (Kleinbuchstaben, ohne Endung) -> Messkey und Aufruf. Aufrufform = kleinster sinnvoller Aufruf
# (Hypothese: die Tests rufen die Programme mit anderen Argumenten auf; gemessen wird die Huelle des Programms, nicht
# seine eigentliche Arbeit). N_SONST = 200 | je Aufruf >= 30 ms CPU -> >= 6 CPU-s je Messung, rund 400 x die
# CPU-Zeit-Aufloesung (15 ms) | kuerzer, weil tasklist/powershell je rund 300 ms kosten und 500 Starts je 3 Wiederholungen
# x 2 Staerken viele Minuten dauern; mehr Starts senken das Zaehl-Rauschen nicht, nur die Hintergrund-Schwankung.
SONST_PROGRAMME = {
    "tasklist": ["tasklist"],
    "powershell -NoProfile -Command exit": ["powershell", "-NoProfile", "-Command", "exit"],
    "gitleaks version": ["gitleaks", "version"],
    "node -e 0": ["node", "-e", "0"],
    "cmd /c exit": ["cmd", "/c", "exit"],
    "sh -c exit": ["sh", "-c", "exit"],
}
SONST_NAMEN = {"tasklist": "tasklist", "powershell": "powershell -NoProfile -Command exit", "gitleaks": "gitleaks version",
               "node": "node -e 0", "cmd": "cmd /c exit", "sh": "sh -c exit"}
UEBERSCHRIFT = "**Nutzen weiterer Start-Senkung (Messung 2026-11-12)**"


# ---------------------------------------------------------------- Messwerkzeuge (Windows)
def busy_s():
    import psutil
    # Windows: 'system' enthaelt interrupt und dpc bereits (Kernelzeit ohne Leerlauf). Beleg (psutil 7.2.2, 70 s Last,
    # 24 Kerne): GetSystemTimes busy = user + kernel - idle = 1647.97 s = psutil user + system exakt; user + system +
    # interrupt + dpc waere 1690.33 s (42 s doppelt gezaehlt). Daher busy = user + system, ohne interrupt/dpc.
    t = psutil.cpu_times()
    return t.user + t.system


def job_neu():
    import win32job
    return win32job.CreateJobObject(None, "")


def job_zuordnen(job, pid):
    import win32api
    import win32con
    import win32job
    h = win32api.OpenProcess(win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, pid)
    try:
        win32job.AssignProcessToJobObject(job, h)
    finally:
        win32api.CloseHandle(h)


def job_cpu(job):
    import win32job
    i = win32job.QueryInformationJobObject(job, win32job.JobObjectBasicAccountingInformation)
    return {"user": i["TotalUserTime"] / 1e7, "kernel": i["TotalKernelTime"] / 1e7,
            "prozesse": i["TotalProcesses"]}


def ruhe_basis(sekunden=RUHE_S):
    b0, t0 = busy_s(), time.perf_counter()
    time.sleep(sekunden)
    return (busy_s() - b0) / (time.perf_counter() - t0)


def im_job(auftrag):
    """Startet die Huelle (dieses Skript, Modus _huelle), ordnet sie einem Job zu, schickt den Auftrag (= Startsignal)
    und misst Wanduhr, Job-CPU und systemweite CPU von Startsignal bis Ende der Huelle."""
    job = job_neu()
    p = subprocess.Popen([sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "_huelle"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    job_zuordnen(job, p.pid)
    b0, t0 = busy_s(), time.perf_counter()
    p.stdin.write(json.dumps(auftrag) + "\n")
    p.stdin.close()
    out = p.stdout.read()
    p.wait()
    wand = time.perf_counter() - t0
    system = busy_s() - b0
    cpu = job_cpu(job)
    letzte = [z for z in out.splitlines() if z.startswith("{")]
    antwort = json.loads(letzte[-1]) if letzte else {}
    return {"wand_s": wand, "system_cpu_s": system, "job": cpu, "huelle": antwort, "huelle_exit": p.returncode}


def huelle():
    a = json.loads(sys.stdin.readline())
    cpu0 = time.process_time()
    if a["art"] == "starter":
        def eins(_):
            return subprocess.call(a["cmd"], cwd=a.get("cwd"), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=a["parallel"]) as pool:
            rcs = list(pool.map(eins, range(a["n"])))
        print(json.dumps({"fehler": sum(1 for r in rcs if r != 0), "n": len(rcs),
                          "starter_cpu_s": time.process_time() - cpu0,
                          "innen_wand_s": time.perf_counter() - t0}))
    else:
        procs = []
        for pr in a["prozesse"]:
            aus = open(pr["aus"], "w", encoding="utf-8", errors="replace")
            procs.append((subprocess.Popen(pr["argv"], cwd=pr["cwd"], env=pr["env"], stdin=subprocess.DEVNULL,
                                           stdout=aus, stderr=subprocess.STDOUT), aus))
        codes = []
        for pr, aus in procs:
            codes.append(pr.wait())
            aus.close()
        print(json.dumps({"exit": codes}))
    return 0


def spanne(werte):
    return {"median": round(statistics.median(werte), 2), "min": round(min(werte), 2),
            "max": round(max(werte), 2), "einzel": [round(w, 2) for w in werte]}


# ---------------------------------------------------------------- kosten
def test_repo(ordner):
    def g(*a):
        subprocess.run(["git", *a], cwd=str(ordner), check=True, capture_output=True, text=True)
    ordner.mkdir(parents=True, exist_ok=True)
    g("init", "-q")
    g("config", "user.email", "m@example.invalid")
    g("config", "user.name", "Messung")
    for i in range(20):
        (ordner / ("datei%02d.txt" % i)).write_text("zeile %d\n" % i * 10, encoding="utf-8")
    g("add", "-A")
    g("commit", "-q", "-m", "start")
    (ordner / "datei00.txt").write_text("geaendert\n", encoding="utf-8")
    return ordner


def kosten(args):
    arbeit = Path(tempfile.mkdtemp(prefix="sk_"))
    repo = test_repo(arbeit / "repo")
    py = sys.executable
    programme = {
        "git rev-parse HEAD": (["git", "rev-parse", "HEAD"], str(repo), N_STARTS),
        "git status": (["git", "status"], str(repo), N_STARTS),
        'python -c pass': ([py, "-c", "pass"], None, N_STARTS),
        'python -c "import subprocess"': ([py, "-c", "import subprocess"], None, N_STARTS),
    }
    for name, cmd in SONST_PROGRAMME.items():
        programme[name] = (cmd, None, N_SONST)
    rohe = {(p, k): [] for p in programme for k in PARALLEL}
    ruhe_raten, leer = [], []
    for runde in range(WIEDERHOLUNGEN):
        rate = ruhe_basis()
        ruhe_raten.append(rate)
        print("Runde %d: Ruhe-Basis %.3f CPU-s/s (%.1f %% von %d Kernen)" % (
            runde + 1, rate, 100 * rate / os.cpu_count(), os.cpu_count()), flush=True)
        l = im_job({"art": "starter", "cmd": programme["git status"][0], "cwd": str(repo), "n": 0, "parallel": 1})
        leer.append(l["job"]["user"] + l["job"]["kernel"])
        for name, (cmd, cwd, n) in programme.items():
            for par in PARALLEL:
                r = im_job({"art": "starter", "cmd": cmd, "cwd": cwd, "n": n, "parallel": par})
                rohe[(name, par)].append(dict(r, ruhe_rate=rate, leer=leer[-1], n=n))
                print("  %-30s par=%d %.1f s" % (name, par, r["wand_s"]), flush=True)
    leer_med = statistics.median(leer)
    erg = {}
    for (name, par), laeufe in rohe.items():
        je = {"wand_s": [], "starts_je_s": [], "job_ms_je_start": [], "kind_ms_je_start": [],
              "system_ms_je_start": [], "system_brutto_ms_je_start": [], "fehler": []}
        for r in laeufe:
            h = r["huelle"]
            job_gesamt = r["job"]["user"] + r["job"]["kernel"] - leer_med
            kind = job_gesamt - h["starter_cpu_s"]
            je["wand_s"].append(r["wand_s"])
            n = r["n"]
            je["starts_je_s"].append(n / h["innen_wand_s"])
            je["job_ms_je_start"].append(1000 * job_gesamt / n)
            je["kind_ms_je_start"].append(1000 * kind / n)
            je["system_brutto_ms_je_start"].append(1000 * r["system_cpu_s"] / n)
            je["system_ms_je_start"].append(1000 * (r["system_cpu_s"] - r["ruhe_rate"] * r["wand_s"]) / n)
            je["fehler"].append(h["fehler"])
        erg["%s | %d gleichzeitig" % (name, par)] = {k: spanne(v) for k, v in je.items()}
    doc = {
        "auftrag": "W5 Nutzen-Messung 2026-11-12: CPU-Kosten je Befehlsaufruf (Start plus Arbeit)",
        "stand": time.strftime("%Y-%m-%d %H:%M"), "n_starts": N_STARTS, "n_starts_sonst": N_SONST,
        "sonst_programme": {k: " ".join(v) for k, v in SONST_PROGRAMME.items()}, "parallel": list(PARALLEL),
        "wiederholungen": WIEDERHOLUNGEN, "ruhe_basis_s": RUHE_S, "kerne": os.cpu_count(),
        "ruhe_basis_cpu_s_je_s": [round(r, 3) for r in ruhe_raten],
        "ruhe_basis_prozent_der_kerne": [round(100 * r / os.cpu_count(), 1) for r in ruhe_raten],
        "huelle_leerlauf_cpu_s": [round(x, 3) for x in leer],
        "testrepo": "frisches git init im Temp-Ordner, 20 Dateien, 1 Commit, 1 geaenderte Datei",
        "python": sys.version.split()[0], "git": subprocess.run(["git", "--version"], capture_output=True, text=True).stdout.strip(),
        "erklaerung": {
            "job_ms_je_start": "CPU-ms je Befehlsaufruf: Job-Object-Zaehler (Starter-Prozess samt Spawn-Kosten + alle Kinder) minus Huelle-Leerlauf",
            "kind_ms_je_start": "wie job_ms_je_start, abzueglich der CPU des Starter-Prozesses selbst (nur Kindbaum)",
            "system_ms_je_start": "systemweite CPU-Zeit-Differenz (psutil user+system; interrupt/dpc stecken in system) abzueglich Ruhe-Basis x Wanduhr, je Start",
            "system_brutto_ms_je_start": "systemweite CPU-Zeit-Differenz ohne Abzug der Ruhe-Basis",
        },
        "messungen": erg,
    }
    schreiben(args.aus, doc)
    shutil.rmtree(arbeit, ignore_errors=True)
    return 0


def schreiben(pfad, doc):
    Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    Path(pfad).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("geschrieben:", pfad)


# ---------------------------------------------------------------- volllauf
WRAPPER = '''import importlib.util, os, subprocess
_s = importlib.util.spec_from_file_location("ks_startzaehler_orig", os.environ["KS_ORIG_SITECUSTOMIZE"])
_m = importlib.util.module_from_spec(_s)
_s.loader.exec_module(_m)
_d = os.environ.get("KS_START_DATEI_DIR")
if _d:
    _vor = subprocess.Popen.__init__

    def _init(self, args, *a, **kw):
        try:
            art, name = _m._art_und_name(args)
            t = os.environ.get("PYTEST_CURRENT_TEST", "")
            datei = t.split("::")[0].replace("\\\\", "/").split("/")[-1] if t else "(ohne Test)"
            fd = os.open(os.path.join(_d, "%d.log" % os.getpid()), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o666)
            try:
                os.write(fd, ("%s\\t%s\\t%s\\n" % (datei, art, name)).encode("utf-8", "replace"))
            finally:
                os.close(fd)
        except Exception:
            pass
        return _vor(self, args, *a, **kw)

    subprocess.Popen.__init__ = _init
'''


def volllauf(args):
    kopf = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(WURZEL), capture_output=True, text=True).stdout.strip()
    arbeit = Path(tempfile.mkdtemp(prefix="vl_"))
    baum = arbeit / "baum"
    baum.mkdir()
    tar = arbeit / "a.tar"
    subprocess.run(["git", "archive", "--format=tar", "-o", str(tar), "HEAD"], cwd=str(WURZEL), check=True)
    with tarfile.open(tar) as t:
        t.extractall(baum)
    # Aufbau wie s10_nachbau.json: git archive + git init -b main + 1 Commit (ohne Remote)
    for g in (["init", "-q", "-b", "main"], ["add", "-A"],
              ["-c", "user.email=m@example.invalid", "-c", "user.name=Messung", "commit", "-q", "-m", "stand"]):
        subprocess.run(["git", *g], cwd=str(baum), check=True, capture_output=True)
    ks_temp = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "Temp" / "opencode"
    ks_temp.mkdir(parents=True, exist_ok=True)
    ausgabe = arbeit / "gh_output.txt"
    env = dict(os.environ, KS_TESTSTUFE="voll", KS_TEILE="2", GITHUB_OUTPUT=str(ausgabe))
    env.pop("KS_TEILE_SCHWER", None)
    env.pop("KS_TEIL", None)
    p = subprocess.run([sys.executable, "-X", "utf8", "scripts/ci_teststufe.py"], cwd=str(baum), env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print(p.stdout, p.stderr)
        return 1
    teile = dict(re.findall(r"^auswahl_teil_(\d+)=(.+)$", ausgabe.read_text(encoding="utf-8"), re.M))
    (arbeit / "sc").mkdir()
    (arbeit / "sc" / "sitecustomize.py").write_text(WRAPPER, encoding="utf-8")
    prozesse, zdirs, ddirs = [], [], []
    for nr in sorted(teile, key=int):
        z, d = arbeit / ("z%s" % nr), arbeit / ("d%s" % nr)
        z.mkdir()
        d.mkdir()
        zdirs.append(z)
        ddirs.append(d)
        e = dict(os.environ, KS_STARTZAEHLER_DIR=str(z), KS_START_DATEI_DIR=str(d),
                 KS_ORIG_SITECUSTOMIZE=str(baum / "tests" / "_startzaehler" / "sitecustomize.py"),
                 PYTHONPATH=os.pathsep.join([str(arbeit / "sc")] + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])))
        for k in ("KS_TESTSTUFE", "KS_TEILE", "KS_TEIL", "GITHUB_OUTPUT"):
            e.pop(k, None)
        prozesse.append({"argv": [sys.executable, "-X", "utf8", "-m", "pytest", "@" + teile[nr], "-n", "6",
                                  "--dist=worksteal", "--timeout=900", "--timeout-method=thread", "-q"],
                         "cwd": str(baum), "env": e, "aus": str(arbeit / ("pytest_%s.txt" % nr))})
    rate = ruhe_basis()
    print("Ruhe-Basis %.3f CPU-s/s (%.1f %% der Kerne); Lauf startet (%s)" % (
        rate, 100 * rate / os.cpu_count(), kopf[:9]), flush=True)
    r = im_job({"art": "prozesse", "prozesse": prozesse})
    rate_nach = ruhe_basis()
    print("Ruhe-Basis nach dem Lauf %.3f CPU-s/s (%.1f %% der Kerne)" % (rate_nach, 100 * rate_nach / os.cpu_count()), flush=True)
    arten, namen, je_datei = Counter(), {"git": Counter(), "python": Counter(), "sonst": Counter()}, {}
    for z in zdirs:
        for log in z.glob("*.log"):
            for zeile in log.read_text(encoding="utf-8", errors="replace").splitlines():
                art, _, name = zeile.partition("\t")
                arten[art] += 1
                namen.setdefault(art, Counter())[name] += 1
    for d in ddirs:
        for log in d.glob("*.log"):
            for zeile in log.read_text(encoding="utf-8", errors="replace").splitlines():
                datei, art, name = (zeile.split("\t") + ["?", "?"])[:3]
                eintrag = je_datei.setdefault(datei, {"gesamt": 0, "git": 0, "python": 0, "sonst": 0, "namen": Counter()})
                eintrag["gesamt"] += 1
                eintrag[art] = eintrag.get(art, 0) + 1
                eintrag["namen"][name] += 1
    schluss = []
    for pr in prozesse:
        zeilen = Path(pr["aus"]).read_text(encoding="utf-8", errors="replace").strip().splitlines()
        schluss.append(zeilen[-1] if zeilen else "")
    top = sorted(je_datei.items(), key=lambda kv: (-kv[1]["gesamt"], kv[0]))
    gesamt = sum(arten.values())
    cpu = r["job"]["user"] + r["job"]["kernel"]
    doc = {
        "auftrag": "W5 Nutzen-Messung 2026-11-12: Starts und CPU des vollen Laufs der Bau-Auswahl",
        "stand": time.strftime("%Y-%m-%d %H:%M"), "rev": kopf,
        "aufruf": "git archive HEAD + git init -b main + 1 Commit im Temp-Ordner (Aufbau wie s10_nachbau.json); KS_TESTSTUFE=voll KS_TEILE=2 scripts/ci_teststufe.py; beide Teile "
                  "gleichzeitig: pytest @Teil -n 6 --dist=worksteal --timeout=900 --timeout-method=thread (wie s10_nachbau.json)",
        "zaehler": "tests/_startzaehler/sitecustomize.py (Popen + os.system; git-interne Starts nicht gezaehlt)",
        "zuordnung_je_datei": "Huelle im Temp-Ordner: PYTEST_CURRENT_TEST des startenden Prozesses (erbt auch ueber Python-Kinder); "
                              "os.system und Starts ohne Testbezug stehen unter '(ohne Test)' bzw. fehlen (siehe starts_ohne_zuordnung)",
        "kerne": os.cpu_count(), "ruhe_basis_cpu_s_je_s": round(rate, 3),
        "ruhe_basis_prozent_der_kerne": round(100 * rate / os.cpu_count(), 1),
        "ruhe_basis_nachher_cpu_s_je_s": round(rate_nach, 3),
        "ruhe_basis_nachher_prozent_der_kerne": round(100 * rate_nach / os.cpu_count(), 1),
        "wanduhr_s": round(r["wand_s"], 1),
        "cpu_sekunden_testbaum": {"user": round(r["job"]["user"], 1), "kernel": round(r["job"]["kernel"], 1),
                                  "summe": round(cpu, 1), "prozesse_im_job": r["job"]["prozesse"],
                                  "hinweis": "Job-Object-Zaehler, alle Prozesse inkl. kurzer; keine Abtastung"},
        "system_cpu_s": {"brutto": round(r["system_cpu_s"], 1), "ruhe_abzug": round(rate * r["wand_s"], 1),
                         "netto": round(r["system_cpu_s"] - rate * r["wand_s"], 1)},
        "host_cpu_mittel_prozent": round(100 * r["system_cpu_s"] / r["wand_s"] / os.cpu_count(), 1),
        "exit": r["huelle"].get("exit"), "pytest_schluss": schluss,
        "starts": {"git": arten["git"], "python": arten["python"], "sonst": arten["sonst"], "gesamt": gesamt},
        "git_namen": dict(namen["git"].most_common(15)), "python_namen": dict(namen["python"].most_common(10)),
        "sonst_namen": dict(namen["sonst"].most_common()),
        "starts_ohne_zuordnung": gesamt - sum(v["gesamt"] for v in je_datei.values()),
        "top10_dateien": [{"datei": k, "gesamt": v["gesamt"], "git": v["git"], "python": v["python"], "sonst": v["sonst"],
                           "haeufigste": dict(v["namen"].most_common(4))} for k, v in top[:10]],
        "dateien_mit_starts": len(je_datei),
    }
    schreiben(args.aus, doc)
    shutil.rmtree(arbeit, ignore_errors=True)
    return 0


# ---------------------------------------------------------------- plan
def lade():
    k = json.loads((BEFUNDE / "start_kosten.json").read_text(encoding="utf-8"))
    v = json.loads((BEFUNDE / "volllauf_starts.json").read_text(encoding="utf-8"))
    s = json.loads((BEFUNDE / "s10_nachbau.json").read_text(encoding="utf-8"))
    e = json.loads((BEFUNDE / "startzahlen_endstand.json").read_text(encoding="utf-8"))
    b = json.loads((BEFUNDE / "startzahlen_basis.json").read_text(encoding="utf-8"))
    return k, v, s, e, b


def basis_name(schl):
    return "Kindbaum" if schl.startswith("kind") else "systemweit"


def rechnung(k, v, s, e, b):
    """Alle Zahlen des Plan-Abschnitts. Kosten je Befehlsaufruf: git und python = Mittel der Medians der zwei gemessenen
    Programme der Art; 'sonst' = je Programm der eigene Median (nur die gemessenen Programme); alle uebrigen 'sonst'-Programme
    und alle anderen git-Unterbefehle sind nicht eigens gemessen und gehen nur als Zaehlung ein (kein Schaetzwert)."""
    m = k["messungen"]
    st = v["starts"]
    sn = v["sonst_namen"]
    gem = {n: c for n, c in sn.items() if n in SONST_NAMEN}
    out = {"kosten": {}, "anteil": {}, "sonst_gem": gem,
           "sonst_ungem": {n: c for n, c in sn.items() if n not in SONST_NAMEN}}
    cpu_kind = v["cpu_sekunden_testbaum"]["summe"]
    brutto = v["system_cpu_s"]["brutto"]
    for par in (1, 6):
        for schl in ("kind_ms_je_start", "system_ms_je_start"):
            git = statistics.mean([m["git rev-parse HEAD | %d gleichzeitig" % par][schl]["median"],
                                   m["git status | %d gleichzeitig" % par][schl]["median"]])
            py = statistics.mean([m["python -c pass | %d gleichzeitig" % par][schl]["median"],
                                  m['python -c "import subprocess" | %d gleichzeitig' % par][schl]["median"]])
            sonst = {n: m["%s | %d gleichzeitig" % (SONST_NAMEN[n], par)][schl]["median"] for n in gem}
            out["kosten"][(par, schl)] = {"git": git, "python": py, "sonst": sonst}
    for (par, schl), c in out["kosten"].items():
        git_s, py_s = st["git"] * c["git"] / 1000.0, st["python"] * c["python"] / 1000.0
        sonst_s = sum(gem[n] * c["sonst"][n] for n in gem) / 1000.0
        # Bezug: Kindbaum -> CPU des Testbaums (Job Object); systemweit -> gesamte Rechner-CPU im Lauf (brutto, inkl. Hintergrund),
        # weil ein Ruhe-Abzug bei dieser Ruhe-Basis (98.9 % vorher, 63.5 % nachher) keinen belastbaren Netto-Wert ergibt.
        basis = cpu_kind if schl.startswith("kind") else brutto
        verwertbar = c["git"] > 0 and c["python"] > 0 and all(x > 0 for x in c["sonst"].values())
        out["anteil"][(par, schl)] = {"git_s": git_s, "python_s": py_s, "sonst_s": sonst_s, "start_cpu_s": git_s + py_s + sonst_s,
                                      "lauf_cpu_s": basis, "verwertbar": verwertbar,
                                      "prozent": 100 * (git_s + py_s + sonst_s) / basis}
    # Szenario Werkzeug-Welle (angenommen, nicht belegt): Haelfte der Aufrufe der vier Unterbefehle
    vier = ("git rev-parse", "git merge-base", "git remote", "git status")
    n_voll = sum(v["git_namen"].get(x, 0) for x in vier)
    n_21 = sum(sum(d["git_namen"].get(x, 0) for d in e["dateien"]) for x in vier) if "git_namen" in e["dateien"][0] else None
    out["vier"] = {"voll": n_voll, "dateien21": n_21}
    out["szenario"] = {}
    for par in (1, 6):
        for schl in ("kind_ms_je_start", "system_ms_je_start"):
            basis = out["anteil"][(par, schl)]["lauf_cpu_s"]
            rp = m["git rev-parse HEAD | %d gleichzeitig" % par][schl]["median"]
            stt = m["git status | %d gleichzeitig" % par][schl]["median"]
            lo, hi = 0.5 * n_voll * min(rp, stt) / 1000.0, 0.5 * n_voll * max(rp, stt) / 1000.0
            out["szenario"][(par, schl)] = {"cpu_s_von": lo, "cpu_s_bis": hi, "prozent_von": 100 * lo / basis,
                                            "prozent_bis": 100 * hi / basis, "verwertbar": min(rp, stt) > 0 and out["anteil"][(par, schl)]["verwertbar"]}
    # Last neben dem Testbaum: Differenz mit Unsicherheit (Ruhe-Basis vorher/nachher bekannt, waehrend des Laufs nicht)
    w, kerne = v["wanduhr_s"], v["kerne"]
    rv, rn = v["ruhe_basis_cpu_s_je_s"], v["ruhe_basis_nachher_cpu_s_je_s"]
    aus = brutto - cpu_kind
    out["ausserhalb"] = {
        "brutto": brutto, "testbaum": cpu_kind, "ausserhalb": aus,
        "testbaum_prozent_kerne": 100 * cpu_kind / w / kerne, "host_prozent_kerne": 100 * brutto / w / kerne,
        "ausserhalb_prozent_kerne": 100 * aus / w / kerne,
        "ruhe_cpu_s_von": w * min(rv, rn), "ruhe_cpu_s_bis": w * max(rv, rn),
        "diff_von": aus - w * max(rv, rn), "diff_bis": aus - w * min(rv, rn)}
    # Gegenprobe W5-Ersparnis (nur git und python; die 'sonst'-Differenz ist eine Mischung ungemessener Programme)
    sb, se = b["summe"], e["summe"]
    spar = {a: sb[a] - se[a] for a in ("git", "python", "sonst")}
    out["ersparnis_starts"] = spar
    out["ersparnis_gesamt"] = sb["gesamt"] - se["gesamt"]
    out["ersparnis_cpu_s"] = {}
    for (par, schl), c in out["kosten"].items():
        out["ersparnis_cpu_s"][(par, schl)] = (spar["git"] * c["git"] + spar["python"] * c["python"]) / 1000.0
    paare = {"vorher": [], "nachher": []}
    fehl = {"vorher": [], "nachher": []}
    for lauf in s["laeufe"]:
        paare[lauf["stand_name"]].append(lauf["cpu_sekunden_testbaum"]["summe"])
        fehl[lauf["stand_name"]].append(sum(int(x) for t in lauf["pytest_schluss"] for x in re.findall(r"(\d+) failed", t)))
    out["s10"] = paare
    out["s10_fehl"] = fehl
    return out


def f(x, n=1):
    return ("%." + str(n) + "f") % x


def sp(d, n=1):
    return "%s (%s–%s)" % (f(d["median"], n), f(d["min"], n), f(d["max"], n))


def fehlschlaege(v):
    return sum(int(x) for t in v["pytest_schluss"] for x in re.findall(r"(\d+) failed", t))


def plan_text(k, v, s, e, b):
    r = rechnung(k, v, s, e, b)
    m = k["messungen"]
    z = []
    z.append(UEBERSCHRIFT)
    z.append("")
    z.append(("*Gebaut in Ticket #1439, %s; Messskript `tests/_startzaehler/start_kosten.py`, Rohdaten `" + _REL_BEFUNDE + "/w5_messung/start_kosten.json` und `volllauf_starts.json` (Tabellen aus den JSON gerendert, Werte nie von Hand getippt).*") % k["stand"][:10])
    z.append("")
    z.append("**Frage.** Spart es auf diesem Rechner CPU, wenn die Tests weniger Programme aufrufen? Gemessen wird erstens, was ein einzelner Befehlsaufruf an CPU kostet (Start plus die Arbeit des Befehls), und zweitens, wie viele Aufrufe ein voller Lauf macht.")
    z.append("")
    z.append("**1. Kosten je Befehlsaufruf** (git/python je %d Aufrufe je Messung, die übrigen Programme je %d, %d Wiederholungen, Median und Spanne min–max, in CPU-ms je Aufruf; „Kindbaum“ = CPU der aufgerufenen Programme samt Unterprozessen, „systemweit“ = gesamte CPU-Zeit des Rechners während der Messung minus Ruhe-Basis davor, also inkl. Virenschutz und allem anderen, was gleichzeitig lief; Ruhe-Basis je Runde %s %% der %d Kerne; Testrepo für git: %s). Die Aufrufform der übrigen Programme ist der kleinste sinnvolle Aufruf (Spalte Programm); wie die Tests sie im Einzelnen aufrufen, ist nicht ausgewertet." % (
        k["n_starts"], k["n_starts_sonst"], k["wiederholungen"], ", ".join(f(x) for x in k["ruhe_basis_prozent_der_kerne"]), k["kerne"], k["testrepo"]))
    z.append("")
    z.append("| Programm | Starter | Kindbaum ms | systemweit ms | Aufrufe je s | Wanduhr je Messung s |")
    z.append("|---|---:|---:|---:|---:|---:|")
    for name in list(m_namen(k)):
        for par in (1, 6):
            d = m["%s | %d gleichzeitig" % (name, par)]
            z.append("| `%s` | %d | %s | %s | %s | %s |" % (name, par, sp(d["kind_ms_je_start"]), sp(d["system_ms_je_start"]),
                                                             sp(d["starts_je_s"], 0), sp(d["wand_s"])))
    z.append("")
    z.append("Bei „systemweit“ ist alles mitgezählt, was auf dem Rechner gleichzeitig lief; die Ruhe-Basis wurde nur vor jeder Runde gemessen, die Last schwankt danach (die Spanne zeigt das; negative Werte kommen daher). Mit 1 Starter ist die Aufruf-CPU kleiner als diese Schwankung, dort zählt nur der Kindbaum. Fehlgeschlagene Aufrufe: %d." % sum(sum(d["fehler"]["einzel"]) for d in m.values()))
    z.append("")
    st = v["starts"]
    o = r["ausserhalb"]
    s10_nach, s10_vor = r["s10_fehl"]["nachher"], r["s10_fehl"]["vorher"]
    z.append("**2. Aufrufe des vollen Laufs** (Stand `%s`, %s; Baumaufbau und Aufruf wie `s10_nachbau.json`: `git archive`, `git init -b main`, 1 Commit, dann `scripts/ci_teststufe.py` mit zwei Teilen gleichzeitig, `-n 6`). Aufrufe gesamt **%d** (git %d, python %d, sonst %d). CPU-Sekunden des Testbaums (Job-Object-Zähler, alle Prozesse): **%s** (user %s, kernel %s); Wanduhr %s s; pytest-Schluss: %s. Fehlschläge im Lauf: %d (S10-Nachbau: vorher %s, nachher %s)." % (
        v["rev"][:9], v["stand"], st["gesamt"], st["git"], st["python"], st["sonst"],
        f(v["cpu_sekunden_testbaum"]["summe"]), f(v["cpu_sekunden_testbaum"]["user"]), f(v["cpu_sekunden_testbaum"]["kernel"]),
        f(v["wanduhr_s"]), " / ".join(v["pytest_schluss"]), fehlschlaege(v),
        " / ".join(str(x) for x in s10_vor), " / ".join(str(x) for x in s10_nach)))
    z.append("")
    z.append("**Last neben dem Testbaum.** Ruhe-Basis (30 s, ohne Testlauf): vorher %s %% der %d Kerne, nachher %s %%. Während des Laufs: Testbaum %s %% der Kerne (%s CPU-s), ganzer Rechner %s %% (%s CPU-s brutto), also **außerhalb des Testbaums %s CPU-s** (%s %% der Kerne; das sind Ruhe-Last, Virenschutz, Kernel-Anteile ohne Prozess-Zuordnung und der Messaufbau). Was davon bloße Ruhe-Last ist und was erst mit dem Lauf kam, ist nicht trennbar: hätte nur die gemessene Ruhe-Last (%s–%s CPU-s über die Wanduhr) gelaufen, bliebe eine Differenz von %s bis %s CPU-s, deren Ursache nicht bekannt ist. Beide Zahlen sind Differenzen mit dieser Unsicherheit, keine Einzelwerte." % (
        f(v["ruhe_basis_prozent_der_kerne"]), v["kerne"], f(v["ruhe_basis_nachher_prozent_der_kerne"]),
        f(o["testbaum_prozent_kerne"]), f(o["testbaum"]), f(o["host_prozent_kerne"]), f(o["brutto"]), f(o["ausserhalb"]),
        f(o["ausserhalb_prozent_kerne"]), f(o["ruhe_cpu_s_von"]), f(o["ruhe_cpu_s_bis"]), f(o["diff_von"]), f(o["diff_bis"])))
    z.append("")
    z.append("Häufigste git-Unterbefehle: " + ", ".join("`%s` %d" % kv for kv in list(v["git_namen"].items())[:8]) + ". Aufrufe ohne Zuordnung zu einer Datei: %d." % v["starts_ohne_zuordnung"])
    z.append("")
    z.append("| Rang | Datei | Aufrufe | git | python | sonst |")
    z.append("|---:|---|---:|---:|---:|---:|")
    for i, d in enumerate(v["top10_dateien"], 1):
        z.append("| %d | `%s` | %d | %d | %d | %d |" % (i, d["datei"], d["gesamt"], d["git"], d["python"], d["sonst"]))
    z.append("")
    gem, ung = r["sonst_gem"], r["sonst_ungem"]
    z.append("**3. Rechnung.** Kosten je Aufruf: git und python = Mittel der beiden gemessenen Programme der Art (git: `rev-parse`, `status`; python: `-c pass`, `import subprocess`); von „sonst“ sind die häufigsten Programme einzeln gemessen: %s (%d von %d „sonst“-Aufrufen), jedes mit seinem eigenen Wert. **Ungemessen und in der Rechnung nicht enthalten** sind die übrigen %d „sonst“-Aufrufe (%s); sie sind weder mit null noch mit einem Schätzwert angesetzt. Ebenso ungemessen: `merge-base`, `remote`, `commit`, `add` usw.; sie laufen als „git“ mit dem Mittelwert von `rev-parse` und `status` mit. Anteil = Aufrufe × ms je Aufruf ÷ Bezug. Gemessen ist die **gesamte CPU eines Befehlsaufrufs** (Start plus die Arbeit des Befehls im kleinen Testrepo bzw. mit der Mini-Aufrufform), keine reinen Startkosten; Start und Arbeit sind nicht getrennt. Die Arbeit des Testcodes selbst (etwa `ticket_sitzung.py`) steckt nicht darin. Bezug bei „Kindbaum“ ist die CPU des Testbaums, bei „systemweit“ die gesamte Rechner-CPU im Lauf (brutto, inkl. Last neben dem Testbaum), weil die Ruhe-Basis (siehe oben) keinen belastbaren Netto-Wert zulässt." % (
        ", ".join("`%s` %d" % (n, c) for n, c in gem.items()), sum(gem.values()), st["sonst"], sum(ung.values()),
        ", ".join("`%s` %d" % (n, c) for n, c in ung.items())))
    z.append("")
    z.append("| Kostenbasis | git ms | python ms | sonst (gemessene) ms | Aufruf-CPU git / python / sonst s | Bezug s | **Anteil** |")
    z.append("|---|---:|---:|---|---:|---:|---:|")
    for (par, schl), a in r["anteil"].items():
        c = r["kosten"][(par, schl)]
        sonst_ms = ", ".join("%s %s" % (n, f(x, 0)) for n, x in c["sonst"].items())
        if a["verwertbar"]:
            z.append("| %s, %d Starter | %s | %s | %s | %s / %s / %s | %s | **%s %%** |" % (
                basis_name(schl), par, f(c["git"]), f(c["python"]), sonst_ms, f(a["git_s"]), f(a["python_s"]), f(a["sonst_s"]),
                f(a["lauf_cpu_s"]), f(a["prozent"])))
        else:
            z.append("| %s, %d Starter | %s | %s | %s | nicht verwertbar (negative Werte) | %s | – |" % (
                basis_name(schl), par, f(c["git"]), f(c["python"]), sonst_ms, f(a["lauf_cpu_s"])))
    z.append("")
    z.append("**Szenario einer Werkzeug-Welle (angenommen, nicht belegt).** Im Volllauf entfallen auf `git rev-parse`, `merge-base`, `remote`, `status` %d Aufrufe (die 21 schweren Dateien im Endstand: %s). Angenommen, alle diese Aufrufe würden halbiert (ob sich das umsetzen lässt, ist nicht gemessen). Als Kosten je Aufruf dient die Spanne zwischen dem gemessenen `rev-parse` (untere Zahl) und `status` (obere Zahl); für `merge-base` und `remote` ist das eine Annahme. Das Szenario sagt, wie viel CPU es unter dieser Annahme wäre, nicht, wie viel eine Welle erreicht:" % (
        r["vier"]["voll"], str(r["vier"]["dateien21"]) if r["vier"]["dateien21"] is not None else "nicht je Unterbefehl in der Datei"))
    z.append("")
    z.append("| Kostenbasis | gespart CPU-s (von–bis) | Anteil am Bezug (von–bis) |")
    z.append("|---|---:|---:|")
    for (par, schl), o2 in r["szenario"].items():
        if o2["verwertbar"]:
            z.append("| %s, %d Starter | %s–%s | %s–%s %% |" % (basis_name(schl), par, f(o2["cpu_s_von"]), f(o2["cpu_s_bis"]),
                                                             f(o2["prozent_von"]), f(o2["prozent_bis"])))
        else:
            z.append("| %s, %d Starter | nicht verwertbar (negative Werte) | – |" % (basis_name(schl), par))
    z.append("")
    sa = r["ersparnis_starts"]
    pv, pn = r["s10"]["vorher"], r["s10"]["nachher"]
    z.append("**Gegenprobe zu W5.** W5 hat %d Aufrufe gespart (git %d, python %d, sonst %d; 14816 → 12564 in den 21 Dateien). Mal Kosten je Aufruf (nur git und python, die `sonst`-Differenz ist eine Mischung ungemessener Programme):" % (
        r["ersparnis_gesamt"], sa["git"], sa["python"], sa["sonst"]))
    z.append("")
    z.append("| Kostenbasis | erwartete Ersparnis CPU-s |")
    z.append("|---|---:|")
    for (par, schl), x in r["ersparnis_cpu_s"].items():
        z.append("| %s, %d Starter | %s |" % (basis_name(schl), par, f(x)))
    z.append("")
    z.append("Der S10-Nachbau zeigte CPU-Sekunden des Testbaums vorher %s, nachher %s (Streuung innerhalb desselben Stands: vorher %s, nachher %s s); dort wurde in 1-s-Abtastung gezählt, sehr kurze Prozesse fehlen darin (Hinweis im JSON), und sie decken genau die Aufrufe ab, die W5 gespart hat. Die Gegenprobe ist deshalb nur ein Größenvergleich, kein Widerspruchs- oder Bestätigungsbeweis." % (
        " / ".join(f(x, 0) for x in pv), " / ".join(f(x, 0) for x in pn),
        f(max(pv) - min(pv), 0), f(max(pn) - min(pn), 0)))
    return "\n".join(z), r


def m_namen(k):
    return list(dict.fromkeys(n.rsplit(" | ", 1)[0] for n in k["messungen"]))


def ergebnis_text(r, v, k):
    """Ergebnis-Satz, vollstaendig aus den Messwerten gerendert (keine Hand-Zahlen)."""
    a1, a6 = r["anteil"][(1, "kind_ms_je_start")], r["anteil"][(6, "kind_ms_je_start")]
    a_s = r["anteil"][(6, "system_ms_je_start")]
    ok = r["szenario"][(6, "kind_ms_je_start")]
    os_ = r["szenario"][(6, "system_ms_je_start")]
    pv, pn = r["s10"]["vorher"], r["s10"]["nachher"]
    streu = [100 * (max(x) - min(x)) / (sum(x) / len(x)) for x in (pv, pn)]
    o = r["ausserhalb"]
    return (
        "**Ergebnis:** Offen. Die Messung zeigt Größenordnungen und belegt weder, dass weniger Aufrufe CPU sparen, noch, dass sie es nicht tun. "
        "Hochgerechnet machen die Befehlsaufrufe der gemessenen Programme %s–%s %% der CPU des Testbaums aus (Kindbaum, 1 bzw. 6 Starter) und %s %% der gesamten Rechner-CPU im Lauf (systemweit, 6 Starter; ein Teil der Aufrufe, siehe Rechnung, ist ungemessen und fehlt in der Summe). "
        "Das sind Kosten je Befehlsaufruf einschließlich der Arbeit des Befehls, keine reinen Startkosten. "
        "Im angenommenen Szenario „die `rev-parse`/`merge-base`/`remote`/`status`-Aufrufe werden halbiert“ wären das %s–%s %% der CPU des Testbaums (Kindbaum, 6 Starter) bzw. %s–%s %% der gesamten Rechner-CPU (systemweit, 6 Starter); ob eine Welle das erreicht, ist nicht gemessen. "
        "Zum Vergleich: die Lauf-zu-Lauf-Streuung der CPU-Sekunden im S10-Nachbau betrug %s und %s %% zwischen gleichen Ständen (anders gemessen, 1-s-Abtastung). "
        "Die W5-Ersparnis (%d Aufrufe, erwartet %s–%s CPU-s) ist dort nicht von dieser Streuung zu trennen. "
        "Grenzen: ein einziger Volllauf; darin %d Fehlschläge (S10-Nachbau nachher: %s), Einfluss auf Aufrufe und CPU nicht geklärt; der Rechner war während der Messung nicht ruhig (Ruhe-Basis %s %% vor, %s %% nach dem Lauf, %s–%s %% in den Kosten-Runden), systemweite Werte sind deshalb unsicher und mit 1 Starter nicht verwertbar. "
        "Die in der Karte genannten 63 %% unerklärte Zusatzlast stammen aus der früheren Zerlegung und sind hier nicht neu gemessen; in diesem Lauf lagen %s CPU-s außerhalb des Testbaums (Differenz der Zähler); wie viel davon Ruhe-Last war, ist nicht trennbar (bei der gemessenen Ruhe-Last bliebe eine Differenz von %s bis %s CPU-s ungeklärt), und ob eine Start-Senkung diese Last senkt, bleibt ein Verdacht."
    ) % (f(a1["prozent"]), f(a6["prozent"]), f(a_s["prozent"]),
         f(ok["prozent_von"]), f(ok["prozent_bis"]), f(os_["prozent_von"]), f(os_["prozent_bis"]),
         f(streu[0]), f(streu[1]),
         r["ersparnis_gesamt"],
         f(min(r["ersparnis_cpu_s"][(6, "kind_ms_je_start")], r["ersparnis_cpu_s"][(6, "system_ms_je_start")])),
         f(max(r["ersparnis_cpu_s"][(6, "kind_ms_je_start")], r["ersparnis_cpu_s"][(6, "system_ms_je_start")])),
         fehlschlaege(v), " / ".join(str(x) for x in r["s10_fehl"]["nachher"]),
         f(v["ruhe_basis_prozent_der_kerne"]), f(v["ruhe_basis_nachher_prozent_der_kerne"]),
         f(min(k["ruhe_basis_prozent_der_kerne"])), f(max(k["ruhe_basis_prozent_der_kerne"])),
         f(o["ausserhalb"]), f(o["diff_von"]), f(o["diff_bis"]))


def baue_block(text, ergebnis):
    return MARKE_ANFANG + "\n" + text + "\n\n" + ergebnis + "\n" + MARKE_ENDE


def plan(args):
    k, v, s, e, b = lade()
    text, r = plan_text(k, v, s, e, b)
    block = baue_block(text, ergebnis_text(r, v, k))
    inhalt = PLAN.read_text(encoding="utf-8")
    if args.pruefen:
        # Der Planblock zwischen Anfangs- und Endmarke (Marken eingeschlossen) muss byte-gleich dem neu gerenderten Block
        # sein; jede Abweichung (Zahl, Wort, Zeile, Reihenfolge, zusaetzlicher Text) gibt Exit 1.
        if inhalt.count(MARKE_ANFANG) != 1 or inhalt.count(MARKE_ENDE) != 1:
            print("FEHLT/MEHRFACH: Marken im Plan (anfang %d, ende %d)" % (inhalt.count(MARKE_ANFANG), inhalt.count(MARKE_ENDE)))
            return 1
        a, z = inhalt.find(MARKE_ANFANG), inhalt.find(MARKE_ENDE)
        if a > z:
            print("FALSCHE REIHENFOLGE der Marken im Plan")
            return 1
        ist = inhalt[a:z + len(MARKE_ENDE)]
        if ist.encode("utf-8") == block.encode("utf-8"):
            print("OK: Plan-Block ist byte-gleich mit dem aus den JSON gerenderten Text (%d Zeichen)" % len(block))
            return 0
        for i, (x, y) in enumerate(zip(ist, block)):
            if x != y:
                print("ABWEICHUNG ab Zeichen %d: Plan ...%r | gerendert ...%r" % (i, ist[max(0, i - 40):i + 40], block[max(0, i - 40):i + 40]))
                break
        else:
            print("ABWEICHUNG: Laenge Plan %d, gerendert %d" % (len(ist), len(block)))
        return 1
    if MARKE_ANFANG in inhalt:
        a, z = inhalt.find(MARKE_ANFANG), inhalt.find(MARKE_ENDE) + len(MARKE_ENDE)
        inhalt = inhalt[:a] + block + inhalt[z:]
    else:
        anker = "\n## Nachteile und verworfene Wege"
        i = inhalt.find(anker)
        if i < 0:
            print("Anker fehlt")
            return 1
        inhalt = inhalt[:i].rstrip("\n") + "\n\n" + block + "\n" + inhalt[i:]
    PLAN.write_text(inhalt, encoding="utf-8")
    print("Plan-Block geschrieben (%d Zeichen)" % len(block))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="befehl", required=True)
    for n in ("kosten", "volllauf"):
        c = sub.add_parser(n)
        c.add_argument("--aus", required=True)
    pl = sub.add_parser("plan")
    pl.add_argument("--pruefen", action="store_true")
    sub.add_parser("_huelle")
    a = ap.parse_args(argv)
    if a.befehl == "_huelle":
        return huelle()
    if a.befehl == "kosten":
        return kosten(a)
    if a.befehl == "volllauf":
        return volllauf(a)
    return plan(a)


if __name__ == "__main__":
    sys.exit(main())
