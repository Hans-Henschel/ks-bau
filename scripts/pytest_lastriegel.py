"""GL-17: lokale pytest-Last an der gemeinsamen Stelle ci (pytest_lokal).

xdist (auch -n 1/--tx) geht vor dem Start ans Tor, serielle Laeufe erst
ueber 20 verschiedene Testdateien. Deckel 5: Hans 2026-11-06, SYS-PCLAST-01;
20 Dateien: BAUCH, Plan #3458 (Review 2026-12-30). CI/Worker bleiben frei.
Der Import-Schnappschuss bewahrt Ordner und Schalter vor tests/conftest.py.
Keine pytest-Abhaengigkeit hier; nur die duenne Wurzel-Huelle kennt Hooks.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sys
import zlib

# GL-43: eine append-only Zahlenzeile je regulaerem Kleinlauf, keine Rotation.
LAEUFE_DATEI = "pytest_laeufe.jsonl"
DECKEL = 5
DATEI_SCHWELLE = 20
KIND_VON = ("ci", "graph_pytest", "landen")
UMGEBUNGSNAMEN = ("KS_START_KOORDINATION", "KS_START_DIR", "KS_START_VORRANG",
                  "GITHUB_ACTIONS", "RUNNER_NAME", "PYTEST_XDIST_WORKER", "ProgramData",
                  "MUT_SOURCE_FILE")


def schnappschuss(umgebung=None):
    umgebung = os.environ if umgebung is None else umgebung
    return {k: umgebung[k] for k in UMGEBUNGSNAMEN if k in umgebung}


def _meldung(text):
    print(f"[lastriegel] {text}", file=sys.stderr, flush=True)


def frei(option, umgebung):
    return (umgebung.get("GITHUB_ACTIONS") == "true"
            or "PYTEST_XDIST_WORKER" in umgebung
            or any(getattr(option, k, False)
                   for k in ("collectonly", "help", "version")))


def xdist_aktiv(option):
    """Fehlende Optionen = ohne xdist; unlesbare Optionen gehen laut ans Tor."""
    try:
        return bool(getattr(option, "numprocesses", None) or getattr(option, "tx", ()))
    except Exception as exc:  # Systemgrenze pytest/Plugin-Optionen
        _meldung(f"xdist-Optionen nicht lesbar ({exc}); als Komplettlauf ans Tor.")
        return True


def komplettlauf(option, umgebung, dateien=()):
    return not frei(option, umgebung) and (
        xdist_aktiv(option) or len(set(dateien)) > DATEI_SCHWELLE)


def tx_deckeln(specs, maximum=DECKEL):
    """Nur lokale popen-Specs kuerzen; fremde Rechner unveraendert lassen."""
    ergebnis = []
    lokal = 0
    gekuerzt = False
    for roh in specs:
        anzahl, stern, spec = roh.partition("*")
        if not stern:
            anzahl, spec = 1, roh
        else:
            anzahl = int(anzahl)  # ungueltige Specs bleiben laute Eingabefehler
        if "popen" not in spec.split("//"):
            ergebnis.append(roh)
            continue
        behalten = min(anzahl, max(0, maximum - lokal))
        ergebnis.extend([spec] * behalten)
        lokal += behalten
        gekuerzt |= behalten < anzahl
    return ergebnis, gekuerzt


def deckeln(option, umgebung):
    """tryfirst vor xdists Aufloesung von auto/tx; explizite Maxima gewinnen."""
    if frei(option, umgebung) or getattr(option, "maxprocesses", "fehlt") is not None:
        return
    option.maxprocesses = DECKEL
    try:
        n = getattr(option, "numprocesses", None)
        tx = getattr(option, "tx", ())
    except Exception as exc:  # Systemgrenze Plugin; Erkennung stellt den Lauf ans Tor
        _meldung(f"xdist-Optionen nicht lesbar ({exc}); Deckel nicht aufloesbar, ans Tor.")
        return
    if isinstance(n, int) and n > DECKEL:
        _meldung(f"-n {n} auf {DECKEL} gedeckelt.")
    if not n:
        option.tx, gekuerzt = tx_deckeln(tx)
        if gekuerzt:
            _meldung(f"--tx popen auf {DECKEL} gedeckelt.")


def koordination_laden():
    """Eigene Instanz vor der Test-Isolation; keine gemeinsame Konstante aendern."""
    name = "startkoordination_riegel"
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("startkoordination.py"))
    modul = importlib.util.module_from_spec(spec)
    sys.modules[name] = modul  # dataclasses braucht die Instanz waehrend exec_module
    try:
        spec.loader.exec_module(modul)
    except Exception:
        del sys.modules[name]
        raise
    return modul


class Riegel:
    def __init__(self, umgebung=None, *, messer=None):
        self.umgebung = schnappschuss(umgebung)
        self.ticket = None
        self.zeile_gehaengt = False
        self.koordination = None
        self.verz = None
        self.messer = messer  # CPU-Systemgrenze; anfragen/freigeben bleiben echt
        self.importfehler = None
        if not frei(None, self.umgebung):
            try:
                self.koordination = koordination_laden()
                self.verz = self.koordination.ordner(self.umgebung)
            except Exception as exc:  # Systemgrenze Import: Start bleibt laut fail-open
                self.importfehler = str(exc)
                _meldung(f"startkoordination nicht ladbar ({exc}); Start laeuft sofort; "
                         "Fehler NICHT gezaehlt (Tor-Modul fehlt).")

    def poodle_pruefen(self, option):
        """Nur den Clean-Run abweisen; Mutanten-Exits zaehlen sonst als Treffer."""
        if frei(option, self.umgebung):
            return None
        if self.umgebung.get("MUT_SOURCE_FILE") != "None":
            return None
        if self.umgebung.get("KS_START_KOORDINATION", "").strip().lower() == "aus":
            _meldung("poodle: KS_START_KOORDINATION=aus; Clean-Run laeuft ohne Einlass.")
            return None
        if self.koordination is None:
            _meldung(f"poodle: Tor nicht ladbar ({self.importfehler}); Clean-Run laeuft ohne Einlass.")
            return None
        try:
            stellen = self.koordination.vorfahr_halter_stellen(umgebung=self.umgebung)
        except (self.koordination.psutil.Error, OSError, ValueError) as exc:
            _meldung(f"poodle: Elternkette/Tor nicht lesbar ({exc}); Clean-Run laeuft ohne Einlass.")
            return None
        if any(stelle in KIND_VON for stelle in stellen):
            return None
        return ("poodle-Lauf ohne Einlass abgewiesen (kein Halter ci/graph_pytest/landen "
                "in der Elternkette). Lokal nur ueber python scripts/mutations_start.py "
                "--konfig <poodle.toml> --set-id <Ticket>, sonst GitHub.")

    def laufzeile_anhaengen(self, anzahl):
        """Nur Zahlen, ein write; Fehler an der Dateigrenze laut fail-open."""
        self.zeile_gehaengt = True
        try:
            pid = os.getpid()
            start = self.koordination.psutil.Process().create_time()
            crc = zlib.crc32(f"{pid}:{start!r}:{anzahl}".encode("ascii"))
            zeile = json.dumps(dict(pid=pid, start=start, dateien=anzahl, crc=crc)) + "\n"
            self.verz.mkdir(parents=True, exist_ok=True)
            with (self.verz / LAEUFE_DATEI).open("a", encoding="utf-8") as f:
                f.write(zeile)
        except (OSError, self.koordination.psutil.Error) as exc:
            _meldung("Kleinlauf-Zahlenzeile NICHT geschrieben ("
                     + type(exc).__name__ + "); Start laeuft sofort.")

    def einlassen(self, option, dateien=()):
        if self.ticket is not None:
            return
        dateien = set(dateien)  # conftest reicht einen nur einmal lesbaren Generator.
        klein = not komplettlauf(option, self.umgebung, dateien)
        if klein:
            if (dateien and not self.zeile_gehaengt and not frei(option, self.umgebung)
                    and self.koordination is not None
                    and self.umgebung.get("KS_START_KOORDINATION", "").strip().lower() != "aus"):
                self.laufzeile_anhaengen(len(dateien))
            return
        _meldung("Komplettlauf erkannt; Warteschlange Stelle ci (pytest_lokal), Rang 6.")
        if self.koordination is None:
            _meldung(f"Kein Tor verfuegbar ({self.importfehler}); Start laeuft sofort; "
                     "Fehler NICHT gezaehlt.")
            return
        self.ticket = self.koordination.anfragen(
            "ci", "unbekannt", set_ordner=Path(__file__).resolve().parents[1],
            kind_von=KIND_VON, quelle="pytest_lokal", umgebung=self.umgebung,
            messer=self.messer)
        if self.ticket.grund == "fehler":
            _meldung("Tor gestoert (fehler); Start laeuft sofort, siehe Tor-Fehlerzaehler.")

    def freigeben(self):
        if self.ticket is not None:
            self.koordination.freigeben(self.ticket, ordner_pfad=self.verz)
            self.ticket = None
