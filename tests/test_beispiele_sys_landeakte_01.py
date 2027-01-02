"""Abgenommene Beispiele 1, 2, 4, 5, 6 von SYS-LANDEAKTE-01 (Ticket #1067).

Geschrieben aus Beispielen und Abnahme-Kriterien, nicht aus dem Produktions-Code.
Alle Schreibwege treffen Wegwerf-Akten (Fall/tmp_path); die Live-Akten werden nur gelesen.
Fehlende Faehigkeiten sind echte rote Tests, keine xfail/skip.
"""
from __future__ import annotations

import contextlib
import datetime
import io
import re
from pathlib import Path

import pytest

from test_befunde import Fall, befunde
import ticket_sitzung as ts
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 8 prueft den Prozess-Exit von `befunde.py check` gegen die echte Akte; ein Kindprozess ist die Pruefgrenze, ein Funktionsaufruf wuerde den Exit-Code nicht belegen",
    zustaendig="SYS-LANDEAKTE-01",
)

ROOT = Path(__file__).resolve().parent.parent
PAPIER = Path(_ort_wurzeln.papier_basis())  # Papier-Basis (Bestands-Tests): KS_PAPIER_ROOT bzw. Arbeitsbaum
GRAPH_REL = _REL_BEFUNDE + "/MEMO_Graph-Betriebsbefunde.md"
TICKETWEG_REL = _REL_BEFUNDE + "/MEMO_Ticketweg-Befunde.md"
KOERPER = ("**Befund (Technik):** Mergify haelt PR 1; kein PR-Fehler, Beleg `lauf.json`.\n\n"
           "**Befund (Laie):** Die Warteschlange steht still.\n")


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


def _add(f, typ="C", akte="ticketweg", titel="Mergify haelt den Merge"):
    datei = f.graph.parent / "koerper.md"
    datei.write_text(KOERPER, encoding="utf-8")
    args = ["add-befund", "--datum", "2026-11-02", "--set", "ticket-1067",
            "--welle", "#1067", "--typ", typ, "--titel", titel,
            "--koerper-datei", str(datei)]
    if akte:
        args = args[:1] + ["--akte", akte] + args[1:]
    return _lauf(args)


def _zeigen(f):
    """Ticket-Weg-Akte als ein Text: Hauptdatei + Einzeldateien (Ticket #2019)."""
    code, out = _lauf(["zeigen", "--akte", "ticketweg"])
    assert code == 0, out
    return out


def _gesamt(f=None):
    """(Befunde gesamt, Zaehlung) aus `befunde.py zaehlen --akte ticketweg` — nichts davon ist gespeichert."""
    code, out = _lauf(["zaehlen", "--akte", "ticketweg"])
    assert code == 0, out
    treffer = re.search(r"\*\*Befunde gesamt:\*\*\s*(\d+)", out)
    assert treffer, out
    return int(treffer.group(1)), out


def test_beispiel_1_typ_c_eintrag_neuer_abschnitt_zaehlung_frisch_graph_unberuehrt(akten):
    """Gegeben die neue Akte mit Typ C, wenn ein Set einen Fall vom Typ C mit dem Befund-Werkzeug in die Ticket-Weg-Akte einträgt, dann steht dort ein neuer Abschnitt mit Kennung wie `3-t1067`, die Zählung ist frisch und die Graph-Akte bleibt unberührt."""
    f = akten
    anzahl_vorher, _ = _gesamt(f)
    graph_vorher = f.graph.read_bytes()
    code, out = _add(f, typ="C")
    assert code == 0, out
    nachher = _zeigen(f)
    kennungen = re.findall(r"(?m)^## (\d+-t1067) · Mergify haelt den Merge$", nachher)
    assert len(kennungen) == 1, nachher
    anzahl, block = _gesamt(f)
    assert anzahl == anzahl_vorher + 1
    assert re.search(r"(?m)^\|\s*C\s*\|\s*1\s*\|", block), block
    assert f.graph.read_bytes() == graph_vorher
    code, out = _lauf(["check"])
    assert code == 0, out


def test_beispiel_2_kaputte_tafel_eintrag_gelingt_trotzdem(akten):
    """Gegeben die alte Sperrtafel ist kaputt oder eine fremde Welle belegt die Graph-Akte, wenn dasselbe Eintragen läuft, dann gelingt es trotzdem; die neue Akte hängt nie am alten Weg.

    W-ABBAU-11 (Hans 2026-11-06, freigegebener Fall 1): Die Sperrtafel gibt es nicht mehr; Fixture
    und Gegenprobe (Exit 4 der Graph-Akte) entfallen, der Kern bleibt: der Eintrag gelingt.
    """
    f = akten
    code, out = _add(f, typ="C")
    assert code == 0, out
    assert re.search(r"(?m)^## \d+-t1067 · ", _zeigen(f))


def test_beispiel_2_fremde_welle_belegt_graph_akte_eintrag_gelingt_trotzdem(akten):
    """Gegeben die alte Sperrtafel ist kaputt oder eine fremde Welle belegt die Graph-Akte, wenn dasselbe Eintragen läuft, dann gelingt es trotzdem; die neue Akte hängt nie am alten Weg.

    W-ABBAU-11 (Hans 2026-11-06, freigegebener Fall 1): Tafel-Fixture (`_tafel_test`) und Gegenprobe
    (Exit 4 ohne `--akte`) entfallen; Gegeben/Wenn/Dann und der Kern-Assert bleiben.
    """
    f = akten
    code, out = _add(f, typ="C")
    assert code == 0, out
    assert re.search(r"(?m)^## \d+-t1067 · ", _zeigen(f))


def test_beispiel_4_unbekannter_typ_schreibt_nichts_nennt_erlaubte_typen(akten):
    """Gegeben ein Eintrag mit einem Typ, den die Ticket-Weg-Akte nicht kennt, wenn er läuft, dann wird nichts geschrieben und die Meldung nennt die erlaubten Typen."""
    f = akten
    vorher = f.ticketweg.read_bytes()
    graph_vorher = f.graph.read_bytes()
    code, out = _add(f, typ="Z")
    assert code == 3, out
    assert f.ticketweg.read_bytes() == vorher
    assert f.graph.read_bytes() == graph_vorher
    for typ in "ABCDR":
        assert re.search(rf"\b{typ}\b", out), (typ, out)


def _suche_mergify(f):
    """Suche in Wegwerf-Akten; die Graph-Akte ist eine Kopie der Live-Akte (Faelle 43/46)."""
    f.graph.write_bytes((PAPIER / GRAPH_REL).read_bytes())
    code, out = _lauf(["suche", "Mergify", "--max-treffer", "1000"])
    assert code == 0, out
    return out.replace("\\", "/").splitlines()


def _befund_treffer(f, zeilen):
    """Treffer-Nummern der Ticket-Weg-Akte, die IN einem Befund-Abschnitt (ab erster Kennung) liegen."""
    text = f.ticketweg.read_text(encoding="utf-8").split("\n")
    start = [i + 1 for i, z in enumerate(text) if re.match(r"## \d+-t1067 · ", z)]
    nummern = []
    for z in zeilen:
        # Ticket #2019: jede Zeile einer Einzeldatei liegt in einem Befund-Abschnitt.
        m = re.match(_REL_BEFUNDE + r"/ticketweg/[^:]+:(\d+)\b", z)
        if m:
            nummern.append(int(m.group(1)))
            continue
        m = re.match(re.escape(TICKETWEG_REL) + r":(\d+)\b", z)
        if m and start and int(m.group(1)) >= start[0]:
            nummern.append(int(m.group(1)))
    return nummern


@pytest.mark.parametrize("name,ergebnis,nur_pruefen,hinweis", [
    ("rueck2", 2, False, True),
    ("rueck3", 3, False, True),
    ("exit_text", SystemExit("Abbruch mit Text"), False, True),
    ("exit_2", SystemExit(2), False, True),
    ("rueck2_nur_pruefen", 2, True, True),
    ("rueck0", 0, False, False),
    ("rueck4", 4, False, False),
])
def test_beispiel_6_landen_abbruch_hinweis_letzte_zeile(monkeypatch, capsys, name, ergebnis,
                                                        nur_pruefen, hinweis):
    """Gegeben `landen` bricht ab (blockiert oder Halt), wenn die Ausgabe endet, dann steht als letzte Zeile der Such- und Eintrags-Befehl, Datum, Set und Ticket schon eingesetzt. Das gilt auch für den Probelauf mit Mängeln. Bei Erfolg und bei „gelandet, Nachzug offen“ steht keine Zeile."""
    erwartet = ergebnis
    if erwartet == 4:
        erwartet = ts.EXIT_NACHZUG_OFFEN

    def fake(args):
        print("Abbruch-Meldung des Fälschers", file=__import__("sys").stderr)
        if isinstance(ergebnis, BaseException):
            raise ergebnis
        return erwartet

    monkeypatch.setattr(ts, "cmd_landen", fake)
    argv = ["landen", "1067"] + (["--nur-pruefen"] if nur_pruefen else [])
    if isinstance(ergebnis, BaseException):
        with pytest.raises(SystemExit) as info:
            ts.main(argv)
        assert info.value.code == ergebnis.code
    else:
        assert ts.main(argv) == erwartet
    err = capsys.readouterr().err
    zeilen = [z for z in err.splitlines() if z.strip()]
    assert zeilen and zeilen[0] == "Abbruch-Meldung des Fälschers", err
    heute = datetime.date.today().isoformat()
    if not hinweis:
        assert not any("Ticket-Weg-Befund?" in z for z in zeilen), err
        return
    letzte = zeilen[-1]
    assert letzte.startswith("Ticket-Weg-Befund? Erst nachschlagen: "), err
    assert 'python scripts/befunde.py suche "' in letzte
    assert "python scripts/befunde.py add-befund --akte ticketweg" in letzte
    assert "--datum " + heute in letzte
    assert "--set ticket-1067" in letzte
    assert '--welle "#1067"' in letzte
    assert sum("Ticket-Weg-Befund?" in z for z in zeilen) == 1, err
