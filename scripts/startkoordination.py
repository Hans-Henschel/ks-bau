"""Startkoordination (SYS-PCLAST-01 W7, E1 Kern + E2 Sicht): gemeinsame Einlass-Stelle.

Laien-Ebene: Schwere Starts (Modell-CLI, Pruefungen, Tests) warten scharf ab
der Einlass-Grenze (Grundwert 80 % Last, je Rechner einstellbar) nach Einlass in einer Reihe nach (Rang, Nummer).
Hans' Rangfolge 2026-11-24, #1321/7117133428: Helfer 2, Landen 3,
Gegencheck 4, build/cli_adapter 5, ci/graph_pytest 6. Alle warten nach Rang;
Hans (Rang 1) fragt nie an. Helfer sind ueber den Helferstart-Hook angebunden.

Beobachtung ist der Rueckfall: ``SCHWELLE = None`` -> jeder Start wird sofort
eingelassen und festgehalten (Ereignis-Log mit gemessener CPU, Zaehler, Textfile). Die
eine Lesung geschieht vor der Nummer, ausserhalb der Sperre; Wartezeit bleibt 0.
Nur Vorrang fragt die Messquelle nicht ab (CPU im Log null).
Notausgang: ``KS_START_KOORDINATION=aus`` nur auf Hans' Wort, nur pro Aufruf
setzen, nie in die Sitzung exportieren. KS_START_VORRANG=<Grund> nur auf Hans' Wort.

Plan: archivierter Bauplan SYS-PCLAST-01_W7_Startkoordination
(Funktionsweise 1-14). Messwerte: Beleg startkoordination/e0_messproben.md.

Zustand liegt im Ordner (Quelle der Wahrheit):
  nr_<nummer>.json   eine Datei je Wartenden/Halter (Prozess-ID + Startzeit)
  zaehler.json       naechste Nummer, letzter Einlass, einlass_total + einlass_total_zusatz
  zaehler_zusatz.json letzter_einlass_scharf (nur Einlaesse mit gesetzter Schwelle)
  zaehler_rang.json  Rang-Marken, frische Vorgriffe, einlass_rang_total + einlass_rang_total_zusatz
  ereignisse.jsonl   Form 2: Einlass und Freigabe getrennt; kein Rotieren, kein Kuerzen
  fehler.jsonl       je Fehlerfall eine Zeile (nur angehaengt, ohne Sperre -> kein
                     verlorener Zaehlschritt); Zaehlung = Zeilen je Art, sichtbar in ``status``
  ks_start_einlass.lock   OS-Sperre aus ``tor_metrik`` (alle Lese-/Schreibzugriffe)

Das Modul beendet nie einen fremden Prozess; es schreibt und loescht nur eigene
Nummern-Dateien bzw. Nummern-Dateien toter Prozesse (Funktionsweise 9).
Fehlerwege an der Systemgrenze (Ordner, Sperre, Messung, Export) laufen laut ueber
stderr und werden gezaehlt, soweit der Ordner das zulaesst; der Start wird nie
durch Ordnerfehler oder eine gestoerte Sperre blockiert: besetzte Sperre: warten,
gestoerte Sperre: sofort starten. Bei unbekannter Messung wartet das scharfe
Tor dagegen bis zur Rueckkehr einer Lastquelle (GL-12, Fehler-Art messung).
"""
from __future__ import annotations

import argparse
import contextlib
import getpass
import json
import math
import os
import re
import socket
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic as _ersetz_monotonic

import psutil

_SKRIPTE = os.path.dirname(os.path.abspath(__file__))
if _SKRIPTE not in sys.path:
    sys.path.insert(0, _SKRIPTE)

import lastsicht  # noqa: E402  (gemeinsame Host-CPU-Lesung)
import runner_namen  # noqa: E402  (Rechner-Daten, #5324: Einlass-Grenze je Rechner)
import tor_metrik  # noqa: E402  (OS-Sperre, Label-Escaping)

# --- Werte (Wert + Quelle + Konsequenz) -------------------------------------
# Schwelle fuer Last nach Einlass (Messwert + frische und eigene Vorgriffe).
# None = Beobachtungsmodus (jeder sofort).
# Grundwert 80.0 %, Quelle: Hans 2026-11-20, #1321/7047707061, Memo GL-2 2026-11-21.
# Konsequenz: ab der Grenze warten alle Stellen nach Rang (Hans 2026-11-24). None = Beobachtung.
# Je Rechner einstellbar (#5324): config/rechner.json, Feld start_grenze_prozent des Rechners
# (Pflicht-Begleitfeld start_grenze_grund); hans-mini 90 (Hans 2026-12-22). Rechner ohne Feld,
# unbekannte Namen und der neutrale Test-Name behalten den Grundwert; ein ungueltiger Wert
# bricht den Import laut ab (ValueError), nie still. Rueckweg: Feld am Rechner loeschen.
GRENZE_GRUNDWERT = 80.0


def _rechnername() -> str:
    """Rechnername: KS_RECHNER_NAME (nur Tests, wie KS_KERNE_GESAMT; leer = laut ValueError),
    sonst socket.gethostname()."""
    roh = os.environ.get("KS_RECHNER_NAME")
    if roh is not None:
        if not roh.strip():
            raise ValueError("KS_RECHNER_NAME ist leer: nichtleeren Rechnernamen erwartet")
        return roh.strip()
    return socket.gethostname()


def _grenze_lesen(name=None, rechner=None) -> float:
    """Einlass-Grenze dieses Rechners: Feld start_grenze_prozent in config/rechner.json (Vergleich
    ohne Gross-/Kleinschreibung), sonst GRENZE_GRUNDWERT. Fehler der Datei bleiben laut."""
    name = _rechnername() if name is None else name
    rechner = runner_namen.lade_rechner() if rechner is None else rechner
    for schluessel, eintrag in rechner.items():
        if schluessel.lower() == name.strip().lower() and "start_grenze_prozent" in eintrag:
            return float(eintrag["start_grenze_prozent"])
    return GRENZE_GRUNDWERT


GRENZE_PROZENT = _grenze_lesen()
# Derselbe Wert, keine zweite Zahl · Memo Schnittstelle #1672 · einziger Schalter.
# Bei Rueckfall hier None setzen; GRENZE bleibt fuer die scharfe Schatten-Entscheidung.
SCHWELLE = GRENZE_PROZENT
# Haupt-PC: 24 logische Kerne · E0 e0_messproben.md:24 · Wert nur fuer den Fall,
# dass das Betriebssystem keine Kernzahl nennt (os.cpu_count() liefert None).
KERNE_HAUPT_PC = 24


def _kerne_lesen():
    """Logische Kerne dieses Rechners (GL11-E2, Systemgrenze os.cpu_count() / KS_KERNE_GESAMT).

    Wert: Umgebungsvariable KS_KERNE_GESAMT (ganze Zahl >= 1), sonst os.cpu_count() ·
    Quelle: Aufrufer bzw. Betriebssystem · Konsequenz: Vorgriffe und Reserve-Grenze rechnen mit
    dieser Kernzahl (Razer 12, Haupt-PC 24). Die Variable setzen nur die Tests (tests/conftest.py,
    feste 24, damit auch Kindprozesse dieselbe Kernzahl sehen); im Betrieb ist sie nicht gesetzt
    und es gilt os.cpu_count() unveraendert. Ein ungueltiger Wert (keine ganze Zahl, < 1) wird
    laut mit ValueError abgelehnt, nie still ersetzt. Liefert das System None (nicht
    bestimmbar), gilt KERNE_HAUPT_PC (24): der Haupt-PC-Wert, mit dem alle Vorgriffe gemessen
    wurden (#1671); die Vorgriffe bleiben dann wie bisher.
    """
    roh = os.environ.get("KS_KERNE_GESAMT")
    if roh is not None:
        try:
            kerne = int(roh)
        except ValueError:
            kerne = 0
        if kerne < 1:
            raise ValueError(f"KS_KERNE_GESAMT={roh!r} ungueltig: ganze Zahl >= 1 erwartet")
        return kerne
    return os.cpu_count() or KERNE_HAUPT_PC


# Umrechnung Kern -> Prozentpunkte.
KERNE_GESAMT = _kerne_lesen()
# 40,0 Prozentpunkte · halbe Einlass-Grenze des Grundwerts 80, bewusst nicht an die je Rechner
# einstellbare Grenze gekoppelt · eigene Ableitung (BAUCH,
# Plan GL-11 E2). Bedingung: ein Vorgriff muss unter der Grenze bleiben, sonst laesst ein
# ruhender Rechner nie ein. Konsequenz: Haupt-PC (24 Kerne, hoechster Vorgriff 20,8 %)
# unveraendert; ab weniger als 12,5 Kernen deckelt der CI-Vorgriff (500/Kerne) bei 40 %.
VORGRIFF_MAX_PROZENT = 40.0
# 4 Kerne · Hans, Ziel-Karte Rang 1 · nur Pruefwert, kein weiteres Warte-Tor.
RESERVE_KERNE = 4
RESERVE_GRENZE_PROZENT = 100 * (KERNE_GESAMT - RESERVE_KERNE) / KERNE_GESAMT
# Sentinel (keine Zahl): GL-2d T1/T2; fehlendes Argument liest SCHWELLE zur Laufzeit,
# ausdrueckliches None bleibt Beobachtung.
_SCHWELLE_DEFAULT = object()
# Einschwingzeit zwischen zwei Einlaessen. Quelle: E0-Messung
# Beleg startkoordination/e0_messproben.md: Plateau nach 60 s + ein
# Pruefzyklus 15 s = 75 s. Wirkt nur, wenn SCHWELLE gesetzt ist.
EINSCHWING_SEKUNDEN = 75.0
# 75 s · Memo/E0, Plateau + Pruefzyklus · frische Einlaesse auch nach Freigabe buchen.
VORGRIFF_SEKUNDEN = EINSCHWING_SEKUNDEN
# Raenge 2..6 · Hans 2026-11-24, #1321/7117133428 · kein Altern, Helfer zuerst.
RANG_JE_STELLE = {"helfer": 2, "landen": 3, "gegencheck": 4, "build": 5,
                  "cli_adapter": 5, "ci": 6, "graph_pytest": 6, "wecker": 6,
                  "engine": 5}  # GL-45: Rang 5 (BAUCH) · Ziel-Karte Rang 5 "Bau-Laeufe", Hans "beim Bauen".
# 0/75 s · GL-2e Rang-Tabelle, Nah-Regel #1672 · Rang 2/3/4 ohne Pause.
RANG_SPERRE_SEKUNDEN = {2: 0.0, 3: 0.0, 4: 0.0,
                        5: EINSCHWING_SEKUNDEN, 6: EINSCHWING_SEKUNDEN}
# Kerne je Stelle: Wert + Quelle je Zeile (Quelle der Kerne-Werte: #1671).
_KERNE_JE_STELLE = {
    "landen": 1,  # 1 Kern · Router-Schaetzung, ein pytest · Reserve nur im Mittel.
    "gegencheck": 1,  # 1 Kern · Messung #1671 Median -0.05/p90 +3.2 · Vorgriff.
    "build": 1,  # 1 Kern · #1671 Median +0.13/p90 +3.2 · Ausreisser moeglich.
    "cli_adapter": 1,  # 1 Kern · #1671 Median +0.31/p90 +3.2 · Rang 5.
    "ci": 5,  # 5 Kerne · #1671 Median +5.2, -n 5 · weniger Einlaesse.
    "graph_pytest": 1,  # 1 Kern · #1671 Median -0.25/p90 +3.2 · Vorgriff.
    "helfer": 0.7,  # 0,7 Kerne · Messung #1671/7115623796 (hoechstens) · 75 s Vorgriff.
    "wecker": 2,  # GL-17B B6: F1 Spitze 1,72 Kerne; BAUCH, 8,3 Punkte/24 Kerne fuer 75 s.
    "engine": 6,  # GL-45: 6 Kerne (BAUCH) · Compile 6..8 von 24 (w0.py:2881), F4b 5,18 · 25 Punkte/75 s.
}


def vorgriffe_je_stelle(kerne_gesamt):
    """Vorgriff je Stelle in Prozentpunkten fuer einen Rechner mit ``kerne_gesamt`` Kernen,
    je Stelle auf VORGRIFF_MAX_PROZENT gedeckelt."""
    return {s: min(k * 100 / kerne_gesamt, VORGRIFF_MAX_PROZENT)
            for s, k in _KERNE_JE_STELLE.items()}


VORGRIFF_JE_STELLE = vorgriffe_je_stelle(KERNE_GESAMT)
# Zuschlag fuer Ausreisser in der Einschwing-Pause (#6172).
# STREUUNG_KERNE 2,2 Kerne · Quelle: p90 +3,2 Kerne bei build, cli_adapter, gegencheck und
# graph_pytest, minus 1 schon gebuchter Kern (Kommentar an _KERNE_JE_STELLE, Messung #1671;
# Rohausgabe nicht gefunden). Fuer ci, engine und wecker gilt derselbe Zuschlag ohne eigenen Beleg.
# Konsequenz: 9,2 Punkte bei 24 Kernen, 6,9 bei 32, 18,3 bei 12. Pausiert wird nur bei
# messwert + frische + eigene Buchung + Zuschlag >= schwelle; nach einem Bau-Lauf fuer den
# naechsten: 32 Kerne/90 ab 76,9 % CPU, 24 Kerne/80 ab 62,5 %.
# Bewusst strenger als der alte Pauschalwert (32,4 Punkte), wo Buchungen + Zuschlag darueber liegen:
# 12 Kerne Bau nach Bau 35,0 · 24 Kerne ci nach Bau 34,2 · 24 Kerne engine nach Bau 38,3.
# Derselbe Lauf braucht auf einem kleineren Rechner einen groesseren Teil der Leistung.
STREUUNG_KERNE = 2.2
EINSCHWING_HUB_PROZENT = 100 * STREUUNG_KERNE / KERNE_GESAMT
# Pruefzyklus der Wartenden. Quelle: tools/monitoring/prometheus/prometheus.yml.vorlage:4-5
# (scrape_interval 15s); kuerzer wuerde nur dieselbe Messung wiederholen.
ZYKLUS_SEKUNDEN = 15.0
# Lebenszeichen-Abstand fuer Wartende, deren Platz sich nicht aendert. #3839.
# WERT 300 s · QUELLE: ein Drittel der Stille-Grenze `STILLE_MAX = 900`
# (`scripts/adapter_puls.py:151`), damit jedes Stille-Fenster mindestens zwei
# Zeichen sieht · KONSEQUENZ: hoechstens 12 zusaetzliche Zeilen je Stunde Warten;
# KEINE Frist — das Warten selbst bleibt unbegrenzt (nur Einlass oder
# Prozessende beenden es). Grund: im Praxis-Lauf #3483 wartete `cli_pong` 1691 s
# im Einlass und ueberlebte nur, weil sich der Platz aenderte.
LEBENSZEICHEN_S = 300.0
# Zeitgleichheit zweier create_time()-Werte desselben Prozesses (Sekunden).
START_TOLERANZ = 0.01
# W12 #2670: Bestandswerte aus graph_starter._schreibe_json_atomar(),
# Bauplan SYS-WACKLER-01, W12. Beide BAUCH, echte Sperrdauer ungemessen.
# 0,02 s: kurze Pause statt heisser Schleife; kleiner = mehr Versuche/Log,
# groesser = mehr Start-Latenz. Am Fristende nur die verbleibende Zeit warten.
_ERSETZ_PAUSE_S = 0.02
# 10,0 s ab erstem Ersetzversuch: Reissleine gegen dauerhaftes Haengen,
# ggf. mit gehaltener Einlass-Sperre; danach Originalfehler statt Erfolg.
# Kein Start-Gesamtlimit und keine harte Echtzeitgarantie des OS/Schedulers.
_ERSETZ_KAPPE_S = 10.0

ENV_DIR = "KS_START_DIR"            # NUR Test-Ueberschreibung; sonst entstuenden zwei Reihen
ENV_AUS = "KS_START_KOORDINATION"   # Wert "aus" = Ausschalter je Prozess
ENV_TEXTFILE = tor_metrik.ENV_DIR   # KS_TOR_TEXTFILE_DIR
PROM_DATEI = "ks_start_queue.prom"
# Eigene Datei · Memo R10-E1 · alte Exporte koennen Vorrang nicht ueberschreiben.
PROM_DATEI_RANG = "ks_start_rang.prom"
ENV_VORRANG = "KS_START_VORRANG"  # Grund-Text · Hans/Memo · sofort, laut und gezaehlt.
LOG_FORM = 2  # Memo Log Form 2 · Einlass und Laufzeit separat fuer GL-6a/7b.
GRUENDE_EINLASS_RANG = ("vorrang",)  # Memo Versions-Mischung · nie in einlass_total.

CODE_STAND = "gl47"
STELLEN_BASIS = ("cli_adapter", "build", "gegencheck", "graph_pytest", "ci", "helfer", "landen")
ZAEHLER_AUSGELAGERT = ("wecker", "engine")
ALT_MASKE = {"engine": "build"}
OHNE_MASKE = {"wecker": "KINDER_NICHT_BEFREIT; keine verhaltensgleiche Maske (B5)"}
# Neue Startarten ohne Maske: Einfuehrungsregel in 11p, Abschnitt Versions-Mischung.
STELLEN = STELLEN_BASIS + ZAEHLER_AUSGELAGERT
# GL-17B B6: sechs Modell-Kinder einer Routine fragen weiter einzeln an.
KINDER_NICHT_BEFREIT = ("wecker",)
# Gruende, die im Zaehler "Einlass nach Grund" stehen (kind wird nicht gezaehlt).
GRUENDE_EINLASS = ("beobachtung", "frei", "messung_unbekannt", "aus", "fehler")
GRUND_KIND = "kind"
# Fehler-Arten der Zaehlung fehler.jsonl (feste Menge; unbekannte Art = Programmierfehler).
# "zusatz" (GL-2d, Wert: neue Art · Quelle: Audit Runde 1 Einwand B · Konsequenz: ein Schreibfehler der
# scharfen Marke zaehlt als eigener Fehler, nie als zweiter Einlass-Grund desselben Starts).
FEHLER_ARTEN = ("sperre_ordner", "nummer_unlesbar", "loeschen", "elternkette", "export", "zusatz", "messung")
GRUENDE_WARTEN = ("nicht_vorne", "grenze", "einschwingen")

METRIKEN = ("ks_start_wartend", "ks_start_eingelassen",
            "ks_start_aeltester_wartender_sekunden", "ks_start_stand_zeitpunkt_seconds",
            "ks_start_einlass_total")


# --- Reine Entscheidung ------------------------------------------------------
@dataclass(frozen=True)
class Entscheidung:
    einlassen: bool
    grund: str
    vorgriff_summe: float = 0.0


def entscheiden(reihe, eigene_nr, messwert, schwelle, einschwing_sekunden,
                letzter_einlass, jetzt, hub, rang=None, vorgriff=0.0,
                frische_einlaesse=(), letzter_einlass_rang=None,
                regeln=None, vorrang=None) -> Entscheidung:
    """Reine Entscheidung ohne Rechner-Zugriff.

    ``reihe``: Nummern der Wartenden, nach (Rang, Nummer) sortiert. ``messwert``: host_cpu_prozent oder
    ``None`` (= unbekannt). ``schwelle=None`` = Beobachtungsmodus. ``letzter_einlass``:
    Zeitpunkt oder ``None``. Nur der Vorderste kommt regulaer in Frage;
    eingeschwungen wird nur nahe der Grenze
    (messwert + frische und eigene Vorgriffe + hub >= schwelle).
    ``letzter_einlass`` ist die scharfe Marke, nicht die alter Beobachtungsstaende.
    Unbekannter Messwert wartet mit grenze; Vorrang und Beobachtung bleiben frei.
    """
    summe = sum(e["vorgriff"] for e in frische_einlaesse
                if jetzt - e["zeit"] < VORGRIFF_SEKUNDEN)

    def ergebnis(einlassen, grund):
        return Entscheidung(einlassen, grund, summe)

    if vorrang and schwelle is not None:
        return ergebnis(True, "vorrang")
    if schwelle is None:
        return ergebnis(True, "beobachtung")
    if not reihe or reihe[0] != eigene_nr:
        return ergebnis(False, "nicht_vorne")
    if messwert is None:
        return ergebnis(False, "grenze")
    if messwert + summe + vorgriff >= schwelle:
        return ergebnis(False, "grenze")
    if rang is not None:
        sperren = (regeln or {}).get("sperre", RANG_SPERRE_SEKUNDEN)
        einschwing_sekunden = min(einschwing_sekunden, sperren[rang])
        marken = letzter_einlass_rang or {}
        bezuege = [v for r, v in marken.items() if int(r) <= rang]
        if letzter_einlass is not None and (not marken or letzter_einlass > max(marken.values())):
            bezuege.append(letzter_einlass)
        letzter_einlass = max(bezuege) if bezuege else None
    if (messwert + summe + vorgriff + hub >= schwelle and letzter_einlass is not None
            and jetzt - letzter_einlass < einschwing_sekunden):
        return ergebnis(False, "einschwingen")
    return ergebnis(True, "frei")


def _rang(stelle):
    return RANG_JE_STELLE[stelle]


def _vorgriff(stelle):
    return VORGRIFF_JE_STELLE[stelle]


def _reihe(eintraege):
    wartende = [t for t in eintraege if t['zustand'] == 'wartet']

    def rang(t):
        return t['rang'] if 'rang' in t else _rang(t['stelle'])

    reihe = sorted(wartende, key=lambda t: (rang(t), t['nr']))
    # Nur Fernauftraege verschieben; die lokale Nummernfolge bleibt exakt gleich.
    for fern in sorted((t for t in wartende if 'eingereicht' in t),
                       key=lambda t: (t['eingereicht'], t['nr']), reverse=True):
        reihe.remove(fern)
        position = next((i for i, t in enumerate(reihe)
                         if rang(t) > rang(fern) or
                         (rang(t) == rang(fern) and t['eintritt'] > fern['eingereicht'])), len(reihe))
        reihe.insert(position, fern)
    return [t['nr'] for t in reihe]


# --- Hilfen ------------------------------------------------------------------
def _meldung(zeile: str) -> None:
    print(f"[startkoordination] {zeile}", file=sys.stderr, flush=True)


def ordner(umgebung=None) -> Path:
    umgebung = os.environ if umgebung is None else umgebung
    roh = umgebung.get(ENV_DIR, "").strip()
    if roh:
        return Path(roh)
    return Path(umgebung.get("ProgramData", r"C:\ProgramData")) / "ks_startkoordination"


_UNBEKANNT_GEMELDET = set()


def _stelle_form(name):
    # 24 Zeichen · Plan GL-47 E6 (BAUCH): doppelte Laenge von graph_pytest.
    return isinstance(name, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,23}", name) is not None


def _unbekannt_melden(ort, name):
    schluessel = (os.getpid(), ort, name)
    if schluessel not in _UNBEKANNT_GEMELDET:
        _UNBEKANNT_GEMELDET.add(schluessel)
        _meldung(f"{ort}: unbekannte Stelle {name!r} bleibt erhalten.")


def _stelle_lesen(name, ort):
    if not _stelle_form(name):
        raise ValueError(f"{ort}: Stelle {name!r} hat keine gueltige Form")
    if name not in STELLEN:
        _unbekannt_melden(ort, name)


def _stelle_pruefen(stelle: str) -> str:
    if stelle not in STELLEN:
        raise ValueError(f"unbekannte Stelle {stelle!r}; erlaubt: {', '.join(STELLEN)}")
    return stelle


def _set_label(set_id) -> str:
    return tor_metrik._label_wert(set_id) if set_id else "unbekannt"


def _ident(pid=None) -> dict:
    p = psutil.Process(pid)
    return {"pid": p.pid, "start": p.create_time()}


def _lebt(t: dict) -> bool:
    try:
        return abs(psutil.Process(t["pid"]).create_time() - t["start"]) < START_TOLERANZ
    except (psutil.NoSuchProcess, psutil.ZombieProcess):
        return False
    except psutil.AccessDenied:
        return True  # lebt, nur nicht lesbar -> nie einen lebenden Platz entfernen


def _atomar(pfad: Path, text: str, kodierung: str = "ascii") -> None:
    tmp = pfad.with_name(f"{pfad.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding=kodierung, newline="\n") as fh:
            fh.write(text)
        # Unabhaengig von der simulierten Rang-Wanduhr (time ohne monotonic).
        beginn = _ersetz_monotonic()
        versuch = 0
        while True:
            versuch += 1
            try:
                os.replace(tmp, pfad)
                break
            except PermissionError as exc:
                dauer = _ersetz_monotonic() - beginn
                _meldung(f"Ersetzen {pfad}: Konflikt (Versuch {versuch}, "
                         f"{exc}), {dauer:.2f} s.")
                rest = _ERSETZ_KAPPE_S - dauer
                if rest > 0:
                    time.sleep(min(_ERSETZ_PAUSE_S, rest))
                dauer = _ersetz_monotonic() - beginn
                if dauer >= _ERSETZ_KAPPE_S:
                    _meldung(f"Ersetzen {pfad}: Kappe {_ERSETZ_KAPPE_S} s erreicht "
                             f"(Versuch {versuch}, {exc}), {dauer:.2f} s -- gebe auf.")
                    raise
        if versuch > 1:
            _meldung(f"Ersetzen {pfad}: gelang nach {versuch} Versuchen, "
                     f"{_ersetz_monotonic() - beginn:.2f} s.")
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _fehler_zaehlen(verz, art: str, text: str, *, sperrgrund=None, warten=None) -> None:
    """Fehlerfall laut (stderr) UND gezaehlt: eine Zeile an ``fehler.jsonl`` anhaengen.

    Bewusst ohne Sperre: ein Anhaengen verliert keine Zeile eines anderen Prozesses
    (ein Lesen-Aendern-Schreiben unter fehlender Sperre koennte es). Funktioniert auch,
    wenn die Sperre selbst der Fehler ist. Scheitert auch das (Ordner unbeschreibbar),
    steht das laut da: dann ist nichts zaehlbar. Fehlertexte bleiben vollstaendig,
    damit bei Messausfall die Gruende beider Quellen erhalten bleiben. Wirft nie."""
    if art not in FEHLER_ARTEN:
        raise ValueError(f"unbekannte Fehler-Art {art!r}")
    felder = {}
    if sperrgrund is not None or warten is not None:
        if sperrgrund not in ("belegt", "gestoert") or not isinstance(warten, bool):
            raise ValueError("sperrgrund und warten muessen zusammen gueltig gesetzt sein")
        felder = {"sperrgrund": sperrgrund, "warten": warten}
    _meldung(f"FEHLER {art}: {text}")
    try:
        with open(Path(verz) / "fehler.jsonl", "a", encoding="ascii", newline="\n") as fh:
            fh.write(json.dumps({"zeit": _jetzt_iso(), "stand": CODE_STAND,
                                 "art": art, "text": str(text), **felder},
                                sort_keys=True) + "\n")
    except OSError as exc:
        _meldung(f"Fehler {art} NICHT gezaehlt ({exc}).")


class _SchonGezaehlt(OSError):
    """Fehler, der an seiner Quelle schon laut gemeldet und in fehler.jsonl gezaehlt wurde."""


def _fehler_summen(verz) -> dict:
    """Fehler je Art aus ``fehler.jsonl`` (leer, wenn die Datei fehlt)."""
    summen = {a: 0 for a in FEHLER_ARTEN}
    pfad = Path(verz) / "fehler.jsonl"
    if not pfad.exists():
        return summen
    for zeile in pfad.read_text(encoding="ascii", errors="replace").splitlines():
        try:
            art = json.loads(zeile)["art"]
        except (ValueError, KeyError, TypeError):
            _meldung("fehler.jsonl: unlesbare Zeile -- nicht mitgezaehlt.")
            continue
        if not isinstance(art, str):  # z. B. {"art": []} -- nicht hashbar, nicht zaehlbar
            _meldung("fehler.jsonl: Zeile ohne Text-Art -- nicht mitgezaehlt.")
            continue
        if art in summen:
            summen[art] += 1
    return summen


def _eigene_datei_entfernen(verz: Path, nr: int) -> None:
    """Eigene Nummern-Datei abraeumen; fehlende Datei = Ziel erreicht, sonst laut + gezaehlt."""
    try:
        _nr_pfad(verz, nr).unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        _fehler_zaehlen(verz, "loeschen", f"eigene Nummer {nr} nicht loeschbar ({exc})")


def _jetzt_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class _SperreFehler(OSError):
    def __init__(self, text, sperrgrund):
        super().__init__(text)
        self.sperrgrund = sperrgrund


class _SperreBelegt(_SperreFehler):
    """Nur vor Eintritt in den Sperr-Koerper; anfragen entscheidet ueber Neuversuch."""


def _sperre_felder(exc, warten):
    return {"sperrgrund": exc.sperrgrund, "warten": warten} if isinstance(exc, _SperreFehler) else {}


@contextlib.contextmanager
def _gesperrt(verz: Path):
    """OS-Sperre aus tor_metrik; wirft OSError, wenn Ordner/Sperre nicht erhaeltlich."""
    verz.mkdir(parents=True, exist_ok=True)
    fh, grund = tor_metrik._sperre_erwerben_mit_grund(str(verz), "einlass", "ks_start")
    if fh is None:
        if grund == tor_metrik.SPERRE_BELEGT:
            raise _SperreBelegt("Sperre nicht erhaeltlich", "belegt")
        raise _SperreFehler("Sperre nicht erhaeltlich", "gestoert")
    try:
        yield
    finally:
        tor_metrik._sperre_freigeben(fh)


def _nr_pfad(verz: Path, nr: int) -> Path:
    return verz / f"nr_{nr:06d}.json"


def _nr_text(eigen):
    t = dict(eigen)
    if t["stelle"] in ALT_MASKE:
        t["stelle_echt"] = t["stelle"]
        t["stelle"] = ALT_MASKE[t["stelle"]]
    return json.dumps(t)


def _eintraege(verz: Path) -> list:
    """Alle Nummern-Dateien (unter der Sperre lesen).

    Eine unlesbare Datei wird NICHT uebersprungen (sonst koennte ein Nachfolger an einem
    Vordermann vorbeigelassen werden, dessen Platz wir nicht kennen): laut, gezaehlt, und
    ``OSError`` -> Fehlerweg des Aufrufers = eigener Start laeuft mit Grund ``fehler``
    (Fail-open, Hans' Entscheid #1321; Quelle: Plan Punkt 6). Folge: bleibt die Datei
    unlesbar, laufen alle Starts sofort und gezaehlt, bis sie weg ist -- niemand wartet."""
    out = []
    for f in sorted(verz.glob("nr_*.json")):
        try:
            t = json.loads(f.read_text(encoding="utf-8"))
            _eintrag_pruefen(t)
            # Unbekannte echte Stellen behalten die verhaltensgleiche Maske (T9),
            # damit Kind-Befreiung und Export wie bei alten Lesern funktionieren.
            if "stelle_echt" in t and t["stelle_echt"] in STELLEN:
                t["stelle"] = t["stelle_echt"]
            out.append(t)
        except (OSError, ValueError, OverflowError) as exc:
            _fehler_zaehlen(verz, "nummer_unlesbar", f"{f.name} unlesbar ({exc})")
            raise _SchonGezaehlt(f"Nummern-Datei {f.name} unlesbar") from exc
    return out


# Obergrenze fuer Zeitstempel in Nummern-/Zaehlerdateien (Sekunden seit 1970). 10**12 s ist rund das
# Jahr 33658 -- weit ueber jedem echten Zeitpunkt; alles darueber ist kaputte Datei. Ohne Grenze
# wirft ``math.isfinite`` fuer einen grossen JSON-Integer (10**400) selbst ``OverflowError``.
ZAHL_GRENZE = 10**12


def _zahl(x) -> bool:
    """Endliche Zahl innerhalb ``+-ZAHL_GRENZE`` (kein bool, kein NaN/Infinity -- json.loads laesst
    beides durch). Der Int-Vergleich kommt vor ``isfinite``: er wirft nie ``OverflowError``."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    if isinstance(x, int):
        return -ZAHL_GRENZE <= x <= ZAHL_GRENZE
    return math.isfinite(x) and abs(x) <= ZAHL_GRENZE


def _hoechste_nr(verz: Path) -> int:
    """Hoechste Nummer, die als Datei ``nr_*.json`` im Ordner liegt (lebend oder nicht, auch
    unlesbar -- nur der Name zaehlt); 0 wenn keine."""
    hoechste = 0
    for f in verz.glob("nr_*.json"):
        teil = f.stem[3:]
        if teil.isdigit() and len(teil) <= 18:
            hoechste = max(hoechste, int(teil))
    return hoechste


def _ganz(x, minimum: int, maximum: int = 2**62) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and minimum <= x <= maximum


def _eintrag_pruefen(t) -> None:
    """Form einer Nummern-Datei pruefen -- alles, was der Code danach benutzt (Nummer, Prozess-ID,
    Startzeit, Zustand, Stelle, Set, Eintritt). Syntaktisch gueltiges, aber inhaltlich kaputtes
    JSON ist wie eine unlesbare Datei -> ``ValueError``."""
    if not isinstance(t, dict):
        raise ValueError("kein Objekt")
    if not _ganz(t.get("nr"), 1):
        raise ValueError("Feld nr fehlt oder ist keine positive Ganzzahl")
    if not _ganz(t.get("pid"), 1, 2**31 - 1):  # psutil.Process(pid) braucht eine gueltige Prozess-ID
        raise ValueError("Feld pid fehlt oder ist keine gueltige Prozess-ID")
    if not _zahl(t.get("start")) or not _zahl(t.get("eintritt")):
        raise ValueError("Felder start/eintritt fehlen oder sind keine endlichen Zahlen")
    if 'eingereicht' in t and not _zahl(t['eingereicht']):
        raise ValueError('Feld eingereicht ist keine endliche Zahl')
    if t.get("zustand") not in ("wartet", "eingelassen"):
        raise ValueError("Feld zustand ungueltig")
    for feld in ("stelle", "stelle_echt"):
        if feld == "stelle_echt" and feld not in t:
            continue
        name = t.get(feld)
        if not _stelle_form(name):
            raise ValueError(f"Feld {feld} hat keine gueltige Form")
        if name not in STELLEN:
            if not _ganz(t.get("rang"), 2, 6) or "vorgriff" not in t:
                raise ValueError(f"Feld {feld} unbekannt und ohne rang/vorgriff")
            _unbekannt_melden("Nummern-Datei", name)
    if not isinstance(t.get("set"), str):
        raise ValueError("Feld set fehlt oder ist kein Text")
    if "runner" in t and not isinstance(t["runner"], str):  # optional (W7 E3b-Nachzug, #1670)
        raise ValueError("Feld runner ist kein Text")
    if "quelle" in t and not isinstance(t["quelle"], str):  # optional (E7.12e a, #2678)
        raise ValueError("Feld quelle ist kein Text")
    if "rang" in t and not _ganz(t["rang"], 1, 6):
        raise ValueError("Feld rang ungueltig")
    if "vorgriff" in t and (not _zahl(t["vorgriff"]) or t["vorgriff"] < 0):
        raise ValueError("Feld vorgriff ungueltig")
    if "vorrang" in t and not isinstance(t["vorrang"], str):
        raise ValueError("Feld vorrang ist kein Text")


def _zaehler_pruefen(z) -> None:
    """Form von zaehler.json pruefen, inklusive der verschachtelten Zaehler:
    ``einlass_total`` = {Stelle: {Grund: nicht-negative Ganzzahl}} mit Stellen/Gruenden aus den
    festen Stellen; unbekannte Gruende bleiben fuer kuenftige Leser erhalten und
    werden laut gemeldet (GL-2d). Die Werte werden weiterhin streng geprueft."""
    if not isinstance(z, dict):
        raise ValueError("zaehler.json ist kein Objekt")
    if not _ganz(z.get("naechste_nr"), 1):
        raise ValueError("naechste_nr fehlt oder ist keine positive Ganzzahl")
    if z.get("letzter_einlass") is not None and not _zahl(z.get("letzter_einlass")):
        raise ValueError("letzter_einlass ist weder null noch eine endliche Zahl")
    for schluessel in ("einlass_total", "einlass_total_zusatz"):
        if schluessel.endswith("_zusatz") and schluessel not in z:
            continue
        total = z.get(schluessel)
        if not isinstance(total, dict):
            raise ValueError(f"{schluessel} fehlt oder ist kein Objekt")
        for stelle, gruende in total.items():
            _stelle_lesen(stelle, schluessel)
            if not isinstance(gruende, dict):
                raise ValueError(f"{schluessel}[{stelle}] ist kein Objekt")
            for grund, anzahl in gruende.items():
                if grund not in GRUENDE_EINLASS:
                    _meldung(f"{schluessel}[{stelle}]: unbekannter Grund {grund!r} bleibt erhalten.")
                if not _ganz(anzahl, 0):
                    raise ValueError(f"{schluessel}[{stelle}][{grund}] ist keine nicht-negative Ganzzahl")


def _total_zusammen(z, schluessel):
    # Kanonische Lesesicht: Zusatz entfernen, sonst wuerde ein erneutes Schreiben
    # und Lesen dieselben Werte noch einmal addieren. Alt-Schreiber werden addiert.
    total = z[schluessel]
    for stelle, gruende in z.pop(schluessel + "_zusatz", {}).items():
        ziel = total.setdefault(stelle, {})
        for grund, n in gruende.items():
            ziel[grund] = ziel.get(grund, 0) + n


def _total_zerlegen(z, schluessel):
    # Neue Schreibsicht ohne Mutation der vom Aufrufer weiterbenutzten Lesesicht.
    out = dict(z)
    total = out[schluessel] = dict(z[schluessel])
    zusatz = {s: total.pop(s) for s in list(total) if s not in STELLEN_BASIS}
    out.pop(schluessel + "_zusatz", None)
    if zusatz:
        out[schluessel + "_zusatz"] = zusatz
    return out


def _zaehler_lesen(verz: Path) -> dict:
    """Zaehler lesen; inhaltlich kaputt (falsche Form) -> ``ValueError`` (Fehlerweg des Aufrufers:
    laut, gezaehlt, Start laeuft mit Grund ``fehler``)."""
    pfad = verz / "zaehler.json"
    if not pfad.exists():
        return {"naechste_nr": 1, "letzter_einlass": None, "einlass_total": {}}
    try:
        z = json.loads(pfad.read_text(encoding="utf-8"))
        _zaehler_pruefen(z)
        _total_zusammen(z, "einlass_total")
    except OverflowError as exc:  # Lese-Grenze: nie als OverflowError nach aussen
        raise ValueError(f"zaehler.json: Zahl ausser Bereich ({exc})") from exc
    return z


def _zaehler_schreiben(verz: Path, z: dict) -> None:
    _atomar(verz / "zaehler.json", json.dumps(_total_zerlegen(z, "einlass_total"), sort_keys=True))


def _letzter_einlass_scharf(verz: Path):
    """Zusatz-Datei unter derselben OS-Sperre; fehlt sie, gab es noch keine scharfe Marke.

    Dateisystem-Grenze: kaputte Form ist ValueError und nimmt den lauten Fehlerweg.
    Alte Beobachtungsstaende schreiben diese Datei nicht.
    """
    pfad = verz / "zaehler_zusatz.json"
    try:
        z = json.loads(pfad.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(z, dict) or not _zahl(z.get("letzter_einlass_scharf")):
        raise ValueError("zaehler_zusatz.json: letzter_einlass_scharf fehlt oder ist keine endliche Zahl")
    return z["letzter_einlass_scharf"]


def _rang_lesen(verz):
    """Optionale Rang-Datei; alte Staende bleiben unveraendert. Nur unter OS-Sperre."""
    try:
        z = json.loads((Path(verz) / "zaehler_rang.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        z = {}
    if not isinstance(z, dict):
        raise ValueError("zaehler_rang.json: kein Objekt")
    marken = z.setdefault("letzter_einlass_rang", {})
    total = z.setdefault("einlass_rang_total", {})
    frisch = z.setdefault("frische_einlaesse", [])
    if not isinstance(marken, dict) or any(
            r not in ("2", "3", "4", "5", "6") or not _zahl(v) or v < 0 for r, v in marken.items()):
        raise ValueError("zaehler_rang.json: letzter_einlass_rang ungueltig")
    for schluessel in ("einlass_rang_total", "einlass_rang_total_zusatz"):
        total = z.get(schluessel, {})
        if not isinstance(total, dict):
            raise ValueError(f"zaehler_rang.json: {schluessel} ungueltig")
        for stelle, gruende in total.items():
            _stelle_lesen(stelle, schluessel)
            if not isinstance(gruende, dict) or any(
                    g not in GRUENDE_EINLASS_RANG or not _ganz(n, 0) for g, n in gruende.items()):
                raise ValueError(f"zaehler_rang.json: {schluessel} ungueltig")
    _total_zusammen(z, "einlass_rang_total")
    if not isinstance(frisch, list) or any(
            not isinstance(e, dict) or not _zahl(e.get("zeit")) or e["zeit"] < 0
            or not _zahl(e.get("vorgriff")) or e["vorgriff"] < 0 for e in frisch):
        raise ValueError("zaehler_rang.json: frische_einlaesse ungueltig")
    z["frische_einlaesse"] = [e for e in frisch if time.time() - e["zeit"] < VORGRIFF_SEKUNDEN]
    return z


def _rang_schreiben(verz, z, jetzt):
    z["frische_einlaesse"] = [e for e in z["frische_einlaesse"] if jetzt - e["zeit"] < VORGRIFF_SEKUNDEN]
    _atomar(Path(verz) / "zaehler_rang.json",
            json.dumps(_total_zerlegen(z, "einlass_rang_total"), sort_keys=True))


def _entscheidung(verz, eintraege, eigen, wert, schwelle, einschwing, regeln):
    z = _rang_lesen(verz)
    return entscheiden(_reihe(eintraege), eigen["nr"], wert, schwelle, einschwing,
                       _letzter_einlass_scharf(verz), time.time(), EINSCHWING_HUB_PROZENT,
                       rang=eigen["rang"], vorgriff=eigen["vorgriff"],
                       frische_einlaesse=z["frische_einlaesse"],
                       letzter_einlass_rang=z["letzter_einlass_rang"], regeln=regeln,
                       vorrang=eigen["vorrang"])


def _bereinigen(verz: Path) -> list:
    """Lebenszeichen: Nummern toter Prozesse (PID + Startzeit) verschwinden sofort."""
    lebend = []
    for t in _eintraege(verz):
        if _lebt(t):
            lebend.append(t)
        else:
            _eigene_datei_entfernen(verz, t["nr"])  # Name: auch fuer tote Plaetze; laut + gezaehlt
    return lebend


def _zaehlen(z: dict, stelle: str, grund: str) -> None:
    je_stelle = z.setdefault("einlass_total", {}).setdefault(stelle, {})
    je_stelle[grund] = int(je_stelle.get(grund, 0)) + 1


def _ereignis(verz: Path, **felder) -> None:
    felder = {"zeit": _jetzt_iso(), "ereignis": "einlass", **felder,
              "form": LOG_FORM, "stand": CODE_STAND}
    # W7 E3b (#1670): im CI-Lauf (RUNNER_NAME gesetzt, z. B. ks-pc/ks-pc-2) steht der Runner in
    # jeder Zeile; ausserhalb von CI fehlt das Feld (kein Leerwert).
    runner = os.environ.get("RUNNER_NAME", "").strip()
    if runner and "runner" not in felder:
        felder["runner"] = runner
    with open(verz / "ereignisse.jsonl", "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(felder, sort_keys=True) + "\n")


# --- Textfile-Export (Sicht, E2) -------------------------------------------------
def prom_text(eintraege: list, zaehler: dict, jetzt: float) -> str:
    """Metriken aus dem Ordner-Zustand. Feste Label-Mengen, keine PID, kein Befehl.
    Je Stelle alle Gauges auch mit 0, damit Grafana "0 wartend" statt "keine Daten" zeigt."""
    wartend: dict = {}
    halter: dict = {}
    aelteste: dict = {s: 0.0 for s in STELLEN}
    for t in eintraege:
        stelle = t.get("stelle")
        if stelle not in STELLEN:
            _unbekannt_melden("prom_text", stelle)
            continue
        runner = t.get("runner")
        schluessel = (stelle, _set_label(t.get("set")),
                      tor_metrik._label_wert(runner) if runner else "")
        if t.get("zustand") == "wartet":
            wartend[schluessel] = wartend.get(schluessel, 0) + 1
            aelteste[stelle] = max(aelteste[stelle], max(0.0, jetzt - float(t.get("eintritt", jetzt))))
        elif t.get("zustand") == "eingelassen":
            halter[schluessel] = halter.get(schluessel, 0) + 1
    z: list = []

    def kopf(name, typ, hilfe):
        z.append(f"# HELP {name} {hilfe}")
        z.append(f"# TYPE {name} {typ}")

    def gauge_je_set(name, daten):
        for stelle in STELLEN:
            keys = sorted(k for k in daten if k[0] == stelle) or [(stelle, "", "")]
            for (_, s, r) in keys:
                z.append(f'{name}{{stelle="{stelle}",set="{s}",runner="{r}"}} '
                         f'{daten.get((stelle, s, r), 0)}')

    kopf("ks_start_wartend", "gauge", "Wartende Starts je Stelle, Set und Runner (leer ausserhalb der CI)")
    gauge_je_set("ks_start_wartend", wartend)
    kopf("ks_start_eingelassen", "gauge", "Eingelassene, noch laufende Starts je Stelle, Set und Runner (leer ausserhalb der CI)")
    gauge_je_set("ks_start_eingelassen", halter)
    kopf("ks_start_aeltester_wartender_sekunden", "gauge", "Alter des aeltesten Wartenden je Stelle")
    for stelle in STELLEN:
        z.append(f'ks_start_aeltester_wartender_sekunden{{stelle="{stelle}"}} {aelteste[stelle]:.3f}')
    kopf("ks_start_stand_zeitpunkt_seconds", "gauge", "Zeitpunkt dieses Standes (Unix-Sekunden)")
    z.append(f"ks_start_stand_zeitpunkt_seconds {jetzt:.3f}")
    kopf("ks_start_einlass_total", "counter", "Einlaesse je Stelle und Grund")
    gezaehlt = zaehler.get("einlass_total", {})
    for stelle in STELLEN:
        for grund in GRUENDE_EINLASS:
            z.append(f'ks_start_einlass_total{{stelle="{stelle}",grund="{grund}"}} '
                     f'{int(gezaehlt.get(stelle, {}).get(grund, 0))}')
    return "\n".join(z) + "\n"


_export_aus_gemeldet = False


def prom_rang_text(einlass_rang_total, jetzt):
    """Eigene Metrik-Namen: kein doppelter Kopf im Textfile-Sammler (Memo R10-E1)."""
    z = ["# HELP ks_start_vorrang_total Scharfe Vorrang-Einlaesse je Stelle",
         "# TYPE ks_start_vorrang_total counter"]
    for stelle in STELLEN:
        z.append(f'ks_start_vorrang_total{{stelle="{stelle}"}} '
                 f'{einlass_rang_total.get(stelle, {}).get("vorrang", 0)}')
    z += ["# HELP ks_start_rang_stand_zeitpunkt_seconds Zeitpunkt dieses Rang-Standes",
          "# TYPE ks_start_rang_stand_zeitpunkt_seconds gauge",
          f"ks_start_rang_stand_zeitpunkt_seconds {jetzt:.3f}"]
    return "\n".join(z) + "\n"


def _export_ziel(verz=None) -> tuple:
    """(Ordner oder None, Zustand). Fehlt/ungueltig -> Export aus, laut (einmal je Prozess).

    Eine fehlende Variable ist eine gewollte Lage (nur laut). Ein UNGUELTIGES Ziel ist ein
    Fehler an der Systemgrenze: zusaetzlich gezaehlt (Art ``export``, einmal je Prozess)."""
    global _export_aus_gemeldet
    ziel, zustand = tor_metrik.export_ziel_abnehmen()
    if ziel is None and not _export_aus_gemeldet:
        _export_aus_gemeldet = True
        _meldung(f"Export {zustand} -- Grafana sieht diese Reihe nicht.")
        if zustand.startswith("ungueltig") and verz is not None:
            _fehler_zaehlen(verz, "export", f"Exportziel {zustand}")
    return ziel, zustand


def _exportieren(verz, eintraege: list, zaehler: dict) -> None:
    ziel, _ = _export_ziel(verz)
    if ziel is None:
        return
    try:
        _atomar(Path(ziel) / PROM_DATEI, prom_text(eintraege, zaehler, time.time()))
        rang = _rang_lesen(verz)
        _atomar(Path(ziel) / PROM_DATEI_RANG, prom_rang_text(rang["einlass_rang_total"], time.time()))
    except (OSError, ValueError) as exc:
        _fehler_zaehlen(verz, "export", f"Export nach {ziel} fehlgeschlagen ({exc})")


# --- Messung (gemeinsame Host-CPU-Lesung, beide Quellen) -----------------------------
_LETZTE_MESSQUELLE = None
_LETZTE_PROMETHEUS_FEHLT = None
_LETZTE_MESSGRUND = ""


def messen():
    """Maximum beider Lastquellen oder None; Herkunft fuer das Einlass-Ereignis."""
    global _LETZTE_MESSQUELLE, _LETZTE_PROMETHEUS_FEHLT, _LETZTE_MESSGRUND
    try:
        befund = lastsicht.host_cpu_lesen()
        _LETZTE_MESSQUELLE = befund["quelle"]
        _LETZTE_PROMETHEUS_FEHLT = befund["prometheus_prozent"] is None
        _LETZTE_MESSGRUND = (f"Prometheus: {befund['grund_prometheus']}; "
                             f"psutil: {befund['grund_psutil']}")
        if befund["prozent"] is None:
            _meldung(f"Messung unbekannt ({_LETZTE_MESSGRUND}).")
        elif _LETZTE_PROMETHEUS_FEHLT:
            _meldung(f"Prometheus ohne Wert, psutil {befund['prozent']:.1f} %")
        return befund["prozent"]
    except Exception as exc:  # noqa: BLE001 -- Bestandsvertrag: Messung bleibt unbekannt
        _LETZTE_MESSQUELLE = "keine"
        _LETZTE_PROMETHEUS_FEHLT = True
        _LETZTE_MESSGRUND = f"Messung fehlgeschlagen ({type(exc).__name__}: {exc})"
        _meldung(_LETZTE_MESSGRUND)
        return None


# --- Einlass ---------------------------------------------------------------------
@dataclass
class Ticket:
    stelle: str
    set_id: str
    grund: str
    nr: int | None = None      # None = keine eigene Nummer (kind/aus/fehler)
    wartezeit: float = 0.0
    cpu: float | None = None
    rang: int | None = None
    eingelassen: float | None = None
    vorrang: str | None = None


def _fehlerweg(stelle, set_id, grund, text, verz=None, nr=None, eintritt=None,
               schwelle=_SCHWELLE_DEFAULT, umgebung=None,
               sperre_wartezeit_sekunden=0.0) -> Ticket:
    """Start laeuft sofort, laut; Zaehlung/Log best effort (kein Ordner -> nicht zaehlbar, laut)."""
    umgebung = os.environ if umgebung is None else umgebung
    _meldung(f"{text} -- Start laeuft sofort (Grund {grund}).")
    schwelle = SCHWELLE if schwelle is _SCHWELLE_DEFAULT else schwelle
    jetzt = time.time()
    eintritt = jetzt if eintritt is None else eintritt
    wartezeit = max(0.0, jetzt - eintritt)
    sperrfelder = ({"sperre_wartezeit_sekunden": round(sperre_wartezeit_sekunden, 3)}
                   if sperre_wartezeit_sekunden > 0 else {})
    if verz is not None:
        if nr is not None:
            _eigene_datei_entfernen(verz, nr)  # sonst bliebe ein "Wartender" stehen
        try:
            with _gesperrt(verz):
                zaehler = _zaehler_lesen(verz)
                _zaehlen(zaehler, stelle, grund)
                _zaehler_schreiben(verz, zaehler)
                _ereignis(verz, stelle=stelle, set=set_id, wartezeit_sekunden=round(wartezeit, 3),
                          cpu_prozent=None, grund=grund, warte_gruende={}, nr=None, rang=_rang(stelle),
                          modus="beobachtung" if schwelle is None else "scharf",
                          eintritt=eintritt, eingelassen=jetzt, gebucht_prozentpunkte=0,
                          vorrang=umgebung.get(ENV_VORRANG, "")[:200] or None,
                          schatten_grund=None, vorgriff_summe_prozentpunkte=None,
                          grenze_prozent=schwelle, **sperrfelder)
                _exportieren(verz, _bereinigen(verz), zaehler)
        except (OSError, ValueError) as exc:
            _meldung(f"Zaehlung von {grund} nicht moeglich ({exc}) -- NICHT gezaehlt.")
    return Ticket(stelle, set_id, grund, None, wartezeit, None, rang=_rang(stelle))


def _halter_stellen(prozess, eintraege, *, selbst=True):
    """Lazy PID+Startzeit-Abgleich; Kind-Pruefung endet beim ersten passenden Halter."""
    halter = [t for t in eintraege if t.get("zustand") == "eingelassen"]
    if not halter and not selbst:
        return
    for v in ([prozess] if selbst else []) + prozess.parents():
        start = v.create_time()
        yield from (h["stelle"] for h in halter
                    if h["pid"] == v.pid and abs(h["start"] - start) < START_TOLERANZ)


def vorfahr_halter_stellen(prozess=None, *, umgebung=None):
    """Stellen aller Halter in Selbst/Elternkette, naechster zuerst.

    Ohne Argument gilt der eigene Prozess; unlesbare Prozesse werfen psutil.Error.
    """
    prozess = psutil.Process() if prozess is None else prozess
    verz = ordner(umgebung)
    with _gesperrt(verz):
        return tuple(_halter_stellen(prozess, _bereinigen(verz)))


def _kind_von_halter(verz, eintraege: list, kind_von=None) -> bool:
    try:
        # Bestandsaufrufer prueften nur Eltern; der neue Filter teilt die oeffentliche
        # Selbst+Vorfahr-Sicht (wichtig auch fuer einen bereits gehaltenen ci-Platz).
        stellen = _halter_stellen(psutil.Process(), eintraege, selbst=kind_von is not None)
        # Unbekannte Stellen koennten Kinder einzeln bremsen: nicht still befreien.
        # Ihr Halter ist schon eingelassen; das Kind wartet nur auf Rang und Last.
        return (any(s in STELLEN and s not in KINDER_NICHT_BEFREIT for s in stellen) if kind_von is None
                else any(s in kind_von for s in stellen))
    except psutil.Error as exc:
        # Entscheid: Elternkette nicht lesbar -> weder "kein Kind" (das Kind wuerde sich hinter
        # dem eigenen Halter anstellen = Selbst-Stau) noch "Kind" (ungezaehlter Vorbeilauf),
        # sondern Fehlerweg: der eigene Start laeuft sofort, Grund ``fehler`` (Fail-open, Hans'
        # Entscheid #1321), laut + gezaehlt. Folge: hoechstens dieser eine Start ist unkoordiniert.
        _fehler_zaehlen(verz, "elternkette", f"Elternkette nicht lesbar ({exc})")
        raise _SchonGezaehlt("Elternkette nicht lesbar") from exc


def anfragen(stelle: str, set_id: str, *, schwelle=_SCHWELLE_DEFAULT,
              einschwing=EINSCHWING_SEKUNDEN, zyklus=ZYKLUS_SEKUNDEN, messer=None,
              set_ordner=None, regeln=None, quelle=None, kind_von=None, umgebung=None,
              ohne_warten=False, eingereicht=None) -> Ticket | None:
    """Einlass holen; kehrt erst zurueck, wenn der Start laufen darf. Keine Warte-Frist:
    ein Wartender endet nur durch Einlass oder durch sein Prozessende.

    ``quelle`` (optional, E7.12e a, #2678): Herkunft des Einlasses als Text, z. B. ``cli_adapter``
    fuer Helfer-Laeufe unter der Stelle ``helfer``; steht nur in Nummern-Datei und Ereignis, wenn
    gesetzt. Aendert weder Rang noch Vorgriff (die folgen allein der Stelle).

    ``set_ordner``: kennt die Stelle keine Set-Kennung, wird sie hier aus dem Ordner bestimmt
    (``set_schalter.ticket_kennung_aus_cwd``, startet git) -- erst NACH dem Ausschalter.
    ``kind_von``: nur Halter dieser Stellen befreien; None behaelt den Bestandsweg.
    ``umgebung``: vollstaendige Sicht auf Schalter und Ordner; None liest os.environ.
    ``ohne_warten``: nur erster Pruefzyklus; bei Ablehnung Nummer abgeben und None.
    ``eingereicht``: optionaler endlicher Zeitstempel des Fernauftrags; ohne ihn
    bleiben Dateiformat und Reihenfolge der oertlichen Starts unveraendert."""
    global _LETZTE_MESSQUELLE, _LETZTE_PROMETHEUS_FEHLT, _LETZTE_MESSGRUND
    _LETZTE_MESSQUELLE = None
    _LETZTE_PROMETHEUS_FEHLT = None
    _LETZTE_MESSGRUND = ""
    schwelle = SCHWELLE if schwelle is _SCHWELLE_DEFAULT else schwelle
    if eingereicht is not None and not _zahl(eingereicht):
        raise ValueError('eingereicht ist keine endliche Zahl')
    _stelle_pruefen(stelle)
    set_id = str(set_id) if set_id else "unbekannt"
    messer = messer if messer is not None else messen
    umgebung = os.environ if umgebung is None else umgebung
    if umgebung.get(ENV_AUS, "").strip().lower() == "aus":
        return _fehlerweg(stelle, set_id, "aus", f"{ENV_AUS}=aus (Ausschalter dieses Prozesses)",
                          verz=ordner(umgebung), schwelle=schwelle, umgebung=umgebung)
    vorrang = umgebung.get(ENV_VORRANG, "").strip()
    if ENV_VORRANG in umgebung and not vorrang:
        _meldung("VORRANG ohne Grund ignoriert")
    if vorrang:
        # 200 Zeichen · Memo Notausgang/Bestands-Fehlerlog · begrenzter Grund-Text im Log.
        vorrang = vorrang[:200]
        _meldung(f"VORRANG ({vorrang}): Stelle {stelle}, Rang {_rang(stelle)}")
    # Memo Schritt 1/1b, Audit Runde 1: sofort heisst auch ohne Warten auf
    # die Messquelle. Kein Mess-Aufruf, kein Wartender; CPU bleibt unbekannt.
    sofort = bool(vorrang)
    if set_id == "unbekannt" and set_ordner:
        try:
            import set_schalter  # noqa: PLC0415  (lazy: Modul bleibt ohne git importierbar)
            set_id = str(set_schalter.ticket_kennung_aus_cwd(str(set_ordner)) or "unbekannt")
        except Exception:  # noqa: BLE001  fail-open: Kennung ist nur Beschriftung
            set_id = "unbekannt"
    verz = ordner(umgebung)
    nr = None
    ticket = None
    wert_beob = None
    warten = schwelle is not None and not sofort
    anmeldung = time.time()
    letzte_meldung = anmeldung
    sperre_gemeldet = False
    sperre_wartezeit = 0.0

    def sperre_melden():
        nonlocal letzte_meldung, sperre_gemeldet
        jetzt = time.time()
        if not sperre_gemeldet or jetzt - letzte_meldung >= LEBENSZEICHEN_S:
            _meldung(f"Sperre belegt, warte weiter, Platz bleibt, seit {jetzt - anmeldung:.0f} s.")
            letzte_meldung = jetzt
            sperre_gemeldet = True

    def ablehnen():
        # Auch eine nicht wartende Last-Anfrage muss ihre Nummer sicher
        # abgeben. Belegte Sperre ist kein Ordnerfehler / Fail-open-Einlass.
        while True:
            try:
                with _gesperrt(verz):
                    _eigene_datei_entfernen(verz, nr)
                return None
            except _SperreBelegt:
                sperre_melden()
                time.sleep(zyklus)

    try:
        while True:
            versuch_beginn = time.time()
            try:
                if schwelle is None and not sofort:
                    # Eine Beobachtungs-Lesung vor der Nummer, ausserhalb der Sperre.
                    # Kinder eines Halters messen nicht (Kurz-Pruefung unter der Sperre).
                    with _gesperrt(verz):
                        if _kind_von_halter(verz, _bereinigen(verz), kind_von):
                            return Ticket(stelle, set_id, GRUND_KIND)
                    wert_beob = messer()
                with _gesperrt(verz):
                    vorhanden = _bereinigen(verz)
                    if _kind_von_halter(verz, vorhanden, kind_von):
                        return Ticket(stelle, set_id, GRUND_KIND)
                    z = _zaehler_lesen(verz)
                    # Nummer > Zaehler UND > jede vorhandene Datei; nie fremde Plaetze ersetzen.
                    neu = max(int(z["naechste_nr"]), _hoechste_nr(verz) + 1)
                    eintritt = anmeldung if warten else time.time()
                    eigen = {"nr": neu, "stelle": stelle, "set": set_id,
                             "zustand": "eingelassen" if sofort else "wartet",
                             "eintritt": eintritt, **_ident(),
                             "rang": (regeln or {}).get("rang", RANG_JE_STELLE)[stelle],
                             "vorgriff": _vorgriff(stelle), "vorrang": vorrang}
                    if eingereicht is not None:
                        eigen['eingereicht'] = eingereicht
                    runner = umgebung.get("RUNNER_NAME", "").strip()
                    if runner:
                        eigen["runner"] = runner
                    if quelle:
                        eigen["quelle"] = str(quelle)
                    # Exklusiv anlegen: nr erst setzen, wenn die Datei uns gehoert.
                    while True:
                        eigen["nr"] = neu
                        try:
                            with open(_nr_pfad(verz, neu), "x", encoding="ascii", newline="\n") as fh:
                                fh.write(_nr_text(eigen))
                            break
                        except FileExistsError:
                            neu += 1
                    nr = neu
                    try:
                        z["naechste_nr"] = nr + 1
                        _zaehler_schreiben(verz, z)
                        if schwelle is None or sofort:
                            # Nummer ziehen UND einlassen im selben Sperr-Abschnitt.
                            schatten = _entscheidung(verz, vorhanden + [eigen], eigen, wert_beob,
                                                     GRENZE_PROZENT if schwelle is None else schwelle,
                                                     einschwing, regeln)
                            grund = (("beobachtung" if vorrang or wert_beob is not None else "messung_unbekannt")
                                     if schwelle is None else schatten.grund)
                            ticket = _einlassen(verz, nr, eigen, z, grund, wert_beob,
                                                scharf=schwelle is not None, grenze_prozent=schwelle, warte_gruende={},
                                                schatten_grund=schatten.grund if schwelle is None else None,
                                                vorgriff_summe=schatten.vorgriff_summe,
                                                messquelle=_LETZTE_MESSQUELLE,
                                                prometheus_fehlt=_LETZTE_PROMETHEUS_FEHLT)
                        else:
                            _exportieren(verz, _bereinigen(verz), z)
                    except Exception:
                        # Eigene reservierte Datei noch UNTER der Sperre abraeumen.
                        _eigene_datei_entfernen(verz, nr)
                        raise
                break
            except _SperreBelegt:
                if ohne_warten:
                    return None
                if not warten:
                    raise
                sperre_wartezeit += time.time() - versuch_beginn
                sperre_melden()
                # Keine Pause hier: der Sperr-Versuch hat selbst bereits gewartet.
    except (OSError, ValueError, KeyError, psutil.Error) as exc:
        if not isinstance(exc, _SchonGezaehlt):
            _fehler_zaehlen(verz, "sperre_ordner", f"Ordner/Sperre {verz}: {exc}",
                            **_sperre_felder(exc, warten))
        return _fehlerweg(stelle, set_id, "fehler", f"Ordner/Sperre {verz}: {exc} "
                          "(Ordner/Sperre selbst gestoert: Einlass-Zaehler nicht moeglich)",
                          verz=None, eintritt=anmeldung if warten else None,
                          schwelle=schwelle, umgebung=umgebung,
                          sperre_wartezeit_sekunden=sperre_wartezeit)
    if ticket is not None:
        _meldung(f"Einlass ({ticket.grund}"
                 + (", keine Schwelle gesetzt" if schwelle is None else "")
                 + f"): Stelle {stelle}, "
                 f"Set {set_id}, gewartet 0.0 s.")
        return ticket

    letzter_platz = None
    gemeldet = False
    # #3839: Zeitpunkt der letzten Ausgabe. Jede Melde-Zeile (Eintritt, Platzwechsel,
    # Lebenszeichen) setzt ihn, damit die naechste erst wieder nach
    # `LEBENSZEICHEN_S` kommt. Das Warten selbst bleibt unbegrenzt (keine Frist).
    # Genommen wird die Modul-Uhr `time.time` — dieselbe Naht, ueber die der ganze
    # Warteweg seine Wartezeit misst; keine zweite Zeitquelle im selben Loop.
    warte_gruende = {}
    messfehler_gemeldet = False
    while True:
        versuch_beginn = time.time()
        try:
            ergebnis = _zyklus(verz, nr, eigen, schwelle, einschwing, messer, warte_gruende,
                               regeln, sperre_wartezeit)
        except _SperreBelegt:
            if ohne_warten:
                return ablehnen()
            if not warten:
                raise
            sperre_melden()
            # Ganze Entscheidung verwerfen; der naechste Zyklus misst neu.
            time.sleep(zyklus)
            sperre_wartezeit += time.time() - versuch_beginn
            continue
        except (OSError, ValueError, KeyError, psutil.Error) as exc:
            if not isinstance(exc, _SchonGezaehlt):
                _fehler_zaehlen(verz, "sperre_ordner", f"Ordner/Sperre {verz}: {exc}",
                                **_sperre_felder(exc, warten))
            return _fehlerweg(stelle, set_id, "fehler", f"Ordner/Sperre {verz}: {exc}",
                              verz=verz, nr=nr, eintritt=eintritt, schwelle=schwelle,
                              umgebung=umgebung,
                              sperre_wartezeit_sekunden=sperre_wartezeit)
        if isinstance(ergebnis, Ticket):
            if schwelle is None or gemeldet or ergebnis.grund != "frei":
                _meldung(f"Einlass ({ergebnis.grund}"
                         + (", keine Schwelle gesetzt" if schwelle is None else "")
                         + f"): Stelle {stelle}, Set {set_id}, gewartet {ergebnis.wartezeit:.1f} s.")
            return ergebnis
        if ohne_warten:
            return ablehnen()
        platz, grund, wert = ergebnis
        # Nicht-Vorderste messen gar nicht: ihr None ist kein Messausfall.
        if wert is None and grund == "grenze" and not messfehler_gemeldet:
            _fehler_zaehlen(verz, "messung", _LETZTE_MESSGRUND)
            messfehler_gemeldet = True
        warte_gruende[grund] = warte_gruende.get(grund, 0) + 1
        if not gemeldet:
            gemeldet = True
            _meldung(f"wartet auf Einlass: Platz {platz} (Rang {eigen['rang']}), Grund {grund}, gemessen "
                     f"{'nicht gemessen' if wert is None else f'{wert:.1f} %'}, Schwelle {schwelle}.")
            letzte_meldung = time.time()
        elif platz != letzter_platz:
            _meldung(f"Platzwechsel: jetzt Platz {platz} (Rang {eigen['rang']}) ({grund}).")
            letzte_meldung = time.time()
        elif time.time() - letzte_meldung >= LEBENSZEICHEN_S:
            # #3839: Lebenszeichen statt Stoppuhr. Ohne diese Zeile sendet ein
            # Wartender bei gleichbleibendem Platz ueberhaupt keine Bytes, und
            # `praxis_lauf.fuehre_schritt` bricht ihn nach `STILLE_MAX` still ab.
            _meldung(f"wartet weiter auf Einlass: Platz {platz} (Rang {eigen['rang']}), "
                     f"seit {time.time() - eintritt:.0f} s.")
            letzte_meldung = time.time()
        letzter_platz = platz
        time.sleep(zyklus)


def _zyklus(verz, nr, eigen, schwelle, einschwing, messer, warte_gruende, regeln=None,
            sperre_wartezeit_sekunden=0.0):
    """Ein Pruefzyklus. Rueckgabe: Ticket (eingelassen) oder (platz, grund, messwert)."""
    global _LETZTE_MESSQUELLE, _LETZTE_PROMETHEUS_FEHLT, _LETZTE_MESSGRUND
    with _gesperrt(verz):
        eintraege = _bereinigen(verz)
        reihe = _reihe(eintraege)
        z = _zaehler_lesen(verz)
        vorne = bool(reihe) and reihe[0] == nr
        if not any(t["nr"] == nr for t in eintraege):
            raise OSError(f"eigene Nummer {nr} fehlt im Ordner")
        if eigen["vorrang"]:
            e = _entscheidung(verz, eintraege, eigen, None, schwelle, einschwing, regeln)
            return _einlassen(verz, nr, eigen, z, e.grund, None,
                              scharf=schwelle is not None, grenze_prozent=schwelle, warte_gruende=warte_gruende,
                              vorgriff_summe=e.vorgriff_summe,
                              sperre_wartezeit_sekunden=sperre_wartezeit_sekunden)
        if schwelle is None or not vorne:
            e = _entscheidung(verz, eintraege, eigen, None, schwelle, einschwing, regeln)
            if e.einlassen:
                return _einlassen(verz, nr, eigen, z, e.grund, None,
                                  scharf=schwelle is not None, grenze_prozent=schwelle, warte_gruende=warte_gruende,
                                  vorgriff_summe=e.vorgriff_summe,
                                  sperre_wartezeit_sekunden=sperre_wartezeit_sekunden)
            _exportieren(verz, _bereinigen(verz), z)
            return reihe.index(nr) + 1, e.grund, None
    _LETZTE_MESSQUELLE = None
    _LETZTE_PROMETHEUS_FEHLT = None
    _LETZTE_MESSGRUND = ""
    wert = messer()  # ausserhalb der Sperre: die Messung darf andere nicht aufhalten
    with _gesperrt(verz):
        eintraege = _bereinigen(verz)
        reihe = _reihe(eintraege)
        z = _zaehler_lesen(verz)
        if not any(t["nr"] == nr for t in eintraege):
            raise OSError(f"eigene Nummer {nr} fehlt im Ordner")
        e = _entscheidung(verz, eintraege, eigen, wert, schwelle, einschwing, regeln)
        if e.einlassen:
            return _einlassen(verz, nr, eigen, z, e.grund, wert,
                              scharf=schwelle is not None, grenze_prozent=schwelle, warte_gruende=warte_gruende,
                              vorgriff_summe=e.vorgriff_summe,
                              messquelle=_LETZTE_MESSQUELLE,
                              prometheus_fehlt=_LETZTE_PROMETHEUS_FEHLT,
                              sperre_wartezeit_sekunden=sperre_wartezeit_sekunden)
        _exportieren(verz, _bereinigen(verz), z)
        return reihe.index(nr) + 1, e.grund, wert


def _einlassen(verz, nr, eigen, z, grund, wert, *, scharf, warte_gruende, grenze_prozent=None,
               schatten_grund=None, vorgriff_summe=0.0, messquelle=None,
               prometheus_fehlt=None, sperre_wartezeit_sekunden=0.0) -> Ticket:
    jetzt = time.time()
    rang_z = _rang_lesen(verz)
    eigen["zustand"] = "eingelassen"
    eigen["eingelassen"] = jetzt
    _atomar(_nr_pfad(verz, nr), _nr_text(eigen))
    z["letzter_einlass"] = jetzt
    if grund != "vorrang":
        _zaehlen(z, eigen["stelle"], grund)
    _zaehler_schreiben(verz, z)
    if scharf:
        # Der Einlass ist oben schon als Grund gebucht: ein Marken-Schreibfehler darf denselben
        # Start nicht zusaetzlich als "fehler" zaehlen. Laut melden, eigene Fehler-Art, weiter.
        try:
            _atomar(verz / "zaehler_zusatz.json", json.dumps({"letzter_einlass_scharf": jetzt}))
        except OSError as exc:
            _fehler_zaehlen(verz, "zusatz", f"Marke letzter_einlass_scharf nicht geschrieben: {exc}")
    if scharf:
        rang_z["letzter_einlass_rang"][str(eigen["rang"])] = jetzt
    rang_z["frische_einlaesse"].append({"zeit": jetzt, "vorgriff": eigen["vorgriff"]})
    if grund == "vorrang" and scharf:
        total = rang_z["einlass_rang_total"].setdefault(eigen["stelle"], {})
        total["vorrang"] = total.get("vorrang", 0) + 1
    try:
        _rang_schreiben(verz, rang_z, jetzt)
    except OSError as exc:
        _fehler_zaehlen(verz, "zusatz", f"zaehler_rang.json nicht geschrieben: {exc}")
    wartezeit = max(0.0, jetzt - float(eigen["eintritt"]))
    messfelder = ({"messquelle": messquelle, "prometheus_fehlt": prometheus_fehlt}
                  if messquelle is not None else {})
    if sperre_wartezeit_sekunden > 0:
        messfelder["sperre_wartezeit_sekunden"] = round(sperre_wartezeit_sekunden, 3)
    if eigen.get("quelle"):  # nur wenn gesetzt (E7.12e a); Hook-Helfer tragen es nicht
        messfelder["quelle"] = eigen["quelle"]
    _ereignis(verz, stelle=eigen["stelle"], set=eigen["set"], wartezeit_sekunden=round(wartezeit, 3),
              cpu_prozent=wert, grund=grund, warte_gruende=warte_gruende,
              nr=nr, rang=eigen["rang"], modus="scharf" if scharf else "beobachtung",
              eintritt=eigen["eintritt"], eingelassen=jetzt, gebucht_prozentpunkte=eigen["vorgriff"],
              vorgriff_summe_prozentpunkte=vorgriff_summe, schatten_grund=schatten_grund,
              vorrang=eigen["vorrang"] or None, grenze_prozent=grenze_prozent,
              einschwing_hub_prozent=EINSCHWING_HUB_PROZENT, **messfelder)
    _exportieren(verz, _bereinigen(verz), z)
    return Ticket(eigen["stelle"], eigen["set"], grund, nr, wartezeit, wert,
                  eigen["rang"], jetzt, eigen["vorrang"] or None)


def freigeben(ticket: Ticket, ordner_pfad=None) -> None:
    """Platz abgeben. Ohne eigene Nummer (kind/aus/fehler) nichts zu tun."""
    if ticket.nr is None:
        return
    verz = Path(ordner_pfad) if ordner_pfad else ordner()
    try:
        with _gesperrt(verz):
            _eigene_datei_entfernen(verz, ticket.nr)
            try:
                _ereignis(verz, ereignis="freigabe", nr=ticket.nr, stelle=ticket.stelle,
                          set=ticket.set_id, rang=ticket.rang,
                          laufzeit_sekunden=(max(0.0, time.time() - ticket.eingelassen)
                                             if ticket.eingelassen is not None else None))
            except OSError as exc:
                _fehler_zaehlen(verz, "sperre_ordner", f"Freigabe-Log Nummer {ticket.nr}: {exc}")
            _exportieren(verz, _bereinigen(verz), _zaehler_lesen(verz))
    except (OSError, ValueError, psutil.Error) as exc:
        if not isinstance(exc, _SchonGezaehlt):
            _fehler_zaehlen(verz, "sperre_ordner", f"Freigabe Nummer {ticket.nr}: {exc}",
                            **_sperre_felder(exc, False))
        _meldung(f"Freigabe von Nummer {ticket.nr} nicht moeglich ({exc}); "
                 "der Platz verschwindet mit dem Prozessende.")


@contextlib.contextmanager
def einlass(stelle: str, set_id: str, *, oertlich=False, **kwargs):
    """``with einlass("cli_adapter", set_id): <schwerer Start>`` -- Platz bis zum Ende gehalten."""
    # Vertreter warten ohne Lastplatz; oertliche Projekt-Tests und Worker
    # halten ihren eigenen Platz weiterhin bis zum Ende.
    if not oertlich and stelle in ("build", "gegencheck", "graph_pytest"):
        import verteiler
        if verteiler.aktiv():
            yield None
            return
    verz = ordner()
    ticket = anfragen(stelle, set_id, **kwargs)
    try:
        yield ticket
    finally:
        freigeben(ticket, verz)


# --- status ------------------------------------------------------------------------
def status() -> dict:
    verz = ordner()
    ziel, zustand = tor_metrik.export_ziel_abnehmen()
    aus = {
        "ordner": str(verz),
        "modus": "beobachtung" if SCHWELLE is None else f"schwelle {SCHWELLE}",
        "einschwing_sekunden": EINSCHWING_SEKUNDEN,
        "ausschalter_dieses_prozesses": os.environ.get(ENV_AUS, "").strip().lower() == "aus",
        "export": f"{ziel}{os.sep}{PROM_DATEI}" if ziel else zustand,
        "wartend": [], "halter": [], "einlass_total": {}, "fehler_total": {},
    }
    if not verz.is_dir():
        aus["hinweis"] = "Ordner fehlt: noch nie benutzt"
        return aus
    try:
        with _gesperrt(verz):
            eintraege = _bereinigen(verz)
            zaehler = _zaehler_lesen(verz)
        aus["fehler_total"] = _fehler_summen(verz)
    except (OSError, ValueError) as exc:
        aus["hinweis"] = f"Zustand nicht lesbar: {exc}"
        return aus
    jetzt = time.time()
    for t in sorted(eintraege, key=lambda x: ((x["rang"] if "rang" in x else _rang(x["stelle"])), x["nr"])):
        zeile = {"nr": t["nr"], "stelle": t.get("stelle"), "set": t.get("set"),
                 "rang": t["rang"] if "rang" in t else _rang(t["stelle"]),
                 "alter_sekunden": round(jetzt - float(t.get("eintritt", jetzt)), 1)}
        if t["zustand"] == "wartet":
            zeile["platz"] = len(aus["wartend"]) + 1
        (aus["wartend"] if t.get("zustand") == "wartet" else aus["halter"]).append(zeile)
    aus["einlass_total"] = zaehler.get("einlass_total", {})
    return aus


def _status_ausgeben(s: dict, als_json: bool) -> None:
    if als_json:
        print(json.dumps(s, indent=2, sort_keys=True))
        return
    print(f"Modus: {s['modus']} (Einschwingzeit {s['einschwing_sekunden']} s)")
    print(f"Ordner: {s['ordner']}")
    print(f"Export: {s['export']}")
    if s["ausschalter_dieses_prozesses"]:
        print(f"Ausschalter {ENV_AUS}=aus ist in DIESEM Prozess gesetzt")
    if "hinweis" in s:
        print(f"Hinweis: {s['hinweis']}")
    print(f"Wartend ({len(s['wartend'])}):")
    for t in s["wartend"]:
        print(f"  Platz {t['platz']} (Rang {t['rang']}) Nr {t['nr']}  {t['stelle']}  {t['set']}  seit {t['alter_sekunden']} s")
    print(f"Halter ({len(s['halter'])}):")
    for t in s["halter"]:
        print(f"  Nr {t['nr']} (Rang {t['rang']})  {t['stelle']}  {t['set']}  seit {t['alter_sekunden']} s")
    print(f"Fehler nach Art (fehler.jsonl): {json.dumps(s['fehler_total'], sort_keys=True)}")
    print(f"Einlaesse nach Stelle/Grund: {json.dumps(s['einlass_total'], sort_keys=True)}")


def rechteprobe() -> dict:
    """Rechte-Probe fuer das aufrufende Konto (z. B. CI-Runner Konto NetworkService).

    Zeigt je Schritt ausdruecklich: Ordner anlegen, Probedatei schreiben, Sperre erwerben und
    freigeben (``tor_metrik``), Probedatei loeschen. Wirft nie; je Schritt ``ok`` oder Fehlertext
    (Quelle: #1668 Pflicht, Hans 2026-11-11; eine ``ci``-Zeile im Log allein beweist das nicht)."""
    verz = ordner()
    try:
        konto = getpass.getuser()
    except Exception as exc:  # Systemgrenze: Konto nicht lesbar ist kein Abbruchgrund
        konto = f"unbekannt ({type(exc).__name__})"
    schritte: dict = {}
    probe = verz / f"rechteprobe_{os.getpid()}.tmp"

    def schritt(name, fn):
        try:
            fn()
            schritte[name] = "ok"
            return True
        except Exception as exc:  # Probe darf nie werfen; Fehler laut
            schritte[name] = f"{type(exc).__name__}: {exc}"
            _meldung(f"rechteprobe FEHLER {name}: {exc}")
            return False

    def sperre():
        # Dieselbe Sperrdatei wie der echte Einlass (_gesperrt, Name "einlass"): nur so zeigt die
        # Probe, dass das Konto die tatsaechlich genutzte Datei oeffnen und sperren darf.
        with _gesperrt(verz):
            pass

    schritt("ordner_anlegen", lambda: verz.mkdir(parents=True, exist_ok=True))
    if schritt("schreiben", lambda: probe.write_text("probe", encoding="ascii")):
        schritt("sperre", sperre)
        schritt("loeschen", probe.unlink)
    else:
        schritte["sperre"] = "nicht versucht (Schreiben fehlgeschlagen)"
        schritte["loeschen"] = "nicht versucht (Schreiben fehlgeschlagen)"
    return {"konto": konto, "ordner": str(verz), "schritte": schritte,
            "alles_ok": all(v == "ok" for v in schritte.values())}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Startkoordination: Stand der Einlass-Reihe")
    sub = ap.add_subparsers(dest="befehl", required=True)
    st = sub.add_parser("status", help="Reihe, Halter, Modus, Ordner, Export-Ort")
    st.add_argument("--json", action="store_true")
    sub.add_parser("rechteprobe", help="Schreiben/Sperre/Loeschen im Einlass-Ordner pruefen (Exit immer 0)")
    args = ap.parse_args(argv)
    if args.befehl == "rechteprobe":
        print(json.dumps(rechteprobe(), sort_keys=True, ensure_ascii=True))
        return 0
    _status_ausgeben(status(), args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
