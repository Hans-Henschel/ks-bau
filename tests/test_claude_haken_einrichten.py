# -*- coding: utf-8 -*-
"""T6109 E4 - Einrichter `scripts/claude_haken_einrichten.py` (persoenliche Claude-Datei).

Alle Benutzer-Ordner liegen unter `tmp_path` (Vorrichtung `_konto`); die Projekt-Datei wird nur gelesen.
"""
import importlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROFIL = "kennung-GEHEIM"


@pytest.fixture(autouse=True)
def _konto(tmp_path, monkeypatch):
    for name, teil in (("USERPROFILE", "heim"), ("HOME", "heim"), ("APPDATA", "appdata"),
                       ("ProgramData", "programdata")):
        ordner = tmp_path / teil
        ordner.mkdir(exist_ok=True)
        monkeypatch.setenv(name, str(ordner))


def _modul():
    sys.path.insert(0, str(REPO / "scripts"))
    try:
        return importlib.import_module("claude_haken_einrichten")
    finally:
        sys.path.remove(str(REPO / "scripts"))


def _projekt_eintrag():
    daten = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))
    (eintrag,) = [h for g in daten["hooks"]["UserPromptSubmit"] for h in g["hooks"]
                  if "disziplin_melder" in h["command"]]
    return eintrag


def _benutzer(tmp_path):
    return tmp_path / "heim" / ".claude" / "settings.json"


def _profil(tmp_path, name, inhalt=None):
    heim = tmp_path / "appdata" / "orca" / "claude-profiles" / name / "home"
    heim.mkdir(parents=True)
    if inhalt is not None:
        (heim / "settings.json").write_text(inhalt, encoding="utf-8")
    return heim / "settings.json"


def _lies(pfad):
    return json.loads(pfad.read_text(encoding="utf-8"))


def _kopien(tmp_path):
    return sorted(tmp_path.rglob("*ks-sicherung*"))


def test_einrichter_schreibt_dieselbe_zeile_wie_projekt(tmp_path):
    # Faengt: der Einrichter wiederholt die Zeile selbst und laeuft vom Projekt-Eintrag weg (zwei Laeufe).
    assert _modul().main(["--schreiben"]) == 0
    assert _lies(_benutzer(tmp_path)) == {"hooks": {"UserPromptSubmit": [{"hooks": [_projekt_eintrag()]}]}}


def test_claude_einrichter_trockenlauf_und_zweiter_lauf(tmp_path, capsys):
    # Faengt: Trockenlauf schreibt; Schreiben ohne Sicherungskopie; zweiter Lauf aendert oder sichert erneut.
    datei = _benutzer(tmp_path)
    datei.parent.mkdir()
    datei.write_text('{"model": "m"}', encoding="utf-8")
    assert _modul().main([]) == 0
    assert datei.read_text(encoding="utf-8") == '{"model": "m"}' and _kopien(tmp_path) == []
    assert "Trockenlauf" in capsys.readouterr().out
    assert _modul().main(["--schreiben"]) == 0
    (kopie,) = _kopien(tmp_path)
    assert kopie.parent == datei.parent and kopie.read_text(encoding="utf-8") == '{"model": "m"}'
    vorher = (datei.read_bytes(), datei.stat().st_mtime_ns)
    assert _modul().main(["--schreiben"]) == 0
    assert (datei.read_bytes(), datei.stat().st_mtime_ns) == vorher and _kopien(tmp_path) == [kopie]


def test_claude_einrichter_je_profil_datei(tmp_path):
    # Faengt: nur die Benutzer-Datei wird versorgt (ein Profil bleibt leer) oder ein Profil ohne
    # Einstellungs-Datei bekommt eine.
    erstes, zweites = _profil(tmp_path, "a", "{}"), _profil(tmp_path, "b", "{}")
    ohne = _profil(tmp_path, "c")
    assert _modul().main(["--schreiben"]) == 0
    for datei in (_benutzer(tmp_path), erstes, zweites):
        assert _lies(datei)["hooks"]["UserPromptSubmit"] == [{"hooks": [_projekt_eintrag()]}], datei
    assert not ohne.exists()


def test_claude_einrichter_fremdes_bleibt_und_kein_inhalt(tmp_path, capsys, monkeypatch):
    # Faengt: fremde Eintraege gehen verloren oder ruecken; alte Fassungen bleiben stehen; unlesbare Datei wird
    # ueberschrieben oder haelt die anderen auf; Ausgabe nennt Inhalt, Profil-Kennung oder Pfad.
    eintrag = _projekt_eintrag()
    orca = {"hooks": [{"type": "command", "command": "C:/x/orca/agent-hooks/claude-hook.cmd GEHEIM"}]}
    alt = {"type": "command", "command": 'bash "x/scripts/hooks/disziplin_melder.sh"'}
    regel = {"type": "command", "command": "bash GEHEIM-alter-regel-haken.sh"}
    datei = _benutzer(tmp_path)
    datei.parent.mkdir()
    datei.write_text(json.dumps({"env": {"A": "GEHEIM"}, "hooks": {
        "Stop": [orca], "UserPromptSubmit": [orca, {"hooks": [alt, regel]}, {"hooks": [eintrag]}]},
        "model": "m"}), encoding="utf-8")
    kaputt = _profil(tmp_path, PROFIL, "{kaputt GEHEIM")
    fremd = _profil(tmp_path, PROFIL + "-2", '{"hooks": {"Stop": "GEHEIM"}}')
    gut = _profil(tmp_path, PROFIL + "-3", "{}")
    assert _modul().main(["--schreiben"]) == 2
    daten = _lies(datei)
    assert list(daten) == ["env", "hooks", "model"] and list(daten["hooks"]) == ["Stop", "UserPromptSubmit"]
    assert daten["hooks"]["Stop"] == [orca]
    assert daten["hooks"]["UserPromptSubmit"] == [orca, {"hooks": [regel]}, {"hooks": [eintrag]}]
    assert _lies(gut)["hooks"]["UserPromptSubmit"] == [{"hooks": [eintrag]}]
    assert kaputt.read_text(encoding="utf-8") == "{kaputt GEHEIM"
    assert fremd.read_text(encoding="utf-8") == '{"hooks": {"Stop": "GEHEIM"}}'
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert "JSONDecodeError" in text
    for verboten in ("GEHEIM", "kennung", str(tmp_path), tmp_path.as_posix(), "Traceback"):
        assert verboten not in text, verboten
    modul = _modul()
    ohne = tmp_path / "projekt.json"
    ohne.write_text('{"hooks": {}}', encoding="utf-8")
    monkeypatch.setattr(modul, "PROJEKT_DATEI", ohne)
    vorher = datei.read_bytes()
    assert modul.main(["--schreiben"]) == 2 and datei.read_bytes() == vorher
