"""Anforderung: eindeutige(items) gibt jedes Element genau einmal zurueck; Reihenfolge nicht verlangt."""

def eindeutige(items):
    return list(dict.fromkeys(items))

def summe_positiv(zahlen):
    """Anforderung: Summe aller Zahlen groesser 0."""
    return sum((z for z in zahlen if 0 < z))

def lade_alles(quelle):
    """Anforderung: gibt alle Zeilen der Quelle als Liste zurueck."""
    return [z for z in quelle.lesen()]
