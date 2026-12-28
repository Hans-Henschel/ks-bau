"""Gemeinsame Absender-Endmarke, ohne Projekt-Imports."""

# Gemeinsame, CLI-taugliche Endmarke: keine Shell-Metazeichen < > |.
ABSENDER_MARKE = "[ks-absender:maschine]"


def hat_absender_marke(text: str) -> bool:
    """Nur letzte nichtleere Zeile, exakt; eine Erwaehnung im Satz zaehlt nicht."""
    zeilen = [z for z in text.splitlines() if z.strip()]
    return bool(zeilen) and zeilen[-1] == ABSENDER_MARKE


def ohne_absender_marke(text: str) -> str:
    """Unmarkierter Vergleich fuer bestehende Wecker; entfernt nur die echte Endmarke."""
    if not hat_absender_marke(text):
        return text
    return text.rstrip().rsplit('\n', 1)[0] if '\n' in text.rstrip() else ''


def mit_absender_marke(text: str) -> str:
    return text if hat_absender_marke(text) else text + '\n' + ABSENDER_MARKE


