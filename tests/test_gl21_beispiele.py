"""Beispiel-Tests zu BAUPLAN_SYS-PCLAST-01_GL-21 (Abschnitt "Beispiele zur Abnahme").

Nur das ausfuehrbare Beispiel 5 hat hier einen Test; die Beispiele 1 bis 4
(zweiter Rechner, Handpruefung) sind nicht in tests/ abbildbar.
"""
import os

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_DATEIEN = (
    "config/otel_collector.yaml",
    "scripts/otel_collector.py",
    "scripts/cli_adapter.py",
)


def test_gl21_beispiel5_kein_fester_benutzerpfad():
    """Beispiel 5: Gegeben `grep -rn "hansh" config/otel_collector.yaml
    scripts/otel_collector.py scripts/cli_adapter.py`, wenn nach E1 ausgefuehrt,
    dann gibt es keinen Treffer (der Kommentar `:19` ist umgestellt)."""
    treffer = []
    for rel in _DATEIEN:
        voll = os.path.join(_REPO_ROOT, *rel.split("/"))
        with open(voll, encoding="utf-8", errors="replace") as fh:
            for nr, zeile in enumerate(fh, 1):
                if "hansh" in zeile:
                    treffer.append("%s:%d: %s" % (rel, nr, zeile.strip()))
    assert not treffer, "fester Benutzerpfad 'hansh' gefunden:\n" + "\n".join(treffer)
