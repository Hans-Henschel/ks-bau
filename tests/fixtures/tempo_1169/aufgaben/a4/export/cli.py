"""Kommandozeile fuer den Export."""
import argparse

from export.registry import exportiere, format_namen

BEISPIEL_ZEILEN = [
    {"id": 1, "name": "Mueller, Anna", "ort": "Koeln", "adresse": {"strasse": "Ring 5", "plz": "50667"}},
    {"id": 2, "name": "Schmidt", "ort": "Bonn", "notiz": "sagt: \"bitte anrufen\"\nSpaeter"},
]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Beispieldaten exportieren")
    parser.add_argument("--format", choices=["json"], default="json")
    parser.add_argument("--ziel", required=True)
    args = parser.parse_args(argv)
    anzahl = exportiere(args.format, BEISPIEL_ZEILEN, args.ziel)
    print("%d Zeilen exportiert (verfuegbar: %s)" % (anzahl, ", ".join(format_namen())))


if __name__ == "__main__":
    main()
