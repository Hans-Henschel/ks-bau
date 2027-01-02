"""Ticket #6530: zweite Sperr-Schicht fuer agy (Regeln in `--settings`) und sichtbarer
Waechter-Ausfall (Protokoll je Lauf). Kein agy-Lauf; ob agy die Regeln anwendet, messen
echte Proben. Schluessel-Dateien sind Attrappen in tmp_path.
"""
import json
import os
import re
import subprocess
import sys
import types

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _ordner in (os.path.join(_ROOT, "scripts"), os.path.join(_ROOT, "scripts", "hooks")):
    if _ordner not in sys.path:
        sys.path.insert(0, _ordner)

import agy_gate_adapter as gate  # noqa: E402
import cli_adapter as ca  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402


def _regeln(satz, art, aktion):
    """Inhalte aller Regeln `<aktion>(...)` aus `allow` bzw. `deny`."""
    return [r[len(aktion) + 1:-1] for r in satz["permissions"].get(art, [])
            if r.startswith(aktion + "(")]


def _befehls_regexe(satz, art):
    return [r[len("regex:"):] for r in _regeln(satz, art, "command") if r.startswith("regex:")]


def _gesperrt(satz, befehl):
    return any(re.search(r, befehl) for r in _befehls_regexe(satz, "deny"))


def _erlaubt(satz, befehl):
    allow = _befehls_regexe(satz, "allow")
    assert len(allow) == 1, satz["permissions"]["allow"]
    return bool(re.search(allow[0], befehl)) and not _gesperrt(satz, befehl)


def _satz(argv):
    return json.loads(argv[argv.index("--settings") + 1])


def _formen_des_waechters():
    """Befehlsformen je Programm und Schalter, aus den Positivlisten des Waechters."""
    ohne = " ".join(gate.GIT_OHNE_HELFER)
    for unter in gate.GIT_UNTERBEFEHLE:
        yield "git %s %s" % (unter, ohne)
        yield "GIT %s %s -12 main..HEAD" % (unter, ohne)
        for schalter in gate.GIT_SCHALTER:
            yield "git %s %s %s" % (unter, ohne, schalter)
            yield "git %s %s %s a.txt" % (unter, ohne, schalter)
    for schalter in gate.RG_SCHALTER:
        yield "rg %s muster a.txt" % schalter
        yield "RG muster %s a.txt ./b.txt" % schalter
    yield "rg /muster\\x sub/a.txt"
    yield "rg \\muster a.txt"
    for schalter in gate.FINDSTR_SCHALTER:
        yield "findstr %s muster a.txt" % schalter
        yield "FindStr %s \\muster .\\b.txt" % schalter.upper()
    for schalter in gate.DIR_SCHALTER:
        yield "dir %s" % schalter
        yield "DIR %s sub" % schalter.upper()
    yield "dir"
    yield "  type   a.txt  b.txt "
    yield "TYPE .\\b.txt"


def test_regex_deckt_jede_form_des_waechters(tmp_path):
    satz = ca._agy_inline_settings("lese")
    formen = list(_formen_des_waechters())
    for befehl in formen:
        assert gate._pruefe_pruefer_befehl(befehl, str(tmp_path)) is None, befehl
        assert _erlaubt(satz, befehl), befehl
    assert len(formen) > 300
    assert satz["agentMode"] == ""


@pytest.mark.parametrize("befehl", [
    "python x.py", "git push", "git -c a=b log", "git log --output=x", "git log --output x",
    "git logx", "rg --pre cat muster a.txt", "rg muster", "findstr /s muster a.txt",
    "findstr /muster a.txt", "type", "type /etc/passwd", "type a.txt; del a.txt",
    "type a.txt | sort", "type a.txt > b.txt", "dir & del a.txt", "git log\ndel a.txt",
    "type ..\\a.txt", "git log -- ../a.txt", "dir ..", "type .env", "type sub/.env.local",
    "type sub\\probe.KEY", "rg muster probe.pem", "git log -- .envrc",
])
def test_regex_weist_fremde_befehle_ab(befehl):
    satz = ca._agy_inline_settings("lese")
    assert not _erlaubt(satz, befehl), befehl
    assert _erlaubt(satz, "git log main..HEAD")  # Gegenprobe: die Liste ist nicht leer
    assert {"*"} <= set(_regeln(satz, "deny", "write_file"))
    assert _regeln(satz, "deny", "read_url") == ["*"] and _regeln(satz, "deny", "mcp") == ["*"]


def test_lese_profil_ohne_haken_sperrt_shell(tmp_path, capsys):
    (tmp_path / "probe.key").write_text("attrappe", encoding="utf-8")
    (tmp_path / "harmlos.txt").write_text("x", encoding="utf-8")
    satz = _satz(ca._agy_argv("agy", "m", prompt_text="x", timeout=0,
                              workspace_root=str(tmp_path)))
    assert _regeln(satz, "allow", "command") == []
    assert "command(*)" in satz["permissions"]["deny"]
    assert "OHNE command-Erlaubnis" in capsys.readouterr().err
    gelesen = _regeln(satz, "deny", "read_file")
    assert str(tmp_path / "probe.key") in gelesen
    assert not any(p.endswith("harmlos.txt") for p in gelesen)
    assert any(p.endswith("auth.json") and "~" not in p for p in gelesen)


def test_bau_profil_sperrt_hauptordner_stash_und_geheimnisse(tmp_path):
    haupt = tmp_path / "Bau_System"
    grundkopie = tmp_path / "ks-bau" / "_haupt"
    behaelter = tmp_path / "Bau_System.worktrees" / "Bau_System"
    ws = behaelter / "1"
    for ordner in (haupt, grundkopie, ws / "sub"):
        ordner.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(ws)], check=True, timeout=60,
                   stdin=subprocess.DEVNULL, **verborgen_kwargs())
    (ws / ".gitignore").write_text(".env\n", encoding="utf-8")
    (ws / ".env").write_text("attrappe", encoding="utf-8")
    (ws / "sub" / "probe.key").write_text("attrappe", encoding="utf-8")

    satz = _satz(ca._agy_argv("agy", "m", prompt_text="x", timeout=0, bau_modus=True,
                              workspace_root=str(ws), control_root=str(ws)))
    assert "agentMode" not in satz
    assert satz["permissions"]["allow"] == ["read_file(*)", "write_file(*)", "command(*)"]
    schreiben = {os.path.normcase(p) for p in _regeln(satz, "deny", "write_file")}
    for ordner in (haupt, grundkopie):
        assert os.path.normcase(os.path.realpath(ordner)) in schreiben
    assert os.path.normcase(os.path.realpath(behaelter)) not in schreiben
    gelesen = _regeln(satz, "deny", "read_file")
    assert str(ws / ".env") in gelesen and str(ws / "sub" / "probe.key") in gelesen

    vorn = os.path.realpath(haupt).replace("\\", "/")
    hinten = vorn.replace("/", "\\")
    gesperrt = [
        "git stash", "git stash -u", "git -C sub stash pop", "git --no-pager stash push -m x",
        'bash -lc "git stash"', "git stash 2>&1",
        "rm %s/a.py" % vorn, "echo a > %s/a.py" % vorn, 'Set-Content -Path "%s\\a" x' % hinten,
        "cd %s && del a.py" % hinten, "cp a.py %s" % vorn, "cd %s;rm a" % vorn,
        "cat .env", "Get-Content sub\\probe.key", "cp a.pem b.txt", "type .env.local",
    ]
    if vorn[1:2] == ":":
        gesperrt.append("rm /%s%s/a.py" % (vorn[0].lower(), vorn[2:]))
    for befehl in gesperrt:
        assert _gesperrt(satz, befehl), befehl
    frei = [
        "git stash list", "git stash show -p", "git status", "python -m pytest tests/test_a.py",
        "echo a > out.txt", "rm %s/a.py" % str(ws).replace("\\", "/"), "cat %s/a.py" % vorn,
        "git -C %s log 2>&1" % vorn, "python -c \"import os; os.environ.get('A')\"",
    ]
    for befehl in frei:
        assert not _gesperrt(satz, befehl), befehl


# --------------------------------------------------------------- Waechter-Ausfall (cmd_run)

GELADEN = "I0102 loaded 2 named hooks\n"
AUSFALL = 'E0102 pre-tool hook "jsonhook__ks__PreToolUse_0" failed: timeout\n'


def _lauf(monkeypatch, tmp_path, capsys, protokoll, bau=False):
    """Echter cmd_run bis _spawn; die Attrappe schreibt das Protokoll wie agy."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    monkeypatch.setattr(ca, "_agy_haken_aktiv", lambda ort: (True, None))
    monkeypatch.setattr(ca, "_agy_git_attr_source_ok", lambda: (True, None))
    monkeypatch.setattr(ca, "_agy_git_lokal_sauber", lambda ort: (True, None))

    def fake_spawn(argv, text, timeout, **kw):
        ziel = argv[argv.index("--log-file") + 1]
        if protokoll is not None:
            with open(ziel, "w", encoding="utf-8") as fh:
                fh.write(protokoll)
        return "GO\n", "", 0

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    prompt = tmp_path / "p.txt"
    prompt.write_text("Pruefe.\n", encoding="utf-8")
    args = types.SimpleNamespace(cli="agy", model="agy/gemini-4-neon-medium",
                                 prompt_file=str(prompt), effort=None, timeout=60)
    if bau:
        args.erlaube_datei_schreiben = True
    rc = ca.cmd_run(args)
    aus = capsys.readouterr()
    return rc, json.loads(aus.out[aus.out.index("{"):])["meta"], aus.err


def test_pruefer_lauf_mit_waechter_ausfall_ist_run_error(monkeypatch, tmp_path, capsys):
    rc, meta, err = _lauf(monkeypatch, tmp_path, capsys, GELADEN + AUSFALL + AUSFALL)
    assert rc == ca.EX_RUN_ERROR
    assert (meta["run_status"], meta["abbruch_grund"]) == ("run_error", "agy_waechter_ausfall")
    assert meta["agy_waechter"]["ausfaelle"] == 2 and meta["agy_waechter"]["geladen"] is True
    assert os.path.isfile(meta["agy_waechter"]["protokoll"])
    assert "WAECHTER-AUSFALL" in err


def test_bau_lauf_mit_waechter_ausfall_meldet_laut_und_bleibt_gueltig(monkeypatch, tmp_path,
                                                                      capsys):
    rc, meta, err = _lauf(monkeypatch, tmp_path, capsys, GELADEN + AUSFALL, bau=True)
    assert rc == ca.EX_OK
    assert (meta["run_status"], meta["abbruch_grund"]) == ("ok", None)
    assert meta["agy_waechter"]["ausfaelle"] == 1
    assert "WAECHTER-AUSFALL" in err
    # Das behaltene Protokoll ist als Adapter-Datei belegt (sonst verwirft build.py den Bau).
    assert meta["agy_waechter"]["protokoll"] in meta["adapter_dateien"]


@pytest.mark.parametrize("protokoll", [None, "", "I0102 loaded 0 named hooks\n"])
def test_pruefer_lauf_ohne_protokoll_ist_kein_gruen(monkeypatch, tmp_path, capsys, protokoll):
    rc, meta, _ = _lauf(monkeypatch, tmp_path, capsys, protokoll)
    assert rc == ca.EX_RUN_ERROR
    assert (meta["run_status"], meta["abbruch_grund"]) == ("run_error",
                                                           "agy_waechter_nicht_messbar")
    # Gegenprobe: mit Ladebeleg ohne Ausfall ist Gruen erreichbar, das Protokoll ist weg.
    rc, meta, _ = _lauf(monkeypatch, tmp_path, capsys, GELADEN)
    assert rc == ca.EX_OK and meta["run_status"] == "ok"
    assert meta["agy_waechter"] == {"ausfaelle": 0, "geladen": True, "protokoll": None}
    assert not list((tmp_path / "agy").glob("protokoll_*.log"))
