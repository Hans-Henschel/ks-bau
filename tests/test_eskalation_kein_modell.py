"""B2/B3: Normalbetrieb waehlt; Kontingent belastet NICHT die Gesamt-Notbremse
(W-KONT-BAUSCHLEIFE-1, Entscheidung 6 A — ein leeres Konto ist nie ein
Abbruchgrund)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eskalation as es  # noqa: E402

S = es.Situation


def _state(**kw):
    state = dict(build_returncode=7, test_returncode=0, stufe=0,
                 versuche_kontingent=0, versuche_infra=0, versuche_inhalt=0,
                 versuche_stale=0, modell_wechsel=0, fingerprint_historie=[],
                 native="claude")
    state.update(kw)
    return state


def _ent(state, report=None, quelle="bau", **kw):
    return es.entscheide(state, report, quelle, jetzt=1, **kw)


@pytest.mark.parametrize("quelle", ["bau", "test"])
def test_k8_kein_modell_frei_terminal_ohne_zaehler(quelle):
    state = _state(build_returncode=1, bau_wahl_lage="kein_modell_frei",
                   versuche_kontingent=6, stufe=2, modell_wechsel=2)
    ent = _ent(state, quelle=quelle)
    assert ent.situation is S.BAU_KEIN_MODELL
    assert (ent.ziel, ent.achse, ent.slot, ent.zaehler) == ("ende", "keine", "", "")
    assert ent.abbruch and ent.neue_stufe == 2
    assert ent.bau_ausschluss_art is None and ent.wechsel_vermerk is None
    assert not hasattr(ent, "bau_modell") and not hasattr(ent, "bau_cli")
    assert es._TERMINAL_GRUND[S.BAU_KEIN_MODELL] in ent.grund
    for text in ("build.py --modellwahl bauer", "bewusst kein Modell gestartet",
                 "kein Kontingent", "kein inhaltlicher Baufehler", "ein Mensch entscheidet"):
        assert text in ent.grund
    assert "max_versuche_gesamt" not in ent.grund


@pytest.mark.parametrize("rc,lage,situation", [
    (1, None, S.BAU_FEHLER), (1, "gezogen", S.BAU_FEHLER),
    (7, "kein_modell_frei", S.BAU_KONTINGENT),
    (4, "kein_modell_frei", S.BAU_SECRET),
    (0, "kein_modell_frei", S.GRUEN),
])
@pytest.mark.parametrize("quelle", ["bau", "test"])
def test_k8_gegenproben(rc, lage, situation, quelle):
    assert es.classify(_state(build_returncode=rc, bau_wahl_lage=lage),
                       quelle=quelle) is situation


def _fortschreiben(state, ent):
    """Konsumenten-Vertrag fuer Lauf 3, ohne Graph-Datei oder Rotation."""
    state["stufe"] = ent.neue_stufe
    state["fingerprint_historie"].append(ent.fingerprint)
    if ent.zaehler:
        state["versuche_" + ent.zaehler] += 1
    if ent.achse == "modell" and ent.zaehler != "kontingent":
        state["modell_wechsel"] += 1


def test_k2_kontingent_loop_bricht_nie_an_einer_zahl_ab_keine_stufen_oder_wechsel(monkeypatch):
    """W-KONT-BAUSCHLEIFE-1 (B3, Entscheidung 6 A): ein reiner Kontingent-Loop
    bricht NIE an einer Zahl ab — z. B. 20 Ereignisse: Stufe bleibt, kein
    Abbruch, Reaktion bleibt Bau-Wechsel Art 'konto'. Das Ende kommt aus dem
    endlichen Konto-Pool von build.py (BAU_KEIN_MODELL).
    """
    def verboten(*a, **kw):
        pytest.fail("Bauer-Zweig darf keine Kandidaten waehlen")
    monkeypatch.setattr(es, "kandidaten", verboten)
    state = _state(stufe=1, modell_wechsel=2)
    policy = dict(es.DEFAULT_POLICY, max_versuche_gesamt=6)
    for _ in range(20):
        ent = _ent(state, policy=policy)
        assert not ent.abbruch, ent.grund
        assert ent.neue_stufe == 1
        assert state["modell_wechsel"] == 2
        assert ent.zaehler == "kontingent"
        assert ent.bau_ausschluss_art == "konto"
        assert "max_modell_wechsel" not in ent.grund
        assert "max_versuche_gesamt" not in ent.grund
        _fortschreiben(state, ent)
    assert state["versuche_kontingent"] == 20
    assert state["versuche_infra"] == state["versuche_inhalt"] == 0


def test_r3_kontingent_belastet_erste_inhalts_stufe_und_wechsel_nicht():
    state = _state()
    for _ in range(3):
        ent = _ent(state)
        assert not ent.abbruch
        _fortschreiben(state, ent)
    assert state["versuche_kontingent"] == 3
    assert state["stufe"] == state["modell_wechsel"] == state["versuche_inhalt"] == 0
    state.update(build_returncode=0, test_returncode=1)
    erster = _ent(state, quelle="test")
    assert not erster.abbruch and erster.neue_stufe == 1
    _fortschreiben(state, erster)
    wechsel = _ent(state, quelle="test")
    assert not wechsel.abbruch and wechsel.neue_stufe == 2
    assert (wechsel.achse, wechsel.slot, wechsel.bau_ausschluss_art) == ("modell", "bauer", "modell")


@pytest.mark.parametrize("adapter_exit,text", [(4, ""), (1, 'UnknownError')])
def test_entscheidung6a_zwei_leere_konten_belasten_erste_echte_panne_nicht(adapter_exit, text):
    state = _state()
    for _ in range(2):
        _fortschreiben(state, _ent(state))
    state["build_returncode"] = 0
    rep = {"exit_code": 1, "findings": [
        dict(cli="opencode", model="openai/gpt-6.1-sol", adapter_exit=adapter_exit,
             returncode=1, verdict=None, stderr_tail=text, raw_output=""),
        dict(cli="opencode", model="deepseek/deepseek-flash", adapter_exit=0,
             returncode=0, verdict="GO", stderr_tail="", raw_output="GO"),
    ]}
    ent = _ent(state, rep, "pruefung")
    assert ent.situation in (S.PRUEF_INFRA_TIMEOUT, S.PRUEF_INFRA_SERVER)
    assert not ent.abbruch and ent.zaehler == "infra"
    assert "max_infra_versuche" not in ent.grund
    assert state["versuche_infra"] == 0 and state["versuche_kontingent"] == 2


def test_pruef_konto_leer_terminal_mit_eigenem_grund():
    rep = {"exit_code": 1, "findings": [
        dict(adapter_exit=1, returncode=1, verdict=None,
             stderr_tail="usage limit reached", raw_output="")
    ]}
    ent = _ent(_state(build_returncode=0), rep, "pruefung")
    assert ent.situation is S.PRUEF_INFRA_LIMIT and ent.abbruch
    assert (ent.ziel, ent.achse, ent.slot, ent.zaehler) == ("ende", "keine", "", "")
    assert es._TERMINAL_GRUND[S.PRUEF_INFRA_LIMIT] in ent.grund
    for text in ("Pruef-Konto ist leer", "gegencheck.py, innere Ersatz-Kette",
                 "kein NO-GO", "kein Inhalts-Fehler", "ein Mensch entscheidet"):
        assert text in ent.grund
    assert "alle Konten leer" not in ent.grund


@pytest.mark.parametrize("situation,quelle", [(S.BAU_FEHLER, "bau"),
    (S.TEST_ROT, "test"), (S.PRUEF_NO_GO, "pruefung"), (S.BAU_KONTINGENT, "bau")])
def test_k4_entscheidung_ausschluss_art(situation, quelle):
    state = _state(build_returncode=1 if situation is S.BAU_FEHLER else 0,
                   test_returncode=1 if situation is S.TEST_ROT else 0,
                   stufe=2)
    # Exit 2 ohne Funde ist seit SYS-GRAPH-PFLEGE-02 E1 PRUEF_UNPARSBAR; ein
    # inhaltliches NO-GO traegt einen lesbaren Fund.
    report = ({"exit_code": 2, "findings": [
        {"verdict": "NO-GO", "blockers": ["begruendeter Fund"]}]}
        if situation is S.PRUEF_NO_GO else None)
    if situation is S.BAU_KONTINGENT:
        state["build_returncode"] = 7
    ent = _ent(state, report, quelle)
    assert ent.situation is situation and not ent.abbruch
    assert (ent.achse, ent.slot) == ("modell", "bauer")
    assert ent.bau_ausschluss_art == ("konto" if situation is S.BAU_KONTINGENT else "modell")


@pytest.mark.parametrize("rc,lage", [(7, None), (1, "kein_modell_frei")])
def test_reissleine_unveraendert(rc, lage):
    ent = _ent(_state(build_returncode=rc, bau_wahl_lage=lage, stufe=2),
               policy=dict(es.DEFAULT_POLICY, aktiv=False))
    assert not ent.abbruch and ent.neue_stufe == 2
    assert ent.zaehler == "" and ent.bau_ausschluss_art is None
    assert "Eskalation abgeschaltet" in ent.grund


def test_run_error_konstante_gleich_build():
    import build
    assert es.BAU_EX_RUN_ERROR == build.EX_RUN_ERROR


def test_wahl_lage_konstante_gleich_build():
    import build
    assert es.BAU_WAHL_KEIN_MODELL_FREI == build.WAHL_KEIN_MODELL_FREI


def test_ausschluss_art_konstanten_gleich_build():
    import build
    assert es.BAU_AUSSCHLUSS_ART_MODELL == build.AUSSCHLUSS_ART_MODELL
    assert es.BAU_AUSSCHLUSS_ART_KONTO == build.AUSSCHLUSS_ART_KONTO
