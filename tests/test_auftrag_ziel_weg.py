"""Tests des Abschnitts `## Ziel und Weg` in `Auftrag.md` (SYS-REGELN-RICHTUNG-01, W3, #4848, E2).

Der Abschnitt steht im Auftrag zwischen `## Ziel` und `## Kontext`, ist statischer Text und wird von
`ticket_sitzung._auftrag_schreiben` erzeugt (Muster: tests/test_pruef_stufe_verdrahtung.py, Abschnitt Pruef-Stufe).
Gefangener Fehler: ein neu geschriebener Auftrag hat keinen Abschnitt `## Ziel und Weg`.
Nicht geprueft (misst W7 und die Handprobe Z2-GEGENPOSITION): ob eine Sitzung den Abschnitt befolgt
und den Ticket-Text richtig in Ziel, Weg/Beispiel und Alternative trennt.
"""
import re
import types

import pytest

import nachzug
import orca_ticket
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


# --- Spiele-Wissen (SPIELE-BASIS-01 W2-1, #5711) ----------------------------------------------------------

SPIEL_PROJEKT = "Spielx"
WARNUNG = "Spiele-Wissen: ks-projekt.json in %s nicht lesbar"


def _spiel_auftrag(tmp_path, monkeypatch, antwort, projekt=SPIEL_PROJEKT, *, werkstueck=True):
    """Auftrag eines Tickets; `antwort` ist die Ausgabe von `git show origin/main:ks-projekt.json` (None: Fehler)."""
    monkeypatch.delenv("KS_TICKET_WORKTREES", raising=False)
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    monkeypatch.setattr(ts, "_datei_ausschliessen", lambda ordner, name: None)
    ordner = (tmp_path / "ablage" / (projekt or SPIEL_PROJEKT) / TICKET).resolve()
    if werkstueck:
        ordner.mkdir(parents=True, exist_ok=True)

    def git(wo, *args):
        assert args == ("show", "origin/main:ks-projekt.json") and wo == ordner
        return antwort

    monkeypatch.setattr(ts, "_wieder_git", git)
    steuer = tmp_path / "steuer"
    steuer.mkdir(exist_ok=True)
    return _spiel_schreiben(steuer, projekt)


def _spiel_schreiben(steuer, projekt):
    labels = [{"name": "projekt:" + projekt}] if projekt else []
    issue = {"number": TICKET, "title": "T", "body": TICKET_TEXT, "url": "u/issues/" + TICKET,
             "labels": labels}
    ts._auftrag_schreiben(steuer, issue, types.SimpleNamespace(rolle=None, worktrees_dir=None))
    return (steuer / "Auftrag.md").read_text(encoding="utf-8")


def _spiele_block(text):
    return text.split("\n## Spiele-Wissen\n", 1)[1].split("\n## ", 1)[0]


def test_spiele_abschnitt_bei_spiel_true_genau_einmal(tmp_path, monkeypatch):
    text = _spiel_auftrag(tmp_path, monkeypatch, '{"spiel": true, "test": "x"}')
    assert text.count("\n## Spiele-Wissen\n") == 1
    assert text.index("## Werkstück") < text.index("## Spiele-Wissen") < text.index("## Erster Schritt")
    block = _spiele_block(text)
    for teil in ("https://github.com/Hans-Henschel/kalter-stern/blob/main/docs/referenz/REFERENZ_Spiele-Wissen.md",
                 "`gh api repos/Hans-Henschel/kalter-stern/contents/docs/referenz/REFERENZ_Spiele-Wissen.md "
                 '-H "Accept: application/vnd.github.raw"`',
                 "Schritt vor dem Plan: Basis-Abgleich mit dem Vorhaben",
                 "regeln/bei-spiele-arbeit-spiel-spielidee-prototyp-engine/"
                 "regel_spiele_wissen_abruf_2026-12-26_ticket-5711.md",
                 "`Spiele-Wissen-Abruf: <JJJJ-MM-TT>",
                 "(Ticket #%s · u/issues/%s)" % (TICKET, TICKET)):
        assert teil in block, teil
    assert "Spiele-Wissen" not in nachzug._steuertext(text)
    assert not [z for z in block.splitlines()
                if z.startswith(("Starter:", "Starter-Ticket:", "Meldeweg:", "Alt-Chat:"))]


@pytest.mark.parametrize("antwort", ['{"test": "x"}', '{"spiel": false}'])
def test_spiele_abschnitt_fehlt_ohne_feld_und_bei_false(tmp_path, monkeypatch, capsys, antwort):
    text = _spiel_auftrag(tmp_path, monkeypatch, antwort)
    assert capsys.readouterr() == ("", "")
    monkeypatch.setattr(ts, "_spiele_abschnitt", lambda *a: "")
    assert _spiel_schreiben(tmp_path / "steuer", SPIEL_PROJEKT) == text


@pytest.mark.parametrize("antwort", ['{kaputt', '["spiel"]', '{"spiel": "true"}', None])
def test_spiele_abschnitt_warnt_bei_kaputter_projekt_datei(tmp_path, monkeypatch, capsys, antwort):
    text = _spiel_auftrag(tmp_path, monkeypatch, antwort)
    assert "Spiele-Wissen" not in text
    ordner = (tmp_path / "ablage" / SPIEL_PROJEKT / TICKET).resolve()
    aus = capsys.readouterr()
    assert aus.out == "" and aus.err.splitlines() == [WARNUNG % ordner]


@pytest.mark.parametrize("projekt,werkstueck", [(None, True), ("ks-bau", True), (SPIEL_PROJEKT, False)])
def test_spiele_abschnitt_fehlt_ohne_marke_und_bei_ks_bau(tmp_path, monkeypatch, capsys, projekt, werkstueck):
    text = _spiel_auftrag(tmp_path, monkeypatch, None, projekt, werkstueck=werkstueck)
    assert "Spiele-Wissen" not in text
    aus = capsys.readouterr()
    assert aus.out == ""
    zeilen = aus.err.splitlines()
    if werkstueck:
        assert zeilen == []
    else:                                               # Projekt-Marke ohne Ordner: kein Abschnitt, aber Warnzeile
        assert len(zeilen) == 1 and zeilen[0].startswith("Spiele-Wissen: Werkstück ")


def test_spiele_abschnitt_bleibt_nach_werkstueck_und_rolle(tmp_path, monkeypatch):
    vorher = _spiel_auftrag(tmp_path, monkeypatch, '{"spiel": true}')
    steuer = tmp_path / "steuer"
    orca_ticket.Naht.werkstueck_eintragen(None, steuer, {"number": TICKET, "url": "u/issues/" + TICKET},
                                          SPIEL_PROJEKT, tmp_path / "neu", textblock="## Werkstück\nNEU\n\n")
    ts._rolle_setzen(steuer, TICKET, "planer")
    nachher = (steuer / "Auftrag.md").read_text(encoding="utf-8")
    assert "\n## Werkstück\nNEU\n" in nachher and "\n## Rolle\n" in nachher
    assert nachher.count("\n## Spiele-Wissen\n") == 1
    assert _spiele_block(nachher) == _spiele_block(vorher)


def _arbeitsdatei(tmp_path, inhalt):
    ordner = tmp_path / "ablage" / SPIEL_PROJEKT / TICKET
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "ks-projekt.json").write_text(inhalt, encoding="utf-8")


@pytest.mark.parametrize("antwort", ['{"test": "x"}', None, "{kaputt"])
def test_spiele_abschnitt_bei_marke_nur_im_arbeitsordner(tmp_path, monkeypatch, capsys, antwort):
    _arbeitsdatei(tmp_path, '{"spiel": true}')
    text = _spiel_auftrag(tmp_path, monkeypatch, antwort)
    assert text.count("\n## Spiele-Wissen\n") == 1
    assert capsys.readouterr() == ("", "")
    # Gegenbeispiel: kaputte Arbeitsdatei und `origin/main` ohne `true` gibt die Warnzeile, keinen Abschnitt
    _arbeitsdatei(tmp_path, "{kaputt")
    assert "Spiele-Wissen" not in _spiel_auftrag(tmp_path, monkeypatch, antwort)
    ordner = (tmp_path / "ablage" / SPIEL_PROJEKT / TICKET).resolve()
    aus = capsys.readouterr()
    assert aus.out == "" and aus.err.splitlines() == [WARNUNG % ordner]


def test_spiele_abschnitt_warnt_bei_fehlendem_werkstueck(tmp_path, monkeypatch, capsys):
    text = _spiel_auftrag(tmp_path, monkeypatch, None, werkstueck=False)
    assert "Spiele-Wissen" not in text
    ordner = (tmp_path / "ablage" / SPIEL_PROJEKT / TICKET).resolve()
    aus = capsys.readouterr()
    assert aus.out == ""
    assert aus.err.splitlines() == ["Spiele-Wissen: Werkstück %s nicht gefunden, Marke nicht geprüft" % ordner]
