"""#3236: prove new tests red on base and green on head via reprocheck 0.2.0.

Dependencies: git in PATH, pytest in the running Python, reprocheck via node/npx or
KS_REPROCHECK. Consumers: CLI and tests/test_rot_vor_gruen.py; no gate wiring.
Only temporary detached worktrees are changed, never the caller's checkout.
"""

import argparse
import ast
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
from start_hilfe import verborgen_kwargs
import verschiebung_erkennen as ve  # noqa: E402  (Ticket #4260: Merkmal "verschoben, unveraendert")

# 1800 seconds per test command. Longest measured command: 304.13 s, "51 passed"
# (2026-12-25, graph run 20261225T011105-c3084ee3, Akte 203-t5201),
# cut off by the former 300 s. About six times that, because duration varies with
# machine load. Exceeding this reprocheck boundary still yields ERROR/exit 3,
# never green. No outer stopwatch cuts off live worktree setup.
REPRO_TIMEOUT_S = 1800
# 6000 characters per reprocheck test command (--cmd): cmd.exe rejects a whole command line
# above 8191 characters ("Die Befehlszeile ist zu lang."); reprocheck wraps --cmd in an outer
# line (npx, flags, repo path, escaped quotes), so ~2200 characters stay as margin.
# Consequence: test IDs of one file are split into packages below this value, one reprocheck
# call per package; one single ID above it is NotCheckable. POSIX uses the same split.
CMD_MAX_ZEICHEN = 6000
EXEMPTION = re.compile(r"^\s*Verhaltensgleich:\s*(\S.*?)\s*$")


class NotCheckable(RuntimeError):
    """An external input or tool cannot support a red/green verdict."""


class BelegMangel(RuntimeError):
    """A checkable defect in the build rather than infrastructure."""

    def __init__(self, art, message):
        super().__init__(message)
        self.art = art


class KopfUebersprungen(NotCheckable):
    art = "kopf-uebersprungen"


def _run(argv, cwd):
    return subprocess.run(
        argv, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", check=False,
        **verborgen_kwargs(),
    )


def _git(repo, *args):
    result = _run(["git", "-C", str(repo), *args], repo)
    if result.returncode:
        raise NotCheckable(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def _selector(value):
    node, bracket, parameter = value.partition("[")
    if bracket and not re.fullmatch(r"[A-Za-z0-9_.-]+\]", parameter):
        raise NotCheckable("Parameter-ID nicht sicher uebergebbar")
    parts = node.split("::")
    if len(parts) < 2:
        raise NotCheckable(f"ungueltiger Test (datei::[Klasse::]name erwartet): {value}")
    file, *classes, name = parts
    path = PurePosixPath(file)
    # These are shell command inputs, not arbitrary paths. Reject shell syntax
    # rather than permitting cmd.exe expansion of %, &, etc. on Windows.
    if (not re.fullmatch(r"tests/(?:[A-Za-z0-9_.-]+/)*test_[A-Za-z0-9_.-]+\.py", file)
            or ".." in path.parts or not re.fullmatch(r"test_[A-Za-z0-9_]+", name)
            or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", cls) for cls in classes)):
        raise NotCheckable(f"ungueltiger Testpfad oder Testname: {value}")
    return file, "::".join([*classes, name]) + bracket + parameter


def _test_names(source, file):
    """Keep class scopes: equally named methods are different pytest nodes."""
    try:
        # UTF-8-BOM am Anfang (Windows-Editoren): `ast.parse` lehnt U+FEFF im Text ab (#3646 R6).
        tree = ast.parse(source.removeprefix("﻿"), filename=file)
    except SyntaxError as exc:
        raise NotCheckable(f"Testdatei nicht lesbar: {file}: {exc}") from exc
    names = set()

    def visit(body, scope):
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, [*scope, node.name])
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test_"):
                    names.add("::".join([*scope, node.name]))
                # Local functions are not pytest collection nodes.
            else:
                visit(ast.iter_child_nodes(node), scope)

    visit(tree.body, [])
    return names


def _discover(repo, base, head, files):
    # Track identities before comparing names, including copies of unchanged
    # sources. NUL separation also preserves paths containing whitespace.
    changes = iter(_git(repo, "diff", "--name-status", "-M", "-C",
                        "--find-copies-harder", "-z", base, head).split("\0")[:-1])
    origins = {}
    for status in changes:
        source = next(changes)
        if status.startswith(("R", "C")):
            origins[next(changes)] = source
    groups = {}
    for file in files:
        path = PurePosixPath(file)
        if (not file.startswith("tests/") or not path.name.startswith("test_")
                or path.suffix != ".py"):
            continue
        if not _git(repo, "ls-tree", "--name-only", head, "--", file).strip():
            continue  # Deleted test files contain no new tests.
        # A changed signature of an existing test is not a new test name.
        original = origins.get(file, file)
        old = _run(["git", "-C", str(repo), "show", f"{base}:{original}"], repo)
        if old.returncode:
            # Missing on base is expected for added files; other git errors
            # must not silently turn an unreadable base into an empty file.
            present = _git(repo, "ls-tree", "--name-only", base, "--", original)
            if present.strip():
                raise NotCheckable(f"Basis-Testdatei nicht lesbar: {file}: {old.stderr}")
        existing = _test_names(old.stdout, file)
        source = _git(repo, "show", f"{head}:{file}")
        for name in _test_names(source, file) - existing:
            file, name = _selector(f"{file}::{name}")
            groups.setdefault(file, set()).add(name)
    return groups


def _drop_moved(repo, base, head, files, discovered):
    """Ticket #4260 (E25): nimmt echte Umzuege (Funktion unveraendert in andere Datei/Klasse verschoben, der
    Ursprung fehlt im Kopf) aus `discovered`; eine Kopie bleibt Kandidat. Rueckgabe: (Zahl der Namen, die
    `_discover` als neu lieferte und die herausfallen, Menge `datei::Name`). Kein Hash-Lauf ohne neue Namen
    und ohne geaenderte `.py` unter tests/. Strenger oder gleich: es faellt nur heraus, was beweisbar gleich ist."""
    if not discovered or not any(file.startswith("tests/") and file.endswith(".py") for file in files):
        return 0, set()
    try:
        umzuege = ve.verschoben_stand(repo, ve.Ref(base), ve.Ref(head), unter="tests/").umzuege
    except ve.VerschiebungsFehler as exc:
        raise NotCheckable(f"Verschiebungs-Merkmal nicht lesbar: {exc}") from exc
    dropped = set()
    for file in list(discovered):
        for name in sorted(discovered[file]):
            if f"{file}::{name}" in umzuege:
                discovered[file].discard(name)
                dropped.add(f"{file}::{name}")
        if not discovered[file]:
            del discovered[file]
    return len(dropped), dropped


def _program():
    if "KS_REPROCHECK" in os.environ:
        path = Path(os.environ["KS_REPROCHECK"]).resolve()
        if not path.is_file():
            raise NotCheckable(f"reprocheck fehlt: KS_REPROCHECK={path}")
        # A Python program replacement is also portable on Windows, where
        # subprocess cannot execute a shebang-only .py program directly.
        if path.suffix.lower() == ".py":
            return [sys.executable, str(path)]
        return [str(path)]
    node, npx = shutil.which("node"), shutil.which("npx")
    if not node or not npx:
        raise NotCheckable("reprocheck nicht pruefbar: node/npx fehlt")
    version = _run([node, "--version"], Path.cwd())
    if (version.returncode or not re.fullmatch(r"v\d+\.\d+\.\d+\s*", version.stdout)
            or int(version.stdout.lstrip("v").split(".")[0]) < 20):
        raise NotCheckable("reprocheck braucht Node >= 20")
    return [npx, "--yes", "@reneturcios/reprocheck@0.2.0"]


def _sammelfehler(tail, file):
    path = re.escape(file)
    return any(re.fullmatch(rf"[ _]*ERROR collecting {path}[ _]*", line)
               or re.fullmatch(rf"ERROR {path}(?: - .*)?", line)
               for line in tail.splitlines())


def _skip_zeilen(tail):
    return [line for line in tail.splitlines()
            if re.fullmatch(r"SKIPPED \[\d+\] .+:\d+: .+", line)]


def _befehl(file, names):
    argv = [sys.executable, "-m", "pytest", "-q", "-rfEs", "-p", "no:cacheprovider",
            *(f"{file}::{name}" for name in sorted(names))]
    command = subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)
    if os.name == "nt":
        # list2cmdline does not quote brackets. Force quotes on parameterized
        # nodes; _selector's whitelist excludes quotes and cmd.exe expansion.
        command = " ".join(f'"{arg}"' if index == 0 or "[" in arg
                           else subprocess.list2cmdline([arg])
                           for index, arg in enumerate(argv))
    # reprocheck keeps only the last 25 output lines. pytest prints two stderr
    # lines per selected node of an uncollectable module, which would push the
    # "ERROR collecting" block and the summary out of that window. stdout alone
    # carries both; a usage error still has no collecting block (NotCheckable).
    return command + (" 2>NUL" if os.name == "nt" else " 2>/dev/null")


def _pakete(file, names):
    """Split test IDs of one file so every finished command stays below CMD_MAX_ZEICHEN."""
    pakete, aktuell = [], []
    for name in sorted(names):
        if len(_befehl(file, [name])) > CMD_MAX_ZEICHEN:
            raise NotCheckable(f"{file}: Test-ID zu lang fuer eine Befehlszeile "
                               f"(Grenze {CMD_MAX_ZEICHEN}): {name[:80]}...")
        if aktuell and len(_befehl(file, [*aktuell, name])) > CMD_MAX_ZEICHEN:
            pakete.append(aktuell)
            aktuell = []
        aktuell.append(name)
    if aktuell:
        pakete.append(aktuell)
    return pakete


def _check_file(program, checkout, base, head, file, names):
    """One reprocheck call per package; same verdict as one call: VERIFIED if any package is
    red on base (every package must be green on head, else its check raises)."""
    pakete = _pakete(file, names)
    if len(pakete) == 1:
        return _check_paket(program, checkout, base, head, file, pakete[0])
    einzel = [_check_paket(program, checkout, base, head, file, paket) for paket in pakete]
    erster = next((r for r in einzel if r["report"]["verdict"] == "VERIFIED"), einzel[0])
    return {"file": file, "tests": sorted(names), "report": erster["report"],
            "pakete": [{"tests": r["tests"], "verdict": r["report"]["verdict"]} for r in einzel]}


def _check_paket(program, checkout, base, head, file, names):
    # The selector whitelist does not cover this separate shell input. Reject
    # expansion/metacharacters even inside quotes (notably cmd.exe's % and !).
    if not re.fullmatch(r"[A-Za-z0-9_./\\: -]+", sys.executable):
        raise NotCheckable("Interpreter-Pfad nicht sicher uebergebbar")
    command = _befehl(file, names)
    result = _run([*program, "run", "--repo", str(checkout), "--base", base,
                   "--head", head, "--cmd", command, "--test-file", file,
                   "--timeout", str(REPRO_TIMEOUT_S), "--json"], checkout)
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise NotCheckable(
            f"{file}: reprocheck JSON unlesbar: {exc}; "
            f"stdout={result.stdout}; stderr={result.stderr}"
        ) from exc
    if not isinstance(report, dict):
        raise NotCheckable(f"{file}: reprocheck JSON ist kein Objekt")
    verdict = report.get("verdict")
    if not isinstance(verdict, str):
        raise NotCheckable(f"{file}: reprocheck verdict ist kein String")
    if verdict in {"STILL-FAILING", "BROKEN-BY-HEAD"}:
        head_data = report.get("head")
        if (isinstance(head_data, dict) and head_data.get("timedOut") is False
                and type(head_data.get("exitCode")) is int
                and isinstance(head_data.get("outputTail"), str)):
            head_exit, tail = head_data["exitCode"], head_data["outputTail"]
            _, counts = _pytest_summary(tail)
            if ((head_exit == 1 and any(counts.get(k, 0) for k in ("failed", "error", "errors")))
                    or (head_exit in (2, 4) and _sammelfehler(tail, file)
                        and any(counts.get(k, 0) for k in ("error", "errors")))):
                raise BelegMangel("kopf-rot", f"Bau-Mangel (kopf-rot): {file}: {tail}")
    if verdict not in {"VERIFIED", "NOT-REPRODUCED"}:
        raise NotCheckable(f"{file}: reprocheck {verdict}: {json.dumps(report)}")
    for phase in ("base", "head"):
        data = report.get(phase)
        if (not isinstance(data, dict) or type(data.get("exitCode")) is not int
                or data["exitCode"] not in ((0, 1, 2, 4) if phase == "base" else (0, 1))
                or data.get("timedOut") is not False
                or not isinstance(data.get("outputTail"), str)):
            raise NotCheckable(f"{file}: {phase} unvollstaendig/Timeout: {report}")
    # reprocheck 0.2.0 classify() treats every nonzero base exit as failure.
    # Collection exit 4 also occurs for selected nodes in an unimportable test
    # module. Unlike a usage error, it must name this exact file as collecting
    # in error, and still needs the error summary and green head below.
    if report["base"]["exitCode"] == 4 and not (
            verdict == "VERIFIED" and _sammelfehler(report["base"]["outputTail"], file)):
        raise NotCheckable(f"{file}: Basis Exit 4 ohne passenden Sammelfehler: "
                           f"kein Sammelfehler dieser Datei: {report}")
    # Accept pytest's collection exits only with an error summary below.
    expected_base = (1, 2, 4) if verdict == "VERIFIED" else (0,)
    expected_rc = 0 if verdict == "VERIFIED" else 1
    if (report["head"]["exitCode"] != 0 or report["base"]["exitCode"] not in expected_base
            or result.returncode != expected_rc):
        raise NotCheckable(f"{file}: widerspruechliches Urteil/Exit-Code: {report}")
    head_summary, head_counts = _pytest_summary(report["head"]["outputTail"])
    if (head_counts.get("skipped", 0) > 0
            and not any(head_counts.get(k, 0) for k in ("failed", "error", "errors"))):
        skips = _skip_zeilen(report["head"]["outputTail"])
        detail = ("\n".join(skips) if skips else
                  "mögliche Ursache: eine fehlende Umgebungs-Variable, z. B. KS_COCKPIT_BROWSER")
        raise KopfUebersprungen(
            f"Kopf nicht gruen ausgefuehrt: {head_counts['skipped']} übersprungen; {detail}; "
            "Variablen setzen, graph_starter.py --von test oder ticket_sitzung.py landen")
    if (head_counts.get("passed", 0) < 1
            or any(head_counts.get(outcome, 0) for outcome in
                   ("skipped", "xfailed", "xpassed", "failed", "error", "errors"))):
        raise NotCheckable(f"Kopf nicht gruen ausgefuehrt: {head_summary}")
    if verdict == "VERIFIED":
        base_summary, base_counts = _pytest_summary(report["base"]["outputTail"])
        red_outcomes = (("error", "errors") if report["base"]["exitCode"] in (2, 4)
                        else ("failed", "error", "errors"))
        if not any(base_counts.get(outcome, 0) for outcome in red_outcomes):
            raise NotCheckable(f"Basis nicht rot ausgefuehrt: {base_summary}")
    return {"file": file, "tests": sorted(names), "report": report}


def _pytest_summary(tail):
    """Read the final pytest count line, not failure text mentioning counts."""
    outcome = r"\d+ (?:passed|failed|errors?|skipped|xfailed|xpassed|deselected|warnings?)"
    for line in reversed(tail.splitlines()):
        summary = line.strip("= ")
        if re.fullmatch(rf"{outcome}(?:, {outcome})* in \d+(?:\.\d+)?s(?: \([^\n]*\))?",
                        summary):
            return summary, {name: int(count) for count, name in
                             re.findall(r"(\d+) ([a-z]+)", summary)}
    return "keine pytest-Zusammenfassung", {}


def _sicherungskopien(repo, head, files):
    return [file for file in files if file.endswith(".prev.py")
            and _git(repo, "ls-tree", "--name-only", head, "--", file).strip()]


def _evaluate(args, results, comparison):
    repo = Path(args.repo).resolve()
    base = _git(repo, "rev-parse", "--verify", "--end-of-options",
                f"{args.base}^{{commit}}").strip()
    head = _git(repo, "rev-parse", "--verify", "--end-of-options",
                f"{args.head}^{{commit}}").strip()
    ancestor = _run(["git", "-C", str(repo), "merge-base", base, head], repo)
    if ancestor.returncode == 1:
        raise NotCheckable(f"kein gemeinsamer Vorfahr: {base} und {head}")
    if ancestor.returncode:
        raise NotCheckable(f"git merge-base: {ancestor.stderr.strip()}")
    base = ancestor.stdout.strip()
    comparison["base"] = base
    files = _git(repo, "diff", "--name-only", "--no-renames", "-z", base, head).split("\0")
    files = [file for file in files if file]
    kopien = _sicherungskopien(repo, head, files)
    if kopien:
        raise BelegMangel("sicherungskopie", "Bau-Mangel (sicherungskopie): " + ", ".join(kopien))
    code = any(not file.startswith(("tests/", "docs/")) for file in files)
    if not code:
        return 0, "keine Verhaltensaenderung (nur tests/ und docs/)"
    # Same commit-message scan as schrumpf_pruefung.lies_ausnahmen:
    # git log --format=%B base..head, anchored nonempty reason per line.
    reasons = [m.group(1) for line in _git(
        repo, "log", "--format=%B", f"{base}..{head}"
    ).splitlines() if (m := EXEMPTION.match(line))]
    if reasons:
        return 0, "Verhaltensgleich: " + "; ".join(reasons)
    discovered = _discover(repo, base, head, files)
    moved, moved_names = _drop_moved(repo, base, head, files, discovered)
    note = (f" ({moved} verschobene unveraenderte Tests uebersprungen)" if moved else "")
    if args.tests is None:
        groups = discovered
    else:
        groups = {}
        not_new = []
        for value in args.tests:
            file, name = _selector(value)
            if name.partition("[")[0] not in discovered.get(file, set()):
                not_new.append(value + (" (verschoben, unveraendert)"
                                        if f"{file}::{name.partition('[')[0]}" in moved_names else ""))
            groups.setdefault(file, set()).add(name)
        if not_new:
            return 2, "nicht neu: " + ", ".join(not_new)
    if not groups:
        return 2, "kein neuer Test" + note
    program = _program()
    # Own disposable head checkout supplies reprocheck's --test-file source.
    # TemporaryDirectory and git worktree remove only remove our own scratch.
    with tempfile.TemporaryDirectory(prefix="rot-vor-gruen-") as temp:
        checkout = Path(temp) / "head"
        try:
            _git(repo, "-c", "core.hooksPath=", "worktree", "add", "--detach",
                 str(checkout), head)
            # Feste Pfad-Reihenfolge; ein Beleg genuegt (Ticket #4260, Ziel 2): nach dem ersten VERIFIED
            # wird keine weitere Datei geprueft, auch keine spaeter liegende nicht pruefbare.
            for file, names in sorted(groups.items()):
                if not (checkout / file).is_file():
                    raise NotCheckable(f"Kopf-Testdatei fehlt: {file}")
                results.append(_check_file(program, checkout, base, head, file, names))
                if results[-1]["report"]["verdict"] == "VERIFIED":
                    break
        finally:
            if checkout.exists():
                _git(repo, "worktree", "remove", "--force", str(checkout))
    if any(item["report"]["verdict"] == "VERIFIED" for item in results):
        unchecked = len(groups) - len(results)
        tail = (f" ({len(results)} Datei(en) geprueft, {unchecked} nach dem ersten Beleg nicht mehr geprueft)"
                if unchecked else "")
        return 0, ("VERIFIED: mindestens ein neuer Test rot auf der Basis und gruen auf dem Kopf"
                   + tail + note)
    listing = ", ".join(f"{file}::{name}" for file, names in sorted(groups.items())
                        for name in sorted(names))
    return 2, "nicht rot auf der Basis: " + listing + note


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--tests", nargs="+")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    results = []
    comparison = {}
    art = None
    try:
        code, message = _evaluate(args, results, comparison)
    except BelegMangel as exc:
        code, message, art = 2, str(exc), exc.art
    except (NotCheckable, OSError, subprocess.SubprocessError) as exc:
        code, message = 3, f"nicht pruefbar: {exc}"
        art = getattr(exc, "art", None)
    payload = {"exit_code": code, "message": message, "files": results, **comparison}
    if art is not None:
        payload["art"] = art
    if args.json:
        print(json.dumps(payload, ensure_ascii=True))
    else:
        if "base" in comparison:
            print(f"Basis: {comparison['base']}")
        print(message.encode("ascii", "backslashreplace").decode("ascii"))
        for item in results:
            report = item["report"]
            line = (f"{item['file']}: {report['verdict']} "
                    f"base.exitCode={report['base']['exitCode']} "
                    f"head.exitCode={report['head']['exitCode']}")
            print(line.encode("ascii", "backslashreplace").decode("ascii"))
    return code


if __name__ == "__main__":
    sys.exit(main())
