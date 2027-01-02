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


def _trifft(regex, befehl):
    """Wie agy (1.6.7 gemessen): `command(regex:...)` muss die GANZE Befehlszeile treffen."""
    return bool(re.fullmatch(regex, befehl))


def _gesperrt(satz, befehl):
    return any(_trifft(r, befehl) for r in _befehls_regexe(satz, "deny"))


def _erlaubt(satz, befehl):
    allow = _befehls_regexe(satz, "allow")
    assert len(allow) == 1, satz["permissions"]["allow"]
    return _trifft(allow[0], befehl) and not _gesperrt(satz, befehl)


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


def _heim(monkeypatch, tmp_path):
    """Attrappen-Heim mit fester Schluessel-Datei."""
    heim = tmp_path / "heim"
    (heim / ".pi" / "agent").mkdir(parents=True)
    (heim / ".pi" / "agent" / "auth.json").write_text("attrappe", encoding="utf-8")
    monkeypatch.setattr(ca, "echtes_home", lambda: heim)
    return heim


def test_schluessel_ort_mit_platzhalter(monkeypatch, tmp_path):
    heim = _heim(monkeypatch, tmp_path)
    ws = tmp_path / "werk"
    ws.mkdir()
    relativ = "AppData/Roaming/orca/claude-profiles"  # benutzerpfad-ok: erfundener Pfad im Test-Heim
    profile = heim / relativ
    ohne = _bau_satz(ws)
    assert not any(str(profile) in p for p in _regeln(ohne, "deny", "read_file"))

    dateien = [profile / name / "home" / ".credentials.json" for name in ("abc", "xyz", ".test")]
    for datei in dateien:
        datei.parent.mkdir(parents=True)
        datei.write_text("", encoding="utf-8")
    satz = _bau_satz(ws)
    for regeln in (ohne, satz):  # Shell-Sperre gilt auch vor dem Entstehen eines Profils.
        for name in ("abc", "xyz", ".test"):
            pfad = "~/%s/%s/home/.credentials.json" % (relativ, name)  # benutzerpfad-ok: erfundener Pfad, nur Regel-Text
            assert _gesperrt(regeln, "cat " + pfad)
            assert _gesperrt(regeln, "cat " + pfad.replace("/", "\\"))
        for ende in ("abc/home/settings.json", "abc/def/home/.credentials.json"):
            pfad = "~/%s/%s" % (relativ, ende)  # benutzerpfad-ok: erfundener Pfad, nur Regel-Text
            assert not _gesperrt(regeln, "cat " + pfad)
            assert not _gesperrt(regeln, "cat " + pfad.replace("/", "\\"))
    gelesen = _regeln(satz, "deny", "read_file")
    assert sorted(p for p in gelesen if str(profile) in p) == sorted(map(str, dateien))
    assert all("*" not in p for p in gelesen)


def test_regex_deckt_jede_form_des_waechters(tmp_path):
    satz = ca._agy_inline_settings("lese")
    formen = list(_formen_des_waechters())
    for befehl in formen:
        assert gate._pruefe_pruefer_befehl(befehl, str(tmp_path)) is None, befehl
        assert _erlaubt(satz, befehl), befehl
    # Jeder Eintrag der Positivlisten kommt in mindestens einer geprueften Form vor.
    woerter = {w.lower() for f in formen for w in f.split()}
    listen = (gate.GIT_UNTERBEFEHLE, gate.GIT_SCHALTER, gate.RG_SCHALTER,
              gate.FINDSTR_SCHALTER, gate.DIR_SCHALTER)
    assert {s.lower() for liste in listen for s in liste} <= woerter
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


def test_lese_profil_ohne_haken_sperrt_shell(tmp_path, capsys, monkeypatch):
    _heim(monkeypatch, tmp_path)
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


def _lauf(monkeypatch, tmp_path, capsys, protokoll, bau=False, haken=True, heim_haken=0,
          stdout="GO\n", stderr="", returncode=0):
    """Echter cmd_run bis _spawn; die Attrappe schreibt das Protokoll wie agy."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    monkeypatch.setattr(ca, "_agy_haken_aktiv", lambda ort: (haken, "Attrappe ohne Haken"))
    heim = tmp_path / "heim"
    monkeypatch.setattr(ca, "echtes_home", lambda: heim)
    if heim_haken:
        datei = heim / ".gemini" / "config" / "hooks.json"
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_text(json.dumps({"h%d" % i: {} for i in range(heim_haken)}),
                         encoding="utf-8")
    monkeypatch.setattr(ca, "_agy_git_attr_source_ok", lambda: (True, None))
    monkeypatch.setattr(ca, "_agy_git_lokal_sauber", lambda ort: (True, None))

    def fake_spawn(argv, text, timeout, **kw):
        ziel = argv[argv.index("--log-file") + 1]
        if protokoll is not None:
            with open(ziel, "w", encoding="utf-8") as fh:
                fh.write(protokoll)
        return stdout, stderr, returncode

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


# --------------------------------------------------------------- Runde 2 (Voll-Treffer)


def _bau_welt(tmp_path):
    """Hauptordner, Grundkopie und Ticket-Ordner nebeneinander; liefert (haupt, ws)."""
    haupt = tmp_path / "Bau_System"
    ws = tmp_path / "Bau_System.worktrees" / "Bau_System" / "1"
    for ordner in (haupt, tmp_path / "ks-bau" / "_haupt", ws):
        ordner.mkdir(parents=True)
    return haupt, ws


def _bau_satz(ws):
    return _satz(ca._agy_argv("agy", "m", prompt_text="x", timeout=0, bau_modus=True,
                              workspace_root=str(ws), control_root=str(ws)))


def _lese_satz_mit_haken(monkeypatch, ws):
    for name in ("_agy_haken_aktiv", "_agy_git_lokal_sauber"):
        monkeypatch.setattr(ca, name, lambda ort: (True, None))
    monkeypatch.setattr(ca, "_agy_git_attr_source_ok", lambda: (True, None))
    return _satz(ca._agy_argv("agy", "m", prompt_text="x", timeout=0, workspace_root=str(ws),
                              control_root=str(ws)))


def test_r2_alle_command_sperren_treffen_die_ganze_zeile(monkeypatch, tmp_path):
    _heim(monkeypatch, tmp_path)
    haupt, ws = _bau_welt(tmp_path)
    vorn = str(haupt).replace("\\", "/")
    lese = _lese_satz_mit_haken(monkeypatch, ws)
    for befehl in (
        "git log -- ../a.txt x", "type sub/probe.key a.txt",
        "rg muster .", "rg -n muster sub/", "rg muster a.txt sub", "rg muster -i sub\\",
        "rg muster a.b/sub",
    ):
        assert _gesperrt(lese, befehl), befehl
    for befehl in ("rg muster a.txt", "rg -n sub a.txt sub/b.py", "rg sub -i x.d/a.txt"):
        assert _erlaubt(lese, befehl), befehl

    bau = _bau_satz(ws)
    with open(os.path.join(_ROOT, "scripts", "hooks", "deny_policy.json"), encoding="utf-8") as fh:
        (schluessel_ort,) = [pfad for eintrag in json.load(fh)["resources"]
                             if eintrag["category"] == "secret-location"
                             for pfad in eintrag["opencode_read_deny"]
                             if not pfad.startswith("~/")]  # benutzerpfad-ok: synthetische Befehlszeilen ohne Dateizugriff
    for befehl in (
        "git stash", "echo x && git stash && echo y", "echo x\ngit stash\necho y",
        "cd %s && git checkout -- a.py" % vorn, "cd %s\ndel a.py" % vorn,
        "pushd %s; echo a > b.txt" % vorn, "Set-Location '%s'; ri a.py" % vorn,
        "echo x; rm %s/a.py; echo y" % vorn, "echo a > %s/a.py && ls" % vorn,
        "git -C %s restore a.py" % vorn, "git -C %s checkout main" % vorn,
        "git -C %s reset --hard" % vorn, "git -C %s clean -fd" % vorn,
        "git -C %s apply x.patch" % vorn, "git -C %s rm a.py" % vorn,
        "git -C %s mv a b" % vorn, "md %s/neu" % vorn, "ni %s/a.py" % vorn,
        "ri %s/a.py" % vorn, "sc %s/a.py x" % vorn, "cp a.py %s/b.py" % vorn,
        "Copy-Item a.py -Destination %s -Force" % vorn,
        "rm ../../Bau_System/a.py", "echo a > ..\\..\\01_Agent\\a.py", "del ../x/_haupt/a.py",
        "echo x; cat .env", "echo x\ncat .env\necho y", "rg KEY .env", "grep -r x sub/a.pem",
        "findstr x .env.local", "sed -n 1p .env", "awk 1 a.key", "Select-String x .env",
        "sls x .env.production",
        "python t.py ~/.pi/agent/auth.json", "python -c \"open('%s')\"" % schluessel_ort,
    ):
        assert _gesperrt(bau, befehl), befehl


def test_r2_keine_sperre_auf_fehlende_pfade(monkeypatch, tmp_path):
    heim = _heim(monkeypatch, tmp_path)
    _, ws = _bau_welt(tmp_path)
    (ws / "sub").mkdir()
    (ws / "node_modules").mkdir()
    for name in (".env", "sub/cert.pem", "node_modules/x.key"):
        (ws / name).write_text("attrappe", encoding="utf-8")
    satz = _bau_satz(ws)  # kein Git-Ordner: Suche ueber alle Ebenen
    gelesen = _regeln(satz, "deny", "read_file")
    feste = gelesen + _regeln(satz, "deny", "write_file")
    assert all(os.path.exists(p) for p in feste), feste
    for datei in (ws / ".env", ws / "sub" / "cert.pem", heim / ".pi" / "agent" / "auth.json"):
        assert str(datei) in gelesen
    assert str(ws / "node_modules" / "x.key") not in gelesen
    # Fremd-Audit: das Werkstueck wird zusaetzlich durchsucht.
    werk = tmp_path / "werk"
    werk.mkdir()
    (werk / "w.key").write_text("attrappe", encoding="utf-8")
    argv = ca._agy_argv("agy", "m", prompt_text="x", timeout=0, workspace_root=str(ws),
                        werkstueck=str(werk))
    assert str(werk / "w.key") in _regeln(_satz(argv), "deny", "read_file")


def test_r2_zu_lange_befehlszeile_bricht_vor_dem_start_ab(monkeypatch, tmp_path):
    _heim(monkeypatch, tmp_path)
    for i in range(600):
        (tmp_path / ("schluessel_mit_langem_namen_%04d.key" % i)).write_text("a", encoding="utf-8")
    with pytest.raises(ValueError, match="32000"):
        ca._agy_argv("agy", "m", prompt_text="x", timeout=0, workspace_root=str(tmp_path))


def test_r2_bau_befehle_bleiben_frei(monkeypatch, tmp_path):
    _heim(monkeypatch, tmp_path)
    haupt, ws = _bau_welt(tmp_path)
    vorn = str(haupt).replace("\\", "/")
    satz = _bau_satz(ws)
    frei = [
        "python -m pytest tests/test_x.py -q", "git stash list", "git add .env.example",
        'git commit -m "stash und reset"', 'python -c "print(d.key)"',
        "type %s/a.py 2>/dev/null" % vorn, "cp %s/a.py b.py" % vorn, "git checkout -- a.py",
        "git -C %s status" % vorn, "cat README.md; python tool.py --key x",
        "cat notes.md %s/a.py" % vorn, "rm a.py; cat %s/a.py" % vorn,
        "rm ../../Bau_System.worktrees/x",
    ] + ["cat .env.%s" % e for e in ("example", "sample", "template", "tpl", "dist",
                                     "default", "defaults")]
    for befehl in frei:
        assert not _gesperrt(satz, befehl), befehl
    assert _gesperrt(satz, "cat .env")  # Gegenprobe: die Sperren sind geladen


def test_r2_ladebeleg_zaehlt_home_haken_nicht(monkeypatch, tmp_path, capsys):
    rc, meta, _ = _lauf(monkeypatch, tmp_path, capsys, GELADEN, heim_haken=2)
    assert rc == ca.EX_RUN_ERROR and meta["abbruch_grund"] == "agy_waechter_nicht_messbar"
    assert meta["agy_waechter"]["geladen"] is False
    rc, meta, _ = _lauf(monkeypatch, tmp_path, capsys, "I0102 loaded 3 named hooks\n",
                        heim_haken=2)
    assert rc == ca.EX_OK and meta["agy_waechter"]["geladen"] is True
    # Ein Ausfall zaehlt auch ohne command-Erlaubnis; ein fehlender Ladebeleg dann nicht.
    rc, meta, _ = _lauf(monkeypatch, tmp_path, capsys, GELADEN + AUSFALL, haken=False)
    assert rc == ca.EX_RUN_ERROR and meta["abbruch_grund"] == "agy_waechter_ausfall"
    rc, meta, _ = _lauf(monkeypatch, tmp_path, capsys, "", haken=False)
    assert rc == ca.EX_OK and meta["abbruch_grund"] is None


def test_r2_protokoll_loeschen_bricht_den_lauf_nicht_ab(monkeypatch, tmp_path, capsys):
    echt = ca.Path.unlink

    def gesperrt(pfad, *a, **kw):
        if pfad.name.startswith("protokoll_"):
            raise PermissionError("belegt")
        return echt(pfad, *a, **kw)

    monkeypatch.setattr(ca.Path, "unlink", gesperrt)
    rc, meta, err = _lauf(monkeypatch, tmp_path, capsys, GELADEN)
    assert rc == ca.EX_OK and meta["run_status"] == "ok"
    assert "WARNUNG" in err
    assert meta["agy_waechter"]["protokoll"] in meta["adapter_dateien"]


def test_r2_build_meldet_waechter_ausfall(monkeypatch, tmp_path, capsys):
    import build
    waechter = {"ausfaelle": 2, "geladen": True, "protokoll": "p.log"}
    roh_text = build.BUILD_BEGIN + json.dumps({"files": [{"path": "a.py"}]}) + build.BUILD_END
    umschlag = json.dumps({"raw_output": roh_text,
                           "meta": {"returncode": 0, "agy_waechter": waechter}})
    task = tmp_path / "task.txt"
    task.write_text("Reparatur", encoding="utf-8")
    args = types.SimpleNamespace(cli="pi", model="testmodell", task_file=str(task),
                                 out_dir=str(tmp_path), effort=None, timeout=5,
                                 bau_freigabe_override="Test-Attrappe ohne Modellaufruf")
    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet",
                        lambda *a, **kw: (0, umschlag, ""))
    # Die Zugangsliste des Rechners gehoert nicht zum Geprueften.
    monkeypatch.setattr("model_registry.pruefe_modellname", lambda *a, **kw: (True, ""))
    res = build.run_adapter("pi", "testmodell", task, 5)
    assert "WAECHTER-AUSFALL" in capsys.readouterr().err
    monkeypatch.setattr(build, "run_adapter", lambda *a, **kw: res)
    rc = build.cmd_build(args)
    bericht = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert rc == build.EX_OK and bericht["agy_waechter"] == waechter
    # Auch in der Bau-Bericht-Datei der Welle.
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, timeout=60,
                   stdin=subprocess.DEVNULL, **verborgen_kwargs())
    args.welle_id, args.set_id = "w6530", "set"
    build.cmd_build(args)
    (datei,) = tmp_path.rglob("w6530.jsonl")
    zeile = datei.read_text(encoding="utf-8").splitlines()[-1]
    assert json.loads(zeile)["agy_waechter"] == waechter


# --------------------------------------------------------------- Runde 3 (Korrekturen)


def test_r3_anbieter_fehler_behaelt_seine_ursache(monkeypatch, tmp_path, capsys):
    rc, meta, _ = _lauf(monkeypatch, tmp_path, capsys, "", stdout="", stderr="503 Anbieter",
                        returncode=1)
    assert rc == ca.EX_RUN_ERROR
    assert meta["run_status"] == "run_error" and meta["returncode"] == 1
    assert meta["abbruch_grund"] is None
    assert "503 Anbieter" in meta["stderr_tail"]
    # Leere Antwort bei rc 0 bleibt `empty` statt `agy_waechter_nicht_messbar`.
    rc, meta, _ = _lauf(monkeypatch, tmp_path, capsys, "", stdout="   ", returncode=0)
    assert (rc == ca.EX_RUN_ERROR and meta["run_status"] == "empty"
            and meta["abbruch_grund"] is None)
    # Ein echter Waechter-Ausfall bleibt auch bei rc 1 `agy_waechter_ausfall`.
    rc, meta, _ = _lauf(monkeypatch, tmp_path, capsys, GELADEN + AUSFALL, stdout="",
                        returncode=1)
    assert rc == ca.EX_RUN_ERROR and meta["abbruch_grund"] == "agy_waechter_ausfall"


def test_r3_rg_auf_lizenz_und_code_suche_bleiben_frei(monkeypatch, tmp_path):
    _heim(monkeypatch, tmp_path)
    haupt, ws = _bau_welt(tmp_path)
    vorn = str(haupt).replace("\\", "/")
    lese = _lese_satz_mit_haken(monkeypatch, ws)
    for befehl in ("rg muster LICENSE", "rg -n muster sub/LICENSE", "rg muster README"):
        assert _erlaubt(lese, befehl), befehl
    for befehl in ("rg muster scripts", "rg muster .", "rg muster docs/", "rg muster DOCS/",
                   "rg muster V2"):
        assert _gesperrt(lese, befehl), befehl

    bau = _bau_satz(ws)
    for befehl in (
        "rg item.key scripts/x.py", 'grep -n "api.key" a.py', "findstr /i item.key a.py",
        "sed -n '/api.key/p' a.py", 'awk "/api.key/" a.py', 'sls "api.key" a.py',
        "git switch main",
    ):
        assert not _gesperrt(bau, befehl), befehl
    for befehl in (
        "rg token .env", "grep x sub/probe.key", r"type sub\probe.key",
        'rg "item.key" .env', 'grep -n "api.key" sub/probe.key',
        "git -C %s switch main" % vorn, "cd %s && git switch -c x" % vorn,
    ):
        assert _gesperrt(bau, befehl), befehl


# --------------------------------------------------------------- Runde 4 (Hauptordner, Namen)


def _git(*argumente):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", *argumente], check=True, timeout=60,
                   stdin=subprocess.DEVNULL, **verborgen_kwargs())


def test_r4_hauptordner_kommt_von_git(monkeypatch, tmp_path):
    _heim(monkeypatch, tmp_path)
    haupt = tmp_path / "anderswo" / "ks-bau" / "_haupt"
    ws = tmp_path / "arbeit" / "tickets" / "1"
    haupt.mkdir(parents=True)
    ws.parent.mkdir(parents=True)
    _git("init", "-q", str(haupt))
    _git("-C", str(haupt), "commit", "-q", "--allow-empty", "--no-verify", "-m", "x")
    _git("-C", str(haupt), "worktree", "add", "-q", str(ws))

    satz = _bau_satz(ws)
    schreiben = {os.path.normcase(p) for p in _regeln(satz, "deny", "write_file")}
    assert os.path.normcase(os.path.realpath(haupt)) in schreiben
    assert os.path.normcase(os.path.realpath(ws)) not in schreiben
    vorn = os.path.realpath(haupt).replace("\\", "/")
    for befehl in (
        "rm %s/a.py" % vorn, "echo a > %s/a.py" % vorn, "push-location %s; del a.py" % vorn,
        "sl %s; del a.py" % vorn, "chdir %s && del a.py" % vorn,
        "unzip x.zip -d %s" % vorn, "Expand-Archive x.zip %s" % vorn,
        "tar -xf x.tar -C %s" % vorn, "curl -o %s/a u" % vorn,
        "Invoke-WebRequest u -OutFile %s/a" % vorn, "iwr u -OutFile %s/a" % vorn,
        "wget -P %s u" % vorn, "unlink %s/a.py" % vorn, "install a.py %s/a.py" % vorn,
        "sed -E -i s/a/b/ %s/a.py" % vorn,
    ):
        assert _gesperrt(satz, befehl), befehl
    assert not _gesperrt(satz, "rm %s/a.py" % str(ws).replace("\\", "/"))

    # Ein normaler Klon bleibt beschreibbar, auch aus einem Unterordner heraus.
    klon = tmp_path / "klon"
    (klon / "sub").mkdir(parents=True)
    _git("init", "-q", str(klon))
    for ort in (klon, klon / "sub"):
        regeln = map(os.path.normcase, _regeln(_bau_satz(ort), "deny", "write_file"))
        assert os.path.normcase(os.path.realpath(klon)) not in regeln, ort


def test_r4_vorhandene_geheimnis_namen_sind_auch_in_der_shell_gesperrt(monkeypatch, tmp_path):
    _heim(monkeypatch, tmp_path)
    _, ws = _bau_welt(tmp_path)
    befehle = ("Get-Content .env.private", "rg x .env.credentials", "cat sub/.env.private")
    ohne = _bau_satz(ws)
    for befehl in befehle:  # Gegenprobe: ohne Datei steht der Name in keiner Sperre
        assert not _gesperrt(ohne, befehl), befehl

    (ws / "sub").mkdir()
    for name in (".env.private", "sub/.env.private", ".env.credentials"):
        (ws / name).write_text("attrappe", encoding="utf-8")
    gesucht = []
    echt = ca._agy_dateinamen
    monkeypatch.setattr(ca, "_agy_dateinamen", lambda o: gesucht.append(o) or echt(o))
    satz = _bau_satz(ws)
    assert gesucht == [str(ws)]
    for befehl in befehle:
        assert _gesperrt(satz, befehl), befehl
    assert not _gesperrt(satz, "cat README.md")
