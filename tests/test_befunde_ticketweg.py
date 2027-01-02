"""Ticket-Weg-Akte (SYS-LANDEAKTE-01 E2): add-befund/loesen-befund --akte ticketweg.

Alle Schreibwege treffen Wegwerf-Akten aus `test_befunde.Fall`; die Live-Akte wird nie
geschrieben. Die Graph-Akte muss bei jedem Ticket-Weg-Schreibweg bytegleich bleiben.
"""
from __future__ import annotations

import contextlib
import io
import re

import pytest

from test_befunde import Fall, befunde
import wurzeln

KOERPER = ("**Befund (Technik):** `landen` brach mit HTTP 500 ab; PR #1; Beleg `lauf.log`.\n\n"
           "**Befund (Laie):** GitHub hat beim Landen nicht geantwortet.\n")


def _lauf(argv):
    puffer = io.StringIO()
    with contextlib.redirect_stdout(puffer), contextlib.redirect_stderr(puffer):
        try:
            code = befunde.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, puffer.getvalue()


@pytest.fixture
def akten():
    with Fall() as f:
        yield f


def _add(f, *, typ="A", titel="Landen ohne Antwort", koerper=KOERPER, reibung=None,
         sid="ticket-1067", akte="ticketweg"):
    args = ["add-befund", "--datum", "2026-11-02", "--set", sid, "--welle", "#1067",
            "--typ", typ, "--titel", titel]
    if akte is not None:
        args += ["--akte", akte]
    if reibung is None:
        datei = f.ticketweg.parent / "koerper.md"
        datei.write_text(koerper, encoding="utf-8")
        args += ["--koerper-datei", str(datei)]
    else:
        args += ["--reibung", reibung]
    return _lauf(args)


def _block(f):
    """Die Zaehlung (`zaehlen --akte ticketweg`); nichts davon ist gespeichert (Ticket #2019)."""
    code, out = _lauf(["zaehlen", "--akte", "ticketweg"])
    assert code == 0, out
    return out


def _alles(f):
    """Hauptdatei + Einzeldateien als ein Text (`zeigen`)."""
    code, out = _lauf(["zeigen", "--akte", "ticketweg"])
    assert code == 0, out
    return out


def test_eintragen_vergibt_kennung_zaehlt_und_laesst_graph_unberuehrt(akten):
    graph_vorher = akten.graph.read_bytes()
    code, out = _add(akten)
    assert code == 0, out
    assert "1-t1067" in out and wurzeln.REL_BEFUNDE + "/ticketweg/" in out
    text = _alles(akten)
    assert "## 1-t1067 · Landen ohne Antwort" in text
    assert [p.name for p in befunde.einzel_dateien("ticketweg")][0].startswith("1-t1067_")
    assert "**Datum 2026-11-02 · Set ticket-1067 · Welle #1067**" in text
    assert re.search(r"Befunde gesamt:\*\*\s*1\b", _block(akten))
    assert re.search(r"(?m)^\|\s*A\s*\|\s*1\s*\|", _block(akten))
    assert akten.graph.read_bytes() == graph_vorher
    code, out = _add(akten, typ="C", titel="Zweiter")
    assert code == 0 and "2-t1067" in out, out
    assert _lauf(["check"])[0] == 0


def test_reibung_eine_zeile(akten):
    code, out = _add(akten, typ="R", reibung="Ein Handgriff zu viel beim Einreihen.")
    assert code == 0, out
    assert "**Reibung:** Ein Handgriff zu viel beim Einreihen." in _alles(akten)
    assert _lauf(["check"])[0] == 0


@pytest.mark.parametrize("typ,koerper,grund", [
    ("Z", KOERPER, r"Erlaubt: A, B, C, D, R"),
    ("A", "**Befund (Laie):** Nur Laie.\n", "Technik"),
], ids=["typ-unbekannt", "technik-fehlt"])
def test_ungueltiger_eintrag_schreibt_nichts(akten, typ, koerper, grund):
    vorher = (akten.ticketweg.read_bytes(), akten.graph.read_bytes())
    code, out = _add(akten, typ=typ, koerper=koerper)
    assert code == 3 and re.search(grund, out), out
    assert (akten.ticketweg.read_bytes(), akten.graph.read_bytes()) == vorher


def test_formfehler_von_hand_meldet_check(akten):
    akten.ticketweg.write_text(akten.ticketweg.read_text(encoding="utf-8")
                               + "\n## 1 · Ohne Kürzel\n\n**Datum 2026-11-02 · Set ticket-1067 · Welle #1067**\n\n"
                               "**Typ:** A\n\n" + KOERPER, encoding="utf-8")
    fehler, hinweise = [], []
    befunde.pruefe_graph(fehler, hinweise, befunde.TICKETWEG_AKTE)
    assert any("Kürzel" in z for z in fehler), fehler
    code, out = _lauf(["check"])
    assert code == 2 and "MEMO_Ticketweg-Befunde.md" in out, out


def test_loesen_mit_beleg_und_ohne(akten):
    assert _add(akten)[0] == 0
    args = ["loesen-befund", "--akte", "ticketweg", "--befund", "1-t1067",
            "--datum", "2026-11-02", "--was", "Abruf wiederholt."]
    einzel = befunde.einzel_dateien("ticketweg")[0]
    vorher = einzel.read_bytes()
    code, out = _lauf(args)
    assert code == 3 and "Beleg" in out, out
    assert einzel.read_bytes() == vorher
    graph_vorher = akten.graph.read_bytes()
    code, out = _lauf(args + ["--commit", "abcdef1234567"])
    assert code == 0, out
    text = _alles(akten)
    assert re.search(r"(?m)^> \*\*Gelöst 1-t1067\*\* — 2026-11-02 · commit `abcdef1234567` · Abruf wiederholt\.$", text)
    assert re.search(r"Gelöst: 1\b", _block(akten))
    assert akten.graph.read_bytes() == graph_vorher
    assert _lauf(["check"])[0] == 0


def test_loesen_unbekannte_kennung_nennt_ticketweg_akte(akten):
    code, out = _lauf(["loesen-befund", "--akte", "ticketweg", "--befund", "9-t1",
                       "--datum", "2026-11-02", "--commit", "abcdef1", "--was", "x"])
    assert code == 3 and "Ticket-Weg-Akte" in out, out


def test_akten_alle_bleibt_ohne_ticketweg():
    assert befunde.AKTEN_ALLE == tuple(wurzeln.REL_BEFUNDE + "/" + name for name in (
        "MEMO_Pruefer-Ausfaelle.md",
        "MEMO_Bau-Fehlerbilder.md",
        "MEMO_Graph-Betriebsbefunde.md"))


def test_pfad_wird_beim_aufruf_gelesen(akten):
    assert befunde.TICKETWEG_AKTE.pfad == akten.ticketweg
    assert befunde.GRAPH_AKTE.pfad == akten.graph
    assert befunde.GRAPH_AKTE.bestandsgrenze == 47
    assert befunde.TICKETWEG_AKTE.bestandsgrenze == 0


def test_suche_findet_ticketweg_und_graph(akten):
    assert _add(akten, titel="Mergify-Warteschlange sah alten Stand", typ="C")[0] == 0
    akten.graph.write_text(akten.graph.read_text(encoding="utf-8")
                           + "\nMergify-Zeile in der Graph-Akte\n", encoding="utf-8")
    code, out = _lauf(["suche", "mergify"])
    assert code == 0
    assert "MEMO_Ticketweg-Befunde.md" in out and "MEMO_Graph-Betriebsbefunde.md" in out, out
    code, out = _lauf(["suche", "gibt-es-nirgends-xyz"])
    assert "in allen Akten und im Archiv" in out


def test_zaehlen_ticketweg_ohne_gespeicherten_block(akten):
    # Ticket #2019: es gibt keinen gespeicherten Zaehlblock; die Zahl folgt jedem Eintrag sofort.
    haupt = akten.ticketweg.read_bytes()
    assert _add(akten)[0] == 0
    assert re.search(r"Befunde gesamt:\*\*\s*1\b", _block(akten))
    assert _add(akten, typ="C", titel="Zweiter")[0] == 0
    assert re.search(r"Befunde gesamt:\*\*\s*2\b", _block(akten))
    assert akten.ticketweg.read_bytes() == haupt  # nichts wird in die Hauptdatei geschrieben
    assert _lauf(["check"])[0] == 0

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
