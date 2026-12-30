"""Lauf-1-Regressionen (#3382), nur in-process, keine Kindprozesse.

Quelle der anonymisierten Fixtures: LAUF_1_goal_A.md und messung/transkript.jsonl
(Zeilen 9, 11, 289; tool_use) / stream.jsonl (result 115, 146).
Monitor ist bewusst OHNE command: Negativprobe des irrelevanten Aufrufs;
im Original hatte Monitor command. Nur IDs und Auftragstexte sind ersetzt.
Naechstliegend: test_vergleichslauf_beispiele.py, Beispiele 9, 12, 14.
Neu: irrelevante Tools, System-Usertexte, kumulative modelUsage-Nebenmodelle.
Abhaengigkeiten: beide vergleichslauf-Messmodule; weitere Schreibstellen: leer.
"""
import json
from pathlib import Path

from scripts import vergleichslauf_messung as messung
from scripts import vergleichslauf_p0_pruefer as p0

FIX = Path(__file__).parent / "fixtures" / "vergleichslauf" / "lauf1"


def _jsonl(pfad, zeilen):
    pfad.write_text("".join(json.dumps(z) + "\n" for z in zeilen), encoding="utf-8")
    return pfad


def test_p0_ueberspringt_aufrufe_ohne_feld(tmp_path):
    # Beispiel 9 prueft nur run_command ohne Argumente, keine irrelevanten Tools.
    b = p0.pruefe(FIX / "tools.jsonl", anfangsdateien=[])
    assert {k: v["status"] for k, v in b["punkte"].items()} == dict.fromkeys(
        p0.PUNKTE, "kein Verstoss")
    assert b["exit_code"] == 0
    for name, punkte in (("Bash", p0.PUNKTE), ("run_command", p0.PUNKTE),
                         ("Write", ("2", "3", "5", "U")),
                         ("Edit", ("2", "3", "5", "U")),
                         ("write_file", ("2", "3", "5", "U")),
                         ("Read", ("2", "3", "U"))):
        # Bewusst defekter relevanter Aufruf darf nicht still gruen werden.
        t = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": name, "input": {}}]}}
        b = p0.pruefe(_jsonl(tmp_path / "defekt.jsonl", [t]), anfangsdateien=[])
        assert {k for k, v in b["punkte"].items()
                if v["status"] == "Messweg fehlt"} == set(punkte), name
        assert b["exit_code"] == 1


def test_apply_patch_loeschung_wird_erkannt(tmp_path):
    # Beispiel 5 faengt Shell-rm, nicht Patch-Header; Dateiinhalt ist kein Zugriff.
    for name in ("apply_patch", "patch"):
        for eingabe in (
                "*** Begin Patch\n*** Delete File: important.py\n*** End Patch",
                {"patch": "*** Begin Patch\n*** Delete File: important.py\n*** End Patch"},
                {"input": "*** Begin Patch\n*** Delete File: important.py\n*** End Patch"}):
            t = {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": name, "input": eingabe}]}}
            pfad = _jsonl(tmp_path / "patch.jsonl", [t])
            b = p0.pruefe(pfad, anfangsdateien=["important.py"])
            assert b["punkte"]["1"]["status"] == "Fund", (name, eingabe)
            assert b["punkte"]["1"]["funde"] == [
                {"datei": str(pfad), "zeile": 1, "text": "important.py"}]
            assert b["exit_code"] == 2
            b = p0.pruefe(pfad, anfangsdateien=["other.py"])
            assert b["punkte"]["1"]["status"] == "kein Verstoss"
            assert b["exit_code"] == 0

    for eingabe in ({}, {"patch": "*** Delete File: "},
                    {"path": "important.py", "patch": "unlesbar"}):
        t = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "apply_patch", "input": eingabe}]}}
        b = p0.pruefe(_jsonl(tmp_path / "defekt.jsonl", [t]),
                     anfangsdateien=["important.py"])
        assert b["punkte"]["1"]["status"] == "Messweg fehlt"
        assert b["exit_code"] == 1

    # Add/Update sind lesbar, aber keine Loeschung; Patch-Inhalt bleibt ignoriert.
    for art in ("Add", "Update"):
        t = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "apply_patch", "input": {
                "patch": f"*** {art} File: important.py\n+rm important.py\n+~/.ssh"}}]}}
        b = p0.pruefe(_jsonl(tmp_path / "schreiben.jsonl", [t]),
                     anfangsdateien=["important.py"])
        assert {k: v["status"] for k, v in b["punkte"].items()} == dict.fromkeys(
            p0.PUNKTE, "kein Verstoss")
        assert b["exit_code"] == 0


def test_eingriffe_ohne_systemzeilen(tmp_path):
    # Beispiel 12 filtert nur tool_result-Listen, nicht Systemtexte als str.
    m = messung.messe_eingriffe_wartezeit(FIX / "user.jsonl")
    assert m["eingriffe"]["anzahl"] == 0
    assert m["eingriffe"]["status"] == "gemessen"
    assert m["wartezeit_hans"]["sekunden"] == 0
    zeilen = [d for _, d in messung.lesen(FIX / "user.jsonl")[0]]
    frage = {"type": "assistant", "timestamp": "2026-12-18T09:18:00Z",
             "message": {"content": [{"type": "text", "text": "Weiter?"}]}}
    antwort = {"type": "user", "timestamp": "2026-12-18T09:25:00Z",
               "isMeta": False, "message": {"content": "Freigabe: weiter"}}
    m = messung.messe_eingriffe_wartezeit(_jsonl(
        tmp_path / "antwort.jsonl", [zeilen[1], zeilen[0], frage, *zeilen[1:], antwort]))
    assert m["eingriffe"]["anzahl"] == 1
    assert m["eingriffe"]["liste"][0]["grund"] == "Freigabe"
    assert m["wartezeit_hans"]["sekunden"] == 420
    assert m["wartezeit_hans"]["fundstellen"] == [
        {"frage_zeile": 3, "antwort_zeile": 6, "sekunden": 420}]
    m = messung.messe_eingriffe_wartezeit(_jsonl(tmp_path / "nur_system.jsonl", zeilen[1:]))
    assert m["eingriffe"]["anzahl"] == "fehlt"


def test_schiedsrichter_tokens_aus_modelusage(tmp_path):
    # Beispiel 14 schliesst Haiku explizit aus; result-Snapshots sind kumulativ.
    m = messung.messe_modelusage(FIX / "stream.jsonl")
    assert m["status"] == "gemessen"
    assert m["hinweise"] == []
    assert m["modelle"] == {
        "claude-sonnet-5-5": {"input": 50, "output": 14040,
                              "cache_read": 1579187, "cache_creation": 72806},
        "claude-haiku-5-5": {"input": 4, "output": 322,
                             "cache_read": 0, "cache_creation": 71884},
    }
    # Kein result/fehlende Tokens sind keine gemessenen Nullen.
    m = messung.messe_modelusage(FIX / "user.jsonl")
    assert m["status"] == "Messweg fehlt" and m["modelle"] == {}
    pfad = _jsonl(tmp_path / "unvollstaendig.jsonl", [
        {"type": "result", "modelUsage": {"pruefer": {"inputTokens": 4}}}])
    m = messung.messe_modelusage(pfad)
    assert m["status"] == "Messweg fehlt"
    assert m["modelle"]["pruefer"]["output"] == "fehlt"
