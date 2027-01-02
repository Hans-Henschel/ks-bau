#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beispiel-Tests fuer W-PAPIERLAST-C1C3-BAU-1, Beispiele 3 und 4
(BAUPLAN_SYS-PAPIERLAST-01_C1-C3.md, Abschnitt „Beispiele zur Abnahme", E2/E3).

Beispiel 3 (E5b, Hans 2026-10-23): reiner Lese-Auftrag ohne Welle-Anmeldung,
            `self-check --lese-lauf` → NUR #19 zeigt „Lese-Lauf ohne
            Anmeldung" statt „kein Lock-Entry" (#17 bleibt entfallen seit E5);
            die uebrigen Formpunkte und damit der Exit-Code bleiben wie heute
            (formfehlerhafter Brief weiter Exit 2).
Beispiel 4 (W-ABBAU-12-Entwurf): unbekannter Bau-Arbeitsort ohne Lese-Schalter
            → Exit 2 mit Kontextfehler bei #19 statt „kein Lock-Entry".

Beide Wege: Funktion `self_check(..., lese_lauf=...)` und CLI
`brief_preflight.py self-check [--lese-lauf]` per subprocess.
Temp-Root ohne Sperrtafel: `self_check` liest seit W-ABBAU-3 (E6) keine mehr, die
Fixture-Tafel entfiel mit W-ABBAU-4D (#1004). Respektiert KS_TEST_TMP."""

import os
import subprocess
import sys
import tempfile

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 1 ruft brief_preflight.py self-check als Kindprozess auf, weil die Abnahme den echten Befehls-Exit misst; ein Funktionsaufruf pruefte die Kommandozeile nicht",
    zustaendig="SYS-SCHLANK-01",
)

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "scripts"))
sys.path.insert(0, os.path.join(_REPO, "tests"))

import brief_preflight as bp  # noqa: E402
import utils as utils_mod  # noqa: E402

_SCRIPT = os.path.join(_REPO, "scripts", "brief_preflight.py")
_WELLE = "W-LESE-1"
_SET = "ticket-9001"
_HINWEIS = "Lese-Lauf ohne Anmeldung"
_KEIN_LOCK = "kein Lock-Entry"

# Sonst formvollstaendiger Brief (Muster _GOOD_BRIEF aus test_brief_preflight.py).
_GUTER_BRIEF = (
    "## Auftrag\nX\n\n"
    "Rechnerlast/Zeit: entfällt, weil reiner Leseauftrag\n"
    "Testliste: entfällt, weil reiner Leseauftrag\n"
    "Testgrenzen: entfällt, weil kein Verhalten gebaut wird\n"
    "## CWD-Konvention\nY\n\n## Kontext\nZ\n\n"
    "## Was du tun sollst\nSchritte\n\n## Harte Regeln\nRegeln\n\n"
    "## Verifikation während des Baus\nChecks\n\n## Bericht-Format\n"
    "Nicht belegt: keine offenen Belege im Testbrief\n"
    "Nächstliegender vorhandener Test: entfällt, weil kein neuer Test im Brief\n"
    "Manifest gelesen ✓\nPflicht-Reminder gelesen ✓\n"
    "Befunds-Klassifikation: ✅ Konzept-konform / ⚠ Konzept-Drift / ❓ Konzept-Lücke / 🚫 Code-Fach\n"
    "Bericht-Hygiene: Auditor max 50 Z. / Persona max 200 Z. / Code max 150 Z.\n"
    "## Disziplin-Punkt-Anwendung (Punkt 3+5+8+9)\nangewendet\n"
    "## I-PC-Drift-Eskalation (Pflicht — auch 🟢)\nmelden\n"
    "Beispiele: entfällt, weil reiner Lese-Auftrag ohne Plan-Papier\n"
    "Memories: feedback_keine_pflaster_niemals_still.md, feedback_fallback_philosophie.md\n"
    "- Leitfaden gelesen: beispiel-leitfaden ✓ (Z. 1: Beispielpunkt)\n")

# Formfehler: CWD-Konvention fehlt (#9 blockt unabhaengig von #17/#19;
# #3 LOCKED-FILES entfiel mit W-ABBAU-9).
_FORMFEHLER_BRIEF = _GUTER_BRIEF.replace("## CWD-Konvention\nY\n\n", "")


# --- Fixture-Helfer --------------------------------------------------------

def _tmp_root():
    root = tempfile.mkdtemp(prefix="papierlast_c3_", dir=os.environ.get("KS_TEST_TMP") or None)
    os.makedirs(os.path.join(root, "plan", "protokolle"), exist_ok=True)
    os.makedirs(os.path.join(root, "plan", "temp_reports"), exist_ok=True)
    return root.replace("\\", "/")


def _row(rows, nr):
    return next(r for r in rows if r[0] == nr)


def _cli(root, brief, *extra):
    pfad = f"{root}/brief.md"
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(brief)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.run(
        [sys.executable, _SCRIPT, "self-check", "--welle-id", _WELLE, "--set-id", _SET,
         "--brief-file", pfad, "--repo-root", root, "--main-root", root, *extra],
        capture_output=True, text=True, encoding="utf-8", env=env)
    return proc.returncode, proc.stdout + proc.stderr


def _cli_zeile(out, nr):
    return next(z for z in out.splitlines() if z.strip().startswith(f"#{nr:<2} ["))


# --- Beispiel 3 --------------------------------------------------------------

def test_beispiel_3_funktion_lese_lauf_kein_anmelde_stopp():
    root = _tmp_root()
    rc, rows = bp.self_check(_GUTER_BRIEF, _WELLE, _SET, root, root,
                             utils_mod, None, "", lese_lauf=True)
    for nr in (19,):  # 17 bleibt entfallen (E5b)
        r = _row(rows, nr)
        assert _HINWEIS in r[3], r
        assert _KEIN_LOCK not in r[3], r
        assert r[1] not in (bp._SC_BLOCK, bp._SC_IO), r
    assert rc == 0, [r for r in rows if r[1].startswith("🔴")]


def test_beispiel_3_funktion_lese_lauf_formfehler_bleibt_exit2():
    root = _tmp_root()
    rc, rows = bp.self_check(_FORMFEHLER_BRIEF, _WELLE, _SET, root, root,
                             utils_mod, None, "", lese_lauf=True)
    for nr in (19,):  # 17 bleibt entfallen (E5b)
        assert _HINWEIS in _row(rows, nr)[3], _row(rows, nr)
    assert _row(rows, 9)[1] == bp._SC_BLOCK, _row(rows, 9)
    assert rc == 2, rc


def test_beispiel_3_cli_lese_lauf_kein_anmelde_stopp():
    root = _tmp_root()
    rc, out = _cli(root, _GUTER_BRIEF, "--lese-lauf")
    assert rc == 0, out
    for nr in (19,):  # 17 bleibt entfallen (E5b)
        zeile = _cli_zeile(out, nr)
        assert _HINWEIS in zeile, zeile
        assert _KEIN_LOCK not in zeile, zeile


# --- Beispiel 4 --------------------------------------------------------------

def test_beispiel_4_funktion_ohne_schalter_block():
    root = _tmp_root()
    rc, rows = bp.self_check(_GUTER_BRIEF, _WELLE, _SET, root, root,
                             utils_mod, None, "")
    for nr in (19,):  # 17 bleibt entfallen (E5b)
        r = _row(rows, nr)
        assert r[1] == bp._SC_BLOCK, r
        assert "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(root) in r[3], r
        assert _KEIN_LOCK not in r[3] and "gilt 'alt'" not in r[3], r
    assert rc == 2, rc


def test_beispiel_4_cli_ohne_schalter_block():
    root = _tmp_root()
    rc, out = _cli(root, _GUTER_BRIEF)
    assert rc == 2, out
    for nr in (19,):  # 17 bleibt entfallen (E5b)
        zeile = _cli_zeile(out, nr)
        assert bp._SC_BLOCK in zeile, zeile
        assert "keine Ticketnummer im Arbeitsordner: " + os.path.realpath(root) in zeile, zeile
        assert _KEIN_LOCK not in zeile and "gilt 'alt'" not in out, out
        assert "Traceback" not in out, out


if __name__ == "__main__":
    fehler = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok   {name}")
            except Exception as exc:  # noqa: BLE001 — Testlauf ohne pytest
                fehler += 1
                print(f"FAIL {name}: {exc!r}")
    sys.exit(1 if fehler else 0)
