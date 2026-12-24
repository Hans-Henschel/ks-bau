"""W13 E4a, notwendigkeit: muss; kleine namenlose Orca-Fixtures.

Beruehrt: dieses Testmodul, neues scripts/cockpit_claude_verbrauch.py,
scripts/cockpit_realkosten.py und dessen Tests. Abhaengigkeiten: MODELLE
(nur Import), Rechenkern-Fenster; Sammler/Kacheln: leer, kein Anschluss.
Verify RED: fehlender Leser; falscher Cache-Preis, Heute im Fenster,
fehlender/unfertiger Tag, ungepruefte Form und stiller Nullpreis.
V5-Abweichung: nur die drei im Auftrag genannten Dateien, keine Lastprobe.
Die Zahlen unten sind synthetische Testeingaben; Preise unabhaengig aus
MODELLE Standard (Opus: 4/20/0.20/5/8 USD je Mio, Haiku: 0.10 USD Input).
"""
from copy import deepcopy
from datetime import date, datetime, time, timedelta, timezone
import importlib
import json
from zoneinfo import ZoneInfo

import pytest

import cockpit_realkosten as rk

ZONE = ZoneInfo("Europe/Berlin")  # W13 Entscheid 5.
JETZT = datetime(2026, 12, 21, 12, tzinfo=ZONE)  # Synthetische Ortszeit.
TAG = timedelta(days=1)  # Kalendergrenzen laut Auftrag.
MIO = 1_000_000  # Preise je Mio Token, langfuse_modelle.MODELLE.
MS = 1000  # Orca scanState: Millisekunden.
OPUS = "claude-opus-5-6"  # Bestehender Standardpreis.


def zeile(tag, modell=OPUS, **token):
    return {"day": tag.isoformat(), "model": modell, "inputTokens": MIO,
            "outputTokens": 0, "cacheReadTokens": 0, "cacheWriteTokens": 0,
            "cacheWrite1hTokens": 0, **token}


def quelle(jetzt=JETZT):
    return {"schemaVersion": 7,
            "scanState": {"enabled": True,
                          "lastScanStartedAt": jetzt.timestamp() * MS,
                          "lastScanCompletedAt": jetzt.timestamp() * MS,
                          "lastScanError": None},
            "dailyAggregates": [zeile(jetzt.date() - TAG * n)
                                for n in range(1, rk.FENSTER_TAGE + 1)]}


@pytest.fixture
def lesen(tmp_path, monkeypatch):
    # Import erst im Test: alle sieben neuen Tests laufen auch vor dem Bau an.
    cv = importlib.import_module("cockpit_claude_verbrauch")
    pfad = tmp_path / "orca-claude-usage.json"
    monkeypatch.setattr(cv, "VERBRAUCH_PFAD", pfad)

    def lauf(roh, jetzt=JETZT):
        pfad.write_text(json.dumps(roh), encoding="utf-8")
        vorher = pfad.read_bytes()
        aus = cv.lesen(jetzt=jetzt)
        assert pfad.read_bytes() == vorher
        return aus

    lauf.pfad = pfad
    lauf.modul = cv
    return lauf


def abgeschlossen(aus, jetzt=JETZT):
    von, bis = rk.fenster(jetzt.astimezone(ZONE).date())
    return {tag: (None if any(m["usd"] is None for m in modelle.values())
                  else sum(m["usd"] for m in modelle.values()))
            for tag, modelle in aus["tage"].items() if von <= tag <= bis}


# Naechster: test_beispiel03_claude_verhaeltnis_und_annahmerechnung;
# nur neu faengt falsche Token-Art-/Cache-Dauerpreise und Projekt-Summierung.
def test_beispiel03_claude_tageswerte_cache_dauer(lesen):
    roh = quelle()
    tag = JETZT.date() - TAG
    roh["dailyAggregates"].extend([
        zeile(tag, outputTokens=MIO, cacheReadTokens=MIO,
              cacheWriteTokens=MIO, cacheWrite1hTokens=MIO / 2),
        zeile(tag, "claude-haiku-5-5")])
    aus = lesen(roh)
    assert aus["lesbar"] and not aus["cache_dauer_angenommen"]
    assert aus["tage"][tag][OPUS] == {"usd": pytest.approx(34.7), "tokens": 5 * MIO}
    assert aus["tage"][tag]["claude-haiku-5-5"]["usd"] == pytest.approx(0.10)
    del roh["dailyAggregates"][-2]["cacheWrite1hTokens"]
    angenommen = lesen(roh)
    assert angenommen["tage"][tag][OPUS]["usd"] == pytest.approx(36.2)
    assert angenommen["cache_dauer_angenommen"]
    assert "Cache-Dauer angenommen: 1 h" in angenommen["hinweis"]


# Naechster: test_beispiel03_claude_verhaeltnis_und_annahmerechnung;
# dieser hat nur Fenstersumme, keine heutige Orca-Zeile oder DST-Grenzen.
def test_beispiel08_claude_heute_getrennt(lesen):
    for jetzt in (JETZT, datetime(2026, 3, 30, 0, 30, tzinfo=ZONE),
                  datetime(2026, 10, 26, 0, 30, tzinfo=ZONE)):
        roh = quelle(jetzt)
        stand = jetzt.astimezone(timezone.utc) - timedelta(minutes=30)
        roh["scanState"]["lastScanCompletedAt"] = stand.timestamp() * MS
        roh["dailyAggregates"].append(zeile(jetzt.date(), inputTokens=10 * MIO))
        aus = lesen(roh, jetzt.astimezone(timezone.utc))
        assert aus["heute"]["tag"] == jetzt.date()
        assert aus["heute"]["modelle"][OPUS]["usd"] == 40
        assert aus["heute"]["text"] == "heute bisher"
        assert aus["heute"]["datenalter_sekunden"] == 1800
        assert datetime.fromisoformat(aus["stand"]) == stand
        assert aus["fehlende_tage"] == []
        werte = abgeschlossen(aus, jetzt)
        assert len(werte) == rk.FENSTER_TAGE
        assert jetzt.date() not in werte and sum(werte.values()) == 120


# Naechster: test_beispiel09_orca_tag_fehlt; nur neu entdeckt Luecke aus Datei
# und unterscheidet Scan vor/ab Tagesende (inkl. Sommerzeitwechsel).
def test_beispiel09_claude_tag_fehlt(lesen):
    roh = quelle()
    fehlt = date(2026, 12, 15)  # Beispiel 9.
    roh["dailyAggregates"] = [z for z in roh["dailyAggregates"] if z["day"] != fehlt.isoformat()]
    aus = lesen(roh)
    assert aus["fehlende_tage"] == [fehlt]
    preise = {"abos": [{"anbieter": "Claude", "bezeichnung": "A", "betrag": 180,
                        "ab": None, "bis": None}], "aufladbar": [], "aufladungen": [], "kurs": None}
    wert = rk.verhaeltnis(preise, "Claude", abgeschlossen(aus), rk.fenster(JETZT.date()),
                          fehlende_orca_tage=aus["fehlende_tage"])
    assert wert["text"] == "noch nicht belastbar, Orca-Tag fehlt"
    assert wert["wert"] is None
    for jetzt in (JETZT, datetime(2026, 3, 30, 12, tzinfo=ZONE),
                  datetime(2026, 10, 26, 12, tzinfo=ZONE)):
        ende = datetime.combine(jetzt.date(), time.min, ZONE)
        roh = quelle(jetzt)
        roh["scanState"]["lastScanCompletedAt"] = (ende.timestamp() * MS) - 1
        assert lesen(roh, jetzt)["fehlende_tage"] == [jetzt.date() - TAG]
        roh["scanState"]["lastScanCompletedAt"] = ende.timestamp() * MS
        assert lesen(roh, jetzt)["fehlende_tage"] == []


# Naechster: test_beispiel05_format_unbekannt (Limits); anderer Orca-Vertrag.
def test_claude_verbrauch_form_unbekannt(lesen):
    basis = quelle()
    kaputt = [None, [], {}, {**basis, "schemaVersion": 6},
              {**basis, "schemaVersion": True}, {**basis, "dailyAggregates": None},
              {**basis, "scanState": None}]
    for feld, wert in (("day", "2026-02-30"), ("day", "20261220"),
                       ("model", None), ("inputTokens", -1), ("outputTokens", True),
                       ("cacheReadTokens", "1"), ("inputTokens", float("nan")),
                       ("cacheWriteTokens", float("inf")), ("cacheWrite1hTokens", 1)):
        roh = deepcopy(basis)
        roh["dailyAggregates"][0][feld] = wert
        kaputt.append(roh)
    for feld in ("day", "model", "inputTokens", "outputTokens", "cacheReadTokens", "cacheWriteTokens"):
        roh = deepcopy(basis)
        del roh["dailyAggregates"][0][feld]
        kaputt.append(roh)
    for wert in (None, True, "1", float("inf")):
        roh = deepcopy(basis)
        roh["scanState"]["lastScanCompletedAt"] = wert
        kaputt.append(roh)
    for roh in kaputt:
        aus = lesen(roh)
        assert not aus["lesbar"]
        assert aus["hinweis"] == "Quelle nicht lesbar: Claude-Verbrauch"
        assert aus["tage"] == {} and aus["heute"] == {}
        assert aus["stand"] is None
    lesen.pfad.write_text("{", encoding="utf-8")
    assert not lesen.modul.lesen(jetzt=JETZT)["lesbar"]
    lesen.pfad.write_bytes(b"\xff")
    assert not lesen.modul.lesen(jetzt=JETZT)["lesbar"]
    lesen.pfad.unlink()  # Eigene, nie versionierte tmp-Fixture.
    assert not lesen.modul.lesen(jetzt=JETZT)["lesbar"]


# Naechster: test_fund_a6fd_4_claude_modell_ohne_preis_summe;
# nur neu liest Modellnamen, Datenschutz und Preisabdeckung aus Orca.
def test_claude_verbrauch_ohne_preis_und_fremde(lesen):
    roh = quelle()
    gestern = JETZT.date() - TAG
    roh["dailyAggregates"].extend([
        zeile(gestern, "claude-opus-5"), zeile(JETZT.date(), "claude-fable-5-1"),
        zeile(gestern, "gpt-6.1-sol"), zeile(gestern, "glm-5.3-flash"),
        zeile(gestern, "claude-null", inputTokens=0),
        zeile(JETZT.date() - TAG * (rk.FENSTER_TAGE + 1), "claude-alt")])
    roh["sessions"] = [{"secret": "PRIVATE-SESSION"}]
    for z in roh["dailyAggregates"]:
        z.update({k: "PRIVATE-NAME" for k in ("projectKey", "projectLabel", "repoId", "worktreeId")})
    roh["scanState"]["lastScanError"] = "PRIVATE-PATH"
    aus = lesen(roh)
    assert aus["lesbar"] and aus["scan_fehler"]
    assert aus["modelle_ohne_preis"] == ["claude-fable-5-1", "claude-opus-5"]
    assert aus["tage"][gestern]["claude-opus-5"]["usd"] is None
    assert aus["heute"]["modelle"]["claude-fable-5-1"]["usd"] is None
    assert aus["fremde_modelle"] == ["glm-5.3-flash", "gpt-6.1-sol"]
    assert all(not m.startswith(("gpt", "glm")) for tag in aus["tage"].values() for m in tag)
    assert "Preis fehlt für claude-opus-5" in aus["pillen"]
    assert "Orca-Scan mit Fehler" in aus["pillen"]
    assert "PRIVATE" not in repr(aus)
