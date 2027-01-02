"""Ticket 4379: executable examples for the shared plan binding (pre-build RED).

Affected files/dependencies: only this test file is written. Consumers exercised:
graph_starter (real preflight/main), brief_preflight (real CLI main), graph2
(real build_node and release check), plan_fingerprint, pruef_stufe. Production
changes: none; other tests/config/docs: none. All writes go to tmp_path.
Model/network/process launches are replaced at their external boundaries.
"""
import ast
import importlib
from pathlib import Path
import re
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
P = ("docs/vorhaben/bau-system/2022-sys-schlank-01-e4-rest/"
     "BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md")
NAME = P.rsplit("/", 1)[1]
PARENT = P.rsplit("/", 1)[0]
OTHER = "docs/REFERENZ_PLANBINDUNG.md"


def _block(entry):
    return "\n## Beruehrte Dateien\n<!-- reno:dateien -->\n- " + entry + "\n<!-- /reno:dateien -->\n"


def _lesen():
    return "Lies `" + P + "` und beachte Abschnitt 3.\n"


# Expected errors named before construction: false reading blocks, missed write
# targets/normalization/directories, missing #24, divergent callers, missing
# round-brief flags; examples 7/8 preserve the existing guards.
SCHREIBWEISEN = [
    pytest.param(P, id="pfad"),
    pytest.param("./" + P, id="dot-prefix"),
    pytest.param(P.upper(), id="gross"),
    pytest.param(P.replace("/", "\\"), id="backslash"),
    pytest.param(P + " (\u00e4ndern)", id="aendern-zusatz"),
    pytest.param(P.replace("docs/vorhaben/", "docs/./vorhaben/"), id="dot-segment"),
    pytest.param(P.replace("docs/vorhaben/", "docs/vorhaben/x/../"), id="parent-segment"),
    pytest.param(P.replace("docs/", "docs//", 1), id="double-slash"),
]
DATEINAMEN = [(NAME, True), ("andere/" + NAME, False), (P + ".alt", False)]
VERZEICHNISSE = [
    (PARENT + "/", True),
    (PARENT.replace("/", "\\") + "\\", True),
    ("D:/synthetischer-hauptordner/" + P, True),
    ("D:/synthetischer-hauptordner/" + PARENT + "/", True),
    ("../../" + P, True),
    ("../../" + PARENT + "/", True),
    # Escape then re-enter the worktree directory: this covers the separate
    # root-resolution directory rule, not just a textual /docs/... suffix.
    ("../{rootname}/", True),
    ("/fremd/ordner/andere.md", False),
    ("../andere.md", False),
]
OHNE_BLOCK = [
    (_lesen(), True),
    ("Baue scripts/x.py.\n", False),
    (_lesen() + _block("keine"), False),
    (_lesen() + "<!-- reno:dateien -->\n<!-- /reno:dateien -->\n", False),
]
MATRIX = [pytest.param(_lesen() + _block("scripts/x.py"), False, id="b1")]
MATRIX += [pytest.param(_block(x.values[0]), True, id="b2-" + x.id) for x in SCHREIBWEISEN]
MATRIX += [pytest.param(_block(e), b, id="b3-" + str(i)) for i, (e, b) in enumerate(DATEINAMEN)]
MATRIX += [pytest.param(_block(e), b, id="b4-" + str(i)) for i, (e, b) in enumerate(VERZEICHNISSE)]
MATRIX += [pytest.param(t, b, id="b5-" + str(i)) for i, (t, b) in enumerate(OHNE_BLOCK)]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    # H4: no collection-time sys.path mutation or eager plan_bindung import.
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    gs = importlib.import_module("graph_starter")
    bp = importlib.import_module("brief_preflight")
    g = importlib.import_module("graph_prototype_w_graph2")
    root = tmp_path / "steuer"
    for rel in (P, OTHER):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Synthetic bound plan\n", encoding="utf-8")
    monkeypatch.setattr(gs, "REPO_ROOT", str(root))
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "laeufe"))
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("4379", "ticket-4379"))
    registry = importlib.import_module("model_registry")
    monkeypatch.setattr(registry, "pruefe_modellname", lambda *a, **k: (True, ""))
    calls = []

    def start(argv, python, log_pfad):
        calls.append(list(argv))
        return gs.LaufStart(4242, None)

    monkeypatch.setattr(gs, "_starte_lauf", start)
    task = tmp_path / "auftrag.md"
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Synthetic review", encoding="utf-8")
    out = tmp_path / "out"
    (out / "tests").mkdir(parents=True)
    argv = [
        "--plan-doc", P, "--build-cli", "opencode",
        "--build-model", "opencode-go/deepseek-v4.1-flash",
        "--build-task-file", str(task), "--prompt-file", str(prompt),
        "--build-out-dir", str(out), "--test-path", str(out / "tests"),
        "--konzept-doc", "keins", "--hauptplan-doc", str(prompt),
        "--plan-modell", "claude-sonnet-5-5",
    ]
    # No unexpected child process may reach a model, network or real git.
    def forbidden(*args, **kwargs):
        raise AssertionError("Unexpected external process in plan-binding test")
    monkeypatch.setattr(gs.subprocess, "run", forbidden)
    monkeypatch.setattr(gs.subprocess, "Popen", forbidden)
    return SimpleNamespace(gs=gs, bp=bp, g=g, root=root, task=task,
                           argv=argv, calls=calls, tmp=tmp_path, out=out)


def _brief(w, text):
    return (w.bp.PI_HELFER_STARTSATZ + "\n"
            "Rechnerlast/Zeit: entf\u00e4llt, weil synthetischer Test ohne Modellaufruf\n"
            "Testliste: entf\u00e4llt, weil Form-Fixture\n"
            "Testgrenzen: f\u00e4ngt Plan-Bindung / f\u00e4ngt nicht echte Briefe\n"
            "## Auftrag\n" + text + "\n"
            "## CWD-Konvention\nCWD = Ticket-Ordner.\n"
            "## Harte Regeln\nNur Testdaten.\n"
            "## Bericht-Format\nNicht belegt: keine\n"
            "N\u00e4chstliegender vorhandener Test: entf\u00e4llt, weil Form-Fixture\n")


def _text(w, text):
    return text.replace("{rootname}", w.root.name)


def _starter(w, text, *, main=False, beispiel=False, station=None):
    w.task.write_text(_brief(w, _text(w, text)), encoding="utf-8")
    if main:
        return w.gs.main(w.argv), ""
    argv = list(w.argv)
    if beispiel:
        example_test = w.out / "tests/test_example.py"
        example_test.write_text("def test_example():\n    assert True\n", encoding="utf-8")
        argv += ["--beispiel-auftrag", str(w.task), "--beispiel-test", str(example_test)]
    args = w.gs.build_parser().parse_args(argv)
    if beispiel:
        fn = w.gs._vorflug_beispiel_auftrag_plan
    else:
        fn = w.gs._vorflug_bau_auftrag_plan
    error = fn(args, station)
    return (2 if error else 0), (error or "")


def _self_check(w, text, capsys, docs=(P,), *, docs_from=False):
    w.task.write_text(_brief(w, _text(w, text)), encoding="utf-8")
    argv = ["self-check", "--brief-file", str(w.task), "--welle-id", "TEST-PLANBINDUNG",
            "--set-id", "ticket-4379", "--repo-root", str(w.root),
            "--main-root", str(w.root), "--lese-lauf"]
    # Only unrelated #19's ticket/example registration is conditional in this
    # form fixture; #24 must still execute fully, including real CLI parsing.
    if docs_from:
        liste = w.tmp / "plan-docs.txt"
        liste.write_text("\n".join(docs) + "\n", encoding="utf-8")
        argv += ["--plan-docs-from", str(liste)]
    else:
        for doc in docs:
            argv += ["--plan-doc", doc]
    capsys.readouterr()
    try:
        rc = w.bp.main(argv)
    except SystemExit as exc:
        output = capsys.readouterr()
        pytest.fail("Self-check CLI rejected plan-binding options (exit %s): %s"
                    % (exc.code, output.err))
    output = capsys.readouterr()
    rows = [line for line in output.out.splitlines() if re.search(r"#24\b", line)]
    assert len(rows) == 1, "Missing self-check point 24: " + output.out
    return rc, rows[0]


def _beide(w, text, blocked, capsys, *, details=(), docs_from=False):
    rc, message = _starter(w, text)
    assert rc == (2 if blocked else 0), message
    for detail in details:
        # Diagnostic repr() may escape a backslash; the raw block entry must
        # still be recoverable, rather than only naming the canonical paper.
        assert detail in message.replace("\\\\", "\\"), message
    sc_rc, row = _self_check(w, text, capsys, docs_from=docs_from)
    assert sc_rc == (2 if blocked else 0), row
    assert (w.bp._SC_BLOCK if blocked else w.bp._SC_GREEN) in row, row
    for detail in details:
        assert detail in row.replace("\\\\", "\\"), row


def test_beispiel_1_lesende_nennung_im_fliesstext_ist_frei(welt, capsys):
    text = _lesen() + _block("scripts/x.py")
    rc, _ = _starter(welt, text, main=True)
    assert rc == 0, capsys.readouterr().err
    assert any(Path(cmd[0]).name == "graph_prototype_w_graph2.py" for cmd in welt.calls)
    _beide(welt, text, False, capsys)


@pytest.mark.parametrize("eintrag", SCHREIBWEISEN)
def test_beispiel_2_papier_im_block_ist_gesperrt_bei_beiden(welt, capsys, eintrag):
    _beide(welt, _block(eintrag), True, capsys,
           details=(P, eintrag, "Schreib-Ziel", "Bau-Freigabe (v)"))


@pytest.mark.parametrize("eintrag,blocked", DATEINAMEN)
def test_beispiel_3_dateiname_ohne_pfad_im_block_gesperrt_gegenprobe_frei(
        welt, capsys, eintrag, blocked):
    _beide(welt, _block(eintrag), blocked, capsys,
           details=("Schreib-Ziel",) if blocked else ())


@pytest.mark.parametrize("eintrag,blocked", VERZEICHNISSE)
def test_beispiel_4_verzeichnis_und_absoluter_pfad_im_block_gesperrt(
        welt, capsys, eintrag, blocked):
    _beide(welt, _block(eintrag), blocked, capsys,
           details=("Schreib-Ziel", "Bau-Freigabe (v)") if blocked else ())


@pytest.mark.parametrize("text,blocked", OHNE_BLOCK)
def test_beispiel_5_ohne_block_nennung_gesperrt_leerer_block_frei(welt, capsys, text, blocked):
    _beide(welt, text, blocked, capsys)
    if blocked:
        for message in (_starter(welt, text)[1], _self_check(welt, text, capsys)[1]):
            assert "Block" in message and "fehlt" in message, message
            assert "leer" in message or "keine" in message, message


@pytest.mark.parametrize("docs", [(), ("D:/absolut/plan.md",)], ids=["keine-docs", "formfehler"])
def test_beispiel_6_self_check_ohne_plan_doc_bedingt_nicht_gruen(welt, capsys, docs):
    rc, row = _self_check(welt, _block("scripts/x.py"), capsys, docs=docs)
    assert rc == 0, row
    assert welt.bp._SC_BEDINGT in row and welt.bp._SC_GREEN not in row, row
    if not docs:
        assert "nicht pr\u00fcfbar" in row, row
    else:
        assert "absolut" in row.casefold(), row


def test_beispiel_7_beispiel_auftrag_und_station_unveraendert(welt):
    rc, message = _starter(welt, _block(P), beispiel=True, station={"laeuft": ("bau",)})
    assert rc == 2
    assert "--beispiel-auftrag" in message and "--build-task-file" not in message
    assert _starter(welt, _block(P), beispiel=True, station={"laeuft": ("test",)}) == (0, "")
    assert _starter(welt, _block(P), station={"laeuft": ("test",)}) == (0, "")


def test_beispiel_8_bau_aendert_papier_trotz_freiem_auftrag_bricht_freigabe(welt):
    # Do not gate this regression on the NEW reading rule. The real fingerprint
    # and release function exist before construction; no plan_bindung import.
    welt.task.write_text(_brief(welt, _lesen() + _block("scripts/x.py")), encoding="utf-8")
    fp, reason, _ = welt.g._plan_pruefwert(str(welt.root), [P])
    assert fp, reason
    state = {"workspace_root": str(welt.root), "plan_docs": [P],
             "build_task_file": str(welt.task), "freigegebener_plan_fp": fp}
    assert welt.g.pruefe_bau_freigabe(state) == (True, "")
    (welt.root / P).write_text("# Changed despite read-only assignment\n", encoding="utf-8")
    ok, reason = welt.g.pruefe_bau_freigabe(state)
    assert ok is False
    assert reason.startswith("Plan seit der Pr\u00fcfung ge\u00e4ndert (gebunden "), reason
    assert ", auf der Platte " in reason and reason.endswith(")"), reason


@pytest.mark.parametrize("text,blocked", MATRIX)
def test_paritaet_starter_und_self_check_urteilen_gleich(welt, capsys, text, blocked):
    # Call BOTH before asserting parity so RED diagnoses the missing self-check
    # option as well as preventing matching-but-wrong outcomes after construction.
    starter_rc, message = _starter(welt, text)
    check_rc, row = _self_check(welt, text, capsys, docs_from=True)
    assert starter_rc == check_rc == (2 if blocked else 0), (message, row)
    assert (welt.bp._SC_BLOCK if blocked else welt.bp._SC_GREEN) in row, row


def test_urteil_ist_einzige_grammatik(welt, monkeypatch, capsys):
    module_path = ROOT / "scripts/plan_bindung.py"
    assert module_path.is_file(), "Shared plan_bindung grammar has not been built"
    binding = importlib.import_module("plan_bindung")  # intentionally lazy
    # AST string inspection is a portable grep of the unchanged word regex;
    # unrelated regexes in either caller are not forbidden.
    boundary = "(?<![A-Za-z0-9_-])"
    tail = "(?![A-Za-z0-9_])"
    for path in (ROOT / "scripts/graph_starter.py", ROOT / "scripts/brief_preflight.py"):
        constants = [n.value for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                     if isinstance(n, ast.Constant) and isinstance(n.value, str)]
        assert not any(boundary in s or tail in s for s in constants), str(path)
    source = module_path.read_text(encoding="utf-8")
    assert boundary in source and tail in source
    real = binding.urteil
    calls = []

    def record(*args, **kwargs):
        result = real(*args, **kwargs)
        calls.append(result)
        return result

    monkeypatch.setattr(binding, "urteil", record)
    assert _starter(welt, _block(P))[0] == 2
    assert calls and calls[-1], "Starter bypasses shared urteil"
    calls.clear()
    assert _self_check(welt, _block(P), capsys)[0] == 2
    assert calls and calls[-1], "Self-check bypasses shared urteil"


def test_starter_hilfetext_nennt_neue_regel(welt):
    helptext = " ".join(welt.gs.build_parser().format_help().split())
    assert "darf ein gebundenes Plan-Papier nicht nennen" not in helptext
    assert "Schreib-Ziel" in helptext and "Block" in helptext, helptext
    assert "ohne Block" in helptext, helptext


@pytest.mark.parametrize("form", ["relativ", "absolut", "ohne"], ids=["relative", "absolute", "none"])
def test_beispiel_9_graph_reicht_plan_docs_an_rundenbrief_self_check(welt, monkeypatch, form):
    g = welt.g
    welt.task.write_text(_brief(welt, _block("scripts/x.py")), encoding="utf-8")
    docs = [] if form == "ohne" else [P, OTHER]
    if form == "absolut":
        docs = [str(welt.root / p) for p in docs]
    state = {
        "welle_id": "TEST-PLANBINDUNG", "set_id": "ticket-4379",
        "workspace_root": str(welt.root), "plan_docs": docs,
        "build_cli": "opencode", "build_model": "synthetic-model",
        "build_task_file": str(welt.task), "build_out_dir": str(welt.out),
        "letzte_quelle": "pruefung", "e2_rueckkanal_scharf": True,
        "e2_maengel": [], "e2_task_file": None,
        "pruefen_report": {"exit_code": 2, "findings": [{
            "cli": "opencode", "model": "synthetic-model", "verdict": "NO-GO",
            "blockers": [], "raw_output": "1. Zeile 41: Zaehler laeuft rueckwaerts."}]},
    }
    commands = []

    def run(cmd, **kwargs):
        commands.append([str(part) for part in cmd])
        return SimpleNamespace(returncode=0, stdout="synthetic preflight OK\n", stderr="")

    monkeypatch.setattr(g.subprocess, "run", run)
    updates = g.build_node(state)
    assert updates.get("e2_task_file") != str(welt.task) and updates.get("e2_task_file")
    preflights = [cmd for cmd in commands if "self-check" in cmd
                 and any("brief_preflight.py" in p for p in cmd)]
    assert len(preflights) == 1, commands
    cmd = preflights[0]
    assert cmd[cmd.index("--brief-file") + 1] == updates["e2_task_file"]
    actual = [cmd[i + 1] for i, value in enumerate(cmd) if value == "--plan-doc"]
    assert actual == ([] if form == "ohne" else [P, OTHER]), cmd
    legacy = [cmd[i + 1] for i, value in enumerate(cmd) if value == "--plan-papier"]
    assert legacy == ([] if form == "ohne" else [str(welt.root / P)]), cmd
    builds = [c for c in commands if any(Path(x).name == "build.py" for x in c)]
    assert builds and commands.index(cmd) < commands.index(builds[0]), commands
