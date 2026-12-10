"""Runner-Namen der Pruef-Rechner an EINER Stelle (SYS-PCLAST-01 GL11-E2).

Laien-Ebene: Welche Namen die selbst gehosteten GitHub-Runner tragen, steht nur hier.
Ein neuer Rechner (heute Haupt-PC und Razer-Laptop) braucht einen Eintrag in diesem
Modul; Erfassung, Lastsicht und Weg-Messung lesen die Namen von hier.

Form: Modul-Konstanten (Tupel). Grund: alle Leser sind Python-Skripte im selben Ordner;
eine Konfig-Datei braeuchte ein Lesen mit Fehlerweg ohne Gewinn. Das Rechenregel-YAML
(``tools/monitoring/prometheus/ks_gruppen.rules.yml``) kann kein Python lesen: es traegt
den Regex ``erfassung_regex()`` als Text; ``tests/test_runner_namen.py`` sichert den Gleichlauf.
"""
from __future__ import annotations

# ks-test-Runner (zwei je Rechner, je Runner eine eigene Messreihe) · Hans 2026-11-19 GL5-E3;
# Razer-Namen: Plan GL-11 E2. Alt-Namen bleiben gueltig (Haupt-PC).
NAMEN_TEST = ("ks-pc", "ks-pc-2", "ks-razer-test-1", "ks-razer-test-2",
              "ks-mini-test-1", "ks-mini-test-2")  # Mini: Plan GL-25 R1
# ks-vortest-Runner · Plan GL-11 E2, Mini: Plan GL-25 R1.
NAMEN_VORTEST = ("ks-vortest-1", "ks-vortest-2", "ks-razer-vortest-1", "ks-razer-vortest-2",
                 "ks-mini-vortest-1", "ks-mini-vortest-2")
# ks-gate-Runner des Razers (der Haupt-PC-Gate-Name beginnt mit "ks-pc", siehe EIGENE_PRAEFIXE).
NAMEN_GATE_RAZER = ("ks-razer-gate-1", "ks-razer-gate-2", "ks-razer-gate-3")
# Runner mit CI-Lasterfassung (Textfile ks_testbaum_<runner>.prom).
NAMEN_ERFASSUNG = NAMEN_TEST + NAMEN_VORTEST
# Ein Lauf auf eigenem Runner gilt als eigen, wenn der Runner-Name so beginnt (Haupt-PC: ks-pc,
# ks-pc-2, ks-pc-gate-...; Razer: ks-razer-...). Neuer Rechner = neuer Praefix hier.
EIGENE_PRAEFIXE = ("ks-pc", "ks-razer-", "ks-mini-")  # ks-mini-gate-* deckt dieser Praefix (GL-25 R1)


def ist_eigener_runner(name: str) -> bool:
    return name.startswith(EIGENE_PRAEFIXE)


def erfassung_regex() -> str:
    """Prometheus-Regex (voll verankert) ueber alle Erfassungs-Runner, wie in ks_gruppen.rules.yml."""
    return "|".join(NAMEN_ERFASSUNG)  # feste Namen mit Bindestrich, kein Escape noetig
