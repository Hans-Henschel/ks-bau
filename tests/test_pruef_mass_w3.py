"""W3: echte Wahl -> Adaptergrenze -> Report -> Tor-Auswertung -> Bilanz.

Keine Modell-/Netzaufrufe; nur deren Grenzen sind ersetzt. Graph/Buch/Bilanz
und die Karten-/Familien-/Schwellen-Sperren laufen echt im Prozess (V1/V4).
"""
import contextlib
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import gegencheck as gc
import eskalation
import graph_prototype_w_graph2 as gp
import graph_starter as gs
import model_registry as mr
import pruef_runden as pr
import pruef_stufe as ps
import welle_bilanz as wb


SONNET = "claude-sonnet-5-5"
GPT = "openai/gpt-6.1-sol"
LUNA = "openai/gpt-6-luna"


@pytest.fixture
def lauf(monkeypatch, tmp_path):
    karte = {
        ("claude", SONNET): {"freigabe": {"pruefung"}, "basismodell": "sonnet"},
        ("opencode", GPT): {"freigabe": {"pruefung"}, "basismodell": "gpt"},
        ("opencode", LUNA): {"freigabe": {"pruefung"}, "basismodell": "gpt"},
    }
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(mr, "familien_drift", lambda **kw: {})
    monkeypatch.setattr(pr, "git_orte", lambda: (tmp_path, tmp_path / "buch"))
    monkeypatch.setattr(gc.lauf_log, "schreibe_lauf_log", lambda *a, **kw: None)
    prompt = tmp_path / "plan.md"
    prompt.write_text("# Auftrag\nPruefe die Umsetzung.\n", encoding="utf-8")

    def starten(stufe, art="audit", klasse="Lücke", bau=None, raw=None):
        aufrufe = []
        starten.texte = []
        antwort = raw if raw is not None else (
            "EINWAND: scripts/x.py:12 — fehlende Detailtiefe | KLASSE: " + klasse
            + " · Ausloeser: Lesen · Folge: offene Beschreibung\nVERDIKT: NO-GO\n")

        def adapter(cli, model, prompt_file, timeout, effort=None, **kw):
            aufrufe.append((cli, model))
            starten.texte.append(Path(prompt_file).read_text(encoding="utf-8"))
            return dict(cli=cli, model=model, adapter_exit=0, returncode=0,
                        raw_output=antwort, error="", run_status="ok")

        monkeypatch.setattr(gc, "run_adapter", adapter)
        args = SimpleNamespace(
            native="claude", prompt_file=str(prompt), effort=None, timeout=0,
            pruef_art=art, pruef_stufe=stufe, bau_modell=bau,
            _karte_fn=lambda: karte, _drift_namen=[],
            # Synthetische Kategorien ohne Verweis-Zellen: separate Beleg-Quelle.
            _freigabe_fn=lambda basis, art: (True, ""),
            _kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in karte],
            _rotation_pfad=str(tmp_path / "rotation.json"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = gc.cmd_check(args)
        report = json.loads(out.getvalue())
        return code, report, aufrufe

    return starten


def audit_werten(code, report):
    state = dict(pruefen_returncode=code, test_returncode=0, test_gate_ok=True)
    return eskalation.classify(state, report)


@pytest.mark.parametrize("art", ["plan", "audit"])
def test_beispiel_1_leicht_prueft_mit_einem_statt_zwei(lauf, art):
    code, report, aufrufe = lauf("leicht", art)
    assert len(aufrufe) == len(report["findings"]) == 1
    if art == "plan":
        assert gc.familie(aufrufe[0][1]) != gc.NATIVE_FAMILIE["claude"]
        assert gp._plan_gc_werte(report, code)["bindend"] is None
    else:
        assert audit_werten(code, report) is eskalation.Situation.GRUEN
    assert "Unter der Schwelle geblieben" in wb.erzeuge_bilanz(report)["text"]
    _, schwer, aufrufe = lauf("schwer", art)
    assert len(aufrufe) == len(schwer["findings"]) == 2
    assert len(set(schwer["pruefer_familien"])) == 2


@pytest.mark.parametrize("art", ["plan", "audit"])
def test_beispiel_2_schwer_zwei_pruefer_rand_bindet(lauf, art):
    code, report, aufrufe = lauf("schwer", art, "Rand")
    assert len(aufrufe) == 2 and code == gc.EX_NO_GO
    assert all(f["bindend"] for f in report["findings"])
    assert report["unter_schwelle"] == []
    if art == "plan":
        assert gp._plan_gc_werte(report, code)["bindend"]
    else:
        assert audit_werten(code, report) is eskalation.Situation.PRUEF_NO_GO
    assert "Unter der Schwelle geblieben" not in wb.erzeuge_bilanz(report)["text"]


@pytest.mark.parametrize("art", ["plan", "audit"])
def test_beispiel_4_luecke_leicht_bindet_nicht_steht_in_bilanz(lauf, art):
    code, report, _ = lauf("leicht", art)
    assert code == gc.EX_GO and report["router_lektuere_noetig"] is True
    assert report["findings"][0]["verdict"] == "NO-GO"  # Rohurteil nicht umgeschrieben
    assert report["findings"][0]["bindend"] is False
    if art == "plan":
        werte = gp._plan_gc_werte(report, code)
        assert werte["bindend"] is None and werte["router_urteil"] == []
        spur = gp._plan_unter_schwelle({}, [{"report": report}])
    else:
        assert audit_werten(code, report) is eskalation.Situation.GRUEN
        state = {"pruefen_report": report}
        assert gp._hinweise_ungesichtet(state)
        assert not gp._hinweise_unlesbar(state)
        assert any("Lücke" in h["hinweis"] for h in gp._hinweise_je_pruefer(state))
        spur = gp._unter_schwelle_uebernehmen({}, report)
    text = wb.erzeuge_bilanz({"unter_schwelle": spur})["text"]
    for eintrag in report["unter_schwelle"]:
        assert eintrag["einwand"] in text and eintrag["klasse"] in text and eintrag["grund"] in text


@pytest.mark.parametrize("art", ["plan", "audit"])
@pytest.mark.parametrize("stufe", [None, "leicht", "mittel", "schwer"])
@pytest.mark.parametrize("klasse", ps.KLASSEN)
def test_matrix_ueber_report_und_beide_verbraucher(lauf, art, stufe, klasse):
    code, report, aufrufe = lauf(stufe, art, klasse)
    erwartet = ps.bindet(klasse, stufe)
    assert len(aufrufe) == ps.PRUEFER_ZAHL[stufe or "schwer"]
    assert code == (gc.EX_NO_GO if erwartet else gc.EX_GO)
    assert all(f["bindend"] is erwartet for f in report["findings"])
    assert all(eskalation._nogo_belegt(f) is erwartet for f in report["findings"])
    assert bool(report["unter_schwelle"]) is not erwartet
    assert bool(gp._plan_gc_werte(report, code)["bindend"]) is erwartet
    assert audit_werten(code, report) is (
        eskalation.Situation.PRUEF_NO_GO if erwartet else eskalation.Situation.GRUEN)


@pytest.mark.parametrize("klasse", ["", " | KLASSE: nicht lesbar"])
def test_fehlende_unlesbare_klasse_ist_laut_kern(lauf, klasse):
    code, report, _ = lauf("leicht", raw="EINWAND: x.py:1 — falsch" + klasse + "\nVERDIKT: NO-GO")
    assert code == gc.EX_NO_GO
    f = report["findings"][0]
    assert f["einwand_klassen"] == [{"klasse": "Kern", "klasse_quelle": "fehlt"}]
    assert f["bindend"] and not f["unter_schwelle"]


def test_nogo_ohne_lesbaren_einwand_bleibt_nogo(lauf):
    code, report, _ = lauf("leicht", raw="VERDIKT: NO-GO")
    assert code == gc.EX_NO_GO and report["findings"][0]["bindend"]
    assert audit_werten(code, report) is eskalation.Situation.PRUEF_NO_GO_UNBELEGT


@pytest.mark.parametrize("einwaende", [[], ["", "  ", None]])
@pytest.mark.parametrize("bindend", [True, False])
def test_plan_nacktes_nogo_bleibt_parser_nogo(lauf, einwaende, bindend):
    code, report, _ = lauf("leicht", "plan", raw="VERDIKT: NO-GO")
    report["findings"][0].update(einwaende=einwaende, bindend=bindend)
    werte = gp._plan_gc_werte(report, code)
    assert werte["bindend"] is None
    assert werte["parser_nogo"] and werte["router_urteil"] == werte["parser_nogo"]
    assert audit_werten(code, report) is eskalation.Situation.PRUEF_NO_GO_UNBELEGT


@pytest.mark.parametrize("bindend", [True, False])
def test_plan_nogo_nur_mit_rohtext_braucht_router_urteil(lauf, bindend):
    begruendung = "scripts/x.py:12 — falsches Ergebnis im Normalbetrieb"
    code, report, _ = lauf("leicht", "plan", raw=begruendung + "\nVERDIKT: NO-GO")
    report["findings"][0]["bindend"] = bindend
    assert report["findings"][0]["einwaende"] == []
    werte = gp._plan_gc_werte(report, code)
    assert werte["bindend"] is None and werte["parser_nogo"] == []
    assert len(werte["router_urteil"]) == 1
    assert begruendung in werte["router_urteil"][0]


@pytest.mark.parametrize("beleg", [
    {"blockers": ["scripts/x.py:12 — falsches Ergebnis im Normalbetrieb"]},
    {"note": "scripts/x.py:12 — falsches Ergebnis im Normalbetrieb"},
    {"raw_output": "scripts/x.py:12 — falsches Ergebnis im Normalbetrieb\nVERDIKT: NO-GO"},
])
def test_nogo_ohne_einwand_haelt_alt_belege_lesbar(lauf, beleg):
    code, report, _ = lauf("leicht", raw="VERDIKT: NO-GO")
    report["findings"][0].update(beleg)
    assert audit_werten(code, report) is eskalation.Situation.PRUEF_NO_GO


@pytest.mark.parametrize("art", ["kontra", "treue", "go_nachpruefung", "go_sichtung", "beispiel"])
def test_andere_arten_effort_akzeptiert_keinen_einzel_slot(art):
    report = {"pruef_art": art, "findings": [{"cli": "claude", "model": SONNET}]}
    assert eskalation._pairing_slots({}, pruef_report=report) == [("claude", SONNET)]
    with pytest.raises(ValueError, match="Pruefer-Slots"):
        eskalation._effort_fuer_alle_slots({}, 1, "hoch", {}, report)


def test_audit_leicht_sperrt_bau_basismodell_alle_zugaenge(lauf):
    code, report, aufrufe = lauf("leicht", bau=GPT)
    assert code == gc.EX_GO
    assert aufrufe == [("claude", SONNET)]
    assert report["pruefer_familien"] == ["anthropic"]


@pytest.mark.parametrize("art", ["kontra", "treue", "go_nachpruefung", "go_sichtung", "beispiel"])
def test_andere_arten_lesen_stufe_nie(monkeypatch, tmp_path, art):
    kandidaten = [dict(cli="claude", model=SONNET, familie="anthropic"),
                  dict(cli="opencode", model=GPT, familie="openai")]
    karte = {(e["cli"], e["model"]): {"freigabe": {"pruefung"}} for e in kandidaten}
    # Keine Tabellen-Lektuere erlaubt: schon ein Lookup wuerde den Test brechen.
    monkeypatch.setattr(ps, "PRUEFER_ZAHL", {})
    paar, _, _ = gc.waehle_pairing("claude", pruef_art=art, pruef_stufe="leicht",
        kandidaten_fn=lambda: kandidaten, karte_fn=lambda: karte,
        freigabe_fn=lambda basis, art: (True, ""),
        rotation_pfad=str(tmp_path / "rotation.json"), melder=lambda _: None)
    assert len(paar) == 2
    assert gc.assert_pairing_fremd("claude", paar, pruef_art=art,
        pruef_stufe="leicht", karte_fn=lambda: karte,
        freigabe_fn=lambda basis, art: (True, ""))[0]
    prompt = gc.prompt_mit_format("Stoff", art)
    assert gc.PROMPT_EINWAND_KLASSEN not in prompt
    assert prompt.endswith(gc.PROMPT_FORMAT_BLOCK)


def test_prompt_fingerabdruck_gleicher_text_alle_stufen(lauf):
    for art in ("plan", "audit"):
        texte = []
        for stufe in ps.STUFEN:
            _, report, _ = lauf(stufe, art)
            assert report["pruef_stufe"] == stufe
            # Jede Papierkopie hat einen eigenen Wegwerf-Pfad; nur diese
            # Lauf-Identitaet normalisieren, nicht den fachlichen Prompt.
            normalisiert = []
            for text in lauf.texte:
                for fassung in report["papier_fassungen"]:
                    text = text.replace(fassung["lauf_pfad"], fassung["original_pfad"])
                normalisiert.append(text)
            texte.append(tuple(set(normalisiert)))
        assert len(set(texte)) == 1
        assert gc.PROMPT_EINWAND_KLASSEN in texte[0][0]
        assert gc.vorlagen_text(art) == "".join(gc._vorlagen_bloecke(art))


def test_ticket_zeile_transportiert_bilanz_aus_echtem_report(lauf, monkeypatch, tmp_path):
    _, report, _ = lauf("leicht")
    log = tmp_path / "lauf.log"
    log.write_text("[LAUF-ZUSATZ] unter_schwelle=" + json.dumps(report["unter_schwelle"]), encoding="utf-8")
    zusatz = gs._lauf_zusatz_im_log(log)
    assert zusatz["unter_schwelle"] == report["unter_schwelle"]
    import ticket_sitzung
    texte = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("2596", "ticket-2596"))
    monkeypatch.setattr(ticket_sitzung, "_gh", lambda *a: texte.append(a[-1]))
    gs._lauf_zeile_schreiben("2596", "testlauf", 0, io.StringIO(),
                             hinweis_teilende=True, zusatz=zusatz)
    assert len(texte) == 1
    for e in report["unter_schwelle"]:
        assert "{einwand} · {klasse} · {grund}".format(**e) in texte[0]


def test_buch_leicht_reset_und_unveraenderte_markenzaehlung(lauf, tmp_path):
    code, report, _ = lauf("leicht", "plan")
    papier = tmp_path / "plan.md"
    buch = pr.Buch("plan", [papier], papier, "zweiter-lauf", "",
                   orte=(tmp_path, tmp_path / "buch"), stufe="leicht")
    assert buch.zustand["hashes"] == set()  # Ein Platz mit nicht bindendem NO-GO reicht.
    buch.beenden(code, report["findings"])
    assert buch.eintrag["klassen"] == {"EINWAND": 1, "HINWEIS": 0}
    assert buch.eintrag["alle_go"]


@pytest.mark.parametrize("art", ["plan", "audit"])
def test_graph_knoten_reicht_stufe_weiter_und_sichert_spur(lauf, monkeypatch, tmp_path, art):
    code, report, _ = lauf("leicht", art)
    argv = []

    def prozess(cmd, **kw):
        argv.append(cmd)
        return SimpleNamespace(returncode=code, stdout=json.dumps(report), stderr="")

    monkeypatch.setattr(gp.subprocess, "run", prozess)
    state = dict(welle_id="TEST-w3", native="claude", pruef_stufe="leicht",
                 workspace_root=str(tmp_path), prompt_file=str(tmp_path / "plan.md"),
                 plan_docs=["plan.md"], vorfeld_tor_scharf=True)
    if art == "plan":
        out = gp.gegencheck_node(state)
        assert out["plan_gc_report"]["laeufe"][0]["pruefer_anzahl"] == 1
        assert out.get("plan_gc_bindend") is None
        assert out["plan_gc_router_urteil"] == []
    else:
        out = gp.pruefen_node(state)
        assert out["pruefen_returncode"] == 0
        assert out["pruefen_verdict"] == "GO"
        assert gp._hinweise_ungesichtet({**state, **out})
        assert not gp._hinweise_unlesbar({**state, **out})
    assert out["unter_schwelle"] == report["unter_schwelle"]
    pruefaufrufe = [cmd for cmd in argv if str(gp.GEGENCHECK_SCRIPT) in cmd]
    assert len(pruefaufrufe) == 1
    cmd = pruefaufrufe[0]
    assert cmd[cmd.index("--pruef-stufe") + 1] == "leicht"
    assert cmd[cmd.index("--pruef-art") + 1] == art


def test_gemischte_klassen_ein_bindender_einwand_genuegt(lauf):
    code, report, _ = lauf("leicht", raw=(
        "EINWAND: x.py:1 — Detail fehlt | KLASSE: Lücke\n"
        "EINWAND: x.py:2 — falsch | KLASSE: Kern\nVERDIKT: NO-GO"))
    assert code == gc.EX_NO_GO
    assert report["findings"][0]["bindend"]
    assert len(report["unter_schwelle"]) == 1
    assert audit_werten(code, report) is eskalation.Situation.PRUEF_NO_GO
    assert gp._plan_gc_werte(report, code)["bindend"]


@pytest.mark.parametrize("art", ["plan", "audit"])
def test_ersatz_ein_pruefer_sperrt_autor_bzw_bau(art):
    karte = {("claude", SONNET): {"freigabe": {"pruefung"}, "basismodell": "s"},
             ("opencode", GPT): {"freigabe": {"pruefung"}, "basismodell": "g"},
             ("opencode", LUNA): {"freigabe": {"pruefung"}, "basismodell": "g"}}
    ausgefallen = dict(cli="opencode", model="altes-modell", adapter_exit=1,
                       returncode=1, verdict=None, strukturierter_fehler=True,
                       strukturierter_fehler_art="provider",
                       strukturierter_fehler_text="Your plan does not yet include access to this model")
    reserve = [dict(cli=c, model=m, familie=gc.familie(m)) for c, m in karte]
    if art == "audit":
        reserve.reverse()  # Beide Zugaenge des Bau-Modells zuerst.
    aufrufe = []

    def runde(pairing, efforts, nr, positions):
        aufrufe.extend(pairing)
        return [dict(cli=c, model=m, adapter_exit=0, returncode=0,
                     raw_output="VERDIKT: GO", error="") for c, m in pairing]

    findings, verworfen, historie = gc._ersatz_kette(
        "claude", [("opencode", "altes-modell")], [None], [ausgefallen], reserve,
        runde, SimpleNamespace(pruef_art=art, pruef_stufe="leicht", effort=None,
                               bau_modell=GPT if art == "audit" else None,
                               _karte_fn=lambda: karte,
                               _freigabe_fn=lambda basis, art: (True, "")), melder=lambda _: None)
    assert len(aufrufe) == len(findings) == 1
    assert aufrufe[0][1] == (GPT if art == "plan" else SONNET)
    assert len(verworfen) == len(historie) == 1
    assert findings[0]["verdict"] == "GO"
