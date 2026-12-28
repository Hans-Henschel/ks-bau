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
    """Einmal durch conftest; Ladefehler melden, nicht alle Tests blockieren.

    Git-Antworten werden ausschliesslich waehrend dieses Aufrufs geteilt.
    Der Waechter prueft Ladeausfaelle; KeyboardInterrupt bleibt unberuehrt.
    Importseitige Umgebungswerte (PYTHONIOENCODING) bleiben erhalten.
    """
    cwd, pfade = os.getcwd(), list(sys.path)
    originale = []
    merker = {}
    try:
        root = Path(__file__).resolve().parents[1]
        sys.path[:0] = [str(root), str(root / "scripts")]
        def laden(name, aktion):
            try:
                return aktion()
            except (Exception, SystemExit) as exc:
                # Ein defekter Erstimport soll nur seine eigenen Tests treffen.
                # Auch mehrzeilige Gruende bleiben genau eine Diagnosezeile.
                grund = " ".join(str(exc).splitlines())
                print(f"Vorladen: {name}: {type(exc).__name__}: {grund}", file=sys.stderr)
                return None

        for wurzel_name in ("wurzeln", "scripts.wurzeln"):
            w = laden(wurzel_name, lambda: importlib.import_module(wurzel_name))
            if w is None:
                continue
            for name in ("_git_toplevel", "_ticket_git"):
                funktion = getattr(w, name)
                originale.append((w, name, funktion))

                def gemerkt(ort, *argumente, _name=name, _funktion=funktion):
                    frage = (_name, str(ort), argumente)
                    if frage not in merker:
                        merker[frage] = _funktion(ort, *argumente)
                    return merker[frage]

                setattr(w, name, gemerkt)

        for name in MODULE:
            if name in ("wurzeln", "scripts.wurzeln"):
                continue  # Oben bereits versucht, auch bei einem Ladefehler.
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
