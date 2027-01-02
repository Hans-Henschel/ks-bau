#!/usr/bin/env python3
"""SYS-BENCH-01 Review-Test v2 (Wegwerf) — ZWEI Intelligenz-Stufen.

Neu vs v1: (a) haertere Datei target_review_v2.py (8 Bugs, breitere Spreizung),
(b) jedes Modell laeuft auf T1=medium UND T2=xhigh/high (pro CLI eigene Mechanik,
protokolliert), (c) Ground-Truth als Mengen akzeptierter Zeilen je Bug (fair bei
mehrzeiligen Bugs). Scoring objektiv: Recall/Precision/F1. Pfade auf __file__.

Aufruf:  python review_bench2.py pilot | full [REPEAT]   oder   --modell cli:modell [...]
"""
import argparse
import subprocess, time, os, re, json, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# W-OC-TITEL-SOFORT-1 (E6): Sub-Marke fuer jeden von KS gestarteten OpenCode-Lauf.
# Eine Quelle: scripts/oc_sitzung_art.py — hier nur Import + env= am Popen.
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from oc_sitzung_art import mit_sub_marke  # noqa: E402
from opencode_gate_canary import pruefe_start
from start_hilfe import verborgen_kwargs
ISO = os.path.join(HERE, "bench_v2")            # isolierter Ordner: NUR target_review_v2.py
TARGET = os.path.join(ISO, "target_review_v2.py")

def programm(cli):
    import cli_adapter
    # Codex ist nur historischer Vergleichsweg, kein aktueller Adapter-Runner.
    # Auch dort die vorhandene native PATH-Aufloesung des Adapters verwenden.
    exe = (cli_adapter._which_nativ("codex") if cli == "codex"
           else cli_adapter._resolve_bin(cli))
    if not exe:
        raise FileNotFoundError("Programm fuer %s fehlt auf PATH" % cli)
    return exe

# Ground-Truth: Bug -> Menge akzeptierter Zeilennummern (mehrzeilige Bugs fair)
GROUND = {
    "mutable_default":   {5, 6},
    "off_by_one_sum":    {12, 13, 14},
    "no_zero_guard":     {18, 19},
    "is_vs_eq":          {23, 24},
    "alias_not_copy":    {28, 29, 30},
    "akku_not_reset":    {35, 36, 37, 40},
    "off_by_one_slice":  {44, 45, 46},
    "int_div":           {49, 50},
}
ALL_OK = set().union(*GROUND.values())
K = len(GROUND)
# 360 Sekunden · Bestand origin/main · Alt-Weg beendet haengende Prozessbaeume.
T = 360

def numbered_file():
    lines = open(TARGET, encoding="utf-8").read().splitlines()
    return "\n".join(f"{i+1:3}: {ln}" for i, ln in enumerate(lines))

# INLINE (codex/claude via stdin): nummerierter Code direkt im Prompt
PROMPT_INLINE = (
    "Du bist Code-Auditor. Unten steht eine Python-Datei MIT vorangestellten "
    "Zeilennummern. Sie enthaelt mehrere echte Bugs (Logik/Korrektheit). Finde ALLE "
    "Bugs. Antworte AUSSCHLIESSLICH mit einem JSON-Array, kein Text davor oder danach. "
    'Jedes Element genau: {"line": ZEILENNUMMER, "issue": "kurze Beschreibung"}. '
    "Nur echte Bugs melden, keine reinen Stil-/Namensfragen.\n\nDATEI:\n" + numbered_file()
)
# READ (agy/opencode via arg, einzeilig -> kein cmd-Abschnitt): Datei selbst lesen
PROMPT_READ = (
    "Lies die Datei target_review_v2.py im aktuellen Verzeichnis. Sie enthaelt mehrere "
    "echte Bugs (Logik/Korrektheit). Finde ALLE Bugs. Antworte AUSSCHLIESSLICH mit einem "
    'JSON-Array, kein Text davor oder danach. Jedes Element genau: {"line": ZEILENNUMMER, '
    '"issue": "kurze Beschreibung"}. Nur echte Bugs, keine reinen Stil-/Namensfragen.'
)

# Modell-Set: (cli, label, spec, feed). spec je CLI unterschiedlich (s. build_cmd).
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

# Stufen-Mechanik je CLI: gibt (argv, tier_label)
def build_cmd(cli, spec, tier):
    exe = programm(cli)
    if cli == "codex":
        eff = "medium" if tier == "T1" else "xhigh"
        argv = [exe, "exec", "--skip-git-repo-check", "-c", 'sandbox_mode="read-only"',
                "-c", f'model="{spec}"', "-c", f'model_reasoning_effort="{eff}"']
        return argv, eff
    if cli == "claude":
        eff = "medium" if tier == "T1" else "xhigh"
        return [exe, "-p", "--model", spec, "--effort", eff], eff   # Prompt via stdin
    if cli == "opencode":
        # Benannter Start bleibt fuer den statischen Startstellen-Waechter sichtbar.
        OPENCODE = exe
        # OpenCode 2.4.4: Variante im Modellnamen (provider/model#variant), kein --variant mehr.
        model = spec + "#high" if tier == "T2" else spec
        argv = [OPENCODE, "run", "--standalone", "-m", model]
        lab = "high" if tier == "T2" else "default"
        argv += [PROMPT_READ]
        return argv, lab
    if cli == "agy":
        name = spec[0] if tier == "T1" else spec[1]
        lab = "Low/Med" if tier == "T1" else "High"
        return [exe, "--model", name, "-p", PROMPT_READ], lab
    raise ValueError(cli)

def strip_ansi(s): return re.sub(r"\x1b\[[0-9;]*m", "", s or "")

def run(argv, feed):
    # Spaet importiert: set_schalter bestimmt beim Import den Hauptordner per git; --help muss ohne git laufen.
    import startkoordination
    import set_schalter
    with startkoordination.einlass(
            "cli_adapter", set_schalter.ticket_kennung_aus_cwd(os.getcwd()),
            set_ordner=os.getcwd(), quelle="bench"):
        return _run_eingelassen(argv, feed)


def _run_eingelassen(argv, feed):
    t = time.time()
    stdin_arg = subprocess.PIPE if feed == "stdin" else subprocess.DEVNULL
    try:
        pruefe_start(argv)  # #575 E4: fail closed before direct OpenCode spawn
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=stdin_arg, text=True, encoding="utf-8", errors="replace", cwd=ISO,
                             env=mit_sub_marke(), **verborgen_kwargs())
    except Exception as e:
        return -1, "SPAWN:" + str(e)[:100], time.time() - t
    try:
        out, _ = p.communicate(input=(PROMPT_INLINE if feed == "stdin" else None), timeout=T)
        return p.returncode, out or "", time.time() - t
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        # 10 Sekunden · Bestand origin/main · Rest-Ausgabe nach taskkill einsammeln.
        try: out, _ = p.communicate(timeout=10)
        except Exception: out = ""
        return -9, "TIMEOUT " + (out or ""), time.time() - t

def extract_lines(out):
    o = strip_ansi(out)
    nums, dec, i, arrays = set(), json.JSONDecoder(), 0, []
    while i < len(o):
        if o[i] == "[":
            try:
                val, end = dec.raw_decode(o, i)
                if isinstance(val, list):
                    arrays.append(val); i = end; continue
            except Exception:
                pass
        i += 1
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
    if any(a == [] for a in arrays):
        return nums, "json"  # Leeres, aber gueltiges Urteil ist auswertbar: Recall 0.
    for m in re.finditer(r'(?:"?line"?|zeile)\D{0,4}(\d{1,3})', o, re.I):
        n = int(m.group(1))
        if 1 <= n <= 55: nums.add(n)
    return nums, ("kw" if nums else "none")

def score(reported):
    hits = [b for b, ok in GROUND.items() if reported & ok]
    matched = reported & ALL_OK
    recall = len(hits) / K
    precision = (len(matched) / len(reported)) if reported else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    missed = [b for b in GROUND if b not in hits]
    return recall, precision, f1, hits, missed

def messe(modell, wiederholungen=3, effort=None):
    """Ein Zugang, eine Denkstufe; Scoring unveraendert ueber score()."""
    import langstack_probe
    import tempfile
    import shutil
    import hashlib
    from pathlib import Path
    from gegencheck import ist_anbieter_absage, ist_anbieter_stoerung
    from bench.gobias import gobias_messung as gm
    # #5420: Modell und Denkstufe aus dem Startnamen.
    modell, effort = gm.startangabe(modell, effort)
    # Gemeinsamer Eingang: Konto-Liste und Effort gelten fuer jeden Aufrufer (auch pruefer_messung).
    pruefe_effort(pruefe_modell(modell)[0], effort)
    cli, name = gm.pr2_zerlege_modell(modell)
    if wiederholungen < 1:
        raise ValueError("wiederholungen muss positiv sein")
    ergebnisse = []
    for _ in range(wiederholungen):
        start = time.monotonic()
        # Lieferart des alten Pruefstands bleibt erhalten.
        prompt = PROMPT_INLINE if cli in ("claude", "codex") else PROMPT_READ
        # Die PR2-Lese-Sperren verlangen einen Ordner ausserhalb des Repo-Laufwerks.
        with tempfile.TemporaryDirectory(prefix="review_") as ws:
            shutil.copyfile(TARGET, Path(ws) / "target_review_v2.py")
            rollen_bytes = gm.PR2_ROLLE.read_bytes()
            gm.pr2_richte_arbeitsordner_ein(
                ws, cli, rollen_bytes, hashlib.sha256(rollen_bytes).hexdigest(),
                gm._REPO, modell=name)
            optionen = {}
            if cli in ("opencode", "pi"):
                optionen["rolle"] = gm.PR2_ROLLE_NAME
            antwort, huelle = langstack_probe.rufe_modell(
                cli, name, prompt, effort=effort, workspace_root=ws, timeout_s=0, **optionen)
            verbrauch, _spur = gm.pr2_sitzung_lesen(cli, ws, huelle)
        reported, quelle = extract_lines(antwort)
        recall, precision, f1, hits, missed = score(reported)
        meta = huelle["meta"]
        sauber = gm.ern._lauf_sauber_aus_feldern(
            meta.get("adapter_exit"), meta.get("returncode"),
            meta.get("abbruch_grund"), meta.get("run_status"))
        konto, _beleg = ist_anbieter_absage(meta)
        # #5871: eine Anbieter-Stoerung ist Betriebs-Ausfall wie eine Konto-Absage.
        konto = konto or ist_anbieter_stoerung(meta)[0]
        ergebnisse.append(dict(recall=recall, precision=precision, f1=f1,
                               stabil=sauber and quelle != "none", hits=hits,
                               konto_ausfall=not sauber and konto,
                               missed=missed, reported=sorted(reported),
                               dauer_s=time.monotonic() - start,
                               kosten_usd=verbrauch.get("kosten_usd", "Messweg fehlt")))
    kosten = [r["kosten_usd"] for r in ergebnisse]
    return {**{k: [r[k] for r in ergebnisse if not r["konto_ausfall"]]
               for k in ("recall", "precision", "f1")},
            "laeufe": ergebnisse, "aufrufe": wiederholungen,
            "laeufe_auswertbar": sum(r["stabil"] for r in ergebnisse),
            "ausfaelle": sum(not r["stabil"] and not r["konto_ausfall"] for r in ergebnisse),
            "konto_ausfaelle": sum(r["konto_ausfall"] for r in ergebnisse),
            "kosten_usd": sum(kosten) if all(isinstance(k, (int, float)) for k in kosten)
            else "Messweg fehlt"}


# Gueltige Zugaenge fuer --modell: eine Quelle, cli_adapter.CLIS (opencode|claude|agy|pi).
def gueltige_clis():
    import cli_adapter
    return sorted(cli_adapter.CLIS)


def pruefe_modell(wert):
    """`cli:modell` mit bekanntem cli -> (cli, modell); sonst ValueError mit Hinweis."""
    cli, _, name = wert.partition(":")
    clis = gueltige_clis()
    if not cli or not name:
        raise ValueError("--modell erwartet 'cli:modellname', bekommen: %r" % wert)
    if cli not in clis:
        raise ValueError("--modell: unbekannter Zugang %r (gueltig: %s)" % (cli, ", ".join(clis)))
    # Konto-Liste (Hans' Wort, Ticket #3126): dieselbe Quelle und Zerlegung wie
    # model_registry.pruefe_modellname; kein Schalter zum Umgehen.
    import model_registry
    konto, basis = model_registry._teile(name)
    if konto in model_registry.CLI_KONTO_AUSSCHLUSS.get(cli, ()):
        raise ValueError(
            "--modell: %r ist unter CLI %r ausgeschlossen (Quelle: "
            "model_registry.CLI_KONTO_AUSSCHLUSS). Kein Lauf." % (wert, cli))
    erlaubt = model_registry.KONTO_ALLOWLIST.get(konto)
    if erlaubt is not None and basis not in erlaubt:
        raise ValueError(
            "--modell: %r ist fuer Konto %r nicht erlaubt (erlaubt: %s; Quelle: "
            "model_registry.KONTO_ALLOWLIST). Kein Lauf."
            % (wert, konto, ", ".join("%s/%s" % (konto, e) for e in sorted(erlaubt))))
    return cli, name


def pruefe_effort(cli, effort):
    """Effort gegen die Quelle des Adapters (cli_adapter.PI_DENKSTUFEN, nur pi); sonst ValueError.

    Nur pi fuehrt im Adapter eine wiederverwendbare Werteliste. opencode/claude geben den Wert
    ungeprueft weiter, agy prueft ihn nur inline im Adapter (kein Nachbau hier).
    """
    if effort is None or cli != "pi":
        return
    import cli_adapter
    if effort not in cli_adapter.PI_DENKSTUFEN:
        raise ValueError("--effort %r ungueltig fuer pi (gueltig: %s; Quelle: "
                         "cli_adapter.PI_DENKSTUFEN). Kein Lauf."
                         % (effort, "|".join(cli_adapter.PI_DENKSTUFEN)))


def hilfe_ende():
    sets = {"pilot": "gpt-5.4-mini, haiku-4-5, gemini-3.5-flash (je beide Stufen, Standard 1 Lauf)",
            "full": "alle %d Eintraege der Liste FULL (Standard 3 Laeufe)" % len(FULL)}
    zeilen = ["Vergleichslisten (Positionsargument, ohne Angabe: pilot):"]
    zeilen += ["  %-6s %s" % (k, v) for k, v in sets.items()]
    zeilen += ["",
               "Einzelmessung:  --modell cli:modell [--effort STUFE] [--wiederholungen N]",
               "  Gueltige cli: siehe cli_adapter.CLIS "
               "(die Hilfe laedt den Adapter bewusst nicht; ein falscher Zugang meldet die Liste mit Exit 2).",
               "  Beispiele: opencode:opencode/gemini-4-hydrogen | agy:gemini-4-neon-medium | "
               "claude:claude-opus-5-5",
               "  --modell laesst sich wiederholen; nicht mit Vergleichsliste kombinieren.",
               "Vor dem Lauf geprueft (Fehler = Exit 2, kein Modell-Lauf): Form cli:modell, Zugang, "
               "Konto-Ausschluss (model_registry.CLI_KONTO_AUSSCHLUSS), "
               "Konto-Liste (model_registry.KONTO_ALLOWLIST, z. B. commandcode nur 2 Modelle), "
               "--effort nur mit --modell, Wiederholungen positiv, --effort-Wert nur bei pi "
               "(cli_adapter.PI_DENKSTUFEN).",
               "Nicht geprueft: --effort-Wert bei opencode/claude/agy und ein unbekannter Modellname "
               "bei erlaubtem Zugang; beides scheitert erst im Lauf bzw. wirkt erst dort.",
               "-h/--help Exit 0."]
    return "\n".join(zeilen) + "\n"


def parser():
    p = argparse.ArgumentParser(description=__doc__, epilog=hilfe_ende(),
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("vergleich", nargs="?", choices=("full", "pilot"),
                   help="Vergleichsliste (siehe unten); Standard pilot")
    p.add_argument("anzahl", nargs="?", type=int, help="Laeufe je Eintrag/Stufe")
    p.add_argument("--modell", action="append", metavar="cli:modell",
                   help="Einzelmessung eines Zugangs, wiederholbar")
    p.add_argument("--wiederholungen", type=int, default=None, help="Laeufe je --modell (Standard 3)")
    p.add_argument("--effort", help="Denkstufe an den Adapter (nur mit --modell; CLI-abhaengig)")
    return p


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    which = args.vergleich if args.vergleich else "pilot"
    # 1 bei pilot, sonst 3 · origin/main:164 · Pilot ohne Zahl kostet nur einen Lauf je Stufe.
    repeat = (args.anzahl if args.anzahl is not None else
              args.wiederholungen if args.wiederholungen is not None else
              1 if not args.modell and which == "pilot" else 3)
    if repeat < 1:
        p.error("Wiederholungen muessen positiv sein")
    if args.effort and not args.modell:
        p.error("--effort gilt nur mit --modell")
    if args.modell:
        if args.vergleich or args.anzahl:
            p.error("--modell und Vergleichsliste nicht kombinieren")
        for modell in args.modell:
            try:
                pruefe_effort(pruefe_modell(modell)[0], args.effort)
            except ValueError as e:
                p.error(str(e))
        for modell in args.modell:
            print(json.dumps(messe(modell, repeat, args.effort), ensure_ascii=False))
        return 0
    entries = FULL
    if which == "pilot":
        want = {"gpt-5.4-mini", "haiku-4-5", "gemini-3.5-flash"}
        entries = [e for e in FULL if e[1] in want]
    tsv = os.path.join(HERE, f"review2_{which}.tsv")
    raw = os.path.join(HERE, f"review2_{which}_raw.json")
    allraw = []
    print(f"== Review v2 [{which}] REPEAT={repeat} K={K} Bugs={list(GROUND)} ==", flush=True)
    with open(tsv, "w", encoding="utf-8") as f:
        f.write("cli\tmodel\ttier\teff\trep\trecall\tprec\tf1\texit\tlat_s\tsrc\tn_rep\tmissed\n"); f.flush()
        for cli, label, spec, feed in entries:
            for tier in ("T1", "T2"):
                argv, eff = build_cmd(cli, spec, tier)
                for rep in range(1, repeat + 1):
                    rc, out, dt = run(argv, feed)
                    reported, src = extract_lines(out)
                    recall, prec, f1, hits, missed = score(reported)
                    f.write(f"{cli}\t{label}\t{tier}\t{eff}\t{rep}\t{recall:.2f}\t{prec:.2f}\t{f1:.2f}\t{rc}\t{dt:.0f}\t{src}\t{len(reported)}\t{'|'.join(missed)}\n"); f.flush()
                    allraw.append({"cli":cli,"model":label,"tier":tier,"eff":eff,"rep":rep,"recall":recall,
                                   "prec":prec,"f1":f1,"exit":rc,"lat":round(dt,1),"src":src,
                                   "reported":sorted(reported),"hits":hits,"missed":missed,"raw":strip_ansi(out)[:3000]})
                    json.dump(allraw, open(raw,"w",encoding="utf-8"), ensure_ascii=False, indent=1)
                    print(f"[{cli:8}] {label:16} {tier}/{eff:7} r{rep} recall={recall:.2f} prec={prec:.2f} "
                          f"f1={f1:.2f} src={src} {dt:.0f}s exit={rc} missed={missed}", flush=True)
    print("DONE ->", tsv, flush=True)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
