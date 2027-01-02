"""W-RK-6 E1: Beispiel-Tests 2 und 3 (Plan-Doc BAUPLAN_SYS-REGELKARTE-01_W-RK-6.md).

Beispiel 2: Pi-Lauf ohne Rolle traegt als zweiten angehaengten Text den Start-Satz
``PI_HELFER_STARTSATZ``; der Satz kopiert nichts aus ``regeln/``.
Beispiel 3: Treue-Leseprofil und Rollen-Lauf starten unveraendert.
Kein Live-Pi-Aufruf: nur ``_pi_argv`` wird gebaut.
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cli_adapter as ca

_MODELL = "openai/gpt-6-luna"


@pytest.fixture(autouse=True)
def _temp_weg():
    yield
    ca._pi_temp_aufraeumen()


def _angehaengt(argv):
    return [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--append-system-prompt"]


def _woerter(text):
    return re.findall(r"\S+", text)


def test_beispiel2_start_satz_ist_zweiter_text_ohne_rolle():
    argv = ca._pi_argv("pi", _MODELL, None)
    texte = _angehaengt(argv)
    assert len(texte) == 2, texte
    assert Path(texte[0]).name == "AGENTS.md"
    assert Path(texte[1]).is_file()
    assert Path(texte[1]).read_text(encoding="utf-8") == ca.PI_HELFER_STARTSATZ
    assert isinstance(ca.PI_HELFER_STARTSATZ, str) and ca.PI_HELFER_STARTSATZ.strip()


def test_beispiel2_start_satz_kopiert_nichts_aus_regeln():
    satz = ca.PI_HELFER_STARTSATZ
    dateien = sorted((ROOT / "regeln").rglob("*.md"))
    assert dateien, "regeln/ ohne Markdown-Dateien: Pruefung waere leer"
    norm_satz = " ".join(_woerter(satz))
    gesamt = []
    for datei in dateien:
        text = datei.read_text(encoding="utf-8", errors="replace")
        gesamt.append(" ".join(_woerter(text)))
        for zeile in text.splitlines():
            zeile = zeile.strip()
            if not zeile or len(_woerter(zeile)) <= 1:
                continue
            assert zeile not in satz, f"Zeile aus {datei} steckt im Start-Satz: {zeile!r}"
    alles = "\n".join(gesamt)
    w = _woerter(norm_satz)
    for i in range(max(len(w) - 7, 0)):
        fragment = " ".join(w[i:i + 8])
        assert fragment not in alles, f"Satz-Fragment steht in einer Regel-Datei: {fragment!r}"


def test_beispiel3_treue_profil_start_unveraendert():
    """Heutiger Stand (am unveraenderten Code gemessen): Treue ohne Rolle = 1 Text
    (Kern); Treue mit Rolle = 2 Texte (Kern, Rollenkoerper); Werkzeug nur `read`."""
    ohne = ca._pi_argv("pi", _MODELL, None, treue=True)
    texte = _angehaengt(ohne)
    assert len(texte) == 1 and Path(texte[0]).name == "AGENTS.md"
    assert ohne[ohne.index("--tools") + 1] == "read"

    mit = ca._pi_argv("pi", _MODELL, None, "ks-pruefer", treue=True, control_root=str(ROOT))
    texte = _angehaengt(mit)
    assert len(texte) == 2, texte
    assert Path(texte[0]).name == "AGENTS.md"
    assert Path(texte[1]).name.startswith("ks-pi-rolle-")
    assert mit[mit.index("--tools") + 1] == "read"


def test_rollen_lauf_bleibt_bei_zwei_angehaengten_texten():
    """E1 beruehrt den Lauf mit Rolle nicht (E2 aendert ihn spaeter)."""
    argv = ca._pi_argv("pi", _MODELL, None, "ks-pruefer", workspace_root=str(ROOT))
    texte = _angehaengt(argv)
    assert len(texte) == 2, texte
    assert Path(texte[0]).name == "AGENTS.md"
    assert Path(texte[1]).name.startswith("ks-pi-rolle-")
