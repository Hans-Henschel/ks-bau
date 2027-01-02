"""SYS-FIXDIENST-01 E1 (Ticket #4768): Landeweg blockiert bei gesetztem Kern-Schalter.

Plan: `docs/vorhaben/bau-system/4768-core-worktree-waechter/BAUPLAN_SYS-FIXDIENST-01_core-worktree.md`,
Abschnitte „Meldungsvertrag“ (M5) und „E1“, Tests 1 bis 7 (Test 6b/6c eingeschlossen).

Aufbau: echte Git-Repos unter tmp_path (nie ein echter Hauptordner, kein Netz): ein
bare-`origin`, ein Haupt-Klon `haupt` und ein zweiter Klon, der `origin` einen anstehenden
Fast-forward gibt. Der Schalter wird mit `git config --file <haupt>/.git/config` gesetzt
(genau die Datei, die der Vorfall #4597 beschrieb).

Testgrenzen (E1):
  faengt: Block am Eingang von `_hauptordner_nachziehen`/`pr_landen` (kein fetch/merge/push), Wortlaut
          nach M5, Schaltergrund im `INDETERMINATE`-Text, Auflösungsfehler als Block, falscher
          sauberer Arbeitsbaum bleibt unberuehrt.
  faengt NICHT: Verhalten auf Linux/macOS (ungemessen, Plan Abschnitt Messung); einen
          Parallel-Lauf auf dasselbe gemeinsame Repo (bekannte Grenze des Plans); echtes
          Mergify/GitHub (kein Netz, kein `gh`).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import welle_merge as wm  # noqa: E402
import ticket_sitzung as ts  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft echte git-Config-Schreibung durch Kindprozesse (git init, git config) im welle_merge-Wirkweg; ein Double wuerde den Wirkweg nicht fangen",
    zustaendig="ticket-4768 SYS-FIXDIENST-01",
)

STAND_UNBEKANNT = "Änderungsstand unbekannt, nichts überschrieben"
_ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]


def git(cwd, *args, check=True):
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")}
    p = subprocess.run(["git", *_ID, *args], cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, **verborgen_kwargs())
    if check:
        assert p.returncode == 0, (args, p.stdout, p.stderr)
    return p


def _rmtree(pfad):
    """Git-Objekte sind unter Windows schreibgeschuetzt: Schutz vor dem Loeschen aufheben (nur tmp_path)."""
    def rw(fkt, p, _exc):
        os.chmod(p, 0o700)
        fkt(p)
    shutil.rmtree(pfad, onerror=rw)


def config_datei(haupt):
    return Path(haupt) / ".git" / "config"


def setze(haupt, schluessel, wert):
    git(haupt, "config", "--file", str(config_datei(haupt)), schluessel, wert)


def haupt_main(haupt):
    return git(haupt, "--git-dir", str(Path(haupt) / ".git"), "rev-parse", "refs/heads/main").stdout.strip()


def origin_main_lokal(haupt):
    return git(haupt, "--git-dir", str(Path(haupt) / ".git"), "rev-parse",
               "refs/remotes/origin/main").stdout.strip()


@pytest.fixture
def lage(tmp_path):
    """origin (bare) + haupt (Klon, main, datei.txt=eins) + origin hat einen anstehenden Fast-forward (zwei)."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    haupt = tmp_path / "haupt"
    git(tmp_path, "init", "-q", "-b", "main", str(haupt))
    (haupt / "datei.txt").write_text("eins")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "start")
    git(haupt, "remote", "add", "origin", str(origin))
    git(haupt, "push", "-q", "-u", "origin", "main")
    # Kopie des alten Stands OHNE .git: aus Git-Sicht sauberer, aber falscher Arbeitsbaum.
    plain = tmp_path / "plain"
    plain.mkdir()
    shutil.copy(haupt / "datei.txt", plain / "datei.txt")
    zweiter = tmp_path / "zweiter"
    git(tmp_path, "clone", "-q", str(origin), str(zweiter))
    (zweiter / "datei.txt").write_text("zwei")
    git(zweiter, "commit", "-q", "-a", "-m", "zwei")
    git(zweiter, "push", "-q", "origin", "main")
    return type("Lage", (), {"origin": origin, "haupt": haupt, "plain": plain, "wurzel": tmp_path})()


@pytest.fixture
def aufrufe(monkeypatch):
    """Zaehlt jeden `_git`-Aufruf von welle_merge (Durchreichen an das echte `_git`)."""
    echt = wm._git
    liste = []

    def zaehlend(args_list, cwd=None):
        liste.append(list(args_list))
        return echt(args_list, cwd)
    monkeypatch.setattr(wm, "_git", zaehlend)
    return liste


def _hat(aufrufe, wort):
    return [a for a in aufrufe if wort in a]


def _norm(text):
    return text.replace("\\", "/")


def test_e1_01_core_worktree_fehlender_pfad_blockiert(lage, aufrufe):
    """Plan E1 Test 1 · Beispiel 1. Faengt: falsche Ursache „getrackte“ statt Schalter."""
    weg = str(lage.wurzel / "nirgends")
    setze(lage.haupt, "core.worktree", weg)
    ok, grund = wm._hauptordner_nachziehen(str(lage.haupt))
    assert ok is False
    assert grund.startswith("core.worktree gesetzt auf "), grund
    assert _norm(weg) in _norm(grund)
    assert _norm(str(config_datei(lage.haupt))) in _norm(grund)
    assert grund.endswith(STAND_UNBEKANNT)
    assert "getrackte" not in grund
    assert not _hat(aufrufe, "fetch") and not _hat(aufrufe, "merge")


def test_e1_02_core_bare_blockiert(lage, aufrufe):
    """Plan E1 Test 2 (Fall d2). Faengt: `core.bare=true` wird als „lokale Aenderungen“ gemeldet."""
    setze(lage.haupt, "core.bare", "true")
    ok, grund = wm._hauptordner_nachziehen(str(lage.haupt))
    assert ok is False
    assert grund.startswith("core.bare=true in "), grund
    assert _norm(str(config_datei(lage.haupt))) in _norm(grund)
    assert grund.endswith(STAND_UNBEKANNT)
    assert "getrackte" not in grund
    assert not _hat(aufrufe, "fetch") and not _hat(aufrufe, "merge")


def test_e1_03_sauberer_falscher_arbeitsbaum_kein_merge(lage, aufrufe):
    """Plan E1 Test 3 (Aufbau K7neu). Faengt: Merge in den falschen, sauberen Ordner mit Erfolgsmeldung."""
    setze(lage.haupt, "core.worktree", str(lage.plain))
    main_vorher = haupt_main(lage.haupt)
    origin_vorher = origin_main_lokal(lage.haupt)
    ok, grund = wm._hauptordner_nachziehen(str(lage.haupt))
    assert (ok, grund.startswith("core.worktree gesetzt auf ")) == (False, True), (ok, grund)
    assert not _hat(aufrufe, "merge") and not _hat(aufrufe, "fetch")
    assert (lage.plain / "datei.txt").read_text() == "eins"
    assert (lage.haupt / "datei.txt").read_text() == "eins"
    assert haupt_main(lage.haupt) == main_vorher
    assert origin_main_lokal(lage.haupt) == origin_vorher


def test_e1_04_fetch_fehler_nennt_schalter(lage, aufrufe):
    """Plan E1 Test 4. Faengt: bei kaputtem `origin` steht nur der Fetch-Grund, nicht der Schalter."""
    setze(lage.haupt, "core.worktree", str(lage.plain))
    git(lage.haupt, "remote", "set-url", "origin", str(lage.wurzel / "gibt_es_nicht.git"))
    ok, grund = wm._hauptordner_nachziehen(str(lage.haupt))
    assert ok is False
    assert grund.startswith("core.worktree gesetzt auf "), grund
    assert "fetch origin main gescheitert" not in grund      # nicht der Fetch-Grund
    assert len(_hat(aufrufe, "fetch")) == 0


def test_e1_05_pr_landen_blockiert_am_eingang(lage, aufrufe, monkeypatch):
    """Plan E1 Test 5 · Beispiel 1. Faengt: die Landung (Aufrufer-Weg `_pr_landen_mit_vortest`) erreicht
    `pr_landen`/`_current_branch`/status/fetch/Push trotz Schalter. `pr_landen` selbst bleibt unveraendert
    (W-ABBAU-3); die Eingangs-Pruefung sitzt im einzigen Aufrufer."""
    setze(lage.haupt, "core.worktree", str(lage.plain))

    def nie(*a, **k):
        raise AssertionError("die Landung darf nach dem Block nichts mehr tun")
    monkeypatch.setattr(wm, "pr_landen", nie)
    monkeypatch.setattr(wm, "_current_branch", nie)
    monkeypatch.setattr(wm, "_zweig_schloss", nie)
    r = ts._pr_landen_mit_vortest(wm, str(lage.haupt), str(lage.haupt), "ticket/x", "a" * 40, titel="t")
    assert r.status == "BLOCKED"
    assert r.message.startswith("core.worktree gesetzt auf "), r.message
    assert r.message.endswith(STAND_UNBEKANNT)
    assert aufrufe == []
    assert (lage.plain / "datei.txt").read_text() == "eins"


def _status_ausfall(monkeypatch):
    echt = wm._git

    def fake(args_list, cwd=None):
        if "status" in args_list:
            return subprocess.CompletedProcess(["git", *args_list], 128, "", "boom")
        return echt(args_list, cwd)
    monkeypatch.setattr(wm, "_git", fake)


def test_e1_06_status_fehler_ohne_schalter(lage, monkeypatch):
    """Plan E1 Test 6. Faengt: `status`-Fehler wird als „getrackte lokale Aenderungen“ missdeutet."""
    _status_ausfall(monkeypatch)
    ok, grund = wm._hauptordner_nachziehen(str(lage.haupt))
    assert (ok, grund) == (False, "git status nicht lesbar: boom — " + STAND_UNBEKANNT)
    # `pr_landen` bleibt unveraendert (W-ABBAU-3, Router-Entscheid): seine Status-Meldung ist nicht Teil
    # dieses Baus; der Status-Fehler-Grund gilt fuer den Nachzug (`_hauptordner_nachziehen`).


def test_e1_06b_herkunftsnachweis_traegt_schaltergrund(tmp_path):
    """Plan E1 Test 6b. Faengt: `INDETERMINATE` ohne den Schaltergrund, wenn origin/main fehlt."""
    haupt = tmp_path / "haupt"
    git(tmp_path, "init", "-q", "-b", "main", str(haupt))
    (haupt / "datei.txt").write_text("eins")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "start")
    setze(haupt, "core.worktree", str(tmp_path / "nirgends"))
    commit = git(haupt, "--git-dir", str(haupt / ".git"), "rev-parse", "HEAD").stdout.strip()
    r = wm._pr_nachziehen_und_nachweisen(str(haupt), str(haupt), "7", commit)
    assert r.status == "INDETERMINATE"
    assert "core.worktree gesetzt auf" in r.message, r.message


@pytest.mark.parametrize("fall", ["head_kaputt", "config_kaputt", "gitfile_ins_leere", "ziel_fehlt"])
def test_e1_06c_aufloesungsfehler_blockiert(lage, aufrufe, fall):
    """Plan E1 Test 6c (Faelle aus K14). Faengt: Aufloesungsfehler fuehrt ohne Block weiter zu fetch/merge."""
    haupt = lage.haupt
    if fall == "head_kaputt":
        (haupt / ".git" / "HEAD").write_text("kein gueltiger kopf\n")
    elif fall == "config_kaputt":
        config_datei(haupt).write_text("[core\n   kaputt = ===\n")
    elif fall == "gitfile_ins_leere":
        _rmtree(haupt / ".git")
        (haupt / ".git").write_text("gitdir: " + str(lage.wurzel / "nirgends_gitdir") + "\n")
    else:
        _rmtree(haupt)
    ok, grund = wm._hauptordner_nachziehen(str(haupt))
    assert ok is False
    assert grund.startswith("Kern-Schalter nicht bestimmbar: "), grund
    assert grund.endswith(STAND_UNBEKANNT)
    r = ts._pr_landen_mit_vortest(wm, str(haupt), str(haupt), "ticket/x", "a" * 40, titel="t")
    assert r.status == "BLOCKED" and r.message.startswith("Kern-Schalter nicht bestimmbar: "), r
    assert not _hat(aufrufe, "fetch") and not _hat(aufrufe, "merge")


def test_e1_07_absicherung_bestand(lage):
    """Plan E1 Test 7 (gruen auch auf altem Stand). Faengt: der Wächter darf gesunde Fälle nicht blockieren."""
    # fehlender Schluessel und explizit `core.bare=false`: kein Befund, normaler Nachzug
    setze(lage.haupt, "core.bare", "false")
    assert wm._hauptordner_nachziehen(str(lage.haupt)) == (True, "nachgezogen")
    assert (lage.haupt / "datei.txt").read_text() == "zwei"


def test_e1_07_absicherung_getrackt_dirty(lage):
    """Plan E1 Test 7: getrackt veraenderte Datei -> bisherige Meldung."""
    (lage.haupt / "datei.txt").write_text("lokal veraendert")
    ok, grund = wm._hauptordner_nachziehen(str(lage.haupt))
    assert ok is False
    assert grund.startswith("Hauptordner hat getrackte lokale Aenderungen")


def test_e1_07_absicherung_config_fehlt(lage):
    """Plan E1 Test 7: fehlende Config-Datei -> Block (nie grün); nichts wird überschrieben."""
    config_datei(lage.haupt).unlink()
    ok, grund = wm._hauptordner_nachziehen(str(lage.haupt))
    assert ok is False
    # Der Plan fordert Block bei unlesbarer Config: die Meldung muss den Kern-Schalter nennen.
    assert grund.startswith(("Kern-Schalter nicht lesbar: ", "Kern-Schalter nicht bestimmbar: ")), grund
    assert (lage.haupt / "datei.txt").read_text() == "eins"
