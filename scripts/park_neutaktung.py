#!/usr/bin/env python3
"""park_neutaktung - Einmal-Werkzeug: alle offenen Tickets mit Marke `geparkt` neu takten
(SYS-ZEITGEFUEHL-01 W-ZG-3, Ticket #1558).

Laien-Ebene: Jedes geparkte Ticket bekommt ein neues Wiedervorlage-Datum (heute plus der
gemessene Abstand). Das alte Datum wird vorher in einem Kommentar gesichert, damit man es
zurueckholen kann. Ohne `--schreiben` zeigt das Werkzeug nur, was es taete (Probelauf).

Technik-Ebene:

    python -X utf8 scripts/park_neutaktung.py [--heute JJJJ-MM-TT] [--nur 1275,1269]
    python -X utf8 scripts/park_neutaktung.py --schreiben

Abruf: `gh issue list --label geparkt --state open --limit 200 --json number,title,body,comments`
(200 = `park_wiedervorlage.GH_LIMIT`; Limit erreicht = Exit 1, nichts geschrieben).
Abstand: `tempo_ableitung.Messung(...).tage` (keine Messbasis = Exit 1). Neues Datum = heute + Abstand.
Altes Datum: (a) Leseregel `park_wiedervorlage._github_review` auf `## Review-Datum`,
(b) sonst erstes ISO-Datum der ersten Zeile mit "Review", (c) sonst `keins`.
Reihenfolge je Ticket: erst Kommentar (sichert das alte Datum), dann Body. Wiederanlauf-fest:
Hat das Ticket schon einen Neutaktungs-Kommentar, wird kein zweiter geschrieben; zeigt der Body
dessen neues Datum noch nicht, wird nur der Body nachgezogen. Erster Schreibfehler = Exit 1.
Exit 0 = ok · 1 = Abbruch (keine Messbasis, gh-Fehler, Limit, Schreibfehler) · 2 = Aufruf.
"""

import argparse
import datetime
import os
import re
import subprocess
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import park_wiedervorlage  # noqa: E402  (Leseregel, unveraendert)
import tempo_ableitung  # noqa: E402  (Abstand und Praefix, unveraendert)

PRAEFIX = tempo_ableitung._NEUTAKTUNG_PRAEFIX
GH_LIMIT = park_wiedervorlage.GH_LIMIT          # 200, Quelle: Park-Leser
COMMENT_LIMIT = 100                              # gh liefert je Ticket hoechstens 100 Kommentare
_NEU_RE = re.compile(r"neues Review-Datum:\s*(\d{4}-\d{2}-\d{2})")
_REVIEW_UEBERSCHRIFT_RE = re.compile(r"^##[ \t]+review-datum[ \t]*\r?(?:\n|$)",
                                     re.IGNORECASE | re.MULTILINE)
_NAECHSTE_UEBERSCHRIFT_RE = re.compile(r"^##[ \t]+", re.MULTILINE)
_ISO_RE = park_wiedervorlage._ISO_DATUM_RE


# ---------------------------------------------------------------------------
# gh-Grenze (in Tests ersetzt)
# ---------------------------------------------------------------------------
def _abruf_parks():
    args = ["issue", "list", "--label", park_wiedervorlage.GH_MARKE, "--state", "open",
            "--limit", str(GH_LIMIT), "--json", "number,title,body,comments"]
    daten = tempo_ableitung._abruf(args)
    if len(daten) >= GH_LIMIT:
        raise tempo_ableitung.Abbruch(
            f"Limit erreicht ({GH_LIMIT} Tickets) - Abruf könnte unvollständig sein")
    return daten


def _gh_schreiben(args, text):
    """`gh <args> --body-file <tmp>`; Text wird byte-genau (UTF-8, ohne Zeilenumbruch-
    Umwandlung) geschrieben. Fehler -> RuntimeError."""
    fd, pfad = tempfile.mkstemp(suffix=".md")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
        p = subprocess.run(["gh", *args, "--body-file", pfad], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        raise RuntimeError(f"gh nicht startbar ({exc})") from exc
    finally:
        os.unlink(pfad)
    if p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:2])} Exit {p.returncode}: "
                           f"{(p.stderr or p.stdout).strip()}")


# ---------------------------------------------------------------------------
# Lesen / Umschreiben
# ---------------------------------------------------------------------------
def _maskiert(body):
    """Body mit ausgeblendeten HTML-Kommentaren (gleiche Laenge, Zeilenumbrueche bleiben):
    dieselbe Sicht wie der Park-Leser (`park_wiedervorlage._abschnitte`)."""
    return park_wiedervorlage._KOMMENTAR_RE.sub(
        lambda m: re.sub(r"[^\r\n]", " ", m.group(0)), body)


def abschnitt_finden(body):
    """Der Abschnitt `## Review-Datum`, den der Park-Leser liest (der letzte, ohne HTML-
    Kommentare): (kopf_start, inhalt_start, inhalt_ende, hat_naechste) oder None."""
    sicht = _maskiert(body)
    treffer = list(_REVIEW_UEBERSCHRIFT_RE.finditer(sicht))
    if not treffer:
        return None
    m = treffer[-1]                                 # wie _abschnitte: der letzte gewinnt
    nxt = _NAECHSTE_UEBERSCHRIFT_RE.search(sicht, m.end())
    return m.start(), m.end(), (nxt.start() if nxt else len(body)), nxt is not None


def abschnitt_text(body):
    """Roher Inhalt des Abschnitts (mit Kommentaren, getrimmt) oder None."""
    f = abschnitt_finden(body or "")
    return None if f is None else body[f[1]:f[2]].strip()


def altes_datum(body):
    """(datum_iso_oder_None, fall) mit fall in {'a', 'b', 'c'}.
    Abschnitt lesbar = a. Abschnitt da, aber unlesbar = b (erstes Datum darin) oder c (keins).
    Kein Abschnitt: erstes Datum der ersten Zeile mit "Review" = b, sonst c."""
    body = body or ""
    abschnitt = park_wiedervorlage._abschnitte(body).get("review-datum", "")
    art, d = park_wiedervorlage._github_review(abschnitt)
    if art is None:
        return d.isoformat(), "a"
    if abschnitt_finden(body) is not None:
        m = _ISO_RE.search(abschnitt)
        return (m.group(0), "b") if m else (None, "c")
    for zeile in body.splitlines():
        if "review" in zeile.lower():
            m = _ISO_RE.search(zeile)
            if m:
                return m.group(0), "b"
            break                                   # erste Review-Zeile ohne Datum -> (c)
    return None, "c"


def body_umschreiben(body, neu):
    """Body mit `neu` im Abschnitt `## Review-Datum` (den der Park-Leser liest); sonst
    Abschnitt am Ende angehaengt. Uebriger Text bleibt Byte fuer Byte, CRLF bleibt."""
    body = body or ""
    eol = "\r\n" if "\r\n" in body else "\n"
    f = abschnitt_finden(body)
    if f is not None:
        kopf_start, kopf_ende, ende, hat_nxt = f
        kopf = body[kopf_start:kopf_ende]
        if not kopf.endswith("\n"):
            kopf += eol
        inhalt = body[kopf_ende:ende]
        rest = inhalt[len(inhalt.rstrip()):]        # Leerraum nach dem Inhalt behalten
        if "\n" not in rest:
            rest = eol + (eol if hat_nxt else "")
        return body[:kopf_start] + kopf + neu + rest + body[ende:]
    neu_block = "## Review-Datum" + eol + neu + eol
    if body and not body.endswith("\n"):
        body += eol
    if body and not body.endswith(eol + eol):
        body += eol
    return body + neu_block


def _sicherung(body):
    """Roher Abschnittsinhalt als Code-Block (Zeilen fuer den Kommentar), wenn der Abschnitt
    mehr als genau ein Datum enthaelt; sonst []."""
    roh = abschnitt_text(body)
    if not roh or re.fullmatch(_ISO_RE.pattern, roh):
        return []
    zaun = "```"
    while zaun in roh:
        zaun += "`"
    return ["Alter Abschnittsinhalt (getrimmt, Zeilenenden als LF):", zaun, roh.replace("\r\n", "\n"), zaun]


def kommentar_text(heute, alt, neu, herkunft, sicherung=()):
    return "\n".join([
        f"{PRAEFIX} · Bezugstag: {heute.isoformat()} · altes Review-Datum: {alt or 'keins'} "
        f"· neues Review-Datum: {neu}",
        herkunft,
        "Das alte Review-Datum steht hier zur Rückholung.",
        *sicherung,
    ]) + "\n"


def vorhandener_kommentar(ticket):
    """'kein' ohne Neutaktungs-Kommentar; sonst (neues_datum_iso, bezugstag_iso) des
    juengsten, jeweils None wenn nicht lesbar."""
    neut = [k for k in (ticket.get("comments") or [])
            if (k.get("body") or "").lstrip().startswith(PRAEFIX)]
    if not neut:
        return "kein"
    jung = max(neut, key=lambda k: str(k.get("createdAt") or ""))
    erste = (jung.get("body") or "").lstrip().splitlines()[0]
    m = _NEU_RE.search(erste)
    b = tempo_ableitung._BEZUGSTAG_RE.search(erste)
    return (m.group(1) if m else None, b.group(1) if b else None)


def planen(ticket, heute, neu, herkunft):
    """Plan je Ticket: dict mit nummer, alt, neu, fall, kommentar (Text|None), body (Text|None)."""
    nr = ticket.get("number")
    if len(ticket.get("comments") or []) >= COMMENT_LIMIT - 1:      # mit unserem Kommentar waeren es 100
        raise tempo_ableitung.Abbruch(
            f"#{nr}: {len(ticket.get('comments'))} Kommentare im Abruf (Grenze {COMMENT_LIMIT}) "
            "- Wiederanlauf nicht prüfbar")
    body = ticket.get("body") or ""
    alt, fall = altes_datum(body)
    vorh = vorhandener_kommentar(ticket)
    if vorh == "kein":
        komm = kommentar_text(heute, alt, neu, herkunft, _sicherung(body))
        ziel = neu
    else:
        ziel, bezug = vorh
        if ziel is None or bezug is None:
            raise tempo_ableitung.Abbruch(
                f"#{nr}: Neutaktungs-Kommentar ohne lesbares neues Review-Datum/Bezugstag")
        komm = None
        if bezug != heute.isoformat():
            raise tempo_ableitung.Abbruch(
                f"#{nr}: frühere Neutaktung vorhanden (Kommentar-Bezugstag {bezug}, heute "
                f"{heute.isoformat()}), Router entscheidet")
    neuer_body = body_umschreiben(body, ziel)
    if neuer_body == body:
        neuer_body = None
    if komm is None:
        fall = "nachzug" if neuer_body is not None else "bereits"
    return {"nummer": nr, "alt": alt, "neu": ziel, "fall": fall,
            "kommentar": komm, "body": neuer_body}


# ---------------------------------------------------------------------------
# Lauf
# ---------------------------------------------------------------------------
def lauf(heute, schreiben=False, nur=None, ausgabe=print):
    m = tempo_ableitung.Messung(
        heute, tempo_ableitung._tickets_holen(
            heute - datetime.timedelta(days=tempo_ableitung.FENSTER_TAGE)))
    if m.tage < 1:
        raise tempo_ableitung.Abbruch(
            f"Abstand {m.tage} Tage: neues Review-Datum wäre heute und sofort fällig "
            "(Park-Leser: review <= Stichtag) - nichts geschrieben")
    neu = (heute + datetime.timedelta(days=m.tage)).isoformat()
    herkunft = (f"Herkunft: {m.herkunft()}; 80 %-Quantil {m.tage} Tage (Rohwert "
                f"{tempo_ableitung._komma(m.roh)}), Median {tempo_ableitung._komma(m.median)} Tage")
    tickets = _abruf_parks()
    gesamt = len(tickets)
    if nur is not None:
        tickets = [t for t in tickets if t.get("number") in nur]
    tickets.sort(key=lambda t: t.get("number") or 0)
    ausgabe(f"Neutaktung · {'SCHREIBEN' if schreiben else 'Probelauf'} · Bezugstag "
            f"{heute.isoformat()} · Abstand {m.tage} Tage · neues Review-Datum {neu}")
    ausgabe(herkunft)
    zaehl = {"a": 0, "b": 0, "c": 0, "nachzug": 0, "bereits": 0}
    n_komm = n_body = 0
    plaene = [(t, planen(t, heute, neu, herkunft)) for t in tickets]   # erst alles planen
    for t, p in plaene:
        zaehl[p["fall"]] += 1
        aktion = []
        if p["kommentar"] is not None:
            aktion.append("Kommentar")
            n_komm += 1
        if p["body"] is not None:
            aktion.append("Body ersetzen" if abschnitt_finden(t.get("body") or "") is not None
                          else "Body anhängen")
            n_body += 1
        ausgabe(f"#{p['nummer']} · alt {p['alt'] or 'keins'} · neu {p['neu']} · Fall {p['fall']}"
                f" · {' + '.join(aktion) if aktion else 'nichts zu tun'}")
    if schreiben:
        for _t, p in plaene:                        # dann schreiben, erster Fehler bricht ab
            try:
                if p["kommentar"] is not None:
                    import absender_vormerkung
                    _gh_schreiben(["issue", "comment", str(p["nummer"])],
                                  absender_vormerkung.mit_sitzungsmarke(p["kommentar"]))
                if p["body"] is not None:
                    _gh_schreiben(["issue", "edit", str(p["nummer"])], p["body"])
            except RuntimeError as exc:
                raise tempo_ableitung.Abbruch(f"Schreibfehler bei #{p['nummer']}: {exc}") from exc
    ausgabe(f"Summen: {len(tickets)} Tickets (Abruf gesamt {gesamt}) · Fall a {zaehl['a']} · "
            f"Fall b {zaehl['b']} · Fall c {zaehl['c']} · Body-Nachzug {zaehl['nachzug']} · bereits {zaehl['bereits']} · "
            f"Kommentare {n_komm} · Body-Änderungen {n_body}"
            + ("" if schreiben else " · nichts geschrieben (Probelauf)"))
    return 0


def _nur_arg(wert):
    try:
        nummern = {int(x) for x in wert.split(",") if x.strip()}
    except ValueError:
        raise argparse.ArgumentTypeError(f"keine Ticketnummern: {wert!r}")
    if not nummern:
        raise argparse.ArgumentTypeError(f"keine Ticketnummer angegeben: {wert!r}")
    return nummern


def main(argv=None):
    ap = argparse.ArgumentParser(description="Geparkte Tickets neu takten (Probelauf ohne "
                                 "--schreiben).")
    ap.add_argument("--heute", type=tempo_ableitung._datum_arg, default=None)
    ap.add_argument("--schreiben", action="store_true", help="wirklich schreiben")
    ap.add_argument("--nur", type=_nur_arg, default=None, help="Ticketnummern, kommagetrennt")
    args = ap.parse_args(argv)
    heute = args.heute if args.heute is not None else datetime.date.today()
    try:
        return lauf(heute, args.schreiben, args.nur)
    except tempo_ableitung.Abbruch as exc:
        print(f"ABBRUCH: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
