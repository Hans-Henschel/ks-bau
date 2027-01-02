"""SYS-SCHEMA-PUBLISH-01 W5 — hygiene_checks liest keine Sperrtafel mehr.

Die Doku-Abnahmen zur Schema-Doku der Sperrtafel (Feldzahl, Kopf-Verweise,
Pfade, Symbole, Alt-Felder, Schreiber) entfielen mit W-ABBAU-4D (#1004): sie
hielten die Doku gegen geloeschte Module. Die Schema-Doku selbst ist mit
W-ABBAU-11 archiviert. Es bleibt die Abnahme an der lebenden Datei
`scripts/hygiene_checks.py`.
"""

import os
import sys

_HIER = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HIER)
_SCRIPTS = os.path.join(_REPO, "scripts")
for _p in (_SCRIPTS, _REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# ---------------------------------------------------------------------------
# hygiene_checks — der letzte rohe Leser
# ---------------------------------------------------------------------------

def test_check6_und_in_flight_entfallen_ohne_sperrtafel():
    """W-ABBAU-3 (E6): `check_6` liest keine Sperrtafel mehr und meldet eine Zeile
    ohne Befund. (`_check1_in_flight` ist mit Check 1 in W-ABBAU-5b entfallen.)
    (Der Lese-Vertrag `locks_vertrag.lies`, den der Test frueher verbot, ist mit
    W-ABBAU-4D geloescht.)"""
    import hygiene_checks as hc

    zeilen, befunde = hc.check_6({})
    assert befunde == []
    assert len(zeilen) == 1 and "entfällt, keine Sperrtafel" in zeilen[0]
