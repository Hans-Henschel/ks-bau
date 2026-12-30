"""#3362: Kern-Budget-Waechter - reiner main-Nachzug blockt nie, gelandete Staende zaehlen.

Alles laeuft in Wegwerf-Git-Repos (tmp_path) mit dem ECHTEN commit-msg-Hook ueber
core.hooksPath (echtes `git merge` / `git commit`), kein Netz ("origin/main" ist ein lokaler
Ref). Keine Zeitgrenzen (Lebenszeichen-Regel).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "hooks"))
sys.path.insert(0, str(ROOT / "scripts"))
from checks import kern_budget  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = [
    pytest.mark.skipif(shutil.which("sh") is None, reason="sh nicht verfuegbar"),
    pytest.mark.schwer(
        warum_nicht_leichter="faehrt echte git-Merges und Commits samt commit-msg-Hook und ks_gate.py "
                             "als Kindprozesse; ein Ersatz im Speicher prueft genau den Hook-/CI-Weg nicht",
        zustaendig="ticket-3362",
    ),
]


def _git(repo, *args, check=True):
    r = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        **verborgen_kwargs())
    if check and r.returncode != 0:
        raise AssertionError("git %s: %s %s" % (args, r.stdout, r.stderr))
    return r


def _agents(nbytes, marke="y"):
    """AGENTS.md mit genau <nbytes> Byte (ASCII, Zeilen < 400 Zeichen, mit Marker)."""
    m = (nbytes - 20) // 100
    kopf = "KS-KERNEL:BEGIN" + "x" * (nbytes - 100 * m - 1 - len("KS-KERNEL:BEGIN"))
    text = kopf + "\n" + (marke * 99 + "\n") * m
    assert len(text.encode()) == nbytes
    return text


def _schreibe(repo, nbytes, marke="y"):
    (repo / "AGENTS.md").write_text(_agents(nbytes, marke), encoding="utf-8", newline="")
    _git(repo, "add", "AGENTS.md")


def _commit(repo, nbytes, nachricht="stand", marke="y"):
    _schreibe(repo, nbytes, marke)
    _git(repo, "commit", "-q", "-m", nachricht)


def _origin(repo):
    _git(repo, "update-ref", "refs/remotes/origin/main", "main")


@pytest.fixture(autouse=True)
def _umgebung(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("KS_CODEX_GLOBAL_AGENTS", str(tmp_path / "keine_globale_datei.md"))


def _repo(tmp_path, start=30000):
    """Wegwerf-Repo mit dem echten Hook (core.hooksPath) und dem echten Waechter."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    ziel = repo / "scripts" / "hooks" / "checks"
    ziel.mkdir(parents=True)
    (ziel / "kern_budget.py").write_bytes(
        (ROOT / "scripts/hooks/checks/kern_budget.py").read_bytes())
    _git(repo, "config", "core.hooksPath", (ROOT / "scripts" / "githooks").as_posix())
    _git(repo, "add", "scripts")
    _commit(repo, start, "start")
    _origin(repo)
    return repo


def _zweig_mit_fremder_datei(repo, name="ticket/x"):
    """Zweig am aktuellen main-Stand mit einer eigenen, AGENTS.md-fremden Aenderung."""
    _git(repo, "checkout", "-q", "-b", name)
    (repo / "fremd.txt").write_text("zweig", encoding="utf-8")
    _git(repo, "add", "fremd.txt")
    _git(repo, "commit", "-q", "-m", "zweig-arbeit")
    _git(repo, "checkout", "-q", "main")


def test_a_merge_von_main_in_zweig_ohne_eigene_agents_aenderung_blockt_nicht(tmp_path):
    """main liegt nach Kuerzung + Wiederanstieg ueber der Sperrklinke; der Nachzug geht durch."""
    repo = _repo(tmp_path, 30000)
    _zweig_mit_fremder_datei(repo)
    _commit(repo, 29000, "kuerzung")
    _commit(repo, 29500, "wiederanstieg ohne Go (laeuft gelandet auf main)")
    _origin(repo)
    assert kern_budget._grenze(str(repo), "origin/main")["byte"]["wert"] == 29000
    _git(repo, "checkout", "-q", "ticket/x")
    r = _git(repo, "merge", "--no-edit", "origin/main", check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Sperrklinke" not in r.stderr
    assert "Kern-Budget verletzt" not in r.stderr
    # der Merge hat AGENTS.md wirklich von main uebernommen (Blob-Gleichheit, nicht Checkout-Bytes)
    assert _git(repo, "rev-parse", "HEAD:AGENTS.md").stdout ==         _git(repo, "rev-parse", "origin/main:AGENTS.md").stdout


def test_a2_nachzug_blockt_auch_nicht_wegen_der_lokalen_codex_datei(tmp_path, monkeypatch):
    """Die lokale Kette (AGENTS.md + globale Datei) ist beim reinen Nachzug nicht Sache des Zweigs."""
    repo = _repo(tmp_path, 30000)
    _zweig_mit_fremder_datei(repo)
    _commit(repo, 29000, "kuerzung")
    _commit(repo, 29500, "wiederanstieg")
    _origin(repo)
    glob = tmp_path / "global.md"
    glob.write_bytes(b"g" * 5000)  # 29500 + 5000 > 32768
    monkeypatch.setenv("KS_CODEX_GLOBAL_AGENTS", str(glob))
    _git(repo, "checkout", "-q", "ticket/x")
    r = _git(repo, "merge", "--no-edit", "origin/main", check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Sperrklinke" not in r.stderr


def test_b_zweig_vergroessert_agents_md_ohne_go_blockt_mit_go_nicht(tmp_path):
    repo = _repo(tmp_path, 30000)
    _git(repo, "checkout", "-q", "-b", "ticket/y")
    _schreibe(repo, 30024)  # +24 B wie #3187 Runde 3
    r = _git(repo, "commit", "-q", "-m", "waechst", check=False)
    # W13-C1c E3, C3, Hans 2026-12-29: Sperrklinke meldet denselben Fund, haelt nicht an.
    assert r.returncode == 0
    assert "Sperrklinke" in r.stderr and "haelt nicht an" in r.stderr
    _schreibe(repo, 30025)
    r = _git(repo, "commit", "-q", "-m",
             "waechst\n\nKern-Budget-Go: 2026-12-01 Hans: freigegeben", check=False)
    assert r.returncode == 0, r.stderr
    assert not any("Sperrklinke" in z for z in r.stderr.splitlines() if " INFO" not in z)


def test_b2_merge_ergebnis_das_von_main_abweicht_und_waechst_blockt_weiter(tmp_path):
    """Kein Merge-Sonderfall: nur Byte-Gleichheit mit main entlastet; Zweig-Wachstum im Merge nicht."""
    repo = _repo(tmp_path, 30000)
    _git(repo, "checkout", "-q", "-b", "ticket/z")
    _schreibe(repo, 30100, "z")
    _git(repo, "commit", "-q", "--no-verify", "-m", "zweig waechst (Hook umgangen)")
    _git(repo, "checkout", "-q", "main")
    (repo / "main_neu.txt").write_text("m", encoding="utf-8")
    _git(repo, "add", "main_neu.txt")
    _git(repo, "commit", "-q", "-m", "main arbeitet an etwas anderem")
    _origin(repo)
    _git(repo, "checkout", "-q", "ticket/z")
    r = _git(repo, "merge", "--no-edit", "origin/main", check=False)
    # AGENTS.md bleibt der Zweig-Stand (30100 B) und ist gegenueber HEAD unveraendert -> der
    # Vorfilter laesst den Merge durch. Der naechste Commit, der AGENTS.md anfasst und ueber
    # main waechst, blockt (der Byte-Vergleich mit main entlastet ihn nicht).
    assert r.returncode == 0, r.stderr
    _schreibe(repo, 30101, "z")
    r = _git(repo, "commit", "-q", "-m", "noch mehr", check=False)
    # W13-C1c E3, C3, Hans 2026-12-29: auch Zweig-Wachstum im Merge meldet nur.
    assert r.returncode == 0 and "Sperrklinke" in r.stderr and "haelt nicht an" in r.stderr


def test_c_zwischenstand_eines_gemergten_zweigs_setzt_keinen_tiefststand(tmp_path):
    """Loch #3187: Runde 2 kuerzt, Runde 3 fuegt wieder ein; der PR-Netto-Stand ist < main."""
    repo = _repo(tmp_path, 30000)
    _git(repo, "checkout", "-q", "-b", "ticket/pr")
    _commit(repo, 29000, "runde 2 (Zwischenstand, nie auf main als eigener Stand)")
    _commit(repo, 29500, "runde 3 (+500 B, Netto -500 B gegen main)")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "--no-verify", "-m", "Merge pull request #1", "ticket/pr")
    _origin(repo)
    # Der gelandete Tiefststand ist der Merge-Stand 29500, nicht der Zwischenstand 29000.
    assert kern_budget._grenze(str(repo), "origin/main")["byte"]["wert"] == 29500
    # Ein gleich grosser (nicht byte-gleicher) Stand ist kein Wachstum -> kein Block.
    _git(repo, "checkout", "-q", "-b", "ticket/folge")
    _schreibe(repo, 29500, "q")
    r = _git(repo, "commit", "-q", "-m", "gleich gross, anderer Inhalt", check=False)
    assert r.returncode == 0, r.stderr
    assert "Sperrklinke" not in r.stderr
    # und echtes Wachstum ueber den gelandeten Stand meldet weiter
    _schreibe(repo, 29524, "q")
    r = _git(repo, "commit", "-q", "-m", "+24 B", check=False)
    # W13-C1c E3, C3, Hans 2026-12-29: Landungsstand bleibt Messbasis, kein Block.
    assert r.returncode == 0 and "Sperrklinke" in r.stderr and "haelt nicht an" in r.stderr


GO = "Kern-Budget-Go: 2026-12-01 Hans: Anhebung freigegeben"


def test_d_freigabe_im_zweig_setzt_sperrklinke_auf_landungsstand_nicht_go_blob(tmp_path):
    """main 28000; PR: Go-Commit bei 29000, Ende 29500, per Merge-Commit gelandet."""
    repo = _repo(tmp_path, 28000)
    _git(repo, "checkout", "-q", "-b", "ticket/go")
    _commit(repo, 29000, "anhebung\n\n" + GO)
    _schreibe(repo, 29500)  # Folge-Commit ohne eigene Go-Zeile: lokal --no-verify, in CI deckt
    _git(repo, "commit", "-q", "--no-verify", "-m", "weiter")  # die Go-Zeile im PR-Bereich ihn
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "--no-verify", "-m", "Merge pull request #2", "ticket/go")
    _origin(repo)
    assert kern_budget._grenze(str(repo), "origin/main")["byte"]["wert"] == 29500
    _git(repo, "checkout", "-q", "-b", "ticket/folge")
    _schreibe(repo, 29500, "q")  # inhaltsaendernd, gleiche Groesse
    r = _git(repo, "commit", "-q", "-m", "gleich gross", check=False)
    assert r.returncode == 0, r.stderr
    assert "Sperrklinke" not in r.stderr
    _schreibe(repo, 29524, "q")  # Gegenprobe: groesser als der Landungsstand, ohne Go
    r = _git(repo, "commit", "-q", "-m", "+24 B", check=False)
    # W13-C1c E3, C3, Hans 2026-12-29: gleicher Fund, nur Hinweis.
    assert r.returncode == 0 and "Sperrklinke" in r.stderr and "haelt nicht an" in r.stderr


def _ci_weg(repo, pr_base, pr_head):
    """Der CI-Weg wie im Workflow ks-gate-push.yml: merge-base, `git reset --soft`, danach
    `ks_gate.py --msg-bereich <base>..<head>` mit GITHUB_ACTIONS."""
    base = _git(repo, "merge-base", pr_base, pr_head).stdout.strip()
    _git(repo, "checkout", "-q", "--detach", pr_head)
    _git(repo, "reset", "-q", "--soft", base)
    env = dict(os.environ, GITHUB_ACTIONS="true")
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "ks_gate.py"), "--msg-bereich",
         "%s..%s" % (base, pr_head)],
        cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, **verborgen_kwargs())


def _ci_repo(tmp_path):
    """main 30000 -> Zweig `pr` am Abzweig; main wird danach auf 29000 gekuerzt (origin/main)."""
    repo = _repo(tmp_path, 30000)
    _git(repo, "checkout", "-q", "-b", "pr")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, 29000, "main kuerzt")
    _origin(repo)
    _git(repo, "checkout", "-q", "pr")
    return repo


def test_e_ci_weg_reiner_nachzug_pr_blockt_nicht(tmp_path):
    repo = _ci_repo(tmp_path)
    _schreibe(repo, 29000)  # Zweig traegt denselben Stand wie main (byte-gleich), Diff zum Abzweig
    _git(repo, "commit", "-q", "--no-verify", "-m", "nachzug")
    kopf = _git(repo, "rev-parse", "HEAD").stdout.strip()
    r = _ci_weg(repo, "origin/main", kopf)
    assert r.returncode == 0, r.stderr
    assert "reiner Nachzug" in r.stderr
    assert "Sperrklinke" not in r.stderr


def test_e_ci_weg_pr_mit_mehr_bytes_ohne_go_blockt_mit_go_nicht(tmp_path):
    repo = _ci_repo(tmp_path)
    _schreibe(repo, 29100, "z")
    _git(repo, "commit", "-q", "--no-verify", "-m", "waechst")
    kopf = _git(repo, "rev-parse", "HEAD").stdout.strip()
    r = _ci_weg(repo, "origin/main", kopf)
    # W13-C1c E3, C3, Hans 2026-12-29: auch CI meldet den Fund ohne Block.
    assert r.returncode == 0 and "Sperrklinke" in r.stderr and "haelt nicht an" in r.stderr
    _git(repo, "checkout", "-q", "-f", "pr")
    _git(repo, "commit", "-q", "--no-verify", "--amend", "-m", "waechst\n\n" + GO)
    kopf = _git(repo, "rev-parse", "HEAD").stdout.strip()
    r = _ci_weg(repo, "origin/main", kopf)
    assert r.returncode == 0, r.stderr
    assert not any("Sperrklinke" in z for z in r.stderr.splitlines() if " INFO" not in z)
