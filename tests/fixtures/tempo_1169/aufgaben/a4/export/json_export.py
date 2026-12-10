"""JSON-Export (Fixture A4, Ticket #1169)."""
import json


def export_json(zeilen, ziel):
    """Schreibt die Zeilen (Liste von Dictionaries) als JSON-Datei nach `ziel`."""
    with open(ziel, "w", encoding="utf-8") as f:
        json.dump(list(zeilen), f, ensure_ascii=False, indent=2)
    return len(zeilen)
