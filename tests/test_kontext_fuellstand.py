"""Isolated CLI and metadata-projection tests; never read actual home sessions."""

import importlib.util
import json
import os
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "kontext_fuellstand.py"
SPEC = importlib.util.spec_from_file_location("kontext_fuellstand", SCRIPT)
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    for key in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID",
                "CLAUDE_CODE_AUTO_COMPACT_WINDOW"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(Path, "home", lambda: pytest.fail("real home access"))

    def run(*args):
        code = tool.main(["--claude-root", str(tmp_path / "claude"),
                          "--codex-root", str(tmp_path / "codex"), *args])
        return code, capsys.readouterr().out.strip()

    return run


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


def usage(tokens, session="ours", timestamp="2026-10-22T01:55:30"):
    return {"sessionId": session, "timestamp": timestamp,
            "message": {"content": [{"text": "DO NOT DECODE"}],
                        "usage": {"input_tokens": tokens, "cache_read_input_tokens": 20,
                                  "cache_creation_input_tokens": 30, "output_tokens": 999}}}


def null_nutzung(session="ours"):
    """Nutzungszeile mit lauter Nullen — Summe 0, darf nie als Messwert gelten."""
    return {"sessionId": session, "timestamp": "2026-10-22T01:55:30",
            "message": {"usage": {"input_tokens": 0, "cache_read_input_tokens": 0,
                                  "cache_creation_input_tokens": 0}}}


def activate(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "ours")


def test_claude_latest(cli, tmp_path, monkeypatch):
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    write(tmp_path / "claude/project/ours.jsonl", [usage(10), usage(150)])
    code, text = cli("--json")
    result = json.loads(text)
    assert code == 0
    assert result == dict(harness="claude-code", session_id="ours", tokens=200,
                          bezug=1000, bezug_quelle="aus der Umgebung", percent=20,
                          timestamp="2026-10-22T01:55:30",
                          quelle=str(tmp_path / "claude/project/ours.jsonl"))
    code, text = cli()
    assert code == 0 and "200 von 1000 = 20.0 % bis Auto-Compact" in text
    assert "(Schwelle: aus der Umgebung ·" in text


def test_identity_trap(cli, tmp_path, monkeypatch):
    activate(monkeypatch)
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    write(tmp_path / "claude/project/newest.jsonl", [usage(9999, "foreign")])
    assert json.loads(cli("--json")[1])["tokens"] == 60
    write(tmp_path / "claude/project/ours.jsonl", [usage(9999, "foreign")])
    code, text = cli()
    assert code == 2 and "Identität passt nicht" in text


def test_missing_window(cli, tmp_path, monkeypatch):
    """Fehlende Auto-Compact-Schwelle: Exit 2 mit Tokens im Text (Befund 3)."""
    activate(monkeypatch)
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli("--json")
    assert code == 2
    result = json.loads(text)
    assert result["tokens"] == 60 and result["percent"] is None
    assert "Auto-Compact-Schwelle unbekannt" in result["grund"]
    assert "60 Tokens gemessen" in result["grund"]
    code, text = cli()
    assert code == 2 and "Auto-Compact-Schwelle unbekannt" in text
    assert "60 Tokens gemessen" in text


@pytest.mark.parametrize("case", ["harness", "id", "file", "usage", "identity"])
def test_missing_metadata(cli, tmp_path, monkeypatch, case):
    if case != "harness":
        activate(monkeypatch)
    if case == "id":
        monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    if case == "usage":
        write(tmp_path / "claude/project/ours.jsonl", [{"sessionId": "ours"}])
    if case == "identity":
        row = usage(10)
        del row["sessionId"]
        write(tmp_path / "claude/project/ours.jsonl", [row])
    code, text = cli()
    assert code == 2 and text.startswith("nicht messbar: ")
    code, text = cli("--json")
    assert code == 2 and json.loads(text)["percent"] is None


def test_ambiguous(cli, tmp_path, monkeypatch):
    activate(monkeypatch)
    for project in ("one", "two"):
        write(tmp_path / f"claude/{project}/ours.jsonl", [usage(1)])
        # Begruendung: gleicher mtime = echter Gleichstand; sonst waere die jüngere Datei eindeutig.
        os.utime(tmp_path / f"claude/{project}/ours.jsonl", ns=(10**18, 10**18))
    code, text = cli("--cwd", "X:/ganz/anderer/Ort")
    assert code == 2 and "mehrdeutig" in text


def _umzug(tmp_path, cwd):
    alt = tmp_path / "claude" / tool.projekt_ordner_name("G:/00_AI/Bau_System.worktrees/42")
    neu = tmp_path / "claude" / tool.projekt_ordner_name(cwd)
    return alt, neu


def test_umzug_cwd_ordner_hat_vorrang(cli, tmp_path, monkeypatch):
    """Gleiche Sitzung in G--- und D---Ordner: der Ordner des CWD gewinnt, auch wenn die G-Datei jünger ist."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    cwd = "D:/00_AI/Bau_System.worktrees/42"
    alt, neu = _umzug(tmp_path, cwd)
    write(neu / "ours.jsonl", [usage(100)])
    write(alt / "ours.jsonl", [usage(500)])
    os.utime(neu / "ours.jsonl", ns=(10**18, 10**18))
    os.utime(alt / "ours.jsonl", ns=(2 * 10**18, 2 * 10**18))
    code, text = cli("--json", "--cwd", cwd)
    assert code == 0 and json.loads(text)["tokens"] == 150
    assert json.loads(text)["quelle"].startswith(str(neu))


def test_umzug_altdatei_ohne_nutzungszeile_stoert_nicht(cli, tmp_path, monkeypatch):
    """Auswahl nach CWD vor dem Lesen: die Altdatei (nur Kennung, keine Nutzungszeile) darf die gültige CWD-Datei nicht kippen."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    cwd = "D:/00_AI/Bau_System.worktrees/42"
    alt, neu = _umzug(tmp_path, cwd)
    write(neu / "ours.jsonl", [usage(100)])
    write(alt / "ours.jsonl", [{"sessionId": "ours"}])
    code, text = cli("--json", "--cwd", cwd)
    assert code == 0 and json.loads(text)["tokens"] == 150


def test_umzug_ohne_cwd_treffer_bleibt_mehrdeutig(cli, tmp_path, monkeypatch):
    """Kein Ordner passt zum CWD: nie die jüngste Datei wählen (Messweg-Regel), auch bei klar jüngerer Datei."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    alt, neu = _umzug(tmp_path, "D:/00_AI/Bau_System.worktrees/42")
    write(alt / "ours.jsonl", [usage(100)])
    write(neu / "ours.jsonl", [usage(500)])
    os.utime(alt / "ours.jsonl", ns=(10**18, 10**18))
    os.utime(neu / "ours.jsonl", ns=(2 * 10**18, 2 * 10**18))
    code, text = cli("--cwd", "X:/ganz/anderer/Ort")
    assert code == 2 and "mehrdeutig" in text


@pytest.mark.parametrize("schreibweise", ["d:/00_ai/bau_system.worktrees/42", "D:/00_AI/Bau_System.worktrees/42/",
                                          "D:\\00_AI\\Bau_System.worktrees\\42\\"])
def test_umzug_cwd_schreibweise_normalisiert(cli, tmp_path, monkeypatch, schreibweise):
    """Windows-Pfade: Groß-/Kleinschreibung, Schluss-Trenner und Backslashes ändern den Treffer nicht."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    alt, neu = _umzug(tmp_path, "D:/00_AI/Bau_System.worktrees/42")
    write(neu / "ours.jsonl", [usage(100)])
    write(alt / "ours.jsonl", [usage(500)])
    code, text = cli("--json", "--cwd", schreibweise)
    assert code == 0 and json.loads(text)["tokens"] == 150


def event(tokens, window=1000):
    return {"type": "event_msg", "timestamp": "2026-10-22T02:00:00",
            "payload": {"type": "token_count", "info": {
                "last_token_usage": {"total_tokens": tokens},
                "total_token_usage": {"total_tokens": 999999},
                "model_context_window": window}}}


def test_codex(cli, tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_THREAD_ID", "ours")
    write(tmp_path / "codex/2026/10/rollout.jsonl", [
        {"type": "session_meta", "payload": {"id": "ours", "session_id": "wrong"}},
        event(10), event(0), event(250), event(999, 0)])
    write(tmp_path / "codex/newest.jsonl", [
        {"type": "session_meta", "payload": {"id": "foreign", "session_id": "ours"}},
        event(999)])
    code, text = cli("--json")
    result = json.loads(text)
    assert code == 0 and result["tokens"] == 250 and result["percent"] == 25
    assert result["harness"] == "codex"
    assert result["bezug_quelle"] == "Datensatz (model_context_window)"
    assert "Bezug: Datensatz (model_context_window)" in cli()[1]


def test_projection_never_decodes_contents(monkeypatch):
    original = json.loads

    def guarded(text, *args, **kwargs):
        assert "DO NOT DECODE" not in text
        return original(text, *args, **kwargs)

    monkeypatch.setattr(tool.json, "loads", guarded)
    projected = tool.metadata(json.dumps(usage(10)))
    assert "content" not in projected["message"]
    assert "DO NOT DECODE" not in str(projected)


@pytest.mark.parametrize("window", ["0", "-1", "abc", "1.5"])
def test_invalid_window(cli, tmp_path, monkeypatch, window):
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", window)
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    assert cli()[0] == 2


def test_override_and_harness_precedence(cli, tmp_path, monkeypatch):
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "wrong")
    monkeypatch.setenv("CODEX_THREAD_ID", "foreign")
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli("--session-id", "ours", "--json")
    assert code == 0 and json.loads(text)["harness"] == "claude-code"
    write(tmp_path / "claude/project/ours.jsonl", [usage(150)])
    code, text = cli("--session-id", "ours", "--json")
    assert code == 0 and json.loads(text)["tokens"] == 200


@pytest.mark.parametrize("raw", ['{"sessionId":"ours",', '{"sessionId":"ours","message":{"content":"broken}}'])
def test_corrupt_json_fails_closed(cli, tmp_path, monkeypatch, raw):
    activate(monkeypatch)
    path = tmp_path / "claude/project/ours.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(raw, encoding="utf-8")
    code, text = cli()
    assert code == 2 and "ungültige Metadaten" in text


def test_session_path_injection(cli, monkeypatch):
    activate(monkeypatch)
    code, text = cli("--session-id", "../foreign")
    assert code == 2 and "ungültige Sitzungs-Kennung" in text


@pytest.mark.parametrize("case", ["wrong_field", "no_usage", "ambiguous"])
def test_codex_gaps(cli, tmp_path, monkeypatch, case):
    monkeypatch.setenv("CODEX_THREAD_ID", "ours")
    identity = {"id": "ours"} if case != "wrong_field" else {"session_id": "ours"}
    rows = [{"type": "session_meta", "payload": identity}]
    if case != "no_usage":
        rows.append(event(100))
    write(tmp_path / "codex/one.jsonl", rows)
    if case == "ambiguous":
        write(tmp_path / "codex/two.jsonl", rows)
    code, text = cli("--json")
    assert code == 2 and json.loads(text)["percent"] is None


def test_cwd_independence(cli, tmp_path, monkeypatch):
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    monkeypatch.chdir(tmp_path)
    code, text = cli("--json")
    assert code == 0 and json.loads(text)["tokens"] == 60


def test_zero_line_skipped(cli, tmp_path, monkeypatch):
    """(a) Null-Zeile übersprungen — die davor liegende Zeile zählt."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    write(tmp_path / "claude/project/ours.jsonl", [usage(10), null_nutzung()])
    code, text = cli("--json")
    assert code == 0 and json.loads(text)["tokens"] == 60


def test_only_zero_lines(cli, tmp_path, monkeypatch):
    """(b) Nur Null-Zeilen: keine grüne Null — Exit 2 mit Ursache."""
    activate(monkeypatch)
    write(tmp_path / "claude/project/ours.jsonl", [null_nutzung(), null_nutzung()])
    code, text = cli()
    assert code == 2 and "keine Nutzungszeile mit gemessenen Tokens" in text


def test_over_threshold(cli, tmp_path, monkeypatch):
    """(c) Prozent > 100: Exit 2, kein 168-%-Wert, keine Entwarnung (Befund 1)."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "50")
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli("--json")
    assert code == 2
    result = json.loads(text)
    assert result["percent"] is None
    assert "Wert über der Schwelle — Bezugsgröße prüfen" in result["grund"]
    assert "(60 > 50)" in result["grund"]
    assert "über der Schwelle" in cli()[1]


@pytest.mark.parametrize("roh, erwartet", [("200k", 200000), ("200K", 200000),
                                           ("1M", 1000000), ("1m", 1000000)])
def test_window_suffix(cli, tmp_path, monkeypatch, roh, erwartet):
    """(d) Suffixe zur Basis 1000 (Parser des installierten CLI): 200k = 200000, 1M = 1000000."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", roh)
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli("--json")
    result = json.loads(text)
    assert code == 0 and result["bezug"] == erwartet
    assert result["bezug_quelle"] == "aus der Umgebung"


def test_window_schalter(cli, tmp_path, monkeypatch):
    """(g) Fix 3: --window 200000 → Bezugsgröße 200000, Quelle 'eingetippt', Klartext nennt sie."""
    activate(monkeypatch)
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli("--window", "200000", "--json")
    result = json.loads(text)
    assert code == 0 and result["bezug"] == 200000
    assert result["bezug_quelle"] == "eingetippt"
    code, text = cli("--window", "200000")
    assert code == 0 and "(Schwelle: eingetippt ·" in text and "60 von 200000" in text


def test_window_over_limit(cli, tmp_path, monkeypatch):
    """(h) Fix 3: --window 2000000 über der Obergrenze 1000000 → Exit 2, laut, keine stille Kappung."""
    activate(monkeypatch)
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli("--window", "2000000", "--json")
    assert code == 2
    result = json.loads(text)
    assert result["percent"] is None and result["bezug_quelle"] is None
    assert "Schwelle über der Obergrenze (1000000)" in result["grund"]
    code, text = cli("--window", "2000000")
    assert code == 2 and "nicht messbar: Schwelle über der Obergrenze (1000000)" in text


def test_window_from_environment(cli, tmp_path, monkeypatch):
    """(i) Fix 3: Umgebungs-Wert → Quelle 'aus der Umgebung'."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "786432")
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli("--json")
    result = json.loads(text)
    assert code == 0 and result["bezug"] == 786432
    assert result["bezug_quelle"] == "aus der Umgebung"
    code, text = cli()
    assert code == 0 and "(Schwelle: aus der Umgebung ·" in text


def test_window_schalter_gewinnt(cli, tmp_path, monkeypatch):
    """(j) Fix 3: Schalter gewinnt gegen die Umgebung; Quelle bleibt 'eingetippt'."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli("--window", "200000", "--json")
    result = json.loads(text)
    assert code == 0 and result["bezug"] == 200000
    assert result["bezug_quelle"] == "eingetippt"


@pytest.mark.parametrize("roh", ["0", "2000000", "3M"])
def test_window_schalter_fehlformen(cli, tmp_path, monkeypatch, roh):
    """Fix 3: ungültige oder über der Obergrenze liegende Schalter-Werte sind laut (Exit 2)."""
    activate(monkeypatch)
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli("--window", roh)
    assert code == 2 and text.startswith("nicht messbar: ")


def test_backward_finds_tail_in_big_file(cli, tmp_path, monkeypatch):
    """(f) Große Datei: Kopf mit fremder Identität — Voll-Lesen würde brechen,
    Rückwärts-Lesen findet die Nutzungszeile weit hinten trotzdem."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    pfad = tmp_path / "claude/project/ours.jsonl"
    pfad.parent.mkdir(parents=True)
    fremd = (json.dumps({"sessionId": "foreign", "timestamp": "2026-10-22T01:00:00"}) + "\n") * 40000
    neutral = (json.dumps({"timestamp": "2026-10-22T01:30:00"}) + "\n") * 5000
    nutzung_zeilen = "\n".join(json.dumps(zeile) for zeile in [usage(10), usage(150)]) + "\n"
    pfad.write_text(fremd + nutzung_zeilen + neutral, encoding="utf-8")
    code, text = cli("--json")
    assert code == 0 and json.loads(text)["tokens"] == 200


def test_fenster_limit_laut(cli, tmp_path, monkeypatch):
    """Grenzfall: Fenster erreicht ohne Nutzungszeile — laute Ursache, kein Stumm-Skip."""
    activate(monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    monkeypatch.setattr(tool, "BLOCK_BYTES", 1)
    monkeypatch.setattr(tool, "FENSTER_BLOECKE", 1)
    write(tmp_path / "claude/project/ours.jsonl", [usage(10)])
    code, text = cli()
    assert code == 2 and "keine Nutzungszeile in den letzten 64 MB" in text


def test_codex_over_window(cli, tmp_path, monkeypatch):
    """Codex-Pfad: Wert über der gemeldeten Bezugsgröße — Exit 2, keine Entwarnung."""
    monkeypatch.setenv("CODEX_THREAD_ID", "ours")
    write(tmp_path / "codex/one.jsonl", [
        {"type": "session_meta", "payload": {"id": "ours"}},
        event(1500)])
    code, text = cli()
    assert code == 2 and "Wert über der Bezugsgröße — Bezugsgröße prüfen (1500 > 1000)" in text


@pytest.mark.parametrize("modell", sorted(tool.CLAUDE_NATIVE_1M_MODELLE))
def test_native_1m_schaetzung(cli, tmp_path, monkeypatch, modell):
    activate(monkeypatch)
    row = usage(96650)
    row["message"]["model"] = modell
    write(tmp_path / "claude/project/ours.jsonl", [row])
    code, text = cli("--json")
    result = json.loads(text)
    plan_hinweis = f"Schwelle geschaetzt aus Modell {modell}, Quelle Claude-Code-Doku"
    quelle = (f"{plan_hinweis} (model-config, Abruf 2026-10-22); "
              "keine Messung des wirksamen Sitzungstriggers")
    assert code == 0
    assert result["tokens"] == 96700 and result["bezug"] == 967000
    assert result["percent"] == 10 and result["bezug_quelle"] == quelle
    assert plan_hinweis in result["bezug_quelle"]
    code, text = cli()
    assert code == 0 and "96700 von 967000 = 10.0 % bis Auto-Compact" in text
    assert plan_hinweis in text
    assert quelle in text
    assert "Schwelle: Schwelle" not in text


@pytest.mark.parametrize("modell", [
    "deepseek-flash", "deepseek-flash[1m]", "my-gateway-opus",
    "claude-opus-4-6", "claude-sonnet-4-6[1m]", "claude-sonnet-4-5",
    "claude-opus-5-5[1m]", "anthropic/claude-opus-5-5",
    "claude-opus-5-5-20261022", "claude-opus-6", "opus", "sonnet[1m]",
    None, "", 123, True, [], {},
])
def test_modelle_ohne_freigabe(cli, tmp_path, monkeypatch, modell):
    activate(monkeypatch)
    row = usage(10)
    row["message"]["model"] = modell
    write(tmp_path / "claude/project/ours.jsonl", [row])
    code, text = cli("--json")
    result = json.loads(text)
    assert code == 2 and result["percent"] is None
    assert result["tokens"] == 60 and result["bezug"] is None
    assert result["bezug_quelle"] is None
    assert "Auto-Compact-Schwelle unbekannt" in result["grund"]
    assert "Modell" in result["grund"] and "60 Tokens gemessen" in result["grund"]
    code, text = cli()
    assert code == 2 and "Modell" in text


@pytest.mark.parametrize("modell", ["claude-sonnet-5-5", "deepseek-flash[1m]", None, {}])
@pytest.mark.parametrize("schalter", [False, True])
def test_override_vor_modell(cli, tmp_path, monkeypatch, modell, schalter):
    activate(monkeypatch)
    row = usage(10)
    row["message"]["model"] = modell
    write(tmp_path / "claude/project/ours.jsonl", [row])
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "786432")
    args = ["--window", "200000"] if schalter else []
    code, text = cli(*args, "--json")
    result = json.loads(text)
    assert code == 0
    assert result["bezug"] == (200000 if schalter else 786432)
    assert result["percent"] == 60 / result["bezug"] * 100
    assert result["bezug_quelle"] == ("eingetippt" if schalter else "aus der Umgebung")
    code, text = cli(*args)
    assert code == 0 and result["bezug_quelle"] in text
    assert "geschaetzt" not in text


@pytest.mark.parametrize("roh", ["", "0", "abc", "2000000"])
@pytest.mark.parametrize("schalter", [False, True])
def test_ungueltiger_override_keine_schaetzung(cli, tmp_path, monkeypatch, roh, schalter):
    activate(monkeypatch)
    row = usage(10)
    row["message"]["model"] = "claude-sonnet-5-5"
    write(tmp_path / "claude/project/ours.jsonl", [row])
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "786432" if schalter else roh)
    args = ["--window", roh] if schalter else []
    code, text = cli(*args, "--json")
    result = json.loads(text)
    assert code == 2 and result["percent"] is None
    assert result["bezug_quelle"] is None and "geschaetzt" not in text
    if not schalter:
        code, text = cli("--window", "200000", "--json")
        assert code == 0 and json.loads(text)["bezug_quelle"] == "eingetippt"


@pytest.mark.parametrize("fall", ["wechsel", "fehlt", "null", "ohne_nutzung", "fremd"])
def test_modell_nur_aus_gewaehlter_nutzungszeile(cli, tmp_path, monkeypatch, fall):
    activate(monkeypatch)
    bekannt = usage(10, timestamp="2026-10-22T01:00:00")
    bekannt["message"]["model"] = "claude-sonnet-5-5"
    andere = usage(150, timestamp="2026-10-22T02:00:00")
    if fall == "wechsel":
        andere["message"]["model"] = "deepseek-flash"
        rows = [bekannt, andere]
    elif fall == "fehlt":
        rows = [bekannt, andere]
    elif fall == "null":
        null = null_nutzung()
        null["message"]["model"] = "deepseek-flash"
        rows = [bekannt, null]
    elif fall == "ohne_nutzung":
        rows = [andere, {"sessionId": "ours", "message": {"model": "claude-sonnet-5-5"}}]
    else:
        rows = [andere]
        bekannt["sessionId"] = "foreign"
        write(tmp_path / "claude/project/foreign.jsonl", [bekannt])
    write(tmp_path / "claude/project/ours.jsonl", rows)
    code, text = cli("--json")
    result = json.loads(text)
    if fall == "null":
        assert code == 0 and result["tokens"] == 60
        assert result["bezug"] == 967000
        assert "claude-sonnet-5-5" in result["bezug_quelle"]
        assert result["timestamp"] == bekannt["timestamp"]
    else:
        assert code == 2 and result["tokens"] == 200
        assert result["percent"] is None and result["bezug"] is None
        assert result["timestamp"] == andere["timestamp"]


def test_modellwechsel_zu_nativem_1m(cli, tmp_path, monkeypatch):
    activate(monkeypatch)
    vorher = usage(10)
    vorher["message"]["model"] = "deepseek-flash"
    letzte = usage(150)
    letzte["message"]["model"] = "claude-sonnet-5-5"
    write(tmp_path / "claude/project/ours.jsonl", [vorher, letzte])
    code, text = cli("--json")
    result = json.loads(text)
    assert code == 0 and result["tokens"] == 200 and result["bezug"] == 967000
    assert "claude-sonnet-5-5" in result["bezug_quelle"]


def test_schaetzung_ueber_schwelle_bleibt_fehler(cli, tmp_path, monkeypatch):
    activate(monkeypatch)
    row = usage(967000)
    row["message"]["model"] = "claude-sonnet-5-5"
    write(tmp_path / "claude/project/ours.jsonl", [row])
    code, text = cli("--json")
    result = json.loads(text)
    assert code == 2 and result["percent"] is None
    assert "Wert über der Schwelle" in result["grund"]
    assert "geschaetzt aus Modell" in result["bezug_quelle"]


def test_projektion_modell_ohne_nachrichtentext(monkeypatch):
    original = json.loads

    def guarded(text, *args, **kwargs):
        assert "DO NOT DECODE" not in text
        return original(text, *args, **kwargs)

    monkeypatch.setattr(tool.json, "loads", guarded)
    row = usage(10)
    row["message"]["model"] = "claude-sonnet-5-5"
    projected = tool.metadata(json.dumps(row))
    assert projected["message"]["model"] == "claude-sonnet-5-5"
    assert "content" not in projected["message"]
    assert "DO NOT DECODE" not in str(projected)


def _ohne_claude_root(capsys, *args):
    code = tool.main(["--codex-root", "unbenutzt", *args])
    return code, capsys.readouterr().out.strip()


def test_projektordner_folgt_config_dir(tmp_path, monkeypatch, capsys):
    """E1 #1470 Beispiel 1: ohne --claude-root liest die Messung CLAUDE_CONFIG_DIR/projects."""
    cfg = tmp_path / "cfg"
    write(cfg / "projects" / "Projekt" / "ours.jsonl", [usage(100)])
    monkeypatch.delenv("KS_CLAUDE_PROJECTS_DIR", raising=False)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    activate(monkeypatch)
    code, out = _ohne_claude_root(capsys, "--json")
    daten = json.loads(out)
    assert code == 0 and daten["tokens"] == 150 and daten["percent"] == 15.0
    assert daten["quelle"].replace("\\", "/").startswith(str(cfg).replace("\\", "/"))


def test_projektordner_ks_override_gewinnt(tmp_path, monkeypatch, capsys):
    """E1 #1470 Beispiel 3: KS_CLAUDE_PROJECTS_DIR schlägt CLAUDE_CONFIG_DIR."""
    write(tmp_path / "ks" / "Projekt" / "ours.jsonl", [usage(100)])
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(tmp_path / "ks"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "leer"))
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    activate(monkeypatch)
    code, out = _ohne_claude_root(capsys, "--json")
    assert code == 0 and json.loads(out)["tokens"] == 150


def test_projektordner_nichts_gesetzt_home_standard(tmp_path, monkeypatch, capsys):
    """E1 #1470 Beispiel 2: nichts gesetzt -> HOME/.claude/projects; fehlt er -> nicht messbar, laut."""
    monkeypatch.delenv("KS_CLAUDE_PROJECTS_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "heim"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "heim"))
    activate(monkeypatch)
    code, out = _ohne_claude_root(capsys)
    assert code == 2 and out.startswith("nicht messbar:")
    write(tmp_path / "heim" / ".claude" / "projects" / "P" / "ours.jsonl", [usage(100)])
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    code, out = _ohne_claude_root(capsys, "--json")
    assert code == 0 and json.loads(out)["tokens"] == 150


def test_projektordner_config_dir_fehlt_bleibt_nicht_messbar(tmp_path, monkeypatch, capsys):
    """Kein stiller Fallback auf HOME, wenn CLAUDE_CONFIG_DIR gesetzt, aber ohne Sitzungsdatei ist."""
    write(tmp_path / "heim" / ".claude" / "projects" / "P" / "ours.jsonl", [usage(100)])
    monkeypatch.delenv("KS_CLAUDE_PROJECTS_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "heim"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "heim"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    activate(monkeypatch)
    code, out = _ohne_claude_root(capsys)
    assert code == 2 and out.startswith("nicht messbar:")
