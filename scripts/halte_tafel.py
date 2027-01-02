#!/usr/bin/env python3
"""Halte-Tafel (SYS-HALTE-TAFEL-01, W-HT-2, Ticket #1866): Lese- und Schreib-Werkzeug der Tafel.

Reine Stdlib. Zweck: Je Halt-Schalter steht eine Stellung `an` | `semi` | `aus` - eine Tafel fuer alle
Tickets, je Ticket abweichend moeglich, Start ueberall `an`.

Aufruf:
  python scripts/halte_tafel.py zeigen <nr> [<schluessel>]
      ohne Schluessel: je Schluessel eine Zeile `<schluessel>: <stellung> (<herkunft>)`;
      mit Schluessel: nur die Stellung. Meldungen stehen auf stderr.
  python scripts/halte_tafel.py setzen [--ticket <nr>] <schluessel>=<stellung> --wortlaut "<Hans' Wortlaut>"
                                       --fundort "<Chat|Task|https://github.com/...>" [--dry-run]
      ohne --ticket: globale Umstellung (Kommentar am Tafel-Ticket + Tabelle im Ticket-Text nachziehen);
      mit --ticket: Abweichung nur fuer dieses Ticket (Kommentar am Ticket). --dry-run gibt den Kommentar nur aus.
      Geprueft wird die Form des Wortlauts und des Fundorts, nicht die Herkunft.
  W-HT-3 (Ticket #1867), Exit 2 = Formfehler ohne Schreiben (Meldung nennt das Feld), 1 = gh-Fehler/Obergrenze/Ticket nicht lesbar:
  python scripts/halte_tafel.py protokoll --ticket N --schluessel S --stellung semi|aus --frage T --wahl T --grund T
                                          --rueckholweg T --gegencheck T [--verworfen T]   (`mehrdeutig` und `zielkarte` sind fest an, kein Schalter)
      Gegencheck: `Grund + Lauf-Kennung + Urteile` oder `entfällt, weil kein Grund`; setzt die Marke `halte-offen`.
  python scripts/halte_tafel.py handgriff --ticket N --handgriff T --vorbereitet T --warum T --versuch B --fehler M
  python scripts/halte_tafel.py abhaken --ticket N --zeile <kommentar-nr> --wortlaut T [--zurueckgeholt]
      nimmt die Marke weg, wenn keine offene Zeile am Ticket bleibt.
  python scripts/halte_tafel.py offen      Markdown-Liste aller offenen Zeilen (offene UND geschlossene Tickets, Marke `halte-offen`)
  python scripts/halte_tafel.py messen --seit JJJJ-MM-TT
      je Halt an Hans eine Zeile `Halt #<nr> <datum> Stopp (N) … zulässig|nicht erfüllt|Stellung unbekannt`; Stellung zum
      Zeitpunkt: Ticket-Abweichung vor Tafel-Journal vor `an`, jeweils nicht juenger als der Halt; nicht lesbar = unbekannt.
      Nur fuer `abschluss` steht dazwischen die Zeile am Planer (heutige Zuordnung; ein spaeterer Umzug bleibt unsichtbar).

Traeger (Scope-Wahl S1): Quelle ist das Kommentar-Journal. Je Schluessel gilt die juengste Kommentar-Zeile
`Halte-Tafel: <schluessel>=<stellung>` (mehrere Paare je Zeile, durch Leerzeichen oder Komma getrennt); nur
Kommentare zaehlen, deren ERSTE Zeile ab dem ersten Zeichen so beginnt (Leerraum am Ende wird ignoriert).
Fundort bei `setzen`: `Chat`, `Task` oder ein Kommentar-Link `https://github.com/<owner>/<repo>/issues|pull/<nr>#issuecomment-<nr>`. Vorrang: juengste Zeile am Ticket > juengste Zeile am
Tafel-Ticket > `an`. Der Ticket-Text des Tafel-Tickets ist nur die Anzeige-Tabelle.
Nur `abschluss` (#6418 AB-3): Ticket > Planer > Tafel > `an`. Planer ist der naechste Vorfahr in der GitHub-Eltern-Kette
mit der Marke `rolle:planer`, Herkunft `Planer #<nr>`. Kette, Marken oder Kommentare nicht lesbar, oder ein Kreis:
`an` mit Meldung. `wirksam()` kennt diese Ebene nicht; sie liegt in `stellung()`, `zeigen` und `messen`.

Schluessel: h4 h5 h7 start beispiele abschluss sonstig; dazu `familien` (#6085, kein Halt, nur `an`/`aus`:
Pruefer-Vielfalt bei Mangel). Halt 2, echte Mehrdeutigkeit (`mehrdeutig`) und Ziel-Karten-Abnahme
(`zielkarte`) sind fest an und haben keinen Schalter (Kern, Halte-Tafel).

Exit-Codes: 0 gelesen/geschrieben (auch bei nicht lesbarer Tafel - dann alle `an`, mit Meldung) ·
2 Formfehler (unbekannter Schluessel, Halt 2, ungueltige Stellung, leerer Wortlaut, ungueltiger Fundort) ohne
jedes Schreiben · 1 Schreib-Fehler von gh (Kommentar oder Tabelle nicht geschrieben; die Meldung sagt, was fehlt).

Systemgrenze S2 (einziger Fallback, Netz): Ist die Tafel ODER das Ticket nicht lesbar (gh-Fehler,
Zeitueberschreitung, unlesbare Antwort, ungueltige Kommentar-Anzahl oder unvollstaendige Seiten), gilt fuer jede Zeile `an`
(Herkunft Grundstellung), mit Meldung `Tafel|Ticket nicht lesbar, alle an (<Grund>)`. Ein `aus` oder `semi` entsteht nie aus einem Fehler.
Einzige Ausnahme (#6085), nur fuer `familien`: Sagt die Tafel-Lesung "keine eigene Tafel" (HTTP 404, gh Exit 4 =
nicht angemeldet, gh nicht gefunden) und ist das Ticket ohne Zeile gelesen (oder seine Lesung sagt dasselbe), gilt
`aus`; ein anderer Lesefehler am Ticket ergibt `an`. Eine lesbare Ticket-Zeile geht vor;
ungueltige Werte oder Schluessel in einer Journal-Zeile werden ignoriert und gemeldet.

Tafel-Nummer: Konstante TAFEL_TICKET, ueberschreibbar per Umgebungsvariable KS_HALTE_TAFEL_TICKET (Tests).
gh laeuft ueber die eine Naht welle_merge._gh_befehl() (KS_GH_BIN).
"""
import argparse
import os
import re
import subprocess
import sys
import time
from threading import BoundedSemaphore

from start_hilfe import verborgen_kwargs
from pathlib import Path

SKRIPTE = Path(__file__).resolve().parent
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

# SCHLUESSEL bleibt ein Literal: cockpit_quellen liest den Vertrag per AST.
SCHLUESSEL = ("h4", "h5", "h7", "start", "beispiele", "abschluss", "sonstig", "familien", "vertretung")
# #6085: `familien` ist kein Halt, wird aber wie die Halte aus Ticket und Tafel gelesen.
WIRKSAME_SCHLUESSEL = SCHLUESSEL[:-1]
HALTE_SCHLUESSEL = tuple(s for s in WIRKSAME_SCHLUESSEL if s != "familien")
# Bauplan E1/S1: reine globale Anzeige, bewusst Grundstellung aus statt Start an.
VERTRETUNG_GRUND = "aus"
# K1 (#1981, Kern-Entwurf Halte-Tafel): fest an wie Halt 2, kein Schalter; gelten vor jeder Zeile, auch vor `sonstig`.
FESTE_SCHLUESSEL = ("mehrdeutig", "zielkarte")
STELLUNGEN = ("an", "semi", "aus")
STELLUNGEN_JE_SCHLUESSEL = {"familien": ("an", "aus")}
GRUND_STELLUNG = "an"
TAFEL_TICKET = "1894"
PLANER_MARKE = "rolle:planer"
TAFEL_ENV = "KS_HALTE_TAFEL_TICKET"
# Wert: 8 s. Quelle: ticket_sitzung.WIEDER_GH_ZEIT (Hook-Grenze 15 s in .claude/settings.json).
# Folge: Gesamtgrenze fuer Text + alle gleichzeitig geladenen Kommentarseiten, kein Limit je Seite.
# Bei Ueberschreitung gilt "Tafel nicht lesbar, alle an"; kein Teilstand wird verwendet.
LESE_ZEIT = 8
# Wert: 2,5 s. Quelle: Messung 2026-12-24, 300 Seiten-Abrufe an #1358,
# 10 gleichzeitig: Median 0,70 s, 99 % unter 1,27 s, Maximum 1,39 s.
# Folge: ab 3 s Restzeit erster Versuch min(2,5 s, halbe Restzeit),
# danach hoechstens ein zweiter Versuch mit der Restzeit.
# Bei 4 s im Hook: 2 s + 2 s; bei 8 s: 2,5 s + 5,5 s.
# Die Gesamtfrist bleibt unveraendert; hoechstens ein zusaetzlicher gh-Aufruf.
LESE_HAENGER_ZEIT = 2.5
# Wert: 3 s Restzeit. Quelle: obige Messung 2026-12-24, Maximum 1,39 s.
# Folge: nur ab 3 s teilen (beide Versuche mindestens 1,5 s vorgesehen);
# darunter genau ein Versuch mit der ganzen Restzeit statt nutzlosem Neuversuch.
LESE_NEUVERSUCH_MIN_REST = 3.0
_GH_ZEITUEBERSCHREITUNG = "gh ohne Antwort nach %g s"
# Wert: 10 gh-Prozesse je Python-Prozess, auch bei Sammel-Lesungen.
# Quelle: Messung 2026-12-24 an #1358, 954 Kommentare in 1,1-1,9 s.
# Folge: weitere Seiten warten innerhalb der Gesamtfrist; kleine Kommentar-Lesungen
# brauchen nur einen Aufruf, mit Ticket-Text zwei. Eine volle letzte Seite wird verfolgt.
LESE_PARALLEL = 10
_LESE_PLAETZE = BoundedSemaphore(LESE_PARALLEL)
# Wert: 60 s. Quelle: ticket_sitzung.GH_ZEITLIMIT (gleiche Grenze fuer schreibende gh-Aufrufe).
# Folge: ein haengender Schreibaufruf endet laut mit Exit 1.
SCHREIB_ZEIT = 60
_ZEILE = re.compile(r"^Halte-Tafel:\s*(.*)$")
_PAAR = re.compile(r"^([^=\s]+)=([^=\s]+)$")
_TABELLE_ZEILE = re.compile(r"^(\|\s*(%s)\s*\|.*\|\s*)(an|semi|aus)(\s*\|\s*)$" % "|".join(SCHLUESSEL))
_FUNDORT_LINK = re.compile(r"^https://github\.com/[^/\s]+/[^/\s]+/(issues|pull)/\d+#issuecomment-\d+$")


def tafel_gilt(env=None, *, wurzel=None):
    """Claude unveraendert; sonst nur belegter lokaler Orca-Chat im selben Worktree.

    Die Umgebung liefert nur den Suchschluessel, nie die Freigabe. Ein show-Abruf
    ueber die bestehende Naht/STARTER_ABFRAGE_ZEIT (1,3 s, M30a) ohne Retry;
    Ausfall oder uneindeutige Identitaet bedeutet alle Halte an.
    """
    env = os.environ if env is None else env
    if "CLAUDECODE" in env:
        return True
    import orca_ticket
    kennung = env.get(orca_ticket.SESSION_VAR, "").strip()
    if not kennung:
        return False
    import ticket_sitzung
    try:
        daten = orca_ticket.Naht().orca(
            "agent", "show", "orca_session_id:" + kennung,
            zeit=ticket_sitzung.STARTER_ABFRAGE_ZEIT)
    except orca_ticket.Abbruch as exc:
        print("Halte-Tafel: Orca-Identitaet nicht lesbar, alle an (%s)" % exc, file=sys.stderr)
        return False
    orte = daten.get("places") if isinstance(daten, dict) else None
    if (not isinstance(daten, dict) or daten.get("orcaSessionId") != kennung
            or daten.get("kind") != "chat" or not isinstance(orte, list)
            or len(orte) != 1):
        print("Halte-Tafel: Orca-Identitaet nicht eindeutig, alle an", file=sys.stderr)
        return False
    ort = orte[0]
    if (not isinstance(ort, dict) or ort.get("orcaSessionId") != kennung
            or ort.get("kind") != "chat" or ort.get("hostId") != "local"
            or ort.get("agent") not in ("codex", "pi", "opencode")):
        print("Halte-Tafel: kein belegter lokaler Orca-Chat, alle an", file=sys.stderr)
        return False
    # Vorhandener Pfadvertrag: ticket_sitzung._starter_nummer_abfragen und
    # orca_ticket.starter_nummer: worktreeId = <repo-id>::<pfad>.
    worktree = ort.get("worktreeId")
    repo, trenner, pfad = worktree.partition("::") if isinstance(worktree, str) else ("", "", "")
    try:
        passt = (bool(repo) and bool(trenner) and os.path.isabs(pfad)
                 and orca_ticket.norm(pfad) == orca_ticket.norm(
                     SKRIPTE.parent if wurzel is None else wurzel))
    except (OSError, ValueError) as exc:  # Orca-Pfad/Dateisystem an der Systemgrenze
        print("Halte-Tafel: Orca-Worktree nicht pruefbar, alle an (%s)" % exc, file=sys.stderr)
        return False
    if not passt:
        print("Halte-Tafel: Orca-Worktree passt nicht, alle an", file=sys.stderr)
        return False
    return True


def erlaubte_stellungen(schluessel):
    return STELLUNGEN_JE_SCHLUESSEL.get(schluessel, STELLUNGEN)


class GhGrund(str):
    """gh-Fehlergrund, der "keine eigene Tafel" bedeutet; `art`: `404` | `nicht angemeldet` | `gh fehlt`."""

    def __new__(cls, text, art):
        grund = str.__new__(cls, text)
        grund.art = art
        return grund


def grund_mit_zusatz(grund, zusatz):
    """Haengt einen Hinweis an einen Lesegrund an, ohne die Art eines `GhGrund` zu verlieren."""
    text = "%s; %s" % (grund, zusatz)
    return GhGrund(text, grund.art) if isinstance(grund, GhGrund) else text


def tafel_nr():
    return (os.environ.get(TAFEL_ENV) or "").strip() or TAFEL_TICKET


def _gh(args, zeit, eingabe=None):
    """gh-Aufruf an der Systemgrenze: (stdout, None) oder (None, Grund). Kein Wurf, keine Wiederholung."""
    import welle_merge as wm
    try:
        p = subprocess.run([*wm._gh_befehl(), *args], capture_output=True, text=True, encoding="utf-8",
                           timeout=zeit, cwd=wm.gh_ordner(SKRIPTE), input=eingabe, env=wm.gh_umgebung(args),
                           **verborgen_kwargs())
    except subprocess.TimeoutExpired:
        return None, _GH_ZEITUEBERSCHREITUNG % zeit
    except FileNotFoundError as exc:
        grund = "gh nicht startbar: %s" % exc
        # Ein fehlender Arbeitsordner wirft dieselbe Ausnahme, gh ist dann nicht "weg".
        return None, GhGrund(grund, "gh fehlt") if os.path.isdir(wm.gh_ordner(SKRIPTE)) else grund
    except (OSError, ValueError) as exc:
        return None, "gh nicht startbar: %s" % exc
    if p.returncode != 0:
        grund = "gh endete mit Exit %d: %s" % (p.returncode, (p.stderr or p.stdout).strip()[:200])
        if p.returncode == 4:
            return None, GhGrund(grund, "nicht angemeldet")
        if "HTTP 404" in (p.stderr or ""):
            return None, GhGrund(grund, "404")
        return None, grund
    return p.stdout, None


def ticket_mit_kommentaren_lesen(nr, zeit=LESE_ZEIT, repo="", *, mit_text=True):
    """REST-Text und ALLE Kommentarseiten unter einer Gesamtfrist; nie ein Teilstand.

    GitHub REST: issue.body darf null sein, issue.comments ist die Anzahl;
    Kommentare haben id/node_id, created_at, body, html_url und user.login (user darf null sein).
    Mit Text: Node-ID wie issue view, leere/null Kommentartexte erlaubt.
    Ohne Text: REST-ID und strenge nichtleere Texte fuer _kommentare_lesen.
    """
    import json
    from concurrent.futures import ThreadPoolExecutor
    from threading import Lock
    from welle_merge import TICKET_REPO

    ende = time.monotonic() + zeit
    fehler_schloss = Lock()
    erster_fehler = None
    ziel = repo if repo else TICKET_REPO
    pfad = "repos/%s/issues/%s" % (ziel, nr)

    def kopf(daten):
        if not isinstance(daten, dict):
            raise ValueError("Antwort ist kein Objekt")
        if type(daten.get("comments")) is not int or daten["comments"] < 0:
            raise ValueError("comments ist keine nichtnegative ganze Anzahl")
        if "body" not in daten or not (daten["body"] is None or isinstance(daten["body"], str)):
            raise ValueError("Text nicht lesbar")
        return daten

    def seite(daten):
        if not isinstance(daten, list):
            raise ValueError("Kommentarseite ist keine Liste")
        if len(daten) > 100:
            raise ValueError("Kommentarseite hat mehr als 100 Eintraege")
        aus = []
        for i, c in enumerate(daten):
            if not isinstance(c, dict):
                raise ValueError("Kommentar %d ist kein Objekt" % i)
            kid = c.get("id")
            if isinstance(kid, bool) or not isinstance(kid, (int, str)) or not str(kid).strip():
                raise ValueError("Kommentar %d ohne lesbare id" % i)
            for feld in ("html_url", "created_at"):
                if not isinstance(c.get(feld), str) or not c[feld].strip():
                    raise ValueError("Kommentar %d (id %s) ohne lesbares Feld %s" % (i, kid, feld))
            if ("body" not in c or not (c["body"] is None or isinstance(c["body"], str))
                    or (not mit_text and (c["body"] is None or not c["body"].strip()))):
                raise ValueError("Kommentar %d (id %s) ohne lesbares Feld body" % (i, kid))
            if mit_text and (not isinstance(c.get("node_id"), str) or not c["node_id"].strip()):
                raise ValueError("Kommentar %d ohne lesbare node_id" % i)
            user = c.get("user")
            if user is None:  # GitHub: geloeschter Benutzer hat user=null, Anzeige wie bisher '?'.
                login = None
            elif isinstance(user, dict) and isinstance(user.get("login"), str) and user["login"].strip():
                login = user["login"].removesuffix("[bot]")
            else:
                raise ValueError("Kommentar %d ohne lesbaren Benutzer" % i)
            aus.append({"id": c["node_id"] if mit_text else str(kid).strip(),
                        "_rest_id": str(kid).strip(), "createdAt": c["created_at"], "body": c["body"],
                        "url": c["html_url"], "author": {"login": login}})
        return aus

    class GhLesefehler(ValueError):
        """gh-Meldung unveraendert an bisherige Konsumenten weitergeben."""

    def lesen(url, pruefen):
        nonlocal erster_fehler
        try:
            with fehler_schloss:
                if erster_fehler is not None:
                    raise erster_fehler
            for versuch in range(2):
                rest = ende - time.monotonic()
                if rest <= 0:
                    raise ValueError("Zeitgrenze erreicht (Gesamtzeit der Lesung aufgebraucht)")
                if not _LESE_PLAETZE.acquire(timeout=rest):
                    raise ValueError("Zeitgrenze erreicht (Warten auf gh-Platz)")
                try:
                    with fehler_schloss:
                        if erster_fehler is not None:
                            raise erster_fehler
                    rest = ende - time.monotonic()
                    if rest <= 0:
                        raise ValueError("Zeitgrenze erreicht (Gesamtzeit der Lesung aufgebraucht)")
                    neuversuch_erlaubt = versuch == 0 and rest >= LESE_NEUVERSUCH_MIN_REST
                    aufruf_zeit = min(LESE_HAENGER_ZEIT, rest / 2) if neuversuch_erlaubt else rest
                    roh, grund = _gh(["api", url], aufruf_zeit)
                finally:
                    # Auch der Neuversuch muss sich einen freien gh-Platz holen.
                    _LESE_PLAETZE.release()
                if not (neuversuch_erlaubt and roh is None
                        and grund == _GH_ZEITUEBERSCHREITUNG % aufruf_zeit
                        and time.monotonic() < ende):
                    break
            if roh is None:
                raise GhLesefehler(grund)
            if time.monotonic() >= ende:
                raise ValueError("Zeitgrenze erreicht (Gesamtzeit der Lesung aufgebraucht)")
            return pruefen(json.loads(roh))
        except ValueError as exc:
            # Abbruch ist kein Zeitablauf: erster Fehler gilt auch bei anderer Future-Reihenfolge.
            with fehler_schloss:
                if erster_fehler is None:
                    erster_fehler = exc
                grund = erster_fehler
            raise grund

    def seiten_url(n):
        return pfad + "/comments?per_page=100&page=%d" % n

    try:
        with ThreadPoolExecutor(max_workers=LESE_PARALLEL) as pool:
            erste = pool.submit(lesen, seiten_url(1), seite)
            text = pool.submit(lesen, pfad, kopf) if mit_text else None
            seiten = [erste.result()]
            daten = text.result() if text is not None else {"body": None}
            # Eine kurze erste Seite ist ein vollstaendiger Einzel-Abruf. Der Kopf
            # darf bereits einen neueren Stand zaehlen; er widerlegt diese Seite nicht.
            if len(seiten[0]) == 100:
                if text is None:
                    daten = lesen(pfad, kopf)
                anzahl = daten["comments"]
                letzte = (anzahl + 99) // 100
                # Batches begrenzen auch die Warteschlange; Ausgabe bleibt in Seiten-Reihenfolge.
                for start in range(2, letzte + 1, LESE_PARALLEL):
                    auftraege = [pool.submit(lesen, seiten_url(n), seite)
                                 for n in range(start, min(start + LESE_PARALLEL, letzte + 1))]
                    seiten.extend(auftrag.result() for auftrag in auftraege)

                def ende_lesen():
                    if any(len(s) != 100 for s in seiten[:-1]):
                        raise ValueError("Kommentare unvollstaendig: kurze Seite vor letzter Seite")
                    while len(seiten[-1]) == 100:
                        seiten.append(lesen(seiten_url(len(seiten) + 1), seite))

                ende_lesen()
                if sum(map(len, seiten)) < anzahl:
                    # Einziger Neuabruf: letzte Seite kann aelter als der Kopf sein.
                    seiten[-1] = lesen(seiten_url(len(seiten)), seite)
                    ende_lesen()
                    if sum(map(len, seiten)) < anzahl:
                        raise ValueError("Kommentare unvollstaendig: %d gelesen, GitHub meldet %d"
                                         % (sum(map(len, seiten)), anzahl))
            kommentare = [c for s in seiten for c in s]
            if any(len({c[feld] for c in kommentare}) != len(kommentare)
                   for feld in ("id", "_rest_id")):
                raise ValueError("doppelte Kommentar-Kennungen (Seitenverschiebung beim Lesen?)")
            if time.monotonic() >= ende:
                raise ValueError("Zeitgrenze erreicht (Gesamtzeit der Lesung aufgebraucht)")
            for c in kommentare:
                del c["_rest_id"]
    except GhLesefehler as exc:
        return None, exc.args[0]  # unveraendert: `str(exc)` verloere die Art eines GhGrund
    except ValueError as exc:
        return None, "Antwort von gh nicht lesbar: %s" % exc
    daten["comments"] = kommentare
    return daten, None


def ticket_lesen(nr, zeit=LESE_ZEIT):
    """Text und Kommentare eines Tickets: (daten, None) oder (None, Grund)."""
    return ticket_mit_kommentaren_lesen(nr, zeit)


def tafel_lesen(zeit=LESE_ZEIT):
    return ticket_lesen(tafel_nr(), zeit)


def journal_lesen(kommentare):
    """Juengste gueltige Stellung je Schluessel aus den Kommentaren: ({schluessel: stellung}, [meldungen])."""
    stand, meldungen = {}, []
    # Reihenfolge der API ist zeitlich; sortiert wird nur stabil nach createdAt, damit "juengste gilt" nie raet.
    for k in sorted(kommentare, key=lambda c: str(c.get("createdAt") or "")):
        erste = ((k.get("body") or "").replace("\r\n", "\n").split("\n") or [""])[0].rstrip()
        treffer = _ZEILE.match(erste)
        if not treffer:
            continue
        for wort in re.split(r"[\s,]+", treffer.group(1).strip()):
            if not wort:
                continue
            paar = _PAAR.match(wort)
            schluessel, stellung = (paar.group(1).lower(), paar.group(2).lower()) if paar else (None, None)
            if schluessel in SCHLUESSEL and stellung in erlaubte_stellungen(schluessel):
                stand[schluessel] = stellung
            else:
                meldungen.append("Halte-Tafel-Zeile (%s): '%s' ungueltig, ignoriert"
                                 % (str(k.get("createdAt") or "?")[:10], wort))
    return stand, meldungen


def _familien_wirksam(ticket_daten, tafel_daten, tafel_grund, ticket_grund):
    """(stellung, herkunft) fuer `familien`; die erste passende Zeile gilt."""
    if ticket_daten is not None:
        ticket, _ = journal_lesen(ticket_daten["comments"])
        if "familien" in ticket:
            return ticket["familien"], "Ticket"
    if tafel_daten is None:
        # Ein Wackler beim Ticket koennte eine Ticket-Zeile `an` verdecken.
        if isinstance(tafel_grund, GhGrund) and (ticket_daten is not None or isinstance(ticket_grund, GhGrund)):
            return "aus", "keine eigene Tafel (%s)" % tafel_grund.art
    elif ticket_daten is not None:
        tafel, _ = journal_lesen(tafel_daten["comments"])
        if "familien" in tafel:
            return tafel["familien"], "Tafel"
    return GRUND_STELLUNG, "Grundstellung"


def wirksam(ticket_daten, tafel_daten, ticket_grund=None, tafel_grund=None):
    """Wirksame Stellung je Schluessel: ({schluessel: (stellung, herkunft)}, [meldungen]).

    Tafel oder Ticket nicht lesbar (daten None): alle `an` (S2), mit Meldung; ein `aus`/`semi` entsteht nie aus einem Fehler."""
    meldungen = []
    alle_an = {s: (GRUND_STELLUNG, "Grundstellung") for s in WIRKSAME_SCHLUESSEL}
    alle_an["familien"] = _familien_wirksam(ticket_daten, tafel_daten, tafel_grund, ticket_grund)
    if tafel_daten is None:
        meldungen.append("Tafel nicht lesbar, alle an (%s)" % tafel_grund)
        return alle_an, meldungen
    if ticket_daten is None:
        meldungen.append("Ticket nicht lesbar, alle an (%s)" % ticket_grund)
        return alle_an, meldungen
    tafel, m = journal_lesen(tafel_daten["comments"])
    meldungen += ["Tafel: " + x for x in m]
    ticket, m = journal_lesen(ticket_daten["comments"])
    meldungen += ["Ticket: " + x for x in m]
    erg = {}
    for s in WIRKSAME_SCHLUESSEL:
        if s in ticket:
            erg[s] = (ticket[s], "Ticket")
        elif s in tafel:
            erg[s] = (tafel[s], "Tafel")
        else:
            erg[s] = (GRUND_STELLUNG, "Grundstellung")
    return erg, meldungen


def _eltern_nachfragen(nr, ende):
    """`.../issues/<nr>/parent`: API-Adresse des Eltern-Tickets oder None. Nur die 404 "No parent issue found"
    heisst "kein Eltern-Ticket"; jede andere unklare Antwort ist ein ValueError."""
    import json
    from welle_merge import TICKET_REPO
    rest = LESE_ZEIT if ende is None else ende - time.monotonic()
    if rest <= 0:
        raise ValueError("Zeitgrenze erreicht")
    roh, grund = _gh(["api", "repos/%s/issues/%d/parent" % (TICKET_REPO, nr)], rest)
    if roh is None:
        if getattr(grund, "art", None) == "404" and "No parent issue found" in grund:
            return None
        raise ValueError("#%d Eltern-Verweis: %s" % (nr, grund))
    antwort = json.loads(roh)
    if not isinstance(antwort, dict) or type(antwort.get("number")) is not int or antwort["number"] <= 0:
        raise ValueError("#%d Eltern-Verweis: Antwort ohne Ticket-Nummer" % nr)
    return "%s/issues/%d" % (antwort.get("repository_url"), antwort["number"])


def _eltern_nummer(daten, nr, ende=None):
    """Nummer des Eltern-Tickets von `nr` (`parent_issue_url`; null = kein Eltern-Ticket).
    GitHub laesst das Feld bei Tickets ohne Eltern weg; dann entscheidet `/parent`, und `daten` merkt die Antwort."""
    from welle_merge import TICKET_REPO
    if "parent_issue_url" not in daten:
        daten["parent_issue_url"] = _eltern_nachfragen(nr, ende)
    url = daten["parent_issue_url"]
    if url is None:
        return None
    treffer = re.fullmatch(r"https://api\.github\.com/repos/([^/]+/[^/]+)/issues/(\d+)", str(url))
    if treffer is None or treffer.group(1).casefold() != TICKET_REPO.casefold():
        raise ValueError("Eltern-Verweis unlesbar oder in anderem Repo: %s" % url)
    return int(treffer.group(2))


def _marken(daten):
    labels = daten.get("labels")
    if not isinstance(labels, list) or any(not isinstance(m, dict) or not isinstance(m.get("name"), str)
                                           for m in labels):
        raise ValueError("Marken nicht lesbar")
    return {m["name"] for m in labels}


def planer_suchen(nr, ticket_daten, ende=None, gelesen=None):
    """(planer_nr, planer_daten, grund): naechster Vorfahr von `nr` mit der Marke `rolle:planer`.

    Alles None: kein Planer. `grund` gesetzt: Kette oder Marken nicht lesbar, oder ein Kreis - nie "kein Planer".
    `ende` ist die Frist nach `time.monotonic()`; `gelesen` ({nr: Daten}) erspart doppelte Lesungen eines Laufs."""
    kind, daten = int(nr), ticket_daten
    kette = {kind}
    gelesen = {} if gelesen is None else gelesen
    try:
        while True:
            eltern = _eltern_nummer(daten, kind, ende)
            if eltern is None:
                return None, None, None
            if eltern in kette:
                return None, None, "Kreis in der Eltern-Kette bei #%d" % eltern
            kette.add(eltern)
            kind = eltern
            daten = gelesen.get(eltern)
            if daten is None:
                rest = LESE_ZEIT if ende is None else ende - time.monotonic()
                if rest <= 0:
                    return None, None, "Zeitgrenze erreicht"
                daten, grund = ticket_lesen(eltern, rest)
                if daten is None:
                    return None, None, "#%d: %s" % (eltern, grund)
                gelesen[eltern] = daten
            if PLANER_MARKE in _marken(daten):
                return eltern, daten, None
    except ValueError as exc:
        return None, None, str(exc)


def _planer_anwenden(nr, erg, meldungen, ticket_daten, tafel_daten, ende=None, warnungen=None):
    """Nur `abschluss`: die Zeile am Planer schiebt sich zwischen Ticket und Tafel. Aendert `erg` und `meldungen`.
    Unlesbare Tafel oder unlesbares Ticket stehen schon auf `an`; dann wird nichts gelesen (nie `aus` aus einem Fehler).
    `meldungen` sperren; nicht sperrende Warnungen gehen in die Liste `warnungen`, ohne sie auf stderr."""
    if ticket_daten is None or tafel_daten is None or erg["abschluss"][1] == "Ticket":
        return
    planer, daten, grund = planer_suchen(nr, ticket_daten, ende)
    if grund is not None:
        erg["abschluss"] = (GRUND_STELLUNG, "Grundstellung")
        meldungen.append("Planer nicht lesbar, abschluss an (%s)" % grund)
        return
    if planer is None:
        return
    stand, m = journal_lesen(daten["comments"])
    # Nur ein ungueltiger juengster `abschluss`-Eintrag haelt an; alte oder fremde ungueltige Zeilen am Planer
    # sperren seine Tickets nicht (Warnung). "9999": kein Kommentar ist juenger, also zaehlt der ganze Stand.
    juengster = _juengster_stand(daten["comments"], "9999").get("abschluss")
    if juengster is not None and juengster[0] == "schlecht":
        erg["abschluss"] = (GRUND_STELLUNG, "Grundstellung")
        meldungen.append("Planer #%d: juengster abschluss-Eintrag '%s' ungueltig, abschluss an" % (planer, juengster[1]))
        return
    for x in m:
        warnung = "WARNUNG Halte-Tafel: Planer #%d: %s" % (planer, x)
        if warnungen is None:
            sys.stderr.write(warnung + "\n")
        else:
            warnungen.append(warnung)
    if "abschluss" in stand:
        erg["abschluss"] = (stand["abschluss"], "Planer #%d" % planer)


def tafel_zeile(erg, meldungen, tafel_daten, tafel_grund):
    """Eine Zeile fuer `ticket_sitzung.py wieder` (Pflicht in der Kurzform)."""
    if tafel_daten is None:
        stellung, herkunft = erg["familien"]
        if stellung == "an":
            return "Halte-Tafel: nicht lesbar, alle an (%s)" % tafel_grund
        return "Halte-Tafel: nicht lesbar, alle Halte an (%s), familien: %s (%s)" % (
            tafel_grund, stellung, "Ticket" if herkunft == "Ticket" else "keine eigene Tafel")
    gruppen = []
    for st in STELLUNGEN:
        namen = [s + (" (Ticket)" if erg[s][1] == "Ticket" else "") for s in WIRKSAME_SCHLUESSEL if erg[s][0] == st]
        if namen:
            gruppen.append("%s: %s" % (st, ", ".join(namen)))
    if all(v[0] == "an" for v in erg.values()):
        zeile = "Halte-Tafel: alle an"
    else:
        zeile = "Halte-Tafel: " + " · ".join(gruppen)
    if meldungen:
        zeile += " · Hinweis: " + "; ".join(meldungen)
    return zeile


def _nr_pruefen(roh):
    nr = str(roh).strip().lstrip("#")
    return nr if nr.isdigit() else None


def _schluessel_pruefen(roh):
    """(schluessel, None) oder (None, Fehlertext)."""
    s = str(roh).strip().lower()
    if s in ("h2", "2"):
        return None, "Halt 2 hat keinen Schalter (nicht rueckholbare Wirkung bleibt immer Halt)."
    if s == "vertretung":
        return None, "vertretung ist nur Anzeige; stellen nur mit scripts/vertretung_schalter.py an|aus im eigenen Terminal."
    if s in FESTE_SCHLUESSEL:
        return None, "'%s' ist fest an und hat keinen Schalter (wie Halt 2; Kern, Halte-Tafel)." % s
    if s not in SCHLUESSEL:
        return None, "unbekannter Schluessel '%s' (gueltig: %s)" % (roh, ", ".join(SCHLUESSEL))
    return s, None


def stellung(nr, schluessel, zeit=None, *, planer=True, warnungen=None):
    """Wirksame Stellung eines Schluessels: (stellung, herkunft, meldungen). Unlesbar -> ("an", ..., [Meldung]) (S2).

    `zeit` (#4033, E2; Vorgabe None = unveraendert, je Lesung `LESE_ZEIT`): eine Gesamt-Grenze in Sekunden fuer
    beide gh-Lesungen zusammen. Die erste bekommt `zeit`, die zweite die Restzeit (Uhr: `time.monotonic()`);
    ist sie aufgebraucht, entfaellt die zweite mit der Meldung "Zeitgrenze erreicht" (Folge: Stellung `an`, S2).

    `planer=False` (#6418): die Planer-Stufe von `abschluss` bleibt aus und die Eltern-Kette ungelesen. `orca_ticket.py`
    liest die Stufe nur im wirkenden Einzel-Lauf ohne Hans' Wort, offen wie geschlossen (`abschluss_stellung`).
    `warnungen` (Liste): nimmt die nicht sperrenden Meldungen zum Planer-Journal auf; ohne sie gehen sie auf stderr."""
    if schluessel == "vertretung":
        raise ValueError("vertretung ist kein Halt-Schalter; Wahrheit nur in vertretung_schalter.py")
    ende = None
    if zeit is None:
        tafel, tafel_grund = tafel_lesen()
        ticket, ticket_grund = ticket_lesen(nr)
    else:
        ende = time.monotonic() + zeit
        tafel, tafel_grund = tafel_lesen(zeit)
        rest = ende - time.monotonic()
        if rest <= 0:
            ticket, ticket_grund = None, "Zeitgrenze erreicht"
        else:
            ticket, ticket_grund = ticket_lesen(nr, rest)
    erg, meldungen = wirksam(ticket, tafel, ticket_grund, tafel_grund)
    if schluessel == "abschluss" and planer:
        _planer_anwenden(nr, erg, meldungen, ticket, tafel, ende, warnungen)
    return erg[schluessel][0], erg[schluessel][1], meldungen


def familien_stellung(nr=None):
    """(stellung, herkunft, meldungen) fuer `familien`; ohne Ticket-Nummer mit leerem Ticket-Journal."""
    if nr is not None:
        return stellung(nr, "familien")
    tafel, tafel_grund = tafel_lesen()
    erg, meldungen = wirksam({"comments": []}, tafel, None, tafel_grund)
    return erg["familien"][0], erg["familien"][1], meldungen


def rand_stellungen(nr, schluessel, gilt, herkunft=None):
    """Tafel-Systemgrenze fuer Verbraucher: {schluessel: stellung}. Jede Meldung/jeder Lesefehler/jede ungueltige
    Stellung setzt ALLE angefragten Schluessel auf `an`, ebenso `gilt` falsch oder `nr` None (Zeile auf stderr).
    Ein leerer Text als `nr` wird wie jede Kennung an den Stellungsleser gegeben.

    gh-Limits wie `stellung` (Lesen 8 s). `herkunft` (optional, dict) bekommt je Schluessel die Quelle.
    """
    alle_an = {s: GRUND_STELLUNG for s in schluessel}
    if not gilt or nr is None:
        sys.stderr.write("[HALTE-TAFEL] gilt nicht oder keine Ticket-Kennung; alle an\n")
        return alle_an
    werte, quellen, meldungen = {}, {}, []
    try:
        for s in alle_an:
            wert, quelle, hinweise = stellung(nr, s)
            meldungen.extend(hinweise)
            if wert not in STELLUNGEN:
                meldungen.append("ungueltige Stellung: %s" % wert)
            werte[s], quellen[s] = wert, quelle
    except (OSError, ValueError, TypeError, KeyError) as exc:
        meldungen.append("Tafel nicht lesbar: %s" % exc)
    if meldungen:
        sys.stderr.write("[HALTE-TAFEL] alle an: %s\n" % "; ".join(meldungen))
        return alle_an
    if herkunft is not None:
        herkunft.update(quellen)
    return werte


def cmd_zeigen(args):
    nr = _nr_pruefen(args.nr)
    if nr is None:
        print("FEHLER: Ticket-Nummer '%s' ist keine Zahl." % args.nr, file=sys.stderr)
        return 2
    schluessel = None
    if args.schluessel == "vertretung":
        schluessel, fehler = "vertretung", None
    elif args.schluessel is not None:
        schluessel, fehler = _schluessel_pruefen(args.schluessel)
        if fehler:
            print("FEHLER: " + fehler, file=sys.stderr)
            return 2
    tafel, tafel_grund = tafel_lesen()
    ticket, ticket_grund = ticket_lesen(nr)
    erg, meldungen = wirksam(ticket, tafel, ticket_grund, tafel_grund)
    if schluessel in (None, "abschluss"):
        _planer_anwenden(nr, erg, meldungen, ticket, tafel)
    for m in meldungen:
        print(m, file=sys.stderr)
    # Anzeige nur vom globalen Journal; nie in wirksam()/stellung() einspeisen.
    anzeige, _ = journal_lesen(tafel["comments"]) if tafel is not None else ({}, [])
    wert = anzeige.get("vertretung", VERTRETUNG_GRUND)
    if wert not in ("an", "aus"):
        wert = VERTRETUNG_GRUND
    erg["vertretung"] = (wert, "Anzeige, nicht wirksam")
    if schluessel is not None:
        print(erg[schluessel][0])
        return 0
    for s in SCHLUESSEL:
        print("%s: %s (%s)" % (s, erg[s][0], erg[s][1]))
    return 0


def _kommentar_text(schluessel, stellung, wortlaut, fundort):
    return "Halte-Tafel: %s=%s\nWortlaut Hans: „%s“\nFundort: %s" % (schluessel, stellung, wortlaut, fundort)


def _tabelle_nachziehen(body, global_stand):
    """Stellungs-Spalte der Anzeige-Tabelle aus dem Journal nachziehen: (neuer_text, fehlende_schluessel)."""
    gefunden, zeilen = set(), (body or "").replace("\r\n", "\n").split("\n")
    for i, z in enumerate(zeilen):
        t = _TABELLE_ZEILE.match(z)
        if t:
            gefunden.add(t.group(2))
            zeilen[i] = t.group(1) + global_stand.get(t.group(2), VERTRETUNG_GRUND if t.group(2) == "vertretung" else GRUND_STELLUNG) + t.group(4)
    return "\n".join(zeilen), [s for s in SCHLUESSEL if s not in gefunden]


def vertretung_anzeige_schreiben(stand):
    """Nur nach bestaetigter Datei-Umstellung aufgerufen, keine Wahrheit fuer Pruefer."""
    if stand not in ("an", "aus"):
        raise ValueError("vertretung kennt nur an/aus")
    text = "Halte-Tafel: vertretung=%s\nAnzeige aus geschuetzter Schalter-Datei (Bauplan S1)." % stand
    _, grund = _gh(["issue", "comment", tafel_nr(), "--body-file", "-"], SCHREIB_ZEIT, eingabe=text)
    if grund:
        print("FEHLER: Schalter umgestellt, Journal-Anzeige nicht geschrieben: " + grund, file=sys.stderr)
        return 1
    return 0


def cmd_setzen(args):
    fehler = []
    paar = _PAAR.match((args.paar or "").strip())
    schluessel = stellung = None
    if not paar:
        fehler.append("Form `<schluessel>=<stellung>` erwartet, bekommen: '%s'" % args.paar)
    else:
        schluessel, f = _schluessel_pruefen(paar.group(1))
        if f:
            fehler.append(f)
        stellung = paar.group(2).strip().lower()
        if stellung not in erlaubte_stellungen(schluessel):
            fehler.append("Stellung '%s' ungueltig (gueltig: %s)"
                          % (paar.group(2), ", ".join(erlaubte_stellungen(schluessel))))
    wortlaut = " ".join((args.wortlaut or "").split())
    if not wortlaut:
        fehler.append("--wortlaut fehlt oder ist leer (Hans' Wortlaut ist Pflicht)")
    fundort = (args.fundort or "").strip()
    if fundort.lower() in ("chat", "task"):
        fundort = fundort.capitalize()
    elif not _FUNDORT_LINK.match(fundort):
        fehler.append("--fundort muss `Chat`, `Task` oder ein Kommentar-Link (https://github.com/<owner>/<repo>/issues|pull/<nr>#issuecomment-<nr>) sein")
    ticket = None
    if args.ticket is not None:
        ticket = _nr_pruefen(args.ticket)
        if ticket is None:
            fehler.append("--ticket '%s' ist keine Zahl" % args.ticket)
    if fehler:
        for f in fehler:
            print("FEHLER: " + f, file=sys.stderr)
        print("Nichts geschrieben.", file=sys.stderr)
        return 2
    ziel = ticket or tafel_nr()
    text = _kommentar_text(schluessel, stellung, wortlaut, fundort)
    if args.dry_run:
        print("DRY-RUN: Kommentar an Ticket #%s%s:\n%s" % (ziel, "" if ticket else " (Tafel, global)", text))
        return 0
    import absender_vormerkung
    _, grund = _gh(["issue", "comment", ziel, "--body-file", "-"], SCHREIB_ZEIT, eingabe=absender_vormerkung.mit_sitzungsmarke(text))
    if grund:
        print("FEHLER: Kommentar an #%s nicht geschrieben: %s" % (ziel, grund), file=sys.stderr)
        return 1
    print("Kommentar an #%s geschrieben: %s=%s" % (ziel, schluessel, stellung))
    if ticket:
        return 0
    daten, grund = ticket_lesen(ziel, SCHREIB_ZEIT)
    if daten is None:
        print("FEHLER: Kommentar steht, Tabelle im Ticket-Text von #%s nicht nachgezogen (nicht lesbar: %s). "
              "Quelle ist das Kommentar-Journal; die Anzeige-Tabelle von Hand angleichen." % (ziel, grund),
              file=sys.stderr)
        return 1
    stand, _ = journal_lesen(daten["comments"])
    neu, fehlend = _tabelle_nachziehen(daten.get("body"), stand)
    if fehlend:
        print("FEHLER: Kommentar steht, Tabelle in #%s hat keine Zeile fuer: %s. Nicht geschrieben; "
              "Anzeige-Tabelle von Hand angleichen." % (ziel, ", ".join(fehlend)), file=sys.stderr)
        return 1
    if neu != (daten.get("body") or "").replace("\r\n", "\n"):
        _, grund = _gh(["issue", "edit", ziel, "--body-file", "-"], SCHREIB_ZEIT, eingabe=neu)
        if grund:
            print("FEHLER: Kommentar steht, Tabelle in #%s nicht geschrieben: %s" % (ziel, grund), file=sys.stderr)
            return 1
        print("Tabelle in #%s nachgezogen." % ziel)
    return 0


# ---------------------------------------------------------------------------------------------
# W-HT-3 (Ticket #1867): Protokoll-Zeile, Abhak-Ansicht, Messung
# ---------------------------------------------------------------------------------------------
MARKE = "halte-offen"
# Wert: 8 parallele Leser. Quelle: eigene Wahl (Netz-Hoeflichkeit, kein belegter Schaden bei 8; ungemessen).
# Folge: `messen` liest viele Tickets; ohne Parallelitaet wuerde die Messung bei ~150 Tickets mehrere Minuten dauern.
LESER_PARALLEL = 8
GEGENCHECK_ENTFAELLT = "entfällt, weil kein Grund"
PROTOKOLL_FELDER = (("frage", "Frage"), ("wahl", "Wahl"), ("grund", "Grund"),
                    ("rueckholweg", "Rückholweg"), ("gegencheck", "Gegencheck"))
HANDGRIFF_FELDER = (("handgriff", "Handgriff"), ("vorbereitet", "Vorbereitet"), ("warum", "Warum nur Hans"))
# Halt-Nummer -> Schalter. Halt 2 hat keinen Schalter (fest an); die uebrigen Nummern ohne Schalter sind
# "Stellung unbekannt", nie geraten.
HALT_SCHALTER = {"4": "h4", "5": "h5", "7": "h7", "8": "abschluss"}
HALT_FEST = ("2",)
# Stichwort-Naeherung fuer `Wartet auf Hans:` ohne Nummer (Zuordnung ungemessen, als Naeherung ausgewiesen).
FEST = "fest"  # Stichwort-Zuordnung auf einen festen Halt: kein Schalter, zulaessig
STICHWORTE = (("mehrdeutig", FEST), ("ziel-karte", FEST), ("zielkarte", FEST),
              ("abnahme", "beispiele"), ("beispiel", "beispiele"), ("abschluss", "abschluss"),
              ("schließen", "abschluss"), ("archiv", "abschluss"), ("kontext", "h7"), ("compact", "h7"),
              ("kern", "h4"), ("regel", "h4"), ("start", "start"))
SONSTIG = "sonstig"
_FELD = re.compile(r"^(Frage|Wahl|Grund|Rückholweg|Gegencheck|Verworfen|Zustand|Handgriff|Vorbereitet|Warum nur Hans|Fester Halt|Versuch|Fehlermeldung|Nach Ja|Herkunft):\s*(.*)$")
_KOPF_PROTOKOLL = re.compile(r"^## Halt-Protokoll (\d{4}-\d{2}-\d{2}) \(ticket-(\d+)\) — (\S+) · (semi|aus)\s*$")
_KOPF_HANDGRIFF = re.compile(r"^## Handgriff-Vorbereitung (\d{4}-\d{2}-\d{2}) \(ticket-(\d+)\)\s*$")
_KOPF_ABHAKEN = re.compile(r"^## Halt-Abhaken \d{4}-\d{2}-\d{2} \(ticket-(\d+)\) — Zeile (\d+) · (abgehakt|zurückgeholt|mitgeschlossen|weitergereicht an #\d+)\s*$")
# `Stopp (N)` und die echte Korpus-Form `Stopp (4)+(5)` (beliebig viele `+(N)`): Gruppe 1 = alle Klammern zusammen.
_STOPP = re.compile(r"^[\s>*_-]*Stopp (\([^)\n]+\)(?:\s*\+\s*\([^)\n]+\))*)", re.M)
_KLAMMER = re.compile(r"\(([^)\n]+)\)")
_WARTET = re.compile(r"^\s*Wartet auf Hans:", re.I)
# Pflicht-Form "nichts offen": `Wartet auf Hans: Nichts` (session_workflow.md Punkt 1 der Stand-Notiz und Punkt 5 des
# Entscheid-Kommentars: "genau `Wartet auf Hans: Nichts`"). Gross/klein egal, Leerraum und Satzpunkt am Ende erlaubt. Kein Halt.
_WARTET_NICHTS = re.compile(r"^\s*Wartet auf Hans:\s*Nichts\s*\.?\s*$", re.I)
_WARTET_NUMMERN = re.compile(r"Stopp (\(\d+\)(?:\s*\+\s*\(\d+\))*)|^\s*Wartet auf Hans:\s*(?:Halt\s*)?(\(\d+\)(?:\s*\+\s*\(\d+\))*)", re.I)
_DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _einzeilig(text):
    return " ".join(str(text or "").split())


def _erste_zeile(body):
    return ((body or "").replace("\r\n", "\n").split("\n") or [""])[0].rstrip()


def _kommentare_lesen(nr, zeit=LESE_ZEIT, repo=""):
    """Alle Kommentare ueber die gemeinsame vollstaendige Lesung, nie eine Teilmenge.
    `repo` = `owner/name` eines fremden Ticket-Repos; leer = festes Ticket-Repo."""
    daten, grund = ticket_mit_kommentaren_lesen(nr, zeit, repo, mit_text=False)
    return (daten["comments"], None) if daten is not None else (None, grund)


# Wert: 100 je Seite. Quelle: GitHub-Hoechstwert je Seite (`first:101` -> EXCESSIVE_PAGINATION, Commit 5b8d17f52).
# Folge: keine Obergrenze der Ticketzahl, je 100 Tickets eine Seite; alle Seiten muessen in SCHREIB_ZEIT passen.
_TICKET_ABFRAGE = ("query($owner:String!,$name:String!,$endCursor:String){repository(owner:$owner,name:$name)"
                   "{issues(first:100,after:$endCursor%s){totalCount pageInfo{hasNextPage endCursor} "
                   "nodes{number state title url}}}}")


def _ticket_liste(label=None):
    """ALLE Tickets (offen und geschlossen, optional nur mit Marke `label`) per GraphQL, seitenweise bis zum Ende:
    (liste, None) oder (None, Grund). Vollstaendigkeit wird bewiesen, nie angenommen (seitenweises
    Vollstaendigkeits-Muster): totalCount auf allen Seiten gleich, Nummern eindeutig, gelesen >= totalCount,
    letzte Seite hasNextPage false - sonst nie eine Teilliste."""
    import json
    from welle_merge import TICKET_REPO
    owner, name = TICKET_REPO.split("/")
    marken_filter = ",labels:[%s]" % json.dumps(label) if label else ""
    roh, grund = _gh(["api", "graphql", "--paginate", "--slurp", "-F", "owner=" + owner, "-F", "name=" + name,
                      "-f", "query=" + _TICKET_ABFRAGE % marken_filter], SCHREIB_ZEIT)
    if roh is None:
        return None, grund
    liste, total, weiter = [], None, True
    try:
        seiten = json.loads(roh)
        if not isinstance(seiten, list) or not seiten:
            raise ValueError("keine Seitenliste")
        for i, seite in enumerate(seiten):
            verb = seite
            for schluessel in ("data", "repository", "issues"):
                verb = verb.get(schluessel) if isinstance(verb, dict) else None
            info = verb.get("pageInfo") if isinstance(verb, dict) else None
            if not (isinstance(info, dict) and isinstance(info.get("hasNextPage"), bool)
                    and type(verb.get("totalCount")) is int and isinstance(verb.get("nodes"), list)
                    and all(isinstance(t, dict) and type(t.get("number")) is int for t in verb["nodes"])):
                raise ValueError("Seite %d ist keine Ticket-Liste" % (i + 1))
            if total is None:
                total = verb["totalCount"]
            elif verb["totalCount"] != total:
                raise ValueError("Ticket-Liste wechselte beim Lesen (totalCount %d auf Seite 1, %d auf Seite %d)"
                                 % (total, verb["totalCount"], i + 1))
            liste += verb["nodes"]
            weiter = info["hasNextPage"]
    except ValueError as exc:
        return None, "Antwort von gh nicht lesbar: %s" % exc
    if weiter:
        return None, "Ticket-Liste endet mit hasNextPage=true - unvollstaendig gelesen"
    if len({t["number"] for t in liste}) != len(liste):
        return None, "Ticket-Liste enthaelt doppelte Nummern (Seitenverschiebung beim Lesen?)"
    if len(liste) < total:
        return None, "Ticket-Liste unvollstaendig: %d gelesen, GitHub meldet %d (totalCount)" % (len(liste), total)
    return liste, None


def _gegencheck_ok(text):
    """Gegencheck-Feld: `entfällt, weil kein Grund` oder `Grund + Lauf-Kennung + Urteile` (mindestens drei Teile mit `+`)."""
    t = _einzeilig(text)
    if t == GEGENCHECK_ENTFAELLT:
        return True
    return len([p for p in t.split("+") if p.strip()]) >= 3


def _felder(body):
    erg = {}
    for z in (body or "").replace("\r\n", "\n").split("\n"):
        t = _FELD.match(z)
        if t and t.group(1) not in erg:
            erg[t.group(1)] = t.group(2).strip()
    return erg


def _zeilen_aus(kommentare):
    """(zeilen, geschlossen): Protokoll- und Handgriff-Zeilen in Zeitfolge; geschlossen = Menge der abgehakten Kommentar-Nrn."""
    zeilen, geschlossen = [], set()
    for k in sorted(kommentare, key=lambda c: str(c.get("createdAt") or "")):
        kopf = _erste_zeile(k["body"])
        t = _KOPF_PROTOKOLL.match(kopf)
        if t:
            zeilen.append({"art": "protokoll", "k": k, "datum": t.group(1), "schluessel": t.group(3), "stellung": t.group(4)})
            continue
        if _KOPF_HANDGRIFF.match(kopf):
            zeilen.append({"art": "handgriff", "k": k})
            continue
        t = _KOPF_ABHAKEN.match(kopf)
        if t:
            geschlossen.add(t.group(2))
    return zeilen, geschlossen


def offene_links(nr, repo="", zeit=LESE_ZEIT):
    """Offene Protokoll- und Handgriff-Zeilen EINES Tickets (gleiche Lese- und Abhak-Logik wie `offen`):
    ([Kommentar-Link, ...], None) oder (None, Grund). Nur Information fuer den Landen-PR, nie ein Tor."""
    kommentare, grund = _kommentare_lesen(nr, zeit, repo)
    if kommentare is None:
        return None, grund
    zeilen, geschlossen = _zeilen_aus(kommentare)
    return [z["k"]["url"] for z in zeilen if z["k"]["id"] not in geschlossen], None


def protokoll_zeile_pruefen(nr, kommentar_nr, schluessel, stellung, ziffer, repo="", zeit=LESE_ZEIT):
    """Belegt die Sitzungs-Abnahme: steht an Ticket `nr` die Protokoll-Zeile `kommentar_nr` mit Schluessel und
    Stellung, nennt ihr Grund-Feld die Pruefziffer `ziffer` als eigenes Wort und ist sie nicht zurueckgeholt?
    (True, None) oder (False, Grund). Nur lesend (ein `_kommentare_lesen`, keine Wiederholung); nicht lesbar ist
    nie True."""
    kommentare, grund = _kommentare_lesen(nr, zeit, repo)
    if kommentare is None:
        return False, "Protokoll-Zeile %s nicht pruefbar, Ticket-Kommentare nicht lesbar: %s" % (kommentar_nr, grund)
    kid = str(kommentar_nr)
    if not any(k["id"] == kid for k in kommentare):
        return False, "Protokoll-Zeile %s am Ticket nicht gefunden" % kid
    zeilen, _ = _zeilen_aus(kommentare)
    treffer = [z for z in zeilen if z["k"]["id"] == kid]
    if not treffer or treffer[0]["art"] != "protokoll":
        return False, "Kommentar %s ist keine Halt-Protokoll-Zeile" % kid
    zeile = treffer[0]
    if zeile["schluessel"] != schluessel:
        return False, ("Protokoll-Zeile %s: Schluessel weicht ab (Zeile: %s, erwartet: %s)"
                       % (kid, zeile["schluessel"], schluessel))
    if zeile["stellung"] != stellung:
        return False, ("Protokoll-Zeile %s: Stellung weicht ab (Zeile: %s, erwartet: %s)"
                       % (kid, zeile["stellung"], stellung))
    # `_zeilen_aus` fasst abgehakt und zurueckgeholt zusammen; nur zurueckgeholt entwertet die Zeile.
    for k in kommentare:
        t = _KOPF_ABHAKEN.match(_erste_zeile(k["body"]))
        if t and t.group(2) == kid and t.group(3) == "zurückgeholt":
            return False, "Protokoll-Zeile %s ist zurückgeholt" % kid
    if not re.search(r"(?<!\w)%s(?!\w)" % re.escape(ziffer), _felder(zeile["k"]["body"]).get("Grund", "")):
        return False, "Protokoll-Zeile %s nennt die Prüfziffer %s des Blocks nicht" % (kid, ziffer)
    return True, None


def _voll(z):
    """Vollstaendigkeits-Urteil einer Protokoll-Zeile: alle Felder gefuellt, Gegencheck in Form (`mehrdeutig` ist fest an, kein Schalter; das Pflichtfeld Verworfen entfällt)."""
    f = _felder(z["k"]["body"])
    pflicht = ["Frage", "Wahl", "Grund", "Rückholweg", "Gegencheck", "Zustand"]
    return all(f.get(n) for n in pflicht) and _gegencheck_ok(f["Gegencheck"])


def _formfehler(fehler):
    for f in fehler:
        print("FEHLER: " + f, file=sys.stderr)
    print("Nichts geschrieben.", file=sys.stderr)
    return 2


MARKE_FEHLT = 3   # intern: Kommentar steht, nur die Marke fehlt (nach aussen als Exit 1, siehe `_nach_aussen`)


def _nach_aussen(rc):
    """Kommandozeilen-Exit: der interne Code MARKE_FEHLT (3) wird wie bisher zu 1."""
    return 1 if rc == MARKE_FEHLT else rc


def _schreiben_mit_marke(nr, text, beschreibung, ausgabe=None):
    """Kommentar schreiben, dann Marke `halte-offen` setzen. 0 = beides; 1 = Kommentar nicht geschrieben;
    MARKE_FEHLT (3) = Kommentar geschrieben, Marke nicht gesetzt (Meldung sagt, was fehlt)."""
    import absender_vormerkung
    antwort, grund = _gh(["issue", "comment", nr, "--body-file", "-"], SCHREIB_ZEIT, eingabe=absender_vormerkung.mit_sitzungsmarke(text))
    if grund:
        print("FEHLER: Kommentar an #%s nicht geschrieben: %s" % (nr, grund), file=sys.stderr)
        return 1
    if ausgabe is not None:
        nummer = re.search(r"#issuecomment-(\d+)", antwort or "")
        if nummer:
            ausgabe["kommentar_nr"] = nummer.group(1)
    print("%s an #%s geschrieben: %s" % (beschreibung, nr, (antwort or "").strip()))
    _, grund = _gh(["issue", "edit", nr, "--add-label", MARKE], SCHREIB_ZEIT)
    if grund:
        print("FEHLER: Kommentar steht, Marke %s an #%s nicht gesetzt: %s" % (MARKE, nr, grund), file=sys.stderr)
        return MARKE_FEHLT
    return 0


def protokoll_schreiben(ticket, schluessel, stellung, frage, wahl, grund, rueckholweg, gegencheck, verworfen=None, ausgabe=None):
    """Halt-Protokoll-Zeile schreiben + Marke setzen (eine Logik fuer `protokoll` und `landen`, W-HT-7).

    0 = geschrieben; 2 = Formfehler ohne Schreiben; 1 = Kommentar nicht geschrieben (gh-Fehler, Meldung auf
    stderr); MARKE_FEHLT (3) = Kommentar geschrieben, nur die Marke nicht gesetzt (kein zweiter Kommentar noetig)."""
    import datetime
    fehler = []
    nr = _nr_pruefen(ticket) if ticket is not None else None
    if nr is None:
        fehler.append("--ticket fehlt oder ist keine Zahl")
    schluessel, f = _schluessel_pruefen(schluessel or "")
    if f:
        fehler.append("--schluessel: " + f)
    elif schluessel == "familien":
        fehler.append("--schluessel: familien ist kein Halt, es gibt keine Protokoll-Zeile")
    stellung = (stellung or "").strip().lower()
    if stellung not in ("semi", "aus"):
        fehler.append("--stellung muss semi oder aus sein (bei an wird keine Zeile geschrieben)")
    roh = {"frage": frage, "wahl": wahl, "grund": grund, "rueckholweg": rueckholweg, "gegencheck": gegencheck}
    werte = {name: _einzeilig(roh[schl]) for schl, name in PROTOKOLL_FELDER}
    for name, wert in werte.items():
        if not wert:
            fehler.append("Feld %s fehlt oder ist leer" % name)
    if werte["Gegencheck"] and not _gegencheck_ok(werte["Gegencheck"]):
        fehler.append("Feld Gegencheck: Form `Grund + Lauf-Kennung + Urteile` oder `%s` erwartet" % GEGENCHECK_ENTFAELLT)
    verworfen = _einzeilig(verworfen)
    if fehler:
        return _formfehler(fehler)
    zeilen = ["## Halt-Protokoll %s (ticket-%s) — %s · %s" % (datetime.date.today().isoformat(), nr, schluessel, stellung)]
    zeilen += ["%s: %s" % (name, werte[name]) for _, name in PROTOKOLL_FELDER]
    if verworfen:
        zeilen.append("Verworfen: " + verworfen)
    zeilen.append("Zustand: offen")
    if ausgabe is None:
        return _schreiben_mit_marke(nr, "\n".join(zeilen), "Halt-Protokoll")
    return _schreiben_mit_marke(nr, "\n".join(zeilen), "Halt-Protokoll", ausgabe=ausgabe)


def abschluss_stand_vorhanden(nr, pr, zeit=LESE_ZEIT):
    """Steht am Ticket (Repo des Projekts, dort schreibt `protokoll_schreiben`) schon eine Halt-Protokoll-Zeile mit
    Schluessel `abschluss`, deren Grund-Feld `PR #<pr>` nennt? (True/False, None) oder (None, Grund)."""
    kommentare, grund = _kommentare_lesen(str(nr), zeit)
    if kommentare is None:
        return None, grund
    zeilen, _ = _zeilen_aus(kommentare)
    marker = re.compile(r"(?<!\d)PR #%s(?!\d)" % re.escape(str(pr)))
    return any(z["art"] == "protokoll" and z["schluessel"] == "abschluss"
               and marker.search(_felder(z["k"]["body"]).get("Grund", "")) for z in zeilen), None


def cmd_protokoll(args):
    # Exit-Codes nach aussen unveraendert: 0 geschrieben, 1 gh-Fehler (auch Marke fehlt), 2 Formfehler
    return _nach_aussen(protokoll_schreiben(args.ticket, args.schluessel, args.stellung, args.frage, args.wahl,
                                            args.grund, args.rueckholweg, args.gegencheck, args.verworfen))


def _handgriff_normalisiert(text):
    return text.casefold().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))


def _handgriff_satzteile(grund):
    return re.split(r"[.;,:()!?\r\n]", _handgriff_normalisiert(grund))


def _handgriff_fester_halt(grund, *, verneinung_pruefen=True):
    """Halt 2 vor der Satzteilung; fuer den Erfolgs-Hinweis zaehlt auch die blosse Nennung."""
    text = _handgriff_normalisiert(grund)
    for treffer in re.finditer(r"\bhalt\s*(?:2\b|\(\s*2\s*\))", text):
        if not verneinung_pruefen or not re.search(r"\b(?:kein\w*|nicht|ohne)[ \t]*\Z", text[:treffer.start()]):
            return True
    stichworte = ("zugangsdaten", "anmeldung", "anmelden", "anzumelden", "anmeldedaten",
                 "login", "einloggen", "einzuloggen", "eingeloggt", "konto", "passwort", "passwörter",
                 "token", "schlüssel", "oauth", "nachricht nach außen", "/clear",
                 "löschung", "löschen", "löscht", "löschungs-tor", "gelöscht")
    stichworte += tuple(wort for wort, halt in STICHWORTE if halt == FEST)
    for teil in _handgriff_satzteile(grund):
        if verneinung_pruefen and re.search(r"\b(?:nicht|kein\w*|ohne)\b", teil):
            continue
        if any(_handgriff_normalisiert(wort) in teil for wort in stichworte):
            return True
    return False


# Gleiche Wortmenge wie loeschwoerter im Waechter; Test sichert den Vertrag ohne Hook-Import.
HANDGRIFF_LOESCHWOERTER = {"rm", "unlink", "shred", "del", "erase", "rd", "rmdir", "remove-item", "ri"}


def _handgriff_sitzungs_grund(grund):
    """Enges Netz gegen den haeufigen Sitzungs-Satz, keine allgemeine Beleg-Pflicht."""
    startwort = r"\b(?:start|starten|startet|oeffnen|oeffnet|eroeffnen|eroeffnet|sitzungsstart)\b"
    sitzungswort = (r"(?<![\w-])(?:(?P<mehrzahl>sessions|sitzungen|chats|sitzungsstart)|"
                   r"(?:(?:neu|weiter|zweit|eigen)(?:e|en|er)|eine[nr]?|keine)[ \t]+"
                   r"(?P<einzahl>session|sitzung|chat))(?![\w-])")
    teile = [teil for satz in _handgriff_satzteile(grund)
             for teil in re.split(r"(?:\s+und\s+|\s+[-–—]\s+)(?=.*\b(?:nicht|kein\w*)\b)", satz)]
    for teil in teile:
        if re.search(r"\b(?:nicht|kein\w*)\b", teil):
            continue
        if not re.search(r"\bnur\s+hans\b", teil):
            continue
        for treffer in re.finditer(sitzungswort, teil):
            anfang = treffer.start("mehrzahl" if treffer.group("mehrzahl") else "einzahl")
            # Hoechstens drei Woerter; Start-/Hans-Woerter heben jede Ortswort-Ausnahme auf.
            ort = re.search(r"\b(in|im|aus|waehrend|innerhalb|fuer|nach|bei|mit)\b((?:[ \t]+\w+){0,3})[ \t]*\Z",
                            teil[:anfang])
            if ort and not re.search(r"\b(?:nur|hans)\b|" + startwort, ort.group(2)):
                continue
            if re.search(startwort, teil) or re.match(r"\s+nur\s+hans\b", teil[treffer.end():]):
                return True
    return False


HANDGRIFF_FESTE_HALTE = {
    "loeschung": "Löschung", "nachricht": "Nachricht nach außen",
    "zugang": "Zugangsdaten/Anmeldung", "geld": "Geld/Lizenz",
    "geraet": "am Gerät", "urteil": "eigenes Urteil",
}
HANDGRIFF_NACHWEIS_FELDER = ("Fester Halt", "Versuch", "Fehlermeldung", "Nach Ja")
_HANDGRIFF_INSTALLATION = re.compile(
    r"\b(installieren|installiere|herunterladen|downloaden)\b|\blade\b.*\bherunter\b|"
    r"\b(winget|npm|pip|choco|scoop)\b[^.;]*\binstall\b", re.I)
_HANDGRIFF_RECHTEPRUEFUNG = re.compile(
    r"(?:commands?|parts?|operations?) requires? approval|requested permissions to .* but you haven't granted it|"
    r"Permission to use .* has been denied|denied by your permission settings|"
    r"denied by the Claude Code auto mode classifier|"
    r"rejected permission to use this specific tool call", re.I)


_HANDGRIFF_PLATZHALTER = re.compile(r"<[^<>\s]{1,40}>|\$\{?\w+\}?|%[A-Za-z_]\w*%")
_HANDGRIFF_GEHEIMNIS = re.compile(r"\bBearer\s+(?=[\w.~+/=-]*\d)[\w.~+/=-]{6,}|\bBasic\s+[\w+/=]{8,}"
 r"|://[^\s/:@]+:[^\s/@]+@"
 r"|--(?:password|passwd|token|api-?key|secret)(?:=|\s+)[^\s-]\S*"
 r"|\b\w*(?:password|passwd|passwort|token|api_?key|secret)=[^\s\"']\S*"
 r"|\bx-api-key:\s*\S{6,}"
 r"|(?<!\S)(?:-u\s*|--user(?:=|\s+))(?!\d+:\d+(?!\S))[^\s:]+:[^\s]+",re.I)


def cmd_handgriff(args):
    import datetime
    from secret_scan import scan_text

    # Vor jeder Ausgabe mit Feldinhalten und vor jedem Schreiben pruefen.
    for feld, name in (*HANDGRIFF_FELDER, ("versuch", "Versuch"),
                       ("fehler", "Fehlermeldung"), ("nach_ja", "Nach Ja")):
        text = getattr(args, feld) or ""
        kopie = _HANDGRIFF_PLATZHALTER.sub("", text)
        if scan_text(kopie) or _HANDGRIFF_GEHEIMNIS.search(kopie):
            return _formfehler([
                'Feld %s enthält vermutlich einen Zugangsschlüssel. '
                'Ersetze ihn durch <geschwärzt> und rufe erneut auf.' % name])
    fehler = []
    nr = _nr_pruefen(args.ticket) if args.ticket is not None else None
    if nr is None:
        fehler.append("--ticket fehlt oder ist keine Zahl")
    werte = {name: _einzeilig(getattr(args, schl)) for schl, name in HANDGRIFF_FELDER}
    for name, wert in werte.items():
        if not wert:
            fehler.append("Feld %s fehlt oder ist leer" % name)
    if fehler:
        return _formfehler(fehler)
    versuch, meldung, halt, nach_ja = (_einzeilig(getattr(args, name))
                                      for name in ("versuch", "fehler", "fester_halt", "nach_ja"))
    if halt and (versuch or meldung):
        return _formfehler(["Nur ein Nachweis: entweder --versuch mit --fehler oder --fester-halt."])
    if not (versuch or meldung or halt):
        return _formfehler([
            'Nachweis fehlt: --versuch "<Befehl>" mit --fehler "<Meldung wörtlich>", oder '
            '--fester-halt <loeschung|nachricht|zugang|geld|geraet|urteil>. Noch nicht versucht? '
            'Dann jetzt selbst versuchen; gelingt es, braucht es keinen Handgriff.'])
    if bool(versuch) != bool(meldung):
        return _formfehler(['--versuch und --fehler gehören zusammen; es fehlt --%s.'
                           % ("fehler" if versuch else "versuch")])
    if halt and halt not in HANDGRIFF_FESTE_HALTE:
        return _formfehler([
            '--fester-halt kennt nur loeschung, nachricht, zugang, geld, geraet, urteil. '
            'Fehlende Admin-Rechte sind keiner: Befehl ausführen und die Meldung mit '
            '--versuch/--fehler beilegen.'])
    if versuch and _HANDGRIFF_RECHTEPRUEFUNG.search(meldung) and not nach_ja:
        return _formfehler([
            'Das ist eine Sperre der Rechteprüfung Deiner Sitzung, noch kein Handgriff. '
            'Frag Hans im Chat mit genauem Befehl und Wirkung und führe ihn nach seinem Ja '
            'selbst aus. Bleibt er danach gesperrt, lege die Zeile mit --nach-ja "<Hans\' Wort>" '
            'ab. Löschen, Anmeldung und Befehle, die eine Regel Hans vorbehält: --fester-halt.'])
    if halt in ("zugang", "geld", "nachricht", "urteil") and _HANDGRIFF_INSTALLATION.search(werte["Handgriff"]):
        return _formfehler([
            'Installation oder Download zusammen mit einem festen Halt. Trenne: installiere '
            'selbst; Hans bekommt nur, was nur Hans kann (z. B. die Anmeldung). Scheitert die '
            'Installation, lege sie mit --versuch/--fehler ab.'])
    # Rohtext pruefen: _einzeilig() wuerde getrennte Saetze samt Verneinung zusammenziehen.
    if (_handgriff_sitzungs_grund(args.warum) and halt not in ("loeschung", "nachricht", "zugang")
            and not _handgriff_fester_halt(args.warum)):
        herkunft = {}
        start = rand_stellungen(nr, ("start",), tafel_gilt(), herkunft)["start"]
        if start in ("semi", "aus"):
            return _formfehler([
                '„Sessions startet nur Hans“ trägt hier nicht: Die Halte-Tafel-Zeile `start` '
                'steht für #%s auf `%s` (%s). Starte selbst, soweit die App es zulässt '
                '(`python scripts/orca_ticket.py auf <Nummer des zu startenden Tickets>`). Geht es '
                'technisch nicht, nenne als Grund nur das Hindernis (Fehlermeldung, fehlender Befehl), '
                'ohne den Sitzungs-Satz. Geht es um Anmeldung, Zugangsdaten oder eine Nachricht nach '
                'außen, nenne `Halt 2` im Grund.' % (nr, start, herkunft["start"])])
    zeilen = ["## Handgriff-Vorbereitung %s (ticket-%s)" % (datetime.date.today().isoformat(), nr)]
    zeilen += ["%s: %s" % (name, werte[name]) for _, name in HANDGRIFF_FELDER]
    if halt:
        zeilen.append("Fester Halt: " + HANDGRIFF_FESTE_HALTE[halt])
    else:
        zeilen += ["Versuch: " + versuch, "Fehlermeldung: " + meldung]
    if nach_ja:
        zeilen.append("Nach Ja: " + nach_ja)
    rc = _nach_aussen(_schreiben_mit_marke(nr, "\n".join(zeilen), "Handgriff-Vorbereitung"))
    hinweis_text = "\n".join([*(getattr(args, feld) for feld, _ in HANDGRIFF_FELDER),
                              versuch, meldung])
    if (rc == 0 and versuch and not nach_ja
            and not _handgriff_fester_halt(hinweis_text, verneinung_pruefen=False)
            and not re.search(r"\b(?:" + "|".join(re.escape(wort) for wort in HANDGRIFF_LOESCHWOERTER)
                              + r")\b", hinweis_text, re.I)):
        print("Hinweis: Scheitert das nur an einer Berechtigung, die Hans im Chat geben kann? "
              "Dann frag ihn jetzt im Chat mit dem genauen Befehl und seiner Wirkung, führe ihn nach "
              "seinem Ja selbst aus und hake diese Zeile mit seinem Wortlaut ab. "
              "Das gilt nicht für Löschen, Anmeldungen, Zugangsdaten und Befehle, die eine Regel "
              "Hans' eigenem Terminal vorbehält: Die bleiben Handgriff.")
    return rc


def cmd_abhaken(args):
    import datetime
    fehler = []
    nr = _nr_pruefen(args.ticket) if args.ticket is not None else None
    if nr is None:
        fehler.append("--ticket fehlt oder ist keine Zahl")
    zeile = str(args.zeile or "").strip()
    if not zeile.isdigit():
        fehler.append("--zeile fehlt oder ist keine Kommentar-Nummer")
    wortlaut = _einzeilig(args.wortlaut)
    if not wortlaut:
        fehler.append("--wortlaut fehlt oder ist leer (Hans' Wort ist Pflicht)")
    if fehler:
        return _formfehler(fehler)
    kommentare, grund = _kommentare_lesen(nr, SCHREIB_ZEIT)
    if kommentare is None:
        print("FEHLER: Kommentare von #%s nicht lesbar: %s. Nichts geschrieben." % (nr, grund), file=sys.stderr)
        return 1
    zeilen, geschlossen = _zeilen_aus(kommentare)
    if not [z for z in zeilen if z["k"]["id"] == zeile]:
        return _formfehler(["Zeile %s ist an #%s keine Halt-Protokoll- oder Handgriff-Zeile" % (zeile, nr)])
    if zeile in geschlossen:
        return _formfehler(["Zeile %s ist schon abgehakt oder zurückgeholt" % zeile])
    urteil = "zurückgeholt" if args.zurueckgeholt else "abgehakt"
    text = "## Halt-Abhaken %s (ticket-%s) — Zeile %s · %s\nWortlaut: „%s“" % (datetime.date.today().isoformat(), nr, zeile, urteil, wortlaut)
    import absender_vormerkung
    ausgabe, grund = _gh(["issue", "comment", nr, "--body-file", "-"], SCHREIB_ZEIT, eingabe=absender_vormerkung.mit_sitzungsmarke(text))
    if grund:
        print("FEHLER: Kommentar an #%s nicht geschrieben: %s" % (nr, grund), file=sys.stderr)
        return 1
    print("Halt-Abhaken an #%s geschrieben (Zeile %s · %s): %s" % (nr, zeile, urteil, (ausgabe or "").strip()))
    return marke_nach_abhaken(nr)


def marke_nach_abhaken(nr):
    """Frisch lesen, Marke entfernen und den Wettlauf durch Nachlesen schliessen."""
    frisch, grund = _kommentare_lesen(nr, SCHREIB_ZEIT)
    if frisch is None:
        print("FEHLER: Kommentar steht, aber die Kommentare von #%s sind nicht frisch lesbar (%s). Marke %s bleibt stehen "
              "(harmlos); erneut abhaken oder Marke von Hand prüfen." % (nr, grund, MARKE), file=sys.stderr)
        return 1
    frische_zeilen, frisch_zu = _zeilen_aus(frisch)
    if any(z["k"]["id"] not in frisch_zu for z in frische_zeilen):
        return 0
    _, grund = _gh(["issue", "edit", nr, "--remove-label", MARKE], SCHREIB_ZEIT)
    if grund:
        print("FEHLER: Kommentar steht, Marke %s an #%s nicht entfernt: %s" % (MARKE, nr, grund), file=sys.stderr)
        return 1
    print("Marke %s an #%s entfernt (keine offene Zeile mehr)." % (MARKE, nr))
    # Nach-Lesen schliesst die Ueberschneidung: `protokoll`/`handgriff` schreiben erst den Kommentar, dann die Marke. Eine
    # Zeile, deren Marke VOR dem Entfernen gesetzt wurde, ist darum beim Nach-Lesen sichtbar (Kommentar kam vor der Marke).
    # Wurde die Marke dieser Zeile durch unser Entfernen wieder geloescht, steht die Zeile offen da -> Marke zurueck, laut.
    # Bleibt ein Rest-Fenster (Kommentar nach dem Nach-Lesen, Marke gleich danach), setzt dessen Schreiber die Marke selbst
    # nach unserem Entfernen; die Marke geht nie durch unser Entfernen allein verloren.
    nach, grund = _kommentare_lesen(nr, SCHREIB_ZEIT)
    if nach is None:
        _, g2 = _gh(["issue", "edit", nr, "--add-label", MARKE], SCHREIB_ZEIT)
        print("FEHLER: Marke %s an #%s entfernt, aber die Kommentare sind danach nicht lesbar (%s); ob eine Zeile offen ist, ist "
              "unbekannt. Marke %s." % (MARKE, nr, grund, "vorsichtshalber wieder gesetzt" if not g2 else
                                         "NICHT wieder gesetzt (%s) - von Hand prüfen" % g2), file=sys.stderr)
        return 1
    nach_zeilen, nach_zu = _zeilen_aus(nach)
    if any(z["k"]["id"] not in nach_zu for z in nach_zeilen):
        _, grund = _gh(["issue", "edit", nr, "--add-label", MARKE], SCHREIB_ZEIT)
        if grund:
            print("FEHLER: Nach dem Entfernen steht an #%s eine neue offene Zeile, Marke %s konnte nicht wieder gesetzt werden: %s"
                  % (nr, MARKE, grund), file=sys.stderr)
            return 1
        print("WARNUNG: Nach dem Entfernen stand an #%s eine neue offene Zeile (anderer Lauf gleichzeitig); Marke %s wieder gesetzt."
              % (nr, MARKE), file=sys.stderr)
    return 0


def offene_zeilen(nr, arten=("handgriff",), repo="", zeit=LESE_ZEIT):
    """Offene Journal-Zeilen; Lesefehler ist nie eine leere Liste."""
    kommentare, grund = _kommentare_lesen(nr, zeit, repo)
    if kommentare is None:
        return None, grund
    zeilen, geschlossen = _zeilen_aus(kommentare)
    return [_handgriff_daten(z) for z in zeilen
            if z["art"] in arten and z["k"]["id"] not in geschlossen], None


ARTEN_ALLE = ("handgriff", "protokoll")
AUTOMATIK_GRUND = "Ticket #%s geschlossen (ende); Stellung aus, Entscheid steht im Protokoll, kein Abhaken erwartet"
SCHREIBZEITEN_DATEI = Path(__file__).resolve().parents[1] / "_runtime" / "halte_schreibzeiten.json"


def arten_lesen(wert):
    return ARTEN_ALLE if wert == "alle" else (wert,)


def _hat_marke(nr):
    tickets, grund = _ticket_liste(MARKE)
    if tickets is None:
        raise RuntimeError("Marken nicht lesbar: " + str(grund))
    return any(str(t["number"]) == str(nr) for t in tickets)


def _handgriff_daten(z):
    k = z["k"]
    return {"art": z["art"], "schluessel": z.get("schluessel"), "stellung": z.get("stellung"),
            "id": k["id"], "url": k["url"], "felder": _felder(k["body"]),
            "datum": _KOPF_HANDGRIFF.match(_erste_zeile(k["body"])).group(1)
            if z["art"] == "handgriff" else z["datum"]}


def entscheid_lesen(alle=None, zeilen=(), grund="", protokolle=None, standard=False):
    """CLI-Form in einen wirkungsfreien Entscheid uebersetzen."""
    einzel = {}
    for roh in zeilen:
        k, sep, wert = roh.partition("=")
        if not sep or not k.isdigit() or k in einzel:
            raise ValueError("--zeile/--handgriff erwartet eindeutiges K=mit|weiter:Z")
        einzel[k] = wert
    for wert in [alle, protokolle, *einzel.values()]:
        if wert is not None and wert != "mit" and not re.fullmatch(r"weiter:[1-9][0-9]*", wert):
            raise ValueError("Entscheid erwartet mit oder weiter:<Zahl>")
    if "mit" in [alle, *einzel.values()] and not _einzeilig(grund):
        raise ValueError("mit verlangt --grund/--handgriffe-grund")
    return {"alle": alle, "zeilen": einzel, "grund": grund,
            "protokolle": protokolle, "standard": standard}


def _ticket_zustand(nr):
    import json
    roh, grund = _gh(["issue", "view", str(nr), "--json", "state"], LESE_ZEIT)
    if grund:
        raise RuntimeError(grund)
    try:
        zustand = json.loads(roh)["state"]
        if zustand not in ("OPEN", "CLOSED"):
            raise ValueError("ungueltiger Zustand")
        return zustand
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("Ticket #%s nicht lesbar: %s" % (nr, exc)) from exc


def _ziel_pruefen(nr, ziel):
    if not str(ziel).isdigit() or int(ziel) <= 0 or int(ziel) == int(nr):
        raise ValueError("Ziel muss eine Ticket-Zahl ungleich Quelle sein")
    if _ticket_zustand(ziel) != "OPEN":
        raise ValueError("Ziel #%s ist nicht offen" % ziel)


def _quellzeilen(nr, arten=("handgriff",)):
    kommentare, grund = _kommentare_lesen(nr)
    if kommentare is None:
        raise RuntimeError(grund)
    zeilen, _ = _zeilen_aus(kommentare)
    return {z["k"]["id"]: _handgriff_daten(z) for z in zeilen if z["art"] in arten
            and re.search(r"\(ticket-%s\)" % re.escape(str(nr)), _erste_zeile(z["k"]["body"]))}


def entscheide_pruefen(nr, offen, entscheide, grund=None, arten=("handgriff",)):
    """Gesamten Entscheid vor der ersten Wirkung pruefen; erledigte IDs sind wiederholbar."""
    e = entscheide or {}
    einzel = e.get("zeilen", {})
    if einzel:
        bekannt = _quellzeilen(nr, arten)
        for kid in einzel:
            if kid not in bekannt:
                raise ValueError("Zeile %s ist an #%s keine Zeile der gewaehlten Art: %s%s"
                                 % (kid, nr, ", ".join(arten),
                                    " (kein Handgriff)" if tuple(arten) == ("handgriff",) else ""))
    plan, ziele = [], set()
    for z in offen:
        g = e.get("gruende", {}).get(z["id"], e.get("grund", "") if grund is None else grund)
        if z["art"] == "protokoll":
            wert = einzel.get(z["id"], e.get("protokolle"))
            # Die Pauschale weiter gilt nur fuer semi; aus braucht eine Einzelwahl.
            if z["stellung"] == "aus" and z["id"] not in einzel and e.get("standard"):
                wert, g = "mit", AUTOMATIK_GRUND % nr
            if wert is None and not e.get("standard"):
                wert = e.get("alle")
            if z["stellung"] == "semi" and (wert is None or wert == "mit"):
                raise ValueError("Zeile %s: semi bleibt offen; --protokolle weiter:<Z> erforderlich" % z["id"])
        else:
            wert = einzel.get(z["id"], e.get("alle"))
        if wert is None:
            if z["art"] == "protokoll":
                raise ValueError("Offene Zeilen (protokoll): %s. Entscheid bei halte_tafel.py "
                                 "handgriffe-erledigen --arten protokoll mit --alle mit|weiter:Z "
                                 "oder --zeile K=mit|weiter:Z."
                                 % ", ".join("Zeile %s: %s (%s)" % (x["id"], x["felder"].get("Frage", ""), x["url"])
                                             for x in offen if x["art"] == "protokoll"))
            raise ValueError("Offene Handgriffe: %s. Entscheid mit --handgriffe mit|weiter:Z oder "
                             "--handgriff K=mit|weiter:Z; alternativ halte_tafel.py handgriffe-erledigen."
                             % ", ".join("Zeile %s: %s (%s)" % (x["id"], x["felder"].get("Handgriff", ""), x["url"]) for x in offen if x["art"] == "handgriff"))
        ziel = None
        if wert == "mit":
            if not _einzeilig(g):
                raise ValueError("mit verlangt --grund/--handgriffe-grund")
        elif re.fullmatch(r"weiter:[1-9][0-9]*", wert):
            ziel = wert.split(":")[1]
            if ziel not in ziele:
                _ziel_pruefen(nr, ziel)
                ziele.add(ziel)
        else:
            raise ValueError("Entscheid erwartet mit oder weiter:<Zahl>")
        plan.append({"zeile": z, "zustand": wert, "grund": g, "ziel": ziel})
    return plan


def ziel_zeile_anlegen(quelle_nr, zeile, ziel):
    """Herkunft ist der Wiederholungs-Schluessel; auch vorhandene Zeilen bekommen ihre Marke."""
    import datetime
    ziel = str(ziel)
    _ziel_pruefen(quelle_nr, ziel)
    kommentare, grund = _kommentare_lesen(ziel)
    if kommentare is None:
        raise RuntimeError(grund)
    for k in kommentare:
        if ((_KOPF_HANDGRIFF.match(_erste_zeile(k["body"]))
             or _KOPF_PROTOKOLL.match(_erste_zeile(k["body"])))
                and zeile["url"] in _felder(k["body"]).get("Herkunft", "").split()):
            if not _hat_marke(ziel):
                _, grund = _gh(["issue", "edit", ziel, "--add-label", MARKE], SCHREIB_ZEIT)
                if grund:
                    raise RuntimeError("Ziel-Zeile steht, Marke fehlt: " + grund)
            return k["url"]
    f = zeile["felder"]
    protokoll = zeile["art"] == "protokoll"
    felder = PROTOKOLL_FELDER if protokoll else HANDGRIFF_FELDER
    if not all(f.get(name) for _, name in felder):
        raise ValueError("Quell-Zeile hat unlesbare Felder")
    text = "## %s %s (ticket-%s)" % ("Halt-Protokoll" if protokoll else "Handgriff-Vorbereitung",
                                                datetime.date.today().isoformat(), ziel)
    if protokoll:
        text += " — %s · %s" % (zeile["schluessel"], zeile["stellung"])
    text += "\n" + "\n".join("%s: %s" % (name, f[name]) for _, name in felder)
    if not protokoll:
        for name in HANDGRIFF_NACHWEIS_FELDER:
            if name in f:
                text += "\n%s: %s" % (name, f[name])
    if protokoll:
        if f.get("Verworfen"):
            text += "\nVerworfen: " + f["Verworfen"]
        text += "\nZustand: offen"
    text += "\nHerkunft: #%s · %s · angelegt %s" % (quelle_nr, zeile["url"], zeile["datum"])
    ausgabe = {}
    rc = _schreiben_mit_marke(ziel, text, "Halt-Protokoll" if protokoll else "Handgriff-Vorbereitung", ausgabe)
    if rc:
        raise RuntimeError("Ziel-Zeile/Marke nicht vollstaendig geschrieben (Exit %s)" % rc)
    if "kommentar_nr" not in ausgabe:
        raise RuntimeError("Ziel-Zeile geschrieben, Kommentar-Link nicht lesbar; erneut versuchen")
    return zeile["url"].split("/issues/")[0] + "/issues/%s#issuecomment-%s" % (ziel, ausgabe["kommentar_nr"])


def zeile_erledigen(nr, zeile, zustand, grund, ziel=None):
    import datetime
    import absender_vormerkung
    urteil = "mitgeschlossen" if zustand == "mit" else "weitergereicht an #%s" % zustand.split(":")[1]
    text = "## Halt-Abhaken %s (ticket-%s) — Zeile %s · %s" % (datetime.date.today().isoformat(), nr, zeile["id"], urteil)
    if ziel:
        text += "\nZiel-Zeile: " + ziel
    if grund:
        text += "\nGrund: „%s“" % _einzeilig(grund)
    _, fehler = _gh(["issue", "comment", str(nr), "--body-file", "-"], SCHREIB_ZEIT,
                    eingabe=absender_vormerkung.mit_sitzungsmarke(text))
    if fehler:
        raise RuntimeError(fehler)
    return urteil


def handgriffe_erledigen(nr, entscheide, grund="", arten=("handgriff",)):
    """Gemeinsame Wirkung fuer ende, Einzel-CLI und Altbestand; Abbruch beim ersten Fehler."""
    offen, fehler = offene_zeilen(nr, arten)
    if offen is None:
        raise RuntimeError(fehler)
    if entscheide.get("nur_genannte"):
        offen = [z for z in offen if z["id"] in entscheide["zeilen"]]
    plan = entscheide_pruefen(nr, offen, entscheide, grund or None, arten)
    ergebnis = []
    try:
        for p in plan:
            link = ziel_zeile_anlegen(nr, p["zeile"], p["ziel"]) if p["ziel"] else None
            urteil = zeile_erledigen(nr, p["zeile"], p["zustand"], p["grund"], link)
            ergebnis.append((p["zeile"]["id"], urteil, link))
        if (ergebnis or (not offen and _hat_marke(nr))) and marke_nach_abhaken(str(nr)):
            raise RuntimeError("Marken-Nachzug gescheitert")
    except (RuntimeError, ValueError) as exc:
        raise RuntimeError("teilweise erledigt (%s); erneut versuchen: %s" % (ergebnis, exc)) from exc
    return ergebnis


def cmd_handgriffe_erledigen(args):
    try:
        if not _nr_pruefen(args.ticket):
            raise ValueError("--ticket muss eine Zahl sein")
        e = entscheid_lesen(args.alle, args.zeile, args.grund)
        arten = arten_lesen(args.arten)
        offen, grund = offene_zeilen(args.ticket, arten)
        if offen is None:
            raise RuntimeError(grund)
        plan = entscheide_pruefen(args.ticket, offen, e, arten=arten)
        if args.trockenlauf:
            for p in plan:
                print("#%s Zeile %s: %s" % (args.ticket, p["zeile"]["id"], p["zustand"]))
        else:
            for k, zustand, link in handgriffe_erledigen(args.ticket, e, arten=arten):
                print("#%s Zeile %s: %s %s" % (args.ticket, k, zustand, link or ""))
        return 0
    except ValueError as exc:
        return _formfehler([str(exc)])
    except RuntimeError as exc:
        print("FEHLER: " + str(exc), file=sys.stderr)
        return 1


def cmd_handgriff_wiederherstellen(args):
    try:
        if not _nr_pruefen(args.ticket):
            raise ValueError("--ticket muss eine Zahl sein")
        zeilen = _quellzeilen(args.ticket, arten_lesen(args.arten))
        if args.zeile not in zeilen:
            raise ValueError("Zeile %s ist an #%s keine Zeile der gewaehlten Art: %s"
                             % (args.zeile, args.ticket, ", ".join(arten_lesen(args.arten))))
        print(ziel_zeile_anlegen(args.ticket, zeilen[args.zeile], args.ziel))
        return 0
    except ValueError as exc:
        return _formfehler([str(exc)])
    except RuntimeError as exc:
        print("FEHLER: " + str(exc), file=sys.stderr)
        return 1


def jetzt():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc)


class BudgetErreicht(Exception):
    """Betrieblicher Teil-Lauf-Stopp, kein gh-Fehler und nicht als solcher zu verpacken."""


def schreibplatz_reservieren(limit):
    """Gleitende Stunde, dauerhaft VOR Wirkung; auch fehlgeschlagene Aufrufe zaehlen."""
    import datetime
    import json
    import tempfile
    if not limit:
        return
    datei = SCHREIBZEITEN_DATEI
    zeit = jetzt()
    if datei.exists():
        try:
            roh = json.loads(datei.read_text(encoding="utf-8"))
            if not isinstance(roh, list) or not all(isinstance(t, str) for t in roh):
                raise ValueError("Zeitstempel-Liste erwartet")
            zeiten = [datetime.datetime.fromisoformat(t) for t in roh]
            if any(t.tzinfo is None for t in zeiten):
                raise ValueError("UTC-Zeiten erwartet")
        except (ValueError, TypeError) as exc:
            raise RuntimeError("Budget-Datei unlesbar: %s" % exc) from exc
    else:
        print("Budget-Datei fehlt; wird angelegt.", file=sys.stderr)
        zeiten = []
    zeiten = sorted(t for t in zeiten if zeit - t < datetime.timedelta(hours=1))
    if len(zeiten) >= limit:
        fruehestens = zeiten[len(zeiten) - limit] + datetime.timedelta(hours=1)
        raise BudgetErreicht("Budget erreicht: %s Schreibaufrufe in 60 Minuten, weiter frühestens um %s"
                             % (limit, fruehestens.astimezone(datetime.timezone.utc).strftime(
                                 "%H:%M:%S.%f UTC am %Y-%m-%d")))
    zeiten.append(zeit)
    datei.parent.mkdir(parents=True, exist_ok=True)
    # Ein Prozess je Werkzeug/Worktree (Plan: keine Parallelitaet).
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=datei.parent,
                                     prefix=datei.name + ".", delete=False) as tmp:
        json.dump([t.isoformat() for t in zeiten], tmp)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, datei)


def cmd_handgriffe_altbestand(args):
    import shlex
    from contextlib import contextmanager

    @contextmanager
    def schreibpause():
        # 1 s laut Pipeline-Werte #4632 (GitHub content-generating requests).
        original = globals()["_gh"]
        geschrieben = False

        def gebremst(argv, zeit, eingabe=None):
            nonlocal geschrieben
            schreibt = argv[:2] in (["issue", "comment"], ["issue", "edit"])
            if schreibt:
                if geschrieben:
                    time.sleep(args.pause)
                schreibplatz_reservieren(args.schreib_limit)
                geschrieben = True
                zaehler[0] += 1
            return original(argv, zeit, eingabe)

        globals()["_gh"] = gebremst
        try:
            yield
        finally:
            globals()["_gh"] = original

    zaehler = [0]
    try:
        if args.pause < 0 or args.schreib_limit < 0:
            raise ValueError("--pause und --schreib-limit muessen >= 0 sein")
        arten = arten_lesen(args.arten)
        gruppen = {}
        for n, roh in enumerate(Path(args.liste).read_text(encoding="utf-8").splitlines(), 1):
            if not roh.strip() or roh.lstrip().startswith("#"):
                continue
            teile = shlex.split(roh)
            if len(teile) not in (3, 4) or not all(x.isdigit() for x in teile[:2]):
                raise ValueError("Liste Zeile %s: Ticket Kommentar-Nr Entscheid [Grund] erwartet" % n)
            nr, kid, wert = teile[:3]
            g = teile[3] if len(teile) == 4 else ""
            entscheid_lesen(None, [kid + "=" + wert], g)
            e = gruppen.setdefault(nr, {"zeilen": {}, "gruende": {}})
            if kid in e["zeilen"]:
                raise ValueError("Doppelte Zeile %s an #%s" % (kid, nr))
            e["zeilen"][kid], e["gruende"][kid] = wert, g
        # Formfehler (auch semi=mit) in der gesamten Liste vor erster Schreibwirkung finden.
        for nr, e in gruppen.items():
            if _ticket_zustand(nr) == "OPEN":
                continue
            offen, fehler = offene_zeilen(nr, arten)
            if offen is None:
                raise RuntimeError(fehler)
            entscheide_pruefen(nr, [z for z in offen if z["id"] in e["zeilen"]], e, arten=arten)
        with schreibpause():
            for nr, e in gruppen.items():
                start = time.monotonic()
                print("Altbestand #%s ... (Schreibaufrufe %s)" % (nr, zaehler[0]), file=sys.stderr, flush=True)
                if _ticket_zustand(nr) == "OPEN":
                    print("#%s OPEN: uebersprungen" % nr)
                    continue
                offen, grund = offene_zeilen(nr, arten)
                if offen is None:
                    raise RuntimeError(grund)
                auswahl = [z for z in offen if z["id"] in e["zeilen"]]
                plan = entscheide_pruefen(nr, auswahl, e, arten=arten)
                for kid in e["zeilen"]:
                    if not any(z["id"] == kid for z in auswahl):
                        print("#%s Zeile %s: schon erledigt, uebersprungen" % (nr, kid))
                for p in plan:
                    print("#%s Zeile %s: %s" % (nr, p["zeile"]["id"], p["zustand"]))
                if args.ausfuehren:
                    handgriffe_erledigen(nr, {**e, "nur_genannte": True}, arten=arten)
                print("Altbestand #%s: %.2f s, Schreibaufrufe %s" % (nr, time.monotonic() - start, zaehler[0]),
                      file=sys.stderr, flush=True)
        return 0
    except BudgetErreicht as exc:
        print(str(exc), file=sys.stderr)
        return 4
    except (ValueError, OSError) as exc:
        return _formfehler([str(exc)])
    except RuntimeError as exc:
        print("FEHLER: Altbestand abgebrochen, Stand bleibt wiederholbar: " + str(exc), file=sys.stderr)
        return 1


def _alter(createdat):
    import datetime
    try:
        t = datetime.datetime.fromisoformat(createdat.replace("Z", "+00:00"))
        tage = (datetime.datetime.now(datetime.timezone.utc) - t).days
    except ValueError:
        return "Alter unbekannt"
    return "%d Tage alt" % max(tage, 0)


def _eintrag(nr, z):
    k = z["k"]
    f = _felder(k["body"])
    if z["art"] == "handgriff":
        warum = f.get("Warum nur Hans", "")
        if "Fester Halt" in f:
            warum += " (Nachweis: fester Halt %s)" % f["Fester Halt"]
        elif "Versuch" in f and "Fehlermeldung" in f:
            warum += " (Nachweis: Versuch, Befehl und Meldung am Link)"
        return ("- #%s · Handgriff: %s · Befehl: `%s` · Warum nur Hans: %s · %s · [Link](%s)"
                % (nr, f.get("Handgriff", ""), f.get("Vorbereitet", ""), warum, _alter(k["createdAt"]), k["url"]))
    return ("- #%s · Halt %s · Stellung %s · %s · Frage: %s · Wahl: %s · Rückholweg: %s · [Link](%s)"
            % (nr, z["schluessel"], z["stellung"], _alter(k["createdAt"]), f.get("Frage", ""), f.get("Wahl", ""),
               f.get("Rückholweg", ""), k["url"]))


def _parallel_lesen(nummern):
    """{nr: (kommentare|None, grund|None)} fuer alle Tickets, LESER_PARALLEL gleichzeitig."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=LESER_PARALLEL) as pool:
        return dict(zip(nummern, pool.map(_kommentare_lesen, nummern)))


def _offene_sammeln():
    tickets, grund = _ticket_liste(MARKE)
    if tickets is None:
        raise RuntimeError("Ticket-Liste mit Marke %s nicht lesbar: %s" % (MARKE, grund))
    nummern = [str(t["number"]) for t in tickets]
    gelesen = _parallel_lesen(nummern)
    sammlung, nicht_lesbar = [], []
    for t in tickets:
        nr = str(t["number"])
        kommentare, grund = gelesen[nr]
        if kommentare is None:
            nicht_lesbar.append("Ticket #%s nicht lesbar: %s" % (nr, grund))
            continue
        zeilen, geschlossen = _zeilen_aus(kommentare)
        sammlung.extend((nr, t["state"], z) for z in zeilen if z["k"]["id"] not in geschlossen)
    return sammlung, nicht_lesbar


def cmd_zaehlen(args):
    import json
    try:
        sammlung, fehler = _offene_sammeln()
        gruppen, geschlossen, liste = {}, set(), []
        for nr, state, z in sammlung:
            key = (z["art"], z.get("schluessel", ""), z.get("stellung", ""))
            gruppe = gruppen.setdefault(key, {"OPEN": 0, "CLOSED": 0})
            gruppe[state] += 1
            if state != "CLOSED":
                continue
            geschlossen.add(nr)
            daten = _handgriff_daten(z)
            liste.append("# %s %s %s Frage: %s" % (*key, daten["felder"].get("Frage", "")))
            wert = "?"
            if z["art"] == "protokoll":
                if z["stellung"] == "semi":
                    wert = "weiter:?"
                elif z["schluessel"] in ("abschluss", "beispiele", "h7", "start"):
                    wert = 'mit ' + json.dumps("Altbestand #4763: Stellung aus, Entscheid steht im Protokoll, Ticket geschlossen",
                                               ensure_ascii=False)
            liste.append("%s %s %s" % (nr, daten["id"], wert))
        for (art, schluessel, stellung), summen in sorted(gruppen.items()):
            print("%s %s %s: offene Tickets %s; geschlossene Tickets %s" %
                  ("Handgriff" if art == "handgriff" else art, schluessel, stellung, summen["OPEN"], summen["CLOSED"]))
        print("Gesamt: %s" % len(sammlung))
        print("Geschlossene Tickets mit offenen Zeilen: %s" % len(geschlossen))
        for text in fehler:
            print("FEHLER: " + text, file=sys.stderr)
        if fehler:
            return 1
        if args.liste:
            Path(args.liste).write_text("\n".join(liste) + "\n", encoding="utf-8")
        return 0
    except (RuntimeError, OSError) as exc:
        print("FEHLER: " + str(exc), file=sys.stderr)
        return 1


def cmd_offen(args):
    try:
        sammlung, nicht_lesbar = _offene_sammeln()
    except RuntimeError as exc:
        print("FEHLER: " + str(exc), file=sys.stderr)
        return 1
    eintraege = [_eintrag(nr, z) for nr, state, z in sammlung]
    print("Offen in der Abhak-Ansicht: %d" % len(eintraege))
    for e in eintraege:
        print(e)
    for m in nicht_lesbar:
        print(m)
        print("FEHLER: " + m, file=sys.stderr)
    return 1 if nicht_lesbar else 0


def _juengster_stand(kommentare, zeit):
    """{schluessel: ("ok", stellung) | ("schlecht", wort)}: juengster Eintrag je Schluessel, nicht juenger als `zeit`.
    Ein ungueltiger Eintrag ohne lesbaren Schluessel gilt als juengster Eintrag aller Schluessel; ein spaeterer gueltiger gewinnt."""
    stand = {}
    for k in sorted(kommentare, key=lambda c: str(c.get("createdAt") or "")):
        if k["createdAt"] > zeit:
            continue
        treffer = _ZEILE.match(_erste_zeile(k["body"]))
        if not treffer:
            continue
        for wort in re.split(r"[\s,]+", treffer.group(1).strip()):
            if not wort:
                continue
            paar = _PAAR.match(wort)
            schl, stl = (paar.group(1).lower(), paar.group(2).lower()) if paar else (None, None)
            if schl in ("vertretung", "familien"):
                continue  # S1/#6085: Anzeige und `familien` sind kein Halt und treffen keinen anderen Schluessel.
            if schl in HALTE_SCHLUESSEL and stl in STELLUNGEN:
                stand[schl] = ("ok", stl)
            elif schl in FESTE_SCHLUESSEL:
                continue  # K1: fest an, kein Schalter - ein alter Journal-Eintrag schaltet nichts und stoert keinen Schalter
            else:
                ziele = [schl] if schl in HALTE_SCHLUESSEL else HALTE_SCHLUESSEL
                for z in ziele:
                    stand[z] = ("schlecht", wort)
    return stand


def _stellung_zum_zeitpunkt(schluessel, zeit, ticket_kommentare, tafel_kommentare, planer=None):
    """(stellung|None, quelle, meldungen): Ticket-Abweichung vor Tafel-Journal vor `an`, jeweils nicht juenger als der Halt.
    `planer` (nur `abschluss`, sonst unbeachtet): (nr, kommentare, grund) aus `_planer_fuer_messen`; seine Zeile steht
    zwischen Ticket und Tafel, ist er nicht lesbar (grund), heisst es ohne Ticket-Zeile "unbekannt".
    None = Stellung unbekannt: Tafel-Journal nicht lesbar (auch bei Ticket-Abweichung, Plan: eines der beiden Journale) oder
    der juengste Eintrag dieses Schluessels (nicht juenger als der Halt) in einem der Journale ist ungueltig - eine spaetere
    gueltige Umschaltung gewinnt. Ungueltige Eintraege werden immer gemeldet (auch zu Fest-Schluesseln, ueber `journal_lesen`; dort schalten sie nichts).
    Nie aus dem heutigen Stand."""
    if schluessel == "vertretung":
        raise ValueError("vertretung ist kein Halt-Schalter")
    _, m_ticket = journal_lesen([k for k in ticket_kommentare if k["createdAt"] <= zeit])
    meldungen = ["Ticket: " + x for x in m_ticket]
    if tafel_kommentare is None:
        return None, "Tafel nicht lesbar", meldungen
    _, m_tafel = journal_lesen([k for k in tafel_kommentare if k["createdAt"] <= zeit])
    meldungen += ["Tafel: " + x for x in m_tafel]
    st_ticket = _juengster_stand(ticket_kommentare, zeit).get(schluessel)
    st_tafel = _juengster_stand(tafel_kommentare, zeit).get(schluessel)
    st_planer, quelle_planer = None, ""
    if schluessel == "abschluss" and planer is not None and not st_ticket:
        planer_nr, planer_kommentare, planer_grund = planer
        if planer_grund is not None:
            return None, "Planer nicht lesbar", meldungen
        quelle_planer = "Planer #%d" % planer_nr
        _, m_planer = journal_lesen([k for k in planer_kommentare if k["createdAt"] <= zeit])
        meldungen += [quelle_planer + ": " + x for x in m_planer]
        st_planer = _juengster_stand(planer_kommentare, zeit).get(schluessel)
    for st in (st_ticket, st_planer, st_tafel):
        if st and st[0] == "schlecht":
            return None, "ungültiger Journal-Eintrag '%s'" % st[1], meldungen
    if st_ticket:
        return st_ticket[1], "Ticket", meldungen
    if st_planer:
        return st_planer[1], quelle_planer, meldungen
    if st_tafel:
        return st_tafel[1], "Tafel", meldungen
    return GRUND_STELLUNG, "Grundstellung", meldungen


def _nummern(klammern):
    """Nummern aus `(4)+(5)`: nur reine Ziffern, ohne Doppelte, in Reihenfolge. Leer = kein nummerierter Halt."""
    erg = []
    for n in _KLAMMER.findall(klammern):
        if n.strip().isdigit() and n.strip() not in erg:
            erg.append(n.strip())
    return erg


def _wartet_nummern(body):
    """(gefunden, nummern): `Wartet auf Hans:` an JEDEM Zeilenanfang des Kommentars (nicht nur Zeile 1; Stand- und
    Entscheid-Kommentare tragen die Zeile mitten im Text, session_workflow.md:82/:90). Die erste Wartet-Zeile mit Nummer
    gilt, sonst nur gefunden. Nummern aus `Stopp (N)` in der Zeile oder direkt nach `Wartet auf Hans:` (`(N)`, `Halt (N)`).
    Die Pflicht-Form `Wartet auf Hans: Nichts` bezeichnet keinen offenen Inhalt und zaehlt nie als gefunden."""
    gefunden = False
    for zeile in (body or "").replace("\r\n", "\n").split("\n"):
        if not _WARTET.match(zeile) or _WARTET_NICHTS.match(zeile):
            continue
        gefunden = True
        t = _WARTET_NUMMERN.search(zeile)
        nummern = _nummern(t.group(1) or t.group(2)) if t else []
        if nummern:
            return True, nummern
    return gefunden, []


def _halte_in(kommentare, seit):
    """[(kommentar, anzeige, schluessel|None, fest)] fuer Halte an Hans ab `seit`. schluessel None = Schalter nicht bestimmbar.
    Nummeriert: `Stopp (N)` am Zeilenanfang, `Wartet auf Hans:` mit `(N)` / `Stopp (N)`; ein kombinierter Stopp
    `Stopp (4)+(5)` zaehlt als ein Halt je Nummer, jede mit ihrem eigenen Schalter. Unnummeriert: `Stopp (<Anlass>)`
    mit nicht-numerischem Inhalt und `Wartet auf Hans:` ohne Nummer - beide per Stichwort-Naeherung zugeordnet. Der
    Schalter einer unnummerierten Stopp-Zeile kommt aus dieser Zeile (Anlass in der Klammer plus Rest der Zeile), nie aus
    dem ganzen Kommentar; ein Kommentar ohne Stopp, der ueber `Wartet auf Hans:` zaehlt, wird nach seinem ganzen Text zugeordnet.
    ALLE `Stopp (...)`-Zeilen eines Kommentars zaehlen: Nummern werden kommentarweit zusammengefasst (gleiche Nummer
    zweimal = ein Halt), jede unnummerierte Stopp-Zeile zaehlt einzeln.
    Keine Doppelzaehlung: ein Kommentar mit `Stopp (...)` am Zeilenanfang zaehlt allein ueber seine Stopp-Zeilen; seine
    `Wartet auf Hans:`-Zeile (Erinnerung an denselben Halt) wird dann nicht noch einmal gezaehlt. Ohne Stopp zaehlt der
    Kommentar einmal ueber seine Wartet-Zeile (egal in welcher Zeile); `Wartet auf Hans: Nichts` ist nie ein Halt."""
    import wartet_marke

    halte = []
    for k in kommentare:
        if k["createdAt"][:10] < seit:
            continue
        # AB-1 (#6418): die zitierte Bilanz im Auto-Stand ist Erzaehltes und zaehlt nicht als Halt.
        body = wartet_marke.bilanz_abtrennen(k["body"])[0]
        stopps = list(_STOPP.finditer(body))
        if stopps:
            nummern, schluessel_je_zeile = [], []
            for t in stopps:
                zeile_nr = _nummern(t.group(1))
                if not zeile_nr:
                    # Schalter dieser Stopp-Zeile: Anlass in der Klammer plus Rest genau dieser Zeile, nie der ganze Kommentar.
                    ende = body.find("\n", t.end())
                    zeile = body[t.start():(len(body) if ende < 0 else ende)].lower()
                    schluessel_je_zeile.append(next((x for w, x in STICHWORTE if w in zeile), SONSTIG))
                nummern += [n for n in zeile_nr if n not in nummern]
            art = "Stopp (unnummeriert)"
        else:
            gefunden, nummern = _wartet_nummern(body)
            klein = body.lower()
            schluessel_je_zeile = [next((x for w, x in STICHWORTE if w in klein), SONSTIG)] if gefunden and not nummern else []
            art = "Wartet auf Hans"
        for n in nummern:
            halte.append((k, "Stopp (%s)" % n, HALT_SCHALTER.get(n), n in HALT_FEST))
        for schl in schluessel_je_zeile:
            halte.append((k, "%s (Näherung: %s)" % (art, schl), None if schl == FEST else schl, schl == FEST))
    return halte


def _planer_fuer_messen(nr, gelesen):
    """(planer_nr, kommentare, grund) zum heutigen Stand der Eltern-Kette; None = kein Planer."""
    daten = gelesen.get(int(nr))
    if daten is None:
        daten, grund = ticket_lesen(nr)
        if daten is None:
            return None, None, grund
        gelesen[int(nr)] = daten
    planer, planer_daten, grund = planer_suchen(nr, daten, gelesen=gelesen)
    if grund is not None:
        return None, None, grund
    return None if planer is None else (planer, planer_daten["comments"], None)


def cmd_messen(args):
    seit = (args.seit or "").strip()
    if not _DATUM.match(seit):
        return _formfehler(["--seit fehlt oder ist kein Datum JJJJ-MM-TT"])
    tickets, grund = _ticket_liste()
    if tickets is None:
        print("FEHLER: Ticket-Liste nicht lesbar: %s. Nichts gemessen." % grund, file=sys.stderr)
        return 1
    nummern = [str(t["number"]) for t in tickets]
    gelesen = _parallel_lesen(nummern)
    tafel = gelesen.get(tafel_nr()) or _kommentare_lesen(tafel_nr())
    tafel_komm = tafel[0]
    zaehler = {"zulässig": 0, "nicht erfüllt": 0, "Stellung unbekannt": 0}
    zeilen_gesamt = zeilen_voll = 0
    nicht_lesbar = []
    journal_meldungen = set()
    ketten, planer_je_ticket = {}, {}
    for nr in nummern:
        kommentare, grund = gelesen[nr]
        if kommentare is None:
            nicht_lesbar.append("Ticket #%s nicht lesbar (Halte und Zeilen dieses Tickets nicht gezählt): %s" % (nr, grund))
            continue
        for z in _zeilen_aus(kommentare)[0]:
            if z["art"] == "protokoll" and z["k"]["createdAt"][:10] >= seit:
                zeilen_gesamt += 1
                zeilen_voll += 1 if _voll(z) else 0
        for k, anzeige, schluessel, fest in _halte_in(kommentare, seit):
            if fest:
                urteil, grundtext = "zulässig", "fest an, kein Schalter"
            elif schluessel is None:
                urteil, grundtext = "Stellung unbekannt", "kein Schalter zugeordnet"
            else:
                planer = None
                if schluessel == "abschluss":
                    if nr not in planer_je_ticket:
                        planer_je_ticket[nr] = _planer_fuer_messen(nr, ketten)
                    planer = planer_je_ticket[nr]
                stellung, quelle, m = _stellung_zum_zeitpunkt(schluessel, k["createdAt"], kommentare, tafel_komm, planer)
                journal_meldungen.update("#%s %s" % (nr, x) if x.startswith("Ticket") else x for x in m)
                if stellung is None:
                    urteil, grundtext = "Stellung unbekannt", "%s, %s" % (schluessel, quelle)
                else:
                    urteil = "zulässig" if stellung == "an" else "nicht erfüllt"
                    grundtext = "%s=%s (%s)" % (schluessel, stellung, quelle)
            zaehler[urteil] += 1
            print("Halt #%s %s %s · %s · %s" % (nr, k["createdAt"][:10], anzeige, grundtext, urteil))
    print("Seit %s: Halte an Hans %d · zulässig %d · nicht erfüllt %d · Stellung unbekannt %d (nicht als erfüllt oder nicht erfüllt gerechnet)"
          % (seit, sum(zaehler.values()), zaehler["zulässig"], zaehler["nicht erfüllt"], zaehler["Stellung unbekannt"]))
    print("Seit %s: Entscheidungen mit Protokoll-Zeile %d · davon vollständig %d" % (seit, zeilen_gesamt, zeilen_voll))
    # Messgroesse der Ziel-Karte: vollstaendige Zeilen / (alle Protokoll-Zeilen + Halte bei Stellung nicht `an`).
    # "Stellung unbekannt" und zulaessige Halte stehen weder im Zaehler noch im Nenner.
    nenner = zeilen_gesamt + zaehler["nicht erfüllt"]
    prozent = ("%.0f %%" % (100.0 * zeilen_voll / nenner)) if nenner else "kein Nenner"
    print("Messgröße: %d von %d (%s) — Obergrenze der Sitzungs-Disziplin, Entscheidungen ohne Zeile fehlen im Nenner" % (zeilen_voll, nenner, prozent))
    print("Hinweis: Eine Entscheidung ganz ohne Zeile sieht kein Werkzeug (Messweg fehlt; geparkt als W-HT-9). Der Anteil ist "
          "eine Obergrenze der Sitzungs-Disziplin und kann den Erfolg überzeichnen. Halte ohne Nummer sind per Stichwort "
          "zugeordnet (Näherung, Zuordnung ungemessen).")
    if tafel_komm is None:
        print("Hinweis: Journal am Tafel-Ticket #%s nicht lesbar: %s" % (tafel_nr(), tafel[1]))
    for m in sorted(journal_meldungen):
        print("Hinweis Journal: " + m)
        print("WARNUNG: " + m, file=sys.stderr)
    for m in nicht_lesbar:
        print(m)
        print("FEHLER: " + m, file=sys.stderr)
    return 1 if nicht_lesbar else 0


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    p = argparse.ArgumentParser(prog="halte_tafel.py", description="Halte-Tafel lesen und umstellen")
    sub = p.add_subparsers(dest="befehl", required=True)
    z = sub.add_parser("zeigen", help="wirksame Stellung nennen")
    z.add_argument("nr")
    z.add_argument("schluessel", nargs="?")
    z.set_defaults(fn=cmd_zeigen)
    s = sub.add_parser("setzen", help="Stellung umstellen (Kommentar im Journal)")
    s.add_argument("paar", metavar="schluessel=stellung")
    s.add_argument("--ticket")
    s.add_argument("--wortlaut")
    s.add_argument("--fundort")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_setzen)
    pr = sub.add_parser("protokoll", help="Halt-Protokoll-Zeile schreiben (Marke halte-offen setzen)")
    for n in ("ticket", "schluessel", "stellung", "frage", "wahl", "grund", "rueckholweg", "gegencheck", "verworfen"):
        pr.add_argument("--" + n)
    pr.set_defaults(fn=cmd_protokoll)
    hg = sub.add_parser("handgriff", help="vorbereiteten Handgriff ablegen (Marke halte-offen setzen)")
    for n in ("ticket", "handgriff", "vorbereitet", "warum"):
        hg.add_argument("--" + n)
    hg.add_argument("--versuch", help="selbst versuchter Befehl ohne Zugangsschlüssel (mit --fehler)")
    hg.add_argument("--fehler", help="Fehlermeldung woertlich und ungekuerzt ohne Zugangsschlüssel (mit --versuch)")
    hg.add_argument("--fester-halt", help=(
        "loeschung, nachricht, zugang, geld, geraet, urteil; geraet gilt fuer eine Bestaetigung "
        "am Bildschirm nur, wenn der Befehl schon laeuft und auf den Klick wartet"))
    hg.add_argument("--nach-ja", help="Hans' Wortlaut, wenn die Rechtepruefung auch nach seinem Ja sperrt")
    hg.set_defaults(fn=cmd_handgriff)
    ab = sub.add_parser("abhaken", help="Zeile abhaken oder zurueckholen (Hans' Wort)")
    for n in ("ticket", "zeile", "wortlaut"):
        ab.add_argument("--" + n)
    ab.add_argument("--zurueckgeholt", action="store_true")
    ab.set_defaults(fn=cmd_abhaken)
    er = sub.add_parser("handgriffe-erledigen", help="Handgriffe mitschliessen oder weiterreichen")
    er.add_argument("--ticket", required=True)
    er.add_argument("--alle")
    er.add_argument("--zeile", action="append", default=[])
    er.add_argument("--grund", default="")
    er.add_argument("--trockenlauf", action="store_true")
    er.set_defaults(fn=cmd_handgriffe_erledigen)
    wh = sub.add_parser("handgriff-wiederherstellen", help="Handgriff am offenen Ziel wiederherstellen")
    for n in ("ticket", "zeile", "ziel"):
        wh.add_argument("--" + n, required=True)
    wh.set_defaults(fn=cmd_handgriff_wiederherstellen)
    wh.add_argument("--arten", choices=("handgriff", "protokoll", "alle"), default="alle")
    er.add_argument("--arten", choices=("handgriff", "protokoll", "alle"), default="handgriff")
    alt = sub.add_parser("handgriffe-altbestand", help="Entscheidungsliste fuer geschlossene Tickets")
    alt.add_argument("--liste", required=True)
    alt.add_argument("--ausfuehren", action="store_true")
    alt.add_argument("--pause", type=float, default=1.0, help="Sekunden zwischen Schreibaufrufen (GitHub: 1 s)")
    alt.set_defaults(fn=cmd_handgriffe_altbestand)
    alt.add_argument("--arten", choices=("handgriff", "protokoll", "alle"), default="handgriff")
    alt.add_argument("--schreib-limit", type=int, default=400, help="Schreibaufrufe je 60 Minuten; 0 nur fuer Attrappen")
    za = sub.add_parser("zaehlen", help="Offene Zeilen nach Art und Ticket-Zustand zaehlen")
    za.add_argument("--liste")
    za.set_defaults(fn=cmd_zaehlen)
    of = sub.add_parser("offen", help="alle offenen Zeilen ueber alle Tickets (Abhak-Ansicht)")
    of.set_defaults(fn=cmd_offen)
    me = sub.add_parser("messen", help="Messgroesse der Ziel-Karte seit einem Datum")
    me.add_argument("--seit")
    me.set_defaults(fn=cmd_messen)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
