# ruff: noqa: F811  (Fixtures kommen per Import, Tests nennen sie als Argument)
"""SYS-GRAPH-PFLEGE-01 E1 (Ticket #2220): der Regel-Halt (4) vor der Landung.

(b1) Hinweis-Teil-Ende mit JEDEM Hinweis je Pruefer woertlich; (b2) Halt (4)
am EINEN Antwort-Halt, wenn eine Regel-/Skill-/Hook-Datei im Zweig-Diff
`origin/main...HEAD` liegt, geoeffnet nur mit `--regel-go` in Hans' Wortlaut;
(f) Draft-first-Vorflug im Starter.

Beispiele 1-8 des Plans (Vorschlag, als verbindliche Bau-Vorgabe). Echte
Graph-Laeufe ueber das Rig aus test_graph_teile_beispiele (Modelle Attrappe,
git echt im Wegwerf-Ticket-Ordner); die Diff-Funktion gegen temporaere
Git-Repos, keine echten Pushes, kein echtes Landen (Attrappe).
"""
import json  # noqa: F401  (Befund-Attrappen)
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="faehrt den echten Graph mit Checkpoint-DB, echtem git-Diff im Wegwerf-Ticket-Ordner und echtem Halt/Fortsetzen; genau diese Prozessgrenze ist das Pruefziel",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

import graph_starter as gs  # noqa: E402
from _prozess import schreibe_bau_auftrag  # noqa: E402
import wurzeln  # noqa: E402
from test_graph_prototype_w_graph2 import (  # noqa: E402
    FakeCompletedProcess, _e2_go_stdout, _no_go_stdout, gp,
)
from test_graph_teile_beispiele import (  # noqa: F401,E402
    _argv, _git, _rig, _stderr, spur,
)
from test_graph_steuer_profil import (  # noqa: F401,E402
    PLAN_DOC, _produktiv, lauf,
)
from test_graph_hinweis_teilende import (  # noqa: E402
    _audit_stdout, _mit_audit, _hinweis_versand_grenze,  # noqa: F401
)
from test_graph_starter import (  # noqa: F401,E402
    _basis_args, _modell_ok, _run, _ticket_kennung_fest,
)

_REGEL_DATEI = "docs/rules/extra.md"


def _nach_e9_sichtung(rig, spur, capsys, *args):
    """#3236 E9.4: erst Router-Teil-Ende, dann separater Einstieg zur Landung.

    Die Landung ist in diesem Regelhalt-Rig bereits die Systemgrenzen-Attrappe;
    der echte Fund-Abgleich wird in test_audit_code_review geprueft.
    """
    code = gp.main(_argv(rig, *args))
    meldung = _stderr(capsys)
    assert code == 0, meldung
    assert rig.final[-1]["hinweis_teil_ende"]
    assert not spur.von("landen")
    return gp.main(_argv(rig, "--von", "landung", *args))


def test_T7_regel_halt_mit_hinweisen_und_regel_go(lauf, tmp_path, monkeypatch, spur, capsys):
    # Hans-Entscheid 2026-12-10 (#575 Punkt 2) loest W2-1 ab.
    daten = json.loads(_audit_stdout(router_lektuere_noetig=True))
    daten["findings"][0]["hinweise"] = ["Rand-Hinweis eins", "Erste Zeile\nZweite Zeile"]
    rig = _rig(tmp_path, monkeypatch, spur, antwort=_mit_audit(json.dumps(daten)))
    _regel_datei_im_zweig(rig)
    # Runde 3: bestaetigte Sicherung braucht den Starter-Schreibauftrag.
    code = _nach_e9_sichtung(rig, spur, capsys, "--konzept-doc", PLAN_DOC,
                            "--hauptplan-doc", PLAN_DOC, "--uebergabe-schreiben")
    text = _stderr(capsys)
    assert code == 2, text
    frage = rig.final[-1]["__interrupt__"][0].value["frage"]
    # #3236 E9.4: Hinweise liegen bereits im vorangehenden Router-Teil-Ende;
    # der frische Lande-Einstieg hat keinen zweiten Audit-Fragetext.
    # Beide Hinweise einschliesslich Zeilenumbruch bleiben im ersten Befund.
    assert gp._hinweise_je_pruefer(rig.final[0]) == [
        {"pruefer": "opencode/m", "hinweis": "Rand-Hinweis eins"},
        {"pruefer": "opencode/m", "hinweis": "Erste Zeile\nZweite Zeile"}]
    assert "Halt (4) vor der Landung" in frage
    assert not spur.von("landen")
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go", "2026-12-10 Hans-Test-Wortlaut",
                         "--uebergabe-schreiben"))
    assert code == 0, _stderr(capsys)
    assert spur.von("landen")


@pytest.mark.parametrize("stellung", ["semi", "aus"])
@pytest.mark.parametrize("loeschung", [False, "loeschung", "schnitt"])
def test_T16_tafel_hinweise_protokoll_oder_loeschungshalt(
        lauf, tmp_path, monkeypatch, spur, capsys, stellung, loeschung):
    import ticket_sitzung as ts
    daten = json.loads(_audit_stdout(router_lektuere_noetig=True))
    daten["findings"][0]["hinweise"] = ["Rand-Hinweis"]
    rig = _rig(tmp_path, monkeypatch, spur, antwort=_mit_audit(json.dumps(daten)))
    _regel_datei_im_zweig(rig, text="Regel-Zeile\n" * 10)
    if loeschung:
        _origin_main_auf_head(rig)
        if loeschung == "loeschung":
            _regel_datei_loeschen(rig, _REGEL_DATEI)
        else:
            # Neun von zehn Zeilen entfernt: ueber der unveraenderten
            # REGEL_SCHNITT_GRENZE (50 Prozent), keine neue Produkt-Grenze.
            (rig.ticket / _REGEL_DATEI).write_text("Regel-Zeile\n", encoding="utf-8")
            _git(rig.ticket, "add", _REGEL_DATEI)
            _git(rig.ticket, "commit", "-q", "-m", "Regel-Schnitt im Wegwerf-Repo")
    protokoll = []
    monkeypatch.setattr(gp.halte_tafel, "protokoll_schreiben", lambda *a, **k: protokoll.append(a) or 0)
    echt_run = gp.run

    def run(state, **kw):
        state["halte_h4"] = stellung
        return echt_run(state, **kw)

    monkeypatch.setattr(gp, "run", run)

    echt_gh = ts._gh

    def gh(*args):
        if args[:2] != ("issue", "comment") or "--body-file" not in args:
            return echt_gh(*args)
        text = Path(args[-1]).read_text(encoding="utf-8")
        if not text.startswith("Prüfer-Hinweise ungesichtet"):
            return echt_gh(*args)
        spur.aufrufe.append(("hinweis-kommentar", args))
        return "https://github.com/t/r/issues/4711#issuecomment-99"

    monkeypatch.setattr(ts, "_gh", gh)
    code = _nach_e9_sichtung(rig, spur, capsys, "--konzept-doc", PLAN_DOC,
                            "--hauptplan-doc", PLAN_DOC, "--uebergabe-schreiben")
    assert code == (2 if loeschung else 0), _stderr(capsys)
    if loeschung:
        assert not spur.von("landen") and not protokoll
    else:
        assert protokoll and protokoll[0][1:3] == ("h4", stellung)
        assert spur.etiketten().index("hinweis-kommentar") < spur.etiketten().index("landen")


def _regel_datei_im_zweig(rig, name=_REGEL_DATEI, text="Regel-Aenderung\n"):
    """Lege `name` im Ticket-Zweig an und committe — der Diff
    `origin/main...HEAD` zeigt ihn dann als Treffer der Regel-Pfadliste."""
    pfad = Path(rig.ticket) / name
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf-8", newline="")
    _git(rig.ticket, "add", name)
    _git(rig.ticket, "commit", "-q", "-m", "Regel-Draft: %s" % name)


def _origin_main_auf_head(rig):
    """Setze `origin/main` (lokal) auf den aktuellen HEAD — dafuer zeigt der
    Zweig-Diff spaetere Aenderungen (z. B. Loeschungen) als Netto-Diff."""
    _git(rig.ticket, "update-ref", "refs/remotes/origin/main", "HEAD")


def _origin_main_auf_head_from(repo):
    """Dasselbe fuer ein nacktes Repo-Pfad-Argument (str oder Path)."""
    _git(Path(repo), "update-ref", "refs/remotes/origin/main", "HEAD")


def _regel_datei_loeschen(rig, name):
    _git(rig.ticket, "rm", "-q", name)
    _git(rig.ticket, "commit", "-q", "-m", "geloescht: %s" % name)


def _temp_git_repo(tmp_path, name="repo"):
    """Leeres Git-Repo mit `origin/main` auf dem Ausgangs-Commit (Muster
    `_ticket_vorbereiten`); Rueckgabe der Pfad als str."""
    repo = tmp_path / name
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@t")
    _git(repo, "config", "user.name", "t")
    (repo / "anfang.txt").write_text("anfang\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Anfang")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return str(repo)


# --------------------------------------------------------------------------- #
# Beispiel 1 — Audit-GO mit Hinweis: Teil-Ende, Hinweis je Pruefer woertlich
# --------------------------------------------------------------------------- #

def test_beispiel_1_hinweis_teil_ende_nennt_hinweise_woertlich(
        lauf, tmp_path, monkeypatch, spur, capsys):
    stdout = _audit_stdout(router_lektuere_noetig=True)
    daten = json.loads(stdout)
    daten["findings"][0]["hinweise"] = ["Rand-Hinweis eins", "Rand-Hinweis zwei"]
    rig = _rig(tmp_path, monkeypatch, spur, antwort=_mit_audit(json.dumps(daten)))
    # Runde 3: Hinweise duerfen nur nach bestaetigter Sicherung landen.
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC, "--uebergabe-schreiben"))
    err = _stderr(capsys)
    assert code == 0, err
    # #3236 E9.4 ersetzt Sichtung nach Landung: Wortlaut bleibt erhalten.
    hinweise = gp._hinweise_je_pruefer(rig.final[0])
    assert hinweise == [{"pruefer": "opencode/m", "hinweis": "Rand-Hinweis eins"},
                        {"pruefer": "opencode/m", "hinweis": "Rand-Hinweis zwei"}]
    assert "abschluss_node" not in spur.knoten and not spur.von("landen")
    assert rig.final[0]["hinweis_teil_ende"]


def test_beispiel_1_leerer_hinweisstand_zaehlt_ohne_pruefer_liste(
        lauf, tmp_path, monkeypatch, spur, capsys):
    stdout = _audit_stdout(router_lektuere_noetig=True)
    rig = _rig(tmp_path, monkeypatch, spur, antwort=_mit_audit(stdout))
    # Runde 3: auch der leere Wortlaut wird bestaetigt gesichert.
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC, "--uebergabe-schreiben"))
    err = _stderr(capsys)
    assert code == 0, err
    # #3236 E9.4: ein gesetzter Lektuere-Auftrag bleibt vor der Landung offen.
    assert gp._hinweise_je_pruefer(rig.final[0]) == []
    assert not spur.von("landen")
    assert rig.final[0]["hinweis_teil_ende"]


# --------------------------------------------------------------------------- #
# Beispiel 2 — Regel-Datei im Diff: Halt (4), Router-go oeffnet nicht,
# Hans' Wortlaut oeffnet
# --------------------------------------------------------------------------- #

def test_beispiel_2_regel_datei_haelt_als_halt_4_router_go_oeffnet_nicht(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    # 1) Halt (4) vor der Landung — der Diff der Datei ist gezeigt, nichts gelandet
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    assert frage["anlass"] == gp.REGEL_HALT_ANLASS
    assert frage["regel_dateien"] == [_REGEL_DATEI]
    # der Diff DIESER Datei ist zuerst/ungekuerzt im Halt
    assert _REGEL_DATEI in frage["regel_diff"]
    assert "Regel-Aenderung" in frage["regel_diff"]
    assert frage["stopp_grund"] == "(4)"
    assert not spur.von("landen") and "abschluss_node" not in spur.knoten
    # 2) nacktes Router-go oeffnet NICHT: Lauf endet benannt, nichts gelandet
    spur.knoten.clear()
    spur.aufrufe.clear()
    code = gp.main(_argv(rig, "--fortsetzen", "go"))
    err = _stderr(capsys)
    assert code == 1, err
    grund = rig.final[-1]["antwort_halt_grund"]
    assert "Halt (4): Hans' Go fehlt" in grund, grund
    assert not spur.von("landen") and "abschluss_node" not in spur.knoten
    # 3) neuer Lauf (Einstieg landung deckt denselben Halt), dann Hans' Wortlaut
    code = gp.main(_argv(rig, "--von", "landung"))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    assert frage["anlass"] == gp.REGEL_HALT_ANLASS
    # 4) mit Hans' Go im Wortlaut oeffnet der Halt und der Lauf landet
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go",
                         "2026-11-16 Hans-Test-Wortlaut für den Regel-Halt"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.von("landen")
    assert rig.final[-1]["abschluss_ergebnis"] in ("gelandet", "nachzug_offen")


# --------------------------------------------------------------------------- #
# Beispiel 3 — sauberes GO landet ohne Halt
# --------------------------------------------------------------------------- #

def test_beispiel_3_sauberes_go_landet_ohne_halt(lauf, tmp_path, monkeypatch,
                                                 spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    err = _stderr(capsys)
    assert code == 0, err
    assert not rig.final[0].get("__interrupt__")
    assert spur.knoten[-1] == "abschluss_node", spur.knoten
    assert spur.von("landen")
    assert not rig.final[0].get("antwort_halt_grund")


def test_beispiel_3_nach_nogo_runde_landet_sauberes_go_ohne_halt(
        lauf, tmp_path, monkeypatch, spur, capsys):
    """Beispiel 3, zweite Haelfte: nach einer frueheren, ueber E2 dem Router
    vorgelegten NO-GO-Runde landet ein sauberes GO (kein Hinweis, keine
    Regeldatei im Diff) ohne Halt."""
    zustand = {"nogo": True}

    def audit(etikett, namen):
        if etikett == "audit":
            if zustand["nogo"]:
                return FakeCompletedProcess(2, _no_go_stdout())
            return FakeCompletedProcess(0, _e2_go_stdout())
        return None

    rig = _rig(tmp_path, monkeypatch, spur, antwort=audit)
    # fruehere NO-GO-Runde: endet benannt, nichts gelandet
    code = gp.main(_argv(rig, "--von", "test", "--bis", "pruefung"))
    err = _stderr(capsys)
    assert code == 1, err
    assert not spur.von("landen")
    # danach sauberes GO, keine Regeldatei im Diff: landet ohne Regel-Halt
    zustand["nogo"] = False
    spur.knoten.clear()
    code = gp.main(_argv(rig, "--von", "test"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.von("landen")
    assert not rig.final[-1].get("__interrupt__")


# --------------------------------------------------------------------------- #
# E1×E2 — `go` am Audit-Halt: der Regel-Halt (4) deckt auch diesen Weg
# --------------------------------------------------------------------------- #

def _nogo_belegt_stdout():
    """Belegtes Audit-NO-GO (E2) OHNE offene Hinweise: nach `go` am Audit-Halt
    geht es per `_audit_go_weg` zum Abschluss — genau der Weg, den der
    Regel-Halt (4) dann decken muss."""
    daten = json.loads(_e2_go_stdout())
    daten["exit_verdict"] = "NO-GO"
    daten["router_lektuere_noetig"] = False
    daten["findings"][0].update(
        verdict="NO-GO",
        einwaende=["EINWAND-PROBE-1: belegt (Attrappe, kein Tausch)."])
    return json.dumps(daten)


def _mit_nogo_belegt(stdout):
    """`antwort` fuer `_rig`: der Audit-Aufruf liefert das belegte NO-GO (rc 2)."""
    def antwort(etikett, namen):
        if etikett == "audit":
            return FakeCompletedProcess(2, stdout)
        return None
    return antwort


def _audit_halt_am_lauf(rig, spur, capsys):
    """Erster Lauf bis zum Audit-Halt (E2): Exit 2, die Frage ist der
    Audit-Anlass (Text), nichts gelandet."""
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    assert isinstance(frage, str) and gp.AUDIT_HALT_ANLASS in frage, frage
    assert not spur.von("landen")
    assert "abschluss_node" not in spur.knoten
    return frage


def test_e1_x_e2_nach_audit_go_haelt_regel_datei_als_halt_4(
        lauf, tmp_path, monkeypatch, spur, capsys):
    """Lücke E1×E2: nach `go` am Audit-Halt (Router-Urteil "bindet nicht")
    haelt eine Regel-Datei im Zweig-Diff als Halt (4) — der Abschluss wird
    nicht ohne Hans' --regel-go erreicht. Der erneute Eintritt in den einen
    Antwort-Halt zeigt die Regel-Frage (der Audit-Anlass ist nach der
    beantworteten Runde zurueckgesetzt), nicht noch einmal die Audit-Frage."""
    rig = _rig(tmp_path, monkeypatch, spur,
               antwort=_mit_nogo_belegt(_nogo_belegt_stdout()))
    _regel_datei_im_zweig(rig)
    _audit_halt_am_lauf(rig, spur, capsys)
    # 1) `go` (bindet nicht): mit Regel-Datei im Diff haelt der Halt (4)
    spur.knoten.clear()
    spur.aufrufe.clear()
    code = gp.main(_argv(rig, "--fortsetzen", "go"))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    assert isinstance(frage, dict), \
        "noch einmal die Audit-Frage (Text) statt der Regel-Frage"
    assert frage["anlass"] == gp.REGEL_HALT_ANLASS
    assert frage["regel_dateien"] == [_REGEL_DATEI]
    assert not spur.von("landen") and "abschluss_node" not in spur.knoten
    # 2) go + gueltiges --regel-go oeffnet den Halt (4): der Lauf landet
    spur.knoten.clear()
    spur.aufrufe.clear()
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go",
                         "2026-11-17 Hans-Test-Wortlaut für den Regel-Halt"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.von("landen")
    assert rig.final[-1]["abschluss_ergebnis"] in ("gelandet", "nachzug_offen")


def test_e1_x_e2_nach_audit_go_ohne_regel_datei_landet_wie_bisher(
        lauf, tmp_path, monkeypatch, spur, capsys):
    """Kontrolle: ohne Regel-Datei im Diff landet `go` am Audit-Halt wie
    bisher (E2-Verhalten unveraendert, kein zusaetzlicher Halt)."""
    rig = _rig(tmp_path, monkeypatch, spur,
               antwort=_mit_nogo_belegt(_nogo_belegt_stdout()))
    _audit_halt_am_lauf(rig, spur, capsys)
    spur.knoten.clear()
    spur.aufrufe.clear()
    code = gp.main(_argv(rig, "--fortsetzen", "go"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.knoten[-1] == "abschluss_node", spur.knoten
    assert spur.von("landen")
    assert rig.final[-1]["abschluss_ergebnis"] in ("gelandet", "nachzug_offen")


# --------------------------------------------------------------------------- #
# Beispiel 4 — Hinweise ohne Regeldatei: Teil-Ende, `--von landung` landet;
# `--regel-go` ist dafuer nicht noetig und aendert nichts
# --------------------------------------------------------------------------- #

def test_beispiel_4_hinweise_ohne_regeldatei_teil_ende_dann_von_landung(
        lauf, tmp_path, monkeypatch, spur, capsys):
    stdout = _audit_stdout(router_lektuere_noetig=True)
    daten = json.loads(stdout)
    daten["findings"][0]["hinweise"] = ["Nur ein Werkzeug-Hinweis"]
    rig = _rig(tmp_path, monkeypatch, spur, antwort=_mit_audit(json.dumps(daten)))
    # Runde 3: den bestaetigten Starter-Versand ausdruecklich beauftragen.
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC, "--uebergabe-schreiben"))
    err = _stderr(capsys)
    assert code == 0, err
    # #3236 E9.4: erst einordnen, danach separater Lande-Einstieg.
    assert rig.final[0]["hinweis_teil_ende"]
    assert gp._hinweise_je_pruefer(rig.final[0])[0]["hinweis"] == "Nur ein Werkzeug-Hinweis"
    assert not spur.von("landen") and "abschluss_node" not in spur.knoten
    # Frischer Einstieg landet ebenfalls; --regel-go aendert nichts
    spur.knoten.clear()
    code = gp.main(_argv(rig, "--von", "landung", "--regel-go",
                         "2026-11-16 Hans-Wortlaut"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.von("landen")
    assert rig.final[-1]["abschluss_ergebnis"] in ("gelandet", "nachzug_offen")


# --------------------------------------------------------------------------- #
# Beispiel 5 — jeder Listen-Eintrag trifft; ein Pfad ausserhalb nicht
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("name", [
    "AGENTS.md",
    "docs/rules/andere_regel.md",
    "regeln/tief/innen.md",
    ".claude/agents/rolle.md",
    ".claude/skills/eine/faehigkeit/SKILL.md",
    ".claude/settings.json",
    ".opencode/agent/rolle.md",
    "scripts/hooks/mein_waechter.py",
])
def test_beispiel_5_jeder_listen_eintrag_trifft(name, tmp_path):
    repo = _temp_git_repo(tmp_path, name="repo_" + name.replace("/", "_"))
    pfad = Path(repo) / name
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("regel\n", encoding="utf-8", newline="")
    _git(Path(repo), "add", name)
    _git(Path(repo), "commit", "-q", "-m", name)
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"] is None, befund["fehler"]
    assert [t["pfad"] for t in befund["treffer"]] == [name]
    assert not befund["treffer"][0]["loeschung"]


def test_beispiel_5_pfad_ausserhalb_der_liste_trifft_nicht(tmp_path):
    repo = _temp_git_repo(tmp_path, name="repo_aussen")
    aussen = Path(repo) / "tests" / "irgendwas.py"
    aussen.parent.mkdir(parents=True, exist_ok=True)
    aussen.write_text("x = 1\n", encoding="utf-8", newline="")
    _git(Path(repo), "add", "-A")
    _git(Path(repo), "commit", "-q", "-m", "aussen")
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"] is None
    assert befund["treffer"] == []


def test_beispiel_5_git_fehler_ist_fail_closed(tmp_path):
    befund = gp._regel_diff_befund(str(tmp_path / "kein_git_repo"))
    assert befund["fehler"], "ohne Repo darf nicht still 'keine Regeldatei' gelten"
    assert befund["treffer"] == []


# --------------------------------------------------------------------------- #
# Pruefung Runde 2 — Schnitt-Quote an der Merge-Basis, Rename, Nicht-ASCII
# --------------------------------------------------------------------------- #

def test_schnitt_quote_rechnet_gegen_die_zeilen_an_origin_main(tmp_path):
    """Schnitt = geloeschte Zeilen geteilt durch die Zeilen der Datei an
    origin/main — nicht Added+Deleted (Diff-Bewegung): eine 100-Zeilen-
    Regeldatei, um 60 Zeilen gekuerzt und um 60 andere ergaenzt, ist ein
    Schnitt (60/100 > 0,5); die Diff-Bewegung rechnete 60/120 = 0,5 und haette
    ihn verschwiegen."""
    repo = _temp_git_repo(tmp_path, name="repo_schnitt_quote")
    datei = Path(repo) / "docs" / "rules" / "gross.md"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("".join("alt %d\n" % i for i in range(1, 101)),
                     encoding="utf-8", newline="")
    _git(Path(repo), "add", "docs/rules/gross.md")
    _git(Path(repo), "commit", "-q", "-m", "anfang")
    _origin_main_auf_head_from(repo)
    # 60 von 100 Zeilen weg, 60 andere dafuer neu (Datei bleibt 100 Zeilen)
    zeilen = (["neu %d\n" % i for i in range(1, 61)]
              + ["alt %d\n" % i for i in range(61, 101)])
    datei.write_text("".join(zeilen), encoding="utf-8", newline="")
    _git(Path(repo), "add", "docs/rules/gross.md")
    _git(Path(repo), "commit", "-q", "-m", "neu gefasst")
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"] is None, befund["fehler"]
    treffer = {t["pfad"]: t for t in befund["treffer"]}
    assert treffer["docs/rules/gross.md"]["schnitt"] is True
    fehler = gp.regel_go_abdeckung_fehler(
        "2026-11-16 Regel neu gefasst", befund)
    assert fehler and "Schnitt docs/rules/gross.md" in fehler, fehler
    assert gp.regel_go_abdeckung_fehler(
        "2026-11-16 Schnitt docs/rules/gross.md: go", befund) is None


def test_schnitt_unter_der_grenze_wird_nicht_genannt(tmp_path):
    """Kontrolle: eine kleine Ueberarbeitung (3 von 10 Zeilen neu) ist kein
    Schnitt — 3/10 liegt unter der Grenze, ein allgemeines Go genuegt."""
    repo = _temp_git_repo(tmp_path, name="repo_schnitt_klein")
    datei = Path(repo) / "docs" / "rules" / "klein.md"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("a\nb\nc\nd\ne\nf\ng\nh\ni\nj\n", encoding="utf-8",
                     newline="")
    _git(Path(repo), "add", "docs/rules/klein.md")
    _git(Path(repo), "commit", "-q", "-m", "anfang")
    _origin_main_auf_head_from(repo)
    datei.write_text("a\nb\nc\nd\ne\nf\ng\nX\nY\nZ\n", encoding="utf-8",
                     newline="")
    _git(Path(repo), "add", "docs/rules/klein.md")
    _git(Path(repo), "commit", "-q", "-m", "3 Zeilen neu")
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"] is None, befund["fehler"]
    treffer = {t["pfad"]: t for t in befund["treffer"]}
    assert treffer["docs/rules/klein.md"]["schnitt"] is False
    assert gp.regel_go_abdeckung_fehler(
        "2026-11-16 allgemeines go", befund) is None


def test_rename_und_nicht_ascii_werden_getroffen(tmp_path):
    """Ein Rename traegt Quelle und Ziel — eine Regeldatei verlaesst den
    Regel-Ort nicht ungeprüft; Pfade mit Nicht-ASCII kommen roh an (`-z`),
    nicht in Anführungszeichen mit Oktal-Escapes."""
    repo = _temp_git_repo(tmp_path, name="repo_rename_umlaut")
    alt = Path(repo) / "docs" / "rules" / "alt.md"
    alt.parent.mkdir(parents=True, exist_ok=True)
    alt.write_text("a\nb\n", encoding="utf-8", newline="")
    _git(Path(repo), "add", "docs/rules/alt.md")
    _git(Path(repo), "commit", "-q", "-m", "alt")
    # origin/main erst ansetzen, wenn die Datei dort schon steht — sonst
    # zeigt der Merge-Basis-Diff sie an beiden Enden gar nicht.
    _origin_main_auf_head_from(repo)
    umlaut = Path(repo) / "regeln" / "übergabe" / "regel_ü.md"
    umlaut.parent.mkdir(parents=True, exist_ok=True)
    umlaut.write_text("ü\n", encoding="utf-8", newline="")
    _git(Path(repo), "add", "regeln")
    _git(Path(repo), "commit", "-q", "-m", "umlaut")
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"] is None, befund["fehler"]
    assert "regeln/übergabe/regel_ü.md" in {t["pfad"] for t in befund["treffer"]}
    # Rename aus der Liste heraus: die Quelle bleibt Treffer
    (Path(repo) / "draussen").mkdir(exist_ok=True)
    _git(Path(repo), "mv", "docs/rules/alt.md", "draussen/neu.md")
    _git(Path(repo), "commit", "-q", "-m", "verschoben")
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"] is None, befund["fehler"]
    pfade = {t["pfad"] for t in befund["treffer"]}
    assert "docs/rules/alt.md" in pfade
    assert "draussen/neu.md" not in pfade


# --------------------------------------------------------------------------- #
# Pruefung Runde 2 — fail-closed am git-Fehler, Ausgabe Diff zuerst
# --------------------------------------------------------------------------- #

def test_regel_halt_antwort_git_fehler_oeffnet_nicht():
    """War der Diff nie lesbar, oeffnet auch ein formgueltiges --regel-go
    nicht — fail-closed, der Lauf endet benannt."""
    grund = gp._regel_halt_antwort(
        {"welle_id": "TEST-f", "set_id": "TEST-f"}, "go",
        {"fehler": "git diff fehlgeschlagen (Fixture)", "treffer": [],
         "diff": ""})
    assert grund["antwort_halt_grund"]
    assert "fail-closed" in grund["antwort_halt_grund"]
    assert "nicht prüfbar" in grund["antwort_halt_grund"]


def test_git_fehler_am_regel_halt_oeffnet_nicht_fail_closed(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    # Diff beim Fortsetzen nicht lesbar: selbst formgueltiges Go oeffnet nicht
    monkeypatch.setattr(gp, "_regel_diff_befund", lambda w: {
        "fehler": "git diff fehlgeschlagen (Fixture)", "treffer": [],
        "diff": ""})
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go",
                         "2026-11-16 Hans-Wortlaut"))
    err = _stderr(capsys)
    assert code == 1, err
    grund = rig.final[-1]["antwort_halt_grund"]
    assert "fail-closed" in grund and "nicht prüfbar" in grund, grund
    assert not spur.von("landen") and "abschluss_node" not in spur.knoten


def test_regel_halt_ausgabe_zeigt_diff_zuerst_und_lesbar(
        lauf, tmp_path, monkeypatch, spur, capsys):
    """Die Konsole zeigt ZUERST den ungekuerzten Diff (mehrzeilig, wortgetreu),
    DANACH die Dateinamen — kein Frage-Dictionary als Repr und nicht der
    generische Treue-Text (dessen nacktes go am Halt (4) endet)."""
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    text = out.out
    assert "diff --git" in text, text
    assert "+Regel-Aenderung" in text, "der Diff steht mehrzeilig wortgetreu"
    assert text.index("--- Zweig-Diff") < text.index("Frage: Halt (4)"), \
        "zuerst der Diff, dann die Namen"
    assert "'regel_diff'" not in text and "'regel_dateien'" not in text, \
        "kein Dict-Repr"
    assert "hält nach der Treue" not in text
    assert "Fortsetzen mit --fortsetzen go --regel-go" in text


def test_bis_pruefung_bleibt_teil_ende_auch_mit_regel_datei(
        lauf, tmp_path, monkeypatch, spur, capsys):
    """`--bis pruefung` endet als Teil-Ende (Exit 0, kein Halt) — der Halt (4)
    greift nur, wenn die Station landung im Teil laeuft; ein spaeterer Lauf
    (`--von landung`) zeigt ihn."""
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    code = gp.main(_argv(rig, "--von", "test", "--bis", "pruefung"))
    err = _stderr(capsys)
    assert code == 0, err
    assert rig.final[-1]["teil_ende_vor"] == "abschluss_node"
    assert not rig.final[-1].get("__interrupt__")
    assert not spur.von("landen")


# --------------------------------------------------------------------------- #
# Beispiel 6 — --regel-go Form-Pruefung; --hans-go oeffnet den Halt (4) nicht
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("schlecht", [
    "Wortlaut ohne Datum",
    "2026-11-16 mehrzeilig\nzweite Zeile",
    "   ",
])
def test_beispiel_6_regel_go_fehlform_wird_abgewiesen(
        schlecht, lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC,
                         "--regel-go", schlecht))
    err = _stderr(capsys)
    assert code == 1, err
    assert "[REGEL-GO]" in err and "Form" in err
    assert spur.etiketten() == [], "ein Fehlform-Aufruf kostet keinen Lauf"


def test_beispiel_6_hans_go_oeffnet_den_halt_4_nicht(lauf, tmp_path,
                                                     monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--hans-go",
                         "2026-11-16 Pruefrunden-Go"))
    err = _stderr(capsys)
    assert code == 1, err
    grund = rig.final[-1]["antwort_halt_grund"]
    assert "Halt (4): Hans' Go fehlt" in grund, grund
    assert not spur.von("landen")


# --------------------------------------------------------------------------- #
# Beispiel 7 — Loeschung und Schnitt in Regel-Pfaden
# --------------------------------------------------------------------------- #

def test_beispiel_7_loeschung_haelt_und_verlangt_die_angabe(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig, "docs/rules/gel.md", "a\nb\nc\nd\ne\n")
    # Der Netto-Diff gegen origin/main zeigt die Loeschung nur, wenn die Datei
    # an origin/main existiert: den Referenzpunkt neu ansetzen, dann loeschen.
    _origin_main_auf_head(rig)
    _regel_datei_loeschen(rig, "docs/rules/gel.md")
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    assert frage["loeschungen"] == ["docs/rules/gel.md"]
    assert "Löschung: docs/rules/gel.md" in frage["frage"]
    assert "docs/rules/gel.md" in frage["regel_diff"]
    # ein allgemeines Go oeffnet nicht: der fehlende Pfad ist genannt
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go",
                         "2026-11-16 Hans-Wortlaut ohne Angabe"))
    err = _stderr(capsys)
    assert code == 1, err
    grund = rig.final[-1]["antwort_halt_grund"]
    assert "Löschung docs/rules/gel.md" in grund, grund
    assert not spur.von("landen")
    # mit der ausdruecklichen Angabe oeffnet der Halt
    code = gp.main(_argv(rig, "--von", "landung"))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    assert frage["anlass"] == gp.REGEL_HALT_ANLASS
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go",
                         "2026-11-16 Löschung docs/rules/gel.md: Hans-Go"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.von("landen")


def test_beispiel_7_schnitt_ueber_50_prozent_wird_genannt(tmp_path):
    repo = _temp_git_repo(tmp_path, name="repo_schnitt")
    datei = Path(repo) / "docs" / "rules" / "kurz.md"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("a\nb\nc\nd\ne\nf\n", encoding="utf-8", newline="")
    _git(Path(repo), "add", "docs/rules/kurz.md")
    _git(Path(repo), "commit", "-q", "-m", "anfang")
    # Der Netto-Diff `origin/main...HEAD` zeigt den Schnitt nur, wenn die
    # lange Fassung an origin/main steht: Referenzpunkt neu ansetzen, kuerzen.
    _origin_main_auf_head_from(repo)
    datei.write_text("nur noch eine Zeile\n", encoding="utf-8", newline="")
    _git(Path(repo), "add", "docs/rules/kurz.md")
    _git(Path(repo), "commit", "-q", "-m", "gekuerzt")
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"] is None
    frage = gp._regel_halt_frage({"welle_id": "w", "set_id": "s"}, befund)
    assert frage["schnitte"] == ["docs/rules/kurz.md"]
    assert "Schnitt" in frage["frage"]
    fehler = gp.regel_go_abdeckung_fehler("2026-11-16 allgemeines go", befund)
    assert fehler and "Schnitt docs/rules/kurz.md" in fehler
    assert gp.regel_go_abdeckung_fehler(
        "2026-11-16 Schnitt docs/rules/kurz.md: go", befund) is None


def test_git_show_fehler_beim_schnitt_ist_fail_closed(tmp_path, monkeypatch):
    """Scheitert `git show <Basis>:<pfad>` fuer einen M-/R-Treffer, ist der
    Schnitt nicht messbar — fail-closed (Fehler-Befund), nie ein stilles
    'kein Schnitt', das ein allgemeines --regel-go oeffnen liesse."""
    repo = _temp_git_repo(tmp_path, name="repo_show_fehler")
    datei = Path(repo) / "docs" / "rules" / "gross.md"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("".join("alt %d\n" % i for i in range(1, 101)),
                     encoding="utf-8", newline="")
    _git(Path(repo), "add", "docs/rules/gross.md")
    _git(Path(repo), "commit", "-q", "-m", "anfang")
    _origin_main_auf_head_from(repo)
    datei.write_text("nur noch drei Zeilen\n" * 3, encoding="utf-8",
                     newline="")
    _git(Path(repo), "add", "docs/rules/gross.md")
    _git(Path(repo), "commit", "-q", "-m", "gekuerzt")
    echt = gp.subprocess.run

    def mit_show_fehler(cmd, **kwargs):
        if "show" in cmd:
            return FakeCompletedProcess(
                128, "", "fatal: simulierter Lesefehler (Fixture)")
        return echt(cmd, **kwargs)

    monkeypatch.setattr(gp.subprocess, "run", mit_show_fehler)
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"], befund
    assert "git show" in befund["fehler"] and "nicht messbar" in befund["fehler"]
    # fail-closed heisst auch: ein allgemeines Go hat nichts zu oeffnen
    assert gp.regel_go_abdeckung_fehler("2026-11-16 allgemeines go", befund) \
        is None


def test_beispiel_7_loeschung_ausserhalb_der_pfadliste_kein_gegenstand(tmp_path):
    repo = _temp_git_repo(tmp_path, name="repo_aussen_loeschung")
    (Path(repo) / "eigen.txt").write_text("a\nb\n", encoding="utf-8")
    _git(Path(repo), "add", "-A")
    _git(Path(repo), "commit", "-q", "-m", "anfang")
    _git(Path(repo), "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(Path(repo), "rm", "-q", "eigen.txt")
    _git(Path(repo), "commit", "-q", "-m", "geloescht")
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"] is None
    assert befund["treffer"] == []


# --------------------------------------------------------------------------- #
# Audit-Einwand #2220 (Nachbesserung) — Fingerabdruck des gezeigten Regel-Diffs
# --------------------------------------------------------------------------- #

def test_fingerabdruck_haengt_am_diff_und_ist_bestimmt(tmp_path):
    """Der Fingerabdruck bindet an den Stand: gleicher Diff -> gleicher Wert,
    jede Aenderung (hier: zweite Zeile in der Regeldatei) -> anderer Wert."""
    repo = _temp_git_repo(tmp_path, name="repo_fp")
    datei = Path(repo) / "docs" / "rules" / "fpx.md"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("a\n", encoding="utf-8", newline="")
    _git(Path(repo), "add", "docs/rules/fpx.md")
    _git(Path(repo), "commit", "-q", "-m", "anfang")
    befund1 = gp._regel_diff_befund(repo)
    fp1 = gp._regel_halt_fingerabdruck(befund1)
    assert re.fullmatch(r"[0-9a-f]{64}", fp1), fp1
    _origin_main_auf_head_from(repo)
    datei.write_text("a\nb\n", encoding="utf-8", newline="")
    _git(Path(repo), "add", "docs/rules/fpx.md")
    _git(Path(repo), "commit", "-q", "-m", "zwei zeilen")
    befund2 = gp._regel_diff_befund(repo)
    fp2 = gp._regel_halt_fingerabdruck(befund2)
    assert fp1 != fp2, "eine Diff-Aenderung darf denselben Fingerabdruck lassen"
    assert gp._regel_halt_fingerabdruck(befund2) == fp2, "der Wert ist bestimmt"


def test_fingerabdruck_frage_traegt_und_zeigt_ihn(
        lauf, tmp_path, monkeypatch, spur, capsys):
    """Fall (a): der Fingerabdruck des gezeigten Diffs steht VOR dem
    interrupt im Zustand (erster Durchlauf ueber die Selbstkante), die
    Halt-Ausgabe zeigt ihn; bleibt der Diff bis zum Fortsetzen gleich, oeffnet
    ein gueltiges --regel-go wie bisher und der Lauf landet."""
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    fp = frage["regel_halt_fp"]
    assert re.fullmatch(r"[0-9a-f]{64}", fp), fp
    assert rig.final[-1]["regel_halt_fp"] == fp, \
        "der Fingerabdruck steht vor dem interrupt im Zustand"
    assert ("Fingerabdruck des gezeigten Regel-Diffs: %s" % fp) in out.out, \
        "die Halt-Ausgabe zeigt den Fingerabdruck"
    # Fortsetzen OHNE Aenderung: gueltiges --regel-go oeffnet, der Lauf landet
    spur.knoten.clear()
    spur.aufrufe.clear()
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go",
                         "2026-11-17 Hans-Test-Wortlaut für den Regel-Halt"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.von("landen")
    assert rig.final[-1]["abschluss_ergebnis"] in ("gelandet", "nachzug_offen")
    # der Fingerabdruck ist nach dem geoeffneten Halt aus dem Zustand geraumt
    assert rig.final[-1]["regel_halt_fp"] is None


def test_regel_halt_diff_geaendert_seit_dem_halt_endet_benannt(
        lauf, tmp_path, monkeypatch, spur, capsys):
    """Fall (b): wird zwischen Halt und Fortsetzen eine weitere Regel-Datei
    auf dem Zweig committet, weicht der Fingerabdruck ab — der Lauf endet
    BENANNT, auch mit gueltigem --regel-go; nichts gelandet. Ein neuer Lauf
    zeigt den neuen Diff mit neuem Fingerabdruck."""
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    gezeigter_fp = frage["regel_halt_fp"]
    assert _REGEL_DATEI in frage["regel_diff"]
    # waehrend Hans wartet: eine weitere Regel-Datei auf dem Zweig committet
    _regel_datei_im_zweig(rig, "docs/rules/spaeter.md", "später dazwischen\n")
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go",
                         "2026-11-17 Hans-Test-Wortlaut für den Regel-Halt"))
    err = _stderr(capsys)
    assert code == 1, err
    grund = rig.final[-1]["antwort_halt_grund"]
    assert "Regel-Diff seit dem Halt geändert" in grund, grund
    assert gezeigter_fp in grund and "Fingerabdruck" in grund, grund
    assert "nichts gelandet" in grund
    assert not spur.von("landen") and "abschluss_node" not in spur.knoten
    # der Lauf ist zu Ende; ein neuer Lauf zeigt den neuen Diff
    code = gp.main(_argv(rig, "--von", "landung"))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage2 = rig.final[-1]["__interrupt__"][0].value
    assert frage2["anlass"] == gp.REGEL_HALT_ANLASS
    assert frage2["regel_halt_fp"] != gezeigter_fp
    assert "spaeter.md" in frage2["regel_diff"]


def test_regel_halt_diff_weg_seit_dem_halt_endet_benannt(
        lauf, tmp_path, monkeypatch, spur, capsys):
    """Auch der andere Richtungssinn bindet: faellt der gezeigte Diff ganz aus
    dem Zweig-Diff (die Regel-Aenderung wird zurueckgenommen), endet der Lauf
    am Fortsetzen benannt statt still weiterzulaufen."""
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_datei_im_zweig(rig)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    gezeigter_fp = frage["regel_halt_fp"]
    _origin_main_auf_head(rig)
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go",
                         "2026-11-17 Hans-Test-Wortlaut für den Regel-Halt"))
    err = _stderr(capsys)
    assert code == 1, err
    grund = rig.final[-1]["antwort_halt_grund"]
    assert "Regel-Diff seit dem Halt geändert" in grund, grund
    assert gezeigter_fp in grund
    assert not spur.von("landen") and "abschluss_node" not in spur.knoten


def test_status_nennt_regel_go_am_regel_halt(tmp_path):
    """Die Fortsetz-Zeile von `graph_starter.py status` traegt am Regel-Halt
    `--regel-go` bereits als Platzhalter in der Kopierzeile (Runde 4: die
    erste Zeile mit nacktem go wuerde den Halt verbrauchen); ohne die
    Anlass-Markierung bleibt sie wie heute."""
    log = tmp_path / "h.log"
    log.write_text("Frage: {'anlass': '%s'}\n" % gp.REGEL_HALT_ANLASS,
                   encoding="utf-8")
    zeilen = gs._go_halt_fortsetz_zeilen(str(log), "dynamisch", None)
    assert zeilen[0] == ("Fortsetzen mit --fortsetzen go --regel-go "
                         "'<JJJJ-MM-TT Hans-Wortlaut>'"), zeilen
    assert any("Platzhalter" in z and "Hans' Go fehlt" in z for z in zeilen), \
        "die Erlaeruterung folgt der Kopierzeile"
    leer = tmp_path / "leer.log"
    leer.write_text("Frage: Beweislast\n", encoding="utf-8")
    zeilen2 = gs._go_halt_fortsetz_zeilen(str(leer), "dynamisch", None)
    assert not any("--regel-go" in z for z in zeilen2)


# --------------------------------------------------------------------------- #
# Beispiel 8 — Draft-first-Vorflug im Starter
# --------------------------------------------------------------------------- #

def _starter_mit_plan(tmp_path, monkeypatch, plan_text=None, auftrag=None):
    """Starter-Rig mit eigenem Plan-Doc-/Auftrags-Text (Vorflug (f))."""
    _modell_ok(monkeypatch)
    plan_rel = wurzeln.REL_VORHABEN + "/bauplaene/BAUPLAN_E1_PROBE.md"
    (tmp_path / plan_rel).parent.mkdir(parents=True)
    (tmp_path / plan_rel).write_text(
        plan_text or "# BAUPLAN E1\n\nOhne Regel-Pfad im Text.\n",
        encoding="utf-8", newline="")
    monkeypatch.setattr(gs, "REPO_ROOT", str(tmp_path))
    argv = _basis_args(tmp_path)
    if auftrag is not None:
        # NACH _basis_args schreiben — es setzt die Auftrags-Datei selbst.
        schreibe_bau_auftrag(tmp_path / "auftrag.md", auftrag)
    argv[argv.index("--plan-doc") + 1] = plan_rel
    return _run(monkeypatch, argv)


def test_beispiel_8_regel_pfad_im_dateien_block_des_plans_abgewiesen(
        tmp_path, monkeypatch, capsys, _ticket_kennung_fest):
    """Der Vorflug (f) liest im Plan-Doc den Block „Berührte Dateien"
    (`reno:dateien`) — dort ist ein Regel-Pfad eine Vorhabens-Nennung, auch
    in Code-Markierung."""
    rc, rec = _starter_mit_plan(
        tmp_path, monkeypatch,
        plan_text="# BAUPLAN E1\n\n<!-- reno:dateien -->\n"
                  "`docs/rules/beispiel.md`\n<!-- /reno:dateien -->\n")
    assert rc == 2, capsys.readouterr().out
    assert rec.calls == [], "nichts gestartet"
    err = capsys.readouterr().err
    assert "Regel-Datei im Plan/Auftrag" in err
    assert "docs/rules/" in err and "vor_bau" in err


def test_beispiel_8_regel_pfad_im_dateien_block_des_auftrags_abgewiesen(
        tmp_path, monkeypatch, capsys, _ticket_kennung_fest):
    """Der Bau-Auftrag wird DENSSELBEN Weg geprüft wie der Plan: ein
    Listen-Pfad im `reno:dateien`-Block weist den Start ohne `vor_bau` ab."""
    rc, rec = _starter_mit_plan(
        tmp_path, monkeypatch,
        auftrag="Baue etwas.\n\n<!-- reno:dateien -->\n"
                "docs/rules/beispiel.md\n<!-- /reno:dateien -->\n")
    assert rc == 2, capsys.readouterr().out
    assert rec.calls == [], "nichts gestartet"
    err = capsys.readouterr().err
    assert "Regel-Datei im Plan/Auftrag" in err
    assert "vor_bau" in err


@pytest.mark.parametrize("auftrag", [
    # Pfad in Backticks (die Schreibweise dieses Repos)
    "Baue etwas; fasße `docs/rules/beispiel.md` an.\n",
    # Pfad unmarkiert im Rohtext
    "Baue etwas; danach scripts/hooks/deny_policy.json anfassen.\n",
])
def test_beispiel_8_regel_pfad_im_auftrag_rohtext_kein_abweis(
        auftrag, tmp_path, monkeypatch, capsys, _ticket_kennung_fest):
    """Router-Entscheid Runde 4: der Rohtext-Scan wies schon den Start dieses
    Tickets ab, weil der Hauptplan „AGENTS.md" zitiert — fast jedes Papier
    zitiert Regel-Pfade. Der Vorflug sucht nur im `reno:dateien`-Block; ein
    Rohtext-Auftrag ohne Block nennt nichts und startet. Das Netz für die
    ungenannte Änderung ist der Halt (4) vor der Landung."""
    rc, rec = _starter_mit_plan(tmp_path, monkeypatch, auftrag=auftrag)
    assert rc == 0, capsys.readouterr().err
    assert rec.call_for("graph"), "der Lauf startet"


@pytest.mark.parametrize("plan_text", [
    # Pfad unmarkiert im Koerpertext (Zitat-Gewicht)
    "# BAUPLAN E1\n\nDer Draft-first-Satz nennt AGENTS.md als Quelle.\n",
    # Pfad in Backticks (die Schreibweise dieses Repos)
    "# BAUPLAN E1\n\nWir aendern `docs/rules/beispiel.md`.\n",
    # Pfad im Zaun
    "# BAUPLAN E1\n\n```\nscripts/hooks/deny_policy.json\n```\n",
    # Pfad in einem ANDEREN reno-Block (nicht reno:dateien)
    "# BAUPLAN E1\n\n<!-- reno:lage -->\ndocs/rules/beispiel.md\n"
    "<!-- /reno:lage -->\n",
])
def test_beispiel_8_regel_pfad_im_plan_koerpertext_kein_abweis(
        plan_text, tmp_path, monkeypatch, capsys, _ticket_kennung_fest):
    """Router-Entscheid Runde 4: der Vorflug sucht Listen-Pfade nur im Block
    „Berührte Dateien"; ein Regel-Pfad im Fließtext (Zitat, Verweis) weist
    NICHT ab — sonst bräuchte fast jeder Lauf ein Hans-Go vor dem Bau. Das
    Netz bleibt der Halt (4) vor der Landung."""
    rc, rec = _starter_mit_plan(tmp_path, monkeypatch, plan_text=plan_text)
    assert rc == 0, capsys.readouterr().err
    assert rec.call_for("graph"), "der Lauf startet"


def test_beispiel_8_dateien_block_mit_vor_bau_startet(
        tmp_path, monkeypatch, capsys, _ticket_kennung_fest):
    """Kontrolle zum Abweis: mit `--steuer-profil vor_bau` startet derselbe
    Plan (Draft-Go kommt spaeter am Profil-Halt, `--fortsetzen go:<plan_fp>`)."""
    _modell_ok(monkeypatch)
    plan_rel = wurzeln.REL_VORHABEN + "/bauplaene/BAUPLAN_E1_PROBE.md"
    (tmp_path / plan_rel).parent.mkdir(parents=True)
    (tmp_path / plan_rel).write_text(
        "# BAUPLAN E1\n\n<!-- reno:dateien -->\ndocs/rules/beispiel.md\n"
        "<!-- /reno:dateien -->\n", encoding="utf-8", newline="")
    monkeypatch.setattr(gs, "REPO_ROOT", str(tmp_path))
    argv = _basis_args(tmp_path) + ["--steuer-profil", "vor_bau"]
    argv[argv.index("--plan-doc") + 1] = plan_rel
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0, capsys.readouterr().out
    cmd = rec.call_for("graph")
    assert cmd and "--steuer-profil" in cmd \
        and cmd[cmd.index("--steuer-profil") + 1] == "vor_bau"


def test_beispiel_8_plan_ohne_regel_pfad_nennt_startet(
        tmp_path, monkeypatch, capsys, _ticket_kennung_fest):
    """Kontrolle zum vollen Text: ein Plan, der KEINEN Listen-Pfad nennt,
    startet ohne Abweisung."""
    rc, rec = _starter_mit_plan(
        tmp_path, monkeypatch,
        plan_text="# BAUPLAN E1\n\nNur Skripte und Tests unter scripts/.\n")
    assert rc == 0, capsys.readouterr().err
    assert rec.call_for("graph"), "der Lauf startet"


def test_vorflug_fortsetzen_wird_nicht_abgewiesen(tmp_path, monkeypatch):
    """Beim FORTSETZEN prueft der Vorflug (f) nicht: sonst wuerde der
    Fortsetz-Befehl (`--fortsetzen go:<plan_fp>` nach dem Draft-Go bzw.
    `--fortsetzen go --regel-go '<Wortlaut>'` am Regel-Halt) von einem Pfad
    im `reno:dateien`-Block des gebundenen Papiers totlaufen. Die
    Bau-Einstiegs-Entscheidung fiel beim Erst-Start; das Netz bleibt der
    Halt (b2) vor der Landung."""
    plan = tmp_path / "plan.md"
    plan.write_text("# BAUPLAN\n\n<!-- reno:dateien -->\nAGENTS.md, `docs/rules/`.\n"
                    "<!-- /reno:dateien -->\n", encoding="utf-8", newline="")
    monkeypatch.setattr(gs, "REPO_ROOT", str(tmp_path))
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("Baue etwas.\n", encoding="utf-8", newline="")
    basis = ["--plan-doc", str(plan), "--build-task-file", str(auftrag)]
    ohne = gs.build_parser().parse_args(basis)
    treffer = gs._vorflug_regel_draft(ohne, None)
    assert treffer and "Regel-Datei im Plan/Auftrag" in treffer, treffer
    mit = gs.build_parser().parse_args(basis + ["--fortsetzen", "go"])
    assert gs._vorflug_regel_draft(mit, None) is None, \
        "die vorgeschriebene Fortsetz-Zeile darf nicht totlaufen"


def test_beispiel_8_mit_vor_bau_startet_und_haelt_am_draft(
        tmp_path, monkeypatch, capsys, _ticket_kennung_fest):
    """Mit `--steuer-profil vor_bau` startet der Starter; der Graph haelt vor
    build_node auf dem Draft (Halt am Profil-Haltepunkt). Hier wird nur der
    Start belegt: das Kommando traegt vor_bau, der Starter erzeugt keinen
    Go-Wert (der kommt spaeter vom Menschen, `--fortsetzen go:<plan_fp>`)."""
    _modell_ok(monkeypatch)
    plan_rel = wurzeln.REL_VORHABEN + "/bauplaene/BAUPLAN_E1_PROBE.md"
    (tmp_path / plan_rel).parent.mkdir(parents=True)
    (tmp_path / plan_rel).write_text(
        "# BAUPLAN E1\n\nRegel-Aenderung unter docs/rules/ im Teil.\n",
        encoding="utf-8", newline="")
    monkeypatch.setattr(gs, "REPO_ROOT", str(tmp_path))
    argv = _basis_args(tmp_path) + ["--steuer-profil", "vor_bau"]
    argv[argv.index("--plan-doc") + 1] = plan_rel
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0, capsys.readouterr().out
    cmd = rec.call_for("graph")
    assert cmd and "--steuer-profil" in cmd and cmd[cmd.index("--steuer-profil") + 1] == "vor_bau"
    assert "--regel-go" not in cmd, "der Starter erzeugt keinen Go-Wert"
    assert gp.REGEL_PFADE  # die Liste ist die Quelle des Vorflugs


def test_beispiel_8_vor_bau_haelt_vor_build_node_und_go_fp_baut(
        lauf, tmp_path, monkeypatch):
    """Beispiel 8, zweite Haelfte: mit `--steuer-profil vor_bau` haelt der
    Graph VOR `build_node` auf dem Draft (das gebundene Plan-Dokument nennt
    den Regel-Pfad) — nacktes `go` baut nicht, `--fortsetzen go:<plan_fp>`
    schon."""
    state, _, _ = lauf
    fp_bis, ticket = _produktiv(state, tmp_path, monkeypatch)
    assert fp_bis  # die Bindung steht; der Draft-Case folgt
    # Der Draft-Case: das gebundene Plan-Dokument nennt den Regel-Pfad
    (ticket / PLAN_DOC).write_text(
        "# BAUPLAN Profil-Probe\n\nRegel-Aenderung unter docs/rules/ im "
        "Teil.\n", encoding="utf-8", newline="")
    fp, grund, _anzeige = gp._plan_pruefwert(str(ticket), [PLAN_DOC])
    assert fp, grund
    state["erwarteter_plan_fp"] = fp
    state["freigegebener_plan_fp"] = fp
    erster = gp.run(state, steuer_profil="vor_bau")
    assert erster["statisch_halt_vor"] == ["build_node"], erster
    assert erster.get("build_returncode") is None
    # #3187 W5: der Plan bleibt unveraendert; gebunden ist der Wert vor der Pruefung.
    assert gp._plan_pruefwert(str(ticket), [PLAN_DOC])[0] == fp
    assert erster["freigegebener_plan_fp"] == fp
    # nacktes go baut nicht (am Profil-Halt gilt go:<plan_fp>)
    blockiert = gp.run(state, fortsetzen="go", steuer_profil="test")
    assert blockiert.get("bau_go_block_grund"), blockiert
    assert blockiert.get("build_returncode") is None
    # die richtige Freigabe baut auf dem Draft
    fertig = gp.run(state, fortsetzen="go:" + fp, steuer_profil="test")
    assert fertig["build_returncode"] == 0


# --------------------------------------------------------------------------- #
# Nachbesserung Runde 4 — Kern-Einwand (R/C-Vor-Image), Hinweise (Abdeckung,
# Kopierzeile) und Router-Entscheid (reno-Block-Vorflug)
# --------------------------------------------------------------------------- #

def _rename_in_regel_pfad_anlegen(repo):
    """Rename `notiz.md` -> `docs/rules/notiz.md` mit kleiner Aenderung
    (R09x): `origin/main` steht an dem Commit VOR dem Rename."""
    (Path(repo) / "notiz.md").write_text(
        "".join("zeile %d\n" % i for i in range(1, 9)), encoding="utf-8",
        newline="")
    _git(Path(repo), "add", "notiz.md")
    _git(Path(repo), "commit", "-q", "-m", "notiz")
    _origin_main_auf_head_from(repo)
    (Path(repo) / "docs" / "rules").mkdir(parents=True, exist_ok=True)
    _git(Path(repo), "mv", "notiz.md", "docs/rules/notiz.md")
    (Path(repo) / "docs" / "rules" / "notiz.md").write_text(
        "zeile 1\nzeile 2\nzeile 3\nzeile 4\nzeile 5\nzeile 6\nzeile 7\n"
        "NEUE ZEILE\n", encoding="utf-8", newline="")
    _git(Path(repo), "add", "-A")
    _git(Path(repo), "commit", "-q", "-m", "verschoben und geaendert")


def test_rename_in_regel_pfad_liest_vor_image_ueber_die_quelle(tmp_path):
    """Runde 4 (Kern-Einwand): bei R/C ist der Treffer-Schluessel der
    Ziel-Pfad; den gibt es an der Merge-Basis nicht, `git show <Basis>:<Ziel>`
    scheiterte und `_regel_halt_antwort` verweigerte dann JEDES --regel-go —
    der Halt war nie zu oeffnen. Der Vor-Image-Stand kommt jetzt ueber den
    Quell-Pfad: ein kleiner Rename in den Regel-Ort haelt als Halt (4), ist
    kein Schnitt, und ein allgemeines --regel-go oeffnet."""
    repo = _temp_git_repo(tmp_path, name="repo_rename_in_regel")
    _rename_in_regel_pfad_anlegen(repo)
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"] is None, befund["fehler"]
    treffer = befund["treffer"]
    assert [t["pfad"] for t in treffer] == ["docs/rules/notiz.md"]
    assert treffer[0]["status"].startswith("R")
    assert not treffer[0]["loeschung"], treffer[0]
    assert not treffer[0]["schnitt"], treffer[0]
    assert gp.regel_go_abdeckung_fehler(
        "2026-11-16 allgemeines go", befund) is None


def test_rename_leser_fehler_bleibt_fail_closed(tmp_path, monkeypatch):
    """Kontrolle zum Quell-Pfad-Lesen: ein echter Lesefehler bei `git show`
    bleibt fail-closed (Fehler-Befund), nie ein stilles 'kein Schnitt'."""
    repo = _temp_git_repo(tmp_path, name="repo_rename_leser_fehler")
    _rename_in_regel_pfad_anlegen(repo)
    echt = gp.subprocess.run

    def mit_show_fehler(cmd, **kwargs):
        if "show" in cmd:
            return FakeCompletedProcess(
                128, "", "fatal: simulierter Lesefehler (Fixture)")
        return echt(cmd, **kwargs)

    monkeypatch.setattr(gp.subprocess, "run", mit_show_fehler)
    befund = gp._regel_diff_befund(repo)
    assert befund["fehler"], befund
    assert "nicht messbar" in befund["fehler"], befund["fehler"]


def _regel_rename_im_zweig(rig):
    """Dasselbe Rename-Muster im Ticket-Zweig des Rig (fuer den echten Lauf)."""
    _rename_in_regel_pfad_anlegen(rig.ticket)


def test_rename_in_regel_pfad_haelt_am_graphen_und_oeffnet(
        lauf, tmp_path, monkeypatch, spur, capsys):
    """Am echten Lauf: der Rename notiz.md -> docs/rules/notiz.md haelt vor
    der Landung als Halt (4) (kein Schnitt, kein git-Fehler), und `go` plus
    gueltiges --regel-go oeffnet — genau der Weg, der vor Runde 4 blockiert
    war."""
    rig = _rig(tmp_path, monkeypatch, spur)
    _regel_rename_im_zweig(rig)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    assert frage["anlass"] == gp.REGEL_HALT_ANLASS
    assert frage["regel_dateien"] == ["docs/rules/notiz.md"]
    assert frage["schnitte"] == [] and frage["loeschungen"] == []
    assert frage["regel_befund_fehler"] is None
    # nacktes Router-go endet benannt
    spur.knoten.clear()
    spur.aufrufe.clear()
    code = gp.main(_argv(rig, "--fortsetzen", "go"))
    err = _stderr(capsys)
    assert code == 1, err
    grund = rig.final[-1]["antwort_halt_grund"]
    assert "Halt (4): Hans' Go fehlt" in grund, grund
    # frischer Lauf (Einstieg landung zeigt denselben Halt), dann oeffnen
    code = gp.main(_argv(rig, "--von", "landung"))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    frage = rig.final[-1]["__interrupt__"][0].value
    assert frage["anlass"] == gp.REGEL_HALT_ANLASS
    # go + gueltiges --regel-go oeffnet
    code = gp.main(_argv(rig, "--fortsetzen", "go", "--regel-go",
                         "2026-11-16 Hans-Rename-Go"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.von("landen")
    assert rig.final[-1]["abschluss_ergebnis"] in ("gelandet", "nachzug_offen")


def test_abdeckung_wortgrenze_und_verneinung_binden_nicht():
    """Runde 4 (Hinweis): 'Schnitt <pfad>2' und 'kein Schnitt <pfad>' galten
    beim Teilstring-Vergleich als abgedeckt — die Angabe braucht jetzt die
    Wortgrenze nach dem Pfad (Ende/Leer/Satzzeichen ausser Pfadzeichen) und
    keine direkt vorangestellte Verneinung."""
    befund = {"fehler": None,
              "treffer": [{"pfad": "docs/rules/x.md", "status": "M",
                           "loeschung": False, "schnitt": True}],
              "diff": ""}
    for schlecht in ("2026-11-16 Schnitt docs/rules/x.md2: go",
                     "2026-11-16 Schnitt docs/rules/x.mdabc",
                     "2026-11-16 Schnitt docs/rules/x.md-x",
                     "2026-11-16 kein Schnitt docs/rules/x.md: go",
                     "2026-11-16 keine Löschung docs/rules/x.md",
                     "2026-11-16 nicht Schnitt docs/rules/x.md"):
        fehler = gp.regel_go_abdeckung_fehler(schlecht, befund)
        assert fehler and "Schnitt docs/rules/x.md" in fehler, schlecht
    for gut in ("2026-11-16 Schnitt docs/rules/x.md: go",
                "2026-11-16 Schnitt docs/rules/x.md, danach weiter",
                "2026-11-16 Schnitt docs/rules/x.md"):
        assert gp.regel_go_abdeckung_fehler(gut, befund) is None, gut
    # eine verneinte Stelle bindet nicht — ein gueltiges zweites Auftreten
    # reicht
    assert gp.regel_go_abdeckung_fehler(
        "2026-11-16 kein Schnitt docs/rules/x.md; Schnitt docs/rules/x.md go",
        befund) is None
