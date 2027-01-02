#!/usr/bin/env python3
"""Abnahme-Seiten auf dem Zweig `abnahme` (SYS-KOMMUNIKATION-01 AB-2, #6418).

  python scripts/abnahme_seite.py text <seite> [--bereich "<Name>"] --text "<Saetze>"
  python scripts/abnahme_seite.py eintragen <nr> --seite <seite> --bereich "<Name>" --satz "<Satz>" --ziel "ja|teils · <Grund>|nicht geprüft"
  python scripts/abnahme_seite.py eintragen <nr> --seite <seite> --zustand offen|geparkt [--bereich ...] [--satz ...]
  (steht <nr> schon auf einer anderen Seite: nur mit --umziehen)
  python scripts/abnahme_seite.py entfernen <nr> --seite <seite> --grund "<Satz>"
  python scripts/abnahme_seite.py abnehmen <nr> [<nr> ...] --hans-wort "<Zitat>"
  python scripts/abnahme_seite.py pruefen <seite>

Exit 0 ok; 1 Fehler oder (bei `pruefen`) Luecke; 2 falscher Aufruf oder (bei `pruefen`) Lesefehler.
Form der Seite ist ein Vertrag mit #6288; Text und Grenzen: docs/tech/scripts/11zg_abnahme_seite.md.
"""
import argparse
import base64
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field, replace
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import welle_merge
from start_hilfe import verborgen_kwargs
from wartet_marke import als_zitat, aus_zitat, bilanz_abtrennen, ist_auto_stand

REPO = welle_merge.TICKET_REPO
ZWEIG = "abnahme"
UEBERSICHT = "README.md"
# 60 s je gh-Aufruf | Quelle: gleicher Wert wie `wartet_marke.GH_ZEITLIMIT` | Folge: laute Meldung, kein Wiederholen.
GH_SEKUNDEN = 60
# 3 Schreibversuche | Quelle: Bauplan AB-2 (BAUCH) | Folge: danach Exit 1, nichts ueberschrieben.
VERSUCHE = 3
# 1 000 000 Byte | Quelle: Inhalts-Schnittstelle von GitHub liefert nur bis 1 MB Inhalt (vorsichtig dezimal gelesen)
# | Folge: groesser wird nicht geschrieben (Auslagerung AB-P1 ist geparkt).
LESE_GRENZE = 1_000_000
# 900 KiB | Quelle: Bauplan AB-2, Vorwarnung vor `LESE_GRENZE` | Folge: `pruefen` meldet eine Luecke.
GROESSE_LUECKE = 900 * 1024
# Anfang des Schliess-Kommentars ohne Hans' Einzelwort (orca_ticket `ende`).
TAFEL_BELEG = "Halte-Tafel abschluss="

NEU, OFFEN, ABGENOMMEN, GEPARKT = "neu", "offen", "abgenommen", "geparkt"
ZUSTAENDE = (NEU, OFFEN, ABGENOMMEN, GEPARKT)   # zugleich die Ordnung je Bereich
MIT_BILANZ = (NEU, ABGENOMMEN)
OHNE_ZIEL = "–"
# Eigener Absatz zwischen den Bereichen und vor den Bilanzen (freigegebenes Muster).
ABSTAND = "&nbsp;"
LEGENDE = ("Zustand: `neu` = fertig, wartet auf Abnahme · `offen` = in Arbeit · `abgenommen` · `geparkt`. "
           "Bei `offen` und `geparkt` sagt die Zeit, wann die Zeile zuletzt eingetragen wurde, nicht, wann sich "
           "das Ticket zuletzt bewegt hat.")
KOPFZEILE = "| Zustand | Ticket | Was jetzt anders ist / woran es hängt | Ziel getroffen | Datum, Uhrzeit |"
TRENNZEILE = "|---|---|---|---|---|"
UEBERSICHT_MARKE = "<!-- ks-uebersicht -->"


class Fehler(Exception):
    """Meldung mit naechstem Schritt; Exit 1."""


class Aufruffehler(Fehler):
    """Falscher Aufruf; Exit 2."""


class Konflikt(Fehler):
    """Jemand anders hat inzwischen geschrieben."""


# --------------------------------------------------------------------------- #
# Datenmodell, Einlesen, Ausgeben (rein, ohne GitHub)
# --------------------------------------------------------------------------- #
@dataclass
class Zeile:
    nr: int
    zustand: str
    satz: str          # schon fuer die Tabellen-Zelle maskiert
    ziel: str          # dito
    zeit: datetime
    titel: str = ""    # Ticket-Titel, mit `name_bereinigen` fuer die Zelle tauglich


@dataclass
class Bereich:
    name: str
    text: str = ""
    zeilen: list = field(default_factory=list)


@dataclass
class Bilanz:
    titel: str
    url: str           # Kommentar am Ticket, aus dem der Text stammt
    text: str          # Wortlaut, zeichengleich
    wort: str = ""     # ganze Zeile mit Hans' Wort, leer bis zur Abnahme
    zeit: str = ""     # Zeit des Kommentars, "TT.MM.JJJJ, HH:MM Uhr" (Europe/Berlin)


@dataclass
class Seite:
    nr: int
    name: str
    kopf: str = ""
    bereiche: list = field(default_factory=list)
    bilanzen: dict = field(default_factory=dict)   # nr -> Bilanz

    def zeile(self, nr):
        return next((z for b in self.bereiche for z in b.zeilen if z.nr == nr), None)

    def bereich(self, name):
        """Vorhandener oder neu angelegter Bereich."""
        treffer = next((b for b in self.bereiche if b.name == name), None)
        if treffer is None:
            treffer = Bereich(name)
            self.bereiche.append(treffer)
        return treffer

    def entfernen(self, nr):
        for b in self.bereiche:
            b.zeilen = [z for z in b.zeilen if z.nr != nr]
        self.bilanzen.pop(nr, None)


def einzeilig(text):
    return " ".join(str(text).split())


def zelle(text):
    """Text fuer eine Tabellen-Zelle: eine Zeile, Strich und Marken-Anfang maskiert."""
    return einzeilig(text).replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;")


def absatz(text):
    """Ein Absatz, der nicht als Ueberschrift, Tabelle oder Zitat gelesen wird."""
    t = einzeilig(text).replace("<", "&lt;")
    return "\\" + t if t.startswith(("#", "|", ">")) or t == ABSTAND else t


def name_bereinigen(text):
    """Name/Titel fuer Ueberschrift und Link-Text."""
    return einzeilig(text).replace("\\", "/").replace("[", "(").replace("]", ")").replace("|", "/").replace("<", "&lt;")


def ticket_url(nr):
    return "https://github.com/%s/issues/%d" % (REPO, nr)


def anker(ueberschrift):
    """Sprungmarke, wie GitHub sie aus einer Ueberschrift bildet."""
    return re.sub(r"[^\w\- ]", "", ueberschrift.lower()).replace(" ", "-")


def _anker_je_bereich(seite):
    gesehen = {anker("%s (#%d)" % (seite.name, seite.nr)): 0}
    ergebnis = {}
    for b in seite.bereiche:
        basis = anker(b.name)
        n = gesehen.get(basis)
        gesehen[basis] = 0 if n is None else n + 1
        ergebnis[b.name] = basis if n is None else "%s-%d" % (basis, n + 1)
    return ergebnis


def _ordnen(zeilen):
    juengste_zuerst = sorted(zeilen, key=lambda z: (z.zeit.timestamp(), z.nr), reverse=True)
    return sorted(juengste_zuerst, key=lambda z: ZUSTAENDE.index(z.zustand))


def zeit_kurz(zeit):
    return zeit.strftime("%d.%m. %H:%M")


def _tabellen_zeile(z):
    ticket = "[#%d](%s)" % (z.nr, ticket_url(z.nr))
    if z.titel:
        ticket += " " + z.titel
    if z.zustand in MIT_BILANZ:
        ticket += " **[Bilanz ↓](#bilanz-%d)**" % z.nr
    return "| %s | %s | %s | %s | %s <!-- ks-zeile %d %s %s --> |" % (
        z.zustand, ticket, z.satz, z.ziel, zeit_kurz(z.zeit), z.nr, z.zustand, z.zeit.isoformat())


def ausgeben(seite):
    bloecke = ["# %s ([#%d](%s))" % (seite.name, seite.nr, ticket_url(seite.nr))]
    if seite.kopf:
        bloecke.append(seite.kopf)
    bloecke.append(LEGENDE)
    marken = _anker_je_bereich(seite)
    folge = []
    for i, b in enumerate(seite.bereiche):
        if i:
            bloecke.append(ABSTAND)
        bloecke.append("## " + b.name)
        if b.text:
            bloecke.append(b.text)
        zeilen = _ordnen(b.zeilen)
        bloecke.append("\n".join([KOPFZEILE, TRENNZEILE] + [_tabellen_zeile(z) for z in zeilen]))
        folge += [(z, b) for z in zeilen if z.zustand in MIT_BILANZ]
    if seite.bereiche:
        bloecke.append(ABSTAND)
    bloecke.append("## Bilanzen")
    for z, b in folge:
        bilanz = seite.bilanzen[z.nr]
        zurueck = "[↑ zurück zur Tabelle](#%s)" % marken[b.name]
        # Die Ueberschrift traegt die Sprungmarke `#bilanz-<nr>` der Tabellen-Zeile.
        bloecke.append("### Bilanz #%d" % z.nr)
        bloecke.append("**[#%d](%s) %s**" % (z.nr, ticket_url(z.nr), bilanz.titel))
        bloecke.append("Bilanz aus dem Ticket, %s · %s · Herkunft: [Abschluss-Stand am Ticket #%d](%s)"
                       % (bilanz.zeit, zurueck, z.nr, bilanz.url))
        if bilanz.wort:
            bloecke.append(bilanz.wort)
        bloecke.append("\n".join(als_zitat(bilanz.text)))
        bloecke.append(zurueck)
    return "\n\n".join(bloecke) + "\n"


_KOPF = re.compile(r"^# (.*) \(\[#(\d+)\]\(\S+\)\)$")
_ZEILE = re.compile(r"^\| (%s) \| \[#(\d+)\]\([^)]*\)([^|]*?)(?: \*\*\[Bilanz ↓\]\(#bilanz-\d+\)\*\*)? "
                    r"\| (.*?) \| (.*?) \| \d\d\.\d\d\. \d\d:\d\d <!-- ks-zeile (\d+) \1 (\S+) --> \|$"
                    % "|".join(ZUSTAENDE))
_BILANZ_TITEL = re.compile(r"^\*\*\[#\d+\]\([^)]*\) (.*)\*\*$")
_HERKUNFT = re.compile(r"^Bilanz aus dem Ticket, (.*?) · \[↑ zurück zur Tabelle\]\(#[^)]*\) · "
                       r"Herkunft: \[Abschluss-Stand am Ticket #\d+\]\((\S*)\)$")


def _treffer(muster, zeile, was):
    m = muster.match(zeile)
    if m is None:
        raise ValueError("%s unlesbar: %s" % (was, zeile[:80] or "(leer)"))
    return m


def einlesen(text):
    """Seite aus ihrem Markdown. Nur die eigene Form: was das Ausgeben nicht zeichengleich wiedergibt,
    ist ein Fehler, damit beim Schreiben nie etwas still verschwindet."""
    try:
        seite = _zerlegen(text)
        gleich = ausgeben(seite) == text
    except (ValueError, KeyError, IndexError, AttributeError) as exc:
        raise Fehler("Seite nicht lesbar (%s: %s). Nächster Schritt: Datei auf dem Zweig `%s` ansehen und die "
                     "Änderung von Hand zurücknehmen." % (type(exc).__name__, exc, ZWEIG)) from exc
    if not gleich:
        raise Fehler("Seite wurde von Hand geändert oder hat eine fremde Form. Nächster Schritt: Datei auf dem "
                     "Zweig `%s` ansehen und die Änderung zurücknehmen." % ZWEIG)
    return seite


def _zerlegen(text):
    zeilen = text.split("\n")
    kopf = _treffer(_KOPF, zeilen[0], "Kopfzeile")
    seite = Seite(int(kopf[2]), kopf[1])
    bereich, nr, zitat, in_bilanzen, vor_legende = None, None, [], False, True

    def zitat_sichern():
        if zitat:
            seite.bilanzen[nr].text = "\n".join(zitat)
            zitat.clear()

    for z in zeilen[1:]:
        if in_bilanzen and z.startswith(">"):
            zitat.append(aus_zitat(z))
            continue
        zitat_sichern()
        if not z:
            continue
        if not in_bilanzen:
            if z == LEGENDE:
                vor_legende = False
            elif vor_legende:
                seite.kopf = z
            elif z == ABSTAND:
                continue
            elif z == "## Bilanzen":
                in_bilanzen = True
            elif z.startswith("## "):
                bereich = Bereich(z[3:])
                seite.bereiche.append(bereich)
            elif z in (KOPFZEILE, TRENNZEILE):
                continue
            elif z.startswith("|"):
                m = _ZEILE.match(z)
                if m is None or m[2] != m[6]:
                    raise ValueError("Tabellen-Zeile unlesbar: " + z[:80])
                bereich.zeilen.append(Zeile(int(m[2]), m[1], m[4], m[5], datetime.fromisoformat(m[7]),
                                            m[3].removeprefix(" ")))
            else:
                bereich.text = z
        elif z.startswith("### Bilanz #"):
            nr = int(z[len("### Bilanz #"):])
            seite.bilanzen[nr] = Bilanz(None, "", "")
        elif seite.bilanzen[nr].titel is None:
            seite.bilanzen[nr].titel = _treffer(_BILANZ_TITEL, z, "Bilanz-Kopf")[1]
        elif z.startswith("Bilanz aus dem Ticket, "):
            m = _treffer(_HERKUNFT, z, "Herkunft-Zeile")
            seite.bilanzen[nr].zeit, seite.bilanzen[nr].url = m[1], m[2]
        elif z.startswith("**Abgenommen am "):
            seite.bilanzen[nr].wort = z
    zitat_sichern()
    return seite


_UEBERSICHT_ZEILE = re.compile(r"^\| \[.*\]\((\d+)\.md\) \| \d+ \| \d+ \| "
                               r"\d\d\.\d\d\. \d\d:\d\d <!-- ks-seite \1 \S+ --> \|$")
# Die eine Seite ohne Marke, die ersetzt werden darf (so wurde der Zweig angelegt).
PLATZHALTER = ["# Abnahme-Seiten", "Noch keine Seite angelegt (Ticket #6418)."]


def _uebersicht_text(zeilen):
    return "\n".join(["# Abnahme-Seiten", UEBERSICHT_MARKE, "", "| Seite | neu | offen | Letzte Änderung |",
                      "|---|---|---|---|"] + [zeilen[n] for n in sorted(zeilen)]) + "\n"


def uebersicht_setzen(alt, seite, jetzt):
    """Uebersicht mit frischer Zeile fuer `seite`. Ersetzt nur die eigene Form oder den Platzhalter des Zweigs;
    alles andere ist ein `Fehler`, damit keine Ergaenzung von Hand still verschwindet."""
    zeilen = {}
    if alt is not None and UEBERSICHT_MARKE in alt:
        for z in alt.split("\n"):
            if z.startswith("| ["):
                m = _UEBERSICHT_ZEILE.match(z)
                if m is None:
                    raise Fehler("Übersicht: Zeile unlesbar (%s). Nächster Schritt: README.md auf dem Zweig "
                                 "`%s` ansehen." % (z[:80], ZWEIG))
                zeilen[int(m[1])] = z
        fremd = _uebersicht_text(zeilen) != alt
    else:
        fremd = alt is not None and [z.rstrip() for z in alt.split("\n") if z.strip()] != PLATZHALTER
    if fremd:
        raise Fehler("Übersicht wurde von Hand geändert oder hat eine fremde Form; nicht überschrieben. Nächster "
                     "Schritt: README.md auf dem Zweig `%s` ansehen und die Änderung zurücknehmen." % ZWEIG)
    alle = [z for b in seite.bereiche for z in b.zeilen]
    zeilen[seite.nr] = "| [%s](%d.md) | %d | %d | %s <!-- ks-seite %d %s --> |" % (
        seite.name, seite.nr, sum(z.zustand == NEU for z in alle), sum(z.zustand == OFFEN for z in alle),
        zeit_kurz(jetzt), seite.nr, jetzt.isoformat())
    return _uebersicht_text(zeilen)


def juengster_stand(kommentare):
    """(url, Bilanz oder None, createdAt) des juengsten Abschluss-Stands; None ohne Abschluss-Stand.
    `kommentare` alt -> neu."""
    for k in reversed(kommentare):
        body = k.get("body") or ""
        if ist_auto_stand(body):
            return k.get("url") or "", bilanz_abtrennen(body)[1], k.get("createdAt") or ""
    return None


def kommentar_nr(url):
    """Nummer des Kommentars am Link-Ende (GitHub vergibt sie aufsteigend); 0 ohne Sprungmarke."""
    m = re.search(r"#issuecomment-(\d+)$", url)
    return int(m[1]) if m else 0


def kommentar_zeit(wann):
    """`createdAt` eines Kommentars als "TT.MM.JJJJ, HH:MM Uhr" in Europe/Berlin."""
    try:
        zeit = datetime.fromisoformat(wann.replace("Z", "+00:00"))
    except ValueError as exc:
        raise Fehler("Zeit des Kommentars unlesbar (%s). Nichts geschrieben. Nächster Schritt: Befehl "
                     "wiederholen." % (wann or "leer")) from exc
    return zeit.astimezone(berlin()).strftime("%d.%m.%Y, %H:%M Uhr")


def bilanz_lesen(nr, ticket):
    """Bilanz aus dem juengsten Abschluss-Stand in `ticket` (Daten von `ticket_lesen`); ohne sie `Fehler`."""
    stand = juengster_stand(ticket["comments"])
    if stand is None or stand[1] is None:
        raise Fehler("#%d: %s. Nichts geschrieben. Nächster Schritt: die Sitzung meldet FERTIG noch einmal."
                     % (nr, "kein Abschluss-Stand am Ticket" if stand is None
                        else "der jüngste Abschluss-Stand trägt keine Bilanz"))
    return Bilanz(name_bereinigen(ticket["title"]), stand[0], stand[1], zeit=kommentar_zeit(stand[2]))


def ohne_einzelwort(ticket):
    """True: geschlossen durch die Halte-Tafel. GitHub-Zeiten haben Sekunden-Aufloesung und nach dem Schliessen kann
    in derselben Sekunde noch ein Kommentar folgen: Geprueft werden alle Kommentare der Schliess-Sekunde und der
    letzte davor."""
    if ticket["state"] != "CLOSED":
        return False
    zu = ticket.get("closedAt") or ""
    zeilen = [(k.get("createdAt") or "", k.get("body") or "") for k in ticket["comments"]]
    gleich = [body for wann, body in zeilen if wann == zu]
    davor = [body for wann, body in zeilen if wann < zu]
    return any(body.startswith(TAFEL_BELEG) for body in gleich + davor[-1:])


# --------------------------------------------------------------------------- #
# GitHub
# --------------------------------------------------------------------------- #
def gh_prozess(args, eingabe=None):
    """(Exit, stdout, stderr). Einzige Prozess-Naht; lange Inhalte gehen ueber die Standard-Eingabe."""
    try:
        p = subprocess.run([*welle_merge._gh_befehl(), *args], input=eingabe, capture_output=True, text=True,
                           encoding="utf-8", timeout=GH_SEKUNDEN, env=welle_merge.gh_umgebung(args),
                           **verborgen_kwargs())
    except FileNotFoundError:
        return 127, "", "`gh` nicht gefunden"
    except subprocess.TimeoutExpired:
        return 124, "", "keine Antwort nach %d s" % GH_SEKUNDEN
    return p.returncode, p.stdout, p.stderr


def _gh_json(args, eingabe=None):
    rc, aus, err = gh_prozess(args, eingabe)
    if rc != 0:
        raise Fehler("GitHub-Aufruf gescheitert (%s): %s. Nächster Schritt: Netz und `gh auth status` prüfen, "
                     "dann denselben Befehl noch einmal." % (" ".join(args[:2]), (err or aus).strip()))
    try:
        return json.loads(aus)
    except ValueError as exc:
        raise Fehler("GitHub lieferte kein lesbares JSON (%s). Nächster Schritt: Befehl wiederholen." % exc) from exc


def _inhalt_pfad(datei):
    return "repos/%s/contents/%s" % (REPO, datei)


def datei_lesen(datei):
    """(Text, Kennung); (None, None), wenn die Datei fehlt. Ohne Inhalt (ueber 1 MB) Abbruch."""
    args = ["api", _inhalt_pfad(datei) + "?ref=" + ZWEIG]
    rc, aus, err = gh_prozess(args)
    if rc != 0 and "HTTP 404" in err:
        return None, None
    if rc != 0:
        raise Fehler("%s nicht lesbar: %s. Nächster Schritt: Befehl wiederholen." % (datei, (err or aus).strip()))
    try:
        d = json.loads(aus)
        if d["encoding"] != "base64" or (not d["content"] and d["size"]):
            raise Fehler("%s: GitHub liefert keinen Inhalt mit (über %d Byte). Nichts geschrieben. Nächster Schritt: "
                         "Router melden (Auslagerung AB-P1)." % (datei, LESE_GRENZE))
        return base64.b64decode(d["content"]).decode("utf-8"), d["sha"]
    except (ValueError, KeyError, TypeError) as exc:
        raise Fehler("%s: Antwort unlesbar (%s). Nächster Schritt: Befehl wiederholen." % (datei, exc)) from exc


def datei_schreiben(datei, text, kennung, nachricht):
    daten = {"message": nachricht, "branch": ZWEIG,
             "content": base64.b64encode(text.encode("utf-8")).decode("ascii")}
    if kennung:
        daten["sha"] = kennung
    rc, aus, err = gh_prozess(["api", "-X", "PUT", _inhalt_pfad(datei), "--input", "-"], json.dumps(daten))
    if rc == 0:
        return
    meldung = (err + "\n" + aus).strip()
    if "HTTP 409" in meldung or ("HTTP 422" in meldung and "sha" in meldung):
        raise Konflikt(datei)
    raise Fehler("%s nicht geschrieben: %s. Nächster Schritt: Befehl wiederholen." % (datei, meldung))


def aendern(datei, aenderung, nachricht):
    """Lesen, `aenderung(alter Text|None) -> neuer Text`, mit der gelesenen Kennung schreiben; bei Konflikt neu.
    `nachricht` darf eine Funktion sein: sie wird erst nach `aenderung` gerufen."""
    for _ in range(VERSUCHE):
        alt, kennung = datei_lesen(datei)
        neu = aenderung(alt)
        if neu == alt:
            return neu
        groesse = len(neu.encode("utf-8"))
        if groesse > LESE_GRENZE:
            raise Fehler("%s nicht geschrieben: die neue Fassung hätte %d Byte und wäre über der Lese-Grenze von %d "
                         "Byte nicht mehr lesbar. Nächster Schritt: Router melden (Auslagerung AB-P1, geparkt)."
                         % (datei, groesse, LESE_GRENZE))
        try:
            datei_schreiben(datei, neu, kennung, nachricht() if callable(nachricht) else nachricht)
            return neu
        except Konflikt:
            continue
    raise Fehler("%s nicht geschrieben: %d-mal hat gleichzeitig jemand anders geschrieben. Nächster Schritt: "
                 "denselben Befehl noch einmal." % (datei, VERSUCHE))


def seiten_nummern():
    eintraege = _gh_json(["api", "repos/%s/contents?ref=%s" % (REPO, ZWEIG)])
    return sorted(int(e["name"][:-3]) for e in eintraege if re.fullmatch(r"\d+\.md", e["name"]))


def seite_lesen(nr):
    text, _ = datei_lesen("%d.md" % nr)
    if text is None:
        raise Fehler("Seite %d.md fehlt. Nächster Schritt: `text %d --text \"…\"`." % (nr, nr))
    return einlesen_datei(nr, text)


def einlesen_datei(nr, text):
    """`einlesen` mit dem Datei-Namen in der Meldung."""
    try:
        return einlesen(text)
    except Fehler as exc:
        raise Fehler("%d.md: %s" % (nr, exc)) from exc


def seiten_lesen(ohne=None):
    """({nr: Seite}, [Meldung je unlesbarer Seite]) ueber alle Seiten des Zweigs ausser `ohne`: eine kaputte Seite
    sperrt nicht die Eintraege der anderen."""
    seiten, unlesbar = {}, []
    for n in seiten_nummern():
        if n == ohne:
            continue
        try:
            seiten[n] = seite_lesen(n)
        except Fehler as exc:
            unlesbar.append(str(exc))
    return seiten, unlesbar


def ticket_lesen(nr):
    d = _gh_json(["issue", "view", str(nr), "--repo", REPO, "--json", "number,title,state,comments,closedAt"])
    if not isinstance(d, dict) or not isinstance(d.get("comments"), list) or d.get("state") not in ("OPEN", "CLOSED"):
        raise Fehler("Ticket #%d unlesbar. Nächster Schritt: Befehl wiederholen." % nr)
    return d


def unterbaum(nr):
    """{nr: "OPEN"|"CLOSED"} aller Unter-Tickets im Ticket-Repo, beliebig tief."""
    ergebnis, offen, eigenes = {}, [nr], ("https://api.github.com/repos/" + REPO).casefold()
    while offen:
        eltern = offen.pop()
        seiten = _gh_json(["api", "repos/%s/issues/%d/sub_issues?per_page=100" % (REPO, eltern),
                           "--paginate", "--slurp"])
        try:
            for kind in (k for s in seiten for k in s):
                n = kind["number"]
                if kind["repository_url"].casefold() != eigenes or n == nr or n in ergebnis:
                    continue
                ergebnis[n] = kind["state"].upper()
                if (kind.get("sub_issues_summary") or {}).get("total", 1):
                    offen.append(n)
        except (KeyError, TypeError, AttributeError) as exc:
            raise Fehler("Unter-Tickets von #%d unlesbar (%s)." % (eltern, exc)) from exc
    return ergebnis


def fertig_eintrag(nr, *, seiten=None, ticket=None):
    """Lese-Funktion ohne Schreibzugriff (AB-3): steht Ticket `nr` als neu oder abgenommen auf einer Seite?

    `seiten`: {Seiten-Nummer: Seite}, sonst alle Seiten des Zweigs; `ticket`: Daten von `ticket_lesen`.
    None: steht nirgends so. Sonst {"seite", "zustand", "url", "herkunft_aktuell", "bilanz_gleich"}; ein Eintrag,
    der auf den juengsten Abschluss-Stand zeigt und ihm gleicht, geht vor. Lesefehler: `Fehler`; eine unlesbare Seite
    ist nur dann keiner, wenn eine lesbare genau so einen Eintrag traegt (Warnung auf stderr).
    """
    unlesbar = []
    if seiten is None:
        seiten, unlesbar = seiten_lesen()
    funde = [(n, s, s.zeile(nr)) for n, s in seiten.items()]
    funde = [(n, s, z) for n, s, z in funde if z is not None and z.zustand in MIT_BILANZ]
    stand = juengster_stand((ticket or ticket_lesen(nr))["comments"]) if funde else None
    ergebnisse = []
    for n, s, z in funde:
        bilanz = s.bilanzen[nr]
        ergebnisse.append({"seite": n, "zustand": z.zustand, "url": bilanz.url,
                           "herkunft_aktuell": stand is not None and bilanz.url == stand[0],
                           "bilanz_gleich": stand is not None and bilanz.text == stand[1]})
    gueltig = next((e for e in ergebnisse if e["herkunft_aktuell"] and e["bilanz_gleich"]), None)
    if gueltig is None and unlesbar:
        raise Fehler(" ".join(unlesbar))
    for meldung in unlesbar:
        print("WARNUNG Abnahme-Seite: %s" % meldung, file=sys.stderr)
    return gueltig or (ergebnisse[0] if ergebnisse else None)


# --------------------------------------------------------------------------- #
# Befehle
# --------------------------------------------------------------------------- #
def berlin():
    """Die Zone erst bei Bedarf: der Import (AB-3, beim Schliessen) gelingt auch ohne Zeitzonen-Datenbank."""
    try:
        return ZoneInfo("Europe/Berlin")
    except ZoneInfoNotFoundError as exc:
        raise Fehler("Zeitzonen-Datenbank fehlt, „Europe/Berlin“ ist unbekannt. Nichts geschrieben. Nächster Schritt: "
                     "`python -m pip install tzdata`, dann denselben Befehl noch einmal.") from exc


def jetzt():
    return datetime.now(berlin()).replace(microsecond=0)


def _seite_und_uebersicht(nr, aenderung, nachricht, nach_seite=None):
    """Erst die Seite, dann die Uebersicht. `aenderung(Seite|None) -> Seite`; `nach_seite()` laeuft, sobald die Seite
    geschrieben ist, auch wenn danach die Uebersicht scheitert."""
    def neuer_text(alt):
        seite = einlesen_datei(nr, alt) if alt is not None else None
        return ausgeben(aenderung(seite))

    zeit = jetzt()   # vor dem ersten Schreiben: fehlt die Zeitzone, bleibt nichts halb geschrieben
    aendern("%d.md" % nr, neuer_text, nachricht)
    if nach_seite:
        nach_seite()
    try:
        # Die Seite erst NACH der Uebersicht lesen: so ueberschreibt kein Schreiber neuere Zahlen.
        aendern(UEBERSICHT, lambda alt: uebersicht_setzen(alt, seite_lesen(nr), zeit),
                "Abnahme-Uebersicht: Seite %d" % nr)
    except Fehler as exc:
        raise Fehler("Seite %d.md ist geschrieben, die Übersicht nicht: %s Nächster Schritt: denselben Befehl "
                     "noch einmal." % (nr, exc)) from exc


def _bereich_name(name):
    n = einzeilig(name or "")
    if not n or n == "Bilanzen" or any(c in n for c in "<[]`\\"):
        raise Aufruffehler("Bereichs-Name ungültig: nicht leer, nicht „Bilanzen“, ohne < [ ] ` \\.")
    return n


def befehl_text(a):
    saetze = absatz(a.text)
    if not saetze:
        raise Aufruffehler("--text ist leer.")
    bereich = None if a.bereich is None else _bereich_name(a.bereich)
    titel = []

    def aenderung(seite):
        if seite is None:
            if not titel:
                titel.append(name_bereinigen(ticket_lesen(a.seite)["title"]))
            seite = Seite(a.seite, titel[0])
        if bereich is None:
            seite.kopf = saetze
        else:
            seite.bereich(bereich).text = saetze
        return seite

    _seite_und_uebersicht(a.seite, aenderung, "Abnahme-Seite %d: Text" % a.seite)
    print("Seite %d.md geschrieben: https://github.com/%s/blob/%s/%d.md" % (a.seite, REPO, ZWEIG, a.seite))
    return 0


def _ziel(wert):
    z = einzeilig(wert or "")
    if z in ("ja", "nicht geprüft") or (z.startswith("teils · ") and z[len("teils · "):]):
        return zelle(z)
    raise Aufruffehler("--ziel muss „ja“, „teils · <Grund>“ oder „nicht geprüft“ sein.")


def befehl_eintragen(a):
    zustand = a.zustand or NEU
    bereich = None if a.bereich is None else _bereich_name(a.bereich)
    satz = None if a.satz is None else zelle(a.satz)
    ziel = None if a.ziel is None else _ziel(a.ziel)
    if zustand == NEU and not (bereich and satz and ziel):
        raise Aufruffehler("Für „neu“ sind --bereich, --satz und --ziel Pflicht.")
    zeit = jetzt()
    abnahme = []   # "bleibt", "nachgezogen" oder "entfaellt", je Schreibversuch neu
    zurueck = {}   # Seiten-Nummer -> (Grund, Hans' Wort) je Abnahme, die dieser Lauf aufhebt
    # Die anderen Seiten einmal je Lauf; die Zielseite liest erst der Schreibversuch.
    seiten, unlesbar = seiten_lesen(ohne=a.seite)
    for meldung in unlesbar:
        print("WARNUNG Abnahme-Seite: %s" % meldung, file=sys.stderr)
    anderswo = {n: (s.zeile(a.nr), s.bilanzen.get(a.nr), next(b.name for b in s.bereiche if s.zeile(a.nr) in b.zeilen))
                for n, s in seiten.items() if s.zeile(a.nr)}

    if anderswo and not a.umziehen:
        raise Fehler("#%d steht schon auf %s. Nichts geschrieben. Nächster Schritt: dort eintragen oder mit "
                     "`--umziehen` nach %d.md holen." % (a.nr, ", ".join("%d.md" % n for n in anderswo), a.seite))

    def aenderung(seite):
        if seite is None:
            raise Fehler("Seite %d.md fehlt. Nächster Schritt: `text %d --text \"…\"`." % (a.seite, a.seite))
        alt = seite.zeile(a.nr)
        abnahme.clear()
        zurueck.clear()
        # Erst NACH der Seite und je Schreibversuch: ein Stand von vorher ersetzt sonst eine neuere Bilanz.
        ticket = ticket_lesen(a.nr)
        bilanz = bilanz_lesen(a.nr, ticket) if zustand == NEU else None
        bisher = seite.bilanzen.get(a.nr)
        vorhanden = [(a.seite, alt, bisher)] if alt else []
        vorhanden += [(n, z, b) for n, (z, b, _) in anderswo.items()]
        if bilanz is not None and any(b is not None and kommentar_nr(b.url) > kommentar_nr(bilanz.url)
                                      for _, _, b in vorhanden):
            raise Fehler("#%d: Eine Seite zeigt schon einen neueren Kommentar als der gelesene Abschluss-Stand. "
                         "Nichts geschrieben. Nächster Schritt: denselben Befehl noch einmal." % a.nr)
        if zustand != NEU:
            for n, z, b in vorhanden:
                if z.zustand != ABGENOMMEN:
                    continue
                if ticket["state"] != "OPEN":
                    raise Fehler("#%d ist auf Seite %d.md „abgenommen“: %s Nichts geschrieben. Nächster Schritt: die "
                                 "Abnahme bleibt stehen, solange das Ticket geschlossen ist; nach neuer Arbeit die neue "
                                 "FERTIG-Meldung mit `eintragen %d --seite %d --bereich … --satz … --ziel …` eintragen "
                                 "(geänderte Bilanz: wieder „neu“)." % (a.nr, n, b.wort, a.nr, n))
                zurueck[n] = ("Ticket wieder offen", b.wort)
        abgenommen = [(n, z, b) for n, z, b in vorhanden if z.zustand == ABGENOMMEN]
        gleich = next(((n, z, b) for n, z, b in abgenommen if bilanz is not None and b.text == bilanz.text), None)
        if gleich:
            # Wortgleich, auch unter neuem Kommentar: die Abnahme gilt weiter, Link und Zeit ziehen nach.
            n, z, b = gleich
            # Jede andere Abnahme mit abweichender Bilanz oder anderem Wort faellt beim Zusammenfuehren weg: laut.
            zurueck.update((m, ("zweite, abweichende Abnahme", c.wort)) for m, _, c in abgenommen
                           if (c.text, c.wort) != (b.text, b.wort))
            abnahme.append("bleibt" if b.url == bilanz.url else "nachgezogen")
            if n == a.seite:
                b.url, b.zeit = bilanz.url, bilanz.zeit
            else:
                seite.entfernen(a.nr)
                seite.bereich(bereich).zeilen.append(replace(z))
                seite.bilanzen[a.nr] = replace(bilanz, wort=b.wort)
            return seite
        if abgenommen and zustand == NEU:
            abnahme.append("entfaellt")
            zurueck.update((n, ("neue Bilanz", b.wort)) for n, _, b in abgenommen)
        if alt is not None:
            vorlage, alt_bereich = alt, next(b.name for b in seite.bereiche if alt in b.zeilen)
        else:
            vorlage, _, alt_bereich = next(iter(anderswo.values()), (None, None, None))
        wohin = bereich or alt_bereich
        was = satz if satz is not None else (vorlage.satz if vorlage else None)
        if not wohin or not was:
            raise Aufruffehler("#%d steht noch nicht auf der Seite: --bereich und --satz angeben." % a.nr)
        seite.entfernen(a.nr)
        seite.bereich(wohin).zeilen.append(Zeile(a.nr, zustand, was, ziel or OHNE_ZIEL, zeit,
                                                 name_bereinigen(ticket["title"])))
        if bilanz is not None:
            seite.bilanzen[a.nr] = bilanz
        return seite

    def nachricht(n, betreff):
        """Commit-Nachricht fuer Seite `n`; eine dort entfallende Abnahme steht mit Hans' Wort darin."""
        return lambda: betreff + ("\n\nAbnahme entfällt (%s): %s" % zurueck[n] if n in zurueck else "")

    def melden():
        """Gleich nach der Zielseite: Uebersicht und Umzug koennen noch scheitern."""
        for n, (grund, wort) in zurueck.items():
            print("ACHTUNG: Die Abnahme von #%d (%d.md) entfällt (%s): %s" % (a.nr, n, grund, wort))

    _seite_und_uebersicht(a.seite, aenderung,
                          nachricht(a.seite, "Abnahme-Seite %d: #%d %s" % (a.seite, a.nr, zustand)), melden)
    # Erst jetzt die alten Zeilen: ein Abbruch dazwischen laesst hoechstens doppelt stehen.
    for n, (z, b, _) in anderswo.items():
        try:
            _seite_und_uebersicht(n, _alte_zeile_raus(n, a.nr, z, b),
                                  nachricht(n, "Abnahme-Seite %d: #%d umgezogen nach %d" % (n, a.nr, a.seite)))
        except Fehler as exc:
            raise Fehler("#%d steht auf %d.md; der Umzug von %d.md ist nicht fertig: %s"
                         % (a.nr, a.seite, n, exc)) from exc
        print("#%d von Seite %d.md umgezogen." % (a.nr, n))
    if abnahme in (["bleibt"], ["nachgezogen"]):
        print("#%d ist auf Seite %d.md schon „abgenommen“ mit derselben Bilanz: Zeile und Hans’ Wort bleiben "
              "unverändert.%s" % (a.nr, a.seite,
                                  " Herkunfts-Link nachgezogen." if abnahme == ["nachgezogen"] else ""))
        return 0
    print("#%d als „%s“ auf Seite %d.md." % (a.nr, zustand, a.seite))
    if abnahme == ["entfaellt"]:
        print("Neuere Bilanz: die alte Abnahme gilt nicht mehr.")
    return 0


def _alte_zeile_raus(n, nr, zeile, bilanz):
    """Aenderung fuer die Seite, von der `nr` wegzieht: nur, wenn dort noch genau das Gelesene steht."""
    def aenderung(seite):
        if seite is None:
            raise Fehler("Seite %d.md fehlt." % n)
        if seite.zeile(nr) is None:
            return seite
        if (seite.zeile(nr), seite.bilanzen.get(nr)) != (zeile, bilanz):
            raise Fehler("Die Zeile auf %d.md wurde inzwischen geändert und bleibt stehen. Nächster Schritt: "
                         "denselben Befehl noch einmal." % n)
        seite.entfernen(nr)
        return seite
    return aenderung


def befehl_entfernen(a):
    grund = einzeilig(a.grund)
    if not grund:
        raise Aufruffehler("--grund ist leer.")
    entfernt = []

    def aenderung(seite):
        if seite is None:
            raise Fehler("Seite %d.md fehlt. Nichts geschrieben." % a.seite)
        entfernt.clear()
        z = seite.zeile(a.nr)
        if z is not None and z.zustand in MIT_BILANZ:
            raise Fehler("#%d steht auf Seite %d.md als „%s“; `entfernen` gilt nur für „offen“ und „geparkt“. Nichts "
                         "geschrieben." % (a.nr, a.seite, z.zustand))
        ticket = ticket_lesen(a.nr)
        lage = ("offen" if ticket["state"] != "CLOSED"
                else "mit Abschluss-Stand geschlossen" if juengster_stand(ticket["comments"]) else None)
        if lage:
            raise Fehler("#%d ist %s; `entfernen` gilt nur für ein ohne Abschluss-Stand geschlossenes Ticket. Nichts "
                         "geschrieben. Nächster Schritt: `eintragen %d --seite %d …`." % (a.nr, lage, a.nr, a.seite))
        if z is not None:   # Wiederholung nach halbem Lauf: dann wird nur die Uebersicht nachgezogen
            seite.entfernen(a.nr)
            entfernt.append(True)
        return seite

    _seite_und_uebersicht(a.seite, aenderung, "Abnahme-Seite %d: #%d ausgetragen: %s" % (a.seite, a.nr, grund))
    print("#%d von Seite %d.md ausgetragen." % (a.nr, a.seite) if entfernt
          else "#%d steht nicht auf Seite %d.md; nichts ausgetragen." % (a.nr, a.seite))
    return 0


def befehl_abnehmen(a):
    zitat = einzeilig(a.hans_wort).replace("<", "&lt;")
    if not zitat:
        raise Aufruffehler("--hans-wort ist leer: ohne Hans' Wort keine Abnahme.")
    zeit = jetzt()
    schluss = "Hans’ Wort:** „%s“" % zitat
    wort = "**Abgenommen am %s — %s" % (zeit.strftime("%d.%m.%Y, %H:%M"), schluss)

    def abnehmbar(seite, nr):
        z = seite.zeile(nr)
        return z is not None and (z.zustand == NEU or (
            z.zustand == ABGENOMMEN and seite.bilanzen[nr].wort.endswith(schluss)))

    seiten, unlesbar = seiten_lesen()
    je_seite, gelesen = {}, {}
    for nr in dict.fromkeys(a.nrn):
        stehen = [n for n, s in seiten.items() if s.zeile(nr)]
        if len(stehen) > 1:
            raise Fehler("#%d steht doppelt: %s. Nichts geschrieben. Nächster Schritt: `eintragen %d --seite <richtige "
                         "Seite> … --umziehen`." % (nr, " und ".join("%d.md" % n for n in stehen), nr))
        treffer = [n for n, s in seiten.items() if abnehmbar(s, nr)]
        if not treffer and unlesbar:
            raise Fehler("#%d steht auf keiner lesbaren Seite als „neu“. Nichts geschrieben. %s"
                         % (nr, " ".join(unlesbar)))
        if not treffer:
            lage = ", ".join("%d.md: %s" % (n, s.zeile(nr).zustand) for n, s in seiten.items() if s.zeile(nr))
            raise Fehler("#%d steht auf keiner Seite als „neu“ (%s). Nichts geschrieben. Nächster Schritt: erst "
                         "`eintragen %d …`." % (nr, lage or "auf keiner Seite", nr))
        for n in treffer:
            je_seite.setdefault(n, []).append(nr)
            gelesen[n, nr] = (seiten[n].bilanzen[nr].url, seiten[n].bilanzen[nr].text)
    for meldung in unlesbar:
        print("WARNUNG Abnahme-Seite: %s" % meldung, file=sys.stderr)

    for n, nrn in je_seite.items():
        def aenderung(seite, n=n, nrn=nrn):
            for nr in nrn:
                if seite is None or not abnehmbar(seite, nr):
                    raise Fehler("#%d ist auf %d.md inzwischen nicht mehr „neu“. Nächster Schritt: Seite ansehen."
                                 % (nr, n))
                if (seite.bilanzen[nr].url, seite.bilanzen[nr].text) != gelesen[n, nr]:
                    raise Fehler("#%d auf %d.md: neue Bilanz, Hans hat sie noch nicht gesehen. Diese Seite wurde "
                                 "nicht geschrieben. Nächster Schritt: Hans die neue Bilanz zeigen." % (nr, n))
                z = seite.zeile(nr)
                if z.zustand == NEU:
                    z.zustand, z.zeit = ABGENOMMEN, zeit
                    seite.bilanzen[nr].wort = wort
            return seite

        _seite_und_uebersicht(n, aenderung, "Abnahme-Seite %d: abgenommen %s" % (
            n, ", ".join("#%d" % x for x in nrn)))
        print("Abgenommen auf %d.md: %s" % (n, ", ".join("#%d" % x for x in nrn)))
    return 0


def luecken(nr):
    """(Lueckenzeilen, Groesse der Seite in Bytes). Liest nur."""
    vorhanden = seiten_nummern()
    text, _ = datei_lesen("%d.md" % nr)
    if text is None:
        raise Fehler("Seite %d.md fehlt. Nächster Schritt: `text %d --text \"…\"`." % (nr, nr))
    baum = unterbaum(nr)
    seiten = {nr: einlesen_datei(nr, text)}
    seiten.update((k, seite_lesen(k)) for k in sorted(set(baum) & set(vorhanden) - {nr}))   # Initiativ-Seiten
    gedeckt = {z.nr for s in seiten.values() for b in s.bereiche for z in b.zeilen}

    funde, tickets = [], {}

    def ticket(n):
        if n not in tickets:
            tickets[n] = ticket_lesen(n)
        return tickets[n]

    fehlend = [n for n, zustand in sorted(baum.items())
               if zustand == "CLOSED" and n not in gedeckt and ohne_einzelwort(ticket(n))]
    if fehlend:   # erst jetzt die uebrigen Seiten: im Normalfall kein Mehraufwand
        for k in sorted(set(vorhanden) - set(seiten)):
            gedeckt.update(z.nr for b in seite_lesen(k).bereiche for z in b.zeilen)
    funde += ["Fehlender Eintrag: #%d ist ohne Einzelwort geschlossen und steht auf keiner Seite." % n
              for n in fehlend if n not in gedeckt]
    for k, seite in seiten.items():
        for z in sorted((z for b in seite.bereiche for z in b.zeilen), key=lambda z: z.nr):
            zustand = baum.get(z.nr) or ticket(z.nr)["state"]
            if (zustand == "OPEN") == (z.zustand in MIT_BILANZ):
                fund = "Falscher Zustand: #%d (%d.md) ist auf GitHub %s, auf der Seite „%s“." % (
                    z.nr, k, "offen" if zustand == "OPEN" else "geschlossen", z.zustand)
                if zustand != "OPEN" and juengster_stand(ticket(z.nr)["comments"]) is None:
                    fund += (" Ohne Abschluss-Stand geschlossen: `entfernen %d --seite %d --grund \"<Satz>\"`."
                             % (z.nr, k))
                funde.append(fund)
            if z.zustand in MIT_BILANZ:
                e = fertig_eintrag(z.nr, seiten={k: seite}, ticket=ticket(z.nr))
                if not (e["herkunft_aktuell"] and e["bilanz_gleich"]):
                    funde.append("Abweichende Bilanz: #%d (%d.md) entspricht nicht dem jüngsten Abschluss-Stand "
                                 "am Ticket." % (z.nr, k))
    groesse = len(text.encode("utf-8"))
    if groesse >= GROESSE_LUECKE:
        funde.append("Seite zu groß: ab %d KiB droht die Lese-Grenze von 1 MB (Router melden)."
                     % (GROESSE_LUECKE // 1024))
    return funde, groesse


def befehl_pruefen(a):
    try:
        funde, groesse = luecken(a.seite)
    except Fehler as exc:
        print("LESEFEHLER: %s" % exc, file=sys.stderr)
        return 2
    for f in funde:
        print(f)
    print("Seite %d.md: %d KiB, Lücken: %d." % (a.seite, groesse // 1024, len(funde)))
    return 1 if funde else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="befehl", required=True)
    p = sub.add_parser("text")
    p.add_argument("seite", type=int)
    p.add_argument("--bereich")
    p.add_argument("--text", required=True)
    p.set_defaults(lauf=befehl_text)
    p = sub.add_parser("eintragen")
    p.add_argument("nr", type=int)
    p.add_argument("--seite", type=int, required=True)
    p.add_argument("--bereich")
    p.add_argument("--satz")
    p.add_argument("--ziel")
    p.add_argument("--zustand", choices=(OFFEN, GEPARKT))
    p.add_argument("--umziehen", action="store_true")
    p.set_defaults(lauf=befehl_eintragen)
    p = sub.add_parser("entfernen")
    p.add_argument("nr", type=int)
    p.add_argument("--seite", type=int, required=True)
    p.add_argument("--grund", required=True)
    p.set_defaults(lauf=befehl_entfernen)
    p = sub.add_parser("abnehmen")
    p.add_argument("nrn", type=int, nargs="+", metavar="nr")
    p.add_argument("--hans-wort", required=True)
    p.set_defaults(lauf=befehl_abnehmen)
    p = sub.add_parser("pruefen")
    p.add_argument("seite", type=int)
    p.set_defaults(lauf=befehl_pruefen)
    for strom in (sys.stdout, sys.stderr):
        try:
            strom.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    a = ap.parse_args(argv)
    try:
        return a.lauf(a)
    except Aufruffehler as exc:
        print("AUFRUF: %s" % exc, file=sys.stderr)
        return 2
    except Fehler as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
