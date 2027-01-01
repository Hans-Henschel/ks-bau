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
    return {p: dict(freigabe=frozenset({"pruefung", "bau", "routing", "recon"}), basismodell=p[1]) for p in paare}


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
        assert vorher.wahlen and nachher.wahlen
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
    optionen = dict(native="claude", prompt_file=str(prompt), effort=None,
        timeout=0, pruef_art="plan", _karte_fn=lambda: karte(pool), _drift_namen=[],
        _kandidaten_fn=lambda: roh(pool), _rotation_pfad=str(tmp_path / "rot.json"))
    optionen.update(extra)
    args = SimpleNamespace(**optionen)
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
        # V7: echter Mangel statt fehlender Freigabe; Zusicherung bleibt streng.
        monkeypatch.setattr(pr, "lies_sperren", lambda *a, **k: {
            gc.konto(OPUS[1], cli=OPUS[0]): {"grund": "kontingent_erschoepft"}})
    elif modus == "override":
        extra["pruefer_override"] = ["0=%s:%s" % SOL, "1=%s:%s" % DEEP]
    else:
        pool = (SOL, DEEP)
        extra["pruefer_override"] = ["1=%s:%s" % DEEP]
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
        assert ("Konto laut Merker leer" if modus == "erstwahl" else "Zugang ausgefallen") in e["grund"]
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


@pytest.mark.parametrize("ersatz,ausfall", [(DEEP, GLM), (GLM, DEEP)])
def test_smoke_bleibt_unveraendert(monkeypatch, tmp_path, ersatz, ausfall):
    # Fehler: Smoke-Override, Bericht und Ausfall-Kette behaupten Ersatz-Nachrang.
    code, report, starts, err = lauf(monkeypatch, tmp_path, (SOL, DEEP),
        pruef_art="smoke", pruefer_override=["0=%s:%s" % SOL, "1=%s:%s" % DEEP])
    assert code == gc.EX_GO, err
    assert "ersatz_pruefer" not in report
    assert all("nur als Ersatz" not in grund for _, _, grund in starts)
    assert "Pruefer nur als Ersatz" not in err
    findings = [dict(cli=c, model=m, adapter_exit=0, returncode=0,
                     raw_output="VERDIKT: GO", error="") for c, m in (SOL, ausfall)]
    findings[1].update(adapter_exit=1, returncode=1, abbruch_grund="kontingent_erschoepft")
    reserve = [dict(k, familie=gc.familie(k["model"]),
                    konto=gc.konto(k["model"], cli=k["cli"])) for k in roh((ersatz, OPUS))]
    gezogen = []

    def runde(pairing, efforts, runde_nr, parallel, **kw):
        gezogen.extend(pairing)
        return [dict(cli=c, model=m, adapter_exit=0, returncode=0,
                     raw_output="VERDIKT: GO", error="") for c, m in pairing]

    gc._ersatz_kette("claude", [SOL, ausfall], [None, None], findings, reserve,
                     runde, SimpleNamespace(pruef_art="smoke"))
    assert gezogen == [ersatz]


@pytest.mark.parametrize("quelle,vermerk,bleibt", [
    ("paar", False, False), ("paar", True, False),
    ("eskalation", False, False), ("eskalation", True, True),
    ("falscher_platz", True, False), ("falsches_modell", True, False),
    ("aufrufer", False, True)])
def test_folgerunde_gibt_ersatz_platz_frei(monkeypatch, tmp_path, capsys,
                                           quelle, vermerk, bleibt):
    # Fehler: automatischer Ersatz-Pin verdraengt wieder nutzbare Regel-Pruefer.
    import graph_prototype_w_graph2 as gp
    monkeypatch.setattr(gp, "_auftrag_mit_diff", lambda *a: "")
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **k: {})
    aufrufe = []

    def start(cmd, **kw):
        aufrufe.append(cmd)
        if cmd[0] == "git":  # Git-Unterlagen liefern Bytes, der Pruefer Text.
            return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")

    monkeypatch.setattr(gp.subprocess, "run", start)
    wechsel = dict(slot=0 if quelle == "falscher_platz" else 1,
                   ersetzt=dict(cli=OPUS[0], model=OPUS[1]),
                   ersatz=dict(cli=GLM[0], model=GLM[1]) if quelle == "falsches_modell"
                   else dict(cli=DEEP[0], model=DEEP[1]), grund="Zugang ausgefallen")
    state = dict(welle_id="TEST-6468", set_id="ticket-6468", workspace_root=str(tmp_path),
        prompt_file="", native="claude", build_model="kimi-for-coding/k3",
        pruefer_paar_bauer="kimi-for-coding/k3", pruefer_paar_fest=[(1, *DEEP)],
        pruefer_override=[] if quelle == "paar" else [(1, *DEEP)],
        effort_override=[(1, "high")], wechsel_vermerk=[wechsel] if vermerk else [],
        aufrufer_vorgaben={"pruefer_override": [(1, *DEEP)] if quelle == "aufrufer" else [],
                          "effort_override": []})
    gp.pruefen_node(state)
    cmd = aufrufe[-1]
    assert ("--pruefer-override" in cmd) == bleibt
    assert ("--effort-slot" in cmd) == bleibt
    if not bleibt:
        assert DEEP[1] in capsys.readouterr().err


def test_alter_vermerk_zaehlt_nicht(monkeypatch, tmp_path):
    # Fehler: rein beschreibende Chronik wird zum Anlass der neuen Erstwahl.
    wechsel = json.dumps(dict(slot=1, ersetzt=dict(cli=OPUS[0], model=OPUS[1]),
        ersatz=dict(cli=DEEP[0], model=DEEP[1]), grund="ALTER AUSFALL", herkunft="vorrunde"))
    code, report, _, err = lauf(monkeypatch, tmp_path, (SOL, DEEP), wechsel_vermerk=[wechsel])
    assert code == gc.EX_GO, err
    grund = report["ersatz_pruefer"][0]["grund"]
    assert "ALTER AUSFALL" not in grund
    assert "Familie openai" in grund


def test_gemerkt_leeres_konto_steht_im_grund(monkeypatch, tmp_path):
    # Fehler: gemerkt leere Regel-Pruefer liegen in Reserve, nicht Ausschluessen.
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **k: {
        gc.konto(SOL[1], cli=SOL[0]): {"grund": "kontingent_erschoepft"}})
    code, report, _, err = lauf(monkeypatch, tmp_path, (SOL, DEEP), pruef_stufe="leicht")
    assert code == gc.EX_GO, err
    grund = report["ersatz_pruefer"][0]["grund"]
    assert SOL[1] in grund and "Konto laut Merker leer" in grund
    assert "keinen anderen freigegebenen" not in grund
    assert grund in err


def test_anlass_steht_vor_familie_ohne_freigabe_rauschen():
    # Fehler: Freigabe-Rauschen verdeckt Ausfall; gleiche Familien werden mehrfach genannt.
    findings = roh((SOL, DEEP))
    aus = [("opencode", "openai/weiteres", "Familie openai bereits besetzt"),
           (OPUS[0], OPUS[1], "Konto leer"),
           ("opencode", "moonshotai/k3", "keine Freigabe 'pruefung'")]
    grund = gc.ersatz_eintraege(findings, [], {}, aus)[0]["grund"]
    assert grund.index("Konto leer") < grund.index("Familie openai")
    assert grund.count("Familie openai bereits besetzt") == 1
    assert "keine Freigabe" not in grund

