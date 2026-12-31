"""W-KERNUMBAU-5 (E4 Teil 1): abgenommene Beispiele 1-6 aus dem Wellen-Bauplan W5.

Je Beispiel ein Test, die Nummer steht im Namen. Alles laeuft in Wegwerf-Git-Repos
(tmp_path): kein Netz, kein echtes origin ("origin/main" ist ein lokaler Ref), die globale
Codex-Datei kommt ueber die Umgebungsvariable KS_CODEX_GLOBAL_AGENTS statt ueber das echte
Home. Keine Zeitgrenzen (Lebenszeichen-Regel).
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "hooks"))
from checks import kern_budget  # noqa: E402
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Repos und die echte Haken-Huelle als Kindprozess",
    zustaendig="ticket-6064")

KS_GATE = ROOT / "scripts" / "ks_gate.py"
GO = "Kern-Budget-Go: 2026-10-26 Hans: Anhebung freigegeben"


def _repo_mit_langer_zeile(tmp_path):
    """main traegt eine 600-Zeichen-Zeile: ein Tausch ihres Inhalts ist C5 ohne Wachstum."""
    repo = _repo(tmp_path)
    _stage_text(repo, _agents(29000) + "w" * 600 + "\n")
    _git(repo, "commit", "-q", "-m", "basis")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo


def test_wachstum_blockt_und_zeilenlaenge_meldet_nur(tmp_path):
    # W15-A, Hans 2026-12-31: Kern-Wachstum haelt an, Zeilenlaenge (C5) meldet nur.
    repo = _repo_mit_langer_zeile(tmp_path)
    lang = "w" * 600 + "\n"
    auswege = ("an anderer Stelle in AGENTS.md",
               "Kern-Budget-Go: <JJJJ-MM-TT> <Hans-Wortlaut>")

    # gewachsen -> rot, beide Auswege: lokal, ks_gate.py und Haken
    _stage_text(repo, _agents(29100) + lang)
    blocks = _blocks(_lokal(repo))
    assert len(blocks) == 1 and "Sperrklinke Byte" in blocks[0][3]
    ci, hook = _ci(repo), _hook(repo, "ohne Go\n")
    assert ci.returncode == 1 and hook.returncode == 1, (ci.stderr, hook.stderr)
    for muss in auswege:
        for text in (blocks[0][3], ci.stderr, hook.stderr):
            assert muss in text, muss

    # gleich gross (anderer Inhalt) und kleiner -> gruen
    for text in ((_agents(29000) + lang).replace("y", "q", 1), _agents(28900) + lang):
        _stage_text(repo, text)
        assert _keine_funde(_lokal(repo))
        assert _ci(repo).returncode == 0
        assert _hook(repo, "ohne Go\n").returncode == 0

    # gewachsen mit Go-Zeile -> gruen
    _stage_text(repo, _agents(29100) + lang)
    assert _keine_funde(_lokal(repo, nachricht="x\n\n" + GO + "\n"))
    assert _hook(repo, "x\n\n" + GO + "\n").returncode == 0
    basis = _git(repo, "rev-parse", "HEAD")
    _git(repo, "commit", "-q", "-m", "pr\n\n" + GO)
    kopf = _git(repo, "rev-parse", "HEAD")
    _git(repo, "reset", "-q", "--soft", basis)
    r = _ci(repo, "%s..%s" % (basis, kopf))
    assert r.returncode == 0, r.stderr

    # nur lange Zeile ohne Wachstum -> gruen mit Hinweis
    _stage_text(repo, _agents(29000) + "z" * 600 + "\n")
    hinweise = _hinweise(_lokal(repo))
    assert len(hinweise) == 1 and "neue/verlaengerte" in hinweise[0][3]
    assert _ci(repo).returncode == 0
    r = _hook(repo, "ohne Go\n")
    assert r.returncode == 0 and "haelt nicht an" in r.stderr, r.stderr

    # beides zugleich -> zwei getrennte Funde
    _stage_text(repo, _agents(29100) + "z" * 600 + "\n")
    findings = _lokal(repo)
    hinweise = [f for f in findings if f[0] == "hinweis"]
    blocks = _blocks(findings)
    assert len(blocks) == 1 and len(hinweise) == 1
    assert "neue/verlaengerte" not in blocks[0][3]
    assert "Sperrklinke" not in hinweise[0][3]


def test_weiche_grenzen_melden_feste_obergrenze_haelt(tmp_path, monkeypatch):
    # W15-A, Hans 2026-12-31: weich ist nur noch C5, darum Aufbau ohne Wachstum.
    repo = _repo_mit_langer_zeile(tmp_path)
    _stage_text(repo, _agents(29000) + "z" * 600 + "\n")
    findings = _lokal(repo)
    assert not _blocks(findings)
    hinweise = [f for f in findings if f[0] == "hinweis"]
    assert hinweise and "haelt nicht an" in hinweise[0][3]
    assert "neue/verlaengerte" in hinweise[0][3]
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    r = _ci(repo)
    assert r.returncode == 0 and "::warning::" in r.stdout + r.stderr
    assert "haelt nicht an" in summary.read_text(encoding="utf-8")
    _stage(repo, 33000)
    # W15-A, Hans 2026-12-31: 33000 ist auch Wachstum; mit Go bleibt allein die Obergrenze.
    findings = _lokal(repo, nachricht="x\n\n" + GO + "\n")
    assert _blocks(findings)
    assert "Sperrklinke" not in _blocks(findings)[0][3]
    assert _ci(repo).returncode == 1


def test_commit_msg_ausfall_warnt_verstoss_haelt(tmp_path):
    repo = _repo(tmp_path, 30000)
    _stage(repo, 33000)
    assert _hook(repo, "ohne Go\n").returncode == 1
    ziel = repo / "scripts/hooks/checks/kern_budget.py"
    # V1: Huelle ohne main(); Fremdprozess nur an der Interpreter-Grenze ersetzt.
    # W13-C1c Runde 5: Hook und ausgefuehrter Kern duerfen verschiedene Staende haben.
    for alt in (False, True):
        for aus_head in (False, True):
            for code in (0, 1, 2, 3, 10, 17):
                marker = "" if alt else "# kern_budget_ausfall\n"
                ziel.write_text(marker + "import sys\nsys.exit(%d)\n" % code, encoding="utf-8")
                if aus_head:
                    _git(repo, "add", "scripts/hooks/checks/kern_budget.py")
                    _git(repo, "-c", "core.hooksPath=", "commit", "-q", "-m", "Budget-Fassung")
                    ziel.unlink()  # Eigene, nur im Wegwerf-Repo angelegte Testdatei.
                r = subprocess.run(["sh", str(ROOT / "scripts/githooks/commit-msg"), "MSG"],
                                   cwd=repo, capture_output=True, text=True,
                                   stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
                block = code == 10 or (alt and code == 1)
                assert r.returncode == int(block), (alt, aus_head, code, r.stderr)
                assert ("Meldung statt Block" in r.stderr) is (code != 0 and not block)
    r = subprocess.run(["sh", str(ROOT / "scripts/githooks/commit-msg")],
                       cwd=repo, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
    assert r.returncode == 0 and "keine Nachrichten-Datei" in r.stderr


def _git(repo, *args, check=True):
    r = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
    if check and r.returncode != 0:
        raise AssertionError("git %s: %s" % (args, r.stderr))
    return r.stdout.strip()


def _agents(nbytes):
    """AGENTS.md-Inhalt mit genau <nbytes> Byte, ASCII, Zeilen < 400 Zeichen, mit Marker."""
    m = (nbytes - 20) // 100
    kopf = "KS-KERNEL:BEGIN" + "x" * (nbytes - 100 * m - 1 - len("KS-KERNEL:BEGIN"))
    text = kopf + "\n" + ("y" * 99 + "\n") * m
    assert len(text.encode()) == nbytes
    return text


def _commit_main(repo, nbytes, nachricht):
    (repo / "AGENTS.md").write_text(_agents(nbytes), encoding="utf-8", newline="")
    _git(repo, "add", "AGENTS.md")
    _git(repo, "commit", "-q", "-m", nachricht)
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")


def _repo(tmp_path, *staende):
    """Wegwerf-Repo: je Stand (Byte) ein main-Commit; origin/main = letzter Stand."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for i, n in enumerate(staende):
        _commit_main(repo, n, "stand %d" % i)
    return repo


def _stage(repo, nbytes):
    (repo / "AGENTS.md").write_text(_agents(nbytes), encoding="utf-8", newline="")
    _git(repo, "add", "AGENTS.md")


@pytest.fixture(autouse=True)
def _umgebung(monkeypatch, tmp_path):
    """Lokaler Lauf, globale Codex-Datei standardmaessig nicht vorhanden (-> 0 B)."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("KS_CODEX_GLOBAL_AGENTS", str(tmp_path / "keine_globale_datei.md"))


def _blocks(findings):
    return [f for f in findings if f[0] == "block"]


def _keine_funde(findings):
    # W13-C1c E3: Freigabe und unveraenderter Bestand bleiben frei von Hinweisen.
    return not [f for f in findings if f[0] in ("block", "hinweis")]


def _hinweise(findings):
    # W13-C1c E3, C5, Hans 2026-12-29: Zeilenlaenge ist Hinweis statt Block.
    assert not _blocks(findings), findings
    return [f for f in findings if f[0] == "hinweis" and "haelt nicht an" in f[3]]


def _lokal(repo, nachricht=None):
    findings, _hinweise = kern_budget.pruefe(repo, nachricht=nachricht)
    return findings


def _ci(repo, nachricht_bereich=None):
    """CI-Nachbildung: GITHUB_ACTIONS gesetzt, ks_gate.py ueber den Index (wie der Workflow)."""
    env = dict(os.environ, GITHUB_ACTIONS="true")
    args = [sys.executable, str(KS_GATE)]
    if nachricht_bereich:
        args += ["--msg-bereich", nachricht_bereich]
    return subprocess.run(args, cwd=str(repo), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env,
                          stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())


def test_beispiel_1_auf_der_grenze_eine_zeile_mehr_lehnt_ab_lokal_und_ci(tmp_path):
    repo = _repo(tmp_path, 30000)
    _stage(repo, 30100)  # eine Zeile (100 B) hinzu, nichts gekuerzt
    # W15-A, Hans 2026-12-31: Wachstum blockt wieder.
    blocks = _blocks(_lokal(repo))
    assert len(blocks) == 1
    text = blocks[0][3]
    for muss in ("Ist:", "Grenze:", "Herkunfts-Commit:", "Ablage-Reihenfolge", "Auswege"):
        assert muss in text, muss
    r = _ci(repo)
    assert r.returncode == 1
    assert "Kern-Budget verletzt" in r.stderr


def test_beispiel_2_nach_kuerzung_300_byte_ohne_ausgleich_lehnt_ab(tmp_path):
    repo = _repo(tmp_path, 31000, 30500)  # Kuerzung um 500 B ist gelandet
    _stage(repo, 30800)                   # +300 B ohne Ausgleich
    assert _blocks(_lokal(repo))  # W15-A, Hans 2026-12-31: Wachstum blockt
    # Gegenprobe: gleicher Stand wie der Tiefststand (Ausgleich) geht durch.
    _stage(repo, 30500)
    assert _keine_funde(_lokal(repo))


def test_beispiel_3_ueber_grenze_nur_mit_go_dann_zaehlt_tiefststand_neu(tmp_path):
    repo = _repo(tmp_path, 30000)
    _stage(repo, 30500)  # > Grenze 30000, aber <= 32768 - 0
    # W15-A, Hans 2026-12-31: ohne Go wieder Block.
    assert _blocks(_lokal(repo)), "ohne Go muss der Commit abgelehnt werden"
    assert _keine_funde(_lokal(repo, nachricht="x\n\n" + GO + "\n")), "mit Go muss er durchgehen"
    # ab dort zaehlt der Tiefststand neu: der Go-Commit ist gelandet (Stand 30500)
    _commit_main(repo, 30500, "anheben\n\n" + GO)
    _stage(repo, 30600)
    # W15-A, Hans 2026-12-31: Wachstum ueber den neuen Stand blockt.
    assert _blocks(_lokal(repo)), "nach dem Go gilt 30500 als neuer Tiefststand"
    _stage(repo, 30500)
    assert _keine_funde(_lokal(repo))


def test_beispiel_4_ueber_32768_lehnt_auch_mit_go_ab_lokal_und_ci(tmp_path):
    repo = _repo(tmp_path, 30000)
    _stage(repo, 33000)
    assert _blocks(_lokal(repo, nachricht="x\n\n" + GO + "\n"))
    # CI: PR-Kopf mit Go-Zeile in der Nachricht, danach wie im Workflow `git reset --soft <base>`
    basis = _git(repo, "rev-parse", "HEAD")
    _git(repo, "commit", "-q", "-m", "pr\n\n" + GO)
    kopf = _git(repo, "rev-parse", "HEAD")
    _git(repo, "reset", "-q", "--soft", basis)
    r = _ci(repo, "%s..%s" % (basis, kopf))
    assert r.returncode == 1
    assert "32768" in r.stderr


def test_beispiel_5_mit_go_aber_globale_datei_1000_byte_lehnt_lokal_ab(tmp_path, monkeypatch):
    glob = tmp_path / "global_agents.md"
    glob.write_bytes(b"g" * 1000)
    monkeypatch.setenv("KS_CODEX_GLOBAL_AGENTS", str(glob))
    repo = _repo(tmp_path, 31000)
    _stage(repo, 32000)  # 32000 + 1000 > 32768
    blocks = _blocks(_lokal(repo, nachricht="x\n\n" + GO + "\n"))
    assert len(blocks) == 1
    text = blocks[0][3]
    assert "32000" in text and "1000" in text
    assert "globale Datei leeren oder AGENTS.md kuerzen" in text
    assert "CI" in text and "nicht" in text
    # CI selbst prueft die globale Datei nicht (sagt das) und laesst 32000 mit Go durch
    basis = _git(repo, "rev-parse", "HEAD")
    _git(repo, "commit", "-q", "-m", "pr\n\n" + GO)
    kopf = _git(repo, "rev-parse", "HEAD")
    _git(repo, "reset", "-q", "--soft", basis)
    r = _ci(repo, "%s..%s" % (basis, kopf))
    assert r.returncode == 0, r.stderr
    assert not any("Sperrklinke" in z for z in r.stderr.splitlines() if " INFO" not in z)


def test_beispiel_6_globale_datei_fehlt_zaehlt_null_und_laeuft_ohne_fehler(tmp_path):
    repo = _repo(tmp_path, 30000)
    _stage(repo, 30000)
    findings, _ = kern_budget.pruefe(repo)
    assert _keine_funde(findings)
    assert not [f for f in findings if "Fehler" in f[3] or "Traceback" in f[3]]
    assert kern_budget.global_groesse()[0] == 0


def _hook(repo, nachricht, monkeypatch_env=None):
    """Der echte commit-msg-Hook per Direktaufruf (core.hooksPath zeigt auf den Hauptordner)."""
    sh = __import__("shutil").which("sh")
    if not sh:
        pytest.skip("sh nicht verfuegbar")
    ziel = repo / "scripts" / "hooks" / "checks"
    ziel.mkdir(parents=True, exist_ok=True)
    (ziel / "kern_budget.py").write_bytes((ROOT / "scripts/hooks/checks/kern_budget.py").read_bytes())
    msg = repo / "COMMIT_MSG_TEST"
    msg.write_text(nachricht, encoding="utf-8")
    return subprocess.run([sh, str(ROOT / "scripts/githooks/commit-msg"), str(msg)],
                          cwd=str(repo), capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())


def _zweig_und_main_aendert_kopf(ordner, commit_nachricht):
    """Zweig haengt 100 B an AGENTS.md an; main aendert danach gleich gross eine fruehere Zeile."""
    ordner.mkdir()
    repo = _repo(ordner, 30000)
    _git(repo, "switch", "-q", "-c", "zweig")
    _stage(repo, 30100)
    _git(repo, "commit", "-q", "-m", commit_nachricht)
    _git(repo, "switch", "-q", "main")
    _stage_text(repo, _agents(30000).replace("y", "m", 1))
    _git(repo, "commit", "-q", "-m", "main aendert")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "switch", "-q", "zweig")
    return repo


def test_go_im_zweig_gilt_lokal_fuer_folgecommit_und_merge(tmp_path):
    repo = _zweig_und_main_aendert_kopf(tmp_path / "mit", "wachsen\n\n" + GO)
    # Folge-Commit an AGENTS.md ohne Go-Zeile
    _stage_text(repo, _agents(30100)[:-2] + "q\n")
    r = _hook(repo, "folge\n")
    assert r.returncode == 0, r.stderr
    assert "frueheren Commit des Zweigs" in r.stderr
    _git(repo, "commit", "-q", "-m", "folge")
    # git merge origin/main: Ergebnis traegt main-Aenderung und Zweig-Wachstum
    _git(repo, "merge", "--no-commit", "--no-ff", "origin/main")
    r = _hook(repo, "Merge origin/main\n")
    assert r.returncode == 0, r.stderr
    assert "frueheren Commit des Zweigs" in r.stderr
    # Gegenprobe: ohne fruehere Go-Zeile bleiben beide rot
    repo = _zweig_und_main_aendert_kopf(tmp_path / "ohne", "wachsen")
    _stage_text(repo, _agents(30100)[:-2] + "q\n")
    r = _hook(repo, "folge\n")
    assert r.returncode == 1 and "Sperrklinke" in r.stderr, r.stderr
    _git(repo, "commit", "-q", "-m", "folge")
    _git(repo, "merge", "--no-commit", "--no-ff", "origin/main")
    r = _hook(repo, "Merge origin/main\n")
    assert r.returncode == 1 and "Sperrklinke" in r.stderr, r.stderr


def test_zweig_hinter_main_ohne_wachstum_blockt_lokal_nicht(tmp_path):
    repo = _repo(tmp_path, 30000)
    _git(repo, "switch", "-q", "-c", "zweig")
    _git(repo, "switch", "-q", "main")
    _commit_main(repo, 29000, "main kuerzt")
    _git(repo, "switch", "-q", "zweig")
    _stage_text(repo, _agents(30000).replace("y", "q", 1))
    r = _hook(repo, "gleich gross\n")
    assert r.returncode == 0, r.stderr
    assert "hinter origin/main" in r.stderr and "rebasen" in r.stderr
    # Gegenprobe: gleicher Fall in CI bleibt rot
    r = _ci(repo)
    assert r.returncode == 1 and "Sperrklinke" in r.stderr, r.stderr
    # Gegenprobe: der Zweig waechst selbst
    _stage(repo, 30100)
    r = _hook(repo, "waechst\n")
    assert r.returncode == 1 and "Sperrklinke" in r.stderr, r.stderr


def test_hook_commit_msg_direktaufruf_mit_und_ohne_go(tmp_path):
    repo = _repo(tmp_path, 30000)
    _stage(repo, 30500)
    r = _hook(repo, "ohne Freigabe\n")
    # W15-A, Hans 2026-12-31: der Haken blockt Wachstum ohne gueltige Go-Zeile (Exit 1).
    assert r.returncode == 1 and "Kern-Budget verletzt" in r.stderr and "Sperrklinke" in r.stderr
    r = _hook(repo, "mit Freigabe\n\n# Kommentarzeile\n" + GO + "\n")
    assert r.returncode == 0, r.stderr
    assert not any("Sperrklinke" in z for z in r.stderr.splitlines() if " INFO" not in z)
    # fehlerhafte Zeile (ohne Datum) hebt nichts an
    r = _hook(repo, "Kern-Budget-Go: bitte\n")
    assert r.returncode == 1 and "Sperrklinke" in r.stderr  # W15-A, Hans 2026-12-31
    # auskommentierte Zeile (Git-Vorlage) zaehlt nicht
    r = _hook(repo, "# " + GO + "\n")
    assert r.returncode == 1 and "Sperrklinke" in r.stderr  # W15-A, Hans 2026-12-31


def test_hook_commit_msg_ohne_agents_md_im_commit_laeuft_still(tmp_path):
    repo = _repo(tmp_path, 30000)
    (repo / "andere.txt").write_text("x", encoding="utf-8")
    _git(repo, "add", "andere.txt")
    r = _hook(repo, "egal\n")
    assert r.returncode == 0 and r.stderr.strip() == ""


def test_audit_a_kaputte_freigabe_zeile_in_der_historie_setzt_nichts_zurueck(tmp_path):
    """Nur eine formgueltige Zeile (dieselbe Funktion wie bei der laufenden Nachricht) zaehlt."""
    repo = _repo(tmp_path, 30000, 29000)
    _commit_main(repo, 30500, "kaputt\n\nKern-Budget-Go: bitte")  # ohne Datum/Wortlaut
    _stage(repo, 30000)
    # W15-A, Hans 2026-12-31: Wachstum blockt.
    assert _blocks(_lokal(repo)), "kaputte Zeile darf die Sperrklinke nicht neu ansetzen (29000)"
    # Gegenprobe: dieselbe Historie mit formgueltiger Zeile setzt neu an (30500)
    _commit_main(repo, 30600, "ok\n\n" + GO)
    # Nicht byte-gleich mit main: die Gegenprobe muss die historische Freigabe lesen,
    # statt schon durch den reinen Nachzug entlastet zu werden (W13-C1c E3).
    _stage(repo, 30599)
    assert _keine_funde(_lokal(repo))


def test_audit_b_vorhandene_ueberlange_zeile_ein_zweites_mal_wird_gezaehlt(tmp_path):
    lang_a = "A" * 600
    lang_b = "B" * 600

    def inhalt(*lang):
        return "KS-KERNEL:BEGIN\n" + "".join(z + "\n" for z in lang) + ("y" * 99 + "\n") * 50

    repo = _repo(tmp_path)
    (repo / "AGENTS.md").write_text(inhalt(lang_a, lang_b), encoding="utf-8", newline="")
    _git(repo, "add", "AGENTS.md")
    _git(repo, "commit", "-q", "-m", "basis mit zwei Ueberlaengen")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    # gleiche Groesse, gleiche Zeilenzahl: B-Zeile entfernt, A-Zeile ein zweites Mal eingefuegt
    (repo / "AGENTS.md").write_text(inhalt(lang_a, lang_a), encoding="utf-8", newline="")
    _git(repo, "add", "AGENTS.md")
    hinweise = _hinweise(_lokal(repo))
    assert hinweise and "neue/verlaengerte Zeile" in hinweise[0][3]
    # Gegenprobe: unveraenderter Bestand bleibt erlaubt
    (repo / "AGENTS.md").write_text(inhalt(lang_a, lang_b), encoding="utf-8", newline="")
    _git(repo, "add", "AGENTS.md")
    assert _keine_funde(_lokal(repo))


def _historie_beschaedigen(repo):
    """Echter Git-Fehler in der Historienabfrage: der Eltern-Commit von origin/main fehlt."""
    sha = _git(repo, "rev-parse", "origin/main~1")
    obj = repo / ".git" / "objects" / sha[:2] / sha[2:]
    os.chmod(obj, 0o600)
    obj.unlink()
    assert subprocess.run(["git", "-C", str(repo), "rev-list", "origin/main", "--", "AGENTS.md"],
                          capture_output=True, **verborgen_kwargs()).returncode != 0


def test_audit_runde2_gemessener_verstoss_bleibt_bei_historienfehler(tmp_path):
    """Beispiel 4 + Doktrin 'ein gemessener Verstoss blockt': ein Git-Fehler in der
    Sperrklinke (laut Warnung) darf die schon festgestellte Obergrenzen-Verletzung nicht
    verschlucken - weder in pruefe() noch ueber ks_gate (CI) noch im commit-msg-Hook."""
    repo = _repo(tmp_path, 30000, 29900)
    _stage(repo, 33016)
    _historie_beschaedigen(repo)
    findings, _ = kern_budget.pruefe(repo, nachricht="x\n\n" + GO + "\n")
    assert _blocks(findings), "pruefe() muss die Obergrenze trotz Historienfehler melden"
    assert [f for f in findings if f[0] == "warn" and "Sperrklinke" in f[3]], "laute Warnung fehlt"
    r = _ci(repo)
    assert r.returncode == 1 and "32768" in r.stderr, r.stderr
    r = _hook(repo, "ohne\n")
    assert r.returncode == 1 and "32768" in r.stderr, r.stderr
    r = _hook(repo, "mit\n\n" + GO + "\n")
    assert r.returncode == 1 and "32768" in r.stderr, r.stderr


def _stage_text(repo, text):
    (repo / "AGENTS.md").write_text(text, encoding="utf-8", newline="")
    _git(repo, "add", "AGENTS.md")


def _ueberlang_block(findings):
    # Name aus der alten Abnahme; W13-C1c E3 verlangt denselben Fund als Hinweis.
    return [f for f in _hinweise(findings) if "Zeichen" in f[3] and "neue/verlaengerte" in f[3]]


def test_audit_3b_500_zeichen_regel_bleibt_bei_historienfehler(tmp_path):
    """Bauplan H2: die 500-Zeichen-Regel haengt am Basis-Stand, nicht an der Sperrklinke.
    Echter Historienfehler + neue Zeile > 500 Zeichen -> meldet; bestehende Ueberlaenge
    auf main bleibt erlaubt."""
    repo = _repo(tmp_path, 30000, 29900)
    _historie_beschaedigen(repo)
    _stage_text(repo, _agents(29000) + "z" * 600 + "\n")
    findings, _ = kern_budget.pruefe(repo)
    assert _ueberlang_block(findings), "neue Zeile > 500 muss trotz Historienfehler melden"
    assert [f for f in findings if f[0] == "warn" and "Historienabfrage" in f[3]]
    # Gegenprobe: dieselbe Ueberlaenge steht schon auf main -> kein Block durch sie.
    lang = _agents(29000) + "z" * 600 + "\n"
    (repo / "AGENTS.md").write_text(lang, encoding="utf-8", newline="")
    _git(repo, "add", "AGENTS.md")
    _git(repo, "commit", "-q", "-m", "bestand")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _stage_text(repo, lang)
    findings, _ = kern_budget.pruefe(repo)
    assert _keine_funde(findings)


def test_audit_3b_500_zeichen_regel_ohne_marker_basis_und_mit_freigabe(tmp_path):
    """Basis lesbar, aber ohne Start-Marker: die Regel gilt trotzdem; Freigabe-Zeile hebt sie nicht."""
    repo = _repo(tmp_path)
    (repo / "AGENTS.md").write_text("alter Rollen-Index\n", encoding="utf-8", newline="")
    _git(repo, "add", "AGENTS.md")
    _git(repo, "commit", "-q", "-m", "alt")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _stage_text(repo, _agents(29000) + "z" * 600 + "\n")
    assert _ueberlang_block(_lokal(repo))
    assert _ueberlang_block(_lokal(repo, nachricht="x\n\n" + GO + "\n"))


def test_audit_3b_ohne_basis_stand_laute_warnung_kein_block(tmp_path):
    """Keine main-Referenz: Bestand unbekannt -> Regel nicht pruefbar, laute Warnung,
    keine falsche Blockade (und kein stilles Entfallen)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "feature")
    _stage_text(repo, _agents(29000) + "z" * 600 + "\n")
    findings, _ = kern_budget.pruefe(repo)
    assert not _blocks(findings)
    assert [f for f in findings if f[0] == "warn" and "500" in f[3] and "nicht pruefbar" in f[3]]
