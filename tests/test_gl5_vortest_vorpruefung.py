from contextlib import nullcontext
from types import SimpleNamespace

import pytest

import ticket_sitzung as ts
from scripts import welle_merge as wm


def antwort(stdout="", stderr="", rc=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=rc)


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    (tmp_path / ".mergify.yml").write_text(
        "queue_rules:\n  - name: default\n    queue_conditions:\n      - check-success = ks-vortest\n",
        encoding="utf-8")
    calls, waits, labels = [], [], []
    def gh(args, cwd):
        calls.append(args)
        return antwort("an" if args[:2] == ["variable", "get"] else "")
    monkeypatch.setattr(wm, "_gh", gh)
    monkeypatch.setattr(wm, "labels_setzen", lambda repo, nummer, **kw: labels.append(kw) or "")
    return tmp_path, calls, waits, labels


def test_fremd_repo(tmp_path, monkeypatch):
    monkeypatch.setattr(wm, "_gh", lambda *a: pytest.fail("unerwarteter gh-Aufruf"))
    assert wm._vortest_vorpruefung(str(tmp_path), "1", "abc") == ""
    (tmp_path / ".mergify.yml").write_text("merge_conditions:\n  - check-success = ks-vortest\n", encoding="utf-8")
    assert wm._vortest_vorpruefung(str(tmp_path), "1", "abc") == ""


def test_aus(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    monkeypatch.setattr(wm, "_gh", lambda *a: antwort("aus"))
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: pytest.fail("ausgewertet"))
    assert wm._vortest_vorpruefung(str(repo), "1", "abc") == ""
    assert labels == [{"add": ["ks-notweg"]}]


@pytest.mark.parametrize("zustaende, erwartet, wartezahl", [
    (["success"], "", 0), (["failure"], "ks-vortest rot", 0),
    (["laufend", "success"], "", 1),
    (["skipped", "success"], "", 1),
    (["skipped", "skipped", "skipped"], "neuen Commit pushen", 2),
])
def test_zustaende(umgebung, monkeypatch, zustaende, erwartet, wartezahl):
    repo, calls, waits, labels = umgebung
    folge = iter(zustaende)
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: (next(folge), ""))
    monkeypatch.setattr(wm, "_gh_json", lambda *a: ([{"databaseId": 42, "status": "completed", "conclusion": "skipped"}], ""))
    result = wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0, schlafen=waits.append)
    assert erwartet in result
    assert len(waits) == wartezahl
    assert labels == [{"entfernen": ["ks-notweg"]}]
    assert sum(x[:2] == ["run", "rerun"] for x in calls) == (1 if "skipped" in zustaende else 0)


def test_fehlt_ohne_lauf(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: ("fehlt", ""))
    monkeypatch.setattr(wm, "_gh_json", lambda *a: ([], ""))
    assert "neuen Commit pushen" in wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0, schlafen=waits.append)
    assert len(waits) == 1


@pytest.mark.parametrize("laeufe", [
    [[{"databaseId": 42, "status": "in_progress", "conclusion": None}]],
    [[], [{"databaseId": 42, "status": "in_progress", "conclusion": None}]],
])
def test_fehlender_check_auf_lauf_warten(umgebung, monkeypatch, laeufe):
    repo, calls, waits, labels = umgebung
    checks = iter(["fehlt"] * len(laeufe) + ["success"])
    runs = iter(laeufe)
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: (next(checks), ""))
    monkeypatch.setattr(wm, "_gh_json", lambda *a: (next(runs), ""))
    assert wm._vortest_vorpruefung(str(repo), "1", "kopf", takt=0, schlafen=waits.append) == ""
    assert len(waits) == len(laeufe)
    assert not any(call[:2] == ["run", "rerun"] for call in calls)


def test_warteschlange_rot_reiht_aus(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    monkeypatch.setattr(wm, "_current_branch", lambda *a: "main")
    monkeypatch.setattr(wm, "_zweig_schloss", lambda *a: nullcontext())
    monkeypatch.setattr(wm, "_oid", lambda *a: "origin")
    monkeypatch.setattr(wm, "_git", lambda args, **kw: antwort(rc=1 if "--is-ancestor" in args and "kopf" in args else 0))
    monkeypatch.setattr(wm, "_gh_pr_lesen", lambda *a: {"number": 1, "state": "OPEN"})
    monkeypatch.setattr(wm, "_vortest_vorpruefung", lambda *a: "")
    monkeypatch.setattr(wm, "_pr_einreihen", lambda *a: "")
    monkeypatch.setattr(wm, "_gh_json", lambda *a: ({"state": "OPEN", "headRefOid": "kopf", "labels": [], "comments": []}, ""))
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: ("failure", ""))
    result = ts._pr_landen_mit_vortest(wm, str(repo), "main", "branch", "kopf", titel="Titel")
    assert result.status == "BLOCKED"
    assert "ks-vortest rot nach dem Einreihen am Kopf kopf" in result.message
    assert ["pr", "comment", "1", "--body", "@mergifyio dequeue"] in calls


def test_warteschlange_notweg_liest_keinen_vortest(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    prs = iter([{"state": "OPEN", "headRefOid": "kopf", "labels": [{"name": "ks-notweg"}], "comments": [], "mergeable": "CONFLICTING"}])
    monkeypatch.setattr(wm, "_gh_json", lambda *a: (next(prs), ""))
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: pytest.fail("Vortest gelesen"))
    ende, grund = wm._warteschlange_abwarten(str(repo), "1", "kopf", takt=0, schlafen=waits.append)
    assert ende == "raus"
    assert "Konflikt" in grund


def test_schalter_fehler(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    monkeypatch.setattr(wm, "_gh", lambda *a: antwort(stderr="network error", rc=1))
    assert "network error" in wm._vortest_vorpruefung(str(repo), "1", "abc")


def test_schalter_nicht_vorhanden(monkeypatch):
    monkeypatch.setattr(wm, "_gh", lambda *a: antwort(stderr="variable KS_VORTEST was not found", rc=1))
    assert wm._vortest_schalter("repo") == ("aus", "")


def test_label_fehler_blockiert(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    monkeypatch.setattr(wm, "labels_setzen", lambda *a, **kw: "repository not found")
    assert "repository not found" in wm._vortest_vorpruefung(str(repo), "1", "abc")


def test_check_runs_juengster(monkeypatch):
    laeufe = [{"id": 1, "name": "ks-vortest", "started_at": "2026-01-01", "status": "completed", "conclusion": "failure"},
              {"id": 2, "name": "ks-vortest", "started_at": "2026-01-02", "status": "completed", "conclusion": "success"}]
    monkeypatch.setattr(wm, "_gh_json", lambda *a: ({"check_runs": laeufe}, ""))
    assert wm._vortest_zustand("repo", "abc") == ("success", "")


def test_landen_vorpruefung_blockiert(monkeypatch):
    calls = []
    monkeypatch.setattr(wm, "_current_branch", lambda *a: "main")
    monkeypatch.setattr(wm, "_zweig_schloss", lambda *a: nullcontext())
    monkeypatch.setattr(wm, "_oid", lambda *a: "origin")
    def git(args, **kwargs):
        if "--is-ancestor" in args and "kopf" in args:
            return antwort(rc=1)
        return antwort()
    monkeypatch.setattr(wm, "_git", git)
    monkeypatch.setattr(wm, "_gh_pr_lesen", lambda *a: {"number": 1, "state": "OPEN"})
    monkeypatch.setattr(wm, "_vortest_vorpruefung", lambda *a: "rot")
    monkeypatch.setattr(wm, "_gh", lambda args, cwd: calls.append(args) or antwort())
    result = ts._pr_landen_mit_vortest(wm, "repo", "main", "branch", "kopf", titel="Titel")
    assert result.status == "BLOCKED"
    assert "rot" in result.message
    assert not any(wm.MERGIFY_EINREIHEN in call for call in calls)


@pytest.mark.parametrize("pflicht", [True, False])
def test_landen_einreihen_fehler_ausreihen(monkeypatch, pflicht):
    calls = []
    monkeypatch.setattr(wm, "_current_branch", lambda *a: "main")
    monkeypatch.setattr(wm, "_zweig_schloss", lambda *a: nullcontext())
    monkeypatch.setattr(wm, "_oid", lambda *a: "origin")
    def git(args, **kwargs):
        return antwort(rc=1 if "--is-ancestor" in args and "kopf" in args else 0)
    monkeypatch.setattr(wm, "_git", git)
    monkeypatch.setattr(wm, "_gh_pr_lesen", lambda *a: {"number": 1, "state": "OPEN"})
    monkeypatch.setattr(wm, "_vortest_vorpruefung", lambda *a: "")
    monkeypatch.setattr(wm, "_pr_einreihen", lambda *a: "Einreihen fehlgeschlagen")
    monkeypatch.setattr(wm, "_vortest_pflicht", lambda *a: pflicht)
    monkeypatch.setattr(wm, "_gh", lambda args, cwd: calls.append(args) or antwort())
    result = ts._pr_landen_mit_vortest(wm, "repo", "main", "branch", "kopf", titel="Titel")
    assert result.status == "BLOCKED"
    assert result.merge_gestartet
    assert calls == ([["pr", "comment", "1", "--body", "@mergifyio dequeue"]] if pflicht else [])
