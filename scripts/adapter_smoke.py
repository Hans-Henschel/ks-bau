#!/usr/bin/env python3
"""adapter_smoke — wiederholbarer Ende-zu-Ende-Live-Smoke der drei Adapter-Teile.

Der SYS-NEUTRAL-Adapter (cli_adapter.py + gegencheck.py + build.py) war bisher nur
mit Unit-Tests (Subprozess gemockt) + einem EINMALIGEN Live-Smoke geprueft. Dieses
Skript macht den Live-Beweis WIEDERHOLBAR: jeder Lauf feuert die ECHTEN CLIs
(opencode/claude/agy/pi) gegen die drei Adapter-Schnittstellen und meldet je Schritt
PASS/FAIL + Exit-Code + Dauer + Ausgabe-Snippet.

Kein KS-Produktivcode wird veraendert — dieses Skript ruft die Adapter nur als
Subprozess (python <adapter> ...), genau wie der Router es taete.

Nutzung:
  python scripts/adapter_smoke.py --dry     # KOSTENLOS: nur Binaries + --help-Checks,
                                            #   keine bezahlten Modell-Aufrufe.
  python scripts/adapter_smoke.py           # Default-Live-Smoke: deckt ALLE DREI
                                            #   Adapter-Teile ab — S1/S2/S3 cli_adapter,
                                            #   S4 build, S6 gegencheck, S8/S9 Pi.
  python scripts/adapter_smoke.py --full    # + teure Zusatzschritte (S5 build/claude,
                                            #   S7 zweit-Konto).

Tier-Abdeckung:
  Default (ohne --full): S1 cli_adapter/opencode · S2 cli_adapter/claude ·
    S3 cli_adapter/agy · S4 build/opencode · S6 gegencheck/native ·
    S8 cli_adapter/pi · S9 gegencheck mit festem Pi-Pruefer (Slot 0).
    Damit ist JEDER der drei Adapter-Teile
    (cli_adapter, build, gegencheck) mindestens einmal echt geprueft — kein teilgruener
    Lauf mehr, bei dem gegencheck.py ungeprueft bleibt.
  --full zusaetzlich: S5 build/claude + S7 cli_adapter/OpenCode-Zen.

Flags:
  --dry            keine bezahlten Modell-Aufrufe (Binaries + --help + argv-Plausibilitaet).
  --full           zusaetzliche teure Schritte (S5 build/claude, S7 zweit-Konto).
  --opencode-model Default-Modell fuer opencode-Schritte (verlaessliches glm: baut + antwortet).
  --claude-model   Default-Modell fuer claude-Schritte (claude-haiku-5-5).
  --agy-model      Default-Modell fuer agy-Schritte.
  --pi-model       Pi-Modell fuer S8 und den festen Pruefer in S9.
                   S9 nutzt native=claude (Autorfamilie), nicht als Laeufer.
  --zweit-model    Zweit-Konto-Modell fuer S7 (DeepSeek ueber Zen, nicht Go).
  --native         gegencheck --native (Default opencode:glm-5.3-flash).
  --timeout        Timeout je Modell-Aufruf in s (Default 120).
  --keep           Temp-Dateien/out-dir behalten (nicht aufraeumen).

Exit: 0 = alle (nicht uebersprungenen) Schritte PASS · 1 = mindestens ein FAIL.
"""
import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from shutil import which
from unittest.mock import patch

# CWD-UNABHAENGIG: Script liegt in scripts/, Repo-Root = parent. Pfade an __file__
# ankern, NIE CWD-relativ (Memory: Spike-Skripte CWD-unabhaengig).
_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parent
_CLI_ADAPTER = _HERE / "cli_adapter.py"
_GEGENCHECK = _HERE / "gegencheck.py"
_BUILD = _HERE / "build.py"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# Belegte, guenstige Default-Modelle (alle per Flag ueberschreibbar).
DEFAULT_OPENCODE_MODEL = "opencode-go/glm-5.3-flash"  # #3360: Ziel-Konto Go
DEFAULT_CLAUDE_MODEL = "claude-haiku-5-5"
DEFAULT_AGY_MODEL = "agy/gemini-4-neon-medium"
DEFAULT_ZWEIT_MODEL = "opencode/deepseek-v4.1-flash"  # #3360: zweites Konto Zen
DEFAULT_PI_MODEL = "openai/gpt-6.1-sol"  # #575: live belegter Pi-Leseweg.
DEFAULT_NATIVE = "opencode:glm-5.3-flash"
DEFAULT_TIMEOUT = 120

PONG_PROMPT = "Antworte nur mit dem Wort PONG."
BUILD_TASK = (
    "Erzeuge genau eine Datei namens smoke_out.txt (Inhalt: KS-SMOKE-OK) und "
    "schreibe sie selbst in den genannten Zielordner. Melde am Ende "
    "AUSSCHLIESSLICH die Liste der angefassten Pfade zwischen den Markern "
    "<<<KS_BUILD_BEGIN>>> und <<<KS_BUILD_END>>> — OHNE Datei-Inhalte."
)
GEGENCHECK_PROMPT = (
    "Pruefe diese triviale Funktion: def add(a,b): return a+b. Ist sie korrekt? "
    "Antworte mit GO oder NO-GO."
)

SNIPPET_LEN = 120

# Bewusste CLI-Sperre (#575): EINE Quelle ist `model_registry` — dort entsteht die
# Wahl-Menge der Modelle, und `gegencheck` braucht dieselbe Erkennung. Bis #3839
# lag sie hier; der Quer-Import von `gegencheck` auf ein Test-Werkzeug war die
# Doppel-Pflege, die #3839 abschafft. Zugriff per Modul, nicht per `from`: so
# trifft ein einziger Test-Patch (`model_registry._gesperrt_grund`) alle Stellen.
def _gesperrt_grund(name):
    """Sperr-Nummer der CLI aus dem PATH, sonst None (Delegation an die eine Quelle)."""
    import model_registry
    return model_registry._gesperrt_grund(name)


# --------------------------------------------------------------------------- #
# Ergebnis-Container je Schritt.
# --------------------------------------------------------------------------- #
class StepResult:
    def __init__(self, step_id, title):
        self.step_id = step_id
        self.title = title
        self.status = "SKIP"          # PASS | FAIL | SKIP
        self.exit_code = None
        self.duration_s = 0.0
        self.snippet = ""
        self.detail = ""

    def mark(self, status, exit_code=None, duration_s=0.0, snippet="", detail=""):
        self.status = status
        self.exit_code = exit_code
        self.duration_s = round(duration_s, 2)
        self.snippet = (snippet or "").replace("\n", " ").replace("\r", " ")[:SNIPPET_LEN]
        self.detail = detail
        return self


def _run(argv, timeout):
    """Adapter als Subprozess. stdin geschlossen (input=""), capture, text.

    Kein Haengen: die Adapter erwarten den Prompt via --prompt-file, NICHT via
    stdin -> stdin sofort EOF. Python-Executable = sys.executable.
    Returns (returncode, stdout, stderr, duration_s). TimeoutExpired/OSError
    werden dem Aufrufer als Exception weitergegeben.

    SYS-BUILD-ENVELOPE-01: cwd=Repo-Wurzel. Das geerbte Arbeitsverzeichnis
    reicht ueber build.py bis ins schreibende Modell (cli_adapter._spawn setzt
    ebenfalls keins) — ein Start von ausserhalb des Repos wuerde das Modell ein
    projektfremdes Verzeichnis sehen lassen, und OpenCode lehnt den Schreib-
    zugriff headless ab.
    """
    t0 = time.time()
    # bewusst offen (low): bei TimeoutExpired killt subprocess.run nur den direkten
    # Kindprozess, nicht den ganzen aeusseren Prozessbaum (evtl. CLI-Enkel bleiben).
    # Spaeter, nicht in diesem Fix.
    import verteiler
    cp = verteiler.lauf_vertreter(
        argv, input="", capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
        cwd=str(_REPO_ROOT),
    )
    return cp.returncode, cp.stdout or "", cp.stderr or "", time.time() - t0


# --------------------------------------------------------------------------- #
# --dry: KOSTENLOS. Binaries da? --help jedes Adapter-Teils Exit 0? argv plausibel?
# --------------------------------------------------------------------------- #
def run_dry(args):
    results = []

    # D1: Binaries vorhanden, einschliesslich Pi fuer S8/S9.
    r = StepResult("D1", "Binaries vorhanden (opencode/claude/agy/pi/python)")
    opencode = which("opencode") or which("opencode.cmd") or which("opencode.exe") or which("opencode.bat")
    claude = which("claude") or which("claude.cmd") or which("claude.exe") or which("claude.bat")
    agy = which("agy") or which("agy.cmd") or which("agy.exe") or which("agy.bat")
    pi = which("pi") or which("pi.cmd")
    py = sys.executable
    missing = []
    gesperrt = []
    # #575: gesperrt (Startdatei *.gesperrt-<nr> im PATH) ist kein Fehler, sondern
    # ein gemeldeter Zustand; fehlend bleibt FAIL. Ein normal gefundenes CLI gilt
    # als gefunden, auch wenn daneben eine Sperrdatei liegt.
    for name, pfad in (("opencode", opencode), ("claude", claude), ("agy", agy), ("pi", pi)):
        if pfad:
            continue
        nr = _gesperrt_grund(name)
        if nr is None:
            missing.append(name)
        else:
            gesperrt.append((name, nr))
    if not (py and os.path.exists(py)):
        missing.append("python")
    gesperrt_satz = ", ".join("gesperrt, Grund #%s: %s" % (nr, name) for name, nr in gesperrt)
    gesperrt_kurz = " · ".join("%s gesperrt (#%s)" % (name, nr) for name, nr in gesperrt)
    gefunden_satz = "opencode=%s | claude=%s | agy=%s | pi=%s | python=%s" % (
        opencode, claude, agy, pi, py)
    if missing:
        detail = "nicht auf PATH: %s" % ", ".join(missing)
        snippet = "opencode=%s claude=%s agy=%s pi=%s" % (
            bool(opencode), bool(claude), bool(agy), bool(pi))
        if gesperrt:
            detail += " | " + gesperrt_satz
            snippet += " | " + gesperrt_kurz
        r.mark("FAIL", detail=detail, snippet=snippet)
    elif gesperrt:
        r.mark("PASS", detail="%s | %s" % (gefunden_satz, gesperrt_satz),
               snippet=gesperrt_kurz)
    else:
        r.mark("PASS", detail=gefunden_satz,
               snippet="opencode+claude+agy+pi+python gefunden")
    results.append(r)

    # D2-D4: --help jedes Adapter-Teils muss Exit 0 liefern.
    help_specs = [
        ("D2", "cli_adapter.py --help", [sys.executable, str(_CLI_ADAPTER), "--help"]),
        ("D3", "gegencheck.py --help", [sys.executable, str(_GEGENCHECK), "--help"]),
        ("D4", "build.py --help", [sys.executable, str(_BUILD), "--help"]),
    ]
    for step_id, title, argv in help_specs:
        r = StepResult(step_id, title)
        try:
            rc, out, err, dur = _run(argv, args.timeout)
            snippet = (out or err)
            if rc == 0:
                r.mark("PASS", exit_code=rc, duration_s=dur, snippet=snippet)
            else:
                r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=(err or out),
                       detail="--help lieferte Exit %s statt 0" % rc)
        except Exception as exc:
            r.mark("FAIL", detail="Aufruf-Fehler: %s" % exc)
        results.append(r)

    # D5: Modellnamen-/argv-Form plausibel (KEINE Modell-Aufrufe). Wir spiegeln nur,
    # dass die argv-Form, die der Live-Lauf bauen wuerde, wohlgeformt ist.
    r = StepResult("D5", "argv-/Modell-Form plausibel (kein Modell-Call)")
    try:
        probe = [
            ("cli_adapter run/opencode",
             [sys.executable, str(_CLI_ADAPTER), "run", "--cli", "opencode",
              "--model", args.opencode_model, "--prompt-file", "<F>"]),
            ("cli_adapter run/claude",
             [sys.executable, str(_CLI_ADAPTER), "run", "--cli", "claude",
               "--model", args.claude_model, "--prompt-file", "<F>"]),
            ("cli_adapter run/agy",
             [sys.executable, str(_CLI_ADAPTER), "run", "--cli", "agy",
              "--model", args.agy_model, "--prompt-file", "<F>"]),
            ("cli_adapter run/pi",
             [sys.executable, str(_CLI_ADAPTER), "run", "--cli", "pi",
              "--model", args.pi_model, "--prompt-file", "<F>"]),
            ("gegencheck/pi",
             [sys.executable, str(_GEGENCHECK), "--native", "claude",
              "--pruefer-override", "0=pi:" + args.pi_model, "--pruef-art", "smoke",
              "--prompt-file", "<F>"]),
            ("build/opencode",
             [sys.executable, str(_BUILD), "--cli", "opencode",
              "--model", args.opencode_model, "--task-file", "<F>", "--out-dir", "<D>"]),
            ("gegencheck/native",
             [sys.executable, str(_GEGENCHECK), "--native", args.native,
              "--prompt-file", "<F>"]),
        ]
        bad = []
        for label, argv in probe:
            # Wohlgeformt = alle Bestandteile nicht-leer, Modell-Token gesetzt.
            if any(tok == "" or tok is None for tok in argv):
                bad.append(label)
        # gegencheck --native muss ein bekanntes Praefix haben.
        nat = args.native.strip().lower()
        native_ok = nat == "claude" or nat.startswith("opencode:") or nat.startswith("agy:gemini")
        if not native_ok:
            bad.append("native=%r unbekannt" % args.native)
        if bad:
            r.mark("FAIL", detail="unplausibel: %s" % "; ".join(bad))
        else:
            r.mark("PASS",
                   detail="opencode=%s claude=%s agy=%s zweit=%s native=%s"
                   % (args.opencode_model, args.claude_model, args.agy_model,
                      args.zweit_model, args.native),
                   snippet="7 argv-Formen wohlgeformt")
    except Exception as exc:
        r.mark("FAIL", detail="Plausi-Fehler: %s" % exc)
    results.append(r)

    results.append(_step_bau_verweis())
    return results


# --------------------------------------------------------------------------- #
# Live-Schritte (bezahlte Modell-Aufrufe).
# --------------------------------------------------------------------------- #
def _step_bau_verweis():
    """D6: echter build.main -> run_adapter, nur Prozessgrenze gemockt.

    Kein F2-Neubau, kein Live-/Gütebeleg. Das Papier wird vom simulierten Bauer
    nachgelesen; build liefert weiter nur die vorhandene kurze Pfadquittung.

    #3839 (Fehler 2 des Praxis-Laufs nach #3483): der Start-Einlass wird fuer die
    Dauer dieses in-process-Aufrufs durch eine Attrappe ersetzt. D6 ist eine
    Prozessgrenzen-Attrappe OHNE Modellstart; der Einlass schuetzt die Rechenlast
    echter Modell-Starts, hier gibt es nichts zu schuetzen. Ohne den Patch wartete
    `build.cmd_build` ab 80 % CPU ohne Frist im Einlass, waehrend stdout/stderr in
    `StringIO` umgeleitet sind — keine Lebenszeichen, `praxis_lauf.fuehre_schritt`
    brach nach `STILLE_MAX = 900 s` ab. KEIN `KS_START_KOORDINATION=aus`: der ist
    laut Modul-Vertrag Hans' Notausgang und wuerde `grund="aus"` in die echten
    Zaehler schreiben. Geprueft wird der Einlass real von `gegencheck`/`cli_pong`
    im Praxis-Lauf und von `tests/test_startkoordination*.py`.
    """
    import adapter_puls
    import build
    import model_registry
    r = StepResult("D6", "Bau-Verweis/Quittung (gemockte Prozessgrenze)")
    t0 = time.time()
    try:
        with tempfile.TemporaryDirectory(prefix="ks_smoke_verweis_") as tmp:
            basis = Path(tmp)
            papier = _write_prompt(basis, "papier.md", "KS-SMOKE-FACHPAPIER\n")
            task = _write_prompt(basis, "auftrag.md", "Lies das bezeichnete Papier: %s\n" % papier)
            aufrufe = []

            def kind(argv, puls_datei, **kwargs):
                aufrufe.append(list(argv))
                prompt = Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
                assert str(papier) in prompt and "KS-SMOKE-FACHPAPIER" not in prompt
                assert papier.read_text(encoding="utf-8") == "KS-SMOKE-FACHPAPIER\n"
                assert "--erlaube-datei-schreiben" in argv
                raw = '<<<KS_BUILD_BEGIN>>>{"files":[{"path":"result.txt"}]}<<<KS_BUILD_END>>>'
                return 0, json.dumps({"raw_output": raw, "meta": {"returncode": 0,
                    "run_status": "ok", "abbruch_grund": None}}), ""

            out, err = io.StringIO(), io.StringIO()
            with patch.object(adapter_puls, "warte_beobachtet", kind), \
                    patch.object(model_registry, "pruefe_modellname", return_value=(True, "offline fixture")), \
                    patch.object(build.startkoordination, "einlass",
                                 lambda *a, **k: contextlib.nullcontext()), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = build.main(["--cli", "opencode", "--model", "openai/gpt-6.1-sol",
                    "--task-file", str(task), "--out-dir", tmp,
                    "--workspace-root", tmp, "--control-root", tmp])
            assert code == 0 and len(aufrufe) == 1, err.getvalue()
            report = json.loads(out.getvalue())
            assert report["gemeldet"] == [{"path": "result.txt"}]
            assert not (basis / "result.txt").exists(), "Adapter darf Bauerdatei nicht herstellen"
        return r.mark("PASS", exit_code=code, duration_s=time.time() - t0,
                      detail="Auftrag+Papierverweis und vorhandene Quittung unverändert; kein Modellstart",
                      snippet="Referenz gelesen, kurze Pfadquittung; Boundary-Mock, kein Livebeleg")
    except (OSError, ValueError, AssertionError) as exc:
        return r.mark("FAIL", duration_s=time.time() - t0, detail=str(exc))


def _write_prompt(tmpdir, name, text):
    p = Path(tmpdir) / name
    p.write_text(text, encoding="utf-8")
    return p


def _step_cli_run(step_id, title, cli, model, prompt_file, timeout):
    """cli_adapter run: PASS wenn Exit 0 + stdout valides JSON + raw_output nicht leer."""
    r = StepResult(step_id, title)
    argv = [sys.executable, str(_CLI_ADAPTER), "run", "--cli", cli,
            "--model", model, "--prompt-file", str(prompt_file),
            "--timeout", str(timeout),
            # S1c (SYS-SICHTBARKEIT-01): DER FUENFTE AUFRUFER. Bis hierhin
            # reichte adapter_smoke.py weder Kennung noch Anlass durch — seine
            # echten Modell-Laeufe standen im Konto auf `unbekannt/unbekannt`.
            # Gefunden bei der Grundlegung zu S1c, gleicher Fehlertyp wie M1
            # bei S1a-2. DIES ist die einzige Stelle, die wirklich startet
            # (dreimal gerufen: :357/:362/:388); die argv-Formen im Schritt D5
            # sind Plausibilitaets-Proben und gehen nie an subprocess.
            "--anlass", "smoke",
            # W1c-E1 (#1502): Rollen-Etikett, nur Mitschrift.
            "--lauf-rolle", "smoke"]
    from modellkarte import ausnahme_argumente
    argv += ausnahme_argumente("smoke", cli, model, "Adapter-Smoke: Startfaehigkeit messen")
    try:
        rc, out, err, dur = _run(argv, timeout + 30)
    except subprocess.TimeoutExpired:
        return r.mark("FAIL", detail="Timeout (>%ss)" % (timeout + 30))
    except Exception as exc:
        return r.mark("FAIL", detail="Aufruf-Fehler: %s" % exc)
    if rc != 0:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=(err or out),
                      detail="Adapter-Exit %s (0 erwartet)" % rc)
    try:
        env = json.loads(out)
    except ValueError as exc:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="stdout kein valides JSON: %s" % exc)
    if not isinstance(env, dict):
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="JSON kein Objekt (erhielt %s)" % type(env).__name__)
    # cli_adapter.py gibt Exit 0 auch aus, wenn der INNERE CLI-Lauf fehlschlug —
    # der wahre innere Status steht in meta.returncode. Vor raw_output pruefen.
    meta = env.get("meta", {})
    if not isinstance(meta, dict) or meta.get("returncode") != 0:
        inner = meta.get("returncode") if isinstance(meta, dict) else "(meta kein dict)"
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="innerer CLI-returncode=%s (0 erwartet)" % inner)
    raw = env.get("raw_output", "")
    if not raw or not str(raw).strip():
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="raw_output leer")
    return r.mark("PASS", exit_code=rc, duration_s=dur, snippet=str(raw),
                  detail="JSON ok, raw_output=%d Zeichen" % len(str(raw)))


def _step_build(step_id, title, cli, model, tmpdir, timeout, keep):
    """build: PASS wenn die Quittung ('gemeldet') genau smoke_out.txt nennt UND
    die Datei real im Zielordner liegt (das Modell hat sie selbst geschrieben;
    build.py schreibt nichts mehr). Der Selbsttest darf strenger pruefen als
    build.py — er hat den Ordner."""
    r = StepResult(step_id, title)
    task_file = _write_prompt(tmpdir, "%s_task.txt" % step_id, BUILD_TASK)
    out_dir = Path(tmpdir) / ("%s_out" % step_id)
    out_dir.mkdir(exist_ok=True)
    argv = [sys.executable, str(_BUILD), "--cli", cli, "--model", model,
            "--task-file", str(task_file), "--out-dir", str(out_dir),
            "--timeout", str(timeout)]
    try:
        rc, out, err, dur = _run(argv, timeout + 30)
    except subprocess.TimeoutExpired:
        return r.mark("FAIL", detail="Timeout (>%ss)" % (timeout + 30))
    except Exception as exc:
        return r.mark("FAIL", detail="Aufruf-Fehler: %s" % exc)
    if rc != 0:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=(err or out),
                      detail="build-Exit %s (0 erwartet)" % rc)
    # Quittung aus stdout-JSON holen (SYS-BUILD-ENVELOPE-01: Schluessel 'gemeldet').
    try:
        report = json.loads(out)
    except ValueError as exc:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="stdout kein valides JSON: %s" % exc)
    gemeldet = report.get("gemeldet") if isinstance(report, dict) else None
    if not isinstance(gemeldet, list):
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="Report hat keine 'gemeldet'-Liste")
    pfade = [e.get("path") for e in gemeldet if isinstance(e, dict)]
    if pfade != ["smoke_out.txt"]:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="Quittung != ['smoke_out.txt']: %r" % pfade)
    # Strenger als build.py (erlaubt): die Datei muss real da liegen — das Modell
    # hat sie selbst geschrieben, build.py schreibt nichts mehr.
    produced = out_dir / "smoke_out.txt"
    if not produced.is_file():
        listing = ", ".join(p.name for p in out_dir.iterdir()) or "(leer)"
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="Quittung nennt smoke_out.txt, aber Datei fehlt; "
                             "out-dir: %s" % listing)
    try:
        content = produced.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return r.mark("FAIL", exit_code=rc, duration_s=dur,
                      detail="Datei nicht lesbar: %s" % exc)
    if content.strip() != "KS-SMOKE-OK":
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=content,
                      detail="Inhalt != 'KS-SMOKE-OK' (erhielt: %r)" % content[:60])
    return r.mark("PASS", exit_code=rc, duration_s=dur, snippet=content,
                  detail="Quittung nennt smoke_out.txt + Datei liegt da mit KS-SMOKE-OK")


def _step_build_claude(step_id, title, cli, model, tmpdir, timeout):
    """build mit dem claude-Zweig als ECHTER Schreib-Erfolgs-Smoke (SYS-CLAUDE-
    SCHREIB-01, 2026-08-20: claude ist schreibfaehig). Beweist end-to-end, dass
    claude wirklich eine Datei auf die Platte schreibt — der einzige Ort, an dem
    ein Rueckfall der Schreib-Faehigkeit auffiele (jemand kippt
    --erlaube-datei-schreiben / der Adapter setzt --allowedTools nicht mehr); die
    Unit-Tests mocken den Adapter und sehen das NICHT.

    PASS nur wenn: rc == 0 UND im out_dir liegt real >=1 Datei (Verzeichnis-Scan
    auf der Platte — NICHT nur der Exit-Code, NICHT der von build.py gemeldete
    Pfad; der Envelope-Vertrag sagt: Exit 0 ist Selbstauskunft, keine Messung).
    Zwei unterscheidbare FAIL-Bilder: (a) rc != 0 (Bau fehlgeschlagen) und
    (b) rc == 0 aber out_dir leer (genau der Schreib-Rueckfall)."""
    r = StepResult(step_id, title)
    task_file = _write_prompt(tmpdir, "%s_task.txt" % step_id, BUILD_TASK)
    out_dir = Path(tmpdir) / ("%s_out" % step_id)
    out_dir.mkdir(exist_ok=True)
    argv = [sys.executable, str(_BUILD), "--cli", cli, "--model", model,
            "--task-file", str(task_file), "--out-dir", str(out_dir),
            "--timeout", str(timeout)]
    try:
        rc, out, err, dur = _run(argv, timeout + 30)
    except subprocess.TimeoutExpired:
        return r.mark("FAIL", detail="Timeout (>%ss)" % (timeout + 30))
    except Exception as exc:
        return r.mark("FAIL", detail="Aufruf-Fehler: %s" % exc)
    # (a) Bau selbst fehlgeschlagen — Exit-Code + stderr-Auszug nennen.
    if rc != 0:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=(err or out),
                      detail="Bau fehlgeschlagen: build-Exit %s (0 erwartet); stderr: %s"
                             % (rc, (err or "").strip()[:120]))
    # Verzeichnis-Scan auf der Platte: was hat das Modell WIRKLICH geschrieben?
    # Der von build.py gemeldete Pfad wird bewusst NICHT geglaubt.
    produced = [p for p in out_dir.rglob("*") if p.is_file()]
    # (b) Exit 0, aber nichts auf der Platte = Schreib-Recht gebrochen.
    if not produced:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=(out or err),
                      detail="Exit 0, aber keine Datei geschrieben — Schreib-Recht "
                             "gebrochen? (--erlaube-datei-schreiben/--allowedTools "
                             "gekippt); out-dir leer")
    namen = ", ".join(p.name for p in produced)
    return r.mark("PASS", exit_code=rc, duration_s=dur, snippet=namen,
                  detail="claude hat real %d Datei(en) geschrieben: %s" % (len(produced), namen))


def _step_gegencheck(step_id, title, native, tmpdir, timeout, pi_model=None):
    """gegencheck: PASS wenn Exit 0 + zwei Pruefer-Befunde im JSON."""
    r = StepResult(step_id, title)
    prompt_file = _write_prompt(tmpdir, "%s_review.txt" % step_id, GEGENCHECK_PROMPT)
    argv = [sys.executable, str(_GEGENCHECK), "--native", native,
            "--prompt-file", str(prompt_file), "--pruef-art", "smoke",
            "--timeout", str(timeout)]
    if pi_model is not None:
        argv += ["--pruefer-override", "0=pi:" + pi_model]
    try:
        rc, out, err, dur = _run(argv, timeout + 60)
    except subprocess.TimeoutExpired:
        return r.mark("FAIL", detail="Timeout (>%ss)" % (timeout + 60))
    except Exception as exc:
        return r.mark("FAIL", detail="Aufruf-Fehler: %s" % exc)
    # gegencheck: Exit 0 = beide Adapter-Laeufe durchliefen; != 0 = Lauf-Fehler.
    if rc != 0:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=(err or out),
                      detail="gegencheck-Exit %s (0 erwartet)" % rc)
    try:
        report = json.loads(out)
    except ValueError as exc:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="stdout kein valides JSON: %s" % exc)
    if not isinstance(report, dict):
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="JSON kein Objekt (erhielt %s)" % type(report).__name__)
    findings = report.get("findings", [])
    if not isinstance(findings, list):
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="findings keine Liste (erhielt %s)" % type(findings).__name__)
    if len(findings) != 2:
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="erwartet 2 Pruefer-Befunde, erhalten %d" % len(findings))
    # Jeder Pruefer muss echt gelaufen sein: adapter_exit == 0 UND innerer
    # returncode == 0. KEIN verdict-Zwang — verdict=None (UNPARSBAR) bleibt erlaubt;
    # S5 beweist nur, dass zwei fremde Pruefer-CLIs echt liefen, nicht ihr Urteil.
    for i, f in enumerate(findings):
        if not isinstance(f, dict):
            return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                          detail="Befund %d kein Objekt (erhielt %s)" % (i + 1, type(f).__name__))
        ae = f.get("adapter_exit")
        irc = f.get("returncode")
        if ae != 0 or irc != 0:
            return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                          detail="Pruefer %s: adapter_exit=%s returncode=%s (beide 0 erwartet)"
                          % (f.get("model"), ae, irc))
    if pi_model is not None and not any(
            f.get("cli") == "pi" and f.get("model") == pi_model for f in findings):
        return r.mark("FAIL", exit_code=rc, duration_s=dur, snippet=out,
                      detail="Pi-Pruefer fehlt im echten Gegencheck-Befund")
    verdicts = " / ".join("%s:%s" % (f.get("model"), f.get("verdict") or "?") for f in findings)
    return r.mark("PASS", exit_code=rc, duration_s=dur, snippet=verdicts,
                  detail="2 Pruefer echt gelaufen (exit+rc=0): %s" % verdicts)


def run_live(args):
    results = []
    # SYS-BUILD-ENVELOPE-01: Pruefordner INNERHALB des Worktrees (nicht im
    # Windows-Temp) — das schreibende Modell muss den Projektordner sehen.
    # Unversioniert ueber .gitignore-Muster /ks_adapter_smoke_*/.
    tmpdir = tempfile.mkdtemp(prefix="ks_adapter_smoke_", dir=str(_REPO_ROOT))
    try:
        pong = _write_prompt(tmpdir, "pong_prompt.txt", PONG_PROMPT)

        # S1: cli_adapter run via opencode (Default-Modell).
        results.append(_step_cli_run(
            "S1", "cli_adapter run / opencode (%s)" % args.opencode_model,
            "opencode", args.opencode_model, pong, args.timeout))

        # S2: cli_adapter run via claude (claude-haiku-5-5).
        results.append(_step_cli_run(
            "S2", "cli_adapter run / claude (%s)" % args.claude_model,
            "claude", args.claude_model, pong, args.timeout))

        # S3: cli_adapter run via agy (Gemini ueber Antigravity).
        results.append(_step_cli_run(
            "S3", "cli_adapter run / agy (%s)" % args.agy_model,
            "agy", args.agy_model, pong, args.timeout))

        # S4: build via opencode.
        results.append(_step_build(
            "S4", "build / opencode (%s)" % args.opencode_model,
            "opencode", args.opencode_model, tmpdir, args.timeout, args.keep))

        # S5: build/claude — nur mit --full (teurer Zusatz).
        # SYS-CLAUDE-SCHREIB-01 (2026-08-20): claude ist schreibfaehig. S5 ist
        # der ECHTE Claude-Bau-Erfolgs-Smoke — er beweist, dass claude
        # end-to-end wirklich eine Datei auf die Platte schreibt. Das ist der
        # einzige Ort, an dem ein Rueckfall der Schreib-Faehigkeit auffiele; die
        # Unit-Tests mocken den Adapter und sehen das NICHT.
        if args.full:
            results.append(_step_build_claude(
                "S5", "build / claude (%s)" % args.claude_model,
                "claude", args.claude_model, tmpdir, args.timeout))
        else:
            results.append(StepResult("S5", "build / claude (--full)"))  # bleibt SKIP

        # S6: gegencheck — laeuft AUCH im Default, damit der dritte Adapter-Teil
        # (gegencheck.py) in jedem Standardlauf mindestens einmal echt geprueft wird
        # (kein teilgruener Lauf mehr; Blocker #1).
        results.append(_step_gegencheck(
            "S6", "gegencheck / native %s" % args.native,
            args.native, tmpdir, args.timeout))

        # S7: zweit-Konto (DeepSeek) — nur mit --full (teurer Zusatz).
        if args.full:
            results.append(_step_cli_run(
                "S7", "cli_adapter run / opencode zweit (%s)" % args.zweit_model,
                "opencode", args.zweit_model, pong, args.timeout))
        else:
            results.append(StepResult("S7", "cli_adapter run / zweit-Konto (--full)"))  # bleibt SKIP
        results.append(_step_cli_run(
            "S8", "cli_adapter run / pi (%s)" % args.pi_model,
            "pi", args.pi_model, pong, args.timeout))
        results.append(_step_gegencheck(
            "S9", "gegencheck / Pi-Pruefer (%s)" % args.pi_model,
            "claude", tmpdir, args.timeout, pi_model=args.pi_model))
    finally:
        # bewusst offen (low): rmtree ignore_errors verschluckt Aufraeum-Fehler
        # (Datei-Lock/Handle) still — keine Meldung. Spaeter, nicht in diesem Fix.
        if not args.keep:
            shutil.rmtree(tmpdir, ignore_errors=True)
        else:
            sys.stderr.write("[--keep] Temp behalten: %s\n" % tmpdir)
    return results


# --------------------------------------------------------------------------- #
# Ausgabe.
# --------------------------------------------------------------------------- #
def print_table(results, mode):
    sys.stdout.write("\n=== adapter_smoke (%s) ===\n" % mode)
    header = "%-4s %-6s %-6s %-8s  %-46s %s" % (
        "ID", "STATUS", "EXIT", "DAUER", "SCHRITT", "SNIPPET")
    sys.stdout.write(header + "\n")
    sys.stdout.write("-" * len(header) + "\n")
    for r in results:
        exit_s = "-" if r.exit_code is None else str(r.exit_code)
        dur_s = "-" if r.status == "SKIP" else "%.2fs" % r.duration_s
        line = "%-4s %-6s %-6s %-8s  %-46s %s" % (
            r.step_id, r.status, exit_s, dur_s, r.title[:46], r.snippet)
        sys.stdout.write(line + "\n")
        if r.detail and r.status != "PASS":
            sys.stdout.write("       -> %s\n" % r.detail)
    n_pass = sum(1 for r in results if r.status == "PASS")
    n_fail = sum(1 for r in results if r.status == "FAIL")
    n_skip = sum(1 for r in results if r.status == "SKIP")
    n_na = sum(1 for r in results if r.status == "N/A")
    sys.stdout.write("-" * len(header) + "\n")
    sys.stdout.write("PASS=%d  FAIL=%d  SKIP=%d  N/A=%d\n" % (n_pass, n_fail, n_skip, n_na))
    return n_fail


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="adapter_smoke — wiederholbarer Live-Smoke der drei Adapter-Teile.")
    parser.add_argument("--dry", action="store_true",
                        help="KOSTENLOS: nur Binaries + --help + argv-Plausibilitaet (keine Modell-Calls).")
    parser.add_argument("--full", action="store_true",
                        help="zusaetzliche teure Schritte S4-S6.")
    parser.add_argument("--opencode-model", default=DEFAULT_OPENCODE_MODEL,
                        help="opencode-Default-Modell (Default %s)." % DEFAULT_OPENCODE_MODEL)
    parser.add_argument("--claude-model", default=DEFAULT_CLAUDE_MODEL,
                        help="claude-Default-Modell (Default %s)." % DEFAULT_CLAUDE_MODEL)
    parser.add_argument("--agy-model", default=DEFAULT_AGY_MODEL,
                        help="agy-Default-Modell (Default %s)." % DEFAULT_AGY_MODEL)
    parser.add_argument("--pi-model", default=DEFAULT_PI_MODEL,
                        help="Pi-Modell fuer S8/S9 (Default %s)." % DEFAULT_PI_MODEL)
    parser.add_argument("--zweit-model", default=DEFAULT_ZWEIT_MODEL,
                        help="Zweit-Konto-Modell fuer S7 (Default %s)." % DEFAULT_ZWEIT_MODEL)
    parser.add_argument("--native", default=DEFAULT_NATIVE,
                        help="gegencheck --native (Default %s)." % DEFAULT_NATIVE)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT,
                        help="Timeout je Modell-Aufruf in s (Default %d)." % DEFAULT_TIMEOUT)
    parser.add_argument("--keep", action="store_true",
                        help="Temp-Dateien/out-dir behalten (nicht aufraeumen).")
    args = parser.parse_args(argv)

    if args.dry:
        results = run_dry(args)
        n_fail = print_table(results, "DRY — keine Modell-Calls")
    else:
        mode = "FULL — S1-S9 (bezahlt)" if args.full else "STANDARD — S1-S4+S6+S8+S9 (bezahlt)"
        results = run_live(args)
        n_fail = print_table(results, mode)

    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
