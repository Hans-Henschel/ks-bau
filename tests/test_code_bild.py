"""Hermetisch: nur synthetischer Graph, nie der Bau-Graph.

V1: main im Prozess; Git-Testbefehle mit H6-Deckel 120 s (Testschutz,
nicht Zieher-Limit; Überschreitung macht den Test rot).
"""
import argparse
import ast
from datetime import timedelta
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess

import pytest

from scripts import code_bild as cb
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)


FIXTURES = Path(__file__).parent / "fixtures/code_bild"


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, encoding="utf-8", check=True,
                          stdin=subprocess.DEVNULL, timeout=120).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    for p in FIXTURES.glob("*.py"):
        shutil.copyfile(p, root / p.name)
    (root / "scripts").mkdir()
    shutil.copyfile(FIXTURES / "fokus.py", root / "scripts/ticket_sitzung.py")
    git(root, "add", ".")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "-c", "core.hooksPath=", "commit", "-qm", "fixture")
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def quelle(tmp_path):
    # Reine AST-Fälle: fokus_datei liest nur Dateien, ein Git-Repo wäre hier nur Laufzeit.
    (tmp_path / "scripts").mkdir()
    shutil.copyfile(FIXTURES / "nachbar.py", tmp_path / "nachbar.py")
    return tmp_path


def ausgabe(root, capsys, args):
    assert cb.main([*args, "--ausgabe", str(root / "out")]) == 0
    captured = capsys.readouterr()
    pfade = [Path(p) for p in captured.out.splitlines()]
    assert len(pfade) == 3
    assert all(p.is_file() for p in pfade)
    return pfade, json.loads(pfade[1].read_text(encoding="utf-8"))


def test_vertrag_graph_und_rahmen(repo, capsys):
    pfade, d = ausgabe(repo, capsys, ["graph", "--modul", "mini_graph.py"])
    assert len(d["linien"]) == d["export_kanten"] == 5
    assert d["quelle_art"] == "langgraph+ast"
    assert all(e["datei"] == "mini_graph.py" and e["zeile"] > 0 for e in d["linien"])
    text = pfade[0].read_text(encoding="utf-8")
    assert text.splitlines()[0].startswith("%% Quelle: commit ")
    frame = pfade[2].read_text(encoding="utf-8")
    assert d["pruefsumme"] == cb.fnv1a(text)
    assert 'data-fnv="' + d["pruefsumme"] + '"' in frame
    pre = frame.split('data-fnv="')[1].split('">', 1)[1].split("</pre>")[0]
    assert html.unescape(pre) == text
    assert "mermaid@11.17.2/" in frame
    assert "Prüfsumme nicht prüfbar" in frame
    assert "ABWEICHUNG vom Zieher-Text" in frame
    assert not list((repo / "_runtime").glob("codebild_checkpoint_*"))
    assert d["sha256_vorher"] == d["sha256_nachher"]


def skript_ganz(frame):
    return frame.split('<script type="module">')[1]


def test_rahmen_zoom_leiste_und_unverfaelschter_text():
    text = "graph TD\n  A --> B & <C>"
    frame = cb.rahmen(text, "abc123", "graph")
    assert '<div id="cb-zoom" hidden>' in frame
    zoom = frame.split('<div id="cb-zoom" hidden>')[1].split("</div>")[0]
    assert zoom.count("<button type=\"button\"") == 3
    assert 'aria-label="Größer"' in zoom and 'aria-label="Kleiner"' in zoom and "Einpassen" in zoom
    assert frame.index('id="cb-zoom"') < frame.index('<div id="cb-bild">')
    fnv = cb.fnv1a(text)
    assert '<pre id="cb-text" data-fnv="%s">%s</pre>' % (fnv, cb.maskiere(text)) in frame
    assert "Commit abc123 · Prüfsumme %s · <span id=\"cb-zustand\">Prüfsumme nicht prüfbar</span>" % fnv in frame
    assert "Text unverändert" in frame and "ABWEICHUNG vom Zieher-Text" in frame
    assert "mermaid.render('cb-svg', text)" in frame
    assert "useMaxWidth" not in frame
    assert "mermaid.initialize({ startOnLoad: false" in frame
    assert frame.count("import(") == 1
    assert re.findall(r"https?://[^'\"\s<>]+", frame) == [cb.MERMAID_URL]
    assert "ResizeObserver" in skript_ganz(frame)
    ein = frame.split("function einpassen")[1].split("new ResizeObserver")[0]
    assert "clientWidth" not in ein and "getBoundingClientRect().width" in ein
    # Leiste wird erst im try-Zweig nach dem Zeichnen sichtbar, nie bei ABWEICHUNG
    skript = frame.split('<script type="module">')[1]
    assert skript.index("ergebnis.svg") < skript.index("'cb-zoom').hidden = false") < skript.index("catch")


@pytest.mark.parametrize("grund", ["unlesbar", "groesse", "sha", "import"])
def test_exit1_ohne_rahmen(repo, capsys, monkeypatch, grund):
    args = ["graph", "--modul", "mini_graph.py"]
    if grund == "unlesbar":
        args = ["fokus", "fehlt.py"]
    elif grund == "groesse":
        monkeypatch.setattr(cb, "MAX_ZEICHEN", 5)
    elif grund == "sha":
        p = repo / "mini_graph.py"
        p.write_text(p.read_text() + '\nfrom pathlib import Path\nPath(__file__).write_text("# veraendert")\n')
    elif grund == "import":
        (repo / "mini_graph.py").write_text("raise RuntimeError('kaputt')\ndef build_graph(): pass\n")
    assert cb.main([*args, "--ausgabe", str(repo / "out")]) == 1
    assert "Kein Zieher-Ergebnis, daher kein Bild" in capsys.readouterr().err
    assert not list(repo.rglob("*.widget.html"))


@pytest.mark.parametrize("suffix", ["", "-wal", "-shm"])
def test_standard_checkpoint_pruefung(repo, capsys, suffix):
    runtime = repo / "_runtime"
    runtime.mkdir(parents=True)
    db = runtime / ("graph_checkpoints.sqlite" + suffix)
    db.write_bytes(b"vorher")
    p = repo / "mini_graph.py"
    p.write_text(p.read_text() + '\nfrom pathlib import Path\nPath(' + repr(db.as_posix()) + ').write_bytes(b"nachher")\n')
    assert cb.main(["graph", "--modul", "mini_graph.py"]) == 1
    assert "SHA-256" in capsys.readouterr().err
    assert not list(repo.rglob("*.widget.html"))


def test_gegenprobe_keine_ergaenzte_linien(repo, capsys):
    p = repo / "mini_graph.py"
    text = p.read_text().replace('graph.add_edge("gegencheck_node", "build_node")',
                                 'getattr(graph, "add_edge")("gegencheck_node", "build_node")')
    p.write_text(text)
    _, d = ausgabe(repo, capsys, ["graph", "--modul", "mini_graph.py"])
    assert len(d["linien"]) == 4
    assert any("Gegenprobe" in l["grund"] for l in d["luecken"])
    assert not any(e["von"] == "gegencheck_node" for e in d["linien"])


def test_gegenprobe_ast_ohne_export(repo, capsys):
    p = repo / "mini_graph.py"
    p.write_text(p.read_text().replace('    return graph.compile()',
                 '    if False:\n        graph.add_edge("build_node", "plan_node")\n    return graph.compile()'))
    _, d = ausgabe(repo, capsys, ["graph", "--modul", "mini_graph.py"])
    assert len(d["linien"]) == 5
    assert any("AST-Kante ohne Export" in l["grund"] for l in d["luecken"])


def test_transitive_importquelle_pruefsumme(repo, capsys):
    (repo / "nachbar.py").write_text('from pathlib import Path\nPath(__file__).write_text("# veraendert")\n')
    p = repo / "mini_graph.py"
    p.write_text(p.read_text() + '\nimport nachbar\n')
    # Importzustand mit Rückbau, weil derselbe Prozess mehrere Fixtures nutzt (H4).
    import sys
    vorher = dict(sys.modules)
    try:
        assert cb.main(["graph", "--modul", "mini_graph.py"]) == 1
    finally:
        for key in set(sys.modules) - set(vorher):
            if key == "nachbar":
                sys.modules.pop(key)
    assert "SHA-256" in capsys.readouterr().err
    assert not list(repo.rglob("*.widget.html"))


@pytest.mark.parametrize("body", ["raise SystemExit(0)",
                                  "def build_graph(): return None"])
def test_importabbruch_und_signatur_keine_stille_ersatzquelle(repo, capsys, body):
    p = repo / "mini_graph.py"
    p.write_text(p.read_text() + "\n" + body + "\n")
    assert cb.main(["graph", "--modul", "mini_graph.py"]) == 1
    assert "Kein Zieher-Ergebnis, daher kein Bild" in capsys.readouterr().err


def test_kantengrenze_hart(repo, capsys, monkeypatch):
    monkeypatch.setattr(cb, "MAX_KANTEN", 4)
    assert cb.main(["graph", "--modul", "mini_graph.py"]) == 1
    assert "500 Kanten" in capsys.readouterr().err
    assert not list(repo.rglob("*.widget.html"))


def test_graph_aktivitaet_jede_sichtbare_linie_belegt(repo, capsys):
    pfade, d = ausgabe(repo, capsys, ["graph", "--modul", "mini_graph.py", "--bild", "aktivitaet"])
    assert d["bildart"] == "UML-Aktivität"
    assert len(d["linien"]) == 7  # zwei bedingte Kanten je zwei belegte Darstellungsteile
    assert sum("->" in l for l in pfade[0].read_text(encoding="utf-8").splitlines()) == 7
    assert all(e["datei"] and e["zeile"] > 0 for e in d["linien"])
    assert sum(b.get("raute", False) for b in d["boxen"]) == 2


def test_wege_ohne(repo, capsys):
    _, d = ausgabe(repo, capsys, ["graph", "--modul", "mini_graph.py", "--wege", "plan_node", "build_node",
                                 "--ohne", "gegencheck_node"])
    assert d["wege"] == [["plan_node", "build_node"]]
    assert len(d["linien"]) == 1
    e = d["linien"][0]
    assert e["art"] == "bedingt" and e["route"] == "route" and e["route_zeile"] == 15
    assert e["bedingung"] == "nicht geprüft"


def test_fokus_dynamik_zuordnung(repo, capsys):
    pfade, d = ausgabe(repo, capsys, ["fokus", "scripts/ticket_sitzung.py"])
    assert any("Dynamischer subprocess" in l["grund"] and l["zeile"] == 10 for l in d["luecken"])
    assert not any(e["nach"] == "cmd" for e in d["linien"])
    assert any(e["nach"] == "scripts/klar.py" for e in d["linien"])
    assert any("Alias/Scope" in l["grund"] for l in d["luecken"])
    assert any(b["zuordnung"] == "hand" for b in d["boxen"])
    assert any(b["zuordnung"] == "nicht zugeordnet" for b in d["boxen"])
    assert "Zuordnung: Hand" in pfade[0].read_text(encoding="utf-8")
    assert len(json.loads(Path(cb.__file__).with_name("code_bild_zuordnung.json").read_text(encoding="utf-8"))) == 12


def test_fokus_tiefe(repo, capsys):
    # Relativer Import einer Funktion in einer zweiten Datei, ohne deren Ausführung.
    (repo / "nachbar.py").write_text('import fokus\ndef tun(): raise AssertionError("nie importieren")\n')
    _, d = ausgabe(repo, capsys, ["fokus", "fokus.py", "--tiefe", "2"])
    assert any(e["datei"] == "nachbar.py" for e in d["linien"])


def test_diff_git_ast_alter_stand_nie_importiert(repo, capsys):
    alt = git(repo, "rev-parse", "HEAD")
    p = repo / "mini_graph.py"
    p.write_text(p.read_text().replace('graph.add_edge("gegencheck_node", "build_node")',
                                       'graph.add_edge("gegencheck_node", END)') + '\nraise RuntimeError("nie ausfuehren")\n')
    git(repo, "add", "mini_graph.py")
    git(repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "-c", "core.hooksPath=", "commit", "-qm", "neu")
    neu = git(repo, "rev-parse", "HEAD")
    _, d = ausgabe(repo, capsys, ["diff", alt, neu, "--modul", "mini_graph.py"])
    assert d["aenderungen"] == {"entfallen": 1, "unverändert": 4, "neu": 1}
    assert all(e["commit"] == (alt if e["status"] == "entfallen" else neu) for e in d["linien"])
    assert any(l["grund"] == "Bedingung nicht verglichen" for l in d["luecken"])
    _, work = ausgabe(repo, capsys, ["diff", alt, "--modul", "mini_graph.py"])
    assert "Arbeitsstand" in work["neu_commit"]


def test_aktivitaet_rauten_mit_quellzeile(repo, capsys):
    pfade, d = ausgabe(repo, capsys, ["fokus", "fokus.py", "--funktion", "aktiv", "--bild", "aktivitaet"])
    assert d["bildart"] == "UML-Aktivität"
    assert "%% Bildart: UML-Aktivität" in pfade[0].read_text(encoding="utf-8")
    text = (repo / "fokus.py").read_text()
    rauten = [b for b in d["boxen"] if b.get("raute")]
    assert {b["zeile"] for b in rauten} == {18, 20, 22, 23, 25, 27}
    for b in rauten:
        assert text.splitlines()[b["zeile"] - 1].strip().startswith(("if", "elif", "else", "for", "try", "except"))
    tree = ast.parse(text)
    for e in d["linien"]:
        assert 1 <= e["zeile"] <= max(n.end_lineno for n in tree.body)


def test_try_finally_keine_erfundene_return_zum_ende_kante():
    text = 'def f():\n    try:\n        return 1\n    finally:\n        print("fertig")\n'
    d = cb.aktivitaet_ziehen(text, "fixture.py", "f")
    assert any(l["zeile"] == 3 and "Terminaler Sprung" in l["grund"] for l in d["luecken"])
    ret = next(b["id"] for b in d["boxen"] if b["name"].startswith("return"))
    assert not any(e["von"] == ret for e in d["linien"])


@pytest.mark.parametrize("text,wert", [("", "811c9dc5"), ("a", "e40c292c"),
                                       ("foobar", "bf9cf968"), ("hello", "4f9f2cab")])
def test_fnv_testwerte(text, wert):
    assert cb.fnv1a(text) == wert


def test_maskierung_utf8():
    text = "</pre><script>ö & 👋\r\n"
    assert html.unescape(cb.maskiere(text)) == text
    assert "</pre><script>" not in cb.rahmen(text, "commit", "graph")
    assert cb.fnv1a("ö") != cb.fnv1a("o")


def test_feste_l1_werte():
    assert cb.MAX_ZEICHEN == 50_000
    assert cb.MAX_KANTEN == 500


def test_fokus_verdeckter_wrapper_und_dynamisches_getattr(repo):
    p = repo / "fokus.py"
    p.write_text(p.read_text() + '\ndef dynamisch(git, methode):\n    git("status")\n    getattr(subprocess, methode)([])\n')
    kanten, luecken, _ = cb.fokus_datei(repo, "fokus.py")
    assert not any(e["typ"] == "wrapper" and e["funktion"] == "dynamisch" for e in kanten)
    assert any("Name neu gebunden: git" in l["grund"] for l in luecken)
    assert any("Dynamisch bestimmter Aufruf" in l["grund"] for l in luecken)


def fokus_text(root, text, datei="probe.py"):
    (root / datei).write_text(text, encoding="utf-8")
    return cb.fokus_datei(root, datei)


def linien_an(kanten, zeile):
    return [e for e in kanten if e["zeile"] == zeile and e["typ"] != "import"]


def aufrufzeile(text):
    return next(i for i, z in enumerate(text.splitlines(), 1) if "AUFRUF" in z)


def test_punktierter_import_nur_volle_kette(quelle):
    (quelle / "scripts/wurzeln.py").write_text("def f():\n    pass\n")
    text = "import scripts.wurzeln\nscripts.nicht_wurzeln()\nscripts.wurzeln.f()\nscripts.wurzeln()\n"
    kanten, luecken, _ = fokus_text(quelle, text)
    assert [e["zeile"] for e in kanten if e["typ"] == "modulaufruf"] == [3]
    assert {l["zeile"] for l in luecken if "passt nicht zum Modul" in l["grund"]} == {2, 4}


def test_zwei_punktierte_importe_sind_keine_neubindung(quelle):
    (quelle / "scripts/wurzeln.py").write_text("def f():\n    pass\n")
    (quelle / "scripts/andere.py").write_text("def g():\n    pass\n")
    text = "import scripts.wurzeln\nimport scripts.andere\nscripts.wurzeln.f()\nscripts.andere.g()\n"
    kanten, luecken, _ = fokus_text(quelle, text)
    assert [e["nach"] for e in kanten if e["typ"] == "modulaufruf"] == ["scripts/wurzeln.py", "scripts/andere.py"]
    assert luecken == []


def test_modulattribut_ueber_ein_attribut_hinaus_ist_luecke(quelle):
    kanten, luecken, _ = fokus_text(quelle, "import nachbar\nnachbar.objekt.methode()\nnachbar()\n")
    assert not linien_an(kanten, 2) and not linien_an(kanten, 3)
    assert {l["zeile"] for l in luecken} == {2, 3}


def test_fremdes_paket_bleibt_still(quelle):
    kanten, luecken, _ = fokus_text(quelle, "import os.path\nos.getcwd()\nos.path.join('a')\n")
    assert kanten == [] and luecken == []


def test_subprocess_nur_mit_voller_kette(quelle):
    text = ("import subprocess\nfrom subprocess import Popen\nsubprocess.foo.run(['git'])\n"
            "Popen.run(['git'])\nsubprocess.run(['gh'])\n")
    kanten, luecken, _ = fokus_text(quelle, text)
    assert [e["nach"] for e in kanten] == ["werkzeug:gh"]
    assert [l["zeile"] for l in luecken] == [3]


def test_relatives_subprocess_ist_kein_prozess(quelle):
    (quelle / "subprocess.py").write_text("def run(x):\n    pass\n")
    kanten, _, _ = fokus_text(quelle, "from .subprocess import run\nrun(['git'])\n")
    assert not any(e["typ"] == "subprocess" for e in kanten)


# Jede Bindungsform aus dem Audit je Zielart; {n} der Name, AUFRUF die Prüfzeile.
BINDUNGEN = {
    "assign": "{n} = object()\n{c}\n",
    "annassign": "{n}: object = None\n{c}\n",
    "augassign": "{n} += 1\n{c}\n",
    "walrus": "print({n} := 1)\n{c}\n",
    "for": "for {n} in []:\n    pass\n{c}\n",
    "with": "with open('x') as {n}:\n    pass\n{c}\n",
    "except": "try:\n    pass\nexcept Exception as {n}:\n    pass\n{c}\n",
    "import": "import os as {n}\n{c}\n",
    "def": "def {n}():\n    pass\n{c}\n",
    "class": "class {n}:\n    pass\n{c}\n",
    "parameter": "def f({n}):\n    {c}\n",
    "lambda": "(lambda {n}: {c})(1)\n",
    "global": "def f():\n    global {n}\n    {n} = None\n{c}\n",
    "del": "del {n}\n{c}\n",
    "match": "match 1:\n    case {n}:\n        pass\n{c}\n",
    "comprehension": "[{c} for {n} in []]\n",
    "spaeter": "{c}\n{n} = None\n",
}
ZIELE = {
    "wrapper": ("import subprocess\ndef git(*a):\n    subprocess.run(['git', *a])\n", "git", "git('s')  # AUFRUF"),
    "modul": ("import nachbar\n", "nachbar", "nachbar.tun()  # AUFRUF"),
    "prozess": ("import subprocess\n", "subprocess", "subprocess.run(['git'])  # AUFRUF"),
}


@pytest.mark.parametrize("ziel", list(ZIELE))
@pytest.mark.parametrize("form", list(BINDUNGEN))
def test_neu_gebundener_name_ist_luecke(quelle, ziel, form):
    kopf, name, aufruf = ZIELE[ziel]
    vorlage = BINDUNGEN[form]
    if form == "lambda" or form == "comprehension":
        aufruf = aufruf.split("  #")[0]  # Innerhalb einer Zeile kein Kommentar möglich.
        vorlage = vorlage.rstrip("\n") + "  # AUFRUF\n"
    text = kopf + vorlage.format(n=name, c=aufruf)
    zeile = aufrufzeile(text)
    kanten, luecken, _ = fokus_text(quelle, text)
    assert linien_an(kanten, zeile) == []
    assert any(l["zeile"] == zeile and "Name neu gebunden: " + name in l["grund"] for l in luecken)


@pytest.mark.parametrize("neu", ["git = lambda: None\ngit()\n",
                                 "git = subprocess.run\ngit('status')\n",
                                 "from os import path as git\ngit('status')\n",
                                 "from os import path as git\ndef f():\n    git('status')\n"])
def test_audit_wrapper_neu_gebunden(quelle, neu):
    text = "import subprocess\ndef git(*a):\n    subprocess.run(['git', *a])\n" + neu
    kanten, luecken, _ = fokus_text(quelle, text)
    assert not any(e["typ"] == "wrapper" for e in kanten)
    assert any("Name neu gebunden: git" in l["grund"] for l in luecken)


def test_audit_annotiertes_subprocess(quelle):
    kanten, luecken, _ = fokus_text(quelle, "import subprocess\nsubprocess: object = None\nsubprocess.run(['git'])\n")
    assert not any(e["nach"] == "werkzeug:git" for e in kanten)
    assert [l["zeile"] for l in luecken] == [3]


def test_neu_gebundenes_subprocess_macht_keinen_wrapper(quelle):
    text = "import subprocess\nsubprocess = None\ndef git():\n    subprocess.run(['git'])\ngit()\n"
    kanten, luecken, _ = fokus_text(quelle, text)
    assert kanten == []
    assert [l["zeile"] for l in luecken] == [4]


def test_klassenrumpf_verdeckt_nur_sich_selbst(quelle):
    text = ("import subprocess\nclass A:\n    subprocess = object()\n    subprocess.run(['git'])\n"
            "    def m(self):\n        subprocess.run(['gh'])\n")
    kanten, luecken, _ = fokus_text(quelle, text)
    # Python sieht aus Methoden den Klassenrumpf nicht: Zeile 6 meint das Modul.
    assert [(e["zeile"], e["nach"]) for e in kanten] == [(6, "werkzeug:gh")]
    assert [l["zeile"] for l in luecken] == [4]


def test_except_as_verdeckt_wrapper(quelle):
    text = ("import subprocess\ndef git():\n    subprocess.run(['git'])\n"
            "def f():\n    try:\n        pass\n    except Exception as git:\n        git()\n")
    kanten, luecken, _ = fokus_text(quelle, text)
    assert not any(e["typ"] == "wrapper" for e in kanten)
    assert [l["zeile"] for l in luecken] == [8]


def test_nonlocal_trifft_umschliessenden_import(quelle):
    text = ("def f():\n    import nachbar\n    def g():\n        nonlocal nachbar\n        nachbar = None\n"
            "    nachbar.tun()\n")
    kanten, luecken, _ = fokus_text(quelle, text)
    assert not linien_an(kanten, 6)
    assert [l["zeile"] for l in luecken] == [6]


def test_stern_import_macht_namen_unsicher(quelle):
    kanten, luecken, _ = fokus_text(quelle, "import nachbar\nfrom os import *\nnachbar.tun()\n")
    assert not linien_an(kanten, 3)
    assert any(l["zeile"] == 3 and "Name neu gebunden" in l["grund"] for l in luecken)


@pytest.mark.parametrize("text", [
    # Innerer Bereich berührt den äußeren nicht.
    "import nachbar\ndef f():\n    nachbar = 1\n    return nachbar\nnachbar.tun()  # AUFRUF\n",
    # Doppelter Import bindet dasselbe.
    "import nachbar\nimport nachbar\nnachbar.tun()  # AUFRUF\n",
    # Import nach der Funktion gilt im ganzen Modul.
    "def f():\n    nachbar.tun()  # AUFRUF\nimport nachbar\n",
    # Kopf läuft außen, auch wenn der Parameter so heißt.
    "import nachbar\ndef f(nachbar=nachbar.tun()):  # AUFRUF\n    pass\n",
    # Erste Quelle einer Comprehension läuft außen.
    "import nachbar\n[nachbar for nachbar in nachbar.tun()]  # AUFRUF\n",
])
def test_kein_fehlalarm_bei_korrekter_bindung(quelle, text):
    kanten, luecken, _ = fokus_text(quelle, text)
    assert [e["typ"] for e in linien_an(kanten, aufrufzeile(text))] == ["modulaufruf"]
    assert luecken == []


def test_wrapper_ueber_subprocess_alias_und_symbol(quelle):
    text = ("import subprocess as sp\nfrom subprocess import run\ndef a():\n    sp.run(['git'])\n"
            "def b():\n    run(['gh'])\na()\nb()\n")
    kanten, luecken, _ = fokus_text(quelle, text)
    assert [e["nach"] for e in kanten if e["typ"] == "wrapper"] == ["probe.py::a", "probe.py::b"]
    assert luecken == []


@pytest.mark.parametrize("modul,namen", [*cb.PROZESS_AUFRUFE.items(), *cb.AUSSEN_AUFRUFE.items()])
def test_aussenaufrufe_bleiben_luecken(quelle, modul, namen):
    for name in namen:
        text = "import %s\n%s.%s('woertlich')\n" % (modul, modul, name)
        kanten, luecken, _ = fokus_text(quelle, text)
        art = "Prozess-Start" if modul in cb.PROZESS_AUFRUFE else "Außenaufruf"
        if modul == "subprocess":
            continue  # Dessen Zielauswertung bleibt im Bestand geprüft.
        assert kanten == []
        assert [(l["zeile"], l["grund"]) for l in luecken] == [
            (2, "%s ohne gezogenes Ziel: %s.%s" % (art, modul, name))]


@pytest.mark.parametrize("kopf,aufruf,name", [
    ("import os as o", "o.startfile", "os.startfile"),
    ("from os import startfile", "startfile", "os.startfile"),
    ("from os import startfile as s", "s", "os.startfile"),
    ("import urllib.request as u", "u.urlopen", "urllib.request.urlopen"),
    ("from urllib.request import urlopen", "urlopen", "urllib.request.urlopen"),
])
def test_aussenaufruf_importformen(quelle, kopf, aufruf, name):
    kanten, luecken, _ = fokus_text(quelle, kopf + "\n" + aufruf + "('x')\n")
    assert kanten == []
    assert len(luecken) == 1 and luecken[0]["zeile"] == 2 and luecken[0]["grund"].endswith(name)


def test_aussenaufruf_nur_modulbindung(quelle):
    text = ("import os\nimport webbrowser\nimport ctypes\ndatei.open()\nself.system()\n"
            "def system(): pass\nsystem()\nctypes.WinDLL('x')\n")
    kanten, luecken, _ = fokus_text(quelle, text)
    assert kanten == [] and luecken == []


def test_aussenaufruf_wrapper_nur_prozess(quelle):
    text = ("import os\nfrom urllib.request import urlopen\ndef _starte_url():\n    os.startfile('x')\n"
            "def lade():\n    urlopen('x')\n_starte_url()\nlade()\n")
    kanten, luecken, _ = fokus_text(quelle, text)
    assert [(e["zeile"], e["nach"]) for e in kanten] == [(7, "probe.py::_starte_url")]
    assert [l["zeile"] for l in luecken] == [4, 6]


@pytest.mark.parametrize("kopf,referenz,name", [
    ("import subprocess", "lastsicht.run(subprocess.Popen, argv)", "subprocess.Popen"),
    ("import subprocess", "run = run_fn or subprocess.run", "subprocess.run"),
    ("import urllib.request", "def f(oeffner=urllib.request.urlopen): pass", "urllib.request.urlopen"),
    ("import os", "Thread(target=os.startfile)", "os.startfile"),
    ("from subprocess import run", "lastsicht.run(run, argv)", "subprocess.run"),
    ("from urllib.request import urlopen as u", "def f(u=u): pass", "urllib.request.urlopen"),
])
def test_aussenreferenz_ohne_aufruf(quelle, kopf, referenz, name):
    text = kopf + "\n" + referenz + "\n"
    kanten, luecken, _ = fokus_text(quelle, text)
    assert kanten == []
    assert [(l["zeile"], l["grund"]) for l in luecken] == [
        (2, "Name ohne Aufruf, Ziel nicht gezogen: " + name)]


def test_referenz_macht_keinen_wrapper_und_lokales_run_ist_frei(quelle):
    text = ("import subprocess\ndef f():\n    return subprocess.run\nf()\n"
            "def g():\n    run = lambda: None\n    return run\ng()\n")
    kanten, luecken, _ = fokus_text(quelle, text)
    assert kanten == []
    assert [l["zeile"] for l in luecken] == [3]


@pytest.mark.parametrize("ausdruck", ["s('x')", "Thread(target=s)"])
def test_aussenname_neu_gebunden(quelle, ausdruck):
    text = "from os import startfile as s\ns = None\n" + ausdruck + "\n"
    kanten, luecken, _ = fokus_text(quelle, text)
    assert kanten == []
    assert len(luecken) == 1 and luecken[0]["grund"].startswith("Name neu gebunden: s")


def test_status_schreibt_git_index_nicht(repo, capsys):
    # Veraltete Stat-Daten: ein normales status schriebe den Index jetzt neu.
    datei = repo / "fokus.py"
    stand = datei.stat()
    os.utime(datei, (stand.st_atime + 100, stand.st_mtime + 100))
    index = repo / ".git/index"
    inhalt, zeit = index.read_bytes(), index.stat().st_mtime_ns
    ausgabe(repo, capsys, ["fokus", "fokus.py"])
    assert index.read_bytes() == inhalt and index.stat().st_mtime_ns == zeit
    git(repo, "status", "--porcelain")  # Gegenprobe: der Fall ist scharf.
    assert index.read_bytes() != inhalt


FEHLER_ANHANG = {
    "export_ohne_kanten": (
        "def build_graph(checkpoint_db=None):\n"
        "    class App:\n"
        "        def get_graph(self):\n"
        "            return object()\n"
        "    return App()\n"),
    "close_wirft": (
        "class _Verbindung:\n"
        "    def close(self):\n"
        "        raise RuntimeError('close kaputt')\n"
        "class _Saver:\n"
        "    conn = _Verbindung()\n"
        "_bauen = build_graph\n"
        "def build_graph(checkpoint_db=None):\n"
        "    from pathlib import Path\n"
        "    Path(checkpoint_db).write_bytes(b'wegwerf')\n"
        "    app = _bauen()\n"
        "    app.checkpointer = _Saver()\n"
        "    return app\n"),
}


@pytest.mark.parametrize("fall,grund", [("export_ohne_kanten", "AttributeError"),
                                        ("close_wirft", "close kaputt")])
def test_unerwarteter_fehler_exit1_und_aufgeraeumt(repo, capsys, fall, grund):
    p = repo / "mini_graph.py"
    p.write_text(p.read_text() + "\n" + FEHLER_ANHANG[fall])
    assert cb.main(["graph", "--modul", "mini_graph.py", "--ausgabe", str(repo / "out")]) == 1
    err = capsys.readouterr().err
    assert "Kein Zieher-Ergebnis, daher kein Bild" in err and grund in err
    assert not list(repo.rglob("*.widget.html"))
    assert not list((repo / "_runtime").glob("codebild_checkpoint_*"))


def test_fehler_beim_rendern_exit1(repo, capsys, monkeypatch):
    def kaputt(*_):
        raise KeyError("feld")
    monkeypatch.setattr(cb, "bildtext", kaputt)
    assert cb.main(["fokus", "fokus.py", "--ausgabe", str(repo / "out")]) == 1
    err = capsys.readouterr().err
    assert "Kein Zieher-Ergebnis, daher kein Bild" in err and "KeyError" in err
    assert not list(repo.rglob("*.widget.html"))


@pytest.mark.parametrize("args", [["lauf"], ["sitzung"], ["marken"],
                                  ["fokus", "a.py", "--tiefe", "0"],
                                  ["graph", "--ohne", "x"]])
def test_usage_2_ohne_rahmen(repo, args):
    with pytest.raises(SystemExit) as exc:
        cb.main(args)
    assert exc.value.code == 2
    assert not list(repo.rglob("*.widget.html"))


# W-CODEBILD-LAUF-1: Quellen synthetisch, Fremdwert darf in keiner Ausgabe stehen.
FREMD = "FREMDWERT-7f3a"


def alle_ausgaben(pfade):
    return "".join(p.read_text(encoding="utf-8") for p in pfade)


def lauf_graph(saver, **compile_args):
    from typing import TypedDict

    from langgraph.graph import END, START, StateGraph
    from langgraph.types import interrupt

    class Zustand(TypedDict):
        wert: str
        n: int

    def a(s):
        return {"wert": FREMD}

    def h(s):
        interrupt("antwort")
        return {"n": 0}

    def b(s):
        return {"n": s["n"] + 1}

    g = StateGraph(Zustand)
    for name, fn in (("a_node", a), ("h_node", h), ("b_node", b)):
        g.add_node(name, fn)
    g.add_edge(START, "a_node")
    g.add_edge("a_node", "h_node")
    g.add_edge("h_node", "b_node")
    g.add_conditional_edges("b_node", lambda s: END if s["n"] > 1 else "b_node", ["b_node", END])
    return g.compile(checkpointer=saver, **compile_args)


@pytest.fixture
def lauf_db(repo):
    """Offene Verbindung: der Stand liegt im -wal der Quelle, wie bei einem frischen Lauf."""
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.types import Command

    db = repo / "_runtime/graph_checkpoints.sqlite"
    db.parent.mkdir(parents=True)
    conn = sqlite3.connect(str(db), check_same_thread=False)
    app = lauf_graph(SqliteSaver(conn))
    cfg = {"configurable": {"thread_id": "t-1"}}
    app.invoke({"wert": "start", "n": 0}, cfg)
    app.invoke(Command(resume=FREMD), cfg)
    app.update_state(cfg, {"wert": FREMD})
    yield db, conn
    conn.close()


def test_lauf_wal_stand_quelle_bytegleich_fremdwert(repo, capsys, lauf_db):
    db, _ = lauf_db
    quellen = [Path(str(db) + s) for s in ("", "-wal", "-shm")]
    assert quellen[1].stat().st_size > 0
    vorher = [p.read_bytes() for p in quellen]
    pfade, d = ausgabe(repo, capsys, ["lauf", "--thread", "t-1"])
    assert [p.read_bytes() for p in quellen] == vorher
    assert d["quelle_art"] == "checkpoints" and d["bildart"] == "UML-Sequenz"
    # Retry, Update und Halt aus der echten LangGraph-Spur.
    assert [e["nach"] for e in d["linien"]] == ["a_node", "h_node", "b_node", "b_node"]
    assert d["linien"][3]["durchlauf"] == 2
    assert d["linien"][0]["von"] == "__start__" and d["linien"][0]["von_beleg"].endswith("@-1")
    assert "Eingang" not in alle_ausgaben(pfade)
    assert d["updates"] == 1 and len(d["halte"]) == 1
    text = pfade[0].read_text(encoding="utf-8")
    assert "Update ohne Knoten" in text and "Halt nach Schritt" in text and "wiederholter Schritt" in text
    assert "Fehlversuch" not in alle_ausgaben(pfade)
    assert "participant" in text and "Quelle checkpoints" in text
    gruende = " | ".join(l["grund"] for l in d["luecken"])
    assert "s Abstand am Halt, die Laufzeit des unterbrochenen Knotens steckt darin" in gruende
    assert gruende.startswith("höchstens ") or " höchstens " in gruende
    assert "Wartezeit" not in gruende and d["halte"][0]["abstand_hoechstens_s"] >= 0
    assert "Wiederaufnahme" in gruende
    assert "Lauf-Grenze nicht in Quelle" in gruende and "Commit des Laufs fehlt in Quelle" in gruende
    assert all(e["datei"] == "checkpoints:" + db.as_posix() and "@" in e["zeile"] and e["herkunft"] == "lauf"
               for e in d["linien"])
    assert FREMD not in alle_ausgaben(pfade)
    assert not list(db.parent.glob("codebild_lauf_*"))


def test_lauf_aktiviert_ohne_ausfuehrung_ist_kein_schritt(repo, capsys):
    from langgraph.checkpoint.sqlite import SqliteSaver

    db = repo / "halt.sqlite"
    with sqlite3.connect(str(db), check_same_thread=False) as conn:
        app = lauf_graph(SqliteSaver(conn), interrupt_before=["h_node"])
        app.invoke({"wert": "start", "n": 0}, {"configurable": {"thread_id": "t-2"}})
    conn.close()
    _, d = ausgabe(repo, capsys, ["lauf", "--thread", "t-2", "--checkpoint-db", str(db), "--quelle", "checkpoints"])
    assert [e["nach"] for e in d["linien"]] == ["a_node"]
    assert any(l["grund"] == "aktiviert, Ausführung nicht belegt: h_node" for l in d["luecken"])


def test_lauf_grenzen_und_schnitt(repo, capsys, lauf_db, monkeypatch):
    db, _ = lauf_db
    # Windows-Uhr: Schritte im selben Takt liegen unter 1 µs auseinander; feste Sekunden je Kennung.
    reihe, echt = {}, cb.uuid6_zeit
    monkeypatch.setattr(cb, "uuid6_zeit", lambda k: echt(k).replace(microsecond=0) + timedelta(
        seconds=reihe.setdefault(k, len(reihe))))
    _, d = ausgabe(repo, capsys, ["lauf", "--thread", "t-1"])
    zeiten = [cb.zeit_utc(e["zeit"]) for e in d["linien"]]
    start = zeiten[0] - timedelta(seconds=1)
    mitte = zeiten[1] + (zeiten[2] - zeiten[1]) / 2
    ordner = db.parent / "graph_laeufe"
    ordner.mkdir()
    for run, von, bis, code in (("eins", start, mitte, 2), ("zwei", mitte, zeiten[-1] + timedelta(seconds=9), 0)):
        (ordner / ("t-1__" + run + ".json")).write_text(json.dumps(
            {"run_id": run, "started_at": von.isoformat(), "log": FREMD, "env_x": FREMD,
             "ende": {"run_id": run, "exit_code": code, "finished_at": bis.isoformat()}}), encoding="utf-8")
    pfade, d = ausgabe(repo, capsys, ["lauf", "--thread", "t-1"])
    assert [l["run_id"] for l in d["laeufe"]] == ["eins", "zwei"]
    assert "Lauf-IDs: eins, zwei" in pfade[0].read_text(encoding="utf-8")
    assert FREMD not in alle_ausgaben(pfade)
    _, d = ausgabe(repo, capsys, ["lauf", "--thread", "t-1", "--lauf", "eins"])
    assert [e["nach"] for e in d["linien"]] == ["a_node", "h_node"]
    _, d = ausgabe(repo, capsys, ["lauf", "--thread", "t-1", "--lauf", "zwei"])
    assert d["linien"][0]["von"] == "h_node" and d["linien"][0]["von_beleg"]
    assert cb.main(["lauf", "--thread", "t-1", "--lauf", "drei", "--ausgabe", str(repo / "out")]) == 1
    capsys.readouterr()


def test_lauf_ohne_herkunft_selbstpfeil_und_luecke(repo):
    z = dict(cid="1f1d3082-9410-6bb7-8003-1c88c36fe733", eltern=None, schritt=1, source="loop", start=False,
             zeit=cb.uuid6_zeit("1f1d3082-9410-6bb7-8003-1c88c36fe733"), knoten=["a_node"])
    d = cb.lauf_aus_checkpoints(repo / "x.sqlite", "t", [z], [], 0, None)
    assert (d["linien"][0]["von"], d["linien"][0]["nach"]) == ("a_node", "a_node")
    assert len(d["linien"]) == 1
    assert any(l["grund"] == cb.HERKUNFT_FEHLT for l in d["luecken"])


def test_lauf_id_bricht_nicht_aus_der_kommentarzeile(repo, capsys, lauf_db):
    db, _ = lauf_db
    ordner = db.parent / "graph_laeufe"
    ordner.mkdir()
    boese = "eins\r\n  n0->>n0: erfunden\u2028zwei"
    (ordner / "t-1__eins.json").write_text(json.dumps(
        {"run_id": boese, "started_at": "2000-01-01T00:00:00+00:00"}), encoding="utf-8")
    pfade, d = ausgabe(repo, capsys, ["lauf", "--thread", "t-1"])
    assert d["laeufe"][0]["run_id"] == boese
    zeilen = pfade[0].read_text(encoding="utf-8").split("\n")
    assert [z for z in zeilen if "Lauf-IDs: " in z and z.startswith("%%")] == [
        "%% Lauf-IDs: eins   n0->>n0: erfunden zwei"]
    assert not any(z.strip().startswith("n0->>n0: erfunden") for z in zeilen)
    assert len([z for z in zeilen if "erfunden" in z]) == 2  # Kommentar und maskierter Titel


@pytest.mark.parametrize("quelle", ["auto", "langfuse"])
def test_lauf_kennung_bei_langfuse_exit1(repo, capsys, monkeypatch, backend, quelle):
    def verboten(*a, **k):
        raise AssertionError("zweite Quelle gefragt")
    monkeypatch.setattr(backend, "_anfrage", verboten)
    args = ["lauf", "--thread", "t", "--quelle", quelle, "--lauf", "eins", "--ausgabe", str(repo / "out")]
    assert cb.main(args) == 1
    err = capsys.readouterr().err
    assert "Kein Zieher-Ergebnis, daher kein Bild" in err
    assert "--lauf geht bei Langfuse nicht: Quelle schneidet nicht nach Lauf" in err
    assert not list(repo.rglob("*.widget.html"))


def cp_zeile(n, knoten, eltern, source="loop", start=False):
    """Synthetische Checkpoint-Zeile; Kennung als UUIDv6 mit fortlaufender Zeit."""
    cid = "1f1d3082-94%02x-6bb7-8003-1c88c36fe733" % n
    return dict(cid=cid, eltern=eltern, schritt=n, source=source, start=start, zeit=cb.uuid6_zeit(cid), knoten=knoten)


def test_lauf_parallel_keine_kante_zwischen_knoten(repo):
    z0 = cp_zeile(0, [], None, "input", True)
    z1 = cp_zeile(1, ["a_node"], z0["cid"])
    z2 = cp_zeile(2, ["c_node", "b_node"], z1["cid"])
    z2["knoten"].sort()  # wie checkpoints_lesen
    z3 = cp_zeile(3, ["d_node"], z2["cid"])
    z4 = cp_zeile(4, ["e_node"], z3["cid"])
    d = cb.lauf_aus_checkpoints(repo / "x.sqlite", "t", [z0, z1, z2, z3, z4], [], 0, None)
    assert [(e["von"], e["nach"]) for e in d["linien"]] == [
        ("__start__", "a_node"), ("a_node", "b_node"), ("a_node", "c_node"),
        ("d_node", "d_node"), ("d_node", "e_node")]
    assert ("b_node", "c_node") not in [(e["von"], e["nach"]) for e in d["linien"]]
    gruende = [(l["grund"], l["zeile"]) for l in d["luecken"]]
    text = "Reihenfolge in Schritt 2 nicht belegt: b_node, c_node"
    assert (text, z2["cid"] + "@2") in gruende and (text, z3["cid"] + "@3") in gruende


def test_lauf_parallel_schnitt_setzt_nicht_auf_gruppe(repo):
    z0 = cp_zeile(0, [], None, "input", True)
    z1 = cp_zeile(1, ["a_node", "b_node"], z0["cid"])
    z2 = cp_zeile(2, ["c_node"], z1["cid"])
    grenze = cb.iso(z2["zeit"] - (z2["zeit"] - z1["zeit"]) / 2)
    ordner = repo / "graph_laeufe"
    ordner.mkdir()
    for run, von, bis in (("eins", cb.iso(z0["zeit"]), grenze), ("zwei", grenze, None)):
        (ordner / ("t__" + run + ".json")).write_text(json.dumps(dict(
            run_id=run, started_at=von, ende=dict(finished_at=bis, exit_code=0) if bis else None)), encoding="utf-8")
    d = cb.lauf_aus_checkpoints(repo / "x.sqlite", "t", [z0, z1, z2], [], 0, "zwei")
    assert [(e["von"], e["nach"]) for e in d["linien"]] == [("c_node", "c_node")]
    assert "von_beleg" not in d["linien"][0]
    assert any(l["grund"] == "Reihenfolge in Schritt 1 nicht belegt: a_node, b_node" for l in d["luecken"])


def test_lauf_parallel_echter_graph(repo, capsys):
    import operator
    from typing import Annotated, TypedDict

    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph

    class Zustand(TypedDict):
        s: Annotated[list, operator.add]

    g = StateGraph(Zustand)
    for name in ("a_node", "b_node", "c_node", "d_node"):
        g.add_node(name, lambda s: {"s": [FREMD]})
    g.add_edge(START, "a_node")
    g.add_edge("a_node", "b_node")
    g.add_edge("a_node", "c_node")
    g.add_edge("b_node", "d_node")
    g.add_edge("c_node", "d_node")
    g.add_edge("d_node", END)
    db = repo / "par.sqlite"
    conn = sqlite3.connect(str(db), check_same_thread=False)
    g.compile(checkpointer=SqliteSaver(conn)).invoke({"s": []}, {"configurable": {"thread_id": "p"}})
    conn.close()
    pfade, d = ausgabe(repo, capsys, ["lauf", "--thread", "p", "--checkpoint-db", str(db), "--quelle", "checkpoints"])
    assert [(e["von"], e["nach"]) for e in d["linien"]] == [
        ("__start__", "a_node"), ("a_node", "b_node"), ("a_node", "c_node"), ("d_node", "d_node")]
    assert len([l for l in d["luecken"] if l["grund"].startswith("Reihenfolge in Schritt 2")]) == 2
    assert not any(l["grund"].startswith("aktiviert") for l in d["luecken"])
    assert FREMD not in alle_ausgaben(pfade)


def test_aktivierung_bei_abzweig_luecke_statt_aussage():
    z0 = cp_zeile(0, ["a_node"], None)
    z1 = cp_zeile(1, ["b_node"], z0["cid"])
    z2 = cp_zeile(2, ["c_node"], z0["cid"])  # Abzweig vom selben Eltern-Checkpoint
    erg = cb.aktivierungs_luecken([z0, z1, z2], [(z0["cid"], "branch:to:x_node")], "q")
    assert [l["grund"] for l in erg] == ["Aktivierung nicht geprüft: Checkpoints nicht linear"]


def test_aktivierung_update_und_halt_offset():
    """Muster aus ticket-825: Update-Zeilen liegen zwischen Aktivierung und Ausführung."""
    z = [cp_zeile(0, ["a_node"], None)]
    for n, knoten, source in ((1, ["h_node"], "loop"), (2, ["b_node"], "loop"), (3, [], "update"),
                              (4, [], "update"), (5, ["c_node"], "loop")):
        z.append(cp_zeile(n, knoten, z[-1]["cid"], source))
    schreib = [(z[0]["cid"], "branch:to:b_node"), (z[0]["cid"], "__interrupt__"),
               (z[1]["cid"], "branch:to:c_node"), (z[2]["cid"], "branch:to:c_node")]
    assert cb.aktivierungs_luecken(z, schreib, "q") == []
    assert cb.aktivierungs_luecken(z, [(z[2]["cid"], "branch:to:x_node")], "q")[0]["grund"] == \
        "aktiviert, Ausführung nicht belegt: x_node"


def test_lauf_ohne_quittung_exit1_ohne_rahmen(repo, capsys, lauf_db):
    assert cb.main(["lauf", "--thread", "t-1", "--lauf", "eins", "--ausgabe", str(repo / "out")]) == 1
    err = capsys.readouterr().err
    assert "Kein Zieher-Ergebnis, daher kein Bild" in err
    assert "--lauf braucht eine Quittung, die die Kennung kennt: eins" in err
    assert not list(repo.rglob("*.widget.html"))


def test_lauf_linien_folgen_den_eltern():
    z0 = cp_zeile(0, [], None, "input", True)
    a = cp_zeile(1, ["a_node"], z0["cid"])
    b = cp_zeile(2, ["b_node"], a["cid"])
    c = cp_zeile(3, ["c_node"], a["cid"])  # Abzweig: Nachbarzeile ist b, Eltern ist a
    u = cp_zeile(4, [], c["cid"], "update")
    d_z = cp_zeile(5, ["d_node"], u["cid"])  # Update ohne Knoten wird übersprungen
    fremd = cp_zeile(6, ["e_node"], "1f1d3082-94ff-6bb7-8003-1c88c36fe733")  # Eltern fehlt in Quelle
    d = cb.lauf_aus_checkpoints(Path("x.sqlite"), "t", [z0, a, b, c, u, d_z, fremd], [], 0, None)
    assert [(e["von"], e["nach"]) for e in d["linien"]] == [
        ("__start__", "a_node"), ("a_node", "b_node"), ("a_node", "c_node"),
        ("c_node", "d_node"), ("e_node", "e_node")]
    assert d["linien"][2]["von_beleg"] == a["cid"] + "@1"
    assert d["linien"][3]["von_beleg"] == c["cid"] + "@3"
    assert (cb.HERKUNFT_FEHLT, fremd["cid"] + "@6") in [(l["grund"], l["zeile"]) for l in d["luecken"]]


def test_lauf_echter_abzweig_ohne_linie_zwischen_zweigen(repo, capsys):
    from typing import TypedDict

    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph

    class Zustand(TypedDict):
        n: int

    g = StateGraph(Zustand)
    for name in ("a_node", "b_node", "c_node"):
        g.add_node(name, lambda s: {"n": s["n"] + 1})
    g.add_edge(START, "a_node")
    g.add_edge("a_node", "b_node")
    g.add_edge("b_node", "c_node")
    g.add_edge("c_node", END)
    db = repo / "ast.sqlite"
    conn = sqlite3.connect(str(db), check_same_thread=False)
    app = g.compile(checkpointer=SqliteSaver(conn))
    cfg = {"configurable": {"thread_id": "f"}}
    app.invoke({"n": 0}, cfg)
    nach_a = next(s for s in app.get_state_history(cfg) if s.metadata["step"] == 1)
    app.invoke(None, nach_a.config)
    conn.close()
    _, d = ausgabe(repo, capsys, ["lauf", "--thread", "f", "--checkpoint-db", str(db), "--quelle", "checkpoints"])
    assert [(e["von"], e["nach"]) for e in d["linien"]] == [
        ("__start__", "a_node"), ("a_node", "b_node"), ("b_node", "c_node"),
        ("a_node", "b_node"), ("b_node", "c_node")]
    assert any(l["grund"] == "Aktivierung nicht geprüft: Checkpoints nicht linear" for l in d["luecken"])


def test_lauf_sha_abweichung_exit1_ohne_rahmen(repo, capsys, monkeypatch):
    db = repo / "wechsel.sqlite"
    db.write_bytes(b"vorher")
    echt = shutil.copyfile

    def kopie(von, nach):
        ziel = echt(von, nach)
        db.write_bytes(b"nachher")  # gleiche Rolle wie ein paralleler SQLite-Checkpoint
        return ziel
    monkeypatch.setattr(cb.shutil, "copyfile", kopie)
    assert cb.main(["lauf", "--thread", "t", "--checkpoint-db", str(db), "--ausgabe", str(repo / "out")]) == 1
    err = capsys.readouterr().err
    assert "Kein Zieher-Ergebnis, daher kein Bild" in err and "SHA-256" in err
    assert not list(repo.rglob("*.widget.html"))
    assert not list((repo / "_runtime").glob("codebild_lauf_*"))


def test_uuid6_zeit_gegen_bekannten_stand():
    # ts aus dem Langgraph-Format: die UUIDv6 trägt 2026-10-28T19:45:43.052 auf die Mikrosekunde.
    zeit = cb.uuid6_zeit("1f1d3082-9410-6bb7-8003-1c88c36fe733")
    assert zeit.isoformat().startswith("2026-10-28T19:45:43")
    with pytest.raises(cb.ZiehFehler):
        cb.uuid6_zeit("12345678-1234-4234-8234-123456789012")


def beobachtung(i, name, typ="CHAIN", schritt=None, start="2026-10-28T19:38:0%d.000Z", ende="2026-10-28T19:38:0%d.500Z", **extra):
    meta = {"thread_id": "t"}
    if typ == "CHAIN" and schritt is not None:
        meta["langgraph_step"] = schritt
    elif schritt is not None:
        meta["attributes.langsmith.metadata.langgraph_step"] = schritt
    return dict(id="o%d" % i, name=name, type=typ, startTime=start % i if "%" in start else start,
                endTime=ende % i if "%" in ende else ende, metadata=meta, statusMessage=None, **extra)


@pytest.fixture
def backend(monkeypatch):
    sb = cb.skript_modul("spuren_backend")
    monkeypatch.delenv("KS_SPUREN_BACKEND", raising=False)
    return sb


def test_lauf_langfuse_nicht_bereinigt_kein_io(repo, capsys, monkeypatch, backend):
    daten = [
        beobachtung(0, "LangGraph", start="2026-10-28T19:38:00.000Z", ende="2026-10-28T19:45:00.000Z"),
        beobachtung(1, "LangGraph", "SPAN", start="2026-10-28T19:38:00.000Z", ende="2026-10-28T19:45:00.000Z"),
        beobachtung(2, "plan_node", "CHAIN", 1, input=FREMD, output=FREMD),
        beobachtung(3, "plan_node", "SPAN", 1),
        dict(beobachtung(4, "halt_node", "CHAIN", 2), statusMessage="(Interrupt(value='" + FREMD + "')"),
        beobachtung(5, "LangGraph", start="2026-10-28T19:50:00.000Z", ende="2026-10-28T19:51:00.000Z"),
        beobachtung(6, "halt_node", "CHAIN", 2, start="2026-10-28T19:50:01.000Z", ende="2026-10-28T19:50:02.000Z"),
        beobachtung(7, "route_nach_plan"),
    ]
    anfragen = []

    def anfrage(methode, pfad, params=None, body=None):
        anfragen.append((methode, pfad, params))
        return {"data": daten, "meta": {}}
    monkeypatch.setattr(backend, "_anfrage", anfrage)
    pfade, d = ausgabe(repo, capsys, ["lauf", "--thread", "t", "--quelle", "langfuse"])
    assert d["quelle_art"] == "langfuse" and len(anfragen) == 1
    methode, pfad, params = anfragen[0]
    assert (methode, pfad) == ("GET", "/api/public/v2/observations")
    assert d["linien"][0]["von"] == "LangGraph" and d["linien"][0]["von_beleg"] == "o0"
    assert "Eingang" not in alle_ausgaben(pfade)
    assert not any(l["grund"] == cb.HERKUNFT_FEHLT for l in d["luecken"])
    assert params["fields"] == "core,basic,metadata" and params["limit"] == backend.SEITE_LIMIT
    trace = hashlib.sha256(b"t").hexdigest()[:32]
    assert trace in params["filter"]
    assert [(e["nach"], e["typ"]) for e in d["linien"]] == [
        ("plan_node", "CHAIN"), ("plan_node", "SPAN"), ("halt_node", "CHAIN"), ("halt_node", "CHAIN")]
    assert d["spans_doppelt"] == {"gesamt": 2, "zwillinge": 1, "gleicher_schritt": 1}
    assert d["wurzeln"] == 3 and len(d["halte"]) == 1
    gruende = " | ".join(l["grund"] for l in d["luecken"])
    assert "Spans doppelt: 2" in gruende and "Pause zwischen LangGraph-Wurzeln: 300.000 s" in gruende
    assert all(e["datei"] == "langfuse:trace/" + trace and e["zeile"].startswith("o") for e in d["linien"])
    gesamt = alle_ausgaben(pfade)
    assert FREMD not in gesamt and "Interrupt(" not in gesamt
    assert "Halt" in pfade[0].read_text(encoding="utf-8")


def test_lauf_langfuse_parallel_keine_kante(repo, capsys, monkeypatch, backend):
    def knoten(i, name, schritt, eltern, typ="CHAIN"):
        return dict(beobachtung(i, name, typ, schritt), parentObservationId=eltern)
    daten = [
        beobachtung(0, "LangGraph", start="2026-10-28T19:38:00.000Z", ende="2026-10-28T19:39:00.000Z"),
        knoten(1, "a_node", 1, "o0"), knoten(2, "c_node", 2, "o0"), knoten(3, "b_node", 2, "o0"),
        knoten(4, "d_node", 3, "o0"), knoten(5, "e_node", 4, "o0"),
        # Anderer Prozess, gleicher Schritt: nicht parallel zu Schritt 4.
        knoten(6, "f_node", 4, "o9"),
        # SPAN ohne Schritt: bleibt Linie, als Zeitfolge benannt.
        knoten(7, "g_node", None, "o0", "SPAN"),
    ]
    monkeypatch.setattr(backend, "_anfrage", lambda *a, **k: {"data": daten})
    pfade, d = ausgabe(repo, capsys, ["lauf", "--thread", "t", "--quelle", "langfuse"])
    assert [(e["von"], e["nach"]) for e in d["linien"]] == [
        ("LangGraph", "a_node"), ("a_node", "c_node"), ("a_node", "b_node"), ("d_node", "d_node"),
        ("d_node", "e_node"), ("e_node", "f_node"), ("f_node", "g_node")]
    text_l = "Reihenfolge in Schritt 2 nicht belegt: b_node, c_node"
    assert [l["zeile"] for l in d["luecken"] if l["grund"] == text_l] == ["o2", "o4"]
    assert not any("Schritt 4 nicht belegt" in l["grund"] for l in d["luecken"])
    span = d["linien"][-1]
    assert span["folge"] == "zeit" and "Zeitfolge" in span["anzeige"] and "None" not in span["anzeige"]
    assert d["linien"][0]["folge"] == "schritt"
    assert "Zeitfolge" in pfade[0].read_text(encoding="utf-8")


def test_lauf_langfuse_abgeschnitten_ist_luecke(repo, capsys, monkeypatch, backend):
    seiten = []

    def anfrage(methode, pfad, params=None, body=None):
        seiten.append(params.get("cursor"))
        return {"data": [beobachtung(1, "plan_node", "CHAIN", 1)], "meta": {"cursor": "weiter"}}
    monkeypatch.setattr(backend, "_anfrage", anfrage)
    _, d = ausgabe(repo, capsys, ["lauf", "--thread", "t", "--quelle", "langfuse"])
    assert len(seiten) == backend.MAX_SEITEN and seiten[1] == "weiter"
    # Ohne Wurzel in der Quelle: erster Knoten zeigt auf sich, die Lücke sagt warum.
    assert (d["linien"][0]["von"], d["linien"][0]["nach"]) == ("plan_node", "plan_node")
    assert any(l["grund"] == cb.HERKUNFT_FEHLT for l in d["luecken"])
    assert any("abgeschnitten" in l["grund"] for l in d["luecken"])


@pytest.mark.parametrize("fall", ["getrennt", "zwillinge", "ohne_wurzel", "selbstpfeil", "parallel"])
def test_langfuse_zeitfolge_ueber_lauf_grenze(repo, capsys, monkeypatch, backend, fall):
    daten = [
        beobachtung(0, "LangGraph", ende="2026-10-28T19:38:02.000Z"),
        beobachtung(1, "a_node", schritt=1, parentObservationId="o0"),
        beobachtung(3, "LangGraph", ende="2026-10-28T19:38:09.000Z"),
        beobachtung(4, "b_node", schritt=2, parentObservationId="o3"),
        beobachtung(5, "c_node", schritt=3, parentObservationId="o3"),
    ]
    if fall == "zwillinge":
        daten[0]["endTime"] = "2026-10-28T19:38:06.000Z"
        daten.insert(1, beobachtung(2, "LangGraph", "SPAN", ende="2026-10-28T19:38:04.000Z"))
    elif fall == "ohne_wurzel":
        daten = [b for b in daten if b["name"] != "LangGraph"]
    elif fall == "selbstpfeil":
        daten[3]["name"] = "a_node"
    elif fall == "parallel":
        daten[4]["metadata"]["langgraph_step"] = 2
    monkeypatch.setattr(backend, "_anfrage", lambda *a, **k: {"data": daten})
    pfade, d = ausgabe(repo, capsys, ["lauf", "--thread", "t", "--quelle", "langfuse"])
    markiert = [i for i, e in enumerate(d["linien"]) if e.get("ueber_lauf_grenze")]
    erwartet = [] if fall in ("zwillinge", "ohne_wurzel") else [1, 2] if fall == "parallel" else [1]
    assert markiert == erwartet
    for i, e in enumerate(d["linien"]):
        if i in erwartet:
            assert e["folge"] == "zeit" and e["ueber_lauf_grenze"] is True
            assert e["anzeige"].startswith("CHAIN · Zeitfolge über Lauf-Grenze · Schritt 2 · ")
        else:
            assert e["folge"] == "schritt" and "ueber_lauf_grenze" not in e
    if fall == "selbstpfeil":
        assert d["linien"][1]["von"] == d["linien"][1]["nach"] == "a_node"
    if fall == "parallel":
        assert d["linien"][1]["von"] == d["linien"][2]["von"] == "a_node"
    if fall == "ohne_wurzel":
        assert any(l["grund"] == "Lauf-Grenze nicht in Quelle" for l in d["luecken"])
    text = pfade[0].read_text(encoding="utf-8")
    pfeile = [z for z in text.splitlines() if ">>" in z]
    assert len(pfeile) == 3
    assert [i for i, z in enumerate(pfeile) if "-->>" in z] == erwartet


def test_langfuse_zeitfolge_ohne_schritt_gestrichelt(repo, capsys, monkeypatch, backend):
    daten = [beobachtung(0, "LangGraph"), beobachtung(1, "a_node", "SPAN")]
    monkeypatch.setattr(backend, "_anfrage", lambda *a, **k: {"data": daten})
    pfade, d = ausgabe(repo, capsys, ["lauf", "--thread", "t", "--quelle", "langfuse"])
    assert d["linien"][0]["folge"] == "zeit"
    assert "ueber_lauf_grenze" not in d["linien"][0]
    assert "-->>" in pfade[0].read_text(encoding="utf-8")


def test_langfuse_zeitfolge_grenze_ohne_schritt_ohne_none(repo, capsys, monkeypatch, backend):
    daten = [
        beobachtung(0, "LangGraph", ende="2026-10-28T19:38:02.000Z"),
        beobachtung(1, "a_node", schritt=1, parentObservationId="o0"),
        beobachtung(3, "LangGraph", ende="2026-10-28T19:38:09.000Z"),
        beobachtung(4, "b_node", parentObservationId="o3"),
    ]
    monkeypatch.setattr(backend, "_anfrage", lambda *a, **k: {"data": daten})
    _, d = ausgabe(repo, capsys, ["lauf", "--thread", "t", "--quelle", "langfuse"])
    grenz = [e for e in d["linien"] if e.get("ueber_lauf_grenze")]
    assert len(grenz) == 1
    assert grenz[0]["anzeige"].startswith("CHAIN · Zeitfolge über Lauf-Grenze · ")
    assert "None" not in grenz[0]["anzeige"] and "Schritt" not in grenz[0]["anzeige"]


def test_checkpoint_bild_bleibt_durchgezogen(repo, capsys, lauf_db):
    pfade, d = ausgabe(repo, capsys, ["lauf", "--thread", "t-1"])
    assert all("ueber_lauf_grenze" not in e and "folge" not in e for e in d["linien"])
    text = pfade[0].read_text(encoding="utf-8")
    assert "-->>" not in text
    assert len([z for z in text.splitlines() if "->>" in z]) == len(d["linien"])


@pytest.mark.parametrize("quelle", ["auto", "langfuse"])
def test_lauf_keine_quelle_exit1(repo, capsys, monkeypatch, backend, quelle):
    for name in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert cb.main(["lauf", "--thread", "t", "--quelle", quelle, "--ausgabe", str(repo / "out")]) == 1
    err = capsys.readouterr().err
    assert "Kein Zieher-Ergebnis, daher kein Bild" in err and "zweite Quelle nicht erreichbar" in err
    assert not list(repo.rglob("*.widget.html"))


def test_lauf_auto_mit_checkpoints_fragt_zweite_quelle_nicht(repo, capsys, monkeypatch, backend, lauf_db):
    def verboten(*a, **k):
        raise AssertionError("zweite Quelle gefragt")
    monkeypatch.setattr(backend, "_anfrage", verboten)
    _, d = ausgabe(repo, capsys, ["lauf", "--thread", "t-1"])
    assert d["quelle_art"] == "checkpoints"


def test_lauf_auto_ohne_datei_zeigt_quellwechsel(repo, capsys, monkeypatch, backend):
    monkeypatch.setattr(backend, "_anfrage", lambda *a, **k: {"data": [beobachtung(1, "plan_node", "CHAIN", 1)]})
    _, d = ausgabe(repo, capsys, ["lauf", "--thread", "t"])
    assert d["quelle_art"] == "langfuse"
    assert any(l["grund"].startswith("Erste Quelle nicht nutzbar") for l in d["luecken"])


def test_lauf_vorgabe_thread_aus_ticket_zweig(repo, capsys, monkeypatch, backend):
    git(repo, "checkout", "-qb", "ticket/42-kurz")
    monkeypatch.setattr(backend, "_anfrage", lambda *a, **k: {"data": [beobachtung(1, "plan_node", "CHAIN", 1)]})
    _, d = ausgabe(repo, capsys, ["lauf"])
    assert d["thread"] == "ticket-42"


def transkript(pfad):
    """Falle api-request-blob, Doppel-tool_use, Zustands- und Nachrichtentext als Fremdwert."""
    zeilen = [
        dict(type="custom-title", customTitle=FREMD),
        dict(type="user", timestamp="2026-10-30T13:16:00.000Z", origin=dict(kind="human"),
             message=dict(content=FREMD)),
        dict(type="assistant", timestamp="2026-10-30T13:16:01.000Z", message=dict(content=[
            dict(type="text", text=FREMD),
            dict(type="tool_use", id="t1", name="Bash", input=dict(command=FREMD))])),
        dict(type="assistant", timestamp="2026-10-30T13:16:01.500Z", message=dict(content=[
            dict(type="tool_use", id="t1", name="Bash", input=dict(command=FREMD))])),
        dict(type="api-request-blob", message=dict(content=[
            dict(type="tool_use", id="t9", name="Geist", input=dict(command=FREMD))])),
        dict(type="user", timestamp="2026-10-30T13:16:02.000Z", message=dict(content=[
            dict(type="tool_result", tool_use_id="t1", content=FREMD)])),
        dict(type="assistant", timestamp="2026-10-30T13:16:03.000Z", message=dict(content=[
            dict(type="tool_use", id="t2", name="Agent", input=dict(prompt=FREMD)),
            dict(type="tool_use", id="t3", name="Agent", input=dict(prompt=FREMD))])),
        dict(type="user", timestamp="2026-10-30T13:16:04.000Z", origin=dict(kind="peer"),
             message=dict(content=[dict(type="text", text=FREMD)])),
        dict(type="user", timestamp="2026-10-30T13:16:06.000Z", message=dict(content=FREMD)),
    ]
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("\n".join(json.dumps(z) for z in zeilen) + "\n{kaputt\n", encoding="utf-8")
    sub = pfad.parent / pfad.stem / "subagents"
    sub.mkdir(parents=True)
    (sub / "agent-a1.meta.json").write_text(json.dumps(
        dict(agentType="bauer", description=FREMD, model="m", toolUseId="t2")), encoding="utf-8")
    (sub / "agent-a1.jsonl").write_text(json.dumps(dict(timestamp="2026-10-30T13:16:05.000Z", text=FREMD)) + "\n",
                                        encoding="utf-8")


def test_sitzung_nur_metadaten_zaehlung(repo, capsys, tmp_path):
    t = tmp_path / "t/abc.jsonl"
    transkript(t)
    pfade, d = ausgabe(repo, capsys, ["sitzung", "--datei", str(t)])
    assert d["bildart"] == "UML-Sequenz" and d["quelle_art"] == "transkript-metadaten"
    assert d["ereignisse"] == 6 and d["werkzeug_ereignisse"] == 3 and d["nachrichten"] == 3
    fehlt = [e for e in d["linien"] if e["von"] == cb.ORIGIN_FEHLT]
    assert d["origin_kind_fehlt"] == len(fehlt) == 1 and fehlt[0]["origin_kind"] is None
    assert [l["zeile"] for l in d["luecken"] if l["grund"] == cb.ORIGIN_FEHLT] == [fehlt[0]["zeile"]]
    assert "ohne Art" not in alle_ausgaben(pfade)
    assert [h["agent_id"] for h in d["helfer"]] == ["a1"] and d["helfer"][0]["ende"]
    nach = [e["nach"] for e in d["linien"]]
    assert "Helfer bauer a1" in nach and "Geist" not in nach and "Bash" in nach
    gruende = [l["grund"] for l in d["luecken"]]
    assert "Aufruf ohne Helfer-Datei" in gruende and "Zeile nicht lesbar" in gruende
    assert d["linien"][0]["nachrichtenlaenge"] == len(FREMD) and d["linien"][0]["origin_kind"] == "human"
    assert all(e["datei"] == t.as_posix() and isinstance(e["zeile"], int) for e in d["linien"])
    gesamt = alle_ausgaben(pfade)
    assert FREMD not in gesamt and "description" not in gesamt


def test_sitzung_agent_type_fehlt_ist_luecke(repo, capsys, tmp_path):
    t = tmp_path / "t/abc.jsonl"
    transkript(t)
    (t.parent / "abc/subagents/agent-a2.meta.json").write_text(json.dumps(
        dict(description=FREMD, toolUseId="t3")), encoding="utf-8")
    pfade, d = ausgabe(repo, capsys, ["sitzung", "--datei", str(t)])
    assert cb.AGENT_FEHLT + " a2" in [e["nach"] for e in d["linien"]]
    assert d["agent_type_fehlt"] == 1
    linie = next(e for e in d["linien"] if e["nach"].startswith(cb.AGENT_FEHLT))
    assert [l["zeile"] for l in d["luecken"] if l["grund"] == cb.AGENT_FEHLT] == [linie["zeile"]]
    gesamt = alle_ausgaben(pfade)
    assert "Helfer None" not in gesamt and FREMD not in gesamt


def test_sitzung_mehrere_exit2_mit_kennungen(repo, capsys, tmp_path, monkeypatch):
    basis = tmp_path / "Bau_System.worktrees"
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(basis))
    monkeypatch.setattr(cb.Path, "home", staticmethod(lambda: tmp_path / "heim"))
    name = str((basis / "679").resolve())
    for z in (":", "\\", "/", "_", "."):
        name = name.replace(z, "-")
    ordner = tmp_path / "heim/.claude/projects" / name
    transkript(ordner / "s1.jsonl")
    (ordner / "s2.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        cb.main(["sitzung", "--ticket", "679", "--ausgabe", str(repo / "out")])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "s1" in err and "s2" in err
    assert not list(repo.rglob("*.widget.html"))
    _, d = ausgabe(repo, capsys, ["sitzung", "--ticket", "679", "--sitzung", "s1"])
    assert d["sitzung"] == "s1"


PR_RUMPF = """Closes #7

## ⚠ SCOPE-ÄNDERUNG
Genau drei Werte: rein, verworfen, geparkt.

- rein:
- verworfen:
- geparkt:

## Prüfung
Kontra gehalten.
"""


def gh_ersatz(repo, monkeypatch, schliesst=True, rumpf=PR_RUMPF, plan_im_rumpf="BAUPLAN_X-01.md"):
    def antwort(root, *args):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der Suche
            return dict(nameWithOwner="Hans-Henschel/ks-bau")
        if args[:2] == ("issue", "view"):
            return dict(createdAt="2026-10-30T12:00:00Z", title="t",
                        body=("Plan: " + _REL_VORHABEN + "/bau-system/1500-t/") + plan_im_rumpf + "\nStand ticket-7",
                        comments=[dict(id="IC_1", createdAt="2026-10-30T13:00:00Z", body=(
                            "Hans sagt: „bleibt so“\nAlles verworfen weil " + "lang " * 40 + "\nNormale Zeile"))])
        if args[:2] == ("pr", "list"):
            return [dict(number=8, headRefName="ticket/7-kurz"), dict(number=9, headRefName="ticket/77-anders")]
        return dict(mergedAt="2026-10-30T15:00:00Z", createdAt="2026-10-30T14:00:00Z", body=rumpf,
                    commits=[dict(oid="a" * 40, messageHeadline="Marke geparkt", messageBody="",
                                  committedDate="2026-10-30T14:30:00Z")],
                    comments=[], closingIssuesReferences=[dict(number=7)] if schliesst else [])
    monkeypatch.setattr(cb, "gh_json", antwort)


def plan_datei(repo):
    p = repo / (_REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_X-01.md")
    p.parent.mkdir(parents=True)
    p.write_text("Kopf\nVariante gestrichen\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "-c", "core.hooksPath=", "commit", "-qm", "plan")


def test_marken_kette_ausschluss_eltern(repo, capsys, monkeypatch):
    plan_datei(repo)
    gh_ersatz(repo, monkeypatch)
    pfade, d = ausgabe(repo, capsys, ["marken", "7"])
    assert d["bildart"] == "Entscheidungskette" and d["quelle_art"] == "marken"
    assert d["treffer"] == len(d["marken"])
    # Sieben Vorlagen-Treffer wie in der Messung: Kopf, Erklärung (3), Spiegelstriche (3).
    assert len(d["ausgeschlossen"]) == 7
    assert all(a["grund"] == cb.VORLAGE_GRUND and a["datei"] == "gh:pr/8" for a in d["ausgeschlossen"])
    text = pfade[0].read_text(encoding="utf-8")
    assert "Treffer / ausgeschlossen: %d / 7" % d["treffer"] in text
    zeiten = [cb.zeit_utc(m["zeit"]) for m in d["marken"]]
    assert zeiten == sorted(zeiten)
    # PR-Marken haben strukturierte Eltern, alle anderen sind Lücke mit Zahl.
    assert d["marken_mit_eltern"] == 2
    eltern = [e for e in d["linien"] if e["von"] == "Issue #7"]
    assert len(eltern) == 2 and all(e["label"] == "closingIssuesReferences" for e in eltern)
    assert any("Eltern-Knoten fehlt in Quelle: " in l["grund"] for l in d["luecken"])
    assert any(l["grund"] == "PR aus anderem Zweig nicht gelesen" for l in d["luecken"])
    orte = {m["datei"] for m in d["marken"]}
    assert {"gh:issue/7", "gh:issue/7#comment-IC_1", "gh:pr/8", _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_X-01.md"} == orte
    commit = next(m for m in d["marken"] if m["marke"] == "geparkt")
    assert commit["zeile"] == "commit-" + "a" * 12 + ":1"
    plan = next(m for m in d["marken"] if m["marke"] == "gestrichen")
    assert plan["zeile"] == "2" and plan["zeit"]
    hans = next(m for m in d["marken"] if m["marke"] == "hans")
    assert hans["grund"] == "Grund fehlt in Quelle" and "Grund fehlt in Quelle" in text
    lang = next(m for m in d["marken"] if m["marke"] == "verworfen")
    assert lang["text"].endswith("lang") and len(lang["text"]) > cb.MARKE_ANZEIGE
    assert lang["text"] not in text and lang["text"][:cb.MARKE_ANZEIGE] + "…" in text
    box = next(b for b in d["boxen"] if b["id"] == lang["id"])
    assert lang["text"] in box["name"] and "…" not in box["name"]
    assert "grund" not in lang


def test_marken_teilweise_gefuellte_vorlage(repo, capsys, monkeypatch):
    plan_datei(repo)
    rumpf = "## ⚠ SCOPE-ÄNDERUNG\nErklärung rein\n\n- rein: Punkt A\n- verworfen:\n- geparkt:\n"
    gh_ersatz(repo, monkeypatch, schliesst=False, rumpf=rumpf)
    _, d = ausgabe(repo, capsys, ["marken", "7"])
    assert [a["zeile"] for a in d["ausgeschlossen"]] == ["5", "6"]
    assert d["marken_mit_eltern"] == 0
    assert any(m["datei"] == "gh:pr/8" and m["marke"] == "scope-kopf" for m in d["marken"])


def test_marken_commit_liste_an_der_grenze(repo, capsys, monkeypatch):
    plan_datei(repo)
    gh_ersatz(repo, monkeypatch)
    echt = cb.gh_json

    def voll(root, *args):
        antwort = echt(root, *args)
        if args[:2] == ("pr", "view"):
            antwort["commits"] = antwort["commits"] * cb.COMMIT_GRENZE
        return antwort
    monkeypatch.setattr(cb, "gh_json", voll)
    _, d = ausgabe(repo, capsys, ["marken", "7"])
    assert any(l["datei"] == "gh:pr/8" and l["grund"].startswith("Liste an der Grenze: 100 Commits")
               for l in d["luecken"])


def test_marken_plan_fehlt_ist_luecke(repo, capsys, monkeypatch):
    gh_ersatz(repo, monkeypatch)
    _, d = ausgabe(repo, capsys, ["marken", "7"])
    assert any(l["grund"] == "Plan nicht gefunden: BAUPLAN_X-01.md" for l in d["luecken"])


def test_marken_gh_scheitert_exit1(repo, capsys, monkeypatch):
    echt = subprocess.run

    def lauf(cmd, **k):
        if cmd[0] == "gh":
            return subprocess.CompletedProcess(cmd, 1, "", "nicht angemeldet")
        return echt(cmd, **k)
    monkeypatch.setattr(cb.subprocess, "run", lauf)
    assert cb.main(["marken", "7", "--ausgabe", str(repo / "out")]) == 1
    err = capsys.readouterr().err
    assert "Kein Zieher-Ergebnis, daher kein Bild" in err and "nicht angemeldet" in err
    assert not list(repo.rglob("*.widget.html"))


@pytest.mark.parametrize("fall", ["lauf", "sitzung", "marken"])
def test_quell_zieher_ueber_l1_exit1(repo, capsys, monkeypatch, backend, tmp_path, fall):
    monkeypatch.setattr(cb, "MAX_ZEICHEN", 5)
    args = {"sitzung": ["sitzung", "--datei", str(tmp_path / "t/abc.jsonl")], "marken": ["marken", "7"],
            "lauf": ["lauf", "--thread", "t", "--quelle", "langfuse"]}[fall]
    transkript(tmp_path / "t/abc.jsonl")
    gh_ersatz(repo, monkeypatch)
    monkeypatch.setattr(backend, "_anfrage", lambda *a, **k: {"data": [beobachtung(1, "plan_node", "CHAIN", 1)]})
    assert cb.main([*args, "--ausgabe", str(repo / "out")]) == 1
    assert "50.000" in capsys.readouterr().err
    assert not list(repo.rglob("*.widget.html"))


def test_sequenz_beschriftung_ohne_semikolon_und_html():
    assert cb.slabel("a;b<c>#1") == "a#59;b#60;c#62;#35;1"
    assert cb.slabel("Lücke · C:/x_y (z)") == "Lücke · C:/x_y (z)"


def test_ab1_code_bild_ohne_bilanz(tmp_path, monkeypatch):
    import wartet_marke

    kopf = "## Stand 2027-01-01 (ticket-7) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)\ngeparkt: Feld"
    text = wartet_marke.bilanz_anhaengen(kopf, 7, "verworfen: nur erzaehlt")
    quelle = dict(datei="gh:issue/7", praefix="", zeit="2027-01-01T10:00:00Z", text=text, art="issue")
    monkeypatch.setattr(cb, "marken_quellen", lambda root, args, luecken: [quelle])
    d = cb.marken_ziehen(tmp_path, argparse.Namespace(nr=7, plan=None))
    assert [m["marke"] for m in d["marken"]] == ["geparkt"]
