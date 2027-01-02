"""4c: Pruefung und Kontra holen ihre Pruefer aus der einen Wahl.

Echter `cmd_check`, nur Adapter, Ernte, Zugangsliste und Karte ersetzt: kein
Netz, kein Modell-Start. V5: wenige unabhaengige Faelle, keine xdist-Probe.
"""
import contextlib
import io
import json
from types import SimpleNamespace

import pytest

import eskalation as es
import gegencheck as gc
import langstack_ernte_urteil as eu
import model_registry as mr
import modellkarte as mk

SOL = ("opencode", "openai/gpt-6-sol")
DEEP = ("opencode", "opencode-go/deepseek-v4.1-flash")
OPUS = ("claude", "claude-opus-5-5")  # drittes Konto, dritte Familie
PAARE = (SOL, DEEP, OPUS)


def karte():
    return {p: dict(freigabe=frozenset({"pruefung"}), basismodell=p[1]) for p in PAARE}


def roh(*paare):
    return [dict(cli=c, model=m) for c, m in paare]


@pytest.fixture(autouse=True)
def welt(monkeypatch, tmp_path):
    monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda cli: None)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda cli, model: (True, ""))
    monkeypatch.setattr(mr, "familien_drift", lambda namen=None, **kw: {})
    monkeypatch.setattr(mr, "zen_reserve_kandidaten", lambda *a, **k: [])
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setattr(eu, "ernte_von_gegencheck", lambda *a, **kw: None)


def lauf(monkeypatch, tmp_path, override=None, ersatz=False, pruef_art="plan"):
    """(exit, [(cli, model, wahl_grund)]) eines Plan-Laufs."""
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Pruefe.\n", encoding="utf-8")
    starts = []

    def adapter(cli, model, prompt_file, timeout, effort=None, **kw):
        starts.append((cli, model, kw.get("wahl_grund")))
        ergebnis = dict(cli=cli, model=model, adapter_exit=0, returncode=0,
                        raw_output="VERDIKT: GO\n", error="")
        # `ersatz`: der erste nicht gesetzte Pruefer faellt aus.
        freie = [(c, m) for c, m, _g in starts if (c, m) != SOL]
        if ersatz and freie == [(cli, model)]:
            ergebnis.update(adapter_exit=1, returncode=1, raw_output="",
                            abbruch_grund="kontingent_erschoepft")
        return ergebnis

    monkeypatch.setattr(gc, "run_adapter", adapter)
    args = SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=0,
        pruef_art=pruef_art, pruefer_override=override, _karte_fn=karte, _drift_namen=[],
        _kandidaten_fn=lambda: roh(*PAARE), _rotation_pfad=str(tmp_path / "rot.json"))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        code = gc.cmd_check(args)
    return code, starts


def test_pruefer_menge_kommt_aus_der_einen_wahl(monkeypatch):
    # Die Huelle darf nichts nachfiltern und nichts umordnen: auch Eintraege,
    # die ein eigener Filter verwerfen wuerde, kommen genau so wieder heraus.
    eintraege = (dict(cli="x", model="unbelegt-b", familie=None, konto="k2"),
                 dict(cli="y", model="unbelegt-a", familie=None, konto="k1"))
    wahlen = tuple(es.Wahl(k["cli"], k["model"], k["model"], k["konto"], stufe,
                           "Grund " + k["cli"], (), None)
                   for k, stufe in zip(eintraege, ("low", None)))
    rollen = []

    def reihe(rolle, **kw):
        rollen.append(rolle)
        return es.WahlReihe(wahlen, eintraege, None, {"familien": {"aus-der-wahl"}})

    monkeypatch.setattr(es, "wahl_reihe", reihe)
    statistik = {"roh": "bleibt"}
    ausgang = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: roh(*PAARE), karte_fn=karte,
        pruef_art="kontra", kontingent=False, statistik=statistik)
    assert rollen == ["kontra"]
    assert ausgang == [dict(eintraege[0], denkstufe="low", wahl_grund="Grund x"),
                       dict(eintraege[1], denkstufe=None, wahl_grund="Grund y")]
    assert statistik == {"roh": "bleibt", "familien": {"aus-der-wahl"}}


def test_override_ohne_pruef_freigabe_startet_nicht(monkeypatch, tmp_path):
    # Das Paar-Schloss liest nur das Karten-Wort; der Start-Riegel
    # `darf_starten` hat beim gesetzten Pruefer zusaetzlich das letzte Wort.
    gefragt = []

    def nein(rolle, cli, model, **kw):
        gefragt.append((rolle, cli, model))
        return mk.StartFreigabe(False, "abgelehnt; freigegebene Modelle: keine", model, ())

    monkeypatch.setattr(mk, "darf_starten", nein)
    code, starts = lauf(monkeypatch, tmp_path, override=["0=%s:%s" % SOL])
    assert (code, starts) == (gc.EX_RUN_ERROR, [])
    assert gefragt == [("pruefer-plan", *SOL)]


@pytest.mark.parametrize("pruef_art", ["plan", "smoke"])
def test_pruefer_traegt_wahl_grund_in_die_spur(monkeypatch, tmp_path, pruef_art):
    # Zwei Karten-Zeilen unter demselben Startnamen (wie die Neon-Stufen): an
    # den Start geht der Grund der ersten der geordneten Reihe.
    zweit = ("opencode", SOL[1] + "-zweit")
    echt_name, echt_reihe, reihen = mr.startname, gc.kandidaten_pruefer, []

    def merke(*a, **kw):
        reihen.append(echt_reihe(*a, **kw))
        return reihen[-1]

    with monkeypatch.context() as doppelt:
        doppelt.setitem(globals(), "PAARE", (SOL, zweit, DEEP))
        doppelt.setattr(mr, "startname", lambda model, aufgabe=None:
                        SOL[1] if model == zweit[1] else echt_name(model, aufgabe))
        doppelt.setattr(gc, "kandidaten_pruefer", merke)
        code, starts = lauf(monkeypatch, tmp_path)
    assert code == gc.EX_GO and len(starts) == 2
    assert len({gc.familie(model) for _c, model, _g in starts}) == 2
    gleiche = [k["wahl_grund"] for k in reihen[0] if (k["cli"], k["model"]) == SOL]
    assert len(gleiche) == 2 and gleiche[0] != gleiche[1]
    for cli, model, grund in starts:
        assert grund == next(k["wahl_grund"] for k in reihen[0]
                             if (k["cli"], k["model"]) == (cli, model))

    # Gesetzter Pruefer: fester Wunsch in derselben Form; der Ersatz des
    # ausgefallenen zweiten Platzes nennt seinen eigenen Grund.
    code, starts = lauf(monkeypatch, tmp_path, override=["0=%s:%s" % SOL], ersatz=True,
                        pruef_art=pruef_art)
    gruende = {(cli, model): grund for cli, model, grund in starts}
    assert code == gc.EX_GO and len(gruende) == 3, json.dumps(starts)
    assert "fester Wunsch" in gruende[SOL]
    for (cli, model), grund in gruende.items():
        rolle = "smoke" if pruef_art == "smoke" else "pruefer-plan"
        assert grund.startswith("Wahl %s: %s/%s ·" % (rolle, cli, model))
