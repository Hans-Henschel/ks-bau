# -*- coding: utf-8 -*-
"""Beispiel 2 der Welle W-PRF-ABLAUF: echte Hilfe-Abfrage ohne Messlauf."""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
REVIEW_DIR = SCRIPTS / "bench" / "review"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 2 muss review_bench2.py --help echt starten, um startet keinen Lauf zu pruefen",
    zustaendig="#3298 W-PRF-ABLAUF",
)


def test_beispiel_2_review_pruefstand_hilfe_startet_keinen_lauf():
    """Beispiel 2: Gegeben die Hilfe-Abfrage des Review-Prüfstands wenn sie läuft dann
    zeigt es die Hilfe und startet keinen Lauf."""
    skript = REVIEW_DIR / "review_bench2.py"
    quelle = skript.read_text(encoding="utf-8")
    # Schutz: ohne Hilfe-Zweig würde "--help" einen Vollauf aller Modelle starten
    # (die CLI-Pfade im Skript sind absolut, ein leerer PATH hält das nicht auf).
    assert "argparse" in quelle or "--help" in quelle, \
        "review_bench2.py kennt noch kein --help (Aufruf würde heute einen Vollauf starten)"

    def _dateien():
        return {p.name for p in REVIEW_DIR.iterdir()
                if re.fullmatch(r"review2_.*\.tsv|.*_raw\.json", p.name)}

    vorher = _dateien()
    with tempfile.TemporaryDirectory() as leer:
        env = dict(os.environ)
        env["PATH"] = os.pathsep.join([leer, str(Path(sys.executable).parent)])
        res = subprocess.run([sys.executable, str(skript), "--help"], cwd=str(REPO), env=env,
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=60)
    assert res.returncode == 0, res.stderr
    assert "usage" in res.stdout.lower()
    assert _dateien() == vorher, "die Hilfe-Abfrage hat Ergebnis-Dateien angelegt"
