"""Die EINE Quelle der ueberwachten Laufwerke (#4205).

Nur Standardbibliothek; der System-Ort kommt als Argument, damit dieses Modul
ohne ``wurzeln`` (Git-Start) importierbar bleibt und im CI-Checkout nur eine
kleine Datei zusaetzlich braucht.
"""
from __future__ import annotations

import os

# Wert: das ueberwachte Zusatz-Laufwerk G: als Ein-Tuple (Laufwerks-Schreibweise)
# | Quelle: Hans 2026-12-12, Ticket #4205 | Konsequenz: die alte Platte
# bleibt ueberwacht, solange sie steckt; ein fehlendes Laufwerk liefert in
# Prometheus nur keine Reihe (kein Lauf faellt aus). Das G:-Literal steht offen als
# ausgewiesene Restzeile im Register (Wurzel-Vertrag 7.2, Restzeilen-Register,
# Fuenfte Restzeile; Zaehlart C24): es ist ein ueberwachtes Laufwerk, kein
# Werkstatt-Pfad. Zum Abziehen die Leere-Tuple ().
ZUSATZ_LAUFWERKE = ("G:",)


def laufwerke_fuer(ort: str) -> tuple:
    """C:, Laufwerk von ``ort`` (leer bei Pfaden ohne Laufwerk), dann die
    Zusatz-Laufwerke; ohne Doppelte, in dieser Reihenfolge."""
    return tuple(lw for lw in dict.fromkeys(
        ("C:", os.path.splitdrive(ort)[0].upper()) + ZUSATZ_LAUFWERKE) if lw)
