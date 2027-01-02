"""Ticket 3291: Freigabe und ehrliche Ersatzbilanz, ohne Modell-Aufrufe."""
from types import SimpleNamespace
import json
import subprocess

import pytest
import audit_code_review as cr
import eskalation as es
import gegencheck as gc
import graph_starter as gs
import model_registry as mr
import pruefer_rotation as pr
import ticket_sitzung as ts
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Fixture `check` baut je Test eine echte Git-Welt (git init/commit/update-ref im tmp-Ordner), weil der Audit-Vertrag in gegencheck.cmd_check und ticket_sitzung echte Git-Aufrufe macht; ein Nachbau dieser Git-Aufrufe wuerde den Vertragstest abschwaechen, nicht ihn pruefen. Nur die Git-Systemgrenze laeuft echt (je Aufruf 30 s Hangschutz), Modell- und gh-Aufrufe sind ersetzt.",
    zustaendig="Ticket #3392",
)


SOL = ("opencode", "openai/gpt-6.1-sol")
GLM = ("opencode", "zai/glm-5.3-flash")
GEM = ("agy", "gemini-4-neon-high")


@pytest.fixture
def welt(monkeypatch):
    # Kategorien-Fixture ohne Verweis-Zellen: Messbelege separat einspeisen.
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))
    karte = {SOL: {"pruefung"}, GLM: {"pruefung"}, GEM: {"recon", "routing"}}
    familien = {SOL[1]: "openai", GLM[1]: "zai", GEM[1]: "google"}
    monkeypatch.setattr(mr, "hersteller", lambda m: (familien.get(m), "test"))
    monkeypatch.setattr(mr, "alle_kandidaten", lambda *a, **k: [
        {"cli": c, "model": m, "hersteller": f, "quelle": "test"}
        for (c, m), f in ((SOL, "openai"), (GLM, "zai"), (GEM, "google"))])
    monkeypatch.setattr(es, "_bau_freigabe_quelle", lambda: karte)
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: {})
    monkeypatch.setattr(pr, "lies_sperren", lambda *a: {})  # #6084: wie das Original ein dict
    return karte


def liste(rolle="pruefer", paare=(SOL, GLM, GEM), melder=lambda t: None):
    return es.kandidaten(rolle, (), kandidaten_fn=lambda: [
        {"cli": c, "model": m} for c, m in paare], melder=melder)


def test_e1_pruef_freigabe(welt):
    gesagt = []
    ergebnis = liste(melder=gesagt.append)
    assert {(k["cli"], k["model"]) for k in ergebnis} == {SOL, GLM}
    assert gesagt == ["[eskalation] PRUEF-FREIGABE: 1 Modell(e) ohne Prüf-Freigabe "
                      "'pruefung' in der Handliste (agy/gemini-4-neon-high) sind "
                      "KEIN Prüfer-Ziel — Erlaubnis-Frage, keine Wertung; "
                      "2 Kandidat(en) mit Freigabe bleiben"]


def test_e1_unlesbar(monkeypatch, welt):
    def kaputt():
        raise OSError("defekt")
    monkeypatch.setattr(es, "_bau_freigabe_quelle", kaputt)
    gesagt = []
    assert liste(melder=gesagt.append) == []
    assert gesagt[0].startswith("[eskalation] PRUEF-FREIGABE: FEHLER — Handliste nicht lesbar (")


def test_e1_keine_freigabe(welt):
    welt.clear()
    gesagt = []
    assert liste(melder=gesagt.append) == []
    assert gesagt[-1].endswith("(fail-closed: KEIN Prüfer-Kandidat)")


def test_e1_prozess_liest_nicht_bauer_unveraendert(monkeypatch, welt):
    def verboten():
        pytest.fail("Prozess darf die Karte nicht lesen")
    monkeypatch.setattr(es, "_bau_freigabe_quelle", verboten)
    assert len(liste("prozess")) == 3
    monkeypatch.setattr(es, "_bau_freigabe_quelle", lambda: {SOL: {"bau"}})
    gesagt = []
    assert [k["model"] for k in liste("bauer", melder=gesagt.append)] == [SOL[1]]
    assert gesagt[-1].startswith("[eskalation] BAU-FREIGABE:")


def test_e1_reihenfolge_und_starter(monkeypatch, welt):
    welt[GEM] = {"pruefung"}
    voll = liste("prozess")
    frei = liste()
    # 6a: prozess normal und Pruefer hoch koennen verschiedene Reihen haben;
    # Freigaben veraendern aber nicht die hier vollstaendig erlaubte Menge.
    assert {(k["cli"], k["model"]) for k in frei} == {(k["cli"], k["model"]) for k in voll}
    assert [k["model"] for k in frei] == [k["model"] for k in pr.sortiere(voll)]
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "_pruefkarte", lambda: {
        k: {"freigabe": v} for k, v in welt.items()})
    for k in frei:
        args = SimpleNamespace(pruefer_override=[f"0={k['cli']}:{k['model']}"], fortsetzen=None)
        assert gs._vorflug_pruefer_override(args, None) is None


def test_e1_alle_pruefarten_gleiches_wort():
    assert {v["freigabe"] for v in gc.PRUEF_ART_VERHALTEN.values()} == {gc.STANDARD_FREIGABE}


DS = ("opencode", "opencode-go/deepseek-v4.1-flash")
GO_GLM = ("opencode", "opencode-go/glm-5.3-flash")
TERRA = ("opencode", "openai/gpt-6.1-terra")
SONNET = ("claude", "claude-sonnet-5-5")


@pytest.fixture
def check(monkeypatch, tmp_path, capsys):
    # Dieselben Naehte wie _run_check: Adapter, Karte, Zugangsliste; Auswahl echt.
    # #3236: Auch der Steuerordner gehoert zur hermetischen Audit-Testwelt;
    # sonst liegt ihr Plan seit S3 ausserhalb der echten Plan-Wurzel.
    monkeypatch.setattr(gc, "_HERE", tmp_path / "scripts")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Bitte pruefen.\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("_runtime/\n", encoding="utf-8")
    (tmp_path / "_runtime").mkdir()
    # #3236: Auswahltests behalten ihre echten Auswahl-/Ersatz-Assertions.
    # Neu ist nur die gueltige Ticket-Git-Welt fuer den Audit-Vertrag.
    # 30 s: Git-Systemgrenze im hermetischen Test, kein Modell-Zeitlimit.
    for argv in (["init"], ["config", "user.email", "test@example.invalid"],
                 ["config", "user.name", "Test"], ["add", "."],
                 ["commit", "-m", "basis"],
                 ["update-ref", "refs/remotes/origin/main", "HEAD"]):
        subprocess.run(["git", "-C", str(tmp_path), *argv], check=True,
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=30,
                       **verborgen_kwargs())
    kommentare = []
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda nr: list(kommentare))

    def senden(text, schalter, *args):
        if "--method" in args:
            kid = int(args[-1].split("/")[-1])
            kommentare[kid - 1]["body"] = json.loads(text)["body"]
        else:
            kid = len(kommentare) + 1
            kommentare.append({"id": kid, "body": text})
        return "https://github.com/test/repo/issues/3291#issuecomment-" + str(kid)

    monkeypatch.setattr(ts, "_gh_mit_datei", senden)
    # Nur die kostenpflichtige/aeussere Prozessgrenze ist ersetzt.
    monkeypatch.setattr(cr, "pruefen", lambda *a: dict(
        status="nicht anwendbar", bericht="cr.md", fund_ids=[], grund="leerer Diff"))
    monkeypatch.setattr(cr, "_lauf", lambda *a: SimpleNamespace(
        returncode=0, stdout="Akte: docs/befunde/probe.md", stderr=""))
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "familien_drift_melder", lambda **kw: None)
    monkeypatch.setattr(gc, "_zen_reserve_default", lambda: [])
    monkeypatch.setattr(gc, "treue_faehig", lambda *a: (True, "test-cli"))
    aufrufe = []

    def lauf(paare, frei=None, ausfall=True, art="audit", stufe="schwer", bau=SONNET[1]):
        familien = {SOL[1]: "openai", DS[1]: "deepseek", GO_GLM[1]: "zai",
                    TERRA[1]: "openai", SONNET[1]: "anthropic", GEM[1]: "google"}
        # #5420/#6084 (Hans 2026-12-24/2026-12-30): Bau bleibt medium,
        # Pruefung folgt Tabelle E; Hersteller-Attrappe muss beide Namen kennen.
        familien[mr.startname(GEM[1])] = "google"
        familien[mr.startname(GEM[1], aufgabe="pruefung")] = "google"
        for c, m in paare:
            if m.startswith("google/"):
                familien[m] = "google"
            if m.startswith("moonshot/"):
                familien[m] = "moonshot"
        monkeypatch.setattr(mr, "hersteller", lambda m: (familien.get(m), "test"))
        karte = {p: {"freigabe": {"pruefung"}, "basismodell": p[1].split("/")[-1]}
                 for p in paare}
        for p, f in (frei or {}).items():
            karte[p]["freigabe"] = f
        # Auswahl-Reihenfolge absichtlich diskriminativ und vom Katalog unabhaengig.
        monkeypatch.setattr(pr, "sortiere", lambda roh, **kw: roh)
        monkeypatch.setattr(pr, "reihum", lambda roh, zuletzt: roh)

        def adapter(cli, model, *a, **kw):
            aufrufe.append((cli, model))
            if ausfall and model == DS[1]:
                return {"cli": cli, "model": model, "adapter_exit": 1, "returncode": 1,
                        "raw_output": "", "error": "usage limit", "stderr_tail": "usage limit",
                        "abbruch_grund": "kontingent_erschoepft"}
            return {"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                    "raw_output": "VERDIKT: GO\n", "error": ""}
        monkeypatch.setattr(gc, "run_adapter", adapter)
        # Der alte bau=None-Fall will SONNET als Ersatz zulassen. Ein bekannter
        # anderer Bauer erhaelt genau diese Pruefgrenze, ohne Herkunft zu erfinden.
        audit_bauer = GEM[1] if art == "audit" and bau is None else bau
        args = SimpleNamespace(native="claude", prompt_file=str(prompt), effort=None,
                               timeout=None, pruef_art=art, pruef_stufe=stufe, bau_modell=audit_bauer,
                               audit_workspace_root=str(tmp_path), audit_ticket="3291",
                               audit_plan_doc=[str(prompt)],
                               _kandidaten_fn=lambda: [{"cli": c, "model": m} for c, m in paare],
                               _freigabe_fn=lambda basis, art: (True, ""),
                               _karte_fn=lambda: karte,
                               _rotation_pfad=str(tmp_path / "_runtime" / "rotation.json"))
        code = gc.cmd_check(args)
        out = capsys.readouterr()
        assert out.out, out.err
        return code, json.loads(out.out), out.err, aufrufe
    return lauf


def test_e2_erschoepfte_kette_alle_gruende(check, monkeypatch):
    # Ausschluss-Bilanz pruefen, nicht den temporaeren Familiennachrang (#6468).
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    code, rep, err, calls = check([SOL, DS, GO_GLM, TERRA, SONNET, GEM],
                                 {GEM: {"recon", "routing"}})
    erwartet = [
        {"modell": "/".join(DS), "grund": "ausgefallen (Kontingent)"},
        # V7: 6a ordnet auch lauflokal leere Konten zuletzt; dieselben
        # vollstaendigen Ausschlussgruende folgen nun dieser Reihenfolge.
        {"modell": "/".join(TERRA), "grund": "gleiche Familie wie opencode/openai/gpt-6.1-sol (openai)"},
        {"modell": "/".join(GO_GLM), "grund": "Konto opencode-go gesperrt"},
        {"modell": "/".join(SONNET), "grund": "Bau-Modell (Basismodell claude-sonnet-5-5) prüft nicht mit"},
        {"modell": "/".join(GEM), "grund": "keine Freigabe 'pruefung' (Karte: recon, routing)"},
    ]
    assert code == 1 and len(calls) == 2 and set(calls) == {SOL, DS}
    assert rep["keine_zweite_familie"] == erwartet
    assert ("[gegencheck] HINWEIS: " + gc.zweite_familie_text(erwartet)
            + " — der Ausfall (opencode/opencode-go/deepseek-v4.1-flash) bleibt stehen.") in err


@pytest.mark.parametrize("leer", [True, False])
def test_e2_leere_reserve_und_startpaar(check, leer):
    ohne = [("opencode", f"google/modell-{i}") for i in range(14)]
    ohne += [("opencode", f"moonshot/modell-{i}") for i in range(7)]
    frei = {p: ({"recon", "routing"} if p[1].startswith("google/") else set()) for p in ohne}
    code, rep, err, calls = check([SOL] + ([DS] if leer else []) + ohne, frei)
    assert code == 1
    assert len(rep["keine_zweite_familie"]) == (22 if leer else 21)
    assert "google (14 Modelle) · keine Freigabe 'pruefung' (Karte: recon, routing)" in err
    assert "moonshot (7 Modelle) · keine Freigabe 'pruefung' (Karte: keine)" in err
    if leer:
        assert len(calls) == 2 and set(calls) == {SOL, DS}
        assert "ausgefallen (Kontingent)" in err
    else:
        assert calls == []
        assert "FEHLER (Paar-/Freigabe-Sperre):" in err


def test_e2_ersatz_ohne_mangel(check, monkeypatch):
    # Ersatz nach Ausfall pruefen, nicht den temporaeren Familiennachrang (#6468).
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    code, rep, err, calls = check([SOL, DS, SONNET], bau=None)
    assert code == 0 and SONNET in calls
    assert "keine_zweite_familie" not in rep
    assert "keine zweite Familie verfügbar:" not in err
    assert "WECHSEL" in err


def test_e2_leere_reserve_ohne_ausfall(check):
    code, rep, err, calls = check([SOL, DS], ausfall=False)
    assert code == 0 and len(calls) == 2
    assert "keine_zweite_familie" not in rep
    assert "keine zweite Familie verfügbar:" not in err


def test_e2_startpaar_nennt_auch_freigegebene_gleiche_familie(check):
    code, rep, err, calls = check([SOL, TERRA])
    assert code == 1 and calls == []
    grund = "opencode/openai/gpt-6.1-terra · gleiche Familie wie opencode/openai/gpt-6.1-sol (openai)"
    assert grund in next(z for z in err.splitlines() if "FEHLER-VORSTUFE" in z)
    assert rep["keine_zweite_familie"] == [{"modell": "/".join(TERRA),
        "grund": "gleiche Familie wie opencode/openai/gpt-6.1-sol (openai)"}]


def test_audit_startpaar_einzelner_freigegebener_pruefer(check):
    code, rep, err, calls = check([SOL])
    assert code == 1 and calls == []
    assert rep["keine_zweite_familie"] == []
    assert "FEHLER (Paar-/Freigabe-Sperre):" in err
    assert "keine zweite Familie verfügbar:" in err


def test_e2_native_familie_nur_ein_pruefer_plan(check):
    code, rep, err, calls = check([DS, SONNET], art="plan", stufe="leicht", bau=None)
    assert code == 1 and calls == [DS]
    assert {"modell": "/".join(SONNET),
            "grund": "Native-Familie anthropic im Plan-Modus gesperrt"} in rep["keine_zweite_familie"]
    assert "Native-Familie anthropic im Plan-Modus gesperrt" in err
    code, rep, err, calls = check([SOL, DS, SONNET], art="plan", bau=None)
    assert code == 0 and SONNET in calls
    assert "keine_zweite_familie" not in rep
