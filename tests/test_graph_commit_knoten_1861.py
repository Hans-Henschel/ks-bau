"""Ticket #1861: Commit-Knoten nimmt nur Bau-Dateien, Runden-Briefe nie.

Echte Wegwerf-Git-Ordner (`tmp_path`), kein Netz. Muster wie
`test_graph_commit_knoten_1266.py`.
"""
import subprocess
import sys
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Commit-Knoten wird gegen echte Wegwerf-Git-Repos gefahren",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = str(REPO_ROOT / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import graph_prototype_w_graph2 as g  # noqa: E402

WELLE = "ticket-4711"


def _git(wurzel, *args):
    cp = subprocess.run(["git", "-C", str(wurzel), *args], capture_output=True,
                        text=True, encoding="utf-8", errors="replace")
    assert cp.returncode == 0, cp.stdout + cp.stderr
    return cp


def _state(wurzel, **over):
    st = {"welle_id": WELLE, "set_id": WELLE, "workspace_root": str(wurzel),
          "build_returncode": 0, "bau_commits": 0}
    st.update(over)
    return st


def _schreibe(wurzel, name, text):
    p = Path(wurzel, name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _im_commit(wurzel):
    return set(_git(wurzel, "show", "--no-renames", "--name-only", "--pretty=format:", "HEAD")
               .stdout.split())


def _geaendert(wurzel):
    return {z[3:] for z in _git(wurzel, "status", "--porcelain",
                                "--untracked-files=all").stdout.splitlines()}


@pytest.fixture
def ticket_ordner(tmp_path, monkeypatch):
    for name, wert in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@t"),
                       ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@t")):
        monkeypatch.setenv(name, wert)
    monkeypatch.setenv("KS_CODEX_GLOBAL_AGENTS", str(tmp_path / "keine_globale.md"))
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    wurzel = tmp_path / "4711"
    wurzel.mkdir()
    _git(wurzel, "init", "-q", "-b", "ticket/4711-probe")
    _schreibe(wurzel, "a.txt", "alt\n")
    _schreibe(wurzel, "fremd.txt", "alt\n")
    _git(wurzel, "add", "-A")
    _git(wurzel, "commit", "-q", "-m", "Anfang")
    _git(wurzel, "update-ref", "refs/remotes/origin/main", "HEAD")
    return wurzel


def _fremd_vorab(wurzel):
    """Router-Arbeit vor dem Bau-Start + Marke, wie `bau_node` sie setzt."""
    _schreibe(wurzel, "fremd.txt", "vom Router\n")
    return g._bau_start_stand(wurzel)


def test_i_vorab_geaenderte_unberuehrte_datei_bleibt_draussen(ticket_ordner, capsys):
    stand = _fremd_vorab(ticket_ordner)
    assert "fremd.txt" in stand
    _schreibe(ticket_ordner, "neu.py", "x = 1\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand=stand))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"neu.py"}
    assert _geaendert(ticket_ordner) == {"fremd.txt"}
    assert "fremd.txt" in capsys.readouterr().err


def test_ii_vorab_geaenderte_datei_im_bau_weiter_geaendert_kommt_mit(ticket_ordner):
    stand = _fremd_vorab(ticket_ordner)
    _schreibe(ticket_ordner, "fremd.txt", "vom Router\nund vom Bau\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand=stand))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"fremd.txt"}


def test_iii_neue_bau_datei_kommt_mit(ticket_ordner):
    stand = g._bau_start_stand(ticket_ordner)
    assert stand == {}
    _schreibe(ticket_ordner, "sub/neu.py", "x = 1\n")
    _schreibe(ticket_ordner, "a.txt", "geaendert\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand=stand))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"sub/neu.py", "a.txt"}


def test_iv_runden_brief_nie_im_commit(ticket_ordner, capsys):
    _schreibe(ticket_ordner, "plan/x.e2-runde1.md", "brief\n")
    _schreibe(ticket_ordner, "neu.py", "x = 1\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand={}))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"neu.py"}
    assert _geaendert(ticket_ordner) == {"plan/x.e2-runde1.md"}
    assert "x.e2-runde1.md" in capsys.readouterr().err


def test_v_nur_fremd_und_runden_brief_zaehlt_als_nichts_geaendert(ticket_ordner):
    stand = _fremd_vorab(ticket_ordner)
    _schreibe(ticket_ordner, "plan/x.e2-runde2.md", "brief\n")
    vorher = _git(ticket_ordner, "rev-parse", "HEAD").stdout
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand=stand))
    assert "Bau hat nichts geändert" in erg["commit_block_grund"]
    assert _git(ticket_ordner, "rev-parse", "HEAD").stdout == vorher
    # spaetere Runde: Durchlauf wie bisher
    assert g.commit_node(_state(ticket_ordner, bau_start_stand=stand,
                                bau_commits=1)) == {}


def test_vi_marke_none_bisheriges_verhalten_ausser_runden_brief(ticket_ordner):
    _schreibe(ticket_ordner, "fremd.txt", "vom Router\n")
    _schreibe(ticket_ordner, "plan/x.e2-runde1.md", "brief\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand=None))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"fremd.txt"}
    assert _geaendert(ticket_ordner) == {"plan/x.e2-runde1.md"}


def test_geloeschte_vorab_datei_unveraendert_bleibt_draussen(ticket_ordner):
    Path(ticket_ordner, "fremd.txt").unlink()
    stand = g._bau_start_stand(ticket_ordner)
    assert stand == {"fremd.txt": g._GELOESCHT_MARKE}
    _schreibe(ticket_ordner, "neu.py", "x = 1\n")
    assert g.commit_node(_state(ticket_ordner, bau_start_stand=stand)) == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"neu.py"}


# --------------------------------------------------------------------------- #
# Audit R1
# --------------------------------------------------------------------------- #

def test_vorab_gestagte_fremde_datei_bleibt_im_index(ticket_ordner):
    _schreibe(ticket_ordner, "fremd_neu.txt", "vom Router\n")
    _git(ticket_ordner, "add", "fremd_neu.txt")
    _schreibe(ticket_ordner, "fremd.txt", "vom Router\n")
    _git(ticket_ordner, "add", "fremd.txt")
    stand = g._bau_start_stand(ticket_ordner)
    _schreibe(ticket_ordner, "bau.py", "x = 1\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand=stand))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"bau.py"}
    vorgemerkt = set(_git(ticket_ordner, "diff", "--cached", "--name-only").stdout.split())
    assert vorgemerkt == {"fremd_neu.txt", "fremd.txt"}


def test_commit_mit_pfadliste_nimmt_neu_geloescht_umbenannt(ticket_ordner):
    _git(ticket_ordner, "mv", "a.txt", "b.txt")
    Path(ticket_ordner, "fremd.txt").unlink()
    _schreibe(ticket_ordner, "neu.py", "x = 1\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand={}))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"a.txt", "b.txt", "fremd.txt", "neu.py"}
    assert _geaendert(ticket_ordner) == set()


def test_reine_modus_aenderung_im_bau_zaehlt(ticket_ordner, monkeypatch):
    """POSIX-Zweig des Fingerabdrucks auf allen Plattformen: `os.name` im
    Graph-Modul und `Path.stat` werden umgebogen (wie #1572)."""
    import os
    import types

    class PosixOs:
        name = "posix"

        def __getattr__(self, attr):
            return getattr(os, attr)

    modus = {"wert": 0o100644}
    echt_stat = Path.stat

    def stat_mit_modus(self, *a, **k):
        if self.name == "fremd.txt":
            return types.SimpleNamespace(st_mode=modus["wert"])
        return echt_stat(self, *a, **k)

    monkeypatch.setattr(g, "os", PosixOs())
    monkeypatch.setattr(Path, "stat", stat_mit_modus)
    _schreibe(ticket_ordner, "fremd.txt", "vom Router\n")
    stand = g._bau_start_stand(ticket_ordner)
    assert stand["fremd.txt"].startswith("-:")
    modus["wert"] = 0o100755
    assert g._pfad_fingerabdruck(ticket_ordner, "fremd.txt").startswith("x:")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand=stand))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"fremd.txt"}


def test_selbst_commit_mit_runden_brief_wird_laut_gemeldet(ticket_ordner, capsys):
    start = _git(ticket_ordner, "rev-parse", "HEAD").stdout.strip()
    _schreibe(ticket_ordner, "plan/y.e2-runde3.md", "brief\n")
    _schreibe(ticket_ordner, "x.py", "x = 1\n")
    _git(ticket_ordner, "add", "-A")
    _git(ticket_ordner, "commit", "-q", "-m", "Bauer selbst")
    kopf = _git(ticket_ordner, "rev-parse", "HEAD").stdout.strip()
    erg = g.commit_node(_state(ticket_ordner, bau_start_head=start,
                               bau_start_stand={}))
    assert erg == {"bau_commits": 1}
    assert _git(ticket_ordner, "rev-parse", "HEAD").stdout.strip() == kopf
    assert "Runden-Brief plan/y.e2-runde3.md im Selbst-Commit" in capsys.readouterr().err


def test_selbst_commit_mit_runden_brief_und_offener_bau_datei(ticket_ordner, capsys):
    start = _git(ticket_ordner, "rev-parse", "HEAD").stdout.strip()
    _schreibe(ticket_ordner, "plan/y.e2-runde3.md", "brief\n")
    _git(ticket_ordner, "add", "-A")
    _git(ticket_ordner, "commit", "-q", "-m", "Bauer selbst")
    _schreibe(ticket_ordner, "offen.py", "x = 1\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_head=start,
                               bau_start_stand={}))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"offen.py"}
    err = capsys.readouterr().err
    assert err.count("Runden-Brief plan/y.e2-runde3.md im Selbst-Commit") == 1


def test_selbst_commit_meldet_unveraenderte_vorab_datei(ticket_ordner, capsys):
    start = _git(ticket_ordner, "rev-parse", "HEAD").stdout.strip()
    stand = _fremd_vorab(ticket_ordner)
    _schreibe(ticket_ordner, "x.py", "x = 1\n")
    _git(ticket_ordner, "add", "-A")
    _git(ticket_ordner, "commit", "-q", "-m", "Bauer selbst")
    kopf = _git(ticket_ordner, "rev-parse", "HEAD").stdout.strip()
    erg = g.commit_node(_state(ticket_ordner, bau_start_head=start,
                               bau_start_stand=stand))
    assert erg == {"bau_commits": 1}
    assert _git(ticket_ordner, "rev-parse", "HEAD").stdout.strip() == kopf
    err = capsys.readouterr().err
    assert "fremde Vorab-Aenderung fremd.txt im Selbst-Commit" in err
    assert "x.py im Selbst-Commit" not in err


def test_datei_wird_ordner_loesch_pfad_nimmt_runden_brief_nicht_mit(ticket_ordner):
    Path(ticket_ordner, "a.txt").unlink()
    _schreibe(ticket_ordner, "a.txt/code.py", "x = 1\n")
    _schreibe(ticket_ordner, "a.txt/y.e2-runde1.md", "brief\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand={}))
    assert erg == {"bau_commits": 1}
    assert _im_commit(ticket_ordner) == {"a.txt", "a.txt/code.py"}
    assert _geaendert(ticket_ordner) == {"a.txt/y.e2-runde1.md"}


def test_datei_wird_ordner_ohne_bau_dateien_bleibt_laut_draussen(ticket_ordner, capsys):
    Path(ticket_ordner, "a.txt").unlink()
    _schreibe(ticket_ordner, "a.txt/y.e2-runde1.md", "brief\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand={}))
    assert "Bau hat nichts geändert" in erg["commit_block_grund"]
    assert "Loeschung von a.txt" in capsys.readouterr().err


# --------------------------------------------------------------------------- #
# Schlussprobe und Pfad-Kodierung
# --------------------------------------------------------------------------- #

def test_schlussprobe_meldet_mitgenommene_vorab_loeschung(ticket_ordner, capsys):
    _schreibe(ticket_ordner, "dir/fremd.txt", "alt\n")
    _schreibe(ticket_ordner, "dir/b.py", "alt\n")
    _git(ticket_ordner, "add", "-A")
    _git(ticket_ordner, "commit", "-q", "-m", "Ordner")
    Path(ticket_ordner, "dir", "fremd.txt").unlink()
    stand = g._bau_start_stand(ticket_ordner)
    assert stand == {"dir/fremd.txt": g._GELOESCHT_MARKE}
    Path(ticket_ordner, "dir", "b.py").unlink()
    Path(ticket_ordner, "dir").rmdir()
    _schreibe(ticket_ordner, "dir", "jetzt Datei\n")
    erg = g.commit_node(_state(ticket_ordner, bau_start_stand=stand))
    assert erg == {"bau_commits": 1}
    err = capsys.readouterr().err
    assert "dir/fremd.txt ungewollt im Bau-Commit (Schlussprobe: fremde Vorab-Aenderung)" in err
    assert "dir/b.py ungewollt" not in err


def test_schlussprobe_normalfall_schweigt(ticket_ordner, capsys):
    stand = _fremd_vorab(ticket_ordner)
    _schreibe(ticket_ordner, "neu.py", "x = 1\n")
    Path(ticket_ordner, "a.txt").unlink()
    assert g.commit_node(_state(ticket_ordner, bau_start_stand=stand)) == {"bau_commits": 1}
    assert "Schlussprobe" not in capsys.readouterr().err


def test_selbst_commit_pfad_mit_ungueltigem_utf8_wird_gemeldet(ticket_ordner, monkeypatch, capsys):
    """Die Git-Ausgabe wird mit dem Pfad `plan/bad<0xFF>.e2-runde1.md` gefaelscht
    (auf allen Plattformen); `surrogateescape` macht daraus U+DCFF."""
    start = _git(ticket_ordner, "rev-parse", "HEAD").stdout.strip()
    _schreibe(ticket_ordner, "x.py", "x = 1\n")
    _git(ticket_ordner, "add", "-A")
    _git(ticket_ordner, "commit", "-q", "-m", "Bauer selbst")
    roh = b"plan/bad" + bytes([0xff]) + b".e2-runde1.md" + bytes([0])
    echt = g._git_im_ordner
    echt_run = g.subprocess.run

    def blob_fuer_gefaelschten_pfad(args, **kw):
        # Der erfundene Diff-Pfad braucht auch einen erfundenen HEAD-Blob:
        # commit_node prueft seit #5884 den committierten Inhalt, nicht den Ordner.
        if args[:2] == ["git", "show"] and args[2].endswith(
                ":" + roh[:-1].decode("utf-8", "surrogateescape")):
            return types.SimpleNamespace(returncode=0, stdout=b"Rundenbrief", stderr=b"")
        return echt_run(args, **kw)

    monkeypatch.setattr(g.subprocess, "run", blob_fuer_gefaelschten_pfad)

    def gefaelscht(wurzel, *args, **kw):
        if args and args[0] == "diff" and "--name-only" in args:
            return types.SimpleNamespace(
                returncode=0, stderr="",
                stdout=roh.decode("utf-8", kw.get("fehler", "replace")))
        return echt(wurzel, *args, **kw)

    monkeypatch.setattr(g, "_git_im_ordner", gefaelscht)
    erg = g.commit_node(_state(ticket_ordner, bau_start_head=start,
                               bau_start_stand={}))
    assert erg == {"bau_commits": 1}
    erwartet = "Runden-Brief plan/bad" + chr(92) + "udcff.e2-runde1.md im Selbst-Commit"
    assert erwartet in capsys.readouterr().err
