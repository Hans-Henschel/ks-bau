#!/usr/bin/env python3
"""
Kalter Stern — Integrity-Check
Prüft die Konsistenz der Bau-System-Teile (Python-Module, Pyflakes, Aufruf-
Signaturen, Schleifen-Fallen, Deny-Policy, Bench-Kette). Die Owner-Drift-Pruefung
entfiel mit #1004 (owner_drift_check.py geloescht).
Kein Foto-Vergleich mehr (W-INTEGRITY-WEGB-1): den Schrumpf-Schutz trägt der
Pull-Request (Job `ks-gate`, scripts/schrumpf_pruefung.py).

Nutzung:
  python3 integrity_check.py --check      # Vollprüfung (einziger Aufruf)

Exit-Codes:
  0 = Alles OK (oder nur WARN)
  1 = Mindestens ein FAIL
  2 = Skript-Fehler oder falscher Aufruf (z. B. das entfallene --baseline/--full)
  3 = Mindestens ein AUSFALL, aber kein FAIL (meldet, haelt im CI-Kleber nicht an)

Ausgabe:
  🟢 OK     — kein Problem
  🟡 WARN   — Auffälligkeit, aber nicht kritisch
  🔴 FAIL   — Integritätsverletzung, muss behoben werden
  AUSFALL   - Pruefung nicht gelaufen, kein Fund und kein OK
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import inspect
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))

# scripts/ in den Suchpfad (Bench-Kette und weitere Pruefungen laden von dort).
sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))

from ci_meldung import ausfall_warnung  # noqa: E402

# W-SBL-Ledger-1 Graft-Delta 1 (aus P3, Panel-Sieger P1, Hans-Go 2026-07-24):
# unabhaengiger zweiter Waechter der Live-Bench-Ledger-Hash-Kette, zusaetzlich
# zum Merge-Zeit-Gate in scripts/welle_merge.py -- faengt Brueche, die
# AUSSERHALB eines Merges entstehen (z.B. Hand-Edit).
try:
    import bench_live_replay_validator as _blrv  # noqa: E402
except Exception:  # optionale Validator-Importgrenze; Ausfall wird bei vorhandenem Ledger gemeldet
    _blrv = None


# ---------------------------------------------------------------------------
#  Konfiguration — welche Dateien geprüft werden
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

# Python-Module (nur Root, keine Unterordner)
PYTHON_GLOB = "*.py"


# ---------------------------------------------------------------------------
#  Result-Struktur
# ---------------------------------------------------------------------------

@dataclass
class Issue:
    level: str  # "OK", "WARN", "FAIL", "AUSFALL"
    category: str
    path: str
    message: str


@dataclass
class CategoryResult:
    name: str
    ok_count: int = 0
    warn_count: int = 0
    fail_count: int = 0
    issues: list[Issue] = field(default_factory=list)
    ausfall_count: int = 0

    @property
    def status(self) -> str:
        if self.fail_count > 0:
            return "🔴 FAIL"
        if self.ausfall_count > 0:
            return "AUSFALL"
        if self.warn_count > 0:
            return "🟡 WARN"
        return "🟢 OK"


# ---------------------------------------------------------------------------
#  Helper
# ---------------------------------------------------------------------------

def read_text_safe(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


# ---------------------------------------------------------------------------
#  Check 3: Python-Module
# ---------------------------------------------------------------------------

def check_python() -> CategoryResult:
    cr = CategoryResult(name="Python-Module")
    for path in sorted(BASE_DIR.glob(PYTHON_GLOB)):
        if path.name == "integrity_check.py":
            cr.ok_count += 1
            continue
        text = read_text_safe(path)
        if not text:
            cr.fail_count += 1
            cr.issues.append(Issue("FAIL", "python", path.relative_to(BASE_DIR).as_posix(),
                                   "Datei leer oder nicht lesbar"))
            continue
        try:
            ast.parse(text, filename=path.name)
            cr.ok_count += 1
        except SyntaxError as e:
            cr.fail_count += 1
            cr.issues.append(Issue("FAIL", "python", path.relative_to(BASE_DIR).as_posix(),
                                   f"SyntaxError Zeile {e.lineno}: {e.msg}"))
    return cr


# ---------------------------------------------------------------------------
#  Check 4b: Deny-Policy-Sync (W-NEU-PERM-PROJ, SYS-NEUTRAL-01)
# ---------------------------------------------------------------------------

def check_deny_policy_sync() -> CategoryResult:
    """.claude/settings.json + opencode.json muessen aus scripts/hooks/deny_policy.json
    generiert sein (scripts/generate_deny_policy.py). Faellt dieser Check aus, ist
    einer der beiden von Hand editiert worden -- der Hand-Spiegel-Fehler, den
    W-NEU-PERM-PROJ beheben sollte, waere sonst lautlos zurueck."""
    cr = CategoryResult(name="Deny-Policy-Sync")
    generator = BASE_DIR / "scripts" / "generate_deny_policy.py"
    if not generator.exists():
        # FAIL statt WARN (Codex-Gegencheck W-NEU-PERM-PROJ): ein fehlender Generator
        # entfernt den gesamten Sync-Waechter -- das ist kein bloss auffaelliger Zustand.
        cr.fail_count += 1
        cr.issues.append(Issue("FAIL", "deny_policy", "scripts/generate_deny_policy.py",
                               "Generator fehlt — Deny-Policy-Sync kann nicht geprüft werden"))
        return cr
    try:
        result = subprocess.run(
            [sys.executable, str(generator)],
            cwd=str(BASE_DIR), capture_output=True, text=True, timeout=30,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        # Codex-Gegencheck W-NEU-PERM-PROJ: Timeout/Start-Fehler duerfen nicht den
        # gesamten integrity_check.py crashen, sondern muessen als FAIL sichtbar werden.
        cr.fail_count += 1
        cr.issues.append(Issue("FAIL", "deny_policy", ".claude/settings.json + opencode.json",
                               f"Generator-Aufruf fehlgeschlagen: {e}"))
        return cr
    if result.returncode == 0:
        cr.ok_count += 1
    else:
        cr.fail_count += 1
        detail = (result.stderr or result.stdout or "unbekannter Fehler").strip()[:400]
        cr.issues.append(Issue("FAIL", "deny_policy", ".claude/settings.json + opencode.json",
                               f"Drift gegen deny_policy.json: {detail}"))
    return cr


# ---------------------------------------------------------------------------
#  Check 8: Pyflakes (undefined name Detection)
# ---------------------------------------------------------------------------

def check_pyflakes() -> CategoryResult:
    """Pyflakes-Scan auf alle .py-Dateien im Hauptverzeichnis (nicht rekursiv in Unterordner).

    Sucht nach `undefined name`-Fehlern die dynamische Name-Bugs aufdecken.
    Andere Warnungen wie `imported but unused` sind 🟡, nicht blockierend.
    """
    cr = CategoryResult(name="Pyflakes (undefined name)")

    # Sammle alle .py-Dateien im Hauptverzeichnis (NICHT rekursiv in Unterordner)
    py_files = [str(p) for p in sorted(BASE_DIR.glob(PYTHON_GLOB))]

    if not py_files:
        cr.ok_count += 1
        return cr

    # Nicht gelaufen ist AUSFALL, weder ein Fund noch eine saubere Namens-Pruefung.
    installation = f"{sys.executable} -m pip install -r requirements-adapter.txt"
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pyflakes"] + py_files,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            cwd=BASE_DIR,
            timeout=30,
            # Ohne Import aus scripts/: dieses Programm laeuft auch als erstes auf fremden Rechnern.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0,
        )
    except (OSError, subprocess.TimeoutExpired) as fehler:
        cr.ausfall_count += 1
        cr.issues.append(Issue("AUSFALL", "pyflakes", "*",
                               f"Pyflakes nicht gelaufen: {fehler}; Installation: {installation}"))
        stdout = fehler.stdout if isinstance(fehler, subprocess.TimeoutExpired) else None
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", errors="replace")
        ausgabe = stdout if stdout is not None else ""
    else:
        ausgabe = result.stdout + result.stderr
        if (result.returncode not in (0, 1)
                or "No module named" in result.stderr
                or "Traceback (most recent call last):" in result.stderr
                or (result.returncode != 0 and not ausgabe.strip())):
            cr.ausfall_count += 1
            grund = ausgabe.strip() if ausgabe.strip() else "ohne Ausgabe"
            cr.issues.append(Issue("AUSFALL", "pyflakes", "*",
                                   f"Pyflakes nicht gelaufen (Exit {result.returncode}): "
                                   f"{grund}; Installation: {installation}"))
            ausgabe = result.stdout

    if cr.ausfall_count:
        # Nach Ausfall nur echte stdout-Funde, niemals Traceback oder stderr werten.
        for line in ausgabe.splitlines():
            match = re.fullmatch(r"(.+):(\d+):(\d+): undefined name '([^']+)'(?: in __all__)?", line)
            if match:
                fname, lineno, _spalte, name = match.groups()
                try:
                    rel_path = Path(fname).relative_to(BASE_DIR).as_posix()
                except ValueError:
                    rel_path = fname
                cr.fail_count += 1
                cr.issues.append(Issue("FAIL", "pyflakes", f"{rel_path}:{lineno}",
                                       f"undefined name '{name}'"))
        return cr

    # Parse Ausgabe
    undefined_count = 0
    other_count = 0

    for line in ausgabe.splitlines():
        if not line.strip():
            continue

        # Format: "path/to/file.py:123: undefined name 'xxx'"
        if "undefined name" in line:
            undefined_count += 1
            # Versuche Datei:Zeile zu extrahieren
            match = re.match(r"([^:]+):(\d+):.+undefined name '([^']+)'", line)
            if match:
                fname = match.group(1)
                lineno = match.group(2)
                name = match.group(3)
                # Zeige relative Pfad
                try:
                    rel_path = Path(fname).relative_to(BASE_DIR).as_posix()
                except ValueError:
                    rel_path = fname
                cr.fail_count += 1
                cr.issues.append(Issue("FAIL", "pyflakes", f"{rel_path}:{lineno}",
                                       f"undefined name '{name}'"))
            else:
                cr.fail_count += 1
                cr.issues.append(Issue("FAIL", "pyflakes", "*", line))
        else:
            # Andere Warnungen (imported but unused, etc.) → WARN
            other_count += 1
            # Kürzere Ausgabe für andere Warnungen
            match = re.match(r"([^:]+):", line)
            if match:
                fname = match.group(1)
                try:
                    rel_path = Path(fname).relative_to(BASE_DIR).as_posix()
                except ValueError:
                    rel_path = fname
                cr.warn_count += 1
                # Nur kompakte Ausgabe, nicht jede Zeile einzeln
                cr.issues.append(Issue("WARN", "pyflakes", rel_path,
                                       line[len(match.group(0)):].strip()))

    # Wenn keine undefined-name Fehler und keine anderen Warnungen → OK
    if undefined_count == 0 and other_count == 0 and cr.ausfall_count == 0:
        cr.ok_count += 1

    return cr


# ---------------------------------------------------------------------------
#  Check 9: Kwargs-Signatur-Validierung (AST-basiert)
# ---------------------------------------------------------------------------

def _iter_python_files() -> list[Path]:
    """Alle .py-Dateien im Root (nicht rekursiv, keine Unterordner)."""
    return sorted(BASE_DIR.glob(PYTHON_GLOB))


def _try_resolve_function(node: ast.expr, module_globals: dict) -> callable | None:
    """Versuche eine AST-Expression auf eine Funktion aufzulösen.

    Unterstützt:
    - ast.Name (direkte Funktionsnamen wie 'reasoning_sync')
    - ast.Attribute (modul.funktion wie 'gemini.reasoning_sync')

    Gibt None zurück wenn Auflösung nicht möglich.
    """
    try:
        if isinstance(node, ast.Name):
            # Direkte Referenz: 'func_name'
            obj = module_globals.get(node.id)
            return obj if callable(obj) else None
        elif isinstance(node, ast.Attribute):
            # Attribut-Zugriff: 'module.func'
            # Einfacher Fall: module ist Name
            if isinstance(node.value, ast.Name):
                module_name = node.value.id
                attr_name = node.attr
                # Versuche Module zu importieren
                try:
                    mod = sys.modules.get(module_name)
                    if mod is None:
                        mod = importlib.import_module(module_name)
                    obj = getattr(mod, attr_name, None)
                    return obj if callable(obj) else None
                except (ImportError, AttributeError):
                    return None
    except Exception:
        pass
    return None


def check_kwargs_signature() -> CategoryResult:
    """AST-Walk über alle .py-Dateien im Root. Für jeden ast.Call:

    1. Versuche Callee-Funktion aufzulösen (Name oder Attribute)
    2. Wenn Funktion aufgelöst: inspect.signature holen
    3. Alle übergebenen Kwargs gegen Signatur prüfen
    4. Wenn Kwarg nicht in Signatur UND Callee akzeptiert kein **kwargs: FAIL

    Konservativ: Skip bei Unsicherheit, kein False Positive.
    """
    cr = CategoryResult(name="Kwargs-Signatur-Check")

    py_files = _iter_python_files()
    if not py_files:
        cr.ok_count += 1
        return cr

    findings = []

    for fpath in py_files:
        text = read_text_safe(fpath)
        if not text:
            continue

        try:
            tree = ast.parse(text, filename=fpath.name)
        except SyntaxError:
            continue

        # Lade Modul-Globals als Basis für Name-Auflösung
        module_globals = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                # Registriere Funktionsnamen im selben Modul
                module_globals[node.name] = True
            elif isinstance(node, ast.ImportFrom):
                # from X import Y → Y wird zu Global
                for alias in node.names:
                    name = alias.asname or alias.name
                    module_globals[name] = True
            elif isinstance(node, ast.Import):
                # import X → X wird zu Global
                for alias in node.names:
                    name = alias.asname or alias.name
                    module_globals[name] = True

        # Alle Call-Nodes durchsuchen
        for call_node in ast.walk(tree):
            if not isinstance(call_node, ast.Call):
                continue

            if not call_node.keywords:
                continue  # Keine Kwargs

            # Versuche Callee aufzulösen
            callee_func = None
            callee_name = "?"

            if isinstance(call_node.func, ast.Name):
                callee_name = call_node.func.id
                callee_func = _try_resolve_function(call_node.func, module_globals)
            elif isinstance(call_node.func, ast.Attribute):
                if isinstance(call_node.func.value, ast.Name):
                    callee_name = f"{call_node.func.value.id}.{call_node.func.attr}"
                    callee_func = _try_resolve_function(call_node.func, module_globals)

            if callee_func is None:
                continue  # Nicht aufgelöst, skip konservativ

            # inspect.signature holen
            try:
                sig = inspect.signature(callee_func)
            except (ValueError, TypeError):
                continue  # Signatur nicht verfügbar, skip

            # Prüfe ob **kwargs in Signatur
            has_var_keyword = any(
                p.kind == inspect.Parameter.VAR_KEYWORD
                for p in sig.parameters.values()
            )

            # Alle übergebenen Kwargs prüfen
            for kw in call_node.keywords:
                if kw.arg is None:
                    # **dict-Spread, nicht prüfbar
                    continue

                kwarg_name = kw.arg
                if kwarg_name not in sig.parameters and not has_var_keyword:
                    # Kwarg nicht in Signatur und keine **kwargs → FAIL
                    lineno = call_node.lineno
                    findings.append((
                        fpath.relative_to(BASE_DIR).as_posix(),
                        lineno,
                        callee_name,
                        kwarg_name
                    ))

    # Berichte Funde
    for fpath_rel, lineno, callee_name, kwarg_name in findings:
        cr.fail_count += 1
        cr.issues.append(Issue(
            "FAIL", "kwargs_signature",
            f"{fpath_rel}:{lineno}",
            f"Aufruf {callee_name}({kwarg_name}=...) — "
            f"Callee-Signatur akzeptiert kein '{kwarg_name}' und hat kein **kwargs"
        ))

    if not findings:
        cr.ok_count += 1

    return cr


# ---------------------------------------------------------------------------
#  Check 10: Late-Binding-Closure in Schleifen (AST-basiert)
# ---------------------------------------------------------------------------

def check_loop_closures() -> CategoryResult:
    """AST-Walk über alle .py-Dateien im Root.

    Für jeden ast.For, ast.AsyncFor, ast.While im Körper:
    - Suche innere Funktionen (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
    - Für jede innere Funktion: scannen ob sie Loop-Variablen aus Closure liest
    - Wenn ja UND Variable nicht als Parameter gefreezt ist: FAIL

    Pattern: `for dim in dimensions: def worker(): use(dim)` → Late-Binding-Bug
    Fix: `def worker(dim=dim): use(dim)` oder `executor.submit(worker, dim)`

    Konservativ: WARN bei Unsicherheit, nur definitiv identifizierbare Late-Bindings → FAIL
    """
    cr = CategoryResult(name="Loop-Closure-Check")

    py_files = _iter_python_files()
    if not py_files:
        cr.ok_count += 1
        return cr

    findings = []

    for fpath in py_files:
        text = read_text_safe(fpath)
        if not text:
            continue

        try:
            tree = ast.parse(text, filename=fpath.name)
        except SyntaxError:
            continue

        # Finde alle ast.For + ast.While und prüfe ihre Bodies
        for loop_node in ast.walk(tree):
            if not isinstance(loop_node, (ast.For, ast.AsyncFor, ast.While)):
                continue

            # Extrahiere Loop-Variablen
            loop_vars: set[str] = set()
            if isinstance(loop_node, (ast.For, ast.AsyncFor)):
                # for target in iter
                if isinstance(loop_node.target, ast.Name):
                    loop_vars.add(loop_node.target.id)
                elif isinstance(loop_node.target, (ast.Tuple, ast.List)):
                    for elt in loop_node.target.elts:
                        if isinstance(elt, ast.Name):
                            loop_vars.add(elt.id)
            # Für ast.While: keine Default-Loop-Vars außer dem, was im Body assigned wird
            # (heuristische Vereinfachung: nur explizite for-Vars)

            # Durchsuche Loop-Body nach inneren Funktionen
            for body_stmt in loop_node.body:
                for node in ast.walk(body_stmt):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        # Innere Funktion gefunden
                        func_name = node.name
                        param_names = {p.arg for p in node.args.args}
                        param_names.update(
                            p.arg for p in node.args.posonlyargs
                        )

                        # Suche Namen die im Body gelesen werden
                        for inner_node in ast.walk(node):
                            if isinstance(inner_node, ast.Name) and isinstance(inner_node.ctx, ast.Load):
                                name = inner_node.id
                                # Ist das eine Loop-Variable?
                                if name in loop_vars and name not in param_names:
                                    # Late-Binding-Closure: Variable wird aus Closure gelesen
                                    findings.append((
                                        fpath.relative_to(BASE_DIR).as_posix(),
                                        node.lineno,
                                        func_name,
                                        name
                                    ))
                                    break  # Eine Zeile pro Funktion reicht
                    elif isinstance(node, ast.Lambda):
                        # Lambda-Funktionen (weniger häufig aber möglich)
                        param_names = {p.arg for p in node.args.args}
                        param_names.update(
                            p.arg for p in node.args.posonlyargs
                        )

                        for inner_node in ast.walk(node.body):
                            if isinstance(inner_node, ast.Name) and isinstance(inner_node.ctx, ast.Load):
                                name = inner_node.id
                                if name in loop_vars and name not in param_names:
                                    findings.append((
                                        fpath.relative_to(BASE_DIR).as_posix(),
                                        node.lineno,
                                        "<lambda>",
                                        name
                                    ))
                                    break

    # Berichte Funde
    for fpath_rel, lineno, func_name, var_name in findings:
        cr.fail_count += 1
        cr.issues.append(Issue(
            "FAIL", "loop_closure",
            f"{fpath_rel}:{lineno}",
            f"Funktion '{func_name}' innerhalb Schleife liest "
            f"Loop-Variable '{var_name}' aus Closure (cell-var-from-loop)"
        ))

    if not findings:
        cr.ok_count += 1

    return cr


# ---------------------------------------------------------------------------
#  Check 12: Bench-Live-Ledger-Hash-Kette (W-SBL-Ledger-1 Graft-Delta 1)
# ---------------------------------------------------------------------------

def check_bench_live_chain() -> CategoryResult:
    """Delta 1 (Panel W-SBL-Ledger-1, aus P3 gegraftet): bench_live_replay_
    validator.py --check wird zusaetzlicher Integrity-Checkpoint (Checkpoint C
    nach Bauphase + Checkpoint D Session-Ende, AGENTS.md "Standard-
    Scripts") -- NUR wenn die Ledger-Datei/das Lager-Verzeichnis auf DIESEM
    Set ueberhaupt existiert (kein Fehlschlag auf Sets, die dieses Ledger nie
    beruehren). Read-only, schreibt nichts.
    Unabhaengiger zweiter Waechter zusaetzlich zu welle_merge.py's Merge-Zeit-
    Gate: faengt Brueche, die AUSSERHALB eines Merges entstehen (z.B. ein
    manueller Hand-Edit an der JSONL-Datei)."""
    cr = CategoryResult(name="Bench-Live-Ledger-Kette")
    live_dir = BASE_DIR / "docs" / "vorhaben" / "bench_data" / "live"
    if not live_dir.is_dir() or not any(live_dir.glob("*.jsonl")):
        cr.ok_count += 1  # kein Ledger auf diesem Set/Stand -- kein Befund noetig
        return cr
    if _blrv is None:
        cr.ausfall_count += 1
        cr.issues.append(Issue("AUSFALL", "bench_live_chain",
                               "scripts/bench_live_replay_validator.py",
                               "Ledger existiert, Validator aber nicht importierbar "
                               "- Kette kann nicht geprueft werden"))
        return cr
    try:
        result = _blrv.replay(live_dir=str(live_dir))
    except Exception as e:  # read-only Checkpoint darf den Gesamt-Check nie killen
        cr.ausfall_count += 1
        cr.issues.append(Issue("AUSFALL", "bench_live_chain", str(live_dir),
                               f"Replay-Lauf gecrasht: {type(e).__name__}: {e}"))
        return cr
    if result.ok:
        cr.ok_count += 1
        return cr
    for b in result.breaks:
        cr.warn_count += 1
        cr.issues.append(Issue("WARN", "bench_live_chain",
                               f"{b.file}:{b.line_no}", f"[{b.kind}] {b.detail}"))
    for gb in result.git_anchor_breaks:
        cr.warn_count += 1
        cr.issues.append(Issue("WARN", "bench_live_chain",
                               f"{gb.file}:{gb.line_no}", f"[{gb.kind}] {gb.detail}"))
    return cr


# ---------------------------------------------------------------------------
#  Report-Output
# ---------------------------------------------------------------------------

def print_report(results: list[CategoryResult]) -> int:
    print()
    print("=" * 64)
    print(f" KS Integrity Check — {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 64)
    print()

    total_warn = 0
    total_fail = 0
    total_ausfall = 0

    for i, cr in enumerate(results, 1):
        total_warn += cr.warn_count
        total_fail += cr.fail_count
        total_ausfall += cr.ausfall_count
        detail = ""
        anzahl = cr.ok_count + cr.warn_count + cr.fail_count
        if anzahl > 0 or cr.ausfall_count > 0:
            detail = f"({anzahl} geprüft)"
            if cr.ausfall_count > 0:
                detail += f", {cr.ausfall_count} ausgefallen"
        name = cr.name.ljust(40, ".")
        print(f"[{i}/{len(results)}] {name} {cr.status} {detail}")

        # Issues detailliert
        for issue in cr.issues:
            icon = {"FAIL": "🔴", "WARN": "🟡", "OK": "🟢", "AUSFALL": "AUSFALL"}[issue.level]
            print(f"    {icon} {issue.path}: {issue.message}")
            if issue.level == "AUSFALL" or (issue.category == "bench_live_chain" and issue.level == "WARN"):
                ausfall_warnung(f"{issue.category} {issue.level}: {issue.path}: {issue.message}; haelt nicht an")

    print()
    print("=" * 64)
    summary = f" Summe: {total_warn} WARN, {total_fail} FAIL, {total_ausfall} AUSFALL"
    if total_fail > 0:
        summary += "  → HANDLUNGSBEDARF"
    elif total_ausfall > 0:
        summary += "  -> Pruefung ausgefallen, kein OK"
    elif total_warn > 0:
        summary += "  → Drift dokumentiert / bewusste Änderung?"
    else:
        summary += "  → Alles konsistent 🟢"
    print(summary)
    print("=" * 64)
    print()

    return 1 if total_fail > 0 else 3 if total_ausfall > 0 else 0


# ---------------------------------------------------------------------------
#  Main
# ---------------------------------------------------------------------------

def run_all_checks() -> list[CategoryResult]:
    return [
        check_python(),
        check_pyflakes(),
        check_kwargs_signature(),
        check_loop_closures(),
        check_deny_policy_sync(),
        check_bench_live_chain(),
    ]


def main() -> int:
    # W-INTEGRITY-WEGB-1 E1: --check ist Pflicht-Schalter; --baseline/--full gibt es nicht
    # mehr (kein Alias) -- ein Aufruf damit endet laut mit Exit 2 des Parsers.
    parser = argparse.ArgumentParser(description="KS Integrity Check")
    parser.add_argument("--check", action="store_true", required=True,
                        help="Vollprüfung der sechs Bau-System-Prüfungen")
    parser.parse_args()
    return print_report(run_all_checks())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"❌ integrity_check.py crashed: {e}", file=sys.stderr)
        sys.exit(2)
