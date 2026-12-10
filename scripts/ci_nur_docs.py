"""Docs-Erkennung fuer den GitHub-Testlauf (Karte E3b.4b, Bestandteil 1).

In einfach: Der Job `ks-tests` fragt als ersten Schritt, ob ein Pull-Request
NUR Text aendert (Plaene, Protokolle, Regel-Papier). Dann entfaellt der
Testlauf. Der Massstab ist genau der der frueheren lokalen Text-Ueberholspur:
`testgate.zwischen_delta_pdoc` (scripts/testgate.py) — keine zweite Logik,
keine zweite Liste.

Ausgabe auf stdout: genau eine Zeile `nur_docs=true` oder `nur_docs=false`
(der Workflow haengt sie an `$GITHUB_OUTPUT`). Gruende auf stderr.

Fail-closed:
- `nur_docs=true` nur, wenn das Praedikat ohne Fehler zurueckkehrt.
- `TestgateError` (nicht reiner Text, leeres Delta, Ausnahme-Liste
  `scripts/code_eingang_docs.json` unlesbar) -> `nur_docs=false`, Exit 0, Grund im Log.
- Jede andere Lage (unbekannter Commit, Abzweigpunkt nicht bestimmbar, Git
  fehlt, Import scheitert, unerwartete Ausnahme) -> Exit 1 OHNE Ausgabezeile;
  der Workflow-Schritt ist dann rot (`continue-on-error`), die Ausgabe fehlt,
  `nur_docs != 'true'` ist wahr und die Tests laufen voll.

Basis ist der Abzweigpunkt `git merge-base <pr-basis> <kopf>` (Muster
ks-gate-push.yml), nicht die Spitze von main: Aenderungen, die main seit dem
Abzweig bekam, gehoeren nicht zum PR.

Die Ausnahme-Liste wird aus dem Arbeitsbaum `--repo` (im Job: der ausgecheckte
PR-Kopf) UND aus dem Commit `<kopf>` gelesen (`zwischen_delta_pdoc` vereinigt
beide).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import testgate  # noqa: E402  (Import-Fehler -> Traceback, Exit 1, keine Ausgabezeile)


def _log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                          check=False)


def _commit(repo: Path, ref: str) -> str | None:
    """Volle Kennung eines vorhandenen Commits; None = unbekannt."""
    out = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    kennung = out.stdout.strip()
    return kennung if out.returncode == 0 and kennung else None


def nur_docs(repo: Path, pr_basis: str, kopf: str) -> tuple[bool | None, str]:
    """(True|False, Grund) oder (None, Fehler) — None heisst Exit 1 ohne Ausgabe."""
    basis_c = _commit(repo, pr_basis)
    kopf_c = _commit(repo, kopf)
    if basis_c is None or kopf_c is None:
        fehlt = [r for r, c in ((pr_basis, basis_c), (kopf, kopf_c)) if c is None]
        return None, f"Commit unbekannt: {', '.join(fehlt)}"
    mb = _git(repo, "merge-base", basis_c, kopf_c)
    abzweig = mb.stdout.strip()
    if mb.returncode != 0 or not abzweig:
        return None, f"Abzweigpunkt nicht bestimmbar (git merge-base rc={mb.returncode})"
    try:
        pfade = testgate.zwischen_delta_pdoc(repo, abzweig, kopf_c, k_root=repo)
    except testgate.TestgateError as exc:
        return False, f"nicht nur Text ({abzweig[:12]}..{kopf_c[:12]}): {exc}"
    return True, f"nur Text ({abzweig[:12]}..{kopf_c[:12]}): {', '.join(sorted(pfade))}"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--pr-basis", required=True, help="Basis-Commit des PR (base.sha)")
    p.add_argument("--kopf", required=True, help="Kopf-Commit des PR (head.sha)")
    p.add_argument("--repo", default=str(ROOT), help="Git-Arbeitsbaum (Vorgabe: dieses Repo)")
    args = p.parse_args(argv)
    ergebnis, grund = nur_docs(Path(args.repo), args.pr_basis, args.kopf)
    if ergebnis is None:
        _log(f"::error::Docs-Erkennung gescheitert: {grund} - Tests laufen voll (fail-closed)")
        return 1
    _log(f"Docs-Erkennung: {grund}")
    print(f"nur_docs={'true' if ergebnis else 'false'}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
