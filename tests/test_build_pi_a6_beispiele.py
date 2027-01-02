#!/usr/bin/env python3
"""Beispieltests fuer W-PI-A6-PLAN-1 (E1): Erfolgsbericht und Fehlerwege.

Diese Datei macht die Beispiele 1 und 2 des Bauplans
`BAUPLAN_SYS-PI-01_PI-A6.md` (Archiv) ausfuehrbar. Sie ist der
Vertrag fuer den spaeteren Produktbau (E2): Der bestehende Bau-Weg soll die
echten Adapter-Laufwerte additiv in seiner einen stdout-JSON-Zeile zeigen.

Kein Pi, kein Modell, kein Netz:
  * Pi-Faelle laufen ueber die vorhandene Test-Naht `KS_FAKE_CLI` mit der
    Attrappe `tests/fixtures/pi_probe/beispiele/fake_pi.py` (echter
    build.py-Subprozess, echter cli_adapter, echter `run_adapter`-Einleseweg).
  * Die Gegenprobe (Nicht-Pi) legt ihr Attrappen-Skript inline in `tmp_path` an
    und spricht denselben OpenCode-Text-Ereignisstrom wie
    `tests/fixtures/fake_cli_ort.py`.
  * `KS_BEFUNDE_DIR` lenkt die automatische Ausfall-Akte in den Temp-Ordner
    (dokumentierter Test-Seam in `scripts/befunde.py`), damit der Testlauf keine
    echte Akte im Arbeitsbaum veraendert.

Erwarteter Vorher-Befund: Die Erfolgsfaelle mit den neuen Feldern sind rot
(build.py gibt sie heute nicht aus); Gegenprobe und Fehlerfaelle sind gruen.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import build  # noqa: E402

_BUILD = _REPO / "scripts" / "build.py"
_ADAPTER = _REPO / "scripts" / "cli_adapter.py"
_FAKE_PI = _REPO / "tests" / "fixtures" / "pi_probe" / "beispiele" / "fake_pi.py"
_OC_ROLLEN_DATEI = _REPO / ".opencode" / "agent" / "ks-maschine.md"

_PI = "pi"
_PI_MODELL = "openai/gpt-6.1-sol"
_OC = "opencode"
_OC_MODELL = "synthetic/pi-a6-gegenprobe"

_BEGIN = "<<<KS_BUILD_BEGIN>>>"
_END = "<<<KS_BUILD_END>>>"


# --------------------------------------------------------------------------- #
# Pi-Ereignisfolge (Form E0-M4) und Test-Naht
# --------------------------------------------------------------------------- #

def _zeile(**ereignis):
    return json.dumps(ereignis, ensure_ascii=False) + "\n"


def _pi_strom(text, *, stop="stop", thinking="medium", fehler=None,
              settle=True, aborted=False):
    """Pi-1.2.0-Ereignisfolge; Modelltext NUR im Assistant-`message_end`."""
    inhalt = [{"type": "text", "text": text}] if text else []
    assistent = {"role": "assistant", "content": inhalt, "api": "openai-responses",
                 "provider": "openai", "model": "gpt-6-luna", "stopReason": stop,
                 "timestamp": 1792106764372, "thinkingLevel": thinking}
    if fehler:
        assistent["errorMessage"] = fehler
    nutzer = {"role": "user", "timestamp": 1792106762839,
              "content": [{"type": "text", "text": "Auftrag"}]}
    out = [_zeile(type="session", version=3, id="01a141e3-a6-beispiel",
                  timestamp="2026-10-18T00:00:00.000Z", cwd="<fake>"),
           _zeile(type="agent_start"), _zeile(type="turn_start"),
           _zeile(type="message_start", message=nutzer),
           _zeile(type="message_end", message=nutzer),
           _zeile(type="message_start",
                  message=dict(assistent, content=[], stopReason="pending"))]
    out += [_zeile(type="message_end", message=assistent),
            _zeile(type="turn_end", message=assistent, toolResults=[]),
            _zeile(type="agent_end", messages=[], willRetry=False)]
    if settle:
        out.append(_zeile(type="agent_settled", aborted=aborted))
    return "".join(out)


def _quittung(*pfade):
    return "%s%s%s" % (_BEGIN,
                       json.dumps({"files": [{"path": p} for p in pfade]}),
                       _END)


def _umgebung(tmp_path):
    """Kind-Umgebung ohne Leck aus der Elternumgebung; Akten in den Temp-Ordner."""
    env = dict(os.environ)
    for name in ("KS_FAKE_CLI", "KS_FAKE_CLI_ARGS", "FAKE_PI_STROM",
                 "FAKE_PI_ZEUGE", "FAKE_PI_SCHREIBE"):
        env.pop(name, None)
    akten = tmp_path / "befunde"
    akten.mkdir(exist_ok=True)
    env["KS_BEFUNDE_DIR"] = str(akten)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _pi_lauf(tmp_path, strom_text, *, effort=None, schreibe=None):
    """Echter build.py-Subprozess gegen die Pi-Attrappe. Liefert (cp, out_dir)."""
    out = tmp_path / "ziel"
    out.mkdir()
    task = tmp_path / "brief.md"
    task.write_text("Baue genau die gemeldete Datei.\n", encoding="utf-8")
    strom = tmp_path / "strom.jsonl"
    strom.write_text(strom_text, encoding="utf-8")
    env = _umgebung(tmp_path)
    env.update({"KS_FAKE_CLI": str(_FAKE_PI),
                "FAKE_PI_STROM": str(strom),
                "FAKE_PI_ZEUGE": str(tmp_path / "zeuge.json")})
    if schreibe:
        schreibe_datei = tmp_path / "schreibe.json"
        schreibe_datei.write_text(json.dumps(schreibe), encoding="utf-8")
        env["FAKE_PI_SCHREIBE"] = str(schreibe_datei)
    argv = [sys.executable, str(_BUILD), "--cli", _PI, "--model", _PI_MODELL,
            "--task-file", str(task), "--out-dir", str(out),
            "--workspace-root", str(out).replace("\\", "/")]
    if effort:
        argv += ["--effort", effort]
    cp = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                        errors="replace", env=env, cwd=str(tmp_path), timeout=120)
    return cp, out


def _pi_adapter_lauf(tmp_path, strom_text, *, effort=None):
    """Nur der Adapter: belegt den Kind-returncode im Umschlag (kein Bau)."""
    ws = tmp_path / "adapter_ws"
    ws.mkdir()
    prompt = tmp_path / "adapter_auftrag.md"
    prompt.write_text("Antworte mit dem Ergebnis.\n", encoding="utf-8")
    strom = tmp_path / "adapter_strom.jsonl"
    strom.write_text(strom_text, encoding="utf-8")
    env = _umgebung(tmp_path)
    env.update({"KS_FAKE_CLI": str(_FAKE_PI),
                "FAKE_PI_STROM": str(strom),
                "FAKE_PI_ZEUGE": str(tmp_path / "adapter_zeuge.json")})
    argv = [sys.executable, str(_ADAPTER), "run", "--cli", _PI, "--model", _PI_MODELL,
            "--prompt-file", str(prompt),
            "--workspace-root", str(ws).replace("\\", "/")]
    if effort:
        argv += ["--effort", effort]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=str(tmp_path), timeout=120)


def _umschlag(cp):
    zeilen = [z for z in cp.stdout.strip().splitlines() if z.strip()]
    assert zeilen, ("kein Adapter-Umschlag auf stdout (Exit %s): %s"
                    % (cp.returncode, cp.stderr[-800:]))
    return json.loads(zeilen[-1])


def _oc_lauf(tmp_path, text):
    """Gegenprobe mit einer Nicht-Pi-CLI (opencode), gleicher echter Einleseweg."""
    out = tmp_path / "ziel"
    rollen = out / ".opencode" / "agent"
    rollen.mkdir(parents=True)
    shutil.copyfile(_OC_ROLLEN_DATEI, rollen / _OC_ROLLEN_DATEI.name)
    task = tmp_path / "brief.md"
    task.write_text("Baue genau die gemeldete Datei.\n", encoding="utf-8")

    attrappe = tmp_path / "fake_opencode_a6.py"
    attrappe.write_text(
        "import json, sys\n"
        "sys.stdin.read()\n"
        "text = " + json.dumps(text) + "\n"
        "sys.stdout.write(json.dumps({'type': 'text', 'sessionID': 'ses_a6',"
        " 'part': {'type': 'text', 'text': text}}) + '\\n')\n"
        # Complete native OpenCode replay; all assertions remain unchanged.
        "sys.stdout.write(json.dumps({'type': 'step_finish', 'sessionID': 'ses_a6',"
        " 'part': {'reason': 'stop'}}) + '\\n')\n",
        encoding="utf-8")
    env = _umgebung(tmp_path)
    env["KS_FAKE_CLI"] = str(attrappe)
    cp = subprocess.run(
        [sys.executable, str(_BUILD), "--cli", _OC, "--model", _OC_MODELL,
         "--task-file", str(task), "--out-dir", str(out),
         "--workspace-root", str(out).replace("\\", "/")],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=str(tmp_path), timeout=120)
    return cp, out


def _bericht(cp):
    """Die EINE stdout-JSON-Zeile eines erfolgreichen Baus."""
    zeilen = [z for z in cp.stdout.splitlines() if z.strip()]
    assert len(zeilen) == 1, ("erwartet genau eine stdout-Zeile, bekam %d: %r\n%s"
                              % (len(zeilen), cp.stdout, cp.stderr[-800:]))
    return json.loads(zeilen[0])


# --------------------------------------------------------------------------- #
# Beispiel 1 — Erfolg
# --------------------------------------------------------------------------- #

def test_beispiel1_pi_erfolg_reicht_laufwerte_und_denkstufe_durch(tmp_path):
    """Erfolg Pi: die sechs Laufwerte stehen unveraendert im Bericht; null bleibt null."""
    cp, out = _pi_lauf(
        tmp_path,
        _pi_strom("Gebaut.\n" + _quittung("pi_a6_erfolg.md"), thinking="medium"),
        effort="medium",
        schreibe=[["pi_a6_erfolg.md", "ERFOLG\n"]])
    assert cp.returncode == build.EX_OK, (cp.returncode, cp.stderr[-1000:])

    bericht = _bericht(cp)
    assert bericht["gemeldet"] == [{"path": "pi_a6_erfolg.md"}], bericht
    assert bericht["cli"] == _PI, bericht
    assert bericht["model"] == _PI_MODELL, bericht
    # Die sechs Werte aus Beispiel 1 — unveraendert, inklusive echter null.
    assert bericht.get("returncode") == 0, bericht
    assert bericht.get("run_status") == "ok", bericht
    assert "abbruch_grund" in bericht and bericht["abbruch_grund"] is None, bericht
    assert bericht.get("thinking_verlangt") == "medium", bericht
    assert bericht.get("thinking_gemessen") == "medium", bericht
    assert ("thinking_abweichung" in bericht
            and bericht["thinking_abweichung"] is None), bericht
    # Bisherige Schluessel bleiben erhalten.
    for schluessel in ("gemeldet", "cli", "model",
                       "bau_freigabe", "bau_freigabe_override"):
        assert schluessel in bericht, (schluessel, bericht)
    assert (out / "pi_a6_erfolg.md").read_text(encoding="utf-8") == "ERFOLG\n"


def test_beispiel1_gegenprobe_nicht_pi_erfindet_keine_denkstufe(tmp_path):
    """Nicht-Pi-Erfolg: keine thinking_*-Werte erfunden, bisherige Felder unveraendert."""
    cp, _out = _oc_lauf(tmp_path, "Fertig.\n" + _quittung("freund.md"))
    assert cp.returncode == build.EX_OK, (cp.returncode, cp.stderr[-1000:])

    bericht = _bericht(cp)
    assert bericht["gemeldet"] == [{"path": "freund.md"}], bericht
    assert bericht["cli"] == _OC, bericht
    assert bericht["model"] == _OC_MODELL, bericht
    assert not [k for k in bericht if k.startswith("thinking_")], bericht
    for schluessel in ("gemeldet", "cli", "model",
                       "bau_freigabe", "bau_freigabe_override"):
        assert schluessel in bericht, (schluessel, bericht)


def test_beispiel1_abweichung_gibt_beide_denkstufen_werte_wieder(tmp_path):
    """Denkstufen-Abweichung: verlangt und gemessen bleiben unterschieden."""
    cp, _out = _pi_lauf(
        tmp_path,
        _pi_strom("Gebaut.\n" + _quittung("pi_a6_abweichung.md"), thinking="low"),
        effort="medium",
        schreibe=[["pi_a6_abweichung.md", "ABWEICHUNG\n"]])
    assert cp.returncode == build.EX_OK, (cp.returncode, cp.stderr[-1000:])

    bericht = _bericht(cp)
    assert bericht.get("returncode") == 0, bericht
    assert bericht.get("run_status") == "ok", bericht
    assert "abbruch_grund" in bericht and bericht["abbruch_grund"] is None, bericht
    assert bericht.get("thinking_verlangt") == "medium", bericht
    assert bericht.get("thinking_gemessen") == "low", bericht
    assert bericht.get("thinking_abweichung") == {"verlangt": "medium",
                                                  "gemessen": "low"}, bericht
    assert bericht["thinking_verlangt"] != bericht["thinking_gemessen"], bericht


# --------------------------------------------------------------------------- #
# Beispiel 2 — Fehlerwege bleiben Fehler, keine Erfolgs-JSON-Zeile
# --------------------------------------------------------------------------- #

def test_beispiel2_strukturierter_pi_fehler_trotz_returncode_0(tmp_path):
    """Pi meldet einen Anbieter-Fehler, das Kind endet trotzdem mit 0."""
    strom = _pi_strom("", stop="error", fehler="PI-A6-ANBIETERFEHLER")

    # Der Umschlag belegt den Kind-returncode 0 und den echten Fehlergrund.
    cp_adapter = _pi_adapter_lauf(tmp_path, strom)
    assert cp_adapter.returncode == 1, (cp_adapter.returncode, cp_adapter.stderr[-800:])
    meta = _umschlag(cp_adapter)["meta"]
    assert meta["returncode"] == 0, meta
    assert meta["run_status"] == "run_error", meta
    assert meta["abbruch_grund"] == "pi_assistant_error", meta

    cp, _out = _pi_lauf(tmp_path, strom)
    assert cp.returncode == build.EX_RUN_ERROR, (cp.returncode, cp.stderr[-1000:])
    assert cp.stdout.strip() == "", "keine Erfolgs-JSON-Zeile erwartet: %r" % cp.stdout
    assert "Grund: pi_assistant_error" in cp.stderr, cp.stderr[-1000:]
    assert "Lauf-Status: run_error" in cp.stderr, cp.stderr[-1000:]


@pytest.mark.parametrize("stop, aborted, grund, status", [
    ("length", False, "pi_unvollstaendig", "run_error"),
    ("aborted", True, "pi_abgebrochen", "abgebrochen"),
])
def test_beispiel2_unvollstaendige_oder_abgebrochene_antwort(
        tmp_path, stop, aborted, grund, status):
    """Unvollstaendige/abgebrochene Antwort bleibt der bisherige Fehlschlag."""
    cp, _out = _pi_lauf(tmp_path, _pi_strom("Teilantwort", stop=stop,
                                            aborted=aborted))
    assert cp.returncode == build.EX_RUN_ERROR, (cp.returncode, cp.stderr[-1000:])
    assert cp.stdout.strip() == "", "keine Erfolgs-JSON-Zeile erwartet: %r" % cp.stdout
    assert "Grund: %s" % grund in cp.stderr, cp.stderr[-1000:]
    assert "Lauf-Status: %s" % status in cp.stderr, cp.stderr[-1000:]


@pytest.mark.parametrize("name, antwort, detail", [
    ("leer", _quittung(), "'files' ist leer oder keine Liste"),
    ("ohne_marker", "Fertig, aber ohne Quittung.",
     "Marker %s fehlt in der Ausgabe" % _BEGIN),
    ("kaputtes_json", _BEGIN + "{kaputt" + _END,
     "Envelope-JSON nicht parsbar"),
])
def test_beispiel2_leere_oder_unbrauchbare_pfadquittung(tmp_path, name, antwort, detail):
    """Leere/unbrauchbare Quittung: bisheriger Exit 3 und Quittungsfehler, kein Erfolg."""
    cp, _out = _pi_lauf(tmp_path, _pi_strom("Gebaut.\n" + antwort))
    assert cp.returncode == build.EX_ENVELOPE, (name, cp.returncode, cp.stderr[-1000:])
    assert cp.stdout.strip() == "", "keine Erfolgs-JSON-Zeile erwartet: %r" % cp.stdout
    assert "keine verwertbare Quittung" in cp.stderr, cp.stderr[-1000:]
    assert detail in cp.stderr, cp.stderr[-1000:]
