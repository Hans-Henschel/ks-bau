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
# W13 E8a-5: offizielle PREISQUELLE, Abruf laut Auftrag 2026-12-26;
# Reihenfolge: Eingabe, Ausgabe, Lesen, Schreiben 5 min, Schreiben 1 h.
LISTENPREISE_E8A5 = {
    "claude-opus-5": (5.0, 25.0, 0.50, 6.25, 10.0),
    "claude-opus-4-8": (5.0, 25.0, 0.50, 6.25, 10.0),
    "claude-opus-4-7": (5.0, 25.0, 0.50, 6.25, 10.0),
    "claude-opus-4-6": (5.0, 25.0, 0.50, 6.25, 10.0),
    "claude-sonnet-5": (2.0, 10.0, 0.20, 2.5, 4.0),
    "claude-sonnet-4-6": (3.0, 15.0, 0.30, 3.75, 6.0),
    "claude-haiku-4-5-20251001": (1.0, 5.0, 0.10, 1.25, 2.0),
    "claude-fable-5": (10.0, 50.0, 1.0, 12.50, 20.0),
    "claude-fable-5-1": (10.0, 50.0, 0.25, 12.50, 20.0),
    "claude-fable-5-2": (8.0, 40.0, 0.20, 10.0, 16.0),
    "claude-opus-4-5": (5.0, 25.0, 0.50, 6.25, 10.0),
    "claude-haiku-4-5": (1.0, 5.0, 0.10, 1.25, 2.0),
}
UNBELEGT = "claude-fixture-ohne-listenpreis"  # Erfundene Testkennung.
UNBELEGT_HEUTE = "claude-fixture-heute-ohne-listenpreis"  # Eigene Heute-Kennung (E4c).


def test_e8a5_aeltere_claude_modelle_mit_listenpreis(lesen):
    # RED: belegte Modelle liefern None statt USD, das Verhaeltnis sperrt.
    # Naechster: test_beispiel03_claude_tageswerte_cache_dauer; nur MODELLE.
    gestern = JETZT.date() - TAG
    for modell, preise in LISTENPREISE_E8A5.items():
        for feld, preis in zip(("inputTokens", "outputTokens", "cacheReadTokens",
                                "cacheWriteTokens", "cacheWrite1hTokens"), preise):
            roh = quelle()
            token = dict.fromkeys((*lesen.modul.TOKEN_FELDER, "cacheWrite1hTokens"), 0)
            token[feld] = MIO
            if feld == "cacheWrite1hTokens":
                token["cacheWriteTokens"] = MIO
            roh["dailyAggregates"].extend([
                zeile(gestern, modell, **token), zeile(JETZT.date(), modell, **token)])
            aus = lesen(roh)
            assert aus["lesbar"] and aus["modelle_ohne_preis"] == []
            assert aus["tage"][gestern][modell] == {"usd": pytest.approx(preis), "tokens": MIO}
            assert aus["heute"]["modelle"][modell]["usd"] == pytest.approx(preis)
            liste = {"abos": [{"anbieter": "Claude", "bezeichnung": "A", "betrag": 180,
                               "ab": None, "bis": None}],
                     "aufladbar": [], "aufladungen": [], "kurs": None}
            wert = rk.verhaeltnis(liste, "Claude", abgeschlossen(aus), rk.fenster(JETZT.date()),
                                  modelle_ohne_preis=aus["modelle_ohne_preis"])
            assert wert["wert"] is not None


def test_e8a5_unbelegtes_modell_sperrt_weiter(lesen):
    # Naechster: test_claude_verbrauch_ohne_preis_und_fremde; nur hier
    # sperrt eine kleine positive Menge ausdruecklich das echte Verhaeltnis.
    roh = quelle()
    gestern = JETZT.date() - TAG
    roh["dailyAggregates"].extend([
        zeile(gestern, UNBELEGT, inputTokens=1),
        zeile(JETZT.date(), UNBELEGT, inputTokens=1)])
    aus = lesen(roh)
    assert aus["lesbar"] and aus["modelle_ohne_preis"] == [UNBELEGT]
    assert aus["tage"][gestern][UNBELEGT]["usd"] is None
    assert aus["heute"]["modelle_ohne_preis"] == [UNBELEGT]
    assert aus["heute"]["modelle"][UNBELEGT]["usd"] is None
    liste = {"abos": [{"anbieter": "Claude", "bezeichnung": "A", "betrag": 180,
                       "ab": None, "bis": None}],
             "aufladbar": [], "aufladungen": [], "kurs": None}
    wert = rk.verhaeltnis(liste, "Claude", abgeschlossen(aus), rk.fenster(JETZT.date()),
                          modelle_ohne_preis=aus["modelle_ohne_preis"])
    assert wert["wert"] is None
    assert "ohne Preis" in repr(wert)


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


def test_e5e_fremdes_modell_zaehlt_nicht_als_claude(lesen):
    # RED: Fremder Freitext wird anonymisiert und sperrt dann Claude als ohne Preis.
    # Naechster: test_claude_verbrauch_ohne_preis_und_fremde (nur gueltige Kennung).
    roh = quelle()
    tag = JETZT.date() - TAG
    for name in ('anderes modell (test)', 'https://private.invalid/modell',
                 'private@example.invalid'):
        roh['dailyAggregates'].append(zeile(tag, modell=name))
    aus = lesen(roh)
    assert aus['lesbar'] and aus['modelle_ohne_preis'] == []
    assert aus['tage'][tag] == {OPUS: {'usd': 4.0, 'tokens': MIO}}
    assert 'private' not in repr(aus)
    roh['dailyAggregates'].append(zeile(tag, modell='claude-private@example.invalid'))
    aus = lesen(roh)
    assert aus['modelle_ohne_preis'] == [lesen.modul.nv.UNBEKANNT]
    assert 'private' not in repr(aus)


def test_e5b_a_claude_modellname_keine_adresse(lesen):
    # Fehler: URL/E-Mail aus Modellfeld gelangt in Ausgabe und Preis-Hinweise.
    # Naechster: test_claude_verbrauch_ohne_preis_und_fremde (keine Adressen).
    for name in ('https://private.invalid/modell', 'private@example.invalid',
                 'claude-https://private.invalid', 'claude-private@example.invalid'):
        roh = quelle()
        roh['dailyAggregates'].append(zeile(JETZT.date() - TAG, modell=name))
        aus = lesen(roh)
        assert aus['lesbar']
        assert 'private' not in repr(aus)
        gestern = aus['tage'][JETZT.date() - TAG]
        # W13 E5e: nur der Original-Claude-Name darf eine Preisluecke erzeugen;
        # fremde Adressen bleiben fremd, Datenschutz gilt fuer beide Zweige.
        ist_claude = name.startswith('claude-')
        assert sum(w['tokens'] for w in gestern.values()) == (2 if ist_claude else 1) * MIO
        assert any(w['usd'] is None for w in gestern.values()) is ist_claude


@pytest.fixture
def lesen(tmp_path, monkeypatch):
    # Import erst im Test: alle sieben neuen Tests laufen auch vor dem Bau an.
    cv = importlib.import_module("cockpit_claude_verbrauch")
    leser = cv.lesen  # E4d: echter Dateileser auch neben der Quellen-Attrappe.
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage"))
    pfad = tmp_path / "orca-claude-usage.json"
    monkeypatch.setattr(cv, "VERBRAUCH_PFAD", pfad)

    def lauf(roh, jetzt=JETZT):
        pfad.write_text(json.dumps(roh), encoding="utf-8")
        vorher = pfad.read_bytes()
        aus = leser(jetzt=jetzt)
        assert pfad.read_bytes() == vorher
        return aus

    lauf.pfad = pfad
    lauf.modul = cv
    return lauf


def test_w16_tag_ohne_nutzung_null(lesen):
    # Nachbar: Beispiel09; neu: Null nur innerhalb belegter Reihe ohne Scanfehler.
    roh = quelle()
    fehlt = JETZT.date() - 3 * TAG
    roh['dailyAggregates'] = [z for z in roh['dailyAggregates'] if z['day'] != fehlt.isoformat()]
    aus = lesen(roh)
    assert aus['tage'][fehlt] == {} and fehlt not in aus['fehlende_tage']
    assert abgeschlossen(aus)[fehlt] == 0
    roh['scanState']['lastScanError'] = 'Scan fehlgeschlagen'
    aus = lesen(roh)
    assert fehlt in aus['fehlende_tage'] and fehlt not in aus['tage']
    roh['scanState']['lastScanError'] = None
    roh['dailyAggregates'] = [zeile(JETZT.date() - TAG)]
    aus = lesen(roh)
    assert fehlt in aus['fehlende_tage']
    roh['dailyAggregates'] = []
    assert len(lesen(roh)['fehlende_tage']) == rk.FENSTER_TAGE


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
    # Hans' Entscheid 29.12., #5171 Kommentar 8202593692: fehlerfrei gezaehlt = Nulltag.
    assert aus["fehlende_tage"] == []
    assert aus['tage'][fehlt] == {}
    preise = {"abos": [{"anbieter": "Claude", "bezeichnung": "A", "betrag": 180,
                        "ab": None, "bis": None}], "aufladbar": [], "aufladungen": [], "kurs": None}
    wert = rk.verhaeltnis(preise, "Claude", abgeschlossen(aus), rk.fenster(JETZT.date()),
                          fehlende_orca_tage=aus["fehlende_tage"])
    assert wert["wert"] is not None
    assert wert['gegenwert_eur'] == pytest.approx(sum(abgeschlossen(aus).values()) / rk.KURS_USD_JE_EUR)
    for jetzt in (JETZT, datetime(2026, 3, 30, 12, tzinfo=ZONE),
                  datetime(2026, 10, 26, 12, tzinfo=ZONE)):
        ende = datetime.combine(jetzt.date(), time.min, ZONE)
        roh = quelle(jetzt)
        roh["scanState"]["lastScanCompletedAt"] = (ende.timestamp() * MS) - 1
        # W13 E4c: altes Scan-Ende verschiebt das ganze 30-Tage-Fenster.
        assert lesen(roh, jetzt)["fehlende_tage"] == [jetzt.date() - 31 * TAG]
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
        # W13 E8a-5: Opus 5 und Fable 5.1 haben belegte Preise;
        # zwei erfundene Kennungen erhalten die Sperr- und Heute-Grenze (E4c).
        zeile(gestern, UNBELEGT), zeile(JETZT.date(), UNBELEGT_HEUTE),
        zeile(gestern, "gpt-6.1-sol"), zeile(gestern, "glm-5.3-flash"),
        zeile(gestern, "claude-null", inputTokens=0),
        zeile(JETZT.date() - TAG * (rk.FENSTER_TAGE + 1), "claude-alt")])
    roh["sessions"] = [{"secret": "PRIVATE-SESSION"}]
    for z in roh["dailyAggregates"]:
        z.update({k: "PRIVATE-NAME" for k in ("projectKey", "projectLabel", "repoId", "worktreeId")})
    roh["scanState"]["lastScanError"] = "PRIVATE-PATH"
    aus = lesen(roh)
    assert aus["lesbar"] and aus["scan_fehler"]
    # W13 E4c: heutige unbekannte Modelle sperren nicht das abgeschlossene Fenster.
    assert aus["modelle_ohne_preis"] == [UNBELEGT]
    assert aus["tage"][gestern][UNBELEGT]["usd"] is None
    assert aus["heute"]["modelle"][UNBELEGT_HEUTE]["usd"] is None
    assert aus["heute"]["modelle_ohne_preis"] == [UNBELEGT_HEUTE]
    assert aus["fremde_modelle"] == ["glm-5.3-flash", "gpt-6.1-sol"]
    assert all(not m.startswith(("gpt", "glm")) for tag in aus["tage"].values() for m in tag)
    assert "Preis fehlt für " + UNBELEGT in aus["pillen"]
    assert "Orca-Scan mit Fehler" in aus["pillen"]
    assert "PRIVATE" not in repr(aus)
