#!/usr/bin/env python3
"""Gegenprobe vor dem Angebot "schließen" (SYS-ANGEBOT-03, Ticket #2097, E1).

`gegenprobe(ticket, heute)` -> `(urteil, kennung, beleg)`:
  ticket  Dict in der Form von `gh issue view <nr> --json title,body,comments,labels,state`
  heute   `datetime.date` (None = `date.today()`), nur fuer das Datum im Traeger-Kommentar (R3)
  urteil  "durch" | "gesperrt"; kennung "" bei durch, sonst S1..S5 (gleiche Namen wie die Pruefliste der
          Worker-Gegenprobe, `worker_vorschlaege._SCHLIESSEN_*`: S1 Teil-Landung, S2 offener Hans-Entscheid,
          S3 "Als Naechstes"/"Offen" mit Inhalt, S4 offene Messung/Termin/ruht, S5 Abschluss-Stand fehlt)
  beleg   kurzer Satz, warum (Lesehilfe fuer das Protokoll)

Kein gh, kein Modell, kein Schreiben. Nur bei Prüftermin-Markern liest die Gegenprobe
Plan, Zeitplan und Tafel (SYS-PRUEFTERMIN-01); Lesefehler sperren S4 laut. Ein unlesbares Ticket (kein Objekt, `comments` fehlt oder
ist keine Liste, ein Kommentar ohne Text) endet als ValueError - der Aufrufer macht daraus einen Lesefehler,
kein stilles "durch". Fail-closed: im Zweifel "gesperrt"; falsches Schweigen kostet Hans einen Tipp (`lage`),
ein falsches Angebot seine Pruefzeit. Regeln in dieser Reihenfolge, erste Sperre gewinnt (Plan Ebene B):
  R0 Material      Maschinenzeilen (LANDE-TELEMETRIE, Graph-Lauf, Wiederaufnahme bestaetigt) zaehlen nicht
  R1 (S5, S2)      Traeger = letzter inhaltlicher Kommentar; er muss mit `## Stand` oder `## Entscheid` beginnen
  R2 (S2, S3, S4)  Wartet-Zeile ausser "Nichts", Offen-Abschnitte, "Als Naechstes" ausser enger Abschluss-Form
  R2b (S1)         jede Etappen-Kennung im Fliesstext muss als erledigt ausgewiesen sein
  R3 (S4)          Messung offen / ruht / Ablese-Termin / Datum nach heute im Traeger
  R4 (S2)          "bleibt offen" im Traeger, oder Hans-Entscheid "bleibt offen" ohne spaeteren Aufhebungs-Entscheid

Auto-Stand (#5107): `nachzug.py` schreibt bei FERTIG einen `## Stand ... fertig gemeldet`-Kommentar mit der Zeile
`Quelle: FERTIG-Meldung (nachzug)`. Er ist Traeger (R0-R4 wie oben auf seinem Text), ueberdeckt aber nichts:
  Anker   letzter Hand-Traeger (`## Stand`/`## Entscheid`) vor dem Auto-Stand, sonst Ticket-Beginn (keine Anker-Probe);
          sperrt der Anker (S1/S3/S4/S5), sperrt der Auto-Stand ebenso, ausser `Geklaert: <Anker-URL> · <Satz>`; S2 nie
          (`Erledigt: <k>` aus einem spaeteren Kommentar hebt die S2 der Wartet-Zeile des Grundes k auf und - wenn
          der Anker genau diesen einen benannten Grund traegt - die `Stopp (<Ziffern>)`-Koepfe desselben Kommentars;
          entfernt werden NUR diese Marken (`Wartet auf Hans: [k]`-Praefix, `Stopp (4)+(5)`-Kopf nur in der echten
          Ziffern-Form - jede andere Klammer ist Text und bleibt), der Rest-Text geht als eigener synthetischer
          Hand-Stand durch dieselbe volle Hand-Stand-Pruefung wie ein Hand-Traeger auf main (Sperrwoerter, R2/R2b,
          R3, R4; `Offen:` mitten in einer Zeile sperrt dort wie auf main nicht); ohne Auto-Stand urteilt ein
          Hand-Stand wie auf main).
  Luecke  alle inhaltlichen Kommentare nach dem Anker: ohne `Geklaert:` zaehlen nur feste Formen, und nur wenn der
          GANZE Kommentar die Form ist (PRAXIS-LAUF GRUEN, Halt-Protokoll aus, Halt-Protokoll semi nur mit Abhaken
          desselben Tickets, Halt-Abhaken des eigenen Tickets, Pruef-Stufe); `Geklaert: <URL> · <Satz mit
          GitHub-Beleg-Link>` klaert einen Luecken-Kommentar; ein `Erledigt:` klaert benannte Gruende nur, wenn der
          ganze Kommentar ein benannter Grund ist und der nach Entfernen der Marken bleibende Rest-Text (gleiche
          Marken-Entfernung, gleicher synthetischer Hand-Stand) keinen Sperrtreffer traegt; `Halt-Protokoll ... semi`
          loest nie `Geklaert:` (nur Abhaken; am Kopf
          erkannt, auch mit Zusatztext - Zusatztext laesst die Abhaken-Pflicht nicht entfallen);
          sonst S5 "ungeklaert". `PRAXIS-LAUF GRUEN` ist nirgends Traeger.
Fail-closed: jede Unklarheit sperrt; der Inhalt eines Geklaert-Satzes bleibt Erklaerung der Sitzung (wie ein Hand-Stand).
"""
import datetime
import re
import sys

from absender_vormerkung import marke_abtrennen
from wartet_marke import (ORT_ABSCHNITT, bilanz_abtrennen, grund_kennungen, ist_auto_stand, offene_gruende,
                          _neuer_freier_stand, wartet_zeile, widerspruch)

URTEIL_DURCH, URTEIL_GESPERRT = "durch", "gesperrt"
# Beleg-Auszug bei fehlendem Stand/Entscheid: 60 Zeichen | Quelle: Bauch, reine Lesehilfe im Beleg |
# Folge: laengerer Text ist abgeschnitten, das Urteil bleibt unberuehrt.
KOPF_BELEG_MAX = 60
KENNUNGEN = ("S1", "S2", "S3", "S4", "S5")

# R0: Zeilenanfaenge, die kein inhaltlicher Kommentar sind. Quelle: ticket_sitzung.py (LANDE-TELEMETRIE),
# graph_starter.py (Graph-Lauf), pruef_zeilen.py (KS-PRUEFUNG, #3187), Mini-Notiz "Wiederaufnahme bestaetigt"
# (gesehen in #495/#1966, nicht skriptseitig erzeugt). Folge einer unbekannten Maschinenzeile: sie zaehlt als
# inhaltlich und sperrt (S5).
MASCHINEN_ANFAENGE = ("LANDE-TELEMETRIE", "Graph-Lauf", "KS-PRUEFUNG ", "Wiederaufnahme bestätigt",
                     "Zustand: BAUPLAN_", "KS-PRUEFWEG ", "ABNAHME COCKPIT ")

_TRAEGER_KOPF = re.compile(r"^##\s+(Stand|Entscheid)\b")
_ENTSCHEID_KOPF = re.compile(r"^##\s+Entscheid\b")
_BLEIBT_OFFEN = re.compile(r"\bbleib(?:t|e)\s+offen\b", re.IGNORECASE)
_HANS_FRAGE = re.compile(r"\bHans\b.{0,40}\bentscheid|\bentscheid\w*\s+Hans\b|\bWartet auf Hans\b|\bbleib(?:t|e)\s+offen\b",
                         re.IGNORECASE)
# Aufhebung eines Hans-"bleibt offen" (R4), POSITIV und eng: nur ein Satz, der GANZ einer dieser Formen entspricht
# (nach Abzug des Labels `Wortlaut:`), hebt auf; jeder andere Satz (Bedingung, Verneinung, Zusatz) hebt nicht auf.
# Formen: "[Ticket|#n] [kann|darf|soll] [jetzt] schließen|geschlossen werden" und "["bleibt offen"] [ist] aufgehoben".
_AUFHEBUNG_FORMEN = [re.compile(p, re.IGNORECASE) for p in (
    r"(?:Ticket |#?\d+ )?(?:(?:kann|darf|soll) )?(?:jetzt )?(?:geschlossen werden|schließen|schliessen)",
    r"(?:[„\"“]?bleibt offen[“\"”]? )?(?:ist )?aufgehoben",
)]
# `?` trennt NICHT: ein Fragesatz bleibt samt Fragezeichen stehen und passt so auf keine Aufhebungs-Form (hebt nie auf).
_SATZ = re.compile(r"[.;!\n]")
_WARTET_KOPF = re.compile(r"^\s*[*_]*Wartet auf Hans", re.IGNORECASE)
_LABEL_WORTLAUT = re.compile(r"^\s*Wortlaut\s*:\s*", re.IGNORECASE)


def _saetze(text):
    return [_LABEL_WORTLAUT.sub("", x).strip(" \t*_„\"“”") for x in _SATZ.split(text)]


def _ist_aufhebung(satz):
    return bool(satz) and any(f.fullmatch(satz) for f in _AUFHEBUNG_FORMEN)


def _aufhebungs_text(text):
    """Der Wortlaut des Entscheids: die `Wortlaut:`-Zeile samt Folgezeilen bis zum naechsten bekannten Stand-Feldkopf;
    ohne solche Zeile der Text ohne Kopfzeile (`##`) und ohne die Zeile `Wartet auf Hans:`."""
    zeilen = text.split("\n")
    start = next((i for i, z in enumerate(zeilen) if _LABEL_WORTLAUT.match(z)), None)
    if start is not None:
        rest = []
        for z in zeilen[start + 1:]:
            if z.lstrip().startswith("#") or _STAND_FELDER.match(z):
                break
            rest.append(z)
        return "\n".join([zeilen[start]] + rest)
    return "\n".join(z for z in zeilen if not z.lstrip().startswith("#") and not _WARTET_KOPF.match(z))


def _hebt_auf(text):
    """Nur wenn der Wortlaut GANZ aus genau einem Satz besteht und dieser eine Aufhebungs-Form ist (kein weiterer
    Satz, kein Zusatz wie "Aber erst nach Freigabe")."""
    saetze = [x for x in _saetze(_aufhebungs_text(text)) if x]
    return len(saetze) == 1 and _ist_aufhebung(saetze[0])


def _bleibt_offen(text):
    """"bleibt offen" in einem Satz, der nicht selbst die enge Aufhebungs-Form ist."""
    return any(_BLEIBT_OFFEN.search(satz) and not _ist_aufhebung(satz) for satz in _saetze(text))

# Abschnitte, die Offenes tragen (R2): `Offen:` u. a. stammen aus worker_vorschlaege.py:90-102, die Namen
# "Offene Punkte/Noch offen/Offene Fragen" und "Naechster Schritt(e)" sind ein Zusatz (Quelle: Bauch,
# Konsequenz: mehr Sperren, kein falsches Angebot).
_OFFEN_NAMEN = ("Offene Punkte", "Offene Fragen", "Offene Frage", "Noch offen", "Offen")
_NAECHSTES_NAMEN = ("Als Nächstes", "Nächste Schritte", "Nächster Schritt")


def _kopf_muster(namen):
    """Abschnitts-Kopf: `Name: Inhalt` (auch fett) oder Ueberschrift `## Name`; Gruppe 1 = Name, 2 = Inhalt derselben Zeile."""
    n = "|".join(re.escape(x) for x in namen)
    return re.compile(r"^\s*(?:#{1,6}\s*)?[*_]*(%s)[*_]*\s*:[*_]*\s*(.*?)\s*$|^\s*(?:#{1,6}\s*[*_]*|[*_]+)(%s)[*_]*\s*()$"
                      % (n, n), re.IGNORECASE)


_OFFEN_ABSCHNITT, _NAECHSTES = _kopf_muster(_OFFEN_NAMEN), _kopf_muster(_NAECHSTES_NAMEN)
# Im ganzen Traeger sperren (Muster #1979: Stopp im Kopf, `Blocker:`, "sobald"): Stopp = Hans/Ablauf haelt an,
# Blocker = etwas fehlt, sobald = Bedingung steht aus. Geprueft an den gesicherten Faellen: #1966, #1972 bleiben durch.
_TRAEGER_SPERRE = re.compile(r"\bStopp\b|\bBlocker\s*:|\bsobald\b", re.IGNORECASE)
_LEER_WERTE = {"nichts", "-", "—"}

# Enge Abschluss-Formen fuer "Als Naechstes" (R2); jeder Teil muss eine Form GANZ treffen.
_ABSCHLUSS_FORMEN = [re.compile(p, re.IGNORECASE) for p in (
    r"(?:Ü|Ue)bergabe(?:\.md)? füllen",
    r"landen(?: #?\d+)?",
    r"archivieren",
    r"weg #?\d+(?: aus anderem Ordner)?",
    r"(?:Ticket )?schließen(?: und archivieren)?",
    r"(?:Hans|Mini|Planer)(?: #\d+)? entscheidet(?: den)? Abschluss",
)]
# Zusatz-Sperren in "Als Naechstes" (R2): Kennung, Bau-Verb, Messung, Termin, sobald, Warten, Datum, Klammer.
_SPERR_WORTE = re.compile(
    r"\b[EW]\d+\b|\bW-[A-Za-z]|\bbauen\b|\bbaue\b|\bimplementier\w*|\bumsetz\w*|\bnachzieh\w*|\bmessen\b|\bmessung\w*"
    r"|\bprüf\w*|\bablese\w*|\btermin\w*|\bsobald\b|\bwarten auf\b|\bwartet auf\b|\bnach Hans\b"
    r"|\d{4}-\d{2}-\d{2}|[()]", re.IGNORECASE)
# Marker sind zunaechst ebenfalls S4; nur prueftermin_marker() darf die validierte Zeile entfernen.
_MESSUNG_TERMIN = re.compile(r"\bmess\w*|\bablese\w*|\btermin\w*|Prüftermin bei Routine|\d{4}-\d{2}-\d{2}|\bruht\b|\bsobald\b", re.IGNORECASE)

# R2b: Etappen-/Wellen-Kennungen und Erledigt-Woerter.
_KENNUNG = re.compile(r"(?<![\w-])(?:W-[A-Za-z][\w-]*|[EW]\d+)(?![\w])")
_K = r"(?:W-[A-Za-z][\w-]*|[EW]\d+)"
_KLISTE = r"%s(?:\s*(?:,|/|und)\s*%s)*" % (_K, _K)
_KLAUSEL = r"%s\s+(?:gelandet|erledigt|gemergt|fertig|✅)|✅\s+%s" % (_KLISTE, _KLISTE)
_ERLEDIGT_SATZ = re.compile(r"(?:%s)(?:\s*(?:,|und|aber|sowie|während)\s*(?:%s))*" % (_KLAUSEL, _KLAUSEL), re.IGNORECASE)
_TEIL_LANDUNG = re.compile(r"Teil-Landung|\bnur ein Teil\b|\bteilweise\b", re.IGNORECASE)
_SATZ_ENDE = re.compile(r"\.(?=\s|$)|;")
_LABEL_FERTIG = re.compile(r"^\s*[*_]*(?:Fertig|Erledigt)[*_]*\s*:\s*", re.IGNORECASE)
# Pfad-Token: enthaelt einen Pfadtrenner (/ oder Backslash) oder steht in Backticks und traegt `_`, `.`, `*` oder
# einen Trenner. Ein blosser Dateiname ohne beides ("E2.md offen") ist KEIN Pfad (fail-closed).
_PFAD_TOKEN = re.compile(r"^[\w.\-*]*[/\\][\w.\-*/\\]*$")
_PFAD_BACKTICK = re.compile(r"^`[^`]*[/\\_.*][^`]*`[.,;:!?)]*$")
_NUR_KENNUNGEN = re.compile(r"^(?:W-[A-Za-z][\w-]*|[EW]\d+)(?:/(?:W-[A-Za-z][\w-]*|[EW]\d+))*$")

# R3: offene Messung im Traeger.
_MESSUNG_OFFEN = re.compile(r"Messung (?:noch )?offen|\bruht\b|Ablese-Termin|Prüftermin bei Routine", re.IGNORECASE)
# Teilwort-Treffer (ohne Wortgrenze davor): faengt "weitergemessen", "abgelesen"; "Messer" sperrt mit (fail-closed).
_MESSUNG_WORT = re.compile(r"mess|ables|abgeles", re.IGNORECASE)
_MESSUNG_ERLEDIGT = re.compile(r"Messung (?:abgeschlossen|erledigt|bestanden|abgelesen)(?: \(?[\d.,]+ ?%?\)?)?", re.IGNORECASE)
_ISO_DATUM = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


_PRUEFTERMIN_ZEILE = re.compile(r"^Prüftermin bei Routine prueftermin: (.+?) · (\d{4}-\d{2}-\d{2})$")


def _marker_jetzt():
    return datetime.datetime.now(datetime.timezone.utc)


def prueftermin_marker(traeger, nr):
    """Nur validierte Marker-ZEILEN entfernen, niemals andere Mess-/Termin-Saetze.

    Rueckgabe (Rest, Sperrgrund, freigegeben). Alle acht Nachweise stammen aus
    den echten Konsumenten; kein aktiv=true-Kurzschluss. Ohne Marker kein I/O.
    """
    zeilen = [z for z in traeger.splitlines() if z.startswith("Prüftermin bei Routine")]
    if not zeilen:
        grund = ("Prüftermin-Marker muss als eigene Zeile stehen"
                 if "Prüftermin bei Routine" in traeger else "")
        return traeger, grund, False
    import worker_prueftermin as wp
    import worker_tafel as wt
    import wurzeln
    try:
        wurzel = wp.papier_wurzel()
        lesemenge = {(wurzel / p).resolve() for p in wp.plan_dateien_lesen()}
        jetzt = _marker_jetzt()
        plan = wt.zeitplan_lesen(wurzel / "docs/worker/zeitplan.json", jetzt=jetzt)
        routine = [r for r in plan["routinen"] if r["routine"] == "prueftermin"]
        if len(routine) != 1 or routine[0].get("aktiv") is not True:
            return traeger, "Routine prueftermin nicht aktiv", False  # (5)
        for z in zeilen:
            mt = _PRUEFTERMIN_ZEILE.fullmatch(z)
            if mt is None:
                return traeger, "Prüftermin-Marker nicht lesbar", False
            pfad = (wurzel / mt.group(1).strip("`")).resolve()
            if not pfad.is_file():
                return traeger, "Plan-Pfad existiert nicht", False  # (1)
            if pfad not in lesemenge:
                return traeger, "Plan außerhalb der Lesemenge", False  # (6); vor jedem Datei-Lesen!
            datum = wp.plan_termin_lesen(pfad)
            if datum is None:
                return traeger, "Plan-Termin unlesbar", False  # (2)
            if datum != datetime.date.fromisoformat(mt.group(2)):
                return traeger, "Marker-Datum weicht vom Plan ab", False  # (3)
            if datum < wp.AB_DATUM:
                return traeger, "Termin vor Routine-Fenster", False  # (4)
            text = pfad.read_text(encoding="utf-8")
            if nr is None or wp.ticket_lesen(text, pfad) != int(nr):
                return traeger, "Plan gehört nicht nachweislich zum geprüften Ticket", False  # (7)
        lage = wt.lage_daten(plan, jetzt=jetzt)
        laeufe = [r for r in lage["routinen"] if r["routine"] == "prueftermin"]
        if not laeufe or laeufe[0]["letzter_lauf"] is None:
            return traeger, "Routine prueftermin noch nie gelaufen", False  # (8a)
        if any(z.startswith("prueftermin ·") for z in lage["ausgeblieben"]):
            return traeger, "Routine prueftermin ausgeblieben", False  # (8b)
    except (OSError, ValueError, wt.WorkerFehler, wurzeln.WurzelFehler) as exc:
        return traeger, f"Prüftermin-Nachweis nicht lesbar: {exc}", False
    return "\n".join(z for z in traeger.splitlines() if z not in zeilen), "", True


def _ohne_bilanz(body):
    """Kommentartext mit `\n`, beim Auto-Stand ohne die Bilanz (AB-1: Erzaehltes sperrt nicht)."""
    return bilanz_abtrennen(body.replace("\r\n", "\n"))[0]


def _lesen(ticket):
    """Kommentartexte alt -> neu; ValueError bei unlesbarer Form (kein stilles durch)."""
    if not isinstance(ticket, dict):
        raise ValueError("Ticket ist kein Objekt")
    kommentare = ticket.get("comments")
    if not isinstance(kommentare, list):
        raise ValueError("comments fehlt oder ist keine Liste")
    texte = []
    for k in kommentare:
        if not isinstance(k, dict) or not isinstance(k.get("body"), str):
            raise ValueError("Kommentar ohne Text")
        texte.append(_ohne_bilanz(k["body"]))
    return texte


def _inhaltlich(texte):
    return [t for t in texte if not t.lstrip().startswith(MASCHINEN_ANFAENGE)]


# --- Auto-Stand: Anker, Luecke, Geklaert (#5107) ---------------------------------------------------------------
# PRAXIS-LAUF GRUEN: Kopf wie `praxis_lauf.marke_lesen` (GRUEN, 40|64 hex, datum, art), dazu der GANZE Kommentar in
# der Schreiberform aus `praxis_lauf.py` (Kopf :560, Schrittzeile :568 mit `gruen` oder Abwahl `ABGEWAEHLT: …`
# :628/:1009, optional eine `Aufgeraeumt:`-Zeile :1047, genau eine `Gesamtdauer:`-Zeile am Ende :572; die
# Sitzungs-Endmarke trennt `_form_text` ueber `absender_vormerkung.marke_abtrennen` ab); nirgends Traeger.
# Quelle der Form: Live-Befund #5107 (`_runtime/5107/praxis_body.txt`); jede andere Zeile bleibt offen (fail-closed).
# art: `\S+` statt (code|papier) | Quelle: nachzug-Test schreibt art=pytest; die Marke selbst prueft praxis_lauf |
# Folge: eine unbekannte art wird nicht weicher gelesen, nur die Form der Zeile zaehlt (GRUEN oeffnet nichts).
_PRAXIS_GRUEN = re.compile(r"PRAXIS-LAUF GRUEN commit=(?:[0-9a-f]{40}|[0-9a-f]{64}) datum=\d{4}-\d{2}-\d{2} art=\S+")
# #5871: `gruen` darf leere/gestoerte Konten in der festen Form von `praxis_lauf.py` nennen.
_PRAXIS_KONTO = r"[a-z][a-z0-9_-]{0,30}"
_PRAXIS_LEER = (_PRAXIS_KONTO + r" \(frei (?:unbekannt|\d{4}-\d{2}-\d{2} \d{2}:\d{2}|"
                r"(?:[A-Z][a-z]{2} \d{1,2}(?:, \d{4})?, )?\d{1,2}(?::\d{2})?(?:am|pm)"
                r"(?: [A-Za-z_]{1,20}/[A-Za-z_]{1,20})?)\)")
_PRAXIS_SCHRITT = re.compile(
    r"- [A-Za-z0-9_.-]+ · exit -?\d+ · \d+\.\d{3} s · (?:gruen"
    rf"(?: · Konto leer: {_PRAXIS_LEER}(?:, {_PRAXIS_LEER})*)?"
    rf"(?: · Anbieter gestoert: {_PRAXIS_KONTO}(?:, {_PRAXIS_KONTO})*)?"
    r"|gruen · Hinweis: Füllstand offen im Prüf-Kommentar [0-9]+(?:, [0-9]+)*"
    r"|ABGEWAEHLT: \S.*)")
_PRAXIS_AUFGERAEUMT = re.compile(r"Aufgeraeumt: [^\n;]+ in \d+\.\d s; Logs bleiben: \S.*")
_PRAXIS_DAUER = re.compile(r"Gesamtdauer: \d+\.\d{3} s")
# Kopien von halte_tafel._KOPF_PROTOKOLL/_KOPF_ABHAKEN (Vertragstest test_5107_t15; halte_tafel wird nicht importiert).
_KOPF_PROTOKOLL = re.compile(r"^## Halt-Protokoll (\d{4}-\d{2}-\d{2}) \(ticket-(\d+)\) — (\S+) · (semi|aus)\s*$")
_KOPF_ABHAKEN = re.compile(r"^## Halt-Abhaken \d{4}-\d{2}-\d{2} \(ticket-(\d+)\) — Zeile (\d+) · "
                           r"(abgehakt|zurückgeholt|mitgeschlossen|weitergereicht an #\d+)\s*$")
# Feldzeilen der echten Halt-Kommentare (halte_tafel.PROTOKOLL_FELDER, protokoll_schreiben, zeile_erledigen); jede andere
# Zeile ist freier Inhalt und macht die Form ungueltig (fail-closed).
_PROTOKOLL_FELD = re.compile(r"^(?:Frage|Wahl|Grund|Rückholweg|Gegencheck|Verworfen|Zustand):\s*\S.*$")
_ABHAKEN_FELD = re.compile(r"^(?:Wortlaut|Ziel-Zeile|Grund):\s*\S.*$")
_PRUEF_STUFE = re.compile(r"Prüf-Stufe:\s*(?:leicht|mittel|schwer)\s*·\s*Grund:\s*\S.*")
_GRUND_ZEILE = re.compile(r"^\**\s*Wartet auf Hans\**\s*:\s*\**\s*\[[A-Za-z0-9_.:-]+\].*$", re.IGNORECASE)
_STOPP_ZEILE = re.compile(r"^[\s>*_-]*Stopp\s*\([^)\n]+\)(?:\s*\+\s*\([^)\n]+\))*.*$")
_GEKLAERT_ZEILE = re.compile(r"^\s*Geklärt:")
_GEKLAERT = re.compile(r"^\s*Geklärt:\s*(https://github\.com/[^/\s]+/[^/\s]+/issues/(\d+)#issuecomment-(\d+))\s*·\s*(.*?)\s*$")
_BELEG_LINK = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/(?:pull/\d+|commit/[0-9a-f]{7,64}|issues/\d+#issuecomment-\d+)")
_COMMENT_ID = re.compile(r"#issuecomment-(\d+)$")


def _form_text(text):
    """Kommentartext ohne abschliessende Sitzungs-Endmarke, `\r\n` -> `\n`; Grundlage der Ganz-Form-Pruefung."""
    return marke_abtrennen((text or "").replace("\r\n", "\n"))[0]


def _praxis_gruen(text):
    """Form 1 (`PRAXIS-LAUF GRUEN`) nur, wenn der GANZE Kommentar die Schreiberform aus `praxis_lauf.py` ist:
    Kopf; mindestens eine Schritt-Zeile mit Urteil `gruen` oder `ABGEWAEHLT: …`; optional genau eine
    `Aufgeraeumt:`-Zeile direkt vor der Dauer; genau eine `Gesamtdauer:`-Zeile am Ende. Der Kopf allein gilt
    (Beispiel 2, `test_5107_beispiele.py`); sobald Zeilen folgen, muss die volle Form stehen. Jede andere Zeile
    macht sie ungueltig (fail-closed)."""
    zeilen = [z.rstrip() for z in _form_text(text).strip().split("\n")]
    if not zeilen or _PRAXIS_GRUEN.fullmatch(zeilen[0]) is None:
        return False
    rest = zeilen[1:]
    if not rest:
        return True
    if _PRAXIS_DAUER.fullmatch(rest[-1]) is None:
        return False
    mitte = rest[:-1]
    if any(_PRAXIS_DAUER.fullmatch(z) for z in mitte):
        return False
    if mitte and _PRAXIS_AUFGERAEUMT.fullmatch(mitte[-1]):
        mitte = mitte[:-1]
    if any(_PRAXIS_AUFGERAEUMT.fullmatch(z) for z in mitte):
        return False
    return bool(mitte) and all(_PRAXIS_SCHRITT.fullmatch(z) for z in mitte)


def _hand_traeger(text):
    return _TRAEGER_KOPF.match(text.lstrip()) is not None and not ist_auto_stand(text)


def _lesen_paare(ticket):
    """(Text, url oder None) je inhaltlichem Kommentar alt -> neu; Maschinenzeilen und `PRAXIS-LAUF GRUEN` fallen
    weg (GRUEN ist nirgends Traeger). ValueError bei unlesbarer Form wie `_lesen`; url muss Text oder fehlen."""
    texte = _lesen(ticket)
    paare = []
    for text, k in zip(texte, ticket["comments"]):
        url = k.get("url")
        if url is not None and not isinstance(url, str):
            raise ValueError("Kommentar-url ist kein Text")
        if text.lstrip().startswith(MASCHINEN_ANFAENGE) or _praxis_gruen(text):
            continue
        paare.append((text, url))
    return paare


def _kommentar_id(url):
    m = _COMMENT_ID.search(url or "")
    return m.group(1) if m else None


def _kurz(text):
    return re.sub(r"\s+", " ", text).strip()


def _gesperrt(kennung, beleg):
    return URTEIL_GESPERRT, kennung, _kurz(beleg)


# Bekannte Stand-Feldkoepfe: nur sie (und eine `#`-Ueberschrift) beenden einen Abschnitt; jede andere `Wort:`-Zeile
# gehoert zum Abschnitt (fail-closed). Quelle: Feldnamen der Stand-/Entscheid-Kommentare der gesicherten Tickets
# (Haeufigkeit: Wartet auf Hans 34, Laeuft noch 27, Fertig 23, Als Naechstes 21, PR 15, Kern 6, Wortlaut 5, Optionen 5,
# Folge 5, Planstand 5, Offen 2, dazu die selteneren Namen wie Nur im Ordner, Rolle, Pruefung) plus die Plan-Namen aus R2. Folge: ein unbekannter Feldkopf nach "Offen" wird als
# dessen Inhalt gelesen und kann zu viel sperren, nie zu wenig.
_STAND_FELDER = re.compile(
    r"^\s*\*{0,2}(?:Wartet auf Hans|L(?:äu|aeu)ft noch|Fertig|Erledigt|Wieder offen|Gelandet|Stand|Zuletzt|PR|Kern|Wortlaut|"
    r"Optionen|Folge|Planstand|Nur im Ordner|Rolle|Halt|Frisch verifiziert|Pr(?:ü|ue)fung(?:en)?|Modelle|Beobachtung|Router-Gegenposition|"
    r"Wenn Du nichts sagst|Nicht bindende Hinweise|Deshalb weiter|Jetzt|Graph|Kontra|Audit|Plan|Als N(?:ä|ae)chstes|N(?:ä|ae)chste[rs]? Schritte?|Offen|Offene|Noch offen)"
    r"\b\**\s*(?:\([^)]*\)\s*)?:", re.IGNORECASE)   # Zusatz in Klammern erlaubt


def _abschnitte(text, muster):
    """Je Abschnitt (Name, Inhalt): Kopfzeile (`Name: Inhalt` oder `## Name`) plus alle Folgezeilen bis zur naechsten
    Ueberschrift (`#`), zum naechsten bekannten Stand-Feldkopf (`_STAND_FELDER`) oder zum Kommentar-Ende. Leerzeilen
    beenden den Abschnitt NICHT (fail-closed: lieber zu viel Inhalt lesen als Offenes uebersehen)."""
    zeilen = text.split("\n")
    treffer = []
    for i, z in enumerate(zeilen):
        m = muster.match(z)
        if not m:
            continue
        name, erste = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), "")
        inhalt = [erste] if erste else []
        stufe = len(re.match(r"\s*(#*)", z).group(1))        # 0 = Feldzeile/fette Zeile: endet an jeder Ueberschrift
        for f in zeilen[i + 1:]:
            h = re.match(r"\s*(#+)", f)
            # Ueberschrift GLEICHER oder HOEHERER Ebene beendet den Abschnitt; Unterueberschriften gehoeren dazu.
            if (h and (stufe == 0 or len(h.group(1)) <= stufe)) or _STAND_FELDER.match(f):
                break
            if f.strip():
                inhalt.append(f.strip())
        treffer.append((name, " ".join(inhalt).strip()))
    return treffer


def _leer(inhalt):
    return inhalt.strip(" *_.").lower() in _LEER_WERTE


def _abschluss_zeile(inhalt):
    """True, wenn die Zeile ausschliesslich aus Abschluss-Schritten in enger Form besteht und nichts aus
    _SPERR_WORTE traegt."""
    if _SPERR_WORTE.search(inhalt):
        return False
    text = inhalt.replace("`", "")
    teile = [t.strip(" \t.,:") for t in re.split(r"\.(?=\s|$)|;|,|\bund\b|\bdanach\b", text, flags=re.IGNORECASE)]
    teile = [t for t in teile if t]
    return bool(teile) and all(any(f.fullmatch(t) for f in _ABSCHLUSS_FORMEN) for t in teile)


def _r2(traeger):
    for name, inhalt in _abschnitte(traeger, _OFFEN_ABSCHNITT):
        if inhalt and not _leer(inhalt):
            return _gesperrt("S3", "Abschnitt '%s' mit Inhalt: %s" % (name, inhalt))
    for name, inhalt in _abschnitte(traeger, _NAECHSTES):
        if not inhalt or _leer(inhalt):
            continue
        if not _abschluss_zeile(inhalt):
            kennung = "S4" if _MESSUNG_TERMIN.search(inhalt) else "S3"
            return _gesperrt(kennung, "'%s' ist kein reiner Abschluss-Schritt: %s" % (name, inhalt))
    return None


def _pfad_oder_datei(token):
    if _NUR_KENNUNGEN.match(token.strip("`'\"()[]:!?.,;")):   # reine Kennung(sliste), auch in Backticks: kein Pfad
        return False
    kern = token.strip("`'\"()[]:!?.,;")
    # Erstes Segment eine Kennung und keine Datei-Endung ("E2/offen"): kein Pfad, die Kennung zaehlt.
    if _NUR_KENNUNGEN.match(re.split(r"[/\\]", kern)[0]) and not re.search(r"\.\w{1,5}$", kern):
        return False
    if _PFAD_BACKTICK.match(token):
        return True
    token = token.strip("`'\"()[]:!?")
    return bool(_PFAD_TOKEN.match(token)) and not _NUR_KENNUNGEN.match(token)


def _r2b(traeger):
    """S1: jede Etappen-/Wellen-Kennung im Fliesstext muss im selben Satzteil als erledigt ausgewiesen sein."""
    for zeile in traeger.split("\n"):
        zeile = _LABEL_FERTIG.sub("", zeile)
        for satz in _SATZ_ENDE.split(zeile):
            if _TEIL_LANDUNG.search(satz):
                return _gesperrt("S1", "Teil-Landung im Text: %s" % satz.strip())
            tokens = [t for t in satz.split() if not _pfad_oder_datei(t)]
            kennungen = [k for tok in tokens for k in _KENNUNG.findall(tok.strip("`'\"()[]:!?"))]
            if kennungen:
                # POSITIV und eng: der ganze Satz muss `<Kennungsliste> <Erledigt-Wort>` sein (mehrere solche Teile
                # mit `,`/`und`/`aber` verbunden); alles andere mit Kennung sperrt (keine Verneinungsliste).
                text = " ".join(tokens).replace("`", "").strip(" .")
                if not _ERLEDIGT_SATZ.fullmatch(text):
                    return _gesperrt("S1", "%s nicht eng als erledigt ausgewiesen: %s" % (", ".join(kennungen), satz.strip()))
    return None


def _r3(traeger, heute):
    m = _MESSUNG_OFFEN.search(traeger)
    if m:
        return _gesperrt("S4", "'%s' im letzten Stand" % m.group(0))
    # POSITIV: jede Erwaehnung von Messung/messen/Ablese(n/ung) sperrt, ausser der Satz ist GANZ eine enge Erledigt-Form.
    for satz in _SATZ_ENDE.split(traeger.replace("\n", ";")):
        satz = _LABEL_FERTIG.sub("", satz).strip(" \t.*_`")
        if _MESSUNG_WORT.search(satz) and not _MESSUNG_ERLEDIGT.fullmatch(satz):
            return _gesperrt("S4", "Messung im letzten Stand nicht als erledigt ausgewiesen: %s" % satz)
    for jahr, monat, tag in _ISO_DATUM.findall(traeger):
        try:
            datum = datetime.date(int(jahr), int(monat), int(tag))
        except ValueError:
            return _gesperrt("S4", "Datum %s-%s-%s nicht lesbar" % (jahr, monat, tag))
        if datum > heute:
            return _gesperrt("S4", "Datum %s liegt nach heute" % datum.isoformat())
    return None


def _gruende_mit_historie(ticket, texte, rueckwirkend=False):
    """Reicht Fassungen und echte Kommentarzeiten an die gemeinsame Lesung weiter.

    Die Gegenprobe ist rein lesend/rechnend; ihr gh-Aufrufer liefert historie einmal je Kandidat.
    Teil-Lesungen (Anker/Traeger) duerfen keine spaeteren Fassungen vorziehen.
    """
    kommentare, start = [], 0
    original = ticket.get("comments") or []
    for text in texte:
        fund = next((i for i in range(start, len(original))
                     if _ohne_bilanz(original[i]["body"]) == text), None)
        if fund is None:
            kommentare.append({"body": text})
        else:
            kommentare.append(dict(original[fund], body=text))
            start = fund + 1
    zeit = kommentare[-1].get("createdAt") if rueckwirkend and kommentare else None
    historie = ticket.get("wartet_historie")
    if rueckwirkend and zeit is None:
        historie = None  # ohne Zeitpunkt keine beweisbare rueckwirkende Neuordnung
    return offene_gruende(ticket.get("body"), kommentare, historie=historie, zeit=zeit)


def _erledigt_gehooben(ticket, traeger, davor, danach, gruende_offen):
    """Gruende k des Traegers, die die Lesung BIS zum Traeger offen fuehrt und die erst ein Kommentar DANACH
    schliesst (`Erledigt: <k>`, Lesung wie `wartet_marke`). Leere Menge ohne danach (kein Auto-Stand-Pfad):
    dann urteilt der Hand-Stand wie auf main, nichts wird aufgehoben."""
    if not danach:
        return frozenset()
    offen_ohne = {k for k, _, _ in (_gruende_mit_historie(ticket, davor + [traeger], rueckwirkend=True) or [])
                  if k is not None}
    offen_mit = {k for k, _, _ in gruende_offen if k is not None}
    return frozenset(k for k in grund_kennungen(traeger) if k in offen_ohne and k not in offen_mit)


_GRUND_PRAEFIX = re.compile(r"^\s*\**\s*Wartet auf Hans\**\s*:\s*\**\s*\[([A-Za-z0-9_.:-]+)\]\s*", re.IGNORECASE)
# Stopp-Kopf nur in der echten Form `Stopp (<Ziffern>)` mit optional `+(<Ziffern>)`-Folgen (Form wie `halte_tafel._STOPP`,
# aber nur Ziffern; #5107, Audit R5). Jede andere Klammer (`Stopp (5: Blocker: ...)`) ist KEIN Kopf und bleibt ganze
# Zeile Text - der Rest geht durch die volle Hand-Stand-Pruefung (fail-closed). Audit R7: entfernt wird nur, wenn die
# GANZE Kette gueltig ist und direkt danach `:`, Leerraum oder Zeilenende folgt (Lookahead). Audit R8: auch hinter
# Leerraum darf keine Fortsetzung `+` oder `(` folgen - sonst bleibt die ganze Zeile Text und `Stopp` sperrt.
_STOPP_KOPF = re.compile(r"^[\s>*_-]*Stopp\s*(\(\d+\)(?:\s*\+\s*\(\d+\))*)(?!\s*[+(])\s*:?(?=[:\s]|$)")


def _rest_ohne_marken(text, kennungen=None, stopp=True):
    """EINE Stelle fuer `Erledigt: <k>` in Anker-Probe und Luecke (#5107, Audit R4/R5): entfernt NUR die Marken - das
    Praefix `Wartet auf Hans: [k]` (alle Kennungen, wenn `kennungen` None; sonst nur die genannten) und, mit `stopp`,
    den Kopf `Stopp (<Ziffern>)` samt `:`. Der gesamte Rest-Text jeder Zeile bleibt und geht durch die volle
    Hand-Stand-Pruefung (`_rest_sperre`)."""
    zeilen = []
    for zeile in _form_text(text).split("\n"):
        if stopp:
            zeile = _STOPP_KOPF.sub("", zeile)
        m = _GRUND_PRAEFIX.match(zeile)
        if m and (kennungen is None or m.group(1) in kennungen):
            zeile = zeile[m.end():]
        zeilen.append(zeile)
    return "\n".join(zeilen)


def _hand_stand_text(rest, heute, nummer):
    """Synthetischer Hand-Stand (#5107, Audit R5): der freigelegte Rest steht als EIGENE Zeilen (Rest hinter einer
    Marke beginnt eine neue Zeile) unter dem Kopf. Nur ohne eigene Wartet-Zeile wird `Nichts` ergaenzt, damit eine
    Wartet-Zeile im Rest nicht verdeckt wird."""
    text = "## Stand %s (ticket-%s)\n%s" % (heute.isoformat(), nummer, rest)
    zustand, _, _ = wartet_zeile("", [{"body": rest}])
    return text if zustand is not None else text + "\nWartet auf Hans: Nichts"


def _hand_stand_regeln(traeger, heute):
    """R2/R2b/R3/R4 eines Hand-Stands auf einem Text; None = kein Sperrtreffer."""
    for pruefung in (_r2, _r2b):
        urteil = pruefung(traeger)
        if urteil:
            return urteil
    urteil = _r3(traeger, heute)
    if urteil:
        return urteil
    if _bleibt_offen(traeger):
        return _gesperrt("S2", "'bleibt offen' im letzten Stand")
    return None


def _rest_sperre(rest, heute, nummer):
    """Sperr-Urteil fuer den Rest-Text nach `_rest_ohne_marken`: der Rest laeuft als eigener synthetischer Hand-Stand
    durch `_traeger_pruefen`, denselben vollstaendigen Pruefpfad wie ein Hand-Stand. None = kein Sperrtreffer."""
    return _traeger_pruefen({"number": nummer, "body": ""}, _hand_stand_text(rest, heute, nummer), [], [], heute)


def _traeger_pruefen(ticket, traeger, davor, danach, heute, rueckwirkend=False):
    """R2-R4 auf EINEM Traeger-Text (`## Stand`/`## Entscheid`); `davor`/`danach` sind die uebrigen inhaltlichen
    Kommentare in Ticket-Reihenfolge (offene Gruende und Hans-Entscheide zaehlen ueber alle). None = keine Sperre.
    Danach-Kommentare gibt es nur im Auto-Stand-Pfad; nur dort hebt `Erledigt: <k>` aus einem spaeteren Kommentar
    die S2 der Wartet-Zeile des Grundes k auf (und den `Stopp (<Ziffern>)`-Kopf, wenn der Traeger genau diesen einen
    benannten Grund traegt); der freigelegte Rest geht durch die volle Hand-Stand-Pruefung, der Original-Text
    zusaetzlich durch R2b/R3/R4 (fail-closed); ohne Auto-Stand urteilt ein Hand-Stand wie auf main."""
    # R2: Wartet-Zeile (Lesung wie `wartet_marke`, nur der Traeger zaehlt, nie der Ticket-Text).
    # `wartet_zeile` liefert den Rohwert der Zeile (`inhalt`); `wartet_marke` liest "Nichts..." per startswith und
    # bleibt unveraendert (systemweit genutzt). Hier gilt nur der GANZE Wert Nichts/-/— (mit Satzpunkt) als erledigt.
    gruende_offen = _gruende_mit_historie(ticket, davor + [traeger] + danach,
                                         rueckwirkend=rueckwirkend) or []
    for kennung, ort, grund in gruende_offen:
        if kennung is not None:
            return _gesperrt("S2", "Offener Grund [%s]: %s" % (kennung, grund))
        if ort == ORT_ABSCHNITT and ticket.get("wartet_historie") is not None:
            return _gesperrt("S2", "Offener Abschnitts-Stand: %s" % grund)
    zustand, _, inhalt = wartet_zeile("", [{"body": traeger}])
    if zustand is None:
        return _gesperrt("S5", "im letzten Stand fehlt die Zeile 'Wartet auf Hans'")
    # Erledigt-kenntlich (#5107, Audit R2/R4/R5): Grund k, den die Lesung bis zum Traeger offen fuehrt und der erst
    # in einem Kommentar DANACH (`Erledigt: <k>`) geschlossen wird, wird beim Traeger-Pruefen aus dem Text genommen
    # (nur seine Wartet-Zeile; Stopp-Koepfe nur bei genau diesem einen benannten Grund). Entfernt werden NUR die
    # Marken; der Rest geht als synthetischer Hand-Stand durch die volle Hand-Stand-Pruefung. Zusaetzlich laufen
    # R2b/R3/R4 auf dem URSPRUENGLICHEN Text (fail-closed, S1-S4 nicht weicher).
    gehoeben = _erledigt_gehooben(ticket, traeger, davor, danach, gruende_offen)
    pruef = traeger
    if gehoeben:
        nummer = _eigene_nummer(ticket)
        benannt = set(grund_kennungen(traeger))
        pruef = _rest_ohne_marken(traeger, gehoeben, stopp=len(benannt) == 1 and next(iter(benannt)) in gehoeben)
        zustand_r, _, inhalt_r = wartet_zeile("", [{"body": pruef}])
        if zustand_r is not None and inhalt_r.strip(" *_").rstrip(".").strip().lower() not in _LEER_WERTE:
            return _gesperrt("S2", "Wartet auf Hans: %s" % inhalt_r)
        urteil = _rest_sperre(pruef, heute, nummer)
        if urteil:
            return urteil
    elif inhalt.strip(" *_").rstrip(".").strip().lower() not in _LEER_WERTE:
        return _gesperrt("S2", "Wartet auf Hans: %s" % inhalt)
    m = _TRAEGER_SPERRE.search(pruef)
    if m:
        return _gesperrt("S4" if m.group(0).lower() == "sobald" else "S2", "'%s' im letzten Stand" % m.group(0))
    traeger, marker_fehler, _ = prueftermin_marker(traeger, ticket.get("number"))
    if marker_fehler:
        return _gesperrt("S4", marker_fehler)
    urteil = _hand_stand_regeln(traeger, heute)
    if urteil:
        return urteil
    # R4: aeltere Hans-Entscheide nur ohne spaetere Aufhebung ("bleibt offen" im Traeger sperrt immer, s.
    # `_hand_stand_regeln`).
    hans_offen = False
    for t in davor + [traeger] + danach:
        if not _ENTSCHEID_KOPF.match(t.lstrip()):
            continue
        if _bleibt_offen(t):
            hans_offen = True
        elif _hebt_auf(t):
            hans_offen = False
    if hans_offen:
        return _gesperrt("S2", "Hans-Entscheid 'bleibt offen' ohne späteren Entscheid 'schließen' oder 'aufgehoben'")
    return None


def _beleg_link(ticket, urteil, text=None, url=None):
    """Nur Lesehilfe: Urteil/Kennung bleiben gleich, benannter Grund nennt seinen Ursprung."""
    if urteil is None or urteil[0] != URTEIL_GESPERRT:
        return urteil
    grund = re.match(r"Offener Grund \[([^]]+)\]", urteil[2])
    for k in reversed(ticket.get("comments", [])):
        body = _ohne_bilanz(k["body"])
        hans = urteil[2].startswith("Hans-Entscheid") and _ENTSCHEID_KOPF.match(body.lstrip()) and _bleibt_offen(body)
        if (grund and grund.group(1) in grund_kennungen(body)) or hans or (not grund and not urteil[2].startswith("Hans-Entscheid") and body == text):
            url = k.get("url") or url
            break
    return (urteil[0], urteil[1], urteil[2] + " " + url) if url and url not in urteil[2] else urteil


def _stand_urteil(ticket, texte, heute, danach=(), rueckwirkend=False):
    """Der Weg fuer Hand-Staende: Traeger = letzter Text; R1, dann `_traeger_pruefen`. `texte` nicht leer.
    `danach` = Kommentare hinter dem Traeger (Anker-Probe: damit `Erledigt:` des Auto-Stands fuer S2 zaehlt)."""
    traeger, frueher = texte[-1], texte[:-1]
    # R1: Traeger muss `## Stand` oder `## Entscheid` sein.
    if not _TRAEGER_KOPF.match(traeger.lstrip()):
        kopf = _kurz(traeger)[:KOPF_BELEG_MAX]
        if _HANS_FRAGE.search(traeger):
            return _beleg_link(ticket, _gesperrt("S2", "letzter Kommentar ist kein Stand/Entscheid und nennt Hans: %s" % kopf), traeger)
        return _beleg_link(ticket, _gesperrt("S5", "letzter inhaltlicher Kommentar ist kein Stand/Entscheid: %s" % kopf), traeger)
    urteil = _traeger_pruefen(ticket, traeger, frueher, list(danach), heute, rueckwirkend=rueckwirkend)
    return _beleg_link(ticket, urteil, traeger) or (URTEIL_DURCH, "", "letzter Stand ohne Offenes")


def _anker_und_luecke(paare, ende):
    """(anker, luecke): Index des letzten Hand-Traegers VOR `ende` (None = Ticket-Beginn) und die Indizes aller
    Kommentare nach dem Anker ausser Auto-Staenden (auch hinter `ende`)."""
    anker = next((i for i in range(ende - 1, -1, -1) if _hand_traeger(paare[i][0])), None)
    start = anker + 1 if anker is not None else 0
    return anker, [i for i in range(start, len(paare)) if not ist_auto_stand(paare[i][0])]


def _eigene_nummer(ticket):
    nummer = ticket.get("number") if isinstance(ticket, dict) else None
    if type(nummer) is not int:
        raise ValueError("number fehlt: Kommentar-Zuordnung nicht pruefbar")
    return nummer


def _pruef_stufe_form(text):
    """Form 5 nur, wenn der GANZE Kommentar die eine Pruef-Stufe-Zeile ist (keine zweite Zeile)."""
    roh = _form_text(text).strip()
    return "\n" not in roh and _PRUEF_STUFE.fullmatch(roh) is not None


def _protokoll_form(text, nummer):
    """Kopf-Match, wenn der GANZE Kommentar ein Halt-Protokoll des EIGENEN Tickets ist (Kopf + erlaubte Feldzeilen)."""
    zeilen = [z.rstrip() for z in _form_text(text).strip().split("\n")]
    m = _KOPF_PROTOKOLL.fullmatch(zeilen[0])
    if m is None or m.group(2) != str(nummer):
        return None
    if any(z and not _PROTOKOLL_FELD.fullmatch(z) for z in zeilen[1:]):
        return None
    return m


def _abhaken_form(text, nummer):
    """Kopf-Match, wenn der GANZE Kommentar ein Halt-Abhaken des EIGENEN Tickets ist (Kopf + erlaubte Feldzeilen)."""
    zeilen = [z.rstrip() for z in _form_text(text).strip().split("\n")]
    m = _KOPF_ABHAKEN.fullmatch(zeilen[0])
    if m is None or m.group(1) != str(nummer):
        return None
    if any(z and not _ABHAKEN_FELD.fullmatch(z) for z in zeilen[1:]):
        return None
    return m


def _halt_semi(text, nummer):
    """True, wenn die ERSTE Zeile ein Halt-Protokoll-Kopf des EIGENEN Tickets mit Stellung `semi` ist (auch mit
    Zusatztext im Rest - Audit 5107 R2: Zusatztext lässt die Abhaken-Pflicht nicht entfallen)."""
    erste = _form_text(text).strip().split("\n", 1)[0].rstrip()
    m = _KOPF_PROTOKOLL.fullmatch(erste)
    return m is not None and m.group(2) == str(nummer) and m.group(4) == "semi"


def _benannter_grund_kommentar(text):
    """True: der GANZE Kommentar sind benannte Grund-Zeilen (`Wartet auf Hans: [kennung] ...`) und Stopp-Zeilen, und
    `wartet_marke.grund_kennungen` liest mindestens eine Kennung. Nur so klaert `Erledigt: <kennung>` den Kommentar;
    jeder weitere freie Inhalt (z. B. `Pruefer-Hinweise ungesichtet`) macht ihn zum offenen Luecken-Kommentar."""
    hat_grund = False
    for zeile in _form_text(text).split("\n"):
        z = zeile.strip()
        if not z:
            continue
        if _GRUND_ZEILE.match(z):
            hat_grund = True
        elif not _STOPP_ZEILE.match(z):
            return False
    return hat_grund and bool(grund_kennungen(text))


def _grund_kommentar_sperre(text, heute, nummer):
    """Luecken-Kommentar aus benannten Grund-/Stopp-Zeilen: Sperr-Urteil des Rest-Texts nach Entfernen NUR der Marken
    (gleiche Funktion wie die Anker-Probe: synthetischer Hand-Stand durch die volle Hand-Stand-Pruefung). None = kein
    Sperrtreffer; nur dann klaert `Erledigt:` ihn allein."""
    return _rest_sperre(_rest_ohne_marken(text), heute, nummer)


def _luecke_form_ok(i, paare, luecke, nummer):
    """Feste Formen, die ohne `Geklaert:` zaehlen (Plan §4 „Lücke“ 2-5); nur wenn der GANZE Kommentar die Form ist,
    und Halt-Koepfe nur fuer das eigene Ticket. Form 1 (GRUEN) ist schon in `_lesen_paare` gefiltert."""
    text, url = paare[i]
    if _pruef_stufe_form(text) or _abhaken_form(text, nummer) is not None:
        return True
    m = _protokoll_form(text, nummer)
    if m is None:
        return False
    kid = _kommentar_id(url)
    status = []
    for j in luecke:
        a = _abhaken_form(paare[j][0], nummer)
        if a and a.group(2) == kid:
            status.append(a.group(3))
    if "zurückgeholt" in status:
        return False
    if m.group(4) == "aus":
        return True
    return any(x in ("abgehakt", "mitgeschlossen") for x in status)       # semi: vorlaeufig bis Hans abhakt


def geklaert_form_hinweise(text):
    """Form-Maengel der `Geklärt:`-Zeilen in `text` ohne Ticket-Kontext (Lesbarkeit, Satz, Beleg-Link); [] = in Ordnung.
    Gleiche Muster wie `_geklaert_pruefen`; die Zuordnung zu Anker/Luecke braucht das Ticket und bleibt dort."""
    hinweise = []
    for zeile in text.split("\n"):
        if not _GEKLAERT_ZEILE.match(zeile):
            continue
        m = _GEKLAERT.match(zeile)
        if m is None:
            hinweise.append("nicht lesbar (Form `Geklärt: <Kommentar-URL> · <Satz>`): %s" % _kurz(zeile)[:KOPF_BELEG_MAX])
        elif not m.group(4):
            hinweise.append("ohne Satz: %s" % m.group(1))
        elif not _BELEG_LINK.search(m.group(4)):
            hinweise.append("Satz ohne GitHub-Beleg-Link (PR, Commit oder Kommentar): %s" % m.group(1))
    return hinweise


def _geklaert_pruefen(ticket, text, kandidaten):
    """Geklaert-Zeilen des Auto-Stands: (Menge der Kommentar-IDs, None) oder (None, Sperre). `kandidaten` = Menge der
    Kommentar-IDs von Anker und Luecke. Geprueft: Form, eigenes Ticket, Zuordnung, Satz, GitHub-Beleg-Link."""
    ids = set()
    for zeile in text.split("\n"):
        if not _GEKLAERT_ZEILE.match(zeile):
            continue
        m = _GEKLAERT.match(zeile)
        if m is None:
            return None, _gesperrt("S5", "Geklärt-Zeile nicht lesbar (Form `Geklärt: <Kommentar-URL> · <Satz>`): %s"
                                   % _kurz(zeile)[:KOPF_BELEG_MAX])
        url, nr, kid, satz = m.groups()
        nummer = ticket.get("number")
        if type(nummer) is not int:
            raise ValueError("number fehlt: Geklärt-Zeile nicht zuordenbar")
        if int(nr) != nummer:
            return None, _gesperrt("S5", "Geklärt zeigt auf ein fremdes Ticket: %s" % url)
        if kid not in kandidaten:
            return None, _gesperrt("S5", "Geklärt zeigt auf keinen Kommentar von Anker oder Lücke: %s" % url)
        if not satz:
            return None, _gesperrt("S5", "Geklärt ohne Satz: %s" % url)
        if not _BELEG_LINK.search(satz):
            return None, _gesperrt("S3", "Geklärt ohne GitHub-Beleg-Link (PR, Commit oder Kommentar): %s" % url)
        ids.add(kid)
    return ids, None


def _auto_urteil(ticket, paare, a, heute):
    """Auto-Stand `paare[a]` als Traeger: seine Text-Proben, dann Geklaert-Zeilen, Anker-Probe, Luecke."""
    texte = [t for t, _ in paare]
    nummer = _eigene_nummer(ticket)
    sperre = _traeger_pruefen(ticket, texte[a], texte[:a], texte[a + 1:], heute)
    if sperre:
        return _beleg_link(ticket, sperre, texte[a], paare[a][1])
    anker, luecke = _anker_und_luecke(paare, a)
    pruefen = ([anker] if anker is not None else []) + luecke
    ids_je_index = {}
    for i in pruefen:
        kid = _kommentar_id(paare[i][1])
        if kid is None:
            raise ValueError("Kommentar ohne lesbare url (issuecomment-<id>) im Auto-Stand-Pfad")
        ids_je_index.setdefault(kid, []).append(i)
    kandidaten = {kid for kid, indizes in ids_je_index.items() if len(indizes) == 1}     # genau ein Kommentar
    ids, sperre = _geklaert_pruefen(ticket, texte[a], kandidaten)
    if sperre:
        return _beleg_link(ticket, sperre, texte[a], paare[a][1])
    if anker is not None:
        urteil = _stand_urteil(ticket, texte[:anker + 1], heute, texte[anker + 1:])
        if urteil[0] == URTEIL_GESPERRT and (urteil[1] == "S2" or _kommentar_id(paare[anker][1]) not in ids):
            return urteil                                              # S2 loest `Geklaert:` nie
    return next(_luecken_sperren(ticket, paare, luecke, nummer, ids, heute),
                (URTEIL_DURCH, "", "Auto-Stand: Anker und Lücke geklärt"))


def _luecken_sperren(ticket, paare, luecke, nummer, ids, heute):
    """Gemeinsame Luecken-Probe: das Tor nimmt den ersten, die Vorabprobe alle Treffer."""
    for probe, _, _ in _luecken_befunde(ticket, paare, luecke, nummer, ids, heute):
        yield probe


def _luecken_befunde(ticket, paare, luecke, nummer, ids, heute):
    """Sperren mit Kommentar-Ursprung; Belegtext ist keine Quelle fuer die URL."""
    for i in luecke:
        text, url = paare[i]
        # Feste Form nur als GANZER Kommentar; benannter Grund (waere er offen, haette `_traeger_pruefen` ihn schon mit
        # S2 gesperrt) nur, wenn der ganze Kommentar ein solcher ist. `semi` loest nur Abhaken, nie `Geklaert:`.
        if _luecke_form_ok(i, paare, luecke, nummer):
            continue
        if _benannter_grund_kommentar(text):
            rest_sperre = _grund_kommentar_sperre(text, heute, nummer)
            if rest_sperre is None or _kommentar_id(url) in ids:
                continue                       # Sperrtext neben den Marken bleibt offen, bis `Geklaert:` ihn klaert
            yield _beleg_link(ticket, rest_sperre, text, url), url, text
            continue
        if _halt_semi(text, nummer):
            yield _gesperrt("S5", "ungeklärt (semi löst nur Abhaken, nie Geklärt): %s %s"
                            % (_kurz(text)[:KOPF_BELEG_MAX], url)), url, text
            continue
        if _kommentar_id(url) in ids:
            continue
        yield _gesperrt("S5", "ungeklärt: %s %s" % (_kurz(text)[:KOPF_BELEG_MAX], url)), url, text


def gegenprobe(ticket, heute=None, historie=None):
    """Siehe Modul-Docstring. historie vom gh-Aufrufer; selbst keine Netz-Aufrufe."""
    ticket = dict(ticket, wartet_historie=historie) if isinstance(ticket, dict) else ticket
    heute = heute or datetime.date.today()
    paare = _lesen_paare(ticket)  # Eingabe-Vertrag vor dem Historien-Kandidaten pruefen.
    if (widerspruch(ticket.get("body"), ticket.get("comments"))
            and _neuer_freier_stand(historie, ticket.get("comments")) is None):
        print("WARNUNG: Wartet-Historie oder Kommentar-Zeit unbekannt/unlesbar; "
              "heutige Reihenfolge gilt (Kommentar gewinnt).", file=sys.stderr)
    if not paare:
        return _gesperrt("S5", "kein inhaltlicher Kommentar nach der Landung (nur Maschinenzeilen oder keine)")
    a = next((i for i in range(len(paare) - 1, -1, -1) if ist_auto_stand(paare[i][0])), None)
    h = next((i for i in range(len(paare) - 1, -1, -1) if _hand_traeger(paare[i][0])), None)
    if a is None or (h is not None and h > a):          # kein Auto-Stand oder Hand-Stand danach: wie bisher
        return _stand_urteil(ticket, [t for t, _ in paare], heute)
    return _auto_urteil(ticket, paare, a, heute)


def stand_maengel(ticket, text, heute=None, historie=None) -> list[str]:
    """Alle Mängel eines gedachten letzten Kommentars, ohne Eingabe-Aenderung oder Schreiben."""
    heute = heute or datetime.date.today()
    _lesen(ticket)  # Eingabevertrag vor dem Kopieren pruefen.
    ticket = dict(ticket, comments=[*ticket["comments"],
                  {"body": text, "createdAt": _marker_jetzt().isoformat()}], wartet_historie=historie)
    text = _ohne_bilanz(text)  # die Zeilen-Pruefungen unten lesen wie `_lesen` nur den Stand
    urteil = gegenprobe(ticket, heute, historie)
    if urteil[0] == URTEIL_DURCH:
        return []
    paare = _lesen_paare(ticket)
    anker, luecke = _anker_und_luecke(paare, len(paare) - 1)
    indizes = ([anker] if anker is not None else []) + luecke
    kids = [_kommentar_id(paare[i][1]) for i in indizes]
    kandidaten = {k for k in kids if k is not None and kids.count(k) == 1}
    maengel, ids = [], set()
    def melden(probe, zeile, ersatz):
        if probe:
            maengel.append("Zeile %s: %s; Ersatz: %s" % (zeile, probe[2], ersatz))
    offen = "Offener Punkt: klären und das Ergebnis nennen, oder nicht FERTIG melden."
    bedingung = "Noch offen oder unsicher? Klären oder nicht FERTIG melden. Nachweislich erledigt? Ergebnis nennen, "
    erkennbar_offen = (_MESSUNG_OFFEN.search(text) or _TEIL_LANDUNG.search(text)
                       or _bleibt_offen(text) or _r2(text)
                       or any(m.group().lower() != "stopp" for m in _TRAEGER_SPERRE.finditer(text)))
    wort = offen if erkennbar_offen else bedingung + "ohne das Sperrwort ‚Stopp‘."
    messung = offen if erkennbar_offen else bedingung + "ohne ‚mess…‘ und ‚ables…‘, auch in Pfaden."
    etappe = offen if erkennbar_offen else bedingung + "mit ‚<Kennung> gelandet‘ als eigenem Satz."
    datum = offen + " Ein falsches Datum berichtigen."
    entscheid = "Nur ein neuer `## Entscheid` von Hans hebt das auf; sonst nicht FERTIG melden."
    for n, z in enumerate(text.splitlines(), 1):
        ort = "%d (neuer Stand): %s" % (n, z)
        for m in _TRAEGER_SPERRE.finditer(z):
            melden(_gesperrt("S2", "Sperrwort '%s'" % m.group()), ort, wort)
        for satz in _SATZ_ENDE.split(z):
            melden(_r2b(satz), ort, etappe)
            probe = _r3(satz, heute)
            melden(probe, ort, datum if probe and probe[2].startswith("Datum ") else messung)
        for treffer in _ISO_DATUM.finditer(z):
            melden(_r3(treffer.group(), heute), ort, datum)
        if _bleibt_offen(z):
            melden(_gesperrt("S2", "bleibt offen"), ort, offen)
        if _GEKLAERT_ZEILE.match(z):
            geklaert, fehler = _geklaert_pruefen(ticket, z, kandidaten)
            melden(fehler, ort, "Zeile streichen" if fehler and "keinen Kommentar" in fehler[2]
                   else "Geklärt: <Kommentar-URL aus Anker/Lücke> · <Satz mit GitHub-Beleg-Link>")
            ids.update(geklaert or ())
    for muster in (_OFFEN_ABSCHNITT, _NAECHSTES):
        for name, inhalt in _abschnitte(text, muster):
            melden(_r2(name + ": " + inhalt), "neuer Stand: " + name + ": " + inhalt, offen)
    texte = [t for t, _ in paare]
    gruende = list(_gruende_mit_historie(ticket, texte) or [])
    for k, ursprung, g in gruende:
        if k is not None or (ursprung == ORT_ABSCHNITT and historie is not None and not _leer(g)):
            probe = _beleg_link(ticket, _gesperrt("S2", "Offener Grund [%s]: %s" % (k, g) if k is not None
                                               else "Offener Abschnitts-Stand: %s" % g))
            melden(probe, probe[2], "Nur wenn wirklich erledigt, eigene Zeile:\nErledigt: %s" % k if k else offen)
    if anker is not None:
        danach = texte[anker + 1:]
        # Nur fuer die Maengelliste: auch den nach den gelisteten Erledigungen verbleibenden Anker-Mangel nennen.
        erledigt = ["Erledigt: " + k for k, _, _ in gruende if k is not None]
        probe = _stand_urteil(ticket, texte[:anker + 1], heute, danach + erledigt)
        if probe[0] == URTEIL_GESPERRT and (probe[1] == "S2" or _kommentar_id(paare[anker][1]) not in ids):
            neuer_stand = ("Ist sie beantwortet: neuen `## Stand` als Kommentar mit `Wartet auf Hans: Nichts` "
                           "schreiben, danach FERTIG. Sonst nicht FERTIG melden.")
            melden(probe, paare[anker][1], entscheid if probe[2].startswith("Hans-Entscheid") else neuer_stand if probe[1] == "S2" else
                   "Geklärt: %s · <Satz mit GitHub-Beleg-Link>" % paare[anker][1])
    for probe, url, kommentar in _luecken_befunde(ticket, paare, luecke, _eigene_nummer(ticket), ids, heute):
        melden(probe, url, "Hans hakt ab (halte_tafel.py abhaken); `Geklärt:` hilft nicht."
               if _halt_semi(kommentar, _eigene_nummer(ticket)) else
               "Geklärt: %s · <Satz mit GitHub-Beleg-Link>" % url)
    sperrwort = _TRAEGER_SPERRE.search(text)
    wort_schon_gemeldet = (sperrwort is not None
                          and urteil[2] == "'%s' im letzten Stand" % sperrwort.group()
                          and any("Sperrwort '%s'" % sperrwort.group() in m for m in maengel))
    if not wort_schon_gemeldet and not any(urteil[2] in m for m in maengel):
        melden(urteil, "neuer Stand", entscheid if urteil[2].startswith("Hans-Entscheid") else offen)
    return list(dict.fromkeys(maengel))


def luecke_vorlagen(ticket, heute=None, historie=None):
    """Lesehilfe fuer `ticket_sitzung.py luecke <nr>`: Zeilen mit Anker-Urteil, ungeklaerten Kommentaren (URL) und
    Vorlagen fuer `Geklärt:`/`Erledigt:` zum Einfuegen in den FERTIG-Bericht. Schreibt nichts, ruft kein gh.
    Rechnet, als wuerde der Auto-Stand jetzt ans Ende geschrieben (Anker = letzter Hand-Traeger)."""
    ticket = dict(ticket, wartet_historie=historie)
    heute = heute or datetime.date.today()
    paare = _lesen_paare(ticket)
    texte = [t for t, _ in paare]
    nummer = _eigene_nummer(ticket)
    anker, luecke = _anker_und_luecke(paare, len(paare))
    for i in ([anker] if anker is not None else []) + luecke:
        if _kommentar_id(paare[i][1]) is None:
            raise ValueError("Kommentar ohne lesbare url (issuecomment-<id>)")
    satz = "<Satz mit PR-, Commit- oder Kommentar-Link als Beleg>"
    zeilen = []
    if anker is None:
        zeilen.append("Anker: Ticket-Beginn (keine Anker-Probe)")
    else:
        # Gleicher Anker-Pfad wie _auto_urteil: heutiger Abschnitt und spaetere Erledigungen.
        urteil = _stand_urteil(ticket, texte[:anker + 1], heute, texte[anker + 1:])
        probe = "durch" if urteil[0] == URTEIL_DURCH else "gesperrt %s: %s" % (urteil[1], urteil[2])
        zeilen.append("Anker: %s (Anker-Probe: %s)" % (paare[anker][1], probe))
        if urteil[0] == URTEIL_GESPERRT:
            if urteil[1] == "S2":
                zeilen.append("  S2 am Anker: `Geklärt:` löst das nie; offene Gründe unten ausdrücklich klären.")
            else:
                zeilen.append("  Geklärt: %s · %s" % (paare[anker][1], satz))
    offene = [(k, g) for k, ort, g in _gruende_mit_historie(ticket, texte) or []
              if k is not None or (not _leer(g) and (ort != ORT_ABSCHNITT or historie is not None))]
    ungeklaert = [i for i in luecke if not _luecke_form_ok(i, paare, luecke, nummer)
                  and not (_benannter_grund_kommentar(paare[i][0])
                           and _grund_kommentar_sperre(paare[i][0], heute, nummer) is None)]
    zeilen.append("Lücke: %d Kommentar(e) nach dem Anker, %d ungeklärt" % (len(luecke), len(ungeklaert)))
    for i in ungeklaert:
        zeilen.append("  ungeklärt: %s %s" % (_kurz(paare[i][0])[:KOPF_BELEG_MAX], paare[i][1]))
        zeilen.append("  Geklärt: %s · %s" % (paare[i][1], satz))
    for kennung, grund in offene:
        if kennung is None:
            zeilen.append("Offener Grund (freie Frage): %s" % _kurz(grund)[:KOPF_BELEG_MAX])
            zeilen.append("  Keine Kennung: durch einen geklärten Wartet-Stand oder Hans-Entscheid lösen; "
                          "bei belegter Abschnitts-Änderung auch den Abschnitt klären.")
        else:
            zeilen.append("Offener Grund [%s]: %s" % (kennung, _kurz(grund)[:KOPF_BELEG_MAX]))
            zeilen.append("  Erledigt: %s" % kennung)
    return zeilen
