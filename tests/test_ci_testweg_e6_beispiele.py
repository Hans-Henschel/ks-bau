"""SYS-PCLAST-01 W3-E6 — abgenommene Beispiele 1 bis 5 zur 45-%-Lastschwelle.

Je Beispiel genau ein Test gegen die oeffentliche Wegwahl `ci_testweg.waehle`.
Neues Verhalten: `auto` faehrt unter 45 % lokal, ab 45 % alle 5 Teile auf GitHub;
die mittlere Stufe `kombi` gibt es nur noch als Handschalter.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_testweg as ctw  # noqa: E402
from _ort_hilfe import EIGEN_LABEL  # noqa: E402

RUNNER_LOKAL = [EIGEN_LABEL, "Windows", "ks-test"]


def _auto(prozent, *, zustand="gelesen", sperre="frei"):
    return ctw.waehle("auto", "", "", None, last_zustand=zustand,
                      last_prozent=prozent, sperre=sperre)


def test_beispiel_1_auto_44_9_laeuft_lokal():
    w = _auto(44.9)
    assert w["weg"] == "lokal" and w["teile"] == 2
    assert [m["teil"] for m in w["matrix"]] == [1, 2]
    assert all(m["weg"] == "lokal" and m["runner"] == RUNNER_LOKAL for m in w["matrix"])
    assert "Last: 44,9 % (gelesen)" in ctw._last_text(w)


def test_beispiel_2_auto_45_0_laeuft_komplett_auf_github():
    w = _auto(45.0)
    assert w["weg"] == "github" and w["teile"] == 5
    assert [m["teil"] for m in w["matrix"]] == [1, 2, 3, 4, 5]
    assert all(m["weg"] == "github" and m["runner"] == "windows-latest" for m in w["matrix"])
    assert w["teile_schwer"] == 0


def test_beispiel_3_unbekannte_last_hosted_ausser_sperrstand_gl12():
    unbekannt = _auto(None, zustand="unbekannt")
    assert unbekannt["weg"] == "github" and unbekannt["teile"] == 5
    assert "Last unbekannt, als hohe Last behandelt" in unbekannt["grund"]
    faelle = [
        _auto(95, sperre=None),
        _auto(95, sperre="gesperrt: GitHub hat hosted abgelehnt"),
    ]
    for w in faelle:
        assert w["weg"] == "lokal" and w["teile"] == 2
        assert all(m["weg"] == "lokal" for m in w["matrix"])
        assert w["warnung"] or "unbekannt" in w["grund"]


def test_beispiel_4_handschalter_kombi_ist_unabhaengig_von_der_last():
    for last in (10, 50, 95):
        w = ctw.waehle("kombi", "", "", None, last_zustand="gelesen",
                       last_prozent=last, sperre="frei")
        assert w["weg"] == "kombi" and w["teile"] == 5 and w["teile_schwer"] == 3
        assert [m["weg"] for m in w["matrix"]] == ["lokal"] * 2 + ["github"] * 3


def test_beispiel_5_auto_bei_95_wie_bei_50_ohne_zweite_stufe():
    w50, w95 = _auto(50), _auto(95)
    for w in (w50, w95):
        assert w["weg"] == "github" and w["teile"] == 5
        assert w["auto_wunsch"] == "github"
    assert w50["matrix"] == w95["matrix"]

# GL-12 (#2986): Beispiel 3 (unbekannte Last) ersetzt durch test_beispiel_3_unbekannte_last_hosted_ausser_sperrstand_gl12.
