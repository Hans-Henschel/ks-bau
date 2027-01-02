#!/usr/bin/env python3
"""befunde — Form-Werkzeug fuer die KS-Befund-Akten.

Konzept: Archiv-Papier KONZEPT_SYS-BEFUNDAKTEN-01.md (SYS-BEFUNDAKTEN-01, W1);
Ablage-Form: Archiv-Memo MEMO_SYS-PCLAST-01_T2019-Plan.md (Ticket #2019).

Mehrere Akten, eine Aufgabe: sie sollen die Frage "kommt dieses Bild schon vor?"
beantworten koennen. Die Akten liegen im Papier-Ordner `befunde` unter der
Papier-Wurzel (`wurzeln.papier_basis`):

  MEMO_Pruefer-Ausfaelle.md                   Chronik der Pruef-Ausfaelle (Tabelle)
  MEMO_Bau-Fehlerbilder.md                    Katalog der Bauarten (Prosa + Belegfaelle)
  MEMO_Graph-Betriebsbefunde.md               Betriebsbefunde des Bau-Graphen (Abschnitte;
                                              add-befund / loesen-befund [--teil n], Kennung `48-r8`)
  MEMO_Ticketweg-Befunde.md                   Befunde des Ticket-Wegs von `auf` bis Merge
                                              (gleiche Abschnitts-Form; add-befund /
                                              loesen-befund --akte ticketweg, Kennung `3-t1067`;
                                              ohne Sperrpruefung, SYS-LANDEAKTE-01)
  MEMO_Fremdrepo-Befunde.md                   Befunde, die nur wegen eines Fremd-Projekts
                                              auftreten (gleiche Abschnitts-Form; add-befund /
                                              loesen-befund --akte fremdrepo; ohne Sperrpruefung)

Ablage-Form (Ticket #2019): Die Hauptdatei traegt Kopf, Regeln, Register/Katalog und den
Altbestand. JEDER NEUE Eintrag ist eine eigene Einzeldatei im Ordner neben der Hauptdatei
(graph/, ticketweg/, fremdrepo/, ausfaelle/, fehlerbilder/), Name
`<teil>_<JJJJMMTT>T<hhmmss>Z_<6 hex>.md`. Zwei Zweige beruehren damit nie dieselbe Datei,
und Git meldet beim Zusammenfuehren keinen Konflikt. Gezaehlt wird bei Bedarf (`zaehlen`),
nichts davon wird gespeichert; gelesen wird Hauptdatei + Einzeldateien (`zeigen`, `suche`).

Grundsatz: die Ablage bleibt Markdown. Das Werkzeug prueft FORM und schreibt
FORM — es urteilt NICHT, welches Fehlerbild vorliegt. Das bleibt Menschen- bzw.
Agenten-Urteil (Hans-Entscheid 2026-08-06, "Disziplin, kein Skript"; die dort
genannte Ausnahme "Bau nur wenn die Disziplin nachweislich nicht traegt" ist
gemessen eingetreten: 118 Etiketten-Schreibweisen auf 298 Datenzeilen).

Die erlaubten Etiketten werden ABGELEITET, nie danebengepflegt:
  Ausfall-Akte      Fettdruck-Absaetze  **A · Titel**      im Katalog-Abschnitt
  Fehlerbilder-Akte H2-Ueberschriften   ## 12 · Titel

Bestandsschutz: der harte Teil des Checks gilt fuer Eintraege ab STICHTAG.
Aeltere Luecken werden getrennt und namentlich gemeldet, nicht als Fehler
gezaehlt — ein Check, der am ersten Tag gegen den eigenen Bestand rot steht,
wird abgeschaltet statt befolgt.

Exit-Vertrag:
  0  sauber (Bestandshinweise moeglich, sie zaehlen nicht als Fehler)
  check: 2 Formfehler (auch fehlende Akte/Abschnitt/Tabelle, leerer Katalog oder
     Typ-Register, verwaister Marker, unbekannte Bauart); Funde gewinnen vor Ausfall.
     cmd_check besitzt die Fund-Liste vor jedem Schritt und vor Diagnose/Ausgabe.
  check: Nicht UTF-8 kodierte Akten sind Fund 2 (Ausweg: als UTF-8 speichern).
  check: 3 nur System-Lesefehler, unaufloesbarer Papier-Ort oder Pruefer-Absturz;
     je Pruefschritt laut gesammelt (Traceback nur bei unerwarteten Ausnahmen),
     NIE stilles Gruen
  add-befund / loesen-befund: 0 geschrieben, 3 Eingabe/Form ungueltig (nichts geschrieben).
  einordnen: 0 geschrieben (oder Probelauf), 2 CLI-Aufruf ungueltig,
      3 Auswahl/Gegenprobe/Form ungueltig (nichts geschrieben);
  offene-fragezeichen / zaehlen / zeigen: 0 gelesen, 2 CLI-Aufruf ungueltig, 3 nicht lesbar.
  (Exit 4 „Akte gesperrt“ ist mit W-ABBAU-11 entfallen: es gibt keine Sperrtafel mehr.)
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import datetime
import os
import re
import secrets
import sys
from pathlib import Path

import wurzeln
from set_schalter import ist_ticket_kennung, ticket_kennung_aus_cwd
from pruef_sammlung import PruefSammlung, sicherer_text, traceback_bei_unerwartetem

# Test-/Sandbox-Seam (W-KONT-5): KS_BEFUNDE_DIR lenkt die Akten-Ablage in einen
# anderen Ordner UM (redirect, NICHT abschalten). Grund: seit W-KONT-5 schreibt
# build.py automatisch in die Ausfall-Akte; ohne einen Umlenk-Punkt kaeme jeder
# Subprozess-Test in die versionierte Datei. Unset (Regelfall) => der echte
# Befund-Ordner unter der Papier-Wurzel. Wird der Ort umgelenkt, wandert REPO mit, damit die
# `relative_to(REPO)`-Pfadausgaben gueltig bleiben (Muster wie test_befunde.Fall).
class _UnaufgeloesterPfad:
    """Kein Ersatz-Ort: erst der Zugriff wirft den urspruenglichen Fehler.

    So kann der Import auch bei fehlendem Ticket-Papier gelingen und der
    Aufrufer anschliessend mit akten_ort() einen ausdruecklichen Baum waehlen.
    """

    def __init__(self, fehler):
        self.fehler = fehler

    def __getattr__(self, name):
        raise self.fehler

    def __fspath__(self):
        raise self.fehler

    def __str__(self):
        raise self.fehler

    def __truediv__(self, name):
        return self


try:
    _PAPIER_BASIS = Path(wurzeln.papier_basis())
except wurzeln.WurzelFehler as _fehler:
    _PAPIER_BASIS = _UnaufgeloesterPfad(_fehler)

_BEFUNDE_DIR = os.environ.get("KS_BEFUNDE_DIR", "").strip()
if _BEFUNDE_DIR:
    REPO = Path(_BEFUNDE_DIR)
    _AKTEN_BASIS = REPO
else:
    REPO = _PAPIER_BASIS
    _AKTEN_BASIS = REPO / wurzeln.REL_BEFUNDE

AUSFALL = _AKTEN_BASIS / "MEMO_Pruefer-Ausfaelle.md"
FEHLERBILDER = _AKTEN_BASIS / "MEMO_Bau-Fehlerbilder.md"
AUSFALL_ARCHIV = _AKTEN_BASIS / "ARCHIV_Pruefer-Ausfaelle.md"
GRAPH = _AKTEN_BASIS / "MEMO_Graph-Betriebsbefunde.md"
TICKETWEG = _AKTEN_BASIS / "MEMO_Ticketweg-Befunde.md"
FREMDREPO = _AKTEN_BASIS / "MEMO_Fremdrepo-Befunde.md"

# Marker-Wächter (#2304 E2): `check` sucht hier rekursiv nach Marker-Zeilen. Bewusst der echte Ordner
# Befund-Ordner der Papier-Wurzel und NICHT KS_BEFUNDE_DIR (die Testsuite lenkt dieses auf eingefrorene Kopien um, die noch
# Marker tragen); Tests lenken nur diese Konstante um.
MARKER_BASIS = _PAPIER_BASIS / wurzeln.REL_BEFUNDE


@contextlib.contextmanager
def akten_ort(workspace_root=None):
    """Akten fuer einen ausdruecklichen Aufrufer-Baum, danach den Ort zuruecksetzen.

    Ohne Baum bleibt der Import-Ort unveraendert. KS_BEFUNDE_DIR geht wie
    bisher vor. Fehlt im ausdruecklichen Baum die Ausfall-Akte, darf allein
    der Aufrufer-Baum mit vorhandener Akte einspringen (laut auf stderr).
    Modul-Pfade werden nur fuer den synchronen Schreib-Abschnitt umgebunden.
    """
    if workspace_root is None:
        yield
        return
    umlenkung = os.environ.get("KS_BEFUNDE_DIR", "").strip()
    if umlenkung:
        # Die ausdrueckliche Sandbox braucht keine Papier-Aufloesung.
        repo = basis = Path(umlenkung)
        marker = MARKER_BASIS
    else:
        repo = Path(wurzeln.papier_basis(workspace_root=workspace_root))
        basis = repo / wurzeln.REL_BEFUNDE
        if not (basis / "MEMO_Pruefer-Ausfaelle.md").is_file():
            # Systemgrenze: der Haupt-Klon traegt selbst keine Papier-Akte.
            # Git-Wurzel auch aus Unterordnern, ohne REPO_ROOT als Ersatz-Ort.
            aufrufer_baum = wurzeln._git_toplevel(str(Path.cwd())) or str(Path.cwd())
            aufrufer_repo = Path(wurzeln.papier_basis(workspace_root=aufrufer_baum))
            aufrufer_basis = aufrufer_repo / wurzeln.REL_BEFUNDE
            if (aufrufer_basis / "MEMO_Pruefer-Ausfaelle.md").is_file():
                print("HINWEIS: Ausfall-Akte fehlt am ausdruecklichen Ort %s; "
                      "verwende Akte des Aufrufer-Ordners %s (%s)."
                      % (workspace_root, Path.cwd(), aufrufer_basis), file=sys.stderr)
                repo, basis = aufrufer_repo, aufrufer_basis
        marker = basis
    pfade = ("AUSFALL", "FEHLERBILDER", "AUSFALL_ARCHIV", "GRAPH", "TICKETWEG", "FREMDREPO")
    dateinamen = ("MEMO_Pruefer-Ausfaelle.md", "MEMO_Bau-Fehlerbilder.md",
                  "ARCHIV_Pruefer-Ausfaelle.md", "MEMO_Graph-Betriebsbefunde.md",
                  "MEMO_Ticketweg-Befunde.md", "MEMO_Fremdrepo-Befunde.md")
    neu = {name: basis / dateiname for name, dateiname in zip(pfade, dateinamen)}
    neu.update(REPO=repo, _AKTEN_BASIS=basis, MARKER_BASIS=marker)
    vorher = {name: globals()[name] for name in neu}
    try:
        globals().update(neu)
        yield
    finally:
        globals().update(vorher)


MARKER_ZEILE = re.compile(r"^<!-- /?befunde:[a-z]+ -->\s*$")

AKTE_AUSFALL_REL = wurzeln.REL_BEFUNDE + "/MEMO_Pruefer-Ausfaelle.md"
AKTE_FEHLER_REL = wurzeln.REL_BEFUNDE + "/MEMO_Bau-Fehlerbilder.md"
AKTE_GRAPH_REL = wurzeln.REL_BEFUNDE + "/MEMO_Graph-Betriebsbefunde.md"
# Bewusst ohne die Ticket-Weg- und die Fremdrepo-Akte (SYS-LANDEAKTE-01 E2).
AKTEN_ALLE = (AKTE_AUSFALL_REL, AKTE_FEHLER_REL, AKTE_GRAPH_REL)

# Tag der Einfuehrung (SYS-BEFUNDAKTEN-01 W1). Hart geprueft wird alles, was NACH
# diesem Tag eingetragen wird — der Einfuehrungstag selbst zaehlt noch zum Bestand.
# Grund: die Regeln stehen erst seit diesem Tag in den Akten; wer vorher oder am selben
# Tag eingetragen hat, konnte sie nicht kennen. Ein Check, der am ersten Tag gegen den
# eigenen Bestand rot steht, wird abgeschaltet statt befolgt.
STICHTAG = "2026-08-17"

# --- Muster (je Akte verschieden, in Gegencheck-Runde 2 nachgemessen) -------
KATALOG_UEBERSCHRIFT = "## Die bekannten Fehlerbilder"
REIHE_UEBERSCHRIFT = "## Die Reihe"
BILD_DEF = re.compile(r"^\*\*([A-Z]) · ")
BAUART_DEF = re.compile(r"^## (\d+[a-z]?) · ")
BELEGFALL = re.compile(r"^\*\*Belegfall\b")
# Ende eines Belegfall-Blocks. Frueher stand hier eine feste Fensterbreite von sieben
# Zeilen; die traf die Akte nicht: laengere Belegfaelle zwangen die Fundstelle mitten
# in einen Satz, sonst sah der Check sie nicht (Audit-Tor R2, 2026-08-17). Jetzt reicht
# der Block bis zur naechsten Struktur-Grenze — dieselbe Grenze, die ein Leser sieht.
BELEGFALL_ENDE = re.compile(r"^(\*\*Belegfall\b|## |---\s*$|\*\*Der richtige Griff)")
# `*Richtiger Griff:*` stand hier zwischen Audit-Tor R8 und R10 und war ein Fehlgriff:
# `add-belegfall` schreibt diese Zeile ALS TEIL des Belegfalls, sie ist sein Inhalt und
# nicht seine Grenze. Als Grenze haette sie eine dort stehende Fundstelle unsichtbar
# gemacht (R10). Grenze ist nur, was einem ANDEREN Belegfall oder dem Abschnitt gehoert:
# der naechste Belegfall, eine Ueberschrift, ein Trenner, der Abschnitts-Absatz
# `**Der richtige Griff`.
FUNDSTELLE = re.compile(r"[\w./-]+\.\w+:\d+")
# Ausdrueckliche Fundstellen-Angabe mit benannter Datei (Wortlaut-Anker statt Zeile).
# Die Laengen-Auflage stammt aus dem Audit-Tor R7: ohne sie genuegte ein inhaltsleeres
# '**Fundstelle:** `x.md`' — eine Datei zu nennen ist noch keine Antwort auf die Frage
# WO. Verlangt wird der Datei-Name PLUS ein Satz, der die Stelle benennt.
FUNDSTELLE_SATZ = re.compile(
    r"^\*\*Fundstelle:\*\*[^\n]*`[\w./-]+\.\w+`(?:[^\n]*?\b\w{2,}\b){6,}", re.M)
# GENANNTE GRENZE (Audit-Tor R8): sechs Woerter sind eine Form-Auflage, keine
# Inhalts-Pruefung. Wer eine Fundstelle mit Fuellwoertern erfindet, kommt durch —
# gegen absichtliche Taeuschung schuetzt kein Muster. Die Auflage schliesst den
# Fall, der real vorkam: eine Zeile, die nur einen Datei-Namen nennt.
DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# Alte Akten-Zeilen aus der Set-Zeit bleiben Daten (#1322, W-ABBAU-11): `einordnen`
# prueft nur noch die Aufrufer-Kennung `--set-id` (alte Set-Kennungen bleiben
# erlaubt, keine Bindung der Zeile an eine Sitzung); `offene-fragezeichen` zaehlt
# danach, welchem frueheren Set eine Zeile gehoert. `set-?` (Platzhalter der Automatik, "unbekannt") trifft
# das Muster bewusst NICHT. Das Muster ist aus Teilen zusammengesetzt, damit die
# Datei sich im Messbefehl nicht selbst trifft.
_ALTE_SET_ZEILE = re.compile(
    "^(?:set-[a-f]"                          # Legacy-Form
    "|set-[a-z]{2,4}-[1-9][0-9]*"            # Eigentuer-Form
    "|" + "set" + "-r(?:-[1-9][0-9]*)?)$")   # Vorgaenger-Kennung + Nummer


def ist_alte_set_zeile(value) -> bool:
    """True fuer eine fruehere Set-Kennung aus der Zeit vor dem Ticket-Weg
    (alle drei frueheren Formen), False sonst — auch fuer `set-?` und Tickets."""
    return isinstance(value, str) and _ALTE_SET_ZEILE.fullmatch(value) is not None


def _ist_set_id(value) -> bool:
    """Gueltige Kennung auf der Eingabe-Seite: `ticket-<nr>` (W-ABBAU-11: die
    Set-Kennungen sind aus dem Code; `ticket-<nr>` bleibt die einzige Kennung).
    Zeilen der Akten mit einer frueheren Set-Kennung pruefen die Zeilen-Befehle
    ueber `ist_alte_set_zeile` und bleiben damit lesbar."""
    return ist_ticket_kennung(value)

# Geloest-Marker (W4-Rest): der Loesungs-Status eines Fehlerbilds lebt je Katalog-
# Buchstabe als sichtbare Blockquote-Zeile im Katalog-Abschnitt — NICHT als sechste
# Tabellenspalte (SPALTEN=5 bleibt; Weiche 2 macht "geloest" an der Ursache fest,
# nicht an der Einzelzeile). Notation:
#   > **Gelöst A** — 2026-08-28 · `datei:zeile` · <ein Satz, warum belegt behoben>
# Beleg = Fundstelle ODER Commit-Hash.
# Optionaler Loesungs-Zeitpunkt `@JJJJMMTTThhmmssZ` (UTC, sekundengenau, Format wie der Zeitteil der
# Einzeldatei-Namen) hinter dem Datum: `> **Gelöst A** — 2026-11-16 @20261116T120000Z · BELEG · Satz`.
# Alt-Marker tragen nur das Datum (Regel dafuer: `nach_loesung`).
GELOEST_MARKER = re.compile(
    r"^>\s*\*\*Gelöst ([A-Z])\*\*\s*—\s*(\d{4}-\d{2}-\d{2})(?:\s+@(\d{8}T\d{6}Z))?\s*·\s*(.+)$")
# Nur der Buchstabe — greift AUCH bei kaputtem Rest (fehlender Beleg/Satz), damit der
# Waisen- und der Mehrdeutig-Fall den Buchstaben auch dann kennen, wenn GELOEST_MARKER
# nicht voll matcht.
GELOEST_BILD = re.compile(r"^>\s*\*\*Gelöst ([A-Z])")
# Loses Kandidatenmuster: faengt AUCH einen von Hand angefangenen, aber unvollstaendigen
# Marker (`> **Gelöst A** — 2026-08-28` ohne `· Beleg`), den GELOEST_MARKER nicht matcht.
# Der Form-Melder braucht es, sonst rutschte ein belegloser Handeintrag als "Form ok" durch.
GELOEST_ANFANG = re.compile(r"^>\s*\*\*Gelöst\b")
# Nachbedingung `(?![0-9A-Za-z])`: der Hash darf NICHT von weiteren alphanumerischen
# Zeichen gefolgt sein. Ohne sie liesse `.search` einen beleg-unguelt. Marker wie
# `commit abc1234Z` ueber sein `abc1234`-Praefix durch — geloeste_bilder haette ihn als
# gueltig gewertet und archiviert (R4-1-Verletzung). Betrifft beide Leser (geloeste_bilder
# + pruefe_ausfaelle nutzen dieselbe Konstante), also Auswertung UND Form-Waechter dicht.
COMMIT = re.compile(r"\bcommit\s+`?[0-9a-f]{7,40}`?(?![0-9A-Za-z])")

SPALTEN = 5  # Datum | Set | Modell | Bild | Ausfallgrund/Beleg


class AktenFehler(Exception):
    """Werkzeug-/Aufruffehler; check trennt Inhaltsmaengel ueber AktenFormFehler."""


class AktenFormFehler(AktenFehler):
    """Bewiesener Strukturmangel: check Exit 2, andere Aufrufer unveraendert."""


def _eigenes_set():
    """`ticket-<nr>` der Skript-Sitzung (Ticket-Ordner unter dem Dach); unbekannter
    Ort wird niemals als eigenes Set gewertet und bleibt der Platzhalter."""
    wurzel = Path(__file__).resolve().parent.parent
    return ticket_kennung_aus_cwd(wurzel) or "set-?"


# --- Lesen ------------------------------------------------------------------


def lies(pfad: Path) -> list[str]:
    if not pfad.exists():
        raise AktenFormFehler("Akte nicht gefunden: %s" % pfad)
    return pfad.read_text(encoding="utf-8").split("\n")


# --- Ablage-Form: Hauptdatei + Einzeldateien (Ticket #2019) ---------------------
# Je Akten-Art: Name des Modul-Werts mit dem Hauptdatei-Pfad (zur Laufzeit gelesen, damit
# die Test-Umlenkung greift) und Ordner der Einzeldateien NEBEN der Hauptdatei.
EINZEL_ORDNER = {
    "ausfall": ("AUSFALL", "ausfaelle"),
    "fehlerbilder": ("FEHLERBILDER", "fehlerbilder"),
    "graph": ("GRAPH", "graph"),
    "ticketweg": ("TICKETWEG", "ticketweg"),
    "fremdrepo": ("FREMDREPO", "fremdrepo"),
}
# Namensregel (Plan 6.1): <teil>_<JJJJMMTT>T<hhmmss>Z_<6 hex>.md; Teil nur a-z 0-9 - _ .
# Das feste T/Z der Zeit ist gross (Windows-Namen ohne Gross-/Klein-Unterschied).
EINZEL_NAME = re.compile(r"^(?P<teil>[a-z0-9._-]+)_(?P<zeit>\d{8}T\d{6}Z)_(?P<zufall>[0-9a-f]{6})\.md$")
# Fehlerbilder-Einzeldatei: erste Zeile nennt die Bauart, zu der der Belegfall gehoert.
BAUART_ZEILE = re.compile(r"^\*\*Bauart:\*\*\s*(\d+[a-z]?)\s*$")
EINZEL_ORDNER_HINWEIS = (
    "Neue Eintraege liegen als Einzeldateien im Ordner `%s/` neben der Hauptdatei "
    "(`python scripts/befunde.py zeigen --akte %s` liest beides)."
)


def haupt_pfad(art: str) -> Path:
    return globals()[EINZEL_ORDNER[art][0]]


def einzel_ordner(art: str, haupt: Path | None = None) -> Path:
    return (haupt if haupt is not None else haupt_pfad(art)).parent / EINZEL_ORDNER[art][1]


def einzel_dateien(art: str, haupt: Path | None = None) -> list[Path]:
    """Alle Einzeldateien der Akte in zeitlicher Reihenfolge (Zeit aus dem Namen, dann Name).

    Fehlt der Ordner, gibt es (noch) keine Einzeldatei — das ist der Zustand vor dem ersten
    neuen Eintrag, kein Fehler. Dateien mit falschem Namen werden mitgelesen (nichts geht
    verloren) und von `check` als Formfehler gemeldet."""
    ordner = einzel_ordner(art, haupt)
    if not ordner.is_dir():
        return []

    def schluessel(p: Path) -> tuple[str, str]:
        m = EINZEL_NAME.match(p.name)
        return (m.group("zeit") if m else "", p.name)

    return sorted((p for p in ordner.iterdir() if p.is_file()), key=schluessel)


def _teil_bereinigen(wert: str) -> str:
    """Namensteil nur aus erlaubten Zeichen: Grossbuchstaben klein, alles andere -> `-`."""
    teil = re.sub(r"[^a-z0-9._-]", "-", wert.strip().lower())
    if not teil.strip("-._"):
        raise AktenFehler("Namensteil %r ergibt keinen gueltigen Dateinamen" % wert)
    return teil


def schreibe_einzel(art: str, teil: str, zeilen: list[str]) -> Path:
    """Legt EINE neue Einzeldatei an (nie eine vorhandene aendern); gibt ihren Pfad zurueck.

    Name: `<teil>_<UTC-Zeit>_<6 hex>.md`. Zufallsteil 6 Zeichen aus `secrets.token_hex(3)`
    (Plan 6.1: Kollision bei gleicher Sekunde und gleichem Teil 1 zu 16,7 Mio.; Wert eigene
    Wahl, nicht gemessen). Eine Kollision ist laut: Anlegen mit `x` scheitert, es wird
    nichts ueberschrieben."""
    ordner = einzel_ordner(art)
    ordner.mkdir(parents=True, exist_ok=True)
    zeit = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    pfad = ordner / ("%s_%s_%s.md" % (_teil_bereinigen(teil), zeit, secrets.token_hex(3)))
    try:
        with open(pfad, "x", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(zeilen).rstrip("\n") + "\n")
    except FileExistsError:
        raise AktenFehler("Einzeldatei %s gibt es schon (Namens-Kollision) — nichts geschrieben, "
                          "Befehl noch einmal ausfuehren." % pfad.name)
    return pfad


def pruefe_einzel_namen(art: str, fehler: list[str]) -> None:
    for p in einzel_dateien(art):
        if not EINZEL_NAME.match(p.name):
            fehler.append("%s  Einzeldatei passt nicht zur Namensregel "
                          "'<teil>_<JJJJMMTT>T<hhmmss>Z_<6 hex>.md' (Teil nur a-z 0-9 - _ .)"
                          % _relativ(p))


def abschnitt(zeilen: list[str], ueberschrift: str) -> tuple[int, int]:
    """Zeilenbereich [start, ende) eines H2-Abschnitts, 0-basiert."""
    start = None
    for i, z in enumerate(zeilen):
        if z.strip() == ueberschrift:
            start = i + 1
            break
    if start is None:
        raise AktenFormFehler("Abschnitt nicht gefunden: %r" % ueberschrift)
    for j in range(start, len(zeilen)):
        if zeilen[j].startswith("## "):
            return start, j
    return start, len(zeilen)


def ist_datum(wert: str) -> bool:
    """Echtes Kalenderdatum, nicht nur die Ziffernform.

    Die reine Musterpruefung liess '2026-08-99' durch — gefunden vom eigenen
    Test (Fall 5), bevor das Werkzeug in Betrieb ging.
    """
    if not DATUM.match(wert.strip()):
        return False
    try:
        datetime.date.fromisoformat(wert.strip())
    except ValueError:
        return False
    return True


def spaltenzahl(zeile: str) -> int:
    """Pipes OHNE maskierte zaehlen — \\| gehoert zum Text, nicht zur Tabelle."""
    return zeile.replace(r"\|", "").count("|")


def katalog_bilder(zeilen: list[str]) -> list[str]:
    start, ende = abschnitt(zeilen, KATALOG_UEBERSCHRIFT)
    werte = [m.group(1) for z in zeilen[start:ende] if (m := BILD_DEF.match(z))]
    if not werte:
        raise AktenFormFehler(
            "Katalog-Abschnitt %r enthaelt keine Bild-Definition im Muster "
            "'**X · Titel**' — ohne Wertemenge wird nicht geprueft." % KATALOG_UEBERSCHRIFT
        )
    return werte


def katalog_bauarten(zeilen: list[str]) -> list[str]:
    werte = [m.group(1) for z in zeilen if (m := BAUART_DEF.match(z))]
    if not werte:
        raise AktenFormFehler(
            "Keine Bauart-Ueberschrift im Muster '## <Nr> · Titel' gefunden — "
            "ohne Wertemenge wird nicht geprueft."
        )
    return werte


def reihe(zeilen: list[str]) -> tuple[int, int, list[tuple[int, str]]]:
    """(start, ende, [(zeilennummer_1basiert, zeile)]) der Datenzeilen."""
    start, ende = abschnitt(zeilen, REIHE_UEBERSCHRIFT)
    tabelle = [(i + 1, z) for i, z in enumerate(zeilen[start:ende], start=start) if z.startswith("|")]
    # Kopf- und Trennzeile muessen da sein; die Datenzeilen duerfen fehlen. Sind alle
    # Buchstaben belegt-geloest, raeumt `archiv --geloest` die Reihe leer — eine kopf-only-
    # Tabelle ist dann der korrekte Zustand, kein Fehler (E-leer Weg A). Frueher schlug
    # `< 3 Zeilen` an und haette den ganzen Zyklus "alles geloest" rot gestellt.
    if len(tabelle) < 2:
        raise AktenFormFehler("Abschnitt %r enthaelt keine Tabelle (Kopf/Trenner fehlt)." % REIHE_UEBERSCHRIFT)
    return start, ende, tabelle[2:]  # Kopf- und Trennzeile abschneiden


def tabellenkopf(zeilen: list[str]) -> list[str]:
    """Kopf- und Trennzeile der Reihen-Tabelle der Hauptdatei (Vorlage fuer Einzeldateien)."""
    start, ende = abschnitt(zeilen, REIHE_UEBERSCHRIFT)
    kopf = [z for z in zeilen[start:ende] if z.startswith("|")][:2]
    if len(kopf) < 2:
        raise AktenFormFehler("Abschnitt %r enthaelt keine Tabelle (Kopf/Trenner fehlt)." % REIHE_UEBERSCHRIFT)
    return kopf


def einzel_reihe(pfad: Path) -> list[tuple[int, str]]:
    """Datenzeilen einer Ausfall-Einzeldatei: (zeilennummer_1basiert, zeile) nach Kopf und Trenner."""
    tabelle = [(i + 1, z) for i, z in enumerate(lies(pfad)) if z.startswith("|")]
    return tabelle[2:]


def ausfall_reihe() -> list[tuple[Path, int, str]]:
    """ALLE Datenzeilen der Ausfall-Reihe: erst die Hauptdatei, dann die Einzeldateien in
    zeitlicher Reihenfolge — (datei, zeilennummer_1basiert, zeile)."""
    _, _, daten = reihe(lies(AUSFALL))
    alle = [(AUSFALL, nr, z) for nr, z in daten]
    for p in einzel_dateien("ausfall"):
        alle += [(p, nr, z) for nr, z in einzel_reihe(p)]
    return alle


def zellen(zeile: str) -> list[str]:
    roh = zeile.strip()
    if roh.startswith("|"):
        roh = roh[1:]
    if roh.endswith("|"):
        roh = roh[:-1]
    teile = re.split(r"(?<!\\)\|", roh)
    return [t.strip().replace(r"\|", "|") for t in teile]


def bild_kern(rohwert: str) -> str:
    """Fuehrendes Etikett aus einer Bild-Zelle holen — ohne zu raten.

    '**A**' -> 'A'   '**A - agy status=ERROR**' -> 'A'   'A/Stille' -> 'A'
    '**NEUES BILD - ...**' -> '' (kein Etikett; der Check meldet das)
    """
    wert = rohwert.strip().strip("*").strip()
    m = re.match(r"^([A-Z])\b", wert)
    return m.group(1) if m else ""


# --- Gelöst-Marker: EINE gemeinsame Gueltigkeitspruefung fuer alle drei Wege ------------
# Schreibweg (`loesen`), Auswertung (`geloeste_bilder`, R4-1) und Form-Waechter
# (`pruefe_ausfaelle`) nutzen identisch `_geloest_gueltig`. Ohne diese Bindung driftete
# der Auswertungs-/Waechter-Weg loser als der Schreibweg — genau die Bug-Klasse aus den
# drei Audit-Runden (Muell hinter der Fundstelle/dem Hash, Schein-Datum, fehlender Satz,
# Doppel-Marker).


def _beleg_gueltig(komponente: str) -> bool:
    """Ist die Beleg-Komponente ein gueltiger Beleg — end-begrenzt, kein Anhaengsel?

    Zwei erlaubte Formen, beide per `fullmatch` (kein Praefix-Treffer wie `x.py:1garbage`
    oder `commit abc1234Z`):
      Fundstelle  `datei:zeile`   (in Backticks oder blank)
      Commit      commit `<hash>` (7–40 Hex)
    Die globalen Konstanten FUNDSTELLE/COMMIT bleiben unberuehrt (sie tragen den
    Bestand von `add-belegfall` u.a.) — hier steht eine eigene, strenge Nur-Gelöst-Pruefung.
    """
    kern = komponente.strip().strip("`").strip()
    # `fullmatch` statt `search` = end-begrenzt (kein `x.py:1garbage`). Dieselben Konstanten
    # wie sonst; ihr Bestandsverhalten (add-belegfall nutzt FUNDSTELLE.search) bleibt unberuehrt.
    if FUNDSTELLE.fullmatch(kern):
        return True
    if COMMIT.fullmatch(komponente.strip()):
        return True
    return False


def _parse_geloest(zeile: str) -> tuple[str, str, str, str] | None:
    """(bild, datum, beleg, was) aus einer Gelöst-Markerzeile, oder None bei kaputter Struktur.

    Erwartetes Format (wie `loesen` es schreibt): `> **Gelöst X** — DATUM · BELEG · WAS`.
    Fehlt der Begruendungssatz (nur `… · BELEG`), gilt die Struktur als unvollstaendig.
    """
    m = GELOEST_MARKER.match(zeile)
    if not m:
        return None
    teile = [t.strip() for t in m.group(4).split(" · ")]
    if len(teile) < 2 or not teile[0] or not " · ".join(teile[1:]).strip():
        return None
    return m.group(1), m.group(2), teile[0], " · ".join(teile[1:]).strip()


def _geloest_gueltig(bild: str, datum: str, beleg: str, was: str, erlaubt: set[str]) -> bool:
    """Genau die Bedingungen, die auch `loesen` verlangt — die einzige Wahrheit."""
    return bild in erlaubt and ist_datum(datum) and bool(was.strip()) and _beleg_gueltig(beleg)


def _geloest_marker_zeilen(zeilen: list[str]) -> list[tuple[int, str, str | None, tuple | None]]:
    """Alle Gelöst-Zeilen im Katalog-Abschnitt: (index, zeile, buchstabe|None, parse|None)."""
    start, ende = abschnitt(zeilen, KATALOG_UEBERSCHRIFT)
    treffer = []
    for i in range(start, ende):
        z = zeilen[i]
        if not GELOEST_ANFANG.match(z):
            continue
        bm = GELOEST_BILD.match(z)
        treffer.append((i, z, bm.group(1) if bm else None, _parse_geloest(z)))
    return treffer


def geloeste_bilder(zeilen: list[str]) -> dict[str, tuple[str, str]]:
    """{Buchstabe: (datum, beleg-plus-satz)} der belegt-geloesten Fehlerbilder.

    Scannt NUR den Katalog-Abschnitt. Ein Buchstabe zaehlt NUR als geloest, wenn er
    GENAU EINEN Marker hat UND dieser die gemeinsame Pruefung `_geloest_gueltig` besteht
    (Bau-Vorgabe R4-1: `archiv --geloest` mutiert direkt, ohne `check` zu rufen — die
    Haertung muss hier sitzen). Mehr als ein Marker je Buchstabe = mehrdeutig = nicht
    geloest (der Waechter meldet ihn getrennt).
    """
    erlaubt = set(katalog_bilder(zeilen))
    per_bild: dict[str, list[tuple]] = {}
    for _, _, b, p in _geloest_marker_zeilen(zeilen):
        if b is not None:
            per_bild.setdefault(b, []).append(p)
    geloest: dict[str, tuple[str, str]] = {}
    for b, eintraege in per_bild.items():
        if len(eintraege) != 1 or eintraege[0] is None:
            continue
        bild, datum, beleg, was = eintraege[0]
        if _geloest_gueltig(bild, datum, beleg, was, erlaubt):
            geloest[bild] = (datum, "%s · %s" % (beleg, was))
    return geloest


def _loesung_stempel(zeilen: list[str]) -> dict[str, str]:
    """{Buchstabe: Loesungs-Zeitpunkt} der gueltigen Marker, die einen tragen (Alt-Marker fehlen hier)."""
    aus: dict[str, str] = {}
    for _, z, b, p in _geloest_marker_zeilen(zeilen):
        m = GELOEST_MARKER.match(z)
        if b is not None and p is not None and m and m.group(3):
            aus[b] = m.group(3)
    return aus


def nach_loesung(stempel: str | None, marker_datum: str, datei: Path | None, zeilen_datum: str) -> bool:
    """Gehoert diese Zeile ZEITLICH nach der Loesung (= die Ursache ist zurueck)?

    Regel (Plan 6, Audit R1): Traegt der Marker einen Zeitpunkt (`@JJJJMMTTThhmmssZ`) und steht die Zeile in einer
    Einzeldatei, entscheidet allein der Zeitteil im Dateinamen: strikt NACH dem Zeitpunkt. Eine Zeile vor dem
    `loesen` (auch am selben Tag) bleibt gelöst. `datei=None` ist eine Zeile, die JETZT geschrieben wird
    (immer nach dem Zeitpunkt). Ohne Zeitpunkt (Alt-Marker, nur Datum) und fuer Zeilen der Hauptdatei gilt
    die Datumsregel: Zeilendatum >= Marker-Datum."""
    if stempel and datei is None:
        return True
    if stempel and datei is not None and datei != AUSFALL:
        m = EINZEL_NAME.match(datei.name)
        return bool(m) and m.group("zeit") > stempel
    return ist_datum(zeilen_datum) and zeilen_datum >= marker_datum


def geloest_aktuell(zeilen: list[str]) -> tuple[dict[str, tuple[str, str]], set[str]]:
    """({Buchstabe: (datum, beleg-plus-satz)} der AKTUELL geloesten Bilder, {wieder geoeffnete}).

    Wie `geloeste_bilder`, aber ohne die Bilder, zu denen eine EINZELDATEI-Zeile NACH der Loesung
    existiert (`nach_loesung`): Eine neue Zeile nach der Loesung BEWEIST, dass die Ursache zurueck
    ist (Weiche 2). Frueher entfernte `add-ausfall` dafuer den Marker aus der Hauptdatei; das
    aendert eine vorhandene Datei und kollidiert bei zwei Zweigen. Jetzt ergibt sich der
    Zustand aus den Daten — die Hauptdatei bleibt unberuehrt. Der Marker bleibt bis zum
    naechsten `loesen` stehen (das ihn dann ersetzt)."""
    geloest = geloeste_bilder(zeilen)
    stempel = _loesung_stempel(zeilen)
    wieder: set[str] = set()
    for p in einzel_dateien("ausfall"):
        for _, z in einzel_reihe(p):
            if spaltenzahl(z) != SPALTEN + 1:
                continue
            c = zellen(z)
            kern = bild_kern(c[3])
            if kern in geloest and nach_loesung(stempel.get(kern), geloest[kern][0], p, c[0]):
                wieder.add(kern)
    return {b: v for b, v in geloest.items() if b not in wieder}, wieder


def _hat_geloest_marker(zeilen: list[str], bild: str) -> bool:
    """Steht im Katalog-Abschnitt schon irgendeine Gelöst-Zeile fuer X (auch kaputt)?"""
    return any(b == bild for _, _, b, _ in _geloest_marker_zeilen(zeilen))


def _entferne_geloest_marker(zeilen: list[str], bild: str) -> bool:
    """Streicht ALLE Gelöst-Zeilen fuer X aus dem Katalog (Definition bleibt).

    Alle, nicht nur die erste — sonst bliebe bei einem Doppel-Marker per Hand nach dem
    Reopen ein zweiter stehen (Audit-Fund 1).
    """
    entfernt = False
    for i, _, b, _ in reversed(_geloest_marker_zeilen(zeilen)):
        if b == bild:
            del zeilen[i]
            entfernt = True
    return entfernt


# --- check ------------------------------------------------------------------


def _akten_schritt(pfad: Path, pruefen, ausfaelle: list[str] | None,
                   fehler: list[str] | None = None):
    """check sammelt je Schritt: Form-/UTF-8-Maengel vor System-Leseausfaellen.
    Ohne Sammelauftrag werfen alle anderen Aufrufer unveraendert."""
    try:
        return pruefen()
    except Exception as exc:  # Akten-/Dateigrenze, unabhaengige Funde weiter sammeln
        if ausfaelle is None:
            raise
        if isinstance(exc, UnicodeDecodeError) and fehler is not None:
            fehler.append("%s nicht UTF-8: als UTF-8 speichern" % sicherer_text(pfad))
        elif isinstance(exc, AktenFormFehler) and fehler is not None:
            fehler.append("%s: %s" % (sicherer_text(pfad), sicherer_text(exc)))
        else:
            traceback_bei_unerwartetem(exc)
            ausfaelle.append("[befunde] ABBRUCH: %s: %s: %s" %
                            (sicherer_text(pfad), type(exc).__name__, sicherer_text(exc)))
        return None


def pruefe_ausfaelle(fehler: list[str], hinweise: list[str], *,
                     ausfaelle: list[str] | None = None) -> None:
    zeilen = _akten_schritt(AUSFALL, lambda: lies(AUSFALL), ausfaelle, fehler)
    katalog = (_akten_schritt(AUSFALL, lambda: katalog_bilder(zeilen), ausfaelle, fehler)
               if zeilen is not None else None)
    erlaubt = set(katalog) if katalog is not None else None
    _akten_schritt(AUSFALL, lambda: pruefe_einzel_namen("ausfall", fehler), ausfaelle, fehler)
    daten = []
    if zeilen is not None:
        reihen_daten = _akten_schritt(AUSFALL, lambda: reihe(zeilen), ausfaelle, fehler)
        if reihen_daten is not None:
            daten.extend((AUSFALL, nr, z) for nr, z in reihen_daten[2])
    einzel = _akten_schritt(AUSFALL, lambda: einzel_dateien("ausfall"), ausfaelle, fehler)
    for p in einzel if einzel is not None else ():
        ez = _akten_schritt(p, lambda: lies(p), ausfaelle, fehler)
        if ez is None:
            continue
        tabelle = [(i + 1, z) for i, z in enumerate(ez) if z.startswith("|")]
        if len(tabelle) < 2 or spaltenzahl(tabelle[0][1]) != SPALTEN + 1 or not re.fullmatch(r"\|[\s:|-]+\|", tabelle[1][1]):
            fehler.append("%s  Einzeldatei traegt keinen Tabellenkopf mit Trennzeile (Spalten: %d)"
                          % (_relativ(p), SPALTEN))
        daten.extend((p, nr, z) for nr, z in tabelle[2:])
    for datei, nr, z in daten:
        ort = "%s:%d" % (_relativ(datei), nr)
        n = spaltenzahl(z)
        if n != SPALTEN + 1:
            (fehler if _ab_stichtag(z) else hinweise).append(
                "%s  %d Spalten statt %d — unmaskiertes '|' im Freitext?" % (ort, n - 1, SPALTEN)
            )
            continue
        c = zellen(z)
        if not ist_datum(c[0]):
            (fehler if _ab_stichtag(z) else hinweise).append(
                "%s  Datum %r ist kein gueltiges Kalenderdatum (JJJJ-MM-TT)" % (ort, c[0])
            )
        # Zeilen-Inhalt: die eigene Kennung (`ticket-<nr>`) und die frueheren
        # Set-Kennungen aus der Akten-Zeit bleiben Daten und werden genannt, nicht
        # geraten (#1322); erfundene Kennungen fallen weiter auf (W-ABBAU-11,
        # `ist_alte_set_zeile` trifft `set-?` bewusst nicht).
        set_zelle = c[1].strip("*` ")
        if not (ist_ticket_kennung(set_zelle) or ist_alte_set_zeile(set_zelle)):
            hinweise.append("%s  Set %r passt nicht auf das Set-Muster" % (ort, c[1]))
        kern = bild_kern(c[3])
        if c[3].strip() in ("?", "—"):
            hinweise.append("%s  Bild offen ('%s') — Einordnung fehlt noch" % (ort, c[3].strip()))
        elif erlaubt is not None and (not kern or kern not in erlaubt):
            (fehler if _ab_stichtag(z) else hinweise).append(
                "%s  Bild %r steht nicht im Katalog (erlaubt: %s, oder '?')"
                % (ort, c[3][:60], ", ".join(sorted(erlaubt)))
            )
        if not c[4].strip():
            (fehler if _ab_stichtag(z) else hinweise).append("%s  Ausfallgrund leer" % ort)

    # --- Geloest-Marker: Waise/Formfehler (Exit 2) · Widerspruch (Hinweis) ---
    if erlaubt is None:
        return  # Katalog-/Marker-Urteile brauchen den lesbaren Katalog.
    marker = _geloest_marker_zeilen(zeilen)
    rel = _relativ(AUSFALL)
    # Ein lesbarer Katalog beweist auch einen verwaisten Marker (Formfehler).
    for _, _, b, _ in marker:
        if b is not None and b not in erlaubt:
            def verwaist():
                raise AktenFormFehler(
                    "Gelöst-Marker fuer Fehlerbild %r, das der Katalog nicht (mehr) kennt — "
                    "verwaister Marker." % b
                )
            _akten_schritt(AUSFALL, verwaist, ausfaelle, fehler)
    # (Formfehler, Exit 2) Jede Gelöst-Zeile muss die GEMEINSAME Pruefung bestehen — genau
    # das, was `loesen` verlangt: Katalog-Buchstabe · echtes Datum · gueltiger, end-begrenzter
    # Beleg (datei:zeile|commit) · Begruendungssatz. Das lose GELOEST_ANFANG faengt auch
    # halb-getippte Handeintraege, die GELOEST_MARKER gar nicht erst matcht.
    for i, _, b, p in marker:
        if b is not None and b not in erlaubt:
            continue  # Schon als verwaister Marker gemeldet.
        if p is None or not _geloest_gueltig(*p, erlaubt):
            fehler.append(
                "%s:%d  Gelöst-Marker ungueltig — erwartet '> **Gelöst X** — DATUM · BELEG · Satz' "
                "mit Katalog-Buchstabe, echtem Datum, gueltigem Beleg (datei:zeile oder commit `<hash>`) "
                "und Begruendungssatz; 'befunde.py loesen' setzt ihn korrekt." % (rel, i + 1)
            )
    # (Mehrdeutig, Exit 2) Mehr als ein Marker je Buchstabe — nie still einen nehmen.
    proz: collections.Counter[str] = collections.Counter(b for _, _, b, _ in marker if b is not None)
    for b, n in sorted(proz.items()):
        if n > 1:
            fehler.append(
                "%s  Fehlerbild %s hat %d Gelöst-Marker — mehrdeutig, hoechstens einer ist erlaubt." % (rel, b, n)
            )
    # (Widerspruch, Hinweis) Ein geloester Buchstabe traegt eine Reihen-Zeile mit Datum
    # >= Marker-Datum — Hans' Fall "das Problem existiert noch". Gemeldet, nicht blockiert.
    # Eine NEUE Einzeldatei-Zeile ab Marker-Datum ist der vorgesehene Weg, die Ursache wieder
    # zu oeffnen (`geloest_aktuell`); sie wird einmal je Bild als Hinweis genannt.
    geloest = geloeste_bilder(zeilen)
    wieder = {}
    stempel = _loesung_stempel(zeilen)
    for datei, nr, z in daten:
        if spaltenzahl(z) != SPALTEN + 1:
            continue
        c = zellen(z)
        kern = bild_kern(c[3])
        if kern in geloest and nach_loesung(stempel.get(kern), geloest[kern][0], datei, c[0]):
            ort = "%s:%d" % (_relativ(datei), nr)
            if datei == AUSFALL:
                hinweise.append(
                    "%s  Fehlerbild %s ist als geloest markiert (%s), aber diese Zeile datiert %s "
                    "— existiert das Problem noch?" % (ort, kern, geloest[kern][0], c[0])
                )
            else:
                wieder.setdefault(kern, ort)
    for kern, ort in sorted(wieder.items()):
        hinweise.append(
            "%s  Fehlerbild %s: Gelöst-Marker (%s) gilt nicht mehr — diese neue Zeile datiert danach, "
            "das Problem ist wieder offen; der Marker bleibt bis zum naechsten 'loesen' stehen."
            % (ort, kern, geloest[kern][0])
        )


def _ab_stichtag(zeile: str) -> bool:
    """Faellt diese Zeile unter den harten Teil des Checks?

    Fail-closed: laesst sich KEIN gueltiges Datum lesen, gilt die Zeile als neu
    und wird hart geprueft. Sonst waere '2026-8-18' ein Freifahrtschein — wer das
    Datum verstuemmelt, umginge den Check (Audit-Tor Runde 2). Alle 298
    Bestandszeilen tragen ein sauberes Datum, der Bestand wird davon nicht rot.
    """
    m = re.match(r"\|\s*([^|]{0,20}?)\s*\|", zeile)
    wert = (m.group(1) if m else "").strip()
    if not ist_datum(wert):
        # Ein unlesbares Datum ist IMMER hart. Ein Textvergleich haette '0000-00-00'
        # oder eine leere Zelle als Altbestand durchgelassen (Audit-Tor Runde 3).
        # Der einzige Bestandsfall einer Datums-Spanne ist in W1 bereinigt worden.
        return True
    return wert > STICHTAG


def pruefe_fehlerbilder(fehler: list[str], hinweise: list[str], *,
                       ausfaelle: list[str] | None = None) -> None:
    zeilen = _akten_schritt(FEHLERBILDER, lambda: lies(FEHLERBILDER), ausfaelle, fehler)
    katalog = (_akten_schritt(FEHLERBILDER, lambda: katalog_bauarten(zeilen), ausfaelle, fehler)
               if zeilen is not None else None)
    bauarten = katalog if katalog is not None else []

    doppelt = [w for w, n in collections.Counter(bauarten).items() if n > 1]
    if doppelt:
        fehler.append("Bauart-Nummer doppelt vergeben: %s" % ", ".join(sorted(doppelt)))

    def sortierschluessel(w: str) -> tuple[int, str]:
        m = re.match(r"^(\d+)([a-z]?)$", w)
        return (int(m.group(1)), m.group(2)) if m else (10**6, w)

    if bauarten != sorted(bauarten, key=sortierschluessel):
        hinweise.append(
            "Bauart-Abschnitte stehen nicht in Nummern-Reihenfolge (IST: %s) — Putz-Schritt P5"
            % ", ".join(bauarten)
        )

    if zeilen is not None:
        _akten_schritt(FEHLERBILDER,
                       lambda: _pruefe_belegfaelle(zeilen, _relativ(FEHLERBILDER), fehler, hinweise),
                       ausfaelle, fehler)

    _akten_schritt(FEHLERBILDER, lambda: pruefe_einzel_namen("fehlerbilder", fehler), ausfaelle, fehler)
    dateien = _akten_schritt(FEHLERBILDER, lambda: einzel_dateien("fehlerbilder"), ausfaelle, fehler)
    for p in dateien if dateien is not None else []:
        ez = _akten_schritt(p, lambda: lies(p), ausfaelle, fehler)
        if ez is None:
            continue
        rel = _relativ(p)
        nr = next((BAUART_ZEILE.match(z).group(1) for z in ez if BAUART_ZEILE.match(z)), None)
        if nr is None:
            fehler.append("%s  Einzeldatei nennt keine Bauart ('**Bauart:** <Nr>' fehlt)" % rel)
        elif katalog is not None and nr not in bauarten:
            fehler.append("%s  Bauart %s steht nicht im Katalog der Hauptdatei" % (rel, nr))
        if not any(BELEGFALL.match(z) for z in ez):
            fehler.append("%s  Einzeldatei enthaelt keinen Belegfall ('**Belegfall …')" % rel)
        _akten_schritt(p, lambda: _pruefe_belegfaelle(ez, rel, fehler, hinweise), ausfaelle, fehler)


def _pruefe_belegfaelle(zeilen: list[str], rel: str, fehler: list[str], hinweise: list[str]) -> None:
    """Jeder Belegfall braucht eine ausdrueckliche Antwort auf die Frage WO (Hauptdatei und Einzeldatei)."""
    for i, z in enumerate(zeilen, start=1):
        if not BELEGFALL.match(z):
            continue
        ende = i
        while ende < len(zeilen) and not BELEGFALL_ENDE.match(zeilen[ende]):
            ende += 1
        block = "\n".join(zeilen[i - 1 : ende])
        # Drei gleichwertige, ausdrueckliche Antworten (Audit-Tor R2, 2026-08-17):
        # (a) ein 'datei:zeile'-Zeiger irgendwo im Block — die alte, weiter gueltige Form;
        # (b) 'nicht mehr ermittelbar' — der Stand ist weg;
        # (c) eine '**Fundstelle:**'-Zeile, die eine Datei in Backticks nennt. Sie deckt
        #     den Fall ab, in dem die Stelle ueber ihren WORTLAUT verankert ist — genau
        #     das verlangt Bauart 7 dieser Akte fuer alles, was sich verschiebt. Ein
        #     nachgetragener Zeilen-Zeiger waere dort der Fehler, nicht die Loesung.
        # Schweigen bleibt in allen drei Faellen unzulaessig.
        if (FUNDSTELLE.search(block)
                or "nicht mehr ermittelbar" in block
                or FUNDSTELLE_SATZ.search(block)):
            continue
        # Datum im Belegfall-Kopf entscheidet ueber hart oder Bestandshinweis.
        # Ohne diese Weiche blieb ein NEUER Belegfall ohne Fundstelle gruen, obwohl
        # 'add-belegfall' ihn abweist — Handeintrag umging die Regel (Audit-Tor R2).
        # Nur ein datiert-neuer Belegfall wird hart geprueft. Ohne Datum laesst sich
        # NICHT zeigen, dass er neu ist — dann bleibt es ein Bestandshinweis, sonst
        # waere der ganze Altbestand (viele Belegfaelle ohne Datum) rot.
        m = re.search(r"(\d{4}-\d{2}-\d{2})", z)
        neu = bool(m) and m.group(1) > STICHTAG
        (fehler if neu else hinweise).append(
            "%s:%d  Belegfall ohne 'datei:zeile'%s"
            % (rel, i, " — Pflichtfeld fehlt" if neu else " — Bestandsluecke (Putz-Schritt P5a)")
        )


def marker_fehler(basis: Path, *, ausfaelle: list[str] | None = None,
                  melde_fund=None, fehler: list[str] | None = None) -> list[str]:
    """Fundstellen `datei:zeile` aller Marker-Zeilen (`<!-- befunde:xyz -->` am Zeilenanfang) in `*.md` unter `basis`.

    Nur ganze Zeilen treffen; Erwaehnungen im Fliesstext, in Code-Spannen oder eingerueckt nicht.
    Ohne `ausfaelle` steigen Lesefehler wie bisher auf; check sammelt sie je Datei.
    """
    basis = Path(basis)
    treffer: list[str] = []
    for datei in sorted(basis.rglob("*.md")):
        zeilen = _akten_schritt(
            datei, lambda: datei.read_text(encoding="utf-8").splitlines(), ausfaelle, fehler)
        if zeilen is None:
            continue
        for nr, zeile in enumerate(zeilen, 1):
            if MARKER_ZEILE.match(zeile):
                fund = "%s:%d" % (datei.as_posix(), nr)
                if melde_fund is not None:
                    melde_fund(fund)
                treffer.append(fund)
    return treffer


def cmd_check(args: argparse.Namespace) -> int:
    """Die aeussere Sammlung behaelt Funde auch bei Diagnose-/Ausgabe-Absturz."""
    sammlung = PruefSammlung()
    try:
        _cmd_check(args, sammlung)
    except Exception as exc:
        ausfall = sammlung.ausfall("befunde check/Ausgabe", exc)
        sammlung.notzeilen([ausfall], fehler=True)
        sammlung.notzeilen(["[befunde] FORMFEHLER: " + f for f in sammlung.funde])
    return sammlung.code()


def _cmd_check(args, sammlung):
    fehler = sammlung.funde
    hinweise: list[str] = []
    ausfaelle = sammlung.ausfaelle
    schritte = (
        ("Ausfaelle", pruefe_ausfaelle, (fehler, hinweise)),
        ("Fehlerbilder", pruefe_fehlerbilder, (fehler, hinweise)),
        ("Graph", pruefe_graph, (fehler, hinweise)),
        ("Ticketweg", pruefe_graph, (fehler, hinweise, TICKETWEG_AKTE)),
        ("Fremdrepo", pruefe_graph, (fehler, hinweise, FREMDREPO_AKTE)),
    )
    for name, pruefer, argumente in schritte:
        try:
            pruefer(*argumente, ausfaelle=ausfaelle)
        except AktenFormFehler as exc:
            fehler.append("%s: %s" % (name, exc))
        except Exception as exc:  # Schrittgrenze: vorhandene Funde gewinnen
            sammlung.ausfall(name, exc)
    def marker_melden(fund):
        zeile = "%s  Marker-Zeile `<!-- befunde:... -->` (Zaehlblock-Rueckfall, Zeile entfernen)" % fund
        if zeile not in fehler:
            fehler.append(zeile)

    try:
        for fund in marker_fehler(MARKER_BASIS, ausfaelle=ausfaelle,
                                 melde_fund=marker_melden, fehler=fehler):
            marker_melden(fund)
    except Exception as exc:  # Marker-Suche unabhaengig von Aktenpruefungen
        sammlung.ausfall("[befunde] ABBRUCH: Marker-Suche in " + sicherer_text(MARKER_BASIS), exc)
    for ausfall in ausfaelle:
        print(ausfall, file=sys.stderr)

    if hinweise:
        print("[befunde] %d Bestandshinweis(e) — zaehlen NICHT als Fehler (Stichtag %s):" % (len(hinweise), STICHTAG))
        for h in hinweise[: args.max_hinweise]:
            print("   · " + h)
        if len(hinweise) > args.max_hinweise:
            print("   … und %d weitere (--max-hinweise erhoehen, um alle zu sehen)" % (len(hinweise) - args.max_hinweise))
    if fehler:
        print("[befunde] %d FORMFEHLER ab Stichtag %s:" % (len(fehler), STICHTAG))
        for f in fehler:
            print("   ! " + f)
    elif not ausfaelle:
        print("[befunde] Form ok — keine Verletzung ab Stichtag %s." % STICHTAG)


# --- Graph-Akte (W-AKTEN-GRAPH-FORM) ------------------------------------------
# Abschnitts-Akte: jeder Befund ist ein `## <Kennung> · Titel`-Abschnitt. Kennung
# `<Nr>-<Kuerzel>` (z. B. 48-r8), damit zwei Zweige nie dieselbe Nummer vergeben und
# die Eintraege einzeln bleiben (seit #2304 ohne `merge=union`, ein Konflikt ist sichtbar). Befunde 1..BESTANDSGRENZE sind Altbestand:
# nur lose geprueft, ihr Text bleibt wie er ist.

BESTANDSGRENZE = 47
GRAPH_UEBERSCHRIFT = re.compile(r"^## (\d+)(?:-([a-z0-9]+))? · ")
GRAPH_REGISTER_KOPF = "## Die Betriebs-Befund-Typen"
GRAPH_TYP_DEF = re.compile(r"^\*\*([A-Z]) · ")
GRAPH_TYP_ZEILE = re.compile(r"^\*\*Typ:\*\*\s*([A-Z])\b")
GRAPH_TYP_KOPF = re.compile(r"\*\*Typ:\*\*\s*([A-Z])\b")
GRAPH_FELDER = {
    "Technik": re.compile(r"^\*\*Befund \(Technik\):\*\*"),
    "Laie": re.compile(r"^\*\*Befund \(Laie\):\*\*"),
    "Reibung": re.compile(r"^\*\*Reibung:\*\*"),
}
GRAPH_BEKANNTE_KOEPFE = (
    "## Wie eintragen", GRAPH_REGISTER_KOPF,
    "## Betriebsbefund Claim-/Transport-Mechanik (2026-09-17, set-r-9)",
)
# Optionaler Zusatz `Teil <n>`: Teil-Vermerk eines mehrteiligen Befunds (#1207). Ein Teil-Vermerk ist
# ein Zusatz und macht den Befund NICHT zu "gelöst"; nur die Gelöst-Zeile ohne Teil gilt als Gesamt-Lösung.
GRAPH_GELOEST = re.compile(
    r"^>\s*\*\*Gelöst (\d+(?:-[a-z0-9]+)?)(?: Teil (\d+))?\*\*\s*—\s*(\d{4}-\d{2}-\d{2})\s*·\s*(.+)$")

# Ticket-Weg-Akte (SYS-LANDEAKTE-01 E2): gleiche Abschnitts-Form wie die Graph-Akte.
# BESTANDSGRENZE 0 — Quelle: neue Akte ohne Altbestand; Folge: jeder Eintrag voll geprueft.
TICKETWEG_BESTANDSGRENZE = 0
TICKETWEG_REGISTER_KOPF = "## Die Ticketweg-Befund-Typen"
TICKETWEG_BEKANNTE_KOEPFE = ("## Wie eintragen", TICKETWEG_REGISTER_KOPF)

# Fremdrepo-Akte (SYS-FREMD-REPARATUR-01 W2): gleiche Abschnitts-Form. BESTANDSGRENZE 0 —
# Quelle: neue Akte ohne Altbestand (die sechs frueheren Fremd-Funde bleiben in Graph- und
# Ticket-Weg-Akte, Querverweis im Kopf); Folge: jeder Eintrag voll geprueft.
FREMDREPO_BESTANDSGRENZE = 0
FREMDREPO_REGISTER_KOPF = "## Die Fremdrepo-Befund-Typen"
FREMDREPO_BEKANNTE_KOEPFE = ("## Wie eintragen", FREMDREPO_REGISTER_KOPF)


class AbschnittsAkte:
    """Was eine Abschnitts-Akte von der Graph-Akte unterscheidet.

    Traegt nur NAMEN der Modul-Werte und liest sie beim Aufruf — sonst griffe die
    Test-Umlenkung `befunde.GRAPH = …` / `befunde.TICKETWEG = …` nicht mehr.
    `art` ist der Schluessel in `EINZEL_ORDNER` (Ordner der Einzeldateien).
    """

    def __init__(self, name, art, pfad, register_kopf, bestandsgrenze, bekannte_koepfe):
        self.name = name
        self.art = art
        self._werte = {"pfad": pfad, "register_kopf": register_kopf,
                       "bestandsgrenze": bestandsgrenze, "bekannte_koepfe": bekannte_koepfe}

    def __getattr__(self, feld):
        werte = self.__dict__.get("_werte", {})
        if feld not in werte:
            raise AttributeError(feld)
        return globals()[werte[feld]]


GRAPH_AKTE = AbschnittsAkte("Graph-Akte", "graph", "GRAPH", "GRAPH_REGISTER_KOPF",
                            "BESTANDSGRENZE", "GRAPH_BEKANNTE_KOEPFE")
TICKETWEG_AKTE = AbschnittsAkte("Ticket-Weg-Akte", "ticketweg", "TICKETWEG", "TICKETWEG_REGISTER_KOPF",
                                "TICKETWEG_BESTANDSGRENZE", "TICKETWEG_BEKANNTE_KOEPFE")
FREMDREPO_AKTE = AbschnittsAkte("Fremdrepo-Akte", "fremdrepo", "FREMDREPO", "FREMDREPO_REGISTER_KOPF",
                                "FREMDREPO_BESTANDSGRENZE", "FREMDREPO_BEKANNTE_KOEPFE")
ABSCHNITTS_AKTEN = {"graph": GRAPH_AKTE, "ticketweg": TICKETWEG_AKTE, "fremdrepo": FREMDREPO_AKTE}


def graph_register(zeilen: list[str], akte: AbschnittsAkte = GRAPH_AKTE) -> list[str]:
    """Typ-Buchstaben des Registers in Dateireihenfolge (Doppelte bleiben sichtbar)."""
    start, ende = abschnitt(zeilen, akte.register_kopf)
    typen = [m.group(1) for z in zeilen[start:ende] if (m := GRAPH_TYP_DEF.match(z))]
    if not typen:
        raise AktenFormFehler("Typ-Register der %s ist leer (Zeilen '**X · …' unter '%s')"
                          % (akte.name, akte.register_kopf))
    return typen


GRAPH_TEIL_LOSE = re.compile(r"^>\s*\*\*Gelöst\s+\S+\s+Teil\b")


def _ist_teil_zeile(zeile: str) -> bool:
    """Lose Erkennung: jede Gelöst-Zeile mit `Teil` nach der Kennung ist ein Teil-Vermerk und nie
    Gesamt-Lösung; ihre Form (Nummer, Datum, Beleg) prüft `_graph_geloest_fehler` (Formfehler, nicht still)."""
    return bool(GRAPH_TEIL_LOSE.match(zeile))


def _teil_nummer(zeile: str) -> int | None:
    m = GRAPH_GELOEST.match(zeile)
    return int(m.group(2)) if m and m.group(2) else None


def graph_bloecke(zeilen: list[str]) -> list[dict]:
    """Alle nummerierten Befund-Abschnitte; jeder reicht bis zur naechsten `## `-Ueberschrift."""
    ueberschriften = [i for i, z in enumerate(zeilen) if z.startswith("## ")]
    bloecke = []
    for n, i in enumerate(ueberschriften):
        m = GRAPH_UEBERSCHRIFT.match(zeilen[i])
        if not m:
            continue
        ende = ueberschriften[n + 1] if n + 1 < len(ueberschriften) else len(zeilen)
        inhalt = zeilen[i:ende]
        kopf = [j for j, z in enumerate(inhalt) if z.startswith("**Datum")]
        typen = []
        for z in inhalt:
            t = GRAPH_TYP_ZEILE.match(z)
            if t is None and z.startswith("**Datum"):
                t = GRAPH_TYP_KOPF.search(z)
            if t:
                typen.append(t.group(1))
        bloecke.append({
            "start": i, "ende": ende, "nummer": int(m.group(1)), "kuerzel": m.group(2),
            "kennung": m.group(1) + ("-" + m.group(2) if m.group(2) else ""),
            "zeilen": inhalt, "kopf": kopf, "typen": typen,
            "felder": {k: sum(1 for z in inhalt if r.match(z)) for k, r in GRAPH_FELDER.items()},
            "geloest": [z for z in inhalt if GELOEST_ANFANG.match(z) and not _ist_teil_zeile(z)],
            "teile": [z for z in inhalt if _ist_teil_zeile(z)],
        })
    return bloecke


def abschnitts_bloecke(akte: AbschnittsAkte) -> list[dict]:
    """Alle Befund-Abschnitte der Akte: Hauptdatei, dann die Einzeldateien in zeitlicher
    Reihenfolge. Jeder Block traegt `datei` (Pfad) — `start`/`ende` zaehlen in DIESER Datei."""
    bloecke = []
    for pfad in [akte.pfad] + einzel_dateien(akte.art, akte.pfad):
        for b in graph_bloecke(lies(pfad)):
            b["datei"] = pfad
            bloecke.append(b)
    return bloecke


def _graph_geloest_fehler(kennung: str, zeile: str) -> str | None:
    m = GRAPH_GELOEST.match(zeile)
    if not m:
        return "Gelöst-Zeile hat nicht die Form '> **Gelöst <Kennung>** — JJJJ-MM-TT · Beleg · Satz'"
    if m.group(2) is not None and not re.fullmatch(r"[1-9]\d*", m.group(2)):
        return "Gelöst-Zeile: Teil-Nummer %r nicht kanonisch (ganze Zahl >= 1 ohne führende Null)" % m.group(2)
    if m.group(1) != kennung:
        return "Gelöst-Zeile nennt Kennung %s, steht aber unter Befund %s" % (m.group(1), kennung)
    if not ist_datum(m.group(3)):
        return "Gelöst-Zeile: %r ist kein gueltiges Datum" % m.group(3)
    teile = [t.strip() for t in m.group(4).split(" · ")]
    if len(teile) < 2 or not " · ".join(teile[1:]).strip():
        return "Gelöst-Zeile: Begruendungssatz fehlt"
    if not _beleg_gueltig(teile[0]):
        return "Gelöst-Zeile: Beleg %r ist weder 'datei:zeile' noch 'commit <hash>'" % teile[0]
    return None


def _graph_block_fehler(b: dict, register: list[str] | None, rel: str,
                        akte: AbschnittsAkte = GRAPH_AKTE, *, fehler=None) -> list[str]:
    """Struktur-Pruefung; check uebergibt seine dauerhafte Fund-Liste."""
    fehler = [] if fehler is None else fehler
    k, zeile = b["kennung"], b["start"] + 1
    for t in b["typen"]:
        if register is not None and t not in register:
            fehler.append("%s  Befund %s (Zeile %d): Typ %s steht nicht im Register (%s)"
                          % (rel, k, zeile, t, ", ".join(sorted(set(register)))))
    if len(b["geloest"]) > 1:
        fehler.append("%s  Befund %s (Zeile %d): mehr als eine Gelöst-Zeile (doppelt)" % (rel, k, zeile))
    teil_nummern = [n for n in map(_teil_nummer, b["teile"]) if n is not None]
    for n in sorted({n for n in teil_nummern if teil_nummern.count(n) > 1}):
        fehler.append("%s  Befund %s (Zeile %d): Teil %s doppelt als gelöst vermerkt" % (rel, k, zeile, n))
    for z in b["geloest"] + b["teile"]:
        grund = _graph_geloest_fehler(k, z)
        if grund:
            fehler.append("%s  Befund %s (Zeile %d): %s" % (rel, k, zeile, grund))
    if not (b["nummer"] > akte.bestandsgrenze or b["kuerzel"] is not None):
        return fehler
    if b["kuerzel"] is None:
        fehler.append("%s  Befund %s (Zeile %d): Kennung ohne Kürzel — neue Befunde heissen "
                      "<Nr>-<Kürzel>, z. B. %d-r8" % (rel, k, zeile, b["nummer"]))
    if len(b["kopf"]) != 1:
        fehler.append("%s  Befund %s (Zeile %d): genau eine Kopfzeile '**Datum …' erwartet, gefunden %d"
                      % (rel, k, zeile, len(b["kopf"])))
    if len(b["typen"]) != 1:
        fehler.append("%s  Befund %s (Zeile %d): genau ein Typ erwartet, gefunden %d"
                      % (rel, k, zeile, len(b["typen"])))
    f = b["felder"]
    if f["Reibung"]:
        if f["Reibung"] > 1 or f["Technik"] or f["Laie"]:
            fehler.append("%s  Befund %s (Zeile %d): Reibung steht in genau einer Zeile, ohne Technik/Laie"
                          % (rel, k, zeile))
    else:
        for feld in ("Technik", "Laie"):
            if f[feld] != 1:
                fehler.append("%s  Befund %s (Zeile %d): Feld 'Befund (%s)' %s"
                              % (rel, k, zeile, feld,
                                 "fehlt" if f[feld] == 0 else "kommt %d-mal vor, erwartet genau einmal" % f[feld]))
    return fehler


def _graph_bekannte_ueberschrift(z: str, akte: AbschnittsAkte = GRAPH_AKTE) -> bool:
    return any(z.strip() == k or z.startswith(k + " ") for k in akte.bekannte_koepfe)


def pruefe_graph(fehler: list[str], hinweise: list[str], akte: AbschnittsAkte = GRAPH_AKTE, *,
                 ausfaelle: list[str] | None = None) -> None:
    zeilen = _akten_schritt(akte.pfad, lambda: lies(akte.pfad), ausfaelle, fehler)
    rel = _relativ(akte.pfad)
    register = (_akten_schritt(akte.pfad, lambda: graph_register(zeilen, akte), ausfaelle, fehler)
                if zeilen is not None else None)
    for t in sorted({t for t in (register or []) if register.count(t) > 1}):
        fehler.append("%s  Register: Typ %s ist mehrfach definiert (doppelt)" % (rel, t))
    gesehen: dict[str, str] = {}
    einzel = []
    einzel_pfade = _akten_schritt(akte.pfad, lambda: einzel_dateien(akte.art, akte.pfad),
                                  ausfaelle, fehler)
    for pfad in einzel_pfade if einzel_pfade is not None else ():
        ez = _akten_schritt(pfad, lambda: lies(pfad), ausfaelle, fehler)
        if ez is not None:
            einzel.append((pfad, ez))
    bloecke = []
    datei_bloecke_je_pfad = {}
    for pfad, inhalt in ([(akte.pfad, zeilen)] if zeilen is not None else []) + einzel:
        datei_bloecke = _akten_schritt(pfad, lambda: graph_bloecke(inhalt), ausfaelle, fehler)
        datei_bloecke_je_pfad[pfad] = datei_bloecke
        if datei_bloecke is not None:
            for b in datei_bloecke:
                b["datei"] = pfad
                bloecke.append(b)
    for b in bloecke:
        brel = _relativ(b["datei"])
        k, zeile = b["kennung"], b["start"] + 1
        if k in gesehen:
            fehler.append("%s  Zeile %d: Kennung %s kommt mehrfach vor (doppelt, erste in %s)"
                          % (brel, zeile, k, gesehen[k]))
        else:
            gesehen[k] = "%s:%d" % (brel, zeile)
        _akten_schritt(b["datei"], lambda: _graph_block_fehler(b, register, brel, akte, fehler=fehler),
                       ausfaelle, fehler)
        if not (b["nummer"] > akte.bestandsgrenze or b["kuerzel"] is not None) and not b["typen"]:
            hinweise.append("%s  Befund %s (Zeile %d): Altbestand ohne Typ — nicht eingeordnet"
                            % (brel, k, zeile))
    for i, z in enumerate(zeilen if zeilen is not None else []):
        if not z.startswith("## ") or GRAPH_UEBERSCHRIFT.match(z):
            continue
        if not _graph_bekannte_ueberschrift(z, akte):
            fehler.append("%s  Zeile %d: Überschrift %r ohne gültige Kennung '<Nr>[-<kürzel>] · Titel' — "
                          "Schreibfehler? Bestandsschutz gilt nur für die bekannten Überschriften der Akte"
                          % (rel, i + 1, z[:60]))
        elif z.startswith("## Betriebsbefund"):
            hinweise.append("%s  Zeile %d: Abschnitt ohne Nummer/Kennung (unnummeriert) — "
                            "Altbestand, zaehlt nicht als Befund" % (rel, i + 1))
    # Einzeldateien: Namensregel, genau ein Befund-Abschnitt, kein Text davor.
    _akten_schritt(akte.pfad, lambda: pruefe_einzel_namen(akte.art, fehler), ausfaelle, fehler)
    for pfad, ez in einzel:
        erste = next((i for i, z in enumerate(ez) if z.strip()), None)
        if erste is None or not GRAPH_UEBERSCHRIFT.match(ez[erste]):
            fehler.append("%s  Einzeldatei beginnt nicht mit einer Befund-Ueberschrift '## <Kennung> · Titel'"
                          % _relativ(pfad))
        gelesen = datei_bloecke_je_pfad[pfad]
        n = len(gelesen) if gelesen is not None else None
        if n is not None and n != 1:
            fehler.append("%s  Einzeldatei traegt %d Befund-Abschnitte, erwartet genau einen"
                          % (_relativ(pfad), n))
        for i, z in enumerate(ez):
            if z.startswith("## ") and not GRAPH_UEBERSCHRIFT.match(z):
                fehler.append("%s  Zeile %d: Überschrift %r ohne gültige Kennung '<Nr>-<kürzel> · Titel'"
                              % (_relativ(pfad), i + 1, z[:60]))


def zaehlung_abschnitte(akte: AbschnittsAkte = GRAPH_AKTE) -> list[str]:
    """Zaehlung einer Abschnitts-Akte aus Hauptdatei + Einzeldateien (nichts wird gespeichert)."""
    bloecke = abschnitts_bloecke(akte)
    pro_typ: collections.Counter[str] = collections.Counter()
    for b in bloecke:
        if b["typen"]:
            pro_typ[b["typen"][0]] += 1
    aus = [
        "**Befunde gesamt:** %d" % len(bloecke),
        "",
        "Gelöst: %d · ohne Typ: %d" % (sum(1 for b in bloecke if b["geloest"]),
                                         sum(1 for b in bloecke if not b["typen"])),
        "",
        "| Typ | Befunde |",
        "|---|---|",
    ]
    aus += ["| %s | %d |" % (t, n) for t, n in sorted(pro_typ.items())]
    return aus


def _kuerzel(set_id: str) -> str:
    if ist_ticket_kennung(set_id):
        kern = "t" + set_id.split("-", 1)[1]
    else:
        kern = ""
    kuerzel = re.sub(r"[^a-z0-9]", "", kern.lower())
    if not kuerzel:
        raise AktenFehler("--set %r ergibt kein Kuerzel (erwartet ticket-<Nr>)" % set_id)
    return kuerzel


def _einzeilig(wert: str, name: str) -> str:
    wert = wert.strip()
    if not wert or "\n" in wert or "\r" in wert:
        raise AktenFehler("%s muss genau eine nicht leere Zeile sein" % name)
    return wert


def cmd_add_befund(args: argparse.Namespace) -> int:
    akte = ABSCHNITTS_AKTEN[args.akte]
    pfad = akte.pfad  # Hauptdatei: liefert das Register; geschrieben wird eine neue Einzeldatei
    if not ist_datum(args.datum):
        raise AktenFehler("--datum %r ist kein gueltiges Kalenderdatum (JJJJ-MM-TT)" % args.datum)
    if not _ist_set_id(args.set):
        raise AktenFehler("--set %r passt nicht auf das Set-Muster" % args.set)
    kuerzel = _kuerzel(args.set)
    welle = _einzeilig(args.welle, "--welle")
    titel = _einzeilig(args.titel, "--titel")
    zeilen = lies(pfad)
    register = graph_register(zeilen, akte)
    if args.typ not in register:
        raise AktenFehler("--typ %r steht nicht im Register der %s. Erlaubt: %s. Ein neuer Typ "
                          "wird im Register definiert, nicht hier erfunden."
                          % (args.typ, akte.name, ", ".join(sorted(set(register)))))
    if bool(args.koerper_datei) == bool(args.reibung):
        raise AktenFehler("Genau eine Quelle fuer den Befund-Text: --koerper-datei ODER --reibung (nur Typ R).")
    if args.reibung:
        if args.typ != "R":
            raise AktenFehler("--reibung gilt nur fuer Typ R (Reibung); Typ %s braucht --koerper-datei "
                              "mit Technik- und Laien-Teil." % args.typ)
        koerper = "**Reibung:** " + _einzeilig(args.reibung, "--reibung")
    else:
        koerper = Path(args.koerper_datei).read_text(encoding="utf-8").replace("\r\n", "\n").strip("\n")
        zk = koerper.split("\n")
        for z in zk:
            if z.startswith("## ") or z.startswith("**Datum") or z.startswith("**Typ:**"):
                raise AktenFehler("Der Koerper darf keine Ueberschrift, Kopfzeile oder Typ-Zeile enthalten "
                                  "(die schreibt das Werkzeug): %r" % z[:60])
        for feld in ("Technik", "Laie"):
            n = sum(1 for z in zk if GRAPH_FELDER[feld].match(z))
            if n != 1:
                raise AktenFehler("Koerper: Feld '**Befund (%s):**' %s"
                                  % (feld, "fehlt" if n == 0 else "kommt %d-mal vor, erwartet genau einmal" % n))
    # Hoechste Nummer ueber Hauptdatei UND alle Einzeldateien (zwei Tickets bekommen dieselbe
    # Nummer mit verschiedenem Kuerzel, wie bisher).
    hoechste = max((b["nummer"] for b in abschnitts_bloecke(akte)), default=0)
    kennung = "%d-%s" % (hoechste + 1, kuerzel)
    block = ["## %s · %s" % (kennung, titel), "",
             "**Datum %s · Set %s · Welle %s**" % (args.datum, args.set, welle), "",
             "**Typ:** %s" % args.typ, "", koerper]
    kandidat = graph_bloecke("\n".join(block).split("\n"))
    eigene = _graph_block_fehler(kandidat[0], register, _relativ(pfad), akte) \
        if kandidat else ["Kandidat ergibt keinen Befund-Abschnitt"]
    if eigene:
        raise AktenFehler("Eintrag hat Formfehler, nichts geschrieben:\n   ! " + "\n   ! ".join(eigene))
    neu_pfad = schreibe_einzel(akte.art, kennung, block)
    print("[befunde] Befund %s eingetragen (%s)" % (kennung, _relativ(neu_pfad)))
    fehler: list[str] = []
    pruefe_graph(fehler, [], akte)
    if fehler:
        print("[befunde] Formfehler in der %s (Eintrag steht trotzdem):" % akte.name)
        for f in fehler:
            print("   ! " + f)
    return 0


def cmd_loesen_befund(args: argparse.Namespace) -> int:
    """Markiert einen Befund der Graph-, Ticket-Weg- oder Fremdrepo-Akte belegt als geloest — nie von Hand.

    Der Vermerk steht im Abschnitt des Befunds (Hauptdatei bei Altbestand, sonst seine Einzeldatei);
    kein anderer Befund-Text aendert sich."""
    akte = ABSCHNITTS_AKTEN[args.akte]
    treffer = [b for b in abschnitts_bloecke(akte) if b["kennung"] == args.befund]
    if not treffer:
        raise AktenFehler("--befund %r gibt es in der %s nicht." % (args.befund, akte.name))
    if len(treffer) > 1:
        raise AktenFehler("Kennung %s kommt %d-mal vor — erst die Dublette aufloesen." % (args.befund, len(treffer)))
    b = treffer[0]
    pfad = b["datei"]  # Hauptdatei oder Einzeldatei, in der der Befund steht
    zeilen = lies(pfad)
    if not ist_datum(args.datum):
        raise AktenFehler("--datum %r ist kein gueltiges Kalenderdatum (JJJJ-MM-TT)" % args.datum)
    if not args.fundstelle and not args.commit:
        raise AktenFehler("Beleg fehlt: --fundstelle datei:zeile ODER --commit <hash>. Ohne Beleg wird "
                          "nicht als geloest markiert.")
    if not args.was.strip():
        raise AktenFehler("--was ist leer — ein Satz, warum belegt behoben, gehoert in die Zeile.")
    teil = getattr(args, "teil", None)
    if teil is not None and teil < 1:
        raise AktenFehler("--teil muss >= 1 sein (Teil-Nummer des Befunds).")
    if teil is None and b["geloest"]:
        raise AktenFehler("Befund %s ist bereits als geloest markiert — keine stille Dublette." % b["kennung"])
    if teil is not None and any(_teil_nummer(z) == teil for z in b["teile"]):
        raise AktenFehler("Teil %d von Befund %s ist bereits als geloest vermerkt — keine stille Dublette."
                          % (teil, b["kennung"]))
    if args.commit:
        beleg = "commit `%s`" % args.commit.strip().strip("`")
    else:
        beleg = "`%s`" % args.fundstelle.strip().strip("`")
    if not _beleg_gueltig(beleg):
        raise AktenFehler("Beleg ungueltig: --fundstelle muss 'datei:zeile' ohne Anhaengsel sein, --commit ein "
                          "reiner Hash (7–40 Hex-Zeichen). Erhalten: %r." % (args.commit or args.fundstelle))
    ziel = b["kennung"] if teil is None else "%s Teil %d" % (b["kennung"], teil)
    marker = "> **Gelöst %s** — %s · %s · %s" % (ziel, args.datum, beleg, args.was.strip())
    grund = _graph_geloest_fehler(b["kennung"], marker)
    if grund:
        raise AktenFehler("Interner Fehler: erzeugte Gelöst-Zeile %r besteht die Pruefung nicht (%s)." % (marker, grund))
    rel = lambda pred: next((j for j, z in enumerate(b["zeilen"]) if pred(z)), None)
    j = rel(lambda z: GRAPH_TYP_ZEILE.match(z) is not None)
    if j is None:
        j = rel(lambda z: z.startswith("**Datum"))
    if j is None:
        j = 0
    if teil is not None:
        # Teil-Vermerke hinter die letzte vorhandene Gelöst-Zeile des Befunds (sonst unter die Typ-Zeile).
        letzte = [k for k, z in enumerate(b["zeilen"]) if GELOEST_ANFANG.match(z)]
        if letzte:
            j = letzte[-1]
    stelle = b["start"] + j + 1
    zeilen[stelle:stelle] = ["", marker]
    pfad.write_text("\n".join(zeilen), encoding="utf-8", newline="\n")
    print("[befunde] Befund %s als geloest markiert (%s:%d)."
          % (ziel, _relativ(pfad), stelle + 2))
    return 0


# --- zaehlen / zeigen (lesend; nichts wird gespeichert) ----------------------


def zaehlung_ausfall() -> list[str]:
    """Zaehlung der Ausfall-Reihe aus Hauptdatei + Einzeldateien."""
    daten = ausfall_reihe()
    pro_tag: collections.Counter[str] = collections.Counter()
    pro_bild: collections.Counter[str] = collections.Counter()
    for _, _, z in daten:
        if spaltenzahl(z) != SPALTEN + 1:
            continue
        c = zellen(z)
        if ist_datum(c[0]):
            pro_tag[c[0]] += 1
        pro_bild[bild_kern(c[3]) or "?"] += 1
    aus = [
        "**Zeilen gesamt:** %d" % len(daten),
        "",
        "| Tag | Zeilen |",
        "|---|---|",
    ]
    aus += ["| %s | %d |" % (t, n) for t, n in sorted(pro_tag.items())]
    aus += ["", "| Bild | Zeilen |", "|---|---|"]
    aus += ["| %s | %d |" % (b, n) for b, n in sorted(pro_bild.items())]
    return aus


def bauart_titel(zeilen: list[str]) -> dict[str, str]:
    """{Bauart-Nr: Titel} aus den H2-Ueberschriften der Hauptdatei."""
    titel: dict[str, str] = {}
    for z in zeilen:
        m = BAUART_DEF.match(z)
        if m:
            titel[m.group(1)] = z.split(" · ", 1)[1].strip() if " · " in z else ""
    return titel


def zaehlung_fehlerbilder() -> list[str]:
    """Zaehlung der Bauarten und Belegfaelle aus Hauptdatei + Einzeldateien."""
    zeilen = lies(FEHLERBILDER)
    bauarten = katalog_bauarten(zeilen)
    titel = bauart_titel(zeilen)
    faelle = {nr: len(fs) for nr, fs in belegfaelle_je_bauart(FEHLERBILDER)}
    aus = [
        "**Bauarten: %d**" % len(bauarten),
        "",
        "| Nr | Bauart | Belegfaelle |",
        "|---|---|---|",
    ]
    aus += ["| %s | %s | %d |" % (n, titel.get(n, ""), faelle.get(n, 0)) for n in bauarten]
    return aus


ZAEHL_AKTEN = ("ausfall", "fehlerbilder", "graph", "ticketweg", "fremdrepo")


def zaehlung(art: str) -> list[str]:
    if art == "ausfall":
        return zaehlung_ausfall()
    if art == "fehlerbilder":
        return zaehlung_fehlerbilder()
    return zaehlung_abschnitte(ABSCHNITTS_AKTEN[art])


def cmd_zaehlen(args: argparse.Namespace) -> int:
    """Zaehlt Hauptdatei + Einzeldateien — reine Anzeige, nichts wird gespeichert."""
    arten = [args.akte] if args.akte else list(ZAEHL_AKTEN)
    for art in arten:
        print("[befunde] zaehlen — %s (Hauptdatei + %d Einzeldatei(en))"
              % (_relativ(haupt_pfad(art)), len(einzel_dateien(art))))
        for z in zaehlung(art):
            print(z)
        print("")
    return 0


def cmd_zeigen(args: argparse.Namespace) -> int:
    """Gibt die Akte als EINEN Text aus: Hauptdatei, dann alle Einzeldateien in zeitlicher
    Reihenfolge. Lesend; keine Datei aendert sich."""
    haupt = haupt_pfad(args.akte)
    text = "\n".join(lies(haupt)).rstrip("\n") + "\n"
    for p in einzel_dateien(args.akte):
        text += "\n<!-- Einzeldatei: %s -->\n" % _relativ(p)
        text += "\n".join(lies(p)).rstrip("\n") + "\n"
    sys.stdout.write(text)
    return 0


# --- lesen: wiederkehr + bauarten (W-LERN-AKTE-LESEN-1) ----------------------
# Zwei NUR lesende Befehle fuer die Bauart-Akte (SYS-LERNSCHLEIFE-01, Etappe 1).
# Kein Schreib-Weg, keine Sperre, keine Akten-Aenderung. Grundlage ist der
# Bauplan BAUPLAN_SYS-LERNSCHLEIFE-01.md (Ticket #571) Ebene B (B1/B3).


def _aktenpfad(wert) -> Path:
    """Akten-Pfad aus dem Parameter, sonst die Standard-Akte (zur Laufzeit gelesen)."""
    return Path(wert) if wert else FEHLERBILDER


def _relativ(pfad: Path) -> str:
    """Anzeigepfad relativ zum (ggf. umgelenkten) REPO, sonst der volle Pfad."""
    try:
        return pfad.relative_to(REPO).as_posix()
    except ValueError:
        return pfad.as_posix()


def _belegfall_datum(zeile: str) -> str | None:
    """Erstes echtes JJJJ-MM-TT im fetten Kopf eines Belegfalls, sonst None.

    Kopf = der Fettdruck ab `**Belegfall` bis zum naechsten `**`. Nur dieses
    Datum zaehlt (Hans-Entscheid 2 vom 2026-10-04); ein unechtes Kalenderdatum
    (`2026-08-99`) gilt als nicht lesbar, geraten wird nie.
    """
    m = re.match(r"^\*\*Belegfall\b(.*?)\*\*", zeile)
    if not m:
        return None
    d = re.search(r"\d{4}-\d{2}-\d{2}", m.group(1))
    if not d or not ist_datum(d.group(0)):
        return None
    return d.group(0)


def _belegfaelle_je_bauart(zeilen: list[str]) -> list[tuple[str, list[str]]]:
    """[(Bauart-Nr, [Belegfall-Zeilen])] der HAUPTDATEI in Datei-Reihenfolge.

    Nur Faelle INNERHALB eines Abschnitts."""
    gruppen: list[tuple[str, list[str]]] = []
    aktuell = None
    for z in zeilen:
        m = BAUART_DEF.match(z)
        if m:
            aktuell = m.group(1)
            gruppen.append((aktuell, []))
        elif aktuell is not None and BELEGFALL.match(z):
            gruppen[-1][1].append(z)
    return gruppen


def belegfaelle_je_bauart(haupt: Path) -> list[tuple[str, list[str]]]:
    """Wie `_belegfaelle_je_bauart`, aber Hauptdatei UND Einzeldateien: die Faelle der
    Einzeldateien (zeitliche Reihenfolge) haengen an ihrer Bauart hinten an."""
    gruppen = _belegfaelle_je_bauart(lies(haupt))
    for p in einzel_dateien("fehlerbilder", haupt):
        ez = lies(p)
        nr = next((m.group(1) for z in ez if (m := BAUART_ZEILE.match(z))), None)
        ziele = [g for g in gruppen if g[0] == nr]
        if nr is None or not ziele:
            raise AktenFehler("Einzeldatei %s nennt keine Bauart der Hauptdatei (%r) — Belegfaelle "
                              "nicht zuzuordnen." % (_relativ(p), nr))
        ziele[0][1].extend(z for z in ez if BELEGFALL.match(z))
    return gruppen


def wiederkehr_zahlen(pfad=None):
    """(Monats-Zaehler, nicht-danach, Tag-unlesbar, Fall-ohne-Datum, gesamt).

    Wiederkehr = Belegfall mit Datum STRIKT NACH dem Katalogisierungs-Tag seiner
    Bauart (Hans-Entscheid 1/2 vom 2026-10-04). Der Tag ist das spaetere Datum
    der ersten ZWEI Belegfaelle (die Gruendungs-Faelle) — fehlt einer oder traegt
    einer kein lesbares Datum, ist die ganze Bauart "nicht bestimmbar". Ohne Tag
    wird nie geraten. Summe der drei Toepfe = alle Belegfaelle.

    Findet die Akte KEINEN Bauart-Abschnitt, ist sie unlesbar — lauter Nullen
    waeren falsch-gruen. Dann bricht das Werkzeug laut ab (AktenFehler -> Exit 3).
    """
    pfad = _aktenpfad(pfad)
    gruppen = belegfaelle_je_bauart(pfad)
    if not gruppen:
        raise AktenFehler(
            "Kein Bauart-Abschnitt (`## <Nr> · <Titel>`) in %s — ohne Bauarten "
            "ist die Wiederkehr nicht messbar, kein Null-Ergebnis." % pfad.name
        )
    monate: collections.Counter[str] = collections.Counter()
    nicht_danach = 0
    tag_unlesbar = 0
    fall_ohne_datum = 0
    gesamt = 0
    for _nr, faelle in gruppen:
        gesamt += len(faelle)
        tag = None
        if len(faelle) >= 2:
            d1 = _belegfall_datum(faelle[0])
            d2 = _belegfall_datum(faelle[1])
            if d1 and d2:
                tag = max(d1, d2)
        for z in faelle:
            if tag is None:
                tag_unlesbar += 1
                continue
            d = _belegfall_datum(z)
            if d is None:
                fall_ohne_datum += 1
            elif d > tag:
                monate[d[:7]] += 1
            else:
                nicht_danach += 1
    return monate, nicht_danach, tag_unlesbar, fall_ohne_datum, gesamt


def cmd_wiederkehr(args: argparse.Namespace) -> int:
    """Liest die Wiederkehr je Monat — reine Anzeige, nichts wird geschrieben."""
    pfad = _aktenpfad(getattr(args, "akte", None))
    monate, nicht_danach, tag_unlesbar, fall_ohne_datum, gesamt = wiederkehr_zahlen(pfad)
    wieder = sum(monate.values())
    nicht_bestimmbar = tag_unlesbar + fall_ohne_datum
    print("[befunde] wiederkehr — Belegfall nach dem Katalogisierungs-Tag seiner Bauart")
    print("  Akte: %s" % _relativ(pfad))
    print("  | Monat | Wiederkehr |")
    print("  |---|---|")
    for m in sorted(monate):
        print("  | %s | %d |" % (m, monate[m]))
    print("  Wiederkehr gesamt: %d" % wieder)
    print("  Nicht danach (Gruendung oder derselbe Tag): %d" % nicht_danach)
    print("  Nicht bestimmbar: %d" % nicht_bestimmbar)
    print("    - Tag der Bauart nicht lesbar: %d" % tag_unlesbar)
    print("    - Fall ohne lesbares Datum: %d" % fall_ohne_datum)
    print("  Belegfaelle gesamt: %d" % gesamt)
    return 0


def kurzliste(pfad=None) -> list[tuple[str, str]]:
    """[(Nr, Titel)] der Bauarten aus den H2-Ueberschriften der Hauptdatei. Nie eine leere Liste.

    Kein gespeicherter Block, kein zweiter Parser: die Ueberschriften `## <Nr> · <Titel>`
    SIND die Liste. Findet die Akte keine Bauart, bricht das Werkzeug laut ab
    (AktenFehler -> Exit 3)."""
    pfad = _aktenpfad(pfad)
    zeilen = lies(pfad)
    titel = bauart_titel(zeilen)
    liste = [(nr, titel[nr]) for nr in katalog_bauarten(zeilen) if titel.get(nr, "").strip()]
    if not liste:
        raise AktenFehler(
            "Bauart-Liste in %s ist leer — nie eine leere Liste." % pfad.name
        )
    return liste


def cmd_bauarten(args: argparse.Namespace) -> int:
    """Gibt Zeiger-Zeile + je Bauart 'Nr · Titel' aus — reine Anzeige."""
    pfad = _aktenpfad(getattr(args, "akte", None))
    titel = kurzliste(pfad)
    print("Akte: %s" % _relativ(pfad))
    for nr, name in titel:
        print("%s · %s" % (nr, name))
    return 0


def _ausfall_datei(wert) -> Path:
    """Die Datei, in der die Zeile steht: Hauptdatei (ohne Angabe) oder eine Einzeldatei der Ausfall-Akte."""
    if not wert:
        return AUSFALL
    pfad = Path(wert)
    if not pfad.is_absolute():
        pfad = REPO / pfad
    if pfad.resolve() == AUSFALL.resolve():
        return AUSFALL
    for p in einzel_dateien("ausfall"):
        if p.resolve() == pfad.resolve():
            return p
    raise AktenFehler("--datei %r ist weder die Ausfall-Akte noch eine ihrer Einzeldateien." % wert)


VERMERK_MAX = 80


def _pruefe_vermerk(vermerk) -> str | None:
    """`--vermerk` pruefen: None (nicht gesetzt) bleibt None, sonst nicht leer, ohne `|` und
    Zeilenumbruch, hoechstens VERMERK_MAX Zeichen — sonst lauter Abbruch (keine Spaltenverschiebung)."""
    if vermerk is None:
        return None
    if not vermerk.strip():
        raise AktenFehler("--vermerk ist leer.")
    if "|" in vermerk:
        raise AktenFehler("--vermerk darf kein '|' enthalten (verschiebt Spalten).")
    if "\n" in vermerk or "\r" in vermerk:
        raise AktenFehler("--vermerk darf keinen Zeilenumbruch enthalten.")
    if len(vermerk) > VERMERK_MAX:
        raise AktenFehler("--vermerk hat %d Zeichen, erlaubt sind hoechstens %d." % (len(vermerk), VERMERK_MAX))
    return vermerk.strip()


def cmd_einordnen(args: argparse.Namespace) -> int:
    """Genau eine offene Zeile nach Set-Urteil etikettieren, nie selbst urteilen.

    Die Zeile steht in der Hauptdatei oder (`--datei`) in einer Einzeldatei; `--zeile` zaehlt
    in DIESER Datei. Mit `--vermerk` haengt ` · <Text>` hinter den Beleg (Zelle 5); ohne den
    Schalter wird nur das Bild ersetzt."""
    if not (ist_ticket_kennung(args.set_id) or ist_alte_set_zeile(args.set_id)):
        raise AktenFehler("--set-id %r passt nicht auf das Set-Muster" % args.set_id)
    vermerk = _pruefe_vermerk(getattr(args, "vermerk", None))
    haupt_zeilen = lies(AUSFALL)
    erlaubt = katalog_bilder(haupt_zeilen)
    if args.bild not in erlaubt:
        raise AktenFehler(
            "--bild %r steht nicht im Katalog. Ein neues Bild wird im Katalog-Abschnitt "
            "der Akte definiert, nicht hier erfunden." % args.bild)
    ziel = _ausfall_datei(getattr(args, "datei", None))
    zeilen = haupt_zeilen if ziel == AUSFALL else lies(ziel)
    daten = reihe(zeilen)[2] if ziel == AUSFALL else einzel_reihe(ziel)
    vorher = next((z for nr, z in daten if nr == args.zeile), None)
    if vorher is None:
        raise AktenFehler("--zeile %d ist keine Datenzeile der Reihe" % args.zeile)
    if spaltenzahl(vorher) != SPALTEN + 1:
        raise AktenFehler("Zeile %d hat nicht genau %d Spalten" % (args.zeile, SPALTEN))
    c = zellen(vorher)
    if len(c) != SPALTEN:
        raise AktenFehler("Zeile %d hat nicht genau %d Zellen" % (args.zeile, SPALTEN))
    if not ist_datum(args.datum) or c[0] != args.datum or c[2].strip("` ") != args.modell:
        raise AktenFehler("Gegenprobe Datum/Modell passt nicht zu Zeile %d" % args.zeile)
    if c[3] not in ("?", "—"):
        raise AktenFehler("Zeile %d ist schon eingeordnet (Bild %r)" % (args.zeile, c[3]))
    # Dieselben unmaskierten Trenner wie zellen(); nur Bild ersetzen, andere
    # Zellen samt Maskierung/Formatierung bytegetreu lassen.
    teile = re.split(r"(?<!\\)\|", vorher)
    teile[4] = " %s " % args.bild
    if vermerk is not None:
        # Zelle 5 (Index 5): Wortlaut davor bleibt bytegleich, der Vermerk haengt hinter dem
        # letzten Nicht-Leerzeichen; das Rand-Leerzeichen der Zelle bleibt wie es war.
        beleg = teile[5]
        kern = beleg.rstrip()
        teile[5] = kern + " · " + vermerk + beleg[len(kern):]
    nachher = "|".join(teile)
    geloest, _ = geloest_aktuell(haupt_zeilen)
    stempel = _loesung_stempel(haupt_zeilen)
    meldung = None
    wird_offen = args.bild in geloest and nach_loesung(stempel.get(args.bild), geloest[args.bild][0], ziel, c[0])
    if args.bild in geloest:
        if wird_offen:
            meldung = "[befunde] Fehlerbild %s wieder geoeffnet — neue Zeile nach Loesung." % args.bild
        else:
            meldung = "[befunde] Fehlerbild %s bleibt geloest — archiv --geloest nimmt diese aeltere Zeile mit." % args.bild
    print("[befunde] einordnen%s: %s:%d" % (
        " (Probelauf)" if args.dry_run else "", _relativ(ziel), args.zeile))
    print("  Vorher: " + vorher)
    print("  Nachher: " + nachher)
    if args.dry_run:
        if meldung:
            print("  Probelauf, wuerde gelten: " + meldung)
        return 0
    zeilen[args.zeile - 1] = nachher
    if ziel == AUSFALL and wird_offen:
        # Zeile der Hauptdatei: die Hauptdatei wird ohnehin geschrieben, der Marker faellt mit.
        # (Eine Einzeldatei-Zeile oeffnet das Bild ueber `geloest_aktuell`, ohne Marker-Eingriff.)
        _entferne_geloest_marker(zeilen, args.bild)
    ziel.write_text("\n".join(zeilen), encoding="utf-8", newline="\n")
    if meldung:
        print(meldung)
    return 0


def cmd_offene_fragezeichen(args: argparse.Namespace) -> int:
    """Offene Bilder des Sets plus unbekannte Sets; voll zaehlen, 15 anzeigen (B5)."""
    if not (ist_ticket_kennung(args.set_id) or ist_alte_set_zeile(args.set_id)):
        raise AktenFehler("--set-id %r passt nicht auf das Set-Muster" % args.set_id)
    offen = []
    for datei, nr, z in ausfall_reihe():
        if spaltenzahl(z) != SPALTEN + 1 or len(zellen(z)) != SPALTEN:
            raise AktenFehler("Zeile %d hat nicht genau %d Spalten — Zahl nicht messbar" % (nr, SPALTEN))
        c = zellen(z)
        sid = c[1].strip("*` ")
        if c[3] in ("?", "—") and (sid == args.set_id or not ist_alte_set_zeile(sid)):
            offen.append((datei, nr, z))
    print("[befunde] offene Fragezeichen fuer %s (inklusive unbekannter Sets): %d" % (args.set_id, len(offen)))
    for datei, nr, z in offen[:15]:
        print("  %s:%d  %s" % (_relativ(datei), nr, z))
    if len(offen) > 15:
        print("  … und %d weitere (Anzeige-Grenze 15, Quelle B5 / check-Default)." % (len(offen) - 15))
    return 0


# --- add --------------------------------------------------------------------


def maskiere(text: str) -> str:
    return re.sub(r"(?<!\\)\|", r"\\|", text.strip())


# --- W-KONT-5 (SYS-KONTINGENT-ROBUST-01): importierbarer Anhaenge-Kern ---------
# Herkunfts-/Idempotenz-Marke der Automatik-Zeilen (B4). build.py setzt sie als
# `auto:<lauf-id>` ins Beleg-Feld; Hand-Eintraege tragen sie NICHT und bleiben
# davon unberuehrt. Das Muster faengt den Marker bis zum ersten Trenn-/Leerzeichen
# — der Rest des Beleg-Felds (z. B. ` · raw:123z`) bleibt aussen vor.
AUTO_MARKE = re.compile(r"auto:[^\s|·]+")


def _auto_marke(beleg: str) -> str | None:
    """Die `auto:<lauf-id>`-Marke aus einem Beleg-Text, oder None (Hand-Eintrag)."""
    if not beleg:
        return None
    m = AUTO_MARKE.search(beleg)
    return m.group(0) if m else None


def fuege_ausfall(datum, set_id, modell, bild, grund, beleg="", rohtext=None,
                  klasse=None, treffer="", konto="", fenster_ende="unbekannt",
                  jetzt=None) -> int:
    """Traegt EINE Roh-Zeile in die Ausfall-Akte ein (neue Einzeldatei) — der importierbare Schreib-Kern (B1).

    Geteilt vom CLI-Pfad (`cmd_add_ausfall`, NACH dessen Validierungen) und von der
    Automatik (`build.py`, W-KONT-5) — EINE Primitive, kein zweiter Kanal. Reine
    FORM: schreibt Datum·Set·Modell·Bild·Grund/Beleg; urteilt NICHT ueber das
    Fehlerbild — mit EINER belegten Ausnahme (W-FIX-5 b): `klasse == "Limit"` ist
    mechanisch aus `gegencheck.ist_anbieter_absage()` belegt (Anbieter-Beleg, kein
    Raten) und bekommt Bild `H` (Kontingent erschoepft); alles andere bleibt `?`.

    W-FIX-5 (c) Buendelung: fuer eine Limit-Zeile gilt "hoechstens eine Zeile je
    Meldeschluessel und Rechner". Der Schluessel (`pruefer_rotation.melde_schluessel`,
    `Konto|Fenster-Ende`, unbekannt: `Konto|unbekannt|<Start>` je 24 h) wird
    zusammen mit dem Zaehler je Schluessel im Kontingent-Buch unter dessen
    Schloss markiert (`akte_schreibe`) und als `Schluessel: ...` in der Zeile
    abgelegt. Doppel: nur Log-Zeile "Ausfall-Akte: Limit <Konto> schon vermerkt".
    Buch nicht schreibbar: Eintrag wie bisher, laute Meldung. Pruefen, Markieren
    UND Schreiben der Zeile laufen im selben Schloss-Abschnitt des Buchs
    (`akte_schreibe`); scheitert das Schreiben (jede Ausnahme), nimmt derselbe
    Abschnitt die Marke zurueck, dann `raise`. Restrisiko: harter Prozess-Kill
    mitten im Abschnitt laesst eine Marke ohne Aktenzeile stehen (nicht abfangbar).

    B5 Maskierung: `grund` UND `modell` laufen durch `maskiere()` — Runner-/
    Provider-Texte koennen Pipes (und Antworten) tragen. `datum`/`set_id`/`bild`
    sind kontrollierte Kurzwerte und bleiben roh (wie im bisherigen CLI-Pfad).

    B4 Idempotenz: traegt `beleg` eine `auto:<lauf-id>`-Marke und steht schon eine
    Reihen-Zeile (Hauptdatei oder Einzeldatei) mit derselben Marke, ist der Aufruf ein No-op (kein Doppel-Eintrag
    Hand+Automatik). Ohne Marke (Hand) wird immer angehaengt — Verhalten des
    bisherigen `cmd_add_ausfall` bleibt unveraendert.

    Die Weiche "blanker Bild-Buchstabe statt Fettdruck" stammt 1:1 aus dem frueheren
    cmd_add_ausfall-Kern; die leere Reihe ist kein Sonderfall mehr (es wird keine Zeile
    in die Hauptdatei eingefuegt).
    """
    zeilen = lies(AUSFALL)
    marke = _auto_marke(beleg)
    if marke and any(marke in z for _, _, z in ausfall_reihe()):
        print("[befunde] Automatik-Zeile schon vorhanden (%s) — kein Doppel-Eintrag." % marke)
        return 0
    from ausfall_beleg import akten_text, schwaerze

    if klasse == "Limit":
        bild = "H"

    def _schreibe(schluessel):
        # EINE Stelle fuer die Limit-Zusaetze — beide Zweige (rohtext / ohne rohtext).
        limit_zusatz = []
        if klasse == "Limit":
            limit_zusatz = ["Konto: %s" % konto, "Fenster-Ende: %s" % fenster_ende]
            if schluessel:
                limit_zusatz.append("Schlüssel: %s" % schluessel)
        if rohtext is not None:
            text, kuerzung = akten_text(rohtext or grund)
            grund_neu = text or "kein Anbieter-Fehlertext"
            zusatz = ["Klasse: %s" % (klasse or "sonstiges"),
                      "Treffer: %s" % schwaerze(treffer or "keiner"),
                      "Anmeldung: Muster fehlt"] + limit_zusatz
            if kuerzung:
                zusatz.append(kuerzung)
            beleg_neu = beleg + " · " + " · ".join(zusatz)
        else:
            grund_neu = grund
            beleg_neu = " · ".join(([beleg] if beleg else []) + limit_zusatz)
        # Auch Hand-Eintraege/Metadaten duerfen keine Geheimnis-Zeile einschleusen.
        beleg_zelle = maskiere(schwaerze(grund_neu).replace("\n", " <br> "))
        if beleg_neu:
            beleg_zelle += " · " + maskiere(schwaerze(beleg_neu).replace("\n", " <br> "))
        # Blanker Buchstabe, KEIN Fettdruck. Bis W2 schrieb dieses Werkzeug '**J**' und
        # erzeugte damit genau die Schreibweisen-Vielfalt, gegen die es gebaut ist — der
        # Grundputz raeumte 94 solcher Zellen weg, waehrend das Werkzeug daneben neue
        # anlegte (eigener Invarianten-Nachweis, 2026-08-18).
        neu = "| %s | %s | %s | %s | %s |" % (datum, set_id, maskiere(modell), bild, beleg_zelle)
        # Ticket #2019: eine NEUE Einzeldatei mit Tabellenkopf + dieser Zeile — keine vorhandene
        # Datei wird geaendert, zwei Zweige beruehren nie dieselbe Stelle.
        teil = _kuerzel(set_id) if _ist_set_id(set_id) else "ohne-ticket"
        return schreibe_einzel("ausfall", teil, tabellenkopf(zeilen) + [neu])

    if klasse == "Limit" and not str(konto or "").strip():
        print("[befunde] WARNUNG: Limit-Zeile ohne Konto — nicht buendelbar, "
              "wird wie bisher eingetragen.", file=sys.stderr)
        pfad = _schreibe(None)
    elif klasse == "Limit":
        import pruefer_rotation

        # Runde 3 (R3-1): Pruefen, Markieren UND Schreiben unter EINEM Schloss des
        # Kontingent-Buchs; scheitert das Schreiben, nimmt derselbe Abschnitt die
        # Marke zurueck — kein zweiter Prozess sieht eine Marke ohne Zeile.
        geschrieben, schluessel, unterdrueckt, pfad = pruefer_rotation.akte_schreibe(
            konto, fenster_ende, _schreibe, jetzt=jetzt,
            melder=lambda t: print(t, file=sys.stderr))
        if not geschrieben:
            print("Ausfall-Akte: Limit %s schon vermerkt (Schluessel %s, "
                  "unterdrueckt: %s)." % (konto, schluessel, unterdrueckt))
            return 0
        if unterdrueckt is None:
            print("[befunde] WARNUNG: Kontingent-Buch nicht schreibbar — Limit %s "
                  "wurde ohne Buendelung eingetragen." % konto, file=sys.stderr)
    else:
        pfad = _schreibe(None)
    print("[befunde] Zeile angehaengt: %s:3" % _relativ(pfad))
    return 0


def cmd_add_ausfall(args: argparse.Namespace) -> int:
    zeilen = lies(AUSFALL)
    erlaubt = set(katalog_bilder(zeilen))
    if not ist_datum(args.datum):
        raise AktenFehler("--datum %r ist kein gueltiges Kalenderdatum (JJJJ-MM-TT)" % args.datum)
    # Die Automatik kennt den Set-Namen nicht immer: ihr ausdruecklicher
    # Platzhalter darf NUR mit ihrer idempotenten auto:-Marke nachgetragen werden.
    if not _ist_set_id(args.set) and not (args.set == "set-?" and _auto_marke(args.beleg)):
        raise AktenFehler("--set %r passt nicht auf das Set-Muster" % args.set)
    if args.bild != "?" and args.bild not in erlaubt:
        raise AktenFehler(
            "--bild %r steht nicht im Katalog. Erlaubt: %s, oder '?' fuer 'noch nicht eingeordnet'. "
            "Ein neues Bild wird im Katalog-Abschnitt der Akte definiert, nicht hier erfunden."
            % (args.bild, ", ".join(sorted(erlaubt)))
        )
    if not args.grund.strip():
        raise AktenFehler("--grund ist leer — der Ausfallgrund gehoert woertlich in die Zeile.")

    # Rueckkehr einer geloesten Ursache oeffnet sie wieder (Wurzel-Fix Blocker 1): eine neue
    # Reihen-Zeile fuer ein geloestes Fehlerbild BEWEIST, dass die Ursache zurueck ist (Weiche 2).
    # Seit Ticket #2019 aendert das KEINE vorhandene Datei: die neue Einzeldatei-Zeile mit
    # Datum >= Marker-Datum macht das Bild in `geloest_aktuell` wieder offen, der Marker in der
    # Hauptdatei bleibt unberuehrt (das naechste `loesen` ersetzt ihn).
    geloest, _ = geloest_aktuell(zeilen)
    if args.bild in geloest:
        if nach_loesung(_loesung_stempel(zeilen).get(args.bild), geloest[args.bild][0], None, args.datum):
            print("[befunde] Fehlerbild %s wieder geoeffnet — neue Zeile nach Loesung." % args.bild)
        else:
            print("[befunde] Fehlerbild %s bleibt geloest — die Zeile datiert vor der Loesung, "
                  "archiv --geloest nimmt sie mit." % args.bild)

    return fuege_ausfall(args.datum, args.set, args.modell, args.bild, args.grund, args.beleg or "")


def cmd_add_belegfall(args: argparse.Namespace) -> int:
    zeilen = lies(FEHLERBILDER)
    bauarten = katalog_bauarten(zeilen)
    if args.bauart not in bauarten:
        raise AktenFehler(
            "--bauart %r gibt es nicht. Vorhanden: %s. Eine neue Bauart bekommt einen "
            "eigenen Abschnitt in der Akte — sie entsteht nicht hier." % (args.bauart, ", ".join(bauarten))
        )
    if not FUNDSTELLE.search(args.fundstelle):
        raise AktenFehler(
            "--fundstelle %r enthaelt kein 'datei:zeile'. Ein Belegfall ohne Fundstelle "
            "ist kein Belegfall (Akten-Regel)." % args.fundstelle
        )
    if not ist_datum(args.datum):
        raise AktenFehler("--datum %r ist kein gueltiges Kalenderdatum (JJJJ-MM-TT)" % args.datum)

    treffer = [i for i, z in enumerate(zeilen) if (m := BAUART_DEF.match(z)) and m.group(1) == args.bauart]
    if len(treffer) > 1:
        # Sonst landet der Eintrag still im ERSTEN Abschnitt — falscher Ort, keine
        # Meldung. Gefunden vom Audit-Tor, Runde 1.
        raise AktenFehler(
            "Bauart-Nummer %r kommt %d mal vor (Zeilen %s). Es ist nicht entscheidbar, "
            "wohin der Belegfall gehoert — erst die Dublette in der Akte aufloesen."
            % (args.bauart, len(treffer), ", ".join(str(i + 1) for i in treffer))
        )
    # Nummer: Faelle der Bauart in der Hauptdatei + in den Einzeldateien + 1. Zwei parallele
    # Zweige koennen dieselbe Nummer vergeben (verschiedene Dateien, kein Konflikt).
    nummer = sum(len(fs) for nr, fs in belegfaelle_je_bauart(FEHLERBILDER) if nr == args.bauart) + 1

    einschub = ["**Belegfall %d — `%s`, %s (%s):** %s" % (nummer, args.fundstelle, args.datum, args.set, args.was.strip())]
    if args.griff:
        einschub.append("*Richtiger Griff:* %s" % args.griff.strip())
    teil = "b%s-%s" % (args.bauart, _kuerzel(args.set) if _ist_set_id(args.set) else "ohne-ticket")
    pfad = schreibe_einzel("fehlerbilder", teil, ["**Bauart:** %s" % args.bauart, ""] + einschub)
    print("[befunde] Belegfall %d unter Bauart %s eingetragen (%s:3)"
          % (nummer, args.bauart, _relativ(pfad)))
    return 0


# --- suche ------------------------------------------------------------------


def cmd_suche(args: argparse.Namespace) -> int:
    muster = re.compile(re.escape(args.text), re.IGNORECASE)
    treffer = 0
    dateien: list[Path] = []
    for art in ZAEHL_AKTEN:
        dateien += [haupt_pfad(art)] + einzel_dateien(art)
    dateien.append(AUSFALL_ARCHIV)
    for pfad in dateien:
        if not pfad.exists():
            continue
        for nr, z in enumerate(pfad.read_text(encoding="utf-8").split("\n"), start=1):
            if muster.search(z):
                treffer += 1
                if treffer <= args.max_treffer:
                    text = z.strip()
                    if len(text) > args.breite:
                        # Sichtbar kuerzen: eine stille Kuerzung waere eine stille
                        # Grenze (Audit-Tor R2). Die volle Zeile steht in der Akte.
                        text = text[: args.breite] + " […%d Zeichen gekuerzt, Zeile %d]" % (len(text) - args.breite, nr)
                    print("%s:%d  %s" % (_relativ(pfad), nr, text))
    if treffer > args.max_treffer:
        print("… %d weitere Treffer (--max-treffer erhoehen)" % (treffer - args.max_treffer))
    if not treffer:
        print("[befunde] kein Treffer fuer %r — in allen Akten und im Archiv gesucht." % args.text)
    return 0


# --- loesen -----------------------------------------------------------------


def cmd_loesen(args: argparse.Namespace) -> int:
    """Markiert ein Fehlerbild belegt als geloest — nie von Hand, nur uebers Werkzeug."""
    zeilen = lies(AUSFALL)
    erlaubt = set(katalog_bilder(zeilen))
    if args.bild not in erlaubt:
        raise AktenFehler(
            "--bild %r steht nicht im Katalog. Erlaubt: %s. Ein Fehlerbild wird im "
            "Katalog-Abschnitt definiert, nicht hier erfunden."
            % (args.bild, ", ".join(sorted(erlaubt)))
        )
    if not ist_datum(args.datum):
        raise AktenFehler("--datum %r ist kein gueltiges Kalenderdatum (JJJJ-MM-TT)" % args.datum)
    if not args.fundstelle and not args.commit:
        raise AktenFehler(
            "Beleg fehlt: --fundstelle datei:zeile ODER --commit <hash>. Ohne Beleg wird "
            "nicht als geloest markiert (existiert das Problem noch, wird nicht geloest)."
        )
    if not args.was.strip():
        raise AktenFehler("--was ist leer — ein Satz, warum belegt behoben, gehoert in den Marker.")
    _, wieder = geloest_aktuell(zeilen)
    if _hat_geloest_marker(zeilen, args.bild) and args.bild not in wieder:
        raise AktenFehler(
            "Fehlerbild %s ist bereits als geloest markiert — keine stille Dublette." % args.bild
        )
    if args.bild in wieder:
        # Der alte Marker gilt nicht mehr (neue Zeile nach der Loesung); der neue ersetzt ihn.
        _entferne_geloest_marker(zeilen, args.bild)

    if args.commit:
        beleg = "commit `%s`" % args.commit.strip().strip("`")
    else:
        beleg = "`%s`" % args.fundstelle.strip().strip("`")
    # Beleg gegen die GEMEINSAME Pruefung — end-begrenzt, kein Anhaengsel (Muell hinter
    # der Zeilennummer / dem Hash). Damit schreibt `loesen` NIE einen Marker, den der
    # Waechter/Auswerter spaeter verwerfen wuerde (die drei Audit-Runden).
    if not _beleg_gueltig(beleg):
        raise AktenFehler(
            "Beleg ungueltig: --fundstelle muss 'datei:zeile' ohne Anhaengsel sein, --commit ein "
            "reiner Hash (7–40 Hex-Zeichen). Erhalten: %r." % (args.commit or args.fundstelle)
        )
    jetzt = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    marker = "> **Gelöst %s** — %s @%s · %s · %s" % (args.bild, args.datum, jetzt, beleg, args.was.strip())
    # Schluss-Invariante: der erzeugte Marker MUSS die gemeinsame Gueltigkeit bestehen —
    # dieselbe Wahrheit wie Auswerter und Waechter. Faellt er durch, ist es ein interner Fehler.
    p_marker = _parse_geloest(marker)
    if p_marker is None or not _geloest_gueltig(*p_marker, erlaubt):
        raise AktenFehler("Interner Fehler: erzeugter Gelöst-Marker %r besteht die Gueltigkeitspruefung nicht." % marker)

    # Direkt nach dem Fettdruck-Absatz des Buchstabens einfuegen (Ende = naechste Leerzeile
    # oder naechste Bild-Definition / Abschnitts-Grenze).
    start, ende = abschnitt(zeilen, KATALOG_UEBERSCHRIFT)
    def_idx = next((i for i in range(start, ende) if (m := BILD_DEF.match(zeilen[i])) and m.group(1) == args.bild), None)
    if def_idx is None:  # pragma: no cover — durch erlaubt-Pruefung ausgeschlossen
        raise AktenFehler("Fettdruck-Absatz fuer Fehlerbild %s nicht gefunden." % args.bild)
    p = def_idx + 1
    while p < ende and zeilen[p].strip() and not BILD_DEF.match(zeilen[p]):
        p += 1
    zeilen.insert(p, marker)
    AUSFALL.write_text("\n".join(zeilen), encoding="utf-8", newline="\n")
    print("[befunde] Fehlerbild %s als geloest markiert (%s:%d). 'archiv --geloest' verschiebt seine Zeilen."
          % (args.bild, _relativ(AUSFALL), p + 1))
    return 0


# --- archiv -----------------------------------------------------------------

ARCHIV_KOPF = [
    "# ARCHIV — Pruefer-Ausfaelle",
    "",
    "> Zeilen belegt-geloester Fehlerbilder aus [`MEMO_Pruefer-Ausfaelle.md`](MEMO_Pruefer-Ausfaelle.md).",
    "> Verschoben von `scripts/befunde.py archiv --geloest`. Die Bild-Definitionen (inkl.",
    "> Gelöst-Vermerk) stehen in der Haupt-Akte.",
    "> `befunde.py suche` durchsucht diese Datei mit.",
]
ARCHIV_TABELLENKOPF = [
    "| Datum | Set | Modell | Bild | Ausfallgrund woertlich / Beleg |",
    "|---|---|---|---|---|",
]
ARCHIV_ZEILE = re.compile(r"^\|\s*\d{4}-\d{2}-\d{2}")


def _archiv_schreiben(neue_zeilen: list[str], neue_nachweise: dict[str, str]) -> None:
    """Baut das Archiv-Doc deterministisch neu: Kopf · Nachweis-Block · Tabelle.

    Vollrekonstruktion statt blindem Anhaengen — sonst reisst ein zweiter Lauf die
    Tabelle auseinander (Audit-Tor R2) und die selbst-dokumentierenden Nachweis-Zeilen
    (R4-2) wuerden zwischen die Datenzeilen geraten. `archiv` ist der einzige Schreiber
    dieser Datei, darum ist Vollrekonstruktion sicher: sie erhaelt Bestandszeilen +
    Bestandsnachweise und ordnet sie fest an (Tabelle bleibt der letzte Block)."""
    alt = AUSFALL_ARCHIV.read_text(encoding="utf-8").split("\n") if AUSFALL_ARCHIV.exists() else []
    zeilen = [z for z in alt if ARCHIV_ZEILE.match(z)]
    nachweise: dict[str, str] = {}
    for z in alt:
        m = GELOEST_MARKER.match(z)
        if m:
            nachweise[m.group(1)] = z.rstrip()
    zeilen += neue_zeilen
    nachweise.update(neue_nachweise)

    aus = list(ARCHIV_KOPF)
    aus.append("")
    if nachweise:
        aus.append("> **Belegt-geloest — Nachweis je Fehlerbild:**")
        aus += [nachweise[b] for b in sorted(nachweise)]
        aus.append("")
    aus += ARCHIV_TABELLENKOPF
    aus += zeilen
    AUSFALL_ARCHIV.write_text("\n".join(aus).rstrip() + "\n", encoding="utf-8", newline="\n")


def cmd_archiv(args: argparse.Namespace) -> int:
    zeilen = lies(AUSFALL)
    geloest, _ = geloest_aktuell(zeilen)
    # Reine Buchstaben-Zugehoerigkeit — KEIN Datum, KEIN Zeilenzaehler (Weiche 2). Gilt fuer
    # Hauptdatei UND Einzeldateien; eine Einzeldatei-Zeile ab Marker-Datum hat das Bild schon
    # wieder geoeffnet (`geloest_aktuell`) und wandert nicht.
    umzug = [(datei, nr, z) for datei, nr, z in ausfall_reihe() if bild_kern(zellen(z)[3]) in geloest]
    grund = "belegt-geloeste Fehlerbilder: %s" % (", ".join(sorted(geloest)) if geloest else "keine")
    if not umzug:
        print("[befunde] archiv: nichts zu verschieben (%s)." % grund)
        return 0

    proz: collections.Counter[str] = collections.Counter(bild_kern(zellen(z)[3]) for _, _, z in umzug)
    if args.dry_run:
        print("[befunde] archiv (Probelauf): %d Zeile(n) wuerden wandern — %s." % (len(umzug), grund))
        for b in sorted(proz):
            datum, rest = geloest[b]
            print("   · %s: %d Zeile(n) · Beleg %s · %s" % (b, proz[b], datum, rest))
        return 0

    # R4-2: der Loesungs-Nachweis wandert selbst-dokumentierend mit ins Archiv, damit der
    # Archiv-Eintrag "warum wurden diese Zeilen archiviert" traegt — auch wenn eine spaetere
    # Rueckkehr das Bild wieder oeffnet.
    nachweise = {b: "> **Gelöst %s** — %s · %s" % (b, geloest[b][0], geloest[b][1]) for b in proz}
    _archiv_schreiben([z for _, _, z in umzug], nachweise)

    weg_haupt = {nr for datei, nr, _ in umzug if datei == AUSFALL}
    AUSFALL.write_text("\n".join(z for i, z in enumerate(zeilen, start=1) if i not in weg_haupt),
                       encoding="utf-8", newline="\n")
    for datei in sorted({d for d, _, _ in umzug if d != AUSFALL}):
        weg = {nr for d, nr, _ in umzug if d == datei}
        rest = [z for i, z in enumerate(lies(datei), start=1) if i not in weg]
        if any(z.startswith("|") for z in rest[2:]) or sum(1 for z in rest if z.startswith("|")) > 2:
            datei.write_text("\n".join(rest), encoding="utf-8", newline="\n")
        else:
            datei.unlink()  # Einzeldatei ohne Datenzeile: ihr Inhalt steht jetzt im Archiv
    print("[befunde] archiv: %d Zeile(n) nach %s verschoben (%s)."
          % (len(umzug), AUSFALL_ARCHIV.name, grund))
    return 0


# --- CLI --------------------------------------------------------------------


def baue_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="befunde", description=__doc__.split("\n")[0])
    p.add_argument("--akten-baum", type=Path, default=None,
                   help="Akten im Papier-Ordner dieses ausdruecklichen Baums verwenden.")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="Form aller Akten pruefen (Exit 0/2/3).")
    c.add_argument("--max-hinweise", type=int, default=15, help="Bestandshinweise anzeigen (Default 15).")
    c.set_defaults(fn=cmd_check)

    zl = sub.add_parser("zaehlen", help="Zaehlt Hauptdatei + Einzeldateien (lesend; nichts wird gespeichert).")
    zl.add_argument("--akte", choices=ZAEHL_AKTEN, default=None, help="Nur diese Akte (Vorgabe: alle fuenf).")
    zl.set_defaults(fn=cmd_zaehlen)

    zg = sub.add_parser("zeigen", help="Eine Akte als EIN Text: Hauptdatei, dann alle Einzeldateien in "
                                       "zeitlicher Reihenfolge (lesend).")
    zg.add_argument("--akte", choices=ZAEHL_AKTEN, required=True)
    zg.set_defaults(fn=cmd_zeigen)

    a = sub.add_parser("add-ausfall", help="Eine Zeile an die Ausfall-Reihe anhaengen.")
    a.add_argument("--datum", required=True)
    a.add_argument("--set", required=True)
    a.add_argument("--modell", required=True)
    a.add_argument("--bild", required=True, help="Katalog-Buchstabe oder '?' (noch nicht eingeordnet).")
    a.add_argument("--grund", required=True, help="Ausfallgrund WOERTLICH.")
    a.add_argument("--beleg", default="", help="Zusatzbeleg, z.B. Lauf-Datei.")
    a.set_defaults(fn=cmd_add_ausfall)

    b = sub.add_parser("add-belegfall", help="Einen Belegfall unter eine bestehende Bauart eintragen.")
    b.add_argument("--bauart", required=True)
    b.add_argument("--datum", required=True)
    b.add_argument("--set", required=True)
    b.add_argument("--fundstelle", required=True, help="datei:zeile — Pflicht.")
    b.add_argument("--was", required=True, help="Was war falsch, ein Satz.")
    b.add_argument("--griff", default="", help="Der richtige Handgriff, falls bekannt.")
    b.set_defaults(fn=cmd_add_belegfall)

    ab = sub.add_parser("add-befund", help="Einen Befund in die Graph-, Ticket-Weg- oder Fremdrepo-Akte eintragen "
                                           "(Kennung vergibt das Werkzeug).")
    ab.add_argument("--akte", choices=sorted(ABSCHNITTS_AKTEN), default="graph",
                    help="graph (Vorgabe), ticketweg oder fremdrepo (beide ohne Sperrpruefung).")
    ab.add_argument("--datum", required=True)
    ab.add_argument("--set", required=True)
    ab.add_argument("--welle", required=True)
    ab.add_argument("--typ", required=True, help="Buchstabe aus dem Register der gewaehlten Akte.")
    ab.add_argument("--titel", required=True)
    ab.add_argument("--koerper-datei", default="",
                    help="Datei mit je einer Zeile '**Befund (Technik):** …' und '**Befund (Laie):** …'.")
    ab.add_argument("--reibung", default="", help="Nur Typ R: eine Zeile statt Technik/Laie.")
    ab.set_defaults(fn=cmd_add_befund)

    lb = sub.add_parser("loesen-befund", help="Einen Befund der Graph-, Ticket-Weg- oder Fremdrepo-Akte belegt als "
                                              "geloest markieren (nie von Hand).")
    lb.add_argument("--akte", choices=sorted(ABSCHNITTS_AKTEN), default="graph",
                    help="graph (Vorgabe), ticketweg oder fremdrepo (beide ohne Sperrpruefung).")
    lb.add_argument("--befund", required=True, help="Kennung, z. B. 12 oder 48-r8.")
    lb.add_argument("--datum", required=True)
    lb.add_argument("--fundstelle", default="", help="datei:zeile des Fixes (Beleg-Variante A).")
    lb.add_argument("--commit", default="", help="Commit-Hash des Fixes (Beleg-Variante B).")
    lb.add_argument("--was", required=True, help="Ein Satz: warum belegt behoben.")
    lb.add_argument("--teil", type=int, default=None,
                    help="Nur Teil <n> eines mehrteiligen Befunds vermerken (Zusatz, macht den Befund "
                         "nicht zu 'geloest'; mehrere Teile moeglich, derselbe Teil nur einmal).")
    lb.set_defaults(fn=cmd_loesen_befund)

    su = sub.add_parser("suche", help="'Kommt das schon vor?' — Akten + Archiv.")
    su.add_argument("text")
    su.add_argument("--max-treffer", type=int, default=40)
    su.add_argument("--breite", type=int, default=200, help="Zeichen je Trefferzeile; Kuerzung wird angezeigt.")
    su.set_defaults(fn=cmd_suche)

    lo = sub.add_parser("loesen", help="Ein Fehlerbild belegt als geloest markieren (nie von Hand).")
    lo.add_argument("--bild", required=True, help="Katalog-Buchstabe des geloesten Fehlerbilds.")
    lo.add_argument("--datum", required=True)
    lo.add_argument("--fundstelle", default="", help="datei:zeile des Fixes (Beleg-Variante A).")
    lo.add_argument("--commit", default="", help="Commit-Hash des Fixes (Beleg-Variante B).")
    lo.add_argument("--was", required=True, help="Ein Satz: warum belegt behoben.")
    lo.set_defaults(fn=cmd_loesen)

    ar = sub.add_parser("archiv", help="Reihen-Zeilen belegt-geloester Fehlerbilder ins Archiv-Doc verschieben.")
    # Einziger Selektor: der belegte Loesungs-Status (Weiche 2). Die frueheren Zeit-/Zeilen-
    # Schnitte `--behalte`/`--vor` sind als Wurzel-Fix entfernt — sie erlaubten, ungeloeste
    # Zeilen zu archivieren, genau was Weiche 2 verbietet.
    ar.add_argument("--geloest", action="store_true", required=True,
                    help="Alle Reihen-Zeilen belegt-geloester Fehlerbilder wandern (erforderliche Aktion).")
    ar.add_argument("--dry-run", action="store_true")
    ar.set_defaults(fn=cmd_archiv)

    w = sub.add_parser("wiederkehr",
                       help="Monats-Zaehlung: Belegfall nach dem Katalogisierungs-Tag seiner Bauart (lesend).")
    w.add_argument("--akte", default=None, help="Pfad zur Bauart-Akte (Default: die Standard-Akte).")
    w.set_defaults(fn=cmd_wiederkehr)

    k = sub.add_parser("bauarten",
                       help="Kurzliste der bekannten Bauarten (Nr · Titel) aus den Ueberschriften der Akte (lesend).")
    k.add_argument("--akte", default=None, help="Pfad zur Bauart-Akte (Default: die Standard-Akte).")
    k.set_defaults(fn=cmd_bauarten)

    e = sub.add_parser("einordnen", help="Genau eine offene Reihen-Zeile einem Katalog-Buchstaben zuordnen.")
    e.add_argument("--set-id", required=True)
    e.add_argument("--zeile", required=True, type=int, help="1-basierte Zeilennummer in der Datei.")
    e.add_argument("--datei", default=None,
                   help="Einzeldatei der Ausfall-Akte, in der die Zeile steht (Pfad wie `offene-fragezeichen` "
                        "ihn zeigt); ohne Angabe: die Hauptdatei.")
    e.add_argument("--bild", required=True)
    e.add_argument("--datum", required=True, help="Gegenprobe: Datum der Zeile.")
    e.add_argument("--modell", required=True, help="Gegenprobe: Modell der Zeile, ohne Markdown-Backticks.")
    e.add_argument("--vermerk", default=None,
                   help="Optional: Text, der als ` · <Text>` an die Beleg-Zelle haengt (z. B. "
                        "`Einordnung: W-FIX-6 klasse`); kein `|`, kein Zeilenumbruch, hoechstens 80 Zeichen.")
    e.add_argument("--dry-run", action="store_true")
    e.set_defaults(fn=cmd_einordnen)

    o = sub.add_parser("offene-fragezeichen", help="Offene Bilder eines Sets zaehlen (lesend, erste 15 Zeilen).")
    o.add_argument("--set-id", required=True)
    o.set_defaults(fn=cmd_offene_fragezeichen)

    return p


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    args = baue_parser().parse_args(argv)
    try:
        with akten_ort(args.akten_baum):
            return args.fn(args)
    except wurzeln.WurzelFehler as e:
        print("[befunde] ABBRUCH: %s" % e, file=sys.stderr)
        return 3
    except AktenFehler as e:
        print("[befunde] ABBRUCH: %s" % e, file=sys.stderr)
        return 3
    except OSError as e:
        print("[befunde] ABBRUCH: Akten-IO fehlgeschlagen: %s" % e, file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
