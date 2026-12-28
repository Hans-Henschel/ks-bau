"""SYS-FIXDIENST-01: echte Git-Unterlagen, nur Modellprozesse ersetzt.

V5-Abweichung: der Auftrag verlangt getrennte Prozesse je Testmodul; Last
entsteht durch die gleichzeitig gestarteten Nachbarmodule, ohne xdist.
Git-Zeitgrenze 15 s: vorhandene Git-Testgrenze; ein haengendes Git wird rot.
"""
import json
from pathlib import Path
import shlex
import subprocess
from types import SimpleNamespace

import pytest
import graph_prototype_w_graph2 as gp
from start_hilfe import verborgen_kwargs


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=15, **verborgen_kwargs()).stdout.decode("utf-8")


@pytest.fixture
def werk(tmp_path):
    repo = tmp_path / "werk"
    repo.mkdir()
    git(repo, "init")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "commit", "--allow-empty", "-m", "basis")
    git(repo, "branch", "origin/main")
    return repo


def commit(repo, files):
    for name, text in files.items():
        p = repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Bau mit Umlauten")


def auftrag(repo, tmp_path, bericht="", **extra):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PRUEFTEXT", encoding="utf-8")
    p = Path(gp._auftrag_mit_diff(str(prompt), str(repo), bau_bericht=bericht, **extra))
    try:
        return p.read_text(encoding="utf-8")
    finally:
        p.unlink()  # eigene, nie versionierte Temp-Datei


def test_zwei_bau_runden_geben_dem_pruefer_beide_berichte(werk, tmp_path, monkeypatch):
    # Fehler A1: erfolgreicher zweiter Bau verdraengt den ersten Bericht.
    # Nachbar test_fk2_e9_audit_knoten_transportiert_bau_bericht: nur eine Runde.
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PRUEFTEXT", encoding="utf-8")
    echt = subprocess.run
    berichte = iter(["ERSTER-BAUBERICHT", "ZWEITER-BAUBERICHT", "ZWEITER-BAUBERICHT"])
    gesehen = []

    def run(argv, **kwargs):
        if str(gp.BUILD_SCRIPT) in argv:
            return subprocess.CompletedProcess(argv, 0, next(berichte), "")
        if str(gp.GEGENCHECK_SCRIPT) in argv:
            gesehen.append(Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8"))
            return subprocess.CompletedProcess(argv, 0, json.dumps({"findings": []}), "")
        return echt(argv, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    state = dict(welle_id="TEST-FIXDIENST", set_id="TEST-FIXDIENST", native="claude", workspace_root=str(werk),
                 prompt_file=str(prompt), build_task_file=str(prompt),
                 build_cli="opencode", build_model="fixture", build_out_dir=str(tmp_path))
    state.update(gp.build_node(state))
    state.update(gp.build_node(state))
    gp.pruefen_node(state)
    text = gesehen[0]
    assert "ERSTER-BAUBERICHT" in text and "ZWEITER-BAUBERICHT" in text
    assert text.index("ERSTER-BAUBERICHT") < text.index("ZWEITER-BAUBERICHT")
    assert "Runde 1" in text and "Runde 2" in text and "Exit 0" in text
    assert git(werk, "rev-parse", "HEAD").strip() in text
    state.update(gp.build_node(state))
    assert state["bau_bericht"].count("ZWEITER-BAUBERICHT") == 1


def test_ohne_zustand_kommen_bau_ausgaben_des_werkstuecks(werk, tmp_path):
    # Fehler A2: fehlender State laesst vorhandene Volltexte unsichtbar.
    runtime = werk / "_runtime"
    runtime.mkdir()
    (runtime / "build_02_out.txt").write_text("ZWEITE AUSGABE", encoding="utf-8")
    (runtime / "build_01_out.txt").write_text("ERSTE AUSGABE", encoding="utf-8")
    text = auftrag(werk, tmp_path)
    assert text.index("ERSTE AUSGABE") < text.index("ZWEITE AUSGABE")
    assert "build_01_out.txt" in text and "build_02_out.txt" in text
    assert "Zuordnung zum geprüften Kopf nicht geprüft" in text
    text = auftrag(werk, tmp_path, "STATE-BERICHT")
    assert "STATE-BERICHT" in text and "build_01_out.txt" in text
    assert "ERSTE AUSGABE" not in text and "ZWEITE AUSGABE" not in text


@pytest.mark.parametrize("test_art", ["neu", "geaendert", "geloescht", "kein", "testdaten"])
def test_ohne_bericht_entscheidet_der_test_diff_ueber_die_blockade(werk, tmp_path, test_art):
    # Fehler A3: fehlender Bericht blockiert selbst ohne betroffene Testfrage.
    if test_art in ("geaendert", "geloescht"):
        commit(werk, {"tests/test_alt.py": "assert True\n"})
        git(werk, "branch", "-f", "origin/main", "HEAD")
    if test_art == "geloescht":
        git(werk, "rm", "tests/test_alt.py")
    files = {"neu": {"tests/test_neu.py": "assert True\n"},
             "geaendert": {"tests/test_alt.py": "assert False\n"},
             "geloescht": {"scripts/neu.py": "assert True\n"},
             "kein": {"scripts/neu.py": "assert True\n"},
             "testdaten": {"tests/fixture.json": "{}\n"}}[test_art]
    commit(werk, files)
    text = auftrag(werk, tmp_path)
    assert ("PRUEFBLOCKADE: Bau-Bericht fehlt; Pflichtfeld nicht pruefbar." in text) == (test_art in ("neu", "geaendert"))
    assert str(werk / "_runtime") in text
    if test_art not in ("neu", "geaendert"):
        assert "Testfrage" in text and "entfällt" in text
    assert "Keine Rohdaten" in text


def test_rohdaten_nur_als_verweis_code_bleibt_vollstaendig(werk, tmp_path):
    # Fehler A4/A5: Rohdaten ueberfluten Papier; falscher Ausschluss verschluckt Code.
    commit(werk, {"docs/alt.csv": "rename_inhalt\n", "docs/weg.log": "loesch_inhalt\n",
                  "scripts/wechsel.py": "wechsel_inhalt\n"})
    git(werk, "branch", "-f", "origin/main", "HEAD")
    git(werk, "mv", "docs/alt.csv", "docs/ä neu.csv")
    git(werk, "mv", "scripts/wechsel.py", "docs/wechsel.csv")
    git(werk, "rm", "docs/weg.log")
    files = {"docs/belege/mess.dat": "ROHDATEN_DAT\n", "docs/mess.json": "ROHDATEN_JSON\n",
             "docs/bin.log": bytes([0, 1, 2]), "sonst/mess.tsv": "ROHDATEN_TSV\n",
             "scripts/daten.csv": "CODE_CSV\n", "tests/daten.log": "TEST_LOG\n",
             "config/daten.jsonl": "KONFIG_JSONL\n", ".github/daten.csv": "GITHUB_CSV\n",
             "docs/belege/code.py": "CODE_PY\n", "docs/belege/text.md": "MARKDOWN\n"}
    commit(werk, files)
    text = auftrag(werk, tmp_path, "BERICHT")
    verweise, diff = text.split("## Bau-Diff", 1)
    # V7: git -C <Werkstueck> diff ist der geforderte fertige Befehl, nicht 'git diff'.
    assert "Nur als Verweis" in verweise and "Ansehen: git -C" in verweise and " diff " in verweise
    for name in ("docs/ä neu.csv", "docs/weg.log", "docs/bin.log", "docs/mess.json"):
        assert name in verweise
    for roh in ("ROHDATEN_DAT", "ROHDATEN_JSON", "ROHDATEN_TSV", "loesch_inhalt", "rename_inhalt"):
        assert roh not in diff
    for code in ("CODE_CSV", "TEST_LOG", "KONFIG_JSONL", "GITHUB_CSV", "CODE_PY", "MARKDOWN"):
        assert code in diff
    # V7: unveraenderte Renames haben im echten Git-Diff keinen Inhaltshunk.
    # Beide Rename-Zeilen belegen, dass der Code/Rohdaten-Wechsel NICHT entfiel.
    assert "rename from scripts/wechsel.py" in diff
    assert "rename to docs/wechsel.csv" in diff
    assert "Bau mit Umlauten" in verweise
    assert "Binaer" in verweise and "R100" in verweise and "Dateien" in verweise
    assert "6 Dateien" in verweise and "+3/-1" in verweise
    assert git(werk, "rev-parse", "--short", "HEAD").strip() in verweise
    # Nicht nur lesbar: fertige Befehle mit Leerzeichen/Umlaut wirklich ausfuehren.
    for zeile in verweise.splitlines():
        if zeile.startswith("  Ansehen: "):
            befehl = shlex.split(zeile.removeprefix("  Ansehen: "))
            assert befehl[:3] == ["git", "-C", str(werk)]
            assert git(werk, *befehl[3:]).startswith("diff --git ")


def test_handbefehl_schreibt_denselben_auftrag(werk, tmp_path):
    # Fehler A6: Hand-Weg baut andere Unterlagen als Graph.
    import pruef_unterlagen as pu
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PRUEFTEXT", encoding="utf-8")
    out = tmp_path / "out.md"
    assert pu.main(["--prompt-file", str(prompt), "--wurzel", str(werk), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == auftrag(werk, tmp_path)


def test_audit_ohne_bericht_block_meldet_hinweis_und_laeuft(werk, tmp_path, monkeypatch, capsys):
    # Fehler A6: Hand-Audit startet still mit fehlenden Unterlagen.
    import gegencheck as gc
    import audit_code_review
    prompt = tmp_path / "prompt.md"
    prompt.write_text("PRUEFTEXT", encoding="utf-8")
    args = SimpleNamespace(pruef_art="audit", prompt_file=str(prompt), audit_workspace_root=str(werk))
    monkeypatch.setattr(gc, "_audit_pflichtangaben", lambda args: ("anthropic", 5815, [], None))
    aufrufe = []
    monkeypatch.setattr(audit_code_review, "AuditLauf", lambda *a, **k: aufrufe.append(a) or "LAUF")
    assert gc._audit_start(args, "lauf", [("opencode", "openai/gpt-6.1-sol")]) == "LAUF"
    assert len(aufrufe) == 1
    err = capsys.readouterr().err
    assert "Hinweis" in err and "scripts/pruef_unterlagen.py --prompt-file" in err
    assert "--wurzel" in err and "--out" in err
    prompt.write_text("## Bau-Bericht\nVOLLSTAENDIG", encoding="utf-8")
    gc._audit_start(args, "lauf", [("opencode", "openai/gpt-6.1-sol")])
    assert "pruef_unterlagen.py" not in capsys.readouterr().err
