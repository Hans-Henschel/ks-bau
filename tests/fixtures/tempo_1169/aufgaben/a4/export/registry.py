"""Welche Export-Formate es gibt und wie man eines aufruft."""
from export.json_export import export_json

FORMATE = {
    "json": {"funktion": export_json, "endung": ".json"},
}


def format_namen():
    return sorted(FORMATE)


def exportiere(format_name, zeilen, ziel):
    """Ruft den Export des gewaehlten Formats auf; unbekannte Formate sind ein Fehler."""
    if format_name not in FORMATE:
        raise KeyError("Unbekanntes Format: %s" % format_name)
    return FORMATE[format_name]["funktion"](zeilen, ziel)
