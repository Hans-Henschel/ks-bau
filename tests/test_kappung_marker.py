"""test_kappung_marker.py — W-KAPPUNG-1 (SYS-KAPPUNG-01).

Angelpunkt-Durchspiel (Spec §7, PFLICHT ohne Abschwaechung) — welle_merge seit
W-ABBAU-4C: PR-Weg `_gh_json`, der lokale pull-main ist entfernt. Die ECHTE
Funktionsstrecke (nicht der Helfer isoliert) wird mit einer ueber-Grenze-langen
Ausgabe durch einen fail-closed-Abbruch getrieben und der Marker im real erzeugten
Output belegt. Nur der externe gh-Aufruf ist gestubbt.

Die Unit-Tests des frueheren Kappungs-Hilfsmoduls entfielen mit
W-ABBAU-4D (#1004): das Modul ist geloescht, `welle_merge.gekappt` traegt den
gleichen Text.
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

MARKER_TMPL = "… [+{rest} Zeichen gekappt (nicht angezeigt)]"


# ---------------------------------------------------------------------------
# B) Angelpunkt-Durchspiel (Spec §7) — reale Funktionsstrecke je Datei einmal
# ---------------------------------------------------------------------------

def test_angelpunkt_welle_merge_gh_json_marker(monkeypatch):
    """welle_merge._gh_json (PR-Weg, seit W-ABBAU-4C mit eigener `gekappt`):
    gescheiterter gh-Aufruf mit ueber-Grenze-langer stderr -> Marker im Grund.
    Nur der externe gh-Aufruf (`_gh`) ist gestubbt."""
    import welle_merge

    lang_stderr = "E" * 500
    monkeypatch.setattr(welle_merge, "_gh", lambda *a, **k: subprocess.CompletedProcess(
        args=["gh"], returncode=1, stdout="", stderr=lang_stderr))
    daten, grund = welle_merge._gh_json(["pr", "view"], "/fake")
    assert daten is None
    assert "E" * 200 in grund and "E" * 201 not in grund
    assert MARKER_TMPL.format(rest=300) in grund


def test_welle_merge_gekappt_gleich_helfer():
    import welle_merge
    erwartet = {("abc", 5): "abc",
                ("x" * 50, 10): "x" * 10 + MARKER_TMPL.format(rest=40),
                ("", 0): "",
                (None, 3): None}
    for (text, n), soll in erwartet.items():
        assert welle_merge.gekappt(text, n) == soll
