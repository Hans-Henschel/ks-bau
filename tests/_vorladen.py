"""Erstimport-Abfragen vor Test-Sperren erledigen, nicht Produktivcode aendern (#5852)."""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

# Diese Module fragen beim Laden Git/Orte ab; beide Importnamen besitzen
# getrennten Modulzustand und muessen vor den Sperren des ersten Tests stehen.
_PAARE = (
    "wurzeln", "set_schalter", "hygiene_checks", "gate_vorflug",
    "papier_check", "befunde", "kontra", "regeln_index", "otel_collector",
    "bench_live_record", "bench_live_replay_validator", "bench_live_plan_import",
    "pruefer_messung", "worker_tafel", "worker_systemzustand",
    "worker_automationen", "worker_newsfeed", "worker_pakete", "worker_regeln",
)
# gobias/pruefreihe2 werden auch von pruefer_messung und Bestandstests als
# bench.… geladen; tempo_lauf hat dagegen nur scripts.bench.…-Konsumenten.
MODULE = tuple(name for modul in _PAARE for name in (modul, "scripts." + modul)) + (
    "bench.pruefreihe2.pruefgut_bau", "scripts.bench.pruefreihe2.pruefgut_bau",
    "bench.gobias.gobias_messung", "scripts.bench.gobias.gobias_messung",
    "scripts.bench.tempo_1169.tempo_lauf",
    # Diese Treiber laden pruefgut_bau/gobias_messung auch als nackte Namen.
    "scripts.bench.pruefreihe2.pruefgut_kern",
    "scripts.bench.qwen_1292.gegenueberstellung",
)


def vorladen():
    """Einmal durch conftest; nur unbekannte Orte duerfen den Start nicht sperren.

    Git-Antworten werden ausschliesslich waehrend dieses Aufrufs geteilt.
    Fehlende Orte sind eine Umgebungsgrenze: Modul und Grund bleiben sichtbar.
    """
    umgebung, cwd, pfade = dict(os.environ), os.getcwd(), list(sys.path)
    originale = []
    merker = {}
    try:
        root = Path(__file__).resolve().parents[1]
        sys.path[:0] = [str(root), str(root / "scripts")]
        wurzeln = [importlib.import_module(n) for n in ("wurzeln", "scripts.wurzeln")]
        ortfehler = tuple(w.WurzelFehler for w in wurzeln)
        for w in wurzeln:
            for name in ("_git_toplevel", "_ticket_git"):
                funktion = getattr(w, name)
                originale.append((w, name, funktion))

                def gemerkt(ort, *argumente, _name=name, _funktion=funktion):
                    frage = (_name, str(ort), argumente)
                    if frage not in merker:
                        merker[frage] = _funktion(ort, *argumente)
                    return merker[frage]

                setattr(w, name, gemerkt)

        def laden(name, aktion):
            try:
                return aktion()
            except ortfehler as exc:
                # importlib entfernt fehlgeschlagene Importe selbst. Die
                # Dateilader der Bench-Caches setzen erst nach Erfolg den Merker.
                print(f"Vorladen: {name}: {type(exc).__name__}: {exc}", file=sys.stderr)
                return None

        for name in MODULE:
            modul = laden(name, lambda: importlib.import_module(name))
            if modul is None:
                continue
            if name in ("bench.gobias.gobias_messung", "scripts.bench.gobias.gobias_messung"):
                laden(name + ".pr2_pruefgut_modul()", modul.pr2_pruefgut_modul)
            elif name in ("bench.pruefreihe2.pruefgut_bau", "scripts.bench.pruefreihe2.pruefgut_bau"):
                laden(name + "._gobias()", modul._gobias)
    finally:
        for w, name, funktion in originale:
            setattr(w, name, funktion)
        sys.path[:] = pfade
        if os.getcwd() != cwd:
            os.chdir(cwd)
        if dict(os.environ) != umgebung:
            os.environ.clear()
            os.environ.update(umgebung)
