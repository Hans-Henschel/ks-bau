"""Job-Ablage-Kuerzel der Einmal-Analysen img*.py ohne festes Laufwerk (#3544, 2.2-A).

Die Skripte laden beim Import ihre Pickle-Daten; geprueft wird deshalb nur die echte
Funktion `short` aus dem Quelltext.
"""
import ast
import re

import pytest

from _ort_hilfe import REPO

ORDNER = REPO / "scripts" / "po_auszaehlung" / "po_analyse_f"


@pytest.mark.parametrize("nr", [2, 4, 5, 6, 7])
def test_ort_job_kuerzel_ohne_festes_laufwerk(nr):
    """Faengt: die Job-Ablage wird nur auf einem fest eingebauten Laufwerk erkannt."""
    baum = ast.parse((ORDNER / f"img{nr}.py").read_text(encoding="utf-8"))
    [knoten] = [k for k in baum.body if isinstance(k, ast.FunctionDef) and k.name == "short"]
    raum = {"re": re}
    exec(compile(ast.Module(body=[knoten], type_ignores=[]), f"img{nr}", "exec"), raum)
    for laufwerk in ("G", "H"):
        assert raum["short"](laufwerk + ":/Google Drive/02_Jobs/AI-Test/x.png") == "JOB:AI-Test/x.png"
