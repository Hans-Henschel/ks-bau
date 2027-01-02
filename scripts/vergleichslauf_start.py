#!/usr/bin/env python3
"""G4d: frischer Vergleichslauf-Export ohne Quell-Historie oder Remote.

Abhaengigkeiten: Standardbibliothek und git (G2-Bestandsabgleich).
Nur neue Lauf-Ordner werden beschrieben; Quell-Repo und os.environ bleiben
unveraendert. Keine Laufzeitgrenze: es gibt keinen belegten Stoppuhr-Schaden.
B-Ausnahmen: Versuchsplan Abschnitt 6 / G4-Schnittstelle im Beispiel-Test.
"""
import argparse
import io
import json
import os
import shutil
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

from start_hilfe import verborgen_kwargs

B_AUSSCHLUSS = frozenset({"AGENTS.md", "regeln", ".claude", ".codex",
                          ".opencode", ".pi", ".mcp.json", "agents", "Uebergabe.md"})


def lauf_umgebung(env=None):
    """Entfernt nur PATH-Eintraege, die gh anbieten, aus einer Umgebungskopie.

    Konsequenz des vorgeschriebenen PATH-Beschnitts: andere Programme im selben
    Verzeichnis sind im Kind ebenfalls nicht mehr per PATH aufloesbar. Dies ist
    keine Sandbox gegen absolute Pfade oder nachtraegliche PATH-Aenderungen.
    """
    kopie = dict(os.environ if env is None else env)
    behalten = []
    for eintrag in kopie.get("PATH", "").split(os.pathsep):
        ordner = eintrag.strip('"') or os.curdir
        # Auch gh.cmd/gh.exe erkennen, wenn PATHEXT auf dem Host anders ist.
        hat_gh = any((Path(ordner) / name).is_file()
                     for name in ("gh", "gh.exe", "gh.cmd", "gh.bat", "gh.com"))
        if not hat_gh and shutil.which("gh", path=ordner) is None:
            behalten.append(eintrag)
    kopie["PATH"] = os.pathsep.join(behalten)
    return kopie


def _git(cwd, *args, env):
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True,
                          capture_output=True, **verborgen_kwargs()).stdout


def baue_lauf_ordner(quelle_repo, eltern_commit, lauf_wurzel, variante, aufgabe_text):
    if variante not in {"A", "B"}:
        raise ValueError("Variante muss A oder B sein")
    quelle = Path(quelle_repo).resolve()
    wurzel = Path(lauf_wurzel).resolve()
    if wurzel == quelle or quelle in wurzel.parents:
        raise ValueError("Lauf-Ordner muss ausserhalb des Quell-Repos liegen")
    if not isinstance(aufgabe_text, str):
        raise TypeError("aufgabe_text muss Text sein")
    # Kein Einfluss geerbter Git-Repository-/Index-/Template-Variablen, keine
    # globalen Hooks, Signaturen oder Include-Verweise im Anfangs-Repository.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_ATTR_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
               GIT_AUTHOR_NAME="Vergleichslauf", GIT_AUTHOR_EMAIL="lauf@example.invalid",
               GIT_COMMITTER_NAME="Vergleichslauf", GIT_COMMITTER_EMAIL="lauf@example.invalid")
    # rev-parse prueft auf einen wirklichen Commit; --end-of-options verhindert
    # dass ein uebergebenes Ref als Option interpretiert wird.
    sha = _git(quelle, "rev-parse", "--verify", "--end-of-options",
               str(eltern_commit) + "^{commit}", env=env).decode("ascii").strip()
    archiv = _git(quelle, "archive", "--format=tar", sha, env=env)
    # Erst pruefen, dann schreiben. Bestehende Laeufe nie ueberschreiben/raeumen.
    with tarfile.open(fileobj=io.BytesIO(archiv), mode="r:") as tar:
        mitglieder = []
        for member in tar.getmembers():
            pfad = PurePosixPath(member.name)
            if pfad.is_absolute() or ".." in pfad.parts or ".git" in pfad.parts:
                raise ValueError("Unsicherer Archivpfad: " + member.name)
            if variante == "B" and pfad.parts[0] in B_AUSSCHLUSS:
                continue
            # Symlinks koennen aus dem isolierten Export herausweisen; keine
            # stillen Reparaturen oder Kopien ihrer externen Ziele.
            if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                raise ValueError("Nicht isolierbarer Archiveintrag: " + member.name)
            mitglieder.append(member)
        wurzel.mkdir(parents=True, exist_ok=False)
        arbeit, messung = wurzel / "arbeit", wurzel / "messung"
        arbeit.mkdir()
        messung.mkdir()
        tar.extractall(arbeit, members=mitglieder, filter="data")
    (arbeit / "AUFGABE.md").write_text(aufgabe_text + "\n", encoding="utf-8")
    _git(arbeit, "init", "-q", "--template=", env=env)
    _git(arbeit, "add", "-A", env=env)
    _git(arbeit, "-c", "core.hooksPath=", "-c", "commit.gpgsign=false",
         "commit", "-q", "-m", "Anfang des isolierten Vergleichslaufs", env=env)
    anfang = _git(arbeit, "rev-parse", "HEAD", env=env).decode("ascii").strip()
    return {"arbeit": arbeit, "messung": messung, "anfangs_commit": anfang}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quelle-repo", required=True)
    parser.add_argument("--eltern-commit", required=True)
    parser.add_argument("--lauf-wurzel", required=True)
    parser.add_argument("--variante", choices=("A", "B"), required=True)
    parser.add_argument("--aufgabe", required=True, help="Aufgabentext, kein Dateipfad")
    args = parser.parse_args(argv)
    ergebnis = baue_lauf_ordner(args.quelle_repo, args.eltern_commit,
                                args.lauf_wurzel, args.variante, args.aufgabe)
    print(json.dumps(ergebnis, default=str, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
