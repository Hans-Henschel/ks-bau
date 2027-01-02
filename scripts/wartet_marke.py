#!/usr/bin/env python3
"""Wartet-Marke (Ticket #1083, W-TS-10): die Marke `wartet-auf-hans` folgt der juengsten Zeile "Wartet auf Hans".

  python scripts/wartet_marke.py                    gleicht alle offenen Tickets ab
  python scripts/wartet_marke.py --nr 1083          gleicht genau ein Ticket ab (geschlossen: beide Marken ab NETZ_AB)
  python scripts/wartet_marke.py --abnahme-berechtigt --nr 1083   liest frisch: ja/nein fuer den Action-Weg
  python scripts/wartet_marke.py --abnahme-pruefen --nr 1083      prueft die Abnahme nach der Action
  python scripts/wartet_marke.py --nur-zeigen       zeigt, was sich aendern wuerde, und setzt nichts
  python scripts/wartet_marke.py --repo OWNER/REPO  gh spricht mit diesem Repo statt mit dem des Arbeitsordners
  python scripts/wartet_marke.py --geschlossene --nur-zeigen  Ruecknahme-Liste fuer EINEN Kommentar an #5005
  python scripts/wartet_marke.py --geschlossene --liste-kommentar 123  nur diesen Schnappschuss bereinigen

E4: stdout von --geschlossene --nur-zeigen unveraendert als Kommentar an #5005 veroeffentlichen.
Der Lauf liest dessen numerische Kommentar-ID im gewaehlten Repo, unabhaengig von NETZ_AB.
Nur aufgelistete Marken geschlossener Tickets werden entfernt; Abweichungen bleiben laut stehen.
Nach Fehlern an mehr als einem Ticket wird ohne Wiederholung gestoppt.

Lesung (`offene_gruende`): Ticket-Text zuerst, Kommentare alt nach neu. Die juengste Stand-Zeile gewinnt;
benannte Gruende bleiben bis zu ihrer ausdruecklichen Erledigung offen. `Wieder offen` oeffnet sie erneut.
Grund-Statuszeilen gelten in Vertragsreihenfolge: Ticket-Text zuerst, danach Kommentare alt nach neu.
`Nichts` erledigt nur den Stand, niemals benannte Gruende oder alte Graph-Abbruch-Halte im Ticket-Text.

Abgleich: offen -> Marke setzen . nichts -> Marke entfernen . keine Zeile -> nichts aendern; traegt das Ticket
die Marke trotzdem, wird es laut gemeldet ("Marke ohne Zeile"). Eine fehlende Zeile kann eine echte, schlecht
notierte Hans-Frage sein; das Werkzeug versteckt sie nicht. Zusatz-Hinweis: Abschnitt im Text offen, juengster
Kommentar sagt "Nichts" - dieser Widerspruch bleibt bei geaendertem freien Stand oder unbekannter Geschichte
sichtbar, ist aber kein eigener Lande-Halt. Belegt nach dem Kommentar geaenderter Stand gewinnt (E3).
Traegt das Ticket `grund:aktivierung` als einzigen `grund:`-Wert, nimmt der Abgleich `wartet-auf-hans` nie ab
und meldet kein "Marke ohne Zeile"; `ticket_sitzung landen` nimmt beide Marken nach der Landung ab (#1146).
Liegt daneben ein weiterer `grund:`-Wert, gilt die Ausnahme nicht (einziger Grund, wie `_ticket_lage`).

Eigenstaendig: importiert weder `ticket_sitzung` noch `wurzeln`; `welle_merge` liefert nur TICKET_REPO (laeuft auf jedem Runner,
auch im GitHub-Workflow `.github/workflows/ks-wartet-marke.yml`). Netz nur ueber die gelieferte gh-Funktion;
das CLI bringt eine eigene mit (60 s Zeitlimit je Aufruf, kein Wiederholen, jeder Fehler laut).

Exit-Codes: 0 ohne Fehlschlag . 1 bei Lese-Fehler, Abbruch an der Obergrenze oder mindestens einem
fehlgeschlagenen Setzen/Entfernen.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from start_hilfe import verborgen_kwargs

# Testsperre (Muster `board_abgleich.SPERR_VARIABLE`): Ist diese Umgebungsvariable gesetzt, laeuft kein Abgleich
# (weder Lesen noch Setzen) - `abgleichen` endet laut mit ValueError, bevor `gh` gerufen wird. `tests/conftest.py`
# setzt sie fuer jeden Testlauf, auch fuer Unterprozesse (Umgebung wird vererbt); nur die Abgleich-Tests holen
# den Abgleich gezielt zurueck. Im Produktivlauf ist sie nie gesetzt. Grund: jeder Test, der `ticket_sitzung.py`
# startet, erreichte sonst ueber `_board_abgleich` echte Tickets und setzte echte Marken.
SPERR_VARIABLE = "KS_WARTET_MARKE_GESPERRT"

MARKE = "wartet-auf-hans"
GESCHLOSSEN_MARKEN = (MARKE, "laeuft")
# Wert: 2026-12-21T12:16:00Z (UTC) | Quelle: gesetzt 2026-12-21, bleibt (Form wie `_zeit()` sie liest).
# Folge: Tickets, die zwischen Stichtag und Merge schliessen, nimmt das Netz mit lauter Spur ab;
# Netz und Einzelticket-Zweig nehmen nur ab diesem Zeitpunkt Geschlossenes ab, der Altbestand bleibt allein E4
# mit Rücknahme-Liste.
NETZ_AB = "2026-12-21T12:16:00Z"
# Anzeige, kein Bearbeitungsdeckel: Plan E1 Beispiel 4, hoechstens zehn Altnummern.
ALT_ANZEIGE = 10
# Wert: grund:aktivierung | Quelle: ticket_sitzung._ticket_lage / projekt_einrichten.py |
# Folge: Wartet-Marke bleibt bis zur Landung, keine Warnung bei fehlender Wartet-Zeile (#1146).
GRUND_AKTIVIERUNG = "grund:aktivierung"

# Zeitlimit je gh-Aufruf im CLI: 60 s | Quelle: gleicher Wert wie `ticket_sitzung.GH_ZEITLIMIT` |
# Folge: haengt gh laenger, endet der Lauf laut (Exit 1), es wird nicht wiederholt.
GH_ZEITLIMIT = 60

# Obergrenze der Ticket-Liste: 1000 | Quelle: heute 146 offene Tickets (Messung 2026-11-02, Plan-Doc
# MEMO_W-TS-10_Wartet-Marke.md Entscheid 1) | Folge: liefert gh genau 1000, bricht der Abgleich laut ab und
# aendert nichts, statt mit einer womoeglich abgeschnittenen Liste Marken zu setzen oder zu nehmen.
LISTE_GRENZE = 1000
# E214: 20 Tickets je GraphQL-Seite | Router-Messung 2026-12-03:
# 163 Tickets, 15,4 s, 4,6 MB, 8 Tickets >100 Kommentare. Folge: etwa 9 Seiten;
# fehlende Seiten sind ein lauter Listenfehler, kein Wechsel des Abrufwegs.
TICKET_SEITE = 20
# GitHub-Verbindungsfenster: Labels 50 (E210), Kommentare 100 (E214).
# Folge: Label-Überlauf ist ein Lesefehler; nur >100 Kommentare erfordern eine
# vollständige Einzelansicht, damit auch alte Wartet-Zeilen erhalten bleiben.
LABEL_GRENZE, KOMMENTAR_GRENZE = 50, 100

_ABSCHNITT = re.compile(r"^##\s+Wartet auf Hans\b", re.IGNORECASE)
# Auch fett: `**Wartet auf Hans:** ...`.
_ZEILE = re.compile(r"^\s*\**\s*Wartet auf Hans\**\s*:\s*\**\s*(.*?)\s*$", re.IGNORECASE)
_TRENNER = re.compile(r"^\s*-{3,}\s*$")
_GRUND = re.compile(r"^\[([A-Za-z0-9_.:-]+)\]\s*(.*)$")
_ALT_HALT = re.compile(r"^Graph-Abbruch (\S+):\s*(.*)$")
# E2b (#5107): Auto-Stand der FERTIG-Meldung (`nachzug._abschluss_stand`): Kopf + Quelle-Zeile. Kopie der Form in
# `nachzug.AUTO_STAND_KOPF`/`AUTO_STAND_QUELLE` (Vertragstest `test_5107_t15`); gefaelschte Form gilt als Hand-Stand.
_AUTO_KOPF = re.compile(r"^## Stand \d{4}-\d{2}-\d{2} \(ticket-\d+\) — fertig gemeldet\s*$")
_AUTO_QUELLE = "Quelle: FERTIG-Meldung (nachzug)"
# AB-1 (#6418): Volle Bilanz unter dem Auto-Stand. Diese Datei ist die einzige Stelle der Form: Trennzeile, dann
# jede Zeile des FERTIG-Texts als Zitat (`> ` davor, zwei Leerzeichen dahinter; leere Zeile = `>`).
BILANZ_TRENNER = "<!-- ks-bilanz ticket-%s -->"
_BILANZ_TRENNER = re.compile(r"^<!-- ks-bilanz ticket-\d+ -->\s*$")
_GRUND_STATUS = re.compile(r"^\s*(Erledigt|Wieder offen):\s*([A-Za-z0-9_.:-]+(?:\s*,\s*[A-Za-z0-9_.:-]+)*)\s*(?:\(.*)?$", re.IGNORECASE)

OFFEN = "offen"
NICHTS = "nichts"

ORT_KOMMENTAR = "juengster Kommentar mit Wartet-Zeile"
ORT_ABSCHNITT = "Abschnitt 'Wartet auf Hans' im Ticket-Text"


def ist_auto_stand(body):
    """True: erste Zeile = Auto-Stand-Kopf und zweite Zeile = `Quelle: FERTIG-Meldung (nachzug)`."""
    zeilen = _zeilen((body or "").lstrip())
    return (len(zeilen) >= 2 and _AUTO_KOPF.match(zeilen[0]) is not None
            and zeilen[1].strip() == _AUTO_QUELLE)


def als_zitat(text):
    """Zitat-Zeilen eines Wortlauts (`> ` davor, zwei Leerzeichen dahinter; leere Zeile = `>`)."""
    return ["> %s  " % z if z else ">" for z in _zeilen(text)]


def aus_zitat(zeile):
    """Umkehrung von `als_zitat` fuer eine Zeile, die mit `>` beginnt."""
    return zeile[2:].removesuffix("  ") if zeile.startswith("> ") else zeile[1:]


def bilanz_anhaengen(stand, nr, wortlaut):
    """Auto-Stand + Trennzeile + FERTIG-Text als Zitat; Umkehrung: `bilanz_abtrennen`."""
    return "\n".join([stand, BILANZ_TRENNER % nr, *als_zitat(wortlaut)])


def bilanz_abtrennen(text):
    """(Stand ohne Bilanz, Bilanz-Wortlaut oder None). Getrennt wird nur in einem echten Auto-Stand, sonst koennte
    jeder Kommentar Text vor der Gegenprobe verstecken. Bilanz sind nur die Zitatzeilen direkt nach der Trennzeile;
    alles danach (Sitzungs-Endmarke, Nachtraege) bleibt beim Stand und wird weiter gelesen."""
    if not ist_auto_stand(text):
        return text, None
    zeilen = _zeilen(text)
    start = next((i for i, z in enumerate(zeilen) if _BILANZ_TRENNER.match(z)), None)
    if start is None:
        return text, None
    ende = start + 1
    while ende < len(zeilen) and zeilen[ende].startswith(">"):
        ende += 1
    bilanz = [aus_zitat(z) for z in zeilen[start + 1:ende]]
    return "\n".join(zeilen[:start] + zeilen[ende:]), "\n".join(bilanz) if bilanz else None


def grund_kennungen(body):
    """Kennungen der benannten Gruende (`Wartet auf Hans: [kennung] ...`) in EINEM Kommentartext."""
    kennungen = []
    for z in _zeilen(bilanz_abtrennen(body)[0]):
        m = _ZEILE.match(z)
        grund = _GRUND.match(m.group(1).strip("* ").strip()) if m else None
        if grund:
            kennungen.append(grund.group(1))
    return kennungen


def _zustand(inhalt):
    return NICHTS if inhalt.strip().lower().startswith("nichts") else OFFEN


def _zeilen(text):
    return (text or "").replace("\r\n", "\n").split("\n")


def _kommentar_zeile(kommentare, *, nur_frei=False):
    """(Inhalt) der ersten Wartet-Zeile im juengsten Kommentar, der eine traegt; None = kein Kommentar traegt eine.
    `kommentare` kommt alt -> neu (wie von gh). Auto-Staende (E2b) zaehlen nicht."""
    for k in reversed(list(kommentare or [])):
        if ist_auto_stand((k or {}).get("body")):
            continue
        for z in _zeilen((k or {}).get("body")):
            m = _ZEILE.match(z)
            if not m:
                continue
            inhalt = m.group(1).strip("* ").strip()
            # Nur Inhalt in derselben Zeile zaehlt: "Wartet auf Hans:" ohne Text ist keine Zeile (keine
            # Folgezeilen-Suche - sonst wuerde z. B. "Stand: fertig" zur Hans-Frage; Audit #1083).
            if inhalt and not (nur_frei and _GRUND.match(inhalt)):
                return inhalt
    return None


def _abschnitt(body):
    """Inhalt des ersten Abschnitts `## Wartet auf Hans...` im Text (HTML-Kommentare entfernt) oder None
    (kein Abschnitt oder leer)."""
    text = re.sub(r"<!--.*?-->", "", (body or "").replace("\r\n", "\n"), flags=re.DOTALL)
    zeilen = text.split("\n")
    start = next((i for i, z in enumerate(zeilen) if _ABSCHNITT.match(z.strip())), None)
    if start is None:
        return None
    inhalt = []
    for z in zeilen[start + 1:]:
        if z.lstrip().startswith("##") or _TRENNER.match(z):
            break
        inhalt.append(z)
    return "\n".join(inhalt).strip() or None


def freier_stand(abschnitt):
    """Freie Stand-Zeilen, ohne Gruende, Statuszeilen und Graph-Halte; leer ist bekannt leer."""
    return "\n".join(z.strip() for z in _zeilen(abschnitt)
                     if z.strip() and not _GRUND.match(z.strip()) and not _ALT_HALT.match(z.strip())
                     and not _GRUND_STATUS.match(z))


def _neue_freie_zeilen(abschnitt, vorher):
    """Offene freie Zeilen, die im Vorher-Stand fehlen; beantworteter Gesamtstand bleibt Nichts."""
    stand = freier_stand(abschnitt)
    if _zustand(stand) == NICHTS:
        return ""
    alte = set(_zeilen(freier_stand(vorher))) if vorher is not None else set()
    return "\n".join(z for z in _zeilen(stand)
                     if z and z not in alte and _zustand(z) == OFFEN)


def _zeit(wert):
    """GitHub-Zeit als vergleichbarer Zeitpunkt; fehlend/falsch ist unbekannt."""
    try:
        zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        return zeit if zeit.tzinfo is not None else None
    except (AttributeError, TypeError, ValueError):
        return None


def _stand_kommentar(kommentare):
    """Traeger der juengsten Nicht-Auto-Wartet-Zeile (gleiche Auswahl wie _kommentar_zeile)."""
    return next((k for k in reversed(list(kommentare or []))
                 if _kommentar_zeile([k], nur_frei=True) is not None), None)


class Historie(list):
    """Text-Fassungen samt Zeitbeleg des massgeblichen Kommentars aus demselben Abruf."""

    def __init__(self, fassungen, kommentar_id=None, kommentar_zeit=None):
        super().__init__(fassungen)
        self.kommentar_id = kommentar_id
        self.kommentar_zeit = kommentar_zeit


def historie_lesen(gh, nr, kommentar=None):
    """Vollstaendige Fassungen als (editedAt, Abschnitt), None bei externer Leseluecke.

    Grenze 100: Plan E3 / GitHub-Verbindungsfenster; mehr Fassungen bleiben unbekannt.
    `diff` enthaelt den vollen Text, einschliesslich der Ausgangsfassung (#4852, 2026-12-20).
    """
    query = '''query($owner: String!, $repo: String!, $nr: Int!) {
      repository(owner: $owner, name: $repo) { issue(number: $nr) {
        body createdAt userContentEdits(first:100) { totalCount nodes { editedAt diff } }
      } }
    }'''
    # gh issue view liefert kein updatedAt. Den ausgewaehlten Kommentar per globaler
    # Knoten-ID im SELBEN Abruf lesen; keine zweite Verbindung und keine Kommentar-Kappe.
    kommentar_id = kommentar.get("id") if kommentar else None
    argumente = []
    if kommentar_id:
        query = query.replace("$nr: Int!", "$nr: Int!, $kommentar: ID!")
        query = query.rsplit("}", 1)[0] + " kommentar: node(id: $kommentar) { ... on IssueComment { id updatedAt } } }"
        argumente = ["-f", "kommentar=" + kommentar_id]
    from welle_merge import TICKET_REPO
    owner, repo = (getattr(gh, "repo", None) or TICKET_REPO).split("/")
    try:
        daten = _json(gh, "api", "graphql", "-F", "owner=" + owner, "-F", "repo=" + repo,
                      "-F", "nr=" + str(nr), *argumente, "-f", "query=" + query)
        if daten.get("errors"):
            return None
        issue = daten["data"]["repository"]["issue"]
        edits = issue["userContentEdits"]
        anzahl, nodes = edits["totalCount"], edits["nodes"]
        if type(anzahl) is not int or not 0 <= anzahl <= 100 or not isinstance(nodes, list) or len(nodes) != anzahl:
            return None
        if not nodes:
            nodes = [{"editedAt": issue["createdAt"], "diff": issue["body"]}]
        if any(_zeit(n["editedAt"]) is None or not isinstance(n["diff"], str) for n in nodes):
            return None
        gelesen = daten["data"].get("kommentar")
        kommentar_zeit = (gelesen.get("updatedAt") if isinstance(gelesen, dict)
                          and gelesen.get("id") == kommentar_id else None)
        return Historie(sorted(((n["editedAt"], _abschnitt(n["diff"])) for n in nodes),
                               key=lambda n: _zeit(n[0])), kommentar_id, kommentar_zeit)
    except (SystemExit, OSError, ValueError, KeyError, TypeError, AttributeError):
        return None  # externe API-Grenze: heutige Reihenfolge und Warnung bleiben erhalten


def historie_fuer(gh, nr, body, kommentare):
    """Nur textliche Kandidaten kosten einen GraphQL-Aufruf, alle Verbraucher nutzen dieselbe Auswahl."""
    return (historie_lesen(gh, nr, _stand_kommentar(kommentare))
            if nr is not None and widerspruch(body, kommentare) else None)


def _fassung_vor(historie, zeit):
    grenze = _zeit(zeit)
    if historie is None or grenze is None:
        return None
    davor = [(t, a) for t, a in historie if _zeit(t) <= grenze]
    return max(davor, key=lambda n: _zeit(n[0])) if davor else None


def abschnitt_vor(gh, nr, zeit):
    """Freier Stand der letzten Fassung <= Kommentarzeit; None bedeutet unbekannt, nicht leer."""
    fassung = _fassung_vor(historie_lesen(gh, nr), zeit)
    return freier_stand(fassung[1]) if fassung is not None else None


def _freier_vergleich(historie, kommentare, zeit=None):
    """(neue offene Zeilen oder None bei unbekannt, Vorher-Fassung).

    Eine Regel (E3 / Runde 13): Vorher <= createdAt, Jetzt = juengste Fassung.
    Ein bearbeiteter Kommentar mit Fassung im Bearbeitungsfenster ist unbekannt.
    Fehlendes/unlesbares updatedAt gilt als unbearbeitet (benannte Grenze).
    `historie_lesen` bildet nie bearbeiteten Text als Anlage-Fassung ab.
    """
    kommentar = _stand_kommentar(kommentare)
    if not historie or kommentar is None:
        return None, None
    bearbeitet = kommentar.get("updatedAt")
    if isinstance(historie, Historie):
        if kommentar.get("id") != historie.kommentar_id:
            return None, None
        bearbeitet = historie.kommentar_zeit
    t0, updated = _zeit(kommentar.get("createdAt")), _zeit(bearbeitet)
    grenze = _zeit(zeit) if zeit is not None else None
    if t0 is None or (zeit is not None and grenze is None):
        return None, None
    fassungen = [(t, a) for t, a in historie if grenze is None or _zeit(t) <= grenze]
    vorher = _fassung_vor(fassungen, t0.isoformat())
    if vorher is None:
        return None, None
    if updated is not None and updated > t0 and any(t0 < _zeit(t) <= updated for t, _ in fassungen):
        return None, None
    jetzt = max(fassungen, key=lambda n: _zeit(n[0]))
    return _neue_freie_zeilen(jetzt[1], vorher[1]), vorher


def vergleich_vor(historie, kommentare, zeit=None):
    """Freier Stand und Zeit der Fassung <= createdAt; Projektion der einen E3-Regel."""
    neu, fassung = _freier_vergleich(historie, kommentare, zeit=zeit)
    if neu is None or fassung is None:
        return None, None
    return freier_stand(fassung[1]), fassung[0]


def _neuer_freier_stand(historie, kommentare, zeit=None):
    """Neue Zeilen bis zeit, None bei unbekanntem Beleg; kein weiterer Netzaufruf."""
    return _freier_vergleich(historie, kommentare, zeit=zeit)[0]


def _gruende_lesen(body, kommentare, historie=None, zeit=None):
    """Gemeinsamer Zustand: Ticket-Text zuerst, danach Kommentare alt -> neu.

    E3: historie ist optional eine Liste (editedAt, Abschnitt). Nur belegt nach dem
    Nichts-Kommentar geaenderter freier Stand gewinnt; zeit begrenzt die Fassungen rueckwirkend.

    Stand ersetzt nur Stand. Benannte Gruende enden ausschliesslich ausdruecklich;
    erneute Grund-Zeilen setzen eine Erledigung nicht still zurueck. Statuszeilen
    gelten in Vertragsreihenfolge: Ticket-Text zuerst, danach Kommentare alt -> neu.
    None bei optionalem body/comments entspricht der gh-Schnittstelle; falsche Formen sind Fehler.
    """
    if body is not None and not isinstance(body, str):
        raise ValueError("body ist kein Text")
    if kommentare is not None and not isinstance(kommentare, (list, tuple)):
        raise ValueError("comments ist keine Liste")
    gruende, status = {}, {}
    stand = gesehen = None
    abschnitt = _abschnitt(body)
    stand_zeilen = []
    for z in _zeilen(abschnitt):
        z = z.strip()
        if not z:
            continue
        grund, halt = _GRUND.match(z), _ALT_HALT.match(z)
        if grund or halt:
            kennung = grund.group(1) if grund else "halt-" + halt.group(1)
            inhalt = grund.group(2) if grund else z
            gruende[kennung] = (kennung, ORT_ABSCHNITT, inhalt)
            gesehen = (ORT_ABSCHNITT, inhalt)
        else:
            erledigung = _GRUND_STATUS.match(z)
            if erledigung:
                gesehen = (ORT_ABSCHNITT, z)
                for kennung in re.split(r"\s*,\s*", erledigung.group(2)):
                    status[kennung] = erledigung.group(1).lower() == "wieder offen"
            else:
                stand_zeilen.append(z)
    if stand_zeilen:
        stand = (ORT_ABSCHNITT, "\n".join(stand_zeilen))
        gesehen = stand
    for k in kommentare or []:
        if not isinstance(k, dict) or (k.get("body") is not None and not isinstance(k["body"], str)):
            raise ValueError("Kommentar ohne lesbaren Text")
        hat_stand = False
        # E2b: ein Auto-Stand ersetzt nie einen offenen Wartet-Stand (seine Zeile "Nichts" ist maschinell, nicht
        # die Antwort auf die offene Frage); benannte Gruende und `Erledigt:` im Auto-Stand gelten weiter.
        auto_ueberspringt = ist_auto_stand(k.get("body")) and stand is not None and _zustand(stand[1]) == OFFEN
        for z in _zeilen(bilanz_abtrennen(k.get("body"))[0]):
            m = _ZEILE.match(z)
            if m and auto_ueberspringt:
                m = None
            if m:
                inhalt = m.group(1).strip("* ").strip()
                if not inhalt:
                    continue
                grund = _GRUND.match(inhalt)
                if grund:
                    kennung = grund.group(1)
                    gruende[kennung] = (kennung, ORT_KOMMENTAR, grund.group(2))
                elif not hat_stand:
                    stand = (ORT_KOMMENTAR, inhalt)
                    hat_stand = True
                gesehen = (ORT_KOMMENTAR, inhalt)
            erledigung = _GRUND_STATUS.match(z)
            if erledigung:
                for kennung in re.split(r"\s*,\s*", erledigung.group(2)):
                    status[kennung] = erledigung.group(1).lower() == "wieder offen"
    # E3: nur ein BELEGT geaenderter freier Stand gewinnt gegen Nichts.
    # Benannte Gruende und deren Erledigungen bleiben vollstaendig in der bisherigen Lesung.
    if historie and widerspruch(body, kommentare):
        neu = _neuer_freier_stand(historie, kommentare, zeit=zeit)
        # Nur gegenueber der Vorher-Fassung neue offene freie Zeilen gewinnen.
        if neu:
            stand = gesehen = (ORT_ABSCHNITT, neu)
    offen = []
    if stand is not None and _zustand(stand[1]) == OFFEN:
        offen.append((None, stand[0], stand[1].split("\n")[0]))
    offen.extend(g for kennung, g in gruende.items() if status.get(kennung, True))
    return (offen if gesehen is not None else None), stand, gesehen


def offene_gruende(body, kommentare, historie=None, zeit=None):
    """Liste (Kennung oder None, Fundort, Inhalt); [] = erledigt, None = nirgends eine Zeile.

    Keine Labels; ohne historie keine Zeitwertung. Alt-Halte im Ticket-Text: halt-<Stempel>.
    """
    return _gruende_lesen(body, kommentare, historie=historie, zeit=zeit)[0]


def wartet_zeile(body, kommentare, historie=None, zeit=None):
    """Kompatible Kurzform: erster offener Grund, sonst roher erledigter Stand."""
    gruende = offene_gruende(body, kommentare, historie=historie, zeit=zeit)
    if gruende:
        _, ort, inhalt = gruende[0]
        return OFFEN, ort, inhalt
    if gruende is None:
        return None, None, None
    _, stand, gesehen = _gruende_lesen(body, kommentare, historie=historie, zeit=zeit)
    ort, inhalt = stand if stand is not None else gesehen
    return NICHTS, ort, inhalt.split("\n")[0]


def widerspruch(body, kommentare, abschnitt_vorher=None, *, historie=None):
    """True: neue freie Frage gegen Nichts; ohne Vorher-Beleg bleibt die Warnung erhalten."""
    neu = _neue_freie_zeilen(_abschnitt(body), abschnitt_vorher)
    if historie is not None:
        belegt = _neuer_freier_stand(historie, kommentare)
        if belegt is not None:
            neu = belegt
    kommentar = _kommentar_zeile(kommentare, nur_frei=True)
    return (bool(neu) and kommentar is not None and _zustand(kommentar) == NICHTS)


def soll(zustand, hat_marke, aktivierung=False):
    """Noetige Aenderung: "setzen" | "entfernen" | None (nichts zu tun, auch bei keiner Zeile).
    Bei Aktivierung bleibt eine vorhandene Marke erhalten."""
    if aktivierung and zustand == NICHTS:
        return None
    if zustand == OFFEN and not hat_marke:
        return "setzen"
    if zustand == NICHTS and hat_marke:
        return "entfernen"
    return None


@dataclass
class Ergebnis:
    """Ausgang eines Abgleichs. Bei `nur_gezeigt` stehen in gesetzt/entfernt die Aenderungen, die anstuenden."""
    gelesen: int = 0
    gesetzt: list = field(default_factory=list)        # (nr, Inhalt der Zeile)
    entfernt: list = field(default_factory=list)       # (nr, Inhalt der Zeile)
    geschlossen_entfernt: list = field(default_factory=list)  # (nr, abgenommene Marke)
    geschlossen_alt: list = field(default_factory=list)       # nur melden, E4 gehoert der Altbestand
    ohne_zeile: list = field(default_factory=list)     # nr: Marke da, keine Zeile
    widersprueche: list = field(default_factory=list)  # nr: Abschnitt offen, juengster Kommentar Nichts
    fassungs_zeiten: dict = field(default_factory=dict)  # nr -> (vor Kommentar, juengste Fassung)
    belegt_neu: set = field(default_factory=set)  # neue Zeilen gegen die Fassung vor dem Kommentar
    fehler: list = field(default_factory=list)         # (nr, Ursache)
    nur_gezeigt: bool = False

    @property
    def ok(self):
        return not self.fehler


def _ursache(exc):
    return str(exc.code if isinstance(exc, SystemExit) else exc)


def _json(gh, *args):
    try:
        return json.loads(gh(*args))
    except json.JSONDecodeError as exc:
        raise ValueError("gh lieferte ungueltiges JSON (`gh %s`): %s" % (" ".join(args[:2]), exc))


def _lesbar(t):
    """Prueft ein Ticket-Objekt; wirft ValueError mit Grund."""
    if not isinstance(t, dict) or not isinstance(t.get("number"), int) or isinstance(t.get("number"), bool):
        raise ValueError(("Ticket-Eintrag ohne Nummer: %r" % (t,))[:200])
    if not (t.get("body") is None or isinstance(t["body"], str)):
        raise ValueError("body ist kein Text")
    labels = t.get("labels")
    if not (labels is None or (isinstance(labels, list) and all(
            isinstance(l, dict) and isinstance(l.get("name"), str) for l in labels))):
        raise ValueError("labels nicht lesbar")
    komm = t.get("comments")
    if not (komm is None or (isinstance(komm, list) and all(
            isinstance(c, dict) and (c.get("body") is None or isinstance(c["body"], str)) for c in komm))):
        raise ValueError("comments nicht lesbar")


def _ticket_view(gh, nr):
    t = _json(gh, "issue", "view", str(nr), "--json", "number,state,labels,body,comments,closedAt")
    _lesbar(t)
    if t["number"] != int(nr):
        raise ValueError("gh lieferte kein Ticket #%s" % nr)
    return t


def repo_felder(repo):
    """`-F`-Felder fuer `gh api graphql` mit `owner` und `repo` (B'7.3 (e)). `repo=None`: die Platzhalter, die `gh`
    am Repo des Arbeitsordners aufloest (Verhalten wie bisher fuer Kommandozeile, Workflows, Cockpit); sonst
    `OWNER/NAME` mit ausdruecklichen Werten. Keine Importkante: das Repo reicht der Aufrufer herein."""
    if repo is None:
        return ['-F', 'owner={owner}', '-F', 'repo={repo}']
    eigentuemer, trenner, name = repo.partition('/')
    if not (eigentuemer and trenner and name) or '/' in name:
        raise ValueError('repo muss OWNER/NAME heissen: %r' % (repo,))
    return ['-F', 'owner=' + eigentuemer, '-F', 'repo=' + name]


def tickets_lesen(gh, *, marke=None, repo=None):
    """E214: seitenweise Kommentare; nur >100 Kommentare seriell nachlesen.

    Liste-Fehler gehen an den Aufrufer; Einzel-Fehler werden gesammelt.
    Keine Kommentar-Kappe: auch eine alte Wartet-Zeile muss auffindbar bleiben.
    `repo` (OWNER/NAME, B'7.3 (e)): ausdrueckliches Repo statt der Platzhalter; Vorgabe None = Repo des cwd.
    """
    query = '''query($owner: String!, $repo: String!, $endCursor: String) {
      repository(owner: $owner, name: $repo) {
        issues(first: SEITE, states: OPEN, after: $endCursor MARKEN) {
          totalCount pageInfo { hasNextPage endCursor }
          nodes { number title state body
            labels(first: LABELS) { totalCount nodes { name } }
            comments(last: KOMMENTARE) {
              totalCount nodes { id createdAt updatedAt body author { login } url }
            }
          }
        }
      }
    }'''.replace('SEITE', str(TICKET_SEITE)).replace('LABELS', str(LABEL_GRENZE)).replace(
        'KOMMENTARE', str(KOMMENTAR_GRENZE)).replace(
        'MARKEN', ', labels: ' + json.dumps([marke]) if marke is not None else '')
    # url ist Pflicht für wartet_liste._kommentar_kennung (numerische ID),
    # die GraphQL-Knoten-ID allein ist nicht ordnungsfähig.
    seiten = _json(gh, 'api', 'graphql', '--paginate', '--slurp',
                   *repo_felder(repo), '-f', 'query=' + query)
    if not isinstance(seiten, list) or not seiten:
        raise ValueError('E214: GraphQL-Seiten fehlen')
    liste, nummern, gesamt = [], set(), None
    try:
        for i, seite in enumerate(seiten):
            if seite.get('errors'):
                raise ValueError('E214: GraphQL-Fehler: ' + str(seite['errors']))
            verbindung = seite['data']['repository']['issues']
            if gesamt is None:
                gesamt = verbindung['totalCount']
            if type(gesamt) is not int or gesamt < 0 or verbindung['totalCount'] != gesamt:
                raise ValueError('E214: Ticket-Gesamtzahl ungültig oder während Abruf geändert')
            if gesamt >= LISTE_GRENZE:
                raise ValueError(f'E214: LISTE_GRENZE {LISTE_GRENZE} erreicht')
            info = verbindung['pageInfo']
            if info['hasNextPage'] != (i < len(seiten) - 1) or (info['hasNextPage'] and not info['endCursor']):
                raise ValueError('E214: unvollständige Ticket-Seiten')
            for t in verbindung['nodes']:
                if t is None or type(t['number']) is not int or t['number'] in nummern:
                    raise ValueError('E214: Ticket fehlt oder doppelt')
                nummern.add(t['number'])
                liste.append(t)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f'E214: GraphQL-Seiten nicht lesbar: {exc}') from exc
    if len(liste) != gesamt:
        raise ValueError('E214: Ticket fehlt; Gesamtzahl stimmt nicht')
    tickets, fehler = [], []
    for t in liste:
        nr = t.get('number', '?') if isinstance(t, dict) else '?'
        try:
            labels, kommentare = t['labels'], t['comments']
            if not isinstance(labels, dict):
                raise ValueError('labels nicht lesbar')  # noqa: TRY004 -- Leser-Vertrag: ValueError an Aufrufer
            if (labels['totalCount'] > LABEL_GRENZE or
                    len(labels['nodes']) != labels['totalCount']):
                raise ValueError(f'Labels nicht vollständig lesbar (Grenze {LABEL_GRENZE})')
            if (type(kommentare['totalCount']) is not int or kommentare['totalCount'] < 0 or
                    len(kommentare['nodes']) != min(KOMMENTAR_GRENZE, kommentare['totalCount'])):
                raise ValueError('comments nicht vollständig lesbar')
            t = dict(t, labels=labels['nodes'], comments=kommentare['nodes'])
            _lesbar(t)
            if not isinstance(t.get('title'), str):
                raise ValueError('title nicht lesbar')  # noqa: TRY004 -- Leser-Vertrag
            ansicht = _ticket_view(gh, t['number']) if kommentare['totalCount'] > KOMMENTAR_GRENZE else t
            # Einzelansicht hat keinen Titel; dieser kommt aus der GraphQL-Liste.
            ansicht = dict(ansicht, title=t['title'])
            if not isinstance(ansicht.get('comments'), list):
                raise ValueError('comments nicht vollständig lesbar')  # noqa: TRY004 -- Aufrufer sammelt ValueError
            if ansicht.get('state') not in ('OPEN', 'CLOSED'):
                raise ValueError('state nicht lesbar')
            if ansicht['state'] == 'CLOSED':
                continue  # während der Lesung geschlossen; kein offenes Ticket mehr
            tickets.append(ansicht)
        except (SystemExit, OSError, ValueError, KeyError, TypeError) as exc:
            fehler.append((nr, f'nicht lesbar: {_ursache(exc)}'))
    return tickets, fehler


def abnahme_berechtigt(t):
    """Frisch gelesener Zustand und derselbe Stichtag fuer Python und Action."""
    if t.get("state") == "OPEN":
        return False
    if t.get("state") != "CLOSED":
        raise ValueError("state nicht lesbar")
    grenze, geschlossen = _zeit(NETZ_AB), _zeit(t.get("closedAt"))
    if grenze is None:
        raise ValueError("NETZ_AB fehlt/ungueltig: UTC-Landezeit von E1 vor landen eintragen")
    if geschlossen is None:
        raise ValueError("closedAt nicht lesbar")
    return geschlossen >= grenze


def geschlossene_lesen(gh):
    """Eine Liste vor jeder Abnahme; genau 1000 ist moeglicherweise abgeschnitten."""
    if os.environ.get(SPERR_VARIABLE):
        raise ValueError("Wartet-Marken-Abgleich gesperrt (Testlauf)")
    liste = _json(gh, "issue", "list", "--state", "closed", "--search", "label:laeuft,wartet-auf-hans",
                  "--limit", str(LISTE_GRENZE), "--json", "number,labels,closedAt")
    if not isinstance(liste, list):
        raise ValueError("geschlossene Tickets: keine Liste")
    if len(liste) >= LISTE_GRENZE:
        raise ValueError("geschlossene Tickets: LISTE_GRENZE %d erreicht" % LISTE_GRENZE)
    nummern = set()
    for t in liste:
        _lesbar(t)
        if _zeit(t.get("closedAt")) is None or t["number"] in nummern:
            raise ValueError("geschlossene Tickets: closedAt nicht lesbar oder Nummer doppelt")
        nummern.add(t["number"])
    return liste


def _geschlossen_abnehmen(gh, t, erg, nur_zeigen):
    marken = [m for m in GESCHLOSSEN_MARKEN if m in [l["name"] for l in t.get("labels") or []]]
    if not marken or not abnahme_berechtigt(t):
        return
    _geschlossen_entfernen(gh, t, erg, nur_zeigen, marken)


def _geschlossen_entfernen(gh, t, erg, nur_zeigen, marken):
    """Gemeinsamer E1/E4-Schreibweg: ein Remove-Edit und frische Gegenlesung."""
    nr = t["number"]
    if nur_zeigen:
        erg.geschlossen_entfernt.extend((nr, m) for m in marken)
        return
    edit_fehler = None
    try:
        flags = [teil for m in marken for teil in ("--remove-label", m)]
        gh("issue", "edit", str(nr), *flags)
    except (SystemExit, OSError, ValueError) as exc:
        edit_fehler = _ursache(exc)
    # Auch ein fehlgeschlagenes Edit kann mit `ende` gerannt sein: frisch weg = Erfolg.
    try:
        frisch = _json(gh, "issue", "view", str(nr), "--json", "labels")
        _lesbar(dict(frisch, number=nr))
        if not isinstance(frisch.get("labels"), list):
            raise ValueError("labels nicht lesbar")
        vorhanden = {l["name"] for l in frisch["labels"]}
        erg.geschlossen_entfernt.extend((nr, m) for m in marken if m not in vorhanden)
        rest = [m for m in marken if m in vorhanden]
        if rest:
            erg.fehler.append((nr, "geschlossen, Marke noch vorhanden: %s%s" % (
                ", ".join(rest), "; " + edit_fehler if edit_fehler else "")))
    except (SystemExit, OSError, ValueError, TypeError) as exc:
        erg.fehler.append((nr, "Abnahme nicht belegt: %s%s" % (
            _ursache(exc), "; " + edit_fehler if edit_fehler else "")))


def _repo_gh(gh, repo):
    """Explizites Ticket-Repo fuer alle Issue- und Historien-Aufrufe, nicht das cwd."""
    if repo is None:
        return gh
    repo_felder(repo)  # denselben OWNER/NAME-Vertrag wie tickets_lesen pruefen

    def gebunden(*args):
        if args[0] == "issue" and "--repo" not in args:
            args = (*args, "--repo", repo)
        elif args[0] == "api":
            args = tuple(a.replace("{owner}/{repo}", repo) for a in args)
        return gh(*args)

    gebunden.repo = repo
    return gebunden


def geschlossene_abgleichen(gh, repo=None):
    """Netz: Altbestand nur anzeigen, Nachzuegler frisch im ausdruecklichen Repo abgleichen."""
    gh = _repo_gh(gh, repo)
    liste = geschlossene_lesen(gh)
    erg = Ergebnis(gelesen=len(liste))
    # Erst die vollstaendige Liste einteilen, dann schreiben; falsche Stichtage brechen vorher ab.
    neu = []
    for t in liste:
        (neu if abnahme_berechtigt(dict(t, state="CLOSED")) else erg.geschlossen_alt).append(t["number"])
    for nr in neu:
        try:
            teil = abgleichen(gh, nr=nr)
            erg.geschlossen_entfernt.extend(teil.geschlossen_entfernt)
            erg.fehler.extend(teil.fehler)
        except (SystemExit, OSError, ValueError) as exc:
            erg.fehler.append((nr, "Abnahme nicht gelaufen: " + _ursache(exc)))
    return erg


E4_LISTEN_KOPF = "KS-E4 Ruecknahme-Liste #5005"


def e4_liste_text(liste):
    """Kopierbarer Kommentar: eine Nummer/Marke je Zeile, keine stillen Kuerzungen."""
    if any(not isinstance(t.get("labels"), list) for t in liste):
        raise ValueError("E4-Liste: labels nicht lesbar")
    return "\n".join([E4_LISTEN_KOPF] + [
        "#%s %s" % (t["number"], m) for t in sorted(liste, key=lambda t: t["number"])
        for m in GESCHLOSSEN_MARKEN if m in {l["name"] for l in t["labels"]}])


def e4_liste_lesen(gh, kommentar_id):
    """Ein API-GET; Herkunft und gesamte Liste pruefen, bevor Tickets geschrieben werden."""
    if os.environ.get(SPERR_VARIABLE):
        raise ValueError("Wartet-Marken-Abgleich gesperrt (Testlauf)")
    if not isinstance(kommentar_id, str) or not re.fullmatch(r"[1-9][0-9]*", kommentar_id):
        raise ValueError("Listen-Kommentar braucht eine positive numerische ID")
    kommentar = _json(gh, "api", "repos/{owner}/{repo}/issues/comments/" + kommentar_id)
    if not isinstance(kommentar, dict):
        raise ValueError("Listen-Kommentar nicht lesbar")
    url = kommentar.get("url")
    if (kommentar.get("id") != int(kommentar_id) or not isinstance(url, str)
            or not url.endswith("/issues/comments/" + kommentar_id)
            or kommentar.get("issue_url") != url.rsplit("/issues/comments/", 1)[0] + "/issues/5005"):
        raise ValueError("Listen-Kommentar gehoert nicht zu #5005 im gewaehlten Repo")
    body = kommentar.get("body")
    if not isinstance(body, str):
        raise ValueError("Listen-Kommentar ohne lesbaren Text")
    zeilen = [z.strip() for z in body.splitlines() if z.strip()]
    if len(zeilen) < 2 or zeilen[0] != E4_LISTEN_KOPF:
        raise ValueError("Listen-Kommentar leer oder ungueltiger Listen-Kopf")
    liste = {}
    for z in zeilen[1:]:
        treffer = re.fullmatch(r"#([1-9][0-9]*) (wartet-auf-hans|laeuft)", z)
        if not treffer:
            raise ValueError("Listen-Kommentar unlesbare Zeile: " + z)
        nr, marke = int(treffer[1]), treffer[2]
        if marke in liste.setdefault(nr, set()):
            raise ValueError("Listen-Kommentar doppelte Nummer/Marke: " + z)
        liste[nr].add(marke)
    return liste


def e4_abgleichen(gh, kommentar_id):
    """Altbestand nur nach veroeffentlichtem Schnappschuss, nie nach NETZ_AB."""
    erlaubt = e4_liste_lesen(gh, kommentar_id)
    aktuell = geschlossene_lesen(gh)
    erg = Ergebnis(gelesen=len(aktuell))
    # Auch inzwischen offene oder bereits bereinigte Listeneintraege frisch ansehen.
    for nr in sorted(set(erlaubt) | {t["number"] for t in aktuell}):
        try:
            if nr not in erlaubt:
                raise ValueError("Ticket nicht auf veroeffentlichter Liste; nichts geschrieben")
            t = _json(gh, "issue", "view", str(nr), "--json", "number,state,labels")
            _lesbar(t)
            if t["number"] != nr or not isinstance(t.get("labels"), list):
                raise ValueError("Ticket/Marken nicht lesbar")
            if t.get("state") != "CLOSED":
                raise ValueError("Ticket inzwischen offen oder Zustand unlesbar; nichts geschrieben")
            marken = [m for m in GESCHLOSSEN_MARKEN if m in {l["name"] for l in t["labels"]}]
            fremd = set(marken) - erlaubt[nr]
            if fremd:
                raise ValueError("Marke nicht auf veroeffentlichter Liste: %s; nichts geschrieben" %
                                 ", ".join(sorted(fremd)))
            if marken:
                _geschlossen_entfernen(gh, t, erg, False, marken)
        except (SystemExit, OSError, ValueError, TypeError) as exc:
            erg.fehler.append((nr, _ursache(exc)))
        # Wert 2 | Quelle: E4-Reissleine (>1 Ticket) | Folge: kein dritter Schreibversuch.
        if len({n for n, _ in erg.fehler}) > 1:
            break
    return erg


def abnahme_pruefen(gh, nr):
    """Action-Nachpruefung: fehlertolerantes Fremdwerkzeug wird bei Restmarken laut rot."""
    if os.environ.get(SPERR_VARIABLE):
        raise ValueError("Wartet-Marken-Abgleich gesperrt (Testlauf)")
    t = _json(gh, "issue", "view", str(nr), "--json", "state,labels")
    _lesbar(dict(t, number=nr))
    if t.get("state") not in ("OPEN", "CLOSED") or not isinstance(t.get("labels"), list):
        raise ValueError("state/labels nicht lesbar")
    rest = [l["name"] for l in t["labels"] if l["name"] in GESCHLOSSEN_MARKEN]
    if t["state"] == "CLOSED" and rest:
        raise ValueError("#%s geschlossen, Marken noch vorhanden: %s" % (nr, ", ".join(rest)))


def _ein_ticket(gh, t, erg, nur_zeigen):
    nr = t["number"]
    marken = [l["name"] for l in t.get("labels") or []]
    hat = MARKE in marken
    # Ausnahme nur, wenn grund:aktivierung der EINZIGE grund:-Wert ist (wie ticket_sitzung._ticket_lage).
    gruende = {m.lower() for m in marken if m.lower().startswith("grund:")}
    aktiv = gruende == {GRUND_AKTIVIERUNG}
    body, kommentare = t.get("body"), t.get("comments")
    historie = historie_fuer(gh, nr, body, kommentare)
    vorher, zeit_vor = vergleich_vor(historie, kommentare)
    zustand, _ort, inhalt = wartet_zeile(body, kommentare, historie=historie)
    if widerspruch(body, kommentare, abschnitt_vorher=vorher, historie=historie):
        erg.widersprueche.append(nr)
        erg.fassungs_zeiten[nr] = (zeit_vor, historie[-1][0] if historie else None)
        if _neuer_freier_stand(historie, kommentare):
            erg.belegt_neu.add(nr)
    if zustand is None:
        if hat and not aktiv:
            erg.ohne_zeile.append(nr)
        return
    aenderung = soll(zustand, hat, aktiv)
    if aenderung is None:
        return
    if not nur_zeigen:
        try:
            gh("issue", "edit", str(nr), "--add-label" if aenderung == "setzen" else "--remove-label", MARKE)
        except (SystemExit, OSError, ValueError) as exc:
            erg.fehler.append((nr, "Marke nicht %s: %s" % ("gesetzt" if aenderung == "setzen" else "entfernt",
                                                            _ursache(exc))))
            return
    (erg.gesetzt if aenderung == "setzen" else erg.entfernt).append((nr, inhalt))


def abgleichen(gh, nr=None, nur_zeigen=False, repo=None):
    """Werkzeug-Einstieg. `gh(*args)` liefert den Standardausgabe-Text oder endet mit SystemExit (wie
    `ticket_sitzung._gh`). Lese-Fehler der Liste (SystemExit/ValueError/OSError) und der Abbruch an der Obergrenze
    gehen an den Aufrufer, bevor etwas geaendert ist; ein unlesbares Einzel-Ticket und ein fehlgeschlagenes
    Setzen stoppen die anderen nicht und stehen in `fehler`.
    `repo` (OWNER/NAME, B'7.3 (e)): nur die Ketten-Aufrufer in `ticket_sitzung` setzen es; Vorgabe None = Repo des cwd."""
    if os.environ.get(SPERR_VARIABLE):
        raise ValueError("Wartet-Marken-Abgleich gesperrt (Umgebungsvariable %s gesetzt, Testlauf) - nichts "
                         "gelesen, nichts gesetzt" % SPERR_VARIABLE)
    gh = _repo_gh(gh, repo)
    erg = Ergebnis(nur_gezeigt=nur_zeigen)
    if nr is not None:
        t = _ticket_view(gh, nr)
        erg.gelesen = 1
        if t.get("state") == "CLOSED":
            _geschlossen_abnehmen(gh, t, erg, nur_zeigen)
            return erg
        if t.get("state") != "OPEN":
            raise ValueError("state nicht lesbar")
        _ein_ticket(gh, t, erg, nur_zeigen)
        return erg
    tickets, erg.fehler = tickets_lesen(gh, repo=repo)
    erg.gelesen = len(tickets)
    for t in tickets:
        _ein_ticket(gh, t, erg, nur_zeigen)
    return erg


def meldungen(erg):
    """Textzeilen zum Ergebnis; Zeilen, die Aufmerksamkeit brauchen, beginnen mit "WARNUNG: "."""
    zeilen = []
    if erg.geschlossen_alt:
        zeilen.append("WARNUNG: Altbestand: %d geschlossene Tickets vor NETZ_AB, nur gemeldet (E4): %s" % (
            len(erg.geschlossen_alt), ", ".join("#%s" % nr for nr in erg.geschlossen_alt[:ALT_ANZEIGE])))
    for nr, marke in erg.geschlossen_entfernt:
        zeilen.append("WARNUNG: #%s geschlossen, Marke %s %s" % (
            nr, marke, "abzunehmen" if erg.nur_gezeigt else "abgenommen"))
    for nr, inhalt in erg.gesetzt:
        zeilen.append("#%s: Marke %s %s (Wartet auf Hans: %s)" % (
            nr, MARKE, "zu setzen" if erg.nur_gezeigt else "gesetzt", inhalt))
    for nr, inhalt in erg.entfernt:
        zeilen.append("#%s: Marke %s %s (juengste Zeile: %s)" % (
            nr, MARKE, "zu entfernen" if erg.nur_gezeigt else "entfernt", inhalt))
    for nr in erg.ohne_zeile:
        zeilen.append("WARNUNG: #%s: Marke ohne Zeile - Marke bleibt; was wartet, steht nirgends "
                      "(Zeile 'Wartet auf Hans: ...' nachtragen oder Marke von Hand entfernen)." % nr)
    for nr in erg.widersprueche:
        vorher, neu = erg.fassungs_zeiten.get(nr, (None, None))
        stand = "Abschnitts-Stand gilt" if nr in erg.belegt_neu or vorher is not None else "Kommentar-Stand gilt"
        zeilen.append("WARNUNG: #%s: Abschnitt offen, juengster Kommentar Nichts - %s; "
                      "Fassungs-Zeit vor Kommentar: %s, juengste: %s; "
                      "benannte Gruende bleiben davon unabhaengig offen." % (
                          nr, stand, vorher or "unbekannt", neu or "unbekannt"))
    for nr, ursache in erg.fehler:
        zeilen.append("WARNUNG: #%s: %s" % (nr, ursache))
    return zeilen


def _gh_cli(repo=None):
    """Eigene kleine gh-Funktion des CLI (Signatur wie `ticket_sitzung._gh`): stdout oder SystemExit."""
    def gh(*args):
        # gh api kennt --repo nicht; GH_REPO bindet dort auch die Platzhalter.
        api = args[0] == 'api'
        befehl = ["gh", *args] + (["--repo", repo] if repo and not api else [])
        env = dict(os.environ, GH_REPO=repo) if repo and api else None
        try:
            p = subprocess.run(befehl, capture_output=True, text=True, encoding="utf-8", timeout=GH_ZEITLIMIT,
                               env=env, **verborgen_kwargs())
        except FileNotFoundError:
            sys.exit("ABBRUCH: `gh` nicht gefunden.")
        except subprocess.TimeoutExpired:
            sys.exit("ABBRUCH: `gh %s` ohne Antwort nach %d s (Netz?)." % (" ".join(args[:2]), GH_ZEITLIMIT))
        if p.returncode != 0:
            # #5140: leere Ausgabe nannte keine Ursache; jetzt steht wenigstens der Exit-Code da.
            ursache = (p.stderr or "").strip() or (p.stdout or "").strip() or "Exit %d, keine Ausgabe" % p.returncode
            sys.exit("ABBRUCH: `gh %s` fehlgeschlagen: %s" % (" ".join(args[:2]), ursache))
        return p.stdout
    gh.repo = repo or os.environ.get("GH_REPO")  # dieselbe Repo-Auswahl fuer explizite GraphQL-Historienvariablen
    return gh


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--nr", type=int, help="nur dieses Ticket abgleichen")
    ap.add_argument("--nur-zeigen", action="store_true", help="Aenderungen zeigen, nichts setzen")
    ap.add_argument("--repo", help="OWNER/REPO fuer gh (Vorgabe: Repo des Arbeitsordners)")
    modus = ap.add_mutually_exclusive_group()
    modus.add_argument("--abnahme-berechtigt", action="store_true", help="frischer Zustand/Stichtag: ja oder nein")
    modus.add_argument("--abnahme-pruefen", action="store_true", help="Action-Abnahme frisch gegenlesen")
    modus.add_argument("--geschlossene", action="store_true", help="E4-Altbestand nach Liste an #5005")
    ap.add_argument("--liste-kommentar", help="numerische Kommentar-ID an #5005; nur mit --geschlossene")
    args = ap.parse_args(argv)
    if args.geschlossene:
        if args.nr is not None or args.nur_zeigen == (args.liste_kommentar is not None):
            ap.error("--geschlossene braucht entweder --nur-zeigen oder --liste-kommentar ID, kein --nr")
    elif args.liste_kommentar is not None:
        ap.error("--liste-kommentar braucht --geschlossene")
    if (args.abnahme_berechtigt or args.abnahme_pruefen) and (args.nr is None or args.nur_zeigen):
        ap.error("Abnahme-Modus braucht --nr und erlaubt kein --nur-zeigen")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        gh = _gh_cli(args.repo)
        if args.geschlossene:
            if args.nur_zeigen:
                print(e4_liste_text(geschlossene_lesen(gh)))
                return 0
            erg = e4_abgleichen(gh, args.liste_kommentar)
            for zeile in meldungen(erg):
                print(zeile, file=sys.stderr)
            print("%d Änderungen (Marken). Fehler: %d.%s" % (
                len(erg.geschlossen_entfernt), len(erg.fehler),
                " ABBRUCH: Fehler bei mehr als einem Ticket; keine Wiederholung." if len(erg.fehler) > 1 else ""))
            return 0 if erg.ok else 1
        if args.abnahme_berechtigt or args.abnahme_pruefen:
            if os.environ.get(SPERR_VARIABLE):
                raise ValueError("Wartet-Marken-Abgleich gesperrt (Testlauf)")
            if args.abnahme_berechtigt:
                print("ja" if abnahme_berechtigt(_ticket_view(gh, args.nr)) else "nein")
            else:
                abnahme_pruefen(gh, args.nr)
            return 0
        erg = abgleichen(gh, nr=args.nr, nur_zeigen=args.nur_zeigen)
    except (SystemExit, ValueError, OSError) as exc:
        print("ABBRUCH: Wartet-Marken-Abgleich: %s" % _ursache(exc), file=sys.stderr)
        return 1
    for zeile in meldungen(erg):
        print(zeile, file=sys.stderr if zeile.startswith("WARNUNG: ") else sys.stdout)
    print("Gelesen: %d Tickets. %s: %d, %s: %d, Marke ohne Zeile: %d, Widersprueche: %d, Fehler: %d." % (
        erg.gelesen, "Zu setzen" if erg.nur_gezeigt else "Gesetzt", len(erg.gesetzt),
        "zu entfernen" if erg.nur_gezeigt else "entfernt", len(erg.entfernt), len(erg.ohne_zeile),
        len(erg.widersprueche), len(erg.fehler)))
    if erg.nur_gezeigt:
        print("Nur gezeigt, nichts gesetzt.")
    return 0 if erg.ok else 1


if __name__ == "__main__":
    sys.exit(main())
