"""Tests des Abschnitts `## Ziel und Weg` in `Auftrag.md` (SYS-REGELN-RICHTUNG-01, W3, #4848, E2).

Der Abschnitt steht im Auftrag zwischen `## Ziel` und `## Kontext`, ist statischer Text und wird von
`ticket_sitzung._auftrag_schreiben` erzeugt (Muster: tests/test_pruef_stufe_verdrahtung.py, Abschnitt Pruef-Stufe).
Gefangener Fehler: ein neu geschriebener Auftrag hat keinen Abschnitt `## Ziel und Weg`.
Nicht geprueft (misst W7 und die Handprobe Z2-GEGENPOSITION): ob eine Sitzung den Abschnitt befolgt
und den Ticket-Text richtig in Ziel, Weg/Beispiel und Alternative trennt.
"""
import re
import types

import nachzug
import ticket_sitzung as ts

TICKET = "4848"
TICKET_TEXT = "Suche beschleunigen, zum Beispiel mit Redis"


def _auftrag(tmp_path, monkeypatch, rolle=None):
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    monkeypatch.setattr(ts, "_datei_ausschliessen", lambda ordner, name: None)
    monkeypatch.setattr(ts, "_werkstueck_abschnitt", lambda *a: "")
    args = types.SimpleNamespace(rolle=rolle, worktrees_dir=None)
    issue = {"number": TICKET, "title": "T", "body": TICKET_TEXT, "url": "u/issues/" + TICKET,
             "labels": []}
    ts._auftrag_schreiben(tmp_path, issue, args)
    return (tmp_path / "Auftrag.md").read_text(encoding="utf-8")


def _abschnitt(text):
    return text.split("\n## Ziel und Weg\n", 1)[1].split("\n## ", 1)[0]


def test_auftrag_hat_genau_einen_abschnitt_ziel_und_weg_zwischen_ziel_und_kontext(tmp_path, monkeypatch):
    text = _auftrag(tmp_path, monkeypatch)
    assert text.count("\n## Ziel und Weg\n") == 1
    kopf = [z for z in text.splitlines() if z.startswith("## ")]
    assert kopf.index("## Ziel und Weg") == kopf.index("## Ziel") + 1
    assert kopf.index("## Kontext") == kopf.index("## Ziel und Weg") + 1
    # Gegenbeispiel: der Ticket-Text bleibt unter `## Ziel` unveraendert, der Abschnitt formuliert ihn nicht um
    ziel = text.split("\n## Ziel\n", 1)[1].split("\n## ", 1)[0]
    assert TICKET_TEXT in ziel
    assert TICKET_TEXT not in _abschnitt(text)


def test_ziel_und_weg_abschnitt_traegt_marken_eintragen_nennen_und_kern_verweis(tmp_path, monkeypatch):
    abschnitt = _abschnitt(_auftrag(tmp_path, monkeypatch))
    for marke in ("`Ziel:`", "`Weg/Beispiel (Option):`", "`Alternative von außen:`"):
        assert marke in abschnitt
    assert "in ihrer ersten Antwort an Hans" in abschnitt
    assert "in ihre `Auftrag.md` ein" in abschnitt
    assert "spätestens vor dem Bau" in abschnitt
    assert "`AGENTS.md` §„Hans' Wort ist Hypothese, nicht automatisch Direktive“" in abschnitt
    assert "Ticket #%s" % TICKET in abschnitt
    # Hinweis-Ton: keine harten Woerter (ganze Woerter)
    for hart in ("muss", "nie", "Pflicht", "zwingend"):
        assert not re.search(r"\b%s\b" % hart, abschnitt), hart


def test_ziel_und_weg_steht_vor_erstem_schritt_und_der_steuertext_bleibt_frei(tmp_path, monkeypatch):
    text = _auftrag(tmp_path, monkeypatch)
    assert text.index("## Ziel und Weg") < text.index("## Erster Schritt")
    steuer = nachzug._steuertext(text)
    assert "Ziel und Weg" not in steuer
    assert "Weg/Beispiel" not in steuer


def test_rolle_setzen_laesst_den_abschnitt_ziel_und_weg_unberuehrt(tmp_path, monkeypatch):
    vorher = _auftrag(tmp_path, monkeypatch)
    ts._rolle_setzen(tmp_path, TICKET, ts.ROLLE_PLANER if hasattr(ts, "ROLLE_PLANER") else "planer")
    nachher = (tmp_path / "Auftrag.md").read_text(encoding="utf-8")
    assert "\n## Rolle\n" in nachher
    assert nachher.count("\n## Ziel und Weg\n") == 1
    assert _abschnitt(nachher) == _abschnitt(vorher)
