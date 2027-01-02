#!/usr/bin/env python3
"""T6109 E4 - Regel-Melder in die persoenlichen Claude-Einstellungen eintragen.

Ziele: `~/.claude/settings.json` (fehlt sie, wird sie mit nur diesem Eintrag angelegt) und jede VORHANDENE
`%APPDATA%/orca/claude-profiles/*/home/settings.json`. Der Eintrag wird woertlich aus der eigenen
`.claude/settings.json` gelesen: Claude fuehrt nur wortgleiche Haken-Zeilen aus zwei Dateien einmal aus
(gemessen 2026-12-31). Fehlt er dort oder steht er nicht genau einmal: Exit 2.

Vorgabe Trockenlauf (laeuft ueberall). `--schreiben` nur aus dem Werkzeug-Klon selbst (kein Ticket-Ordner des
Klons) und mit gesetztem `KS_SYSTEM_ORT` (sonst Exit 2, nichts geschrieben); es schreibt nur bei Aenderung,
vorher Sicherungskopie neben der Datei.
Als Melder gilt nur ein Befehl, der das Skript startet oder die bekannte Projekt-Zeile ist; ein Befehl, der den
Pfad nur enthaelt, bleibt stehen.
Ein anderer oder mehrfacher Melder-Eintrag wird durch genau den richtigen ersetzt (eigene Gruppe am Ende
von `UserPromptSubmit`); alle anderen Eintraege und Schluessel bleiben. Unlesbar, kein JSON oder fremde
Form: diese Datei bleibt unberuehrt, die anderen laufen weiter, Exit 2.
Ausgaben nennen nur Gattung und Zahl, nie Inhalt, Profil-Kennung oder vollen Pfad.
Fehlt die Datei nach einem gescheiterten Schreiben, kommt sie aus der Sicherung zurueck.
Rueckweg: die Sicherungskopie `settings.json.ks-sicherung-<Zeit>` zuruecklegen.
Selbsttest: tests/test_claude_haken_einrichten.py
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sys
from pathlib import Path

from codex_haken_einrichten import (PROJEKT, _form_ok, _gleicher_ordner, _kaputt_dateien, _klon_aufruf,
                                    _nach_fehlschlag, _neuer_text, _schreibprobe, _sicherung, _vorhanden,
                                    _werkzeug_klon, atomic_write_text, hauptordner)

SKRIPT_MARKE = "scripts/hooks/disziplin_melder.sh"
EREIGNIS = "UserPromptSubmit"
PROJEKT_DATEI = PROJEKT / ".claude" / "settings.json"


_SKRIPT_PFAD = r"(?:[^\s;|&]*/)?" + re.escape(SKRIPT_MARKE)
# Die Projekt-Zeile (heutige mit zwei Klon-Orten, vorige mit einem) ohne Anfuehrungszeichen und mit einfachen
# Leerzeichen (auch abweichende eigene Fassungen).
_BEKANNTE_ZEILE = re.compile(r"f=%s ?; ?(?:\[ -f \$f \] ?\|\| ?f=%s ?; ?){1,2}\[ ! -f \$f \] ?\|\| ?bash \$f"
                             % (_SKRIPT_PFAD, _SKRIPT_PFAD))
_WORT = re.compile(r"""(?:"[^"]*"|'[^']*'|[^\s"'])+""")


def _ist_melder(haken):
    """True nur, wenn der Befehl das Melder-Skript startet oder die bekannte Zeile ist; im Zweifel False."""
    befehl = str(haken.get("command", "")).replace("\\", "/")
    if _BEKANNTE_ZEILE.fullmatch(" ".join(befehl.replace('"', "").split())):
        return True
    befehl = re.sub(r"\s*\|\|\s*(?:exit 0|true)$", "", befehl.strip())
    if befehl.count('"') % 2 or "\n" in befehl:
        return False
    worte = _WORT.findall(befehl)
    if len(worte) > 1 and re.fullmatch(r"(?:.*/)?(?:bash|sh)(?:\.exe)?", worte[0].strip("\"'"), re.IGNORECASE):
        worte = worte[1:]
        while len(worte) > 1 and re.fullmatch(r"-[elux]+", worte[0]):
            worte = worte[1:]
    if len(worte) != 1:
        return False
    pfad = worte[0].strip("\"'")
    return pfad == SKRIPT_MARKE or pfad.endswith("/" + SKRIPT_MARKE)


def _funde(hooks):
    return [(ereignis, haken) for ereignis, gruppen in hooks.items() for gruppe in gruppen
            for haken in gruppe.get("hooks", []) if _ist_melder(haken)]


def projekt_eintrag():
    """Der eine Melder-Eintrag der Projekt-Datei; None, wenn er fehlt, mehrfach steht oder nicht lesbar ist."""
    try:
        hooks = json.loads(PROJEKT_DATEI.read_text(encoding="utf-8"))["hooks"]
        funde = _funde(hooks) if _form_ok(hooks) else []
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if len(funde) != 1 or funde[0][0] != EREIGNIS:
        return None
    return funde[0][1]


def setze_eintrag(daten, eintrag):
    """Aendert `daten` so, dass genau `eintrag` als Melder steht; False, wenn das schon so ist."""
    hooks = daten.setdefault("hooks", {})
    if _funde(hooks) == [(EREIGNIS, eintrag)]:
        return False
    for ereignis in list(hooks):
        behalten = []
        for gruppe in hooks[ereignis]:
            alle = gruppe.get("hooks", [])
            rest = [h for h in alle if not _ist_melder(h)]
            if len(rest) == len(alle):
                behalten.append(gruppe)
            elif rest:
                behalten.append({**gruppe, "hooks": rest})
        hooks[ereignis] = behalten
    hooks.setdefault(EREIGNIS, []).append({"hooks": [eintrag]})
    return True


def ziele(env, gesperrt):
    """[(pfad, gattung)]; nicht lesbare Profile landen als (gattung, Typname) in `gesperrt`."""
    gefunden = []
    heim = env.get("USERPROFILE") or env.get("HOME")
    if heim:
        gefunden.append((Path(heim) / ".claude" / "settings.json", "Claude-Benutzer"))
    else:
        gesperrt.append(("Claude-Benutzer", "Benutzer-Ordner unbekannt"))
    if not env.get("APPDATA"):
        return gefunden
    profile = Path(env["APPDATA"]) / "orca" / "claude-profiles"
    try:
        namen = sorted(os.listdir(profile))
    except (FileNotFoundError, NotADirectoryError):
        return gefunden
    except OSError as fehler:
        gesperrt.append(("Orca-Profil", type(fehler).__name__))
        return gefunden
    for name in namen:
        datei = profile / name / "home" / "settings.json"
        try:
            if _vorhanden(datei):
                gefunden.append((datei, "Orca-Profil"))
        except OSError as fehler:
            gesperrt.append(("Orca-Profil", type(fehler).__name__))
    return gefunden


def _richte_ein(pfad, name, eintrag, schreiben):
    try:
        fehlt = not _vorhanden(pfad)
        roh = b"" if fehlt else pfad.read_bytes()
        daten = {} if fehlt else json.loads(roh.decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError) as fehler:   # nie Parser-Text, Inhalt oder Pfad
        sys.stderr.write("%s: nicht lesbar oder kein JSON (%s), unberuehrt\n" % (name, type(fehler).__name__))
        return 2
    if not isinstance(daten, dict) or not _form_ok(daten.get("hooks", {})):
        sys.stderr.write("%s: fremde Form (%s), unberuehrt\n" % (name, type(daten).__name__))
        return 2
    if not setze_eintrag(daten, eintrag):
        print("%s: Keine Aenderung" % name)
        return 0
    if not schreiben:
        print("%s: Aenderung noetig%s" % (name, " (Datei wird angelegt)" if fehlt else ""))
        return 0
    text = _neuer_text(daten)
    if roh.startswith(b"\xef\xbb\xbf"):
        text = "\ufeff" + text
    sicherung, vorher_kaputt = None, set()
    try:
        vorher_kaputt = _kaputt_dateien(pfad)
        _schreibprobe(pfad.parent)
        if not fehlt:
            ziel = _sicherung(pfad)
            ziel.write_bytes(roh)
            sicherung = ziel
        # Das Schreib-Protokoll nennt den ganzen Pfad (Profil-Kennung).
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            atomic_write_text(pfad, text, caller_hint="claude haken einrichten")
    except (OSError, ValueError) as fehler:
        sys.stderr.write("%s: Schreiben fehlgeschlagen (%s)\n" % (name, type(fehler).__name__))
        _nach_fehlschlag(pfad, name, sicherung, vorher_kaputt)   # mit Gattung: nur Dateinamen
        return 2
    print("%s: geschrieben%s" % (name, "" if fehlt else ", Sicherungskopie daneben"))
    return 0


def _schreib_sperre():
    """Grund, warum --schreiben hier nicht darf (Pruefungen wie beim Codex-Einrichter), sonst None."""
    if not os.environ.get("KS_SYSTEM_ORT", "").strip():
        return "KS_SYSTEM_ORT ist nicht gesetzt"
    # `hauptordner()` zeigt auch in einem Ticket-Ordner auf den Klon: der eigene Ordner muss er selbst sein.
    ordner, klon = hauptordner(), _werkzeug_klon()
    if ordner is not None and klon is not None and _gleicher_ordner(ordner, klon) and _gleicher_ordner(PROJEKT, klon):
        return None
    aufruf = _klon_aufruf(None).replace("codex_haken_einrichten.py", Path(__file__).name)
    return "nicht aus dem Werkzeug-Klon gestartet; richtiger Aufruf: %s" % aufruf


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Regel-Melder in die persoenlichen Claude-Einstellungen eintragen (Vorgabe: Trockenlauf).")
    parser.add_argument("--schreiben", action="store_true",
                        help="wirklich schreiben (vorher Sicherungskopie daneben)")
    args = parser.parse_args(argv)
    if args.schreiben:
        grund = _schreib_sperre()
        if grund:
            sys.stderr.write("Abbruch: %s (nichts geschrieben)\n" % grund)
            return 2
    eintrag = projekt_eintrag()
    if eintrag is None:
        sys.stderr.write("Abbruch: der Melder-Eintrag steht nicht genau einmal in der Projekt-Datei "
                         "(nichts geschrieben)\n")
        return 2
    gesperrt, code, zahl = [], 0, {}
    for pfad, gattung in ziele(os.environ, gesperrt):
        zahl[gattung] = zahl.get(gattung, 0) + 1
        code = max(code, _richte_ein(pfad, "%s %d" % (gattung, zahl[gattung]), eintrag, args.schreiben))
    for gattung, grund in gesperrt:
        sys.stderr.write("%s: nicht erreichbar (%s)\n" % (gattung, grund))
        code = 2
    if not args.schreiben:
        print("Trockenlauf: nichts geschrieben. Mit --schreiben anwenden.")
    return code


if __name__ == "__main__":
    sys.exit(main())
