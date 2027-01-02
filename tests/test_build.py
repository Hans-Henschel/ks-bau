#!/usr/bin/env python3
"""Tests fuer scripts/build.py (W-NEU-ADAPTER-SLIM-1, das BAU-Prinzip).

SYS-BUILD-ENVELOPE-01: build.py schreibt SELBST keine Datei mehr — das Modell
schreibt selbst und meldet nur die Pfad-Quittung. Der stdout-Schluessel heisst
"gemeldet". Ein mitgeliefertes 'content' wird ignoriert.

Adapter-Aufrufe gemockt (run_adapter) — KEINE echten Modell-Calls. Deckt:
  (a) gueltige Quittung -> Exit 0, stdout-JSON traegt 'gemeldet', nichts geschrieben
  (b) kaputtes/fehlendes Envelope -> Exit 3
  (c) Pfad-Traversal / absoluter Pfad in der Quittung -> Exit 5 (Befund)
  (d) cli_adapter Exit 3 (Secret) -> klarer Exit (4)
  (e) mehrere Pfade, einer ungueltig -> Exit 5
  (j) --out-dir im Hauptordner (Segment '01_Agent') -> Exit 5, KEIN Modell-Aufruf
  (k) '01_Agent' + '_set-r' (Suffix-Kopie) ist NICHT der Hauptordner
      (Praefix-Falle) -> normaler Ablauf
  (l) safe_target meldet Verstoss fuer gemeldeten Pfad -> Exit 5 (Befund)
  (m) Hauptordner-Kern nicht ladbar -> fail-closed, Exit 5, KEIN Modell-Aufruf
  (o) leeres / nur-Leerraum / None --out-dir -> Exit 5, KEIN Modell-Aufruf
  (u) --cli agy (seit W-KONT-4-INTEG in SCHREIBFAEHIGE_CLIS): ohne Bau-Freigabe
      (Gemini 3.6 Flash, Karte: —) blockt agy VOR dem Adapter (Exit 1);
      mit --bau-freigabe-override (mit Grund) erreicht der agy-Zweig den
      Bau-Pfad; ein Zweig ausserhalb (z.B. codex) blockt weiter (Exit 6)
  (v) mitgeliefertes 'content' wird ignoriert, nichts geschrieben

Lauffaehig ohne pytest:  python tests/test_build.py
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import types
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import build  # noqa: E402
from _ort_hilfe import PROBE_LAUFWERK  # noqa: E402
pytestmark = [__import__("pytest").mark.usefixtures("temp_aufgeraeumt")] if __import__("importlib.util").util.find_spec("pytest") else []
# Schwer-Marke je Datei (regeln/bei-skript-und-pruefer-bau/regel_schwere_tests_quarantaene_2026-11-15_ticket-1978.md (d)): zwei Tests starten `build.py` bzw. `git init` als Kindprozess (subprocess.run).
try:
    from pytest import mark
except ImportError:  # Lauf ohne pytest (siehe Kopf): Marke entfaellt
    class mark:  # noqa: N801
        schwer = staticmethod(lambda **_kw: None)
        parametrize = staticmethod(lambda *_a, **_kw: lambda f: f)
pytestmark += [mark.schwer(warum_nicht_leichter="End-zu-End-Lauf von build.py als Kindprozess (subprocess.run) und git init im Zielordner; ohne Kindprozess waere die Exit-Code-Auswertung nicht echt belegt", zustaendig="ticket-1528")]


def test_pi_bau_choices_come_from_adapter(monkeypatch, capsys):
    assert "pi" in build.SCHREIBFAEHIGE_CLIS
    eingang = []
    monkeypatch.setattr(build, "cmd_build", lambda args: eingang.append(args) or (0 if args.cli == "pi" else 1))
    assert build.main(["--cli", "pi", "--model", "openai/gpt-6.1-sol",
                       "--task-file", "fake.md", "--out-dir", "fake",
                       "--wahl-grund", "Grund der Starter-Wahl"]) == 0
    assert eingang[0].wahl_grund == "Grund der Starter-Wahl"


def test_pi_help_lists_every_adapter_cli(capsys):
    """Beobachtung R1/8a: `--help` nennt dieselbe Quelle wie die Auswahl."""
    with contextlib.suppress(SystemExit):
        build.main(["--help"])
    hilfe = capsys.readouterr().out
    for cli in ("opencode", "claude", "agy", "pi"):
        assert cli in hilfe, hilfe


def test_assignment_postcompare_is_cli_neutral_and_catches_hidden_writes(tmp_path, monkeypatch, capsys):
    for cli in ("opencode", "claude", "agy", "pi"):
        out = tmp_path / cli
        out.mkdir()
        (out / "preexisting.txt").write_text("already dirty", encoding="utf-8")
        args = types.SimpleNamespace(cli=cli, model="synthetic", timeout=0, effort=None)
        def fake(*a, **kw):
            (out / "only.txt").write_text("assigned", encoding="utf-8")
            (out / "hidden.txt").write_text("not in receipt", encoding="utf-8")
            return {"adapter_exit": 0, "returncode": 0, "raw_output": _envelope([{"path": "only.txt"}])}
        monkeypatch.setattr(build, "run_adapter", fake)
        brief = '<<<KS_ASSIGNED_FILES_BEGIN>>>["only.txt"]<<<KS_ASSIGNED_FILES_END>>>'
        assert build._cmd_build_inner(args, brief, out, None, None, None) == build.EX_PATH
        assert "hidden.txt" in capsys.readouterr().err
        assert (out / "hidden.txt").is_file()


def test_assignment_invalid_block_fails_before_model(tmp_path, monkeypatch):
    args = types.SimpleNamespace(cli="pi", model="synthetic", timeout=0, effort=None)
    def verboten(*a, **kw):
        raise AssertionError("must not dispatch")
    monkeypatch.setattr(build, "run_adapter", verboten)
    assert build._cmd_build_inner(args, '<<<KS_ASSIGNED_FILES_BEGIN>>>["../escape"]<<<KS_ASSIGNED_FILES_END>>>',
                                  tmp_path, None, None, None) == build.EX_PATH


def test_assignment_allows_only_python_cache_byproducts(tmp_path, monkeypatch, capsys):
    # R3: a NEW .pyc next to an existing source .py is the only cache exemption.
    for cli in ("opencode", "claude", "agy", "pi"):
        out = tmp_path / cli
        (out / "pkg").mkdir(parents=True)
        (out / "pkg" / "module.py").write_text("x = 1\n", encoding="utf-8")
        args = types.SimpleNamespace(cli=cli, model="synthetic", timeout=0, effort=None)
        def fake(*a, **kw):
            cache = out / "pkg" / "__pycache__"
            cache.mkdir(parents=True)
            (cache / "module.cpython-313.pyc").write_bytes(b"cache")
            return {"adapter_exit": 0, "returncode": 0,
                    "raw_output": _envelope([{"path": "only.txt"}])}
        monkeypatch.setattr(build, "run_adapter", fake)
        brief = '<<<KS_ASSIGNED_FILES_BEGIN>>>["only.txt"]<<<KS_ASSIGNED_FILES_END>>>'
        assert build._cmd_build_inner(args, brief, out, None, None, None) == build.EX_OK
        assert "Zuweisungs-Nachvergleich:" not in capsys.readouterr().err


def _pyc_lauf(out, monkeypatch, wirkung):
    """R3 helper: one fake run whose only effect is `wirkung(out)`."""
    args = types.SimpleNamespace(cli="pi", model="synthetic", timeout=0, effort=None)
    def fake(*a, **kw):
        wirkung(out)
        return {"adapter_exit": 0, "returncode": 0,
                "raw_output": _envelope([{"path": "only.txt"}])}
    monkeypatch.setattr(build, "run_adapter", fake)
    brief = '<<<KS_ASSIGNED_FILES_BEGIN>>>["only.txt"]<<<KS_ASSIGNED_FILES_END>>>'
    return build._cmd_build_inner(args, brief, out, None, None, None)


def _vorhandene_pyc(out):
    cache = out / "pkg" / "__pycache__"
    cache.mkdir(parents=True)
    (out / "pkg" / "module.py").write_text("x = 1\n", encoding="utf-8")
    (cache / "module.cpython-313.pyc").write_bytes(b"old cache")
    return cache / "module.cpython-313.pyc"


def test_assignment_reports_changed_preexisting_pyc(tmp_path, monkeypatch, capsys):
    pyc = _vorhandene_pyc(tmp_path)
    code = _pyc_lauf(tmp_path, monkeypatch, lambda out: pyc.write_bytes(b"model rewrote cache"))
    assert code == build.EX_PATH
    assert "pkg/__pycache__/module.cpython-313.pyc" in capsys.readouterr().err


def test_assignment_reports_deleted_preexisting_pyc(tmp_path, monkeypatch, capsys):
    pyc = _vorhandene_pyc(tmp_path)
    code = _pyc_lauf(tmp_path, monkeypatch, lambda out: pyc.unlink())
    assert code == build.EX_PATH
    assert "pkg/__pycache__/module.cpython-313.pyc" in capsys.readouterr().err


def test_assignment_reports_new_pyc_without_source(tmp_path, monkeypatch, capsys):
    def wirkung(out):
        cache = out / "pkg" / "__pycache__"
        cache.mkdir(parents=True)
        (cache / "orphan.cpython-313.pyc").write_bytes(b"no source")
    assert _pyc_lauf(tmp_path, monkeypatch, wirkung) == build.EX_PATH
    assert "pkg/__pycache__/orphan.cpython-313.pyc" in capsys.readouterr().err


def test_assignment_cache_directory_does_not_hide_real_files(tmp_path, monkeypatch, capsys):
    args = types.SimpleNamespace(cli="pi", model="synthetic", timeout=0, effort=None)
    def fake(*a, **kw):
        cache = tmp_path / "__pycache__"
        cache.mkdir()
        (cache / "hidden.py").write_text("real source", encoding="utf-8")
        (tmp_path / "outside.pyc").write_bytes(b"not a cache path")
        return {"adapter_exit": 0, "returncode": 0,
                "raw_output": _envelope([{"path": "only.txt"}])}
    monkeypatch.setattr(build, "run_adapter", fake)
    brief = '<<<KS_ASSIGNED_FILES_BEGIN>>>["only.txt"]<<<KS_ASSIGNED_FILES_END>>>'
    assert build._cmd_build_inner(args, brief, tmp_path, None, None, None) == build.EX_PATH
    err = capsys.readouterr().err
    assert "__pycache__/hidden.py" in err and "outside.pyc" in err


def test_assignment_exempts_only_proven_unchanged_adapter_prompt(tmp_path, monkeypatch, capsys):
    # Exercise the actual writer/path derivation, never a guessed glob or model call.
    ca = build.cli_adapter
    for fall in ("unchanged", "modified", "extra"):
        out = tmp_path / fall
        out.mkdir()
        prompt_dir = out / "_runtime" / "temp_reports" / "agy"
        monkeypatch.setattr(ca, "AGY_PROMPT_DIR", prompt_dir)
        monkeypatch.setattr(ca, "_agy_read_file_erlaubt", lambda: (True, None))
        args = types.SimpleNamespace(cli="agy", model="synthetic", timeout=0, effort=None)
        def fake(*a, **kw):
            erzeugt = {}
            ca._agy_argv("fake-agy", "synthetic",
                         prompt_text="x" * (ca.AGY_ARGV_MAX_ZEICHEN + 1),
                         angelegte_dateien=erzeugt)
            assert len(erzeugt) == 1
            if fall == "modified":
                Path(next(iter(erzeugt))).write_text("model changed prompt", encoding="utf-8")
            if fall == "extra":
                (prompt_dir / "auftrag_hidden.txt").write_text("real hidden file", encoding="utf-8")
            return {"adapter_exit": 0, "returncode": 0, "adapter_dateien": erzeugt,
                    "raw_output": _envelope([{"path": "only.txt"}])}
        monkeypatch.setattr(build, "run_adapter", fake)
        brief = '<<<KS_ASSIGNED_FILES_BEGIN>>>["only.txt"]<<<KS_ASSIGNED_FILES_END>>>'
        code = build._cmd_build_inner(args, brief, out, None, None, None)
        assert code == (build.EX_OK if fall == "unchanged" else build.EX_PATH)
        if fall != "unchanged":
            assert "_runtime/temp_reports/agy/auftrag_" in capsys.readouterr().err


def test_adapter_file_evidence_comes_from_metadata_not_model_receipt(tmp_path, monkeypatch):
    proven = {str(tmp_path / "actual.txt"): [1, 2, 3, 4, 5]}
    model_text = json.dumps({"adapter_dateien": {"hidden.txt": [0]}})
    envelope = json.dumps({"raw_output": model_text,
                           "meta": {"returncode": 0, "adapter_dateien": proven}})
    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet",
                        lambda *a, **kw: (0, envelope, ""))
    res = build.run_adapter("agy", "synthetic", "unused.md", 0)
    assert res["adapter_dateien"] == proven
    assert res["raw_output"] == model_text


def test_assignment_detects_modified_and_deleted_predirty_files(tmp_path):
    changed = tmp_path / "dirty.txt"
    deleted = tmp_path / "deleted.txt"
    changed.write_text("old", encoding="utf-8")
    deleted.write_text("old", encoding="utf-8")
    before = build._dateistand(tmp_path)
    changed.write_text("different", encoding="utf-8")
    deleted.unlink()
    after = build._dateistand(tmp_path)
    assert {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)} == {"dirty.txt", "deleted.txt"}

# W-KONT-5 (Details in tests/conftest.py): build._zaehle_stillen_ausfall schreibt
# automatisch in die Ausfall-Akte. Das Ziel wird auf einen Wegwerf-Ordner mit
# Test-Akten umgelenkt, damit die versionierte Datei NIE gelesen/beschrieben
# wird — auch beim Standalone-Lauf `python tests/test_build.py` (ohne conftest).
# Ist KS_BEFUNDE_DIR schon (von conftest) gesetzt, wird er uebernommen, nicht
# ueberschrieben; die befunde-Modulglobale werden an denselben Ort gebunden, damit
# In-Prozess- und Subprozess-Weg (test_r erbt die Env) uebereinstimmen.
import befunde  # noqa: E402
if not os.environ.get("KS_BEFUNDE_DIR"):
    _tmp = tempfile.mkdtemp(prefix="build_befunde_")
    (Path(_tmp) / "MEMO_Pruefer-Ausfaelle.md").write_text(
        "## Die bekannten Fehlerbilder\n\n**A · Test**\n\n## Die Reihe\n\n"
        "| Datum | Set | Modell | Bild | Grund |\n|---|---|---|---|---|\n", encoding="utf-8")
    (Path(_tmp) / "MEMO_Bau-Fehlerbilder.md").write_text(
        "## 1 · Test\n",
        encoding="utf-8")
    os.environ["KS_BEFUNDE_DIR"] = _tmp
_BEF_DIR = Path(os.environ["KS_BEFUNDE_DIR"])
befunde.REPO = _BEF_DIR
befunde.AUSFALL = _BEF_DIR / "MEMO_Pruefer-Ausfaelle.md"
befunde.FEHLERBILDER = _BEF_DIR / "MEMO_Bau-Fehlerbilder.md"
befunde.AUSFALL_ARCHIV = _BEF_DIR / "ARCHIV_Pruefer-Ausfaelle.md"


def _envelope(files):
    """Baut einen rohen Modell-Output mit den Markern um das files-JSON."""
    inner = json.dumps({"files": files})
    return "Ich baue jetzt.\n%s\n%s\n%s\nfertig." % (
        build.BUILD_BEGIN, inner, build.BUILD_END)


# Zaehler der ECHTEN Adapter-Aufrufe (= "wurde das Modell ueberhaupt gestartet?").
# Wird von _run_build vor jedem Lauf zurueckgesetzt.
ADAPTER_CALLS = []


def _run_build(fake_result, files_present_out_dir=None, cli="opencode",
               model="openai/gpt-6.1-sol", extra_task="Baue eine Datei.",
               extra_args=None, stderr=None):
    # W3/S3.2 (2026-08-06): der Modellname wird jetzt VOR dem Lauf gegen die echte
    # Zugangsliste und Bau-Freigabe geprueft. Die Attrappe nutzt einen echten
    # freigegebenen Namen; der Adapter selbst bleibt gestubbt, es laeuft
    # weiterhin KEIN Modell.
    """cmd_build mit gemocktem run_adapter; (exit, report_or_None, out_dir) zurueck.

    fake_result = das Dict, das run_adapter zurueckgeben soll, oder ein
    aufrufbarer Fremd-CLI-Ersatz, der beim Adapter-Aufruf schreibt und es liefert.
    stderr: optionaler Puffer fuer die Ausgabe des vollstaendigen Bau-Laufs.
    extra_args: optionales Dict zusaetzlicher args-Felder (z.B.
    {"bau_freigabe_override": "Grund"}) — nur Felder, die cmd_build per
    getattr liest; bestehende Aufrufer bleiben unberuehrt.
    Seiteneffekt: ADAPTER_CALLS enthaelt danach einen Eintrag je Adapter-Aufruf.
    """
    orig = build.run_adapter
    del ADAPTER_CALLS[:]

    def fake_run_adapter(cli_, model_, prompt_file, timeout, effort=None, **kw):
        # 4d: auch feste Wuensche reichen ihren Grund durch.
        assert kw.get("wahl_grund") is not None
        # Prompt-Datei existiert real (von cmd_build angelegt)?  Nur pruefen, nicht lesen.
        ADAPTER_CALLS.append((cli_, model_))
        result = fake_result() if callable(fake_result) else fake_result
        return dict(result, cli=cli_, model=model_)

    build.run_adapter = fake_run_adapter
    tf = tempfile.NamedTemporaryFile("w", suffix="_task.txt", delete=False, encoding="utf-8")
    tf.write(extra_task + "\n")
    tf.close()
    out_dir = files_present_out_dir or tempfile.mkdtemp(prefix="build_out_")
    buf = io.StringIO()
    try:
        args = types.SimpleNamespace(cli=cli, model=model, task_file=tf.name,
                                     out_dir=out_dir, effort=None, timeout=5)
        if extra_args:
            for _feld, _wert in extra_args.items():
                setattr(args, _feld, _wert)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(
                stderr if stderr is not None else io.StringIO()):
            code = build.cmd_build(args)
        report = None
        if buf.getvalue().strip():
            try:
                report = json.loads(buf.getvalue())
            except ValueError:
                report = None
        return code, report, out_dir
    finally:
        build.run_adapter = orig
        os.unlink(tf.name)


def _list_files(out_dir):
    found = []
    for root, _dirs, names in os.walk(out_dir):
        for n in names:
            found.append(os.path.relpath(os.path.join(root, n), out_dir))
    return sorted(found)


# --------------------------------------------------------------------------- #
def test_a_valid_receipt_reports_path(monkeypatch):
    """(a) gueltige Quittung -> Exit 0, stdout-JSON traegt 'gemeldet', nichts
    geschrieben (build.py schreibt selbst nichts mehr)."""
    raw = _envelope([{"path": "sub/a.py"}])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    gesehen = []
    original = build._cmd_build_inner
    def inner(args, *a, **kw):
        gesehen.append(args.wahl_grund)
        return original(args, *a, **kw)
    monkeypatch.setattr(build, "_cmd_build_inner", inner)
    code, report, out_dir = _run_build(res)
    assert code == 0, code
    from modellkarte import wahl_grund
    from gegencheck import konto
    assert gesehen == [wahl_grund(
        "bauer", "opencode", "openai/gpt-6.1-sol",
        konto("openai/gpt-6.1-sol", cli="opencode"), None,
        freigabe="gepruefter Wunsch", platz=1, gesamt=1, ausgeschlossen=())]
    # build.py schreibt nichts — die Datei liegt NICHT da
    assert not os.path.isfile(os.path.join(out_dir, "sub", "a.py")), \
        "build.py darf selbst keine Datei schreiben"
    assert report["gemeldet"][0]["path"] == "sub/a.py"
    assert "content" not in report["gemeldet"][0]


def test_b_broken_envelope_writes_nothing():
    """(b) kaputtes/fehlendes Envelope -> NICHTS geschrieben, Exit 3."""
    # Marker fehlen komplett
    res = {"adapter_exit": 0, "raw_output": "nur prosa, keine marker",
           "returncode": 0, "error": ""}
    code, report, out_dir = _run_build(res)
    assert code == build.EX_ENVELOPE, code
    assert _list_files(out_dir) == [], _list_files(out_dir)

    # Marker da, aber kaputtes JSON
    raw = "%s\n{files: kaputt}\n%s" % (build.BUILD_BEGIN, build.BUILD_END)
    res2 = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code2, _r2, out_dir2 = _run_build(res2)
    assert code2 == build.EX_ENVELOPE, code2
    assert _list_files(out_dir2) == [], _list_files(out_dir2)

    # Marker + valides JSON, aber leere files-Liste
    raw3 = "%s\n%s\n%s" % (build.BUILD_BEGIN, json.dumps({"files": []}), build.BUILD_END)
    res3 = {"adapter_exit": 0, "raw_output": raw3, "returncode": 0, "error": ""}
    code3, _r3, out_dir3 = _run_build(res3)
    assert code3 == build.EX_ENVELOPE, code3
    assert _list_files(out_dir3) == []


def test_c_path_traversal_rejected():
    """(c) '..'-Traversal bzw. absoluter Pfad -> Exit 5, nichts geschrieben."""
    raw = _envelope([{"path": "../../etc/x", "content": "evil\n"}])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code, _r, out_dir = _run_build(res)
    assert code == build.EX_PATH, code
    assert _list_files(out_dir) == [], _list_files(out_dir)

    # absoluter Pfad (POSIX-Stil und Windows-Stil beide verboten)
    abs_path = "C:\\windows\\x.py" if os.name == "nt" else "/etc/x"
    raw2 = _envelope([{"path": abs_path, "content": "evil\n"}])
    res2 = {"adapter_exit": 0, "raw_output": raw2, "returncode": 0, "error": ""}
    code2, _r2, out_dir2 = _run_build(res2)
    assert code2 == build.EX_PATH, code2
    assert _list_files(out_dir2) == []


def test_d_secret_gate_writes_nothing():
    """(d) cli_adapter Exit 3 (Secret) -> nichts geschrieben, Exit 4 (EX_SECRET)."""
    res = {"adapter_exit": 3, "raw_output": "", "returncode": None,
           "error": "GEHEIMNIS-RIEGEL"}
    code, report, out_dir = _run_build(res)
    assert code == build.EX_SECRET, code
    assert _list_files(out_dir) == [], _list_files(out_dir)
    assert report is None  # kein stdout-JSON-Report bei Secret


def test_d2_adapter_run_error_writes_nothing():
    """cli_adapter Exit != 0 (nicht-Secret) -> Lauf-Fehler, Exit 1, nichts geschrieben."""
    res = {"adapter_exit": 4, "raw_output": "", "returncode": None, "error": "Timeout"}
    code, _r, out_dir = _run_build(res)
    assert code == build.EX_RUN_ERROR, code
    assert _list_files(out_dir) == []


def test_adapter_abbruch_stdout_transportiert_grund_und_beleg(tmp_path, monkeypatch):
    # Akten-Schreiben ist eine separate Systemgrenze; hier zaehlt die JSON-Zeile.
    monkeypatch.setattr(build, "_zaehle_stillen_ausfall", lambda *a, **k: None)
    res = {"adapter_exit": 1, "raw_output": "", "returncode": None,
           "error": "", "abbruch_grund": "still",
           "abbruch_beleg": "still (Abriss, Antwort begonnen)"}
    code, report, out_dir = _run_build(res, files_present_out_dir=str(tmp_path))
    assert code == build.EX_RUN_ERROR
    assert report == {"adapter_exit": 1, "abbruch_grund": "still",
                      "abbruch_beleg": res["abbruch_beleg"],
                      "cli": "opencode", "model": "openai/gpt-6.1-sol"}
    assert _list_files(out_dir) == []


def test_e_multi_file_one_invalid_path():
    """(e) mehrere Pfade in der Quittung, einer mit Traversal -> Exit 5 (Befund
    nach dem Schreiben des Modells; build.py schreibt selbst nichts)."""
    raw = _envelope([
        {"path": "ok1.py"},
        {"path": "sub/ok2.py"},
        {"path": "../escape.py"},  # ungueltig
    ])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code, _r, out_dir = _run_build(res)
    assert code == build.EX_PATH, code
    assert _list_files(out_dir) == [], _list_files(out_dir)


def test_e2_multi_file_all_valid_reported():
    """Positiv-Gegenprobe: alle gueltig -> Exit 0, alle in 'gemeldet', nichts geschrieben."""
    raw = _envelope([
        {"path": "ok1.py"},
        {"path": "sub/ok2.py"},
    ])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code, report, out_dir = _run_build(res)
    assert code == 0, code
    assert _list_files(out_dir) == [], _list_files(out_dir)
    assert len(report["gemeldet"]) == 2
    assert [f["path"] for f in report["gemeldet"]] == ["ok1.py", "sub/ok2.py"]


def test_h_model_returncode_nonzero_writes_nothing():
    """#2: Adapter-Exit 0 aber meta.returncode=1 -> nichts geschrieben, Exit != 0."""
    raw = _envelope([{"path": "ok.py", "content": "print(1)\n"}])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 1, "error": ""}
    code, _r, out_dir = _run_build(res)
    assert code == build.EX_RUN_ERROR, code
    assert _list_files(out_dir) == [], _list_files(out_dir)

    # returncode None (angeblich-ok-Lauf ohne returncode) ist anomal -> ebenfalls Fehler.
    res2 = {"adapter_exit": 0, "raw_output": raw, "returncode": None, "error": ""}
    code2, _r2, out_dir2 = _run_build(res2)
    assert code2 == build.EX_RUN_ERROR, code2
    assert _list_files(out_dir2) == []


def test_i_multiple_envelopes_rejected():
    """#3: zwei vollstaendige Envelopes -> mehrdeutig, abgelehnt, Exit != 0."""
    env1 = _envelope([{"path": "a.py", "content": "print(1)\n"}])
    env2 = _envelope([{"path": "b.py", "content": "print(2)\n"}])
    res = {"adapter_exit": 0, "raw_output": env1 + "\n" + env2,
           "returncode": 0, "error": ""}
    code, _r, out_dir = _run_build(res)
    assert code == build.EX_ENVELOPE, code
    assert _list_files(out_dir) == [], _list_files(out_dir)


@mark.parametrize("anzahl", [2, 3])
def test_i_gleiche_envelopes_zaehlen_als_einer(tmp_path, capsys, anzahl):
    obj = {"files": [{"path": "ok.py"}], "bericht": "Fertig"}
    # Andere Formatierung und Schluesselreihenfolge sind inhaltlich gleich.
    raw = build.BUILD_BEGIN + json.dumps(obj) + build.BUILD_END
    raw += ("\n" + build.BUILD_BEGIN + json.dumps(
        dict(reversed(list(obj.items()))), indent=2) + build.BUILD_END) * (anzahl - 1)
    parsed, err = build._envelope_dict(raw)
    assert parsed == obj and err == ""
    # V7: Log-Zusicherung in den echten Bau-Lauf verlegt, nicht entfernt;
    # der reine Parser darf auch bei mehreren Aufrufern nichts ausgeben.
    assert capsys.readouterr().err == ""
    (tmp_path / "ok.py").write_text("print(1)\n", encoding="utf-8")
    stderr = io.StringIO()
    code, report, _ = _run_build(
        {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""},
        files_present_out_dir=str(tmp_path), stderr=stderr)
    assert code == build.EX_OK
    assert [line for line in stderr.getvalue().splitlines()
            if "gleiche Berichte" in line] == [
                "[build] %d gleiche Berichte — einer gilt" % anzahl]
    assert report["gemeldet"] == [{"path": "ok.py"}]
    assert (tmp_path / "ok.py").read_text(encoding="utf-8") == "print(1)\n"


def test_build_lauf_command_lifecycle_uebernimmt_datei(monkeypatch, tmp_path):
    from test_cli_adapter import _COMMAND_LIFECYCLE, _fix1_claude_lauf

    ziel = tmp_path / "ziel"
    ziel.mkdir()
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    datei = ziel / "ok.py"
    assert not datei.exists()
    bericht = _envelope([{"path": "ok.py"}])

    def bauer():
        # Systemgrenze Fremd-CLI: das Modell schreibt selbst, build quittiert.
        datei.write_text("print(1)\n", encoding="utf-8")
        code, env = _fix1_claude_lauf(
            monkeypatch, adapter, _COMMAND_LIFECYCLE, bericht)
        return {"adapter_exit": code, "raw_output": env["raw_output"],
                "returncode": env["meta"]["returncode"], "error": "",
                "run_status": env["meta"]["run_status"],
                "abbruch_grund": env["meta"]["abbruch_grund"]}

    stderr = io.StringIO()
    code, report, out_dir = _run_build(
        bauer, files_present_out_dir=str(ziel), cli="claude",
        model="claude-sonnet-5-6", stderr=stderr)
    assert code == build.EX_OK, stderr.getvalue()
    assert report["run_status"] == "ok"
    assert report["abbruch_grund"] is None
    assert report["gemeldet"] == [{"path": "ok.py"}]
    assert Path(out_dir, "ok.py").read_text(encoding="utf-8") == "print(1)\n"


def test_build_lauf_gleiche_envelopes_eine_logzeile(tmp_path):
    raw = _envelope([{"path": "ok.py"}])
    (tmp_path / "ok.py").write_text("print(1)\n", encoding="utf-8")
    stderr = io.StringIO()
    code, report, _ = _run_build(
        {"adapter_exit": 0, "raw_output": raw + "\n" + raw,
         "returncode": 0, "error": ""},
        files_present_out_dir=str(tmp_path), stderr=stderr)
    assert code == build.EX_OK
    assert report["gemeldet"] == [{"path": "ok.py"}]
    assert [line for line in stderr.getvalue().splitlines()
            if "gleiche Berichte" in line] == [
                "[build] 2 gleiche Berichte — einer gilt"]


@mark.parametrize("zweiter", [
    {"files": [{"path": "ok.py"}], "bericht": "Anderer Bericht"},
    {"files": [{"path": "anders.py"}], "bericht": "Fertig"},
    {"files": [{"path": "ok.py"}], "bericht": "Fertig", "extra": True},
    "kaputtes JSON", None,
])
def test_i_gleiche_dateien_anderer_bericht_bleibt_mehrdeutig(tmp_path, zweiter):
    obj = {"files": [{"path": "ok.py"}], "bericht": "Fertig"}
    raw = build.BUILD_BEGIN + json.dumps(obj) + build.BUILD_END + build.BUILD_BEGIN
    if zweiter is not None:
        raw += (zweiter if isinstance(zweiter, str) else json.dumps(zweiter))
        raw += build.BUILD_END
    parsed, err = build._envelope_dict(raw)
    assert parsed is None and "mehrdeutig: mehrere Envelopes" in err
    code, report, _ = _run_build(
        {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""},
        files_present_out_dir=str(tmp_path))
    assert code == build.EX_ENVELOPE
    assert report is None
    # V7: Diagnose-Ablage ist erlaubt; keine gemeldete Nutzdatei darf entstehen.
    assert not (tmp_path / "ok.py").exists()
    assert not (tmp_path / "anders.py").exists()


def test_extract_files_unit():
    """Envelope-Extraktion isoliert: gueltig, fehlender Marker, fehlendes Feld."""
    files, err = build.extract_files(_envelope([{"path": "a.py", "content": "x"}]))
    assert err == "" and files[0]["path"] == "a.py"
    f2, e2 = build.extract_files("kein marker")
    assert f2 is None and e2
    f3, e3 = build.extract_files("%s\n%s\n%s" % (
        build.BUILD_BEGIN, json.dumps({"nope": 1}), build.BUILD_END))
    assert f3 is None and "files" in e3


def test_safe_target_unit():
    """Pfad-Sicherheit isoliert."""
    with tempfile.TemporaryDirectory() as d:
        t, e = build.safe_target("sub/a.py", d)
        assert e == "" and t.startswith(os.path.realpath(d))
        _, e2 = build.safe_target("../x", d)
        assert e2
        _, e3 = build.safe_target("/etc/x" if os.name != "nt" else "C:\\x", d)
        assert e3


# --------------------------------------------------------------------------- #
# Hauptordner-Sperre (--out-dir darf nicht im alten Hauptordner 01_Agent liegen)
# --------------------------------------------------------------------------- #

def _valid_result():
    raw = _envelope([{"path": "a.py"}])
    return {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}


def test_j_out_dir_im_hauptordner_blockt_vor_modell_aufruf():
    """(j) --out-dir mit Segment '01_Agent' -> Exit 5, KEIN Adapter-/Modell-Aufruf."""
    base = tempfile.mkdtemp(prefix="build_mf_")
    out_dir = os.path.join(base, "01_Agent")
    os.makedirs(out_dir, exist_ok=True)
    code, report, out_dir = _run_build(_valid_result(), files_present_out_dir=out_dir)
    assert code == build.EX_PATH, code
    # Beweis, dass der Adapter gar nicht erst gestartet wurde (kein bezahlter Lauf):
    assert ADAPTER_CALLS == [], ADAPTER_CALLS
    assert _list_files(out_dir) == [], _list_files(out_dir)
    assert report is None


def test_k_set_worktree_ist_nicht_hauptordner():
    """(k) Praefix-Falle: '01_Agent' + '_set-r' ist ein ANDERES Segment -> nicht geblockt."""
    base = tempfile.mkdtemp(prefix="build_mf_")
    out_dir = os.path.join(base, "01_Agent" + "_set-r")
    os.makedirs(out_dir, exist_ok=True)
    code, report, out_dir = _run_build(_valid_result(), files_present_out_dir=out_dir)
    assert code == 0, code
    assert len(ADAPTER_CALLS) == 1, ADAPTER_CALLS
    assert _list_files(out_dir) == [], _list_files(out_dir)  # build.py schreibt nichts
    assert report["gemeldet"][0]["path"] == "a.py"


def test_l_safe_target_verstoss_nach_modell():
    """(l) SYS-BUILD-ENVELOPE-01: safe_target meldet einen Verstoss fuer einen
    GEMELDETEN Pfad -> Exit 5 (Befund nach dem Schreiben des Modells; build.py
    schreibt selbst nichts). Die alte Variante monkeypatchte is_main_target auf
    den Zielpfad — das wurde in der Schreib-Phase geprueft, die entfallen ist.
    Heute simuliert dieser Test den safe_target-Pfad-Verstoss direkt."""
    orig = build.safe_target

    def fake_safe_target(rel_path, out_dir):
        if str(rel_path) == "a.py":
            return None, "simulierter Pfad-Verstoss"
        return orig(rel_path, out_dir)

    build.safe_target = fake_safe_target
    try:
        code, _r, out_dir = _run_build(_valid_result())
    finally:
        build.safe_target = orig
    assert code == build.EX_PATH, code
    assert _list_files(out_dir) == [], _list_files(out_dir)


def test_m_kern_nicht_ladbar_fail_closed():
    """(m) Hauptordner-Kern nicht importierbar (is_main_target None) -> fail-closed:
    Exit 5, KEIN Adapter-Aufruf, nichts geschrieben."""
    orig = build.is_main_target
    build.is_main_target = None
    try:
        code, _r, out_dir = _run_build(_valid_result())
    finally:
        build.is_main_target = orig
    assert code == build.EX_PATH, code
    assert ADAPTER_CALLS == [], ADAPTER_CALLS
    assert _list_files(out_dir) == [], _list_files(out_dir)


def _run_build_raw_out_dir(out_dir):
    """cmd_build direkt mit einem beliebigen (auch leeren/None) --out-dir.

    Umgeht _run_build, das immer ein echtes Verzeichnis anlegt. Liefert
    (exit_code, stdout_text); ADAPTER_CALLS beweist danach, ob der (bezahlte)
    Modell-Aufruf ueberhaupt startete.
    """
    orig = build.run_adapter
    del ADAPTER_CALLS[:]

    def fake_run_adapter(cli_, model_, prompt_file, timeout, effort=None, **kw):
        ADAPTER_CALLS.append((cli_, model_))
        return dict(_valid_result(), cli=cli_, model=model_)

    build.run_adapter = fake_run_adapter
    tf = tempfile.NamedTemporaryFile("w", suffix="_task.txt", delete=False, encoding="utf-8")
    tf.write("Baue eine Datei.\n")
    tf.close()
    buf = io.StringIO()
    try:
        args = types.SimpleNamespace(cli="opencode", model="zai-coding-plan/glm-5.2", task_file=tf.name,
                                     out_dir=out_dir, effort=None, timeout=5)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = build.cmd_build(args)
        return code, buf.getvalue()
    finally:
        build.run_adapter = orig
        os.unlink(tf.name)


def test_o_leeres_out_dir_blockt_vor_modell_aufruf():
    """Leeres --out-dir -> Exit 5 UND KEIN Adapter-/Modell-Aufruf.

    Path("") waere spaeter still das Arbeitsverzeichnis; der Hauptordner-Kern
    haelt "" fuer unbedenklich -> ohne diesen Riegel liefe der bezahlte Lauf.
    """
    code, out = _run_build_raw_out_dir("")
    assert code == build.EX_PATH, code
    assert ADAPTER_CALLS == [], ADAPTER_CALLS
    assert out.strip() == "", out


def test_o2_out_dir_none_kein_typeerror():
    """Direkter cmd_build-Aufruf mit out_dir=None -> Exit 5 statt roher Exception."""
    code, _out = _run_build_raw_out_dir(None)
    assert code == build.EX_PATH, code
    assert ADAPTER_CALLS == [], ADAPTER_CALLS


def test_o3_out_dir_nur_leerraum():
    """Nur-Leerraum ('   ' / Tab) ist ebenfalls kein gueltiges Ziel -> Exit 5."""
    for value in ("   ", "\t", "\n  "):
        code, _out = _run_build_raw_out_dir(value)
        assert code == build.EX_PATH, (value, code)
        assert ADAPTER_CALLS == [], ADAPTER_CALLS


def test_n_mainfolder_error_unit():
    """Hauptordner-Helfer isoliert: Hauptordner-Pfad meldet, Nachbar-Segment nicht."""
    assert build.mainfolder_error(PROBE_LAUFWERK + "/01_Agent/x", "--out-dir")
    assert build.mainfolder_error(PROBE_LAUFWERK + "/01_Agent" + "_set-r" + "/x", "--out-dir") == ""


# --------------------------------------------------------------------------- #
# SYS-BUILD-ENVELOPE-01 — neue Tests fuer den Schreib-Ende-zu-Ende-Vertrag
# --------------------------------------------------------------------------- #

def test_u_agy_zweig_erreicht_bau_pfad(monkeypatch):
    """--cli agy ist schreibfaehig und erreicht fuer ein Modell ohne Bau-Freigabe
    (Gemini 3.6 Flash, Karte: —) MIT --bau-freigabe-override den Bau-Pfad
    (Adapter gestartet). Der Override ist der dokumentierte, MIT GRUND belegte
    Weg; die Freigabe-Pruefung selbst wird nicht aufgeweicht."""
    import model_registry
    import modellkarte

    model = "agy/gemini-3.6-flash-high"
    eintrag = modellkarte.kategorie_quelle()[("agy", model)]
    assert not ({"bau", "bau-aufsicht"} & eintrag["freigabe"]), eintrag

    # Nur die externe Zugangsliste ersetzen; Namens- und Freigabe-Pruefung bleiben echt.
    monkeypatch.setattr(model_registry, "agy_modelle", lambda **kwargs:
                        ([model], "Test-Zugangsliste"))
    del ADAPTER_CALLS[:]
    raw = _envelope([{"path": "a.py"}])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code, report, out_dir = _run_build(
        res, cli="agy", model=model,
        extra_args={"bau_freigabe_override":
                        "Test-Nachweis: schreibfaehiger agy-Zweig erreicht den Adapter"})
    assert code == 0, code
    assert ADAPTER_CALLS == [("agy", model)], ADAPTER_CALLS
    assert report["gemeldet"][0]["path"] == "a.py"
    assert report["bau_freigabe"] == "—", report
    assert report["bau_freigabe_override"] == "Test-Nachweis: schreibfaehiger agy-Zweig erreicht den Adapter", report
    assert not _list_files(out_dir), _list_files(out_dir)  # build schreibt selbst nichts


def test_u_agy_ohne_baufreigabe_blockt_vor_adapter(monkeypatch):
    """Der agy-Zweig ist schreibfaehig, aber das gewaehlte agy-Modell (Gemini 3.6
    Flash, Karte: —) hat keine Bau-Freigabe: der Freigabe-Riegel bricht
    fail-closed VOR dem Adapter ab — mit dem Exit, den der Block wirklich
    liefert (build.py: Freigabe-Gate -> EX_RUN_ERROR)."""
    import model_registry
    import modellkarte

    model = "agy/gemini-3.6-flash-high"
    eintrag = modellkarte.kategorie_quelle()[("agy", model)]
    assert not ({"bau", "bau-aufsicht"} & eintrag["freigabe"]), eintrag

    # Sonst koennte schon die lebende Namensliste statt des Freigabe-Riegels blocken.
    monkeypatch.setattr(model_registry, "agy_modelle", lambda **kwargs:
                        ([model], "Test-Zugangsliste"))
    del ADAPTER_CALLS[:]
    raw = _envelope([{"path": "a.py"}])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code, report, out_dir = _run_build(res, cli="agy", model=model)
    assert code == build.EX_RUN_ERROR, code
    assert ADAPTER_CALLS == [], ADAPTER_CALLS
    assert report is None
    assert not _list_files(out_dir), _list_files(out_dir)  # build schreibt selbst nichts


def test_u2_nicht_schreibfaehiger_zweig_blockt_weiter():
    """Der Riegel lebt weiter: ein Zweig AUSSERHALB SCHREIBFAEHIGE_CLIS
    bricht VOR dem Modell-Lauf ab (Exit 6), Adapter nie gestartet."""
    del ADAPTER_CALLS[:]
    code, report, _out_dir = _run_build(_valid_result(), cli="codex", model="x")
    assert code == build.EX_UNFAEHIG, code
    assert ADAPTER_CALLS == [], ADAPTER_CALLS  # Adapter nie gestartet
    assert report is None


def test_v_content_in_quittung_wird_ignoriert():
    """Mitgeliefertes 'content' wird ignoriert und NICHTS geschrieben."""
    raw = _envelope([{"path": "a.py", "content": "print('darf nicht geschrieben werden')\n"}])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code, report, out_dir = _run_build(res)
    assert code == 0, code
    assert _list_files(out_dir) == [], _list_files(out_dir)  # nichts geschrieben
    assert report["gemeldet"][0]["path"] == "a.py"
    assert "content" not in report["gemeldet"][0]


def test_w_leere_quittung_exit_3():
    """Leere / fehlende Quittung -> Exit 3, nichts geschrieben."""
    # Marker vorhanden, aber leere files-Liste
    raw = "%s\n%s\n%s" % (build.BUILD_BEGIN, json.dumps({"files": []}), build.BUILD_END)
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code, _r, out_dir = _run_build(res)
    assert code == build.EX_ENVELOPE, code
    assert _list_files(out_dir) == []

    # Gar keine Marker
    res2 = {"adapter_exit": 0, "raw_output": "nur prosa", "returncode": 0, "error": ""}
    code2, _r2, out_dir2 = _run_build(res2)
    assert code2 == build.EX_ENVELOPE, code2
    assert _list_files(out_dir2) == []


def test_w2_quittung_mit_pfaden_exit_0_gemeldet():
    """Quittung mit Pfaden -> Exit 0, stdout-JSON traegt 'gemeldet'."""
    raw = _envelope([{"path": "x.py"}, {"path": "y/z.py"}])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code, report, _out = _run_build(res)
    assert code == 0, code
    assert isinstance(report, dict)
    assert "gemeldet" in report
    assert [f["path"] for f in report["gemeldet"]] == ["x.py", "y/z.py"]


def test_w3_gemeldeter_pfad_ausserhalb_out_dir_exit_5():
    """Gemeldeter Pfad ausserhalb --out-dir -> Exit 5 (Befund)."""
    raw = _envelope([{"path": "../draussen.py"}])
    res = {"adapter_exit": 0, "raw_output": raw, "returncode": 0, "error": ""}
    code, _r, out_dir = _run_build(res)
    assert code == build.EX_PATH, code
    assert _list_files(out_dir) == []


# --------------------------------------------------------------------------- #
# W-NEU-ADAPTER-ZUSTAND-1 Etappe 3 — der Grund darf nicht verworfen werden (A2)
# + Puls-Durchreichung (§6.3). Deterministisch: KEIN echtes Kontingent, KEIN
# echtes Modell — die Attrappen aus tests/fixtures/ ueber die KS_FAKE_CLI-Naht.
# --------------------------------------------------------------------------- #

import adapter_puls  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_p_default_timeout_ist_aus():
    """D1 zieht in build.py nach: keine Zeitgrenze ab Werk (vorher 600)."""
    assert build.DEFAULT_TIMEOUT == 0, build.DEFAULT_TIMEOUT


def test_q_abbruch_grund_steht_in_der_fehlermeldung():
    """A2 (Kern): Adapter-Exit 1 MIT Grund -> der Grund steht woertlich in der
    Meldung des Aufrufers, nicht bloss 'Lauf-Fehler'. Nichts geschrieben.
    (W-KONT-4-INTEG: der Kontingent-Grund hat jetzt den eigenen Exit 7 und
    wird in tests/test_w_kont4_integ.py geprueft; hier bleibt der A2-Vertrag
    mit einem Nicht-Kontingent-Grund belegt.)"""
    res = {"adapter_exit": 1, "raw_output": "", "returncode": None,
           "error": "", "abbruch_grund": "still",
           "abbruch_beleg": 'error.error="... transient hickup"',
           "run_status": "abgebrochen", "zustand": "blockiert"}
    orig = build.run_adapter
    del ADAPTER_CALLS[:]
    build.run_adapter = lambda *a, **kw: dict(res, cli=a[0], model=a[1])
    tf = tempfile.NamedTemporaryFile("w", suffix="_task.txt", delete=False, encoding="utf-8")
    tf.write("Baue.\n")
    tf.close()
    out_dir = tempfile.mkdtemp(prefix="build_grund_")
    err = io.StringIO()
    try:
        args = types.SimpleNamespace(cli="opencode", model="openai/gpt-6.1-sol", task_file=tf.name,
                                     out_dir=out_dir, effort=None, timeout=0)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = build.cmd_build(args)
    finally:
        build.run_adapter = orig
        os.unlink(tf.name)
    text = err.getvalue()
    assert code == build.EX_RUN_ERROR, code
    assert "still" in text, text
    assert "abgebrochen" in text and "blockiert" in text, text
    assert _list_files(out_dir) == [], _list_files(out_dir)


def _fake_adapter_lauf(stdout_text, rc):
    """warte_beobachtet-Naht: liefert (rc, stdout, stderr) ohne echten Prozess."""
    def _fake(argv, puls_datei, on_tick=None, **kw):
        if on_tick is not None:
            on_tick({"zustand": "arbeitet", "bytes_stdout": 0, "bytes_stderr": 12,
                     "ruhe_s": 0.0, "treffer": None})
        return rc, stdout_text, "stderr-rest"
    return _fake


def test_q2_run_adapter_liest_envelope_auch_bei_exit_1():
    """A2 (Mechanik): stdout traegt eine Envelope, der Exit ist 1 -> die
    meta-Felder erreichen den Aufrufer (vorher: bei Exit != 0 gar nicht erst
    gelesen, build.py:195)."""
    envelope = json.dumps({
        "cli": "opencode", "model": "x", "raw_output": "",
        "meta": {"returncode": None, "run_status": "abgebrochen",
                 "abbruch_grund": "kontingent_erschoepft",
                 "abbruch_beleg": "usage limit has been reached",
                 "zustand": "blockiert"}})
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake_adapter_lauf(envelope, 1)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            res = build.run_adapter("opencode", "x", "prompt.txt", 0)
    finally:
        adapter_puls.warte_beobachtet = orig
    assert res["adapter_exit"] == 1, res
    assert res["abbruch_grund"] == "kontingent_erschoepft", res
    assert res["run_status"] == "abgebrochen" and res["zustand"] == "blockiert", res
    assert "kontingent_erschoepft" in adapter_puls.grund_text(res)


def test_q3_ohne_json_bleibt_das_alte_verhalten():
    """Kein JSON auf stdout (Adapter starb vor jeder Ausgabe) -> stderr-Auszug
    wie bisher, kein Absturz, kein neuer Fehlerpfad."""
    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake_adapter_lauf("", 5)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            res = build.run_adapter("opencode", "x", "prompt.txt", 0)
    finally:
        adapter_puls.warte_beobachtet = orig
    assert res["adapter_exit"] == 5 and res["abbruch_grund"] is None, res
    assert res["error"] == "stderr-rest", res


def test_lastsicht_adapter_popen_ein_start_mit_prozessgruppe():
    """W-TESTGATE-LASTSICHT-1: build zaehlt seinen eigenen OS-Start (Adapter-
    Python) genau einmal mit Startspanne; Prozessgruppe bleibt, Windows startet
    seit #3236 E22 zusaetzlich suspendiert im eigenen Job. OS-Grenzen dieses
    Zaehler-Tests sind Attrappen; echte Job-Vererbung prueft test_fremd_test_infra.
    """
    import lastsicht
    import psutil
    from unittest.mock import patch
    alt_stand, alt_reg = lastsicht._stand, lastsicht._atexit_registriert
    lastsicht._stand, lastsicht._atexit_registriert = {}, True
    gesehen = {}

    class _Proc:
        pid = 77

    def popen(argv, **kw):
        gesehen.update(kw, argv=argv)
        return _Proc()

    def fake_warte(argv, puls_datei, on_tick=None, popen_fn=None, kill_fn=None, **kw):
        popen_fn(argv, stdout=subprocess.PIPE)
        return 0, "", ""

    orig_warte, orig_popen = adapter_puls.warte_beobachtet, build.subprocess.Popen
    adapter_puls.warte_beobachtet = fake_warte
    build.subprocess.Popen = popen
    try:
        # _Proc ist KEIN echter OS-Prozess. Seine Nummer nie ans OS geben.
        job = types.SimpleNamespace(zuweisen=lambda pid: None)
        resume = types.SimpleNamespace(resume=lambda: None)
        with (contextlib.redirect_stderr(io.StringIO()),
              patch.object(build, "_bau_job", return_value=job),
              patch.object(build, "_bau_aufraeumen"),
              patch.object(psutil, "Process", return_value=resume)):
            build.run_adapter("opencode", "x", "prompt.txt", 0)
        zus = lastsicht.zusammenfassung()["arten"]
    finally:
        adapter_puls.warte_beobachtet, build.subprocess.Popen = orig_warte, orig_popen
        lastsicht._stand, lastsicht._atexit_registriert = alt_stand, alt_reg
    assert gesehen["argv"][1].endswith("cli_adapter.py")
    assert ("creationflags" in gesehen) or ("start_new_session" in gesehen)
    if os.name == "nt":
        from fenster_messen import CREATE_SUSPENDED
        assert gesehen["creationflags"] & CREATE_SUSPENDED
    assert zus["ks_werkzeug"]["versuche"] == 1 and zus["ks_werkzeug"]["startspanne_anzahl"] == 1


def _fake_cli_umgebung(fixture, fake_args=None):
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = str(_FIXTURES / fixture)
    if fake_args:
        env["KS_FAKE_CLI_ARGS"] = fake_args
    return env


def test_r_e2e_limit_grund_erreicht_die_meldung_des_aufrufers():
    """DER Nachweis (Massstab §6.1, deterministisch): build.py laeuft ueber eine
    Attrappe — echter Subprozess, echter cli_adapter, KEIN echtes Kontingent. In
    der FEHLERMELDUNG DES AUFRUFERS muss der Grund stehen.

    SYS-HERKUNFT-01 E5 (migriert): Die alte Fassung fuhr `fake_cli_limit.py` (die
    das Limit auf STDERR nachspielt) und erwartete `kontingent_erschoepft`. Das
    modelliert die Welt VOR `--format json`, in der der stderr-Wortlisten-Riegel
    das Limit fing. Seit E2 laeuft opencode strukturiert: ein echtes Limit kommt
    als GETYPTES stdout-`error`-Ereignis (429) -> `opencode_strukturierter_fehler`
    -> run_error; der all-stderr-Fake liefert dafuer KEIN stdout-Ereignis mehr
    und (E4-Wurzelfix) sein stderr frischt die Stille-Uhr nicht -> der alte Test
    lief in seinen 120-s-Timeout (Haenger). Neu ueber `fake_cli_error_struct.py`
    (strukturierter 429-stdout-Fehler): kurzer, deterministischer Lauf, der Grund
    ist jetzt `opencode_strukturierter_fehler`. Der stderr-Limit-Weg bleibt fuer
    den NOTBETRIEB (CLI ohne strukturierte Anbindung) korrekt und wird dort
    unveraendert geprueft (test_adapter_puls.py:1646).
    """
    out_dir = tempfile.mkdtemp(prefix="build_e2e_")
    task = os.path.join(out_dir, "task.txt")
    with open(task, "w", encoding="utf-8") as fh:
        fh.write("Baue eine Datei.\n")
    ziel = os.path.join(out_dir, "ziel")
    cp = subprocess.run(
        [sys.executable, str(_REPO / "scripts" / "build.py"),
         "--cli", "opencode", "--model", "dummy/modell",
         "--task-file", task, "--out-dir", ziel],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=_fake_cli_umgebung("fake_cli_error_struct.py"), timeout=120)
    assert cp.returncode == build.EX_RUN_ERROR, (cp.returncode, cp.stderr)
    assert "opencode_strukturierter_fehler" in cp.stderr, cp.stderr
    assert not os.path.isdir(ziel), "Bei einem Zustands-Abbruch wird NICHTS geschrieben"


def test_s_aufrufer_liest_arbeitet_waehrend_des_laufs():
    """§6.3 belegt, nicht behauptet: waehrend der Adapter laeuft, liest der
    AUFRUFENDE Prozess die Puls-Datei mit und meldet `arbeitet`. Der
    Langlaeufer (fake_cli_ruhig) schreibt durchgehend Bytes und wird waehrend
    des Laufs von keinem Riegel getroffen — die Zeile kann also nur waehrend des
    Laufs entstehen.

    SYS-HERKUNFT-01 E5 (migriert, wie die Schwester test_cli_adapter.py:702):
    fuer `--cli opencode` ist stdout der STRUKTURIERTE JSONL-Kanal. Der
    zeilenumbruchlose Punkte-Heartbeat der Attrappe ist dort ein unparsbares
    `unknown`-Ereignis -> das Lauf-ENDE ist nicht sicher auswertbar und der Lauf
    endet fail-closed als run_error (`opencode_unbekanntes_ereignis`), also
    adapter_exit 1. Das beruehrt den §6.3-Nachweis NICHT: kein Riegel feuert
    WAEHREND des Laufs, das unknown faellt erst am Stromende — die `arbeitet`-
    Zeile entsteht davor. Die alte Fassung erwartete adapter_exit 0 ("ok"), die
    E4-Fail-closed-Luecke, die der Schwester-Test schon geschlossen hatte."""
    prompt = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False,
                                         encoding="utf-8")
    prompt.write("Sag etwas.\n")
    prompt.close()
    gesehen = []
    orig_melder = adapter_puls.fortschritt_melder

    def _melder_mit_mitschrift(**kw):
        echt = orig_melder(**kw)

        def _tick(daten):
            if isinstance(daten, dict):
                gesehen.append(daten.get("zustand"))
            echt(daten)
        return _tick

    alt_env = os.environ.get("KS_FAKE_CLI"), os.environ.get("KS_FAKE_CLI_ARGS")
    adapter_puls.fortschritt_melder = _melder_mit_mitschrift
    os.environ["KS_FAKE_CLI"] = str(_FIXTURES / "fake_cli_ruhig.py")
    os.environ["KS_FAKE_CLI_ARGS"] = "--dauer 6"
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            res = build.run_adapter("opencode", "dummy/modell", prompt.name, 0)
    finally:
        adapter_puls.fortschritt_melder = orig_melder
        for name, wert in zip(("KS_FAKE_CLI", "KS_FAKE_CLI_ARGS"), alt_env):
            if wert is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = wert
        os.unlink(prompt.name)
    # Fail-closed am Stromende (der Punkte-Heartbeat ist ein unknown-Ereignis),
    # NICHT ein Riegel waehrend des Laufs -> adapter_exit 1, benannter Grund.
    assert res["adapter_exit"] == 1, res
    assert res["abbruch_grund"] == "opencode_unbekanntes_ereignis", res
    assert res["run_status"] == "run_error", res
    # §6.3 unveraendert: der AUFRUFER hat den Zustand WAEHREND des Laufs gelesen.
    assert "arbeitet" in gesehen, gesehen
    assert "arbeitet" in err.getvalue(), err.getvalue()


def test_t_fortschritt_geht_auf_stderr_nicht_auf_stdout():
    """Die Fortschrittszeile darf stdout nicht beruehren — dort liegt der
    maschinenlesbare JSON-Report."""
    strom = io.StringIO()
    melder = adapter_puls.fortschritt_melder(strom=strom)
    melder({"zustand": "arbeitet", "bytes_stdout": 12400, "bytes_stderr": 0,
            "ruhe_s": 3.0, "treffer": None})
    zeile = strom.getvalue()
    assert "arbeitet" in zeile and "Antwort 12,4 kB" in zeile and "3 s still" in zeile, zeile


# --------------------------------------------------------------------------- #
# SYS-BAUMODELLWAHL-01 Welle A — opt-in --modellwahl: Bau-Modell ueber die
# geteilte Rotation ziehen. Achse (eskalation.kandidaten) gemockt; die ECHTE
# reihum/zieh-Rotation laeuft ueber einen isolierten Vermerk-Store (Env
# KS_PRUEFER_ROTATION). KS_FAKE_CLI umgeht die Modellname-Eingangspruefung
# (die aufgeloesten Attrappen-Namen sind keine echten Registry-Namen) — der
# Adapter selbst bleibt ohnehin gemockt, es laeuft KEIN Modell.
# --------------------------------------------------------------------------- #
import time  # noqa: E402

import eskalation  # noqa: E402
import pruefer_rotation  # noqa: E402


def _auto_karte(src):
    """Freigabe-Karte fuer die Rotations-Tests: JEDES Pool-Modell traegt bau,
    jedes mit EIGENEM Basismodell (= model), sodass die
    Dedupe nichts zusammenfasst. So bleiben die Rotations-/Sperr-/Vorzug-Tests
    von der Freigabe-Schicht unberuehrt; die Freigabe-/Dedupe-Wirkung
    pruefen die dedizierten Tests unten mit einer expliziten `karte`."""
    return {(k["cli"], k["model"]): {"freigabe": frozenset({"bau"}), "basismodell": k["model"]}
            for k in src}


def test_extract_meldung_art_leer_blockiert_und_unbekannt():
    for wert in ("leer", "blockiert", "Leer", 1, None, [], {}):
        roh = build.BUILD_BEGIN + json.dumps({"meldung_art": wert}) + build.BUILD_END
        assert build.extract_meldung_art(roh) == (wert if wert in ("leer", "blockiert") else "")
    for roh in (None, "", "kein Envelope", build.BUILD_BEGIN + "{" + build.BUILD_END,
                build.BUILD_BEGIN + "{}" + build.BUILD_END):
        assert build.extract_meldung_art(roh) == ""


def test_format_instruction_trennt_leer_und_blockiert():
    text = build.format_instruction("out")
    assert '"files": []' in text
    assert '"meldung_art": "leer"' in text
    assert '"meldung_art": "blockiert"' in text
    assert 'Im Zweifel' in text
    assert '"bericht"' in text


def test_exit3_stdout_traegt_meldung_art_und_alt_umschlag_leer_string(monkeypatch, tmp_path, capsys):
    task = tmp_path / "task.txt"
    task.write_text("Prüfe den Auftrag", encoding="utf-8")
    monkeypatch.setattr(build, "sichere_rohausgabe", lambda *a, **k: None)
    monkeypatch.setattr(build, "_arbeitsbaum_hat_geschrieben", lambda *a: ("sauber", "Test"))
    for art in ("leer", "blockiert", None):
        obj = {"files": [], "bericht": "Begründung"}
        if art is not None:
            obj["meldung_art"] = art
        roh = build.BUILD_BEGIN + json.dumps(obj) + build.BUILD_END
        monkeypatch.setattr(build, "run_adapter", lambda *a, **kw:
                            {"adapter_exit": 0, "raw_output": roh, "returncode": 0,
                             "error": "", "cli": "opencode", "model": "openai/gpt-6.1-sol"})
        args = types.SimpleNamespace(cli="opencode", model="openai/gpt-6.1-sol",
                                     task_file=str(task), out_dir=str(tmp_path),
                                     effort=None, timeout=5)
        assert build.cmd_build(args) == build.EX_ENVELOPE
        stdout = json.loads(capsys.readouterr().out)
        assert stdout["gemeldet"] == [] and stdout["meldung"] == "Begründung"
        assert stdout["meldung_art"] == (art if art is not None else "")


def _run_modellwahl_build(pool, store_path, kandidaten_fn=None, karte=None,
                          *, felder=None, mitschnitt=None, adapter_ergebnis=None,
                          modellwahl="bauer", model=None):
    """cmd_build mit --modellwahl bauer. (exit_code, gewaehltes (cli,model)|None).

    Nur-Schluesselwort-Erweiterung (W-KONT-GRAPH-S2-BAU-1): `felder` = Dict
    zusaetzlicher args-Felder (z.B. bau_ausschluss, wahl_bericht); `mitschnitt` =
    Dict, das stdout/stderr aufnimmt; `adapter_ergebnis` = Rueckgabe-Dict der
    Adapter-Attrappe statt des gueltigen; `modellwahl`/`model` fuer den festen Weg.

    pool = Liste von kandidaten-Dicts (cli/model/rang_gesperrt); kandidaten_fn
    ueberschreibt den Pool dynamisch (fuer Mehr-Lauf-Rotation ueber denselben
    Store nicht noetig — der Vermerk in store_path traegt den Zustand).
    karte = explizite Freigabe-Karte {(cli,model): {freigabe, basismodell}};
    None => _auto_karte (alle geeignet, je eigenes Basismodell)."""
    import modellkarte
    from unittest.mock import patch
    wahl_patch = contextlib.ExitStack()
    orig_kand = eskalation.kandidaten
    orig_adapter = build.run_adapter
    orig_karte = build._bau_karte
    del ADAPTER_CALLS[:]
    alt_rot = os.environ.get(pruefer_rotation.SPEICHER_ENV)
    alt_fake = os.environ.get("KS_FAKE_CLI")

    def fake_kandidaten(rolle, *a, **kw):
        assert rolle == "bauer", rolle
        # #6084/6a: Die Kandidaten-Naht liefert den wirksamen Rang mit.
        return [dict(k, familie="Test", konto=k["model"],
                     rang_sperre=pruefer_rotation.sperr_rang(k["model"], kw["_sperren"]))
                for k in (kandidaten_fn() if kandidaten_fn else pool)]

    def fake_run_adapter(cli_, model_, prompt_file, timeout, effort=None, **kw):
        ADAPTER_CALLS.append((cli_, model_))
        return dict(adapter_ergebnis if adapter_ergebnis is not None else _valid_result(),
                    cli=cli_, model=model_)

    effektiv_karte = karte if karte is not None else _auto_karte(
        kandidaten_fn() if kandidaten_fn else pool)

    eskalation.kandidaten = fake_kandidaten
    build.run_adapter = fake_run_adapter
    build._bau_karte = lambda melder=None: effektiv_karte
    os.environ[pruefer_rotation.SPEICHER_ENV] = store_path
    os.environ["KS_FAKE_CLI"] = "1"  # nur die Modellname-Eingangspruefung umgehen
    tf = tempfile.NamedTemporaryFile("w", suffix="_task.txt", delete=False, encoding="utf-8")
    tf.write("Baue eine Datei.\n")
    tf.close()
    out_dir = tempfile.mkdtemp(prefix="build_mw_")
    try:
        wahl_patch.enter_context(patch.object(modellkarte, "kategorie_quelle", lambda: effektiv_karte))
        # Die Testordnung ersetzt nur die Modellordnung, nicht den Kontoschutz.
        wahl_patch.enter_context(patch.object(pruefer_rotation, "sortiere",
            lambda roh, **kw: sorted(roh, key=lambda k: k["rang_sperre"])))
        # Der Snapshot traegt Sperren, nicht mehr ein Rang-Feld der Attrappe.
        for k in pool:
            if k.get("rang_gesperrt"):
                pruefer_rotation.merke_sperre(k["model"], grund="Test", beleg="Test")
        args = types.SimpleNamespace(cli="opencode" if model else None, model=model,
                                     modellwahl=modellwahl,
                                     task_file=tf.name, out_dir=out_dir,
                                     effort=None, timeout=5)
        for _feld, _wert in (felder or {}).items():
            setattr(args, _feld, _wert)
        ausgabe, fehler = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(fehler):
            code = build.cmd_build(args)
        if mitschnitt is not None:
            mitschnitt["stdout"], mitschnitt["stderr"] = ausgabe.getvalue(), fehler.getvalue()
    finally:
        wahl_patch.close()
        eskalation.kandidaten = orig_kand
        build.run_adapter = orig_adapter
        build._bau_karte = orig_karte
        for name, wert in ((pruefer_rotation.SPEICHER_ENV, alt_rot),
                           ("KS_FAKE_CLI", alt_fake)):
            if wert is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = wert
        os.unlink(tf.name)
    return code, (ADAPTER_CALLS[-1] if ADAPTER_CALLS else None)


def test_x_modellwahl_rotiert_ueber_mehrere_modelle_inkl_claude():
    """6a: gleicher Stand bleibt stabil; keine Drehung durch den Vermerk.

    Beide Programme bleiben explizit waehlbar, kein Claude-/Fremd-Ausschluss.
    """
    pool = [
        {"cli": "opencode", "model": "opencode/m-a", "rang_gesperrt": 0},
        {"cli": "claude",   "model": "claude/c-b",   "rang_gesperrt": 0},
        {"cli": "opencode", "model": "opencode/m-c", "rang_gesperrt": 0},
        {"cli": "claude",   "model": "claude/c-d",   "rang_gesperrt": 0},
    ]
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store_"), "rot.json")
    gewaehlt = []
    for _ in range(6):
        code, chosen = _run_modellwahl_build(pool, store)
        assert code == 0, code
        gewaehlt.append(chosen)
    assert gewaehlt == [("opencode", "opencode/m-a")] * 6
    # Alle Zugaenge bleiben bei passendem Wunsch im Pool, trotz fehlender Rotation.
    for k in pool:
        code, chosen = _run_modellwahl_build(pool, store, kandidaten_fn=lambda k=k: [k])
        assert code == 0 and chosen == (k["cli"], k["model"])


def test_x2_kein_cli_vorzug_claude_kann_zuerst_kommen():
    """Kein cli-Vorzug: steht claude in der kandidaten-Ordnung vorn, wird claude
    zuerst gewaehlt — die eingespeiste Testordnung ersetzt hier den Sortierer."""
    pool = [
        {"cli": "claude",   "model": "claude/c-b",   "rang_gesperrt": 0},
        {"cli": "opencode", "model": "opencode/m-a", "rang_gesperrt": 0},
    ]
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store2_"), "rot.json")
    code, chosen = _run_modellwahl_build(pool, store)
    assert code == 0, code
    assert chosen == ("claude", "claude/c-b"), chosen


def test_x3_gesperrtes_konto_wird_uebersprungen():
    """Ein rang_gesperrt==1-Konto wird uebersprungen, auch wenn es vorn steht —
    das erste FREIE der gemeinsamen Ordnung gewinnt."""
    pool = [
        {"cli": "opencode", "model": "opencode/gesperrt", "rang_gesperrt": 1},
        {"cli": "claude",   "model": "claude/frei",       "rang_gesperrt": 0},
    ]
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store3_"), "rot.json")
    code, chosen = _run_modellwahl_build(pool, store)
    assert code == 0, code
    assert chosen == ("claude", "claude/frei"), chosen


def test_x4_alles_gesperrt_fail_closed_kein_adapter():
    """#6084 W-MW-12c: reine Merker stellen hinten an, sperren aber nicht."""
    pool = [
        {"cli": "opencode", "model": "opencode/a", "rang_gesperrt": 1},
        {"cli": "claude",   "model": "claude/b",   "rang_gesperrt": 1},
    ]
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store4_"), "rot.json")
    code, chosen = _run_modellwahl_build(pool, store)
    assert code == 0, code
    assert chosen in {(k["cli"], k["model"]) for k in pool}, chosen


def test_x5_nichts_schreibfaehig_fail_closed():
    """Achse liefert nichts Schreibfaehiges (nur ein Zweig ausserhalb
    SCHREIBFAEHIGE_CLIS) -> Pool leer -> fail-closed, kein run_adapter-Aufruf.
    (agy ist seit W-KONT-4-INTEG schreibfaehig; der Riegel wird von 'codex'
    getragen.)"""
    pool = [{"cli": "codex", "model": "codex/x", "rang_gesperrt": 0}]
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store5_"), "rot.json")
    code, chosen = _run_modellwahl_build(pool, store)
    assert code == build.EX_RUN_ERROR, code
    assert chosen is None, chosen


def test_x6_modellwahl_und_model_schliessen_sich_aus_exit_2():
    """--modellwahl + --model zusammen -> argparse-Usage-Fehler Exit 2."""
    tf = tempfile.NamedTemporaryFile("w", suffix="_task.txt", delete=False, encoding="utf-8")
    tf.write("Baue.\n")
    tf.close()
    out_dir = tempfile.mkdtemp(prefix="mw_ex_")
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                build.main(["--cli", "opencode", "--model", "zai-coding-plan/glm-5.2",
                            "--modellwahl", "bauer", "--task-file", tf.name,
                            "--out-dir", out_dir])
                raise AssertionError("SystemExit(2) erwartet")
            except SystemExit as exc:
                assert exc.code == 2, exc.code
    finally:
        os.unlink(tf.name)


def test_x7_vermerk_trennung_stoert_pruefer_schluessel_nicht():
    """Vermerk-Namensraum-Trennung: zieh("bauer",…) schreibt nur den "bauer"-
    Schluessel; ein zuvor gesetzter Pruefer-Schluessel + der gesperrt-Block
    bleiben unveraendert (belegt _schreibe :369-374)."""
    store_dir = tempfile.mkdtemp(prefix="mw_store7_")
    store = os.path.join(store_dir, "rot.json")
    vorher = {
        "schema": pruefer_rotation.SCHEMA,
        "achse": pruefer_rotation.ACHSE_KONTO,
        "zuletzt": {"pruefer-native-x": ["openai/gpt-5.6-sol"]},
        "gesperrt": {"opencode-go": {"bis": time.time() + 3600,
                                     "grund": "test", "beleg": "test"}},
    }
    with open(store, "w", encoding="utf-8") as fh:
        json.dump(vorher, fh)
    pool = [{"cli": "opencode", "model": "opencode/m-a", "rang_gesperrt": 0}]
    code, chosen = _run_modellwahl_build(pool, store)
    assert code == 0, code
    nach = pruefer_rotation.lies(store)
    assert nach.get("pruefer-native-x") == ["openai/gpt-5.6-sol"], nach  # fremder Schluessel unberuehrt
    assert "bauer" in nach, nach                                          # eigener Schluessel dazu
    assert "opencode-go" in pruefer_rotation.lies_sperren(store)          # gesperrt-Block erhalten


def test_x8_ohne_modellwahl_ohne_cli_model_fail_closed():
    """Fester Weg ohne --cli/--model -> benannter fail-closed (EX_RUN_ERROR),
    kein run_adapter-Aufruf. Rueckwaerts-Kompat: die Pflicht wanderte aus dem
    Argparse in cmd_build."""
    del ADAPTER_CALLS[:]
    orig = build.run_adapter
    build.run_adapter = lambda *a, **kw: ADAPTER_CALLS.append(a[:2]) or _valid_result()
    try:
        args = types.SimpleNamespace(cli=None, model=None, modellwahl=None,
                                     task_file="x", out_dir=tempfile.mkdtemp(),
                                     effort=None, timeout=5)
        with contextlib.redirect_stderr(io.StringIO()):
            code = build.cmd_build(args)
    finally:
        build.run_adapter = orig
    assert code == build.EX_RUN_ERROR, code
    assert ADAPTER_CALLS == [], ADAPTER_CALLS


# --------------------------------------------------------------------------- #
# SYS-MODELLEINSATZ-01 W3 — Freigabe-Filter + Basismodell-Dedupe:
# nur Modelle mit bau oder bau-aufsicht, pro Basismodell ein Zugang.
# --------------------------------------------------------------------------- #

def test_x9_nur_bau_freigegebene_werden_gezogen():
    """6a: NUR bau/bau-aufsicht; wiederholt stabil, bei Ausschluss Ersatz.

    Ein nicht freigegebenes Modell kommt auch als Ersatz nie dran.
    """
    pool = [
        {"cli": "opencode", "model": "opencode/ja1",   "rang_gesperrt": 0},
        {"cli": "claude",   "model": "claude/ja2",     "rang_gesperrt": 0},
        {"cli": "opencode", "model": "opencode/nein1", "rang_gesperrt": 0},
        {"cli": "claude",   "model": "claude/nein2",   "rang_gesperrt": 0},
    ]
    karte = {
        ("opencode", "opencode/ja1"):   {"freigabe": frozenset({"bau"}), "basismodell": "JA1"},
        ("claude",   "claude/ja2"):     {"freigabe": frozenset({"bau-aufsicht"}), "basismodell": "JA2"},
        ("opencode", "opencode/nein1"): {"freigabe": frozenset({"pruefung"}), "basismodell": "NEIN1"},
        ("claude",   "claude/nein2"):   {"freigabe": frozenset(), "basismodell": "NEIN2"},
    }
    geeignet = {("opencode", "opencode/ja1"), ("claude", "claude/ja2")}
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store9_"), "rot.json")
    gewaehlt = []
    for _ in range(8):
        code, chosen = _run_modellwahl_build(pool, store, karte=karte)
        assert code == 0, code
        gewaehlt.append(chosen)
    assert all(c in geeignet for c in gewaehlt), gewaehlt        # NIE ein —-Modell
    assert gewaehlt == [("opencode", "opencode/ja1")] * 8  # 6a: stabil, kein Reihum
    code, chosen = _run_modellwahl_build(pool, store, karte=karte,
        felder={"bau_ausschluss": "modell=opencode:opencode/ja1"})
    assert code == 0 and chosen == ("claude", "claude/ja2")  # Ersatz bleibt erlaubt


def test_x10_basismodell_dedupe_kein_modell_doppelt():
    """(b) Zwei Abrufnamen desselben Basismodells -> nur EINER im Pool (der erste
    in der Ordnung). Wiederholte Wahl bleibt stabil; Basis-Ausschluss erfasst beide."""
    pool = [
        {"cli": "opencode", "model": "opencode/kimi-a", "rang_gesperrt": 0},
        {"cli": "opencode", "model": "opencode/kimi-b", "rang_gesperrt": 0},  # gleiches Basismodell
        {"cli": "claude",   "model": "claude/other",    "rang_gesperrt": 0},
    ]
    karte = {
        ("opencode", "opencode/kimi-a"): {"freigabe": frozenset({"bau"}), "basismodell": "KIMI K3"},
        ("opencode", "opencode/kimi-b"): {"freigabe": frozenset({"bau"}), "basismodell": "KIMI K3"},
        ("claude",   "claude/other"):    {"freigabe": frozenset({"bau"}), "basismodell": "OTHER"},
    }
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store10_"), "rot.json")
    gewaehlt = []
    for _ in range(8):
        code, chosen = _run_modellwahl_build(pool, store, karte=karte)
        assert code == 0, code
        gewaehlt.append(chosen)
    # kimi-b (der zweite Zugang desselben Modells) taucht NIE auf.
    assert ("opencode", "opencode/kimi-b") not in gewaehlt, gewaehlt
    # 6a: kein Reihum. Beide Zugaenge der ausgeschlossenen Basis fallen weg.
    assert gewaehlt == [("opencode", "opencode/kimi-a")] * 8
    code, chosen = _run_modellwahl_build(pool, store, karte=karte,
        felder={"bau_ausschluss": "modell=opencode:opencode/kimi-a"})
    assert code == 0 and chosen == ("claude", "claude/other")


def test_x11_menge_enthaelt_claude_UND_fremd_nicht_claude_only():
    """(c) Die Bau-Freigabe-Menge enthaelt Claude UND Fremd-Modelle;
    bei gleichem Stand bleibt der Kopf stabil, bei Basis-Ausschluss kommt Fremd."""
    pool = [
        {"cli": "claude",   "model": "claude/opus",   "rang_gesperrt": 0},
        {"cli": "opencode", "model": "opencode/kimi", "rang_gesperrt": 0},
        {"cli": "opencode", "model": "opencode/glm",  "rang_gesperrt": 0},
    ]
    karte = {
        ("claude",   "claude/opus"):   {"freigabe": frozenset({"bau"}), "basismodell": "Claude Opus 5.5"},
        ("opencode", "opencode/kimi"): {"freigabe": frozenset({"bau-aufsicht"}), "basismodell": "Kimi for Coding"},
        ("opencode", "opencode/glm"):  {"freigabe": frozenset({"bau-aufsicht"}), "basismodell": "GLM-5.3 Flash"},
    }
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store11_"), "rot.json")
    clis = set()
    for _ in range(9):
        code, chosen = _run_modellwahl_build(pool, store, karte=karte)
        assert code == 0, code
        clis.add(chosen[0])
    assert "claude" in clis, clis          # Claude ist Teil der Menge
    assert clis == {"claude"}  # 6a: bau vor bau-aufsicht, kein Reihum.
    code, chosen = _run_modellwahl_build(pool, store, karte=karte,
        felder={"bau_ausschluss": "modell=claude:claude/opus"})
    assert code == 0 and chosen[0] == "opencode"  # Fremd bleibt als Ersatz im Pool


def test_x12_nichts_bau_freigegeben_fail_closed_kein_adapter():
    """(d-Erweiterung) Pool schreibfaehig + frei, aber NICHTS bau-freigegeben
    -> EX_RUN_ERROR, KEIN run_adapter-Aufruf (fail-closed Richtung 'nicht bauen',
    kein Griff auf ein festes/Claude-Modell)."""
    pool = [
        {"cli": "opencode", "model": "opencode/a", "rang_gesperrt": 0},
        {"cli": "claude",   "model": "claude/b",   "rang_gesperrt": 0},
    ]
    karte = {
        ("opencode", "opencode/a"): {"freigabe": frozenset(), "basismodell": "A"},
        ("claude",   "claude/b"):   {"freigabe": frozenset({"recon"}), "basismodell": "B"},
    }
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store12_"), "rot.json")
    code, chosen = _run_modellwahl_build(pool, store, karte=karte)
    assert code == build.EX_RUN_ERROR, code
    assert chosen is None, chosen  # run_adapter nie gerufen


def test_x13_geeigneter_aber_gesperrter_zugang_dann_None():
    """#6084 W-MW-12c: der einzige freigegebene Zugang bleibt letzter Ausweg."""
    pool = [
        {"cli": "opencode", "model": "opencode/ja-gesperrt", "rang_gesperrt": 1},
        {"cli": "claude",   "model": "claude/nein",          "rang_gesperrt": 0},
    ]
    karte = {
        ("opencode", "opencode/ja-gesperrt"): {"freigabe": frozenset({"bau"}), "basismodell": "JA"},
        ("claude",   "claude/nein"):          {"freigabe": frozenset(), "basismodell": "NEIN"},
    }
    store = os.path.join(tempfile.mkdtemp(prefix="mw_store13_"), "rot.json")
    code, chosen = _run_modellwahl_build(pool, store, karte=karte)
    # #6084 W-MW-12c: einziger freigegebener Zugang bleibt letzter Ausweg.
    assert code == 0, code
    assert chosen == ("opencode", "opencode/ja-gesperrt"), chosen


def test_x14_bau_karte_liest_echte_handliste_nicht_claude_only():
    """Belegt gegen die ECHTE REFERENZ (kein Mock): build._bau_karte liest
    die Handliste, die Bau-Freigabe-Menge enthaelt Claude UND Fremd-Modelle. Das ist
    der Datengrund fuer den Kern-Fix — ohne diese Zeile koennte die Handliste
    still zu Claude-only verrutschen und der Rotations-Test (gemockt) merkte es
    nicht."""
    karte = build._bau_karte()
    geeignet = [(cli, model, v["basismodell"])
                # #5536: das gemeinsame Praedikat nimmt nur Freigabe-Tokens.
                for (cli, model), v in karte.items() if build.hat_bau_freigabe(v["freigabe"])]
    assert geeignet, "keine Bau-Modelle in der Handliste"
    basismodelle = {b for _c, _m, b in geeignet}
    # Mind. ein Nicht-Claude-Basismodell (Fremd) UND mind. ein Claude.
    claude = {b for _c, _m, b in geeignet if b.startswith("Claude")}
    fremd = basismodelle - claude
    assert claude, ("Claude fehlt in Bau-Menge", basismodelle)
    assert fremd, ("nur Claude in Bau-Menge (Claude-only = der NO-GO)", basismodelle)


def test_x15_ohne_modellwahl_ohne_cli_model_via_main_ist_usage_exit_2():
    """Exit-Code-Vertrag (docs/tech/scripts/9_build.md, Abschnitt 9): fehlen im festen Weg (ohne
    --modellwahl) die Pflicht-Args --cli/--model, endet der CLI-Aufruf als
    argparse-Usage-Fehler mit Exit 2 — NICHT als Lauf-Fehler Exit 1. Regression:
    seit --cli/--model optional wurden (fuer --modellwahl), fiel dieser Fall auf
    EX_RUN_ERROR (1)."""
    tf = tempfile.NamedTemporaryFile("w", suffix="_task.txt", delete=False, encoding="utf-8")
    tf.write("Baue.\n")
    tf.close()
    out_dir = tempfile.mkdtemp(prefix="mw_usage_")
    try:
        # (a) weder --cli noch --model
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                build.main(["--task-file", tf.name, "--out-dir", out_dir])
                raise AssertionError("SystemExit(2) erwartet (a)")
            except SystemExit as exc:
                assert exc.code == 2, exc.code
        # (b) nur --cli, --model fehlt
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                build.main(["--cli", "opencode", "--task-file", tf.name,
                            "--out-dir", out_dir])
                raise AssertionError("SystemExit(2) erwartet (b)")
            except SystemExit as exc:
                assert exc.code == 2, exc.code
    finally:
        os.unlink(tf.name)


def test_x16_modellkarte_drift_wird_benannt_abgefangen_kein_traceback():
    """Nebenfund: ein ModellkarteError (Daten-Drift Handliste<->Registry) beim
    Aufloesen des Bau-Modells schlug bisher als ROHER Traceback aus cmd_build
    durch. Jetzt benannt + fail-closed: EX_RUN_ERROR, KEIN run_adapter-Aufruf,
    klare Meldung mit dem Ausnahme-Typ."""
    import modellkarte  # noqa: PLC0415
    orig_karte = modellkarte.kategorie_quelle
    orig_adapter = build.run_adapter
    del ADAPTER_CALLS[:]

    def kaputte_karte(melder=None):
        raise modellkarte.ModellkarteError(
            "Daten-Drift: basismodell 'X' fehlt in Tabelle A")

    modellkarte.kategorie_quelle = kaputte_karte
    build.run_adapter = lambda *a, **kw: ADAPTER_CALLS.append(a[:2]) or _valid_result()
    buf = io.StringIO()
    try:
        args = types.SimpleNamespace(cli=None, model=None, modellwahl="bauer",
                                     task_file="x", out_dir=tempfile.mkdtemp(),
                                     effort=None, timeout=5)
        with contextlib.redirect_stderr(buf):
            code = build.cmd_build(args)
    finally:
        modellkarte.kategorie_quelle = orig_karte
        build.run_adapter = orig_adapter
    assert code == build.EX_RUN_ERROR, code
    assert ADAPTER_CALLS == [], ADAPTER_CALLS          # kein Modell-Lauf
    text = buf.getvalue()
    assert "ModellkarteError" in text and "fail-closed" in text, text


def test_w3_fester_weg_freigabe_override_und_fake_cli(tmp_path, monkeypatch):
    task = tmp_path / "task.txt"
    task.write_text("Bauen.", encoding="utf-8")
    calls = []
    monkeypatch.setattr(build, "run_adapter", lambda *a, **kw: (
        calls.append(a[:2]) or _valid_result()))
    args = types.SimpleNamespace(cli="claude", model="claude-opus-4-8",
                                 out_dir=str(tmp_path), task_file=str(task),
                                 effort=None, timeout=0)
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    fehler = io.StringIO()
    with contextlib.redirect_stderr(fehler):
        assert build.cmd_build(args) == build.EX_RUN_ERROR
    assert not calls and "Karte: '—'" in fehler.getvalue()
    assert "--bau-freigabe-override" in fehler.getvalue()

    args.bau_freigabe_override = "Hans genehmigt diesen Lauf"
    fehler, ausgabe = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(fehler), contextlib.redirect_stdout(ausgabe):
        assert build.cmd_build(args) == 0
    assert calls == [("claude", "claude-opus-4-8")]
    assert "BAU-FREIGABE-OVERRIDE" in fehler.getvalue()
    report = json.loads(ausgabe.getvalue())
    assert report["bau_freigabe_override"] == "Hans genehmigt diesen Lauf"
    assert report["bau_freigabe"] == "—"

    for leer in ("", " \t "):
        args.bau_freigabe_override = leer
        with contextlib.redirect_stderr(io.StringIO()):
            assert build.cmd_build(args) == build.EX_RUN_ERROR
    assert len(calls) == 1

    args.bau_freigabe_override = None
    monkeypatch.setenv("KS_FAKE_CLI", "fixture")
    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        assert build.cmd_build(args) == 0
    assert len(calls) == 2


def test_w3_override_mit_modellwahl_usage_exit_2(tmp_path):
    task = tmp_path / "task.txt"
    task.write_text("Bauen.", encoding="utf-8")
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            build.main(["--modellwahl", "bauer", "--bau-freigabe-override", "weil Hans es will",
                        "--task-file", str(task), "--out-dir", str(tmp_path)])
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError("Usage-Exit 2 erwartet")


# --------------------------------------------------------------------------- #
# W-KONT-5 (SYS-KONTINGENT-ROBUST-01): still endende Laeufe zaehlen automatisch
# eine Roh-Zeile in die Ausfall-Akte (build._zaehle_stillen_ausfall). Der Aufruf
# steht NEBEN _melde_sicherung an den vier terminalen Exit-Pfaden; er aendert den
# Exit-Code NIE (fail-soft). befunde.fuege_ausfall ist hier gemockt (Recorder) —
# die Akten-Form pruefen tests/test_befunde.py. KEIN echter Provider-Lauf.
# --------------------------------------------------------------------------- #

def _run_build_zaehl(res, kontingent=None, recorder_raises=False):
    """_run_build mit gemocktem befunde.fuege_ausfall (Recorder) und — falls
    `kontingent` gesetzt — gemocktem build._ist_kontingent_ende ((ja, grund)).
    Rueckgabe (exit_code, aufrufe): aufrufe = Liste der fuege_ausfall-kwargs."""
    aufrufe = []
    orig_fuege = befunde.fuege_ausfall
    orig_kont = build._ist_kontingent_ende

    def fake_fuege(**kw):
        aufrufe.append(kw)
        if recorder_raises:
            raise RuntimeError("simulierter Schreibfehler (fail-soft)")
        return 0

    befunde.fuege_ausfall = fake_fuege
    if kontingent is not None:
        build._ist_kontingent_ende = lambda r: kontingent
    try:
        code, _report, _out = _run_build(res)
    finally:
        befunde.fuege_ausfall = orig_fuege
        build._ist_kontingent_ende = orig_kont
    return code, aufrufe


def test_z1_kontingent_adapter_exit_zaehlt_und_exit_bleibt():
    """B2, Pfad :1387: adapter_exit=1 + Kontingent-Ende -> EX_KONTINGENT bleibt,
    genau EIN Auto-Eintrag mit Bild '?' und dem woertlichen kgrund."""
    res = {"adapter_exit": 1, "raw_output": "teil-roh", "returncode": None, "error": ""}
    code, aufrufe = _run_build_zaehl(res, kontingent=(True, "limit erreicht"))
    assert code == build.EX_KONTINGENT, code
    assert len(aufrufe) == 1, aufrufe
    assert aufrufe[0]["bild"] == "?", aufrufe[0]
    assert "limit erreicht" in aufrufe[0]["grund"], aufrufe[0]
    assert aufrufe[0]["beleg"].startswith("auto:"), aufrufe[0]


def test_z2_adapter_run_error_zaehlt_und_exit_bleibt():
    """B3, Pfad :1397: adapter_exit!=0 (Nicht-Kontingent) -> EX_RUN_ERROR bleibt,
    ein Auto-Eintrag mit Bild '?' und dem woertlichen Abbruch-Grund."""
    res = {"adapter_exit": 4, "raw_output": "", "returncode": None,
           "error": "", "abbruch_grund": "stiller tod"}
    code, aufrufe = _run_build_zaehl(res, kontingent=(False, ""))
    assert code == build.EX_RUN_ERROR, code
    assert len(aufrufe) == 1, aufrufe
    assert aufrufe[0]["bild"] == "?", aufrufe[0]
    assert "stiller tod" in aufrufe[0]["grund"], aufrufe[0]


def test_z3_kontingent_returncode_zaehlt_und_exit_bleibt():
    """B2, Pfad :1412: adapter_exit=0 aber returncode!=0 + Kontingent -> das
    zweite EX_KONTINGENT-Ende zaehlt ebenfalls (kgrund woertlich)."""
    res = {"adapter_exit": 0, "raw_output": "roh", "returncode": 1, "error": ""}
    code, aufrufe = _run_build_zaehl(res, kontingent=(True, "konto leer"))
    assert code == build.EX_KONTINGENT, code
    assert len(aufrufe) == 1 and aufrufe[0]["bild"] == "?", aufrufe
    assert "konto leer" in aufrufe[0]["grund"], aufrufe[0]


def test_z4_model_returncode_zaehlt_und_exit_bleibt():
    """B3, Pfad :1418: adapter_exit=0, returncode!=0, KEIN Kontingent ->
    EX_RUN_ERROR bleibt; Grund faellt auf strukturierter_fehler_text zurueck."""
    res = {"adapter_exit": 0, "raw_output": "roh", "returncode": 1, "error": "",
           "strukturierter_fehler_text": "strukturierter 429"}
    code, aufrufe = _run_build_zaehl(res, kontingent=(False, ""))
    assert code == build.EX_RUN_ERROR, code
    assert len(aufrufe) == 1 and aufrufe[0]["bild"] == "?", aufrufe
    assert "strukturierter 429" in aufrufe[0]["grund"], aufrufe[0]


def test_z5_fuege_ausfall_fehler_aendert_exit_nicht():
    """Q-B (fail-soft): wirft die Zaehlung eine Ausnahme, bleibt der Lauf-Exit
    UNVERAENDERT — an einem Kontingent- UND an einem Run-Error-Pfad geprueft."""
    res_kont = {"adapter_exit": 1, "raw_output": "roh", "returncode": None, "error": ""}
    code_k, aufrufe_k = _run_build_zaehl(res_kont, kontingent=(True, "x"), recorder_raises=True)
    assert code_k == build.EX_KONTINGENT, code_k
    assert len(aufrufe_k) == 1, aufrufe_k  # Aufruf kam, Fehler wurde geschluckt

    res_run = {"adapter_exit": 4, "raw_output": "", "returncode": None,
               "error": "", "abbruch_grund": "boom"}
    code_r, _ = _run_build_zaehl(res_run, kontingent=(False, ""), recorder_raises=True)
    assert code_r == build.EX_RUN_ERROR, code_r


# W-BUILD-AUSFALL: Adapter-Fake schreibt gegebenenfalls in ein isoliertes git-Repo.
def _ausfall_lauf(tmp_path, monkeypatch, res, schreiben=False, vorher=False, konto=False):
    tmp_path.mkdir(parents=True, exist_ok=True)
    repo = tmp_path / "ziel"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    if vorher:
        (repo / "alt.txt").write_text("schon offen", encoding="utf-8")
    task = tmp_path / "auftrag.txt"
    task.write_text("Baue.", encoding="utf-8")
    aufrufe = []
    monkeypatch.setattr(build, "run_adapter", lambda *a, **kw: (
        (repo / "neu.txt").write_text("gebaut", encoding="utf-8") if schreiben else None,
        res)[1])
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: aufrufe.append(kw) or 0)
    monkeypatch.setattr(build, "_ist_kontingent_ende", lambda r: (konto, "konto leer" if konto else ""))
    args = types.SimpleNamespace(cli="opencode", model="openai/gpt-6.1-sol",
                                 task_file=str(task), out_dir=str(repo), effort=None, timeout=0,
                                 set_id="ticket-9004")
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        rc = build.cmd_build(args)
    return rc, aufrufe, err.getvalue()


def test_ausfall_1_2_vorlauf_exits(tmp_path, monkeypatch):
    for n in (2, 5):
        rc, aufrufe, meldung = _ausfall_lauf(tmp_path / str(n), monkeypatch,
            {"adapter_exit": n, "raw_output": "", "returncode": None, "error": "vorlauf"})
        assert rc == 1 and not aufrufe and "vor dem Senden" in meldung


def test_ausfall_3_ohne_unterschied_zaehlt(tmp_path, monkeypatch):
    for n in (1, 4):
        rc, aufrufe, _ = _ausfall_lauf(tmp_path / str(n), monkeypatch,
            {"adapter_exit": n, "raw_output": "", "returncode": None, "error": "fehler"})
        assert rc == 1 and len(aufrufe) == 1


def test_ausfall_4_geschrieben_urteil_statt_zeile(tmp_path, monkeypatch):
    rc, aufrufe, meldung = _ausfall_lauf(tmp_path, monkeypatch,
        {"adapter_exit": 1, "raw_output": "", "returncode": None,
         "abbruch_grund": "claude_unbekanntes_ereignis", "error": ""}, schreiben=True)
    assert rc == 1 and not aufrufe and "python scripts/befunde.py add-ausfall" in meldung
    assert "--beleg" in meldung and "auto:" in meldung and "Ergebnis sichten" in meldung


def test_ausfall_5_offener_altbestand_ist_keine_neue_arbeit(tmp_path, monkeypatch):
    rc, aufrufe, _ = _ausfall_lauf(tmp_path, monkeypatch,
        {"adapter_exit": 1, "raw_output": "", "returncode": None, "error": "kaputt"},
        vorher=True)
    assert rc == 1 and len(aufrufe) == 1


def test_ausfall_14_returncode_konto_leer_mit_arbeit(tmp_path, monkeypatch):
    rc, aufrufe, meldung = _ausfall_lauf(tmp_path, monkeypatch,
        {"adapter_exit": 0, "raw_output": "", "returncode": 1, "error": ""},
        schreiben=True, konto=True)
    assert rc == build.EX_KONTINGENT and not aufrufe and "add-ausfall" in meldung


def test_ausfall_vorher_unlesbar_zaehlt_wie_bisher(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "_git_stand", lambda path: None)
    rc, aufrufe, _ = _ausfall_lauf(tmp_path, monkeypatch,
        {"adapter_exit": 1, "raw_output": "", "returncode": None, "error": "kaputt"},
        schreiben=True)
    assert rc == 1 and len(aufrufe) == 1


# --------------------------------------------------------------------------- #
# W-KONT-GRAPH-S2-BAU-1 — --bau-ausschluss + --wahl-bericht (freiwillig, nur mit
# --modellwahl bauer; ohne die Angaben ist build.py byte-gleich wie vorher).
# --------------------------------------------------------------------------- #

def _kn(cli, model, basis, gesperrt=0):
    return {"cli": cli, "model": model, "rang_gesperrt": gesperrt}, \
           {"freigabe": frozenset({"bau"}), "basismodell": basis}


def _pool_karte(*eintraege):
    """((cli, model, basismodell), ...) -> (pool, karte); alle bau-freigegeben."""
    pool, karte = [], {}
    for cli, model, basis in eintraege:
        k, v = _kn(cli, model, basis)
        pool.append(k)
        karte[(cli, model)] = v
    return pool, karte


def _frischer_store(praefix):
    return os.path.join(tempfile.mkdtemp(prefix=praefix), "rot.json")


def _bericht_pfad():
    return os.path.join(tempfile.mkdtemp(prefix="wahl_bericht_"), "wahl.json")


def _lies_json(pfad):
    with open(pfad, encoding="utf-8") as datei:
        return json.load(datei)


def test_ba1_a_art_modell_nimmt_alle_zugaenge_desselben_basismodells_raus():
    pool, karte = _pool_karte(("opencode", "opencode/x:8b", "X"),
                              ("claude", "claude/x-2", "X"),
                              ("opencode", "opencode/y", "Y"))
    mitschnitt = {}
    code, chosen = _run_modellwahl_build(
        pool, _frischer_store("ba1a_"), karte=karte, mitschnitt=mitschnitt,
        felder={"bau_ausschluss": "modell=opencode:opencode/x:8b"})
    assert code == 0, code
    assert chosen == ("opencode", "opencode/y"), chosen
    assert ADAPTER_CALLS == [("opencode", "opencode/y")], ADAPTER_CALLS
    # 4b: Diagnose aus der Wahl statt aus dem entfernten lokalen Filter.
    assert "Ausschluss Art=modell opencode / opencode/x:8b" in mitschnitt["stderr"]
    assert "Basismodell ausgeschlossen: 2" in mitschnitt["stderr"]


def test_ba1_b_art_konto_nimmt_nur_den_einen_abrufnamen_raus(monkeypatch, tmp_path):
    pool, karte = _pool_karte(("opencode", "opencode/x-1", "X"),
                              ("claude", "claude/x-2", "X"))
    mitschnitt = {}
    code, chosen = _run_modellwahl_build(
        pool, _frischer_store("ba1b_"), karte=karte, mitschnitt=mitschnitt,
        felder={"bau_ausschluss": "konto=opencode:opencode/x-1"})
    assert code == 0, code
    assert chosen == ("claude", "claude/x-2"), chosen   # anderer Zugang desselben Basismodells bleibt waehlbar
    assert "Ausschluss Art=konto opencode / opencode/x-1" in mitschnitt["stderr"]
    assert "Modell ausgeschlossen: 1" in mitschnitt["stderr"]
    # Gegenprobe: dieselbe Lage mit Art modell laesst nichts frei.
    code2, chosen2 = _run_modellwahl_build(
        pool, _frischer_store("ba1b2_"), karte=karte,
        felder={"bau_ausschluss": "modell=opencode:opencode/x-1"})
    assert code2 == build.EX_RUN_ERROR and chosen2 is None, (code2, chosen2)
    # Starter-intern: CLI-ungebundener Name nach demselben Massstab wie
    # _beispiel_start_fehler(), nicht das ganze Basismodell ausschliessen.
    monkeypatch.setattr(build, "_parse_bau_ausschluss",
                        lambda text: ("konto", None, "OPENCODE/X-1"))
    pool, karte = _pool_karte(("claude", "opencode/x-1", "X"),
                              ("opencode", "opencode/x-1", "X"),
                              ("claude", "claude/x-2", "X"))
    code3, chosen3 = _run_modellwahl_build(
        pool, str(tmp_path / "rotation.json"), karte=karte,
        felder={"bau_ausschluss": "interner Ausschluss"})
    assert code3 == 0 and chosen3 == ("claude", "claude/x-2")
    code4, chosen4 = _run_modellwahl_build(
        pool[:2], str(tmp_path / "rotation_leer.json"), karte=karte,
        felder={"bau_ausschluss": "interner Ausschluss"})
    assert code4 == build.EX_RUN_ERROR and chosen4 is None


def test_ba1_c_gegenfall_erstbauer_ausgefallen_leerer_vermerk_modell_wechselt():
    """Plan-Gegencheck R1: fester Erstbauer X ausgefallen, Vermerk leer, X und Y
    frei -> ohne Ausschluss kaeme wieder X, mit Art modell kommt Y."""
    pool, karte = _pool_karte(("opencode", "opencode/x", "X"),
                              ("claude", "claude/y", "Y"))
    code0, ohne = _run_modellwahl_build(pool, _frischer_store("ba1c0_"), karte=karte)
    assert code0 == 0 and ohne == ("opencode", "opencode/x"), (code0, ohne)
    code, mit = _run_modellwahl_build(
        pool, _frischer_store("ba1c_"), karte=karte,
        felder={"bau_ausschluss": "modell=opencode:opencode/x"})
    assert code == 0 and mit == ("claude", "claude/y"), (code, mit)


def test_ba1_d_basismodell_unbekannt_faellt_nur_der_abrufname_selbst_weg():
    pool, karte = _pool_karte(("opencode", "opencode/a", None),
                              ("claude", "claude/b", None))
    mitschnitt = {}
    code, chosen = _run_modellwahl_build(
        pool, _frischer_store("ba1d_"), karte=karte, mitschnitt=mitschnitt,
        felder={"bau_ausschluss": "modell=opencode:opencode/a"})
    assert code == 0 and chosen == ("claude", "claude/b"), (code, chosen)
    assert "Basismodell ausgeschlossen: 1" in mitschnitt["stderr"]
    # Abrufname gar nicht in der Karte: nichts faellt weg, laut gemeldet (0).
    mitschnitt2 = {}
    code2, chosen2 = _run_modellwahl_build(
        pool, _frischer_store("ba1d2_"), karte=karte, mitschnitt=mitschnitt2,
        felder={"bau_ausschluss": "modell=opencode:opencode/fremd"})
    assert code2 == 0 and chosen2 == ("opencode", "opencode/a"), (code2, chosen2)
    assert "0 übersprungen (keine)" in mitschnitt2["stderr"]


def test_ba1_e_nach_ausschluss_nichts_frei_exit_1_bericht_kein_modell_frei():
    pool, karte = _pool_karte(("opencode", "opencode/x", "X"))
    bericht = _bericht_pfad()
    mitschnitt = {}
    code, chosen = _run_modellwahl_build(
        pool, _frischer_store("ba1e_"), karte=karte, mitschnitt=mitschnitt,
        felder={"bau_ausschluss": "modell=opencode:opencode/x", "wahl_bericht": bericht})
    assert code == build.EX_RUN_ERROR, code
    assert chosen is None and ADAPTER_CALLS == [], (chosen, ADAPTER_CALLS)
    assert _lies_json(bericht) == {build.WAHL_BERICHT_FELD_WAHL: build.WAHL_KEIN_MODELL_FREI}
    assert "kein bau-faehiges Modell frei" in mitschnitt["stderr"], mitschnitt["stderr"]


def test_ba1_f_bericht_gezogen_enthaelt_adapter_paar_auch_wenn_lauf_scheitert():
    pool, karte = _pool_karte(("opencode", "opencode/x", "X"),
                              ("claude", "claude/y", "Y"))
    bericht = _bericht_pfad()
    fehl = {"adapter_exit": 4, "raw_output": "", "returncode": None, "error": "Timeout"}
    code, chosen = _run_modellwahl_build(
        pool, _frischer_store("ba1f_"), karte=karte, adapter_ergebnis=fehl,
        felder={"wahl_bericht": bericht})
    assert code == build.EX_RUN_ERROR, code
    assert chosen == ("opencode", "opencode/x"), chosen
    daten = _lies_json(bericht)
    grund = daten.pop("wahl_grund")
    assert grund.startswith("Wahl bauer: %s/%s" % chosen)
    assert daten == {build.WAHL_BERICHT_FELD_WAHL: build.WAHL_GEZOGEN,
                     build.WAHL_BERICHT_FELD_CLI: chosen[0],
                     build.WAHL_BERICHT_FELD_MODEL: chosen[1]}
    assert [p for p in os.listdir(os.path.dirname(bericht)) if p.endswith(".tmp")] == []


def test_ba1_g_karten_drift_schreibt_keinen_bericht():
    pool, karte = _pool_karte(("opencode", "opencode/x", "X"))
    bericht = _bericht_pfad()
    orig = build._waehle_bau_modell

    def drift(melder=None, ausschluss=None):
        raise RuntimeError("Handliste driftet")

    build._waehle_bau_modell = drift
    try:
        code, chosen = _run_modellwahl_build(
            pool, _frischer_store("ba1g_"), karte=karte,
            felder={"wahl_bericht": bericht})
    finally:
        build._waehle_bau_modell = orig
    assert code == build.EX_RUN_ERROR and chosen is None, (code, chosen)
    assert not os.path.exists(bericht), bericht


def test_ba1_h_ohne_beide_angaben_byte_gleich_und_keine_datei():
    pool, karte = _pool_karte(("opencode", "opencode/x", "X"),
                              ("claude", "claude/y", "Y"))
    store = _frischer_store("ba1h_")
    lauf = {}
    for name, felder in (("ohne_felder", None),
                         ("felder_none", {"bau_ausschluss": None, "wahl_bericht": None})):
        if os.path.exists(store):
            os.remove(store)
        mitschnitt = {}
        code, chosen = _run_modellwahl_build(pool, store, karte=karte,
                                             felder=felder, mitschnitt=mitschnitt)
        lauf[name] = (code, chosen, mitschnitt["stdout"], mitschnitt["stderr"])
    assert lauf["ohne_felder"] == lauf["felder_none"], lauf
    assert lauf["ohne_felder"][0] == 0, lauf
    assert "Ausschluss" not in lauf["ohne_felder"][3], lauf
    # SYS-FIXDIENST-01 (#4768): das Ziel dieses Tests ist ein Ordner ohne Repository, der Kern-Wächter meldet
    # dort genau seine eine Auslassungs-Zeile (M3). Gemeint ist hier der Hinweis zu den beiden Schaltern;
    # nur diese eine bekannte Zeile wird ausgenommen, jeder andere HINWEIS faellt weiter auf.
    stderr_ohne_waechter = lauf["ohne_felder"][3].replace(
        "HINWEIS (Kern-Wächter): ausgelassen — kein Repository\n", "")
    # E3: der Test schaltet den Kontingent-Leser aus; genau dessen bekannte
    # Zeile ausnehmen, jeder andere HINWEIS faellt weiterhin auf.
    stderr_ohne_kontingent = stderr_ohne_waechter.replace(
        "[kontingent] HINWEIS: KS_KONTINGENT_LESEN=aus: nicht gelesen\n", "")
    assert "HINWEIS" not in stderr_ohne_kontingent, lauf


def test_ba1_i_fehlformen_geben_exit_2_ueber_main():
    tf = tempfile.NamedTemporaryFile("w", suffix="_task.txt", delete=False, encoding="utf-8")
    tf.write("Baue.\n")
    tf.close()
    out_dir = tempfile.mkdtemp(prefix="ba1i_")
    try:
        for roh in ("foo=a:b", "modell=a", "modell=:m", "modell=a:", "modell", "=a:b", ""):
            with contextlib.redirect_stderr(io.StringIO()) as err:
                try:
                    build.main(["--modellwahl", "bauer", "--bau-ausschluss", roh,
                                "--task-file", tf.name, "--out-dir", out_dir])
                    raise AssertionError("SystemExit(2) erwartet fuer %r" % roh)
                except SystemExit as exc:
                    assert exc.code == 2, (roh, exc.code)
            assert "--bau-ausschluss" in err.getvalue(), (roh, err.getvalue())
    finally:
        os.unlink(tf.name)
    assert build._parse_bau_ausschluss("konto=ollama-lokal:ollama-lokal/qwen3:8b") == \
        ("konto", "ollama-lokal", "ollama-lokal/qwen3:8b")


def test_ba1_i2_fehlform_bei_direktem_cmd_build_fail_closed_ohne_modell_lauf():
    pool, karte = _pool_karte(("opencode", "opencode/x", "X"))
    mitschnitt = {}
    code, chosen = _run_modellwahl_build(
        pool, _frischer_store("ba1i2_"), karte=karte, mitschnitt=mitschnitt,
        felder={"bau_ausschluss": "modell=a"})
    assert code == build.EX_RUN_ERROR and chosen is None, (code, chosen)
    assert "FEHLER: --bau-ausschluss 'modell=a'" in mitschnitt["stderr"], mitschnitt["stderr"]


def test_ba1_j_angaben_beim_festen_weg_wirkungslos_mit_hinweis():
    pool, karte = _pool_karte(("opencode", "openai/gpt-6.1-sol", "X"))
    bericht = _bericht_pfad()
    mitschnitt = {}
    code, chosen = _run_modellwahl_build(
        pool, _frischer_store("ba1j_"), karte=karte, mitschnitt=mitschnitt,
        modellwahl=None, model="openai/gpt-6.1-sol",
        felder={"bau_ausschluss": "modell=opencode:openai/gpt-6.1-sol",
                "wahl_bericht": bericht})
    assert code == 0, (code, mitschnitt)
    assert chosen == ("opencode", "openai/gpt-6.1-sol"), chosen
    assert not os.path.exists(bericht), bericht
    err = mitschnitt["stderr"]
    assert err.count("HINWEIS: --bau-ausschluss wirkt nur mit --modellwahl bauer") == 1, err
    assert err.count("HINWEIS: --wahl-bericht wirkt nur mit --modellwahl bauer") == 1, err
    assert "Ausschluss Art=" not in err, err


def test_ba1_k_bericht_pfad_nicht_schreibbar_exit_1_kein_adapter():
    pool, karte = _pool_karte(("opencode", "opencode/x", "X"))
    nicht_da = os.path.join(tempfile.mkdtemp(prefix="ba1k_"), "gibt_es_nicht", "wahl.json")
    mitschnitt = {}
    code, chosen = _run_modellwahl_build(
        pool, _frischer_store("ba1k_"), karte=karte, mitschnitt=mitschnitt,
        felder={"wahl_bericht": nicht_da})
    assert code == build.EX_RUN_ERROR, code
    assert chosen is None and ADAPTER_CALLS == [], (chosen, ADAPTER_CALLS)
    assert "FEHLER: --wahl-bericht" in mitschnitt["stderr"], mitschnitt["stderr"]


# --- #1528: Bauer-Meldung (files [] + Bericht) --------------------------------
def _env1528(obj):
    return "%s%s%s" % (build.BUILD_BEGIN, json.dumps(obj), build.BUILD_END)


def test_extract_meldung_leer_mit_bericht():
    assert build.extract_meldung(
        _env1528({"files": [], "bericht": "  nichts zu tun "})) == "nichts zu tun"


def test_extract_meldung_leer_ohne_bericht():
    assert build.extract_meldung(_env1528({"files": []})) == ""
    assert build.extract_meldung(_env1528({"files": [], "bericht": "  "})) == ""


def test_extract_meldung_nicht_leer_mit_bericht_ist_keine_meldung():
    assert build.extract_meldung(
        _env1528({"files": [{"path": "a.py"}], "bericht": "fertig"})) == ""


def test_extract_meldung_kaputtes_json_wirft_nie():
    assert build.extract_meldung(build.BUILD_BEGIN + "{kaputt" + build.BUILD_END) == ""
    assert build.extract_meldung("") == ""
    assert build.extract_meldung(None) == ""


def test_format_instruction_nennt_leere_liste_mit_bericht():
    assert '"files": []' in build.format_instruction("/x")


def test_w1c_run_adapter_traegt_lauf_rolle():
    """W1c-E1 (#1502): der Bau-Weg setzt das Rollen-Etikett `bauer` (Default),
    ein Aufrufer kann es ersetzen (Plan-Schreiben: `planer`)."""
    gesehen = []
    envelope = json.dumps({"raw_output": "x", "meta": {"returncode": 0}})

    def fake(argv, *a, **kw):
        gesehen.append(list(argv))
        return 0, envelope, ""

    orig = build.adapter_puls.warte_beobachtet
    build.adapter_puls.warte_beobachtet = fake
    try:
        build.run_adapter("claude", "m", "unused.md", 0)
        build.run_adapter("claude", "m", "unused.md", 0, lauf_rolle="planer")
    finally:
        build.adapter_puls.warte_beobachtet = orig
    for argv, wert in zip(gesehen, ("bauer", "planer")):
        i = argv.index("--lauf-rolle")
        assert argv[i + 1] == wert, argv
    assert "planer" in build.cli_adapter.TRACE_LAUF_ROLLEN


def test_graph_verteilerstoerung_baut_nicht_neu(tmp_path, monkeypatch, capsys):
    """E3: Bau-Zeile -> Eskalation -> Ende; kein Neubau, kein Modell-Wechsel."""
    import pytest
    import eskalation
    import graph_prototype_w_graph2 as graph

    def fake(*a, **kw):
        return {"adapter_exit": 1, "returncode": None, "raw_output": "", "error": "",
                "abbruch_grund": "auftragsliste_nicht_erreichbar", "abbruch_beleg": "Liste weg"}

    monkeypatch.setattr(build, "run_adapter", fake)
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: pytest.fail("Ausfall-Akte"))
    args = types.SimpleNamespace(cli="claude", model="synthetic", timeout=0, effort=None)
    assert build._cmd_build_inner(args, "Auftrag", tmp_path, None, None, None) == build.EX_RUN_ERROR
    zeile = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert zeile["abbruch_grund"] == "auftragsliste_nicht_erreichbar"
    state = {"build_returncode": build.EX_RUN_ERROR, "test_returncode": 1,
             "bau_adapter_abbruch": zeile["abbruch_grund"]}
    for quelle in ("bau", "test"):
        ent = eskalation.entscheide(state, None, quelle)
        assert (ent.ziel, ent.achse, ent.abbruch) == ("ende", "keine", True), ent.grund
        assert graph._abbruch_anlass(ent.situation.value, ent.grund) == "werkzeug_ausfall"


@mark.parametrize("erreichbar", [True, False])
def test_abbruch_bau_bricht_fern_auftrag_ab(tmp_path, monkeypatch, capsys, erreichbar):
    """Strg-C im Bau: genau der eigene Fern-Auftrag; die Ursache bleibt."""
    import psutil
    import pytest
    import verteiler
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True,
                   stdin=subprocess.DEVNULL, timeout=60)
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"an": True, "protokoll_ausgaben": [], "puls_abstand_s": 0.01}))
    monkeypatch.setenv("KS_VERTEILER_CONFIG", str(config))
    monkeypatch.delenv("KS_VERTEILER_WORKER", raising=False)
    monkeypatch.chdir(tmp_path)
    ordner = tmp_path / "_runtime" / "verteiler"
    ordner.mkdir(parents=True)
    abgebrochen = []

    def lage(_auftrag):
        if not erreichbar:
            raise OSError("Liste weg")
        return {"zustand": "laeuft", "rechner": "r1"}

    monkeypatch.setattr(verteiler, "_liste", lambda: types.SimpleNamespace(
        lage=lage, abbrechen=abgebrochen.append, zuweisungen=lambda _a: []))

    def schreibe(name, kennung):
        (ordner / (name + ".json")).write_text(json.dumps({
            "auftrag": name, "ticket_ordner": str(tmp_path), "zustand": "offen",
            "puls_abstand_s": 0.01, "vertreter": [kennung]}),
            encoding="utf-8")

    schreibe("fremd", [1, 1.0])

    def starte(popen, argv, **kw):
        return popen([sys.executable, "-c", "import time; time.sleep(60)"], **kw)

    def strg_c(argv, puls_datei, *, popen_fn, **kw):
        proc = popen_fn(argv, stdin=subprocess.DEVNULL)
        schreibe("eigen", [proc.pid, psutil.Process(proc.pid).create_time()])
        raise KeyboardInterrupt

    monkeypatch.setattr(build.lastsicht, "starte", starte)
    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet", strg_c)
    with pytest.raises(KeyboardInterrupt):
        build.run_adapter("claude", "synthetic", "unbenutzt.md", 0)
    err = capsys.readouterr().err
    zustand = json.loads((ordner / "eigen.json").read_text(encoding="utf-8"))["zustand"]
    if erreichbar:
        assert abgebrochen == ["eigen"] and zustand == "abgebrochen"
        assert "Ende bestätigt" in err
    else:
        assert abgebrochen == [] and zustand == "offen"
        assert "Fern-Auftrag läuft noch" in err


@mark.parametrize("abbruchort", ["buchung", "zuweisen", "kennung"])
def test_abbruch_im_startfenster_des_baus_beendet_das_kind(tmp_path, monkeypatch, abbruchort):
    """Strg-C zwischen Start und Fortsetzen: kein (angehaltenes) Kind bleibt liegen."""
    import pytest
    import verteiler
    if abbruchort == "zuweisen" and os.name != "nt":
        pytest.skip("Job-Zuweisung gibt es nur unter Windows")
    monkeypatch.chdir(tmp_path)
    kinder = []
    echt_popen = subprocess.Popen

    class Schlaefer(echt_popen):
        def __init__(self, argv, *a, **kw):
            bau = any("cli_adapter" in str(teil) for teil in argv)
            if bau:
                argv = [sys.executable, "-c", "import time; time.sleep(60)"]
            super().__init__(argv, *a, **kw)
            if bau:
                kinder.append(self)

    def strg_c(*_a, **_kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(build.subprocess, "Popen", Schlaefer)
    monkeypatch.setattr(verteiler, "aktiv", lambda *a: True)
    monkeypatch.setattr(verteiler, "kennung_falls_aktiv", lambda _p: [1, 2.0])
    monkeypatch.setattr(verteiler, "vertreter_abbrechen_und_melden", lambda *a, **kw: [])
    if abbruchort == "kennung":
        monkeypatch.setattr(verteiler, "kennung_falls_aktiv", strg_c)
    elif abbruchort == "buchung":  # Messcode zwischen Popen und Rueckkehr der Fabrik.
        echt_buche = build.lastsicht._buche
        monkeypatch.setattr(build.lastsicht, "_buche",
                            lambda *a, **kw: strg_c() if kinder else echt_buche(*a, **kw))
    else:
        echt_job = build._bau_job

        def job_mit_abbruch():
            job = echt_job()
            job.zuweisen = strg_c
            return job

        monkeypatch.setattr(build, "_bau_job", job_mit_abbruch)
    try:
        with pytest.raises(KeyboardInterrupt):
            build.run_adapter("claude", "synthetic", "unbenutzt.md", 0)
        kind, = kinder
        kind.wait(timeout=10)  # Test-Schutz; ohne Aufraeumen laeuft oder haengt das Kind.
    finally:
        for p in kinder:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=60)


def _run_all():
    tests =[(k, v) for k, v in sorted(globals().items()) if k.startswith("test_")]
    fails = []
    for name, t in tests:
        if name.startswith("test_ausfall_"):
            print("  [SKIP] %s (nur unter pytest: braucht tmp_path/monkeypatch)" % name)
            continue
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
