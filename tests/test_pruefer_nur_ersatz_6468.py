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
import pruef_zeilen as pz
import audit_code_review as cr
import test_audit_code_review as audit_tests

# Gemeinsame hermetische Git-/GitHub-Grenzen, keine kopierte Audit-Testwelt.
werk = audit_tests.werk
issue = audit_tests.issue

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
    # 6a: kein Reihum; Regel-Pruefer bleiben vor Ersatz, untereinander Name.
    assert paare(aus) == [OPUS, SOL, (cli, model)]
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
                 raw_output="VERDIKT: GO\n", error="",
                 pruef_platz=kw.get("pruef_platz"), pruef_versuch=kw.get("pruef_versuch"))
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
    # 6a: leere Konstante entfernt nur Nachrang, nicht die stabile Grundordnung.
    assert paare(aus) == [OPUS, SOL, DEEP, GLM]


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
    ("vorrunde", True, False),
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
    if quelle == "vorrunde":
        wechsel["herkunft"] = "vorrunde"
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


@pytest.mark.parametrize("station", ["kontra", "treue", "plan-gc", "audit"])
@pytest.mark.parametrize("einsatz", [True, False])
def test_ersatz_grund_steht_im_ticket_kommentar(monkeypatch, tmp_path_factory, werk, issue,
                                               station, einsatz):
    # Fehler: der Bericht nennt Ersatz, Befund und echter Ticket-Kommentar nicht.
    pool = (SOL, DEEP) if einsatz else (SOL, OPUS)
    repo, daten = werk
    if station == "audit":
        audit = cr.AuditLauf(repo, "3392", "6468", ["plan.md"])
    modelllauf = tmp_path_factory.mktemp("modelllauf")
    code, report, _, err = lauf(monkeypatch, modelllauf, pool)
    assert code == gc.EX_GO, err
    for finding in report["findings"]:
        finding["pruefung_id"] = "test-6468"
    f = report["findings"][1]
    if einsatz:
        assert f.get("ersatz_grund") == report["ersatz_pruefer"][0]["grund"]
    else:
        assert "ersatz_grund" not in f
    if station == "audit":
        frueh = dict(f)
        frueh.pop("ersatz_grund", None)
        audit.sichern(frueh, nummer="r0-s1-v0")
        vorher = issue[0][0]["body"]
        if einsatz:
            audit.ersatz_nachtragen(report["findings"])
        text = issue[0][0]["body"]
        if not einsatz:
            assert text == vorher
        assert len(issue[0]) == 1
        # Wiederholte Sicherung desselben fruehen Befundes bleibt idempotent.
        audit.sichern(frueh, nummer="r0-s1-v0")
        assert issue[0][0]["body"] == text
        if einsatz:
            import ticket_sitzung as ts
            name = audit.urteile[0][0]
            for falsch in ("NO-GO", "GO", "GO · nur als Ersatz: anderer Grund"):
                with pytest.raises(pz.PruefZeilenFehler, match="Urteile entfernt/geaendert"):
                    ts.audit_inventar_sichern("3392", audit.daten, [(name, falsch)])
            assert issue[0][0]["body"] == text
    else:
        state = dict(plan_docs=["plan.md"], treue_berichte="test-6468.json",
                     kontra_report={"gegencheck": report}, kontra_angriffe=[],
                     treue_report={"pruefer": [dict(f, auswertbar=True,
                         verdikt_motor_nur_anzeige="GO")], "geprueft_von": "2 von 2"})
        if station == "treue":
            from test_kontra import _treue_docs, _treue_lauf
            treue_ort = tmp_path_factory.mktemp("treue")
            with monkeypatch.context() as m:
                _, _, treport, _, _ = _treue_lauf(m, treue_ort,
                    _treue_docs(treue_ort), report=report)
            if einsatz:
                assert treport["pruefer"][1]["ersatz_grund"] == f["ersatz_grund"]
            else:
                assert "ersatz_grund" not in treport["pruefer"][1]
            state["treue_report"] = treport
        laeufe = [{"report": report, "plan_doc": "plan.md"}]
        text = dict(pz.baue_kommentare(state, laeufe, wurzel=repo,
            erwarteter_pruefwert=daten["fingerabdruck"], stationen=(station,)))[station]
        if not einsatz:
            # Ohne optionales Feld bleibt der vorhandene Kommentar zeichengleich.
            f["ersatz_grund"] = ""
            neu = dict(pz.baue_kommentare(state, laeufe, wurzel=repo,
                erwarteter_pruefwert=daten["fingerabdruck"], stationen=(station,)))[station]
            assert neu == text
    gelesen = pz.lies_kommentar(text)
    assert gelesen["station"] == station
    assert (" · nur als Ersatz: " in text) == einsatz
    if einsatz:
        assert any(" · nur als Ersatz: " + f["ersatz_grund"] in z
                   for z in gelesen["urteile"])


def test_alter_vermerk_bei_ausdruecklicher_wahl(monkeypatch, tmp_path):
    # Fehler: gesetzt machte auch einen Vermerk der Vorrunde zum aktuellen Grund.
    wechsel = json.dumps(dict(slot=1, ersetzt=dict(cli=OPUS[0], model=OPUS[1]),
        ersatz=dict(cli=DEEP[0], model=DEEP[1]), grund="ALTER AUSFALL", herkunft="vorrunde"))
    code, report, _, err = lauf(monkeypatch, tmp_path, (SOL, DEEP),
        pruefer_override=["1=%s:%s" % DEEP], wechsel_vermerk=[wechsel])
    assert code == gc.EX_GO, err
    assert report["ersatz_pruefer"][0]["grund"] == "ausdrücklich gesetzt"


def test_grund_nennt_startpaar(monkeypatch, tmp_path):
    # Fehler: nach SOL-Ausfall verschwand die bei Erstwahl besetzte Familie.
    code, report, starts, err = lauf(monkeypatch, tmp_path, (SOL, DEEP, GLM), ausfall=SOL)
    assert code == gc.EX_GO, err
    assert {(c, m) for c, m, _ in starts} == {SOL, DEEP, GLM}
    grund = next(e["grund"] for e in report["ersatz_pruefer"] if e["modell"] == "%s/%s" % DEEP)
    assert SOL[1] in grund and "Familie openai bereits besetzt" in grund


@pytest.mark.parametrize("leer", ["gemerkt", "aufruf"])
@pytest.mark.parametrize("nachrang", [True, False])
def test_gleichstand_leerer_konten_behaelt_nachrang(monkeypatch, leer, nachrang):
    # Fehler: innerhalb einer Leer-Gruppe hob Rotation den Nachrang wieder auf.
    if not nachrang:
        monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    # Gleiches Programm, gleiche Kunstkarte; DeepSeek steht nach Name vorn.
    # Nur das Ersatzglied kann den normalen Pruefer davor stellen.
    deep = ("opencode", "deepseek/deepseek-v4.1-flash")
    pool = (deep, SOL)
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte(pool))
    sperren = {gc.konto(m, cli=c): {"grund": "kontingent_erschoepft"} for c, m in pool}
    monkeypatch.setattr(pr.time, "time", lambda: 1000.0)
    merker = {k: dict(v, bis=2000.0) for k, v in sperren.items()}
    # Datei-Snapshot statt lies_sperren: die gemeinsame Wahl liest rein ueber _lies_roh.
    monkeypatch.setattr(pr, "_lies_roh", lambda *a, **k: dict(
        schema=pr.SCHEMA, achse=pr.ACHSE_KONTO, gesperrt=merker if leer == "gemerkt" else {}))
    aus = es.wahl_reihe("pruefer-plan", kandidaten_fn=lambda *a, **k: roh(pool),
        kontingent=False, zuletzt=[pr.schluessel(*SOL)],
        gesperrte_konten=[gc.konto(m, cli=c) for c, m in pool] if leer == "aufruf" else ())
    # V7: staerkerer Gegensatz statt gleicher Erwartung mit/ohne Nachrang.
    erwartet = [SOL, deep] if nachrang else [deep, SOL]
    assert [(w.cli, w.model) for w in aus.wahlen] == erwartet
    assert [k["nur_ersatz"] for k in aus.eintraege] == ([False, True] if nachrang else [False, False])


@pytest.mark.parametrize("urteil", ["GO", "NO-GO"])
@pytest.mark.parametrize("folge_grund", ["Grund B", None])
def test_urteil_und_ersatz_grund_aus_demselben_versuch(urteil, folge_grund):
    # Fehler: ein Ausfall der Wiederholung ersetzt den Befund zum gueltigen Urteil.
    erster = dict(cli=DEEP[0], model=DEEP[1], verdict=urteil,
                  adapter_exit=0, returncode=0, ersatz_grund="Grund A",
                  pruefung_id="test-6468", raw_output="VERDIKT: " + urteil)
    folge = dict(erster, verdict=None, adapter_exit=1, returncode=1)
    if folge_grund is None:
        folge.pop("ersatz_grund")
    else:
        folge["ersatz_grund"] = folge_grund
    lauf = dict(plan_doc="plan.md", report={"findings": [erster]},
                wiederholung={"report": {"findings": [folge]}})
    teil = pz._plan_gc_teil([lauf], None)
    assert teil["urteile"] == [("%s/%s" % DEEP,
                                urteil + " · nur als Ersatz: Grund A")]


def test_resume_behaelt_gesicherten_grund(werk, issue):
    # Fehler: Nachtragen mit neuem Grund veraendert ein bereits gesichertes Urteil.
    repo, daten = werk
    finding = dict(audit_tests._finding(), ersatz_grund="Grund A",
                   pruef_platz=0, pruef_versuch=0)
    audit = cr.AuditLauf(repo, "3392", daten["lauf"], ["plan.md"])
    audit.sichern(finding, nummer="r0-s0-v0")
    vorher = issue[0][0]["body"]
    resume = cr.AuditLauf(repo, "3392", daten["lauf"], ["plan.md"])
    resume.sichern(dict(finding, ersatz_grund=""), nummer="r0-s0-v0")
    resume.ersatz_nachtragen([dict(finding, ersatz_grund="Grund B")])
    assert issue[0][0]["body"] == vorher
    assert len(issue[0]) == 1
    assert any("Grund A" in u and "Grund B" not in u for _, u in resume.urteile)


@pytest.mark.parametrize("geheim", [True, False])
def test_geheimnis_nicht_im_ersatz_grund(geheim):
    # Fehler: Anbietertext aus einem Wechsel geht ungeprueft in die Ticket-Spur.
    # Offensichtlich erfunden, kein Zugang: Zusammensetzen vermeidet einen Repo-Scanner-Fund.
    text = "sk-" + "ERFUNDENES_TESTMUSTER_KEIN_ZUGANG_6468" if geheim else "Dienst nicht erreichbar"
    historie = [dict(slot=0, ersetzt=dict(cli=OPUS[0], model=OPUS[1]),
                     ersatz=dict(cli=DEEP[0], model=DEEP[1]),
                     grund=text, herkunft="lauf")]
    eintraege = gc.ersatz_eintraege(roh((DEEP,)), historie, {}, [])
    zeile = gc.ersatz_zeile(eintraege)
    if geheim:
        assert text not in zeile
        assert eintraege[0]["grund"] == "%s/%s ausgefallen: Pruefer-Ausfall" % OPUS
    else:
        assert text in zeile


@pytest.mark.parametrize("nachrang", [True, False])
def test_ersatz_kette_gleichstand_gemerkt_leer(monkeypatch, nachrang):
    # Fehler: auch die Lauf-Ersatzsortierung bevorzugte leeren DeepSeek vor Opus.
    if not nachrang:
        monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    findings = [dict(cli=SOL[0], model=SOL[1], adapter_exit=1, returncode=1,
                     raw_output="", abbruch_grund="kontingent_erschoepft")]
    reserve = [dict(k, familie=gc.familie(k["model"]), rang_sperre=2,
                    konto=gc.konto(k["model"], cli=k["cli"])) for k in roh((DEEP, OPUS))]
    gezogen = []

    def runde(pairing, efforts, runde_nr, parallel, **kw):
        gezogen.extend(pairing)
        return [dict(cli=c, model=m, adapter_exit=0, returncode=0,
                     raw_output="VERDIKT: GO", error="") for c, m in pairing]

    # Native OpenAI: Opus ist hier wirklich ein zulaessiger fremder Pruefer.
    gc._ersatz_kette("codex", [SOL], [None], findings, reserve,
                     runde, SimpleNamespace(pruef_art="plan"))
    assert gezogen == [OPUS if nachrang else DEEP]

