#!/usr/bin/env python3
"""Kommentar-Sperre von ks-bau rechtzeitig erneuern (SYS-KSBAU-01, FS-6).

Aufruf: python scripts/kommentar_sperre.py [--ausfuehren] [--json]
Ohne --ausfuehren wird nur gelesen und berichtet. Mit --ausfuehren wird eine Sperre mit weniger als
150 Tagen Rest erneuert und danach nachgelesen.
JSON: {routine: "kommentar-sperre", ausfuehren, ergebnis, text, gueltig_bis};
ergebnis ist reicht, wuerde-erneuern, erneuert oder fehler.
Exit 0 = Sperre reicht, wurde erneuert oder wuerde im Trockenlauf erneuert.
Exit 1 = Sperre fehlt oder ist abgelaufen (wird nicht selbst gesetzt), hat eine andere Art als
collaborators_only (wird nicht ueberschrieben) oder ein Schritt scheiterte; FEHLER auf stderr.
Nutzt die vorhandene Anmeldung von gh; Schreiben braucht "Administration: write".
"""
import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from start_hilfe import verborgen_kwargs
import wurzeln

PFAD = "repos/%s/interaction-limits" % wurzeln.CODE_REPO
LIMIT = "collaborators_only"
# Schwelle 150 Tage · Quelle: Plan FS-6 (sechs Monate sind rund 180 Tage, also etwa monatlich eine Erneuerung)
# · Folge: fuenf Monate Luft, wenn die Routine ausfaellt.
SCHWELLE = timedelta(days=150)
# Dauer six_months · Quelle: Plan FS-6, groesster Wert der GitHub-API · Folge: danach wieder rund sechs Monate.
DAUER = "six_months"
# Zeitgrenze 30 s je gh-Aufruf · Quelle: GO_ZEIT in scripts/sperren_abgleich.py · Folge: Ablauf ist Exit 1,
# der naechste Tageslauf versucht es erneut; ohne Grenze bliebe die Routine haengen.
ZEITGRENZE_S = 30


class SperreFehler(Exception):
    pass


def _gh(argv):
    try:
        lauf = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL, timeout=ZEITGRENZE_S, check=False, **verborgen_kwargs())
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SperreFehler(f"gh-Aufruf gescheitert: {exc}") from exc
    if lauf.returncode:
        raise SperreFehler(f"gh-Exit {lauf.returncode}: {lauf.stderr.strip()}")
    return lauf.stdout


def _lesen():
    """(Art, gueltig bis) oder None, wenn GitHub das leere Objekt ohne Sperre liefert."""
    try:
        obj = json.loads(_gh(["gh", "api", PFAD]))
    except (ValueError, RecursionError) as exc:  # auch zu grosse Zahlen und zu tiefe Verschachtelung
        raise SperreFehler(f"Antwort ist nicht als JSON lesbar: {exc}") from exc
    if not isinstance(obj, dict):
        raise SperreFehler("Antwort ist kein JSON-Objekt")
    if not obj:
        return None
    if not isinstance(obj.get("limit"), str):
        raise SperreFehler("limit fehlt oder ist kein Text")
    try:
        bis = datetime.fromisoformat(obj["expires_at"])
        if bis.tzinfo is None:
            raise ValueError("ohne Zeitzone")
        bis = bis.astimezone(UTC)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise SperreFehler(f"expires_at fehlt oder ist unlesbar: {exc}") from exc
    return obj["limit"], bis


def _text(bis):
    return bis.strftime("%Y-%m-%dT%H:%M:%SZ")


def pruefen(ausfuehren, jetzt):
    """(ergebnis, text, gueltig_bis); jeder Fehlschlag ist eine SperreFehler."""
    stand = _lesen()
    if stand is None or stand[1] <= jetzt:
        lage = "fehlt" if stand is None else f"ist am {_text(stand[1])} abgelaufen"
        raise SperreFehler(f"Kommentar-Sperre {lage}. Sie wird nicht selbst gesetzt, denn sie kann bewusst "
                           "aufgehoben worden sein: zuerst Hans fragen.")
    art, bis = stand
    if art != LIMIT:
        raise SperreFehler(f"Kommentar-Sperre hat die Art {art} statt {LIMIT} und gilt bis {_text(bis)}. "
                           "Sie wird nicht ueberschrieben: zuerst Hans fragen.")
    if bis - jetzt >= SCHWELLE:
        return "reicht", f"Kommentar-Sperre gilt bis {_text(bis)}, nichts zu tun.", _text(bis)
    if not ausfuehren:
        return "wuerde-erneuern", f"Kommentar-Sperre gilt bis {_text(bis)}, mit --ausfuehren wird erneuert.", _text(bis)
    _gh(["gh", "api", "--method", "PUT", PFAD, "-f", f"limit={LIMIT}", "-f", f"expiry={DAUER}"])
    try:
        neu = _lesen()
    except SperreFehler as exc:
        raise SperreFehler(f"Nachlesen gescheitert: {exc}") from exc
    if neu is None or neu[0] != LIMIT or neu[1] - jetzt < SCHWELLE:
        gefunden = "keine Sperre" if neu is None else f"{neu[0]} bis {_text(neu[1])}"
        raise SperreFehler(f"Nachlesen zeigt nach dem Erneuern nicht den erwarteten Stand: {gefunden}")
    return "erneuert", f"Kommentar-Sperre erneuert, gilt bis {_text(neu[1])}.", _text(neu[1])


def main(argv=None, *, jetzt=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            # backslashreplace: Text aus der Antwort bleibt auch mit unpaarigen Surrogaten ausgebbar.
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ausfuehren", action="store_true", help="Sperre unter der Schwelle erneuern")
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON ausgeben")
    args = parser.parse_args(argv)
    rc = 0
    try:
        ergebnis, text, bis = pruefen(args.ausfuehren, jetzt or datetime.now(UTC))
    except SperreFehler as exc:
        ergebnis, text, bis, rc = "fehler", str(exc), None, 1
        print(f"FEHLER: {text}", file=sys.stderr)
    if args.json:
        print(json.dumps({"routine": "kommentar-sperre", "ausfuehren": args.ausfuehren, "ergebnis": ergebnis,
                          "text": text, "gueltig_bis": bis}, ensure_ascii=True))
    elif not rc:
        print(text)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
