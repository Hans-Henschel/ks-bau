"""#6425: Papier bleibt fuer Helfer lesbar, ist aber kein Schreibziel.

Vorab RED: cmd_run gibt Claude heute keine Read-Regel fuer Ticket-Papier.
Betroffen: cli_adapter, mainfolder-Kern/Huelle, build; Abhaengigkeiten:
Wurzel-Aufloeser, ShellWriteScan und die fuenf unveraenderten Hook-Adapter.
Anfangsstand dieser Dateien: sauber; neue Testdatei: leer.
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import cli_adapter as ca
import build
import wurzeln
from hooks.checks import mainfolder as mf


@pytest.fixture
def lauf(tmp_path, monkeypatch):
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    monkeypatch.setenv("KS_VERTEILER", "0")
    monkeypatch.chdir(tmp_path)
    papier = tmp_path / "papier"
    werk = tmp_path / "werk"
    papier.mkdir()
    werk.mkdir()
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Lies den Plan.", encoding="utf-8")
    w = SimpleNamespace(papier_root=papier, workspace_root=werk, control_root=werk,
                        meldungen=[], herkunft={"papier_root": wurzeln.QUELLE_TICKET_PAPIER,
                        "workspace_root": wurzeln.QUELLE_PARAMETER})
    monkeypatch.setattr(ca.wurzeln, "aufloesen", lambda *a, **kw: w)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-bin")
    gesehen = []

    def spawn(argv, stdin, timeout, **kw):
        gesehen.append((argv, kw))
        if kw.get("cli") == "pi":
            kw["puls"].pi_settled = True
        return "ok", "", 0

    monkeypatch.setattr(ca, "_spawn", spawn)

    def run(cli="claude", **extra):
        args = dict(cli=cli, model="probe", prompt_file=str(prompt), effort=None,
                    timeout=0, lauf_rolle="bauer", workspace_root=str(werk))
        args.update(extra)
        if args.get("claude_code_review"):
            prompt.write_text("/code-review medium --max-findings all " + "a" * 40 + ".." + "b" * 40, encoding="utf-8")
        assert ca.cmd_run(SimpleNamespace(**args)) == ca.EX_OK
        assert gesehen
        return gesehen.pop()

    return run, w


def _regel(pfad):
    p = str(pfad).replace("\\", "/")
    if len(p) > 1 and p[1] == ":":
        p = p[0].lower() + p[2:]
    return "Read(//" + p.lstrip("/") + "/**)"


@pytest.mark.parametrize("quelle", [wurzeln.QUELLE_TICKET_PAPIER, wurzeln.QUELLE_UMGEBUNG])
@pytest.mark.parametrize("rolle", ["bauer", "test-schreiber", "kontra", "pruefer-audit"])
@pytest.mark.parametrize("bau", [False, True])
def test_claude_leseregel_fuer_bauer_und_pruefer(lauf, rolle, bau, quelle):
    """Nachbar test_claude_argv_bau_modus_haengt_befehls_liste_an_allowedtools:
    prueft Befehle, nicht Papier-Lesen durch cmd_run (Plan Vertrag 1).
    """
    run, w = lauf
    w.herkunft["papier_root"] = quelle
    argv, _ = run(lauf_rolle=rolle, erlaube_datei_schreiben=bau)
    assert _regel(w.papier_root) in argv
    assert argv.count("--allowedTools") == 1
    # V7: bestehendes --add-dir fuer den Steuerbaum bleibt; nur Papier darf keines bekommen.
    assert str(w.papier_root).replace("\\", "/") not in argv
    if bau:
        start = argv.index("--allowedTools") + 1
        ende = next((i for i in range(start, len(argv)) if argv[i].startswith("--")), len(argv))
        assert set(ca.CLAUDE_BAU_BEFEHLS_REGELN) <= set(argv[start:ende])


@pytest.mark.parametrize("fall", ["rolle", "gleich", "quelle", "tools", "profil", "leerprofil", "review"])
def test_claude_keine_leseregel_sonst(lauf, fall):
    """Nachbar test_cmd_run_claude_ohne_werkzeug_satz_unveraendert:
    prueft keinen Papier-Kontext/Profil-Ausschluss (Plan Vertrag 2).
    """
    run, w = lauf
    extra = {}
    if fall == "rolle":
        extra["lauf_rolle"] = "router"
    elif fall == "gleich":
        w.papier_root = w.workspace_root
    elif fall == "quelle":
        w.herkunft["papier_root"] = wurzeln.QUELLE_PARAMETER
    elif fall == "tools":
        extra["claude_werkzeuge"] = "Read"
    elif fall in ("profil", "leerprofil"):
        extra["nur_web" if fall == "profil" else "ohne_werkzeuge"] = True
    else:
        extra.update(claude_code_review=True, lauf_rolle="pruefer-audit", claude_setting_sources="user")
    argv, kw = run(**extra)
    assert not any(str(a).startswith("Read(//") for a in argv)
    if fall in ("rolle", "gleich", "quelle"):
        assert "KS_NUR_LESEN_ORDNER" not in kw.get("extra_env", {})


@pytest.mark.parametrize("pfad", ["C:\\a\\b", "/home/x"])
def test_claude_pfaddarstellung(pfad, monkeypatch):
    """Nachbar test_claude_argv_shape prueft kein laufwerksabsolutes Read-Muster."""
    monkeypatch.setattr(ca, "_claude_fremd_stellung", lambda p: (True, ""))
    argv = ca._claude_argv("fake", "probe", bau_modus=True, lese_ordner=pfad)
    assert argv.count("--allowedTools") == 1
    assert argv.index(_regel(pfad)) < argv.index("--disallowedTools")
    with pytest.raises(ValueError):
        ca._claude_argv("fake", "probe", bau_modus=True, freigaben=["Read"], lese_ordner=pfad)


@pytest.mark.parametrize("cli", ["claude", "agy", "opencode", "pi"])
def test_kind_umgebung_traegt_ordner(lauf, monkeypatch, tmp_path, cli):
    """Nachbar test_6053_agy_startet_im_steuerbaum prueft CWD, nicht Schreibschutz-Env."""
    run, w = lauf
    if cli in ("agy", "opencode", "pi"):
        fake = tmp_path / "fake.py"
        fake.write_text("", encoding="utf-8")
        monkeypatch.setenv("KS_FAKE_CLI", str(fake))
    if cli == "opencode":
        rollen = w.workspace_root / ".opencode" / "agent"
        rollen.mkdir(parents=True)
        (rollen / "ks-maschine.md").write_text("---\ndescription: Probe\nmode: all\n---\nProbe", encoding="utf-8")
    _, kw = run(cli, erlaube_datei_schreiben=True)
    assert kw["extra_env"]["KS_NUR_LESEN_ORDNER"] == str(w.papier_root)
    if cli == "agy":
        assert kw["extra_env"]["AGY_CLI_DISABLE_AUTO_UPDATE"] == "true"
    if cli == "opencode":
        assert ca.DIENST_SPERRE_ENV in kw["extra_env"]


@pytest.mark.parametrize("kind", ["datei", "ordner"])
def test_out_dir_im_papier_sperrt_nicht(lauf, kind):
    """Nachbar test_j_out_dir_im_hauptordner_blockt_vor_modell_aufruf:
    prueft Hauptordner, nicht erlaubten Papier-Bau (Plan Vertrag 4).
    """
    run, w = lauf
    ziel = w.papier_root / "teil" if kind == "datei" else w.papier_root
    _, kw = run(out_dir=str(ziel))
    assert "KS_NUR_LESEN_ORDNER" not in kw.get("extra_env", {})
    _, kw = run(out_dir=str(w.papier_root.with_name("papier2")))
    assert kw["extra_env"]["KS_NUR_LESEN_ORDNER"] == str(w.papier_root)


@pytest.mark.parametrize("windows", [False, True])
def test_waechter_sperrt_nur_im_ordner(tmp_path, monkeypatch, windows):
    """Nachbar test_hauptordner_edit_blockt prueft keine dynamische Papier-Wurzel."""
    papier = str(tmp_path / "papier")
    if windows:
        papier = papier.replace("/", "\\")
    monkeypatch.setenv("KS_NUR_LESEN_ORDNER", papier)
    pfad = str(tmp_path / "PAPIER" / "plan.md")
    if windows:
        pfad = pfad.replace("/", "\\")
    urteil = mf.pruefe_edit(pfad, str(tmp_path))
    assert urteil.blockiert and urteil.art == "nur_lesen"
    assert mf.pruefe_edit("papier/plan.md", str(tmp_path)).blockiert
    assert mf.pruefe_shell('echo neu > "' + pfad + '"', str(tmp_path)).blockiert
    assert not mf.pruefe_shell('echo neu > "' + str(tmp_path / "papier2" / "plan.md") + '"', str(tmp_path)).blockiert
    assert not mf.pruefe_edit(str(tmp_path / "papier2" / "plan.md"), str(tmp_path)).blockiert
    assert not mf.pruefe_shell('python eigenes_skript.py', str(tmp_path)).blockiert
    if tmp_path.drive:
        posix = "/" + tmp_path.drive[0].lower() + pfad.replace("\\", "/")[2:]
        assert mf.pruefe_edit(posix, str(tmp_path)).blockiert
        assert mf.pruefe_shell('echo neu > "' + posix + '"', str(tmp_path)).blockiert


def test_ohne_variable_wie_heute(tmp_path, monkeypatch):
    """Nachbar test_eigener_ticket_ordner_bleibt_frei: keine Env-Ruecknahme."""
    monkeypatch.delenv("KS_NUR_LESEN_ORDNER", raising=False)
    ziel = str(tmp_path / "papier" / "plan.md")
    assert not mf.pruefe_edit(ziel, str(tmp_path)).blockiert
    assert not mf.pruefe_shell('echo neu > "' + ziel + '"', str(tmp_path)).blockiert


def test_hook_prozess_sperrt_statt_ausfall(tmp_path, monkeypatch):
    """Nachbar test_ein_skript_bedient_edit_und_shell prueft nicht Papier-Grund/Exit."""
    papier = tmp_path / "papier"
    monkeypatch.setenv("KS_NUR_LESEN_ORDNER", str(papier))
    hook = Path(mf.__file__).resolve().parents[1] / "mainfolder_protect_block.py"
    for tool, eingabe in [("Write", {"file_path": str(papier / "plan.md")}),
                           ("Bash", {"command": 'echo neu > "' + str(papier / "plan.md") + '"'})]:
        p = subprocess.run([sys.executable, str(hook)], input=json.dumps({
            "tool_name": tool, "tool_input": eingabe, "cwd": str(tmp_path)}),
            text=True, capture_output=True, timeout=30, env=os.environ.copy())
        assert p.returncode == 2, (p.stdout, p.stderr)
        assert json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_build_reicht_out_dir_weiter(tmp_path, monkeypatch):
    """Nachbar test_w1c_run_adapter_traegt_lauf_rolle prueft nicht out-dir ohne Verteiler."""
    import adapter_puls
    import verteiler
    monkeypatch.setattr(verteiler, "aktiv", lambda: False)
    gesehen = []

    def warte(argv, *a, **kw):
        gesehen.append(argv)
        return 0, json.dumps({"raw_output": "ok", "meta": {"returncode": 0}}), ""

    monkeypatch.setattr(adapter_puls, "warte_beobachtet", warte)
    build.run_adapter("claude", "probe", str(tmp_path / "prompt"), 0, out_dir=tmp_path)
    assert gesehen[0][gesehen[0].index("--out-dir") + 1] == str(tmp_path.resolve())
    gesehen.clear()
    echt = build.run_adapter

    def adapter(*a, **kw):
        assert kw["out_dir"] == tmp_path
        return echt(*a, **kw)

    monkeypatch.setattr(build, "run_adapter", adapter)
    args = SimpleNamespace(cli="claude", model="probe", timeout=0, effort=None)
    # Ein synthetischer leerer Bericht reicht: geprueft wird der echte Transportweg.
    build._cmd_build_inner(args, "Lies den Plan.", tmp_path, None, None, None)
    assert gesehen[0][gesehen[0].index("--out-dir") + 1] == str(tmp_path.resolve())
