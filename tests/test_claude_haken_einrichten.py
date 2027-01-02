# -*- coding: utf-8 -*-
"""T6109 E4 - Einrichter `scripts/claude_haken_einrichten.py` (persoenliche Claude-Datei).

Alle Benutzer-Ordner liegen unter `tmp_path` (Vorrichtung `_konto`); die Projekt-Datei wird nur gelesen.
"""
import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROFIL = "kennung-GEHEIM"
VORIGE_ZEILE = (
    'f="$KS_SYSTEM_ORT/Bau_System.fremd/ks-bau/_haupt/scripts/hooks/disziplin_melder.sh"; '
    '[ -f "$f" ] || f="$CLAUDE_PROJECT_DIR/scripts/hooks/disziplin_melder.sh"; [ ! -f "$f" ] || bash "$f"')


@pytest.fixture(autouse=True)
def _konto(tmp_path, monkeypatch):
    for name, teil in (("USERPROFILE", "heim"), ("HOME", "heim"), ("APPDATA", "appdata"),
                       ("ProgramData", "programdata")):
        ordner = tmp_path / teil
        ordner.mkdir(exist_ok=True)
        monkeypatch.setenv(name, str(ordner))
    # --schreiben nur aus dem Werkzeug-Klon: Attrappe unter tmp_path (Naht wie in test_codex_haken_einrichten.py).
    klon = tmp_path / "fremd" / "ks-bau" / "_haupt"
    klon.mkdir(parents=True)
    monkeypatch.setenv("KS_CODEX_HAUPTORDNER", str(klon))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "fremd"))
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    # Auch der eigene Ordner des Einrichters ist die Attrappe: sonst sperrt ihn der Ticket-Ordner des Testlaufs.
    monkeypatch.setattr(_modul(), "PROJEKT", klon)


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


def test_claude_einrichter_fremder_befehl_mit_aehnlichem_pfad_bleibt(tmp_path):
    # Faengt: ein fremder Haken wird geloescht, weil sein Befehl den Melder-Pfad nur als Textstueck enthaelt; oder
    # eine abweichende Fassung der eigenen Zeile bleibt neben der richtigen stehen.
    eintrag = _projekt_eintrag()
    skript = "scripts/hooks/disziplin_melder.sh"
    fremd = [{"type": "command", "command": b} for b in (
        "cat x/%s" % skript,
        "bash x/%s.bak" % skript,
        "bash pruefe.sh x/%s" % skript,
        "bash x/alte%s" % skript,
        'echo "bash x/%s"' % skript,
        "bash x/%s && bash anderes.sh" % skript,
        'bash -c "cat x/%s"' % skript)]
    eigen = [{"type": "command", "command": b} for b in (
        eintrag["command"].replace('"', ""),
        eintrag["command"].replace(" || ", "  ||  "),
        'bash "C:\\Mein Ordner\\x\\scripts\\hooks\\disziplin_melder.sh"',
        'bash "$CLAUDE_PROJECT_DIR/%s" || exit 0' % skript,
        # die vorige Projekt-Zeile (nur alter Klon-Ort), mit und ohne Anfuehrungszeichen
        VORIGE_ZEILE, VORIGE_ZEILE.replace('"', ""))]
    datei = _benutzer(tmp_path)
    datei.parent.mkdir()
    datei.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": fremd + eigen}]}}), encoding="utf-8")
    assert _modul().main(["--schreiben"]) == 0
    assert _lies(datei)["hooks"]["UserPromptSubmit"] == [{"hooks": fremd}, {"hooks": [eintrag]}]


def test_claude_einrichter_schreibt_nur_aus_werkzeug_klon(tmp_path, monkeypatch, capsys):
    # Faengt: --schreiben laeuft aus einem Ticket-Ordner oder ohne KS_SYSTEM_ORT; der Trockenlauf wird mitgesperrt.
    for name, wert in (("KS_CODEX_HAUPTORDNER", str(tmp_path / "ticket")), ("KS_SYSTEM_ORT", "")):
        with monkeypatch.context() as fall:
            fall.setenv(name, wert)
            assert _modul().main(["--schreiben"]) == 2, name
            assert not _benutzer(tmp_path).exists(), name
            assert _modul().main([]) == 0, name
            assert not _benutzer(tmp_path).exists(), name
        aus = capsys.readouterr()
        assert "nichts geschrieben" in aus.err, name
        if name == "KS_CODEX_HAUPTORDNER":
            assert '"<Fremd-Ablage>/ks-bau/_haupt/scripts/claude_haken_einrichten.py" --schreiben' in aus.err
            assert str(tmp_path) not in aus.err and tmp_path.as_posix() not in aus.err
    assert _modul().main(["--schreiben"]) == 0 and _benutzer(tmp_path).exists()


def test_schreiben_aus_ticket_ordner_des_klons_gesperrt(tmp_path, monkeypatch):
    # Faengt: ein Ticket-Ordner (git worktree) des Werkzeug-Klons zaehlt als Klon, weil sein gemeinsames
    # Git-Verzeichnis dort liegt; --schreiben truege dann die Zeile des Ticket-Zweigs ein.
    klon = tmp_path / "fremd" / "ks-bau" / "_haupt"   # legt `_konto` leer an
    ticket = tmp_path / "fremd" / "ks-bau" / "4711"
    for teil in ("scripts/claude_haken_einrichten.py", "scripts/codex_haken_einrichten.py", "scripts/wurzeln.py",
                 "scripts/code_root.py", "utils.py", ".claude/settings.json",
                 "agents/_overview.md"):   # `scripts/` + `agents/` sind die Wurzel-Marke
        (klon / teil).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / teil, klon / teil)
    monkeypatch.delenv("KS_CODEX_HAUPTORDNER")   # den Ort bestimmt hier allein git
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    def lauf(*befehl):
        return subprocess.run(befehl, cwd=str(klon), env=env, stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))

    git = ("git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false")
    for teil in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "x"),
                 ("worktree", "add", "-q", "--detach", str(ticket))):
        p = lauf(*git, *teil)
        assert p.returncode == 0, p.stderr
    p = lauf(sys.executable, str(ticket / "scripts" / "claude_haken_einrichten.py"), "--schreiben")
    assert p.returncode == 2, p.stdout
    assert b"nicht aus dem Werkzeug-Klon" in p.stderr and not _benutzer(tmp_path).exists()
    p = lauf(sys.executable, str(klon / "scripts" / "claude_haken_einrichten.py"), "--schreiben")
    assert p.returncode == 0, p.stderr
    assert _lies(_benutzer(tmp_path))["hooks"]["UserPromptSubmit"] == [{"hooks": [_projekt_eintrag()]}]


def test_fehlschlag_legt_sicherung_zurueck(tmp_path, monkeypatch, capsys):
    # Faengt: nach fehlgeschlagenem Gegenlesen fehlt die persoenliche Datei; oder die neue Fassung eines anderen
    # Programms wird mit der Sicherung ueberschrieben.
    modul = _modul()
    datei = _benutzer(tmp_path)
    datei.parent.mkdir()
    datei.write_text('{"model": "GEHEIM"}', encoding="utf-8")

    def beiseite(pfad, text, **kw):   # wie `atomic_write_text` nach Groessen-Abweichung: Datei wird .broken_
        os.replace(pfad, pfad.with_name("settings.broken_1.json"))
        raise OSError("GEHEIM " + str(pfad))

    def fremd(pfad, text, **kw):
        pfad.write_text('{"model": "neu"}', encoding="utf-8")
        raise OSError("GEHEIM " + str(pfad))

    for schreibe, inhalt, zurueck in ((beiseite, '{"model": "GEHEIM"}', True), (fremd, '{"model": "neu"}', False)):
        monkeypatch.setattr(modul, "atomic_write_text", schreibe)
        assert modul.main(["--schreiben"]) == 2
        assert datei.read_text(encoding="utf-8") == inhalt
        aus = capsys.readouterr()
        text = aus.out + aus.err
        assert "Schreiben fehlgeschlagen" in text and "settings.json.ks-sicherung-" in text
        assert ("zurueckgelegt" in text) is zurueck
        for verboten in ("GEHEIM", str(tmp_path), tmp_path.as_posix(), "Traceback"):
            assert verboten not in text, verboten
