"""R17: zu weite Park-Daten melden, nie halten; Netz bleibt ersetzt."""

import datetime
from types import SimpleNamespace

import pytest

import docwacht_bauplan_waechter as w
import tempo_ableitung as tempo
from test_e4_sitzungsgroesse import _plan, _zeilen

HEUTE = datetime.date(2026, 12, 18)

# Lokale Plan-Bausteine (klein kopiert aus test_docwacht_bauplan_waechter, damit dieser schwere
# Test nicht importiert wird; Vortest vortest-schwer).
HAUPT = "BAUPLAN_Probe.md"
WELLE = "BAUPLAN_Probe_W1.md"

LEGENDE = ("**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · "
           "🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht")
KOPF_HAUPT = "**Stand:** 2026-10-13 · **Bearbeiter:** ticket-9001 · **Konzept:** [K](../konzepte/KONZEPT_Probe.md)"
KOPF_WELLE = "**Stand:** 2026-10-13 · **Bearbeiter:** ticket-9001 · **Hauptplan:** [P](%s)" % HAUPT
KURZ = ("**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
        "**Zuletzt geändert:** 2026-10-13: Probe.\n\n"
        "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n")
TABELLE_KOPF = "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n|---|---|---|---|\n"
ZIEL_KARTE = (
    "## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"
    "| **Wer tut danach was anders** | Hans liest eine Zahl ab |\n"
    "| **Woran gemessen (eine Messgröße)** | Probezahl |\n"
    "| **Ausgangswert** | 0 |\n| **Prüftermin** | 2026-12-15 |\n"
    "| **Versuchsobjekt** | keins |\n| **Kernziele** | Z1 unten |\n\n"
    "- **Z1 — Probe:** „Die Probe trägt.“\n\n")
ZUORDNUNG = ("## Zuordnung Kernziel → Welle\n\n| Kernziel | Welle(n) | Wie |\n|---|---|---|\n"
             "| **Z1** Probe | W1 | trägt |\n\n**Lücken:** keine\n\n")
VISION = ("## Vision-Anker\n\nIn einem Satz: Die Probe trägt.\n\n1. Schritt eins\n2. Schritt zwei\n\n"
          "**Visuelle Karte:**\n```\nA → B\n```\n")


def haupt_text(status="📋"):
    return ("# BAUPLAN — Probe\n\n" + KOPF_HAUPT + "\n\n## Hans-Übersicht\n\n"
            "**Was die Initiative tut:** Probe.\n\n" + TABELLE_KOPF
            + "| Probe (W1, [Wellen-Bauplan](%s)) | tut etwas | muss | %s |\n\n" % (WELLE, status)
            + LEGENDE + "\n\n" + KURZ + ZIEL_KARTE + ZUORDNUNG + VISION)


def welle_text(status="✅"):
    return ("# BAUPLAN — Probe · Welle\n\n" + KOPF_WELLE + "\n\n## Hans-Übersicht\n\n"
            "**Was die Welle tut:** Probe.\n\n" + TABELLE_KOPF
            + "| Aufsetzen (W1-1) | Gerüst steht | muss | %s |\n" % status
            + "| Nachweisen (W1-2) | Zahl wird abgelesen | muss | %s |\n\n" % status
            + LEGENDE + "\n\n" + KURZ
            + "## Ziel-Karte\n\n**Verweis:** [Ziel-Karte im Hauptplan](%s#ziel-karte) · "
              "**Kernziele:** Z1 · **Versuchsobjekt:** keins\n\n" % HAUPT
            + "## Vision-Anker\n\n**Verweis:** [Vision-Anker im Hauptplan](%s#vision-anker) · "
              "Die Welle trägt den Zahlableselauftrag.\n" % HAUPT)


def schreibe(tmp_path, ordner, name, text):
    ziel = tmp_path / ordner
    ziel.mkdir(parents=True, exist_ok=True)
    datei = ziel / name
    datei.write_text(text, encoding="utf-8")
    return datei


def paar(tmp_path, ordner, haupt_status="📋", welle_status="✅"):
    h = schreibe(tmp_path, ordner, HAUPT, haupt_text(haupt_status))
    wl = schreibe(tmp_path, ordner, WELLE, welle_text(welle_status))
    return h, wl


@pytest.fixture(autouse=True)
def messung(monkeypatch):
    # Prozess-Memo je Test isolieren, auch im Verify-RED auf dem alten Kern.
    monkeypatch.setattr(w, "_R17_MESSUNG", None, raising=False)
    monkeypatch.setattr(tempo, "abstand_grenze", lambda heute=None: (15, "Testmessung"),
                        raising=False)


def _datei(tmp_path, *felder):
    return _plan(tmp_path, _zeilen(*[(f"E{i}", f) for i, f in enumerate(felder, 1)]), [])


def _park(datum):
    return f"⏸ Park · Auslöser: x · Review {datum}"


def _befunde(datei):
    return [b for b in w.pruefe_plan(datei.read_text(encoding="utf-8"), str(datei),
                                    heute=HEUTE) if b["regel"] == "R17"]


def test_weites_datum_ergibt_hinweis_mit_vorschlag(tmp_path, monkeypatch):
    class Uhr(datetime.date):
        @classmethod
        def today(cls):
            return HEUTE

    monkeypatch.setattr(w, "datetime", SimpleNamespace(date=Uhr, timedelta=datetime.timedelta),
                        raising=False)
    datei = _datei(tmp_path, _park("2027-03-18"))
    # Ohne neuen Parameter: Verify RED muss das fehlende Verhalten zeigen,
    # nicht bloss eine auf dem alten Stand unbekannte Signatur.
    befunde = [b for b in w.pruefe_plan(datei.read_text(encoding="utf-8"), str(datei))
               if b["regel"] == "R17"]
    assert len(befunde) == 1
    b = befunde[0]
    assert b["art"] == "hinweis"
    assert "Etappe E1" in b["detail"] and "Review 2027-03-18" in b["detail"]
    assert "90 Tage" in b["detail"] and "15 Tage" in b["detail"]
    assert "Vorschlag 2027-01-02" in b["detail"] and "Testmessung" in b["detail"]
    assert datei.read_text(encoding="utf-8").splitlines()[b["zeile"] - 1].startswith("| E1")


def test_datum_innerhalb_grenze_kein_hinweis(tmp_path, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(tempo, "abstand_grenze",
                        lambda heute=None: (aufrufe.append(heute) or 15, "Testmessung"))
    assert _befunde(_datei(tmp_path, _park("2027-01-02"), _park("2026-12-25"))) == []
    assert _befunde(_datei(tmp_path, _park("2027-03-18")))
    assert aufrufe == [HEUTE]  # Auch erfolgreiche Messungen pro Prozess nur einmal.


@pytest.mark.parametrize("felder", [(), ("📋",), (_park("2026-12-01"), _park("2026-12-18"))])
def test_ohne_zukunfts_datum_kein_abstand_abruf(tmp_path, monkeypatch, felder):
    aufrufe = []
    monkeypatch.setattr(tempo, "abstand_grenze", lambda heute=None: aufrufe.append(heute))
    assert _befunde(_datei(tmp_path, *felder)) == []
    assert aufrufe == []


@pytest.mark.parametrize("fehler", [tempo.Abbruch, RuntimeError, OSError, ValueError])
def test_messfehler_eine_zeile_nicht_geprueft(tmp_path, monkeypatch, fehler):
    aufrufe = []

    def kaputt(heute=None):
        aufrufe.append(heute)
        raise fehler("Messgrund")

    monkeypatch.setattr(tempo, "abstand_grenze", kaputt)
    for datum in ("2027-03-18", "2027-04-18"):
        befunde = _befunde(_datei(tmp_path, _park(datum), _park(datum)))
        assert len(befunde) == 1
        assert befunde[0]["art"] == "hinweis"
        assert befunde[0]["detail"] == "Park-Datum nicht geprüft: Messgrund (ungemessen)"
        assert w.entscheide_weitergabe(befunde, "neu", "abschluss", w.HALT_FREIGABE)["weiter"]
    assert aufrufe == [HEUTE]


def test_docwacht_tor_abschluss_weiter(tmp_path, monkeypatch):
    # Die echte Tor-Kette soll laufen, mit fest eingespeister Uhr.
    class Uhr(datetime.date):
        @classmethod
        def today(cls):
            return HEUTE

    monkeypatch.setattr(w, "datetime", SimpleNamespace(date=Uhr, timedelta=datetime.timedelta))
    haupt, datei = paar(tmp_path, "docs/vorhaben/bau-system/1500-t",
                       haupt_status=_park("2027-03-18"),
                       welle_status=_park("2027-03-18"))
    ergebnis, zeilen = w.docwacht_tor([str(haupt), str(datei)], "abschluss", root=str(tmp_path),
                                     schreiben=False)
    assert ergebnis == "weiter", zeilen
    assert any(" R17 " in z and "2027-01-02" in z for z in zeilen)
    assert "R17" not in w.HALT_FREIGABE


def test_hybrid_zelle_und_ohne_review(tmp_path):
    befunde = _befunde(_datei(tmp_path, "✅ fertig · " + _park("2027-03-18"),
                               "⏸ Park · Auslöser: x", _park("2027-02-30")))
    assert len(befunde) == 1 and "Etappe E1" in befunde[0]["detail"]
