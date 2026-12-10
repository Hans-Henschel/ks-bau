"""Beispiele zur Abnahme, Ticket #2304 (Welle W5: Regel-Bestand statt fester Zahl).

Quelle: Plan E1 (Runde 7), Plan-Gegencheck R3,
`BAUPLAN_SYS-MERGE-RUND-01_W5-Feste-Erwartung.md`,
Abschnitt "Beispiele zur Abnahme" (1-4); Etappe E1 (Weg b2) und E3.
Geschrieben vor dem Bau; Tests fuer neues Verhalten duerfen heute rot sein.

Schnittstelle (Router-Festlegung 2026-11-21, alles in `tests/test_regelkarte_w_rk_5_beispiele.py`):
  - `REGELN_BEWUSST_ENTFERNT: frozenset[str]` (Dateinamen ohne Ordner), Modul-Global.
  - `_fehlende_regelnamen(root, basis_ref) -> list[str]`: sortierte Dateinamen (ohne Ordner, ohne
    `MEMORY.md`), die beim Abzweig-Commit (`git merge-base HEAD <basis_ref>`) unter `regeln/` standen und
    im Arbeitsstand AUF DER PLATTE fehlen, abzueglich `REGELN_BEWUSST_ENTFERNT`; wirft `RuntimeError`
    mit dem Ref-Namen, wenn der Ref nicht lesbar ist.
  - `_regel_boden(root) -> (ist, untergrenze)`: Ist = `.md` unter `<root>/regeln/` auf der Platte ohne
    `MEMORY.md`; Untergrenze = `REGELN_DATEIEN_VOR_PILOT - len(REGELN_BEWUSST_ENTFERNT)` (zur Laufzeit gelesen).
  - Der bestehende Test `test_beispiel_1_keine_regel_geloescht_zahl_unveraendert` prueft in zwei getrennten
    Asserts (1) `_fehlende_regelnamen(_REPO, "origin/main") == []` und (2) Ist >= Untergrenze.

Pruefung gegen eine andere Umsetzung: Umgebungsvariable `KS_T2304_W5_ZIEL` auf deren Pfad setzen;
Standard = der echte Test `tests/test_regelkarte_w_rk_5_beispiele.py`.

Alle Pruefungen laufen in Wegwerf-Repos (`tmp_path`, `git init`, echte Commits, Abzweig per Zweig;
der Basis-Ref `origin/main` wird dort per `git update-ref` auf den Abzweig gelegt).
Vorhanden heisst auf der Platte vorhanden: eine lokal geloeschte, nicht vorgemerkte Datei gilt als fehlend.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Beispiele brauchen echte Git-Repos mit echten Commits und einem Zweig "
                         "(merge-base gegen einen Abzweig); eine Attrappe belegte diese Grenze nicht",
    zustaendig="ticket-2304",
)

ROOT = Path(__file__).resolve().parents[1]
SKRIPTE = ROOT / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

from start_hilfe import verborgen_kwargs  # noqa: E402

ZIEL_TEST = Path(os.environ.get("KS_T2304_W5_ZIEL") or ROOT / "tests" / "test_regelkarte_w_rk_5_beispiele.py")
BODEN_TEST = "test_beispiel_1_keine_regel_geloescht_zahl_unveraendert"
GIT_S = 60


def _git(root, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
         *args],
        cwd=str(root), check=True, capture_output=True, text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, timeout=GIT_S, **verborgen_kwargs(),
    ).stdout


def _schreibe(root, rel, text="x\n"):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _modul():
    spec = importlib.util.spec_from_file_location("t2304_w5_regelkarte", ZIEL_TEST)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"W5-E1 nicht gebaut: Modul {ZIEL_TEST.name} nicht ladbar ({exc!r})")
    return mod


def _hole(mod, name):
    obj = getattr(mod, name, None)
    werkstatt = ZIEL_TEST.with_name(ZIEL_TEST.stem + "_werkstatt.py")
    if obj is None and name == BODEN_TEST and werkstatt.is_file():
        # Etappe 5.1b (#3547): der Boden-Test liegt auf der Werkstatt-Seite und liest die Hilfen ueber `_basis`.
        spec = importlib.util.spec_from_file_location("t2304_w5_regelkarte_werkstatt", werkstatt)
        wmod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wmod)
        wmod._basis = mod
        obj = getattr(wmod, name, None)
    if obj is None:
        pytest.fail(f"W5-E1 nicht gebaut: `{name}` fehlt in {ZIEL_TEST.name}")
    return obj


def _namensfunktion():
    mod = _modul()
    return mod, _hole(mod, "_fehlende_regelnamen")


def _abzweig_repo(tmp_path, dateien):
    """Repo mit Zweig `main` (Abzweig-Bestand = `dateien`), Ref `origin/main` darauf, Arbeitszweig `arbeit`."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _schreibe(root, "README.md")
    for rel in dateien:
        _schreibe(root, rel)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "abzweig")
    _git(root, "update-ref", "refs/remotes/origin/main", "main")
    _git(root, "checkout", "-q", "-b", "arbeit")
    return root


def _commit(root, msg="arbeit"):
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", msg)


def _setze_modul(monkeypatch, mod, root, boden=None, ausnahmen=frozenset()):
    _hole(mod, "REGELN_BEWUSST_ENTFERNT")
    monkeypatch.setattr(mod, "_REPO", root)
    monkeypatch.setattr(mod, "REGELN_BEWUSST_ENTFERNT", frozenset(ausnahmen))
    if boden is not None:
        monkeypatch.setattr(mod, "REGELN_DATEIEN_VOR_PILOT", boden)


# ----------------------------------------------------------------- Beispiele 1-3: Namensprüfung

def test_beispiel_1_zuwachs_unter_lage_ordner_stoert_nicht(tmp_path):
    """Beispiel 1: Abzweig A, B; Arbeitsstand A, B und neue C unter einem Lage-Ordner -> nichts fehlt."""
    _, fehlende = _namensfunktion()
    root = _abzweig_repo(tmp_path, ["regeln/A.md", "regeln/B.md", "regeln/MEMORY.md"])
    _schreibe(root, "regeln/bei-neuer-lage/C.md")
    _commit(root)
    assert list(fehlende(root, "origin/main")) == []


def test_beispiel_2_geloeschte_regel_bei_gleicher_zahl_wird_mit_namen_genannt(tmp_path):
    """Beispiel 2: Abzweig A, B; Arbeitsstand A und neue C (B geloescht, Zahl gleich) -> fehlt: B."""
    _, fehlende = _namensfunktion()
    root = _abzweig_repo(tmp_path, ["regeln/A.md", "regeln/B.md"])
    (root / "regeln" / "B.md").unlink()
    _schreibe(root, "regeln/bei-neuer-lage/C.md")
    _commit(root)
    ergebnis = list(fehlende(root, "origin/main"))
    assert ergebnis == ["B.md"], ergebnis


def test_beispiel_2_lokal_geloeschte_nicht_vorgemerkte_datei_gilt_als_fehlend(tmp_path):
    """Beispiel 2 (Plan-Gegencheck R3): Vorhandensein auf der Platte, nicht nur `git ls-files`."""
    _, fehlende = _namensfunktion()
    root = _abzweig_repo(tmp_path, ["regeln/A.md", "regeln/B.md"])
    (root / "regeln" / "B.md").unlink()
    assert "B.md" in list(fehlende(root, "origin/main"))


def test_beispiel_2_ausnahmemenge_nimmt_bewusst_entfernten_namen_aus(tmp_path, monkeypatch):
    """Beispiel 2/4: ein in `REGELN_BEWUSST_ENTFERNT` eingetragener Name wird nicht gemeldet."""
    mod, fehlende = _namensfunktion()
    root = _abzweig_repo(tmp_path, ["regeln/A.md", "regeln/B.md"])
    (root / "regeln" / "B.md").unlink()
    _commit(root)
    assert "B.md" in list(fehlende(root, "origin/main"))
    if not isinstance(getattr(mod, "REGELN_BEWUSST_ENTFERNT", None), frozenset):
        pytest.fail("W5-E1 nicht gebaut: `REGELN_BEWUSST_ENTFERNT` (frozenset) fehlt")
    monkeypatch.setattr(mod, "REGELN_BEWUSST_ENTFERNT", frozenset({"B.md"}))
    assert list(fehlende(root, "origin/main")) == []


def test_beispiel_3_verschiebung_in_anderen_lage_ordner_ist_kein_verlust(tmp_path):
    """Beispiel 3: gleicher Dateiname B, anderer Lage-Ordner -> bleibt gruen."""
    _, fehlende = _namensfunktion()
    root = _abzweig_repo(tmp_path, ["regeln/lage-1/A.md", "regeln/lage-1/B.md"])
    (root / "regeln" / "lage-2").mkdir()
    _git(root, "mv", "regeln/lage-1/B.md", "regeln/lage-2/B.md")
    _commit(root)
    assert list(fehlende(root, "origin/main")) == []


# ----------------------------------------------------------------- Beispiel 4: Ref-Fall

def test_beispiel_4_nicht_lesbarer_basis_ref_wirft_laut_mit_ref_namen(tmp_path):
    """Beispiel 4 (Ref-Fall): Basis-Ref nicht lesbar -> RuntimeError mit dem Ref-Namen, nicht still gruen."""
    _, fehlende = _namensfunktion()
    root = _abzweig_repo(tmp_path, ["regeln/A.md"])
    with pytest.raises(RuntimeError) as info:
        fehlende(root, "origin/gibt-es-nicht")
    assert "origin/gibt-es-nicht" in str(info.value), str(info.value)


# ----------------------------------------------------------------- Beispiel 4: Boden

def _boden_repo(tmp_path, anzahl):
    """Repo mit `anzahl` Regel-Dateien (plus MEMORY.md), Abzweig = Arbeitsstand, Ref `origin/main` gesetzt."""
    root = tmp_path / "boden"
    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    for i in range(anzahl):
        _schreibe(root, f"regeln/lage/r{i:04d}.md")
    _schreibe(root, "regeln/MEMORY.md")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "boden")
    _git(root, "update-ref", "refs/remotes/origin/main", "main")
    return root


def test_beispiel_4_boden_funktion_liefert_ist_und_untergrenze(tmp_path, monkeypatch):
    """Beispiel 4: `_regel_boden` zaehlt Platte ohne MEMORY.md; Untergrenze = Boden minus Ausnahmemenge."""
    mod = _modul()
    boden = _hole(mod, "_regel_boden")
    root = _boden_repo(tmp_path, 7)
    _setze_modul(monkeypatch, mod, root, boden=10)
    assert tuple(boden(root)) == (7, 10)
    monkeypatch.setattr(mod, "REGELN_BEWUSST_ENTFERNT", frozenset({"B.md"}))
    assert tuple(boden(root)) == (7, 9)


def test_beispiel_4_boden_formel_mit_echtem_wert_285(tmp_path, monkeypatch):
    """Beispiel 4: ohne Eintrag ist die Untergrenze der echte Boden 285; mit einem Eintrag 284."""
    mod = _modul()
    boden = _hole(mod, "_regel_boden")
    root = _boden_repo(tmp_path, 2)
    monkeypatch.setattr(mod, "REGELN_BEWUSST_ENTFERNT", frozenset())
    assert mod.REGELN_DATEIEN_VOR_PILOT == 285
    assert tuple(boden(root)) == (2, 285)
    monkeypatch.setattr(mod, "REGELN_BEWUSST_ENTFERNT", frozenset({"B.md"}))
    assert tuple(boden(root)) == (2, 284)


