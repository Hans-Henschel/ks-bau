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
"""
import datetime
import re

from wartet_marke import offene_gruende, wartet_zeile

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
                     "Zustand: BAUPLAN_")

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
    try:
        lesemenge = {(wp.ROOT / p).resolve() for p in wp.plan_dateien_lesen()}
        jetzt = _marker_jetzt()
        plan = wt.zeitplan_lesen(wp.ROOT / "docs/worker/zeitplan.json", jetzt=jetzt)
        routine = [r for r in plan["routinen"] if r["routine"] == "prueftermin"]
        if len(routine) != 1 or routine[0].get("aktiv") is not True:
            return traeger, "Routine prueftermin nicht aktiv", False  # (5)
        for z in zeilen:
            mt = _PRUEFTERMIN_ZEILE.fullmatch(z)
            if mt is None:
                return traeger, "Prüftermin-Marker nicht lesbar", False
            pfad = (wp.ROOT / mt.group(1).strip("`")).resolve()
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
    except (OSError, ValueError, wt.WorkerFehler) as exc:
        return traeger, f"Prüftermin-Nachweis nicht lesbar: {exc}", False
    return "\n".join(z for z in traeger.splitlines() if z not in zeilen), "", True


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
        texte.append(k["body"].replace("\r\n", "\n"))
    return texte


def _inhaltlich(texte):
    return [t for t in texte if not t.lstrip().startswith(MASCHINEN_ANFAENGE)]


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


def gegenprobe(ticket, heute=None):
    """Siehe Modul-Docstring. ValueError bei unlesbarem Ticket."""
    heute = heute or datetime.date.today()
    texte = _inhaltlich(_lesen(ticket))
    if not texte:
        return _gesperrt("S5", "kein inhaltlicher Kommentar nach der Landung (nur Maschinenzeilen oder keine)")
    traeger, frueher = texte[-1], texte[:-1]
    # R1: Traeger muss `## Stand` oder `## Entscheid` sein.
    if not _TRAEGER_KOPF.match(traeger.lstrip()):
        kopf = _kurz(traeger)[:KOPF_BELEG_MAX]
        if _HANS_FRAGE.search(traeger):
            return _gesperrt("S2", "letzter Kommentar ist kein Stand/Entscheid und nennt Hans: %s" % kopf)
        return _gesperrt("S5", "letzter inhaltlicher Kommentar ist kein Stand/Entscheid: %s" % kopf)
    # R2: Wartet-Zeile (Lesung wie `wartet_marke`, nur der Traeger zaehlt, nie der Ticket-Text).
    # `wartet_zeile` liefert den Rohwert der Zeile (`inhalt`); `wartet_marke` liest "Nichts..." per startswith und
    # bleibt unveraendert (systemweit genutzt). Hier gilt nur der GANZE Wert Nichts/-/— (mit Satzpunkt) als erledigt.
    zustand, _, inhalt = wartet_zeile("", [{"body": traeger}])
    for kennung, _, grund in offene_gruende(ticket.get("body"), [{"body": t} for t in frueher + [traeger]]) or []:
        if kennung is not None:
            return _gesperrt("S2", "Offener Grund [%s]: %s" % (kennung, grund))
    if zustand is None:
        return _gesperrt("S5", "im letzten Stand fehlt die Zeile 'Wartet auf Hans'")
    if inhalt.strip(" *_").rstrip(".").strip().lower() not in _LEER_WERTE:
        return _gesperrt("S2", "Wartet auf Hans: %s" % inhalt)
    m = _TRAEGER_SPERRE.search(traeger)
    if m:
        return _gesperrt("S4" if m.group(0).lower() == "sobald" else "S2", "'%s' im letzten Stand" % m.group(0))
    traeger, marker_fehler, _ = prueftermin_marker(traeger, ticket.get("number"))
    if marker_fehler:
        return _gesperrt("S4", marker_fehler)
    for pruefung in (_r2, _r2b):
        urteil = pruefung(traeger)
        if urteil:
            return urteil
    urteil = _r3(traeger, heute)
    if urteil:
        return urteil
    # R4: "bleibt offen" im Traeger sperrt immer; aeltere Hans-Entscheide nur ohne spaetere Aufhebung.
    if _bleibt_offen(traeger):
        return _gesperrt("S2", "'bleibt offen' im letzten Stand")
    hans_offen = False
    for t in frueher + [traeger]:
        if not _ENTSCHEID_KOPF.match(t.lstrip()):
            continue
        if _bleibt_offen(t):
            hans_offen = True
        elif _hebt_auf(t):
            hans_offen = False
    if hans_offen:
        return _gesperrt("S2", "Hans-Entscheid 'bleibt offen' ohne späteren Entscheid 'schließen' oder 'aufgehoben'")
    return URTEIL_DURCH, "", "letzter Stand ohne Offenes"
