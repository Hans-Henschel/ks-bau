#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""projekt_einrichten — legt ein neues Fremd-Projekt aus dem Vorlage-Repo an (SYS-ZIELBILD-01, W-FREMDKOPIE-3).

Aufruf: python scripts/projekt_einrichten.py <name> [--ticket <nr>]

Ablauf: Name pruefen -> Repo anlegen (nur wenn es fehlt) -> auf die Projekt-Datei warten ->
Marke `projekt:<name>` am Bau-System-Repo -> mit `--ticket` diese Marke am Ticket setzen;
ohne `--ticket` nennt die Schlussausgabe diesen Befehl. Mergify ist fuer neue Repos automatisch
aktiv; die erste Landung belegt die Warteschlange.
Das Skript schreibt keine Datei im Bau-System und fuehrt kein Register.

Exit: 0 erfolgreich angelegt bzw. fortgesetzt · 1 Fehler am gh-Aufruf · 2 ungueltiger Name oder
Aufruf (auch `--ticket` ohne gueltige Nummer).
"""
import re
import subprocess
import sys
import time

# Eigentuemer der Fremd-Repos. Quelle: Plan W-FREMDKOPIE-3 (Organisation, Hans-Entscheid).
# Folge: Repos entstehen nur dort.
EIGENTUEMER = "Hans-Henschel"
# Template-Repo (privat). Quelle: Plan W-FREMDKOPIE-3. Folge: jedes neue Projekt erbt Pruefablauf,
# Warteschlangen-Regel und Projekt-Datei von dort.
VORLAGE = "ks-fremd-vorlage"
# Bau-System-Repo, an dem die Marke entsteht. Quelle: Plan. Folge: `-R` macht den Aufruf ordnerunabhaengig.
BAUSYSTEM_REPO = "Hans-Henschel/kalter-stern"
# Datei, deren Erscheinen die Vorlage-Kopie als fertig ausweist. Quelle: Plan. Folge: bis dahin wird gewartet.
PROJEKT_DATEI = "ks-projekt.json"
# Warte-Versuche und Abstand. Quelle: Plan-Werte-Tabelle (12 Versuche, je 5 s). Folge: hoechstens ~60 s
# Wartezeit, danach lauter Abbruch; ein zweiter Aufruf setzt fort.
VERSUCHE = 12
ABSTAND_S = 5
# Zeitlimit je gh-Aufruf. Quelle: wie GH_ZEITLIMIT in scripts/ticket_sitzung.py. Folge: Abbruch statt Haengen.
GH_ZEITLIMIT = 60
# Name: nur diese Zeichen, kein Beginn mit `.` oder `-`. Quelle: GitHub-Repo-Namen + Schutz vor gh-Optionen.
NAME_MUSTER = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]*$")
# Ticket-Nummer fuer `--ticket`: nur Ziffern, ohne fuehrende Null. Quelle: GitHub-Ticket-Nummern.
# Folge: `0`, `-3`, `007`, fehlender Wert und doppeltes `--ticket` enden mit Exit 2 ohne gh-Aufruf.
TICKET_MUSTER = re.compile(r"^[1-9][0-9]*$")
# Erkennungstext fuer "Repo fehlt" in gh-Ausgaben. Quelle: gh-Meldung "Could not resolve to a Repository".
# Folge: jeder andere Fehltext ist Abbruch, nie "fehlt".
FEHLT_TEXT = "Could not resolve to a Repository"
LINK = "https://dashboard.mergify.com/orgs/%s/repos/%s/queues/status"

schlafen = time.sleep   # in Tests ersetzbar


class GhFehler(Exception):
    """gh-Aufruf nicht erfolgreich ausgefuehrt (fehlt, Zeitlimit)."""


def _gh(*args):
    """Ein gh-Aufruf; liefert CompletedProcess. gh fehlt oder Zeitlimit -> GhFehler. Keine Wiederholung."""
    try:
        return subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8",
                              timeout=GH_ZEITLIMIT)
    except FileNotFoundError:
        raise GhFehler("`gh` nicht gefunden - GitHub nicht erreichbar.")
    except subprocess.TimeoutExpired:
        raise GhFehler("`gh %s` ohne Antwort nach %d s (Netz?)." % (" ".join(args[:2]), GH_ZEITLIMIT))


def _text(p):
    return ((p.stderr or "") + (p.stdout or "")).strip()


def _repo_da(voll):
    p = _gh("repo", "view", voll, "--json", "name")
    if p.returncode == 0:
        return True
    if FEHLT_TEXT in _text(p):
        return False
    raise GhFehler("`gh repo view %s` fehlgeschlagen: %s" % (voll, _text(p)))


def _warte_auf_datei(voll):
    for n in range(1, VERSUCHE + 1):
        p = _gh("api", "repos/%s/contents/%s" % (voll, PROJEKT_DATEI))
        if p.returncode == 0:
            print("Versuch %d/%d: %s da." % (n, VERSUCHE, PROJEKT_DATEI))
            return
        if "404" not in _text(p):
            raise GhFehler("`gh api` fehlgeschlagen: %s" % _text(p))
        print("Versuch %d/%d: %s noch nicht da." % (n, VERSUCHE, PROJEKT_DATEI))
        if n < VERSUCHE:
            schlafen(ABSTAND_S)
    raise GhFehler("%s in %s nach %d Versuchen nicht erschienen. Ein zweiter Aufruf setzt fort."
                   % (PROJEKT_DATEI, voll, VERSUCHE))


def einrichten(name, ticket=None):
    voll = "%s/%s" % (EIGENTUEMER, name)
    if _repo_da(voll):
        print("Repo %s besteht schon - Anlage uebersprungen." % voll)
    else:
        p = _gh("repo", "create", voll, "--private", "--template", "%s/%s" % (EIGENTUEMER, VORLAGE))
        if p.returncode != 0:
            raise GhFehler("`gh repo create %s` fehlgeschlagen: %s" % (voll, _text(p)))
        print("Repo %s angelegt." % voll)
    _warte_auf_datei(voll)
    p = _gh("label", "create", "projekt:%s" % name, "--force", "-R", BAUSYSTEM_REPO)
    if p.returncode != 0:
        raise GhFehler("`gh label create projekt:%s` fehlgeschlagen: %s" % (name, _text(p)))
    print("Marke projekt:%s am Bau-System-Repo gesetzt." % name)
    if ticket is not None:
        p = _gh("issue", "edit", ticket, "--add-label", "projekt:%s" % name,
                "-R", BAUSYSTEM_REPO)
        if p.returncode != 0:
            raise GhFehler("`gh issue edit %s` fehlgeschlagen: %s" % (ticket, _text(p)))
        print("Marke projekt:%s an Ticket #%s gesetzt." % (name, ticket))
    else:
        print("Erstes Ticket eintragen: python scripts/projekt_einrichten.py %s --ticket <nr>" % name)
    print("Hinweis: Mergify ist fuer neue Repos automatisch aktiv; "
          "die erste Landung belegt die Warteschlange: %s" % (LINK % (EIGENTUEMER, name)))
    print('Spiele-Projekt? In ks-projekt.json "spiel": true eintragen. Wissens-Sammlung: '
          "https://github.com/Hans-Henschel/kalter-stern/blob/main/docs/referenz/REFERENZ_Spiele-Wissen.md")


def _aufruf_lesen(argv):
    """`<name> [--ticket <nr>]` lesen: (name, ticket). Jeder ungueltige Aufruf ist ValueError mit
    Klartext; der Aufrufer endet dann mit Exit 2, ohne `gh` zu starten."""
    rest, ticket = [], None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--ticket":
            if ticket is not None:
                raise ValueError("--ticket darf nur einmal vorkommen.")
            if i + 1 >= len(argv):
                raise ValueError("--ticket braucht eine Ticket-Nummer.")
            ticket = argv[i + 1]
            i += 2
            continue
        if arg.startswith("-"):
            raise ValueError("unbekanntes Argument: %s" % arg)
        rest.append(arg)
        i += 1
    if len(rest) != 1 or not NAME_MUSTER.match(rest[0]):
        raise ValueError("genau ein Name aus [A-Za-z0-9._-], ohne Beginn mit `.` oder `-`. "
                         "Aufruf: python scripts/projekt_einrichten.py <name> [--ticket <nr>]")
    if ticket is not None and not TICKET_MUSTER.fullmatch(ticket):
        raise ValueError("--ticket braucht eine Ticket-Nummer aus Ziffern ohne fuehrende Null: %r."
                         % ticket)
    return rest[0], ticket


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        name, ticket = _aufruf_lesen(argv)
    except ValueError as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 2
    try:
        einrichten(name, ticket)
    except GhFehler as exc:
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
