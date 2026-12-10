"""Beispiel-Tests W-ABBAU-3 (SYS-SCHLANK-01, Beispiele 2 und 3).

Geschrieben vor dem Bau (Test-Schreiber, nicht Bauer, WFB-BEISPIELE-01). Vor dem
Bau duerfen sie rot sein. Beispiel 1 (ganzer Klon + Graph-Lauf) hat keinen Test.

Beispiel 2: pr_landen, MainTxnLock, _zweig_schloss unveraendert in
  scripts/welle_merge.py (Definitionen per ast gegen den merge-base gleich; seit
  W-ABBAU-4C nicht mehr der ganze Datei-Text); plan_fingerprint am im
  Issue #722 genannten neuen Ort erreichbar (Teil mit gh ueberspringt laut ohne gh).
Beispiel 3: Kopie von scripts/ ohne das frühere Sperrtafel-Modul: bench_live_plan_import.py
  mit --help, Exit und erste Ausgabezeile wie mit Datei.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 3 startet bench_live_plan_import.py als echten Prozess in Wegwerf-Repos ohne das frühere Sperrtafel-Modul, Beispiel 2 ruft git und gh; ein Import im selben Prozess bewiese den Start ohne Alt-Modul nicht",
    zustaendig="SYS-SCHLANK-01",
)

WURZEL =Path(__file__).resolve().parents[1]
SCRIPTS = WURZEL / "scripts"
WELLE_MERGE = SCRIPTS / "welle_merge.py"

GIT_ZEIT_S = 120
#: Modulname des gelöschten früheren Sperrtafel-Moduls (aus Teilen).
_WL = "welle" + "_locks"
SKRIPT_ZEIT_S = 120


def _git(*args):
    return subprocess.run(
        ["git", *args], cwd=str(WURZEL), capture_output=True, text=True,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        timeout=GIT_ZEIT_S)


def _merge_base():
    for ref in ("origin/main", "main"):
        r = _git("merge-base", ref, "HEAD")
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    return None


# ---------------------------------------------------------------- Beispiel 2

def _definitionen(quelle):
    """{name: ast.dump} der drei Bauteile, die #722 nutzt (ohne Zeilen-Angaben)."""
    import ast
    baum = ast.parse(quelle)
    return {n.name: ast.dump(n) for n in baum.body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))
            and n.name in ("pr_landen", "MainTxnLock", "_zweig_schloss")}


@pytest.mark.skipif(shutil.which("git") is None, reason="git fehlt")
def test_b2_welle_merge_unveraendert():
    # Seit W-ABBAU-4C (Lösch-Liste C) schrumpft die Datei selbst; unveraendert
    # bleiben muessen die drei Definitionen, nicht der ganze Datei-Text.
    quelle = WELLE_MERGE.read_text(encoding="utf-8")
    for name in ("pr_landen", "MainTxnLock", "_zweig_schloss"):
        assert re.search(r"(def|class)\s+%s\b|\b%s\s*=" % (name, name), quelle), (
            "%s fehlt in scripts/welle_merge.py" % name)
    basis = _merge_base()
    assert basis, "kein merge-base zu origin/main oder main gefunden"
    alt = _git("show", "%s:scripts/welle_merge.py" % basis)
    assert alt.returncode == 0, alt.stderr
    assert _definitionen(quelle) == _definitionen(alt.stdout), (
        "pr_landen/MainTxnLock/_zweig_schloss sind gegen den merge-base veraendert")


def _modul_aus_pfad(pfad):
    return Path(pfad).stem


def test_b2_plan_fingerprint_importierbar():
    r = subprocess.run(
        [sys.executable, "-c",
         "import plan_fingerprint; assert callable(plan_fingerprint.plan_fingerprint)"],
        cwd=str(SCRIPTS), capture_output=True, text=True, encoding="utf-8",
        errors="replace", stdin=subprocess.DEVNULL, timeout=SKRIPT_ZEIT_S)
    assert r.returncode == 0, r.stderr


# ---------------------------------------------------------------- Beispiel 3

SKRIPTE = ("bench_live_plan_import.py",)


def _hilfe(scripts_ordner, skript):
    r = subprocess.run(
        [sys.executable, str(scripts_ordner / skript), "--help"],
        cwd=str(scripts_ordner), capture_output=True, text=True,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        timeout=SKRIPT_ZEIT_S)
    ausgabe = (r.stdout or "").strip() or (r.stderr or "").strip()
    erste = ausgabe.splitlines()[0] if ausgabe else ""
    return r.returncode, erste, r.stderr


@pytest.fixture(scope="module")
def kopien(tmp_path_factory):
    basis = tmp_path_factory.mktemp("abbau3")
    ignor = shutil.ignore_patterns("__pycache__", "*.pyc")
    ordner = []
    for name in ("mit", "ohne"):
        wurzel = basis / name
        (wurzel / "agents").mkdir(parents=True)
        shutil.copytree(SCRIPTS, wurzel / "scripts", ignore=ignor)
        r = subprocess.run(
            ["git", "init", "-q", str(wurzel)], capture_output=True, text=True,
            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
            timeout=GIT_ZEIT_S)
        assert r.returncode == 0, r.stderr
        ordner.append(wurzel / "scripts")
    mit, ohne = ordner
    # Seit W-ABBAU-4D (#1004) fehlt das frühere Sperrtafel-Modul schon im Repo; beide Kopien
    # sind darum ohne das Modul, der Vergleich bleibt als Gegenprobe stehen.
    return mit, ohne


@pytest.mark.parametrize("skript", SKRIPTE)
def test_b3_laufen_ohne_sperrtafel_modul_wie_vorher(kopien, skript):
    mit, ohne = kopien
    assert not (mit / (_WL + ".py")).exists()
    assert not (ohne / (_WL + ".py")).exists()
    exit_mit, erste_mit, fehler_mit = _hilfe(mit, skript)
    assert exit_mit == 0, "Exit %s in der Mit-Kopie: %s" % (exit_mit, fehler_mit)
    exit_ohne, erste_ohne, fehler = _hilfe(ohne, skript)
    assert exit_ohne == 0, (
        "Exit %s statt 0 ohne das frühere Sperrtafel-Modul: %s" % (exit_ohne, fehler))
    assert erste_ohne == erste_mit, (
        "erste Ausgabe weicht ab: %r statt %r" % (erste_ohne, erste_mit))
    assert _WL not in fehler
