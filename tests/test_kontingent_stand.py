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
    return dict(lesbar=True, hinweis="", konten=[], anbieter=list(zeilen), kurze_fenster=[])


@pytest.mark.parametrize('konto,anbieter,model', [
    ('openai', 'ChatGPT/Codex', 'openai/test'),
    ('opencode-go', 'opencode-go', 'opencode-go/test'),
    ('agy', 'Agy (Gemini)', 'agy/gemini-test')])
@pytest.mark.parametrize('lang_voll', [False, True])
@pytest.mark.parametrize('kurzer_reset', [3, 72])
def test_e5_volles_kurzes_fenster_macht_leer(konto, anbieter, model, lang_voll, kurzer_reset):
    lang = zeile(100 if lang_voll else 20, 1, 48, anbieter)
    kurz = zeile(100, 1, kurzer_reset, anbieter, '5 Stunden')
    daten = stand(lang)
    daten['kurze_fenster'] = [kurz]
    wert = ks.bewerte(daten, 'pi', model, konto, jetzt=JETZT)
    assert wert['status'] == 'leer'
    assert wert['bis'] == (lang if lang_voll and kurzer_reset < 48 else kurz)['reset']
    assert wert['kurz'] == [kurz] and wert['fenster'] == [lang]
    if konto == 'agy':
        assert ks.bewerte(daten, 'agy', 'agy/claude-test', konto,
                          jetzt=JETZT)['status'] == 'ungewiss'
    kurz['reset'] = None
    if not lang_voll:
        wert = ks.bewerte(daten, 'pi', model, konto, jetzt=JETZT)
        assert wert['status'] == 'ungewiss' and wert['hinten']
        kurz.update(stand=(JETZT - timedelta(hours=25)).isoformat(),
                    reset=(JETZT + timedelta(hours=3)).isoformat())
        wert = ks.bewerte(daten, 'pi', model, konto, jetzt=JETZT)
        # V7: alter voller Stand sperrt im selben Resetfenster weiter.
        assert wert['status'] == 'leer' and not wert['hinten']
        assert wert['bis'] == kurz['reset']


@pytest.mark.parametrize('prozent,alter,reset,kurz_unbekannt', [
    (None, 1, 3, True), (100, 1, 0, True), (20, 1, None, True),
    (20, 25, 3, False), (20, 1, 3, False)])
@pytest.mark.parametrize('lang_prozent', [20, None, 100])
def test_e5_unbekanntes_kurzes_fenster_aendert_status_nicht(
        monkeypatch, capsys, prozent, alter, reset, kurz_unbekannt, lang_prozent):
    daten = stand(zeile(lang_prozent, 1))
    vorher = ks.bewerte(daten, 'pi', 'openai/test', 'openai', jetzt=JETZT)
    kurz = zeile(prozent, alter, reset, fenster='5 Stunden')
    daten['kurze_fenster'] = [kurz]
    wert = ks.bewerte(daten, 'pi', 'openai/test', 'openai', jetzt=JETZT)
    for feld in ('status', 'hinten', 'bis'):
        assert wert[feld] == vorher[feld]
    assert wert['kurz'] == [kurz]
    monkeypatch.setattr(ks, 'lesen', lambda **kw: daten)
    assert ks.lies(jetzt=JETZT) == daten
    kandidaten = [dict(cli='pi', model='openai/test'), dict(cli='claude', model='sonnet')]
    assert ks.main(['--json'], jetzt=JETZT, kandidaten=kandidaten) == 0
    bericht = json.loads(capsys.readouterr().out)
    assert 'hinweis' not in bericht  # Kein pauschaler Vermerk mehr.
    assert bericht['konten'][0]['kurz'] == [kurz]
    # V7: Hinweis folgt verwertbarer Messung, nicht bloss vorhandener Zahl;
    # Reset erreicht/fehlend bleibt unbekannt. Alle Status-Assertions bleiben.
    assert bericht['konten'][0]['hinweis'] == (ks.FENSTER_HINWEIS if kurz_unbekannt else '')
    assert bericht['konten'][1]['hinweis'] == ks.FENSTER_HINWEIS
    assert ks.main([], jetzt=JETZT, kandidaten=kandidaten) == 0
    text = capsys.readouterr().out
    assert '5 Stunden: Prozent' in text
    assert 'claude:anthropic: ungewiss' in text
    assert ks.FENSTER_HINWEIS in text
    # Pflichtfeld und gleiche Zeilenpruefung, nicht still leer weiterreichen.
    for kaputt in (None, [{}], [dict(kurz, prozent=True)], [dict(kurz, stand='ohne-zone')]):
        daten['kurze_fenster'] = kaputt
        aus = ks.lies(jetzt=JETZT)
        assert not aus['lesbar'] and aus['kurze_fenster'] == []
    del daten['kurze_fenster']
    assert not ks.lies(jetzt=JETZT)['lesbar']


@pytest.fixture(autouse=True)
def leser_ersetzt(monkeypatch):
    monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
    def verboten(**kwargs):
        pytest.fail("Leser nicht ersetzt: Orca ist im Test verboten")
    monkeypatch.setattr(ks, "lesen", verboten)


@pytest.mark.parametrize("prozent,alter,reset,status,hinten", [
    (99.9, 23, 48, "ok", False), (100, 23, 48, "leer", False),
    # V7: der Reset begrenzt die Wirkung, nicht das Messalter von 24 h.
    (100, 24, 48, "leer", False), (100, 25, 48, "leer", False),
    (100, None, 48, "ungewiss", True), (100, 23, None, "ungewiss", True),
    (99.9, 25, 48, "ok", False), (99.9, 23, None, "ungewiss", False),
    (100, -1, 48, "ungewiss", True), (99.9, -1, 48, "ungewiss", False),
    (99.9, None, 48, "ungewiss", False),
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
    # V7: auch das alte volle Fenster bleibt bis zu seinem Reset leer.
    alt = bewerte(z(100, 48, fenster, 25), z(20, 72, anderes))
    assert alt["status"] == "leer" and not alt["hinten"]
    assert alt["bis"] == (JETZT + timedelta(hours=48)).isoformat()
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


@pytest.mark.parametrize('konto,anbieter,model', [
    ('openai', 'ChatGPT/Codex', 'openai/test'),
    ('opencode-go', 'opencode-go', 'opencode-go/test'),
    ('agy', 'Agy (Gemini)', 'agy/gemini-test')])
@pytest.mark.parametrize('reset', [3, None])
@pytest.mark.parametrize('lang', ['keine', 'unbekannt', 'monat', 'bekannt'])
def test_e5_liste_ohne_zahl_nur_nach_langen_fenstern(
        monkeypatch, capsys, konto, anbieter, model, reset, lang):
    kandidaten = [dict(cli='pi', model=model)]
    daten = stand() if lang == 'keine' else stand(zeile(
        20 if lang == 'bekannt' else None, 1, 48, anbieter,
        'Monat' if lang == 'monat' else 'Woche'))
    vorher = ks.konten_ohne_zahl(daten, kandidaten, jetzt=JETZT)
    assert bool(vorher) is (lang != 'bekannt')
    daten['kurze_fenster'] = [zeile(100, 1, reset, anbieter, '5 Stunden')]
    aufrufe = []
    def lesen(**kw):
        aufrufe.append(kw)
        return daten
    monkeypatch.setattr(ks, 'lesen', lesen)
    assert ks.main(['--json'], jetzt=JETZT, kandidaten=kandidaten) == 0
    bericht = json.loads(capsys.readouterr().out)
    assert bericht['konten_ohne_zahl'] == vorher
    wert = bericht['konten'][0]
    assert wert['status'] == ('leer' if reset else 'ungewiss')
    assert wert['hinten'] is (reset is None)
    assert wert['kurz'] == daten['kurze_fenster']
    assert len(aufrufe) == 1
    assert ks.konten_ohne_zahl(daten, kandidaten, jetzt=JETZT) == vorher
    assert len(aufrufe) == 1


def test_commandcode_volles_monatsguthaben_ist_leer_bis_verlaengerung(monkeypatch, capsys):
    daten = stand(zeile(100, 0, 48, 'Command Code', 'Monat'))
    wert = ks.bewerte(daten, 'pi', 'commandcode/test', 'commandcode', jetzt=JETZT)
    assert wert['status'] == 'leer'
    assert wert['bis'] == daten['anbieter'][0]['reset']
    assert wert['quelle'] == 'pi /commandcode-quota'
    import cockpit_orca_limits
    import threading
    # Rendezvous statt sleep: beide Leser muessen wirklich nebeneinander laufen.
    bereit = threading.Barrier(2)
    def orca(**kw):
        bereit.wait(timeout=5)  # Testgrenze fuer defekte/sequentielle Ausfuehrung.
        return stand(zeile(20, 0), zeile(None, 0, None, 'Command Code', ''))
    def commandcode(**kw):
        bereit.wait(timeout=5)
        return dict(anbieter=daten['anbieter'], kurze_fenster=[], hinweis='')
    monkeypatch.setattr(ks, 'lesen', None)
    monkeypatch.setattr(cockpit_orca_limits, 'lesen', orca)
    monkeypatch.setattr(ks, 'commandcode_lesen', commandcode)
    aus = ks.lies(jetzt=JETZT)
    assert [z for z in aus['anbieter'] if z['anbieter'] == 'Command Code'] == daten['anbieter']
    assert [z for z in aus['anbieter'] if z['anbieter'] != 'Command Code'] == [zeile(20, 0)]
    assert ks.bewerte(aus, 'pi', 'commandcode/test', 'commandcode', jetzt=JETZT)['status'] == 'leer'
    monkeypatch.setattr(ks, 'lesen', lambda **kw: aus)
    assert ks.main([], jetzt=JETZT, kandidaten=[dict(cli='pi', model='commandcode/test')]) == 0
    text = capsys.readouterr().out
    assert 'Monat: Prozent 100;' in text and 'Quelle pi /commandcode-quota' in text
    assert 'Orca' not in text
    # Die Gesamt-Naht oben ersetzt auch den produktiven pi-Leser.


def test_commandcode_ausfall_laesst_andere_konten_stehen(monkeypatch, capsys):
    import cockpit_orca_limits
    daten = stand(zeile(20, 0), zeile(None, 0, None, 'Command Code', ''))
    monkeypatch.setattr(ks, 'lesen', None)
    monkeypatch.setattr(cockpit_orca_limits, 'lesen', lambda **kw: daten)
    def kaputt(**kw):
        raise OSError('KONTONAME ZUGANGSWERT')
    monkeypatch.setattr(ks, 'commandcode_lesen', kaputt, raising=False)
    aus = ks.lies(jetzt=JETZT)
    assert aus['lesbar'] and aus['anbieter'][0] == daten['anbieter'][0]
    wert = ks.bewerte(aus, 'pi', 'commandcode/test', 'commandcode', jetzt=JETZT)
    assert wert['status'] == 'ungewiss' and wert['stand'] == JETZT.isoformat()
    assert wert['quelle'] == 'pi /commandcode-quota'
    text = capsys.readouterr().err
    assert text.startswith('[kontingent] HINWEIS:')
    assert 'KONTONAME' not in text and 'ZUGANGSWERT' not in text


def test_commandcode_importfehler_laesst_andere_konten_stehen(monkeypatch, capsys):
    import builtins
    import cockpit_orca_limits
    daten = stand(zeile(20, 0), zeile(None, 0, None, 'Command Code', ''))
    original = builtins.__import__
    def importieren(name, *args, **kw):
        if name == 'commandcode_kontingent':
            raise ImportError('KONTONAME ZUGANGSWERT')
        return original(name, *args, **kw)
    monkeypatch.setattr(ks, 'lesen', None)
    monkeypatch.setattr(ks, 'commandcode_lesen', None)
    monkeypatch.setattr(cockpit_orca_limits, 'lesen', lambda **kw: daten)
    monkeypatch.setattr(builtins, '__import__', importieren)
    aus = ks.lies(jetzt=JETZT)
    assert aus['lesbar']
    assert zeile(20, 0) in aus['anbieter']
    assert ks.bewerte(aus, 'pi', 'openai/test', 'openai', jetzt=JETZT)['status'] == 'ok'
    wert = ks.bewerte(aus, 'pi', 'commandcode/test', 'commandcode', jetzt=JETZT)
    assert wert['status'] == 'ungewiss' and wert['stand'] == JETZT.isoformat()
    text = capsys.readouterr().err
    assert text.startswith('[kontingent] HINWEIS:')
    assert 'KONTONAME' not in text and 'ZUGANGSWERT' not in text


def test_schalter_aus_ruft_leser_nie(monkeypatch, capsys):
    monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
    monkeypatch.setattr(ks, 'lesen', None)
    def verboten(**kw):
        pytest.fail('Command Code darf bei aus nicht starten')
    monkeypatch.setattr(ks, 'commandcode_lesen', verboten)
    daten = ks.lies(jetzt=JETZT)
    assert ks.bewerte(daten, "pi", "openai/test", "openai", jetzt=JETZT)["status"] == "fehler"
    assert "aus" in daten["hinweis"]
    assert capsys.readouterr().err.startswith("[kontingent] HINWEIS:")
