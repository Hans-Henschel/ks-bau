"""GL5-E1: echte Git-Diffs und bestehende Auswahl, keine zweite Testrechnung."""
import subprocess
from pathlib import Path

import pytest

from scripts import testgate_klassen as tg
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Diff-Auswahl wird an echten Wegwerf-Git-Repos belegt (init, commit, mv, Drei-Punkte-Diff, origin/main per update-ref); eine Attrappe im Testprozess belegte die Git-Grenze nicht",
    zustaendig="SYS-PCLAST-01 GL-5 (Ticket #2683)",
)


def git(root, *args):
    # 60 s | H6, grosszuegiger Test-Haengerdeckel | haengendes Git macht Test rot.
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-b", "main")
    (tmp_path / "tests").mkdir()
    (tmp_path / "scripts").mkdir()
    for name in ("test_foo.py", "test_foo_extra.py", "test_other.py",
                 "test_kernumbau_beispiele.py", "test_weg.py"):
        (tmp_path / "tests" / name).write_text("# initial\n", encoding="utf-8")
    (tmp_path / "scripts/foo.py").write_text("# initial\n", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("initial\n", encoding="utf-8")
    commit(tmp_path)
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path


def commit(root):
    git(root, "add", ".")
    git(root, "-c", "user.name=GL5 Test", "-c", "user.email=gl5@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-m", "fixture")


def test_gleichlauf_mit_landen_und_cli(repo, monkeypatch, capsys):
    (repo / "scripts/foo.py").write_text("# changed\n", encoding="utf-8")
    (repo / "tests/test_other.py").write_text("# changed\n", encoding="utf-8")
    (repo / "tests/test_foo_extra.py").unlink()
    (repo / "scripts/testgate_ausnahmen.txt").write_text(
        "tests/test_other.py | extern | wieder lokal\n", encoding="utf-8")
    commit(repo)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import ticket_sitzung as ts
    # Echte Git-Grenze, nur nichtinteraktiver H6-Helfer statt TS-Start ohne Testdeckel.
    monkeypatch.setattr(ts, "git", lambda *a, cwd: git(Path(cwd), *a))
    monkeypatch.setattr(ts, "testgate_klassen", tg)
    erwartet = ["tests/test_foo.py"]
    assert tg.diff_auswahl(repo, "origin/main") == ts._betroffene_tests(repo) == erwartet
    ziel = repo / "auswahl.txt"
    assert tg.cmd_diff_auswahl(__import__("argparse").Namespace(
        root=str(repo), basis="origin/main", ausgabe=str(ziel))) == 0
    assert capsys.readouterr().out.strip() == "1"
    assert ziel.read_bytes() == b"tests/test_foo.py\n"


def test_kern_nur_bei_agents(repo):
    assert tg.diff_auswahl(repo, "origin/main") == []
    (repo / "AGENTS.md").write_text("changed\n", encoding="utf-8")
    commit(repo)
    assert tg.diff_auswahl(repo, "origin/main") == ["tests/test_kernumbau_beispiele.py"]


def test_umbenannt_und_neu_nur_vorhandene_dateien(repo):
    git(repo, "mv", "tests/test_weg.py", "tests/test_neu.py")
    (repo / "tests/test_frisch.py").write_text("# new\n", encoding="utf-8")
    commit(repo)
    assert tg.diff_auswahl(repo, "origin/main") == ["tests/test_frisch.py", "tests/test_neu.py"]


def test_drei_punkte_ohne_main_zuwachs(repo):
    git(repo, "checkout", "-b", "ticket")
    (repo / "tests/test_foo.py").write_text("# ticket\n", encoding="utf-8")
    commit(repo)
    git(repo, "checkout", "main")
    (repo / "tests/test_other.py").write_text("# main\n", encoding="utf-8")
    commit(repo)
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "checkout", "ticket")
    assert tg.diff_auswahl(repo, "origin/main") == ["tests/test_foo.py"]


def test_leerer_diff_erfolgreich_und_defekte_basis_rot(repo, capsys):
    import argparse
    args = argparse.Namespace(root=str(repo), basis="HEAD", ausgabe=str(repo / "auswahl.txt"))
    assert tg.cmd_diff_auswahl(args) == 0
    assert capsys.readouterr().out.strip() == "0"
    assert (repo / "auswahl.txt").read_bytes() == b""
    args.basis = "nicht-vorhanden"
    with pytest.raises(SystemExit) as exc:
        tg.cmd_diff_auswahl(args)
    assert exc.value.code == 2


def test_unlesbare_liste_rot(repo, monkeypatch):
    original = tg._lies_text

    def lesen(pfad):
        if pfad == repo / tg.AUSNAHMEN_REL:
            raise tg.ListenFehler("Liste unlesbar")
        return original(pfad)

    monkeypatch.setattr(tg, "_lies_text", lesen)
    with pytest.raises(tg.ListenFehler, match="Liste unlesbar"):
        tg.diff_auswahl(repo, "HEAD")


def _agents_geaendert(repo):
    (repo / "AGENTS.md").write_text("changed\n", encoding="utf-8")
    commit(repo)


def test_kern_test_fehlt_bei_agents_rot(repo):
    (repo / "tests/test_kernumbau_beispiele.py").unlink()
    commit(repo)
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _agents_geaendert(repo)
    with pytest.raises(tg.ListenFehler, match="Kern-Test"):
        tg.diff_auswahl(repo, "origin/main")


def test_kern_test_ausgenommen_bei_agents_rot(repo):
    (repo / "scripts/testgate_ausnahmen.txt").write_text(
        "tests/test_kernumbau_beispiele.py | extern | wieder lokal\n", encoding="utf-8")
    commit(repo)
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _agents_geaendert(repo)
    with pytest.raises(tg.ListenFehler, match="Kern-Test"):
        tg.diff_auswahl(repo, "origin/main")


def test_kerntest_konstante_gleichlauf_mit_ticket_sitzung():
    assert tg.KERNTEST == "tests/test_kernumbau_beispiele.py"


def test_kerntest_existiert_im_echten_repo_und_steht_in_der_auswahl():
    # #5809 N1: fehlt die Datei, endet der Haken vortest-kerntest bei jeder AGENTS.md-Aenderung rot.
    root = Path(__file__).resolve().parents[1]
    assert (root / tg.KERNTEST).is_file(), tg.KERNTEST
    assert tg.KERNTEST in tg.bau_auswahl(root)
