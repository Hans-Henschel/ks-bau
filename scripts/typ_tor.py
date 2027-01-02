"""Typpruefung zweier Kernskripte; Altfehler nur auf ausdruecklichen Handaufruf nachziehen."""
from collections import Counter
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

WURZEL = Path(__file__).resolve().parents[1]
if str(WURZEL) not in sys.path:
    sys.path.insert(0, str(WURZEL))
if str(WURZEL / "scripts") not in sys.path:
    sys.path.insert(0, str(WURZEL / "scripts"))

from start_hilfe import verborgen_kwargs  # noqa: E402
NACHZUG = "KS_TYP_NACHZIEHEN=1 python -m pre_commit run typ-tor --hook-stage manual --files scripts/gegencheck.py"


def main() -> int:
    """Fehler des Werkzeugs und des Altfehler-Vergleichs bleiben rot."""
    modus = os.environ.get("KS_TYP_NACHZIEHEN")
    if modus not in (None, "1", "alles"):
        print("Typpruefung: KS_TYP_NACHZIEHEN muss 1 oder alles sein (oder ungesetzt).", file=sys.stderr)
        return 2
    nachziehen = modus is not None
    if nachziehen and (os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS")):
        print("Typpruefung: Listen-Nachzug ist im PR/CI verboten.", file=sys.stderr)
        return 2
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    # Ausserhalb des Git-Baums: .mypy_cache ist hier nicht ignoriert.
    cache = Path(tempfile.gettempdir()) / "ks-typ-tor" / hashlib.sha256(str(WURZEL).encode()).hexdigest()
    optionen = dict(cwd=WURZEL / "scripts", env=env, encoding="utf-8", capture_output=True)
    try:
        mypy = subprocess.run(
            [sys.executable, "-m", "mypy", "--no-color-output", "--check-untyped-defs", "--follow-imports=silent",
             "--ignore-missing-imports", "--python-version", "3.12", "--platform", "win32",
             "--cache-dir", str(cache), "gegencheck.py", "ticket_sitzung.py"],
            stdin=subprocess.DEVNULL, **optionen, **verborgen_kwargs(),
        )
        schluss = re.search(r"^(?:Found [1-9][0-9]* errors?\b[^\n]*|Success:[^\n]*)\s*\Z", mypy.stdout, re.MULTILINE)
        if mypy.returncode not in (0, 1) or schluss is None:
            print(mypy.stdout, end="")
            print(mypy.stderr, end="", file=sys.stderr)
            print(f"Typpruefung: mypy abgebrochen oder ohne Schlusszeile (Exit {mypy.returncode}); Werkzeug reparieren.", file=sys.stderr)
            return 2
        print(mypy.stderr, end="", file=sys.stderr)
        liste = WURZEL / "config" / "typ_altfehler.txt"
        if not liste.is_file():
            print("Typpruefung: Altfehler-Liste fehlt; versionierte Liste wiederherstellen.", file=sys.stderr)
            return 2
        alt = liste.read_text(encoding="utf-8")
        if nachziehen:
            # Die alte Liste bleibt bis zum vollstaendigen Vergleich unberuehrt.
            if any(not re.fullmatch(r".+:[0-9]+: (?:error|note): .+", zeile) for zeile in alt.splitlines() if zeile):
                print("Typpruefung: Altfehler-Liste ist ungueltig; Liste reparieren.", file=sys.stderr)
                return 2
            with tempfile.TemporaryDirectory(dir=liste.parent) as temp:
                kandidat = Path(temp) / "altfehler.txt"
                sync = subprocess.run(
                    [sys.executable, "-m", "mypy_baseline", "sync", "--baseline-path", str(kandidat),
                     "--sort-baseline", "--no-colors"],
                    input=mypy.stdout, **optionen, **verborgen_kwargs(),
                )
                print(sync.stdout, end="")
                print(sync.stderr, end="", file=sys.stderr)
                if sync.returncode != 0:
                    print("Typpruefung: Listen-Nachzug fehlgeschlagen; Liste bleibt unveraendert.", file=sys.stderr)
                    return sync.returncode
                neu = kandidat.read_text(encoding="utf-8")
                aufnahmen = Counter(z for z in neu.splitlines() if z.strip()) - Counter(z for z in alt.splitlines() if z.strip())
                if aufnahmen:
                    for zeile in sorted(aufnahmen.elements()):
                        print(f"Typpruefung: Neuer Eintrag: {zeile}", file=sys.stderr)
                    if modus != "alles":
                        print("Typpruefung: Neue Fehler beheben; Nachzug abgebrochen, Liste unveraendert.", file=sys.stderr)
                        return 1
                    print("Typpruefung: Ausdrueckliche Aufnahme aller neuen Eintraege (Versions-Hebung).", file=sys.stderr)
                os.replace(kandidat, liste)
                print('Typpruefung: Liste nachgezogen, pre-commit zeigt hier "Failed", weil sich die Datei geaendert hat; jetzt ohne Variable erneut laufen lassen.')
                return 0
        vergleich = subprocess.run(
            [sys.executable, "-m", "mypy_baseline", "filter",
             "--baseline-path", str(liste),
             "--sort-baseline", "--no-colors"],
            input=mypy.stdout, **optionen, **verborgen_kwargs(),
        )
    except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
        print(f"Typpruefung: Werkzeug konnte nicht ausgefuehrt werden: {exc}", file=sys.stderr)
        return 2
    print(vergleich.stdout, end="")
    print(vergleich.stderr, end="", file=sys.stderr)
    if vergleich.returncode:
        neue = re.search(r"^\s*new: ([0-9]+)\s*$", vergleich.stdout, re.MULTILINE)
        behobene = re.search(r"^\s*fixed: ([0-9]+)\s*$", vergleich.stdout, re.MULTILINE)
        if neue and int(neue[1]):
            print("Typpruefung: Neue Fehler beheben; kein Listen-Nachzug.", file=sys.stderr)
        elif neue and behobene and int(behobene[1]):
            print(f"Typpruefung: Behobene Altfehler aus der Liste entfernen.\nIm Ticket-Ordner (Git Bash): {NACHZUG}", file=sys.stderr)
        else:
            print("Typpruefung: Altfehler-Vergleich fehlgeschlagen; Werkzeug und Liste pruefen.", file=sys.stderr)
    return vergleich.returncode


if __name__ == "__main__":
    raise SystemExit(main())
