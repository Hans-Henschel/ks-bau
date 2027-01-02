#!/usr/bin/env python3
"""Sortierung des Repos: Produkt, ausser es gibt einen Grund dagegen (kein Export).

Regel: regeln/bei-konzept-und-planungsarbeit/regel_oeffentlich_ist_der_normalfall_2026-12-29_ticket-5942.md

Globs sind an der Repo-Wurzel verankert: * / ? / [] innerhalb einer
Pfadkomponente, ** als ganze Komponente fuer null bis beliebig viele Ordner.
Fester Ausschluss > Ausschluss der Liste > Einzelurteil > Produkt. Breite
Muster duerfen Archive ueberdecken: der Ausschluss gewinnt; ein
ausdrueckliches Einzelurteil Produkt dort ist ein Fehler.
Die festen Ausschluesse (Sicherheit, Akten, Wegwerf-Dateien) sind
Abnahme-Invarianten, keine konfigurierbaren Defaults. Die JSON-Liste darf sie
nur erweitern.
Jeder Ausschluss und jede Papier-Zeile traegt eine art (muell, werkstatt,
umzug_offen); nur `pruefen` verlangt sie, `seite()` nicht.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fnmatch import fnmatchcase
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys

if __package__ in (None, ""):  # Direkter Aufruf braucht die Repo-Wurzel fuer scripts.*.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402


PAPIER_ORDNER = ("docs/vorhaben/", "docs/befunde/", "docs/belege/", "_runtime/")
REGEL_DATEI = "config/ks_bau_sortierung.json"
# Wegwerf-Formen stehen nur im Code: ein JSON-Muster ohne Treffer machte die aeltere Fassung des Skripts rot.
WEGWERF = ("_wegwerf/**", "_tmp/**", "graph_state*.json", "Uebergabe.md", "Auftrag.md")
# Reihenfolge = Schutz: treffen mehrere Muster, gewinnt die fruehere art.
ARTEN = ("umzug_offen", "werkstatt", "muell")


def _pfad(pfad: str) -> str:
    if not isinstance(pfad, str):
        raise ValueError("Pfad muss Text sein")
    p = pfad.replace("\\", "/")
    if not p or p.startswith("/") or ":" in p or "\0" in p or any(
            teil in ("", ".", "..") for teil in p.split("/")):
        raise ValueError(f"Kein relativer Repo-Pfad: {pfad!r}")
    return p


@lru_cache(maxsize=None)
def _trifft(pfad: str, muster: str) -> bool:
    """Gitignore-artiger, wurzelverankerter Glob; kein fnmatch-* ueber /."""
    teile, glob = pfad.split("/"), muster.split("/")

    @lru_cache(maxsize=None)
    def suche(i, j):
        if j == len(glob):
            return i == len(teile)
        if glob[j] == "**":
            return suche(i, j + 1) or (i < len(teile) and suche(i + 1, j))
        return i < len(teile) and fnmatchcase(teile[i], glob[j]) and suche(i + 1, j + 1)

    return suche(0, 0)


def _fest_papier(pfad: str) -> bool:
    return ("_archive" in pfad.split("/")[:-1]
            or pfad.startswith(PAPIER_ORDNER)
            or pfad == ".claude/settings.local.json"
            or any(_trifft(pfad, m) for m in WEGWERF))


def _ausgeschlossen(pfad: str, regeln: dict) -> bool:
    return _fest_papier(pfad) or any(_trifft(pfad, e["muster"]) for e in regeln["ausschluss"])


def _validiere(regeln: dict) -> None:
    if not isinstance(regeln, dict):
        raise ValueError("Regeln muessen ein JSON-Objekt sein")
    for feld in ("produkt", "ausschluss", "einzeln"):
        if feld not in regeln or not isinstance(regeln[feld], list):
            raise ValueError(f"Regel-Feld fehlt oder ist keine Liste: {feld}")
        for e in regeln[feld]:
            if not isinstance(e, dict) or not isinstance(e.get("grund"), str) or not e["grund"].strip():
                raise ValueError(f"{feld}: Eintrag braucht nichtleeren grund")
            if feld == "einzeln":
                if "pfad" not in e or e.get("seite") not in ("produkt", "papier"):
                    raise ValueError("einzeln: pfad und seite produkt|papier erforderlich")
                if _pfad(e["pfad"]) != e["pfad"] or any(c in e["pfad"] for c in "*?["):
                    raise ValueError("einzeln: exakter Pfad mit / erforderlich")
            else:
                m = e.get("muster")
                if not isinstance(m, str) or _pfad(m) != m or m.startswith("!"):
                    raise ValueError(f"{feld}: positives wurzelrelatives muster erforderlich")
                if any("**" in t and t != "**" for t in m.split("/")):
                    raise ValueError("** muss eine ganze Pfadkomponente sein")


def seite(pfad: str, regeln: dict) -> str:
    """Genau eine Seite; Widersprueche werden nicht still entschieden."""
    p = _pfad(pfad)
    einzeln = {e["seite"] for e in regeln["einzeln"] if e["pfad"] == p}
    if len(einzeln) > 1:
        raise ValueError(f"widerspruechliche Einzelzeilen: {p}")
    if _ausgeschlossen(p, regeln):
        return "papier"
    if einzeln:
        return next(iter(einzeln))
    return "produkt"


def art_von(pfad: str, regeln: dict) -> str | None:
    """Art eines Pfads: exakte Einzelzeile vor Muster, unter Mustern die schuetzende.
    Ohne Eintrag: fester Ausschluss ist muell, sonst None."""
    p = _pfad(pfad)
    zeilen = [e for e in regeln["einzeln"] if e["pfad"] == p]
    treffer = zeilen or [e for e in regeln["ausschluss"] if _trifft(p, e["muster"])]
    ohne_eintrag = "muell" if _fest_papier(p) else None
    return next((art for art in ARTEN if any(e.get("art") == art for e in treffer)), ohne_eintrag)


def pruefen(dateien, regeln: dict) -> list[str]:
    """Befunde statt gruener Teilmengen; kuenstliche Dateilisten sind erlaubt."""
    _validiere(regeln)
    befunde = []
    pfade = set()
    for p in dateien:
        try:
            pfade.add(_pfad(p))
        except ValueError as exc:
            befunde.append(str(exc))
    zuordnungen = defaultdict(list)
    for e in regeln["einzeln"]:
        p = e["pfad"]
        zuordnungen[p].append(e["seite"])
        if p not in pfade:
            befunde.append(f"Einzelzeile nicht getrackt: {p}")
        if e["seite"] == "papier" and e.get("art") not in ARTEN:
            befunde.append(f"Einzelzeile ohne gueltige art: {p}")
        if e["seite"] == "produkt" and _ausgeschlossen(p, regeln):
            befunde.append(f"Einzelurteil Produkt unter Ausschluss: {p}")
    for p, seiten in sorted(zuordnungen.items()):
        if len(set(seiten)) > 1:
            befunde.append(f"widerspruechliche Einzelzeilen: {p}")
        elif len(seiten) > 1:
            befunde.append(f"doppelte Einzelzeile: {p}")
    produktfaehig = {
        p for p in pfade if not _ausgeschlossen(p, regeln)
        and set(zuordnungen.get(p, ["produkt"])) == {"produkt"}
    }
    for e in regeln["ausschluss"]:
        if e.get("art") not in ARTEN:
            befunde.append(f"Ausschluss ohne gueltige art: {e['muster']}")
    for feld in ("produkt", "ausschluss"):
        for e in regeln[feld]:
            if not any(_trifft(p, e["muster"]) for p in pfade):
                # Leer bleiben darf muell nur, wo der feste Ausschluss ohnehin greift (Klon
                # ohne Werkstatt); sonst machte ein Tippfehler die Dateien still zu Produkt.
                beispiel = e["muster"].replace("**", "x").replace("*", "x")
                if feld == "ausschluss" and e.get("art") == "muell" and _fest_papier(beispiel):
                    continue
                befunde.append(f"{feld}-Muster ohne Treffer: {e['muster']}")
            elif feld == "produkt" and not any(_trifft(p, e["muster"]) for p in produktfaehig):
                befunde.append(f"produkt-Muster ohne wirksamen Produkt-Treffer: {e['muster']}")
    for p in sorted(pfade):
        try:
            s = seite(p, regeln)
        except ValueError as exc:
            befunde.append(str(exc))
            continue
        if s not in ("produkt", "papier"):
            befunde.append(f"Datei hat nicht genau eine Seite: {p}")
        elif s == "produkt" and _ausgeschlossen(p, regeln):
            befunde.append(f"Produkt unter Ausschluss: {p}")
    return sorted(set(befunde))


def _git(args: list[str], wurzel: Path) -> str:
    p = subprocess.run(["git", "-C", str(wurzel), *args], capture_output=True,
                       stdin=subprocess.DEVNULL, **verborgen_kwargs())
    if p.returncode:
        raise ValueError("git: " + p.stderr.decode("utf-8", errors="replace").strip())
    return p.stdout.decode("utf-8")


def git_dateien(wurzel: Path, revision: str | None) -> list[str]:
    if revision is not None:
        if not revision or revision.startswith("-"):
            raise ValueError("Revision darf keine Git-Option sein")
        args = ["ls-tree", "-r", "--name-only", "-z", revision, "--"]
    else:
        args = ["ls-files", "-z"]
    return sorted(set(_git(args, wurzel).split("\0")) - {""})


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main(argv=None) -> int:
    parser = _Parser(description=__doc__)
    # Optionen vor UND nach dem Unterbefehl; suppress bewahrt globale Werte.
    for option in ("--wurzel", "--regeln", "--revision"):
        parser.add_argument(option)
    sub = parser.add_subparsers(dest="befehl", required=True, parser_class=_Parser)
    for name in ("pruefen", "liste"):
        cmd = sub.add_parser(name)
        for option in ("--wurzel", "--regeln", "--revision"):
            cmd.add_argument(option, default=argparse.SUPPRESS)
        if name == "liste":
            cmd.add_argument("--seite", choices=("produkt", "papier"), required=True)
            cmd.add_argument("--art", choices=ARTEN, help="nur Papier-Dateien dieser art")
    try:
        a = parser.parse_args(argv)
        if a.befehl == "liste" and a.art is not None and a.seite != "papier":
            raise ValueError("--art gilt nur mit --seite papier")
        wurzel = Path(a.wurzel) if a.wurzel is not None else Path(
            _git(["rev-parse", "--show-toplevel"], Path.cwd()).strip())
        regelpfad = Path(a.regeln) if a.regeln is not None else Path(REGEL_DATEI)
        if not regelpfad.is_absolute():
            regelpfad = wurzel / regelpfad
        regeln = json.loads(regelpfad.read_text(encoding="utf-8"))
        _validiere(regeln)
        dateien = git_dateien(wurzel, a.revision)
        befunde = pruefen(dateien, regeln)
        if befunde:
            ziel = sys.stdout if a.befehl == "pruefen" else sys.stderr
            for b in befunde:
                print(b, file=ziel)
            print(f"Befunde: {len(befunde)}; Dateien: {len(dateien)}; Seitenzahlen nicht freigegeben", file=ziel)
            return 1
        seiten = {p: seite(p, regeln) for p in dateien}
        zahlen = Counter(seiten.values())
        ziel = sys.stdout if a.befehl == "pruefen" else sys.stderr
        print(f"Produkt: {zahlen['produkt']}; Papier: {zahlen['papier']}; Gesamt: {len(dateien)}", file=ziel)
        if a.befehl == "liste":
            # Maschinenlesbarer Vertrag: UTF-8 + LF, auch bei Windows-stdout.
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8", newline="\n")
            for p in sorted(seiten):
                if seiten[p] == a.seite and (a.art is None or art_von(p, regeln) == a.art):
                    print(p)
        return 0
    except (OSError, ValueError, UnicodeError, RecursionError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
