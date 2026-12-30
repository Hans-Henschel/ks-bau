#!/usr/bin/env python3
"""langfuse_bewertung — Bewertungs-Werte an Langfuse-Huellen haengen (W-LANGFUSE-BEWERTUNG-1).

E1: Befehl `fund` — das Router-Urteil ueber einen Pruefer-Lauf (Fund-Triage A/B →
`bestaetigt`, D → `verworfen`; C bekommt keinen Wert) als BOOLEAN-Wert
`fund_bestaetigt` an die Huelle dieses Pruefer-Laufs haengen. Die Kennung
`<pruefung_id>-<platz>-fund_bestaetigt` ist fest: ein zweiter Aufruf ersetzt den
Wert statt ihn zu verdoppeln (Plan B2; Live-Beleg = Reissleine E1).

E2: Befehl `welle` — aus den vorhandenen `pruef_urteil`-Werten drei Werte
rechnen und idempotent schreiben: `urteil_stimmt_mit_zweitpruefer` (je Pruefung
an beide Pruefer-Huellen), `audit_go_runde1` je eindeutigem Bau-Lauf und
`audit_runden` als Wellen-Wert an die juengste Bau-Huelle; bei mehreren Bau-Modellen mit dem
Kommentar `mehrere Bauer`. Zu wenige auswertbare Urteile, eine abgeschnittene
Abfrage, `nicht bestimmbar` oder eine fehlende Bau-Huelle ergeben KEINEN Wert
(keine 0). Plan B2, B5 E2, B6, B9.

E3: Anschluss am Welle-Abschluss (2026-10-26) — `werte_fuer_welle` haengt als
letzte Ausgabezeile die Luecke „NO-GO-Laeufe ohne Router-Urteil: n“ an. Den
Bestand von `fund_bestaetigt` liest dafuer die Boolean-Metrik-Abfrage
(`view: scores-boolean`, Filter `name`), Zeitfenster der Welle; ist diese
zweite Abfrage nicht moeglich (Ausfall), steht dort
`nicht bestimmbar (Grund)` statt einer 0. Der Aufruf haengt in
`pruefvorgang_zaehler.drucke_abschluss_baustein` (Tor `KS_SPUREN_AN`,
fail-open: jeder Fehler ist eine laute Zeile, der Abschluss laeuft weiter).
Plan B5 E3, B7 Punkt 1.

W1a (W-Dauerbewertung, 2026-11-08) — `schreibe_landen_tests_gruen`: `ticket_sitzung.py landen`
schreibt unmittelbar nach dem Pflicht-Testlauf (VOR dem Abbruch bei Rot, nur so landet gerade der
rote erste Versuch) den BOOLEAN-Wert `landen_tests_gruen` an die juengste Bau-Huelle der Welle
(`ticket-<nr>`). Kennung `<welle_id>-landen-<versuch>`: jeder Landen-Versuch schreibt seinen eigenen
Wert mit UTC-Zeitstempel, keine lokale Zaehl-Datei („erster Versuch" = frueheste Kennung). Ziel und
die „mehrere Bauer"-Regel stammen aus derselben Zielwahl wie `audit_runden` (`_bauer_wahl`).
Kein zweiter Schreibweg: der Wert geht ueber `spuren_backend.score_haengen`; ohne Bau-Huelle,
abgeschnittene Abfrage oder mit Spuren-Backend-Fehler wird nichts gesendet — je Fall eine laute
stderr-Zeile, die Landung laeuft weiter.

W2-E1 (2026-11-11) — `nachlese`: liest per `gh` die abgeschlossenen Laeufe von `ks-tests-pc.yml`
auf `mergify/merge-queue/*`, Job `ks-tests` (success 1 / failure 0, sonst kein Wert), ordnet
Laeufe mit GENAU einem PR (aus dem Lauf-Titel `displayTitle`, "merged #N") ueber den Kopf-Zweig dem Ticket zu und
schreibt `merge_tests_gruen` (BOOLEAN, Kennung `ticket-<nr>-merge-<run_id>-<attempt>`, jeder Versuch ein eigener Wert) an dessen
Bau-Huelle.
`ticket_sitzung.py landen` ruft den Befehl am Ende fail-soft auf.

Aufruf:
  python scripts/langfuse_bewertung.py fund --pruefung <12 Zeichen> --platz <0|1>
         --urteil <bestaetigt|verworfen> [--grund <Text>]
  python scripts/langfuse_bewertung.py welle --welle-id <Welle>
         [--bau-modell <Name> ...]
  python scripts/langfuse_bewertung.py nachlese

Plan: Papiere:vorhaben/bau-system/877-sys-telemetrie-langfuse-01/BAUPLAN_SYS-TELEMETRIE-LANGFUSE-01_W-BEWERTUNG.md (B1, B2, B5),
Papiere:vorhaben/bau-system/1192-sys-telemetrie-langfuse-01/BAUPLAN_SYS-TELEMETRIE-LANGFUSE-01_W-DAUERBEWERTUNG.md (W1a-E1, W1a-E2).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE), str(_HERE.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pruefvorgang_zaehler  # noqa: E402
import spuren_backend  # noqa: E402

FUND_NAME = "fund_bestaetigt"
FUND_EINORDNUNG_NAME = "fund_einordnung"
# W8-E1 Plan: eigener kategorischer Wert; feste Kennung ersetzt bei Wiederholung.
PAAR_SIGNAL_NAME = "go_paar_signal"
GO_NACHPRUEFUNG = "go_nachpruefung"
GO_SICHTUNG = "go_sichtung"
# Wert 20 · Quelle Hans / W8b-E1 · Konsequenz: hoechstens 20 je Aufruf;
# Tagesstart ist Sache des Starters, kein lokaler Zustand, keine Senk-Regel.
STICHPROBE_ANZAHL = 20
# Drei Muster · Quelle W8b-Probe, BAUCH ungemessen · Konsequenz: verzerrter Pool.
# EIN Praefix genuegt fuer beide Schreibweisen: `plan/_runtime/` aus alten
# Papieren enthaelt `_runtime/`; der fruehere Doppel-Eintrag waere ein zweiter
# Ort fuer dieselbe Frage (E5d-1, #1399).
HILFSDATEI_MUSTER = ("_runtime/", "Bau_System.worktrees/", "Bau_System.fremd")
# Ticket-Ordner neuer Form `<Ort>/ks-bau/<nr>` bzw. `<Ort>/kalter-stern/<nr>`: nur als absoluter
# Pfad mit Nummer, nicht jedes Vorkommen der Projekt-Namen.
TICKET_ORDNER_NEU = re.compile(r"(?:[A-Za-z]:|(?<![\w.\-/:]))/(?:[^\s\"'`/]+/)*?(?:ks-bau|kalter-stern)/[0-9]+(?![\w\-])")
# Quelle gegencheck.LAUF_ROLLE_JE_PRUEF_ART; keine Treue-Ernte vorhanden.
STICHPROBE_ROLLEN = {"audit": "pruefer-audit", "plan": "pruefer-plan", "kontra": "kontra"}
# Wert 20 000 Zeichen · Quelle BAUCH: gleiche Groessenordnung wie RAW_OUTPUT_MAX
# der Ernte, KEINE gemessene Server-Grenze (Messzugang fehlt). Konsequenz:
# laengere Belege werden mit sichtbarem Marker UND stderr-Hinweis gekuerzt.
GO_KOMMENTAR_MAX = 20_000
URTEIL_WERTE = {"bestaetigt": 1, "verworfen": 0}
PLAETZE = (0, 1)
"""Zwei Pruefer je Gegencheck (Platz 0 und 1, Merkmal `pruef_platz`)."""

STIMMT_NAME = "urteil_stimmt_mit_zweitpruefer"
AUDIT_GO_NAME = "audit_go_runde1"
AUDIT_ZUORDNUNG_MARKE = "zuordnung=zeitlich"
AUDIT_RUNDEN_NAME = "audit_runden"
LANDEN_TESTS_NAME = "landen_tests_gruen"
FEHLER_UEBERSEHEN_NAME = "fehler_uebersehen"
MERGE_TESTS_NAME = "merge_tests_gruen"
TICKET_ZWEIG_PRAEFIX = "ticket/"
"""Kopf-Zweig der Ticket-Sitzung `ticket/<nr>-<kurz>` (dieselbe Zeichenkette wie
`ticket_sitzung.ZWEIG_PRAEFIX`; hier eigen, weil dieses Modul `ticket_sitzung` nicht
importiert)."""
PR_ZWEIG_LIMIT = 100
"""Wert 100 gemergte PRs je Kopf-Zweig (`pr_landung`). Quelle: BAUCH, ein Ticket-Zweig hat
erfahrungsgemaess wenige PRs. Konsequenz: erreicht die Liste 100, ist der Vorgaenger-PR
ungewiss -> Grund "Liste voll", laut, nichts wird geschrieben."""
MERGE_WORKFLOW = "ks-tests-pc.yml"
MERGE_JOB = "ks-tests"
MERGE_ZWEIG_PRAEFIX = "mergify/merge-queue/"
NACHLESE_TAGE = 7
"""Wert 7 Tage Zeitfenster fuer `gh run list --created ">=<Datum>"` (Tagesgenauigkeit, also 7 bis 8
Tage) · Quelle: Messung 2026-11-11: 7 Tage = 596 Laeufe (254 davon Merge-Laeufe, ≈ 85 Laeufe je Tag)
in 15 s; 14 Tage lieferten bereits 1000 Laeufe (volle Liste, 41 s) und passen damit nicht mehr in
`NACHLESE_LISTE_MAX` · ⚠ BAUCH: freie Router-Wahl, allein begruendet durch die 1000er-Listengrenze
von `gh run list`; der Plan verlangt hier keine Frist (die 14 Tage in `W-DAUERBEWERTUNG.md:228` sind
das Auswerte-Fenster des W3-Berichts, keine Nachlese-Frist) · Konsequenz: Merge-Laeufe aelter als 7 Tage werden nie nachgelesen; ein `landen`-
Ausfall laenger als eine Woche laesst Luecken (Kennung fest, kein Doppel)."""
NACHLESE_LISTE_MAX = 1000
"""Wert 1000 Laeufe je `gh run list` · Quelle: GitHub liefert bei Suche mit `created`-Filter
hoechstens 1000 Treffer (Messung 2026-11-11: 14 Tage → genau 1000 Laeufe); 7 Tage = 596 Laeufe, also
~1,7-fache Reserve · Konsequenz: liefert `gh` genau diese Zahl, ist die Liste evtl. abgeschnitten
(die aeltesten Laeufe des Zeitfensters fehlen) → Warnung `Liste voll` (keine Fehler-Zeile, Exit
unberuehrt). Es gibt keine Obergrenze fuer `gh run view`: gelesen wird nur, was noch keinen Wert
hat (~2,2 s je Aufruf, Messung eines Pruefers 2026-11-11), ein Dauerlauf-Aufwand entsteht nur fuer
neue Laeufe; `gh run list` selbst kostet 15 s."""
MEHRERE_BAUER = "mehrere Bauer"
"""Kommentar der Audit-Werte, wenn die Welle mehr als ein Bau-Modell hatte.
`audit_go_runde1` bleibt trotzdem nur bei eindeutiger Lauf-Zuordnung messbar."""
AUSWERTBARE_URTEILE = ("GO", "NO-GO")
"""Entscheidungsurteile fuer Einigkeit und Landungs-NO-GO-Abgleich.
BEFUND ist nur fuer die Formatquote von Kontra/Treue verwertbar."""
ANBIETER_AUSFAELLE = ("Spuren-Backend-Fehler", "Anbieter-Fehler")
"""Die zwei Kurzarten, die `pruefvorgang_zaehler._unbestimmbar` bei einem
Anbieter-Ausfall nach `zusatzwert_gruende` schreibt (Zeilen 573/575). Nur sie
machen den Lauf unvollstaendig. Alle anderen Kurzarten (`Kernwert nicht
bestimmbar`, `ohne pruef_art`, `keine welle_id uebergeben` …) belegen einen
erfolgreich gelesenen, nur unvollstaendig beschrifteten Bestand — das ist ein
uebersprungener Wert, kein Ausfall (Audit E2-R2)."""

NO_GO = "NO-GO"
"""Urteil, dessen Router-Bewertung die Luecken-Zeile zaehlt (E3, Plan B7 Punkt 1):
die Pflicht aus E1 betrifft genau die NO-GO-Pruefer-Laeufe."""

LUECKEN_NAME = "NO-GO-Läufe ohne Router-Urteil"
"""Wortlaut der Luecken-Zeile im Welle-Abschluss (Plan B5 E3, B7 Punkt 1:
„Pflicht, ohne Tor“ — die Zeile zaehlt laut und haelt nichts an)."""

FUND_ABFRAGE_ROW_LIMIT = spuren_backend.METRICS_ROW_LIMIT
"""Wert 1000 Zeilen je `scores-boolean`-Abfrage — Quelle: die benannte,
gemessene Langfuse-Grenze `spuren_backend.METRICS_ROW_LIMIT` (`config.row_limit`
ueber 1000 antwortet HTTP 400 `too_big`, Live-Messung 2026-10-22) ·
Konsequenz: liefert die Fund-Abfrage >= 1000 Zeilen, ist sie evtl.
abgeschnitten → laute Meldung, die Luecken-Zeile sagt `nicht bestimmbar`
statt einer zu kleinen Zahl. Eigener Name, weil diese Abfrage ueber
`observationId` hochvielstaetig ist und `row_limit` deshalb Pflichtfeld ist."""


@dataclass
class WellenBewertung:
    """Ergebnis von `werte_fuer_welle` — Ausgabezeilen plus Zaehler.

    Befundmaterial, keine Betriebsanweisung. `fehler` sammelt laute
    Schreibfehler und seit E3-R4 auch den Grund einer gescheiterten
    Fund-Abfrage (die uebrigen Werte laufen weiter, Plan B6). `ausfaelle`
    sammelt einen echten Anbieter-Ausfall der zweiten Abfrage, also nur eine
    Kurzart aus `ANBIETER_AUSFAELLE`: der Lauf ist dann unvollstaendig und
    endet mit Exit 1 (Audit E2-R1/E2-R2). Eine Metadaten-Luecke bleibt ein
    uebersprungener Wert mit Zaehlzeile (Exit 0)."""

    welle_id: str
    zeilen: list = field(default_factory=list)
    fehler: list = field(default_factory=list)
    ausfaelle: list = field(default_factory=list)
    geschrieben: int = 0
    uebersprungen: int = 0
    pruefungen_gesamt: int = 0
    pruefungen_mit_wert: int = 0
    pruefungen_ohne_zwei_urteile: int = 0
    huellen_nicht_auswertbar: int = 0
    nicht_bestimmbar: int = 0
    abgeschnitten: bool = False
    ohne_bau_huelle: bool = False
    ohne_audit_vorgang: bool = False
    ohne_bau_modell: bool = False
    mehrere_bauer: bool = False
    bau_modelle: tuple = ()
    luecken_zeile: str = ""
    """Die Luecken-Zeile „NO-GO-Läufe ohne Router-Urteil: …“ (E3); "" = noch
    nicht gerechnet. Sie steht als letzte Zeile auch in `zeilen` — der
    Abschluss-Anschluss druckt dessen Liste, der Befehl `welle` dieselbe."""

    def textzeilen(self) -> list:
        """Die Ausgabezeilen — fuer den Befehl und den Abschluss-Anschluss (E3)."""
        return list(self.zeilen)


def _metadaten(huelle) -> dict:
    extra = (huelle.get("extra") if isinstance(huelle, dict)
             else getattr(huelle, "extra", None))
    meta = extra.get("metadata") if isinstance(extra, dict) else None
    return meta if isinstance(meta, dict) else {}


def _huellen_id(huelle) -> str:
    return str(huelle.get("id") if isinstance(huelle, dict) else getattr(huelle, "id", None))


def _versuch(meta: dict) -> int:
    """`pruef_versuch` als Zahl; fehlt oder nicht lesbar (z. B. Platzhalter) → 0."""
    try:
        return int(str(meta.get(spuren_backend.MERKMAL_PRUEF_VERSUCH)))
    except ValueError:
        return 0


def _feedback_werte(huelle) -> dict:
    """`pruef_urteil`-Werte der Huelle als {Wert: Anzahl}; {} = kein Urteil."""
    stats = (huelle.get("feedback_stats") if isinstance(huelle, dict)
             else getattr(huelle, "feedback_stats", None))
    if not isinstance(stats, dict):
        return {}
    eintrag = stats.get(spuren_backend.URTEIL_NAME)
    if not isinstance(eintrag, dict):
        return {}
    werte = eintrag.get("values")
    if not isinstance(werte, dict):
        return {}
    ergebnis: dict = {}
    for wert, anzahl in werte.items():
        try:
            zahl = int(anzahl)
        except (TypeError, ValueError):
            zahl = 1
        if zahl > 0:
            ergebnis[str(wert)] = ergebnis.get(str(wert), 0) + zahl
    return ergebnis


def urteil_verwertbar(pruef_art: str, urteil: str | None, run_status: str | None,
                     laufdaten: dict | None = None) -> bool:
    """Format-Urteil, keine inhaltliche Guete. BEFUND kommt vom Formatpruefer.

    Fehlende/abgebrochene Laufdaten sind kein positiver Nachweis.
    """
    if run_status != "ok":
        # BEFUND bezeugt hier den Rohtext-Formatpruefer an der Quelle.
        # Der Bericht bekommt bewusst keinen Rohtext. Nur das benannte
        # Adapter-Ende mit rc 0 darf dessen positiven Nachweis behalten.
        from kontra import TREUE_ADAPTER_ENDE_SUFFIX
        daten = laufdaten or {}
        return (pruef_art == "treue" and urteil == "BEFUND"
                and run_status == "run_error"
                and type(daten.get("returncode")) is int and daten["returncode"] == 0
                and isinstance(daten.get("abbruch_grund"), str)
                and daten["abbruch_grund"].endswith(TREUE_ADAPTER_ENDE_SUFFIX))
    if pruef_art in ("kontra", "treue"):
        return urteil in (*AUSWERTBARE_URTEILE, "BEFUND")
    if pruef_art in ("plan", "audit") or str(pruef_art).startswith("go_"):
        return urteil in ("GO", "NO-GO")
    return False


def _auswertbares_urteil(huelle):
    """Bestehender Urteils-Abgleich: genau ein GO/NO-GO, sonst None.

    Nicht nach Pruefart filtern: auch smoke/beispiel und alte Huellen ohne
    Pruefart muessen in der Landungs-NO-GO-Pruefung sichtbar bleiben.
    Die pruefartabhaengige Formatquote gehoert nur in den Modellbericht.
    Mehrere verschiedene Urteile und reine Ausfall-Etiketten ergeben keinen
    Wert, keine 0."""
    werte = _feedback_werte(huelle)
    if len(werte) != 1:
        return None
    urteil = next(iter(werte))
    return urteil if urteil in AUSWERTBARE_URTEILE else None


def _startzeit(huelle):
    """Startzeit als datetime — dict oder Objekt."""
    if isinstance(huelle, dict):
        return spuren_backend._start(huelle)
    return spuren_backend._start({"id": getattr(huelle, "id", None),
                                  "start_time": getattr(huelle, "start_time", None)})


def _ueberspringe(ergebnis: WellenBewertung, name: str, grund: str) -> None:
    """Einen Wert ohne Schreibe laut als uebersprungen ausweisen."""
    ergebnis.zeilen.append("%s übersprungen (%s)" % (name, grund))
    ergebnis.uebersprungen += 1


def _schreibe(ergebnis: WellenBewertung, huelle, name: str, wert, datentyp: str,
              score_id: str, kommentar: str, beschreibung: str) -> None:
    """Einen Wert schreiben; ein Schreibfehler wird laut vermerkt, die uebrigen
    Werte laufen weiter (B6)."""
    try:
        spuren_backend.score_haengen(
            huelle, name=name, wert=wert, datentyp=datentyp,
            score_id=score_id, kommentar=kommentar)
    except spuren_backend.SpurenBackendFehler as exc:
        # E3-R3: Der Fehlertext kann mehrzeilig sein (Anbieter-Body). Er wird
        # AN DER QUELLE auf eine Zeile gebracht, weil beide Verbraucher ihn
        # ungefiltert ausgeben — der Abschluss-Anschluss
        # (`pruefvorgang_zaehler.drucke_abschluss_baustein`) und `main` dieses
        # Befehls schreiben je Listeneintrag genau eine stderr-Zeile. Der
        # Helfer und die Obergrenze `BEWERTUNG_MELDUNG_MAX` sind derselbe wie
        # im Abschluss-Baustein (`pruefvorgang_zaehler.eine_zeile`).
        ergebnis.fehler.append(pruefvorgang_zaehler.eine_zeile(
            "%s nicht geschrieben (%s)" % (name, exc)))
        ergebnis.zeilen.append(pruefvorgang_zaehler.eine_zeile(
            "%s übersprungen (Schreibfehler: %s)" % (name, exc)))
        ergebnis.uebersprungen += 1
        return
    ergebnis.geschrieben += 1
    zeile = "%s=%s geschrieben: %s" % (name, wert, beschreibung)
    if kommentar:
        zeile += " [%s]" % kommentar
    ergebnis.zeilen.append(zeile)


def _zaehlzeilen(ergebnis: WellenBewertung) -> None:
    """Die Zaehlzeilen der Ausgabe (Plan B5 E2 Punkt 5)."""
    if ergebnis.abgeschnitten:
        ergebnis.zeilen.append(
            "Prüfungen gesamt: nicht bestimmbar (Abfrage abgeschnitten)")
        ergebnis.zeilen.append("Prüfungen mit Wert: 0")
        ergebnis.zeilen.append(
            "Prüfungen ohne zwei auswertbare Urteile: nicht bestimmbar")
        ergebnis.zeilen.append("Wellen ohne Bau-Hülle: nicht bestimmbar")
        ergebnis.zeilen.append("Wellen ohne Audit-Prüfvorgang: "
                               "nicht bestimmbar")
        ergebnis.zeilen.append("Wellen mit genau einem Bau-Modell: "
                               "nicht bestimmbar")
        ergebnis.zeilen.append("Wellen mit mehreren Bauern (mehrere Bauer): "
                               "nicht bestimmbar")
        ergebnis.zeilen.append(
            "Wellen ohne bestimmbares Bau-Modell: nicht bestimmbar")
    else:
        ergebnis.zeilen.append("Prüfungen gesamt: %d"
                               % ergebnis.pruefungen_gesamt)
        ergebnis.zeilen.append("Prüfungen mit Wert: %d"
                               % ergebnis.pruefungen_mit_wert)
        ergebnis.zeilen.append(
            "Prüfungen ohne zwei auswertbare Urteile: %d"
            % ergebnis.pruefungen_ohne_zwei_urteile)
        ergebnis.zeilen.append(
            "Wellen ohne Bau-Hülle: %d" % (1 if ergebnis.ohne_bau_huelle else 0))
        ergebnis.zeilen.append(
            "Wellen ohne Audit-Prüfvorgang: %d"
            % (1 if ergebnis.ohne_audit_vorgang else 0))
        ergebnis.zeilen.append(
            "Wellen mit genau einem Bau-Modell: %d"
            % (1 if len(ergebnis.bau_modelle) == 1 else 0))
        ergebnis.zeilen.append(
            "Wellen mit mehreren Bauern (mehrere Bauer): %d"
            % (1 if ergebnis.mehrere_bauer else 0))
        ergebnis.zeilen.append(
            "Wellen ohne bestimmbares Bau-Modell: %d"
            % (1 if ergebnis.ohne_bau_modell else 0))
    ergebnis.zeilen.append("Hüllen nicht auswertbar (übersprungen): %d"
                           % ergebnis.huellen_nicht_auswertbar)
    ergebnis.zeilen.append("Abfrage abgeschnitten: %s"
                           % ("ja" if ergebnis.abgeschnitten else "nein"))
    ergebnis.zeilen.append("Werte nicht bestimmbar: %d"
                           % ergebnis.nicht_bestimmbar)
    ergebnis.zeilen.append("Geschriebene Werte: %d, übersprungene Werte: %d"
                           % (ergebnis.geschrieben, ergebnis.uebersprungen))


def _fund_belegt(huellen, nur_bestaetigt: bool = False) -> set:
    """Observation-IDs, an denen ein `fund_bestaetigt`-Wert haengt (E3).

    Lese-Weg: eine Boolean-Metrik-Abfrage (`view: scores-boolean`) mit den
    Dimensionen `name` und `observationId`, der Metrik `value` mit
    `aggregation: avg`, gefiltert auf `name = fund_bestaetigt`, Zeitfenster
    vom fruehesten Start der Huellen bis jetzt + `METRICS_NACHLAUF_TAGE` (der
    Wert entsteht nach dem Lauf). Je Huelle mit Wert kommt genau eine Zeile
    zurueck; `orderBy` auf `avg_value` absteigend und `config.row_limit` sind
    Pflicht, weil Langfuse v4 sonst bei hochvielstaetigen Dimensionen
    (`observationId`) mit HTTP 400 antwortet (Router-Messung 2026-10-26:
    diese Form liefert `fund_bestaetigt` samt `observationId`). Der gemessene
    Wert selbst (`avg_value`) wird nicht ausgewertet — fuer die Luecke zaehlt
    nur, DASS ein Router-Urteil da ist (ja wie nein). W8-E1 setzt
    `nur_bestaetigt`: dann zaehlt ausschliesslich avg_value == 1 (stimmte).

    Grenzen (Wert · Grund · Konsequenz): `FUND_ABFRAGE_ROW_LIMIT` = 1000
    Zeilen je Abfrage (geerbte Langfuse-Grenze, `spuren_backend.py:69-73`);
    wird sie erreicht, ist die Antwort evtl. abgeschnitten → lauter Fehler,
    die Zeile sagt dann `nicht bestimmbar` statt einer zu kleinen Zahl. Eine
    leere `data`-Liste ist dagegen eine gueltige Antwort (keine Huelle hat
    einen Wert) und ergibt die volle Zahl der NO-GO-Huellen. Ist der Modus
    entfernt, meldet bereits `laeufe_der_welle`/`modus()` laut."""
    if not huellen:
        return set()
    von = min(_startzeit(h) for h in huellen)
    bis = (datetime.now(timezone.utc)
           + timedelta(days=spuren_backend.METRICS_NACHLAUF_TAGE))
    abfrage = {
        "view": "scores-boolean",
        "dimensions": [{"field": f} for f in ("name", "observationId")],
        "metrics": [{"measure": "value", "aggregation": "avg"}],
        "filters": [{"column": "name", "operator": "=", "type": "string",
                     "value": FUND_NAME}],
        "fromTimestamp": von.isoformat(), "toTimestamp": bis.isoformat(),
        # Pflicht bei hochvielstaetigen Dimensionen (sonst HTTP 400): auf der
        # gemessenen Metrik absteigend ordnen (Feldname `avg_value`).
        "orderBy": [{"field": "avg_value", "direction": "desc"}],
        "config": {"row_limit": FUND_ABFRAGE_ROW_LIMIT},
    }
    antwort = spuren_backend._anfrage(
        "GET", "/api/public/v2/metrics", {"query": json.dumps(abfrage)})
    zeilen = antwort.get("data") if isinstance(antwort, dict) else None
    if not isinstance(zeilen, list):
        raise spuren_backend.SpurenBackendFehler(
            "Langfuse v2/metrics (scores-boolean): Antwort ohne `data`-Liste")
    if len(zeilen) >= FUND_ABFRAGE_ROW_LIMIT:
        raise spuren_backend.SpurenBackendFehler(
            "Langfuse v2/metrics: row_limit %d erreicht — Fund-Werte evtl. "
            "abgeschnitten" % FUND_ABFRAGE_ROW_LIMIT)
    return {str(z.get("observationId")) for z in zeilen
            if str(z.get("name")) == FUND_NAME
            and (not nur_bestaetigt or z.get("avg_value") == 1)}


def _setze_luecken_zeile(ergebnis: WellenBewertung, grund: str | None,
                         anzahl: int = 0) -> None:
    """Die Luecken-Zeile bauen, merken und an `zeilen` haengen (E3)."""
    if grund:
        zeile = "%s: nicht bestimmbar (%s)" % (LUECKEN_NAME, grund)
    else:
        zeile = "%s: %d" % (LUECKEN_NAME, anzahl)
    ergebnis.luecken_zeile = zeile
    ergebnis.zeilen.append(zeile)


def _luecken_zeile(ergebnis: WellenBewertung, huellen,
                   vorab_grund: str | None = None,
                   bewertete_huellen=frozenset()) -> None:
    """„NO-GO-Läufe ohne Router-Urteil: n“ — laut gezaehlt, kein Tor (E3).

    Gezaehlt werden die Pruefer-Huellen der Welle mit auswertbarem Urteil
    `NO-GO`, denen kein `fund_bestaetigt`-Wert anhaengt (Plan B7 Punkt 1:
    Nachtragen ist Pflicht, die Zeile haelt nichts an). `bewertete_huellen` sind
    die Huellen-IDs, deren Wert der laufende Aufrufer selbst erfolgreich
    geschrieben hat: sie gelten als belegt, ohne sie von Langfuse
    zuruecklesen zu muessen. Bleibt keine NO-GO-Huelle offen,
    ist die 0 gesichert und die zweite Abfrage entfaellt. Ist die
    Abfrage nicht moeglich (Ausfall) oder war schon die
    Huellen-Abfrage abgeschnitten (`vorab_grund`), steht `nicht bestimmbar`
    mit Grund — nie eine 0, die niemand belegen kann. Scheitert die
    Fund-Abfrage selbst, steht der Grund zusaetzlich einzeilig in
    `ergebnis.fehler` (E3-R4): der Befehl `welle` endet dann mit Exit 1,
    der Abschluss-Anschluss bleibt fail-open und meldet ihn als eine
    stderr-Zeile."""
    if vorab_grund:
        _setze_luecken_zeile(ergebnis, vorab_grund)
        return
    ohne_urteil = [h for h in huellen if _auswertbares_urteil(h) == NO_GO
                   and _huellen_id(h) not in bewertete_huellen]
    if not ohne_urteil:
        _setze_luecken_zeile(ergebnis, None)
        return
    try:
        belegt = _fund_belegt(huellen)
    # Jeder Fehler der zweiten Abfrage ergibt `nicht bestimmbar`, keine 0.
    except Exception as exc:                # noqa: BLE001 — Melder, keine 0
        # E3-R4: den Grund an der Quelle auf EINE Zeile bringen (derselbe
        # Helfer wie die uebrigen Eintraege) und auch in `fehler` fuehren.
        # Die Ausgabezeile bleibt woertlich; der Befehl laeuft mit Exit 1,
        # der Abschluss-Anschluss meldet eine Zeile und macht weiter.
        # E3-R5: erst bereinigen, dann fehlt ein Grund? Der Text kann nach der
        # Steuerzeichen-Bereinigung leer sein (z. B. nur "\x00"). Ein leerer
        # Grund ist NIE ein Erfolg: er faellt auf den Ausnahmetyp zurueck, der
        # damit als Grund in der Zeile `nicht bestimmbar (…)` steht.
        grund = (pruefvorgang_zaehler.eine_zeile(str(exc))
                 or pruefvorgang_zaehler.eine_zeile(type(exc).__name__))
        ergebnis.fehler.append("%s: nicht bestimmbar (%s)"
                               % (LUECKEN_NAME, grund))
        _setze_luecken_zeile(ergebnis, grund)
        return
    offen = sum(1 for h in ohne_urteil if _huellen_id(h) not in belegt)
    _setze_luecken_zeile(ergebnis, None, offen)


def huelle_waehlen(huellen: list, pruefung_id: str, platz: int):
    """Huelle des Pruefer-Laufs (Pruefung + Platz) mit dem hoechsten `pruef_versuch`.

    Ob sie ein `pruef_urteil` traegt, wird nicht geprueft (Plan B1). Keine Huelle
    oder kein passender Platz = lauter Fehler."""
    eigene = [h for h in huellen
              if str(_metadaten(h).get(spuren_backend.MERKMAL_PRUEFUNG)) == pruefung_id]
    if not eigene:
        raise spuren_backend.SpurenBackendFehler(
            "keine Huelle zur Pruefung %s gefunden" % pruefung_id)
    passend = [h for h in eigene
               if str(_metadaten(h).get(spuren_backend.MERKMAL_PRUEF_PLATZ)) == str(platz)]
    if not passend:
        vorhanden = sorted({str(_metadaten(h).get(spuren_backend.MERKMAL_PRUEF_PLATZ))
                            for h in eigene})
        raise spuren_backend.SpurenBackendFehler(
            "Pruefung %s hat keine Huelle auf Platz %d (vorhandene Plaetze: %s)"
            % (pruefung_id, platz, ", ".join(vorhanden)))
    return max(passend, key=lambda h: _versuch(_metadaten(h)))


def fund(pruefung_id: str, platz: int, urteil: str, grund: str = "") -> str:
    """Router-Urteil schreiben; liefert die Erfolgszeile."""
    return fund_schreiben(pruefung_id, platz, urteil, grund)[1]


def fund_schreiben(pruefung_id: str, platz: int, urteil: str,
                   grund: str = "") -> tuple[str, str]:
    """Router-Urteil schreiben; liefert (ID der bewerteten Huelle, Erfolgszeile)."""
    wert = URTEIL_WERTE[urteil]
    huellen = spuren_backend.huellen_zu_pruefung(
        pruefung_id, spuren_backend.LANGFUSE_MAX_LAUFE)
    huelle = huelle_waehlen(huellen, pruefung_id, platz)
    spuren_backend.score_haengen(
        huelle, name=FUND_NAME, wert=wert, datentyp="BOOLEAN",
        score_id="%s-%d-%s" % (pruefung_id, platz, FUND_NAME),
        kommentar=grund or "")
    meta = _metadaten(huelle)
    huelle_id = _huellen_id(huelle)
    return huelle_id, (
        "%s=%d geschrieben: Pruefung %s, Platz %d, Modell %s, Versuch %s, Huelle %s"
        % (FUND_NAME, wert, pruefung_id, platz, meta.get("model") or "unbekannt",
           meta.get(spuren_backend.MERKMAL_PRUEF_VERSUCH, "unbekannt"), huelle_id))


def _fund_arten(zeilen, wurzel):
    """Nur die unmittelbare Folgezeile der inventarisierten Kennung ist Beleg.

    Auch Listenzeichen und Markdown-Hervorhebung wie bei extract_einwaende /
    extract_hinweise zulassen; ohne passende Zeile niemals aus Quelle raten.
    """
    arten = defaultdict(set)
    gelesen = set()
    for z in zeilen:
        if z["fund_id"].startswith("cr-"):
            # /code-review liefert Schweregrade, keine Einwand-/Hinweis-Art.
            # Die Kennung belegt die eigene Art auch ohne lokalen Rohbericht.
            continue
        q = z["quell_daten"]
        for pfad in q["bericht"].split("; "):
            if pfad in gelesen:
                continue
            gelesen.add(pfad)
            try:
                text = (Path(wurzel) / pfad).read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeError):
                continue
            for fid, folge in zip(text, text[1:]):
                fid = fid.strip().removeprefix("## ")
                # Quelle und IDs kommen nur aus dem Inventar, nicht aus Fremdtext.
                if fid not in q["fund_ids"]:
                    continue
                treffer = re.match(
                    r"^\s*(?:\d+[.)]\s+|[-*+]\s+)?[*_`]*(EINWAND|HINWEIS)\b",
                    folge, re.IGNORECASE)
                if treffer:
                    arten[fid].add("einwand" if treffer[1].upper() == "EINWAND" else "hinweis")
    return {z["fund_id"]: "fund" if z["fund_id"].startswith("cr-") else (
            next(iter(arten[z["fund_id"]]))
            if len(arten[z["fund_id"]]) == 1 else "unbekannt") for z in zeilen}


def _fund_huelle(huellen, lauf, fid):
    eigene = [h for h in huellen if str(_metadaten(h).get("pruefung_id")) == lauf]
    gc = re.fullmatch(r"gc-" + re.escape(lauf) + r"-r\d+-s(\d+)-v(\d+)-\d+", fid)
    if gc:
        passend = [h for h in eigene
                   if str(_metadaten(h).get("pruef_platz")) == gc[1]
                   and str(_metadaten(h).get("pruef_versuch")) == gc[2]]
    elif re.fullmatch(r"cr-" + re.escape(lauf) + r"-[0-9a-f]{7}-\d+", fid):
        # /code-review hat keine eigene auffindbare Adapter-Huelle. Kleinster
        # Platz/Versuch ist nur technischer Anker; Quelle bleibt code-review,
        # niemals das Modell dieser fremden Huelle (auch im Bericht).
        paare = [(int(_metadaten(h)["pruef_platz"]),
                  int(_metadaten(h)["pruef_versuch"]), h) for h in eigene]
        kleinster = min((p, v) for p, v, h in paare) if paare else None
        passend = [h for p, v, h in paare if (p, v) == kleinster]
    else:
        raise ValueError("unlesbare Fund-Kennung: " + fid)
    if len(passend) != 1:
        raise ValueError("Fund-Zielhuelle nicht eindeutig: " + fid)
    return passend[0]


def schreibe_fund_einordnungen(zeilen, ticket, wurzel, *, uhr=time.perf_counter):
    """Nach echter Landung: ein idempotenter Wert je gepruefter Fund-Zeile.

    Ein Huellen-Leseaufruf je Pruefung (auch Ausfaelle werden nicht wiederholt).
    Bestehende Mengen-/Seitengrenzen des Backends: vollstaendig=True, bei
    Abschneiden laut kein Wert. Keine eigene Stoppuhr, kein neues Limit.
    """
    start = uhr()
    geschrieben = 0
    huellen, fehler, quellen = {}, {}, defaultdict(list)
    for z in zeilen:
        quellen[(z["inventar"]["lauf"], z["quelle"])].append(z)
    arten = {}
    for (lauf, quelle), gruppe in quellen.items():
        a = _fund_arten(gruppe, wurzel)
        arten.update(a)
        if "unbekannt" in a.values():
            print("[landen] fund_einordnung quelle=%s lauf=%s: art=unbekannt "
                  "(Rohbeleg fehlt oder Folgezeile passt nicht)" % (quelle, lauf), file=sys.stderr)
    for z in zeilen:
        lauf, fid = z["inventar"]["lauf"], z["fund_id"]
        try:
            if lauf not in huellen and lauf not in fehler:
                try:
                    huellen[lauf] = spuren_backend.huellen_zu_pruefung(
                        lauf, spuren_backend.LANGFUSE_MAX_LAUFE, vollstaendig=True)
                except Exception as exc:  # Systemgrenze: Rest der Funde weiter
                    fehler[lauf] = " ".join(str(exc).split()) or type(exc).__name__
            if lauf in fehler:
                raise spuren_backend.SpurenBackendFehler(fehler[lauf])
            huelle = _fund_huelle(huellen[lauf], lauf, fid)
            spuren_backend.score_haengen(
                huelle, name=FUND_EINORDNUNG_NAME, wert=z["einordnung"],
                datentyp="CATEGORICAL", score_id=lauf + "-" + fid,
                kommentar="quelle=%s; art=%s; ticket=%s; lauf=%s" % (
                    z["quelle"], arten[fid], ticket, lauf))
        except Exception as exc:  # fail-soft nur an dieser Landungs-Systemgrenze
            print("[landen] fund_einordnung %s nicht geschrieben: %s" % (
                fid, " ".join(str(exc).split()) or type(exc).__name__), file=sys.stderr)
            continue
        geschrieben += 1
    print("fund_einordnung: geschrieben=%d; nicht geschrieben=%d; Dauer=%.3f s" % (
        geschrieben, len(zeilen) - geschrieben, uhr() - start))
    return geschrieben


def go_scores_lesen(name: str) -> list:
    """Vollstaendiger v3-Score-Leser mit Belegen und Ziel-ID, ohne Zeitfenster.

    v3/scores: Langfuse Python SDK ScoresClient.get_many / abgerufene Doku.
    Wert 100 je Seite · Quelle API-Maximum · Konsequenz: Cursor bis zum Ende,
    keine Gesamtgrenze; wiederholter Cursor bricht laut ab statt Endlosschleife.
    """
    out, gesehen = [], set()
    params = {"name": name, "fields": "subject,details", "limit": 100}
    while True:
        antwort = spuren_backend._anfrage("GET", "/api/public/v3/scores", params)
        if not isinstance(antwort, dict) or not isinstance(antwort.get("data"), list):
            raise spuren_backend.SpurenBackendFehler("v3/scores: Antwort ohne data-Liste")
        out.extend(antwort["data"])
        meta = antwort.get("meta")
        if not isinstance(meta, dict):
            raise spuren_backend.SpurenBackendFehler("v3/scores: Antwort ohne meta")
        cursor = meta.get("cursor")
        if not cursor:
            return out
        if cursor in gesehen:
            raise spuren_backend.SpurenBackendFehler("v3/scores: wiederholter Cursor")
        gesehen.add(cursor)
        params = dict(params, cursor=cursor)


def _go_kennung(meta: dict, name: str = GO_NACHPRUEFUNG) -> str:
    return "%s-%d-%s" % (meta["pruefung_id"], int(meta["pruef_platz"]), name)


def _stichprobe_git(args: list, *, input=None, ort=None):
    """Injizierbare Git-Grenze; kein Zeitlimit fuer einen aktiven Fetch.

    Vorgabe ist der Auftrags-Ort; `ort` waehlt das zweite Repo (`_werkzeug_git`)."""
    if ort is None:
        import worker_tafel
        ort = worker_tafel.auftrag_ort_statt(Path(__file__).resolve().parents[1])
    try:
        return subprocess.run(["git", *args], cwd=ort,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", input=input,
                              stdin=subprocess.DEVNULL if input is None else None,
                              env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"})
    except OSError as exc:
        raise spuren_backend.SpurenBackendFehler("Landungs-Pruefung: Git nicht ausfuehrbar: %s" % exc) from exc


def _zweites_repo():
    """Repo dieses Skripts, wenn es ein anderes ist als der Auftrags-Ort (Tickets landen in beiden);
    None bei nur einem Repo."""
    import worker_tafel
    skript = Path(__file__).resolve().parents[1]
    auftrag = worker_tafel.auftrag_ort_statt(skript)
    if os.path.normcase(os.path.realpath(auftrag)) == os.path.normcase(os.path.realpath(skript)):
        return None
    return skript


def _werkzeug_git():
    """Git-Grenze im zweiten Repo (`_zweites_repo`); None bei nur einem Repo."""
    skript = _zweites_repo()
    if skript is None:
        return None
    return lambda args, *, input=None: _stichprobe_git(args, input=input, ort=skript)


class RepoWahl:
    """Aufruf mit einem Commit: Repo, aus dem der Stand eines gezogenen Falls zu exportieren ist (Auftrags-Ort,
    sonst das zweite Repo). None bei nur einem Repo und wenn der Commit in keinem liegt (der Export nimmt dann
    den Arbeitsordner und scheitert dort laut). Nur "missing" fuehrt zum naechsten Repo; jeder andere git-Fehler
    wirft mit Ort und git-Meldung.

    Eine Instanz je Lauf: die beiden Repos werden einmal bestimmt. Ein Aussetzer dabei wirft und wird nicht
    gemerkt - er trifft nur den fragenden Fall, der naechste fragt neu."""

    def __init__(self):
        self._orte = None
        self._sperre = threading.Lock()     # Faelle laufen parallel

    def __call__(self, commit):
        with self._sperre:
            if self._orte is None:
                skript = _zweites_repo()
                if skript is None:
                    self._orte = ()
                else:
                    import worker_tafel
                    self._orte = (worker_tafel.auftrag_ort_statt(skript), skript)
        frage = "%s^{commit}" % commit
        for ort in self._orte:
            # Wie in `_landungs_pruefer`: Exit 0 mit "missing" ist "liegt nicht hier", alles andere ein Fehler.
            p = _stichprobe_git(["cat-file", "--batch-check=%(objectname) %(objecttype)"],
                                input=frage + "\n", ort=ort)
            objekt = p.stdout.strip()
            if p.returncode == 0 and objekt == frage + " missing":
                continue
            if p.returncode != 0 or not re.fullmatch(r"[0-9a-f]+ commit", objekt):
                raise spuren_backend.SpurenBackendFehler(
                    "Repo-Wahl: git cat-file in %s fehlgeschlagen (Exit %s): %s"
                    % (ort, p.returncode, p.stderr.strip() or objekt))
            return ort
        return None


def _landungs_pruefer(git):
    """Ticket-Merge nach Commit-Datum plus gleiche Aenderung im gelandeten Zweig.

    Quelle: Hans/Router-Wahl 2026-11-14 plus Audit-Nachtrag Runde 1.
    Patch-ID (--verbatim) uebersteht fremde Aenderungen am Gesamtbaum beim
    Rebase. Nachweis der Aenderung, nicht Identitaet des ganzen Repo-Stands.
    Leere/abgeaenderte Patches und Laeufe ausserhalb des Ticket-Wegs fallen heraus.
    """
    def lesen(args, *, input=None):
        ergebnis = git(args) if input is None else git(args, input=input)
        if ergebnis.returncode or (args[0] == "cat-file" and ergebnis.stderr.strip()):
            raise spuren_backend.SpurenBackendFehler(
                "Landungs-Pruefung: git %s gescheitert: %s" % (" ".join(args), ergebnis.stderr.strip()))
        return ergebnis.stdout

    lesen(["fetch", "origin", "main"])
    commits, tickets, patches = {}, {}, {}

    def patch_ids(args):
        diff = lesen(args)
        zeilen = lesen(["patch-id", "--verbatim"], input=diff).splitlines()
        if any(not re.fullmatch(r"[0-9a-f]{40} [0-9a-f]{40,64}", z) for z in zeilen):
            raise spuren_backend.SpurenBackendFehler("Landungs-Pruefung: ungueltige Patch-ID")
        return {z.split()[0] for z in zeilen}

    # Feste Diff-Optionen statt nutzerabhaengiger Diff-Treiber/Formatierung.
    # Kein Limit: alle eingebrachten Nicht-Merge-Commits werden verglichen.
    # Kontext 3 = Git-Standard; veraenderter Hunk-Kontext kann trotz uebernommener
    # Aenderung ausschliessen. --verbatim erhaelt auch Whitespace-Aenderungen.
    diff_optionen = ["--no-ext-diff", "--no-textconv", "--binary", "--full-index",
                     "--no-renames", "--diff-algorithm=myers", "--unified=3", "--no-color"]

    def grund(sha):
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-fA-F]+", sha):
            return "Commit nicht aufloesbar"
        if sha in commits:
            return commits[sha]
        # Batch-Protokoll unterscheidet fehlendes Objekt (Exit 0, "missing")
        # von Git-/Repository-Fehlern. Kein Deuten lokalisierter Fehlermeldungen.
        objekt = lesen(["cat-file", "--batch-check=%(objectname) %(objecttype)"],
                       input=sha + "^{commit}\n").strip()
        if objekt == sha + "^{commit} missing":
            commits[sha] = "Commit nicht aufloesbar"
            return commits[sha]
        if not re.fullmatch(r"[0-9a-f]+ commit", objekt):
            raise spuren_backend.SpurenBackendFehler("Landungs-Pruefung: ungueltige Objekt-Daten fuer " + sha)
        daten = lesen(["show", "-s", "--format=%ct%n%s", sha, "--"]).strip().split("\n", 1)
        if len(daten) != 2 or not daten[0].isdigit():
            raise spuren_backend.SpurenBackendFehler("Landungs-Pruefung: ungueltige Commit-Daten fuer " + sha)
        ticket = re.match(r"Ticket #(\d+):", daten[1])
        if ticket is None:
            commits[sha] = "Ticket nicht bestimmbar"
            return commits[sha]
        nr = ticket.group(1)
        if nr not in tickets:
            merges = lesen(["log", "origin/main", "--merges", "--format=%H %ct %s",
                             "--fixed-strings", "--grep=/ticket/%s-" % nr, "--"]).splitlines()
            if any(not re.fullmatch(r"[0-9a-f]+ [0-9]+ .+", z) for z in merges):
                raise spuren_backend.SpurenBackendFehler("Landungs-Pruefung: ungueltiges Merge-Datum fuer Ticket " + nr)
            # --grep ist nur Vorauswahl. Nur der kanonische PR-Merge-Kopf
            # bezeichnet den Quellzweig; Erwaehnungen im Nachrichtentext nicht.
            muster = r"Merge pull request #\d+ from [^\s/]+/ticket/" + nr + r"-[^\s/]+"
            tickets[nr] = [(z.split()[0], int(z.split()[1])) for z in merges
                           if re.fullmatch(muster, z.split(" ", 2)[2])]
        commits[sha] = "nicht gelandet"
        original = None
        for merge, zeit in tickets[nr]:
            if zeit < int(daten[0]):
                continue
            if original is None:
                original = patch_ids(["show", "--format=commit %H", "--no-merges",
                                      *diff_optionen, sha, "--"])
            if merge not in patches:
                patches[merge] = patch_ids(["log", merge + "^2", "^" + merge + "^1",
                                           "--no-merges", "--format=commit %H", "-p",
                                           *diff_optionen, "--"])
            if original and original <= patches[merge]:
                commits[sha] = None
                break
        return commits[sha]

    return grund


def stichprobe_pool(eintraege: list, *, git=None, gruende=None) -> tuple:
    """Messung des Filters, VOR Ausschluss bereits nachgepruefter Faelle."""
    sauber = [e for e in eintraege if e["expected"].get("verdict") == "GO"
              and e["metadata"].get("stand") == "sauber"]
    landung = _landungs_pruefer(_stichprobe_git if git is None else git)
    zweites_git = _werkzeug_git() if git is None else None
    zweite_landung = None
    gruende = {} if gruende is None else gruende
    gruende.update({g: 0 for g in ("nicht gelandet", "Ticket nicht bestimmbar",
                                 "Commit nicht aufloesbar", "fehlender Papier-Text", "Hilfsdatei-Verweis")})
    pool = []
    for e in sauber:
        grund = landung(e["metadata"].get("commit"))
        # Nicht aufloesbar gilt erst, wenn der Commit in beiden Repos fehlt.
        if grund == "Commit nicht aufloesbar" and zweites_git is not None:
            zweite_landung = zweite_landung or _landungs_pruefer(zweites_git)
            grund = zweite_landung(e["metadata"].get("commit"))
        if grund is not None:
            gruende[grund] += 1
            continue
        # Ernte-Vertrag: text=None bei nicht uebernommenem Papier. Ausschluss
        # separat melden, nicht still durch leeren Text ersetzen.
        if any(p["text"] is None for p in e["input"]["papier"]):
            gruende["fehlender Papier-Text"] += 1
            continue
        texte = [p["text"].replace("\\", "/") for p in e["input"]["papier"]]
        if not any(m in t for t in texte for m in HILFSDATEI_MUSTER) \
                and not any(TICKET_ORDNER_NEU.search(t) for t in texte):
            pool.append(e)
        else:
            gruende["Hilfsdatei-Verweis"] += 1
    return pool, len(sauber) - len(pool), len(sauber)


def stichprobe_ziehen(eintraege: list, scores: list, rng=None, *, score_huellen=None, git=None) -> tuple:
    """Je Fall die kleinste historische plus heute zugeteilte Fallzahl bedienen.

    Erschoepfte Zellen werden ausgelassen; ihr Rest geht an die naechste Zelle.
    Kennung je Pruefung/Platz ist die Identitaet wie beim Score-Upsert (nicht Versuch).
    """
    import numpy as np
    rng = np.random.default_rng() if rng is None else rng
    gruende = {}
    pool, ausgeschlossen, gesamt = stichprobe_pool(eintraege, git=git, gruende=gruende)
    bekannt = {s["id"] for s in scores}
    zaehler = defaultdict(int)
    gezaehlt = set()
    if score_huellen is None:
        score_huellen = {}
        for s in scores:
            pid = s["id"].rsplit("-", 2)[0]
            if pid not in score_huellen:
                score_huellen[pid] = spuren_backend.huellen_zu_pruefung(
                    pid, spuren_backend.LANGFUSE_MAX_LAUFE, vollstaendig=True)
    for s in scores:
        k = s["id"]
        pid = k.rsplit("-", 2)[0]
        h = _go_score_huelle(score_huellen[pid], s)
        m = _metadaten(h)
        if _go_kennung(m) != k:
            raise spuren_backend.SpurenBackendFehler("GO-Score passt nicht zur Zielhuelle: " + k)
        if k not in gezaehlt:
            zaehler[(m["model"], STICHPROBE_ROLLEN[m["pruef_art"]])] += 1
            gezaehlt.add(k)
    zellen = defaultdict(list)
    # Die Ernte kann mehrere Versuche je Pruefung/Platz tragen. Nur der hoechste
    # saubere GO-Versuch ist ein Fall, sonst verdoppelte feste Score-Kennungen.
    neueste = {}
    for e in pool:
        k = _go_kennung(e["metadata"])
        if k in bekannt:
            continue
        if k not in neueste or int(e["metadata"]["pruef_versuch"]) > int(neueste[k]["metadata"]["pruef_versuch"]):
            neueste[k] = e
    for e in neueste.values():
        m = e["metadata"]
        zellen[(m["model"], STICHPROBE_ROLLEN[m["pruef_art"]])].append(e)
    reihenfolge = sorted(zellen, key=lambda z: (zaehler[z], z))
    mengen = defaultdict(int)
    rest = STICHPROBE_ANZAHL
    while rest:
        aktive = [z for z in reihenfolge if mengen[z] < len(zellen[z])]
        if not aktive:
            break
        z = min(aktive, key=lambda z: (zaehler[z] + mengen[z], z))
        mengen[z] += 1
        rest -= 1
    gezogen = []
    for z in reihenfolge:
        gezogen.extend(zellen[z][int(i)] for i in rng.choice(len(zellen[z]), size=mengen[z], replace=False))
    zeilen = ["ausgeschlossen: %d von %d, Grund Landungs-Filter, Hilfsdatei-Verweis (%s) oder fehlender Papier-Text" %
              (ausgeschlossen, gesamt, ", ".join(HILFSDATEI_MUSTER + ("Ticket-Ordner neuer Form",))),
              "davon fehlender Papier-Text: %d" % gruende["fehlender Papier-Text"],
              *["davon %s: %d" % (g, gruende[g]) for g in
                ("nicht gelandet", "Ticket nicht bestimmbar", "Commit nicht aufloesbar", "Hilfsdatei-Verweis")],
              "gezogen: %d von %d; Zellen: %d; schon nachgeprueft: %d" %
              (len(gezogen), STICHPROBE_ANZAHL, sum(n > 0 for n in mengen.values()), len(gezaehlt))]
    # Wert 15 · Quelle Abnahme W8b-E1 (BAUCH) · Konsequenz nur lauter Hinweis.
    if sum(n > 0 for n in mengen.values()) < 15:
        zeilen.append("Hinweis: weniger als 15 Zellen erreichbar; Park-Karte W8b-P1 pruefen")
    return gezogen, zeilen


def _go_eintraege_lesen() -> list:
    """Gemeinsame Ernte-Quelle fuer Ziehung und Zuordnung des Vermerks."""
    import experiment_backend
    eintraege = []
    for art in STICHPROBE_ROLLEN:
        eintraege.extend(experiment_backend.beispiele_lesen("ks-pruefurteil-" + art))
    return eintraege


def stichprobe(datei: str) -> list:
    from utils import atomic_write_json
    eintraege = _go_eintraege_lesen()
    gezogen, zeilen = stichprobe_ziehen(eintraege, go_scores_lesen(GO_NACHPRUEFUNG))
    # Ablagezeit ist das einzige datetime-Feld im experiment_backend-Vertrag.
    serialisiert = [dict(e, created_at=e["created_at"].isoformat()
                        if e["created_at"] is not None else None) for e in gezogen]
    atomic_write_json(datei, serialisiert)
    return zeilen


def _go_score_huelle(huellen: list, score: dict):
    """v3-Vertrag: fields=subject liefert subject.id, nie observationId."""
    subject = score["subject"]
    if subject["kind"] != "observation":
        raise spuren_backend.SpurenBackendFehler("GO-Score ohne Observation-Subject: " + score["id"])
    passend = [h for h in huellen if _huellen_id(h) == subject["id"]]
    if len(passend) != 1:
        raise spuren_backend.SpurenBackendFehler("GO-Zielhuelle nicht eindeutig fuer " + score["id"])
    return passend[0]


def _go_zielhuelle(huellen: list, pruefung_id: str, platz: int, versuch=None,
                   pool=None):
    """Derselbe saubere GO-Versuch wie in der Ziehung, nie ein spaeteres NO-GO.

    Ein vorhandener Vermerk bindet Wiederholung und Sichtung an dessen Huelle,
    auch wenn inzwischen weitere GO-Versuche geerntet wurden. Beim ersten
    Vermerk identifiziert --versuch den Listeneintrag; ohne ihn ist nur ein
    einziger zulaessiger GO-Versuch eindeutig, sonst lauter Abbruch.
    `pool`: fertige Pool-Liste aus `stichprobe_pool(_go_eintraege_lesen())` oder
    ein traeger Halter (aufrufbar), der diese Liste erst beim ersten Bedarf
    liest (Reparatur #3028: ein Batch-Lauf uebergibt den einmal gelesenen Pool,
    statt je Fall die drei Datensaetze neu zu lesen — Messung 2026-12-01: bis
    50,8 s je Lesung, T7-Fehllaeufe mit httpx.ReadTimeout; ein Fall mit
    vorhandenem Vermerk liest nichts). Ohne `pool` (Einzelaufruf `vermerk`)
    liest diese Funktion wie bisher selbst.
    """
    kennung = "%s-%d-%s" % (pruefung_id, platz, GO_NACHPRUEFUNG)
    vermerke = [s for s in go_scores_lesen(GO_NACHPRUEFUNG) if s["id"] == kennung]
    if vermerke:
        zielhuelle = _go_score_huelle(huellen, vermerke[0])
        passend = [h for h in [zielhuelle]
                   if str(_metadaten(h).get("pruefung_id")) == pruefung_id
                   and str(_metadaten(h).get("pruef_platz")) == str(platz)]
        if versuch is not None and _versuch(_metadaten(zielhuelle)) != versuch:
            raise spuren_backend.SpurenBackendFehler("--versuch widerspricht vorhandenem Vermerk")
    else:
        if callable(pool):
            pool = pool()
        if pool is None:
            pool, _, _ = stichprobe_pool(_go_eintraege_lesen())
        eigene = [e for e in pool if _go_kennung(e["metadata"]) == kennung]
        if versuch is not None:
            eigene = [e for e in eigene if int(e["metadata"]["pruef_versuch"]) == versuch]
        if not eigene:
            raise spuren_backend.SpurenBackendFehler(
                "kein zulaessiger sauberer GO-Fall fuer " + kennung)
        if len(eigene) != 1:
            raise spuren_backend.SpurenBackendFehler(
                "mehrere GO-Versuche: --versuch aus der Ziehungs-Liste angeben fuer " + kennung)
        ziel = eigene[0]["metadata"]
        passend = [h for h in huellen
                   if str(_metadaten(h).get("pruefung_id")) == pruefung_id
                   and str(_metadaten(h).get("pruef_platz")) == str(platz)
                   and _versuch(_metadaten(h)) == int(ziel["pruef_versuch"])
                   and _metadaten(h).get("model") == ziel["model"]]
    if len(passend) != 1:
        raise spuren_backend.SpurenBackendFehler(
            "GO-Zielhuelle nicht eindeutig fuer %s (%d Treffer)" % (kennung, len(passend)))
    return passend[0]


def go_vermerk(pruefung_id: str, platz: int, urteil: str, antwort: str = "",
               *, sichtung: bool = False, versuch=None, pool=None) -> str:
    """GO-Vermerk setzen. `pool`: siehe `_go_zielhuelle` — fertige Liste oder
    traeger Halter (aufrufbar); ein Batch-Lauf (go_nachpruefung.py) uebergibt
    den einmal-lesenden Halter. Ohne `pool` liest der Einzelaufruf wie bisher
    selbst, und auch mit Halter liest kein Fall, der seinen Vermerk schon hat."""
    name = GO_SICHTUNG if sichtung else GO_NACHPRUEFUNG
    erlaubt = ("bestaetigt", "verworfen", "unentscheidbar") if sichtung else ("stimmte", "uebersehen", "unentscheidbar")
    if urteil not in erlaubt:
        raise spuren_backend.SpurenBackendFehler("ungueltiges Urteil fuer " + name)
    huellen = spuren_backend.huellen_zu_pruefung(
        pruefung_id, spuren_backend.LANGFUSE_MAX_LAUFE, vollstaendig=True)
    huelle = _go_zielhuelle(huellen, pruefung_id, platz, versuch, pool=pool)
    kommentar = "\n".join(z for z in antwort.splitlines() if z.startswith(("BELEG:", "EINWAND:")))
    if sichtung and urteil == "unentscheidbar":
        if not kommentar.strip():
            raise spuren_backend.SpurenBackendFehler("unentscheidbar braucht einen BELEG mit Grund")
        urteil = "ausstehend"
        kommentar = "UEBERSPRUNGEN: " + kommentar
    if len(kommentar) > GO_KOMMENTAR_MAX:
        marker = "\n[GEKUERZT: Kommentargrenze 20000 Zeichen, BAUCH ungemessen]"
        sys.stderr.write("[langfuse_bewertung] Kommentar gekuerzt: %d auf %d Zeichen "
                         "(BAUCH, Server-Grenze ungemessen)\n" % (len(kommentar), GO_KOMMENTAR_MAX))
        kommentar = kommentar[:GO_KOMMENTAR_MAX - len(marker)] + marker
    kennung = "%s-%d-%s" % (pruefung_id, platz, GO_NACHPRUEFUNG)
    alt = [s for s in go_scores_lesen(GO_NACHPRUEFUNG) if s["id"] == kennung]
    if sichtung:
        if len(alt) != 1 or alt[0]["value"] != "uebersehen":
            raise spuren_backend.SpurenBackendFehler("Sichtung braucht einen uebersehen-Vermerk")
    elif alt and (alt[0]["value"] != urteil or (alt[0].get("comment") or "") != kommentar):
        sicht_id = "%s-%d-%s" % (pruefung_id, platz, GO_SICHTUNG)
        if any(s["id"] == sicht_id for s in go_scores_lesen(GO_SICHTUNG)):
            # Wert ausstehend · Quelle Nachbesserung Runde 2 · Konsequenz:
            # alte Sichtung VOR Aenderung invalidieren (auch bei Schreibfehler).
            # Keine Loeschung; genau derselbe zweite Score wird ersetzt.
            spuren_backend.score_haengen(
                huelle, name=GO_SICHTUNG, wert="ausstehend", datentyp="CATEGORICAL",
                score_id=sicht_id, kommentar="Vermerk geaendert; erneut sichten")
    spuren_backend.score_haengen(
        huelle, name=name, wert=urteil, datentyp="CATEGORICAL",
        score_id="%s-%d-%s" % (pruefung_id, platz, name), kommentar=kommentar)
    return "%s=%s geschrieben: Pruefung %s, Platz %d" % (name, urteil, pruefung_id, platz)


def go_sichtung_liste() -> list:
    """Offene Hinweise in API-Seitenreihenfolge, ohne eigene Sortierannahme.

    Uebersprungene bleiben offen (Bericht), werden aber nicht erneut disponiert.
    """
    sichtungen = {s["id"]: s for s in go_scores_lesen(GO_SICHTUNG)}
    hinweise = []
    for s in go_scores_lesen(GO_NACHPRUEFUNG):
        suffix = "-" + GO_NACHPRUEFUNG
        if not s["id"].endswith(suffix):
            raise spuren_backend.SpurenBackendFehler("go_nachpruefung: fremde Kennung " + s["id"])
        basis = s["id"][:-len(suffix)]
        sicht = sichtungen.get(basis + "-" + GO_SICHTUNG)
        if s["value"] == "uebersehen" and (sicht is None or sicht["value"] not in ("bestaetigt", "verworfen")):
            pid, platz = basis.rsplit("-", 1)
            hinweise.append((pid, int(platz), s.get("comment") or "",
                             sicht is not None and (sicht.get("comment") or "").startswith("UEBERSPRUNGEN:")))
    return hinweise


def go_sichtung_offen() -> list:
    return ["Hinweis (ungesichtet): %s-%d\n%s" % (pid, platz, kommentar)
            for pid, platz, kommentar, uebersprungen in go_sichtung_liste() if not uebersprungen]


def paar_signal(pruefung_id: str) -> str:
    """W8-E1: bestaetigtes einzelnes NO-GO markiert die GO-Plaetze desselben Paars.

    Vorhandene Huellen-/Urteils- und Boolean-Metrik-Leser; je Platz gilt der
    hoechste Versuch wie bei fund. Rolle/Metadaten bleiben an der Ziel-Huelle
    unveraendert (W1c-Rolle bzw. pruef_art), keine neue Rollen-Berechnung.
    Lesegrenzen LANGFUSE_MAX_LAUFE/MAX_SEITEN (Wert/Quelle dort): abgeschnitten
    -> lauter Fehler,
    kein Schreiben bei moeglicherweise unvollstaendigem Paar.
    """
    huellen = spuren_backend.huellen_zu_pruefung(
        pruefung_id, spuren_backend.LANGFUSE_MAX_LAUFE, vollstaendig=True)
    eigene = [h for h in huellen
              if str(_metadaten(h).get(spuren_backend.MERKMAL_PRUEFUNG)) == pruefung_id]
    spuren_backend._urteile_haengen(eigene)
    plaetze = {str(_metadaten(h).get(spuren_backend.MERKMAL_PRUEF_PLATZ))
               for h in eigene}
    stimmen = [(p, huelle_waehlen(eigene, pruefung_id, p))
               for p in PLAETZE if str(p) in plaetze]
    no_go = [h for _, h in stimmen if _auswertbares_urteil(h) == NO_GO]
    go = [(p, h) for p, h in stimmen if _auswertbares_urteil(h) == "GO"]
    if len(no_go) != 1 or not go:
        return "%s: kein Wert, Grund kein Paar mit genau einem NO-GO und GO" % PAAR_SIGNAL_NAME
    bestaetigt = _fund_belegt(eigene, nur_bestaetigt=True)
    if _huellen_id(no_go[0]) not in bestaetigt:
        return "%s: kein Wert, Grund NO-GO nicht mit stimmte bestaetigt" % PAAR_SIGNAL_NAME
    zeilen = []
    for platz, huelle in go:
        spuren_backend.score_haengen(
            huelle, name=PAAR_SIGNAL_NAME, wert="uebersehen", datentyp="CATEGORICAL",
            score_id="%s-%d-%s" % (pruefung_id, platz, PAAR_SIGNAL_NAME))
        zeilen.append("%s=uebersehen geschrieben: Pruefung %s, Platz %d, Huelle %s"
                      % (PAAR_SIGNAL_NAME, pruefung_id, platz, _huellen_id(huelle)))
    return "\n".join(zeilen)


@dataclass
class UebersehenErgebnis:
    """Ergebnis von `fehler_uebersehen` (W2-E2) — Befundmaterial fuer die Landen-Ausgabe."""

    welle_id: str
    pruefung_id: str = ""
    """Der gewaehlte Audit-Pruefvorgang; "" = keine Audit-Pruefung (im Fenster) gefunden."""
    geschrieben: list = field(default_factory=list)
    """(pruefung_id, platz) je Platz, an den `fehler_uebersehen` gehaengt wurde."""
    uebersprungen: int = 0
    """Plaetze des gewaehlten Audits ohne auswertbares GO (NO-GO oder unklar): kein Wert."""
    abgeschnitten: bool = False
    """Huellen-Liste an der Lesegrenze abgeschnitten → Ziel ungewiss, nichts geschrieben."""
    fehler: list = field(default_factory=list)
    """Einzelne Schreibfehler (Systemgrenze Langfuse); die uebrigen Plaetze laufen weiter."""


def fehler_uebersehen(ticket_nr, art: str, nummer: int, landendes_ticket, *,
                      bis: datetime | None = None,
                      ab: datetime | None = None) -> UebersehenErgebnis:
    """W2-E2: `fehler_uebersehen` (BOOLEAN, 1) an jeden Pruefer-Platz, der im gewaehlten Audit
    des frueheren Tickets `ticket-<ticket_nr>` GO sagte. `art`/`nummer` = die Quelle in der
    Uebergabe des landenden Tickets (`PR #N` | `Ticket #N`), nur fuer den Kommentar.

    Audit-Erkennung wie der Pruefvorgang-Zaehler: Anlass `pruefung`, `pruef_art` `audit`
    (`pruefvorgang_zaehler._pruef_art`), Vorgang = `pruefung_id`, Beginn = Startzeit seiner
    fruehesten Huelle. Ohne `bis` (`Ticket #N`) gilt der Vorgang mit dem spaetesten Beginn.
    Mit `bis` (`PR #N`: Landung des PR, UTC) zaehlen nur Vorgaenge mit Beginn vor `bis` und,
    falls `ab` gesetzt ist (Landung des Vorgaenger-PR desselben Zweigs), nach `ab`; davon der
    spaeteste. Kein Vorgang im Fenster (auch: Startzeit unlesbar) -> nichts geschrieben,
    `pruefung_id` bleibt leer, KEIN Rueckfall auf ein anderes Audit. Je Platz gilt die Huelle mit
    dem hoechsten `pruef_versuch` (`huelle_waehlen`); nur ein auswertbares GO schreibt.
    Kein NO-GO-Wert, keine Null-Werte. Kennung `<pruefung_id>-<platz>-uebersehen`: eine
    Wiederholung ersetzt statt zu verdoppeln. Lesegrenze `spuren_backend.LANGFUSE_MAX_LAUFE`
    (Wert 1000, Quelle dort; erreicht -> `abgeschnitten`, NICHTS wird geschrieben, `pruefung_id`
    bleibt leer, der Aufrufer meldet es laut). Lesefehler heben `SpurenBackendFehler`; Schreibfehler stehen in `fehler`."""
    welle_id = "ticket-%s" % ticket_nr
    ergebnis = UebersehenErgebnis(welle_id=welle_id)
    huellen, ergebnis.abgeschnitten = spuren_backend.laeufe_der_welle(welle_id)
    if ergebnis.abgeschnitten:
        # Unvollstaendiger Bestand: das "letzte" Audit und der hoechste Versuch je Platz
        # sind ungewiss → nichts schreiben (wie `_nachlese_ziel`); der Aufrufer meldet es laut.
        return ergebnis
    vorgaenge: dict = {}
    for huelle in huellen:
        meta = _metadaten(huelle)
        if str(meta.get(spuren_backend.MERKMAL_ANLASS) or "") != "pruefung":
            continue
        if pruefvorgang_zaehler._pruef_art(meta) != "audit":
            continue
        pid = pruefvorgang_zaehler._pruefung_id(meta)
        if pid:
            vorgaenge.setdefault(pid, []).append(huelle)
    if not vorgaenge:
        return ergebnis
    beginn = {pid: min(pruefvorgang_zaehler._start_schluessel(h) for h in eigene)
              for pid, eigene in vorgaenge.items()}
    if bis is not None:
        # Schluessel-Ebene 0 = lesbare Zeit; unlesbare Startzeiten liegen in keinem Fenster.
        beginn = {pid: (ebene, zeit) for pid, (ebene, zeit) in beginn.items()
                  if ebene == 0 and zeit < bis and (ab is None or zeit > ab)}
        if not beginn:
            return ergebnis
    ergebnis.pruefung_id = max(beginn, key=lambda pid: beginn[pid])
    eigene = vorgaenge[ergebnis.pruefung_id]
    kommentar = "Folge von %s #%d (%s), Pruefung %s" % (
        art, nummer, "ticket-%s" % landendes_ticket, ergebnis.pruefung_id)
    for platz in PLAETZE:
        try:
            huelle = huelle_waehlen(eigene, ergebnis.pruefung_id, platz)
        except spuren_backend.SpurenBackendFehler:
            continue                        # dieser Platz lief im Audit nicht
        if _auswertbares_urteil(huelle) != "GO":
            ergebnis.uebersprungen += 1
            continue
        try:
            spuren_backend.score_haengen(
                huelle, name=FEHLER_UEBERSEHEN_NAME, wert=1, datentyp="BOOLEAN",
                score_id="%s-%d-uebersehen" % (ergebnis.pruefung_id, platz),
                kommentar=kommentar)
        except spuren_backend.SpurenBackendFehler as exc:
            ergebnis.fehler.append(
                "Platz %d: %s" % (platz, pruefvorgang_zaehler.eine_zeile(str(exc))))
            continue
        ergebnis.geschrieben.append((ergebnis.pruefung_id, platz))
    return ergebnis


def _urteils_werte(ergebnis: WellenBewertung, huellen: list) -> None:
    """`urteil_stimmt_mit_zweitpruefer` je Pruefung an beide Pruefer-Huellen.

    Je Platz gilt die Huelle mit dem hoechsten `pruef_versuch`, die ein
    auswertbares Urteil traegt (GO oder NO-GO). Genau zwei auswertbare Plaetze
    mit gleichem Urteil → 1; sonst 0. Weniger als zwei → kein Wert (B2)."""
    gruppen: dict = {}
    for huelle in huellen:
        pid = str(_metadaten(huelle).get(spuren_backend.MERKMAL_PRUEFUNG)
                  or "").strip()
        if pid:
            gruppen.setdefault(pid, []).append(huelle)
    ergebnis.pruefungen_gesamt = len(gruppen)

    for pid, eigene in gruppen.items():
        stimmen = []
        for platz in PLAETZE:
            kandidaten = [
                h for h in eigene
                if str(_metadaten(h).get(spuren_backend.MERKMAL_PRUEF_PLATZ))
                == str(platz)]
            kandidaten.sort(key=lambda h: _versuch(_metadaten(h)),
                            reverse=True)
            gewaehlt = None
            for huelle in kandidaten:
                urteil = _auswertbares_urteil(huelle)
                if urteil is None:
                    # mehrere verschiedene Urteile oder nur Ausfall-Etiketten;
                    # jede solche Huelle wird laut gezaehlt (Plan B5 E2).
                    ergebnis.huellen_nicht_auswertbar += 1
                    continue
                if gewaehlt is None:
                    # hoechster Versuch MIT auswertbarem Urteil gewinnt
                    gewaehlt = (platz, urteil, huelle)
            if gewaehlt is not None:
                stimmen.append(gewaehlt)

        if len(stimmen) < 2:
            ergebnis.pruefungen_ohne_zwei_urteile += 1
            if stimmen:
                grund = "Prüfung %s: nur ein auswertbares Urteil" % pid
            else:
                grund = "Prüfung %s: kein auswertbares Urteil" % pid
            _ueberspringe(ergebnis, STIMMT_NAME, grund)
            continue

        ergebnis.pruefungen_mit_wert += 1
        urteile = [urteil for _, urteil, _ in stimmen]
        wert = 1 if len(stimmen) == 2 and urteile[0] == urteile[1] else 0
        for platz, urteil, huelle in stimmen:
            _schreibe(
                ergebnis, huelle, STIMMT_NAME, wert, "BOOLEAN",
                "%s-%d-stimmt" % (pid, platz), "",
                "Prüfung %s, Platz %d, Urteil %s, Hülle %s"
                % (pid, platz, urteil, _huellen_id(huelle)))


def _anbieter_ausfall(zaehlung) -> bool:
    """True nur bei einer Anbieter-Kurzart in `zusatzwert_gruende`.

    Der Zaehler schreibt den vollen Grund nach `gruende` und eine Kurzart nach
    `zusatzwert_gruende`. Ein fehlender Eintrag ist selbst kein Ausfall — dann
    fehlt der Beleg, und es bleibt beim uebersprungenen Wert."""
    kurzarten = getattr(zaehlung, "zusatzwert_gruende", None) or []
    return any(str(kurz) in ANBIETER_AUSFAELLE for kurz in kurzarten)


def _bauer_wahl(huellen: list, bau_modelle=None) -> tuple:
    """Zielwahl fuer Wellen-Werte: juengste Bau-Huelle und ihre Modellmenge.

    Bau-Modelle = `model`-Merkmale aller Bau-Huellen, vereinigt mit dem
    Parameter `bau_modelle`. Ohne Bau-Huelle kommt `(None, set())` zurueck —
    der Aufrufer belegt den Fall laut (kein Wert statt einer 0). Verbraucher:
    `_audit_werte` (W-LANGFUSE-BEWERTUNG-1 B2) und
    `schreibe_landen_tests_gruen` (W1a-E2); EINE Kopie der Regel, keine zwei.
    """
    bau_huellen = [
        h for h in huellen
        if str(_metadaten(h).get(spuren_backend.MERKMAL_ANLASS) or "") == "bau"]
    if not bau_huellen:
        return None, set()
    # Gleiche Startzeit: stabile Huelle-ID fuer die Wellenwerte
    # audit_runden und landen_tests_gruen (nicht fuer audit_go_runde1).
    ziel = max(bau_huellen, key=lambda h: (_startzeit(h), _huellen_id(h)))
    if isinstance(bau_modelle, str):
        bau_modelle = [bau_modelle]
    modelle = set()
    for huelle in bau_huellen:
        modell = _metadaten(huelle).get("model")
        if modell is not None and str(modell).strip():
            modelle.add(str(modell).strip())
    for modell in (bau_modelle or []):
        if isinstance(modell, (tuple, list)):
            modell = modell[0] if modell else None
        if modell is not None and str(modell).strip():
            modelle.add(str(modell).strip())
    return ziel, modelle


def _audit_sollplaetze(pruefung_id):
    """Pruef-Stufe aus dem bestehenden Rundenbuch, sonst Standard schwer.

    Quelle: gegencheck.pruefer_zahl / pruef_stufe.PRUEFER_ZAHL. Kein Schluss
    von sichtbaren auf erwartete Plaetze. Das Buch wird nicht veraendert;
    ohne Beleg fuer leicht genuegt ein einzelner Pruefer nicht fuer GO.
    """
    import pruef_runden
    from pruef_stufe import PRUEFER_ZAHL
    _, ordner = pruef_runden.git_orte()
    # Vergleich statt Pfadbildung aus fremder ID (keine Traversierung).
    pfade = [p for p in ordner.glob("*.json") if p.stem == str(pruefung_id)]
    stufe = None
    if pfade:
        lauf = pruef_runden._lauf_lesen(pfade[0])
        if lauf["art"] != "audit" or lauf["pruefung_id"] != pruefung_id:
            raise ValueError("Audit-Rundenbuch passt nicht zur Pruefung")
        stufe = lauf["stufe"]
    return {str(i) for i in range(PRUEFER_ZAHL[stufe or "schwer"])}


def audit_zuordnung(huellen):
    """Gemeinsame Ableitung fuer Schreiber und Bericht: oid -> (Wert, Grund).

    Keine Scores schreiben. Fehlende/mehrdeutige Zuordnung oder unvollstaendige
    Runde liefert None, auch wenn ein historischer BOOLEAN-Score existiert.
    Alle Huellen muessen zu derselben Welle gehoeren.
    """
    ergebnisse = {}
    def unbekannt(ziel, grund):
        ergebnisse[_huellen_id(ziel)] = (None, grund)

    bau = sorted((h for h in huellen if _metadaten(h).get("anlass") == "bau"),
                 key=_startzeit)
    vorgaenge = {}
    for h in huellen:
        meta = _metadaten(h)
        if meta.get("anlass") == "pruefung" and meta.get("pruef_art") == "audit":
            pid = meta.get("pruefung_id")
            key = ("pid", pid) if pid else ("ohne", _huellen_id(h))
            vorgaenge.setdefault(key, []).append(h)
    starts = [(min(_startzeit(h) for h in gruppe), key, gruppe)
              for key, gruppe in vorgaenge.items()]
    for index, ziel in enumerate(bau):
        start = _startzeit(ziel)
        ende = _startzeit(bau[index + 1]) if index + 1 < len(bau) else None
        if sum(_startzeit(h) == start for h in bau) != 1 or any(
                zeit == start for zeit, _, _ in starts):
            unbekannt(ziel, "unbekannt: gleichzeitige Starts")
            continue
        kandidaten = [(zeit, key, gruppe) for zeit, key, gruppe in starts
                      if zeit > start and (ende is None or zeit < ende)]
        if not kandidaten:
            unbekannt(ziel, "ohne Audit: kein folgender Audit-Pruefvorgang")
            continue
        erster_start = min(zeit for zeit, _, _ in kandidaten)
        erste = [(key, gruppe) for zeit, key, gruppe in kandidaten if zeit == erster_start]
        if len(erste) != 1 or erste[0][0][0] == "ohne":
            unbekannt(ziel, "unbekannt: erster Audit-Pruefvorgang nicht eindeutig")
            continue
        plaetze = {}
        for h in erste[0][1]:
            platz = _metadaten(h).get("pruef_platz")
            plaetze.setdefault(platz, []).append(h)
        try:
            soll = _audit_sollplaetze(erste[0][0][1])
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            unbekannt(ziel, "unbekannt: Audit-Sollplaetze nicht lesbar (%s)" % exc)
            continue
        if set(plaetze) != soll:
            unbekannt(ziel, "nicht bestimmbar: nicht bewertet, Audit-Pruefplaetze unvollstaendig")
            continue
        urteile = []
        for versuche in plaetze.values():
            gueltige = [h for h in versuche if _auswertbares_urteil(h) is not None]
            if not gueltige:
                urteile.append(None)
                continue
            erster_versuch = min(_versuch(_metadaten(h)) for h in gueltige)
            werte = {_auswertbares_urteil(h) for h in gueltige
                     if _versuch(_metadaten(h)) == erster_versuch}
            urteile.append(next(iter(werte)) if len(werte) == 1 else None)
        if any(urteil not in ("GO", "NO-GO") for urteil in urteile):
            unbekannt(ziel, "nicht bestimmbar: nicht bewertet, Audit ohne verwertbares Urteil")
            continue
        ergebnisse[_huellen_id(ziel)] = (int(all(u == "GO" for u in urteile)), "")
    return ergebnisse


def _audit_go_je_bau(ergebnis, huellen, kommentar):
    """Erster Audit-Pruefvorgang nach Bau-Start, vor naechstem Bau-Start.

    Router-Entscheid E4 (2026-12-10): Bau-Huellen haben keine pruefung_id.
    Nur Audit-Huellen werden nach dieser ID zu einem Vorgang gruppiert.
    Gleichzeitige Starts sind unbekannt, nie durch ID-Sortierung geraten.
    Je Platz zaehlt der erste gueltige Versuch: technische Ausfaelle duerfen
    ersetzt werden, ein gueltiges NO-GO bleibt Nacharbeits-Nachweis.
    Vorhandene Score-IDs bleiben an ihrer Huelle (auch die alte Wellen-ID).
    Neue Werte erhalten immer eine feste ID mit Huelle, nie eine wandernde ID.
    """
    zuordnung = audit_zuordnung(huellen)
    vorhandene = None  # Lesefehler nie als leeren Bestand behandeln.
    for ziel in huellen:
        if _huellen_id(ziel) not in zuordnung:
            continue
        wert, grund = zuordnung[_huellen_id(ziel)]
        if wert is None:
            ergebnis.nicht_bestimmbar += not grund.startswith("ohne Audit")
            _ueberspringe(ergebnis, AUDIT_GO_NAME,
                          "%s (Hülle %s)" % (grund, _huellen_id(ziel)))
            continue
        if vorhandene is None:
            try:
                vorhandene = go_scores_lesen(AUDIT_GO_NAME)
            except spuren_backend.SpurenBackendFehler as exc:
                ergebnis.ausfaelle.append("Audit-Score-Zuordnung nicht lesbar: %s" % exc)
                _ueberspringe(ergebnis, AUDIT_GO_NAME,
                              "unbekannt: vorhandene Score-Kennungen nicht lesbar")
                return
        oid = _huellen_id(ziel)
        kennung = "%s-%s-%s" % (ergebnis.welle_id, oid, AUDIT_GO_NAME)
        alt_id = "%s-%s" % (ergebnis.welle_id, AUDIT_GO_NAME)
        relevant = [s for s in vorhandene if s.get("id") in (kennung, alt_id)]
        eigene = {s["id"] for s in relevant if s.get("subject", {}).get("id") == oid}
        konflikt = any(s.get("id") == kennung and
                       s.get("subject", {}).get("id") != oid for s in relevant)
        alt_unbekannt = any(s.get("id") == alt_id and
                            not s.get("subject", {}).get("id") for s in relevant)
        if len(eigene) > 1 or konflikt or alt_unbekannt:
            ergebnis.nicht_bestimmbar += 1
            _ueberspringe(ergebnis, AUDIT_GO_NAME,
                          "unbekannt: vorhandene Score-Zuordnung fuer Hülle %s" % oid)
            continue
        if eigene:
            kennung = next(iter(eigene))
        _schreibe(ergebnis, ziel, AUDIT_GO_NAME, wert, "BOOLEAN", kennung,
                  "; ".join(filter(None, (AUDIT_ZUORDNUNG_MARKE, kommentar))),
                  "Welle %s, Hülle %s" % (ergebnis.welle_id, _huellen_id(ziel)))


def _audit_werte(ergebnis: WellenBewertung, huellen: list, bau_modelle) -> None:
    """`audit_go_runde1` je Bau-Lauf, `audit_runden` weiter je Welle an die
    juengste Bau-Huelle. Keine eindeutige Zuordnung: laut unbekannt, kein Wert.
    Zielwahl fuer den Wellenwert bleibt `_bauer_wahl` wie beim Landen."""
    ziel, modelle = _bauer_wahl(huellen, bau_modelle)
    if ziel is None:
        ergebnis.ohne_bau_huelle = True
        _ueberspringe(ergebnis, AUDIT_GO_NAME, "keine Bau-Hülle")
        _ueberspringe(ergebnis, AUDIT_RUNDEN_NAME, "keine Bau-Hülle")
        return

    ergebnis.bau_modelle = tuple(sorted(modelle))
    if not modelle:
        ergebnis.ohne_bau_modell = True
        ergebnis.nicht_bestimmbar += 2
        _ueberspringe(ergebnis, AUDIT_GO_NAME, "kein Bau-Modell bestimmbar")
        _ueberspringe(ergebnis, AUDIT_RUNDEN_NAME, "kein Bau-Modell bestimmbar")
        return

    kommentar = ""
    if len(modelle) > 1:
        ergebnis.mehrere_bauer = True
        kommentar = MEHRERE_BAUER

    zaehlung = pruefvorgang_zaehler.zaehle_audit_pruefvorgaenge(
        ergebnis.welle_id)

    if zaehlung.kernwert == 0:
        # B2: Eine Welle ohne Audit-Pruefvorgang bekommt KEINEN Audit-Wert
        # (nicht 0) — auch dann nicht, wenn der Zusatzwert "keiner" sagt.
        ergebnis.ohne_audit_vorgang = True
        _audit_go_je_bau(ergebnis, huellen, kommentar)
        _ueberspringe(ergebnis, AUDIT_RUNDEN_NAME, "kein Audit-Prüfvorgang")
        return

    beschreibung = "Welle %s, Hülle %s" % (ergebnis.welle_id,
                                           _huellen_id(ziel))
    _audit_go_je_bau(ergebnis, huellen, kommentar)

    # audit_runden — Zahl der sichtbaren Audit-Pruefvorgaenge; None = kein Wert.
    if zaehlung.kernwert is None:
        ergebnis.nicht_bestimmbar += 1
        grund = "; ".join(zaehlung.gruende) or "kernwert fehlt"
        _ueberspringe(ergebnis, AUDIT_RUNDEN_NAME,
                      "nicht bestimmbar: %s" % grund)
        if _anbieter_ausfall(zaehlung):
            # Audit E2-R1/E2-R2: nur eine Anbieter-Kurzart macht den Lauf
            # unvollstaendig. Kein Wert schreiben (oben), den Grund laut nach
            # stderr und Exit 1 (Vertrag SCRIPTS.md §14: "Exit 1 bei
            # Spuren-Backend-Fehler"). Der Lauf bricht nicht mitten ab — die
            # uebrigen Werte sind schon geschrieben. Fehlende Metadaten
            # (pruef_art, pruefung_id) oder eine abgeschnittene Abfrage sind
            # dagegen ein uebersprungener Wert mit Zaehlzeile, Exit 0.
            # E3-R3: auch dieser Text wird an der Quelle einzeilig gemacht
            # (derselbe Helfer und dieselbe Obergrenze wie im
            # Abschluss-Baustein); `grund` kommt aus dem Zaehler und kann
            # Umbrueche tragen.
            ergebnis.ausfaelle.append(pruefvorgang_zaehler.eine_zeile(
                "audit_runden nicht bestimmbar (%s) — der Lauf ist "
                "unvollständig, die Audit-Werte fehlen" % grund))
    else:
        _schreibe(
            ergebnis, ziel, AUDIT_RUNDEN_NAME, int(zaehlung.kernwert),
            "NUMERIC", "%s-%s" % (ergebnis.welle_id, AUDIT_RUNDEN_NAME),
            kommentar, beschreibung)


def werte_fuer_welle(welle_id, bau_modelle=None,
                     bewertete_huellen=frozenset()) -> WellenBewertung:
    """Die drei Wellen-Werte rechnen und idempotent an die Huellen schreiben.

    `urteil_stimmt_mit_zweitpruefer` je Pruefung an beide Pruefer-Huellen;
    `audit_go_runde1` je eindeutigem Bau-Lauf, `audit_runden` an die juengste Bau-Huelle. Die
    Kennungen sind fest, ein zweiter Lauf ersetzt statt zu verdoppeln.
    Kein Wert bei abgeschnittener Abfrage, zu wenigen auswertbaren Urteilen,
    `nicht bestimmbar`, fehlender Bau-Huelle oder unbekanntem Bau-Modell.
    Als letzte Zeile steht immer die Luecke „NO-GO-Läufe ohne Router-Urteil: n“
    (bzw. `nicht bestimmbar (Grund)`, E3). Auch ohne CLI aufrufbar (der
    Abschluss-Anschluss E3 nutzt das)."""
    welle_id = str(welle_id or "").strip()
    if not welle_id:
        raise spuren_backend.SpurenBackendFehler("welle_id fehlt")
    ergebnis = WellenBewertung(welle_id=welle_id)

    huellen, abgeschnitten = spuren_backend.laeufe_der_welle(welle_id)

    if abgeschnitten:
        # B6: am Limit erreicht = kein Wert fuer diese Welle, laute Zeile.
        ergebnis.abgeschnitten = True
        for name in (STIMMT_NAME, AUDIT_GO_NAME, AUDIT_RUNDEN_NAME):
            _ueberspringe(ergebnis, name,
                          "Abfrage abgeschnitten — kein Wert für diese Welle")
        _zaehlzeilen(ergebnis)
        # Auch die Luecken-Zeile ist dann nicht belegbar: die Huellen-Liste ist
        # unvollstaendig, also waere jede NO-GO-Zahl zu klein. Keine 0.
        _luecken_zeile(ergebnis, huellen, "Abfrage abgeschnitten")
        return ergebnis

    _urteils_werte(ergebnis, huellen)
    _audit_werte(ergebnis, huellen, bau_modelle)
    _zaehlzeilen(ergebnis)
    _luecken_zeile(ergebnis, huellen, bewertete_huellen=bewertete_huellen)
    return ergebnis


def testanzahl_text(testanzahl) -> str:
    """Die Testanzahl als Ausgabetext: mit Zaehler „9 Tests“, ohne lesbare
    pytest-Summe „Testanzahl unbekannt“ (laut, keine stille 0 — die pytest-
    Ausgabe ist ein Fremdformat, das in Grenzfaellen keine Summe traegt)."""
    if not isinstance(testanzahl, int):
        return "Testanzahl unbekannt"
    return "1 Test" if testanzahl == 1 else "%d Tests" % testanzahl


GRUND_KEINE_BAU_HUELLE = "keine Bau-Huelle"   # Anfang des Grundes „keine Huelle“ (E15: ticket_sitzung erkennt ihn)


def _landen_nicht_geschrieben(grund):
    """Die laute stderr-Zeile fuer ein Nicht-Schreiben von `landen_tests_gruen`; gibt
    `(False, grund)` zurueck, damit der Grund beim Aufrufer greifbar ist."""
    sys.stderr.write("[landen] landen_tests_gruen nicht geschrieben (%s)\n" % grund)
    return False, grund


def schreibe_landen_tests_gruen(welle_id, ticket_nr, gruen, testanzahl, dauer_s) -> bool:
    """bool-Huelle um `schreibe_landen_tests_gruen_mit_grund` (True = gesendet)."""
    return schreibe_landen_tests_gruen_mit_grund(
        welle_id, ticket_nr, gruen, testanzahl, dauer_s)[0]


def schreibe_landen_tests_gruen_mit_grund(welle_id, ticket_nr, gruen, testanzahl, dauer_s):
    """`landen_tests_gruen` (W1a-E2) an die juengste Bau-Huelle der Welle schreiben.

    Aufrufer: `ticket_sitzung.py` `landen`, unmittelbar nach dem Pflicht-Testlauf
    und vor dem Abbruch bei Rot — nur so traegt gerade der rote erste Versuch
    einen Wert. BOOLEAN (1 = gruen, 0 = rot), Kennung `<welle_id>-landen-<versuch>`
    mit UTC-Zeitstempel des Versuchs (jeder Versuch ein eigener Wert, keine
    Zaehldatei). Kommentar traegt Ticket, Testanzahl und Dauer; bei mehr als
    einem Bau-Modell mit dem Schluss „mehrere Bauer" (gleiche Regel wie
    `audit_runden`, Zielwahl `_bauer_wahl`). Dieselbe Ziel-Regel schliesst
    auch den Fall „Bau-Huelle ohne bestimmbares Modell” ein: wie `_audit_werte`
    wird dann NICHTS gesendet (kein Wert statt einer Zuordnung an eine
    modell-lose Huelle). Ohne Bau-Huelle, ohne Bau-Modell, abgeschnittene
    Abfrage oder bei einem Spuren-Backend-Fehler wird NICHTS gesendet und je
    Fall eine laute stderr-Zeile mit dem Grund geschrieben — die Landung faehrt
    der Rufende selbst weiter. Rueckgabe: `(gesendet, grund)`; `grund` ist bei
    gesendet leer, sonst derselbe Text wie in der stderr-Zeile (E15: die
    Lande-Telemetrie-Zeile nennt ihn)."""
    welle_id = str(welle_id or "").strip()
    if not welle_id:
        return _landen_nicht_geschrieben("welle_id fehlt")
    try:
        huellen, abgeschnitten = spuren_backend.laeufe_der_welle(welle_id)
    except spuren_backend.SpurenBackendFehler as exc:
        return _landen_nicht_geschrieben(
            "Spuren-Backend: %s" % pruefvorgang_zaehler.eine_zeile(exc))
    if abgeschnitten:
        return _landen_nicht_geschrieben(
            "Abfrage am Limit abgeschnitten — Ziel-Huelle ungewiss")
    ziel, modelle = _bauer_wahl(huellen)
    if ziel is None:
        return _landen_nicht_geschrieben(
            "%s in der Welle %s — Tracing aus oder noch keine Bau-Laeufe"
            % (GRUND_KEINE_BAU_HUELLE, welle_id))
    if not modelle:
        # Dieselbe Regel wie `_audit_werte` (:543-548): eine Bau-Huelle ohne
        # bestimmbares Modell bekommt KEINEN Wert (nicht 0/1) — sonst waere die
        # Zuordnung "welcher Bauer" geraten. Laut mit Grund, Rueckgabe nicht gesendet.
        return _landen_nicht_geschrieben(
            "kein Bau-Modell bestimmbar an Huelle %s" % _huellen_id(ziel))
    kommentar = "Ticket %s, %s, %.1f s" % (ticket_nr, testanzahl_text(testanzahl), dauer_s)
    if len(modelle) > 1:
        kommentar += ", %s" % MEHRERE_BAUER
    versuch = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    try:
        spuren_backend.score_haengen(
            ziel, name=LANDEN_TESTS_NAME, wert=1 if gruen else 0, datentyp="BOOLEAN",
            score_id="%s-landen-%s" % (welle_id, versuch), kommentar=kommentar)
    except spuren_backend.SpurenBackendFehler as exc:
        return _landen_nicht_geschrieben(
            "Schreibfehler: %s" % pruefvorgang_zaehler.eine_zeile(exc))
    sys.stdout.write("[landen] landen_tests_gruen=%d geschrieben: %s (Huelle %s)\n"
                     % (1 if gruen else 0, kommentar, _huellen_id(ziel)))
    return True, ""


def pr_zu_ticket(pr_nr, ordner=None):
    """Ticket-Nummer (Text) zu einem PR ueber seinen Kopf-Zweig `ticket/<nr>-...`.
    Rueckgabe (nummer, "") oder (None, Grund). Der gh-Weg ist die eine Naht
    `welle_merge._gh_json` (KS_GH_BIN, Zeitgrenze, Fehler als Grund statt Abbruch).
    Genutzt von W2-E1 (`nachlese`); W2-E2 nimmt `pr_landung`."""
    import welle_merge as wm
    daten, grund = wm._gh_json(["pr", "view", str(pr_nr), "--json", "headRefName"],
                               str(ordner or Path(__file__).resolve().parent))
    if daten is None:
        return None, grund
    zweig = daten.get("headRefName") if isinstance(daten, dict) else None
    if not isinstance(zweig, str):
        return None, "gh pr view: Antwort ohne headRefName"
    treffer = re.fullmatch(re.escape(TICKET_ZWEIG_PRAEFIX) + r"(\d+)-.+", zweig)
    if treffer is None:
        return None, "Zweig %s" % zweig
    return treffer.group(1), ""


def _utc_zeit(text) -> datetime | None:
    """gh-Zeitstempel (ISO 8601, `Z`) als UTC-datetime; None = fehlt, unlesbar, ohne Zone."""
    if not isinstance(text, str):
        return None
    try:
        zeit = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return zeit.astimezone(timezone.utc) if zeit.tzinfo else None


def pr_landung(pr_nr, ordner=None):
    """W2-E2: Ticket und Landungs-Fenster zu einem gemergten PR. Rueckgabe
    (ticket_nr, merged_at, vorgaenger_merged_at, "") oder (None, None, None, Grund).
    Zeiten als UTC-datetime; `vorgaenger_merged_at` = spaetestes `mergedAt` eines anderen
    gemergten PR desselben Kopf-Zweigs vor dem von PR #N (None = keiner). Nur lesende
    gh-Befehle ueber die Naht `welle_merge._gh_json`."""
    import welle_merge as wm
    cwd = str(ordner or Path(__file__).resolve().parent)

    def ohne(grund):
        return None, None, None, grund

    daten, grund = wm._gh_json(["pr", "view", str(pr_nr), "--json", "headRefName,mergedAt"], cwd)
    if daten is None:
        return ohne(grund)
    zweig = daten.get("headRefName") if isinstance(daten, dict) else None
    if not isinstance(zweig, str):
        return ohne("gh pr view: Antwort ohne headRefName")
    treffer = re.fullmatch(re.escape(TICKET_ZWEIG_PRAEFIX) + r"(\d+)-.+", zweig)
    if treffer is None:
        return ohne("Zweig %s" % zweig)
    if not daten.get("mergedAt"):
        return ohne("PR nicht gemergt")
    gelandet = _utc_zeit(daten["mergedAt"])
    if gelandet is None:
        return ohne("gh pr view: mergedAt unlesbar")
    liste, grund = wm._gh_json(["pr", "list", "--head", zweig, "--state", "merged", "--json",
                                "number,mergedAt", "--limit", str(PR_ZWEIG_LIMIT)], cwd)
    if liste is None:
        return ohne(grund)
    if not isinstance(liste, list):
        return ohne("gh pr list: Antwort ist keine Liste")
    if len(liste) >= PR_ZWEIG_LIMIT:
        return ohne("Liste voll (%d gemergte PRs auf %s)" % (len(liste), zweig))
    frueher = []
    for eintrag in liste:
        zeit = _utc_zeit(eintrag.get("mergedAt")) if isinstance(eintrag, dict) else None
        if zeit is None:
            return ohne("gh pr list: Eintrag ohne lesbares mergedAt")
        if zeit < gelandet:
            frueher.append(zeit)
    return treffer.group(1), gelandet, max(frueher, default=None), ""


@dataclass
class NachleseErgebnis:
    """Ergebnis von `nachlese` (W2-E1). `fehler` = laute Einzelfehler an den Grenzen gh/Langfuse
    (die uebrigen Laeufe laufen weiter; beeinflussen den Exit). `warnungen` = Hinweise ohne Fehler
    (z. B. volle Lauf-Liste), beeinflussen den Exit nicht."""

    gelesen: int = 0
    """Merge-Laeufe, deren Job-Ergebnis per `gh run view` gelesen wurde (nur Laeufe ohne Wert)."""
    vorhanden: int = 0
    """Merge-Laeufe, deren `merge_tests_gruen` schon geschrieben ist (kein `gh run view`)."""
    gemerkt: int = 0
    """W8-E1: Laeufe mit Merker (Job-Urteil + Ticket bekannt): kein `gh run view`/`gh pr view`."""
    geschrieben: int = 0
    gruen: int = 0
    rot: int = 0
    mehrere_prs: int = 0
    ohne_versuch: int = 0
    """Lauf ohne `attempt` in der gh-Antwort: Ziel-Kennung ungewiss → kein Wert."""
    kein_ticket: int = 0
    ohne_ergebnis: int = 0
    ohne_pr: int = 0
    ohne_titel: int = 0
    """Lauf ohne `displayTitle`: PR-Zahl ungewiss → kein Wert."""
    ohne_huelle: int = 0
    """Ticket ohne Bau-Huelle oder Bau-Huelle ohne bestimmbares Modell (kein Ziel fuer den Wert)."""
    fehler: list = field(default_factory=list)
    warnungen: list = field(default_factory=list)

    def zeile(self) -> str:
        return ("Nachlese Merge-Tests: gelesen %d · schon vorhanden %d · aus Merker %d · "
                "neu geschrieben %d "
                "(gruen %d / rot %d) · uebersprungen: mehrere PRs %d, kein Ticket-Zweig %d, "
                "Job ohne Ergebnis %d, ohne PR-Nummer %d, ohne Lauf-Titel %d, "
                "ohne Bau-Huelle/Modell %d, ohne Versuchs-Nr. %d · Warnungen %d · Fehler %d"
                % (self.gelesen, self.vorhanden, self.gemerkt, self.geschrieben, self.gruen, self.rot,
                   self.mehrere_prs, self.kein_ticket, self.ohne_ergebnis, self.ohne_pr,
                   self.ohne_titel, self.ohne_huelle, self.ohne_versuch, len(self.warnungen), len(self.fehler)))


_PR_LISTE = re.compile(r"\b(?:checking|merged)\s+(#\d+(?:\s*(?:,|\+|and)\s*#\d+)*)")
_BATCH_ANHANG = re.compile(r"\(\+\d+ more\)|\btogether on\b")


def _lauf_prs(titel) -> tuple:
    """(PR-Nummern, Batch) aus dem Lauf-Titel (`displayTitle`) eines Merge-Warteschlangen-Laufs.

    Echte Formen (gh, 2026-11-11): `merge queue: merged #1181: ...` (ein PR),
    `merge queue: checking #1699 + #1667 together on main (03d75dc)` und
    `merge queue: merged #1718, #1719: Ticket #1344: ... (+1 more)`. Nur die Liste direkt nach
    `checking`/`merged` zaehlt (Titel-Text wie `Ticket #1344` ist keine PR-Nummer). Batch =
    mehr als eine Nummer oder ein `(+N more)`-Anhang oder `together on`. Der Kopf-Commit taugt
    nicht: er nennt bei Batches nur den letzten PR (`Merge of #<letzter>`)."""
    text = str(titel or "")
    treffer = _PR_LISTE.search(text)
    if treffer is None:
        return [], False
    nummern: list = []
    for n in re.findall(r"#(\d+)", treffer.group(1)):
        if int(n) not in nummern:
            nummern.append(int(n))
    return nummern, len(nummern) > 1 or _BATCH_ANHANG.search(text) is not None


def _nachlese_ziel(welle_id: str) -> tuple:
    """(Ziel-Huelle | None, Modelle, Grund) wie bei `landen_tests_gruen`; Grund "" = nur keine
    Bau-Huelle/kein Modell (ehrlicher Normalfall), sonst ein Lese-Fehler."""
    try:
        huellen, abgeschnitten = spuren_backend.laeufe_der_welle(welle_id)
    except spuren_backend.SpurenBackendFehler as exc:
        return None, [], "Spuren-Backend: %s" % pruefvorgang_zaehler.eine_zeile(exc)
    if abgeschnitten:
        return None, [], "Abfrage abgeschnitten, Ziel-Huelle ungewiss"
    ziel, modelle = _bauer_wahl(huellen)
    return ziel, modelle, ""


_MERGE_KENNUNG = re.compile(r"ticket-\d+-merge-(\d+)-(\d+)")


def _bekannte_merge_laeufe(jetzt=None) -> set:
    """Paare (Lauf-ID als Text, Versuch als Zahl), fuer die `merge_tests_gruen` schon geschrieben ist.

    Lese-Weg (live geprueft 2026-11-11, nur lesend): `v2/metrics`, `view: scores-boolean`, Dimension
    `id` (die feste Score-Kennung `ticket-<nr>-merge-<run_id>-<attempt>`), Filter `name = merge_tests_gruen`,
    Metrik `count`, Zeitfenster `NACHLESE_TAGE` + 1 Tag Reserve zurueck bis jetzt +
    `METRICS_NACHLAUF_TAGE` (der Score entsteht nach dem Lauf, ist also nie aelter als sein Lauf).
    Die Abfrage ist zeitlich begrenzt (`fromTimestamp` = jetzt − `NACHLESE_TAGE` − 1 Tag; live belegt
    2026-11-12: gleiche Abfrage mit 15/1/0,1 Tagen Fenster lieferte 21/16/5 Zeilen). Rechnung:
    ≈ 36 Merge-Laeufe/Tag (254 in 7 Tagen) → hoechstens ~290 Zeilen im 8-Tage-Fenster, weit unter 1000.
    `row_limit` = `FUND_ABFRAGE_ROW_LIMIT` (1000, geerbte Langfuse-Grenze); wird es erreicht, ist die
    Menge evtl. unvollstaendig → Fehler (kein Teil-Ergebnis: sonst wuerden Laeufe doppelt gelesen und
    ueberschrieben, still). Wirft `SpurenBackendFehler`, der Aufrufer schreibt dann nichts."""
    bis = (jetzt or datetime.now(timezone.utc)) + timedelta(days=spuren_backend.METRICS_NACHLAUF_TAGE)
    von = bis - timedelta(days=NACHLESE_TAGE + 1 + spuren_backend.METRICS_NACHLAUF_TAGE)
    abfrage = {
        "view": "scores-boolean",
        "dimensions": [{"field": "id"}],
        "metrics": [{"measure": "count", "aggregation": "count"}],
        "filters": [{"column": "name", "operator": "=", "type": "string",
                     "value": MERGE_TESTS_NAME}],
        "fromTimestamp": von.isoformat(), "toTimestamp": bis.isoformat(),
        "orderBy": [{"field": "count_count", "direction": "desc"}],
        "config": {"row_limit": FUND_ABFRAGE_ROW_LIMIT},
    }
    antwort = spuren_backend._anfrage(
        "GET", "/api/public/v2/metrics", {"query": json.dumps(abfrage)})
    zeilen = antwort.get("data") if isinstance(antwort, dict) else None
    if not isinstance(zeilen, list):
        raise spuren_backend.SpurenBackendFehler(
            "Langfuse v2/metrics (scores-boolean): Antwort ohne `data`-Liste")
    if len(zeilen) >= FUND_ABFRAGE_ROW_LIMIT:
        raise spuren_backend.SpurenBackendFehler(
            "Langfuse v2/metrics: row_limit %d erreicht — bekannte Merge-Werte evtl. abgeschnitten"
            % FUND_ABFRAGE_ROW_LIMIT)
    bekannt: set = set()
    for z in zeilen:
        treffer = _MERGE_KENNUNG.fullmatch(str(z.get("id") if isinstance(z, dict) else ""))
        if treffer:
            bekannt.add((treffer.group(1), int(treffer.group(2))))
    return bekannt


#: W8-E1: Merker-Datei (Ort `%LOCALAPPDATA%/ks-bau/`, siehe `ablage_zustand`). WERT: Dateiname
#: (Arbeitsname aus dem Plan) · QUELLE: Plan „Werte und Grenzen“ · KONSEQUENZ: eine Datei je
#: Maschine, gemeinsam fuer alle Ticket-Ordner. Lebensdauer eines Merkers = `NACHLESE_TAGE`.
MERKER_DATEI = "nachlese_merker.json"


def _merker_schluessel(lauf_id, versuch) -> str:
    return "%s-%d" % (lauf_id, versuch)


def _merker_lesen(jetzt_ts: float) -> dict:
    """{schluessel: (urteil, ticket | None)} der noch gueltigen Merker; kaputtes/fehlendes = leer."""
    import ablage_zustand
    grenze = jetzt_ts - NACHLESE_TAGE * 86400
    aus: dict = {}
    for schluessel, e in ablage_zustand.lies(MERKER_DATEI).items():
        if not isinstance(e, dict) or e.get("urteil") not in ("success", "failure"):
            continue
        ticket = e.get("ticket")
        if ticket is not None and not (isinstance(ticket, str) and ticket.isdigit()):
            continue
        t = e.get("t")
        if isinstance(t, bool) or not isinstance(t, (int, float)) or t < grenze:
            continue
        aus[str(schluessel)] = (e["urteil"], ticket)
    return aus


def _merker_speichern(neue: dict, jetzt_ts: float) -> None:
    """Neue Merker unter dem Schloss dazuschreiben, abgelaufene entfernen. Fehler: eine
    Meldezeile (in `ablage_zustand`), die Nachlese laeuft ohne Merker mit gleichem Ergebnis."""
    if not neue:
        return
    import ablage_zustand
    grenze = jetzt_ts - NACHLESE_TAGE * 86400

    def zusammen(alt: dict) -> dict:
        stand = {k: v for k, v in alt.items()
                 if isinstance(v, dict) and isinstance(v.get("t"), (int, float))
                 and not isinstance(v.get("t"), bool) and v["t"] >= grenze}
        stand.update(neue)
        return stand
    ablage_zustand.aendere(MERKER_DATEI, zusammen)


def nachlese(ordner=None, jetzt=None) -> NachleseErgebnis:
    """W2-E1: `merge_tests_gruen` (BOOLEAN) fuer die Merge-Warteschlangen-Laeufe von `ks-tests`.

    Ablauf (billig zuerst): (1) bekannte Werte lesen (`_bekannte_merge_laeufe`; scheitert das:
    laute Fehlerzeile, NICHTS wird gelesen oder geschrieben, kein Rueckfall auf „alles lesen“) →
    (2) `gh run list --workflow ks-tests-pc.yml --created ">=<heute − NACHLESE_TAGE>" --limit
    NACHLESE_LISTE_MAX` (nur lesend; genau diese Zahl Laeufe = Warnung „Liste voll“) → je Lauf:
    Zweig `mergify/merge-queue/*` + `status == completed` → Titel (`_lauf_prs`, ohne gh: kein Titel /
    keine PR-Nummer / mehrere PRs = kein Wert, gezaehlt) → Lauf-ID schon bekannt = uebersprungen
    (`vorhanden`; bekannt ist das Paar Lauf-ID + Versuch `attempt`, jeder Versuch ein eigener Wert, der
    Bericht (W3) nimmt je Lauf den juengsten) → erst jetzt `gh run view <id> --attempt <n> --json jobs` (Job `ks-tests`: success → 1, failure → 0,
    sonst kein Wert) → PR → Ticket (`pr_zu_ticket`) → Ziel = juengste Bau-Huelle der Welle
    `ticket-<nr>` (`_bauer_wahl`) → schreiben, Kennung `ticket-<nr>-merge-<run_id>-<attempt>`. Nur ein Lauf mit
    GENAU einem PR bekommt einen Wert (`batch_size: 5` in `.mergify.yml:36`; der Kopf-Commit nennt bei
    Batches nur den letzten PR). Keine Obergrenze fuer `gh run view`: der Aufwand folgt der Zahl NEUER
    Laeufe (Konstanten `NACHLESE_TAGE`/`NACHLESE_LISTE_MAX`). Nicht abgeschlossene Laeufe werden
    uebersprungen (kein Warten, der naechste Aufruf holt sie). gh-/Langfuse-Fehler stehen in `fehler`,
    Hinweise in `warnungen`; der Aufrufer meldet beide laut."""
    import welle_merge as wm
    cwd = str(ordner or Path(__file__).resolve().parent)
    ergebnis = NachleseErgebnis()
    try:
        bekannt = _bekannte_merge_laeufe(jetzt)
    except spuren_backend.SpurenBackendFehler as exc:
        ergebnis.fehler.append("bekannte merge_tests_gruen-Werte nicht lesbar, nichts geschrieben: %s"
                               % pruefvorgang_zaehler.eine_zeile(exc))
        return ergebnis
    ab = ((jetzt or datetime.now(timezone.utc)) - timedelta(days=NACHLESE_TAGE)).strftime("%Y-%m-%d")
    laeufe, grund = wm._gh_json(
        ["run", "list", "--workflow", MERGE_WORKFLOW, "--created", ">=" + ab,
         "--limit", str(NACHLESE_LISTE_MAX), "--json",
         "databaseId,attempt,headBranch,headSha,displayTitle,conclusion,status"], cwd)
    if not isinstance(laeufe, list):
        ergebnis.fehler.append(grund or "gh run list: Antwort keine Liste")
        return ergebnis
    if len(laeufe) >= NACHLESE_LISTE_MAX:
        ergebnis.warnungen.append(
            "Liste voll: gh lieferte %d Laeufe (NACHLESE_LISTE_MAX), das Zeitfenster ab %s ist evtl. "
            "nicht abgedeckt - die aeltesten Laeufe koennen fehlen" % (len(laeufe), ab))
    pr_ticket: dict = {}
    ziele: dict = {}
    merker_zeit = (jetzt or datetime.now(timezone.utc)).timestamp()
    merker = _merker_lesen(merker_zeit)
    neue_merker: dict = {}
    fertige =[l for l in laeufe if isinstance(l, dict)
               and str(l.get("headBranch") or "").startswith(MERGE_ZWEIG_PRAEFIX)
               and l.get("status") == "completed"]
    for lauf in fertige:
        lauf_id = lauf.get("databaseId")
        titel = lauf.get("displayTitle")
        if not isinstance(titel, str) or not titel.strip():
            ergebnis.ohne_titel += 1         # PR-Zahl ungewiss → kein Wert
            continue
        nummern, batch = _lauf_prs(titel)
        if not nummern:
            ergebnis.ohne_pr += 1
            continue
        if batch:
            ergebnis.mehrere_prs += 1
            continue
        versuch = lauf.get("attempt")
        if isinstance(versuch, bool) or not isinstance(versuch, int) or versuch < 1:
            ergebnis.ohne_versuch += 1       # Versuchs-Nr. fehlt → Ziel-Kennung ungewiss → kein Wert
            continue
        if (str(lauf_id), versuch) in bekannt:
            ergebnis.vorhanden += 1
            continue
        pr = nummern[0]
        vormerk = None
        gemerkt = merker.get(_merker_schluessel(lauf_id, versuch))
        if gemerkt is not None:
            # W8-E1: Tatsachen eines abgeschlossenen Laufs stehen fest - kein gh-Start.
            ergebnis.gemerkt += 1
            urteil, ticket = gemerkt
            if ticket is None:
                ergebnis.kein_ticket += 1
                continue
        else:
            ergebnis.gelesen += 1
            jobs, grund = wm._gh_json(["run", "view", str(lauf_id), "--attempt", str(versuch),
                                       "--json", "jobs"], cwd)
            if jobs is None:
                ergebnis.fehler.append("Lauf %s (Versuch %d): %s" % (lauf_id, versuch, grund))
                continue
            liste = jobs.get("jobs") if isinstance(jobs, dict) else None
            urteil = next((j.get("conclusion") for j in (liste or [])
                           if isinstance(j, dict) and j.get("name") == MERGE_JOB), None)
            if urteil not in ("success", "failure"):
                ergebnis.ohne_ergebnis += 1      # kein Job-Urteil: nie gemerkt
                continue
            if pr not in pr_ticket:
                pr_ticket[pr] = pr_zu_ticket(pr, cwd)
            ticket, grund = pr_ticket[pr]
            if ticket is None:
                if grund.startswith("Zweig "):
                    ergebnis.kein_ticket += 1
                    neue_merker[_merker_schluessel(lauf_id, versuch)] = {
                        "urteil": urteil, "ticket": None, "t": merker_zeit}
                else:
                    ergebnis.fehler.append("Lauf %s: PR #%d nicht abbildbar (%s)"
                                           % (lauf_id, pr, pruefvorgang_zaehler.eine_zeile(grund)))
                continue
            vormerk = {"urteil": urteil, "ticket": ticket, "t": merker_zeit}
        welle_id = "ticket-%s" % ticket
        if welle_id not in ziele:
            ziele[welle_id] = _nachlese_ziel(welle_id)
        ziel, modelle, ziel_grund = ziele[welle_id]
        if ziel_grund:
            ergebnis.fehler.append("Lauf %s (%s): %s" % (lauf_id, welle_id, ziel_grund))
            continue
        if ziel is None or not modelle:
            # Merker erst, wenn die Bau-Huelle ueber Langfuse geklaert ist (kein Merker bei Ziel-Fehler)
            if vormerk is not None:
                neue_merker[_merker_schluessel(lauf_id, versuch)] = vormerk
            ergebnis.ohne_huelle += 1
            continue
        kommentar = "Merge-Lauf %s, Versuch %d, PR #%d" % (lauf_id, versuch, pr)
        if len(modelle) > 1:
            kommentar += ", %s" % MEHRERE_BAUER
        gruen = urteil == "success"
        try:
            spuren_backend.score_haengen(
                ziel, name=MERGE_TESTS_NAME, wert=1 if gruen else 0, datentyp="BOOLEAN",
                score_id="%s-merge-%s-%d" % (welle_id, lauf_id, versuch), kommentar=kommentar)
        except spuren_backend.SpurenBackendFehler as exc:
            ergebnis.fehler.append("Lauf %s (%s): Schreibfehler %s"
                                   % (lauf_id, welle_id, pruefvorgang_zaehler.eine_zeile(exc)))
            continue
        # Merker erst nach erfolgreichem Schreiben (Fehler hinterlaesst keinen Merker)
        if vormerk is not None:
            neue_merker[_merker_schluessel(lauf_id, versuch)] = vormerk
        ergebnis.geschrieben += 1
        if gruen:
            ergebnis.gruen += 1
        else:
            ergebnis.rot += 1
    _merker_speichern(neue_merker, merker_zeit)
    return ergebnis


def _pruefung_arg(text: str) -> str:
    text = text.strip()
    if len(text) != 12:
        raise argparse.ArgumentTypeError("Pruef-Kennung muss 12 Zeichen haben (bekommen: %d)"
                                         % len(text))
    return text


def _welle_arg(text: str) -> str:
    text = text.strip()
    if not text:
        raise argparse.ArgumentTypeError("welle_id darf nicht leer sein")
    return text


def _urteil_arg(text: str) -> str:
    """`bestätigt` mit Umlaut ist dasselbe wie `bestaetigt`."""
    return text.strip().lower().replace("ä", "ae")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="langfuse_bewertung.py",
        description="Bewertungs-Werte an Langfuse-Huellen haengen (W-LANGFUSE-BEWERTUNG-1).")
    unter = p.add_subparsers(dest="befehl", required=True)
    f = unter.add_parser(
        "fund", help="Router-Urteil ueber einen Pruefer-Lauf als `fund_bestaetigt` schreiben",
        description="Haengt `fund_bestaetigt` (bestaetigt=1, verworfen=0) an die Huelle des "
                    "Pruefer-Laufs (Pruefung + Platz, hoechster Versuch). Wiederholung "
                    "ersetzt den Wert (feste Kennung).")
    f.add_argument("--pruefung", required=True, type=_pruefung_arg,
                   help="pruefung_id (12 Zeichen, steht im Gegencheck-Log)")
    f.add_argument("--platz", required=True, type=int, choices=PLAETZE,
                   help="pruef_platz des Pruefers (0 oder 1)")
    f.add_argument("--urteil", required=True, type=_urteil_arg, choices=sorted(URTEIL_WERTE),
                   help="bestaetigt, auch mit Umlaut (Triage A/B) oder verworfen (Triage D)")
    f.add_argument("--grund", default="", help="optionaler Kommentar zum Urteil")
    paar = unter.add_parser("paar_signal", help="GO neben bestaetigtem NO-GO als uebersehen vermerken")
    paar.add_argument("--pruefung", required=True, type=_pruefung_arg,
                      help="pruefung_id (12 Zeichen)")
    ziehung = unter.add_parser("stichprobe", help="20 saubere GO-Faelle ziehen (JSON-Liste)")
    ziehung.add_argument("--datei", required=True, help="Zielpfad der Ziehungs-Liste")
    for name, urteile in (("go_vermerk", ("stimmte", "uebersehen", "unentscheidbar")),
                          ("go_sichtung", ("bestaetigt", "verworfen", "unentscheidbar"))):
        g = unter.add_parser(name, help="GO-Nachpruefung bzw. Router-Sichtung vermerken")
        g.add_argument("--pruefung", type=_pruefung_arg, required=name == "go_vermerk")
        g.add_argument("--platz", type=int, choices=PLAETZE, required=name == "go_vermerk")
        g.add_argument("--urteil", choices=urteile, required=name == "go_vermerk")
        g.add_argument("--antwort", default="", help="Antworttext; BELEG: und EINWAND: werden Kommentar")
        g.add_argument("--versuch", type=int,
                       help="pruef_versuch aus Ziehungs-Liste; bei mehreren GO-Versuchen Pflicht")
        if name == "go_sichtung":
            g.add_argument("--offen", action="store_true", help="ungesichtete Hinweise mit Belegen")
    w = unter.add_parser(
        "welle",
        help="drei Wellen-Werte aus den vorhandenen Pruef-Urteilen schreiben",
        description="Rechnet `urteil_stimmt_mit_zweitpruefer` je Pruefung an beide "
                    "Pruefer-Huellen, `audit_go_runde1` je Bau-Lauf und `audit_runden` "
                    "an die juengste Bau-Huelle. Feste Kennungen: Wiederholung "
                    "ersetzt statt zu verdoppeln. Kein Wert, wo eine Quelle fehlt.")
    w.add_argument("--welle-id", required=True, type=_welle_arg,
                   help="welle_id der Huellen (steht im Welle-Namen)")
    w.add_argument("--bau-modell", action="append", nargs="+", default=None,
                   metavar="NAME",
                   help="belegtes Bau-Modell zusaetzlich zu den Huellen-Merkmalen "
                        "(mehrfach oder mehrere Namen moeglich)")
    unter.add_parser(
        "nachlese",
        help="Merge-Warteschlangen-Ergebnis von ks-tests als `merge_tests_gruen` schreiben",
        description="Liest per gh die abgeschlossenen Laeufe von ks-tests-pc.yml auf "
                    "mergify/merge-queue/* der letzten %d Tage und haengt `merge_tests_gruen` "
                    "(success=1, failure=0) an die Bau-Huelle des Tickets, wenn der Lauf-Titel "
                    "genau einen PR nennt. Laeufe mit schon geschriebenem Wert (Lauf + Versuch) werden "
                    "uebersprungen (ohne `gh run view`); der Aufwand folgt der Zahl neuer Laeufe. "
                    "Feste Kennung je Lauf. Endet mit einer Zaehlzeile." % NACHLESE_TAGE)
    return p


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    import worker_tafel     # schon fuer den Auftrags-Ort genutzt; traegt dessen WorkerFehler

    try:
        if args.befehl == "stichprobe":
            print("\n".join(stichprobe(args.datei)))
            return 0
        if args.befehl in ("go_vermerk", "go_sichtung"):
            if args.befehl == "go_sichtung" and args.offen:
                if any(x is not None for x in (args.pruefung, args.platz, args.urteil, args.versuch)) or args.antwort:
                    _parser().error("--offen darf keine Vermerk-Argumente tragen")
                print("\n".join(go_sichtung_offen()) or "keine offenen Hinweise")
            else:
                if any(x is None for x in (args.pruefung, args.platz, args.urteil)):
                    _parser().error("--pruefung, --platz und --urteil sind erforderlich")
                print(go_vermerk(args.pruefung, args.platz, args.urteil, args.antwort,
                                 sichtung=args.befehl == "go_sichtung", versuch=args.versuch))
            return 0
        if args.befehl == "paar_signal":
            print(paar_signal(args.pruefung))
            return 0
        if args.befehl == "nachlese":
            ergebnis = nachlese()
            print(ergebnis.zeile())
            for warnung in ergebnis.warnungen:
                sys.stderr.write("[langfuse_bewertung] Warnung: %s\n" % warnung)
            for fehler in ergebnis.fehler:
                sys.stderr.write("[langfuse_bewertung] Fehler: %s\n" % fehler)
            return 1 if ergebnis.fehler else 0
        if args.befehl == "welle":
            bau_modelle = None
            if args.bau_modell:
                bau_modelle = [name for gruppe in args.bau_modell
                               for name in gruppe]
            ergebnis = werte_fuer_welle(args.welle_id,
                                        bau_modelle=bau_modelle)
            for zeile in ergebnis.textzeilen():
                print(zeile)
            for fehler in ergebnis.fehler:
                sys.stderr.write("[langfuse_bewertung] Fehler: %s\n" % fehler)
            for ausfall in ergebnis.ausfaelle:
                sys.stderr.write("[langfuse_bewertung] Ausfall: %s\n" % ausfall)
            return 1 if (ergebnis.fehler or ergebnis.ausfaelle) else 0
        zeile = fund(args.pruefung, args.platz, args.urteil, args.grund)
    except (spuren_backend.SpurenBackendFehler, worker_tafel.WorkerFehler) as exc:
        sys.stderr.write("[langfuse_bewertung] Fehler: %s\n" % exc)
        return 1
    print(zeile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
