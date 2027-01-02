#!/usr/bin/env python3
"""Fix-Dienst-Zaehlweg (W-FIX-7, Ticket #4783): zaehlt nur lesend.

Zaehlt je Befund-Akte die offenen Eintraege minus die an #4565 per
Triage-Zeile sortierten, den Tages-Zuwachs der Pruefer-Ausfall-Akte (daneben
die Zeilen mit Bild `?`), die verstreuten Fix-Tickets nach Regel R1 und
Park-Treffer ueber `befunde.cmd_suche`. Nichts wird geschrieben; fehlende
Groessen stehen als Luecke im Bericht, nie als 0.

Pipeline-Werte (Wert - Quelle - Konsequenz):
- ISSUE_LIMIT = 1000 (Plan W-FIX-7; gh liefert ohne --limit nur 30, gemessen
  157 offene Issues am 2026-12-17) -> ab 1000 Issues lauter Abbruch statt
  halber Liste.
- TAGE_STANDARD = 7 (Eigenwert: eine Woche; der Plan misst Zuwachs in
  Wochen-Fenstern) -> aeltere Tage fehlen in je_tag, die Gesamtzahlen bleiben
  vollstaendig; --tage aendert das Fenster.
- Kein eigenes Zeitlimit und keine Wiederholung; die 60-s-Grenze je gh-Aufruf
  traegt `ticket_sitzung._gh`.
"""

import argparse
import contextlib
import datetime
import io
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import befunde
import git_lesen
import pruefer_rotation
import start_hilfe
import ticket_sitzung
import wartet_marke
import welle_merge

SCHEMA = "fixdienst-zaehlen/1"
TRIAGE_TICKET = 4565
ISSUE_LIMIT = 1000          # gh-Abruf --limit; Anzahl >= ISSUE_LIMIT -> ZaehlFehler
TAGE_STANDARD = 7           # Fenster der Tageswerte
TITEL_REGEL_R1 = re.compile(
    r"fix|bug|folgepunkt|befund|reparatur|fehler", re.IGNORECASE
)
PARK_GRUPPEN = (
    ("Park-Treffer W-FIX-4b", ("index.lock",), "2026-12-12"),
    ("Park-Treffer W-FIX-2b", ("BAU_MELDUNG",), "2026-12-18"),
    ("Park-Treffer W-FIX-13",
     ("182-t4603", "185-t4712", "18-t4564"), "2026-12-18"),
)

AKTEN_ARTEN = ("graph", "ticketweg", "fremdrepo")
REGEL_TEXT = (
    "Titel enthaelt (ohne Ruecksicht auf Gross-/Kleinschreibung) fix, bug, "
    "folgepunkt, befund, reparatur oder fehler; nicht #4565 selbst und nicht "
    "im Teilbaum unter #4565 (parent-Kette)."
)


class ZaehlFehler(Exception):
    """Lauter Abbruch, kein Teilbericht."""


# --- kleine Helfer ----------------------------------------------------------


def _ascii(wert) -> str:
    return str(wert).encode("ascii", "backslashreplace").decode("ascii")


def _ist_iso_datum(wert: str) -> bool:
    if not isinstance(wert, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", wert):
        return False
    try:
        datetime.date.fromisoformat(wert)
    except ValueError:
        return False
    return True


def _ausweis(verfuegbar: bool, wert, grund) -> dict:
    return {"verfuegbar": verfuegbar, "wert": wert, "grund": grund}


# --- Systemgrenzen ----------------------------------------------------------


def gh_standard(*args) -> str:
    """gh ueber die Naht von `ticket_sitzung`; deren SystemExit wird ZaehlFehler."""
    try:
        return ticket_sitzung._gh(*args)
    except SystemExit as exc:
        text = str(exc.code) if exc.code is not None else "gh-Aufruf fehlgeschlagen"
        raise ZaehlFehler(text) from None
    except OSError as exc:
        raise ZaehlFehler(f"gh-Aufruf fehlgeschlagen: {exc}") from None


def _git_kurz(ref: str) -> str:
    wurzel = Path(__file__).resolve().parents[1]
    try:
        p = subprocess.run(
            ["git", "rev-parse", "--short", ref],
            cwd=str(wurzel),
            env=git_lesen.lese_umgebung(),
            capture_output=True,
            text=True,
            check=False,
            **start_hilfe.verborgen_kwargs(),
        )
    except OSError as exc:
        raise ZaehlFehler(
            f"git rev-parse --short {ref} fehlgeschlagen: {exc}") from None
    if p.returncode != 0:
        raise ZaehlFehler(
            f"git rev-parse --short {ref} fehlgeschlagen: "
            f"{(p.stderr or '').strip()}")
    return p.stdout.strip()


def stand_standard() -> dict:
    """Stand ohne Arbeitsbaum-Aenderung: nur git rev-parse --short."""
    return {"origin_main": _git_kurz("origin/main"), "kopf": _git_kurz("HEAD")}


def suche_standard(wort: str) -> list:
    """`befunde.cmd_suche` im selben Prozess, Trefferzeilen als Liste."""
    args = argparse.Namespace(text=wort, max_treffer=sys.maxsize, breite=200)
    puffer = io.StringIO()
    with contextlib.redirect_stdout(puffer):
        befunde.cmd_suche(args)
    return [z for z in puffer.getvalue().split("\n") if z]


# --- Triage-Zeilen (Eigenbau) ----------------------------------------------


_TRIAGE_ZEILE = re.compile(r"^Triage\s+(?P<kennungen>[^:]*):(?P<rest>.*)$")
_KENNUNG_AKTE = re.compile(r"^\d+(?:-[a-z0-9]+)?$")
_KENNUNG_TICKET = re.compile(r"^#\d+$")
_STUFEN = (
    re.compile(r"^sofort(?=\s|$|[,.;:])"),
    re.compile("^(?:n\u00e4chster|naechster) Durchgang(?=\\s|$|[,.;:])"),
    re.compile(r"^verwerfen\s+\((?:ohne Folge|doppelt|von selbst erledigt|"
               r"Aufwand)\)(?=\s|$|[,.;:])"),
)


def _triage_kandidat(zeile: str):
    s = zeile.strip()
    if s.startswith("Triage "):
        return s, False
    if s.startswith(">"):
        inner = s.lstrip(">").lstrip()
        if inner.startswith("Triage "):
            return s, True
    return None


def triage_lesen(kommentare: list) -> dict:
    """Triage-Zeilen aus gh-Kommentar-Objekten (Feld "id", "body") lesen."""
    ungueltig = []
    gueltig = set()
    zeilen = 0
    for kommentar in kommentare:
        if not isinstance(kommentar, dict):
            raise ZaehlFehler("Kommentar-Objekt unlesbar")
        kid = kommentar.get("id")
        if isinstance(kid, int) and not isinstance(kid, bool):
            kid_wert = kid
        elif isinstance(kid, str) and kid.isdigit():
            kid_wert = int(kid)
        else:
            kid_wert = None
        body = kommentar.get("body")
        body = "" if body is None else str(body)
        body = wartet_marke.bilanz_abtrennen(body)[0]  # #6418: Erzaehltes der Bilanz zaehlt nicht
        for roh in body.splitlines():
            kandidat = _triage_kandidat(roh)
            if kandidat is None:
                continue
            zeile, zitat = kandidat
            zeilen += 1
            if zitat:
                ungueltig.append({"kommentar": kid_wert, "zeile": zeile})
                continue
            m = _TRIAGE_ZEILE.match(zeile)
            if not m:
                ungueltig.append({"kommentar": kid_wert, "zeile": zeile})
                continue
            kennungen = [t.strip() for t in m.group("kennungen").split(",")]
            if (not kennungen or any(not k for k in kennungen)
                    or any(not (_KENNUNG_AKTE.match(k)
                                or _KENNUNG_TICKET.match(k))
                           for k in kennungen)):
                ungueltig.append({"kommentar": kid_wert, "zeile": zeile})
                continue
            rest = m.group("rest").lstrip()
            if not any(stufe.match(rest) for stufe in _STUFEN):
                ungueltig.append({"kommentar": kid_wert, "zeile": zeile})
                continue
            gueltig.update(kennungen)
    ungueltig.sort(key=lambda e: (e["kommentar"] is None,
                                  e["kommentar"] if e["kommentar"] is not None
                                  else 0,
                                  e["zeile"]))
    return {
        "kommentare": len(kommentare),
        "zeilen": zeilen,
        "abgezogen": sorted(gueltig),
        "ungueltig": ungueltig,
        "ohne_treffer": [],
        "mehrdeutig": [],
    }


# --- Fix-Tickets nach Regel R1 ---------------------------------------------


def _kette_status(nr: int, nach_nummer: dict) -> str:
    aktuell = nr
    besucht = {nr}
    while True:
        issue = nach_nummer.get(aktuell)
        if issue is None:
            return "unvollstaendig"
        parent = issue.get("parent")
        if parent is None:
            return "ausserhalb"
        if not isinstance(parent, dict):
            raise ZaehlFehler(f"parent-Form unlesbar bei #{nr}")
        pnr = parent.get("number")
        if not isinstance(pnr, int) or isinstance(pnr, bool):
            raise ZaehlFehler(f"parent-Form unlesbar bei #{nr}")
        if pnr == TRIAGE_TICKET:
            return "unter"
        if pnr in besucht:
            raise ZaehlFehler(f"Schleife in der parent-Kette bei #{nr}")
        besucht.add(pnr)
        if pnr not in nach_nummer:
            return "unvollstaendig"
        aktuell = pnr


def fix_tickets_lesen(issues: list) -> dict:
    """Regel R1 auf gh-Issue-Objekte (number, title, parent) anwenden."""
    if not isinstance(issues, list):
        raise ZaehlFehler("Issue-Liste unlesbar")
    nach_nummer = {}
    for issue in issues:
        if not isinstance(issue, dict):
            raise ZaehlFehler("Issue-Liste unlesbar")
        nr = issue.get("number")
        if not isinstance(nr, int) or isinstance(nr, bool):
            raise ZaehlFehler("Issue-Liste unlesbar")
        nach_nummer[nr] = issue
    liste = []
    unvollstaendig = set()
    for issue in issues:
        nr = issue["number"]
        if nr == TRIAGE_TICKET:
            continue
        titel = issue.get("title")
        titel = "" if titel is None else str(titel)
        if not TITEL_REGEL_R1.search(titel):
            continue
        status = _kette_status(nr, nach_nummer)
        if status == "unter":
            continue
        if status == "unvollstaendig":
            unvollstaendig.add(nr)
        liste.append({"nummer": nr, "titel": titel})
    liste.sort(key=lambda e: e["nummer"], reverse=True)
    return {
        "regel": REGEL_TEXT,
        "limit": ISSUE_LIMIT,
        "geholt": len(issues),
        "anzahl": len(liste),
        "liste": liste,
        "abgezogen": [],
        "kette_unvollstaendig": sorted(unvollstaendig),
    }


# --- Akten, Ausfall, Buch, Park --------------------------------------------


def _akten_roh() -> dict:
    roh = {}
    for art in AKTEN_ARTEN:
        try:
            bloecke = befunde.abschnitts_bloecke(
                befunde.ABSCHNITTS_AKTEN[art])
        except befunde.AktenFehler as exc:
            raise ZaehlFehler(f"Akte {art} nicht lesbar: {exc}") from None
        offen = []
        geloest = 0
        for block in bloecke:
            if block.get("geloest"):
                geloest += 1
            else:
                offen.append(block.get("kennung"))
        gesamt = len(bloecke)
        roh[art] = {
            "gesamt": gesamt,
            "geloest": geloest,
            "offen": gesamt - geloest,
            "offen_liste": offen,
        }
    return roh


def _triage_anwenden(roh_akten: dict, triage_roh: dict,
                     fix_roh: dict) -> tuple:
    kennungen_in_akten = {}
    for art in AKTEN_ARTEN:
        for kennung in roh_akten[art]["offen_liste"]:
            kennungen_in_akten.setdefault(kennung, set()).add(art)
    fix_nummern = {e["nummer"] for e in fix_roh["liste"]}
    abgezogen_global = set()
    fix_abgezogen = set()
    ohne_treffer = set()
    mehrdeutig = set()
    entfernen = {art: [] for art in AKTEN_ARTEN}
    for kennung in triage_roh["abgezogen"]:
        if _KENNUNG_TICKET.match(kennung):
            nr = int(kennung[1:])
            if nr in fix_nummern:
                fix_abgezogen.add(nr)
                abgezogen_global.add(kennung)
            else:
                ohne_treffer.add(kennung)
            continue
        akten = sorted(kennungen_in_akten.get(kennung, set()))
        if not akten:
            ohne_treffer.add(kennung)
            continue
        if len(akten) > 1:
            mehrdeutig.add(kennung)
        abgezogen_global.add(kennung)
        for art in akten:
            entfernen[art].append(kennung)
    akten_bericht = {}
    for art in AKTEN_ARTEN:
        offen = list(roh_akten[art]["offen_liste"])
        abgezogen = 0
        for kennung in sorted(set(entfernen[art])):
            if kennung in offen:
                offen.remove(kennung)
                abgezogen += 1
        akten_bericht[art] = {
            "gesamt": roh_akten[art]["gesamt"],
            "geloest": roh_akten[art]["geloest"],
            "offen": roh_akten[art]["offen"],
            "abgezogen": abgezogen,
            "unsortiert": roh_akten[art]["offen"] - abgezogen,
            "unsortiert_kennungen": sorted(k for k in offen if k is not None),
        }
    fix_roh = dict(fix_roh)
    fix_roh["abgezogen"] = sorted(fix_abgezogen)
    triage_bericht = {
        "kommentare": triage_roh["kommentare"],
        "zeilen": triage_roh["zeilen"],
        "abgezogen": sorted(abgezogen_global),
        "ungueltig": list(triage_roh["ungueltig"]),
        "ohne_treffer": sorted(ohne_treffer),
        "mehrdeutig": sorted(mehrdeutig),
    }
    return akten_bericht, fix_roh, triage_bericht


def _ausfall_zaehlen(tage: int) -> dict:
    try:
        daten = befunde.ausfall_reihe()
    except befunde.AktenFehler as exc:
        raise ZaehlFehler(f"Ausfall-Akte nicht lesbar: {exc}") from None
    zeilen = len(daten)
    ohne_bild = 0
    limit_gesamt = 0
    limit_mit = 0
    limit_ohne = 0
    bild_h = 0
    eingeordnet_w_fix_6 = 0
    doppel = 0
    gesehen = set()
    pro_tag = {}
    for _pfad, _nr, zeile in daten:
        if befunde.spaltenzahl(zeile) != befunde.SPALTEN + 1:
            continue
        c = befunde.zellen(zeile)
        if len(c) != befunde.SPALTEN:
            continue
        bild = befunde.bild_kern(c[3]) or "?"
        if bild == "?":
            ohne_bild += 1
        datum = c[0] if befunde.ist_datum(c[0]) else None
        if datum is not None:
            eintrag = pro_tag.setdefault(
                datum, {"zeilen": 0, "ohne_bild": 0, "doppel": 0})
            eintrag["zeilen"] += 1
            if bild == "?":
                eintrag["ohne_bild"] += 1
        beleg = c[4]
        if bild == "H" and re.search(r"Einordnung:\s*W-FIX-6\b", beleg):
            eingeordnet_w_fix_6 += 1
        if re.search(r"Klasse:\s*Limit\b", beleg):
            limit_gesamt += 1
            if bild == "H":
                bild_h += 1
            m = re.search("Schl(?:\u00fc|ue)ssel:\\s*(.+?)(?:\\s+\u00b7\\s+|\\s*$)",
                          beleg)
            schluessel = m.group(1).strip() if m else ""
            if not schluessel:
                limit_ohne += 1
            else:
                limit_mit += 1
                if schluessel in gesehen:
                    doppel += 1
                    if datum is not None:
                        pro_tag[datum]["doppel"] += 1
                else:
                    gesehen.add(schluessel)
    if pro_tag:
        juengstes = datetime.date.fromisoformat(max(pro_tag))
        start = juengstes - datetime.timedelta(days=tage - 1)
        je_tag = []
        summe_z = summe_b = summe_o = 0
        for i in range(tage):
            tag = (start + datetime.timedelta(days=i)).isoformat()
            e = pro_tag.get(tag, {"zeilen": 0, "ohne_bild": 0, "doppel": 0})
            zeilen_tag = e["zeilen"]
            doppel_tag = e["doppel"]
            ohne_tag = e["ohne_bild"]
            je_tag.append({
                "tag": tag,
                "zeilen": zeilen_tag,
                "ohne_bild": ohne_tag,
                "doppel": doppel_tag,
                "bereinigt": zeilen_tag - doppel_tag,
            })
            summe_z += zeilen_tag
            summe_o += ohne_tag
            summe_b += zeilen_tag - doppel_tag
        mittel = {
            "roh": round(summe_z / tage, 1),
            "bereinigt": round(summe_b / tage, 1),
            "ohne_bild": round(summe_o / tage, 1),
        }
    else:
        je_tag = []
        mittel = {"roh": None, "bereinigt": None, "ohne_bild": None}
    return {
        "zeilen": zeilen,
        "ohne_bild": ohne_bild,
        "doppel": doppel,
        "bereinigt": zeilen - doppel,
        "tage": tage,
        "je_tag": je_tag,
        "mittel_je_tag": mittel,
        "limit_zeilen": {
            "gesamt": limit_gesamt,
            "mit_schluessel": limit_mit,
            "ohne_schluessel": limit_ohne,
            "schluessel_verschieden": len(gesehen),
            "doppel": doppel,
            "bild_h": bild_h,
        },
        "eingeordnet_w_fix_6": _ausweis(True, eingeordnet_w_fix_6, None),
        "unterdrueckte_doppel": None,
    }


def _unterdrueckte_doppel(buch_pfad: Path) -> dict:
    pfad_text = str(buch_pfad)
    roh = pruefer_rotation._lies_roh(pfad_text)
    if not isinstance(roh, dict) or not roh:
        art = ("fehlt" if not buch_pfad.exists()
               else "kein JSON oder falsches Schema")
        return _ausweis(
            False, None,
            f"Kontingent-Buch nicht lesbar ({art}): {pfad_text}")
    gesperrt = roh.get("gesperrt")
    werte = []
    form_fehler = [False]

    def scan(obj):
        if not isinstance(obj, dict):
            return
        if "unterdrueckt" in obj:
            wert = obj["unterdrueckt"]
            if (isinstance(wert, int) and not isinstance(wert, bool)
                    and wert >= 0):
                werte.append(wert)
            else:
                form_fehler[0] = True
        for kind in obj.values():
            if isinstance(kind, dict):
                scan(kind)

    if isinstance(gesperrt, dict):
        for eintrag in gesperrt.values():
            if isinstance(eintrag, dict):
                scan(eintrag)
    if form_fehler[0]:
        return _ausweis(False, None, "Form unbekannt")
    if not werte:
        return _ausweis(
            False, None,
            "Zaehler fehlt im Kontingent-Buch (W-FIX-5 (c) nicht gelandet "
            "oder noch nie ein Doppel unterdrueckt)")
    return _ausweis(True, sum(werte), None)


_TREFFER_ZEILE = re.compile(r"^(?P<datei>.+?):(?P<nr>\d+)  (?P<text>.*)$")


def _pfad_kandidat(datei: str) -> Path:
    pfad = Path(datei)
    if not pfad.is_absolute():
        pfad = Path(befunde.REPO) / pfad
    try:
        return pfad.resolve()
    except OSError:
        return pfad


def _haupt_und_archiv() -> set:
    menge = set()
    for art in befunde.ZAEHL_AKTEN:
        try:
            menge.add(Path(befunde.haupt_pfad(art)).resolve())
        except (KeyError, AttributeError):
            pass
    try:
        menge.add(Path(befunde.AUSFALL_ARCHIV).resolve())
    except AttributeError:
        pass
    return menge


def _datum_aus_name(name: str):
    m = befunde.EINZEL_NAME.match(name)
    if not m:
        return None
    zeit = m.group("zeit")
    return f"{zeit[0:4]}-{zeit[4:6]}-{zeit[6:8]}"


def _park_treffer(suche_fn, seit) -> list:
    haupt_archiv = _haupt_und_archiv()
    ergebnis = []
    for gruppe, woerter, ab in PARK_GRUPPEN:
        ab_eff = seit if seit is not None else ab
        altbestand = 0
        sammlung = {}
        for wort in woerter:
            try:
                zeilen = suche_fn(wort)
            except ZaehlFehler:
                raise
            except befunde.AktenFehler as exc:
                raise ZaehlFehler(f"Suche fehlgeschlagen: {exc}") from None
            for zeile in zeilen:
                m = _TREFFER_ZEILE.match(zeile)
                if not m:
                    if "[befunde] kein Treffer" in zeile:
                        continue
                    if "weitere Treffer" in zeile:
                        raise ZaehlFehler(
                            f"Suche meldet weitere Treffer (abgeschnitten): {zeile}")
                    if not zeile.strip():
                        continue
                    raise ZaehlFehler(f"Suchzeile unlesbar: {zeile}")
                datei = m.group("datei")
                nr = int(m.group("nr"))
                kandidat = _pfad_kandidat(datei)
                if kandidat in haupt_archiv:
                    altbestand += 1
                    continue
                datum = _datum_aus_name(kandidat.name)
                if datum is not None and datum < ab_eff:
                    altbestand += 1
                    continue
                schluessel = (wort, datei)
                if schluessel not in sammlung:
                    sammlung[schluessel] = {"datum": datum, "zeilen": set()}
                sammlung[schluessel]["zeilen"].add(nr)
        treffer = [
            {"wort": wort, "datei": datei,
             "datum": eintrag["datum"],
             "zeilen": sorted(eintrag["zeilen"])}
            for (wort, datei), eintrag in sammlung.items()
        ]
        treffer.sort(key=lambda t: (t["datei"], t["wort"]))
        ergebnis.append({
            "gruppe": gruppe,
            "suchwoerter": list(woerter),
            "ab": ab_eff,
            "altbestand": altbestand,
            "treffer": treffer,
        })
    return ergebnis


# --- gh-Abrufe --------------------------------------------------------------


def _gh_text(gh, *args) -> str:
    try:
        return gh(*args)
    except ZaehlFehler:
        raise
    except SystemExit as exc:
        raise ZaehlFehler(f"gh-Aufruf fehlgeschlagen: {exc.code}") from None
    except OSError as exc:
        raise ZaehlFehler(f"gh-Aufruf fehlgeschlagen: {exc}") from None


def _issues_holen(gh) -> list:
    text = _gh_text(
        gh, "issue", "list", "--state", "open", "--limit", str(ISSUE_LIMIT),
        "--json", "number,title,parent")
    try:
        liste = json.loads(text)
    except ValueError as exc:
        raise ZaehlFehler(f"Issue-Antwort unlesbar: {exc}") from None
    if not isinstance(liste, list):
        raise ZaehlFehler("Issue-Antwort unlesbar")
    if len(liste) >= ISSUE_LIMIT:
        raise ZaehlFehler(
            f"Anzahl erreicht das Limit ({len(liste)} >= {ISSUE_LIMIT}) - "
            "Abbruch statt halber Liste")
    if any(not isinstance(eintrag, dict) for eintrag in liste):
        raise ZaehlFehler("Issue-Antwort unlesbar")
    return liste


def _kommentare_holen(gh) -> list:
    text = _gh_text(
        gh, "api",
        f"repos/{welle_merge.TICKET_REPO}/issues/{TRIAGE_TICKET}/comments",
        "--paginate", "--slurp")
    try:
        roh = json.loads(text)
    except ValueError as exc:
        raise ZaehlFehler(f"Kommentar-Antwort unlesbar: {exc}") from None
    if not isinstance(roh, list):
        raise ZaehlFehler("Kommentar-Antwort unlesbar")
    flach = []
    for seite in roh:
        if not isinstance(seite, list):
            raise ZaehlFehler("Kommentar-Antwort unlesbar")
        for kommentar in seite:
            if not isinstance(kommentar, dict):
                raise ZaehlFehler("Kommentar-Antwort unlesbar")
            flach.append(kommentar)
    return flach


# --- Zaehlen und Ausgabe ----------------------------------------------------


def zaehlen(gh=None, stand=None, suche=None, buch=None, seit=None,
            tage=TAGE_STANDARD) -> dict:
    if not isinstance(tage, int) or isinstance(tage, bool) or tage < 1:
        raise ZaehlFehler("--tage muss eine ganze Zahl >= 1 sein")
    if seit is not None and not _ist_iso_datum(seit):
        raise ZaehlFehler(f"--seit {seit!r} ist kein Datum JJJJ-MM-TT")
    gh_fn = gh_standard if gh is None else gh
    stand_fn = stand_standard if stand is None else stand
    suche_fn = suche_standard if suche is None else suche

    issues = _issues_holen(gh_fn)
    fix_roh = fix_tickets_lesen(issues)

    kommentare = _kommentare_holen(gh_fn)
    triage_roh = triage_lesen(kommentare)

    roh_akten = _akten_roh()
    akten_bericht, fix_roh, triage_bericht = _triage_anwenden(
        roh_akten, triage_roh, fix_roh)

    ausfall = _ausfall_zaehlen(tage)

    buch_pfad = (Path(buch) if buch is not None
                 else Path(pruefer_rotation.speicher_pfad()))
    unterdrueckt = _unterdrueckte_doppel(buch_pfad)
    ausfall["unterdrueckte_doppel"] = unterdrueckt

    park = _park_treffer(suche_fn, seit)

    stand_roh = stand_fn()
    if not isinstance(stand_roh, dict):
        raise ZaehlFehler("Stand unlesbar")
    origin = stand_roh.get("origin_main")
    kopf = stand_roh.get("kopf")
    if not isinstance(origin, str) or not isinstance(kopf, str):
        raise ZaehlFehler("Stand unlesbar")
    stand_bericht = {"origin_main": origin, "kopf": kopf}

    luecken = []
    if not ausfall["je_tag"]:
        luecken.append("Ausfall-Reihe leer: keine Tageswerte")
    if not unterdrueckt["verfuegbar"]:
        luecken.append(f"unterdrueckte_doppel: {unterdrueckt['grund']}")
    luecken.append("andere Rechner: nicht gezaehlt")
    ohne_schluessel = ausfall["limit_zeilen"]["ohne_schluessel"]
    if ohne_schluessel:
        luecken.append(
            "Limit-Zeilen ohne Schluessel: nicht bereinigt "
            f"({ohne_schluessel})")
    luecken.sort()

    akten_summe = sum(akten_bericht[art]["unsortiert"] for art in AKTEN_ARTEN)
    fix_summe = fix_roh["anzahl"] - len(fix_roh["abgezogen"])
    ausfall_ohne_bild = ausfall["ohne_bild"]
    gesamt = {
        "akten": akten_summe,
        "fix_tickets": fix_summe,
        "ausfall_ohne_bild": ausfall_ohne_bild,
        "summe": akten_summe + fix_summe + ausfall_ohne_bild,
    }
    return {
        "schema": SCHEMA,
        "stand": stand_bericht,
        "akten": akten_bericht,
        "ausfall": ausfall,
        "fix_tickets": fix_roh,
        "park_treffer": park,
        "triage": triage_bericht,
        "gesamt_unsortiert": gesamt,
        "luecken": luecken,
    }


def _wert_text(wert) -> str:
    return "None" if wert is None else str(wert)


def klartext(bericht: dict) -> str:
    """Reine ASCII-Klartext-Ausgabe (Windows-cp1252-fest)."""
    zeilen = []

    def add(text=""):
        zeilen.append(text)

    stand = bericht["stand"]
    add(f"{bericht['schema']} stand origin/main={stand['origin_main']} "
        f"kopf={stand['kopf']}")
    for art in AKTEN_ARTEN:
        a = bericht["akten"][art]
        kennungen = ",".join(
            str(k) for k in a["unsortiert_kennungen"]) or "-"
        add(f"akte {art}: gesamt={a['gesamt']} geloest={a['geloest']} "
            f"offen={a['offen']} abgezogen={a['abgezogen']} "
            f"unsortiert={a['unsortiert']} kennungen={kennungen}")
    af = bericht["ausfall"]
    add(f"ausfall: zeilen={af['zeilen']} ohne_bild={af['ohne_bild']} "
        f"doppel={af['doppel']} bereinigt={af['bereinigt']} tage={af['tage']}")
    for tag in af["je_tag"]:
        add(f"  tag {tag['tag']}: zeilen={tag['zeilen']} "
            f"ohne_bild={tag['ohne_bild']} doppel={tag['doppel']} "
            f"bereinigt={tag['bereinigt']}")
    m = af["mittel_je_tag"]
    add(f"  mittel je tag: roh={_wert_text(m['roh'])} "
        f"bereinigt={_wert_text(m['bereinigt'])} "
        f"ohne_bild={_wert_text(m['ohne_bild'])}")
    lz = af["limit_zeilen"]
    add(f"limit_zeilen: gesamt={lz['gesamt']} "
        f"mit_schluessel={lz['mit_schluessel']} "
        f"ohne_schluessel={lz['ohne_schluessel']} "
        f"schluessel_verschieden={lz['schluessel_verschieden']} "
        f"doppel={lz['doppel']} bild_h={lz['bild_h']}")
    for key in ("eingeordnet_w_fix_6", "unterdrueckte_doppel"):
        aw = af[key]
        add(f"{key}: verfuegbar={aw['verfuegbar']} "
            f"wert={_wert_text(aw['wert'])} "
            f"grund={_wert_text(aw['grund'])}")
    ft = bericht["fix_tickets"]
    add(f"fix_tickets: regel={ft['regel']}")
    abgezogen = ",".join(f"#{n}" for n in ft["abgezogen"]) or "-"
    unvoll = ",".join(f"#{n}" for n in ft["kette_unvollstaendig"]) or "-"
    add(f"  limit={ft['limit']} geholt={ft['geholt']} "
        f"anzahl={ft['anzahl']} abgezogen={abgezogen} "
        f"kette_unvollstaendig={unvoll}")
    for eintrag in ft["liste"]:
        add(f"  #{eintrag['nummer']} {eintrag['titel']}")
    for gruppe in bericht["park_treffer"]:
        woerter = ",".join(str(w) for w in gruppe["suchwoerter"])
        add(f"gruppe {gruppe['gruppe']} ab={gruppe['ab']} "
            f"altbestand={gruppe['altbestand']} "
            f"treffer={len(gruppe['treffer'])} suchwoerter={woerter}")
        for treffer in gruppe["treffer"]:
            zahlen = ",".join(str(n) for n in treffer["zeilen"]) or "-"
            add(f"  wort={treffer['wort']} datei={treffer['datei']} "
                f"datum={_wert_text(treffer['datum'])} zeilen={zahlen}")
    tr = bericht["triage"]
    abgezogen = ",".join(tr["abgezogen"]) or "-"
    ohne = ",".join(tr["ohne_treffer"]) or "-"
    mehr = ",".join(tr["mehrdeutig"]) or "-"
    add(f"triage: kommentare={tr['kommentare']} zeilen={tr['zeilen']} "
        f"abgezogen={abgezogen} ohne_treffer={ohne} mehrdeutig={mehr}")
    for u in tr["ungueltig"]:
        add(f"  UNGUELTIG kommentar={_wert_text(u['kommentar'])} "
            f"zeile={u['zeile']}")
    g = bericht["gesamt_unsortiert"]
    add(f"gesamt_unsortiert: akten={g['akten']} "
        f"fix_tickets={g['fix_tickets']} "
        f"ausfall_ohne_bild={g['ausfall_ohne_bild']} summe={g['summe']}")
    for luecke in bericht["luecken"]:
        add(f"LUECKE: {luecke}")
    return "\n".join(_ascii(z) for z in zeilen)


def main(argv=None, gh=None, stand=None, suche=None, buch=None) -> int:
    parser = argparse.ArgumentParser(
        prog="fixdienst_zaehlen.py",
        description="Zaehlt nur lesend die Messgroesse des Fix-Dienstes.")
    parser.add_argument("--json", action="store_true",
                        help="Bericht als ein JSON-Objekt ausgeben")
    parser.add_argument("--tage", type=int, default=TAGE_STANDARD,
                        help=f"Fenster der Tageswerte "
                             f"(Standard {TAGE_STANDARD})")
    parser.add_argument("--seit", default=None,
                        help="Stichtag JJJJ-MM-TT statt Park-Spalte 'ab'")
    args = parser.parse_args(argv)
    if args.tage < 1:
        parser.error("--tage muss eine ganze Zahl >= 1 sein")
    if args.seit is not None and not _ist_iso_datum(args.seit):
        parser.error("--seit muss die Form JJJJ-MM-TT haben")
    try:
        bericht = zaehlen(gh=gh, stand=stand, suche=suche, buch=buch,
                          seit=args.seit, tage=args.tage)
    except ZaehlFehler as exc:
        print(_ascii(f"ABBRUCH: {exc}"), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(bericht, ensure_ascii=True))
    else:
        print(klartext(bericht))
    return 0


if __name__ == "__main__":
    sys.exit(main())
