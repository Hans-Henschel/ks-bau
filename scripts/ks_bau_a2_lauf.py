#!/usr/bin/env python3
"""A2-Messlauf (W-KSBAU-6 B′7.3, Plan E7-5/E7-6): die feste Menge, die der Workflow unter `strace` laufen laesst.

notwendigkeit: muss (Abnahme A2 des Hauptplans). Dieses Skript ist Produkt (wird nach `kalter-stern` uebernommen),
der Workflow `.github/workflows/ks-bau-a2-messung.yml` ist Haus-eigen.

Unterbefehle:
  koeder                      gibt einen Koeder-Pfad `/ks-koeder-werkstatt-<Zufall>` aus
  lauf --job mess|koeder ...  startet die feste Menge (siehe unten), nacheinander, ohne Zeitgrenze
  zugriff --pfad P            greift einmal lesend auf P zu (die Positiv-Kontrolle laeuft es unter `strace`)
  kontrolle --protokoll P --koeder K   bewertet das Protokoll der Positiv-Kontrolle: genau `Treffer: 1`, sonst Exit 2

Feste Menge (E7-6; die Hook-Aufrufe werden aus `.claude/settings.json` erzeugt, nie abgetippt):
  mess   `ks_bau_lauf_messung.py messen` (alle Proben), jeder konfigurierte Hook-Aufruf mit seinen Argumenten und
         einer Ereignis-Eingabe, `git status`, `git log -1`, die drei kleinen Tests der Messlatte, `papier_check.py`
         gegen den Beispiel-Ordner. TMPDIR/TEMP/TMP und `pytest --basetemp` liegen unter `<Beispiel>/lauf-tmp`
         (schon erlaubter Praefix; Tests legen Temp-Baeume mit Muster-Namen an).
  koeder `ks_bau_lauf_messung.py zaehler`, jeder Hook-Aufruf, `git`. Keine `--help`-Proben, keine Tests: sie
         starten Skripte, die beim Import den Papier-Ort lesen (Plan E7-6); KS_MAIN_ROOT und KS_PAPIER_ROOT zeigen
         auf den Koeder, der nie erlaubt ist.

Exit-Codes von `lauf`: 0 alle Nicht-Hook-Proben Exit 0 · 1 mindestens eine Nicht-Hook-Probe Exit != 0 · 2 nicht
startbar (semgrep fehlt, Argumente, Hook nicht startbar). Ein Hook mit Exit != 0 ist ein Befund im Ergebnis, kein
Treffer und nie ein Grund, ihn wegzulassen (PreToolUse-Hooks beenden mit Exit 2, wenn sie blockieren).
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import ks_bau_strace_auswertung as auswertung

# Wert: 1.190.0 | Quelle: PyPI-Seite https://pypi.org/pypi/semgrep/json, `info.version` = neueste Version, Dateien
# hochgeladen 2026-12-17, `requires_python` >=3.10, abgerufen 2026-12-21 | Folge: die Messlatte
# (`ks_bau_lauf_messung.py zaehler`, Art `file_wurzel_als_papier_ort`) laeuft mit dieser Version; ob sie dieselben
# Befunde meldet wie eine lokale Version, ist UNGEMESSEN (lokal ist kein semgrep installiert, `pip list` 2026-12-18;
# Messweg: erster Hosted-Lauf B′7.4). Eine andere installierte Version bricht den Lauf ab (kein stilles Weiterlaufen).
SEMGREP_VERSION = "1.190.0"
KOEDER_PRAEFIX = "/ks-koeder-werkstatt-"
JOBS = ("mess", "koeder")
# Gleichschritt mit `ks_bau_lauf_messung.SMALL_TESTS` (Test T7-18 prueft es); hier nicht importiert, damit das Skript
# nur die Standardbibliothek und den Auswerter braucht.
PYTEST_AUSWAHL = ("tests/test_ks_paths.py", "tests/test_doc_paths.py", "tests/test_cli_adapter_envelope.py")
# Beispiel-Eingaben je Hook-Ereignisart (E7-6). Eine Art ohne Eintrag ist ein lauter Fehler, nie ein Weglassen.
_BASIS_EINGABE = {"session_id": "a2-messlauf"}
EREIGNIS_EINGABE = {
    "PreToolUse": {"tool_name": "Bash", "tool_input": {"command": "git status"}},
    "Stop": {"stop_hook_active": False},
    "SessionStart": {"source": "startup"},
    "UserPromptSubmit": {"prompt": "Beispiel-Eingabe fuer den Messlauf"},
    "Notification": {"message": "Beispiel-Hinweis fuer den Messlauf"},
}
# Werkzeug je Matcher-Wort der PreToolUse-Gruppen, damit die Eingabe zur Gruppe passt.
_WERKZEUG_EINGABE = {
    "Bash": {"command": "git status"},
    "PowerShell": {"command": "git status"},
    "Edit": {"file_path": "messlauf-beispiel.txt", "old_string": "a", "new_string": "b"},
    "Write": {"file_path": "messlauf-beispiel.txt", "content": "a"},
    "MultiEdit": {"file_path": "messlauf-beispiel.txt", "edits": []},
    "Agent": {"description": "Messlauf", "prompt": "Beispiel", "subagent_type": "general-purpose"},
}


def koeder_pfad(zufall=None):
    """Koeder-Pfad `/ks-koeder-werkstatt-<Zufall>`: ein Ort, den nichts im Lauf je anfassen darf."""
    return KOEDER_PRAEFIX + (zufall if zufall is not None else secrets.token_hex(4))


def lauf_tmp(beispiel):
    """Temp-Wurzel des Mess-Jobs unter dem Beispiel-Ordner (schon erlaubter Praefix, keine neue Erlaubnis)."""
    return str(beispiel).rstrip("/\\") + "/lauf-tmp"


def _pruefe_job(job, beispiel, koeder):
    if job not in JOBS:
        raise ValueError("job muss mess oder koeder sein: %r" % (job,))
    if job == "mess" and not beispiel:
        raise ValueError("der Mess-Job braucht den Beispiel-Ordner")
    if job == "koeder" and not (koeder and koeder.startswith(KOEDER_PRAEFIX)):
        raise ValueError("der Koeder-Job braucht einen Koeder-Pfad %s<Zufall>" % KOEDER_PRAEFIX)


def umgebung(job, klon, beispiel=None, koeder=None):
    """Zusatz-Einstellungen des Jobs; Wert None = aus der geerbten Umgebung entfernen."""
    _pruefe_job(job, beispiel, koeder)
    if job == "koeder":
        return {"CLAUDE_PROJECT_DIR": klon, "KS_MAIN_ROOT": koeder, "KS_PAPIER_ROOT": koeder}
    temp = lauf_tmp(beispiel)
    return {"CLAUDE_PROJECT_DIR": klon, "KS_PAPIER_ROOT": beispiel, "KS_MAIN_ROOT": None,
            "TMPDIR": temp, "TEMP": temp, "TMP": temp}


def erlaubt_praefixe(job, klon, beispiel=None):
    """`--erlaubt` des Auswerters. Der Koeder steht nie darin."""
    if job not in JOBS:
        raise ValueError("job muss mess oder koeder sein: %r" % (job,))
    return [klon] + ([beispiel] if job == "mess" else [])


def _pre_tool_eingabe(matcher):
    """Werkzeug-Name und -Eingabe einer PreToolUse-Gruppe: das erste benannte Werkzeug des Matchers, sonst Bash."""
    for wort in (matcher or "").split("|"):
        if wort in _WERKZEUG_EINGABE:
            return wort, _WERKZEUG_EINGABE[wort]
    if matcher and matcher.replace("|", "").isalnum():
        return matcher.split("|")[0], {}
    return "Bash", _WERKZEUG_EINGABE["Bash"]


def hook_aufrufe(settings_pfad):
    """Jeder in der Einstellungs-Datei konfigurierte Hook-Aufruf -> [{ereignis, matcher, befehl, eingabe}].
    `befehl` ist der Befehl wie konfiguriert (mit Argumenten, `$CLAUDE_PROJECT_DIR` bleibt stehen);
    `eingabe` die Ereignis-Eingabe als JSON-Text. Erzeugt aus der Datei, nie abgetippt."""
    daten = json.loads(Path(settings_pfad).read_text(encoding="utf-8"))
    aufrufe = []
    for ereignis, gruppen in daten.get("hooks", {}).items():
        if ereignis not in EREIGNIS_EINGABE:
            raise ValueError("keine Beispiel-Eingabe fuer die Hook-Art %s: ergaenzen, nie weglassen" % ereignis)
        for gruppe in gruppen:
            for hook in gruppe.get("hooks", []):
                if hook.get("type") != "command":
                    raise ValueError("Hook-Typ %r in %s nicht abgedeckt" % (hook.get("type"), ereignis))
                eingabe = dict(_BASIS_EINGABE, hook_event_name=ereignis, **EREIGNIS_EINGABE[ereignis])
                if ereignis == "PreToolUse":
                    eingabe["tool_name"], eingabe["tool_input"] = _pre_tool_eingabe(gruppe.get("matcher"))
                aufrufe.append({"ereignis": ereignis, "matcher": gruppe.get("matcher"),
                                "befehl": hook["command"], "eingabe": json.dumps(eingabe, ensure_ascii=True)})
    return aufrufe


def proben(job, klon, beispiel=None, koeder=None, python=None, settings=None):
    """Die feste Menge des Jobs, in Lauf-Reihenfolge: [{name, art, argv, cwd, eingabe, ereignis}].
    Die Hook-Aufrufe stammen aus `settings` (Vorgabe: `.claude/settings.json` im Klon)."""
    _pruefe_job(job, beispiel, koeder)
    python = python or sys.executable
    skripte = str(Path(klon) / "scripts")

    def probe(name, art, argv, **mehr):
        return dict({"name": name, "art": art, "argv": argv, "cwd": klon, "eingabe": None, "ereignis": None}, **mehr)

    messlatte = str(Path(skripte) / "ks_bau_lauf_messung.py")
    liste = [probe("messen", "messlatte", [python, messlatte, "messen", "--repo-root", klon]) if job == "mess"
             else probe("zaehler", "messlatte", [python, messlatte, "zaehler", "--wurzel", klon])]
    for nr, hook in enumerate(hook_aufrufe(settings or Path(klon) / ".claude" / "settings.json"), 1):
        liste.append(probe("hook-%02d-%s" % (nr, hook["ereignis"]), "hook", ["bash", "-c", hook["befehl"]],
                           eingabe=hook["eingabe"], ereignis=hook["ereignis"]))
    # --no-optional-locks: lesender Aufruf nimmt keine Index-Sperre (Wächter tests/test_git_ohne_sperre.py)
    liste.append(probe("git-status", "git", ["git", "--no-optional-locks", "status", "--short"]))
    liste.append(probe("git-log", "git", ["git", "log", "-1", "--format=%H"]))
    if job == "mess":
        basis = lauf_tmp(beispiel) + "/pytest"
        liste.append(probe("pytest", "pytest", [python, "-m", "pytest", "-q", "--basetemp", basis,
                                                *[str(Path(klon) / p) for p in PYTEST_AUSWAHL]]))
        liste.append(probe("papier_check", "papier_check", [python, str(Path(skripte) / "papier_check.py")]))
    return liste


def semgrep_pruefen(which=shutil.which, run=subprocess.run):
    """None, wenn `semgrep --version` die festgelegte Version nennt; sonst der Fehlertext (nie still gruen)."""
    programm = which("semgrep")
    if not programm:
        return "semgrep fehlt: nicht auf PATH (Messabhaengigkeit; pip install semgrep==%s)" % SEMGREP_VERSION
    try:
        antwort = run([programm, "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    except OSError as exc:
        return "semgrep fehlt: `semgrep --version` nicht startbar: %s" % exc
    if antwort.returncode != 0:
        return "semgrep fehlt: `semgrep --version` antwortet nicht (Exit %s)" % antwort.returncode
    if SEMGREP_VERSION not in (antwort.stdout or "").split():
        return ("semgrep fehlt in der festgelegten Version: installiert %r, verlangt %s"
                % ((antwort.stdout or "").strip(), SEMGREP_VERSION))
    return None


def _starte(probe, env):
    """Systemgrenze: startet eine Probe, Standardausgabe wird durchgereicht; gibt den Exit-Code zurueck."""
    lauf = subprocess.run(probe["argv"], input=probe["eingabe"], text=True, env=env, cwd=probe["cwd"],
                          stdin=None if probe["eingabe"] is not None else subprocess.DEVNULL)
    return lauf.returncode


def lauf(job, klon, *, beispiel=None, koeder=None, runner=None, ergebnis=None, semgrep_pruefer=semgrep_pruefen,
         settings=None):
    """Fuehrt die feste Menge aus. Prueft zuerst semgrep; ohne semgrep startet keine Probe."""
    runner = runner or _starte
    fehler = semgrep_pruefer()
    if fehler:
        print("ABBRUCH: %s" % fehler, file=sys.stderr)
        return 2
    try:
        zusatz = umgebung(job, klon, beispiel=beispiel, koeder=koeder)
        menge = proben(job, klon, beispiel=beispiel, koeder=koeder, settings=settings)
    except (ValueError, OSError) as exc:
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        return 2
    env = {k: v for k, v in os.environ.items()}
    for name, wert in zusatz.items():
        if wert is None:
            env.pop(name, None)
        else:
            env[name] = wert
    if job == "mess":
        Path(lauf_tmp(beispiel)).mkdir(parents=True, exist_ok=True)
    zeilen, code = [], 0
    for probe in menge:
        try:
            rc = runner(probe, env)
        except OSError as exc:
            print("ABBRUCH: Probe %s nicht startbar: %s" % (probe["name"], exc), file=sys.stderr)
            return 2
        zeilen.append({"name": probe["name"], "art": probe["art"], "exit": rc})
        if rc != 0 and probe["art"] == "hook":
            print("Befund: Hook %s (%s) endete mit Exit %s" % (probe["name"], probe["argv"][-1], rc))
        elif rc != 0:
            print("Befund: Probe %s endete mit Exit %s" % (probe["name"], rc))
            code = 1
    if ergebnis:
        Path(ergebnis).write_text(json.dumps({"job": job, "proben": zeilen, "exit": code}, ensure_ascii=True,
                                             indent=1) + "\n", encoding="utf-8")
    print("Messlauf %s: %d Proben, Exit %d" % (job, len(zeilen), code))
    return code


def kontrolle_zeilen(koeder):
    """Protokoll-Zeilen eines absichtlichen Zugriffs auf den Koeder-Pfad (Form wie `strace -f -y -e trace=%file`)."""
    return ['4711 openat(AT_FDCWD</>, "%s/positivkontrolle", O_RDONLY|O_CLOEXEC) = -1 ENOENT '
            '(No such file or directory)' % koeder]


def kontrolle_bewerten(protokoll, koeder, erlaubt=()):
    """(Exit, Text): 0 nur bei genau einem Treffer (Exit 1 des Auswerters) ohne nicht auswertbare Zeilen."""
    with Path(protokoll).open(encoding="utf-8", errors="surrogateescape") as strom:
        erg = auswertung.auswerten(strom, list(erlaubt), auswertung.STANDARD_MUSTER, koeder)
    text = "Treffer: %d; nicht auswertbar: %d; Exit: %d" % (
        len(erg["treffer"]), len(erg["nicht_auswertbar"]), erg["exit_code"])
    if len(erg["treffer"]) == 1 and not erg["nicht_auswertbar"] and erg["exit_code"] == 1:
        return 0, text
    return 2, "Positiv-Kontrolle fehlgeschlagen (erwartet: Treffer: 1; nicht auswertbar: 0; Exit: 1): " + text


def main(argv=None, runner=None, semgrep_pruefer=semgrep_pruefen):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="aktion", required=True)
    sub.add_parser("koeder", help="Koeder-Pfad ausgeben")
    lauf_p = sub.add_parser("lauf", help="feste Menge ausfuehren")
    lauf_p.add_argument("--job", required=True, choices=JOBS)
    lauf_p.add_argument("--klon", required=True, help="frischer Klon von ks-bau main")
    lauf_p.add_argument("--beispiel", help="Beispiel-Ordner mit Probe-Papieren (Mess-Job)")
    lauf_p.add_argument("--koeder", help="Koeder-Pfad (Koeder-Job)")
    lauf_p.add_argument("--ergebnis", help="Ergebnis-JSON ablegen")
    zugriff = sub.add_parser("zugriff", help="einmal lesend auf einen Pfad zugreifen (Positiv-Kontrolle)")
    zugriff.add_argument("--pfad", required=True)
    kontrolle = sub.add_parser("kontrolle", help="Protokoll der Positiv-Kontrolle bewerten")
    kontrolle.add_argument("--protokoll", required=True, type=Path)
    kontrolle.add_argument("--koeder", required=True)
    kontrolle.add_argument("--erlaubt", action="append", default=[])
    args = parser.parse_args(argv)
    if args.aktion == "koeder":
        print(koeder_pfad())
        return 0
    if args.aktion == "zugriff":
        try:
            with open(args.pfad, "rb"):
                pass
        except OSError:
            pass                                    # der Zugriff selbst ist die Messung, nicht sein Ausgang
        return 0
    if args.aktion == "kontrolle":
        code, text = kontrolle_bewerten(args.protokoll, args.koeder, args.erlaubt)
        print(text)
        return code
    return lauf(args.job, args.klon, beispiel=args.beispiel, koeder=args.koeder, runner=runner,
                ergebnis=args.ergebnis, semgrep_pruefer=semgrep_pruefer)


if __name__ == "__main__":
    raise SystemExit(main())
