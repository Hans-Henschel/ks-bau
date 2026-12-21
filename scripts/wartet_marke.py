#!/usr/bin/env python3
"""Wartet-Marke (Ticket #1083, W-TS-10): die Marke `wartet-auf-hans` folgt der juengsten Zeile "Wartet auf Hans".

  python scripts/wartet_marke.py                    gleicht alle offenen Tickets ab
  python scripts/wartet_marke.py --nr 1083          gleicht genau ein Ticket ab (geschlossen: nichts zu tun)
  python scripts/wartet_marke.py --nur-zeigen       zeigt, was sich aendern wuerde, und setzt nichts
  python scripts/wartet_marke.py --repo OWNER/REPO  gh spricht mit diesem Repo statt mit dem des Arbeitsordners

Lesung (`offene_gruende`): Ticket-Text zuerst, Kommentare alt nach neu. Die juengste Stand-Zeile gewinnt;
benannte Gruende bleiben bis zu ihrer ausdruecklichen Erledigung offen. `Wieder offen` oeffnet sie erneut.
`Nichts` erledigt nur den Stand, niemals benannte Gruende oder alte Graph-Abbruch-Halte im Ticket-Text.

Abgleich: offen -> Marke setzen . nichts -> Marke entfernen . keine Zeile -> nichts aendern; traegt das Ticket
die Marke trotzdem, wird es laut gemeldet ("Marke ohne Zeile"). Eine fehlende Zeile kann eine echte, schlecht
notierte Hans-Frage sein; das Werkzeug versteckt sie nicht. Zusatz-Hinweis: Abschnitt im Text offen, juengster
Kommentar sagt "Nichts" - dieser Widerspruch bleibt sichtbar, ist aber kein eigener Lande-Halt.
Traegt das Ticket `grund:aktivierung` als einzigen `grund:`-Wert, nimmt der Abgleich `wartet-auf-hans` nie ab
und meldet kein "Marke ohne Zeile"; `ticket_sitzung landen` nimmt beide Marken nach der Landung ab (#1146).
Liegt daneben ein weiterer `grund:`-Wert, gilt die Ausnahme nicht (einziger Grund, wie `_ticket_lage`).

Eigenstaendig: importiert weder `ticket_sitzung` noch `wurzeln` noch `welle_merge` (laeuft auf jedem Runner,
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
from start_hilfe import verborgen_kwargs

# Testsperre (Muster `board_abgleich.SPERR_VARIABLE`): Ist diese Umgebungsvariable gesetzt, laeuft kein Abgleich
# (weder Lesen noch Setzen) - `abgleichen` endet laut mit ValueError, bevor `gh` gerufen wird. `tests/conftest.py`
# setzt sie fuer jeden Testlauf, auch fuer Unterprozesse (Umgebung wird vererbt); nur die Abgleich-Tests holen
# den Abgleich gezielt zurueck. Im Produktivlauf ist sie nie gesetzt. Grund: jeder Test, der `ticket_sitzung.py`
# startet, erreichte sonst ueber `_board_abgleich` echte Tickets und setzte echte Marken.
SPERR_VARIABLE = "KS_WARTET_MARKE_GESPERRT"

MARKE = "wartet-auf-hans"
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
_GRUND_STATUS = re.compile(r"^\s*(Erledigt|Wieder offen):\s*([A-Za-z0-9_.:-]+(?:\s*,\s*[A-Za-z0-9_.:-]+)*)\s*$", re.IGNORECASE)

OFFEN = "offen"
NICHTS = "nichts"

ORT_KOMMENTAR = "juengster Kommentar mit Wartet-Zeile"
ORT_ABSCHNITT = "Abschnitt 'Wartet auf Hans' im Ticket-Text"


def ist_auto_stand(body):
    """True: erste Zeile = Auto-Stand-Kopf und zweite Zeile = `Quelle: FERTIG-Meldung (nachzug)`."""
    zeilen = _zeilen((body or "").lstrip())
    return (len(zeilen) >= 2 and _AUTO_KOPF.match(zeilen[0]) is not None
            and zeilen[1].strip() == _AUTO_QUELLE)


def grund_kennungen(body):
    """Kennungen der benannten Gruende (`Wartet auf Hans: [kennung] ...`) in EINEM Kommentartext."""
    kennungen = []
    for z in _zeilen(body):
        m = _ZEILE.match(z)
        grund = _GRUND.match(m.group(1).strip("* ").strip()) if m else None
        if grund:
            kennungen.append(grund.group(1))
    return kennungen


def _zustand(inhalt):
    return NICHTS if inhalt.strip().lower().startswith("nichts") else OFFEN


def _zeilen(text):
    return (text or "").replace("\r\n", "\n").split("\n")


def _kommentar_zeile(kommentare):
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
            if inhalt:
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


def _gruende_lesen(body, kommentare):
    """Gemeinsamer Zustand: Ticket-Text zuerst, danach Kommentare alt -> neu.

    Stand ersetzt nur Stand. Benannte Gruende enden ausschliesslich ausdruecklich;
    erneute Grund-Zeilen setzen eine Erledigung nicht still zurueck.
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
        for z in _zeilen(k.get("body")):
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
    offen = []
    if stand is not None and _zustand(stand[1]) == OFFEN:
        offen.append((None, stand[0], stand[1].split("\n")[0]))
    offen.extend(g for kennung, g in gruende.items() if status.get(kennung, True))
    return (offen if gesehen is not None else None), stand, gesehen


def offene_gruende(body, kommentare):
    """Liste (Kennung oder None, Fundort, Inhalt); [] = erledigt, None = nirgends eine Zeile.

    Keine Labels, keine Zeitwertung. Alt-Halte im Ticket-Text haben die Kennung halt-<Stempel>.
    """
    return _gruende_lesen(body, kommentare)[0]


def wartet_zeile(body, kommentare):
    """Kompatible Kurzform: erster offener Grund, sonst roher erledigter Stand."""
    gruende = offene_gruende(body, kommentare)
    if gruende:
        _, ort, inhalt = gruende[0]
        return OFFEN, ort, inhalt
    if gruende is None:
        return None, None, None
    _, stand, gesehen = _gruende_lesen(body, kommentare)
    ort, inhalt = stand if stand is not None else gesehen
    return NICHTS, ort, inhalt.split("\n")[0]


def widerspruch(body, kommentare):
    """True: Abschnitt im Text offen, die juengste Zeile (aus einem Kommentar) sagt aber "Nichts"."""
    abschnitt = _abschnitt(body)
    kommentar = _kommentar_zeile(kommentare)
    return (abschnitt is not None and _zustand(abschnitt) == OFFEN
            and kommentar is not None and _zustand(kommentar) == NICHTS)


def soll(zustand, hat_marke, aktivierung=False):
    """Noetige Aenderung: "setzen" | "entfernen" | None (nichts zu tun, auch bei keiner Zeile).
    Bei Aktivierung bleibt die Marke auch bei "nichts" bis zur Landung erhalten."""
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
    ohne_zeile: list = field(default_factory=list)     # nr: Marke da, keine Zeile
    widersprueche: list = field(default_factory=list)  # nr: Abschnitt offen, juengster Kommentar Nichts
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
    t = _json(gh, "issue", "view", str(nr), "--json", "number,state,labels,body,comments")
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
              totalCount nodes { id createdAt body author { login } url }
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


def _ein_ticket(gh, t, erg, nur_zeigen):
    nr = t["number"]
    marken = [l["name"] for l in t.get("labels") or []]
    hat = MARKE in marken
    # Ausnahme nur, wenn grund:aktivierung der EINZIGE grund:-Wert ist (wie ticket_sitzung._ticket_lage).
    gruende = {m.lower() for m in marken if m.lower().startswith("grund:")}
    aktiv = gruende == {GRUND_AKTIVIERUNG}
    zustand, _ort, inhalt = wartet_zeile(t.get("body"), t.get("comments"))
    if widerspruch(t.get("body"), t.get("comments")):
        erg.widersprueche.append(nr)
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
    erg = Ergebnis(nur_gezeigt=nur_zeigen)
    if nr is not None:
        t = _ticket_view(gh, nr)
        erg.gelesen = 1
        if str(t.get("state", "")).upper() != "OPEN":
            return erg                     # geschlossenes Ticket: nichts zu tun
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
        zeilen.append("WARNUNG: #%s: Abschnitt offen, juengster Kommentar Nichts - Kommentar-Stand gilt; "
                      "benannte Gruende bleiben davon unabhaengig offen." % nr)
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
    return gh


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--nr", type=int, help="nur dieses Ticket abgleichen")
    ap.add_argument("--nur-zeigen", action="store_true", help="Aenderungen zeigen, nichts setzen")
    ap.add_argument("--repo", help="OWNER/REPO fuer gh (Vorgabe: Repo des Arbeitsordners)")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        erg = abgleichen(_gh_cli(args.repo), nr=args.nr, nur_zeigen=args.nur_zeigen)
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
