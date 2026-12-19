#!/usr/bin/env python3
"""SYS-BENCH-01 Bau-Test (Wegwerf) — B-Spalte, zwei Intelligenz-Stufen.

Jedes Modell baut eine Funktion aus einer Spec und gibt NUR einen Code-Block aus
(kein Datei-Schreiben -> codex bleibt read-only). Harness extrahiert den Block,
laesst versteckte Tests (_judge.py) in eigenem Prozess laufen -> Score = bestanden/gesamt.
Zwei Aufgaben (mittel + schwer), 2 Stufen (medium/xhigh|high), N Wiederholungen.
Objektiv, kein Judge-Modell. Pfade auf __file__.

Lieferung wie Review: codex/claude -> Spec via stdin (inline); opencode/agy -> lesen
AUFGABE.txt im isolierten cwd (einzeiliger arg -> keine Windows-Newline-Truncation).

Aufruf:  python build_bench.py pilot | full [REPEAT] | v3 | v3pilot | v4 | v4pilot
"""
import argparse
import subprocess, time, os, re, sys, uuid, json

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
JUDGE = os.path.join(HERE, "_judge.py")
CAND = os.path.join(HERE, "_cand")                 # Kandidaten-Code landet hier
os.makedirs(CAND, exist_ok=True)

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

T = 360   # Basis-Timeout je CLI-Lauf
JUDGE_T = 20  # Timeout je Test-Richter (Endlosschleife im Kandidaten-Parser abfangen)

def timeout_for(cli, tier):
    # codex-xhigh denkt auf harten Bau-Aufgaben >6min -> mehr Luft (max 600)
    return 600 if (cli == "codex" and tier == "T2") else T

# ---- Aufgaben-Specs (an codex/claude via stdin; als AUFGABE.txt fuer agy/opencode) ----
SPEC = {
    "task1": (
        "Schreibe eine Python-Funktion mit GENAU dieser Signatur:\n\n"
        "    def parse_dauer(s: str) -> int:\n\n"
        "Sie wandelt einen Dauer-String in die Gesamt-Sekunden (int) um. Regeln:\n"
        "- Der String besteht aus einem oder mehreren Termen OHNE Trennzeichen.\n"
        "- Jeder Term = nicht-negative Ganzzahl direkt gefolgt von genau einem Einheiten-Buchstaben:\n"
        "  h = Stunden (3600 s), m = Minuten (60 s), s = Sekunden (1 s).\n"
        "- Terme duerfen in beliebiger Reihenfolge stehen und werden aufsummiert. '1h30m' -> 5400, '10s5m' -> 310.\n"
        "- Fuehrende/abschliessende Leerzeichen werden ignoriert.\n"
        "- Jede andere Eingabe MUSS ValueError ausloesen: leerer String, unbekannte Buchstaben,\n"
        "  eine Zahl ohne Einheit, ein Minuszeichen, Nicht-Ganzzahlen (z.B. '1.5h').\n\n"
        "Gib AUSSCHLIESSLICH einen einzigen Python-Code-Block aus (```python ... ```), der nur die\n"
        "Funktion parse_dauer enthaelt. Kein Text davor/danach, keine Beispiele, keine Tests."
    ),
    "task2": (
        "Schreibe eine Python-Funktion mit GENAU dieser Signatur:\n\n"
        "    def eval_ausdruck(s: str) -> int:\n\n"
        "Sie wertet einen arithmetischen Ausdruck aus und gibt das Ganzzahl-Ergebnis zurueck. Regeln:\n"
        "- Operanden sind nicht-negative Ganzzahlen.\n"
        "- Operatoren + - * / mit ueblicher Vorrangregel (* und / vor + und -), links-assoziativ.\n"
        "- Klammern ( ) sind erlaubt und beliebig tief schachtelbar.\n"
        "- '-' ist NUR binaere Subtraktion (kein Vorzeichen / unaeres Minus).\n"
        "- '/' ist Ganzzahl-Division, die ZUR NULL HIN abschneidet: 7/2 -> 3, (1-10)/2 -> -4.\n"
        "- Alle Leerzeichen werden ignoriert. '2+3*(4-1)' -> 11.\n"
        "- Division durch Null MUSS ZeroDivisionError ausloesen.\n"
        "- Jeder ungueltige/unvollstaendige Ausdruck ('2+', '(1+2', unbekanntes Zeichen) MUSS ValueError ausloesen.\n\n"
        "Gib AUSSCHLIESSLICH einen einzigen Python-Code-Block aus (```python ... ```), der nur die\n"
        "Funktion eval_ausdruck enthaelt. Kein Text davor/danach, keine Beispiele, keine Tests."
    ),
    "task3": (
        "Schreibe eine Python-Funktion mit GENAU dieser Signatur:\n\n"
        "    def glob_match(pattern: str, text: str) -> bool:\n\n"
        "Sie prueft, ob 'text' VOLLSTAENDIG auf 'pattern' passt (an beiden Enden verankert). Regeln:\n"
        "- Ein normales Zeichen im Muster passt genau auf sich selbst.\n"
        "- '?' passt auf GENAU EIN beliebiges Zeichen.\n"
        "- '*' passt auf eine beliebige Folge von NULL oder mehr Zeichen.\n"
        "- '\\\\' (Backslash) ist ein Escape: das direkt folgende Zeichen wird woertlich genommen,\n"
        "  d.h. '\\\\*' passt auf ein woertliches '*', '\\\\?' auf ein woertliches '?', '\\\\\\\\' auf einen Backslash.\n"
        "- Das Muster muss den GANZEN Text abdecken (kein Teil-Treffer): 'a*c' passt NICHT auf 'abcd'.\n"
        "- Leeres Muster passt nur auf leeren Text; '*' passt auch auf leeren Text.\n"
        "- Ein Backslash als letztes Zeichen (nichts mehr zu escapen) MUSS ValueError ausloesen.\n"
        "- Rueckgabe ist bool (True/False).\n\n"
        "Gib AUSSCHLIESSLICH einen einzigen Python-Code-Block aus (```python ... ```), der nur die\n"
        "Funktion glob_match enthaelt. Kein Text davor/danach, keine Beispiele, keine Tests."
    ),
    "task4": (
        "Schreibe eine Python-Funktion mit GENAU dieser Signatur:\n\n"
        "    def eval2(s: str) -> int:\n\n"
        "Sie wertet einen arithmetischen Ausdruck aus und gibt das Ganzzahl-Ergebnis zurueck. Regeln:\n"
        "- Operanden sind nicht-negative Ganzzahlen.\n"
        "- Operatoren + - * / mit ueblicher Vorrangregel (* und / vor + und -), links-assoziativ.\n"
        "- '-' ist SOWOHL binaere Subtraktion ALS AUCH unaeres Vorzeichen (Minus vor einem Faktor):\n"
        "  '-5' -> -5, '3*-2' -> -6, '2--3' -> 5, '-(2+3)' -> -5, '-(-4)' -> 4. Unaeres Minus bindet an den\n"
        "  folgenden Faktor (staerker als * und /), so dass '-3*2' -> -6.\n"
        "- Klammern ( ) sind erlaubt und beliebig tief schachtelbar.\n"
        "- '/' ist Ganzzahl-Division, die ZUR NULL HIN abschneidet: 7/-2 -> -3, (1-10)/2 -> -4.\n"
        "- Alle Leerzeichen werden ignoriert ('  -  5 ' -> -5).\n"
        "- Division durch Null MUSS ZeroDivisionError ausloesen (auch '5/-0').\n"
        "- Jeder ungueltige/unvollstaendige Ausdruck ('2+', '--', unbekanntes Zeichen) MUSS ValueError ausloesen.\n\n"
        "Gib AUSSCHLIESSLICH einen einzigen Python-Code-Block aus (```python ... ```), der nur die\n"
        "Funktion eval2 enthaelt. Kein Text davor/danach, keine Beispiele, keine Tests."
    ),
    "task5": (
        "Schreibe eine Python-Funktion mit GENAU dieser Signatur:\n\n"
        "    def evaluate(tool_name: str, tool_input: dict, prior_text) -> tuple:\n\n"
        "Sie entscheidet, ob eine geplante Datei-Aenderung an einer geschuetzten Datei BLOCKIERT wird,\n"
        "und gibt (blocked: bool, reason: str) zurueck (blocked=True = blockiert; reason ist beliebiger\n"
        "Text). prior_text ist der bisherige Datei-Inhalt (str) ODER None (Datei existiert noch nicht).\n\n"
        "Schritt 1 - neuen Inhalt rekonstruieren (Ergebnis None bedeutet 'nicht rekonstruierbar'):\n"
        "- tool_name == 'Write': neuer Inhalt = tool_input['content'], falls das ein str ist, sonst None.\n"
        "- tool_name == 'Edit': wenn prior_text None -> None. Sonst old=tool_input['old_string'],\n"
        "  new=tool_input['new_string']; None falls old/new nicht str, oder old == '', oder old nicht in\n"
        "  prior_text. Sonst ersetze old durch new: bei tool_input.get('replace_all') ALLE Vorkommen,\n"
        "  sonst nur das ERSTE.\n"
        "- tool_name == 'MultiEdit': wenn prior_text None -> None. edits=tool_input['edits'] muss eine\n"
        "  NICHT-leere Liste sein, sonst None. Wende die edits NACHEINANDER an (jeder Schritt wie ein Edit,\n"
        "  auf dem Ergebnis des vorherigen): jedes edit ein dict mit old/new als str, old != '', und old\n"
        "  muss im AKTUELLEN (bereits geaenderten) Text vorkommen - sonst None. replace_all je edit wie bei Edit.\n"
        "- jeder andere tool_name -> None.\n"
        "Ist der neue Inhalt None -> return (True, ...) (fail-closed).\n\n"
        "Schritt 2 - Header-Schutz: Ein YAML-Header ist ein Block, der (nach evtl. fuehrenden Leerzeilen und\n"
        "einem optionalen BOM-Zeichen) mit einer Zeile '---' beginnt und weiter unten eine weitere Zeile '---'\n"
        "hat. Wenn prior_text NICHT None ist UND einen intakten Header HATTE UND der neue Inhalt keinen intakten\n"
        "Header mehr hat -> return (True, ...). (Ein fehlender Header blockt NUR bei Verlust eines vorhandenen;\n"
        "Neuanlage ohne Header ist erlaubt.)\n\n"
        "Schritt 3 - Kuerzungs-Schutz (NUR wenn prior_text nicht None), Schwelle 50%:\n"
        "- wenn neue Zeilenzahl < 50% der alten Zeilenzahl -> return (True, ...).\n"
        "- wenn neue Zeichenzahl < 50% der alten Zeichenzahl -> return (True, ...).\n"
        "  (Zeilen via splitlines(), Zeichen via len().)\n"
        "Sonst: return (False, '').\n\n"
        "Gib AUSSCHLIESSLICH einen einzigen Python-Code-Block aus (```python ... ```), der nur evaluate\n"
        "(plus etwaige Hilfsfunktionen) enthaelt. Kein Text davor/danach, keine Beispiele, keine Tests."
    ),
    "task6": (
        "Schreibe eine Python-Funktion mit GENAU dieser Signatur:\n\n"
        "    def count_live_entries(text: str, stichtag: str) -> int:\n\n"
        "text ist ein Markdown-Dokument mit einem Verlaufs-Ledger; stichtag ist ein Datum 'YYYY-MM-DD'.\n"
        "Die Funktion zaehlt, wie viele Chronik-Eintraege LIVE bleiben (nicht ins Archiv wandern). Regeln:\n"
        "- Finde die ERSTE Zeile, die mit '## Welle-Chronik' beginnt. Gibt es keine -> ValueError.\n"
        "- Eintraege dieser Sektion sind Zeilen, die mit '### ' beginnen; die Sektion endet bei der naechsten\n"
        "  Zeile, die mit '## ' beginnt (oder am Dateiende). Nur Eintraege INNERHALB dieser Sektion zaehlen.\n"
        "- Ein Eintrag ist datiert, wenn direkt nach '### ' ein Datum 'YYYY-MM-DD' steht; sonst undatiert.\n"
        "- Die Chronik ist von oben (neu) nach unten (alt) sortiert. Laufe die Eintraege von oben durch:\n"
        "  * Solange noch KEIN zu alter Eintrag gesehen wurde: ein Eintrag bleibt LIVE, wenn er undatiert ist\n"
        "    ODER sein Datum >= stichtag ist. Der ERSTE Eintrag mit Datum < stichtag markiert den Schnitt -\n"
        "    er UND alle folgenden wandern (zaehlen NICHT als live).\n"
        "  * Nach dem Schnitt: taucht noch ein Eintrag mit Datum >= stichtag auf, ist die Chronik\n"
        "    nicht-monoton -> ValueError.\n"
        "- Datums-Vergleich als ISO-String ('2026-07-05' < '2026-07-10').\n"
        "Rueckgabe: Anzahl der live bleibenden Eintraege (int).\n\n"
        "Gib AUSSCHLIESSLICH einen einzigen Python-Code-Block aus (```python ... ```), der nur\n"
        "count_live_entries enthaelt. Kein Text davor/danach, keine Beispiele, keine Tests."
    ),
}
FUNC = {"task1": "parse_dauer", "task2": "eval_ausdruck",
        "task3": "glob_match", "task4": "eval2",
        "task5": "evaluate", "task6": "count_live_entries"}
TASKS = ("task1", "task2")
TASKS_V3 = ("task3", "task4")
TASKS_V4 = ("task5", "task6")

# Einzeilige Spec fuer arg-CLIs (opencode/agy): Umbrueche -> Leerzeichen.
# Grund: die agentischen CLIs ignorieren die Popen-cwd, laufen zum gemeinsamen
# Wurzelordner hoch und verwechseln zwei iso-Ordner (Pilot-Befund) -> KEINE Datei
# mehr, Spec direkt inline. Ein einzeiliger arg umgeht die Windows-Newline-Truncation.
SPEC_ONELINE = {t: " ".join(SPEC[t].split()) for t in SPEC}

# Sauberer, LEERER cwd fuer arg-CLIs: findet nichts, was verwirrt.
CLEAN = os.path.join(HERE, "_clean")
os.makedirs(CLEAN, exist_ok=True)

# ---- Modell-Set (identisch zu Review v2) ----
FULL = [
    ("codex", "gpt-5.6-sol",   "gpt-5.6-sol",   "stdin"),
    ("codex", "gpt-5.6-terra", "gpt-5.6-terra", "stdin"),
    ("codex", "gpt-5.6-luna",  "gpt-5.6-luna",  "stdin"),
    ("codex", "gpt-5.4-mini",  "gpt-5.4-mini",  "stdin"),
    ("claude", "opus-4-8",   "claude-opus-4-8",   "stdin"),
    ("claude", "sonnet-4-6", "claude-sonnet-4-6", "stdin"),
    ("claude", "haiku-4-5",  "claude-haiku-4-5",  "stdin"),
    ("agy", "gemini-3.1-pro",   ("Gemini 3.1 Pro (Low)", "Gemini 3.1 Pro (High)"),      "arg"),
    ("agy", "gemini-3.5-flash", ("Gemini 3.5 Flash (Medium)", "Gemini 3.5 Flash (High)"), "arg"),
    ("opencode", "big-pickle", "opencode/big-pickle",      "arg"),
]


def build_cmd(cli, spec, tier):
    """gibt (basis_argv, effort_label). arg-CLIs OHNE Prompt (run haengt Spec je Task an);
    stdin-CLIs kriegen Spec via stdin."""
    if cli == "codex":
        eff = "medium" if tier == "T1" else "xhigh"
        argv = [CODEX, "exec", "--skip-git-repo-check", "-c", 'sandbox_mode="read-only"',
                "-c", f'model="{spec}"', "-c", f'model_reasoning_effort="{eff}"']
        return argv, eff
    if cli == "claude":
        eff = "medium" if tier == "T1" else "xhigh"
        # --output-format json -> liefert result(=Code) + usage(tokens) + total_cost_usd
        return [CLAUDE, "-p", "--model", spec, "--effort", eff, "--output-format", "json"], eff
    if cli == "opencode":
        # OpenCode 2.4.4: Variante im Modellnamen (provider/model#variant), kein --variant mehr.
        model = spec + "#high" if tier == "T2" else spec
        argv = [OPENCODE, "run", "--standalone", "-m", model, "--format", "json"]   # JSONL: text + step_finish.tokens
        lab = "high" if tier == "T2" else "default"
        return argv, lab                       # Spec-arg haengt run() an
    if cli == "agy":
        name = spec[0] if tier == "T1" else spec[1]
        lab = "Low/Med" if tier == "T1" else "High"
        return [AGY, "--model", name, "-p"], lab   # Spec-arg haengt run() an (nach -p)
    raise ValueError(cli)


def strip_ansi(s): return re.sub(r"\x1b\[[0-9;]*m", "", s or "")


def parse_output(cli, out):
    """Trennt Modell-TEXT (fuer Code-Extraktion) von TOKEN-Zahlen je CLI.
    Rueckgabe: {text, tin, tout, treason, ttot, cost}. None = nicht gemessen (agy=komplett).
    Robust: bei Parse-Fehler faellt text auf Rohausgabe zurueck, Tokens = None."""
    r = {"text": strip_ansi(out), "tin": None, "tout": None, "treason": None, "ttot": None, "cost": None}
    o = strip_ansi(out)
    if cli == "claude":
        try:
            i = o.find("{")                               # Hook-Fehlerzeilen koennen JSON umrahmen
            d, _ = json.JSONDecoder().raw_decode(o, i)     # parst nur das erste JSON-Objekt
            r["text"] = d.get("result", o)
            u = d.get("usage", {})
            r["tin"] = u.get("input_tokens"); r["tout"] = u.get("output_tokens")
            if r["tin"] is not None and r["tout"] is not None:
                r["ttot"] = r["tin"] + r["tout"]          # cache separat, nicht mitgezaehlt
            r["cost"] = d.get("total_cost_usd")
        except Exception:
            pass                                          # Timeout/Error -> Rohtext, Tokens None
    elif cli == "opencode":
        texts = []
        for line in o.splitlines():
            line = line.strip()
            if not line or line[0] != "{":
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get("type") == "text":
                texts.append(d.get("part", {}).get("text", ""))
            elif d.get("type") == "step_finish":
                part = d.get("part", {}); tok = part.get("tokens", {})
                r["tin"] = tok.get("input"); r["tout"] = tok.get("output")
                r["treason"] = tok.get("reasoning"); r["ttot"] = tok.get("total")
                r["cost"] = part.get("cost")
        if texts:
            r["text"] = "\n".join(texts)
    elif cli == "codex":
        # druckt "tokens used" + Zahl in der Folgezeile (z.B. "7.370" -> Gesamt, kein in/out-Split)
        lines = o.splitlines()
        for i, ln in enumerate(lines):
            if "tokens used" in ln.lower():
                for nxt in lines[i + 1:i + 3]:
                    digits = re.sub(r"[^\d]", "", nxt)
                    if digits:
                        r["ttot"] = int(digits); break
                break
    # agy: alles None (nicht messbar) — Renderer zeigt "?"
    return r


def run(argv_base, feed, task, tmo):
    with startkoordination.einlass(
            "cli_adapter", set_schalter.ticket_kennung_aus_cwd(os.getcwd()),
            set_ordner=os.getcwd(), quelle="bench"):
        return _run_eingelassen(argv_base, feed, task, tmo)


def _run_eingelassen(argv_base, feed, task, tmo):
    t = time.time()
    stdin_arg = subprocess.PIPE if feed == "stdin" else subprocess.DEVNULL
    argv = argv_base if feed == "stdin" else (argv_base + [SPEC_ONELINE[task]])
    try:
        pruefe_start(argv)  # #575 E4: fail closed before direct OpenCode spawn
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=stdin_arg, text=True, encoding="utf-8", errors="replace", cwd=CLEAN,
                             env=mit_sub_marke(), **verborgen_kwargs())
    except Exception as e:
        return -1, "SPAWN:" + str(e)[:100], time.time() - t
    try:
        out, _ = p.communicate(input=(SPEC[task] if feed == "stdin" else None), timeout=tmo)
        return p.returncode, out or "", time.time() - t
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        try: out, _ = p.communicate(timeout=10)
        except Exception: out = ""
        return -9, "TIMEOUT " + (out or ""), time.time() - t


def extract_code(out, task):
    """Code-Block aus Modell-Antwort ziehen; bevorzugt Block mit der Ziel-def."""
    o = strip_ansi(out)
    target = "def " + FUNC[task]
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", o, re.S | re.I)
    cand = [b for b in blocks if target in b] or blocks
    if cand:
        return cand[0]
    # Fallback ohne Fence: ab frueheste import/from/def-Zeile bis Ende (imports mitnehmen)
    idx = o.find(target)
    if idx != -1:
        head = o[:idx]
        m = re.search(r"(?m)^\s*(?:import |from )\S", head)
        start = m.start() if m else idx
        return o[start:]
    return None


def judge(code, task):
    """Kandidaten-Code speichern + versteckte Tests in eigenem Prozess laufen lassen."""
    if not code or ("def " + FUNC[task]) not in code:
        return 0, 15, "nocode"
    fpath = os.path.join(CAND, f"c_{uuid.uuid4().hex[:8]}.py")
    open(fpath, "w", encoding="utf-8").write(code)
    try:
        r = subprocess.run([sys.executable, JUDGE, fpath, task],
                           capture_output=True, text=True, timeout=JUDGE_T)
        m = re.search(r"SCORE (\d+) (\d+)", r.stdout or "")
        if m:
            return int(m.group(1)), int(m.group(2)), "ok"
        return 0, 15, "judgeerr"
    except subprocess.TimeoutExpired:
        return 0, 15, "hang"
    finally:
        try: os.remove(fpath)
        except Exception: pass


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("vergleich", nargs="?", default="pilot",
                   choices=("pilot", "full", "v3", "v3pilot", "v4", "v4pilot"))
    p.add_argument("anzahl", nargs="?", type=int)
    args = p.parse_args(argv)
    which = args.vergleich
    repeat = args.anzahl if args.anzahl is not None else (1 if which in ("pilot", "v3pilot", "v4pilot", "v3", "v4") else 3)
    entries = FULL
    tasks = TASKS
    if which in ("pilot", "v3pilot", "v4pilot"):
        want = {"gpt-5.4-mini", "haiku-4-5", "gemini-3.5-flash"}
        entries = [e for e in FULL if e[1] in want]
    if which in ("v3", "v3pilot"):        # Haerte-Datei: task3 (glob) + task4 (eval2)
        tasks = TASKS_V3
    if which in ("v4", "v4pilot"):        # KS-nahe Haerte: task5 (persona) + task6 (ledger)
        tasks = TASKS_V4
    tsv = os.path.join(HERE, f"build_{which}.tsv")
    rawpath = os.path.join(HERE, f"build_{which}_raw.json")
    allraw = []
    print(f"== Bau-Test [{which}] REPEAT={repeat} Tasks={list(tasks)} (15 Tests je Task) ==", flush=True)
    def tok(v): return "" if v is None else str(v)
    with open(tsv, "w", encoding="utf-8") as f:
        f.write("cli\tmodel\ttier\teff\ttask\trep\tpass\ttotal\tquote\texit\tlat_s\tsrc\t"
                "tin\ttout\ttreason\tttot\tcost\n"); f.flush()
        for cli, label, spec, feed in entries:
            for tier in ("T1", "T2"):
                argv, eff = build_cmd(cli, spec, tier)
                tmo = timeout_for(cli, tier)
                for task in tasks:
                    for rep in range(1, repeat + 1):
                        rc, out, dt = run(argv, feed, task, tmo)
                        pr = parse_output(cli, out)              # TEXT + Tokens je CLI trennen
                        code = extract_code(pr["text"], task)
                        p, tot, src = judge(code, task)
                        q = p / tot if tot else 0.0
                        tin, tout, treason, ttot, cost = pr["tin"], pr["tout"], pr["treason"], pr["ttot"], pr["cost"]
                        f.write(f"{cli}\t{label}\t{tier}\t{eff}\t{task}\t{rep}\t{p}\t{tot}\t{q:.2f}\t{rc}\t{dt:.0f}\t{src}\t"
                                f"{tok(tin)}\t{tok(tout)}\t{tok(treason)}\t{tok(ttot)}\t{tok(cost)}\n"); f.flush()
                        allraw.append({"cli":cli,"model":label,"tier":tier,"eff":eff,"task":task,"rep":rep,
                                       "pass":p,"total":tot,"quote":round(q,2),"exit":rc,"lat":round(dt,1),"src":src,
                                       "tin":tin,"tout":tout,"treason":treason,"ttot":ttot,"cost":cost,
                                       "code":(code or "")[:2000],"raw":strip_ansi(out)[:3000]})
                        json.dump(allraw, open(rawpath,"w",encoding="utf-8"), ensure_ascii=False, indent=1)
                        print(f"[{cli:8}] {label:16} {tier}/{eff:7} {task} r{rep} "
                              f"pass={p}/{tot} q={q:.2f} {dt:.0f}s tok(out={tok(tout)} tot={tok(ttot)}) exit={rc} src={src}", flush=True)
    print("DONE ->", tsv, flush=True)


if __name__ == "__main__":
    main()
