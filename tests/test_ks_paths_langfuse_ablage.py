"""#4402 (vorher #3698): Ablage der Langfuse-Sicherung fest auf G: (Override KS_LANGFUSE_ABLAGE)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ks_paths  # noqa: E402


# Ersetzt test_ablage_folgt_laufwerk_der_werkstatt (#4402: Ablage fest G:, nicht mehr Laufwerk der Werkstatt).
def test_langfuse_ablage_fest_g(monkeypatch):
    """#4402 E4: Ablage fest G:, unabhaengig vom Laufwerk der Werkstatt (sie lag zeitweise auf D: und verschob die Staende still)."""
    monkeypatch.delenv("KS_LANGFUSE_ABLAGE", raising=False)
    assert ks_paths.langfuse_sicherung_ablage() == "G:/Sicherungen/langfuse"


def test_ablage_env_override(monkeypatch):
    monkeypatch.setenv("KS_LANGFUSE_ABLAGE", "X:\\irgendwo\\sicherung")
    assert ks_paths.langfuse_sicherung_ablage() == "X:/irgendwo/sicherung"
