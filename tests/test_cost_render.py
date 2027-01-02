#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests für scripts/cost_render.py (SYS-COSTVIEW-001 Teil 1 Kosten-Viewer).

Hermetisch: schreibt Fake-Zettel in ein temp-Verzeichnis, liest NIE den echten
Hauptordner. Prüft die Codex-Auflagen (Main/Subs-Trennung, ohne-Messung nicht 0,
_historisch ausgeschlossen, alles escaped).
Lauffähig ohne pytest:  python3 tests/test_cost_render.py
"""

import json
import os
import sys
import tempfile

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
sys.path.insert(0, _SCRIPTS)

import cost_render as cr  # noqa: E402


def _zettel(d, name, **fields):
    base = {
        "welle_id": name, "set_id": "set-x",
        "started_at": "2026-06-01T10:00:00+00:00", "klasse": 1,
        "totals": {"gesamt": 1000},
        "subs_total": {"gesamt": 0},
        "main_chain": {"models": {"claude-opus-4-8": 1000}},
        "subs": [],
    }
    base.update(fields)
    with open(os.path.join(d, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(base, f)


def test_drei_hauptzahlen_getrennt():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-A", totals={"gesamt": 1000}, subs_total={"gesamt": 200})
        _zettel(d, "W-B", totals={"gesamt": 3000}, subs_total={"gesamt": 50})
        data = cr.collect_cost_data(d)
        assert data["main_sum"] == 4000          # nur Main-Chain
        assert data["subs_sum"] == 250           # Subs separat
        assert data["gesamt_sum"] == 4250        # = Main + Subs, nie vermischt
        assert data["n_valide"] == 2


def test_ohne_messung_nicht_als_null():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-OK", totals={"gesamt": 5000})
        _zettel(d, "W-MIN", totals={}, main_chain={})          # manual_minimal: kein gesamt
        _zettel(d, "W-ZERO", totals={"gesamt": 0})             # 0 zählt nicht als Messung
        data = cr.collect_cost_data(d)
        assert data["main_sum"] == 5000                        # die 0/leeren NICHT mitgezählt
        assert data["n_valide"] == 1
        assert data["n_ohne"] == 2
        assert set(data["ohne_messung"]) == {"W-MIN", "W-ZERO"}


def test_unlesbar_gezaehlt_kein_crash():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-OK")
        with open(os.path.join(d, "kaputt.json"), "w", encoding="utf-8") as f:
            f.write("{ das ist kein json")
        data = cr.collect_cost_data(d)
        assert data["n_valide"] == 1
        assert data["n_unlesbar"] == 1


def test_schliesst_historisch_aus():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-LIVE")
        hist = os.path.join(d, "_historisch", "ticket-9003")
        os.makedirs(hist)
        _zettel(hist, "W-ALT")                                 # darf NICHT gelesen werden
        data = cr.collect_cost_data(d)
        assert data["n_total"] == 1                            # nur top-level
        assert [w["welle_id"] for w in data["wellen"]] == ["W-LIVE"]


def test_aufschluesselung_pro_modell_set_tag():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-A", set_id="ticket-9001", started_at="2026-06-01T00:00:00+00:00",
                totals={"gesamt": 1000}, main_chain={"models": {"claude-opus-4-8": 1000}})
        _zettel(d, "W-B", set_id="ticket-9002", started_at="2026-06-02T00:00:00+00:00",
                totals={"gesamt": 2000}, main_chain={"models": {"claude-opus-4-7": 2000}})
        data = cr.collect_cost_data(d)
        assert data["pro_modell"]["claude-opus-4-8"] == 1000
        assert data["pro_modell"]["claude-opus-4-7"] == 2000
        assert data["pro_set"] == {"ticket-9001": 1000, "ticket-9002": 2000}
        assert data["pro_tag"]["2026-06-01"] == 1000
        # pro_modell-Summe = main_sum (main_chain.tokens == totals.gesamt)
        assert sum(data["pro_modell"].values()) == data["main_sum"]


def test_html_struktur_wohlgeformt():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-A")
        h = cr.render_cost_html(cr.collect_cost_data(d))
        assert h.startswith("<!DOCTYPE html>")
        assert "Hauptchat" in h and "Subagenten" in h and "Gesamt" in h
        assert h.rstrip().endswith("</html>")


def test_html_escapes_user_data():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-A", welle_id="<script>alert(1)</script>", set_id="<b>set</b>")
        h = cr.render_cost_html(cr.collect_cost_data(d))
        assert "<script>alert(1)</script>" not in h
        assert "&lt;script&gt;" in h


def test_html_escapes_klasse():
    # Regression (wie im frueheren Board-Viewer): klasse roh ins HTML wäre Injection.
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-A", klasse="<i>x</i>")
        h = cr.render_cost_html(cr.collect_cost_data(d))
        assert "<i>x</i>" not in h
        assert "&lt;i&gt;" in h


def test_html_leer_kein_crash():
    with tempfile.TemporaryDirectory() as d:
        h = cr.render_cost_html(cr.collect_cost_data(d))
        assert h.startswith("<!DOCTYPE html>")
        assert "0 gemessen" in h or "von 0 Zetteln" in h


def test_sub_modelle_separat():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-A", subs_total={"gesamt": 500},
                subs=[{"models": {"claude-haiku-4-5": 500}}])
        data = cr.collect_cost_data(d)
        assert data["sub_modelle"].get("claude-haiku-4-5") == 500
        assert data["subs_sum"] == 500
        assert data["main_sum"] == 1000               # Main unberührt von Subs


def test_models_als_liste_kein_crash():
    # Echte Schema-Falle: main_chain.models / subs[].models mal Liste statt dict.
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-LISTE",
                main_chain={"models": ["opus", "fable"]},          # Liste statt dict
                subs=[{"models": ["haiku"]}])                      # Liste statt dict
        data = cr.collect_cost_data(d)
        assert data["n_valide"] == 1                               # kein Crash
        assert data["main_sum"] == 1000                           # Summe trotzdem korrekt
        assert data["pro_modell"] == {}                           # Liste liefert keinen Split
        assert data["sub_modelle"] == {}


def test_nicht_dict_felder_kein_crash():
    # totals/subs_total/main_chain als truthy Nicht-dict (Liste) — darf nicht crashen.
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-X", totals=["a", "b"], subs_total=[1, 2], main_chain=["x"])
        data = cr.collect_cost_data(d)
        assert data["n_unlesbar"] == 0                 # kein Crash, sauber behandelt
        assert "W-X" in data["ohne_messung"]           # totals nicht lesbar -> ohne Messung


def test_welle_set_id_nicht_str_kein_crash():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-A", welle_id=["a"], set_id={"x": 1})   # beide Nicht-str
        data = cr.collect_cost_data(d)                       # kein Sort/Dict-Key-Crash
        assert data["n_valide"] == 1
        assert "?" in data["pro_set"]                        # set_id -> "?" zurückgefallen


def test_model_bool_negativ_ignoriert():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-A", main_chain={"models": {"opus": 1000, "flag": True, "neg": -5}})
        data = cr.collect_cost_data(d)
        assert data["pro_modell"] == {"opus": 1000}          # bool + negativ raus


def test_modell_split_abdeckung_ausgewiesen():
    with tempfile.TemporaryDirectory() as d:
        _zettel(d, "W-A", totals={"gesamt": 1000}, main_chain={"models": {}})  # Main, aber kein Split
        data = cr.collect_cost_data(d)
        assert data["main_sum"] == 1000
        assert data["modell_split_sum"] == 0
        assert "Modell-Split deckt" in cr.render_cost_html(data)   # Differenz sichtbar


def test_fmt_tok():
    assert cr._fmt_tok(4_022_460_720).endswith("Mrd")
    assert cr._fmt_tok(358_184_750).endswith("Mio")
    assert cr._fmt_tok(34_300).endswith("k")
    assert cr._fmt_tok(0) == "0"
    assert cr._fmt_tok("kaputt") == "?"


def _run():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"  PASS {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL {fn.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} grün")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_run())
