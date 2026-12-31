"""W-FIXDIENST-WEBSUCHE-1 (#6301): Rollen ohne Bildschirm sperren die Websuche.

Gemessen an OpenCode 2.6.7: `permission.websearch: deny` plus
`tools.websearch: false` nimmt dem Modell genau dieses eine Werkzeug. Ohne
gewaehlten Such-Anbieter oeffnet `websearch` sonst ein Formular; `opencode run`
bricht es ab und endet mit Exit 1. `execute: deny` ist verboten: es legt 18
weitere Werkzeuge offen (Messung im Bauplan).
"""
import re
from pathlib import Path

import cli_adapter as ca
import gegencheck as gc

ROOT = Path(__file__).resolve().parents[1]
ROLLEN_DIR = ROOT / ".opencode" / "agent"

# Rollen ohne Websearch-Sperre, mit Grund. Die Menge ist absichtlich klein und
# benannt, damit eine neue Rolle ohne Sperre auffaellt.
AUSNAHMEN = {
    # Soll im Web nachschlagen (Provider-Vertrag live): Web bleibt an.
    "ks-recon-api",
    # Kein Pruef-/Spaeh-Lauf ohne Bildschirm: arbeitet mit Hans im Chat.
    "ks-ticket",
    "ks-steuer",
}


def _kopf(text, name):
    """Liest die Rechte-Bloecke des Rollenkopfs ueber den gemeinsamen Parser
    `_pi_kopf_rechte` aus scripts/cli_adapter.py — kein zweiter Parser."""
    teile = re.split(r"(?m)^---\s*$", text, maxsplit=2)
    assert len(teile) == 3 and not teile[0].strip(), name
    return ca._pi_kopf_rechte(teile[1], name)


def _kopf_datei(pfad):
    return _kopf(pfad.read_text(encoding="utf-8"), pfad.stem)


def test_rollen_ohne_bildschirm_sperren_websuche():
    # Fehler: eine Rolle (heute oder neu) bietet die Websuche im Lauf ohne
    # Bildschirm an — das Formular bricht den Lauf mit Exit 1 ab.
    rollen = sorted(ROLLEN_DIR.glob("*.md"))
    assert rollen, "keine Rollen-Dateien gefunden"
    assert AUSNAHMEN <= {p.stem for p in rollen}
    geprueft = 0
    for pfad in rollen:
        if pfad.stem in AUSNAHMEN:
            continue
        bloecke = _kopf_datei(pfad)
        assert bloecke.get("permission", {}).get("websearch") == "deny", pfad.name
        if pfad.stem == "ks-maschine":
            # ks-maschine traegt keinen tools-Block: mit tools nimmt
            # `_pi_rollenprofil` die Rolle an und Pi baut stumm ohne
            # Schreibrecht; ohne tools weist Pi sie weiter laut ab.
            assert "tools" not in bloecke, pfad.name
        else:
            assert bloecke.get("tools", {}).get("websearch") is False, pfad.name
        geprueft += 1
    assert geprueft == len(rollen) - len(AUSNAHMEN)


def test_blinde_rolle_sperrt_websuche():
    # Fehler: die blinde Treue-Rolle (BLINDE_ROLLE in scripts/gegencheck.py)
    # nennt websearch nicht und bietet es damit im Lauf ohne Bildschirm an.
    bloecke = _kopf(gc.BLINDE_ROLLE, "BLINDE_ROLLE")
    assert bloecke.get("permission", {}).get("websearch") == "deny"
    assert bloecke.get("tools", {}).get("websearch") is False


def test_recon_api_behaelt_websuche():
    # Fehler: die Websuche wird auch dort gesperrt, wo sie gebraucht wird
    # (ks-recon-api prueft den Provider-Vertrag gegen die Live-Doku).
    pfad = ROLLEN_DIR / "ks-recon-api.md"
    bloecke = _kopf_datei(pfad)
    assert bloecke.get("permission", {}).get("websearch") != "deny", pfad.name
    assert bloecke.get("tools", {}).get("websearch") is not False, pfad.name


def test_keine_rolle_sperrt_execute():
    # Fehler: `execute: deny` in einer Rolle — laut Messung werden dadurch 18
    # weitere Werkzeuge direkt sichtbar (Rechte-Erweiterung statt Sperre).
    for pfad in sorted(ROLLEN_DIR.glob("*.md")):
        bloecke = _kopf_datei(pfad)
        assert bloecke.get("permission", {}).get("execute") not in ("deny", "ask"), pfad.name
        assert bloecke.get("tools", {}).get("execute") is not False, pfad.name
    bloecke = _kopf(gc.BLINDE_ROLLE, "BLINDE_ROLLE")
    assert bloecke.get("permission", {}).get("execute") not in ("deny", "ask")
    assert bloecke.get("tools", {}).get("execute") is not False
