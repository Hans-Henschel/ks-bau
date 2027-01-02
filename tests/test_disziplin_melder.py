"""T6109 E1 - Regel-Melder `scripts/hooks/disziplin_melder.py`."""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
QUELLE = REPO / "regeln" / "disziplin_kern_titel.txt"


@pytest.fixture
def melder(monkeypatch):
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    spec = importlib.util.spec_from_file_location("disziplin_melder",
                                                  REPO / "scripts" / "hooks" / "disziplin_melder.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _lauf(modul, monkeypatch, capsys, roh=b'{"prompt": "Frage"}'):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(roh), encoding="utf-8"))
    assert modul.main() == 0
    return capsys.readouterr()


def _block(aus):
    daten = json.loads(aus.out)
    assert daten["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    return daten["hookSpecificOutput"]["additionalContext"]


def test_melder_gibt_titeldatei_wortgleich_aus(melder, monkeypatch, capsys):
    soll = [z for z in QUELLE.read_text(encoding="utf-8").splitlines()
            if z.strip() and not z.startswith("#")]
    assert melder.TITEL_DATEI == QUELLE
    zeilen = _block(_lauf(melder, monkeypatch, capsys)).splitlines()
    assert zeilen[0] == "DISZIPLIN-KERN (Reaktivierung; verbindlich: AGENTS.md):"
    assert zeilen[1:] == soll


def test_melder_ohne_feste_zahl(melder, monkeypatch, capsys, tmp_path):
    kurz = tmp_path / "titel.txt"
    kurz.write_text("# Kopf\n1. EINS\n\n2. ZWEI\n3. DREI\n", encoding="utf-8")
    monkeypatch.setattr(melder, "TITEL_DATEI", kurz)
    assert _block(_lauf(melder, monkeypatch, capsys)).splitlines()[1:] == ["1. EINS", "2. ZWEI", "3. DREI"]


def test_melder_still_bei_ereignis_und_kindlauf(melder, monkeypatch, capsys):
    for text in ("<task-notification>\nx", '  <agent-message from="h">x'):
        aus = _lauf(melder, monkeypatch, capsys, json.dumps({"prompt": text}).encode())
        assert aus.out == "", text
    assert _block(_lauf(melder, monkeypatch, capsys, b"{kaputt"))   # im Zweifel einspielen
    monkeypatch.setenv("KS_SELBSTLAUF_STILL", "1")
    assert _lauf(melder, monkeypatch, capsys).out == ""


def test_melder_fehler_ist_leeres_objekt(melder, monkeypatch, capsys, tmp_path):
    kaputt = tmp_path / "titel.txt"
    kaputt.write_text("GEHEIMER-INHALT\n", encoding="utf-8")
    for quelle, typ in ((kaputt, "ValueError"), (tmp_path / "fehlt.txt", "FileNotFoundError")):
        monkeypatch.setattr(melder, "TITEL_DATEI", quelle)
        aus = _lauf(melder, monkeypatch, capsys)
        assert aus.out == "{}\n"
        assert aus.err == "disziplin_melder: Ausfall (%s)\n" % typ


def test_melder_setzt_keinen_titel(melder, monkeypatch, capsys):
    daten = json.loads(_lauf(melder, monkeypatch, capsys).out)
    assert set(daten) == {"hookSpecificOutput"}
    assert set(daten["hookSpecificOutput"]) == {"hookEventName", "additionalContext"}


# T6109 E4: Projekt-Eintrag und Anlasser `disziplin_melder.sh`. Echte bash, alle Ordner unter tmp_path.
PROJEKT_ZEILE = (
    'f="$KS_SYSTEM_ORT/ks-bau/_haupt/scripts/hooks/disziplin_melder.sh"; '
    '[ -f "$f" ] || f="$KS_SYSTEM_ORT/Bau_System.fremd/ks-bau/_haupt/scripts/hooks/disziplin_melder.sh"; '
    '[ -f "$f" ] || f="$CLAUDE_PROJECT_DIR/scripts/hooks/disziplin_melder.sh"; [ ! -f "$f" ] || bash "$f"')


def _projekt_eintraege():
    daten = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))
    return [(ereignis, g, h, haken) for ereignis, gruppen in daten["hooks"].items()
            for g, gruppe in enumerate(gruppen) for h, haken in enumerate(gruppe["hooks"])
            if "disziplin_melder" in haken["command"]]


def _sh(argumente, cwd, spur=False, **umgebung):
    spec = importlib.util.spec_from_file_location("codex_user_einstieg",
                                                  REPO / "scripts" / "hooks" / "codex_user_einstieg.py")
    einstieg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(einstieg)
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("CLAUDE_PROJECT_DIR", "KS_SYSTEM_ORT", "KS_SELBSTLAUF_STILL")}
    env.update(umgebung)
    p = subprocess.run([einstieg._bash(), *argumente], cwd=str(cwd), env=env, input=b'{"prompt": "Frage"}',
                       capture_output=True, timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    assert p.returncode == 0, p.stderr
    return (p.stderr if spur else p.stdout).decode("utf-8", errors="replace")


def _regel_ordner(ordner, titel, skripte=False):
    (ordner / "regeln").mkdir(parents=True)
    (ordner / "regeln" / "disziplin_kern_titel.txt").write_text(titel + "\n", encoding="utf-8")
    if skripte:
        (ordner / "scripts" / "hooks").mkdir(parents=True)
        for name in ("disziplin_melder.sh", "disziplin_melder.py"):
            shutil.copy(REPO / "scripts" / "hooks" / name, ordner / "scripts" / "hooks" / name)
    return ordner


def test_projekt_eintrag_disziplin_genau_einmal():
    # Faengt: Eintrag fehlt, steht doppelt, an anderer Stelle oder mit anderem Wortlaut / anderer Zeitgrenze.
    funde = _projekt_eintraege()
    assert [f[:3] for f in funde] == [("UserPromptSubmit", 0, 2)]
    assert funde[0][3] == {"type": "command", "command": PROJEKT_ZEILE, "timeout": 5}


def test_anlasser_findet_skript_neben_sich(tmp_path):
    # Faengt: der Skript-Ort haengt an CLAUDE_PROJECT_DIR; Unterordner oder Backslash-Pfad bleiben stumm.
    quelle = _regel_ordner(tmp_path / "quelle", "1. AUS-DER-QUELLE", skripte=True)
    projekt = _regel_ordner(tmp_path / "projekt", "1. AUS-DEM-PROJEKT")
    unten = projekt / "a" / "b"
    unten.mkdir(parents=True)
    anlasser = str(quelle / "scripts" / "hooks" / "disziplin_melder.sh")
    for start in (projekt, unten):
        aus = _sh([anlasser], tmp_path, CLAUDE_PROJECT_DIR=str(start))
        assert "AUS-DER-QUELLE" in aus, start
    assert "AUS-DER-QUELLE" in _sh([anlasser.replace("\\", "/")], unten)   # ohne Variable: laufender Ordner


def test_anlasser_still_im_fremden_projekt(tmp_path):
    # Faengt: der Melder spricht in einem Ordner ohne eigene Regel-Titel (fremdes Projekt).
    quelle = _regel_ordner(tmp_path / "quelle", "1. AUS-DER-QUELLE", skripte=True)
    fremd = tmp_path / "fremd" / "tief"
    fremd.mkdir(parents=True)
    anlasser = (quelle / "scripts" / "hooks" / "disziplin_melder.sh").as_posix()
    assert _sh([anlasser], fremd) == ""
    assert _sh([anlasser], tmp_path, CLAUDE_PROJECT_DIR=str(fremd)) == ""
    assert _sh([anlasser], tmp_path, CLAUDE_PROJECT_DIR=str(tmp_path / "gibt-es-nicht")) == ""
    # Die Suche prueft zuletzt die Wurzel selbst (bash-Spur; dort darf kein Test eine Datei anlegen) und endet.
    assert " -f /regeln/disziplin_kern_titel.txt" in _sh(["-x", anlasser], fremd, spur=True)


def test_projekt_zeile_ohne_variable_und_ohne_skript_exit_0(tmp_path):
    # Faengt: die Zeile aus der Projekt-Datei scheitert ohne KS_SYSTEM_ORT / ohne Skript, oder Klon-Vorrang
    # und Rueckfall auf den Projekt-Ordner greifen nicht.
    zeile = _projekt_eintraege()[0][3]["command"]
    leer = tmp_path / "leer"
    leer.mkdir()
    assert _sh(["-c", zeile], leer) == ""
    assert _sh(["-c", zeile], leer, CLAUDE_PROJECT_DIR=leer.as_posix()) == ""
    projekt = _regel_ordner(tmp_path / "projekt", "1. AUS-DEM-PROJEKT", skripte=True)
    assert "AUS-DEM-PROJEKT" in _sh(["-c", zeile], leer, CLAUDE_PROJECT_DIR=projekt.as_posix())
    _regel_ordner(tmp_path / "ort" / "Bau_System.fremd" / "ks-bau" / "_haupt", "1. AUS-DEM-KLON", skripte=True)
    aus = _sh(["-c", zeile], leer, CLAUDE_PROJECT_DIR=projekt.as_posix(), KS_SYSTEM_ORT=str(tmp_path / "ort"))
    # Skript aus dem Klon, Titel-Datei neben dem Skript.
    assert "AUS-DEM-KLON" in aus and "AUS-DEM-PROJEKT" not in aus


def test_feste_zeile_neuer_ort_zuerst_dann_alter(tmp_path):
    # Faengt: die Zeile kennt nur einen Klon-Ort, nimmt bei beiden den alten, oder scheitert ohne jedes Skript.
    zeile = _projekt_eintraege()[0][3]["command"]
    leer = tmp_path / "leer"
    leer.mkdir()
    projekt = _regel_ordner(tmp_path / "projekt", "1. AUS-DEM-PROJEKT", skripte=True)
    neu, alt = ("ks-bau", "_haupt"), ("Bau_System.fremd", "ks-bau", "_haupt")
    for name, orte, soll in (("neu", (neu,), "AUS-NEU"), ("alt", (alt,), "AUS-ALT"),
                             ("beide", (neu, alt), "AUS-NEU"), ("keiner", (), "AUS-DEM-PROJEKT")):
        ort = tmp_path / name
        ort.mkdir()
        for teile in orte:
            _regel_ordner(ort.joinpath(*teile), "1. AUS-NEU" if teile == neu else "1. AUS-ALT", skripte=True)
        aus = _sh(["-c", zeile], leer, CLAUDE_PROJECT_DIR=projekt.as_posix(), KS_SYSTEM_ORT=str(ort))
        assert soll in aus and aus.count("1. AUS-") == 1, (name, aus)
    nichts = tmp_path / "nichts"
    nichts.mkdir()
    assert _sh(["-c", zeile], leer, CLAUDE_PROJECT_DIR=leer.as_posix(), KS_SYSTEM_ORT=str(nichts)) == ""
