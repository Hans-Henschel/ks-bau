#!/usr/bin/env python3
"""Waechter-Test: JEDE OpenCode-Startstelle in scripts/ traegt die Sub-Marke.

W-OC-TITEL-SOFORT-1 (E6, Bauplan §B3): das Titel-Plugin fasst Sitzungen mit
`KS_OC_SITZUNG_ART=sub` (Werkzeug-Lauf) bzw. `parentID` (Kind-Sitzung) nicht an.
Der Sub-Art-2-Weg lebt davon, dass ALLE KS-Stellen, die OpenCode als Kindprozess
starten, die Marke setzen. Diese Datei haelt die Startstellen-Muster als Test
fest: eine neue Startstelle ohne Marke schlaegt an (Hans sieht den Befund im
Testlauf), statt still als Router umbenannt zu werden.

Muster (Bauplan §B3/E6 Inventar):
  * Shell: `opencode run` (bzw. `opencode.cmd run`) in `.sh`.
  * Python: argv-Liste mit `OPENCODE`/`"opencode"`/`opencode.cmd` GEFOLGT von
    `"run"` in derselben Zeile; Nutzung des argv-Helfers `_opencode_argv`.

Grenze (ehrlich benannt, Bauplan §B3/E6): Mustersuche, KEINE Datenfluss-Analyse
— eine Startstelle in ungewohnter Form (z. B. Binärname aus Variable ohne
`"run"`-Literal in derselben Zeile) rutscht durch; der Test fängt die vier
heute vorhandenen Formen (S-A cli_adapter, S-B/S-C/S-D Benches).

Lauffaehig ohne pytest:  python tests/test_oc_startstellen_waechter.py
"""
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
SCRIPTS_ROOT = _REPO / "scripts"

# argv-Form: Binary-Form GEFOLGT von "run" in derselben Zeile (Grenz-Zeichen
# [^\w] verhindert Teilwoerter wie `ks_opencode`).
_PY_START = re.compile(
    r"(?:^|[^\w])(OPENCODE|opencode\.cmd|['\"]opencode['\"])\s*,\s*['\"]run['\"]")
_SH_START = re.compile(r"opencode(\.cmd)?\s+run\b")

# Der Name einer Treffer-Datei muss EINEN dieser Belege tragen.
_MARKE_BELEGE = ("mit_sub_marke", "OC_SUB_ENV", "KS_OC_SITZUNG_ART")

# Ausnahmen mit Grund (Bauplan §B3/E6). Auch wenn das heutige Muster sie nicht
# trifft, bleibt sie dokumentiert: eine spaetere Muster-Schaeftung wuerde sie
# sonst fälschlich als pflichtige Startstelle melden.
AUSNAHMEN = {
    "model_registry.py":
        "`opencode models` — Listet Modelle, legt KEINE Sitzung an.",
}

_AUSSCHLUSS_ORDNER = ("_archive", "node_modules", "__pycache__")


def finde_startstellen(scripts_root):
    """Alle Dateien unter `scripts_root` (`.py`/`.sh`), die eine OpenCode-
    Startform tragen. Rueckgabe: {relativer Pfad: [gruende]}."""
    treffer = {}
    for base, dirs, files in os.walk(scripts_root):
        dirs[:] = [d for d in dirs if d not in _AUSSCHLUSS_ORDNER]
        for fn in files:
            pfad = os.path.join(base, fn)
            rel = os.path.relpath(pfad, scripts_root).replace("\\", "/")
            try:
                text = open(pfad, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            gruende = []
            if fn.endswith(".sh") and _SH_START.search(text):
                gruende.append("shell: opencode run")
            if fn.endswith(".py"):
                for zeile in text.splitlines():
                    m = _PY_START.search(zeile)
                    if m:
                        gruende.append("py-argv: " + zeile.strip()[:100])
                        break
                if "_opencode_argv" in text:
                    gruende.append("py: Nutzung von _opencode_argv")
            if gruende:
                treffer[rel] = gruende
    return treffer


def datei_traegt_marke(scripts_root, rel_pfad):
    """True, wenn die Datei einen Marken-Beleg (`mit_sub_marke` / `OC_SUB_ENV` /
    `KS_OC_SITZUNG_ART`) enthaelt."""
    text = open(os.path.join(scripts_root, rel_pfad.replace("/", os.sep)),
                encoding="utf-8", errors="replace").read()
    return any(beleg in text for beleg in _MARKE_BELEGE)


def _bemangelte():
    """(treffer, bemangelte): Treffer-Dateien ohne Marke (Ausnahmen abgezogen)."""
    treffer = finde_startstellen(SCRIPTS_ROOT)
    bemangelte = {}
    for rel, gruende in treffer.items():
        if rel in AUSNAHMEN:
            continue
        if not datei_traegt_marke(SCRIPTS_ROOT, rel):
            bemangelte[rel] = gruende
    return treffer, bemangelte


def test_je_startstelle_traegt_die_sub_marke():
    """Die ECHTEN Startstellen (S-A…S-D) tragen die Marke."""
    treffer, bemangelte = _bemangelte()
    erwartet = {
        "cli_adapter.py",                     # S-A
        "bench/build/build_bench.py",          # S-B
        "bench/review/review_bench.py",        # S-C
        "bench/review/review_bench2.py",       # S-D
    }
    assert erwartet <= treffer.keys(), (
        "Waechter verpasst bekannte OpenCode-Startstellen: %s (Treffer: %s)"
        % (sorted(erwartet - treffer.keys()), sorted(treffer)))
    for rel in sorted(treffer):
        assert rel not in bemangelte, (
            "OpenCode-Startstelle OHNE Sub-Marke: %s (%s) — Marke setzen "
            "(scripts/oc_sitzung_art.py) oder in AUSNAHMEN mit Grund eintragen."
            % (rel, "; ".join(treffer[rel])))


def test_synthetische_startstelle_ohne_marke_wird_gemeldet():
    """Gegenprobe: eine neue Startstelle OHNE Marke schlaegt an."""
    tmp = tempfile.mkdtemp(prefix="oc_waechter_probe_")
    try:
        datei = os.path.join(tmp, "neue_startstelle.py")
        with open(datei, "w", encoding="utf-8") as f:
            f.write('argv = ["opencode", "run", "-m", "glm"]\n')
        treffer = finde_startstellen(tmp)
        assert "neue_startstelle.py" in treffer, "Muster verpasste die Startstelle"
        text = open(datei, encoding="utf-8").read()
        assert not any(b in text for b in _MARKE_BELEGE), \
            "Probe traegt versehentlich doch die Marke"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_synthetische_startstelle_mit_marke_nicht_gemeldet():
    """Gegenprobe: dieselbe Startstelle MIT Marke ist gruen (Grün muss
    erreichbar sein, sonst ist der Waechter Dauer-Alarm)."""
    tmp = tempfile.mkdtemp(prefix="oc_waechter_probe_")
    try:
        datei = os.path.join(tmp, "markierte_startstelle.py")
        with open(datei, "w", encoding="utf-8") as f:
            f.write('from oc_sitzung_art import mit_sub_marke\n'
                    'argv = ["opencode", "run", "-m", "glm"]\n')
        treffer = finde_startstellen(tmp)
        assert "markierte_startstelle.py" in treffer
        assert datei_traegt_marke(tmp, "markierte_startstelle.py")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_ausnahmen_sind_mit_grund_dokumentiert():
    """Jede Ausnahme traegt einen nicht-leeren Grund (keine stille Weißliste)."""
    assert AUSNAHMEN, "Ausnahme-Liste entleert ohne Grund"
    for rel, grund in AUSNAHMEN.items():
        assert grund and grund.strip(), "Ausnahme ohne Grund: %s" % rel


if __name__ == "__main__":
    code = 0
    treffer, bemangelte = _bemangelte()
    print("Startstellen-Treffer: %d" % len(treffer))
    for rel in sorted(treffer):
        print("  %s -> %s" % (rel, "; ".join(treffer[rel])))
    if bemangelte:
        code = 1
        print("BEMANGELT (ohne Marke):")
        for rel in sorted(bemangelte):
            print("  %s" % rel)
    else:
        print("Alle Startstellen tragen die Sub-Marke (oder dokumentierte Ausnahme).")
    sys.exit(code)
