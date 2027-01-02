"""Abnahme-Beispiele zu SYS-REGELORDNER-01 O2 (#4184): Spaeher-Fassung erzeugen.

Quelle: docs/vorhaben/bau-system/3959-sys-regelordner-01/BAUPLAN_SYS-REGELORDNER-01.md,
Abschnitt O2 (Beispiele 1 und 2) und Abnahme A-O2.

Schnittstelle: scripts/generate_recon_adapter.py [--write] [--quelle-dir DIR] [--ziel-dir DIR]
Ohne --write nur pruefen (Exit 0 synchron, Exit 1 Abweichung mit Dateinamen auf stderr).

Alle Laeufe arbeiten auf Wegwerf-Kopien unter tmp_path; die echten Repo-Dateien bleiben unberuehrt.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import shutil
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SKRIPT = REPO_ROOT / "scripts" / "generate_recon_adapter.py"
ECHTE_QUELLE = REPO_ROOT / ".opencode" / "agent"
OHNE_BASH = "ks-recon-existenz.md"
UNBETEILIGT = "ks-recon-schema.md"


@pytest.fixture
def ordner(tmp_path: Path) -> tuple[Path, Path]:
    """(Wegwerf-Quelle mit Kopien aller Spaeher, leeres Wegwerf-Ziel)."""
    quelle = tmp_path / "quelle"
    ziel = tmp_path / "ziel"
    quelle.mkdir()
    ziel.mkdir()
    for datei in ECHTE_QUELLE.glob("ks-recon-*.md"):
        shutil.copy(datei, quelle / datei.name)
    assert (quelle / OHNE_BASH).is_file()
    assert (quelle / UNBETEILIGT).is_file()
    return quelle, ziel


class Ergebnis(NamedTuple):
    returncode: int
    stderr: str


def _lauf(quelle: Path, ziel: Path, *argumente: str) -> Ergebnis:
    # Im selben Prozess, aber ueber die Kommandozeile (sys.argv) als festgelegte Schnittstelle.
    spec = importlib.util.spec_from_file_location("generate_recon_adapter", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    fehler = io.StringIO()
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stderr(fehler):
        patch.setattr(sys, "argv", [str(SKRIPT), *argumente,
                                    "--quelle-dir", str(quelle), "--ziel-dir", str(ziel)])
        try:
            code = modul.main()
        except SystemExit as ende:  # argparse beendet bei Aufruffehlern selbst
            code = ende.code
    return Ergebnis(code, fehler.getvalue())


def _inhalte(ordnerpfad: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in ordnerpfad.iterdir()}


def _tools_zeile(datei: Path) -> str:
    """Die eine `tools:`-Zeile aus dem YAML-Kopf des Erzeugnisses."""
    zeilen = datei.read_text(encoding="utf-8").splitlines()
    assert zeilen[0] == "---", f"{datei.name}: kein YAML-Kopf"
    kopf = zeilen[1:zeilen.index("---", 1)]
    treffer = [z for z in kopf if z.startswith("tools:")]
    assert len(treffer) == 1, f"{datei.name}: erwartet genau eine tools-Zeile, ist {treffer}"
    return treffer[0]


def _rechte(datei: Path) -> set[str]:
    return {r.strip() for r in _tools_zeile(datei).removeprefix("tools:").split(",")}


def test_beispiel1_rechte_aenderung_folgt_nach_write(ordner):
    quelle, ziel = ordner
    erzeugt = _lauf(quelle, ziel, "--write")
    assert erzeugt.returncode == 0, erzeugt.stderr
    assert _rechte(ziel / OHNE_BASH) == {"Read", "Grep", "Glob"}

    spec = quelle / OHNE_BASH
    text = spec.read_text(encoding="utf-8")
    assert text.count("  bash: false\n") == 1
    spec.write_text(text.replace("  bash: false\n", "  bash: true\n"), encoding="utf-8")
    vorher = _inhalte(ziel)

    pruefung = _lauf(quelle, ziel)
    assert pruefung.returncode == 1, pruefung.stderr
    assert OHNE_BASH in pruefung.stderr
    assert UNBETEILIGT not in pruefung.stderr
    assert _inhalte(ziel) == vorher, "Pruefung ohne --write hat geschrieben"

    neu = _lauf(quelle, ziel, "--write")
    assert neu.returncode == 0, neu.stderr
    assert _rechte(ziel / OHNE_BASH) == {"Read", "Grep", "Glob", "Bash"}

    danach = _lauf(quelle, ziel)
    assert danach.returncode == 0, danach.stderr


def test_beispiel2_handaenderung_meldet_abweichung(ordner):
    quelle, ziel = ordner
    erzeugt = _lauf(quelle, ziel, "--write")
    assert erzeugt.returncode == 0, erzeugt.stderr

    adapter = ziel / OHNE_BASH
    zeile = _tools_zeile(adapter)
    text = adapter.read_text(encoding="utf-8")
    adapter.write_text(text.replace(zeile, zeile + ", Bash", 1), encoding="utf-8")
    von_hand = _inhalte(ziel)

    pruefung = _lauf(quelle, ziel)
    assert pruefung.returncode == 1, pruefung.stderr
    assert OHNE_BASH in pruefung.stderr
    assert UNBETEILIGT not in pruefung.stderr
    assert _inhalte(ziel) == von_hand, "Pruefung ohne --write hat die Hand-Aenderung ueberschrieben"


def test_check_gruen_nach_write(ordner):
    """A-O2 Gegenprobe: vorher rot, nach dem Erzeugen gleich."""
    quelle, ziel = ordner
    namen = {p.name for p in quelle.iterdir()}

    vorher = _lauf(quelle, ziel)
    assert vorher.returncode == 1, vorher.stderr
    fehlend = sorted(n for n in namen if n not in vorher.stderr)
    assert not fehlend, f"nicht als abweichend gemeldet: {fehlend}"
    assert _inhalte(ziel) == {}, "Pruefung ohne --write hat geschrieben"

    erzeugt = _lauf(quelle, ziel, "--write")
    assert erzeugt.returncode == 0, erzeugt.stderr
    assert set(_inhalte(ziel)) == namen

    nachher = _lauf(quelle, ziel)
    assert nachher.returncode == 0, nachher.stderr
