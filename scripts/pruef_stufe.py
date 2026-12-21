#!/usr/bin/env python3
"""Pruef-Stufe (SYS-PRUEF-MASS-01, W1, Ticket #2594): Pruef-Stufe je Bau-Arbeit.

Reine Stdlib; die eine gh-Naht und das Journal-Lesen kommen aus `scripts/halte_tafel.py`.
Eine Stufe `leicht` < `mittel` < `schwer` legt fest, wie tief eine Bau-Arbeit geprueft wird.
W3: KLASSEN_SCHWELLE und PRUEFER_ZAHL sind die gemeinsame Tabelle fuer Plan/Audit.

Aufruf:
  python scripts/pruef_stufe.py vorschlagen --rueckholbar ja|nein --reichweite kaum|initiative|uebergreifend
                                         [--datei PFAD]... [--dateien-aus DATEI] [--json]
                                         [--anlass ziel-karte|initiative|neue-faehigkeit|reparatur]
      schreibt NICHTS, gibt Stufe + Grund-Satz aus (beide Antworten, ggf. Regel-Pfad-Treffer).
      Ergebnis = max(Tabelle, Untergrenze der genannten Dateien). Anlass ergaenzt nur einen Hinweis;
      JSON traegt `hinweis` immer (Text oder null), unbekannter Anlass: stderr-Zeile, weiter Exit 0.
  python scripts/pruef_stufe.py setzen <nr> --stufe S --grund TEXT [--datei PFAD]... [--dateien-aus DATEI]
      schreibt den Kommentar `Pruef-Stufe: S · Grund: TEXT`. Erlaubt, wenn keine Stufe besteht oder
      S >= bestehende Stufe UND S >= Untergrenze der genannten Dateien; sonst Exit 2 ohne Schreiben.
  python scripts/pruef_stufe.py herabsetzen <nr> --stufe S --grund TEXT
      Hans' Handgriff: nur unter die bestehende Stufe, Grund Pflicht. Zusatz `· herabgesetzt von Hans`.
  python scripts/pruef_stufe.py zeigen <nr> [--json]
      aktuelle Stufe (juengste angenommene Zeile nach `createdAt`) und Verlauf.

Fuer die Automatik: `hochstufen(nr, grund)` hebt die Stufe auf `schwer` — genau einen Kommentar,
nichts nach stdout, nichts wenn die Stufe schon `schwer` ist. Das ist der duenne Knoten des Graphen
(Loeschungs-Tor im Zweig-Diff); die Halt-Logik liest die Stufe nie.

Ablage (Journal, gelesen wie `halte_tafel.journal_lesen`, scripts/halte_tafel.py:124): je Kommentar
zaehlt nur die ERSTE Zeile, ab dem ersten Zeichen, genau
    `Pruef-Stufe: <stufe> · Grund: <grund>`
    `Pruef-Stufe: <stufe> · Grund: <grund> · herabgesetzt von Hans`  (nur herabsetzen)
Es gilt die juengste angenommene Zeile, stabil sortiert nach `createdAt`. Eine Zeile, die NIEDRIGER ist
als die bestehende Stufe, gilt nur mit dem Zusatz `· herabgesetzt von Hans`; ohne Zusatz wird sie
verworfen und in `zeigen` als "nicht angenommen" gemeldet. Gleich hoch oder hoeher gilt immer
(Hochstufen darf das Set jederzeit mit Grund). Eine Zeile, die wie eine Stufen-Zeile beginnt, aber die
Form bricht, wird ignoriert und gemeldet - nie still als Stufe gelesen.

Untergrenze (Regeln, Kern, Hooks, Skills, Werkzeug-Einstellungen = Reichweite alle Sets = `schwer`):
die Liste `REGEL_PFADE` wird per `ast` aus `scripts/graph_prototype_w_graph2.py` gelesen (dort :4204,
End-Slash = Ordner-Praefix, sonst exakter Pfad); das grosse Modul wird NICHT importiert. Dazu die
Werkzeug-Einstellung in `UNTERGRENZE_ZUSATZ` (`opencode.json`), nach derselben Normalisierung exakt.
Ist die Liste nicht lesbar, endet das Werkzeug mit Exit 2 und Ursache (fail-closed, kein Ersatzwert).
Die Dateien
kommen per `--datei` oder aus dem Block "Beruehrte Dateien" (`<!-- reno:dateien -->` ...
`<!-- /reno:dateien -->`, Muster scripts/graph_starter.py:1937) per `--dateien-aus <plan>`.

Zeitgrenzen (nicht neu erfunden): Lesen `halte_tafel.LESE_ZEIT` = 8 s, Schreiben
`halte_tafel.SCHREIB_ZEIT` = 60 s (Quelle: scripts/halte_tafel.py:67-72, dort begruendet).

Exit-Codes: 0 ok (auch `zeigen` ohne gesetzte Stufe) · 2 Abweisung oder Fehler (Formfehler, gh-Fehler,
Regel-Pfadliste nicht lesbar, Ticket nicht lesbar); bei 2 wird nichts geschrieben.
"""
import argparse
import ast
import json
import posixpath
import re
import sys
from pathlib import Path

SKRIPTE = Path(__file__).resolve().parent
REPO_ROOT = SKRIPTE.parent
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

import halte_tafel as ht  # noqa: E402  (eine gh-Naht und dasselbe Journal-Lesen, kein Nachbau)

STUFEN = ("leicht", "mittel", "schwer")
# SYS-PRUEF-MASS-01 W3: einzige Tabelle fuer Plan und Audit.
# Quelle: regel_pruef_stufe, „Klassen und Schwelle“ / „Tore je Stufe“.
# Ohne Stufe gilt schwer; feste Halte lesen diese Tabelle niemals.
KLASSEN = ("Ziel", "Nicht-rückholbar", "Pflichtfrage", "Kern", "Schaden", "Rand", "Lücke")
KLASSEN_SCHWELLE = {
    klasse: dict(zip(STUFEN, werte))
    for klasse, werte in zip(KLASSEN, (
        (True, True, True), (True, True, True), (True, True, True),
        (True, True, True), (False, True, True), (False, False, True),
        (False, False, False)))
}
PRUEFER_ZAHL = {"leicht": 1, "mittel": 2, "schwer": 2}


def klasse_normalisieren(text) -> str:
    """Unlesbare/fehlende Klasse konservativ als Kern, auch fuer Altantworten."""
    norm = str(text or "").strip().casefold().replace("ue", "ü")
    return next((k for k in KLASSEN if k.casefold() == norm), "Kern")


def bindet(klasse, stufe) -> bool:
    return KLASSEN_SCHWELLE[klasse_normalisieren(klasse)][stufe or "schwer"]


REICHWEITEN = ("kaum", "initiative", "uebergreifend")
# SYS-REGELN-RICHTUNG-01 W6: Anlass-Art, unabhaengig von Reichweite und Einstufung.
ANLAESSE = ("ziel-karte", "initiative", "neue-faehigkeit", "reparatur")
HINWEIS_A = (
    "Bei Initiative oder Ziel-Karte gehört ein Blick nach außen samt Alternativen zum eigenen Weg "
    "in aller Regel dazu, damit das Ziel nicht ohne Alternativen steht (Beispiel #3959). "
    "Das ist eine Untergrenze, keine Obergrenze; wer ihn auslässt, sagt, warum. "
    "Recherche ist erlaubt, sobald sie nützt."
)
HINWEIS_B = (
    "Bei einer neuen Fähigkeit gehört ein Blick nach außen dazu; der Fremdlösungs-Nachweis "
    "(WFB-FVE-01) gilt wie immer, damit nichts neu gebaut wird, was es schon gibt. "
    "Das ist eine Untergrenze, keine Obergrenze. Mehr Recherche ist erlaubt, sobald sie nützt."
)
HINWEISE = {"ziel-karte": HINWEIS_A, "initiative": HINWEIS_A,
            "neue-faehigkeit": HINWEIS_B, "reparatur": None}


def hinweis_fuer(anlass):
    """Optionaler Anlass an der CLI-Grenze: Text oder None, auch fuer unbekannte Werte."""
    return HINWEISE.get(anlass)


# Quelle der Regel-Pfadliste: scripts/graph_prototype_w_graph2.py:4204 (REGEL_PFADE).
REGEL_QUELLE = SKRIPTE / "graph_prototype_w_graph2.py"
# Werkzeug-Einstellung, die die Pruef-Stufen-Untergrenze zusaetzlich auf `schwer` hebt.
# Wert: exact path `opencode.json` (kein Ordner-Praefix), gleiche Normalisierung wie REGEL_PFADE.
# Quelle: Hauptplan (Einstufung) "Eine Aenderung an Regeln, Kern, Hooks, Skills oder den Einstellungen
#   des Werkzeugs ist immer schwer" + Uebergabe #2595 Punkt 2 (REGEL_PFADE fuehrt nur
#   `.claude/settings.json`, nicht `opencode.json`).
# Konsequenz: Treffer => Stufe `schwer`. Nur fuer diese Untergrenze; `REGEL_PFADE` im Graph bleibt
#   unveraendert, weil er zugleich den Regel-Halt (4) steuert (Router-Entscheid W1-E4).
UNTERGRENZE_ZUSATZ = ("opencode.json",)
KOPF = "Prüf-Stufe:"
TRENNER = "·"
ZUSATZ_HANS = "herabgesetzt von Hans"

_DATEIEN_BLOCK = re.compile(r"<!--\s*reno:dateien\s*-->(.*?)<!--\s*/reno:dateien\s*-->",
                            re.IGNORECASE | re.DOTALL)
_LISTEN_MARKER = re.compile(r"^(?:[-*+]|\d+\.)\s+")
_TABELLE_TRENNER = re.compile(r"^:?-{2,}:?$")
_ZEILE = re.compile(r"^Prüf-Stufe:\s*(%s)\s*·\s*Grund:\s*(\S.*)$" % "|".join(STUFEN))


class RegelPfadeNichtLesbar(Exception):
    """Die Regel-Pfadliste ist nicht lesbar - fail-closed statt stillem Ersatzwert."""


def stufe_index(stufe):
    """Ordnung der Stufen: Index in STUFEN (hoeher = strenger)."""
    return STUFEN.index(stufe)


def einstufen(rueckholbar, reichweite):
    """Stufe nach der Plan-Tabelle: nicht rueckholbar -> `schwer`, sonst nach Reichweite."""
    if reichweite not in REICHWEITEN:
        raise ValueError("unbekannte Reichweite %r (gueltig: %s)" % (reichweite, ", ".join(REICHWEITEN)))
    if not rueckholbar:
        return "schwer"
    return {"kaum": "leicht", "initiative": "mittel", "uebergreifend": "schwer"}[reichweite]


def regel_pfade(quelle=None):
    """REGEL_PFADE per `ast` aus der Graph-Datei: (tupel, None) oder (None, Grund).

    Kein Import des grossen Moduls. Gelesen wird die letzte Modul-Zuweisung `REGEL_PFADE`;
    fehlt sie, ist sie nicht literal oder keine Liste nicht-leerer Pfade, ist die Antwort unlesbar.
    """
    pfad = Path(quelle) if quelle is not None else REGEL_QUELLE
    try:
        baum = ast.parse(pfad.read_text(encoding="utf-8"), filename=str(pfad))
    except OSError as exc:
        return None, "Regel-Pfadliste nicht lesbar (%s): %s" % (pfad, exc)
    except UnicodeDecodeError as exc:
        return None, "Regel-Pfadliste nicht lesbar (%s): %s" % (pfad, exc)
    except SyntaxError as exc:
        return None, "Regel-Pfadliste nicht lesbar (%s): %s" % (pfad, exc)
    wert = None
    for knoten in baum.body:
        if (isinstance(knoten, ast.Assign)
                and any(isinstance(z, ast.Name) and z.id == "REGEL_PFADE" for z in knoten.targets)):
            try:
                wert = ast.literal_eval(knoten.value)
            except (ValueError, SyntaxError) as exc:
                return None, "REGEL_PFADE in %s nicht als Literal lesbar: %s" % (pfad, exc)
    if not isinstance(wert, (tuple, list)) or not wert or not all(
            isinstance(x, str) and x.strip() for x in wert):
        return None, "REGEL_PFADE in %s fehlt oder ist keine Liste nicht-leerer Pfade" % pfad
    return tuple(wert), None


def _normalisiert(pfad):
    """Pfad in Repo-Form: Vorwaerts-Schraegstriche, `.`, `..` und doppelte Trenner aufgeloest.

    Die Aufloesung laeuft VOR dem Abgleich mit `REGEL_PFADE` (Audit W1-E3): sonst entkommt
    `scripts/../AGENTS.md` dem Treffer und dieselbe Regeldatei stuende still auf `leicht`.
    Ein absoluter Pfad im Repo wird relativ; ein Pfad, der aus dem Repo herausfuehrt, bleibt in
    aufgeloester Form stehen (`_ausserhalb` wertet ihn streng). Ein End-Slash (Ordner-Angabe)
    bleibt erhalten, weil die Liste ihn als Ordner-Praefix liest.
    """
    p = str(pfad).strip().replace("\\", "/")
    ordner = p.endswith("/") and p.strip("/") != ""
    if p.startswith("/") or re.match(r"^[A-Za-z]:/", p):
        try:
            p = Path(p).resolve().relative_to(REPO_ROOT.resolve()).as_posix()
        except (ValueError, OSError):
            p = posixpath.normpath(p)  # ausserhalb des Repos: _ausserhalb wertet ihn streng
    else:
        p = posixpath.normpath(p)
    if ordner and p not in (".", "..", "/"):
        p = p.rstrip("/") + "/"
    return p


def _ausserhalb(norm_pfad):
    """Rein: zeigt ein Pfad aus `_normalisiert` aus dem Repo heraus? (absolut, Laufwerk, `..`-Flucht)"""
    return (norm_pfad == ".." or norm_pfad.startswith("../") or norm_pfad.startswith("/")
            or bool(re.match(r"^[A-Za-z]:", norm_pfad)))


def pfad_ist_regel(pfad, liste):
    """Rein: faellt der Pfad unter die Regel-Pfadliste? End-Slash = Ordner-Praefix, sonst exakt.

    Gross/klein wird verglichen (konservativ: auf Windows ist `regeln/x.md` dieselbe Datei wie
    `Regeln/x.md`; ein Treffer zu viel stuft hoeher, nie tiefer). Ein Pfad, der aus dem Repo
    herausfuehrt, gilt streng als Treffer: er kann eine Regeldatei sein und wird nie still
    `leicht` (strengere Richtung, `untergrenze` meldet ihn laut).
    """
    p = _normalisiert(pfad)
    if _ausserhalb(p):
        return True
    p = p.casefold()
    for eintrag in liste:
        e = eintrag.replace("\\", "/").casefold()
        if e.endswith("/"):
            if p.startswith(e):
                return True
        elif p == e:
            return True
    return False


def untergrenze(pfade, quelle=None):
    """Stufe, die die genannten Dateien mindestens verlangen: (stufe, [treffer]).

    `schwer`, sobald ein Pfad unter REGEL_PFADE oder unter `UNTERGRENZE_ZUSATZ` faellt, sonst `leicht`.
    Ist die Liste nicht lesbar, wird `RegelPfadeNichtLesbar` geworfen (fail-closed). Ein Pfad, der aus
    dem Repo herausfuehrt, zaehlt streng als Treffer und wird laut auf stderr gemeldet - nie still
    `leicht`.
    """
    liste, grund = regel_pfade(quelle)
    if liste is None:
        raise RegelPfadeNichtLesbar(grund)
    treffer = [str(p) for p in pfade
               if pfad_ist_regel(p, liste) or pfad_ist_regel(p, UNTERGRENZE_ZUSATZ)]
    draussen = [str(p) for p in pfade if _ausserhalb(_normalisiert(p))]
    if draussen:
        sys.stderr.write("Hinweis: Pfad fuehrt aus dem Repo heraus und wird streng als "
                         "Regel-Pfad gewertet: %s\n" % ", ".join(draussen))
    return ("schwer" if treffer else "leicht"), treffer


def zeile_lesen(body):
    """Erste Zeile eines Kommentars als Stufen-Eintrag.

    ((stufe, grund, hans), None) = gueltige Zeile · (None, None) = keine Stufen-Zeile ·
    (None, meldung) = beginnt wie eine Stufen-Zeile, bricht aber die Form (wird nie als Stufe gelesen).
    """
    erste = ((body or "").replace("\r\n", "\n").split("\n") or [""])[0].rstrip()
    if not erste.startswith(KOPF):
        return None, None
    rest, hans = erste, False
    schwanz = " " + TRENNER + " " + ZUSATZ_HANS
    if rest.endswith(schwanz):
        hans, rest = True, rest[: -len(schwanz)].rstrip()
    treffer = _ZEILE.match(rest)
    if not treffer:
        return None, "Zeile beginnt mit '%s', ist aber nicht '<stufe> · Grund: <grund>': %r" % (KOPF, erste[:160])
    return (treffer.group(1), treffer.group(2).strip(), hans), None


def journal_lesen(kommentare):
    """(stufe|None, [verlauf], [meldungen]) aus den Kommentaren eines Tickets.

    `verlauf` je gueltiger Zeile: stufe, grund, zeit, herabgesetzt, angenommen, hinweis.
    Eine Absenkung ohne Zusatz wird verworfen (angenommen=False) und gemeldet; die Stufe bleibt.
    """
    stand = None
    verlauf, meldungen = [], []
    # Reihenfolge der API ist zeitlich; sortiert wird stabil nach createdAt, damit "juengste gilt" nie raet.
    for k in sorted(kommentare, key=lambda c: str(c.get("createdAt") or "")):
        zeit = str(k.get("createdAt") or "")
        eintrag, fehler = zeile_lesen(k.get("body"))
        if fehler:
            meldungen.append("Kommentar %s ignoriert: %s" % (zeit[:10] or "?", fehler))
            continue
        if eintrag is None:
            continue
        stufe, grund, hans = eintrag
        angenommen, hinweis = True, None
        if stand is not None and stufe_index(stufe) < stufe_index(stand) and not hans:
            angenommen = False
            hinweis = "nicht angenommen: niedriger als %s ohne Zusatz '%s'" % (stand, ZUSATZ_HANS)
            meldungen.append("Pruef-Stufe-Zeile (%s): %s auf %s %s" % (zeit[:10] or "?", stand, stufe, hinweis))
        if angenommen:
            stand = stufe
        verlauf.append({"stufe": stufe, "grund": grund, "zeit": zeit, "herabgesetzt": hans,
                        "angenommen": angenommen, "hinweis": hinweis})
    return stand, verlauf, meldungen


def block_pfade(text):
    """Pfade aus allen Bloecken "Beruehrte Dateien" (`<!-- reno:dateien -->` ... `<!-- /reno:dateien -->`).

    Eine Zeile = ein Pfad; Listen-Marker und Backticks werden entfernt, in Markdown-Tabellen zaehlt die
    erste Zelle. Zeilen, die nicht wie ein Pfad aussehen (weder `/` noch `.`), entfallen.
    Grenze (ungemessen): ein Pfad mit Leerzeichen wird nicht erkannt - Repo-Pfade tragen keine.
    """
    pfade = []
    for block in _DATEIEN_BLOCK.findall(text or ""):
        for zeile in block.replace("\r\n", "\n").split("\n"):
            z = zeile.strip()
            if not z:
                continue
            if z.startswith("|"):
                zellen = [c.strip() for c in z.strip("|").split("|")]
                z = zellen[0] if zellen else ""
                if _TABELLE_TRENNER.match(z):
                    continue
            z = _LISTEN_MARKER.sub("", z).strip().strip("`").strip()
            if not z:
                continue
            pfad = z.split()[0].strip("`,;:")
            if "/" in pfad or "." in pfad:
                pfade.append(pfad)
    return pfade


def dateien_aus(datei):
    """Block "Beruehrte Dateien" einer Datei lesen: ([pfade], [meldungen]) oder (None, [Grund]).

    Fehlt der Block, nennt er nichts (Muster graph_starter._dateien_block_text: "Ein fehlender Block
    nennt nichts") - leere Liste plus laute Meldung, kein Fehler. Nicht lesbar = Fehler (fail-closed).
    """
    pfad = Path(datei)
    try:
        text = pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return None, ["Datei %s nicht lesbar: %s" % (datei, exc)]
    if not _DATEIEN_BLOCK.search(text):
        return [], ["Datei %s hat keinen Block 'Beruehrte Dateien' (<!-- reno:dateien -->): keine Datei gelesen"
                    % datei]
    return block_pfade(text), []


def grund_pruefen(roh):
    """(grund, None) oder (None, Fehlertext). Form: einzeilig, mindestens ein Wort, ohne den Hans-Zusatz."""
    grund = " ".join(str(roh or "").split())
    if not grund:
        return None, "Grund fehlt oder ist leer"
    if not re.search(r"[0-9A-Za-zÄÖÜäöüß]", grund):
        return None, "Grund ist formwidrig (kein Wort): %r" % grund
    if ZUSATZ_HANS in grund:
        return None, ("Grund darf den Zusatz '%s' nicht enthalten (er entscheidet beim Lesen, ob die Zeile "
                      "als Herabsetzung gilt)" % ZUSATZ_HANS)
    return grund, None


def _kommentar(stufe, grund, hans=False):
    """Kommentar-Text: genau eine Zeile (nur die erste Zeile zaehlt als Journal-Zeile)."""
    zeile = "%s %s %s Grund: %s" % (KOPF, stufe, TRENNER, grund)
    if hans:
        zeile += " %s %s" % (TRENNER, ZUSATZ_HANS)
    return zeile


def _nr_pruefen(roh):
    nr = str(roh).strip().lstrip("#")
    return nr if nr.isdigit() else None


def _fehler(meldungen):
    for m in meldungen:
        print("FEHLER: " + m, file=sys.stderr)


def _pfade_sammeln(args):
    """(--datei ... plus --dateien-aus): ([pfade], [meldungen]) oder (None, [grund])."""
    pfade = list(args.datei)
    meldungen = []
    if args.dateien_aus:
        gelesen, m = dateien_aus(args.dateien_aus)
        if gelesen is None:
            return None, m
        pfade += gelesen
        meldungen += m
    return pfade, meldungen


def _grund_satz(rueckholbar, reichweite, tabelle, ug, treffer, anzahl_dateien):
    """Der Grund-Satz fuer `vorschlagen`: beide Antworten, Tabelle, Untergrenze, Treffer."""
    if treffer:
        unten = "%s (Regel-Pfad getroffen: %s)" % (ug, ", ".join(treffer))
    else:
        unten = "%s (keine der %d genannten Dateien ist ein Regel-Pfad)" % (ug, anzahl_dateien)
    return " · ".join(["Rückholbar: %s" % ("ja" if rueckholbar else "nein"),
                       "Reichweite: %s" % reichweite,
                       "Tabelle: %s" % tabelle,
                       "Untergrenze: " + unten])


def _schreiben(nr, text):
    """Kommentar schreiben (Naht `halte_tafel._gh`): (True, None) oder (False, Grund). Keine Wiederholung."""
    import absender_vormerkung
    _, grund = ht._gh(["issue", "comment", str(nr), "--body-file", "-"], ht.SCHREIB_ZEIT, eingabe=absender_vormerkung.mit_sitzungsmarke(text))
    return (True, None) if grund is None else (False, grund)


def _ticket_stand(nr, was):
    """(stufe, verlauf, meldungen, fehler): `fehler` ist None oder [Grund] bei nicht lesbarem Ticket
    (fail-closed: dann wird nichts entschieden und nichts geschrieben)."""
    daten, grund = ht.ticket_lesen(nr, ht.LESE_ZEIT)
    if daten is None:
        return None, [], [], ["Ticket #%s nicht lesbar, nichts geschrieben (%s): %s" % (nr, was, grund)]
    stand, verlauf, meldungen = journal_lesen(daten["comments"])
    return stand, verlauf, meldungen, None


def hochstufen(nr, grund):
    """Stufe am Ticket auf `schwer` heben — nur, wenn sie es noch nicht ist.

    Der duenne Aufruf der Automatik (Graph): liest den Stand, schreibt bei Bedarf genau EINEN
    Kommentar und gibt nichts nach stdout (der Aufrufer meldet). Kein Herabsetzen - das bleibt
    Hans' Handgriff (`herabsetzen`). Rueckgabe `(stand, geschrieben, meldung)`:
      stand       — Stufe VOR dem Aufruf (None = keine Zeile am Ticket)
      geschrieben — True, wenn der Kommentar geschrieben wurde
      meldung     — None oder Klartext (Nummer/Grund formwidrig, Ticket nicht lesbar,
                    Schreiben fehlgeschlagen); dann wurde nichts geschrieben.
    """
    sauber_nr = _nr_pruefen(nr)
    if sauber_nr is None:
        return None, False, "Ticket-Nummer %r ist keine Zahl" % (nr,)
    sauber, fehler = grund_pruefen(grund)
    if fehler:
        return None, False, fehler
    stand, _, _, ticket_fehler = _ticket_stand(sauber_nr, "hochstufen")
    if ticket_fehler:
        return None, False, "; ".join(ticket_fehler)
    if stand is not None and stufe_index(stand) >= stufe_index("schwer"):
        return stand, False, None
    geschrieben, gh_grund = _schreiben(sauber_nr, _kommentar("schwer", sauber))
    if not geschrieben:
        return stand, False, "Kommentar an #%s nicht geschrieben: %s" % (sauber_nr, gh_grund)
    return stand, True, None


def cmd_vorschlagen(args):
    pfade, meldungen = _pfade_sammeln(args)
    if pfade is None:
        _fehler(meldungen)
        return 2
    for m in meldungen:
        print("Hinweis: " + m, file=sys.stderr)
    try:
        ug, treffer = untergrenze(pfade)
    except RegelPfadeNichtLesbar as exc:
        _fehler([str(exc)])
        return 2
    rueckholbar = args.rueckholbar == "ja"
    tabelle = einstufen(rueckholbar, args.reichweite)
    stufe = max(tabelle, ug, key=stufe_index)
    grund = _grund_satz(rueckholbar, args.reichweite, tabelle, ug, treffer, len(pfade))
    hinweis = hinweis_fuer(args.anlass)
    if args.anlass is not None and args.anlass not in ANLAESSE:
        print(f"Hinweis: Anlass {args.anlass!r} unbekannt (gültig: {', '.join(ANLAESSE)}); "
              "kein Aufwand-Hinweis", file=sys.stderr)
    if args.json:
        print(json.dumps({"stufe": stufe, "grund": grund, "tabelle": tabelle, "untergrenze": ug,
                          "treffer": treffer, "dateien": [str(p) for p in pfade],
                          "hinweis": hinweis}, ensure_ascii=False))
    else:
        print("Stufe: %s" % stufe)
        print("Grund: %s" % grund)
        if hinweis is not None:
            print(f"Hinweis: {hinweis}")
    return 0


def cmd_setzen(args):
    fehler = []
    nr = _nr_pruefen(args.nr)
    if nr is None:
        fehler.append("Ticket-Nummer '%s' ist keine Zahl" % args.nr)
    grund, g = grund_pruefen(args.grund)
    if g:
        fehler.append(g)
    pfade, meldungen = _pfade_sammeln(args)
    if pfade is None:
        fehler += meldungen
    if fehler:
        _fehler(fehler)
        print("Nichts geschrieben.", file=sys.stderr)
        return 2
    for m in meldungen:
        print("Hinweis: " + m, file=sys.stderr)
    stand, _, journal_meldungen, ticket_fehler = _ticket_stand(nr, "setzen")
    if ticket_fehler:
        _fehler(ticket_fehler)
        return 2
    for m in journal_meldungen:
        print("Hinweis: " + m, file=sys.stderr)
    try:
        ug, treffer = untergrenze(pfade)
    except RegelPfadeNichtLesbar as exc:
        _fehler([str(exc)])
        print("Nichts geschrieben.", file=sys.stderr)
        return 2
    zu_niedrig = []
    if stand is not None and stufe_index(args.stufe) < stufe_index(stand):
        zu_niedrig.append("die bestehende Stufe ist %s" % stand)
    if stufe_index(args.stufe) < stufe_index(ug):
        zu_niedrig.append("die Untergrenze der genannten Dateien ist %s%s"
                          % (ug, (" (Treffer: %s)" % ", ".join(treffer)) if treffer else ""))
    if zu_niedrig:
        _fehler(["Stufe %s ist mit `setzen` nicht erlaubt: %s." % (args.stufe, "; ".join(zu_niedrig))])
        print("herunter nur als Hans' Handgriff: python scripts/pruef_stufe.py herabsetzen %s --stufe %s "
              "--grund \"<Grund>\"" % (nr, args.stufe), file=sys.stderr)
        print("Nichts geschrieben.", file=sys.stderr)
        return 2
    geschrieben, gh_grund = _schreiben(nr, _kommentar(args.stufe, grund))
    if not geschrieben:
        _fehler(["Kommentar an #%s nicht geschrieben: %s" % (nr, gh_grund)])
        return 2
    print("Pruef-Stufe an #%s geschrieben: %s" % (nr, args.stufe))
    return 0


def cmd_herabsetzen(args):
    fehler = []
    nr = _nr_pruefen(args.nr)
    if nr is None:
        fehler.append("Ticket-Nummer '%s' ist keine Zahl" % args.nr)
    grund, g = grund_pruefen(args.grund)
    if g:
        fehler.append(g)
    if fehler:
        _fehler(fehler)
        print("Nichts geschrieben.", file=sys.stderr)
        return 2
    stand, _, journal_meldungen, ticket_fehler = _ticket_stand(nr, "herabsetzen")
    if ticket_fehler:
        _fehler(ticket_fehler)
        return 2
    for m in journal_meldungen:
        print("Hinweis: " + m, file=sys.stderr)
    if stand is None:
        _fehler(["#%s hat keine Pruef-Stufe; herabsetzen braucht eine bestehende Stufe "
                 "(neu festlegen: `setzen`)." % nr])
        print("Nichts geschrieben.", file=sys.stderr)
        return 2
    if stufe_index(args.stufe) >= stufe_index(stand):
        _fehler(["Stufe %s ist nicht niedriger als die bestehende Stufe %s; zum Hochsetzen `setzen`."
                 % (args.stufe, stand)])
        print("Nichts geschrieben.", file=sys.stderr)
        return 2
    geschrieben, gh_grund = _schreiben(nr, _kommentar(args.stufe, grund, hans=True))
    if not geschrieben:
        _fehler(["Kommentar an #%s nicht geschrieben: %s" % (nr, gh_grund)])
        return 2
    print("Pruef-Stufe an #%s herabgesetzt: %s (Hans' Handgriff)" % (nr, args.stufe))
    return 0


def cmd_zeigen(args):
    nr = _nr_pruefen(args.nr)
    if nr is None:
        _fehler(["Ticket-Nummer '%s' ist keine Zahl" % args.nr])
        return 2
    stand, verlauf, meldungen, ticket_fehler = _ticket_stand(nr, "zeigen")
    if ticket_fehler:
        _fehler(ticket_fehler)
        return 2
    if args.json:
        print(json.dumps({"ticket": nr, "stufe": stand, "verlauf": verlauf, "meldungen": meldungen},
                         ensure_ascii=False))
        for m in meldungen:
            print("WARNUNG: " + m, file=sys.stderr)
        return 0
    if stand is None:
        print("Ticket #%s: keine Pruef-Stufe gesetzt." % nr)
    else:
        print("Ticket #%s: Pruef-Stufe %s" % (nr, stand))
    if not verlauf:
        print("Verlauf: keine Pruef-Stufe-Zeile am Ticket.")
    for e in verlauf:
        zeile = "%s · %s · Grund: %s · herabgesetzt: %s" % (
            e["zeit"], e["stufe"], e["grund"], "ja" if e["herabgesetzt"] else "nein")
        if not e["angenommen"]:
            zeile += " · NICHT ANGENOMMEN (%s)" % e["hinweis"]
        print(zeile)
    for m in meldungen:
        print("WARNUNG: " + m, file=sys.stderr)
    return 0


def _argumente(p):
    """Datei-Quellen fuer `vorschlagen` und `setzen`: --datei (mehrfach) und --dateien-aus (ein Plan)."""
    p.add_argument("--datei", action="append", default=[], metavar="PFAD",
                   help="beruehrte Datei (mehrfach moeglich)")
    p.add_argument("--dateien-aus", metavar="DATEI",
                   help="Block 'Beruehrte Dateien' aus dieser Datei lesen")


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    p = argparse.ArgumentParser(prog="pruef_stufe.py", description="Pruef-Stufe je Bau-Arbeit")
    sub = p.add_subparsers(dest="befehl", required=True)
    v = sub.add_parser("vorschlagen", help="Stufe vorschlagen (schreibt nichts)")
    v.add_argument("--rueckholbar", choices=("ja", "nein"), required=True)
    v.add_argument("--reichweite", choices=REICHWEITEN, required=True)
    v.add_argument("--anlass", default=None, metavar="ANLASS",
                   help=f"Art des Vorhabens ({'|'.join(ANLAESSE)}), nicht Reichweite; "
                   "ergaenzt nur einen Aufwand-Hinweis")
    _argumente(v)
    v.add_argument("--json", action="store_true")
    v.set_defaults(fn=cmd_vorschlagen)
    s = sub.add_parser("setzen", help="Stufe setzen oder hochsetzen (Kommentar am Ticket)")
    s.add_argument("nr")
    s.add_argument("--stufe", choices=STUFEN, required=True)
    s.add_argument("--grund")  # Form prueft grund_pruefen: fehlt/leer/formwidrig = Exit 2 ohne Schreiben
    _argumente(s)
    s.set_defaults(fn=cmd_setzen)
    h = sub.add_parser("herabsetzen", help="Stufe herabsetzen (nur Hans' Handgriff)")
    h.add_argument("nr")
    h.add_argument("--stufe", choices=STUFEN, required=True)
    h.add_argument("--grund")  # Form prueft grund_pruefen: fehlt/leer/formwidrig = Exit 2 ohne Schreiben
    h.set_defaults(fn=cmd_herabsetzen)
    z = sub.add_parser("zeigen", help="aktuelle Stufe und Verlauf")
    z.add_argument("nr")
    z.add_argument("--json", action="store_true")
    z.set_defaults(fn=cmd_zeigen)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
