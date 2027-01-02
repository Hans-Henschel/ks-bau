"""E1: echte Pruefer aus dem Programm-Baum lesen einen Wegwerf-Papier-Baum.

V1-Abweichung: Import-Isolation und geladenes __file__ sind Prozess-Eigenschaften;
auch die Gegenprobe braucht deshalb echte Kindprozesse statt main() im Testprozess.
120 s je Kindprozess: vorhandener H6-Haengerschutz aus test_t2304_beispiele,
keine Laufzeit-Zusage; --durations=10 misst die neue Datei.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import befunde_schutz
import ci_nur_docs
import vortest_hook
from start_hilfe import verborgen_kwargs
from test_t2304_beispiele import _aendern, _ok, repo as _repo_vorlage
from _ort_hilfe import wurzeln as _ort_wurzeln

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN
_REL_BELEGE = _ort_wurzeln.REL_BELEGE
_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE
_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

# Bestehende Git-Vorrichtung wiederverwenden, nicht neu nachbauen.
repo = _repo_vorlage

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echte Git-Baeume und Kindprozesse pruefen Programm-Herkunft und Papier-Ort",
    zustaendig="ticket-6239",
)


def _schreiben(repo, dateien):
    for rel, text in dateien.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def _prozess(repo, skript, *args):
    env = dict(os.environ, KS_PAPIER_ROOT=str(repo), REPO_ROOT=str(repo))
    # Die Test-Sandbox fuer Akten darf den ausdruecklichen Papier-Baum nicht ersetzen.
    env.pop("KS_BEFUNDE_DIR", None)
    env.pop("PYTHONPATH", None)
    env.pop("PYTEST_ADDOPTS", None)
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / skript), *args],
                       cwd=repo, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=120, **verborgen_kwargs())
    return p.returncode, p.stdout + p.stderr


def _system_lesefehler(monkeypatch, pfad):
    """V4: OS-Lesefehler im echten Kind erzwingen, nicht den Pruefer ersetzen."""
    echt = subprocess.run
    def starten(befehl, **kwargs):
        if befehl[0] == sys.executable and str(befehl[-1]) != "--version":
            index = next((i for i, a in enumerate(befehl)
                          if a == "-c" or str(a).endswith(".py")), None)
            if index is not None:
                code = (
                    "import builtins, io, os, runpy, sys, subprocess\n"
                    "bootstrap = sys.argv.pop(1)\n"
                    f"ziel = os.path.normcase(os.path.abspath({str(pfad)!r}))\n"
                    "def sperre(echt):\n"
                    " def lesen(p, *a, **k):\n"
                    "  if isinstance(p, (str, os.PathLike)) and os.path.normcase(os.path.abspath(p)) == ziel:\n"
                    "   raise OSError('Probe System-Lesefehler')\n"
                    "  return echt(p, *a, **k)\n"
                    " return lesen\n"
                    "builtins.open = sperre(builtins.open)\n"
                    "io.open = sperre(io.open)\n"
                    "run = subprocess.run\n"
                    "def kind(cmd, **kwargs):\n"
                    " if cmd[0] == sys.executable:\n"
                    "  i = next((i for i, a in enumerate(cmd) if a == '-c' or str(a).endswith('.py')), None)\n"
                    "  if i is not None: cmd = [*cmd[:i], '-c', bootstrap, bootstrap, *cmd[i:]]\n"
                    " return run(cmd, **kwargs)\n"
                    "subprocess.run = kind\n"
                    f"sys.path.insert(0, {str(ROOT / 'scripts')!r})\n"
                    "sys.argv = sys.argv[1:]\n"
                    "if sys.argv[0] == '-c':\n"
                    " source = sys.argv.pop(1)\n"
                    " exec(compile(source, '<probe>', 'exec'))\n"
                    "else:\n"
                    " runpy.run_path(sys.argv[0], run_name='__main__')\n")
                befehl = [*befehl[:index], "-c", code, code, *befehl[index:]]
        return echt(befehl, **kwargs)
    monkeypatch.setattr(subprocess, "run", starten)


def _gitleaks(repo, monkeypatch):
    # V4: gitleaks ist die fremde CLI-Grenze. Der Ersatz prueft CWD und liefert
    # kontrollierte Codes; die eigentliche Secret-Erkennung wird hier nicht behauptet.
    stub = repo.parent / "leaks.py"
    stub.write_text("from pathlib import Path\nimport sys\nassert Path('docs/x.md').is_file()\nsys.exit(1 if Path('fund').exists() else 0)\n", encoding="utf-8")
    launcher = repo.parent / ("leaks.cmd" if os.name == "nt" else "leaks")
    launcher.write_text((f'@"{sys.executable}" "{stub}" %*\n' if os.name == "nt"
                         else f'#!/bin/sh\nexec "{sys.executable}" "{stub}" "$@"\n'), encoding="utf-8")
    launcher.chmod(0o755)
    monkeypatch.setenv("KS_GITLEAKS", str(launcher))


def _hook(repo, name, monkeypatch, *args):
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", "HEAD~1")
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "HEAD")
    return _prozess(repo, "vortest_hook.py", name, "--baum", str(repo), *args)


def _akten_sauber(repo):
    ziel = repo / _REL_BEFUNDE
    shutil.copytree(ROOT / "tests/fixtures/t5e6_doc_kopien", ziel)
    # Die eingefrorene Saat stammt vor dem Marker-Verbot. Fuer die saubere
    # Gegenprobe entfernen wir ausschliesslich dessen bekannte Marker-Zeilen.
    import befunde
    for akte in ziel.glob("*.md"):
        text = akte.read_text(encoding="utf-8")
        akte.write_text("\n".join(z for z in text.splitlines() if not befunde.MARKER_ZEILE.fullmatch(z)) + "\n", encoding="utf-8")


@pytest.mark.parametrize("name", ["docwacht", "papier-check", "kernanker", "befund-schutz", "secret", "schrumpf", "gitleaks"])
def test_sauber_und_fund_je_pruefung(repo, monkeypatch, name):
    if name == "befund-schutz":
        _akten_sauber(repo)
    _aendern(repo, {"docs/x.md": "zwei\n", "AGENTS.md": "# Kern\n## Abschnitt\n",
                    f"{_REL_VORHABEN}/BAUPLAN_X.md": ("# Bauplan\n\n## Hans-Übersicht\n"
                        "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n|---|---|---|---|\n"
                        "| Probe | liest Papier | muss | 📋 |\n\n"
                        "**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet · ⭕ beendet\n\n"
                        "**Als Nächstes:** Test\n\n**Bei Dir:** nichts\n\n**Zuletzt geändert:** Test\n\n**Ziel-Abnahme:** offen\n"
                        "\n## Vision-Anker\n1. Papier lesen\n\n**Visuelle Karte:**\n```\nA -> B\n```\n"),
                    f"{_REL_VORHABEN}/MEMO_X.md": "# Memo\n"})
    if name == "gitleaks":
        _gitleaks(repo, monkeypatch)
        rc, text = _hook(repo, name, monkeypatch)
        assert rc == 0, text
        _schreiben(repo, {"fund": "kontrollierter Fremdprogramm-Fund\n"})
        rc, text = _hook(repo, name, monkeypatch)
        assert rc == 1, text
        return
    if name in ("secret", "schrumpf"):
        kopf = _ok(repo, "rev-parse", "HEAD")
        basis = _ok(repo, "rev-parse", "HEAD~1")
        monkeypatch.setenv("PRE_COMMIT_FROM_REF", basis)
        monkeypatch.setenv("PRE_COMMIT_TO_REF", kopf)
        _ok(repo, "reset", "--soft", basis)
        rc, text = _prozess(repo, "vortest_hook.py", name, "--baum", str(repo))
        assert rc == 0, text
        if name == "secret":
            # Nur der Name ist sensibel, Inhalt ist harmlose Attrappe.
            _schreiben(repo, {"probe.key": "nur Test\n"})
            _ok(repo, "add", "probe.key")
        else:
            _schreiben(repo, {"regeln/r.md": "".join(f"Zeile {i}\n" for i in range(110))})
            _ok(repo, "add", "regeln/r.md")
            _ok(repo, "commit", "-qm", "regel")
            basis = _ok(repo, "rev-parse", "HEAD")
            _schreiben(repo, {"regeln/r.md": "eins\n"})
            _ok(repo, "add", "regeln/r.md")
        _ok(repo, "commit", "-qm", "fund")
        kopf = _ok(repo, "rev-parse", "HEAD")
        _ok(repo, "reset", "--soft", basis)
        monkeypatch.setenv("PRE_COMMIT_FROM_REF", basis)
        monkeypatch.setenv("PRE_COMMIT_TO_REF", kopf)
        rc, text = _prozess(repo, "vortest_hook.py", name, "--baum", str(repo))
        assert rc != 0, text
        return
    rc, text = _hook(repo, name, monkeypatch)
    assert rc == 0, text
    assert "Prüf-Programm:" in text
    if name == "kernanker":
        dateien = {"docs/tech/x.md": "siehe `AGENTS.md:83`\n"}
    elif name == "befund-schutz":
        dateien = {f"{_REL_BEFUNDE}/MEMO_X.md": "# X\n\n<!-- befunde:graph -->\n"}
    elif name == "papier-check":
        dateien = {f"{_REL_VORHABEN}/MEMO_X.md": "# Memo\n[Fehlt](fehlt.md)\n"}
    else:
        dateien = {f"{_REL_VORHABEN}/BAUPLAN_X.md": "# Bauplan\n\n## Vision-Anker\nX\n\n## Hans-Übersicht\nX\n"}
    _aendern(repo, dateien)
    rc, text = _hook(repo, name, monkeypatch)
    assert rc != 0, text


def test_marker_akte_macht_befund_tests_rot(repo, monkeypatch, capfd):
    _schreiben(repo, {f"{_REL_BEFUNDE}/MEMO_X.md": "# X\n\n<!-- befunde:graph -->\n"})
    # Nur der eine betroffene Bestands-Test, nicht drei Befund-Dateien (Lastvorgabe E1).
    test = ROOT / "tests/test_t2304_beispiele.py"
    env = dict(os.environ, KS_PAPIER_ROOT=str(repo), REPO_ROOT=str(repo))
    spur = repo / "falscher_test_geladen"
    _schreiben(repo, {"tests/test_t2304_beispiele.py": (
        f"from pathlib import Path\nPath({str(spur)!r}).write_text('geladen')\nraise RuntimeError('ATTRAPPE')\n")})
    run = subprocess.run
    aufrufe = []
    def mit_haengerschutz(befehl, **kwargs):
        aufrufe.append(befehl)
        return run(befehl, **kwargs, timeout=120)
    monkeypatch.setattr(befunde_schutz.subprocess, "run", mit_haengerschutz)
    node = str(test) + "::test_beispiel_4_echte_akten_haben_keine_marker_zeile"
    rc = befunde_schutz._pytest_standard([node], repo=repo, env=env)
    text = capfd.readouterr().out
    assert rc == 1, text
    assert "MEMO_X.md" in text
    assert sum("::test_" in a for b in aufrufe for a in b) == 1
    assert "Prüf-Programm: " + node in text
    assert not spur.exists(), text


def test_kernanker_nur_mit_baum(repo, monkeypatch):
    assert vortest_hook.main(["kernanker"]) == 1
    _schreiben(repo, {"AGENTS.md": "# Kern\n## Abschnitt\n", "docs/tech/x.md": "`AGENTS.md:83`\n"})
    monkeypatch.delenv("PRE_COMMIT_FROM_REF", raising=False)
    monkeypatch.delenv("PRE_COMMIT_TO_REF", raising=False)
    rc, text = _prozess(repo, "vortest_hook.py", "kernanker", "--baum", str(repo))
    assert rc == 2, text
    (repo / "docs/tech/x.md").write_bytes(b"\xff")
    rc, text = _prozess(repo, "vortest_hook.py", "kernanker", "--baum", str(repo))
    # #6065 Runde 13: Encoding-Mangel haelt an; System-Lesefehler warnt.
    assert rc == 2 and "als UTF-8 speichern" in text, text
    _system_lesefehler(monkeypatch, repo / "docs/tech/x.md")
    rc, text = _prozess(repo, "vortest_hook.py", "kernanker", "--baum", str(repo))
    assert rc == 0 and "::warning::" in text and "Probe System-Lesefehler" in text, text


@pytest.mark.parametrize("name", ["docwacht", "papier-check", "kernanker", "befund-schutz", "secret", "schrumpf", "gitleaks"])
@pytest.mark.parametrize("code", [0, 1, 2, 3, 4, 7])
def test_exit_codes_unveraendert(repo, monkeypatch, name, code):
    monkeypatch.setattr(vortest_hook, "bereich", lambda: ("B", "K", "B"))
    monkeypatch.setattr(vortest_hook, "index_pruefen", lambda *a: None)
    monkeypatch.setattr(vortest_hook, "geaenderte_papiere", lambda *a: (["docs/BAUPLAN_X.md"], ["docs/x.md"]))
    monkeypatch.setenv("KS_GITLEAKS", sys.executable)
    # Nur Kindprozess-Grenze ersetzt, Auswahl/Code-Rueckgabe und -P bleiben echt.
    echt = subprocess.run
    monkeypatch.setattr(vortest_hook.subprocess, "run", lambda befehl, **k: (
        echt(befehl, **k) if befehl[0] == "git" else SimpleNamespace(
            returncode=code, stdout="", stderr="")))
    # #6065: nur Papier-Ausfaelle und Docwacht-Meldefunde werden gruen; secret unveraendert.
    erwartet = 0 if ((name in ("secret", "docwacht", "papier-check", "kernanker", "befund-schutz") and code == 3)
                     or (name == "docwacht" and code == 4)) else code
    assert vortest_hook.main([name, "--baum", str(repo)]) == erwartet
    if name == "befund-schutz":
        assert vortest_hook.main([name, "--baum", str(repo), "--mit-tests"]) == erwartet


@pytest.mark.parametrize("name", ["docwacht", "papier-check", "befund-schutz", "secret", "schrumpf", "gitleaks"])
def test_fehlender_bereich_endet_hart(repo, monkeypatch, name):
    for key in ("PRE_COMMIT_FROM_REF", "PRE_COMMIT_TO_REF"):
        monkeypatch.delenv(key, raising=False)
    assert vortest_hook.main([name, "--baum", str(repo)]) == 1
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", "gibt-es-nicht")
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "HEAD")
    assert vortest_hook.main([name, "--baum", str(repo)]) == 1
    for verboten in set(vortest_hook.PRUEFUNGEN) - set(vortest_hook.BAUM_PRUEFUNGEN):
        assert vortest_hook.main([verboten, "--baum", str(repo)]) == 1
    _aendern(repo, {"docs/x.md": "zwei\n"})
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", "HEAD~1")
    # HEAD steht noch am Kopf statt an der Basis: der falsche Index bleibt hart.
    if name in vortest_hook.INDEX_PRUEFUNGEN:
        assert vortest_hook.main([name, "--baum", str(repo)]) == 1
    if name in ("docwacht", "papier-check", "befund-schutz"):
        echt = vortest_hook._git
        def diff_kaputt(*args):
            if "diff" in args:
                return 128, "", "Diff unlesbar"
            return echt(*args)
        monkeypatch.setattr(vortest_hook, "_git", diff_kaputt)
        if name == "befund-schutz":
            # Dieser Kleber bildet seinen Diff im Kindprozess, nicht ueber _git.
            def start_kaputt(*args, **kwargs):
                raise OSError("Start ausgefallen")
            monkeypatch.setattr(vortest_hook, "_lauf", start_kaputt)
        assert vortest_hook.main([name, "--baum", str(repo)]) == 1


@pytest.mark.parametrize("name", ["docwacht", "papier-check", "kernanker", "befund-schutz", "secret", "schrumpf", "gitleaks"])
def test_attrappen_werden_nicht_geladen(repo, monkeypatch, name):
    spur = repo / "spur.txt"
    attrappe = f"from pathlib import Path\nPath({str(spur)!r}).write_text('geladen')\nraise RuntimeError('ATTRAPPE')\n"
    namen = ("docwacht_bauplan_waechter", "papier_check", "befunde", "befunde_schutz",
             "ks_gate", "schrumpf_pruefung", "wurzeln", "papier_pfade", "utils")
    _schreiben(repo, {**{f"scripts/{n}.py": attrappe for n in namen},
                      **{f"{n}.py": attrappe for n in namen},
                      "tests/test_t2304_beispiele.py": attrappe,
                      "AGENTS.md": "# Kern\n## Abschnitt\n",
                      f"{_REL_VORHABEN}/BAUPLAN_X.md": "# Bauplan\n"})
    if name == "befund-schutz":
        _akten_sauber(repo)
        _schreiben(repo, {f"{_REL_BEFUNDE}/MEMO_X.md": "# X\n\n<!-- befunde:graph -->\n"})
    _ok(repo, "add", "-A")
    _ok(repo, "commit", "-qm", "attrappen")
    if name in ("secret", "schrumpf"):
        kopf, basis = _ok(repo, "rev-parse", "HEAD"), _ok(repo, "rev-parse", "HEAD~1")
        _ok(repo, "reset", "--soft", basis)
        monkeypatch.setenv("PRE_COMMIT_FROM_REF", basis)
        monkeypatch.setenv("PRE_COMMIT_TO_REF", kopf)
        rc, text = _prozess(repo, "vortest_hook.py", name, "--baum", str(repo))
    elif name == "gitleaks":
        _gitleaks(repo, monkeypatch)
        rc, text = _hook(repo, name, monkeypatch)
    else:
        rc, text = _hook(repo, name, monkeypatch)
    assert rc == (2 if name in ("docwacht", "papier-check", "befund-schutz") else 0), text
    assert not spur.exists(), text
    assert "ATTRAPPE" not in text
    assert "Prüf-Programm:" in text
    if name != "gitleaks":
        assert str(ROOT / "scripts") in text, (rc, text)


@pytest.mark.parametrize("fall,erwartet", [
    ("archiv_neu", True), ("archiv_plus_docs", True), ("archiv_py", False),
    ("archiv_geaendert", False), ("archiv_geaendert_plus_neu", False),
    ("archiv_geloescht", False), ("archiv_von_docs", False), ("archiv_ausfuehrbar", False),
    ("beleg_neu", True), ("beleg_py", True), ("beleg_plus_archiv", True), ("beleg_plus_docs", True),
    ("beleg_geaendert", False), ("beleg_geaendert_plus_neu", False), ("beleg_geloescht", False),
    ("beleg_plus_programm", False),
    ("programm", False), ("code_eingang", False), ("beleg_code_eingang", False),
    ("ausfuehrbar", False), ("verweis", False), ("liste_fehlt", None), ("liste_kaputt", None),
    ("schub", True), ("schub_angepasst", True), ("schub_plus_beleg", True),
    ("schub_150", True), ("schub_umlaut", True),
    ("nennt_umlaut", False), ("nennt_name_150", False),
    ("schub_docs_nennt", True), ("schub_zurueck", False), ("schub_anderer_ordner", False),
    ("schub_neu_geschrieben", False), ("schub_ausfuehrbar", False),
    ("schub_kein_md", False), ("schub_innerhalb", False),
    *[(praefix + o, erwartet) for praefix, erwartet in (("lese_", False), ("lese_md_", True))
      for o in ("bench_data/live", "pruefer_messung", "pruefreihe2/laeufe", "gobias", "welle_stats", "tempo_1169/aufgaben", "cockpit_w9")],
    *[("nennt_" + p, False) for p in ("scripts/l.py", "tests/t.py", "config/c.json", ".github/workflows/w.yml", "regeln/r.md", "docs/referenz/R.md", "AGENTS.md")],
])
def test_mit_archiv_wie_werkstatt(repo, capsys, fall, erwartet):
    roh = f"{_REL_BELEGE}/77/r.jsonl"
    alt, neu = f"{_REL_VORHABEN}/a/PLAN_X.md", f"{_ARCHIV}/a/PLAN_X.md"
    inhalt = "".join(f"Zeile {i}\n" for i in range(40))  # bestehende Werkstatt-Gegenprobe zur Rename-Erkennung
    dateien = {}
    if fall.startswith("schub") or fall.startswith("nennt_"):
        if fall == "schub_zurueck":
            alt, neu = neu, alt
        if fall == "schub_anderer_ordner":
            alt = "docs/tech/PLAN_X.md"
        if fall == "schub_kein_md":
            alt, neu = f"{_REL_VORHABEN}/a/m.py", f"{_ARCHIV}/a/m.py"
        if fall == "schub_innerhalb":
            neu = f"{_REL_VORHABEN}/b/PLAN_X.md"
        if fall in ("schub_umlaut", "nennt_umlaut"):
            alt, neu = f"{_REL_VORHABEN}/a/Prü.md", f"{_ARCHIV}/a/Prü.md"
        vorab = {alt: inhalt}
        if fall in ("schub_150", "nennt_name_150"):
            vorab.update({f"{_REL_VORHABEN}/a/PLAN_{i:03}.md": inhalt + str(i) for i in range(149)})
        if fall == "nennt_umlaut":
            vorab["scripts/l.py"] = "Prü.md\n"
        elif fall == "nennt_name_150":
            vorab["scripts/l.py"] = "PLAN_148.md\n"
        elif fall.startswith("nennt_"):
            vorab[fall.removeprefix("nennt_")] = "PLAN_X.md\n"
        if fall == "schub_docs_nennt":
            vorab["docs/y.md"] = "PLAN_X.md\n"
        _aendern(repo, vorab)
        (repo / neu).parent.mkdir(parents=True, exist_ok=True)
        (repo / alt).rename(repo / neu)
        if fall in ("schub_150", "nennt_name_150"):
            for i in range(149):
                (repo / f"{_REL_VORHABEN}/a/PLAN_{i:03}.md").rename(repo / f"{_ARCHIV}/a/PLAN_{i:03}.md")
        if fall == "schub_angepasst":
            dateien[neu] = inhalt + "Nachtrag\n"
        elif fall == "schub_neu_geschrieben":
            dateien[neu] = "ganz anders\n"
        elif fall == "schub_plus_beleg":
            dateien.update({roh: "{}\n", "docs/x.md": "zwei\n"})
    elif fall in ("archiv_geaendert", "archiv_geaendert_plus_neu", "archiv_geloescht",
                  "beleg_geaendert", "beleg_geaendert_plus_neu", "beleg_geloescht"):
        pfad = f"{_ARCHIV}/alt.md" if fall.startswith("archiv") else roh
        neu_pfad = f"{_ARCHIV}/neu.md" if fall.startswith("archiv") else f"{_REL_BELEGE}/77/neu.txt"
        _aendern(repo, {pfad: "alt\n"})
        if fall.endswith("geloescht"):
            (repo / pfad).unlink()
            dateien[neu_pfad] = "neu\n"
        else:
            dateien[pfad] = "anders\n"
            if fall.endswith("plus_neu"):
                dateien[neu_pfad] = "neu\n"
    elif fall == "archiv_von_docs":
        (repo / _ARCHIV).mkdir()
        (repo / "docs/x.md").rename(repo / f"{_ARCHIV}/x.md")
    else:
        if fall in ("liste_fehlt", "liste_kaputt"):
            liste = repo / "scripts/code_eingang_docs.json"
            if fall == "liste_fehlt":
                liste.unlink()
            else:
                liste.write_text("{kaputt", encoding="utf-8")
            _ok(repo, "add", "-A")
            _ok(repo, "commit", "-qm", "liste defekt")
        dateien[f"{_ARCHIV}/x.md"] = "neu\n"
        if fall in ("beleg_neu", "beleg_geaendert", "beleg_py", "beleg_plus_archiv", "beleg_plus_docs",
                    "beleg_plus_programm", "beleg_code_eingang", "ausfuehrbar", "verweis"):
            dateien = {roh: "{}\n"}
            if fall == "beleg_py":
                dateien = {f"{_REL_BELEGE}/77/mess.py": "x = 1\n"}
            if fall == "beleg_plus_archiv":
                dateien[f"{_ARCHIV}/x.md"] = "neu\n"
            elif fall == "beleg_plus_docs":
                dateien["docs/x.md"] = "zwei\n"
            elif fall == "beleg_plus_programm":
                dateien["scripts/x.py"] = "x = 1\n"
        if fall == "beleg_code_eingang":
            import json
            pfad = f"{_REL_BELEGE}/77/eingang.md"
            _aendern(repo, {"scripts/code_eingang_docs.json": json.dumps({"code_eingang": [
                {"pfad": pfad, "grund": "g", "warum_md": "w", "leser": ["l"]}]})})
            dateien = {pfad: "neu\n"}
        if fall.startswith("lese_md_"):
            ordner = fall.removeprefix("lese_md_")
            # Zweite Werkstatt-Richtung: Markdown im Laufzeit-Ort bleibt Papier.
            _aendern(repo, {f"{_REL_BELEGE}/{ordner}/n.json": "{}\n"})
            dateien = {f"{_REL_BELEGE}/{ordner}/n.md": "neu\n", roh: "{}\n"}
        elif fall.startswith("lese_"):
            dateien = {f"{_REL_BELEGE}/{fall[5:]}/n.json": "{}\n"}
        elif fall == "archiv_py":
            dateien = {f"{_ARCHIV}/x.md": "neu\n", f"{_ARCHIV}/x.py": "x = 1\n"}
        elif fall == "programm":
            dateien["scripts/x.py"] = "x = 1\n"
        elif fall == "code_eingang":
            dateien["regeln/vorlage_kontra_angriff.md"] = "neu\n"
        elif fall == "archiv_plus_docs":
            dateien["docs/x.md"] = "zwei\n"
    _aendern(repo, dateien)
    if fall in ("ausfuehrbar", "verweis", "schub_ausfuehrbar", "archiv_ausfuehrbar"):
        p = (neu if fall == "schub_ausfuehrbar" else
             f"{_ARCHIV}/x.md" if fall == "archiv_ausfuehrbar" else roh)
        blob = _ok(repo, "rev-parse", f"HEAD:{p}")
        modus = "120000" if fall == "verweis" else "100755"
        _ok(repo, "update-index", "--cacheinfo", f"{modus},{blob},{p}")
        _ok(repo, "commit", "--amend", "--no-edit", "-q")
        assert _ok(repo, "ls-tree", "HEAD", "--", p).startswith(f"{modus} blob ")
    rc = ci_nur_docs.main(["--repo", str(repo), "--pr-basis", "HEAD~1", "--kopf", "HEAD", "--mit-archiv"])
    aus = capsys.readouterr()
    if erwartet is None:
        assert rc == 1 and not aus.out and "CODE_EINGANG_DOCS" in aus.err
    else:
        assert rc == 0, aus.err
        assert aus.out.splitlines() == [f"nur_docs={str(erwartet).lower()}"]


def test_archiv_ort_kommt_aus_wurzeln(repo, monkeypatch, capsys):
    # Fehlerfaenger fuer die gemeldete C5-Kopplung: der Archiv-Ort hat EINE Quelle.
    # Nur die Orts-Konstante ersetzen, Git und die gesamte Erkennung bleiben echt.
    monkeypatch.setattr(_ort_wurzeln, "ARCHIV_ORDNER", "ablage_alt")
    _aendern(repo, {"ablage_alt/x.md": "neu\n"})
    rc = ci_nur_docs.main(["--repo", str(repo), "--pr-basis", "HEAD~1", "--kopf", "HEAD", "--mit-archiv"])
    aus = capsys.readouterr()
    assert rc == 0, aus.err
    assert aus.out.splitlines() == ["nur_docs=true"]


def test_namenssuche_fehler_bleibt_voll(repo, monkeypatch, capsys):
    alt, neu = f"{_REL_VORHABEN}/a/PLAN_X.md", f"{_ARCHIV}/a/PLAN_X.md"
    _aendern(repo, {alt: "".join(f"Zeile {i}\n" for i in range(40))})
    (repo / neu).parent.mkdir(parents=True, exist_ok=True)
    (repo / alt).rename(repo / neu)
    _aendern(repo, {})
    echt = ci_nur_docs.testgate._default_git_runner
    suchen = []

    def git(repo, args):
        if args[0] == "grep":
            suchen.append(args)
            return subprocess.CompletedProcess(args, 128, "", "fatal: Attrappe")
        return echt(repo, args)

    # Nur die Git-Grenze der Namenssuche ausfallen lassen; alle anderen Aufrufe echt.
    monkeypatch.setattr(ci_nur_docs.testgate, "_default_git_runner", git)
    rc = ci_nur_docs.main(["--repo", str(repo), "--pr-basis", "HEAD~1", "--kopf", "HEAD", "--mit-archiv"])
    aus = capsys.readouterr()
    assert suchen, "Namenssuche wurde nicht erreicht"
    assert rc == 1 and aus.out == "", aus.out + aus.err
    assert "Namenssuche gescheitert" in aus.err


@pytest.mark.parametrize("fall", ["leer", "unterordner", "kein_git", "fehlt", "gitleaks_im_baum"])
def test_ungueltiger_baum_endet_hart(repo, monkeypatch, fall):
    ziel = {"leer": "", "unterordner": str(repo / "docs"),
            "kein_git": str(repo.parent), "fehlt": str(repo / "fehlt")}.get(fall, str(repo))
    if fall == "gitleaks_im_baum":
        _aendern(repo, {"docs/x.md": "zwei\n", "leaks.cmd": "@exit /b 0\n"})
        monkeypatch.setenv("KS_GITLEAKS", str(repo / "leaks.cmd"))
        monkeypatch.setenv("PRE_COMMIT_FROM_REF", "HEAD~1")
        monkeypatch.setenv("PRE_COMMIT_TO_REF", "HEAD")
        assert vortest_hook.main(["gitleaks", "--baum", ziel]) == 1
    else:
        assert vortest_hook.main(["kernanker", "--baum", ziel]) == 1
        liste = repo.parent / "pfade.txt"
        liste.write_text("docs/x.md\n", encoding="utf-8")
        assert befunde_schutz.main(["--repo", ziel, "--dateien", str(liste)]) == 1


@pytest.mark.parametrize("variable", [*befunde_schutz.wurzeln._GIT_LEAK_VARS, "PYTEST_ADDOPTS", "PYTEST_PLUGINS"])
def test_geerbte_umgebung_wirkt_nicht(repo, monkeypatch, variable, capsys):
    _aendern(repo, {f"{_REL_BEFUNDE}/probe.md": "Prosa\n"})
    monkeypatch.setenv(variable, "--collect-only" if variable == "PYTEST_ADDOPTS" else "falscher-ort")
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", "HEAD~1")
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "HEAD")
    echt = subprocess.run
    kinder = []
    def prozess(befehl, **kwargs):
        kwargs.setdefault("timeout", 120)  # vorhandener H6-Haengerschutz, kein groesserer Deckel
        if befehl[0] != "git":
            kinder.append(kwargs["env"])
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return echt(befehl, **kwargs)
    monkeypatch.setattr(subprocess, "run", prozess)
    assert vortest_hook.main(["befund-schutz", "--baum", str(repo), "--mit-tests"]) == 0
    assert befunde_schutz.main(["--repo", str(repo), "--basis", "HEAD~1", "--kopf", "HEAD"]) == 0
    assert len(kinder) == 3
    assert all(variable not in env for env in kinder)
    assert all(env["KS_PAPIER_ROOT"] == str(repo.resolve()) for env in kinder)


@pytest.mark.parametrize("name", ["docwacht", "papier-check", "kernanker", "befund-schutz"])
@pytest.mark.parametrize("systemfehler", [False, True])
def test_ausfall_im_fremden_baum_warnt(repo, monkeypatch, tmp_path, capfd, name, systemfehler):
    """#6065: echte Pruefer, Fund gewinnt; bei Ausfall laufen Befund-Tests hart."""
    import test_docwacht_bauplan_waechter as tw
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    plan = f"{_REL_VORHABEN}/BAUPLAN_X.md"
    memo = f"{_REL_VORHABEN}/MEMO_X.md"
    if name == "befund-schutz":
        _akten_sauber(repo)
        kaputt = f"{_REL_BEFUNDE}/MEMO_Pruefer-Ausfaelle.md"
    elif name == "kernanker":
        kaputt = "docs/tech/kaputt.md"
    elif name == "docwacht":
        kaputt = plan
    else:
        kaputt = memo
    _aendern(repo, {"AGENTS.md": "# Kern\n## Abschnitt\n", kaputt: "sauber\n"})
    (repo / kaputt).write_bytes(b"\xff")
    if systemfehler:
        _system_lesefehler(monkeypatch, repo / kaputt)
    rc, text = _hook(repo, name, monkeypatch)
    if systemfehler or name == "docwacht":
        assert rc == 0 and text.count("::warning::") == 1, text
    else:
        assert rc == 2 and "als UTF-8 speichern" in text, text
    # Docwacht behaelt den Einzelpapier-Vertrag ohne Pfad im Fehlertext.
    detail = (("OSError" if systemfehler else "UnicodeDecodeError")
              if name == "docwacht" else Path(kaputt).name)
    assert detail in text
    if systemfehler or name == "docwacht":
        assert detail in summary.read_text(encoding="utf-8")
    fund = {
        "docwacht": {f"{_REL_VORHABEN}/BAUPLAN_Fund.md": tw.HALT_TEXT},
        "papier-check": {f"{_REL_VORHABEN}/MEMO_Fund.md": "# Memo\n[Fehlt](fehlt.md)\n"},
        "kernanker": {"docs/tech/fund.md": "`AGENTS.md:83`\n"},
        "befund-schutz": {f"{_REL_BEFUNDE}/MEMO_Fund.md": "# X\n<!-- befunde:graph -->\n"},
    }[name]
    # Geaenderte Pfade committen, einschliesslich unlesbarer Datei; keine Fremdakte anfassen.
    _schreiben(repo, fund)
    _ok(repo, "add", "-A")
    _ok(repo, "commit", "-qm", "fund-neben-ausfall")
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", "HEAD~2")
    rc, text = _prozess(repo, "vortest_hook.py", name, "--baum", str(repo))
    assert rc == 2, text
    assert detail in text and next(iter(fund)).split("/")[-1] in text
    if name != "befund-schutz" or not systemfehler:
        return
    # Nur die Testauswahl der Kindgrenze kuerzen, echte Tests und pytest bleiben hart.
    for rel in fund:
        (repo / rel).write_text("# Kein Marker\n", encoding="utf-8")
    _schreiben(repo, {".gitattributes": f"{_REL_BEFUNDE}/*.md merge=union\n"})
    echt = subprocess.run
    node = "tests/test_t2304_beispiele.py::test_beispiel_3_keine_der_fuenf_akten_hat_union"
    def prozess(befehl, **kwargs):
        if any(Path(str(a)).name == "befunde_schutz.py" for a in befehl):
            index = next(i for i, a in enumerate(befehl) if Path(str(a)).name == "befunde_schutz.py")
            code = (f"import sys; sys.path.insert(0, {str(ROOT / 'scripts')!r}); "
                    f"import befunde_schutz as b; b.TESTDATEIEN=({node!r},); "
                    "sys.exit(b.main(sys.argv[1:]))")
            befehl = [sys.executable, "-P", "-X", "utf8", "-c", code, *befehl[index + 1:]]
        kwargs.setdefault("timeout", 120)
        kwargs.update(verborgen_kwargs())
        return echt(befehl, **kwargs)
    monkeypatch.setattr(subprocess, "run", prozess)
    assert vortest_hook.main([name, "--baum", str(repo), "--mit-tests"]) == 2
    text = capfd.readouterr().out
    assert "befunde_schutz=rot: Tests" in text and "1 failed" in text
    node = "tests/test_t2304_beispiele.py::test_nicht_vorhanden_6065"
    rc = vortest_hook.main([name, "--baum", str(repo), "--mit-tests"])
    text = capfd.readouterr().out
    assert rc == 1 and "Sammelfehler" in text, text


@pytest.mark.parametrize("systemfehler", [False, True])
def test_unlesbare_akte_ist_werkzeugfehler(repo, monkeypatch, systemfehler):
    _akten_sauber(repo)
    (repo / f"{_REL_BEFUNDE}/MEMO_Pruefer-Ausfaelle.md").write_bytes(b"\xff")
    liste = repo.parent / "pfade.txt"
    liste.write_text(f"{_REL_BEFUNDE}/MEMO_Pruefer-Ausfaelle.md\n", encoding="utf-8")
    if systemfehler:
        _system_lesefehler(monkeypatch, repo / f"{_REL_BEFUNDE}/MEMO_Pruefer-Ausfaelle.md")
    rc, text = _prozess(repo, "befunde_schutz.py", "--repo", str(repo),
                        "--dateien", str(liste), "--ohne-tests")
    # #6065 Runde 13: Datei-Mangel 2, OS-Lesefehler weiterhin 3.
    assert rc == (3 if systemfehler else 2), text
    assert ("befunde_schutz=ausfall" in text) is systemfehler
    assert ("befunde_schutz=rot" in text) is not systemfehler
    assert ("als UTF-8 speichern" in text) is not systemfehler


def test_ohne_baum_laedt_keine_wurzeln(repo):
    # Frischer Prozess: bereits geladene Module koennten den Ladefehler verdecken.
    code = (
        "import sys, runpy, importlib.abc\n"
        "class Sperre(importlib.abc.MetaPathFinder):\n"
        " def find_spec(self, fullname, path=None, target=None):\n"
        "  if fullname == 'wurzeln': raise ImportError('WURZELN_KAPUTT')\n"
        "sys.meta_path.insert(0, Sperre())\n"
        f"sys.argv = [{str(ROOT / 'scripts/vortest_hook.py')!r}, 'docwacht']\n"
        "runpy.run_path(sys.argv[0], run_name='__main__')\n"
    )
    env = dict(os.environ)
    env.pop("PRE_COMMIT_FROM_REF", None)
    env.pop("PRE_COMMIT_TO_REF", None)
    p = subprocess.run([sys.executable, "-P", "-c", code], cwd=repo, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "nicht gelaufen" in p.stdout + p.stderr
    assert "WURZELN_KAPUTT" not in p.stdout + p.stderr


@pytest.mark.parametrize("name", [
    "test_beispiel_3_keine_der_fuenf_akten_hat_union",
    "test_beispiel_3_rebase_loeschen_gegen_aendern_endet_mit_konflikt",
])
def test_geerbtes_repo_root_lenkt_attributtests_nicht_um(repo, monkeypatch, tmp_path, name):
    import test_t2304_beispiele as beispiele
    _schreiben(repo, {".gitattributes": f"{_REL_BEFUNDE}/*.md merge=union\n"})
    monkeypatch.setenv("REPO_ROOT", str(repo))
    monkeypatch.delenv("KS_BEFUND_PAPIER", raising=False)
    test = getattr(beispiele, name)
    if name.endswith("hat_union"):
        test()
    else:
        test(tmp_path)


@pytest.mark.parametrize("fall", ["sauber", "collect_only", "plugin", "union", "union_attr"])
def test_befund_tests_echter_weg_mit_attrappe(repo, monkeypatch, capfd, fall):
    _akten_sauber(repo)
    shutil.copyfile(ROOT / ".gitattributes", repo / ".gitattributes")
    spur = repo / "fremder_test_geladen"
    _schreiben(repo, {"tests/test_t2304_beispiele.py": (
        f"from pathlib import Path\nPath({str(spur)!r}).touch()\nraise RuntimeError('ATTRAPPE')\n")})
    _ok(repo, "add", "-A")
    _ok(repo, "commit", "-qm", "akten")
    if fall in ("union", "union_attr"):
        _schreiben(repo, {".gitattributes": f"{_REL_BEFUNDE}/*.md merge=union\n"})
    if fall == "collect_only":
        monkeypatch.setenv("PYTEST_ADDOPTS", "--collect-only")
    if fall == "plugin":
        monkeypatch.setenv("PYTEST_PLUGINS", "nicht_vorhandenes_plugin")
    monkeypatch.setenv("PRE_COMMIT_FROM_REF", "HEAD~1")
    monkeypatch.setenv("PRE_COMMIT_TO_REF", "HEAD")
    # V4: nur die teure Dateiauswahl kuerzen; hook, main, check und pytest laufen echt.
    node = "tests/test_t2304_beispiele.py::" + {
        "union": "test_beispiel_3_rebase_loeschen_gegen_aendern_endet_mit_konflikt",
        "union_attr": "test_beispiel_3_keine_der_fuenf_akten_hat_union",
    }.get(fall, "test_beispiel_4_echte_akten_haben_keine_marker_zeile")
    echt = subprocess.run
    gestartet = []
    def prozess(befehl, **kwargs):
        if any(Path(str(a)).name == "befunde_schutz.py" for a in befehl):
            index = next(i for i, a in enumerate(befehl) if Path(str(a)).name == "befunde_schutz.py")
            code = (f"import sys; sys.path.insert(0, {str(ROOT / 'scripts')!r}); "
                    f"import befunde_schutz as b; b.TESTDATEIEN=({node!r},); "
                    "sys.exit(b.main(sys.argv[1:]))")
            befehl = [sys.executable, "-P", "-X", "utf8", "-c", code, *befehl[index + 1:]]
            gestartet.append(befehl)
        kwargs.setdefault("timeout", 120)
        return echt(befehl, **kwargs)
    monkeypatch.setattr(subprocess, "run", prozess)
    rc = vortest_hook.main(["befund-schutz", "--baum", str(repo), "--mit-tests"])
    text = capfd.readouterr().out
    assert rc == (2 if fall in ("union", "union_attr") else 0), text
    assert len(gestartet) == 1
    assert "Prüf-Programm: " + str(ROOT / node) in text
    assert ("1 failed" if fall in ("union", "union_attr") else "1 passed") in text
    assert not spur.exists(), text
    assert "ATTRAPPE" not in text
