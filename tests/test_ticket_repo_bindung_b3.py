"""B′3: Tickets haben ein festes Repo, PR/CI folgen dem Ordner.

Abhaengigkeiten: welle_merge._gh/_gh_json und die _gh_befehl-Aufrufer;
Naht-Unterlauf, nachzug-Kommentar/Eltern, Halte-Tafel und Worker.
Neue Faehigkeiten oder Park-Punkte: leer. Netzaufrufe: leer.
"""
import ast
import json
import os
from pathlib import Path
import subprocess
from subprocess import run as original_run
import sys
from types import SimpleNamespace

import pytest

import welle_merge as wm
from start_hilfe import verborgen_kwargs


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=(
        "Prueft Umgebung und cwd ueber die echte Prozessgrenze (KS_GH_BIN) "
        "mit einem Wegwerf-Git-Repo; ein monkeypatch von subprocess.run "
        "belegt nur die Argumente, nicht die Vererbung im Kindprozess."
    ),
    zustaendig="Ticket #4606 (B′3)",
)


def test_ticket_repo_gleich_den_anderen_festwerten():
    import absender_vormerkung
    import projekt_einrichten
    import worker_schlange
    import orca_ticket
    assert wm.TICKET_REPO == absender_vormerkung.HERZSCHLAG_REPO
    assert wm.TICKET_REPO == projekt_einrichten.BAUSYSTEM_REPO
    assert wm.TICKET_REPO == worker_schlange.REPO_VOLL
    assert "github.com/" + wm.TICKET_REPO == orca_ticket.KS_KENNUNG


def test_gh_umgebung_bindet_issue_und_entfernt_geerbte_repo_variable_sonst(monkeypatch):
    monkeypatch.setenv("GH_REPO", "wer/fremd")
    vorher = dict(os.environ)
    assert wm.gh_umgebung(["issue", "view", "1"]) == dict(vorher, GH_REPO=wm.TICKET_REPO)
    monkeypatch.setenv("GH_REPO", "Hans-Henschel/kalter-stern")
    for args in (["pr", "view", "x"], ["run", "list"], ["repo", "view"],
                 ["api", "repos/{owner}/{repo}/actions/runs"]):
        erwartet = dict(os.environ)
        erwartet.pop("GH_REPO")
        assert wm.gh_umgebung(args) == erwartet
    monkeypatch.delenv("GH_REPO")
    assert wm.gh_umgebung(["pr", "list"]) == dict(os.environ)
    assert wm.gh_umgebung(["issue", "view", "1"])["GH_REPO"] == wm.TICKET_REPO


def test_welle_merge_gh_issue_geht_an_ticket_repo_pr_an_cwd(monkeypatch, tmp_path):
    aufrufe = []
    def run(args, **kw):
        aufrufe.append((args, kw))
        return subprocess.CompletedProcess(args, 0, "{}", "")
    monkeypatch.setattr(wm.subprocess, "run", run)
    monkeypatch.setenv("GH_REPO", "wer/fremd")
    for args in (["issue", "view", "1"], ["pr", "view", "x"]):
        assert wm._gh(args, str(tmp_path)).returncode == 0
    assert aufrufe[0][1].get("env", {}).get("GH_REPO") == "Hans-Henschel/kalter-stern"
    assert aufrufe[1][1]["cwd"] == aufrufe[0][1]["cwd"] == str(tmp_path)
    assert "GH_REPO" not in aufrufe[1][1]["env"]


@pytest.fixture
def gh_welt(tmp_path, monkeypatch):
    """Fake-gh nach gemessener Repo-Regel; Git bleibt echt, kein Netz."""
    root = tmp_path / "ks-bau"
    root.mkdir()
    for args in (["init"], ["remote", "add", "origin", "https://github.com/Hans-Henschel/ks-bau.git"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
    log = tmp_path / "gh-aufrufe"
    log.mkdir()
    fake = tmp_path / "gh.py"
    fake.write_text("import sys\nsys.path.insert(0, " + repr(str(Path(wm.__file__).resolve().parent))
                    + ")\nfrom start_hilfe import verborgen_kwargs\n" + '''import json, os, subprocess, sys, time
from pathlib import Path
a = sys.argv[1:]
p = subprocess.run(["git", "config", "--get", "remote.origin.url"],
                   capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
repo = os.environ.get("GH_REPO") or p.stdout.strip().removeprefix("https://github.com/").removesuffix(".git")
if "--repo" in a:
    repo = a[a.index("--repo") + 1]
# Ein Prozess je Aufruf: eigene Datei statt konkurrierender Append-Schreibvorgaenge.
stamp = time.time_ns()
log = Path(os.environ["B3_GH_LOG"]) / (str(stamp) + "-" + str(os.getpid()) + ".json")
log.write_text(json.dumps({"args": a, "repo": repo, "env_repo": os.environ.get("GH_REPO"), "cwd": os.getcwd(), "zeit_ns": stamp}), encoding="utf-8")
if a[:2] == ["repo", "view"]:
    print(json.dumps({"nameWithOwner": repo}))
elif a[:2] == ["issue", "view"]:
    if repo != "Hans-Henschel/kalter-stern":
        sys.exit("Could not resolve to an issue")
    print(json.dumps({"number": int(a[2]), "body": "", "comments": [], "state": "OPEN"}))
elif a[:2] == ["pr", "list"]:
    print(json.dumps([] if repo.endswith("/ks-bau") else [{"number": 4579}]))
elif a[:2] == ["api", "graphql"]:
    print(json.dumps([{"data": {"repository": {"issues": {"totalCount": 0, "nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}]))
elif a[0] == "api" and "/parent" in a[1]:
    print(json.dumps({"number": 9000, "state": "open"}))
elif a[0] == "api":
    # #5423: REST-Kopf enthaelt Anzahl, Kommentarseite bleibt Liste.
    if "/issues/" in a[1] and "/comments" not in a[1]:
        print(json.dumps({"number": int(a[1].split("/issues/")[1]), "body": "", "comments": 0}))
    else:
        print("[]")
else:
    print("ok")
''', encoding="utf-8")
    monkeypatch.setenv(wm.GH_BIN_ENV, json.dumps([sys.executable, str(fake)]))
    monkeypatch.setenv("B3_GH_LOG", str(log))
    monkeypatch.delenv("GH_REPO", raising=False)
    def aufrufe():
        return sorted((json.loads(p.read_text(encoding="utf-8")) for p in log.glob("*.json")),
                      key=lambda x: x["zeit_ns"])
    return root, aufrufe


def test_issue_aus_ks_bau_ordner_trifft_kalter_stern(gh_welt, monkeypatch):
    import ticket_sitzung as ts
    root = gh_welt[0]
    log = gh_welt[1]
    monkeypatch.setattr(ts, "SKRIPTE", root)
    assert json.loads(ts._gh("issue", "view", "4606", "--json", "number"))["number"] == 4606
    monkeypatch.setenv("GH_REPO", "Hans-Henschel/kalter-stern")
    assert json.loads(ts._gh("pr", "list")) == []
    assert [x["repo"] for x in log()] == ["Hans-Henschel/kalter-stern", "Hans-Henschel/ks-bau"]
    assert all(Path(x["cwd"]) == root for x in log())


def test_bau_repo_ohne_repo_view(gh_welt, monkeypatch):
    import ticket_sitzung as ts
    root = gh_welt[0]
    log = gh_welt[1]
    monkeypatch.setattr(ts, "SKRIPTE", root)
    assert ts._bau_repo() == wm.TICKET_REPO
    assert ts._projekt_repo("hmdi") == "Hans-Henschel/hmdi"
    assert log() == []


def test_pruef_kommentar_api_nennt_das_repo(monkeypatch, capsys):
    import pruef_zeilen as pz
    import ticket_sitzung as ts
    body = pz.baue_kommentar(station="plan-gc", pruef_kennung="b3", fingerabdruck="a" * 64,
                            plan_paare=[("docs/x.md", "b" * 64)], urteile=[("cli/m", "GO")],
                            fundstelle="x.log", einwaende=())
    calls = []
    def gh(*args):
        calls.append(args)
        return json.dumps({"issue_url": "https://api.github.com/repos/Hans-Henschel/kalter-stern/issues/4606", "body": body})
    def datei(inhalt, schalter, *args):
        calls.append(args)
        assert json.loads(inhalt)["body"] == body
    monkeypatch.setattr(ts, "_gh", gh)
    monkeypatch.setattr(ts, "_gh_mit_datei", datei)
    assert ts._pruefung_nachtragen("4606", SimpleNamespace(kommentar="123", fuellstand=None, antwort_datei=None)) == 0
    ziel = "repos/Hans-Henschel/kalter-stern/issues/comments/123"
    assert calls == [("api", ziel), ("api", "--method", "PATCH", ziel)]
    assert ts.PRUEF_KOMMENTAR_API % "123" == ziel
    capsys.readouterr()


def test_eigene_papiere_issue_view_traegt_ticket_repo(tmp_path, monkeypatch):
    import papier_umzug as pu
    import ticket_sitzung as ts
    rel = "docs/vorhaben/bau-system/4606-b3/BAUPLAN_B3.md"
    (tmp_path / rel).parent.mkdir(parents=True)
    (tmp_path / rel).write_text("# B3\n**Ticket:** #4606, #4607\n", encoding="utf-8")
    monkeypatch.setattr(pu, "_tracked", lambda root: [rel])
    # Nur die externe gh-Grenze ersetzen; Git-Aufloesung bleibt echt.
    calls = []
    def run(args, **kw):
        if args[0] == "git":
            return original_run(args, **{**kw, **verborgen_kwargs()})
        calls.append((args, kw))
        return subprocess.CompletedProcess(args, 0, '{"state":"CLOSED"}', "")
    monkeypatch.setattr(ts.subprocess, "run", run)
    ts._eigene_papiere(tmp_path, "4606")
    assert len(calls) == 1
    assert calls[0][0][-5:] == ["issue", "view", "4607", "--json", "state"]
    assert calls[0][1].get("env", {}).get("GH_REPO") == wm.TICKET_REPO


def test_jede_gh_befehl_stelle_nutzt_gh_umgebung_oder_steht_in_der_ausnahmeliste():
    ausnahmen = {
        ("nachzug", "_ticket_kommentar"): "issue comment nennt --repo",
        ("nachzug", "_melde_ziel"): "api-Pfad nennt Repo",
        # V-1: aus _melde_ziel herausgeloeste Planer-Lesung nennt weiterhin --repo.
        ("nachzug", "planer_melde_ziel"): "issue view nennt --repo",
        ("nachzug", "_bau_repo"): "liefert nur Ticket-Festwert",
    }
    fehlt = []
    for path in (Path(__file__).resolve().parents[1] / "scripts").rglob("*.py"):
        if "_archive" in path.parts:
            continue
        for fn in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)]
            namen = [n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id
                     for n in calls if isinstance(n.func, (ast.Name, ast.Attribute))]
            if "_gh_befehl" not in namen:
                continue
            if fn.name == "_gh_befehl":
                # Transparenter Programm-Listen-Adapter in worker_start, keine Prozess-Stelle.
                assert path.stem == "worker_start"
                assert len(fn.body) == 2 and isinstance(fn.body[-1], ast.Return)
                assert namen == ["_gh_befehl"]
                continue
            if (path.stem, fn.name) not in ausnahmen and "gh_umgebung" not in namen:
                fehlt.append(f"{path.name}:{fn.name}")
    assert fehlt == []


def test_naht_bau_repo_ist_festwert_und_unterlauf_erbt_es(tmp_path, monkeypatch):
    import orca_ticket as ot
    n = ot.Naht()
    def kein_gh(*args, **kw):
        pytest.fail("bau_repo darf gh repo view nicht aufrufen")
    monkeypatch.setattr(n, "_gh_original", kein_gh)
    assert n.bau_repo() == wm.TICKET_REPO
    werk = tmp_path / "fremd" / "spiel" / "2700"
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "fremd"))
    monkeypatch.setenv("GH_REPO", "wer/fremd")
    monkeypatch.setattr(n.legacy, "_werkstueck_pfad", lambda projekt, nr: werk)
    monkeypatch.setattr(n.legacy, "_ticket_ordner_zweig", lambda ordner, nr: None)
    monkeypatch.setattr(n.legacy, "_grundkopie_holen", lambda projekt, haupt: None)
    calls = []
    def run(args, **kw):
        calls.append((args, kw))
        return subprocess.CompletedProcess(args, 0, "ok", "")
    monkeypatch.setattr(ot.subprocess, "run", run)
    assert n.werkstueck_anlegen("2700", "spiel", "ticket/2700-x") == werk
    assert len(calls) == 1
    assert calls[0][1]["env"]["GH_REPO"] == wm.TICKET_REPO


def test_nachzug_kommentar_und_eltern_gehen_an_ticket_repo(gh_welt, monkeypatch):
    import nachzug
    root = gh_welt[0]
    log = gh_welt[1]
    monkeypatch.setattr(nachzug, "_starter_ticket", lambda ordner: None)
    monkeypatch.setattr(nachzug, "_ticket_nr", lambda ordner, cwd: "9102")
    assert nachzug._ticket_kommentar(root, root, "Betreff", "Text", nr="9102") == "geschrieben"
    assert nachzug._melde_ziel(root, root) == ("9000", "GitHub-Eltern", None)
    calls = log()
    # V-1: zusaetzliche Issue-Body-Lesung vor dem Eltern-Altweg; Repo-Zusicherungen bleiben.
    assert len(calls) == 3
    assert calls[0]["args"][:5] == ["issue", "comment", "9102", "--repo", wm.TICKET_REPO]
    assert calls[1]["args"] == ["issue", "view", "9102", "--repo", wm.TICKET_REPO, "--json", "body"]
    assert calls[2]["args"] == ["api", "repos/" + wm.TICKET_REPO + "/issues/9102/parent"]
    assert all(x["args"][:2] != ["repo", "view"] for x in calls)


def test_halte_tafel_gh_issue_und_api_tragen_ticket_repo(gh_welt, monkeypatch):
    import halte_tafel as ht
    root = gh_welt[0]
    log = gh_welt[1]
    monkeypatch.setattr(ht, "SKRIPTE", root)
    daten, grund = ht.ticket_lesen("4606")
    assert grund is None and daten["number"] == 4606
    lesen_calls = log()
    # #5423: REST bindet per URL statt GH_REPO; ein langsamer Prozess darf bei 2,5 s einmal neu geholt werden.
    assert all(c["env_repo"] is None for c in lesen_calls)
    lesen_urls = [c["args"][1] for c in lesen_calls]
    assert set(lesen_urls) == {
        "repos/" + wm.TICKET_REPO + "/issues/4606",
        "repos/" + wm.TICKET_REPO + "/issues/4606/comments?per_page=100&page=1"}
    assert all(1 <= lesen_urls.count(u) <= 2 for u in set(lesen_urls))
    assert ht._ticket_liste() == ([], None)
    liste_calls = log()[len(lesen_calls):]
    graphql = next(c for c in liste_calls if c["args"][1] == "graphql")
    assert "owner=Hans-Henschel" in graphql["args"]
    assert "name=kalter-stern" in graphql["args"]
    vor_kom = len(log())
    assert ht._kommentare_lesen("4606") == ([], None)
    kom_calls = log()[vor_kom:]
    # #5423: kleiner Kommentar-Sammler liest nur Seite 1, ohne zweiten Kopf-Aufruf (hoechstens 1 Haenger-Neuversuch).
    assert 1 <= len(kom_calls) <= 2 and all(c["env_repo"] is None for c in kom_calls)
    assert {c["args"][1] for c in kom_calls} == {
        "repos/" + wm.TICKET_REPO + "/issues/4606/comments?per_page=100&page=1"}
    # Ausdrueckliche fremde Kommentar-Repos bleiben moeglich.
    vor_fremd = len(log())
    assert ht._kommentare_lesen("7", repo="wer/fremd") == ([], None)
    fremd_calls = log()[vor_fremd:]
    # #5423: nur der fremde Kommentar-Seitenaufruf (hoechstens 1 Haenger-Neuversuch).
    assert 1 <= len(fremd_calls) <= 2 and all(c["env_repo"] is None for c in fremd_calls)
    assert {c["args"][1] for c in fremd_calls} == {"repos/wer/fremd/issues/7/comments?per_page=100&page=1"}


def test_worker_start_kommentar_gebunden_lesen_ohne_geerbte_repo_variable(tmp_path, monkeypatch):
    import worker_start as ws
    calls = []
    def run(args, **kw):
        calls.append((args, kw))
        return subprocess.CompletedProcess(args, 0, "ok", "")
    monkeypatch.setattr(ws.subprocess, "run", run)
    monkeypatch.setenv("GH_REPO", wm.TICKET_REPO)
    aussen = ws.Aussen(tmp_path)
    assert aussen.ticket_kommentieren("4606", "Bericht") == "ok"
    assert calls[0][1].get("env", {}).get("GH_REPO") == wm.TICKET_REPO
    assert aussen.gh_lesen("api", "rate_limit") == "ok"
    assert calls[1][1]["env"] is not None
    assert "GH_REPO" not in calls[1][1]["env"]


def test_worker_wackler_gh_bin_ohne_geerbte_repo_variable(monkeypatch):
    import worker_wackler as ww
    calls = []
    def run(args, **kw):
        calls.append((args, kw))
        return subprocess.CompletedProcess(args, 0, "ok" if kw.get("text") else b"zip", "")
    monkeypatch.setattr(ww.subprocess, "run", run)
    # Sentinel statt Plattform-Abfrage: auch unter POSIX fehlende Weitergabe erkennen.
    monkeypatch.setattr(ww, "verborgen_kwargs", lambda: {"creationflags": 0x08000000})
    monkeypatch.setattr(ww.ts, "verborgen_kwargs", lambda: {"creationflags": 0x08000000})
    monkeypatch.setenv("GH_REPO", wm.TICKET_REPO)
    assert ww.gh_bin_standard("api", "repos/{owner}/{repo}/actions/runs") == b"zip"
    assert ww.gh_standard("api", "repos/{owner}/{repo}/actions/runs") == "ok"
    assert len(calls) == 2
    for _, kw in calls:
        assert kw.get("env") is not None
        assert "GH_REPO" not in kw["env"]
        assert kw["creationflags"] == 0x08000000
