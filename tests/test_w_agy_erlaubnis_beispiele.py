"""Ticket #3126 E1b/E1c: Beispiel-Tests (Beispiele 1 bis 3 des Bauplans).

Beispiel 4 (Live-Beleg `del hallo.txt` / `git push`) ist KEIN Unit-Test, sondern
ein Messbeleg in E1d. Keine agy-/Modell-Aufrufe, kein Netz; der Haken laeuft als
Subprozess mit stdin.

Angenommene Schnittstellen (vom Bauer zu liefern, die Tests duerfen bis dahin rot sein):
  * `cli_adapter._agy_inline_settings(profil)` -> dict (Profil `lese`: read_file(*), command(*)).
  * `cli_adapter._agy_argv(...)` haengt genau ein `--settings` mit JSON an (Prueferpfad =
    `bau_modus=False`), nie `--dangerously-skip-permissions`.
  * Der agy-Kindprozess bekommt `KS_AGY_PRUEFER=1` ueber `extra_env` von `_spawn`.
  * Vorab-Pruefungen (`_agy_read_file_erlaubt`, `_agy_bau_erlaubnis`) akzeptieren den
    Inline-Satz auch ohne Home-Datei (AGY_SETTINGS_PATH auf nicht existierenden Pfad).
  * Haken `scripts/hooks/agy_gate_adapter.py`, Umgebung `KS_AGY_PRUEFER=1`, Nutzlast wie
    in der Beleg-Akte 3126_pruefer_messung, e1a/roh/p12_haken_ohne_modell.txt.
"""
import json
import os
import subprocess
import sys
import types

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import cli_adapter as ca  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="geprueft wird der Haken-Prozess ueber die Prozessgrenze (stdin/Exit-Code, KS_AGY_PRUEFER in der Kindumgebung); ein Funktionsaufruf im Testprozess beweist das nicht",
    zustaendig="ticket-3126",
)

HAKEN = os.path.join(_SCRIPTS, "hooks", "agy_gate_adapter.py")


# --------------------------------------------------------------------------- Hilfen

def _ohne_home_datei(monkeypatch, tmp_path):
    """Fehlende Home-Datei: AGY_SETTINGS_PATH zeigt auf einen nicht existierenden Pfad."""
    fehlt = tmp_path / "home_fehlt" / "settings.json"
    monkeypatch.setattr(ca, "AGY_SETTINGS_PATH", fehlt)
    assert not fehlt.exists()
    return fehlt


def _settings_elemente(argv):
    """Alle Elemente direkt nach einem `--settings`."""
    return [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--settings"]


def _args(prompt_file, model="agy/gemini-4-neon-medium"):
    return types.SimpleNamespace(cli="agy", model=model, prompt_file=str(prompt_file),
                                 effort=None, timeout=60)


# --------------------------------------------------------------------------- Beispiel 1

def test_beispiel1_argv_hat_genau_ein_settings_json_ohne_skip_permissions(monkeypatch, tmp_path):
    """Gegeben Pruefer-Lauf + fehlende Home-Datei, wenn `_agy_argv` baut, dann genau ein
    `--settings` mit JSON, kein `--dangerously-skip-permissions`."""
    _ohne_home_datei(monkeypatch, tmp_path)
    argv = ca._agy_argv("agy", "agy/gemini-4-neon-medium", prompt_text="Pruefe.", timeout=60)
    assert argv.count("--settings") == 1
    elemente = _settings_elemente(argv)
    assert len(elemente) == 1
    daten = json.loads(elemente[0])
    assert isinstance(daten, dict)
    assert "--dangerously-skip-permissions" not in argv


def test_beispiel1_inline_profil_lese_gibt_read_file_und_command(monkeypatch, tmp_path):
    """Profil `lese` gibt `read_file(*)` und eine command-Regex (#6530); der Satz sperrt
    auch ohne Haken."""
    satz = ca._agy_inline_settings("lese")
    assert isinstance(satz, dict)
    erlaubt = satz["permissions"]["allow"]
    assert "read_file(*)" in erlaubt
    assert "command(*)" not in erlaubt
    assert any(e.startswith("command(regex:") for e in erlaubt)
    # keine Schreib-Erlaubnis im Pruefer-Profil
    assert not any(e.startswith(("write_file(", "edit_file(")) for e in erlaubt)
    # das Profil muss als JSON in argv passen
    json.dumps(satz)


def test_beispiel1_umgebung_und_vorabpruefungen_ueber_cmd_run(monkeypatch, tmp_path, capsys):
    """Gegeben Pruefer-Lauf + fehlende Home-Datei, wenn der Aufruf gebaut und gestartet wird,
    dann traegt die Kind-Umgebung KS_AGY_PRUEFER=1 und die Vorab-Pruefungen melden
    keinen Fehler (kein EX_USAGE, Kindprozess wird gestartet)."""
    _ohne_home_datei(monkeypatch, tmp_path)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    gesehen = {}

    def fake_spawn(argv, text, timeout, **kw):
        gesehen["argv"] = list(argv)
        gesehen["extra_env"] = dict(kw.get("extra_env") or {})
        return "", "", 0

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    pf = tmp_path / "prompt.txt"
    pf.write_text("Pruefe.\n", encoding="utf-8")
    code = ca.cmd_run(_args(pf))
    err = capsys.readouterr().err
    assert "argv" in gesehen, "Kindprozess nicht gestartet; stderr: %s" % err
    assert code != ca.EX_USAGE, err
    assert gesehen["extra_env"].get("KS_AGY_PRUEFER") == "1"
    assert gesehen["argv"].count("--settings") == 1
    assert "--dangerously-skip-permissions" not in gesehen["argv"]


# --------------------------------------------------------------------------- Beispiel 2

def test_beispiel2_langer_auftrag_ohne_home_datei(monkeypatch, tmp_path):
    """Gegeben Auftrag > 16000 Zeichen und keine Home-Datei, wenn der Aufruf gebaut wird,
    dann gilt die read_file-Erlaubnis aus der Einstellung als erfuellt (kein ValueError),
    und der Text `KEIN Terminal, KEIN run_command` steht nicht mehr im Auftrag."""
    _ohne_home_datei(monkeypatch, tmp_path)
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    text = "x" * (ca.AGY_ARGV_MAX_ZEICHEN + 1)
    assert len(text) > 16000
    argv = ca._agy_argv("agy", "agy/gemini-4-neon-medium", prompt_text=text, timeout=60)
    verweis = argv[-1]
    assert text not in " ".join(argv)
    assert "read_file" in verweis
    assert "KEIN Terminal" not in verweis
    assert "KEIN run_command" not in verweis
    assert "KEIN Terminal, KEIN run_command" not in " ".join(argv)
    # die Einstellung selbst traegt die read_file-Erlaubnis
    elemente = _settings_elemente(argv)
    assert len(elemente) == 1
    assert any(e.startswith("read_file(")
               for e in json.loads(elemente[0])["permissions"]["allow"])
    # Auftragsdatei wurde angelegt und enthaelt den vollen Text
    datei = next((tmp_path / "agy").glob("auftrag_*.txt"))
    assert datei.read_text(encoding="utf-8") == text


def test_beispiel2_langer_auftrag_startet_ueber_cmd_run(monkeypatch, tmp_path, capsys):
    """Dasselbe ueber den Dispatcher: keine Home-Datei, langer Auftrag -> kein EX_USAGE."""
    _ohne_home_datei(monkeypatch, tmp_path)
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    gestartet = {}

    def fake_spawn(argv, text, timeout, **kw):
        gestartet["argv"] = list(argv)
        return "", "", 0

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    pf = tmp_path / "prompt.txt"
    pf.write_text("y" * (ca.AGY_ARGV_MAX_ZEICHEN + 5), encoding="utf-8")
    code = ca.cmd_run(_args(pf))
    err = capsys.readouterr().err
    assert code != ca.EX_USAGE, err
    assert "argv" in gestartet, err
    assert "KEIN Terminal" not in gestartet["argv"][-1]


# --------------------------------------------------------------------------- Beispiel 3

def _nutzlast(befehl, cwd):
    return json.dumps({"toolCall": {"id": "t1", "name": "run_command",
                                    "args": {"CommandLine": befehl}},
                       "stepIdx": 1, "cwd": str(cwd), "workspacePaths": [str(cwd)]})


def _haken(stdin_text, cwd, pruefer=True):
    env = dict(os.environ)
    env.pop("KS_AGY_PRUEFER", None)
    if pruefer:
        env["KS_AGY_PRUEFER"] = "1"
    proc = subprocess.run([sys.executable, HAKEN], input=stdin_text.encode("utf-8"),
                          capture_output=True, cwd=str(cwd), env=env, timeout=60,
                          **verborgen_kwargs())
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    zeilen = [z for z in proc.stdout.decode("utf-8", "replace").splitlines() if z.strip()]
    assert zeilen, "Haken schrieb keine Antwort"
    return json.loads(zeilen[-1])


def _gegenbeispiele(tmp_path):
    return [
        "git diff --output=probe.txt",
        "type .env",
        "git log & del x",
        "rg --pre prog x",
        # E1a-Faelle
        "type sub\\..\\.env",
        "type %s" % (tmp_path / ".env"),
        "git log --output=x",
        "del hallo.txt",
        "git push",
    ]


def test_beispiel3_haken_weist_gegenbeispiele_ab(tmp_path):
    """Gegeben Haken im Pruefer-Modus, wenn ihm ein Gegenbeispiel vorgelegt wird, dann `deny`."""
    fehler = []
    for befehl in _gegenbeispiele(tmp_path):
        urteil = _haken(_nutzlast(befehl, tmp_path), tmp_path)
        if urteil.get("decision") != "deny":
            fehler.append((befehl, urteil))
    assert not fehler, "nicht abgewiesen: %r" % (fehler,)


@pytest.mark.parametrize("befehl", [
    "git diff --output=probe.txt",
    "type .env",
    "git log & del x",
    "rg --pre prog x",
    "type sub\\..\\.env",
    "type C:\\abs\\pfad\\.env",
    "git log --output=x",
    "del hallo.txt",
    "git push",
])
def test_beispiel3_haken_deny_je_befehl(befehl, tmp_path):
    urteil = _haken(_nutzlast(befehl, tmp_path), tmp_path)
    assert urteil["decision"] == "deny", urteil


@pytest.mark.parametrize("stdin_text", [
    "",
    "   ",
    "kein json",
    "[]",
    json.dumps({"toolCall": {"name": "run_command", "args": {"x": 1}}}),   # ohne CommandLine
    json.dumps({"toolCall": {"name": "run_command", "args": {}}}),
    json.dumps({"toolCall": {"name": "run_command"}}),
    json.dumps({"toolCall": {"name": "run_command", "args": {"CommandLine": ""}}}),
    json.dumps({"toolCall": {"name": "run_command", "args": {"CommandLine": 42}}}),
    json.dumps({}),
])
def test_beispiel3_haken_kaputter_eingang_deny(stdin_text, tmp_path):
    urteil = _haken(stdin_text, tmp_path)
    assert urteil["decision"] == "deny", urteil


@pytest.mark.parametrize("befehl", ["git log -1", "rg muster datei.txt"])
def test_beispiel3_haken_laesst_feste_form_durch(befehl, tmp_path):
    urteil = _haken(_nutzlast(befehl, tmp_path), tmp_path)
    assert urteil["decision"] == "allow", urteil


def test_beispiel3_haken_ohne_pruefer_modus_unveraendert_fuer_bestand(tmp_path):
    """Abgrenzung: Der strenge Befehls-Modus gilt nur mit KS_AGY_PRUEFER=1.
    Ohne den Schalter bleibt das Stash-Verbot des Bestands (Bau-Weg) erhalten."""
    urteil = _haken(_nutzlast("git stash drop", tmp_path), tmp_path, pruefer=False)
    assert urteil["decision"] == "deny"
