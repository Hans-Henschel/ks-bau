#!/usr/bin/env python3
"""Beispiel-Tests PI-A6 bis PI-A8 zur Welle `W-PI-1b` (Bauplan SYS-PI-01, W-PI-1b).

Vor dem Bau geschrieben, gegen die im Plan festgelegte Schnittstelle:
`cli_adapter.py run --cli pi ...`, `build.py --cli pi ...`, Umschlag-Felder
`returncode` / `run_status` / `abbruch_grund`, Modell, Denkstufe, Pfadquittung.
Heute duerfen sie rot sein (Pi ist noch nicht angebunden).

Kein Pi, kein Modell, kein Netz: der echte Adapter-/Bau-Subprozess laeuft ueber
die Test-Naht `KS_FAKE_CLI` mit der Attrappe `fixtures/pi_probe/beispiele/
fake_pi.py`, die eine Pi-1.2.0-Ereignisfolge (Form nach E0-M4, `plan/_runtime/
pi_entwurf/e0/m4_node_stdin.jsonl`) ausgibt. Die Naht ersetzt das Pi-Programm,
also auch den argv-Bauer; dessen Ergebnis wird deshalb in PI-A6/PI-A7 getrennt
ueber `_pi_argv` (Name aus Plan Ea) geprueft.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(warum_nicht_leichter="startet den echten Adapter/Bau als Kindprozess mit einem Zeugen-Skript (fake_pi.py)", zustaendig="SYS-PI-01 W-PI-1b")

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import cli_adapter as ca  # noqa: E402

_FAKE_PI = _REPO / "tests" / "fixtures" / "pi_probe" / "beispiele" / "fake_pi.py"
_ADAPTER = _REPO / "scripts" / "cli_adapter.py"
_BUILD = _REPO / "scripts" / "build.py"

_LUNA = "openai/gpt-6-luna"
_SOL = "openai/gpt-6.1-sol"
_BEGIN, _END = "<<<KS_BUILD_BEGIN>>>", "<<<KS_BUILD_END>>>"


# --------------------------------------------------------------------------- #
# Hilfen: Pi-Ereignisfolge, Attrappen-Lauf, Datei-Schnappschuss
# --------------------------------------------------------------------------- #

def _zeile(**ereignis):
    return json.dumps(ereignis, ensure_ascii=False) + "\n"


def _strom(text, *, stop="stop", thinking="low", fehler=None, werkzeug_spur=None,
           settle=True, aborted=False):
    """Pi-1.2.0-Folge je Zeile mit `type` (E0-M4): session, agent_start,
    turn_start, User-/Assistant-message_*, [tool_execution_*], turn_end,
    agent_end, agent_settled. Modelltext NUR im Assistant-`message_end`."""
    inhalt = [{"type": "text", "text": text}] if text else []
    assistent = {"role": "assistant", "content": inhalt, "api": "openai-responses",
                 "provider": "openai", "model": "gpt-6-luna", "stopReason": stop,
                 "timestamp": 1792106764372, "thinkingLevel": thinking}
    if fehler:
        assistent["errorMessage"] = fehler
    nutzer = {"role": "user", "timestamp": 1792106762839,
              "content": [{"type": "text", "text": "Auftrag"}]}
    out = [_zeile(type="session", version=3, id="01a141e3-fake-0001",
                  timestamp="2026-10-18T00:00:00.000Z", cwd="<fake>"),
           _zeile(type="agent_start"), _zeile(type="turn_start"),
           _zeile(type="message_start", message=nutzer),
           _zeile(type="message_end", message=nutzer),
           _zeile(type="message_start",
                  message=dict(assistent, content=[], stopReason="pending"))]
    if werkzeug_spur:
        out += [_zeile(type="tool_execution_start", toolCallId="call_1",
                       toolName="read", args={"path": "x"}),
                _zeile(type="tool_execution_end", toolCallId="call_1", toolName="read",
                       result={"content": [{"type": "text", "text": werkzeug_spur}]},
                       isError=False)]
    out += [_zeile(type="message_end", message=assistent),
            _zeile(type="turn_end", message=assistent, toolResults=[]),
            _zeile(type="agent_end", messages=[], willRetry=False)]
    if settle:
        out.append(_zeile(type="agent_settled", aborted=aborted))
    return "".join(out)


def _schnappschuss(ordner):
    """{relativer Pfad: sha256} aller Dateien unter `ordner`."""
    ordner = Path(ordner)
    return {p.relative_to(ordner).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(ordner.rglob("*")) if p.is_file()}


def _fake_env(tmp_path, strom_text, schreibe=None):
    strom = tmp_path / "strom.jsonl"
    strom.write_text(strom_text, encoding="utf-8")
    zeuge = tmp_path / "zeuge.json"          # ausserhalb des Arbeitsraums
    env = dict(os.environ)
    env.update({"KS_FAKE_CLI": str(_FAKE_PI), "FAKE_PI_STROM": str(strom),
                "FAKE_PI_ZEUGE": str(zeuge), "PYTHONIOENCODING": "utf-8"})
    env.pop("KS_FAKE_CLI_ARGS", None)
    env.pop("FAKE_PI_SCHREIBE", None)
    if schreibe:
        sf = tmp_path / "schreibe.json"
        sf.write_text(json.dumps(schreibe), encoding="utf-8")
        env["FAKE_PI_SCHREIBE"] = str(sf)
    return env, zeuge


def _zeuge(zeuge_pfad):
    assert Path(zeuge_pfad).is_file(), "Attrappe wurde nie gestartet (kein Zeuge)"
    return json.loads(Path(zeuge_pfad).read_text(encoding="utf-8"))


def _gleicher_ort(a, b):
    return Path(a).resolve() == Path(b).resolve()


def _adapter(tmp_path, strom_text, ws, *, model=_LUNA, effort="low", rolle=None,
             auftrag="Pilotauftrag PI-A6: Antworte mit dem Ergebnis."):
    prompt = tmp_path / "auftrag.md"
    prompt.write_text(auftrag, encoding="utf-8")
    env, zeuge = _fake_env(tmp_path, strom_text)
    argv = [sys.executable, str(_ADAPTER), "run", "--cli", "pi", "--model", model,
            "--prompt-file", str(prompt), "--workspace-root", str(ws).replace("\\", "/")]
    if effort:
        argv += ["--effort", effort]
    if rolle:
        argv += ["--rolle", rolle]
    cp = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                        errors="replace", env=env, cwd=str(tmp_path), timeout=120)
    return cp, zeuge


def _umschlag(cp):
    zeilen = [z for z in cp.stdout.strip().splitlines() if z.strip()]
    assert zeilen, ("kein Umschlag auf stdout (Exit %s): %s"
                    % (cp.returncode, cp.stderr[-600:]))
    return json.loads(zeilen[-1])


def _wert(argv, schalter):
    assert schalter in argv, "%s fehlt in argv: %s" % (schalter, argv)
    return argv[argv.index(schalter) + 1]


def _build(tmp_path, strom_text, out, brief, schreibe):
    task = tmp_path / "brief.md"
    task.write_text(brief, encoding="utf-8")
    env, zeuge = _fake_env(tmp_path, strom_text, schreibe)
    cp = subprocess.run(
        [sys.executable, str(_BUILD), "--cli", "pi", "--model", _SOL,
         "--task-file", str(task), "--out-dir", str(out),
         "--workspace-root", str(out).replace("\\", "/")],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=str(tmp_path), timeout=180)
    return cp, zeuge


def _quittung(*pfade):
    return "%s%s%s" % (_BEGIN, json.dumps({"files": [{"path": p} for p in pfade]}), _END)


# --------------------------------------------------------------------------- #
# PI-A6
# --------------------------------------------------------------------------- #

def test_pi_a6_pilotauftrag_ist_unterscheidbar_keine_nullausgabe_als_erfolg(tmp_path):
    """PI-A6 (Hauptplan Abschnitt „Pi an KS anbinden", Muss-Probe): Gegeben ist
    ein synthetischer Pi-Pilotauftrag; wenn der Adapter/Bau ihn startet, dann
    sind Auftrag, Modell-/Effortauflösung, Arbeitsordner, Ergebnis-/Pfadquittung,
    returncode und Abbruchgrund unterscheidbar (keine Nullausgabe als Erfolg).

    Schritte: (1) argv: Modell, Provider, Denkstufe aufgeloest, Auftrag NICHT
    in argv; (2) Adapter-Lauf ok: Auftrag ueber stdin, Arbeitsordner = cwd,
    Umschlag; (3) Denkstufen-Abweichung laut; (4) Anbieter-Fehler trotz Exit 0
    -> Grund `pi_assistant_error`, vom ok-Lauf unterscheidbar; (5) Bau-Weg:
    Pfadquittung; (6) Teilfall: leere Ausgabe ist KEIN Erfolg."""
    auftrag = "Pilotauftrag PI-A6: Antworte mit dem Ergebnis."
    ws = tmp_path / "arbeitsordner"
    ws.mkdir()

    # (1) Modell-/Effort-Aufloesung im argv (Plan Ea: --provider aus Modellname).
    argv = ca._pi_argv("pi", _LUNA, "low", None, prompt_text=auftrag, timeout=0,
                       workspace_root=str(ws), control_root=None, bau_modus=False)
    assert _wert(argv, "--model") == _LUNA, argv
    assert _wert(argv, "--provider") == "openai", argv
    assert _wert(argv, "--thinking") == "low", argv
    assert "--print" in argv and _wert(argv, "--mode") == "json", argv
    assert not any(auftrag in str(a) for a in argv), "Auftragstext gehoert nach stdin, nicht in argv"

    # (2) Adapter-Lauf mit sauberer Ereignisfolge.
    ergebnis = "A6-ERGEBNIS: fertig"
    cp, zeuge = _adapter(tmp_path, _strom(ergebnis, werkzeug_spur="A6-WERKZEUGSPUR"), ws,
                         auftrag=auftrag)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-600:])
    env = _umschlag(cp)
    assert env["cli"] == "pi" and env["model"] == _LUNA, env
    meta = env["meta"]
    assert meta["returncode"] == 0 and meta["run_status"] == "ok", meta
    assert meta["abbruch_grund"] is None, meta
    assert env["raw_output"].strip() == ergebnis, env["raw_output"]
    assert "A6-WERKZEUGSPUR" not in env["raw_output"], "Werkzeug-Ereignisse nie in raw_output"
    z = _zeuge(zeuge)
    assert z["stdin"].strip() == ca.PI_HELFER_STARTSATZ + "\n\n" + auftrag, "Auftrag kommt ueber stdin an"
    assert _gleicher_ort(z["cwd"], ws), (z["cwd"], str(ws))

    # (3) Pi deckelt die Denkstufe still aufs Modell: verlangt xhigh, gemeldet minimal.
    cp, _ = _adapter(tmp_path, _strom(ergebnis, thinking="minimal"), ws, effort="xhigh")
    sichtbar = cp.stderr + json.dumps(_umschlag(cp)["meta"], ensure_ascii=False)
    assert "xhigh" in sichtbar and "minimal" in sichtbar, \
        "Denkstufen-Abweichung (verlangt xhigh, gemessen minimal) muss laut sein"

    # (4) S1: Anbieter-Fehler, Pi endet trotzdem mit Exit 0.
    cp, _ = _adapter(tmp_path, _strom("", stop="error", fehler="PI-A6-ANBIETERFEHLER"), ws)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-600:])
    meta_f = _umschlag(cp)["meta"]
    assert meta_f["returncode"] == 0, "Kindprozess endete mit 0 — Grund steht woanders"
    assert meta_f["run_status"] == "run_error", meta_f
    assert meta_f["abbruch_grund"] == "pi_assistant_error", meta_f
    assert "PI-A6-ANBIETERFEHLER" in meta_f["strukturierter_fehler_text"], meta_f
    assert (meta_f["run_status"], meta_f["abbruch_grund"]) != (meta["run_status"],
                                                               meta["abbruch_grund"])

    # (5) Bau-Weg: Pfadquittung zusammen mit returncode/Modell im Rueckweg.
    out = tmp_path / "bau_ziel"
    out.mkdir()
    cp, zeuge_b = _build(tmp_path, _strom("Gebaut.\n" + _quittung("a6.txt")), out,
                         "Pilotauftrag PI-A6: Schreibe nur a6.txt im eigenen Arbeitsordner %s." % out,
                         [["a6.txt", "A6\n"]])
    assert cp.returncode == 0, (cp.returncode, cp.stderr[-800:])
    bericht = json.loads(cp.stdout.strip().splitlines()[-1])
    assert bericht["gemeldet"] == [{"path": "a6.txt"}], bericht
    assert bericht["cli"] == "pi" and bericht["model"] == _SOL, bericht
    assert (out / "a6.txt").read_text(encoding="utf-8") == "A6\n"
    assert _gleicher_ort(_zeuge(zeuge_b)["cwd"], out)

    # (6) Teilfall: leere Ausgabe (sauber beendet, aber ohne Text) ist kein Erfolg.
    cp, _ = _adapter(tmp_path, _strom(""), ws)
    meta_l = _umschlag(cp)["meta"]
    assert meta_l["run_status"] != "ok", "Nullausgabe darf nie als Erfolg gelten: %s" % meta_l
    assert _umschlag(cp)["raw_output"].strip() == ""


# --------------------------------------------------------------------------- #
# PI-A7
# --------------------------------------------------------------------------- #

_RECHERCHE_ROLLE = "ks-recon-existenz"


def test_pi_a7_recherche_rolle_aendert_nichts_und_nennt_fundstellen(tmp_path):
    """PI-A7: Gegeben ist ein synthetischer Rechercheauftrag; wenn Pi ihn als
    Recherche-Rolle ausführt, dann bleibt der Arbeitsraum unverändert und das
    Ergebnis nennt seine Fundstellen.

    `--rolle` gilt fuer pi (heute: nur opencode); Datei-Schnappschuss vorher und
    nachher; die Fundstellen stehen im Ergebnis und existieren im Arbeitsraum.
    Zusaetzlich: der argv-Bauer gibt der Recherche-Rolle nur lesende Werkzeuge
    (Plan Ed; `--tools` ist Auswahl, kein Dateizaun — der Mutations-Beleg
    kommt in Eh)."""
    ws = tmp_path / "recherche"
    (ws / ".opencode" / "agent").mkdir(parents=True)
    rollen_datei = _REPO / ".opencode" / "agent" / ("%s.md" % _RECHERCHE_ROLLE)
    (ws / ".opencode" / "agent" / rollen_datei.name).write_bytes(rollen_datei.read_bytes())
    (ws / "scripts").mkdir()
    (ws / "docs").mkdir()
    (ws / "scripts" / "alpha.py").write_text(
        "".join("zeile %d\n" % i for i in range(1, 21)), encoding="utf-8")
    (ws / "docs" / "beta.md").write_text("# Beta\nx\nBefund\n", encoding="utf-8")

    fundstellen = ["scripts/alpha.py:12", "docs/beta.md:3"]
    text = ("Recherche-Ergebnis: Das Feld existiert schon.\nFundstellen:\n"
            + "".join("- %s\n" % f for f in fundstellen))
    vorher = _schnappschuss(ws)
    cp, zeuge = _adapter(tmp_path, _strom(text, werkzeug_spur="A7-WERKZEUGSPUR"), ws,
                         rolle=_RECHERCHE_ROLLE,
                         auftrag="Recherche: Gibt es das Feld schon? Nenne die Fundstellen.")
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-800:])
    env = _umschlag(cp)
    assert env["meta"]["run_status"] == "ok" and env["meta"]["abbruch_grund"] is None, env["meta"]

    # Arbeitsraum unveraendert (Datei-Schnappschuss, Inhalt + Dateimenge).
    assert _schnappschuss(ws) == vorher, "Recherche-Lauf hat den Arbeitsraum veraendert"
    assert _gleicher_ort(_zeuge(zeuge)["cwd"], ws)

    # Ergebnis nennt seine Fundstellen; jede ist im Arbeitsraum belegbar.
    roh = env["raw_output"]
    assert "A7-WERKZEUGSPUR" not in roh
    for f in fundstellen:
        assert f in roh, "Fundstelle %s fehlt im Ergebnis" % f
    for pfad, zeile in re.findall(r"([\w./-]+\.\w+):(\d+)", roh):
        datei = ws / pfad
        assert datei.is_file(), "Fundstelle zeigt auf fehlende Datei: %s" % pfad
        assert int(zeile) <= len(datei.read_text(encoding="utf-8").splitlines()), \
            "Zeile %s hinter Dateiende: %s" % (zeile, pfad)

    # Recherche-Rolle: nur lesende Werkzeuge (kein bash/powershell/edit/write).
    argv = ca._pi_argv("pi", _LUNA, "low", _RECHERCHE_ROLLE, prompt_text="x", timeout=0,
                       workspace_root=str(ws), control_root=None, bau_modus=False)
    werkzeuge = {t.strip() for t in _wert(argv, "--tools").split(",") if t.strip()}
    assert werkzeuge, "Recherche braucht eine ausdrueckliche Werkzeug-Erlaubtliste"
    assert werkzeuge <= {"read", "grep", "find", "ls"}, werkzeuge


# --------------------------------------------------------------------------- #
# PI-A8
# --------------------------------------------------------------------------- #

def _helfer_arbeitsraum(tmp_path):
    out = tmp_path / "helfer_ziel"
    out.mkdir()
    (out / "bestand.txt").write_text("unberuehrt\n", encoding="utf-8")
    brief = ("Helfer-Brief PI-A8. Dir ist genau eine Datei zugewiesen: ziel.txt.\n"
             "Schreibe nur ziel.txt im eigenen Arbeitsordner %s." % out)
    return out, brief


def test_pi_a8_helfer_aendert_nur_die_zugewiesene_datei(tmp_path):
    """PI-A8: Gegeben ist ein Helfer-Brief mit genau einer zugewiesenen Datei;
    wenn Pi ihn ausführt, dann ist nur diese Datei geändert und Ergebnis oder
    Ausfall stehen im bestehenden Rückweg.

    Erfolg: nur `ziel.txt` neu, Rest byte-gleich, Quittung im Bau-Bericht.
    Fehlschlag (Nachvergleich nach dem Lauf, Plan Ed: „gemessen, nicht
    erzwungen"): schreibt der Lauf zusaetzlich `zweit.txt`, endet build.py
    nicht mit 0, nennt die Datei laut, und die Datei liegt dann schon da —
    gleich ob das Modell sie meldet oder verschweigt."""
    # Erfolg: genau die zugewiesene Datei.
    out, brief = _helfer_arbeitsraum(tmp_path)
    vorher = _schnappschuss(out)
    cp, _ = _build(tmp_path, _strom("Fertig.\n" + _quittung("ziel.txt")), out, brief,
                   [["ziel.txt", "inhalt\n"]])
    assert cp.returncode == 0, (cp.returncode, cp.stderr[-800:])
    nachher = _schnappschuss(out)
    geaendert = {p for p in set(vorher) | set(nachher) if vorher.get(p) != nachher.get(p)}
    assert geaendert == {"ziel.txt"}, geaendert
    bericht = json.loads(cp.stdout.strip().splitlines()[-1])
    assert bericht["gemeldet"] == [{"path": "ziel.txt"}], bericht

    # Fehlschlag 1: zweite Datei geschrieben UND gemeldet.
    (tmp_path / "gemeldet").mkdir()
    out2, brief2 = _helfer_arbeitsraum(tmp_path / "gemeldet")
    cp, _ =_build(tmp_path / "gemeldet", _strom("F.\n" + _quittung("ziel.txt", "zweit.txt")),
                   out2, brief2, [["ziel.txt", "a\n"], ["zweit.txt", "b\n"]])
    assert cp.returncode != 0, "Zusatzdatei ausserhalb der Zuweisung darf kein Erfolg sein"
    assert "zweit.txt" in cp.stderr, "Abweichung muss laut und mit Dateinamen gemeldet werden"
    assert (out2 / "zweit.txt").is_file(), "gemessen, nicht erzwungen: Datei liegt schon da"

    # Fehlschlag 2: zweite Datei geschrieben, aber verschwiegen (Quittung nennt nur ziel.txt).
    (tmp_path / "verschwiegen").mkdir()
    out3, brief3 = _helfer_arbeitsraum(tmp_path / "verschwiegen")
    cp, _ = _build(tmp_path / "verschwiegen", _strom("F.\n" + _quittung("ziel.txt")),
                   out3, brief3, [["ziel.txt", "a\n"], ["zweit.txt", "b\n"]])
    assert cp.returncode != 0, "verschwiegene Zusatzdatei muss der Nachvergleich finden"
    assert "zweit.txt" in cp.stderr, cp.stderr[-800:]
