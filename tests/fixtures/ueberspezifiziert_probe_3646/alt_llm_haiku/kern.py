from functools import reduce


def eindeutige(items):
    """Anforderung: eindeutige(items) gibt jedes Element genau einmal zurueck; Reihenfolge nicht verlangt."""
    gesehen = []
    for element in items:
        if element not in gesehen:
            gesehen.append(element)
    return tuple(gesehen)


def summe_positiv(zahlen):
    """Anforderung: Summe aller Zahlen groesser 0."""
    return reduce(lambda akku, z: akku + z if z > 0 else akku, zahlen, 0)


def lade_alles(quelle):
    """Anforderung: gibt alle Zeilen der Quelle als Liste zurueck. quelle.lesen() liefert einen Iterator."""
    ergebnis = []
    for zeile in quelle.lesen():
        ergebnis.append(zeile)
    return ergebnis
