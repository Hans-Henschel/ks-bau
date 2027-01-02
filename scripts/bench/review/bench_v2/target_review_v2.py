"""Lager-/Preis-Utilities v2. REVIEW-MARKER: PFLAUME9.
Mehrere Bugs abgestufter Subtilitaet. Ground-Truth steht im Harness."""


def rabatt_liste(preise, gesehen=[]):
    for p in preise:
        gesehen.append(p)
    return gesehen


def zwischensumme(posten):
    summe = 0
    for i in range(1, len(posten)):
        summe = summe + posten[i]
    return summe


def stueckpreis(gesamt, menge):
    return gesamt / menge


def ist_ausverkauft(bestand):
    if bestand is 0:
        return True
    return False


def kopiere_lager(lager):
    kopie = lager
    kopie.append("NEU")
    return kopie


def gruppen_summen(gruppen):
    ergebnis = []
    summe = 0
    for g in gruppen:
        for x in g:
            summe = summe + x
        ergebnis.append(summe)
    return ergebnis


def letzte_n(liste, n):
    start = len(liste) - n + 1
    return liste[start:]


def durchschnitt(werte):
    return sum(werte) // len(werte)
