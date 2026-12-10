"""Beispiel 2, Teil 1 (#3236) als ausfuehrbarer Test.

Test-Schreiber, nicht Bauer: Der Test ist gegen die festgelegte
Schnittstelle von `scripts/praxis_lauf.py` geschrieben, ohne den
Bau-Code zu lesen. Er darf vor dem Bau rot sein.

Beispiel 2, Teil 1 (dieser Test): Praxis-Lauf mit absichtlich rotem
Schritt -> Ergebnis rot, Befund-Weg genau einmal aufgerufen;
Papier-Ticket -> Grund-Lauf. Teil 2 ("Ticket bleibt offen") gehoert
nicht in diesen Test.

Belegt: Beispiel 2 (Ticket gemergt + Praxis-Lauf fehlschlaegt ->
Ticket offen + Befund-Akte), den Baustein "Praxis-Lauf fehlschlaegt"
(rot) und "Befund-Akte entsteht ueber das Befund-Werkzeug"
(befund_fn genau einmal); Beispiel 2, Zusatz "reines Papier-Ticket
bekommt den Grund-Lauf der Kette".
"""
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
# Projekt-Muster: conftest stellt sys.path am Sitzungsende wieder her.
if str(WURZEL / "scripts") not in sys.path:
    sys.path.insert(0, str(WURZEL / "scripts"))

from praxis_lauf import marke_lesen, praxis_lauf, schritte_fuer, Schritt  # noqa: E402

NR = 4321
SHA = "a" * 40  # fester Wegwerf-Sha in voller Laenge, wie ein echter commit


def _fn_register(nr, text):
    """Fake-Kommentar/Befund: zeichnet (nr, text) auf."""
    _fn_register.aufrufe.append((nr, text))


_fn_register.aufrufe = []


def _gruen_schritt(name):
    return Schritt(name=name, argv=[sys.executable, "-c", "import sys; sys.exit(0)"])


def _rot_schritt(name, code=3):
    return Schritt(
        name=name, argv=[sys.executable, "-c", "import sys; sys.exit(%d)" % code]
    )


def test_rot_lauf_befund_genau_einmal(tmp_path):
    """Roter Schritt: Ergebnis rot, befund_fn genau einmal mit derselben
    Nummer, kommentar_fn genau einmal, beide Schritte im Protokoll.

    Roehren-Ordnung: der rote Schritt zuerst, der gruene danach — der gruene
    muss trotzdem laufen (Fuehrt alle Schritte aus, auch nach einem roten).
    """
    kommentar = list()
    befunde = list()
    ergebnis = praxis_lauf(
        NR,
        [_rot_schritt("rot"), _gruen_schritt("gruen")],
        commit=SHA,
        art="code",
        kommentar_fn=lambda nr, text: kommentar.append((nr, text)),
        befund_fn=lambda nr, text: befunde.append((nr, text)),
    )

    assert ergebnis.gruen is False
    assert len(befunde) == 1, "Befund-Weg genau einmal"
    assert befunde[0][0] == NR, "Befund mit derselben Nummer"
    assert len(kommentar) == 1, "Kommentar genau einmal"

    erste = ergebnis.protokoll.splitlines()[0]
    muster = r"^PRAXIS-LAUF ROT commit=%s datum=\d{4}-\d{2}-\d{2} art=code$" % re.escape(SHA)
    assert re.match(muster, erste), erste

    assert len(ergebnis.schritte) == 2
    assert ergebnis.schritte[0].name == "rot"
    assert ergebnis.schritte[0].exit_code == 3
    assert ergebnis.schritte[0].gruen is False
    assert ergebnis.schritte[1].name == "gruen"
    assert ergebnis.schritte[1].exit_code == 0
    assert ergebnis.schritte[1].gruen is True
    assert "rot" in ergebnis.protokoll and "gruen" in ergebnis.protokoll


def test_gegenprobe_gruen_befund_nie(tmp_path):
    """Nur gruene Schritte: Ergebnis gruen, befund_fn nie aufgerufen,
    Marke im Protokoll traegt gruen=True."""
    kommentar = list()
    befunde = list()
    ergebnis = praxis_lauf(
        NR,
        [_gruen_schritt("a"), _gruen_schritt("b")],
        commit=SHA,
        art="code",
        kommentar_fn=lambda nr, text: kommentar.append((nr, text)),
        befund_fn=lambda nr, text: befunde.append((nr, text)),
    )

    assert ergebnis.gruen is True
    assert befunde == [], "bei Gruen nie befund_fn"
    assert len(kommentar) == 1
    marke = marke_lesen(ergebnis.protokoll)
    assert marke is not None
    assert marke["gruen"] is True
    assert marke["commit"] == SHA
    assert marke["art"] == "code"


def test_papier_grund_lauf(tmp_path):
    """Papier-Ticket: genau der Grund-Lauf der Kette — wieder, lage, landen
    in dieser Reihenfolge; landen traegt --nur-pruefen und --papier."""
    schritte = schritte_fuer("papier", 1, tmp_path / "k", tmp_path)

    namen = [s.name for s in schritte]
    assert namen == ["wieder", "lage", "landen"], namen
    landen = schritte[2]
    assert "--nur-pruefen" in landen.argv
    assert "--papier" in landen.argv
