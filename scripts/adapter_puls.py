#!/usr/bin/env python3
"""adapter_puls — Zustand eines LAUFENDEN Fremd-Laufs (SYS-NEUTRAL, W-NEU-ADAPTER-ZUSTAND-1).

Reine Stdlib. Dies ist die EINE Bau-Funktion fuer "Wie geht es dem laufenden
Fremd-Prozess?" (Ein-Werkzeug-Prinzip): der Adapter und alle Aufrufer benutzen
dieses Modul, niemand baut eine zweite Variante.

Warum es das gibt (Hans-Ebene): Der Adapter wusste ueber ein laufendes fremdes
Programm genau eine Sache — dass es lebt. Er konnte deshalb nur eine Stoppuhr
stellen (600 s). Im belegten Vorfall stand der echte Grund ("Kontingent
erschoepft") nach ~13 s im Log des Fremd-CLI, der Aufrufer wartete trotzdem
blind bis zur Stoppuhr und warf den Grund danach weg. Dieses Modul liest die
Ausgabe mit, WAEHREND sie entsteht, und leitet daraus einen Zustand ab.

Drei Riegel, alle ZUSTANDS-basiert (kein Riegel liest die Gesamt-Laufzeit —
Zeit allein ist niemals ein Fehler, Massstab §2.2 / Hans-Klaerung K4):

  1. Signal      — eine Zeile trifft SIGNALE. Klasse `bleibend` -> sofortiger
                   Treffer. Klasse `transient` -> NUR zaehlen (D2).
  2. Wiederholung— dieselbe normalisierte Signatur haeuft sich OHNE Fortschritt
                   dazwischen INNERHALB EINES ZEITFENSTERS -> `kreist`. Zwei
                   Obergrenzen mit je eigenem Fenster, siehe unten (A1).
                   Kreisen ist eine DICHTE, keine Menge: "4x dieselbe Zeile" ist
                   ohne Zeitbezug dieselbe Aussage, ob sie in 20 Sekunden oder
                   in 2 Stunden passiert — und das ist die falsche Groesse. Ein
                   gesundes Werkzeug, das alle 30 s "still working..." schreibt,
                   wurde davon nach 2 Minuten abgeschossen (Massstab §6.2: "Ein
                   langer, gesunder Lauf wird nicht abgebrochen, nur weil er
                   lange dauert"). Perfide: genau dieser Heartbeat schuetzt den
                   Lauf vor dem Stille-Riegel — und lieferte ihn dadurch dem
                   Wiederholungs-Riegel aus. Die Fenster loesen das.
  3. Stille      — kein einziges Byte auf BEIDEN Stroemen seit STILLE_MAX.

Rueckgabe-Vertrag (D5, Hans-Entscheid 2026-07-25): `pruefe()` liefert KEINEN
Exit-Code, sondern `None` oder ein `Treffer`-Objekt mit `grund_code`,
`belegzeile` und `klasse`. Wer daraus welchen Exit macht, entscheidet der
Adapter — und er macht KEINEN neuen.

Herkunft der drei Zaehl-Felder: `bytes_stdout` / `bytes_stderr` /
`last_activity_at` sind dem archivierten Zustands-Report nachgebildet
(Archiv-Skript `backend_adapter.py:2288-2290` — dort heissen die beiden
Byte-Felder `stream_bytes_stdout` / `stream_bytes_stderr`, das Zeit-Feld
woertlich `last_activity_at`). Uebernommen ist ausschliesslich die Benennung,
damit ein spaeterer Leser die Herkunft erkennt — KEINE Zeile Mechanik, keine
Job-Registry, keine Persistenz ueber den Lauf hinaus (Massstab §5.1 / §5.2).

Kanal-Lage (gemessen, nicht angenommen — Archiv, Altbaum plan, `temp_reports/panel/messungen/
MESSUNG_logkanal.md`): die Debug-Logs von `opencode --print-logs --log-level
DEBUG` landen vollstaendig auf STDERR (33 Log-Zeilen), stdout traegt nur die
Modell-Antwort (4 Bytes). Der Signal-Riegel arbeitet darum primaer auf stderr;
stdout/`raw_output` bleibt rein.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

for _strom in (sys.stdout, sys.stderr):     # ⚠/§ in Docstrings + CLI-Ausgabe
    if hasattr(_strom, "reconfigure"):      # je Strom: einer kann umgeleitet sein
        _strom.reconfigure(encoding="utf-8")

# --------------------------------------------------------------------------- #
# Schwellen — Wert + Quelle + Konsequenz je Konstante (P0 "keine stillen Limits").
# ALLE sind zusaetzlich Konstruktor-/CLI-Argumente; kein Wert ist fest verdrahtet.
# --------------------------------------------------------------------------- #

# Nur Werkzeuge, deren Antwort-/Protokoll-Trennung gemessen ist. Herkunft der
# Messung: opencode-Pfad in scripts/cli_adapter.py:902-910; agy per Eigenmessung
# Archiv-Memo MEMO_AGY-Faehigkeiten.md M4/M8 (Urteil auf stdout, Tool-Verweigerung auf stderr).
# Erweiterung erst nach eigener Messung (W3 fuer claude noch offen).
# Grenze (SYS-PULS-KANAL-01 W4): ein als Erfolg verpacktes Absage-Bild auf stdout
# ist bei agy ungemessen und von dieser Bedingung nicht abgedeckt.
KANAL_GETRENNT_CLIS = frozenset({"opencode", "agy"})

WIEDERHOLUNG_MAX = 4
"""Wieviele Vorkommen derselben Signatur OHNE Fortschritt dazwischen als `kreist`
gelten — fuer UNBEKANNTE und BLEIBENDE Signaturen.

Wert: 4 · Quelle: ⚠ BAUCH — hergeleitet, nicht gemessen. Der Massstab belegt
"5 Limit-Fehler in 45 s, kein Selbst-Abbruch" (§3b, Mitschnitt
MESSUNG_2026-07-24_gpt56sol_limit.log); 4 liegt bewusst UNTER dem gemessenen
Vorfall, damit er sicher gefangen wird. Dass ausgerechnet 4 richtig ist, ist
NICHT belegt.
Konsequenz zu klein: ein gesundes Werkzeug, das dieselbe Zeile mehrfach
ausgibt, ohne dazwischen etwas Neues zu schreiben, wird faelschlich abgebrochen.
Konsequenz zu gross: ein kreisender Lauf laeuft laenger, bis er endet.
Gilt NUR zusammen mit WIEDERHOLUNG_FENSTER_S — die Menge allein ist ohne
Zeitbezug bedeutungslos.
"""

WIEDERHOLUNG_FENSTER_S = 60.0
"""Zeitfenster in Sekunden, INNERHALB dessen die WIEDERHOLUNG_MAX Vorkommen
auflaufen muessen, damit `kreist` greift — fuer UNBEKANNTE und BLEIBENDE
Signaturen. Vorkommen, die aelter als das Fenster sind, zaehlen nicht mehr.

Wert: 60 s · Quelle: ⚠ BAUCH, aber EMPIRIE-NAH hergeleitet (die einzige
Ausnahme unter den Fenster-Werten). Der gemessene Vorfall (Massstab §3b,
MESSUNG_2026-07-24_gpt56sol_limit.log) hatte 5 Limit-Fehler in 45 s bei
Abstaenden 4,0 / 2,5 / 4,6 / 8,6 s — die ersten 4 Vorkommen liegen dort in
~20 s, also klar innerhalb von 60 s. Dass ausgerechnet 60 die richtige Grenze
ist, ist NICHT gemessen; belegt ist nur, dass der reale Vorfall sicher
hineinfaellt.
Konsequenz zu klein: ein echter Kreisel mit langsamem Takt wird nicht mehr
gefangen und laeuft, bis der Stille-Riegel oder der Aufrufer eingreift.
Konsequenz zu gross: ein gesunder Heartbeat (dieselbe Zeile alle 30 s) haeuft
genug Vorkommen im Fenster an und wird faelschlich abgebrochen — genau der
Fehler, den dieses Fenster behebt. Bei 60 s und 4 Vorkommen passiert das erst
ab einem Takt schneller als 20 s.
"""

WIEDERHOLUNG_TRANSIENT_FENSTER_S = 600.0
"""Dasselbe Zeitfenster fuer TRANSIENTE Signaturen (zu
WIEDERHOLUNG_TRANSIENT_MAX).

Wert: 600 s (10 min) · Quelle: ⚠ BAUCH — rein gegriffen, KEINE Empirie (anders
als die 60 s oben). Bewusst deutlich groesser, damit ein Ueberlast-Retry-Sturm
mit hoher Frequenz noch gefangen wird (20 Fehler alle 5 s = 95 s, liegt drin),
ein gesunder langsamer Retry aber nicht (20 Fehler alle 60 s = 1140 s, im
Fenster liegen nur ~10).
Konsequenz zu klein: der transiente Endloskreis aus Bau-Auflage A1 reisst
wieder auf — ihn faengt nach D1/D2 KEIN anderer Riegel.
Konsequenz zu gross: ein legitimer langsamer Retry-Sturm wird abgebrochen.
"""

WIEDERHOLUNG_TRANSIENT_MAX = 20
"""Dieselbe Grenze fuer TRANSIENTE Signaturen (Ueberlast/Netz/5xx), die per D2
keinen sofortigen Abbruch ausloesen.

Wert: 20 · Quelle: ⚠ BAUCH — rein gegriffen, keine Empirie. Bewusst deutlich
hoeher als WIEDERHOLUNG_MAX, damit ein echter Ueberlast-Retry-Sturm durchgeht.
Konsequenz: DIESER ZAEHLER ERSETZT DIE ZEIT-NOTBREMSE, die D1 abschaltet
(Bau-Auflage A1). Ohne ihn faellt ein Prozess, der ausschliesslich transiente
Fehler endlos wiederholt, durch JEDEN Riegel: Signal nein (transient),
Wiederholung nein (D2 nimmt ihm die Faelle), Stille nein (es fliessen Bytes),
Zeit nein (D1 setzt die Notbremse ab Werk aus). Heute faengt der 600-s-Timeout
diesen Fall — ohne diesen Zaehler nach dem Bau niemand mehr, das waere eine
Regression gegenueber dem Zustand vor der Welle.
Zu klein: ein legitimer langer Retry-Sturm wird abgebrochen.
Zu gross: der Endloskreis dreht laenger, endet aber.
"""

STILLE_MAX = 900.0
"""Sekunden ohne EIN EINZIGES Byte auf BEIDEN Stroemen -> `still`.

Wert: 900 s (15 min) · Quelle: ⚠ BAUCH — keine Empirie zur laengsten gesunden
Denkpause eines Fremd-CLI (Hans-Klaerung K3: die Bench-Daten enthalten keine
Laufzeit-Felder).
Wichtig: das ist eine Grenze auf UNTAETIGKEIT, nicht auf Gesamtdauer (K4). Ein
arbeitender Lauf schreibt Bytes und wird nie getroffen — egal wie lange er
laeuft. Belegte Grenze dieses Riegels: im gemessenen Vorfall redete das
Werkzeug durchgehend (Abstaende 4,0 / 2,5 / 4,6 / 8,6 s), die Stille-Bremse
haette dort NIE ausgeloest. Sie deckt einen anderen Fall (Prozess friert ein).
Zu klein: eine lange Denk-/Upload-Pause wird als Stille missdeutet.
Zu gross: ein eingefrorener Prozess haengt laenger.

⚠ BEKANNTE KONSEQUENZ, ausdruecklich benannt statt still gelassen
(Triage 2026-07-28, Befund gpt-5.6-sol): Ein GESUNDER Lauf, der laenger als
15 Minuten am Stueck rechnet, ohne ein einziges Byte zu schreiben, wird als
`still` abgebrochen. Nachgemessen: bei 900 s kippt `arbeitet` -> `steht`
(ab 450 s) -> `blockiert`. Das beruehrt Hans' Direktive "es gibt Bauten, die
2 h und mehr brauchen" — allerdings nur, wenn das Werkzeug in dieser Zeit
NICHTS ausgibt; die gaengigen CLIs schreiben laufend Log-Zeilen.

BEWUSST NICHT GEBAUT: Untaetigkeit ist der EINZIGE Weg, einen eingefrorenen
Prozess zu erkennen. Ein Riegel, der auch Stille durchlaesst, ist kein Riegel.
Wer einen echten Langdenker faehrt, setzt `--stille-max` pro Aufruf hoch oder
auf 0 (aus) — der Schalter existiert genau dafuer.
"""

ANLAUF_STILLE_MAX = 1800.0
"""Sekunden ohne Byte auf stdout (dem Antwort-Kanal) -> `still`, ANLAUF-Fall
(W-RIEGEL-1, 2026-08-11).

Wert: 1800 s (30 min) · Quelle: Messung 2026-08-11 (PC-129). Das Modell
`fable` liefert erst nach ~1170 s seine erste Ausgabe auf stdout. Zwei Laeufe
starben ZUVOR an der damaligen Reissleine STILLE_MAX=900 s (bei 904,77 s bzw.
902,65 s); die Gegenprobe mit `--stille-max 3600` lief mit returncode 0 durch
(1169,96 s, 1208 Bytes stdout, fertige 60-KB-Datei). 1800 s liegen rund
1,5-fach ueber dem belegten gesunden Fall — bewusst als Anlauf-Floor.

BEGRENZTE BELEGLAGE (laut vermerkt, P0 "keine stillen Limits"): die Messung
stammt aus EINEM Modell (`fable`, n=2+1). Andere Lang-Denker koennen laenger
brauchen; der Wert ist ein empirischer Floor fuer die bekannte
Modell-Familie, keine Obergrenze fuer alle Zeiten.

ABGRENZUNG ZU STILLE_MAX (der entscheidende Unterschied, W-RIEGEL-1 /
SYS-HERKUNFT-01 E4): `pruefe()` waehlt das Budget danach, OB die Modellantwort
schon begonnen hat — seit E4 gemessen an der E1-Kennung `antwort_begonnen`
(gesetzt vom ersten echten model_text-Ereignis ueber `notiere_ereignis`), NICHT
mehr am rohen Byte-Zaehler `bytes_stdout`: `antwort_begonnen == False` -> Anlauf
(dieses Budget); `antwort_begonnen == True` -> Abriss (STILLE_MAX). Ein
ausdruecklich gesetztes `--stille-max` gilt im Anlauf-Fall als
`max(ANLAUF_STILLE_MAX, stille_max)`, damit ein bewusst hochgesetzter Wert nie
kleiner wirkt als vorher.

Konsequenz zu klein: ein Lang-Denker, der laenger als 30 min braucht, bevor er
erstmals Modelltext liefert, wird erneut vorzeitig abgebrochen.
Konsequenz zu gross: ein eingefrorener Prozess, der nie antwortet, haengt
laenger, bevor der Riegel greift (Abriss-Faelle mit begonnener Antwort sind
davon nicht betroffen — sie bleiben bei STILLE_MAX).

WARUM E4 die alte Byte-Achse abloest (der reparierte Fehlalarm): `bytes_stdout`
zaehlt JEDES stdout-Byte, auch ein step_start- oder Werkzeug-Ereignis, das VOR
der ersten Modellantwort kommt (Belegfall
`plan/_runtime/cli_struct_20260901_case1_tool_stdout.jsonl`). Unter der alten
Achse galt so ein Anlauf-Ereignis faelschlich als 'Antwort begonnen' und
halbierte die 1800-s-Frist auf 900 s. Die Kennung `antwort_begonnen` unterscheidet
das ehrlich: nur echter Modelltext schaltet um. Damit entfaellt auch die alte
opencode-Kanal-Voraussetzung ('stdout traegt nur die Antwort') — die Phase haengt
nicht mehr daran, welcher Strom welchen Inhalt traegt, sondern am typisierten
Herkunfts-Ereignis.
"""

STILLE_STEHT_ANTEIL = 0.5
"""Ab welchem Anteil des STILLE-Budgets `zustand()` von `arbeitet` auf `steht`
geht. Das Budget ist phasenabhaengig (Anlauf/Abriss, siehe `_stille_budget`).

Wert: 0,5 (also 450 s im Abriss- bzw. 900 s im Anlauf-Fall bei Standard-Werten)
· Quelle: ⚠ BAUCH.
Konsequenz: rein informativ — `steht` bricht NICHTS ab, es ist die Vorwarnung,
die der aufrufende Prozess mitlesen kann (Massstab §2.4).
"""

PULS_INTERVALL = 2.0
"""Takt in Sekunden, in dem die Puls-Datei geschrieben/gelesen wird.

Wert: 2 s · Quelle: ⚠ BAUCH — keine Messung; gewaehlt als Kompromiss zwischen
"Aufrufer sieht den Zustand zeitnah" und "kein unnoetiger Datei-Verkehr".
Konsequenz zu klein: mehr Schreib-Vorgaenge (billig, eigene Datei ohne Schloss).
Zu gross: der Aufrufer erfaehrt Zustands-Wechsel spaeter.
"""

SIGNATUR_HASH_LEN = 16
"""Laenge der Signatur-Pruefsumme in Hex-Zeichen.

Wert: 16 (64 Bit von SHA-1 ueber die GANZE normalisierte Zeile) · Quelle:
⚠ BAUCH.
Warum gehasht und nicht gekuerzt: eine gekuerzte Zeile laesst zwei
VERSCHIEDENE lange Log-Zeilen, die sich erst spaet unterscheiden, als dieselbe
Signatur erscheinen — der Wiederholungs-Riegel wuerde einen gesunden Lauf
abbrechen. Das ist beim Bau real aufgetreten (Test
`test_gedaechtnis_deckel_bricht_nichts_faelschlich_ab` schlug mit der
Kuerzungs-Fassung fehl). Die Pruefsumme haelt den Speicher konstant klein, OHNE
Zeilen kuenstlich gleichzumachen.
Konsequenz: bei 64 Bit ist eine zufaellige Kollision praktisch ausgeschlossen;
eine Kollision wuerde den Wiederholungs-Zaehler zweier Zeilen vermischen.
"""

GESEHEN_MAX = 50000
"""Obergrenze der gemerkten Signaturen; darueber wird das Gedaechtnis geleert.

Wert: 50000 (~1 MB, da nur Pruefsummen gespeichert werden) · Quelle: ⚠ BAUCH.
Warum es das braucht: der Wiederholungs-Riegel merkt sich jede je gesehene
Signatur. Ein gesunder Vier-Stunden-Bau produziert laufend NEUE Zeilen — ohne
Deckel waechst dieses Gedaechtnis unbegrenzt mit.
Konsequenz beim Leeren: alle Signaturen gelten wieder als neu, die Zaehler
starten bei 0. Das verzoegert den Wiederholungs-Riegel hoechstens, es loest ihn
nie faelschlich aus — und es passiert nur, wenn 50000 verschiedene Zeilen kamen,
also nachweislich Fortschritt herrschte.
"""

ZUSTAND_ARBEITET = "arbeitet"
ZUSTAND_STEHT = "steht"
ZUSTAND_BLOCKIERT = "blockiert"

KLASSE_BLEIBEND = "bleibend"
KLASSE_TRANSIENT = "transient"
KLASSE_UNBEKANNT = "unbekannt"

GRUND_KREIST = "kreist"
GRUND_STILL = "still"

# --------------------------------------------------------------------------- #
# SYS-HERKUNFT-01 E1 — der interne HERKUNFTSVERTRAG (gemeinsames Vokabular).
#
# WOZU (Hans-Ebene): Die Waechter zerlegen heute jeden Ausgabe-Happen in Textzeilen
# und raten am WORTLAUT, ob eine Zeile ein Anbieterfehler ist. Eine harmlose Zeile
# mit Fehlerwort (ein Selbsttest, der "error" zitiert) sieht dann aus wie ein
# Absturz. E1 legt das gemeinsame Vokabular an, mit dem der Adapter jeden Happen
# EHRLICH beschriftet, statt zu raten — plus die Kennung `antwort_begonnen`.
#
# E1 baut NUR den Vertrag. Kein Werkzeug wird strukturiert angebunden (kein
# OpenCode `--format json`, kein Claude stream-json, keine agy-Typisierung) — das
# ist E2/E3. Fehlende Herkunft ist `unknown`, NIE geraten (Konzept §4/§5).
# --------------------------------------------------------------------------- #

KIND_ACTIVITY = "activity"
KIND_MODEL_TEXT = "model_text"
KIND_TOOL = "tool"
KIND_PERMISSION = "permission"
KIND_SUBAGENT = "subagent"
KIND_PROVIDER_ERROR = "provider_error"
KIND_LOCAL_ERROR = "local_error"
KIND_UNSTRUKTURIERT = "unstrukturiert"
"""Ausdruecklicher NOTBETRIEB-Typ (Konzept §5/§11): nur so lange ein Werkzeug
keinen beschrifteten Umschlag liefert, darf der alte Textleser (SIGNALE/
Musterlisten) an einem so getypten Ereignis arbeiten. Er laeuft NIE parallel
hinter einem strukturiert angebundenen Werkzeug (E2/E3)."""
KIND_STRUKTURIERT_STDERR = "strukturiert_stderr"
"""Der DEBUG-/PROTOKOLL-Kanal (stderr) eines STRUKTURIERT angebundenen CLIs
(opencode/claude/agy). Bei diesen CLIs kommen ECHTE Fehler als getyptes
stdout-Ereignis (E2/E3 -> Sofort-Stopp); ihr stderr traegt nur Debug-Rauschen und
darf den Signal-/Wiederholungs-Riegel NICHT mehr fuettern. Deshalb steht dieser
Typ in `RIEGEL_STOPP_AUSGESCHLOSSEN`. Er zaehlt nur BYTES (Metrik/Beobachtung),
frischt aber die Stille-Uhr `last_activity_at` NICHT mehr (Haenger-Wurzelfix
2026-09-02): fuer ein strukturiertes CLI zaehlt als 'lebt noch' allein
Antwort-Fortschritt (getypte stdout-Ereignisse ueber `notiere_ereignis`), nicht
das Debug-Rauschen des stderr. Das Wortlisten-Raten bleibt allein dem echten
`unstrukturiert`-Notbetrieb (ein CLI OHNE strukturierte stdout-Anbindung), wo
stderr sehr wohl den Herzschlag traegt."""
KIND_UNKNOWN = "unknown"

SOURCE_MODEL = "model"
SOURCE_TOOL = "tool"
SOURCE_CLI = "cli"
SOURCE_PROVIDER = "provider"
SOURCE_LOCAL = "local"
SOURCE_UNKNOWN = "unknown"

STREAM_STDOUT = "stdout"
STREAM_STDERR = "stderr"

# Getrennte AUSGAENGE (Konzept §5): Modellantwort -> raw_output; alles andere ->
# adapter_puls (Waechter). Werkzeuglaerm wird NICHT zu einer kuenstlichen Textzeile
# fuer die alten Musterlisten zusammengesetzt.
AUSGANG_RAW_OUTPUT = "raw_output"
AUSGANG_ADAPTER_PULS = "adapter_puls"

# SYS-HERKUNFT-01 E4 — TYP-FILTER des Signal-/Wiederholungs-Riegels.
#
# Der Signal-/Wiederholungs-Riegel (`_zeile`, gefuettert ueber `fuettere`) darf
# NUR Notbetriebs-Text beurteilen: den unstrukturierten stderr-/Rohstrom, den
# noch kein Werkzeug beschriftet. Ein getyptes Werkzeug-, Modell-, Berechtigungs-
# oder Subagent-Ereignis (E1-Herkunftsvertrag) traegt seinen eigenen Umschlag —
# sein Inhalt darf NIE ueber die alten Wortlisten einen Anbieter-Stopp ausloesen
# (Konzept §11 / Bauplan E4 §185). `fuettere(strom, chunk, kind=...)` zaehlt einen
# so getypten Happen weiter als AKTIVITAET (Byte + Herzschlag fuer den
# Stille-Riegel), fuehrt ihn aber NICHT in Signal/Wiederholung.
#
# E4-NACHZUG (belegter Produktionspfad, MEMO_Pruefer-Ausfaelle.md:672): der
# Filter griff bisher nur bei kuenstlich gesetztem Typ. Der ECHTE stderr eines
# STRUKTURIERT angebundenen CLIs (opencode/claude/agy) lief in `cli_adapter`
# jedoch ueber `fuettere(name, text)` OHNE `kind` -> Default `unstrukturiert` ->
# doch in den Signal-/Wiederholungs-Riegel. Der Signal-Riegel toetete real einen
# gesunden Lauf an einer opencode-stderr-Zeile, die einen Absage-Wortlaut nur als
# Testdaten trug. Wurzel: bei einem strukturierten CLI kommt der ECHTE Fehler als
# getyptes stdout-Ereignis (E2/E3, Sofort-Stopp); sein stderr ist Debug-Rauschen
# und wird darum als `KIND_STRUKTURIERT_STDERR` gefuettert -> hier ausgeschlossen.
#
# Das ist KEIN zweiter Wortlisten-Pfad hinter den strukturierten CLIs: die
# strukturierte stdout-Naht (opencode/claude/agy) laeuft ueber `notiere_ereignis`
# und beruehrt den Riegel gar nicht; `fuettere` bleibt allein der Notbetrieb.
# Dieser Filter haertet nur den Notbetriebs-Eingang selbst gegen versehentlich
# durchgereichten Werkzeug-/Modellinhalt UND gegen den Debug-stderr strukturierter
# CLIs.
RIEGEL_STOPP_AUSGESCHLOSSEN = frozenset({
    KIND_TOOL, KIND_MODEL_TEXT, KIND_PERMISSION, KIND_SUBAGENT,
    KIND_STRUKTURIERT_STDERR})

UNKNOWN_DIAGNOSE_MAX_BYTES = 2000
"""Bytegenaue Obergrenze des Diagnosebelegs eines unbekannten/beschaedigten
Ereignisses.

Wert: 2000 UTF-8-Bytes · Quelle: **Hans-Entscheid 2026-09-01**
(docs/tech/scripts/10b_cli_adapter.md, Abschnitt „Grenzwerte“, gemessen
2026-09-01): gleiche Groessenordnung wie der bestehende Nachbarwert
`cli_adapter.STDERR_TAIL_MAX = 2000`, aber BYTEGENAU statt in Zeichen; gibt nur
3,7 % des groessten gemessenen Ereignisses (54269 B) frei.
Konsequenz zu klein: die Ursache wird abgeschnitten, die Diagnose erschwert.
Zu gross/deckellos: fremder Rohtext blaeht Envelope/Logs auf und vergroessert die
Secret-/Datenschutzflaeche."""


class LaufEreignis:
    """Ein lauf-lokales HERKUNFTS-Ereignis (SYS-HERKUNFT-01 E1). Nicht persistent,
    ueberlebt den Lauf NICHT (enger Scope: 0 dauerhafte Ereignisse, Konzept §11).

    Das ist das gemeinsame Vokabular, mit dem der Adapter jeden Ausgabe-Happen
    beschriftet — statt am Wortlaut zu raten. Fehlende Herkunft bleibt `unknown`
    (nie geraten). E1 legt nur den Typ + die Kennung `antwort_begonnen` an; die
    werkzeug-spezifische Typisierung (OpenCode `text`/`tool_use`, Claude
    `assistant`/`result`, agy `step_update`/`result`) ist E2/E3.

    Felder (Konzept §5, Zielvertrag):
      kind    : activity|model_text|tool|permission|subagent|provider_error|
                local_error|unstrukturiert|unknown
      source  : model|tool|cli|provider|local|unknown
      stream  : stdout|stderr
      text    : nur Modellantwort ODER bewusst freigegebener Diagnosebeleg
      status/exit_code/session_id/parent_session_id: NUR wenn nativ vorhanden,
                sonst None — kein Rateweg.
    """

    __slots__ = ("kind", "source", "stream", "text", "status", "exit_code",
                 "session_id", "parent_session_id")

    def __init__(self, kind=KIND_UNKNOWN, source=SOURCE_UNKNOWN,
                 stream=STREAM_STDOUT, text="", status=None, exit_code=None,
                 session_id=None, parent_session_id=None):
        self.kind = kind
        self.source = source
        self.stream = stream
        self.text = text or ""
        self.status = status
        self.exit_code = exit_code
        self.session_id = session_id
        self.parent_session_id = parent_session_id

    def ist_modellantwort(self):
        """Ein ECHTES Modellantwort-Ereignis? NUR das darf `antwort_begonnen`
        setzen. Ein Anlauf-/Protokoll-/Werkzeug-Ereignis (activity/tool/
        permission/subagent/...) ist es NICHT (Reissleine: nicht bei step_start,
        nicht erst nach der Antwort)."""
        return self.kind == KIND_MODEL_TEXT

    def ausgang(self):
        """Wohin der Inhalt gehoert: Modellantwort -> `raw_output`, alles andere
        -> `adapter_puls` (Waechter). Getrennte Ausgaenge (Konzept §5) — kein
        Zusammensetzen von Werkzeuglaerm zu einer kuenstlichen Textzeile."""
        return AUSGANG_RAW_OUTPUT if self.ist_modellantwort() else AUSGANG_ADAPTER_PULS

    def diagnose(self, deckel=UNKNOWN_DIAGNOSE_MAX_BYTES):
        """Begrenzter Diagnosebeleg fuer ein unbekanntes/beschaedigtes Ereignis —
        bytegenau gedeckelt (UNKNOWN_DIAGNOSE_MAX_BYTES, Hans-Entscheid
        2026-09-01), damit kein fremder Rohtext ungebremst in Envelope/Logs
        wandert. Schneidet an einer UTF-8-Zeichengrenze (`errors='ignore'` beim
        Zurueck-Dekodieren), nie mitten in ein Mehrbyte-Zeichen."""
        roh = (self.text or "").encode("utf-8", "replace")
        if deckel is None or len(roh) <= deckel:
            return self.text or ""
        return roh[:deckel].decode("utf-8", "ignore")

    def als_dict(self):
        """Herkunfts-Felder OHNE `text` — bewusst.

        GEHEIMNIS-RIEGEL (gleiche Haltung wie `Treffer.als_dict`): `text` ist
        ROHTEXT aus fremder Ausgabe und kann einen Zugangsschluessel tragen. Wer
        den Beleg braucht, holt ihn ueber `diagnose()` (gedeckelt) und laesst ihn
        durch den Ausgabe-Geheimnis-Riegel des Adapters laufen. `als_dict` speist
        nur Beobachtung — die uebrigen Felder stammen aus dem EIGENEN Wortschatz."""
        return {"kind": self.kind, "source": self.source, "stream": self.stream,
                "status": self.status, "exit_code": self.exit_code,
                "session_id": self.session_id,
                "parent_session_id": self.parent_session_id}

    def __repr__(self):  # pragma: no cover - Diagnose
        return "LaufEreignis(kind=%r, source=%r, stream=%r)" % (
            self.kind, self.source, self.stream)


# --------------------------------------------------------------------------- #
# SIGNALE — die deklarative Tabelle. DER EINZIGE ORT IM REPO, an dem Fehlertexte
# eines Fremd-CLI stehen. Jeder Eintrag traegt seine Beleg-Quelle.
#
# Felder: (regex, grund_code, klasse, herkunft)
#   klasse `bleibend`  -> sofortiger Abbruch beim ERSTEN Treffer (D2)
#   klasse `transient` -> KEIN sofortiger Abbruch, nur Zaehlung (D2)
#
# ⚠ BELEG-LAGE, laut vermerkt statt still gelassen (P0 "keine stillen Limits"):
# Es gibt im Repo genau EINEN belegten Fehlertext — den Kontingent-Fall aus dem
# archivierten Mitschnitt. Ein belegtes UEBERLAST-/Netz-Muster existiert nicht;
# der archivierte Adapter haelt sogar fest "beide CLIs liefern kein belastbares
# Signal" (Archiv-Skript backend_adapter.py:133, _RETRY_SIGNAL="unsupported").
# Es wird deshalb kein Ueberlast-Muster erfunden.
#
# Der EINE transiente Eintrag unten ist kein erfundenes Muster, sondern eine
# KORREKTUR (Gegencheck 2026-07-28): `AI_RetryError: Failed after N attempts`
# stand vorher als BLEIBEND mit dem Grund `kontingent_erschoepft` da — eine
# Ueber-Verallgemeinerung, denn der Text sagt woertlich nur "nach N Versuchen
# gescheitert"; die Ursache steht erst im "Last error:"-Teil dahinter. Als
# BLEIBEND haette ein voruebergehender Netz-Wackler den Lauf sofort und mit dem
# FALSCHEN Grund beendet.
#
# Konsequenz der duennen Tabelle: eine Ueberlast-Meldung, die keinen der beiden
# Texte trifft, faellt als UNBEKANNT unter WIEDERHOLUNG_MAX (4) statt unter
# WIEDERHOLUNG_TRANSIENT_MAX (20) — also strenger, nicht laxer. Wer hier einen
# transienten Eintrag ergaenzt, lockert den Riegel fuer genau diesen Text; der
# Mechanismus, der die A1-Luecke schliesst, ist gebaut und geprueft
# (tests/test_adapter_puls.py).
# --------------------------------------------------------------------------- #

_HERKUNFT_LIMIT = ("Archiv (Altbaum plan) temp_reports/panel/messungen/"
                   "MESSUNG_2026-07-24_gpt56sol_limit.log (Massstab §3b)")
_HERKUNFT_ZAI = ("Archiv (Altbaum plan) temp_reports/panel/messungen/MESSUNG_2026-08-16_zai_insufficient.log "
                 "(eigener Bau-Ausfall, 2026-08-16)")

SIGNALE = (
    # 21:03:39.700 level=ERROR ... error.error="AI_RetryError: Failed after 3
    # attempts. Last error: The usage limit has been reached"
    # BLEIBEND — der Wortlaut sagt selbst, dass es nicht von allein besser wird.
    #
    # ERWEITERT am 2026-07-28 von "usage limit has been reached" auf blosses
    # "usage limit" — auf Grund eines ZWEITEN, live gemessenen Vorfalls:
    #   OpenCode/OpenAI: "... The usage limit has been reached"
    #   Kimi:            "You've reached your usage limit for this billing cycle"
    # Dieselbe Sache, andere Wortstellung — das engere Muster erkannte den
    # Kimi-Fall NICHT (nachgemessen). Genau das Risiko, das der Sieger-Entwurf
    # vorhergesagt hatte: "jeder neue Anbieter bringt seinen eigenen Wortlaut
    # mit; eine Liste, die niemand pflegt, ist wieder der Blindflug."
    # Das Muster waechst hier aus einem ECHTEN Vorfall, nicht aus einer Annahme.
    # Beleg 2: MESSUNG_2026-07-28_kimi_limit.log
    #
    # NICHT blosses "usage limit": das faengt auch eine harmlose Zeile wie
    # "info: checking usage limits in docs" und wuerde einen gesunden Lauf
    # sofort abbrechen (selbst nachgemessen, bevor es eingebaut wurde). Deshalb
    # verlangt das Muster BEIDE Bestandteile in derselben Zeile — das Limit UND
    # dass es erreicht ist. Beide belegten Formulierungen erfuellen das,
    # unabhaengig von der Wortstellung.
    # W7b §B: opencode-go stderr 2026-09-19/20 also says "Go usage limit
    # exceeded" (including AI_RetryError Last error). Same provider-channel
    # gate below; adding exceed prevents the limit from becoming a timeout.
    (r"(?=.*\busage limit)(?=.*\b(?:reach|exceed))", "kontingent_erschoepft",
     KLASSE_BLEIBEND, _HERKUNFT_LIMIT + " + MESSUNG_2026-07-28_kimi_limit.log"
     " + BAUPLAN_SYS-MODELLWAHL-W7B §B"),
    # Herkunft: eigener Vorfall 2026-08-16, SYS-PULS-KANAL-01 W6.
    # Wert: zweite belegte Anbieter-Formulierung fuer leeres Kontingent.
    # Konsequenz: diese Absage wird als Kontingent-Problem gemeldet, nicht als `kreist`.
    # Nicht bloss "insufficient": das steht auch in harmlosen Meldungen.
    # Nachschaerfung 2026-08-17: die erste W6-Fassung verlangte nur zwei lose
    # Woerter und sprang im eigenen Audit dreimal auf Pruefer-Prosa an. Deshalb
    # jetzt Wortfolge plus zweiter belegter Bestandteil. Grenze bleibt: wer die
    # Meldung woertlich reproduziert, sieht fuer den Waechter wie der Anbieter aus.
    (r"(?i)(?=.*\binsufficient\s+balance\b)(?=.*\b(?:resource\s+package|recharge)\b)", "kontingent_erschoepft",
     KLASSE_BLEIBEND, _HERKUNFT_ZAI),
    # TRANSIENT — korrigiert am 2026-07-28 nach Gegencheck-Befund (gpt-5.6-sol).
    # Stand vorher als BLEIBEND mit dem Grund `kontingent_erschoepft` hier: eine
    # Ueber-Verallgemeinerung. Der Text sagt woertlich nur "nach N Versuchen
    # gescheitert" — die URSACHE steht erst im nachfolgenden "Last error:"-Teil.
    # Im Mitschnitt war das zufaellig das Kontingent; ein Netz-Wackler oder ein
    # 5xx erzeugt denselben `AI_RetryError`. Als BLEIBEND haette ein voruebergehender
    # Anbieter-Schluckauf den Lauf SOFORT beendet, und zwar mit dem FALSCHEN Grund
    # ("Kontingent leer", obwohl das Kontingent voll war).
    # Als TRANSIENT bricht er nicht sofort ab, sondern zaehlt: dreht sich das
    # Werkzeug wirklich im Kreis, faengt ihn der Wiederholungs-Riegel; erholt es
    # sich, laeuft es weiter. Der belegte Limit-Fall wird ohnehin schon vom
    # Eintrag darueber gefangen — im selben Text, in derselben Zeile.
    (r"AI_RetryError: Failed after \d+ attempts", "retry_erschoepft",
     KLASSE_TRANSIENT, _HERKUNFT_LIMIT),
)

_ANBIETER_KANAL = ("level=ERROR", "error.error=")
"""Merkmale einer echten Anbieter-Antwort im opencode-Pfad.

WERT + KONSEQUENZ: greift der Filter zu streng, verhaelt sich das System wie
vor dieser Welle (Ersatz ohne Merker) -- ein gesunder Anbieter wird nie
gesperrt. Die Irrtums-Richtung ist bewusst so gewaehlt.

GRENZE, offen benannt: gemessen nur am `opencode`-Pfad. Der `claude`-Zweig hat
ein anderes Ausgabeformat und ist NICHT gemessen -- dort greift damit bis zu
einer Messung kein Merker.

Die Konstante wird an zwei Stellen benutzt: vom Merker ueber Laeufe hinweg
(`gegencheck.ist_anbieter_absage`) und von der Abbruch-Entscheidung im
laufenden Puls.
"""

_ANBIETER_ABSAGE_GRUND_CODE = [
    code for _rx, code, klasse, _herkunft in SIGNALE
    if klasse == KLASSE_BLEIBEND
][0]


def ist_anbieter_zeile(zeile):
    return all(merkmal in zeile for merkmal in _ANBIETER_KANAL)


#: #3839 E10b (Nachbesserung B2-fix): die EINE Signal-Menge fuer das agy-Kontingent.
#: Belegt in den Befund-Akten t3806_*: stdout-`result.error` "Individual quota
#: reached ... Resets in ...", stderr `AGY_ERROR: {..."status":"RESOURCE_EXHAUSTED",
#: "error_code":429...}`. Adapter-Typisierung (`provider`), Wechsel-Entscheidung und
#: Kontingent-Merker in `gegencheck` nutzen genau diese Menge (kein zweites Muster).
_AGY_KONTINGENT_TEXTE = ("Individual quota reached", "RESOURCE_EXHAUSTED")
_AGY_KONTINGENT_429 = re.compile(r'"error_code"\s*:\s*429\b')


def agy_ist_kontingent(text):
    """Traegt dieser agy-Text/diese -Zeile den belegten Kontingent-Wortlaut oder
    Status (`RESOURCE_EXHAUSTED`, `error_code` 429)? Eng, nie ein Wort-Raten."""
    return isinstance(text, str) and (
        any(m in text for m in _AGY_KONTINGENT_TEXTE)
        or _AGY_KONTINGENT_429.search(text) is not None)


def agy_ist_anbieter_zeile(zeile):
    """Anbieter-Kanal von agy: die stderr-Zeile `AGY_ERROR` MIT Kontingent-Signal."""
    return isinstance(zeile, str) and "AGY_ERROR" in zeile and agy_ist_kontingent(zeile)


#: #5871: der EINE belegte Wortlaut einer voruebergehenden Anbieter-Stoerung. Er
#: kommt mit 429/`rate_limit`, sagt aber nichts ueber den Kontostand. Neue
#: Wortlaute erst nach eigenem Beleg ergaenzen.
_ANBIETER_STOERUNG = re.compile(
    r"upstream model provider is temporarily unavailable", re.IGNORECASE)

#: #5871: 402 nur in Status-Form (Zeilenanfang "402:", status/statusCode 402,
#: direkt nach `error.error=`), nie als Ziffernfolge in Zeitstempel oder Kennung.
_STATUS_402 = re.compile(
    r"""^\s*402\s*:|\bstatus(?:_?code)?["']?\s*[=:]\s*402\b"""
    r"""|\berror\.error=["']?402\b""",
    re.IGNORECASE | re.MULTILINE)


def ist_anbieter_stoerung(text):
    """#5871: Stoerungs-Wortlaut OHNE echte Absage im selben Text? Absage ist
    die Limit-Menge ohne reine Status-Woerter (`eskalation._MUSTER_LIMIT_ABSAGE`),
    Status 402 und jedes belegte bleibende Signal (`SIGNALE`)."""
    if not isinstance(text, str) or not _ANBIETER_STOERUNG.search(text):
        return False
    try:
        hier = os.path.dirname(os.path.abspath(__file__))
        if hier not in sys.path:
            sys.path.insert(0, hier)
        import eskalation  # noqa: PLC0415 -- lazy, sonst Import-Zyklus
        absage = eskalation._MUSTER_LIMIT_ABSAGE
    except Exception as exc:  # noqa: BLE001
        # Ohne Limit-Menge ist eine Absage nicht auszuschliessen: keine Stoerung.
        sys.stderr.write("[adapter_puls] WARNUNG: Limit-Muster nicht verfuegbar "
                         "(%s) - Stoerung gilt als Limit.\n" % exc)
        return False
    if absage.search(text) or _STATUS_402.search(text):
        return False
    return not any(klasse == KLASSE_BLEIBEND and re.search(rx, text)
                   for rx, _code, klasse, _herkunft in SIGNALE)


def reset_dauer_s(text):
    """W7b §E: relative provider reset only; no timezone guess for 'reset at'.

    Source: opencode-go 'Resets in 12 days', '11hr 9min' and agy
    '3h48m6s'. The existing rotation writer caps at 24h; None retains
    its existing 3h default when the external wording has no usable duration.
    """
    if not isinstance(text, str):
        return None
    for muster, einheiten in (
        (r"\bresets in\s+(\d+)\s+days?\b", (86400,)),
        (r"\bresets in\s+(\d+)hr\s*(\d+)min\b", (3600, 60)),
        (r"\bresets in\s+(\d+)h(\d+)m(\d+)s\b", (3600, 60, 1)),
    ):
        treffer = re.search(muster, text, re.IGNORECASE)
        if treffer:
            try:
                dauer = sum(int(n) * faktor for n, faktor in
                            zip(treffer.groups(), einheiten))
                wert = float(dauer)
            except (OverflowError, ValueError):
                return None
            return wert if wert > 0 and math.isfinite(wert) else None
    return None


_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_WEISSRAUM = re.compile(r"\s+")

# GEZIELTE Rausch-Tilgung statt "jede Ziffer weg" (Triage-Blocker, 2026-07-28).
#
# Warum ueberhaupt getilgt wird: zwei gleiche Fehlermeldungen mit verschiedenem
# Zeitstempel muessen als DIESELBE Ausgabe gelten, sonst faengt der
# Wiederholungs-Riegel nie einen Kreisel.
#
# Warum nicht mehr pauschal: `_ZIFFERN.sub("#", ...)` loeschte JEDE Ziffer.
# Damit wurden auch INHALTS-Nummern gleichgemacht —
# "warning: failed to parse file 1 of 500" und "... file 2 of 500" bekamen
# dieselbe Signatur. Ein voellig gesunder Lauf, der pro Datei EINE Warnung
# ausgibt (Lint, Parser, Migration — der Normalfall), wurde nach der VIERTEN
# Datei als `kreist` abgeschossen. Selbst nachgemessen.
#
# Getilgt wird deshalb nur, was nachweislich Rauschen IST:
_RAUSCHEN = (
    # ISO-Zeitstempel — die Form aus dem archivierten Mitschnitt
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?"
                r"(?:Z|[+-]\d{2}:?\d{2})?"), "<ZEIT>"),
    # blosse Uhrzeit
    (re.compile(r"\b\d{1,2}:\d{2}:\d{2}(?:[.,]\d+)?\b"), "<ZEIT>"),
    # Dauern mit Einheit: derselbe Fehler misst beim zweiten Mal anders
    (re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:ns|us|ms|s|m|h|kb|mb|gb|kib|mib|gib)\b",
                re.IGNORECASE), "<DAUER>"),
    # lange Hex-Ketten = Lauf-/Session-/Request-IDs
    (re.compile(r"\b[0-9a-f]{8,}\b", re.IGNORECASE), "<ID>"),
)
"""Was als Rauschen aus einer Zeile getilgt wird, bevor ihre Signatur entsteht.

Wert: die vier Muster oben · Quelle: **⚠ BAUCH** bis auf das erste — die
ISO-Zeitstempel-Form stammt woertlich aus
`MESSUNG_2026-07-24_gpt56sol_limit.log`.

Konsequenz in BEIDE Richtungen:
  * Was hier NICHT getilgt wird, unterscheidet zwei sonst gleiche Fehler — der
    Wiederholungs-Riegel greift dann spaeter oder gar nicht (z. B. ein Anbieter,
    der jeder Meldung eine fortlaufende Fehlernummer anhaengt).
  * Was hier getilgt wird, macht zwei verschiedene Meldungen gleich — der Riegel
    greift dann frueher als noetig.
Der alte Pauschal-Weg lag ganz auf der zweiten Seite und hat gesunde Laeufe
abgeschossen; diese Liste ist der Kompromiss, nicht die Wahrheit.
"""


_FEHLERWORT = re.compile(
    # Log-Stufe (belegt aus dem archivierten Mitschnitt)
    r"level\s*=\s*(ERROR|WARN|WARNING|FATAL|CRITICAL)"
    # Kern-Woerter OHNE linke Wortgrenze: sie stehen in der Praxis als SUFFIX
    # zusammengesetzter Bezeichner — `AI_RetryError`, `APICallError`,
    # `Netzwerkfehler`, `Dauerfehler`. Mit `\b` davor wuerde genau der echte
    # Vorfall-Text `AI_RetryError` NICHT greifen.
    r"|(error|fehler|exception|failure|failed)\b"
    # Woerter, die allein stehen — hier bleibt die linke Grenze, sonst faengt
    # `fail` jedes `failsafe` und `err` jedes `errand`.
    r"|\b(err|fail|traceback|fatal|panic|denied|refused|unauthorized"
    r"|forbidden|retry|retrying|timeout|timed\s+out|abbruch)\b",
    re.IGNORECASE,
)
"""Woran eine Zeile als *fehler-artig* erkannt wird — die Eintrittskarte fuer den
Wiederholungs-Riegel.

Wert: die Musterliste oben · Quelle: **⚠ BAUCH** — zusammengesucht, nicht
gemessen. Verankert ist nur die erste Haelfte: `level=ERROR` stammt aus dem
archivierten Mitschnitt (`MESSUNG_2026-07-24_gpt56sol_limit.log`), in dem genau
so die Limit-Fehler markiert sind. Der Rest sind gaengige englische und deutsche
Fehler-Woerter.

Konsequenz in BEIDE Richtungen, damit sie nicht still bleibt:
  * Ein kreisender Prozess, dessen Meldung KEIN Wort dieser Liste traegt, wird
    vom Wiederholungs-Riegel **nicht** gefangen (Signal-/Stille-Riegel und die
    optionale Zeit-Notbremse tragen dann allein).
  * Ein gesunder Prozess, der ein Wort dieser Liste in einer Fortschrittszeile
    fuehrt (z. B. `retry` in einem Fortschrittsbalken), kann faelschlich in den
    Riegel geraten — das Zeitfenster und das Fortschritts-Merkmal daempfen das,
    schliessen es aber nicht aus.
Wer die Liste aendert, aendert den Riegel: hier ist der EINZIGE Ort dafuer.
Die Wortliste entscheidet nicht mehr allein: `_ist_fehlerartig` schaltet zwei
belegte Ausnahmen davor.
"""


def _ist_fehlerartig(zeile: str) -> bool:
    """Zaehlt diese Zeile fuer den Wiederholungs-Riegel? (Gegencheck-Blocker F1)

    SYS-PULS-KANAL-01 W6: Erstens ist eine selbst ausgewiesene INFO/DEBUG/TRACE-
    Zeile kein Fehler, solange keine Fehler-Stufe danebensteht; belegter Fall ist
    ein grep-Suchmuster mit Fehlerwoertern. Zweitens wird ein leeres Fehlerfeld
    vor der Wortpruefung entfernt; belegter Fall ist `error: ""` in einem GO-JSON.
    Preis: Ein Werkzeug, das seine Fehlschleife ausdruecklich als INFO loggt, wird
    vom Wiederholungs-Riegel nicht mehr gefangen.
    """
    hat_nicht_fehler_stufe = re.search(r"\blevel\s*=\s*(INFO|DEBUG|TRACE)\b",
                                       zeile, re.IGNORECASE)
    hat_fehler_stufe = re.search(
        r"\blevel\s*=\s*(ERROR|WARN|WARNING|FATAL|CRITICAL)\b",
        zeile,
        re.IGNORECASE,
    )
    if hat_nicht_fehler_stufe and not hat_fehler_stufe:
        return False

    zeile = re.sub(r"(?i)\"error\"\s*:\s*(['\"])\1", "", zeile)
    zeile = re.sub(r"(?i)\berror\.error\s*=\s*(['\"])\1", "", zeile)
    return bool(_FEHLERWORT.search(zeile))


# --------------------------------------------------------------------------- #
# W-RIEGEL-2 (Weg A) — die ZWEITE Bedingung des Wiederholungs-Eintritts-Tors.
#
# Bis hierher zaehlte der Wiederholungs-Riegel jede *fehler-artige* Zeile
# (`_ist_fehlerartig`). Das fing auch Quelltext aus dem vorgelegten Diff, der ein
# Fehler-Wort nur TRAEGT (Beleg-Zeilen G/H im Bauplan) — und schoss darueber
# Pruefer ab (belegte Faelle A/B). Weg A wechselt die Achse: gezaehlt wird nur
# noch, was fehler-artig UND als *Meldung des Werkzeugs* erkennbar ist (oder
# bereits als Signal eingeordnet wurde — diese Ausnahme sitzt im Vorfilter, nicht
# hier). Die Merkmalsliste hat fuenf Eintraege; M1/M2 sind gemessen und im
# heutigen Code verankert, M3/M4/M5 sind Schaetzungen (⚠ BAUCH, Hans-Entscheid
# F2). Kein neuer Grenzwert (P0 „keine stillen Limits").
# --------------------------------------------------------------------------- #

# M1 — Feld `level=` mit einer Log-Stufe als Wert, an FELD-Position (Zeilenanfang
#      oder nach Weissraum), Wert OHNE Anfuehrungszeichen. Die Feld-Position ist
#      der tragende Teil: eine Quelltext-Zeile, die `level=` nur als Inhalt fuehrt
#      (`"level": "ERROR"`, `x.level="ERROR"`), trifft NICHT (Abnahmefall 9).
_MELDUNG_M1 = re.compile(
    r"(?:^|\s)level=(?:ERROR|WARNING|WARN|FATAL|CRITICAL)(?=\s|$)")

# M2 — Feld `timestamp=` an der KOPF-Position der Zeile (Spalte 0, direkt gefolgt
#      vom Wert). Jede gemessene opencode-Protokollzeile beginnt so. Eine
#      eingerueckte oder mit `+`/`>` praefixierte Quelltext-Zeile beginnt NICHT so
#      (Abnahmefall 9).
_MELDUNG_M2 = re.compile(r"^timestamp=\S")

# M3 — Zeile BEGINNT mit einer Log-Stufe in Grossbuchstaben. ⚠ BAUCH.
_MELDUNG_M3 = re.compile(r"^(?:ERROR|WARNING|WARN|FATAL|CRITICAL)\b")

# M4 — Zeile BEGINNT mit einem Kennzeichen in eckigen Klammern. ⚠ BAUCH.
_MELDUNG_M4 = re.compile(r"^\[[^\]\n]+\]")

# M5 — Zeile ist der Kopf einer Python-Rueckverfolgung. ⚠ BAUCH.
_MELDUNG_M5 = re.compile(r"^Traceback \(most recent call last\):")


def _ist_meldungsform(zeile: str) -> bool:
    """Sieht diese Zeile aus wie eine *Meldung des Werkzeugs* (nicht wie
    Quelltext)? Zweite Bedingung des Wiederholungs-Eintritts-Tors (Weg A,
    W-RIEGEL-2). Fuenf Merkmale, je mit Wert · Herkunft · Konsequenz in BEIDE
    Richtungen — die drei geschaetzten tragen `⚠ BAUCH`:

    * M1 `(?:^|\\s)level=<STUFE>` (bare) — WERT: Feld `level=` mit Fehler-Stufe.
      HERKUNFT: gemessen · code-verankert — `MESSUNG_2026-07-24_gpt56sol_limit.log`;
      steht als erstes Muster im Eintritts-Tor (`_FEHLERWORT`, :436) und als erstes
      Element von `_ANBIETER_KANAL` (:362), ausgewertet von `ist_anbieter_zeile`
      (:385). KONSEQUENZ drin: traegt den einzigen vollstaendigen Echt-Fall.
      draussen: der Echt-Fall wuerde nicht mehr gefangen — nicht verhandelbar.
    * M2 `^timestamp=` — WERT: Kopf-Feld `timestamp=`. HERKUNFT: gemessen · am
      echten Log verankert — Kopf-Angabe jeder gemessenen opencode-Protokollzeile
      (`stderr_tail` in W-RIEGEL-2_plancheck_r1b.log). KONSEQUENZ drin: faengt
      Meldungen ohne Stufen-Feld. draussen: Meldungen ohne `timestamp=`-Kopf
      rutschen durch.
    * M3 `^<STUFE>` in Grossbuchstaben — ⚠ BAUCH. HERKUNFT: gaengige Log-Form,
      KEIN eigener Mitschnitt im Bestand. KONSEQUENZ drin: ein Werkzeug mit dieser
      Log-Form bleibt gebremst. draussen: wechselt ein Anbieter darauf, ist die
      Bremse dort blind, bis ein Vorfall es zeigt.
    * M4 `^[...]` Kennzeichen in eckigen Klammern — ⚠ BAUCH (die einzelne Zeile ist
      belegt, `MEMO_Pruefer-Ausfaelle.md:500`; die Verallgemeinerung ist
      geschaetzt). KONSEQUENZ drin: der belegte Stopp-Sturm bleibt gefangen.
      draussen: genau dieser belegte Fall fiele durch — eine Verschlechterung
      gegenueber heute.
    * M5 `^Traceback (most recent call last):` — ⚠ BAUCH. HERKUNFT: Python-
      Standardform, KEIN eigener Mitschnitt. KONSEQUENZ drin: ein abstuerzendes
      Werkzeug bleibt gefangen. draussen: ein Sturm aus Absturz-Koepfen liefe
      durch, obwohl er echt ist.

    Die POSITION traegt M1/M2, nicht das blosse Vorkommen der Zeichenkette:
    Quelltext, der die Feld-Namen nur als Inhalt fuehrt, wird nicht als Meldung
    gezaehlt (Abnahmefall 9, Trenn-Gegenprobe).
    """
    return bool(
        _MELDUNG_M1.search(zeile)
        or _MELDUNG_M2.search(zeile)
        or _MELDUNG_M3.search(zeile)
        or _MELDUNG_M4.search(zeile)
        or _MELDUNG_M5.search(zeile)
    )


def normalisiere(zeile: str) -> str:
    """Die Zeile ohne Lauf-Rauschen (Zeitstempel, Dauern, IDs).

    Entfernt ANSI-Sequenzen, tilgt GEZIELT die Rausch-Muster aus `_RAUSCHEN` und
    kollabiert Weissraum. NICHTS wird abgeschnitten.

    Bis 2026-07-28 wurde stattdessen JEDE Ziffer durch '#' ersetzt. Das machte
    auch Inhalts-Nummern gleich ("file 1 of 500" == "file 2 of 500") und schoss
    gesunde Laeufe ab, die pro Datei eine Warnung ausgeben. Inhalts-Zahlen
    bleiben jetzt stehen und unterscheiden zwei Meldungen — genau wie sie es
    im Text auch tun.
    """
    s = _ANSI.sub("", zeile).strip()
    for muster, ersatz in _RAUSCHEN:
        s = muster.sub(ersatz, s)
    return _WEISSRAUM.sub(" ", s)


def signatur(zeile: str, hash_len: int = SIGNATUR_HASH_LEN) -> str:
    """Signatur einer Ausgabe-Zeile = Pruefsumme ueber die ganze normalisierte
    Zeile. Zwei Zeilen mit derselben Signatur gelten fuer den
    Wiederholungs-Riegel als dieselbe Ausgabe."""
    roh = normalisiere(zeile).encode("utf-8", "replace")
    return hashlib.sha1(roh).hexdigest()[:hash_len]  # noqa: S324 - Ausgabe-Fingerabdruck fuer Wiederholungserkennung, keine Sicherheit


class Treffer:
    """Ergebnis von `Puls.pruefe()` — KEIN Exit-Code (D5).

    grund_code : `kontingent_erschoepft` | `kreist` | `still` | ... (SIGNALE)
    belegzeile : die ausloesende Ausgabe-Zeile im Original. Beim Stille-Riegel
                 traegt sie seit W-RIEGEL-1 die Variante (Anlauf/Abriss) als
                 eigenen Text — das ist KEIN Rohtext aus fremder Ausgabe, sondern
                 eine Formulierung dieses Moduls.
    klasse     : `bleibend` | `transient` | `unbekannt`
    riegel     : welcher der drei Riegel gegriffen hat
    """

    __slots__ = ("grund_code", "belegzeile", "klasse", "riegel")

    def __init__(self, grund_code, belegzeile="", klasse=KLASSE_UNBEKANNT,
                 riegel=""):
        self.grund_code = grund_code
        self.belegzeile = belegzeile
        self.klasse = klasse
        self.riegel = riegel

    def als_dict(self):
        """Der Treffer OHNE `belegzeile` — bewusst.

        GEHEIMNIS-RIEGEL (Gegencheck-Blocker F3, 2026-07-28): `belegzeile` ist
        ROHTEXT aus der Ausgabe eines fremden Werkzeugs und kann einen
        Zugangsschluessel tragen. Diese Methode speist ausschliesslich die
        Puls-Datei (`schreibe_puls` -> `als_dict`), und die wird auf die Platte
        geschrieben, BEVOR der Ausgabe-Geheimnis-Riegel in `cli_adapter.cmd_run`
        laeuft. Wanderte die Zeile hier mit, laege ein Secret ungeprueft im
        Dateisystem, waehrend der Riegel nur die Envelope schuetzt — ein dritter
        Ausgabe-Kanal, den der bestehende Schutz nicht kennt.

        Die uebrigen Felder sind unbedenklich: `grund_code`, `klasse` und
        `riegel` stammen aus dem EIGENEN Wortschatz (SIGNALE bzw. Konstanten
        dieses Moduls), nie aus fremder Ausgabe.

        Wer die Belegzeile braucht, holt sie direkt (`treffer.belegzeile`) —
        `cli_adapter` tut das fuer die Envelope, und DIE laeuft durch den Riegel.
        Der Zustand bleibt damit vollstaendig beobachtbar, nur der Rohtext bleibt
        drinnen (Wurzel-Fix statt zweitem Scan-Pfad).
        """
        return {"grund_code": self.grund_code,
                "klasse": self.klasse, "riegel": self.riegel}

    def __repr__(self):  # pragma: no cover - Diagnose
        return "Treffer(%r, klasse=%r, riegel=%r)" % (
            self.grund_code, self.klasse, self.riegel)


class Puls:
    """Der Zustand EINES laufenden Fremd-Laufs. Nicht persistent, nicht geteilt.

    Benutzung: jeden gelesenen Chunk mit `fuettere("stdout"|"stderr", chunk)`
    hineingeben, im Takt `pruefe()` fragen. `pruefe()` -> None = weiterlaufen.

    Thread-sicher fuer den Fall "zwei Reader-Threads fuettern, Hauptschleife
    prueft" (ein einfaches Schloss um den ganzen Zustand).

    Alle Schwellen sind Konstruktor-Argumente; `time_fn` ist injizierbar, damit
    "900 s Stille" in einem Test in Millisekunden pruefbar ist (ein Test, der
    wirklich 900 s wartet, waere unbrauchbar).
    """

    def __init__(self, *, signale=SIGNALE,
                 wiederholung_max=WIEDERHOLUNG_MAX,
                 wiederholung_transient_max=WIEDERHOLUNG_TRANSIENT_MAX,
                 wiederholung_fenster_s=WIEDERHOLUNG_FENSTER_S,
                 wiederholung_transient_fenster_s=(
                     WIEDERHOLUNG_TRANSIENT_FENSTER_S),
                 stille_max=STILLE_MAX,
                 anlauf_stille_max=ANLAUF_STILLE_MAX,
                 stille_steht_anteil=STILLE_STEHT_ANTEIL,
                 signatur_hash_len=SIGNATUR_HASH_LEN,
                 gesehen_max=GESEHEN_MAX,
                 cli=None,
                 time_fn=time.monotonic):
        self._time = time_fn
        self._lock = threading.Lock()
        self._signale = tuple(
            (re.compile(rx), code, klasse, herkunft)
            for rx, code, klasse, herkunft in signale)
        self.wiederholung_max = int(wiederholung_max)
        self.wiederholung_transient_max = int(wiederholung_transient_max)
        self.wiederholung_fenster_s = float(wiederholung_fenster_s)
        self.wiederholung_transient_fenster_s = float(
            wiederholung_transient_fenster_s)
        self.stille_max = float(stille_max)
        self.anlauf_stille_max = float(anlauf_stille_max)
        self.stille_steht_anteil = float(stille_steht_anteil)
        self.signatur_hash_len = int(signatur_hash_len)
        self.gesehen_max = int(gesehen_max)

        jetzt = self._time()
        self.started_at = jetzt
        # --- die drei Zaehl-Felder (Benennung: Archiv-Skript backend_adapter.py:2288-2290)
        self.bytes_stdout = 0
        self.bytes_stderr = 0
        self.last_activity_at = jetzt
        # --- die PID des FREMD-CLI (nicht die des Adapters!), siehe
        #     `setze_fremd_pid`. None, solange sie niemand gemeldet hat.
        self.fremd_pid = None
        self._cli = cli
        # --- interner Zustand
        self._rest = {"stdout": "", "stderr": ""}
        # signatur -> Liste der Zeitstempel der Vorkommen seit letztem
        # Fortschritt (gedeckelt auf die jeweilige Grenze, siehe _zeile).
        self._zaehler = {}
        self._gesehen = set()       # je Signatur: schon mal dagewesen?
        self._treffer = None        # gerasteter Treffer (Riegel hat gegriffen)
        self._zeilen_gesamt = 0
        # SYS-HERKUNFT-01 E1/E4: gesetzt vom ERSTEN echten Modellantwort-Ereignis
        # (`notiere_ereignis`), nicht von step_start/Protokoll/Werkzeug. Seit E4
        # waehlt `_stille_budget` die Stille-Phase (Anlauf/Abriss) an DIESER Kennung
        # statt an `bytes_stdout > 0` — nur die Entscheidungsquelle, die Werte
        # 1800/900 bleiben unveraendert.
        self.antwort_begonnen = False

    # -- Eingabe ----------------------------------------------------------- #

    def notiere_ereignis(self, ereignis):
        """Ein typisiertes Herkunfts-Ereignis (`LaufEreignis`) verbuchen
        (SYS-HERKUNFT-01 E1).

        Setzt `antwort_begonnen` GENAU beim ERSTEN echten Modellantwort-Ereignis
        (`kind == model_text`) — nicht bei Anlauf/Protokoll/Werkzeug, nicht erst
        nach der Antwort. Idempotent: spaetere Modellantwort-Ereignisse aendern
        die Kennung nicht mehr (keine Doppelzaehlung).

        Native Anbieter-Kontingentfehler (quota/rate_limit/HTTP 429) setzen
        denselben Signal-Treffer wie V1-Limit-Wortlaute; ausgenommen ist die
        belegte voruebergehende Stoerung (`ist_anbieter_stoerung`, #5871).
        Andere Signal- und Wiederholungs-Riegel laufen weiterhin ueber
        `fuettere`/`_zeile`.
        Der STILLE-Riegel liest `last_activity_at`; damit ein gesunder
        opencode-Langlauf, dessen stdout NUR ueber diesen strukturierten Weg (und
        nicht mehr `fuettere`) laeuft, nicht faelschlich als still getoetet wird,
        frischt JEDES geparste Ereignis diesen Aktivitaets-Zeitstempel auf (E2).
        Seit E4 waehlt `_stille_budget` die Anlauf-/Abriss-Phase an der hier
        gesetzten Kennung `antwort_begonnen` (nicht mehr an `bytes_stdout`);
        `notiere_ereignis` selbst setzt nur die Kennung + den Herzschlag und faellt
        kein Phasen-Urteil.
        Gibt `True` zurueck, wenn GENAU DIESER Aufruf die Kennung gesetzt hat.
        """
        if ereignis is None:
            return False
        with self._lock:
            # SYS-HERKUNFT-01 E2 (Naht-Regression zu E4): JEDES geparste Ereignis
            # IST realer Fortschritt -> den Aktivitaets-Nachweis auffrischen, den
            # der Stille-Riegel liest (`last_activity_at`, gelesen in `pruefe` bei
            # `_time() - last_activity_at >= budget`). Der strukturierte
            # opencode-stdout-Weg ruft `_speise_jsonl` + `continue` und damit NICHT
            # mehr `fuettere` (cli_adapter.py); ohne diesen Touch bliebe
            # `last_activity_at` bei einem gesunden Langlauf, der nur gueltige
            # `text`-JSONL-Ereignisse liefert, stehen -> der Riegel toetete ihn
            # nach dem Stille-Budget faelschlich. Der Herzschlag bleibt bewusst von
            # der Phasenwahl getrennt: er frischt nur `last_activity_at`; die
            # Anlauf/Abriss-Phase entscheidet `_stille_budget` an `antwort_begonnen`
            # (E4), die unten GENAU beim ersten model_text gesetzt wird.
            #
            # HERZSCHLAG-ACHSE (Haenger-Wurzelfix 2026-09-02, symmetrisch zu
            # `fuettere`): cli_adapter reicht fuer den stderr eines STRUKTURIERT
            # angebundenen CLIs NICHT nur `fuettere(..., KIND_STRUKTURIERT_STDERR)`
            # durch, sondern DANACH auch `notiere_ereignis(LaufEreignis(
            # kind=KIND_STRUKTURIERT_STDERR, ...))` (cli_adapter._lies, ~1735).
            # Wuerde dieser Weg weiter bedingungslos frischen, unterliefe er den
            # `fuettere`-Fix und der Debug-stderr hielte die Stille-Uhr doch endlos
            # zurueck. Darum frischt auch hier NUR echter Antwort-Fortschritt: JEDES
            # geparste stdout-Ereignis (model_text/tool/step/unknown/activity, E2-
            # Herzschlag intakt) frischt, der reine strukturierte Debug-stderr NICHT.
            # `unstrukturiert`-Notbetrieb frischt weiter (dort ist stderr Fortschritt).
            if ereignis.kind != KIND_STRUKTURIERT_STDERR:
                self.last_activity_at = self._time()
            # OpenCode 2.4.4: native provider error.type/status, not a quoted
            # word in model/tool output. Source: #575 quota fixture, HTTP 429.
            # Same permanent account class as the V1 usage-limit signature;
            # no response.body parsing, no stderr/model-text guessing.
            # #5871: a proven transient outage also arrives as rate_limit/429;
            # it says nothing about the account, so it gets no quota label.
            # A typed provider.quota or HTTP 402 is never exempt.
            # 402 is checked before the status filter: every event shape counts.
            if (self._treffer is None
                    and ereignis.kind == KIND_PROVIDER_ERROR
                    and ereignis.source == SOURCE_PROVIDER
                    and ereignis.exit_code == 402
                    and _ANBIETER_STOERUNG.search(ereignis.text or "")):
                self._treffer = Treffer(
                    "kontingent_erschoepft", "402: %s" % ereignis.text,
                    KLASSE_BLEIBEND, "signal")
            if (self._treffer is None
                    and ereignis.kind == KIND_PROVIDER_ERROR
                    and ereignis.source == SOURCE_PROVIDER
                    and isinstance(ereignis.status, str)
                    and ereignis.status.startswith("provider.")
                    and (ereignis.status in ("provider.quota", "provider.rate_limit")
                         or ereignis.exit_code == 429)):
                beleg = ereignis.text
                stoerung = ist_anbieter_stoerung(beleg)
                # Status und Exit-Code reisen nicht zum Gegencheck: bei Stoerungs-
                # Wortlaut muss der Beleg selbst die Absage tragen.
                if stoerung and ereignis.status == "provider.quota":
                    beleg, stoerung = "provider.quota: %s" % beleg, False
                if not stoerung:
                    self._treffer = Treffer(
                        "kontingent_erschoepft", beleg, KLASSE_BLEIBEND, "signal")
            if not ereignis.ist_modellantwort():
                return False
            if self.antwort_begonnen:
                return False
            self.antwort_begonnen = True
            return True

    def setze_fremd_pid(self, pid):
        """Die PID des gestarteten FREMD-CLI im Puls hinterlegen.

        WOZU (Hans-Ebene): Der Aufrufer (`gegencheck`, `panel_plan_dispatch`)
        startet `cli_adapter.py`; das eigentliche Fremd-Modell ist dessen Kind,
        also der ENKEL des Aufrufers. Auf POSIX startet `cli_adapter` diesen
        Enkel mit `start_new_session=True` — in einer EIGENEN Session und
        eigenen Prozessgruppe (`cli_adapter.py:327-333`). Ein `killpg` des
        Aufrufers auf die Gruppe seines Kindes erreicht ihn deshalb
        STRUKTURELL NIE (nicht "unwahrscheinlich" — nie). Auf Windows deckt
        `taskkill /T` ihn ab, weil das Kommando die Eltern-Kind-Kette ablaeuft;
        deshalb faellt der Fehler auf einer Windows-Maschine nicht auf.

        Damit der Killer den Enkel ueberhaupt ADRESSIEREN kann, muss er seine
        PID kennen. Der Puls ist der bereits bestehende lauf-lokale Kanal
        zwischen Adapter und Aufrufer (im Takt geschrieben, im Takt gelesen,
        stirbt mit dem Lauf) — es wird also KEIN zweiter Kanal erfunden, nur
        ein Feld ergaenzt.

        GEHEIMNIS-RIEGEL unberuehrt: eine PID ist eine Zahl aus dem EIGENEN
        Prozess-Wissen (`Popen.pid`), kein Rohtext aus fremder Ausgabe. Sie
        faellt damit ausdruecklich nicht unter das, was `Treffer.als_dict`
        zurueckhaelt.

        Nicht gesetzt (Adapter gerade erst gestartet) -> `fremd_pid` bleibt
        `None`, und ein Kill darf dann erst recht nicht behaupten, er habe den
        Enkel erwischt.
        """
        with self._lock:
            # Prozess-Start: Wartezeit vor dem Einlass ist keine Lauf-Stille.
            self.started_at = self.last_activity_at = self._time()
            try:
                self.fremd_pid = int(pid) if pid else None
            except (TypeError, ValueError):
                self.fremd_pid = None

    def fuettere(self, strom, chunk, kind=KIND_UNSTRUKTURIERT):
        """Einen gelesenen Chunk verbuchen. `strom` ist "stdout" oder "stderr".

        Zaehlt Bytes (Aktivitaets-Nachweis fuer den Stille-Riegel) und wertet
        VOLLSTAENDIGE Zeilen aus (Signal-/Wiederholungs-Riegel). Ein Teil-Chunk
        ohne Zeilenumbruch (z.B. ein einzelnes Fortschritts-Byte) zaehlt als
        Aktivitaet, erzeugt aber KEINE Signatur — er kann den
        Wiederholungs-Riegel also nicht ausloesen.

        SYS-HERKUNFT-01 E4 — TYP-FILTER: `kind` sagt, aus welchem Herkunftstyp der
        Happen stammt. Default `unstrukturiert` = der Notbetrieb (roher stderr-/
        stdout-Strom ohne Umschlag), fuer den die Wortlisten gedacht sind. Ist
        `kind` einer der ausgeschlossenen Typen (`RIEGEL_STOPP_AUSGESCHLOSSEN`:
        tool/model_text/permission/subagent/strukturiert_stderr), zaehlt der Happen
        weiter als AKTIVITAET (Byte + Herzschlag), wird aber NICHT durch
        Signal/Wiederholung beurteilt — Werkzeug-/Modellinhalt darf keinen
        Anbieter-Stopp ausloesen.
        Die strukturierten CLIs speisen typisierte stdout-Ereignisse ohnehin ueber
        `notiere_ereignis` (kein Riegel), nicht hierher; ihr stderr laeuft weiter
        durch `fuettere`, aber als `strukturiert_stderr` (Debug-Kanal, ebenfalls
        ausgeschlossen). Dieser Filter haertet damit den Notbetriebs-Eingang gegen
        versehentlich durchgereichten Typ-Inhalt UND gegen den Debug-stderr
        strukturierter CLIs; das Wortlisten-Raten bleibt allein dem echten
        `unstrukturiert`-Notbetrieb.
        """
        if strom not in ("stdout", "stderr"):
            raise ValueError("strom muss 'stdout' oder 'stderr' sein, nicht %r" % strom)
        if not chunk:
            return
        if isinstance(chunk, bytes):
            laenge = len(chunk)
            chunk = chunk.decode("utf-8", "replace")
        else:
            laenge = len(chunk.encode("utf-8", "replace"))
        with self._lock:
            if strom == "stdout":
                self.bytes_stdout += laenge
            else:
                self.bytes_stderr += laenge

            # HERZSCHLAG-ACHSE (SYS-HERKUNFT-01 E4, Haenger-Wurzelfix 2026-09-02):
            # `last_activity_at` ist der Antwort-Fortschritts-Nachweis, den der
            # Stille-Riegel liest. Fuer ein STRUKTURIERT angebundenes CLI zaehlt als
            # 'lebt noch' NUR echter Antwort-Fortschritt — getypte stdout-Ereignisse
            # ueber `notiere_ereignis`. Der reine Debug-/Protokoll-stderr
            # (`KIND_STRUKTURIERT_STDERR`) zaehlt weiter Bytes (oben, Metrik/
            # Beobachtung), frischt die Stille-Uhr aber NICHT mehr: sonst haelt ein
            # strukturierter Lauf, der pausenlos nur stderr-Debug spuckt und nie ein
            # stdout-Ereignis liefert, den Anlauf-Riegel (1800 s) endlos zurueck und
            # haengt unbegrenzt (Zeit-Notbremse ab Werk aus). Fuer ALLE anderen kind —
            # v.a. `unstrukturiert` (Notbetrieb), wo stdout+stderr das EINZIGE Signal
            # sind — bleibt der Herzschlag: dort IST stderr der Fortschritt.
            if kind != KIND_STRUKTURIERT_STDERR:
                self.last_activity_at = self._time()

            # TYP-FILTER (E4): ausgeschlossene Typen sind Aktivitaet (Bytes oben
            # gezaehlt), aber KEIN Riegel-Stoff. Aussteigen, bevor eine Zeile in
            # Signal/Wiederholung geraet.
            if kind in RIEGEL_STOPP_AUSGESCHLOSSEN:
                # SYS-KONTINGENT-ROBUST-01 W-KONT-1 (c): additiver
                # Anlauf-Schnellstopp. Der echte stumme opencode-go-Tod
                # kommt AUSSCHLIESSLICH als strukturierter stderr, stdout bleibt
                # leer, `antwort_begonnen==False` — der Sofort-Stopp-Pfad
                # (`_strukturierter_fehler`, getyptes stdout-error) greift dafuer
                # NICHT (Beleg MEMO_Pruefer-Ausfaelle.md:136-144,
                # 2026-09-05: "Monthly usage limit reached" nur im stderr_tail, der
                # Stille-Riegel toetete nach 1800 s). Der 2026-09-02-Kompromiss
                # ("echter Fehler kommt als stdout-Ereignis") gilt fuer DIESEN Fall
                # nicht. Anlauf-Gate — ALLE drei noetig:
                #   (1) kind == KIND_STRUKTURIERT_STDERR (nur der Debug-Kanal),
                #   (2) antwort_begonnen == False (reiner Anlauf),
                #   (3) erkannte KONTO-Absage-Signatur (`_pruefe_strukturierte_absage`
                #       -> `_klassifiziere` -> KLASSE_BLEIBEND, verlangt ohnehin
                #       `ist_anbieter_zeile`; "access not included" (b) ist NICHT in
                #       SIGNALE und kommt zudem auf stdout -> faellt hier NIE ein).
                # STRENG additiv: kein Wiederholungs-Riegel, keine Aktivitaets-
                # Auffrischung, kein Umbau des RIEGEL_STOPP_AUSGESCHLOSSEN-Kontrakts.
                # W7b §C/H2: nach Antwortbeginn gilt stattdessen zusaetzlich
                # small=false auf derselben Anbieter-Absage-Zeile; small=true
                # oder fehlendes Feld darf einen Langlaeufer NICHT stoppen.
                # Debug-Rauschen ohne Absage-Signatur laeuft leise-langsam weiter.
                if kind == KIND_STRUKTURIERT_STDERR and self._treffer is None:
                    # W7b §C/H2: after an answer only a provider account
                    # refusal from the main model (small=false) may stop.
                    # Title-agent small=true and absent small remain excluded.
                    self._pruefe_strukturierte_absage(
                        strom, chunk, hauptmodell=self.antwort_begonnen)
                return

            puffer = self._rest[strom] + chunk
            zeilen = puffer.split("\n")
            self._rest[strom] = zeilen.pop()
            for zeile in zeilen:
                self._zeile(zeile, strom)

            # REST OHNE ZEILENUMBRUCH gegen den SIGNAL-Riegel pruefen
            # (Triage-Folgepunkt, 2026-07-28). Ein CLI, das seinen Fehlertext
            # ohne abschliessendes "\n" ausgibt und danach haengt, wurde vom
            # Signal-Riegel NIE gesehen — ausgerechnet im Kernfall dieser Welle
            # haette dann erst der Stille-Riegel nach 15 Minuten "still"
            # gemeldet statt sofort "kontingent_erschoepft".
            #
            # NUR der Signal-Riegel, bewusst: ein bekannter Fehlertext ist auch
            # unvollstaendig eindeutig. Der Wiederholungs-Riegel bleibt aussen
            # vor — ein wachsender Restpuffer ist EINE Ausgabe, keine
            # wiederholte, und wuerde sonst mit jedem Chunk erneut zaehlen.
            rest = self._rest[strom]
            if rest and self._treffer is None:
                klasse, grund_code = self._klassifiziere(rest, strom)
                if klasse == KLASSE_BLEIBEND:
                    self._treffer = Treffer(grund_code, rest.strip(), klasse,
                                            "signal")

    def _pruefe_strukturierte_absage(self, strom, chunk, hauptmodell=False):
        """W-KONT-1 (c)/W7b §C: account stop on structured provider stderr.

        MUSS unter self._lock laufen (der Aufrufer `fuettere` haelt ihn).
        Nach Antwortbeginn verlangt hauptmodell `small=false` auf derselben
        erkannten Anbieter-Zeile (W7b §C/H2); der Anlauf bleibt unveraendert.

        STRENG additiv (Reissleine 2026-09-02, verengt nicht aufgehoben): allein
        der SIGNAL-Riegel (`_klassifiziere` -> KLASSE_BLEIBEND) darf einen Treffer
        setzen — der Wiederholungs-Riegel (`_zeile`) und die Aktivitaets-
        Auffrischung bleiben AUSSEN vor. `_klassifiziere` verlangt fuer die
        Konto-Absage ohnehin `ist_anbieter_zeile` (die `_ANBIETER_KANAL`-Merkmale)
        — gesunder Debug-stderr ohne diese Signatur setzt hier nie einen Treffer.
        Ein strukturiertes CLI speist seinen stdout ueber `notiere_ereignis`
        (JSONL), nie hierher; `self._rest[strom]` wird fuer es also ausschliesslich
        hier befuellt (kein Konflikt mit dem Notbetriebs-Riegel-Puffer). Der
        gesetzte grund_code `kontingent_erschoepft` fuehrt den Fall ueber die
        bestehende Konto-Achse (`ist_anbieter_absage`/`_merke_kontingent_sperren`)
        korrekt als Infra/Klasse (a)."""
        puffer = self._rest[strom] + chunk
        zeilen = puffer.split("\n")
        self._rest[strom] = zeilen.pop()
        for zeile in zeilen:
            if not zeile.strip():
                continue
            klasse, grund_code = self._klassifiziere(zeile, strom)
            if (klasse == KLASSE_BLEIBEND and
                    (not hauptmodell or
                     (grund_code == "kontingent_erschoepft" and
                      re.search(r"\bsmall=false\b", zeile)))):
                self._treffer = Treffer(grund_code, zeile.strip(), klasse,
                                        "signal")
                return
        # Rest ohne Zeilenumbruch (ein Fehlertext ohne abschliessendes "\n", der
        # danach haengt) — nur der SIGNAL-Riegel, symmetrisch zum Restpuffer-Pfad
        # in `fuettere`; der Wiederholungs-Riegel bleibt bewusst aussen vor.
        rest = self._rest[strom]
        if rest and self._treffer is None:
            klasse, grund_code = self._klassifiziere(rest, strom)
            if (klasse == KLASSE_BLEIBEND and
                    (not hauptmodell or
                     (grund_code == "kontingent_erschoepft" and
                      re.search(r"\bsmall=false\b", rest)))):
                self._treffer = Treffer(grund_code, rest.strip(), klasse,
                                        "signal")

    def _zeile(self, zeile, strom):
        """Eine vollstaendige Zeile durch Signal- und Wiederholungs-Riegel."""
        if not zeile.strip():
            return
        self._zeilen_gesamt += 1
        klasse, grund_code = self._klassifiziere(zeile, strom)

        # --- Riegel 1: Signal ---------------------------------------------
        # bleibend -> sofort. transient -> NUR zaehlen (D2: ein Werkzeug, das
        # kurz ueberlastet ist und dann weiterarbeitet, ist gesund).
        if klasse == KLASSE_BLEIBEND and self._treffer is None:
            self._treffer = Treffer(grund_code, zeile.strip(), klasse, "signal")
            return

        # --- Riegel 2: Wiederholung — NUR auf fehler-artigen Zeilen ---------
        # WURZEL-FIX (Gegencheck-Blocker F1, 2026-07-28). `normalisiere()`
        # ersetzt JEDE Ziffer durch '#', damit Zeitstempel zwei gleiche
        # Fehlermeldungen nicht kuenstlich unterscheiden. Nebenwirkung: eine
        # voellig gesunde Fortschrittszeile kollabiert genauso —
        # "compiling module 1 of 500" und "... 2 of 500" werden BEIDE zu
        # "compiling module # of ###". Ein normaler Bau wurde damit nach der
        # VIERTEN Datei als `kreist` abgeschossen (selbst nachgemessen).
        #
        # Der Riegel heisst Wiederholungs-Riegel, weil er einen Prozess fangen
        # soll, der sich in einem FEHLER dreht. Fortschritt ist kein Fehler.
        # Also zaehlen nur fehler-artige Zeilen (`_ist_fehlerartig`).
        #
        # Nicht-fehler-artige Zeilen werden WEDER gezaehlt NOCH setzen sie
        # zurueck — sie werden fuer diesen Riegel schlicht ignoriert. Das ist
        # wichtig und am echten Mitschnitt belegt: im gemessenen Vorfall standen
        # zwischen den ERROR-Zeilen durchgehend INFO-Zeilen
        # (MESSUNG_2026-07-24_gpt56sol_limit.log). Wuerden die zuruecksetzen,
        # haette der Riegel im echten Vorfall NIE gegriffen.
        #
        # BEWUSST GETRAGENE LUECKE (P0 „keine stillen Limits"): ein kreisender
        # Prozess, dessen Meldung KEIN Fehler-Wort traegt, wird von diesem Riegel
        # nicht mehr gefangen. Dann tragen Signal-Riegel (bekannter Text),
        # Stille-Riegel und — falls ein Aufrufer sie setzt — die Zeit-Notbremse.
        # Der Preis ist bewusst: lieber ein Fall ungefangen als jeder gesunde
        # Bau abgeschossen.
        if not _ist_fehlerartig(zeile):
            return

        # --- W-RIEGEL-2 (Weg A): ZWEITE Bedingung — Meldungsform-Tor ----------
        # Fehler-artig allein genuegt nicht mehr. Gezaehlt wird nur, was ausser-
        # dem als Werkzeug-Meldung erkennbar ist (`_ist_meldungsform`) ODER schon
        # als Signal eingeordnet wurde. `klasse` ist oben (:724) bereits berechnet.
        #
        # Signal-Ausnahme (Pflichtbestandteil, nicht Kuer): ein erkanntes Signal
        # (klasse != UNBEKANNT) passiert das Tor IMMER. Ohne sie liefe das
        # A1-Loch wieder auf — eine nackte transiente Wiederhol-Absage (Ausnahme-
        # Name + Versuchszahl, ohne Stufen-Feld/Zeitstempel/Praefix) traegt keine
        # Meldungsform und wuerde sonst nicht mehr gezaehlt (Abnahmefall 2).
        # Bleibende Signale sind an dieser Stelle schon oben (:729) abgeraeumt;
        # hier tragen die transienten die Ausnahme.
        #
        # Wirkung: Quelltext aus dem vorgelegten Diff, der ein Fehler-Wort nur
        # TRAEGT (Beleg-Zeilen G/H), passiert das Tor nicht mehr — der Fehlalarm,
        # den diese Welle repariert (belegte Faelle A/B). Kein neuer Grenzwert.
        signal_erkannt = klasse != KLASSE_UNBEKANNT
        if not (signal_erkannt or _ist_meldungsform(zeile)):
            return

        # --- Fortschritts-Merkmal (Bau-Auflage A1) + ZEITFENSTER (Etappe 1b) -
        # Fortschritt = eine Signatur, die in diesem Lauf noch NIE dagewesen
        # ist. Sie setzt ALLE Zaehler zurueck: das Werkzeug hat etwas Neues
        # produziert, es wiederholt sich also gesund und kreist nicht.
        # Kreisen = dieselbe Signatur haeuft sich DICHT, ohne dass dazwischen
        # etwas Neues kam. "Dicht" heisst: die Vorkommen liegen innerhalb des
        # Fensters; aeltere Vorkommen zaehlen nicht mehr mit. Ohne diesen
        # Zeitbezug wurde ein gesunder Heartbeat (dieselbe Zeile alle 30 s)
        # nach 2 Minuten abgeschossen (Massstab §6.2).
        jetzt = self._time()
        sig = signatur(zeile, self.signatur_hash_len)
        if self.gesehen_max and len(self._gesehen) >= self.gesehen_max:
            # Gedaechtnis-Deckel (GESEHEN_MAX): nur erreichbar, wenn sehr viele
            # VERSCHIEDENE Zeilen kamen — also nachweislich Fortschritt.
            self._gesehen.clear()
            self._zaehler.clear()
        if sig not in self._gesehen:
            self._gesehen.add(sig)
            self._zaehler.clear()
            self._zaehler[sig] = [jetzt]
            return
        if klasse == KLASSE_TRANSIENT:
            grenze = self.wiederholung_transient_max
            fenster = self.wiederholung_transient_fenster_s
        else:
            grenze = self.wiederholung_max
            fenster = self.wiederholung_fenster_s
        stempel = self._zaehler.get(sig) or []
        if fenster and fenster > 0:
            aeltestes = jetzt - fenster
            stempel = [t for t in stempel if t >= aeltestes]
        stempel.append(jetzt)
        # Speicher-Deckel: mehr als `grenze` Stempel braucht niemand — die
        # Entscheidung faellt allein an der Grenze. (Das Fenster begrenzt die
        # Liste ohnehin, aber nicht bei fenster=0/sehr schneller Ausgabe.)
        if grenze > 0 and len(stempel) > grenze:
            stempel = stempel[-grenze:]
        self._zaehler[sig] = stempel
        if len(stempel) >= grenze and self._treffer is None:
            self._treffer = Treffer(GRUND_KREIST, zeile.strip(), klasse,
                                    "wiederholung")

    def _klassifiziere(self, zeile, strom):
        for rx, code, klasse, _herkunft in self._signale:
            if rx.search(zeile):
                # Absichtlich am heutigen Grund-Code, nicht an KLASSE_BLEIBEND:
                # ein kuenftiger bleibender Eintrag erbt diese Anbieter-Bedingung
                # nicht automatisch. `strom` wird mitgefuehrt, entscheidet aber
                # nicht; massgeblich sind die Merkmale der Zeile selbst.
                #
                # PREIS, offen benannt (Audit-Blocker SYS-PULS-KANAL-01 W2,
                # 2026-08-15): Traegt eine ECHTE Anbieter-Absage die Merkmale
                # NICHT -- eine nackte Fehlerzeile ohne Protokoll-Umgebung --,
                # sieht der Signal-Riegel sie ab hier NICHT MEHR. Der Lauf endet
                # dann nicht sofort, sondern erst ueber den Stille-Riegel.
                # Wie lange das dauert, haengt davon ab, ob das Modell schon
                # geantwortet hatte (seit E4 an `antwort_begonnen` gemessen):
                #   * antwort_begonnen == True ->
                #     STILLE_MAX = 900 s (15 min);
                #   * antwort_begonnen == False -- der Normalfall bei leerem Konto --
                #     -> max(ANLAUF_STILLE_MAX, STILLE_MAX) = 1800 s (30 min).
                # Der unguenstigere Fall ist damit der wahrscheinlichere.
                # Das ist der bewusste Tausch dieser Welle: LAUT UND FALSCH
                # gegen LEISE UND LANGSAM. Ein Falschurteil entsteht dabei
                # nicht -- ein Lauf ohne Antwort gilt weiterhin als Ausfall,
                # nie als GO. Gegenprobe zum Nutzen: vier belegte Fehlalarme
                # und drei gestorbene Bau-Laeufe standen auf der anderen Seite.
                if (code == _ANBIETER_ABSAGE_GRUND_CODE
                        and not ist_anbieter_zeile(zeile)):
                    return KLASSE_UNBEKANNT, None
                # SYS-PULS-KANAL-01 W7: bei Werkzeugen mit gemessener
                # Kanal-Trennung zaehlt die Absage nur aus dem Protokoll-Kanal.
                # Auf dem Antwort-Kanal schreibt das Modell; Preis siehe W2 oben.
                if (code == _ANBIETER_ABSAGE_GRUND_CODE
                        and self._cli in KANAL_GETRENNT_CLIS
                        and strom != "stderr"):
                    return KLASSE_UNBEKANNT, None
                return klasse, code
        return KLASSE_UNBEKANNT, None

    # -- Abfrage ----------------------------------------------------------- #

    def _stille_budget(self):
        """Effektives Stille-Budget je nach Phase (W-RIEGEL-1, 2026-08-11).

        MUSS unter self._lock gerufen werden.

        Der Stille-Riegel konnte 'arbeitet leise' nicht von 'haengt'
        unterscheiden und tötete gesunde Lang-Denker kurz vor der ersten
        Antwort. Die Phase entscheidet seit SYS-HERKUNFT-01 E4 die E1-Kennung
        `antwort_begonnen` — gesetzt GENAU vom ersten echten Modellantwort-
        Ereignis (`notiere_ereignis`, kind=model_text), NICHT von einem beliebigen
        stdout-Byte. Vor E4 war der Umschalter `bytes_stdout > 0`; damit galt schon
        ein step_start-/Werkzeug-Byte auf stdout faelschlich als 'Antwort begonnen'
        und halbierte die Anlauf-Frist (1800 -> 900 s). Die Werte bleiben
        unveraendert, nur die Entscheidungsquelle ist repariert.

          antwort_begonnen == False -> Anlauf: noch keine Modellantwort. Ein
             Start-Banner, ein step_start oder ein Werkzeug-Ereignis zaehlt NICHT
             als Antwort. Budget = max(anlauf_stille_max, stille_max), damit ein
             bewusst hochgesetztes --stille-max nie kleiner wirkt als der Floor.
          antwort_begonnen == True  -> Abriss: die Modellantwort hat begonnen,
             dann Stille -> der Haenger-Verdacht ist berechtigt. Budget bleibt bei
             stille_max.

        Ein Wert <= 0 ODER ein nicht-endlicher Wert (nan, inf, -inf) schaltet
        BEIDE Phasen ab — der '0 = aus'-Vertrag bleibt unveraendert. Negative
        Werte galten VOR W-RIEGEL-1 ebenfalls als 'aus' (der alte Code pruefte
        `stille_max > 0`); diese Bedeutung bleibt erhalten (Gegencheck-Blocker
        W-RIEGEL-1-A). `nan` fiel unter der `<= 0`-Bedingung DURCH (`nan <= 0`
        ist False, `not nan` ist False) und aktivierte im Anlauf per
        max(1800, nan) = 1800 versehentlich den Riegel — gefangen durch
        math.isfinite (Gegencheck-Blocker W-RIEGEL-1-B). BEWUSST NICHT 'Prozess
        lebt noch' als Kriterium (davon wurde dieses Modul weggebaut, Modul-Kopf).

        `inf` bedeutete vorher 'Riegel praktisch nie' (`inf > 0` war wahr, die
        Schwelle wurde nie erreicht); mit isfinite wird daraus ausdruecklich
        'aus'. Das ist dasselbe beobachtbare Verhalten, nur ehrlicher benannt.

        anlauf_stille_max braucht keinen eigenen <= 0-Schutz: der Anlauf-Zweig
        liefert max(anlauf_stille_max, stille_max) — ein negativer Anlauf-Wert
        wirkt dort NICHT, sondern faellt durch max() auf stille_max zurueck.
        Den Abriss-Zweig beruehrt anlauf_stille_max ohnehin nicht. ABER max()
        faengt nicht-endliche Werte NICHT ab: max(nan, 900) ist nan (Python
        order-abhaengig), max(inf, 900) ist inf. Ein nicht-endlicher Anlauf-Wert
        wird darum VOR dem max() auf stille_max zurueckgesetzt — derselbe
        Gedanke wie bei negativen Werten, nur fuer Nicht-Endlichkeit statt
        Vorzeichen (Gegencheck-Blocker W-RIEGEL-1-B).
        """
        # "<= 0 = aus" UND "nicht-endlich = aus" fuer BEIDE Phasen (Vertrag
        # unveraendert). Ein bloszes `not self.stille_max` wuerde -1 als truthy
        # durchlassen und per max() den ANLAUF-Floor (1800 s) liefern -- ein
        # Aufruf, der die Bremse abschaltet (wie vor der Welle ueber
        # `stille_max > 0`), wuerde sie damit versehentlich EINschalten
        # (Gegencheck-Blocker W-RIEGEL-1-A). `nan <= 0` ist False und `not nan`
        # ist False -- beides fiel DURCH und aktivierte den Anlauf-Floor; mit
        # math.isfinite ist nan/inf/-inf gefangen (Gegencheck-Blocker
        # W-RIEGEL-1-B). `inf` bedeutete vorher 'Riegel praktisch nie' (inf > 0
        # war wahr, die Schwelle wurde nie erreicht); mit isfinite wird daraus
        # ausdruecklich 'aus' -- dasselbe beobachtbare Verhalten, nur ehrlicher
        # benannt.
        if not math.isfinite(self.stille_max) or self.stille_max <= 0:
            return 0.0
        if self.antwort_begonnen:                        # E4: Achse = Kennung,
            return self.stille_max                       # Abriss   nicht bytes_stdout
        # Anlauf: max(anlauf_stille_max, stille_max). Auch anlauf_stille_max
        # braucht den Finite-Schutz: max(nan, 900) liefert nan (Python
        # order-abhaengig), max(inf, 900) liefert inf -- beides verfaelscht
        # das Budget. Ein nicht-endlicher Anlauf-Wert gilt als 'nicht gesetzt'
        # und faellt auf stille_max zurueck (derselbe Gedanke wie bei
        # negativen Werten, nur fuer Nicht-Endlichkeit statt Vorzeichen).
        anlauf = self.anlauf_stille_max
        if not math.isfinite(anlauf):
            anlauf = self.stille_max
        return max(anlauf, self.stille_max)                  # Anlauf

    def pruefe(self):
        """None (weiterlaufen) oder `Treffer`. Kein Exit-Code (D5).

        Signal- und Wiederholungs-Riegel rasten schon beim Fuettern ein; hier
        kommt der zeitbasierte STILLE-Riegel dazu — er misst UNTAETIGKEIT, nicht
        Gesamtdauer. Das Budget ist phasenabhaengig (Anlauf/Abriss, siehe
        `_stille_budget`); der Treffer traegt denselben grund_code (`still`),
        aber die Belegzeile nennt den Fall, damit der Grund im Protokoll
        unterscheidbar ist (W-RIEGEL-1).
        """
        with self._lock:
            if self._treffer is not None:
                return self._treffer
            budget = self._stille_budget()
            if budget and (self._time() - self.last_activity_at) >= budget:
                if self.antwort_begonnen:                # E4: Achse = Kennung
                    variante = "still (Abriss, Antwort begonnen)"
                else:
                    variante = "still (Anlauf, noch keine Antwort)"
                self._treffer = Treffer(
                    GRUND_STILL, variante, KLASSE_UNBEKANNT, "stille")
                return self._treffer
            return None

    def zustand(self):
        """`arbeitet` | `steht` | `blockiert` — die maschinelle Unterscheidung,
        die Massstab §2.4 vom aufrufenden Prozess verlangt."""
        with self._lock:
            if self._treffer is not None:
                return ZUSTAND_BLOCKIERT
            budget = self._stille_budget()
            ruhe = self._time() - self.last_activity_at
            if budget and ruhe >= budget * self.stille_steht_anteil:
                return ZUSTAND_STEHT
            return ZUSTAND_ARBEITET

    def ruhe_s(self):
        """Sekunden seit dem letzten Byte auf einem der beiden Stroeme."""
        with self._lock:
            return self._time() - self.last_activity_at

    def als_dict(self):
        """Der Inhalt der Puls-Datei. Lauf-lokal, ueberlebt den Lauf NICHT."""
        with self._lock:
            treffer = self._treffer
            return {
                "zustand": self.zustand_ohne_lock(),
                "bytes_stdout": self.bytes_stdout,
                "bytes_stderr": self.bytes_stderr,
                "last_activity_at": self.last_activity_at,
                "started_at": self.started_at,
                # PID des FREMD-CLI (nicht des Adapters). Der Aufrufer braucht
                # sie, um den Enkel beim Abbruch ueberhaupt adressieren zu
                # koennen — auf POSIX sitzt er in einer EIGENEN Session
                # (`setze_fremd_pid`). None = noch nicht bekannt.
                "fremd_pid": self.fremd_pid,
                "ruhe_s": round(self._time() - self.last_activity_at, 3),
                "zeilen": self._zeilen_gesamt,
                # SYS-HERKUNFT-01 E1/E4: im Puls-Zustand gefuehrt und seit E4 die
                # Achse der Stille-Phasenwahl (`_stille_budget`).
                "antwort_begonnen": self.antwort_begonnen,
                "treffer": treffer.als_dict() if treffer is not None else None,
                "geschrieben_at": time.time(),
            }

    def zustand_ohne_lock(self):
        """Nur fuer `als_dict` (Schloss ist dort bereits gehalten)."""
        if self._treffer is not None:
            return ZUSTAND_BLOCKIERT
        budget = self._stille_budget()
        ruhe = self._time() - self.last_activity_at
        if budget and ruhe >= budget * self.stille_steht_anteil:
            return ZUSTAND_STEHT
        return ZUSTAND_ARBEITET


# --------------------------------------------------------------------------- #
# Puls-Datei — lauf-lokal, atomar geschrieben, TOLERANT gelesen.
# Kein Schloss, keine geteilte Datei: der Heisspfad schreibt in seine EIGENE
# Datei (deshalb ist ein 2-Sekunden-Takt keine Diskussion wert). Die frühere Sperrtafel
# bekam spaeter hoechstens einen Zeiger — hier wird nichts geteilt.
# --------------------------------------------------------------------------- #

ERSETZ_VERSUCHE = 8
"""Wie oft das atomare Ersetzen der Puls-Datei wiederholt wird.

Wert: 8 · Quelle: BELEGT als Notwendigkeit (Windows), Zahl ⚠ BAUCH.
Grund: unter Windows scheitert `os.replace` mit `PermissionError [WinError 5]`,
solange ein anderer Prozess die Zieldatei geoeffnet hat — genau die Lage, die
hier der Normalfall ist (Adapter schreibt im Takt, Aufrufer liest im Takt).
Nachgewiesen in tests/test_adapter_puls.py (der Fehler trat beim ersten Lauf
reproduzierbar auf).
Konsequenz zu klein: einzelne Puls-Aktualisierungen fallen aus — der Aufrufer
sieht kurz einen aelteren Stand (nie einen halben). Zu gross: der Schreiber
haelt sich laenger im Wiederholen auf.
"""

ERSETZ_PAUSE_S = 0.01
"""Erste Pause zwischen zwei Ersetz-Versuchen; sie verdoppelt sich je Versuch.
Wert: 0,01 s · Quelle: ⚠ BAUCH.
Konsequenz: 8 Versuche summieren sich auf max. ~2,5 s — in derselben
Groessenordnung wie der Puls-Takt (2 s), der Schreiber kommt also nicht in
Rueckstand. Schlaegt auch der letzte Versuch fehl, faellt EIN Puls-Update aus
(best-effort, auf stderr gemeldet): der Leser sieht kurz einen aelteren Stand,
nie einen halben."""


def schreibe_puls(pfad, daten):
    """Puls-Datei atomar ueberschreiben (temp + os.replace).

    `daten` ist ein `Puls` oder ein dict. Fehler beim Schreiben sind NICHT fatal
    (der Puls ist Beobachtung, kein Korrektheits-Tor) — sie werden auf stderr
    gemeldet und mit False quittiert.
    """
    if hasattr(daten, "als_dict"):
        daten = daten.als_dict()
    pfad = os.fspath(pfad)
    ordner = os.path.dirname(os.path.abspath(pfad)) or "."
    tmp = None
    try:
        os.makedirs(ordner, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".puls-", suffix=".tmp", dir=ordner)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(daten, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        # os.replace ist atomar — unter Windows aber nur, wenn das Ziel gerade
        # von niemandem geoeffnet ist. Deshalb ein paar kurze Wiederholungen
        # (Werte + Begruendung: ERSETZ_VERSUCHE / ERSETZ_PAUSE_S).
        for versuch in range(ERSETZ_VERSUCHE):
            try:
                os.replace(tmp, pfad)
                return True
            except OSError:
                if versuch == ERSETZ_VERSUCHE - 1:
                    raise
                time.sleep(ERSETZ_PAUSE_S * (2 ** versuch))
    except Exception as exc:  # Beobachtung, nie fatal fuer den Lauf
        sys.stderr.write("[puls] Schreiben fehlgeschlagen (best-effort): %s\n" % exc)
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
        return False


def lies_puls(pfad):
    """dict oder None. TOLERANT: fehlende, leere, halb geschriebene oder kaputte
    Datei -> None. Der Leser stuerzt NIE ab (er ist ein anderer Prozess und darf
    an einer Beobachtungsdatei nicht scheitern)."""
    try:
        with open(os.fspath(pfad), "r", encoding="utf-8") as fh:
            roh = fh.read()
    except (OSError, ValueError):
        return None
    if not roh.strip():
        return None
    try:
        daten = json.loads(roh)
    except (ValueError, UnicodeDecodeError):
        return None
    return daten if isinstance(daten, dict) else None


def puls_fremd_pid(daten):
    """Die Fremd-CLI-PID aus einem gelesenen Puls-dict — oder None.

    TOLERANT wie `lies_puls`: fehlendes Feld, None, Unsinn oder ein alter Puls
    ohne das Feld liefern None. None heisst "nicht belegbar", NICHT "kein
    Enkel" — wer damit killt, darf nichts bestaetigen.
    """
    if not isinstance(daten, dict):
        return None
    roh = daten.get("fremd_pid")
    try:
        pid = int(roh)
    except (TypeError, ValueError):
        return None
    return pid if pid > 0 else None


def loesche_puls(pfad):
    """Puls-Datei entfernen (Lebensende des Laufs). Fehler still — die Datei ist
    lauf-lokal und darf keinen Abschluss blockieren."""
    try:
        os.unlink(os.fspath(pfad))
        return True
    except OSError:
        return False


# --------------------------------------------------------------------------- #
# Klartext fuer Menschen — EINMAL hier, nicht in jedem Aufrufer nachgebaut.
# `fortschritt_*` ist die Anzeige WAEHREND des Laufs (Puls-Datei), `grund_text`
# die Meldung DANACH (Envelope-`meta`). Beide reden ueber dieselben Felder,
# darum stehen sie nebeneinander (Ein-Werkzeug-Prinzip: build.py,
# panel_plan_dispatch.py und spaeter gegencheck.py benutzen genau diese zwei
# Funktionen, keine eigene Formatierung).
# --------------------------------------------------------------------------- #

def fortschritt_zeile(daten):
    """Eine knappe Fortschrittszeile aus dem Inhalt der Puls-Datei.

    `daten` = das dict aus `lies_puls` (oder None/kaputt -> None, der Aufrufer
    schweigt dann einfach). Form: `arbeitet · Antwort 12,4 kB · Protokoll 0,0 kB · 3 s still`.
    """
    # SYS-PULS-KANAL-01 W5: Antwort/Protokoll folgt dem gemessenen OpenCode-Kanal;
    # andere CLIs sind ungemessen und eine spaetere Welle muss abweichende Labels anpassen.
    if not isinstance(daten, dict):
        return None

    # SYS-PULS-KANAL-01 W5, Audit-Punkt 2: Die Anzeige bleibt soft und darf nie werfen.
    # Vorher war sie an dieser Stelle hart; das verbessert den Bestand, keine eigene Regression.
    # Wie bei _stille_budget werden nicht-endliche Werte als neutraler Wert 0 behandelt.
    # Byte-Zaehler wachsen nur; negative Werte gelten daher als beschaedigt (SYS-PULS-KANAL-01 W5, Audit-Runde 2 Punkt 9).
    # Auch minus null gilt als beschaedigt, weil sie sonst mit Minuszeichen angezeigt wuerde (SYS-PULS-KANAL-01 W5, Audit-Runde 3).
    def _byte_zahl(wert):
        try:
            zahl = float(wert)
        except (TypeError, ValueError, OverflowError):
            return 0
        return zahl if math.isfinite(zahl) and zahl > 0 else 0

    bytes_stdout = _byte_zahl(daten.get("bytes_stdout"))
    bytes_stderr = _byte_zahl(daten.get("bytes_stderr"))
    zustand = daten.get("zustand") or "?"
    teile = [str(zustand),
             ("Antwort %.1f kB" % (bytes_stdout / 1000.0)).replace(".", ","),
             ("Protokoll %.1f kB" % (bytes_stderr / 1000.0)).replace(".", ",")]
    ruhe = daten.get("ruhe_s")
    if isinstance(ruhe, (int, float)):
        teile.append("%.0f s still" % ruhe)
    treffer = daten.get("treffer")
    if isinstance(treffer, dict) and treffer.get("grund_code"):
        teile.append("Grund: %s" % treffer["grund_code"])
    return " · ".join(teile)


FORTSCHRITT_ABSTAND_S = 10.0
"""Mindestabstand zwischen zwei gleichlautenden Fortschrittszeilen.

Wert: 10 s · Quelle: ⚠ BAUCH — keine Messung; gewaehlt, damit ein langer Lauf
das Log nicht mit identischen Zeilen im Puls-Takt (2 s) flutet.
Konsequenz zu klein: mehr Rauschen im stderr des Aufrufers. Zu gross: ein
Mensch sieht seltener, dass der Lauf noch lebt. Ein ZUSTANDS-WECHSEL
(arbeitet->steht->blockiert) wird IMMER sofort gemeldet, unabhaengig davon.
"""


def fortschritt_melder(praefix="[puls]", strom=None,
                       mindest_abstand_s=FORTSCHRITT_ABSTAND_S,
                       time_fn=time.monotonic):
    """Baut die `on_tick`-Funktion fuer `warte_beobachtet`.

    Sie schreibt die Fortschrittszeile auf **stderr** (nie stdout — dort liegen
    bei allen Aufrufern maschinenlesbare Ergebnisse). Gemeldet wird der ERSTE
    Takt, jeder Zustands-/Grund-WECHSEL und sonst hoechstens alle
    `mindest_abstand_s` Sekunden.

    `strom` wird absichtlich erst beim Schreiben aufgeloest (Default
    `sys.stderr`), damit ein umgelenktes stderr im Test greift.
    """
    gedaechtnis = {"zeit": None, "kern": None}

    def _tick(daten):
        zeile = fortschritt_zeile(daten)
        if zeile is None:
            return
        treffer = daten.get("treffer")
        kern = (daten.get("zustand"),
                treffer.get("grund_code") if isinstance(treffer, dict) else None)
        jetzt = time_fn()
        erste = gedaechtnis["zeit"] is None
        gewechselt = kern != gedaechtnis["kern"]
        faellig = (not erste) and (jetzt - gedaechtnis["zeit"]) >= mindest_abstand_s
        if not (erste or gewechselt or faellig):
            return
        gedaechtnis["zeit"] = jetzt
        gedaechtnis["kern"] = kern
        ziel = strom if strom is not None else sys.stderr
        try:
            ziel.write("%s %s\n" % (praefix, zeile))
            ziel.flush()
        except Exception:      # Anzeige, nie fatal fuer den Lauf
            pass

    return _tick


def grund_text(quelle, beleg_max=300):
    """Der vom Adapter gemeldete Abbruch-Grund als EINE Klartext-Zeile.

    `quelle` = das `meta`-Objekt der Adapter-Envelope (oder irgendein dict, das
    dieselben Felder flach traegt). Liefert "" wenn nichts Nennenswertes
    drinsteht — dann meldet der Aufrufer wie bisher.

    Zweck (Bau-Auflage A2): der Grund reist im Beipack (`meta`), NICHT im
    Exit-Code (D5). Damit ein Mensch im Log `kontingent_erschoepft` liest statt
    "Lauf-Fehler", muss jeder Aufrufer ihn in SEINE Meldung uebernehmen — und
    zwar mit demselben Wortlaut. Deshalb steht die Formulierung hier, einmal.
    """
    if not isinstance(quelle, dict):
        return ""
    teile = []
    if quelle.get("abbruch_grund"):
        teile.append("Grund: %s" % quelle["abbruch_grund"])
    if quelle.get("run_status"):
        teile.append("Lauf-Status: %s" % quelle["run_status"])
    if quelle.get("zustand"):
        teile.append("Zustand: %s" % quelle["zustand"])
    beleg = (quelle.get("abbruch_beleg") or "").strip()
    if beleg:
        teile.append("Beleg: %s" % beleg[:beleg_max])
    return " · ".join(teile)


# --------------------------------------------------------------------------- #
# Prozessgruppe + Baum-Kill — EINE Stelle fuer alle Aufrufer.
#
# WOZU (Hans-Ebene): Wenn ein Aufrufer abbricht, killt er bisher nur seinen
# direkten Untergebenen (`cli_adapter.py`). Das Fremd-CLI, das DER wiederum
# gestartet hat, laeuft weiter und haelt genau das Modell-Kontingent besetzt,
# das der Abbruch schuetzen sollte. Zwei Haelften gehoeren dafuer zusammen:
# beim START eine eigene Prozessgruppe (`prozessgruppe_kwargs`), beim ENDE ein
# Kill auf den ganzen Baum (`kill_baum`). Nur zusammen wirken sie.
#
# EIN-WERKZEUG-PRINZIP: Der Text von `kill_baum` stammt woertlich aus
# `panel_plan_dispatch.py::_kill_tree` (Fix-Runde 2, Fund 6). Er stand im Repo
# mehrfach; `panel_plan_dispatch._kill_tree` delegiert seit
# W-NEU-ADAPTER-ZUSTAND-1b hierher, `gegencheck._ProzessRegister` benutzt diese
# Funktion direkt. (Die Kopien in `cli_adapter.py` und im früheren Sperrtafel-Modul standen
# NICHT in dieser Welle — sie sind als Folgepunkt notiert.)
# --------------------------------------------------------------------------- #

def prozessgruppe_kwargs():
    """Popen-Argumente, die das Kind in eine EIGENE Prozessgruppe/Session setzen.

    Windows: `CREATE_NEW_PROCESS_GROUP` · sonst: `start_new_session=True`.
    Muster woertlich aus `panel_plan_dispatch.py:314-318`.

    Ohne diese Argumente ist `kill_baum` auf POSIX zahnlos bis gefaehrlich: das
    Kind haengt dann in der Prozessgruppe des AUFRUFERS, ein `killpg` wuerde den
    Aufrufer selbst mit abschiessen (`kill_baum` faengt das ab und killt dann nur
    das direkte Kind — der Baum bleibt in diesem Fall ungefangen).
    """
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


# SCHWELLE (W-NEU-ADAPTER-ZUSTAND-1b, Fix-Runde 3): wie lange nach einem Kill
# auf den Tod des direkten Kindes gewartet wird, bevor er als NICHT bestaetigt
# gilt.
#   Wert:        KILL_NACHPRUEF_S = 0.5 s, im Takt KILL_NACHPRUEF_TAKT_S = 0.05 s.
#   Quelle:      EIGENE MESSUNG 2026-07-28 (12 Runden, echter Zwei-Ebenen-Baum
#                Eltern->Kind, Windows, `taskkill /T /F` gefolgt von `poll()`
#                im 5-ms-Takt): Spanne bis zum sichtbaren Tod des direkten
#                Kindes min 0.140 s / median 0.141 s / MAX 0.188 s, taskkill-rc
#                in allen Runden 0. 0.5 s ist damit rund die 2.7-fache
#                Reserve auf den schlechtesten gemessenen Fall. Der Takt 0.05 s
#                liegt weit ueber der Messaufloesung und unter der Spanne.
#                Beleg: Archiv (Altbaum plan) temp_reports/panel/messungen/MESSUNG_2026-07-28_killdauer.md
#                (vorher ⚠ BAUCH — der Wert war geschaetzt; die Messung hat ihn
#                bestaetigt, nicht ersetzt). NICHT gemessen: der POSIX-Pfad
#                (`SIGKILL`/`killpg`) — diese Maschine ist Windows. Dort gilt
#                der Wert weiter als uebernommene Schaetzung.
#   Konsequenz:  zu KURZ -> ein tatsaechlich gelungener Kill wird als "nicht
#                bestaetigt" gemeldet (laute Falsch-Warnung, kein Schaden am
#                Ablauf). Zu LANG -> jeder fehlgeschlagene Kill kostet den
#                Abbruch-Pfad diese Spanne pro Prozess (bei zwei Pruefern also
#                bis 2x). Beide Richtungen sind harmlos gegenueber dem Fehler,
#                den diese Schwelle aufdeckt (unbemerkter Haenger ohne
#                Zeitgrenze). Jeder Aufrufer kann sie per `nachpruef_s`
#                ueberschreiben; `0` heisst "genau einmal pollen, nicht warten".
KILL_NACHPRUEF_S = 0.5
KILL_NACHPRUEF_TAKT_S = 0.05


# --------------------------------------------------------------------------- #
# Enkel-Lage: was ueber die NACHKOMMEN des direkten Kindes belegt ist.
# Der Enkel ist im Adapter-Weg das eigentliche Fremd-CLI — der Prozess, um
# dessentwillen die ganze Beobachtungs-Welle gebaut wurde.
# --------------------------------------------------------------------------- #
ENKEL_UNBEKANNT = "unbekannt"
"""Keine Enkel-PID gemeldet (Puls noch ohne Feld / Lauf gerade gestartet).
NICHT "kein Enkel" — nur "nicht belegbar"."""
ENKEL_ABGEDECKT = "abgedeckt"
"""Windows: `taskkill /T` war erfolgreich (nicht einzeln quittiert), oder
bei rc != 0 belegt der leere, vor dem Fortsetzen zugewiesene Job das Nachkommen-Ende."""
ENKEL_GEKILLT = "gekillt"
"""POSIX: die EIGENE Prozessgruppe des Enkels wurde zusaetzlich gekillt."""
ENKEL_FEHLSCHLAG = "fehlschlag"
"""Enkel-PID war bekannt, der Zusatz-Kill scheiterte oder wurde aus
Sicherheitsgruenden verweigert (Identitaet nicht belegbar)."""
ENKEL_NICHT_ADRESSIERT = "nicht_adressiert"
"""Enkel-PID war bekannt, konnte aber nicht sicher adressiert werden (Windows
ohne gelaufenes Baum-Kommando: kein Prozess-Handle, PID-Wiederverwendung nicht
ausschliessbar)."""

_ENKEL_TEXT = {
    ENKEL_UNBEKANNT: "Nachkommen adressiert, nicht einzeln quittiert",
    ENKEL_ABGEDECKT: "Nachkommen adressiert, nicht einzeln quittiert",
    ENKEL_GEKILLT: "Fremd-CLI zusaetzlich in seiner eigenen Gruppe gekillt",
    ENKEL_FEHLSCHLAG: "Fremd-CLI NICHT gekillt",
    ENKEL_NICHT_ADRESSIERT: "Fremd-CLI NICHT adressiert",
}


class KillErgebnis:
    """Ergebnis EINES Baum-Kill-Versuchs — sagt die Wahrheit statt immer "ja".

    Felder:
      * `bestaetigt` — das DIREKTE Kind ist nachweislich tot (`proc.poll()` hat
        einen Code geliefert). Nur das entscheidet, ob ein wartender Aufrufer
        wieder freikommt.
      * `baum` — ein BAUM-Kommando (`taskkill /T` bzw. `killpg`) ist erfolgreich
        durchgelaufen ODER bei taskkill rc != 0 ist der vor dem Fortsetzen
        zugewiesene Job leer. Dieser erfasst auch verwaiste Nachkommen.
        Ein blosser `proc.kill()`-Rueckfall ist KEIN Baum-Kill:
        Enkel-Prozesse (das Fremd-CLI unter `cli_adapter`) bleiben dann am Leben.
      * `weg` — welcher Weg gegriffen hat (Kurzmarke fuer Meldung/Test).
      * `grund` — Klartext; leer, wenn alles glatt lief.
      * `enkel_status` / `enkel_grund` — was ueber die NACHKOMMEN belegt ist
        (Konstanten `ENKEL_*` oben). Fix-Runde 4: vorher gab es dazu gar keine
        Auskunft, und die Meldung behauptete trotzdem "Prozessbaum bestaetigt
        tot".

    `bool(ergebnis)` ist WAHR nur bei `voll_bestaetigt` (beides zugleich) — wer
    das Objekt wie den alten Bool-Rueckgabewert benutzt, bekommt damit die
    konservative, fail-closed Deutung. Der Enkel geht BEWUSST NICHT in
    `voll_bestaetigt` ein: sonst wuerde ein Lauf ohne gemeldete Enkel-PID
    (Normalfall der Aufrufer ohne Puls-Anbindung) zu einem Dauer-Rot, und
    "Gruen muss erreichbar bleiben".
    """

    __slots__ = ("bestaetigt", "baum", "weg", "grund", "enkel_status",
                 "enkel_grund")

    def __init__(self, bestaetigt, baum, weg, grund="",
                 enkel_status=ENKEL_UNBEKANNT, enkel_grund=""):
        self.bestaetigt = bool(bestaetigt)
        self.baum = bool(baum)
        self.weg = weg
        self.grund = grund
        self.enkel_status = enkel_status
        self.enkel_grund = enkel_grund

    @property
    def voll_bestaetigt(self):
        """Direktes Kind tot UND Baum-Kommando erfolgreich oder Job leer."""
        return self.bestaetigt and self.baum

    def __bool__(self):
        return self.voll_bestaetigt

    def __repr__(self):
        return ("KillErgebnis(bestaetigt=%r, baum=%r, weg=%r, grund=%r, "
                "enkel_status=%r, enkel_grund=%r)"
                % (self.bestaetigt, self.baum, self.weg, self.grund,
                   self.enkel_status, self.enkel_grund))

    def enkel_text(self):
        """Ein Halbsatz zur Nachkommen-Lage — immer nur so viel wie belegt."""
        if self.voll_bestaetigt and self.weg == "taskkill_rc_job_leer":
            text = "Nachkommen durch leeren Job als beendet belegt"
        else:
            text = _ENKEL_TEXT.get(self.enkel_status, "Nachkommen-Lage unbekannt")
        if self.enkel_grund:
            text += " (%s)" % self.enkel_grund
        return text

    def text(self):
        """Eine Zeile fuer die Meldung des Aufrufers — nie beschoenigend.

        WORTLAUT-RUECKSTUTZUNG (Fix-Runde 4, Blocker 2, beide Pruefer
        unabhaengig): der Erfolgsfall sagte "Prozessbaum bestaetigt tot".
        Im normalen Kommando-Pfad ist nur belegt, dass das Baum-Kommando lief
        und das DIREKTE Kind tot ist. Der Wortlaut nennt genau das, plus was
        ueber die Nachkommen wirklich belegt ist. Der Sonderpfad
        `taskkill_rc_job_leer` belegt dagegen das Ende aller Job-Mitglieder.
        """
        if self.voll_bestaetigt and self.weg == "taskkill_rc_job_leer":
            return "Job leer, direktes Kind bestaetigt tot (%s); %s" % (self.weg, self.grund)
        if self.voll_bestaetigt:
            kopf = ("Baum-Kill abgesetzt (%s), direktes Kind bestaetigt tot"
                    % self.weg)
        else:
            kopf = "NICHT bestaetigt (%s): %s" % (
                self.weg, self.grund or "kein Grund gemeldet")
        return "%s; %s" % (kopf, self.enkel_text())


def _kind_ist_weg(proc, frist, sleep_fn):
    """Pollt bis `frist` (Sekunden), ob das direkte Kind beendet ist.

    `frist=0` -> genau EIN `poll()`, kein Warten. Wirft `poll()` (kaputtes
    Handle, Attrappe ohne `poll`), gilt das als NICHT bestaetigt — eine
    Bestaetigung, die man nicht erheben kann, wird nicht behauptet.
    """
    ende = time.monotonic() + max(0.0, frist or 0.0)
    while True:
        try:
            if proc.poll() is not None:
                return True
        except Exception:
            return False
        if time.monotonic() >= ende:
            return False
        try:
            sleep_fn(KILL_NACHPRUEF_TAKT_S)
        except Exception:
            return False


def _lauf_kurz(res, grenze=200):
    """Kurzer Klartext aus einem `subprocess.run`-Ergebnis fuer die Meldung."""
    for feld in ("stderr", "stdout"):
        roh = getattr(res, feld, None)
        if not roh:
            continue
        if isinstance(roh, (bytes, bytearray)):
            roh = bytes(roh).decode("utf-8", "replace")
        roh = " ".join(str(roh).split())
        if roh:
            return " (%s: %s)" % (feld, roh[:grenze])
    return ""


def _zusatz_kill(pids, plattform, haupt, killpg_fn=None, getpgid_fn=None):
    """Die ENKEL-PIDs mitkillen. Returns (enkel_status, enkel_grund).

    WARUM ES DIESE HAELFTE BRAUCHT (Fix-Runde 4, Blocker 1 — der tragende Fund):
    `cli_adapter` startet das Fremd-CLI auf POSIX mit `start_new_session=True`
    (`cli_adapter.py:327-333`), also in einer EIGENEN Session und EIGENEN
    Prozessgruppe. Der `killpg` weiter unten geht auf die Gruppe des DIREKTEN
    Kindes — der Enkel ist dort strukturell nicht drin. Er lief nach einem
    Abbruch also weiter und verbrannte Kontingent, waehrend die Meldung
    "Prozessbaum bestaetigt tot" sagte. Auf Windows faellt das nicht auf, weil
    `taskkill /T` die Eltern-Kind-Kette ablaeuft.

    PLATTFORM-LOGIK:
      * Windows + Baum-Kommando erfolgreich oder Job leer -> `abgedeckt`,
        KEIN zweiter Kill. Nur der leere Job belegt alle Nachkommen als beendet.
      * Windows + Baum-Kommando lief NICHT (z. B. das direkte Kind war schon
        weg) -> `nicht_adressiert`. Bewusst KEIN Kill auf die blosse PID:
        ohne Prozess-Handle laesst sich die Identitaet auf Windows nicht
        pruefen, und genau das ist Blocker 3 (eine neu vergebene PID traefe
        einen fremden, gesunden Baum). Lieber laut nicht adressiert als still
        falsch gekillt.
      * POSIX -> die EIGENE Gruppe je PID killen. Identitaets-Probe davor:
        wer mit `start_new_session=True` gestartet wurde, IST Fuehrer seiner
        Gruppe (`pgid == pid`). Trifft das nicht zu, wurde die PID sehr
        wahrscheinlich neu vergeben -> kein Kill, ehrliche Meldung. Das ist
        derselbe Grundsatz wie in Blocker 3, nur mit dem einzigen Beleg, den
        POSIX ohne Handle hergibt.
    """
    sauber = []
    for roh in (pids or []):
        try:
            pid = int(roh)
        except (TypeError, ValueError):
            continue
        if pid > 0 and pid not in sauber:
            sauber.append(pid)
    if (plattform == "nt" and haupt is not None and haupt.voll_bestaetigt
            and haupt.weg == "taskkill_rc_job_leer"):
        return ENKEL_ABGEDECKT, "Job leer, alle Nachkommen beendet"
    if not sauber:
        return (ENKEL_UNBEKANNT,
                "keine Fremd-CLI-PID bekannt — der Enkel ist nicht belegbar")

    liste = ", ".join(str(p) for p in sauber)
    if plattform == "nt":
        if haupt is not None and haupt.baum:
            return (ENKEL_ABGEDECKT,
                    "taskkill /T lief die Eltern-Kind-Kette ab, PID %s" % liste)
        return (ENKEL_NICHT_ADRESSIERT,
                "PID %s bekannt, aber kein Baum-Kommando gelaufen; ohne "
                "Prozess-Handle ist die Identitaet der PID nicht pruefbar "
                "(PID-Wiederverwendung) -> bewusst kein Kill" % liste)

    import signal
    getpgid = getpgid_fn or os.getpgid
    killpg = killpg_fn or os.killpg
    sigkill = getattr(signal, "SIGKILL", getattr(signal, "SIGTERM", 15))
    try:
        eigene = getpgid(0)
    except Exception:
        eigene = None
    gekillt, offen = [], []
    for pid in sauber:
        try:
            pgid = getpgid(pid)
        except Exception as exc:
            offen.append("PID %s: Gruppe nicht ermittelbar (%s: %s) — "
                         "vermutlich schon beendet"
                         % (pid, type(exc).__name__, exc))
            continue
        if eigene is not None and pgid == eigene:
            offen.append("PID %s liegt in der Gruppe des AUFRUFERS -> killpg "
                         "waere Selbstmord, kein Kill" % pid)
            continue
        if pgid != pid:
            offen.append("PID %s ist nicht Fuehrer ihrer Gruppe (pgid=%s) -> "
                         "Identitaet nicht belegt, kein Kill" % (pid, pgid))
            continue
        try:
            killpg(pgid, sigkill)
        except Exception as exc:
            offen.append("killpg(%s) scheiterte: %s: %s"
                         % (pgid, type(exc).__name__, exc))
            continue
        gekillt.append(pid)
    if gekillt and not offen:
        return ENKEL_GEKILLT, "PID %s" % ", ".join(str(p) for p in gekillt)
    if gekillt:
        return (ENKEL_FEHLSCHLAG,
                "gekillt: %s | offen: %s"
                % (", ".join(str(p) for p in gekillt), " | ".join(offen)))
    return ENKEL_FEHLSCHLAG, " | ".join(offen)


def kill_baum(proc, nachpruef_s=None, sleep_fn=time.sleep, run_fn=None,
              plattform=None, killpg_fn=None, getpgid_fn=None,
              zusatz_pids=None, job=None):
    """Den GANZEN Prozessbaum eines gestarteten Prozesses killen.

    `proc` = ein `subprocess.Popen` (oder eine Attrappe mit `pid`/`kill`/`poll`).
    Windows: `taskkill /T /F`. Sonst: `os.killpg` auf die Prozessgruppe des
    Kindes (deshalb `prozessgruppe_kwargs` beim Start).

    Returns ein `KillErgebnis` — **nie mehr blind `True`** (Fix-Runde 3,
    Gegencheck-Blocker 2026-07-28). Der Rueckgabewert unterscheidet:
    Baum-Kommando gelaufen? · direktes Kind bestaetigt tot? · welcher Weg?

    Warum es diese Funktion gibt: `proc.kill()` trifft NUR das direkte Kind. Im
    Adapter-Weg ist das `cli_adapter.py` — das eigentliche Fremd-CLI ist dessen
    Kind und liefe weiter (belegter Befund Gegencheck 2026-07-28).

    FEHLSCHLAG-PFAD (der eigentliche Zweck dieser Fassung): scheitert der
    Baum-Kill — `taskkill` mit rc != 0 OHNE belegtes Baum-Ende, `killpg` wirft,
    oder das Kind lebt nach der Nachpruef-Spanne weiter —, wird
      1. TROTZDEM `proc.kill()` nachgeschoben (der wartende Aufrufer soll
         wenigstens freikommen; ein Haenger ist der schlimmere Schaden), und
      2. das Ergebnis als NICHT bestaetigt zurueckgegeben, damit der Aufrufer es
         auch so melden kann.

    ⚠ EHRLICHE GRENZE — auf den SCHWAECHSTEN gemeinsamen Vertrag aller Aufrufer
    formuliert (Fix-Runde 3; die frueher hier stehende Entwarnung berief sich
    allein auf das Containment von `panel_plan_dispatch.dispatch_one` und gilt
    fuer die inzwischen GETEILTE Funktion so nicht mehr):
      * Bei rc == 0 / killpg wird nur das DIREKTE Kind bestaetigt;
        die Kommandos adressieren den Baum, quittieren ihn nicht einzeln.
        Bei taskkill rc != 0 kann der Aufrufer einen `job` (job_messung.Job
        ohne Limits) mitgeben, dem das angehalten gestartete Kind VOR seinem
        Fortsetzen zugewiesen wurde. Dann wird ZUERST das direkte Kind einmal
        am eigenen Popen-Griff mit `proc.kill()` beendet, DANACH innerhalb EINER
        Nachpruef-Frist auf leeren Job UND beendetes Kind geprueft. Nur wenn
        dessen ActiveProcesses == 0 UND das direkte Kind beendet ist, gilt
        `taskkill_rc_job_leer`. Auch Waisen bleiben Mitglieder. Ohne Job oder
        bei Abfragefehler bleibt rc != 0 unbestaetigt; bei Abfragefehler wird
        das Kind noch innerhalb derselben Frist nachgeprueft. Frist und Takt
        bleiben unveraendert.
      * Ein uebersehener Prozess ist NICHT generell harmlos. Was ein Aufrufer
        seinem Kind erlaubt (Datei-Schreibzugriff, Netz, Kontingent-Verbrauch),
        weiss nur der Aufrufer; `gegencheck` und `panel_plan_dispatch` haben
        nicht dasselbe Bedrohungsmodell. Konkrete Risiken, die bleiben:
        Waisen-Prozess haelt das Modell-Kontingent besetzt · ein wartendes
        `shutdown(wait=True)` haengt UNBEGRENZT, weil `DEFAULT_TIMEOUT` 0 ist
        und keine Zeitgrenze mehr aufloest.
      * Genau deshalb darf der Rueckgabewert nicht mehr luegen: die Deckung, die
        frueher eine harte Zeitgrenze gab, gibt es nicht mehr — die Ehrlichkeit
        der Meldung ist an ihre Stelle getreten.

    POSIX-ZUSATZ: geprueft wird, ob die Prozessgruppe des Kindes die EIGENE ist.
    Ist sie es (weil der Aufrufer `prozessgruppe_kwargs` vergessen hat), waere
    `killpg` ein Selbstmord des Aufrufers; dann faellt es auf `proc.kill()`
    zurueck — und meldet das als `weg="direkt_fallback"`, `baum=False`.

    `zusatz_pids` (Fix-Runde 4, Blocker 1 — der tragende Fund): PIDs, die
    ZUSAETZLICH adressiert werden sollen, weil sie im Baum des direkten Kindes
    nachweislich NICHT stecken. Im Adapter-Weg ist das die PID des Fremd-CLI:
    `cli_adapter` startet es auf POSIX mit `start_new_session=True`
    (`cli_adapter.py:327-333`), also in einer EIGENEN Session/Prozessgruppe —
    ein `killpg` auf die Gruppe des direkten Kindes erreicht es dort
    STRUKTURELL NIE. Der Aufrufer holt die PID aus der Puls-Datei
    (`puls_fremd_pid`). Ist sie unbekannt, ist der Enkel nicht belegbar — und
    genau das steht dann in der Meldung. Details: `_zusatz_kill`.

    PID-WIEDERVERWENDUNG (Fix-Runde 4, Blocker 3): VOR jedem PID-basierten Kill
    wird `proc.poll()` geprueft. War der Prozess schon beendet, wird seine PID
    NICHT mehr an `taskkill`/`killpg` gegeben — Windows haette sie
    zwischenzeitlich neu vergeben koennen, und `taskkill /T` haette dann einen
    fremden, gesunden Prozessbaum abgeschossen, waehrend `poll()` am ALTEN
    Handle den Fehlkill brav als Erfolg quittiert. Ergebnis in diesem Fall:
    `weg="war_schon_weg"`, `bestaetigt=True` (das Kind IST tot), `baum=False`
    (es lief kein Baum-Kommando) — also "war schon weg", nicht "gekillt".

    Schwelle `nachpruef_s`: Default `KILL_NACHPRUEF_S` (Wert/Quelle/Konsequenz
    siehe Mess-Kommentar dort; POSIX bleibt eine uebernommene Schaetzung). `run_fn`/`plattform`/`killpg_fn`/`getpgid_fn` sind
    reine TEST-NAEHTE (Default = echtes Verhalten), damit alle vier Pfade auf
    jedem Betriebssystem pruefbar sind.
    """
    plattform = os.name if plattform is None else plattform
    haupt = _kill_direkt(proc, nachpruef_s, sleep_fn, run_fn, plattform,
                         killpg_fn, getpgid_fn, job)
    haupt.enkel_status, haupt.enkel_grund = _zusatz_kill(
        zusatz_pids, plattform, haupt, killpg_fn=killpg_fn,
        getpgid_fn=getpgid_fn)
    return haupt


def _kill_direkt(proc, nachpruef_s, sleep_fn, run_fn, plattform,
                 killpg_fn, getpgid_fn, job=None):
    """Der Kill auf das DIREKTE Kind + sein Baum-Kommando (siehe `kill_baum`)."""
    if proc is None:
        return KillErgebnis(False, False, "kein_prozess",
                            "kein Prozess uebergeben")
    frist = KILL_NACHPRUEF_S if nachpruef_s is None else nachpruef_s
    plattform = os.name if plattform is None else plattform

    # BLOCKER 3 (Fix-Runde 4): erst schauen, DANN killen. Ist der Prozess
    # zwischen dem letzten Blick und dem Abbruch gestorben, darf seine PID
    # nirgends mehr hin — sie kann laengst einem fremden, gesunden Prozess
    # gehoeren. `poll()` am eigenen Handle wuerde den Fehlkill danach sogar als
    # Erfolg quittieren (das Handle ist handle-basiert und merkt von der
    # Neuvergabe nichts). Wirft `poll()`, gilt das NICHT als "schon weg" —
    # dann greift der normale Pfad wie bisher.
    try:
        schon_weg = proc.poll() is not None
    except Exception:
        schon_weg = False
    if schon_weg:
        return KillErgebnis(
            True, False, "war_schon_weg",
            "Prozess war vor dem Kill bereits beendet -> PID NICHT an "
            "taskkill/killpg gegeben (eine neu vergebene PID haette einen "
            "fremden Prozessbaum getroffen)")

    def _notfall(weg, grund):
        """Fehlschlag: direktes Kind trotzdem killen, Ergebnis ehrlich melden."""
        try:
            proc.kill()
        except Exception as exc:
            grund += " | auch proc.kill() scheiterte: %s: %s" % (
                type(exc).__name__, exc)
        else:
            grund += " | proc.kill() nachgeschoben (nur direktes Kind)"
        tot = _kind_ist_weg(proc, frist, sleep_fn)
        grund += ("; direktes Kind ist tot, Nachkommen UNBEKANNT" if tot
                  else "; direktes Kind lebt weiter")
        return KillErgebnis(tot, False, weg, grund)

    if plattform == "nt":
        run = run_fn or subprocess.run
        try:
            res = run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                      capture_output=True)
        except Exception as exc:
            return _notfall("taskkill_fehler",
                            "taskkill nicht ausfuehrbar: %s: %s"
                            % (type(exc).__name__, exc))
        rc = getattr(res, "returncode", None)
        if rc != 0:
            grund = "taskkill rc=%s%s" % (rc, _lauf_kurz(res))
            if job is not None:
                try:
                    proc.kill()
                except Exception as exc:
                    grund += " | auch proc.kill() scheiterte: %s: %s" % (
                        type(exc).__name__, exc)
                else:
                    grund += " | proc.kill() nachgeschoben (nur direktes Kind)"
                ende = time.monotonic() + max(0.0, frist or 0.0)
                job_pruefbar = True
                while True:
                    if job_pruefbar:
                        try:
                            aktiv = job.lebende_prozesse()
                        except Exception as exc:  # OS-Grenze: niemals leer raten
                            job_pruefbar = False
                            grund += "; Job-Nachpruefung fehlgeschlagen: %s: %s" % (
                                type(exc).__name__, exc)
                    tot = _kind_ist_weg(proc, 0, sleep_fn)
                    if job_pruefbar and aktiv == 0 and tot:
                        return KillErgebnis(
                            True, True, "taskkill_rc_job_leer",
                            grund + "; Job leer, direktes Kind beendet")
                    rest = ende - time.monotonic()
                    if rest <= 0 or (not job_pruefbar and tot):
                        if job_pruefbar:
                            grund += "; %s lebende Prozesse im Job" % aktiv
                        grund += ("; direktes Kind ist tot, Nachkommen UNBEKANNT" if tot
                                  else "; direktes Kind lebt weiter")
                        return KillErgebnis(tot, False, "taskkill_rc", grund)
                    sleep_fn(min(KILL_NACHPRUEF_TAKT_S, rest))
            return _notfall("taskkill_rc", grund)
        if _kind_ist_weg(proc, frist, sleep_fn):
            return KillErgebnis(True, True, "taskkill_baum")
        return _notfall("taskkill_ohne_wirkung",
                        "taskkill meldete rc=0, das direkte Kind lebte nach "
                        "%.2fs aber noch" % (frist or 0.0))

    import signal
    getpgid = getpgid_fn or os.getpgid
    killpg = killpg_fn or os.killpg
    try:
        pgid = getpgid(proc.pid)
        eigene = getpgid(0)
    except Exception as exc:
        return _notfall("gruppe_unbekannt",
                        "Prozessgruppe nicht ermittelbar: %s: %s"
                        % (type(exc).__name__, exc))
    if pgid == eigene:
        return _notfall("direkt_fallback",
                        "Kind haengt in der Prozessgruppe des AUFRUFERS "
                        "(prozessgruppe_kwargs fehlt) -> killpg waere Selbstmord; "
                        "kein Baum-Kill moeglich")
    # SIGKILL existiert auf POSIX immer; das `getattr` ist reine Test-Vorsorge,
    # damit der POSIX-Pfad per `plattform="posix"` auch auf einer Windows-
    # Maschine pruefbar ist (dort kennt das `signal`-Modul kein SIGKILL).
    sigkill = getattr(signal, "SIGKILL", getattr(signal, "SIGTERM", 15))
    try:
        killpg(pgid, sigkill)
    except Exception as exc:
        return _notfall("killpg_fehler",
                        "killpg(%s) scheiterte: %s: %s"
                        % (pgid, type(exc).__name__, exc))
    if _kind_ist_weg(proc, frist, sleep_fn):
        return KillErgebnis(True, True, "killpg_baum")
    return _notfall("killpg_ohne_wirkung",
                    "killpg(%s) warf nicht, das direkte Kind lebte nach %.2fs "
                    "aber noch" % (pgid, frist or 0.0))


# --------------------------------------------------------------------------- #
# warte_beobachtet — die GETEILTE Warte-Funktion fuer die Aufrufer.
# Sie ersetzt in Etappe 3 das heute blockierende `subprocess.run` in build.py /
# gegencheck.py / panel_plan_dispatch.py. HIER wird sie angelegt und geprueft;
# verdrahtet wird sie dort.
# --------------------------------------------------------------------------- #

def warte_beobachtet(argv, puls_datei, on_tick=None, intervall=PULS_INTERVALL,
                     eingabe=None, env=None, cwd=None, popen_fn=None,
                     sleep_fn=time.sleep, kill_fn=None):
    """Startet `argv` (den Adapter) und liest im Takt dessen Puls-Datei MIT.

    Returns (rc, stdout, stderr).

    `on_tick(zustand_dict_or_None)` wird pro Takt gerufen — das ist die Stelle,
    an der ein Aufrufer waehrend des Laufs maschinell zwischen "arbeitet" und
    "steht/blockiert" unterscheidet, ohne dass ein Mensch in ein Log sieht
    (Massstab §2.4). Fehler in `on_tick` sind NICHT fatal.

    Diese Funktion setzt selbst KEINEN Riegel und killt nichts: sie wartet und
    beobachtet. Das Abbrechen ist Sache des beobachteten Adapters (er haelt den
    `Puls`), damit es genau EINE Abbruch-Stelle gibt.

    `popen_fn` / `sleep_fn` sind Test-Naehte.
    """
    popen_fn = popen_fn or subprocess.Popen
    proc = popen_fn(
        list(argv),
        stdin=subprocess.PIPE if eingabe is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        env=env, cwd=cwd,
    )
    puffer = {"stdout": [], "stderr": []}

    def _drain(strom, name):
        try:
            for stueck in iter(lambda: strom.read(4096), ""):
                puffer[name].append(stueck)
        except Exception:  # Strom wurde geschlossen/Prozess weg
            pass
        finally:
            try:
                strom.close()
            except Exception:
                pass

    threads = []
    for name in ("stdout", "stderr"):
        strom = getattr(proc, name)
        if strom is not None:
            t = threading.Thread(target=_drain, args=(strom, name), daemon=True)
            t.start()
            threads.append(t)

    if eingabe is not None and proc.stdin is not None:
        try:
            proc.stdin.write(eingabe)
        except Exception:
            pass
        finally:
            try:
                proc.stdin.close()
            except Exception:
                pass

    # WAISEN-SCHUTZ (Gegencheck-Folgepunkt Aufrufer-Runde, 2026-07-28):
    # bricht der WARTENDE Prozess ab — Strg-C, KeyboardInterrupt, ein Fehler im
    # on_tick-Aufrufer —, lief das gestartete Fremd-CLI bisher unbeaufsichtigt
    # WEITER. Es haelt sein Modell-Kontingent besetzt und schreibt womoeglich
    # noch Dateien, waehrend niemand mehr zusieht. Genau der Zustand, gegen den
    # diese Welle gebaut wurde — nur eine Ebene hoeher.
    #
    # Der Kill sitzt in einem `except BaseException` mit anschliessendem `raise`
    # — NICHT in einem `finally`. Das reicht hier, weil die Warte-Schleife nur
    # auf ZWEI Wegen verlassen wird: entweder `proc.poll()` liefert einen Code
    # (dann ist der Prozess bereits beendet, es gibt nichts zu killen), oder
    # eine Ausnahme fliegt durch (Strg-C, SystemExit, Fehler im on_tick-Pfad) —
    # und genau die faengt dieses `except` ab. Es gibt KEIN `return` aus der
    # Schleife heraus, das ein `finally` braeuchte. BaseException statt
    # Exception: KeyboardInterrupt und SystemExit sind genau die Faelle, um die
    # es geht. `raise` gibt die Ausnahme unveraendert weiter — der Kill ist ein
    # Aufraeum-Schritt, kein Schlucken.
    #
    # ⚠ EHRLICHE GRENZE (2026-07-28, gemessen): dieses `except` feuert NUR,
    # wenn `warte_beobachtet` im HAUPT-Thread wartet. Ruft ein Aufrufer die
    # Funktion nebenlaeufig auf — z. B. in einem ThreadPoolExecutor-Worker —,
    # dann loest CPython ein KeyboardInterrupt ausschliesslich im Haupt-Thread
    # aus; im Worker kommt bei Strg-C GAR KEINE Ausnahme an, das Kind laeuft
    # unbeaufsichtigt zu Ende. Messung: Kind mit 8 s Laufzeit, Strg-C nach
    # 1.5 s -> kein Kill, Kind bei 8.44 s regulaer beendet.
    # Wer nebenlaeufig startet, muss den Kill deshalb SELBST im Haupt-Thread
    # halten: `popen_fn` nutzen, um den Prozess in ein gemeinsames (gesperrtes)
    # Register zu haengen, im Haupt-Thread unterbrechbar warten
    # (`concurrent.futures.wait(..., timeout=...)`) und dort killen. Beispiel:
    # `gegencheck.cmd_check` (Register `_ProzessRegister`, Takt
    # `ABBRUCH_WACH_TAKT_S`). Hier bleibt das Verhalten unveraendert — dies ist
    # nur die Grenz-Notiz, damit sie niemand erneut empirisch finden muss.
    try:
        while proc.poll() is None:
            if on_tick is not None:
                try:
                    on_tick(lies_puls(puls_datei))
                except Exception as exc:  # Beobachtung, nie fatal
                    sys.stderr.write("[puls] on_tick fehlgeschlagen: %s\n" % exc)
            sleep_fn(intervall)
    except BaseException:
        # BaseException, nicht Exception: KeyboardInterrupt und SystemExit sind
        # GENAU die Faelle, um die es hier geht.
        if proc.poll() is None:
            try:
                erg = (kill_fn or proc.kill)()
                # WAHRHEITS-TREUE MELDUNG (Gegencheck-Blocker 2, 2026-07-28;
                # verschaerft Fix-Runde 3): ohne `kill_fn` trifft `proc.kill()`
                # NUR das direkte Kind (`cli_adapter`) — das von ihm gestartete
                # Fremd-CLI kann verwaisen. Die Meldung sagte frueher pauschal
                # "kein Waisenkind"; eine Meldung, die das Gegenteil dessen
                # behauptet, was passiert, ist schlimmer als keine. Wer den Baum
                # will, reicht `kill_fn=lambda: kill_baum(proc)` durch (so machen
                # es `panel_plan_dispatch` und `gegencheck`).
                #
                # Fix-Runde 3: auch MIT `kill_fn` wurde "gekillt" bisher blind
                # behauptet. Liefert die Naht ein `KillErgebnis`, wird jetzt
                # dessen Wortlaut genommen; liefert sie nichts Belegbares, sagt
                # die Meldung genau das — statt Erfolg zu behaupten.
                if kill_fn is None:
                    lage = ("direktes Kind gekillt; ein von ihm gestartetes "
                            "Fremd-CLI kann verwaisen (kein Baum-Kill gesetzt).")
                elif isinstance(erg, KillErgebnis):
                    lage = erg.text() + "."
                else:
                    lage = ("Baum-Kill abgesetzt, Erfolg NICHT belegt (die "
                            "Kill-Naht meldet kein KillErgebnis zurueck).")
                sys.stderr.write("[puls] Abbruch waehrend des Wartens -> %s\n"
                                 % lage)
            except Exception:
                pass
        raise

    for t in threads:
        t.join(timeout=10)
    if on_tick is not None:
        try:
            on_tick(lies_puls(puls_datei))   # letzter Stand nach Lauf-Ende
        except Exception:
            pass
    return proc.returncode, "".join(puffer["stdout"]), "".join(puffer["stderr"])


# --------------------------------------------------------------------------- #
# CLI-/Parameter-Anbindung: jede Schwelle ist AUCH ein Argument (kein fest
# verdrahteter Wert). Etappe 2 haengt diese Argumente an den Adapter-Parser,
# statt sie ein zweites Mal zu definieren.
# --------------------------------------------------------------------------- #

def fuege_argumente_hinzu(parser, praefix="--"):
    """Registriert die Schwellen-Argumente an einem argparse-Parser."""
    p = praefix
    parser.add_argument(p + "puls-datei", default=None,
                        help="Pfad der lauf-lokalen Puls-Datei (JSON, atomar).")
    parser.add_argument(p + "puls-intervall", type=float, default=PULS_INTERVALL,
                        help="Takt in s (Standard %s, ⚠ BAUCH)." % PULS_INTERVALL)
    parser.add_argument(p + "stille-max", type=float, default=STILLE_MAX,
                        help="Sekunden ohne Byte -> still, ABRISS-Fall "
                             "(Antwort begonnen; Standard %s, ⚠ BAUCH; "
                             "0 = schaltet BEIDE Phasen aus)." % STILLE_MAX)
    parser.add_argument(p + "anlauf-stille-max", type=float,
                        default=ANLAUF_STILLE_MAX,
                        help="Sekunden ohne Antwort (stdout) -> still, "
                             "ANLAUF-Fall (noch keine Antwort; Standard %s, "
                             "Messung 2026-08-11). Im Anlauf gilt "
                             "max(anlauf-stille-max, stille-max)."
                             % ANLAUF_STILLE_MAX)
    parser.add_argument(p + "wiederholung-max", type=int, default=WIEDERHOLUNG_MAX,
                        help="Wiederholungen ohne Fortschritt -> kreist "
                             "(Standard %s, ⚠ BAUCH)." % WIEDERHOLUNG_MAX)
    parser.add_argument(p + "wiederholung-transient-max", type=int,
                        default=WIEDERHOLUNG_TRANSIENT_MAX,
                        help="Dasselbe fuer transiente Signaturen (Standard %s, "
                             "⚠ BAUCH). Ersetzt die Zeit-Notbremse."
                             % WIEDERHOLUNG_TRANSIENT_MAX)
    parser.add_argument(p + "wiederholung-fenster-s", type=float,
                        default=WIEDERHOLUNG_FENSTER_S,
                        help="Zeitfenster in s, in dem die Wiederholungen "
                             "auflaufen muessen (Standard %s, ⚠ BAUCH "
                             "empirie-nah; 0 = kein Fenster)."
                             % WIEDERHOLUNG_FENSTER_S)
    parser.add_argument(p + "wiederholung-transient-fenster-s", type=float,
                        default=WIEDERHOLUNG_TRANSIENT_FENSTER_S,
                        help="Dasselbe Fenster fuer transiente Signaturen "
                             "(Standard %s, ⚠ BAUCH; 0 = kein Fenster)."
                             % WIEDERHOLUNG_TRANSIENT_FENSTER_S)
    return parser


def puls_aus_args(args, time_fn=time.monotonic, signale=SIGNALE):
    """Baut einen `Puls` aus den von `fuege_argumente_hinzu` gesetzten Args."""
    return Puls(
        signale=signale,
        wiederholung_max=getattr(args, "wiederholung_max", WIEDERHOLUNG_MAX),
        wiederholung_transient_max=getattr(
            args, "wiederholung_transient_max", WIEDERHOLUNG_TRANSIENT_MAX),
        wiederholung_fenster_s=getattr(
            args, "wiederholung_fenster_s", WIEDERHOLUNG_FENSTER_S),
        wiederholung_transient_fenster_s=getattr(
            args, "wiederholung_transient_fenster_s",
            WIEDERHOLUNG_TRANSIENT_FENSTER_S),
        stille_max=getattr(args, "stille_max", STILLE_MAX),
        anlauf_stille_max=getattr(args, "anlauf_stille_max", ANLAUF_STILLE_MAX),
        cli=getattr(args, "cli", None),
        time_fn=time_fn,
    )


SCHWELLEN = (
    ("WIEDERHOLUNG_MAX", WIEDERHOLUNG_MAX, "⚠ BAUCH (unter 5 Limit-Fehlern, Massstab §3b)"),
    ("WIEDERHOLUNG_TRANSIENT_MAX", WIEDERHOLUNG_TRANSIENT_MAX, "⚠ BAUCH (gegriffen; ersetzt Zeit-Notbremse)"),
    ("WIEDERHOLUNG_FENSTER_S", WIEDERHOLUNG_FENSTER_S, "⚠ BAUCH, empirie-nah (Vorfall §3b: 4 in ~20 s)"),
    ("WIEDERHOLUNG_TRANSIENT_FENSTER_S", WIEDERHOLUNG_TRANSIENT_FENSTER_S, "⚠ BAUCH (rein gegriffen)"),
    ("STILLE_MAX", STILLE_MAX, "⚠ BAUCH (Untaetigkeit Abriss, nicht Gesamtdauer)"),
    ("ANLAUF_STILLE_MAX", ANLAUF_STILLE_MAX,
     "Messung 2026-08-11 (fable ~1170 s, n=2+1; Anlauf-Floor)"),
    ("STILLE_STEHT_ANTEIL", STILLE_STEHT_ANTEIL, "⚠ BAUCH (nur Anzeige, bricht nichts ab)"),
    ("PULS_INTERVALL", PULS_INTERVALL, "⚠ BAUCH (Takt der Puls-Datei)"),
    ("SIGNATUR_HASH_LEN", SIGNATUR_HASH_LEN, "⚠ BAUCH (Pruefsumme statt Kuerzung)"),
    ("GESEHEN_MAX", GESEHEN_MAX, "⚠ BAUCH (Gedaechtnis-Deckel, verzoegert nur)"),
    ("ERSETZ_VERSUCHE", ERSETZ_VERSUCHE, "Notwendigkeit BELEGT (WinError 5), Zahl ⚠ BAUCH"),
    ("ERSETZ_PAUSE_S", ERSETZ_PAUSE_S, "⚠ BAUCH (verdoppelnd, max. ~2,5 s gesamt)"),
)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="adapter_puls",
        description="Zustand eines laufenden Fremd-Laufs (Riegel + Puls-Datei).")
    parser.add_argument("--zeige-schwellen", action="store_true",
                        help="Alle Schwellen mit Wert + Beleglage ausgeben.")
    parser.add_argument("--zeige-signale", action="store_true",
                        help="Die Signal-Tabelle mit Herkunft ausgeben.")
    parser.add_argument("--lies", metavar="PULS_DATEI", default=None,
                        help="Puls-Datei tolerant lesen und als JSON ausgeben.")
    args = parser.parse_args(argv)
    getan = False
    if args.zeige_schwellen:
        getan = True
        for name, wert, beleg in SCHWELLEN:
            print("%-28s %-8s %s" % (name, wert, beleg))
    if args.zeige_signale:
        getan = True
        for rx, code, klasse, herkunft in SIGNALE:
            print("%-45s %-24s %-10s %s" % (rx, code, klasse, herkunft))
        if not any(k == KLASSE_TRANSIENT for _, _, k, _ in SIGNALE):
            print("HINWEIS: kein transientes Muster eingetragen — es ist keines "
                  "belegt (siehe Modul-Docstring, Beleg-Luecke).")
    if args.lies:
        getan = True
        print(json.dumps(lies_puls(args.lies), ensure_ascii=False, indent=2))
    if not getan:
        parser.print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
