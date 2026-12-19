"""B4/K6: echte Freigabe-Kette fuer jeden Pruefer-Modellwechsel, ohne Registry."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eskalation as es  # noqa: E402
import gegencheck as gc  # noqa: E402
import pruefer_rotation as pr  # noqa: E402

S = es.Situation
ECHTE_KANDIDATEN_PRUEFER = gc.kandidaten_pruefer
OHNE = {"cli": "opencode", "model": "openai/aa-ohne"}
ALT = {"cli": "opencode", "model": "openai/bb-alt"}
FREI = {"cli": "opencode", "model": "openai/cc-frei"}
GEGEN = {"cli": "opencode", "model": "deepseek/aa-gegen"}
RESERVE = {"cli": "opencode", "model": "zai-coding-plan/dd-reserve"}


def _welt(monkeypatch, pool, karte, reserve=()):
    aufrufe = []
    # Token-/Familienvertrag mit Kunstkarten: nur den Beleg-Dateizugang ersetzen.
    # #3299 faehrt diesen zusaetzlich echt mit Fixture-Dateien.
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))
    monkeypatch.setattr(pr, "lies_sperren", lambda pfad=None: {})
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: list(pool) + list(reserve))

    def kandidaten(native, **kw):
        # Keine Rotation-Ziehung, kein zuletzt/pfad aus der Entscheidung.
        assert "rotation_pfad" not in kw and "zuletzt" not in kw
        aufrufe.append("reserve" if "kandidaten_fn" in kw else "normal")
        fn = kw.pop("kandidaten_fn", lambda: list(pool))
        return ECHTE_KANDIDATEN_PRUEFER(native, kandidaten_fn=fn,
            karte_fn=lambda: karte, sortier_fn=lambda liste: list(liste), **kw)

    monkeypatch.setattr(gc, "kandidaten_pruefer", kandidaten)
    return aufrufe


def _karte(*frei):
    return {(k["cli"], k["model"]): {"freigabe": {"pruefung"}} for k in frei}


def _fall(situation):
    if situation is S.PRUEF_NO_GO_UNBELEGT:
        state, rep = _fall(S.PRUEF_INFRA_SONST)
        rep["exit_code"] = 2
        rep["findings"][0].update(adapter_exit=0, returncode=0, verdict="NO-GO")
        return state, rep
    adapter_exit, stderr, returncode = {
        S.PRUEF_UNPARSBAR: (0, "", 1), S.PRUEF_INFRA_TIMEOUT: (4, "", 1),
        S.PRUEF_INFRA_SONST: (1, "", None), S.PRUEF_INFRA_SERVER: (1, "UnknownError", 1),
        S.PRUEF_LEERLAUF: (0, "", 1), S.PRUEF_INFRA_TRANSIENT: (1, "connection reset", 1),
        S.PRUEF_ANTWORT_ZU_LANG: (1, "", 1),
    }[situation]
    rep = {"exit_code": 4 if situation is S.PRUEF_UNPARSBAR else 1, "findings": [
        dict(ALT, adapter_exit=adapter_exit, returncode=returncode, verdict=None,
             stderr_tail=stderr, raw_output=""),
        dict(GEGEN, adapter_exit=0, returncode=0, verdict="GO", stderr_tail="", raw_output="GO"),
    ]}
    if situation is S.PRUEF_ANTWORT_ZU_LANG:
        rep["findings"][0]["abbruch_grund"] = "pi_antwort_zu_lang"
    state = dict(native="claude", build_returncode=0, test_returncode=0, stufe=2,
                 fingerprint_historie=[], versuche_infra=0, versuche_inhalt=0)
    return state, rep


PRUEFER_WECHSEL = [sit for sit, reihe in es.REAKTIONEN.items()
                  if any(r.achse == "modell" and r.slot == "pruefer" for r in reihe)]


@pytest.mark.parametrize("situation", PRUEFER_WECHSEL)
def test_k6_jeder_prueferwechsel_nur_mit_pruef_freigabe(monkeypatch, situation):
    # Ohne Freigabe vorn, Gegenslot-Familie vorn, altes Modell ebenfalls vorn.
    pool = [OHNE, GEGEN, ALT, FREI]
    karte = _karte(GEGEN, ALT, FREI)
    karte[(OHNE["cli"], OHNE["model"])] = {"freigabe": {"bau", "recon"}}
    aufrufe = _welt(monkeypatch, pool, karte)
    state, rep = _fall(situation)
    ent = es.entscheide(state, rep, jetzt=1)
    assert ent.situation is situation and not ent.abbruch
    assert ent.pruefer_override == [(0, FREI["cli"], FREI["model"])]
    assert aufrufe == ["normal"]
    assert ent.wechsel_vermerk["ersetzt"] == ALT
    assert ent.wechsel_vermerk["ersatz"] == FREI


@pytest.mark.parametrize("reserve_frei", [False, True])
def test_reserve_durch_denselben_freigabe_filter(monkeypatch, reserve_frei, capsys):
    karte = _karte(ALT)
    if reserve_frei:
        karte.update(_karte(RESERVE))
    aufrufe = _welt(monkeypatch, [ALT], karte, [RESERVE])
    state, rep = _fall(S.PRUEF_INFRA_SONST)
    ent = es.entscheide(state, rep, jetzt=1)
    assert aufrufe == ["normal", "reserve"]
    if reserve_frei:
        assert ent.pruefer_override == [(0, RESERVE["cli"], RESERVE["model"])]
        assert "Zen-Notfall-Reserve" in capsys.readouterr().err
    else:
        assert ent.abbruch and not ent.pruefer_override
        assert "Wiederholung" in ent.grund


def test_fehlendes_native_abbruch_ohne_wahl(monkeypatch):
    def verboten(*a, **kw):
        pytest.fail("ohne Native keine Auswahl")
    monkeypatch.setattr(gc, "kandidaten_pruefer", verboten)
    state, rep = _fall(S.PRUEF_INFRA_SONST)
    del state["native"]
    ent = es.entscheide(state, rep, jetzt=1)
    assert ent.abbruch and not ent.pruefer_override
    assert "state['native'] fehlt" in ent.grund


@pytest.mark.parametrize("reserve", [False, True])
def test_valueerror_ist_benannter_abbruch_ohne_rueckgriff(monkeypatch, reserve):
    aufrufe = []

    def kaputt(native, **kw):
        aufrufe.append(native)
        if reserve and len(aufrufe) == 1:
            return []
        raise ValueError("Modellkarte nicht lesbar: Test-Beleg")

    monkeypatch.setattr(gc, "kandidaten_pruefer", kaputt)
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: pytest.fail("kein Rueckgriff"))
    state, rep = _fall(S.PRUEF_INFRA_SONST)
    ent = es.entscheide(state, rep, jetzt=1)
    assert ent.abbruch and not ent.pruefer_override
    assert "Modellkarte nicht lesbar: Test-Beleg" in ent.grund
    assert len(aufrufe) == (2 if reserve else 1)


def test_unbekannter_native_fail_closed(monkeypatch):
    _welt(monkeypatch, [FREI], _karte(FREI))
    state, rep = _fall(S.PRUEF_INFRA_SONST)
    state["native"] = "phantasie-native"
    ent = es.entscheide(state, rep, jetzt=1)
    assert ent.abbruch and "Native-Schluessel" in ent.grund


def test_ersatz_pruefer_vermerk_traegt_keinen_warntext_der_alten_wertung(monkeypatch):
    """Der Warntext aus der alten Wertung (`WARNUNG mitgefuehrt`) entfaellt mit
    W-LANGFUSE-WERTUNG-ABBAU-1 E1; der Wechsel selbst bleibt (vorher:
    `test_warnung_aus_der_bisherigen_meta_quelle_bleibt`)."""
    _welt(monkeypatch, [FREI], _karte(FREI))
    state, rep = _fall(S.PRUEF_INFRA_SONST)
    ent = es.entscheide(state, rep, jetzt=1)
    assert ent.pruefer_override and not ent.abbruch, ent.grund
    assert "WARNUNG mitgefuehrt" not in ent.grund


@pytest.mark.parametrize("native,native_key", [
    ("opencode:glm-5.2", "opencode:glm"),
    ("opencode:gpt-6.1-sol", "opencode:gpt"),
    ("opencode:deepseek-flash", "opencode:deepseek"),
    ("agy:gemini-3.6-flash-low", "agy:gemini"),
    ("claude", "claude"),
])
@pytest.mark.parametrize("reserve", [False, True])
def test_alias_native_kanonisch_mit_prueffreigabe(monkeypatch, native, native_key, reserve):
    ersatz = RESERVE if reserve else FREI
    karte = _karte(ALT, ersatz)
    karte[(OHNE["cli"], OHNE["model"])] = {"freigabe": {"bau"}}
    pool = [OHNE, ALT] if reserve else [OHNE, ALT, FREI]
    aufrufe = _welt(monkeypatch, pool, karte, [RESERVE] if reserve else [])
    echte_naht = gc.kandidaten_pruefer
    native_aufrufe = []

    def naht(key, **kw):
        native_aufrufe.append(key)
        assert key == native_key
        return echte_naht(key, **kw)

    monkeypatch.setattr(gc, "kandidaten_pruefer", naht)
    state, rep = _fall(S.PRUEF_INFRA_SONST)
    state["native"] = native
    ent = es.entscheide(state, rep, jetzt=1)
    assert not ent.abbruch
    assert ent.pruefer_override == [(0, ersatz["cli"], ersatz["model"])]
    assert "pruefung" in karte[(ersatz["cli"], ersatz["model"])]["freigabe"]
    assert aufrufe == (["normal", "reserve"] if reserve else ["normal"])
    assert native_aufrufe == [native_key] * (2 if reserve else 1)


@pytest.mark.parametrize("native", ["opencode:kimi-for-coding/k3", "", "   ", None, 42, [], {}])
def test_ungueltiger_native_abbruch_mit_rohwert_ohne_wahl(monkeypatch, native):
    def verboten(*a, **kw):
        pytest.fail("ungueltiger Native darf keine Kandidaten ziehen")

    monkeypatch.setattr(gc, "kandidaten_pruefer", verboten)
    monkeypatch.setattr(es, "kandidaten", verboten)
    state, rep = _fall(S.PRUEF_INFRA_SONST)
    state["native"] = native
    ent = es.entscheide(state, rep, jetzt=1)
    assert ent.abbruch and not ent.pruefer_override
    assert repr(native) in ent.grund
    assert "Pruefer-Wahl abgebrochen" in ent.grund


# --- SYS-FREMD-REPARATUR-01 W1 E5: der Pruefer-Wechsel kennt den Bauer ------

def test_pruef_pool_exkludiert_das_baumodell_des_graphen(monkeypatch):
    """Der Wechsel reicht das Modell aus `state` durch (`build_model` bzw.
    `bau_modell_override`); Kandidaten mit dem Basismodell des Bauers fallen
    aus der Pool-Wahl — sonst liefe der Wechsel in die Paar-Sperre
    (Plan-D-Tabelle `W1, Eskalation`). Beobachtbar am ZWEIT-Zugang: derselbe
    Abrufname wie der korrigierte, andere CLI — `_brauchbar` entfernt nur das
    genau ausgefallene Paar, der Basis-Ausschluss beide."""
    zweit = {"cli": "pi", "model": "openai/bb-alt"}
    karte = _karte(ALT, zweit, FREI)
    karte[(ALT["cli"], ALT["model"])]["basismodell"] = "Basis-Alt"
    karte[(zweit["cli"], zweit["model"])]["basismodell"] = "Basis-Alt"
    karte[(FREI["cli"], FREI["model"])]["basismodell"] = "Basis-Frei"
    aufrufe = _welt(monkeypatch, [zweit, FREI, ALT], karte)
    state, rep = _fall(S.PRUEF_INFRA_SONST)
    state["build_model"] = ALT["model"]
    ent = es.entscheide(state, rep, jetzt=1)
    assert ent.situation is S.PRUEF_INFRA_SONST and not ent.abbruch, ent.grund
    assert ent.pruefer_override == [(0, FREI["cli"], FREI["model"])]
    assert aufrufe == ["normal"]


def test_pruef_pool_ohne_bauer_unveraendert(monkeypatch):
    karte = _karte(ALT, FREI)
    karte[(ALT["cli"], ALT["model"])]["basismodell"] = "Basis-Alt"
    karte[(FREI["cli"], FREI["model"])]["basismodell"] = "Basis-Frei"
    aufrufe = _welt(monkeypatch, [FREI, ALT], karte)
    state, rep = _fall(S.PRUEF_INFRA_SONST)      # kein build_model im state
    ent = es.entscheide(state, rep, jetzt=1)
    assert not ent.abbruch, ent.grund
    # Der ausgefallene ALT bleibt waehlbar (kein Bauer genannt): der Wechsel
    # waehlt ihn nicht (ausgefallen am Slot), sondern den freien FREI.
    assert ent.pruefer_override == [(0, FREI["cli"], FREI["model"])]
    assert aufrufe == ["normal"]
