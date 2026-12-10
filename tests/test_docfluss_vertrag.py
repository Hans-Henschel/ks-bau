# -*- coding: utf-8 -*-
"""Regressionstest fuer die Zaun-Maske in hygiene_checks (`_check23_zaun_maske`).

Herkunft: Initiative SYS-DOCFLUSS-VERTRAG-01, Welle W-DOCFLUSS-VERTRAG-2. Check 23
(Doc-Transport-Vertrag ↔ Austritte) fiel mit dem alten Transport (W-ABBAU-4A); die
Zaun-Maske lebt weiter, weil Check 24 sie teilt. Geprueft wird nur sie.
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import hygiene_checks  # noqa: E402


def test_fall10c_zaun_maske_schliessregeln():
    """Die Zaun-Mechanik einzeln: was oeffnet, was schliesst, was nicht.

    Geprueft wird gegen CommonMark: nur dasselbe Zeichen, mindestens dieselbe
    Laenge, kein Info-String am schliessenden Zaun.
    """
    m = hygiene_checks._check23_zaun_maske

    assert m("a\n```\nb\n```\nc\n") == [False, True, True, True, False]
    assert m("a\n~~~\nb\n~~~\nc\n") == [False, True, True, True, False]
    # Info-String oeffnet, das andere Zeichen schliesst NICHT.
    assert m("```python\nb\n~~~\nc\n") == [True, True, True, True]
    # Ein schliessender Zaun traegt keinen Info-String → schliesst nicht.
    assert m("```\nb\n```python\nc\n") == [True, True, True, True]
    # Kuerzer schliesst nicht, laenger/gleich schon.
    assert m("````\nb\n```\nc\n````\nd\n") == [True, True, True, True, True, False]
    # Bis zu drei Leerzeichen Einrueckung sind noch ein Zaun, vier nicht mehr.
    assert m("   ```\nb\n   ```\nc\n") == [True, True, True, False]
    assert m("    ```\nb\n") == [False, False]
    # Backticks im Info-String → kein Zaun (CommonMark), sondern Inline-Code.
    assert m("``` `x` ```\nb\n") == [False, False]
    # Unbeendet → bis Dateiende.
    assert m("a\n```\nb\nc\n") == [False, True, True, True]
