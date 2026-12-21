#!/usr/bin/env python3
"""park_wiedervorlage — Wiedervorlage geparkter Einträge (SYS-PARK-WIEDERVORLAGE-01 W-PW-1).

Laien-Ebene: Wer etwas parkt, schreibt ein Wiedervorlage-Datum dazu. Dieses
Werkzeug liest alle geparkten Einträge und sagt, welche ihr Datum erreicht haben
(`review_faellig`), bei welchen das Datum fehlt (`review_fehlt`) oder nicht
lesbar ist (`review_unlesbar`) und wo der Auslöser fehlt (`ausloeser_fehlt`).
Es entparkt nichts und schreibt nichts — es macht nur sichtbar.

Technik-Ebene (Vertrag: archivierter Bauplan SYS-PARK-WIEDERVORLAGE-01,
§B1/§B2/§B4):

    wiedervorlage(repo_root, stichtag, *, leser=None, gh_abruf=None, alle=False) -> dict   # reine Funktion
      {"stichtag": "JJJJ-MM-TT",
       "quellen":  [{"pfad", "status": "gelesen"|"unlesbar", "grund"}],
       "eintraege":[{"art", "quelle", "datei", "zeile", "id",
                     "review", "tage_ueber", "ausloeser"}],
       "parks":    [{"quelle", "datei", "zeile", "id", "review", "ausloeser"}]}   # nur mit alle=True

`eintraege` trägt je Art `review_faellig` · `review_fehlt` · `review_unlesbar` · `ausloeser_fehlt`

Quellen (§B1): `⏸`-Zellen der
`Status`-Spalte in den Hans-Übersicht-Tabellen der Baupläne unter
der Vorhaben-Ablage, Tiefe `<bereich>/<nr>-<name>/` (ohne Archiv) · das Park-Register
`docs/referenz/REFERENZ_Park-Register.md` (Hans-Entscheid E1) · offene
GitHub-Tickets mit Marke `geparkt` (Issue-Vorlage `.github/ISSUE_TEMPLATE/geparkt.md`,
W-TS-9 T2): Review-Datum und Auslöser stehen als Abschnitte `## Review-Datum` und
`## Auslöser` im Ticket-Text. Abruf über den injizierbaren `gh_abruf`. Funktions-Standard: `gh_abruf=None` = GitHub wird
nicht gelesen; CLI-Standard (ohne `--root`): `gh_abruf_standard` (`gh issue list`). Ein
fehlgeschlagener Abruf bricht LAUT ab (`GhFehler`), er wird nie zur stillen Lücke.

Die Ticketzeilen im Papier `RENOVATION_PLAN` sind keine Quelle mehr (W-TS-10 T5,
Etappe E4.2): die Papier-Parks sind als GitHub-Ticket umgezogen oder per Hans-Abnahme ohne Ticket
geblieben (archiviertes MEMO_W-TS-10_T5_Verbleib); die eingefrorenen Zeilen würden
jeden umgezogenen Park doppelt melden. Bauplan- und Register-Quelle bleiben.

Reihenfolge der Quellen in `quellen`/`eintraege`: Bauplan · Park-Register · GitHub-Tickets
(nur mit `gh_abruf`).

Leseregel je Quelle (§B2): Der Bauplan liest das Datum ausschließlich über
`papier_check._F3_REVIEW_RE` (`Review JJJJ-MM-TT`). Das Park-Register liest es
ausschließlich über die eigene, eng gefasste Regel `_REGISTER_REVIEW_RE`
(`Review-Datum **JJJJ-MM-TT**`, Fettschrift optional) in der Spalte
„Review-Trigger". Kein toleranter Datums-Leser allgemein.

Schwellen (keine stillen Limits, §B2): fällig ab Review-Tag (Datum ≤ Stichtag,
Hans-Entscheid E3), Vorlauf 0 Tage. Auslöser-Eintritt wird nicht beurteilt
(Freitext) — der Auslöser-Text wird nur mit ausgegeben.

Leser (W-PW-2): ALLE Quellen kommen über EINEN Leser (`lies(rel)` + `liste(dir_rel)`).
Standard (`leser=None`) ist `DateisystemLeser(repo_root)` — das bisherige Verhalten,
Vertrag §B4 und CLI unverändert. Ein Aufrufer mit anderer Lesewurzel (früheres Orient-Skript:
veröffentlichter Stand auf `main`) reicht seinen Leser herein; Parser und Regeln
bleiben dieselben.

Systemgrenze (laut, nicht still): eine nicht lesbare Quelle wird ein
`quellen`-Eintrag mit `status="unlesbar"` und Grund — kein Absturz.

`--alle` (nur mit `--json`) fügt den Schlüssel `parks` hinzu (alle gelesenen Parks ohne Filter).

CLI: `python scripts/park_wiedervorlage.py [--stichtag JJJJ-MM-TT] [--json [--alle]] [--root PFAD] [--github]`
GitHub-Tickets werden gelesen, wenn `--root` fehlt (Standard) oder `--github` gesetzt ist; mit
`--root` allein bleibt der Lauf rein dateibasiert (Hinweis auf stderr). Exit 0 bei Lauf ohne
Fehler (eine Meldung ist kein Fehler), 1 wenn der GitHub-Abruf scheitert (laut, ohne Netz),
2 bei Aufruffehler.
"""

import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# Wiederverwendung (Import, keine Kopie) — Importvertrag in
# tests/test_park_wiedervorlage.py, damit eine Umbenennung laut rot wird.
from papier_check import (  # noqa: E402
    _F3_REVIEW_RE, _AUSLOESER_RE, _ausloeser_fehlt,
    _hans_uebersicht_bereich, _sektion_tabellen,
)
import papier_pfade  # noqa: E402
from papier_pfade import ist_papier_bauplan  # noqa: E402
from hygiene_checks import _check22_parse_register  # noqa: E402

ART_FAELLIG = "review_faellig"
ART_FEHLT = "review_fehlt"
ART_UNLESBAR = "review_unlesbar"
ART_AUSLOESER = "ausloeser_fehlt"
ARTEN = (ART_FAELLIG, ART_FEHLT, ART_UNLESBAR, ART_AUSLOESER)

QUELLE_BAUPLAN = "bauplan"
QUELLE_REGISTER = "park_register"
QUELLE_GITHUB = "github_ticket"

#: GitHub-Abruf (W-TS-9 T2): Marke und Höchstzahl. Wert 200 = bewusste Obergrenze des
#: `gh issue list --limit` (gh-Standard wäre 30 und würde still abschneiden); erreicht der
#: Abruf sie, bricht das Werkzeug laut ab statt unvollständig zu melden.
GH_MARKE = "geparkt"
GH_MARKE_HANS = "wartet-auf-hans"
GH_LIMIT = 200
GH_QUELLE_PFAD = "github:issues?label=geparkt&state=open"

# Die Baupläne liegen in der neuen Vorhaben-Tiefe <bereich>/<nr>-<name>/ (E5e-1b: der Altform-Ordner
# `bauplaene/` ist abgeschafft); `Leser.liste_vorhaben()` liefert sie, Muster aus `papier_pfade`.
REGISTER_REL = "docs/referenz/REFERENZ_Park-Register.md"

#: Register-eigene Leseregel (§B2) — NUR für das Park-Register. Fettschrift
#: um das Datum optional; `Review-Datum` mit Bindestrich, kein Doppelpunkt.
_REGISTER_REVIEW_RE = re.compile(r"Review-Datum\s+\**\s*(\d{4}-\d{2}-\d{2})\s*\**")
#: Spalten-Index „Review-Trigger" in der Register-Tabelle (Form-Abschnitt in
#: REFERENZ_Park-Register.md: ID | Fähigkeit | geparkt in Welle | Fundort heute
#: | Status | Review-Trigger). Status-Index steckt in `_check22_parse_register`.
_REGISTER_SPALTE_REVIEW = 5
_DATUM_IN_TREFFER_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _datum(text):
    """`JJJJ-MM-TT` → date, oder None bei unmöglichem Datum (z.B. 2026-13-40)."""
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def _ausloeser_text(feld):
    """Das `·`-Segment, das den Auslöser trägt (getrimmt), sonst None."""
    for seg in str(feld).split("·"):
        if _AUSLOESER_RE.search(seg):
            return seg.strip()
    return None


def _review_aus_feld(feld):
    """Bauplan-Leseregel: (art_oder_None, review_date_oder_None).

    Treffer `_F3_REVIEW_RE` mit gültigem Datum → (None, date) — Fälligkeit
    entscheidet der Aufrufer. Kein Wort `review` → `review_fehlt`. Wort da,
    aber Muster trifft nicht oder Datum unmöglich → `review_unlesbar`."""
    m = _F3_REVIEW_RE.search(feld)
    if m:
        d = _datum(_DATUM_IN_TREFFER_RE.search(m.group(0)).group(0))
        return (None, d) if d is not None else (ART_UNLESBAR, None)
    if "review" in feld.lower():
        return (ART_UNLESBAR, None)
    return (ART_FEHLT, None)


def _register_review(feld):
    """Register-Leseregel (§B2), dieselbe Rückgabe-Form wie `_review_aus_feld`."""
    m = _REGISTER_REVIEW_RE.search(feld)
    if m:
        d = _datum(m.group(1))
        return (None, d) if d is not None else (ART_UNLESBAR, None)
    if "review" in feld.lower():
        return (ART_UNLESBAR, None)
    return (ART_FEHLT, None)


class GhFehler(RuntimeError):
    """GitHub-Abruf gescheitert (kein gh, kein Netz, Fehlantwort, Limit erreicht)."""


class GhMarkeFehlt(GhFehler):
    """Marke `geparkt` ist auf GitHub nicht angelegt (kein Netz-/gh-Fehler)."""


#: Fehlertext von gh bei fehlender Marke. Beleg: echtes gh (2026-10-26) antwortet auf eine
#: unbekannte Marke mit `[]` und Exit 0 (Marke fehlt = 0 Tickets, kein Fehler); der Text-Treffer
#: fängt zusätzlich Versionen, die „label … not found" melden. Netz-/Auth-Fehler passen NICHT.
_MARKE_FEHLT_RE = re.compile(r"label.{0,80}not found|not found.{0,80}label|unknown label", re.I | re.S)


def gh_abruf_standard(cwd=None, marke=GH_MARKE):
    """Echter Abruf: offene Tickets mit der Marke (Vorgabe `geparkt`) → Liste von
    `{"number", "title", "body", "url", "labels"}`. Jeder Fehler wird `GhFehler` mit Grund."""
    cmd = ["gh", "issue", "list", "--label", marke, "--state", "open",
           "--limit", str(GH_LIMIT), "--json", "number,title,body,url,labels"]
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    except OSError as exc:
        raise GhFehler(f"gh nicht startbar ({exc})") from exc
    if p.returncode != 0:
        if _MARKE_FEHLT_RE.search(p.stderr or p.stdout or ""):
            raise GhMarkeFehlt((p.stderr or p.stdout).strip())
        raise GhFehler(f"gh issue list Exit {p.returncode}: {(p.stderr or p.stdout).strip()}")
    try:
        daten = json.loads(p.stdout)
    except ValueError as exc:
        raise GhFehler(f"gh-Antwort kein JSON ({exc})") from exc
    if not isinstance(daten, list):
        raise GhFehler("gh-Antwort ist keine Liste")
    if len(daten) >= GH_LIMIT:
        raise GhFehler(f"Limit erreicht ({GH_LIMIT} Tickets) - Abruf könnte unvollständig sein")
    return daten


_KOMMENTAR_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_ABSCHNITT_RE = re.compile(r"^##[ \t]+(.+?)[ \t]*$", re.MULTILINE)
_ISO_DATUM_RE = re.compile(r"(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])")


def _abschnitte(body):
    """Ticket-Text → {Überschrift(klein): Text ohne HTML-Kommentare, getrimmt}."""
    text = _KOMMENTAR_RE.sub("", body or "")
    treffer = list(_ABSCHNITT_RE.finditer(text))
    out = {}
    for i, m in enumerate(treffer):
        ende = treffer[i + 1].start() if i + 1 < len(treffer) else len(text)
        out[m.group(1).strip().lower()] = text[m.end():ende].strip()
    return out


def _github_review(abschnitt):
    """Leseregel Ticket-Abschnitt `Review-Datum`: genau ein `JJJJ-MM-TT`.
    Rückgabe wie `_review_aus_feld`: (art_oder_None, date_oder_None)."""
    if not abschnitt:
        return (ART_FEHLT, None)
    treffer = _ISO_DATUM_RE.findall(abschnitt)
    if len(treffer) != 1:                         # keins, mehrere oder eingebettete Ziffern
        return (ART_UNLESBAR, None)
    d = _datum(treffer[0])
    return (None, d) if d is not None else (ART_UNLESBAR, None)


def _github_tickets(gh_abruf, stichtag, quellen, parks=None):
    tickets = gh_abruf()                          # GhFehler bleibt laut (kein Verschlucken)
    quellen.append({"pfad": GH_QUELLE_PFAD, "status": "gelesen", "grund": None})
    out = []
    for t in tickets:
        abs_ = _abschnitte(t.get("body"))
        ausl = abs_.get("auslöser") or abs_.get("ausloeser") or abs_.get("trigger") or ""
        art, review = _github_review(abs_.get("review-datum", ""))
        eid = "#%s" % t.get("number")
        sicht = {"quelle": QUELLE_GITHUB, "datei": t.get("url") or eid, "zeile": None,
                 "id": eid, "review": review.isoformat() if review else None,
                 "ausloeser": ausl or None}
        if parks is not None:
            parks.append(dict(sicht))
        if art is not None:
            out.append(dict(sicht, art=art, tage_ueber=None))
        elif review <= stichtag:                  # E3: fällig ab Review-Tag
            out.append(dict(sicht, art=ART_FAELLIG, tage_ueber=(stichtag - review).days))
        if not ausl:
            out.append(dict(sicht, art=ART_AUSLOESER, tage_ueber=None))
    return out


def _eintraege_fuer(quelle, datei, zeile, eid, feld, stichtag, *, review_regel,
                    ausloeser_pruefen, ausloeser, parks=None):
    """Alle Meldungen EINES geparkten Eintrags (je Art ein Datensatz).

    `parks` (nur mit `--alle`): Sammelliste; jeder gelesene Park bekommt einen Datensatz,
    ob mit oder ohne Meldung."""
    art, review = review_regel(feld)
    if parks is not None:
        parks.append({"quelle": quelle, "datei": datei, "zeile": zeile, "id": eid,
                      "review": review.isoformat() if review else None,
                      "ausloeser": ausloeser})

    def satz(a, tage=None):
        return {"art": a, "quelle": quelle, "datei": datei, "zeile": zeile, "id": eid,
                "review": review.isoformat() if review else None,
                "tage_ueber": tage, "ausloeser": ausloeser}

    out = []
    if art is not None:
        out.append(satz(art))
    elif review <= stichtag:                       # E3: fällig ab Review-Tag
        out.append(satz(ART_FAELLIG, (stichtag - review).days))
    if ausloeser_pruefen and _ausloeser_fehlt(feld):
        out.append(satz(ART_AUSLOESER))
    return out


class DateisystemLeser:
    """Standard-Leser: Dateien unter einer Ordner-Wurzel.

    Leser-Vertrag (für jeden Leser gleich):
      lies(rel)       -> Text · None = Datei gibt es nicht · Ausnahme = nicht lesbar
      liste_vorhaben() -> repo-relative `.md`-Pfade der Tiefe
                         Vorhaben-Tiefe <bereich>/<nr>-<name>/ (Gültigkeit: `papier_pfade.vorhaben_ordner`)
    """

    def __init__(self, root):
        self.root = os.fspath(root)

    def lies(self, rel):
        with open(os.path.join(self.root, rel), encoding="utf-8") as fh:
            return fh.read()

    def liste_vorhaben(self):
        treffer = sorted(p for g in papier_pfade.vorhaben_neu_globs()
                         for p in glob.glob(os.path.join(self.root, g)))
        rels = (os.path.relpath(p, self.root).replace(os.sep, "/") for p in treffer)
        return [r for r in rels if papier_pfade.vorhaben_ordner(r) is not None]


def _lies(leser, rel):
    """(text, None) oder (None, grund) — Systemgrenze Leser (Dateisystem, git, …).

    Bewusst `Exception`: der Leser ist austauschbar, seine Fehlerklassen sind es
    auch (OSError/UnicodeDecodeError vom Dateisystem, RuntimeError von main_read).
    Jeder Lesefehler wird zur LAUTEN `unlesbar`-Quelle mit Grund, nie verschluckt."""
    try:
        text = leser.lies(rel)
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if text is None:
        return None, "nicht vorhanden"
    return text, None


def _status_spalte(kopf):
    """Index der `Status`/`Zustand`-Spalte (wie früher `papier_check.check_k`, entfallen mit W-ABBAU-6) oder None."""
    for ci, h in enumerate(kopf):
        if re.sub(r"[*_`\s]", "", h).lower() in ("status", "zustand"):
            return ci
    return None


def _id_spalte(kopf):
    """Index der `Welle`-Spalte, sonst 0. Grund: Tabellen der Form
    `Phase | Welle | … | Status` tragen die Kennung in der zweiten Spalte —
    mit Spalte 0 hätten zwei Zeilen derselben Phase dieselbe `id` (Vertrag §B4:
    `(quelle, datei, id, art)` eindeutig)."""
    for ci, h in enumerate(kopf):
        if re.sub(r"[*_`\s]", "", h).lower() == "welle":
            return ci
    return 0


def park_zeilen_im_text(text):
    """Park-Zellen der Hans-Übersicht als Liste: zeile, id, zelle, review, art.

    `review` ist date oder None; `art` ist die vorhandene Review-Leseart
    (review_fehlt/review_unlesbar) oder None. Keine Fälligkeitsentscheidung.
    """
    bereich = _hans_uebersicht_bereich(text)
    if bereich is None:
        return []
    out = []
    zeilen = text.splitlines()
    von = text[:bereich[0]].count("\n")
    bis = text[:bereich[1]].count("\n") + 1
    for blk in _sektion_tabellen(zeilen, von, bis):
        sc = _status_spalte(blk["kopf"])
        if sc is None:
            continue
        ic = _id_spalte(blk["kopf"])
        for zno, cells in blk["daten"]:
            if sc >= len(cells) or "⏸" not in cells[sc]:
                continue  # Hybrid ✅+⏸: der ⏸-Anteil zählt
            zelle = cells[sc]
            eid = re.sub(r"[*_`]", "", cells[ic] if ic < len(cells) else "").strip()
            art, review = _review_aus_feld(zelle)
            out.append({"zeile": zno, "id": eid, "zelle": zelle,
                        "review": review, "art": art})
    return out


def _bauplaene(leser, stichtag, quellen, parks=None):
    dateien = []
    out = []
    try:                                  # Systemgrenze Leser, wie `_lies`: Fehler laut, nie stille Lücke
        dateien += list(leser.liste_vorhaben())
    except Exception as exc:
        quellen.append({"pfad": papier_pfade.VORHABEN_ROOT + "/<bereich>/<nr>-<name>",
                        "status": "unlesbar", "grund": f"{type(exc).__name__}: {exc}"})
    # Nur die oberste Ebene je Ordner: das Archiv (und jeder andere Unterordner) bleibt draußen.
    for rel in dateien:
        if not ist_papier_bauplan(rel):
            continue
        text, grund = _lies(leser, rel)
        quellen.append({"pfad": rel, "status": "unlesbar" if grund else "gelesen",
                        "grund": grund})
        if text is None:
            continue
        for park in park_zeilen_im_text(text):
            out += _eintraege_fuer(QUELLE_BAUPLAN, rel, park["zeile"], park["id"],
                                   park["zelle"], stichtag,
                                   review_regel=_review_aus_feld,
                                   ausloeser_pruefen=True,
                                   ausloeser=_ausloeser_text(park["zelle"]), parks=parks)
    return out


def _register(leser, stichtag, quellen, parks=None):
    text, grund = _lies(leser, REGISTER_REL)
    quellen.append({"pfad": REGISTER_REL, "status": "unlesbar" if grund else "gelesen",
                    "grund": grund})
    if text is None:
        return []
    zeilen = text.splitlines()
    out = []
    for e in _check22_parse_register(text):
        if e["status"] != "geparkt":
            continue
        cells = [c.strip() for c in zeilen[e["zeile"] - 1].strip().strip("|").split("|")]
        feld = cells[_REGISTER_SPALTE_REVIEW]     # ≥ 6 Zellen garantiert der Parser
        # Register hat keine Auslöser-Form: die Spalte „Review-Trigger" IST der Auslöser.
        out += _eintraege_fuer(QUELLE_REGISTER, REGISTER_REL, e["zeile"], e["id"], feld,
                               stichtag, review_regel=_register_review,
                               ausloeser_pruefen=False, ausloeser=feld, parks=parks)
    return out


def wiedervorlage(repo_root, stichtag, *, leser=None, gh_abruf=None, alle=False):
    """Reine Funktion (§B4). Liest nur, schreibt nie; Netz nur über einen übergebenen `gh_abruf`.

    `stichtag` ist PFLICHT (`datetime.date`) — kein verstecktes `date.today()`.
    `leser=None` → `DateisystemLeser(repo_root)` (kein git). Ein übergebener
    Leser liefert ALLE Quellen; `repo_root` wird dann nicht gelesen.
    `gh_abruf=None` → GitHub-Tickets werden NICHT gelesen (bisheriges Verhalten, kein Netzzugriff);
    ein Aufrufer (CLI) reicht `gh_abruf_standard` oder eine Attrappe herein. Scheitert der
    Abruf, steigt `GhFehler` auf — laut, nicht als stille Lücke.
    `alle=True` (W1-E3b) fügt den Schlüssel `parks` hinzu: alle gelesenen Parks ohne Filter;
    ohne `alle` bleibt das Ergebnis unverändert."""
    if not isinstance(stichtag, datetime.date) or isinstance(stichtag, datetime.datetime):
        raise TypeError(f"stichtag muss datetime.date sein, nicht {type(stichtag).__name__}")
    if leser is None:
        leser = DateisystemLeser(repo_root)
    quellen = []
    parks = [] if alle else None
    eintraege = (_bauplaene(leser, stichtag, quellen, parks)
                 + _register(leser, stichtag, quellen, parks))
    if gh_abruf is not None:
        eintraege += _github_tickets(gh_abruf, stichtag, quellen, parks)
    erg = {"stichtag": stichtag.isoformat(), "quellen": quellen, "eintraege": eintraege}
    if alle:
        erg["parks"] = parks
    return erg


def fall_id(eintrag):
    """Andock-Kennung für W-PW-3 (§B4): Quelle + Fundstelle + Art + Review-Datum.
    `zeile` bewusst NICHT Teil der Kennung (verrutschte Zeile ≠ neue Meldung)."""
    return ["park", eintrag["quelle"], eintrag["datei"], eintrag["id"],
            eintrag["art"], eintrag["review"]]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
_ART_TITEL = {
    ART_FAELLIG: "Wiedervorlage fällig",
    ART_FEHLT: "Review-Datum fehlt",
    ART_UNLESBAR: "Review-Datum unlesbar",
    ART_AUSLOESER: "Auslöser fehlt",
}


def _text_ausgabe(erg):
    zeilen = [f"Park-Wiedervorlage · Stichtag {erg['stichtag']}"]
    gelesen = sum(1 for q in erg["quellen"] if q["status"] == "gelesen")
    unlesbar = [q for q in erg["quellen"] if q["status"] == "unlesbar"]
    zeilen.append(f"Quellen: {gelesen} gelesen, {len(unlesbar)} unlesbar")
    for q in unlesbar:
        zeilen.append(f"  ! unlesbar: {q['pfad']} — {q['grund']}")
    for art in ARTEN:
        treffer = [e for e in erg["eintraege"] if e["art"] == art]
        zeilen.append("")
        zeilen.append(f"## {_ART_TITEL[art]} ({len(treffer)})")
        for e in treffer:
            ort = f"{e['datei']}:{e['zeile']}" if e["zeile"] is not None else e["datei"]
            kopf = f"  - [{e['quelle']}] {e['id']} · {ort}"
            if e["review"]:
                kopf += f" · Review {e['review']}"
            if e["tage_ueber"] is not None:
                kopf += f" · {e['tage_ueber']} Tag(e) über"
            zeilen.append(kopf)
            if art == ART_FAELLIG and e["ausloeser"]:
                zeilen.append("      ↳ " + e["ausloeser"])
    return "\n".join(zeilen)


def _stichtag_arg(wert):
    try:
        return datetime.date.fromisoformat(wert)
    except ValueError:
        raise argparse.ArgumentTypeError(f"kein Datum JJJJ-MM-TT: {wert!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Wiedervorlage geparkter Einträge (liest nur, schreibt nie).")
    ap.add_argument("--stichtag", type=_stichtag_arg, default=None,
                    help="Vergleichstag JJJJ-MM-TT (Standard: heute)")
    ap.add_argument("--json", action="store_true", help="Ausgabe als JSON (Vertrag §B4)")
    ap.add_argument("--root", default=None,
                    help="Repo-Wurzel (Standard: Wurzel dieses Skripts)")
    ap.add_argument("--github", action="store_true",
                    help="GitHub-Tickets mit Marke `geparkt` auch bei gesetztem --root lesen")
    ap.add_argument("--alle", action="store_true",
                    help="nur mit --json: zusätzlicher Schlüssel `parks` mit allen gelesenen Parks")
    args = ap.parse_args(argv)                       # Aufruffehler → Exit 2 (argparse)
    if args.alle and not args.json:
        ap.error("--alle gilt nur mit --json")
    root_explizit = args.root is not None
    root = args.root if root_explizit else os.path.dirname(_HERE)
    if not os.path.isdir(root):
        ap.error(f"--root ist kein Ordner: {root}")
    stichtag = args.stichtag if args.stichtag is not None else datetime.date.today()
    gh_abruf = None
    if args.github or not root_explizit:
        def gh_abruf():
            return gh_abruf_standard(cwd=root)
    else:
        print("Hinweis: GitHub-Tickets nicht gelesen (--root gesetzt; --github liest sie).",
              file=sys.stderr)
    try:
        erg = wiedervorlage(root, stichtag, gh_abruf=gh_abruf, alle=args.alle)
    except GhMarkeFehlt:
        print("Hinweis: Marke 'geparkt' auf GitHub noch nicht angelegt - keine Park-Tickets gelesen.",
              file=sys.stderr)
        erg = wiedervorlage(root, stichtag, alle=args.alle)
    except GhFehler as exc:
        print(f"ABBRUCH: GitHub-Abruf gescheitert - {exc}", file=sys.stderr)
        return 1
    if hasattr(sys.stdout, "reconfigure"):           # Systemgrenze: Windows-Konsole cp1252
        sys.stdout.reconfigure(encoding="utf-8")
    if args.json:
        print(json.dumps(erg, ensure_ascii=False, indent=2))
    else:
        print(_text_ausgabe(erg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
