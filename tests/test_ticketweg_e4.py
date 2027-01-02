"""W-TICKETWEG-E4 - Beispiel 6 und Abnahme A8/A11 (Test-Schreiber, nicht der Bauer).

Quelle: BAUPLAN_SYS-TICKETWEG-01.md (Archiv), Karte E4 mit den
Punkten "Praezisierung aus #680". Beispiel 6 im Wortlaut:

  Gegeben eine Ticket-Sitzung in `Bau_System.worktrees/481`, wenn sie einen
  Pruefer-Ausfall mit Kennung `ticket-481` eintraegt, dann entsteht die Zeile mit
  dieser Kennung; `ticket-abc` und `set-random` brechen weiter ab.

Isolation: Akten nur als Wegwerf-Kopie (`test_befunde.Fall`), Ticket-Ordner nur unter
einem Tmp-Dach (`set_schalter.TICKET_DACH` per monkeypatch, in beiden Import-Formen
des Moduls). Kein
Lauf beruehrt die Befund-Ablage, die echte Sperrtafel oder den echten Ordner.

Tests mit "Schutz:" im Docstring sind schon vor dem Bau gruen und halten das Verhalten
fest, das der Bau nicht verschieben darf (E4 Grenze; die Set-Kennungen sind mit
W-ABBAU-11 entfallen, `ticket-<nr>` bleibt die einzige).
"""
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
_SCRIPTS = os.path.join(_REPO, "scripts")
for _p in (_SCRIPTS, _REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import befunde  # noqa: E402
import set_schalter  # noqa: E402
import test_befunde as tb  # noqa: E402  (Fall, lauf, Akten-Vorlagen, nicht kopiert)
from scripts import set_schalter as set_schalter_paket  # noqa: E402

_DATUM = "2026-10-30"

# --- Fixtures und Helfer ----------------------------------------------------

@pytest.fixture
def dach(tmp_path, monkeypatch):
    """Tmp-Ticket-Dach `<tmp>/Bau_System.worktrees`; beide Modul-Objekte gebogen,
    weil der Bau die Funktionen flach oder als `scripts.set_schalter` holen kann."""
    wurzel = tmp_path.resolve()
    pfad = wurzel / "Bau_System.worktrees"
    pfad.mkdir()
    wert = str(pfad).replace("\\", "/")
    if os.name == "nt":
        wert = wert.lower()
    wert = wert.rstrip("/") + "/"
    monkeypatch.setattr(set_schalter, "TICKET_DACH", wert)
    monkeypatch.setattr(set_schalter_paket, "TICKET_DACH", wert)
    return pfad


def _posix(pfad):
    return str(pfad).replace("\\", "/")


def _skript_ort(monkeypatch, ordner):
    """Laesst `befunde` so tun, als laege es unter `ordner`, und stellt das
    Arbeitsverzeichnis dorthin: `_eigenes_set` soll in beiden Faellen dasselbe sehen."""
    ordner.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(befunde, "__file__", str(ordner / "scripts" / "befunde.py"))
    monkeypatch.chdir(ordner)


def _add_ausfall(set_id, beleg=None):
    argv = ["add-ausfall", "--datum", _DATUM, "--set", set_id, "--modell", "m9",
            "--bild", "?", "--grund", "Pruefer antwortete nicht"]
    if beleg is not None:
        argv += ["--beleg", beleg]
    return tb.lauf(argv)


def _zeilen_mit_modell(f, modell="m9"):
    # Ticket #2019: neue Zeilen liegen in Einzeldateien, nicht mehr in der Hauptdatei.
    return [befunde.zellen(z) for _, _, z in befunde.ausfall_reihe() if modell in z]


def _hinweise():
    fehler, hinweise = [], []
    befunde.pruefe_ausfaelle(fehler, hinweise)
    return hinweise


# --- befunde.py: Eintrag und Kennungs-Pruefung (Beispiel 6, A8) ---------------

def test_beispiel_6_add_ausfall_ticket_481_schreibt_zeile(dach, monkeypatch):
    """Gegeben Ordner `.worktrees/481`, wenn add-ausfall mit `ticket-481` laeuft,
    dann entsteht genau eine Zeile mit dieser Kennung."""
    _skript_ort(monkeypatch, dach / "481")
    with tb.Fall() as f:
        code, out = _add_ausfall("ticket-481")
        assert code == 0, out
        zeilen = _zeilen_mit_modell(f)
        assert len(zeilen) == 1
        assert zeilen[0][:2] == [_DATUM, "ticket-481"]
        assert zeilen[0][3] == "?"
        assert tb.lauf(["check"])[0] == 0


@pytest.mark.parametrize("kennung", ["ticket-abc", "ticket-", "set-random"])
def test_beispiel_6_ungueltige_kennung_bricht_ab(kennung):
    """Schutz: Exit 3, die Akte bleibt bytegleich."""
    with tb.Fall() as f:
        vorher = f.ausfall.read_bytes()
        code, out = _add_ausfall(kennung)
        assert code == 3
        assert "Set-Muster" in out
        assert f.ausfall.read_bytes() == vorher


def test_add_ausfall_platzhalter_ohne_auto_marke_abgewiesen():
    """Schutz: `set-?` nur mit der auto-Marke der Automatik."""
    with tb.Fall() as f:
        vorher = f.ausfall.read_bytes()
        assert _add_ausfall("set-?")[0] == 3
        assert f.ausfall.read_bytes() == vorher


def test_add_ausfall_platzhalter_mit_auto_marke_erlaubt():
    """Schutz: `build.py:812` schreibt im Ticket-Ordner weiter `set-?` (Karte E4)."""
    with tb.Fall() as f:
        code, out = _add_ausfall("set-?", beleg="auto:lauf-1")
        assert code == 0, out
        zeilen = _zeilen_mit_modell(f)
        assert len(zeilen) == 1 and zeilen[0][1] == "set-?"


def test_einordnen_nimmt_ticket_kennung_an():
    with tb.Fall(ausfall=tb._offene_vorlage(sid="ticket-481")) as f:
        code, out = tb.lauf(tb._einordnen_args(f, **{"set-id": "ticket-481"}))
        assert code == 0, out
        assert befunde.zellen(befunde.reihe(befunde.lies(f.ausfall))[2][0][1])[3] == "A"


def test_offene_fragezeichen_nimmt_ticket_kennung_an():
    with tb.Fall(ausfall=tb._offene_vorlage(sid="ticket-481")):
        code, out = tb.lauf(["offene-fragezeichen", "--set-id", "ticket-481"])
        assert code == 0, out
        assert "offene Fragezeichen fuer ticket-481 (inklusive unbekannter Sets): 1" in out


def test_form_check_kein_set_muster_hinweis_fuer_ticket_zeile():
    with tb.Fall(ausfall=tb._offene_vorlage(sid="ticket-481")):
        assert not [h for h in _hinweise() if "Set-Muster" in h]


def test_form_check_set_muster_hinweis_bleibt_fuer_erfundene_kennung():
    """Schutz: Die Prüfung `:431` bleibt für alles andere scharf."""
    with tb.Fall(ausfall=tb._offene_vorlage(sid="set-random")):
        assert [h for h in _hinweise() if "Set-Muster" in h]


# --- befunde.py: die Zeilen-Seite kennt die frueheren Set-Kennungen ---------

def test_ticket_zeile_bleibt_fuer_set_einordenbar():
    """Schutz: Der Ticket-Ordner wird weggeworfen, die Zeile darf nicht verwaisen."""
    with tb.Fall(ausfall=tb._offene_vorlage(sid="ticket-481")) as f:
        code, out = tb.lauf(tb._einordnen_args(f, **{"set-id": "set-" "r-1"}))
        assert code == 0, out
        assert "fremden Set" not in out
        assert befunde.zellen(befunde.reihe(befunde.lies(f.ausfall))[2][0][1])[3] == "A"


def test_ticket_zeile_zaehlt_bei_set_als_unbekannt():
    """Schutz: `offene-fragezeichen` mit einer frueheren Set-Kennung zaehlt die Ticket-Zeile mit."""
    with tb.Fall(ausfall=tb._offene_vorlage(sid="ticket-481")):
        code, out = tb.lauf(["offene-fragezeichen", "--set-id", "set-" "r-1"])
        assert code == 0, out
        assert "(inklusive unbekannter Sets): 1" in out


def test_set_zeile_wird_von_ticket_sitzung_eingeordnet():
    with tb.Fall(ausfall=tb._offene_vorlage(sid="set-" "r-2")) as f:
        code, out = tb.lauf(tb._einordnen_args(f, **{"set-id": "ticket-481"}))
        assert code == 0, out
        assert befunde.zellen(befunde.reihe(befunde.lies(f.ausfall))[2][0][1])[3] == "A"
        code, out = tb.lauf(["offene-fragezeichen", "--set-id", "ticket-481"])
        assert code == 0, out
        assert "(inklusive unbekannter Sets): 0" in out


# --- befunde.py: _eigenes_set -------------------------------------------------

def test_eigenes_set_im_ticket_ordner(dach, monkeypatch):
    _skript_ort(monkeypatch, dach / "481")
    assert befunde._eigenes_set() == "ticket-481"


@pytest.mark.parametrize("ordner, erwartet", [
    ("01_Agent_987", "set-?"),
    ("anderswo", "set-?"),
    ("Bau_System.worktrees/abc", "set-?"),
])
def test_eigenes_set_ausserhalb_wie_bisher(dach, tmp_path, monkeypatch, ordner, erwartet):
    """Schutz: nur der Ticket-Ordner unter dem Dach liefert eine Kennung; jeder
    andere Ort (auch ein Ordner mit einstiger Set-Suffix-Form) bleibt `set-?`
    (W-ABBAU-11: die Set-Ableitung ist entfallen, `ticket-<nr>` ist die einzige)."""
    _skript_ort(monkeypatch, tmp_path.resolve() / ordner)
    assert befunde._eigenes_set() == erwartet


# --- Set-Ableitung (A11) entfallen mit W-ABBAU-11: die Set-Kennungen sind aus dem
#     Code; `ticket-<nr>` ist die einzige Kennung, der Ticket-Weg bleibt gruen.

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
