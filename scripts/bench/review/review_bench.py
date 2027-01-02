#!/usr/bin/env python3
"""SYS-BENCH-01 Review-Test (Wegwerf). Fuellt die R-Spalte der Wertungsmatrix.

Prinzip: nummerierte Bug-Datei INLINE in den Prompt (fair + robust, kein
agentisches Datei-Lesen). Modell meldet JSON [{line,issue}]. Scoring objektiv:
Recall = getroffene Ground-Truth-Bugs / K ; Precision = Treffer-Meldungen / alle
Meldungen ; F1. Treffer = gemeldete Zeile innerhalb +-1 einer Ground-Truth-Zeile.
Mehrfach-Messung via REPEAT. Prozessbaum-Kill-Timeout. Pfade auf __file__.

Aufruf:  python review_bench.py pilot   |   python review_bench.py full [REPEAT]
"""
import subprocess, time, os, re, json, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# W-OC-TITEL-SOFORT-1 (E6): Sub-Marke fuer jeden von KS gestarteten OpenCode-Lauf.
# Eine Quelle: scripts/oc_sitzung_art.py — hier nur Import + env= am Popen.
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from oc_sitzung_art import mit_sub_marke  # noqa: E402
from opencode_gate_canary import pruefe_start
import startkoordination
import set_schalter
import ks_paths
from start_hilfe import verborgen_kwargs
TARGET = os.path.join(HERE, "target_review.py")
OUTDIR = HERE

# CLI-Pfade (#3236): aus %APPDATA%/%LOCALAPPDATA% gebildet, Rueckfall
# user_home_fs() nur, wenn die Variable fehlt (Systemrand). Auf diesem
# Rechner identisch mit den vorherigen festen Pfaden.
_APPDATA = (os.environ.get("APPDATA")
            or ks_paths.user_home_fs() + "/AppData/Roaming").replace("\\", "/")
_LOCALAPPDATA = (os.environ.get("LOCALAPPDATA")
                 or ks_paths.user_home_fs() + "/AppData/Local").replace("\\", "/")
CLAUDE   = _APPDATA + "/npm/claude.cmd"
OPENCODE = _APPDATA + "/npm/opencode.cmd"
CODEX    = _APPDATA + "/npm/codex.cmd"
AGY      = _LOCALAPPDATA + "/agy/bin/agy.exe"

# Ground-Truth: Bug-Zeilen in target_review.py (K=6)
GROUND = [6, 8, 19, 23, 27, 33]
GROUND_DESC = {6:"mutable default arg", 8:"off-by-one range(1,..)", 19:"kein zero-guard",
               23:"gibt rabatt statt netto", 27:"!= None", 33:"maximum init 0"}
K = len(GROUND)
TOL = 1        # Zeilen-Toleranz +-1
T = 150        # Timeout pro Lauf (s)

def numbered_file():
    lines = open(TARGET, encoding="utf-8").read().splitlines()
    return "\n".join(f"{i+1:3}: {ln}" for i, ln in enumerate(lines))

PROMPT = (
    "Du bist Code-Auditor. Unten steht eine Python-Datei MIT vorangestellten "
    "Zeilennummern. Sie enthaelt mehrere echte Bugs (Logik/Korrektheit). Finde ALLE "
    "Bugs. Antworte AUSSCHLIESSLICH mit einem JSON-Array, kein Text davor oder danach. "
    'Jedes Element genau: {"line": ZEILENNUMMER, "issue": "kurze Beschreibung"}. '
    "Nur echte Bugs melden, keine reinen Stil-/Namensfragen.\n\nDATEI:\n" + numbered_file()
)

# (cli, label, argv, feed)  feed: 'stdin' | 'arg'
def build_set(which):
    codex = lambda m: [CODEX, "exec", "--skip-git-repo-check", "-c", 'sandbox_mode="read-only"', "-c", f'model="{m}"']
    oc    = lambda m: [OPENCODE, "run", "--standalone", "-m", m, PROMPT]
    agy   = lambda m: [AGY, "--model", m, "-p", PROMPT]
    cl    = lambda m: [CLAUDE, "-p", PROMPT, "--model", m]
    FULL = [
        ("codex","gpt-5.6-sol",   codex("gpt-5.6-sol"),   "stdin"),
        ("codex","gpt-5.6-terra", codex("gpt-5.6-terra"), "stdin"),
        ("codex","gpt-5.6-luna",  codex("gpt-5.6-luna"),  "stdin"),
        ("codex","gpt-5.4-mini",  codex("gpt-5.4-mini"),  "stdin"),
        ("claude","opus-4-8",     cl("claude-opus-4-8"),  "arg"),
        ("claude","sonnet-4-6",   cl("claude-sonnet-4-6"),"arg"),
        ("claude","haiku-4-5",    cl("claude-haiku-4-5"), "arg"),
        ("agy","gemini-3.1-pro",  agy("Gemini 3.1 Pro (High)"),        "arg"),
        ("agy","gemini-3.5-flash",agy("Gemini 3.5 Flash (Medium)"),    "arg"),
        ("agy","gemini-3.1-flite",agy("Gemini 3.1 Flash Lite"),        "arg"),
        ("opencode","deepseek-v4-pro", oc("opencode/deepseek-v4-pro"), "arg"),
        ("opencode","deepseek-v4-flash",oc("opencode/deepseek-v4-flash"),"arg"),
        ("opencode","big-pickle",      oc("opencode/big-pickle"),      "arg"),
    ]
    if which == "pilot":
        # je ein billiger/schneller Vertreter pro Feed-Weg zum Harness-Validieren
        want = {("codex","gpt-5.4-mini"), ("opencode","deepseek-v4-flash"), ("agy","gemini-3.1-flite"), ("claude","haiku-4-5")}
        return [e for e in FULL if (e[0], e[1]) in want]
    return FULL

def strip_ansi(s): return re.sub(r"\x1b\[[0-9;]*m", "", s or "")

def run(cmd, feed):
    with startkoordination.einlass(
            "cli_adapter", set_schalter.ticket_kennung_aus_cwd(os.getcwd()),
            set_ordner=os.getcwd(), quelle="bench"):
        return _run_eingelassen(cmd, feed)


def _run_eingelassen(cmd, feed):
    t = time.time()
    stdin_arg = subprocess.PIPE if feed == "stdin" else subprocess.DEVNULL
    try:
        pruefe_start(cmd)  # #575 E4: fail closed before direct OpenCode spawn
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=stdin_arg, text=True, encoding="utf-8", errors="replace", cwd=HERE,
                             env=mit_sub_marke(), **verborgen_kwargs())
    except Exception as e:
        return -1, "SPAWN:" + str(e)[:100], time.time() - t
    try:
        out, _ = p.communicate(input=(PROMPT if feed == "stdin" else None), timeout=T)
        return p.returncode, out or "", time.time() - t
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        try: out, _ = p.communicate(timeout=10)
        except Exception: out = ""
        return -9, "TIMEOUT " + (out or ""), time.time() - t

def extract_lines(out):
    """Gib Menge gemeldeter Zeilennummern zurueck. Erst JSON, dann keyword-regex."""
    o = strip_ansi(out)
    nums = set()
    # 1) JSON-Arrays via balanciertem Scan (Klammern IN Strings wie preise[0] stoeren nicht)
    dec = json.JSONDecoder()
    arrays, i = [], 0
    while i < len(o):
        if o[i] == "[":
            try:
                val, end = dec.raw_decode(o, i)
                if isinstance(val, list):
                    arrays.append(val); i = end; continue
            except Exception:
                pass
        i += 1
    # echte {line}-Arrays bevorzugen, Rausch-Arrays wie [0]/[] ignorieren
    dict_arrays = [a for a in arrays if any(isinstance(e, dict) and "line" in e for e in a)]
    for arr in (dict_arrays if dict_arrays else arrays):
        for el in arr:
            if isinstance(el, dict) and "line" in el:
                try: nums.add(int(el["line"]))
                except Exception: pass
            elif isinstance(el, int):
                nums.add(el)
    if nums:
        return nums, "json"
    # 2) keyword-Fallback: "line"/"Zeile" gefolgt von Zahl
    for m in re.finditer(r'(?:"?line"?|zeile)\D{0,4}(\d{1,3})', o, re.I):
        n = int(m.group(1))
        if 1 <= n <= 40: nums.add(n)
    return nums, ("kw" if nums else "none")

def score(reported):
    hits = set()
    for g in GROUND:
        if any(abs(r - g) <= TOL for r in reported):
            hits.add(g)
    matched_reports = [r for r in reported if any(abs(r - g) <= TOL for g in GROUND)]
    recall = len(hits) / K
    precision = (len(matched_reports) / len(reported)) if reported else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    missed = sorted(set(GROUND) - hits)
    return recall, precision, f1, sorted(hits), missed

def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    repeat = int(sys.argv[2]) if len(sys.argv) > 2 else (1 if which == "pilot" else 3)
    entries = build_set(which)
    tsv = os.path.join(OUTDIR, f"review_{which}.tsv")
    raw = os.path.join(OUTDIR, f"review_{which}_raw.json")
    allraw = []
    print(f"== Review-Test [{which}] REPEAT={repeat} K={K} Ground={GROUND} ==", flush=True)
    with open(tsv, "w", encoding="utf-8") as f:
        f.write("cli\tmodel\trep\trecall\tprecision\tf1\texit\tlat_s\tsrc\thits\tmissed\tn_reported\n"); f.flush()
        for cli, label, cmd, feed in entries:
            for rep in range(1, repeat + 1):
                rc, out, dt = run(cmd, feed)
                reported, src = extract_lines(out)
                recall, prec, f1, hits, missed = score(reported)
                f.write(f"{cli}\t{label}\t{rep}\t{recall:.2f}\t{prec:.2f}\t{f1:.2f}\t{rc}\t{dt:.0f}\t{src}\t"
                        f"{hits}\t{missed}\t{len(reported)}\n"); f.flush()
                allraw.append({"cli":cli,"model":label,"rep":rep,"recall":recall,"precision":prec,"f1":f1,
                               "exit":rc,"lat":round(dt,1),"src":src,"reported":sorted(reported),
                               "hits":hits,"missed":missed,"raw":strip_ansi(out)[:3000]})
                json.dump(allraw, open(raw,"w",encoding="utf-8"), ensure_ascii=False, indent=1)
                print(f"[{cli:8}] {label:16} r{rep} recall={recall:.2f} prec={prec:.2f} f1={f1:.2f} "
                      f"src={src} {dt:.0f}s exit={rc} hits={hits} missed={missed}", flush=True)
    print("DONE ->", tsv, flush=True)

if __name__ == "__main__":
    main()
