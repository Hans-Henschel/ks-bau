"""E2: `wegwerf` aus der Werkzeug-Kopie. Wegwerf-Repos unter tmp_path; gh/Orca sind Nähte, nichts wird geraeumt."""
import json
import subprocess

import pytest

import orca_ticket as ot
import worker_orte_raeumen as wor
import worker_start as ws
import worker_tafel as wt
from worker_ablage import WorkerFehler

KLON_URL = "https://example.invalid/team/ks-bau.git"


def git(ort, *args):
    subprocess.run(["git", "-C", str(ort), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True,
                   stdin=subprocess.DEVNULL, timeout=60)     # 60 s: grosszuegig, ein Haenger endet rot (H6)


def wegwerf_repo(ort, url, ticket_ordner, zweig):
    ort.mkdir(parents=True)
    git(ort, "init", "-q", "-b", "main")
    git(ort, "commit", "-q", "--allow-empty", "-m", "start")
    git(ort, "remote", "add", "origin", url)
    git(ort, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(ort, "worktree", "add", "-q", "-b", zweig, str(ticket_ordner))


class Naht(ot.Naht):
    """Echtes git (Prozess-Weg der Naht); GitHub und Orca ersetzt, jeder Schreibweg ist ein Fehler."""

    def __init__(self, klon):
        self.klon = klon

    def grundkopie_pfad(self, projekt):
        return self.klon

    def stellung(self, nr):
        return "an", "Test"

    def gh(self, *args, zeit=None):
        if args[:2] == ("issue", "list"):
            return json.dumps([{"number": 101}, {"number": 102}])
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": []})
        if args[:2] == ("issue", "view"):
            return json.dumps({"state": "CLOSED"})
        raise AssertionError(("kein Schreiben erlaubt", args))

    def orca(self, *args, zeit=None):
        raise AssertionError(("Orca nicht erwartet", args))


# Rueckverfolgung: Plan E2 Geplante Tests | Werkzeug und Hauptordner verschiedene Repos: Ordner beider, keiner als rest
def test_ordner_beider_repos_erkannt(tmp_path, monkeypatch):
    haupt, klon, dach = tmp_path / "Bau_System", tmp_path / "ks-bau" / "_haupt", tmp_path / "Bau_System.worktrees"
    wegwerf_repo(haupt, "https://example.invalid/team/kalter-stern.git", dach / "101", "ticket/101-a")
    wegwerf_repo(klon, KLON_URL, dach / "102", "ticket/102-b")
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setattr(ot, "ROOT", klon)
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda pfad=None: [
        {"id": "O1", "mechanik": "orca-worktree-rm", "stellung": "zaehlen", "wurzel": str(dach)}])
    monkeypatch.setattr(ot, "orca_repo_wurzeln", lambda naht: {})
    monkeypatch.setattr(ot, "werkstuecke_pruefen", lambda naht, b, *a, **kw: b)
    teil = ot.wegwerf(Naht(klon))
    assert teil["kandidaten"] == 2 and teil["zusatzzahl"] == 0 and teil["geraeumt"] == []
    assert {e["nr"]: e["grund"] for e in teil["uebersprungen"]} == {101: "sonstig", 102: "sonstig"}
    assert all(e["detail"] == "raeumbar" for e in teil["uebersprungen"]), teil["uebersprungen"]
    assert ot.steuer_wurzel() == klon                  # nach dem Lauf gilt wieder die Vorgabe
    assert (dach / "101").is_dir() and (dach / "102").is_dir()


# Rueckverfolgung: Plan E2 Geplante Tests | aus dem Klon ohne KS_SYSTEM_ORT oder Hauptordner gleich Kopie: kein Kind
def test_raeumen_ohne_systemort_startet_kein_kind(tmp_path, monkeypatch, capsys):
    klon = tmp_path / "ks-bau" / "_haupt"
    klon.mkdir(parents=True)
    git(klon, "init", "-q")                            # lesbare Herkunft: sonst bricht jeder Fall schon davor ab
    git(klon, "remote", "add", "origin", KLON_URL)
    for name in ("KS_SYSTEM_ORT", "KS_MAIN_ROOT", "MAIN_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(wor, "ROOT", klon)
    monkeypatch.setattr(wor, "raeum_liste_lesen", lambda: [
        {"id": "O1", "mechanik": "orca-worktree-rm", "stellung": "zaehlen", "wurzel": str(tmp_path)}])
    kinder = []

    def kind(argv):
        kinder.append(argv)
        return 1, "", "Attrappe"

    monkeypatch.setattr(wor, "_kind", kind)
    assert wor.main([]) == 1
    assert kinder == [] and "Loesch-Schutz" in capsys.readouterr().err
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("KS_MAIN_ROOT", str(klon))
    assert wor.main([]) == 1
    assert kinder == [] and "Loesch-Schutz" in capsys.readouterr().err
    monkeypatch.delenv("KS_MAIN_ROOT")
    wor.main([])
    assert len(kinder) == 1                            # Gegenprobe: mit gueltigem Ort startet das Kind


# Naechster: test_schutz_greift_bei_unlesbarer_herkunft; dort wird `wegwerf()` selbst nicht gerufen.
# Rueckverfolgung: Plan Abschnitt a | bricht der Starter laut ab, bevor irgendein Skript laeuft
def test_wegwerf_ohne_systemort_liest_und_raeumt_nichts(tmp_path, monkeypatch):
    klon = tmp_path / "ks-bau" / "_haupt"
    klon.mkdir(parents=True)
    git(klon, "init", "-q")
    git(klon, "remote", "add", "origin", KLON_URL)
    for name in ("KS_SYSTEM_ORT", "KS_MAIN_ROOT", "MAIN_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ot, "ROOT", klon)
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda pfad=None: pytest.fail("Raeum-Weg ohne Schutz erreicht"))
    with pytest.raises(ot.Abbruch, match="Loesch-Schutz"):
        ot.wegwerf(Naht(klon), ausfuehren=True)        # Naht: jeder GitHub-/Orca-Schreibweg waere ein Fehler


# Naechster: test_raeumen_ohne_systemort_startet_kein_kind; dort ist KS_SYSTEM_ORT leer oder die Kopie.
# Rueckverfolgung: Plan Abschnitt a | bricht der Starter laut ab, bevor irgendein Skript laeuft
def test_schutz_greift_bei_unlesbarer_herkunft(tmp_path, monkeypatch, capsys):
    klon = tmp_path / "ks-bau" / "_haupt"
    klon.mkdir(parents=True)                           # kein Repo: origin nicht feststellbar
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))  # Hauptordner gueltig: trotzdem Abbruch
    monkeypatch.setattr(ot, "ROOT", klon)
    with pytest.raises(ot.Abbruch, match="nicht feststellbar"):
        with ot.steuer_auf_hauptordner():
            pytest.fail("Raeum-Weg trotz unbekannter Herkunft erreicht")
    monkeypatch.setattr(wor, "ROOT", klon)
    kinder = []
    monkeypatch.setattr(wor, "_kind", lambda argv: kinder.append(argv) or (1, "", "Attrappe"))
    assert wor.main([]) == 1
    assert kinder == [] and "nicht feststellbar" in capsys.readouterr().err
    with pytest.raises(WorkerFehler, match="nicht feststellbar"):
        ws.startort_pruefen(klon, tmp_path / "Bau_System")
    with pytest.raises(WorkerFehler, match="nicht feststellbar"):
        wt.werkzeug_ort(klon, tmp_path / "Bau_System")
