"""E1: Bewertung echter Leser-Projektionen, ohne Orca oder Anmeldedaten."""
from datetime import datetime, timedelta
import json
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

with pytest.MonkeyPatch.context() as _importe:
    _importe.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import kontingent_stand as ks

JETZT = datetime(2026, 12, 28, 12, tzinfo=ZoneInfo("Europe/Berlin"))


def zeile(prozent=100, alter=23, reset=48, anbieter="ChatGPT/Codex", fenster="Woche"):
    return dict(anbieter=anbieter, fenster=fenster, prozent=prozent,
                stand=None if alter is None else (JETZT - timedelta(hours=alter)).isoformat(),
                reset=None if reset is None else (JETZT + timedelta(hours=reset)).isoformat())


def stand(*zeilen):
    return dict(lesbar=True, hinweis="", konten=[], anbieter=list(zeilen))


@pytest.fixture(autouse=True)
def leser_ersetzt(monkeypatch):
    monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
    def verboten(**kwargs):
        pytest.fail("Leser nicht ersetzt: Orca ist im Test verboten")
    monkeypatch.setattr(ks, "lesen", verboten)


@pytest.mark.parametrize("prozent,alter,reset,status,hinten", [
    (99.9, 23, 48, "ok", False), (100, 23, 48, "leer", False),
    (100, 24, 48, "leer", False), (100, 25, 48, "ungewiss", True),
    (100, None, 48, "ungewiss", True), (100, 23, None, "ungewiss", True),
    (99.9, 25, 48, "ungewiss", False), (99.9, 23, None, "ungewiss", False),
    (None, 23, 48, "ungewiss", False), (100, 23, -1, "ungewiss", False),
    (99.9, 23, 0, "ungewiss", False),
])
def test_statusregeln_je_fenster(prozent, alter, reset, status, hinten):
    wert = ks.bewerte(stand(zeile(prozent, alter, reset)), "pi", "openai/test", "openai", jetzt=JETZT)
    assert wert["status"] == status
    assert wert["hinten"] is hinten
    assert wert["bis"] == ((JETZT + timedelta(hours=reset)).isoformat() if status == "leer" else None)


@pytest.mark.parametrize("fenster", ["Woche", "Monat"])
def test_schlechtestes_fenster_entscheidet(fenster):
    def z(p, r, name, alter=23):
        return zeile(p, alter, r, "opencode-go", name)
    def bewerte(*zs):
        return ks.bewerte(stand(*zs), "pi", "opencode-go/test", "opencode-go", jetzt=JETZT)
    anderes = "Monat" if fenster == "Woche" else "Woche"
    wert = bewerte(z(100, 48, fenster), z(20, 72, anderes))
    assert wert["status"] == "leer"
    assert wert["bis"] == (JETZT + timedelta(hours=48)).isoformat()
    wert = bewerte(z(100, 48, fenster), z(100, 72, anderes))
    assert wert["bis"] == (JETZT + timedelta(hours=72)).isoformat()
    assert bewerte(z(100, 48, fenster, 25), z(20, 72, anderes))["hinten"] is True
    assert bewerte(z(None, 48, fenster), z(20, 72, anderes))["status"] == "ungewiss"


@pytest.mark.parametrize("problem", [
    subprocess.TimeoutExpired("ersatz", 60), OSError("private Rohdaten"),
    subprocess.CalledProcessError(1, "ersatz", stderr="private Rohdaten"),
    "Verlauf", "Kommando",
])
def test_leser_ausfall_ist_fehler(monkeypatch, capsys, problem):
    aufrufe = []
    def lesen(**kwargs):
        aufrufe.append(kwargs)
        if isinstance(problem, Exception):
            raise problem
        return dict(lesbar=False, hinweis="Quelle nicht lesbar: " + problem, konten=[], anbieter=[])
    monkeypatch.setattr(ks, "lesen", lesen)
    wert = ks.bewerte(ks.lies(jetzt=JETZT), "pi", "openai/test", "openai", jetzt=JETZT)
    assert len(aufrufe) == 1
    assert wert["status"] == "fehler" and wert["grund"]
    meldung = capsys.readouterr().err
    assert meldung.startswith("[kontingent] HINWEIS:")
    assert "AUSFALL" not in meldung and "FEHLER" not in meldung
    assert "private Rohdaten" not in meldung


def test_ungewiss_nie_frei_mit_stand_und_quelle(monkeypatch, capsys):
    daten = stand(zeile(None))
    daten["konten"] = [dict(konto="Konto", prozent=100, stand=zeile()["stand"], reset=zeile()["reset"])]
    monkeypatch.setattr(ks, "lesen", lambda **kw: daten)
    kandidaten = [dict(cli="pi", model="openai/test"), dict(cli="claude", model="sonnet"),
                  dict(cli="pi", model="commandcode/test"), dict(cli="agy", model="agy/claude-test")]
    assert ks.main(["--json"], jetzt=JETZT, kandidaten=kandidaten) == 0
    ausgabe = capsys.readouterr().out
    bericht = json.loads(ausgabe)
    assert all(k["status"] == "ungewiss" and k["quelle"] and "stand" in k for k in bericht["konten"])
    assert bericht["konten"][0]["stand"] == zeile()["stand"]
    assert "frei" not in ausgabe
    assert "5-Stunden-Fenster unbekannt" in ausgabe
    assert ks.main([], jetzt=JETZT, kandidaten=kandidaten) == 0
    text = capsys.readouterr().out
    assert "ungewiss" in text and "Stand" in text and "Quelle" in text


def test_liste_ohne_zahl(monkeypatch):
    kandidaten = [dict(cli="pi", model="openai/test"), dict(cli="pi", model="commandcode/test"),
                  dict(cli="claude", model="sonnet"), dict(cli="agy", model="agy/gemini-test"),
                  dict(cli="agy", model="agy/claude-test"), dict(cli="pi", model="opencode/test")]
    monkeypatch.setattr(ks.model_registry, "alle_kandidaten", lambda **kw: kandidaten[:-1])
    monkeypatch.setattr(ks.model_registry, "zen_reserve_kandidaten", lambda **kw: kandidaten[-1:])
    daten = stand(zeile(20), zeile(20, anbieter="Agy (Gemini)"))
    liste = ks.konten_ohne_zahl(daten, jetzt=JETZT)
    assert {k["konto"] for k in liste} == {"commandcode", "claude:anthropic", "agy", "opencode"}
    assert all(k["grund"] for k in liste)
    assert ks.konten_ohne_zahl(daten, kandidaten=[], jetzt=JETZT) == []


def test_schalter_aus_ruft_leser_nie(monkeypatch, capsys):
    monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
    daten = ks.lies(jetzt=JETZT)
    assert ks.bewerte(daten, "pi", "openai/test", "openai", jetzt=JETZT)["status"] == "fehler"
    assert "aus" in daten["hinweis"]
    assert capsys.readouterr().err.startswith("[kontingent] HINWEIS:")
