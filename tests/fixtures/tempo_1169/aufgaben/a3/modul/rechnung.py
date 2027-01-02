"""Rechnungen aus einer CSV-Datei berechnen (Fixture A3, Ticket #1169).

Eingabe: CSV mit den Spalten artikel;menge;einzelpreis (Semikolon, Dezimalpunkt).
Ausgabe: Rechnungssummen mit Rabatt und Mehrwertsteuer in Euro und Cent.
"""
import csv
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
MWST_NORMAL = Decimal("0.19")
MWST_ERMAESSIGT = Decimal("0.07")
RABATT_GRENZE = Decimal("1000.00")
RABATT_SATZ = Decimal("0.05")
PACKUNG = 12


@dataclass
class Position:
    artikel: str
    menge: int
    einzelpreis: Decimal

    def netto(self):
        """Nettobetrag der Position (Menge mal Einzelpreis), auf Cent gerundet."""
        return (self.einzelpreis * self.menge).quantize(CENT, rounding=ROUND_HALF_UP)


def lade_positionen(pfad):
    """Liest alle Positionen aus der CSV-Datei.

    Leere Zeilen werden uebersprungen, eine ungueltige Menge ist ein Fehler.
    """
    datei = open(pfad, newline="", encoding="utf-8")
    leser = csv.DictReader(datei, delimiter=";")
    positionen = []
    for nummer, zeile in enumerate(leser, start=2):
        if not any(zeile.values()):
            continue
        try:
            menge = int(zeile["menge"])
        except ValueError:
            raise ValueError("Zeile %d: ungueltige Menge %r" % (nummer, zeile["menge"]))
        if menge <= 0:
            raise ValueError("Zeile %d: Menge muss positiv sein" % nummer)
        preis = Decimal(zeile["einzelpreis"])
        positionen.append(Position(zeile["artikel"].strip(), menge, preis))
    return positionen


def netto_summe(positionen):
    """Summe aller Nettobetraege."""
    summe = Decimal("0.00")
    for position in positionen:
        summe += position.netto()
    return summe


def rabatt(summe):
    """Mengenrabatt: ab einer Nettosumme von 1000 Euro (einschliesslich) 5 Prozent.

    Rueckgabe ist der Rabattbetrag, kaufmaennisch auf Cent gerundet.
    """
    if summe > RABATT_GRENZE:
        return (summe * RABATT_SATZ).quantize(CENT, rounding=ROUND_HALF_UP)
    return Decimal("0.00")


def mehrwertsteuer(betrag, satz=MWST_NORMAL):
    """Mehrwertsteuer auf einen Betrag, kaufmaennisch auf ganze Cent gerundet.

    Beispiel: 10,05 Euro bei 19 Prozent ergibt 1,91 Euro (nicht 1,90).
    """
    return (betrag * satz).quantize(CENT, rounding=ROUND_DOWN)


def volle_packungen(menge):
    """Anzahl vollstaendiger Packungen zu je 12 Stueck; angebrochene zaehlen nicht."""
    return (Decimal(menge) / PACKUNG).to_integral_value(rounding=ROUND_DOWN)


def pruefe_menge(menge, bestand):
    """True, wenn die bestellte Menge den Bestand nicht ueberschreitet."""
    return menge <= bestand


def versandkosten(summe):
    """Versand kostet 4,90 Euro; ab 50 Euro Warenwert ist er frei."""
    if summe >= Decimal("50.00"):
        return Decimal("0.00")
    return Decimal("4.90")


def rechnung(positionen, ermaessigt=False):
    """Berechnet alle Summen der Rechnung als Dictionary."""
    netto = netto_summe(positionen)
    abzug = rabatt(netto)
    nach_rabatt = netto - abzug
    satz = MWST_ERMAESSIGT if ermaessigt else MWST_NORMAL
    steuer = mehrwertsteuer(nach_rabatt, satz)
    versand = versandkosten(nach_rabatt)
    return {
        "netto": netto,
        "rabatt": abzug,
        "mwst": steuer,
        "versand": versand,
        "brutto": nach_rabatt + steuer + versand,
    }


def schreibe_rechnung(pfad, positionen, ermaessigt=False):
    """Schreibt die Rechnung als einfache Textdatei."""
    summen = rechnung(positionen, ermaessigt)
    with open(pfad, "w", encoding="utf-8") as f:
        for position in positionen:
            f.write("%-20s %5d x %10s = %12s\n" % (
                position.artikel, position.menge, position.einzelpreis, position.netto()))
        f.write("-" * 52 + "\n")
        for name in ("netto", "rabatt", "mwst", "versand", "brutto"):
            f.write("%-20s %31s\n" % (name, summen[name]))
    return summen
