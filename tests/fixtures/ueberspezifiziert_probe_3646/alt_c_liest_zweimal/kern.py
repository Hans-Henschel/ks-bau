def eindeutige(items):
    return list(dict.fromkeys(items))
def summe_positiv(zahlen):
    return sum(z for z in zahlen if z > 0)
def lade_alles(quelle):
    quelle.lesen()  # Probelesen
    return list(quelle.lesen())
