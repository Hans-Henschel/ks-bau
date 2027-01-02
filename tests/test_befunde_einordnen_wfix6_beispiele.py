"""Abnahme-Beispiele W-FIX-6 (Ticket #4838), Bau E1.

1. Gegeben eine alte Zeile mit „Klasse: Limit“ und Bild `?`; nach dem Lauf trägt sie `H`, Datum und Modell unverändert.
Fängt: Bild nicht gesetzt oder Datum/Modell verändert; fängt nicht: die 887-Zeilen-Auswahl (Daten-Lauf E2).
2. Gegeben eine Zeile „Klasse: sonstiges“ ohne Konto-Absage-Wortlaut; sie bleibt `?` (Teil „Gruppen-Triage an #4565“ ist Etappe E3, kein Code dieses Baus).
Fängt: Mitzählen/Umsetzen einer Zeile ohne Absage-Wortlaut; fängt nicht: die Triage-Zeile.

Zuordnung Beispiel -> Test:
1 -> test_beispiel_1_limit_zeile_wird_h
2 -> test_beispiel_2_sonstiges_bleibt_fragezeichen
"""

import importlib
import json
from pathlib import Path

import pytest

KOPF = ("# MEMO — Test\n\n## Die bekannten Fehlerbilder\n\n"
        "**H · Kontingent erschoepft.** Text.\n\n## Die Reihe\n\n"
        "| Datum | Set | Modell | Bild | Ausfallgrund |\n"
        "|---|---|---|---|---|\n")
LIMIT = "| 2026-12-10 | ticket-1 | `m1` | ? | rate limit · Klasse: Limit · Schlüssel: k1 |\n"
SONST = "| 2026-12-11 | ticket-2 | `m2` | ? | Connection error. · Klasse: sonstiges |\n"
VERMERK = "Einordnung: W-FIX-6 klasse"


@pytest.fixture
def akte(tmp_path, monkeypatch):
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
    for name, datei in namen.items():
        monkeypatch.setattr(befunde, name, basis / datei)
        if name != "AUSFALL_ARCHIV":
            (basis / datei).write_text("# MEMO\n", encoding="utf-8")
    for art in ("graph", "ticketweg", "fremdrepo", "ausfaelle", "fehlerbilder"):
        (basis / art).mkdir()
    monkeypatch.setattr(befunde, "REPO", tmp_path)
    monkeypatch.setenv("KS_PRUEFER_ROTATION", str(tmp_path / "buch.json"))
    befunde.AUSFALL.write_text(KOPF + LIMIT + SONST, encoding="utf-8")
    return befunde


def _zeile(befunde, modell):
    return next((n, z) for n, z in befunde.reihe(befunde.lies(befunde.AUSFALL))[2]
                if modell in z)


def _einordnen_m1(befunde):
    nr, _ = _zeile(befunde, "`m1`")
    return befunde.main([
        "einordnen", "--set-id", "ticket-4838", "--zeile", str(nr),
        "--bild", "H", "--datum", "2026-12-10", "--modell", "m1",
        "--vermerk", VERMERK])


def test_beispiel_1_limit_zeile_wird_h(akte):
    _, vorher = _zeile(akte, "`m1`")
    assert _einordnen_m1(akte) == 0
    _, nachher = _zeile(akte, "`m1`")
    cv, cn = akte.zellen(vorher), akte.zellen(nachher)
    assert cv[3] == "?" and cn[3] == "H"
    assert cn[0] == cv[0] == "2026-12-10"
    assert cn[2] == cv[2]
    assert VERMERK in cn[4]


def test_beispiel_2_sonstiges_bleibt_fragezeichen(akte, capsys):
    fz = importlib.import_module("fixdienst_zaehlen")
    assert _einordnen_m1(akte) == 0

    def gh(*args):
        return json.dumps([] if args[0] == "issue" else [[]])

    def stand():
        return {"origin_main": "abc1234567", "kopf": "def7654321"}

    capsys.readouterr()
    assert fz.main(["--json"], gh=gh, stand=stand) == 0
    b = json.loads(capsys.readouterr().out)
    _, sonst = _zeile(akte, "`m2`")
    assert akte.zellen(sonst)[3] == "?"
    assert b["ausfall"]["ohne_bild"] == 1
    assert b["ausfall"]["eingeordnet_w_fix_6"]["wert"] == 1
