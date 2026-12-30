"""Ticket #1266: Commit-Knoten — Kern-Budget-Go und Selbst-Commit.

Abnahme-Beispiele 1-7 aus PLAN_1266 (die Nummer steht im Testnamen). Alles in
Wegwerf-Git-Ordnern (`tmp_path`), kein Netz; die globale Codex-Datei kommt
ueber `KS_CODEX_GLOBAL_AGENTS` statt ueber das echte Home. Beispiel 1 und 2
fahren den echten Kern-Budget-Waechter als `commit-msg`-Hook des Wegwerf-Repos.
"""
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Commit-Knoten wird gegen echte Wegwerf-Git-Repos gefahren, "
                         "Beispiel 1/2 mit dem echten Kern-Budget-Waechter als Git-Hook",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = str(REPO_ROOT / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import graph_prototype_w_graph2 as g  # noqa: E402
import graph_starter as gs  # noqa: E402
import start_hilfe  # noqa: E402

KERN_BUDGET = REPO_ROOT / "scripts" / "hooks" / "checks" / "kern_budget.py"
GO_WERT = "2026-11-05 Hans: Ja, Kern darf wachsen"
WELLE = "ticket-4711"


def _git(wurzel, *args):
    cp = subprocess.run(["git", "-C", str(wurzel), *args], capture_output=True,
                        text=True, encoding="utf-8", errors="replace",
                        stdin=subprocess.DEVNULL, timeout=15,
                        **start_hilfe.verborgen_kwargs())
    assert cp.returncode == 0, cp.stdout + cp.stderr
    return cp


def _kopf(wurzel):
    return _git(wurzel, "rev-parse", "HEAD").stdout.strip()


def _state(wurzel, **over):
    st = {"welle_id": WELLE, "set_id": WELLE, "workspace_root": str(wurzel),
          "build_returncode": 0, "bau_commits": 0}
    st.update(over)
    return st


@pytest.fixture
def ticket_ordner(tmp_path, monkeypatch):
    """Echter Git-Ordner `<tmp>/4711` auf `ticket/4711-probe` mit einem Commit;
    die Produktiv-Sicherungen sind hier nicht Gegenstand."""
    for name, wert in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@t"),
                       ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@t")):
        monkeypatch.setenv(name, wert)
    monkeypatch.setenv("KS_CODEX_GLOBAL_AGENTS", str(tmp_path / "keine_globale.md"))
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    wurzel = tmp_path / "4711"
    wurzel.mkdir()
    _git(wurzel, "init", "-q", "-b", "ticket/4711-probe")
    Path(wurzel, "a.txt").write_text("alt\n", encoding="utf-8")
    _git(wurzel, "add", "-A")
    _git(wurzel, "commit", "-q", "-m", "Anfang")
    return wurzel


def _agents(nbytes):
    """AGENTS.md mit genau <nbytes> Byte, Zeilen < 400 Zeichen, mit Start-Marker."""
    m = (nbytes - 20) // 100
    kopf = "KS-KERNEL:BEGIN" + "x" * (nbytes - 100 * m - 1 - len("KS-KERNEL:BEGIN"))
    text = kopf + "\n" + ("y" * 99 + "\n") * m
    assert len(text.encode()) == nbytes
    return text


def _kern_ueber_budget(wurzel):
    """main-Stand 30000 B (origin/main), echter Waechter als commit-msg-Hook,
    dann waechst AGENTS.md im Arbeitsbaum auf 30500 B (ueber der Sperrklinke,
    unter 32768 B)."""
    Path(wurzel, "AGENTS.md").write_text(_agents(30000), encoding="utf-8", newline="")
    _git(wurzel, "add", "AGENTS.md")
    _git(wurzel, "commit", "-q", "-m", "Kern-Stand")
    _git(wurzel, "update-ref", "refs/remotes/origin/main", "HEAD")
    hook = Path(wurzel, ".git", "hooks", "commit-msg")
    hook.write_text('#!/bin/sh\nexec "%s" "%s" --nachricht-datei "$1"\n'
                    % (Path(sys.executable).as_posix(), KERN_BUDGET.as_posix()),
                    encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    Path(wurzel, "AGENTS.md").write_text(_agents(30500), encoding="utf-8", newline="")


# --------------------------------------------------------------------------- #
# Fehler 1 — Kern-Budget-Go
# --------------------------------------------------------------------------- #

def test_beispiel_1_go_steht_in_der_commit_nachricht_und_waechter_laesst_durch(ticket_ordner):
    _kern_ueber_budget(ticket_ordner)
    erg = g.commit_node(_state(ticket_ordner, kern_budget_go=GO_WERT))
    assert erg == {"bau_commits": 1}
    nachricht = _git(ticket_ordner, "log", "-1", "--pretty=%B").stdout
    assert nachricht.strip().splitlines() == [
        "Ticket #4711: Bau Runde 1", "", "Kern-Budget-Go: " + GO_WERT]
    assert g.route_nach_commit(erg) == "test_node"


def test_beispiel_2_ohne_go_stoppt_der_waechter_wie_heute(ticket_ordner):
    # W13-C1c E3, Hans 2026-12-29: Wachstum meldet, feste Obergrenze haelt weiter.
    _kern_ueber_budget(ticket_ordner)
    erg = g.commit_node(_state(ticket_ordner))
    assert erg == {"bau_commits": 1}
    nachricht = _git(ticket_ordner, "log", "-1", "--pretty=%B").stdout
    assert "Kern-Budget-Go:" not in nachricht
    assert g.route_nach_commit(erg) == "test_node"
    Path(ticket_ordner, "AGENTS.md").write_text(_agents(33000), encoding="utf-8", newline="")
    vorher = _kopf(ticket_ordner)
    for go in (None, GO_WERT):
        erg = g.commit_node(_state(ticket_ordner, kern_budget_go=go))
        assert "Kern-Budget verletzt" in erg["commit_block_grund"]
        assert "32768" in erg["commit_block_grund"]
        assert _kopf(ticket_ordner) == vorher
        assert g.route_nach_commit(erg) == g.END


def test_ohne_go_nachricht_byte_gleich(ticket_ordner):
    Path(ticket_ordner, "a.txt").write_text("neu\n", encoding="utf-8")
    assert g.commit_node(_state(ticket_ordner, kern_budget_go=None)) == {"bau_commits": 1}
    roh = _git(ticket_ordner, "cat-file", "commit", "HEAD").stdout
    assert roh.split("\n\n", 1)[1] == "Ticket #4711: Bau Runde 1\n"


@pytest.mark.parametrize("wert", ["Ja", "", "2026-11-05", "05.11.2026 Hans: Ja",
                                  GO_WERT + "\nKern-Budget-Go: 2026-11-06 x"])
def test_go_form_fehler(wert):
    assert g.kern_budget_go_form_fehler(wert)


def test_go_form_gut():
    assert g.kern_budget_go_form_fehler(GO_WERT) is None


def test_beispiel_3_go_ohne_datum_ist_aufruf_fehler_ohne_lauf(monkeypatch, capsys):
    def kein_lauf(*a, **k):
        raise AssertionError("run() darf bei Fehlform nicht starten")
    monkeypatch.setattr(g, "run", kein_lauf)
    rc = g.main(["--welle-id", "TEST-1266", "--set-id", "TEST-1266",
                 "--fortsetzen", "go:x", "--kern-budget-go", "Ja"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "--kern-budget-go" in err and "<JJJJ-MM-TT>" in err


def _starter_kommando(*extra):
    parsed = gs.build_parser().parse_args(
        ["--konzept-doc", "keins", "--hauptplan-doc", "h.md", "--plan-doc", "p.md",
         "--build-model", "m", "--build-task-file", "t.md", "--prompt-file", "pr.md",
         "--build-out-dir", "/tmp/o", "--test-path", "/tmp/o/t.py", *extra])
    parsed.welle_id = parsed.set_id = "ticket-42"
    return gs._graph_kommando(parsed)


def test_starter_reicht_go_nur_gesetzt_durch():
    ohne = _starter_kommando()
    assert "--kern-budget-go" not in ohne
    mit = _starter_kommando("--kern-budget-go", GO_WERT)
    i = mit.index("--kern-budget-go")
    assert mit[i + 1] == GO_WERT
    assert mit[:i] + mit[i + 2:] == ohne


# --------------------------------------------------------------------------- #
# Fehler 2 — neuer HEAD seit Bau-Start
# --------------------------------------------------------------------------- #

def test_beispiel_4_selbst_commit_zaehlt_und_test_stempelt_ihn(ticket_ordner, monkeypatch):
    kopf_a = _kopf(ticket_ordner)
    Path(ticket_ordner, "a.txt").write_text("vom Bauer\n", encoding="utf-8")
    _git(ticket_ordner, "commit", "-q", "-am", "Bauer committet selbst")
    kopf_b = _kopf(ticket_ordner)
    assert kopf_b != kopf_a
    erg = g.commit_node(_state(ticket_ordner, bau_start_head=kopf_a))
    assert erg == {"bau_commits": 1}
    assert _kopf(ticket_ordner) == kopf_b          # kein zusaetzlicher Commit

    # test_node stempelt den neuen HEAD (git echt, pytest-Aufruf ersetzt).
    echt = subprocess.run

    def nur_git_echt(cmd, *a, **k):
        if cmd and cmd[0] == "git":
            return echt(cmd, *a, **k)
        return subprocess.CompletedProcess(cmd, 0, "1 passed\n", "")
    monkeypatch.setattr(g.subprocess, "run", nur_git_echt)
    st = _state(ticket_ordner, bau_start_head=kopf_a, test_path="t.py", **erg)
    assert g.test_node(st)["test_commit_sha"] == kopf_b


def test_beispiel_5_head_gleich_runde_1_bleibt_block(ticket_ordner):
    kopf = _kopf(ticket_ordner)
    erg = g.commit_node(_state(ticket_ordner, bau_start_head=kopf))
    assert "Bau hat nichts geändert" in erg["commit_block_grund"]


def test_beispiel_6_runde_2_ohne_marke_laeuft_durch(ticket_ordner):
    assert g.commit_node(_state(ticket_ordner, bau_commits=1, bau_start_head=None)) == {}


def test_beispiel_7_bau_fehler_head_gleich_laeuft_durch(ticket_ordner):
    kopf = _kopf(ticket_ordner)
    assert g.commit_node(_state(ticket_ordner, build_returncode=3,
                                bau_start_head=kopf)) == {}


def test_selbst_commit_in_spaeterer_runde_zaehlt(ticket_ordner):
    kopf_a = _kopf(ticket_ordner)
    Path(ticket_ordner, "a.txt").write_text("Runde 2\n", encoding="utf-8")
    _git(ticket_ordner, "commit", "-q", "-am", "Bauer committet selbst")
    assert g.commit_node(_state(ticket_ordner, bau_commits=1, build_returncode=5,
                                bau_start_head=kopf_a)) == {"bau_commits": 2}


class _Fertig:
    def __init__(self, returncode):
        self.returncode = returncode
        self.stdout = ""
        self.stderr = ""


def _bau_state(welle_id, **over):
    st = {"welle_id": welle_id, "set_id": "s", "build_cli": "opencode",
          "build_model": "m", "build_task_file": "t.md", "build_out_dir": "o",
          "selbstlauf_marke": 1, "bau_start_head": "ALT-A"}
    st.update(over)
    return st


def test_build_node_setzt_bau_start_head_je_runde(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd: "NEU-B")
    monkeypatch.setattr(g.subprocess, "run", lambda *a, **k: _Fertig(0))
    erg = g.build_node(_bau_state(WELLE, workspace_root=str(tmp_path)))
    assert erg["bau_start_head"] == "NEU-B"


def test_build_node_lesefehler_setzt_marke_ausdruecklich_none(monkeypatch, capsys, tmp_path):
    """Beispiel 6, Bau-Seite: die alte Marke A darf nicht stehen bleiben."""
    def kaputt(cwd):
        raise RuntimeError("git rev-parse HEAD fehlgeschlagen")
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(g, "_current_head_sha", kaputt)
    monkeypatch.setattr(g.subprocess, "run", lambda *a, **k: _Fertig(0))
    erg = g.build_node(_bau_state(WELLE, workspace_root=str(tmp_path)))
    assert "bau_start_head" in erg and erg["bau_start_head"] is None
    assert "bau_start_head=None" in capsys.readouterr().err


def test_build_node_test_welle_setzt_keine_marke(monkeypatch, tmp_path):
    def nie(cwd):
        raise AssertionError("TEST-Welle misst keinen HEAD")
    monkeypatch.setattr(g, "_current_head_sha", nie)
    monkeypatch.setattr(g.subprocess, "run", lambda *a, **k: _Fertig(0))
    assert "bau_start_head" not in g.build_node(
        _bau_state("TEST-1266", workspace_root=str(tmp_path)))
