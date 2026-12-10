"""Aktiv: die Wegwerf-Liste `_weg_ist_wegwerf` (Aufrufer `scripts/orca_ticket.py ende`).

E7.11d (#2678): `weg` und `weg --pruefen` sind aus `scripts/ticket_sitzung.py` abgehaengt; ihre Faelle
liegen in `test_ticket_sitzung_weg_pruefen_auszug.py` (Test-Archiv). `_weg_ist_wegwerf` samt
`WEG_WEGWERF_*` bleibt aktiv, weil `orca_ticket.py` sie benutzt.
"""
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "scripts"))


def test_wegwerf_liste_pfade():
    import ticket_sitzung as ts
    for ja in ("_runtime/", "a/b/__pycache__/", ".pytest_cache/", ".ruff_cache/", ".opencode/node_modules/",
               ".opencode/package.json", ".opencode/.gitignore", "Auftrag.md", "Uebergabe.md", "x/.write.lock"):
        assert ts._weg_ist_wegwerf(ja), ja
    for ja in ("plan/x.prev.md", "docs/a/b.prev.json"):
        assert ts._weg_ist_wegwerf(ja), ja
    for nein in ("refs/locations/bild.png", "x.prev.txt", "prev.md", "docs/Auftrag.md", ".opencode/other.json", "plan/x.log"):
        assert not ts._weg_ist_wegwerf(nein), nein
