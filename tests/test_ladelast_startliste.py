"""W-LADELAST-2 (SYS-LADELAST-01): opencode-Start-Liste schlank + Orient-Lesepflicht."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ERWARTET = ["regeln/bei-regel-kern-und-memory-pflege/regel_prioritaeten_skala_p0_p3_2026-11-15_ticket-1978.md"]


def test_t1_startliste_schlank():
    with open(ROOT / "opencode.json", encoding="utf-8") as f:
        instructions = json.load(f)["instructions"]
    assert instructions == ERWARTET
    assert "docs/tech/SCRIPTS.md" not in instructions
    assert "regeln/MEMORY.md" not in instructions
    for eintrag in instructions:
        assert (ROOT / eintrag).is_file(), eintrag


def test_t2_kern_orient_lesepflicht():
    kern = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "lädt `regeln/MEMORY.md` beim Start" not in kern
    assert "liest vor dem ersten Subagent-Dispatch `regeln/_wegweiser/gilt-immer.md`" in kern


def test_t3_session_workflow_lesepflicht():
    text = (ROOT / "regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md").read_text(encoding="utf-8")
    assert "Wegweiser beim Orientieren" in text


def test_t4_projektdienst_schalter():
    """W-LADELAST-5 ZR5 (S1): die vier Dienste tragen `enabled: false` im
    Projekt-`opencode.json`; context7 bleibt eingeschaltet."""
    with open(ROOT / "opencode.json", encoding="utf-8") as f:
        mcp = json.load(f)["mcp"]
    for name in ("notion", "fal-ai", "magnific", "klingai"):
        assert mcp.get(name) == {"enabled": False}, (name, mcp.get(name))
    assert mcp["context7"]["enabled"] is True, mcp["context7"]
