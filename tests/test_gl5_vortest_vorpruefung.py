import re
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

    def labels_merken(repo, nummer, **kw):
        # SYS-FIXDIENST-01 E1 (Audit Runde 1): _vortest_vorpruefung reicht den
        # wartenden gh-Aufrufer als kw `gh` durch (kein Modul-Tausch); geprueft
        # werden weiter unveraendert die Label-Argumente (`add`/`entfernen`).
        kw.pop("gh", None)
        labels.append(kw)
        return ""
    monkeypatch.setattr(wm, "labels_setzen", labels_merken)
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
    monkeypatch.setattr(wm, "_gh_bedingt", lambda *a, **k: ({"workflow_runs": [{"id": 42, "status": "completed", "conclusion": "skipped"}]}, True, ""))
    result = wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0, schlafen=waits.append)
    assert erwartet in result
    assert len(waits) == wartezahl
    assert labels == [{"entfernen": ["ks-notweg"]}]
    assert sum(x[:2] == ["run", "rerun"] for x in calls) == (1 if "skipped" in zustaende else 0)


def test_fehlt_ohne_lauf(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    monkeypatch.setattr(wm, "_vortest_zustand", lambda *a: ("fehlt", ""))
    monkeypatch.setattr(wm, "_gh_bedingt", lambda *a, **k: ({"workflow_runs": []}, True, ""))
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
    def laufliste(*a, **k):
        return {"workflow_runs": [{"id": r["databaseId"], "status": r["status"],
                                   "conclusion": r["conclusion"]} for r in next(runs)]}, True, ""
    monkeypatch.setattr(wm, "_gh_bedingt", laufliste)
    assert wm._vortest_vorpruefung(str(repo), "1", "kopf", takt=0, schlafen=waits.append) == ""
    assert len(waits) == len(laeufe)
    assert not any(call[:2] == ["run", "rerun"] for call in calls)


def test_warteschlange_rot_reiht_aus(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    # SYS-FIXDIENST-01 E1 (#4768): Der Aufrufer prueft den Kern-Schalter des Hauptordners vor pr_landen;
    # dieser Test nutzt einen Schein-Hauptordner ("main", kein Repository) und ersetzt nur diese Eingangs-
    # Pruefung. Keine Assertion geaendert; die Pruefung selbst deckt tests/test_welle_merge_kern_schalter.py.
    monkeypatch.setattr(wm, "_haupt_kern_schalter", lambda *a: "")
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
    # SYS-FIXDIENST-01 E1 (#4768): Der Aufrufer prueft den Kern-Schalter des Hauptordners vor pr_landen;
    # dieser Test nutzt einen Schein-Hauptordner ("main", kein Repository) und ersetzt nur diese Eingangs-
    # Pruefung. Keine Assertion geaendert; die Pruefung selbst deckt tests/test_welle_merge_kern_schalter.py.
    monkeypatch.setattr(wm, "_haupt_kern_schalter", lambda *a: "")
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
    # SYS-FIXDIENST-01 E1 (#4768): Der Aufrufer prueft den Kern-Schalter des Hauptordners vor pr_landen;
    # dieser Test nutzt einen Schein-Hauptordner ("main", kein Repository) und ersetzt nur diese Eingangs-
    # Pruefung. Keine Assertion geaendert; die Pruefung selbst deckt tests/test_welle_merge_kern_schalter.py.
    monkeypatch.setattr(wm, "_haupt_kern_schalter", lambda *a: "")
    monkeypatch.setattr(wm, "_current_branch", lambda *a: "main")
    monkeypatch.setattr(wm, "_zweig_schloss", lambda *a: nullcontext())
    monkeypatch.setattr(wm, "_oid", lambda *a: "origin")
    def git(args, **kwargs):
        return antwort(rc=1 if "--is-ancestor" in args and "kopf" in args else 0)
    monkeypatch.setattr(wm, "_git", git)
    monkeypatch.setattr(wm, "_gh_pr_lesen", lambda *a: {"number": 1, "state": "OPEN"})
    monkeypatch.setattr(wm, "_vortest_vorpruefung", lambda *a: "")
    monkeypatch.setattr(wm, "_pr_einreihen", lambda *a: "Einreihen fehlgeschlagen")
    monkeypatch.setattr(wm, "_queue_pflicht_checks", lambda *a: ["ks-vortest"] if pflicht else [])
    monkeypatch.setattr(wm, "_gh", lambda args, cwd: calls.append(args) or antwort())
    result = ts._pr_landen_mit_vortest(wm, "repo", "main", "branch", "kopf", titel="Titel")
    assert result.status == "BLOCKED"
    assert result.merge_gestartet
    assert calls == ([["pr", "comment", "1", "--body", "@mergifyio dequeue"]] if pflicht else [])


# --- SYS-FIXDIENST-01 E1: GitHub-Abruflimit abwarten (Erkennung nur am rohen gh-Fehler) ---

ECHT_LABELS_SETZEN = wm.labels_setzen
LIMIT_REST = "gh: API rate limit exceeded for user ID 1 (HTTP 403)"
LIMIT_GRAPHQL = "GraphQL: API rate limit already exceeded for user ID 1 (HTTP 403)"
CHECK_OK = '{"check_runs": [{"id": 1, "name": "ks-vortest", "status": "completed", "conclusion": "success"}]}'


class Abbruch(Exception):
    pass


def gh_stub(monkeypatch, regeln, calls):
    """Echtes `_vortest_zustand`/`labels_setzen`/`_vortest_schalter` laufen; nur `_gh` ist gestubbt.
    regeln: Funktion (args, nr) -> antwort(); nr = Zaehler dieses Befehlstyps."""
    monkeypatch.setattr(wm, "labels_setzen", ECHT_LABELS_SETZEN)
    zaehler = {}

    def gh(args, cwd):
        calls.append(list(args))
        schluessel = args[-1] if args[0] == "api" else " ".join(args[:2])
        zaehler[schluessel] = zaehler.get(schluessel, 0) + 1
        out = regeln(args, zaehler[schluessel])
        if "-i" in args and out.returncode == 0:
            out.stdout = 'HTTP/2.0 200 OK\r\nEtag: "e1"\r\n\r\n' + out.stdout
        return out
    monkeypatch.setattr(wm, "_gh", gh)


def standard(args, nr):
    if args[:2] == ["variable", "get"]:
        return antwort("an")
    if args[0] == "api":
        return antwort(CHECK_OK)
    return antwort()


def test_limit_zweimal_dann_erfolg(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung

    def regeln(args, nr):
        if args[0] == "api" and nr <= 2:
            return antwort(stderr=LIMIT_REST, rc=1)
        return standard(args, nr)
    gh_stub(monkeypatch, regeln, calls)
    assert wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0, schlafen=waits.append,
                                   uhr=lambda: 0.0) == ""
    assert waits == [60, 60]


def test_limit_ohne_ende_lebenszeichen_je_takt(umgebung, monkeypatch, capsys):
    repo, calls, waits, labels = umgebung
    gh_stub(monkeypatch, lambda args, nr: antwort(stderr=LIMIT_REST, rc=1)
            if args[0] == "api" else standard(args, nr), calls)
    zeit = iter(range(0, 100000, 60))

    def schlafen(sek):
        waits.append(sek)
        if len(waits) == 4:
            raise Abbruch
    with pytest.raises(Abbruch):
        wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0, schlafen=schlafen,
                                uhr=lambda: float(next(zeit)))
    zeilen = [z for z in capsys.readouterr().out.splitlines() if "GitHub-Abruflimit" in z]
    assert len(zeilen) == 4 and waits == [60] * 4
    dauern = [int(re.search(r"seit (\d+) s", z).group(1)) for z in zeilen]
    assert dauern == sorted(dauern) and dauern[-1] > dauern[0]
    assert all("Takt 60 s" in z and "rate limit exceeded" in z for z in zeilen)


def test_limit_graphql_wortlaut_in_labels_setzen(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    for text in (LIMIT_REST, LIMIT_GRAPHQL, "API RATE LIMIT EXCEEDED",
                 "You have exceeded a secondary rate limit"):
        assert wm._limit_erkannt(text)
    assert not wm._limit_erkannt("network error")

    def regeln(args, nr):
        if args[:2] == ["pr", "edit"] and nr == 1:
            return antwort(stderr=LIMIT_GRAPHQL, rc=1)
        return standard(args, nr)
    gh_stub(monkeypatch, regeln, calls)
    assert wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0, schlafen=waits.append,
                                   uhr=lambda: 0.0) == ""
    assert waits == [60]


def test_nicht_limit_fehler_sofort_blockiert(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    n = []
    monkeypatch.setattr(wm, "_vortest_zustand",
                        lambda *a: n.append(1) or ("", "gh api x gescheitert: network error"))
    assert "network error" in wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0, schlafen=waits.append)
    assert len(n) == 1 and waits == []


def test_laufliste_echte_rest_url_ein_abruf_je_takt(umgebung, monkeypatch):
    """N5: Stub versteckt REST hinter run list; keine echte Actions-API."""
    repo, calls, waits, _labels = umgebung
    gesehen = []

    def regeln(args, nr):
        gesehen.append(list(args))
        if args[0] == "api" and "/runs?" in args[-1]:
            return antwort('{"workflow_runs": [{"id": 7, "status": "queued", "conclusion": null}]}')
        if args[0] == "api":
            return antwort('{"check_runs": []}') if nr <= 2 else antwort(CHECK_OK)
        return standard(args, nr)

    gh_stub(monkeypatch, regeln, calls)
    assert wm._vortest_vorpruefung(str(repo), "1", "abc", takt=15,
                                   schlafen=waits.append, uhr=lambda: sum(waits)) == ""
    url = ("repos/{owner}/{repo}/actions/workflows/ks-vortest.yml/runs"
           "?head_sha=abc&per_page=1&exclude_pull_requests=true")
    for spur in (calls, gesehen):
        runs = [a for a in spur if a[-1] == url]
        assert len(runs) == 2
        assert all(a[:2] == ["api", "-i"] for a in runs)
        assert not any(a[:2] == ["run", "list"] for a in spur)
        assert not any(a[-1].endswith("actions/workflows/ks-vortest.yml") for a in spur)
    assert waits == [15, 15]


def _ist_laufliste(args):
    return args[0] == "api" and "/actions/workflows/ks-vortest.yml/runs?" in args[-1]


def test_limit_bei_run_list_wartet(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung

    def regeln(args, nr):
        if _ist_laufliste(args):
            if nr == 1:
                return antwort(stderr=LIMIT_REST, rc=1)
            return antwort('{"workflow_runs": [{"id": 7, "status": "in_progress", "conclusion": null}]}')
        if args[0] == "api":
            return antwort('{"check_runs": []}') if nr == 1 else antwort(CHECK_OK)
        return standard(args, nr)
    gh_stub(monkeypatch, regeln, calls)
    assert wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0, schlafen=waits.append,
                                   uhr=lambda: 0.0) == ""
    assert 60 in waits and sum(_ist_laufliste(c) for c in calls) == 2


def test_schalter_wert_limit_wortlaut_blockiert(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    gh_stub(monkeypatch, lambda args, nr: antwort("rate limit exceeded")
            if args[:2] == ["variable", "get"] else standard(args, nr), calls)
    assert "ungueltigen Wert" in wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0, schlafen=waits.append)
    assert waits == []


def test_limit_warten_nur_in_vorpruefung(umgebung, monkeypatch):
    repo, calls, waits, labels = umgebung
    gh_stub(monkeypatch, lambda args, nr: antwort(stderr=LIMIT_REST, rc=1)
            if args[0] == "api" else standard(args, nr), calls)
    vorher = wm._gh
    roh, innen, zeit = [], [], [0.0]

    def uhr():
        zeit[0] += 60.0
        return zeit[0]

    def schlafen_b(sek):
        innen.append(sek)
        raise Abbruch

    def schlafen_a(sek):
        waits.append(sek)
        # (1) waehrend der Vorpruefung kein Modul-Tausch
        assert wm._gh is vorher
        # (3) ein fremder Pfad ruft wm._gh direkt: rohes Ergebnis, kein Warten
        ergebnis = wm._gh(["api", "repos/x/commits/abc/check-runs"], "x")
        roh.append(ergebnis)
        assert ergebnis.returncode == 1 and LIMIT_REST in ergebnis.stderr
        assert waits == [sek]
        # (2) ueberlappende zweite Vorpruefung B waehrend A wartet
        with pytest.raises(Abbruch):
            wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0,
                                    schlafen=schlafen_b, uhr=uhr)
        assert wm._gh is vorher
        raise Abbruch

    with pytest.raises(Abbruch):
        wm._vortest_vorpruefung(str(repo), "1", "abc", takt=0,
                                schlafen=schlafen_a, uhr=uhr)
    assert roh and roh[0].returncode == 1 and LIMIT_REST in roh[0].stderr
    assert waits == [60] and innen == [60]
    # (1) nach der Vorpruefung dasselbe Objekt
    assert wm._gh is vorher
