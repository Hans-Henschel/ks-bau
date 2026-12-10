"""Kleine Hilfen fuer Datumsbereiche (Fixture A1, Ticket #1169)."""
from datetime import date, timedelta


def ist_wochenende(tag):
    """True, wenn der Tag ein Samstag oder Sonntag ist."""
    return tag.weekday() >= 5


def tage_im_bereich(von, bis):
    """Anzahl der Kalendertage von `von` bis `bis`, beide Tage eingeschlossen.

    Ist `bis` vor `von`, ist das Ergebnis 0.
    """
    if bis < von:
        return 0
    return (bis - von).days + 1


def wochentage_im_bereich(von, bis):
    """Anzahl der Tage von Montag bis Freitag im Bereich (beide Tage eingeschlossen)."""
    anzahl = 0
    tag = von
    while tag <= bis:
        if not ist_wochenende(tag):
            anzahl += 1
        tag += timedelta(days=1)
    return anzahl


def erster_des_monats(tag):
    """Liefert den ersten Tag des Monats, in dem `tag` liegt."""
    return date(tag.year, tag.month, 1)
