"""#6468: Rotation darf Ersatz-Familien nicht zum Regel-Pruefer machen.

Faengt Wahl/Paar/Spur mit echten Wahl- und cmd_check-Pfaden, nicht Anbieter.
V5: Lastprobe bleibt der landenden Sitzung; kein paralleler Bau-Testlauf.
"""
import contextlib
import io
import json
from types import SimpleNamespace

import pytest
import eskalation as es
import gegencheck as gc
import kontingent_stand as ks
import langstack_ernte_urteil as eu
import model_registry as mr
import modellkarte as mk
import pruefer_rotation as pr
import pruef_freigabe

SOL = ("opencode", "openai/gpt-6-sol")
OPUS = ("claude", "claude-opus-5-5")
DEEP = ("opencode", "opencode-go/deepseek-v4.1-flash")
GLM = ("opencode", "zai-coding-plan/glm-5.2")
PAARE = (SOL, OPUS, DEEP, GLM)


def karte(paare=PAARE):
    return {p: dict(freigabe=frozenset({"pruefung", "bau"}), basismodell=p[1]) for p in paare}


def roh(paare=PAARE):
    return [dict(cli=c, model=m) for c, m in paare]


@pytest.fixture(autouse=True)
def welt(monkeypatch, tmp_path):
    monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
    monkeypatch.setenv(pr.SPEICHER_ENV, str(tmp_path / "rot.json"))
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda cli: None)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda cli, model: (True, ""))
    monkeypatch.setattr(mr, "familien_drift", lambda namen=None, **kw: {})
    monkeypatch.setattr(mr, "zen_reserve_kandidaten", lambda *a, **k: [])
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setattr(eu, "ernte_von_gegencheck", lambda *a, **kw: None)
    monkeypatch.setattr(mk, "kategorie_quelle", karte)
    # Kunstkarte ist die Dateigrenze; Beleg-Dateien werden hier nicht geprueft.
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda *a, **k: (True, ""))


def reihe(**kw):
    return gc.kandidaten_pruefer("claude", kandidaten_fn=roh, karte_fn=karte,
                                 pruef_art="plan", kontingent=False, **kw)


def paare(liste):
    return [(k["cli"], k["model"]) for k in liste]


@pytest.mark.parametrize("cli,model", [DEEP, GLM,
    ("pi", "deepseek/deepseek-v4.1-flash"),
    ("commandcode", "commandcode/z-ai/glm-5.3-flash"),
    ("opencode", "deepseek/deepseek-v4.1-flash")])
def test_rotation_hebt_den_nachrang_nicht_auf(monkeypatch, cli, model):
    # Fehler: nie benutzter Ersatz steht vor den zuletzt benutzten Regel-Pruefern.
    pool = (SOL, OPUS, (cli, model))
    zuletzt = [pr.schluessel(*p) for p in (SOL, OPUS)]
    aus = gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: roh(pool),
        karte_fn=lambda: karte(pool), pruef_art="plan", kontingent=False, zuletzt=zuletzt)
    assert paare(aus) == list(pool)
    assert "nur als Ersatz" in aus[-1]["wahl_grund"]


def test_leeres_konto_steht_hinter_dem_ersatz(monkeypatch):
    # Kurz-Bremse verdraengt Ersatz nicht; leere Konten dagegen schon.
    sperren = {gc.konto(OPUS[1], cli=OPUS[0]): {"grund": pr.GRUND_BREMSE},
               gc.konto(SOL[1], cli=SOL[0]): {"grund": "kontingent_erschoepft"}}
    aus = reihe(_sperren=sperren)
    assert paare(aus)[0] == OPUS
    assert paare(aus)[-1] == SOL
    r = es.wahl_reihe("pruefer-plan", kandidaten_fn=lambda *a, **k: roh(),
        kontingent=False, gesperrte_konten=[gc.konto(OPUS[1], cli=OPUS[0])])
    assert (r.wahlen[-1].cli, r.wahlen[-1].model) == OPUS


def test_bauer_reihe_unveraendert(monkeypatch):
    # Absicherung: kein Nachrang fuer Bau, Helfer, Prozess oder Werkzeug-Probe.
    for rolle in ("bauer", "worker", "helfer", "smoke"):
        vorher = es.wahl_reihe(rolle, kandidaten_fn=lambda *a, **k: roh(), kontingent=False)
        with monkeypatch.context() as m:
            m.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
            nachher = es.wahl_reihe(rolle, kandidaten_fn=lambda *a, **k: roh(), kontingent=False)
        assert vorher == nachher


def lauf(monkeypatch, tmp_path, pool, ausfall=None, **extra):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Pruefe.\n", encoding="utf-8")
    starts = []

    def adapter(cli, model, prompt_file, timeout, effort=None, **kw):
        starts.append((cli, model, kw.get("wahl_grund")))
        f = dict(cli=cli, model=model, adapter_exit=0, returncode=0,
                 raw_output="VERDIKT: GO\n", error="")
        if (cli, model) == ausfall:
            f.update(adapter_exit=1, returncode=1, raw_output="",
                     abbruch_grund="kontingent_erschoepft")
        return f

    monkeypatch.setattr(gc, "run_adapter", adapter)
    args = SimpleNamespace(native="claude", prompt_file=str(prompt), effort=None,
        timeout=0, pruef_art="plan", _karte_fn=lambda: karte(pool), _drift_namen=[],
        _kandidaten_fn=lambda: roh(pool), _rotation_pfad=str(tmp_path / "rot.json"), **extra)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = gc.cmd_check(args)
    return code, json.loads(out.getvalue()), starts, err.getvalue()


@pytest.mark.parametrize("modus", ["erstwahl", "override", "vorlauf"])
def test_ersatz_springt_mit_grund_ein(monkeypatch, tmp_path, modus):
    # Ersatz bei Familienmangel muss lesbaren Einsatz-Beleg tragen.
    pool = (SOL, DEEP, OPUS)
    extra = {}
    if modus == "erstwahl":
        echte = karte(pool)
        echte[OPUS]["freigabe"] = frozenset({"bau"})
        monkeypatch.setitem(globals(), "karte", lambda paare=pool: echte)
    elif modus == "override":
        extra["pruefer_override"] = ["0=%s:%s" % SOL, "1=%s:%s" % DEEP]
    else:
        pool = (SOL, DEEP)
        extra["wechsel_vermerk"] = [json.dumps(dict(slot=1,
            ersetzt=dict(cli=OPUS[0], model=OPUS[1]),
            ersatz=dict(cli=DEEP[0], model=DEEP[1]), grund="Zugang ausgefallen"))]
    code, report, starts, err = lauf(monkeypatch, tmp_path, pool, **extra)
    assert code == gc.EX_GO, err
    assert {gc.familie(f["model"]) for f in report["findings"]} == {"openai", "deepseek"}
    e, = report["ersatz_pruefer"]
    assert e["modell"] == "%s/%s" % DEEP and e["platz"] == 1
    assert e["grund"] and e["grund"] in err
    if modus == "override":
        assert e["grund"] == "ausdrücklich gesetzt"
    else:
        assert OPUS[1] in e["grund"]
        assert ("Freigabe" if modus == "erstwahl" else "Zugang ausgefallen") in e["grund"]
    assert "nur als Ersatz" in next(g for c, m, g in starts if (c, m) == DEEP)
    assert "familien_gelockert" not in report
    assert "nur als Ersatz" in gc.ersatz_zeile(report["ersatz_pruefer"])


def test_ausfall_im_lauf_holt_ersatz_mit_grund(monkeypatch, tmp_path):
    code, report, starts, err = lauf(monkeypatch, tmp_path, PAARE, ausfall=OPUS)
    assert code == gc.EX_GO, err
    assert {(c, m) for c, m, _g in starts} == {SOL, OPUS, DEEP}
    e, = report["ersatz_pruefer"]
    assert OPUS[1] in e["grund"] and "kontingent" in e["grund"].lower()
    assert e["grund"] in err
    code, report, _, err = lauf(monkeypatch, tmp_path, (SOL, OPUS))
    assert code == gc.EX_GO and "ersatz_pruefer" not in report, err


def test_graph_ersatz_nimmt_zuerst_andere(monkeypatch):
    # Echte Graph-Eskalation, nur Registry/Karte/Stand als Grenzen ersetzt.
    monkeypatch.setattr(mr, "alle_kandidaten", lambda: roh())
    monkeypatch.setattr(ks, "lies", lambda: {"lesbar": False})
    report = {"exit_code": 1, "findings": [
        dict(cli=SOL[0], model=SOL[1], adapter_exit=1, returncode=1,
             verdict=None, blockers=[], raw_output="Adapter ausgefallen", stderr_tail=""),
        dict(cli="opencode", model="kimi-for-coding/k3", adapter_exit=0,
             returncode=0, verdict="GO", blockers=[], raw_output="VERDIKT: GO", stderr_tail="")]}
    state = dict(native="claude", stufe=1, versuche_infra=1, lauf_start_ts=1000.0,
                 eskalation_aktiv=True, build_returncode=0)
    state["fingerprint_historie"] = [es.fingerprint(es.Situation.PRUEF_INFRA_SONST, state, report)]
    e = es.entscheide(state, report, "pruefung", jetzt=1001.0)
    assert not e.abbruch, e.grund
    assert e.achse == "modell", e.grund
    assert e.pruefer_override == [(0, *OPUS)]


def test_leere_menge_stellt_alte_reihenfolge_her(monkeypatch):
    zuletzt = [pr.schluessel(*p) for p in (SOL, OPUS)]
    with monkeypatch.context() as m:
        m.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
        aus = reihe(zuletzt=zuletzt)
    assert paare(aus) == [DEEP, GLM, SOL, OPUS]
