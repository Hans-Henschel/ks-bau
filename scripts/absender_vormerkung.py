"""W4: einmalige Absender-Vormerkungen, atomar unter dem Ablage-Schloss.

Nur vormerken ist fail-open (Kommentarversand darf nicht scheitern).
Lesefehler beim Abgleich werfen; der Herzschlag protokolliert und weckt.
"""
import hashlib
import math
import os
import sys
import time

import ablage_zustand

# Quelle: Bauplan W4, Pipeline-Werte. Fenster inklusiv, GitHub-Erstellzeit
# gegen lokale Vormerkzeit; Verfall erlaubt Rueckstau bis 24 Stunden.
VORHER_S = 120
NACHHER_S = 600
VERFALL_S = 24 * 3600
DATEI = "absender.json"
SESSION_ENV = "ORCA_AGENT_SESSION_ID"
# Quelle: Repository des Herzschlag-Workflows .github/workflows/ks-herzschlag.yml;
# origin = https://github.com/Hans-Henschel/kalter-stern.git, Audit W4 R1 A2.
HERZSCHLAG_REPO = "Hans-Henschel/kalter-stern"


class VormerkungFehler(RuntimeError):
    """Keine sichere Aussage ueber eine Vormerkung moeglich."""


def fingerabdruck(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n").rstrip()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _ablage_fehler(_meldung):
    # Keine Identitaeten/Pfade/Dateiinhalte aus fremden Fehlertexten ausgeben.
    raise VormerkungFehler("absender.json nicht sicher lesbar/schreibbar")


def _aufraeumen(eintraege, jetzt):
    for key in list(eintraege):
        liste = eintraege[key]
        if not isinstance(liste, list):
            raise VormerkungFehler("absender.json: Eintragsliste fehlt")
        for eintrag in liste:
            if (not isinstance(eintrag, dict) or set(eintrag) != {"zeit"}
                    or isinstance(eintrag["zeit"], bool)
                    or not isinstance(eintrag["zeit"], (int, float))
                    or not math.isfinite(eintrag["zeit"])):
                raise VormerkungFehler("absender.json: ungueltige Zeit")
        frisch = [e for e in liste if jetzt - e["zeit"] <= VERFALL_S]
        if frisch:
            eintraege[key] = frisch
        else:
            del eintraege[key]
    return eintraege


def _aendere(funktion):
    if not ablage_zustand.aendere(DATEI, funktion, melder=_ablage_fehler):
        raise VormerkungFehler("absender.json nicht geschrieben")


def vormerken(ticket, text):
    """True = geschrieben; False = ohne Sitzung/Text oder lauter Ablagefehler.

    Aeussere Systemgrenze: NIE den Kommentarversand verhindern. Keine Kennung
    oder Kommentartexte in Fehlerausgaben. Worker ohne Sitzung sind still.
    """
    sitzung = os.environ.get(SESSION_ENV)
    if not sitzung or not text:
        return False
    try:
        key = f"{ticket}:{sitzung}:{fingerabdruck(text)}"
        jetzt = time.time()

        def anhaengen(eintraege):
            _aufraeumen(eintraege, jetzt)
            if key not in eintraege:
                eintraege[key] = []
            eintraege[key].append({"zeit": jetzt})
            return eintraege

        _aendere(anhaengen)
        return True
    except Exception:
        # Explizit verlangter Total-Guard an der Versandgrenze, kein interner
        # Shape-Fallback. Auch ein kaputtes stderr darf Versand nicht verhindern.
        try:
            sys.stderr.write("vormerkung_fehler: Vormerkung nicht geschrieben\n")
        except Exception:
            pass
        return False


def verbrauche(ticket, text, sitzung, erstellt, *, trocken=False):
    """Naechsten passenden Eintrag genau einmal konsumieren; Fehler werfen.

    trocken prueft denselben Abgleich ohne Verbrauch/Schreibzugriff.
    """
    key = f"{ticket}:{sitzung}:{fingerabdruck(text)}"
    jetzt = time.time()
    getroffen = False

    class Unveraendert(Exception):
        """Callback ohne Schreibbedarf unter dem Schloss verlassen."""

    def abgleichen(eintraege):
        nonlocal getroffen
        vorher = dict(eintraege)
        _aufraeumen(eintraege, jetzt)
        if key in eintraege:
            liste = eintraege[key]
            kandidaten = [i for i, e in enumerate(liste)
                          if e["zeit"] - VORHER_S <= erstellt <= e["zeit"] + NACHHER_S]
            if kandidaten:
                i = min(kandidaten, key=lambda i: (abs(erstellt - liste[i]["zeit"]),
                                                   liste[i]["zeit"]))
                getroffen = True
                del liste[i]
                if not liste:
                    del eintraege[key]
        if not trocken and not getroffen and eintraege == vorher:
            raise Unveraendert
        return eintraege

    if trocken:
        abgleichen(ablage_zustand.lies(DATEI, melder=_ablage_fehler))
    else:
        try:
            _aendere(abgleichen)
        except Unveraendert:
            pass  # Kein Treffer und kein Verfall: keine Datei austauschen.
    return getroffen
