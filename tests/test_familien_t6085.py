"""Halte-Tafel-Schalter `familien` (Ticket #6085). Alle Aussengrenzen sind Attrappen: kein echtes gh, kein Modell.

Die gh-Attrappe sitzt am Prozess-Aufruf unter `halte_tafel._gh`, damit auch die Erkennung der Lesefehler laeuft.
"""
import contextlib
import io
import json
import subprocess
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import audit_code_review  # noqa: E402
import eskalation as es  # noqa: E402
import gegencheck as gc  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402
import graph_starter  # noqa: E402
import halte_tafel as ht  # noqa: E402
import kontingent_stand  # noqa: E402
import model_registry as mr  # noqa: E402
import uebergabe_graph  # noqa: E402

TERRA = "openai/gpt-6.1-terra"
SOL = "openai/gpt-6.1-sol"
DSF = "opencode-go/deepseek-v4.1-flash"
SONNET = "claude-sonnet-5-6"
OPUS = "claude-opus-5-6"
TAFEL, TICKET = "1894", "6085"


class GhWelt:
    """Attrappe des gh-Prozesses. `tafel`/`ticket`: Liste der Kommentar-Texte oder eine Stoerung."""

    def __init__(self, monkeypatch):
        self.tickets = {TAFEL: [], TICKET: []}
        self.aufrufe = []
        monkeypatch.setenv("KS_GH_BIN", "gh-attrappe")
        monkeypatch.delenv(ht.TAFEL_ENV, raising=False)
        monkeypatch.setattr(ht, "subprocess", types.SimpleNamespace(
            run=self.run, TimeoutExpired=subprocess.TimeoutExpired))

    def alle(self, stoerung):
        self.tickets = {TAFEL: stoerung, TICKET: stoerung}

    def run(self, argv, **kw):
        self.aufrufe.append(argv)
        url = argv[2]
        nr = url.split("/issues/")[1].split("/")[0]
        wert = self.tickets.get(nr, [])
        if not isinstance(wert, list):
            if wert == "zeit":
                raise subprocess.TimeoutExpired(argv, kw["timeout"])
            if wert == "fehlt":
                raise FileNotFoundError("gh")
            if wert == "os":
                raise PermissionError("gesperrt")
            rc, meldung = {"404": (1, "gh: Not Found (HTTP 404)"), "exit4": (4, "gh auth login"),
                           "401": (1, "Bad credentials (HTTP 401)"), "403": (1, "Forbidden (HTTP 403)"),
                           "500": (1, "Server Error (HTTP 502)")}[wert]
            return types.SimpleNamespace(returncode=rc, stdout="", stderr=meldung)
        if "/comments" in url:
            daten = [{"id": i, "node_id": "n%d" % i, "created_at": "2026-12-30T00:00:%02dZ" % i,
                      "html_url": "u%d" % i, "body": text, "user": {"login": "x"}}
                     for i, text in enumerate(wert, 1)]
        else:
            daten = {"comments": len(wert), "body": ""}
        return types.SimpleNamespace(returncode=0, stdout=json.dumps(daten), stderr="")


@pytest.fixture
def welt(monkeypatch):
    return GhWelt(monkeypatch)


def _karte(*kandidaten):
    return {(c, m): {"freigabe": frozenset({"pruefung"}), "basismodell": m} for c, m in kandidaten}


@pytest.fixture
def lauf(monkeypatch, tmp_path):
    """`cmd_check` mit Attrappen -> (exit, report, aufrufe, stderr)."""
    import pruef_freigabe
    import pruefer_rotation
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))
    monkeypatch.setattr(mr, "pruefe_modellname", lambda cli, model: (True, ""))
    monkeypatch.setattr(mr, "familien_drift", lambda namen=None, **kw: {})
    monkeypatch.setattr(mr, "zen_reserve_kandidaten", lambda *a, **k: [])
    monkeypatch.setattr(gc, "_ausfall_akten", lambda *a, **k: None)

    class FalschesAudit:
        geheimnis, stoerung = False, ""  # wie AuditLauf: Durchsicht fand statt.
        ergaenzter_auftrag = None  # wie AuditLauf: nichts angehängt.

        def __init__(self, repo, ticket, *a, **k):
            self.daten = {"ticket": ticket}

        def sichern(self, finding, nummer=None):
            pass

        def gegenpruefen(self, findings, auftrag, **kw):
            pass

        def abschliessen(self):
            return {"audit_inventar": {"quellen": {}}, "code_review_funde": [],
                    "code_review": {"status": "nicht anwendbar", "fund_ids": [], "grund": "Probe"}}

    monkeypatch.setattr(audit_code_review, "AuditLauf", FalschesAudit)

    def fahren(kandidaten, pruef_art="kontra", ausfall=(), override=None, karte=None,
               kontingent=(), **extra):
        aufrufe = []

        def adapter(cli, model, prompt_file, timeout, effort=None, popen_fn=None, pid_melder=None, **kw):
            aufrufe.append((cli, model))
            if (cli, model) in kontingent:
                return {"cli": cli, "model": model, "adapter_exit": 1, "raw_output": "", "returncode": 1,
                        "error": "x", "abbruch_grund": "kontingent_erschoepft", "strukturierter_fehler": True,
                        "strukturierter_fehler_art": "provider",
                        "strukturierter_fehler_text": "You've hit your usage limit"}
            if model in ausfall:
                return {"cli": cli, "model": model, "adapter_exit": 1, "raw_output": "", "returncode": 1,
                        "error": "x", "strukturierter_fehler": True, "strukturierter_fehler_art": "provider",
                        "strukturierter_fehler_text": "Your plan does not yet include access to this model"}
            return {"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                    "raw_output": "VERDIKT: GO\n", "error": "", "run_status": "ok"}

        monkeypatch.setattr(gc, "run_adapter", adapter)
        prompt = tmp_path / "prompt.md"
        prompt.write_text("Pruefe.\n", encoding="utf-8")
        karte = karte or _karte(*kandidaten)
        args = types.SimpleNamespace(
            native="claude", prompt_file=str(prompt), effort=None, timeout=0, pruef_art=pruef_art,
            pruefer_override=override, audit_ticket=TICKET, audit_plan_doc=[str(_REPO / "AGENTS.md")],
            _karte_fn=lambda: karte, _drift_namen=[],
            _kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in kandidaten], **extra)
        aus, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(err):
            code = gc.cmd_check(args)
        bericht = json.loads(aus.getvalue()) if aus.getvalue().strip() else None
        return code, bericht, aufrufe, err.getvalue()

    return fahren


EINE_FAMILIE = (("opencode", TERRA), ("opencode", SOL))
ZWEI_FAMILIEN = (("opencode", TERRA), ("opencode", DSF))
HINWEIS = "[gegencheck] Prüfermangel:"


def _arten(bericht):
    return [p["art"] for p in bericht["familien_gelockert"]["plaetze"]]


def test_beispiel_1_an_mit_mangel(welt, lauf):
    code, bericht, aufrufe, err = lauf(EINE_FAMILIE, pruef_art="audit", bau_modell=SONNET)
    assert code == gc.EX_RUN_ERROR and aufrufe == []
    assert err.count(HINWEIS) == 1, err
    assert "setzen --ticket 6085 familien=aus --wortlaut" in err
    assert "halte_tafel.py setzen familien=aus --wortlaut" in err
    assert "familien_gelockert" not in bericht and bericht["familien_hinweis"].startswith(HINWEIS)


def test_beispiel_2_aus_mit_mangel(welt, lauf):
    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    code, bericht, aufrufe, err = lauf(EINE_FAMILIE)
    assert code == gc.EX_GO, err
    assert sorted(aufrufe) == sorted(EINE_FAMILIE)
    assert _arten(bericht) == ["gleiche Familie"]
    assert bericht["familien_gelockert"]["herkunft"] == "Tafel"
    assert "gleiche Familie" in err and HINWEIS not in err


def test_beispiel_3_aus_nur_ein_modell(welt, lauf):
    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    code, bericht, aufrufe, err = lauf((("opencode", TERRA),), pruef_art="audit", bau_modell=TERRA)
    assert code == gc.EX_GO, err
    assert aufrufe == [("opencode", TERRA)] * 2
    assert [f["verdict"] for f in bericht["findings"]] == ["GO", "GO"]
    assert _arten(bericht) == ["Bau-Modell", "Bau-Modell"]


def test_beispiel_4_genug_familien(welt, lauf):
    code, bericht, aufrufe, err = lauf(ZWEI_FAMILIEN)
    assert code == gc.EX_GO and len(aufrufe) == 2
    assert welt.aufrufe == []
    assert "familien_gelockert" not in bericht and "familien_hinweis" not in bericht


def test_beispiel_5_fremde_installation(welt, lauf):
    for stoerung, grund in (("404", "404"), ("exit4", "nicht angemeldet"), ("fehlt", "gh fehlt")):
        welt.alle(stoerung)
        code, bericht, aufrufe, err = lauf(EINE_FAMILIE, pruef_art="plan", welle_id="ticket-6085")
        assert code == gc.EX_GO and len(aufrufe) == 2, (stoerung, err)
        assert bericht["familien_gelockert"]["herkunft"] == "keine eigene Tafel (%s)" % grund
        assert "keine eigene Tafel (%s)" % grund in err


def test_beispiel_6_lesefehler(welt, lauf):
    for stoerung in ("zeit", "401", "403", "500", "os"):
        welt.alle(stoerung)
        code, _bericht, aufrufe, err = lauf(EINE_FAMILIE, welle_id="ticket-6085")
        assert code == gc.EX_RUN_ERROR and aufrufe == [], (stoerung, err)
        assert err.count(HINWEIS) == 1, (stoerung, err)


def test_beispiel_7_ausfall_im_lauf(welt, lauf):
    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    code, bericht, aufrufe, err = lauf(ZWEI_FAMILIEN, ausfall=(DSF,))
    assert code == gc.EX_GO, err
    assert aufrufe.count(("opencode", DSF)) == 1 and aufrufe.count(("opencode", TERRA)) == 2
    assert [f["model"] for f in bericht["findings"]] == [TERRA, TERRA]
    assert _arten(bericht) == ["frischer Lauf"]


def test_setzen_und_journal_ohne_semi(welt):
    befehl = ["setzen", "familien=semi", "--wortlaut", "x", "--fundort", "Chat", "--dry-run"]
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert ht.main(befehl) == 2
    assert "gueltig: an, aus" in err.getvalue()
    with contextlib.redirect_stdout(io.StringIO()):
        for stellung in ("an", "aus"):
            befehl[1] = "familien=" + stellung
            assert ht.main(befehl) == 0
    stand, meldungen = ht.journal_lesen([{"createdAt": "2026-12-30", "body": "Halte-Tafel: familien=semi"}])
    assert stand == {} and len(meldungen) == 1
    stand, meldungen = ht.journal_lesen([{"createdAt": "2026-12-30", "body": "Halte-Tafel: familien=aus"}])
    assert stand == {"familien": "aus"} and meldungen == []
    assert welt.aufrufe == []


def test_familien_ist_kein_halt(welt):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        rc = ht.protokoll_schreiben("6085", "familien", "aus", "f", "w", "g", "r", ht.GEGENCHECK_ENTFAELLT)
    assert rc == 2 and "kein Halt" in err.getvalue() and welt.aufrufe == []
    assert "familien" in ht.SCHLUESSEL and "familien" not in ht.HALTE_SCHLUESSEL
    journal = [{"createdAt": "1", "body": "Halte-Tafel: h4=aus"},
               {"createdAt": "2", "body": "Halte-Tafel: familien=aus"},
               {"createdAt": "3", "body": "Halte-Tafel: familien=quatsch"}]
    assert ht._juengster_stand(journal, "9") == {"h4": ("ok", "aus")}
    daten = {"comments": journal[:2]}
    erg, meldungen = ht.wirksam({"comments": []}, daten)
    assert erg["familien"] == ("aus", "Tafel")
    assert "familien" in ht.tafel_zeile(erg, meldungen, daten, None).split("aus: ")[1]


def test_doppeltes_modell_zaehlt_zweimal(monkeypatch, tmp_path):
    (tmp_path / "plan.md").write_text("# Plan\n", encoding="utf-8")
    befund = {"cli": "opencode", "model": TERRA, "adapter_exit": 0, "returncode": 0, "verdict": "GO",
              "blockers": [], "raw_output": "VERDIKT: GO", "note": ""}
    report = {"findings": [befund, dict(befund)], "exit_verdict": "GO", "exit_code": 0}

    def ein_lauf(cmd):
        return (types.SimpleNamespace(returncode=0, stdout="", stderr=""), report,
                gp._plan_gc_werte(report, 0))

    monkeypatch.setattr(gp, "_plan_gc_lauf", ein_lauf)
    monkeypatch.setattr(gp, "plan_wurzel", lambda state: str(tmp_path))
    out = gp.gegencheck_node({"vorfeld_tor_scharf": True, "plan_docs": ["plan.md"], "native": "claude",
                              "welle_id": "TEST-familien"})
    assert [l["pruefer_anzahl"] for l in out["plan_gc_report"]["laeufe"]] == [2]


def test_audit_quelle_ausfall_bleibt(monkeypatch, tmp_path):
    status = iter(("ausfall", "erfolgreich"))

    def quelle(repo, daten, finding, nummer):
        q = {"status": next(status), "bericht": nummer + ".md", "fund_ids": [nummer]}
        if q["status"] == "ausfall":
            q.update(grund="weg", akte="akte")
        return "opencode/" + TERRA, q

    monkeypatch.setattr(audit_code_review, "fremde_quelle", quelle)
    a = audit_code_review.AuditLauf.__new__(audit_code_review.AuditLauf)
    a.repo, a.daten, a.urteile, a.nummer = tmp_path, {"quellen": {}}, [], 0
    a._sichern, a.kennungen = lambda: None, {}
    # __new__ umgeht __init__: den Versuchsspeicher und die schon von
    # fremde_quelle verlangte Modellkennung in der Attrappe mitliefern.
    a.versuch_urteile = {}
    a.sichern({"cli": "opencode", "model": TERRA, "verdict": None,
               "einwaende": [], "hinweise": []}, nummer="r0-s0-v0")
    a.sichern({"cli": "opencode", "model": TERRA, "verdict": "GO",
               "einwaende": [], "hinweise": []}, nummer="r0-s1-v0")
    q = a.daten["quellen"]["opencode/" + TERRA]
    assert (q["status"], q["grund"], q["akte"]) == ("ausfall", "weg", "akte")
    assert q["fund_ids"] == ["r0-s0-v0", "r0-s1-v0"]


def test_eskalation_wechsel_familien(welt, monkeypatch):
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda native, **kw: [
        {"cli": "opencode", "model": SOL, "familie": "openai"}])

    def befund(model, cli="opencode", **kw):
        return dict({"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0, "verdict": "GO",
                     "blockers": [], "stderr_tail": "", "raw_output": ""}, **kw)

    report = {"exit_code": 1, "findings": [
        befund(SONNET, cli="claude", adapter_exit=1, verdict=None), befund(SOL)]}
    state = {"welle_id": "ticket-6085", "set_id": "ticket-6085", "native": "claude", "build_returncode": 0,
             "stufe": 1, "versuche_infra": 1, "lauf_start_ts": 1000.0, "eskalation_aktiv": True}
    state["fingerprint_historie"] = [es.fingerprint(es.Situation.PRUEF_INFRA_SONST, state, report)]

    mit_an = es.entscheide(state, report, "pruefung", jetzt=1001.0)
    assert mit_an.abbruch and HINWEIS in mit_an.grund, mit_an.grund
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    mit_aus = es.entscheide(state, report, "pruefung", jetzt=1001.0)
    assert not mit_aus.abbruch, mit_aus.grund
    assert mit_aus.pruefer_override == [(0, "opencode", SOL)]


def test_override_vorflug_familien(welt, monkeypatch):
    karte = _karte(("claude", SONNET), ("claude", OPUS))
    monkeypatch.setattr(gc, "_pruefkarte", lambda karte_fn=None: karte)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda cli, model: (True, ""))
    args = types.SimpleNamespace(pruefer_override=["0=claude:" + SONNET, "1=claude:" + OPUS],
                                 fortsetzen=None, welle_id="ticket-6085", set_id="ticket-6085")
    assert "ZWEI verschiedene Familien" in graph_starter._vorflug_pruefer_override(args, None)
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    assert graph_starter._vorflug_pruefer_override(args, None) is None


def test_uebergabe_marke_gleiche_familie():
    frueher = {"findings": [{"cli": "opencode", "model": TERRA}, {"cli": "opencode", "model": SOL}],
               "familien_gelockert": {"plaetze": [{"platz": 1, "modell": "opencode/" + SOL,
                                                   "art": "gleiche Familie"}], "herkunft": "Tafel"}}
    state = {"audit_modelle": uebergabe_graph.modelle_fortschreiben([], frueher),
             "pruefen_report": {"findings": [{"cli": "claude", "model": SONNET}]},
             "kontra_report": {"gegencheck": {"findings": [{"cli": "claude", "model": SONNET}]}}}
    rollen = uebergabe_graph._rollen(state)
    assert rollen["Audit"].endswith("gleiche Familie (familien=aus)"), rollen
    assert "gleiche Familie" not in rollen["Kontra"]


def test_ticket_zeile_vor_grundstellung(welt):
    welt.tickets = {TAFEL: "404", TICKET: ["Halte-Tafel: familien=an"]}
    assert ht.familien_stellung(TICKET)[:2] == ("an", "Ticket")
    welt.alle("404")
    assert ht.familien_stellung(TICKET)[:2] == ("aus", "keine eigene Tafel (404)")
    welt.tickets = {TAFEL: ["Halte-Tafel: familien=aus"], TICKET: "404"}
    assert ht.familien_stellung(TICKET)[:2] == ("an", "Grundstellung")


def test_tafel_zeile_ohne_tafel(welt, monkeypatch):
    import ablage_zustand
    import ticket_sitzung

    def zeile():
        tafel, grund = ht.tafel_lesen()
        ticket, ticket_grund = ht.ticket_lesen(TICKET)
        erg, meldungen = ht.wirksam(ticket, tafel, ticket_grund, grund)
        return ht.tafel_zeile(erg, meldungen, tafel, grund), grund

    welt.alle("404")
    text, grund = zeile()
    assert text == "Halte-Tafel: nicht lesbar, alle Halte an (%s), familien: aus (keine eigene Tafel)" % grund
    welt.alle("zeit")
    text, grund = zeile()
    assert text == "Halte-Tafel: nicht lesbar, alle an (%s)" % grund
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    text, grund = zeile()
    assert text == "Halte-Tafel: nicht lesbar, alle Halte an (%s), familien: aus (Ticket)" % grund

    # `wieder` haengt Ablage-Hinweise an den Grund; die Art des Lesefehlers bleibt erhalten.
    welt.alle("404")
    monkeypatch.delenv("KS_WIEDER_OHNE_ZWISCHENSPEICHER", raising=False)
    monkeypatch.setattr(ablage_zustand, "aendere",
                        lambda name, fn, melder, timeout: melder("Schloss belegt"))
    daten, grund = ticket_sitzung._wieder_tafel_lesen(True)
    assert daten is None and "Schloss" in grund
    assert ht.wirksam({"comments": []}, None, None, grund)[0]["familien"][0] == "aus"


PLATZ = SOL + "-platz"


def test_auffuellen_achtet_konto_sperre(welt, lauf, monkeypatch):
    monkeypatch.setattr(gc, "konto", lambda model, cli=None: cli)  # Konto je Zugang
    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    zweiter = ("pi", TERRA)  # anderer Zugang desselben Modells
    code, bericht, aufrufe, err = lauf(
        (*EINE_FAMILIE, zweiter), kontingent=(("opencode", SOL),),
        override=["0=opencode:" + TERRA, "1=opencode:" + SOL])
    assert code == gc.EX_GO, err
    assert aufrufe.count(("opencode", TERRA)) == 1 and zweiter in aufrufe, aufrufe
    assert [f["cli"] for f in bericht["findings"]] == ["opencode", "pi"]


def test_registry_ausfall_bleibt_abbruch(welt, lauf, monkeypatch):
    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    code, bericht, aufrufe, err = lauf(
        (), karte=_karte(*EINE_FAMILIE), override=["0=opencode:" + TERRA, "1=opencode:" + SOL])
    assert code == gc.EX_RUN_ERROR and aufrufe == [], err
    assert welt.aufrufe == [] and HINWEIS not in err
    assert "familien_hinweis" not in bericht and "familien_gelockert" not in bericht

    # Leere Liste beim Pruefer-Wechsel: dieselbe Regel.
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda native, **kw: [])
    entscheidung = es.entscheide(*_wechsel_lage((SONNET, "claude", 1), (SOL, "opencode", 0)),
                                 "pruefung", jetzt=1001.0)
    assert entscheidung.abbruch and entscheidung.pruefer_override == [], entscheidung.grund
    assert welt.aufrufe == []


def test_override_startname_beim_auffuellen(welt, lauf, monkeypatch):
    monkeypatch.setattr(mr, "startname", lambda model, aufgabe=None:  # #6084: Startname je Aufgabe
                        SOL if (model, aufgabe) == (PLATZ, "pruefung") else model)
    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    code, _bericht, aufrufe, err = lauf(
        EINE_FAMILIE, karte=_karte(*EINE_FAMILIE, ("opencode", PLATZ)),
        override=["0=opencode:" + TERRA, "1=opencode:" + PLATZ])
    assert code == gc.EX_GO, err
    assert sorted(aufrufe) == sorted(EINE_FAMILIE)


def test_override_falscher_name_bleibt_fehler(welt, lauf, monkeypatch):
    falsch = "openai/gpt-6.1-tippfehler"
    monkeypatch.setattr(mr, "pruefe_modellname",
                        lambda cli, model: (model != falsch, "unbekannter Name"))
    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    code, _bericht, aufrufe, err = lauf(
        EINE_FAMILIE, karte=_karte(*EINE_FAMILIE, ("opencode", falsch)),
        override=["1=opencode:" + falsch])
    assert code == gc.EX_RUN_ERROR and aufrufe == [], err
    assert "FEHLER (Modellname)" in err


def _wechsel_lage(*pruefer):
    """(state, report) vor dem Pruefer-Wechsel; `pruefer`: (modell, cli, adapter_exit)."""
    findings = [{"cli": cli, "model": model, "adapter_exit": rc, "returncode": 0,
                 "verdict": None if rc else "GO", "blockers": [], "stderr_tail": "", "raw_output": ""}
                for model, cli, rc in pruefer]
    report = {"exit_code": 1, "findings": findings}
    state = {"welle_id": "ticket-6085", "set_id": "ticket-6085", "native": "claude", "build_returncode": 0,
             "stufe": 1, "versuche_infra": 1, "lauf_start_ts": 1000.0, "eskalation_aktiv": True}
    state["fingerprint_historie"] = [es.fingerprint(es.Situation.PRUEF_INFRA_SONST, state, report)]
    return state, report


def test_eskalation_sperrt_alle_ausgefallenen(welt, monkeypatch):
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda native, **kw: [
        {"cli": "opencode", "model": SOL, "familie": "openai"}])
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    entscheidung = es.entscheide(*_wechsel_lage((SONNET, "claude", 1), (SOL, "opencode", 1)),
                                 "pruefung", jetzt=1001.0)
    assert entscheidung.abbruch and entscheidung.pruefer_override == [], entscheidung.grund


def test_audit_an_bericht_traegt_hinweis(welt, lauf):
    code, bericht, aufrufe, err = lauf(
        (("claude", OPUS),), pruef_art="audit", bau_modell=SONNET, pruef_stufe="leicht",
        override=["0=claude:" + OPUS])
    assert code == gc.EX_RUN_ERROR and aufrufe == [], err
    assert bericht is not None and bericht["familien_hinweis"].startswith(HINWEIS), err


def test_plan_gc_reicht_ticket_kennung_durch(monkeypatch, tmp_path):
    import test_graph_beispiel_kette as kette
    befehle = []

    def plan_lauf(cmd):
        befehle.append(cmd)
        report = {"findings": [], "exit_verdict": "LAUF-FEHLER", "exit_code": 1}
        return (types.SimpleNamespace(returncode=1, stdout="", stderr=""), report,
                gp._plan_gc_werte(report, 1))

    (tmp_path / "plan.md").write_text("# Plan\n", encoding="utf-8")
    with monkeypatch.context() as m:
        m.setattr(gp, "_plan_gc_lauf", plan_lauf)
        m.setattr(gp, "plan_wurzel", lambda state: str(tmp_path))
        gp.gegencheck_node({"vorfeld_tor_scharf": True, "plan_docs": ["plan.md"], "native": "claude",
                            "welle_id": "TEST-familien", "set_id": "ticket-6085"})

    (tmp_path / "plan" / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    stubs = kette.Stubs(tmp_path, reports=[kette.GO_GO])
    kette._lauf(monkeypatch, tmp_path, stubs, set_id="ticket-6085")
    befehle.append(stubs.calls[-1][1])

    assert {c[c.index("--pruef-art") + 1] for c in befehle} == {"plan", "beispiel"}
    for cmd in befehle:
        assert cmd[cmd.index("--set-id") + 1] == "ticket-6085", cmd
        assert "--welle-id" not in cmd


def test_nach_gelockerter_runde_gilt_nur_der_aufrufer(monkeypatch):
    paare = [("opencode", SOL), ("opencode", TERRA)]
    karte = _karte(*paare)
    report = {"findings": [dict(cli=c, model=m, adapter_exit=0, returncode=0, verdict="NO-GO")
                           for c, m in paare],
              "familien_gelockert": {"herkunft": "Tafel",
                                     "plaetze": gc.familien_arten("claude", paare, karte)}}
    befehle = []

    def pruef_lauf(cmd, *a, **kw):
        befehle.append(cmd)
        return types.SimpleNamespace(returncode=2, stdout=json.dumps(report), stderr="")

    monkeypatch.setattr(gp.subprocess, "run", pruef_lauf)
    aufrufer = {"pruefer_override": [(1, "opencode", TERRA)], "effort_override": []}
    state = {"welle_id": "TEST-familien", "set_id": "ticket-6085", "native": "claude",
             "build_model": "some-model", "prompt_file": str(_REPO / "AGENTS.md"),
             "aufrufer_vorgaben": aufrufer,
             # Platz 0 und die Denkstufe hat die Eskalation gesetzt.
             "pruefer_override": [(0, "opencode", SOL), (1, "opencode", TERRA)],
             "effort_override": [(0, "high")]}
    neu = gp.pruefen_node(state)
    assert neu["pruefer_paar_fest"] == []
    assert neu["pruefer_override"] == aufrufer["pruefer_override"]
    assert neu["effort_override"] == []
    gp.pruefen_node(dict(state, **neu))
    assert [w for w in befehle[-1] if w.startswith(("0=", "1="))] == ["1=opencode:" + TERRA]

    # Alter Faden ohne das Feld: wie auf main.
    del state["aufrufer_vorgaben"]
    alt = gp.pruefen_node(state)
    assert "pruefer_override" not in alt and "effort_override" not in alt
    assert [s for s, _c, _m in alt["pruefer_paar_fest"]] == [0, 1]


class _Faden:
    """Attrappe des kompilierten Graphen beim Fortsetzen."""

    def __init__(self):
        self.eingaben = []

    def stream(self, eingabe, config=None, stream_mode=None, **kw):
        self.eingaben.append(eingabe)
        yield {"welle_id": "W-6085-1"}

    def get_state(self, config):
        return types.SimpleNamespace(next=())


def _fortsetzen(monkeypatch, tmp_path, faden_werte, **eingabe):
    """`gp.run(fortsetzen=...)` mit Attrappen -> (Ergebnis, nachgezogene Faden-Felder | None)."""
    faden = _Faden()
    monkeypatch.setattr(gp, "build_graph", lambda checkpoint_db=None: faden)
    monkeypatch.setattr(gp, "_fortsetzen_stand", lambda c, cfg: (
        None, "dynamisch", "antwort_halt_node", dict(faden_werte, steuer_profil_name="standard")))
    monkeypatch.setattr(gp, "lade_steuer_profil", lambda name=None, pfad=None: {
        "name": "standard", "bezeichnung": "x", "halte_vor": [], "halte_nach": []})
    monkeypatch.setattr(gp, "lade_stations_profil", lambda pfad=None: None)
    monkeypatch.setattr(gp, "erstwahl", lambda rolle, profil: None)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    for name in ("pruefe_schalter_invarianten", "pruefe_ticket_zweig", "_check_test_gate"):
        monkeypatch.setattr(gp, name, lambda s: (True, None))
    monkeypatch.setattr(gp._telemetrie, "mit_telemetrie", lambda config, *a, **k: config)
    monkeypatch.setattr(gp._telemetrie, "lauf_ende", lambda *a, **k: None)
    monkeypatch.setattr(gp._telemetrie, "flush", lambda: None)
    erg = gp.run(dict({"welle_id": "W-6085-1", "workspace_root": str(tmp_path)}, **eingabe),
                 fortsetzen="go")
    return erg, dict(faden.eingaben[0].update) if faden.eingaben else None


def test_fortsetzen_liest_ticket_zeile(welt, monkeypatch, tmp_path):
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    pins = [(0, "claude", SONNET), (1, "claude", OPUS)]
    for faden, eingabe in (({"set_id": "ticket-6085"}, {}), ({}, {"set_id": "ticket-6085"})):
        erg, werte = _fortsetzen(monkeypatch, tmp_path, faden, pruefer_override=pins, **eingabe)
        assert not erg.get("bau_go_block_grund") and werte is not None, (faden, eingabe, erg)


def test_kontra_treue_reichen_ticket_kennung_durch(monkeypatch, tmp_path):
    import test_graph_treue_beispiele as treue
    befehle = []

    def lauf_attrappe(cmd, *a, **kw):
        befehle.append([str(c) for c in cmd])
        return types.SimpleNamespace(returncode=1, stdout="", stderr="")

    st = treue._keins_state(tmp_path, "# BAUPLAN\n\n## Ziel-Karte\n\nZiel.\n", welle_id="TEST-familien")
    st["set_id"] = "ticket-6085"
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(gp.subprocess, "run", lauf_attrappe)
    for knoten, verb in ((gp.kontra_node, "run"), (gp.treue_node, "treue")):
        for extra in ({}, {"docwacht_notausgang": "Grund"}):
            befehle.clear()
            knoten(dict(st, **extra))
            aufrufe = [c for c in befehle if str(gp.KONTRA_SCRIPT) in c and verb in c]
            assert aufrufe and all(c.count("--set-id") == 1 for c in aufrufe), befehle
            assert aufrufe[0][aufrufe[0].index("--set-id") + 1] == "ticket-6085"


def test_pruef_kommentar_nennt_beide_urteile():
    import pruef_zeilen

    def befund(verdikt):
        return {"cli": "opencode", "model": TERRA, "adapter_exit": 0, "returncode": 0,
                "verdict": verdikt, "pruefung_id": "p1", "raw_output": "VERDIKT: " + verdikt}

    teil = pruef_zeilen._plan_gc_teil(
        [{"plan_doc": "plan.md", "report": {"findings": [befund("NO-GO"), befund("GO")]}}], None)
    name = "opencode/" + TERRA
    assert teil["urteile"] == [(name, "NO-GO"), (name, "GO")]


def test_eskalation_sperrt_verworfene(welt, monkeypatch):
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda native, **kw: [
        {"cli": "opencode", "model": SOL, "familie": "openai"}])
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    state, report = _wechsel_lage((SONNET, "claude", 1), (TERRA, "opencode", 0))
    report["verworfene_befunde"] = [{"cli": "opencode", "model": SOL, "adapter_exit": 1,
                                     "returncode": 1, "verdict": None}]
    entscheidung = es.entscheide(state, report, "pruefung", jetzt=1001.0)
    assert SOL not in [m for _i, _c, m in entscheidung.pruefer_override or []], entscheidung.grund


def test_eskalation_legt_nur_getauschten_platz_fest(welt, lauf, monkeypatch):
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    with monkeypatch.context() as m:
        m.setattr(gc, "kandidaten_pruefer", lambda native, **kw: [
            {"cli": "opencode", "model": SOL, "familie": "openai"}])
        entscheidung = es.entscheide(*_wechsel_lage((SONNET, "claude", 1), (SOL, "opencode", 0)),
                                     "pruefung", jetzt=1001.0)
    assert entscheidung.pruefer_override == [(0, "opencode", SOL)], entscheidung.grund

    # Der eine Pin reicht: gegencheck fuellt den anderen Platz selbst auf.
    code, bericht, aufrufe, err = lauf(EINE_FAMILIE, override=["0=opencode:" + SOL])
    assert code == gc.EX_GO, err
    assert aufrufe.count(("opencode", SOL)) >= 1 and len(aufrufe) == len(bericht["findings"]) == 2


def test_an_zieht_im_lauf_keine_reserve(welt, lauf, monkeypatch):
    dritte = ("agy", "agy/gemini-4-neon-medium")  # nur in der Zen-Reserve
    monkeypatch.setattr(mr, "zen_reserve_kandidaten",
                        lambda *a, **k: [{"cli": dritte[0], "model": dritte[1]}])
    karte = _karte(*ZWEI_FAMILIEN, dritte)
    start = (dritte[0], mr.startname(dritte[1], aufgabe="pruefung"))
    code, bericht, aufrufe, err = lauf(ZWEI_FAMILIEN, ausfall=(DSF,), karte=karte)
    assert code != gc.EX_GO and start not in aufrufe, err
    assert err.count(HINWEIS) == 1 and bericht["familien_hinweis"].startswith(HINWEIS), err
    assert "familien_gelockert" not in bericht

    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    code, bericht, aufrufe, err = lauf(ZWEI_FAMILIEN, ausfall=(DSF,), karte=karte)
    assert code == gc.EX_GO and aufrufe[-1] == start, err
    assert sorted(f.get("platz", f["model"]) for f in bericht["findings"]) == [dritte[1], TERRA]
    assert "familien_gelockert" not in bericht and HINWEIS not in err


def test_ticket_unlesbar_wackler_ergibt_an(welt):
    import ticket_sitzung

    welt.tickets = {TAFEL: "404", TICKET: "zeit"}
    assert ht.familien_stellung(TICKET)[:2] == ("an", "Grundstellung")

    # Sagt auch die Ticket-Lesung "keine eigene Tafel", bleibt es `aus`, auch ueber `wieder`.
    welt.alle("404")
    daten, grund = ticket_sitzung._wieder_ticket_lesen(TICKET, True)
    assert ht.wirksam(daten, None, grund, ht.tafel_lesen()[1])[0]["familien"][0] == "aus"


def test_ausdrueckliche_kennung_vor_ordner(monkeypatch):
    gesehen = []
    monkeypatch.setattr(gc.lastsicht, "messe_prozessbaum", lambda name: None)
    monkeypatch.setattr(gc, "_auto_set_id", lambda: "ticket-6085")
    monkeypatch.setattr(gc, "_auto_welle_id", lambda: "ticket-6085")
    monkeypatch.setattr(gc, "cmd_check", lambda args: gesehen.append(gc._familien_ticket(args)) or 0)
    basis = ["--native", "claude", "--prompt-file", "x", "--pruef-art", "kontra"]
    for extra in (["--set-id", "ticket-7"], ["--welle-id", "ticket-8"], []):
        gc.main(basis + extra)
    assert gesehen == ["7", "8", "6085"]


# --- Zusammenspiel mit der Kontingent-Vorschau (#5534) -----------------------
FREMD_NUR_RESERVE = ("agy", "agy/gemini-4-neon-medium")
LEER_KANDIDATEN = (("claude", SONNET), ("claude", OPUS), ("opencode", TERRA), ("opencode", DSF))


def _leere_konten(monkeypatch):
    """Die Konten `openai` und `opencode-go` sind laut Stand leer -> Liste der Leser-Aufrufe."""
    jetzt = datetime.now(timezone.utc)
    zeilen = [{"anbieter": anbieter, "fenster": "Woche", "prozent": 100,
               "stand": (jetzt - timedelta(hours=1)).isoformat(),
               "reset": (jetzt + timedelta(hours=18)).isoformat()}
              for anbieter in ("ChatGPT/Codex", "opencode-go")]
    aufrufe = []

    def lesen(**kwargs):
        aufrufe.append(kwargs)
        return {"lesbar": True, "hinweis": "", "konten": [], "anbieter": zeilen, "kurze_fenster": []}

    monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
    monkeypatch.setattr(kontingent_stand, "lesen", lesen)
    return aufrufe


def _reserve_mit_fremder_familie(monkeypatch):
    monkeypatch.setattr(mr, "zen_reserve_kandidaten", lambda *a, **k: [
        {"cli": FREMD_NUR_RESERVE[0], "model": FREMD_NUR_RESERVE[1]}])
    return _karte(*LEER_KANDIDATEN, FREMD_NUR_RESERVE)


def test_leeres_konto_vor_start_aus_fuellt_auf(welt, lauf, monkeypatch):
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    gelesen = _leere_konten(monkeypatch)
    karte = _reserve_mit_fremder_familie(monkeypatch)
    code, bericht, aufrufe, err = lauf(LEER_KANDIDATEN, karte=karte)
    assert code == gc.EX_GO, err
    # Gleiche Familie auf dem nicht leeren Konto; die Reserve bleibt wie auf main unberuehrt.
    assert sorted(aufrufe) == [("claude", OPUS), ("claude", SONNET)], err
    assert _arten(bericht) == ["gleiche Familie"]
    assert len(gelesen) == 1


def test_leeres_konto_vor_start_an_nennt_beides(welt, lauf, monkeypatch):
    gelesen = _leere_konten(monkeypatch)
    karte = _reserve_mit_fremder_familie(monkeypatch)
    code, bericht, aufrufe, err = lauf(LEER_KANDIDATEN, karte=karte)
    assert code == gc.EX_RUN_ERROR and aufrufe == [], err
    assert bericht["nicht_pruefbar"] == "kontingent" and bericht["kontingent_bis"]
    assert bericht["familien_hinweis"].startswith(HINWEIS) and err.count(HINWEIS) == 1, err
    assert len(gelesen) == 1


def test_eskalation_leeres_konto_aus_vor_kontingent_ende(welt, monkeypatch, tmp_path):
    import pruefer_rotation
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    karte = _karte(*LEER_KANDIDATEN)
    monkeypatch.setattr(gc, "_pruefkarte", lambda karte_fn=None: karte)
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: (
        fn() if fn else [dict(cli=c, model=m) for c, m in LEER_KANDIDATEN]))
    gelesen = _leere_konten(monkeypatch)
    lage = _wechsel_lage((TERRA, "opencode", 1), (OPUS, "claude", 0))

    mit_an = es.entscheide(*lage, "pruefung", jetzt=1001.0)
    assert mit_an.abbruch and mit_an.nicht_pruefbar == "kontingent" and mit_an.kontingent_bis
    assert HINWEIS in mit_an.grund, mit_an.grund
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    gelesen.clear()
    mit_aus = es.entscheide(*lage, "pruefung", jetzt=1001.0)
    assert not mit_aus.abbruch, mit_aus.grund
    assert mit_aus.pruefer_override == [(0, "claude", SONNET)], mit_aus.grund
    assert len(gelesen) == 1


# --- Audit-Nachbesserung: zweimal dasselbe Modell, Konto im Lauf leer ----------
def test_gegenpruefung_trennt_zwei_laeufe_desselben_modells(monkeypatch, tmp_path):
    import ticket_sitzung
    import test_audit_code_review as audit_welt

    git = audit_welt._git
    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "plan.md").write_text("# Testplan\n", encoding="utf-8")
    (tmp_path / "code.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("_runtime/\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "basis")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    (tmp_path / "code.py").write_text("x = 2\n", encoding="utf-8")
    git(tmp_path, "commit", "-am", "bau")
    monkeypatch.setattr(audit_code_review, "SKRIPTE", tmp_path / "scripts")
    monkeypatch.setattr(ticket_sitzung, "_audit_kommentare_lesen", lambda ticket: [])
    monkeypatch.setattr(ticket_sitzung, "audit_inventar_sichern", lambda *a: "1")
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: _karte(
        ("opencode", TERRA), ("claude", SONNET), ("claude", audit_code_review.REVIEW_MODELL)))

    roh = "VERDIKT: NO-GO\nEINWAND: code.py:1 - x ist falsch\n"
    befunde = [{"cli": "opencode", "model": TERRA, "adapter_exit": 0, "returncode": 0, "verdict": "NO-GO",
                "raw_output": roh, "einwaende": gc.extract_einwaende(roh),
                "hinweise": gc.extract_hinweise(roh)} for _ in range(2)]
    assert befunde[0]["einwaende"]
    audit = audit_code_review.AuditLauf(tmp_path, "3392", "zwei", ["plan.md"])
    for platz, befund in enumerate(befunde):
        audit.sichern(befund, nummer="r0-s%d-v0" % platz)
        gc.schwelle_anwenden(befund, "leicht")
    # Die Antwort entbindet nur den zweiten Lauf.
    antwort = ("gc-zwei-r0-s1-v0-1 | widerlegt_am_code | code.py:1 | kein Fehler\n"
               "gc-zwei-r0-s1-v0-rest | keine_weiteren | einwaende.md:2 | nichts weiter\n\n(none)")
    echt = audit_code_review.pruefen
    monkeypatch.setattr(audit_code_review, "pruefen", lambda repo, daten, **kw: echt(
        repo, daten, runner=audit_welt._war8_runner(antwort), **kw))
    audit.gegenpruefen(befunde, "# Auftrag\n", stufe="leicht", bau_modell=SONNET)

    assert befunde[0]["bindend"] is True and befunde[1]["bindend"] is False
    liste, wortlaut = (tmp_path / "_runtime" / "audit" / "3392" / "zwei" / "einwaende.md").read_text(
        encoding="utf-8").split("\n\n## Wortlaut der Pr\u00fcfer")
    for platz in (0, 1):
        assert "gc-zwei-r0-s%d-v0-1 | " % platz in liste
        assert "gc-zwei-r0-s%d-v0-rest | " % platz in liste
        assert "### opencode/%s (Slot %d)" % (TERRA, platz) in wortlaut
        assert "Nennt opencode/%s (Slot %d) im Wortlaut" % (TERRA, platz) in liste


def test_konto_im_lauf_leer_zieht_keine_reserve(welt, lauf, monkeypatch):
    karte = _reserve_mit_fremder_familie(monkeypatch)
    leer = (("opencode", DSF),)
    code, bericht, aufrufe, err = lauf(ZWEI_FAMILIEN, karte=karte, kontingent=leer)
    assert code == gc.EX_RUN_ERROR and FREMD_NUR_RESERVE not in aufrufe, err
    assert bericht["nicht_pruefbar"] == "kontingent" and bericht["kontingent_bis"], bericht
    assert err.count(HINWEIS) == 1, err

    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    code, bericht, aufrufe, err = lauf(ZWEI_FAMILIEN, karte=karte, kontingent=leer)
    assert code == gc.EX_GO and FREMD_NUR_RESERVE not in aufrufe, err
    assert _arten(bericht) == ["frischer Lauf"]


# --- Audit-Nachbesserung: leeres Konto, fehlender gh-Ordner -------------------
def test_eskalation_achtet_leeres_konto(welt, monkeypatch):
    # Platz 0: Modell nicht im Abo; der andere Lauf: Konto `openai` leer. Terra haengt daran.
    karte = _karte(("opencode", TERRA), ("opencode", SOL), ("claude", SONNET))
    monkeypatch.setattr(gc, "_pruefkarte", lambda karte_fn=None: karte)
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda native, **kw: [
        {"cli": "opencode", "model": TERRA, "familie": "openai"}])
    welt.tickets[TICKET] = ["Halte-Tafel: familien=aus"]
    state, report = _wechsel_lage((SONNET, "claude", 1), (SOL, "opencode", 0))
    report["verworfene_befunde"] = [{
        "cli": "opencode", "model": SOL, "adapter_exit": 1, "returncode": 1, "verdict": None,
        "abbruch_grund": "kontingent_erschoepft", "strukturierter_fehler": True,
        "strukturierter_fehler_art": "provider",
        "strukturierter_fehler_text": "You've hit your usage limit"}]
    assert gc._ist_ersetzbar(report["verworfene_befunde"][0])[1] == "konto"
    entscheidung = es.entscheide(state, report, "pruefung", jetzt=1001.0)
    assert TERRA not in [m for _i, _c, m in entscheidung.pruefer_override or []], entscheidung.grund


def test_fehlender_gh_ordner_ist_nicht_gh_fehlt(welt, monkeypatch, tmp_path):
    import welle_merge

    welt.alle("fehlt")  # ein fehlender Arbeitsordner meldet sich ebenso mit FileNotFoundError
    monkeypatch.setenv(welle_merge.GH_ORDNER_ENV, str(tmp_path / "weg"))
    assert ht.familien_stellung(TICKET)[:2] == ("an", "Grundstellung")


def test_bau_modell_ohne_basismodell(welt, lauf):
    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    karte = {paar: {"freigabe": frozenset({"pruefung"})} for paar in EINE_FAMILIE}
    code, bericht, aufrufe, err = lauf(EINE_FAMILIE, pruef_art="audit", bau_modell=TERRA, karte=karte)
    assert code == gc.EX_GO, err
    assert aufrufe == [("opencode", SOL)] * 2
    assert _arten(bericht) == ["frischer Lauf"]
    code, bericht, aufrufe, err = lauf((("opencode", TERRA),), pruef_art="audit", bau_modell=TERRA,
                                       karte=karte)
    assert code == gc.EX_GO, err
    assert _arten(bericht) == ["Bau-Modell", "Bau-Modell"]


def test_beispiel_station_nennt_lockerung(monkeypatch, tmp_path, capsys):
    import test_graph_beispiel_kette as beispiele
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    beispiele._plan(tmp_path)

    def gelockert(art):
        return {"herkunft": "Tafel", "plaetze": [{"platz": 1, "modell": "claude/m2", "art": art}]}

    def satz(art):
        return "Gleiche Familie (familien=aus, Tafel): Platz 1 claude/m2: %s" % art

    def besuch(*berichte):
        """Ein Besuch von `beispiel_node`; je Bericht ein Pruef-Versuch: (findings, familien_gelockert)."""
        stub = beispiele.Stubs(tmp_path)
        offen = list(berichte)

        def prozess(cmd, *a, **kw):
            ergebnis = stub(cmd, *a, **kw)
            if "--pruef-art" not in cmd:
                return ergebnis
            findings, lockerung = offen.pop(0)
            daten = {"findings": findings}
            if lockerung:
                daten["familien_gelockert"] = lockerung
            return beispiele._Fertig(0, json.dumps(daten))

        monkeypatch.setattr(gp.subprocess, "run", prozess)
        state = beispiele._state(tmp_path)
        erg = gp.beispiel_node(state)
        assert offen == [], "nicht jeder Versuch gelaufen"
        return erg, gp._beispiel_halt_frage({**state, **erg}), capsys.readouterr().err

    voll = beispiele.GO_GO["findings"]
    erg, frage, err = besuch((voll, None))
    assert erg["beispiel_ausfall_vermerk"] is None and "familien" not in err
    assert "[BEISPIEL] ✅ geprüft von 2 von 2 — Beispiel-Abnahme.\n" in err

    erg, frage, err = besuch((voll, gelockert("gleiche Familie")))
    assert erg["beispiel_ausfall_vermerk"] == frage["ausfall_vermerk"] == satz("gleiche Familie")
    assert satz("gleiche Familie") in err.splitlines()
    assert "geprüft von 2 von 2 — Beispiel-Abnahme. " + satz("gleiche Familie") + "\n" in err

    halb = beispiele.EIN_AUSFALL["findings"]
    erg, _frage, _err = besuch((halb, gelockert("Bau-Modell")), (halb, gelockert("Bau-Modell")))
    vermerk = erg["beispiel_ausfall_vermerk"]
    assert vermerk.count(satz("Bau-Modell")) == 1 and "claude/m2 — " in vermerk
    erg, _frage, _err = besuch((halb, gelockert("Bau-Modell")), (halb, None))
    assert satz("Bau-Modell") in erg["beispiel_ausfall_vermerk"]


def test_an_ruft_die_reserve_nicht_ab(welt, lauf, monkeypatch):
    abrufe = []
    monkeypatch.setattr(gc, "_zen_reserve_default", lambda: abrufe.append(1) or [])
    # `waehle_pairing` zieht die Reserve selbst einmal; alles darueber kommt vom Schalter.
    start = lambda: len(abrufe) - 1

    code, _bericht, aufrufe, err = lauf(EINE_FAMILIE)  # Mangel beim Start
    assert code == gc.EX_RUN_ERROR and aufrufe == [], err
    assert start() == 0 and err.count(HINWEIS) == 1, (abrufe, err)

    abrufe.clear()  # Ersatz im Lauf: die erste Wahl gelingt ohne Reserve
    code, _bericht, _aufrufe, err = lauf(ZWEI_FAMILIEN, ausfall=(DSF,))
    assert code != gc.EX_GO and abrufe == [] and err.count(HINWEIS) == 1, (abrufe, err)

    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    abrufe.clear()
    code, _bericht, _aufrufe, err = lauf(EINE_FAMILIE)
    assert code == gc.EX_GO and start() == 0, (abrufe, err)  # Stand weitergereicht
    abrufe.clear()
    code, _bericht, _aufrufe, err = lauf(ZWEI_FAMILIEN, ausfall=(DSF,))
    assert code == gc.EX_GO and len(abrufe) == 1, (abrufe, err)


def test_festgelegter_pruefer_auf_ungueltigem_platz(welt, lauf):
    welt.tickets[TAFEL] = ["Halte-Tafel: familien=aus"]
    # DSF faellt am Beleg durch: die Wahl bricht dann vor ihrer eigenen Platz-Pruefung ab.
    for gesetzt in (SOL, DSF):
        code, bericht, aufrufe, err = lauf(
            EINE_FAMILIE, pruef_art="plan", pruef_stufe="leicht", override=["1=opencode:" + gesetzt],
            karte=_karte(*EINE_FAMILIE, ("opencode", DSF)),
            _freigabe_fn=lambda basis, art: (basis != DSF, "" if basis != DSF else "kein Beleg"))
        assert code == gc.EX_RUN_ERROR and aufrufe == [] and bericht is None, (gesetzt, err)
        assert "Pruefer-Override ausserhalb der 1 Slots dieser Pruefung" in err
