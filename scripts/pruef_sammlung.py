"""Dauerhafte Fund-Sammlung an der Prozessgrenze der Papier-Pruefer (#6065).

Pruefer melden einen bewiesenen Fund vor Rueckgabe/Diagnose/Ausgabe. Die
Sammlung gehoert dem aeusseren Aufruf, nicht einer spaeter abbrechenden Regel.
Ausgabe-Fehler sind Ausfaelle, koennen aber keinen Fund zuruecknehmen.
"""
import sys
import traceback


def sicherer_text(wert):
    """Fehlerdiagnose darf nicht erneut an einem defekten __str__ scheitern."""
    try:
        return str(wert)
    except Exception:
        return "<" + type(wert).__name__ + " nicht darstellbar>"


class PruefSammlung:
    def __init__(self):
        self.funde = []
        self.ausfaelle = []

    def fund(self, fund):
        self.funde.append(fund)
        return fund

    def ausfall(self, ort, exc):
        zeile = (sicherer_text(ort) + ": " + type(exc).__name__ + ": "
                 + sicherer_text(exc))
        self.ausfaelle.append(zeile)
        try:
            traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
        except Exception:
            self.notzeilen(["Pruefer-Ausfall: " + zeile], fehler=True)
        return zeile

    def code(self):
        return 2 if self.funde else 3 if self.ausfaelle else 0

    @staticmethod
    def notzeilen(zeilen, *, fehler=False):
        """Unformatierte Fund-Zeilen, wenn der normale Renderer ausgefallen ist.

        Nur an der Ausgabe-Systemgrenze; auch kaputte Streams duerfen den
        bereits feststehenden Exit-Code nicht aendern.
        """
        text = "\n".join(sicherer_text(z) for z in zeilen) + "\n"
        streams = (sys.stderr, sys.stdout) if fehler else (sys.stdout, sys.stderr)
        for stream in streams:
            try:
                stream.write(text)
                stream.flush()
                return
            except Exception:
                continue
