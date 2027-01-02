"""Nachstell-Test #2304 W2: Checkout mit CRLF im Arbeitsbaum (CI-Runner Windows, autocrlf=true).

Ursache der roten Mergify-Warteschlange: `regeln_index.py erzeugen` verglich den byte-treu
gelesenen Bestand (CRLF) mit dem frisch erzeugten Text (LF) und schrieb darum ALLE Wegweiser
neu - jeder PR-Diff trug dann alle Wegweiser. Jetzt zaehlt nur ein inhaltlicher Unterschied.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Probe kopiert die echten scripts/ und regeln/ und startet "
                         "regeln_index.py als echten Kindprozess in einer Wegwerf-Welt; "
                         "eine Attrappe belegte den CRLF-Checkout nicht",
    zustaendig="ticket-2304",
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402


def _erzeugen(welt: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(welt / "scripts" / "regeln_index.py"), "erzeugen"],
        cwd=str(welt), check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"), **verborgen_kwargs())


def _crlf(pfad: Path) -> None:
    pfad.write_bytes(pfad.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))


def test_erzeugen_laesst_crlf_wegweiser_unveraendert(tmp_path):
    welt = tmp_path / "welt"
    ign = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "scripts", welt / "scripts", ignore=ign)
    shutil.copytree(ROOT / "regeln", welt / "regeln", ignore=ign)
    (welt / "agents").mkdir()
    for rel in ("docs/referenz/REFERENZ_Regelkarte-Uebersicht.md", ".gitignore"):
        if (ROOT / rel).is_file():
            (welt / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, welt / rel)
    # `wurzeln` findet seinen Ort ueber Git: die Wegwerf-Welt ist ein eigener Bestand wie jeder Checkout.
    g = subprocess.run(["git", "init", "-q", str(welt)], check=False, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, **verborgen_kwargs())
    assert g.returncode == 0, g.stderr
    p = _erzeugen(welt)                      # erst auf den Soll-Stand bringen (LF)
    assert p.returncode == 0, (p.stdout, p.stderr)
    wege = sorted((welt / "regeln" / "_wegweiser").glob("*.md"))
    assert wege, "keine Wegweiser erzeugt"
    for w in wege + sorted((welt / "scripts" / "regeln_quellen").glob("*.md")):
        _crlf(w)                             # Checkout mit core.autocrlf=true nachgestellt
    vorher = {w: w.read_bytes() for w in wege}
    p = _erzeugen(welt)
    assert p.returncode == 0, (p.stdout, p.stderr)
    geaendert = [w.name for w in wege if w.read_bytes() != vorher[w]]
    assert geaendert == [], "nur Zeilenenden verschieden - darf nicht neu geschrieben werden: %r" % geaendert
    assert "0 Datei(en)" in p.stdout, "CRLF-Quellen/Wegweiser: nichts darf geaendert gemeldet werden: %s" % p.stdout
