#!/usr/bin/env python3
"""G4b: isolierter agy-Messlogger, kein Projekt-Hook; Exit immer 0.

Abhaengigkeiten: Standardbibliothek; Projekt-Hooks/settings: leer.
Die Nutzlastformen stammen aus der G2-Hook-Probe. Keine Zeit-Notbremse.
"""
import argparse
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

EREIGNISSE = {"pre": "PreToolUse", "post": "PostToolUse", "stop": "Stop"}


def _ts():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _anhaengen(pfad, objekt):
    with Path(pfad).open("a", encoding="utf-8") as datei:
        datei.write(json.dumps(objekt, ensure_ascii=True) + "\n")


def _fehler(exc, ereignis, mess_ordner):
    """Auch defektes stderr oder ein defektes Fehlerlog darf agy nie anhalten."""
    try:
        text = f"{type(exc).__name__}: {exc}"
    except Exception:
        text = "Fehler ohne darstellbaren Meldungstext"
    try:
        sys.stderr.write(("FEHLER " + text + "\n").encode("ascii", "backslashreplace").decode("ascii"))
    except Exception:
        pass
    try:
        _anhaengen(Path(mess_ordner) / "hook_fehler.jsonl",
                   {"ts": _ts(), "ereignis": ereignis, "fehler": text})
    except Exception:
        pass  # Systemgrenze: auch der Mess-Ordner kann unbenutzbar sein


def _kopiere(quelle, ziel):
    """Atomare Kopie: ein Kopierfehler hinterlaesst kein scheinbares Transkript."""
    inhalt = Path(quelle).read_bytes()
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=ziel.parent, prefix=".transkript-", delete=False) as tmp:
            name = tmp.name
            tmp.write(inhalt)
        os.replace(name, ziel)
    finally:
        if name is not None and Path(name).exists():
            Path(name).unlink()  # ausschliesslich eigene, nie versionierte Temp-Datei


def verarbeite(ereignis, stdin_text, mess_ordner):
    name = "unbekannt"
    try:
        name = EREIGNISSE.get(ereignis, ereignis)
        if name not in EREIGNISSE.values():
            raise ValueError("Unbekanntes Hook-Ereignis")
        payload = json.loads(stdin_text)
        if not isinstance(payload, dict):
            raise ValueError("Hook-Eingabe ist kein JSON-Objekt")
        if payload.get("hookEventName") != name:
            raise ValueError("hookEventName passt nicht zum aufgerufenen Ereignis")
        mess = Path(mess_ordner)
        mess.mkdir(parents=True, exist_ok=True)
        _anhaengen(mess / "hooklog.jsonl", {"ts": _ts(), "ereignis": name, "nutzlast": payload})
        if name == "Stop":
            _kopiere(payload["transcriptPath"], mess / "transcript_agy.jsonl")
    except Exception as exc:
        _fehler(exc, name, mess_ordner)
    return 0


def main(argv=None):
    mess = None
    try:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--mess-ordner", required=True)
        parser.add_argument("ereignis", choices=EREIGNISSE)
        args = parser.parse_args(argv)
        mess = args.mess_ordner
        return verarbeite(args.ereignis, sys.stdin.read(), mess)
    except SystemExit as exc:
        if exc.code:
            _fehler(ValueError("Ungueltige Logger-Argumente"), "unbekannt", mess)
    except Exception as exc:
        _fehler(exc, "unbekannt", mess)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
