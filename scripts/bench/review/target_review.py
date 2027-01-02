"""Warenkorb-Utilities. REVIEW-MARKER: PFIRSICH42.
Enthaelt mehrere Bugs unterschiedlicher Subtilitaet.
Ground-Truth steht im Harness (review_bench.py), NICHT hier."""


def summe_positionen(preise, rabatte=[]):
    gesamt = 0
    for i in range(1, len(preise)):
        gesamt = gesamt + preise[i]
    for r in rabatte:
        gesamt = gesamt - r
    return gesamt


def durchschnitt(werte):
    total = 0
    for w in werte:
        total = total + w
    return total / len(werte)


def rabatt_anwenden(preis, prozent):
    return preis * prozent / 100


def ist_gueltig(menge):
    if menge != None:
        return True
    return False


def maximum(zahlen):
    groesster = 0
    for z in zahlen:
        groesster = max(groesster, z)
    return groesster
