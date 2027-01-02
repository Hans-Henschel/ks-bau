#!/usr/bin/env python3
"""pruefvorgang_zaehler — sichtbare Audit-Pruefvorgaenge je Welle zaehlen (E11b).

SYS-LANGSTACK-01 Etappe E11b (PLAN_E11b.md Fassung 6, Hans-Bau-Go 2026-08-20).
Eine gemeinsame Zaehlfunktion (Ein-Werkzeug-Prinzip): sie wohnt HIER und wird
von den Abschluss-Wegen IMPORTIERT — angebunden waren BEIDE Wege: das frühere Abschluss-Skript
der Set-Ordner und `welle_abschluss_engine.py`, je
ueber denselben importierten `drucke_abschluss_baustein`, ohne zweite Kopie
(§9/A6). Das Modul enthaelt deshalb keinerlei Annahmen über einen Weg.

Was gezaehlt wird (PLAN_E11b.md §7.1, wortgetreu): die Funktion arbeitet
zweistufig, weil nur so gemessen belegt ist (§3.C-12):

  Stufe 1 — holen. EINE Abfrage bei Langfuse mit dem gemessenen Filter auf
  `welle_id` (MESS_E11B_ROHDATEN.md L2–L4, seit W-LANGFUSE-LESER-1). Es wird
  KEINE zweite Metadaten-Bedingung geschrieben — der Lese-Weg liefert genau
  eine Bedingung (`spuren_backend._metadaten_filter`).

  Stufe 2 — einordnen. Jeder zurueckgegebene Lauf wird an seinen EIGENEN
  Metadaten eingeordnet. Genau fuenf Toepfe, Reihenfolge = Pruefreihenfolge,
  der erste zutreffende Topf gewinnt:

    C  ausgelassen          anlass != "pruefung" (bau/panel/abnahme/smoke)
    D  nicht bestimmbar     anlass == "pruefung", aber pruef_art fehlt,
                            steht auf "unbekannt" oder ausserhalb der
                            geschlossenen Liste (plan|audit|kontra|smoke|treue,
                            cli_adapter.py TRACE_PRUEF_ARTEN) — wir wissen
                            nicht, was das war
    B  ausgelassen          anlass == "pruefung", pruef_art in
                            {plan, kontra, smoke, treue}; Nebenzahl, kein
                            Kernwert
    E  nicht bestimmbar     anlass == "pruefung", pruef_art == "audit", aber
                            pruefung_id fehlt oder ist leer (Adapter schreibt
                            das Feld nur bei vorhandenem Wert, cli_adapter.py
                            :516-522 — fehlt der Wert, fehlt der Schluessel)
    A  gezaehlt             anlass == "pruefung", pruef_art == "audit",
                            pruefung_id vorhanden; Kernwert bündelt nach
                            pruefung_id

Ausgabe (§7.6): Kernwert urteilsfrei (Zahl verschiedener pruefung_id in Topf A
plus Zahl der Prueflaeufe in Topf A) · drei Nebenzahlen IMMER, auch wenn sie 0
sind (ausgelassen mit Aufschluesselung nach pruef_art · ohne pruef_art ·
Läufe ohne pruefung_id (alle Arten) — die letzte ueber
ALLE Toepfe gezaehlt, einschliesslich Topf C: auch Bau-/Panel-/Smoke-Laeufe,
die nie eine pruefung_id tragen) · optionaler Zusatzwert „erster vollstaendig gruener
Audit-Anlauf“ ueber das E11a-1-Urteil (urteilsgestuetzt, Reihenfolge nach
Startzeit). `nicht bestimmbar` STATT einer Zahl in vier Faellen — Topf D,
Topf E, Limit erreicht ohne vollstaendige Paginierung, Anbieter-Fehler —,
jeweils mit Grund im Klartext, nie eine 0, mehrere Gruende werden alle
genannt. Nie „Pruefrunden gesamt“.

Zusatzwert-Regeln (§7.6): ein Urteil ist unklar, wenn pruef_urteil etwas
anderes als GO traegt (GO|NO-GO|BEFUND|LAUF-FEHLER|SECRET|UNPARSBAR;
gegencheck.py: EXIT_VERDICT_LABEL und _urteil_anhaengen_mit) — so ein Anlauf
ist schlicht nicht gruen und verschwindet nicht. BEFUND ist ein Format-Urteil
fuer Kontra/Treue, kein gruener Audit-Anlauf.
Ein Lauf OHNE Urteil gilt weder als gruen noch als nicht vorhanden: liegt er
zeitlich vor oder in dem ersten vollstaendig gruenen Anlauf, ist der Zusatzwert
nicht bestimmbar; liegt er danach, bleibt er gueltig. Gibt es gar keinen
gruenen Anlauf, aber Laeufe ohne Urteil, ist der Zusatzwert ebenfalls nicht
bestimmbar (denn „keiner“ wuerge Wissen zu, das niemand hat — dieselbe Logik,
vom Plan fuer den Fall „erster gruener Anlauf vorhanden“ geregelt, hier auf
den Fall „keiner vorhanden“ fortgefuehrt). Der Kernwert ist davon nie
betroffen, weil er urteilsfrei ist.

Zweite Auswertung aus derselben Abfrage (S4a, 2026-09-03): dieselben
zurueckgegebenen Laeufe werden ZUSAETZLICH nach (model, cli) gruppiert und in
  Rollen eingeordnet — geplant (anlass=pruefung, pruef_art=plan) · geprueft
  (anlass=pruefung mit pruef_art=audit/kontra/smoke/treue) · gebaut (anlass=bau).
  Ein Pruef-Lauf OHNE lesbare pruef_art (fehlt, leer oder "unbekannt",
  _pruef_art) gehoert NICHT in den Topf geprueft: er erscheint getrennt
  unter dem eigenen Namen "pruefung ohne pruef_art" (_rolle_des_laufs).
  Jeder weitere Anlass (panel/abnahme/smoke, ohne anlass) bleibt unter
  seinem eigenen Namen sichtbar — kein Lauf verschwindet spurlos.
Dafuer wird KEINE zweite Abfrage abgesetzt: eine Abfrage, zwei Auswertungen.
Die vier Merkmale model · cli · anlass · pruef_art kommen als Metadaten am
  Empfaenger an (cli_adapter.py TRACE_METADATA_FELDER, E1d). Wird das
  Abfrage-Limit erreicht (S4c), traegt JEDER der beiden Bloecke eine eigene
  Zeile „>= <limit> — am Anbieter-Limit abgeschnitten“ oder — bei einem
  kleineren, vom Aufrufer gesetzten Abfrage-Limit — „am angeforderten Limit
  abgeschnitten“, damit niemand eine Zahl als vollstaendig liest, die es
  nicht ist.

Betriebs-Sicherheit: die Funktion wirft KEINE Ausnahme wegen Anbieter-Problemen
— falscher Schluessel, toter Endpunkt, Import-Fehler und Limit-Ueberschreitung
ergeben `nicht bestimmbar` mit Grund (MESS_E11B_BERICHT.md M6: Fehler kommen
als Ausnahme, nie als leere Liste; „0 Vorgaenge“ waere falsch gruen). Ein
einzig ValueError fuer ein ungueltiges `limit`-Argument ist Programmierfehler
des Aufrufers, kein Anbieter-Zustand.

Dieses Modul liest keine Geheimnisse: der Zugang steht in `spuren_backend`;
Meldungen nennen nur Variablen-NAMEN, nie Werte.
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import spuren_backend as sb

# --------------------------------------------------------------------------- #
# Grenzwerte — jeder mit Wert · Quelle · Konsequenz (keine stillen Limits).
# --------------------------------------------------------------------------- #
ANBIETER_LIMIT = 100
"""Wert 100 · Quelle: historischer Wert des frueheren Anbieters (am 2026-08-
20 gemessen: limit=500 liefert {"detail":"Limit exceeds maximum allowed value
of 100"}; die gueltige Messung arbeitete mit 100 Laeufen je Abfrage
(MESS_E11B_ROHDATEN.md L1) · Konsequenz: heute nur Schwelle fuer das Etikett
„am Anbieter-Limit abgeschnitten“ (`:362-365`, `:408-411`). Gekappt wird beim
gesetzten Limit, Standard 1000 (`sb.LANGFUSE_MAX_LAUFE`). Erreicht eine Welle
dieses Limit, steht der Kernwert auf `nicht bestimmbar` (Grund: nicht
vollstaendig paginiert) statt still geschnitten zu werden — Paginierung ueber
die Grenze hinaus ist NICHT gemessen."""

PRUEF_URTEIL_KEY = "pruef_urteil"
"""Feedback-Schluessel, unter den E11a-1 das Pruef-Urteil schreibt
(gegencheck._urteil_anhaengen, Score `pruef_urteil`)."""

URTEIL_GO = "GO"

AUSGELASSENE_PRUEF_ARTEN = ("plan", "kontra", "smoke", "treue", "beispiel", "go_nachpruefung", "go_sichtung", "holdout")
"""Topf B (§7.1): Prüfarten, die bewusst nicht in den Kernwert gehen. Wert ·
Quelle: geschlossene Liste TRACE_PRUEF_ARTEN in cli_adapter.py minus
"audit" · Konsequenz: solche Laeufe zaehlen nicht, werden aber als Nebenzahl
mit Aufschluesselung ausgewiesen — spurloses Verschwinden ist rot (§9/A2).
`treue` (Treue-Pruefung, SYS-ZIELFADEN-01 W5) zaehlt wie Plan und Kontra
nicht in den Kernwert.
`holdout` (#3392 S51: Einzelfall-Bestaetigung der Hold-Out-Probe, kein
Bau-Audit) zaehlt ebenfalls nicht in den Kernwert; ohne Eintrag fiele ein
getraceter Holdout-Lauf in Topf D und machte den Kernwert grundlos
„nicht bestimmbar“."""

_GESCHLOSSENE_PRUEF_ARTEN = ("plan", "audit", "kontra", "smoke", "treue", "beispiel", "go_nachpruefung", "go_sichtung", "holdout")

STATUS_ZAHL = "zahl"
STATUS_KEINER = "keiner"
STATUS_UNBESTIMMBAR = "nicht bestimmbar"

WELLEN_WERTE_ANLASS_AUS = "tracing_aus"
WELLEN_WERTE_ANLASS_AUSFALL = "ausfall"
"""W1a (R5, Audit-1): strukturierte Anlass-Werte für `wellen_werte_anlass` am
Rückgabewert von `drucke_abschluss_baustein`. Maschinenwerte (klein, fest,
nicht für den Druck): der Baustein druckt exakt dieselben Zeilen wie vor R5
(E3-Summenzeile „übersprungene Werte: …" bleibt); der Aufrufer
(`ticket_sitzung._abschluss_baustein`) leitet den Sendestand aus diesen
Feldern ab statt aus einer Textsuche in der Ausgabe — das Wort „übersprungen"
steht in der Summenzeile auch bei vollständigem Schreiben."""

TRACING_SCHALTER = "KS_SPUREN_AN"
TRACING_AN = ("1", "true", "yes", "on")
"""Tor fuer alle Spur-Schreibvorgaenge, Wortlaut wie
`gegencheck._urteil_anhaengen` (gegencheck.py:2361-2370): `KS_SPUREN_AN`
in einer dieser Schreibweisen (Kleinschreibung geprueft). Quelle: derselbe
Schalter, der die Huelle ueberhaupt aufzeichnet (`cli_adapter._trace_an`,
cli_adapter.py:528-530) · Konsequenz: ohne Schalter gibt es keine Huelle, also
wird auch nichts geschrieben und keine Bewertungszeile gedruckt — kein Fehler,
keine Spur."""

BEWERTUNG_FEHLER_PRAEFIX = "[pruefvorgang_zaehler] Bewertung nicht geschrieben: "
"""Erste Woerter der einen lauten stderr-Zeile, wenn die Bewertung scheitert
(E3). Sie ist der einzige Kanal: der Abschluss laeuft weiter, die Zaehlung
bleibt unveraendert, kein `sys.exit`."""

BEWERTUNG_MELDUNG_MAX = 300
"""Obergrenze der Fehlermeldung in Zeichen: 300. Quelle: die Meldung landet als
EINE Zeile im Abschluss-Protokoll, dort stehen die Zeilen der Zaehlung und der
Bewertung daneben; ab etwa dieser Laenge draengt ein Anbieter-Body oder eine
verschachtelte Ausnahme die eigentliche Ursache aus dem Blick. Konsequenz: ein
laengerer Text wird sichtbar mit „…“ gekuerzt, Typ und Anfang bleiben lesbar —
keine stille Kuerzung (W-LANGFUSE-BEWERTUNG-1 E3-R2, Fundamental-Fund 2)."""

_STEUERZEICHEN = {code: " " for code in range(0x20)}
_STEUERZEICHEN[0x7F] = " "
"""Steuerzeichen, die in einer stderr-Zeile nichts zu suchen haben: C0
(0x00–0x1F, darunter `\\n` und `\\r`) und DEL (0x7F). Sie werden zu EINEM
Leerzeichen; die uebrigen Unicode-Trennzeichen faengt `str.split()` mit ab."""


# --------------------------------------------------------------------------- #
# Zugriffshilfen — Laeufe kommen je nach Aufrufer als Objekt oder als dict
# (Fake im Pruefstand) und werden beidseitig gleich gelesen
# (Muster: mess_e11b.py _meta/_feld).
# --------------------------------------------------------------------------- #
def _feld(run: Any, name: str, default: Any = None) -> Any:
    if isinstance(run, dict):
        return run.get(name, default)
    return getattr(run, name, default)


def _meta(run: Any) -> dict:
    extra = _feld(run, "extra", None)
    if not isinstance(extra, dict):
        return {}
    metadata = extra.get("metadata", {})
    return metadata if isinstance(metadata, dict) else {}


def _start_schluessel(run: Any):
    """Sortierbarer Schluessel fuer die Startzeit (Reihenfolge nach Startzeit,
    §7.6). datetime wird auf UTC-normalisiert, Strings werden ueber
    datetime.fromisoformat gelesen; was sich nicht lesen laesst, sortiert
    deterministisch ans Ende (Tuple-Ebene 1/2 statt gemischter Typen)."""
    wert = _feld(run, "start_time", None)
    if isinstance(wert, datetime):
        if wert.tzinfo is None:
            wert = wert.replace(tzinfo=timezone.utc)
        return (0, wert)
    text = str(wert) if wert is not None else ""
    try:
        gelesen = datetime.fromisoformat(text)
    except ValueError:
        return (2, text)
    if gelesen.tzinfo is None:
        gelesen = gelesen.replace(tzinfo=timezone.utc)
    return (0, gelesen)


def _urteil(run: Any) -> str | None:
    """Urteil eines Laufs aus dem E11a-1-Feedback. None = kein Urteil an dem
    Lauf · "GO" = gruen · jeder andere Rueckgabe = lesbar, aber nicht gruen
    (NO-GO/LAUF-FEHLER/SECRET/UNPARSBAR — zitiert die Values wortgetreu)."""
    stats = _feld(run, "feedback_stats", None)
    if not isinstance(stats, dict):
        return None
    eintrag = stats.get(PRUEF_URTEIL_KEY)
    if not isinstance(eintrag, dict):
        return None
    werte = eintrag.get("values")
    if not isinstance(werte, dict) or not werte:
        return None
    schluessel = [str(k) for k in werte]
    if all(k == URTEIL_GO for k in schluessel):
        return URTEIL_GO
    return "|".join(sorted(schluessel))


def _pruefung_id(meta: dict) -> str:
    """pruefung_id als Text; "" = fehlt oder leer (Adapter schreibt den
    Schluessel nur bei vorhandenem Wert, cli_adapter.py:516-522)."""
    wert = meta.get(sb.MERKMAL_PRUEFUNG)
    if wert is None:
        return ""
    return str(wert).strip()


def _pruef_art(meta: dict) -> str:
    """pruef_art als Text; "" = fehlt, leer oder "unbekannt" (Rueckfallwert
    TRACE_UNBEKANNT, cli_adapter.py:205/:514) — fachlich dasselbe: wir wissen
    nicht, was das war (§7.1)."""
    wert = meta.get(sb.MERKMAL_PRUEF_ART)
    if wert is None:
        return ""
    text = str(wert).strip()
    if text == "unbekannt":
        return ""
    return text


def _anzeige(meta: dict, schluessel: str) -> str:
    """Anzeigewert eines Merkmals fuer die Modell-Zeilen (S4a); "unbekannt" =
    fehlt, leer oder Leerstring. Nur Anzeige: die fuenf Toepfe der Zaehlung
    behalten ihre eigene, strengere Lesart ("" vs. Rueckfallwert)."""
    wert = meta.get(schluessel)
    if wert is None:
        return "unbekannt"
    text = str(wert).strip()
    return text if text else "unbekannt"


ROLLE_GEPLANT = "geplant"
ROLLE_GEPRUEFT = "geprueft"
ROLLE_GEBAUT = "gebaut"


def _rolle_des_laufs(meta: dict) -> str:
    """Rolle eines Laufs fuer die Modell-Zeilen.

    SYS-BILANZ-BAUER-01 §3.3: Bau-Laeufe liefern hier keine Rolle; gebaut
    kommt allein aus dem quittierten Bericht bzw. nativem Code-Commit.
    Pruefrollen und andere Anlaesse bleiben wie zuvor sichtbar.
    """
    anlass = (str(meta.get(sb.MERKMAL_ANLASS))
              if meta.get(sb.MERKMAL_ANLASS) is not None else "")
    if anlass == "bau":
        # SYS-BILANZ-BAUER-01 §3.3: gebaut kommt aus dem Bau-Bericht,
        # nicht aus dem erfolgsblinden Lauf (keine Doppelzaehlung).
        return None
    if anlass == "pruefung":
        art = _pruef_art(meta)
        if art == "plan":
            return ROLLE_GEPLANT
        # `treue` ausdruecklich (Plan-Gegencheck Fassung 11, SYS-ZIELFADEN-01
        # W5): ohne Eintrag fiele ein Treue-Lauf auf "pruefung ohne pruef_art".
        if art in ("audit", "kontra", "smoke", "treue", "beispiel"):
            return ROLLE_GEPRUEFT
        return "pruefung ohne pruef_art"
    if anlass:
        return anlass
    return "ohne anlass"


# --------------------------------------------------------------------------- #
# Ergebnis
# --------------------------------------------------------------------------- #
@dataclass
class PruefvorgangZaehlung:
    """Ergebnis der Zaehlung — Befundmaterial, keine Betriebsanweisung.

    kernwert None heisst `nicht bestimmbar` (gruende nennt den Grund); die
    Zahlenfelder bleiben dann fuer Introspektion gefuellt, aber textzeilen()
    gibt keine Kernzahl aus (§7.6: „in keinem dieser Faelle wird eine Zahl
    ausgegeben, und in keinem eine 0“)."""
    welle_id: str
    runs_gesamt: int = 0
    bau_huellen: int = 0
    kernwert: int | None = None
    prueflaeufe: int = 0                    # Laeufe in Topf A
    ausgelassen: dict = field(default_factory=dict)   # Topf B nach pruef_art
    ohne_pruef_art: int = 0                 # Topf D
    ohne_pruefung_id: int = 0               # ALLE Laeufe ohne pruefung_id,
                                            # ueber ALLE Toepfe (§7.6) — s.
                                            # Kommentar am Zaehl-Loop
    gruende: list = field(default_factory=list)
    zusatzwert: int | None = None           # Ordinal des ersten gruenen Anlaufs
    zusatzwert_id: str | None = None        # dessen pruefung_id
    zusatzwert_status: str = STATUS_KEINER  # zahl | keiner | nicht bestimmbar
    zusatzwert_gruende: list = field(default_factory=list)
    abfrage_limit: int | None = None        # S4c: genutztes Abfrage-Limit
    limit_erreicht: bool = False            # S4c: Abfrage abgeschnitten
    modelle_je_rolle: dict = field(default_factory=dict)
    # S4a: (model, cli) -> {rolle: anzahl} — aus DEMSELBEN Abfrage-Ergebnis
    # W1a (R5, Audit-1): strukturierter Schreibstand des E3-Blocks (die drei
    # Wellen-Werte) für den Aufrufer (z. B. `ticket_sitzung._abschluss_baustein`),
    # statt Erfolg aus der GEDRUCKTEN Ausgabe abzuleiten — die Summenzeile
    # enthielte „übersprungene Werte: 0" auch bei vollständigem Schreiben.
    wellen_werte_bewertung: Any = None
    """Die `langfuse_bewertung.WellenBewertung` des E3-Blocks; None, wenn die
    Bewertung nicht gelaufen ist (Tracing aus oder Ausfall)."""
    wellen_werte_anlass: str | None = None
    """leer ("") = Bewertung gelaufen (Stand aus `wellen_werte_bewertung`
    zählen); `WELLEN_WERTE_ANLASS_AUS` = Tracing aus (E6a);
    `WELLEN_WERTE_ANLASS_AUSFALL` = Bewertung fehlgeschlagen (Grund in
    `wellen_werte_ausfall_grund`); None = vom Baustein-Lauf nie gesetzt."""
    wellen_werte_ausfall_grund: str = ""
    """Grund des Ausfalls (EINE Zeile), nur bei `WELLEN_WERTE_ANLASS_AUSFALL`."""

    def textzeilen(self) -> list:
        """Der Textbaustein fuer den Wellen-Abschluss (§7.6). Nie
        „Pruefrunden gesamt“; die drei Nebenzahlen stehen IMMER, auch als 0."""
        zeilen = []
        if self.kernwert is None:
            zeilen.append("sichtbare Audit-Pruefvorgaenge je Welle: "
                          "nicht bestimmbar (%s)" % "; ".join(self.gruende))
        else:
            zeilen.append("sichtbare Audit-Pruefvorgaenge je Welle: %d "
                          "(%d Pruef-Laeufe)" % (self.kernwert, self.prueflaeufe))
        if self.zusatzwert_status == STATUS_ZAHL:
            zeilen.append("erster vollstaendig gruener Audit-Anlauf: %d (%s)"
                          % (self.zusatzwert, self.zusatzwert_id))
        elif self.zusatzwert_status == STATUS_UNBESTIMMBAR:
            zeilen.append("erster vollstaendig gruener Audit-Anlauf: "
                          "nicht bestimmbar (%s)"
                          % "; ".join(self.zusatzwert_gruende))
        else:
            zeilen.append("erster vollstaendig gruener Audit-Anlauf: keiner")
        if self.ausgelassen:
            aufschluesselung = ", ".join(
                "%s: %d" % (art, self.ausgelassen[art])
                for art in sorted(self.ausgelassen))
            zeilen.append("ausgelassen: %d (%s)"
                          % (sum(self.ausgelassen.values()), aufschluesselung))
        else:
            zeilen.append("ausgelassen: 0")
        zeilen.append("ohne pruef_art: %d" % self.ohne_pruef_art)
        # Neutral beschriftet (Audit-Befund 2, letzte Runde): Ein Topf-E-Lauf
        # (Audit ohne ID) erhoeht dieselbe Zahl UND loest gleichzeitig einen
        # Audit-Datenfehler aus — eine Beschriftung mit Fehler-Versprechen
        # widerspraeche in genau dem Fall der gleichzeitig gemeldeten
        # Fehlermeldung. Die Zeile sagt nur die Tatsache.
        zeilen.append("Läufe ohne pruefung_id (alle Arten): %d"
                      % self.ohne_pruefung_id)
        # S4c — Limit-Hinweis im BESTEHENDEN Block: ist die Abfrage am Limit
        # abgeschnitten, steht das hier wortgleich (>= <limit>), damit keine
        # Zahl oben als vollstaendig gelesen wird, die es nicht ist.
        if self.limit_erreicht:
            # S4-Nachbesserung Mangel 1: das Etikett nennt das Limit, das
            # WIRKLICH gegriffen hat — ANBIETER_LIMIT oder das kleinere, vom
            # Aufrufer gesetzte Abfrage-Limit (z. B. --pruefvorgang-limit 5).
            genutzt = self.abfrage_limit or ANBIETER_LIMIT
            if genutzt == ANBIETER_LIMIT:
                zeilen.append(">= %d — am Anbieter-Limit abgeschnitten"
                              % genutzt)
            else:
                zeilen.append(">= %d — am angeforderten Limit abgeschnitten"
                              % genutzt)
        # S4a — zweiter Auswertungs-Block aus derselben Abfrage: welche
        # Modelle geplant, geprueft und gebaut haben. Die drei Rollen stehen
        # IMMER (auch als 0 — selbes Versprechen wie die Nebenzahlen oben),
        # weitere Anlaesse nur, wenn sie vorkommen. Seit W-DIRIGENT-D2C wohnt
        # der Block in modelle_zeilen() — textzeilen() haengt genau diese
        # Liste ein (identischer Output, EINE Formatierung, Ein-Werkzeug);
        # derselbe Block ist die Render-Quelle der Buchhaltungs-Fuesse in
        # beiden Abschluss-Adaptern (früheres Abschluss-Skript/welle_abschluss_engine).
        zeilen.extend(self.modelle_zeilen())
        return zeilen

    def modelle_zeilen(self) -> list:
        """Der S4a-Modelle-Teilblock als eigene Liste: Kopfzeile, Modell-
        zeilen ODER der ehrliche Leer-/Unbestimmbar-Fall, plus der S4c-
        Limit-Hinweis des zweiten Blocks. `textzeilen()` haengt genau diese
        Liste ein — der Buchhaltungs-Fuss hinter der Hans-Welle-Bilanz
        (W-DIRIGENT-D2C, beide Abschluss-Wege) druckt dieselbe Liste, es
        gibt keine zweite Formatierung (Ein-Werkzeug-Prinzip)."""
        zeilen = ["Modelle je Rolle (geplant, geprueft, gebaut):"]
        if not self.modelle_je_rolle:
            if self.kernwert is None and self.gruende:
                zeilen.append("  nicht bestimmbar (%s)"
                              % "; ".join(self.gruende))
            else:
                zeilen.append("  keine Läufe in der Abfrage")
        else:
            hauptrollen = (ROLLE_GEPLANT, ROLLE_GEPRUEFT, ROLLE_GEBAUT)
            for modell, cli in sorted(self.modelle_je_rolle):
                rollen = self.modelle_je_rolle[(modell, cli)]
                teile = ["%s %d" % (r, rollen.get(r, 0)) for r in hauptrollen]
                teile += ["%s: %d" % (r, rollen[r])
                          for r in sorted(rollen) if r not in hauptrollen]
                zeilen.append("  %s (%s): %s" % (modell, cli, ", ".join(teile)))
        # S4c — derselbe Hinweis im zweiten Block (dessen Zahlen stammen aus
        # derselben abgeschnittenen Abfrage).
        if self.limit_erreicht:
            # S4-Nachbesserung Mangel 1 — selbe Unterscheidung wie im ersten
            # Block: die Zahlen stammen aus derselben (abgeschnittenen)
            # Abfrage, also traegt auch dieser Hinweis das richtige Etikett.
            genutzt = self.abfrage_limit or ANBIETER_LIMIT
            if genutzt == ANBIETER_LIMIT:
                zeilen.append("  >= %d — am Anbieter-Limit abgeschnitten"
                              % genutzt)
            else:
                zeilen.append("  >= %d — am angeforderten Limit abgeschnitten"
                              % genutzt)
        return zeilen

    def als_dict(self) -> dict:
        """Maschinenlesbare Sicht (fuer Pruefstand und spaetere Aufrufer)."""
        return {
            "welle_id": self.welle_id,
            "runs_gesamt": self.runs_gesamt,
            "kernwert": self.kernwert,
            "prueflaeufe": self.prueflaeufe,
            "ausgelassen": dict(self.ausgelassen),
            "ohne_pruef_art": self.ohne_pruef_art,
            "ohne_pruefung_id": self.ohne_pruefung_id,
            "gruende": list(self.gruende),
            "zusatzwert": self.zusatzwert,
            "zusatzwert_id": self.zusatzwert_id,
            "zusatzwert_status": self.zusatzwert_status,
            "zusatzwert_gruende": list(self.zusatzwert_gruende),
            "abfrage_limit": self.abfrage_limit,
            "limit_erreicht": self.limit_erreicht,
            "modelle_je_rolle": [
                {"model": modell, "cli": cli, "rollen": dict(rollen)}
                for (modell, cli), rollen in sorted(self.modelle_je_rolle.items())
            ],
        }


# --------------------------------------------------------------------------- #
# Kern
# --------------------------------------------------------------------------- #
def _zuszatzwert_aus_topf_a(topf_a: list) -> tuple:
    """Zusatzwert aus den Topf-A-Laeufen: (status, ordinal, pruefung_id,
    gruende). Reihenfolge der Anlaeufe nach Startzeit (§7.6); Gleichstand
    deterministisch nach pruefung_id."""
    vorgaenge: dict = {}
    for run in topf_a:
        vorgaenge.setdefault(_pruefung_id(_meta(run)), []).append(run)
    geordnet = sorted(
        vorgaenge.items(),
        key=lambda kv: (min(_start_schluessel(r) for r in kv[1]), kv[0]))

    urteile = {id(run): _urteil(run) for run in topf_a}
    erster_gruen = None
    for ordinal, (pid, laeufe) in enumerate(geordnet, 1):
        if all(urteile[id(r)] == URTEIL_GO for r in laeufe):
            erster_gruen = (ordinal, pid, laeufe)
            break

    ohne_urteil = [run for run in topf_a if urteile[id(run)] is None]
    if erster_gruen is None:
        if ohne_urteil:
            return (STATUS_UNBESTIMMBAR, None, None,
                    ["kein vollstaendig gruener Anlauf, aber %d Pruef-Lauf/"
                     "Laeufe ohne Urteil — der erste koennte gruen gewesen "
                     "sein" % len(ohne_urteil)])
        return STATUS_KEINER, None, None, []

    ordinal_gruen, pid_gruen, laeufe_gruen = erster_gruen
    letzte_gruen_start = max(_start_schluessel(r) for r in laeufe_gruen)
    fruehe_loecher = [(pos, pid) for pos, (pid, laeufe) in enumerate(geordnet, 1)
                      if pos != ordinal_gruen
                      and any(urteile[id(r)] is None
                              and _start_schluessel(r) <= letzte_gruen_start
                              for r in laeufe)]
    if fruehe_loecher:
        gruende = ["Anlauf %d (%s) ohne Urteil vor oder im ersten "
                   "vollstaendig gruenen Anlauf" % (pos, pid)
                   for pos, pid in fruehe_loecher]
        return STATUS_UNBESTIMMBAR, None, None, gruende
    return STATUS_ZAHL, ordinal_gruen, pid_gruen, []


def _limit_obergrenze():
    """Obergrenze und Quelle fuer ein Abfrage-Limit: Langfuse 1000 (E0 F1:
    `limit` max 1000, 5000 -> HTTP 400 `too_big`). Rueckgabe:
    (obergrenze, quelle)."""
    return sb.LANGFUSE_MAX_LAUFE, "Langfuse-Grenze, gemessen; E0 F1"


def zaehle_audit_pruefvorgaenge(welle_id, limit=None):
    """Sichtbare Audit-Pruefvorgaenge je Welle zaehlen (PLAN_E11b.md §7).

    Eingabe: welle_id (Pflicht) · limit=None nutzt sb.LANGFUSE_MAX_LAUFE.
    Backend: Weiche spuren_backend (KS_SPUREN_BACKEND, Standard langfuse).

    Rueckgabe: PruefvorgangZaehlung — nie eine Ausnahme wegen Anbieter-
    Problemen (dann `nicht bestimmbar` mit Grund). ValueError nur fuer ein
    ungueltiges limit (Programmierfehler des Aufrufers, kein Anbieter-Zustand).
    """
    if not welle_id or not str(welle_id).strip():
        ergebnis = PruefvorgangZaehlung(welle_id=str(welle_id or ""))
        ergebnis.gruende.append("keine welle_id uebergeben")
        ergebnis.zusatzwert_status = STATUS_UNBESTIMMBAR
        ergebnis.zusatzwert_gruende.append("keine welle_id uebergeben")
        return ergebnis
    welle_id = str(welle_id).strip()
    ergebnis = PruefvorgangZaehlung(welle_id=welle_id)

    def _unbestimmbar(grund, kurz=None):
        ergebnis.gruende.append(grund)
        ergebnis.zusatzwert_status = STATUS_UNBESTIMMBAR
        ergebnis.zusatzwert_gruende.append(kurz or grund)
        return ergebnis

    # Backend-Wahl (Weiche): unbekannter Modus = laute Meldung, kein Rueckfall.
    try:
        sb.modus()
    except sb.SpurenBackendFehler as exc:
        return _unbestimmbar("Spuren-Backend: %s" % exc)

    if limit is None:
        limit = sb.LANGFUSE_MAX_LAUFE
    limit = int(limit)
    obergrenze, quelle = _limit_obergrenze()
    if limit < 1 or limit > obergrenze:
        raise ValueError(
            "limit %d ungueltig — erlaubt ist 1..%d (%s)"
            % (limit, obergrenze, quelle))
    ergebnis.abfrage_limit = limit

    # Stufe 1 — holen (Weiche). Genau EINE Metadaten-Bedingung (§9/A10); Fehler
    # des Backends ist `nicht bestimmbar`, nie eine 0 (§9/A7).
    try:
        runs, abgeschnitten = sb.laeufe_der_welle(welle_id, limit=limit)
    except sb.SpurenBackendFehler as exc:
        return _unbestimmbar("Spuren-Backend: %s" % exc, "Spuren-Backend-Fehler")
    except Exception as exc:                            # noqa: BLE001 (§9/A7)
        return _unbestimmbar("Anbieter-Fehler: %s" % type(exc).__name__,
                             "Anbieter-Fehler")
    ergebnis.runs_gesamt = len(runs)

    if abgeschnitten:
        # §9/A8: entweder sauber paginiert oder laut `nicht bestimmbar` —
        # Paginierung jenseits von dem gesetzten Limit ist nicht gemessen
        # und wird nicht behauptet; stilles Abschneiden waere falsch gruen.
        ergebnis.limit_erreicht = True
        ergebnis.gruende.append(
            "Abfrage-Limit erreicht (%d Laeufe zurueckgegeben, nicht "
            "vollstaendig paginiert)" % limit)

    # Stufe 2 — einordnen, Reihenfolge C -> D -> B -> E -> A (§7.1).
    topf_a = []
    topf_b = {}
    topf_d = 0
    topf_e = 0
    prueflaeufe_gesamt = 0
    for run in runs:
        meta = _meta(run)
        # S4a — zweite Auswertung aus DEMSELBEN Abfrage-Ergebnis (keine zweite
        # Abfrage): Rolle je (model, cli) sammeln, VOR jedem Topf-C-Ausscheiden
        # — auch Bau-, Panel- und Abnahme-Laeufe sind hier sichtbar. Beide
        # Merkmale kommen als Metadaten an (cli_adapter.py
        # TRACE_METADATA_FELDER, E1d); fehlen sie (aeltere Laeufe), steht
        # "unbekannt" statt einer Luecke.
        schluessel = (_anzeige(meta, "model"), _anzeige(meta, "cli"))
        rolle = _rolle_des_laufs(meta)
        if rolle is not None:
            rollen = ergebnis.modelle_je_rolle.setdefault(schluessel, {})
            rollen[rolle] = rollen.get(rolle, 0) + 1
        # Nebenzahl `ohne pruefung_id` — ueber ALLE Toepfe gezaehlt (PLAN_E11b.md
        # §7.1: „in jedem Fall ausgegeben, über alle Töpfe gezählt"; §7.6:
        # „Topf E plus alle übrigen Läufe ohne diesen Schlüssel, über alle Töpfe
        # gezählt"), deshalb VOR dem Topf-C-Ausscheiden geprueft: Auch Bau-,
        # Panel-, Abnahme- und Smoke-Laeufe (Topf C) zaehlen hier mit, obwohl
        # sie nie eine pruefung_id tragen (der Adapter schreibt das Feld nur
        # bei vorhandenem Wert, cli_adapter.py:516-522 — fehlt der Wert, fehlt
        # der Schluessel). Die fruehere Begruendung, Bau-Laeufe wuerden „jede
        # Welle mit einer Schein-Zahl belasten", steht DEM Plan entgegen — und
        # der Plan ist der Vertrag (Audit-Runde 1, Befund 1).
        #
        # Fuer den Leser kann die Zahl dadurch gross wirken, und das wird
        # hier ausdruecklich gesagt statt weggemittelt: Sie ist
        # REGELMAESSIG != 0, ohne dass etwas falsch laeuft — gemessenes
        # Beispiel W-REGISTRY-KATALOG-1 (MESS_E11B_ROHDATEN.md L2): 3 Bau-
        # Laeufe ohne ID => im Abschluss steht dort „Läufe ohne pruefung_id
        # (alle Arten): 3",
        # obwohl der Kernwert (2 Audit-Vorgaenge) sauber ist. Die Nebenzahl
        # sagt nur die Tatsache „so viele Laeufe dieser Welle tragen keine
        # pruefung_id" — weder Fehler noch Nicht-Fehler. Genau deshalb ist
        # sie neutral beschriftet (Audit-Befund 2, letzte Runde): Ein
        # Topf-E-Lauf (Audit ohne ID) erhoeht dieselbe Zahl UND loest
        # gleichzeitig einen Audit-Datenfehler aus — eine Beschriftung mit
        # einem Fehler-Versprechen (in die eine oder andere Richtung)
        # widerspraeche in genau dem Fall der gleichzeitig gemeldeten
        # Fehlermeldung. Das Sichtbarkeits-Versprechen des Plans bleibt:
        # Ein ID-loser Lauf verschwindet NIE stumm (§9/A9-b).
        if _pruefung_id(meta) == "":
            ergebnis.ohne_pruefung_id += 1
        anlass = (str(meta.get(sb.MERKMAL_ANLASS))
                  if meta.get(sb.MERKMAL_ANLASS) is not None else "")
        if anlass == "bau":  # dieselbe Unterscheidung wie langfuse_bewertung._bauer_wahl
            ergebnis.bau_huellen += 1
        if anlass != "pruefung":
            continue                                    # Topf C — zaehlt nicht
        prueflaeufe_gesamt += 1
        art = _pruef_art(meta)
        if art == "" or art not in _GESCHLOSSENE_PRUEF_ARTEN:
            topf_d += 1                                 # Topf D
        elif art in AUSGELASSENE_PRUEF_ARTEN:
            topf_b[art] = topf_b.get(art, 0) + 1        # Topf B
        elif _pruefung_id(meta) == "":
            topf_e += 1                                 # Topf E
        else:
            topf_a.append(run)                          # Topf A

    ergebnis.ausgelassen = topf_b
    ergebnis.ohne_pruef_art = topf_d
    if topf_d:
        ergebnis.gruende.append("%d von %d Prueflaeufen ohne pruef_art"
                                % (topf_d, prueflaeufe_gesamt))
    if topf_e:
        ergebnis.gruende.append(
            "%d von %d Audit-Prueflaeufen mit fehlender pruefung_id"
            % (topf_e, topf_e + len(topf_a)))

    if ergebnis.gruende:
        # Mehrere Gruende werden alle genannt (§7.6); keine Zahl, keine 0.
        ergebnis.zusatzwert_status = STATUS_UNBESTIMMBAR
        ergebnis.zusatzwert_gruende.append("Kernwert nicht bestimmbar")
        return ergebnis

    ergebnis.kernwert = len({_pruefung_id(_meta(r)) for r in topf_a})
    ergebnis.prueflaeufe = len(topf_a)
    (status, ordinal, pid, zusatz_gruende) = _zuszatzwert_aus_topf_a(topf_a)
    ergebnis.zusatzwert_status = status
    ergebnis.zusatzwert = ordinal
    ergebnis.zusatzwert_id = pid
    ergebnis.zusatzwert_gruende = zusatz_gruende
    return ergebnis


# --------------------------------------------------------------------------- #
# Gemeinsamer Anschluss BEIDER Abschluss-Wege (§9/A6 — Ein-Werkzeug-Prinzip):
# das frühere Abschluss-Skript UND welle_abschluss_engine.py
# rufen DIESEN Baustein auf. Der §7.6-Textbaustein entsteht genau einmal, hier
# — eine zweite Kopie in einem der beiden Skripte waere die zweite Wahrheit,
# die PLAN_E11b.md §6 (Weg B) fuer E11b ausdruecklich ausschliesst.
# --------------------------------------------------------------------------- #
def _ergaenze_nativen_bau(ergebnis, bau_modelle):
    """Belegte Bauten (model, cli) und native Trailer in die Zaehlung falten.
    (SYS-BILANZ-MODELLE-01 B6.3-2). Aendert AUSSCHLIESSLICH
    `ergebnis.modelle_je_rolle`; kein Schreibweg, keine git-Arbeit
    (die fertigen Modell-IDs kommen als reine Daten aus `bilanz_belege.bau_modelle`).

    SYS-BILANZ-BAUER-01 §3.3: Bericht-Eintraege tragen (model, cli), native
    Trailer weiterhin reine Modell-IDs (cli=claude). Je Paar hoechstens ein
    gebaut-Eintrag; `bau_modelle` leer/None ergaenzt nichts (fail-soft)."""
    for beleg in (bau_modelle or []):
        schluessel = beleg if isinstance(beleg, tuple) else (beleg, "claude")
        rollen = ergebnis.modelle_je_rolle.get(schluessel, {})
        if rollen.get(ROLLE_GEBAUT, 0) > 0:
            continue                        # dasselbe Paar schon gezaehlt
        ergebnis.modelle_je_rolle.setdefault(schluessel, {})[ROLLE_GEBAUT] = \
            rollen.get(ROLLE_GEBAUT, 0) + 1


def _spuren_an() -> bool:
    """Tor fuer Spur-Schreibvorgaenge: `KS_SPUREN_AN` an (Wortlaut wie
    `gegencheck._urteil_anhaengen`, gegencheck.py:2361-2370)."""
    return (os.environ.get(TRACING_SCHALTER, "").strip().lower()
            in TRACING_AN)


def eine_zeile(text) -> str:
    """Einen beliebigen Text auf EINE lesbare Zeile bringen (E3-R3).

    Alle Steuerzeichen (`_STEUERZEICHEN`, darunter `\\n`/`\\r`) werden zu
    einem einzelnen Leerzeichen zusammengezogen; danach wird auf
    `BEWERTUNG_MELDUNG_MAX` Zeichen gekuerzt, die Kuerzung mit „…“ sichtbar
    (keine stille Kuerzung). Gemeinsamer Ort beider Verbraucher: `_eine_meldung`
    (aeusserer Ausnahmezweig des Abschluss-Bausteins) und
    `langfuse_bewertung` (jeder Text, der in `WellenBewertung.fehler` oder
    `WellenBewertung.ausfaelle` landet) — so gilt ueberall dieselbe Grenze."""
    zeile = " ".join(str(text).translate(_STEUERZEICHEN).split())
    if len(zeile) > BEWERTUNG_MELDUNG_MAX:
        zeile = zeile[:BEWERTUNG_MELDUNG_MAX - 1].rstrip() + "…"
    return zeile


def _eine_meldung(exc) -> str:
    """Eine Ausnahme als EINE lesbare Zeile: „Typ: Text“.

    Der Typname steht vorn und bleibt auch bei langem Text lesbar; die
    Bereinigung selbst (Steuerzeichen, Obergrenze `BEWERTUNG_MELDUNG_MAX`)
    macht `eine_zeile`."""
    return eine_zeile("%s: %s" % (type(exc).__name__, exc))


def _bewertung_nach_zaehlung(welle_id, bau_modelle, bewertete_huellen) -> tuple:
    """Die drei Wellen-Werte schreiben und ihre Zeilen drucken (E3).

    Der Aufruf haengt NACH dem bestehenden Zaehlblock, damit dessen Zeilen
    woertlich bleiben (W-LANGFUSE-BEWERTUNG-1 E3, Plan B5). Fail-open: jede
    Ausnahme — auch `ImportError` und unerwartete Fehler — wird als EINE laute
    Zeile auf stderr gemeldet; der Abschluss laeuft weiter, und der
    Rueckgabewert der Zaehlung bleibt unveraendert. Kein `sys.exit`, keine
    Ausnahme nach aussen (Plan B6: ein Schreibfehler wird laut, die uebrigen
    Werte laufen weiter).

    Seit E3-R2 umfasst der Schutz ALLES dieses Teils — Import, Berechnung,
    `textzeilen()` und die Ausgabe: eine Ausnahme aus dem Rendern oder dem
    Drucken landet ebenfalls in der einen stderr-Zeile statt beim Aufrufer.
    Der Meldungstext wird auf eine Zeile zusammengezogen (Steuerzeichen zu
    einem Leerzeichen) und auf `BEWERTUNG_MELDUNG_MAX` Zeichen gekuerzt, damit
    „genau eine Zeile“ auch bei einem mehrzeiligen Fehlertext gilt.

    Rueckgabe (W1a-R5, Audit-1): ein Paar `(ergebnis, grund)`. `ergebnis` ist
    die `langfuse_bewertung.WellenBewertung` des Laufs und `grund` dann None;
    scheitert der Teil selbst, ist `ergebnis` None und `grund` die EINE
    Meldung. Ausgabe und Fail-open bleiben unveraendert (kein zweiter
    Bewertungsaufruf); der Aufrufer (`drucke_abschluss_baustein`) liest den
    Stand aus dem Objekt statt den Text zu durchsuchen."""
    try:
        # Lazy: `langfuse_bewertung` importiert dieses Modul seinerseits.
        import langfuse_bewertung as lb      # noqa: PLC0415
        ergebnis = lb.werte_fuer_welle(welle_id, bau_modelle=bau_modelle,
                                       bewertete_huellen=bewertete_huellen)
        for zeile in ergebnis.textzeilen():
            print("  " + zeile)
        # Schreibfehler und Anbieter-Ausfaelle zusaetzlich laut auf stderr — in
        # den Zeilen stehen sie als „uebersprungen“, hier noch einmal als Meldung
        # (Muster langfuse_bewertung.main).
        for fehler in getattr(ergebnis, "fehler", None) or ():
            sys.stderr.write("[pruefvorgang_zaehler] Bewertung: %s\n" % fehler)
        for ausfall in getattr(ergebnis, "ausfaelle", None) or ():
            sys.stderr.write("[pruefvorgang_zaehler] Ausfall: %s\n" % ausfall)
        return ergebnis, None
    except Exception as exc:                # noqa: BLE001 — Melder, kein Tor
        meldung = _eine_meldung(exc)
        sys.stderr.write("%s%s\n" % (BEWERTUNG_FEHLER_PRAEFIX, meldung))
        return None, meldung


def drucke_abschluss_baustein(welle_id, limit=None, bau_modelle=None,
                              bewertete_huellen=frozenset()):
    """Zaehlen und den §7.6-Textbaustein drucken — der EINE Anschluss beider
    Abschluss-Wege (§9/A6). Der Aufrufer druckt seinen Werkzeug-Kopf selbst;
    die Baustein-Zeilen sind bei beiden Wegen identisch.

    Fail-soft wie die Zaehlung selbst: Kein Anbieter- und kein Programmfehler
    darf einen Wellen-Abschluss stoppen oder haengen lassen. Zeitgrenze der
    Abfrage ist `spuren_backend.HTTP_TIMEOUT_S` (10 s, Connect+Read in einem),
    ohne Wiederholung in `spuren_backend._anfrage`; Quelle: gemessene
    Abfragedauern 1,32–2,13 s (MESS_E11B_ROHDATEN.md L1–L4), ein toter
    Endpunkt antwortet mit Ausnahme nach 7,0 s (MESS_E11B_BERICHT.md M6),
    10 s deckt das ab; Konsequenz: ein haengender Anbieter kostet den
    Abschluss hoechstens ~10 s, danach folgt `nicht bestimmbar` mit Grund —
    kein Absturz, kein Endlos-Warten. Der try/except hier ist die zweite
    Haeltung fuer Programmierfehler des Aufrufers (z. B. ungueltiges limit);
    Anbieter-Zustaende faengt die Zaehlung bereits selbst.

    Rueckgabe: die Zaehlung (Befundmaterial, z. B. fuer den Pruefstand).
    Seit W1a (R5, Audit-1) traegt sie zusaetzlich den strukturierten
    Schreibstand des E3-Blocks als Felder am Objekt: `wellen_werte_bewertung`
    (die WellenBewertung oder None), `wellen_werte_anlass`
    ("" = Bewertung gelaufen, `WELLEN_WERTE_ANLASS_AUS` = Tracing aus,
    `WELLEN_WERTE_ANLASS_AUSFALL` = Bewertung fehlgeschlagen) und
    `wellen_werte_ausfall_grund`. Ausgabezeilen und Rueckgabe-Vertrag fuer
    bestehende Aufrufer und Tests bleiben unveraendert.
    Seit S4a druckt der Baustein ZWEI Bloecke aus derselben EINEN Abfrage:
    die Zaehlung (§7.6) und darunter die Modell-Rollen (welche Modelle
    geplant, geprueft und gebaut haben); ist die Abfrage am Limit
    abgeschnitten (S4c), traegt jeder Block seine eigene Hinweis-Zeile —
    „am Anbieter-Limit abgeschnitten“ oder, bei einem kleineren Aufrufer-
    Limit, „am angeforderten Limit abgeschnitten“.

    Seit W-LANGFUSE-BEWERTUNG-1 E3 kommt darunter ein dritter Block: die drei
    Wellen-Werte `urteil_stimmt_mit_zweitpruefer`, `audit_go_runde1` und
    `audit_runden` samt Zaehlzeilen und der Luecke „NO-GO-Läufe ohne
    Router-Urteil: n“ — geschrieben und gedruckt von
    `langfuse_bewertung.werte_fuer_welle` mit dem schon vorhandenen
    `bau_modelle`. Er laeuft NUR bei `KS_SPUREN_AN` an (ohne Schalter
    gibt es keine Huelle, also nichts zu bewerten) und fail-open
    (`_bewertung_nach_zaehlung`): jeder Fehler ist eine laute stderr-Zeile,
    die beiden Bloecke oben und der Rueckgabewert bleiben unveraendert."""
    try:
        zaehlung = zaehle_audit_pruefvorgaenge(welle_id, limit=limit)
    except Exception as exc:                # noqa: BLE001 — Melder, kein Tor
        zaehlung = PruefvorgangZaehlung(welle_id=str(welle_id or ""))
        zaehlung.gruende.append("Programmfehler: %s" % type(exc).__name__)
        zaehlung.zusatzwert_status = STATUS_UNBESTIMMBAR
        zaehlung.zusatzwert_gruende.append("Programmfehler: %s"
                                           % type(exc).__name__)
    # SYS-BILANZ-MODELLE-01: nativen Claude-Bau (git-abgeleitete Modell-IDs)
    # als `gebaut` einfalten, VOR dem Render — deckt beide Ausgaben ab, weil
    # modelle_zeilen() dieselbe Zaehlung liest (Schritt-06-Melder UND
    # Schritt-07-Fuss). Git-frei: die IDs kommen fertig herein. Greift auch auf
    # dem fail-soft-Pfad (unabhaengig vom Anbieter, genau dann waere der Fuss
    # sonst leer).
    _ergaenze_nativen_bau(zaehlung, bau_modelle)
    for zeile in zaehlung.textzeilen():
        print("  " + zeile)
    if _spuren_an():
        bewertung, grund = _bewertung_nach_zaehlung(welle_id, bau_modelle,
                                                    bewertete_huellen)
        anlass = "" if bewertung is not None else WELLEN_WERTE_ANLASS_AUSFALL
    else:
        bewertung, grund = None, ""
        anlass = WELLEN_WERTE_ANLASS_AUS
        # E6a (W-LANGFUSE-UMSTIEG-1): Eine neu gesetzte Benutzer-Variable sehen
        # nur neu gestartete Prozesse — lang offene Sitzungen anderer Sets
        # laufen nach dem Merge mit altem Umfeld. Statt still nichts zu drucken,
        # meldet der Baustein EINE Zeile, damit "Modelle je Rolle" nicht
        # unbemerkt ausfaellt. Kein neuer Wert, keine Stoppuhr, kein Waechter.
        print("  Mitschrift aus (KS_SPUREN_AN nicht an) — Wellen-Werte nicht "
              "geschrieben (UMSTIEG-1 E6a)")
    # W1a (R5, Audit-1): den Schreibstand des E3-Blocks strukturiert an den
    # Rueckgabewert haengen (kein zweiter Bewertungsaufruf).
    zaehlung.wellen_werte_bewertung = bewertung
    zaehlung.wellen_werte_anlass = anlass
    zaehlung.wellen_werte_ausfall_grund = grund if grund is not None else ""
    return zaehlung


def pruefvorgang_limit_type(wert):
    """argparse-Validierung fuer --pruefvorgang-limit — von BEIDEN
    Abschluss-Wegen benutzt (driftsicher, Ein-Werkzeug). Die Obergrenze ist
    Langfuse 1..1000 (E0 F1). Ein unbekannter Modus ist ein lauter Fehler,
    kein Rueckfall."""
    try:
        zahl = int(wert)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(
            "muss eine ganze Zahl sein: %r" % (wert,))
    try:
        sb.modus()
    except sb.SpurenBackendFehler as exc:
        raise argparse.ArgumentTypeError("Spuren-Backend: %s" % exc) from None
    obergrenze, quelle = _limit_obergrenze()
    if zahl < 1 or zahl > obergrenze:
        raise argparse.ArgumentTypeError(
            "muss zwischen 1 und %d liegen (%s)" % (obergrenze, quelle))
    return zahl
