#!/usr/bin/env python3
"""Tests fuer scripts/cli_adapter.py (W-NEU-ADAPTER-SLIM-1, der MECHANISMUS).

Modelle/Subprozesse gemockt — KEINE echten CLI-Calls. Deckt:
  * Geheimnis-Riegel blockt fail-closed VOR dem Senden (Exit 2, beweisbar NICHTS gesendet)
  * Geheimnis-Riegel auf der AUSGABE (Exit 2)
  * Binary nicht gefunden -> Exit 4
  * Happy-Path mit gemocktem Subprozess -> sauberes JSON auf stdout, Exit 0

Lauffaehig ohne pytest:  python tests/test_cli_adapter.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import cli_adapter as ca  # noqa: E402
import model_registry  # noqa: E402
import adapter_puls  # noqa: E402
from clean_child_env import clean_child_env  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
from _ort_hilfe import PROBE_ORT  # noqa: E402


def _oc_v2_base():
    return {"plugins": [*(str((_REPO / '.opencode/plugins' / name).resolve()) for name in (
                'ks_gate_hook', 'ks_kontext_melder',
                'ks_wieder', 'ks_session_title', 'ks_bericht')),
                        "-ks-disziplin-reminder"],
            "small_model": model_registry.OPENCODE_TITEL_MODELL}


@pytest.fixture(autouse=True)
def _gate_loader_boundary(monkeypatch):
    # These tests replace Popen/run at the CLI boundary. Loading Node here would
    # hit those unrelated fakes. Real loader/registration failures are covered
    # by test_oc_gate_v2.py and live_oc_gate_v2.py, not stubbed there.
    monkeypatch.setattr(ca, "_opencode_v2_gate", lambda: (_REPO / ".opencode/plugins/ks_gate_hook").resolve())
    # W-MW-4f: Nur diese expliziten Namen an ersetzten Prozessgrenzen sind
    # Testmodelle. Die echten nachgelagerten Konto-/Werkzeug-/Lese-Riegel
    # bleiben erreichbar; darf_starten selbst wird nicht ersetzt.
    import modellkarte
    karte = modellkarte.kategorie_quelle()
    testpaare = (
        ("pi", "fixture/model"), ("opencode", "fixture/unbekannt"),
        ("claude", "m"), ("claude", "opencode-go/glm-5.3-flash"),
        ("agy", "opencode-go/glm-5.3-flash"), ("agy", "agy/gemini-3.6-flash-low"),
        ("gibtsnicht", "opencode-go/glm-5.3-flash"),
        ("pi", "commandcode/google/gemini-4-neon"),
        ("opencode", "commandcode/google/gemini-3.8-flash"),
        ("opencode", "deepseek/deepseek-flash"), ("pi", "zai/glm-5.2"),
        *((cli, "prov/m") for cli in ("opencode", "claude", "pi")),
    )
    for cli, model in testpaare:
        karte[(cli, model)] = dict(freigabe={"bau", "routing", "recon", "pruefung"}, basismodell=model)
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: karte)


def test_3297_pruefer_pi_rollenprofil_und_kommandozeile():
    try:
        _, tools = ca._pi_rollenprofil("ks-pruefer", str(_REPO))
        assert tools == "read,grep,find,ls,bash"
        argv = ca._pi_argv("fixture-pi", "fixture/model", None,
                           "ks-pruefer", workspace_root=str(_REPO))
        actual = argv[argv.index("--tools") + 1].split(",")
        assert set(actual) == {"read", "grep", "find", "ls", "bash"}
        assert "write" not in actual and "edit" not in actual
    finally:
        ca._pi_temp_aufraeumen()


@pytest.mark.parametrize("bau_modus,erwartet", [
    (True, "read,bash,edit,write"), (False, "read,grep,find,ls"),
])
def test_3297_pi_bau_mapping_unveraendert(tmp_path, bau_modus, erwartet):
    rollen = tmp_path / ".opencode" / "agent"
    rollen.mkdir(parents=True)
    (rollen / "ks-bau-test.md").write_text(
        "---\npermission:\n  edit: allow\n  bash: allow\ntools:\n"
        "  write: true\n  edit: true\n  bash: true\n---\nBaurolle\n",
        encoding="utf-8")
    try:
        argv = ca._pi_argv("fixture-pi", "fixture/model", None, "ks-bau-test",
                           workspace_root=str(tmp_path), bau_modus=bau_modus)
        assert argv[argv.index("--tools") + 1] == erwartet
    finally:
        ca._pi_temp_aufraeumen()


@pytest.mark.parametrize("recht", ["deny", "ask", None])
def test_3297_pi_shell_braucht_ausdrueckliches_allow(recht):
    tools = ca._pi_werkzeuge({"tools": {"write": False, "edit": False, "bash": True},
                             "permission": {"bash": recht}}, "fixture", False)
    assert tools == "read,grep,find,ls"


def _3297_pi_strom_lauf(monkeypatch, tmp_path, strom, ganz=False, papier_datei=None, **extra):
    """Real cmd_run -> _spawn -> byte reader; only the foreign process is fake."""
    chunks = [strom.encode("utf-8")] if ganz else _utf8_chunks(strom)
    proc = _FakeProcEndlich(stdout=chunks)
    proc.returncode = 0
    monkeypatch.setattr(ca.lastsicht, "starte", lambda *a, **kw: proc)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fixture-pi")
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Pruefe nur lesend.", encoding="utf-8")
    try:
        code, out = _run_capture(_args(str(prompt), cli="pi", model="fixture/model",
                                     workspace_root=str(tmp_path), control_root=str(_REPO),
                                     papier_datei=papier_datei, **extra))
    finally:
        ca._pi_temp_aufraeumen()
    return code, json.loads(out)


def _3297_pi_antwort(text):
    return json.dumps({"type": "message_end", "message": {
        "role": "assistant", "stopReason": "stop", "content": [
            {"type": "text", "text": text}]}}) + "\n"


@pytest.mark.parametrize("ganz", [False, True])
@pytest.mark.parametrize("zeilenende", [False, True])
def test_3297_pi_agent_end_groesser_1mib_ist_keine_antwort(
        monkeypatch, tmp_path, ganz, zeilenende):
    # A conversation copy includes system/user content, NOT another answer.
    history = json.dumps({"type": "agent_end", "messages": [
        {"role": "system", "content": "s" * (ca.PI_ZEILE_MAX + 1000)},
        {"role": "assistant", "content": [{"type": "text", "text": "DUPLIKAT"}]}]})
    assert len(history.encode("utf-8")) > ca.PI_ZEILE_MAX
    # Place the answer AFTER a discarded tail in the newline case; without a
    # final newline, the prior answer must survive EOF just as well.
    settled = '{"type":"agent_settled","aborted":false}\n'
    strom = (history + "\n" + _3297_pi_antwort("VERDIKT GO") + settled if zeilenende
             else _3297_pi_antwort("VERDIKT GO") + settled + history)
    code, envelope = _3297_pi_strom_lauf(monkeypatch, tmp_path, strom, ganz)
    assert code == ca.EX_OK
    assert envelope["raw_output"] == "VERDIKT GO"
    assert envelope["meta"]["run_status"] == "ok"
    assert envelope["meta"]["abbruch_grund"] is None


@pytest.mark.parametrize("ganz", [False, True])
@pytest.mark.parametrize("typ", [
    "tool_execution_update", "tool_execution_end", "message_start", "message_end", "turn_end", "alle",
])
def test_5812_pi_uebergrosse_werkzeug_zeilen_sind_keine_antwort(
        monkeypatch, tmp_path, ganz, typ):
    # Unlike agent_end history, read output is repeated in several event shapes.
    result = {"role": "toolResult", "toolCallId": "read-5812", "toolName": "read",
              "content": [{"type": "text", "text": "x" * (ca.PI_ZEILE_MAX + 1000)}]}
    typen = ("tool_execution_update", "tool_execution_end", "message_start", "message_end", "turn_end")
    zeilen = []
    for ereignis_typ in typen if typ == "alle" else (typ,):
        if ereignis_typ.startswith("tool_execution_"):
            event = {"type": ereignis_typ, "toolCallId": "read-5812", "toolName": "read",
                     "partialResult" if ereignis_typ.endswith("update") else "result": result}
        elif ereignis_typ == "turn_end":
            event = {"type": ereignis_typ, "message": result, "toolResults": [result]}
        else:
            event = {"type": ereignis_typ, "message": result}
        zeile = json.dumps(event)
        assert len(zeile.encode("utf-8")) > ca.PI_ZEILE_MAX
        zeilen.append(zeile)
    strom = ("\n".join(zeilen) + "\n" + _3297_pi_antwort("ANTWORT VOLLSTAENDIG")
             + '{"type":"agent_settled","aborted":false}\n')
    code, envelope = _3297_pi_strom_lauf(monkeypatch, tmp_path, strom, ganz)
    assert code == ca.EX_OK
    assert envelope["meta"]["run_status"] == "ok"
    assert envelope["meta"]["abbruch_grund"] is None
    assert envelope["raw_output"] == "ANTWORT VOLLSTAENDIG"


@pytest.mark.parametrize("ganz", [False, True])
@pytest.mark.parametrize("fremd", [True, False])
@pytest.mark.parametrize("bekannte_reihenfolge", [True, False])
def test_5812_verworfene_leseausgabe_zaehlt_als_fremd_gelesen(
        monkeypatch, tmp_path, capsys, request, ganz, fremd, bekannte_reihenfolge):
    # The existing oversized-tool test has no read proof: drive cmd_run with
    # real correlation and verify the resulting gate evidence, not just exit 0.
    papier = tmp_path / "papier.md"
    papier.write_text("Freigegebenes Papier", encoding="utf-8")
    ziel = tmp_path / "gross.md"
    ziel.write_text("Weiteres Papier", encoding="utf-8")
    weiterer = tmp_path / "weiterer.md"
    erlaubt = [str(papier)] if fremd else [str(papier), str(ziel)]
    events = [
        {"type": "tool_execution_start", "toolCallId": "klein", "toolName": "read",
         "args": {"path": str(papier)}},
        {"type": "tool_execution_end", "toolCallId": "klein", "toolName": "read",
         "result": {"content": [{"type": "text", "text": "Papier"}]}, "isError": False},
        {"type": "tool_execution_start", "toolCallId": "gross", "toolName": "read",
         "args": {"path": str(ziel)}},
    ]
    if fremd:
        events.append({"type": "tool_execution_start", "toolCallId": "weiterer",
                       "toolName": "read", "args": {"path": str(weiterer)}})
    ende = ({"type": "tool_execution_end", "toolCallId": "gross", "toolName": "read"}
            if bekannte_reihenfolge else
            {"type": "tool_execution_end", "toolName": "read", "toolCallId": "gross"})
    ende.update(result={"content": [{"type": "text", "text": "x" * (ca.PI_ZEILE_MAX + 1000)}]},
                isError=False)
    events.append(ende)
    strom = ("".join(json.dumps(e) + "\n" for e in events)
             + _3297_pi_antwort("ANTWORT VOLLSTAENDIG")
             + '{"type":"agent_settled","aborted":false}\n')
    stand = tmp_path / "stand"
    stand.mkdir()
    # Foreign CLI boundary: supply its version response, keep the gate real.
    monkeypatch.setattr(ca.lastsicht, "run", lambda *a, **kw: types.SimpleNamespace(
        returncode=0, stdout="1.4.0\n"))
    ca._pi_lesegrenze_faehig.cache_clear()
    request.addfinalizer(ca._pi_lesegrenze_faehig.cache_clear)
    # The zustand field belongs to the GO consumer contract: exercise that
    # actual caller, rather than weakening the assertion to a local expression.
    code, envelope = _3297_pi_strom_lauf(
        monkeypatch, tmp_path, strom, ganz, papier_datei=erlaubt,
        pruef_art="go_sichtung", stand_ordner=[str(stand)])
    assert code == ca.EX_OK
    assert envelope["meta"]["run_status"] == "ok"
    assert envelope["raw_output"] == "ANTWORT VOLLSTAENDIG"
    proof = envelope["meta"]["lese_nachweis"]
    assert proof["erfolgreiche_pfade"] == [str(papier.resolve())]
    if fremd:
        erwartet = [ziel] if bekannte_reihenfolge else [ziel, weiterer]
        assert proof["fremd_gelesen"] == sorted(str(p.resolve()) for p in erwartet)
        assert proof["zustand"] == "fremd_gelesen"
        assert proof["zustand"] != "belegt_ohne_fremd"
    else:
        # Approved oversized reads remain deliberately without success evidence.
        assert proof["fremd_gelesen"] == []
        assert proof["status"] == "nicht_belegt"
    stderr = capsys.readouterr().err
    meldungen = [ln for ln in stderr.splitlines() if "Lese-Beleg fehlt" in ln]
    assert len(meldungen) == 1
    assert "tool_execution_end" in meldungen[0]
    assert "Anzahl=1" in meldungen[0]
    assert "PI_ZEILE_MAX=%d Bytes" % ca.PI_ZEILE_MAX in meldungen[0]


def test_5812_verworfen_meldung_steht_einmal_hinter_der_fehlermeldung(
        monkeypatch, tmp_path, capsys):
    """Six discarded tool lines must not crowd the cause out of build's 500 chars."""
    werkzeug = json.dumps({"type": "tool_execution_end", "toolCallId": "read-5812",
                           "toolName": "read", "result": {"content": [
                               {"type": "text", "text": "x" * (ca.PI_ZEILE_MAX + 1000)}]}}) + "\n"
    antwort = {"type": "message_end", "message": {
        "role": "assistant", "stopReason": "length",
        "content": [{"type": "text", "text": "Unvollstaendige Antwort"}]}}
    strom = (werkzeug * 6 + json.dumps(antwort) + "\n"
             + '{"type":"agent_settled","aborted":false}\n')
    code, envelope = _3297_pi_strom_lauf(monkeypatch, tmp_path, strom)
    assert code == ca.EX_RUN_ERROR
    assert envelope["meta"]["abbruch_grund"] == "pi_unvollstaendig"
    stderr = capsys.readouterr().err
    assert "Antwort nicht vollstaendig" in stderr.strip()[:500]
    meldungen = [ln for ln in stderr.splitlines() if "Lese-Beleg fehlt" in ln]
    assert len(meldungen) == 1
    assert "Anzahl=6" in meldungen[0]
    assert "type=tool_execution_end" in meldungen[0]
    assert "PI_ZEILE_MAX=%d" % ca.PI_ZEILE_MAX in meldungen[0]
    assert stderr.rstrip().endswith(meldungen[0])
    assert stderr.index("Antwort nicht vollstaendig") < stderr.index(meldungen[0])


def test_5812_zu_lange_antwort_bleibt_laut_trotz_turn_end(monkeypatch, tmp_path):
    """Discarding a turn_end copy must never clear the earlier oversized answer."""
    nachricht = {"role": "assistant", "stopReason": "stop", "content": [
        {"type": "text", "text": "x" * (ca.PI_ZEILE_MAX + 1000)}]}
    strom = (json.dumps({"type": "message_end", "message": nachricht}) + "\n"
             + json.dumps({"type": "turn_end", "message": nachricht, "toolResults": []}) + "\n"
             + '{"type":"agent_settled","aborted":false}\n')
    code, envelope = _3297_pi_strom_lauf(monkeypatch, tmp_path, strom)
    assert code == ca.EX_RUN_ERROR
    assert envelope["meta"]["abbruch_grund"] == "pi_antwort_zu_lang"
    assert "art=pi_antwort_zu_lang" in envelope["meta"]["abbruch_beleg"]
    assert envelope["raw_output"] == ""


@pytest.mark.parametrize("ganz", [False, True])
def test_3297_pi_echte_ueberlange_antwort_bleibt_laut(monkeypatch, tmp_path, ganz):
    # Even embedded history type strings must not exempt a message_end line.
    text = 'not a header: {"type":"agent_end"} ' + "x" * ca.PI_ZEILE_MAX
    strom = _3297_pi_antwort(text) + '{"type":"agent_settled","aborted":false}\n'
    code, envelope = _3297_pi_strom_lauf(monkeypatch, tmp_path, strom, ganz)
    assert code == ca.EX_RUN_ERROR
    assert envelope["meta"]["abbruch_grund"] == "pi_antwort_zu_lang"
    assert "art=pi_antwort_zu_lang" in envelope["meta"]["abbruch_beleg"]
    assert envelope["raw_output"] == ""


def test_e4b_mehrstand_rechte_und_leseprotokoll_nur_explizite_unterordner(tmp_path):
    job = tmp_path / "job"
    staende = [job / "faelle" / str(i) / "stand" for i in range(2)]
    for p in staende:
        p.mkdir(parents=True)
    papier = job / "auftrag.txt"
    papier.write_text("Material", encoding="utf-8")
    ca.stand_lesemenge_pruefen(staende, job)
    # V2 permissions are relative to the run workspace, not pytest's repo cwd.
    rechte = ca.papier_rechte_opencode([papier], stand_ordner=staende, workspace_root=job)
    assert rechte["*"] == "deny"
    assert rechte["read"]["*"] == "deny"
    assert len(rechte["read"]) == 4  # deny, Papier, zwei explizite stand/**.
    for p in staende:
        assert rechte["read"][Path(os.path.relpath(p, job)).as_posix() + "/**"] == "allow"
    protokoll = ca.PapierLeseProtokoll("opencode", [papier], job, stand_ordner=staende)
    for i, p in enumerate([staende[0] / "a.py", staende[1] / "b.py", job / "faelle" / "fremd" / "stand" / "c.py",
                           job / "faelle" / "0" / "nachbar.md", job / "opencode.json", job / "faelle"]):
        protokoll.zeile(json.dumps({"type": "tool_use", "sessionID": "fake", "part": {
            "tool": "read", "callID": str(i), "state": {"status": "completed", "input": {"filePath": str(p)}}}}))
    proof = protokoll.nachweis()
    assert proof["erfolgreiche_pfade"] == sorted(str(p.resolve()) for p in [staende[0] / "a.py", staende[1] / "b.py"])
    assert len(proof["fremd_gelesen"]) == 4
    for fremd in [job / "faelle", job / "faelle" / "0", tmp_path]:
        with pytest.raises(ValueError, match="Stand muss"):
            ca.stand_lesemenge_pruefen([staende[0], fremd], job)


def test_e4b_stand_argument_wiederholbar(monkeypatch):
    args = []
    monkeypatch.setattr(ca, "_mit_trace", lambda fn, a: args.append(a) or 0)
    assert ca.main(["run", "--cli", "opencode", "--model", "fixture", "--prompt-file", "papier.md",
                    "--pruef-art", "go_sichtung", "--stand-ordner", "a", "--stand-ordner", "b"]) == 0
    assert args[0].stand_ordner == ["a", "b"]

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Einzelne Faelle starten echte Kindprozesse (Attrappen-CLI, Kind-Umgebung, Prozessbaum), weil Umgebung, Exit-Code und Ausgabe-Rohstrom des Adapters nur ueber einen echten Prozess entstehen; ein Mock des Subprozesses prueft sie nicht",
    zustaendig="SYS-NEU-ADAPTER-SLIM-1",
)

# Echte Heim-Aufloesung, gesichert VOR der autouse-Fixture unten (die ersetzt
# `ca._opencode_global_dir` je Test) — fuer die Heim-Tests der Fix-Runde 1.
_ECHTES_GLOBAL_DIR = ca._opencode_global_dir


def test_resolve_windows_claude_cmd_uses_own_npm_native(monkeypatch, tmp_path):
    wrapper = str(tmp_path / "npm install" / "claude.CMD")
    native = os.path.join(os.path.dirname(wrapper), "node_modules",
                          "@anthropic-ai", "claude-code", "bin", "claude.exe")
    monkeypatch.setattr(ca.os, "name", "nt")
    monkeypatch.setattr(ca, "which", lambda name: wrapper)
    checked = []

    def isfile(path):
        checked.append(path)
        return path == native

    monkeypatch.setattr(ca.os.path, "isfile", isfile)
    assert ca._resolve_bin("claude") == native
    assert checked == [native]


def test_resolve_windows_claude_cmd_without_native_keeps_cmd(monkeypatch, tmp_path):
    wrapper = str(tmp_path / "npm install" / "claude.CMD")
    monkeypatch.setattr(ca.os, "name", "nt")
    monkeypatch.setattr(ca, "which", lambda name: wrapper)
    monkeypatch.setattr(ca.os.path, "isfile", lambda path: False)
    assert ca._resolve_bin("claude") == wrapper


def test_resolve_other_cli_exe_wrapper_and_nonwindows_unchanged(monkeypatch):
    def unexpected_probe(path):
        raise AssertionError("No NPM target probe expected")

    monkeypatch.setattr(ca.os.path, "isfile", unexpected_probe)
    for platform, cli, found in (
        ("nt", "opencode", "opencode.cmd"),
        ("nt", "claude", "claude.exe"),
        ("nt", "claude", "claude.bat"),
        ("posix", "claude", "claude.CMD"),
    ):
        monkeypatch.setattr(ca.os, "name", platform)
        monkeypatch.setattr(ca, "which", lambda name: found)
        assert ca._resolve_bin(cli) == found


@pytest.fixture(autouse=True)
def _heim_ohne_opencode_einstellung(tmp_path_factory, monkeypatch):
    """W-LADELAST-1: jeder opencode-Lauf liest die globale opencode-Einstellung
    (`ca._opencode_global_dir`). Bestandstests lesen NIE die echte Datei — das
    Heim zeigt auf einen leeren Ordner -> „nichts zu sperren", kein extra_env."""
    heim = tmp_path_factory.mktemp("heim_ohne_opencode")
    monkeypatch.setattr(ca, "_opencode_global_dir",
                        lambda: heim / ".config" / "opencode", raising=False)


def _env_heim_ohne_opencode(env):
    """Subprozess-Gegenstueck zur Fixture oben: der Adapter-Kindprozess findet
    sein Heim (Windows USERPROFILE, sonst HOME) in einem leeren Wegwerf-Ordner.
    Gibt den Ordner zurueck (Aufrufer raeumt ihn weg)."""
    heim = tempfile.mkdtemp(prefix="heim_ohne_opencode_")
    env["USERPROFILE"] = heim
    env["HOME"] = heim
    return heim


def _args(prompt_file, cli="opencode", model="opencode-go/glm-5.3-flash", effort=None,
          timeout=0, **extra):
    """Argument-Attrappe.

    `timeout=0` ist seit W-NEU-ADAPTER-ZUSTAND-1 (Hans-Entscheid D1) der
    Standard = KEINE Zeitgrenze. Die Puls-Argumente werden absichtlich NICHT
    gesetzt: cmd_run muss auch mit einem Alt-Aufrufer laufen, der sie nicht kennt
    (dann gelten die adapter_puls-Standardwerte).
    """
    ns = types.SimpleNamespace(cli=cli, model=model, prompt_file=prompt_file,
                               effort=effort, timeout=timeout)
    for k, v in extra.items():
        setattr(ns, k, v)
    return ns


@pytest.mark.parametrize("cli,model", [
    ("pi", "commandcode/google/gemini-4-neon"),
    ("opencode", "commandcode/google/gemini-3.8-flash"),
])
def test_3452_konto_sperrt_vor_spawn_und_mitschrift(
        monkeypatch, tmp_path, capsys, cli, model):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Harmloser Prompt", encoding="utf-8")
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    aufrufe = []
    monkeypatch.setattr(ca, "_collector_sicherstellen", lambda: aufrufe.append("collector"))
    monkeypatch.setattr(ca, "_langfuse_pruefen", lambda: aufrufe.append("langfuse"))
    monkeypatch.setattr(ca, "_spawn", lambda *a, **kw: pytest.fail("Gesperrtes Modell gestartet"))
    assert ca._trace_an()
    assert ca.cmd_run(types.SimpleNamespace(
        cli=cli, model=model, prompt_file=str(prompt), effort=None, timeout=3)) == ca.EX_USAGE
    ausgabe = capsys.readouterr()
    assert "KONTO_ALLOWLIST" in ausgabe.err
    assert ausgabe.out == ""
    assert aufrufe == []


@pytest.mark.parametrize("cli", ["pi", "opencode"])
@pytest.mark.parametrize("model", [
    "commandcode/deepseek/deepseek-v4.1-flash", "commandcode/z-ai/glm-5.3-flash",
])
def test_3452_erlaubte_konten_erreichen_spawn(monkeypatch, tmp_path, cli, model):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Harmloser Prompt", encoding="utf-8")
    monkeypatch.setattr(ca, "_resolve_bin", lambda c: "fake-bin")
    gesehen = []

    def spawn(*args, **kwargs):
        gesehen.append(kwargs)
        return "ok\n", "", 0

    monkeypatch.setattr(ca, "_spawn", spawn)
    # Der Schutz-Vertrag endet am Spawn; die Attrappe liefert keinen Pi-Ereignisstrom.
    ca.cmd_run(_args(str(prompt), cli=cli, model=model))
    assert len(gesehen) == 1
    if cli == "pi":
        assert ca.DIENST_SPERRE_ENV not in gesehen[0].get("extra_env", {})


def test_3452_titel_modell_erlaubt_und_projekt_config():
    import model_registry
    assert model_registry.pruefe_konto("opencode", model_registry.OPENCODE_TITEL_MODELL) == (True, "")
    with (_REPO / "opencode.json").open(encoding="utf-8") as datei:
        assert json.load(datei)["small_model"] == model_registry.OPENCODE_TITEL_MODELL


def test_3452_konto_sperre_echter_subprozess(monkeypatch, tmp_path):
    # Prüft den echten Aufruf über die Kommandozeile (Exit 2 vor jedem Kind-Start).
    import subprocess
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Harmloser Prompt", encoding="utf-8")
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    env = dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path),
               PYTHONIOENCODING="utf-8")
    lauf = subprocess.run(
        [sys.executable, "scripts/cli_adapter.py", "run", "--cli", "pi",
         "--model", "commandcode/google/gemini-4-neon", "--prompt-file", str(prompt),
         "--lauf-rolle", "messung", "--freigabe-ausnahme",
         "Offline-Negativprobe: Konto-Allowlist blockiert vor jedem Modellstart"],
        cwd=_REPO, env=env, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", timeout=180, **verborgen_kwargs())
    assert lauf.returncode == 2, lauf.stderr
    assert "KONTO_ALLOWLIST" in lauf.stderr
    assert lauf.stdout == ""


def _write(content):
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False, encoding="utf-8")
    tf.write(content)
    tf.close()
    return tf.name


def _run_capture(args):
    """cmd_run ausfuehren, (exit_code, stdout_text) zurueck."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = ca.cmd_run(args)
    return code, buf.getvalue()


@pytest.mark.parametrize("cli,model", [
    ("opencode", "deepseek/deepseek-flash"),
    ("pi", "zai/glm-5.2"),
])
@pytest.mark.parametrize("direkt", [False, True])
@pytest.mark.parametrize("fake", [False, True])
def test_konto_ausschluss_vor_jedem_start(
        cli, model, direkt, fake, tmp_path, monkeypatch, capsys):
    # Echter run/Direct-Call; Prozess- und Kataloggrenze duerfen nie anlaufen.
    import model_registry
    monkeypatch.setattr(ca, "_spawn", lambda *a, **k: pytest.fail("Modellstart"))
    monkeypatch.setattr(ca, "_resolve_bin", lambda *a: pytest.fail("Binary-Aufloesung"))
    monkeypatch.setattr(ca, "_kind_telemetrie", lambda *a: pytest.fail("Kind-Vorbereitung"))
    monkeypatch.setattr(model_registry, "_namen_fuer_cli",
                        lambda *a, **k: pytest.fail("Live-Namenspruefung"))
    monkeypatch.setenv("KS_FAKE_CLI", "fixture") if fake else monkeypatch.delenv(
        "KS_FAKE_CLI", raising=False)
    monkeypatch.setenv("KS_TRACE", "0")
    p = tmp_path / "prompt.md"
    p.write_text("P", encoding="utf-8")
    if direkt:
        rc = ca.cmd_run(_args(str(p), cli=cli, model=model))
    else:
        rc = ca.main(["run", "--cli", cli, "--model", model, "--prompt-file", str(p)])
    assert rc == ca.EX_USAGE
    out = capsys.readouterr()
    assert out.out == ""
    assert "CLI_KONTO_AUSSCHLUSS" in out.err and model in out.err and cli in out.err


@pytest.mark.parametrize("model", ["opencode-go/deepseek-v4.1-flash", "fixture/unbekannt"])
def test_konto_riegel_laesst_durchreicher_und_testnamen_starten(
        model, tmp_path, monkeypatch):
    cli = "opencode"
    import model_registry
    monkeypatch.setenv("KS_TRACE", "0")
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(model_registry, "_namen_fuer_cli",
                        lambda *a, **k: pytest.fail("Live-Namenspruefung"))
    monkeypatch.setattr(ca, "_resolve_bin", lambda *a: "fixture-bin")
    monkeypatch.setattr(ca, "_opencode_global_dir", lambda: tmp_path)
    starts = []

    def spawn(argv, prompt_text, timeout, **kwargs):
        starts.append(argv)
        return "VERDIKT GO", "", 0

    monkeypatch.setattr(ca, "_spawn", spawn)
    p = tmp_path / "prompt.md"
    p.write_text("P", encoding="utf-8")
    try:
        rc, output = _run_capture(_args(str(p), cli=cli, model=model))
    finally:
        ca._pi_temp_aufraeumen()
    assert rc == ca.EX_OK
    assert len(starts) == 1 and model in starts[0]
    assert json.loads(output)["raw_output"] == "VERDIKT GO"


# --------------------------------------------------------------------------- #
def test_secret_gate_blocks_before_send():
    """(a) E1b-B: der Geheimnis-Riegel ist abgebaut — ein frueher als Secret
    geltender Prompt-Text wird gesendet, kein Exit 3."""
    state = {"sent": False}

    def fake_spawn(argv, prompt_text, timeout, **kw):
        state["sent"] = True
        return "VERDIKT GO\n", "", 0

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    dummy = "sk-" + "ant-" + "abcdEFGH1234abcdEFGH1234"  # pragma: allowlist secret
    p = _write("Pruef-Auftrag.\nKonfig: " + dummy + "\n")
    try:
        code, out = _run_capture(_args(p))
        assert code == ca.EX_OK, code
        assert state["sent"] is True, "Prompt wurde nicht gesendet"
        assert json.loads(out)["raw_output"] == "VERDIKT GO\n"
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_output_secret_gate():
    """E1b-B: Secret-artiger Text in der AUSGABE wird nicht mehr geblockt."""
    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    leak = "sk-" + "ant-" + "abcdEFGH1234abcdEFGH1234"  # pragma: allowlist secret
    ca._spawn = lambda argv, prompt_text, timeout, **kw: ("Antwort mit " + leak + "\n", "", 0)
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p))
        assert code == ca.EX_OK, code
        assert leak in json.loads(out)["raw_output"]
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_exit_codes_no_argparse_collision():
    """#4: Exit-Codes kollidieren nicht mit argparse-2 (Usage)."""
    assert ca.EX_SECRET == 3
    assert ca.EX_TIMEOUT == 4
    assert ca.EX_NOT_FOUND == 5
    # 2 bleibt frei fuer argparse-Usage -> darf kein KS-Exit-Code sein
    for code in (ca.EX_OK, ca.EX_RUN_ERROR, ca.EX_SECRET, ca.EX_TIMEOUT, ca.EX_NOT_FOUND):
        assert code != 2


def test_binary_not_found():
    """Binary nicht auf PATH -> Exit 4."""
    orig_bin = ca._resolve_bin
    ca._resolve_bin = lambda cli: None
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p))
        assert code == ca.EX_NOT_FOUND, code
    finally:
        ca._resolve_bin = orig_bin
        os.unlink(p)


def test_vor_ausgaenge_starten_keinen_kindprozess():
    """W1 SYS-ADAPTER-ZEITPUNKT-01 (nur die VOR-Seite, Kontra 2026-09-03):

    An den geprueften Ausgaengen VOR dem _spawn-Aufruf (dem Trennschnitt in
    cmd_run) wurde der Kindprozess nie gestartet -> mit Gewissheit nichts
    gesendet. Sonde: ein fake_spawn, dessen Aufruf state["spawned"] kippt.
    Bewusst KEINE Aussage ueber NACH-Ausgaenge oder den mehrdeutigen
    except-OSError-Exit: "gesendet" ist ueber den Spawn-Aufruf nicht
    beweisbar, der Versand liegt im Nebenlaeufer (Bauplan
    BAUPLAN_SYS-ADAPTER-ZEITPUNKT-01.md, Kontra-Angriff 1).
    """
    state = {"spawned": False}

    def wachtes_spawn(argv, prompt_text, timeout, **kw):
        state["spawned"] = True
        return "", "", 0

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = wachtes_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        # Fall 1: Prompt-Datei fehlt -> Exit 1, Spawn nie erreicht.
        fehlt = _write("x")
        os.unlink(fehlt)
        code, _ = _run_capture(_args(fehlt))
        assert code == ca.EX_RUN_ERROR, code
        assert state["spawned"] is False, "Prompt-fehlt-Exit hat _spawn erreicht"

        # Fall 2: unbekannte --cli -> Exit 1, Spawn nie erreicht.
        code, _ = _run_capture(_args(p, cli="gibtsnicht"))
        assert code == ca.EX_RUN_ERROR, code
        assert state["spawned"] is False, "unbekannte-CLI-Exit hat _spawn erreicht"

        # Fall 3: --rolle fuer ein CLI ohne Rollen-Weg -> Exit 2 (fail-closed).
        # W1c-E1 (#1502): claude traegt --rolle seitdem als Mitschrift-Feld
        # (wie agy) und startet; der fail-closed-Ausgang gilt weiter fuer eine
        # Start-Rolle ohne Rollendatei (opencode).
        code, _ = _run_capture(_args(p, cli="opencode", rolle="gibts-nicht-w1c"))
        assert code == ca.EX_USAGE, code
        assert state["spawned"] is False, "rolle-fremd-Exit hat _spawn erreicht"

        # Fall 4: Test-Naht KS_FAKE_CLI_ARGS unlesbar -> Exit 1 (nur Naht).
        alt_fake = os.environ.get("KS_FAKE_CLI")
        alt_fake_args = os.environ.get("KS_FAKE_CLI_ARGS")
        os.environ["KS_FAKE_CLI"] = "fake"
        os.environ["KS_FAKE_CLI_ARGS"] = "'"  # unbalanciert -> ValueError
        try:
            code, _ = _run_capture(_args(p))
            assert code == ca.EX_RUN_ERROR, code
            assert state["spawned"] is False, "naht-args-Exit hat _spawn erreicht"
        finally:
            for k, alt in (("KS_FAKE_CLI", alt_fake),
                           ("KS_FAKE_CLI_ARGS", alt_fake_args)):
                if alt is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = alt
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_happy_path_clean_json():
    """(c) gemockter Subprozess -> Exit 0, sauberes JSON-Envelope auf stdout.

    Sicherheitszusage: der Aufruf ist ohne --pure, weil diese Flaggen-Entfernung in
    `scripts/cli_adapter.py:684-693` verhindert, dass der KS-Schutz am Adapter-Pfad komplett ausfällt.
    """
    captured = {}

    def fake_spawn(argv, prompt_text, timeout, **kw):
        captured["argv"] = argv
        captured["prompt_text"] = prompt_text
        return "Analyse...\nVERDIKT GO\n", "session-log stderr\n", 0

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-opencode"
    p = _write("Bitte pruefen.\n")
    try:
        code, out = _run_capture(_args(p, cli="opencode", model="opencode-go/glm-5.3-flash"))
        assert code == ca.EX_OK, code
        env = json.loads(out)
        assert env["cli"] == "opencode"
        assert env["model"] == "opencode-go/glm-5.3-flash"
        assert env["raw_output"] == "Analyse...\nVERDIKT GO\n"  # NUR stdout, kein stderr
        assert "session-log" not in env["raw_output"]
        assert env["meta"]["returncode"] == 0
        assert "duration_s" in env["meta"]
        # argv-Muster: opencode run -m <model> + Diagnose-Flags (A5) —
        # Prompt NICHT im argv (geht via stdin).
        # W-NEUTRAL-M6-2 (sichtbar migriert): der rollenlose Lauf traegt jetzt
        # das Maschinen-Schild --agent ks-maschine (Default im argv-Bauer);
        # vorher stand hier das schild-lose argv der alten Welt.
        assert captured["argv"] == ["fake-opencode", "run", "--standalone", "-m", "opencode-go/glm-5.3-flash",
                                     "--print-logs", "--log-level", "debug",
                                     "--format", "json",
                                     "--agent", ca.OC_MASCHINEN_ROLLE]
        assert "--pure" not in captured["argv"], "Sicherheitszusage: --pure deaktiviert alle Plugins und waere ein Bruch der Gate-Kette"
        assert "Bitte pruefen." not in " ".join(captured["argv"])
        # Prompt kommt via stdin-Input an _spawn
        assert captured["prompt_text"] == ca.PI_HELFER_STARTSATZ + "\n\nBitte pruefen.\n"
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_e9_quellenwahl_fremde_cli_laut_abgelehnt():
    """#3236 E9.1: bisher prueft der Werkzeug-Riegel keine Quellenwahl."""
    from argparse import Namespace
    fehler = ca._werkzeug_satz_pruefen(
        Namespace(cli="opencode", claude_setting_sources="user"))
    assert fehler is not None
    assert "--claude-setting-sources" in fehler


def test_e9_quellenwahl_argv_und_validierung():
    """#3236 E9.1: Quellenwahl ist optional, aber nie still verworfen."""
    grund = ca._claude_argv("fake-claude", "sonnet")
    assert ca._claude_argv("fake-claude", "sonnet", setting_sources=None) == grund
    assert ca._claude_argv("fake-claude", "sonnet", setting_sources="user") == (
        grund + ["--setting-sources", "user"])
    for wert in ("", "user,", "projekt", "user, local"):
        with pytest.raises(ValueError, match="setting-sources"):
            ca._claude_argv("fake-claude", "sonnet", setting_sources=wert)


def test_e9_quellenwahl_profil_erhaelt_mcp_pfad():
    """#3236 E9.1: argv[-1] wuerde die Quellenwahl statt MCP ersetzen."""
    profil = next(iter(ca.PROFILE))
    argv = ca._claude_argv("fake-claude", "sonnet", profil=profil,
                           setting_sources="user,local")
    assert argv[argv.index("--setting-sources") + 1] == "user,local"
    assert argv[argv.index("--mcp-config") + 1] == str(
        (ca._REPO_ROOT / ca.PROFILE[profil]["claude"]["mcp_config"]).resolve())


def test_claude_argv_shape():
    """claude-argv: -p/--print + --model + --output-format stream-json --verbose
    (E3 Teil 1); ohne effort kein --effort-Flag. Prompt NICHT im argv (via stdin).
    W-LADELAST-3 (sichtbar migriert): der Grund-argv traegt jetzt das Schalter-
    Paar --strict-mcp-config --mcp-config <absoluter Pfad auf die echte
    .mcp.json des Baums> — der Lauf sieht nur die Projekt-Dienste (context7)."""
    argv = ca._claude_argv("fake-claude", "sonnet")
    assert argv == ["fake-claude", "-p", "--model", "sonnet",
                    "--output-format", "stream-json", "--verbose",
                    "--strict-mcp-config", "--mcp-config",
                    str(ca._REPO_ROOT / ".mcp.json")]
    # SYS-HERKUNFT-01 E3: strukturierte Anbindung ist gesetzt.
    assert argv[argv.index("--output-format") + 1] == "stream-json"


@pytest.mark.parametrize("cli,rolle", [
    ("opencode", None), ("claude", None), ("pi", "ks-pruefer"),
])
@pytest.mark.parametrize("schon_vorn", [False, True])
def test_cmd_run_startsatz_vorn_einmal(monkeypatch, tmp_path, cli, rolle, schon_vorn):
    original = "Auftrag unveraendert.\n"
    erwartet = ca.PI_HELFER_STARTSATZ + "\n\n" + original
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(erwartet if schon_vorn else original, encoding="utf-8")
    gesendet = []

    def spawn(argv, stdin, timeout, **kw):
        gesendet.append(stdin)
        if cli == "pi":
            kw["puls"].pi_settled = True
        return "VERDIKT GO\n", "", 0

    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-bin")
    monkeypatch.setattr(ca, "_spawn", spawn)
    code, _ = _run_capture(_args(str(prompt), cli=cli, rolle=rolle))
    assert code == ca.EX_OK
    assert gesendet == [erwartet]
    assert gesendet[0].count(ca.PI_HELFER_STARTSATZ) == 1


@pytest.fixture(autouse=True)
def _treue_faehigkeit_cache_leeren():
    ca._treue_start_faehig.cache_clear()
    yield
    ca._treue_start_faehig.cache_clear()


def test_e4_v244_read_proof_tracks_native_paths_and_ids(tmp_path):
    """Nearest e4b_mehrstand test uses V1 filePath/callID, not V2 path/id.

    Shape: MESSUNG_E3_roh/round3-full-boundary.log, native completed read.
    Only paths and IDs here are test-owned; no model self-report counts.
    """
    paper = tmp_path / 'auftrag.txt'
    stand = tmp_path / 'stand'
    stand.mkdir()
    source = stand / 'source.md'
    outside = tmp_path / 'outside.md'
    proof = ca.PapierLeseProtokoll('opencode', [paper], tmp_path, stand_ordner=[stand])

    def emit(path, status, call):
        proof.zeile(json.dumps({'type': 'tool_use', 'sessionID': 'test-session',
            'part': {'type': 'tool', 'tool': 'read', 'id': call,
                     'state': {'status': status, 'input': {'path': str(path)}}}}))

    emit(paper, 'completed', 'paper-read')
    emit(source, 'completed', 'stand-read')
    emit(outside, 'error', 'denied-read')
    result = proof.nachweis()
    assert set(result['erfolgreiche_pfade']) == {str(paper.resolve()), str(source.resolve())}
    assert result['status'] == 'belegt'
    assert result['fremd_gelesen'] == []
    assert result['fremd_versucht'] == [str(outside.resolve())]
    emit(outside, 'completed', 'foreign-read')
    assert proof.nachweis()['fremd_gelesen'] == [str(outside.resolve())]
    emit(source, 'error', 'stand-read')
    assert str(source.resolve()) not in proof.nachweis()['erfolgreiche_pfade']


@pytest.mark.parametrize("version,warnung", [("1.19.0", True), ("1.19.6", False),
    ("1.19.7", True), ("1.19.9", True), ("1.19.99", True), ("1.20.0", True),
    ("2.0.0", True), ("2.4.4", False), ("opencode v2.4.4", False)])
def test_3120_treue_faehig_version_und_prozess_cache(monkeypatch, version, warnung):
    aufrufe = []
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fixture-opencode")

    def probe(popen, argv, **kw):
        aufrufe.append(argv)
        return ca.subprocess.CompletedProcess(argv, 0, version, "")

    monkeypatch.setattr(ca.lastsicht, "run", probe)
    for _ in range(2):
        ok, grund = ca.treue_faehig("opencode")
        assert ok is True
        # E4: actual V2 --version says 'opencode v2.4.4' (go.log).
        # Both proven versions start without warning; other versions warn.
        assert ("Lese-Grenze unbelegt" in grund) is warnung
        assert ca.treue_faehig("opencode", "papiere_und_stand")[0] is True
    assert aufrufe == [["fixture-opencode", "--version"]]
    # #6477: agy ist fuer die zwei Papiere zugelassen, nicht fuer den Stand-Ordner.
    assert ca.treue_faehig("agy")[0] is True
    assert ca.treue_faehig("agy", "papiere_und_stand")[0] is False
    assert ca.treue_faehig("claude")[0] is True
    assert ca.treue_faehig("pi")[0] is True
    assert ca.treue_faehig("pi", "papiere_und_stand")[0] is False


@pytest.mark.parametrize("version", ["1.9.99", "1.18.2", "1.18.9", "",
    "1.19.6-beta", "1.19.6+build"])
def test_3120_treue_faehig_zu_alt_oder_unlesbar_sperrt(monkeypatch, version):
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fixture-opencode")
    monkeypatch.setattr(ca.lastsicht, "run", lambda popen, argv, **kw:
                        ca.subprocess.CompletedProcess(argv, 0, version, ""))
    ok, grund = ca.treue_faehig("opencode")
    assert ok is False
    assert grund


def test_3120_adapter_tor_nutzt_dasselbe_urteil(monkeypatch, tmp_path, capsys):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Pruefen", encoding="utf-8")
    papers = [tmp_path / "a.md", tmp_path / "b.md"]
    for p in papers:
        p.write_text("Papier", encoding="utf-8")
    rollen = tmp_path / ".opencode" / "agent"
    rollen.mkdir(parents=True)
    (rollen / "ks-maschine.md").write_text(
        "---\ndescription: Attrappe\nmode: all\n---\nSchild\n", encoding="utf-8")
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fixture-opencode")
    monkeypatch.setattr(ca.lastsicht, "run", lambda popen, argv, **kw:
                         ca.subprocess.CompletedProcess(argv, 0, "1.18.2", ""))
    gesendet = []
    monkeypatch.setattr(ca, "_spawn", lambda *a, **kw: gesendet.append(a))
    ok, grund = ca.treue_faehig("opencode", "zwei_papiere")
    assert not ok
    code, _ = _run_capture(_args(str(prompt), pruef_art="treue",
        workspace_root=str(tmp_path), papier_datei=[str(p) for p in papers]))
    assert code == ca.EX_USAGE
    assert grund in capsys.readouterr().err
    assert gesendet == []


@pytest.mark.parametrize("version,warnung", [("1.19.0", True), ("1.19.6", False)])
@pytest.mark.parametrize("pruef_art", ca.BEGRENZTES_LESEN_PRUEF_ARTEN)
def test_cmd_run_begrenztes_lesen_ohne_startsatz(monkeypatch, tmp_path, pruef_art, version, warnung, capsys):
    prompt = tmp_path / "prompt.txt"
    original = "Nur bezeichnete Papiere lesen.\n"
    prompt.write_text(original, encoding="utf-8")
    papiere = [tmp_path / "a.md", tmp_path / "b.md"]
    for papier in papiere:
        papier.write_text("Fachpapier\n", encoding="utf-8")
    stand = tmp_path / "stand"
    stand.mkdir()
    rollen = tmp_path / ".opencode" / "agent"
    rollen.mkdir(parents=True)
    (rollen / "ks-maschine.md").write_text(
        "---\ndescription: Attrappe\nmode: all\n---\nSchild-Attrappe.\n",
        encoding="utf-8")
    gesendet = []

    def spawn(argv, stdin, timeout, **kw):
        gesendet.append(stdin)
        return "VERDIKT GO\n", "", 0

    # Nur das Fremdprogramm ersetzen, das echte Start-Tor bleibt aktiv.
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: __file__)
    monkeypatch.setattr(ca, "_spawn", spawn)

    def fremdprogramm(popen, argv, **kw):
        # Version- und Git-Probe des OpenCode-Treue-Pfads antworten aus der Attrappe;
        # kein echter Prozessstart (Git-Probe: Jobordner ist kein Git-Repository).
        if argv == [__file__, "--version"]:
            return ca.subprocess.CompletedProcess(argv, 0, version + "\n", "")
        return ca.subprocess.CompletedProcess(
            argv, 128, "", "fatal: not a git repository\n")

    monkeypatch.setattr(ca.lastsicht, "run", fremdprogramm)
    code, ausgabe = _run_capture(_args(str(prompt), pruef_art=pruef_art,
        workspace_root=str(tmp_path),
        papier_datei=[str(p) for p in papiere],
        stand_ordner=None if pruef_art == "treue" else [str(stand)]))
    assert code == ca.EX_OK
    err = capsys.readouterr().err
    meta = json.loads(ausgabe)["meta"]
    if warnung:
        assert "Lese-Grenze unbelegt (opencode %s)" % version in err
        assert "Lese-Grenze unbelegt (opencode %s)" % version in meta["lese_grenze_warnung"]
    else:
        # 1.19.6 steht in der belegten Liste (E6): kein Warnhinweis.
        assert "Lese-Grenze unbelegt" not in err
        assert "lese_grenze_warnung" not in meta
    assert gesendet == [original]
    assert ca.PI_HELFER_STARTSATZ not in gesendet[0]


def test_claude_argv_stream_json_erzwingt_verbose():
    """Live-Riegel-Absicherung: claude 2.1.193 verlangt bei
    `--print`+`--output-format stream-json` zwingend `--verbose`, sonst
    returncode 1 / leere Antwort. Reiner argv-Form-Test (kein CLI-Aufruf) — er
    faengt genau den Bruch, den der Fixture-/Fake-CLI-Test durchgelassen hat.
    Gilt fuer alle Wege (Default, effort, bau_modus)."""
    for kwargs in ({}, {"effort": "high"}, {"bau_modus": True}):
        argv = ca._claude_argv("fake-claude", "sonnet", **kwargs)
        assert "--output-format" in argv and \
            argv[argv.index("--output-format") + 1] == "stream-json"
        assert "--verbose" in argv, \
            "stream-json ohne --verbose -> claude 2.1.193 bricht live (kwargs=%r)" % kwargs
        assert argv.count("--verbose") == 1, "--verbose genau einmal"


def test_claude_argv_effort_durchgereicht():
    """#7: effort gesetzt -> --effort <level> wird durchgereicht (kein stiller Drop);
    --output-format stream-json --verbose bleibt gesetzt. W-LADELAST-3 (sichtbar
    migriert): das Dienst-Liste-Paar steht VOR --effort (direkt hinter --verbose)."""
    argv = ca._claude_argv("fake-claude", "sonnet", effort="high")
    assert "--effort" in argv
    assert argv[argv.index("--effort") + 1] == "high"
    # Kein Prompt-Positional mehr im argv
    assert argv == ["fake-claude", "-p", "--model", "sonnet",
                    "--output-format", "stream-json", "--verbose",
                    "--strict-mcp-config", "--mcp-config",
                    str(ca._REPO_ROOT / ".mcp.json"),
                    "--effort", "high"]


def test_opencode_argv_shape():
    """opencode-argv: run -m <model> + Diagnose-Flags; Prompt NICHT im argv.

    Zusicherung: --pure darf NICHT vorkommen, da es laut `scripts/cli_adapter.py:684-693`
    alle Plugins ausknipst und damit den Sicherheits-Pfad (KS-Gates) ausschaltet.
    Die Diagnose-Flags (W-NEU-ADAPTER-ZUSTAND-1 A5) oeffnen den Kanal, auf dem
    der Fehlergrund ueberhaupt erst sichtbar wird (Massstab §3b). Belegt zulaessig: die
    Log-Flut landet vollstaendig auf stderr, stdout bleibt rein (MESSUNG_logkanal.md) —
    der Verdikt-Kanal wird also nicht vermuellt.

    W-NEUTRAL-M6-2 (sichtbar migriert): der ROLLENLOSE argv traegt jetzt das
    Maschinen-Schild `--agent ks-maschine` (Default im argv-Bauer, damit keine
    Zusicherung an den Dispatcher haengt); mit ausdruecklicher `--rolle` bleibt
    der alte Weg unverändert (genannter Name statt Default).
    """
    argv = ca._opencode_argv("fake-opencode", "glm")
    assert argv == ["fake-opencode", "run", "--standalone", "-m", "glm",
                    "--print-logs", "--log-level", "debug", "--format", "json",
                    "--agent", ca.OC_MASCHINEN_ROLLE]
    assert argv[argv.index("--agent") + 1] == "ks-maschine"
    assert "--pure" not in argv, "Sicherheitszusage: --pure ist entfernt, sonst waeren die KS-Gates auf dem Adapter ausgesetzt."
    # SYS-HERKUNFT-01 E2: --format json ist gesetzt (strukturierte Anbindung).
    assert argv[argv.index("--format") + 1] == "json"
    argv_eff = ca._opencode_argv("fake-opencode", "glm", effort="high")
    assert argv_eff == ["fake-opencode", "run", "--standalone", "-m", "glm#high", "--print-logs",
                        "--log-level", "debug", "--format", "json",
                        "--agent", ca.OC_MASCHINEN_ROLLE]
    assert "--pure" not in argv_eff, "Sicherheitszusage: Variante-Pfad muss ebenfalls ohne --pure auskommen."
    # Mit genannter Rolle unverändert alt: der NAME steht im Schild, kein Default.
    argv_rolle = ca._opencode_argv("fake-opencode", "glm", rolle="ks-pruefer")
    assert argv_rolle == ["fake-opencode", "run", "--standalone", "-m", "glm", "--print-logs",
                          "--log-level", "debug", "--format", "json",
                          "--agent", "ks-pruefer"]


def test_m62_rollenloser_default_fail_closed_ohne_rollendatei():
    """W-NEUTRAL-M6-2, Verifikation 5: fehlt ks-maschine.md am Arbeitsort,
    bricht der rollenlose OpenCode-Lauf LAUT mit Exit 2 ab (benannte Meldung) —
    kein stiller Start ohne Schild. Derselbe _resolve_rolle-Vertrag, der heute
    fuer genannte Rollen gilt, greift fuer den Default genauso."""
    state = {"sent": False}

    def fake_spawn(argv, prompt_text, timeout, **kw):
        state["sent"] = True
        return "", "", 0

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    wegwerf = tempfile.mkdtemp(prefix="m62_rolle_")
    err_buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(err_buf):
            code = ca.cmd_run(_args(p, cli="opencode", workspace_root=wegwerf))
        assert code == ca.EX_USAGE, code
        assert state["sent"] is False, "Rollen-Pflicht hat trotzdem gesendet!"
        meldung = err_buf.getvalue()
        assert "ks-maschine" in meldung, "Meldung muss die Rolle nennen: %r" % meldung
        assert "Maschinen-Default" in meldung, \
            "Meldung muss sagen, WARUM ein rollenloser Lauf abbricht: %r" % meldung
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)
        shutil.rmtree(wegwerf, ignore_errors=True)


def test_m62_rollenloser_default_loest_am_arbeitsort_rolle_auf(tmp_path):
    """W-NEUTRAL-M6-2 (Verdrahtung): liegt die Rollendatei AM ARBEITSORT, laeuft
    der rollenlose Dispatch durch — das Schild reist als --agent ks-maschine im
    echten argv (cmd_run-Pfad, nicht nur der argv-Bauer fuer sich)."""
    gesehen = {}

    def fake_spawn(argv, stdin_text, timeout, **kw):
        gesehen["argv"] = list(argv)
        return "ok", "", 0

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    rollen = Path(tmp_path) / ".opencode" / "agent"
    rollen.mkdir(parents=True)
    (rollen / "ks-maschine.md").write_text(
        "---\ndescription: Attrappe\nmode: all\n---\nSchild-Attrappe.\n",
        encoding="utf-8")
    p = _write("Harmloser Prompt.\n")
    try:
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            code = ca.cmd_run(_args(p, cli="opencode",
                                    workspace_root=str(tmp_path)))
        assert code == ca.EX_OK, code
        argv = gesehen["argv"]
        assert argv[argv.index("--agent") + 1] == "ks-maschine", argv
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_claude_bekommt_kein_diagnose_flag():
    """A5-Gegenprobe: fuer `claude` ist KEIN Diagnose-Kanal gemessen -> es wird
    auch keiner erfunden (die Luecke steht im Docstring, nicht im argv)."""
    argv = ca._claude_argv("fake-claude", "sonnet")
    assert "--print-logs" not in argv
    assert "--log-level" not in argv


# --------------------------------------------------------------------------- #
# W-CLAUDE-SCHREIB-1 (SYS-CLAUDE-SCHREIB-01): Bau-/Pruef-Trennung ueber den
# Einzweck-Schalter --erlaube-datei-schreiben.
# --------------------------------------------------------------------------- #

_PERMISSION_TOKENS = ("--permission-mode", "acceptEdits",
                      "--allowedTools", "Write", "Edit")

# W-KONT-BAUER-BEFEHLE-1: die acht Regeln, im Test AUSGESCHRIEBEN (nicht aus
# der Konstante gelesen) — so faellt jede stille Erweiterung/Aenderung auf.
_BAU_BEFEHLS_REGELN_SOLL = (
    "Bash(python *)",
    "Bash(python3 *)",
    "Bash(py *)",
    "Bash(git status *)",
    "Bash(git diff *)",
    "Bash(git log *)",
    "Bash(git show *)",
    "Bash(git branch --show-current)",
)


def test_claude_argv_bau_modus_setzt_permission_flag():
    """Bau-Weg: bau_modus=True -> --permission-mode acceptEdits +
    --allowedTools Write Edit (BEIDE allowedTools-Werte, nicht nur einer)."""
    argv = ca._claude_argv("fake-claude", "sonnet", bau_modus=True)
    for token in _PERMISSION_TOKENS:
        assert token in argv, "%s fehlt im Bau-argv" % token
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert argv[argv.index("--allowedTools") + 1] == "Write"
    assert argv[argv.index("--allowedTools") + 2] == "Edit"


def test_claude_argv_default_ohne_permission_flag():
    """Pruefer-Integritaet: Default/bau_modus=False (Review-Pfad) traegt
    KEINES der Permission-Tokens."""
    for argv in (ca._claude_argv("fake-claude", "sonnet"),
                 ca._claude_argv("fake-claude", "sonnet", bau_modus=False)):
        for token in _PERMISSION_TOKENS:
            assert token not in argv, "%s darf im Review-argv nicht vorkommen" % token
        # W-KONT-BAUER-BEFEHLE-1 (Beispiel 3): auch keine Befehls-Regel.
        for regel in _BAU_BEFEHLS_REGELN_SOLL:
            assert regel not in argv, "%s darf im Review-argv nicht vorkommen" % regel
        assert argv[:4] == ["fake-claude", "-p", "--model", "sonnet"]


def test_fremd_zweige_nehmen_bau_modus_entgegen_ohne_flag(tmp_path):
    """Kontra-Regression: _opencode_argv nimmt bau_modus=True ohne Flag
    entgegen (uniforme Dispatcher-Signatur, kein TypeError, accept-and-ignore).
    _agy_argv wertet bau_modus seit #3126 fail-closed aus: der Inline-Satz
    (`--settings`, Profil `bau`) wird vor dem Senden geprueft; ohne die
    Bau-Regeln bricht es VOR dem Senden mit ValueError ab — kein stiller
    Lauf in eine Denial. Die Home-Datei wird dabei nicht gelesen."""
    oc = ca._opencode_argv("fake-opencode", "glm", bau_modus=True)
    assert "--permission-mode" not in oc
    assert "--allowedTools" not in oc
    # Umgestellt (#3126): alt = ValueError ohne Home-Datei; neu = Bau traegt den
    # Inline-Satz, fail-closed prueft den Satz statt der Home-Datei.
    orig_settings = ca.AGY_SETTINGS_PATH
    ca.AGY_SETTINGS_PATH = tmp_path / "fehlt" / "settings.json"
    try:
        argv = ca._agy_argv("fake-agy", "m", prompt_text="Hallo", bau_modus=True)
        assert argv.count("--settings") == 1
        ok, grund = ca._agy_bau_erlaubnis({"permissions": {"allow": []}})
        assert not ok and "fehlt" in grund
    finally:
        ca.AGY_SETTINGS_PATH = orig_settings


def test_agy_bau_argv_fail_closed_bei_kaputtem_inline_satz(monkeypatch):
    """E3 (#3126): fail-closed-Zweig in _agy_argv — kaputter Inline-Satz (ohne
    write_file) bricht VOR dem Senden mit ValueError ab, nicht erst in einer
    Denial; die Home-Datei wird nicht gelesen."""
    monkeypatch.setattr(ca, "_agy_inline_settings",
                        lambda profil: {"permissions": {"allow": ["read_file(*)"]}})
    with pytest.raises(ValueError):
        ca._agy_argv("fake-agy", "m", prompt_text="Hallo", bau_modus=True)


def test_cmd_run_reicht_bau_modus_nur_ueber_den_schalter_durch():
    """cmd_run: --erlaube-datei-schreiben -> bau_modus=True im claude-argv;
    --anlass bau ALLEIN (ohne den Schalter) -> bau_modus=False. Damit gibt
    `cli_adapter.py run --anlass bau` KEINE Schreib-Erlaubnis (Plan-Gegencheck
    Runde 1: --anlass ist frei aufrufbar, deshalb Einzweck-Schalter)."""
    captured = {}

    def fake_spawn(argv, prompt_text, timeout, **kw):
        captured["argv"] = argv
        return "VERDIKT GO\n", "", 0

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-claude"
    p = _write("Bau-Auftrag.\n")
    try:
        # Mit dem Schalter -> Permission-Flag im argv
        code, _out = _run_capture(_args(p, cli="claude", model="sonnet",
                                        erlaube_datei_schreiben=True))
        assert code == ca.EX_OK, code
        for token in _PERMISSION_TOKENS:
            assert token in captured["argv"], "%s fehlt trotz Schalter" % token

        # --anlass bau OHNE den Schalter -> schreiblos
        captured.clear()
        code, _out = _run_capture(_args(p, cli="claude", model="sonnet",
                                        anlass="bau"))
        assert code == ca.EX_OK, code
        for token in _PERMISSION_TOKENS:
            assert token not in captured["argv"], \
                "%s trotz fehlendem Schalter (nur --anlass bau)" % token
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


# --------------------------------------------------------------------------- #
# W-KONT-BAUER-BEFEHLE-1 (SYS-KONTINGENT-ROBUST-01): feste Befehls-Liste des
# Claude-Bauers — nur Bau-Weg, Pruef-Weg ohne Befehls-Rechte (Beispiel 3).
# --------------------------------------------------------------------------- #

_VERBOTENE_BEFEHLS_ANFAENGE = (
    "git add", "git commit", "git push", "git checkout", "git stash",
    "git reset", "git merge", "pip", "rm", "del", "Remove-Item", "curl",
    "Invoke-WebRequest", "wget")


def test_claude_bau_befehls_regeln_sind_genau_die_acht():
    """Die Konstante ist GENAU die acht Regeln in dieser Reihenfolge (Vergleich
    gegen die im Test ausgeschriebene Liste) und unveraenderlich (Tupel)."""
    assert isinstance(ca.CLAUDE_BAU_BEFEHLS_REGELN, tuple)
    assert ca.CLAUDE_BAU_BEFEHLS_REGELN == _BAU_BEFEHLS_REGELN_SOLL
    assert len(ca.CLAUDE_BAU_BEFEHLS_REGELN) == 8


def test_claude_bau_befehls_regeln_form():
    """Regel-Form: `Bash(<Befehl>)`; vor jedem `*` ein Leerzeichen; kein
    `Bash(*)`, kein nacktes `Bash`."""
    for regel in ca.CLAUDE_BAU_BEFEHLS_REGELN:
        assert regel != "Bash" and regel != "Bash(*)", regel
        assert regel.startswith("Bash(") and regel.endswith(")"), regel
        befehl = regel[len("Bash("):-1]
        assert befehl.strip() and befehl.strip() != "*", regel
        for i, zeichen in enumerate(befehl):
            if zeichen == "*":
                assert i > 0 and befehl[i - 1] == " ", \
                    "%s: vor '*' fehlt das Leerzeichen" % regel


def test_claude_bau_befehls_regeln_ohne_schreib_loesch_netz_befehl():
    """Keine Schreib-/Installations-/Loesch-/Netz-Regel auf der Liste."""
    for regel in ca.CLAUDE_BAU_BEFEHLS_REGELN:
        befehl = regel[len("Bash("):-1]
        for verboten in _VERBOTENE_BEFEHLS_ANFAENGE:
            assert not (befehl == verboten or befehl.startswith(verboten + " ")), \
                "%s beginnt mit verbotenem Befehl %r" % (regel, verboten)


def test_claude_argv_bau_modus_haengt_befehls_liste_an_allowedtools():
    """Bau-argv: genau EIN --allowedTools, dahinter Write, Edit und alle acht
    Regeln in der Reihenfolge der Konstante; Permission-Mode unveraendert."""
    argv = ca._claude_argv("fake-claude", "sonnet", bau_modus=True)
    assert argv.count("--allowedTools") == 1
    i = argv.index("--allowedTools")
    erwartet = ["Write", "Edit"] + list(_BAU_BEFEHLS_REGELN_SOLL)
    assert argv[i + 1:i + 1 + len(erwartet)] == erwartet
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    for regel in _BAU_BEFEHLS_REGELN_SOLL:
        assert argv.count(regel) == 1, regel


def test_claude_argv_pruef_weg_ohne_befehls_liste():
    """Beispiel 3: Pruef-Lauf (Default und bau_modus=False) traegt keine der
    acht Regeln und kein --allowedTools."""
    for argv in (ca._claude_argv("fake-claude", "sonnet"),
                 ca._claude_argv("fake-claude", "sonnet", bau_modus=False)):
        assert "--allowedTools" not in argv
        for regel in _BAU_BEFEHLS_REGELN_SOLL:
            assert regel not in argv, regel


# --------------------------------------------------------------------------- #
# SYS-FREMD-REPARATUR-01 W1 E4: npm-Freigabe des Claude-Bauers NUR im
# Fremd-Werkstueck (Abschnitt C). Die zwei neuen Konstanten wörtlich
# ausgeschrieben: 14 Regeln, 6 Sperren, 2 Programme.
# --------------------------------------------------------------------------- #

_FREMD_NPM_REGELN_SOLL = (
    "Bash(npm ci)", "Bash(npm ci *)", "Bash(npm install)", "Bash(npm install *)",
    "Bash(npm run *)", "Bash(npm test)", "Bash(npm test *)",
    "Bash(npm.cmd ci)", "Bash(npm.cmd ci *)", "Bash(npm.cmd install)",
    "Bash(npm.cmd install *)", "Bash(npm.cmd run *)", "Bash(npm.cmd test)",
    "Bash(npm.cmd test *)",
)
_FREMD_NPM_SPERREN_SOLL = (
    "Bash(npm * -g*)", "Bash(npm * --global*)", "Bash(npm * --location*)",
    "Bash(npm.cmd * -g*)", "Bash(npm.cmd * --global*)", "Bash(npm.cmd * --location*)",
)


def test_claude_fremd_konstanten_sind_npm_zwei_programme():
    assert ca.CLAUDE_BAU_FREMD_REGELN == _FREMD_NPM_REGELN_SOLL
    assert ca.CLAUDE_BAU_FREMD_SPERREN == _FREMD_NPM_SPERREN_SOLL
    assert isinstance(ca._FREMD_NPM_PROGRAMME, tuple)
    assert ca._FREMD_NPM_PROGRAMME == ("npm", "npm.cmd")
    # CLAUDE_BAU_BEFEHLS_REGELN unveraendert (Plan C, klare Grenze):
    assert ca.CLAUDE_BAU_BEFEHLS_REGELN == _BAU_BEFEHLS_REGELN_SOLL


def _fremd_werkstueck(tmp_path, daten, name="werkstueck-npm"):
    stueck = tmp_path / name
    stueck.mkdir(exist_ok=True)
    if daten is not None:
        (stueck / "ks-projekt.json").write_text(daten, encoding="utf-8")
    return stueck


def test_claude_argv_bau_haengt_fremd_regeln_und_sperren_an(tmp_path, capsys):
    stueck = _fremd_werkstueck(tmp_path, '{"test": ["npm.cmd", "run", "pruefung"]}')
    argv = ca._claude_argv("fake-claude", "sonnet", bau_modus=True,
                           workspace_root=str(stueck))
    assert capsys.readouterr().err == "", "Gültiger Fall ohne Mangel-Zeile"
    i = argv.index("--allowedTools")
    j = argv.index("--disallowedTools")
    erwartet = (["Write", "Edit"] + list(_BAU_BEFEHLS_REGELN_SOLL)
                + list(_FREMD_NPM_REGELN_SOLL))
    assert argv[i + 1:j] == erwartet
    # Die Sperren Listen-DIREKT hinter --disallowedTools (ein folgender
    # Schalter beendet jede Liste; der Prompt kommt per stdin) — und ohne
    # effort/werkzeuge/--add-dir endet das argv mit der Sperren-Liste.
    assert argv[j + 1:] == list(_FREMD_NPM_SPERREN_SOLL)
    for regel in _FREMD_NPM_REGELN_SOLL:
        assert argv.count(regel) == 1, regel


def test_claude_argv_bau_anderes_programm_bleibt_bestand_mit_zeile(tmp_path, capsys):
    stueck = _fremd_werkstueck(tmp_path, '{"test": ["powershell", "-c", "1"]}',
                               name="werkstueck-ps")
    bestand = ca._claude_argv("fake-claude", "sonnet", bau_modus=True)
    argv2 = ca._claude_argv("fake-claude", "sonnet", bau_modus=True,
                            workspace_root=str(stueck))
    err = capsys.readouterr().err
    assert argv2 == bestand, argv2[len(bestand):]
    assert err.startswith("[BAU-FREIGABE]"), err
    assert "nicht auf der Zulassungsliste" in err, err


def test_claude_argv_bau_ohne_projekt_datei_bleibt_bestand(tmp_path, capsys):
    stueck = _fremd_werkstueck(tmp_path, None, name="werkstueck-leer")
    bestand = ca._claude_argv("fake-claude", "sonnet", bau_modus=True)
    argv2 = ca._claude_argv("fake-claude", "sonnet", bau_modus=True,
                            workspace_root=str(stueck))
    assert argv2 == bestand, argv2[len(bestand):]
    assert capsys.readouterr().err == "", "Kein fremd-Projekt: keine Zeile"


def test_claude_argv_bau_kaputte_projekt_datei_bleibt_bestand_mit_zeile(tmp_path, capsys):
    stueck = _fremd_werkstueck(tmp_path, "{kaputt", name="werkstueck-kaputt")
    bestand = ca._claude_argv("fake-claude", "sonnet", bau_modus=True)
    argv2 = ca._claude_argv("fake-claude", "sonnet", bau_modus=True,
                            workspace_root=str(stueck))
    err = capsys.readouterr().err
    assert argv2 == bestand, argv2[len(bestand):]
    assert err.startswith("[BAU-FREIGABE]") and "nicht lesbar" in err, err


def test_claude_fremd_regeln_nur_im_bau_weg(tmp_path, capsys):
    stueck = _fremd_werkstueck(tmp_path, '{"test": ["npm.cmd", "run", "pruefung"]}')
    for argv in (ca._claude_argv("fake-claude", "sonnet",
                                 workspace_root=str(stueck)),
                 ca._claude_argv("fake-claude", "sonnet", bau_modus=False,
                                 workspace_root=str(stueck))):
        assert "--disallowedTools" not in argv
        for regel in _FREMD_NPM_REGELN_SOLL:
            assert regel not in argv, regel
        assert "--allowedTools" not in argv
    assert capsys.readouterr().err == "", "Pruef-Weg ohne bau_modus: keine Zeile"


def test_cmd_run_befehls_liste_nur_mit_schalter():
    """cmd_run-Weg: ohne --erlaube-datei-schreiben (auch mit --anlass bau)
    keine Befehls-Regel im claude-argv; mit dem Schalter alle acht."""
    captured = {}

    def fake_spawn(argv, prompt_text, timeout, **kw):
        captured["argv"] = argv
        return "VERDIKT GO\n", "", 0

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-claude"
    p = _write("Bau-Auftrag.\n")
    try:
        code, _out = _run_capture(_args(p, cli="claude", model="sonnet",
                                        erlaube_datei_schreiben=True))
        assert code == ca.EX_OK, code
        for regel in _BAU_BEFEHLS_REGELN_SOLL:
            assert regel in captured["argv"], "%s fehlt trotz Schalter" % regel

        for kw in ({}, {"anlass": "bau"}, {"anlass": "pruefung"}):
            captured.clear()
            code, _out = _run_capture(_args(p, cli="claude", model="sonnet",
                                            **kw))
            assert code == ca.EX_OK, code
            assert "--allowedTools" not in captured["argv"], kw
            for regel in _BAU_BEFEHLS_REGELN_SOLL:
                assert regel not in captured["argv"], \
                    "%s ohne Schalter (%r)" % (regel, kw)
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_claude_ist_schreibfaehiger_zweig():
    """cmd_build-Riegel laesst claude durch: Membership-Assertion, kein Spawn."""
    import build
    assert "claude" in build.SCHREIBFAEHIGE_CLIS


def test_multiline_prompt_reaches_stdin_intact():
    """Mehrzeiliger Prompt (Code/Diff) geht VOLLSTAENDIG via stdin durch, nicht
    abgeschnitten und nicht ins argv."""
    captured = {}

    def fake_spawn(argv, prompt_text, timeout, **kw):
        captured["argv"] = argv
        captured["prompt_text"] = prompt_text
        return "VERDIKT GO\n", "", 0

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    multiline = (
        "Zeile 1: Auftrag\n"
        "    def foo():\n"
        "        return 42\n"
        "Zeile 4: Ende\n"
    )
    p = _write(multiline)
    try:
        code, out = _run_capture(_args(p, cli="opencode"))
        assert code == ca.EX_OK, code
        # Prompt komplett + mit exakter Einrueckung durchgereicht (nicht nur Zeile 1)
        assert captured["prompt_text"] == ca.PI_HELFER_STARTSATZ + "\n\n" + multiline
        assert "        return 42" in captured["prompt_text"]
        assert captured["prompt_text"].count("\n") == 6
        # und garantiert NICHT im argv gelandet
        assert all("return 42" not in a for a in captured["argv"])
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


class _FakeStrom:
    """Minimaler binaerer Lese-Strom fuer die _spawn-Attrappen."""

    def __init__(self, stuecke=()):
        self._stuecke = list(stuecke)
        self.closed = False

    def read(self, n=-1):
        if self._stuecke:
            return self._stuecke.pop(0)
        return b""

    def write(self, daten):
        return len(daten)

    def flush(self):
        pass

    def close(self):
        self.closed = True


class _FakeProc:
    """Prozess-Attrappe fuer den NEUEN _spawn-Vertrag (Stroeme statt communicate).

    ANGEPASST in W-NEU-ADAPTER-ZUSTAND-1: die alte Attrappe modellierte
    `communicate(input=..., timeout=...)`. Diese Methode ruft `_spawn` nicht mehr
    — der Adapter liest die Stroeme jetzt inkrementell mit, genau das ist der
    Gegenstand der Welle. Der Test prueft unveraendert dieselbe Zusicherung:
    Zeitgrenze gerissen -> Prozessbaum-Kill + TimeoutExpired.
    """

    pid = 4242
    returncode = None

    def __init__(self, stdout=(), stderr=(), lebt=True):
        self.stdin = _FakeStrom()
        self.stdout = _FakeStrom(stdout)
        self.stderr = _FakeStrom(stderr)
        self._lebt = lebt

    def poll(self):
        return None if self._lebt else 0

    def wait(self, timeout=None):
        self._lebt = False
        self.returncode = 0
        return 0


def test_spawn_notbremse_kills_tree():
    """#2 (angepasst): gerissene Zeit-Notbremse ruft _kill_tree und wirft weiter.

    Neu zusaetzlich abgesichert: die Ausnahme traegt die bis dahin gesammelten
    Stroeme mit (`.output`/`.stderr`) — ohne sie koennte cmd_run auf diesem Pfad
    keine Envelope bauen und der Grund waere wieder verschluckt.
    """
    import subprocess as _sp
    killed = {"called": False}
    proc = _FakeProc(stderr=[b"etwas passiert\n"])

    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    ca._kill_tree = lambda p: killed.__setitem__("called", True)
    try:
        raised = None
        try:
            ca._spawn(["fake-bin", "run"], "PROMPT", timeout=1)
        except _sp.TimeoutExpired as exc:
            raised = exc
        assert raised is not None, "Timeout muss weitergeworfen werden"
        assert killed["called"], "_kill_tree wurde nicht gerufen"
        assert "etwas passiert" in (raised.stderr or ""), \
            "Teil-Ausgabe muss an der Ausnahme haengen"
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill


def test_spawn_liest_inkrementell_und_fuettert_den_puls():
    """A2: _spawn reicht jeden Chunk an den Puls durch, WAEHREND der Lauf laeuft —
    und bricht ab, sobald ein Riegel greift (kein Warten aufs Lauf-Ende)."""
    import adapter_puls
    killed = {"called": False}
    limit = (b'level=ERROR error.error="AI_RetryError: Failed after 3 attempts. '
             b'Last error: The usage limit has been reached"\n')
    proc = _FakeProc(stderr=[limit])
    puls = adapter_puls.Puls()

    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    ca._kill_tree = lambda p: (killed.__setitem__("called", True), p.wait())
    try:
        out, err, rc = ca._spawn(["fake-bin", "run"], "PROMPT", timeout=0, puls=puls)
        assert "usage limit" in err, "stderr muss gepuffert ankommen"
        assert out == ""
        assert killed["called"], "Riegel muss denselben Baum-Kill ausloesen"
        treffer = puls.pruefe()
        assert treffer is not None and treffer.grund_code == "kontingent_erschoepft"
        assert puls.bytes_stderr > 0, "Bytes muessen waehrend des Laufs gezaehlt sein"
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill


def test_lastsicht_spawn_zaehlt_genau_einen_modellstart(monkeypatch):
    """W-TESTGATE-LASTSICHT-1: der echte Modell-Popen ist genau eine Zaehlstelle
    mit Startspanne; die zur Aufrufzeit aufgeloeste Popen-Attrappe greift weiter
    und bekommt unveraendert stdin/stdout/stderr/env/creationflags."""
    import lastsicht
    monkeypatch.setattr(lastsicht, "_stand", {})
    monkeypatch.setattr(lastsicht, "_atexit_registriert", True)
    gesehen = {}
    proc = _FakeProc(stdout=[b"ok\n"], lebt=False)

    def popen(argv, **kw):
        gesehen.update(kw, argv=argv)
        return proc

    monkeypatch.setattr(ca.subprocess, "Popen", popen)
    out, _err, _rc = ca._spawn(["claude", "-p"], "PROMPT", timeout=0)
    assert gesehen["argv"] == ["claude", "-p"]
    assert {"stdin", "stdout", "stderr", "env", "bufsize"} <= set(gesehen)
    art = lastsicht.zusammenfassung()["arten"]["modell_cli"]
    assert (art["versuche"], art["erfolg"], art["startspanne_anzahl"]) == (1, 1, 1)


def test_lastsicht_spawn_startfehler_getrennt_und_weitergereicht(monkeypatch):
    import lastsicht
    monkeypatch.setattr(lastsicht, "_stand", {})
    monkeypatch.setattr(lastsicht, "_atexit_registriert", True)

    def popen(argv, **kw):
        raise FileNotFoundError("claude fehlt")

    monkeypatch.setattr(ca.subprocess, "Popen", popen)
    with pytest.raises(FileNotFoundError):
        ca._spawn(["claude", "-p"], "PROMPT", timeout=0)
    art = lastsicht.zusammenfassung()["arten"]["modell_cli"]
    assert (art["versuche"], art["erfolg"], art["fehler"]) == (1, 0, 1)


# --- A3: Abbruch mit benanntem Grund ---------------------------------------- #

_LIMIT_ZEILE = ('level=ERROR error.error="AI_RetryError: Failed after 3 attempts. '
                'Last error: The usage limit has been reached"')


def test_abbruch_gibt_envelope_mit_grund_und_exit_1():
    """Der Kern der Welle: bei Zustands-Abbruch geht die Envelope TROTZDEM raus,
    traegt den benannten Grund in meta — und der Exit bleibt EX_RUN_ERROR (1).
    KEIN neuer Exit-Code (Hans-Entscheid D5)."""
    def fake_spawn(argv, prompt_text, timeout, puls=None, **kw):
        puls.fuettere("stderr", _LIMIT_ZEILE + "\n")
        return "", _LIMIT_ZEILE + "\n", 1

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p))
        assert code == ca.EX_RUN_ERROR, code
        env = json.loads(out)
        meta = env["meta"]
        assert meta["abbruch_grund"] == "kontingent_erschoepft"
        assert "usage limit" in meta["abbruch_beleg"]
        assert meta["run_status"] == "abgebrochen"
        assert meta["zustand"] == "blockiert"
        assert meta["bytes_stderr"] > 0
        assert "last_activity_at" in meta
        # raw_output bleibt stdout und NUR stdout (Zusicherung B)
        assert env["raw_output"] == ""
        assert "usage limit" not in env["raw_output"]
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_kein_neuer_exit_code():
    """D5: der Exit-Vertrag bleibt exakt 0/1/3/4/5 — kein sechster Code."""
    codes = {ca.EX_OK, ca.EX_RUN_ERROR, ca.EX_SECRET, ca.EX_TIMEOUT, ca.EX_NOT_FOUND}
    assert codes == {0, 1, 3, 4, 5}
    assert not [n for n in dir(ca) if n.startswith("EX_") and getattr(ca, n) == 6]


# --------------------------------------------------------------------------- #
# SYS-PRUEFER-ROBUST-01 W-D2-ADAPTER: der Adapter haelt WORTLAUT + ART eines
# getypten Anbieter-/Lokal-Fehlers additiv auf dem Puls fest (notbremse-
# unabhaengig), gespeist AUSSCHLIESSLICH aus dem getypten type=="error"-Ereignis.
# FIXTURE-REGEL (Verfeinerung B): der reale Parser liest error.data.message ->
# error.name -> Rohzeile; jede Positiv-Fixture legt den Limit-Text nach
# error.data.message.
# --------------------------------------------------------------------------- #
def test_d2_getypter_provider_fehler_setzt_text_und_art():
    """Positiv (ECHTER Parser + echte Verbuchung): ein getyptes opencode-
    Fehlerereignis MIT statusCode (429) laeuft durch den realen `_spawn` ->
    `_opencode_ereignis_aus_zeile` typt es als KIND_PROVIDER_ERROR, die
    Verbuchung haelt Text + Art additiv auf dem Puls fest."""
    import adapter_puls
    zeile = json.dumps({"type": "error",
                        "error": {"data": {"message": "usage limit reached",
                                           "statusCode": 429}}})
    # 1) Der ECHTE Parser typt die Zeile als Anbieter-Fehler (mit statusCode).
    ereignis = ca._opencode_ereignis_aus_zeile(zeile)
    assert ereignis.kind == adapter_puls.KIND_PROVIDER_ERROR, ereignis.kind
    assert "usage limit" in ereignis.text
    # 2) Der reale _spawn parst + verbucht dieselbe Zeile aus dem stdout-Strom.
    proc = _FakeProc(stdout=[(zeile + "\n").encode("utf-8")])
    puls = adapter_puls.Puls()
    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    ca._kill_tree = lambda p: p.wait()
    try:
        ca._spawn(["fake-bin", "run"], "PROMPT", timeout=0, puls=puls, cli="opencode")
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill
    assert getattr(puls, "lauf_strukturierter_fehler", False) is True
    assert getattr(puls, "strukturierter_fehler_art", "") == "provider"
    assert "usage limit" in getattr(puls, "strukturierter_fehler_text", "")


def test_d2_provider_fehler_ueberlebt_notbremse_im_meta():
    """Positiv (Notbremse-Ueberleben): faellt die Zeit-Notbremse, NACHDEM ein
    getyptes Anbieter-Fehlerereignis Text/Art auf dem Puls gesetzt hat, bleibt
    der Beleg erhalten -> `meta` traegt ihn, `abbruch_grund` bleibt "notbremse"
    (Prioritaetskette unveraendert). Die Naht im fake_spawn spiegelt exakt die
    Felder, die `test_d2_getypter_provider_fehler_setzt_text_und_art` gegen den
    echten `_spawn` absichert."""
    import subprocess as _sp
    import adapter_puls
    zeile = json.dumps({"type": "error",
                        "error": {"data": {"message":
                                           "Monthly usage limit reached. Resets in 9 days",
                                           "statusCode": 429}}})

    def fake_spawn(argv, prompt_text, timeout, puls=None, **kw):
        ev = ca._ereignis_aus_zeile("opencode", zeile)   # ECHTER Parser
        puls.lauf_strukturierter_fehler = True
        puls.strukturierter_fehler_text = ev.text
        puls.strukturierter_fehler_art = (
            "provider" if ev.kind == adapter_puls.KIND_PROVIDER_ERROR else "local")
        raise _sp.TimeoutExpired(argv, timeout, output="", stderr="")

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p))
        assert code == ca.EX_TIMEOUT, code
        meta = json.loads(out)["meta"]
        assert meta["abbruch_grund"] == "notbremse", meta["abbruch_grund"]
        assert meta["strukturierter_fehler"] is True
        assert meta["strukturierter_fehler_art"] == "provider"
        assert "usage limit" in meta["strukturierter_fehler_text"]
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_d2_notbremse_ohne_getyptes_ereignis_laesst_felder_leer():
    """Negativ 1: Notbremse, ohne je ein getyptes Ereignis gesehen zu haben ->
    beide Felder leer/False (kein erfundenes Signal)."""
    import subprocess as _sp

    def fake_spawn(argv, prompt_text, timeout, puls=None, **kw):
        raise _sp.TimeoutExpired(argv, timeout, output="", stderr="teil-ausgabe\n")

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p))
        assert code == ca.EX_TIMEOUT, code
        meta = json.loads(out)["meta"]
        assert meta["abbruch_grund"] == "notbremse"
        assert meta["strukturierter_fehler"] is False
        assert meta["strukturierter_fehler_text"] == ""
        assert meta["strukturierter_fehler_art"] == ""
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_d2_unstrukturierte_stderr_zitat_setzt_kein_signal():
    """Negativ 2 (Herkunft): eine stderr-Zeile, die ein Limit-Wort nur ZITIERT
    (kein type=="error"-Objekt), setzt das getypte Fehler-Signal NICHT ->
    `strukturierter_fehler` bleibt False, keine Art/kein Text. Genau der
    Fehl-Treffer, den der rohe Vier-Felder-Scan frueher erzeugt haette."""
    import adapter_puls
    proc = _FakeProc(
        stderr=[b"permission denied: policy mentions 'usage limit'\n"],
        lebt=False)
    puls = adapter_puls.Puls()
    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    ca._kill_tree = lambda p: p.wait()
    try:
        ca._spawn(["fake-bin", "run"], "PROMPT", timeout=0, puls=puls, cli="opencode")
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill
    assert getattr(puls, "lauf_strukturierter_fehler", False) is False
    assert getattr(puls, "strukturierter_fehler_art", "") == ""
    assert getattr(puls, "strukturierter_fehler_text", "") == ""


def test_d2_lokaler_fehler_setzt_art_local():
    """Negativ 3 (Verfeinerung A): ein getyptes error-Ereignis OHNE statusCode
    ist ein KIND_LOCAL_ERROR -> art=="local", auch wenn sein Text ein Limit-Wort
    enthaelt. Der Gegencheck-Test belegt separat, dass "local" keinen
    Kontingent-Match ausloest."""
    import adapter_puls
    zeile = json.dumps({"type": "error",
                        "error": {"data": {"message": "quota/billing 429 in local log"}}})
    ereignis = ca._opencode_ereignis_aus_zeile(zeile)
    assert ereignis.kind == adapter_puls.KIND_LOCAL_ERROR, ereignis.kind
    proc = _FakeProc(stdout=[(zeile + "\n").encode("utf-8")])
    puls = adapter_puls.Puls()
    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    ca._kill_tree = lambda p: p.wait()
    try:
        ca._spawn(["fake-bin", "run"], "PROMPT", timeout=0, puls=puls, cli="opencode")
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill
    assert getattr(puls, "strukturierter_fehler_art", "") == "local"
    assert "quota" in getattr(puls, "strukturierter_fehler_text", "")


def test_normaler_lauf_hat_abbruch_grund_null():
    """Gegenprobe: ohne Riegel-Treffer ist abbruch_grund null und Exit 0."""
    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = lambda argv, t, timeout, **kw: ("VERDIKT GO\n", "", 0)
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p))
        assert code == ca.EX_OK, code
        meta = json.loads(out)["meta"]
        assert meta["abbruch_grund"] is None
        assert meta["run_status"] == "ok"
        assert meta["zustand"] == "arbeitet"
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_secret_in_abbruch_beleg_blockt_fail_closed():
    """E1b-B: der Ausgabe-Riegel ist abgebaut — ein Secret-artiger Text in der
    Abbruch-Belegzeile fuehrt nicht mehr zu Exit 3; der Abbruch-Pfad bleibt
    sichtbar (Testname historisch, ID bleibt)."""
    fake_key = "AKIA" + "IOSFODNN7" + "EXAMPLE"
    giftzeile = _LIMIT_ZEILE + " token=" + fake_key

    def fake_spawn(argv, prompt_text, timeout, puls=None, **kw):
        puls.fuettere("stderr", giftzeile + "\n")
        return "", "sauberer stderr ohne Geheimnis\n", 1

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p))
        assert code != ca.EX_SECRET, code
        assert json.loads(out)["meta"]["abbruch_grund"], "Abbruch-Pfad bleibt sichtbar"
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_secret_in_abbruch_beleg_leckt_nicht_in_die_puls_datei():
    """HARTE GRENZE, zweiter Kanal: die PULS-DATEI darf das Secret nicht tragen.

    Herkunft (Gegencheck-Blocker F3, 2026-07-28): der Test darueber setzt KEINE
    `--puls-datei` und deckte damit genau die Luecke zu, die der Bau neu
    aufgemacht hatte — die Puls-Datei wird auf die Platte geschrieben, BEVOR der
    Ausgabe-Geheimnis-Riegel laeuft. Ein Secret in der Belegzeile lag also
    ungeprueft im Dateisystem, waehrend der Riegel nur die Envelope schuetzte.
    Gruen und trotzdem blind.

    Wurzel-Fix: `Treffer.als_dict()` gibt die Belegzeile gar nicht mehr aus.
    Faellt der Fix weg, wird dieser Test rot — mit dem Secret in der Datei."""
    fake_key = "AKIA" + "IOSFODNN7" + "EXAMPLE"
    giftzeile = _LIMIT_ZEILE + " token=" + fake_key

    def fake_spawn(argv, prompt_text, timeout, puls=None, puls_datei=None, **kw):
        puls.fuettere("stderr", giftzeile + "\n")
        if puls_datei:                       # wie der echte _spawn: schreibt mit
            adapter_puls.schreibe_puls(puls_datei, puls)
        return "", "sauberer stderr ohne Geheimnis\n", 1

    fd, pulsdatei = tempfile.mkstemp(suffix="_test_puls.json")
    os.close(fd)
    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p, puls_datei=pulsdatei))
        assert code != ca.EX_SECRET, code
        roh = open(pulsdatei, encoding="utf-8").read()
        assert fake_key not in roh, (
            "Secret liegt in der Puls-Datei — der Riegel schuetzt nur die "
            "Envelope, die Datei ist ein DRITTER Ausgabe-Kanal")
        assert giftzeile not in roh, "Fremd-Rohtext gehoert nicht in die Puls-Datei"
        # Gegenprobe: der Zustand bleibt trotzdem vollstaendig beobachtbar.
        daten = json.loads(roh)
        assert daten["zustand"] == adapter_puls.ZUSTAND_BLOCKIERT
        assert daten["treffer"]["grund_code"] == "kontingent_erschoepft"
        assert "belegzeile" not in daten["treffer"]
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)
        os.path.exists(pulsdatei) and os.unlink(pulsdatei)


def test_notbremse_gibt_envelope_und_bleibt_exit_4():
    """Auch der Notbremsen-Pfad verschluckt die Envelope nicht mehr — aber der
    Exit-Code 4 bedeutet unveraendert genau 'Timeout' (kein Umdeuten)."""
    import subprocess as _sp

    def fake_spawn(argv, prompt_text, timeout, puls=None, **kw):
        raise _sp.TimeoutExpired(argv, timeout, output="halbe Antwort",
                                 stderr="halber Fehlertext")

    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = fake_spawn
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p, timeout=1))
        assert code == ca.EX_TIMEOUT, code
        meta = json.loads(out)["meta"]
        assert meta["abbruch_grund"] == "notbremse"
        assert meta["run_status"] == "abgebrochen"
        assert "halber Fehlertext" in meta["stderr_tail"]
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_default_timeout_ist_aus():
    """D1: die Zeitgrenze ist ab Werk AUS (0), nicht 600 und nicht 14400."""
    assert ca.DEFAULT_TIMEOUT == 0


def test_timeout_null_ist_unbegrenzt_nicht_sofort_abbrechen():
    """timeout=0 darf NICHT als 'sofort abbrechen' gedeutet werden."""
    import subprocess as _sp
    proc = _FakeProc(stdout=[b"fertig\n"])

    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    ca._kill_tree = lambda p: p.wait()
    try:
        # Kind beendet sich nach dem ersten Schleifendurchlauf
        def _poll():
            proc._lebt = False
            proc.returncode = 0
            return 0
        proc.poll = _poll
        out, err, rc = ca._spawn(["fake-bin"], "PROMPT", timeout=0)
        assert rc == 0
    except _sp.TimeoutExpired:
        raise AssertionError("timeout=0 wurde faelschlich als Zeitgrenze gedeutet")
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill


# --- Ende-zu-Ende gegen die Attrappen-CLI (deterministisch, ohne echtes CLI) - #

def _fixture(name):
    return str(_REPO / "tests" / "fixtures" / name)


def _lauf_mit_fake_cli(fake, extra_args="", zusatz_argv=()):
    """cli_adapter als ECHTEN Subprozess gegen eine Attrappen-CLI laufen lassen."""
    import subprocess
    p = _write("sag OK\n")
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = _fixture(fake)
    env["KS_FAKE_CLI_ARGS"] = extra_args
    env["PYTHONIOENCODING"] = "utf-8"
    heim = _env_heim_ohne_opencode(env)
    try:
        cp = subprocess.run(
            [sys.executable, str(_REPO / "scripts" / "cli_adapter.py"), "run",
             "--cli", "opencode", "--model", "fake/x", "--prompt-file", p,
             *zusatz_argv],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=180)
        return cp
    finally:
        os.unlink(p)
        shutil.rmtree(heim, ignore_errors=True)


def _lauf_echt_opencode_mit_stderr(stdout_jsonl, stderr_text="", zusatz_argv=()):
    """Echten cli_adapter-Subprozess mit `--cli opencode` fahren, dessen Fake-CLI
    (KS_FAKE_CLI-Naht) `stderr_text` auf stderr und `stdout_jsonl` byte-getreu auf
    stdout schreibt und dann sauber endet. Fuer den E4-Nachweis: opencode-stderr ist
    der DEBUG-Kanal eines strukturierten CLIs und darf keinen Signal-/Wiederholungs-
    Stopp mehr ausloesen (kein Haenger, weil der Fake selbst endet)."""
    import subprocess as _sp
    fake = tempfile.NamedTemporaryFile("w", suffix="_fake_oc.py", delete=False,
                                       encoding="utf-8")
    fake.write("import sys\n"
               "sys.stdout.reconfigure(encoding='utf-8')\n"
               "sys.stderr.reconfigure(encoding='utf-8')\n"
               "sys.stderr.write(%r)\n"
               "sys.stderr.flush()\n"
               "sys.stdout.write(%r)\n" % (stderr_text, stdout_jsonl))
    fake.close()
    p = _write("Hauptstadt?\n")
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = fake.name
    env["PYTHONIOENCODING"] = "utf-8"
    heim = _env_heim_ohne_opencode(env)
    try:
        return _sp.run(
            [sys.executable, str(_REPO / "scripts" / "cli_adapter.py"), "run",
             "--cli", "opencode", "--model", "fake/x", "--prompt-file", p,
             *zusatz_argv],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=60)
    finally:
        os.unlink(fake.name)
        os.unlink(p)
        shutil.rmtree(heim, ignore_errors=True)


def test_e2e_opencode_stderr_limit_stoppt_nicht_mehr():
    """(E4-Nachzug) VERENGT durch SYS-KONTINGENT-ROBUST-01 W-KONT-1 (c), NICHT
    aufgehoben (Hans-Go 2026-09-13, Option A; Beleg MEMO_Pruefer-Ausfaelle.md:
    136-144, 2026-09-05): der 2026-09-02-Kern gilt weiter fuer den GESUNDEN
    Lauf — hat die Modellantwort schon begonnen (`antwort_begonnen==True`), ist der
    strukturierte opencode-stderr Debug-Rauschen und loest KEINEN Signal-Stopp aus,
    auch mit vollem Limit-Wortlaut. (Der stumme Anlauf-Fall VOR Antwortbeginn stoppt
    jetzt sehr wohl — Positiv-Nachweis in
    test_adapter_puls.py::test_e4_strukturierte_konto_absage_im_anlauf_stoppt.)
    Deterministisch ueber `_spawn_opencode` (drained stdout zuerst -> antwort_begonnen
    steht VOR der stderr-Signatur), wie der weiter gruene e2e-Test unten. Der echte
    strukturierte Anbieterfall stoppt weiter (test_e2_gueltiger_text_dann_error_...)."""
    stdout_jsonl = '{"type":"text","part":{"type":"text","text":"Paris"}}\n'
    out, err, _rc, puls = _spawn_opencode(stdout_jsonl, stderr_text=_LIMIT_ZEILE + "\n")
    assert out == "Paris", repr(out)
    assert puls.antwort_begonnen is True
    assert puls.pruefe() is None, (
        "nach Antwortbeginn: strukturierter stderr darf keinen Signal-Stopp ausloesen")
    assert "usage limit" in err, "der stderr kommt trotzdem gepuffert an"
    assert puls.bytes_stderr > 0, "der stderr zaehlt weiter als Aktivitaet"


def test_e2e_gesunder_lauf_laeuft_ohne_zeit_riegel_bis_ende():
    """§6.2 im Kleinen + SYS-HERKUNFT-01 E2 fail-closed (Audit-korrigiert).

    §6.2-Substanz (unveraendert geprueft): ein ruhiger Lauf wird von KEINEM
    ZEIT-/Stille-/Wiederholungs-Riegel getroffen — er laeuft die vollen ~4 s durch
    (`duration_s >= 3.5`), es fliessen durchgehend Bytes (kein `still`), die
    zeilenumbruchlosen Punkte erzeugen keine Signatur (kein `kreist`), keine
    Notbremse. Genau das ist der Nachweis "Zeit allein ist nie ein Fehler".

    KORRIGIERT (Audit-Nachbesserung, kein Trick): fuer `--cli opencode` ist stdout
    der STRUKTURIERTE JSONL-Kanal. Der Punkte-Heartbeat der Attrappe ist dort ein
    unparsebares `unknown`-Ereignis -> das Lauf-ENDE ist nicht sicher auswertbar,
    und der Lauf endet fail-closed als `run_error` mit dem benannten Grund
    `opencode_unbekanntes_ereignis` (Konzept §11, Bauplan §116). Die fruehere
    Fassung erwartete hier Exit 0 ("ok trotz unknown") — genau die Fail-closed-
    Luecke, die der Audit fand. Zugleich belegt der Test die Design-Entscheidung
    KEIN Sofort-Stopp: das unknown faellt erst am Stromende (die Punkte puffern
    bis zum finalen \\n), der Lauf wird also NICHT vorzeitig gekillt, sondern erst
    am Ausgang als unzuverlaessig verworfen. raw_output bleibt leer (der Heartbeat
    war nie Modelltext)."""
    cp = _lauf_mit_fake_cli("fake_cli_ruhig.py", extra_args="--dauer 4 --takt 0.2")
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-500:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    # §6.2: KEIN Zeit-/Stille-/Wiederholungs-Riegel, KEINE Notbremse — der Lauf
    # ging die volle Dauer durch; der Grund ist AUSSCHLIESSLICH das fail-closed
    # unknown, nicht ein vorzeitiger Riegel.
    assert env["meta"]["duration_s"] >= 3.5, env["meta"]["duration_s"]
    assert env["meta"]["abbruch_grund"] == "opencode_unbekanntes_ereignis", env["meta"]
    assert env["meta"]["run_status"] == "run_error", env["meta"]
    # E2 fail-closed: nicht-JSON-Heartbeat wird weder Modelltext noch Falsch-`ok`.
    assert env["raw_output"] == "", repr(env["raw_output"])
    assert env["meta"]["antwort_begonnen"] is False


def test_e2e_puls_datei_zeigt_den_zustand_waehrend_des_laufs():
    """§6.3: der Zustand ist von aussen maschinell lesbar, und der (strukturierte)
    opencode-stderr zaehlt als Aktivitaet.

    (E4-Nachzug) Die fruehere Fassung erzwang den Endzustand ueber einen
    stderr-Signal-Stopp mit `fake_cli_limit.py`; fuer strukturiertes opencode ist
    der stderr aber Debug-Rauschen (kein Stopp). Der Nachweis bleibt: die Puls-Datei
    ist lesbar und `bytes_stderr > 0` (der Debug-stderr wurde als Aktivitaet
    gezaehlt, ohne den Riegel auszuloesen).

    VERENGT durch SYS-KONTINGENT-ROBUST-01 W-KONT-1 (c), NICHT aufgehoben (Hans-Go
    2026-09-13, Option A; Beleg MEMO_Pruefer-Ausfaelle.md:136-144): dieser Test
    fuehrt den ECHTEN Subprozess (fuer die Puls-Datei) und liest beide Stroeme in
    nebenlaeufigen Reader-Threads — die Reihenfolge stdout/stderr ist damit NICHT
    deterministisch. Seit (c) wuerde eine KONTO-Absage-Signatur, die vor der Antwort
    einliefe, korrekt stoppen; um den hier gemeinten GESUNDEN Debug-Nachweis
    ordnungs-robust zu halten, traegt der stderr jetzt eine harmlose Debug-Zeile
    OHNE Absage-Signatur (`level=INFO`, kein `error.error=`) — sie zaehlt als
    Aktivitaet, loest aber (wie im 2026-09-02-Kern) nie einen Stopp aus. Der
    Limit-Wortlaut-Fall ist deterministisch anderswo abgedeckt (dieser Datei
    :987 via `_spawn_opencode`; Anlauf-Stopp in test_adapter_puls.py)."""
    import adapter_puls
    # The pulse test needs a complete native run, not an unterminated answer.
    stdout_jsonl = ('{"type":"text","part":{"type":"text","text":"Paris"}}\n'
                    '{"type":"step_finish","part":{"reason":"stop"}}\n')
    debug_stderr = "timestamp=2026-09-05T10:00:00Z level=INFO message=loading plugin cache\n"
    with tempfile.TemporaryDirectory() as d:
        pd = os.path.join(d, "puls.json")
        cp = _lauf_echt_opencode_mit_stderr(
            stdout_jsonl, stderr_text=debug_stderr,
            zusatz_argv=("--puls-datei", pd, "--puls-intervall", "0.2"))
        assert cp.returncode == ca.EX_OK, cp.stderr[-400:]
        stand = adapter_puls.lies_puls(pd)
        assert stand is not None, "Puls-Datei wurde nie geschrieben"
        assert stand["zustand"] in ("arbeitet", "steht", "blockiert")
        assert stand["bytes_stderr"] > 0


def _run_all():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    fails = []
    for t in tests:
        try:
            t()
            print("  [OK ] %s" % t.__name__)
        except AssertionError as e:
            print("  [FAIL] %s: %s" % (t.__name__, e))
            fails.append(t.__name__)
    print("\n%s" % ("ALLE GRUEN" if not fails else "FEHLER: %s" % fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(_run_all())


def test_w7_cli_kennung_wird_an_puls_durchgereicht():
    """W7: Privates Feld pruefen passt hier, weil die Datei viele Adapter-Interna absichert."""
    puls = adapter_puls.puls_aus_args(_args("dummy_prompt.txt", cli="opencode"))
    assert puls._cli == "opencode"


# --------------------------------------------------------------------------- #
# SYS-HERKUNFT-01 E1 — interner Herkunftsvertrag (Konstanten + Ausgangs-Trennung
# + Envelope-Kennung; die alten Zusagen bleiben unveraendert).
# --------------------------------------------------------------------------- #

def test_e1_jsonl_restpuffer_konstante_entschieden():
    """(Grenzwert) Der JSONL-Restpuffer ist ENTSCHIEDEN (Hans-Entscheid
    2026-09-01): 131072 Bytes = 32 x LESE_CHUNK; LESE_CHUNK bleibt 4096."""
    assert ca.LESE_CHUNK == 4096
    assert ca.JSONL_RESTPUFFER_MAX == 131072
    assert ca.JSONL_RESTPUFFER_MAX == 32 * ca.LESE_CHUNK


def test_e1_getrennte_ausgaenge_ereignis_routing():
    """(a) Getrennte Ausgaenge: NUR eine Modellantwort geht an raw_output; jedes
    andere Ereignis (Werkzeug/Protokoll/unstrukturiert) an adapter_puls. Kein
    Zusammensetzen von Werkzeuglaerm zu einer kuenstlichen Textzeile."""
    ap = adapter_puls
    modell = ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT, source=ap.SOURCE_MODEL,
                             text="VERDIKT GO")
    assert modell.ausgang() == ap.AUSGANG_RAW_OUTPUT
    for kind, src in ((ap.KIND_TOOL, ap.SOURCE_TOOL),
                      (ap.KIND_ACTIVITY, ap.SOURCE_UNKNOWN),
                      (ap.KIND_PERMISSION, ap.SOURCE_CLI),
                      (ap.KIND_SUBAGENT, ap.SOURCE_UNKNOWN),
                      (ap.KIND_UNSTRUKTURIERT, ap.SOURCE_UNKNOWN),
                      (ap.KIND_UNKNOWN, ap.SOURCE_UNKNOWN)):
        ev = ap.LaufEreignis(kind=kind, source=src, text="laerm")
        assert ev.ausgang() == ap.AUSGANG_ADAPTER_PULS, kind


def test_e1_envelope_fuehrt_antwort_begonnen_und_bleibt_stabil():
    """(e) Aeussere Envelope UNVERAENDERT: exakt {cli, model, raw_output, meta};
    raw_output byte-gleich zu stdout (rein). Zusaetzlich additiv gefuehrt:
    meta.antwort_begonnen — bei einem heute unstrukturierten Lauf (kein
    getyptes model_text-Ereignis) ist sie False (E2/E3 typisieren erst)."""
    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    ca._spawn = lambda argv, prompt_text, timeout, **kw: (
        "Analyse...\nVERDIKT GO\n", "session-log stderr\n", 0)
    ca._resolve_bin = lambda cli: "fake-opencode"
    p = _write("Bitte pruefen.\n")
    try:
        code, out = _run_capture(_args(p, cli="opencode"))
        assert code == ca.EX_OK, code
        env = json.loads(out)
        assert set(env) == {"cli", "model", "raw_output", "meta"}, set(env)
        assert env["raw_output"] == "Analyse...\nVERDIKT GO\n"
        assert "session-log" not in env["raw_output"]
        assert env["meta"]["antwort_begonnen"] is False
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


def test_e1_geheimnis_riegel_auf_ausgabe_bleibt_scharf():
    """(e) E1b-B: der Ausgabe-Riegel ist abgebaut — Secret-artiger stdout
    kommt ohne Exit 3 zurueck."""
    orig_spawn, orig_bin = ca._spawn, ca._resolve_bin
    leak = "sk-" + "ant-" + "abcdEFGH1234abcdEFGH1234"  # pragma: allowlist secret
    ca._spawn = lambda argv, prompt_text, timeout, **kw: ("Antwort " + leak + "\n", "", 0)
    ca._resolve_bin = lambda cli: "fake-bin"
    p = _write("Harmloser Prompt.\n")
    try:
        code, out = _run_capture(_args(p))
        assert code == ca.EX_OK, code
        assert leak in json.loads(out)["raw_output"]
    finally:
        ca._spawn, ca._resolve_bin = orig_spawn, orig_bin
        os.unlink(p)


# --------------------------------------------------------------------------- #
# SYS-HERKUNFT-01 E2 — OpenCode strukturiert angebunden (--format json + JSONL-
# Parser ueber den E1-Herkunftsvertrag). Tests gegen die ECHTEN Mess-Fixturen
# unter tests/fixtures/ (case1 seit W-KSBAU-3.3 verlustfrei als UTF-8 gespeichert).
# --------------------------------------------------------------------------- #

_FIX = _REPO / "tests" / "fixtures"


def _fixture_text(name, encoding):
    """Fixture nach ihrer Speicherkodierung -> logischer JSONL-Text.
    case1 war ein UTF-16-Windows-Capture; seit W-KSBAU-3.3 liegt derselbe
    Text durchsuchbar als UTF-8 vor. Die getestete Pipe liefert UTF-8."""
    return (_FIX / name).read_bytes().decode(encoding)


def _utf8_chunks(text, groesse=None):
    """Logischen Text als UTF-8-Bytes in LESE_CHUNK-Portionen — genau so, wie die
    Produktions-Pipe stdout liefert (Bytes -> inkrementeller UTF-8-Dekoder). Ein
    54-KB-`tool_use`-Block wird damit ueber ~14 Chunks reassembliert."""
    groesse = groesse or ca.LESE_CHUNK
    b = text.encode("utf-8")
    return [b[i:i + groesse] for i in range(0, len(b), groesse)] or [b""]


class _FakeProcEndlich(_FakeProc):
    """Wie _FakeProc, stirbt aber, sobald der stdout-Strom leergelesen +
    geschlossen ist — so beendet die _spawn-Hauptschleife (poll) einen
    Normal-Lauf OHNE Riegel/Timeout."""

    def poll(self):
        return 0 if self.stdout.closed else None


def _spawn_opencode(stdout_text, stderr_text=""):
    """`_spawn` mit einem opencode-JSONL-stdout ueber den ECHTEN Parser-Pfad
    treiben. Gibt (out, err, rc, puls) zurueck."""
    proc = _FakeProcEndlich(
        stdout=_utf8_chunks(stdout_text),
        stderr=[stderr_text.encode("utf-8")] if stderr_text else [])
    proc.returncode = 0  # poll() observes stdout EOF, not a real child's exit.
    puls = adapter_puls.Puls()
    orig_popen = ca.subprocess.Popen
    ca.subprocess.Popen = lambda *a, **k: proc
    try:
        out, err, rc = ca._spawn(["fake-opencode", "run"], "P", timeout=0,
                                 puls=puls, cli="opencode")
    finally:
        ca.subprocess.Popen = orig_popen
    return out, err, rc, puls


def test_wfix12_retry_dann_text_wird_gelesen():
    # Nearest: test_e2_antwort_begonnen_nur_bei_erstem_text never sends retry;
    # drive the answer reader too, so retry cannot poison a later model answer.
    # Measured top-level shape: ticket-4649 log lines 363/1116 (#4822).
    # The truncated provider error is completed synthetically, not a recording.
    retry = json.dumps({
        'type': 'retry', 'timestamp': 1797469745539,
        'sessionID': 'test-session', 'messageID': 'test-message',
        'attempt': 2, 'nextRetryAt': 1797469747518,
        'error': {'type': 'provider.transient', 'message': 'Please retry'}})
    raw = retry + '\n' + json.dumps({
        'type': 'text', 'sessionID': 'test-session',
        'part': {'text': 'Recovered answer'}}) + '\n'
    out, _err, rc, puls = _spawn_opencode(raw)
    assert out == 'Recovered answer'
    assert rc == 0
    assert puls.antwort_begonnen
    assert not getattr(puls, 'lauf_unauswertbar', False)
    assert not getattr(puls, 'unauswertbar_beleg', None)
    assert puls.pruefe() is None


@pytest.mark.parametrize("error_type,status,message", [
    ("provider.quota", 429, "You have insufficient credits to make this request."),
    ("provider.rate_limit", 429, "Too many requests"),
    ("provider.quota", None, "Account unavailable"),
    ("provider.rate_limit", None, "Request refused"),
    ("provider.http", 429, "Request refused"),
])
def test_v244_provider_limit_reaches_envelope_and_account_marker(
        monkeypatch, tmp_path, error_type, status, message):
    """Real JSONL -> spawn -> envelope -> replacement/account classification.

    Nearest: test_d2_getypter_provider_fehler_setzt_text_und_art covers only
    V1 error.data, not V2 error.type/status/message or the account marker.
    """
    import gegencheck
    raw = _fixture_text("cli_struct_v244_opencode_provider_quota.jsonl", "utf-8")
    obj = json.loads(raw)
    obj["error"].update(type=error_type, status=status, message=message)
    # Deliberately omit the nested HTTP response: it is not the event schema.
    obj["error"].pop("response", None)
    line = json.dumps(obj) + "\n"
    real_spawn = ca._spawn

    def spawn(argv, prompt_text, timeout, puls=None, **kw):
        proc = _FakeProcEndlich(stdout=_utf8_chunks(line), stderr=[])
        with monkeypatch.context() as m:
            m.setattr(ca.subprocess, "Popen", lambda *a, **k: proc)
            return real_spawn(argv, prompt_text, timeout=timeout, puls=puls,
                              cli="opencode")

    monkeypatch.setattr(ca, "_spawn", spawn)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-opencode")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Harmloser Prompt", encoding="utf-8")
    code, out = _run_capture(_args(str(prompt)))
    env = json.loads(out)
    meta = env["meta"]
    assert code == ca.EX_RUN_ERROR
    assert env["raw_output"] == ""
    assert meta["abbruch_grund"] == "kontingent_erschoepft", meta
    assert meta["strukturierter_fehler_art"] == "provider"
    assert message in meta["strukturierter_fehler_text"]
    assert gegencheck._ist_ersetzbar(meta)[:2] == (True, "konto")
    assert gegencheck.ist_anbieter_absage(meta)[0] is True


@pytest.mark.parametrize("error", [
    {"type": "provider.http", "status": 500, "message": "Server error"},
    {"type": "local.error", "status": 429, "message": "insufficient credits"},
    {"data": {"message": "provider.quota 429 insufficient credits"}},
])
def test_v244_non_limit_or_local_error_does_not_set_account_stop(error):
    line = json.dumps({"type": "error", "error": error}) + "\n"
    _out, _err, _rc, puls = _spawn_opencode(line)
    assert puls.pruefe() is None


def test_v244_quota_fixture_is_provider_not_model_or_tool_text():
    raw = _fixture_text("cli_struct_v244_opencode_provider_quota.jsonl", "utf-8")
    ev = ca._opencode_ereignis_aus_zeile(raw)
    assert ev.kind == adapter_puls.KIND_PROVIDER_ERROR
    _out, _err, _rc, puls = _spawn_opencode(raw)
    assert puls.pruefe().grund_code == "kontingent_erschoepft"
    obj = json.loads(raw)
    for typ, part in (("text", {"text": raw}), ("tool_use", {"output": raw})):
        _out, _err, _rc, puls = _spawn_opencode(json.dumps(
            {"type": typ, "part": part, "error": obj["error"]}) + "\n")
        assert puls.pruefe() is None


def _text_aus_fixture(text):
    """Erwarteten Modelltext (die `text`-Ereignisse in Reihenfolge) aus einem
    JSONL-Text extrahieren — so, wie der Parser raw_output baut."""
    stueck = []
    for zeile in text.split("\n"):
        if not zeile.strip():
            continue
        o = json.loads(zeile)
        if o.get("type") == "text":
            stueck.append(o.get("part", {}).get("text") or "")
    return "".join(stueck)


def test_e2_parser_typt_jeden_top_level_type():
    """Parser-Einheitstest: jede top-level `type` bekommt die richtige Herkunft
    + den richtigen Ausgang (Modelltext -> raw_output, Rest -> adapter_puls)."""
    ap = adapter_puls
    norm = _fixture_text("cli_struct_20260901_opencode_json_nolog_stdout.jsonl", "utf-8")
    zeilen = [z for z in norm.split("\n") if z.strip()]
    ev_step, ev_text, ev_finish = [ca._opencode_ereignis_aus_zeile(z) for z in zeilen]
    assert ev_step.kind == ap.KIND_ACTIVITY and ev_step.source == ap.SOURCE_CLI
    assert ev_text.kind == ap.KIND_MODEL_TEXT and ev_text.source == ap.SOURCE_MODEL
    assert ev_text.text == "Paris"
    assert ev_text.ausgang() == ap.AUSGANG_RAW_OUTPUT
    assert ev_finish.kind == ap.KIND_ACTIVITY
    assert ev_finish.status == "stop"          # step_finish.part.reason
    assert ev_finish.ausgang() == ap.AUSGANG_ADAPTER_PULS
    # tool_use aus der case1-Fixture -> Werkzeug, NICHT Modellantwort.
    case1 = _fixture_text("cli_struct_20260901_case1_tool_stdout.jsonl", "utf-8")
    tool_zeile = next(z for z in case1.split("\n")
                      if z.strip() and json.loads(z).get("type") == "tool_use")
    ev_tool = ca._opencode_ereignis_aus_zeile(tool_zeile)
    assert ev_tool.kind == ap.KIND_TOOL and ev_tool.source == ap.SOURCE_TOOL
    assert ev_tool.ist_modellantwort() is False
    assert ev_tool.ausgang() == ap.AUSGANG_ADAPTER_PULS


def test_e2_normallauf_text_geht_in_raw_output():
    """(a) Normal-Lauf: nur der `text`-Inhalt ("Paris") landet byte-gleich in
    raw_output; step_start/step_finish tragen NICHTS bei. Erstes text-Ereignis
    setzt `antwort_begonnen`."""
    norm = _fixture_text("cli_struct_20260901_opencode_json_nolog_stdout.jsonl", "utf-8")
    out, _err, _rc, puls = _spawn_opencode(norm)
    assert out == "Paris", repr(out)
    assert puls.antwort_begonnen is True


def test_e4_e2e_opencode_stderr_mit_absage_wortlaut_loest_keinen_stopp_aus():
    """(E4-Nachzug, e2e ueber den ECHTEN _spawn-Weg) cli=opencode: gueltiges JSONL
    auf stdout + eine stderr-Zeile mit vollem Anbieter-Absage-Wortlaut. Der stderr
    eines STRUKTURIERT angebundenen CLIs ist Debug-Rauschen und wird als
    `strukturiert_stderr` gefuettert -> KEIN Signal-Stopp, der gesunde Lauf laeuft
    durch. Vor dem Fix (fuettere ohne kind -> Default unstrukturiert) stoppte genau
    diese Zeile den Lauf faelschlich (MEMO_Pruefer-Ausfaelle.md:672)."""
    norm = _fixture_text("cli_struct_20260901_opencode_json_nolog_stdout.jsonl", "utf-8")
    out, err, _rc, puls = _spawn_opencode(norm, stderr_text=_LIMIT_ZEILE + "\n")
    assert out == "Paris", repr(out)
    assert puls.pruefe() is None, (
        "strukturierter opencode-stderr darf keinen Signal-Stopp ausloesen")
    assert "usage limit" in err, "der stderr kommt trotzdem gepuffert an"
    assert puls.bytes_stderr > 0, "der stderr zaehlt weiter als Aktivitaet"


def test_e2_grosser_tool_block_bleibt_werkzeug_kein_modelltext():
    """(b) Der 54-KB-`tool_use`-Block (case1) bleibt Werkzeug-Nutzlast
    und wird NICHT Modelltext — raw_output traegt nur die echte Modellantwort."""
    case1 = _fixture_text("cli_struct_20260901_case1_tool_stdout.jsonl", "utf-8")
    erwartet = _text_aus_fixture(case1)
    assert erwartet and len(erwartet) < 500        # die kurze Modellantwort
    out, _err, _rc, puls = _spawn_opencode(case1)
    assert out == erwartet, repr(out[:120])
    # der grosse Werkzeug-Block ist EINE physische JSONL-Zeile > 40 KB -> er wird
    # ueber >9 LESE_CHUNK-Portionen reassembliert und darf nirgends als Modelltext
    # in raw_output landen.
    tool_zeile = next(z for z in case1.split("\n")
                      if z.strip() and json.loads(z).get("type") == "tool_use")
    assert len(tool_zeile.encode("utf-8")) > 40000    # eine Zeile, viele Chunks
    tool_output = json.loads(tool_zeile)["part"]["state"]["output"]
    assert tool_output[:60] not in out
    assert puls.antwort_begonnen is True


def test_e2_toplevel_error_ist_sofort_stoppbar():
    """(c) top-level `error`: sofort stoppbar (derselbe Baum-Kill wie ein Riegel),
    kein Modelltext in raw_output, `antwort_begonnen` bleibt False (nie
    falsch-gruen)."""
    err_text = _fixture_text(
        "cli_struct_20260901_opencode_error_json_nolog_stdout.jsonl", "utf-8")
    killed = {"called": False}
    proc = _FakeProc(stdout=_utf8_chunks(err_text))   # bleibt "am Leben"
    puls = adapter_puls.Puls()
    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    ca._kill_tree = lambda p: (killed.__setitem__("called", True), p.wait())
    try:
        out, _err, _rc = ca._spawn(["fake-opencode", "run"], "P", timeout=0,
                                   puls=puls, cli="opencode")
        assert killed["called"], "getyptes Fehlerereignis muss den Baum-Kill ausloesen"
        assert out == "", repr(out)                 # Fehler war nie Modelltext
        assert puls.antwort_begonnen is False
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill
    # und der Parser typt es source-getrennt als Anbieter-Fehler
    ev = ca._opencode_ereignis_aus_zeile(
        next(z for z in err_text.split("\n") if z.strip()))
    assert ev.kind == adapter_puls.KIND_PROVIDER_ERROR
    assert ev.source == adapter_puls.SOURCE_PROVIDER
    assert ev.status == "APIError"


def test_e2_fehlender_id_join_bleibt_unknown():
    """(d) Kein ID-Join aus Naehe/Wortlaut: ein `text` OHNE sessionID -> session_id
    bleibt None (nie geraten). Ein Objekt mit unbekanntem `type` -> unknown."""
    ev = ca._opencode_ereignis_aus_zeile(
        '{"type":"text","part":{"type":"text","text":"Paris"}}')
    assert ev.kind == adapter_puls.KIND_MODEL_TEXT
    assert ev.session_id is None                     # keine ID vorhanden -> None
    ev2 = ca._opencode_ereignis_aus_zeile('{"type":"raucht_nicht","part":{}}')
    assert ev2.kind == adapter_puls.KIND_UNKNOWN
    assert ev2.source == adapter_puls.SOURCE_UNKNOWN


def test_e2_antwort_begonnen_nur_bei_erstem_text():
    """(e) `antwort_begonnen` NUR beim ersten `text` — nicht bei step_start,
    nicht bei tool_use; ein zweites text-Ereignis zaehlt nicht doppelt."""
    ap = adapter_puls
    puls = ap.Puls()
    puls.notiere_ereignis(ca._opencode_ereignis_aus_zeile(
        '{"type":"step_start","part":{"type":"step-start"}}'))
    puls.notiere_ereignis(ca._opencode_ereignis_aus_zeile(
        '{"type":"tool_use","part":{"type":"tool","tool":"bash"}}'))
    assert puls.antwort_begonnen is False, "Struktur/Werkzeug darf sie nicht setzen"
    erstes = puls.notiere_ereignis(ca._opencode_ereignis_aus_zeile(
        '{"type":"text","part":{"type":"text","text":"A"}}'))
    zweites = puls.notiere_ereignis(ca._opencode_ereignis_aus_zeile(
        '{"type":"text","part":{"type":"text","text":"B"}}'))
    assert erstes is True and zweites is False       # kein Doppel
    assert puls.antwort_begonnen is True


def test_e2_beschaedigtes_jsonl_wird_unknown_nie_falsch_gruen():
    """(f) Beschaedigtes/halbes JSONL -> `unknown` (fail-closed), nie eine halbe
    Modellantwort. Auch im Lauf: eine kaputte Zeile pollt raw_output nicht voll."""
    ev = ca._opencode_ereignis_aus_zeile('{"type":"text","part":{"text":"Par')
    assert ev.kind == adapter_puls.KIND_UNKNOWN     # unparsebar
    assert ev.ist_modellantwort() is False
    # ganze kaputte Zeile durch den Lauf: nichts davon wird Modelltext
    out, _err, _rc, puls = _spawn_opencode('{"type":"text","part":{"text":"Par\n')
    assert out == "", repr(out)
    assert puls.antwort_begonnen is False


def test_e2_gueltiger_text_dann_unknown_endet_run_error_nie_ok():
    """(f2) GUELTIGER `text` VOR einer unbekannten/kaputten Zeile: der Modelltext
    steht zwar in raw_output, aber der Lauf endet fail-closed als `run_error`
    (nicht auswertbar), NIE als `ok` mit Teil-Antwort. Deckt die Audit-Luecke, die
    Fall (f) NICHT traf — dort kommt die kaputte Zeile OHNE vorherigen Modelltext,
    hier steht schon eine gueltige Antwort im raw_output, wenn der Parsefehler faellt.
    Der erste fuer das Endergebnis relevante Parsefehler macht die Auswertung
    unverlaesslich (Bauplan §116, Konzept §11)."""
    jsonl = ('{"type":"text","part":{"type":"text","text":"Paris"}}\n'
             '{"type":"raucht_nicht","part":{}}\n')
    # (1) Einheit ueber den echten _spawn-Parserpfad: der Text bleibt erhalten,
    # aber der Unauswertbar-Merker sitzt auf dem Puls.
    out, _err, _rc, puls = _spawn_opencode(jsonl)
    assert out == "Paris", repr(out)                       # Teiltext NICHT verworfen
    # E3: Merkername CLI-neutral (`lauf_unauswertbar`); der opencode-`abbruch_grund`
    # (unten geprueft) bleibt unveraendert.
    assert getattr(puls, "lauf_unauswertbar", False) is True
    # (2) End-to-End ueber den ECHTEN cli_adapter-Subprozess: run_status = run_error,
    # benannter abbruch_grund, Exit = EX_RUN_ERROR — trotz vorhandenem raw_output.
    cp = _lauf_echt_opencode_jsonl(jsonl)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert set(env) == {"cli", "model", "raw_output", "meta"}, set(env)
    assert env["meta"]["run_status"] == "run_error", env["meta"]
    assert env["meta"]["run_status"] != "ok"
    assert env["meta"]["abbruch_grund"] == "opencode_unbekanntes_ereignis", env["meta"]
    assert env["raw_output"] == "Paris"                    # Teiltext sichtbar, aber NICHT ok


def test_e2_gueltiger_text_dann_error_endet_run_error_nie_ok():
    """(f3) GUELTIGER `text` VOR einem GETYPTEN Fehlerereignis (top-level `error`),
    Prozess endet mit returncode 0: der Modelltext steht zwar in raw_output, aber
    der Lauf endet fail-closed als `run_error` mit benanntem `abbruch_grund`, NIE
    als `ok` mit Teil-Antwort. Deckt die zweite, zu (f2) SYMMETRISCHE Audit-Luecke
    (Rennen): endet der Prozess sauber ZWISCHEN zwei Polls, feuert der In-Schleifen-
    Sofort-Kill nicht -> der gesehene Fehler darf trotzdem nicht still durchgehen.
    Der bestehende Fehler-Test (`test_e2_toplevel_error_ist_sofort_stoppbar`) haelt
    den Fake kuenstlich am Leben und prueft NUR den Kill in `_spawn` — diesen
    End-to-End-Pfad ueber `cmd_run` deckt er NICHT ab."""
    err_zeile = _fixture_text(
        "cli_struct_20260901_opencode_error_json_nolog_stdout.jsonl", "utf-8"
    ).strip()
    jsonl = ('{"type":"text","part":{"type":"text","text":"Paris"}}\n'
             + err_zeile + "\n")
    # (1) `_spawn`-Einheit mit gemocktem Kill (Fake bleibt am Leben, wie im
    # Sofort-Stopp-Test): der Text bleibt erhalten, der Sofort-Kill feuert weiter
    # (Normalpfad intakt) UND der neue Merker sitzt auf dem Puls.
    killed = {"called": False}
    proc = _FakeProc(stdout=_utf8_chunks(jsonl))
    puls = adapter_puls.Puls()
    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    ca._kill_tree = lambda p: (killed.__setitem__("called", True), p.wait())
    try:
        out, _err, _rc = ca._spawn(["fake-opencode", "run"], "P", timeout=0,
                                   puls=puls, cli="opencode")
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill
    assert out == "Paris", repr(out)                       # Teiltext NICHT verworfen
    assert killed["called"], "getyptes Fehlerereignis muss den Sofort-Kill treiben"
    # E3: Merkername CLI-neutral (`lauf_strukturierter_fehler`); der opencode-
    # `abbruch_grund` (unten geprueft) bleibt unveraendert.
    assert getattr(puls, "lauf_strukturierter_fehler", False) is True
    # (2) End-to-End ueber den ECHTEN cli_adapter-Subprozess (das RENNEN): der Fake
    # schreibt alles und endet mit 0, der Sofort-Kill feuert real NICHT -> der
    # Merker allein muss run_status=run_error, benannten abbruch_grund und Exit
    # EX_RUN_ERROR erzwingen, trotz vorhandenem raw_output.
    cp = _lauf_echt_opencode_jsonl(jsonl)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert set(env) == {"cli", "model", "raw_output", "meta"}, set(env)
    assert env["meta"]["run_status"] == "run_error", env["meta"]
    assert env["meta"]["run_status"] != "ok"
    assert env["meta"]["abbruch_grund"] == "opencode_strukturierter_fehler", env["meta"]
    assert env["raw_output"] == "Paris"                    # Teiltext sichtbar, aber NICHT ok


def _lauf_echt_opencode_jsonl(jsonl_text, rc=0):
    """Echten cli_adapter-Subprozess mit `--cli opencode` fahren, dessen Fake-CLI
    (KS_FAKE_CLI-Naht) das gegebene JSONL byte-getreu auf stdout schreibt und
    mit `rc` endet. Kein Popen-Mock -> echtes git/wurzeln/Envelope, echter
    Parser-Pfad."""
    import subprocess as _sp
    fake = tempfile.NamedTemporaryFile("w", suffix="_fake_oc.py", delete=False,
                                       encoding="utf-8")
    fake.write("import sys\n"
               "sys.stdout.reconfigure(encoding='utf-8')\n"
               "sys.stdout.write(%r)\n"
               "sys.stdout.flush()\n"
               "sys.exit(%d)\n" % (jsonl_text, rc))
    fake.close()
    p = _write("Hauptstadt?\n")
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = fake.name
    env["PYTHONIOENCODING"] = "utf-8"
    heim = _env_heim_ohne_opencode(env)
    try:
        return _sp.run(
            [sys.executable, str(_REPO / "scripts" / "cli_adapter.py"), "run",
             "--cli", "opencode", "--model", "fake/x", "--prompt-file", p],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=60)
    finally:
        os.unlink(fake.name)
        os.unlink(p)
        shutil.rmtree(heim, ignore_errors=True)


def test_e2_cmd_run_envelope_raw_output_byte_stabil():
    """(g) End-to-End ueber den ECHTEN cli_adapter-Subprozess: aeussere Envelope
    UNVERAENDERT {cli,model,raw_output,meta}; raw_output = reiner Modelltext
    ("Paris"), byte-stabil; Exit 0 (Reissleine gewahrt)."""
    norm = _fixture_text("cli_struct_20260901_opencode_json_nolog_stdout.jsonl", "utf-8")
    cp = _lauf_echt_opencode_jsonl(norm)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert set(env) == {"cli", "model", "raw_output", "meta"}, set(env)
    assert env["raw_output"] == "Paris", repr(env["raw_output"])
    assert env["meta"]["antwort_begonnen"] is True
    assert env["meta"]["abbruch_grund"] is None


# --------------------------------------------------------------------------- #
# SYS-HERKUNFT-01 E3 (Teil 1) — Claude strukturiert angebunden
# (--output-format stream-json + JSONL-Parser ueber den E1-Herkunftsvertrag).
# Tests gegen die ECHTEN Mess-Fixturen unter tests/fixtures/ (utf-8). Dieselbe
# Fail-closed-/Herzschlag-Mechanik wie E2, nur der Zeilentyper unterscheidet das
# Vokabular. Belegfall: `result` subtype:"success" + is_error:true = ausgeloggt.
#
# GEGATETER LIVE-SMOKE (manuell, NICHT in der Standard-Suite — braucht echte,
# angemeldete claude-CLI + Netz; deshalb bewusst kein pytest-Fall). Faengt den
# Live-Riegel, den Fixture+Fake-CLI nicht sehen: claude 2.1.193 verlangt bei
# `--print`+`--output-format stream-json` zwingend `--verbose`. Der reine
# argv-Form-Test `test_claude_argv_stream_json_erzwingt_verbose` (oben) sichert
# den Flag statisch ab; dieser Befehl beweist ihn live:
#   printf 'Antworte NUR mit dem Wort: PONG' > /tmp/ks_claude_smoke.txt
#   python scripts/cli_adapter.py run --cli claude --model claude-opus-4-8 \
#     --prompt-file /tmp/ks_claude_smoke.txt --anlass smoke --timeout 60 < /dev/null
# Erwartung nach dem Fix: run_status != run_error, returncode 0, raw_output
# enthaelt PONG, bytes_stdout > 0. "Not logged in"/auth_failed = Anmelde-Zustand,
# KEIN Adapter-Fehler (der Fix bleibt korrekt, nur nicht live beweisbar).
# --------------------------------------------------------------------------- #

_CLAUDE_FIX = "cli_struct_20260901_claude_stream_stdout.jsonl"
_CLAUDE_TOOL_FIX = "cli_struct_20260907_claude_tool_stream_stdout.jsonl"


def _claude_assistant_text(jsonl_text):
    """Erwartete Modellantwort (die `assistant`-content-`text`-Bloecke in
    Reihenfolge) aus einem Claude-stream-json-Text ziehen — so, wie der Parser
    raw_output baut. Vermeidet ein Hardcode des Ersatzzeichens in der Fixture."""
    stueck = []
    for zeile in jsonl_text.split("\n"):
        if not zeile.strip():
            continue
        o = json.loads(zeile)
        if o.get("type") != "assistant":
            continue
        for block in o.get("message", {}).get("content", []):
            if isinstance(block, dict) and block.get("type") == "text":
                stueck.append(block.get("text") or "")
    return "".join(stueck)


def _spawn_claude(stdout_text, kill_mock=False, lebendig=False):
    """`_spawn` mit einem claude-stream-json-stdout ueber den ECHTEN Parser-Pfad
    (cli="claude"). `kill_mock=True` mockt `_kill_tree` (Fake bleibt am Leben, der
    Sofort-Kill wird verbucht statt real ausgefuehrt). `lebendig=True` nutzt einen
    NICHT sterbenden `_FakeProc` -> der In-Schleifen-Sofort-Kill feuert deterministisch
    (kein Rennen mit `poll()==0`, wie im opencode-Fehlertest). Gibt
    (out, err, rc, puls, killed) zurueck."""
    proc = (_FakeProc if lebendig else _FakeProcEndlich)(
        stdout=_utf8_chunks(stdout_text))
    puls = adapter_puls.Puls()
    killed = {"called": False}
    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    if kill_mock:
        ca._kill_tree = lambda p: (killed.__setitem__("called", True), p.wait())
    try:
        out, err, rc = ca._spawn(["fake-claude", "-p"], "P", timeout=0,
                                 puls=puls, cli="claude")
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill
    return out, err, rc, puls, killed


def _lauf_echt_claude_jsonl(jsonl_text):
    """Echten cli_adapter-Subprozess mit `--cli claude` fahren, dessen Fake-CLI
    (KS_FAKE_CLI-Naht) das gegebene stream-json byte-getreu auf stdout schreibt.
    Kein Popen-Mock -> echtes git/wurzeln/Envelope, echter claude-Parser-Pfad."""
    import subprocess as _sp
    fake = tempfile.NamedTemporaryFile("w", suffix="_fake_claude.py", delete=False,
                                       encoding="utf-8")
    fake.write("import sys\n"
               "sys.stdout.reconfigure(encoding='utf-8')\n"
               "sys.stdout.write(%r)\n" % jsonl_text)
    fake.close()
    p = _write("Hauptstadt?\n")
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = fake.name
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        return _sp.run(
            [sys.executable, str(_REPO / "scripts" / "cli_adapter.py"), "run",
             "--cli", "claude", "--model", "sonnet", "--prompt-file", p],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=60)
    finally:
        os.unlink(fake.name)
        os.unlink(p)


def test_e3_claude_parser_typt_jeden_top_level_type():
    """(a)/(d) Parser-Einheit gegen die ECHTE Fixture: `system`->activity/cli (kein
    Modelltext), `assistant`->model_text/model (raw_output), `result` mit
    is_error:true -> Fehlerereignis (local, api_error_status null), NIE Modelltext."""
    ap = adapter_puls
    norm = _fixture_text(_CLAUDE_FIX, "utf-8")
    zeilen = [z for z in norm.split("\n") if z.strip()]
    evs = [ca._claude_ereignis_aus_zeile(z) for z in zeilen]
    systems = [e for e in evs if e.status in ("hook_started", "hook_response", "init")]
    assert systems and all(e.kind == ap.KIND_ACTIVITY and e.source == ap.SOURCE_CLI
                           for e in systems)
    assert all(e.ist_modellantwort() is False for e in systems)
    assert all(e.ausgang() == ap.AUSGANG_ADAPTER_PULS for e in systems)
    ev_assistant = next(e for e in evs if e.kind == ap.KIND_MODEL_TEXT)
    assert ev_assistant.source == ap.SOURCE_MODEL
    assert ev_assistant.text == _claude_assistant_text(norm)
    assert ev_assistant.ausgang() == ap.AUSGANG_RAW_OUTPUT
    assert ev_assistant.session_id  # session_id aus echtem Feld, nicht geraten
    ev_result = evs[-1]
    assert ev_result.kind == ap.KIND_LOCAL_ERROR     # api_error_status null -> lokal
    assert ev_result.source == ap.SOURCE_LOCAL
    assert ev_result.ist_modellantwort() is False    # Urteil, NIE Modelltext
    assert ev_result.status == "success"             # subtype irrefuehrend...
    # ...aber is_error gewinnt: der Text ist der Fehlerbeleg (result-Endtext).
    assert ev_result.text == _claude_assistant_text(norm)


def test_e3_result_ohne_is_error_ist_urteil_keine_zweite_antwort():
    """(c-Kern) Ein `result` OHNE is_error ist Urteil, KEINE zweite Antwortquelle ->
    KIND_ACTIVITY, nie Modelltext (verhindert die Doppel-Antwort strukturell). Kein
    erfundener Anbieterfehler: ein WOHLGEFORMTER Erfolgs-Stream nach dem
    Fixture-Feldschnitt (assistant traegt die Antwort, result nur das Urteil)."""
    ap = adapter_puls
    ev = ca._claude_ereignis_aus_zeile(
        '{"type":"result","subtype":"success","is_error":false,'
        '"result":"Paris","session_id":"s1"}')
    assert ev.kind == ap.KIND_ACTIVITY and ev.source == ap.SOURCE_CLI
    assert ev.ist_modellantwort() is False
    assert ev.ausgang() == ap.AUSGANG_ADAPTER_PULS


def test_e3_claude_unbekannt_und_kaputt_ist_unknown():
    """(e) Fail-closed: unbekannter `type` und beschaedigtes JSONL -> KIND_UNKNOWN
    (nie geraten, nie eine halbe Modellantwort)."""
    ap = adapter_puls
    ev1 = ca._claude_ereignis_aus_zeile('{"type":"raucht_nicht"}')
    assert ev1.kind == ap.KIND_UNKNOWN and ev1.source == ap.SOURCE_UNKNOWN
    ev2 = ca._claude_ereignis_aus_zeile('{"type":"assistant","message":{"content')
    assert ev2.kind == ap.KIND_UNKNOWN
    assert ev2.ist_modellantwort() is False


def test_e3_claude_user_tool_result_ist_activity_nicht_unknown():
    """(SYS-ADAPTER-STREAMTYP-02) Das `type=="user"`-Tool-Result-Echo eines
    werkzeug-nutzenden Laufs -> KIND_ACTIVITY / SOURCE_CLI (wie `system`), NICHT
    KIND_UNKNOWN: KEINE Modellantwort, geht NICHT in raw_output (der tool_result-
    Inhalt darf nie als Antwort gelten). Robuste Feldzugriffe: message evtl. kein
    dict, content evtl. keine Liste -> trotzdem activity, nie unknown."""
    ap = adapter_puls
    ev = ca._claude_ereignis_aus_zeile(
        '{"type":"user","message":{"role":"user","content":[{"type":"tool_result",'
        '"content":"File does not exist.","is_error":true,'
        '"tool_use_id":"toolu_01CdCtYf8craBxBM8qGTa7Tc"}]},"session_id":"s1"}')
    assert ev.kind == ap.KIND_ACTIVITY and ev.source == ap.SOURCE_CLI
    assert ev.kind != ap.KIND_UNKNOWN
    assert ev.ist_modellantwort() is False
    assert ev.ausgang() == ap.AUSGANG_ADAPTER_PULS   # nie in raw_output
    assert "File does not exist" not in (ev.text or "")  # tool_result-Inhalt nicht als Antwort
    assert "toolu_01CdCtYf8craBxBM8qGTa7Tc" in (ev.text or "")  # nur Struktur-Beleg
    assert ev.session_id == "s1"
    # Robustheit: message kein dict / content keine Liste -> trotzdem activity.
    ev_kaputt = ca._claude_ereignis_aus_zeile('{"type":"user","message":"x"}')
    assert ev_kaputt.kind == ap.KIND_ACTIVITY and ev_kaputt.kind != ap.KIND_UNKNOWN


def test_e3_claude_werkzeug_stream_endet_ok_kein_run_error():
    """(SYS-ADAPTER-STREAMTYP-02) Ein ECHTER werkzeug-nutzender claude-Strom
    (system/assistant-thinking/assistant-tool_use/rate_limit/user-tool_result/
    assistant-text/result is_error:false) end-to-end -> run_status=ok, KEIN
    run_error. Vor dem Fix fiel das `user`-Ereignis in KIND_UNKNOWN und riss den
    gesunden Lauf fail-closed nach run_error. Das `user`-Event ergibt
    KIND_ACTIVITY/SOURCE_CLI, sein tool_result-Inhalt steht NICHT in raw_output."""
    ap = adapter_puls
    norm = _fixture_text(_CLAUDE_TOOL_FIX, "utf-8")
    zeilen = [z for z in norm.split("\n") if z.strip()]
    evs = [ca._claude_ereignis_aus_zeile(z) for z in zeilen]
    # Das user-Event ist activity, nie unknown:
    ev_user = next(e for e in evs if e.status == "tool_result")
    assert ev_user.kind == ap.KIND_ACTIVITY and ev_user.source == ap.SOURCE_CLI
    assert ev_user.ist_modellantwort() is False
    assert not any(e.kind == ap.KIND_UNKNOWN for e in evs)  # nichts faellt fail-closed
    # End-to-end: gesunder Lauf endet ok, tool_result-Inhalt nicht in raw_output.
    cp = _lauf_echt_claude_jsonl(norm)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert env["meta"]["run_status"] == "ok", env["meta"]
    assert env["meta"]["run_status"] != "run_error"
    assert env["meta"]["abbruch_grund"] is None, env["meta"]
    assert "File does not exist" not in env["raw_output"]  # tool_result nie als Antwort
    assert env["raw_output"] == "Keine README.md im Ordner vorhanden."


def test_e3_rate_limit_event_status_bewusst():
    """(--verbose-Riegel, status-bewusst) claude 2.1.193 emittiert bei
    `--print`+stream-json+`--verbose` ein Top-level `rate_limit_event` mit
    `rate_limit_info.status` `allowed | allowed_warning | rejected`
    (claude-agent-sdk-python `RateLimitInfo.status`; ECHTE Objektform aus der
    Live-Messung 2026-09-06). Zwei Faelle:
    * `status:allowed` (gesunder Lauf, `overageStatus:rejected` ist ein ANDERES,
      nicht hartes Feld) -> KIND_ACTIVITY / SOURCE_CLI, KEINE Modellantwort, und
      NICHT KIND_UNKNOWN (sonst wuerde der Fail-closed-Riegel den gesunden Lauf
      faelschlich zu run_error machen).
    * `status:rejected` (hartes Limit) -> KIND_PROVIDER_ERROR / SOURCE_PROVIDER,
      damit `_ist_fehler_ereignis` greift und der Lauf NICHT still als gesund
      durchgeht (P0 „keine stillen Limits"); kann eigenstaendig ohne
      `result is_error` kommen."""
    ap = adapter_puls
    # Fall allowed: ECHTE Objektform der Live-Messung (status:allowed neben
    # overageStatus:rejected — nur `status` ist der harte Riegel).
    ev_ok = ca._claude_ereignis_aus_zeile(
        '{"type":"rate_limit_event","rate_limit_info":{"status":"allowed",'
        '"resetsAt":1788652200,"rateLimitType":"five_hour",'
        '"overageStatus":"rejected","overageDisabledReason":"out_of_credits",'
        '"isUsingOverage":false},"uuid":"u1","session_id":"s1"}')
    assert ev_ok.kind == ap.KIND_ACTIVITY and ev_ok.source == ap.SOURCE_CLI
    assert ev_ok.kind != ap.KIND_UNKNOWN  # Fail-closed-Riegel greift NUR bei UNKNOWN
    assert ev_ok.ist_modellantwort() is False
    assert ca._ist_fehler_ereignis(ev_ok) is False  # gesunder Lauf: kein Fehler-Kill
    # Fall rejected: dieselbe Objektform, status:rejected -> hartes Fehlerereignis.
    ev_rej = ca._claude_ereignis_aus_zeile(
        '{"type":"rate_limit_event","rate_limit_info":{"status":"rejected",'
        '"resetsAt":1788652200,"rateLimitType":"five_hour"},'
        '"uuid":"u2","session_id":"s1"}')
    assert ev_rej.kind == ap.KIND_PROVIDER_ERROR and ev_rej.source == ap.SOURCE_PROVIDER
    assert ca._ist_fehler_ereignis(ev_rej) is True   # Fehler-Riegel greift
    assert ev_rej.ist_modellantwort() is False       # nie Modelltext
    assert ev_rej.status == "rejected"


def test_e3_antwort_begonnen_nur_bei_erstem_assistant_nicht_system():
    """(d) `antwort_begonnen` NUR beim ersten `assistant` — nicht bei `system`,
    nicht beim `result`; ein zweites assistant zaehlt nicht doppelt."""
    ap = adapter_puls
    puls = ap.Puls()
    puls.notiere_ereignis(ca._claude_ereignis_aus_zeile(
        '{"type":"system","subtype":"init"}'))
    assert puls.antwort_begonnen is False, "system darf sie nicht setzen"
    erstes = puls.notiere_ereignis(ca._claude_ereignis_aus_zeile(
        '{"type":"assistant","message":{"content":[{"type":"text","text":"A"}]}}'))
    zweites = puls.notiere_ereignis(ca._claude_ereignis_aus_zeile(
        '{"type":"assistant","message":{"content":[{"type":"text","text":"B"}]}}'))
    assert erstes is True and zweites is False
    assert puls.antwort_begonnen is True


def test_e3_normallauf_assistant_in_raw_output_keine_doppel_antwort():
    """(a)/(c) Voller ECHTER Belegfall-Stream ueber `_spawn`: raw_output = GENAU der
    assistant-Text, EINMAL. Da assistant- UND result-Text hier IDENTISCH sind ("Not
    logged in ..."), waere eine Doppel-Antwort sofort sichtbar (Text*2). is_error
    armiert den Sofort-Kill (Fake gemockt am Leben) und den Fail-closed-Merker."""
    norm = _fixture_text(_CLAUDE_FIX, "utf-8")
    erwartet = _claude_assistant_text(norm)
    assert erwartet and erwartet in norm       # der result-Text ist derselbe String
    # lebendiger Fake -> der In-Schleifen-Sofort-Kill feuert deterministisch (wie im
    # opencode-Fehlertest); der Merker reist zusaetzlich auf dem Puls fuer das Rennen.
    out, _err, _rc, puls, killed = _spawn_claude(norm, kill_mock=True, lebendig=True)
    assert out == erwartet, repr(out)          # EINMAL -> keine Doppel-Antwort
    assert out.count(erwartet) == 1
    assert puls.antwort_begonnen is True
    assert killed["called"], "is_error:true muss den Sofort-Kill treiben"
    assert getattr(puls, "lauf_strukturierter_fehler", False) is True


def test_e3_result_is_error_erzwingt_run_error_nie_ok_end_to_end():
    """(b) DER Test: ECHTER Belegfall-Stream (result subtype:"success" + is_error:true)
    end-to-end ueber den echten cli_adapter-Subprozess -> run_status=run_error,
    abbruch_grund=claude_result_is_error, Exit EX_RUN_ERROR, NIE `ok` — trotz
    vorhandenem raw_output. Der irrefuehrende subtype:"success" macht den Lauf NICHT
    gruen. Keine Doppel-Antwort: raw_output = assistant-Text, EINMAL."""
    norm = _fixture_text(_CLAUDE_FIX, "utf-8")
    erwartet = _claude_assistant_text(norm)
    cp = _lauf_echt_claude_jsonl(norm)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert set(env) == {"cli", "model", "raw_output", "meta"}, set(env)
    assert env["meta"]["run_status"] == "run_error", env["meta"]
    assert env["meta"]["run_status"] != "ok"
    assert env["meta"]["abbruch_grund"] == "claude_result_is_error", env["meta"]
    assert env["raw_output"] == erwartet          # Antwort sichtbar, aber NICHT ok
    assert env["raw_output"].count(erwartet) == 1  # keine Doppel-Antwort


def test_e3_gueltiger_assistant_dann_kaputt_endet_run_error_nie_ok():
    """(e) GUELTIGER `assistant` VOR einer kaputten Zeile: der Modelltext steht in
    raw_output, aber der Lauf endet fail-closed als run_error mit benanntem
    abbruch_grund (claude_unbekanntes_ereignis), NIE als `ok` mit Teil-Antwort."""
    jsonl = ('{"type":"assistant","message":{"content":[{"type":"text",'
             '"text":"Paris"}]},"session_id":"s1"}\n'
             '{"type":"raucht_nicht","part":{}}\n')
    out, _err, _rc, puls, _killed = _spawn_claude(jsonl)
    assert out == "Paris", repr(out)
    assert getattr(puls, "lauf_unauswertbar", False) is True
    cp = _lauf_echt_claude_jsonl(jsonl)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert env["meta"]["run_status"] == "run_error", env["meta"]
    assert env["meta"]["abbruch_grund"] == "claude_unbekanntes_ereignis", env["meta"]
    assert env["raw_output"] == "Paris"


def test_e3_sauberer_erfolgs_stream_ok_envelope_stabil_keine_doppel():
    """(c)/(f) WOHLGEFORMTER Erfolgs-Stream (assistant "Paris" + result is_error:false)
    end-to-end: run_status=ok, Envelope UNVERAENDERT {cli,model,raw_output,meta},
    raw_output = "Paris" EINMAL (das result dupliziert die Antwort NICHT),
    abbruch_grund null, Exit 0. Kein erfundener Fehler — die normale Erfolgs-Form."""
    jsonl = ('{"type":"system","subtype":"init","session_id":"s1"}\n'
             '{"type":"assistant","message":{"content":[{"type":"text",'
             '"text":"Paris"}]},"session_id":"s1"}\n'
             '{"type":"result","subtype":"success","is_error":false,'
             '"result":"Paris","session_id":"s1"}\n')
    cp = _lauf_echt_claude_jsonl(jsonl)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert set(env) == {"cli", "model", "raw_output", "meta"}, set(env)
    assert env["meta"]["run_status"] == "ok", env["meta"]
    assert env["raw_output"] == "Paris", repr(env["raw_output"])
    assert env["raw_output"].count("Paris") == 1   # result != zweite Antwort
    assert env["meta"]["antwort_begonnen"] is True
    assert env["meta"]["abbruch_grund"] is None


def test_e3_claude_stdout_ist_jsonl_zweig_nicht_unstrukturiert():
    """Reissleine: fuer cli=claude laeuft stdout durch den JSONL-Parser (nicht die
    E1-`unstrukturiert`-Naht) — sonst wuerde der Rohstrom als Modelltext gelten und
    die Doppel-Antwort-/is_error-Semantik faende gar nicht statt. Beleg: ein
    system-Ereignis setzt `antwort_begonnen` NICHT (unstrukturiert wuerde das auch
    nicht, aber der assistant-Text landet strukturiert und exakt in raw_output)."""
    jsonl = ('{"type":"system","subtype":"init"}\n'
             '{"type":"assistant","message":{"content":[{"type":"text",'
             '"text":"Nur dies"}]}}\n')
    out, _err, _rc, puls, _killed = _spawn_claude(jsonl)
    assert out == "Nur dies", repr(out)   # exakt der content-Text, kein Roh-JSON
    assert "system" not in out and "assistant" not in out
    assert puls.antwort_begonnen is True


# --------------------------------------------------------------------------- #
# SYS-HERKUNFT-01 E3 (Teil 2) — agy strukturiert angebunden
# (--output-format stream-json + JSONL-Parser ueber den E1-Herkunftsvertrag).
# Tests gegen die ECHTEN Mess-Fixturen unter tests/fixtures/ (utf-8). Der fruehere
# End-JSON-Weg (`_agy_json_auspacken`) ist ABGELOEST — kein Parallelbetrieb. Top-
# level Schluessel ist `event` (init | step_update | result), NICHT `type`.
# Doppel-Antwort-Falle: Text kommt als `agent_response`-`text_delta`-Strom UND in
# `result.response` -> raw_output NUR aus den Deltas, result.response nie erneut.
# --------------------------------------------------------------------------- #

_AGY_FIX = "cli_struct_20260901_agy_stream_stdout.jsonl"
_AGY_ERROR_FIX = "cli_struct_20260901_agy_error_stream_stdout.jsonl"


def _agy_model_text(jsonl_text):
    """Erwartete Modellantwort (die `agent_response`-`text_delta` in Reihenfolge)
    aus einem agy-stream-json-Text ziehen — so, wie der Parser raw_output baut."""
    stueck = []
    for zeile in jsonl_text.split("\n"):
        if not zeile.strip():
            continue
        o = json.loads(zeile)
        if o.get("event") != "step_update":
            continue
        su = o.get("step_update", {})
        if su.get("step_type") == "agent_response" and "text_delta" in su:
            stueck.append(su.get("text_delta") or "")
    return "".join(stueck)


def _spawn_agy(stdout_text, kill_mock=False, lebendig=False):
    """`_spawn` mit einem agy-stream-json-stdout ueber den ECHTEN Parser-Pfad
    (cli="agy"). Spiegelt `_spawn_claude`. Gibt (out, err, rc, puls, killed)."""
    proc = (_FakeProc if lebendig else _FakeProcEndlich)(
        stdout=_utf8_chunks(stdout_text))
    puls = adapter_puls.Puls()
    killed = {"called": False}
    orig_popen, orig_kill = ca.subprocess.Popen, ca._kill_tree
    ca.subprocess.Popen = lambda *a, **k: proc
    if kill_mock:
        ca._kill_tree = lambda p: (killed.__setitem__("called", True), p.wait())
    try:
        out, err, rc = ca._spawn(["fake-agy", "-p"], "P", timeout=0,
                                 puls=puls, cli="agy")
    finally:
        ca.subprocess.Popen, ca._kill_tree = orig_popen, orig_kill
    return out, err, rc, puls, killed


def _lauf_echt_agy_jsonl(jsonl_text, stderr_text=""):
    """Echten cli_adapter-Subprozess mit `--cli agy` fahren, dessen Fake-CLI
    (KS_FAKE_CLI-Naht) das gegebene stream-json byte-getreu auf stdout schreibt.
    Kein Popen-Mock -> echtes git/wurzeln/Envelope, echter agy-Parser-Pfad."""
    import subprocess as _sp
    fake = tempfile.NamedTemporaryFile("w", suffix="_fake_agy.py", delete=False,
                                       encoding="utf-8")
    fake.write("import sys\n"
               "sys.stdout.reconfigure(encoding='utf-8')\n"
               "sys.stdout.write(%r)\n"
               "sys.stderr.write(%r)\n" % (jsonl_text, stderr_text))
    fake.close()
    p = _write("Hauptstadt?\n")
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = fake.name
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        return _sp.run(
            [sys.executable, str(_REPO / "scripts" / "cli_adapter.py"), "run",
             "--cli", "agy", "--model", "agy/gemini-3.6-flash-low",
             "--prompt-file", p],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=60, stdin=_sp.DEVNULL, **verborgen_kwargs())
    finally:
        os.unlink(fake.name)
        os.unlink(p)


def test_e3_agy_parser_typt_jeden_event():
    """(a)/(d) Parser-Einheit gegen die ECHTE Fixture: `init`->activity/cli (kein
    Modelltext), `step_update`(user_input)->activity, `step_update`(agent_response
    mit text_delta)->model_text/model (raw_output), `result` SUCCESS -> Urteil
    (activity), NIE Modelltext (keine zweite Antwortquelle)."""
    ap = adapter_puls
    norm = _fixture_text(_AGY_FIX, "utf-8")
    zeilen = [z for z in norm.split("\n") if z.strip()]
    evs = [ca._agy_ereignis_aus_zeile(z) for z in zeilen]
    ev_init = evs[0]
    assert ev_init.kind == ap.KIND_ACTIVITY and ev_init.source == ap.SOURCE_CLI
    assert ev_init.ist_modellantwort() is False
    user = [e for e in evs if e.status == "DONE" and e.kind == ap.KIND_ACTIVITY]
    assert user and all(e.ist_modellantwort() is False for e in user)
    modell = [e for e in evs if e.kind == ap.KIND_MODEL_TEXT]
    assert modell and all(e.source == ap.SOURCE_MODEL for e in modell)
    assert "".join(e.text for e in modell) == _agy_model_text(norm)
    assert all(e.ausgang() == ap.AUSGANG_RAW_OUTPUT for e in modell)
    ev_result = evs[-1]
    assert ev_result.kind == ap.KIND_ACTIVITY and ev_result.source == ap.SOURCE_CLI
    assert ev_result.status == "SUCCESS"
    assert ev_result.ist_modellantwort() is False   # Urteil, NIE Modelltext


def test_e3_agy_result_success_ist_urteil_keine_zweite_antwort():
    """(c-Kern) Ein `result` mit status SUCCESS ist Urteil, KEINE zweite
    Antwortquelle -> KIND_ACTIVITY, nie Modelltext (verhindert die Doppel-Antwort
    strukturell; `result.response` wird NICHT ein zweites Mal angehaengt)."""
    ap = adapter_puls
    ev = ca._agy_ereignis_aus_zeile(
        '{"event":"result","result":{"conversation_id":"c1","status":"SUCCESS",'
        '"response":"Paris\\n"}}')
    assert ev.kind == ap.KIND_ACTIVITY and ev.source == ap.SOURCE_CLI
    assert ev.ist_modellantwort() is False
    assert ev.ausgang() == ap.AUSGANG_ADAPTER_PULS


def test_e3_agy_error_result_ist_local_error():
    """(b) Die ECHTE Fehler-Fixture: `result` status:"ERROR" -> Fehlerereignis
    (local, kein Provider-Status-Feld bei agy), NIE Modelltext. Der `error`-Text
    ist der Diagnosebeleg."""
    ap = adapter_puls
    norm = _fixture_text(_AGY_ERROR_FIX, "utf-8")
    zeilen = [z for z in norm.split("\n") if z.strip()]
    ev = ca._agy_ereignis_aus_zeile(zeilen[-1])
    assert ev.kind == ap.KIND_LOCAL_ERROR and ev.source == ap.SOURCE_LOCAL
    assert ev.ist_modellantwort() is False
    assert ev.status == "ERROR"
    assert "invalid model" in ev.text


# Woertlich aus #3812/_runtime/praxis_lauf/20261210T153327.631242Z/
# ausgabe.log:159, nur die Warnung mit Home-Pfad weggelassen.
# Dort ist KEIN stdout-result belegt: diese Fixture erfindet keines.
_AGY_KONTINGENT_STDERR = (
    'error: Individual quota reached. Please upgrade your subscription to increase '
    'your limits. Resets in 101h49m10s.\n'
    'AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): Individual quota '
    'reached. Please upgrade your subscription to increase your limits. Resets in '
    '101h49m10s.","status":"RESOURCE_EXHAUSTED","error_code":429,"code_kind":'
    '"http","retryable":true,"error_id":"63c2f71a-681b-4c8e-b6da-2c01a1f5c613-1"}\n'
)


def _agy_wechsel_befund(cp):
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-600:])
    assert env["meta"]["run_status"] == "run_error"
    assert env["meta"]["abbruch_grund"] == "agy_result_error"
    assert env["raw_output"] == ""
    return {**env["meta"], "cli": env["cli"], "adapter_exit": cp.returncode}


def test_4034_agy_kontingent_stderr_log_end_to_end():
    """Echter stderr-Weg statt unbelegter result-Huelle muss Wechsel liefern."""
    import gegencheck

    finding = _agy_wechsel_befund(_lauf_echt_agy_jsonl("", _AGY_KONTINGENT_STDERR))
    assert finding["strukturierter_fehler_art"] == "provider"
    assert finding["strukturierter_fehler_text"] == json.loads(
        _AGY_KONTINGENT_STDERR.split("AGY_ERROR: ")[1])["short_error"]
    assert gegencheck.ist_wechsel_fall(finding)[0] is True


@pytest.mark.parametrize("beleg", [
    {"status": "RESOURCE_EXHAUSTED"},
    {"status": "ERROR", "error_code": 429},
])
@pytest.mark.parametrize("zeilenende", ["\n", ""])
def test_4034_agy_stderr_status_ohne_limit_wort_wechselt(beleg, zeilenende):
    """Status/Code bleiben ohne Limit-Wort und LF erhalten, trotz stdout-ERROR.

    V1: Echter Prozess prueft die Parallelstroeme und die Envelope gemeinsam;
    ein direkter Parser-Aufruf faengt verlorene stderr-Verbuchung nicht.
    """
    import gegencheck

    stderr = "AGY_ERROR: " + json.dumps({**beleg, "short_error": "Request failed"})
    finding = _agy_wechsel_befund(_lauf_echt_agy_jsonl(
        _fixture_text(_AGY_ERROR_FIX, "utf-8"), stderr + zeilenende))
    assert finding["strukturierter_fehler_art"] == "provider"
    assert "Request failed" in finding["strukturierter_fehler_text"]
    assert ("RESOURCE_EXHAUSTED" in finding["strukturierter_fehler_text"]
            or "429" in finding["strukturierter_fehler_text"])
    assert gegencheck.ist_wechsel_fall(finding)[0] is True


@pytest.mark.parametrize("stderr", [
    'error: quota file missing\nAGY_ERROR: {"status":"ERROR",'
    '"short_error":"quota file missing"}\n',
    'AGY_ERROR: {broken RESOURCE_EXHAUSTED\n',
    'AGY_ERROR: ["RESOURCE_EXHAUSTED"]\n',
    'error: RESOURCE_EXHAUSTED\n',
])
def test_4034_agy_nicht_success_ohne_kontingent_bleibt_local(stderr):
    """Ohne gueltiges AGY_ERROR-Objekt mit Signal kein Anbieter-Wechsel.

    V1: Echter Prozess sichert ab, dass Freitext/kaputtes JSON im stderr-Zweig
    nicht den lokalen stdout-Fehler der echten ERROR-Fixture ueberstimmt.
    """
    import gegencheck

    finding = _agy_wechsel_befund(_lauf_echt_agy_jsonl(
        _fixture_text(_AGY_ERROR_FIX, "utf-8"), stderr))
    assert finding["strukturierter_fehler_art"] == "local"
    assert gegencheck.ist_wechsel_fall(finding)[0] is False


def test_e3_agy_unbekannt_und_kaputt_ist_unknown():
    """(d) Fail-closed: unbekannter `event` und beschaedigtes JSONL -> KIND_UNKNOWN
    (nie geraten, nie eine halbe Modellantwort)."""
    ap = adapter_puls
    ev1 = ca._agy_ereignis_aus_zeile('{"event":"raucht_nicht"}')
    assert ev1.kind == ap.KIND_UNKNOWN and ev1.source == ap.SOURCE_UNKNOWN
    ev2 = ca._agy_ereignis_aus_zeile('{"event":"step_update","step_update":{')
    assert ev2.kind == ap.KIND_UNKNOWN
    assert ev2.ist_modellantwort() is False


def test_e3_agy_antwort_begonnen_nur_bei_erstem_agent_response():
    """(c) `antwort_begonnen` NUR beim ersten `agent_response`-`text_delta` — nicht
    bei `init`, nicht bei `user_input`; ein zweites Delta zaehlt nicht doppelt."""
    ap = adapter_puls
    puls = ap.Puls()
    puls.notiere_ereignis(ca._agy_ereignis_aus_zeile(
        '{"event":"init","init":{"model":"m"}}'))
    assert puls.antwort_begonnen is False, "init darf sie nicht setzen"
    puls.notiere_ereignis(ca._agy_ereignis_aus_zeile(
        '{"event":"step_update","step_update":{"step_type":"user_input",'
        '"state":"DONE"}}'))
    assert puls.antwort_begonnen is False, "user_input darf sie nicht setzen"
    erstes = puls.notiere_ereignis(ca._agy_ereignis_aus_zeile(
        '{"event":"step_update","step_update":{"step_type":"agent_response",'
        '"text_delta":"Pa"}}'))
    zweites = puls.notiere_ereignis(ca._agy_ereignis_aus_zeile(
        '{"event":"step_update","step_update":{"step_type":"agent_response",'
        '"text_delta":"ris"}}'))
    assert erstes is True and zweites is False
    assert puls.antwort_begonnen is True


def test_e3_agy_normallauf_agent_response_in_raw_output_keine_doppel_antwort():
    """(a)/(c) Voller ECHTER Erfolgs-Stream ueber `_spawn`: raw_output = GENAU die
    zusammengesetzten `agent_response`-`text_delta`, EINMAL. `result.response`
    traegt denselben Text ("Paris\\n") — eine Doppel-Antwort waere sofort sichtbar
    (Text*2). Der Erfolgs-`result` ist Urteil, kein zweiter Modelltext."""
    norm = _fixture_text(_AGY_FIX, "utf-8")
    erwartet = _agy_model_text(norm)
    # result.response traegt denselben Text wie der text_delta-Strom -> eine
    # Doppel-Antwort waere sofort sichtbar. Beleg per JSON (das "\n" ist im JSONL
    # escaped, ein Roh-Substring-Check auf `norm` griffe daneben).
    result_zeile = [z for z in norm.split("\n") if z.strip()][-1]
    assert erwartet and json.loads(result_zeile)["result"]["response"] == erwartet
    out, _err, _rc, puls, _killed = _spawn_agy(norm)
    assert out == erwartet, repr(out)          # EINMAL -> keine Doppel-Antwort
    assert out.count(erwartet) == 1
    assert puls.antwort_begonnen is True
    assert getattr(puls, "lauf_strukturierter_fehler", False) is False
    assert getattr(puls, "lauf_unauswertbar", False) is False


def test_e3_agy_error_result_erzwingt_run_error_nie_ok_end_to_end():
    """(b) DER Test: ECHTE Fehler-Fixture (result status:"ERROR") end-to-end ueber
    den echten cli_adapter-Subprozess -> run_status=run_error,
    abbruch_grund=agy_result_error, Exit EX_RUN_ERROR, NIE `ok`. Keine Antwort:
    raw_output leer (kein `agent_response` im Fehler-Stream)."""
    norm = _fixture_text(_AGY_ERROR_FIX, "utf-8")
    cp = _lauf_echt_agy_jsonl(norm)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert set(env) == {"cli", "model", "raw_output", "meta"}, set(env)
    assert env["meta"]["run_status"] == "run_error", env["meta"]
    assert env["meta"]["run_status"] != "ok"
    assert env["meta"]["abbruch_grund"] == "agy_result_error", env["meta"]
    assert "agy" not in env["meta"], "kein End-JSON-meta.agy mehr (abgeloest)"
    assert env["raw_output"] == ""     # der Fehler ist keine Modellantwort


def test_e3_agy_gueltig_dann_kaputt_endet_run_error_nie_ok():
    """(d) GUELTIGER `agent_response` VOR einer kaputten Zeile: der Modelltext steht
    in raw_output, aber der Lauf endet fail-closed als run_error mit benanntem
    abbruch_grund (agy_unbekanntes_ereignis), NIE als `ok` mit Teil-Antwort."""
    jsonl = ('{"event":"step_update","step_update":{"step_type":"agent_response",'
             '"text_delta":"Paris","conversation_id":"c1"}}\n'
             '{"event":"raucht_nicht"}\n')
    out, _err, _rc, puls, _killed = _spawn_agy(jsonl)
    assert out == "Paris", repr(out)
    assert getattr(puls, "lauf_unauswertbar", False) is True
    cp = _lauf_echt_agy_jsonl(jsonl)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert env["meta"]["run_status"] == "run_error", env["meta"]
    assert env["meta"]["abbruch_grund"] == "agy_unbekanntes_ereignis", env["meta"]
    assert env["raw_output"] == "Paris"


def test_e3_agy_sauberer_erfolgs_stream_ok_envelope_stabil_keine_doppel():
    """(c)/(e)/(f) Die ECHTE Erfolgs-Fixture end-to-end: run_status=ok, Envelope
    UNVERAENDERT {cli,model,raw_output,meta} (KEIN meta.agy mehr — End-JSON-Weg
    abgeloest), raw_output = "Paris\\n" EINMAL (result.response dupliziert die
    Antwort NICHT), abbruch_grund null, antwort_begonnen True, Exit 0."""
    norm = _fixture_text(_AGY_FIX, "utf-8")
    erwartet = _agy_model_text(norm)
    cp = _lauf_echt_agy_jsonl(norm)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-600:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert set(env) == {"cli", "model", "raw_output", "meta"}, set(env)
    assert "agy" not in env["meta"], "kein End-JSON-meta.agy mehr (abgeloest)"
    assert env["meta"]["run_status"] == "ok", env["meta"]
    assert env["raw_output"] == erwartet, repr(env["raw_output"])
    assert env["raw_output"].count(erwartet) == 1   # result != zweite Antwort
    assert env["meta"]["antwort_begonnen"] is True
    assert env["meta"]["abbruch_grund"] is None


def test_e3_agy_stdout_ist_jsonl_zweig_nicht_unstrukturiert():
    """Reissleine: fuer cli=agy laeuft stdout durch den JSONL-Parser (nicht die
    E1-`unstrukturiert`-Naht) — sonst wuerde der Rohstrom als Modelltext gelten und
    die Doppel-Antwort-/result-Semantik faende gar nicht statt. Beleg: ein
    `init`-Ereignis setzt `antwort_begonnen` NICHT, der agent_response-Text landet
    strukturiert und exakt in raw_output (kein Roh-JSON)."""
    jsonl = ('{"event":"init","init":{"model":"m"}}\n'
             '{"event":"step_update","step_update":{"step_type":"agent_response",'
             '"text_delta":"Nur dies"}}\n')
    out, _err, _rc, puls, _killed = _spawn_agy(jsonl)
    assert out == "Nur dies", repr(out)   # exakt der text_delta, kein Roh-JSON
    assert "event" not in out and "step_update" not in out
    assert puls.antwort_begonnen is True


# --------------------------------------------------------------------------- #
# W-OC-TITEL-SOFORT-1 (E6): die OpenCode-Sub-Marke KS_OC_SITZUNG_ART=sub geht
# in `_spawn` ans opencode-Kind — UNABHAENGIG von der Mitschrift und OHNE den
# Collector zu starten (eigener Slot, bewusst NICHT in `_KIND_TELEMETRIE`;
# seit F6 leitet `cmd_run` die Mitschrift-Absicht aus `_trace_an()` ab).
# --------------------------------------------------------------------------- #

class _MarkeStrom:
    def read(self, n=-1):
        return b""            # sofort EOF -> Reader-Threads enden

    def close(self):
        pass


class _MarkeStdin:
    def write(self, b):
        return len(b)

    def flush(self):
        pass

    def close(self):
        pass


class _MarkeProc:
    pid = 4242
    returncode = 0

    def __init__(self, *a, **k):
        self.captured_env = k.get("env")
        self.stdin = _MarkeStdin()
        # #5111: Der Markentest braucht eine Antwort, keinen Leerlauf (Exit 1).
        # Native final stop is required for a successful, complete stream.
        self.stdout = io.BytesIO(b'{"type":"text","part":{"text":"OK"}}\n'
                                b'{"type":"step_finish","part":{"reason":"stop"}}\n')
        self.stderr = _MarkeStrom()

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0


def test_oc_sub_marke_am_opencode_kind_ohne_mitschrift(monkeypatch):
    """E6: `cmd_run` laesst den Mitschrift-Slot leer und startet keinen
    Collector, waehrend `_spawn(cli="opencode")` die Marke ans Kind gibt;
    `claude`/`agy` bekommen die Variable NICHT; mit Mitschrift AN kommen beide
    Slots an (neuer Slot kollidiert nicht mit `_KIND_TELEMETRIE`)."""
    captured = {}

    def _fake_popen(*args, **kwargs):
        captured["env"] = kwargs.get("env")
        return _MarkeProc(*args, **kwargs)

    collector_rufe = {"n": 0}

    def _zaehler():
        collector_rufe["n"] += 1

    monkeypatch.setenv("KS_SPUREN_AN", "false")
    monkeypatch.delenv("KS_OC_SITZUNG_ART", raising=False)
    monkeypatch.setattr(ca.subprocess, "Popen", _fake_popen)
    monkeypatch.setattr(ca, "_collector_sicherstellen", _zaehler)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-" + cli)
    # Der Wurzel-Aufloeser nutzt intern subprocess.run(git); nur das Kind-CLI
    # soll von der Popen-Attrappe erfasst werden.
    monkeypatch.setattr(ca.wurzeln, "_git_toplevel", lambda cwd: cwd)
    # #3236: Auch numerische Ticket-Ordner duerfen hier kein echtes Git ueber
    # die Kind-CLI-Attrappe starten; die Papier-Erkennung ist nicht Testziel.
    monkeypatch.setattr(ca.wurzeln, "_ticket_git", lambda *args: None)
    # W-ABBAU-3 E5: cmd_run schreibt keinen Sperrlisten-Abzug mehr, die
    # fruehere Attrappe darauf entfaellt.

    # ECHTER cmd_run-Einstieg: nur er fuellt den Slot und entscheidet ueber den
    # Collector. Der Popen-Fake beobachtet das tatsaechliche Kind-Env.
    alt_telemetrie = dict(ca._KIND_TELEMETRIE)
    ca._KIND_TELEMETRIE.clear()
    p = _write("Harmloser Prompt.\n")
    try:
        # #3236: Keine automatische Set-Erkennung mit weiteren Git-Aufrufen;
        # dieser Test prueft ausschliesslich Mitschrift und Kind-Umgebung.
        code, _ = _run_capture(_args(p, cli="opencode", set_id="3392"))
        assert code == ca.EX_OK, code
        assert ca._KIND_TELEMETRIE == {}, "Mitschrift AUS muss den Slot leer lassen"
        env = captured["env"]
        assert env is not None
        assert env.get("KS_OC_SITZUNG_ART") == "sub", \
            "opencode-Kind ohne Sub-Marke (E6 gebrochen)"
        assert collector_rufe["n"] == 0, \
            "cmd_run startete trotz Mitschrift AUS den Collector (falscher Slot)"

        # claude/agy: keine Variable (H2 — nur KS-OpenCode-Laeufe sind Sub).
        ca._spawn(["fake-claude", "-p"], "prompt", 5, cli="claude")
        assert "KS_OC_SITZUNG_ART" not in captured["env"]
        ca._spawn(["fake-agy"], "", 5, cli="agy")
        assert "KS_OC_SITZUNG_ART" not in captured["env"]

        # Mitschrift AN (simuliert gefuellter Mitschrift-Slot): BEIDE Keys kommen
        # an — der neue Slot ersetzt/entfernt die Telemetrie nicht.
        ca._KIND_TELEMETRIE.clear()
        ca._KIND_TELEMETRIE.update({"OPENCODE_OTLP_ENDPOINT": "http://127.0.0.1:9"})
        ca._spawn(["fake-opencode", "run"], "prompt", 5, cli="opencode")
        env = captured["env"]
        assert env.get("KS_OC_SITZUNG_ART") == "sub"
        assert env.get("OPENCODE_OTLP_ENDPOINT") == "http://127.0.0.1:9"
    finally:
        os.unlink(p)
        ca._KIND_TELEMETRIE.clear()
        ca._KIND_TELEMETRIE.update(alt_telemetrie)


# --------------------------------------------------------------------------- #
# E8 (W-LANGFUSE-DOPPEL-1): faellt Langfuse aus, bricht der Lauf NICHT ab und
# meldet den Ausfall laut — genau eine Zeile je Prozess. Der Dienst wird nicht
# gestoppt; die Health-Antwort wird ersetzt (Muster graph_telemetrie.py:56-63).
# --------------------------------------------------------------------------- #

class _AntwortAttrappe:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_langfuse_stopp_lauf_laeuft_weiter_genau_eine_zeile(monkeypatch):
    """Ausfall = Systemgrenze: die Pruefung wirft nicht, sie meldet einmal."""
    def _tot(*a, **k):
        raise ConnectionRefusedError("Dienst gestoppt")

    monkeypatch.setattr(ca, "_LANGFUSE_GEMELDET", False)
    monkeypatch.setattr(ca.urllib.request, "urlopen", _tot)
    puffer = io.StringIO()
    with contextlib.redirect_stderr(puffer):
        ca._langfuse_pruefen()      # Ausfall: eine laute Zeile
        ca._langfuse_pruefen()      # zweiter Aufruf: kein zweiter Laerm
    zeilen = [z for z in puffer.getvalue().splitlines()
              if z.startswith("[LANGFUSE]")]
    assert len(zeilen) == 1, puffer.getvalue()
    assert "nicht erreichbar" in zeilen[0]
    assert "ConnectionRefusedError" in zeilen[0]
    assert "laeuft weiter" in zeilen[0]


def test_langfuse_erreichbar_ist_still(monkeypatch):
    monkeypatch.setattr(ca, "_LANGFUSE_GEMELDET", False)
    monkeypatch.setattr(ca.urllib.request, "urlopen",
                        lambda *a, **k: _AntwortAttrappe(200))
    puffer = io.StringIO()
    with contextlib.redirect_stderr(puffer):
        ca._langfuse_pruefen()
    assert puffer.getvalue() == ""


# --------------------------------------------------------------------------- #
# F6 (W-LANGFUSE-DOPPEL-1): das Gate fuer Sicherstellen + Langfuse-Pruefung
# haengt an "Mitschrift an" (`_trace_an()`), nicht mehr am gefuellten
# Kind-Env. Seit E6 schickt die HUELLE bei JEDEM CLI ihre Spur — auch bei
# agy/pi, deren Kind-Env leer bleibt. Der fruehe Rueckweg (fehlende
# Prompt-Datei) liegt HINTER dem Gate: er genuegt fuer den Nachweis.
# --------------------------------------------------------------------------- #

def test_cmd_run_gate_haengt_an_der_mitschrift_nicht_am_kind_env(monkeypatch):
    rufe = {"collector": 0, "langfuse": 0}

    def _collector():
        rufe["collector"] += 1

    def _langfuse():
        rufe["langfuse"] += 1

    monkeypatch.setattr(ca, "_collector_sicherstellen", _collector)
    monkeypatch.setattr(ca, "_langfuse_pruefen", _langfuse)
    fehlt = str(Path(tempfile.gettempdir()) / "gibt-es-nicht-f6.md")

    # agy: `_kind_telemetrie` bleibt leer (kein claude-/opencode-Zweig) — der
    # alte Gate haette hier nichts geprueft, die Huelle sendet aber trotzdem.
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    with contextlib.redirect_stderr(io.StringIO()):
        code, _ = _run_capture(_args(fehlt, cli="agy"))
    assert code == ca.EX_RUN_ERROR
    assert rufe == {"collector": 1, "langfuse": 1}, \
        "Mitschrift an muss fuer JEDEN CLI sicherstellen und pruefen: %s" % rufe

    rufe.update(collector=0, langfuse=0)
    monkeypatch.setenv("KS_SPUREN_AN", "false")
    with contextlib.redirect_stderr(io.StringIO()):
        code, _ = _run_capture(_args(fehlt, cli="agy"))
    assert code == ca.EX_RUN_ERROR
    assert rufe == {"collector": 0, "langfuse": 0}, \
        "Mitschrift aus darf nichts anfassen: %s" % rufe


# --------------------------------------------------------------------------- #
# W-NUTZ-VERGLEICH-1: Werkzeug-Satz fuer den claude-Zweig (--tools/--allowedTools)
# --------------------------------------------------------------------------- #
def test_claude_argv_ohne_werkzeug_satz_byte_gleich():
    """Pin: ohne Angabe ist der argv exakt der neue GRUND-argv (auch mit None
    explizit). W-LADELAST-3 (sichtbar migriert): der Name „byte_gleich“ meint
    jetzt „gleich dem neuen Grund-argv MIT Dienst-Liste-Paar“, nicht mehr den
    alten argv ohne das Paar."""
    grund = ["fake-claude", "-p", "--model", "sonnet",
             "--output-format", "stream-json", "--verbose",
             "--strict-mcp-config", "--mcp-config",
             str(ca._REPO_ROOT / ".mcp.json")]
    assert ca._claude_argv("fake-claude", "sonnet") == grund
    assert ca._claude_argv("fake-claude", "sonnet", werkzeuge=None, freigaben=None) == grund
    assert ca._claude_argv("fake-claude", "sonnet", effort="high", control_root=PROBE_ORT) == \
        grund + ["--effort", "high", "--add-dir", PROBE_ORT]


def test_claude_argv_werkzeug_satz_gesetzt():
    argv = ca._claude_argv("fake-claude", "sonnet", werkzeuge=["Read", "Grep", "Bash"],
                           freigaben=["Bash(python a.py search *)", "Bash(python a.py read *)"],
                           control_root=PROBE_ORT)
    assert argv[argv.index("--tools") + 1] == "Read,Grep,Bash"
    i = argv.index("--allowedTools")
    assert argv[i + 1:i + 3] == ["Bash(python a.py search *)", "Bash(python a.py read *)"]
    # --add-dir folgt als naechster Schalter (beendet die Werte-Liste)
    assert argv[i + 3] == "--add-dir"
    assert "--verbose" in argv and "--permission-mode" not in argv
    # leere Werkzeug-Liste = --tools "" (claude: alle eingebauten aus)
    leer = ca._claude_argv("fake-claude", "sonnet", werkzeuge=[])
    assert leer[leer.index("--tools") + 1] == ""


def test_claude_argv_werkzeug_satz_fehlerfaelle():
    import pytest
    with pytest.raises(ValueError):
        ca._claude_argv("fake-claude", "sonnet", werkzeuge=["Read"], bau_modus=True)
    with pytest.raises(ValueError):
        ca._claude_argv("fake-claude", "sonnet", freigaben=["Bash(x)"], bau_modus=True)
    with pytest.raises(ValueError):
        ca._claude_argv("fake-claude", "sonnet", werkzeuge=["Read,Grep"])
    with pytest.raises(ValueError):
        ca._claude_argv("fake-claude", "sonnet", freigaben=[" "])


def test_werkzeug_liste_zerlegt():
    assert ca._werkzeug_liste("Read, Grep ,Glob") == ["Read", "Grep", "Glob"]
    assert ca._werkzeug_liste("") == []


def _werkzeug_lauf(cli, monkeypatch, tmp_path, **extra):
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    monkeypatch.chdir(tmp_path)
    gesehen = {}

    def fake_spawn(argv, prompt_text, timeout, **kw):
        gesehen["argv"] = argv
        return "", "", 0

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    monkeypatch.setattr(ca, "_resolve_bin", lambda c: "fake-bin")
    p = tmp_path / "prompt.txt"
    p.write_text("Harmloser Prompt.\n", encoding="utf-8")
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = ca.cmd_run(_args(str(p), cli=cli, **extra))
    return code, gesehen.get("argv"), err.getvalue()


def test_e9_quellenwahl_run_transport(monkeypatch, tmp_path):
    """#3236 E9.1: der echte Run-Weg muss die Option bis zum Spawn tragen."""
    _, argv, _ = _werkzeug_lauf(
        "claude", monkeypatch, tmp_path, model="sonnet", claude_setting_sources="user")
    assert argv is not None
    assert argv[argv.index("--setting-sources") + 1] == "user"
    code, argv, err = _werkzeug_lauf(
        "opencode", monkeypatch, tmp_path, claude_setting_sources="user")
    assert code == ca.EX_USAGE and argv is None
    assert "--claude-setting-sources" in err


def test_e9_review_stdin_bleibt_slash_und_stream_im_envelope(monkeypatch, tmp_path):
    """#3236 E9.3: ein Helfer-Startsatz wuerde den gemessenen Slash-Weg zerstoeren."""
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    monkeypatch.chdir(tmp_path)
    prompt = "/code-review medium --max-findings all " + "a" * 40 + ".." + "b" * 40 + "\n"
    pfad = tmp_path / "prompt.txt"
    pfad.write_text(prompt, encoding="utf-8")
    stream = ['{"type":"assistant","parent_tool_use_id":"forked-command-code-review"}']
    gesehen = []

    def spawn(argv, stdin, timeout, **kw):
        gesehen.append((argv, stdin))
        kw["puls"].code_review_stream.extend(stream)
        return "aeussere Antwort", "", 0

    monkeypatch.setattr(ca, "_spawn", spawn)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-bin")
    code, stdout = _run_capture(_args(
        str(pfad), cli="claude", model="claude-opus-5-6", lauf_rolle="pruefer-audit",
        claude_code_review=True, claude_setting_sources="user"))
    assert code == 0
    assert gesehen[0][1] == prompt
    assert "--forward-subagent-text" in gesehen[0][0]
    assert json.loads(stdout)["meta"]["code_review_stream"] == stream


def test_cmd_run_reicht_werkzeug_satz_an_claude_durch(monkeypatch, tmp_path):
    code, argv, _ = _werkzeug_lauf(
        "claude", monkeypatch, tmp_path, model="sonnet",
        claude_werkzeuge="Read,Grep,Glob", claude_freigabe=["Bash(python r.py search *)"])
    assert argv is not None, "Spawn nicht erreicht"
    assert argv[argv.index("--tools") + 1] == "Read,Grep,Glob"
    assert argv[argv.index("--allowedTools") + 1] == "Bash(python r.py search *)"


def test_cmd_run_claude_ohne_werkzeug_satz_unveraendert(monkeypatch, tmp_path):
    """W-LADELAST-3 (sichtbar migriert): „unveraendert“ heisst jetzt — kein
    Werkzeug-Satz-Zusatz im argv, aber MIT dem Dienst-Liste-Paar auf die echte
    .mcp.json des Baums (nicht mehr der alte argv ohne das Paar)."""
    code, argv, _ = _werkzeug_lauf("claude", monkeypatch, tmp_path, model="sonnet")
    assert argv == ["fake-bin", "-p", "--model", "claude-sonnet-5-6",
                    "--output-format", "stream-json", "--verbose",
                    "--strict-mcp-config", "--mcp-config",
                    str(ca._REPO_ROOT / ".mcp.json")]


def test_cmd_run_werkzeug_satz_fremd_cli_laut_abgewiesen(monkeypatch, tmp_path):
    for cli, extra in (("opencode", {"claude_werkzeuge": "Read"}),
                       ("agy", {"claude_freigabe": ["Bash(x)"]})):
        code, argv, err = _werkzeug_lauf(cli, monkeypatch, tmp_path, **extra)
        assert code == ca.EX_USAGE, (cli, code)
        assert argv is None, "Fremd-CLI hat trotz Werkzeug-Satz gesendet (%s)" % cli
        assert "nur fuer --cli claude" in err, err


def test_cmd_run_werkzeug_satz_mit_bau_modus_abgewiesen(monkeypatch, tmp_path):
    code, argv, err = _werkzeug_lauf("claude", monkeypatch, tmp_path, model="sonnet",
                                     claude_werkzeuge="Read", erlaube_datei_schreiben=True)
    assert code == ca.EX_USAGE and argv is None
    assert "schliessen sich aus" in err


# --------------------------------------------------------------------------- #
# W-LADELAST-3 — Claude-Lauf nur mit Projekt-Diensten (BAUPLAN_SYS-LADELAST-01,
# Fassung 2026-10-04): T1 (Paar in ALLEN kwargs-Varianten), T2 (fail-closed bei
# fehlender .mcp.json, ueber cmd_run) und T4 (Negativtest opencode/agy).
# T1 haengt an der ECHTEN .mcp.json des Baums; T2 verbiegt cli_adapter._REPO_ROOT
# auf eine Fixture-Wurzel — das wirkt nur, weil Wache UND argv-Bauer den Pfad
# zur LAUFZEIT aus _REPO_ROOT holen (Bau-Auflage Plan-Gegencheck 2026-10-04).
# --------------------------------------------------------------------------- #

def test_claude_argv_dienst_liste_paar_in_allen_varianten():
    """T1: argv enthaelt --strict-mcp-config genau einmal und --mcp-config genau
    einmal, gefolgt von einem absoluten, EXISTIERENDEN Pfad auf die echte
    .mcp.json des Baums — fuer ALLE kwargs-Varianten. Das Element nach dem Pfad
    ist ein Schalter (beginnt mit --) oder das argv endet dort (mehrwertiges
    --mcp-config darf die restlichen Schalter nicht verschlucken)."""
    echter_pfad = str(ca._REPO_ROOT / ".mcp.json")
    assert Path(echter_pfad).is_file(), (
        "T1 haengt an der echten .mcp.json des Baums: %s fehlt" % echter_pfad)
    varianten = [
        ("Default", {}),
        ("effort", {"effort": "high"}),
        ("bau_modus", {"bau_modus": True}),
        ("werkzeuge", {"werkzeuge": ["Read", "Grep"]}),
        ("werkzeuge leer", {"werkzeuge": []}),
        ("freigaben", {"freigaben": ["Bash(python a.py search *)"]}),
        ("werkzeuge+freigaben", {"werkzeuge": ["Read"],
                                 "freigaben": ["Bash(python a.py read *)"]}),
        ("control_root", {"control_root": PROBE_ORT}),
        ("effort+control_root", {"effort": "high", "control_root": PROBE_ORT}),
    ]
    for name, kwargs in varianten:
        argv = ca._claude_argv("fake-claude", "sonnet", **kwargs)
        assert argv.count("--strict-mcp-config") == 1, (name, argv)
        assert argv.count("--mcp-config") == 1, (name, argv)
        i = argv.index("--mcp-config")
        pfad = argv[i + 1]
        assert Path(pfad).is_absolute(), (name, pfad)
        assert Path(pfad).is_file(), (name, pfad)
        assert Path(pfad).name == ".mcp.json", (name, pfad)
        assert pfad == echter_pfad, (name, pfad)
        assert i + 2 == len(argv) or argv[i + 2].startswith("--"), (name, argv)


def test_cmd_run_claude_ohne_mcp_liste_bricht_laut_ab(monkeypatch, tmp_path):
    """T2: fehlt die .mcp.json am Steuerbaum, startet KEIN Claude-Lauf
    (fail-closed, Muster W-LADELAST-1): Exit EX_RUN_ERROR (1), NICHT EX_USAGE (2);
    Umschlag auf stdout mit meta.abbruch_grund (beginnt mit „mcp_liste:“, nennt
    „.mcp.json fehlt“) und meta.run_status „run_error“; _spawn wird NIE gerufen.
    Gegenprobe im selben Test: dieselbe Fixture-Wurzel MIT .mcp.json -> Spawn
    erreicht und --mcp-config zeigt auf DIESE Datei — Beweis, dass der Pfad zur
    LAUFZEIT aus _REPO_ROOT geholt wird (keine Import-Konstante, kein
    Parameter-Vorgabewert)."""
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    monkeypatch.chdir(tmp_path)
    gesehen = {"spawn": 0}

    def fake_spawn(argv, prompt_text, timeout, **kw):
        gesehen["spawn"] += 1
        gesehen["argv"] = argv
        return "", "", 0

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    monkeypatch.setattr(ca, "_resolve_bin", lambda c: "fake-bin")
    p = tmp_path / "prompt.txt"
    p.write_text("Harmloser Prompt.\n", encoding="utf-8")

    wurzel = tmp_path / "baum_ohne_mcp"
    wurzel.mkdir()
    monkeypatch.setattr(ca, "_REPO_ROOT", wurzel)
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()) as aus, \
            contextlib.redirect_stderr(err):
        code = ca.cmd_run(_args(str(p), cli="claude", model="sonnet"))
    assert code == ca.EX_RUN_ERROR, (code, err.getvalue())
    assert code != ca.EX_USAGE, "fehlende .mcp.json ist kein Usage-Fehler"
    assert gesehen["spawn"] == 0, "_spawn trotz fehlender .mcp.json gerufen"
    zeilen = [z for z in aus.getvalue().splitlines() if z.startswith("{")]
    assert zeilen, "kein Umschlag auf stdout: %r" % aus.getvalue()
    meta = json.loads(zeilen[-1])["meta"]
    assert meta["abbruch_grund"].startswith("mcp_liste:"), meta
    assert ".mcp.json fehlt" in meta["abbruch_grund"], meta
    assert meta["run_status"] == "run_error", meta
    assert meta["returncode"] is None, meta
    assert "mcp_liste:" in err.getvalue(), "keine Grund-Zeile auf stderr"

    # Gegenprobe: dieselbe Wurzel MIT .mcp.json -> Spawn erreicht, Pfad zeigt
    # auf die Fixture-Datei (Laufzeit-Aufloesung bewiesen).
    (wurzel / ".mcp.json").write_text('{"mcpServers": {}}', encoding="utf-8")
    err2 = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(err2):
        ca.cmd_run(_args(str(p), cli="claude", model="sonnet"))
    assert gesehen["spawn"] == 1, "Gegenprobe hat den Spawn nicht erreicht"
    j = gesehen["argv"].index("--mcp-config")
    assert gesehen["argv"][j + 1] == str(wurzel / ".mcp.json"), gesehen["argv"]
    assert "--strict-mcp-config" in gesehen["argv"], gesehen["argv"]


def test_fremd_cli_argvs_ohne_dienst_liste_paar():
    """T4 (Negativtest): opencode und agy bekommen das Paar NICHT — nur
    _claude_argv traegt die feste Dienst-Liste (am Alt-Code erwartbar gruen)."""
    for argv in (ca._opencode_argv("fake-opencode", "glm"),
                 ca._agy_argv("fake-agy", "agy/m", prompt_text="x")):
        assert "--strict-mcp-config" not in argv, argv
        assert "--mcp-config" not in argv, argv


def test_parser_kennt_werkzeug_schalter():

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            ca.main(["run", "--help"])
        except SystemExit:
            pass
    assert "--claude-werkzeuge" in buf.getvalue() and "--claude-freigabe" in buf.getvalue()


def test_claude_tool_progress_ist_aktivitaet_kein_unbekannt():
    """W-NUTZ-VERGLEICH-1 (gemessen 2.1.282): ein laufendes Werkzeug (Bash ~30 s)
    sendet `tool_progress`-Herzschlaege. Die Zeile ist Aktivitaet, kein
    unbekanntes Ereignis — sonst wird jeder Lauf mit langsamem Werkzeug
    run_error, obwohl er sauber endet (Beleg probe7.jsonl:19)."""
    zeile = ('{"type":"tool_progress","tool_use_id":"toolu_x-heartbeat-0",'
             '"tool_name":"Bash","parent_tool_use_id":"toolu_x",'
             '"elapsed_time_seconds":30,"heartbeat":true,"session_id":"s1","uuid":"u"}')
    ev = ca._claude_ereignis_aus_zeile(zeile)
    assert ev.kind == adapter_puls.KIND_ACTIVITY
    assert ev.source == adapter_puls.SOURCE_CLI
    assert ev.status == "tool_progress" and ev.session_id == "s1"
    # der fail-closed Fall-through fuer echte Fremdsorten bleibt
    assert ca._claude_ereignis_aus_zeile('{"type":"raucht_nicht"}').kind == \
        adapter_puls.KIND_UNKNOWN


_COMMAND_LIFECYCLE = {
    "type": "command_lifecycle",
    "command_uuid": "755ce2c3-5b78-4a2f-b2a2-fb243908036d",
    "state": "started", "wakeup_source": "loop_wakeup",
    "scheduled_for": 1796697480000,
    "uuid": "09211e67-0000-4000-8000-000000000000",
}


@pytest.mark.parametrize("state,erwartet", [
    ("started", "started"), ("", "command_lifecycle"),
    (None, "command_lifecycle"), (42, "command_lifecycle"),
])
def test_claude_command_lifecycle_ist_aktivitaet_kein_unbekannt(state, erwartet):
    """Befund 166-t3866/171-t3865: Status darf den Lauf nicht vergiften."""
    obj = dict(_COMMAND_LIFECYCLE, state=state, session_id="s1")
    ev = ca._claude_ereignis_aus_zeile(json.dumps(obj), adapter_puls.STREAM_STDERR)
    assert ev.kind == adapter_puls.KIND_ACTIVITY
    assert ev.source == adapter_puls.SOURCE_CLI
    assert ev.status == erwartet
    assert ev.session_id == "s1"
    assert ev.stream == adapter_puls.STREAM_STDERR
    assert ev.ist_modellantwort() is False


def _fix1_claude_lauf(monkeypatch, tmp_path, ereignis, bericht):
    """Echter cmd_run/Stream-Leser; nur die Fremd-CLI ist eine Attrappe."""
    strom = "\n".join(json.dumps(obj) for obj in [
        ereignis,
        {"type": "assistant", "message": {"content": [
            {"type": "text", "text": bericht}]}},
        {"type": "result", "subtype": "success", "is_error": False},
    ]) + "\n"
    proc = _FakeProcEndlich(stdout=_utf8_chunks(strom))
    proc.returncode = 0
    monkeypatch.setattr(ca.lastsicht, "starte", lambda *a, **kw: proc)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fixture-claude")
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Harmloser Testauftrag.", encoding="utf-8")
    code, out = _run_capture(_args(str(prompt), cli="claude", model="sonnet",
                                 workspace_root=str(tmp_path), control_root=str(_REPO)))
    return code, json.loads(out)


def test_claude_command_lifecycle_dann_bericht_endet_ok(monkeypatch, tmp_path):
    import build
    bericht = (build.BUILD_BEGIN + json.dumps({"files": [{"path": "ok.py"}],
                                              "bericht": "Fertig"}) + build.BUILD_END)
    code, env = _fix1_claude_lauf(monkeypatch, tmp_path, _COMMAND_LIFECYCLE, bericht)
    assert code == ca.EX_OK
    assert env["meta"]["run_status"] == "ok"
    assert env["meta"]["abbruch_grund"] is None
    assert env["raw_output"] == bericht
    files, err = build.extract_files(env["raw_output"])
    assert err == "" and files == [{"path": "ok.py"}]


def test_claude_struktureller_zusatz_vor_abschluss_bleibt_erfolg(monkeypatch, tmp_path):
    # E3: structure-only extra before a complete result is explicitly harmless.
    code, env = _fix1_claude_lauf(monkeypatch, tmp_path, {"type": "erfunden"}, "Fertig")
    assert code == ca.EX_OK
    assert env["meta"]["run_status"] == "ok"
    assert env["meta"]["abbruch_grund"] is None
    assert env["raw_output"] == "Fertig"


# --------------------------------------------------------------------------- #
# W-LADELAST-1 — Dienst-Sperre fuer opencode-Laeufe (BAUPLAN_SYS-LADELAST-01,
# Tests T1-T6). Heim und Projekt sind Wegwerf-Ordner; die echte globale
# opencode-Einstellung wird nie gelesen.
# --------------------------------------------------------------------------- #
_SPERR_ENV = "OPENCODE_CONFIG_CONTENT"
_ATTRAPPEN_GEHEIMNIS = "sk-attrappe-XYZ"  # pragma: allowlist secret

_GLOBAL_JSONC = (
    '{\n'
    '  // persoenliche Dienste\n'
    '  "mcp": {\n'
    '    "notion": {"type": "remote", "url": "https://x.invalid",\n'
    '               "headers": {"Authorization": "Bearer ' + _ATTRAPPEN_GEHEIMNIS + '"}},\n'
    '    "fal-ai": {"type": "local", "command": ["fal"],},\n'
    '    "context7": {"type": "remote", "url": "https://c.invalid"},\n'
    '  },\n'
    '}\n')
_PROJEKT_JSON = '{"mcp": {"context7": {"type": "remote", "url": "https://c.invalid"}}}\n'


def _ladelast_lauf(monkeypatch, tmp_path, cli="opencode", global_dateien=(),
                   projekt_dateien=(("opencode.json", _PROJEKT_JSON),),
                   eltern=None, mitschrift=False, **extra):
    """cmd_run mit Wegwerf-Heim + Wegwerf-Projekt (Git-Wurzel) fahren.

    Die `_spawn`-Attrappe nennt jedes Keyword ausdruecklich — ein unerwartetes
    Keyword bricht sichtbar mit TypeError. Sie haelt `extra_env` und das daraus
    gebaute Kind-Env (`clean_child_env`, wie der echte `_spawn`) fest.
    Rueckgabe: (exit, stdout, stderr, gesehen)."""
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    if mitschrift:
        monkeypatch.setenv("KS_SPUREN_AN", "1")
    heim = tmp_path / "heim" / ".config" / "opencode"
    heim.mkdir(parents=True)
    for name, inhalt in global_dateien:
        (heim / name).write_text(inhalt, encoding="utf-8")
    monkeypatch.setattr(ca, "_opencode_global_dir", lambda: heim, raising=False)
    projekt = tmp_path / "projekt"
    (projekt / ".git").mkdir(parents=True)
    rollen = projekt / ".opencode" / "agent"
    rollen.mkdir(parents=True)
    (rollen / "ks-maschine.md").write_text(
        "---\ndescription: Attrappe\nmode: all\n---\nSchild-Attrappe.\n",
        encoding="utf-8")
    for name, inhalt in projekt_dateien:
        if inhalt is None:
            (projekt / name).mkdir()   # vorhanden, aber nicht als Datei lesbar
        else:
            (projekt / name).write_text(inhalt, encoding="utf-8")
    if eltern is None:
        monkeypatch.delenv(_SPERR_ENV, raising=False)
    else:
        monkeypatch.setenv(_SPERR_ENV, eltern)
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    gesehen = {"gespawnt": False}

    def fake_spawn(argv, stdin_text, timeout, *, puls, puls_datei,
                   puls_intervall, cli=None, cwd=None, extra_env=None):
        gesehen["gespawnt"] = True
        gesehen["extra_env"] = extra_env
        gesehen["kind_env"] = clean_child_env(extra=extra_env)
        return "ok\n", "", 0

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    monkeypatch.setattr(ca, "_resolve_bin", lambda c: "fake-bin")
    p = tmp_path / "prompt.txt"
    p.write_text("Harmloser Prompt.\n", encoding="utf-8")
    modell = {"opencode": "opencode-go/glm-5.3-flash", "claude": "sonnet",
              "agy": "agy/gemini-3.6-flash-low"}[cli]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ca.cmd_run(_args(str(p), cli=cli, model=modell,
                                workspace_root=str(projekt), **extra))
    return code, out.getvalue(), err.getvalue(), gesehen


def _envelope(stdout_text):
    return json.loads(stdout_text[stdout_text.index("{"):])


@pytest.mark.parametrize("sperren", [False, True])
@pytest.mark.parametrize("mitschrift", [False, True])
def test_3381_otel_kind_config(monkeypatch, tmp_path, sperren, mitschrift):
    """Echter cmd_run bis Spawn: V2-Gate immer, V1-OTEL nicht injiziert; Eltern draussen."""
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, mitschrift=mitschrift,
        global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),) if sperren else (),
        projekt_dateien=(), eltern='{"share":"disabled"}')
    assert code == ca.EX_OK, (code, err)
    erwartet = {}
    if sperren:
        erwartet["policies"] = [{"action": "mcp.use", "resource": name, "effect": "deny"}
                                for name in ("context7", "fal-ai", "notion")]
    erwartet.update(_oc_v2_base())
    wert = gesehen["kind_env"][_SPERR_ENV]
    assert json.loads(wert) == erwartet
    assert wert == json.dumps(erwartet)  # small_model bleibt letzter Schluessel
    assert _envelope(out)["meta"]["dienst_sperre"]["eltern_wert"] == "ignoriert"
    assert "ignoriert" in err
    assert "share" not in out + err


@pytest.mark.parametrize("mitschrift", [False, True])
def test_3381_otel_bleibt_neben_treue_gate(monkeypatch, tmp_path, mitschrift):
    projekt = tmp_path / "projekt"
    projekt.mkdir()
    papiere = [projekt / "a.md", projekt / "b.md"]
    for papier in papiere:
        papier.write_text("Fachpapier\n", encoding="utf-8")
    # Fremdprogramm-Grenze: nur Versions-/Git-Aufrufe ersetzen, Treue-Tor echt.
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca.lastsicht, "run", lambda popen, argv, **kw:
        ca.subprocess.CompletedProcess(argv, 0, "1.19.6\n", "")
        if argv[-1] == "--version" else ca.subprocess.CompletedProcess(
            argv, 128, "", "fatal: not a git repository\n"))
    code, _, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, mitschrift=mitschrift,
        global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),),
        pruef_art="treue", papier_datei=[str(p) for p in papiere])
    assert code == ca.EX_OK, (code, err)
    overlay = json.loads(gesehen["kind_env"][_SPERR_ENV])
    assert overlay["plugins"] == _oc_v2_base()["plugins"]
    assert all(Path(p).is_dir() for p in overlay["plugins"] if p != "-ks-disziplin-reminder")
    assert ca.OPENCODE_OTEL_PLUGIN not in overlay["plugins"]
    assert "plugin" not in overlay
    assert overlay["policies"] == [
        {"action": "mcp.use", "resource": n, "effect": "deny"} for n in ("fal-ai", "notion")]
    assert "mcp" not in overlay
    assert overlay["permission"] == overlay["agent"]["ks-maschine"]["permission"]


# OpenCode 2 (#575): test_3381_otel_name_entspricht_projekt_config entfaellt, OTEL-Plugin laeuft unter OpenCode 2 nicht und ist aus opencode.json entfernt (E2).
def test_3381_otel_v1_ist_explizit_aus_v2_config_entfernt():
    # #575: installed 1.5.1 needs the V1 SDK. Do not silently re-enable it.
    # Compatibility/failed plugin check evidence: MEMO_SYS-OPENCODE2-01_Messung-E2-Plugins-2.4.4.md.
    config = json.loads((ca._REPO_ROOT / "opencode.json").read_text(encoding="utf-8"))
    assert 'plugin' not in config
    assert ca.OPENCODE_OTEL_PLUGIN not in config['plugins']


def test_3381_otel_kind_plugin_liste_wird_vereinigt(monkeypatch, tmp_path):
    # Vorbereitete Kind-Konfig an der Ableitungsnaht; cmd_run-Merge bleibt echt.
    ableiten = ca._opencode_dienst_sperre

    def mit_plugins(*args):
        env, bericht = ableiten(*args)
        overlay = json.loads(env[_SPERR_ENV])
        overlay["plugins"] = ["test-plugin", "test-plugin"]
        return {_SPERR_ENV: json.dumps(overlay)}, bericht

    monkeypatch.setattr(ca, "_opencode_dienst_sperre", mit_plugins)
    code, _, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, mitschrift=True,
        global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),))
    assert code == ca.EX_OK, (code, err)
    overlay = json.loads(gesehen["kind_env"][_SPERR_ENV])
    assert overlay["plugins"] == ["test-plugin", *_oc_v2_base()["plugins"]]
    assert "plugin" not in overlay
    assert overlay["policies"] == [
        {"action": "mcp.use", "resource": n, "effect": "deny"} for n in ("fal-ai", "notion")]


def test_ladelast_t1_fremde_dienste_aus_projekt_dienst_bleibt(monkeypatch, tmp_path):
    """T1: global notion/fal-ai/context7 + Projekt context7 -> das Kind bekommt
    native mcp.use-deny-Policies, KEIN context7-Eintrag (V1 enabled-only wird ausgelassen)."""
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),))
    assert code == ca.EX_OK, (code, err)
    assert gesehen["gespawnt"]
    wert = json.loads(gesehen["extra_env"][_SPERR_ENV])
    assert wert == {"policies": [
        {"action": "mcp.use", "resource": n, "effect": "deny"}
        for n in ("fal-ai", "notion")], **_oc_v2_base()}, wert
    assert "aus: fal-ai, notion · an: context7" in err, err
    sperre = _envelope(out)["meta"]["dienst_sperre"]
    assert sperre["aus"] == ["fal-ai", "notion"] and sperre["an"] == ["context7"]


def test_ladelast_t2_eltern_wert_wird_nicht_durchgereicht(monkeypatch, tmp_path):
    """T2 (Q2): ein Eltern-OPENCODE_CONFIG_CONTENT erreicht das Kind NICHT; das
    Kind traegt nur den Adapter-Sperrwert, die Tatsache wird laut gemeldet."""
    eltern = '{"share":"disabled"}'
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),),
        eltern=eltern)
    assert code == ca.EX_OK, (code, err)
    kind = gesehen["kind_env"][_SPERR_ENV]
    assert "share" not in kind
    assert {"action": "mcp.use", "resource": "notion", "effect": "deny"} in json.loads(kind)["policies"]
    assert "ignoriert" in err, err
    assert _envelope(out)["meta"]["dienst_sperre"]["eltern_wert"] == "ignoriert"
    for kanal in (out, err):
        assert "share" not in kanal and "disabled" not in kanal


def test_ladelast_t2_ohne_fremd_kein_sperrwert_im_kind(monkeypatch, tmp_path):
    """T2 (Zusatz): ohne globale Einstellung bleibt nur das feste Titel-Modell."""
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, eltern='{"share":"disabled"}')
    assert code == ca.EX_OK, (code, err)
    assert json.loads(gesehen["extra_env"][_SPERR_ENV]) == _oc_v2_base()
    assert json.loads(gesehen["kind_env"][_SPERR_ENV]) == _oc_v2_base()
    assert "nichts zu sperren: keine globale Einstellung" in err, err
    assert _envelope(out)["meta"]["dienst_sperre"]["eltern_wert"] == "ignoriert"


def test_ladelast_t3a_globale_datei_kaputt_bricht_vor_start(monkeypatch, tmp_path):
    """T3a: globale Datei unparsebar -> Exit 1, abbruch_grund gesetzt, kein Spawn."""
    kaputt = '{\n  "mcp": {\n    "notion": {"headers": ' + _ATTRAPPEN_GEHEIMNIS + '\n'
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(("opencode.jsonc", kaputt),))
    assert code == ca.EX_RUN_ERROR, (code, err)
    assert gesehen["gespawnt"] is False
    meta = _envelope(out)["meta"]
    assert meta["run_status"] == "run_error" and meta["returncode"] is None
    assert meta["abbruch_grund"].startswith(
        "dienst_sperre: globale opencode-Einstellung nicht lesbar (opencode.jsonc"), meta
    for kanal in (out, err):
        assert _ATTRAPPEN_GEHEIMNIS not in kanal


def test_ladelast_t3b_json5_fehlt_bricht_mit_install_zeile(monkeypatch, tmp_path):
    """T3b: json5-Import scheitert -> Exit 1 mit Install-Zeile, kein Spawn."""
    monkeypatch.setitem(sys.modules, "json5", None)   # import json5 -> ImportError
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),))
    assert code == ca.EX_RUN_ERROR, (code, err)
    assert gesehen["gespawnt"] is False
    grund = _envelope(out)["meta"]["abbruch_grund"]
    assert "json5" in grund and "python -m pip install json5" in grund, grund


def test_ladelast_t3c_projekt_datei_unlesbar_bricht(monkeypatch, tmp_path):
    """T3c: Projekt-opencode.json vorhanden, aber nicht lesbar -> Exit 1, kein Spawn."""
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),),
        projekt_dateien=(("opencode.json", None),))
    assert code == ca.EX_RUN_ERROR, (code, err)
    assert gesehen["gespawnt"] is False
    assert "Projekt-opencode-Einstellung nicht lesbar (opencode.json" in \
        _envelope(out)["meta"]["abbruch_grund"]


def test_ladelast_t3d_keine_globale_datei_laeuft_ohne_sperre(monkeypatch, tmp_path):
    """T3d: keine globale Datei -> Spawn ohne Sperre, laute Zeile `nichts zu sperren`."""
    code, out, err, gesehen = _ladelast_lauf(monkeypatch, tmp_path)
    assert code == ca.EX_OK, (code, err)
    assert gesehen["gespawnt"]
    assert json.loads(gesehen["extra_env"][_SPERR_ENV]) == _oc_v2_base()
    assert "[dienst_sperre] nichts zu sperren: keine globale Einstellung" in err, err


def test_ladelast_heim_posix_aus_benutzer_datenbank_nicht_eltern_home(
        monkeypatch, tmp_path):
    """Audit-NO-GO Fix-Runde 1: reicht `clean_child_env` POSIX-HOME dem Kind NICHT
    durch (seit W5 L7 tut es das; hier per Attrappe nachgestellt), nimmt das Kind das
    Heim aus der Benutzer-Datenbank. Die Sperre muss dort suchen, nicht im Eltern-HOME."""
    monkeypatch.setattr(ca, "clean_child_env", lambda base=None, **k: {})
    pw_heim = tmp_path / "pw_heim"
    monkeypatch.setattr(ca, "_kind_heim_variable", lambda: "HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "eltern_home_woanders"))
    monkeypatch.setattr(ca.os, "getuid", lambda: 4711, raising=False)
    gefragt = []

    def _getpwuid(uid):
        gefragt.append(uid)
        return types.SimpleNamespace(pw_dir=str(pw_heim))

    monkeypatch.setitem(sys.modules, "pwd", types.SimpleNamespace(getpwuid=_getpwuid))
    assert _ECHTES_GLOBAL_DIR() == pw_heim / ".config" / "opencode"
    assert gefragt == [4711]


def test_ladelast_heim_posix_ohne_benutzer_datenbank_bricht(monkeypatch):
    """POSIX-Zweig ohne lesbare Benutzer-Datenbank -> DienstSperreFehler, kein
    stiller Rueckfall auf das Eltern-HOME (HOME-Durchreichung per Attrappe aus)."""
    monkeypatch.setattr(ca, "clean_child_env", lambda base=None, **k: {})
    monkeypatch.setattr(ca, "_kind_heim_variable", lambda: "HOME")
    monkeypatch.setitem(sys.modules, "pwd", None)          # import pwd -> ImportError
    with pytest.raises(ca.DienstSperreFehler, match="nicht durchgereicht"):
        _ECHTES_GLOBAL_DIR()


def test_ladelast_heim_posix_leeres_pw_dir_bricht(monkeypatch):
    monkeypatch.setattr(ca, "clean_child_env", lambda base=None, **k: {})
    monkeypatch.setattr(ca, "_kind_heim_variable", lambda: "HOME")
    monkeypatch.setattr(ca.os, "getuid", lambda: 1, raising=False)
    monkeypatch.setitem(sys.modules, "pwd", types.SimpleNamespace(
        getpwuid=lambda uid: types.SimpleNamespace(pw_dir="")))
    with pytest.raises(ca.DienstSperreFehler, match="ohne Heim"):
        _ECHTES_GLOBAL_DIR()


def test_ladelast_heim_posix_mit_durchgereichtem_home_ueber_path_home(monkeypatch, tmp_path):
    """W5 L7: reicht `clean_child_env` HOME durch (POSIX), sehen Kind und Eltern dasselbe Heim."""
    monkeypatch.setattr(ca, "clean_child_env", lambda base=None, **k: dict(base or {}))
    monkeypatch.setattr(ca, "_kind_heim_variable", lambda: "HOME")
    monkeypatch.setattr(ca.Path, "home", classmethod(lambda cls: tmp_path / "home"))
    monkeypatch.setitem(sys.modules, "pwd", None)          # darf nicht gebraucht werden
    assert _ECHTES_GLOBAL_DIR() == tmp_path / "home" / ".config" / "opencode"


def test_ladelast_heim_windows_ueber_path_home(monkeypatch, tmp_path):
    """Windows: USERPROFILE reicht `clean_child_env` durch -> Kind und Eltern
    sehen dasselbe Heim -> `Path.home()`; die Benutzer-Datenbank wird nicht gefragt."""
    assert "USERPROFILE" in clean_child_env(base={"USERPROFILE": "x"})
    monkeypatch.setattr(ca, "_kind_heim_variable", lambda: "USERPROFILE")
    monkeypatch.setattr(ca.Path, "home", classmethod(lambda cls: tmp_path / "up"))
    monkeypatch.setitem(sys.modules, "pwd", None)          # darf nicht gebraucht werden
    assert _ECHTES_GLOBAL_DIR() == tmp_path / "up" / ".config" / "opencode"


def test_ladelast_kind_heim_variable_je_plattform(monkeypatch):
    monkeypatch.setattr(ca.os, "name", "nt")
    assert ca._kind_heim_variable() == "USERPROFILE"
    monkeypatch.setattr(ca.os, "name", "posix")
    assert ca._kind_heim_variable() == "HOME"


def test_ladelast_t3_fehlende_projekt_datei_ist_laut_kein_abbruch(monkeypatch, tmp_path):
    """Router-Entscheid: fehlt jede Projekt-Datei, ist die Projekt-Menge leer —
    laute Zeile mit Grund, kein Abbruch; alle globalen Dienste aus."""
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),),
        projekt_dateien=())
    assert code == ca.EX_OK, (code, err)
    assert [p["resource"] for p in json.loads(gesehen["extra_env"][_SPERR_ENV])["policies"]] == [
        "context7", "fal-ai", "notion"]
    assert "HINWEIS: keine Projekt-opencode-Einstellung" in err, err


def test_ladelast_t4_attrappen_geheimnis_erscheint_nirgends(monkeypatch, tmp_path):
    """T4: das Geheimnis aus `mcp.notion.headers` erscheint weder in stdout,
    stderr, Envelope noch im Kind-Env (Erfolgsfall; Fehlerfall: T3a)."""
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),))
    assert code == ca.EX_OK, (code, err)
    for kanal in (out, err, json.dumps(gesehen["extra_env"]),
                  json.dumps(gesehen["kind_env"])):
        assert _ATTRAPPEN_GEHEIMNIS not in kanal
        assert "x.invalid" not in kanal          # auch keine Dienst-Adresse


def test_ladelast_t5_jsonc_kommentar_und_schlusskomma(tmp_path):
    """T5: JSONC mit Kommentar + Schluss-Komma -> Namen korrekt (ueber json5);
    eine zweite globale Datei (`opencode.json`) wird vereinigt."""
    heim = tmp_path / "heim"
    heim.mkdir()
    (heim / "opencode.jsonc").write_text(_GLOBAL_JSONC, encoding="utf-8")
    (heim / "opencode.json").write_text('{"mcp": {"klingai": {}}}', encoding="utf-8")
    projekt = tmp_path / "projekt"
    (projekt / ".git").mkdir(parents=True)
    unter = projekt / "unter"
    unter.mkdir()
    (projekt / "opencode.json").write_text(_PROJEKT_JSON, encoding="utf-8")
    env, bericht = ca._opencode_dienst_sperre(unter, heim, False)
    assert bericht["aus"] == ["fal-ai", "klingai", "notion"], bericht
    assert bericht["an"] == ["context7"]
    assert json.loads(env[_SPERR_ENV]) == {"policies": [
        {"action": "mcp.use", "resource": n, "effect": "deny"}
        for n in ("fal-ai", "klingai", "notion")]}
    # No MCP command/header/environment values are copied into the child.


@pytest.mark.parametrize("cli", ["claude", "agy"])
def test_ladelast_t6_claude_und_agy_ohne_sperre(monkeypatch, tmp_path, cli):
    """T6: cli=claude/agy -> kein OPENCODE_CONFIG_CONTENT, keine Sperre im Envelope."""
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, cli=cli,
        global_dateien=(("opencode.jsonc", _GLOBAL_JSONC),))
    assert code == ca.EX_OK, (code, err)
    assert gesehen["gespawnt"]
    assert _SPERR_ENV not in (gesehen["extra_env"] or {})
    assert _SPERR_ENV not in gesehen["kind_env"]
    assert "[dienst_sperre]" not in err
    assert _envelope(out)["meta"]["dienst_sperre"] is None


# --------------------------------------------------------------------------- #
# W-LADELAST-5 ZR3 — mcporter-Huerde im Kind-Env (leere Konfig + eigener
# Daemon-Ordner, fuer JEDE CLI; Eltern-Wert wird nicht durchgereicht).
# --------------------------------------------------------------------------- #

def _mcp_huerde_env_capture(monkeypatch, cli=None):
    """`_spawn` mit Popen-Attrappe fahren und das Kind-Env einsammeln."""
    captured = {}

    def _fake_popen(*args, **kwargs):
        captured["env"] = kwargs.get("env")
        return _FakeProc(lebt=False)

    monkeypatch.setattr(ca.subprocess, "Popen", _fake_popen)
    ca._spawn(["fake-bin", "run"], "PROMPT", 0, cli=cli)
    return captured["env"]


@pytest.mark.parametrize("cli", ["opencode", "claude", "agy"])
def test_zr3_kind_env_traegt_mcporter_huerde(monkeypatch, cli):
    monkeypatch.delenv("MCPORTER_CONFIG", raising=False)
    env = _mcp_huerde_env_capture(monkeypatch, cli=cli)
    cfg = Path(env[ca.MCPORTER_CONFIG_VAR])
    assert cfg.is_file(), cfg
    assert json.loads(cfg.read_text(encoding="utf-8")) == {
        "imports": [], "mcpServers": {}}
    daemon = Path(env[ca.MCPORTER_DAEMON_DIR_VAR])
    assert daemon.is_dir(), daemon
    assert list(daemon.iterdir()) == []


def test_zr3_eltern_wert_wird_nicht_durchgereicht(monkeypatch):
    monkeypatch.setenv("MCPORTER_CONFIG", "C:/fremd/mcporter.json")
    env = _mcp_huerde_env_capture(monkeypatch, cli="opencode")
    assert env[ca.MCPORTER_CONFIG_VAR] != "C:/fremd/mcporter.json"
    assert Path(env[ca.MCPORTER_CONFIG_VAR]).resolve() == \
        ca.MCPORTER_LEER_JSON.resolve()


def test_zr3_fehlende_leere_konfig_bricht_laut_ab(monkeypatch, tmp_path):
    monkeypatch.setattr(ca, "MCPORTER_LEER_JSON", tmp_path / "gibts-nicht.json")
    gerufen = {"popen": False}

    def _fake_popen(*args, **kwargs):
        gerufen["popen"] = True
        return _FakeProc(lebt=False)

    monkeypatch.setattr(ca.subprocess, "Popen", _fake_popen)
    with pytest.raises(ca.MCPorterHuerdeFehler):
        ca._spawn(["fake-bin", "run"], "PROMPT", 0, cli="opencode")
    assert gerufen["popen"] is False


# --------------------------------------------------------------------------- #
# W-LADELAST-5 ZR4 — Projekt-`enabled: false` zaehlt als aus (Projekt-
# Einstellung); `an` nennt nur eingeschaltete Projekt-Dienste.
# --------------------------------------------------------------------------- #

def test_zr4_projekt_enabled_false_zaehlt_als_aus(monkeypatch, tmp_path):
    global_jsonc = (
        '{"mcp": {"notion": {}, "fal-ai": {}, "magnific": {}, '
        '"klingai": {}, "context7": {}}}')
    projekt = (
        '{"mcp": {"notion": {"enabled": false}, "fal-ai": {"enabled": false}, '
        '"magnific": {"enabled": false}, "klingai": {"enabled": false}, '
        '"context7": {"enabled": true}}}')
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(("opencode.jsonc", global_jsonc),),
        projekt_dateien=(("opencode.json", projekt),))
    assert code == ca.EX_OK, (code, err)
    assert "aus: fal-ai, klingai, magnific, notion · an: context7" in err, err
    sperre = _envelope(out)["meta"]["dienst_sperre"]
    assert sperre["aus"] == ["fal-ai", "klingai", "magnific", "notion"]
    assert sperre["an"] == ["context7"]
    # No foreign MCP overlay; mandatory V2 gate and title model remain.
    assert json.loads(gesehen["extra_env"][_SPERR_ENV]) == _oc_v2_base()


def test_zr4_ohne_globale_datei_projekt_schalter_bleiben_sichtbar(monkeypatch, tmp_path):
    projekt = ('{"mcp": {"context7": {"enabled": true}, '
               '"notion": {"enabled": false}, "fal-ai": {"enabled": false}}}')
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(),
        projekt_dateien=(("opencode.json", projekt),))
    assert code == ca.EX_OK, (code, err)
    assert gesehen["gespawnt"]
    assert json.loads(gesehen["extra_env"][_SPERR_ENV]) == _oc_v2_base()
    assert json.loads(gesehen["kind_env"][_SPERR_ENV]) == _oc_v2_base()
    sperre = _envelope(out)["meta"]["dienst_sperre"]
    assert sperre["aus"] == ["fal-ai", "notion"]
    assert sperre["an"] == ["context7"]
    assert "aus: fal-ai, notion · an: context7" in err, err


def test_zr4_ohne_globale_datei_unlesbares_projekt_bricht_ab(monkeypatch, tmp_path):
    code, out, err, gesehen = _ladelast_lauf(
        monkeypatch, tmp_path, global_dateien=(),
        projekt_dateien=(("opencode.json", None),))
    assert code == ca.EX_RUN_ERROR, (code, err)
    assert gesehen["gespawnt"] is False
    assert "Projekt-opencode-Einstellung nicht lesbar (opencode.json" in \
        _envelope(out)["meta"]["abbruch_grund"]


def test_zr4_mcp_schalter_liest_enabled(tmp_path):
    import json5
    pfad = tmp_path / "opencode.json"
    pfad.write_text(
        '{"mcp": {"a": {"enabled": false}, "b": {}, "c": {"enabled": true}}}',
        encoding="utf-8")
    assert ca._mcp_schalter(pfad, json5, "Probe") == {
        "a": False, "b": True, "c": True}


# --------------------------------------------------------------------------- #
# SYS-KONTINGENT-ROBUST-01 W-KONT-ADAPTER-1 — S1 (die verworfene Zeile sichtbar
# machen) und S2-L Weg (ii) (ueberlange claude-`user`-Zeile eng dulden).
# Beide ueber den ECHTEN cmd_run-/`_spawn`-Weg (KS_FAKE_CLI-Naht).
# --------------------------------------------------------------------------- #

def _lauf_echt_claude_jsonl_rc(jsonl_text, rc=0):
    """Wie `_lauf_echt_claude_jsonl`, aber der Fake beendet sich mit `rc` — fuer
    die S2-L-Bedingung (3) „Rueckgabewert 0". Kein Popen-Mock -> echter
    cmd_run-/`_spawn`-Weg."""
    import subprocess as _sp
    fake = tempfile.NamedTemporaryFile("w", suffix="_fake_claude_rc.py",
                                       delete=False, encoding="utf-8")
    fake.write("import sys\n"
               "sys.stdout.reconfigure(encoding='utf-8')\n"
               "sys.stdout.write(%r)\n"
               "sys.exit(%d)\n" % (jsonl_text, rc))
    fake.close()
    p = _write("Hauptstadt?\n")
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = fake.name
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        return _sp.run(
            [sys.executable, str(_REPO / "scripts" / "cli_adapter.py"), "run",
             "--cli", "claude", "--model", "sonnet", "--prompt-file", p],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=60)
    finally:
        os.unlink(fake.name)
        os.unlink(p)


def _beleg_anfang(beleg):
    return beleg.split("anfang=", 1)[1]


_CLAUDE_ASSISTANT_PARIS = (
    '{"type":"assistant","message":{"content":[{"type":"text","text":"Paris"}]},'
    '"session_id":"s1"}\n')
_CLAUDE_RESULT_OK = (
    '{"type":"result","subtype":"success","is_error":false,"result":"Paris",'
    '"session_id":"s1"}\n')


def _claude_ueberlange_user_zeile(extra=140000):
    """Eine gueltige claude-`user`-Zeile, die JSONL_RESTPUFFER_MAX sicher reisst
    (gemessener P3-Fall: das Edit-Ergebnis traegt den ganzen Datei-Inhalt). Ihr
    erstes Schluessel-Wert-Paar ist `"type":"user"`."""
    return ('{"type":"user","message":{"role":"user","content":[{"type":'
            '"tool_result","content":"%s"}]},"session_id":"s1"}\n'
            % ("A" * extra))


def test_wkont_s1_json_unlesbar_beleg():
    """S1 Fall-Art `json_unlesbar`: nicht lesbare Zeile -> run_error mit
    gefuelltem Beleg (Fall-Art, Byte-Laenge, gekuerzter Anfang <= 200 Zeichen)."""
    roh = "nicht mal json"
    cp = _lauf_echt_claude_jsonl(roh + "\n")
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    beleg = meta["abbruch_beleg"]
    assert "art=json_unlesbar" in beleg, beleg
    assert "bytes=%d" % len(roh.encode("utf-8")) in beleg, beleg
    assert _beleg_anfang(beleg).startswith(roh)
    assert len(_beleg_anfang(beleg)) <= ca.UNAUSWERTBAR_ANFANG_MAX


def test_wkont_s1_kein_objekt_beleg():
    """S1 Fall-Art `kein_objekt`: gueltiges JSON, aber kein Objekt."""
    cp = _lauf_echt_claude_jsonl("[1,2,3]\n")
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=kein_objekt" in meta["abbruch_beleg"]


def test_wkont_s1_type_unbekannt_beleg():
    """S1 Fall-Art `type_unbekannt`: Objekt mit unbekanntem `type`."""
    cp = _lauf_echt_claude_jsonl('{"type":"raucht_nicht","x":1}\n')
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert "art=type_unbekannt" in meta["abbruch_beleg"]
    assert "type=raucht_nicht" in meta["abbruch_beleg"]


def test_wkont_s1_zeile_zu_lang_beleg():
    """S1 Fall-Art `zeile_zu_lang`: ueberlange, NICHT als `user` erkennbare Zeile
    (assistant) -> run_error, Beleg mit Fall-Art, `type` und Byte-Laenge."""
    big = ('{"type":"assistant","message":{"content":[{"type":"text","text":"%s"}]},'
           '"session_id":"s1"}\n' % ("B" * 140000))
    assert len(big.encode("utf-8")) > ca.JSONL_RESTPUFFER_MAX
    cp = _lauf_echt_claude_jsonl(big)
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-300:])
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    beleg = meta["abbruch_beleg"]
    assert "art=zeile_zu_lang" in beleg, beleg
    assert "type=assistant" in beleg, beleg
    assert len(_beleg_anfang(beleg)) <= ca.UNAUSWERTBAR_ANFANG_MAX


def test_wkont_s1_rest_am_stromende_beleg():
    """S1 Fall-Art `rest_am_stromende`: unvollstaendiger Rest ohne Zeilenende am
    Strom-Ende -> run_error mit eigener Fall-Art."""
    cp = _lauf_echt_claude_jsonl('{"type":"assistant"')
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-300:])
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=rest_am_stromende" in meta["abbruch_beleg"]


def test_wkont_s1_nur_das_erste_ereignis_wird_belegt():
    """S1: der Beleg nennt das ERSTE unauswertbare Ereignis; ein zweites wird
    nicht ueberschrieben."""
    cp = _lauf_echt_claude_jsonl(
        '{"type":"erste_unbekannt"}\n{"type":"zweite_unbekannt"}\n')
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert "erste_unbekannt" in meta["abbruch_beleg"]
    assert "zweite_unbekannt" not in meta["abbruch_beleg"]


def test_wkont_s1_geheimnis_im_zeilen_anfang_blockt():
    """S1: ein Geheimnis im gezeigten Zeilen-Anfang laeuft durch denselben
    frueheren Ausgabe-Riegel: E1b-B, kein Exit 3 mehr."""
    fake_key = "AKIA" + "IOSFODNN7" + "EXAMPLE"
    cp = _lauf_echt_claude_jsonl(
        '{"type":"raucht_nicht","token":"%s"}\n' % fake_key)
    assert cp.returncode != ca.EX_SECRET, (cp.returncode, cp.stderr[-400:])


def test_wkont_s1_opencode_beleg_gefuellt_rest_unveraendert():
    """S1 opencode: run_status/abbruch_grund/Exit wie heute, nur der Beleg ist
    gefuellt."""
    cp = _lauf_echt_opencode_jsonl("nicht json\n")
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "opencode_unbekanntes_ereignis"
    assert "art=json_unlesbar" in meta["abbruch_beleg"]


def test_wkont_s1_agy_beleg_gefuellt_rest_unveraendert():
    """S1 agy: run_status/abbruch_grund/Exit wie heute, nur der Beleg ist gefuellt."""
    cp = _lauf_echt_agy_jsonl("nicht json\n")
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "agy_unbekanntes_ereignis"
    assert "art=json_unlesbar" in meta["abbruch_beleg"]


def test_wkont_s2l_ueberlange_user_zeile_wird_geduldet():
    """KA-2: claude mit ueberlanger `user`-Zeile (Anfang streng `type:user`),
    sauberem `result` und Rueckgabewert 0 -> ok, Exit 0; `raw_output` gleich dem
    Lauf ohne die Zeile; kein zweites unbekanntes Ereignis durch den Schwanz."""
    ohne = _CLAUDE_ASSISTANT_PARIS + _CLAUDE_RESULT_OK
    mit = (_CLAUDE_ASSISTANT_PARIS + _claude_ueberlange_user_zeile()
           + _CLAUDE_RESULT_OK)
    ref = _lauf_echt_claude_jsonl(ohne)
    cp = _lauf_echt_claude_jsonl(mit)
    assert ref.returncode == ca.EX_OK
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert env["meta"]["run_status"] == "ok", env["meta"]
    assert env["meta"]["abbruch_grund"] is None
    assert env["meta"]["abbruch_beleg"] == ""
    assert env["raw_output"] == json.loads(
        ref.stdout.strip().splitlines()[-1])["raw_output"] == "Paris"
    # Nie still: genau die eine sichtbare stderr-Zeile der Duldung.
    assert "[adapter]" in cp.stderr and "geduldet" in cp.stderr, cp.stderr


def test_wkont_s2l_gegenprobe_ohne_result():
    """KA-3: ohne `result` -> trotz geduldeter Zeile run_error."""
    cp = _lauf_echt_claude_jsonl(
        _CLAUDE_ASSISTANT_PARIS + _claude_ueberlange_user_zeile())
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"]
    assert "type=user" in meta["abbruch_beleg"]


def test_wkont_s2l_gegenprobe_result_nur_vor_der_zeile():
    """KA-3: ein `result` VOR der ueberlangen Zeile zaehlt nicht -> run_error."""
    cp = _lauf_echt_claude_jsonl(
        _CLAUDE_RESULT_OK + _CLAUDE_ASSISTANT_PARIS
        + _claude_ueberlange_user_zeile())
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"


def test_wkont_s2l_gegenprobe_result_is_error():
    """KA-3 (festgeschrieben): ein `result` mit `is_error:true` nach der Zeile ist
    ein GETYPTER Fehler — nach der Vorrang-Kette gewinnt `claude_result_is_error`
    gegen `unauswertbar` -> run_error mit diesem Grund."""
    fehler_result = ('{"type":"result","subtype":"error","is_error":true,'
                     '"result":"kaputt","session_id":"s1"}\n')
    cp = _lauf_echt_claude_jsonl(
        _CLAUDE_ASSISTANT_PARIS + _claude_ueberlange_user_zeile()
        + fehler_result)
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_result_is_error", meta


def test_wkont_s2l_gegenprobe_rueckgabewert_ungleich_null():
    """KA-3: geduldete Zeile + sauberes `result`, aber Rueckgabewert != 0 ->
    run_error (Bedingung 3)."""
    cp = _lauf_echt_claude_jsonl_rc(
        _CLAUDE_ASSISTANT_PARIS + _claude_ueberlange_user_zeile()
        + _CLAUDE_RESULT_OK, rc=1)
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"]


# ersetzt test_wkont_s2l_gegenprobe_ueberlange_assistant_zeile (#1036, E2 duldet die ueberlange assistant-Zeile)
def test_wkont_s2l_ueberlange_assistant_zeile_wird_geduldet():
    """SYS-GRAPH-PFLEGE-02 E2 (Bauplan 35): eine ueberlange `assistant`-Zeile
    wird wie die `user`-Zeile eng geduldet — mit sauberem `result` und
    Rueckgabewert 0 endet der Lauf ok und laut. (Vor der Etappe E2 war genau
    dieser Fall die Gegenprobe `zeile_zu_lang`; die Duldung gilt jetzt fuer
    beide Typen mit denselben Bedingungen.)"""
    gross_text = "C" * 140000
    big = ('{"type":"assistant","message":{"content":[{"type":"text","text":"%s"}]},'
           '"session_id":"s1"}\n' % gross_text)
    cp = _lauf_echt_claude_jsonl(
        _CLAUDE_ASSISTANT_PARIS + big + _CLAUDE_RESULT_OK)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert env["meta"]["run_status"] == "ok", env["meta"]
    assert env["meta"]["abbruch_grund"] is None
    # Der Text des sauberen `result` ist die massgebliche Antwort (Befund 1):
    # die verworfene assistant-Zeile traegt "C"*140000, ausgegeben wird "Paris".
    assert env["raw_output"] == "Paris", env["raw_output"][:120]
    # Nie still: genau die eine sichtbare stderr-Zeile der Duldung, die jetzt
    # beide Typen nennt.
    assert "[adapter]" in cp.stderr and "geduldet" in cp.stderr, cp.stderr
    assert "user/assistant" in cp.stderr, cp.stderr[-300:]


def test_wkont_s2l_gegenprobe_user_nicht_an_erster_stelle():
    """KA-3: steht `"type":"user"` NICHT an erster Stelle, greift die Duldung
    nicht -> run_error, Fall-Art `zeile_zu_lang`."""
    zeile = ('{"message":{"role":"user"},"type":"user","x":"%s"}\n'
             % ("D" * 140000))
    cp = _lauf_echt_claude_jsonl(
        _CLAUDE_ASSISTANT_PARIS + zeile + _CLAUDE_RESULT_OK)
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"]


def test_wkont_s2l_gegenprobe_ueberlange_user_zeile_bei_opencode():
    """KA-3: dieselbe ueberlange `user`-Zeile bleibt bei opencode unveraendert
    `opencode_unbekanntes_ereignis` (Duldung nur fuer claude)."""
    cp = _lauf_echt_opencode_jsonl(_claude_ueberlange_user_zeile())
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["abbruch_grund"] == "opencode_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"]


def test_wkont_s2l_kaputte_kurze_zeile_neben_geduldeter_ueberlanger():
    """KA-3: eine nicht lesbare KURZE Zeile neben der duldbaren ueberlangen bleibt
    ein Fehler; der Beleg nennt das erste unauswertbare Ereignis (die kurze Zeile)."""
    cp = _lauf_echt_claude_jsonl(
        _CLAUDE_ASSISTANT_PARIS + "kaputt\n"
        + _claude_ueberlange_user_zeile() + _CLAUDE_RESULT_OK)
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=json_unlesbar" in meta["abbruch_beleg"]


# --------------------------------------------------------------------------- #
# W-KONT-ADAPTER-1 Nachbesserung (K1-K3) — Bedingungen gelten JE geduldeter
# Zeile, der Beleg nennt die Zeile, an der der Lauf scheitert, und „geduldet"
# steht nur auf stderr, wenn wirklich geduldet wurde.
# --------------------------------------------------------------------------- #

def test_wkont_k1_zweite_ueberlange_ohne_result_ist_fehler():
    """K1: `user`-ueberlang -> `result` -> `user`-ueberlang -> Ende ohne weiteres
    `result`. Der saubere Merker darf nicht ueber die zweite Zeile hinweg stehen
    bleiben -> run_error, `claude_unbekanntes_ereignis`, Exit 1."""
    cp = _lauf_echt_claude_jsonl(
        _claude_ueberlange_user_zeile() + _CLAUDE_RESULT_OK
        + _claude_ueberlange_user_zeile())
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"


def test_wkont_k1_zwei_ueberlange_mit_result_danach_ok():
    """K1: `user`-ueberlang -> `user`-ueberlang -> `result` -> ok. Das `result`
    NACH der zuletzt geduldeten Zeile traegt den Lauf."""
    cp = _lauf_echt_claude_jsonl(
        _CLAUDE_ASSISTANT_PARIS + _claude_ueberlange_user_zeile()
        + _claude_ueberlange_user_zeile() + _CLAUDE_RESULT_OK)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert env["meta"]["run_status"] == "ok"
    assert env["meta"]["abbruch_grund"] is None


def test_wkont_k2_beleg_nennt_kaputte_kurze_zeile_nach_geduldeter():
    """K2 (a): geduldete ueberlange `user`-Zeile, DANACH eine kurze kaputte Zeile,
    DANACH sauberes `result`, Rueckgabewert 0. Die geduldete Zeile zaehlt nicht
    als unauswertbar -> der Beleg nennt die andere Zeile (`art=json_unlesbar`)."""
    cp = _lauf_echt_claude_jsonl(
        _claude_ueberlange_user_zeile() + "kaputt\n" + _CLAUDE_RESULT_OK)
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=json_unlesbar" in meta["abbruch_beleg"], meta["abbruch_beleg"]


def test_wkont_k2_beleg_der_ueberlangen_ohne_result():
    """K2 (b): ueberlange `user`-Zeile OHNE `result` -> der Beleg ist der der
    ueberlangen Zeile (`art=zeile_zu_lang`)."""
    cp = _lauf_echt_claude_jsonl(_claude_ueberlange_user_zeile())
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"], meta["abbruch_beleg"]


def test_wkont_k2_beleg_kaputte_kurze_vor_ueberlanger_ohne_result():
    """K2 (c): kurze kaputte Zeile, DANN ueberlange `user`-Zeile, kein `result` ->
    der Beleg ist der der chronologisch ERSTEN Zeile (`art=json_unlesbar`)."""
    cp = _lauf_echt_claude_jsonl(
        "kaputt\n" + _claude_ueberlange_user_zeile())
    meta = json.loads(cp.stdout.strip().splitlines()[-1])["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=json_unlesbar" in meta["abbruch_beleg"], meta["abbruch_beleg"]


def test_wkont_k3_ohne_result_kein_geduldet_auf_stderr():
    """K3: endet der Lauf run_error (hier ohne `result`), steht „geduldet" NICHT
    auf stderr."""
    cp = _lauf_echt_claude_jsonl(
        _CLAUDE_ASSISTANT_PARIS + _claude_ueberlange_user_zeile())
    assert cp.returncode == ca.EX_RUN_ERROR
    assert "geduldet" not in cp.stderr, cp.stderr[-400:]


def test_wkont_k3_positiv_geduldet_genau_einmal():
    """K3: im Positiv-Fall (sauberes `result`, Rueckgabewert 0) steht die
    Duldungs-Zeile genau einmal auf stderr."""
    cp = _lauf_echt_claude_jsonl(
        _CLAUDE_ASSISTANT_PARIS + _claude_ueberlange_user_zeile()
        + _CLAUDE_RESULT_OK)
    assert cp.returncode == ca.EX_OK
    assert cp.stderr.count("geduldet") == 1, cp.stderr[-400:]


# --------------------------------------------------------------------------- #
# Ticket #1267 (SYS-GRAPH-PFLEGE-01): dieselbe enge Duldung fuer eine ueberlange
# opencode-`tool_use`-Zeile; sauberes Ende = `step_finish` mit `reason=="stop"`.
# --------------------------------------------------------------------------- #

def _oc(typ, **part):
    return json.dumps({"type": typ, "timestamp": 1, "sessionID": "ses_1",
                       "part": part}, separators=(",", ":")) + "\n"


_OC_START = _oc("step_start", type="step-start")
_OC_TEXT_PARIS = _oc("text", type="text", text="Paris",
                     time={"start": 1, "end": 2})
_OC_FINISH_TOOLS = _oc("step_finish", type="step-finish", reason="tool-calls")
_OC_FINISH_STOP = _oc("step_finish", type="step-finish", reason="stop")


def _oc_ueberlange_tool_use_zeile(extra=140000):
    """Gueltige opencode-`tool_use`-Zeile (Schreib-Werkzeug mit grossem Inhalt,
    Befund 68-t1123), die JSONL_RESTPUFFER_MAX sicher reisst; erstes
    Schluessel-Wert-Paar `"type":"tool_use"` wie bei opencode `run`."""
    return _oc("tool_use", type="tool", tool="write", callID="call_1",
               state={"status": "completed",
                      "input": {"filePath": "plan.md", "content": "A" * extra},
                      "output": ""})


def _oc_meta(cp):
    return json.loads(cp.stdout.strip().splitlines()[-1])


def test_t1267_ueberlange_oc_tool_use_mit_stop_wird_geduldet():
    """(i) ueberlange `tool_use` + sauberes Ende (`step_finish` stop) + rc 0 ->
    ok, `raw_output` = Modelltext, genau eine laute stderr-Zeile."""
    cp = _lauf_echt_opencode_jsonl(
        _OC_START + _oc_ueberlange_tool_use_zeile() + _OC_FINISH_TOOLS
        + _OC_START + _OC_TEXT_PARIS + _OC_FINISH_STOP)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = _oc_meta(cp)
    assert env["meta"]["run_status"] == "ok", env["meta"]
    assert env["meta"]["abbruch_grund"] is None
    assert env["meta"]["abbruch_beleg"] == ""
    assert env["raw_output"] == "Paris", env["raw_output"][:120]
    assert ("[adapter] 1 ueberlange opencode-tool_use-Zeile(n) geduldet "
            "(gehaltener Anfang der ersten: ") in cp.stderr, cp.stderr[-400:]
    assert cp.stderr.count("geduldet") == 1, cp.stderr[-400:]


@pytest.mark.parametrize("ende", ["", _OC_FINISH_TOOLS,
                                  _oc("step_finish", type="step-finish",
                                      reason="length")],
                         ids=["kein_ende", "tool_calls", "length"])
def test_t1267_ohne_sauberes_ende_bleibt_run_error(ende):
    """(ii) ueberlange `tool_use` ohne `step_finish` stop danach -> run_error,
    `opencode_unbekanntes_ereignis`, Beleg der ueberlangen Zeile, kein
    „geduldet" auf stderr."""
    cp = _lauf_echt_opencode_jsonl(
        _OC_START + _OC_TEXT_PARIS + _oc_ueberlange_tool_use_zeile() + ende)
    meta = _oc_meta(cp)["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "opencode_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"], meta["abbruch_beleg"]
    assert "type=tool_use" in meta["abbruch_beleg"], meta["abbruch_beleg"]
    assert "geduldet" not in cp.stderr, cp.stderr[-400:]


def test_t1267_stop_vor_zweiter_ueberlanger_ohne_ende_ist_fehler():
    """(iii) ueberlang -> stop -> ueberlang -> kein Ende: der Merker gilt je
    geduldeter Zeile -> run_error."""
    cp = _lauf_echt_opencode_jsonl(
        _oc_ueberlange_tool_use_zeile() + _OC_TEXT_PARIS + _OC_FINISH_STOP
        + _oc_ueberlange_tool_use_zeile())
    meta = _oc_meta(cp)["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "opencode_unbekanntes_ereignis"
    assert "geduldet" not in cp.stderr, cp.stderr[-400:]


@pytest.mark.parametrize("zeile", [
    # `type` nicht an erster Stelle
    '{"timestamp":1,"type":"tool_use","part":{"x":"%s"}}\n' % ("D" * 140000),
    # Modelltext-Ereignis: nie geduldet (kein Ersatz fuer den Text)
    _oc("text", type="text", text="T" * 140000),
    # unbekannter Typ
    '{"type":"raucht_nicht","x":"%s"}\n' % ("E" * 140000),
], ids=["type_nicht_vorn", "text", "unbekannt"])
def test_t1267_ueberlange_zeile_mit_unbekanntem_anfang_ist_fehler(zeile):
    """(iv) ueberlange Zeile, deren Anfang sie NICHT streng als `tool_use`
    ausweist -> trotz sauberem Ende run_error, `zeile_zu_lang`."""
    cp = _lauf_echt_opencode_jsonl(
        _OC_START + zeile + _OC_TEXT_PARIS + _OC_FINISH_STOP)
    meta = _oc_meta(cp)["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["abbruch_grund"] == "opencode_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"], meta["abbruch_beleg"]
    assert "geduldet" not in cp.stderr, cp.stderr[-400:]


def test_t1267_rueckgabewert_ungleich_null_kein_erfolg():
    """(v) geduldete Zeile + sauberes Ende, aber rc != 0 -> run_error."""
    cp = _lauf_echt_opencode_jsonl(
        _oc_ueberlange_tool_use_zeile() + _OC_TEXT_PARIS + _OC_FINISH_STOP,
        rc=1)
    meta = _oc_meta(cp)["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "opencode_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"], meta["abbruch_beleg"]
    assert "geduldet" not in cp.stderr, cp.stderr[-400:]


@pytest.mark.parametrize("nachlauf", [
    _OC_START + _oc("step_finish", type="step-finish", reason="length"),
    _OC_START,
    _OC_TEXT_PARIS,
], ids=["start_length", "nur_start", "text"])
def test_t1267_stop_dann_neuer_schritt_ohne_stop_ist_fehler(nachlauf):
    """Audit-Runde 1 (a): ueberlang -> text -> stop -> danach weiterer Strom
    ohne abschliessendes stop (z. B. step_start -> step_finish(length)) ->
    run_error. Massgeblich ist das LETZTE Ereignis."""
    cp = _lauf_echt_opencode_jsonl(
        _oc_ueberlange_tool_use_zeile() + _OC_TEXT_PARIS + _OC_FINISH_STOP
        + nachlauf)
    meta = _oc_meta(cp)["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "opencode_unbekanntes_ereignis"
    assert "geduldet" not in cp.stderr, cp.stderr[-400:]


def test_t1267_stop_dann_weiterer_schritt_mit_stop_ok():
    """Audit-Runde 1 (b): ueberlang -> stop -> step_start -> kurzes tool_use ->
    step_finish(stop) -> ok."""
    kurz = _oc("tool_use", type="tool", tool="read", callID="call_2",
               state={"status": "completed", "input": {"filePath": "x"},
                      "output": "ok"})
    cp = _lauf_echt_opencode_jsonl(
        _oc_ueberlange_tool_use_zeile() + _OC_TEXT_PARIS + _OC_FINISH_STOP
        + _OC_START + kurz + _OC_FINISH_STOP)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = _oc_meta(cp)
    assert env["meta"]["run_status"] == "ok", env["meta"]
    assert env["raw_output"] == "Paris"
    assert cp.stderr.count("geduldet") == 1, cp.stderr[-400:]


def test_t1267_rest_ohne_zeilenende_length_ist_fehler():
    """Audit-Runde 2: ... stop -> step_finish(length) OHNE abschliessendes `\\n`
    (Restzeile am Stromende) -> run_error; die Restzeile bestimmt den Merker
    genauso wie eine vollstaendige Zeile."""
    length = _oc("step_finish", type="step-finish", reason="length")
    cp = _lauf_echt_opencode_jsonl(
        _oc_ueberlange_tool_use_zeile() + _OC_TEXT_PARIS + _OC_FINISH_STOP
        + length.rstrip("\n"))
    meta = _oc_meta(cp)["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "opencode_unbekanntes_ereignis"
    assert "geduldet" not in cp.stderr, cp.stderr[-400:]


def test_t1267_rest_ohne_zeilenende_stop_ok():
    """Audit-Runde 2: ... text -> step_finish(stop) OHNE abschliessendes `\\n`
    -> ok (das saubere Ende steht in der Restzeile am Stromende)."""
    cp = _lauf_echt_opencode_jsonl(
        _oc_ueberlange_tool_use_zeile() + _OC_TEXT_PARIS
        + _OC_FINISH_STOP.rstrip("\n"))
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = _oc_meta(cp)
    assert env["meta"]["run_status"] == "ok", env["meta"]
    assert env["raw_output"] == "Paris"
    assert cp.stderr.count("geduldet") == 1, cp.stderr[-400:]


def test_t1267_rest_ohne_zeilenende_nur_stop_nach_text_ok():
    """Audit-Runde 2, zweiter reproduzierter Fall in der gemeldeten Form:
    `text` + `step_finish(stop)` ohne `\\n` direkt nach der geduldeten Zeile
    -> ok (vorher faelschlich run_error)."""
    cp = _lauf_echt_opencode_jsonl(
        _OC_START + _oc_ueberlange_tool_use_zeile() + _OC_FINISH_TOOLS
        + _OC_START + _OC_TEXT_PARIS + _OC_FINISH_STOP.rstrip("\n"))
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    assert _oc_meta(cp)["meta"]["run_status"] == "ok"


def test_t1267_pruefer_eng():
    """Die zwei Pruefer sind eng: nur erstes Schluessel-Wert-Paar `tool_use`;
    nur `step_finish` mit `reason=="stop"`."""
    assert ca._opencode_anfang_ist_tool_use('{"type":"tool_use","x":')
    assert ca._opencode_anfang_ist_tool_use('{ "type" : "tool_use" }')
    assert not ca._opencode_anfang_ist_tool_use('{"type":"tool_use_x",')
    assert not ca._opencode_anfang_ist_tool_use('{"a":"type","type":"tool_use"')
    assert not ca._opencode_anfang_ist_tool_use('{"type":"text",')
    assert ca._opencode_step_finish_stop(_OC_FINISH_STOP)
    assert not ca._opencode_step_finish_stop(_OC_FINISH_TOOLS)
    assert not ca._opencode_step_finish_stop(_oc("text", reason="stop"))
    assert not ca._opencode_step_finish_stop('{"type":"step_finish"}')
    assert not ca._opencode_step_finish_stop("kaputt")


# --------------------------------------------------------------------------- #
# #3360: Tests des entfernten Anbieter-Handwegs liegen im Archiv.
# --------------------------------------------------------------------------- #

def _fremd_lauf(monkeypatch, cli="claude", model="m", **extra):
    """cmd_run mit ersetztem Start; Rueckgabe (exit, argv oder None)."""
    gesehen = []

    def _ohne_zufallspfad(argv):
        # Pi legt Kern und Start-Satz als Temp-Datei ab (mkstemp, Name je Aufruf neu):
        # Pfad durch den Dateiinhalt ersetzen, solange die Datei noch existiert. So bleibt
        # der argv-Vergleich zwischen zwei Laeufen streng (Inhalt gleich, Pfad egal).
        norm = []
        for teil in argv:
            pfad = Path(str(teil))
            if pfad.name.startswith("ks-pi-rolle-") and pfad.is_file():
                teil = "<ks-pi-rolle:" + pfad.read_text(encoding="utf-8") + ">"
            norm.append(teil)
        return norm

    def fake_spawn(argv, prompt_text, timeout, **kw):
        gesehen.append(_ohne_zufallspfad(argv))
        return ("OK\n", "", 0)
    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    monkeypatch.setattr(ca, "_resolve_bin", lambda c: "fake-" + c)
    code, _aus = _run_capture(_args(_write("p"), cli=cli, model=model, **extra))
    return code, (gesehen[0] if gesehen else None)


def test_regulaerer_programmstart(monkeypatch):
    code, argv = _fremd_lauf(monkeypatch)
    assert code == ca.EX_OK and argv[0] == "fake-claude"


def test_resolve_bin_ueberspringt_windows_starter_unter_posix(monkeypatch):
    """W5 L7: unter POSIX zaehlt ein Treffer unter /mnt/ (WSL-Interop) nicht; der Linux-Treffer gewinnt."""
    from types import SimpleNamespace
    monkeypatch.setattr(ca, "os", SimpleNamespace(**{**vars(os), "name": "posix", "pathsep": ":"}))
    monkeypatch.setenv("PATH", "/mnt/c/npm:/home/user/.nvm/bin:/usr/bin")
    aufrufe = []

    def which(name, path=None):
        aufrufe.append(path)
        if path is None:
            return "/mnt/c/npm/" + name
        return "/home/user/.nvm/bin/" + name if "/home/user/.nvm/bin" in path else None
    monkeypatch.setattr(ca, "which", which)
    assert ca._resolve_bin("claude") == "/home/user/.nvm/bin/claude"
    assert "/mnt/c/npm" not in aufrufe[-1]
    monkeypatch.setenv("PATH", "/mnt/c/npm")
    assert ca._resolve_bin("opencode") is None


def test_resolve_bin_windows_nimmt_ersten_treffer_unveraendert(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(ca, "os", SimpleNamespace(**{**vars(os), "name": "nt"}))
    monkeypatch.setattr(ca, "which", lambda name, path=None: "/mnt/c/npm/" + name)
    assert ca._resolve_bin("opencode") == "/mnt/c/npm/" + ca.CLIS["opencode"]["bins"][0]


def test_opencode_otel_plugin_banner_ist_keine_unauswertbare_zeile():
    """W5 L7: die Info-Zeile des otel-Plugins bei ausgeschalteter Mitschrift ist Struktur, kein Fehler."""
    zeile = ("[opencode-plugin-otel] telemetry disabled (set OPENCODE_ENABLE_TELEMETRY "
             "or the enabled option to enable) ")
    ereignis = ca._opencode_ereignis_aus_zeile(zeile)
    assert ereignis.kind == ca.adapter_puls.KIND_ACTIVITY
    assert ereignis.source == ca.adapter_puls.SOURCE_CLI
    assert not ereignis.ist_modellantwort()


def test_opencode_andere_plugin_zeile_bleibt_unauswertbar():
    for zeile in ("[opencode-plugin-otel] etwas anderes", "irgendein Text"):
        ereignis = ca._opencode_ereignis_aus_zeile(zeile)
        assert ereignis.kind == ca.adapter_puls.KIND_UNKNOWN


# ---- #2585 E5: Worker-Laeufe (--lauf-rolle worker) ohne Lese-Startsatz ----

def test_e5_auftrag_mit_startsatz_worker_ohne_andere_rollen_wie_bisher():
    text = "Schreibe das Briefing.\n"
    assert ca.auftrag_mit_startsatz(text, None, "worker") == text
    assert ca.auftrag_mit_startsatz(text, None) == ca.PI_HELFER_STARTSATZ + "\n\n" + text
    for rolle in ("bauer", "pruefer", "spaeher", None):
        assert ca.auftrag_mit_startsatz(text, None, rolle) == ca.PI_HELFER_STARTSATZ + "\n\n" + text
    # Aufruf wie in gegencheck.py (zwei Argumente) bleibt unveraendert
    assert ca.auftrag_mit_startsatz(text, "plan") == ca.PI_HELFER_STARTSATZ + "\n\n" + text


@pytest.mark.parametrize("cli", ["opencode", "claude", "pi"])
@pytest.mark.parametrize("lauf_rolle, mit_satz", [("worker", False), ("bauer", True), (None, True)])
def test_e5_cmd_run_startsatz_je_lauf_rolle(monkeypatch, tmp_path, cli, lauf_rolle, mit_satz):
    original = "Schreibe das Briefing.\n"
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(original, encoding="utf-8")
    gesendet = []
    argvs = []

    def spawn(argv, stdin, timeout, **kw):
        gesendet.append(stdin)
        argvs.append(argv)
        if cli == "pi":
            kw["puls"].pi_settled = True
        return "{}\n", "", 0

    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-bin")
    monkeypatch.setattr(ca, "_spawn", spawn)
    code, _ = _run_capture(_args(str(prompt), cli=cli, model="prov/m", lauf_rolle=lauf_rolle))
    assert code == ca.EX_OK
    assert gesendet == [(ca.PI_HELFER_STARTSATZ + "\n\n" if mit_satz else "") + original]
    if cli == "pi":
        # Pi-Zweig `rolle is None`: der Startsatz haengt als System-Anhang nur an, wenn nicht worker.
        angehaengt = []
        for i, x in enumerate(argvs[0]):
            if x == "--append-system-prompt" and Path(argvs[0][i + 1]).name != "AGENTS.md":
                angehaengt.append(Path(argvs[0][i + 1]))
        # Die Rollendatei ist nach dem Lauf bereits aufgeraeumt; gezaehlt wird die Zahl der Anhaenge:
        # AGENTS.md immer, Startsatz-Datei nur ohne worker.
        assert len(angehaengt) == (1 if mit_satz else 0)


def test_e5_pi_argv_ohne_startsatz_haengt_keinen_system_anhang_an():
    mit = ca._pi_argv("fake-pi", "prov/m", None)
    ohne = ca._pi_argv("fake-pi", "prov/m", None, ohne_startsatz=True)
    zahl = lambda a: a.count("--append-system-prompt")
    assert zahl(mit) == 2 and zahl(ohne) == 1          # AGENTS.md + Startsatz  gegen  nur AGENTS.md
    assert ohne[ohne.index("--tools") + 1] == mit[mit.index("--tools") + 1] == "read,grep,find,ls"


def test_war8_sperre_laesst_nur_feste_vorlage_zu(monkeypatch, tmp_path):
    """W-AR-8: --claude-code-review laesst zusaetzlich nur die eine feste Vorlage
    mit den zwei Pfaden unter _runtime/audit/<Zahl>/<Laufkennung>/ zu; freier
    Text, fremde Pfade und zwei verschiedene Ordner werden abgewiesen."""
    import audit_code_review as cr
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    monkeypatch.chdir(tmp_path)
    gesehen = []

    def spawn(argv, stdin, timeout, **kw):
        gesehen.append(stdin)
        return "aeussere Antwort", "", 0

    monkeypatch.setattr(ca, "_spawn", spawn)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-bin")
    basis_kopf = "a" * 40 + ".." + "b" * 40
    ordner = "_runtime/audit/3392/lauf-1/"
    slash = "/code-review medium --max-findings all " + basis_kopf
    zusatz = cr.GEGENPRUEF_ZUSATZ.format(einwaende=ordner + "einwaende.md",
                                         auftrag=ordner + "auftrag.md")
    pfad = tmp_path / "prompt.txt"

    def lauf(text):
        pfad.write_text(text, encoding="utf-8")
        gesehen.clear()
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = ca.cmd_run(_args(str(pfad), cli="claude", model="claude-opus-5-6",
                                    lauf_rolle="pruefer-audit", claude_code_review=True,
                                    claude_setting_sources="user"))
        return code, err.getvalue()

    # ohne Einwaende bleibt die Aufruf-Zeile wie heute
    code, err = lauf(slash + "\n")
    assert code == 0, err
    assert len(gesehen) == 1
    # die feste Vorlage mit genau diesen zwei Pfaden ist zusaetzlich erlaubt
    code, err = lauf(slash + zusatz + "\n")
    assert code == 0, err
    assert len(gesehen) == 1
    for text in (
            slash + "\n\nZusatz: bitte pruefe scripts/x.py:1",
            slash + zusatz.replace(ordner, "scripts/"),
            slash + zusatz.replace(ordner + "auftrag.md",
                                   "_runtime/audit/3392/lauf-2/auftrag.md"),
            slash + zusatz.replace("einwaende.md", "notizen.md"),
            slash + zusatz.replace("lauf-1", "lauf-1/../fremd"),
            slash + zusatz.replace("_runtime/audit/3392/lauf-1/",
                                   "_runtime/audit/abc/lauf-1/"),
            slash + zusatz + " freier Zusatz",
    ):
        gesehen.clear()
        code, err = lauf(text)
        assert code == ca.EX_USAGE, (text, err)
        assert gesehen == [], "gesperrte Vorlage hat den Modellstart erreicht"


def test_audit_maschinenrolle_behaelt_websuche_sperre():
    # Fehler: die echte Rollendatei .opencode/agent/ks-maschine.md (permission-
    # Block ohne tools-Block) faellt im Audit-Weg durch oder das Overlay gibt
    # der Maschinenrolle mehr Rechte als ihre beiden Sperren.
    # Nachbar test_6053_rolle_ohne_rechte_klare_meldung prueft denselben Zweig
    # an einer Attrappen-Rolle; hier laeuft die echte Rolle mit der echten
    # Steuer-Konfig des Repos durch `_audit_opencode_rolle()` — nur dieser Weg
    # faengt einen Rollenkopf, den der Audit-Pfad ablehnt (unbekanntes Feld,
    # ungueltiger mode), und ein Overlay, das Rechte ueber die Sperre hinaus
    # erteilt.
    _permission, agent, _instructions = ca._audit_opencode_rolle(
        _REPO, ca.OC_MASCHINEN_ROLLE, maschinen_default=True)
    # #6066: task ist oben erlaubt, die Rolle sperrt es selbst.
    assert agent["permission"] == {"websearch": "deny", "task": "deny"}


def test_pi_weist_maschinenrolle_weiter_ab():
    # Fehler: ks-maschine bekommt einen tools-Block; `_pi_rollenprofil` nimmt
    # die Rolle dann an und Pi baut stumm ohne Schreibrecht.
    for bau_modus in (False, True):
        with pytest.raises(ValueError) as fehler:
            ca._pi_rollenprofil("ks-maschine", str(_REPO), bau_modus=bau_modus)
        assert "Werkzeug-Rechte" in str(fehler.value)
