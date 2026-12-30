"""Gemeinsame echte Ablage-Naht für die Worker-Regressionstests (kein gh)."""
import worker_ablage as wa
import worker_start as ws


def wahl_aus_testdaten(paare, *, traeger=None, benutzt=()):
    """Echte Wahl, aber nur eingespeiste Daten; kein Karten-/Registry-Zugriff."""
    import os
    import pytest
    import eskalation
    import modellkarte
    import pruefer_rotation
    karte = {p: dict(freigabe={"routing"}, basismodell=p[1])
             for p in (paare if traeger is None else traeger)}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(modellkarte, "kategorie_quelle", lambda: karte)
        mp.setattr(pruefer_rotation, "sortiere", lambda roh, **kw: roh)
        mp.setattr(eskalation, "kandidaten", lambda *a, **kw: [
            dict(cli=c, model=m, familie="Test", konto="test") for c, m in paare])
        return eskalation.waehle("worker", kontingent=False, benutzt=benutzt,
            rotation_pfad=os.devnull, melder=lambda text: None)


class AblageAussen(ws.Aussen):
    def __init__(self, root):
        super().__init__(root)
        self.laeufe = []
        self.ticket_kommentare = []
        self._vorbereitet = False

    def vorberichte(self, routine, berichte):
        if not self._vorbereitet:
            for bericht in berichte:
                wa.lauf_schreiben(routine, "bericht", bericht["body"], [], False)
            self._vorbereitet = True
        return super().berichte(routine)

    def bericht_ablegen(self, routine, art, body, melden, handlung, **metadaten):
        nr = super().bericht_ablegen(routine, art, body, melden, handlung, **metadaten)
        # #5115 E4 (f): `lage_lesen()` liefert den juengsten Lauf nach `gestartet`, nicht mehr die hoechste id; die
        # gerade geschriebene Zeile wird darum ueber ihre id gelesen (Pruefung unveraendert, nur die Lesenaht).
        with wa._verbindung() as db:
            self.laeufe.append(dict(db.execute("SELECT * FROM laeufe WHERE id=?", (nr,)).fetchone()))
        return nr

    def gh_schreiben(self, *args):
        raise AssertionError("Worker darf nicht an GitHub schreiben: %r" % (args,))

    def ticket_kommentieren(self, nr, text):
        """Alle abgeleiteten Worker-Attrappen zeichnen nur auf, ohne gh."""
        self.ticket_kommentare.append((str(nr), text))


def texte(fake):
    return [lauf["body"] for lauf in fake.laeufe]


def handlungen(fake):
    return [True for lauf in fake.laeufe if lauf["handlung"]]
