"""SYS-FREMD-REPARATUR-01 W2: die fünfte Akte nutzt die vorhandene Abschnitts-Form.

Schreibwege laufen nur auf Wegwerf-Akten. Die echten Akten werden in den beiden
Bestandstests ausschließlich gelesen (Technik H des freigegebenen Plans).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from test_befunde import Fall, befunde
from test_befunde_ticketweg import _lauf
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE

KOERPER = ("**Befund (Technik):** Test-Station fährt nur pytest statt npm; Beleg `lauf.log`; kein PR.\n\n"
           "**Befund (Laie):** Die Prüfung übersieht die Tests des Fremd-Projekts.\n")
REPO = Path(__file__).resolve().parent.parent
PAPIER = Path(_ort_wurzeln.papier_basis())  # Papier-Basis: KS_PAPIER_ROOT bzw. Arbeitsbaum


@pytest.fixture
def akten():
    with Fall() as f:
        yield f


def _add(f, *, typ="A", titel="Werkstück-Tests übersehen", reibung=None, akte="fremdrepo"):
    args = ["add-befund", "--datum", "2026-11-06", "--set", "ticket-1385", "--welle", "#1385",
            "--typ", typ, "--titel", titel]
    if akte is not None:
        args += ["--akte", akte]
    if reibung is None:
        datei = f.fremdrepo.parent / "koerper.md"
        datei.write_text(KOERPER, encoding="utf-8")
        args += ["--koerper-datei", str(datei)]
    else:
        args += ["--reibung", reibung]
    return _lauf(args)


def _block(f):
    """Die Zaehlung als Text (`zaehlen --akte fremdrepo`); nichts davon ist gespeichert (Ticket #2019)."""
    code, out = _lauf(["zaehlen", "--akte", "fremdrepo"])
    assert code == 0, out
    return out


def _alles(f):
    """Hauptdatei + Einzeldateien als ein Text (`zeigen`)."""
    code, out = _lauf(["zeigen", "--akte", "fremdrepo"])
    assert code == 0, out
    return out


def test_01_reibung_kennung_und_frischer_block(akten):
    code, out = _add(akten, typ="R", reibung="Projekt-Werkzeuge erst von Hand suchen.")
    assert code == 0 and "1-t1385" in out, out
    text = _alles(akten)
    assert "## 1-t1385 · Werkstück-Tests übersehen" in text
    assert "**Reibung:** Projekt-Werkzeuge erst von Hand suchen." in text
    assert "**Befunde gesamt:** 1" in _block(akten)
    assert "| R | 1 |" in _block(akten)
    assert _lauf(["check"])[0] == 0


def test_02_koerper_typ_a(akten):
    code, out = _add(akten)
    assert code == 0, out
    text = _alles(akten)
    assert KOERPER.strip() in text
    assert "**Datum 2026-11-06 · Set ticket-1385 · Welle #1385**" in text
    assert "**Typ:** A" in text
    assert _lauf(["check"])[0] == 0


def test_03_unbekannter_typ_schreibt_nichts(akten):
    vorher = akten.fremdrepo.read_bytes()
    code, out = _add(akten, typ="Z")
    assert code == 3 and "Erlaubt: A, B, C, R" in out, out
    assert akten.fremdrepo.read_bytes() == vorher
    assert not befunde.einzel_dateien("fremdrepo")


def test_04_schreiben_ohne_sperrpruefung():
    with Fall() as f:
        code, out = _add(f)
        assert code == 0, out


def test_05_loesen_dublette_und_unbekannte_kennung(akten):
    assert _add(akten)[0] == 0
    args = ["loesen-befund", "--akte", "fremdrepo", "--befund", "1-t1385",
            "--datum", "2026-11-06", "--commit", "abcdef1234567", "--was", "Projekt-Tests laufen."]
    code, out = _lauf(args)
    assert code == 0, out
    assert "> **Gelöst 1-t1385** — 2026-11-06 · commit `abcdef1234567` · Projekt-Tests laufen." in _alles(akten)
    assert "Gelöst: 1 · ohne Typ: 0" in _block(akten)
    vorher = _alles(akten)
    code, out = _lauf(args)
    assert code == 3 and "bereits" in out, out
    assert _alles(akten) == vorher
    args[args.index("1-t1385")] = "9-t1385"
    code, out = _lauf(args)
    assert code == 3 and "Fremdrepo-Akte" in out, out
    assert _alles(akten) == vorher


def test_06_tabelle_bestandsgrenze_und_dynamischer_pfad(akten, monkeypatch):
    assert befunde.AKTEN_ALLE == (_REL_BEFUNDE + "/MEMO_Pruefer-Ausfaelle.md",
                                  _REL_BEFUNDE + "/MEMO_Bau-Fehlerbilder.md",
                                  _REL_BEFUNDE + "/MEMO_Graph-Betriebsbefunde.md")
    akte = befunde.ABSCHNITTS_AKTEN["fremdrepo"]
    assert akte is befunde.FREMDREPO_AKTE
    assert akte.bestandsgrenze == 0
    assert akte.pfad == akten.fremdrepo
    anderer_pfad = akten.fremdrepo.parent / "andere.md"
    with monkeypatch.context() as m:
        m.setattr(befunde, "FREMDREPO", anderer_pfad)
        assert akte.pfad == anderer_pfad


def test_07_suche_findet_fremdrepo_und_graph(akten):
    assert _add(akten, titel="Werkstückvergleich Suchbeleg")[0] == 0
    assert _add(akten, titel="Werkstückvergleich Suchbeleg", akte="graph")[0] == 0
    code, out = _lauf(["suche", "Werkstückvergleich Suchbeleg"])
    assert code == 0, out
    assert (_REL_BEFUNDE + "/fremdrepo/") in out and (_REL_BEFUNDE + "/graph/") in out, out


def test_08_zaehlen_folgt_jedem_eintrag_ohne_gespeicherten_block(akten):
    haupt = akten.fremdrepo.read_bytes()
    assert _add(akten)[0] == 0
    assert "**Befunde gesamt:** 1" in _block(akten)
    assert _add(akten, typ="R", reibung="noch eine")[0] == 0
    assert "**Befunde gesamt:** 2" in _block(akten)
    assert akten.fremdrepo.read_bytes() == haupt
    assert _lauf(["check"])[0] == 0


def test_09_sync_gibt_es_nicht_mehr(akten):
    code, out = _lauf(["sync"])
    assert code == 2 and "invalid choice" in out, out


def test_10_ohne_akte_bleibt_graph_vorgabe(akten):
    vorher = akten.fremdrepo.read_bytes()
    graph_vorher = akten.graph.read_bytes()
    code, out = _add(akten, akte=None)
    assert code == 0 and (_REL_BEFUNDE + "/graph/") in out, out
    assert akten.graph.read_bytes() == graph_vorher  # Ticket #2019: neue Datei, Hauptdatei unberuehrt
    assert befunde.einzel_dateien("graph") and not befunde.einzel_dateien("fremdrepo")
    assert akten.fremdrepo.read_bytes() == vorher


def test_11_fremdrepo_eintrag_laesst_nachbarakten_bytegleich(akten):
    vorher = akten.graph.read_bytes(), akten.ticketweg.read_bytes()
    code, out = _add(akten)
    assert code == 0, out
    assert (akten.graph.read_bytes(), akten.ticketweg.read_bytes()) == vorher


# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
