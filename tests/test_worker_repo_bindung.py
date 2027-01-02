"""E1: die Routinen nennen das Ticket-Repo ausdruecklich, nie ueber den Arbeitsordner. gh ist eine Naht, kein Netz."""
import datetime
import json
import os
import sys

import pytest

import chef_lage as cl
import cockpit_quellen as cq
import ticket_sitzung as ts
import worker_ablage as ablage
import worker_ideen
import worker_pr_tag
import worker_runner
import worker_schlange
import worker_systemzustand
import worker_wackler

REPO = "Hans-Henschel/kalter-stern"


# Naechster: test_worker_pr_tag (prueft nur den Unterbefehl `pr list`, nicht das Ziel-Repo).
# Rueckverfolgung: Plan Abschnitt a Skripte-Tabelle | `gh` mit Ordner der Kopie, traefe das Repo `ks-bau`
def test_gh_aufrufe_der_routinen_nennen_das_ticket_repo(monkeypatch):
    rufe = []

    def gh(*args, **kw):
        rufe.append(args)
        return "[]"

    monkeypatch.setattr(ts, "_gh", gh)
    worker_pr_tag.holen(datetime.date(2026, 12, 1))
    assert rufe[-1][rufe[-1].index("--repo") + 1] == REPO

    worker_wackler._Lauf(gh, gh).api("compare/a...b")
    lauf = object.__new__(worker_schlange.Lauf)
    lauf.gh_aufrufe, lauf._gh = 0, gh
    lauf.gh_text("pulls/1")
    worker_runner.Leser(lambda *a: rufe.append(a) or json.dumps({"total_count": 0, "x": []}), None).seite(
        worker_runner.REPO + "actions/runs", "x", 1)
    worker_ideen._marker_index(gh)

    def commit_unbekannt(*args, **kw):
        rufe.append(args)
        raise SystemExit("Attrappe")

    monkeypatch.setattr(ts, "_gh", commit_unbekannt)
    try:
        ablage.fall_fix("tests/t.py::t", "abc123")
    except ablage.WorkerFehler:
        pass

    class Aussen:
        def windows_dienste(self):
            return {}

        def gh(self, *args):
            rufe.append(args)
            return json.dumps({"total_count": 0, "runners": []})

    class Ergebnis:
        def __getattr__(self, name):
            return lambda *a, **kw: None

    worker_systemzustand.pruefe_runner(Aussen(), Ergebnis())
    pfade = [a[1] for a in rufe if a[0] == "api"]
    assert len(pfade) == 7, pfade
    erlaubt = ("repos/%s/" % REPO, "orgs/%s/" % REPO.split("/")[0])
    assert all(p.startswith(erlaubt) for p in pfade), pfade


# Naechster: test_cockpit_quellen.py (mutation_trend); dort sind Pfad-Teile geprueft, nicht das Ziel-Repo.
# Rueckverfolgung: Plan Abschnitt a Skripte-Tabelle | `gh` mit Ordner der Kopie, traefe das Repo `ks-bau`
def test_mutations_artefakt_kommt_aus_dem_ticket_repo(monkeypatch):
    rufe = []

    def aufruf(args, **kw):
        rufe.append(args)
        if "api" in args:
            return json.dumps({"total_count": 1, "artifacts": [
                {"name": cq.MUTATION_ARTEFAKT, "expired": False, "created_at": "2026-12-01T00:00:00Z",
                 "workflow_run": {"id": 7}}]})
        return ""        # Download liefert nichts: der Sammler endet danach mit OSError

    monkeypatch.setattr(cq, "aufruf", aufruf)
    for lauf_id in (None, 7):
        rufe.clear()
        with pytest.raises(OSError, match="verlauf.jsonl"):
            cq.mutation_trend(lauf_id=lauf_id)
        liste, laden = rufe
        assert liste[liste.index("api") + 1].startswith("repos/%s/" % REPO), liste
        assert laden[laden.index("--repo") + 1] == REPO, laden


# Naechster: test_worker_zwei_orte.py::test_chef_tor_zieht_beide_orte_nach (Nachziehen, nicht Lesen).
# Rueckverfolgung: Plan Abschnitt a Skripte-Tabelle | `gh` mit Ordner der Kopie, traefe das Repo `ks-bau`
def test_chef_tor_leser_nennen_das_ticket_repo(monkeypatch):
    befehle = cl.quellen_befehle()
    for name in ("haengt", "lastwaechter"):
        assert befehle[name][befehle[name].index("--repo") + 1] == REPO, befehle[name]
    monkeypatch.setitem(os.environ, "GH_REPO", "fremd/repo")
    kind = [sys.executable, "-c", "import json, os; print(json.dumps(os.environ.get('GH_REPO')))"]
    assert cl.quellen_laufen({"x": kind}, frist_s=60) == {"x": REPO}   # 60 s: grosszuegig, ein Haenger endet rot
