#!/usr/bin/env python3
"""Ticket-Weg lesen; Ticket-Kennung ableiten.

Der Weg wird NICHT gesetzt (SYS-SCHLANK-01 L7 E1): der Arbeitsordner bestimmt ihn.
Erkannte Ticket-Arbeitsorte -> „schlank“ (Quelle „Ticket-Ordner“), unbekannte
Arbeitsorte -> ValueError mit aufgeloestem Pfad. Ein alter Block `weg` in selbstlauf.json hat keine
Wirkung und wird weder gelesen noch veraendert. `lies_weg` (welle_claim.py
`_lies_weg_sicher` u. a.) behaelt Signatur und Rueckgabeform.
Der fruehere Schalter `landeweg` ist entfernt (W-ABBAU-4C): gelandet wird nur per PR;
ein alter Schluessel `landeweg` in selbstlauf.json wird nicht mehr gelesen.
W-RG-9: der Schalter „Selbstlauf“ samt `selbstlauf.json`, der Graph-Schalter (`graph`) und die
Lese-Logik dazu sind abgebaut (Skript-Archiv: selbstlauf_schalter); ein alter
Block `graph` in selbstlauf.json bleibt tot liegen. „Graph zuerst“ gilt als Regel
(`regeln/vor-jedem-bau-schritt-ueberhaupt/regel_bau_weg_ticket_graph_2026-11-15_ticket-1978.md` §3).
Zusaetzlich (SYS-SCHLANK-01 L8): `ist_ticket_kennung(wert)` (`ticket-<ziffern>`),
`ticket_kennung_aus_cwd(cwd)` (`<Hauptordner>.worktrees/<nr>` oder `<Ort>/ks-bau/<nr>` -> `ticket-<nr>`) und
`kennung_aus_cwd(cwd)` (nur Ticket, sonst None) leiten die Sitzungs-Kennung ab; ihr
Leser ist `scripts/kontext_fuellstand.py --schwellen`.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import wurzeln

# Dieselbe Vorgabe wie ticket_sitzung._standard_ort("STANDARD_BASIS").
# Spezifische Dach-Variablen liest _ticket_daecher selbst, nicht systemorte.
TICKET_DACH = wurzeln.systemorte(
    env={k: v for k, v in os.environ.items() if k in wurzeln.ENV_SYSTEM_ORT}
).arbeitsordner_dach.replace("\\", "/").rstrip("/") + "/"
if os.name == "nt":
    TICKET_DACH = TICKET_DACH.lower()


def _warnung(exc, als="aus"):
    # Auch Dateinamen/Fehlertexte koennen Zeichen ausserhalb cp1252 tragen.
    text = str(exc).encode("ascii", "backslashreplace").decode("ascii")
    print("SELBSTLAUF WARNUNG: %s; gelesen als %s" % (text, als), file=sys.stderr)


def _rest_unter_ticket_dach(cwd):
    """Normierter Pfadrest hinter dem Ticket-Dach (mit schliessendem `/`) oder None,
    wenn cwd nicht echt unter dem Dach liegt. Eine Stelle fuer die Dach-Normierung."""
    norm = str(cwd).replace("\\", "/").lower().rstrip("/") + "/"
    if os.name != "nt":
        # Relative Pfade und Symlinks duerfen die Dach-Sicherung nicht umgehen.
        norm = os.path.realpath(str(cwd)).replace("\\", "/").rstrip("/") + "/"
    for dach in _ticket_daecher():
        if os.name != "nt":
            dach = os.path.realpath(dach).replace("\\", "/").rstrip("/") + "/"
        if norm.startswith(dach) and len(norm) > len(dach):
            return norm[len(dach):]
    return None


def _ticket_daecher():
    """Ticket-Daecher: das feste TICKET_DACH, mit gesetztem Ort das neue Dach `<Ort>/ks-bau/`
    (unabhaengig vom Schalter) und, falls gesetzt, KS_TICKET_WORKTREES (die Basis, die
    ticket_sitzung.basis() nutzt; am Razer `C:/ks/Bau_System.worktrees/Bau_System` wegen Orca nestWorkspaces,
    #3202). Ohne die Umgebung war dort jeder Ticket-Ordner "kein Ticket-Ordner"."""
    daecher = [TICKET_DACH]
    neu = wurzeln.neues_dach(wurzeln.CODE_ORDNERNAME)
    if neu is not None:
        dach = neu + "/"
        daecher.append(dach.lower() if os.name == "nt" else dach)
    env = os.environ.get("KS_TICKET_WORKTREES")
    if env and os.path.isabs(env):
        dach = env.replace("\\", "/").rstrip("/") + "/"
        daecher.append(dach.lower() if os.name == "nt" else dach)
    return sorted(daecher, key=len, reverse=True)   # das spezifischere (laengere) Dach geht vor


def _ist_ticket_ordner(cwd):
    rest = _rest_unter_ticket_dach(cwd)
    return rest is not None and _ticket_kennung_aus_pfadrest(rest) is not None


_TICKET_KENNUNG = re.compile(r"ticket-[0-9]+")
_TICKET_NUMMER = re.compile(r"[0-9]+")


def ist_ticket_kennung(wert) -> bool:
    """True genau fuer `ticket-` + ein oder mehr ASCII-Ziffern; sonst (auch Nicht-Strings) False."""
    return isinstance(wert, str) and _TICKET_KENNUNG.fullmatch(wert) is not None


def ticket_kennung_aus_cwd(cwd):
    """Ticket-Kennung vom Dach, unter POSIX ausserhalb davon aus dem Git-Zweig.

    Windows bleibt rein pfadbasiert. Ein ungueltiger Dach-Ordner wird nie durch
    einen Ticket-Zweig geheilt; die Git-Abfrage hat eine eigene Funktion.
    """
    rest = _rest_unter_ticket_dach(cwd)
    if rest is None:
        return ticket_kennung_aus_git_zweig(cwd) if os.name != "nt" else None
    return _ticket_kennung_aus_pfadrest(rest)


def _ticket_kennung_aus_pfadrest(rest):
    """`ticket-<nr>` aus dem Pfadrest hinter dem Ticket-Dach. Das erste
    Segment hinter dem Dach muss aus ASCII-Ziffern bestehen und geht buchstaeblich
    in die Kennung (`0597` -> `ticket-0597`). Nur Zeichenketten, keine Datei-Zugriffe."""
    segment = rest.split("/", 1)[0]
    if _TICKET_NUMMER.fullmatch(segment) is None:
        return None
    return "ticket-" + segment


def ticket_kennung_aus_git_zweig(cwd):
    """Ticket-Kennung aus HEAD am angegebenen Ort; kein Ticket-Zweig -> None.

    Ausserhalb von Git („not a git repository“, auch nicht vorhandener Ordner) schweigend None; andere
    Git-Fehler bleiben laut; keine Ableitung aus dem Zweignamen des Aufrufers.
    """
    try:
        lauf = subprocess.run(
            ["git", "-C", str(cwd), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=wurzeln._git_umgebung())
    except OSError as exc:
        _warnung(exc, als="keine Ticket-Kennung")
        return None
    if lauf.returncode != 0:
        # Ausserhalb eines Git-Ordners gibt es keine Kennung, keinen Fehler (W5 L5).
        fehler = (lauf.stderr or "").lower()
        if "not a git repository" in fehler or (
                "cannot change to" in fehler and "no such file or directory" in fehler):
            return None
        _warnung("Zweig in %s nicht lesbar (git rev-parse: %s)" %
                 (cwd, (lauf.stderr or "").strip()), als="keine Ticket-Kennung")
        return None
    treffer = re.fullmatch(r"ticket/([0-9]+)-.+", lauf.stdout.strip())
    return "ticket-" + treffer.group(1) if treffer else None


def kennung_aus_cwd(cwd):
    """Selbstlauf-Kennung des Arbeitsverzeichnisses: die Ticket-Kennung, sonst None."""
    return ticket_kennung_aus_cwd(cwd)


def lies_weg(set_id, root=None, cwd=None, heute=None) -> dict:
    """Nur aus dem Arbeitsordner ableiten; Ergebnis {"set","stellung","quelle","bis","gesetzt","abgelaufen"}.

    Die bestehende Kennungserkennung entscheidet; `set_id` ersetzt keinen Ticket-Ort.
    Ohne cwd wird der Prozess-Arbeitsordner geprueft. `root` und `heute` bleiben
    wirkungslose Signaturparameter; unbekannte Orte ergeben einen Kontextfehler."""
    arbeits_ort = os.path.realpath(os.getcwd() if cwd is None else cwd)
    if ticket_kennung_aus_cwd(arbeits_ort) is None:
        raise ValueError("keine Ticketnummer im Arbeitsordner: %s" % arbeits_ort)
    return {"set": set_id, "stellung": "schlank", "quelle": "Ticket-Ordner",
            "bis": None, "gesetzt": None, "abgelaufen": False}


def _zeile(e):
    name = "(kein Set)" if e["set"] is None else e["set"]
    return "Weg %s: %s (Quelle: %s)" % (name, e["stellung"], e["quelle"])


def _fehler(exc):
    print("SET_SCHALTER ABBRUCH: " + str(exc), file=sys.stderr)
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="aktion", required=True)
    p = sub.add_parser("zeigen")
    p.add_argument("--set", dest="set_id")
    p.add_argument("--main-root", help="gemeinsamer Zustands-Ort (Test-Naht)")
    p.add_argument("--cwd", help="Arbeitsverzeichnis (Vorgabe: aktuelles)")
    args = parser.parse_args(argv)
    cwd = args.cwd or os.getcwd()
    try:
        set_id = args.set_id
        if set_id is not None and not ist_ticket_kennung(set_id):
            raise ValueError("ungueltige Kennung (nur ticket-<nr>): %s" % set_id)
        print(_zeile(lies_weg(set_id, args.main_root, cwd)))
        return 0
    except (OSError, ValueError) as exc:
        return _fehler(exc)


if __name__ == "__main__":
    sys.exit(main())
