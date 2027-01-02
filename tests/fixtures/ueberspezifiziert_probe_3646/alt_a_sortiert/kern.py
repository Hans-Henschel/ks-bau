"""Korrekte ABWEICHENDE Umsetzung (erfuellt die Anforderung, andere Details)."""
def eindeutige(items):
    return sorted(set(items), key=lambda x: (str(type(x)), x))

def summe_positiv(zahlen):
    t = 0
    for z in zahlen:
        if z > 0:
            t += z
    return t

def lade_alles(quelle):
    ergebnis = []
    it = quelle.lesen()
    for z in it:
        ergebnis.append(z)
    return ergebnis
