"""W7-E6 / Beispiel 33: echte Auftragsdateien, ohne Netz oder Modell."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

AUFTRAG = ROOT / "docs/worker/newsfeed.md"
XML = ROOT / "docs/worker/newsfeed.task.xml"
NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


