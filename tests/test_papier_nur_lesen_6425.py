"""#6425: Papier bleibt fuer Helfer lesbar, ist aber kein Schreibziel.

Runde 5, vorab RED: Move-Ziele umgehen den OpenCode-Riegel; deutsche
Anfuehrungszeichen und URLs werden als lokale Plan-Pfade fehlgedeutet.
Betroffen: opencode_gate_adapter, brief_preflight, dessen Referenz und diese Tests.
Abhaengigkeiten: _v4a_patch, mainfolder, JS-Plugin; unveraendert. Anfangsstand sauber.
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
    import modellkarte
    # Nur die Karten-Systemgrenze kennt den synthetischen Testnamen;
    # die gepruefte Papier-/Werkzeug-Sperre bleibt der echte Adapter-Code.
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: {
        ("claude", "probe"): {"freigabe": {"bau", "pruefung", "routing", "code-review"}}})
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
@pytest.mark.parametrize("rolle", ["bauer", "test-schreiber", "kontra", "pruefer-audit",
                                   "messung", "smoke"])
@pytest.mark.parametrize("bau", [False, True])
def test_claude_leseregel_fuer_bauer_und_pruefer(lauf, rolle, bau, quelle):
    """Nachbar test_claude_argv_bau_modus_haengt_befehls_liste_an_allowedtools:
    prueft Befehle, nicht Papier-Lesen durch cmd_run (Plan Vertrag 1).
    """
    run, w = lauf
    w.herkunft["papier_root"] = quelle
    # Harness-Vergleich behaelt die Pruef-Art auch mit Mess-Rolle.
    extra = {"pruef_art": "audit"} if rolle in ("messung", "smoke") else {}
    argv, kw = run(lauf_rolle=rolle, erlaube_datei_schreiben=bau, **extra)
    assert kw["extra_env"]["KS_NUR_LESEN_ORDNER"] == str(w.papier_root)
    assert _regel(w.papier_root) in argv
    assert argv.count("--allowedTools") == 1
    # V7: bestehendes --add-dir fuer den Steuerbaum bleibt; nur Papier darf keines bekommen.
    assert str(w.papier_root).replace("\\", "/") not in argv
    if bau:
        start = argv.index("--allowedTools") + 1
        ende = next((i for i in range(start, len(argv)) if argv[i].startswith("--")), len(argv))
        assert set(ca.CLAUDE_BAU_BEFEHLS_REGELN) <= set(argv[start:ende])


@pytest.mark.parametrize("fall", ["rolle", "messung", "smoke", "gleich", "unterhalb", "quelle", "tools", "profil", "leerprofil", "begrenzt", "review"])
def test_claude_keine_leseregel_sonst(lauf, fall):
    """Nachbar test_cmd_run_claude_ohne_werkzeug_satz_unveraendert:
    prueft keinen Papier-Kontext/Profil-Ausschluss (Plan Vertrag 2).
    """
    run, w = lauf
    extra = {}
    if fall == "rolle":
        extra["lauf_rolle"] = "worker"
    elif fall in ("messung", "smoke"):
        extra["lauf_rolle"] = fall  # Ohne Pruef-Art keine neue Papier-Sperre.
    elif fall == "gleich":
        w.papier_root = w.workspace_root
    elif fall == "unterhalb":
        w.workspace_root = w.papier_root / "teil"
        w.workspace_root.mkdir()
    elif fall == "begrenzt":
        # Treue verlangt zwei Fachpapiere direkt im expliziten Jobordner.
        pfade = [w.workspace_root / name for name in ("plan.md", "auftrag.md")]
        for pfad in pfade:
            pfad.write_text("Probe", encoding="utf-8")
        extra.update(pruef_art="treue", papier_datei=[str(p) for p in pfade])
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
    if fall in ("rolle", "messung", "smoke", "gleich", "unterhalb", "quelle"):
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
    papier = (tmp_path / "papier").as_posix()
    if windows:
        papier = papier.replace("/", "\\")
    monkeypatch.setenv("KS_NUR_LESEN_ORDNER", papier)
    pfad = (tmp_path / "PAPIER" / "plan.md").as_posix()
    if windows:
        pfad = pfad.replace("/", "\\")
    urteil = mf.pruefe_edit(pfad, str(tmp_path))
    assert urteil.blockiert and urteil.art == "nur_lesen"
    assert mf.pruefe_edit("papier/plan.md", str(tmp_path)).blockiert
    assert mf.pruefe_edit("papier/teil/../plan.md", str(tmp_path)).blockiert
    assert not mf.pruefe_shell("git log 2>&1", str(tmp_path / "papier")).blockiert
    shell_pfad = pfad if tmp_path.drive else (tmp_path / "PAPIER" / "plan.md").as_posix()
    assert mf.pruefe_shell('echo neu > "' + shell_pfad + '"', str(tmp_path)).blockiert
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


def _punkt25(tmp_path, monkeypatch, text="", **kw):
    import brief_preflight as bp
    papier = tmp_path / "papier"
    papier.mkdir(exist_ok=True)
    monkeypatch.setattr(bp, "_p19_papier_wurzel", lambda root: str(papier))
    _, rows = bp.self_check(text, "probe", "ticket-1", str(tmp_path), str(tmp_path),
                            None, None, None, lese_lauf=True, **kw)
    return next(row for row in rows if row[0] == 25)


@pytest.mark.parametrize("fall", ["fehlt", "relativ", "systemexit", "unlesbar", "plan_papier", "fett", "link", "anfuehrung"])
def test_self_check_hinweis(tmp_path, monkeypatch, fall):
    """Nachbar test_self_check_good_brief_exit0_with_urteil prueft keine Plan-Lesbarkeit."""
    import brief_preflight as bp
    papier = tmp_path / "papier"
    papier.mkdir()
    plan = papier / "docs" / "MEMO_probe.md"
    plan.parent.mkdir()
    plan.write_text("Plan", encoding="utf-8")
    if fall == "systemexit":
        def wurzel(root):
            raise SystemExit("keine Wurzel")
        monkeypatch.setattr(bp, "_p19_papier_wurzel", wurzel)
    else:
        monkeypatch.setattr(bp, "_p19_papier_wurzel", lambda root: str(papier))
    if fall == "unlesbar":
        original = Path.read_bytes
        def lesen(path):
            if path == plan:
                raise PermissionError("gesperrt")
            return original(path)
        monkeypatch.setattr(Path, "read_bytes", lesen)
    kw = {"plan_papiere": ["MEMO_fehlt.md"]} if fall == "plan_papier" else {}
    text = "docs/MEMO_fehlt.md" if fall == "fehlt" else "docs/MEMO_probe.md"
    if fall == "fett":
        text = "**docs/MEMO_fehlt.md**"
    elif fall == "link":
        text = "[docs/MEMO_fehlt.md](ziel)"
    elif fall == "anfuehrung":
        text = "„docs/MEMO_probe.md“"
    _, rows = bp.self_check(text, "probe", "ticket-1", str(tmp_path), str(tmp_path),
                            None, None, None, lese_lauf=True, **kw)
    row = next(row for row in rows if row[0] == 25)
    assert row[1] == bp._SC_BEDINGT
    if fall in ("relativ", "anfuehrung"):
        assert str(plan) in row[3]
        assert "nicht lesbar" not in row[3]


@pytest.mark.parametrize("fall", ["absolut", "lokal", "parameter_relativ", "leer"])
def test_self_check_ohne_hinweis(tmp_path, monkeypatch, fall):
    """Nachbar test_self_check_hinweis: absolut lesbar darf keinen Hinweis erzeugen."""
    import brief_preflight as bp
    papier = tmp_path / "papier"
    papier.mkdir()
    plan = (tmp_path / "docs" if fall == "lokal" else papier) / "KONZEPT_probe.md"
    plan.parent.mkdir(exist_ok=True)
    plan.write_text("Plan", encoding="utf-8")
    text = str(plan) if fall == "absolut" else "docs/" + plan.name if fall == "lokal" else ""
    kw = {"plan_docs": [plan.name]} if fall == "parameter_relativ" else {}
    assert _punkt25(tmp_path, monkeypatch, text, **kw)[1] == bp._SC_GREEN


@pytest.mark.parametrize("text", ["docs/x/BAUPLAN_*.md", "MEMO_x.md",
                                "docs/KONZEPT_?.md", "docs/MEMO_[ab].md",
                                "https://example.invalid/docs/MEMO_probe.md"])
def test_self_check_keine_pfadangabe(tmp_path, monkeypatch, text):
    """Nachbar test_self_check_ohne_hinweis prueft keine Muster/blossen Namen."""
    import brief_preflight as bp
    assert _punkt25(tmp_path, monkeypatch, text)[1] == bp._SC_GREEN


@pytest.mark.parametrize("rc", [0, 2])
def test_starter_zeigt_hinweis(tmp_path, monkeypatch, capsys, rc):
    """Nachbar test_self_check_hinweis prueft nicht die Starter-Ausgabe bei Exit 0/2."""
    import brief_preflight as bp
    import graph_starter as gs
    def check(cmd):
        print("25. ⟳ BEDINGT Plan-Papier lesbar: Hinweis: Plan fehlt")
        return rc
    monkeypatch.setattr(bp, "main", check)
    monkeypatch.setattr(gs, "_plan_doc_liste", lambda args: [])
    args = SimpleNamespace(fortsetzen=None, build_task_file=str(tmp_path / "brief.md"),
                           welle_id="probe", set_id="ticket-1")
    gs._hinweis_auftrag_self_check(args, None)
    ausgabe = capsys.readouterr().out
    assert "Plan-Papier lesbar" in ausgabe and "Plan fehlt" in ausgabe
    assert ("self-check OK." if rc == 0 else "self-check Exit 2") in ausgabe


@pytest.mark.parametrize("aktion", ["add", "move"])
@pytest.mark.parametrize("tool", ["patch", "apply_patch"])
def test_opencode_patch_prozess(tmp_path, monkeypatch, tool, aktion):
    """Nachbar test_opencode prueft edit/write, nicht patchText (Plan Vertrag 5).

    V1: Echter Prozess belegt fuer beide Namen den Adapter-Einstieg und Exit-Code.
    """
    papier = tmp_path / "papier"
    monkeypatch.setenv("KS_NUR_LESEN_ORDNER", str(papier))
    adapter = Path(mf.__file__).resolve().parents[1] / "opencode_gate_adapter.py"
    for ziel, rc, grund in [(papier / "plan.md", 2, mf.NUR_LESEN_GRUND),
                            (tmp_path / "Bau_System" / "plan.md", 2, mf.HAUPTORDNER_GRUND),
                            (tmp_path / "werk" / "plan.md", 0, None)]:
        if aktion == "move":
            patch = ("*** Begin Patch\n*** Update File: quelle.md\n*** Move to: "
                     + ziel.as_posix() + "\n@@\n-alt\n+Plan\n*** End Patch\n")
        else:
            patch = "*** Begin Patch\n*** Add File: " + ziel.as_posix() + "\n+Plan\n*** End Patch\n"
        result = subprocess.run([sys.executable, str(adapter)], input=json.dumps({
            "tool": tool, "args": {"patchText": patch}, "cwd": str(tmp_path)}),
            text=True, capture_output=True, encoding="utf-8", timeout=30)
        assert result.returncode == rc, (result.stdout, result.stderr)
        if grund:
            urteil = json.loads(result.stdout)
            assert urteil["decision"] == "block" and grund in urteil["reason"]
        else:
            assert not result.stdout.strip()


@pytest.mark.parametrize("tool", ["patch", "apply_patch"])
def test_opencode_plugin_reicht_patch_weiter(tmp_path, monkeypatch, tool):
    """Nachbar test_registered_v2_gate: patch fehlt dort im echten JS-Hook.

    30 s: vorhandener Plugin-Test-Haengeschutz, kein Laufzeit-Limit fuer Helfer.
    """
    import shutil
    node = shutil.which("node")
    assert node, "Node wird fuer den echten Plugin-Aufruf benoetigt"
    papier = tmp_path / "papier"
    monkeypatch.setenv("KS_NUR_LESEN_ORDNER", str(papier))
    plugin = Path(__file__).resolve().parents[1] / ".opencode/plugins/ks_gate_hook/index.js"
    script = r'''
const plugin = (await import(process.argv[1])).default;
let handler;
await plugin.setup({location:{directory:process.argv[2]}, tool:{hook:(name, fn)=>{
  if(name !== "execute.before") throw Error("wrong hook");
  handler=fn;
}}});
if (!handler) throw Error("no gate registered");
const results=[];
for (const event of JSON.parse(process.argv[3])) {
  try { await handler(event); results.push({denied:false}); }
  catch(e) { results.push({denied:true, reason:e.message}); }
}
console.log(JSON.stringify(results));
'''
    events = [{"tool": tool, "input": {"patchText":
        "*** Begin Patch\n*** Add File: " + ziel.as_posix() + "\n+Plan\n*** End Patch\n"}}
        for ziel in (papier / "plan.md", tmp_path / "Bau_System" / "plan.md",
                     tmp_path / "werk" / "plan.md")]
    result = subprocess.run([node, "--input-type=module", "-e", script,
        plugin.as_uri(), str(tmp_path), json.dumps(events)], stdin=subprocess.DEVNULL,
        capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stderr
    actual = json.loads(result.stdout)
    assert [row["denied"] for row in actual] == [True, True, False], actual
    for row, grund in zip(actual, (mf.NUR_LESEN_GRUND, mf.HAUPTORDNER_GRUND)):
        assert "KS_GATE_DENY:" in row["reason"] and grund in row["reason"]
