"""Tests für die BAUCH-Erkennung in scripts/tempo_ableitung.py (W-ZG-1, #1556)."""

import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import park_wiedervorlage  # noqa: E402
import tempo_ableitung  # noqa: E402


def _abstaende(monkeypatch, review_text):
    """Ein Park mit Bezugstag 2026-11-01 und dem gegebenen Review-Datum-Text."""
    park = {"number": 1,
            "body": f"## Review-Datum\n{review_text}\n"}
    zweit = [{"number": 1, "createdAt": "2026-11-01T12:00:00Z", "comments": []}]
    monkeypatch.setattr(park_wiedervorlage, "gh_abruf_standard", lambda: [park])
    monkeypatch.setattr(tempo_ableitung, "_abruf", lambda *a, **k: zweit)
    return tempo_ableitung._park_abstaende()


def test_kein_bauch_ohne_warnzeichen_zaehlt_nicht(monkeypatch):
    erg = _abstaende(monkeypatch, "2026-12-01 — kein BAUCH, empirisch festgelegt")
    assert erg == ([30], [30], 0, 1, 0)


def test_marke_in_kopfzeile_wird_ausgenommen(monkeypatch):
    park = {"number": 1,
            "body": "- **Review-Datum:** 2026-12-01 (⚠ BAUCH)\n\n## Review-Datum\n2026-12-01\n"}
    zweit = [{"number": 1, "createdAt": "2026-11-01T12:00:00Z", "comments": []}]
    monkeypatch.setattr(park_wiedervorlage, "gh_abruf_standard", lambda: [park])
    monkeypatch.setattr(tempo_ableitung, "_abruf", lambda *a, **k: zweit)
    assert tempo_ableitung._park_abstaende() == ([30], [], 1, 1, 0)


def test_ein_tag_plus_mikrosekunde_wird_zwei_tage():
    tage = 1 + 1e-6 / 86400
    assert tempo_ableitung._quantil([tage])[2] == 2


@pytest.mark.parametrize("marke", ["⚠ BAUCH", "⚠️ BAUCH"])
def test_ausdrueckliche_bauch_marke_wird_ausgenommen(monkeypatch, marke):
    erg = _abstaende(monkeypatch, f"2026-12-01 — {marke}")
    assert erg == ([30], [], 1, 1, 0)
