"""#1292: nur synthetische Protokolle, keine Modelle/Server/GPUs."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "bench" / "qwen_1292"))
import gegenueberstellung as gu
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BELEGE = _ort_wurzeln.REL_BELEGE


def _verbrauch(**extra):
    return {"eingabe": 10, "cache_lesen": 20, "cache_schreiben": 0, "ausgabe": 5,
            "gesamt": 35, "anfragen": 1, "spitze_kontext": 100, "spitze_prompt": 90,
            "verdichtungen": [], "verdichtung_laeufe": 0, "verdichtung_eingabe": 0,
            "verdichtung_cache_lesen": 0, "verdichtung_cache_schreiben": 0,
            "verdichtung_ausgabe": 0, "token_vollstaendig": True, "token_luecken": [],
            "laenge_stopps": 0, "ueberlauf_fehler": 0, **extra}


def _satz(n, v, **extra):
    return {"satz": "aufruf", "fall": f"f{n}", "wdh": 1, "versuch": 1,
            "endgueltig": True, "soll": "NO-GO", "predicted": "NO-GO",
            "kat": "treffer", "dauer_s": n, "verbrauch": v, **extra}


def _schreibe(p, saetze):
    p.write_text("\n".join(json.dumps(s) for s in [{"satz": "kopf"}, *saetze]) + "\n",
                 encoding="utf-8")


def test_gegenueberstellung_mini_protokolle(tmp_path):
    q, o, ziel = [tmp_path / name for name in ("q.jsonl", "o.jsonl", "vergleich.md")]
    qsaetze = [
        _satz(1, _verbrauch(server_log={"anfragen": 1, "tokens_neu_verarbeitet": 10,
                                       "max_prompt_tokens": 90})),
        _satz(2, _verbrauch(verdichtungen=[{"grund": "threshold", "ergebnis": "ok"}],
            verdichtung_laeufe=1, verdichtung_eingabe=2, verdichtung_cache_lesen=3,
            verdichtung_ausgabe=4, server_log={"anfragen": 3, "tokens_neu_verarbeitet": 12,
                                              "max_prompt_tokens": 1000})),
        _satz(3, _verbrauch(eingabe=999999, ueberlauf_fehler=1, ueberlauf_prompt_max=196990,
            token_vollstaendig=False, token_luecken=["fehler_ohne_usage"],
            server_log={"anfragen": 0, "tokens_neu_verarbeitet": 195583,
                        "ueberlauf": True, "abgeschnitten": 0, "max_prompt_tokens": 200,
                        "ueberlauf_prompt_max": 196990})),
        _satz(4, _verbrauch(spitze_kontext=gu.FENSTER - gu.RESERVE))]
    osaetze = [_satz(n, {"eingabe": 1, "cache_schreiben": 2, "cache_lesen": 4,
                         "ausgabe": 5, "gesamt": 12, "kosten_usd": 0.25})
               for n in range(1, 5)]
    osaetze[0]["kat"] = "stelle_pruefen"
    _schreibe(q, qsaetze)
    _schreibe(o, osaetze)
    (tmp_path / "o_stellen.json").write_text(json.dumps({"entscheide": {
        "f1:1": {"urteil": "daneben", "wer": "Test", "grund": "Attrappe"}}}), encoding="utf-8")
    vorher = {p: p.read_bytes() for p in tmp_path.iterdir()}
    assert gu.main(["--qwen", str(q), "--opus", str(o), "--ziel", str(ziel)]) == 0
    text = ziel.read_text(encoding="utf-8")
    for p, daten in vorher.items():
        assert p.read_bytes() == daten
    zeilen = [z for z in text.splitlines() if z.startswith("| f")]
    assert len(zeilen) == 4
    assert "NO-GO | daneben" in zeilen[0]
    assert "| 3 | 4 | 5 |" in zeilen[0]  # Opus frisch = input + cacheWrite
    assert "verdichtet" in zeilen[1] and "1/9" in zeilen[1]
    assert "Server 3 / pi 2" in zeilen[1] and "Gegenprobe frisch" in zeilen[1]
    assert "ueberlauf" in zeilen[2] and "unvollst.: fehler_ohne_usage" in zeilen[2]
    assert "Überlauf-Prompt pi 196990 / Server 196990" in zeilen[2]
    assert "Server Prompt 200 / Überlauf-Prompt 196990" in text
    assert "an_schwelle" in zeilen[3]
    assert "Spitze Q pi" in text and "Spitze Q Server" in text
    assert "Qwen: Aufrufe 4; Dauer Summe 10 s / Median 2.5 s" in text
    assert "Token frisch 30 / Cache 60 / Ausgabe 15 / gesamt 105" in text
    assert "erfasst bei 3, unvollständig 1; Kosten 0 (lokal)" in text
    assert "Davon Verdichtung: Läufe 1 / Token 9" in text
    assert "Token frisch 12 / Cache 16 / Ausgabe 20 / gesamt 48" in text
    assert "Kosten 1.0 USD" in text
    assert "## Abgeschnittene/Fenster-Fälle" in text
    assert "## Unvollständige Token-Maße\n\n- f3 wdh 1: fehler_ohne_usage" in text


@pytest.mark.parametrize("v,marke", [
    ({}, "token_fehlt"),
    ({"token_grund": "pi_verbrauch fehlt in der Adapter-Huelle"}, "token_fehlt"),
    ({"anfragen": 1, "spitze_kontext": gu.FENSTER - gu.RESERVE - 1}, "frei"),
    ({"anfragen": 1, "spitze_kontext": gu.FENSTER - gu.RESERVE}, "an_schwelle"),
    ({"anfragen": 1, "laenge_stopps": 1, "spitze_kontext": gu.FENSTER},
     "ausgabe_abgeschnitten"),
    ({"anfragen": 1, "verdichtungen": [{}], "laenge_stopps": 1}, "verdichtet"),
    ({"server_log": {"ueberlauf": True, "abgeschnitten": 1}, "verdichtungen": [{}]},
     "server_abgeschnitten"),
    ({"anfragen": 1, "ueberlauf_fehler": 1, "server_log": {"abgeschnitten": 1}}, "ueberlauf"),
    ({"token_grund": "pi_verbrauch fehlt", "server_log": {"ueberlauf": True}},
     "ueberlauf"),
    ({"server_log": {"ueberlauf": True, "abgeschnitten": 0}}, "ueberlauf")])
def test_fenster_rangfolge(v, marke):
    assert gu.fenster_marke(v) == marke


def test_fehlende_werte_nie_null_und_endgueltig(tmp_path):
    q, o = tmp_path / "q.jsonl", tmp_path / "o.jsonl"
    _schreibe(q, [_satz(1, _verbrauch(), endgueltig=False), _satz(1, {}, dauer_s=None)])
    _schreibe(o, [])
    text = gu.gegenueberstellung(q, o)
    zeile = next(z for z in text.splitlines() if z.startswith("| f1"))
    assert "| – | – | – |" in zeile
    assert "token_fehlt" in zeile
    assert "Qwen: Aufrufe 1; Dauer Summe – s / Median – s" in text
    assert "Token frisch – / Cache – / Ausgabe – / gesamt –" in text
    assert "erfasst bei 0, unvollständig 1" in text
    assert "Opus: Aufrufe 0" in text
    # Ohne pi-Verbrauch keine stille Fenster-Wertung: der Satz steht als Luecke.
    assert ("## Unvollständige Token-Maße\n\n- f1 wdh 1: kein gültiger pi-Verbrauch "
            "(pi_verbrauch fehlt); Fenster nicht bewertet") in text
    assert "## Abgeschnittene/Fenster-Fälle\n\nKeine." in text


def test_gegenprobe_toleranz_und_null():
    assert gu._befund(_verbrauch(eingabe=100, server_log={"tokens_neu_verarbeitet": 101})) == "–"
    assert "Gegenprobe" in gu._befund(_verbrauch(eingabe=100,
                                                  server_log={"tokens_neu_verarbeitet": 102}))
    assert "Gegenprobe" in gu._befund(_verbrauch(eingabe=0,
                                                  server_log={"tokens_neu_verarbeitet": 1}))


def test_ueberlauf_server_spitze_ist_keine_abgelehnte_anfrage():
    text = gu._befund(_verbrauch(ueberlauf_fehler=1, ueberlauf_prompt_max=196990,
                                server_log={"max_prompt_tokens": 200}))
    assert "Überlauf-Prompt pi 196990 / Server –" in text


def test_ziel_darf_keine_quelle_ueberschreiben(tmp_path):
    p = tmp_path / "q.jsonl"
    _schreibe(p, [])
    with pytest.raises(SystemExit):
        gu.main(["--qwen", str(p), "--opus", str(p), "--ziel", str(p)])


def test_fehlende_quelle_bricht_ab(tmp_path):
    o = tmp_path / "o.jsonl"
    _schreibe(o, [])
    ziel = tmp_path / "vergleich.md"
    with pytest.raises(SystemExit):
        gu.main(["--qwen", str(tmp_path / "fehlt.jsonl"), "--opus", str(o),
                 "--ziel", str(ziel)])
    assert not ziel.exists()


