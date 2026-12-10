"""Entscheidung je Aufgabe aus den Läufen (Ticket #3073, Plan W5 (3) und (4)).

Alle Schwellen sind Anteile, damit n = 9 und n = 18 Läufe gleich urteilen. Alle Werte sind
BAUCH (ungemessen); Quelle: Wahl des Plan-Autors, Plan "Pipeline-Werte", Zeile "Schwellen der
Entscheidung"; Prüfung an der K0-Messung des Probelaufs (E5).

Konsequenz zu enger Werte: viele "unentschieden" (mehr Läufe). Zu weite: Einbrüche rutschen durch
und Instrumentenrauschen wird zum Kandidaten. Ein Kandidat ist nur ein Vorschlag an Hans, kein
Wirkungslosigkeits-Beweis (Plan W5, Rauschen).
"""

from fractions import Fraction

# 1/9 · Plan W5 (3) (a), (c) · ein Lauf bei n = 9; darunter gilt die Aufgabe als nicht messbar,
# der Kandidat-Abstand g - s darf höchstens so groß sein.
EIN_NEUNTEL = Fraction(1, 9)
# 8/9 · Plan W5 (3) (b)-(d) · Grundquote, ab der die Aufgabe als stabil gilt (acht von neun Läufen).
STABIL = Fraction(8, 9)
# 3/9 · Plan W5 (3) (d), (e) · Abstand g - s, ab dem die Regel-Gruppe bleibt (drei Läufe bei n = 9).
BLEIBT_AB = Fraction(3, 9)
# 2/3 · Plan W5 (3) Einbruch-Satz · eine Fassung gilt als eingebrochen, wenn sie in der Grundmessung
# mindestens so viele bestand und ohne die Regel-Gruppe keinen Lauf mehr.
EINBRUCH_GRUND = Fraction(2, 3)
# 9/10 und 1/10 · Plan W5 (4) (27 von 30 mit K0, höchstens 3 von 30 ohne) · gültiger Prüfaufbau.
K0_MIT_MINDESTENS = Fraction(9, 10)
K0_OHNE_HOECHSTENS = Fraction(1, 10)

# 3 · Plan W4 (3 Fassungen je Aufgabe) · Konsequenz: andere Zahl = anderer Prüfsatz, die Anteile gelten dann neu.
FASSUNGEN = 3

NICHT_MESSBAR = "nicht messbar"
UNENTSCHIEDEN = "unentschieden, mehr Wiederholungen"
KANDIDAT = "Kandidat"
BLEIBT = "bleibt"


def _einbruch(n, je_fassung):
    """Eine Fassung bricht ein: gf >= 2/3 und sf = 0. je_fassung: {name: (gf, sf)} mit n/3 Läufen je Fassung."""
    pro_fassung = Fraction(n, len(je_fassung))
    return any(Fraction(gf) / pro_fassung >= EINBRUCH_GRUND and sf == 0 for gf, sf in je_fassung.values())


def entscheide(n, grund, ohne, je_fassung):
    """Urteil je Aufgabe nach Plan W5 (3), Reihenfolge (a) bis (e).

    n: Läufe der Aufgabe je Regelstand; grund = G (bestanden in der Grundmessung);
    ohne = S (bestanden ohne die Regel-Gruppe); je_fassung: {name: (gf, sf)}, PFLICHT, genau
    FASSUNGEN Einträge, deren Summen G und S ergeben. Ohne Fassungsdaten kann der Einbruch-Satz
    (Plan W5 (3)) nicht gelten; ein Kandidat wäre dann ungeprüft, also ist das ein Fehler (ValueError).
    Abgebrochene Läufe zählen nicht mit (Fehler, nicht durchgefallen, Plan Pipeline-Werte)."""
    if not je_fassung or len(je_fassung) != FASSUNGEN:
        raise ValueError(f"je_fassung ist Pflicht und braucht genau {FASSUNGEN} Fassungen (Plan W5 (3), Einbruch-Satz)")
    if sum(gf for gf, _ in je_fassung.values()) != grund or sum(sf for _, sf in je_fassung.values()) != ohne:
        raise ValueError("je_fassung passt nicht zu G und S (Summen der Fassungen müssen G und S ergeben)")
    g, s = Fraction(grund, n), Fraction(ohne, n)
    if g <= EIN_NEUNTEL:
        return NICHT_MESSBAR
    if g < STABIL:
        return UNENTSCHIEDEN
    if _einbruch(n, je_fassung) or g - s >= BLEIBT_AB:
        return BLEIBT
    if g - s <= EIN_NEUNTEL:
        return KANDIDAT
    return UNENTSCHIEDEN


def aufbau_gueltig(k0_mit, k0_ohne, n=30):
    """Positiv-Kontrolle K0 (Plan W5 (4)): Marke mit K0-Regel bei mindestens 27 von 30, ohne bei höchstens 3 von 30.
    n = 30 Läufe: alle 30 Fälle, ein Durchgang (Plan Pipeline-Werte, K0-Stichprobe)."""
    return Fraction(k0_mit, n) >= K0_MIT_MINDESTENS and Fraction(k0_ohne, n) <= K0_OHNE_HOECHSTENS
