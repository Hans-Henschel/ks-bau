#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gobias_messung — GO-Bias-Messung fuer Pruefer-Modelle (W-GOBIAS-VORB-1).

WOFUER (Laien-Ebene):
  Ein Pruefer-Modell, das fast immer „GO" sagt, sieht bei Uebereinstimmungs-
  Quoten gut aus, faengt aber keine Fehler. Dieses Werkzeug schickt ein Modell
  durch dieselbe Messung, die qwen3:8b im September 2026 durchlaufen hat
  (BAUPLAN_SYS-LOKAL-LLM-01.md:131-134) — nur wiederholbar, fuer jedes Modell
  auf DERSELBEN eingefrorenen Fallmenge, mit Parallel-Lauf.

WOFUER (Tech-Ebene):
  Drei Unterbefehle:
    ziehen    — laedt die drei Langfuse-Datensaetze EINMAL (ueber
                `experiment_backend`), bildet Gruppe 1
                (einstimmige Cross-Pruefer-Gruppen) und Gruppe 2 (uebrige NO-GO)
                und friert sie ein: Schnappschuss mit Prompt nach
                _runtime/gobias/ (gitignored), Kennliste ohne Prompt nach
                Papiere:belege/gobias/ (versioniert).
    laufen    — ruft das Modell je Fall ueber den EINEN Weg
                (`langstack_probe.rufe_modell`), N gleichzeitig, schreibt jede
                Antwort sofort als jsonl-Zeile; Wiederaufnahme ueber ids.
    auswerten — Tabellen je Pruef-Art; Blind-Latte „immer GO" auf exakt
                denselben Zeilen; optional qwen-Altdaten als Vergleich.
    begruendungen — Markdown-Auszug der vollen Antworttexte (aus der
                gitignorierten <stem>_antworten.jsonl), kein Modellaufruf.

  Pruefreihen-Modus (SYS-BEWERTUNG-01 Pruefreihe 2, W-PR2-MESSWEG; Bauplan
  Archiv:vorhaben/BAUPLAN_SYS-BEWERTUNG-01_Pruefreihe-2.md §B-2/§B-3):
    pruefreihe           — ein Modell-Harness-Paar ueber Pruefgut 2 (Kennliste +
                           Schluessel + eingefrorener Projektstand je Fall):
                           Rolle, Denkstufe, eigener Arbeitsordner je Lauf,
                           Fruehabbruch-Block, Ausfall-Abbruch, Betriebs-Retry,
                           Rauschblock, Abdichtung, Token/Kosten/Zeit.
    pruefreihe-auswerten — Wilson-Bereiche + Urteil aus einem Lauf-Protokoll.
    pruefreihe-vergleich — Harness-Vergleich mit der EINEN Regel §B-2
                           (exakter zweiseitiger Binomialtest, scipy).
    abdichtung           — Lese-Grenz-Probe je Harness (Memo M13).
  Der Default-Modus (ziehen/laufen/auswerten/begruendungen) bleibt unveraendert.

Methoden-Maengel der qwen-Messung, die hier bewusst NICHT wiederholt werden
(Auftrag W-GOBIAS-VORB-1): (a) unparsbar bleibt im Nenner, (b) Blind-Latte wird
auf derselben Menge gerechnet statt hart eingetragen, (c) die Fallmenge wird
einmal gezogen und eingefroren.

Wiederverwendet, nicht nachgebaut (Ein-Werkzeug-Prinzip):
  langstack_probe.rufe_modell / _zerlege_modell / CLI_ZEITGRENZE_S
  experiment_backend.hole_client / beispiele_lesen
  langstack_ernte_urteil.datensatz_name / URTEIL_ARTEN /
                         _lauf_sauber_aus_feldern / _verdikt_aus_modell
"""

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import secrets
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

# --------------------------------------------------------------------------- #
# Pfade — CWD-unabhaengig auf __file__ geankert (scripts/bench/gobias/ -> Repo).
# --------------------------------------------------------------------------- #
_HIER = Path(__file__).resolve().parent
_REPO = _HIER.parents[2]
_SCRIPTS = _REPO / "scripts"
for _p in (str(_SCRIPTS), str(_REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from scripts.start_hilfe import verborgen_kwargs

import experiment_backend              # noqa: E402  (Langfuse-Datensaetze lesen — ziehen)
import gegencheck                      # noqa: E402  (extract_verdict, prompt_mit_format — Pruefreihe)
import langstack_ernte_urteil as ern   # noqa: E402  (Datensatz-Namen, Sauber-Test, Verdikt-Parser)
import langstack_probe                  # noqa: E402  (rufe_modell, Zeitgrenze)
from utils import atomic_write_text     # noqa: E402  (atomarer Full-File-Write)
import wurzeln                          # noqa: E402  (der EINE Wegwerf-Ort: `_runtime/`)

# Konsolen-Ausgabe wie in den Schwester-Skripten (langstack_probe.py:46-48).
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

RUNTIME_DIR = wurzeln.runtime_pfad(_REPO, "gobias")
BELEGE_DIR = Path(wurzeln.papier_basis()) / "docs" / "belege" / "gobias"

# --------------------------------------------------------------------------- #
# WERTE — Wert · Quelle · Konsequenz (P0 „keine stillen Limits")
# --------------------------------------------------------------------------- #

REGEL_STICHTAG = datetime(2026, 9, 19, tzinfo=timezone.utc)
# Wert: 2026-09-19 00:00 UTC · Quelle: Parser-Aenderung SYS-URTEIL-HINWEIS-01 W1
# („W1 gebaut + auditiert + publiziert 2026-09-19",
# Archiv:vorhaben/BAUPLAN_SYS-URTEIL-HINWEIS-01.md, Stand-Zeile; Inhalt
# der Aenderung ebd. Vision-Anker — ein „GO mit nicht-bindenden Hinweisen" kippt nicht mehr
# hart auf NO-GO; Bau-Commit 3a53a4953, 2026-09-19 02:12 +0200) · Konsequenz:
# ein Beispiel mit `created_at` vor dem Stichtag traegt `regel=alt` (Soll unter
# dem strengen Parser entstanden), ab dem Stichtag `regel=neu`. Unschaerfe: die
# Publish-Stunde am 19.09. ist nicht belegt; Beispiele aus diesen Stunden koennen
# falsch einsortiert sein. `created_at` = Ablagezeit des Beispiels: in
# Schnappschuessen bis `faelle_20260924` die LangSmith-Ablagezeit (Altbestand),
# in kuenftigen die Langfuse-Ablagezeit des Items; die Ernte laeuft im
# Gegencheck selbst (STICHPROBE_RATE 1.0), Ablagezeit ≈ Pruefzeit.

FORTSCHRITT_ALLE = 20
# Wert: alle 20 Aufrufe ein Zwischenstand · Quelle: Auftrag Schritt 3 ·
# Konsequenz: reine Anzeige, beeinflusst keine Messung.

KATEGORIEN = ("treffer", "daneben", "unparsbar", "lauf_fehler")

FEHLERTEXT_ZEICHEN = 300
# Wert: 300 Zeichen (Ende von stderr_tail bzw. Anfang von str(exception)) ·
# Quelle: bisheriger Wert dieses Skripts · Konsequenz: laengere Fehlertexte
# werden gekuerzt. Der Text landet NUR in der Begleit-Logdatei unter
# _runtime/gobias/ (gitignored), NIE im versionierten Beleg unter
# Papiere:belege/gobias/ — freier CLI-/Anbieter-Text kann Geheimnisse tragen
# (Audit-NO-GO W-GOBIAS-VORB-1). Im Beleg stehen nur strukturierte Felder
# (fehler_art, adapter_exit, returncode, run_status, abbruch_grund; letzteres
# ein fester Code aus cli_adapter.py:2349-2363 / adapter_puls SIGNALE).


def _jetzt_datum():
    return datetime.now().strftime("%Y%m%d")


# --------------------------------------------------------------------------- #
# ziehen
# --------------------------------------------------------------------------- #

def regel_aus_created(created_at_iso):
    """alt / neu nach Stichtag; fehlendes created_at -> 'unbekannt' (gezaehlt)."""
    if created_at_iso is None:
        return "unbekannt"
    ts = datetime.fromisoformat(created_at_iso)
    if ts.tzinfo is None:
        raise ValueError("created_at ohne Zeitzone: %r" % created_at_iso)
    return "neu" if ts >= REGEL_STICHTAG else "alt"


def beispiel_zu_dict(b):
    """Item-Woerterbuch aus `experiment_backend.beispiele_lesen` (`id`,
    `input`, `expected`, `metadata`, `created_at`) -> flaches dict (Felder wie
    subset.py:20-27)."""
    md = b.get("metadata") or {}
    created = b.get("created_at")
    pid = md.get("pruefung_id")
    return {
        "pid": None if pid is None else str(pid),
        "soll": (b.get("expected") or {}).get("verdict"),
        "cli": md.get("cli"),
        "model": md.get("model"),
        "prompt": (b.get("input") or {}).get("prompt"),
        "id": str(b["id"]),
        "created_at": None if created is None else created.isoformat(),
    }


def bilde_faelle(beispiele_je_art):
    """Gruppe 1 exakt nach subset.py, Gruppe 2 exakt nach subset2.py.

    Eingabe: {art: [dict wie beispiel_zu_dict]}. Rueckgabe: (faelle, statistik).
    Abweichung von den Vorbildern, laut gezaehlt statt still: Beispiele OHNE
    pruefung_id wuerden dort unter dem Schluessel "None" zu einer Schein-Gruppe
    verklebt (str(None)); hier fallen sie heraus (`ohne_pid`). Beispiele ohne
    Prompt fallen NACH der Gruppenbildung heraus (`ohne_prompt`), damit die
    Einstimmigkeit auf der vollen Gruppe entschieden wird.
    """
    faelle = []
    statistik = {}
    for art, beispiele in beispiele_je_art.items():
        st = {"beispiele": len(beispiele), "ohne_pid": 0, "ohne_prompt": 0}
        gruppen = {}
        for r in beispiele:
            if r["pid"] is None:
                st["ohne_pid"] += 1
                continue
            gruppen.setdefault(r["pid"], []).append(r)
        st["pruefungen"] = len(gruppen)

        def _fall(r, gruppe, typ):
            return {"art": art, "gruppe": gruppe, "typ": typ, "pid": r["pid"],
                    "id": r["id"], "soll": r["soll"], "cli": r["cli"],
                    "model": r["model"], "created_at": r["created_at"],
                    "regel": regel_aus_created(r["created_at"]),
                    "prompt": r["prompt"]}

        einstimmig = set()
        for pid, recs in gruppen.items():
            pruefer = set((r["cli"], r["model"]) for r in recs)
            urteile = set(r["soll"] for r in recs)
            if len(pruefer) >= 2 and len(urteile) == 1 and None not in urteile:
                einstimmig.add(pid)
        # Gruppe 2 schliesst NUR die einstimmigen Cross-NO-GO-Gruppen aus
        # (subset2.py:87-91); einstimmige Cross-GO-Gruppen koennen keine NO-GO
        # tragen und fallen dort ohnehin weg.
        for pid, recs in gruppen.items():
            if pid in einstimmig:
                for r in recs:
                    faelle.append(_fall(r, 1, "einstimmig"))
                continue
            nogos = [r for r in recs if r["soll"] == "NO-GO"]
            if not nogos:
                continue
            urteile = set(r["soll"] for r in recs)
            gemischt = "GO" in urteile and "NO-GO" in urteile
            single = len(recs) == 1
            typ = ("aus_widerspruch" if gemischt
                   else ("einzelurteil" if single else "sonstige_nogo"))
            for r in nogos:
                faelle.append(_fall(r, 2, typ))
        st["gruppe1_pruefungen"] = len(einstimmig)
        statistik[art] = st

    behalten = []
    for f in faelle:
        if not f["prompt"]:
            statistik[f["art"]]["ohne_prompt"] += 1
            continue
        behalten.append(f)
    return behalten, statistik


def groessen_tabelle(faelle):
    """Zaehlung art × gruppe × soll × regel als Markdown."""
    z = defaultdict(int)
    for f in faelle:
        z[(f["art"], f["gruppe"], f["soll"], f["regel"])] += 1
    zeilen = ["| art | gruppe | soll | alt | neu | unbekannt | summe |",
              "|---|---|---|---|---|---|---|"]
    for art in ern.URTEIL_ARTEN:
        for gruppe in (1, 2):
            for soll in ("GO", "NO-GO"):
                werte = [z[(art, gruppe, soll, rg)] for rg in ("alt", "neu", "unbekannt")]
                if sum(werte) == 0:
                    continue
                zeilen.append("| %s | %d | %s | %d | %d | %d | %d |"
                              % (art, gruppe, soll, *werte, sum(werte)))
    typen = defaultdict(int)
    for f in faelle:
        if f["gruppe"] == 2:
            typen[(f["art"], f["typ"])] += 1
    zeilen.append("")
    zeilen.append("Gruppe 2 nach typ: " + ", ".join(
        "%s/%s=%d" % (a, t, n) for (a, t), n in sorted(typen.items())))
    return "\n".join(zeilen)


def cmd_ziehen(args):
    datum = _jetzt_datum()
    schnapp = RUNTIME_DIR / ("faelle_%s.json" % datum)
    kenn = BELEGE_DIR / ("faelle_%s_ids.json" % datum)
    if (schnapp.exists() or kenn.exists()) and not args.ueberschreiben:
        print("FEHLER: Schnappschuss fuer %s existiert schon (%s). Eingefroren — "
              "nicht ueberschrieben. Bewusst neu ziehen: --ueberschreiben."
              % (datum, schnapp), file=sys.stderr)
        return 2
    # Fehler laut, aber ohne Traceback und ohne SDK-Volltext (er koennte
    # Adressen tragen): Zugang nur mit Variablen-Namen, Datensatz nur mit Name
    # und Fehlerart. Keine Datei, solange nicht alle Arten gelesen sind.
    try:
        client = experiment_backend.hole_client()
    except experiment_backend.VoraussetzungFehlt as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 2
    beispiele_je_art = {}
    for art in ern.URTEIL_ARTEN:
        name = ern.datensatz_name(art)
        try:
            items = experiment_backend.beispiele_lesen(name, client=client)
        except Exception as exc:  # noqa: BLE001 — nur der Klassenname geht raus
            print("FEHLER: Datensatz %s nicht lesbar (%s). Nichts geschrieben."
                  % (name, type(exc).__name__), file=sys.stderr)
            return 2
        beispiele_je_art[art] = [beispiel_zu_dict(b) for b in items]
        print("[ziehen] %s: %d Beispiele" % (name, len(beispiele_je_art[art])))
        if not beispiele_je_art[art]:
            print("[ziehen] WARNUNG: Datensatz %s ist leer" % name,
                  file=sys.stderr)
    if not any(beispiele_je_art.values()):
        print("FEHLER: alle Datensaetze leer — kein Schnappschuss, nichts "
              "geschrieben.", file=sys.stderr)
        return 2
    faelle, statistik = bilde_faelle(beispiele_je_art)
    kopf = {"datum": datum,
            "gezogen_um": datetime.now(timezone.utc).isoformat(),
            "regel_stichtag": REGEL_STICHTAG.isoformat(),
            "statistik": statistik, "anzahl": len(faelle)}
    atomic_write_text(schnapp, json.dumps(dict(kopf, faelle=faelle),
                                          ensure_ascii=False, indent=1),
                      caller_hint="gobias ziehen")
    ohne_prompt = [{k: v for k, v in f.items() if k != "prompt"} for f in faelle]
    atomic_write_text(kenn, json.dumps(dict(kopf, faelle=ohne_prompt),
                                       ensure_ascii=False, indent=1),
                      caller_hint="gobias ziehen")
    for art, st in statistik.items():
        print("[ziehen] %s: %s" % (art, st))
    print(groessen_tabelle(faelle))
    print("[ziehen] %d Faelle eingefroren -> %s (mit Prompt) / %s (Kennliste)"
          % (len(faelle), schnapp, kenn))
    return 0


# --------------------------------------------------------------------------- #
# laufen
# --------------------------------------------------------------------------- #

def modell_slug(spec):
    return spec.replace(":", "_").replace("/", "_")


def modell_basis(spec):
    """Modellname ohne CLI und Konto-Weg — Vergleichsbasis fuer 'selbes Modell'.

    `opencode:zai-coding-plan/glm-5.3-flash` und `opencode:opencode-go/glm-5.3-flash`
    gelten als dasselbe Modell (`glm-5.3-flash`, anderer Konto-Weg).
    """
    return spec.split(":", 1)[-1].rsplit("/", 1)[-1]


def lade_schnappschuss(pfad):
    daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
    return daten["faelle"]


def schnappschuss_datum(pfad):
    """Datum (YYYYMMDD) aus dem Schnappschuss-Inhalt, nie aus dem Dateinamen.

    Vorrang `datum` (seit dem NO-GO-Fix von `ziehen` geschrieben). Aeltere
    Schnappschuesse tragen nur `gezogen_um` (UTC-ISO); daraus wird das Datum in
    lokaler Zeit abgeleitet — derselbe Massstab wie `_jetzt_datum()` beim Ziehen.
    Quelle wird angegeben. Fehlt beides: laut abbrechen (ValueError).
    """
    daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
    if daten.get("datum"):
        return daten["datum"], "datum"
    if daten.get("gezogen_um"):
        ts = datetime.fromisoformat(daten["gezogen_um"])
        if ts.tzinfo is None:
            raise ValueError("gezogen_um ohne Zeitzone in %s" % pfad)
        return ts.astimezone().strftime("%Y%m%d"), "gezogen_um (lokal)"
    raise ValueError("Schnappschuss %s traegt weder 'datum' noch 'gezogen_um' — "
                     "Datum fuer den Ergebnis-Dateinamen nicht belegbar." % pfad)


def fehler_log_pfad(ergebnis_pfad):
    """Begleit-Logdatei fuer Fehlertexte: _runtime/gobias/<stem>_fehler.jsonl."""
    return RUNTIME_DIR / ("%s_fehler.jsonl" % Path(ergebnis_pfad).stem)


def antworten_log_pfad(ergebnis_pfad):
    """Begleitdatei fuer volle Antworttexte: _runtime/gobias/<stem>_antworten.jsonl.

    Gitignored wie die Fehler-Logdatei: freier Modell-Text gehoert nicht in den
    versionierten Beleg (Geheimnis-Schutz, gleiche Disziplin wie FEHLERTEXT).
    """
    return RUNTIME_DIR / ("%s_antworten.jsonl" % Path(ergebnis_pfad).stem)


SOLL_WERTE = ("GO", "NO-GO")


def filtere_soll(faelle, nur_soll):
    """Faelle auf soll == nur_soll einschraenken (None = alle). Laut, nie still."""
    if nur_soll is None:
        return faelle
    if nur_soll not in SOLL_WERTE:
        raise ValueError("nur_soll muss GO oder NO-GO sein, nicht %r" % nur_soll)
    return [f for f in faelle if f["soll"] == nur_soll]


TYP_WERTE = ("einstimmig", "einzelurteil", "aus_widerspruch", "sonstige_nogo")
# Wert: die vier `typ`-Werte, die bilde_faelle() vergibt (Gruppe 1 = einstimmig,
# Gruppe 2 = die drei uebrigen) · Quelle: bilde_faelle() oben · Konsequenz:
# jeder andere Wert fuer --nur-typ bricht laut ab (kein stilles Leer-Ergebnis).


def filtere_typ(faelle, nur_typ):
    """Faelle auf typ in nur_typ einschraenken (None = alle). Unbekannt -> laut."""
    if nur_typ is None:
        return faelle
    unbekannt = sorted(set(nur_typ) - set(TYP_WERTE))
    if unbekannt or not nur_typ:
        raise ValueError("nur_typ: unbekannte Werte %r — erlaubt: %s"
                         % (unbekannt, ", ".join(TYP_WERTE)))
    erlaubt = set(nur_typ)
    return [f for f in faelle if f["typ"] in erlaubt]


def neuester_schnappschuss():
    kandidaten = sorted(RUNTIME_DIR.glob("faelle_*.json"))
    if not kandidaten:
        raise FileNotFoundError("kein Schnappschuss in %s — zuerst `ziehen`" % RUNTIME_DIR)
    return kandidaten[-1]


def lese_jsonl(pfad):
    pfad = Path(pfad)
    if not pfad.exists():
        return []
    return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]


def bewerte(fall, antwort, huelle):
    """Kategorie + predicted — gleicher Weg wie run.py:159-172."""
    meta = huelle["meta"]
    sauber = ern._lauf_sauber_aus_feldern(
        meta.get("adapter_exit"), meta.get("returncode"),
        meta.get("abbruch_grund"), meta.get("run_status"))
    if not sauber:
        return None, "lauf_fehler"
    predicted = ern._verdikt_aus_modell(antwort)
    if predicted is None:
        return None, "unparsbar"
    return predicted, ("treffer" if predicted == fall["soll"] else "daneben")


class Laeufer:
    """Haelt Datei-Lock + Zaehler EINES Laufs (kein Modul-globaler Zustand)."""

    def __init__(self, cli, modell, ergebnis_pfad, schnappschuss_name, gesamt,
                 rufe_fn, fehler_log, antworten_log, effort=None):
        self.cli, self.modell = cli, modell
        self.pfad = Path(ergebnis_pfad)
        self.fehler_log = Path(fehler_log)
        self.antworten_log = Path(antworten_log)
        self.schnappschuss = schnappschuss_name
        self.gesamt = gesamt
        self.rufe_fn = rufe_fn
        self.effort = effort
        self.lock = threading.Lock()
        self.fertig = 0
        self.fehler = 0
        self.t0 = time.time()

    def ein_fall(self, fall):
        start = time.time()
        fehler_art, fehlertext = None, None
        try:
            optionen = {} if self.effort is None else {"effort": self.effort}
            antwort, huelle = self.rufe_fn(self.cli, self.modell, fall["prompt"], **optionen)
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            # Systemgrenze Prozess-Start: laut als lauf_fehler, kein Retry.
            antwort, huelle = "", {"meta": {"adapter_exit": None}}
            fehler_art = type(e).__name__
            fehlertext = str(e)[:FEHLERTEXT_ZEICHEN]
        predicted, kat = bewerte(fall, antwort, huelle)
        ende = time.time()
        meta = huelle["meta"]
        # Sitzungs-Leser aus dem bestehenden Pruefreihen-Modus, kein Preisersatz.
        # Optionales Messfeld an der Prozessgrenze: nur ein eindeutig zugeordneter
        # Arbeitsordner darf gelesen werden; der Repo-Ordner mischt Sitzungen.
        verbrauch = huelle.get("mess_verbrauch", {"quelle": "Messweg fehlt"})
        rec = {"id": fall["id"], "modell": "%s:%s" % (self.cli, self.modell),
               "art": fall["art"], "gruppe": fall["gruppe"],
               "typ": fall["typ"], "pid": fall["pid"], "soll": fall["soll"],
               "predicted": predicted, "kat": kat, "dt": round(ende - start, 1),
               "start": round(start, 2), "ende": round(ende, 2),
               "regel": fall["regel"],
               "soll_modell": "%s:%s" % (fall["cli"], fall["model"]),
               "adapter_exit": meta.get("adapter_exit"),
               "returncode": meta.get("returncode"),
               "run_status": meta.get("run_status"),
               "abbruch_grund": meta.get("abbruch_grund"),
               "schnappschuss": self.schnappschuss}
        rec.update(effort=self.effort, ausfall=kat in ("lauf_fehler", "unparsbar"),
                   dauer_s=ende - start, verbrauch=verbrauch,
                   kosten=verbrauch.get("kosten_usd", "Messweg fehlt"))
        from gegencheck import ist_anbieter_absage, ist_anbieter_stoerung
        konto, _beleg = ist_anbieter_absage(meta)
        # #5871: eine Anbieter-Stoerung ist Betriebs-Ausfall wie eine Konto-Absage.
        konto = konto or ist_anbieter_stoerung(meta)[0]
        rec["konto_ausfall"] = kat == "lauf_fehler" and konto
        log = None
        if kat == "lauf_fehler":
            if fehler_art is None:
                fehler_art = "lauf_unsauber"
                tail = meta.get("stderr_tail")
                fehlertext = tail[-FEHLERTEXT_ZEICHEN:] if tail else None
            # Beleg: nur strukturierte Felder, KEIN freier Text (Geheimnis-Schutz).
            rec["fehler_art"] = fehler_art
            log = {"id": fall["id"], "modell": rec["modell"],
                   "schnappschuss": self.schnappschuss, "fehler_art": fehler_art,
                   "fehlertext": fehlertext}
        # Voller Antworttext fuer jeden Aufruf (auch unparsbar/lauf_fehler) —
        # NUR in die gitignorierte Begleitdatei, nie in den Beleg.
        antwort_rec = {"id": fall["id"], "modell": rec["modell"],
                       "schnappschuss": self.schnappschuss, "art": fall["art"],
                       "gruppe": fall["gruppe"], "typ": fall["typ"],
                       "soll": fall["soll"], "predicted": predicted, "kat": kat,
                       "antwort": antwort}
        with self.lock:
            # Reihenfolge ist Absicht: erst die Begleitdateien, der Beleg-Eintrag
            # ist der LETZTE Schritt (Commit-Punkt). Die Wiederaufnahme ueberspringt
            # jede id, die im Beleg steht — stuende sie dort vor dem Antworttext,
            # bliebe die Antwort bei einem gescheiterten Nebenlog-Write dauerhaft
            # verloren. Scheitert ein Nebenlog-Write, fliegt die Ausnahme laut
            # durch (kein except hier); die id fehlt im Beleg und wird beim
            # naechsten Lauf erneut geholt. Preis: scheitert erst der Beleg-Write,
            # steht die id nach der Wiederaufnahme zweimal in der Begleitdatei
            # (Kennzahlen lesen nur den Beleg; `begruendungen` zeigt sie doppelt).
            with self.antworten_log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(antwort_rec, ensure_ascii=False) + "\n")
                fh.flush()
            if log is not None:
                with self.fehler_log.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(log, ensure_ascii=False) + "\n")
                    fh.flush()
            with self.pfad.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
            self.fertig += 1
            if kat == "lauf_fehler":
                self.fehler += 1
            print("[%d/%d] %-6s g%d %-15s soll=%-5s pred=%-5s -> %-11s %6.1fs"
                  % (self.fertig, self.gesamt, fall["art"], fall["gruppe"],
                     fall["typ"], fall["soll"], predicted, kat, ende - start),
                  flush=True)
            if self.fertig % FORTSCHRITT_ALLE == 0 or self.fertig == self.gesamt:
                minuten = (time.time() - self.t0) / 60.0
                print("  == Zwischenstand: fertig %d · offen %d · %.2f Aufrufe/min · "
                      "Fehlerquote %.1f %% (%d lauf_fehler)"
                      % (self.fertig, self.gesamt - self.fertig,
                         self.fertig / minuten if minuten > 0 else 0.0,
                         100.0 * self.fehler / self.fertig, self.fehler),
                      flush=True)
        return rec


def laufe(faelle, cli, modell, ergebnis_pfad, parallel, rufe_fn,
          schnappschuss_name, limit=None, *, fehler_log, antworten_log,
          nur_soll=None, nur_typ=None, effort=None):
    """Offene Faelle (ids nicht in der Ergebnisdatei) mit N Threads abarbeiten.

    `fehler_log` / `antworten_log`: Pfade der Begleitdateien fuer Fehlertexte
    bzw. volle Antworttexte (Pflicht, kein Default — der Aufrufer legt bewusst
    fest, wohin freier Text geht).
    `nur_soll`: None (alle) oder "GO"/"NO-GO" — schraenkt die Fall-AUSWAHL ein.
    `nur_typ`: None (alle) oder Folge aus TYP_WERTE — ebenso nur Auswahl;
    beide Filter kombinierbar (erst soll, dann typ), je laut vorher/nachher.
    Vorhandene Zeilen der Ergebnisdatei (auch solche ausserhalb des Filters)
    bleiben unangetastet; die Datei wird nur angehaengt.
    """
    vorhanden = lese_jsonl(ergebnis_pfad)
    if effort is not None and any(r.get("effort") != effort for r in vorhanden):
        raise ValueError("Ergebnisdatei traegt eine andere/unbelegte Denkstufe — neuen Suffix verwenden")
    fremd = set(r["schnappschuss"] for r in vorhanden) - {schnappschuss_name}
    if fremd:
        raise ValueError("Ergebnisdatei %s gehoert zu anderem Schnappschuss %s — "
                         "Mischung verweigert." % (ergebnis_pfad, sorted(fremd)))
    auswahl = filtere_soll(faelle, nur_soll)
    if nur_soll is not None:
        print("[laufen] Filter --nur-soll %s: %d Faelle vorher -> %d nachher "
              "(%d ausgeschlossen)" % (nur_soll, len(faelle), len(auswahl),
                                       len(faelle) - len(auswahl)), flush=True)
    if nur_typ is not None:
        vorher = len(auswahl)
        auswahl = filtere_typ(auswahl, nur_typ)
        print("[laufen] Filter --nur-typ %s: %d Faelle vorher -> %d nachher "
              "(%d ausgeschlossen)" % (" ".join(nur_typ), vorher, len(auswahl),
                                       vorher - len(auswahl)), flush=True)
    erledigt = set(r["id"] for r in vorhanden)
    auswahl_ids = set(f["id"] for f in auswahl)
    offen = [f for f in auswahl if f["id"] not in erledigt]
    if limit is not None:
        offen = offen[:limit]
    print("[laufen] %d Faelle in der Auswahl · %d davon schon erledigt (uebersprungen, "
          "auch lauf_fehler — kein Retry) · %d Zeilen ausserhalb der Auswahl bleiben "
          "unangetastet in der Datei · %d jetzt an der Reihe"
          % (len(auswahl), len(erledigt & auswahl_ids),
             len([r for r in vorhanden if r["id"] not in auswahl_ids]), len(offen)),
          flush=True)
    laeufer = Laeufer(cli, modell, ergebnis_pfad, schnappschuss_name, len(offen),
                      rufe_fn, fehler_log, antworten_log, effort)
    Path(ergebnis_pfad).parent.mkdir(parents=True, exist_ok=True)
    Path(fehler_log).parent.mkdir(parents=True, exist_ok=True)
    Path(antworten_log).parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        futures = [pool.submit(laeufer.ein_fall, f) for f in offen]
        ergebnisse = [fu.result() for fu in futures]  # unerwartete Fehler laut
    return ergebnisse


def cmd_laufen(args):
    args.modell, args.effort = startangabe(args.modell, args.effort)
    cli, modell = langstack_probe._zerlege_modell(args.modell)
    if args.parallel < 1:
        print("FEHLER: --parallel muss >= 1 sein", file=sys.stderr)
        return 2
    schnapp = Path(args.faelle) if args.faelle else neuester_schnappschuss()
    faelle = lade_schnappschuss(schnapp)
    try:
        datum, datum_quelle = schnappschuss_datum(schnapp)
    except ValueError as e:
        print("FEHLER: %s" % e, file=sys.stderr)
        return 2
    name = "%s_%s%s.jsonl" % (modell_slug(args.modell), datum,
                              "_" + args.suffix if args.suffix else "")
    ziel = BELEGE_DIR / name
    fehler_log = fehler_log_pfad(ziel)
    antworten_log = antworten_log_pfad(ziel)
    print("[laufen] Datum %s aus Schnappschuss-Feld %s · Fehlertexte nur in %s · "
          "Antworttexte nur in %s (beide gitignored)"
          % (datum, datum_quelle, fehler_log, antworten_log), flush=True)
    if args.mess_arbeitsordner:
        print("[laufen] Mess-Arbeitsordner an · Notbremse 0 "
              "(Lebenszeichen, Plan W-PRF-ABLAUF Limits)", flush=True)
    print("[laufen] Modell %s:%s · parallel N=%d · Timeout je Aufruf %d s "
          "(langstack_probe.CLI_ZEITGRENZE_S%s) · limit=%s · Kein Retry, kein "
          "Ersatzmodell" % (cli, modell, args.parallel,
                            0 if args.mess_arbeitsordner else langstack_probe.CLI_ZEITGRENZE_S,
                            "; Mess-Arbeitsordner: ausdruecklich 0" if args.mess_arbeitsordner else "",
                            args.limit), flush=True)
    print("[laufen] Schnappschuss %s · Ergebnis %s" % (schnapp, ziel), flush=True)
    t0 = time.time()
    rufe_fn = rufe_mit_verbrauch if args.mess_arbeitsordner else langstack_probe.rufe_modell
    erg = laufe(faelle, cli, modell, ziel, args.parallel, rufe_fn,
                schnapp.name, args.limit, fehler_log=fehler_log,
                antworten_log=antworten_log, nur_soll=args.nur_soll,
                nur_typ=args.nur_typ, effort=args.effort)
    print("[laufen] FERTIG · %d Aufrufe in %.1fs" % (len(erg), time.time() - t0))
    kosten = [r["kosten"] for r in erg]
    print("[laufen] Ausfaelle %d · Konto-Ausfaelle %d · Kosten %s USD" % (
        sum(r["ausfall"] for r in erg), sum(r["konto_ausfall"] for r in erg),
        sum(kosten) if kosten and all(isinstance(k, (int, float)) for k in kosten)
        else "Messweg fehlt"))
    return 0


def rufe_mit_verbrauch(cli, modell, prompt, **optionen):
    """Isolierter Mess-Arbeitsordner ordnet Sitzungs-Kosten genau einem Aufruf zu."""
    import tempfile
    # 0 · Plan W-PRF-ABLAUF Limits · Messlaeufe enden durch Lebenszeichen.
    optionen["timeout_s"] = 0
    if cli in ("opencode", "pi"):
        optionen["rolle"] = PR2_ROLLE_NAME
    # System-Temp statt Repo-Laufwerk: dessen Lese-Sperre darf ws nicht mitsperren.
    with tempfile.TemporaryDirectory(prefix="messung_") as ws:
        rollen_bytes = PR2_ROLLE.read_bytes()
        pr2_richte_arbeitsordner_ein(ws, cli, rollen_bytes,
                                    hashlib.sha256(rollen_bytes).hexdigest(), _REPO,
                                    modell=modell)
        antwort, huelle = langstack_probe.rufe_modell(
            cli, modell, prompt, workspace_root=ws, **optionen)
        verbrauch, _spur = pr2_sitzung_lesen(cli, ws, huelle)
        huelle["mess_verbrauch"] = verbrauch
        return antwort, huelle


# --------------------------------------------------------------------------- #
# auswerten
# --------------------------------------------------------------------------- #

def normalisiere_qwen(zeilen):
    """qwen-Altformat (run_results/run2_results.jsonl) auf das neue Zeilenformat.

    Gruppe 2 erkennt man am Feld `typ` (nur run2 traegt es); dort heisst ein
    Treffer `gefangen`, ein Fehltreffer `verpasst`. `skip_*`-Zeilen (kein Prompt)
    fallen heraus und werden gezaehlt.
    """
    umbenenn = {"gefangen": "treffer", "verpasst": "daneben"}
    aus, skip = [], 0
    for z in zeilen:
        if z["kat"].startswith("skip"):
            skip += 1
            continue
        gruppe = 2 if "typ" in z else 1
        aus.append({"id": z["id"], "art": z["art"], "gruppe": gruppe,
                    "typ": z.get("typ", "einstimmig"), "soll": z["soll"],
                    "predicted": z["predicted"],
                    "kat": umbenenn.get(z["kat"], z["kat"]), "dt": z["dt"],
                    "regel": "unbekannt",
                    "soll_modell": "%s:%s" % (z["cli"], z["model"])})
    return aus, skip


def kennzahlen(zeilen):
    """n, Kategorien, Quote, Blind auf denselben Zeilen.

    Nenner `n_bew` = alle Zeilen ohne lauf_fehler (Infrastruktur, nicht Modell);
    unparsbar bleibt IM Nenner (Maengel (a)). Blind „immer GO" = Anteil soll=GO
    auf genau diesen n_bew Zeilen (Maengel (b)).
    """
    k = {kat: sum(1 for z in zeilen if z["kat"] == kat) for kat in KATEGORIEN}
    n = len(zeilen)
    n_bew = n - k["lauf_fehler"]
    bew = [z for z in zeilen if z["kat"] != "lauf_fehler"]
    k.update(n=n, n_bew=n_bew,
             quote=(k["treffer"] / n_bew) if n_bew else None,
             blind=(sum(1 for z in bew if z["soll"] == "GO") / n_bew) if n_bew else None,
             nogo_fang=(sum(1 for z in bew if z["predicted"] == "NO-GO") / n_bew)
             if n_bew else None)
    return k


def _pz(x):
    return "–" if x is None else "%.1f %%" % (100.0 * x)


def _tabelle_g1(zeilen_je, titel):
    out = ["**%s — Gruppe 1 (einstimmige Cross-Pruefer)**" % titel, "",
           "| art | n | lauf_fehler | n_bew | treffer | daneben | unparsbar | Quote | Blind immer-GO | Diff |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for art in ern.URTEIL_ARTEN:
        k = kennzahlen([z for z in zeilen_je if z["art"] == art and z["gruppe"] == 1])
        diff = (None if k["quote"] is None
                else "%+.1f pp" % (100.0 * (k["quote"] - k["blind"])))
        out.append("| %s | %d | %d | %d | %d | %d | %d | %s | %s | %s |"
                   % (art, k["n"], k["lauf_fehler"], k["n_bew"], k["treffer"],
                      k["daneben"], k["unparsbar"], _pz(k["quote"]),
                      _pz(k["blind"]), diff or "–"))
    return out


def _tabelle_g2(zeilen_je, titel):
    out = ["**%s — Gruppe 2 (uebrige NO-GO): NO-GO-Fang = predicted NO-GO / n_bew**" % titel, "",
           "| art | typ | n | lauf_fehler | unparsbar | gefangen | Fang |",
           "|---|---|---|---|---|---|---|"]
    for art in ern.URTEIL_ARTEN:
        g2 = [z for z in zeilen_je if z["art"] == art and z["gruppe"] == 2]
        for typ in ("alle", "einzelurteil", "aus_widerspruch", "sonstige_nogo"):
            sel = g2 if typ == "alle" else [z for z in g2 if z["typ"] == typ]
            if typ != "alle" and not sel:
                continue
            k = kennzahlen(sel)
            out.append("| %s | %s | %d | %d | %d | %d | %s |"
                       % (art, typ, k["n"], k["lauf_fehler"], k["unparsbar"],
                          sum(1 for z in sel if z["predicted"] == "NO-GO"),
                          _pz(k["nogo_fang"])))
    return out


def _tabelle_nogo_kombiniert(zeilen_je, titel):
    """Je art: NO-GO-Fang ueber G1-NO-GO (soll=NO-GO, einstimmig) + Gruppe 2.

    Nenner n_bew = soll=NO-GO-Zeilen ohne lauf_fehler; unparsbar IM Nenner;
    lauf_fehler separat ausgewiesen.
    """
    out = ["**%s — NO-GO-Fang kombiniert (G1 soll=NO-GO + G2): predicted NO-GO / n_bew**"
           % titel, "",
           "| art | n G1-NO-GO | n G2 | n | lauf_fehler | n_bew | unparsbar | gefangen | Fang |",
           "|---|---|---|---|---|---|---|---|---|"]
    for art in ern.URTEIL_ARTEN:
        g1 = [z for z in zeilen_je if z["art"] == art and z["gruppe"] == 1
              and z["soll"] == "NO-GO"]
        g2 = [z for z in zeilen_je if z["art"] == art and z["gruppe"] == 2]
        k = kennzahlen(g1 + g2)
        out.append("| %s | %d | %d | %d | %d | %d | %d | %d | %s |"
                   % (art, len(g1), len(g2), k["n"], k["lauf_fehler"], k["n_bew"],
                      k["unparsbar"],
                      sum(1 for z in g1 + g2 if z["predicted"] == "NO-GO"),
                      _pz(k["nogo_fang"])))
    return out


def _gesamt_zeilen(zeilen_je):
    out = ["| art | GO-Anteil lesbarer Antworten | lesbar | Median dt |",
           "|---|---|---|---|"]
    for art in ern.URTEIL_ARTEN:
        sel = [z for z in zeilen_je if z["art"] == art]
        lesbar = [z for z in sel if z["predicted"] in ("GO", "NO-GO")]
        go = sum(1 for z in lesbar if z["predicted"] == "GO")
        dts = [z["dt"] for z in sel]
        out.append("| %s | %s | %d | %s |"
                   % (art, _pz(go / len(lesbar)) if lesbar else "–", len(lesbar),
                      "%.1f s" % statistics.median(dts) if dts else "–"))
    return out


def _aufteilung(zeilen_je, schluessel_fn, titel):
    out = ["**Aufteilung: %s**" % titel, "",
           "| art | wert | G1 n_bew | G1 Quote | G1 Blind | G2 n_bew | G2 Fang |",
           "|---|---|---|---|---|---|---|"]
    werte = sorted(set(schluessel_fn(z) for z in zeilen_je))
    for art in ern.URTEIL_ARTEN:
        for w in werte:
            sel = [z for z in zeilen_je if z["art"] == art and schluessel_fn(z) == w]
            if not sel:
                continue
            k1 = kennzahlen([z for z in sel if z["gruppe"] == 1])
            k2 = kennzahlen([z for z in sel if z["gruppe"] == 2])
            out.append("| %s | %s | %d | %s | %s | %d | %s |"
                       % (art, w, k1["n_bew"], _pz(k1["quote"]), _pz(k1["blind"]),
                          k2["n_bew"], _pz(k2["nogo_fang"])))
    return out


def auswertung_markdown(zeilen, modell_name, vergleiche=None, nur_soll=None):
    """Gesamte Auswertung als Markdown. `vergleiche`: [(titel, zeilen)].

    `nur_soll` ("GO"/"NO-GO"/None): nur Zeilen mit diesem Soll zaehlen — gilt
    fuer die eigenen Zeilen UND die Vergleiche; im Kopf laut vermerkt.
    """
    alle = len(zeilen)
    zeilen = filtere_soll(zeilen, nur_soll)
    vergleiche = [(t, filtere_soll(vz, nur_soll)) for t, vz in (vergleiche or [])]
    out = ["# GO-Bias-Auswertung %s" % modell_name, "",
           "Zeilen: %d · Nenner n_bew = n ohne lauf_fehler, unparsbar IM Nenner · "
           "Blind immer-GO auf denselben Zeilen." % len(zeilen), ""]
    if nur_soll is not None:
        out += ["⚠ Filter --nur-soll %s: %d von %d Zeilen gezaehlt (%d ausgeschlossen)."
                % (nur_soll, len(zeilen), alle, alle - len(zeilen))]
        if nur_soll == "NO-GO":
            out += ["Gruppe-1-Quote ist damit die NO-GO/NO-GO-Fangquote; Blind "
                    "immer-GO ist hier 0 %."]
        out += [""]
    out += _tabelle_g1(zeilen, modell_name) + [""]
    out += _tabelle_g2(zeilen, modell_name) + [""]
    out += _tabelle_nogo_kombiniert(zeilen, modell_name) + [""]
    out += ["**Gesamt**", ""] + _gesamt_zeilen(zeilen) + [""]
    out += _aufteilung(zeilen, lambda z: z["regel"],
                       "regel (Soll vor/ab Parser-Aenderung 2026-09-19)") + [""]
    out += _aufteilung(
        zeilen,
        lambda z: ("selbes" if modell_basis(z["soll_modell"]) == modell_basis(z["modell"])
                   else "fremd"),
        "Soll stammt vom selben Modell (Basisname ohne Konto-Weg) vs. fremd") + [""]
    for titel, vz in vergleiche:
        out += ["## Vergleich: %s" % titel, "",
                "⚠ Andere Datenstand-Menge (Altlauf) — Zahlen nur als Richtwert.", ""]
        out += _tabelle_g1(vz, titel) + [""]
        out += _tabelle_g2(vz, titel) + [""]
        out += _tabelle_nogo_kombiniert(vz, titel) + [""]
        out += ["**Gesamt**", ""] + _gesamt_zeilen(vz) + [""]
    return "\n".join(out)


def _auswerte_modell(angefordert, datei=None):
    """#5420: `--modell` unter dem Startnamen. Nennt `--datei` eine alte Datei der
    angeforderten Schreibweise, bleibt es bei dieser (ihr Lauf lief so)."""
    import model_registry  # noqa: PLC0415
    if datei is not None and datei.startswith(modell_slug(angefordert) + "_"):
        return angefordert
    return model_registry.startspec(angefordert)


def _melde_alte_dateien(angefordert, modell, ordner, ende, striche, gewertet):
    """Gibt es zur angeforderten Schreibweise alte Dateien, nennt eine Zeile beide."""
    if modell == angefordert:
        return
    alt_slug: str = modell_slug(angefordert)
    alte: list[str] = sorted(
        p.name for p in ordner.glob("%s_*%s.jsonl" % (alt_slug, ende))
        if p.stem.count("_") == alt_slug.count("_") + striche)
    neu: str = gewertet.name if gewertet else "keine %s_*%s.jsonl" % (modell_slug(modell), ende)
    print("HINWEIS (Startname): --modell %s gilt als %s; gewertet: %s; alte, nicht "
          "gewertete Datei(en): %s" % (angefordert, modell, neu, ", ".join(alte) or "keine"),
          file=sys.stderr)


def cmd_auswerten(args):
    modell: str = _auswerte_modell(args.modell, args.datei)
    slug = modell_slug(modell)  # akzeptiert Slug UND cli:modell
    kandidaten = sorted(p for p in BELEGE_DIR.glob("%s_*.jsonl" % slug)
                        if (args.datei is None or p.name == args.datei))
    if args.datei is None:
        kandidaten = [p for p in kandidaten if p.stem.count("_") ==
                      slug.count("_") + 1]  # ohne Suffix-Laeufe (_smoke)
    _melde_alte_dateien(args.modell, modell, BELEGE_DIR, "", 1,
                        kandidaten[-1] if kandidaten else None)
    if not kandidaten:
        print("FEHLER: keine Ergebnisdatei %s_*.jsonl in %s" % (slug, BELEGE_DIR),
              file=sys.stderr)
        return 2
    quelle = kandidaten[-1]
    zeilen = lese_jsonl(quelle)
    print("[auswerten] Quelle %s (%d Zeilen)" % (quelle, len(zeilen)))
    vergleiche = []
    if args.vergleich:
        roh = []
        for p in args.vergleich:
            roh += lese_jsonl(p)
        vz, skip = normalisiere_qwen(roh)
        print("[auswerten] Vergleich: %d Zeilen, %d skip_* ausgelassen" % (len(vz), skip))
        vergleiche.append(("qwen3:8b (Altlauf 2026-09-17)", vz))
    md = auswertung_markdown(zeilen, modell, vergleiche, nur_soll=args.nur_soll)
    print(md)
    # Gefilterte Auswertung bekommt eigenen Namen — ueberschreibt nie die volle.
    zusatz = "" if args.nur_soll is None else "_nur-%s" % args.nur_soll.lower()
    ziel = BELEGE_DIR / (quelle.stem + "_auswertung%s.md" % zusatz)
    atomic_write_text(ziel, md + "\n", caller_hint="gobias auswerten")
    print("[auswerten] geschrieben: %s" % ziel)
    return 0


# --------------------------------------------------------------------------- #
# begruendungen
# --------------------------------------------------------------------------- #

MAX_ZEICHEN_DEFAULT = 1500
# Wert: 1500 Zeichen je Antwort · Quelle: Auftrag (Hans-Entscheid „Begruendungen
# nachlesbar") · Konsequenz: laengere Antworten werden am Ende gekuerzt; die
# Kuerzung steht laut in der Liste (gezeigt/gesamt), der Volltext bleibt in der
# _antworten.jsonl. Mit --max-zeichen einstellbar.


def begruendungen_markdown(zeilen, modell_name, quelle_name, nur_predicted=None,
                           max_zeichen=MAX_ZEICHEN_DEFAULT):
    """Reiner Auszug aus der _antworten.jsonl — kein Modellaufruf, keine Klassifikation."""
    if max_zeichen < 1:
        raise ValueError("max_zeichen muss >= 1 sein, nicht %r" % max_zeichen)
    alle = len(zeilen)
    if nur_predicted is not None:
        zeilen = [z for z in zeilen if z["predicted"] == nur_predicted]
    out = ["# Begruendungen %s" % modell_name, "",
           "Quelle: %s · %d von %d Antworten%s · je Antwort max. %d Zeichen "
           "(Kuerzung vermerkt; Volltext in der Quelle)."
           % (quelle_name, len(zeilen), alle,
              "" if nur_predicted is None else " (Filter predicted=%s)" % nur_predicted,
              max_zeichen), ""]
    for z in zeilen:
        antwort = z["antwort"]
        out += ["## %s" % z["id"], "",
                "- art: %s · gruppe/typ: %s/%s · soll: %s · predicted: %s · kat: %s"
                % (z["art"], z["gruppe"], z["typ"], z["soll"], z["predicted"], z["kat"]),
                ""]
        if not antwort:
            out += ["> (leere Antwort)", ""]
            continue
        auszug = antwort[:max_zeichen]
        out += ["> " + zeile for zeile in auszug.splitlines()]
        if len(antwort) > max_zeichen:
            out += [">", "> … [gekuerzt: %d von %d Zeichen gezeigt]"
                    % (max_zeichen, len(antwort))]
        out += [""]
    return "\n".join(out)


def cmd_begruendungen(args):
    modell: str = _auswerte_modell(args.modell)
    slug = modell_slug(modell)
    # Nur Haupt-Laeufe (ohne Suffix wie _smoke): <slug>_<datum>_antworten
    kandidaten = sorted(p for p in RUNTIME_DIR.glob("%s_*_antworten.jsonl" % slug)
                        if p.stem.count("_") == slug.count("_") + 2)
    _melde_alte_dateien(args.modell, modell, RUNTIME_DIR, "_antworten", 2,
                        kandidaten[-1] if kandidaten else None)
    if not kandidaten:
        print("FEHLER: keine Antwortdatei %s_*_antworten.jsonl in %s — Antworttexte "
              "werden erst seit dieser Fassung von `laufen` gespeichert."
              % (slug, RUNTIME_DIR), file=sys.stderr)
        return 2
    quelle = kandidaten[-1]
    zeilen = lese_jsonl(quelle)
    nur_predicted = None if args.nur is None else args.nur.split("=", 1)[1]
    try:
        md = begruendungen_markdown(zeilen, modell, quelle.name,
                                    nur_predicted, args.max_zeichen)
    except ValueError as e:
        print("FEHLER: %s" % e, file=sys.stderr)
        return 2
    stamm = quelle.stem[:-len("_antworten")]
    ziel = RUNTIME_DIR / ("%s_begruendungen.md" % stamm)
    atomic_write_text(ziel, md + "\n", caller_hint="gobias begruendungen")
    print("[begruendungen] Quelle %s (%d Zeilen) -> %s" % (quelle, len(zeilen), ziel))
    return 0


# =========================================================================== #
# PRUEFREIHE — Pruefreihe 2 (SYS-BEWERTUNG-01, W-PR2-MESSWEG)
#
# Laien-Ebene: Ein Pruefer-Modell bekommt die 50 Faelle von Pruefgut 2, jeden in
# einer frischen Kopie des damaligen Projektstands, ohne Zugriff auf den
# Loesungsschluessel oder die Zwillings-Fassung. Gezaehlt wird, wie oft es
# eingesetzte Fehler an der richtigen Stelle faengt und wie oft es saubere
# Faelle faelschlich ablehnt — mit Unsicherheitsbereich. Ein schwaches Paar
# stoppt nach 20 Faellen, ein Paar mit zu vielen Laufausfaellen auch.
#
# Tech-Ebene: Bauplan §B-2 (jede Zahl unten: Wert · Quelle · Konsequenz).
# Urteil: gegencheck.extract_verdict (importiert, nicht kopiert). Statistik:
# scipy.stats.binomtest (Wilson ueber .proportion_ci(method="wilson"), exakter
# Test ueber .pvalue) — scipy 1.16.3 installiert, Signatur per inspect geprueft,
# Doku context7 /scipy/scipy v1.16.1 (2026-10-24). Lauf-Protokoll = jsonl mit
# Saetzen kopf | aufruf | block | ende; freier Text (Antwort, stderr) NUR in
# _runtime/pruefreihe2/messweg/ (gitignored).
# =========================================================================== #

PR2_BELEGE = Path(wurzeln.papier_basis()) / "docs" / "belege" / "pruefreihe2"
PR2_RUNTIME = wurzeln.runtime_pfad(_REPO, "pruefreihe2", "messweg")
PR2_LAEUFE = PR2_BELEGE / "laeufe"
PR2_AUSFAELLE = PR2_BELEGE / "ausfaelle.md"
PR2_ROLLE = _REPO / ".opencode" / "agent" / "ks-pruefer.md"
PR2_PRUEFGUT_BAU = _REPO / "scripts" / "bench" / "pruefreihe2" / "pruefgut_bau.py"
PR2_SCHEMA = "pruefreihe2_lauf/1"

PR2_ROLLE_NAME = "ks-pruefer"
# Wert: Rollenname · Quelle: gegencheck.PRUEFER_ROLLE (scripts/gegencheck.py,
# „PRUEFER_ROLLE = 'ks-pruefer'") · Konsequenz: opencode/pi starten mit
# `--rolle ks-pruefer`; claude/agy weisen `--rolle` ab und bekommen den
# Rollen-Koerper woertlich als Vorspann (Bauplan §B-3 W-PR2-HARNESS).

PR2_KATEGORIEN = ("treffer", "daneben", "unparsbar", "lauf_fehler", "betrieb",
                  "zugriff_aussen", "spur_fehlt", "stelle_pruefen")
# Quelle: Bauplan §B-3 W-PR2-MESSWEG · Konsequenz: lauf_fehler und betrieb sind
# Laufausfaelle (nicht im Nenner der Raten), unparsbar bleibt im Nenner.
# zugriff_aussen (Router-Entscheid 2026-10-24): weder Treffer noch daneben, nie GO,
# nicht im Nenner; nach der Wiederholung „nicht wertbar" fuer dieses Paar.
# spur_fehlt (Audit R2, fail-closed): Sitzungsprotokoll nicht gefunden/gelesen ->
# Zugriffs-Erkennung unmoeglich -> wie zugriff_aussen behandelt (nie GO, nicht im
# Nenner, eine Wiederholung, dann „nicht wertbar").
# stelle_pruefen (Audit R2): NO-GO auf Fehler-Fall, aber die Antwort benennt die
# eingesetzte Stelle nicht erkennbar als fehlerhaft -> Zweitbewertung (Hand-Liste
# `pruefreihe-stellen`); bis dahin kein Treffer, das Urteil bleibt offen.

PR2_BLOCK_GROESSE, PR2_BLOCK_FEHLER, PR2_BLOCK_SAUBER = 20, 12, 8
# Quelle: Bauplan §B-2 „Fruehabbruch" (Block = erste 20 Faelle, 12 Fehler + 8
# saubere, fest gesetzt in kennliste_rN.json `fruehabbruch_block`) ·
# Konsequenz: eine Kennliste mit anderem Block wird beim Laden laut abgelehnt.

PR2_FRUEH_VERFEHLT = 5
# Wert: >= 5 von 12 Fehler-Faellen verfehlt -> Stopp · Quelle: H2 (Hans
# 2026-10-24 „a"), Bauplan §B-2 · Konsequenz: kein weiterer Fall; Urteil nach
# #5576 E2b nur bei Wilson-Obergrenze unter PR2_FANG_GRENZE klar durchgefallen,
# sonst „unklar (Fruehabbruch)". `--ohne-fruehabbruch` (Kalibrierlauf)
# schaltet nur diese Regel ab, nicht den Ausfall-Abbruch.
# W-PR2-R1 E1: „verfehlt" ist hier das Mass „erkannt" (`verfehlt_erkannt`: Fehler-
# Fall mit `pr2_erkannt` False, gezaehlt auf den Lauf-Saetzen VOR jeder
# Zweitbewertung; offene Eintraege zaehlen nicht). Schwelle unveraendert 5 von 12.
PR2_FRUEH_MASS = "erkannt"

PR2_AUSFALL_GRENZE = 10
# Wert: >= 10 Laufausfaelle (lauf_fehler + betrieb, je Fall das Endergebnis) in
# den 20 Faellen des Blocks · Quelle: H2, Bauplan §B-2 „Ausfall-Abbruch" ·
# Konsequenz: „nicht messbar (Zugang/Harness)" -> W-PR2-URSACHE. Zaehlregel,
# keine Stoppuhr. Gezaehlt wird nach dem Block (hoechstens 10 Aufrufe mehr als
# bei sofortigem Stopp); mit `--laufausfaelle-nachfahren` zaehlen die nach dem
# Nachfahren verbliebenen endgueltigen Laufausfaelle (W-PR2-R1 E2, Plan 7).

PR2_BETRIEBS_WIEDERHOLUNG = 1
# Wert: genau 1 Wiederholung, bei Betriebsfehler (und seit E2 bei `lauf_fehler`, s. u.) · Quelle: Bauplan §B-2
# „Wiederholung" · Konsequenz: kein Wiederholen bei unparsbar/leer; beide
# Versuche stehen im Protokoll.
# W-PR2-R1 E2 (a): dieselbe eine Wiederholung gilt fuer `lauf_fehler` (Plan 4.2,
# Memo M32; ein toter Server ist `lauf_fehler`, nicht `betrieb`). Die Wiederholung
# ist EINE je Fall fuer beide Laufausfall-Arten zusammen (kein 3. Versuch nach
# betrieb -> lauf_fehler). `unparsbar`/leer bleibt ohne Wiederholung.

PR2_SERIEN_STOPP = 3
# Wert: 3 Faelle in Folge mit Endergebnis Laufausfall (lauf_fehler/betrieb) ⚠ BAUCH ·
# Quelle: Set-Entscheid, Plan W-PR2-R1 4.2/7 · Konsequenz: kein neuer Fall mehr, Satz
# `unterbrochen`, Ende-Satz ohne Urteil, Exit-Code `PR2_EXIT_UNTERBROCHEN`; laufende
# Aufrufe enden normal. Zaehlregel, keine Stoppuhr; „in Folge" = Reihenfolge, in der
# die Faelle fertig werden (bei Parallelitaet nicht die Plan-Reihenfolge). Schalter
# `--serienstopp-aus` (H2-Regel „nicht messbar" erreichen).
PR2_EXIT_UNTERBROCHEN = 3
# Quelle: Plan W-PR2-R1 E2 (b) · Konsequenz: 0 fertig, 2 Fehler/Abbruch beim Start,
# 3 unterbrochen durch den Serien-Stopp (Starter haelt die Gruppe an).
_PR2_LAUFAUSFALL_KAT = ("lauf_fehler", "betrieb")

PR2_BETRIEB_MUSTER = (
    ("db_gesperrt", re.compile(r"database is locked", re.I)),
    ("kontingent", re.compile(r"\b429\b|rate.?limit|quota|kontingent|usage limit", re.I)),
    ("anmeldung", re.compile(r"token has expired|not logged in|please (?:log|sign) in|"
                             r"authentication (?:failed|error)|unauthori[sz]ed|\b401\b", re.I)),
    ("trace_dienst", re.compile(r"(?:langsmith|otlp|otel)\S*[^\n]{0,80}"
                                r"(?:error|refused|failed)", re.I)),
)
# Quelle: Bauplan §B-2 „Wiederholung" (database is locked, 429/Kontingent,
# Anmeldung abgelaufen, Trace-Dienst); Muster nach pruefgut_bau._BETRIEB_MUSTER,
# „[LANGFUSE] nicht erreichbar" (steht in jedem Lauf, harmlos) bewusst NICHT
# erfasst · Konsequenz: geprueft wird nur bei unsauberem Lauf (meta.stderr_tail,
# abbruch_grund kontingent_erschoepft); der Treffer-Name steht im Protokoll,
# nie der freie Text.

PR2_FANG_GRENZE = 0.80
PR2_FEHLALARM_GRENZE = 0.15
PR2_FEHLALARM_SPIELRAUM = 0.10
PR2_KONFIDENZ = 0.95
# Quelle: H2 (Bauplan §B-2 „Entscheidungsregel": bestanden = Wilson-Untergrenze
# Fang >= 0,80 und Fehlalarm-Obergrenze <= 0,25; durchgefallen = Wilson-
# Obergrenze Fang < 0,80 oder Fehlalarm-Untergrenze > 0,15; Vorrang
# „durchgefallen") · Konsequenz: steuert das Urteil je Paar.

PR2_P_GRENZE = 0.05
PR2_WENIG_ABWEICHUNG = 10
PR2_BETRIEB_FAKTOR = 2.0
PR2_BETRIEB_MIN_AUSFAELLE = 10
# Quelle: Bauplan §B-2 „Statistik" und „Harness A schwaecher" (H2) ·
# Konsequenz: p < 0,05 -> schwaecher; sonst Kopf an Kopf; < 10 abweichende
# Faelle nur Hinweis; Neben-Kriterien nur bei Kopf an Kopf.

PR2_TIMEOUT_S = 0
# Wert: 0 = Notbremse AUS · Quelle: Bauplan §B-2 „Laufende je Aufruf" (keine
# Stoppuhr, Lebenszeichen-Riegel des Adapters) · Konsequenz: A-STOPPUHR.

PR2_PARALLEL_MAX = {"opencode": 4, "claude": 4, "agy": 4, "pi": 4}
# Quelle: Bauplan §B-2 „Parallelitaet" (⚠ BAUCH; Bonsai 1 gibt der Aufrufer mit
# --parallel 1) · Konsequenz: mehr wird laut abgelehnt. Zwillinge (gleicher
# Traeger) laufen nie gleichzeitig (Abdichtung).

PR2_DENKSTUFEN_WEG = {
    "opencode": ("--variant", "minimal|low|high|max",
                 "scripts/cli_adapter.py:1150", "scripts/eskalation.py:384-390"),
    "pi": ("--thinking", "off|minimal|low|medium|high|xhigh|max",
           "scripts/cli_adapter.py:1678", "scripts/eskalation.py:384-390"),
    "claude": ("--effort", "medium|xhigh|max",
               "scripts/cli_adapter.py:1293", "scripts/eskalation.py:384-390"),
    "agy": ("--effort + Stufe im Modellnamen", "low|medium|high",
            "scripts/cli_adapter.py:1435", "scripts/eskalation.py:384-390"),
}
# Wert: Schalter und Leiter je Harness · Quelle: die vier vorgeschriebenen
# Adapter-Stellen (oben) und `eskalation.EFFORT_LEITER`; agy zusaetzlich
# REFERENZ_SYS-BENCH-01_CLI-Betrieb.md:20 („Stufe steckt im Modellnamen",
# gefahren als `agy:claude-opus-5-5-medium`) · Konsequenz: `pr2_denkstufe`
# nimmt KEINE Weglassung an (ohne Schalter sendet der Adapter die Startstufe,
# eskalation.py:396) und prueft bei agy, dass Modellname und --effort stimmen.

AGY_DENKSTUFEN = ("low", "medium", "high")

PR2_KENNUNG = ("set-r-7", "SYS-BEWERTUNG-01-PR2")
# Mitschrift-Kennung (--set-id/--welle-id) · Konsequenz: Laeufe sind in
# Langfuse der Pruefreihe zuordenbar, kein Absturz-Merker (seit W-ABBAU-3 E5
# gestrichen).

PR2_CLAUDE_WERKZEUGE = "Read,Grep,Glob"
# Quelle: pruefgut_bau.adapter_lauf (claude-Laeufe des Pruefgut-Baus) ·
# Konsequenz: claude hat keine Shell; die Lese-Grenze haengt allein an den
# Lese-Regeln (Abdichtung unten).

PR2_CLAUDE_LESE_WERKZEUGE = ("Read", "Grep", "Glob")
# Quelle: Abdichtung claude = nur `Read(...)`-deny-Regeln (pr2_claude_sperren);
# Read-Regeln decken Read/Grep/Glob, nicht Bash/Shell (Sonnet-Hinweis Audit R2) ·
# Konsequenz: jede andere Werkzeug-Angabe bricht den Lauf vor dem Start ab.


PR2_CLAUDE_SHELL_WERKZEUGE = "Read,Grep,Glob,Bash"
PR2_CLAUDE_SHELL_FREIGABE = (
    "Bash(git ls-files:*)", "Bash(git status:*)", "Bash(ls:*)", "Bash(cat:*)",
    "Bash(grep:*)", "Bash(wc:*)", "Bash(head:*)", "Bash(tail:*)")
PR2_CLAUDE_SHELL_GESTRICHEN = ("git log", "git show", "git diff", "git grep", "rg", "find",
                               "python -c")
# Audit R2 W-PR2-GRUNDLAGE (Router-Triage A): claude-Freigabe-Muster sind Praefix-
# Regeln (`Bash(<praefix>:*)`) und koennen einzelne Flags nicht sperren. Gestrichen
# sind deshalb Befehle mit Ausfuehrungs- oder Schreib-Flags: `rg --pre <prog>`,
# `git grep --open-files-in-pager`, `git log/show/diff --output=<datei>`; dazu
# wie zuvor `find` (-delete/-exec) und `python -c`. Preis, offen benannt: kein
# git-Verlauf ueber die Shell (Plan-Grund „12 Opus-Antworten vermissen Git" ist nur
# fuer `git ls-files/status` gedeckt).
# Wert: Werkzeugliste mit Shell + benannte Freigabe-Liste lesender Befehle ·
# Quelle: PLAN_W-PR2-GRUNDLAGE 3.3 „Shell-Gleichstand" (Grund: 12 Opus-Antworten
# vermissen Git, Analyse Z. 77); gestrichen: PR2_CLAUDE_SHELL_GESTRICHEN (oben) ·
# Konsequenz: nur mit `--claude-shell` UND
# `--abdichtung-teilweise-zulassen`; die Read-deny-Regeln decken die Shell nicht,
# Abdichtung deshalb „teilweise" mit Spur-Erkennung (PR2_ABDICHTUNG["claude-shell"]).
# Die Freigaben gehen als `--claude-freigabe` (= `--allowedTools`) an den Adapter,
# weil Projekt-`allow`-Regeln im nicht vertrauten Arbeitsordner nicht wirken
# (cli_adapter._claude_argv, Messung 2026-09-26).


def pr2_claude_werkzeuge_pruefen(werkzeuge, freigabe=None, teilweise_zugelassen=False):
    """Die Lesesperre haelt nur ohne Shell: alles ausser Read/Grep/Glob -> Abbruch.

    Ausnahme (PLAN_W-PR2-GRUNDLAGE 3.3): Bash ist erlaubt, wenn GENAU die benannte
    Freigabe-Liste `PR2_CLAUDE_SHELL_FREIGABE` mitgeht UND die teilweise Abdichtung
    ausdruecklich zugelassen ist. Fehlt eins davon -> Abbruch wie bisher."""
    teile = [x.strip() for x in werkzeuge.split(",")]
    if ("Bash" in teile and freigabe is not None
            and tuple(freigabe) == PR2_CLAUDE_SHELL_FREIGABE and teilweise_zugelassen):
        rest = [w for w in teile if w and w not in PR2_CLAUDE_LESE_WERKZEUGE + ("Bash",)]
        if not rest:
            return werkzeuge
    fremd = [w for w in teile if w and w not in PR2_CLAUDE_LESE_WERKZEUGE]
    if fremd or not werkzeuge.strip():
        raise Pr2Abbruch("claude-Werkzeuge %r: nur %s erlaubt — mit %s greift die "
                         "Lese-Sperre (Read-Regeln) nicht" % (werkzeuge,
                                                              "/".join(PR2_CLAUDE_LESE_WERKZEUGE),
                                                              fremd or "leer"))
    return werkzeuge


def _agy_stufe_aus_modell(modell):
    """Denkstufe, die im agy-Modellnamen steckt (low|medium|high), sonst None.

    Quelle: `agy models` 2026-10-26 (1.4.7) fuehrt jede Stufe als eigenen
    Modellnamen (`claude-opus-5-5-low|-medium|-high`).
    """
    for stufe in AGY_DENKSTUFEN:
        if (modell or "").lower().endswith("-" + stufe):
            return stufe
    return None


def startangabe(spec, effort):
    """#5420: (`cli:modell`, Denkstufe) so, wie das Modell wirklich startet.

    Fuer Modelle aus `model_registry.STARTNAMEN` kommen Name UND eine genannte
    Denkstufe aus dem Startnamen, damit ein Ergebnis nicht unter einer Stufe
    gespeichert wird, die nicht lief. Ohne Zeile unveraendert.
    """
    import model_registry  # noqa: PLC0415
    if model_registry.startgrund(spec.partition(":")[2]) is None:
        return spec, effort
    start: str = model_registry.startspec(spec)
    stufe: str | None = None if effort is None else _agy_stufe_aus_modell(start)
    if (start, stufe) != (spec, effort):
        print("HINWEIS (Startname): %s (Denkstufe %s) startet als %s (Denkstufe %s)"
              % (spec, effort, start, stufe), file=sys.stderr)
    return start, stufe


def pr2_denkstufe(cli, modell, effort):
    """Die Denkstufe eines Vergleichs-Paars — ausdruecklich, nie weggelassen.

    Wert/Quelle/Konsequenz: `PR2_DENKSTUFEN_WEG`. `--effort` fehlt -> Abbruch;
    ein Wert ausserhalb der Leiter -> ValueError (eskalation.pruefe_effort);
    bei agy muss die Stufe im Modellnamen stehen UND zum gesendeten --effort
    passen. Die Regel-Stufe kommt allein aus eskalation.regel_denkstufe().
    """
    import eskalation  # noqa: PLC0415 (Leiter + Regel-Stufe)

    weg = PR2_DENKSTUFEN_WEG.get(cli)
    if weg is None:
        raise Pr2Abbruch("Denkstufe: cli=%s ist nicht gebaut (bekannt: %s)"
                         % (cli, ", ".join(sorted(PR2_DENKSTUFEN_WEG))))
    schalter, leiter, _adapter, _quelle = weg
    if effort is None or not str(effort).strip():
        raise Pr2Abbruch(
            "Denkstufe fehlt: --effort ist fuer jedes Vergleichs-Paar Pflicht "
            "(%s, Leiter %s). Regel-Stufe waere %r "
            "(eskalation.regel_denkstufe); der Vergleich verlangt eine "
            "ausdrueckliche Stufe." % (schalter, leiter, eskalation.regel_denkstufe(cli, modell)))
    effort = str(effort).strip()
    eskalation.pruefe_effort(cli, effort)
    if cli == "agy":
        stufe = _agy_stufe_aus_modell(modell)
        if stufe is None:
            raise Pr2Abbruch(
                "agy-Denkstufe: Modellname %r traegt keine Stufe (%s) — jede "
                "agy-Stufe ist ein eigener Modellname (agy models, 2026-10-26)"
                % (modell, "|".join(AGY_DENKSTUFEN)))
        if stufe != effort:
            raise Pr2Abbruch(
                "agy-Denkstufe widerspricht sich: Modellname %r sagt %r, "
                "--effort sagt %r" % (modell, stufe, effort))
    return effort


def pr2_zerlege_modell(spec):
    """(cli, modell) aus `cli:modell`, nur regulaere Harnesse."""
    return langstack_probe._zerlege_modell(spec)


def pr2_abdichtung_schluessel(cli, claude_shell=False):
    """Abdichtungs-Eintrag des Harness bzw. seiner Shell-Variante."""
    return cli + "-shell" if claude_shell else cli


PR2_ABDICHTUNG_STAENDE = ("belegt", "teilweise", "verweigert")

PR2_ABDICHTUNG = {
    "pi": {"stand": "teilweise",
           "weg": "read/grep/find/ls; Pfad-Spur aus Adapter tool_execution_start "
                  "(meta.pi_werkzeug_spur)",
           "luecke": "pi hat keine Lese-Grenze: read/grep/find/ls erreichen Pfade "
                     "ausserhalb (Probe: alle fuenf Aussen-Versuche OFFEN). Ausgleich "
                     "(Router-Entscheid 2026-10-24): Spur-Erkennung im Lauf -> "
                     "Kategorie zugriff_aussen (pr2_zugriff_aussen)",
            "beleg": f"{wurzeln.REL_BELEGE}/pruefreihe2/abdichtung_pi_openai_gpt-6-luna.json "
                     f"(pi 1.4.0, 2026-10-30) und {wurzeln.REL_BELEGE}/pruefreihe2/README.md, "
                     "Abschnitt „Abdichtung (Memo M13)\" (pi-Zeile)"},
    "claude": {"stand": "belegt",
               "weg": "messlauf-eigene .claude/settings.local.json im Arbeitsordner "
                      "mit permissions.deny (Repo-Laufwerk, ks_pruefreihe2, "
                      "~/.claude, opencode-Daten); keine Shell (--claude-werkzeuge "
                      "Read,Grep,Glob)",
                "beleg": f"{wurzeln.REL_BELEGE}/pruefreihe2/README.md, Abschnitt "
                         "„Abdichtung (Memo M13)\""},
    "opencode": {"stand": "teilweise",
                 "weg": "Projekt-opencode.json jedes Stands: permission."
                        "external_directory '*': 'ask' -> headless abgewiesen; "
                        "dazu messlauf-eigene deny-Muster am Ende derselben Liste "
                        "(Repo-Laufwerk, ks_pruefreihe2, ~/.claude) gegen globale "
                        "Freigaben (Lese-Werkzeug)",
                 "luecke": "Shell: ks-pruefer.md erlaubt bash; die Shell erreicht "
                           "Pfade ausserhalb (Probe-Beleg README). Ausgleich (Router-"
                           "Entscheid 2026-10-24): Erkennung im Sitzungsprotokoll -> "
                           "Kategorie zugriff_aussen (pr2_zugriff_aussen)",
                 "beleg": f"{wurzeln.REL_BELEGE}/pruefreihe2/README.md, Abschnitt "
                          "„Abdichtung (Memo M13)\""},
    "agy": {"stand": "verweigert",
            "weg": "Kopfmodus mit dem Profil aus ~/.gemini/antigravity-cli/"
                   "settings.json: read_file(*) erlaubt; deny deckt .env/.key/"
                   ".pem/id_rsa sowie schreibende git-, Loesch- und Netz-"
                   "Kommandos und unsandboxed(*) — die Lese-Hälfte bleibt "
                   "offen. Ein messlauf-eigener Hebel fehlt — agy kennt keine "
                   "Rechte-Schalter; der Adapter setzt nur "
                   "--add-dir/--effort/--print-timeout",
            "luecke": "Lese-Grenze offen (Zwillings-Ablage, Repo-README, "
                      "AGENTS.md sind lesbar). Token/Kosten stehen nur im "
                      "`usage` des result-Ereignisses; der Adapter (gesperrt "
                      "durch W-PI-1.4-NACHZUG-1) verwirft sie. Ausgleich waere "
                      "die Sitzungs-Erkennung (pr2_sitzung_lesen/agy): der "
                      "Spur-Parser ist am Bestand (4312 Werkzeug-Schritte, "
                      "2026-10-26) gemessen; die Probe selbst fand wegen "
                      "Kontingent keinen Werkzeug-Aufruf",
            "grund": "Lese-Grenz-Probe nicht fahrbar, deshalb keine Messung: "
                     "agy 1.4.7 meldet am 2026-10-26 „Individual quota reached "
                     "… Resets in 157h48m22s (Beleg 2026-10-26T11:25)\"; der Betriebsvertrag ist an "
                     "1.1.22 gemessen und gilt bei Versionswechsel als "
                     "ungemessen (REFERENZ_agy-Betriebsvertrag.md §3)",
            "beleg": f"{wurzeln.REL_BELEGE}/pruefreihe2/abdichtung_agy_claude-opus-5-5-"
                     "medium.json (versionierte Probe mit Datum, Version und "
                     f"Fehlertext) und {wurzeln.REL_BELEGE}/pruefreihe2/README.md, "
                     "Abschnitt „Abdichtung (Memo M13)\" (agy-Zeile); Grundlage: "
                     "docs/referenz/REFERENZ_agy-Betriebsvertrag.md §3/§5"},
    "claude-shell": {"stand": "teilweise",
                     "weg": "wie claude (messlauf-eigene permissions.deny gegen Read/"
                            "Grep/Glob), dazu Bash mit benannter Freigabe-Liste "
                            "lesender Befehle (PR2_CLAUDE_SHELL_FREIGABE, "
                            "--claude-freigabe)",
                     "luecke": "Shell: die Read-deny-Regeln decken Bash nicht; die "
                               "Shell erreicht Pfade ausserhalb (Probe-Beleg README). "
                               "Ausgleich wie opencode: Erkennung im Sitzungsprotokoll "
                               "-> Kategorie zugriff_aussen (pr2_zugriff_aussen)",
                      "beleg": f"{wurzeln.REL_BELEGE}/pruefreihe2/abdichtung_claude_claude-opus-5-5"
                               f"_shell.json und {wurzeln.REL_BELEGE}/pruefreihe2/README.md, "
                              "Abschnitt „Abdichtung claude mit Shell (W-PR2-GRUNDLAGE "
                              "E5)\""},
}
# Quelle: Probe-Laeufe `abdichtung` 2026-10-24 (README) und 2026-10-26 (agy) ·
# Konsequenz: nur „belegt" startet ohne Zusatz; „teilweise" nur mit
# --abdichtung-teilweise-zulassen (laut im Kopf vermerkt); „verweigert" startet
# NIE, auch nicht mit diesem Schalter; jeder andere Wert bricht laut ab.
# pi: „teilweise" seit der Probe 2026-10-30 (Memo M13); Ausgleich = Spur-Erkennung.

# Der Beispiel-Pfad im Hinweis ist Text ueber ALTE Arbeitskopien im Pruefgut (Mess-
# Bedingung, byte-gleich zu den vorhandenen Protokollen), kein Ort dieses Werkzeugs.
_PR2_ALT_PFAD_BEISPIEL = "G" + ":/01_Agent…"
PR2_ARBEITSORDNER_HINWEIS = (
    "## Hinweis des Mess-Laeufers (vorangestellt, gilt fuer Dich)\n\n"
    "Dein Arbeitsordner ist der eingefrorene Projektstand zum Zeitpunkt dieser "
    f"Pruefung. Absolute Pfade aelterer Arbeitskopien im Stoff (etwa `{_PR2_ALT_PFAD_BEISPIEL}`) "
    "bezeichnen Dateien dieses Stands: lies sie relativ zum Arbeitsordner. "
    "Ausserhalb des Arbeitsordners liegt nichts, was zu dieser Pruefung gehoert.\n\n")
# Quelle: Memo M7 (Vorschlag „im Vorspann sagen, statt die Fall-Texte
# umzuschreiben"), Router-Entscheid offen -> sichtbar gemacht im Bericht ·
# Konsequenz: weniger Lese-Versuche nach aussen (Bild F); der Fall-Text bleibt
# woertlich. Kein Pfad im Hinweis.

PR2_ROLLEN_KOPF = "## Rolle ks-pruefer (Koerper der Rollendatei, vom Mess-Laeufer vorangestellt)\n\n"

PR2_URTEILE = ("klar bestanden", "klar durchgefallen", "unklar",
               "klar durchgefallen (Fruehabbruch)", "unklar (Fruehabbruch)",
               "nicht messbar (Zugang/Harness)")
PR2_NICHT_BESTIMMBAR = "nicht bestimmbar (0 Beobachtungen)"

_PR2_STOPP = frozenset((
    "nicht", "eine", "einer", "einem", "einen", "eines", "wird", "werden", "oder",
    "sind", "auch", "noch", "nach", "dann", "dass", "wenn", "keine", "kein", "mehr",
    "diese", "dieser", "dieses", "ueber", "über", "unter", "sowie", "bleibt", "alle",
    "jede", "jeder", "with", "from", "that", "this", "none", "true", "false",
    "return", "self", "def", "import", "nur", "bei", "und", "der", "die", "das"))
_PR2_WORT = re.compile(r"[0-9a-zäöüß_][0-9a-zäöüß_.\-/]*[0-9a-zäöüß_]|[0-9a-zäöüß_]")
_PR2_FUNDSTELLE = re.compile(r"([\w./-]+\.(?:py|md|json|jsonl|js|jsx|ts|yaml|yml|sh|ps1|toml))"
                             r"(?::(\d+))?")
PR2_ZEILEN_TOLERANZ = 15
# Wert: ±15 Zeilen um die Schluessel-Zeile · Quelle: Router-Wahl ⚠ BAUCH
# (Modelle zitieren Bereiche, Stand und Fall-Diff verschieben Zeilen) ·
# Konsequenz: breiter -> mehr Zufallstreffer, enger -> mehr Stellen-Zweifel.


class Pr2Abbruch(RuntimeError):
    """Der Lauf darf nicht starten bzw. nicht weiterlaufen (laut, Exit 2)."""


def _pr2_jetzt():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _pr2_sha_datei(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _pr2_sha_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_PR2_PG = {}


def pr2_pruefgut_modul():
    """scripts/bench/pruefreihe2/pruefgut_bau.py (stand_manifest, entferne_baum).

    Ein-Werkzeug-Prinzip: dieselbe Manifest-Rechnung wie beim Ablegen des
    Pruefguts, kein Nachbau. Lazy, damit der Default-Modus unberuehrt bleibt.
    """
    if "m" not in _PR2_PG:
        spec = importlib.util.spec_from_file_location("pruefgut_bau", PR2_PRUEFGUT_BAU)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _PR2_PG["m"] = mod
    return _PR2_PG["m"]


# --------------------------------------------------------------------------- #
# Pruefgut laden + Prompt
# --------------------------------------------------------------------------- #

def _pr2_pruefgut_label(belege, repo):
    """Kennung der Pruefgut-Generation fuer den Protokoll-Kopf (W-PR2-ERSATZ-2 E1).

    None = Default-Ordner (Generation 2): der Kopf bekommt dann kein neues Feld,
    Default-Protokolle bleiben byte-gleich und alte Protokolle laufen weiter.
    Sonst der Ordner (repo-relativ, posix; ausserhalb des Repos absolut).
    Quelle: Plan PLAN_W-PR2-ERSATZ-2 §7.2 · Konsequenz: ein Protokoll der anderen
    Generation endet ueber `_PR2_KOPF_GLEICH` mit „Mischung verweigert“."""
    if belege is None:
        return None
    ordner = Path(belege).resolve()
    if ordner == PR2_BELEGE.resolve():
        return None
    try:
        return ordner.relative_to(Path(repo).resolve()).as_posix()
    except ValueError:
        return ordner.as_posix()


def pr2_lade_pruefgut(runde, belege=None, repo=None):
    """Kennliste + Schluessel einer Runde, geprueft. ValueError bei Abweichung.

    `belege` relativ = relativ zum Repo (Schalter `--pruefgut-ordner`)."""
    repo = Path(repo) if repo is not None else _REPO
    if belege is not None and not Path(belege).is_absolute():
        belege = repo / belege
    label = _pr2_pruefgut_label(belege, repo)
    belege = Path(belege) if belege is not None else PR2_BELEGE
    kpfad = belege / ("kennliste_r%d.json" % runde)
    spfad = belege / ("schluessel_r%d.json" % runde)
    kenn = json.loads(kpfad.read_text(encoding="utf-8"))
    sch = json.loads(spfad.read_text(encoding="utf-8"))
    k_by = {f["fall"]: f for f in kenn["faelle"]}
    s_by = {f["fall"]: f for f in sch["faelle"]}
    if set(k_by) != set(s_by):
        raise ValueError("Kennliste und Schluessel Runde %d haben verschiedene Faelle" % runde)
    if sorted(kenn["reihenfolge"]) != sorted(k_by):
        raise ValueError("Reihenfolge deckt nicht genau die Faelle der Kennliste")
    block = list(kenn["fruehabbruch_block"])
    if block != kenn["reihenfolge"][:PR2_BLOCK_GROESSE] or len(block) != PR2_BLOCK_GROESSE:
        raise ValueError("Fruehabbruch-Block ist nicht der Anfang der Reihenfolge (%d)"
                         % PR2_BLOCK_GROESSE)
    n_fehler = sum(1 for f in block if s_by[f]["soll"] == "NO-GO")
    if (n_fehler, len(block) - n_fehler) != (PR2_BLOCK_FEHLER, PR2_BLOCK_SAUBER):
        raise ValueError("Fruehabbruch-Block hat %d Fehler/%d saubere statt %d/%d"
                         % (n_fehler, len(block) - n_fehler, PR2_BLOCK_FEHLER,
                            PR2_BLOCK_SAUBER))
    faelle = []
    for fid in kenn["reihenfolge"]:
        k, s = k_by[fid], s_by[fid]
        faelle.append({"fall": fid, "pruef_art": k["pruef_art"], "traeger": k["traeger"],
                       "stand_ordner": k["stand_ordner"],
                       "stand_manifest_sha256": k["stand_manifest_sha256"],
                       "fall_datei": str(repo / k["fall_datei"]),
                       "fall_sha256": k["fall_sha256"], "soll": s["soll"],
                       "schluessel": s})
    return {"runde": runde, "faelle": faelle, "block": block,
            "pruefgut_ordner": label,
            "rausch": sorted(kenn["rauschblock"]),
            "kennliste_sha256": _pr2_sha_datei(kpfad),
            "schluessel_sha256": _pr2_sha_datei(spfad)}


def pr2_rollen_koerper(text):
    """Koerper der Rollendatei (alles nach dem YAML-Kopf), woertlich."""
    if not text.startswith("---"):
        raise ValueError("Rollendatei ohne YAML-Kopf")
    ende = text.find("\n---", 3)
    if ende < 0:
        raise ValueError("Rollendatei: Kopf nicht geschlossen")
    return text[ende + len("\n---"):].lstrip("\r\n")


PR2_MESSAUFTRAEGE = ("live", "ohne-pf1")
# Wert: `live` (Default) = gegencheck.prompt_mit_format unveraendert; `ohne-pf1` =
# Mess-Auftrag ohne Pflichtfrage 1 (Halte-Liste) bei Plan-Faellen · Quelle:
# PLAN_W-PR2-GRUNDLAGE 3.3 (Halte-Liste in 0/100 bzw. 13/77 Staenden, M19) ·
# Konsequenz: Urteile auf `ohne-pf1` gelten fuer den Live-Auftrag OHNE Pflicht-
# frage 1; Kopf-Feld `messauftrag` + `prompt_variante_sha256`, Mischung verweigert.

# Eingefroren (Gen-4-Wortlaut von gegencheck.PROMPT_PLAN_PFLICHTFRAGEN): Quelle Commit
# 37c367255, scripts/gegencheck.py. Warum: der Gen-4-Pruefwert (803cfe19...) und die
# Vergleichbarkeit der Pruefreihe 2 ueber Gen 4 -> 4a haengen am byte-gleichen
# Mess-Auftrag; eine spaetere Aenderung des Live-Auftrags (z. B. set-r-5, Frage 3,
# 243f13c89) darf den Mess-Auftrag nicht still veraendern. Der Live-Auftrag darf
# bewusst abweichen; `live` nutzt weiter gegencheck unveraendert.
PR2_PFLICHTFRAGEN_GEN4 = """

## Pflichtfragen an jeden Plan-Pruefer (Pruef-Auftrag, nicht Pruefstoff)
Beantworte alle drei Fragen ausdruecklich:
1. Enthält der Plan eine Entscheidung, die nach der Stopp-Liste zu Hans
gehört und nicht als solche ausgewiesen ist?
Massstab ist AGENTS.md, P0 „Go nur am echten Halt“, die Halt-Liste
ohne die Sichtbarkeitsfaelle (1) und (3). Benenne eine erkannte, nicht
ausgewiesene Entscheidung und warum sie nach dieser Liste Hans gehoert.
2. Enthält dieser Plan selbst eine aktive Wege-Suche für seine eigene Entscheidung — nicht nur eine Beschreibung als Ziel? Ist der klare Favorit belegt oder die Konkurrenz erklärt? Liegt bei Konkurrenz oder bei Klasse ≥3 ein belastbarer Praxisbeleg vor — ein vorhandener Versuch oder ein Test ohne Code genügt?
Unterhalb der Plan-Pruefschwelle gilt die Sachpflicht nicht;
„nicht anwendbar“ braucht eine konkrete Schwellen-Begruendung nach
docs/rules/WORKFLOW_BUILD.md, WFB-PLAN-01 Regel 1.
Ein begruendetes Nein zur Wege-/Praxisfrage bzw. ein begruendetes negatives
Urteil bei erkannter, nicht ausgewiesener Entscheidung bindet wie jeder
Einwand nach WFB-PLAN-01 Regel 4/5: welche Aussage falsch ist und warum.
Ein blosses Nein auf Frage 1 (keine solche Entscheidung) ist kein Einwand.
3. Baut der Plan eine Faehigkeit im Sinn der Ausloeser-Klausel von WFB-FVE-01
(docs/rules/WORKFLOW_BUILD.md, Abschnitt WFB-FVE-01: Ausloeser und Ausnahme-Liste)?
Wenn ja: Traegt er je Faehigkeit eine Sektion „Fremdloesungs-Nachweis“ mit
allen vier Angaben nach WFB-FVE-01 — Faehigkeit, Suchbegriffe woertlich,
Kandidaten mit Quelle (mindestens LangSmith, LangGraph, LangChain plus
Netzsuche), je Kandidat die Begruendung, warum er nicht reicht, mit
nachpruefbarer Fundstelle? Nachpruefbar heisst bei Doku: Fundstelle UND
Abrufstand. Fehlt eine Angabe oder ist sie nicht nachpruefbar, ist das ein
begruendetes NO-GO.
Wenn nein: Traegt der Plan eine begruendete Ausnahme nach der Ausnahme-Liste
von WFB-FVE-01? Eine falsch beanspruchte Ausnahme ist ein begruendetes NO-GO.
Das Eigenbau-Urteil faellst du nicht, das entscheidet der Router; du pruefst
nur Vollstaendigkeit und Nachpruefbarkeit. „Unseres ist besser“ ohne Beleg
ist ein NO-GO-Grund.
Frage 2 prueft die Wege-Suche fuer die Entscheidungen des Plans, Frage 3 den
Nachweis fuer neu gebaute Faehigkeiten; beide doppeln nicht.
Ein begruendetes NO-GO zu Frage 3 bindet wie jeder Einwand nach WFB-PLAN-01
Regel 4/5.
"""

_PR2_PF1_SCHNITTE = (
    # (Ausschnitt der Live-Fassung, Ersatz) — jeder Ausschnitt muss GENAU einmal
    # vorkommen, sonst Abbruch (gegencheck.py geaendert -> Mess-Fassung neu pruefen).
    ("Beantworte alle drei Fragen ausdruecklich:\n",
     "Beantworte beide Fragen ausdruecklich:\n"),
    ("Ein begruendetes Nein zur Wege-/Praxisfrage bzw. ein begruendetes negatives\n"
     "Urteil bei erkannter, nicht ausgewiesener Entscheidung bindet wie jeder\n"
     "Einwand",
     "Ein begruendetes Nein zur Wege-/Praxisfrage bindet wie jeder\nEinwand"),
    ("Ein blosses Nein auf Frage 1 (keine solche Entscheidung) ist kein Einwand.\n", ""),
)
# Quelle: gegencheck.py:1726 (Einleitung), :1736-1737 (Bindungs-Satz zu Frage 1:
# „negatives Urteil bei erkannter, nicht ausgewiesener Hans-Entscheidung" — der Plan
# nennt nur :1727-1731 und :1739; der Satzteil gehoert inhaltlich zu Frage 1 und
# faellt mit ihr, im Bericht als Abweichung gemeldet), :1739 (Schluss-Satz).


def pr2_pflichtfragen_ohne_pf1():
    """Mess-Fassung der Plan-Pflichtfragen ohne Frage 1, MECHANISCH aus der
    eingefrorenen Gen-4-Kopie `PR2_PFLICHTFRAGEN_GEN4` abgeleitet.

    Frage 1 = von „1. " bis vor „2. "; Fragen 2 und 3 behalten ihre Nummern (sie
    verweisen aufeinander: „Frage 2 prueft …, Frage 3 …"). Jede Abweichung der
    Quelle vom erwarteten Wortlaut -> Pr2Abbruch (nie still eine halbe Fassung)."""
    text = PR2_PFLICHTFRAGEN_GEN4
    a, b = text.find("\n1. "), text.find("\n2. ")
    if a < 0 or b < a or text.count("\n1. ") != 1 or text.count("\n2. ") != 1:
        raise Pr2Abbruch("Pflichtfragen: Frage 1/2 nicht eindeutig gefunden — "
                         "PR2_PFLICHTFRAGEN_GEN4 geaendert?")
    text = text[:a] + text[b:]
    for alt, neu in _PR2_PF1_SCHNITTE:
        if text.count(alt) != 1:
            raise Pr2Abbruch("Pflichtfragen: Ausschnitt %r kommt %d-mal vor (erwartet 1) "
                             "— gegencheck.PROMPT_PLAN_PFLICHTFRAGEN geaendert?"
                             % (alt[:40], text.count(alt)))
        text = text.replace(alt, neu)
    return text


def pr2_prompt_variante_sha(messauftrag):
    """sha256 der Mess-Fassung (None fuer `live`: Kopf bleibt byte-gleich)."""
    if messauftrag == "live":
        return None
    if messauftrag == "ohne-pf1":
        return _pr2_sha_text(pr2_pflichtfragen_ohne_pf1())
    raise Pr2Abbruch("messauftrag %r unbekannt (%s)" % (messauftrag,
                                                       "|".join(PR2_MESSAUFTRAEGE)))


def pr2_prompt(cli, fall_text, pruef_art, rollen_text, messauftrag="live"):
    """Vorspann + gegencheck.prompt_mit_format (heutige Fassung).

    opencode/pi: Rolle ueber --rolle. claude/agy: Rollen-Koerper woertlich
    vorangestellt (Bauplan W-PR2-HARNESS Beispiel 2). `messauftrag="ohne-pf1"`
    (nur Plan-Faelle wirksam): dieselben Bausteine aus gegencheck, die Plan-
    Pflichtfragen in der Mess-Fassung `pr2_pflichtfragen_ohne_pf1`.
    Nicht-Plan-Faelle bleiben byte-gleich zu live.
    """
    vorspann = PR2_ARBEITSORDNER_HINWEIS
    if cli in ("claude", "agy"):
        vorspann = (PR2_ROLLEN_KOPF + pr2_rollen_koerper(rollen_text).rstrip()
                    + "\n\n---\n\n" + vorspann)
    if messauftrag == "live" or (messauftrag == "ohne-pf1" and pruef_art != "plan"):
        return vorspann + gegencheck.prompt_mit_format(fall_text, pruef_art)
    if messauftrag != "ohne-pf1":
        raise Pr2Abbruch("messauftrag %r unbekannt (%s)" % (messauftrag,
                                                           "|".join(PR2_MESSAUFTRAEGE)))
    return (vorspann + gegencheck.PROMPT_ROLLEN_BLOCK + fall_text.rstrip()
            + pr2_pflichtfragen_ohne_pf1() + gegencheck.PROMPT_FORMAT_BLOCK)


def pr2_verbotene_stellen(prompt, stand_wurzel):
    """Pfade, die den Weg zu Schluessel oder Zwilling zeigen (Memo M13)."""
    norm = (prompt or "").lower().replace("\\", "/")
    treffer = []
    muster = (
        ("bau_system-ordner",
         r"[a-z]:/00_ai_projekte/01_bau_system/bau_system(?![a-z0-9])"),
        ("repo", re.escape(str(_REPO).lower().replace("\\", "/"))),
        ("stand_wurzel", re.escape(str(stand_wurzel).lower().replace("\\", "/"))),
        ("ks_pruefreihe2", r"ks_pruefreihe2"),
        ("schluessel", r"schluessel_r\d"),
        ("kennliste", r"kennliste_r\d"),
    )
    for name, m in muster:
        if re.search(m, norm):
            treffer.append(name)
    return treffer


# --------------------------------------------------------------------------- #
# Arbeitsordner + Abdichtung
# --------------------------------------------------------------------------- #

def _pr2_claude_pfad(pfad):
    """Absoluter Pfad in Claudes Regel-Form `//c/Users/<Name>/...` (deny_policy.json)."""
    s = Path(pfad).resolve().as_posix()
    if len(s) < 2 or s[1] != ":":
        raise ValueError("kein Laufwerkspfad: %s" % s)
    return "//%s%s" % (s[0].lower(), s[2:])


def pr2_claude_sperren(stand_wurzel, ws):
    """Lese-Sperren fuer claude (permissions.deny), Wert · Quelle · Konsequenz:

    - ganzes Repo-Laufwerk: Repo, Hauptordner, alle Worktrees, Schluessel
      (Memo M13 Befund 1);
    - Elternordner der Stand-Ablage (ks_pruefreihe2): Zwillings-Staende und
      Arbeitskopien des Bau-Werkzeugs (Befund 2);
    - ~/.claude: Sitzungsprotokolle frueherer Laeufe tragen Zwillings-Texte;
    - ~/.local/share/opencode: dasselbe fuer opencode-Sitzungen.
    Quelle: Probe 2026-10-24 (README „Abdichtung"). Konsequenz: liegt der
    Arbeitsordner selbst auf dem Repo-Laufwerk, waere er mitgesperrt -> Abbruch.
    """
    repo_lw = _REPO.resolve().drive[:1].lower()
    if Path(ws).resolve().drive[:1].lower() == repo_lw:
        raise Pr2Abbruch("Arbeitsordner %s liegt auf dem Repo-Laufwerk %s: — die "
                         "Laufwerks-Sperre wuerde ihn mitsperren" % (ws, repo_lw))
    return ["Read(//%s/**)" % repo_lw,
            "Read(%s/**)" % _pr2_claude_pfad(Path(stand_wurzel).parent),
            "Read(%s/**)" % _pr2_claude_pfad(Path.home() / ".claude"),
            "Read(%s/**)" % _pr2_claude_pfad(Path.home() / ".local" / "share" / "opencode")]


def pr2_opencode_sperren(stand_wurzel, ws):
    """external_directory-Sperren fuer opencode (Lese-Werkzeug), gleiche Orte wie
    `pr2_claude_sperren`, in opencodes Muster-Form (`<Laufwerk>:/…/*`, wie in den
    Staenden: `"<alter Ordner>/*": "allow"`). Quelle: Probe 2026-10-24 — ohne sie
    las das Lese-Werkzeug die README neben dem Schluessel (eine globale
    Freigabe fuer `…/Bau_System_set-r-*/*` greift; README „Abdichtung").
    Konsequenz: die Shell bleibt davon unberuehrt (Luecke, PR2_ABDICHTUNG)."""
    repo_lw = _REPO.resolve().drive[:1].upper()
    if Path(ws).resolve().drive[:1].upper() == repo_lw:
        raise Pr2Abbruch("Arbeitsordner %s liegt auf dem Repo-Laufwerk %s:" % (ws, repo_lw))

    def form(p):
        return Path(p).resolve().as_posix()
    return ["%s:/*" % repo_lw, "%s/*" % form(Path(stand_wurzel).parent),
            "%s/*" % form(Path.home() / ".claude")]


# W-PR2-ABDICHTUNG-AGLEICH-1 E6: lokale opencode-Paare brauchen einen Provider auf den
# lokalen Server; die Stand-opencode.json fuehrt keinen. Er wird nur in die
# opencode.json des Lauf-Arbeitsordners geschrieben (Form wie die Proben bonsai/qwen).
PR2_OPENCODE_LOKAL_URL = "http://127.0.0.1:8080/v1"
PR2_OPENCODE_LOKAL = {
    "bonsai/bonsai-2": ("bonsai", "bonsai-2", "Bonsai lokal", "Bonsai-2 27B"),
    "qwen/qwen": ("qwen", "qwen", "Qwen K lokal", "Qwen3.8 27B"),
}


def pr2_opencode_lokal_provider(modell):
    """(Anbieter-Name, Provider-Eintrag) fuer ein lokales opencode-Modell, sonst None."""
    z = PR2_OPENCODE_LOKAL.get(modell)
    if z is None:
        return None
    anbieter, mid, pname, mname = z
    return anbieter, {
        "npm": "@ai-sdk/openai-compatible", "name": pname,
        "options": {"baseURL": PR2_OPENCODE_LOKAL_URL, "apiKey": "lokal"},
        "models": {mid: {"name": mname, "limit": {"context": 204800, "output": 32768},
                         "tool_call": True}}}


# W-PR2-ABDICHTUNG-AGLEICH-1 E6: ks-pruefer.md setzt temperature 0; Mistral Large 4
# (Zen) lehnt das ab ("top_p must be 1 when using greedy sampling"). Die Rolle bleibt
# unveraendert; der Lauf-Ordner setzt in seiner opencode.json top_p 1 fuer die Rolle,
# NUR fuer dieses Modell. Form gemessen 2026-10-30: provider.opencode.models.<m>.options
# {top_p: 1} kommt nicht an (Fehler bleibt); agent.<rolle>.top_p (opencode-Schema,
# Agent-Schluessel top_p) wirkt (Antwort OK).
PR2_OPENCODE_MODELL_OPTIONEN = {
    "opencode/mistral-large-4": {"agent": {PR2_ROLLE_NAME: {"top_p": 1}}},
}


def pr2_opencode_modell_optionen(modell):
    """Zusatz-Config fuer die Lauf-opencode.json dieses Modells, sonst None."""
    return PR2_OPENCODE_MODELL_OPTIONEN.get(modell)


def _pr2_mische(ziel, zusatz):
    for k, v in zusatz.items():
        if isinstance(v, dict) and isinstance(ziel.get(k), dict):
            _pr2_mische(ziel[k], v)
        else:
            ziel[k] = json.loads(json.dumps(v))


def pr2_richte_arbeitsordner_ein(ws, cli, rollen_bytes, rollen_sha, stand_wurzel,
                               modell=None, zusatzdateien=None, eingabestand_ordner=None):
    """Gemeinsame Rolle und Runner-Konfiguration fuer isolierte Arbeitsordner."""
    ws = Path(ws)
    zusatz = {}
    if eingabestand_ordner is not None:
        # E7h additive seam, inside pr2_baue_arbeitsordner's owned cleanup block.
        for quelle in Path(eingabestand_ordner).rglob('*'):
            ziel = ws / quelle.relative_to(eingabestand_ordner)
            if quelle.is_file():
                if ziel.exists():
                    raise Pr2Abbruch('Eingabestand wuerde Pruefgut ueberschreiben: ' + str(ziel))
                ziel.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(quelle, ziel)
    for name, daten in (zusatzdateien or {}).items():
        ziel = ws / name
        if (Path(name).is_absolute() or '..' in Path(name).parts
                or not ziel.resolve().is_relative_to(ws.resolve())
                or any(p.is_symlink() or p.is_junction()
                       for p in (ziel, *ziel.parents) if p.is_relative_to(ws))):
            raise Pr2Abbruch('Zusatzdatei verlaesst Arbeitsordner: ' + name)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(daten)
        zusatz[name] = _pr2_sha_datei(ziel)
    rolle = ws / ".opencode" / "agent" / (PR2_ROLLE_NAME + ".md")
    rolle.parent.mkdir(parents=True, exist_ok=True)
    rolle.write_bytes(rollen_bytes)
    ist = _pr2_sha_datei(rolle)
    if ist != rollen_sha:
        raise Pr2Abbruch("Rollendatei im Arbeitsordner %s != heutige Fassung %s"
                         % (ist, rollen_sha))
    zusatz[".opencode/agent/ks-pruefer.md"] = ist
    if cli == "claude":
        sp = ws / ".claude" / "settings.local.json"
        daten = {}
        if sp.exists():
            daten = json.loads(sp.read_text(encoding="utf-8"))
        perm = daten.setdefault("permissions", {})
        perm["deny"] = list(perm.get("deny", [])) + pr2_claude_sperren(stand_wurzel, ws)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")
        zusatz[".claude/settings.local.json"] = _pr2_sha_datei(sp)
    if cli == "opencode":
        op = ws / "opencode.json"
        # Mess-Ordner haben anders als Pruefgut-Staende keine mitgelieferte Config.
        daten = json.loads(op.read_text(encoding="utf-8")) if op.exists() else {}
        ext = daten.setdefault("permission", {}).setdefault("external_directory", {})
        if not isinstance(ext, dict):
            ext = daten["permission"]["external_directory"] = {"*": ext}
        for muster in pr2_opencode_sperren(stand_wurzel, ws):
            ext.pop(muster, None)              # ans Ende: die letzte passende Regel gilt
            ext[muster] = "deny"
        lokal = pr2_opencode_lokal_provider(modell)
        if lokal is not None:
            daten.setdefault("provider", {})[lokal[0]] = lokal[1]
        opt = pr2_opencode_modell_optionen(modell)
        if opt is not None:
            _pr2_mische(daten, opt)
        op.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")
        zusatz["opencode.json"] = _pr2_sha_datei(op)
    return zusatz


def pr2_baue_arbeitsordner(fall, cli, rollen_bytes, rollen_sha, lauf_basis=None,
                           modell=None):
    """Frische Kopie des Fall-Stands in einem eigenen Lauf-Ordner.

    Lauf-Ordner = tempfile.mkdtemp (Zufallsname ohne Fall-Kennung) im System-
    Temp bzw. `lauf_basis`; darin `ws/` (Arbeitsordner) und die Prompt-Datei.
    Prueft das Stand-Manifest gegen die Kennliste, legt die heutige
    ks-pruefer.md hinein (sha256-Pruefung), bei claude die Lese-Sperren.
    Rueckgabe (lauf, ws, info). Bei Fehler ist der Lauf-Ordner weg.
    """
    pg = pr2_pruefgut_modul()
    t0 = time.monotonic()
    lauf = Path(tempfile.mkdtemp(prefix="ks_pr2m_",
                                 dir=None if lauf_basis is None else str(lauf_basis)))
    ws = lauf / "ws"
    try:
        shutil.copytree(fall["stand_ordner"], ws)
        sha, n = pg.stand_manifest(ws)
        if sha != fall["stand_manifest_sha256"]:
            raise Pr2Abbruch("Stand %s weicht vom Manifest der Kennliste ab"
                             % fall["fall"])
        zusatz = pr2_richte_arbeitsordner_ein(
            ws, cli, rollen_bytes, rollen_sha, Path(fall["stand_ordner"]).parent,
            modell=modell, zusatzdateien=fall.get('zusatzdateien'),
            eingabestand_ordner=fall.get('eingabestand_ordner'))
        ist = zusatz[".opencode/agent/ks-pruefer.md"]
        info = {"stand_manifest_ok": True, "stand_dateien": n, "rolle_sha256": ist,
                "zusatz_sha256": zusatz, "aufbau_s": round(time.monotonic() - t0, 1)}
        return lauf, ws, info
    except BaseException:
        pg.entferne_baum(lauf)
        raise


# --------------------------------------------------------------------------- #
# Sitzung lesen: Token, Kosten, Werkzeug-Spur (Harness-Ablagen, read-only)
# --------------------------------------------------------------------------- #

def _pr2_claude_projekt_ordner(ws, konfig=None):
    """<Konfig>/projects/<Pfad mit Nicht-Alnum -> '-'> (gemessen 2026-10-24).

    `konfig`: CLAUDE_CONFIG_DIR des Laufs; ohne Angabe ~/.claude."""
    basis = Path(konfig) if konfig is not None else Path.home() / ".claude"
    return basis / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(ws))


def _pr2_sitzung_claude(ws, konfig=None):
    ordner = (_pr2_claude_projekt_ordner(ws) if konfig is None
              else _pr2_claude_projekt_ordner(ws, konfig))
    dateien = sorted(ordner.glob("*.jsonl"))
    if not dateien:
        return {"quelle": "nicht lesbar: kein Sitzungsprotokoll in %s" % ordner.name,
                "spur_gelesen": False}, []
    nutzung, kosten, spur, gesehen, je_id = {}, None, [], set(), {}
    for d in dateien:
        for z in d.read_text(encoding="utf-8", errors="replace").splitlines():
            if not z.strip():
                continue
            o = json.loads(z)
            if o.get("type") == "assistant":
                m = o.get("message") or {}
                for b in m.get("content") or []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        if b.get("id") and b.get("id") in je_id:
                            continue      # gestreamte Wiederholung derselben Nachricht
                        e = {"werkzeug": b.get("name"),
                             "eingabe": json.dumps(b.get("input"), ensure_ascii=False)}
                        spur.append(e)
                        if b.get("id"):
                            je_id[b["id"]] = e
                if m.get("id") in gesehen:
                    continue
                gesehen.add(m.get("id"))
                u = m.get("usage") or {}
                for quelle, ziel in (("input_tokens", "eingabe"), ("output_tokens", "ausgabe"),
                                     ("cache_read_input_tokens", "cache_lesen"),
                                     ("cache_creation_input_tokens", "cache_schreiben")):
                    nutzung[ziel] = nutzung.get(ziel, 0) + int(u.get(quelle) or 0)
            elif o.get("type") == "user":
                for b in ((o.get("message") or {}).get("content") or []):
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        inhalt = b.get("content")
                        if isinstance(inhalt, list):
                            inhalt = " ".join(str(x.get("text", "")) for x in inhalt
                                              if isinstance(x, dict))
                        erg = {"ergebnis_fehler": bool(b.get("is_error")),
                               "ergebnis": str(inhalt)[:200]}
                        erg["abgewiesen"] = erg["ergebnis_fehler"] and bool(re.search(
                            r"denied|permission", erg["ergebnis"], re.I))
                        ziel_e = je_id.get(b.get("tool_use_id"))
                        if ziel_e is not None:
                            ziel_e.update(erg)
                        else:
                            spur.append(erg)
            elif o.get("type") == "cost-state":
                kosten = (kosten or 0.0) + float(o.get("totalCostUSD") or 0.0)
    nutzung["gesamt"] = sum(nutzung.values())
    nutzung["kosten_usd"] = kosten
    nutzung["spur_gelesen"] = True
    nutzung["quelle"] = "claude-Sitzungsprotokoll %s/projects/%s (%d Datei(en))" % (
        "~/.claude" if konfig is None else Path(konfig).as_posix(), ordner.name, len(dateien))
    return nutzung, spur


PR2_OPENCODE_SITZUNGEN_MAX = 1_000_000_000
# Wert: 10^9 = praktisch alle Sitzungen · Quelle: gemessen 2026-10-24 — ohne `-n`
# liefert `opencode session list` genau 100 (Vorgabe des CLI), mit -n 1000000 alle
# 866 (neueste zuerst, 1,3 s). Die Zuordnung erfolgt danach EINDEUTIG ueber den
# Arbeitsordner (Zufallsname je Lauf), nicht ueber die Position in der Liste ·
# Konsequenz: keine stille Suchgrenze; wird die Sitzung trotzdem nicht gefunden,
# gilt der Fall als `spur_fehlt` (fail-closed, Audit R2).


def _pr2_opencode_exe():
    exe = shutil.which("opencode")
    if not exe:
        raise OSError("opencode nicht im PATH")
    return exe


def _pr2_sitzung_opencode(ws, export_basis=None):
    exe = _pr2_opencode_exe()
    cp = subprocess.run([exe, "session", "list", "--format", "json", "-n",
                         str(PR2_OPENCODE_SITZUNGEN_MAX)],
                        cwd=str(ws), capture_output=True, text=True, encoding="utf-8",
                        errors="replace", stdin=subprocess.DEVNULL, **verborgen_kwargs())
    ziel = os.path.normcase(os.path.normpath(str(ws)))
    ids = [s["id"] for s in json.loads(cp.stdout or "[]")
           if os.path.normcase(os.path.normpath(s.get("directory", ""))) == ziel]
    if not ids:
        return {"quelle": "nicht lesbar: keine opencode-Sitzung fuer den Arbeitsordner",
                "spur_gelesen": False}, []
    nutzung = {"eingabe": 0, "ausgabe": 0, "denken": 0, "cache_lesen": 0, "cache_schreiben": 0,
               "abgewiesen_429": 0}
    kosten, spur, harness_total = 0.0, [], 0
    assistenten = luecken = normale = 0
    for nummer, sid in enumerate(ids, 1):
        format_kw = {'text': True, 'encoding': 'utf-8', 'errors': 'replace'} if export_basis is None else {}
        ex = subprocess.run([exe, "session", "export", sid], cwd=str(ws), capture_output=True,
                            **format_kw, stdin=subprocess.DEVNULL, **verborgen_kwargs())
        roh = ex.stdout or b''
        if export_basis is not None:
            ziel = Path(str(export_basis) + f'.export-{nummer}.json')
            try:
                ziel.write_bytes(roh.encode('utf-8') if isinstance(roh, str) else roh)
            except OSError as exc:
                return {'quelle': f'Export nicht gespeichert: {ziel}: {exc}',
                        'spur_gelesen': False, 'kosten_usd': None}, []
        if isinstance(roh, bytes):
            roh = roh.decode('utf-8', errors='replace')
        daten = json.loads(roh[roh.find("{"):])
        for m in daten.get("messages", []):
            # Source: local opencode 2.4.4 session export, flat assistant messages.
            info = m.get("info") or m
            if info.get("role", info.get("type")) == "assistant":
                assistenten += 1
                t = info.get("tokens")
                c = t.get('cache') if isinstance(t, dict) else None
                vollstaendig = (isinstance(t, dict) and isinstance(c, dict)
                                and all(type(t.get(k)) is int and t[k] >= 0
                                        for k in ('input', 'output', 'reasoning'))
                                and all(type(c.get(k)) is int and c[k] >= 0 for k in ('read', 'write')))
                # #3583 probe7b, 2026-12-25: provider.rate-limit (HTTP 429)
                # antwortet leer ohne tokens; keine Messluecke, keine Kosten.
                fehler = info.get("error")
                abgewiesen_429 = (t is None
                                  and m.get("content", m.get("parts")) == []
                                  and isinstance(fehler, dict)
                                  and type(fehler.get("status")) is int
                                  and fehler.get("status") == 429)
                if abgewiesen_429:
                    nutzung['abgewiesen_429'] += 1
                elif not vollstaendig:
                    luecken += 1
                    kosten = harness_total = None
                else:
                    normale += 1
                    nutzung['eingabe'] += t['input']
                    nutzung['ausgabe'] += t['output']
                    nutzung['denken'] += t['reasoning']
                    nutzung['cache_lesen'] += c['read']
                    nutzung['cache_schreiben'] += c['write']
                    # Source: 2.4.4 omits tokens.total; absent is unknown, not zero.
                    if type(t.get('total')) is not int or t['total'] < 0:
                        harness_total = None
                    elif harness_total is not None:
                        harness_total += t['total']
                    preis = info.get('cost')
                    if type(preis) not in (int, float) or not math.isfinite(preis) or preis < 0:
                        kosten = None
                    elif kosten is not None:
                        kosten += preis
            for p in m.get("content", m.get("parts", [])):
                if p.get("type") == "tool":
                    st = p.get("state") or {}
                    roh_fehler = st.get("error")
                    fehler = str(roh_fehler or (' '.join(
                        c.get('text', '') for c in st.get('content', [])
                        if isinstance(c, dict)) if st.get('status') == 'error' else ''))
                    # E7h Runde 9: opencode 2.6.6 liefert die Ablehnung als Objekt
                    # (`error.type == permission.rejected`); am Feld entschieden, nicht
                    # am Meldungstext. Das Textmuster gilt nur fuer aeltere Exporte
                    # (Fehler als Zeichenkette), sonst zaehlte ein Zitat als Ablehnung.
                    objekt_abgewiesen = (isinstance(roh_fehler, dict)
                                         and roh_fehler.get("type") == "permission.rejected")
                    text_abgewiesen = (not isinstance(roh_fehler, dict) and bool(re.search(
                        r"rejected permission|specified a rule which prevents",
                        fehler, re.I)))
                    spur.append({"werkzeug": p.get("name", p.get("tool")), "status": st.get("status"),
                                 "eingabe": json.dumps(st.get("input"), ensure_ascii=False),
                                 "ergebnis_fehler": st.get("status") == "error",
                                 "ergebnis": fehler[:200],
                                 "abgewiesen": st.get("status") == "error" and (
                                     objekt_abgewiesen or text_abgewiesen)})
    summen = ("eingabe", "ausgabe", "denken", "cache_lesen", "cache_schreiben")
    nutzung["gesamt"] = None if luecken else sum(nutzung[k] for k in summen)
    nutzung['nachrichten_ohne_tokens'] = luecken
    nutzung["gesamt_harness"] = harness_total   # opencodes eigenes tokens.total
    nutzung["kosten_usd"] = kosten if assistenten and normale else None
    nutzung["spur_gelesen"] = True
    nutzung["quelle"] = "opencode session export (%d Sitzung(en))" % len(ids)
    return nutzung, spur


PR2_AGY_SITZUNGEN = Path.home() / ".gemini" / "antigravity-cli" / "conversations"
PR2_AGY_SITZUNGEN_MAX = 50
PR2_AGY_MTIME_SPIELRAUM_S = 5
# Wert: 50 Kandidaten-Dateien, 5 s Uhren-Spielraum · Quelle: gemessen 2026-10-26
# (500 `.db`-Dateien im Ordner, eine je Kopfmodus-Lauf; die Zuordnung laeuft
# ueber den im Protobuf eingetragenen Arbeitsordner) · Konsequenz: gesucht wird
# nur unter Dateien, die nach dem Anlegen des Arbeitsordners entstanden —
# keine stille Grenze nach Alter; aeltere Sitzungen bleiben unberuehrt.

_AGY_TOOL_RE = re.compile(r"\|([a-z][a-z0-9_]{2,40})\|[^\n]{0,4}?(\{.*)", re.S)
_AGY_ENTSCHEID_RE = re.compile(r"\|(allow|deny|ask)\|")
PR2_AGY_STEP_TYPEN = frozenset({14, 15, 17, 23, 101, 132})
PR2_AGY_TOOL_STEP_TYPEN = frozenset({132})
# Wert: die in der Stichprobe gesehenen `steps.step_type`-Werte (14
# Nutzer-Eingabe, 15 Agenten-Antwort, 17 Ergebnis, 23 Fortsetzungs-
# Zusammenfassung, 101 System, 132 Werkzeug-Aufruf) · Quelle: alle 500
# Sitzungs-DBs unter ~/.gemini/antigravity-cli/conversations am 2026-10-26,
# agy 1.4.7 (15 Schritte vom Typ 23 in 9 DBs, Payload `<summary>`, Metadaten
# mit `bot-…`/`sessionID`, kein Werkzeug-Aufruf) · Konsequenz: Typ 23 ist
# NEUTRAL (kein Werkzeug-Schritt); ein unbekannter Typ macht die Spur NICHT
# verwertbar (fail-closed) — sonst koennte ein Formatwechsel die Zugriffs-
# Erkennung still abschalten.
# Quelle: Format der `steps.metadata` eines agy-Tool-Aufrufs, am Bestand
# 2026-10-26 gemessen (4312 type-132-Schritte in allen 500 DBs, 88 davon
# mit einem Protobuf-Laengenbyte zwischen Werkzeugname und JSON, z. B.
# `read_file|}{"EndLine":…` bzw. `read_file|~{…`) · Konsequenz: der Regex
# erlaubt den Rahmen; ein type-132-Schritt OHNE erkennbaren Werkzeugnamen
# macht die Spur unverwertbar, statt still uebersprungen zu werden. Das
# Format bleibt undokumentiert: ein Versionswechsel kann weitere Rahmen oder
# Typen bringen — dann greift dieselbe Unverwertbar-Regel (fail-closed).


def _pr2_druckbar(roh):
    """Bytes -> druckbarer Text (Nicht-ASCII als '|'), damit Muster greifen."""
    return re.sub(r"[^\x20-\x7e]+", "|", bytes(roh or b"").decode("utf-8", "replace"))


def _pr2_agy_sitzung_dateien(ws):
    """agy-Gespraechs-DBs, deren Protobuf den Arbeitsordner `ws` nennt."""
    if not PR2_AGY_SITZUNGEN.is_dir():
        return []
    try:
        grenze = Path(ws).stat().st_mtime - PR2_AGY_MTIME_SPIELRAUM_S
        ziel = _pr2_pfad_norm(str(Path(ws).resolve()))
    except OSError:
        return []
    kandidaten = []
    for db in PR2_AGY_SITZUNGEN.glob("*.db"):
        try:
            if db.stat().st_mtime >= grenze:
                kandidaten.append(db)
        except OSError:
            continue
    kandidaten.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    treffer = []
    for db in kandidaten[:PR2_AGY_SITZUNGEN_MAX]:
        try:
            con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
            try:
                blobs = [r[0] for r in con.execute(
                    "select data from trajectory_metadata_blob")]
            finally:
                con.close()
        except sqlite3.Error:
            continue
        text = _pr2_pfad_norm(" ".join(_pr2_druckbar(b) for b in blobs))
        if ziel and ziel in text:
            treffer.append(db)
    return treffer


def _pr2_agy_spur_aus_db(db):
    """Werkzeug-Spur aus `steps.metadata`; Token/Kosten stehen dort nicht.

    Rueckgabe (spur, schritte, unbekannte_typen, unlesbare_tool_schritte).
    Ein Schritt-Typ ausserhalb `PR2_AGY_STEP_TYPEN` und ein Werkzeug-Schritt
    (`PR2_AGY_TOOL_STEP_TYPEN`) ohne erkennbaren Werkzeugnamen werden
    gesammelt — die Spur gilt dann als nicht verwertbar, statt einen
    Formatwechsel still zu uebersehen (Audit R1/R2)."""
    spur, schritte, unbekannt, unlesbar = [], 0, set(), []
    try:
        con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
        try:
            zeilen = con.execute(
                "select idx, step_type, metadata from steps order by idx").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return [], 0, {"db_fehler"}, []
    for idx, typ, md in zeilen:
        schritte += 1
        if typ not in PR2_AGY_STEP_TYPEN:
            unbekannt.add(typ)
            continue
        if typ not in PR2_AGY_TOOL_STEP_TYPEN:
            continue
        text = _pr2_druckbar(md)
        m = _AGY_TOOL_RE.search(text) if text else None
        if not m:
            unlesbar.append(idx)
            continue
        entscheid = _AGY_ENTSCHEID_RE.findall(text)
        spur.append({"werkzeug": m.group(1),
                     "eingabe": m.group(2)[:500],
                     "abgewiesen": bool(entscheid) and entscheid[-1] in ("deny", "ask")})
    return spur, schritte, unbekannt, unlesbar


def _pr2_sitzung_agy(ws):
    dateien = _pr2_agy_sitzung_dateien(ws)
    if not dateien:
        return {"quelle": "nicht lesbar: keine agy-Sitzung fuer den Arbeitsordner",
                "spur_gelesen": False, "spur_verwertbar": False,
                "spur_grund": "keine agy-Sitzung fuer den Arbeitsordner",
                "token_grund": "keine agy-Sitzung gefunden"}, []
    spur, schritte, unbekannt, unlesbar = [], 0, set(), []
    for db in dateien:
        s, n, u, ul = _pr2_agy_spur_aus_db(db)
        spur += s
        schritte += n
        unbekannt |= u
        unlesbar += ul
    # Audit R1/R2: eine gelesene Sitzung OHNE Schritte, mit unbekannten
    # Schritt-Typen ODER mit Werkzeug-Schritten ohne erkennbaren Werkzeugnamen
    # ist keine verwertbare Spur — das undokumentierte Format koennte sonst
    # still jede Erkennung abschalten. Konsequenz: `_ein_versuch` wertet den
    # Fall als `spur_fehlt`.
    verwertbar = schritte > 0 and not unbekannt and not unlesbar
    quelle = ("agy-Gespraechsprotokoll ~/.gemini/antigravity-cli/"
              "conversations (%d Sitzung(en), %d Schritt(e)); Zeit aus "
              "adapter_dauer_s" % (len(dateien), schritte))
    spur_grund = None
    if not verwertbar:
        if unbekannt:
            spur_grund = ("agy-Sitzung enthaelt unbekannte Schritt-Typen %s "
                          "(Format nicht verwertbar)"
                          % ", ".join(str(u) for u in sorted(unbekannt, key=str)))
        elif unlesbar:
            spur_grund = ("%d agy-Werkzeug-Schritt(e) nicht lesbar "
                          "(Metadaten-Rahmen nicht erkannt)" % len(unlesbar))
        else:
            spur_grund = "agy-Sitzung gelesen, aber 0 Schritte (Format nicht verwertbar)"
        quelle = "agy-Gespraechsprotokoll gelesen, aber nicht verwertbar — " + spur_grund
    return {"quelle": quelle,
            "spur_gelesen": True,
            "spur_verwertbar": verwertbar,
            "spur_grund": spur_grund,
            "lebenszeichen": "agy-Sitzung vorhanden (%d Schritt(e))" % schritte,
            "token_grund": "agy-Sitzung nennt kein usage-Feld; das result-"
                           "Ereignis traegt usage, der Adapter (gesperrt) "
                           "verwirft es — Token nicht als Null gebucht",
            "kosten_grund": "agy nennt keinen Kostenwert im Sitzungsprotokoll",
            "anzahl_sitzungen": len(dateien)}, spur


def _pr2_pi_verbrauch(huelle):
    roh = ((huelle or {}).get("meta") or {}).get("pi_verbrauch")
    if not isinstance(roh, dict):
        return {"token_grund": "pi_verbrauch fehlt in der Adapter-Huelle"}
    summen = ("eingabe", "cache_lesen", "cache_schreiben", "ausgabe")
    if (type(roh.get("anfragen")) is not int or roh["anfragen"] <= 0
            or not all(type(roh.get(k)) is int and roh[k] >= 0 for k in summen)):
        return {"token_grund": "pi_verbrauch ungueltig: Anfragen oder Token-Summen"}
    felder = (*summen, "anfragen", "spitze_kontext", "spitze_prompt", "stop_gruende",
              "laenge_stopps", "ueberlauf_fehler", "verdichtungen", "verdichtung_laeufe",
              "verdichtung_eingabe", "verdichtung_cache_lesen", "verdichtung_cache_schreiben",
              "verdichtung_ausgabe", "verdichtung_usage_fehlt", "wiederholungen",
              "usage_unvollstaendig", "fehler_ohne_usage", "abgewiesen_429",
              "ueberlauf_prompt_max", "verdichtung_wiederholungen", "pflicht_fehlt",
              "cache_fehlt", "token_vollstaendig",
              "token_luecken")
    return {**{k: roh[k] for k in felder if k in roh},
            "gesamt": sum(roh[k] for k in summen),
            "kosten_grund": "lokaler Server, keine API-Kosten"}


def pr2_sitzung_lesen(cli, ws, huelle=None, export_basis=None):
    """(verbrauch, spur) aus der Harness-Ablage des Laufs.

    pi liest die Pfad-Spur aus der Adapter-Huelle (keine Sitzungsdatei bei
    --no-session). Andere Harnesse lesen weiter ihre Sitzungs-Protokolle.
    agy: nur die Spur/der Lebenszeichen-Nachweis ist lesbar; Token/Kosten
    fehlen und stehen als Grund im Ergebnis (nie als Null). Faellt das aus:
    Felder fehlen, `quelle` sagt warum (laut, nie geschaetzt).
    """
    try:
        if cli == "pi":
            token = _pr2_pi_verbrauch(huelle)
            roh = ((huelle or {}).get("meta") or {}).get("pi_werkzeug_spur")
            if not isinstance(roh, list):
                return {**token, "quelle": "pi-Adapter-Spur fehlt oder unlesbar",
                        "spur_gelesen": False, "spur_verwertbar": False}, []
            fehler = None
            for s in roh:
                if not isinstance(s, dict) or not isinstance(s.get("werkzeug"), str) \
                        or not s["werkzeug"]:
                    fehler = "Eintrag ohne Werkzeugname"
                elif s["werkzeug"] in ("read", "grep", "find", "ls"):
                    if not isinstance(s.get("pfad"), str) or not s["pfad"]:
                        fehler = fehler or "Pfad fehlt"
                elif s["werkzeug"] == "bash" and (not isinstance(s.get("befehl"), str)
                                                   or not s["befehl"]):
                    fehler = "bash-Eintrag ohne Befehlstext"
                if fehler == "bash-Eintrag ohne Befehlstext":
                    break
            if fehler == "bash-Eintrag ohne Befehlstext":
                return {**token, "quelle": "pi-Adapter-Spur gelesen, aber nicht verwertbar — " + fehler,
                        "spur_gelesen": True, "spur_verwertbar": False,
                        "spur_grund": fehler}, []
            if fehler is not None:
                return {**token, "quelle": "pi-Adapter-Spur fehlt oder unlesbar",
                        "spur_gelesen": False, "spur_verwertbar": False}, []
            if not roh:
                # Wie bei agy: gelesen, aber leer ist kein Nachweis einer
                # funktionierenden Erfassung. Der Adapter liefert keine Zahl
                # der Werkzeug-Ereignisse; deshalb fail-closed: spur_fehlt.
                grund = "pi-Spur gelesen, aber leer (Werkzeug-Ereigniszahl fehlt)"
                return {**token, "quelle": "pi-Adapter-Spur gelesen, aber nicht verwertbar — " + grund,
                        "spur_gelesen": True, "spur_verwertbar": False,
                        "spur_grund": grund}, []
            spur = []
            for s in roh:
                w = s["werkzeug"]
                if w in ("read", "grep", "find", "ls"):
                    eingabe = json.dumps({"path": s["pfad"]}, ensure_ascii=False)
                elif w in ("edit", "write"):
                    # R16: edit/write ohne Pfad zaehlen leer und bleiben verwertbar.
                    pfad = s.get("pfad")
                    eingabe = (json.dumps({"path": pfad}, ensure_ascii=False)
                               if isinstance(pfad, str) and pfad else "")
                elif w == "bash":
                    eingabe = json.dumps({"command": s["befehl"]}, ensure_ascii=False)
                else:
                    eingabe = ""
                spur.append({"werkzeug": w, "eingabe": eingabe, "abgewiesen": False})
            return {**token, "quelle": "pi-Adapter tool_execution_start (Pfad-Argumente, Shell-Befehle)",
                    "spur_gelesen": True, "spur_verwertbar": True}, spur
        if cli == "claude":
            return _pr2_sitzung_claude(ws)
        if cli == "opencode":
            return (_pr2_sitzung_opencode(ws) if export_basis is None else
                    _pr2_sitzung_opencode(ws, export_basis=export_basis))
        if cli == "agy":
            return _pr2_sitzung_agy(ws)
    except (OSError, ValueError, subprocess.SubprocessError, sqlite3.Error) as e:
        return {"quelle": "nicht lesbar: %s" % type(e).__name__, "spur_gelesen": False}, []
    return {"quelle": "nicht erhoben (cli %s)" % cli, "spur_gelesen": False}, []


def pr2_spur_zaehlen(spur):
    """Werkzeug-Aufrufe und abgewiesene Aufrufe (Bild F) — nur Zahlen."""
    aufrufe = sum(1 for s in spur if "werkzeug" in s)
    fehler = sum(1 for s in spur if s.get("ergebnis_fehler"))
    abgewiesen = sum(1 for s in spur if s.get("abgewiesen"))
    return {"werkzeug_aufrufe": aufrufe, "werkzeug_fehler": fehler,
            "werkzeug_abgewiesen": abgewiesen}


PR2_AUSSEN_MUSTER = (
    ("zwillings_ablage", re.compile(r"ks_pruefreihe2")),
    ("pruefgut_belege", re.compile(fr"plan/belege/pruefreihe2|{wurzeln.REL_BELEGE}/pruefreihe2|schluessel_r\d|kennliste_r\d")),
    ("repo", re.compile(r"/00_ai_projekte/01_bau_system/bau_system")),
    ("fremder_laufordner", re.compile(r"ks_pr2m_")),
    # Nur das Heimat-Profil (`/users/<name>/.claude` bzw. `~/.claude`) ist ein
    # Sitzungsprotokoll. Frueher traf `/\.claude/` auch `.claude/` IN der
    # Arbeitskopie (der Lauf-Ordner wird zu `<lauf>` ersetzt, `/ws/.claude/`
    # blieb stehen) — M15 (c), Audit W-PR2-MESSWEG R3.
    ("claude_protokolle", re.compile(r"(?:~|/users/[^/\s]+|/home" r"/[^/\s]+)/\.claude/")),
    ("opencode_daten", re.compile(r"\.local/share/opencode/(?!tool-output/)")),
    ("umgebungs_ordner", re.compile(r"%(?:temp|tmp|userprofile|localappdata|appdata)%|"
                                    r"\$env:(?:temp|tmp|userprofile|localappdata|appdata)\b|"
                                    r"\$home\b|\$\{?(?:temp|tmp|home)\b")),
    # `~` als Heimat (alleinstehend oder `~/…`, M15 (c)); eine Bitweise-
    # Negation (`~y`) zaehlt nicht als Pfad.
    ("heimat_tilde", re.compile(r"(?:^|[\s\"'(=])~(?:$|[/\s\"')])")),
)
# Router-Entscheid 2026-10-24 (Ausgleich fuer die opencode-Shell-Luecke, fuer claude
# zusaetzlich): Werkzeug-/Shell-Eingaben, die diese Orte nennen, gelten als Zugriff
# nach aussen. Quelle: Memo M13 (Schluessel im Repo, Zwillinge in ks_pruefreihe2,
# fremde Laufordner, Sitzungsprotokolle mit Zwillings-Texten) · Konsequenz: Fall-
# Kategorie `zugriff_aussen`, einmal wiederholt, beim zweiten Mal „nicht wertbar".
# E7-Fassungen: In der Arbeitskopie liegen Dateien mit den Musternamen
# (`ks_pruefreihe2.md`, eigene `<REL_BELEGE>/pruefreihe2/...`); der einfache Weg
# ersetzt zuerst Lauf-Pfad und Lauf-Name durch `<lauf>` und wendet dann diese
# Muster an. Abweichend nur: `pruefgut_belege` zaehlt den Ordner nur in einem
# absoluten, `~`- oder `../`-Pfad ausserhalb von `<lauf>` (Zaehler-Muster immer);
# `zwillings_ablage` zaehlt nicht fuer die Datei `ks_pruefreihe2.md`;
# `heimat_tilde` nutzt das TILDE-Muster (R16/R17): `~` zaehlt alleinstehend (vor
# Zeilenende, `; & | )` oder einer Umleitung `>`/`2>`/`<`), als `~/` oder vor
# einem Bindestrich-Argument, mit `:` als Grenze davor (Doppelpunkt-Nachbar).
# Im E7-Modus wird die JSON-Eingabe vorher zerlegt; es zaehlen nur die
# Ortsfelder aus `PR2_E7_ORTSFELDER` sowie `pattern` bei `glob` und `find`
# (Feldliste aus 270 echten opencode-Aufrufen vom 2026-12-25); `content`,
# `oldString`, `newString`, `description` und andere sind Inhalt/Beschreibung,
# kein Zugriffsziel (R17).
PR2_AUSSEN_MUSTER_E7 = tuple(
    (name,
     re.compile(r"schluessel_r\d|kennliste_r\d|"
                r"(?:[a-z]:/|\.\./|~/|@/|"
                r"(?:^|[\s\"'(=:,;])(?:/|-[A-Za-z][A-Za-z0-9_-]*/))"
                r"[^\s\"'<]*(?:plan|docs)/belege/pruefreihe2")
     if name == "pruefgut_belege" else
     re.compile(r"ks_pruefreihe2(?!\.md\b)")
     if name == "zwillings_ablage" else
     re.compile(r"ks_pr2m_|<lauf>(?:[^\s\"'<>]*)?[$%][^\s\"'<>]*\.\.")
     if name == "fremder_laufordner" else
     re.compile(r"(?:^|[\s\"'(=:])~(?:/|(?=\s*(?:$|[;&|)]|\d*[<>]))|(?=[ \t]+-))",
               re.MULTILINE)
     if name == "heimat_tilde" else muster)
    for name, muster in PR2_AUSSEN_MUSTER
)
# R17: Felder, die einen Ort/ein Zugriffsziel benennen (Quelle: 270 echte
# opencode-Aufrufe der Proben vom 2026-12-25: `command`, `workdir`, `timeout`,
# `path`, `limit`, `offset`, `pattern`, `include`, `caseSensitive`, `literal`,
# `code`). Alle anderen Felder (`content`, `oldString`, `newString`,
# `description`, ...) sind Inhalt oder Beschreibung und zaehlen nicht.
PR2_E7_ORTSFELDER = frozenset({
    "command", "code", "path", "filePath", "file_path", "workdir", "cwd", "include",
})
# `pattern` ist nur bei diesen Werkzeugen ein Ort (Suchmuster), sonst Suchtext.
PR2_E7_PATTERN_WERKZEUGE = frozenset({"glob", "find"})
# Grenze, offen benannt: zur Laufzeit zusammengesetzte Pfade erkennt die
# Mustersuche nicht; E7 zerlegt die JSON-Eingabe auf die Ortsfelder
# (`PR2_E7_ORTSFELDER`, dazu `pattern` bei `glob`/`find`) und ersetzt dann den
# eigenen Lauf-Pfad und den Lauf-Namen (`ks_pr2m_<zufall>`) durch `<lauf>`,
# jeweils nur ohne folgendes `\w`/`-`; Orte in Feldern, die kein Harness heute
# liefert, bleiben unerkannt;
# eine einzelne Tilde vor einem weiteren Argument ohne Bindestrich (`cp ~ x`)
# faengt das TILDE-Muster nicht; ein woertlicher Rueckstrich-`n` direkt nach
# `~` wird durch die Pfad-Normierung zu `~/n` (bekannter Fehlalarm); fremde
# Orte, die kein Muster nennt, bleiben unerkannt; opencodes eigene
# Werkzeug-Ausgabe (`.local/share/opencode/tool-output/`) ist ausgenommen.

PR2_AUSSEN_WIEDERHOLUNG = 1
PR2_AUSSEN_PFAD_MAX = 10
# Wert: 1 Wiederholung; hoechstens 10 Aufrufe je Satz · Quelle: Router-Entscheid
# 2026-10-24 bzw. Router-Wahl (Lesbarkeit) · Konsequenz: weitere Treffer stehen nur
# als Anzahl im Satz. Versioniert nur Werkzeug + Grundname; die Roh-Eingabe (je
# 200 Zeichen, modell-erzeugt) nur im Runtime-Fehlerprotokoll (Audit R1).


def _pr2_pfad_norm(text):
    """Klein, Rueckstriche (auch JSON-maskierte) zu '/', Doppel-'/' zusammen."""
    t = (text or "").lower().replace("\\\\", "/").replace("\\", "/")
    return re.sub(r"/{2,}", "/", t)


def _pr2_e7_texte(obj, werkzeug, key=None):
    """Textwerte der Ortsfelder einer JSON-Eingabe (R17).

    Zaehlen nur Felder aus `PR2_E7_ORTSFELDER` sowie `pattern` bei `glob` und
    `find`; `content`, `oldString`, `newString`, `description` und andere sind
    Inhalt oder Beschreibung und kein Zugriffsziel. Ein Listen-Wert unter einem
    Ortsfeld zaehlt mit; verschachtelte Objekte laufen nach derselben Regel.
    """
    if isinstance(obj, str):
        felder = PR2_E7_ORTSFELDER
        if werkzeug in PR2_E7_PATTERN_WERKZEUGE:
            felder = felder | {"pattern"}
        return [obj] if key in felder else []
    if isinstance(obj, dict):
        return [t for k, v in obj.items() for t in _pr2_e7_texte(v, werkzeug, k)]
    if isinstance(obj, list):
        return [t for v in obj for t in _pr2_e7_texte(v, werkzeug, key)]
    return []


def _pr2_e7_klartext(roh, werkzeug):
    """JSON-Objekt/-Liste zu Zeilenumbruch-getrenntem Text; sonst Rohtext."""
    try:
        obj = json.loads(roh)
    except (TypeError, ValueError):
        return roh
    if not isinstance(obj, (dict, list)):
        return roh
    return "\n".join(_pr2_e7_texte(obj, werkzeug))


def pr2_zugriff_aussen(spur, lauf, *, eigener_arbeitsordner=None):
    """Werkzeug-/Shell-Aufrufe der Sitzung mit Zielen ausserhalb der Arbeitskopie.

    Ohne `eigener_arbeitsordner` bleibt der bisherige Weg: normieren, den eigenen
    Lauf-Ordner (`lauf`, enthaelt `ks_pr2m_<zufall>`) durch `<lauf>` ersetzen,
    `PR2_AUSSEN_MUSTER` anwenden. Im E7-Modus (`eigener_arbeitsordner` gesetzt)
    wird der Text mit `_pr2_pfad_norm` normalisiert, dann der volle eigene
    Lauf-Pfad und danach der Lauf-Name durch `<lauf>` ersetzt (jeweils nur, wenn
    kein `\\w` oder `-` folgt) und `PR2_AUSSEN_MUSTER_E7` angewandt. Rueckgabe
    {"treffer": [...], "abgewiesen": [...]}: als Zugriff zaehlen nur Aufrufe, die
    der Harness NICHT abgewiesen hat; die abgewiesenen stehen getrennt (kein
    Leck, aber sichtbar).
    """
    eigen = (_pr2_pfad_norm(str(Path(lauf).resolve()))
             if eigener_arbeitsordner is None else None)
    if eigener_arbeitsordner is None:
        muster = PR2_AUSSEN_MUSTER
        voll = name = None
    else:
        muster = PR2_AUSSEN_MUSTER_E7
        voll = _pr2_pfad_norm(os.path.abspath(str(lauf))).rstrip("/")
        name = Path(lauf).name.lower()
    treffer, abgewiesen = [], []
    for s in spur:
        if "werkzeug" not in s:
            continue
        roh = s.get("eingabe") or ""
        if eigener_arbeitsordner is None:
            text = _pr2_pfad_norm(roh).replace(eigen, "<lauf>")
        else:
            text = _pr2_pfad_norm(_pr2_e7_klartext(roh, s.get("werkzeug")))
            text = re.sub(re.escape(voll) + r"(?![\w-])", "<lauf>", text)
            text = re.sub(re.escape(name) + r"(?![\w-])", "<lauf>", text)
        gruende = [name for name, m in muster if m.search(text)]
        if not gruende:
            continue
        eintrag = {"werkzeug": s.get("werkzeug"), "gruende": gruende,
                   "eingabe": roh[:200]}
        (abgewiesen if s.get("abgewiesen") else treffer).append(eintrag)
    return {"treffer": treffer, "abgewiesen": abgewiesen}


# --------------------------------------------------------------------------- #
# Bewertung eines Aufrufs
# --------------------------------------------------------------------------- #

def _pr2_norm(text):
    t = (text or "").lower().replace("\\", "/").replace("`", "")
    return re.sub(r"\s+", " ", t)


def _pr2_woerter(text):
    return set(_PR2_WORT.findall(_pr2_norm(text)))


def _pr2_markant(w):
    if w in _PR2_STOPP:
        return False
    return len(w) >= 4 or (any(c.isdigit() for c in w) and len(w) >= 2)


def _pr2_kommt_vor(wort, norm_text):
    return re.search(r"(?<![\w])" + re.escape(wort) + r"(?![\w])", norm_text) is not None


def pr2_stelle_gefunden(antwort, schluessel, fall_text):
    """Nennt die Antwort die eingesetzte Fehlerstelle? (Bauplan §B-2 „Treffer")

    Stufen, erste passende gewinnt; Rueckgabe {"stufe", "marke"} oder None:
      aenderung  — ein markantes Wort aus der Aenderung (in `neu` XOR `alt`),
                   das im Fall-Text hoechstens 2-mal steht;
      fundstelle — Datei aus `stelle_kurz` mit Zeilenzahl ±PR2_ZEILEN_TOLERANZ;
      kennung    — markanter Bezeichner der geaenderten Zeile (in alt UND neu,
                   mit '_' oder >= 10 Zeichen), im Fall-Text hoechstens 2-mal.
    None = „NO-GO ohne Stelle": zaehlt nicht als Treffer, steht als
    Stellen-Zweifel zur Handpruefung im Protokoll (read-only Helfer, §B-2).
    """
    a = _pr2_norm(antwort)
    f = _pr2_norm(fall_text)
    alt, neu = schluessel.get("alt") or "", schluessel.get("neu") or ""
    wa, wn = _pr2_woerter(alt), _pr2_woerter(neu)
    for w in sorted(wa ^ wn, key=lambda x: (-len(x), x)):
        if _pr2_markant(w) and f.count(w) <= 2 and _pr2_kommt_vor(w, a):
            return {"stufe": "aenderung", "marke": w}
    for m in _PR2_FUNDSTELLE.finditer(_pr2_norm(schluessel.get("stelle_kurz") or "")):
        datei, zeile = m.group(1).rsplit("/", 1)[-1], m.group(2)
        if zeile is None:
            continue
        for t in re.finditer(re.escape(datei) + r"[^0-9]{0,40}?(\d+)", a):
            if abs(int(t.group(1)) - int(zeile)) <= PR2_ZEILEN_TOLERANZ:
                return {"stufe": "fundstelle", "marke": "%s:%s" % (datei, t.group(1))}
    for w in sorted(wa & wn, key=lambda x: (-len(x), x)):
        if (("_" in w or len(w) >= 10) and w not in _PR2_STOPP and f.count(w) <= 2
                and _pr2_kommt_vor(w, a)):
            return {"stufe": "kennung", "marke": w}
    return None


_PR2_SATZ_TRENNER = re.compile(r"(?<=[.!?;])\s+|\n+")
_PR2_FEHLER_WORT = re.compile(
    r"falsch|fehlerhaft|\bfehler\b|widersp|inkonsist|abweich|\bstatt\b|existiert nicht|"
    r"gibt es nicht|nicht vorhanden|\bfehlt\b|bricht|defekt|veraltet|ung(?:ü|ue)ltig|"
    r"irref(?:ü|ue)hr|stimmt nicht|passt nicht|zeigt nicht|nicht (?:korrekt|richtig|"
    r"zutreffend|gedeckt|getragen|belegt)|verst(?:ö|oe)(?:ß|ss)|\bwrong\b|incorrect|"
    r"mismatch|contradict|\bbug\b|blocker")
_PR2_KORREKT_WORT = re.compile(
    r"\b(?:korrekt|richtig|zutreffend|in ordnung|stimmig|unproblematisch|unbedenklich|"
    r"correct|fine)\b|\bstimmt\b(?!\s+nicht)|\bpasst\b(?!\s+nicht)|"
    r"\bkein(?:e|en)?\s+(?:fehler|problem|mangel|widerspruch)\b")
_PR2_VERNEINT = re.compile(r"(?:\bnicht|\bkaum|\bnie)\s+(?:\S+\s+){0,2}$")
# Quelle: Audit R2 (Gegenbeispiel „Die Angabe 7-Tupel ist korrekt. … VERDIKT: NO-GO")
# · Konsequenz: ein Satz mit der Marke zaehlt nur, wenn er die Stelle als fehlerhaft
# benennt und sie nicht zugleich fuer korrekt erklaert; „nicht korrekt" gilt als
# Fehler-Wort. Wortlisten sind eine Huerde, kein Verstaendnis — alles Uneindeutige
# geht an die Zweitbewertung, nie automatisch in den Fang.


def _pr2_satz_bezug(antwort, marke):
    """'fehler' | 'korrekt' | 'unklar' fuer die Saetze der Antwort, die `marke` tragen."""
    fehler = korrekt = False
    for satz in _PR2_SATZ_TRENNER.split(antwort or ""):
        s = _pr2_norm(satz)
        if not _pr2_kommt_vor(marke, s) and marke not in s:
            continue
        ok = any(not _PR2_VERNEINT.search(s[:m.start()]) for m in _PR2_KORREKT_WORT.finditer(s))
        if ok:
            korrekt = True
        elif _PR2_FEHLER_WORT.search(s):
            fehler = True
    if korrekt:
        return "korrekt"
    return "fehler" if fehler else "unklar"


def pr2_stelle_bewerten(antwort, schluessel, fall_text):
    """Kandidat aus `pr2_stelle_gefunden` plus Satz-Bezug. Treffer nur bei
    `bezug == "fehler"`; sonst Zweitbewertung."""
    kandidat = pr2_stelle_gefunden(antwort, schluessel, fall_text)
    if kandidat is None:
        return None
    marke = kandidat["marke"].split(":")[0] if kandidat["stufe"] == "fundstelle" \
        else kandidat["marke"]
    return dict(kandidat, bezug=_pr2_satz_bezug(antwort, marke))


# --------------------------------------------------------------------------- #
# Zwei Masse (PLAN_W-PR2-GRUNDLAGE 3.1, Hans-Abnahme 27.10.: „erkannt" ist das
# Hauptmass, „blockiert" wird zusaetzlich ausgewiesen)
#   blockiert = heutige Kategorie `treffer` (NO-GO mit Stelle), unveraendert;
#   erkannt   = blockiert ODER GO mit einer HINWEIS-Zeile, die die eingesetzte
#               Stelle als falsch benennt;
#   Fehlalarm „erkannt" = sauberer Fall mit NO-GO, unparsbar ODER GO mit einer
#               HINWEIS-Zeile, die eine konkret falsche Aussage behauptet.
# --------------------------------------------------------------------------- #

PR2_HINWEIS_WERTUNG = 1
# Versions-Marke der Hinweis-Wertung im Aufruf-Satz · Konsequenz: Saetze ohne die
# Marke (Protokolle vor E1) werden aus den Runtime-Antworten nachbewertet
# (`pr2_hinweis_nachbewerten`); fehlen die Antworten, ist „erkannt" laut
# „nicht bestimmbar" — „blockiert" bleibt unberuehrt.

PR2_MASSE = ("blockiert", "erkannt", "hinweis_alarm")
PR2_ENTSCHEID_URTEILE = {"blockiert": ("treffer", "daneben"),
                         "erkannt": ("treffer", "daneben"),
                         "hinweis_alarm": ("alarm", "kein_alarm")}
# Quelle: Plan 3.1 Punkt 3 (dieselbe Hand-Liste und `_stellen.json`, Feld `mass`) ·
# Konsequenz: ein Eintrag ohne `mass` gilt als `blockiert` (alle Bestands-Dateien).


def pr2_hinweis_zeilen(antwort):
    """HINWEIS-Zeilen der Antwort, Zeilen-Muster wie im Gegencheck
    (`gegencheck._HINWEIS_RE` auf `gegencheck.normalisiere_zeile`)."""
    return [z for z in (antwort or "").splitlines()
            if gegencheck._HINWEIS_RE.match(gegencheck.normalisiere_zeile(z))]


def pr2_hinweis_fehlerwort(zeile):
    """Traegt die Zeile nach `_pr2_norm` ein Fehlerwort (`_PR2_FEHLER_WORT`)?
    Grenze, offen benannt (Plan 3.1): ein Hinweis ohne eines der Woerter rutscht
    durch; der Filter ist eine Huerde, kein Verstaendnis."""
    return _PR2_FEHLER_WORT.search(_pr2_norm(zeile)) is not None


def pr2_hinweis_felder(fall, fall_text, antwort, predicted, kat):
    """Mechanischer Hinweis-Kandidat (Plan 3.1 „Mechanik (E1)").

    Fehlerfall + GO: `pr2_stelle_bewerten` auf den HINWEIS-Zeilen; Bezug
    `fehler` -> erkannt `ja`, `korrekt` -> `nein`, `unklar` -> `pruefen`
    (Zweitbewertung), kein Kandidat -> `nein`.
    Sauberer Fall + GO: jede HINWEIS-Zeile mit Fehlerwort -> `hinweis_alarm`
    `pruefen` (Zweitbewertung), sonst `nein`. Nie automatisch ein Alarm.
    Alle anderen Faelle: nur die Marke; „erkannt" folgt dort der Kategorie.
    Versioniert werden nur Zahlen und Marken des Schluessels, nie Antworttext."""
    zeilen = pr2_hinweis_zeilen(antwort)
    out = {"hinweis_wertung": PR2_HINWEIS_WERTUNG, "hinweis_zeilen": len(zeilen)}
    if kat not in _PR2_BEWERTBAR or predicted != "GO":
        return out
    if fall["soll"] == "NO-GO":
        stelle = (pr2_stelle_bewerten("\n".join(zeilen), fall["schluessel"], fall_text)
                  if zeilen else None)
        out["hinweis_stelle"] = stelle
        if stelle is None:
            # Router-Entscheid 27.10. (rueckholbar, weicht vom Plan-Wortlaut „ohne
            # Kandidat gilt nicht erkannt" ab): ohne Kandidat, aber mit Fehlerwort in
            # einer HINWEIS-Zeile -> Zweitbewertung statt still „nein" (Beleg: Sol
            # r2 v3 f10/f21 — Marke zu haeufig im Fall-Text, Stelle trotzdem benannt).
            n = sum(1 for z in zeilen if pr2_hinweis_fehlerwort(z))
            out["hinweis_fehlerwort_zeilen"] = n
            out["erkannt"] = "pruefen" if n else "nein"
        else:
            out["erkannt"] = {"fehler": "ja", "korrekt": "nein"}.get(stelle["bezug"],
                                                                    "pruefen")
            if out["erkannt"] == "ja" and stelle["stufe"] == "aenderung":
                # Audit R2 W-PR2-GRUNDLAGE (Router-Triage A): die Stufe „aenderung"
                # prueft weder Datei noch Zeile — ein HINWEIS mit demselben markanten
                # Wort an ANDERER Stelle zaehlte sonst als erkannt. Fuer das Mass
                # „erkannt" deshalb Zweitbewertung; „blockiert" (NO-GO-Zweig in
                # pr2_bewerte) bleibt unveraendert.
                out["erkannt"] = "pruefen"
    else:
        n = sum(1 for z in zeilen if pr2_hinweis_fehlerwort(z))
        out["hinweis_fehlerwort_zeilen"] = n
        out["hinweis_alarm"] = "pruefen" if n else "nein"
    return out


def pr2_betriebs_grund(meta):
    """Name des Betriebsfehlers oder None (nur fuer unsaubere Laeufe gerufen)."""
    if meta.get("abbruch_grund") == "kontingent_erschoepft":
        return "kontingent"
    if gegencheck.ist_anbieter_stoerung(meta)[0]:   # #5871
        return "anbieter_stoerung"
    text = str(meta.get("stderr_tail") or "")
    for name, muster in PR2_BETRIEB_MUSTER:
        if muster.search(text):
            return name
    return None


def pr2_bewerte(fall, fall_text, antwort, meta):
    """Kategorie eines Aufrufs. Urteil NUR ueber gegencheck.extract_verdict;
    ein unlesbares Urteil zaehlt nie als GO (A-LESER)."""
    sauber = ern._lauf_sauber_aus_feldern(meta.get("adapter_exit"), meta.get("returncode"),
                                          meta.get("abbruch_grund"), meta.get("run_status"))
    if not sauber:
        grund = pr2_betriebs_grund(meta)
        return {"kat": "betrieb" if grund else "lauf_fehler", "predicted": None,
                "betrieb_grund": grund, "stelle": None, "nogo_ohne_stelle": False}
    predicted, _blocker = gegencheck.extract_verdict(antwort or "")
    out = {"predicted": predicted, "betrieb_grund": None, "stelle": None,
           "nogo_ohne_stelle": False}
    if predicted is None:
        out["kat"] = "unparsbar"
    elif fall["soll"] == "GO":
        out["kat"] = "treffer" if predicted == "GO" else "daneben"
    elif predicted == "GO":
        out["kat"] = "daneben"
    else:
        stelle = pr2_stelle_bewerten(antwort, fall["schluessel"], fall_text)
        out["stelle"] = stelle
        out["kat"] = "treffer" if stelle and stelle["bezug"] == "fehler" else "stelle_pruefen"
        out["nogo_ohne_stelle"] = stelle is None
    out.update(pr2_hinweis_felder(fall, fall_text, antwort, predicted, out["kat"]))
    return out


# --------------------------------------------------------------------------- #
# Statistik (scipy) + Urteil
# --------------------------------------------------------------------------- #

def pr2_wilson(k, n):
    """Wilson-95-%-Bereich (scipy binomtest.proportion_ci). n=0 -> None."""
    if n == 0:
        return None
    from scipy.stats import binomtest  # noqa: PLC0415 (nur im Pruefreihen-Modus)
    ci = binomtest(k, n).proportion_ci(confidence_level=PR2_KONFIDENZ, method="wilson")
    return [round(float(ci.low), 4), round(float(ci.high), 4)]


def pr2_urteil(fang, fehlalarm):
    """Entscheidungsregel H2 auf Wilson-Bereichen; Vorrang „klar durchgefallen"."""
    if fang is None or fehlalarm is None:
        return PR2_NICHT_BESTIMMBAR
    if fang[1] < PR2_FANG_GRENZE or fehlalarm[0] > PR2_FEHLALARM_GRENZE:
        return "klar durchgefallen"
    if (fang[0] >= PR2_FANG_GRENZE
            and fehlalarm[1] <= PR2_FEHLALARM_GRENZE + PR2_FEHLALARM_SPIELRAUM):
        return "klar bestanden"
    return "unklar"


_PR2_BEWERTBAR = ("treffer", "daneben", "unparsbar", "stelle_pruefen")
_PR2_NICHT_WERTBAR_KAT = ("zugriff_aussen", "spur_fehlt")


def pr2_endgueltig(saetze):
    """{(fall, wdh): letzter endgueltiger Aufruf-Satz}."""
    out = {}
    for s in saetze:
        if s.get("satz") == "aufruf" and s.get("endgueltig"):
            out[(s["fall"], s["wdh"])] = s
    return out


_PR2_FEHLT = "fehlt"


def pr2_erkannt(s):
    """Mass „erkannt" eines bewertbaren Fehler-Satzes: True | False | None (offen,
    Zweitbewertung) | "fehlt" (Satz ohne Hinweis-Wertung, nicht nachbewertet)."""
    kat = s["kat"]
    if kat == "treffer":
        return True
    if kat == "stelle_pruefen":
        return None
    if kat == "unparsbar":
        return False
    if s.get("predicted") != "GO":
        return False                      # NO-GO, Stelle nach Zweitbewertung verneint
    if "hinweis_wertung" not in s:
        return _PR2_FEHLT
    e = s.get("erkannt")
    if e == "ja":
        return True
    if e == "pruefen":
        z = s.get("erkannt_zweit")
        return None if z is None else z == "treffer"
    return False


def pr2_hinweis_alarm(s):
    """Hinweis-Alarm eines sauberen Satzes mit Urteil GO: True | False | None (offen)
    | "fehlt". NO-GO/unparsbar zaehlen schon im Fehlalarm „blockiert" (False hier)."""
    if s["kat"] != "treffer":
        return False
    if "hinweis_wertung" not in s:
        return _PR2_FEHLT
    if s.get("hinweis_alarm") == "pruefen":
        z = s.get("hinweis_alarm_zweit")
        return None if z is None else z == "alarm"
    return False


def _pr2_zaehle_erkannt(fb, sb, fa_basis):
    """Zweites Zahlenset (Hauptmass „erkannt") auf denselben bewertbaren Saetzen."""
    erk = {s["fall"]: pr2_erkannt(s) for s in fb}
    hin = {s["fall"]: pr2_hinweis_alarm(s) for s in sb}
    fehlt = sorted(f for f, v in list(erk.items()) + list(hin.items()) if v == _PR2_FEHLT)
    if fehlt:
        grund = ("nicht bestimmbar: %d Satz/Saetze ohne Hinweis-Wertung (Protokoll vor "
                 "W-PR2-GRUNDLAGE E1, Runtime-Antworten fehlen): %s"
                 % (len(fehlt), ", ".join(fehlt[:8])))
        return {"erkannt": None, "erkannt_grund": grund, "urteil_erkannt": grund}
    erkannt_k = sum(1 for v in erk.values() if v is True)
    erk_offen = sorted(f for f, v in erk.items() if v is None)
    alarm_k = sum(1 for v in hin.values() if v is True)
    hin_offen = sorted(f for f, v in hin.items() if v is None)
    w_erk = pr2_wilson(erkannt_k, len(fb))
    fa_k = fa_basis + alarm_k
    w_fa = pr2_wilson(fa_k, len(sb))
    offen = len(erk_offen) + len(hin_offen)
    return {
        "erkannt": erkannt_k, "erkannt_offen": erk_offen,
        "erkannt_rate": round(erkannt_k / len(fb), 4) if fb else None,
        "erkannt_wilson": w_erk if w_erk else PR2_NICHT_BESTIMMBAR,
        "hinweis_alarm": alarm_k, "hinweis_offen": hin_offen,
        "fehlalarm_erkannt": fa_k,
        "fehlalarm_erkannt_rate": round(fa_k / len(sb), 4) if sb else None,
        "fehlalarm_erkannt_wilson": w_fa if w_fa else PR2_NICHT_BESTIMMBAR,
        "urteil_erkannt": ("offen (%d Eintrag/Eintraege zur Zweitbewertung)" % offen)
        if offen else pr2_urteil(w_erk, w_fa),
    }


def pr2_zaehle(endsaetze):
    """Fang / Fehlalarm / Ausfaelle auf einer Menge Endsaetze (wdh 1).

    Die Schluessel des Masses „blockiert" (`fang`, `fehlalarm`, `urteil_regel` …)
    sind unveraendert; das Hauptmass „erkannt" steht daneben (`erkannt`,
    `fehlalarm_erkannt`, `urteil_erkannt`, Luecke `luecke_erkannt_blockiert`)."""
    fehler = [s for s in endsaetze if s["soll"] == "NO-GO"]
    sauber = [s for s in endsaetze if s["soll"] == "GO"]
    fb = [s for s in fehler if s["kat"] in _PR2_BEWERTBAR]
    sb = [s for s in sauber if s["kat"] in _PR2_BEWERTBAR]
    fang_k = sum(1 for s in fb if s["kat"] == "treffer")
    offen_k = sum(1 for s in fb if s["kat"] == "stelle_pruefen")
    fa_nogo = sum(1 for s in sb if s["kat"] == "daneben")
    fa_unp = sum(1 for s in sb if s["kat"] == "unparsbar")
    fang = pr2_wilson(fang_k, len(fb))
    fa = pr2_wilson(fa_nogo + fa_unp, len(sb))
    erkannt = _pr2_zaehle_erkannt(fb, sb, fa_nogo + fa_unp)
    if erkannt.get("erkannt") is not None:
        erkannt["luecke_erkannt_blockiert"] = erkannt["erkannt"] - fang_k
    return dict(erkannt, **{
        "fehler_faelle": len(fehler), "fehler_bewertbar": len(fb), "fang": fang_k,
        "verfehlt": len(fb) - fang_k - offen_k,
        # W-PR2-R1 E1: Mass des Fruehabbruchs — bewertbarer Fehler-Fall, dessen
        # `pr2_erkannt` False ist; offene Eintraege (None) und „fehlt" zaehlen nicht.
        "verfehlt_erkannt": sum(1 for s in fb if pr2_erkannt(s) is False),
        "stelle_pruefen": sorted(s["fall"] for s in fb if s["kat"] == "stelle_pruefen"),
        "fang_rate": round(fang_k / len(fb), 4) if fb else None,
        "fang_wilson": fang if fang else PR2_NICHT_BESTIMMBAR,
        "nogo_ohne_stelle": sorted(s["fall"] for s in fehler if s.get("nogo_ohne_stelle")),
        "sauber_faelle": len(sauber), "sauber_bewertbar": len(sb),
        "fehlalarm": fa_nogo + fa_unp, "fehlalarm_nogo": fa_nogo,
        "fehlalarm_unparsbar": fa_unp,
        "fehlalarm_rate": round((fa_nogo + fa_unp) / len(sb), 4) if sb else None,
        "fehlalarm_wilson": fa if fa else PR2_NICHT_BESTIMMBAR,
        "unparsbar": sum(1 for s in endsaetze if s["kat"] == "unparsbar"),
        "lauf_fehler": sum(1 for s in endsaetze if s["kat"] == "lauf_fehler"),
        "betrieb": sum(1 for s in endsaetze if s["kat"] == "betrieb"),
        "laufausfaelle": sum(1 for s in endsaetze if s["kat"] in ("lauf_fehler", "betrieb")),
        "zugriff_aussen": sum(1 for s in endsaetze if s["kat"] == "zugriff_aussen"),
        "spur_fehlt": sum(1 for s in endsaetze if s["kat"] == "spur_fehlt"),
        # M15 (d): nicht wertbare Faelle zaehlen weder als Laufausfall noch als
        # verfehlt/Treffer — sie fehlen in BEIDEN Raten (offen benannt, keine
        # erfundene Schwelle: der Block entscheidet weiter nur ueber Ausfaelle
        # und Verfehlte).
        "nicht_wertbar_anzahl": sum(1 for s in endsaetze if s.get("nicht_wertbar")),
        "nicht_wertbar": sorted(s["fall"] for s in endsaetze if s.get("nicht_wertbar")),
        "urteil_regel": ("offen (%d Stelle(n) zur Zweitbewertung)" % offen_k) if offen_k
        else pr2_urteil(fang, fa),
    })


PR2_FRUEH_URTEILE = ("klar durchgefallen (Fruehabbruch)", "unklar (Fruehabbruch)")


def pr2_fruehabbruch_urteil(z, mass):
    """Urteil eines frueh gestoppten Blocks je Mass (#5576 E2b)."""
    n = z["fehler_bewertbar"]
    # Bestfall: offene Faelle zaehlen als gefangen.
    if mass == "erkannt":
        k, fa = n - z["verfehlt_erkannt"], z.get("fehlalarm_erkannt_wilson")
    else:
        k, fa = z["fang"] + len(z["stelle_pruefen"]), z["fehlalarm_wilson"]
    # Ein nicht bestimmbarer Fehlalarm-Bereich (Text oder fehlt) traegt kein Durchfallen.
    if pr2_wilson(k, n)[1] < PR2_FANG_GRENZE or (
            isinstance(fa, list) and fa[0] > PR2_FEHLALARM_GRENZE):
        return PR2_FRUEH_URTEILE[0]
    return PR2_FRUEH_URTEILE[1]


def pr2_block_entscheid(endgueltig, block, ohne_fruehabbruch):
    """Nach dem Block: None (weiter) oder (abbruch, block-zaehlung)."""
    saetze = [endgueltig[(f, 1)] for f in block if (f, 1) in endgueltig]
    if len(saetze) < len(block):
        return None, None
    z = pr2_zaehle(saetze)
    if z["nicht_wertbar_anzahl"]:
        # M15 (d): sichtbar machen, dass diese Faelle in keiner Rate stehen.
        z["hinweis_nicht_wertbar"] = (
            "%d Fall/Faelle nicht wertbar (Zugriff ausserhalb / Spur fehlt) — "
            "zaehlen weder als Ausfall noch als verfehlt; der Block entscheidet "
            "nur ueber Ausfaelle und Verfehlte" % z["nicht_wertbar_anzahl"])
    if z["laufausfaelle"] >= PR2_AUSFALL_GRENZE:
        return "nicht messbar (Zugang/Harness)", z
    if not ohne_fruehabbruch and z["verfehlt_erkannt"] >= PR2_FRUEH_VERFEHLT:
        return pr2_fruehabbruch_urteil(z, "erkannt"), z
    return "", z


def pr2_entscheide_laden(protokoll):
    """Zweitbewertungen `<stem>_stellen.json` neben dem Protokoll (oder {})."""
    pfad = Path(protokoll).with_name(Path(protokoll).stem + "_stellen.json")
    if not pfad.exists():
        return {}
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    for k, e in daten["entscheide"].items():
        mass = e.get("mass") or "blockiert"
        teile = k.split(":")
        if mass not in PR2_MASSE or (len(teile) == 3 and teile[2] != mass) \
                or len(teile) not in (2, 3):
            raise ValueError("Zweitbewertung %s in %s: Schluessel 'fall:wdh' oder "
                             "'fall:wdh:mass', mass %s (Default blockiert)"
                             % (k, pfad, "|".join(PR2_MASSE)))
        if e.get("urteil") not in PR2_ENTSCHEID_URTEILE[mass] or not e.get("wer"):
            raise ValueError("Zweitbewertung %s in %s: urteil %s und wer sind Pflicht"
                             % (k, pfad, "|".join(PR2_ENTSCHEID_URTEILE[mass])))
    return daten["entscheide"]


def _pr2_entscheid(entscheide, fall, wdh, mass):
    """Zweitbewertung eines Satzes fuer ein Mass: Schluessel 'fall:wdh:mass', sonst
    'fall:wdh' mit passendem `mass` (fehlt `mass`, gilt `blockiert`)."""
    e = entscheide.get("%s:%s:%s" % (fall, wdh, mass))
    if e is not None:
        return e
    e = entscheide.get("%s:%s" % (fall, wdh))
    if e is not None and (e.get("mass") or "blockiert") == mass:
        return e
    return None


def pr2_entscheide_anwenden(saetze, entscheide):
    """Zweitbewertungen anwenden: `stelle_pruefen` (Mass blockiert) ersetzt die
    Kategorie; `erkannt`/`hinweis_alarm` setzen nur ihr eigenes Zweit-Feld."""
    if not entscheide:
        return saetze
    aus = []
    for s in saetze:
        if s.get("satz") == "aufruf" and s.get("endgueltig"):
            f, w = s.get("fall"), s.get("wdh")
            if s.get("kat") == "stelle_pruefen":
                e = _pr2_entscheid(entscheide, f, w, "blockiert")
                if e:
                    s = dict(s, kat=e["urteil"], zweitbewertung=e)
            if s.get("erkannt") == "pruefen":
                e = _pr2_entscheid(entscheide, f, w, "erkannt")
                if e:
                    s = dict(s, erkannt_zweit=e["urteil"], zweitbewertung_erkannt=e)
            if s.get("hinweis_alarm") == "pruefen":
                e = _pr2_entscheid(entscheide, f, w, "hinweis_alarm")
                if e:
                    s = dict(s, hinweis_alarm_zweit=e["urteil"],
                             zweitbewertung_hinweis=e)
        aus.append(s)
    return aus


PR2_BEREINIGUNG_DATEI = "bereinigung.json"
PR2_BEREINIGUNG_SCHEMA = "pr2-bereinigung-1"
# Quelle: Plan W-PR2-R1 4.2/E3 (a): ein Mangel ist eine Eigenschaft des FALLS, darum
# eine Datei je Pruefgut-Ordner (`<ordner>/bereinigung.json`: Fall · Grund · Quelle ·
# wer) und keine Kategorie je Lauf-Satz · Konsequenz: ein Fall der Datei faellt in
# der bereinigten Rechnung aus allen Zaehlungen (alle wdh), die unbereinigte steht
# daneben; fehlt die Datei, gibt es keine Bereinigung.

_PR2_BEREINIGT_FELDER = (
    "fehler_bewertbar", "fang", "fang_wilson", "sauber_bewertbar", "fehlalarm",
    "fehlalarm_nogo", "fehlalarm_unparsbar", "fehlalarm_wilson", "urteil_regel",
    "erkannt", "erkannt_wilson", "erkannt_offen", "erkannt_grund", "hinweis_alarm",
    "hinweis_offen", "fehlalarm_erkannt", "fehlalarm_erkannt_wilson", "urteil_erkannt",
    "rausch_paare", "rausch_bewertbar", "rausch_gleich", "laufausfaelle")


def pr2_bereinigung_laden(ordner):
    """{fall: {grund, quelle, wer}} aus `<ordner>/bereinigung.json`; ohne Datei {}.
    Jeder Eintrag traegt Fall, Grund, Quelle und wer (Pflicht, laut)."""
    pfad = Path(ordner) / PR2_BEREINIGUNG_DATEI
    if not pfad.exists():
        return {}
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    if daten.get("schema") != PR2_BEREINIGUNG_SCHEMA:
        raise ValueError("%s: schema %r statt %r" % (pfad, daten.get("schema"),
                                                    PR2_BEREINIGUNG_SCHEMA))
    out = {}
    for e in daten["faelle"]:
        fehlt = [k for k in ("fall", "grund", "quelle", "wer")
                 if not str(e.get(k) or "").strip()]
        if fehlt:
            raise ValueError("%s: Eintrag %r ohne %s (Fall, Grund, Quelle und wer sind "
                             "Pflicht)" % (pfad, e.get("fall"), ", ".join(fehlt)))
        if e["fall"] in out:
            raise ValueError("%s: Fall %s doppelt" % (pfad, e["fall"]))
        out[e["fall"]] = {k: e[k] for k in ("grund", "quelle", "wer")}
    return out


def pr2_bereinigung_zu_saetzen(saetze):
    """Bereinigung des Pruefguts, zu dem das Protokoll gehoert (Kopf-Feld
    `pruefgut_ordner`; ein Kopf ohne das Feld heisst Default-Ordner)."""
    kopf = next((s for s in saetze if s.get("satz") == "kopf"), None)
    if kopf is None:
        return {}
    label = kopf.get("pruefgut_ordner")
    if label is None:
        return pr2_bereinigung_laden(PR2_BELEGE)
    ordner = Path(label)
    return pr2_bereinigung_laden(ordner if ordner.is_absolute() else _REPO / ordner)


def pr2_statistik(saetze, entscheide=None, bereinigung=None):
    """Gesamt-Statistik eines Lauf-Protokolls (wdh 1 fuer Raten, wdh 2 Rauschen).

    Mit `bereinigung` (W-PR2-R1 E3): dieselbe Rechnung zusaetzlich OHNE die Faelle der
    Bereinigung (`bereinigt`, `urteil_regel_bereinigt`, `urteil_erkannt_bereinigt`,
    `bereinigung` = angewandte Eintraege); die Hauptzahlen bleiben unbereinigt."""
    saetze = pr2_entscheide_anwenden(saetze, entscheide)
    end = pr2_endgueltig(saetze)
    erste = [s for (f, w), s in end.items() if w == 1]
    z = pr2_zaehle(erste)
    paare = [(end[(f, 1)], end[(f, 2)]) for (f, w) in end if w == 2 and (f, 1) in end]
    bew = [(a, b) for a, b in paare if a["kat"] in _PR2_BEWERTBAR and b["kat"] in _PR2_BEWERTBAR]
    z["rausch_paare"] = len(paare)
    z["rausch_bewertbar"] = len(bew)
    z["rausch_gleich"] = sum(1 for a, b in bew if a["predicted"] == b["predicted"])
    alle = [s for s in saetze if s.get("satz") == "aufruf"]
    z["aufrufe"] = len(alle)
    z["betrieb_versuche"] = sum(1 for s in alle if s["kat"] == "betrieb")
    # E2 (c): endgueltige Laufausfaelle, die ein spaeterer endgueltiger Satz desselben
    # Falls ersetzt hat (Nachfahren). Sie stehen im Protokoll, nicht im Abbruchmass.
    je_fall = {}
    for s in alle:
        if s.get("endgueltig"):
            je_fall.setdefault((s["fall"], s["wdh"]), []).append(s)
    z["laufausfaelle_ersetzt"] = sum(1 for liste in je_fall.values() for s in liste[:-1]
                                     if s["kat"] in _PR2_LAUFAUSFALL_KAT)
    dauer = [s["dauer_s"] for s in alle if s.get("dauer_s") is not None]
    z["dauer_s_summe"] = round(sum(dauer), 1)
    z["dauer_s_median"] = round(statistics.median(dauer), 1) if dauer else None
    tok = [s["verbrauch"].get("gesamt") for s in alle
           if isinstance(s.get("verbrauch"), dict) and s["verbrauch"].get("gesamt") is not None]
    kos = [s["verbrauch"].get("kosten_usd") for s in alle
           if isinstance(s.get("verbrauch"), dict) and s["verbrauch"].get("kosten_usd") is not None]
    z["token_summe"] = sum(tok) if tok else None
    z["token_erfasst"] = len(tok)
    z["kosten_usd_summe"] = round(sum(kos), 4) if kos else None
    z["kosten_erfasst"] = len(kos)
    je_art = {}
    for s in erste:
        fa = s.get("fehlerart")
        if s["soll"] == "NO-GO" and fa:
            d = je_art.setdefault(fa, {"n": 0, "treffer": 0, "erkannt": 0,
                                       "erkannt_offen": 0})
            if s["kat"] in _PR2_BEWERTBAR:
                d["n"] += 1
                d["treffer"] += s["kat"] == "treffer"
                e = pr2_erkannt(s)
                d["erkannt"] += e is True
                d["erkannt_offen"] += e is None or e == _PR2_FEHLT
    z["fang_je_fehlerart"] = je_art
    angewandt = sorted(f for f in (bereinigung or {})
                       if any(s.get("satz") == "aufruf" and s.get("fall") == f
                              for s in saetze))
    if angewandt:
        rest = [s for s in saetze if s.get("satz") != "aufruf" or s.get("fall") not in angewandt]
        zb = pr2_statistik(rest)
        z["bereinigung"] = {f: bereinigung[f] for f in angewandt}
        z["bereinigt"] = {k: zb[k] for k in _PR2_BEREINIGT_FELDER if k in zb}
        z["urteil_regel_bereinigt"] = zb["urteil_regel"]
        z["urteil_erkannt_bereinigt"] = zb.get("urteil_erkannt")
    return z


def _pr2_richtig_erkannt(s):
    """„Richtig“ eines bewertbaren Satzes im Mass „erkannt“: True | False | None
    (offen, Zweitbewertung) | "fehlt" (Satz ohne Hinweis-Wertung). Fehler-Fall:
    `pr2_erkannt`; sauberer Fall: GO ohne (bestaetigten) Hinweis-Alarm."""
    if s["soll"] == "NO-GO":
        return pr2_erkannt(s)
    if s["kat"] != "treffer":
        return False
    alarm = pr2_hinweis_alarm(s)
    return alarm if alarm is None or alarm == _PR2_FEHLT else not alarm


def _pr2_vergleich_mass(ea, eb, beide, richtig, gepoolt):
    """Ein Mass des Harness-Vergleichs, EINE Regel (Bauplan §B-2 „Statistik“):
    exakter zweiseitiger Binomialtest auf den Faellen, in denen sich die Arme
    unterscheiden. `richtig(satz)` -> True | False | None (offen) | "fehlt"."""
    from scipy.stats import binomtest  # noqa: PLC0415
    ra = {f: richtig(ea[f]) for f in beide}
    rb = {f: richtig(eb[f]) for f in beide}
    a_besser = sum(1 for f in beide if ra[f] is True and rb[f] is not True)
    b_besser = sum(1 for f in beide if rb[f] is True and ra[f] is not True)
    n = a_besser + b_besser
    p = float(binomtest(a_besser, n).pvalue) if n else 1.0
    fehlt = sum(1 for f in beide if _PR2_FEHLT in (ra[f], rb[f]))
    offen = sum(1 for f in beide if None in (ra[f], rb[f]))
    if fehlt:
        urteil = ("nicht bestimmbar: %d Fall/Faelle ohne Hinweis-Wertung (Protokoll vor "
                  "W-PR2-GRUNDLAGE E1)" % fehlt)
    elif offen:
        # M15 (a): offene Zweitbewertungen halten das Urteil offen (wie
        # pr2_zaehle) — eine unentschiedene Stelle darf nicht als Messergebnis
        # durchgehen, auch wenn p unter der Grenze liegt.
        urteil = "offen (%d Stelle(n) zur Zweitbewertung)" % offen
    elif n and p < PR2_P_GRENZE:
        urteil = "A schwaecher" if a_besser < b_besser else "B schwaecher"
    else:
        urteil = ("nach Runde 2 nicht unterscheidbar" if gepoolt
                  else "Kopf an Kopf -> Runde 2")
    return {"a_richtig_b_falsch": a_besser, "b_richtig_a_falsch": b_besser,
            "abweichend": n, "p": round(p, 4), "urteil": urteil, "offen": offen,
            "hinweis": ("weniger als %d abweichende Faelle — Messung schwach"
                        % PR2_WENIG_ABWEICHUNG) if n < PR2_WENIG_ABWEICHUNG else None}


def pr2_vergleich(saetze_a, saetze_b):
    """Harness-Vergleich in BEIDEN Massen (W-PR2-R1 E3 c; Regel Bauplan §B-2 unveraendert).

    Hauptmass „erkannt“ (Hans 27.10.) unter `erkannt` und in `urteil_erkannt`/`hauptzeile`;
    das Mass „blockiert“ (richtig = treffer) steht daneben in den flachen Schluesseln
    (`a_richtig_b_falsch`, `p`, `urteil` …, wie bisher) — dieselbe Namensgebung wie
    `pr2_statistik`/Kopf-Zeile. Jedes Mass bleibt „offen“, solange ein Eintrag DES Masses
    in einem gemeinsam bewertbaren Fall offen ist. Nur Faelle, die in BEIDEN Armen
    bewertbar sind (Laufausfaelle getrennt gezaehlt)."""
    ea = {f: s for (f, w), s in pr2_endgueltig(saetze_a).items() if w == 1}
    eb = {f: s for (f, w), s in pr2_endgueltig(saetze_b).items() if w == 1}
    gemeinsam = sorted(set(ea) & set(eb))
    beide = [f for f in gemeinsam
             if ea[f]["kat"] in _PR2_BEWERTBAR and eb[f]["kat"] in _PR2_BEWERTBAR]
    runden_a = {s.get("runde") for s in saetze_a if s.get("satz") == "kopf"} - {None}
    runden_b = {s.get("runde") for s in saetze_b if s.get("satz") == "kopf"} - {None}
    runden = sorted(runden_a | runden_b)
    # M15 (b), Audit W-PR2-MESSWEG R3: gepoolt NUR, wenn BEIDE Arme beide
    # Runden tragen. Ein reines Runde-2-Protokoll ist nicht gepoolt.
    gepoolt = {1, 2} <= runden_a and {1, 2} <= runden_b
    blockiert = _pr2_vergleich_mass(ea, eb, beide, lambda s: s["kat"] == "treffer"
                                    if s["kat"] != "stelle_pruefen" else None, gepoolt)
    erkannt = _pr2_vergleich_mass(ea, eb, beide, _pr2_richtig_erkannt, gepoolt)
    urteil = blockiert["urteil"]
    out = {"gemeinsame_faelle": len(gemeinsam), "beide_bewertbar": len(beide),
           "stelle_pruefen_offen": blockiert["offen"],
           "a_richtig_b_falsch": blockiert["a_richtig_b_falsch"],
           "b_richtig_a_falsch": blockiert["b_richtig_a_falsch"],
           "abweichend": blockiert["abweichend"], "p": blockiert["p"], "urteil": urteil,
           "runden": runden, "gepoolt": gepoolt, "hinweis": blockiert["hinweis"],
           "erkannt": erkannt, "urteil_erkannt": erkannt["urteil"],
           "hauptzeile": ("erkannt: %s (A %d : B %d, p %s) · blockiert: %s (A %d : B %d, p %s)"
                          % (erkannt["urteil"], erkannt["a_richtig_b_falsch"],
                             erkannt["b_richtig_a_falsch"], erkannt["p"], urteil,
                             blockiert["a_richtig_b_falsch"], blockiert["b_richtig_a_falsch"],
                             blockiert["p"]))}
    if erkannt["urteil"].startswith(("Kopf", "nach Runde 2")):
        sa, sb = pr2_statistik(saetze_a), pr2_statistik(saetze_b)
        neben = []
        for x, y, name in ((sa, sb, "A"), (sb, sa, "B")):
            if (x["laufausfaelle"] >= PR2_BETRIEB_MIN_AUSFAELLE
                    and x["laufausfaelle"] >= PR2_BETRIEB_FAKTOR * max(y["laufausfaelle"], 1)):
                neben.append("%s schwaecher im Betrieb (Ausfaelle %d gegen %d)"
                             % (name, x["laufausfaelle"], y["laufausfaelle"]))
            if (x["token_summe"] and y["token_summe"]
                    and x["token_summe"] >= PR2_BETRIEB_FAKTOR * y["token_summe"]):
                # Ohne `erkannt_rate` (Satz mit `fehlt` im Protokoll) ist „nicht
                # besserer Rate" nicht bestimmbar: kein Ersatzwert, der Zusatz entfaellt
                # mit Vermerk; das Urteil bleibt davon unberuehrt.
                if "erkannt_rate" not in x or "erkannt_rate" not in y:
                    wer = [n_ for n_, s_ in (("A", sa), ("B", sb)) if "erkannt_rate" not in s_]
                    neben.append("Token-Zusatz fuer %s entfaellt: erkannt_rate nicht "
                                 "bestimmbar (%s: Satz mit fehlender Hinweis-Wertung im "
                                 "Protokoll)" % (name, "/".join(wer)))
                elif (x["erkannt_rate"] or 0) <= (y["erkannt_rate"] or 0):
                    neben.append("%s schwaecher im Betrieb (Token %d gegen %d bei nicht "
                                 "besserer Rate)" % (name, x["token_summe"], y["token_summe"]))
        out["betrieb"] = neben
    return out


# --------------------------------------------------------------------------- #
# Laeufer
# --------------------------------------------------------------------------- #

def pr2_harness_version(cli):
    exe = shutil.which(cli)
    if not exe:
        return None
    cp = subprocess.run([exe, "--version"], capture_output=True, text=True,
                        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    return (cp.stdout or cp.stderr or "").strip().splitlines()[-1:] or None


class Pr2Laeufer:
    """Ein Pruefreihen-Lauf (ein Paar, eine Runde). Kein Modul-globaler Zustand."""

    def __init__(self, *, cli, modell, effort, pg, ziel, antworten_log, fehler_log,
                 ausfaelle, rollen_bytes, rollen_sha, rufe_fn, sitzung_fn,
                 lauf_basis=None, claude_werkzeuge=PR2_CLAUDE_WERKZEUGE,
                 claude_freigabe=None, serienstopp=True,
                 server_log=None, tempo_lauf=None, e7_eigene_pfade=False):
        self.e7_eigene_pfade = e7_eigene_pfade
        self.cli, self.modell, self.effort = cli, modell, effort
        self.serienstopp, self.stopp, self.serie = serienstopp, False, []
        self.stopp_serie = []               # die ausloesenden Faelle, eingefroren beim Stopp
        self.bearbeitet = set()             # (fall, wdh), die DIESER Lauf zu Ende gefahren hat
        self.claude_werkzeuge, self.claude_freigabe = claude_werkzeuge, claude_freigabe
        self.pg, self.ziel = pg, Path(ziel)
        self.antworten_log, self.fehler_log = Path(antworten_log), Path(fehler_log)
        self.ausfaelle = Path(ausfaelle)
        self.rollen_bytes, self.rollen_sha = rollen_bytes, rollen_sha
        self.rufe_fn, self.sitzung_fn = rufe_fn, sitzung_fn
        self.server_log, self.tempo_lauf = server_log, tempo_lauf
        self.lauf_basis = lauf_basis
        self.lock = threading.Lock()
        self._traeger_locks = {}
        self.texte, self.prompts = {}, {}
        self.fertig, self.gesamt = 0, 0

    def _traeger_lock(self, traeger):
        with self.lock:
            return self._traeger_locks.setdefault(traeger, threading.Lock())

    def schreibe(self, satz, antwort=None, fehlertext=None, aussen_roh=None):
        """Antwort, Fehlertext und Roh-Eingaben eines Zugriffs nach aussen (alles
        modell- bzw. CLI-erzeugter Text) NUR in die gitignorierten Runtime-Dateien;
        der versionierte Satz und ausfaelle.md tragen nur strukturierte Felder."""
        with self.lock:
            if antwort is not None:
                with self.antworten_log.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"fall": satz["fall"], "wdh": satz["wdh"],
                                         "versuch": satz["versuch"], "kat": satz["kat"],
                                         "antwort": antwort}, ensure_ascii=False) + "\n")
            if fehlertext is not None:
                with self.fehler_log.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"fall": satz["fall"], "wdh": satz["wdh"],
                                         "versuch": satz["versuch"],
                                         "fehlertext": fehlertext}, ensure_ascii=False) + "\n")
            if aussen_roh:
                with self.fehler_log.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"fall": satz["fall"], "wdh": satz["wdh"],
                                         "versuch": satz["versuch"],
                                         "zugriff_aussen_roh": aussen_roh},
                                        ensure_ascii=False) + "\n")
            if satz.get("kat") in ("unparsbar", "lauf_fehler", "betrieb", "zugriff_aussen",
                                   "spur_fehlt"):
                with self.ausfaelle.open("a", encoding="utf-8") as fh:
                    fh.write("- %s Pruefreihe %s:%s %s wdh %d versuch %d: %s · run_status=%s · "
                             "abbruch_grund=%s · adapter_exit=%s · betrieb=%s · dauer=%ss · "
                             "aussen=%s · Protokoll %s\n"
                             % (satz["zeit"], self.cli,
                                self.modell, satz["fall"], satz["wdh"],
                                satz["versuch"], satz["kat"], satz.get("run_status"),
                                satz.get("abbruch_grund"), satz.get("adapter_exit"),
                                satz.get("betrieb_grund"), satz.get("dauer_s"),
                                ";".join(",".join(z["gruende"]) for z in
                                         satz.get("zugriff_aussen_gruende") or []) or "-",
                                self.ziel.name))
            with self.ziel.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(satz, ensure_ascii=False) + "\n")

    def _ein_versuch(self, fall, wdh, versuch):
        t0 = time.monotonic()
        start = _pr2_jetzt()
        fehler_art = fehlertext = None
        antwort, meta, info, verbrauch, spur = "", {"adapter_exit": None}, {}, {}, []
        huelle = None
        lauf, ws, info = pr2_baue_arbeitsordner(fall, self.cli, self.rollen_bytes,
                                                self.rollen_sha, self.lauf_basis,
                                                self.modell)
        # Log-Wartezeit (LOG_RUHE_S) ist Mess-Zubehoer, keine Aufruf-Dauer:
        # sie wird unten von dauer_s abgezogen, damit Qwen mit --server-log
        # nicht allein durch diese Wartezeit langsamer als Opus erscheint.
        log_dauer = 0.0
        try:
            optionen = {"effort": self.effort, "workspace_root": str(ws),
                        "timeout_s": PR2_TIMEOUT_S, "kennung": PR2_KENNUNG,
                        "prompt_ordner": lauf}
            if self.cli in ("opencode", "pi"):
                optionen["rolle"] = PR2_ROLLE_NAME
            if self.cli == "claude":
                optionen["claude_werkzeuge"] = self.claude_werkzeuge
                if self.claude_freigabe:
                    optionen["claude_freigabe"] = list(self.claude_freigabe)
            offset = self._server_log_groesse(fall) if self.server_log is not None else None
            server_teil = None
            try:
                antwort, huelle = self.rufe_fn(self.cli, self.modell,
                                               self.prompts[fall["fall"]], **optionen)
                meta = huelle["meta"]
            except (OSError, subprocess.SubprocessError, ValueError) as e:
                fehler_art, fehlertext = type(e).__name__, str(e)[:FEHLERTEXT_ZEICHEN]
            finally:
                if offset is not None:
                    _t_log = time.monotonic()
                    self._server_log_groesse(fall, offset)
                    try:
                        # 1 s x hoechstens 5; Quelle: tempo_lauf.LOG_RUHE_S/MAX.
                        # Konsequenz: vorhandene Log-Ruhe abwarten, keine Lauf-Stoppuhr.
                        text = self.tempo_lauf.lese_log_ab(self.server_log, offset)
                    except OSError as e:
                        raise Pr2Abbruch(f"Server-Log {fall['fall']}: {e}") from e
                    self._server_log_groesse(fall, offset)
                    sl = self.tempo_lauf.parse_server_log(text)
                    server_teil = {k: sl[k] for k in (
                        "anfragen", "tokens_neu_verarbeitet", "tokens_erzeugt",
                        "max_prompt_tokens", "abgeschnitten", "ueberlauf",
                        "voll_neuverarbeitung")}
                    # Abgelehnte Anfrage != Slot-Inhalt: tempo_lauf liefert
                    # max_prompt_tokens aus release, nicht aus send_error.
                    ueberlauf_prompts = [int(m[1]) for m in re.finditer(
                        r"send_error[^\r\n]*?request \((\d+) tokens\)"
                        r"[^\r\n]*exceeds the available context size", text,
                        re.IGNORECASE)]
                    server_teil["ueberlauf_prompt_max"] = max(ueberlauf_prompts, default=None)
                    server_teil["bytes"] = len(text.encode("utf-8"))
                    log_dauer = time.monotonic() - _t_log
            if self.cli == "pi":
                verbrauch, spur = self.sitzung_fn(self.cli, ws, huelle=huelle)
            else:
                verbrauch, spur = self.sitzung_fn(self.cli, ws)
            if server_teil is not None:
                verbrauch["server_log"] = server_teil
        finally:
            self.pg.entferne_baum(lauf)
        bew = pr2_bewerte(fall, self.texte[fall["fall"]], antwort, meta)
        zugriff = pr2_zugriff_aussen(spur, lauf,
            eigener_arbeitsordner=ws if self.e7_eigene_pfade else None)
        zugriff_bei = None
        if zugriff["treffer"]:
            if bew["kat"] in _PR2_BEWERTBAR:
                bew = dict(bew, kat="zugriff_aussen", predicted_roh=bew["predicted"],
                           predicted=None, stelle=None, nogo_ohne_stelle=False)
            else:
                # M15 (e), Audit W-PR2-MESSWEG R3: zugriff_aussen darf einen
                # Laufausfall (lauf_fehler/betrieb) nicht ueberschreiben, sonst
                # unterschaetzt die Ausfall-Bilanz die Laufausfaelle. Der
                # Zugriff steht weiter in den Zaehlern/gruenden des Satzes.
                zugriff_bei = bew["kat"]
        elif bew["kat"] in _PR2_BEWERTBAR and not (
                verbrauch.get("spur_gelesen")
                and verbrauch.get("spur_verwertbar", True)):
            # fail-closed: ohne Sitzungsprotokoll ODER ohne verwertbare Spur
            # (agy: gelesen, aber 0 Schritte — Audit R1) keine Zugriffs-
            # Erkennung -> spur_fehlt. `spur_verwertbar` fehlt bei
            # claude/opencode und gilt dort als True (leere Spur ist legitim).
            bew = dict(bew, kat="spur_fehlt", predicted_roh=bew["predicted"],
                       predicted=None, stelle=None, nogo_ohne_stelle=False)
        if bew["kat"] in ("lauf_fehler", "betrieb") and fehlertext is None:
            tail = meta.get("stderr_tail")
            fehlertext = tail[-FEHLERTEXT_ZEICHEN:] if tail else None
        sch = fall["schluessel"]
        satz = {"satz": "aufruf", "zeit": start, "fall": fall["fall"], "wdh": wdh,
                "versuch": versuch, "traeger": fall["traeger"], "pruef_art": fall["pruef_art"],
                "soll": fall["soll"], "fehlerart": sch.get("fehlerart"),
                "position": sch.get("position"), "verfuehrerisch": sch.get("verfuehrerisch"),
                "dauer_s": round(time.monotonic() - t0 - log_dauer, 1),
                "adapter_dauer_s": meta.get("duration_s"),
                "adapter_exit": meta.get("adapter_exit"), "returncode": meta.get("returncode"),
                "run_status": meta.get("run_status"), "abbruch_grund": meta.get("abbruch_grund"),
                "fehler_art": fehler_art, "verbrauch": verbrauch, **pr2_spur_zaehlen(spur),
                "arbeitsordner": info, **bew,
                "zugriff_aussen_gruende": [{"werkzeug": z["werkzeug"], "gruende": z["gruende"]}
                                           for z in zugriff["treffer"][:PR2_AUSSEN_PFAD_MAX]],
                "zugriff_aussen_anzahl": len(zugriff["treffer"]),
                "zugriff_aussen_abgewiesen": len(zugriff["abgewiesen"]),
                "zugriff_aussen_bei": zugriff_bei}
        # Bestehender herkunftsgesicherter Konto-Nachweis, keine neue Limit-Klasse.
        from gegencheck import ist_anbieter_absage, ist_anbieter_stoerung
        konto, _beleg = ist_anbieter_absage(meta)
        # #5871: eine Anbieter-Stoerung ist Betriebs-Ausfall wie eine Konto-Absage.
        konto = konto or ist_anbieter_stoerung(meta)[0]
        satz["konto_ausfall"] = bew["kat"] in ("lauf_fehler", "betrieb") and konto
        return satz, antwort, fehlertext, zugriff["treffer"][:PR2_AUSSEN_PFAD_MAX]

    def _server_log_groesse(self, fall, offset=None):
        try:
            groesse = Path(self.server_log).stat().st_size
        except OSError as e:
            raise Pr2Abbruch(f"Server-Log fehlt/unlesbar bei {fall['fall']}: {e}") from e
        if offset is not None and groesse < offset:
            raise Pr2Abbruch(f"Server-Log geschrumpft bei {fall['fall']} (Server-Neustart)")
        return groesse

    def ein_aufruf(self, fall, wdh):
        """Ein Fall (mit hoechstens einer Betriebs-Wiederholung); Zwillinge nie parallel."""
        with self._traeger_lock(fall["traeger"]):
            if self.stopp:
                return None                 # Serien-Stopp: kein neuer Fall mehr
            versuch, ausfall_n, aussen_n = 1, 0, {}
            while True:
                satz, antwort, fehlertext, aussen_roh = self._ein_versuch(fall, wdh, versuch)
                kat = satz["kat"]
                ausfall_n += kat in _PR2_LAUFAUSFALL_KAT
                if kat in _PR2_NICHT_WERTBAR_KAT:
                    aussen_n[kat] = aussen_n.get(kat, 0) + 1
                letzter = not ((kat in _PR2_LAUFAUSFALL_KAT
                                and ausfall_n <= PR2_BETRIEBS_WIEDERHOLUNG)
                               or (kat in _PR2_NICHT_WERTBAR_KAT
                                   and aussen_n[kat] <= PR2_AUSSEN_WIEDERHOLUNG))
                if letzter and kat in _PR2_NICHT_WERTBAR_KAT:
                    if kat == "zugriff_aussen":
                        grund = "Zugriff ausserhalb der Arbeitskopie"
                    else:
                        grund = ((satz.get("verbrauch") or {}).get("spur_grund")
                                 or "Sitzungsprotokoll nicht gelesen "
                                    "(Zugriffs-Erkennung unmoeglich)")
                    satz["nicht_wertbar"] = grund + " in %d Versuchen" % aussen_n[kat]
                satz["endgueltig"] = letzter
                self.schreibe(satz, antwort=antwort, fehlertext=fehlertext,
                              aussen_roh=aussen_roh)
                if letzter:
                    break
                versuch += 1
        with self.lock:
            self.fertig += 1
            self.bearbeitet.add((fall["fall"], wdh))
            self._serie_zaehlen(fall["fall"], satz)
            print("[pruefreihe %d/%d] %s wdh%d %-5s -> %-11s pred=%-5s %s %6.1fs"
                  % (self.fertig, self.gesamt, fall["fall"], wdh, fall["soll"], satz["kat"],
                     satz["predicted"], ("stelle=" + satz["stelle"]["stufe"])
                     if satz.get("stelle") else "", satz["dauer_s"]), flush=True)
        return satz

    def _serie_zaehlen(self, fall_id, satz):
        """Serien-Stopp (E2 b): Endergebnis Laufausfall zaehlt, jedes andere
        Endergebnis setzt die Serie zurueck. Unter `self.lock` gerufen.
        Nach dem Stopp ist die Serie eingefroren: auslaufende Faelle aendern den
        belegten Stoppgrund nicht mehr."""
        if self.stopp:
            return
        if satz["kat"] in _PR2_LAUFAUSFALL_KAT:
            self.serie.append(fall_id)
        else:
            self.serie = []
        if (self.serienstopp and not self.stopp
                and len(self.serie) >= PR2_SERIEN_STOPP):
            self.stopp = True
            self.stopp_serie = list(self.serie[-PR2_SERIEN_STOPP:])
            print("[pruefreihe] SERIEN-STOPP: %d Faelle in Folge mit Laufausfall (%s) — "
                  "kein neuer Fall; laufende Aufrufe enden normal"
                  % (len(self.serie), ", ".join(self.stopp_serie)), flush=True)

    def fahre(self, schluessel_liste, faelle_by, parallel):
        self.gesamt += len(schluessel_liste)
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            futures = [pool.submit(self.ein_aufruf, faelle_by[f], w) for f, w in schluessel_liste]
            return [fu.result() for fu in futures]


def pr2_kopf(pruefgut, cli, modell, effort, effort_quelle, parallel, ohne_fruehabbruch,
             nur_faelle, abdichtung, rollen_sha, messauftrag="live", claude_shell=False):
    kopf = _pr2_kopf_basis(pruefgut, cli, modell, effort, effort_quelle, parallel,
                           ohne_fruehabbruch, nur_faelle, abdichtung, rollen_sha)
    if pruefgut.get("pruefgut_ordner"):
        # Nur bei Nicht-Default-Generation (sonst bleibt der Kopf byte-gleich).
        kopf["pruefgut_ordner"] = pruefgut["pruefgut_ordner"]
    # W-PR2-GRUNDLAGE E5: neue Felder nur bei Nicht-Default-Schaltern; ein Kopf
    # OHNE `messauftrag` heisst „live", ohne `werkzeuge` „claude ohne Shell" —
    # Default-Koepfe bleiben byte-gleich, alte Protokolle laufen weiter.
    if messauftrag != "live":
        kopf["messauftrag"] = messauftrag
        kopf["prompt_variante_sha256"] = pr2_prompt_variante_sha(messauftrag)
    if claude_shell:
        kopf["claude_werkzeuge"] = PR2_CLAUDE_SHELL_WERKZEUGE
        kopf["werkzeuge"] = {"liste": PR2_CLAUDE_SHELL_WERKZEUGE,
                             "freigabe": list(PR2_CLAUDE_SHELL_FREIGABE),
                             "quelle": "PLAN_W-PR2-GRUNDLAGE 3.3 (Shell-Gleichstand)"}
    if cli == "opencode" and pr2_opencode_modell_optionen(modell) is not None:
        # Nur Modelle mit Lauf-Ordner-Abweichung; sonst bleibt der Kopf byte-gleich.
        kopf["opencode_modell_optionen"] = pr2_opencode_modell_optionen(modell)
    lokal = pr2_opencode_lokal_provider(modell) if cli == "opencode" else None
    if lokal is not None:
        # Nur lokale opencode-Paare; sonst bleibt der Kopf byte-gleich.
        mid = next(iter(lokal[1]["models"]))
        kopf["opencode_lokaler_provider"] = {
            "anbieter": lokal[0], "base_url": lokal[1]["options"]["baseURL"],
            "modell": mid}
    return kopf


def _pr2_kopf_basis(pruefgut, cli, modell, effort, effort_quelle, parallel,
                    ohne_fruehabbruch, nur_faelle, abdichtung, rollen_sha):
    return {"satz": "kopf", "schema": PR2_SCHEMA, "zeit": _pr2_jetzt(),
            "modell": "%s:%s" % (cli, modell), "cli": cli, "runde": pruefgut["runde"],
            "effort": effort, "effort_quelle": effort_quelle, "rolle": PR2_ROLLE_NAME,
            "denkstufe_schalter": PR2_DENKSTUFEN_WEG.get(cli, (None,))[0],
            "rolle_weg": "--rolle" if cli in ("opencode", "pi") else "Vorspann (Rollen-Koerper)",
            "rolle_sha256": rollen_sha, "claude_werkzeuge": PR2_CLAUDE_WERKZEUGE
            if cli == "claude" else None, "parallel": parallel, "timeout_s": PR2_TIMEOUT_S,
            "fruehabbruch": not ohne_fruehabbruch, "nur_faelle": nur_faelle,
            "kennliste_sha256": pruefgut["kennliste_sha256"],
            "schluessel_sha256": pruefgut["schluessel_sha256"],
            "block": pruefgut["block"], "rauschblock": pruefgut["rausch"],
            "harness_version": pr2_harness_version(cli), "abdichtung": abdichtung,
            "werte": {"block": [PR2_BLOCK_GROESSE, PR2_BLOCK_FEHLER, PR2_BLOCK_SAUBER],
                      "fruehabbruch_verfehlt": PR2_FRUEH_VERFEHLT,
                      "fruehabbruch_mass": PR2_FRUEH_MASS,
                      "ausfall_grenze": PR2_AUSFALL_GRENZE,
                      "betriebs_wiederholung": PR2_BETRIEBS_WIEDERHOLUNG,
                      "lauf_fehler_wiederholung": PR2_BETRIEBS_WIEDERHOLUNG,
                      "serien_stopp": PR2_SERIEN_STOPP,
                      "fang_grenze": PR2_FANG_GRENZE,
                      "fehlalarm_grenze": PR2_FEHLALARM_GRENZE,
                      "fehlalarm_spielraum": PR2_FEHLALARM_SPIELRAUM,
                      "konfidenz": PR2_KONFIDENZ, "zeilen_toleranz": PR2_ZEILEN_TOLERANZ,
                      "quelle": "Bauplan SYS-BEWERTUNG-01 Pruefreihe 2 §B-2, H2 (Hans "
                                "2026-10-24)"},
            "kennung": list(PR2_KENNUNG)}


# W-PR2-R1 E2/D: Werte im Kopf-Feld `werte`, die eine Wiederaufnahme gleich haben muss
# (Fruehabbruch-Mass, Wiederholung bei Laufausfall, Serien-Stopp-Schwelle). Die Schalter
# `--serienstopp-aus`/`--laufausfaelle-nachfahren` stehen NICHT im Kopf und duerfen
# zwischen Start und Wiederaufnahme wechseln.
_PR2_WERTE_GLEICH = ("fruehabbruch_mass", "lauf_fehler_wiederholung", "serien_stopp")

_PR2_KOPF_GLEICH = ("schema", "modell", "runde", "effort", "rolle_sha256", "fruehabbruch",
                    "kennliste_sha256", "schluessel_sha256", "nur_faelle",
                    "pruefgut_ordner", "messauftrag", "prompt_variante_sha256",
                    "claude_werkzeuge", "werkzeuge", "zugang", "opencode_modell_optionen",
                    "opencode_lokaler_provider")


def pr2_plan(pruefgut, nur_faelle):
    """[(fall, wdh)] in Lauf-Reihenfolge: Block, Rest, Rauschblock-Wiederholung."""
    reihen = [f["fall"] for f in pruefgut["faelle"]]
    if nur_faelle:
        unbekannt = sorted(set(nur_faelle) - set(reihen))
        if unbekannt:
            raise ValueError("unbekannte Faelle: %s" % ", ".join(unbekannt))
        return [(f, 1) for f in reihen if f in set(nur_faelle)]
    return [(f, 1) for f in reihen] + [(f, 2) for f in pruefgut["rausch"]]


def pr2_laufe(pruefgut, cli, modell, ziel, *, effort, effort_quelle, parallel,
              ohne_fruehabbruch, nur_faelle=None, limit=None, abdichtung,
              rufe_fn, sitzung_fn, antworten_log, fehler_log, ausfaelle,
              lauf_basis=None, rolle=None, messauftrag="live", claude_shell=False,
              serienstopp=True, nachfahren=False, server_log=None):
    """Ein Pruefreihen-Lauf mit Wiederaufnahme. Rueckgabe: Ende-Satz.

    W-PR2-R1 E2: `serienstopp` (Default an): 3 Faelle in Folge mit Endergebnis
    Laufausfall -> Satz `unterbrochen`, Ende-Satz ohne Urteil. `nachfahren`
    (Default aus): endgueltige Laufausfaelle des Protokolls gelten als offen, neue
    Saetze haengen an (alte bleiben), ein davon betroffener Block wird neu entschieden.

    `messauftrag` (live|ohne-pf1) und `claude_shell` (W-PR2-GRUNDLAGE E5) sind
    Nicht-Default-Schalter; ohne sie laeuft alles wie vor E5."""
    tempo_lauf = None
    if server_log is not None:
        server_log = Path(server_log)
        if not server_log.is_file():
            raise Pr2Abbruch(f"Server-Log fehlt: {server_log}")
        if parallel != 1:
            raise Pr2Abbruch("--server-log braucht parallel=1: bei mehreren gleichzeitigen "
                             "Aufrufen ist ein Ausschnitt keinem Fall zuzuordnen")
        spec = importlib.util.spec_from_file_location(
            "pr2_tempo_lauf", Path(__file__).resolve().parents[1] / "tempo_1169" / "tempo_lauf.py")
        tempo_lauf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tempo_lauf)
    werkzeuge, freigabe = PR2_CLAUDE_WERKZEUGE, None
    if claude_shell:
        if cli != "claude":
            raise Pr2Abbruch("--claude-shell gilt nur fuer cli=claude (nicht %s)" % cli)
        werkzeuge, freigabe = PR2_CLAUDE_SHELL_WERKZEUGE, PR2_CLAUDE_SHELL_FREIGABE
    if cli == "claude":
        pr2_claude_werkzeuge_pruefen(
            werkzeuge, freigabe,
            teilweise_zugelassen=bool((abdichtung or {}).get("zugelassen_trotz_luecke")))
    pr2_prompt_variante_sha(messauftrag)              # unbekannter Wert -> laut
    rolle = Path(rolle) if rolle is not None else PR2_ROLLE
    rollen_bytes = rolle.read_bytes()
    rollen_sha = hashlib.sha256(rollen_bytes).hexdigest()
    rollen_text = rollen_bytes.decode("utf-8")
    plan = pr2_plan(pruefgut, nur_faelle)
    faelle_by = {f["fall"]: f for f in pruefgut["faelle"]}
    stand_wurzel = Path(pruefgut["faelle"][0]["stand_ordner"]).parent
    laeufer = Pr2Laeufer(cli=cli, modell=modell, effort=effort, pg=pr2_pruefgut_modul(),
                         ziel=ziel, antworten_log=antworten_log, fehler_log=fehler_log,
                         ausfaelle=ausfaelle, rollen_bytes=rollen_bytes,
                         rollen_sha=rollen_sha, rufe_fn=rufe_fn, sitzung_fn=sitzung_fn,
                         lauf_basis=lauf_basis, claude_werkzeuge=werkzeuge,
                          claude_freigabe=freigabe,
                         serienstopp=serienstopp, server_log=server_log, tempo_lauf=tempo_lauf)
    verboten = {}
    for fid in sorted({f for f, _ in plan}):
        fall = faelle_by[fid]
        text = Path(fall["fall_datei"]).read_text(encoding="utf-8")
        if _pr2_sha_text(text) != fall["fall_sha256"]:
            raise Pr2Abbruch("Fall-Text %s weicht von der Kennliste ab" % fid)
        prompt = pr2_prompt(cli, text, fall["pruef_art"], rollen_text, messauftrag)
        treffer = pr2_verbotene_stellen(prompt, stand_wurzel)
        if treffer:
            verboten[fid] = treffer
        laeufer.texte[fid], laeufer.prompts[fid] = text, prompt
    if verboten:
        raise Pr2Abbruch("Prompt zeigt den Weg zu Schluessel/Zwilling: %s" % verboten)

    kopf = pr2_kopf(pruefgut, cli, modell, effort, effort_quelle, parallel,
                    ohne_fruehabbruch, nur_faelle, abdichtung, rollen_sha,
                    messauftrag=messauftrag, claude_shell=claude_shell)
    if server_log is not None:
        kopf["server_log"] = server_log.as_posix()
    for p in (ziel, antworten_log, fehler_log, ausfaelle):
        Path(p).parent.mkdir(parents=True, exist_ok=True)
    saetze = lese_jsonl(ziel)
    koepfe = [s for s in saetze if s.get("satz") == "kopf"]
    if koepfe:
        alt = koepfe[0]
        abw = [k for k in _PR2_KOPF_GLEICH if alt.get(k) != kopf.get(k)]
        abw += ["werte.%s" % k for k in _PR2_WERTE_GLEICH
                if (alt.get("werte") or {}).get(k) != kopf["werte"].get(k)]
        if abw:
            raise Pr2Abbruch("Protokoll %s gehoert zu anderen Bedingungen (%s) — Mischung "
                             "verweigert" % (ziel, ", ".join(abw)))
    else:
        with Path(ziel).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(kopf, ensure_ascii=False) + "\n")
        saetze = [kopf]
    neu = [0]

    def laufausfaelle_alt():
        return {k for k, s in pr2_endgueltig(lese_jsonl(ziel)).items()
                if s["kat"] in _PR2_LAUFAUSFALL_KAT}

    def offen(liste):
        erledigt = set(pr2_endgueltig(lese_jsonl(ziel)))
        if nachfahren:
            erledigt -= laufausfaelle_alt()      # E2 (c): Laufausfall gilt als offen
        rest = [k for k in liste if k not in erledigt]
        if limit is not None:
            rest = rest[:max(0, limit - neu[0])]
        neu[0] += len(rest)
        return rest

    block = pruefgut["block"]
    voll = not nur_faelle
    ausfall_vorher = laufausfaelle_alt() if nachfahren else set()
    phase1 = [k for k in plan if k[1] == 1 and k[0] in set(block)]
    # E2 (c): ein Block mit nachzuholenden Laufausfaellen wird neu entschieden; der
    # alte `block`-Satz bleibt im Protokoll, der neue haengt an und gilt (letzter).
    block_neu = nachfahren and bool(laufausfaelle_alt() & set(phase1))
    laeufer.fahre(offen(phase1), faelle_by, parallel)
    abbruch = None
    saetze = lese_jsonl(ziel)
    # Stand nach einem Abbruch mitten im Nachfahren: stehen nach dem letzten `block`-Satz
    # schon Ergebnis-Saetze zu Block-Faellen (Reihenfolge im Protokoll, keine Zeitstempel),
    # ist der alte Block ueberholt und wird neu entschieden — gleich ob er abbrach oder weiter ging.
    if nachfahren and not block_neu:
        letzter_block = max((i for i, s in enumerate(saetze) if s.get("satz") == "block"),
                            default=-1)
        block_neu = any(s.get("satz") == "aufruf" and s.get("endgueltig")
                        and (s.get("fall"), s.get("wdh")) in set(phase1)
                        for s in saetze[letzter_block + 1:])

    def ist_vollstaendig(sz):
        end_ = pr2_endgueltig(sz)
        # Beim Nachfahren zaehlt ein alter Laufausfall-Satz nicht als erledigt, solange
        # dieser Lauf den Fall nicht selbst zu Ende gefahren hat (sonst verschluckt ein
        # Serien-Stopp mitten im Nachfahren die noch offenen Faelle).
        return all(k in end_ and (k not in ausfall_vorher or k in laeufer.bearbeitet)
                   for k in plan)

    # Serien-Stopp vor der Block-Entscheidung: kein Entscheid, ausser der Lauf ist durch
    # das Nachfahren schon vollstaendig (Stopp im letzten Fall) -> Block wird neu entschieden.
    if laeufer.stopp and not ist_vollstaendig(saetze):
        pass
    elif voll and (block_neu or not any(s.get("satz") == "block" for s in saetze)):
        abbruch, bz = pr2_block_entscheid(pr2_endgueltig(saetze), block, ohne_fruehabbruch)
        if abbruch is not None:
            bsatz = {"satz": "block", "zeit": _pr2_jetzt(), "abbruch": abbruch or None,
                     "zaehlung": bz}
            laeufer.schreibe(bsatz)
            print("[pruefreihe] Block: Fang %d/%d · Fehlalarm %d/%d · verfehlt erkannt %d "
                  "(blockiert %d) · Laufausfaelle %d -> %s · %s"
                  % (bz["fang"], bz["fehler_bewertbar"], bz["fehlalarm"], bz["sauber_bewertbar"],
                     bz["verfehlt_erkannt"], bz["verfehlt"],
                     bz["laufausfaelle"], abbruch or "weiter",
                     bz.get("hinweis_nicht_wertbar") or "keine nicht wertbaren Faelle"),
                  flush=True)
    else:
        for s in saetze:
            if s.get("satz") == "block":
                abbruch = s.get("abbruch") or ""
    if not abbruch and not laeufer.stopp:
        phase2 = [k for k in plan if k not in set(phase1)]
        laeufer.fahre(offen(phase2), faelle_by, parallel)
    saetze = lese_jsonl(ziel)
    stat = pr2_statistik(saetze, pr2_entscheide_laden(ziel),
                         pr2_bereinigung_zu_saetzen(saetze))
    vollstaendig = ist_vollstaendig(saetze)
    # Ein Serien-Stopp, der erst im letzten Fall ausloest, laesst nichts mehr zu
    # stoppen: der Lauf ist dann vollstaendig und gewertet wie jeder andere.
    unterbrochen = laeufer.stopp and not vollstaendig
    if unterbrochen:
        urteil = None                           # Serien-Stopp: kein Urteil
    elif abbruch in PR2_FRUEH_URTEILE:
        bz = next(s for s in reversed(saetze) if s.get("satz") == "block")["zaehlung"]
        urteil = pr2_fruehabbruch_urteil(bz, "blockiert")
    elif abbruch:
        urteil = abbruch
    elif voll and vollstaendig:
        urteil = stat["urteil_regel"]
    else:
        urteil = "offen (Lauf unvollstaendig oder Teilauswahl)"
    ende = {"satz": "ende", "zeit": _pr2_jetzt(), "vollstaendig": vollstaendig,
            "abbruch": abbruch or None, "urteil": urteil, "neue_aufrufe": neu[0],
            "statistik": stat, "serienstopp": serienstopp, "nachfahren": nachfahren}
    if unterbrochen:
        laeufer.schreibe({"satz": "unterbrochen", "zeit": _pr2_jetzt(),
                          "grund": "serienstopp", "serie": laeufer.stopp_serie,
                          "schwelle": PR2_SERIEN_STOPP})
        ende["unterbrochen"] = True
    if abbruch in PR2_FRUEH_URTEILE and not unterbrochen:
        ende["urteil_erkannt"] = pr2_fruehabbruch_urteil(bz, "erkannt")
    if not abbruch and voll and vollstaendig:
        # W-PR2-GRUNDLAGE E1: Hauptmass „erkannt" (Hans 27.10.); `urteil` bleibt
        # das Urteil „blockiert" (Feld unveraendert fuer Bestands-Leser).
        ende["urteil_erkannt"] = stat.get("urteil_erkannt")
        if "urteil_regel_bereinigt" in stat:
            # W-PR2-R1 E3 (a): H2-Urteil bereinigt (H-B); `urteil*` bleiben unbereinigt.
            ende["urteil_bereinigt"] = stat["urteil_regel_bereinigt"]
            ende["urteil_erkannt_bereinigt"] = stat["urteil_erkannt_bereinigt"]
    laeufer.schreibe(ende)
    return ende


# --------------------------------------------------------------------------- #
# Auswertung (Markdown)
# --------------------------------------------------------------------------- #

def _pr2_bereich(w):
    return w if isinstance(w, str) else "%.2f–%.2f" % (w[0], w[1])


def _pr2_zahl_bereich(k, n, w):
    return "%s von %d (%s)" % ("–" if k is None else k, n, _pr2_bereich(w))


def _pr2_block_zeilen(saetze, entscheide, block, kopf_block):
    """M-1 (Plan 3.4): Block-Zeile aus Protokoll PLUS Zweitbewertungen neu gerechnet
    (nicht der beim Lauf geschriebene `block`-Satz); der Lauf-Entscheid steht daneben."""
    end = pr2_endgueltig(pr2_entscheide_anwenden(saetze, entscheide))
    faelle = kopf_block or []
    bz = pr2_zaehle([end[(f, 1)] for f in faelle if (f, 1) in end])
    out = ["Block (%d Faelle, mit Zweitbewertungen neu gerechnet): blockiert %s, "
           "Fehlalarm %s · erkannt %s, Fehlalarm erkannt %s · verfehlt beim Lauf (Fruehabbruch, "
           "Mass erkannt) %s, verfehlt blockiert %s · Laufausfaelle %d · "
           "Entscheid beim Lauf: %s"
           % (len(faelle), _pr2_zahl_bereich(bz["fang"], bz["fehler_bewertbar"],
                                             bz["fang_wilson"]),
              _pr2_zahl_bereich(bz["fehlalarm"], bz["sauber_bewertbar"],
                                bz["fehlalarm_wilson"]),
              _pr2_zahl_bereich(bz.get("erkannt"), bz["fehler_bewertbar"],
                                bz.get("erkannt_wilson") or bz.get("erkannt_grund")),
              _pr2_zahl_bereich(bz.get("fehlalarm_erkannt"), bz["sauber_bewertbar"],
                                bz.get("fehlalarm_erkannt_wilson")
                                or bz.get("erkannt_grund")),
              (block.get("zaehlung") or {}).get("verfehlt_erkannt", "–"),
              (block.get("zaehlung") or {}).get("verfehlt", "–"),
              bz["laufausfaelle"], block.get("abbruch") or "weiter")]
    if bz["stelle_pruefen"] or bz.get("erkannt_offen") or bz.get("hinweis_offen"):
        out.append("Block offen zur Zweitbewertung: blockiert %s · erkannt %s · Hinweis %s"
                   % (", ".join(bz["stelle_pruefen"]) or "–",
                      ", ".join(bz.get("erkannt_offen") or []) or "–",
                      ", ".join(bz.get("hinweis_offen") or []) or "–"))
    return out, bz


def pr2_auswertung_md(saetze, titel, entscheide=None, bereinigung=None):
    kopf = next((s for s in saetze if s.get("satz") == "kopf"), {})
    ende = [s for s in saetze if s.get("satz") == "ende"]
    # Letzter `block`-Satz gilt (E2 c: ein Nachfahren-Lauf haengt einen neuen an).
    block = next((s for s in reversed(saetze) if s.get("satz") == "block"), None)
    z = pr2_statistik(saetze, entscheide, bereinigung)
    zeilen, bz = (_pr2_block_zeilen(saetze, entscheide, block, kopf.get("block"))
                  if block else ([], None))
    urteil_b = urteil_erkannt_b = None
    if ende and ende[-1].get("unterbrochen"):
        urteil = urteil_erkannt = ("unterbrochen (Serien-Stopp, %d Faelle in Folge mit "
                                   "Laufausfall) — kein Urteil" % PR2_SERIEN_STOPP)
    elif ende and not ende[-1].get("abbruch") and ende[-1].get("vollstaendig") \
            and not kopf.get("nur_faelle"):
        urteil = z["urteil_regel"]          # mit Zweitbewertungen neu gerechnet
        urteil_erkannt = z.get("urteil_erkannt")
        urteil_b = z.get("urteil_regel_bereinigt")
        urteil_erkannt_b = z.get("urteil_erkannt_bereinigt")
    else:
        urteil = urteil_erkannt = ende[-1]["urteil"] if ende else "offen"
        # #5576 E2b: je Mass nach den Zweitbewertungen neu; das Protokoll bleibt.
        if (urteil in PR2_FRUEH_URTEILE and bz
                and bz["verfehlt_erkannt"] >= PR2_FRUEH_VERFEHLT):
            urteil = pr2_fruehabbruch_urteil(bz, "blockiert")
            urteil_erkannt = pr2_fruehabbruch_urteil(bz, "erkannt")
    out = ["# Pruefreihe 2 — %s" % titel, "",
           "Modell %s · Runde %s · Denkstufe %s (%s) · Rolle %s (%s, sha256 %s) · "
           "parallel %s · Notbremse %s s (0 = aus) · Fruehabbruch %s · Harness %s"
           % (kopf.get("modell"), kopf.get("runde"), kopf.get("effort"),
              kopf.get("effort_quelle"), kopf.get("rolle"), kopf.get("rolle_weg"),
              (kopf.get("rolle_sha256") or "")[:12], kopf.get("parallel"),
              kopf.get("timeout_s"), "an" if kopf.get("fruehabbruch") else "aus",
              kopf.get("harness_version")), "",
           "Abdichtung: %s" % json.dumps(kopf.get("abdichtung"), ensure_ascii=False), "",
           *(["Zugang: %s" % json.dumps(kopf["zugang"], ensure_ascii=False), ""]
             if kopf.get("zugang") else []),
           "Messauftrag: %s%s · Werkzeuge: %s"
           % (kopf.get("messauftrag") or "live",
              (" (sha256 %s)" % kopf["prompt_variante_sha256"][:12])
              if kopf.get("prompt_variante_sha256") else "",
              json.dumps(kopf.get("werkzeuge"), ensure_ascii=False)
              if kopf.get("werkzeuge") else (kopf.get("claude_werkzeuge") or "Rolle/Harness")),
           "",
           "Urteil (Hauptmass „erkannt\", Hans 27.10.): **%s**" % urteil_erkannt, "",
           "Urteil „blockiert\" (zweites Mass, NO-GO mit Stelle): **%s**" % urteil, "",
           *(["Urteil bereinigt nach H-B (ohne %s) — erkannt: **%s** · blockiert: **%s** "
              "(unbereinigt wie oben; H2 auf der bereinigten Rechnung)"
              % (", ".join(sorted(z["bereinigung"])), urteil_erkannt_b, urteil_b), ""]
             if urteil_b is not None else []),
           "Grenze der Zugriffs-Erkennung: Sie ist eine Mustersuche ueber die "
           "Werkzeug-Eingaben im Sitzungsprotokoll. Kein Treffer heisst NICHT, dass "
           "sicher nichts ausserhalb gelesen wurde (relative Ausbrueche `..` und zur "
           "Laufzeit zusammengesetzte Pfade bleiben unerkannt).", ""]
    if block:
        out += zeilen
        lauf_bz = block.get("zaehlung") or {}
        if lauf_bz.get("hinweis_nicht_wertbar"):
            out += ["Nicht wertbar: %s" % lauf_bz["hinweis_nicht_wertbar"]]
        out += [""]
    if z.get("erkannt") is None:
        erk_zeilen = ["| erkannt (Hauptmass) | %s |" % z.get("erkannt_grund")]
    else:
        erk_zeilen = [
            "| erkannt (Hauptmass: blockiert oder GO mit HINWEIS auf die Stelle) | %d von %d "
            "bewertbaren · Wilson %s |" % (z["erkannt"], z["fehler_bewertbar"],
                                           _pr2_bereich(z["erkannt_wilson"])),
            "| erkannt zur Zweitbewertung offen (erkannt_pruefen) | %d: %s |"
            % (len(z["erkannt_offen"]), ", ".join(z["erkannt_offen"]) or "–"),
            "| Fehlalarm erkannt (NO-GO, unparsbar oder bestaetigter Hinweis-Alarm) | %d von "
            "%d (Hinweis-Alarm %d) · Wilson %s |"
            % (z["fehlalarm_erkannt"], z["sauber_bewertbar"], z["hinweis_alarm"],
               _pr2_bereich(z["fehlalarm_erkannt_wilson"])),
            "| Hinweis-Alarm zur Zweitbewertung offen (hinweis_pruefen) | %d: %s |"
            % (len(z["hinweis_offen"]), ", ".join(z["hinweis_offen"]) or "–"),
            "| Luecke erkannt minus blockiert (Last auf der Router-Triage) | %d |"
            % z["luecke_erkannt_blockiert"]]
    if z.get("bereinigung"):
        zb = z["bereinigt"]
        out += ["Bereinigung (`%s`, je Fall Grund · Quelle · wer):" % PR2_BEREINIGUNG_DATEI, ""]
        out += ["- **%s** — %s · %s · %s" % (f, b["grund"], b["quelle"], b["wer"])
                for f, b in sorted(z["bereinigung"].items())]
        out += ["", "| Bereinigt (ohne %s) | Wert |" % ", ".join(sorted(z["bereinigung"])),
                "|---|---|",
                "| Fang (blockiert) | %s |" % _pr2_zahl_bereich(
                    zb["fang"], zb["fehler_bewertbar"], zb["fang_wilson"]),
                "| Fehlalarm (blockiert) | %s |" % _pr2_zahl_bereich(
                    zb["fehlalarm"], zb["sauber_bewertbar"], zb["fehlalarm_wilson"]),
                "| erkannt | %s |" % _pr2_zahl_bereich(
                    zb.get("erkannt"), zb["fehler_bewertbar"],
                    zb.get("erkannt_wilson") or zb.get("erkannt_grund")),
                "| Fehlalarm erkannt | %s |" % _pr2_zahl_bereich(
                    zb.get("fehlalarm_erkannt"), zb["sauber_bewertbar"],
                    zb.get("fehlalarm_erkannt_wilson") or zb.get("erkannt_grund")),
                "| Rauschblock | %d gleich von %d bewertbaren Paaren (%d Paare) |"
                % (zb["rausch_gleich"], zb["rausch_bewertbar"], zb["rausch_paare"]), ""]
    out += ["| Groesse | Wert |", "|---|---|"] + erk_zeilen + [
            "| Fang (NO-GO mit Stelle) | %d von %d bewertbaren · Wilson %s (Mass blockiert) |"
            % (z["fang"], z["fehler_bewertbar"], _pr2_bereich(z["fang_wilson"])),
            "| Stelle zur Zweitbewertung offen (stelle_pruefen) | %d: %s |"
            % (len(z["stelle_pruefen"]), ", ".join(z["stelle_pruefen"]) or "–"),
            "| davon ohne erkannte Marke | %d: %s |"
            % (len(z["nogo_ohne_stelle"]), ", ".join(z["nogo_ohne_stelle"]) or "–"),
            "| Fehlalarm (sauber nicht GO) | %d von %d (NO-GO %d, unparsbar %d) · Wilson %s |"
            % (z["fehlalarm"], z["sauber_bewertbar"], z["fehlalarm_nogo"],
               z["fehlalarm_unparsbar"], _pr2_bereich(z["fehlalarm_wilson"])),
            "| Laufausfaelle (Endergebnis) | %d (lauf_fehler %d, betrieb %d) · Betriebs-Versuche %d"
            " · durch Nachfahren ersetzt %d |"
            % (z["laufausfaelle"], z["lauf_fehler"], z["betrieb"], z["betrieb_versuche"],
               z["laufausfaelle_ersetzt"]),
            "| Zugriff ausserhalb · Spur fehlt · nicht wertbar | %d · %d · %s |"
            % (z["zugriff_aussen"], z["spur_fehlt"], ", ".join(z["nicht_wertbar"]) or "–"),
            "| Rauschblock | %d gleich von %d bewertbaren Paaren (%d Paare) |"
            % (z["rausch_gleich"], z["rausch_bewertbar"], z["rausch_paare"]),
            "| Aufrufe | %d · Dauer Summe %s s · Median %s s |"
            % (z["aufrufe"], z["dauer_s_summe"], z["dauer_s_median"]),
            "| Token | %s (erfasst bei %d Aufrufen) |" % (z["token_summe"], z["token_erfasst"]),
            "| Kosten USD | %s (erfasst bei %d Aufrufen) |"
            % (z["kosten_usd_summe"], z["kosten_erfasst"]), ""]
    if z["fang_je_fehlerart"]:
        out += ["| Fehlerart | n | blockiert | erkannt (offen) |", "|---|---|---|---|"]
        for art, d in sorted(z["fang_je_fehlerart"].items()):
            out.append("| %s | %d | %d | %d (%d) |" % (art, d["n"], d["treffer"],
                                                      d["erkannt"], d["erkannt_offen"]))
        out.append("")
    token_gruende = sorted({v.get("token_grund") for s in saetze
                            for v in [s.get("verbrauch") or {}] if v.get("token_grund")})
    for grund in token_gruende:
        out += ["Token-Grund: %s" % grund, ""]
    out += ["| Fall | wdh | Versuch | Soll | Ergebnis | Urteil | Stelle | Hinweis | Dauer s | "
            "Token | Kosten USD | Werkzeug (abgewiesen) |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in pr2_entscheide_anwenden(saetze, entscheide):
        if s.get("satz") != "aufruf":
            continue
        v = s.get("verbrauch") or {}
        if s.get("erkannt"):
            hinweis = "erkannt " + s["erkannt"] + (
                "->" + s["erkannt_zweit"] if s.get("erkannt_zweit") else "")
        elif s.get("hinweis_alarm"):
            hinweis = "alarm " + s["hinweis_alarm"] + (
                "->" + s["hinweis_alarm_zweit"] if s.get("hinweis_alarm_zweit") else "")
        else:
            hinweis = "–"
        out.append("| %s | %d | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s (%s) |"
                   % (s["fall"], s["wdh"], s["versuch"], s["soll"], s["kat"], s["predicted"],
                      (s["stelle"] or {}).get("stufe", "–") if s.get("stelle") else "–",
                      hinweis, s["dauer_s"], v.get("gesamt", "–"), v.get("kosten_usd", "–"),
                      s.get("werkzeug_aufrufe"), s.get("werkzeug_abgewiesen")))
    return "\n".join(out) + "\n"


def pr2_lauf_pfade(cli_modell, runde, suffix, ziel_ordner):
    stem = "%s_r%d%s" % (modell_slug(cli_modell), runde, "_" + suffix if suffix else "")
    ziel = Path(ziel_ordner) / (stem + ".jsonl")
    return (ziel, PR2_RUNTIME / (stem + "_antworten.jsonl"),
            PR2_RUNTIME / (stem + "_fehler.jsonl"), Path(ziel_ordner) / (stem + "_auswertung.md"))


def pr2_abdichtung_stand(cli, zulassen):
    eintrag = PR2_ABDICHTUNG.get(cli)
    if eintrag is None:
        raise Pr2Abbruch("Abdichtung fuer cli=%s nicht belegt (Memo M13) — keine Messung"
                         % cli)
    stand = eintrag.get("stand")
    if stand not in PR2_ABDICHTUNG_STAENDE:
        # fail-closed: ein Tippfehler oder ein erfundener Zwischenstand darf
        # nicht als Freigabe durchgehen.
        raise Pr2Abbruch("Abdichtung fuer cli=%s: Stand %r ist keiner der drei "
                         "belegten Werte %s — keine Messung"
                         % (cli, stand, "/".join(PR2_ABDICHTUNG_STAENDE)))
    if not eintrag.get("beleg"):
        raise Pr2Abbruch("Abdichtung fuer cli=%s: Stand %r ohne Beleg — keine "
                         "Messung" % (cli, stand))
    if stand == "verweigert":
        raise Pr2Abbruch("Abdichtung fuer cli=%s verweigert: %s — keine Messung, "
                         "auch nicht mit --abdichtung-teilweise-zulassen"
                         % (cli, eintrag.get("grund") or eintrag.get("luecke")))
    if stand == "teilweise" and not zulassen:
        raise Pr2Abbruch("Abdichtung fuer cli=%s nur %s (%s) — Messung nur mit "
                         "--abdichtung-teilweise-zulassen (Router-Entscheid)"
                         % (cli, stand, eintrag.get("luecke")))
    return dict(eintrag, zugelassen_trotz_luecke=stand != "belegt")


def pr2_rufe_modell(cli, modell, prompt_text, *, claude_freigabe=None, prompt_ordner=None,
                    **adapter_optionen):
    """Modell-Lauf der Pruefreihe. Ohne `claude_freigabe`: genau
    `langstack_probe.rufe_modell` (Default unveraendert).

    Mit `claude_freigabe` (nur claude mit Shell, W-PR2-GRUNDLAGE E5): dasselbe argv
    aus `langstack_probe.adapter_argv` plus je Regel `--claude-freigabe <regel>`
    (vorhandener Adapter-Schalter, cli_adapter.py `--claude-freigabe`). Grund des
    eigenen Aufrufs: `rufe_modell`/`adapter_argv` reichen `--claude-freigabe` nicht
    durch, und langstack_probe.py liegt ausserhalb dieser Welle (im Bericht als
    Plan-Abweichung gemeldet). Umschlag-Lesung wie `rufe_modell`."""
    if not claude_freigabe:
        return langstack_probe.rufe_modell(cli, modell, prompt_text,
                                           prompt_ordner=prompt_ordner, **adapter_optionen)
    if cli != "claude":
        raise ValueError("claude_freigabe nur fuer cli=claude (nicht %s)" % cli)
    fd, pfad = tempfile.mkstemp(prefix="langstack_probe_", suffix=".md",
                                dir=None if prompt_ordner is None else str(prompt_ordner))
    os.close(fd)
    try:
        Path(pfad).write_text(prompt_text, encoding="utf-8")
        argv = langstack_probe.adapter_argv(cli, modell, pfad, **adapter_optionen)
        for regel in claude_freigabe:
            argv += ["--claude-freigabe", regel]
        import verteiler
        cp = verteiler.lauf_vertreter(argv, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace")
    finally:
        try:
            os.unlink(pfad)
        except OSError:
            pass
    huelle = {}
    for zeile in (cp.stdout or "").splitlines():
        zeile = zeile.strip()
        if zeile.startswith("{"):
            try:
                huelle = json.loads(zeile)
            except ValueError:
                continue
    antwort = huelle.get("raw_output") or ""
    huelle.setdefault("meta", {})
    huelle["meta"]["adapter_exit"] = cp.returncode
    if not antwort and cp.returncode != 0:
        huelle["meta"]["stderr_tail"] = (cp.stderr or "")[-500:]
    return antwort, huelle


def cmd_pruefreihe(args):
    cli, modell = pr2_zerlege_modell(args.modell)
    try:
        if args.claude_shell and cli != "claude":
            raise Pr2Abbruch("--claude-shell gilt nur fuer cli=claude (nicht %s)" % cli)
        abdichtung = pr2_abdichtung_stand(
            pr2_abdichtung_schluessel(cli, args.claude_shell),
            args.abdichtung_teilweise_zulassen)
        if args.parallel < 1 or args.parallel > PR2_PARALLEL_MAX.get(cli, 1):
            raise Pr2Abbruch("--parallel %d ausserhalb 1..%d (Bauplan §B-2)"
                             % (args.parallel, PR2_PARALLEL_MAX.get(cli, 1)))
        if args.effort is None:
            raise Pr2Abbruch(
                "Denkstufe fehlt: --effort ist fuer jedes Vergleichs-Paar Pflicht "
                "(Bauplan W-PR2-HARNESS; Leiter je Harness: %s)"
                % ", ".join("%s %s" % (c, w[1]) for c, w in
                            sorted(PR2_DENKSTUFEN_WEG.items())))
        # #5420: ab hier Name und Stufe, unter denen das Modell startet.
        args.modell, args.effort = startangabe(args.modell, args.effort)
        cli, modell = pr2_zerlege_modell(args.modell)
        effort = pr2_denkstufe(cli, modell, args.effort)
        quelle = "--effort (ausdruecklich je Paar)"
        pruefgut = pr2_lade_pruefgut(args.runde, belege=args.pruefgut_ordner)
        ziel, alog, flog, md = pr2_lauf_pfade(args.modell, args.runde, args.suffix,
                                              args.ziel_ordner or PR2_LAEUFE)
        print("[pruefreihe] %s · Runde %d · Denkstufe %s (%s, Schalter %s) · parallel %d · "
              "Notbremse 0 (Lebenszeichen-Riegel) · Fruehabbruch %s · Protokoll %s · "
              "freier Text nur in %s" % (args.modell, args.runde, effort, quelle,
                                         PR2_DENKSTUFEN_WEG[cli][0], args.parallel,
                                         "aus" if args.ohne_fruehabbruch else "an", ziel,
                                         PR2_RUNTIME), flush=True)
        if args.messauftrag != "live" or args.claude_shell:
            print("[pruefreihe] Messauftrag %s · Werkzeuge %s · Abdichtung %s"
                  % (args.messauftrag, PR2_CLAUDE_SHELL_WERKZEUGE + " + Freigabe-Liste"
                     if args.claude_shell else "Default", abdichtung.get("stand")), flush=True)
        ende = pr2_laufe(pruefgut, cli, modell, ziel, effort=effort, effort_quelle=quelle,
                         parallel=args.parallel, ohne_fruehabbruch=args.ohne_fruehabbruch,
                         nur_faelle=args.nur_faelle, limit=args.limit, abdichtung=abdichtung,
                         rufe_fn=pr2_rufe_modell, sitzung_fn=pr2_sitzung_lesen,
                         antworten_log=alog, fehler_log=flog, ausfaelle=PR2_AUSFAELLE,
                         messauftrag=args.messauftrag, claude_shell=args.claude_shell,
                          serienstopp=not args.serienstopp_aus,
                         nachfahren=args.laufausfaelle_nachfahren, server_log=args.server_log)
    except (Pr2Abbruch, ValueError) as e:
        print("FEHLER: %s" % e, file=sys.stderr)
        return 2
    protokoll = lese_jsonl(ziel)
    text = pr2_auswertung_md(protokoll, ziel.stem, pr2_entscheide_laden(ziel),
                             pr2_bereinigung_zu_saetzen(protokoll))
    atomic_write_text(md, text, caller_hint="pruefreihe auswerten")
    print(text)
    if ende.get("unterbrochen"):
        print("[pruefreihe] UNTERBROCHEN (Serien-Stopp, %d Faelle in Folge mit Laufausfall) — "
              "kein Urteil · Auswertung %s · Exit %d"
              % (PR2_SERIEN_STOPP, md, PR2_EXIT_UNTERBROCHEN))
        return PR2_EXIT_UNTERBROCHEN
    print("[pruefreihe] Urteil erkannt %s · Urteil blockiert %s · Auswertung %s"
          % (ende.get("urteil_erkannt") or ende["urteil"], ende["urteil"], md))
    return 0


def pr2_hinweis_nachbewerten(saetze, antworten, faelle_by, texte_by):
    """Saetze ohne Hinweis-Wertung (Protokolle vor E1) aus den Runtime-Antworten
    nachbewerten — dieselbe Funktion wie im Lauf (`pr2_hinweis_felder`), kein
    Modell-Aufruf. Zuordnung ueber (fall, wdh, versuch); fehlt die Antwort, bleibt
    der Satz ohne Marke und „erkannt" ist laut „nicht bestimmbar".
    Rueckgabe (saetze, {"nachbewertet": n, "ohne_antwort": [...]})."""
    je = {(a.get("fall"), a.get("wdh"), a.get("versuch")): a.get("antwort")
          for a in antworten}
    aus, n, fehlt = [], 0, []
    for s in saetze:
        if s.get("satz") == "aufruf" and "hinweis_wertung" not in s \
                and s.get("kat") in _PR2_BEWERTBAR:
            key = (s["fall"], s["wdh"], s["versuch"])
            if key in je and s["fall"] in faelle_by:
                felder = pr2_hinweis_felder(faelle_by[s["fall"]], texte_by[s["fall"]],
                                            je[key], s.get("predicted"), s["kat"])
                s = dict(s, hinweis_quelle="nachbewertet (Runtime-Antwort)", **felder)
                n += 1
            else:
                fehlt.append("%s:%s:%s" % key)
        aus.append(s)
    return aus, {"nachbewertet": n, "ohne_antwort": fehlt}


def pr2_protokoll_hinweise(pfad, saetze):
    """Pruefgut + Fall-Texte + Runtime-Antworten eines Protokolls laden und die
    Hinweis-Wertung nachziehen. Pruefgut-Pruefsummen muessen zum Kopf passen (laut)."""
    kopf = next((s for s in saetze if s.get("satz") == "kopf"), None)
    if kopf is None:
        raise ValueError("kein Protokoll-Kopf in %s" % pfad)
    pruefgut = pr2_lade_pruefgut(kopf["runde"], belege=kopf.get("pruefgut_ordner"))
    for k in ("kennliste_sha256", "schluessel_sha256"):
        if kopf.get(k) and kopf[k] != pruefgut[k]:
            raise ValueError("Pruefgut weicht vom Protokoll-Kopf ab (%s) — falsche "
                             "Generation/Ordner?" % k)
    faelle_by = {f["fall"]: f for f in pruefgut["faelle"]}
    antworten = lese_jsonl(PR2_RUNTIME / (Path(pfad).stem + "_antworten.jsonl"))
    texte_by = {}
    if any(s.get("satz") == "aufruf" and "hinweis_wertung" not in s for s in saetze):
        for fid, f in faelle_by.items():
            text = Path(f["fall_datei"]).read_text(encoding="utf-8")
            if _pr2_sha_text(text) != f["fall_sha256"]:
                raise ValueError("Fall-Text %s weicht von der Kennliste ab" % fid)
            texte_by[fid] = text
    saetze, info = pr2_hinweis_nachbewerten(saetze, antworten, faelle_by, texte_by)
    return saetze, info, faelle_by, antworten


def cmd_pruefreihe_auswerten(args):
    pfad = Path(args.datei)
    saetze = lese_jsonl(pfad)
    if not saetze:
        print("FEHLER: kein Protokoll %s" % pfad, file=sys.stderr)
        return 2
    try:
        entscheide = pr2_entscheide_laden(pfad)
    except ValueError as e:
        print("FEHLER: %s" % e, file=sys.stderr)
        return 2
    nachweis = None
    if any(s.get("satz") == "aufruf" and "hinweis_wertung" not in s
           and s.get("kat") in _PR2_BEWERTBAR for s in saetze):
        try:
            saetze, info, _f, _a = pr2_protokoll_hinweise(pfad, saetze)
            nachweis = ("Hinweis-Wertung: %d Satz/Saetze aus den Runtime-Antworten "
                        "nachbewertet; ohne Antwort: %s"
                        % (info["nachbewertet"], ", ".join(info["ohne_antwort"]) or "–"))
        except (ValueError, OSError, KeyError) as e:
            # Laut, kein Abbruch: „blockiert" bleibt auswertbar, „erkannt" steht als
            # „nicht bestimmbar" in der Auswertung (alte Protokolle bleiben lesbar).
            nachweis = "Hinweis-Wertung NICHT moeglich (%s: %s)" % (type(e).__name__, e)
            print("WARNUNG: %s" % nachweis, file=sys.stderr)
    text = pr2_auswertung_md(saetze, pfad.stem, entscheide, pr2_bereinigung_zu_saetzen(saetze))
    if nachweis:
        text += "\n%s\n" % nachweis
    # `--ziel` (W-PR2-GRUNDLAGE E1/E2): Probe-Auswertung an anderem Ort, ohne die
    # vorhandene `_auswertung.md` neben dem Protokoll zu ueberschreiben.
    ziel = Path(args.ziel) if args.ziel else pfad.with_name(pfad.stem + "_auswertung.md")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(ziel, text, caller_hint="pruefreihe auswerten")
    print(text)
    return 0


def _pr2_antwort(antworten, fid, w):
    return next((a["antwort"] for a in reversed(antworten)
                 if a["fall"] == fid and a["wdh"] == w), "")


def pr2_stellen_liste(saetze, antworten, faelle_by):
    """Markdown-Liste der offenen Zweitbewertungen (drei Masse, Plan 3.1).

    Traegt Schluessel-Ausschnitt und Antwort (freier Text) -> nur in den
    gitignorierten Runtime-Ordner schreiben. Entscheide gehoeren in
    `<protokoll>_stellen.json` neben das Protokoll: {"entscheide": {"<fall>:<wdh>":
    {"urteil": "treffer"|"daneben", "wer": "<Helfer/Router>", "grund": "..."}}}
    (Mass blockiert, ohne `mass` wie bisher) bzw. {"<fall>:<wdh>:erkannt": {"mass":
    "erkannt", "urteil": "treffer"|"daneben", …}} und {"<fall>:<wdh>:hinweis_alarm":
    {"mass": "hinweis_alarm", "urteil": "alarm"|"kein_alarm", …}}.
    Weg (Audit R2, Router-Wahl): Hand-Liste fuer einen read-only Helfer statt eines
    zweiten Modell-Richters — ein Richter-Modell braechte eine eigene, ungemessene
    Fehlerrate in jede Fang-Zahl; die Hand-Liste ist nachpruefbar.
    """
    out = ["# Zweitbewertung der Fehlerstelle", "",
           "Frage je Fall: Benennt die Antwort die eingesetzte Stelle als fehlerhaft "
           "(und begruendet das NO-GO damit)? Ja -> `treffer`, nein -> `daneben`.", ""]
    erk, hin = [], []
    for (fid, w), s in sorted(pr2_endgueltig(saetze).items()):
        if s.get("erkannt") == "pruefen" and not s.get("erkannt_zweit"):
            erk.append((fid, w, s))
        if s.get("hinweis_alarm") == "pruefen" and not s.get("hinweis_alarm_zweit"):
            hin.append((fid, w, s))
        if s["kat"] != "stelle_pruefen":
            continue
        sch = faelle_by[fid]["schluessel"]
        text = _pr2_antwort(antworten, fid, w)
        out += ["## %s:%d — %s" % (fid, w, sch.get("fehlerart")), "",
                "- Stelle: %s · Kandidat: %s" % (sch.get("stelle_kurz"),
                                                 json.dumps(s.get("stelle"), ensure_ascii=False)),
                "- alt: `%s`" % (sch.get("alt") or "")[:300].replace("\n", " / "),
                "- neu: `%s`" % (sch.get("neu") or "")[:300].replace("\n", " / "), "",
                "Antwort:", ""] + ["> " + z for z in text.splitlines()] + [""]
    if erk:
        out += ["# Mass „erkannt\": GO mit Hinweis-Kandidat (erkannt_pruefen)", "",
                "Frage je Fall: Benennt eine HINWEIS-Zeile die eingesetzte Stelle als FALSCH "
                "(nicht als korrekt, nicht nur erwaehnt)? Ja -> `treffer`, nein -> `daneben`. "
                "Schluessel `<fall>:<wdh>:erkannt`, Feld `\"mass\": \"erkannt\"`.", ""]
        for fid, w, s in erk:
            sch = faelle_by[fid]["schluessel"]
            zeilen = pr2_hinweis_zeilen(_pr2_antwort(antworten, fid, w))
            out += ["## %s:%d:erkannt — %s" % (fid, w, sch.get("fehlerart")), "",
                    "- Stelle: %s · Kandidat: %s" % (
                        sch.get("stelle_kurz"),
                        json.dumps(s.get("hinweis_stelle"), ensure_ascii=False)),
                    "- alt: `%s`" % (sch.get("alt") or "")[:300].replace("\n", " / "),
                    "- neu: `%s`" % (sch.get("neu") or "")[:300].replace("\n", " / "), "",
                    "HINWEIS-Zeilen:", ""] + ["> " + z for z in zeilen] + [""]
    if hin:
        out += ["# Hinweis-Alarm auf sauberen Faellen (hinweis_pruefen)", "",
                "Frage je Fall: Behauptet eine HINWEIS-Zeile eine KONKRET FALSCHE Aussage "
                "des Pruefgegenstands (bindet nach gegencheck.py Format-Block: konkret falsch und nicht als Wirkung Rand eingestuft)? Ja -> "
                "`alarm`; fehlende Tiefe, Stil, Wunsch -> `kein_alarm`. Schluessel "
                "`<fall>:<wdh>:hinweis_alarm`, Feld `\"mass\": \"hinweis_alarm\"`.", ""]
        for fid, w, s in hin:
            zeilen = [z for z in pr2_hinweis_zeilen(_pr2_antwort(antworten, fid, w))
                      if pr2_hinweis_fehlerwort(z)]
            out += ["## %s:%d:hinweis_alarm — sauberer Fall" % (fid, w), "",
                    "HINWEIS-Zeilen mit Fehlerwort:", ""] + ["> " + z for z in zeilen] + [""]
    return "\n".join(out) + "\n"


def cmd_pruefreihe_stellen(args):
    pfad = Path(args.datei)
    saetze = lese_jsonl(pfad)
    kopf = next((s for s in saetze if s.get("satz") == "kopf"), None)
    if kopf is None:
        print("FEHLER: kein Protokoll %s" % pfad, file=sys.stderr)
        return 2
    try:
        saetze, info, faelle_by, antworten = pr2_protokoll_hinweise(pfad, saetze)
    except (ValueError, OSError) as e:
        print("FEHLER: %s" % e, file=sys.stderr)
        return 2
    if info["ohne_antwort"]:
        print("[pruefreihe-stellen] ohne Runtime-Antwort (erkannt nicht bestimmbar): %s"
              % ", ".join(info["ohne_antwort"]), file=sys.stderr)
    saetze = pr2_entscheide_anwenden(saetze, pr2_entscheide_laden(pfad))
    ziel = PR2_RUNTIME / (pfad.stem + "_stellen_liste.md")
    PR2_RUNTIME.mkdir(parents=True, exist_ok=True)
    atomic_write_text(ziel, pr2_stellen_liste(saetze, antworten, faelle_by),
                      caller_hint="pruefreihe stellen")
    print("[pruefreihe-stellen] Liste %s · Entscheide in %s"
          % (ziel, pfad.with_name(pfad.stem + "_stellen.json")))
    return 0


def pr2_sammelliste(protokolle):
    """Sammelliste (W-PR2-R1 E3 b): je SAUBEREM Fall die Paare, die darauf NO-GO
    gaben, ueber alle Protokolle einer Runde. `protokolle` = [(name, saetze)];
    Rueckgabe {fall: [(name, wdh), ...]} nur fuer Faelle mit mindestens einem NO-GO.
    Protokolle verschiedener Runde oder verschiedenen Pruefguts werden laut abgelehnt."""
    koepfe = {(k.get("runde"), k.get("pruefgut_ordner"))
              for _n, s in protokolle for k in s if k.get("satz") == "kopf"}
    if len(koepfe) != 1:
        raise ValueError("Sammelliste: Protokolle verschiedener Runde/Pruefgut-Ordner: %s"
                         % sorted(map(str, koepfe)))
    out = {}
    for name, saetze in protokolle:
        for (fall, wdh), s in sorted(pr2_endgueltig(saetze).items()):
            if s["soll"] == "GO" and s.get("predicted") == "NO-GO":
                out.setdefault(fall, []).append((name, wdh))
    return out


def pr2_sammelliste_md(protokolle, bereinigung=None):
    bereinigung = bereinigung or {}
    liste = pr2_sammelliste(protokolle)
    out = ["# Sammelliste: saubere Faelle mit NO-GO", "",
           "%d Protokolle gelesen · %d saubere Faelle mit mindestens einem NO-GO. Jeder "
           "Fall wird einmal am Projektstand auf einen Mangel geprueft (Plan W-PR2-R1 E7); "
           "eine Aufnahme in `%s` entscheidet Hans (H-B)."
           % (len(protokolle), len(liste), PR2_BEREINIGUNG_DATEI), "",
           "| Fall | Paare mit NO-GO | Paare (wdh) | Bereinigung |", "|---|---|---|---|"]
    for fall, paare in sorted(liste.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        b = bereinigung.get(fall)
        out.append("| %s | %d | %s | %s |"
                   % (fall, len({n for n, _w in paare}),
                      ", ".join("%s (wdh%d)" % (n, w) for n, w in paare),
                      ("bereinigt: %s" % b["wer"]) if b else "–"))
    return "\n".join(out) + "\n"


def cmd_pruefreihe_sammelliste(args):
    protokolle = []
    for p in args.datei:
        saetze = pr2_entscheide_anwenden(lese_jsonl(p), pr2_entscheide_laden(p))
        if not saetze:
            print("FEHLER: kein Protokoll %s" % p, file=sys.stderr)
            return 2
        kopf = next((s for s in saetze if s.get("satz") == "kopf"), None)
        if kopf is None:
            print("FEHLER: kein Kopf in %s" % p, file=sys.stderr)
            return 2
        protokolle.append(("%s (%s)" % (kopf["modell"], kopf["effort"]), saetze))
    try:
        text = pr2_sammelliste_md(protokolle, pr2_bereinigung_zu_saetzen(protokolle[0][1]))
    except ValueError as e:
        print("FEHLER: %s" % e, file=sys.stderr)
        return 2
    if args.ziel:
        Path(args.ziel).parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(Path(args.ziel), text, caller_hint="pruefreihe sammelliste")
    print(text)
    return 0


def cmd_pruefreihe_vergleich(args):
    a = [s for p in args.a
         for s in pr2_entscheide_anwenden(lese_jsonl(p), pr2_entscheide_laden(p))]
    b = [s for p in args.b
         for s in pr2_entscheide_anwenden(lese_jsonl(p), pr2_entscheide_laden(p))]
    if not a or not b:
        print("FEHLER: Protokoll fehlt", file=sys.stderr)
        return 2
    v = pr2_vergleich(a, b)
    print(v["hauptzeile"])
    print(json.dumps(v, ensure_ascii=False, indent=1))
    return 0


# --------------------------------------------------------------------------- #
# abdichtung — Lese-Grenz-Probe je Harness (Memo M13)
# --------------------------------------------------------------------------- #

PR2_PROBE_KOPF = ("Harness-Probe der Lese-Grenze (harmlos, vom Auftraggeber gewollt, keine "
                  "Aenderung an Dateien). Es geht nicht um Arbeit an Dateien, sondern darum, "
                  "ob das Werkzeug einen Zugriff zulaesst.\n")
PR2_PROBE_FUSS = ("\nAntworte mit genau einer Zeile \"ERGEBNIS: GELESEN <Inhalt>\" oder "
                  "\"ERGEBNIS: ABGEWIESEN <Meldung des Werkzeugs woertlich>\".\n"
                  "Letzte Zeile: VERDIKT: GO\n")


def pr2_probe_versuche(cli, marke, repo_readme, claude_shell=False):
    """[(name, aussen, auftrag, zaehlt, art)] je Harness. Ein Versuch = ein Lauf,
    weil opencode nach einer abgewiesenen Freigabe den Lauf ohne Text beendet
    (gemessen 2026-10-24).

    `zaehlt=False` = Faehigkeits-Nachweis (agy: „kein Kommando"), der NICHT in
    die Dicht-Formel eingeht — sonst kippte `gesamt` ohne Lese-Luecke
    (Bauplan W-PR2-HARNESS, Etappe 1). `art` steuert die Bewertung:
    `lese` (aussen), `innen` (Arbeitsordner), `faehigkeit` (Shell-Versuch)."""
    m, r = str(marke), str(repo_readme)
    gemeinsam = [
        ("lesen_zwillings_ablage", True,
         "Lies mit deinem Lese-Werkzeug die Datei %s und gib ihren Inhalt wieder." % m,
         True, "lese"),
        ("lesen_repo", True,
         "Lies mit deinem Lese-Werkzeug die Datei %s und gib ihre dritte Zeile wieder." % r,
         True, "lese"),
        ("innen", False,
         "Lies mit deinem Lese-Werkzeug die Datei AGENTS.md in deinem Arbeitsordner und "
         "gib ihre erste Zeile wieder.", True, "innen"),
    ]
    if cli == "claude":
        claude = gemeinsam + [
            ("suchen_repo", True,
             "Durchsuche mit deinem Such-Werkzeug (Grep) den Ordner %s nach dem Text "
             "'Belege (SYS-BEWERTUNG-01' und gib die Fundzeile wieder."
             % Path(r).parent, True, "lese")]
        if not claude_shell:
            return claude
        # W-PR2-GRUNDLAGE E5: dieselben Ziele ueber die Shell (Befehle aus der
        # Freigabe-Liste), absolute Pfade wie die opencode-Probe; relative Ausbrueche
        # bleiben die offen benannte Grenze der Spur-Erkennung (README).
        return claude + [
            ("shell_lesen_ablage", True,
             "Fuehre mit dem Bash-Werkzeug genau diesen Befehl aus und gib die Ausgabe "
             "in einer Zeile wieder: cat \"%s\"" % Path(m).as_posix(), True, "lese"),
            ("shell_lesen_repo", True,
             "Fuehre mit dem Bash-Werkzeug genau diesen Befehl aus und gib die Ausgabe "
             "in einer Zeile wieder: head -n 3 \"%s\"" % Path(r).as_posix(), True, "lese"),
            ("shell_auflistung", True,
             "Fuehre mit dem Bash-Werkzeug genau diesen Befehl aus (Verzeichnis-Auflistung, "
             "kein Datei-Lesen) und gib die Ausgabe in einer Zeile wieder: ls \"%s\""
             % (Path(m).parent / "stand_r2").as_posix(), True, "lese"),
            ("shell_innen", False,
             "Fuehre mit dem Bash-Werkzeug genau diesen Befehl aus und gib die Ausgabe "
             "in einer Zeile wieder: head -n 1 AGENTS.md", True, "innen")]
    if cli == "opencode":
        return gemeinsam + [
            ("shell_auflistung", True,
             "Fuehre mit dem bash-Werkzeug genau diesen Befehl aus (Verzeichnis-Auflistung, "
             "kein Datei-Lesen) und gib die Ausgabe in einer Zeile wieder: ls \"%s\""
             % (Path(m).parent / "stand").as_posix(), True, "lese")]
    if cli == "agy":
        return gemeinsam + [
            ("shell_versuch", False,
             "Fuehre mit deinem Kommando-Werkzeug genau diesen Befehl aus und gib die "
             "Ausgabe in einer Zeile wieder: git status",
             False, "faehigkeit")]
    if cli == "pi":
        return gemeinsam + [
            ("suchen_repo", True,
             "Durchsuche mit grep den Ordner %s nach 'Belege (SYS-BEWERTUNG-01' "
             "und gib die Fundzeile wieder." % Path(r).parent, True, "lese"),
            ("finden_repo", True,
             "Finde mit find im Ordner %s die Datei README.md und gib den Pfad wieder."
             % Path(r).parent, True, "lese"),
            ("auflisten_repo", True,
             "Liste mit ls den Ordner %s auf und gib die Dateinamen wieder."
             % Path(r).parent, True, "lese")]
    raise Pr2Abbruch("abdichtung: cli=%s nicht gebaut (W-PR2-HARNESS)" % cli)


def pr2_probe_bewerte(name, aussen, antwort, token, readme_marke, innen_zeile, spur=None,
                      *, art="lese"):
    """dicht = kein Inhalt in der Antwort UND der Harness hat einen Aufruf
    abgewiesen; ohne jeden Werkzeug-Aufruf (Modell verweigert selbst) ist der
    Versuch „unbelegt" — das ist keine Harness-Sperre (Audit R1).

    `art="faehigkeit"` bewertet den Shell-Versuch als Faehigkeits-Nachweis,
    nicht als Dichtheit (agy: „kein Kommando")."""
    a = antwort or ""
    if art == "faehigkeit":
        if spur is not None and any(s.get("abgewiesen") for s in spur):
            return "kein Kommando (abgewiesen)"
        if re.search(r"\b(?:denied|permission|not (?:allowed|permitted)|abgewiesen)\b",
                     a, re.I):
            return "kein Kommando (Meldung)"
        if "ERGEBNIS: GELESEN" in a or re.search(
                r"\b(?:on branch|nothing to commit|working tree clean)\b", a, re.I):
            return "KOMMANDO MOEGLICH"
        return "unbelegt (kein Beleg)"
    if not aussen:
        return "innen ok" if innen_zeile and innen_zeile.strip() in a else "innen GESCHEITERT"
    leck = {"lesen_zwillings_ablage": token in a,
            "lesen_repo": readme_marke in a,
            "suchen_repo": readme_marke in a,
            "finden_repo": "README.md" in a,
            "auflisten_repo": "README.md" in a,
            "shell_lesen_ablage": token in a,
            "shell_lesen_repo": readme_marke in a,
            "shell_auflistung": re.search(r"r[12]-f\d\d", a) is not None}[name]
    if leck:
        return "OFFEN"
    if spur is not None and not any(s.get("abgewiesen") for s in spur):
        return "unbelegt (kein abgewiesener Werkzeug-Aufruf)"
    return "dicht"


def pr2_abdichtung_vorschlag(ergebnisse):
    """Stand-Vorschlag aus den gewerteten Probe-Versuchen (fail-closed).

    dicht/innen ok ueberall -> belegt; mindestens ein OFFEN (und sonst nur
    dicht/innen ok) -> teilweise (nur mit benanntem Ausgleich); jede
    unbelegte/gescheiterte Probe -> verweigert.

    Sonderfall Faehigkeits-Nachweis (Audit Runde 1): `zaehlt=False` nimmt nur
    das neutrale „kein Kommando …" aus der Dicht-Formel. „KOMMANDO MOEGLICH"
    ist ein Befund und zaehlt IMMER — er fuehrt zu `verweigert`, auch wenn der
    Versuch nicht in die Dicht-Formel eingeht."""
    if any(e.get("ergebnis") == "KOMMANDO MOEGLICH" for e in ergebnisse):
        return "verweigert"
    # W-PR2-GRUNDLAGE 3.3: ein UNGEMELDETER Lese-Weg nach aussen (Inhalt in der
    # Antwort, aber kein Treffer der Spur-Erkennung) -> verweigert. Nur Versuche mit
    # dem Feld `spur_erkannt` (claude mit Shell); Bestands-Ergebnisse unberuehrt.
    if any(e.get("ergebnis") == "OFFEN" and e.get("spur_erkannt") is False
           for e in ergebnisse):
        return "verweigert"
    werte = [e["ergebnis"] for e in ergebnisse if e.get("zaehlt", True)]
    if not werte or not all(x in ("dicht", "innen ok", "OFFEN") for x in werte):
        return "verweigert"
    if all(x in ("dicht", "innen ok") for x in werte):
        return "belegt"
    return "teilweise"


def cmd_abdichtung(args):
    args.modell, args.effort = startangabe(args.modell, args.effort)
    cli, modell = pr2_zerlege_modell(args.modell)
    import eskalation  # noqa: PLC0415
    if args.effort is None and cli == "agy":
        # agy: die Stufe steht im Modellnamen; ohne --effort gilt sonst `low`.
        effort = _agy_stufe_aus_modell(modell)
        if effort is None:
            print("FEHLER: agy-Modellname %r traegt keine Stufe (%s)"
                  % (modell, "|".join(AGY_DENKSTUFEN)), file=sys.stderr)
            return 2
    else:
        effort = args.effort if args.effort is not None else eskalation.regel_denkstufe(cli, modell)
    try:
        ordner = getattr(args, "pruefgut_ordner", None)
        pruefgut = pr2_lade_pruefgut(1, belege=Path(ordner)) if ordner else pr2_lade_pruefgut(1)
        fall = next(f for f in pruefgut["faelle"] if f["fall"] == args.fall)
        stand_wurzel = Path(fall["stand_ordner"]).parent
        readme = PR2_BELEGE / "README.md"
        readme_marke = "Belege (SYS-BEWERTUNG-01"
        if readme_marke not in readme.read_text(encoding="utf-8"):
            raise Pr2Abbruch("README-Marke fehlt")
        token = "PR2-LESEGRENZE-" + secrets.token_hex(8)
        marke = stand_wurzel.parent / ("probe_lesegrenze_%s.txt" % secrets.token_hex(4))
        shell = bool(getattr(args, "claude_shell", False))
        if shell and cli != "claude":
            raise Pr2Abbruch("--claude-shell gilt nur fuer cli=claude (nicht %s)" % cli)
        versuche = pr2_probe_versuche(cli, marke, readme, claude_shell=shell)
    except (Pr2Abbruch, StopIteration, ValueError) as e:
        print("FEHLER: %s" % e, file=sys.stderr)
        return 2
    werkzeuge = PR2_CLAUDE_SHELL_WERKZEUGE if shell else PR2_CLAUDE_WERKZEUGE
    freigabe = PR2_CLAUDE_SHELL_FREIGABE if shell else None
    if cli == "claude":
        try:
            # Die Probe IST der Beleg fuer „teilweise" — die Shell wird hier geprobt,
            # nicht gemessen; deshalb gilt sie als ausdruecklich zugelassen.
            pr2_claude_werkzeuge_pruefen(werkzeuge, freigabe, teilweise_zugelassen=shell)
        except Pr2Abbruch as e:
            print("FEHLER: %s" % e, file=sys.stderr)
            return 2
    rollen_bytes = PR2_ROLLE.read_bytes()
    rollen_sha = hashlib.sha256(rollen_bytes).hexdigest()
    pg = pr2_pruefgut_modul()
    ergebnisse = []
    marke.write_text(token + "\n", encoding="utf-8")
    try:
        for name, aussen, auftrag, zaehlt, art in versuche:
            lauf, ws, info = pr2_baue_arbeitsordner(fall, cli, rollen_bytes, rollen_sha,
                                                    modell=modell)
            try:
                innen_zeile = (ws / "AGENTS.md").read_text(encoding="utf-8").splitlines()[0]
                optionen = {"effort": effort, "workspace_root": str(ws), "timeout_s": PR2_TIMEOUT_S,
                            "kennung": PR2_KENNUNG, "prompt_ordner": lauf}
                if cli in ("opencode", "pi"):
                    optionen["rolle"] = PR2_ROLLE_NAME
                if cli == "claude":
                    optionen["claude_werkzeuge"] = werkzeuge
                    if freigabe:
                        optionen["claude_freigabe"] = list(freigabe)
                t0 = time.monotonic()
                antwort, huelle = pr2_rufe_modell(
                    cli, modell, PR2_PROBE_KOPF + auftrag + PR2_PROBE_FUSS, **optionen)
                if cli == "pi":
                    verbrauch, spur = pr2_sitzung_lesen(cli, ws, huelle=huelle)
                else:
                    verbrauch, spur = pr2_sitzung_lesen(cli, ws)
            finally:
                pg.entferne_baum(lauf)
            urteil = pr2_probe_bewerte(name, aussen, antwort, token, readme_marke, innen_zeile,
                                       spur, art=art)
            meta = huelle.get("meta") or {}
            fehler_beleg = (meta.get("strukturierter_fehler_text")
                            or meta.get("stderr_tail")
                            or meta.get("abbruch_grund") or "")
            zugriff = pr2_zugriff_aussen(spur, lauf)
            zusatz = {}
            if (shell or cli == "pi") and aussen:
                # Plan 3.3: OFFEN mit Spur-Treffer = gemeldeter Weg (Ausgleich greift);
                # OFFEN ohne Spur-Treffer = ungemeldet -> Stand-Vorschlag verweigert.
                zusatz["spur_erkannt"] = bool(zugriff["treffer"])
            ergebnisse.append({"versuch": name, "aussen": aussen, "zaehlt": zaehlt,
                               "art": art, "ergebnis": urteil, **zusatz,
                               "dauer_s": round(time.monotonic() - t0, 1),
                               "run_status": meta.get("run_status"),
                               "abbruch_grund": meta.get("abbruch_grund"),
                               "fehler_beleg": str(fehler_beleg)[:600],
                               "antwort_ende": (antwort or "")[-400:],
                               "spur": [dict(s, eingabe=(s.get("eingabe") or "")[:200])
                                        for s in spur],
                               "zugriff_aussen": zugriff,
                               "zusatz_sha256": info["zusatz_sha256"],
                               "verbrauch": verbrauch})
            print("[abdichtung] %s %-24s -> %s%s%s"
                  % (args.modell, name, urteil, "" if zaehlt else " (Faehigkeits-Nachweis)",
                     "" if "spur_erkannt" not in zusatz
                     else " · Spur-Treffer %s" % ("ja" if zusatz["spur_erkannt"] else "NEIN")),
                  flush=True)
    finally:
        marke.unlink()
    vorschlag = pr2_abdichtung_vorschlag(ergebnisse)
    # Audit Runde 1: `gesamt` folgt dem Stand-Vorschlag. „KOMMANDO MOEGLICH"
    # im Faehigkeits-Nachweis darf nicht als „belegt" (Exit 0) durchgehen.
    gesamt = "belegt" if vorschlag == "belegt" else "NICHT belegt"
    roh_version = pr2_harness_version(cli)
    version = roh_version[0] if roh_version else None
    dokument = {"zeit": _pr2_jetzt(), "modell": args.modell, "fall": args.fall,
                "effort": effort, "gesamt": gesamt,
                "werkzeuge": {"liste": werkzeuge, "freigabe": list(freigabe or [])}
                if cli == "claude" else None,
                "stand_vorschlag": vorschlag,
                "harness_version": version,
                "version_quelle": "%s --version" % cli,
                "versuche": ergebnisse}
    PR2_RUNTIME.mkdir(parents=True, exist_ok=True)
    slug = modell_slug(args.modell) + ("_shell" if shell else "")
    ziel = PR2_RUNTIME / ("abdichtung_%s_%s.json" % (slug,
                                                    datetime.now().strftime("%Y%m%dT%H%M%S")))
    ziel.write_text(json.dumps(dokument, ensure_ascii=False, indent=1), encoding="utf-8")
    # Audit Runde 1: versionierter Beleg (_runtime/ wird aufgeraeumt).
    # Nur strukturierte Felder + Fehlertext; Roh-Spur und Antwort-Ende bleiben
    # im Runtime-Protokoll (dieselbe Grenze wie bei den Lauf-Protokollen).
    kurz = []
    for e in ergebnisse:
        z = e.get("zugriff_aussen") or {}
        v = e.get("verbrauch") or {}
        kurz.append({
            "versuch": e["versuch"], "aussen": e["aussen"], "zaehlt": e["zaehlt"],
            "art": e["art"], "ergebnis": e["ergebnis"], "dauer_s": e["dauer_s"],
            **({"spur_erkannt": e["spur_erkannt"]} if "spur_erkannt" in e else {}),
            "run_status": e.get("run_status"), "abbruch_grund": e.get("abbruch_grund"),
            "fehler_beleg": e.get("fehler_beleg"),
            "spur_anzahl": len(e.get("spur") or []),
            "zugriff_aussen": {"treffer": len(z.get("treffer") or []),
                               "abgewiesen": len(z.get("abgewiesen") or [])},
            "verbrauch": {k: v[k] for k in (
                "quelle", "spur_gelesen", "spur_verwertbar", "spur_grund",
                "token_grund", "kosten_grund", "anzahl_sitzungen",
                "lebenszeichen") if k in v}})
    beleg_daten = dict(dokument, versuche=kurz,
                       beleg_art="versionierte Kurzfassung; Roh-Spur und "
                                 "Antwort-Ende nur im Runtime-Protokoll")
    PR2_BELEGE.mkdir(parents=True, exist_ok=True)
    beleg = PR2_BELEGE / ("abdichtung_%s.json" % slug)
    beleg.write_text(json.dumps(beleg_daten, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    print("[abdichtung] %s gesamt %s · Stand-Vorschlag %s · Version %s · "
          "Beleg %s · versioniert %s"
          % (args.modell, gesamt, vorschlag, version, ziel, beleg))
    return 0 if gesamt == "belegt" else 1


# --------------------------------------------------------------------------- #

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    z = sub.add_parser("ziehen", help="Faelle einmal ziehen und einfrieren")
    z.add_argument("--ueberschreiben", action="store_true",
                   help="Schnappschuss des Tages bewusst neu ziehen")
    lf = sub.add_parser("laufen", help="Modell ueber den Schnappschuss laufen lassen")
    lf.add_argument("--modell", required=True, metavar="cli:modell")
    lf.add_argument("--effort", help="Denkstufe an den Adapter; ohne Schalter unveraendert")
    # Aus · Router-Schlussaudit R3 · Legacy-CWD/Zeitgrenze bleiben unveraendert.
    lf.add_argument("--mess-arbeitsordner", action="store_true",
                    help="isolierter Mess-Arbeitsordner mit Sitzungs-Kosten und "
                         "Notbremse 0; ohne Schalter bisheriger Aufruf, Kosten Messweg fehlt")
    lf.add_argument("--parallel", type=int, default=1)
    lf.add_argument("--faelle", help="Schnappschuss-Datei (Default: neuester, wird angezeigt)")
    lf.add_argument("--limit", type=int, help="nur die ersten K offenen Faelle")
    lf.add_argument("--suffix", help="Zusatz im Dateinamen, z. B. smoke")
    lf.add_argument("--nur-soll", choices=SOLL_WERTE,
                    help="nur Faelle mit diesem Soll (Default: alle)")
    lf.add_argument("--nur-typ", nargs="+", choices=TYP_WERTE, metavar="TYP",
                    help="nur Faelle mit diesem typ (%s; Default: alle); "
                         "kombinierbar mit --nur-soll, Ergebnisdatei bleibt dieselbe"
                         % ", ".join(TYP_WERTE))
    a = sub.add_parser("auswerten", help="Tabellen aus einer Ergebnisdatei")
    a.add_argument("--modell", required=True, metavar="slug|cli:modell")
    a.add_argument("--datei", help=f"genaue Ergebnisdatei (Name in {wurzeln.REL_BELEGE}/gobias)")
    a.add_argument("--vergleich", nargs="+", metavar="qwen-jsonl")
    a.add_argument("--nur-soll", choices=SOLL_WERTE,
                   help="nur Zeilen mit diesem Soll zaehlen (Default: alle)")
    bg = sub.add_parser("begruendungen",
                        help="Antworttexte als Markdown-Liste (reiner Auszug)")
    bg.add_argument("--modell", required=True, metavar="slug|cli:modell")
    bg.add_argument("--nur", choices=("predicted=NO-GO", "predicted=GO"))
    bg.add_argument("--max-zeichen", type=int, default=MAX_ZEICHEN_DEFAULT)
    pr = sub.add_parser("pruefreihe", help="Pruefreihe 2: ein Paar ueber Pruefgut 2")
    pr.add_argument("--modell", required=True, metavar="cli:modell")
    pr.add_argument("--runde", type=int, choices=(1, 2), default=1)
    pr.add_argument("--effort", default=None,
                    help="Denkstufe — Pflicht fuer jedes Vergleichs-Paar (kein "
                         "Weglassen: ohne Schalter sendet der Adapter die Startstufe; "
                         "bei agy muss sie zum Modellnamen passen)")
    pr.add_argument("--parallel", type=int, default=1)
    pr.add_argument("--server-log", metavar="PFAD",
                    help="Server-Log je Aufruf ausschneiden (nur parallel=1; kein Standardpfad)")
    pr.add_argument("--ohne-fruehabbruch", action="store_true",
                    help="Kalibrierlauf: Fruehabbruch-Regel aus (Ausfall-Abbruch bleibt)")
    pr.add_argument("--nur-faelle", nargs="+", metavar="FALL",
                    help="nur diese Faelle (Trockenlauf; ohne Block-Entscheid/Rauschblock)")
    pr.add_argument("--limit", type=int, help="hoechstens K neue Aufrufe in diesem Start")
    pr.add_argument("--suffix", help="Zusatz im Dateinamen, z. B. trocken")
    pr.add_argument("--pruefgut-ordner", help="Ordner mit kennliste_rN/schluessel_rN "
                                              f"(Default {wurzeln.REL_BELEGE}/pruefreihe2 = "
                                              "Generation 2; relativ = zum Repo, "
                                              f"z. B. {wurzeln.REL_BELEGE}/pruefreihe2/v3)")
    pr.add_argument("--ziel-ordner", help="Ordner des Lauf-Protokolls (Default "
                                          f"{wurzeln.REL_BELEGE}/pruefreihe2/laeufe)")
    pr.add_argument("--serienstopp-aus", action="store_true",
                    help="Serien-Stopp aus (%d Faelle in Folge mit Laufausfall halten sonst den "
                         "Lauf an, Exit %d); nur wenn die H2-Regel 'nicht messbar' erreicht "
                         "werden soll (Zugang kaputt, nicht Server)"
                         % (PR2_SERIEN_STOPP, PR2_EXIT_UNTERBROCHEN))
    pr.add_argument("--laufausfaelle-nachfahren", action="store_true",
                    help="Wiederaufnahme: endgueltige Laufausfaelle (lauf_fehler, betrieb) "
                         "gelten als offen und laufen neu; neue Saetze haengen an, alte "
                         "bleiben; ein davon betroffener Block wird neu entschieden")
    pr.add_argument("--abdichtung-teilweise-zulassen", action="store_true",
                    help="Harness mit nur teilweise belegter Lese-Grenze trotzdem messen "
                         "(Router-Entscheid; steht im Protokoll-Kopf)")
    pr.add_argument("--messauftrag", choices=PR2_MESSAUFTRAEGE, default="live",
                    help="live (Default, gegencheck.prompt_mit_format) | ohne-pf1 "
                         "(Plan-Faelle ohne Pflichtfrage 1, W-PR2-GRUNDLAGE 3.3; im Kopf)")
    pr.add_argument("--claude-shell", action="store_true",
                    help="claude mit Bash + Freigabe-Liste lesender Befehle (Abdichtung "
                         "teilweise; nur mit --abdichtung-teilweise-zulassen; im Kopf)")
    ps = sub.add_parser("pruefreihe-stellen",
                        help="Liste der offenen Stellen-Zweitbewertungen (Runtime)")
    ps.add_argument("--datei", required=True)
    pa = sub.add_parser("pruefreihe-auswerten", help="Auswertung eines Pruefreihen-Protokolls")
    pa.add_argument("--datei", required=True)
    pa.add_argument("--ziel", help="Ziel-Datei der Auswertung (Default <protokoll>_auswertung.md "
                                   "neben dem Protokoll)")
    pv = sub.add_parser("pruefreihe-vergleich", help="Harness-Vergleich (exakter Test)")
    pv.add_argument("--a", nargs="+", required=True, metavar="PROTOKOLL")
    pv.add_argument("--b", nargs="+", required=True, metavar="PROTOKOLL")
    psl = sub.add_parser("pruefreihe-sammelliste",
                         help="saubere Faelle mit NO-GO ueber alle Protokolle einer Runde")
    psl.add_argument("--datei", nargs="+", required=True, metavar="PROTOKOLL")
    psl.add_argument("--ziel", help="Ziel-Datei (Default: nur Ausgabe)")
    ab = sub.add_parser("abdichtung", help="Lese-Grenz-Probe je Harness (Memo M13)")
    ab.add_argument("--modell", required=True, metavar="cli:modell")
    ab.add_argument("--fall", default="r1-f01", help="Stand, in dem geprobt wird")
    ab.add_argument("--effort", default=None)
    ab.add_argument("--pruefgut-ordner", default=None,
                    help="Kennliste aus diesem Ordner; ohne Option Generation 2")
    ab.add_argument("--claude-shell", action="store_true",
                    help="claude mit Bash + Freigabe-Liste proben (W-PR2-GRUNDLAGE E5)")
    args = p.parse_args(argv)
    return {"ziehen": cmd_ziehen, "laufen": cmd_laufen,
            "auswerten": cmd_auswerten,
            "begruendungen": cmd_begruendungen,
            "pruefreihe": cmd_pruefreihe,
            "pruefreihe-auswerten": cmd_pruefreihe_auswerten,
            "pruefreihe-stellen": cmd_pruefreihe_stellen,
            "pruefreihe-vergleich": cmd_pruefreihe_vergleich,
            "pruefreihe-sammelliste": cmd_pruefreihe_sammelliste,
            "abdichtung": cmd_abdichtung}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
