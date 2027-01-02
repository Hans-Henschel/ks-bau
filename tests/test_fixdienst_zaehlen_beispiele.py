"""Abnahme-Beispiele W-FIX-7 (Ticket #4783).

1. Gegeben eine Triage-Zeile an #4565 `Triage 178-t4378, 179-t4378: nächster Durchgang`; dann zählen beide Kennungen nicht mehr als unsortiert.
Fängt: fehlenden Abzug beider Kennungen; fängt nicht: andere Triage-Arten und ungueltige Kommentare.
2. Gegeben zweimal derselbe Stand; dann liefert der Befehl zweimal dieselben Zahlen.
Fängt: laufabhaengige Ausgabe und falsche Beispielzahlen; fängt nicht: parallele Laeufe oder Uhrwechsel.
3. Gegeben eine neue Graph-Akte mit „index.lock“ im Text; dann steht sie unter „Park-Treffer W-FIX-4b“.
Fängt: fehlende neue Park-Treffer und unterschlagenen Altbestand; fängt nicht: andere Suchwoerter oder den Stichtag selbst.

Zuordnung Beispiel -> Test:
1 -> test_beispiel_1_triage_zeile_zieht_beide_kennungen_ab
2 -> test_beispiel_2_zweimal_derselbe_stand_dieselben_zahlen
3 -> test_beispiel_3_neue_graph_akte_index_lock_unter_park_treffer_w_fix_4b
"""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def akten(tmp_path, monkeypatch):
    """Nur Dateigrenzen umlenken; Zaehlen und Suche bleiben echt."""
    repo = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(repo))
    monkeypatch.syspath_prepend(str(repo / "scripts"))
    befunde = importlib.import_module("befunde")
    basis = tmp_path / "befunde"
    basis.mkdir()
    namen = {
        "AUSFALL": "MEMO_Pruefer-Ausfaelle.md",
        "AUSFALL_ARCHIV": "ARCHIV_Pruefer-Ausfaelle.md",
        "GRAPH": "MEMO_Graph-Betriebsbefunde.md",
        "TICKETWEG": "MEMO_Ticketweg-Befunde.md",
        "FREMDREPO": "MEMO_Fremdrepo-Befunde.md",
        "FEHLERBILDER": "MEMO_Bau-Fehlerbilder.md",
    }
    pfade = {name: basis / datei for name, datei in namen.items()}
    for name, pfad in pfade.items():
        monkeypatch.setattr(befunde, name, pfad)
        if name != "AUSFALL_ARCHIV":
            pfad.write_text("# MEMO\n", encoding="utf-8")
    monkeypatch.setattr(befunde, "REPO", tmp_path)
    for name in ("graph", "ticketweg", "fremdrepo", "ausfaelle", "fehlerbilder"):
        pfade[name] = basis / name
        pfade[name].mkdir()
    pfade["AUSFALL"].write_text(
        "# MEMO — Test\n\n## Die Reihe\n\n"
        "| Datum | Set | Modell | Bild | Ausfallgrund |\n"
        "|---|---|---|---|---|\n"
        "| 2026-12-16 | ticket-1 | `m1` | ? | Grund |\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("KS_PRUEFER_ROTATION", str(tmp_path / "buch.json"))
    return pfade


def _block(kennung, geloest=False):
    text = (
        f"## {kennung} · Testfund\n\n"
        "**Datum 2026-12-16 · Set ticket-4378 · Welle #4378**\n\n"
        "**Typ:** A\n\n"
    )
    if geloest:
        text += (
            f"> **Gelöst {kennung}** — 2026-12-17 · "
            "commit `abc1234567` · Behoben.\n\n"
        )
    return text


def _github(kommentar="", issues=None):
    aufrufe = []

    def gh(*args):
        aufrufe.append(args[0])
        if args[0] == "issue":
            return json.dumps([] if issues is None else issues)
        if args[0] == "api":
            return json.dumps([[{"id": 1, "body": kommentar}]])
        raise AssertionError(f"Unerwartete GitHub-Grenze: {args!r}")

    return gh, aufrufe


def _stand():
    return {"origin_main": "abc1234567", "kopf": "def7654321"}


def _lauf(fz, gh, aufrufe, capsys):
    vorher = len(aufrufe)
    assert fz.main(["--json"], gh=gh, stand=_stand) == 0
    text = capsys.readouterr().out
    bericht = json.loads(text)
    assert isinstance(bericht, dict)
    assert bericht["schema"] == "fixdienst-zaehlen/1"
    assert sorted(aufrufe[vorher:]) == ["api", "issue"]
    return text, bericht


def test_beispiel_1_triage_zeile_zieht_beide_kennungen_ab(akten, capsys):
    fz = importlib.import_module("fixdienst_zaehlen")
    akten["GRAPH"].write_text(
        "# MEMO\n\n" + "".join(_block(k) for k in (
            "178-t4378", "179-t4378", "180-t4378"
        )), encoding="utf-8",
    )
    gh, aufrufe = _github("Triage 178-t4378, 179-t4378: nächster Durchgang")
    _, bericht = _lauf(fz, gh, aufrufe, capsys)
    assert bericht["akten"]["graph"]["unsortiert"] == 1
    assert bericht["akten"]["graph"]["unsortiert_kennungen"] == ["180-t4378"]
    assert bericht["triage"]["abgezogen"] == ["178-t4378", "179-t4378"]
    assert bericht["triage"]["ungueltig"] == []

    # Gegenprobe: dieselben Akten ohne die Triage-Zeile.
    gh_ohne, aufrufe_ohne = _github()
    _, ohne = _lauf(fz, gh_ohne, aufrufe_ohne, capsys)
    assert ohne["akten"]["graph"]["unsortiert"] == 3
    assert ohne["akten"]["graph"]["unsortiert_kennungen"] == [
        "178-t4378", "179-t4378", "180-t4378"
    ]
    assert ohne["triage"]["abgezogen"] == []


def test_beispiel_2_zweimal_derselbe_stand_dieselben_zahlen(akten, capsys):
    fz = importlib.import_module("fixdienst_zaehlen")
    akten["GRAPH"].write_text(
        "# MEMO\n\n" + _block("178-t4378") + _block("179-t4378")
        + _block("180-t4378", geloest=True), encoding="utf-8",
    )
    with akten["AUSFALL"].open("a", encoding="utf-8") as datei:
        datei.write("| 2026-12-17 | ticket-2 | `m2` | H | Konto leer |\n")
    gh, aufrufe = _github(
        "Triage 178-t4378: nächster Durchgang",
        issues=[
            {"number": 9998, "title": "Fehler beim Bauen", "parent": None},
            {"number": 9997, "title": "Dokumentation", "parent": None},
        ],
    )
    text_1, bericht_1 = _lauf(fz, gh, aufrufe, capsys)
    text_2, bericht_2 = _lauf(fz, gh, aufrufe, capsys)
    assert text_1 == text_2
    for bericht in (bericht_1, bericht_2):
        graph = bericht["akten"]["graph"]
        assert graph["gesamt"] == 3
        assert graph["offen"] == 2
        assert graph["geloest"] == 1
        assert graph["abgezogen"] == 1
        assert graph["unsortiert"] == 1
        assert graph["unsortiert_kennungen"] == ["179-t4378"]
        assert bericht["ausfall"]["zeilen"] == 2
        assert bericht["ausfall"]["ohne_bild"] == 1
        assert bericht["fix_tickets"]["anzahl"] == 1

    # Gegenprobe: genau eine weitere Datenzeile, sonst identischer Stand.
    with akten["AUSFALL"].open("a", encoding="utf-8") as datei:
        datei.write("| 2026-12-18 | ticket-3 | `m3` | ? | Neuer Grund |\n")
    text_3, geaendert = _lauf(fz, gh, aufrufe, capsys)
    assert text_3 != text_1
    assert geaendert["ausfall"]["zeilen"] == 3
    assert geaendert["ausfall"]["ohne_bild"] == 2
    assert geaendert["akten"]["graph"] == bericht_1["akten"]["graph"]


def test_beispiel_3_neue_graph_akte_index_lock_unter_park_treffer_w_fix_4b(
    akten, capsys,
):
    fz = importlib.import_module("fixdienst_zaehlen")
    neu = akten["graph"] / "t9999_20261218T060000Z_abcdef.md"
    alt = akten["graph"] / "t1111_20261201T060000Z_123456.md"
    neu.write_text(
        _block("190-t9999").replace("2026-12-16", "2026-12-18")
        + "Git meldet index.lock.\n", encoding="utf-8",
    )
    alt.write_text(
        _block("170-t1111").replace("2026-12-16", "2026-12-01")
        + "Git meldet index.lock.\n", encoding="utf-8",
    )
    gh, aufrufe = _github()
    _, bericht = _lauf(fz, gh, aufrufe, capsys)
    gruppen = [g for g in bericht["park_treffer"]
               if g["gruppe"] == "Park-Treffer W-FIX-4b"]
    assert len(gruppen) == 1
    gruppe = gruppen[0]
    assert gruppe["ab"] == "2026-12-12"
    assert "index.lock" in gruppe["suchwoerter"]
    assert len(gruppe["treffer"]) == 1
    treffer = gruppe["treffer"][0]
    assert treffer["datei"].endswith(neu.name)
    assert treffer["wort"] == "index.lock"
    assert treffer["datum"] == "2026-12-18"
    assert gruppe["altbestand"] >= 1

    # Gegenprobe: neue Datei aus der Akten-Ablage verschieben, nicht loeschen.
    neu.rename(akten["GRAPH"].parent.parent / neu.name)
    _, ohne = _lauf(fz, gh, aufrufe, capsys)
    gruppen_ohne = [g for g in ohne["park_treffer"]
                    if g["gruppe"] == "Park-Treffer W-FIX-4b"]
    assert len(gruppen_ohne) == 1
    assert gruppen_ohne[0]["treffer"] == []
    assert gruppen_ohne[0]["altbestand"] >= 1
