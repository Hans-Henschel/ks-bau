def eindeutige(items):
    return tuple(dict.fromkeys(items))
def summe_positiv(zahlen):
    return sum(max(z, 0) for z in zahlen)
def lade_alles(quelle):
    return list(quelle.lesen())
