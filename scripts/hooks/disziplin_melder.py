#!/usr/bin/env python3
"""T6109 E1 - Regel-Melder: gibt die Disziplin-Titel als additionalContext aus.

Quelle ist allein `regeln/disziplin_kern_titel.txt` im eigenen Repo (keine Kopie, keine feste
Titel-Zahl). Fuer Claude und Codex gleich (UserPromptSubmit). Kein Sitzungs-Titel.
Aufrufer: Claude ueber `disziplin_melder.sh` (`.claude/settings.json`), Codex ueber das Ziel `disziplin`
in `codex_user_einstieg.py`.

Still (keine Ausgabe): Ereignis-Eingabe (`<task-notification`, `<agent-message`) und
`KS_SELBSTLAUF_STILL=1` (Fremd-CLI-Kindlauf). Unlesbare Eingabe: im Zweifel einspielen.
FAIL-OPEN (Systemgrenze): Fehler ergeben `{}`, Exit 0 und eine stderr-Zeile nur mit Typnamen.
Selbsttest: tests/test_disziplin_melder.py
"""
import json
import os
import re
import sys
from pathlib import Path

TITEL_DATEI = Path(__file__).resolve().parents[2] / "regeln" / "disziplin_kern_titel.txt"
TITEL_KOPF = "DISZIPLIN-KERN (Reaktivierung; verbindlich: AGENTS.md):"
EREIGNIS_ANFAENGE = ("<task-notification", "<agent-message")
STILL_ENV = "KS_SELBSTLAUF_STILL"
_NUMMER = re.compile(r"^\d+\.\s+")


def _ist_ereignis(roh):
    try:
        daten = json.loads(roh.decode("utf-8", errors="replace"))
    except ValueError:
        return False  # im Zweifel einspielen
    text = daten.get("prompt") if isinstance(daten, dict) else None
    return isinstance(text, str) and text.lstrip().startswith(EREIGNIS_ANFAENGE)


def titel_block():
    """Kopfzeile plus Titel; wirft bei unlesbarer, leerer oder fremder Quelle."""
    zeilen = [z.strip() for z in TITEL_DATEI.read_text(encoding="utf-8").splitlines()
              if z.strip() and not z.lstrip().startswith("#")]
    if not zeilen or not all(_NUMMER.match(z) for z in zeilen):
        raise ValueError("keine nummerierten Titel")
    return TITEL_KOPF + "\n" + "\n".join(zeilen)


def main():
    try:
        if os.environ.get(STILL_ENV) == "1" or _ist_ereignis(sys.stdin.buffer.read()):
            return 0
        ausgabe = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                          "additionalContext": titel_block()}}
        # ASCII-Escapes: byte-gleich unter jeder stdout-Kodierung.
        sys.stdout.write(json.dumps(ausgabe, ensure_ascii=True) + "\n")
    except Exception as fehler:  # noqa: BLE001 - fail-open, nie Datei-Inhalt melden
        sys.stdout.write("{}\n")
        sys.stderr.write("disziplin_melder: Ausfall (%s)\n" % type(fehler).__name__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
