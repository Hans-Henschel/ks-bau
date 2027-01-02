"""Unabhängige Abnahme-Beispiele 1–2, W-ZIELFADEN-W4.

Der Produktbauer darf diese Datei nicht ändern.

Beispiele 1 und 2 rufen Check 24 als echten Subprozess auf
(`hygiene_checks.py --checks 24 --main-root <tmp>`), mit Mini-Plänen unter
`bau-system/1500-t/` der Papier-Ablage (vorhaben) unter `<tmp>`. Prüftermine sind nur 2020-01-01
(vorbei) und 2099-12-31 (nie vorbei), damit das heutige Datum keine Rolle spielt.
Beispiel 3 (Abschluss-Einstieg `cmd_abschluss`) ist mit W-ABBAU-4A entfallen.
"""

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiele 1 und 2 rufen Check 24 von hygiene_checks.py als echten Subprozess auf, wie im Bauplan abgenommen",
    zustaendig="SYS-ZIELFADEN-01",
)

REPO = Path(__file__).resolve().parents[1]

PLAN_NAME = "BAUPLAN_Beispiel_Zielfaden.md"


def _plan(termin, abnahme):
    """Mini-Bauplan: lesbare Wellen-Tabelle (ein muss offen), Ziel-Abnahme-Zeile,
    Ziel-Karte mit Prüftermin-Zeile und zwei Kernzielen."""
    return (
        "# BAUPLAN — Beispiel Zielfaden\n\n"
        "## Hans-Übersicht\n\n"
        "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
        "|---|---|---|---|\n"
        "| W-1 | tut etwas | muss | 🔜 |\n\n"
        f"**Ziel-Abnahme:** {abnahme}\n\n"
        "## Ziel-Karte\n\n"
        "| Feld | Inhalt |\n|---|---|\n"
        "| **Wer tut danach was anders** | Hans arbeitet anders |\n"
        "| **Woran gemessen (eine Messgröße)** | eine Zahl |\n"
        "| **Ausgangswert** | 0 |\n"
        f"| **Prüftermin** | {termin} |\n"
        "| **Versuchsobjekt** | keins |\n"
        "| **Kernziele** | Z1–Z2 im Block direkt unter dieser Tabelle |\n\n"
        "**Kernziele Z1–Z2:**\n\n"
        "- **Z1 — Erstes:** *„Erstes Ziel“*\n"
        "- **Z2 — Zweites:** *„Zweites Ziel“*\n\n"
        "## Zuordnung Kernziel → Welle\n\n"
        "| Kernziel | Welle(n) | Wie |\n|---|---|---|\n"
        "| **Z1** Erstes | W-1 | trägt es |\n"
        "| **Z2** Zweites | W-1 | trägt es |\n\n"
        "**Lücken:** keine\n"
    )


def _check24(tmp_path, text):
    """Echter Subprozess-Aufruf von Check 24 auf einem leeren tmp-Ordner."""
    ziel = tmp_path / "docs" / "vorhaben" / "bau-system" / "1500-t" / PLAN_NAME
    ziel.parent.mkdir(parents=True)
    ziel.write_text(text, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "hygiene_checks.py"),
         "--checks", "24", "--main-root", str(tmp_path)],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8")
    return proc.stdout + proc.stderr


# --- Beispiel 1: Prüftermin überschritten, Ziel-Abnahme offen ---------------

def test_beispiel1_prueftermin_ueberschritten_meldet_mit_plan_name(tmp_path):
    out = _check24(tmp_path, _plan("2020-01-01", "offen — fällig, sobald …"))
    assert "Prüftermin-überschritten" in out, out
    assert PLAN_NAME in out, out


def test_beispiel1_gegenprobe_termin_in_zukunft_kein_befund(tmp_path):
    # Wirkungsprobe: mit demselben Plan und vergangenem Termin muss der Befund
    # kommen (sonst sagt die Gegenprobe nichts über den Termin aus).
    heute = _check24(tmp_path / "heute", _plan("2020-01-01", "offen — fällig"))
    assert "Prüftermin-überschritten" in heute, heute
    spaeter = _check24(tmp_path / "spaeter", _plan("2099-12-31", "offen — fällig"))
    assert "Prüftermin-überschritten" not in spaeter, spaeter


# --- Beispiel 2: Ziel-Abnahme "nein" ohne Hans-Entscheid --------------------

def test_beispiel2_nein_ohne_hans_entscheid_meldet_mit_plan_name(tmp_path):
    out = _check24(tmp_path, _plan("2099-12-31", "nein · nach ✅ 1 · Beleg: Messung 0"))
    assert "verfehlt-ohne-Hans-Entscheid" in out, out
    assert PLAN_NAME in out, out


def test_beispiel2_gegenprobe_mit_hans_entscheid_kein_befund(tmp_path):
    ohne = _check24(tmp_path / "ohne",
                    _plan("2099-12-31", "nein · nach ✅ 1 · Beleg: Messung 0"))
    assert "verfehlt-ohne-Hans-Entscheid" in ohne, ohne
    mit = _check24(tmp_path / "mit", _plan(
        "2099-12-31", "nein · nach ✅ 1 · Beleg: Messung 0 · Hans-Entscheid: nachbessern"))
    assert "verfehlt-ohne-Hans-Entscheid" not in mit, mit


