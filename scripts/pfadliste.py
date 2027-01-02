#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pfadliste — EINE kanonische Lese-/Schreib-Funktion fuer Massen-Pfadlisten.

WARUM DIESES MODUL EXISTIERT (SYS-REPO-RUNTIME-01, Vorwelle V1a)
----------------------------------------------------------------
Windows begrenzt eine Kommandozeile auf 32.767 Zeichen (CreateProcess).
Die Loeschliste dieser Initiative umfasst ~1.800 Pfade = ~97.000 Zeichen.
Jeder Aufruf der Form `--files <pfad> <pfad> ...` schlaegt damit fehl, BEVOR
irgendetwas passiert — an JEDEM listenbasierten Schritt der Kette:

    früheres Anmelde-Skript --files ...  (Claim, sonst scheitert die Welle sofort)
    früheres Abschluss-Skript -> papier_check  (Doc-Tor, Doc-Tor gegen main)
    früheres Abschluss-Skript -> früheres Transport-Skript
    git rm --cached <liste> / git ls-files <liste>   (A2b / A3)

Der Ausweg ist ueberall derselbe: die Liste reist als DATEI, nicht als
Argumentfolge. Damit nicht vier Werkzeuge vier eigene Lesarten erfinden
(Ein-Werkzeug-Prinzip, AGENTS.md), steht die Lesart genau hier.

VERTRAG DER LISTENDATEI
-----------------------
  * Zeichensatz UTF-8 (BOM erlaubt) — anderes ist ein Fehler, keine Notloesung
  * eine Zeile = ein Pfad, repo-relativ, Schraegstriche
  * **KEINE Kommentare.** Jede nicht-leere Zeile ist ein Pfad. Leerzeilen
    werden uebersprungen (ein leerer Pfad existiert nicht — das ist eindeutig).

    Warum keine Kommentare: ein Dateiname darf mit `#` beginnen. Gaebe es ein
    Kommentarzeichen, verschwaende `#datei.md` beim Lesen stillschweigend. Der
    naheliegende Schutz — "faellt beim Fingerabdruck-Vergleich auf" — traegt
    NICHT: lesen Claim und Abschluss dieselbe Datei, verlieren beide denselben
    Pfad, die Fingerabdruecke stimmen ueberein und die verkuerzte Liste laeuft
    unbemerkt durch (Gegencheck-Fund Runde 3). Ein Format ohne Kommentare ist
    das einzige, das hier eindeutig ist.
  * verboten (jeweils Abbruch MIT Zeilennummer):
      - absoluter Pfad (`X:/...`, `/...`)      -> Zweitwahrheit ueber die Wurzel
      - `..`-Segment                            -> Ausbruch aus dem Repo
      - Leerzeichen/Tabulator am Zeilenrand     -> " a.md" ist auf POSIX ein
        anderer Pfad als "a.md"; ob es Formatierung ist, wird nicht geraten
      - Zeilenumbruch oder Null-Byte im Pfad    -> in einer zeilenweisen Liste
        nicht darstellbar (zerfiele in zwei Eintraege)
      - zwei Zeilen, die sich NUR in Gross/Klein unterscheiden
        (auf Windows dieselbe Datei, auf Linux zwei — nie stillschweigend raten)
  * Dieselben Regeln gelten beim SCHREIBEN (`schreibe`, `temp_liste`,
    `git_pathspec`) — sonst legte das Modul Pfade ab, die es selbst nicht mehr
    lesen kann. Kein Vorfilter auf leere Eintraege: die sollen auffallen.
  * exakte Duplikate werden still entfernt (gleiche Zeichenkette = gleiche Datei)
  * Ergebnis ist sortiert -> zwei Laeufe ueber dieselbe Datei liefern dieselbe
    Reihenfolge und damit denselben Fingerabdruck

FEHLERRICHTUNG
--------------
Dieses Modul entscheidet mit ueber Loeschungen in 15 Arbeitskopien. Deshalb
gilt durchgehend fail-closed: im Zweifel Ausnahme statt Vermutung. Eine zu
kurz gelesene Liste ist kein Schoenheitsfehler — sie waere ein stiller
Datenverlust an genau der Stelle, an der niemand mehr hinschaut.

KEIN utils-IMPORT
-----------------
Dieses Modul bleibt bewusst abhaengigkeitsfrei (nur Standardbibliothek),
damit hier nie Geheimnis-Zugaenge mitlaufen — Schluessel stehen heute in
Benutzer-Umgebungsvariablen bzw. CLI-Anmeldungen im Home (``config.txt``
ist laut Hans (2026-12-18) laengst geloescht).

Aufruf als Werkzeug:
    python scripts/pfadliste.py selftest
    python scripts/pfadliste.py pruefe --datei <liste.txt>
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import os
import re
import sys
import tempfile

__all__ = [
    "PfadlistenFehler", "lade", "kanonisiere", "fingerprint",
    "schreibe", "temp_liste", "git_pathspec",
]

_MEHRFACH_SLASH = re.compile(r"/{2,}")
# GENAU die Zeichen, an denen Pythons str.splitlines() trennt. Sie muessen
# verboten sein, weil sonst ein Pfad beim Lesen still in zwei Eintraege
# zerfaellt (Gegencheck-Fund Runde 4). Gelesen wird trotzdem nur an "\n" —
# doppelt abgesichert, weil eine Luecke hier unbemerkt Dateien loescht.
# Aufbau ueber chr(), NICHT als Literale: zwei dieser Zeichen (U+2028/U+2029)
# wuerden diese Quelldatei sonst selbst zerteilen.
_ZEILENTRENNER = "".join(chr(c) for c in (
    0x0A, 0x0D, 0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029))
_ZEILENTRENNER_RE = re.compile("[" + re.escape(_ZEILENTRENNER) + "]")
# Laufwerksbuchstabe (X:/...) oder UNC (//server/...) oder POSIX-Wurzel (/...)
_ABSOLUT = re.compile(r"^(?:[A-Za-z]:|/)")


class PfadlistenFehler(Exception):
    """Listendatei verletzt den Vertrag. IMMER fail-closed behandeln."""


# ---------------------------------------------------------------------------
# Kanonisieren (reine Funktion, ohne Datei-Zugriff — unit-testbar)
# ---------------------------------------------------------------------------

def _pruefe_pfad(p: str, ort: str) -> str:
    """EINE Prueffunktion fuer beide Richtungen — Lesen UND Schreiben.

    Sie muss beim Schreiben genauso streng sein wie beim Lesen. Sonst entsteht
    genau der Fall, den kein Test sieht: `schreibe()` legt einen Pfad ab, den
    `lade()` anschliessend anders versteht (oder verwirft) — und der Transport
    laeuft erfolgreich auf einer verkuerzten Liste.

    `ort` ist die Fundstelle fuer die Meldung (Datei:Zeile bzw. Aufrufer).
    Rueckgabe: der kanonische Pfad.
    """
    if p != p.strip():
        raise PfadlistenFehler(
            f"{ort} — Leerzeichen oder Tabulator am Rand von {p!r}. Ob der Pfad "
            f"das Zeichen enthaelt oder ob es Formatierung ist, wird NICHT "
            f"geraten. (Auch ein Steuerzeichen wie \\r faellt hierunter — es "
            f"ist Weissraum und wird nur dann als Zeilenende entfernt, wenn "
            f"tatsaechlich ein \\n folgte.)")
    if not p:
        raise PfadlistenFehler(f"{ort} — leerer Pfad.")
    treffer = _ZEILENTRENNER_RE.search(p)
    if treffer:
        # Nicht nur \n und \r: Pythons splitlines() trennt AUCH bei U+0085,
        # U+2028, U+2029, U+000B, U+000C und U+001C-1E. Wuerde hier nur \n
        # verboten, zerfiele ein Pfad `a b.md` beim Lesen still in zwei
        # Eintraege — Claim und Abschluss laesen dieselbe falsche Zweierliste,
        # die Fingerabdruecke stimmten ueberein, und zwei falsche Dateien
        # wuerden geloescht (Gegencheck-Fund Runde 4).
        raise PfadlistenFehler(
            f"{ort} — Zeilentrennzeichen U+{ord(treffer.group()):04X} im Pfad "
            f"{p!r}. In einer zeilenweisen Liste nicht darstellbar; er wuerde "
            f"beim Schreiben zu zwei Eintraegen.")
    if "\x00" in p:
        raise PfadlistenFehler(f"{ort} — Null-Byte im Pfad {p!r}.")
    if "﻿" in p:
        # Gegencheck-Fund Runde 8. `lade()` oeffnet mit `utf-8-sig` und entfernt
        # ein BOM am DATEIANFANG. Beginnt der erste Pfad der Liste selbst mit
        # U+FEFF, sind seine Bytes von einem BOM nicht zu unterscheiden: der
        # Rundlauf `schreibe(["﻿a.md"])` -> `lade()` ergab gemessen
        # `["a.md"]` — ein anderer Pfad, ohne jede Meldung. Das Zeichen ist
        # zudem unsichtbar, also in keiner Sichtpruefung zu bemerken. Es wird
        # deshalb an JEDER Stelle abgelehnt, nicht nur am Anfang: eine Liste,
        # deren Reihenfolge (Sortierung!) darueber entscheidet, ob ein Pfad
        # heil ankommt, ist kein tragfaehiger Vertrag.
        raise PfadlistenFehler(
            f"{ort} — Byte-Reihenfolge-Zeichen U+FEFF im Pfad {p!r}. Es ist "
            f"unsichtbar und am Dateianfang nicht von einer Kodierungs-Marke "
            f"zu unterscheiden; der Pfad kaeme veraendert zurueck.")
    if _ABSOLUT.match(p):
        raise PfadlistenFehler(
            f"{ort} — absoluter Pfad {p!r}. Die Liste ist repo-relativ; ein "
            f"absoluter Pfad waere eine zweite Wahrheit ueber die Repo-Wurzel.")
    # KEINE stille Umschreibung mehr (Gegencheck-Fund Runde 6): frueher wurden
    # `a//b.md` und `a/b.md/` hier zu `a/b.md` zurechtgebogen. Beides ist eine
    # Aenderung am Pfad, die der Aufrufer nie zu sehen bekommt — genau das
    # Muster, das als Blocker #3 (`strip()`) schon einmal verworfen wurde. Ein
    # Schraegstrich am Ende heisst ausserdem "Verzeichnis", und diese Liste ist
    # eine DATEI-Liste; welche der beiden Lesarten gemeint ist, wird hier NICHT
    # geraten.
    if _MEHRFACH_SLASH.search(p):
        raise PfadlistenFehler(
            f"{ort} — doppelter Schraegstrich in {p!r}. Wird nicht still zu "
            f"einem zusammengezogen; die Liste soll den Pfad tragen, der "
            f"gemeint ist.")
    if p.endswith("/"):
        raise PfadlistenFehler(
            f"{ort} — {p!r} endet auf '/'. Das bezeichnet ein Verzeichnis; "
            f"diese Liste traegt Dateien. Nicht geraten, nicht gekuerzt.")
    if any(teil == ".." for teil in p.split("/")):
        raise PfadlistenFehler(
            f"{ort} — '..' in {p!r} fuehrt aus dem Repo heraus.")
    return p


def kanonisiere(zeilen, *, quelle: str = "<liste>", erlaube_leer: bool = False,
                aus_datei: bool = True) -> list:
    """Rohzeilen -> kanonische, sortierte, duplikatfreie Pfadliste.

    `zeilen` ist eine Folge von (nummer, text). Die Nummer wandert in jede
    Fehlermeldung — eine Fundstelle ohne Zeilennummer ist in einer 1.800-Zeilen-
    Datei praktisch unauffindbar.

    `aus_datei` trennt die beiden Herkunftsarten, die NICHT gleich behandelt
    werden duerfen (Gegencheck-Fund Runde 6):

    * `True` — die Zeilen kommen aus einer Listendatei. Eine leere Zeile ist dort
      Formatierung und wird uebersprungen.
    * `False` — die Eintraege kommen als Python-Liste aus dem Programm. Dort ist
      ein leerer Eintrag ein VERLORENER PFAD und muss abbrechen. Ein Vorfilter
      haette hier genau die Eintraege verschluckt, die auffallen sollen
      (Blocker #8).

    Das CRLF-Zeilenende wird NICHT hier behandelt, sondern in `lade()`. Nur dort
    ist bekannt, ob nach einer Zeile ueberhaupt ein `\\n` stand — ein `\\r` am
    Dateiende OHNE folgendes `\\n` ist kein Zeilenende, sondern ein verbotenes
    Zeichen im Pfad, und wurde hier frueher still abgeschnitten (Gegencheck-Fund
    Runde 7).

    Die Gross-/Kleinschreibungs-Sperre gilt in BEIDEN Richtungen. Frueher lief
    sie nur beim Lesen — `schreibe()` legte `A.md` und `a.md` nebeneinander ab
    und `lade()` derselben Datei brach ab (Gegencheck-Fund Runde 6).
    """
    gesehen = {}                      # casefold -> (original, zeilennummer)
    raus = []
    for nr, roh in zeilen:
        if aus_datei and not roh:
            continue                          # echte Leerzeile — eindeutig
        p = _pruefe_pfad(roh.replace("\\", "/"), f"{quelle}:{nr}")
        schluessel = p.casefold()
        if schluessel in gesehen:
            frueher, frueher_nr = gesehen[schluessel]
            if frueher == p:
                continue              # exaktes Duplikat -> still entfernen
            raise PfadlistenFehler(
                f"{quelle}:{nr} — '{p}' und Zeile {frueher_nr} '{frueher}' "
                f"unterscheiden sich nur in Gross-/Kleinschreibung. Auf Windows "
                f"dieselbe Datei, auf Linux zwei — welche gemeint ist, wird hier "
                f"NICHT geraten.")
        gesehen[schluessel] = (p, nr)
        raus.append(p)
    if not raus and not erlaube_leer:
        raise PfadlistenFehler(
            f"{quelle} — keine einzige Pfadzeile. Eine leere Liste wuerde jeden "
            f"Folgeschritt zu einem Nichts-Tun machen, das wie Erfolg aussieht. "
            f"(Absicht? Dann erlaube_leer setzen.)")
    return sorted(raus)


# ---------------------------------------------------------------------------
# Datei-Zugriff
# ---------------------------------------------------------------------------

def lade(pfad: str, *, erlaube_leer: bool = False) -> list:
    """Listendatei -> kanonische Pfadliste. Jede Stoerung ist eine Ausnahme."""
    if not pfad:
        raise PfadlistenFehler("kein Pfad zur Listendatei angegeben.")
    p = str(pfad).replace("\\", "/")
    if not os.path.isfile(p):
        raise PfadlistenFehler(f"Listendatei nicht gefunden: {p}")
    try:
        # utf-8-sig: schluckt ein BOM, laesst alles andere strikt.
        # newline="": Python soll KEINE Zeilenenden umschreiben — die
        # Aufteilung passiert unten von Hand, an genau einem Zeichen.
        with open(p, encoding="utf-8-sig", newline="") as f:
            roh = f.read()
    except UnicodeDecodeError as e:
        raise PfadlistenFehler(
            f"{p} ist nicht UTF-8 ({e}). Kein Rate-Zeichensatz — sonst wuerde "
            f"ein Umlaut im Pfad still zu einem anderen Pfad.") from e
    except OSError as e:
        raise PfadlistenFehler(f"{p} nicht lesbar: {e}") from e
    if "\x00" in roh:
        raise PfadlistenFehler(
            f"{p} enthaelt ein Null-Byte — das ist keine Textliste.")
    # BEWUSST NICHT splitlines(): das trennt zusaetzlich bei U+0085, U+2028,
    # U+2029, U+000B, U+000C und U+001C-1E — allesamt gueltige Zeichen in einem
    # Dateinamen. Ein Pfad mit einem davon zerfiele still in zwei Eintraege,
    # Claim und Abschluss laesen dieselbe falsche Liste, die Fingerabdruecke
    # stimmten ueberein, und zwei falsche Dateien wuerden geloescht
    # (Gegencheck-Fund Runde 4). Getrennt wird an genau EINEM Zeichen; alles
    # Uebrige faengt `_pruefe_pfad` als Vertragsbruch ab.
    # CRLF: GENAU ein abschliessendes \r entfernen — aber NUR bei einer Zeile,
    # die tatsaechlich mit \n beendet war. Steht am Dateiende ein \r ohne
    # folgendes \n, ist es KEIN Zeilenende, sondern ein verbotenes Zeichen im
    # Pfad; frueher wurde es dort still abgeschnitten und `a.md\r` als `a.md`
    # akzeptiert (Gegencheck-Fund Runde 7). Diese Unterscheidung ist nur hier
    # moeglich — `kanonisiere()` sieht die einzelne Zeile ohne ihr Umfeld.
    teile = roh.split("\n")
    letzte_unbeendet = not roh.endswith("\n")
    zeilen = []
    for i, text in enumerate(teile):
        ist_letzte = (i == len(teile) - 1)
        if not (ist_letzte and letzte_unbeendet) and text.endswith("\r"):
            text = text[:-1]
        zeilen.append((i + 1, text))
    return kanonisiere(zeilen, quelle=p, erlaube_leer=erlaube_leer,
                       aus_datei=True)


def _kanonisiere_liste(pfade, ort: str) -> list:
    """Programm-interne Pfadfolge -> kanonische Liste, mit DENSELBEN Regeln wie
    `lade()`.

    Einziger Weg fuer `schreibe()` und `git_pathspec()`. Vorher setzten beide
    eine eigene Mengen-Bildung ein, die `_pruefe_pfad` zwar aufrief, die
    Gross-/Kleinschreibungs-Sperre aus `kanonisiere()` aber nicht erreichte —
    `schreibe()` erzeugte damit Dateien, die `lade()` anschliessend ablehnte
    (Gegencheck-Fund Runde 6). Eine leere Gesamtliste ist hier erlaubt: beide
    Aufrufer haben dafuer ein dokumentiertes Verhalten.
    """
    eintraege = list(enumerate((str(x) for x in pfade), start=1))
    return kanonisiere(eintraege, quelle=ort, erlaube_leer=True,
                       aus_datei=False)


def fingerprint(pfade) -> str:
    """SHA-256 ueber die kanonische Fassung. Gleiche Menge -> gleicher Wert,
    unabhaengig von Reihenfolge und Duplikaten in der Eingabe.

    LAENGENEINDEUTIG kodiert: jeder Pfad geht als `<byteanzahl>:<bytes>` ein.
    Mit einem blossen Trennzeichen waere `["a\\nb"]` nicht von `["a", "b"]` zu
    unterscheiden — und der Fingerabdruck ist genau die Pruefung, die eine
    vertauschte Loeschliste abfangen soll. Ein Pruefwert, der zwei verschiedene
    Mengen gleich nennt, ist schlimmer als keiner.

    Diese Funktion prueft NICHT (sie laeuft auch ueber Listen aus dem Lock, die
    aelter sein koennen als der Vertrag) — sie muss nur eindeutig sein. Deshalb
    auch KEIN Vorfilter auf leere Eintraege: ein leerer Eintrag im Claim wuerde
    sonst gegen eine Liste ohne ihn gleich aussehen. Er soll auffallen.
    """
    kanon = sorted({str(x).replace("\\", "/").strip("/") for x in pfade})
    h = hashlib.sha256()
    for p in kanon:
        roh = p.encode("utf-8")
        h.update(str(len(roh)).encode("ascii"))
        h.update(b":")
        h.update(roh)
    return h.hexdigest()


def schreibe(pfade, zielpfad: str) -> str:
    """Kanonische Liste als Datei ablegen (UTF-8, LF). Rueckgabe: zielpfad.

    Geschrieben wird ueber eine Nebendatei + os.replace: ein abgebrochener
    Lauf hinterlaesst nie eine halbe Liste, auf die ein Folgeschritt
    hereinfaellt.

    GEPRUEFT WIRD BEIM SCHREIBEN GENAUSO STRENG WIE BEIM LESEN. Sonst legte
    diese Funktion Pfade ab, die `lade()` anschliessend anders versteht — ein
    Dateiname mit fuehrendem '#' verschwaende als Kommentar, einer mit
    Zeilenumbruch zerfiele in zwei. Der Transport liefe erfolgreich auf einer
    verkuerzten Liste.
    """
    # KEIN Vorfilter auf leere Einträge: `if str(x).strip()` haette genau die
    # Eintraege still verschluckt, die `_pruefe_pfad` ablehnen soll — eine
    # Quellliste waere verkuerzt worden, obwohl der Vertrag Abbruch verlangt
    # (Gegencheck-Fund Runde 3). Jeder Eintrag geht durch DIESELBE Pruefung wie
    # beim Lesen, Gross-/Kleinschreibungs-Sperre eingeschlossen (Runde 6).
    kanon = _kanonisiere_liste(pfade, "schreibe()")
    ziel = str(zielpfad).replace("\\", "/")
    ordner = os.path.dirname(os.path.abspath(ziel)) or "."
    os.makedirs(ordner, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".pfadliste_", dir=ordner)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            for p in kanon:
                f.write(p + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, ziel)
        tmp = None
    finally:
        if tmp and os.path.exists(tmp):
            with contextlib.suppress(OSError):
                os.remove(tmp)
    return ziel


@contextlib.contextmanager
def git_pathspec(pfade, *, praefix: str = "ks_pathspec_"):
    """Kontextmanager: liefert die git-Argumente fuer eine Massen-Pfadliste.

        with git_pathspec(liste) as gargs:
            subprocess.run(["git", "rm", "--cached", *gargs])

    ZWEI FALLSTRICKE, DIE HIER BEWUSST UMGANGEN WERDEN
    --------------------------------------------------
    1) `git --pathspec-from-file` kennt KEINE Kommentare. Eine `#`-Zeile waere
       fuer git ein Pfad namens `#…` — der Kopf, den `schreibe()` erzeugt, wuerde
       also stillschweigend zu einem Listeneintrag. Diese Datei bekommt deshalb
       nie einen Kopf.
    2) Ohne `--pathspec-file-nul` liest git Anfuehrungszeichen am Zeilenanfang
       als C-Quoting und Backslashes als Escapes. Mit NUL-Trennung ist jeder
       Pfad genau die Bytefolge, die drinsteht — kein Umdeuten.
    3) Ein git-Pathspec ist ein MUSTER, kein Pfad. `*` trifft alles, `.` trifft
       alles. Gemessen: eine Liste mit dem einzigen Eintrag `*` leert bei
       `git rm --cached` den gesamten Index — Rueckgabewert 0, keine Warnung.
       Punkt (2) schuetzt davor NICHT. Deshalb traegt jeder Eintrag hier das
       Praefix `:(literal)`.

    NICHT JEDER git-BEFEHL KANN DAS (gemessen 2026-08-04, git unter Windows)
    ------------------------------------------------------------------------
        koennen es : add · rm · commit · reset · checkout · restore · stash · diff
        koennen es NICHT: ls-files · status · clean · grep

    Fuer die zweite Gruppe hilft dieser Weg nicht. Dort ist die Loesung, den
    Befehl OHNE Pfadliste zu fahren (`git ls-files -z`) und die Menge in Python
    zu schneiden — das ist bei ~1.800 Pfaden ohnehin schneller als 1.800
    Pathspec-Vergleiche. Wichtig, weil der Bauplan `git ls-files <liste>` als
    Schritt vorsah: dieser Aufruf existiert so nicht.

    Damit gilt der V1a-Vertrag auch fuer die spaeteren Schritte A2b/A3, die
    dieselbe ~1.800-Pfad-Liste brauchen und an Einzelargumenten scheitern wuerden.

    LEERE LISTE: git bekommt dann eine leere Datei. `git rm` bricht damit ab
    (fail-closed, kein Alles-Treffer) — der Aufrufer sollte git bei leerer Liste
    aber gar nicht erst starten.
    """
    # Auch hier geprueft: ein Pfad, der den Vertrag verletzt, hat in einem
    # `git rm`-Aufruf nichts verloren. NUL-Trennung wuerde ihn zwar heil
    # uebertragen — aber dann wichen Loeschliste und Manifest voneinander ab.
    kanon = _kanonisiere_liste(pfade, "git_pathspec()")
    ordner = tempfile.mkdtemp(prefix=praefix)
    ziel = os.path.join(ordner, "pathspec.bin").replace("\\", "/")
    try:
        fd, tmp = tempfile.mkstemp(prefix=".pathspec_", dir=ordner)
        with os.fdopen(fd, "wb") as f:
            # `:(literal)` je Eintrag — SONST sind das Muster, keine Pfade.
            # Gemessen: eine Liste mit dem einzigen Eintrag `*` entfernt bei
            # `git rm --cached` den GESAMTEN Index (Rueckgabewert 0, keine
            # Warnung). NUL-Trennung schuetzt davor NICHT — sie verhindert nur
            # das Umdeuten von Anfuehrungszeichen und Backslashes, nicht die
            # Muster-Auswertung. Ohne dieses Praefix waere ein einziges
            # Sonderzeichen in der Liste ein Totalverlust.
            f.write(b"\x00".join(b":(literal)" + p.encode("utf-8") for p in kanon))
            if kanon:
                f.write(b"\x00")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, ziel)
        yield [f"--pathspec-from-file={ziel}", "--pathspec-file-nul"]
    finally:
        with contextlib.suppress(OSError):
            if os.path.exists(ziel):
                os.remove(ziel)
        for rest in (os.listdir(ordner) if os.path.isdir(ordner) else []):
            with contextlib.suppress(OSError):
                os.remove(os.path.join(ordner, rest))
        with contextlib.suppress(OSError):
            os.rmdir(ordner)


@contextlib.contextmanager
def temp_liste(pfade, *, praefix: str = "ks_pfadliste_"):
    """Kontextmanager: kanonische Liste als kurzlebige Datei, danach weg.

    Genutzt fuer Unterprozess-Aufrufe (`--files-from`, `git --pathspec-from-file`),
    damit dort NIE wieder Einzelargumente entstehen — sonst kaeme die
    Argumentgrenze durch die Hintertuer zurueck.
    """
    ordner = tempfile.mkdtemp(prefix=praefix)
    ziel = os.path.join(ordner, "pfade.txt").replace("\\", "/")
    try:
        schreibe(pfade, ziel)
        yield ziel
    finally:
        with contextlib.suppress(OSError):
            if os.path.exists(ziel):
                os.remove(ziel)
        with contextlib.suppress(OSError):
            os.rmdir(ordner)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def cmd_pruefe(args) -> int:
    try:
        pfade = lade(args.datei, erlaube_leer=args.erlaube_leer)
    except PfadlistenFehler as e:
        print(f"[pfadliste] 🔴 {e}", file=sys.stderr)
        return 2
    print(f"[pfadliste] 🟢 {args.datei}: {len(pfade)} Pfad(e), "
          f"Fingerabdruck {fingerprint(pfade)[:16]}")
    return 0


def cmd_selftest(_args) -> int:
    fehler = []

    def check(name, bedingung, detail=""):
        if bedingung:
            print(f"  ✓ {name}")
        else:
            fehler.append(name)
            print(f"  ✗ {name} {detail}")

    def wirft(name, fn, teil=""):
        try:
            fn()
        except PfadlistenFehler as e:
            check(name, (teil in str(e)) if teil else True, f"(Text: {e})")
            return
        except Exception as e:                                   # noqa: BLE001
            check(name, False, f"(falsche Ausnahme: {type(e).__name__} {e})")
            return
        check(name, False, "(keine Ausnahme geworfen)")

    def _verbrauche(kontextmanager):
        with kontextmanager:
            pass

    print("[pfadliste] Selbsttest")

    # --- kanonisiere ---
    def z(*txt):
        return list(enumerate(txt, start=1))

    check("Backslash -> Slash",
          kanonisiere(z(r"a\b\c.py")) == ["a/b/c.py"])
    # Runde 6: BEIDE waren vorher stille Umschreibungen und sind jetzt Abbrueche.
    wirft("Mehrfach-Slash -> Fehler (nicht still zusammengezogen)",
          lambda: kanonisiere(z("a//b///c.py")), "doppelter Schraegstrich")
    wirft("abschliessender Slash -> Fehler (Verzeichnis, nicht Datei)",
          lambda: kanonisiere(z("a/b/")), "endet auf")
    check("echte Leerzeile ignoriert",
          kanonisiere(z("", "a.py", "")) == ["a.py"])
    # KEINE Kommentare mehr: '#datei.md' ist ein Pfad, kein Kommentar.
    check("'#' ist ein normaler Pfad-Anfang, kein Kommentar",
          kanonisiere(z("#datei.md")) == ["#datei.md"])
    check("sortiert",
          kanonisiere(z("z.py", "a.py", "m.py")) == ["a.py", "m.py", "z.py"])
    check("exaktes Duplikat still entfernt",
          kanonisiere(z("a.py", "a.py")) == ["a.py"])
    wirft("Leerzeichen am Rand -> Fehler (nie stilles Trimmen)",
          lambda: kanonisiere(z("  a.py  ")), "am Rand von")
    wirft("Tabulator am Rand -> Fehler",
          lambda: kanonisiere(z("\ta.py")), "am Rand von")
    check("Leerliste erlaubt, wenn ausdruecklich",
          kanonisiere(z("", ""), erlaube_leer=True) == [])

    wirft("absoluter Windows-Pfad -> Fehler",
          lambda: kanonisiere(z("X:/ordner/a.py")), "absoluter Pfad")
    wirft("absoluter POSIX-Pfad -> Fehler",
          lambda: kanonisiere(z("/etc/passwd")), "absoluter Pfad")
    wirft("UNC-Pfad -> Fehler",
          lambda: kanonisiere(z(r"\\server\share\a.py")), "absoluter Pfad")
    wirft("'..' -> Fehler",
          lambda: kanonisiere(z("a/../../b.py")), "fuehrt aus dem Repo")
    wirft("Gross-/Klein-Kollision -> Fehler",
          lambda: kanonisiere(z("a/B.py", "a/b.py")), "Gross-/Kleinschreibung")
    wirft("leere Liste -> Fehler (Default)",
          lambda: kanonisiere(z("", "")), "keine einzige Pfadzeile")
    wirft("nur Schraegstriche -> Fehler",
          lambda: kanonisiere(z("///")), "")

    # --- Runde 6: Schreiben ist genauso streng wie Lesen ---
    wirft("schreibe(): Gross-/Klein-Kollision -> Fehler",
          lambda: schreibe(["A.md", "a.md"], os.path.join(
              tempfile.mkdtemp(prefix="ks_pl6_"), "l.txt")),
          "Gross-/Kleinschreibung")
    wirft("git_pathspec(): Gross-/Klein-Kollision -> Fehler",
          lambda: _verbrauche(git_pathspec(["A.md", "a.md"])),
          "Gross-/Kleinschreibung")
    wirft("schreibe(): leerer Eintrag -> Fehler (nie stilles Verschlucken)",
          lambda: schreibe(["a.md", ""], os.path.join(
              tempfile.mkdtemp(prefix="ks_pl6_"), "l.txt")),
          "leerer Pfad")
    # Faengt als Rand-Weissraum (\r ist Weissraum) — entscheidend ist, DASS es
    # abbricht statt still zu kuerzen, wie es beim Lesen aus einer Datei richtig
    # waere.
    wirft("schreibe(): Eintrag mit \\r -> Fehler (kein CRLF-Trimmen im Speicher)",
          lambda: schreibe(["a.md\r"], os.path.join(
              tempfile.mkdtemp(prefix="ks_pl6_"), "l.txt")),
          "am Rand von")

    # --- Runde 7: \r am Dateiende ist KEIN Zeilenende ---
    _d7 = tempfile.mkdtemp(prefix="ks_pl7_")

    def _datei(name, rohbytes):
        pf = os.path.join(_d7, name)
        with open(pf, "wb") as fh:
            fh.write(rohbytes)
        return pf

    check("lade: echtes CRLF bleibt toleriert",
          lade(_datei("crlf.txt", b"a.md\r\nb.md\r\n")) == ["a.md", "b.md"])
    check("lade: CRLF auch ohne letzten Umbruch",
          lade(_datei("crlf2.txt", b"a.md\r\nb.md")) == ["a.md", "b.md"])
    # Faengt als Rand-Weissraum (\r IST Weissraum). Entscheidend ist, DASS es
    # abbricht, statt `a.md\r` still als `a.md` zu akzeptieren.
    wirft("lade: einzelnes \\r am Dateiende -> Fehler (kein Zeilenende)",
          lambda: lade(_datei("cr_eof.txt", b"a.md\r")), "am Rand von")
    wirft("lade: \\r am Ende der letzten Zeile -> Fehler",
          lambda: lade(_datei("cr_eof2.txt", b"a.md\r\nb.md\r")),
          "am Rand von")

    # --- Runde 8: U+FEFF im Pfad ist von einem BOM nicht unterscheidbar ---
    wirft("kanonisiere: U+FEFF am Pfad-Anfang -> Fehler",
          lambda: kanonisiere(z("﻿a.md")), "U+FEFF")
    wirft("kanonisiere: U+FEFF mitten im Pfad -> Fehler",
          lambda: kanonisiere(z("a﻿b.md")), "U+FEFF")
    wirft("schreibe(): U+FEFF -> Fehler (kein stiller Pfad-Wechsel im Rundlauf)",
          lambda: schreibe(["﻿a.md"], os.path.join(
              tempfile.mkdtemp(prefix="ks_pl8_"), "l.txt")), "U+FEFF")
    wirft("git_pathspec(): U+FEFF -> Fehler",
          lambda: _verbrauche(git_pathspec(["﻿a.md"])), "U+FEFF")
    # Ein BOM als KODIERUNGS-Marke am Dateianfang bleibt erlaubt — nur ein
    # U+FEFF im Pfad selbst nicht.
    check("lade: BOM am Dateianfang weiterhin toleriert",
          lade(_datei("bom.txt", "﻿a.md\nb.md\n".encode("utf-8")))
          == ["a.md", "b.md"])

    # Der Kernfall aus Runde 6: was `schreibe()` ablegt, muss `lade()` lesen
    # koennen. Vorher konnte `schreibe()` eine Datei erzeugen, an der `lade()`
    # abbrach.
    _rt = os.path.join(tempfile.mkdtemp(prefix="ks_pl6_"), "rt.txt")
    _quelle = ["b/z.md", "a.md", "a.md", r"c\d.md"]
    check("schreibe() -> lade() ist rund (Rueckreise)",
          lade(schreibe(_quelle, _rt)) == ["a.md", "b/z.md", "c/d.md"])

    # Zeilennummer muss stimmen — sonst ist der Fehler in 1.800 Zeilen unauffindbar
    try:
        kanonisiere(z("a.py", "b.py", "/absolut.py"), quelle="X")
        check("Zeilennummer im Fehlertext", False, "(keine Ausnahme)")
    except PfadlistenFehler as e:
        check("Zeilennummer im Fehlertext", "X:3" in str(e), f"(Text: {e})")

    # --- fingerprint ---
    check("Fingerabdruck reihenfolge-unabhaengig",
          fingerprint(["b.py", "a.py"]) == fingerprint(["a.py", "b.py"]))
    check("Fingerabdruck duplikat-unabhaengig",
          fingerprint(["a.py", "a.py"]) == fingerprint(["a.py"]))
    check("Fingerabdruck unterscheidet Mengen",
          fingerprint(["a.py"]) != fingerprint(["a.py", "b.py"]))
    check("Fingerabdruck stabil ueber Trennzeichen",
          fingerprint([r"a\b.py"]) == fingerprint(["a/b.py"]))
    # Ein Pruefwert, der zwei verschiedene Mengen gleich nennt, wuerde eine
    # vertauschte Loeschliste bestaetigen statt sie abzufangen.
    check("Fingerabdruck ist laengeneindeutig ('a\\nb' ≠ 'a','b')",
          fingerprint(["a\nb"]) != fingerprint(["a", "b"]))
    check("Fingerabdruck: 'ab' ≠ 'a','b'",
          fingerprint(["ab"]) != fingerprint(["a", "b"]))

    # --- Schreiben muss so streng pruefen wie Lesen ---
    # '#datei.md' ist jetzt ein gueltiger Pfad — Rundlauf muss ihn erhalten.
    wirft("schreibe: Zeilenumbruch im Pfad -> Fehler (zerfiele in zwei)",
          lambda: schreibe(["a\nb.md"], os.devnull), "Zeilentrennzeichen")
    # Nicht nur \n: Pythons splitlines() trennt an zehn Zeichen. Jedes einzelne
    # muss abgewiesen werden — sonst zerfaellt ein Pfad still in zwei Eintraege.
    for _code in (0x0A, 0x0D, 0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029):
        _ch = chr(_code)
        check(f"Trennzeichen U+{_code:04X}: splitlines wuerde hier trennen",
              len(("a" + _ch + "b").splitlines()) == 2)
        wirft(f"Trennzeichen U+{_code:04X} im Pfad -> Fehler",
              lambda c=_ch: kanonisiere([(1, "ordner/a" + c + "b.md")]),
              "Zeilentrennzeichen")
        wirft(f"Trennzeichen U+{_code:04X} beim Schreiben -> Fehler",
              lambda c=_ch: schreibe(["ordner/a" + c + "b.md"], os.devnull),
              "Zeilentrennzeichen")
    wirft("schreibe: absoluter Pfad -> Fehler",
          lambda: schreibe(["X:/x/a.md"], os.devnull), "absoluter Pfad")
    wirft("schreibe: '..' -> Fehler",
          lambda: schreibe(["a/../../b.md"], os.devnull), "fuehrt aus dem Repo")
    wirft("schreibe: Leerzeichen am Rand -> Fehler",
          lambda: schreibe([" a.md"], os.devnull), "am Rand von")
    wirft("git_pathspec: Vertragsbruch -> Fehler statt heiler Uebertragung",
          lambda: _verbrauche(git_pathspec(["a\nb.md"])), "Zeilentrennzeichen")
    wirft("schreibe: leerer Eintrag -> Fehler (kein stiller Vorfilter)",
          lambda: schreibe(["a.md", ""], os.devnull), "leerer Pfad")
    wirft("schreibe: Eintrag nur aus Leerraum -> Fehler",
          lambda: schreibe(["a.md", "   "], os.devnull), "am Rand von")
    wirft("git_pathspec: leerer Eintrag -> Fehler",
          lambda: _verbrauche(git_pathspec(["a.md", ""])), "leerer Pfad")
    check("Fingerabdruck: leerer Eintrag faellt auf (kein Vorfilter)",
          fingerprint(["a.md", ""]) != fingerprint(["a.md"]))
    # Beim LESEN ist '#' per Vertrag Kommentar — auch eingerueckt. Ein Pfad
    # `#datei.md` ist dort nicht rettbar; genau deshalb verbietet `schreibe()`
    # ihn (Test oben). Zweite Absicherung: verschwindet ein Pfad still, weicht
    # der Fingerabdruck vom Claim ab und der Abschluss stoppt.
    wirft("eingerueckte Zeile -> Fehler (kein stilles Trimmen)",
          lambda: kanonisiere([(1, "   a.md")]), "am Rand von")

    # --- lade / schreibe / temp_liste ---
    ordner = tempfile.mkdtemp(prefix="ks_pfadliste_test_")
    try:
        gut = os.path.join(ordner, "gut.txt")
        with open(gut, "w", encoding="utf-8", newline="\n") as f:
            f.write("z.py\na.py\n\nz.py\n")
        check("lade: kanonisch + dedupliziert + sortiert",
              lade(gut) == ["a.py", "z.py"])

        bom = os.path.join(ordner, "bom.txt")
        with open(bom, "w", encoding="utf-8-sig", newline="\n") as f:
            f.write("a.py\n")
        check("lade: BOM toleriert", lade(bom) == ["a.py"])

        crlf = os.path.join(ordner, "crlf.txt")
        with open(crlf, "wb") as f:
            f.write(b"a.py\r\nb.py\r\n")
        check("lade: CRLF toleriert", lade(crlf) == ["a.py", "b.py"])

        # Der Fund aus Runde 4, an der ECHTEN Datei nachgestellt: ein Pfad mit
        # U+2028 darf nicht in zwei Eintraege zerfallen.
        exot = os.path.join(ordner, "exot.txt")
        with open(exot, "w", encoding="utf-8", newline="") as f:
            f.write("ordner/a" + chr(0x2028) + "b.md\n")
        wirft("lade: U+2028 in der Datei -> Fehler statt zwei Eintraegen",
              lambda: lade(exot), "Zeilentrennzeichen")
        for _c in (0x85, 0x0B, 0x0C, 0x1C):
            with open(exot, "w", encoding="utf-8", newline="") as f:
                f.write("ordner/a" + chr(_c) + "b.md\n")
            wirft(f"lade: U+{_c:04X} in der Datei -> Fehler",
                  lambda: lade(exot), "Zeilentrennzeichen")

        latin = os.path.join(ordner, "latin.txt")
        with open(latin, "wb") as f:
            f.write("caf\u00e9/datei.py\n".encode("latin-1"))
        wirft("lade: Nicht-UTF-8 -> Fehler", lambda: lade(latin), "nicht UTF-8")

        binaer = os.path.join(ordner, "bin.txt")
        with open(binaer, "wb") as f:
            f.write(b"a.py\x00b.py\n")
        wirft("lade: Null-Byte -> Fehler", lambda: lade(binaer), "Null-Byte")

        wirft("lade: fehlende Datei -> Fehler",
              lambda: lade(os.path.join(ordner, "gibtsnicht.txt")), "nicht gefunden")
        wirft("lade: leerer Pfad -> Fehler", lambda: lade(""), "kein Pfad")

        leer = os.path.join(ordner, "leer.txt")
        with open(leer, "w", encoding="utf-8") as f:
            f.write("\n\n")
        wirft("lade: leere Liste -> Fehler (Default)",
              lambda: lade(leer), "keine einzige Pfadzeile")
        check("lade: leere Liste ok wenn ausdruecklich",
              lade(leer, erlaube_leer=True) == [])

        ziel = os.path.join(ordner, "raus", "liste.txt")
        schreibe(["b.py", "a.py", "a.py"], ziel)
        with open(ziel, encoding="utf-8") as f:
            inhalt = f.read()
        check("schreibe: keine Kopfzeile (Format kennt keine Kommentare)",
              not inhalt.startswith("#"), repr(inhalt[:20]))
        check("schreibe: LF, sortiert, dedupliziert",
              inhalt.endswith("a.py\nb.py\n") and "\r" not in inhalt, repr(inhalt))
        check("Rundlauf schreibe -> lade", lade(ziel) == ["a.py", "b.py"])
        check("schreibe: keine Nebendatei zurueckgelassen",
              [n for n in os.listdir(os.path.dirname(ziel))
               if n.startswith(".pfadliste_")] == [])

        with temp_liste(["x.py", "y.py"]) as tl:
            check("temp_liste: Datei da + lesbar", lade(tl) == ["x.py", "y.py"])
            merker = tl
        check("temp_liste: danach weg", not os.path.exists(merker))
        check("temp_liste: Ordner danach weg",
              not os.path.exists(os.path.dirname(merker)))

        # 1.800 Pfade: der eigentliche Anlass. Als Argumentfolge waere das ueber
        # der Windows-Grenze — als Datei nicht.
        viele = [f"_runtime/temp_reports/datei_{i:05d}.md" for i in range(1800)]
        with temp_liste(viele) as tl:
            check("1.800 Pfade: Rundlauf vollstaendig", lade(tl) == sorted(viele))
            check("1.800 Pfade: Kommandozeile waere zu lang",
                  sum(len(p) + 1 for p in viele) > 32767,
                  f"({sum(len(p) + 1 for p in viele)} Zeichen)")
            check("1.800 Pfade: Dateiweg ist kurz", len(tl) < 260, tl)

        # --- git_pathspec: gegen echtes git, nicht gegen eine Annahme ---
        import subprocess
        repo = os.path.join(ordner, "gitrepo")
        os.makedirs(repo, exist_ok=True)

        def g(*a, **kw):
            return subprocess.run(["git", "-C", repo, *a], capture_output=True,
                                  text=True, **kw)

        if subprocess.run(["git", "--version"], capture_output=True).returncode != 0:
            check("git_pathspec: git vorhanden", False, "(git nicht aufrufbar)")
        else:
            g("init", "-q")
            g("config", "user.email", "t@t")
            g("config", "user.name", "t")
            namen = [f"unter/datei_{i:04d}.md" for i in range(300)] + ["behalten.md"]
            for n in namen:
                p = os.path.join(repo, n)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write("x\n")
            g("add", "-A")
            g("commit", "-qm", "start")

            zu_loeschen = [n for n in namen if n != "behalten.md"]
            with git_pathspec(zu_loeschen) as gargs:
                r = g("rm", "--cached", "-q", *gargs)
            check("git_pathspec: git rm --cached nimmt die Datei an",
                  r.returncode == 0, r.stderr.strip())
            uebrig = g("ls-files").stdout.split()
            check("git_pathspec: genau die Liste entfernt, der Rest bleibt",
                  uebrig == ["behalten.md"], str(uebrig[:5]))

            # Der eigentliche Fallstrick: ein '#'-Kopf waere fuer git ein PFAD.
            # Beleg, warum das Format keine Kommentare kennt: git liest eine
            # '#'-Zeile als Pfad, nicht als Kommentar.
            g("reset", "-q", "--hard")
            kopf_ps = os.path.join(ordner, "kopf.txt")
            with open(kopf_ps, "w", encoding="utf-8", newline="\n") as f:
                f.write("# Kopfzeile\nbehalten.md\n")
            r_kopf = g("rm", "--cached", "-q", f"--pathspec-from-file={kopf_ps}")
            check("git: '#'-Zeile ist fuer git ein PFAD (Beleg des Fallstricks)",
                  r_kopf.returncode != 0
                  or "# Kopfzeile" in (r_kopf.stderr + r_kopf.stdout),
                  f"(rc={r_kopf.returncode}) {r_kopf.stderr.strip()[:120]}")

            g("reset", "-q", "--hard")
            with git_pathspec([]) as gargs_leer:
                r_leer = g("rm", "--cached", "-q", *gargs_leer)
            danach = g("ls-files").stdout.split()
            check("git_pathspec: leere Liste trifft NICHTS (kein Alles-Treffer)",
                  len(danach) == len(namen),
                  f"(rc={r_leer.returncode}, {len(danach)} von {len(namen)} übrig)")

            # Welche git-Befehle den Datei-Weg ueberhaupt koennen, ist gemessen —
            # nicht angenommen. `git ls-files` kann es NICHT, obwohl der Bauplan
            # es als Schritt vorsah; das faellt hier auf, nicht erst im Betrieb.
            def _kennt(befehl):
                r = subprocess.run(["git", befehl, "--pathspec-from-file=NICHTDA",
                                    "--pathspec-file-nul"], capture_output=True, text=True)
                return "unknown option" not in r.stderr
            check("git_pathspec: 'git rm' kann den Datei-Weg", _kennt("rm"))
            check("git_pathspec: 'git add' kann den Datei-Weg", _kennt("add"))
            check("git_pathspec: 'git ls-files' kann ihn NICHT (dokumentierte Grenze)",
                  not _kennt("ls-files"))
            check("git_pathspec: 'git status' kann ihn NICHT (dokumentierte Grenze)",
                  not _kennt("status"))

            # Der schwerste Fund des Gegenchecks: ein Pathspec ist ein MUSTER.
            # Ohne :(literal) leert der Eintrag `*` den gesamten Index —
            # Rueckgabewert 0, keine Warnung, alles weg.
            g("reset", "-q", "--hard")
            roh_ps = os.path.join(ordner, "roh.bin")
            with open(roh_ps, "wb") as f:
                f.write(b"*\x00")
            r_roh = g("rm", "--cached", "-q", f"--pathspec-from-file={roh_ps}",
                      "--pathspec-file-nul")
            check("git_pathspec: OHNE :(literal) leert '*' den Index (Beleg der Gefahr)",
                  r_roh.returncode == 0 and not g("ls-files").stdout.strip(),
                  f"(rc={r_roh.returncode})")
            g("reset", "-q", "--hard")
            with git_pathspec(["*"]) as gargs_stern:
                r_stern = g("rm", "--cached", "-q", *gargs_stern)
            uebrig_stern = g("ls-files").stdout.split()
            check("git_pathspec: MIT :(literal) trifft '*' nichts (Index unberührt)",
                  len(uebrig_stern) == len(namen),
                  f"(rc={r_stern.returncode}, {len(uebrig_stern)} von {len(namen)})")
            g("reset", "-q", "--hard")
            with git_pathspec(["."]) as gargs_punkt:
                g("rm", "--cached", "-q", *gargs_punkt)
            check("git_pathspec: MIT :(literal) trifft '.' nichts",
                  len(g("ls-files").stdout.split()) == len(namen))
            g("reset", "-q", "--hard")
    finally:
        for wurzel, _d, dateien in os.walk(ordner, topdown=False):
            for n in dateien:
                with contextlib.suppress(OSError):
                    os.remove(os.path.join(wurzel, n))
            with contextlib.suppress(OSError):
                os.rmdir(wurzel)

    print(f"\n[pfadliste] {'🔴 ' + str(len(fehler)) + ' Fehler' if fehler else '🟢 alle Tests gruen'}")
    return 1 if fehler else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="pfadliste", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    pp = sub.add_parser("pruefe", help="Listendatei gegen den Vertrag pruefen")
    pp.add_argument("--datei", required=True)
    pp.add_argument("--erlaube-leer", action="store_true", dest="erlaube_leer")
    pp.set_defaults(func=cmd_pruefe)

    ps = sub.add_parser("selftest", help="Selbsttest")
    ps.set_defaults(func=cmd_selftest)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
