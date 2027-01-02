"""Ticket #3126 R4: die Git-Umgebung des agy-Pruefer-Laufs schaltet Fremdprogramm-Helfer ab.

Echtes git im Wegwerf-Repo, kein agy: `core.fsmonitor` und `diff.external` tragen einen
Marker-Befehl; mit der Adapter-Umgebung darf der Marker nicht erscheinen, ohne sie schon
(Gegenprobe).
"""
import os
import re
import shutil
import subprocess
import sys

import pytest

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import cli_adapter as ca  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="geprueft wird, dass echtes git im Kindprozess die Marker-Helfer (fsmonitor, diff.external, filter, textconv) mit der Adapter-Umgebung nicht startet; das beweist nur ein echter git-Lauf",
    zustaendig="ticket-3126",
)

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git fehlt")


def _git(repo, *args, env=None):
    basis = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(["git", *args], cwd=repo, env={**basis, **(env or {})},
                          capture_output=True, text=True, **verborgen_kwargs())


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "t@t")
    _git(r, "config", "user.name", "t")
    (r / "a.txt").write_text("eins\n")
    _git(r, "add", "a.txt")
    _git(r, "commit", "-q", "-m", "x")
    (r / "a.txt").write_text("zwei\n")
    return r


def _marker_befehl(marker):
    return "echo x > %s" % marker.as_posix()


def test_r4_fsmonitor_marker_ohne_haertung_da_mit_haertung_nicht(repo, tmp_path):
    marker = tmp_path / "fsmonitor_marker"
    _git(repo, "config", "core.fsmonitor", _marker_befehl(marker))
    _git(repo, "status", "--short")
    assert marker.exists(), "Gegenprobe: ohne Haertung muss der Helfer laufen"
    marker.unlink()
    res = _git(repo, "status", "--short", env=ca._agy_git_haertung_env())
    assert not marker.exists()
    assert "a.txt" in res.stdout


def test_r4_diff_external_marker(repo, tmp_path):
    marker = tmp_path / "diff_marker"
    _git(repo, "config", "diff.external", _marker_befehl(marker))
    _git(repo, "diff")
    assert marker.exists(), "Gegenprobe: ohne Haertung muss das Diff-Programm laufen"
    marker.unlink()
    env = ca._agy_git_haertung_env()
    # leeres diff.external startet kein Programm: git bricht ab (fail-closed), kein Marker
    assert _git(repo, "diff", env=env).returncode != 0
    assert not marker.exists()
    # die Haken-Form (--no-ext-diff --no-textconv) liefert den Inhalt weiterhin
    res = _git(repo, "diff", "--no-ext-diff", "--no-textconv", env=env)
    assert not marker.exists() and "zwei" in res.stdout


def _paare(env):
    return dict(re.findall(r"'([^']*)'='([^']*)'", env["GIT_CONFIG_PARAMETERS"]))


def test_r4_clean_child_env_laesst_die_haertung_durch():
    """Wurzel: GIT_CONFIG_KEY_n wuerde vom Secret-Muster (KEY) geworfen; jede Variable muss
    die echte Kind-Umgebung erreichen."""
    from clean_child_env import clean_child_env
    env = ca._agy_git_haertung_env()
    kind = clean_child_env(extra=env)
    assert all(kind.get(k) == v for k, v in env.items())


def test_r4_umgebung_trage_pflichtwerte():
    env = ca._agy_git_haertung_env()
    assert env["GIT_CONFIG_NOSYSTEM"] == "1" and env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_OPTIONAL_LOCKS"] == "0"
    paare = _paare(env)
    assert paare["core.fsmonitor"] == "false" and paare["protocol.allow"] == "never"
    assert paare["core.hooksPath"] == os.devnull and paare["diff.external"] == ""
    assert paare["core.pager"] == "cat" and paare["credential.helper"] == ""
    assert paare["core.sshCommand"] == "" and paare["core.askPass"] == ""
    assert "gpg.program" in paare


def test_r4_cmd_run_reicht_git_haertung_an_kind(monkeypatch, tmp_path):
    import test_w_agy_erlaubnis_beispiele as b
    b._ohne_home_datei(monkeypatch, tmp_path)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    gesehen = {}

    def fake_spawn(argv, text, timeout, **kw):
        gesehen.update(kw.get("extra_env") or {})
        return "", "", 0

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    pf = tmp_path / "prompt.txt"
    pf.write_text("Pruefe.\n", encoding="utf-8")
    ca.cmd_run(b._args(pf))
    assert gesehen.get("KS_AGY_PRUEFER") == "1"
    assert gesehen.get("GIT_CONFIG_PARAMETERS") == ca._agy_git_haertung_env()[
        "GIT_CONFIG_PARAMETERS"]
    assert gesehen.get("GIT_CONFIG_NOSYSTEM") == "1"


# --- R5: Programme ueber Attribute (filter, diff-Treiber, textconv) ---------------------

def _attr_repo(repo, schluessel, wert, attr):
    (repo / ".gitattributes").write_text("README.md %s\n" % attr)
    (repo / "README.md").write_text("alt\n")
    _git(repo, "add", ".gitattributes", "README.md")
    _git(repo, "commit", "-q", "-m", "attr")
    (repo / "README.md").write_text("neu\n")
    _git(repo, "config", schluessel, wert)


@pytest.mark.parametrize("schluessel,attr,args", [
    ("filter.probe.clean", "filter=probe", ("--no-ext-diff", "--no-textconv")),
    ("filter.probe.process", "filter=probe", ("--no-ext-diff", "--no-textconv")),
    ("filter.probe.smudge", "filter=probe", ("--no-ext-diff", "--no-textconv")),
    ("diff.probe.command", "diff=probe", ()),
    ("diff.probe.textconv", "diff=probe", ()),
])
def test_r5_attribut_programm_marker(repo, tmp_path, schluessel, attr, args):
    marker = tmp_path / "attr_marker"
    _attr_repo(repo, schluessel, _marker_befehl(marker), attr)
    if schluessel != "filter.probe.smudge":  # smudge laeuft nur bei checkout (Auffangnetz)
        _git(repo, "diff", *args, "--", "README.md")
        assert marker.exists(), "Gegenprobe: ohne Haertung muss das Programm laufen"
        marker.unlink()
    env = ca._agy_git_haertung_env()
    _git(repo, "diff", *args, "--", "README.md", env=env)
    _git(repo, "status", "--short", env=env)
    _git(repo, "log", "-p", "-1", *args, env=env)
    assert not marker.exists()


def test_r5_gitattributes_wird_nicht_gelesen(repo):
    (repo / ".gitattributes").write_text("README.md filter=probe\n")
    env = ca._agy_git_haertung_env()
    res = _git(repo, "check-attr", "filter", "--", "README.md", env=env)
    assert "unspecified" in res.stdout, res.stdout + res.stderr


def test_r5_attr_umgebung():
    env = ca._agy_git_haertung_env()
    assert env["GIT_ATTR_SOURCE"] == "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
    assert env["GIT_ATTR_NOSYSTEM"] == "1" and env["GIT_CONFIG_GLOBAL"] == os.devnull
    paare = _paare(env)
    assert not os.path.exists(paare["core.attributesFile"])


@pytest.mark.parametrize("ausgabe,rc,ok", [
    ("git version 2.54.0.windows.1", 0, True), ("git version 2.40.0", 0, True),
    ("git version 2.39.5", 0, False), ("git version 1.9", 0, False),
    ("kaputt", 0, False), ("git version 2.54.0", 1, False)])
def test_r5_version_fail_closed(monkeypatch, ausgabe, rc, ok):
    monkeypatch.setattr(ca.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, rc, stdout=ausgabe, stderr=""))
    assert ca._agy_git_attr_source_ok()[0] is ok


def test_r5_ohne_git_keine_command_erlaubnis(monkeypatch, tmp_path, capsys):
    import test_w_agy_erlaubnis_haken_datei as h
    h._haken_datei(tmp_path, "python %s" % ca.AGY_HAKEN_SKRIPT)
    monkeypatch.setattr(ca, "_agy_git_attr_source_ok", lambda git="git": (False, "git zu alt"))
    argv = ca._agy_argv("agy", "m", prompt_text="x", timeout=60, workspace_root=str(tmp_path))
    assert "command(*)" not in h._erlaubt(argv)
    assert "git zu alt" in capsys.readouterr().err


def _mit_haken(tmp, monkeypatch):
    import test_w_agy_erlaubnis_haken_datei as h
    h._haken_datei(tmp, "python %s" % ca.AGY_HAKEN_SKRIPT)
    return h


def test_r6_info_attributes_mit_filter_keine_command_erlaubnis(repo, monkeypatch, capsys):
    h = _mit_haken(repo, monkeypatch)
    (repo / ".git" / "info" / "attributes").parent.mkdir(exist_ok=True)
    (repo / ".git" / "info" / "attributes").write_text("a.txt filter=probe\n")
    _git(repo, "config", "filter.probe.clean", "echo x")
    argv = ca._agy_argv("agy", "m", prompt_text="x", timeout=60, workspace_root=str(repo))
    assert "command(*)" not in h._erlaubt(argv)
    assert "WARNUNG" in capsys.readouterr().err


@pytest.mark.parametrize("schluessel", ["filter.p.clean", "filter.p.smudge", "filter.p.process",
                                        "diff.p.command", "diff.p.textconv"])
def test_r6_filter_konfiguration_allein_sperrt(repo, monkeypatch, schluessel):
    h = _mit_haken(repo, monkeypatch)
    _git(repo, "config", schluessel, "echo x")
    argv = ca._agy_argv("agy", "m", prompt_text="x", timeout=60, workspace_root=str(repo))
    assert "command(*)" not in h._erlaubt(argv)


def test_r6_include_konfiguration_sperrt(repo, monkeypatch):
    h = _mit_haken(repo, monkeypatch)
    (repo / "extra.cfg").write_text("[filter \"p\"]\n\tclean = echo x\n")
    _git(repo, "config", "include.path", str(repo / "extra.cfg"))
    argv = ca._agy_argv("agy", "m", prompt_text="x", timeout=60, workspace_root=str(repo))
    assert "command(*)" not in h._erlaubt(argv)


def test_r6_info_attributes_nur_leer_ist_sauber(repo):
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "attributes").write_text("")
    assert ca._agy_git_lokal_sauber(repo) == (True, None)


def test_r6_sauberes_repo_bekommt_erlaubnis(repo, monkeypatch):
    h = _mit_haken(repo, monkeypatch)
    _git(repo, "config", "diff.external", "echo x")  # kein Treffer: Umgebung neutralisiert ihn
    argv = ca._agy_argv("agy", "m", prompt_text="x", timeout=60, workspace_root=str(repo))
    assert "command(*)" in h._erlaubt(argv)


def test_r6_kein_repo_ist_sauber(tmp_path):
    assert ca._agy_git_lokal_sauber(tmp_path) == (True, None)


def test_r6_pruefung_fehler_ist_gesperrt(tmp_path):
    ok, grund = ca._agy_git_lokal_sauber(tmp_path, git="git-gibt-es-nicht-xyz")
    assert ok is False and grund


def test_r5_trace2_schreibt_nicht(repo, tmp_path):
    spur = tmp_path / "trace2.txt"
    _git(repo, "config", "trace2.normalTarget", spur.as_posix())
    env = ca._agy_git_haertung_env()
    _git(repo, "status", "--short", env=env)
    assert not spur.exists()
