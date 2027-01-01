"""#3236: shared red-before-green gate for graph tests and landing.

Consumers supply the tested head and origin/main. The merge base is resolved
here, so Git and checker failures share the same loud, fail-closed boundary.
No outer timeout: rot_vor_gruen owns its measured reprocheck limit.
"""

import json
import subprocess
import sys
from pathlib import Path

from start_hilfe import verborgen_kwargs


def _run(argv, repo):
    # Vertreter brauchen Prozessbaum- und Fern-Abmeldung auch bei Strg-C.
    if len(argv) > 2 and Path(argv[1]).name == 'verteiler.py' and argv[2] == 'lauf':
        import verteiler
        return verteiler.lauf_vertreter(
            argv, cwd=str(repo), stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding='utf-8', errors='replace', **verborgen_kwargs())
    # Own process boundary: graph tests may replace subprocess.run for pytest.
    with subprocess.Popen(
        argv, cwd=str(repo), stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        **verborgen_kwargs(),
    ) as process:
        stdout, stderr = process.communicate()
        return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def rot_tor_pruefen(repo, base, head, *, verteilt=False):
    """Return (0/2/3, message); malformed or unavailable tools are exit 3."""
    try:
        basis = _run(["git", "merge-base", str(base), str(head)], repo)
        if basis.returncode != 0 or not basis.stdout.strip():
            return 3, ("Infrastruktur: nicht pruefbar: git merge-base "
                       f"(Exit {basis.returncode}): {basis.stdout} {basis.stderr}")
        diff = _run(["git", "diff", "--name-only", "--no-renames", "-z",
                     basis.stdout.strip(), str(head)], repo)
        if diff.returncode != 0:
            return 3, f"Infrastruktur: nicht pruefbar: git diff: {diff.stdout} {diff.stderr}"
        if not any(path and (path.endswith(".prev.py") or
                            (not path.startswith(("tests/", "docs/"))
                             and Path(path).suffix != ".md"))
                   for path in diff.stdout.split("\0")):
            return 0, "Rot-Tor: nur Papier (.md) geändert, nicht anwendbar"
        cmd = [sys.executable, str(Path(__file__).with_name("rot_vor_gruen.py")),
               "--repo", str(Path(repo).resolve()), "--base", basis.stdout.strip(),
               "--head", str(head), "--json"]
        if verteilt:
            import verteiler
            # HEAD benennt auf dem Worker nicht den Schnappschuss. Der genaue
            # Ticket-Commit wird noch vor dem Transport oertlich aufgeloest.
            kennung = _run(['git', 'rev-parse', str(head)], repo)
            if kennung.returncode != 0 or not kennung.stdout.strip():
                return 3, 'Infrastruktur: nicht pruefbar: Ticket-HEAD unlesbar'
            cmd[cmd.index('--head') + 1] = kennung.stdout.strip()
            steuer = verteiler.verteiler_ticket(repo)
            if steuer is None:
                steuer = verteiler.ROOT
            cmd[1] = str(Path(steuer) / 'scripts/rot_vor_gruen.py')
            cmd = verteiler.lauf_befehl(cmd, repo, steuer_ordner=steuer)
        result = _run(cmd, repo)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return 3, f"Infrastruktur: nicht pruefbar: {exc}"
    if verteilt:
        grund = verteiler.lauf_stoerung(result.returncode, result.stderr)
        if grund is not None:
            return 3, 'Infrastruktur: Verteiler-Stoerung: ' + grund
    if result.returncode not in (0, 2, 3):
        return 3, (f"Infrastruktur: nicht pruefbar: unbekannter Ausgang {result.returncode}; "
                   f"stdout={result.stdout}; stderr={result.stderr}")
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        return 3, (f"Infrastruktur: nicht pruefbar: Rot-Pruefer JSON unlesbar: {exc}; "
                   f"stdout={result.stdout}; stderr={result.stderr}")
    if (not isinstance(report, dict)
            or type(report.get("exit_code")) is not int
            or report["exit_code"] != result.returncode
            or not isinstance(report.get("message"), str)
            or not report["message"].strip()
            or ("art" in report and not isinstance(report["art"], str))):
        return 3, f"Infrastruktur: nicht pruefbar: widerspruechlicher Rot-Pruefer-Bericht: {report!r}"
    message = report["message"]
    if result.returncode == 3:
        prefix = "Umgebung" if report.get("art") == "kopf-uebersprungen" else "Infrastruktur"
        message = prefix + ": nicht pruefbar: " + message.removeprefix("nicht pruefbar: ")
    elif result.returncode == 2 and report.get("art") not in {"kopf-rot", "sicherungskopie"}:
        message += "; Ausnahme bei gleichem Verhalten: Verhaltensgleich: <Grund> in einer Commit-Nachricht"
    return result.returncode, message


def rot_tor_graph(repo, head, ergebnis):
    """Keep test failures distinct from unavailable red-proof infrastructure."""
    if ergebnis["test_returncode"] != 0:
        return {**ergebnis, "rot_tor_exit": None}
    import verteiler
    try:
        if verteiler.lauf_befehl([], repo) != []:
            code, message = rot_tor_pruefen(repo, "origin/main", head, verteilt=True)
        else:
            code, message = rot_tor_pruefen(repo, "origin/main", head)
    except (OSError, ValueError) as exc:
        code, message = 3, 'Infrastruktur: nicht pruefbar: ' + str(exc)
    sys.stderr.write("[ROT-TOR] " + message + "\n")
    if code == 0:
        return {**ergebnis, "rot_tor_exit": 0}
    # Nonzero keeps the existing test gate closed; rot_tor_exit distinguishes
    # unavailable infrastructure from an actual rejected proof in escalation.
    return {**ergebnis, "rot_tor_exit": code, "test_returncode": code,
            "test_output_tail": [*ergebnis["test_output_tail"], "[ROT-TOR] " + message]}
