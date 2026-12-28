"""Erstimport-Abfragen vor Test-Sperren erledigen, nicht Produktivcode aendern (#5852)."""
from __future__ import annotations

import importlib
import os
import sys
import warnings
from pathlib import Path

# Diese Module fragen beim Laden Git/Orte ab; beide Importnamen besitzen
# getrennten Modulzustand und muessen vor den Sperren des ersten Tests stehen.
_PAARE = (
    "set_schalter", "hygiene_checks", "gate_vorflug",
    "papier_check", "befunde", "kontra", "regeln_index", "otel_collector",
    "bench_live_record", "bench_live_replay_validator", "bench_live_plan_import",
    "pruefer_messung", "worker_tafel", "worker_systemzustand",
    "worker_automationen", "worker_newsfeed", "worker_pakete", "worker_regeln",
    # #5852, Lauf 52366406560 Teil 7: _RECHNER = lade_rechner() liest beim
    # Erstimport config/rechner.json; sonst zaehlt ein erster Vergleichstest
    # dieses Laden als zweiten Zugriff mit. Beide Importnamen vor Test-Sperren.
    "runner_namen",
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
    """Einmal durch conftest; Ladefehler als Diagnosezeilen zurueckgeben.

    Git-Antworten werden ausschliesslich waehrend dieses Aufrufs geteilt.
    Der Waechter prueft Ladeausfaelle; KeyboardInterrupt bleibt unberuehrt.
    Importseitige Umgebungswerte (PYTHONIOENCODING) bleiben erhalten.
    """
    ausfaelle = []
    originale = []
    merker = {}

    def laden(name, aktion):
        try:
            return aktion()
        except (Exception, SystemExit) as exc:
            # Die Import-Grenze darf die uebrige Testsitzung nicht verhindern.
            try:
                grund = " ".join(str(exc).splitlines())
            except (Exception, SystemExit) as textfehler:
                grund = f"Fehlertext nicht lesbar ({type(textfehler).__name__})"
            ausfaelle.append(f"Vorladen: {name}: {type(exc).__name__}: {grund}")
            return None

    def vorbereiten():
        cwd, pfade = os.getcwd(), list(sys.path)
        stroeme = [(s, s.encoding, s.errors) for s in (sys.stdout, sys.stderr)
                   if hasattr(s, "reconfigure")]
        warnfilter = list(warnings.filters)
        try:
            module_laden()
        finally:
            for w, name, funktion in originale:
                laden("Git-Merker wiederherstellen." + name, lambda: setattr(w, name, funktion))
            sys.path[:] = pfade
            laden("cwd wiederherstellen", lambda: os.chdir(cwd) if os.getcwd() != cwd else None)
            for strom, encoding, errors in stroeme:
                laden("Ausgabestrom wiederherstellen",
                      lambda: strom.reconfigure(encoding=encoding, errors=errors))
            warnings.filters[:] = warnfilter

    def module_laden():
        root = Path(__file__).resolve().parents[1]
        sys.path[:0] = [str(root), str(root / "scripts")]
        for wurzel_name in ("wurzeln", "scripts.wurzeln"):
            w = laden(wurzel_name, lambda: importlib.import_module(wurzel_name))
            if w is None:
                continue
            for name in ("_git_toplevel", "_ticket_git"):
                funktion = laden(wurzel_name + "." + name, lambda: getattr(w, name))
                if funktion is None:
                    continue
                originale.append((w, name, funktion))

                def gemerkt(ort, *argumente, _name=name, _funktion=funktion):
                    frage = (_name, str(ort), argumente)
                    if frage in merker:
                        return merker[frage]
                    antwort = _funktion(ort, *argumente)
                    # None ist kein Git-Ergebnis; der naechste Import fragt neu.
                    # Geworfene Fehler verlassen den Aufruf ebenfalls ohne Merker.
                    if antwort is not None:
                        merker[frage] = antwort
                    return antwort

                laden(wurzel_name + "." + name, lambda: setattr(w, name, gemerkt))

        for name in MODULE:
            modul = laden(name, lambda: importlib.import_module(name))
            if modul is None:
                continue
            if name in ("bench.gobias.gobias_messung", "scripts.bench.gobias.gobias_messung"):
                laden(name + ".pr2_pruefgut_modul()", lambda: modul.pr2_pruefgut_modul())
            elif name in ("bench.pruefreihe2.pruefgut_bau", "scripts.bench.pruefreihe2.pruefgut_bau"):
                laden(name + "._gobias()", lambda: modul._gobias())
            elif name == "scripts.bench.pruefreihe2.pruefgut_kern":
                # P und gm sind eigene Modulobjekte, keine der Importnamen oben.
                # Auch deren direkt erzeugte Kopie hat einen eigenen Merker.
                laden(name + ".P._gobias().pr2_pruefgut_modul()",
                      lambda: modul.P._gobias().pr2_pruefgut_modul())
            elif name == "scripts.bench.qwen_1292.gegenueberstellung":
                laden(name + ".gm.pr2_pruefgut_modul()._gobias()",
                      lambda: modul.gm.pr2_pruefgut_modul()._gobias())

    laden("Vorbereitung", vorbereiten)
    return ausfaelle
