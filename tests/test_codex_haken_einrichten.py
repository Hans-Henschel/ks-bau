# -*- coding: utf-8 -*-
"""SYS-OPENHANDS-01 E7.12a-2 - Einricht-Skript `scripts/codex_haken_einrichten.py`.

Prueft die kanonische KS-Liste (aus `.codex/hooks.json` vor E7.12a-2 uebernommen) und das Verhalten
gegen eine Temp-Kopie: Trockenlauf schreibt nichts; `--schreiben` legt eine Sicherung an, setzt die
KS-Gruppen VOR die Orca-Gruppe (sonst ans Ende), laesst fremde Eintraege unveraendert und ist beim
zweiten Lauf idempotent; kaputtes JSON endet mit Exit 2 ohne Schreiben.

Kein Netz, kein echter Orca; `~/.codex` und die System-Datei werden nie beruehrt (Vorrichtung
`_konto_unter_tmp`: ProgramData, Home und APPDATA je Test unter `tmp_path`).
"""
import json
import os
import site
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SKRIPT = REPO / "scripts" / "codex_haken_einrichten.py"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=(
        "startet das Einricht-Skript als echten Kindprozess gegen eine Temp-Kopie der Benutzer-Datei - "
        "genau dieser Datei-Vertrag (Trockenlauf, Sicherung, Reihenfolge, Exit 2) ist zu pruefen"
    ),
    zustaendig="SYS-OPENHANDS-01 E7.12a-2 #2981",
)

FREMD_PRETOOL = {"matcher": "^(Bash)$",
                 "hooks": [{"type": "command", "command": "python fremd_pretool.py", "timeout": 5}]}
FREMD_START = {"matcher": "startup",
               "hooks": [{"type": "command", "command": "python fremd_start.py"}]}
FREMD_PROMPT = {"hooks": [{"type": "command", "command": "python fremd_prompt.py"}]}
FREMD_STOP = {"hooks": [{"type": "command", "command": "python fremd_stop.py", "timeout": 3}]}
FREMD_LEER = {"matcher": "leer", "hooks": []}
ORCA_ECKSCHRAG = {"hooks": [{"type": "command",
                             "command": "C:\\orca\\agent-hooks\\codex-hook.cmd"}]}
ORCA_SCHRAG = {"hooks": [{"type": "command",
                          "command": "C:/orca/agent-hooks/codex-hook.cmd"}]}
KS_MARKE = "scripts/hooks/codex_user_einstieg.py"
MARKEN_ADAPTER = "scripts/hooks/absender_marke_adapter.py"


KS_GRUPPE = {"hooks": [{"type": "command",
                        "command": 'python "X:/H/scripts/hooks/codex_user_einstieg.py" gate'}]}
MIT_KS = json.dumps({"hooks": {"Stop": [KS_GRUPPE, FREMD_STOP]}})
USERBASE = site.getuserbase()   # vor jedem Umbiegen von APPDATA gemessen


@pytest.fixture(autouse=True)
def _konto_unter_tmp(tmp_path, monkeypatch):
    """Ohne `--datei` schreibt der Einrichter die System-Datei: jeder Test (samt Kindprozessen) bekommt
    ProgramData, Home und APPDATA unter `tmp_path`."""
    for name, teil in (("ProgramData", "programdata"), ("USERPROFILE", "heim"), ("HOME", "heim"),
                       ("APPDATA", "appdata")):
        ordner = tmp_path / "_konto" / teil
        ordner.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name, str(ordner))
    monkeypatch.setenv("PYTHONUSERBASE", USERBASE)   # Benutzer-Pakete des Kindprozesses bleiben auffindbar


def _ausgangsdatei():
    return {"hooks": {
        "PreToolUse": [FREMD_PRETOOL, FREMD_LEER],
        "SessionStart": [ORCA_ECKSCHRAG, FREMD_START],
        "UserPromptSubmit": [FREMD_PROMPT, ORCA_SCHRAG],
        "Stop": [FREMD_STOP],
    }}


def _datei(tmp_path, daten=None):
    ziel = tmp_path / "hooks.json"
    ziel.write_text(json.dumps(daten if daten is not None else _ausgangsdatei(), indent=2) + "\n",
                    encoding="utf-8")
    return ziel


def _hauptordner(tmp_path, mit_einstieg=True):
    """Temp-Hauptordner ueber die Test-Naht `KS_CODEX_HAUPTORDNER`.

    Grund: dieser Test laeuft in einem Ticket-Worktree; der echte Hauptordner traegt den Einstieg erst
    nach der Landung. Die Naht ersetzt genau den Ordner, nicht die Pfad-Logik.
    """
    # T6109 E1: --schreiben gilt nur aus dem Werkzeug-Klon, deshalb dessen Ordner-Form.
    ordner = tmp_path / "fremd" / "ks-bau" / "_haupt"
    (ordner / "scripts" / "hooks").mkdir(parents=True, exist_ok=True)
    if mit_einstieg:
        (ordner / "scripts" / "hooks" / "codex_user_einstieg.py").write_text("", encoding="utf-8")
    return ordner


def _lauf(datei, *argumente, hauptordner=None, fremd=None):
    env = dict(os.environ)
    ordner = Path(hauptordner or _hauptordner(datei.parent))
    env["KS_CODEX_HAUPTORDNER"] = str(ordner)
    # Fremd-Ablage der Attrappe: --schreiben vergleicht den Hauptordner mit `<Ablage>/ks-bau/_haupt`.
    env["KS_FREMD_ABLAGE"] = str(fremd or ordner.parents[1])
    env["KS_SYSTEM_ORT"] = str(ordner)   # --schreiben verlangt die Variable (vorhandener Ordner)
    return subprocess.run([sys.executable, str(SKRIPT), "--datei", str(datei), *argumente],
                          capture_output=True, timeout=60, creationflags=FLAGS, env=env)


def _gelesen(datei):
    return json.loads(datei.read_text(encoding="utf-8"))


def _ks(daten, ereignis):
    """(matcher, haken) aller KS-Haken eines Ereignisses in Datei-Reihenfolge.

    Erkannt wird am Befehl, nicht an `statusMessage` - die Meldungen der beiden PreToolUse-Haken
    bleiben wortgleich wie bisher, die uebrigen Haken bleiben meldungslos.
    """
    ergebnis = []
    for gruppe in daten["hooks"][ereignis]:
        for haken in gruppe["hooks"]:
            befehl = str(haken.get("command", "")).replace("\\", "/")
            if KS_MARKE in befehl or MARKEN_ADAPTER in befehl:
                ergebnis.append((gruppe.get("matcher"), haken))
    return ergebnis


def _ziele(daten, ereignis):
    return [('marke' if MARKEN_ADAPTER in haken['command'] else
             haken['command'].rsplit(' ', 1)[-1]) for _matcher, haken in _ks(daten, ereignis)]


def _gruppen_index(daten, ereignis, gruppe):
    return daten["hooks"][ereignis].index(gruppe)


# --- Kanonische Liste ------------------------------------------------------------------------------------

def test_kanonische_liste_je_ereignis(tmp_path):
    datei = _datei(tmp_path)
    assert _lauf(datei, "--schreiben").returncode == 0
    daten = _gelesen(datei)

    assert _ziele(daten, "PreToolUse") == ["gate", "helferstart", "marke"]
    assert [m for m, _h in _ks(daten, "PreToolUse")] == ["^(Bash|apply_patch)$", "spawn_agent|Agent", "^(Bash)$"]
    assert _ziele(daten, "SessionStart") == ["wieder", "nachzug-start"]
    assert [m for m, _h in _ks(daten, "SessionStart")] == [
        "startup|resume|clear|compact", "startup|resume|clear|fork"]
    assert _ziele(daten, "UserPromptSubmit") == ["nachzug", "nachzug-abruf", "disziplin"]
    assert _ziele(daten, "Stop") == ["nachzug-stop", "nachzug-bericht", "selbstanklage"]


def test_kanonische_zeitgrenzen_und_async(tmp_path):
    datei = _datei(tmp_path)
    assert _lauf(datei, "--schreiben").returncode == 0
    daten = _gelesen(datei)

    def haken(ereignis, index):
        return _ks(daten, ereignis)[index][1]

    assert haken("PreToolUse", 0)["timeout"] == 10          # Quelle: .codex/hooks.json (gate)
    assert haken("PreToolUse", 2)["timeout"] == 10
    assert "statusMessage" not in haken("PreToolUse", 2)
    assert haken("PreToolUse", 1)["timeout"] == 600         # Quelle: .codex/hooks.json (helferstart)
    assert haken("SessionStart", 0)["timeout"] == 15        # Quelle: .codex/hooks.json (wieder)
    assert haken("SessionStart", 1)["timeout"] == 10        # Quelle: .codex/hooks.json (nachzug-start)
    assert "timeout" not in haken("UserPromptSubmit", 0)    # Quelle: .codex/hooks.json
    assert haken("UserPromptSubmit", 1)["async"] is True    # Quelle: .codex/hooks.json (--abruf)
    assert haken("UserPromptSubmit", 0).get("async") in (None, False)
    assert "timeout" not in haken("Stop", 0)                # Quelle: .codex/hooks.json (--stop)
    assert haken("Stop", 1)["timeout"] == 10                # Quelle: .codex/hooks.json (--bericht)
    assert haken("Stop", 2)["timeout"] == 10                # Quelle: .codex/hooks.json (selbstanklage)


def test_statusmeldungen_nur_wortgleich_an_den_pretooluse_eintraegen(tmp_path):
    datei = _datei(tmp_path)
    assert _lauf(datei, "--schreiben").returncode == 0
    daten = _gelesen(datei)
    assert _ks(daten, "PreToolUse")[0][1]["statusMessage"] == "KS-Gate: Hauptordner-Schutz pruefen"
    assert _ks(daten, "PreToolUse")[1][1]["statusMessage"] == "Helfer wartet auf Einlass (Last ab 80 %)"
    # Alle uebrigen KS-Haken bleiben meldungslos (keine neuen sichtbaren Meldungen).
    for ereignis in ("SessionStart", "UserPromptSubmit", "Stop"):
        for _matcher, haken in _ks(daten, ereignis):
            assert "statusMessage" not in haken, (ereignis, haken)


def test_befehle_zeigen_auf_den_einstieg_im_hauptordner(tmp_path):
    datei = _datei(tmp_path)
    ordner = _hauptordner(tmp_path)
    assert _lauf(datei, "--schreiben", hauptordner=ordner).returncode == 0
    daten = _gelesen(datei)
    befehle = [h["command"] for ereignis in daten["hooks"] for _m, h in _ks(daten, ereignis)]
    assert befehle
    erwartet = str(ordner).replace("\\", "/") + "/scripts/hooks/codex_user_einstieg.py"
    for befehl in befehle:
        assert befehl.startswith('python "')
        if MARKEN_ADAPTER in befehl:
            # (19): gemessene Kette zu langsam; Direktadapter mit eigener Repo-Bedingung.
            adapter = str(ordner).replace('\\', '/') + '/' + MARKEN_ADAPTER
            assert befehl == f'python "{adapter}" --werkzeug codex --bau-system'
        else:
            assert befehl.endswith('.py" ' + befehl.rsplit(" ", 1)[-1])
            assert erwartet in befehl


def test_referenzierte_anlasser_existieren(tmp_path):
    from importlib import util

    datei = _datei(tmp_path)
    assert _lauf(datei, "--schreiben").returncode == 0
    daten = _gelesen(datei)
    befehle = [h["command"] for ereignis in daten["hooks"] for _m, h in _ks(daten, ereignis)]
    assert befehle

    # Die Kommandos zeigen auf den Einstieg; dessen ZIEL-Tabelle nennt die vorhandenen Anlasser.
    spec = util.spec_from_file_location("codex_user_einstieg",
                                        REPO / "scripts" / "hooks" / "codex_user_einstieg.py")
    einstieg = util.module_from_spec(spec)
    spec.loader.exec_module(einstieg)
    assert set(einstieg.ZIELE) == {
        "gate", "marke", "helferstart", "wieder", "nachzug-start", "nachzug", "nachzug-abruf",
        "nachzug-stop", "nachzug-bericht", "selbstanklage", "disziplin"}
    for _art, skript_rel, _argumente in einstieg.ZIELE.values():
        assert (REPO / skript_rel).is_file(), skript_rel


# --- Verhalten gegen die Temp-Kopie ----------------------------------------------------------------------

def test_trockenlauf_schreibt_nicht(tmp_path):
    datei = _datei(tmp_path)
    vorher = datei.read_bytes()
    p = _lauf(datei)
    assert p.returncode == 0, p.stderr
    assert datei.read_bytes() == vorher
    assert b"Trockenlauf" in p.stdout
    assert not list(tmp_path.glob("hooks.json.ks-sicherung-*"))


def test_schreiben_legt_sicherung_an_und_ordnet_ks_vor_orca(tmp_path):
    datei = _datei(tmp_path)
    vorher = datei.read_bytes()
    p = _lauf(datei, "--schreiben")
    assert p.returncode == 0, p.stderr

    sicherungen = list(tmp_path.glob("hooks.json.ks-sicherung-*"))
    assert len(sicherungen) == 1
    assert sicherungen[0].read_bytes() == vorher

    daten = _gelesen(datei)
    # PreToolUse: kein Orca -> KS ans Ende, Fremdeintraege (auch die leere Gruppe) bleiben vorne.
    assert _gruppen_index(daten, "PreToolUse", FREMD_PRETOOL) == 0
    assert _gruppen_index(daten, "PreToolUse", FREMD_LEER) == 1
    assert len(daten["hooks"]["PreToolUse"]) == 5
    # SessionStart: Orca (Backslash-Schreibweise) wird erkannt -> KS davor.
    assert _gruppen_index(daten, "SessionStart", ORCA_ECKSCHRAG) == 2
    assert _gruppen_index(daten, "SessionStart", FREMD_START) == 3
    # UserPromptSubmit: Orca (Schraegstrich-Schreibweise) hinter dem Fremdeintrag -> KS dazwischen.
    assert _gruppen_index(daten, "UserPromptSubmit", FREMD_PROMPT) == 0
    assert _gruppen_index(daten, "UserPromptSubmit", ORCA_SCHRAG) == 2
    # Stop: kein Orca -> KS ans Ende.
    assert _gruppen_index(daten, "Stop", FREMD_STOP) == 0
    assert len(daten["hooks"]["Stop"]) == 4


def test_fremde_eintraege_bleiben_unveraendert(tmp_path):
    datei = _datei(tmp_path)
    assert _lauf(datei, "--schreiben").returncode == 0
    daten = _gelesen(datei)
    assert FREMD_PRETOOL in daten["hooks"]["PreToolUse"]
    assert FREMD_START in daten["hooks"]["SessionStart"]
    assert ORCA_ECKSCHRAG in daten["hooks"]["SessionStart"]
    assert FREMD_PROMPT in daten["hooks"]["UserPromptSubmit"]
    assert ORCA_SCHRAG in daten["hooks"]["UserPromptSubmit"]
    assert FREMD_STOP in daten["hooks"]["Stop"]


def test_zweiter_lauf_ist_idempotent(tmp_path):
    datei = _datei(tmp_path)
    assert _lauf(datei, "--schreiben").returncode == 0
    erster = _gelesen(datei)
    p = _lauf(datei, "--schreiben")
    assert p.returncode == 0, p.stderr
    assert _gelesen(datei) == erster
    p = _lauf(datei)
    assert p.returncode == 0, p.stderr
    assert b"Keine Aenderung" in p.stdout


def test_entferne_ks_haelt_fremde_gruppen_und_fremde_haken(tmp_path):
    """Nur KS-Haken verschwinden; eine gemischte Gruppe behaelt ihren fremden Haken, eine leere
    fremde Gruppe (auch ohne `hooks`) bleibt unveraendert."""
    gemischt = {"matcher": "gemischt", "hooks": [
        {"type": "command", "command": "python fremd_gemischt.py"},
        {"type": "command", "command": 'python "X:/H/scripts/hooks/codex_user_einstieg.py" gate'},
    ]}
    ohne_haken = {"matcher": "ohne"}
    daten = {"hooks": {"PreToolUse": [gemischt, ohne_haken],
                       "Stop": [{"hooks": [{"type": "command",
                                            "command": "python fremd_stop.py"}]}]}}
    datei = _datei(tmp_path, daten)
    assert _lauf(datei, "--schreiben").returncode == 0
    neu = _gelesen(datei)
    assert gemischt["matcher"] == neu["hooks"]["PreToolUse"][0]["matcher"]
    befehle = [h["command"] for h in neu["hooks"]["PreToolUse"][0]["hooks"]]
    assert befehle == ["python fremd_gemischt.py"]
    assert ohne_haken in neu["hooks"]["PreToolUse"]
    assert {"hooks": [{"type": "command", "command": "python fremd_stop.py"}]} in neu["hooks"]["Stop"]


def _modul():
    from importlib import util

    spec = util.spec_from_file_location("codex_haken_einrichten",
                                        REPO / "scripts" / "codex_haken_einrichten.py")
    modul = util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_hauptordner_ohne_naht_ist_elternordner_des_gemeinsamen_git_verzeichnisses(monkeypatch):
    """Die echte Ableitung (Elternordner von `git rev-parse --git-common-dir`) bleibt unveraendert."""
    monkeypatch.delenv("KS_CODEX_HAUPTORDNER", raising=False)
    p = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--git-common-dir"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=60, creationflags=FLAGS)
    assert p.returncode == 0, p.stderr
    erwartet = Path(p.stdout.strip())
    if not erwartet.is_absolute():
        erwartet = REPO / erwartet
    assert _modul().hauptordner() == erwartet.resolve().parent


def test_schreiben_bricht_ab_wenn_einstieg_fehlt(tmp_path):
    """Fehlt `<Hauptordner>/scripts/hooks/codex_user_einstieg.py`, wuerde jeder Codex-Aufruf mit
    `python`-Exit 2 enden: `--schreiben` bricht ab (Exit 2), die Datei bleibt unveraendert."""
    datei = _datei(tmp_path)
    vorher = datei.read_bytes()
    ohne = _hauptordner(tmp_path, mit_einstieg=False)
    p = _lauf(datei, "--schreiben", hauptordner=ohne)
    assert p.returncode == 2, p.stderr
    assert datei.read_bytes() == vorher
    assert not list(tmp_path.glob("hooks.json.ks-sicherung-*"))
    assert b"Einstiegs-Skript fehlt" in p.stderr


def test_trockenlauf_warnt_wenn_einstieg_fehlt(tmp_path):
    """Der Trockenlauf schreibt nichts und nennt die fehlende Datei als Warnung."""
    datei = _datei(tmp_path)
    vorher = datei.read_bytes()
    ohne = _hauptordner(tmp_path, mit_einstieg=False)
    p = _lauf(datei, hauptordner=ohne)
    assert p.returncode == 0, p.stderr
    assert datei.read_bytes() == vorher
    assert b"WARNUNG: Einstiegs-Skript fehlt" in p.stdout


def test_kaputtes_json_exit_2_ohne_schreiben(tmp_path):
    datei = tmp_path / "hooks.json"
    datei.write_text("{kaputt", encoding="utf-8")
    vorher = datei.read_bytes()
    p = _lauf(datei, "--schreiben")
    assert p.returncode == 2
    assert datei.read_bytes() == vorher
    assert not list(tmp_path.glob("hooks.json.ks-sicherung-*"))


# --- T6109 E1: fehlende Datei, benutzte Ordner, Werkzeug-Klon ---------------------------------------------

def _welt(tmp_path, monkeypatch):
    """Attrappen-Konto: Home und APPDATA unter tmp_path, Hauptordner = Werkzeug-Klon-Attrappe."""
    heim, appdata = tmp_path / "heim", tmp_path / "appdata"
    heim.mkdir()
    appdata.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(heim))
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("KS_CODEX_HAUPTORDNER", str(_hauptordner(tmp_path)))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "fremd"))
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    modul = _modul()
    assert modul.codex_dateien()[0][0] == heim / ".codex" / "hooks.json"   # Riegel vor jedem Schreiben
    assert tmp_path in modul.system_datei().parents
    return modul, heim / ".codex", appdata / "orca"


def _ordner(pfad, **dateien):
    pfad.mkdir(parents=True)
    for name, inhalt in dateien.items():
        (pfad / name.replace("_", ".")).write_text(inhalt, encoding="utf-8")
    return pfad


def test_einrichter_legt_fehlende_datei_an(tmp_path):
    datei = tmp_path / "neu" / "hooks.json"
    ordner = _hauptordner(tmp_path)
    p = _lauf(datei, hauptordner=ordner)
    assert p.returncode == 0 and not datei.exists(), p.stderr
    p = _lauf(datei, "--schreiben", hauptordner=ordner)
    assert p.returncode == 0, p.stderr
    assert _ziele(_gelesen(datei), "PreToolUse") == ["gate", "helferstart", "marke"]
    assert not list(datei.parent.glob("*sicherung*"))


@pytest.mark.parametrize("inhalt", ['{"GEHEIM": kaputt', '["GEHEIM"]', '{"hooks": {"Stop": "GEHEIM"}}'])
def test_einrichter_unlesbar_bleibt_abbruch_ohne_inhalt(tmp_path, inhalt):
    datei = tmp_path / "hooks.json"
    datei.write_text(inhalt, encoding="utf-8")
    p = _lauf(datei, "--schreiben")
    assert p.returncode == 2
    assert datei.read_text(encoding="utf-8") == inhalt
    ausgabe = p.stdout + p.stderr
    assert b"GEHEIM" not in ausgabe and b"line 1" not in ausgabe and b"Traceback" not in ausgabe


def test_sicherung_nur_neben_der_datei(tmp_path):
    datei = _datei(_ordner(tmp_path / "konto"))
    ordner = _hauptordner(tmp_path)
    assert _lauf(datei, "--schreiben", hauptordner=ordner).returncode == 0
    kopien = [p for p in tmp_path.rglob("*") if "ks-sicherung" in p.name]
    assert len(kopien) == 1 and kopien[0].parent == datei.parent


def test_zehn_befehle_unveraendert():
    """Die Freigabe in Codex haengt an Befehl, Filter, Zeitgrenze und Reihenfolge."""
    e = "X:/k/scripts/hooks/codex_user_einstieg.py"

    def h(ziel, **extra):
        return {"type": "command", "command": 'python "%s" %s' % (e, ziel), **extra}

    marke = {"type": "command", "timeout": 10,
             "command": 'python "X:/k/scripts/hooks/absender_marke_adapter.py" --werkzeug codex --bau-system'}
    assert _modul().ks_gruppen(e) == {
        "PreToolUse": [
            {"matcher": "^(Bash|apply_patch)$",
             "hooks": [h("gate", timeout=10, statusMessage="KS-Gate: Hauptordner-Schutz pruefen")]},
            {"matcher": "spawn_agent|Agent",
             "hooks": [h("helferstart", timeout=600, statusMessage="Helfer wartet auf Einlass (Last ab 80 %)")]},
            {"matcher": "^(Bash)$", "hooks": [marke]}],
        "SessionStart": [
            {"matcher": "startup|resume|clear|compact", "hooks": [h("wieder", timeout=15)]},
            {"matcher": "startup|resume|clear|fork", "hooks": [h("nachzug-start", timeout=10)]}],
        "UserPromptSubmit": [{"hooks": [h("nachzug"), h("nachzug-abruf", **{"async": True}),
                                        h("disziplin", timeout=5)]}],
        "Stop": [{"hooks": [h("nachzug-stop")]}, {"hooks": [h("nachzug-bericht", timeout=10)]},
                 {"hooks": [h("selbstanklage", timeout=10)]}]}


def test_ohne_aenderung_keine_sicherung(tmp_path):
    datei = _datei(tmp_path)
    ordner = _hauptordner(tmp_path)
    assert _lauf(datei, "--schreiben", hauptordner=ordner).returncode == 0
    for alt in list(tmp_path.glob("hooks.json.ks-sicherung-*")):
        alt.rename(tmp_path / "erster-lauf")
    vorher = (datei.read_bytes(), datei.stat().st_mtime_ns)
    p = _lauf(datei, "--schreiben", hauptordner=ordner)
    assert p.returncode == 0, p.stderr
    assert (datei.read_bytes(), datei.stat().st_mtime_ns) == vorher
    assert not list(tmp_path.glob("hooks.json.ks-sicherung-*"))


def test_codex_dateien_pflicht_und_benutzte_ordner(tmp_path, monkeypatch, capsys):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    lauf = _ordner(orca / "codex-runtime-home" / "home", config_toml="")
    konto = _ordner(orca / "codex-accounts" / "kennung-4711" / "home", hooks_json=MIT_KS)
    _ordner(codex, hooks_json=MIT_KS)
    assert modul.codex_dateien() == [(codex / "hooks.json", None), (lauf / "hooks.json", "Orca-Laufordner"),
                                     (konto / "hooks.json", "Orca-Profil")]
    for argumente in ([], ["--schreiben"], ["--schreiben"]):
        assert modul.main(argumente) == 0
    aus = capsys.readouterr()
    assert "Orca-Profil" in aus.out and "Orca-Laufordner" in aus.out
    assert "kennung-4711" not in aus.out + aus.err
    assert _ziele(_gelesen(modul.system_datei()), "PreToolUse") == ["gate", "helferstart", "marke"]
    for ziel in (codex, konto):
        assert _gelesen(ziel / "hooks.json") == {"hooks": {"Stop": [FREMD_STOP]}}
    assert not (lauf / "hooks.json").exists()


def test_leerer_orca_ordner_bleibt_unberuehrt(tmp_path, monkeypatch):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    leer = [_ordner(orca / "codex-runtime-home" / "home"),
            _ordner(orca / "codex-accounts" / "k" / "home", auth_json="{}")]
    assert modul.main(["--schreiben"]) == 0
    assert modul.system_datei().is_file() and not (codex / "hooks.json").exists()
    assert [sorted(p.name for p in o.iterdir()) for o in leer] == [[], ["auth.json"]]


def test_unlesbare_datei_haelt_andere_nicht_auf(tmp_path, monkeypatch, capsys):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    _ordner(codex, hooks_json="{kaputt")
    konto = _ordner(orca / "codex-accounts" / "kennung-4711" / "home", hooks_json=MIT_KS)
    assert modul.main(["--schreiben"]) == 2
    assert (codex / "hooks.json").read_text(encoding="utf-8") == "{kaputt"
    assert _gelesen(konto / "hooks.json") == {"hooks": {"Stop": [FREMD_STOP]}}
    aus = capsys.readouterr()
    assert "kennung-4711" not in aus.out + aus.err


def test_schreiben_nur_aus_werkzeug_klon(tmp_path):
    datei = _datei(tmp_path)
    vorher = datei.read_bytes()
    fremd = tmp_path / "papier"
    (fremd / "scripts" / "hooks").mkdir(parents=True)
    (fremd / "scripts" / "hooks" / "codex_user_einstieg.py").write_text("", encoding="utf-8")
    assert _lauf(datei, hauptordner=fremd).returncode == 0       # Trockenlauf bleibt ueberall erlaubt
    p = _lauf(datei, "--schreiben", hauptordner=fremd)
    assert p.returncode == 2 and datei.read_bytes() == vorher
    assert b'ks-bau/_haupt/scripts/codex_haken_einrichten.py" --schreiben' in p.stderr


def test_zweite_kopie_gleicher_ordnerform_ist_nicht_der_werkzeug_klon(tmp_path):
    datei = _datei(tmp_path)
    vorher = datei.read_bytes()
    kopie = _hauptordner(tmp_path / "anderswo")
    p = _lauf(datei, "--schreiben", hauptordner=kopie, fremd=tmp_path / "fremd")
    assert p.returncode == 2, p.stdout
    assert datei.read_bytes() == vorher
    assert not list(tmp_path.glob("hooks.json.ks-sicherung-*"))


def test_fremde_form_in_gruppe_ueberspringt_nur_diese_datei(tmp_path, monkeypatch, capsys):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    formen = ['{"hooks": {"Stop": [{"hooks": null}]}}', '{"hooks": {"Stop": [{"hooks": 1}]}}',
              '{"hooks": {"Stop": [{"hooks": ["GEHEIM"]}]}}', '{"hooks": {"Stop": ["GEHEIM"]}}']
    kaputt = [_ordner(codex, hooks_json=formen[0]) / "hooks.json"]
    for nummer, form in enumerate(formen[1:]):
        heim = orca / "codex-accounts" / ("a%d" % nummer) / "home"
        kaputt.append(_ordner(heim, hooks_json=form) / "hooks.json")
    gut = _ordner(orca / "codex-accounts" / "z" / "home", hooks_json=MIT_KS)
    assert modul.main(["--schreiben"]) == 2
    assert [p.read_text(encoding="utf-8") for p in kaputt] == formen
    assert _gelesen(gut / "hooks.json") == {"hooks": {"Stop": [FREMD_STOP]}}
    aus = capsys.readouterr()
    assert aus.err.count("unerwartete Form") == len(formen)
    assert "GEHEIM" not in aus.out + aus.err


# --- T6109 E1 Runde 3: Funde der Code-Durchsicht -----------------------------------------------------------

@pytest.mark.parametrize("leer", ["", "  "])
def test_leere_datei_angabe_bricht_ab(tmp_path, monkeypatch, capsys, leer):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    konto = _ordner(orca / "codex-accounts" / "k" / "home", config_toml="")
    assert modul.main(["--datei", leer, "--schreiben"]) == 2
    assert not (codex / "hooks.json").exists() and not (konto / "hooks.json").exists()
    assert not modul.system_datei().exists()
    assert capsys.readouterr().out == ""


def _sperre(monkeypatch, ziel):
    """`os.stat`/`os.listdir`/`os.scandir` scheitern fuer `ziel` und alles darunter."""
    sperre = os.path.normcase(str(ziel))
    for name in ("stat", "listdir", "scandir"):
        def huelle(pfad=".", *a, _echt=getattr(os, name), **kw):
            text = os.path.normcase(str(pfad))
            if text == sperre or text.startswith(sperre + os.sep):
                raise PermissionError(13, "gesperrt", str(pfad))
            return _echt(pfad, *a, **kw)
        monkeypatch.setattr(os, name, huelle)


@pytest.mark.parametrize("gesperrt", ["codex-accounts", "codex-accounts/kennung-4711/home"])
def test_gesperrter_orca_ordner_haelt_pflicht_datei_nicht_auf(tmp_path, monkeypatch, capsys, gesperrt):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    lauf = _ordner(orca / "codex-runtime-home" / "home", hooks_json=MIT_KS)
    _ordner(codex, hooks_json=MIT_KS)
    _ordner(orca / "codex-accounts" / "kennung-4711" / "home", config_toml="")
    with monkeypatch.context() as m:
        _sperre(m, orca.joinpath(*gesperrt.split("/")))
        code = modul.main(["--schreiben"])
    assert code == 2
    for ziel in (codex, lauf):
        assert _gelesen(ziel / "hooks.json") == {"hooks": {"Stop": [FREMD_STOP]}}
    aus = capsys.readouterr()
    assert "Orca-Profil (PermissionError)" in aus.err
    assert "kennung-4711" not in aus.out + aus.err


def test_sonderzeichen_halten_andere_dateien_nicht_auf(tmp_path, monkeypatch, capsys):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    inhalt = '{"fremd": "\\ud83d", "hooks": {"Stop": [%s]}}' % json.dumps(KS_GRUPPE)
    datei = _ordner(codex, hooks_json=inhalt) / "hooks.json"
    konto = _ordner(orca / "codex-accounts" / "k" / "home", hooks_json=MIT_KS)
    assert modul.main([]) == 0                                  # Diff trotz Surrogat
    assert modul.main(["--schreiben"]) == 2
    assert datei.read_text(encoding="utf-8") == inhalt
    assert not list(codex.glob("*sicherung*"))
    assert _gelesen(konto / "hooks.json") == {"hooks": {"Stop": [FREMD_STOP]}}
    assert "UnicodeEncodeError" in capsys.readouterr().err
    # Zeichen ausserhalb der Konsolen-Kodierung: der Diff erscheint mit Ersatzzeichen.
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    datei.write_text('{"fremd": "\u4e2d", "hooks": {}}', encoding="utf-8")
    p = _lauf(datei)
    assert p.returncode == 0, p.stderr
    assert b'"fremd": "?"' in p.stdout


@pytest.mark.parametrize("orca_ort", [False, True])
def test_fehlgeschlagenes_schreiben_nennt_sicherung_und_stellt_zurueck(tmp_path, monkeypatch, capsys, orca_ort):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    heim = orca / "codex-accounts" / "kennung-4711" / "home" if orca_ort else codex
    datei = _ordner(heim, hooks_json=MIT_KS) / "hooks.json"
    echt = modul.atomic_write_text

    def kaputt(pfad, text, **kw):
        if pfad != datei:
            return echt(pfad, text, **kw)
        pfad.rename(pfad.with_name("hooks.broken_20000101_000000.json"))
        raise IOError("korrupt")

    monkeypatch.setattr(modul, "atomic_write_text", kaputt)
    assert modul.main(["--schreiben"]) == 2
    assert datei.read_text(encoding="utf-8") == MIT_KS
    err = capsys.readouterr().err
    sicherung = next(heim.glob("hooks.json.ks-sicherung-*"))
    assert sicherung.name in err and "hooks.broken_20000101_000000.json" in err
    assert "zurueckgelegt" in err
    if orca_ort:
        assert "kennung-4711" not in err


# Ersetzt `test_werkzeug_klon_auch_ohne_ortsvariable` (T6109 E1 Runde 4): ohne `KS_SYSTEM_ORT` findet
# `codex_user_einstieg.py` den Hauptordner nicht, die eingetragenen Haken taeten dort nichts.
def test_schreiben_ohne_ortsvariable_bricht_ab(tmp_path, monkeypatch, capsys):
    haupt = tmp_path / "X"
    (haupt / ".git").mkdir(parents=True)
    klon = tmp_path / "X.fremd" / "ks-bau" / "_haupt"
    (klon / "scripts" / "hooks").mkdir(parents=True)
    (klon / "scripts" / "hooks" / "codex_user_einstieg.py").write_text("", encoding="utf-8")
    monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
    # Der Klon selbst ist bestimmbar: abbrechen darf allein die fehlende Variable.
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "X.fremd"))
    monkeypatch.setenv("KS_CODEX_HAUPTORDNER", str(klon))
    datei = _datei(tmp_path)
    vorher = datei.read_bytes()
    modul = _modul()
    assert modul.main(["--datei", str(datei)]) == 0                  # Trockenlauf bleibt erlaubt
    assert modul.main(["--datei", str(datei), "--schreiben"]) == 2
    assert datei.read_bytes() == vorher
    assert not list(tmp_path.glob("hooks.json.ks-sicherung-*"))
    assert "KS_SYSTEM_ORT" in capsys.readouterr().err


def test_trockenlauf_zeigt_keine_zeilen_aus_orca_dateien(tmp_path, monkeypatch, capsys):
    """Fremde Befehle in Orca-Dateien koennen Profilpfade mit Konto-Kennung tragen."""
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    fremd = json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": "python X:/codex-accounts/kennung-4711/fremd.py"}]}, KS_GRUPPE]}},
        indent=2)   # KS-Gruppe: auch in den Orca-Dateien steht eine Aenderung an
    _ordner(codex, hooks_json='{"hooks": {}}')
    _ordner(orca / "codex-runtime-home" / "home", hooks_json=fremd)
    _ordner(orca / "codex-accounts" / "kennung-4711" / "home", hooks_json=fremd)
    assert modul.main([]) == 0
    aus = capsys.readouterr()
    assert "kennung-4711" not in aus.out + aus.err
    assert aus.out.count("+++ ") == 1      # nur die System-Datei zeigt ihren Diff


def test_gesperrte_zieldatei_ist_nicht_fehlt(tmp_path, monkeypatch, capsys):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    datei = _ordner(codex, hooks_json='{"hooks": {}}') / "hooks.json"
    konto = _ordner(orca / "codex-accounts" / "k" / "home", hooks_json=MIT_KS)
    sperre = os.path.normcase(str(datei))
    with monkeypatch.context() as m:
        for name in ("stat", "lstat"):
            def huelle(pfad, *a, _echt=getattr(os, name), **kw):
                if os.path.normcase(str(pfad)) == sperre:
                    raise PermissionError(13, "gesperrt", str(pfad))
                return _echt(pfad, *a, **kw)
            m.setattr(os, name, huelle)
        # `lexists()` verschluckt jede Sperre (unter Windows zum Teil nativ, an `os.lstat` vorbei).
        echt_lexists = os.path.lexists
        m.setattr(os.path, "lexists",
                  lambda p: os.path.normcase(str(p)) != sperre and echt_lexists(p))
        assert modul.main(["--schreiben"]) == 2
    assert datei.read_text(encoding="utf-8") == '{"hooks": {}}'
    assert not list(codex.glob("*sicherung*"))
    assert _gelesen(konto / "hooks.json") == {"hooks": {"Stop": [FREMD_STOP]}}
    aus = capsys.readouterr()
    assert "nicht lesbar" in aus.err and "PermissionError" in aus.err
    assert "(fehlt)" not in aus.out.split("Schritt 2")[1].split("Orca-Profil")[0]


# --- T6109 E5: die System-Datei ist die Vorgabe ------------------------------------------------------------

def test_schutz_vorrichtung_greift(tmp_path):
    """Ohne Umbiegen zeigten beide Orte ins echte System bzw. Konto; der Test liest und schreibt nichts."""
    modul = _modul()
    assert tmp_path in modul.system_datei().parents
    for pfad, _gattung in modul.codex_dateien():
        assert tmp_path in pfad.parents


def test_system_ort_gleich_soll_datei():
    soll = json.loads((REPO / "config" / "rechner_soll.json").read_text(encoding="utf-8"))

    def zeilen(knoten):
        if isinstance(knoten, dict):
            if knoten.get("id") == "haken:codex":
                yield knoten
            knoten = list(knoten.values())
        if isinstance(knoten, list):
            for teil in knoten:
                yield from zeilen(teil)

    orte = [z["ort"] for z in zeilen(soll)]
    assert orte and set(orte) == {_modul().SYSTEM_DATEI}


def test_system_datei_zuerst_dann_benutzer_eintraege_weg(tmp_path, monkeypatch):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    _ordner(codex, hooks_json=MIT_KS)
    konto = _ordner(orca / "codex-accounts" / "k" / "home", hooks_json=MIT_KS)
    reihenfolge, echt = [], modul.atomic_write_text

    def merke(pfad, text, **kw):
        reihenfolge.append(pfad)
        return echt(pfad, text, **kw)

    monkeypatch.setattr(modul, "atomic_write_text", merke)
    assert modul.main(["--schreiben"]) == 0
    assert reihenfolge == [modul.system_datei(), codex / "hooks.json", konto / "hooks.json",
                           modul.system_datei().with_name("config.toml")]   # E9: Schritt 3 zuletzt
    assert _ziele(_gelesen(modul.system_datei()), "PreToolUse") == ["gate", "helferstart", "marke"]
    for heim in (codex, konto):
        assert _gelesen(heim / "hooks.json") == {"hooks": {"Stop": [FREMD_STOP]}}
        kopien = list(heim.glob("hooks.json.ks-sicherung-*"))
        assert len(kopien) == 1 and kopien[0].read_text(encoding="utf-8") == MIT_KS


@pytest.mark.parametrize("fall", ["schreibrecht", "nicht_geschrieben", "unlesbar", "ohne_ort"])
def test_system_fehlschlag_laesst_benutzer_eintraege(tmp_path, monkeypatch, capsys, fall):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    datei = _ordner(codex, hooks_json=MIT_KS) / "hooks.json"
    konto = _ordner(orca / "codex-accounts" / "k" / "home", hooks_json=MIT_KS) / "hooks.json"
    system = modul.system_datei()
    echt = modul.atomic_write_text

    def stoerung(pfad, text, **kw):
        if pfad != system:
            return echt(pfad, text, **kw)
        if fall == "schreibrecht":
            raise PermissionError(13, "gesperrt", str(pfad))
        return 0   # meldet Erfolg, schreibt aber nichts: erst das Nachlesen faellt darauf

    monkeypatch.setattr(modul, "atomic_write_text", stoerung)
    if fall == "unlesbar":
        system.parent.mkdir(parents=True)
        system.write_text("{kaputt", encoding="utf-8")
    elif fall == "ohne_ort":
        monkeypatch.setenv("ProgramData", "")
    assert modul.main(["--schreiben"]) == 2
    assert [p.read_text(encoding="utf-8") for p in (datei, konto)] == [MIT_KS, MIT_KS]
    assert not list(codex.glob("*sicherung*")) and not list(konto.parent.glob("*sicherung*"))
    err = capsys.readouterr().err
    assert "Abbruch" in err and "Traceback" not in err
    if fall == "schreibrecht":
        assert "Schreibrecht" in err and "Administrator" in err and "--schreiben" in err


def test_fehlende_benutzer_datei_wird_nicht_angelegt(tmp_path, monkeypatch):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    lauf = _ordner(orca / "codex-runtime-home" / "home", config_toml="")
    ohne_hooks = _ordner(orca / "codex-accounts" / "k" / "home", hooks_json='{"fremd":1}') / "hooks.json"
    assert modul.main(["--schreiben"]) == 0
    assert modul.system_datei().is_file()
    assert not codex.exists() and not (lauf / "hooks.json").exists()
    assert ohne_hooks.read_bytes() == b'{"fremd":1}'
    assert not list(ohne_hooks.parent.glob("*sicherung*"))


def test_schlusszeile_ohne_freigabe_bei_system_datei(tmp_path, monkeypatch, capsys):
    modul, _codex, _orca = _welt(tmp_path, monkeypatch)
    system = str(modul.system_datei())
    for argumente in ([], ["--schreiben"], ["--datei", system], ["--datei", system, "--schreiben"]):
        assert modul.main(argumente) == 0
        assert "ueber /hooks" not in capsys.readouterr().out, argumente
    assert modul.main(["--datei", str(tmp_path / "andere.json")]) == 0
    assert "ueber /hooks" in capsys.readouterr().out


def test_trockenlauf_ohne_diff_nennt_noetige_aenderung(tmp_path, monkeypatch, capsys):
    modul, codex, orca = _welt(tmp_path, monkeypatch)
    datei = _ordner(codex, hooks_json=MIT_KS) / "hooks.json"
    konto = _ordner(orca / "codex-accounts" / "k" / "home", hooks_json=MIT_KS) / "hooks.json"
    assert modul.main(["--ohne-diff"]) == 0
    erster, rest = capsys.readouterr().out.split("Schritt 2")
    zweiter, dritter = rest.split("Schritt 3")
    assert erster.count("Aenderung noetig") == 1 and zweiter.count("Aenderung noetig") == 2
    assert dritter.count("Aenderung noetig") == 1 and "+++ " not in dritter
    assert "KS-Gruppen an Position" not in zweiter and "+++ " not in erster + zweiter
    assert not modul.system_datei().exists()
    assert [p.read_text(encoding="utf-8") for p in (datei, konto)] == [MIT_KS, MIT_KS]
    assert modul.main(["--schreiben"]) == 0
    capsys.readouterr()
    assert modul.main(["--ohne-diff"]) == 0
    aus = capsys.readouterr().out
    assert "Aenderung noetig" not in aus and aus.count("Keine Aenderung") == 4
    assert "stehen bereits so" not in aus.split("Schritt 2")[1]


# --- T6109 E5 Runde 2: Funde der Code-Durchsicht -----------------------------------------------------------

def test_hinweis_freigabe_wenn_fremde_haken_ruecken(tmp_path, monkeypatch, capsys):
    modul, codex, _orca = _welt(tmp_path, monkeypatch)
    datei = _ordner(codex, hooks_json=MIT_KS) / "hooks.json"      # KS-Gruppe VOR der fremden: sie rueckt
    assert modul.main([]) == 0
    letzte = capsys.readouterr().out.strip().splitlines()[-1]
    assert "wuerden" in letzte and "/hooks" in letzte and "Stelle" in letzte
    assert modul.main(["--schreiben"]) == 0
    letzte = capsys.readouterr().out.strip().splitlines()[-1]
    assert "wuerden" not in letzte and "/hooks" in letzte and "Stelle" in letzte
    # Gemischte Gruppe: der fremde Haken rueckt innerhalb seiner Gruppe.
    gemischt = {"hooks": KS_GRUPPE["hooks"] + FREMD_STOP["hooks"]}
    datei.write_text(json.dumps({"hooks": {"Stop": [gemischt]}}), encoding="utf-8")
    assert modul.main([]) == 0
    assert "ueber /hooks" in capsys.readouterr().out     # nicht nur "/hooks": der Diff nennt scripts/hooks/
    # KS-Gruppe HINTER der fremden: keine Stelle aendert sich, kein Hinweis.
    datei.write_text(json.dumps({"hooks": {"Stop": [FREMD_STOP, KS_GRUPPE]}}), encoding="utf-8")
    for argumente in ([], ["--schreiben"]):
        assert modul.main(argumente) == 0
        assert "ueber /hooks" not in capsys.readouterr().out, argumente


def test_administrator_aufruf_nur_fuer_system_datei(tmp_path, monkeypatch, capsys):
    modul, codex, _orca = _welt(tmp_path, monkeypatch)
    datei = _ordner(codex, hooks_json=MIT_KS) / "hooks.json"
    system = modul.system_datei()
    echt = modul.atomic_write_text

    def ohne_recht(pfad, text, **kw):
        if pfad == system:
            raise PermissionError(13, "gesperrt", str(pfad))
        return echt(pfad, text, **kw)

    with monkeypatch.context() as m:
        m.setattr(modul, "atomic_write_text", ohne_recht)
        assert modul.main(["--schreiben"]) == 2
    zeilen = [z for z in capsys.readouterr().err.splitlines() if z.startswith('python "')]
    assert len(zeilen) == 2
    admin = 'codex_haken_einrichten.py" --datei "%s" --schreiben' % str(system).replace("\\", "/")
    assert zeilen[0].endswith(admin)
    assert zeilen[1].endswith('codex_haken_einrichten.py" --schreiben')
    assert datei.read_text(encoding="utf-8") == MIT_KS

    # Erster Aufruf (Administrator): nur die System-Datei, keine Benutzer-Datei.
    assert modul.main(["--datei", str(system), "--schreiben"]) == 0
    assert datei.read_text(encoding="utf-8") == MIT_KS
    # E9: auch die config.toml traegt der Administrator ein; Schritt 3 hat dann nichts zu schreiben.
    system.with_name("config.toml").write_text(FENSTER_TEXT, encoding="utf-8")
    vorher = (system.read_bytes(), system.stat().st_mtime_ns, sorted(os.listdir(system.parent)))
    # Zweiter Aufruf ohne Schreibrecht: die System-Datei wird nur gelesen, Schritt 2 laeuft.
    monkeypatch.setattr(modul, "atomic_write_text", ohne_recht)
    assert modul.main(["--schreiben"]) == 0
    assert (system.read_bytes(), system.stat().st_mtime_ns, sorted(os.listdir(system.parent))) == vorher
    assert _gelesen(datei) == {"hooks": {"Stop": [FREMD_STOP]}}


def test_ohne_schreibrecht_kein_haenger(tmp_path, monkeypatch, capsys):
    """`tempfile.mkstemp()` wiederholt unter Windows einen PermissionError bis TMP_MAX: die eigene Probe
    muss vorher abbrechen."""
    modul, codex, _orca = _welt(tmp_path, monkeypatch)
    datei = _ordner(codex, hooks_json=MIT_KS) / "hooks.json"
    system = modul.system_datei()
    _ordner(system.parent, hooks_json='{"hooks": {}}')
    gerufen = []
    monkeypatch.setattr(modul, "atomic_write_text", lambda *a, **kw: gerufen.append(a))

    def gesperrt(pfad, modus="r", *a, **kw):
        if "x" in modus and Path(pfad).parent == system.parent:
            raise PermissionError(13, "gesperrt", str(pfad))
        return open(pfad, modus, *a, **kw)

    monkeypatch.setattr(modul, "open", gesperrt, raising=False)
    assert modul.main(["--schreiben"]) == 2
    assert gerufen == []
    assert os.listdir(system.parent) == ["hooks.json"]          # weder Sicherung noch Probe-Rest
    assert datei.read_text(encoding="utf-8") == MIT_KS
    err = capsys.readouterr().err
    assert "PermissionError" in err and "Administrator" in err


# --- T6109 E9: Codex-Fenstergroesse in der System-config.toml ----------------------------------------------

FENSTER_TEXT = "model_context_window = 1000000\nmodel_auto_compact_token_limit = 850000\n"


def _fenster_welt(tmp_path, monkeypatch, inhalt=None):
    """(modul, codex-Ordner, config.toml der System-Ebene); `inhalt` als Bytes vorab."""
    modul, codex, _orca = _welt(tmp_path, monkeypatch)
    ziel = modul.system_datei().with_name("config.toml")
    if inhalt is not None:
        ziel.parent.mkdir(parents=True)
        ziel.write_bytes(inhalt)
    return modul, codex, ziel


def _kopien(ziel):
    return sorted(ziel.parent.glob("config.toml.ks-sicherung-*"))


def test_fenster_einrichter_legt_fehlende_datei_an(tmp_path, monkeypatch):
    modul, codex, ziel = _fenster_welt(tmp_path, monkeypatch)
    assert modul.main(["--schreiben"]) == 0
    assert ziel.read_bytes() == FENSTER_TEXT.encode()
    assert not _kopien(ziel) and not (codex / "config.toml").exists()


def test_fenster_fremde_tabelle_bleibt(tmp_path, monkeypatch):
    alt = b'\xef\xbb\xbf[x]\r\na = "b"\r\n'
    modul, _codex, ziel = _fenster_welt(tmp_path, monkeypatch, alt)
    assert modul.main(["--schreiben"]) == 0
    neu = FENSTER_TEXT.replace("\n", "\r\n").encode()
    assert ziel.read_bytes() == b"\xef\xbb\xbf" + neu + alt[3:]
    assert len(_kopien(ziel)) == 1 and _kopien(ziel)[0].read_bytes() == alt


def test_fenster_zweiter_lauf_aendert_nichts(tmp_path, monkeypatch, capsys):
    modul, _codex, ziel = _fenster_welt(tmp_path, monkeypatch, b"[x]\na = 1\n")
    assert modul.main(["--schreiben"]) == 0
    vorher = (ziel.read_bytes(), ziel.stat().st_mtime_ns, sorted(os.listdir(ziel.parent)))
    capsys.readouterr()
    assert modul.main(["--schreiben"]) == 0
    assert (ziel.read_bytes(), ziel.stat().st_mtime_ns, sorted(os.listdir(ziel.parent))) == vorher
    assert "Keine Aenderung" in capsys.readouterr().out.split("Schritt 3")[1]


def test_fenster_abweichende_zeile_ersetzt_sonst_abbruch(tmp_path, monkeypatch, capsys):
    alt = (b"# kopf\nmodel_context_window  =  300_000  # alt\nmodel_auto_compact_token_limit = 850000\n"
           b"[x]\nmodel_context_window = 7\n")
    modul, _codex, ziel = _fenster_welt(tmp_path, monkeypatch, alt)
    assert modul.main(["--schreiben"]) == 0
    assert ziel.read_bytes() == alt.replace(b"300_000", b"1000000")
    for unpassend in (b'model_context_window = "GEHEIM"\n', b'"model_context_window" = 5\n',
                      b"model_context_window = 1.0\n", b"model_context_window = true\n",
                      b'a = """\nmodel_context_window = 5\n"""\nmodel_context_window = 5 \n"b" = 1\n'
                      b'"model_auto_compact_token_limit" = 5\n'):
        ziel.write_bytes(unpassend)
        kopien = _kopien(ziel)
        capsys.readouterr()
        assert modul.main(["--schreiben"]) == 2, unpassend
        assert ziel.read_bytes() == unpassend and _kopien(ziel) == kopien
        aus = capsys.readouterr()
        assert "GEHEIM" not in aus.out + aus.err and "Abbruch" in aus.err


def test_fenster_ohne_schreibrecht_anleitung_ersetzt_statt_doppelt(tmp_path, monkeypatch, capsys):
    # Faengt: die Anleitung "Zeilen eintragen" erzeugt bei vorhandenem Schluessel ein doppeltes TOML.
    alt = b"model_context_window = 300000\n"
    modul, _codex, ziel = _fenster_welt(tmp_path, monkeypatch, alt)
    echt = modul.atomic_write_text

    def ohne_recht(pfad, text, **kw):
        if pfad == ziel:
            raise PermissionError(13, "gesperrt", str(pfad))
        return echt(pfad, text, **kw)

    monkeypatch.setattr(modul, "atomic_write_text", ohne_recht)
    assert modul.main(["--schreiben"]) == 2
    err = capsys.readouterr().err
    assert "Administrator" in err and FENSTER_TEXT in err
    assert "nur die Zahl ersetzen" in err and "nur fehlende Zeilen" in err
    assert ziel.read_bytes() == alt


@pytest.mark.parametrize("inhalt", [b'x = "GEHEIM', FENSTER_TEXT.encode("utf-16")])
def test_fenster_unlesbar_bleibt_unberuehrt(tmp_path, monkeypatch, capsys, inhalt):
    modul, _codex, ziel = _fenster_welt(tmp_path, monkeypatch, inhalt)
    assert modul.main(["--schreiben"]) == 2
    assert ziel.read_bytes() == inhalt and not _kopien(ziel)
    aus = capsys.readouterr()
    assert "Abbruch" in aus.err and "GEHEIM" not in aus.out + aus.err and "Traceback" not in aus.err


@pytest.mark.parametrize("argumente", [[], ["--ohne-diff"]])
def test_fenster_trockenlauf_schreibt_und_zeigt_nichts(tmp_path, monkeypatch, capsys, argumente):
    alt = b'model_context_window = 5\nfremd = "GEHEIM"\n'
    modul, codex, ziel = _fenster_welt(tmp_path, monkeypatch, alt)
    benutzer = _ordner(codex, config_toml="model_context_window = 5\n") / "config.toml"
    vorher = benutzer.read_bytes()
    assert modul.main(argumente) == 0
    aus = capsys.readouterr().out
    assert "Aenderung noetig" in aus.split("Schritt 3")[1]
    assert "GEHEIM" not in aus and "fremd =" not in aus and "model_context_window = 5" not in aus
    assert ziel.read_bytes() == alt and not _kopien(ziel)
    assert modul.main(["--schreiben"]) == 0
    assert benutzer.read_bytes() == vorher and sorted(os.listdir(codex)) == ["config.toml"]


def test_fenster_ort_und_werte_aus_soll_datei(tmp_path, monkeypatch):
    soll = json.loads((REPO / "config" / "rechner_soll.json").read_text(encoding="utf-8"))
    zeilen = [z for z in soll["schichten"]["verbund"]["einstellungen"]
              if z["id"] in ("einstellung:model_context_window", "einstellung:model_auto_compact_token_limit")]
    modul, _codex, ziel = _fenster_welt(tmp_path, monkeypatch)
    assert len(zeilen) == 2 and {z["ort"] for z in zeilen} == {modul.SYSTEM_EINSTELLUNGEN}
    assert modul.main(["--schreiben"]) == 0
    assert ziel.read_text(encoding="utf-8") == "".join(
        "%s = %d\n" % (z["id"].split(":")[1], z["soll"]) for z in zeilen)
    # andere Soll-Zahlen werden uebernommen; fehlende oder keine Ganzzahlen: nichts schreiben
    ersatz = tmp_path / "soll.json"
    monkeypatch.setattr(modul, "SOLL_DATEI", ersatz)
    for zeile, zahl in zip(zeilen, (11, 7)):
        zeile["soll"] = zahl
    soll["schichten"]["verbund"]["einstellungen"] = zeilen
    ersatz.write_text(json.dumps(soll), encoding="utf-8")
    assert modul.main(["--schreiben"]) == 0
    assert ziel.read_text(encoding="utf-8") == "model_context_window = 11\nmodel_auto_compact_token_limit = 7\n"
    vorher = ziel.read_bytes()
    zeilen[0]["soll"] = "11"
    ersatz.write_text(json.dumps(soll), encoding="utf-8")
    assert modul.main(["--schreiben"]) == 2 and ziel.read_bytes() == vorher
    # eine einzelne Zeile oder eine unlesbare Soll-Datei bleibt ein Abbruch; gar keine Zeile ist seit
    # Audit 8ddd4863a931 Exit 0 statt 2 (test_fenster_ohne_soll_zeilen_kein_fehler)
    zeilen[0]["soll"] = 11
    soll["schichten"]["verbund"]["einstellungen"] = zeilen[:1]
    ersatz.write_text(json.dumps(soll), encoding="utf-8")
    assert modul.main(["--schreiben"]) == 2 and ziel.read_bytes() == vorher
    ersatz.write_text("{kaputt", encoding="utf-8")
    assert modul.main(["--schreiben"]) == 2 and ziel.read_bytes() == vorher


def test_fenster_ohne_soll_zeilen_kein_fehler(tmp_path, monkeypatch, capsys):
    # Faengt: Installation ohne Fenster-Vorgabe (neutraler Export) endet immer mit Exit 2.
    modul, _codex, ziel = _fenster_welt(tmp_path, monkeypatch)
    ersatz = tmp_path / "soll.json"
    ersatz.write_text(json.dumps({"schichten": {"verbund": {}}}), encoding="utf-8")
    monkeypatch.setattr(modul, "SOLL_DATEI", ersatz)
    assert modul.main(["--schreiben"]) == 0
    assert not ziel.exists()
    aus = capsys.readouterr()
    assert "keine Fensterwerte vorgegeben" in aus.out.split("Schritt 3")[1] and "Abbruch" not in aus.err


# --- T6109 E4: Ziel `disziplin` --------------------------------------------------------------------------

def test_disziplin_in_vorhandener_gruppe_verschiebt_nichts(tmp_path):
    # Faengt: `disziplin` als eigene Gruppe oder vor den vorhandenen Haken: Stellen und Freigaben verrutschen.
    e = "X:/k/scripts/hooks/codex_user_einstieg.py"
    (gruppe,) = _modul().ks_gruppen(e)["UserPromptSubmit"]
    assert gruppe["hooks"][2:] == [{"type": "command", "command": 'python "%s" disziplin' % e, "timeout": 5}]
    ordner = _hauptordner(tmp_path)
    alt = _modul().ks_gruppen(ordner.as_posix() + "/scripts/hooks/codex_user_einstieg.py")
    del alt["UserPromptSubmit"][0]["hooks"][2]
    alt["UserPromptSubmit"].append(ORCA_SCHRAG)
    datei = _datei(tmp_path, {"hooks": alt})
    assert _lauf(datei, "--schreiben", hauptordner=ordner).returncode == 0
    neu = _gelesen(datei)["hooks"]
    assert neu["UserPromptSubmit"][0]["hooks"].pop(2)["command"].endswith(" disziplin")
    assert neu == alt


def test_einstieg_disziplin_direkt_python():
    # Faengt: Ziel fehlt, laeuft ueber bash, oder der Einstieg liefert die Titel nicht.
    from importlib import util

    einstieg_pfad = REPO / "scripts" / "hooks" / "codex_user_einstieg.py"
    spec = util.spec_from_file_location("codex_user_einstieg", einstieg_pfad)
    einstieg = util.module_from_spec(spec)
    spec.loader.exec_module(einstieg)
    assert einstieg.ZIELE.get("disziplin") == ("python", "scripts/hooks/disziplin_melder.py", ())
    env = {k: v for k, v in os.environ.items() if k != "KS_SELBSTLAUF_STILL"}
    p = subprocess.run([sys.executable, str(einstieg_pfad), "disziplin"], cwd=str(REPO), env=env,
                       input=json.dumps({"cwd": str(REPO), "prompt": "Frage"}).encode("utf-8"),
                       capture_output=True, timeout=60, creationflags=FLAGS)
    assert p.returncode == 0, p.stderr
    assert "DISZIPLIN-KERN" in json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]
