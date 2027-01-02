"""E3b: R17 bleibt bei weiter sichtbar, ohne andere Hinweis-Regeln."""
import datetime
from types import SimpleNamespace

import brief_preflight as bp
import tempo_ableitung
from test_docwacht_r17_park_datum import HEUTE, _park, paar


def _p20(datei):
    entry = {"claimed_files": [str(datei)], "claimed_plan_docs": []}
    return bp._p20_docwacht(entry, str(datei.parent), str(datei.parent), "4911-B", "4911", None)


def test_p20_weiter_zeigt_r17_vorschlag(monkeypatch, tmp_path):
    zeilen = [
        "[DOCWACHT] hinweis R10 plan:1 - verborgen",
        "[DOCWACHT] hinweis R16 plan:2 - verborgen",
        "[DOCWACHT] hinweis R17 plan:3 - Vorschlag 2027-01-02",
        "[DOCWACHT] hinweis R17 plan:4 - Park-Datum nicht geprüft: gh (ungemessen)",
        "[DOCWACHT] 4 Befund(e) - kein Halt",
    ]
    monkeypatch.setattr(bp, "_docwacht_tor_sicher", lambda *a, **k: ("weiter", zeilen))
    marker, text = _p20(tmp_path / "BAUPLAN_Test.md")
    assert marker == bp._SC_GREEN
    assert "Vorschlag 2027-01-02" in text
    assert "nicht geprüft: gh (ungemessen)" in text
    assert zeilen[-1] in text
    assert "R10" not in text and "R16" not in text


def test_p20_weiter_zeigt_nicht_geprueft(monkeypatch, tmp_path):
    kern = bp._docwacht_kern_lokal()

    class Uhr(datetime.date):
        @classmethod
        def today(cls):
            return HEUTE

    monkeypatch.setattr(kern, "datetime", SimpleNamespace(date=Uhr, timedelta=datetime.timedelta))
    monkeypatch.setattr(kern, "_R17_MESSUNG", None)

    def kaputt(heute=None):
        assert heute == HEUTE
        raise RuntimeError("Testmessfehler")

    monkeypatch.setattr(tempo_ableitung, "abstand_grenze", kaputt)
    _, datei = paar(tmp_path, "docs/vorhaben/bau-system/1500-t",
                    haupt_status=_park("2027-03-18"),
                    welle_status=_park("2027-03-18"))
    marker, text = _p20(datei)
    assert marker == bp._SC_GREEN
    assert "R17" in text and "nicht geprüft: Testmessfehler (ungemessen)" in text
    assert "R10" not in text and "R16" not in text
