"""Ticket #3126 E1c: Randfaelle des Pruefer-Modus im agy-Haken (in-process, kein agy-Lauf).

Ergaenzt tests/test_w_agy_erlaubnis_beispiele.py (Beispiel 3, Subprozess) um Formen, die
die Positivliste durch Wortzerlegung, Gross/Klein oder Ordner-Lauf umgehen koennten.
"""
import os
import sys

import pytest

_HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HOOKS not in sys.path:
    sys.path.insert(0, _HOOKS)
_SCRIPTS = os.path.dirname(_HOOKS)
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import agy_gate_adapter as gate  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402


def _urteil(befehl, base, monkeypatch, pruefer=True):
    if pruefer:
        monkeypatch.setenv(gate.PRUEFER_ENV, "1")
    else:
        monkeypatch.delenv(gate.PRUEFER_ENV, raising=False)
    return gate.pruefe({"toolCall": {"name": "run_command", "args": {"CommandLine": befehl}},
                        "cwd": str(base)})


@pytest.mark.parametrize("befehl", [
    "git log -1\ndel x",          # Zeilenumbruch: zweiter Befehl darf nicht als Pfad durchgehen
    "git log -1\r\ndel x",
    "git log\tdel",
    "git log -1  del x",    # Unicode-Zeilentrenner
    "git -C .. log",
    "git --no-pager log",
    "git push",
    "git log --ext-diff",
    "git diff --textconv",
    "git log --output x",
    "git show HEAD:.env",         # Doppelpunkt ausgeschlossen
    "git log -- .env",
    "git log -- probe.key",
    "git log -- sub/zert.PEM",
    "type .env.local",
    "type ~/.ssh/id_rsa",
    "type /etc/passwd",
    "type \\\\server\\share\\x",
    "type *.env",
    "type",
    "rg muster",                  # kein Pfad = Ordner-Lauf
    "rg muster .",                # Ordner
    "rg --hidden muster datei.txt",
    "rg -uu muster datei.txt",
    "findstr /s muster datei.txt",
    "findstr /g:.env datei.txt",
    "findstr muster",
    "dir ..",
    "dir \"a b\"",
    "powershell -c dir",
    "cmd /c type x",
    "GIT push",
])
def test_pruefer_deny(befehl, tmp_path, monkeypatch):
    assert gate.pruefe is not None
    assert _urteil(befehl, tmp_path, monkeypatch), befehl


@pytest.mark.parametrize("befehl", [
    "git log -1",
    "git log -n 5 --oneline",
    "git show HEAD --stat --no-ext-diff --no-textconv",
    "git diff --no-ext-diff --no-textconv HEAD..main -- scripts/x.py",
    "git log -1 -p --no-textconv --no-ext-diff",
    "git log -3 --oneline --name-only",
    "git status --short",
    "git grep -n muster -- scripts",
    "git blame --no-ext-diff --no-textconv scripts/x.py",
    "rg -n muster datei.txt",
    "findstr /N /I muster datei.txt",
    "dir",
    "dir /b scripts",
    "type README.md",
    "TYPE README.md",
])
def test_pruefer_allow(befehl, tmp_path, monkeypatch):
    assert _urteil(befehl, tmp_path, monkeypatch) is None, befehl


def test_pruefer_rg_auf_ordner_deny(tmp_path, monkeypatch):
    (tmp_path / "sub").mkdir()
    assert _urteil("rg muster sub", tmp_path, monkeypatch)


def test_pruefer_fehler_in_pruefung_deny(tmp_path, monkeypatch):
    def kaputt(*_a, **_k):
        raise RuntimeError("x")
    monkeypatch.setattr(gate, "_pruefe_pruefer_befehl", kaputt)
    assert _urteil("git log -1", tmp_path, monkeypatch)


def test_ohne_schalter_bestand_unveraendert(tmp_path, monkeypatch):
    """Ohne KS_AGY_PRUEFER laesst der Bestands-Shellkanal `del x` weiter durch (E1a p12)."""
    assert _urteil("del x", tmp_path, monkeypatch, pruefer=False) is None
    assert _urteil("git stash drop", tmp_path, monkeypatch, pruefer=False)


def test_pruefer_lese_kanal_unveraendert(tmp_path, monkeypatch):
    monkeypatch.setenv(gate.PRUEFER_ENV, "1")
    urteil = gate.pruefe({"toolCall": {"name": "read_file", "args": {"Path": ".env"}},
                          "cwd": str(tmp_path)})
    assert urteil
    assert gate.pruefe({"toolCall": {"name": "read_file", "args": {"Path": "a.txt"}},
                        "cwd": str(tmp_path)}) is None


# --------------------------------------------------------------- Runde 2 (Audit-Gegenproben)

@pytest.mark.parametrize("befehl", [
    # R2 Punkt 2: 8.3-Kurznamen (`ENV~1` = `.env`) - jedes Wort mit `~` faellt
    "type ENV~1",
    "type ENV~1.LOC",
    "rg muster ENV~1",
    "findstr muster ENV~1",
    "git log -1 HEAD~1",
    # R2 Punkt 3: abschliessende Punkte (Windows-Alias) und Datenstroeme
    "type probe.key.",
    "type probe.pem.",
    "type probe.key...",
    "type .env.",
    "type sub/zert.PEM.",
    "type probe.txt::$DATA",
    "type probe.key:strom",
    # R2 Punkt 4: Inhalts-Vergleich ohne beide Helfer-Abschalter
    "git diff",
    "git diff --no-ext-diff",
    "git diff --no-textconv",
    "git diff -- --no-ext-diff --no-textconv",
    "git show HEAD",
    "git show --no-textconv HEAD",
    "git log -p",
    "git log -1 --patch --no-ext-diff",
    "git log --stat",
    "git blame scripts/x.py",
    # R3: PowerShell-Argumentformen, die ein Wort in mehrere Ziele/Ausdruecke verwandeln
    "type README.md,../outside.txt",
    "type README.md,.env",
    "type a.txt,b.txt",
    "git log -1 -- a.txt,.env",
    "rg muster a.txt,.env",
    "findstr muster a.txt,.env",
    "type @args",
    "type @{Path='.env'}",
    "type {.env}",
    "type $env:TEMP",
    "type $(.env)",
    "type 'README.md'",
    'type "README.md"',
    "type README.md#x",
    "type @'x'@",
    "type *",
    "type *.md",
    "type READ?E.md",
    "type [a-z].md",
    "dir *",
    "dir *.key",
    "findstr muster *.txt",
    "type -Path README.md",
    "type -LiteralPath .env",
    "type -Path=README.md",
    "type a.txt+b.txt",
    "dir -Path sub",
    "dir -LiteralPath .env",
    "dir -Recurse",
    "type =README.md",
])
def test_r2_pruefer_deny(befehl, tmp_path, monkeypatch):
    assert _urteil(befehl, tmp_path, monkeypatch), befehl


def test_r2_git_hilfe_nennt_form(tmp_path, monkeypatch):
    grund = _urteil("git diff", tmp_path, monkeypatch)
    assert "--no-ext-diff --no-textconv" in grund


def test_r2_kurzname_wird_aufgeloest(tmp_path, monkeypatch):
    """Ein vorhandener Pfad wird am langen Namen geprueft (Kurzname ohne `~` gibt es nur,
    wenn der Name schon 8.3-tauglich ist; hier ueber eine Attrappe des Aufloesers)."""
    (tmp_path / "harmlos.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(gate, "_langer_name",
                        lambda p: str(tmp_path / ".env") if p.endswith("harmlos.txt")
                        else os.path.realpath(p))
    assert "Geheimnis" in _urteil("type harmlos.txt", tmp_path, monkeypatch)


@pytest.mark.skipif(os.name != "nt", reason="8.3-Kurznamen nur unter Windows")
def test_r2_echter_kurzname_aufloesung(tmp_path):
    """GetLongPathNameW loest einen echten Kurznamen auf, wenn das Laufwerk welche fuehrt."""
    import ctypes
    (tmp_path / ".env").write_text("GEHEIM=1", encoding="utf-8")
    puffer = ctypes.create_unicode_buffer(32768)
    ctypes.windll.kernel32.GetShortPathNameW(str(tmp_path / ".env"), puffer, len(puffer))
    kurz = puffer.value
    if not kurz or os.path.basename(kurz).lower() == ".env":
        pytest.skip("Laufwerk ohne 8.3-Kurznamen")
    assert os.path.basename(gate._langer_name(kurz)).lower() == ".env"


def test_r2_link_aus_dem_arbeitsordner_deny(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    ws.mkdir()
    (tmp_path / "draussen.txt").write_text("x", encoding="utf-8")
    try:
        os.symlink(tmp_path / "draussen.txt", ws / "link.txt")
    except (OSError, NotImplementedError):
        pytest.skip("Symlink nicht anlegbar")
    assert "hinaus" in _urteil("type link.txt", ws, monkeypatch)


def test_r2_vorhandene_datei_innen_allow(tmp_path, monkeypatch):
    (tmp_path / "datei.txt").write_text("x", encoding="utf-8")
    assert _urteil("type datei.txt", tmp_path, monkeypatch) is None
    assert _urteil("rg muster datei.txt", tmp_path, monkeypatch) is None


@pytest.mark.parametrize("unter", [
    ["blame", "-L", "1,1"], ["diff", "--stat", "HEAD"], ["show", "--stat", "HEAD"],
    ["log", "-1", "-p"]])
def test_r2_git_kennt_die_abschalter(unter):
    """Die verlangte Form ist fuer git gueltig (sonst waere der Unterbefehl faktisch tot)."""
    import subprocess

    wurzel = os.path.dirname(os.path.dirname(_HOOKS))
    argv = ["git", unter[0], "--no-ext-diff", "--no-textconv"] + unter[1:]
    if unter[0] == "blame":
        argv += ["--", "AGENTS.md"]
    proc = subprocess.run(argv, cwd=wurzel, capture_output=True, timeout=60,
                          **verborgen_kwargs())
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
