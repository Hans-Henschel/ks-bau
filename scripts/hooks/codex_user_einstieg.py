#!/usr/bin/env python3
"""SYS-OPENHANDS-01 E7.12a-2 - Einstieg fuer die KS-Haken in Codex' System-Datei.

ANLASS: Codex 0.172 fuehrt Projekt-Haken nur nach Freigabe aus; die Freigabe haengt am absoluten Pfad
der hooks.json, und die Ticket-Ordner unter `Bau_System.worktrees/<nr>` sind nie freigegeben. Die
KS-Haken stehen deshalb in `%ProgramData%/OpenAI/Codex/hooks.json` (seit T6109 E5) und rufen je Ereignis
dieses Skript. Rueckweg: dort den KS-Eintrag entfernen oder die Sicherungskopie zuruecklegen. Es startet NUR im Bau-System das passende vorhandene Anlasser-Skript; ausserhalb bleibt
es still (Exit 0, keine Ausgabe), damit fremde Codex-Projekte nichts merken.

BELEG (Doku https://learn.chatgpt.com/docs/hooks, Abruf 2026-11-29): Benutzer- und Projekt-Haken
laufen beide ("Matching hooks from multiple files all run"), deshalb ist die Projekt-Datei
`.codex/hooks.json` leer; Exit 0 ohne Ausgabe ist Erfolg, Exit 2 blockiert PreToolUse/UserPromptSubmit,
Stop verlangt bei Exit 0 leeres Stdout oder JSON. Dieses Skript entscheidet nichts: es reicht stdin,
stdout, stderr und den Exit-Code des Ziel-Skripts unveraendert durch (keine eigene Prueflogik).

BAU-SYSTEM-BEDINGUNG: Der Sitzungs-`cwd` (aus dem stdin-JSON, sonst Prozess-cwd) ergibt per
`git rev-parse --show-toplevel` / `--git-common-dir` ein gemeinsames Git-Verzeichnis; nur wenn es dem
 des eigenen Ordners, Hauptordners oder ks-bau-Klons gleicht, laeuft das Ziel. So deckt ein Eintrag Hauptordner UND alle
Ticket-Worktrees ab, fremde Repos und Nicht-Git-Ordner bleiben still.

ZIEL-TABELLE (kanonische Liste, Quelle .codex/hooks.json vor E7.12a-2):
  gate            -> python scripts/hooks/codex_gate_adapter.py
  helferstart     -> bash   scripts/hooks/helferstart_erinnerung.sh --werkzeug codex
  wieder          -> bash   scripts/hooks/wieder_melder.sh --werkzeug codex
  nachzug-start   -> bash   scripts/hooks/nachzug_melder.sh --start
  nachzug         -> bash   scripts/hooks/nachzug_melder.sh
  nachzug-abruf   -> bash   scripts/hooks/nachzug_melder.sh --abruf
  nachzug-stop    -> bash   scripts/hooks/nachzug_melder.sh --stop
  nachzug-bericht -> bash   scripts/hooks/nachzug_melder.sh --bericht
  selbstanklage   -> bash   scripts/hooks/selbstanklage_waechter.sh
  disziplin       -> python scripts/hooks/disziplin_melder.py

Das Ziel-Skript kommt IMMER aus dem Toplevel des Sitzungs-Ordners, damit ein Ticket-Zweig seine eigene
Fassung nutzt. Fehlt Ziel-Skript oder bash: still Exit 0 und eine Zeile auf stderr (fail-open wie die
Anlasser). Keine Zeitgrenze hier; die Zeitgrenze traegt Codex je Eintrag (timeout-Feld der hooks.json).

BASH-WAHL: dieselbe Aufloesung wie `tests/test_codex_disziplin_adapter.py` (`_bash`): `KS_TEST_BASH`,
dann Git-bash unter `C:\\Program Files\\Git\\...`, dann `shutil.which("bash")` - der WSL-Starter
`C:\\Windows\\System32\\bash.exe` ist ausgeschlossen (er sieht das G:-Laufwerk nicht).
KIND-UMGEBUNG: `CLAUDE_PROJECT_DIR` wird auf den Toplevel der Sitzung gesetzt; die Anlasser lesen es
zuerst und wuerden sonst eine geerbte, fremde Sitzung sehen. `KS_HAKEN_WERKZEUG=codex` nennt den Anschluss fuer
die Messzeile von `nachzug.py --bericht` (#5594).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Ziel-Tabelle: Name -> (Art, Skript relativ zum Toplevel, Argumente). Siehe Modul-Docstring.
ZIELE = {
    "gate": ("python", "scripts/hooks/codex_gate_adapter.py", ()),
    "marke": ("python", "scripts/hooks/absender_marke_adapter.py", ("--werkzeug", "codex")),
    "helferstart": ("bash", "scripts/hooks/helferstart_erinnerung.sh", ("--werkzeug", "codex")),
    "wieder": ("bash", "scripts/hooks/wieder_melder.sh", ("--werkzeug", "codex")),
    "nachzug-start": ("bash", "scripts/hooks/nachzug_melder.sh", ("--start",)),
    "nachzug": ("bash", "scripts/hooks/nachzug_melder.sh", ()),
    "nachzug-abruf": ("bash", "scripts/hooks/nachzug_melder.sh", ("--abruf",)),
    "nachzug-stop": ("bash", "scripts/hooks/nachzug_melder.sh", ("--stop",)),
    "nachzug-bericht": ("bash", "scripts/hooks/nachzug_melder.sh", ("--bericht",)),
    "selbstanklage": ("bash", "scripts/hooks/selbstanklage_waechter.sh", ()),
    "disziplin": ("python", "scripts/hooks/disziplin_melder.py", ()),
}

# Der eigene Bau-System-Ordner (Skript liegt in <ordner>/scripts/hooks/); sein gemeinsames
# Git-Verzeichnis ist der Massstab fuer "Bau-System". Nicht hart kodiert (Worktree-fest).
EIGEN_ORDNER = Path(__file__).resolve().parents[2]


def _cwd(rohdaten):
    """Sitzungs-cwd aus dem stdin-JSON, sonst Prozess-cwd (Feldname `cwd`, Codex-Doku 2026-11-29)."""
    try:
        daten = json.loads(rohdaten.decode("utf-8", errors="replace"))
    except Exception:
        return Path(os.getcwd())
    if isinstance(daten, dict):
        wert = daten.get("cwd")
        if isinstance(wert, str) and wert.strip():
            return Path(wert)
    return Path(os.getcwd())


def _bash():
    """bash ohne WSL-Starter; Aufloesung wie `tests/test_codex_disziplin_adapter.py` `_bash`.

    `C:\\Windows\\System32\\bash.exe` ist der WSL-Starter und sieht das G:-Laufwerk nicht; er wird
    verworfen. `KS_TEST_BASH` ist die Test-Naht der Repo-Tests, keine eigene neue Suche.
    """
    kandidaten = [os.environ.get("KS_TEST_BASH"),
                  r"C:\Program Files\Git\bin\bash.exe",
                  r"C:\Program Files\Git\usr\bin\bash.exe",
                  shutil.which("bash")]
    for kandidat in kandidaten:
        if kandidat and os.path.isfile(kandidat) and "system32" not in kandidat.casefold():
            return kandidat
    return None


def _git_pfad(basis, *argumente):
    """Pfad-Ausgabe eines `git -C basis ...`-Aufrufs (aufgeloest), None bei Fehler/leer."""
    try:
        p = subprocess.run(["git", "-C", str(basis), *argumente], capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    except Exception:
        return None
    if p.returncode != 0:
        return None
    wert = p.stdout.strip()
    if not wert:
        return None
    pfad = Path(wert)
    if not pfad.is_absolute():
        pfad = Path(basis) / pfad
    try:
        return pfad.resolve()
    except OSError:
        return None


def _erlaubte_git_verzeichnisse():
    """E15: eigene Quelle, Hauptordner und Werkzeug-Klon als echte Repo-Wurzeln."""
    skripte = str(EIGEN_ORDNER / "scripts")
    if skripte not in sys.path:
        sys.path.insert(0, skripte)
    import wurzeln
    orte = wurzeln.systemorte()
    klon = wurzeln.code_grundkopie(orte.fremd_ordner)      # Regel alt/neu an einer Stelle
    kandidaten = (EIGEN_ORDNER, Path(orte.hauptordner), Path(klon))
    # Git sucht sonst im Elternordner weiter und erlaubte damit ein fremdes Repo.
    return {pfad for ort in kandidaten if ort.is_dir()
            if _git_pfad(ort, "rev-parse", "--show-toplevel") == ort.resolve()
            if (pfad := _git_pfad(ort, "rev-parse", "--git-common-dir")) is not None}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ZIELE:
        ziel = sys.argv[1] if len(sys.argv) > 1 else ""
        sys.stderr.write("KS-Codex-Einstieg: unbekanntes Ziel %r - nichts gestartet\n" % ziel)
        return 0
    ziel = sys.argv[1]

    rohdaten = sys.stdin.buffer.read()
    cwd = _cwd(rohdaten)

    # Nur die drei ausdruecklich erlaubten Repos, nie ein fremdes Repo.
    toplevel = _git_pfad(cwd, "rev-parse", "--show-toplevel")
    gemeinsam = _git_pfad(cwd, "rev-parse", "--git-common-dir")
    eigen_gemeinsam = _git_pfad(EIGEN_ORDNER, "rev-parse", "--git-common-dir")
    if toplevel is None or gemeinsam is None:
        return 0  # Nicht-Git bleibt still, ohne Orts-Aufloesung.
    if gemeinsam != eigen_gemeinsam and gemeinsam not in _erlaubte_git_verzeichnisse():
        return 0  # kein Git, fremdes Repo, Fehler: still durchlassen

    art, skript_rel, argumente = ZIELE[ziel]
    skript = toplevel / skript_rel
    if not skript.is_file():
        sys.stderr.write("KS-Codex-Einstieg: Ziel-Skript fehlt (%s) - still durchgelassen\n" % skript)
        return 0

    if art == "python":
        programm = sys.executable
    else:
        programm = _bash()
        if not programm:
            sys.stderr.write("KS-Codex-Einstieg: bash nicht gefunden - still durchgelassen\n")
            return 0

    # Die Anlasser lesen `CLAUDE_PROJECT_DIR` zuerst; eine geerbte fremde Sitzung darf nicht gelten.
    umgebung = dict(os.environ)
    umgebung["CLAUDE_PROJECT_DIR"] = str(toplevel)
    umgebung["KS_HAKEN_WERKZEUG"] = "codex"

    p = subprocess.run([programm, str(skript), *argumente], input=rohdaten,
                       capture_output=True, cwd=str(toplevel), env=umgebung,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    sys.stdout.buffer.write(p.stdout)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(p.stderr)
    sys.stderr.buffer.flush()
    return p.returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as fehler:  # fail-open wie die Anlasser: ein Einstiegs-Fehler stoert nie
        try:
            sys.stderr.write("KS-Codex-Einstieg: Ausfall (%s) - still durchgelassen\n" % fehler)
        except Exception:
            pass
        sys.exit(0)
