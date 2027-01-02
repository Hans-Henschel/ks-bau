#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer scripts/zu_hans.py (#1348, #2916): lesender gh-Wrapper, Zaehl-Schalter, Wartet-Leser. Kein Netz."""
from __future__ import annotations

import json
import os
import sys

import pytest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_REPO_ROOT, "scripts"))

import wartet_marke  # noqa: E402
import zu_hans  # noqa: E402

MARKE = "wartet-auf-hans"


def _kommentar(b):
    return {"body": b, "createdAt": "2026-11-11T22:00:00Z"}


def _ticket(nr, labels=(), body="", comments=(), titel="T"):
    return {"number": nr, "title": titel, "body": body,
            "labels": [{"name": n} for n in labels],
            "comments": [_kommentar(b) for b in comments]}


@pytest.mark.parametrize("args", [("issue", "edit", "1"), ("issue", "comment", "1"), ("label", "create", "x")])
def test_gh_wrapper_lehnt_schreibende_aufrufe_ab(args):
    with pytest.raises(ValueError):
        zu_hans.gh(*args)


# ---- W-RG-3b (#1348): der Lese-Wrapper erlaubt zusaetzlich issue view, api graphql (nur Abfragen) und api GET ----

@pytest.fixture
def echtes_gh_attrappe(monkeypatch):
    gerufen = []
    monkeypatch.setattr(zu_hans.wartet_marke, "_gh_cli", lambda repo=None: (lambda *a: gerufen.append(a) or "ok"))
    return gerufen


@pytest.mark.parametrize("args", [
    ("issue", "list", "--state", "open"),
    ("issue", "view", "5", "--json", "comments"),
    ("api", "graphql", "-F", "owner={owner}", "-f", "query=query { viewer { login } }"),
    ("api", "repos/{owner}/{repo}/issues/5/events?per_page=100", "--paginate", "--slurp"),
    ("api", "repos/{owner}/{repo}/issues/5/comments?per_page=100", "--paginate", "--slurp"),
    ("api", "repos/{owner}/{repo}/issues/5/events", "-X", "GET"),
])
def test_wrapper_erlaubt_nur_lesende_aufrufe(echtes_gh_attrappe, args):
    assert zu_hans.gh(*args) == "ok"
    assert echtes_gh_attrappe == [args]


@pytest.mark.parametrize("args", [
    ("api", "graphql", "-f", "query=mutation { addLabelsToLabelable(input: {}) { clientMutationId } }"),
    ("api", "graphql", "-f", "query=  MUTATION { x }"),
    ("api", "graphql", "--input", "datei.json"),
    ("api", "graphql", "--input=datei.json"),
    ("api", "repos/{owner}/{repo}/issues/5/labels", "-X", "POST"),
    ("api", "repos/{owner}/{repo}/issues/5/labels", "--method", "DELETE"),
    ("api", "repos/{owner}/{repo}/issues/5/comments", "-f", "body=x"),
    ("api", "repos/{owner}/{repo}/issues/5/comments", "-F", "body=x"),
    ("api", "repos/{owner}/{repo}/issues/5/comments", "--input", "datei.json"),
    ("api", "-X", "GET"),
    ("issue", "edit", "1"), ("issue", "comment", "1"), ("issue", "create"), ("issue", "close", "1"),
    ("label", "create", "x"), ("pr", "merge", "1"), ("repo", "delete", "x"),
])
def test_wrapper_lehnt_schreibende_aufrufe_ab_bevor_gh_laeuft(echtes_gh_attrappe, args):
    with pytest.raises(ValueError):
        zu_hans.gh(*args)
    assert echtes_gh_attrappe == []                      # gh lief nie


# ---- RB-E7 (#2916): eine Wiederholung bei HTTP 502/503/504 ----

def _gh_folge(monkeypatch, antworten):
    """`_gh_cli`-Attrappe, die die Antworten der Reihe nach liefert (Exception = werfen); Pause ohne Warten."""
    gerufen, pausen = [], []

    def lies(*args):
        gerufen.append(args)
        antwort = antworten[len(gerufen) - 1]
        if isinstance(antwort, BaseException):
            raise antwort
        return antwort

    monkeypatch.setattr(zu_hans.wartet_marke, "_gh_cli", lambda repo=None: lies)
    monkeypatch.setattr(zu_hans.time, "sleep", pausen.append)
    return gerufen, pausen


def _http_fehler(code):
    return SystemExit("ABBRUCH: `gh api graphql` fehlgeschlagen: gh: HTTP %d" % code)


LEERE_SEITE = json.dumps({"data": {"repository": {"issues": {
    "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}}}})


@pytest.mark.parametrize("code", [502, 503, 504])
def test_rb_e7_gateway_fehler_einmal_wiederholt_zaehlung_gelingt(monkeypatch, code):
    gerufen, pausen = _gh_folge(monkeypatch, [_http_fehler(code), LEERE_SEITE])
    assert zu_hans.lies_verlauf("2026-11-06T00:00:00Z") == []
    assert len(gerufen) == 2 and gerufen[0] == gerufen[1]
    assert pausen == [zu_hans.WIEDERHOL_PAUSE_S]


def test_3202_abgeschnittenes_json_einmal_wiederholt(monkeypatch, capsys):
    fehler = SystemExit("ABBRUCH: `gh api graphql` fehlgeschlagen: unexpected end of JSON input")
    gerufen, pausen = _gh_folge(monkeypatch, [fehler, LEERE_SEITE])
    assert zu_hans.lies_verlauf("2026-11-06T00:00:00Z") == []
    assert len(gerufen) == 2 and gerufen[0] == gerufen[1]
    assert pausen == [zu_hans.WIEDERHOL_PAUSE_S]
    assert capsys.readouterr().err.count("[FALLBACK_GH_RETRY]") == 1


def test_3202_zweimal_abgeschnittenes_json_endet_laut(monkeypatch, capsys):
    fehler = SystemExit("unexpected end of JSON input")
    gerufen, pausen = _gh_folge(monkeypatch, [fehler, fehler])
    assert zu_hans.main(["--zaehlen"]) == 2
    capture = capsys.readouterr()
    assert "NICHT MESSBAR: gh-Lesefehler" in capture.err and "N=" not in capture.out
    assert len(gerufen) == 2 and pausen == [zu_hans.WIEDERHOL_PAUSE_S]


def test_rb_e7_zweimal_504_ist_nicht_messbar_exit_2(monkeypatch, capsys):
    gerufen, pausen = _gh_folge(monkeypatch, [_http_fehler(504), _http_fehler(504)])
    assert zu_hans.main(["--zaehlen"]) == 2
    out = capsys.readouterr()
    assert "NICHT MESSBAR: gh-Lesefehler" in out.err and "N=" not in out.out
    assert len(gerufen) == 2 and len(pausen) == 1


@pytest.mark.parametrize("fehler", [
    _http_fehler(404),
    SystemExit("ABBRUCH: `gh api graphql` ohne Antwort nach 60 s (Netz?)."),
])
def test_rb_e7_andere_fehler_werden_nicht_wiederholt(monkeypatch, fehler):
    gerufen, pausen = _gh_folge(monkeypatch, [fehler])
    with pytest.raises(SystemExit):
        zu_hans.gh("api", "graphql", "-f", "query=query { viewer { login } }")
    assert len(gerufen) == 1 and pausen == []


def test_zaehlen_schalter_gehoeren_zusammen():
    with pytest.raises(SystemExit) as exc:
        zu_hans.main(["--bericht", "x.md"])
    assert exc.value.code == 2


# ---- Wartet-Leser (`wartet_marke.wartet_zeile`), umgebaut aus den frueheren Kern-Zaehl-Tests (RB-E8, #2916) ----

def test_wartet_leser_nimmt_den_abschnitt_wenn_kein_kommentar_eine_zeile_traegt():
    abschnitt = ("## Wartet auf Hans\n"
                 "Ziel-Abnahme am Prüftermin, aber noch keine Zeile mit einer Frage.\n")
    t = _ticket(8, labels=[MARKE], body=abschnitt,
                comments=["Stand: nur Fuellung, keine Wartet-Zeile."])
    zustand, ort, _ = wartet_marke.wartet_zeile(t["body"], t["comments"])
    assert ort == wartet_marke.ORT_ABSCHNITT and zustand == wartet_marke.OFFEN


def test_wartet_leser_sieht_versteckte_html_zeile_im_ticket_text_nicht():
    """Sichtbar steht im Abschnitt nur `Nichts` - der Leser meldet "nichts"."""
    body = ("## Wartet auf Hans\n"
            "<!--\n"
            "Wartet auf Hans: Versteckte Frage?\n"
            "-->\n"
            "Nichts\n")
    zustand, _ort, inhalt = wartet_marke.wartet_zeile(body, [])
    assert zustand == wartet_marke.NICHTS
    assert inhalt == "Nichts"


def test_wartet_leser_liest_html_kommentar_im_ticket_kommentar_als_zeile():
    """Im Ticket-Kommentar entfernt der Leser keine HTML-Kommentare (`wartet_marke._kommentar_zeile`)."""
    t = _ticket(13, labels=[MARKE],
                comments=["<!--\nWartet auf Hans: Versteckte Frage?\n-->"])
    zustand, _ort, inhalt = wartet_marke.wartet_zeile(t["body"], t["comments"])
    assert zustand == wartet_marke.OFFEN and inhalt == "Versteckte Frage?"


# ---- SYS-REVIEWBOT-01 B1 (#4978): Schalter --stunden bis zur JSONL-Ausgabe (kein Netz) ----

def test_stunden_cli_ende_zu_ende(monkeypatch, capsys, tmp_path):
    t0, t1 = "2026-11-10T08:00:00Z", "2026-11-10T13:00:00Z"
    node = {"number": 4978, "state": "OPEN", "closedAt": None, "createdAt": t0, "updatedAt": t1, "body": "",
            "labels": {"nodes": []},
            "comments": {"totalCount": 2, "pageInfo": {"hasNextPage": False},
                         "nodes": [{"url": "https://github.com/x/y/issues/4978#issuecomment-1",
                                    "createdAt": t0, "body": "Wartet auf Hans: [zielkarte] Ziel-Karte so?",
                                    "author": {"login": "set"}},
                                   {"url": "https://github.com/x/y/issues/4978#issuecomment-2",
                                    "createdAt": t1, "body": "Wartet auf Hans: Nichts",
                                    "author": {"login": "set"}}]},
            "timelineItems": {"totalCount": 0, "pageInfo": {"hasNextPage": False}, "nodes": []}}
    antwort = json.dumps({"data": {"repository": {"issues": {
        "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [node]}}}})
    gerufen = []

    def fake_gh(*args):
        gerufen.append(args)
        return antwort

    monkeypatch.setattr(zu_hans.wartet_marke, "_gh_cli", lambda repo=None: fake_gh)
    monkeypatch.setattr(zu_hans, "lies_start_halte", lambda pfad=None: [])
    ziel = tmp_path / "B1_vorher.jsonl"
    code = zu_hans.main(["--stunden", "--seit", "2026-11-05T16:19:13Z", "--bericht", str(ziel)])
    out = capsys.readouterr()
    assert code == 0
    zeilen = [json.loads(z) for z in out.out.splitlines() if z.strip()]
    assert zeilen == [{"woche": "2026-W46", "grund": "zielkarte", "stunden": 5.0, "faelle": 1, "offen": 0}]
    assert json.loads(ziel.read_text(encoding="utf-8").strip()) == zeilen[0]
    assert len(gerufen) == 1 and "mutation" not in " ".join(gerufen[0]).lower()
