#!/usr/bin/env python3
"""Helfer der GitHub-Pruefung ks-tests (ohne pytest).

Seit W-ABBAU-4C (SYS-SCHLANK-01, Liste C) ist der Publish-Kern des lokalen
Schreibwegs entfernt (Profilwahl P0..P3/PDOC, Ticket-Tabelle, Stats-Zettel,
Claim-Deckung, `evaluate_publish_candidate`). Es bleiben die Helfer, die CI
importiert: `zwischen_delta_pdoc` (scripts/ci_nur_docs.py), `LEICHT_AUSSCHLUSS`
und `_ks_temp_root` (scripts/ci_teststufe.py), dazu `main()`, das das alte Verb
`ausserdienst` laut abweist."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Sequence


if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lastsicht  # noqa: E402 (W-TESTGATE-LASTSICHT-1: Prozessstart-Zaehlstelle, gleicher Ordner)
import papier_pfade  # noqa: E402 (Papier-Ordnung, IO-frei)
CODE_EINGANG_DOCS_DATEI = "scripts/code_eingang_docs.json"
# Stufe `leicht` von scripts/ci_teststufe.py (GitHub, KS_TESTSTUFE): diese Dateien
# fallen aus der Auswahl. WERT die ersten 5 Dateien · QUELLE Hans 2026-10-20, Bauplan
# W-TESTGATE-SCHALTER-STUFEN-1 B.3 (75,1 % der aufsummierten Testsekunden, Basis vor
# SCHLANK W1-W3, heutiger Anteil nicht neu gemessen; die zwei Abschluss-Dateien fielen mit
# W-ABBAU-4A, W-ABBAU-4C strich die zwei Publish-Dateien, die mit dem Publish-Kern
# geloescht sind) · KONSEQUENZ "leicht" prueft Testgate NICHT. Fehlt die Datei in der
# Auswahl, endet ci_teststufe.py laut (nie stiller Voll-Lauf).
LEICHT_AUSSCHLUSS = (
    "tests/test_testgate.py",
)

RENOVATION_PLAN_REL = papier_pfade.VORHABEN_ROOT + "/" + papier_pfade.PLAN_DOC   # repo-relativ (git-Delta)


class TestgateError(RuntimeError):
    """Eine Profil-Pruefung blockiert oder ist nicht auswertbar."""


def _ks_temp_root() -> str:
    root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "Temp" / "opencode"
    if not root.is_dir():
        raise TestgateError(f"freigegebener KS-Temp-Ordner fehlt: {root}")
    return str(root)


def _default_git_runner(main_root: Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    # UTF-8 ausdruecklich (W-TESTGATE-P4-W1-FIX-1): ohne encoding erbt der Runner
    # die Locale (Windows: cp1252). Mit -z quotet git Pfadnamen nicht — die rohen
    # UTF-8-Bytes eines Namens wie `description\uf03a` (EF 80 BA) wuerden als
    # `descriptionï€º` gelesen und von mktree -z (utf-8) unter dem falschen
    # Namen zurueckgeschrieben; der Diff gegen M0 faelscht eine Umbenennung
    # (R100) und der Baum-Vergleich faellt auf Baum-Abweichung zurueck. Ohne -z
    # quotet git Pfadnamen in der Standard-Einstellung (core.quotepath) ASCII-oktal;
    # das gilt nur fuer Pfadnamen, nicht fuer jede Ausgabe.
    # Strikt dekodiert: die Ausgabe wird als Bytes geholt und hier selbst gelesen.
    # Git-Namen sind nicht zwingend UTF-8; ist stdout oder stderr kein gueltiges
    # UTF-8, wirft der Runner einen TestgateError (benennt den git-Aufruf) und
    # gibt nie ein Ergebnis mit fehlendem stdout zurueck. Wie ein Aufrufer den
    # TestgateError behandelt, entscheidet er selbst (Rueckfall oder Tor-Fehler).
    roh = lastsicht.run(subprocess.Popen, ["git", "-C", str(main_root), *args], art="git",
                        capture_output=True, check=False)
    try:
        stdout = roh.stdout.decode("utf-8")
        stderr = roh.stderr.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TestgateError(
            f"git {' '.join(args)}: Ausgabe ist kein gueltiges UTF-8 ({exc})") from exc
    return subprocess.CompletedProcess(roh.args, roh.returncode, stdout, stderr)


def _git_output(main_root: Path, args: Sequence[str]) -> str:
    try:
        result = _default_git_runner(main_root, args)
    except OSError as exc:
        raise TestgateError(f"git command could not start: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git command failed").strip()
        raise TestgateError(f"git {' '.join(args)} failed: {detail}")
    return (result.stdout or "").strip()


def _git_diff_entries(repo: Path, old: str, new: str) -> list[tuple[str, str, str | None]]:
    result = _default_git_runner(repo, ["diff", "--name-status", "-z", "--find-renames", old, new])
    if result.returncode != 0:
        raise TestgateError("Kandidatendelta nicht lesbar")
    tokens = result.stdout.split("\0")
    entries: list[tuple[str, str, str | None]] = []
    i = 0
    while i < len(tokens) and tokens[i]:
        status = tokens[i]
        if status.startswith(("R", "C")):
            if i + 2 >= len(tokens):
                raise TestgateError("Rename-Eintrag im Kandidatendelta unvollstaendig")
            entries.append((status, tokens[i + 1], tokens[i + 2]))
            i += 3
        else:
            if i + 1 >= len(tokens):
                raise TestgateError("Delta-Eintrag unvollstaendig")
            entries.append((status, tokens[i + 1], None))
            i += 2
    return entries


def _lade_code_eingang_docs(root: Path) -> set[str]:
    """Die Auswahl kommt aus dem untersuchten Baum, niemals aus dem Host-main."""
    quelle = root / CODE_EINGANG_DOCS_DATEI
    try:
        text = quelle.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise TestgateError(f"CODE_EINGANG_DOCS nicht lesbar ({quelle}): {exc}") from exc
    return _code_eingang_pfade(text, quelle)


def _lade_code_eingang_docs_aus_commit(repo: Path, oid: str) -> set[str]:
    """Dieselbe Liste aus einem Commit im Objektspeicher (``git show``), ohne Checkout.

    E6-2a B2 Bedingung (1): die Liste aus M1 — fuer M1 gibt es bei der Landung keinen
    eigens ausgecheckten Baum (Karte ``:866``). Unlesbar -> TestgateError (fail-closed)."""
    quelle = f"{oid}:{CODE_EINGANG_DOCS_DATEI}"
    try:
        result = lastsicht.run(subprocess.Popen, ["git", "-C", str(repo), "show", quelle],
                               art="git", capture_output=True, text=True, encoding="utf-8",
                               check=False)
    except (OSError, UnicodeError) as exc:
        raise TestgateError(f"CODE_EINGANG_DOCS nicht lesbar ({quelle}): {exc}") from exc
    if result.returncode != 0:
        raise TestgateError(
            f"CODE_EINGANG_DOCS nicht lesbar ({quelle}): {(result.stderr or '').strip()}")
    return _code_eingang_pfade(result.stdout, quelle)


def _code_eingang_pfade(text: str, quelle: Path | str) -> set[str]:
    """Die eine Pruefung der Listen-Form (Baum- und Commit-Leser teilen sie)."""
    try:
        daten = json.loads(text)
    except ValueError as exc:
        raise TestgateError(f"CODE_EINGANG_DOCS nicht lesbar ({quelle}): {exc}") from exc
    eintraege = daten.get("code_eingang") if isinstance(daten, dict) else None
    if not isinstance(eintraege, list) or not eintraege:
        raise TestgateError(f"CODE_EINGANG_DOCS ohne gueltige Eintraege: {quelle}")
    pfade: set[str] = set()
    for eintrag in eintraege:
        if not isinstance(eintrag, dict) or not isinstance(eintrag.get("pfad"), str) \
                or not eintrag.get("grund") or not eintrag.get("warum_md") \
                or not isinstance(eintrag.get("leser"), list) or not eintrag["leser"]:
            raise TestgateError(f"CODE_EINGANG_DOCS fehlerhafter Eintrag: {quelle}")
        pfad = eintrag["pfad"]
        if pfad in pfade or not pfad.endswith(".md") or not pfad.startswith(("docs/", "regeln/")) \
                or ".." in Path(pfad).parts:
            raise TestgateError(f"CODE_EINGANG_DOCS ungueltiger/duplizierter Pfad: {pfad}")
        pfade.add(pfad)
    return pfade


def _is_doc_only_delta(paths: set[str], *, root: Path,
                       weitere_code_eingang: Callable[[], set[str]] | None = None) -> bool:
    """True nur fuer ein Delta aus reinen ``.md``-Dateien in den Veroeffentlichungs-
    Bereichen docs/ · regeln/ (Profil PDOC).

    Der Suffix-Vorfilter (``.md`` == main_read.DOC_SUFFIX) laeuft OHNE Import, damit ein
    Code-Push (z.B. scripts/x.py) sofort ausscheidet und den PDOC-Pfad — inkl. Import —
    gar nicht erst betritt: ein kaputtes main_read blockiert so nie einen legitimen P3.
    Erst wenn alle Pfade ``.md`` sind, entscheidet das gehaertete Praedikat
    main_read._in_push_area (Traversal-/Absolut-/Steuerzeichen-Schutz, kein Eigenbau,
    WFB-FVE-01). Import-Bruch wird laut gemeldet, nie still gefallbackt.

    `root` ist PFLICHT (kein Default mehr, B2-Nachbesserung): ein stiller Fallback
    auf `_repo_root()` haette — je nachdem, aus welchem Baum dieses Modul gerade
    importiert ist — am Host-main lesen koennen, genau das Gegenteil dessen, was
    `_lade_code_eingang_docs` woertlich verspricht ("niemals aus dem Host-main").

    `weitere_code_eingang` (E6-2a B2): zusaetzlicher Listen-Leser, dessen Pfade mit der
    Liste aus `root` vereinigt werden (Zwischen-Delta: K **und** M1). None = nur `root`
    (Profilwahl). Er laeuft wie die K-Liste erst nach dem Suffix-/Bereichs-Filter."""
    if not paths or not all(p.endswith(".md") for p in paths):
        return False
    try:
        import main_read  # noqa: E402  Sibling in scripts/, nur stdlib, kein Zyklus (belegt)
    except ImportError as exc:
        raise TestgateError(
            "PDOC-Klassifikation nicht moeglich — main_read._in_push_area unauffindbar: "
            f"{exc}") from exc
    if not all(main_read._in_push_area(p) and p.endswith(main_read.DOC_SUFFIX) for p in paths):
        return False
    # Fail-closed: auch bei reinem Doc-Delta muss die Liste aus K lesbar sein.
    eingang = _lade_code_eingang_docs(root)
    if weitere_code_eingang is not None:
        eingang = eingang | weitere_code_eingang()
    return paths.isdisjoint(eingang)


def _delta_ist_regulaer(repo: Path, old: str, new: str,
                        entries: Sequence[tuple[str, str, str | None]]) -> bool:
    """Jeder Eintrag „regulaer“: nur ``A``/``M``, Ziel ``100644 blob``, kein Umbenennen,
    kein Modus-Wechsel. Eine Logik fuer die Profilwahl (M0 -> K) und fuer das
    Zwischen-Delta der Landeregel (M0 -> M1, E6-2a B2)."""
    regular = True
    for status, path, renamed in entries:
        before = _git_output(repo, ["ls-tree", old, "--", path])
        after = _git_output(repo, ["ls-tree", new, "--", renamed or path])
        if renamed or status not in ("A", "M") or not after.startswith("100644 blob "):
            regular = False
        if before and after and before.split()[0] != after.split()[0]:
            regular = False
    return regular


def _ist_pdoc_delta(paths: set[str], *, regular: bool, root: Path,
                    weitere_code_eingang: Callable[[], set[str]] | None = None) -> bool:
    """Das volle PDOC-Praedikat: kein ``RENOVATION_PLAN``, jeder Eintrag regulaer, reines
    Doc-Delta ohne gelisteten Code-Eingang. `zwischen_delta_pdoc` ruft genau dieses Praedikat."""
    return (RENOVATION_PLAN_REL not in paths and regular
            and _is_doc_only_delta(paths, root=root, weitere_code_eingang=weitere_code_eingang))


def zwischen_delta_pdoc(repo: Path | str, m0: str, m1: str, *, k_root: Path | str) -> set[str]:
    """Jeder Pfad des Deltas M0 -> M1 erfuellt das volle PDOC-Praedikat, ausgewertet gegen
    ``CODE_EINGANG_DOCS`` aus K (`k_root`) **und** aus M1 (Objektspeicher von `repo`).
    Liefert die Pfade; sonst TestgateError. `repo` muss M0 und M1 enthalten.
    Leser: scripts/ci_nur_docs.py (Docs-Erkennung der GitHub-Pruefung)."""
    repo, k_root = Path(repo), Path(k_root)
    entries = _git_diff_entries(repo, m0, m1)
    paths = {p for _s, p, new in entries for p in (p, new) if p}
    regular = _delta_ist_regulaer(repo, m0, m1, entries)
    if not _ist_pdoc_delta(paths, regular=regular, root=k_root,
                           weitere_code_eingang=lambda: _lade_code_eingang_docs_aus_commit(repo, m1)):
        raise TestgateError(
            f"Zwischen-Delta {m0[:12]}..{m1[:12]} ist kein PDOC: {sorted(paths)}")
    return paths


# W-TESTGATE-ABMELDUNG-1: ein Aufruf des alten Verbs lehnt laut ab und schreibt nichts (main()).
AUSSERDIENST_ENTFERNT = (
    "testgate ausserdienst ist entfernt (W-TESTGATE-ABMELDUNG-1) — nichts geschrieben. "
    "Einen geloeschten Test meldet die Commit-Zeile `Test-entfernt: <ID oder Testdatei> | "
    "<Grund>` im letzten Absatz des Commits ab, der die Testdatei aendert; GitHub prueft "
    "sie im Testlisten-Vergleich (scripts/ci_testliste_vergleich.py).")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kalter Stern testgate — Helfer der GitHub-Pruefung ks-tests; "
                    "kein Lauf von Hand (Leser: ci_nur_docs.py, ci_teststufe.py).")
    subcommands = parser.add_subparsers(dest="verb", required=True)
    # Nur fuer die Hilfe-Liste: der Aufruf wird vor argparse abgewiesen (unten).
    subcommands.add_parser("ausserdienst", help="REMOVED (W-TESTGATE-ABMELDUNG-1): always fails; "
                                                "use the commit line `Test-entfernt: <id or file> | <reason>`")
    roh = list(sys.argv[1:] if argv is None else argv)
    if roh and roh[0] == "ausserdienst":
        # Vor argparse: jede Argument-Form scheitert gleich laut, nichts wird gelesen/geschrieben.
        print(AUSSERDIENST_ENTFERNT, file=sys.stderr)
        return 1
    parser.parse_args(argv)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
