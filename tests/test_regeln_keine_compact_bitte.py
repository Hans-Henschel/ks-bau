"""#4033 E4 (T4.1): keine Regel und kein Kern-Absatz lädt zu einer Compact-Bitte ein (Hans 2026-12-10).

Reiner Dateitest über das Repo (lesend): sperrt die Rückkehr der Bitte in die Halt-7-Texte.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VERBOTEN = re.compile(r"compact|neuer chat|neuen chat", re.IGNORECASE)
# Benannte Ausnahme: Herkunftszeilen zitieren den alten Wortlaut, den sie ablösen (Datenquelle, keine Anweisung).
HERKUNFT = ("Zusatz am", "Abgelöst am")
BITTEN = [re.compile(p, re.IGNORECASE) for p in (
    r"empfiehlt\s+`?/compact`?", r"Hans wählt\s+`?/compact`?", r"Compact oder (neuer|neuen) Chat")]


def zeilen(pfad):
    return pfad.read_text(encoding="utf-8").splitlines()


def ohne_herkunft(pfad):
    return [(i, z) for i, z in enumerate(zeilen(pfad), 1) if not z.startswith(HERKUNFT)]


def regel_dateien(unter):
    for datei in sorted((ROOT / unter).rglob("*.md")):
        teile = datei.relative_to(ROOT).parts
        if "_archive" in teile or "_veraltet" in teile or "_wegweiser" in teile:
            continue
        yield datei


HALT7_STELLEN = [
    "regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md",
    ".opencode/agent/ks-steuer.md",
    "regeln/bei-status-berichten-nach-tasks/feedback_keine_session_ende_vorschlaege.md",
]


@pytest.mark.parametrize("rel", HALT7_STELLEN)
def test_regeln_enthalten_keine_compact_bitte(rel):
    """T4.1. Rot auf altem Stand (die Stellen der Fundliste, auch `feedback_keine_session_ende_vorschlaege.md:12`).
    Fängt: Rückkehr der Bitte in Regeltexte. Fängt nicht: frei formulierte Sitzungstexte und Wortlaute außerhalb
    der durchsuchten Ordner."""
    treffer = [(i, z[:120]) for i, z in ohne_herkunft(ROOT / rel) if VERBOTEN.search(z)]
    assert treffer == []


def test_kern_absatz_halte_schwelle_ohne_bitte_stellung_zuerst():
    """Der Kern-Absatz „Halte-Schwelle“ und die P0-Zeile (7): kein „compact“/„neuer Chat“, die Stellung steht zuerst."""
    kern = [z for z in zeilen(ROOT / "AGENTS.md") if z.startswith("- **Halte-Schwelle") or "(7) Kontext-Halte-Schwelle" in z]
    assert len(kern) == 2
    for z in kern:
        assert VERBOTEN.search(z) is None, z
    halte = next(z for z in kern if z.startswith("- **Halte-Schwelle"))
    assert halte.index("bei `aus`/`semi` startet die Sitzung ihre Nachfolge selbst") < halte.index("bei `an` hält sie an")
    assert "neustart <nr> --selbst" in halte and "konkreten Grund" in halte
    # Einzelheiten (NACHFOLGE-GRUND) stehen nicht mehr im Kern, sondern in der Regel (Kern-Budget).
    regel = ROOT / "regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md"
    assert "NACHFOLGE-GRUND" in regel.read_text(encoding="utf-8")


@pytest.mark.parametrize("unter", ["regeln", ".opencode"])
def test_keine_bitte_in_regeln_und_opencode(unter):
    """Die Compact-Fachregeln (Lage `bei-kontext-fuellstand-und-compact`) werden zusätzlich auf Bitten geprüft:
    ganz `regeln/` ohne `_archive`/`_veraltet`, dazu `.opencode/`."""
    dateien = regel_dateien(unter) if unter == "regeln" else (
        d for d in sorted((ROOT / ".opencode").rglob("*")) if d.is_file() and d.suffix in (".md", ".js", ".json")
        and "node_modules" not in d.parts)
    treffer = []
    for datei in dateien:
        for i, z in ohne_herkunft(datei):
            if any(b.search(z) for b in BITTEN):
                treffer.append((str(datei.relative_to(ROOT)), i, z[:100]))
    assert treffer == []
