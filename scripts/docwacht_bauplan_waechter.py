"""Pruef-Kern fuer Baupläne (SYS-DOCWACHT-01, BW-2) und Messlauf (BW-3).

Der Kern liest EINEN Bauplan (oder ein Haupt-/Wellen-Paar) und liefert Befunde
`{regel, datei, zeile, detail, art}`. Er entscheidet NIE ueber das Anhalten
(BW-2b): `pruefe_plan`/`pruefe_paar` liefern nur Listen, der CLI-Aufruf endet
auch mit Befunden mit Exit 0. `docwacht_tor` haelt bei `HALT_FREIGABE`
(R2/R3/R4/R5b/R5c/R9); nur R6/R7/R8 (`MELDE_FREIGABE`) melden mit
`MELDE_PRAEFIX` und ergeben `weiter`. Ausfall ohne harten Fund ergibt
`nicht_geprueft`; ein harter Fund gewinnt, alle Zeilen bleiben sichtbar.

Wiederverwendung statt zweiter Pruefer-Implementierung (Bauplan A1 = A):
   - R1  `gate_vorflug.doc_form_pflicht_defekte` + `hygiene_checks.vision_anker_status`
         + `gate_vorflug.zielfaden_defekte` am Verweis-Ziel (Audit R1)
  - R2/R3  `papier_check.check_k` (eine Implementierung; siehe `_check_k`)
  - R4  neu (Abschnitts-Reihenfolge ueber die vorhandenen Abschnitts-Muster)
  - R5  Praesenz der drei Kurzfelder und der Zeile `**Ziel-Abnahme:**`; der
        Zustand der Ziel-Abnahme meldet allein `hygiene_checks` Check 24 (D3)
  - R6  `gate_vorflug.wellen_hauptplan`
  - R7/R8  neu ueber zwei Papiere; Zaehler `bauplan_lookup.zaehle_welle_fortschritt`
  - R9  `bauplan_lookup._iter_tables`/`_tabellen_signatur_ok` + kanonische Spalten
  - R10  Dateigroesse, KEINE Schwelle
  - R11  neu (Ueberschriften-Muster, Hinweis)
  - R12  `hygiene_checks.hans_ebene_befunde` (Baupläne und Konzepte)
  - R13  Kopf-Laenge aus Check K (`K-hinweis`) + Kurzfeld-/Zell-Laenge neu
  - R14  verworfen (Router-Entscheid nach Handprobe: 20 von 20 Fehlalarme); kein Emitter,
         Messlauf weist den Status in `regel_status` aus
  - R16  E4-Nachbesserung (#4809, Hans 2026-12-18): je offener Etappe (Kennung der Tabellenzeile)
         fehlt im Ebene-B-Abschnitt die Zeile `**Passt in eine Sitzung:**`; nur Hinweis, hält nie (nicht in `HALT_FREIGABE`)
   - R17  Park-Datum jenseits des gemessenen Tempo-Abstands: Vorschlagsdatum;
          Messfehler ausdrücklich ungemessen; nur Hinweis, hält nie
 R15 ist nicht freigegeben und nicht Teil dieses Moduls. Reha SYS-SCHLANK-01
E2b (Hans 2026-11-07, „1 A“): R2, R3, R5b, R5c, R8, R9 und R13 kehren zurück;
R5a bleibt allein bei Check 24 (D3), Zuordnung Kernziel → Welle kommt nicht
zurück (D5), `check_k` bleibt ohne `papier_check --gate` (D6); die Plan-Form-
Weiche entfällt (Weg R), alle Baupläne tragen die alte Form.

Typ-Erkennung: Doc-Typ ueber `papier_pfade.doc_typ`, Wellen-Bauplan ueber
`gate_vorflug.wellen_hauptplan`; geraten wird nicht, ein nicht lesbarer Typ ist ein lauter Fehler.
Die Menge der aktiven Baupläne (BW-3) kommt aus `hygiene_checks.C24_BAUPLAN_GLOBS`
(= `session_label._BAUPLAN_GLOBS`) ueber `hygiene_checks._c24_plaene`.

CLI:
  python scripts/docwacht_bauplan_waechter.py pruefen PFAD
  python scripts/docwacht_bauplan_waechter.py messung --out DIR --seit JJJJ-MM-TT --seed N [--root DIR]
"""

import argparse
import datetime
import json
import os
import random
import re
import statistics
import subprocess
import sys
import time
from collections import Counter

_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_SCRIPTS)
for _pfad in (_SCRIPTS, _ROOT):
    if _pfad not in sys.path:
        sys.path.insert(0, _pfad)

import bauplan_lookup  # noqa: E402
import gate_vorflug as gv  # noqa: E402
import hygiene_checks as hc  # noqa: E402
import papier_check as rdc  # noqa: E402
import papier_pfade  # noqa: E402
import park_wiedervorlage
import tempo_ableitung
from start_hilfe import verborgen_kwargs  # noqa: E402  (Fenster-Verbot: Kindprozess ohne Konsolenfenster)

ARTEN = ("form", "hinweis", "paar")

# R5: die drei Kurzfelder unter der Wellen-Tabelle (dokument_architektur.md:46).
KURZFELDER = ("Als Nächstes", "Bei Dir", "Zuletzt geändert")
# R13: nur diese zwei Kurzfelder sind auf drei Zeilen begrenzt (dokument_architektur.md:46).
KURZFELDER_DREI_ZEILEN = ("Als Nächstes", "Zuletzt geändert")
KURZFELD_MAX_ZEILEN = 3

# R9: kanonische Spalten der Wellen-Tabelle (Vorlage: gate_vorflug.py:1585 / :1770).
KANON_SPALTEN = ("welle", "was sie tut (in einfach)", "notwendigkeit", "status")

# R4: vorgeschriebene Reihenfolge der Abschnitte (nur vorhandene werden verglichen).
# Reha SYS-SCHLANK-01 E2b: Hans-Übersicht zurück; Zuordnung Kernziel → Welle
# entfällt (D5). Ziel-Karte: gate_vorflug.ZIELFADEN_PFLICHT_MARKER; Vision-Anker:
# papier_check-Muster; EBENE A/B: Abschnitts-Ueberschriften der Baupläne.
_ZK_MUSTER = re.compile(gv.ZIELFADEN_PFLICHT_MARKER["bauplan"][0][1], re.MULTILINE)
R4_ABSCHNITTE = (
    ("Hans-Übersicht", rdc.HANS_UEBERSICHT_RE),
    ("Ziel-Karte", _ZK_MUSTER),
    ("Vision-Anker", rdc.VISION_ANKER_RE),
    ("EBENE A", re.compile(r"^##\s+EBENE A\b", re.MULTILINE)),
    ("EBENE B", re.compile(r"^##\s+EBENE B\b", re.MULTILINE)),
)

# R11: Ueberschriften, die Verlauf/alte Fassungen/ueberholte Runden anzeigen. Muster der
# Probe-Messung 2026-10-12 (messung.py:25) plus "Frühere/Alte Fassung" (dokument_architektur.md:41,
# "gehört nicht hinein"). Heuristik: Hinweis, nie Form (A2 = A).
R11_UEBERSCHRIFT = re.compile(
    r"Fassungs-(?:Historie|Verl)|Kopf-Verlauf|Ersetzte Fassung|Frühere Fassung|Alte Fassung"
    r"|überholt|Runde \d|Prüf-Historie|Verlauf")

_ABKUERZUNGEN = re.compile(r"\b(?:z\.\s*B\.|d\.\s*h\.|u\.\s*a\.|u\.\s*Ä\.|bzw\.|ca\.|ggf\.|Nr\.)",
                           re.IGNORECASE)
_SATZ_ENDE = re.compile(r"[.!?]\s+(?=[A-ZÄÖÜ„“\"(])")
_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")


class KernFehler(Exception):
    """Der Kern kann ein Papier nicht lesen; laut statt still (kein Default-Befund)."""


from contextvars import ContextVar
from pruef_sammlung import PruefSammlung, sicherer_text

_fund_melden = ContextVar("docwacht_fund_melden", default=None)


def _befund(regel, datei, zeile, detail, art, **extra):
    if art not in ARTEN:
        raise KernFehler("unbekannte Art %r bei %s" % (art, regel))
    b = {"regel": regel, "datei": datei, "zeile": max(1, int(zeile)), "detail": detail, "art": art}
    b.update(extra)
    melden = _fund_melden.get()
    if melden is not None:
        melden(b)
    return b


def _zeile_bei(text, pos):
    return text.count("\n", 0, pos) + 1


def _doc_typ(pfad):
    """'bauplan' | 'konzept' | None ueber den EINEN Pfad-Klassifikator `papier_pfade.doc_typ`.
    Typ-Papiere tragen ihren Typ in der Namensform (`BAUPLAN_*.md`, `KONZEPT_*.md`); der Ordner
    (Ticket-Ordner der Tiefe) spielt fuer den Typ keine Rolle, nur der Basename."""
    name = pfad.replace("\\", "/").split("/")[-1]
    return papier_pfade.doc_typ("%s/%s" % (papier_pfade.VORHABEN_ROOT, name))


def _kopf_text(text):
    return text.split("\n## ", 1)[0]


def _hauptplan_marker_zeile(text):
    """Zeilennummer des Kopf-Felds `**Hauptplan:**` (ohne `>`-Navigationszeilen) oder None."""
    for nr, zeile in enumerate(_kopf_text(text).split("\n"), start=1):
        if zeile.lstrip().startswith(">"):
            continue
        if "**Hauptplan:**" in zeile:
            return nr
    return None


# --- R2/R3/R13: Check K (eine Implementierung) -------------------------------------------------

def _check_k(text, name):
    """Check K ist an Vorhaben-Pfade gebunden (`papier_check.py`, `check_k`). Der Kern gibt
    demselben Text eine Vorhaben-Adresse (flach `<name>` unter vorhaben), damit EINE
    Implementierung beide
    Ordner liest (BW-2a: gleicher Mangel, gleicher Befund). Nur Adresse, kein Dateizugriff."""
    adresse = os.path.join(rdc.REPO_ROOT, papier_pfade.VORHABEN_ROOT, name)
    return rdc.check_k(adresse, text, repo_root=rdc.REPO_ROOT)


def _k_regel(b):
    """Ordnet einen Check-K-Befund einer Katalog-Regel zu; unbekanntes Detail ist ein lauter Fehler."""
    d = b["detail"]
    if b["check"] == "K-hinweis":
        if d.startswith("Kopfzeile zu lang"):
            return "R13", "hinweis"
        raise KernFehler("unbekannter K-hinweis: %s" % d)
    if d.startswith("Kopfzeile"):
        return "R2", "form"
    if (d.startswith("Tabellenzelle mit") or d.startswith("Park-Status")
            or d.startswith("Status-Zelle") or d.startswith("keine 6-Marker-Legende")):
        return "R3", "form"
    if d.startswith("Reihenfolge:"):
        return None, None  # R4 ist neu und umfasst dieses Paar (siehe _r4)
    raise KernFehler("Check-K-Befund ohne Katalog-Regel: %s" % d)


def _k_befunde(text, pfad):
    """R2/R3/R13-Befunde eines Bauplans aus EINEM Check-K-Lauf (pruefe_plan und Übersicht)."""
    out = []
    for b in _check_k(text, os.path.basename(pfad)):
        regel, art = _k_regel(b)
        if regel is None:
            continue
        out.append(_befund(regel, pfad, b["zeile"] or 1, b["detail"], art))
    return out


# --- einzelne Regeln ---------------------------------------------------------------------------

# R1 (BW5b-4): Schritte in EINER Zeile ("1. ... 2. ...") zaehlen als nummerierte Schritte.
_INLINE_SCHRITTE_RE = re.compile(r"(?:^|[\s:*])1\.\s+\S[^\n]*?\s2\.\s+\S")
_GRUND_OHNE_SCHRITTE = "Vision-Anker ohne nummerierte Schritte"
_GRUND_OHNE_KARTE = "Vision-Anker ohne visuelle Karte"

# A2 (Hans 2026-10-26: „Gezeichnete Karten gelten als das Format"): eine gezeichnete
# Karte im Code-Zaun ist eine sichtbare Karte. Die Weitung liegt NUR im Wächter-Kern;
# `hygiene_checks.vision_anker_status` bleibt unverändert (F10).
_ZEICHNUNG_RE = re.compile(
    r"[→▶│┌└├─►]"                          # Unicode-Struktur (wie MAP_DIAGRAM_HINT_RE)
    r"|\+[-=]{2,}|[-=]{2,}\+"               # ASCII-Zaun: +--- / ---+
    r"|-{1,2}>|<-{1,2}|=>"                  # Pfeile: -> / --> / <- / <= / =>
    r"|^\s*[|^v]\s*$"                       # reine Verbinder-Zeile
    r"|^\s*[|+][\s|+=-]*[|+]\s*$",          # Rahmen-Zeile aus | + - =
    re.MULTILINE)


def _karte_gezeichnet(sec):
    """True, wenn die Vision-Sektion in einem Code-Zaun eine gezeichnete Karte trägt
    (Striche, Zäune, Pfeile: `+--`, `|`, `-->`, `[A]`). Ohne Code-Zaun keine Karte."""
    for zaun in re.finditer(r"```.*?```", sec or "", flags=re.DOTALL):
        if _ZEICHNUNG_RE.search(zaun.group(0)):
            return True
    return False


def _vision_sektion(text):
    """Text der ersten Vision-Anker-Sektion ausserhalb von Code-Zaeunen oder None
    (gleiche Abgrenzung wie `hygiene_checks.vision_anker_status`)."""
    for cand in hc.VISION_ANKER_HEAD_RE.finditer(text):
        if hc.in_code_block(text, cand.start()):
            continue
        after = text[cand.end():]
        nxt = re.search(r"^#{1,3}\s+\S", after, flags=re.MULTILINE)
        return after[:nxt.start()] if nxt else after
    return None


def _vision_hauptplan_ziel(text, pfad):
    """Nur Stand-Feld oder genau ein Hauptplan-Wegweiser vor der ersten Ueberschrift."""
    sauber = gv._HTML_KOMMENTAR_RE.sub("", gv._text_ohne_code_fences(text))
    stand = re.search(r"^\*\*Stand:\*\*[^\n]*", sauber.split("\n## ", 1)[0], re.MULTILINE)
    link = re.search(r"\*\*Hauptplan:\*\*\s*\[[^\]]+\]\(([^)]+)\)", stand.group(0)) if stand else None
    stand_ziel = gv._hauptplan_link_ziel(link.group(1), pfad) if link else None
    kopf = re.split(r"^#{1,6}\s+", sauber, maxsplit=1, flags=re.MULTILINE)[0]
    wegweiser = re.findall(
        r"^> 🧭 \*\*Hauptplan:\*\*[^\n]*", kopf, re.MULTILINE)
    if len(wegweiser) > 1:
        return None, "Hauptplan-Verweis mehrdeutig: mehrere Wegweiser-Zeilen"
    weg_link = re.match(
        r"> 🧭 \*\*Hauptplan:\*\*[ \t]*\[[^\]\n]+\]\(([^)\n]+)\)",
        wegweiser[0]) if wegweiser else None
    weg_ziel = None
    if weg_link:
        kandidat = gv._hauptplan_link_ziel(weg_link.group(1), pfad)
        if kandidat is not None and re.fullmatch(r"BAUPLAN_[^/\\]+\.md", os.path.basename(kandidat)):
            weg_ziel = kandidat
    if link and weg_link and stand_ziel != weg_ziel:
        return None, "Hauptplan-Verweis widerspruechlich: Stand-Link und Wegweiser-Link zeigen auf verschiedene Ziele"
    return (stand_ziel if link else weg_ziel), None


def _vision_verweis_erfuellt(text, pfad, sec):
    """Verweisform der Vision (BW5b-4 b, F13): lokal weder Schritte noch Karte, aber ein echter
    Link auf den Hauptplan aus Stand-Feld oder Kopf-Wegweiser, dessen Vision selbst vollstaendig
    ist. Das Ziel gilt nur, wenn es nach der bestehenden Hauptplan-Pruefung ein Hauptplan ist:
    keine Wellenplan-Kette, Ziel-Karte + Zuordnung (`gate_vorflug.zielfaden_defekte`, lokal
    streng) und Pflichtabschnitte (`gate_vorflug.doc_form_pflicht_defekte`) — alles vorhandene
    Funktionen, ungeaendert aufgerufen (F5/F10). Das Z-/K-Praefix-Urteil von `wellen_hauptplan`
    bleibt bewusst draussen (F13: K-Präfix darf die Verweisform im Wächter nicht zum Fehlalarm
    machen). Gekoppelt an 1-3 Saetze zur Aenderung. Nach Audit R1 (GPT-6.1-sol)."""
    if pfad is None or not os.path.basename(pfad).startswith("BAUPLAN"):
        return False
    ziel, fehler = _vision_hauptplan_ziel(text, pfad)
    if fehler or ziel is None or ziel == os.path.realpath(pfad):
        return False
    try:
        haupt = _lies(ziel)
    except (OSError, UnicodeDecodeError):
        return False
    if hc.vision_anker_status(haupt):
        return False
    haupt_sauber = gv._HTML_KOMMENTAR_RE.sub("", gv._text_ohne_code_fences(haupt))
    haupt_kopf = haupt_sauber.split("\n## ", 1)[0]
    if re.search(r"^\*\*Stand:\*\*[^\n]*\*\*Hauptplan:\*\*", haupt_kopf, re.MULTILINE):
        return False
    haupt_vorkopf = re.split(r"^#{1,6}\s+", haupt_sauber, maxsplit=1, flags=re.MULTILINE)[0]
    if re.search(r"^> 🧭 \*\*Hauptplan:\*\*", haupt_vorkopf, re.MULTILINE):
        return False  # Auch mit Wegweiser bleibt eine Wellenplan-Kette unzulaessig.
    if gv.zielfaden_defekte("bauplan", haupt):
        return False
    if gv.doc_form_pflicht_defekte("bauplan", haupt):
        return False
    referenz = re.sub(r"<!--.*?-->", "", sec, flags=re.DOTALL)
    if not gv.hauptplan_verweis_im_block(referenz, ziel, pfad):
        return False
    aenderung = re.sub(r"\[[^\]]+\]\([^)]+\)", "", referenz)
    aenderung = re.sub(r"\*\*Verweis:\*\*", "", aenderung).strip(" \n·")
    zaehltext = _ABKUERZUNGEN.sub(lambda m: m.group(0).replace(".", ""), aenderung)
    saetze = [s for s in re.split(r"[.!?](?:\s|$)", zaehltext) if s.strip()]
    return 1 <= len(saetze) <= 3 and "<" not in aenderung and bool(re.search(r"\w", aenderung))


def _r1_gruende(text, pfad):
    gruende = hc.vision_anker_status(text, pfad=pfad)
    if pfad is not None:
        _, fehler = _vision_hauptplan_ziel(text, pfad)
        if fehler:
            return gruende + [fehler]
    if not gruende:
        return gruende
    sec = _vision_sektion(text)
    if sec is None:
        return gruende
    # A1: dieselbe bereinigte Sicht wie `_vision_hauptplan_ziel`/`_vision_sektion`
    # (HTML-Kommentare und Code-Zäune weg) — ein Kommentar im Anker darf die
    # Verweisform nicht blockieren. A2: gezeichnete Karte zählt als Karte.
    sec_klar = gv._HTML_KOMMENTAR_RE.sub("", gv._text_ohne_code_fences(sec))
    # Zeichnung nur im HTML-Kommentar ist keine sichtbare Karte: Kommentare weg,
    # Code-Zäune bleiben (die Zeichnung steht ja im Zaun).
    gezeichnet = _karte_gezeichnet(gv._HTML_KOMMENTAR_RE.sub("", sec))
    if (_GRUND_OHNE_SCHRITTE in gruende and not hc.NUM_STEP_RE.search(sec)
            and _INLINE_SCHRITTE_RE.search(sec)):
        gruende = [g for g in gruende if g != _GRUND_OHNE_SCHRITTE]
    elif (set(gruende) == {_GRUND_OHNE_SCHRITTE, _GRUND_OHNE_KARTE}
            and not (hc.MAP_IMG_RE.search(sec) or "Visuelle Karte" in sec_klar or gezeichnet)
            and _vision_verweis_erfuellt(text, pfad, sec)):
        return []
    if _GRUND_OHNE_KARTE in gruende and (hc.MAP_IMG_RE.search(sec) or gezeichnet):
        gruende = [g for g in gruende if g != _GRUND_OHNE_KARTE]
    return gruende


def _r1(text, pfad):
    out = []
    fehlend = gv.doc_form_pflicht_defekte("bauplan", text)
    for name in fehlend:
        out.append(_befund("R1", pfad, 1, "Pflicht-Abschnitt fehlt: %s" % name, "form"))
    pos = rdc._erste_pos(hc.VISION_ANKER_HEAD_RE, text)
    zeile = _zeile_bei(text, pos) if pos is not None else 1
    for grund in _r1_gruende(text, pfad):
        if "Vision-Anker" in fehlend and grund == "Vision-Anker-Sektion fehlt":
            continue
        out.append(_befund("R1", pfad, zeile, grund, "form"))
    return out


def _r4(text, pfad):
    positionen = []
    for name, muster in R4_ABSCHNITTE:
        pos = rdc._erste_pos(muster, text)
        if pos is not None:
            positionen.append((name, pos))
    out = []
    for i, (name, pos) in enumerate(positionen):
        spaeter = [n for n, p in positionen[:i] if p > pos]
        if spaeter:
            out.append(_befund("R4", pfad, _zeile_bei(text, pos),
                               "Reihenfolge: `## %s` steht vor `## %s`" % (name, spaeter[0]), "form"))
    return out


def _kurzfeld(text, name):
    """(Zeile, Anzahl Zeilen des Feld-Absatzes) oder None. Absatz endet an Leerzeile, an einem
    weiteren fetten Feld, an `---` oder an einer Ueberschrift."""
    muster = re.compile(r"^\*\*" + re.escape(name) + r":\*\*", re.MULTILINE)
    pos = rdc._erste_pos(muster, text)
    if pos is None:
        return None
    zeilen = text[pos:].split("\n")
    anzahl = 0
    for i, z in enumerate(zeilen):
        if not z.strip():
            break
        if i > 0 and (re.match(r"^\*\*[^*\n]+:\*\*", z) or z.startswith("---") or z.startswith("#")):
            break
        anzahl += 1
    return _zeile_bei(text, pos), anzahl


def _r5_kurzfelder(text, pfad):
    """Nur der R5-Teil „Kurzfelder" (`kurzfeld`, Freigabe-Kennung R5b, F12)."""
    out = []
    for name in KURZFELDER:
        if _kurzfeld(text, name) is None:
            out.append(_befund("R5", pfad, 1, "Kurzfeld `**%s:**` fehlt" % name, "form",
                               teil="kurzfeld"))
    return out


def _r5(text, pfad):
    return _r5_kurzfelder(text, pfad) + _r5_ziel_abnahme(text, pfad)


def _r5_ziel_abnahme(text, pfad):
    """R5-Teil „Ziel-Abnahme-Präsenz" (Freigabe-Kennung R5c, F12). Der Zustand
    der Ziel-Abnahme meldet allein `hygiene_checks` Check 24 (Entscheid D3,
    Hans 2026-11-07 „Alle wie empfohlen“): ohne R5a gäbe es keinen Halteborg
    für etwas, das nur Hans lösen kann; die Docwacht emittiert dafür keinen
    Befund."""
    out = []
    if not hc._c24_ziel_zeilen(text):
        out.append(_befund("R5", pfad, 1, "Zeile `**Ziel-Abnahme:**` fehlt", "form",
                           teil="ziel-abnahme-praesenz"))
    return out


def _r5c(text, pfad):
    """Nur der Teil „Ziel-Abnahme-Präsenz" von R5 (Freigabe-Kennung R5c, F12)."""
    return _r5_ziel_abnahme(text, pfad)


def _wellen_tabellen(text):
    """Wellen-Tabellen (Welle- + Status-Spalte) innerhalb der Hans-Übersicht ausserhalb von Code-Zaeunen."""
    bereich = rdc._hans_uebersicht_bereich(text)
    if bereich is None:
        return None, []
    tabellen = [t for t in bauplan_lookup._iter_tables(text, bereich[0], bereich[1])
                if bauplan_lookup._tabellen_signatur_ok(t["header_cols"])
                and not hc.in_code_block(text, t["header_start"])]
    return bereich, tabellen


def _spalten_norm(spalten):
    return tuple(re.sub(r"[*_`]", "", s).strip().lower() for s in spalten)


def _r9(text, pfad):
    bereich, tabellen = _wellen_tabellen(text)
    if bereich is None:
        return []  # fehlende Hans-Übersicht meldet R1
    start_zeile = _zeile_bei(text, bereich[0])
    if not tabellen:
        return [_befund("R9", pfad, start_zeile, "keine Wellen-Tabelle in der Hans-Übersicht", "form")]
    out = []
    for i, t in enumerate(tabellen):
        zeile = _zeile_bei(text, t["header_start"])
        if i > 0:
            out.append(_befund("R9", pfad, zeile,
                               "weitere Wellen-Tabelle in der Hans-Übersicht (%d. von %d)"
                               % (i + 1, len(tabellen)), "form"))
        if _spalten_norm(t["header_cols"]) not in (KANON_SPALTEN,
                                                   KANON_SPALTEN + ("hängt ab von",)):
            out.append(_befund("R9", pfad, zeile, "Spalten nicht kanonisch: %s"
                               % " | ".join(t["header_cols"]), "form"))
    return out


def _r10(text, pfad):
    zeichen = len(text)
    return [_befund("R10", pfad, 1, "Größe: %d Zeichen, %d Byte (keine Schwelle)"
                    % (zeichen, len(text.encode("utf-8"))), "hinweis",
                    zeichen=zeichen, bytes=len(text.encode("utf-8")))]


def _r11(text, pfad):
    out = []
    for m in re.finditer(r"^#{2,4}\s+(.*)$", text, re.MULTILINE):
        if hc.in_code_block(text, m.start()):
            continue
        if R11_UEBERSCHRIFT.search(m.group(1)):
            out.append(_befund("R11", pfad, _zeile_bei(text, m.start()),
                               "Verlauf/alte Fassung im Plan: %s" % m.group(0).strip(), "hinweis"))
    return out


def _r12(text, pfad, ist_konzept):
    if ist_konzept:
        treffer = hc.hans_ebene_befunde(text, True, konzept_path=pfad)
    else:
        treffer = hc.hans_ebene_befunde(text, False)
    return [_befund("R12", pfad, zeile, "%s in %s: `%s`" % (kat, label, snip), "hinweis")
            for zeile, kat, label, snip in treffer]


def _mehr_als_ein_satz(zelle):
    s = _LINK_RE.sub(lambda m: m.group(1), zelle)
    s = re.sub(r"`[^`]*`", "x", s)
    s = _ABKUERZUNGEN.sub(lambda m: m.group(0).replace(".", ""), s)
    return bool(_SATZ_ENDE.search(s))


def _r13_felder(text, pfad):
    out = []
    for name in KURZFELDER_DREI_ZEILEN:
        feld = _kurzfeld(text, name)
        if feld is not None and feld[1] > KURZFELD_MAX_ZEILEN:
            out.append(_befund("R13", pfad, feld[0],
                               "Kurzfeld `%s` hat %d Zeilen (höchstens %d)"
                               % (name, feld[1], KURZFELD_MAX_ZEILEN), "hinweis", teil="kurzfeld"))
    _bereich, tabellen = _wellen_tabellen(text)
    for t in tabellen:
        zeilen = text[t["header_start"]:t["body_end"]].split("\n")
        erste = _zeile_bei(text, t["header_start"])
        for i, zeile in enumerate(zeilen[2:], start=2):
            zellen = [c.strip() for c in zeile.strip().strip("|").split("|")]
            for j, zelle in enumerate(zellen):
                if _mehr_als_ein_satz(zelle):
                    spalte = t["header_cols"][j] if j < len(t["header_cols"]) else str(j + 1)
                    out.append(_befund("R13", pfad, erste + i,
                                       "Zelle mit mehr als einem Satz (Spalte %s)" % spalte,
                                       "hinweis", teil="zelle"))
    return out


_GROESSE_ZEILE_RE = re.compile(r"\*\*passt in eine sitzung:\*\*", re.IGNORECASE)


_KENNUNG_VORNE_RE = re.compile(r"^[A-Z]{1,4}[\w.\-]*\d[\w.\-]*(?=\s|—|$)")
_OFFEN_STATUS = ("🔜", "📋", "🔶")


def _etappen_kennung(zelle):
    """Kennung einer Tabellenzeile: führende Kennung (`E4 — …`, `W3-1 …`) oder Inhalt der LETZTEN runden
    Klammer der ersten Zelle (`<Klartext-Name> (W-X-1)`, Vorlage). Keins von beiden: None (nicht geprüft)."""
    z = re.sub(r"[*_`]", "", zelle).strip()
    m = _KENNUNG_VORNE_RE.match(z)
    if m:
        return m.group(0)
    klammern = re.findall(r"\(([^()]*)\)", z)
    return klammern[-1].strip() if klammern and klammern[-1].strip() else None


def _ebene_b_abschnitte(text, kennung):
    """Abschnitte der Ebene B (ab der Überschrift mit „EBENE B“, sonst ganzes Papier), deren Überschrift mit
    der Kennung als ganzem Wort BEGINNT oder `(Kennung)` trägt: Liste (Anfang, Ende). Ein Abschnitt endet an
    der nächsten Überschrift gleicher oder höherer Ebene. Bloße Erwähnungen zählen nicht."""
    kopf = [(m.start(), len(m.group(1)), re.sub(r"[*_`]", "", m.group(2)).strip())
            for m in re.finditer(r"^(#{1,6})\s+(.*)$", text, re.MULTILINE)
            if not hc.in_code_block(text, m.start())]
    start = next((i for i, (_p, _e, t) in enumerate(kopf) if "EBENE B" in t.upper()), 0)
    beginn = re.compile(r"^%s(?![\w.\-])" % re.escape(kennung))
    klammer = "(%s)" % kennung
    out = []
    for i in range(start, len(kopf)):
        pos, ebene, titel = kopf[i]
        if not (beginn.match(titel) or klammer in titel):
            continue
        ende = next((p2 for p2, e2, _t in kopf[i + 1:] if e2 <= ebene), len(text))
        out.append((pos, ende))
    return out


def _r16(text, pfad):
    """R16 (Hinweis, hält nie): je offener, geprüfter Etappe ohne Zeile `**Passt in eine Sitzung:**` im
    eigenen Ebene-B-Abschnitt ein Hinweis (Erkennungs-Vertrag #4809).

    Geprüft wird eine Tabellenzeile nur, wenn sie eine Kennung trägt (`_etappen_kennung`), ihr Status 🔜/📋/🔶
    zeigt (✅, ⏸, ⭕, leer, unbekannt: nicht geprüft) und sie keinen Link auf eine `BAUPLAN_*.md`-Datei (Wellen-Bauplan) hat
    (die Etappe steht im verlinkten Papier; andere Links zählen nicht). Plan ohne Wellen-Tabelle: kein Hinweis. Grenze: Zeilen ohne Kennung bleiben
    ungeprüft."""
    _bereich, tabellen = _wellen_tabellen(text)
    out = []
    groessen = [m.start() for m in _GROESSE_ZEILE_RE.finditer(text)
                if not hc.in_code_block(text, m.start())]
    for t in tabellen:
        spalten = _spalten_norm(t["header_cols"])
        idx = spalten.index("status") if "status" in spalten else len(spalten) - 1
        erste = _zeile_bei(text, t["header_start"])
        for i, zeile in enumerate(text[t["header_start"]:t["body_end"]].split("\n")[2:], start=2):
            zellen = [c.strip() for c in zeile.strip().strip("|").split("|")]
            if len(zellen) <= idx or not any(zellen):
                continue
            if not any(x in zellen[idx] for x in _OFFEN_STATUS):
                continue
            if any(re.search(r"(^|/)BAUPLAN_[^/]*\.md(#[^)]*)?$", m.group(2).strip())
                   for m in _LINK_RE.finditer(zeile)):
                continue
            kennung = _etappen_kennung(zellen[0])
            if not kennung:
                continue
            if not any(a <= g < e for a, e in _ebene_b_abschnitte(text, kennung) for g in groessen):
                out.append(_befund("R16", pfad, erste + i,
                                   "Etappe %s: Zeile `**Passt in eine Sitzung:**` fehlt" % kennung,
                                   "hinweis", etappe=kennung))
    return out


# Prozess-Memo: None = noch nicht gemessen; sonst (Ergebnis, Fehlergrund).
# Auch ein Messfehler bleibt gespeichert: kein weiterer gh-Aufruf je Plan.
_R17_MESSUNG = None


def _r17(text, pfad, heute=None):
    """Zu weite Park-Daten melden, Messung lazy einmal je Prozess; hält nie."""
    global _R17_MESSUNG
    if heute is None:
        heute = datetime.date.today()
    parks = [p for p in park_wiedervorlage.park_zeilen_im_text(text)
             if p["review"] is not None and p["review"] > heute]
    if not parks:
        return []
    if _R17_MESSUNG is None:
        try:
            _R17_MESSUNG = (tempo_ableitung.abstand_grenze(heute), None)
        except Exception as exc:  # noqa: BLE001 -- Mess-Systemgrenze, E3 verlangt jeden Messfehler
            # Systemgrenze gh/Messung: auch defektes __str__ darf nie werfen.
            try:
                grund = str(exc).replace("\r", " ").replace("\n", " ")
            except Exception:  # noqa: BLE001 -- Fehlertext ist Teil derselben Systemgrenze
                grund = type(exc).__name__
            _R17_MESSUNG = (None, grund)
    ergebnis, grund = _R17_MESSUNG
    if grund is not None:
        return [_befund("R17", pfad, parks[0]["zeile"],
                        f"Park-Datum nicht geprüft: {grund} (ungemessen)", "hinweis")]
    tage, herkunft = ergebnis
    vorschlag = heute + datetime.timedelta(days=tage)
    return [_befund(
        "R17", pfad, p["zeile"],
        f"Etappe {p['id']}: Review {p['review'].isoformat()} liegt "
        f"{(p['review'] - heute).days} Tage voraus, abgeleitet höchstens {tage} Tage; "
        f"Vorschlag {vorschlag.isoformat()} ({herkunft})", "hinweis", etappe=p["id"])
        for p in parks if p["review"] > vorschlag]


def _r6(text, pfad):
    """R6: der Kopf-Link `Hauptplan:` führt nicht auf einen vorhandenen Hauptplan
    in voller Form (dieselbe Prüfung wie in `pruefe_plan`)."""
    marker = _hauptplan_marker_zeile(text)
    if marker is None or gv.wellen_hauptplan(text, pfad) is not None:
        return []
    return [_befund("R6", pfad, marker,
                    "Kopf-Link `Hauptplan:` führt nicht auf einen vorhandenen Hauptplan "
                    "in voller Form", "form")]


# --- Fassade -----------------------------------------------------------------------------------

def pruefe_plan(text, pfad, heute=None, melde_ausfall=None):
    """Befunde eines Plans. Optional sammelt das Tor Ausfaelle je Regel;
    ohne Callback werfen alle Regeln unveraendert. Haelt selbst nie an."""
    typ = _doc_typ(pfad)
    if typ == "konzept":
        return _sortiert(_r12(text, pfad, True))
    if typ != "bauplan":
        raise KernFehler("kein Bauplan/Konzept: %s" % pfad)
    out = []
    regeln = (
        lambda: _r1(text, pfad), lambda: _k_befunde(text, pfad),
        lambda: _r4(text, pfad), lambda: _r5_kurzfelder(text, pfad),
        lambda: _r5_ziel_abnahme(text, pfad),
        lambda: _r6(text, pfad), lambda: _r9(text, pfad),
        lambda: _r10(text, pfad), lambda: _r11(text, pfad),
        lambda: _r12(text, pfad, False), lambda: _r13_felder(text, pfad),
        lambda: _r16(text, pfad), lambda: _r17(text, pfad, heute=heute),
    )
    for regel in regeln:
        try:
            out += regel()
        except Exception as exc:  # Regelgrenze: unabhaengige Funde weiter sammeln
            if melde_ausfall is None:
                raise
            melde_ausfall(pfad, exc)
    return _sortiert(out)


def _sortiert(befunde):
    return sorted(befunde, key=lambda b: (int(b["regel"][1:]), b["zeile"], b["detail"]))


ANZEIGE_PRAEFIX = "[DOCWACHT]"


def formatiere_befunde(befunde, schlusszeile=None):
    """Befund-Liste -> Anzeige-Zeilen (BW-4, eine Form fuer alle Anschluss-Stellen).
    Je Befund genau eine Zeile, keine Kuerzung, kein Deckel; dazu EINE
    Abschlusszeile. Ohne `schlusszeile` die BW-4-Anzeige-Zeile (unverändert);
    an den Halt-Stellen (BW5-1) die übergebene Fassung (HALT oder 'kein Halt').
    Reine Anzeige: B4 = B, der Aufrufer leitet daraus weder Exit noch Halt ab."""
    zeilen = ["%s %s %s %s:%d — %s" % (ANZEIGE_PRAEFIX, b["art"], b["regel"], b["datei"],
                                       b["zeile"], b["detail"]) for b in befunde]
    if schlusszeile is not None:
        zeilen.append(schlusszeile)
    else:
        zeilen.append("%s %d Befund(e) — nur Anzeige, kein Halt (B4 = B)"
                      % (ANZEIGE_PRAEFIX, len(befunde)))
    return zeilen


# --- BW-5: Entscheid, Tor-Hilfe und Notausgang (W-DOCWACHT-BW5-BAU-1) -----------

# E5 — EINE Quelle für die Freigabe-Menge. Freischalten = eine Zeile, nur nach
# Hans' »frei«. Quelle: R4/R7 Hans 2026-10-16, »1«, bestätigt 2026-10-23
# (Entscheid 3); R2/R3/R5b/R5c/R6/R8/R9 Hans 2026-10-24/26 (BW5b-10/-12);
# Wiederfreigabe Reha E1: Hans 2026-11-07, „1 A“ auf den E2b-Entwurf.
# Mit Reha E1: R5a entfällt (D3 — Zustand der Ziel-Abnahme hält allein bei
# Check 24), R1 hält nie (fehlende Hans-Übersicht hält beim Landen über
# Check D, Reha E2b 2.5); R13 und die Hinweis-Regeln R10-R12 halten nie.
# Liste C16, Hans 2027-01-01 (#6065): Erkennung und Paar-Abgleich melden nur.
HALT_FREIGABE = ("R2", "R3", "R4", "R5b", "R5c", "R9")
MELDE_FREIGABE = ("R6", "R7", "R8")
# F12: Teil-Kennungen einer Regel, die einzeln freigegeben werden (Menge bleibt
# flach). Ein Befund hält, wenn seine Regel ODER seine Teil-Kennung frei ist.
TEIL_KENNUNG = {
    ("R5", "kurzfeld"): "R5b",
    ("R5", "ziel-abnahme-praesenz"): "R5c",
}


def freigabe_kennung(b):
    """Kennung eines Befunds in der Freigabe-Menge: Teil-Kennung (F12) oder Regel."""
    return TEIL_KENNUNG.get((b["regel"], b.get("teil")), b["regel"])

# Schlusszeilen-Vertrag fuer Graph und Aufrufer: harte bzw. nur gemeldete Funde.
HALT_PRAEFIX = "[DOCWACHT] HALT"
MELDE_PRAEFIX = "[DOCWACHT] FORMFUND"
HALT_MOMENTE = ("plan_pruefung", "bau_auftrag", "abschluss")
MOMENTE = ("anlegen", "anmelden") + HALT_MOMENTE
PLAN_STATUS = ("neu", "angefasst", "ruhend")


def entscheide_weitergabe(befunde, plan_status, moment, freigegebene_form_regeln):
    """Test-Vertrag (Beispiele-Datei :84-99): Halt genau dann, wenn moment
    halt-fähig, plan_status neu/angefasst und mind. ein Befund mit art in
    (form, paar) aus der Freigabe-Menge vorliegt. ruhender Plan hält nie,
    `hinweis` hält nie; Befunde bleiben melden. Zustands-/Moment-Werte sind
    ausdrücklich, kein Default; unbekannte Werte = lauter ValueError."""
    if moment not in MOMENTE:
        raise ValueError("unbekannter Moment: %r (erlaubt: %s)"
                         % (moment, "|".join(MOMENTE)))
    if plan_status not in PLAN_STATUS:
        raise ValueError("unbekannter Plan-Zustand: %r (erlaubt: %s)"
                         % (plan_status, "|".join(PLAN_STATUS)))
    freigabe = set(freigegebene_form_regeln or ())
    haltende = [b for b in befunde
                if moment in HALT_MOMENTE
                and plan_status in ("neu", "angefasst")
                and b["art"] in ("form", "paar")
                and (b["regel"] in freigabe or freigabe_kennung(b) in freigabe)]
    gruende = ["%s (%s) %s:%d — %s" % (freigabe_kennung(b), b["art"], b["datei"],
                                       b["zeile"], b["detail"])
               for b in haltende]
    return {"weiter": not haltende, "haelt_an": bool(haltende), "gruende": gruende}


def _tor_zeilen(kern, moment):
    """Alle Fund-Zeilen; genau eine Schlusszeile, harte Gruende haben Vorrang."""
    if kern["haelt_an"]:
        halt_zeile = ("%s (%s): %s — Plan reparieren lassen, dann "
                      "erneut; kein Werkzeug-Ausfall. Begründete Ausnahme: "
                      "--docwacht-notausgang '<Grund>'"
                      % (HALT_PRAEFIX, moment, "; ".join(kern["gruende"])))
        return formatiere_befunde(kern["befunde"], schlusszeile=halt_zeile)
    if kern["melde_gruende"]:
        meldung = ("%s (%s): %s — hält nicht an"
                   % (MELDE_PRAEFIX, moment, "; ".join(kern["melde_gruende"])))
        return formatiere_befunde(kern["befunde"], schlusszeile=meldung)
    keine_halt_zeile = ("%s %d Befund(e) — kein Halt (keine freigegebene Regel "
                        "an einem angefassten Papier)"
                        % (ANZEIGE_PRAEFIX, len(kern["befunde"])))
    return formatiere_befunde(kern["befunde"], schlusszeile=keine_halt_zeile)


def _aufloesen(p, root=None):
    """Pfad auflösen: relativ gegen `root` (Default: Repo-Wurzel dieses Baums)."""
    p = str(p).replace("\\", "/")
    if os.path.isabs(p):
        return p
    return os.path.join(root if root else _ROOT, p)


def _rel_von(pfad, root=None):
    """Aufgelösten Pfad zurück in root-relative Form bringen, wenn möglich."""
    if root:
        try:
            return os.path.relpath(os.path.abspath(str(pfad)), root).replace(os.sep, "/")
        except ValueError:
            pass
    return str(pfad)


def _paare_auf_hauptplan(haupt_pfad, haupt_text, root, melde_ausfall):
    """Wellenpläne der Plan-Menge, deren Kopf-Feld `Hauptplan:` auf
    `haupt_pfad` auflöst (Paar-Suche in beide Richtungen, B2 = A)."""
    weg = os.path.realpath(haupt_pfad)
    out = []
    for kandidat in _plan_menge(root if root else _ROOT):
        try:
            if os.path.realpath(kandidat) == weg:
                continue
            k_text = _lies(kandidat)
            if _hauptplan_marker_zeile(k_text) is None:
                continue
            haupt = gv.wellen_hauptplan(k_text, kandidat)
            if haupt is not None and haupt[0] == weg:
                out.append((kandidat, k_text))
        except Exception as exc:  # Jeder Paar-Kandidat ist eine eigene Pruefeinheit
            melde_ausfall(kandidat, exc)
    return out


def nur_ersatz_hinweis(pfad, basis="origin/main", root=None):
    """W3 E6: ausschließlich eine eingefügte Ersatz-Zeile ist kein Anfassen.

    Bytevergleich statt großzügigem Diff-Filter: jede zweite Änderung, auch ein
    Zeilenende, bleibt prüfpflichtig. Git-/Datei-Ausfall gibt keine Ausnahme.
    """
    from pathlib import Path

    wurzel = Path(root if root is not None else os.getcwd()).resolve()
    datei = Path(pfad)
    if not datei.is_absolute():
        datei = wurzel / datei
    try:
        rel = datei.resolve().relative_to(wurzel).as_posix()
        if not datei.name.startswith("BAUPLAN_") or datei.suffix != ".md":
            return False
        heute = datei.read_bytes()
        zeilen = heute.splitlines(keepends=True)
        muster = (r"> ⚠ \*\*Ersetzt durch:\*\* \[BAUPLAN_[^\]\r\n]+\.md\]\([^\r\n)]+\) "
                  r"\(Ticket #\d+\) — dieses Papier ist eine Momentaufnahme und wird nicht mehr nachgezogen\.\r?\n")
        # Billige Vorprüfung ohne Git: nur Papiere mit einer Ersatz-Zeile am Ende des
        # Navigationsblocks sind Kandidaten; für alle anderen entfällt der git-Aufruf.
        kandidaten = [i for i, zeile in enumerate(zeilen)
                      if re.fullmatch(muster, zeile.decode("utf-8"))
                      and all(z.startswith(b">") for z in zeilen[:i])]
        if not kandidaten:
            return False
        # --filters bildet Git-Blob auf Arbeitsbaum-Bytes ab (u.a. core.autocrlf).
        p = subprocess.run(["git", "cat-file", "--filters", f"{basis}:{rel}"], cwd=str(wurzel),
                           capture_output=True, stdin=subprocess.DEVNULL, check=False,
                           **verborgen_kwargs())
        if p.returncode != 0:
            return False
        for i in kandidaten:
            if b"".join(zeilen[:i] + zeilen[i+1:]) == p.stdout:
                return True
    except (OSError, UnicodeError, ValueError):
        return False
    return False


def park_datum_hinweise(pfade, heute=None, root=None):
    """Nur R17 fuer den Lese-Teil der Landung; Dateisystemfehler halten nie."""
    try:
        befunde = []
        for p in pfade:
            if "_archive" in str(p).replace("\\", "/").split("/"):
                continue
            pfad = _aufloesen(p, root)
            if nur_ersatz_hinweis(pfad, root=root):
                continue
            befunde.extend(_r17(_lies(pfad), pfad, heute=heute))
        # Die reine Hinweis-Fassade braucht keine zaehlende Schlusszeile.
        return formatiere_befunde(befunde)[:-1]
    except Exception as exc:  # noqa: BLE001 -- E8: Dateisystem-/Mess-Systemgrenze, nie Halt
        try:
            grund = " ".join(str(exc).split())
        except Exception:  # noqa: BLE001 -- auch defekter Fehlertext darf nicht werfen
            grund = type(exc).__name__
        return [f"Park-Datum nicht geprüft: {grund} (ungemessen)"]


def _weitergabe_kern(pfade, moment, freigabe, root=None, befunde=None, ausfaelle=None,
                     angefasst=None):
    """Prüft die Papiere einmal und entscheidet JE Papier (E1/E3). Rückgabe:
    {"haelt_an", "befunde", "gruende", "haltende_papiere", "melde_gruende", "ausfaelle"}.
    Lese- und Kernfehler werden je Papier gesammelt; Funde bleiben erhalten."""
    # W-ABBAU-5: Papiere unter einem Archiv-Segment sind Altpapier, kein aktiver Plan.
    aufgeloest = [_aufloesen(p, root) for p in (pfade or [])
                   if "_archive" not in str(p).replace("\\", "/").split("/")]
    # Dieselbe Menge gilt fuer Schlusszeile und sofortige Fund-Sammlung im Tor.
    pfade_norm = set() if angefasst is None else angefasst
    befunde = [] if befunde is None else befunde
    ausfaelle = [] if ausfaelle is None else ausfaelle

    def sammeln(neue):
        for b in neue:
            if b not in befunde:
                befunde.append(b)

    def melde_ausfall(pfad, exc):
        import traceback
        traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
        # Einzelpapier-Vertrag bleibt; Ausfaelle anderer Paar-Kandidaten nennen den Pfad.
        ort = (" [%s]" % os.path.realpath(pfad)
               if len(aufgeloest) > 1 or os.path.realpath(pfad) not in pfade_norm else "")
        ausfaelle.append("%s ⚠ Wächter nicht geprüft (%s: %s%s) — kein Halt"
                         % (ANZEIGE_PRAEFIX, type(exc).__name__, exc, ort))

    aktive = []
    for pfad in aufgeloest:
        try:
            ersatz = nur_ersatz_hinweis(pfad, root=root)
        except Exception as exc:  # Fehler im Vorfilter darf das Papier nicht ausnehmen
            melde_ausfall(pfad, exc)
        else:
            if ersatz:
                continue
        aktive.append(pfad)
        pfade_norm.add(os.path.realpath(pfad))
    for pfad in aktive:
        try:
            text = _lies(pfad)
            typ = _doc_typ(pfad)
            if typ == "konzept":
                sammeln(pruefe_plan(text, pfad, melde_ausfall=melde_ausfall))  # nur Anzeige
                continue
            if typ != "bauplan":
                raise KernFehler("kein Bauplan/Konzept: %s" % pfad)
            sammeln(pruefe_plan(text, pfad, melde_ausfall=melde_ausfall))
            haupt = gv.wellen_hauptplan(text, pfad)
            if haupt is not None:
                # Wellenplan mit gültigem Hauptplan: Paar-Abgleich diese Richtung.
                sammeln(pruefe_paar(_lies(haupt[0]), haupt[0], text, pfad))
            elif _hauptplan_marker_zeile(text) is None:
                # R7-Befunde am Hauptplan, Paar-Suche in beide Richtungen (B2 = A).
                for wellen_pfad, wellen_text in _paare_auf_hauptplan(pfad, text, root, melde_ausfall):
                    try:
                        sammeln(pruefe_paar(text, pfad, wellen_text, wellen_pfad))
                    except Exception as exc:  # Ein Paar darf die anderen nicht verdecken
                        melde_ausfall(wellen_pfad, exc)
        except Exception as exc:  # Papier-/Paar-Grenze: vorhandene Funde bleiben
            melde_ausfall(pfad, exc)
    # Dedup: dieselbe Übergeben-Menge kann über beide Suchrichtungen denselben
    # Befund liefern (Welle übergibt Haupt- UND Wellenpapier).
    gesehen, eindeutig = set(), []
    for b in _sortiert(befunde):
        schluessel = (b["regel"], os.path.realpath(b["datei"]), b["zeile"], b["detail"])
        if schluessel in gesehen:
            continue
        gesehen.add(schluessel)
        eindeutig.append(b)
    befunde = eindeutig
    gruende, haltende_papiere, melde_gruende = [], [], []
    for b in befunde:
        status = "angefasst" if os.path.realpath(b["datei"]) in pfade_norm else "ruhend"
        entscheid = entscheide_weitergabe([b], status, moment, freigabe)
        # R8 ist bereits ein Hinweis; auch er bekommt die ausdrueckliche Melde-Schlusszeile.
        if status == "angefasst" and moment in HALT_MOMENTE and freigabe_kennung(b) in MELDE_FREIGABE:
            melde_gruende.append("%s (%s) %s:%d — %s" %
                                (freigabe_kennung(b), b["art"], b["datei"], b["zeile"], b["detail"]))
        if entscheid["haelt_an"]:
            gruende += entscheid["gruende"]
            halt_papier = _rel_von(os.path.realpath(b["datei"]), root)
            if halt_papier not in haltende_papiere:
                haltende_papiere.append(halt_papier)
    return {"haelt_an": bool(gruende), "befunde": befunde, "gruende": gruende,
            "haltende_papiere": haltende_papiere, "melde_gruende": melde_gruende,
            "ausfaelle": list(dict.fromkeys(ausfaelle))}


def weitergabe_pruefen(pfade, moment, root=None):
    """(haelt_an, zeilen) — BW5-1-Vertrag; die Zeilen tragen GENAU eine
    Schlusszeile (HALT, Formfund oder 'kein Halt') und die volle Befund-Liste.
    Ein Ausfall ohne harten Fund ist kein sauberes Urteil und wirft KernFehler."""
    kern = _weitergabe_kern(pfade, moment, HALT_FREIGABE, root=root)
    if kern["ausfaelle"] and not kern["haelt_an"]:
        raise KernFehler("\n".join(kern["ausfaelle"]))
    return kern["haelt_an"], kern["ausfaelle"] + _tor_zeilen(kern, moment)


def _notiz_schreiben(main_root, set_id, welle_id, papiere, grund):
    """Notausgang-Notiz als Kommentar am Ticket (W-ABBAU-3 E7, statt Board-Notice
    des alten Abschlusses). Nummer aus `set_id` der Form `ticket-<nr>`; ohne solche
    Kennung False (der Halt bleibt). Der Kommentar laeuft ueber `ticket_sitzung._gh`
    (Systemgrenze, Zeitlimit `GH_ZEITLIMIT`, keine Wiederholung); jeder Fehler wird
    laut gemeldet und ergibt False. `main_root` bleibt fuer die Aufrufer stehen.
    True = geschrieben."""
    import set_schalter  # noqa: E402  (lazy, nur im Notausgang-Fall)
    if not set_schalter.ist_ticket_kennung(set_id):
        print("%s Notausgang-Notiz braucht eine Ticket-Kennung `ticket-<nr>` als "
              "--set-id, erhalten: %r" % (ANZEIGE_PRAEFIX, set_id), file=sys.stderr)
        return False
    import ticket_sitzung  # noqa: E402  (lazy, nur im Notausgang-Fall)
    nr = set_id[len("ticket-"):]
    text = ("DOCWACHT-NOTAUSGANG bei %s (%s): %s. Betroffene Docs: %s"
            % (welle_id or "vor-anmeldung", set_id, grund, ", ".join(papiere)))
    try:
        import absender_vormerkung
        ticket_sitzung._gh("issue", "comment", nr, "--body", absender_vormerkung.mit_sitzungsmarke(text))
    except SystemExit as exc:
        print("%s Kommentar am Ticket #%s nicht geschrieben: %s"
              % (ANZEIGE_PRAEFIX, nr, exc), file=sys.stderr)
        return False
    return True


def docwacht_tor(pfade, moment, *, notausgang=None, set_id=None, welle_id=None,
                 main_root=None, schreiben=True, root=None):
    """Gemeinsames Tor: harte Funde halten, R6/R7/R8 melden nur (#6065).

    Ergebnisse: weiter, halt, notausgang, notiz_fehlt, nicht_geprueft.
    Die aeussere Sammlung erhaelt jeden Fund vor Regel-Rueckgabe und Ausgabe.
    Ausfaelle werden je Papier gesammelt. Ein harter Fund gewinnt; ohne ihn
    ergibt Ausfall nicht_geprueft. Alle Fund- und Ausfall-Zeilen bleiben sichtbar.
    Notausgang nur mit Grund und set_id; die Notiz nennt nur hart betroffene
    Papiere. Ohne geschriebene Notiz bleibt der Halt; schreiben=False ist Dry-Run.
    """
    if notausgang is not None and not str(notausgang).strip():
        raise ValueError("Notausgang braucht einen Grund: "
                         "--docwacht-notausgang '<Grund>' (leerer Grund ist "
                         "ein Aufruf-Fehler).")
    grund = (str(notausgang).strip() if notausgang is not None else None)
    if grund is not None and not (str(set_id or "").strip()):
        raise ValueError("Notausgang braucht --set-id (Kennung, wer übergangen "
                         "hat); fehlt sie, ist das ein Aufruf-Fehler.")
    if moment not in MOMENTE:
        raise ValueError("unbekannter Moment: %r" % moment)
    sammlung = PruefSammlung()
    befunde = []
    angefasst = set()

    def melden(b):
        if b not in befunde:
            befunde.append(b)
        if (moment in HALT_MOMENTE and b["art"] in ("form", "paar")
                and freigabe_kennung(b) in HALT_FREIGABE
                and os.path.realpath(b["datei"]) in angefasst):
            sammlung.fund(b)

    token = _fund_melden.set(melden)
    override = None
    try:
        pfade = list(pfade or [])
        kern = _weitergabe_kern(pfade, moment, HALT_FREIGABE, root=root,
                               befunde=befunde, ausfaelle=sammlung.ausfaelle,
                               angefasst=angefasst)
        if sammlung.ausfaelle and not sammlung.funde:
            zeilen = kern["ausfaelle"] + formatiere_befunde(kern["befunde"])[:-1]
        else:
            zeilen = kern["ausfaelle"] + _tor_zeilen(kern, moment)
        if sammlung.funde and grund is not None:
            if not schreiben:
                zeilen.append(
                    "%s ⚠ NOTAUSGANG (%s): %s — WÜRDE übergangen (Dry-Run — keine "
                    "Notiz geschrieben; der echte Lauf schreibt sie fail-closed)."
                    % (ANZEIGE_PRAEFIX, moment, grund))
                override = "notausgang"
            elif _notiz_schreiben(main_root, set_id, welle_id, kern["haltende_papiere"], grund):
                zeilen.append(
                    "%s ⚠ NOTAUSGANG (%s): %s — Halt übergangen, quittier-pflichtige Notiz "
                    "am Ticket" % (ANZEIGE_PRAEFIX, moment, grund))
                override = "notausgang"
            else:
                zeilen.append(
                    "%s 🔴 Notausgang-Notiz nicht geschrieben — Halt bleibt (override "
                    "nie still). Ausweg: Plan reparieren oder erneut versuchen."
                    % ANZEIGE_PRAEFIX)
                override = "notiz_fehlt"
    except Exception as exc:  # Pruefung und Ausgabe teilen dieselbe dauerhafte Sammlung
        sammlung.ausfall("Docwacht-Tor", exc)
        try:
            befunde = _sortiert(befunde)
        except Exception as sortierfehler:  # Anzeige-Grenze: unsortiert statt Fund-Verlust
            sammlung.ausfall("Docwacht-Tor/Sortierung", sortierfehler)
        zeilen = ["%s %s %s %s:%s — %s" %
                  (ANZEIGE_PRAEFIX, b["art"], b["regel"], sicherer_text(b["datei"]),
                   b["zeile"], sicherer_text(b["detail"])) for b in befunde]
        zeilen += [z if z.startswith(ANZEIGE_PRAEFIX) else
                   "%s ⚠ Wächter nicht geprüft (%s) — kein Halt durch Ausfall" %
                   (ANZEIGE_PRAEFIX, z) for z in sammlung.ausfaelle]
        if sammlung.funde:
            zeilen.append("%s (%s): harter Formfund bleibt trotz Ausfall" %
                          (HALT_PRAEFIX, moment))
    finally:
        _fund_melden.reset(token)
    code = sammlung.code()  # Ein Urteil aussen, nach allen Pruef-/Ausgabe-Stationen.
    return (override or "halt" if code == 2 else
            "nicht_geprueft" if code == 3 else "weiter"), zeilen


# --- BW5-5: Übersicht aller aktiven Pläne (Monitoring, hält nie an) -------------

# Schnelle Einzel-Regeln je Plan (nur das, was HALT_FREIGABE braucht, statt des
# vollen `pruefe_plan`: gemessen 1,05 s statt 7,1 s für 232 Pläne, BW-5-Plan §11).
# R2 und R3 teilen EINE Funktion (ein Check-K-Lauf je Plan, nicht zwei).
_UEBERSICHT_EIGEN = {"R2": _k_befunde, "R3": _k_befunde, "R4": _r4, "R5b": _r5_kurzfelder,
                     "R5c": _r5c, "R6": _r6, "R9": _r9}
# Regeln, die nur der Paar-Abgleich liefert; ihr Befund hängt am Hauptplan (E1).
_UEBERSICHT_PAAR = ("R7", "R8")


def uebersicht_halt_regeln(root=None, plaene=None, freigabe=None):
    """Je aktivem Plan die harten Formfunde (R2/R3/R4/R5b/R5c/R9).
    R6/R7/R8 melden nur und stehen nicht in der Standard-Uebersicht.
    Reine Anzeige: keine Set-Zuteilung, kein Auftrag, kein Halt in der Uebersicht.
    Das Tor haelt nach `entscheide_weitergabe` an (Papier gilt als angefasst).

    Wächst `HALT_FREIGABE`, wächst die Übersicht ohne Bau: eine Regel ohne
    schnelle Einzel-Prüfung wird über das volle `pruefe_plan` gerechnet
    (langsamer, nicht still: `voll_geprueft` nennt sie).

    Ein nicht lesbarer Plan bricht die Übersicht nicht ab; er steht in
    `fehler` (laut, je Plan) und gilt als nicht geprüft."""
    t0 = time.perf_counter()
    root = os.path.abspath(root or _ROOT)
    root_real = os.path.realpath(root)
    freigabe = tuple(HALT_FREIGABE if freigabe is None else freigabe)
    plaene = list(_plan_menge(root) if plaene is None else plaene)
    eigen = [r for r in freigabe if r in _UEBERSICHT_EIGEN]
    paar = [r for r in freigabe if r in _UEBERSICHT_PAAR]
    voll = [r for r in freigabe if r not in _UEBERSICHT_EIGEN and r not in _UEBERSICHT_PAAR]

    real = {}   # realpath je Datei einmal (Windows: teurer Systemaufruf je Befund)

    def _real(pfad):
        if pfad not in real:
            real[pfad] = os.path.realpath(pfad)
        return real[pfad]

    def _rel(pfad):
        try:
            return os.path.relpath(_real(pfad), root_real).replace(os.sep, "/")
        except ValueError:
            return str(pfad).replace("\\", "/")

    befunde, fehler, gelesen = [], [], 0
    for p in plaene:
        try:
            typ = _doc_typ(p)
            if typ == "konzept":
                continue            # Konzepte halten nie (Beispiel 7)
            if typ != "bauplan":
                raise KernFehler("kein Bauplan/Konzept: %s" % p)
            text = _lies(p)
            gelesen += 1
            for fn in dict.fromkeys(_UEBERSICHT_EIGEN[regel] for regel in eigen):
                befunde += fn(text, p)
            if voll:
                befunde += [b for b in pruefe_plan(text, p)
                            if b["regel"] in voll or freigabe_kennung(b) in voll]
            # Gleiche Vorbereitung wie `wellen_hauptplan`: HTML-Kommentare
            # können den Kopf-Marker teilen. Erst danach ist der Vorfilter
            # sicher; das eigentliche Urteil bleibt bei `wellen_hauptplan`.
            if paar and "**Hauptplan:**" in gv._HTML_KOMMENTAR_RE.sub(
                    "", gv._text_ohne_code_fences(text)):
                haupt = gv.wellen_hauptplan(text, p)
                if haupt is not None:
                    befunde += [b for b in pruefe_paar(_lies(haupt[0]), haupt[0], text, p)
                                if b["regel"] in paar]
        except (KernFehler, OSError, UnicodeError) as exc:
            fehler.append((_rel(p), "%s: %s" % (type(exc).__name__, exc)))

    gesehen, haltende = set(), {}
    for b in _sortiert(befunde):
        schluessel = (b["regel"], _real(b["datei"]), b["zeile"], b["detail"])
        if schluessel in gesehen:
            continue
        gesehen.add(schluessel)
        if entscheide_weitergabe([b], "angefasst", "abschluss", freigabe)["haelt_an"]:
            haltende.setdefault(_rel(b["datei"]), []).append(b)
    je_regel = {r: sum(1 for bs in haltende.values()
                       if any(r in (b["regel"], freigabe_kennung(b)) for b in bs))
                for r in freigabe}
    return {"plaene": len(plaene), "gelesen": gelesen, "freigabe": freigabe,
            "haltende_plaene": dict(sorted(haltende.items())), "je_regel": je_regel,
            "voll_geprueft": voll, "fehler": fehler,
            "laufzeit_s": round(time.perf_counter() - t0, 3)}


def uebersicht_zeile(ue):
    """Eine Zusammenfassungszeile der Übersicht (BW5-5/BW5-7, eine Fassung)."""
    regeln = " · ".join("%s %d" % (r, n) for r, n in ue["je_regel"].items())
    zeile = ("%d von %d aktiven Plänen würden beim Anfassen anhalten (%s; freigegeben: %s)"
             % (len(ue["haltende_plaene"]), ue["plaene"], regeln or "—",
                ", ".join(ue["freigabe"]) or "keine"))
    if ue["fehler"]:
        zeile += " · ⚠ %d Plan/Pläne nicht geprüft" % len(ue["fehler"])
    return zeile


def _lies(pfad):
    with open(pfad, encoding="utf-8") as fh:
        return fh.read()


def _gleich_datei(text, pfad):
    return _lies(pfad).replace("\r\n", "\n") == text.replace("\r\n", "\n")


def _ist_welle_dieses_hauptplans(pfad, haupt_anker):
    """Vorhandener Wellen-Bauplan, dessen Kopf-Link `Hauptplan:` auf `haupt_anker` zeigt."""
    try:
        text = _lies(pfad)
    except (OSError, UnicodeDecodeError):
        return False
    haupt = gv.wellen_hauptplan(text, pfad)
    return haupt is not None and haupt[0] == haupt_anker


def pruefe_paar(hauptplan_text, hauptplan_pfad, wellenplan_text, wellenplan_pfad):
    """Abgleich Hauptplan/Wellen-Bauplan: R6 (Paar gueltig), R7, R8 -> Liste von Befunden.
    R6 hier = der Wellen-Bauplan verweist NICHT auf genau diesen Hauptplan (dann keine
    R7/R8). R7 meint nur die doppelte Zeile (zwei oder mehr Zeilen auf denselben
    Wellen-Plan). Eine fehlende Hauptplan-Zeile ist kein Befund (Hans 2026-11-30:
    R7-Pflicht entfaellt ersatzlos, der Rueck-Link R6 reicht) und gibt auch kein
    R8. Die Fortschritts-Zaehlung liest den Wellen-Bauplan ueber seinen Pfad
    (Vertrag von `zaehle_welle_fortschritt`); der uebergebene Text muss mit der Datei
    uebereinstimmen.
    R8 mit den zwei Korrekturen der Reha E2b: D2 — Park-Etappen zählen nur in der
    Richtung „Hauptplan ✅, Welle offen“ nicht als offen, und nur, wenn mindestens
    eine Etappe erledigt ist (`x >= 1`, sonst schlüpft die ganz geparkte Welle);
    in der Gegenrichtung bleibt `y` mit den Park-Etappen. D1 — Sammelzeilen (eine
    Hauptplan-Zeile mit Link auf zwei oder mehr Wellen-Pläne desselben Hauptplans;
    nicht vorhandene oder fremde Linkziele zählen nicht) bekommen keinen R8-Befund
    (Messung 4 von 97 Zeilen, R8-Messung des Plans).
    """
    if not _gleich_datei(wellenplan_text, wellenplan_pfad):
        raise KernFehler("Wellenplan-Text weicht von der Datei ab: %s" % wellenplan_pfad)
    haupt = gv.wellen_hauptplan(wellenplan_text, wellenplan_pfad)
    if haupt is None or haupt[0] != os.path.realpath(hauptplan_pfad):
        return [_befund("R6", wellenplan_pfad, _hauptplan_marker_zeile(wellenplan_text) or 1,
                        "Wellen-Bauplan verweist nicht auf den Hauptplan %s in voller Form"
                        % os.path.basename(hauptplan_pfad), "form")]
    ziel = os.path.realpath(wellenplan_pfad)
    name = os.path.basename(wellenplan_pfad)
    haupt_anker = os.path.realpath(hauptplan_pfad)
    _bereich, tabellen = _wellen_tabellen(hauptplan_text)
    zeilen_mit_link = []  # (zeile, status_zelle, ziel_menge_der_zeile)
    for tabelle in tabellen:
        status_spalte = bauplan_lookup._col_index(tabelle["header_cols"], "Status", "Zustand", "Stand")
        erste = _zeile_bei(hauptplan_text, tabelle["header_start"])
        for i, zeile in enumerate(hauptplan_text[tabelle["header_start"]:tabelle["body_end"]].split("\n")[2:], start=2):
            ziele_der_zeile = [gv._hauptplan_link_ziel(m.group(2), hauptplan_pfad)
                               for m in _LINK_RE.finditer(zeile)]
            if ziel in ziele_der_zeile:
                zellen = [c.strip() for c in zeile.strip().strip("|").split("|")]
                zeilen_mit_link.append((erste + i, zellen[status_spalte], ziele_der_zeile))
    if not zeilen_mit_link:
        return []
    if len(zeilen_mit_link) > 1:
        return [_befund("R7", hauptplan_pfad, z,
                        "%d Zeilen mit Link auf %s (verlangt: höchstens eine)" % (len(zeilen_mit_link), name),
                        "paar") for z, _, _ in zeilen_mit_link]
    zeile, status, ziele_der_zeile = zeilen_mit_link[0]
    # D1: Sammelzeile — die Zeile verlinkt neben diesem Wellen-Plan mindestens einen
    # weiteren vorhandenen Wellen-Plan desselben Hauptplans; sie bekommt keinen R8-Befund.
    # Fehlende oder fremde Linkziele zaehlen nicht (gleiche Pruefung wie oben).
    if any(_ist_welle_dieses_hauptplans(z, haupt_anker)
           for z in set(ziele_der_zeile) if z is not None and z not in (ziel, haupt_anker)):
        return []
    marker = bauplan_lookup._fuehrender_marker(status)
    fortschritt = bauplan_lookup.zaehle_welle_fortschritt(wellenplan_pfad, mit_park=True)
    if fortschritt is None or marker is None:
        return []
    x, y, _laufend, park = fortschritt
    # D2: korrigierte Formel — die Klausel `x = 0` stammt aus der Kontra-Prüfung
    # (ganz geparkte Welle: `x = 0`, `y = p`; dann wäre `x < y - p` falsch).
    if marker == "✅":
        widerspruch = (x == 0) or (x < y - park)
    elif marker in ("🔜", "📋"):
        widerspruch = y > 0 and x == y
    else:
        widerspruch = False
    if not widerspruch:
        return []
    tabelle = bauplan_lookup._find_hans_uebersicht_table(wellenplan_text)
    welle_zeile = _zeile_bei(wellenplan_text, tabelle["header_start"]) if tabelle is not None else 1
    detail = ("Widerspruch: Hauptplan-Zeile %s:%d steht auf %s, Wellen-Bauplan %s zählt %d von %d Etappen ✅"
              % (os.path.basename(hauptplan_pfad), zeile, marker, name, x, y))
    # W3: eingefrorene Tabellen sind Historie, die Geltung steht am Ticket.
    return [_befund("R8", hauptplan_pfad, zeile, detail, "hinweis"),
            _befund("R8", wellenplan_pfad, welle_zeile, detail, "hinweis")]


# --- BW-3: Messlauf ----------------------------------------------------------------------------

HANDPROBE_ANZAHL = 20
HANDPROBE_REGELN = ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R11", "R12", "R13")
# Verworfene Regeln: kein Emitter, im Messlauf transparent mit Status und 0 Treffern ausgewiesen.
REGEL_STATUS = {
    "R14": {"status": "verworfen", "aktiv": False, "treffer": 0,
            "grund": "Namens-Vermutung (Wellen-Name ohne Kopf-Feld Hauptplan) ergab in der "
                     "unabhaengigen Handprobe 20 von 20 Fehlalarme; Router-Entscheid: verworfen",
            "beleg": "plan/_runtime/W-DOCWACHT-BW2-BW3-1_handprobe_hinweis.json"},
}
KONTEXT_ZEILEN = 3
_GROESSE_RE = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+(?:,\d+)?)\s*(Bytes?|kB|KB)\b")


def _r3_kriterium(detail):
    """Kriteriums-Frage eines R3-Befunds (Probe-Urteil je Frage), aus dem Check-K-Detail."""
    for anfang, name in (("Tabellenzelle mit", "tabellenzelle"), ("Park-Status", "park-status"),
                         ("Status-Zelle", "status-zelle"), ("keine 6-Marker-Legende", "legende")):
        if detail.startswith(anfang):
            return name
    raise KernFehler("R3-Detail ohne Kriteriums-Frage: %s" % detail)


def _git(root, *argumente):
    r = subprocess.run(["git", "-C", root, *argumente], capture_output=True, text=True,
                       encoding="utf-8")
    if r.returncode != 0:
        raise KernFehler("git %s: %s" % (" ".join(argumente), r.stderr.strip()))
    return r.stdout.strip()


def _plan_menge(root):
    ref = {"C24_BAUPLAN_GLOBS": [root + "/" + g for g in hc.C24_BAUPLAN_GLOBS]}
    return hc._c24_plaene(ref, hc.make_is_excluded(()))


def _ordner(root, pfad):
    rel = os.path.relpath(pfad, root).replace(os.sep, "/")
    # "reno" = Papiere in der Vorhaben-Tiefe <bereich>/<nr>-<name>/ (Quelle: papier_pfade, kein eigenes Muster).
    reno = papier_pfade.vorhaben_ordner(rel) is not None
    return ("reno" if reno else "bau"), rel


def _kontext(texte, pfad, zeile):
    zeilen = texte[pfad].split("\n")
    von = max(0, zeile - 1 - KONTEXT_ZEILEN)
    bis = min(len(zeilen), zeile + KONTEXT_ZEILEN)
    return ["%d: %s" % (i + 1, zeilen[i]) for i in range(von, bis)]


def _bearbeiter(text):
    for zeile in _kopf_text(text).split("\n"):
        if zeile.lstrip().startswith(">"):
            continue
        m = re.search(r"\*\*Bearbeiter:\*\*\s*([^·\n]*)", zeile)
        if m:
            kennungen = re.findall(r"set-[a-z0-9]+(?:-[0-9]+)?", m.group(1))
            return kennungen[0] if kennungen else "(Feld ohne erkennbare Kennung)"
    return "(ohne Feld)"


def _ausfall_groessen(root):
    """Roh-Erhebung: Zeilen mit 'Prompt is too long' in der Ausfall-Akte und den Protokollen,
    mit den im Umfeld genannten Groessen. Keine Auswahl und keine Deutung."""
    quellen = [os.path.join(root, "docs", "befunde", "MEMO_Pruefer-Ausfaelle.md")]
    # Ticket #2019: neue Ausfall-Zeilen liegen als Einzeldateien neben der Hauptdatei.
    edir = os.path.join(root, "docs", "befunde", "ausfaelle")
    if os.path.isdir(edir):   # Ordner entsteht erst mit der ersten neuen Zeile
        quellen += [os.path.join(edir, n) for n in sorted(os.listdir(edir)) if n.endswith(".md")]
    pdir = os.path.join(root, "_archive", "plan", "protokolle")
    if os.path.isdir(pdir):   # W-ABBAU-5: Protokolle liegen im Archiv; fehlender Ordner ist kein Fehler
        quellen += [os.path.join(pdir, n) for n in sorted(os.listdir(pdir)) if n.startswith("PROT_2026-10-")]
    out = []
    for q in quellen:
        with open(q, encoding="utf-8") as fh:
            for nr, zeile in enumerate(fh, start=1):
                m = re.search(r"Prompt is too long", zeile, re.IGNORECASE)
                if not m:
                    continue
                umfeld = zeile[max(0, m.start() - 250):m.end() + 250]
                out.append({"quelle": "%s:%d" % (os.path.relpath(q, root).replace(os.sep, "/"), nr),
                            "groessen": [" ".join(g) for g in _GROESSE_RE.findall(umfeld)],
                            "auszug": umfeld.strip()})
    return out


def messung(root, seit, seed):
    """Misst alle aktiven Baupläne beider Ordner. Gibt (ergebnis, handprobe, alle_befunde) zurueck."""
    root = os.path.abspath(root)
    plaene = _plan_menge(root)
    texte, befunde, ordner_von, git_datum, bearbeiter = {}, [], {}, {}, Counter()
    groessen = []
    t0 = time.perf_counter()
    for p in plaene:
        texte[p] = _lies(p)
    t_lesen = time.perf_counter() - t0
    t0 = time.perf_counter()
    for p in plaene:
        befunde += [dict(b, ordner=_ordner(root, p)[0]) for b in pruefe_plan(texte[p], p)]
    t_plan = time.perf_counter() - t0
    t0 = time.perf_counter()
    paare = 0
    for p in plaene:
        haupt = gv.wellen_hauptplan(texte[p], p)
        if haupt is None:
            continue
        paare += 1
        for b in pruefe_paar(haupt[1], haupt[0], texte[p], p):
            befunde.append(dict(b, ordner=_ordner(root, b["datei"])[0]))
            if b["datei"] not in texte:
                texte[b["datei"]] = _lies(b["datei"])
    t_paar = time.perf_counter() - t0
    for p in plaene:
        ordner_von[p], _rel = _ordner(root, p)
        datum = _git(root, "log", "-1", "--format=%cs", "--", os.path.relpath(p, root))
        git_datum[p] = datum if datum else None
        bearbeiter[(ordner_von[p], _bearbeiter(texte[p]))] += 1
        groessen.append((len(texte[p]), os.path.basename(p)))

    real = {os.path.realpath(p): p for p in plaene}
    for b in befunde:
        p = real.get(os.path.realpath(b["datei"]))
        b["seit"] = p is not None and git_datum[p] is not None and git_datum[p] >= seit
    tabelle = {}
    for b in befunde:
        zelle = tabelle.setdefault((b["regel"], b["ordner"]),
                                   {"treffer": 0, "plaene": set(), "treffer_seit": 0, "plaene_seit": set()})
        zelle["treffer"] += 1
        zelle["plaene"].add(b["datei"])
        if b["seit"]:
            zelle["treffer_seit"] += 1
            zelle["plaene_seit"].add(b["datei"])
    je_regel = [{"regel": r, "ordner": o, "treffer": z["treffer"], "plaene": len(z["plaene"]),
                 "treffer_seit": z["treffer_seit"], "plaene_seit": len(z["plaene_seit"])}
                for (r, o), z in sorted(tabelle.items(), key=lambda kv: (int(kv[0][0][1:]), kv[0][1]))]
    zahlen = sorted(g for g, _ in groessen)
    for regel in REGEL_STATUS:
        if any(b["regel"] == regel for b in befunde):
            raise KernFehler("verworfene Regel %s liefert Befunde" % regel)
    ergebnis = {
        "root": root, "head": _git(root, "rev-parse", "--short", "HEAD"), "seit": seit, "seed": seed,
        "glob_quelle": list(hc.C24_BAUPLAN_GLOBS),
        "plaene": {"gesamt": len(plaene),
                   "reno": sum(1 for o in ordner_von.values() if o == "reno"),
                   "bau": sum(1 for o in ordner_von.values() if o == "bau"),
                   "ohne_git_datum": sum(1 for d in git_datum.values() if d is None),
                   "seit": sum(1 for d in git_datum.values() if d is not None and d >= seit),
                   "wellen_paare": paare},
        "laufzeit_s": {"lesen": round(t_lesen, 3), "pruefe_plan_alle": round(t_plan, 3),
                       "pruefe_paar_alle": round(t_paar, 3)},
        "je_regel_und_ordner": je_regel,
        "regel_status": REGEL_STATUS,
        "r10_groesse_zeichen": {"median": int(statistics.median(zahlen)), "max": zahlen[-1],
                                "ueber_100000": sum(1 for g in zahlen if g > 100000),
                                "ueber_200000": sum(1 for g in zahlen if g > 200000),
                                "ueber_400000": sum(1 for g in zahlen if g > 400000),
                                "groesste": sorted(groessen, reverse=True)[:6]},
        "r10_ausfall_groessen_roh": _ausfall_groessen(root),
        "bearbeiter_uebersicht": [{"ordner": o, "bearbeiter": b, "plaene": n}
                                  for (o, b), n in sorted(bearbeiter.items())],
        "git_datum": {os.path.relpath(p, root).replace(os.sep, "/"): d for p, d in git_datum.items()},
    }
    zufall = random.Random(seed)
    handprobe = {"seed": seed, "anzahl_je_regel": HANDPROBE_ANZAHL, "regeln": {},
                 "regel_status": REGEL_STATUS}
    for regel in HANDPROBE_REGELN:
        treffer = sorted((b for b in befunde if b["regel"] == regel),
                         key=lambda b: (b["datei"], b["zeile"], b["detail"]))
        wahl = treffer if len(treffer) <= HANDPROBE_ANZAHL else zufall.sample(treffer, HANDPROBE_ANZAHL)
        eintraege = []
        for i, b in enumerate(wahl, start=1):
            eintrag = {"id": "%s-%02d" % (regel, i), "regel": regel, "art": b["art"], "ordner": b["ordner"],
                       "datei": os.path.relpath(b["datei"], root).replace(os.sep, "/"), "zeile": b["zeile"],
                       "detail": b["detail"], "kontext": _kontext(texte, b["datei"], b["zeile"]),
                       "urteil": None, "begruendung": None}
            if b.get("teil"):
                eintrag["teil"] = b["teil"]
            if regel == "R3":
                eintrag["kriterium"] = _r3_kriterium(b["detail"])
            if b["art"] == "paar" or regel == "R8":
                eintrag["gegenstelle"] = [
                    {"datei": os.path.relpath(g["datei"], root).replace(os.sep, "/"), "zeile": g["zeile"],
                     "kontext": _kontext(texte, g["datei"], g["zeile"])}
                    for g in befunde if g["regel"] == regel and g["detail"] == b["detail"]
                    and (g["datei"], g["zeile"]) != (b["datei"], b["zeile"])]
            eintraege.append(eintrag)
        handprobe["regeln"][regel] = {"treffer_gesamt": len(treffer), "gezogen": len(eintraege),
                                      "eintraege": eintraege}
    return ergebnis, handprobe, befunde


def _cli_pruefen(pfad):
    print(json.dumps(pruefe_plan(_lies(pfad), pfad), ensure_ascii=False, indent=1))
    return 0  # BW-2b: Befunde aendern den Exit-Code nicht


def _cli_messung(args):
    from utils import atomic_write_json
    ergebnis, handprobe, befunde = messung(args.root, args.seit, args.seed)
    os.makedirs(args.out, exist_ok=True)
    atomic_write_json(os.path.join(args.out, "messung.json"), ergebnis, caller_hint="docwacht-messung")
    atomic_write_json(os.path.join(args.out, "handprobe.json"), handprobe, caller_hint="docwacht-messung")
    atomic_write_json(os.path.join(args.out, "befunde_alle.json"), befunde, caller_hint="docwacht-messung")
    print(json.dumps({k: ergebnis[k] for k in ("head", "plaene", "laufzeit_s", "je_regel_und_ordner",
                                             "regel_status")},
                     ensure_ascii=False, indent=1))
    return 0


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="befehl", required=True)
    p1 = sub.add_parser("pruefen", help="Befunde eines Plans als JSON (Exit 0 auch mit Befunden)")
    p1.add_argument("pfad")
    p2 = sub.add_parser("messung", help="Bestandsmessung ueber alle aktiven Baupläne beider Ordner")
    p2.add_argument("--out", required=True)
    p2.add_argument("--seit", required=True)
    p2.add_argument("--seed", required=True, type=int)
    p2.add_argument("--root", default=_ROOT)
    args = parser.parse_args(argv)
    if args.befehl == "pruefen":
        return _cli_pruefen(args.pfad)
    return _cli_messung(args)


if __name__ == "__main__":
    sys.exit(main())
