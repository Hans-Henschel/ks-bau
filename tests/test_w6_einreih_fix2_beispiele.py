"""Abnahmebeispiele 22–23 für W-SCHLANK-W6-EINREIH-FIX-2.

Die Takt-Grenze beträgt 3 Schlafaufrufe: im Ist-Code fehlt die Abbruch-Erkennung,
und ohne diese Grenze würden die Beispiel-Läufe endlos warten.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import welle_merge  # noqa: E402


ABBRUCH = "The queue request has been cancelled: new commits were pushed"
EINREIH_ZEIT = "2026-10-30T10:00:00Z"
ABBRUCH_ZEIT = "2026-10-30T10:00:01Z"


def _lauf():
    return {
        "id": 1,
        "name": "Mergify Merge Queue",
        "status": "in_progress",
        "conclusion": None,
        "output": {"title": "In merge queue", "summary": ""},
        "started_at": ABBRUCH_ZEIT,
        "completed_at": None,
    }


def _schlange(monkeypatch, *, zweiter_abbruch=False):
    abbrueche = [ABBRUCH_ZEIT]
    if zweiter_abbruch:
        abbrueche.append("2026-10-30T10:00:03Z")
    queue_comments = [
        {"body": welle_merge.MERGIFY_EINREIHEN, "createdAt": EINREIH_ZEIT,
         "author": {"login": "hans"}},
    ]
    queue_comments.extend(
        {"body": f"🛑 {ABBRUCH}", "createdAt": zeit,
         "author": {"login": "mergify[bot]"}}
        for zeit in abbrueche
    )
    aufrufe = []

    def gh(args, cwd):
        aufrufe.append(args)
        if args[:2] == ["pr", "view"]:
            neu_eingereiht = any(
                kommentar.get("author", {}).get("login") == "ticket-9001"
                and "@mergifyio queue" in kommentar.get("body", "")
                for kommentar in queue_comments
            )
            daten = {"state": "MERGED" if neu_eingereiht and not zweiter_abbruch else "OPEN",
                     "mergeable": "MERGEABLE",
                     "headRefOid": "eigener-stand", "labels": [],
                     "comments": queue_comments}
            return subprocess.CompletedProcess(args, 0, json.dumps(daten), "")
        if args[:1] == ["api"] and "/check-runs" in args[-1]:
            return subprocess.CompletedProcess(
                args, 0, ('HTTP/2.0 200 OK\r\nEtag: "e1"\r\n\r\n' if "-i" in args else "")
                + json.dumps({"total_count": 1, "check_runs": [_lauf()]}), "")
        if args[:2] == ["pr", "comment"]:
            queue_comments.append({"body": welle_merge.MERGIFY_EINREIHEN,
                                   "createdAt": "2026-10-30T10:00:02Z",
                                   "author": {"login": "ticket-9001"}})
            return subprocess.CompletedProcess(args, 0, "", "")
        raise AssertionError(f"unerwarteter gh-Aufruf {args}")

    monkeypatch.setattr(welle_merge, "_gh", gh)
    schlaefe = []

    def schlafen(sekunden):
        schlaefe.append(sekunden)
        # Drei Takte erlauben Abbruch-Kommentar, Neu-Einreihen und Folgetakt;
        # weitere Takte belegen das heute endlose Warten.
        assert len(schlaefe) <= 3, "Schleife endet nicht: Abbruch bleibt unerkannt"

    ende = welle_merge._warteschlange_abwarten(
        "repo", "42", "eigener-stand", takt=0, schlafen=schlafen, uhr=lambda: 0.0)
    return ende, aufrufe


def test_beispiel_22_einmal_neu_einreihen_und_weiterwarten(monkeypatch, capsys):
    """„Gegeben ein Set lädt neue Commits auf seinen schon offenen PR hoch und reiht ihn ein, wenn Mergify antwortet „The queue request has been cancelled: new commits were pushed“ und der PR-Kopf der eigene hochgeladene Stand ist, dann reiht das Landewerkzeug den PR genau einmal neu ein, meldet das in einer Zeile und wartet weiter, bis Mergify zusammenführt oder herausnimmt.“"""
    ende, aufrufe = _schlange(monkeypatch)
    queue = [a for a in aufrufe if a[:2] == ["pr", "comment"]
             and "@mergifyio queue" in a]
    assert len(queue) == 1
    assert ende[0] == "merged"
    assert "einmal neu ein" in capsys.readouterr().out


def test_beispiel_23_zweiter_abbruch_blockiert_ohne_drittes_einreihen(monkeypatch):
    """„Gegeben das Landewerkzeug hat nach einem Abbruch schon einmal neu eingereiht, wenn Mergify die Einreihung erneut verwirft, dann endet die Landung `BLOCKED` mit dem Grund „Mergify verwirft die Einreihung erneut … main unberuehrt“, der PR bleibt offen, und es wird nicht ein drittes Mal eingereiht.“"""
    ende, aufrufe = _schlange(monkeypatch, zweiter_abbruch=True)
    queue = [a for a in aufrufe if a[:2] == ["pr", "comment"]
             and "@mergifyio queue" in a]
    assert len(queue) == 1
    assert ende[0] == "raus"
    assert "Mergify verwirft die Einreihung erneut" in ende[1]
    assert "PR #42 bleibt offen" in ende[1] and "main unberuehrt" in ende[1]
