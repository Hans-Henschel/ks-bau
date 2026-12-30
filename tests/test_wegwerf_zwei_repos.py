"""E2: `wegwerf` aus der Werkzeug-Kopie. Wegwerf-Repos unter tmp_path; gh/Orca sind Nähte, nichts wird geraeumt."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import halte_tafel
import orca_ticket as ot
import ticket_sitzung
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


# --------------------------------------------------------------------------- #
# `gh` und `git` im Steuer-Kontext: echte `Naht.gh`, Attrappe nur am gh-Programm (leitet das Repo wie `gh` ab)
# --------------------------------------------------------------------------- #
GH_ATTRAPPE = """
import json, os, subprocess, sys
args, daten = sys.argv[1:], json.load(open(os.environ["KS_TEST_GH_DATEN"], encoding="utf-8"))
repo = args[args.index("--repo") + 1] if "--repo" in args else os.environ.get("GH_REPO")
repo = repo or subprocess.run(["git", "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
repo = repo.replace(chr(92), "/").rstrip("/").split("/")[-1].removesuffix(".git")
with open(daten["log"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"args": args, "repo": repo}) + chr(10))
antwort = ""
if args[:2] == ["issue", "list"]:
    antwort = [{"number": 101}]
elif args[:2] == ["issue", "view"]:
    antwort = {"number": 101, "state": "CLOSED", "labels": [], "comments": daten["kommentare"]}
elif args[:2] == ["pr", "list"]:
    antwort = daten["prs"] if repo == "kalter-stern" else []
elif args[0] == "api":
    antwort = {}
print(antwort if antwort == "" else json.dumps(antwort))
"""
HALTE_KIND = """
import sys
from pathlib import Path
sys.path.insert(0, %r)
import halte_tafel
halte_tafel.SKRIPTE = Path(__file__).resolve().parent     # wie das Kind aus der Kopie
sys.exit(halte_tafel.main())
"""


class EchtesGh(ot.Naht):
    """Echte `git`- und `gh`-Wege der Naht; nur Orca ist ersetzt. `rm` entfernt den Wegwerf-Ordner des Tests."""

    def __init__(self, haupt, klon, rm_geht=True):
        super().__init__()
        self.haupt, self.klon, self.rm_geht = haupt, klon, rm_geht

    def grundkopie_pfad(self, projekt):
        return self.klon if projekt == ticket_sitzung.WERKZEUG_PROJEKT else self.haupt

    def stellung(self, nr):
        return "an", "Test"

    def orca(self, *args, zeit=None):
        ordner = self.haupt.parent / "Bau_System.worktrees" / "101"
        if args[:2] == ("worktree", "rm"):
            if not self.rm_geht:            # Handgriff-Weg: Kind-Prozess `halte_tafel.py` aus demselben Ort
                raise ot.Abbruch("Attrappe verweigert rm")
            git(self.haupt, "worktree", "remove", str(ordner))
        eintraege = [{"id": "e1", "path": str(ordner), "branch": "refs/heads/ticket/101-a", "linkedIssue": 101,
                      "isMainWorktree": False}] if ordner.is_dir() else []
        return {"worktrees": eintraege, "repos": [], "terminals": [], "agents": [], "truncated": False,
                "hostScope": {"omittedHostIds": []}}


def lage_mit_merge(tmp_path, monkeypatch, marke_vor_merge):
    """Alt-Ticket 101: Ticket-Commit B per Merge M auf main; Ausfall-Vermerk und gruene Marke auf B oder M."""
    haupt, klon = tmp_path / "Bau_System", tmp_path / "ks-bau" / "_haupt"
    ordner = tmp_path / "Bau_System.worktrees" / "101"
    for ort, name in ((haupt, "kalter-stern"), (klon, "ks-bau")):
        fern = tmp_path / "fern" / (name + ".git")
        fern.mkdir(parents=True)
        git(fern, "init", "-q", "--bare", "-b", "main")
        ort.mkdir(parents=True)
        git(ort, "init", "-q", "-b", "main")
        git(ort, "commit", "-q", "--allow-empty", "-m", "start")
        git(ort, "remote", "add", "origin", str(fern))
        git(ort, "push", "-q", "origin", "main")
        (ort / "scripts").mkdir()
    git(haupt, "worktree", "add", "-q", "-b", "ticket/101-a", str(ordner))
    git(ordner, "commit", "-q", "--allow-empty", "-m", "arbeit")

    def kopf(ort):
        return subprocess.run(["git", "-C", str(ort), "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True, stdin=subprocess.DEVNULL, timeout=60).stdout.strip()

    vorher = kopf(ordner)
    git(haupt, "merge", "-q", "--no-ff", "-m", "merge", "ticket/101-a")
    git(haupt, "push", "-q", "origin", "main")
    merge = kopf(haupt)
    for ort in (haupt, klon):
        (ort / "scripts/halte_tafel.py").write_text(HALTE_KIND % str(Path(ot.__file__).parent), encoding="utf-8")
    daten, log, attrappe = tmp_path / "gh.json", tmp_path / "gh.log", tmp_path / "gh.py"
    attrappe.write_text(GH_ATTRAPPE, encoding="utf-8")
    kommentare = [
        "<!-- ks-praxis-ausfall #101 %s -->\nAusfall" % ("a" * 32),
        "PRAXIS-LAUF GRUEN commit=%s datum=2026-01-01 art=code" % (vorher if marke_vor_merge else merge)]
    daten.write_text(json.dumps({
        "log": str(log), "kommentare": [{"body": k, "createdAt": "2026-01-01T00:00:00Z"} for k in kommentare],
        "prs": [{"headRefName": "ticket/101-a", "mergeCommit": {"oid": merge},
                 "mergedAt": "2026-01-02T00:00:00Z"}]}), encoding="utf-8")
    # Die Abgleiche nach dem Schliessen laufen mit: `gh` ist hier die Attrappe.
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT", "KS_GH_ORDNER", "GH_REPO", "KS_WARTET_MARKE_GESPERRT",
                 "KS_BOARD_ABGLEICH_GESPERRT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(attrappe)]))
    monkeypatch.setenv("KS_TEST_GH_DATEN", str(daten))
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda pfad=None: [
        {"id": "O1", "mechanik": "orca-worktree-rm", "stellung": "raeumen", "go": "Test",
         "wurzel": str(ordner.parent)}])
    monkeypatch.setattr(ot, "orca_repo_wurzeln", lambda naht: {})
    monkeypatch.setattr(ot, "werkstuecke_pruefen", lambda naht, b, *a, **kw: b)
    return haupt, klon, ordner, log


def start_aus(ort, monkeypatch):
    """Die Skripte liegen in `ort`: Wurzel und Arbeitsordner der `gh`-Aufrufe wie bei diesem Start."""
    monkeypatch.setattr(ot, "ROOT", ort)
    for modul in (ticket_sitzung, halte_tafel):
        monkeypatch.setattr(modul, "SKRIPTE", ort / "scripts")


def gh_aufrufe(log):
    return [json.loads(z) for z in log.read_text(encoding="utf-8").splitlines()]


# Naechster: test_ordner_beider_repos_erkannt; dort ersetzt die Naht `gh`, das Repo wird nie abgeleitet.
# Rueckverfolgung: Plan W13-NACHTRAG, Ticket-Werkzeug (W13-D4), Beispiel 5 | alte Marke in der Meldung vor dem Raeumen
@pytest.mark.parametrize("von", ["haupt", "klon"])
def test_veraltete_praxis_marke_meldet_und_raeumt_aus_beiden_orten(tmp_path, monkeypatch, von):
    # V7: #5826 E1, Hans 2026-12-29: veraltete Marke ist Hinweis, kein Raeum-Halt.
    haupt, klon, ordner, log = lage_mit_merge(tmp_path, monkeypatch, marke_vor_merge=True)
    start_aus({"haupt": haupt, "klon": klon}[von], monkeypatch)
    teil = ot.wegwerf(EchtesGh(haupt, klon), ausfuehren=True)
    assert teil["kandidaten"] == 1 and [e["nr"] for e in teil["geraeumt"]] == [101], teil
    detail = teil["geraeumt"][0]["detail"]
    assert "Hinweis" in detail and "aelter als Merge" in detail, detail
    assert not ordner.exists()
    assert {a["repo"] for a in gh_aufrufe(log) if a["args"][:2] == ["pr", "list"]} == {"kalter-stern"}


@pytest.mark.parametrize("von", ["haupt", "klon"])
def test_veraltete_marke_und_ungelandeter_zweitzweig_sperren_beide_orte(tmp_path, monkeypatch, von):
    # V7: #5826 E1, Hans 2026-12-29: Marken-Hinweis verdeckt keinen harten Zweig-Fund.
    haupt, klon, ordner, log = lage_mit_merge(tmp_path, monkeypatch, marke_vor_merge=True)
    git(haupt, "checkout", "-q", "-b", "ticket/101-zweiter")
    git(haupt, "commit", "-q", "--allow-empty", "-m", "ungelandet")
    git(haupt, "checkout", "-q", "main")
    start_aus({"haupt": haupt, "klon": klon}[von], monkeypatch)
    teil = ot.wegwerf(EchtesGh(haupt, klon), ausfuehren=True)
    assert teil["kandidaten"] == 1 and teil["geraeumt"] == [], teil
    detail = teil["uebersprungen"][0]["detail"]
    assert "ticket/101-zweiter" in detail and "traegt einen ungelandeten Commit" in detail, detail
    assert "aelter als Merge" in detail and ordner.is_dir(), detail
    assert {a["repo"] for a in gh_aufrufe(log) if a["args"][:2] == ["pr", "list"]} == {"kalter-stern"}


# Naechster: test_veraltete_praxis_marke_meldet_und_raeumt_aus_beiden_orten; dort meldet die alte Marke ohne Raeum-Halt.
# Rueckverfolgung: Audit 88d15a5c1e68 Punkt 1 | jeder `gh`- und `git`-Aufruf antwortet wie beim Start aus dem Hauptordner
@pytest.mark.parametrize("rm_geht", [True, False])
def test_alle_aufrufe_aus_der_kopie_wie_aus_dem_hauptordner(tmp_path, monkeypatch, rm_geht):
    gits, popen = [], subprocess.Popen

    class Mitschrift(popen):
        def __init__(self, argv, *args, **kwargs):
            if Path(str(argv[0])).stem == "git":
                ziel = argv[argv.index("-C") + 1] if "-C" in argv else kwargs.get("cwd")
                gits.append((list(map(str, argv[1:])), None if ziel is None else str(Path(ziel).resolve())))
            super().__init__(argv, *args, **kwargs)

    laeufe = {}
    for von in ("haupt", "klon"):
        basis = tmp_path / von                     # eigene Wegwerf-Lage je Lauf: der Ordner wird geraeumt
        with monkeypatch.context() as m:
            haupt, klon, ordner, log = lage_mit_merge(basis, m, marke_vor_merge=False)
            start_aus({"haupt": haupt, "klon": klon}[von], m)
            m.setattr(subprocess, "Popen", Mitschrift)
            gits.clear()
            teil = ot.wegwerf(EchtesGh(haupt, klon, rm_geht), ausfuehren=True)
        assert [e["nr"] for e in teil["geraeumt"]] == ([101] if rm_geht else []), teil
        assert ordner.is_dir() is not rm_geht and ("Handgriff" in json.dumps(teil)) is not rm_geht, teil

        def neutral(wert, basis=basis):            # Ablageort und Commit-Kennungen der beiden Laeufe angleichen
            text = json.dumps(wert, ensure_ascii=False)
            for pfad in (str(basis.resolve()), str(basis)):
                text = text.replace(json.dumps(pfad)[1:-1], "<basis>").replace(pfad.replace(os.sep, "/"), "<basis>")
            text = re.sub(r"ks-ende-[\w-]+|[0-9a-f]{32}", "<kennung>", text)
            return re.sub(r"[0-9a-f]{40}|\b[0-9a-f]{7,12}\b", "<sha>", text)

        # Die Herkunfts-Frage an die eigene Kopie (Loesch-Schutz) gibt es nur beim Start aus ihr.
        laeufe[von] = ([neutral(g) for g in gits if "get-url" not in g[0]],
                       [neutral([a["args"][:4], a["repo"]]) for a in gh_aufrufe(log)],
                       [ziel for _, ziel in gits])
    assert laeufe["klon"][1] == laeufe["haupt"][1]
    assert laeufe["klon"][0] == laeufe["haupt"][0] and all(laeufe["klon"][2])
    arten = {tuple(json.loads(a)[0][:2]) for a in laeufe["klon"][1]}
    assert {("issue", "list"), ("issue", "view"), ("pr", "list"), ("issue", "comment")} <= arten, arten
    assert "KS_GH_ORDNER" not in os.environ
