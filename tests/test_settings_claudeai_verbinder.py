"""Wächter für Ticket #4398: KS-Chats sollen keine claude.ai-Verbinder laden.

Prüft, dass `.claude/settings.json` den Schlüssel `disableClaudeAiConnectors` auf true setzt.
"""

import json
from pathlib import Path

SETTINGS = Path(__file__).resolve().parents[1] / ".claude" / "settings.json"


def test_claudeai_verbinder_aus():
    """Die Projekt-Settings schalten die claude.ai-Verbinder ab."""
    with SETTINGS.open(encoding="utf-8") as f:
        daten = json.load(f)
    assert daten.get("disableClaudeAiConnectors") is True, (
        "Ticket #4398: .claude/settings.json muss "
        '"disableClaudeAiConnectors": true tragen'
    )
