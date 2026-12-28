#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""regeln_index — Gedächtnis-Index aus den Regel-Dateien ERZEUGEN statt pflegen.

SYS-NEUTRAL-REST Teil B (B3). Das Problem, das dieses Skript loest:

    `regeln/MEMORY.md` ist der Index ueber das Projekt-Gedaechtnis. Er wurde
    bisher VON HAND fortgeschrieben — und zwar von jedem Set in seinem eigenen
    Worktree. Damit zogen sechs Sets an derselben Zeile; die Kopien liefen
    messbar auseinander (27023 vs. 26871 Bytes am 2026-07-30).

    Die Loesung hat zwei Haelften. Die eine ist eine NAMENSREGEL (eine neue
    Erkenntnis wird eine eigene Datei mit kollisionsfreiem Namen — steht im
    Index-Kopf und in `AGENTS.md`). Die andere ist dieses Skript: die
    Index-ZEILE wird aus der Regel-Datei selbst ABGELEITET, nicht von Hand
    getippt. Quelle ist der Frontmatter-Kopf (`name:` + `description:`).

STAND SEIT W-RK-3 (SYS-REGELKARTE-01): Alle Dateien in `regeln/` tragen einen Kopf
    (W-RK-2). `erzeugen` schreibt die Eintrags-Liste daher GANZ NEU aus den Koepfen;
    Kopf-Prosa davor und Archiv-Block dahinter bleiben unangetastet. Es gibt keine
    von Hand geschriebenen Listenzeilen mehr. (Frueher fuegte `sync` nur an, weil 31
    Dateien keinen Kopf trugen und ihre Hand-Zeilen sonst verloren gegangen waeren.)

Verben:
    check     Nur lesen, nichts schreiben. Meldet fuenf Sorten Befund:
              (a) Datei mit Kopf, aber nicht im Index      -> `erzeugen` traegt sie ein
              (b) Index-Zeile ohne zugehoerige Datei       -> `erzeugen` entfernt sie
              (c) Datei ohne Kopf                          -> Kopf nachtragen
              (d) Kopf weicht von der festen Form ab        -> Kopf korrigieren
              (e) Ort/Dateiname: Regel nicht im Ordner ihrer ersten Lage, doppelter Dateiname
                  (W-RK-5; gesucht wird rekursiv unter regeln/, ohne `_archive`- und `_wegweiser`-Ordner)
    erzeugen  Schreibt aus den Koepfen: die Eintrags-Liste von regeln/MEMORY.md, je Lage
              einen Wegweiser (regeln/_wegweiser/), Hans' Uebersicht
              (docs/referenz/REFERENZ_Regelkarte-Uebersicht.md) und den Schluessel
              `situationen` von scripts/regeln_lookup.json (alle anderen Schluessel der
              Tabelle bleiben unveraendert). Zweiter Lauf aendert nichts.
    sync      Alias von `erzeugen` mit den Standard-Zielen.
    ordnen    Legt Regeln per `git mv` in `regeln/<ordner der ersten Lage>/` (Werkzeug-Papiere mit
              `--werkzeug-papiere` in `regeln/<art>/`) und zieht die Verweise nach, eingehende wie
              ausgehende. `--lage <ordner>` raeumt einzelne Lagen ein; ohne `--ausfuehren` nur
              Vorschau. Siehe Abschnitt "ordnen" weiter unten.
    lookup    Nachschlagen: welche Regel-Volltexte gehoeren zu welcher Situation
              (`--situation` / `--list`) und zeigt die Tabelle noch auf Dateien,
              die es gibt und die nicht selbst "ueberholt" sagen (`--check`)?
              Nur lesen. Siehe Abschnitt "lookup" weiter unten.

Exit-Codes (fuer alle Verben gleich bedeutend):
    0  sauber / erledigt
    1  Befunde vorhanden (`check` und `lookup --check`; Melder, kein Tor)
    2  FATAL — Index nicht eindeutig lesbar oder fremd geaendert; NICHTS
       geschrieben. Bewusst von 1 getrennt, damit ein aufrufender Ablauf
       "es gibt Befunde" von "der Index ist kaputt" unterscheiden kann.

Der Sitzungs-Bericht ruft hoechstens `check` (B4: der Bericht MELDET, er
schreibt nichts — der Vertrag verbietet Seiteneffekte woertlich).
"""
import argparse
import contextlib
import io
import json
import os
import re
import sys
from pathlib import Path

_CODE_BAUM = Path(__file__).resolve().parent.parent    # CWD-unabhaengig verankert


def _lade_wurzeln():
    """`wurzeln` (Papier-Wurzel und Papier-Namen) pfadgenau aus dem eigenen Ordner laden, ohne den
    Suchpfad der Importeure zu veraendern (wie `wurzeln._lade_code_root`)."""
    import importlib.util
    name = "_ks_lokal_wurzeln_regeln_index"
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / "wurzeln.py")
    modul = importlib.util.module_from_spec(spec)
    # Kein Bytecode beim Import: `ordnen` darf im bearbeiteten Repo nichts anlegen (Audit Runde 1, #1715).
    alt = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.modules[name] = modul           # `dataclass` schlaegt das Modul beim Laden dort nach
    try:
        spec.loader.exec_module(modul)
    finally:
        sys.dont_write_bytecode = alt
    return modul


wurzeln = _lade_wurzeln()

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

REPO_ROOT = _CODE_BAUM
REGELN = REPO_ROOT / "regeln"
INDEX = REGELN / "MEMORY.md"
# Die Nachschlage-Tabelle des Verbs `lookup` liegt als Sidecar NEBEN dem Skript
# (`regeln_lookup.json`) und ist auf `__file__` verankert, nicht auf das
# Arbeitsverzeichnis.
LOOKUP_TABELLE = Path(__file__).resolve().parent / "regeln_lookup.json"

EX_SAUBER = 0
EX_BEFUND = 1
EX_FEHLER = 2

# Dateien in regeln/, die BEWUSST kein Gedaechtnis-Eintrag sind (Werkzeug-Papiere:
# Vorlagen, Chronik, Regelwerke), melden sich seit W-RK-3 selbst ueber das Kopf-Feld
# `art`; die fruehere Hand-Liste (`KEIN_EINTRAG`) entfaellt. Sie werden nicht als
# Luecke gemeldet.
# 2026-11-08 (W-RK-3, RK3-1): die Hand-Liste ist ersetzt. Ein Werkzeug-Papier erkennt man
# am Kopf-Feld `art` (siehe `_hat_art_feld`); nur das Verzeichnis selbst heisst fest.
VERZEICHNIS_NAME = "MEMORY.md"

# Ort einer Regel (W-RK-5 E1, SYS-REGELKARTE-01): Eine Regel liegt in `regeln/<ordner>/`, der
# Ordner ist die ASCII-Kurzform ihrer ERSTEN Lage (`_lage_slug`, derselbe Name wie ihr Wegweiser);
# ein Werkzeug-Papier liegt in `regeln/<art>/`. Der Ort folgt dem Kopf, nie umgekehrt.
#
# FLACH_ERLAUBT. Wert: False ab E3 (#1717; in E1/E2 True). Quelle: Kontra-Einwand "Heimat-Ort-
# Pruefung ab E1" (Bauplan W-RK-5, Werte und Grenzen): ohne den Schalter waeren nach E1 147 flach
# liegende Regeln Befund gewesen. Konsequenz: mit False ist jede flach in `regeln/` liegende Regel
# ein Befund (alle 148 Regeln liegen seit E3 im Lage-Ordner); mit True meldete `check` sie nicht,
# nur den Zaehler "flach". Der Test pinnt den Wert False.
FLACH_ERLAUBT = False
# WERKZEUG_PAPIER_ORT_GEPRUEFT. Wert: False bis E4, E4 setzt True. Quelle: offene Frage 2 des
# Bauplans (Hans entscheidet nach E3, ob die acht Werkzeug-Papiere "je Art" umziehen).
# Konsequenz: solange False, ist der Ort eines Papiers mit Kopf-Feld `art` kein Befund (flach
# oder im Art-Ordner, beides gruen); mit True muss es in `regeln/<art>/` liegen.
WERKZEUG_PAPIER_ORT_GEPRUEFT = False
# Ordner unter `regeln/`, in denen die Suche nach Regel-Dateien nicht sucht: das Archiv (nicht
# ausgewertet) und die erzeugten Wegweiser. Quelle: Bauplan W-RK-5, Pruefweg "Namens-Aufloesung".
_NICHT_DURCHSUCHT = (wurzeln.ARCHIV_ORDNER, "_wegweiser")

# Die schliessende Trennlinie muss eine EIGENE Zeile sein (Runde 4, Fund 6):
# vorher haette `---ungueltig` als Abschluss gezaehlt und eine Datei ohne
# gueltigen Kopf als "ableitbar" durchgelassen.
_FRONTMATTER = re.compile(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
# Verweis-Ziel tolerant lesen, dann normalisieren (Runde 4, zai-Fund 2):
# `](./foo.md)`, `](foo.md#anker)` und `](foo.md "Titel")` sind gueltiges
# Markdown. Die alte, enge Form traf sie nicht -> `check` haette eine Luecke
# gemeldet, die es nicht gibt, und `sync` haette ein Duplikat angefuegt.
_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
# YAML-Blockskalar-Anzeiger: `description: >-` traegt den Text erst in den
# FOLGEZEILEN. Die einzeilige Lesung liefert dann nur ">-" (Runde 4, Fund 5).
# Solche Koepfe gelten als NICHT ableitbar und landen sichtbar in Kategorie (c),
# statt eine Muell-Zeile in den Index zu schreiben.
_BLOCKSKALAR = re.compile(r"^[|>][0-9+-]*$")
# Eine ECHTE Index-Zeile ist ein Listenpunkt (ggf. mit vorangestelltem
# Prioritaets-Praefix wie `**[P1]**`). Runde 3, Fund 3 (openai/gpt-5.6-sol): die
# erste Fassung suchte Verweise im GANZEN Index — eine blosse Erwaehnung einer
# Datei im Fliesstext, in einem Kommentar oder im Grabstein-Block liess sie als
# "indexiert" gelten, und `check` meldete die fehlende Zeile dann NIE. Genau die
# Luecke, die der Melder finden soll.
_EINTRAG_ZEILE = re.compile(r"^\s*[-*]\s")

# Form-Vertrag: regeln/bei-regel-kern-und-memory-pflege/regel_regeln_schreiben_kopf_kern_aufnahme_2026-11-15_ticket-1978.md, Abschnitt Regeln schreiben.
REGEL_KOPF_SCHEMA = {
    "type": "object",
    "required": ["name", "description", "lagen", "bindung", "maschinell geprüft"],
    "properties": {
        "name": {"type": "string", "minLength": 1, "pattern": r"\S"},
        "description": {"type": "string", "minLength": 1, "pattern": r"\S"},
        "lagen": {"type": "array", "minItems": 1,
                  "items": {"type": "string", "minLength": 1, "pattern": r"\S"}},
        "bindung": {"enum": ["P0", "P1", "P2", "P3"]},
        "maschinell geprüft": {"type": "string", "anyOf": [
            {"maxLength": 0}, {"pattern": r"^[a-z][a-z0-9_]*$"}]},
    },
    "additionalProperties": True,
}
WERKZEUG_KOPF_SCHEMA = {
    "type": "object",
    "required": ["name", "description", "art", "maschinell geprüft"],
    "properties": {
        "name": REGEL_KOPF_SCHEMA["properties"]["name"],
        "description": REGEL_KOPF_SCHEMA["properties"]["description"],
        "art": {"enum": ["vorlage", "chronik", "regelwerk"]},
        "maschinell geprüft": REGEL_KOPF_SCHEMA["properties"]["maschinell geprüft"],
        "lagen": {"not": {}},
        "bindung": {"not": {}},
    },
    "additionalProperties": True,
}


def _normalisiere_ziel(ziel):
    """Verweis-Ziel auf den reinen Dateinamen bringen — oder None.

    `./foo.md`, `foo.md#anker`, `unterordner/foo.md` -> `foo.md` bzw. der Pfad
    bleibt erhalten, wenn er in einen Unterordner zeigt (dann ist es kein
    Eintrag fuer eine Datei in `regeln/` selbst).
    """
    ziel = ziel.split("#", 1)[0].strip()
    while ziel.startswith("./"):
        ziel = ziel[2:]
    if not ziel.lower().endswith(".md"):
        return None
    return ziel


def _kopf(text):
    """(name, description) aus dem Frontmatter — oder (None, None).

    (None, None) heisst "nicht ableitbar" und fuehrt zu Kategorie (c) — die
    Hand-Zeile im Index bleibt dann unangetastet. Genau das ist auch die Antwort
    auf einen YAML-Blockskalar (`description: >-`), dessen Text erst in den
    Folgezeilen steht: lieber sichtbar nicht ableitbar als eine Index-Zeile mit
    dem Inhalt ">-" (Runde 4, Fund 5).
    """
    m = _FRONTMATTER.match(text)
    if not m:
        return None, None
    block = m.group(1)
    name = re.search(r"^name:[ \t]*(.+)$", block, re.M)
    desc = re.search(r"^description:[ \t]*(.+)$", block, re.M)
    if not desc:
        return None, None
    wert = desc.group(1).strip()
    if not wert or _BLOCKSKALAR.match(wert):
        return None, None
    return (name.group(1).strip() if name else None), wert


def _hat_art_feld(text):
    """True, wenn der Kopf das Feld `art` traegt (= Werkzeug-Papier, kein Regel-Eintrag)."""
    m = _FRONTMATTER.match(text)
    return bool(m and re.search(r"^art[ \t]*:", m.group(1), re.M))


def _fatal(text):
    """Harter Abbruch mit EIGENEM Exit-Code (Runde 4, Beobachtung beider Pruefer).

    `raise SystemExit("Text")` endet mit Exit 1 — und 1 ist bei `check` die
    Bedeutung "es gibt Befunde". Ein aufrufender Ablauf konnte "Befunde" damit
    nicht von "Index kaputt / nichts geschrieben" unterscheiden. Fatal ist jetzt
    EX_FEHLER (2), der Text geht auf den Fehler-Kanal.
    """
    sys.stderr.write(text.rstrip() + "\n")
    raise SystemExit(EX_FEHLER)


def _ist_zaun(zeile):
    nackt = zeile.strip()
    return nackt.startswith("```") or nackt.startswith("~~~")


def _pruefe_zaeune(zeilen):
    """Unbalancierte Code-Zaeune sind ein ABBRUCH, keine stille Annahme.

    Runde 4 — von BEIDEN Pruefern unabhaengig gefunden (openai Fund 2, zai
    Fund 1). Der Umschalter `im_block = not im_block` bleibt bei einem
    geoeffneten, nie geschlossenen ```-Zaun fuer den REST der Datei "im Block".
    Folge: der echte Tombstone-Anker gilt als Beispiel-Text, `_index_teile`
    liefert keinen Schwanz — und `sync` haengt neue Eintraege ans DATEIENDE,
    also HINTER den Grabstein-Block (Invariante 2 gebrochen). Zusaetzlich
    verschwinden alle Eintraege hinter dem Zaun aus der Verweis-Menge, wodurch
    `check` sie als Luecke meldet und `sync` DUPLIKATE anfuegt.

    Ein Index mit unbalancierten Zaeunen ist kaputt, nicht interpretierbar —
    deshalb laut abbrechen statt eine Lesart zu waehlen.
    """
    offen = sum(1 for z in zeilen if _ist_zaun(z))
    if offen % 2:
        _fatal(
            "ABBRUCH: %s hat %s Code-Zaun-Zeilen (ungerade) — mindestens ein "
            "```-Block ist nicht geschlossen. Der Aufbau des Index ist damit "
            "nicht eindeutig lesbar; nichts geschrieben. Zaun schliessen, dann "
            "erneut." % (INDEX.name, offen))


def _ausserhalb_bloecke(zeilen):
    """(index, zeile) fuer alle Zeilen AUSSERHALB von Code-Bloecken."""
    im_block = False
    for i, z in enumerate(zeilen):
        if _ist_zaun(z):
            im_block = not im_block
            continue
        if not im_block:
            yield i, z


# Der Anker traegt BEIDE Merkmale des echten Abschnitts ("Archivierte
# Index-Einträge (Tombstones — …)"). Ein blosser Titel-Anfang wuerde auch eine
# fremde Ueberschrift wie "Archivierte Index-Einträge in Fremdsystemen" treffen
# (Gegencheck-Runde 2, Fund 2) — deshalb muss "Tombstone" in derselben Zeile
# stehen. Zusaetzlich wird unten auf EINDEUTIGKEIT bestanden statt still den
# ersten Treffer zu nehmen.
_TOMBSTONE_H = re.compile(r"^#{1,6}\s+Archivierte Index-Eintr.*Tombstone", re.I)


def _zeilenende(text):
    """VORHERRSCHENDES Zeilenende des Textes ("\\r\\n" oder "\\n") — per Mehrheit.

    Gegencheck-Runde 2 (beide Pruefer): neue Zeilen muessen das Zeilenende der
    Datei tragen, sonst mischt `sync` die Enden — und ein Neuschrieb mit reinem
    LF erzeugt einen Diff ueber die GANZE Datei statt ueber die angefuegten
    Zeilen. (Gemessen: der echte Index liegt mit LF vor, andere Dateien im Repo
    mit CRLF — die Funktion darf sich auf keins von beiden festlegen.)

    Runde 3, Fund 5 (openai/gpt-5.6-sol): die erste Fassung entschied nach
    VORKOMMEN — ein einziges CRLF unter hundert LF-Zeilen haette alle neuen
    Zeilen auf CRLF gesetzt und die Mischung verstaerkt, entgegen der eigenen
    Zusage "vorherrschend". Jetzt wird gezaehlt.
    """
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    return "\r\n" if crlf > lf else "\n"


def _index_teile(text):
    """Index in (kopf_und_eintraege, tombstone_block) schneiden.

    Geschnitten wird am BENANNTEN Tombstone-Abschnitt ("## Archivierte
    Index-Einträge"), nicht an der letzten `---`-Zeile.

    Gegencheck-Fund 4 (openai/gpt-5.6-sol): die erste Fassung suchte rueckwaerts
    die letzte `---`-Zeile. Steht irgendwann eine weitere Trennlinie IM oder NACH
    dem Archivblock (Fussnote, zweiter Abschnitt), landen neue aktive Eintraege
    mitten in den Grabsteinen — kein Datenverlust, aber am falschen Ort, und der
    Index luegt dann ueber seinen eigenen Aufbau. Der Abschnittstitel ist der
    stabile Anker; die `---`-Linie unmittelbar davor wird mit in den Schwanz
    genommen, damit der Trenner am Block klebt.
    """
    zeilen = text.split("\n")
    _pruefe_zaeune(zeilen)
    # Zeilen INNERHALB eines Code-Blocks sind Beispiel-Text, keine Struktur
    # (Runde 3, Fund 4): eine tombstone-aehnliche Ueberschrift in einem
    # ```-Block haette sonst als echter Anker gegolten — je nach Lage mit
    # Dauer-Abbruch (mehrdeutig) oder falschem Einfuegepunkt.
    treffer = []
    for i, z in _ausserhalb_bloecke(zeilen):
        if _TOMBSTONE_H.match(z.strip()):
            treffer.append(i)
    if len(treffer) > 1:
        # Nicht raten (Gegencheck-Runde 2, Fund 2): mehrdeutiger Aufbau wird
        # gemeldet, nicht still nach dem ersten Treffer aufgeloest.
        _fatal(
            "ABBRUCH: %s hat %s Tombstone-Abschnitte (Zeilen %s) — der "
            "Einfuegepunkt ist mehrdeutig. Nichts geschrieben; Index von Hand "
            "entwirren." % (INDEX.name, len(treffer),
                            ", ".join(str(i + 1) for i in treffer)))
    if not treffer:
        return zeilen, []
    i = treffer[0]
    schnitt = i
    # vorangehende Leerzeilen + die zugehoerige `---`-Linie mitnehmen
    j = i - 1
    while j >= 0 and not zeilen[j].strip():
        j -= 1
    if j >= 0 and zeilen[j].strip() == "---":
        schnitt = j
    return zeilen[:schnitt], zeilen[schnitt:]


def _lies_roh(pfad):
    """Datei lesen OHNE Zeilenende-Normalisierung.

    Gegencheck-Runde 2, Fund 1 (openai/gpt-5.6-sol, von zai bestaetigt):
    `read_text()` verwandelt CRLF still in LF. Damit war der Verlust-Riegel in
    `_atomar_schreiben` fuer Zeilenenden blind (eine zwischenzeitliche
    CRLF-Umstellung galt als "unveraendert") UND `sync` haette die ganze Datei
    auf LF umgeschrieben. Hier wird byte-treu gelesen, damit Vergleich und
    Ausgabe dasselbe sehen wie die Platte.
    """
    with open(str(pfad), "r", encoding="utf-8", newline="") as f:
        return f.read()


def _regel_pfade(wurzel=None):
    """Alle Regel-/Papier-Dateien unter `wurzel` (Standard `REGELN`), rekursiv, sortiert.

    Das ist die EINE Suche (W-RK-5 E1): `_sammeln`, `check`, `_lese_regel_koepfe`, `lookup_pruefen`,
    `_ziel_status` und `brief_memory_ziel_status` gehen alle durch sie, kein zweiter Such-Weg.
    Nicht gesucht wird in `_archive`- und `_wegweiser`-Ordnern (auf jeder Ebene) und das Verzeichnis
    `MEMORY.md` direkt in der Wurzel. Lokale Sicherungskopien `*.prev.md` zaehlen nicht.
    """
    wurzel = Path(wurzel) if wurzel else REGELN
    pfade = []
    for ordner, unterordner, dateien in os.walk(str(wurzel)):
        unterordner[:] = sorted(d for d in unterordner if d not in _NICHT_DURCHSUCHT)
        for name in dateien:
            if not name.endswith(".md") or name.endswith(".prev.md"):
                continue
            pfad = Path(ordner) / name
            if pfad.parent == wurzel and name == VERZEICHNIS_NAME:
                continue
            pfade.append(pfad)
    return sorted(pfade)


def _rel(pfad, wurzel=None):
    """Pfad der Datei relativ zur Regel-Wurzel, mit Schraegstrich (`ordner/name.md` oder `name.md`)."""
    return Path(pfad).relative_to(Path(wurzel) if wurzel else REGELN).as_posix()


def _regel_dateien(wurzel=None):
    """({name: pfad}, {name: [pfad, ...]}) — gefundene Dateien und die doppelten Namen.

    Ein Dateiname, der in zwei Ordnern vorkommt, steht NUR unter `doppelt` (nie "erster gewinnt"):
    die Tabelle fuehrt reine Dateinamen, ein doppelter Name waere mehrdeutig.
    """
    je_name = {}
    for pfad in _regel_pfade(wurzel):
        je_name.setdefault(pfad.name, []).append(pfad)
    gefunden = {n: p[0] for n, p in je_name.items() if len(p) == 1}
    doppelt = {n: p for n, p in je_name.items() if len(p) > 1}
    return gefunden, doppelt


def _finde_regel(name, wurzel=None):
    """Pfad der Datei `name` unter der Regel-Wurzel — oder None. Ein doppelter Name ist FATAL."""
    gefunden, doppelt = _regel_dateien(wurzel)
    if name in doppelt:
        _fatal("ABBRUCH: Dateiname %s ist doppelt (%s) — der reine Name ist mehrdeutig; "
               "nichts geprueft." % (name, ", ".join(sorted(p.as_posix() for p in doppelt[name]))))
    return gefunden.get(name)


def _lage_slugs(lagen):
    """{lage: ordnername} — die Kurzform je Lage, mit derselben Zaehlung wie die Wegweiser."""
    belegt, aus = set(), {}
    for lage in sorted(set(lagen), key=lambda l: (_such_normal(l), l)):
        aus[lage] = _lage_slug(lage, belegt)[:-len(".md")]
    return aus


def _verlinkte_dateien(idx_text):
    """Dateien, die einen ECHTEN, AKTIVEN Index-Eintrag haben.

    Drei Einschraenkungen, jede aus einem Gegencheck-Fund:
    * Nur Listenpunkte, keine Fliesstext-Erwaehnungen, keine Code-Bloecke
      (Runde 3, Fund 3) — sonst unterdrueckt eine beilaeufige Erwaehnung die
      Luecken-Meldung fuer eine Datei ohne Eintrag.
    * Nur der AKTIVE Teil, nicht der Grabstein-Block (Runde 4, Fund 3): ein
      archivierter Eintrag `- [Alter Eintrag](foo.md)` liess `foo.md` als
      indexiert gelten, obwohl die aktive Zeile fehlt.
    * Nur der ERSTE Verweis einer Zeile (Runde 4, Fund 4): in
      `- [Regel A](a.md) — siehe auch [Regel B](b.md)` ist `b.md` ein Querverweis,
      kein eigener Eintrag — sonst bleibt `b.md` dauerhaft ohne eigene Zeile,
      ohne dass es je gemeldet wird.
    """
    aktiv, _grab = _index_teile(idx_text)
    treffer = set()
    for _i, zeile in _ausserhalb_bloecke(aktiv):
        if not _EINTRAG_ZEILE.match(zeile):
            continue
        erste = _LINK.search(zeile)
        if not erste:
            continue
        ziel = _normalisiere_ziel(erste.group(1))
        if ziel:
            treffer.add(ziel)
    return treffer


def _sammeln():
    """(index_text, fehlt_im_index, ohne_kopf, tote_zeile) — Signatur gebunden (docs/tech/SCRIPTS.md).

    Seit W-RK-5 E1 rekursiv ueber `_regel_pfade`: Namen in den Listen sind der Pfad ab `regeln/`
    (`name.md` fuer flache Dateien, `ordner/name.md` fuer Dateien im Ordner); eine Index-Zeile
    zaehlt nur, wenn sie genau diesen Pfad nennt.
    """
    if not INDEX.is_file():
        _fatal("FEHLER: Index fehlt: %s" % INDEX)
    idx_text = _lies_roh(INDEX)
    verlinkt = _verlinkte_dateien(idx_text)

    fehlt_im_index, ohne_kopf, tote_zeile = [], [], []
    for p in _regel_pfade(REGELN):
        rel = _rel(p, REGELN)
        roh = p.read_text(encoding="utf-8")
        if _hat_art_feld(roh):
            continue
        name, desc = _kopf(roh)
        if desc is None:
            if rel not in verlinkt:
                fehlt_im_index.append((rel, None, None))
            ohne_kopf.append(rel)
            continue
        if rel not in verlinkt:
            fehlt_im_index.append((rel, name or p.stem, desc))
    for ziel in sorted(verlinkt):
        # Archiv-Zeilen, Verweise nach aussen und Web-Ziele sind keine Regel-Zeilen.
        if ziel.startswith("../") or wurzeln.ARCHIV_ORDNER in ziel.split("/") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", ziel):
            continue
        if not (REGELN / ziel).is_file():
            tote_zeile.append(ziel)
    return idx_text, fehlt_im_index, ohne_kopf, tote_zeile


def _atomar_schreiben(ziel, inhalt, gelesen):
    """Ersetzen statt Ueberschreiben — plus Verlust-Riegel gegen Fremd-Schreiber.

    Gegencheck-Fund 5 (openai/gpt-5.6-sol): `write_text` ist zweierlei unsicher.
    (1) Es ist nicht atomar — ein Abbruch mitten im Schreiben hinterlaesst eine
    halbe Datei, und das ist hier das GEDAECHTNIS. (2) Zwischen Lesen und
    Schreiben kann ein anderes Set eine Zeile angefuegt haben; der alte
    Gesamtstand haette sie wieder entfernt (verlorene Aenderung).

    Gegen (1): Temp-Datei im selben Ordner + `os.replace` (dasselbe Muster, das
    `generate_deny_policy.py` im Projekt schon benutzt — Ein-Werkzeug-Prinzip).
    Gegen (2): unmittelbar vor dem Austausch wird nochmal gelesen und gegen den
    Stand verglichen, auf dem gerechnet wurde. Abweichung = ABBRUCH mit klarer
    Meldung, nicht Ueberschreiben.

    ⚠ EHRLICHE GRENZE: das ist ein Erkenner, kein Schloss. Zwei Laeufe, die sich
    im Millisekunden-Fenster zwischen Vergleich und Austausch treffen, koennen
    einander weiter ueberholen. Das Fenster ist damit von "Sekunden Rechenzeit"
    auf "ein Dateisystem-Aufruf" geschrumpft, nicht geschlossen. Ein echtes
    Schloss braucht die Sperren-Mechanik des Bau-Systems und ist hier bewusst
    nicht nachgebaut (B3: kein Schloss).
    """
    import os
    import tempfile
    jetzt = _lies_roh(ziel)          # byte-treu, wie der gelesene Stand
    if jetzt != gelesen:
        _fatal(
            "ABBRUCH: %s hat sich seit dem Lesen geaendert (anderer Lauf/Set war "
            "schneller). Nichts geschrieben — bitte `check` erneut laufen lassen "
            "und `sync` wiederholen." % ziel.name)
    fd, tmp = tempfile.mkstemp(dir=str(ziel.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(inhalt)
        os.replace(tmp, str(ziel))
    except BaseException:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise


def _pruefe_kopf_form():
    """Pfad ab `regeln/` -> alle Form-Befunde; rekursiv, auch fuer Werkzeug-Papiere.

    Nur dieses check-Teil braucht die Fremdpakete. Die Index-Leser und sync
    behalten ihre bisherige Lesung; fehlende Pakete sind kein sauberer Lauf.
    """
    try:
        import jsonschema
        import yaml
    except ImportError as exc:
        _fatal("FEHLER: Kopf-Form nicht pruefbar — Abhaengigkeit fehlt: %s" % exc)

    validatoren = [jsonschema.Draft202012Validator(schema) for schema in
                  (REGEL_KOPF_SCHEMA, WERKZEUG_KOPF_SCHEMA)]
    # Der Rueckverweis-Leser arbeitet auf Text, nicht auf YAML-Werten.
    # Deshalb gehoert auch die Schreibweise zum Schema-Vertrag.
    vermerk_form = jsonschema.Draft202012Validator({
        "type": "array", "minItems": 1,
        "items": {"type": "string",
                  "pattern": r'^maschinell geprüft:[ \t]*(?:""|[a-z][a-z0-9_]*)[ \t]*(?:#[^\r\n]*)?$'},
    })
    eindeutige_felder = jsonschema.Draft202012Validator({"uniqueItems": True})
    einzeilig = jsonschema.Draft202012Validator({"pattern": r"^[^\r\n]*$"})
    keine_fremdtreffer = jsonschema.Draft202012Validator({"maxItems": 0})
    regel_im_index = jsonschema.Draft202012Validator({"not": {"required": ["art"]}})
    verlinkt = _verlinkte_dateien(_lies_roh(INDEX))
    rueckverweis_muster = re.compile(r"maschinell geprüft:\s*`?([a-z][a-z0-9_]*)`?")
    befunde = {}
    for pfad in _regel_pfade(REGELN):
        rel = _rel(pfad, REGELN)
        text = pfad.read_text(encoding="utf-8")
        match = _FRONTMATTER.match(text)
        if not match:
            befunde[rel] = ["Kopf: kein Frontmatter-Kopf"]
            continue
        block = match.group(1)
        try:
            kopf = yaml.safe_load(block)
            knoten = yaml.compose(block, Loader=yaml.SafeLoader)
        except yaml.YAMLError as exc:
            befunde[rel] = ["Kopf: kein gültiges YAML — %s" % " ".join(str(exc).split())]
            continue
        werkzeug = isinstance(kopf, dict) and "art" in kopf
        fehler = []
        if isinstance(kopf, dict) and rel in verlinkt:
            for error in regel_im_index.iter_errors(kopf):
                fehler.append("art: Werkzeug-Papier darf keinen Verzeichnis-Eintrag haben")
        for error in validatoren[int(werkzeug)].iter_errors(kopf):
            feld = ".".join(str(teil) for teil in error.absolute_path)
            # required meldet das fehlende Feld im Bibliotheks-Fehlertext.
            if not feld:
                feld = "Kopf"
            fehler.append("%s: fehlendes oder falsches Feld — %s" % (feld, error.message))
        if isinstance(knoten, yaml.MappingNode):
            # safe_load behaelt bei Doppel-Feldern nur den letzten Wert.
            # compose erhaelt die Paare; uniqueItems prueft ihre Eindeutigkeit.
            schluessel_liste = [s.value for s, _ in knoten.value]
            for error in eindeutige_felder.iter_errors(schluessel_liste):
                fehler.append("Kopf: doppelte Felder — %s" % error.message)
            zeilen = block.splitlines()
            vermerk_zeilen = [zeilen[s.start_mark.line] for s, _ in knoten.value
                             if s.value == "maschinell geprüft"]
            for error in vermerk_form.iter_errors(vermerk_zeilen):
                fehler.append('maschinell geprüft: Schreibweise muss eine eigene Zeile '
                              'mit unzitierter Kennung oder "" sein')
            # Der Abnehmer sucht im gesamten Dateitext, auch in Zusatzfeldern
            # und im Regeltext. Nur der echte Kopf-Vermerk darf ihn ausloesen.
            vermerk_starts = {match.start(1) + s.start_mark.index
                              for s, _ in knoten.value if s.value == "maschinell geprüft"}
            fremdtreffer = [m.group(1) for m in rueckverweis_muster.finditer(text)
                           if m.start() not in vermerk_starts]
            for error in keine_fremdtreffer.iter_errors(fremdtreffer):
                fehler.append("maschinell geprüft: Schreibweise ausserhalb des Kopf-Felds "
                              "loest Rueckpruefung aus — %s" % error.message)
            for schluessel, wert in knoten.value:
                if schluessel.value == "description" and isinstance(wert, yaml.ScalarNode):
                    quelltext = block[wert.start_mark.index:wert.end_mark.index]
                    for error in einzeilig.iter_errors(quelltext):
                        fehler.append("description: muss auf einer Quelltext-Zeile stehen")
                if schluessel.value == "description" and isinstance(wert, yaml.ScalarNode) \
                        and wert.style in ("|", ">"):
                    fehler.append("description: Blockskalar nicht ableitbar (_kopf liefert None)")
        if fehler:
            befunde[rel] = fehler
    return befunde


def _ort_pruefen(pfade=None):
    """(befunde, (im_ordner, flach, werkzeug_papier)) — der Ort jeder Datei gegen ihren Kopf.

    Nur lesen. (1) Eine Regel (Kopf ohne `art`) in einem Unterordner muss im Ordner der ERSTEN
    Lage liegen (`_lage_slugs`), sonst Befund "liegt nicht im Heimat-Ordner". (2) Eine flache Regel
    ist bei `FLACH_ERLAUBT` erlaubt, sonst Befund. (3) Ein Werkzeug-Papier (Kopf-Feld `art`) wird
    nur bei `WERKZEUG_PAPIER_ORT_GEPRUEFT` auf den Ort (Ordner = Art-Wert) geprueft. Eine Datei,
    deren Kopf nicht lesbar ist, meldet `_pruefe_kopf_form`; hier wird sie uebersprungen.
    """
    try:
        import yaml
    except ImportError as exc:
        _fatal("FEHLER: Ort nicht pruefbar — Abhaengigkeit fehlt: %s" % exc)
    pfade = _regel_pfade(REGELN) if pfade is None else pfade
    koepfe = {}
    for pfad in pfade:
        match = _FRONTMATTER.match(_lies_roh(pfad).replace("\r\n", "\n"))
        if not match:
            continue
        try:
            kopf = yaml.safe_load(match.group(1))
        except yaml.YAMLError:
            continue
        if isinstance(kopf, dict):
            koepfe[_rel(pfad, REGELN)] = kopf
    lagen = [l for k in koepfe.values() if "art" not in k and isinstance(k.get("lagen"), list)
             for l in k["lagen"] if isinstance(l, str) and l.strip()]
    slugs = _lage_slugs(lagen)
    befunde, im_ordner, flach, papiere = [], 0, 0, 0
    for rel in sorted(koepfe):
        kopf = koepfe[rel]
        ordner = rel.rsplit("/", 1)[0] if "/" in rel else ""
        if "art" in kopf:
            papiere += 1
            if WERKZEUG_PAPIER_ORT_GEPRUEFT and ordner != str(kopf["art"]):
                befunde.append("%s — Werkzeug-Papier liegt nicht im Art-Ordner: soll `%s/`, ist `%s`"
                               % (rel, kopf["art"], ordner + "/" if ordner else "regeln/ (flach)"))
            continue
        lagen_kopf = kopf.get("lagen")
        erste = next((l for l in lagen_kopf if isinstance(l, str) and l.strip()), None)             if isinstance(lagen_kopf, list) else None
        if erste is None:
            continue
        soll = slugs[erste]
        if ordner:
            im_ordner += 1
            if ordner != soll:
                befunde.append("%s — liegt nicht im Heimat-Ordner: soll `%s/` (erste Lage \"%s\"), ist `%s/`"
                               % (rel, soll, erste, ordner))
        else:
            flach += 1
            if not FLACH_ERLAUBT:
                befunde.append("%s — liegt flach in regeln/: soll `%s/` (erste Lage \"%s\")"
                               % (rel, soll, erste))
    return befunde, (im_ordner, flach, papiere)


def cmd_check(_args):
    # Ein vorhandenes Verzeichnis ist der Pruefling und wird nie ersetzt; nur ein fehlendes entsteht neu.
    if not INDEX.is_file():
        try:
            stelle_erzeugnisse_bereit()
        except ErzeugnisFehler as exc:
            _fatal("ABBRUCH: %s" % exc)
    _, fehlt, ohne_kopf, tot = _sammeln()
    kopf_befunde = _pruefe_kopf_form()
    pfade = _regel_pfade(REGELN)
    _gefunden, doppelt = _regel_dateien(REGELN)
    ort_befunde, (im_ordner, flach, papiere) = _ort_pruefen(pfade)
    print("regeln_index check — %s Regel-Dateien, Index %s" % (len(pfade), INDEX))
    ableitbar = [f for f in fehlt if f[2] is not None]
    nicht_ableitbar = [f for f in fehlt if f[2] is None]
    print("\n(a) mit Kopf, aber nicht im Index: %s" % len(ableitbar))
    for n, _t, _d in ableitbar:
        print("    + %s  -> `erzeugen` traegt es ein" % n)
    print("\n(b) Index-Zeile ohne Datei: %s" % len(tot))
    for n in tot:
        print("    ! %s  -> `erzeugen` entfernt die tote Zeile" % n)
    print("\n(c) ohne Frontmatter-Kopf (nicht ableitbar): %s"
          % len(ohne_kopf))
    if nicht_ableitbar:
        print("    davon GANZ ohne Index-Zeile — unsichtbares Gedaechtnis: %s"
              % len(nicht_ableitbar))
        for n, _t, _d in nicht_ableitbar:
            print("    !! %s" % n)
    print("\n(d) Kopf weicht von der festen Form ab: %s" % len(kopf_befunde))
    for datei, fehler in kopf_befunde.items():
        for meldung in fehler:
            print("    ! %s — %s" % (datei, meldung))
    ort_gesamt = len(ort_befunde) + len(doppelt)
    print("\n(e) Ort und Dateinamen: %s" % ort_gesamt)
    for name in sorted(doppelt):
        print("    ! %s — doppelter Dateiname: %s"
              % (name, ", ".join(p.relative_to(REGELN).as_posix() for p in doppelt[name])))
    for meldung in ort_befunde:
        print("    ! %s" % meldung)
    print("    Ort: %s im Ordner · %s flach · %s Werkzeug-Papier" % (im_ordner, flach, papiere))
    befunde = len(ableitbar) + len(tot) + len(nicht_ableitbar) + len(kopf_befunde) + ort_gesamt
    print("\nSumme handlungsrelevanter Befunde: %s" % befunde)
    return EX_BEFUND if befunde else EX_SAUBER


# ===========================================================================
# lookup — die Nachschlage-Tabelle "Situation -> welche Regel-Volltexte laden"
# ===========================================================================
# SYS-SKILL-SKRIPT-01 W3. Der aufgeloeste Skill `ks-rules-load` war seinem
# ganzen Inhalt nach diese eine Tabelle. Als PROSA konnte sie auf eine Regel
# zeigen, die es nicht mehr gibt oder die sich selbst fuer ueberholt erklaert —
# und niemandem fiel es auf, weil Prosa nicht prueft. Als DATEN + Programm faellt
# genau das auf (`--check`).
#
# Warum das Verb hier wohnt und nicht in einem neuen Skript: dieses Modul
# besitzt `regeln/` bereits und kennt die Frontmatter-Konvention (Ein-Werkzeug-
# Prinzip). Ein zweites Skript waere eine Zweitfassung derselben Zustaendigkeit —
# genau der Fehler, der in W2 einmal gebaut und zurueckgebaut wurde: ein
# selbstgebauter Abgleich produzierte 9 Fehlalarme, weil `regeln_index` die
# Konvention schon kannte.

# Wieviele Zeilen NACH dem Frontmatter noch als "Kopf" gelten. Ein Doc, das sich
# selbst fuer ueberholt erklaert, sagt das oben — im Bestand steht der Satz in
# `feedback_skill_deploy_workflow.md` in Zeile 2 nach dem Kopf.
_UEBERHOLT_KOPF_ZEILEN = 10
# VERANKERT halten, bewusst — das Muster sucht Saetze, in denen das Doc UEBER
# SICH SELBST spricht. Jede Variante braucht einen Anker: ein Zeitwort ("… seit")
# oder die Selbst-Aussage ("ist veraltet"). Das blosse Einzelwort ist NICHT drin.
#
# GEMESSEN ueber alle 110 Dateien in `regeln/` (Kopf = 10 Zeilen nach dem
# Frontmatter), damit es niemand nachmessen muss:
#   * dieses verankerte Muster            -> 4 Treffer, alle vier echte
#     Selbst-Abmeldungen (zweimal "ALT seit", zweimal ein ARCHIV-MARKER mit
#     "ersetzt durch"). Kein Fehlalarm.
#   * die naive Weitung auf Einzelwoerter
#     (veraltet|ueberholt|überholt|obsolet|abgeschafft) -> ebenfalls 4 Treffer,
#     aber NICHT dieselben: kein echter Treffer kommt dazu, EINE echte
#     Selbst-Abmeldung faellt weg (`feedback_codex_sandbox_diagnose.md`, das nur
#     ueber "ersetzt durch" greifbar ist), und stattdessen wird
#     `panel_wettbewerb.md` gefangen — Kopfzeile 5: "Dieses Regelwerk ist
#     AUSGEGLIEDERT, nicht abgeschafft." Also genau der Fehlalarm, gegen den die
#     Verankerung steht: ein Doc, das ueber das Nicht-Veralten redet.
#     (Ein Pruefer meldete zusaetzlich `feedback_disziplin_pflege.md` ueber
#     "abgeschaffte Panel" — nachgemessen falsch: das Wort ist dort flektiert,
#     `\babgeschafft\b` trifft es nicht.)
# Von diesen 4 liegt genau 1 in der Lookup-Tabelle
# (`feedback_skill_deploy_workflow.md`); die anderen 3 stehen ausserhalb und
# sind damit heute unbeobachtet (Befund, kein Auftrag dieser Welle).
#
# Die Varianten mit "seit" nehmen ueber die eng gemessene Form hinaus
# VERALTET/UEBERHOLT/OBSOLET mit: heute aendert das die Trefferzahl nicht
# (weiter 4), kostet also nichts — schliesst aber die Blindheit fuer die naechste
# Datei, die sich mit "Veraltet seit …" abmeldet statt mit "ALT seit …".
#
# NACHGETRAGEN (Audit-Runde 3, mit Bestands-Beleg): die Archiv-Form "historisch".
# `regeln/feedback_codex_zombie_recovery.md` meldet sich zweifach ab — in der
# Titelzeile `*(HISTORISCH — Codex ausgegliedert)*` und im ARCHIV-MARKER
# darunter `Diese Datei ist **historisch**`. Keine der vier obigen Formgruppen
# traf das. Nachgemessen ueber alle Dateien in `regeln/`: 4 -> 5 Treffer, neu
# dazu GENAU diese eine Datei, kein Fehlalarm.
# Warum die zwei Formen so und nicht weiter:
#   * `ist **historisch**` — Selbst-Aussage, verankert am "ist" wie die Gruppe
#     "ist veraltet" oben. Allein gemessen: 1 Treffer, die Beleg-Datei.
#   * `HISTORISCH` NUR in GROSSBUCHSTABEN (darum das lokale `(?-i:…)` in einem
#     sonst case-insensitiven Muster) — die Versalien sind hier das Signal, wie
#     beim benachbarten `ARCHIV-MARKER`. Allein gemessen: 2 Treffer, beide echte
#     Selbst-Abmeldungen in der Titelzeile, kein Fehlalarm.
#   * Das kleingeschriebene Wort bleibt DRAUSSEN. Gemessen `\bhistorisch\w*\b`
#     ueber alle Dateien: 7 Treffer, davon 4 Fehlalarme — und zwei davon sind
#     echte Lookup-Ziele (`feedback_persona_schutz.md` Kopfzeile 8 "historischer",
#     entfiel mit W-ABBAU-8; `feedback_gemeinsames_verstaendnis_zwei_ebenen.md`
#     Kopfzeile 2 "historisches"). Die naive Form wuerde also ausgerechnet in der
#     Tabelle falsch melden.
_UEBERHOLT = re.compile(
    r"\b(?:ALT|VERALTET|UEBERHOLT|ÜBERHOLT|OBSOLET) seit\b"
    r"|\bist (?:obsolet|veraltet|ueberholt|überholt)\b"
    r"|\bist \*{0,2}historisch\b"
    r"|(?-i:\bHISTORISCH\b)"
    r"|\bgilt nicht mehr\b"
    r"|\bersetzt durch\b", re.I)
# Umlaut-Faltung fuer die Suche: Hans tippt "Persona" wie "ueberhaupt" — die
# Tabelle traegt "überhaupt". Ohne Faltung fiele die Suche je nach Tastatur aus.
_UMLAUTE = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}


def _such_normal(text):
    """Suchtext vergleichbar machen: Kleinschreibung + Umlaute aufgeloest."""
    text = text.casefold()
    for zeichen, ersatz in _UMLAUTE.items():
        text = text.replace(zeichen, ersatz)
    return text


def _ziel_formfehler(name):
    """Grund, warum `name` kein gueltiger Ziel-Eintrag ist — oder None.

    BLOCKER-Fund Audit-Runde 3, reproduziert: ein Ziel wurde nur als nicht-leerer
    String geprueft und dann ungeprueft an die Regel-Wurzel gehaengt. Mit dem Ziel
    `../scripts/regeln_index.py` meldete `--check` "1 geprueft · hart 0 · weich 0",
    Exit 0 — GRUEN, obwohl keine einzige Regel-Datei angefasst wurde. Die harte
    Klasse heisst woertlich "genannt, aber nicht in `regeln` vorhanden"; diese
    Datei ist nicht in `regeln`, zaehlte aber als vorhanden.

    Ein Ziel ist ein REINER DATEINAME in `regeln/`. Verletzung ist FORMKAPUTT
    (Exit 2), nicht "hart" (Exit 1): eine Tabelle mit Pfad-Angaben ist falsch
    gebaut, nicht bloss veraltet — und "veraltet" waere die Aussage, die Exit 1
    transportiert.
    """
    if name != name.strip():
        return "fuehrende/abschliessende Leerzeichen"
    if "/" in name or "\\" in name:
        return "enthaelt einen Pfad-Trenner — Ziele sind reine Dateinamen in regeln/"
    if name in (".", ".."):
        return "ist ein Verzeichnis-Verweis, kein Dateiname"
    # `ntpath`-Wissen nicht nachbauen: PureWindowsPath kennt Laufwerksbuchstaben,
    # UNC-Wurzeln und `C:foo` (laufwerksrelativ) — alles Formen, die auf einem
    # POSIX-Lauf durch eine reine "/"-Pruefung geschluepft waeren.
    from pathlib import PureWindowsPath
    p = PureWindowsPath(name)
    if p.is_absolute() or p.drive or p.root:
        return "ist eine absolute oder laufwerksbezogene Angabe"
    return None


def _pruefe_tabellen_form(daten, pfad):
    """Element-Typen der Tabelle — Formbruch ist FATAL (2), kein Absturz.

    Audit-Fund Runde 2, reproduziert: die vorige Fassung prueft nur, DASS
    `situationen` eine nicht-leere Liste ist, nicht WORAUS sie besteht. Bei
    `{"situationen": ["x"]}` lief sie durch und starb erst in `_lookup_ziele` an
    `'str' object has no attribute 'get'` — mit Exit 1.

    Warum das schlimmer ist, als ein Absturz aussieht: Exit 1 heisst im Vertrag
    dieses Moduls "Befunde vorhanden". Ein aufrufender Ablauf, der nur den
    Exit-Code liest, haelt eine formkaputte Tabelle damit fuer einen normalen
    Melde-Lauf statt fuer "die Tabelle ist kaputt, nichts geprueft" — genau die
    Unterscheidung, fuer die EX_FEHLER (2) im Modul ueberhaupt gebaut wurde
    (siehe `_fatal`).
    """
    def _fehler(stelle, was):
        _fatal("ABBRUCH: %s ist formkaputt — %s: %s. Die Tabelle ist nicht "
               "auswertbar; nichts geprueft." % (pfad.name, stelle, was))

    for nr, eintrag in enumerate(daten["situationen"], 1):
        stelle = "situationen[%s]" % (nr - 1)
        if not isinstance(eintrag, dict):
            _fehler(stelle, "kein Objekt, sondern %s" % type(eintrag).__name__)
        if not isinstance(eintrag.get("situation"), str) or not eintrag["situation"].strip():
            _fehler(stelle, "Feld `situation` fehlt oder ist kein nicht-leerer Text")
        ziele = eintrag.get("ziele", [])
        if not isinstance(ziele, list) or not all(isinstance(z, str) and z.strip() for z in ziele):
            _fehler(stelle, "Feld `ziele` ist keine Liste nicht-leerer Dateinamen")
        for z in ziele:
            grund = _ziel_formfehler(z)
            if grund:
                _fehler(stelle, "Ziel %r %s" % (z, grund))

    cluster = daten.get("cluster", [])
    if not isinstance(cluster, list):
        _fehler("cluster", "keine Liste, sondern %s" % type(cluster).__name__)
    for nr, c in enumerate(cluster):
        stelle = "cluster[%s]" % nr
        if not isinstance(c, dict):
            _fehler(stelle, "kein Objekt, sondern %s" % type(c).__name__)
        if not isinstance(c.get("name"), str) or not c["name"].strip():
            _fehler(stelle, "Feld `name` fehlt oder ist kein nicht-leerer Text")
        dateien = c.get("dateien", [])
        if not isinstance(dateien, list) or not all(isinstance(d, str) and d.strip()
                                                    for d in dateien):
            _fehler(stelle, "Feld `dateien` ist keine Liste nicht-leerer Dateinamen")
        for d in dateien:
            grund = _ziel_formfehler(d)
            if grund:
                _fehler(stelle, "Datei %r %s" % (d, grund))


def _mit_lagen_teil(daten, tabelle):
    """Der erzeugte Lagen-Teil (`situationen`) liegt in einer eigenen Datei neben der Tabelle und
    gilt vor einem etwaigen `situationen` der Tabelle selbst."""
    lagen = _lagen_pfad(tabelle)
    if isinstance(daten, dict) and lagen.is_file():
        daten = dict(daten)
        daten["situationen"] = json.loads(lagen.read_text(encoding="utf-8"))["situationen"]
    return daten


def _lade_tabelle(pfad=None):
    """Tabelle laden — kaputt/leer ist FATAL, nicht still gruen.

    Dead-Green-Riegel (Haus-Regel "nicht-messbar nie gruen, aber Gruen muss
    erreichbar sein"): eine leere oder entkernte Tabelle wuerde `--check` sonst
    mit "0 Ziele, 0 Befunde" gruen melden, obwohl nichts geprueft wurde.

    Drei Stufen, jede aus einem Audit-Fund: Datei/JSON lesbar · FORM stimmt
    (`_pruefe_tabellen_form`, Runde 2) · es gibt ueberhaupt Ziele (Runde 1).

    Der Riegel haengt am ZIEL, nicht an der Situation (Audit-Fund Runde 1, von
    beiden Pruefern unabhaengig gefunden und am Code reproduziert): die erste
    Fassung prueft nur, ob `situationen` fehlt oder leer ist. Eine Tabelle mit
    Situationen, aber durchweg LEEREN `ziele`-Listen kam durch und meldete
    "1 Situationen · 0 Ziel-Nennungen · 0 geprueft · hart 0 · weich 0", Exit 0 —
    genau der falsch-gruene Zustand, gegen den der Riegel gebaut wurde. Geprueft
    wird deshalb die Summe aus Situations-Zielen UND Cluster-Dateien: null Ziele
    insgesamt heisst, es gibt nichts zu pruefen, und das ist kein sauberer Lauf.
    """
    if not pfad:
        try:
            stelle_erzeugnisse_bereit()
        except ErzeugnisFehler as exc:
            _fatal("ABBRUCH: %s" % exc)
    pfad = Path(pfad) if pfad else LOOKUP_TABELLE
    if not pfad.is_file():
        _fatal("FEHLER: Lookup-Tabelle fehlt: %s" % pfad)
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        daten = _mit_lagen_teil(daten, pfad)
    except ValueError as e:
        _fatal("FEHLER: Lookup-Tabelle nicht lesbar (%s): %s" % (pfad, e))
    if not isinstance(daten, dict) or not isinstance(daten.get("situationen"), list) \
            or not daten["situationen"]:
        _fatal("ABBRUCH: %s traegt keine Situationen — Tabelle leer oder entkernt. "
               "Ein Lauf ueber eine leere Tabelle waere falsch-gruen; nichts geprueft."
               % pfad.name)
    _pruefe_tabellen_form(daten, pfad)
    if not _lookup_ziele(daten):
        _fatal("ABBRUCH: %s nennt in %s Situation(en) und %s Cluster(n) KEINE einzige "
               "Ziel-Datei — es gibt nichts zu pruefen. Ein Lauf darueber waere "
               "falsch-gruen; nichts geprueft."
               % (pfad.name, len(daten["situationen"]), len(daten.get("cluster", []))))
    return daten


def _ueberholt_grund(pfad):
    """(Marker, Kopfzeilen-Nr) wenn die Datei sich SELBST fuer ueberholt erklaert.

    Gesucht wird nur im Kopf (erste `_UEBERHOLT_KOPF_ZEILEN` Zeilen nach dem
    Frontmatter). Weiter unten im Fliesstext darf "ALT seit" beliebig vorkommen —
    dort spricht das Doc ueber die Historie, nicht ueber sich selbst.
    """
    try:
        text = pfad.read_text(encoding="utf-8")
    except OSError:
        return None
    kopf = _FRONTMATTER.match(text)
    rest = text[kopf.end():] if kopf else text
    for nr, zeile in enumerate(rest.split("\n")[:_UEBERHOLT_KOPF_ZEILEN], 1):
        treffer = _UEBERHOLT.search(zeile)
        if treffer:
            # group(0): der WOERTLICH gefundene Marker. Ein Alternativ-Muster hat
            # keine einzelne tragende Gruppe mehr — group(1) waere teils None und
            # die Meldung damit blind fuer die Form, die zugeschlagen hat.
            return treffer.group(0), nr
    return None


def _lookup_ziele(daten):
    """Alle genannten Ziel-Dateien -> Liste ihrer Fundstellen in der Tabelle.

    Cluster-Dateien zaehlen mit: sie werden von der Tabelle genauso benannt und
    koennen genauso verschwinden.
    """
    ziele = {}
    for eintrag in daten.get("situationen", []):
        for name in eintrag.get("ziele", []):
            ziele.setdefault(name, []).append(eintrag.get("situation", "?"))
    for c in daten.get("cluster", []):
        for name in c.get("dateien", []):
            ziele.setdefault(name, []).append("Cluster: %s" % c.get("name", "?"))
    return ziele


def lookup_pruefen(daten, regeln_root=None):
    """(geprueft, hart, weich) — die Ampel-Regel des Verbs.

    Zwei Befund-Klassen, streng getrennt, weil sonst eine von beiden nutzlos wird:

    🔴 HART  — die genannte Datei existiert nicht. Der Lookup zeigt ins Leere;
               echter Defekt -> EX_BEFUND.
    🟡 WEICH — die Datei existiert, erklaert sich aber selbst fuer ueberholt.
               Gemeldet, aber OHNE Exit-Code.

    Warum die Trennung zwingend ist: `feedback_skill_deploy_workflow.md` traegt
    diese Selbst-Erklaerung heute schon. Waere das hart, stuende `--check` ab
    Tag eins dauerhaft auf Rot und niemand schaute mehr hin; waere es gar kein
    Befund, zeigte die Tabelle stillschweigend weiter auf eine tote Regel. So
    bleibt Gruen erreichbar, sobald jemand die eine Zeile aufloest.

    `regeln_root` wird DURCHGEREICHT statt Modul-Konstanten umzubiegen — Tests
    und Fremd-Baeume brauchen dafuer keinen Eingriff in `check`/`sync`.
    """
    wurzel = Path(regeln_root) if regeln_root else REGELN
    ziele = _lookup_ziele(daten)
    hart, weich = [], []
    wurzel_echt = wurzel.resolve()
    gefunden, doppelt = _regel_dateien(wurzel)
    for name in sorted(ziele):
        if name in doppelt:
            _fatal("ABBRUCH: Ziel %r ist als Dateiname doppelt (%s) — der reine Name ist "
                   "mehrdeutig; nichts geprueft."
                   % (name, ", ".join(sorted(p.as_posix() for p in doppelt[name]))))
        # Das Ziel wird ueber die Ordner gesucht (W-RK-5); die Tabelle bleibt bei reinen Namen.
        pfad = gefunden.get(name)
        # Zweite Schicht zum Formfehler-Riegel in `_pruefe_tabellen_form`, hier
        # mit AUFGELOESTEM Pfad statt nur mit der Schreibweise: erst hier ist die
        # Wurzel bekannt. Faengt, was eine reine Zeichen-Pruefung nicht sehen
        # kann — eine Verknuepfung (Symlink/Junction) in `regeln/`, die aus dem
        # Ordner hinauszeigt. `resolve()` folgt ihr; die Datei muss unterhalb der
        # Wurzel liegen. Ein nicht gefundener Name wird wie bisher als Pfad unmittelbar
        # in der Wurzel aufgeloest (Ausbruch ueber `..` bleibt FATAL). Auf Windows
        # vergleichen Path-Objekte gross/klein-unempfindlich, also stolpert der
        # Riegel dort nicht ueber die Schreibweise der Wurzel.
        pruef = pfad if pfad is not None else wurzel / name
        aufgeloest = pruef.resolve()
        if (aufgeloest.parent != wurzel_echt) if pfad is None else (wurzel_echt not in aufgeloest.parents):
            _fatal("ABBRUCH: Ziel %r loest nach %s auf und liegt damit NICHT in %s. "
                   "Ziele muessen Dateien in der Regel-Wurzel sein; "
                   "nichts geprueft." % (name, aufgeloest, wurzel_echt))
        if pfad is None or not pfad.is_file():
            hart.append((name, ziele[name]))
            continue
        grund = _ueberholt_grund(pfad)
        if grund:
            weich.append((name, grund[0], grund[1], ziele[name]))
    return len(ziele), hart, weich


def _ziel_status(name, wurzel):
    """Kurz-Status einer Ziel-Datei fuer die Ausgabe von `--list`/`--situation`."""
    pfad = _finde_regel(name, wurzel)
    if pfad is None or not pfad.is_file():
        return "🔴 FEHLT"
    grund = _ueberholt_grund(pfad)
    if grund:
        return "🟡 ueberholt (\"%s\", Kopfzeile %s)" % grund
    return "ok"


def _druck_situation(nr, eintrag, wurzel):
    print("%2s. %s" % (nr, eintrag.get("situation", "?")))
    for name in eintrag.get("ziele", []):
        print("      %-52s %s" % (name, _ziel_status(name, wurzel)))


def cmd_lookup(args):
    daten = _lade_tabelle(args.tabelle)
    wurzel = Path(args.regeln_root) if args.regeln_root else REGELN
    situationen = daten["situationen"]

    if args.check:
        geprueft, hart, weich = lookup_pruefen(daten, wurzel)
        print("regeln_index lookup --check — Tabelle %s (Stand %s)"
              % (args.tabelle or LOOKUP_TABELLE.name, daten.get("stand", "?")))
        print("Regel-Ordner: %s" % wurzel)
        nennungen = sum(len(e.get("ziele", [])) for e in situationen)
        print("%s Situationen · %s Ziel-Nennungen · %s eindeutige Ziel-Dateien geprueft"
              % (len(situationen), nennungen, geprueft))
        print("\n🔴 hart — genannt, aber nicht in %s vorhanden: %s" % (wurzel.name, len(hart)))
        for name, fundstellen in hart:
            print("    ! %s  <- %s" % (name, "; ".join(fundstellen)))
        print("\n🟡 weich — vorhanden, erklaert sich aber selbst fuer ueberholt: %s"
              % len(weich))
        for name, marker, zeile, fundstellen in weich:
            print("    ~ %s  (\"%s\", Kopfzeile %s)  <- %s"
                  % (name, marker, zeile, "; ".join(fundstellen)))
        if weich:
            print("      weich setzt KEINEN Exit-Code — Zeile aufloesen oder Ziel "
                  "umhaengen, dann ist der Lauf ganz sauber.")

        # Voll-Scan des brief_memory_situationen-Blocks (SYS-SKILL-SKRIPT-01
        # W5b-1a): ALLE Ziele auf Existenz pruefen — nicht nur die von einem
        # `--touches` getroffenen (das tut `memory-lookup`). Ein totes Ziel in
        # einem NIE gematchten Eintrag bliebe sonst unbemerkt. Dieselbe harte
        # Klasse wie oben (Datei fehlt -> Befund + Exit 1), weich analog.
        bm_ziele = brief_memory_ziele_roh(daten)
        bm_hart, bm_weich = [], []
        if bm_ziele:
            for name in sorted(bm_ziele):
                status, grund = brief_memory_ziel_status(name, wurzel)
                if status == "fehlt":
                    bm_hart.append((name, bm_ziele[name]))
                elif status == "ueberholt":
                    bm_weich.append((name, grund[0], grund[1], bm_ziele[name]))
            print("\nbrief_memory_situationen — %s eindeutige Ziel-Datei(en) geprueft"
                  % len(bm_ziele))
            print("🔴 hart — genannt, aber nicht in %s vorhanden: %s"
                  % (wurzel.name, len(bm_hart)))
            for name, touches in bm_hart:
                print("    ! %s  <- %s" % (name, "; ".join(touches)))
            print("🟡 weich — vorhanden, erklaert sich aber selbst fuer ueberholt: %s"
                  % len(bm_weich))
            for name, marker, zeile, touches in bm_weich:
                print("    ~ %s  (\"%s\", Kopfzeile %s)  <- %s"
                      % (name, marker, zeile, "; ".join(touches)))
        return EX_BEFUND if (hart or bm_hart) else EX_SAUBER

    if args.list:
        print("regeln_index lookup — %s Situationen (Stand %s, %s)"
              % (len(situationen), daten.get("stand", "?"), daten.get("herkunft", "?")))
        for nr, eintrag in enumerate(situationen, 1):
            _druck_situation(nr, eintrag, wurzel)
        cluster = daten.get("cluster", [])
        if cluster:
            print("\nAusserhalb der Tabelle gefuehrt (%s Cluster) — Index reicht, "
                  "Volltext nur am genannten Anlass:" % len(cluster))
            for c in cluster:
                print("  * %s: %s" % (c.get("name", "?"), ", ".join(c.get("dateien", []))))
                print("      %s" % c.get("wann_volltext", "?"))
        return EX_SAUBER

    # --situation
    nadel = _such_normal(args.situation)
    treffer = [(i, e) for i, e in enumerate(situationen, 1)
               if nadel in _such_normal(e.get("situation", ""))]
    if not treffer:
        # Ausdruecklich MELDEN statt leer enden — ein stiller Nulltreffer sieht
        # aus wie "es gibt keine Regel dazu" und ist damit gefaehrlicher als ein
        # Fehlschlag, den man sieht.
        print("regeln_index lookup — kein Treffer fuer %r in %s Situationen."
              % (args.situation, len(situationen)))
        print("Alle Zeilen zeigen: `regeln_index.py lookup --list`")
        return EX_SAUBER
    print("regeln_index lookup — %s von %s Situationen treffen auf %r:"
          % (len(treffer), len(situationen), args.situation))
    for nr, eintrag in treffer:
        _druck_situation(nr, eintrag, wurzel)
    return EX_SAUBER


# ===========================================================================
# brief_memory — Touch -> Memory-Bullets (SYS-SKILL-SKRIPT-01 W5b-1a, Bauteil 1)
# ===========================================================================
# Der ks-brief-build-Skill (Schritt 3, SKILL.md-Tabelle) bildet erwartete
# Datei-Touches auf Memory-Bullets ab. Diese Zuordnung war Prosa im Skill; als
# DATEN + Programm (`brief_preflight.py memory-lookup`) faellt ein totes Ziel auf.
# Der neue Top-Level-Schluessel `brief_memory_situationen` liegt GETRENNT von
# `situationen` (den `lookup`/`--check` liest) — die beiden Tabellen teilen die
# Datei, nicht die Semantik. Lade- und Match-Logik werden hier WIEDERVERWENDET
# (`_such_normal`, `_ziel_formfehler`), nicht in brief_preflight kopiert.

BRIEF_MEMORY_KEY = "brief_memory_situationen"


class BriefMemoryFehler(Exception):
    """Trennt IO ('io') von Form-/Leere-Defekt ('tabelle').

    brief_preflight bildet die Kategorie auf seinen Exit-Vertrag ab (io -> 3,
    tabelle -> 2). Darum KEIN `_fatal` hier (das wuerfe pauschal EX_FEHLER=2 und
    verwischte die Unterscheidung, die der aufrufende Vertrag braucht)."""

    def __init__(self, kategorie, meldung):
        self.kategorie = kategorie
        super().__init__(meldung)


def lade_brief_memory(pfad=None):
    """Die `brief_memory_situationen`-Tabelle laden + FORM pruefen.

    Dead-Green-Riegel wie `_lade_tabelle`, aber mit zwei getrennten Fehlerklassen
    (siehe BriefMemoryFehler). Leer/entkernt/formkaputt ist NIE ein stiller
    Nulllauf. Ein Eintrag ohne `immer:true` MUSS eine nicht-leere `match`-Liste
    tragen — sonst kann er nie ausgewaehlt werden und waere toter Ballast."""
    if not pfad:
        try:
            stelle_erzeugnisse_bereit()
        except ErzeugnisFehler as exc:
            raise BriefMemoryFehler("io", str(exc))
    pfad = Path(pfad) if pfad else LOOKUP_TABELLE
    if not pfad.is_file():
        raise BriefMemoryFehler("io", "Lookup-Tabelle fehlt: %s" % pfad)
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BriefMemoryFehler("io", "Lookup-Tabelle nicht lesbar (%s): %s" % (pfad, exc))
    # Valides JSON, das aber kein Objekt ist (z.B. `[]`), wuerde sonst am
    # folgenden `.get()` mit AttributeError abstuerzen — der Aufrufer faengt nur
    # BriefMemoryFehler. Als Form-Defekt (kategorie 'tabelle') melden -> exit 2.
    if not isinstance(daten, dict):
        raise BriefMemoryFehler(
            "tabelle", "%s ist kein JSON-Objekt, sondern %s — Tabelle kaputt."
            % (pfad.name, type(daten).__name__))
    eintraege = daten.get(BRIEF_MEMORY_KEY)
    if not isinstance(eintraege, list) or not eintraege:
        raise BriefMemoryFehler(
            "tabelle", "%s fehlt, ist leer oder kein Array — Tabelle entkernt; "
            "ein Lauf darueber waere falsch-gruen." % BRIEF_MEMORY_KEY)
    for nr, e in enumerate(eintraege):
        stelle = "%s[%s]" % (BRIEF_MEMORY_KEY, nr)
        if not isinstance(e, dict):
            raise BriefMemoryFehler("tabelle", "%s kein Objekt, sondern %s"
                                    % (stelle, type(e).__name__))
        ziele = e.get("ziele", [])
        if not isinstance(ziele, list) or not ziele or \
                not all(isinstance(z, str) and z.strip() for z in ziele):
            raise BriefMemoryFehler(
                "tabelle", "%s: `ziele` ist keine Liste nicht-leerer Dateinamen" % stelle)
        for z in ziele:
            grund = _ziel_formfehler(z)
            if grund:
                raise BriefMemoryFehler("tabelle", "%s: Ziel %r %s" % (stelle, z, grund))
        if not e.get("immer"):
            match = e.get("match", [])
            if not isinstance(match, list) or not match or \
                    not all(isinstance(m, str) and m.strip() for m in match):
                raise BriefMemoryFehler(
                    "tabelle", "%s: Eintrag ohne `immer:true` braucht eine nicht-leere "
                    "`match`-Liste (sonst nie auswaehlbar)." % stelle)
    return eintraege


def match_brief_memory(eintraege, touches):
    """Ausgewaehlte Eintraege in Tabellen-Reihenfolge.

    `immer:true` immer; sonst wenn ein normalisierter `match`-Teilstring im
    normalisierten `touches` steckt (gross/klein- und umlaut-tolerant, wie die
    Situations-Suche des `lookup`-Verbs)."""
    norm = _such_normal(touches or "")
    ausgewaehlt = []
    for e in eintraege:
        if e.get("immer"):
            ausgewaehlt.append(e)
            continue
        if any(_such_normal(m) in norm for m in e.get("match", [])):
            ausgewaehlt.append(e)
    return ausgewaehlt


def brief_memory_ziele_roh(daten):
    """{ziel: [touch-Labels]} aus dem brief_memory_situationen-Block — ROH.

    Fuer den Voll-Scan in `lookup --check`: dort ist die Tabelle bereits ueber
    `_lade_tabelle` (situationen-Zweig) geladen; dieser Block wird NICHT ueber
    `lade_brief_memory` streng geprueft, sondern nur nach existierenden Zielen
    abgesucht. Nicht-Objekte/leere Namen werden still uebergangen (der strenge
    Form-Riegel ist `lade_brief_memory` beim `memory-lookup`-Pfad)."""
    ziele = {}
    for e in daten.get(BRIEF_MEMORY_KEY, []) or []:
        if not isinstance(e, dict):
            continue
        for name in e.get("ziele", []) or []:
            if isinstance(name, str) and name.strip():
                ziele.setdefault(name, []).append(e.get("touch", "?"))
    return ziele


def brief_memory_ziel_status(name, regeln_root=None):
    """Kurz-Status einer Ziel-Memory: 'fehlt' (hart) / 'ueberholt' (weich) / 'ok'.

    Wiederverwendung von `_ueberholt_grund` — dieselbe Selbst-Abmeldung-Erkennung
    wie `lookup --check`. Die harte Unterscheidung (existiert die Datei?) traegt
    den Dead-Green-Riegel von `memory-lookup`."""
    wurzel = Path(regeln_root) if regeln_root else REGELN
    pfad = _finde_regel(name, wurzel)
    if pfad is None or not pfad.is_file():
        return "fehlt", None
    grund = _ueberholt_grund(pfad)
    if grund:
        return "ueberholt", grund
    return "ok", None


# ===========================================================================
# erzeugen — Verzeichnis, Wegweiser, Uebersicht und Lagen-Tabelle aus den Koepfen
# ===========================================================================
# SYS-REGELKARTE-01 W-RK-3. Quelle ist allein der Kopf jeder Datei in `regeln/`
# (Form: regeln/bei-regel-kern-und-memory-pflege/regel_regeln_schreiben_kopf_kern_aufnahme_2026-11-15_ticket-1978.md, „Kopf einer Regel-Datei“). Vier
# Ergebnisse, alle aus denselben Koepfen, nichts davon wird von Hand gepflegt:
#   (a) die Eintrags-Liste von regeln/MEMORY.md (Kopf-Prosa davor und Archiv-Block
#       dahinter bleiben zeichengleich),
#   (b) je Lage ein Wegweiser (regeln/_wegweiser/<lage>.md),
#   (c) Hans' Uebersicht (Ordner, Lagen-Baum, Verweise A -> B),
#   (d) der Schluessel `situationen` von scripts/regeln_lookup.json (alle anderen
#       Schluessel bleiben Zeichen fuer Zeichen stehen).
# Werkzeug-Papiere (Kopf mit `art`, ohne `lagen`) erscheinen nur in der Uebersicht.

WEGWEISER_ORDNER = REGELN / "_wegweiser"
UEBERSICHT_NAME = "REFERENZ_Regelkarte-Uebersicht.md"
ERZEUGT_MARKE = "erzeugt von `regeln_index.py erzeugen`, nicht von Hand ändern"
# Prioritaets-Praefix der Eintrags-Liste: P2 ist der Standard und traegt keinen.
_BINDUNG_PRAEFIX = {"P0": "**[P0]** ", "P1": "**[P1]** ", "P2": "", "P3": "**[P3]** "}
# Dateiname-Muster fuer Verweise im Text; Pfad-Anteil wird in `_verweis_ziel` entschieden.
# Der Name muss vollstaendig sein: direkt danach kein Wortzeichen und kein `.` + Wortzeichen
# (`regel.md.bak`, `regel.mdx`); ein Satzpunkt nach `.md` bleibt erlaubt.
_VERWEIS_MD = re.compile(r"(?:[\w.\-]+[/\\])*[\w.\-]+\.md(?!\w|\.\w)")


def _einzeilig(text):
    return " ".join(str(text).split())


def _lese_regel_koepfe(wurzel):
    """({datei: kopf-dict} der Regeln, {datei: kopf-dict} der Werkzeug-Papiere, {datei: text}).

    Gelesen werden alle *.md unter `wurzel` (rekursiv ueber `_regel_pfade`, ohne MEMORY.md, ohne
    `_archive`- und `_wegweiser`-Ordner; die Schluessel sind die Dateinamen). Eine Datei ohne lesbaren
    Kopf, mit beidem (`lagen` und `art`) oder mit keinem von beiden ist FATAL: das
    Verzeichnis darf keine Datei still weglassen. Ein doppelter Dateiname ist ebenfalls FATAL.
    """
    try:
        import yaml
    except ImportError as exc:
        _fatal("FEHLER: erzeugen nicht moeglich — Abhaengigkeit fehlt: %s" % exc)
    regeln, papiere, texte = {}, {}, {}
    _gefunden, doppelt = _regel_dateien(wurzel)
    if doppelt:
        _fatal("ABBRUCH: doppelte Dateinamen (%s) — der Name ist mehrdeutig; nichts geschrieben."
               % "; ".join("%s: %s" % (n, ", ".join(sorted(p.as_posix() for p in doppelt[n])))
                           for n in sorted(doppelt)))
    for pfad in _regel_pfade(wurzel):
        text = _lies_roh(pfad).replace("\r\n", "\n")
        match = _FRONTMATTER.match(text)
        if not match:
            _fatal("ABBRUCH: %s hat keinen Frontmatter-Kopf — nichts geschrieben." % pfad.name)
        try:
            kopf = yaml.safe_load(match.group(1))
        except yaml.YAMLError as exc:
            _fatal("ABBRUCH: %s: Kopf ist kein gueltiges YAML (%s) — nichts geschrieben."
                   % (pfad.name, _einzeilig(exc)))
        if not isinstance(kopf, dict):
            _fatal("ABBRUCH: %s: Kopf ist kein Feld-Verzeichnis — nichts geschrieben." % pfad.name)
        for feld in ("name", "description"):
            if not isinstance(kopf.get(feld), str) or not kopf[feld].strip():
                _fatal("ABBRUCH: %s: Feld `%s` fehlt oder ist kein Text — nichts geschrieben."
                       % (pfad.name, feld))
        hat_lagen, hat_art = "lagen" in kopf, "art" in kopf
        if hat_lagen == hat_art:
            _fatal("ABBRUCH: %s: Kopf traegt %s — genau eines von `lagen` (Regel) und `art` "
                   "(Werkzeug-Papier) ist verlangt; nichts geschrieben."
                   % (pfad.name, "beides" if hat_lagen else "weder `lagen` noch `art`"))
        if hat_lagen:
            lagen = kopf["lagen"]
            if not isinstance(lagen, list) or not lagen or \
                    not all(isinstance(l, str) and l.strip() for l in lagen):
                _fatal("ABBRUCH: %s: `lagen` ist keine Liste nicht-leerer Texte — nichts "
                       "geschrieben." % pfad.name)
            if kopf.get("bindung") not in _BINDUNG_PRAEFIX:
                _fatal("ABBRUCH: %s: `bindung` ist nicht P0/P1/P2/P3 — nichts geschrieben."
                       % pfad.name)
            regeln[pfad.name] = kopf
        else:
            papiere[pfad.name] = kopf
        texte[pfad.name] = text[match.end():]
    return regeln, papiere, texte


def _verweis_ziel(treffer, bekannt, orte=None):
    """Dateiname in `regeln/`, auf den `treffer` zeigt — oder None.

    Ohne Pfad: blosser Dateiname. Mit Pfad zaehlt nur `./x.md`, `regeln/x.md` und
    `…/regeln/x.md`; ein gleichnamiger Pfad in einem anderen Ordner ist kein Verweis.
    Mit `orte` ({name: Pfad ab regeln/}) zaehlt zusaetzlich der Pfad der Datei in ihrem Ordner:
    `<ordner>/x.md` und `regeln/<ordner>/x.md`.
    """
    treffer = treffer.replace("\\", "/")
    if "/" in treffer:
        pfad, name = treffer.rsplit("/", 1)
        ordner = orte[name].rsplit("/", 1)[0] if orte and name in orte and "/" in orte[name] else None
        im_ordner = ordner is not None and (pfad == ordner or pfad == "regeln/" + ordner
                                            or pfad.endswith("/regeln/" + ordner))
        if not im_ordner and pfad not in (".", "regeln") and not pfad.endswith("/regeln"):
            return None
    else:
        name = treffer
    return name if name in bekannt else None


def _verweise(texte, bekannt, orte=None):
    """Sortierte Liste (von, nach): Datei `von` nennt im Text die Datei `nach` (nie sich selbst)."""
    kanten = set()
    for von, text in texte.items():
        for treffer in _VERWEIS_MD.findall(text):
            nach = _verweis_ziel(treffer, bekannt, orte)
            if nach and nach != von:
                kanten.add((von, nach))
    return sorted(kanten)


def _lagen_zu_regeln(regeln):
    """{lage: [datei, ...]} — Lagen und Dateien jeweils sortiert (stabile Reihenfolge)."""
    aus = {}
    for datei in sorted(regeln):
        for lage in regeln[datei]["lagen"]:
            if datei not in aus.setdefault(lage, []):
                aus[lage].append(datei)
    return {lage: aus[lage] for lage in sorted(aus, key=lambda l: (_such_normal(l), l))}


def _eintrags_liste(regeln, orte=None):
    """Eintrags-Liste, sortiert nach Dateiname (unabhaengig von Merge-Reihenfolge).

    Das Ziel der Zeile ist der Pfad ab `regeln/` (`orte`: {name: Pfad}); flache Dateien bleiben
    beim reinen Namen.
    """
    zeilen = []
    for datei in sorted(regeln):
        kopf = regeln[datei]
        titel = _einzeilig(kopf["name"]).replace("]", "\\]")
        zeilen.append("- %s[%s](%s) — %s" % (
            _BINDUNG_PRAEFIX[kopf["bindung"]], titel, (orte or {}).get(datei, datei),
            _einzeilig(kopf["description"])))
    return zeilen


def _verzeichnis_neu(alt, eintraege):
    """Verzeichnis-Text mit neu erzeugter Eintrags-Liste; Prosa davor, Archiv dahinter bleiben."""
    kopf_und_liste, archiv = _index_teile(alt)
    cr = "\r" if _zeilenende(alt) == "\r\n" else ""
    erste = next((i for i, z in enumerate(kopf_und_liste) if re.match(r"^- ", z)), None)
    ende = len(kopf_und_liste)
    while ende > 0 and not kopf_und_liste[ende - 1].strip():
        ende -= 1
    # Ohne bisherigen Listenpunkt wird die Liste hinter die Prosa gesetzt.
    prosa = kopf_und_liste[:erste] if erste is not None else kopf_und_liste[:ende] + [cr, cr]
    return "\n".join(prosa + [e + cr for e in eintraege] + kopf_und_liste[ende:] + archiv)


def _lage_slug(lage, belegt):
    """Dateiname eines Wegweisers: ASCII-Kurzform der Lage, bei Gleichheit mit -2, -3 …"""
    slug = re.sub(r"[^a-z0-9]+", "-", _such_normal(lage)).strip("-")[:60].strip("-") or "lage"
    kandidat, nr = slug, 2
    while kandidat in belegt:
        kandidat = "%s-%s" % (slug, nr)
        nr += 1
    belegt.add(kandidat)
    return kandidat + ".md"


def _wegweiser_text(lage, dateien, regeln, orte=None):
    """Text eines Wegweisers: erste Zeile `# <Lage>`, je Regel Bindung, Name, Beschreibung, Pfad ab regeln/."""
    zeilen = ["# " + lage, "", "<!-- " + ERZEUGT_MARKE + " -->", ""]
    for datei in dateien:
        kopf = regeln[datei]
        zeilen.append("- [%s] %s — %s (`%s`)" % (
            kopf["bindung"], _einzeilig(kopf["name"]), _einzeilig(kopf["description"]),
            (orte or {}).get(datei, datei)))
    return "\n".join(zeilen) + "\n"


def _wegweiser_texte(lagen_regeln, regeln, orte=None):
    """{dateiname: text}; eine Lage je Wegweiser (`_wegweiser_text`), Namen ueber `_lage_slug`."""
    belegt, aus = set(), {}
    for lage, dateien in lagen_regeln.items():
        aus[_lage_slug(lage, belegt)] = _wegweiser_text(lage, dateien, regeln, orte)
    return aus


# Beschreibungs-Budget je Regel in einem Wegweiser. Wert 160 Zeichen; Quelle: PO-Plugin
# `po_regeln.py` (Konstante fuer die Kurzbeschreibung) und Memo „PO-Mechanik", uebernommen im
# BAUPLAN SYS-REGELORDNER-01 O3. Konsequenz: nur die Warnzeile unten — kein Abbruch, und der
# Erzeuger kuerzt keinen Text; die Lage bleibt unveraendert geschrieben.
BESCHREIBUNG_BUDGET = 160


def _groessen_warnungen(lagen_regeln, regeln, orte=None):
    """Warnzeilen je Lage ueber ihrer Warn-Schwelle (Lage, Ist-Wert, Schwelle); kuerzt nie.

    Schwelle = Darstellungs-Untergrenze der Lage + `BESCHREIBUNG_BUDGET` je Regel. Die
    Untergrenze ist die gemessene Groesse des Wegweisers mit leeren Beschreibungen (Namen, Pfade,
    Bindungen — nicht festgeschrieben, sondern im Lauf gerechnet), damit nur die Beschreibungen
    gegen das Budget zaehlen. Weil die Untergrenze in Ist und Schwelle gleich eingeht, prueft die
    Schwelle den Mittelwert der Beschreibungslaenge einer Lage gegen das Budget; eine Lage mit
    wenigen sehr langen Beschreibungen faellt damit genauso auf wie eine mit vielen etwas zu
    langen. Rechnung in Zeichen (wie die Wegweiser-Zeile), nicht in Bytes (Umlaute).
    """
    ohne_beschreibung = {datei: dict(kopf, description="") for datei, kopf in regeln.items()}
    warnungen = []
    for lage, dateien in lagen_regeln.items():
        ist = len(_wegweiser_text(lage, dateien, regeln, orte))
        untergrenze = len(_wegweiser_text(lage, dateien, ohne_beschreibung, orte))
        schwelle = untergrenze + BESCHREIBUNG_BUDGET * len(dateien)
        if ist > schwelle:
            warnungen.append(
                "WARNUNG: Lage `%s` ist %s Zeichen gross, ihre Warn-Schwelle ist %s "
                "(Darstellungs-Untergrenze %s + %s Zeichen fuer jede der %s Regeln). "
                "Nur eine Warnung — nichts gekuerzt, nichts abgebrochen."
                % (lage, ist, schwelle, untergrenze, BESCHREIBUNG_BUDGET, len(dateien)))
    return warnungen


def _uebersicht_text(wurzel, regeln, papiere, lagen_regeln, kanten, stempel=None):
    wurzel = Path(wurzel)
    archiv = wurzel / wurzeln.ARCHIV_ORDNER
    n_archiv = sum(1 for p in archiv.rglob("*") if p.is_file()) if archiv.is_dir() else 0
    z = ["# Regelkarte — Übersicht über alle Regel- und Gedächtnis-Dateien", "",
         "<!-- " + ERZEUGT_MARKE + " -->"]
    if stempel:
        z.append("<!-- eingabe-stempel: %s -->" % stempel)
    z += ["",
         "Quelle: die Köpfe der Dateien in `regeln/`. Ein Lauf von "
         "`python scripts/regeln_index.py erzeugen` schreibt diese Datei, das Verzeichnis "
         "`regeln/MEMORY.md`, die Wegweiser je Lage und den Lagen-Teil "
         "`scripts/regeln_lagen.json` neu.", "",
         "## Ordner", "",
         "- `regeln/`: %s Dateien (%s Regeln mit Lage und Bindung, %s Werkzeug-Papiere mit Art)"
         % (len(regeln) + len(papiere), len(regeln), len(papiere)),
         "- `regeln/_wegweiser/`: %s Wegweiser, einer je Lage" % len(lagen_regeln),
         "- `regeln/%s/`: %s archivierte Dateien (nicht ausgewertet)" % (wurzeln.ARCHIV_ORDNER, n_archiv),
         "- Verweise zwischen den Dateien: %s" % len(kanten), "",
         "## Baum: Lage und ihre Regeln", ""]
    for lage, dateien in lagen_regeln.items():
        z.append("- %s (%s)" % (lage, len(dateien)))
        for datei in dateien:
            z.append("  - `%s` [%s]" % (datei, regeln[datei]["bindung"]))
    z += ["", "## Alle Regeln (Bindung, Lagen)", "",
          "| Datei | Bindung | Lagen |", "| --- | --- | --- |"]
    for datei in sorted(regeln):
        z.append("| `%s` | %s | %s |" % (datei, regeln[datei]["bindung"],
                                         "; ".join(_einzeilig(l) for l in regeln[datei]["lagen"])))
    z += ["", "## Werkzeug-Papiere (keine Regeln)", "", "| Datei | Art |", "| --- | --- |"]
    for datei in sorted(papiere):
        z.append("| `%s` | %s |" % (datei, _einzeilig(papiere[datei]["art"])))
    z += ["", "## Wer auf wen verweist", "",
          "Eine Zeile je Verweis: die erste Datei nennt die zweite im Text (Dateiname oder "
          "Markdown-Link).", "", "```"]
    z += ["%s → %s" % kante for kante in kanten]
    z += ["```"]
    return "\n".join(z) + "\n"


def _tabelle_neu(alt, lagen_regeln):
    """Tabellen-Text mit neu erzeugtem Schluessel `situationen`; alles andere Zeichen fuer Zeichen."""
    neu = [{"situation": lage, "ziele": list(dateien)} for lage, dateien in lagen_regeln.items()]
    treffer = re.search(r'^([ \t]*)"situationen"[ \t]*:[ \t]*', alt, re.M)
    if not treffer:
        _fatal("ABBRUCH: Schluessel `situationen` steht nicht in der Tabelle — nichts geschrieben.")
    try:
        _wert, ende = json.JSONDecoder().raw_decode(alt, treffer.end())
    except ValueError as exc:
        _fatal("ABBRUCH: Tabelle nicht lesbar (%s) — nichts geschrieben." % exc)
    einzug = treffer.group(1)
    block = json.dumps(neu, indent=2, ensure_ascii=False).replace("\n", "\n" + einzug)
    return alt[:treffer.end()] + block + alt[ende:]


def _neu_schreiben(ziel, inhalt, gelesen):
    """Datei atomar anlegen oder ersetzen; True wenn sich Bytes geaendert haben.

    `gelesen` ist der Stand, aus dem `inhalt` berechnet wurde (None = Datei gab es nicht).
    Er bleibt bis zum Austausch die Vergleichsbasis des Verlust-Riegels.
    """
    import os
    import tempfile
    ziel = Path(ziel)
    if gelesen is not None:
        if gelesen == inhalt:
            return False
        _atomar_schreiben(ziel, inhalt, gelesen)
        return True
    if ziel.exists():
        _fatal("ABBRUCH: %s ist seit dem Lesen neu entstanden (anderer Lauf/Set war "
               "schneller). Nichts geschrieben." % ziel.name)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(ziel.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(inhalt)
        os.replace(tmp, str(ziel))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return True


QUELLEN_NAME = "regeln_quellen"
LAGEN_NAME = "regeln_lagen.json"
KOPF_QUELLE = "MEMORY_kopf.md"
ARCHIV_QUELLE = "MEMORY_archiv.md"
_STEMPEL_ZEILE = re.compile(r"^<!-- eingabe-stempel: ([0-9a-f]{64}) -->$", re.M)


class ErzeugnisFehler(Exception):
    """Eine Eingabe der Erzeugnisse fehlt oder ist unbrauchbar; die Meldung nennt die Datei."""


def _quellen_ordner(tabelle):
    return Path(tabelle).parent / QUELLEN_NAME


def _lagen_pfad(tabelle):
    return Path(tabelle).parent / LAGEN_NAME


def _uebersicht_pfad():
    # Die Regelkarte ist ein Papier: KS_PAPIER_ROOT, sonst der Arbeitsbaum (Vertrag §7.1), nie der
    # Code-Baum aus `__file__`. Nur ein UMGEBOGENES REPO_ROOT (`worker_regeln`, `hygiene_checks`) ist
    # ein ausdruecklich gewaehlter Baum und geht als Parameter durch.
    gewaehlt = None if REPO_ROOT == _CODE_BAUM else str(REPO_ROOT)
    return Path(wurzeln.papier_basis(workspace_root=gewaehlt)) / wurzeln.PAPIER_DOCS / "referenz" / UEBERSICHT_NAME


def _lies_quellen(ordner):
    """{Name: Text} von Kopf- und Archiv-Quelle des Verzeichnisses; fehlt eine, nennt der Fehler ihren Namen."""
    aus = {}
    for name in (KOPF_QUELLE, ARCHIV_QUELLE):
        pfad = Path(ordner) / name
        if not pfad.is_file():
            raise ErzeugnisFehler("Quelle %s fehlt (erwartet in %s)" % (name, ordner))
        # LF-normalisiert: ein CRLF-Checkout (core.autocrlf=true) soll das Erzeugnis nicht
        # in CRLF-Zeilen setzen und jeden Lauf als geaendert melden (#2304 W2).
        aus[name] = _lies_roh(pfad).replace(chr(13) + chr(10), chr(10))
    return aus


def _eingabe_stempel(wurzel, quellen_ordner):
    """SHA-256 ueber alle Erzeuger-Eingaben: Regel-Dateien (Pfad + Bytes), Zahl der Archiv-Dateien,
    alle Quellen-Dateien und dieses Skript. Handgepflegte Teile der Tabelle zaehlen nicht."""
    import hashlib
    h = hashlib.sha256()

    def _teil(name, daten):
        # LF-normalisiert: derselbe Stempel im CRLF-Checkout (core.autocrlf=true) wie im LF-Stand.
        daten = daten.replace(bytes((13, 10)), bytes((10,)))
        h.update(name.encode("utf-8") + b"\0" + str(len(daten)).encode("ascii") + b"\0" + daten)

    wurzel = Path(wurzel)
    for pfad in _regel_pfade(wurzel):
        _teil("regel:" + _rel(pfad, wurzel), pfad.read_bytes())
    archiv = wurzel / wurzeln.ARCHIV_ORDNER
    n_archiv = sum(1 for p in archiv.rglob("*") if p.is_file()) if archiv.is_dir() else 0
    _teil("archiv-zahl", str(n_archiv).encode("ascii"))
    quellen = Path(quellen_ordner)
    for pfad in sorted(p for p in quellen.rglob("*") if p.is_file()):
        _teil("quelle:" + pfad.relative_to(quellen).as_posix(), pfad.read_bytes())
    _teil("erzeuger", Path(__file__).read_bytes())
    return h.hexdigest()


def _verzeichnis_aus_quellen(kopf, eintraege, archiv):
    """Verzeichnis-Text: Kopf-Quelle, erzeugte Liste, Archiv-Quelle (in dieser Reihenfolge)."""
    archiv = archiv.lstrip("\n")
    if not archiv.endswith("\n"):
        archiv += "\n"
    return kopf.rstrip("\n") + "\n\n" + "\n".join(eintraege) + "\n\n" + archiv


def _lagen_text(lagen_regeln):
    neu = [{"situation": lage, "ziele": list(dateien)} for lage, dateien in lagen_regeln.items()]
    return json.dumps({"situationen": neu}, indent=2, ensure_ascii=False) + "\n"


def _erzeugnisse_berechnen(wurzel, quellen, stempel):
    """Alle Erzeugnis-Texte aus Regel-Koepfen und Quellen; schreibt nichts."""
    regeln, papiere, texte = _lese_regel_koepfe(wurzel)
    # Sperre (W-RK-5 E1): ohne eine einzige Regel wuerden die Erzeugnisse still geleert.
    if not regeln:
        raise ErzeugnisFehler(
            "unter %s wurde keine einzige Regel gefunden (Archiv und Wegweiser zaehlen nicht) "
            "- die Erzeugnisse wuerden geleert" % wurzel)
    orte = {pfad.name: _rel(pfad, wurzel) for pfad in _regel_pfade(wurzel)}
    lagen_regeln = _lagen_zu_regeln(regeln)
    kanten = _verweise(texte, set(texte), orte)
    return {
        "regeln": regeln, "papiere": papiere, "orte": orte,
        "lagen_regeln": lagen_regeln, "kanten": kanten,
        "verzeichnis": _verzeichnis_aus_quellen(
            quellen[KOPF_QUELLE], _eintrags_liste(regeln, orte), quellen[ARCHIV_QUELLE]),
        "lagen": _lagen_text(lagen_regeln),
        "uebersicht": _uebersicht_text(wurzel, regeln, papiere, lagen_regeln, kanten, stempel),
    }


def stelle_erzeugnisse_bereit():
    """Verzeichnis, Regelkarte und Lagen-Teil bereitstellen, wenn sie fehlen oder veraltet sind.

    Veraltet heisst: der Eingabe-Stempel in der Regelkarte weicht vom heutigen ab. Geschrieben werden
    nur die drei nicht eingecheckten Erzeugnisse, nie Wegweiser oder Tabelle. Die Regelkarte kommt
    zuletzt: ein abgebrochener Lauf laesst den Stempel fehlen und wird beim naechsten Mal wiederholt.
    Fehlt eine Quelle, wirft die Funktion `ErzeugnisFehler` mit dem Dateinamen. True = neu erzeugt.
    """
    ordner = _quellen_ordner(LOOKUP_TABELLE)
    lagen = _lagen_pfad(LOOKUP_TABELLE)
    uebersicht = _uebersicht_pfad()
    _lies_quellen(ordner)
    stempel = _eingabe_stempel(REGELN, ordner)
    if INDEX.is_file() and lagen.is_file() and uebersicht.is_file():
        treffer = _STEMPEL_ZEILE.search(_lies_roh(uebersicht))
        if treffer and treffer.group(1) == stempel:
            return False
    # Ein Schreibweg: derselbe Erzeuger wie `erzeugen --nur-nicht-eingecheckt` (Erzeugt-Marken-Pruefung,
    # Form-Gegenpruefung, atomares Schreiben); seine Ausgabe und sein `_fatal` werden hier zu `ErzeugnisFehler`.
    aus, fehler = io.StringIO(), io.StringIO()
    args = argparse.Namespace(regeln_root=None, verzeichnis=None, tabelle=None, wegweiser_ordner=None,
                              uebersicht=None, dry_run=False, nur_nicht_eingecheckt=True)
    try:
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(fehler):
            cmd_erzeugen(args)
    except SystemExit as exc:
        grund = " ".join(fehler.getvalue().split()) or "Exit %s" % exc.code
        raise ErzeugnisFehler(grund) from exc
    return True


def cmd_erzeugen(args):
    wurzel = Path(args.regeln_root) if args.regeln_root else REGELN
    verzeichnis = Path(args.verzeichnis) if args.verzeichnis else INDEX
    tabelle = Path(args.tabelle) if args.tabelle else LOOKUP_TABELLE
    wegweiser = Path(args.wegweiser_ordner) if args.wegweiser_ordner else WEGWEISER_ORDNER
    uebersicht = Path(args.uebersicht) if args.uebersicht else _uebersicht_pfad()
    nur_nicht_eingecheckt = bool(getattr(args, "nur_nicht_eingecheckt", False))
    if not tabelle.is_file():
        _fatal("FEHLER: %s fehlt: %s" % (tabelle.name, tabelle))
    lagen = _lagen_pfad(tabelle)

    try:
        quellen_ordner = _quellen_ordner(tabelle)
        quellen = _lies_quellen(quellen_ordner)
        stempel = _eingabe_stempel(wurzel, quellen_ordner)
        erg = _erzeugnisse_berechnen(wurzel, quellen, stempel)
    except ErzeugnisFehler as exc:
        _fatal("ABBRUCH: %s - nichts geschrieben." % exc)
    regeln, papiere = erg["regeln"], erg["papiere"]
    lagen_regeln, kanten = erg["lagen_regeln"], erg["kanten"]

    # Gegenpruefung vor dem Schreiben: die Form der Tabelle samt neuem Lagen-Teil stimmt.
    alt_tab = _lies_roh(tabelle)
    try:
        form = json.loads(alt_tab)
    except ValueError as exc:
        _fatal("ABBRUCH: Tabelle nicht lesbar (%s) - nichts geschrieben." % exc)
    form["situationen"] = json.loads(erg["lagen"])["situationen"]
    _pruefe_tabellen_form(form, tabelle)

    veraltet = []
    if nur_nicht_eingecheckt:
        wege = {}
    else:
        wege = _wegweiser_texte(lagen_regeln, regeln, erg["orte"])
        # Veraltete Wegweiser (Lage gibt es nicht mehr) sind eigene erzeugte Dateien; sie werden
        # nicht geloescht (Loeschungs-Tor), sondern nach `_veraltet/` verschoben. Erkannt nur an
        # der Erzeugt-Marke, nie eine fremde Datei im Ordner.
        if wegweiser.is_dir():
            for pfad in sorted(wegweiser.glob("*.md")):
                if pfad.name not in wege and ERZEUGT_MARKE in _lies_roh(pfad):
                    veraltet.append(pfad)

    geaendert = []
    if args.dry_run:
        print("DRY-RUN — nichts geschrieben.")
    plan = [(verzeichnis, erg["verzeichnis"]), (lagen, erg["lagen"])]
    plan += [(wegweiser / name, text) for name, text in wege.items()]
    plan += [(uebersicht, erg["uebersicht"])]
    # Lesestand je Ziel einmal festhalten; er bleibt bis zum Austausch Vergleichsbasis.
    stand = {pfad: (_lies_roh(pfad) if pfad.is_file() else None) for pfad, _inhalt in plan}
    for pfad, _inhalt in plan:
        if pfad not in (verzeichnis, lagen) and stand[pfad] is not None \
                and ERZEUGT_MARKE not in stand[pfad]:
            _fatal("ABBRUCH: %s ist nicht von `erzeugen` erzeugt (Erzeugt-Marke fehlt) — "
                   "fremder Inhalt wird nicht ersetzt. Nichts geschrieben." % pfad)
    # Vorpruefung: hat sich irgendein Ziel seit dem Lesen geaendert, wird nichts geschrieben.
    # Danach wird jede Zieldatei einzeln atomar ersetzt; es gibt keine Ruecknahme. Bricht ein
    # Lauf mittendrin ab, stellt ein erneuter Lauf den vollstaendigen Stand her (idempotent).
    for pfad, _inhalt in plan:
        jetzt = _lies_roh(pfad) if pfad.is_file() else None
        if jetzt != stand[pfad]:
            _fatal("ABBRUCH: %s hat sich waehrend des Laufs geaendert (anderer Lauf/Set). "
                   "Nichts geschrieben." % pfad)
    for pfad, inhalt in plan:
        # Nur Zeilenenden verschieden (Checkout mit core.autocrlf=true legt CRLF in den
        # Arbeitsbaum, der Erzeuger schreibt LF): kein inhaltlicher Unterschied, nicht
        # neu schreiben - sonst traegt jeder PR-Diff alle Wegweiser (#2304 W2, CI-Windows).
        if stand[pfad] is None or stand[pfad].replace(chr(13) + chr(10), chr(10)) != inhalt:
            geaendert.append(pfad)
            if not args.dry_run:
                _neu_schreiben(pfad, inhalt, stand[pfad])
    for pfad in veraltet:
        geaendert.append(pfad)
        if not args.dry_run:
            import os
            archiv = wegweiser / "_veraltet"
            archiv.mkdir(parents=True, exist_ok=True)
            # Ein frueherer Archiv-Stand gleichen Namens wird nie ueberschrieben.
            ziel, n = archiv / pfad.name, 1
            while ziel.exists():
                ziel = archiv / ("%s.%s%s" % (pfad.stem, n, pfad.suffix))
                n += 1
            os.rename(str(pfad), str(ziel))
    print("regeln_index erzeugen — %s Regeln, %s Werkzeug-Papiere, %s Lagen, %s Verweise; "
          "%s Datei(en) %s." % (len(regeln), len(papiere), len(lagen_regeln), len(kanten),
                               len(geaendert), "wuerden geaendert" if args.dry_run
                               else "geschrieben"))
    # Die Groessen-Warnung gehoert zum Wegweiser-Schreiben: im eingeschraenkten Lauf
    # (`--nur-nicht-eingecheckt`, von `stelle_erzeugnisse_bereit` bei veraltetem Stempel) schreibt
    # niemand Wegweiser und seine Ausgabe wird ohnehin verworfen — dort wird sie nicht gerechnet.
    if not nur_nicht_eingecheckt:
        for zeile in _groessen_warnungen(lagen_regeln, regeln, erg["orte"]):
            print(zeile)
    for pfad in geaendert:
        print("  ~ %s" % pfad)
    return EX_SAUBER


def cmd_sync(args):
    """Alias von `erzeugen` mit den Standard-Zielen (Plan-Entscheid E9)."""
    sys.stderr.write("regeln_index sync ist ein Alias von `erzeugen` und schreibt die "
                     "Eintrags-Liste ganz neu.\n")
    return cmd_erzeugen(argparse.Namespace(
        regeln_root=None, verzeichnis=None, tabelle=None, wegweiser_ordner=None,
        uebersicht=None, dry_run=args.dry_run))


# ===========================================================================
# ordnen — Regeln in den Ordner ihrer ersten Lage legen (W-RK-5 E1, #1715)
# ===========================================================================
# Der Ort folgt dem Kopf: `ordnen` liest den Kopf jeder Regel, legt die Datei per `git mv` nach
# `regeln/<ordner der ersten Lage>/` (Werkzeug-Papiere nur mit `--werkzeug-papiere` nach
# `regeln/<art>/`) und zieht die Verweise nach: EINGEHENDE (andere Dateien, die die verschobene
# nennen) ueber den vorhandenen Umbieger von `scripts/papier_umzug.py`, AUSGEHENDE (die relativen
# Links der verschobenen Datei selbst) ueber `papier_umzug.text_ausgehend_umbiegen`. Vorschau ist
# der Standard; geloescht wird nie.

# Lebende Zone: wo Verweise auf eine Regel nachgezogen und geprueft werden. Wert: alle versionierten
# Dateien ausser den hier genannten Geschichts-Papieren, Archiven und Test-Fixtures. Quelle: Bauplan
# W-RK-5, Pruefweg "Alt-Ort-Pruefung" (2 860 Nennungen in 545 Geschichts-Dateien bleiben bewusst
# unveraendert: Historie ist Datenquelle, keine Arbeitsanweisung). Konsequenz: `ordnen` biegt nur in
# der Zone um, Hygiene-Check 3 prueft nur dort. Die Beispiel-Test-Datei von W-RK-5 steht ausserhalb,
# weil sie synthetische Beispiel-Pfade nennt (ihr eigener Zonen-Ausschluss).
LEBENDE_ZONE_AUSSCHLUSS_ORDNER = (wurzeln.REL_VORHABEN + "/", wurzeln.REL_BEFUNDE + "/",
                                  "tests/fixtures/")
LEBENDE_ZONE_AUSSCHLUSS_DATEIEN = ("tests/test_regelkarte_w_rk_5_beispiele.py",)


def in_lebender_zone(rel):
    """True, wenn die versionierte Datei `rel` (repo-relativ, Schraegstrich) in der lebenden Zone liegt."""
    rel = rel.replace("\\", "/")
    if rel.startswith(LEBENDE_ZONE_AUSSCHLUSS_ORDNER) or rel in LEBENDE_ZONE_AUSSCHLUSS_DATEIEN:
        return False
    return wurzeln.ARCHIV_ORDNER not in rel.split("/")[:-1]


def _ls_files(root):
    """Alle von git verfolgten Dateien unter `root` (repo-relativ) — oder FATAL ohne Git-Stand."""
    import subprocess
    try:
        res = subprocess.run(["git", "-c", "core.quotepath=false", "ls-files", "-z"], cwd=str(root),
                             capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        _fatal("FEHLER: kein Git-Stand unter %s lesbar (%s)." % (root, exc.__class__.__name__))
    return [p for p in res.stdout.decode("utf-8", errors="replace").split("\0") if p]


def lebende_zone(root=None):
    """Sortierte Liste der versionierten Dateien in der lebenden Zone (Check 3 und `ordnen`)."""
    return sorted(p for p in _ls_files(root or REPO_ROOT) if in_lebender_zone(p))


def _papier_umzug():
    """`papier_umzug` laden (Lazy: nur `ordnen` braucht `markdown-it-py`)."""
    ordner = str(Path(__file__).resolve().parent)
    if ordner not in sys.path:
        sys.path.insert(0, ordner)
    # sys.dont_write_bytecode. Wert: True nur waehrend des Imports. Quelle: Audit Runde 1 (#1715):
    # der Import legte scripts/__pycache__/*.pyc im bearbeiteten Repo an, die Vorschau von `ordnen`
    # aenderte damit Dateien. Konsequenz: `ordnen` schreibt beim Import nichts ins Ziel-Repo;
    # der Wert wird danach zurueckgesetzt.
    alt = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        import papier_umzug
    except ImportError as exc:
        _fatal("FEHLER: ordnen nicht moeglich — papier_umzug nicht ladbar: %s" % exc)
    finally:
        sys.dont_write_bytecode = alt
    return papier_umzug


def _gelesen(root, rel):
    return (Path(root) / rel).read_bytes().decode("utf-8")


def _ordnen_plan(args):
    """(mapping, fehler) — {alt_rel: neu_rel} der zu verschiebenden Dateien (repo-relativ)."""
    regeln, papiere, _texte = _lese_regel_koepfe(REGELN)
    praefix = REGELN.relative_to(REPO_ROOT).as_posix()
    orte = {p.name: _rel(p, REGELN) for p in _regel_pfade(REGELN)}
    slugs = _lage_slugs(l for k in regeln.values() for l in k["lagen"])
    soll = {name: slugs[kopf["lagen"][0]] for name, kopf in regeln.items()}
    if args.werkzeug_papiere:
        soll.update({name: str(kopf["art"]) for name, kopf in papiere.items()})
    if args.lage:
        bekannt = set(soll.values())
        unbekannt = sorted(set(args.lage) - bekannt)
        if unbekannt:
            return None, ("ABBRUCH: unbekannte Lage(n) %s — bekannt sind: %s"
                          % (", ".join(unbekannt), ", ".join(sorted(bekannt))))
        soll = {n: o for n, o in soll.items() if o in args.lage}
    mapping = {}
    for name in sorted(soll):
        alt = "%s/%s" % (praefix, orte[name])
        neu = "%s/%s/%s" % (praefix, soll[name], name)
        if alt != neu:
            mapping[alt] = neu
    return mapping, None


def _dirty(pu, root):
    _, out, _ = pu._git(root, "status", "--porcelain", "--untracked-files=no")
    pfade = set()
    for zeile in out.splitlines():
        for teil in zeile[3:].split(" -> "):
            pfade.add(teil.strip().strip('"'))
    return pfade


def cmd_ordnen(args):
    pu = _papier_umzug()
    root = REPO_ROOT
    try:
        mapping, fehler = _ordnen_plan(args)
        if fehler:
            sys.stderr.write(fehler + "\n")
            return EX_FEHLER
        if not mapping:
            print("regeln_index ordnen — nichts zu tun: alle gewaehlten Dateien liegen schon im Ordner "
                  "ihrer ersten Lage (bzw. ihrer Art).")
            return EX_SAUBER
        tracked = set(_ls_files(root))
        fehlerhaft = ["%s -> %s" % (a, n) for a, n in sorted(mapping.items())
                      if a not in tracked or (root / n).exists()]
        if fehlerhaft:
            sys.stderr.write("ABBRUCH: Quelle nicht von git verfolgt oder Ziel nicht frei:\n  - %s\n"
                             % "\n  - ".join(fehlerhaft))
            return EX_FEHLER
        ausser = sorted(p for p in tracked if not in_lebender_zone(p))
        # Verschobene Dateien gehen NICHT durch den Umbieger der anderen Dateien: ihre eigenen
        # relativen Links loest er gegen den neuen Ort auf. Sie bekommen beide Nachzuege selbst.
        siegel = pu.gebundene_testdateien(root)
        uebersprungen = []
        eingehend = pu.umbiegen_lauf(root, mapping, links=True, ausser=ausser + list(mapping),
                                     schreiben=False, siegel=siegel, uebersprungen=uebersprungen)
        neue_texte, ausgehend = {}, {}
        for alt, neu in sorted(mapping.items()):
            text, n_links = pu.text_ausgehend_umbiegen(_gelesen(root, alt), alt, neu, mapping)
            text, n_nenn = pu.text_umbiegen(text, neu, mapping, links=False)
            if alt in siegel or neu in siegel:
                if text != _gelesen(root, alt):
                    uebersprungen.append(alt)
                text, n_links, n_nenn = _gelesen(root, alt), 0, 0
            neue_texte[alt] = text
            ausgehend[alt] = (n_links, n_nenn)
        if not args.ausfuehren:
            pu._siegel_melden(uebersprungen)
        print("regeln_index ordnen — %s Datei(en) %s:" % (len(mapping), "per git mv" if args.ausfuehren
                                                          else "wuerden per git mv verschoben (Vorschau)"))
        for alt, neu in sorted(mapping.items()):
            print("  %s -> %s   (eigene Links %s, Pfad-Nennungen %s)" % ((alt, neu) + ausgehend[alt]))
        print("  eingehende Verweise: %s in %s Datei(en)" % (sum(eingehend.values()), len(eingehend)))
        for rel, n in sorted(eingehend.items()):
            print("    %s: %s" % (rel, n))
        if not args.ausfuehren:
            print("Vorschau — nichts geaendert. Mit `--ausfuehren` verschieben und Verweise nachziehen.")
            return EX_SAUBER

        beruehrt = set(mapping) | set(eingehend)
        fremd = sorted(_dirty(pu, root) & beruehrt)
        if fremd:
            sys.stderr.write("ABBRUCH: Datei(en) mit nicht eingecheckten Aenderungen wuerden angefasst "
                             "(erst committen):\n  - %s\n" % "\n  - ".join(fremd))
            return EX_FEHLER
        tot_vorher = pu.tote_links(root)
        summen = {alt: pu._sha(root / alt) for alt in mapping}
        for alt, neu in sorted(mapping.items()):
            (root / neu).parent.mkdir(parents=True, exist_ok=True)
            pu._git(root, "mv", alt, neu)
            if pu._sha(root / neu) != summen[alt]:
                sys.stderr.write("FEHLER: Pruefsumme nach git mv verschieden: %s -> %s\n" % (alt, neu))
                return EX_FEHLER
        siegel.update(mapping[alt] for alt in siegel.copy() if alt in mapping)
        geaendert = pu.umbiegen_lauf(root, mapping, links=True, ausser=ausser + list(mapping.values()),
                                    siegel=siegel, uebersprungen=uebersprungen)
        pu._siegel_melden(uebersprungen)
        angefasst = set(geaendert)
        for alt, neu in mapping.items():
            if alt in siegel or neu in siegel:
                continue
            if neue_texte[alt] != _gelesen(root, neu):
                (root / neu).write_bytes(neue_texte[alt].encode("utf-8"))
                angefasst.add(neu)
        pu._git(root, "add", "-A", "--", *sorted(angefasst | set(mapping.values())))
        tot_nachher = pu.tote_links(root)
        neu_tot = pu.neu_tote_links(tot_vorher, tot_nachher, mapping)
        print("regeln_index ordnen: %s Datei(en) verschoben (sha256 geprueft), %s Verweis(e) in %s "
              "Datei(en) umgebogen, tote Links %s -> %s. Nichts committet."
              % (len(mapping), sum(geaendert.values()), len(geaendert), len(tot_vorher), len(tot_nachher)))
        if neu_tot:
            sys.stderr.write("BEFUND: %s neu tote(r) Link(s) nach dem Umzug (Rueckweg: `git reset --hard` "
                             "auf den Stand davor):\n" % len(neu_tot))
            for datei, zeile, ziel, _aufgeloest in neu_tot:
                sys.stderr.write("  neu toter Link: %s:%s -> %s\n" % (datei, zeile, ziel))
            return EX_BEFUND
        return EX_SAUBER
    except pu.Abbruch as exc:
        sys.stderr.write("regeln_index ordnen: ABBRUCH - %s\n" % exc)
        return EX_FEHLER


# Z7, W10-A: Wert/Quelle/Konsequenz der Wortlisten:
# VERGLEICHSLAUF_ZAEHLWEG.md §3/4: ganze Woerter, Pflicht vor Verbot;
# misst Signalwoerter, nicht die Bedeutung. Code-Schreibweise bleibt draussen.
_ZAEHL_PFLICHT = re.compile(
    r"\b(?:nie|niemals|muss|müssen|musst|\w*pflicht\w*|zwingend\w*|"
    r"ausnahmslos\w*|unverhandelbar\w*)\b", re.IGNORECASE)
_ZAEHL_VERBOT = re.compile(
    r"\b(?:darf|dürfen|verboten\w*|verbot\w*|immer|stets|ausschließlich|"
    r"kein|keine|keinen|keinem|keiner|keines)\b", re.IGNORECASE)
_ZAEHL_KLASSEN = ("Sperre", "Hinweis", "Pflicht ohne Sperre", "unzugeordnet")
_ZAEHL_SPALTEN = ("Kennung", "Fundort", "Gruppe", "Klasse", "Durchsetzer", "Satz")


def _zaehl_markdown():
    try:
        from markdown_it import MarkdownIt
    except ImportError:
        _fatal("markdown-it-py fehlt. Pin: markdown-it-py==4.2.0 "
               "(requirements-adapter.txt). Das Skript installiert nichts.")
    return MarkdownIt("commonmark").enable("table")


def _zaehl_lesen(pfad):
    try:
        return pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        _fatal(f"ABBRUCH: {pfad}: nicht lesbar — {exc}")


def _zaehl_kopf(pfad, text, regel=True):
    try:
        import jsonschema
        import yaml
    except ImportError as exc:
        _fatal(f"ABBRUCH: {pfad}: Kopf nicht lesbar — Abhaengigkeit fehlt: {exc}")
    match = _FRONTMATTER.match(text)
    if not match:
        _fatal(f"ABBRUCH: {pfad}: fehlender oder kaputter Kopf")
    try:
        kopf = yaml.safe_load(match.group(1))
        knoten = yaml.compose(match.group(1), Loader=yaml.SafeLoader)
    except (yaml.YAMLError, ValueError) as exc:
        _fatal(f"ABBRUCH: {pfad}: kaputter Kopf — {exc}")
    if not isinstance(kopf, dict):
        _fatal(f"ABBRUCH: {pfad}: Kopf ist kein Objekt")
    felder = [s.value for s, _ in knoten.value]
    if len(set(felder)) != len(felder):
        _fatal(f"ABBRUCH: {pfad}: doppelte Kopf-Felder")
    # Werkzeug-Papiere werden nicht gezaehlt; ihre Form prueft weiterhin check.
    if not regel or _hat_art_feld(text):
        return kopf, match
    fehler = list(jsonschema.Draft202012Validator(REGEL_KOPF_SCHEMA).iter_errors(kopf))
    if fehler:
        _fatal(f"ABBRUCH: {pfad}: kaputter Kopf — {fehler[0].message}")
    return kopf, match


def _zaehl_inline(kinder, ohne_code=False):
    teile = []
    for kind in kinder:
        if kind.type in ("softbreak", "hardbreak"):
            teile.append(" ")
        elif kind.type == "code_inline":
            teile.append(" " if ohne_code else kind.content)
        elif kind.type == "image":
            teile.append(_zaehl_inline(kind.children or [], ohne_code))
        elif kind.type == "text":
            teile.append(kind.content)
        elif kind.type == "html_inline":
            # Tag-Namen/Attribute sind kein Text und keine Wort-Treffer.
            teile.append(" ")
    return "".join(teile)


def _zaehl_gruppe(text):
    if _ZAEHL_PFLICHT.search(text):
        return "Pflichtwort"
    if _ZAEHL_VERBOT.search(text):
        return "Verbotswort"
    return None


def _zaehl_quellzellen(text):
    """Quellzellen ohne Markdown-Auffuellen/-Abschneiden; maskierte Pipes bleiben."""
    text = text.strip()
    zellen, start, maskiert = [], 0, False
    for i, zeichen in enumerate(text):
        if zeichen == '|' and not maskiert:
            zellen.append(text[start:i].strip())
            start = i + 1
        maskiert = zeichen == '\\' and not maskiert
    zellen.append(text[start:].strip())
    if text.startswith('|'):
        zellen.pop(0)
    if text.endswith('|') and start == len(text):
        zellen.pop()
    return zellen


def _zaehl_herkunft_trennen(md, text):
    """Vor dem Zerlegen trennen, auch bei lazy continuation eines Listenpunkts."""
    zeilen = text.splitlines(keepends=True)
    zaeune = [t.map for t in md.parse(text) if t.type in ('fence', 'html_block')]
    for i, zeile in enumerate(zeilen):
        if re.match(r'\*\*Herkunft\b', zeile) and not any(a <= i < b for a, b in zaeune):
            return ''.join(zeilen[:i]), ''.join(zeilen[i:]), i
    return text, '', len(zeilen)


def _zaehl_einheiten(md, text, offset, hinweise, datei, archiv=False):
    """Absatz/Tabellenzeile genau einmal; Ueberschrift/Herkunft separat."""
    tokens = md.parse(text)
    zeilen = text.splitlines()
    herkunft = None
    kopfbreite = None
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token.type not in ("paragraph_open", "heading_open", "tr_open"):
            i += 1
            continue
        typ = token.type.removesuffix("_open")
        j = i + 1
        while tokens[j].type != typ + "_close":
            j += 1
        inlines = [t for t in tokens[i + 1:j] if t.type == "inline"]
        satz = " ".join(_zaehl_inline(t.children or []) for t in inlines)
        suchtext = " ".join(_zaehl_inline(t.children or [], True) for t in inlines)
        tabellenkopf = typ == 'tr' and any(t.type == 'th_open' for t in tokens[i + 1:j])
        if tabellenkopf:
            kopfbreite = sum(t.type == 'th_open' for t in tokens[i + 1:j])
        if typ == 'tr' and not tabellenkopf and len(_zaehl_quellzellen(zeilen[token.map[0]])) > kopfbreite:
            roh = zeilen[token.map[0]].strip().removeprefix('|')
            if re.search(r'(?<!\\)(?:\\\\)*\|$', roh):
                roh = roh[:-1]
            kinder = md.parseInline(roh.strip())[0].children or []
            satz, suchtext = _zaehl_inline(kinder), _zaehl_inline(kinder, True)
            hinweise.append(f'{datei}:{token.map[0] + offset + 1}: '
                            'ueberzaehlige Tabellenzellen — ganze Quellzeile gelesen')
        if typ == "heading":
            ebene = int(token.tag[1:])
            if herkunft is not None and ebene <= herkunft:
                herkunft = None
            if herkunft is None and re.match(r'Herkunft\b', satz):
                herkunft = ebene
        # Tabellenkopf ist weder Einheit noch ausgeschlossener Treffer.
        if not tabellenkopf:
            ausschluss = "herkunft" if archiv or herkunft is not None else (
                "ueberschriften" if typ == "heading" else None)
            yield (" ".join(satz.split()), token.map[0] + offset + 1,
                   _zaehl_gruppe(suchtext), ausschluss)
        i = j + 1


def _zaehl_zuordnungszeilen(md, pfad, text):
    """Quellzeilen unter passendem Kopf, bis zum naechsten Tabellenkopf.

    Leerzeilen und Zwischenueberschriften beenden den Lesebereich nicht.
    """
    zeilen = text.splitlines()
    zaeune = [t.map for t in md.parse(text) if t.type in ('fence', 'code_block')]
    aktiv, gefunden = False, False
    rows = []
    i = 0
    while i < len(zeilen):
        if any(a <= i < b for a, b in zaeune):
            i += 1
            continue
        zellen = _zaehl_quellzellen(zeilen[i])
        trenner = (_zaehl_quellzellen(zeilen[i + 1]) if i + 1 < len(zeilen) else [])
        if ('|' in zeilen[i] and i + 1 < len(zeilen) and '|' in zeilen[i + 1] and trenner and
                all(re.fullmatch(r':?-+:?', z) for z in trenner)):
            aktiv = tuple(zellen) == _ZAEHL_SPALTEN
            if aktiv:
                gefunden = True
            i += 2
            continue
        if aktiv and '|' in zeilen[i]:
            if len(zellen) != len(_ZAEHL_SPALTEN):
                _fatal(f'ABBRUCH: {pfad}:{i + 1}: kaputte Zuordnungs-Zeile (sechs Zellen erwartet)')
            werte = [_zaehl_inline(md.parseInline(z)[0].children or []).strip() for z in zellen]
            rows.append((i + 1, dict(zip(_ZAEHL_SPALTEN, werte))))
        i += 1
    if text.strip() and not gefunden:
        _fatal(f'ABBRUCH: {pfad}: keine Zuordnungs-Tabelle')
    return rows


def _zaehl_zuordnungen(md, wurzel):
    zuordnung, fehlend, leer = {}, [], []
    for name in ("ZUORDNUNG_KERN.md", "ZUORDNUNG_REGELN.md"):
        pfad = wurzel / wurzeln.REL_BELEGE / "4823-regeln-richtung" / name
        if not pfad.exists():
            fehlend.append(pfad.relative_to(wurzel).as_posix())
            continue
        text = _zaehl_lesen(pfad)
        if not text.strip():
            rel = pfad.relative_to(wurzel).as_posix()
            fehlend.append(rel)
            leer.append(rel)
            continue
        for zeile, row in _zaehl_zuordnungszeilen(md, pfad, text):
            kennung = row['Kennung']
            klasse = row['Klasse'] or 'unzugeordnet'
            if not re.fullmatch(r'[0-9a-f]{12}(?:-[2-9][0-9]*|-1[0-9]+)?', kennung):
                _fatal(f'ABBRUCH: {pfad}:{zeile}: ungueltige Kennung {kennung!r}')
            if klasse not in _ZAEHL_KLASSEN or kennung in zuordnung:
                _fatal(f'ABBRUCH: {pfad}:{zeile}: unbekannte Klasse oder doppelte Kennung {kennung}')
            zuordnung[kennung] = {'klasse': klasse, 'durchsetzer': row['Durchsetzer'],
                                  'datei': pfad.relative_to(wurzel).as_posix(),
                                  'zeile': zeile, 'satz': row['Satz'], 'gruppe': row['Gruppe']}
    return zuordnung, fehlend, leer


def _zaehl_zelle(text):
    import html
    text = html.escape(str(text), quote=False)
    return re.sub(r"([\\`*_\[\]|])", r"\\\1", text)


def cmd_zaehlen(args):
    import hashlib

    md = _zaehl_markdown()
    wurzel = Path(args.wurzel).resolve()
    ziel = Path(args.ausgabe).resolve() if args.ausgabe else None
    if ziel is not None and ziel.exists():
        _fatal(f'ABBRUCH: {ziel}: existiert bereits — neue Datei nennen; nichts geschrieben')
    kernpfad = wurzel / "AGENTS.md"
    kern = _zaehl_lesen(kernpfad)
    match = _FRONTMATTER.match(kern)
    if re.match(r"^---[ \t]*(?:\n|$)", kern) and match is None:
        _fatal(f"ABBRUCH: {kernpfad}: kaputter Kopf")
    if match:
        _zaehl_kopf(kernpfad, kern, regel=False)
    dateien = [(kernpfad, "Kern", kern[match.end():] if match else kern,
                kern[:match.end()].count("\n") if match else 0)]
    regeln, rueckwerte = [], []
    for pfad in _regel_pfade(wurzel / "regeln"):
        text = _zaehl_lesen(pfad)
        kopf, match = _zaehl_kopf(pfad, text)
        if "maschinell geprüft" in kopf:
            wert = kopf["maschinell geprüft"]
            if not isinstance(wert, str):
                _fatal(f"ABBRUCH: {pfad}: maschinell geprüft ist kein Text")
            rueckwerte.append(wert)
        if "art" in kopf:
            continue
        if kopf["bindung"] not in ("P0", "P1"):
            continue
        rel = pfad.relative_to(wurzel).as_posix()
        regeln.append({"datei": rel, "bereich": kopf["bindung"], "treffer": 0,
                       "rueckzeiger": kopf["maschinell geprüft"]})
        dateien.append((pfad, kopf["bindung"], text[match.end():],
                        text[:match.end()].count("\n")))
    if not regeln:
        _fatal(f"ABBRUCH: {wurzel / 'regeln'}: null aktive P0/P1-Regeln")
    zuordnung, fehlend, leer = _zaehl_zuordnungen(md, wurzel)
    bereiche = {b: {"einheiten": 0, "pflichtwort": 0, "verbotswort": 0, "summe": 0,
                    "klassen": dict.fromkeys(_ZAEHL_KLASSEN, 0), "ohne_treffer": 0,
                    "von_hand": dict.fromkeys(_ZAEHL_KLASSEN, 0),
                    "ueberschriften": 0, "herkunft": 0} for b in ("Kern", "P0", "P1")}
    treffer, kennungen, alle, hinweise = [], {}, [], []
    regelzeilen = {r["datei"]: r for r in regeln}
    for pfad, bereich, text, offset in dateien:
        statistik = bereiche[bereich]
        rel = pfad.relative_to(wurzel).as_posix()
        aktuell_text, archiv, grenze = _zaehl_herkunft_trennen(md, text)
        einheiten = list(_zaehl_einheiten(md, aktuell_text, offset, hinweise, rel))
        einheiten.extend(_zaehl_einheiten(md, archiv, offset + grenze, hinweise, rel, archiv=True))
        for satz, zeile, gruppe, ausschluss in einheiten:
            if ausschluss:
                statistik[ausschluss] += int(gruppe is not None)
                if ausschluss == 'herkunft':
                    continue
            else:
                statistik['einheiten'] += 1
                statistik['ohne_treffer'] += int(gruppe is None)
            von_hand = ausschluss == 'ueberschriften' or gruppe is None
            gruppe = 'Überschrift' if ausschluss else (gruppe or 'ohne Wort')
            basis = hashlib.sha256((pfad.name + "\n" + satz).encode("utf-8")).hexdigest()[:12]
            kennungen[basis] = kennungen.get(basis, 0) + 1
            kennung = basis if kennungen[basis] == 1 else f"{basis}-{kennungen[basis]}"
            klasse, durchsetzer = "unzugeordnet", ""
            if kennung in zuordnung:
                row = zuordnung[kennung]
                if row['satz'] != satz:
                    _fatal(f"ABBRUCH: {row['datei']}:{row['zeile']}: "
                           f'Satz weicht vom heutigen Text ab ({kennung})')
                if row['gruppe'] != gruppe:
                    hinweise.append(f"{row['datei']}:{row['zeile']}: Gruppe weicht ab "
                                    f"({row['gruppe']} → {gruppe}); heutige Gruppe gilt")
                klasse, durchsetzer = row['klasse'], row['durchsetzer']
            einheit = {"kennung": kennung, "datei": rel, "zeile": zeile,
                       "bereich": bereich, "gruppe": gruppe, "klasse": klasse,
                       "durchsetzer": durchsetzer, "satz": satz}
            alle.append(einheit)
            if von_hand:
                if klasse != 'unzugeordnet':
                    statistik['von_hand'][klasse] += 1
                    treffer.append(einheit)
            else:
                treffer.append(einheit)
                statistik[gruppe.lower()] += 1
                statistik["summe"] += 1
                statistik["klassen"][klasse] += 1
                if rel in regelzeilen:
                    regelzeilen[rel]["treffer"] += 1
    aktuell = {t["kennung"] for t in alle}
    verwaist = [{"kennung": k, **v} for k, v in sorted(zuordnung.items()) if k not in aktuell]
    rueckzeiger = {"nichtleer": sum(bool(w.strip()) for w in rueckwerte),
                  "gesamt": len(rueckwerte)}
    result = {"bereiche": bereiche, "treffer": treffer, "regeln": regeln,
              "rueckzeiger": rueckzeiger, "verwaist": verwaist, "fehlende_zuordnungen": fehlend,
              "leere_zuordnungen": leer, "hinweise": hinweise}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.tabelle:
        zeilen = ['| ' + ' | '.join(_ZAEHL_SPALTEN) + ' |',
                  '|' + '|'.join('---' for _ in _ZAEHL_SPALTEN) + '|']
        for t in alle if args.alle else treffer:
            if (t["bereich"] == "Kern") != (args.tabelle == "kern"):
                continue
            zellen = (t["kennung"], f"{t['datei']}:{t['zeile']}", t["gruppe"],
                      t["klasse"], t["durchsetzer"], t["satz"])
            zeilen.append('| ' + ' | '.join(_zaehl_zelle(z) for z in zellen) + ' |')
        tabelle = '\n'.join(zeilen) + '\n'
        if ziel is None:
            print(tabelle, end='')
        else:
            try:
                with ziel.open('x', encoding='utf-8', newline='\n') as datei:
                    datei.write(tabelle)
            except FileExistsError:
                _fatal(f'ABBRUCH: {ziel}: existiert bereits — neue Datei nennen; nichts geschrieben')
            except (OSError, UnicodeError) as exc:
                _fatal(f'ABBRUCH: {ziel}: Schreiben gescheitert — {exc}')
        for v in verwaist:
            sys.stderr.write(f"verwaist: {v['kennung']} ({v['datei']}:{v['zeile']})\n")
        for hinweis in hinweise:
            sys.stderr.write('Hinweis: ' + hinweis + '\n')
    else:
        print("regeln_index zaehlen — Signalwort-Messung, kein Bedeutungs-Urteil")
        for bereich, s in bereiche.items():
            print(f"{bereich}: Einheiten {s['einheiten']} · Pflichtwort {s['pflichtwort']} · "
                  f"Verbotswort {s['verbotswort']} · Summe {s['summe']} · "
                  f"Einheiten ohne Treffer {s['ohne_treffer']}")
            print("  " + " · ".join(f"{k} {n}" for k, n in s["klassen"].items()))
            print(f"  Treffer in Überschriften {s['ueberschriften']} · Herkunft {s['herkunft']}")
            print('  von Hand: ' + ' · '.join(f'{k} {n}' for k, n in s['von_hand'].items()))
        for hinweis in hinweise:
            print('Hinweis: ' + hinweis)
        for pfad in fehlend:
            zustand = 'leer, zaehlt wie fehlend' if pfad in leer else 'fehlt'
            print(f"Zuordnung {zustand}: {pfad} — ohne Eintrag unzugeordnet")
        print(f"verwaist: {len(verwaist)}")
        for v in verwaist:
            print(f"  {v['kennung']} ({v['datei']}:{v['zeile']})")
        print(f"Rück-Zeiger: {rueckzeiger['nichtleer']} von {rueckzeiger['gesamt']} "
              "aktiven Dateien mit Kopf-Feld nichtleer")
        print("| Regel | Bereich | Treffer | Rück-Zeiger |")
        print("|---|---|---|---|")
        for r in regeln:
            print(f"| {r['datei']} | {r['bereich']} | {r['treffer']} | {r['rueckzeiger'] or 'leer'} |")
    return EX_SAUBER


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Gedaechtnis-Index aus den Regel-Dateien ableiten (SYS-NEUTRAL-REST B3).")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("check", help="Nur melden, nichts schreiben (Exit 1 = Befunde).")
    ps = sub.add_parser("sync", help="Alias von `erzeugen` mit den Standard-Zielen.")
    ps.add_argument("--dry-run", action="store_true", help="Nur zeigen, nicht schreiben.")
    pe = sub.add_parser(
        "erzeugen",
        help="Eintrags-Liste, Wegweiser, Uebersicht und Lagen-Tabelle aus den Koepfen "
             "erzeugen (SYS-REGELKARTE-01 W-RK-3).")
    pe.add_argument("--regeln-root", metavar="PFAD", default=None,
                    help="Regel-Ordner (Standard: regeln/).")
    pe.add_argument("--verzeichnis", metavar="PFAD", default=None,
                    help="Verzeichnis-Datei (Standard: regeln/MEMORY.md).")
    pe.add_argument("--tabelle", metavar="PFAD", default=None,
                    help="Nachschlage-Tabelle (Standard: scripts/regeln_lookup.json).")
    pe.add_argument("--wegweiser-ordner", metavar="PFAD", default=None,
                    help="Ziel der Wegweiser, je Lage eine Datei (Standard: regeln/_wegweiser/).")
    pe.add_argument("--uebersicht", metavar="PFAD", default=None,
                    help="Ziel der Uebersicht (Standard: docs/referenz/"
                         "REFERENZ_Regelkarte-Uebersicht.md).")
    pe.add_argument("--dry-run", action="store_true", help="Nur zeigen, nicht schreiben.")
    pe.add_argument("--nur-nicht-eingecheckt", dest="nur_nicht_eingecheckt", action="store_true",
                    help="Nur die nicht eingecheckten Erzeugnisse (Verzeichnis, Uebersicht, "
                         "Lagen-Teil) schreiben: keine Wegweiser, keine Verschiebung.")
    po = sub.add_parser(
        "ordnen",
        help="Regeln in den Ordner ihrer ersten Lage legen (git mv) und die Verweise nachziehen "
             "(SYS-REGELKARTE-01 W-RK-5). Ohne --ausfuehren nur Vorschau.")
    po.add_argument("--lage", metavar="ORDNER", action="append", default=[],
                    help="Nur diese Lage einraeumen (Ordnername, mehrfach moeglich); "
                         "ohne --lage alle Regeln.")
    po.add_argument("--werkzeug-papiere", action="store_true",
                    help="Auch Werkzeug-Papiere (Kopf-Feld `art`) in `regeln/<art>/` einraeumen; "
                         "ohne den Schalter bleiben sie unberuehrt.")
    po.add_argument("--ausfuehren", action="store_true",
                    help="Verschieben und Verweise nachziehen (Standard: nur Vorschau).")
    pl = sub.add_parser(
        "lookup",
        help="Nachschlagen: welche Regel-Volltexte gehoeren zu welcher Situation "
             "(SYS-SKILL-SKRIPT-01 W3, aufgeloester Skill ks-rules-load).")
    modus = pl.add_mutually_exclusive_group(required=True)
    modus.add_argument("--situation", metavar="TEXT",
                       help="Situations-Texte nach TEXT durchsuchen (Teilstring, "
                            "gross/klein- und umlaut-tolerant).")
    modus.add_argument("--list", action="store_true", help="Alle Zeilen der Tabelle zeigen.")
    modus.add_argument("--check", action="store_true",
                       help="Integritaets-Lauf: 🔴 Ziel fehlt (Exit 1) · 🟡 Ziel erklaert "
                            "sich selbst fuer ueberholt (kein Exit-Code).")
    # Prueflauf-Naehte: erlauben einen Lauf gegen einen Fremd-Baum/eine Fixture,
    # OHNE die Modul-Konstanten umzubiegen (wie es `hygiene_checks.check_2` fuer
    # `_sammeln` tun muss). Der Betrieb braucht sie nicht.
    pl.add_argument("--tabelle", metavar="PFAD", default=None,
                    help="Andere Tabellen-Datei (Standard: scripts/regeln_lookup.json).")
    pl.add_argument("--regeln-root", metavar="PFAD", default=None,
                    help="Anderer Regel-Ordner (Standard: regeln/ neben dem Repo-Kopf).")
    pz = sub.add_parser("zaehlen", help="Harte Signalwort-Einheiten zaehlen (Z7).",
                        epilog='Nicht mit > in die Zuordnungs-Datei umleiten: '
                               'die Shell leert sie vor dem Lesen. --ausgabe verwenden.')
    pz.add_argument("--wurzel", metavar="PFAD", default=str(REPO_ROOT),
                    help="Repo-Wurzel mit AGENTS.md und regeln/.")
    ausgabe = pz.add_mutually_exclusive_group()
    ausgabe.add_argument("--json", action="store_true", help="Alle Treffer und Statistiken als JSON.")
    ausgabe.add_argument("--tabelle", choices=("kern", "regeln"), help="Zuordnungs-Tabelle ausgeben.")
    pz.add_argument('--alle', action='store_true',
                    help='Nur mit --tabelle: auch ohne Wort und Ueberschriften mit Kennung zeigen.')
    pz.add_argument('--ausgabe', metavar='PFAD',
                    help='Nur mit --tabelle: neue Datei exklusiv anlegen; vorhandene nie ersetzen. '
                         'Nicht mit > in die Zuordnungs-Datei umleiten.')
    args = parser.parse_args(argv)
    if args.cmd == 'zaehlen' and (args.alle or args.ausgabe) and not args.tabelle:
        parser.error('--alle und --ausgabe sind nur mit --tabelle erlaubt')
    befehle = {"check": cmd_check, "erzeugen": cmd_erzeugen, "sync": cmd_sync,
               "lookup": cmd_lookup, "ordnen": cmd_ordnen, "zaehlen": cmd_zaehlen}
    if args.cmd not in befehle:
        parser.print_help()
        return EX_FEHLER
    try:
        return befehle[args.cmd](args)
    except wurzeln.WurzelFehler as exc:
        sys.stderr.write("regeln_index: ABBRUCH - %s\n" % exc)
        return EX_FEHLER


if __name__ == "__main__":
    sys.exit(main())
