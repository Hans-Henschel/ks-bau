"""W-MODELLEINSATZ-2: die historische Bauer-Sperre wird durch Freigabe ersetzt.

Die alten Naht-2/3-Faelle sind auf dieselben zwei Naehte mit Karten-Freigabe
migriert. Kein externer Adapter oder kostenpflichtiger Pruef-Lauf.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gegencheck as gc

SOL = ("opencode", "openai/gpt-6-sol")
TERRA = ("opencode", "openai/gpt-6.1-terra")
DEEP = ("opencode", "opencode-go/deepseek-v4.1-flash")
OPUS = ("claude", "claude-opus-5-5")
GEMINI = ("opencode", "opencode-go/glm-5.3-flash")

# SYS-FREMD-REPARATUR-01 W1 E5: der Ausschluss vergleicht das `basismodell`
# der Karte (dasselbe Modell hat mehrere Zugaenge), nicht den Namen.
_BASIS = {
    "openai/gpt-6-sol": "GPT-6 Sol",
    "openai/gpt-6.1-terra": "GPT-6.1 Terra",
    "opencode-go/deepseek-v4.1-flash": "DeepSeek V4.1 Flash",
    "claude-opus-5-5": "Claude Opus 5.5",
    "opencode-go/glm-5.3-flash": "GLM-5.3 Flash",
}


def karte(*erlaubt):
    return lambda: {paar: {"freigabe": frozenset({"pruefung"}),
                           "basismodell": _BASIS[paar[1]]}
                    for paar in erlaubt}


@pytest.fixture(autouse=True)
def _beleg_dateigrenze_der_kunstkarte(monkeypatch):
    # Historische Namen isolieren den Bauer-/Familienvertrag, nicht Beleg-Lesen.
    # Die echte Beleg-Auswahl-Kette steht in test_pruef_freigabe.py (#3299).
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))


def roh(*paare):
    return [{"cli": cli, "model": model} for cli, model in paare]


def test_bau_familie_bleibt_namens_basis():
    assert gc.bau_familie(None) == (None, None)
    assert gc.bau_familie("") == (None, None)
    assert gc.bau_familie("   ") == (None, None)
    assert gc.bau_familie(SOL[1]) == ("openai", None)


# Nachfolger von test_bau_name_nicht_angegeben_oder_bekannt_ohne_filterwirkung (Plan D, Tabelle Z.329).
def test_bau_modell_im_paar_abgelehnt_anderes_frei():
    """SYS-FREMD-REPARATUR-01 W1 E5 (Plan D, ausschliessen statt stellen):
    das Bau-Modell raus aus dem Paar und namentlich genannt; ein anderes
    Modell derselben Familie wie ein sonstiges bleibt frei."""
    ok, grund = gc.assert_pairing_fremd("opencode:gpt", [SOL, DEEP],
                                        bau_modell=SOL[1], karte_fn=karte(SOL, DEEP))
    assert not ok and SOL[1] in grund and "Basismodell" in grund, grund
    for bau in (None, TERRA[1], OPUS[1]):
        assert gc.assert_pairing_fremd("opencode:gpt", [SOL, DEEP],
                                       bau_modell=bau, karte_fn=karte(SOL, DEEP))[0]


def test_bau_familie_unbekannt_bleibt_namens_fehler():
    fam, grund = gc.bau_familie("erfunden/gibt-es-nicht")
    assert fam is None and "KEINER bekannten Familie" in grund


def test_zwei_familien_noetig_auch_bei_freigabe():
    ok, grund = gc.assert_pairing_fremd("claude", [SOL, TERRA],
                                        karte_fn=karte(SOL, TERRA))
    assert not ok and "ZWEI" in grund


def test_router_familie_und_bauer_familie_duerfen_pruefen():
    """Gleiche Familie, anderes Modell: prueft weiter (Bau-Modell TERRA mit
    Pruefer SOL); das Bau-Modell selbst wird am Schloss abgelehnt."""
    assert gc.assert_pairing_fremd("claude", [OPUS, SOL],
                                   bau_modell=TERRA[1], karte_fn=karte(OPUS, SOL))[0]
    ok, grund = gc.assert_pairing_fremd("claude", [OPUS, SOL],
                                        bau_modell=SOL[1], karte_fn=karte(OPUS, SOL))
    assert not ok and SOL[1] in grund, grund


def test_gleiches_basismodell_ueber_zweiten_zugang_raus():
    """Plan D Messung: dasselbe Modell mit mehreren Zugaengen — der zweite
    Zugang faellt GEMEINSAM mit dem Bau-Modell raus."""
    zweit = ("pi", "openai/gpt-6-sol")
    ok, grund = gc.assert_pairing_fremd("opencode:gpt", [zweit, DEEP],
                                        bau_modell=SOL[1],
                                        karte_fn=karte(SOL, zweit, DEEP))
    assert not ok and zweit[1] in grund, grund
    pool = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: roh(SOL, zweit, TERRA, DEEP),
        karte_fn=karte(SOL, zweit, TERRA, DEEP), sortier_fn=lambda m: list(m),
        bau_modell=SOL[1])
    assert {k["model"] for k in pool} == {TERRA[1], DEEP[1]}, pool


def test_naht3_override_ohne_freigabe_hart_abgelehnt():
    ok, grund = gc.assert_pairing_fremd("claude", [GEMINI, SOL],
                                        karte_fn=karte(SOL))
    assert not ok and "glm" in grund and "Freigabe" in grund


def test_karte_ausfall_ist_keine_ersatz_freigabe():
    def kaputt():
        raise OSError("Karte gesperrt")
    ok, grund = gc.assert_pairing_fremd("claude", [SOL, DEEP], karte_fn=kaputt)
    assert not ok and "Karte gesperrt" in grund
    with pytest.raises(ValueError, match="Karte gesperrt"):
        gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: roh(SOL, DEEP),
                              karte_fn=kaputt)


# Nachfolger von test_naht2_ausschluss_ist_laut_und_bauer_ohne_wirkung (Plan D, Tabelle Z.331).
def test_naht2_ausschluss_ist_laut_und_bauer_raus():
    """Plan-D-Tabelle `:73`: ohne Bauer {SOL, DEEP}; mit Bauer SOL nur noch
    {DEEP} und die Meldung nennt den Ausschluss (TERRA bleibt ohne Freigabe)."""
    meldungen = []
    kwargs = dict(kandidaten_fn=lambda: roh(SOL, TERRA, DEEP),
                  karte_fn=karte(SOL, DEEP), sortier_fn=lambda m: m,
                  melder=meldungen.append)
    ohne = gc.kandidaten_pruefer("claude", **kwargs)
    mit = gc.kandidaten_pruefer("claude", bau_modell=SOL[1], **kwargs)
    assert {k["model"] for k in ohne} == {SOL[1], DEEP[1]}
    assert {k["model"] for k in mit} == {DEEP[1]}
    assert any("1 Kandidat(en) ohne Karten-Freigabe" in s for s in meldungen)
    assert any(SOL[1] in s and "Basismodell" in s for s in meldungen), meldungen
    # Kein Karten-Treffer: keine Wirkung ausser der Zugehoerige-Meldung.
    no_hit = gc.kandidaten_pruefer("claude", **dict(kwargs, bau_modell="erfunden/gibt-es-nicht"))
    assert {k["model"] for k in no_hit} == {SOL[1], DEEP[1]}


def test_ausschluss_laesst_eine_familie_abbruch_nennt_den_bauer(tmp_path):
    """Plan D Erreichbarkeits-Fall: nach dem Ausschluss bleibt nur DEEP —
    Reserve leer, Paar unvollstaendig, die Vorstufen-Meldung nennt den Bauer."""
    meldungen = []
    pair, quelle, _ = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: roh(SOL, DEEP),
        reserve_fn=lambda: [], karte_fn=karte(SOL, DEEP),
        rotation_pfad=str(tmp_path / "rot.json"), sortier_fn=lambda m: m,
        bau_modell=SOL[1], melder=meldungen.append)
    assert {m for _, m in pair} == {DEEP[1]} and len(pair) < 2
    assert any(SOL[1] in s and "ausgeschlossen" in s for s in meldungen), meldungen


def test_reserve_schliesst_luecke_ohne_das_bau_modell(tmp_path):
    """Plan D, Neu: nach dem Ausschluss bleibt eine Familie (DEEP), die Reserve
    hat eine zweite (TERRA) — das Paar schliesst sich, das Bau-Modell fehlt."""
    meldungen = []
    pair, quelle, _ = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: roh(SOL, DEEP),
        reserve_fn=lambda: roh(TERRA), karte_fn=karte(SOL, DEEP, TERRA),
        rotation_pfad=str(tmp_path / "rot.json"), sortier_fn=lambda m: m,
        bau_modell=SOL[1], melder=meldungen.append)
    assert {m for _, m in pair} == {DEEP[1], TERRA[1]}, pair
    assert SOL[1] not in {m for _, m in pair}
    assert quelle.endswith("+zen-reserve"), quelle


def test_override_auf_das_bau_modell_endet_vor_adapter(tmp_path, monkeypatch, capsys):
    """Plan D: das Schloss verweigert das Paar (je Slot das Bau-Modell)
    VOR jedem Adapter-Aufruf — EX_RUN_ERROR wie bei der Freigabe-Sperre."""
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Pruefe.", encoding="utf-8")
    monkeypatch.setattr(gc, "run_adapter", lambda *_a, **_k: pytest.fail("Adapter gestartet"))
    import model_registry                                    # noqa: PLC0415
    monkeypatch.setattr(model_registry, "pruefe_modellname",
                        lambda _cli, _model: (True, ""))
    monkeypatch.setattr(gc, "familien_drift_melder", lambda *_a, **_k: {})
    args = SimpleNamespace(native="claude", prompt_file=str(prompt),
                           bau_modell=SOL[1],
                           pruefer_override=["0=opencode:%s" % SOL[1],
                                             "1=opencode:%s" % DEEP[1]],
                           _kandidaten_fn=lambda: roh(SOL, DEEP),
                           _karte_fn=karte(SOL, DEEP), effort=None)
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    err = capsys.readouterr().err
    assert SOL[1] in err and "dasselbe Modell wie der Bau" in err, err


def test_reserve_freigabe_und_abbruch_familien(tmp_path):
    meldungen = []
    pair, quelle, _ = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: roh(SOL, TERRA),
        reserve_fn=lambda: roh(GEMINI, DEEP), karte_fn=karte(SOL, TERRA, DEEP),
        rotation_pfad=str(tmp_path / "rot.json"), sortier_fn=lambda m: m,
        melder=meldungen.append)
    assert {m for _, m in pair} == {SOL[1], DEEP[1]} and quelle.endswith("+zen-reserve")
    assert any("Freigabe" in m and "1 Kandidat(en)" in m for m in meldungen)
    meldungen.clear()
    pair, _, _ = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: roh(SOL, TERRA),
        reserve_fn=lambda: roh(GEMINI), karte_fn=karte(SOL, TERRA),
        rotation_pfad=str(tmp_path / "rot2.json"), sortier_fn=lambda m: m,
        melder=meldungen.append)
    assert len(pair) == 1
    assert any("Freigegebene Familien: openai" in m and
               "ohne Freigabe ausgeschlossen: 1" in m for m in meldungen)


def test_cmd_check_override_sperre_vor_adapter(tmp_path, monkeypatch, capsys):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Pruefe.", encoding="utf-8")
    monkeypatch.setattr(gc, "run_adapter", lambda *_a, **_k: pytest.fail("Adapter gestartet"))
    # Hermetisch gegen die Live-Zugangsliste (gemessen 2026-10-19): die
    # B13-Namenspruefung in cmd_check (gegencheck.py:3282) liesse den
    # Override-Namen an der ECHTEN opencode-Liste scheitern, bevor die
    # Freigabe-Sperre greift. Im Stub gilt der Name als bekannt; der
    # E4-Drift-Melder (gegencheck.py:3234, fail-soft) wird still gehalten.
    import model_registry                                    # noqa: PLC0415
    monkeypatch.setattr(model_registry, "pruefe_modellname",
                        lambda _cli, _model: (True, ""))
    monkeypatch.setattr(gc, "familien_drift_melder", lambda *_a, **_k: {})
    args = SimpleNamespace(native="claude", prompt_file=str(prompt),
                           bau_modell=SOL[1], pruefer_override=["0=opencode:opencode-go/glm-5.3-flash"],
                           _kandidaten_fn=lambda: roh(SOL, DEEP),
                           _karte_fn=karte(SOL, DEEP), effort=None)
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    assert "keine Freigabe" in capsys.readouterr().err


def test_cmd_check_unbekannter_bauer_sauberer_fehler(tmp_path, capsys):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Pruefe.", encoding="utf-8")
    args = SimpleNamespace(native="claude", prompt_file=str(prompt),
                           bau_modell="erfunden/gibt-es-nicht")
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    assert "Bau-Modellname" in capsys.readouterr().err
