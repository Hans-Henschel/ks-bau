# ruff: noqa: F811  (Fixture `lauf` kommt per Import, Tests nennen sie als Argument)
"""Abgenommene Beispiele zu SYS-GRAPH-PFLEGE-01 (Ticket #1035): Teile des Graphen.

Unabhaengig vom Bauer geschrieben, gegen den Wortlaut der Beispiele in
`BAUPLAN_SYS-GRAPH-PFLEGE-01.md` (Archiv) ("Beispiele zur
Abnahme"). Echte Graph-Laeufe (`gp.main` / `gp.run`); Modelle und Pruefer sind
die Grenze (Attrappe fuer `subprocess.run`), Git laeuft echt in einem
Wegwerf-Ticket-Ordner.

Beispiel 7 (`git diff scripts/` bleibt leer) ist Sichtpruefung in E5.
"""
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert test_graph_prototype_w_graph2 und faehrt den echten Graph mit Checkpoint-DB und git im Wegwerf-Ordner; die Beispiele pruefen genau diese Prozessgrenze, eine Attrappe wuerde sie nicht belegen",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

from test_graph_prototype_w_graph2 import (  # noqa: F401  (Fixtures + Helfer)
    FakeCompletedProcess, _e2_go_stdout, _kein_echter_hauptordner, gp,
)
from test_graph_prototype_w_graph2 import (  # noqa: F401
    _NOGO_LESER_FORM_1, _nogo_leser_finding, _no_go_stdout, _wb3_finding,
    _wb3_gc_stdout,
)
from test_graph_steuer_profil import (  # noqa: F401
    PLAN_DOC, _ECHTE_RUN, _produktiv, lauf,
)
from _prozess import schreibe_bau_auftrag  # noqa: E402
import graph_starter as gs

_KNOTEN = ("plan_node", "plandoc_node", "kontra_node", "treue_node",
           "antwort_halt_node", "gegencheck_node", "build_node",
           "uebernahme_node", "commit_node", "test_node", "pruefen_node",
           "eskalation_node", "abbruch_node", "abschluss_node")


def _git(ordner, *args):
    return _ECHTE_RUN(["git", "-C", str(ordner), *args], check=True,
                      capture_output=True, text=True, encoding="utf-8")


def _etikett(namen):
    """Was ein Unterprozess-Aufruf ist (nur fuer die Spur, nicht fuer Verhalten)."""
    if namen[0] == "git":
        return "git"
    if str(gp.KONTRA_SCRIPT) in namen:
        return "treue" if "treue" in namen else "kontra"
    if str(gp.GEGENCHECK_SCRIPT) in namen:
        return "plan-gc" if "plan" in namen else "audit"
    if str(gp.BUILD_SCRIPT) in namen:
        return "bau"
    if "pytest" in namen:
        return "pytest"
    if any(n.endswith("ticket_sitzung.py") for n in namen):
        return "landen"
    return "sonst"


class _Spur:
    """Welche Knoten liefen, welche Unterprozesse wurden gerufen."""

    def __init__(self):
        self.knoten = []
        self.aufrufe = []
        self.bau_schreibt = None   # (ordner, dateiname) -> der Bau aendert etwas

    def von(self, etikett):
        return [a for a in self.aufrufe if a[0] == etikett]

    def etiketten(self):
        return [a[0] for a in self.aufrufe if a[0] != "git"]


@pytest.fixture
def spur(monkeypatch):
    """Spur-Zaehler ueber Knoten und Unterprozessen; baut auf der `lauf`-Grenze
    auf (Modelle = Attrappe), laesst aber echtes git durch."""
    s = _Spur()
    for name in _KNOTEN:
        echt = getattr(gp, name)

        def _mit_spur(state, _n=name, _f=echt):
            s.knoten.append(_n)
            return _f(state)

        monkeypatch.setattr(gp, name, _mit_spur)
    return s


def _runner_einhaengen(monkeypatch, spur, antwort=None):
    """`subprocess.run` des Graphen: git echt, Modelle/pytest/Pruefer Attrappe.
    `antwort(etikett, cmd)` darf einen eigenen Rueckgabewert liefern."""
    attrappe = gp.subprocess.run

    def runner(cmd, *a, **kw):
        namen = [str(c) for c in cmd]
        etikett = _etikett(namen)
        spur.aufrufe.append((etikett, namen))
        if etikett == "git":
            return _ECHTE_RUN(cmd, *a, **kw)
        if etikett == "landen":
            return FakeCompletedProcess(0, "gelandet (Attrappe)")
        if etikett == "bau" and spur.bau_schreibt:
            ordner, datei = spur.bau_schreibt
            Path(ordner, datei).write_text("Bau-Ergebnis\n", encoding="utf-8")
        if antwort:
            eigen = antwort(etikett, namen)
            if eigen is not None:
                return eigen
        return attrappe(cmd, *a, **kw)

    monkeypatch.setattr(gp.subprocess, "run", runner)


def _ticket_vorbereiten(ticket, eigener_commit):
    """Ticket-Ordner mit Git-Kennung; `origin/main` zeigt auf den Ausgangs-Commit.
    `eigener_commit`: der Zweig traegt danach einen Commit mehr als `origin/main`."""
    _git(ticket, "config", "user.email", "t@t")
    _git(ticket, "config", "user.name", "t")
    _git(ticket, "update-ref", "refs/remotes/origin/main", "HEAD")
    if eigener_commit:
        (ticket / "eigen.txt").write_text("eigener Commit\n", encoding="utf-8")
        _git(ticket, "add", "eigen.txt")
        _git(ticket, "commit", "-q", "-m", "eigener Commit")


def _commits_seit_origin(ticket):
    return int(_git(ticket, "rev-list", "--count", "origin/main..HEAD").stdout)


def _ticket_state(state, tmp_path, monkeypatch, eigener_commit=True):
    """Produktiver Ticket-Lauf wie in den Profil-Beispielen, plus Git-Kennung."""
    fp, ticket = _produktiv(state, tmp_path, monkeypatch)
    _ticket_vorbereiten(ticket, eigener_commit)
    state["welle_id"] = state["set_id"] = "ticket-4711"
    return fp, ticket


def _stderr(capsys):
    return capsys.readouterr().err


# --------------------------------------------------------------------------- #
# Beispiel 1 — nur Bau
# --------------------------------------------------------------------------- #

def test_beispiel_01_von_bau_bis_bau_nur_bauplatz_bau_uebernahme_commit(
        lauf, tmp_path, monkeypatch, spur, capsys):
    state, _, _ = lauf
    fp, ticket = _ticket_state(state, tmp_path, monkeypatch)
    vorher = _commits_seit_origin(ticket)
    spur.bau_schreibt = (ticket, "bau_ergebnis.txt")
    _runner_einhaengen(monkeypatch, spur)
    out = gp.run(state, von="bau", bis="bau")
    # nur Bauplatz-Pruefung, Bau, Uebernahme, Commit
    assert spur.knoten == ["plan_node", "build_node", "uebernahme_node",
                           "commit_node"], spur.knoten
    # kein Kontra, keine Treue, kein Plan-Gegencheck, kein Test, kein Audit
    assert spur.etiketten() == ["bau"], spur.etiketten()
    # der Commit ist echt
    assert _commits_seit_origin(ticket) == vorher + 1
    assert _git(ticket, "log", "-1", "--format=%s").stdout.strip() == \
        "Ticket #4711: Bau Runde 1"
    assert "bau_ergebnis.txt" in _git(
        ticket, "show", "--stat", "--format=", "HEAD").stdout
    assert out["teil_ende_vor"] == "test_node"
    assert out.get("test_returncode") is None
    assert "[TEIL] von bau bis bau — läuft: bau — ausgelassen:" in _stderr(capsys)


# --------------------------------------------------------------------------- #
# main()-Rig: echter Aufruf wie der Starter ihn macht (Exit-Codes, Meldungen)
# --------------------------------------------------------------------------- #

class _Rig(SimpleNamespace):
    pass


def _rig(tmp_path, monkeypatch, spur, eigener_commit=True, plan_text=None,
         antwort=None, mit_bau_datei=True):
    """Ticket-Ordner `tickets/4711` mit Zweig, Plan-Dokument, Auftrags- und
    Pruef-Datei; `gp.run` zeichnet sein Ergebnis auf; Modelle sind Attrappe."""
    import wurzeln
    from test_graph_steuer_profil import _ticket_ordner, PLAN_TEXT
    ticket = _ticket_ordner(tmp_path)
    (ticket / PLAN_DOC).parent.mkdir(parents=True, exist_ok=True)
    (ticket / PLAN_DOC).write_text(plan_text or PLAN_TEXT, encoding="utf-8",
                                   newline="")
    _ticket_vorbereiten(ticket, eigener_commit)
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths",
                        lambda out: [])
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task, "Fixture-Bau")
    pruef = tmp_path / "pruef.md"
    pruef.write_text("Pruefung", encoding="utf-8")
    (ticket / "tests").mkdir(exist_ok=True)
    if mit_bau_datei:
        spur.bau_schreibt = (ticket, "bau_ergebnis.txt")
    # Attrappen-Grenze wie in der `lauf`-Fixture
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fixture-head")
    _runner_einhaengen(monkeypatch, spur, antwort)
    rig = _Rig(ticket=ticket, task=task, pruef=pruef, final=[], spur=spur,
               tmp=tmp_path)
    echt_run = gp.run

    def aufzeichnend(*a, **kw):
        ergebnis = echt_run(*a, **kw)
        rig.final.append(ergebnis)
        return ergebnis

    monkeypatch.setattr(gp, "run", aufzeichnend)
    return rig


def _argv(rig, *extra, plan=True, welle="ticket-4711"):
    argv = [
        "--welle-id", welle, "--set-id", welle, "--produktiv",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", str(rig.task),
        "--build-out-dir", str(rig.ticket),
        "--test-path", str(rig.ticket / "tests"),
        "--native", "claude", "--prompt-file", str(rig.pruef),
        "--workspace-root", str(rig.ticket),
        "--plan-tor", "scharf", "--test-tor", "scharf", "--eskalation", "on",
        "--e2-rueckkanal", "scharf", "--e1-bau-ausgabe", "scharf",
        "--e3-laufzeit-melder", "scharf",
        "--checkpoint-db", str(rig.tmp / "cp.sqlite"),
    ]
    if plan:
        argv += ["--plan-docs", PLAN_DOC]
    return argv + list(extra)


def test_beispiel_01_main_endet_mit_exit_0(lauf, tmp_path, monkeypatch, spur,
                                           capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    vorher = _commits_seit_origin(rig.ticket)
    code = gp.main(_argv(rig, "--von", "bau", "--bis", "bau"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.knoten == ["plan_node", "build_node", "uebernahme_node",
                           "commit_node"], spur.knoten
    assert spur.etiketten() == ["bau"]
    assert _commits_seit_origin(rig.ticket) == vorher + 1


# --------------------------------------------------------------------------- #
# Beispiel 2 — nur das Audit
# --------------------------------------------------------------------------- #

def test_beispiel_02_von_pruefung_bis_pruefung_nur_das_audit(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur, eigener_commit=True)
    code = gp.main(_argv(rig, "--von", "pruefung", "--bis", "pruefung"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.etiketten() == ["audit"], spur.etiketten()
    assert not spur.von("bau") and not spur.von("pytest")
    assert "build_node" not in spur.knoten and "test_node" not in spur.knoten
    assert "pruefen_node" in spur.knoten


# --------------------------------------------------------------------------- #
# Beispiel 4 — Zweig ohne eigenen Commit
# --------------------------------------------------------------------------- #

def test_beispiel_04_zweig_ohne_eigenen_commit_endet_vor_dem_audit(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur, eigener_commit=False)
    assert _commits_seit_origin(rig.ticket) == 0
    code = gp.main(_argv(rig, "--von", "pruefung"))
    captured = capsys.readouterr()
    assert code == 1, captured
    assert "kein Commit auf dem Zweig" in captured.err + captured.out
    assert spur.etiketten() == [], spur.etiketten()   # kein Audit, kein Modell
    assert "pruefen_node" not in spur.knoten
    assert spur.knoten == ["plan_node"], spur.knoten


# --------------------------------------------------------------------------- #
# Beispiel 5 — Log-Zeile und Lauf-Zeile am Ticket aus demselben Lauf
# --------------------------------------------------------------------------- #

_TEIL_LOG = ("[TEIL] von bau bis pruefung — läuft: bau, test, pruefung — "
             "ausgelassen: plan (nur Bauplatz-Prüfung lief), kontra, treue, "
             "gegencheck, landung")
_TEIL_AUSGELASSEN = ("plan (nur Bauplatz-Prüfung lief), kontra, treue, "
                     "gegencheck, landung")


def test_beispiel_05_log_zeile_und_lauf_zeile_am_ticket(
        lauf, tmp_path, monkeypatch, spur, capsys):
    import ticket_sitzung
    rig = _rig(tmp_path, monkeypatch, spur)
    argv = _argv(rig, "--von", "bau", "--bis", "pruefung")
    code = gp.main(argv)
    err = _stderr(capsys)
    assert code == 0, err
    # im Log: die Zeile, wortgleich und als ganze Zeile
    assert _TEIL_LOG in [z.strip() for z in err.splitlines()], err
    # am Ticket: die Lauf-Zeile aus DENSELBEN Graph-Argumenten wie der Lauf
    kommentare = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(ticket_sitzung, "_gh", lambda *a: kommentare.append(a))
    with open(tmp_path / "lauf.log", "w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("42", "lauf-1", code, log,
                                 teil=gs._teil_des_laufs(argv))
    assert len(kommentare) == 1
    assert kommentare[0][4] == (
        "Graph-Lauf lauf-1: Teil fertig · von bau bis pruefung · ausgelassen: "
        + _TEIL_AUSGELASSEN)


# --------------------------------------------------------------------------- #
# Beispiel 6 — ohne --von/--bis: die heutige Kette, keine [TEIL]-Zeile
# --------------------------------------------------------------------------- #

def test_beispiel_06_ohne_von_bis_laeuft_die_heutige_kette(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.knoten[0] == "plan_node" and spur.knoten[-1] == "abschluss_node"
    kette = ["plan_node", "kontra_node", "treue_node", "antwort_halt_node",
             "gegencheck_node", "build_node", "uebernahme_node", "commit_node", "test_node",
             "eskalation_node", "pruefen_node", "eskalation_node",
             "abschluss_node"]
    assert spur.knoten == kette, spur.knoten
    assert spur.etiketten() == ["kontra", "treue", "plan-gc", "bau", "pytest",
                                "audit", "landen"], spur.etiketten()
    assert "[TEIL]" not in err
    assert rig.final[0].get("teil") is None
    assert not rig.final[0].get("teil_ende_vor")


def test_beispiel_06_lauf_zeile_ohne_teil_wortgleich_zu_heute(monkeypatch, tmp_path):
    import ticket_sitzung
    argv = ["--welle-id", "ticket-42", "--set-id", "ticket-42",
            "--build-cli", "opencode", "--build-model", "m",
            "--build-task-file", "t.md", "--build-out-dir", "/tmp/o",
            "--test-path", "/tmp/o/t.py", "--native", "claude",
            "--prompt-file", "pr.md", "--plan-docs", "p.md"]
    assert gs._teil_des_laufs(argv) is None
    for code, wort in ((0, "gelandet"), (2, "Halt"), (1, "Fehlerende")):
        kommentare = []
        monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
        monkeypatch.setattr(ticket_sitzung, "_gh", lambda *a: kommentare.append(a))
        with open(tmp_path / "lauf.log", "w", encoding="utf-8") as log:
            gs._lauf_zeile_schreiben("42", "lauf-1", code, log,
                                     teil=gs._teil_des_laufs(argv))
        assert kommentare[0][4] == "Graph-Lauf lauf-1: " + wort


# --------------------------------------------------------------------------- #
# Beispiel 8 — Unter-Ticket eines geprueften Eltern-Plans (Fall 55-t883)
# --------------------------------------------------------------------------- #

def test_beispiel_08_von_bau_mit_plan_doc_keine_plan_pruefung_bau_und_audit(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    code = gp.main(_argv(rig, "--von", "bau"))
    err = _stderr(capsys)
    assert code == 0, err
    # keine der drei Plan-Pruefungen
    for aus in ("kontra", "treue", "plan-gc"):
        assert not spur.von(aus), aus
    for aus in ("kontra_node", "treue_node", "gegencheck_node"):
        assert aus not in spur.knoten, aus
    # der Bau laeuft, das Audit nach dem Bau laeuft
    assert spur.etiketten() == ["bau", "pytest", "audit", "landen"], \
        spur.etiketten()
    assert spur.etiketten().index("bau") < spur.etiketten().index("audit")


# --------------------------------------------------------------------------- #
# Beispiel 9 — Einzel-Welle mit `--konzept-doc keins` ohne Ziel-Karte (56-t970)
# --------------------------------------------------------------------------- #

_B9_FEHLT = ("Ziel-Karte fehlt — für eine Einzel-Welle ohne Konzept die Zeile "
             "„entfällt, Stufe klein, weil …“ eintragen")


def test_beispiel_09_keins_ohne_ziel_karte_laut_vor_der_treue_kein_gc_kein_bau(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur,
               plan_text="# BAUPLAN — X\n\nEinzel-Welle, keine Karte.\n")
    code = gp.main(_argv(rig, "--konzept-doc", "keins",
                         "--hauptplan-doc", PLAN_DOC))
    captured = capsys.readouterr()
    assert code == 1, captured.err + captured.out
    assert len(spur.von("kontra")) == 1, spur.etiketten()   # Kontra laeuft
    assert not spur.von("treue"), spur.etiketten()
    assert not spur.von("plan-gc") and not spur.von("bau"), spur.etiketten()
    assert "gegencheck_node" not in spur.knoten
    assert "build_node" not in spur.knoten
    grund = rig.final[0].get("vorfeld_block_grund")
    assert grund and grund.startswith(_B9_FEHLT), grund
    assert "[VORFELD-TREUE] " + grund in captured.err
    assert rig.final[0].get("freigegebener_plan_fp") is None


def test_beispiel_09_keins_mit_stufe_klein_zeile_treue_entfaellt_freigabe_frei(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur,
               plan_text="# BAUPLAN — X\n\n## Ziel-Karte\n"
                         "entfällt, Stufe klein, weil Einzel-Welle ohne Konzept\n")
    code = gp.main(_argv(rig, "--konzept-doc", "keins",
                         "--hauptplan-doc", PLAN_DOC))
    err = _stderr(capsys)
    assert len(spur.von("kontra")) == 1, spur.etiketten()
    assert not spur.von("treue"), spur.etiketten()     # entfaellt
    final = rig.final[0]
    grund = final.get("treue_entfaellt_grund")
    assert isinstance(grund, str) and "Stufe klein" in grund, grund
    assert "[VORFELD-TREUE] " + grund in err or grund in err
    assert final.get("treue_geprueft_von") is None
    assert len(spur.von("plan-gc")) == 1, spur.etiketten()
    assert final.get("freigabe_block_grund") is None
    assert final.get("freigegebener_plan_fp")
    assert "Freigabe programmgesteuert verweigert" not in err
    assert "[FREIGABE] Treue entfällt: " + grund in err
    assert spur.von("bau"), spur.etiketten()
    assert code == 0, err


# --------------------------------------------------------------------------- #
# Beispiel 10 — Plan-Datei aendert sich im Lauf (Fall 57-t976)
# --------------------------------------------------------------------------- #

def test_beispiel_10_plan_aenderung_im_lauf_endet_vor_dem_naechsten_knoten(
        lauf, tmp_path, monkeypatch, spur, capsys):
    def plan_aendern(etikett, namen):
        if etikett == "bau":
            Path(rig.ticket, PLAN_DOC).write_text("# Andere Fassung\n",
                                                  encoding="utf-8")
        return None

    # Ticket #1863 (Anpassung aus Hans' Entscheid „Weg 2 + 3“): die Kern-Absicht
    # „endet vor dem naechsten Knoten“ bleibt; nur die Form des Endes aendert
    # sich — benannter Halt (Exit 1) und ein Sicherungs-Commit statt RuntimeError.
    rig = _rig(tmp_path, monkeypatch, spur, antwort=plan_aendern)
    vorher = _commits_seit_origin(rig.ticket)
    code = gp.main(_argv(rig, "--von", "bau"))
    err = capsys.readouterr().err
    assert code == 1, err
    grund = rig.final[0].get("uebernahme_block_grund")
    assert grund and "Plan seit der Prüfung geändert" in grund, grund
    assert "Plan seit der Prüfung geändert" in err
    # bis dahin: Kontra, Treue, Plan-Gegencheck liefen nicht; nach dem Bau
    # lief kein weiterer Unterprozess ausser der Sicherung (genau ein Commit mehr)
    for aus in ("kontra", "treue", "plan-gc"):
        assert not spur.von(aus), aus
    assert spur.etiketten() == ["bau"], spur.etiketten()
    assert _commits_seit_origin(rig.ticket) == vorher + 1
    assert "gesichert" in _git(rig.ticket, "log", "-1", "--format=%s").stdout
    assert "uebernahme_node" in spur.knoten
    assert "commit_node" not in spur.knoten and "test_node" not in spur.knoten


# --------------------------------------------------------------------------- #
# Beispiel 11 — wartender Halt, ueberarbeitete Fassung, `--halt-verwerfen` (38)
# --------------------------------------------------------------------------- #

_NEUE_FASSUNG = "# BAUPLAN Profil-Probe\n\nUeberarbeitete Fassung nach NO-GO.\n"


def test_beispiel_11_halt_verwerfen_von_gegencheck_neue_fassung_dann_bau(
        lauf, tmp_path, monkeypatch, spur, capsys):
    gesehen = []
    zustand = {"nogo": True}

    def plan_gc(etikett, namen):
        if etikett != "plan-gc":
            return None
        pfad = Path(namen[namen.index("--prompt-file") + 1])
        if not pfad.is_absolute():
            pfad = rig.ticket / pfad
        gesehen.append(pfad.read_text(encoding="utf-8"))
        if zustand["nogo"]:
            return FakeCompletedProcess(2, _wb3_gc_stdout(
                [_wb3_finding("m1", "GO"),
                 _nogo_leser_finding("m2", _NOGO_LESER_FORM_1)],
                exit_verdict="NO-GO"))
        return FakeCompletedProcess(0, _e2_go_stdout())

    rig = _rig(tmp_path, monkeypatch, spur, antwort=plan_gc)
    # E6 (#2225): der Antwort-Halt schreibt jetzt eine Spur am Ticket (gh); hier
    # zaehlt nur die Spur der Stationen, die Halt-Spur ist in test_graph_pflege01_e6_beispiele
    # abgedeckt.
    monkeypatch.setattr(gp, "_antwort_halt_spur", lambda *a, **k: None)
    teil = ("--von", "gegencheck", "--bis", "bau")
    # Vorlauf: bindendes NO-GO fuehrt in den wartenden Antwort-Halt
    code = gp.main(_argv(rig, *teil))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    assert "[ANTWORT-HALT]" in out.out
    assert spur.etiketten() == ["plan-gc"], spur.etiketten()
    assert gp.bau_go_wartet(rig.final[-1])
    # Ueberarbeitete Fassung; ohne den Schalter weist ein neuer Lauf ab
    Path(rig.ticket, PLAN_DOC).write_text(_NEUE_FASSUNG, encoding="utf-8")
    zustand["nogo"] = False
    spur.aufrufe.clear()
    spur.knoten.clear()
    gesehen.clear()
    code = gp.main(_argv(rig, *teil))
    out = capsys.readouterr()
    assert code == 1 and "--halt-verwerfen" in out.err + out.out
    assert spur.etiketten() == [], spur.etiketten()
    # Die Aufgabe: `--von gegencheck --halt-verwerfen`
    code = gp.main(_argv(rig, *teil, "--halt-verwerfen"))
    err = _stderr(capsys)
    assert code == 0, err
    assert "AUSDRUECKLICH verworfen (--halt-verwerfen)" in err
    # Kontra und Treue laufen nicht
    assert not spur.von("kontra") and not spur.von("treue")
    assert "kontra_node" not in spur.knoten and "treue_node" not in spur.knoten
    # beide Plan-Pruefer lesen die neue Fassung (ein Lauf, beide Pruefer)
    assert gesehen == [_NEUE_FASSUNG], gesehen
    final = rig.final[-1]
    assert final["plan_gc_report"]["laeufe"][0]["pruefer_anzahl"] == 2
    # danach baut der Lauf
    assert spur.etiketten() == ["plan-gc", "bau"], spur.etiketten()
    assert final["build_returncode"] == 0 and final["teil_ende_vor"] == "test_node"


# --------------------------------------------------------------------------- #
# Beispiel 12 — Plan-Pruefer fiel aus, "1 von 2" (Fall 56-t967)
# --------------------------------------------------------------------------- #

def test_beispiel_12_von_gegencheck_nur_plan_gegencheck_ein_pruefer_bleibt_aus(
        lauf, tmp_path, monkeypatch, spur, capsys):
    zustand = {"ausfall": True}

    def plan_gc(etikett, namen):
        if etikett != "plan-gc":
            return None
        if zustand["ausfall"]:
            return FakeCompletedProcess(1, _wb3_gc_stdout(
                [_wb3_finding("m1", "GO"),
                 _wb3_finding("m2", None, sauber=False)]))
        return FakeCompletedProcess(0, _e2_go_stdout())

    rig = _rig(tmp_path, monkeypatch, spur, antwort=plan_gc)
    # bleibt es bei 1 von 2: der Lauf endet benannt vor dem Bau
    code = gp.main(_argv(rig, "--von", "gegencheck"))
    captured = capsys.readouterr()
    assert code == 1, captured.err + captured.out
    assert set(spur.etiketten()) == {"plan-gc"}, spur.etiketten()
    assert not spur.von("kontra") and not spur.von("treue")
    assert not spur.von("bau") and "build_node" not in spur.knoten
    block = rig.final[-1]["freigabe_block_grund"]
    assert "Freigabe programmgesteuert verweigert" in block
    assert "Plan-Gegencheck: geprueft von weniger als 2 Pruefern" in block
    assert "[FREIGABE] ⛔ Lauf vor dem Bau beendet" in captured.out
    # kommt der zweite Pruefer zurueck: wieder nur der Plan-Gegencheck, frei
    zustand["ausfall"] = False
    spur.aufrufe.clear()
    spur.knoten.clear()
    code = gp.main(_argv(rig, "--von", "gegencheck", "--bis", "gegencheck"))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.etiketten() == ["plan-gc"], spur.etiketten()
    final = rig.final[-1]
    assert final["freigabe_block_grund"] is None
    assert final["freigegebener_plan_fp"] and final["teil_ende_vor"] == "build_node"
    assert "build_node" not in spur.knoten


# --------------------------------------------------------------------------- #
# Beispiel 13 — Profil `--steuer-profil vor_bau`: Halt mit Exit 2
# --------------------------------------------------------------------------- #

def _plan_fp(rig):
    fp, grund, _anzeige = gp._plan_pruefwert(str(rig.ticket), [PLAN_DOC])
    assert fp, grund
    return fp


def test_beispiel_13_halt_vor_dem_bau_exit_2_fingerabdruck_dann_go_baut(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    fp = _plan_fp(rig)
    code = gp.main(_argv(rig, "--von", "bau", "--steuer-profil", "vor_bau"))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    assert "Plan-Fingerabdruck: %s" % fp in out.out
    assert "Fortsetzen mit --fortsetzen go:%s" % fp in out.out
    assert spur.etiketten() == [], spur.etiketten()     # vor dem Bau
    assert "build_node" not in spur.knoten
    assert rig.final[-1]["statisch_halt_vor"] == ["build_node"]
    # `--fortsetzen go:<fp>` baut; der Teil (von bau, bis landung) bleibt
    spur.knoten.clear()
    code = gp.main(_argv(rig, "--fortsetzen", "go:%s" % fp))
    err = _stderr(capsys)
    assert code == 0, err
    assert spur.etiketten() == ["bau", "pytest", "audit", "landen"], \
        spur.etiketten()
    assert not spur.von("kontra") and not spur.von("treue") \
        and not spur.von("plan-gc")
    assert rig.final[-1]["teil"]["von"] == "bau"
    assert rig.final[-1]["teil"]["bis"] == "landung"


def test_beispiel_13_fortsetzen_behaelt_das_ende_des_teils(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    fp = _plan_fp(rig)
    code = gp.main(_argv(rig, "--von", "bau", "--bis", "bau",
                         "--steuer-profil", "vor_bau"))
    out = capsys.readouterr()
    assert code == 2, out.err + out.out
    assert spur.etiketten() == []
    code = gp.main(_argv(rig, "--fortsetzen", "go:%s" % fp))
    err = _stderr(capsys)
    assert code == 0, err
    # gebaut und committet, dann Ende des Teils: kein Test, kein Audit, keine Landung
    assert spur.etiketten() == ["bau"], spur.etiketten()
    assert rig.final[-1]["teil_ende_vor"] == "test_node"
    assert "test_node" not in spur.knoten and "pruefen_node" not in spur.knoten


# --------------------------------------------------------------------------- #
# Beispiel 14 — Audit-NO-GO, Bau liegt ausserhalb des Teils
# --------------------------------------------------------------------------- #

def test_beispiel_14_audit_nogo_will_zum_bau_zurueck_ende_exit_1_kein_bau(
        lauf, tmp_path, monkeypatch, spur, capsys):
    def audit_nogo(etikett, namen):
        if etikett == "audit":
            return FakeCompletedProcess(2, _no_go_stdout())
        return None

    rig = _rig(tmp_path, monkeypatch, spur, antwort=audit_nogo)
    code = gp.main(_argv(rig, "--von", "test", "--bis", "pruefung"))
    captured = capsys.readouterr()
    assert code == 1, captured.err + captured.out
    assert "liegt außerhalb des Teils" in captured.out
    assert "Bau liegt außerhalb des Teils (von test bis pruefung)" in captured.out
    # benannt statt Bau: kein Bau-Modell, kein build_node
    assert not spur.von("bau"), spur.etiketten()
    assert "build_node" not in spur.knoten
    assert spur.von("audit") and spur.von("pytest")
