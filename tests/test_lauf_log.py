#!/usr/bin/env python3
"""Tests fuer scripts/lauf_log.py (W-LAUFBERICHT W2).

Deckt:
  * Namens-Ableitung mit welle_id  -> <welle>_<werkzeug>_<runkey>.log (kollisionssicher)
  * Namens-Ableitung ohne welle_id -> <werkzeug>_<set>_<runkey>.log
  * KOLLISIONSSICHER: zwei Laeufe DERSELBEN welle_id + versch. pruefung_id
    erzeugen ZWEI Dateien (kein Ueberschreiben, PC-120)
  * Schreiben + Ruecklesen des Textes (UTF-8, Ordner wird angelegt)
  * Schreibfehler bricht NICHT ab, meldet laut auf stderr, gibt None zurueck

Lauffaehig ohne pytest:  python tests/test_lauf_log.py
"""
import contextlib
import io
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import lauf_log  # noqa: E402


# --------------------------------------------------------------------------- #
def test_name_mit_welle_id_und_pruefung_id():
    # welle_id-Zweig ist jetzt kollisionssicher: runkey (= pruefung_id) haengt an
    name = lauf_log.leite_dateiname_ab(
        werkzeug="gegencheck", set_id="ticket-9001", welle_id="W-X",
        pruefung_id="abc123")
    assert name == "W-X_gegencheck_abc123.log", name


def test_name_mit_welle_id_ohne_pruefung_faellt_auf_zeitstempel():
    # ohne pruefung_id: runkey = Zeitstempel, welle-Kennung bleibt Praefix
    name = lauf_log.leite_dateiname_ab(
        werkzeug="gegencheck", set_id="ticket-9001", welle_id="W-X")
    assert name.startswith("W-X_gegencheck_"), name
    assert name.endswith(".log"), name
    # NICHT der alte ueberschreibende Name
    assert name != "W-X_gegencheck.log", name


def test_name_ohne_welle_id_mit_pruefung_id():
    name = lauf_log.leite_dateiname_ab(
        werkzeug="gegencheck", set_id="ticket-9001", pruefung_id="abc123")
    assert name == "gegencheck_ticket-9001_abc123.log", name


def test_name_ohne_welle_ohne_pruefung_faellt_auf_zeitstempel():
    # kein welle_id, kein pruefung_id -> Zeitstempel-Schluessel, nie leer/kollidierend
    name = lauf_log.leite_dateiname_ab(werkzeug="gegencheck", set_id="ticket-9001")
    assert name.startswith("gegencheck_ticket-9001_"), name
    assert name.endswith(".log"), name


def test_name_normalisiert_gefaehrliche_zeichen():
    # Slash/Doppelpunkt/Leerzeichen duerfen keinen kaputten Pfad bauen
    name = lauf_log.leite_dateiname_ab(
        werkzeug="ge/ge:check", set_id="set r 1", welle_id="W/1",
        pruefung_id="p:1")
    assert "/" not in name and ":" not in name and " " not in name, name


def test_schreiben_und_ruecklesen(tmp_path, monkeypatch):
    monkeypatch.setattr(lauf_log, "_RUNTIME_DIR", tmp_path / "_runtime")
    pfad = lauf_log.schreibe_lauf_log(
        "PROBE-Inhalt mit Umlaut ae\n", werkzeug="gegencheck",
        set_id="ticket-9001", welle_id="W-X", pruefung_id="abc123")
    assert pfad is not None
    p = Path(pfad)
    assert p.name == "W-X_gegencheck_abc123.log", p.name
    assert p.read_text(encoding="utf-8") == "PROBE-Inhalt mit Umlaut ae\n"


def test_gleiche_welle_versch_pruefung_kein_ueberschreiben(tmp_path, monkeypatch):
    # KERN-BEFUND 1: zwei Prueflaeufe DERSELBEN Welle duerfen sich nicht
    # ueberschreiben. Verschiedene pruefung_id -> zwei Dateien, beide Inhalte da.
    monkeypatch.setattr(lauf_log, "_RUNTIME_DIR", tmp_path / "_runtime")
    p1 = lauf_log.schreibe_lauf_log(
        "Urteil LAUF 1\n", werkzeug="gegencheck",
        set_id="ticket-9001", welle_id="W-X", pruefung_id="lauf1")
    p2 = lauf_log.schreibe_lauf_log(
        "Urteil LAUF 2\n", werkzeug="gegencheck",
        set_id="ticket-9001", welle_id="W-X", pruefung_id="lauf2")
    assert p1 != p2, (p1, p2)
    assert Path(p1).read_text(encoding="utf-8") == "Urteil LAUF 1\n"
    assert Path(p2).read_text(encoding="utf-8") == "Urteil LAUF 2\n"
    # genau zwei Dateien im Runtime-Ordner
    dateien = sorted(Path(p1).parent.glob("W-X_gegencheck_*.log"))
    assert len(dateien) == 2, dateien


def test_gleiche_welle_ohne_pruefung_bekannte_zeitstempel_grenze(tmp_path, monkeypatch):
    # BEKANNTE GRENZE (dokumentiert): ohne pruefung_id ist der runkey ein
    # Sekunden-Zeitstempel. Zwei welle-gleiche Laeufe in DERSELBEN Sekunde
    # kollidieren -> derselbe Name (ein Ueberschreiben). Im Betrieb reicht
    # gegencheck stets eine pruefung_id durch, daher tritt das dort nicht auf.
    monkeypatch.setattr(lauf_log, "_RUNTIME_DIR", tmp_path / "_runtime")
    monkeypatch.setattr(lauf_log.time, "strftime", lambda fmt: "20260904T120000")
    n1 = lauf_log.leite_dateiname_ab(
        werkzeug="gegencheck", set_id="ticket-9001", welle_id="W-X")
    n2 = lauf_log.leite_dateiname_ab(
        werkzeug="gegencheck", set_id="ticket-9001", welle_id="W-X")
    assert n1 == n2, (n1, n2)  # gleiche Sekunde -> gleicher Name (Grenze belegt)


def test_schreibfehler_bricht_nicht_ab_und_meldet_laut(monkeypatch):
    # Zielordner ist eine DATEI -> mkdir/open scheitern; Funktion darf NICHT werfen
    def _kaputt(*a, **k):
        raise OSError("simulierter Schreibfehler")
    monkeypatch.setattr(lauf_log.Path, "mkdir", _kaputt)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        pfad = lauf_log.schreibe_lauf_log(
            "x", werkzeug="gegencheck", set_id="ticket-9001", welle_id="W-X",
            pruefung_id="abc123")
    assert pfad is None
    assert "[lauf_log]" in err.getvalue(), err.getvalue()


# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    # Fixture-freie Faelle direkt lauffaehig; die monkeypatch/tmp_path-Faelle
    # laufen unter pytest.
    test_name_mit_welle_id_und_pruefung_id()
    test_name_mit_welle_id_ohne_pruefung_faellt_auf_zeitstempel()
    test_name_ohne_welle_id_mit_pruefung_id()
    test_name_ohne_welle_ohne_pruefung_faellt_auf_zeitstempel()
    test_name_normalisiert_gefaehrliche_zeichen()
    print("OK (Namens-Faelle; Schreib-/Fehler-Faelle laufen unter pytest)")
