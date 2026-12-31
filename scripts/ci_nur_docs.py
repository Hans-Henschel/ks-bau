"""Docs-Erkennung fuer den GitHub-Testlauf (Karte E3b.4b, Bestandteil 1).

In einfach: Der Job `ks-tests` fragt als ersten Schritt, ob ein Pull-Request
NUR Text aendert (Plaene, Protokolle, Regel-Papier). Dann entfaellt der
Testlauf. Der Massstab ist genau der der frueheren lokalen Text-Ueberholspur:
`testgate.zwischen_delta_pdoc` (scripts/testgate.py) — keine zweite Logik,
keine zweite Liste.

Mit `--mit-archiv` kommt bei negativem Grundurteil die bisher eingebettete
Archiv-/Beleg-Pruefung hinzu: neue regulaere Archiv-Papiere, neue Belege ausser
Laufzeit-Ordnern und Plan-Verschiebungen ohne Namens-Nenner im Programm-Bereich.
Der bestehende Block wird unveraendert verwendet; Fehler darin enden mit Exit 1
ohne Ausgabezeile (Tests laufen voll). Ohne Schalter gilt weiter nur PDOC.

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
import wurzeln  # noqa: E402  (eine Quelle fuer Papier- und Archiv-Orte)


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


def _mit_archiv(repo: Path, basis: str, kopf: str) -> bool:
    """Archiv-/Beleg-Block aus dem Schritt Docs-Erkennung, ohne neue Auswahlregel.

    Haeppchen 100: bisheriger Workflow-Wert wegen Windows-Befehlszeilengrenze;
    derselbe Suchbereich und dieselben sieben Laufzeit-Ordner bleiben erhalten.
    """
    mb = testgate._git_output(repo, ["merge-base", basis, kopf])
    eintraege = testgate._git_diff_entries(repo, mb, kopf)
    testgate._lade_code_eingang_docs(repo)
    code_eingang_kopf = testgate._lade_code_eingang_docs_aus_commit(repo, kopf)
    archiv = wurzeln.ARCHIV_ORDNER + "/"
    belege = wurzeln.REL_BELEGE + "/"
    vorhaben = wurzeln.REL_VORHABEN + "/"
    def blobs(c): return {z.split("\t", 1)[1] for z in testgate._git_output(repo, ["ls-tree", "-r", "-z", c, "--", wurzeln.ARCHIV_ORDNER, wurzeln.REL_BELEGE, wurzeln.REL_VORHABEN]).split("\0") if z.startswith("100644 blob ")}
    am_kopf, vorher, laufzeit = blobs(kopf), blobs(mb), tuple(f"{belege}{o}/" for o in ("bench_data", "pruefer_messung", "pruefreihe2", "gobias", "welle_stats", "tempo_1169", "cockpit_w9"))
    neu = {p for s, p, _ in eintraege if s == "A" and p in am_kopf and (p.startswith(archiv) and p.endswith(".md")
           or p.startswith(belege) and not p.startswith(laufzeit) and p not in code_eingang_kopf)}
    schub = {(a, z) for s, a, z in eintraege if s.startswith("R") and a.startswith(vorhaben) and z.startswith(archiv) and a.endswith(".md") and z.endswith(".md") and a in vorher and z in am_kopf}
    namen = sorted({a.rsplit("/", 1)[1] for a, _z in schub})
    for i in range(0, len(namen), 100):  # in Haeppchen: Windows-Grenze der Befehlszeile
        r = testgate._default_git_runner(repo, ["grep", "-q", "-F", *[x for n in namen[i:i + 100] for x in ("-e", n)], kopf, "--", "scripts", "tests", "config", ".github", "regeln", "docs/referenz", "AGENTS.md"])
        if r.returncode not in (0, 1): raise testgate.TestgateError(f"Namenssuche gescheitert (git grep rc={r.returncode}): {r.stderr}")
        if r.returncode == 0: schub = set()
    rest = [e for e in eintraege if e[1] not in neu and (e[1], e[2]) not in schub]; ok = bool(neu or schub)
    if ok and rest:
        pfade = {p for _s, alt, ziel in rest for p in (alt, ziel) if p}
        ok = testgate._ist_pdoc_delta(pfade, regular=testgate._delta_ist_regulaer(repo, mb, kopf, rest), root=repo,
            weitere_code_eingang=lambda: code_eingang_kopf)
    return ok


def nur_docs(repo: Path, pr_basis: str, kopf: str, *, mit_archiv: bool = False) -> tuple[bool | None, str]:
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
        if mit_archiv:
            try:
                ok = _mit_archiv(repo, abzweig, kopf_c)
            except (testgate.TestgateError, OSError, UnicodeError) as fehler:
                return None, str(fehler)
            return ok, f"Archiv-/Beleg-Pruefung ({abzweig[:12]}..{kopf_c[:12]}): {ok}"
        return False, f"nicht nur Text ({abzweig[:12]}..{kopf_c[:12]}): {exc}"
    return True, f"nur Text ({abzweig[:12]}..{kopf_c[:12]}): {', '.join(sorted(pfade))}"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--pr-basis", required=True, help="Basis-Commit des PR (base.sha)")
    p.add_argument("--kopf", required=True, help="Kopf-Commit des PR (head.sha)")
    p.add_argument("--repo", default=str(ROOT), help="Git-Arbeitsbaum (Vorgabe: dieses Repo)")
    p.add_argument("--mit-archiv", action="store_true", help="zusaetzlich die bisherige Archiv-/Beleg-Pruefung")
    args = p.parse_args(argv)
    ergebnis, grund = nur_docs(Path(args.repo), args.pr_basis, args.kopf, mit_archiv=args.mit_archiv)
    if ergebnis is None:
        _log(f"::error::Docs-Erkennung gescheitert: {grund} - Tests laufen voll (fail-closed)")
        return 1
    _log(f"Docs-Erkennung: {grund}")
    print(f"nur_docs={'true' if ergebnis else 'false'}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
