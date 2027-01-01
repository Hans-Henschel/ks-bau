#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zaehlung "durchgewinkt / geaendert / offen" (Ticket #1348, W-RG-3b): reine Funktionen, kein Netz, kein gh.

Liest keine Tagesschnappschuesse, sondern den Kommentar-Verlauf der Tickets (Karte `BAUPLAN_SYS-DECISION-LAYER-01.md`,
Welle W-RG-3b, Punkt 2 bis 4 und 6). `scripts/zu_hans.py` holt die Daten (GraphQL) und ruft hier `zaehle`.

Ticket-Form (Muster der GraphQL-Antwort, vom Aufrufer so gebaut):
  {"number", "state" ("OPEN"|"CLOSED"), "body", "closedAt", "labels": [Namen],
   "comments": [{"createdAt", "body", "url", optional "author"}] (alt -> neu),
   "events": [{"typ": "LABELED"|"UNLABELED", "createdAt"}]}   # nur die Marke `wartet-auf-hans`

Ein Halt ist ein Paar (Ticket, Anker). Klassen: durchgewinkt . geaendert . unsicher . offen. "unsicher" ist keine
vierte Klasse, sondern die Menge der beantworteten Halte, deren Klasse der Wortlaut oder der Bezug nicht traegt.
Alle Grenzen und Wortlisten stehen unten mit Wert + Quelle + Folge; nichts wird still gekuerzt.
"""
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

import wartet_marke  # noqa: E402

MARKE = wartet_marke.MARKE

# Messbeginn 2026-11-05T16:19:13Z | Quelle: einziger Protokoll-Lauf von W-RG-3 (`messung_2026-11-05.md` §a) |
# Folge: Antworten davor zaehlen fuer Start-Halte nicht.
MESSBEGINN = "2026-11-05T16:19:13Z"

# Zitat-Grenze 120 Zeichen, Wort-Grenze 6 Woerter | Quelle: Prototyp an 103 Antwort-Eintraegen (praxistest.md §4) |
# Folge: ein laengeres Zitat ist Freitext (unsicher); die Grenze betrifft nur die Erkennung, nie die Ablage.
ZITAT_MAX = 120
WORT_MAX = 6
# Datums-Toleranz 1 Tag | Quelle: 62 von 64 Datums-Faellen passen, 2 sind Altzitate (praxistest.md §2) |
# Folge: ein Altzitat zaehlt nicht als Antwort.
DATUM_TOLERANZ_TAGE = 1
# Beleg-Satz in der Tabelle: hoechstens 120 Zeichen (gleiche Grenze wie oben); die Fall-Datei traegt den vollen Text.
TABELLE_ZITAT_MAX = 120

# Fenster 60 s fuer eine Antwort nach dem Entfernen der Marke | Quelle: echte Abstaende der Faelle "Marke entfernt, dann
# Antwort" (drei Faelle mit 2 bis 3 s, danach der naechste mit 621 s; Stichprobe 2026-11-06, nur 3 Treffer = kleine Messung) |
# Folge: eine Antwort bis 60 s nach dem Marken-Ende gehoert zum Halt; eine spaetere bleibt "beantwortet ohne Wortlaut".
ANTWORT_FENSTER_S = 60
# Passt-Wert 0,25 fuer den Frage-Abgleich von M1 (ganze Inhaltswoerter, dazu gleiche Kennungen) | Quelle: 40 echte Paare
# aus genannter Frage und Halt-Text (31 ohne gemeinsames Wort; 0,14, 0,14 und 0,20 = Antwort auf eine andere Frage;
# 0,25, 0,29 und 0,50 = echte Treffer laut Handpruefung; Stichprobe 2026-11-06, Luecke 0,20 bis 0,25 sehr schmal) |
# Folge: ab 0,25 gilt M1, darunter "Bezug unsicher"; ein Wert nahe an der Luecke kippt einzelne Halte.
PASST_MIN = 0.25

FASSUNG = "w-rg-3b-4"
DURCH, GEAENDERT, UNSICHER, OFFEN = "durchgewinkt", "geaendert", "unsicher", "offen"
GRUND_BEZUG = "Bezug unsicher"
GRUND_OHNE_WORTLAUT = "beantwortet ohne Wortlaut"
KORREKTUR_WERTE = {"durch": DURCH, "geaendert": GEAENDERT, "offen": OFFEN}

# ------------------------------------------------------------------ Antwort-Erkenner (Punkt 3)

_Z_FORM = re.compile(
    r"(?im)^[\s*_>#-]*(?:(?:Abnahme|Entscheid(?:ung)?|Go|Antwort(?: von)?|Freigabe)\s+Hans\b|"
    r"Hans['’]?\s+(?:Entscheid\w*|Antwort|Abnahme|Wort|Ja|Go|Freigabe)\b|Hans\s*[:,]|Hans\s+20\d\d-\d\d-\d\d|"
    r"Wortlaut Hans|Hans-(?:Freigabe|Ja|Entscheid\w*)|"
    # "Abnahme W-ABBAU-11, Hans 2026-…" (Welle-Name mit Ziffer zwischen Form und Hans)
    r"(?:Abnahme|Entscheid(?:ung)?|Go|Freigabe)\s+[\w-]*\d[\w-]*,\s*Hans\b|"
    # Entscheid-Block des Routers: "## Entscheid 2026-11-06 (ticket-1358)" und in der naechsten Zeile "Wortlaut: „…“"
    r"Entscheid(?:ung)?\s+20\d\d-\d\d-\d\d\s*(?:\([^)\n]*\))?\s*\n\s*Wortlaut\s*:)")
# Hans-Antwort am Wortlaut (Zeilenanfang "Hans:", "Abnahme Hans", "Entscheid Hans", "Hans' Wort/Ja/Go",
# "Hans <Datum>", "Wortlaut Hans", "Hans-Freigabe"); wortgleich aus dem Einordnungs-Kern uebernommen (#2916).
_HANS_ANTWORT = re.compile(
    r"(?im)^[\s*_>#-]*(?:Hans\s*[:,]|Antwort(?: von)? Hans|Abnahme Hans|Entscheid(?:ung)? Hans|"
    r"Hans['’]?\s+(?:Entscheid|Antwort|Wort|Ja|Go)\b|Hans\s+20\d\d-\d\d-\d\d|Wortlaut Hans|Hans-(?:Freigabe|Ja|Entscheid))")
_S_FORM = re.compile(
    r"(?i)(?:\bauf\s+Hans['’]?\s+(?:Wort|Ja|Go|Antwort|Entscheid\w*)|\(Hans\s*:|\bHans\s+im\s+Chat\b|"
    r"\bHans-(?:Entscheid\w*|Freigabe|Ja|Wort|Antwort)\b|"
    r"\bHans['’]?\s+(?:Wort|Ja|Go)\b)")
_OPTION = re.compile(r"Option\s+[„\"“]")
_HANS = re.compile(r"\bHans\b")
# Einfache Anfuehrungszeichen zaehlen nur als Zitat, wenn sie nicht in einem Wort stehen ("Hans' Wort" ist kein Zitat).
_QU = re.compile(r"[„\"“]([^„\"“”]+)[“”\"]|(?<!\w)'(?=\S)([^'\n„“”\"]+?)(?<=\S)'(?!\w)")
# Das Zitat der Frage ("Antwort auf „…“") ist nie Hans' Wortlaut.
_FRAGE_ZITAT = re.compile(
    r"(?i)(Antwort\s+auf|auf\s+(?:die|diese|den)\s+\w+|\bauf)\s*[:,]?\s*"
    r"(?:[„\"“]([^„\"“”]*)[“”\"]|(?<!\w)'([^'\n]*)'(?!\w))")
_DATUM = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
# Uebernahme: Hans-Wort aus dem Chat eines anderen Tickets ("Wortlaut Hans in #1289", "Hans im Mini #817")
_UEBERNAHME = re.compile(r"\bHans\b[^„\"“\n]{0,60}?(?:\bin|Mini|Planer|Chat|\bauf)(?:\s+von)?\s+#(\d+)")
# Satzmitte: "Hans, 2026-11-05, wörtlich: „…“" (Hans, optional Datum, optional "wörtlich"/"Wortlaut", dann das Zitat)
_S_ZITAT = re.compile(r"\bHans,?\s*(?:20\d\d-\d\d-\d\d,?\s*)?(?:wörtlich|Wortlaut)?\s*:?\s*(?:[„\"“]|(?<!\w)')")
_ANDERER_CHAT = re.compile(r"(?:Mini|Planer|Chat)(?:\s+von)?\s+#(\d+)")
_ANTWORT_AUF_TICKET = re.compile(r"(?i)Antwort\s+auf\s+(?:\w+\s+)?#(\d+)")
_FREMD = re.compile(r"#(\d+)")

START = re.compile(r"(?:ja|go|abgenommen|passt|ok|beides ja|alles ab|alle (?:zwei|drei|vier|fünf)|"
                   r"alle(?: \w+)? (?:ja|ab)|\d+ ab)\b")
NEG = re.compile(r"\b(?:nein|aber|ohne|außer|zusatz\w*|zusätz\w*|verwerf\w*|nicht|statt)\b|alles nicht")
_RAND = re.compile(r"^[\W_]+|[\W_]+$")


def _rein(z):
    """Gemeinsame Normalisierung fuer Wortlaut und M4, inklusive Options-Ziffer.

    Nur Randzeichen entfernen: ein Zusatz im Inneren darf nie verschwinden.
    """
    return _RAND.sub("", _normalisiere_zitat(z))


_ZIFFER = re.compile(r"[\(\[]?\s*[0-9a-z]\s*[\)\]]?[.!]?")
_SKALA = re.compile(r"\b1\s*[=:–-]\s*\S+.*?\b2\s*[=:–-]\s*\S+", re.DOTALL)

_M1 = re.compile(r"(Antwort auf|auf die (?:Frage|Optionen|Vorlage|Abnahme-Vorlage)|auf diese Frage|"
                 r"auf den Vorschlag|\bauf „[^“”]{8,}[“”]|\bauf \"[^\"]{8,}\"|(?<!\w)auf '[^'\n]{8,}')")
# "Nichts neues ..." ist kein Ende: die Frage steht noch (z. B. "Nichts neues (Abnahme ... bleibt offen)").
# Eine Quelle fuer `_ist_nichts` (Ende-Pruefung) und `_M2` (Bezug-Erkenner).
_NICHTS_NEUES = re.compile(r"(?i)nichts\s+neues\b")
_M2 = re.compile(r"(?im)^\s*\**\s*Wartet auf Hans\**\s*:\s*\**\s*Nichts(?!\s+neues\b)")
_WARTET_IRGENDWO = re.compile(r"(?i)Wartet auf Hans\s*:")


def _tag(zeit):
    return datetime.strptime(zeit[:10], "%Y-%m-%d").date()


def _normalisiere_zitat(q):
    q = re.sub(r"\s+\(\d\)\s*[.!?,;:]*$", "", q.lower().strip())
    q = _RAND.sub("", q.lower().strip())
    q = re.sub(r"^\(?\d\)?\s*[:\-–.]\s*", "", q)
    q = re.sub(r"\s*\(\d\)\s*$", "", q)
    q = re.sub(r"^\d\s+(?=[a-zäöü])", "", q)
    return _RAND.sub("", q.strip())


def klassifiziere(zitat, skala=False):
    """Klasse des Wortlauts: (`a` sicher durchgewinkt | `b` sicher geaendert | `u` unsicher, Grund).
    Grund nur bei `u`: "ohne Zitat" . "Ziffer" . "Freitext". `skala`: die offene Frage nennt "1 = …, 2 = …"."""
    if zitat is None:
        return "u", "ohne Zitat"
    if len(zitat) > ZITAT_MAX:
        return "u", "Freitext"
    roh = zitat.strip().lower().rstrip(" ,;:")
    n = _rein(zitat)
    if n in ("1", "a"):
        return ("u", "Ziffer") if skala else ("a", "")
    if n in ("ja", "go"):
        return "a", ""
    if NEG.search(n):
        return "b", ""
    if START.match(n) and len(n.split()) <= WORT_MAX:
        return "a", ""
    if _ZIFFER.fullmatch(roh):
        return "u", "Ziffer"
    return "u", "Freitext"


def _ohne_bilanz(kommentar):
    """AB-1 (#6418): Kommentar ohne die zitierte Bilanz im Auto-Stand; einmal beim Einlesen, danach nur dieser."""
    return dict(kommentar, body=wartet_marke.bilanz_abtrennen(kommentar.get("body") or "")[0])


def antwort_eintrag(kommentar, ticket_nr):
    """Hans' Antwort in einem Kommentar oder None (Einzelheiten: `_pruefe_eintrag`)."""
    return _pruefe_eintrag(_ohne_bilanz(kommentar or {}), ticket_nr)[0]


def _zitat_aus(q):
    """Text des Zitats eines `_QU`-Treffers (doppelte oder einfache Anfuehrungszeichen) oder None."""
    return None if q is None else (q.group(1) if q.group(1) is not None else q.group(2))


def _pruefe_eintrag(kommentar, ticket_nr):
    """(Eintrag oder None, uebernahme). Eintrag = {"zitat": erstes Zitat nach der Hans-Form oder None, "form":
    "zeile"|"satz"}. Kein Eintrag: Altzitat (Datum im Hans-Wort mehr als 1 Tag vom Kommentardatum) und Uebernahme aus
    einem anderen Ticket ("in #<andere Nr>" / "Mini #<andere Nr>" als Quelle); nur die Uebernahme meldet
    `uebernahme` = True (Berichtspunkt 1 zaehlt sie wie die Karte als Antwort-Eintrag mit Quelle an anderer Stelle)."""
    text = (kommentar or {}).get("body") or ""
    zeile_pos = [m.start() for m in (_Z_FORM.search(text), _HANS_ANTWORT.search(text)) if m]
    satz_pos = [m.start() for m in (_S_FORM.search(text), _S_ZITAT.search(text)) if m]
    if _HANS.search(text):
        m = _OPTION.search(text)
        if m:
            satz_pos.append(m.start())
    if not zeile_pos and not satz_pos:
        return None, False
    pos = min(zeile_pos + satz_pos)
    # Frage-Zitate unkenntlich machen (gleiche Laenge, Positionen bleiben)
    bereinigt = text
    for fm in _FRAGE_ZITAT.finditer(text):
        wort = fm.group(1).lower().replace(" ", "")
        frage = fm.group(2) if fm.group(2) is not None else fm.group(3)
        if wort == "auf" and len(frage) < 8:
            continue
        bereinigt = bereinigt[:fm.start()] + " " * (fm.end() - fm.start()) + bereinigt[fm.end():]
    q = _QU.search(bereinigt, pos)
    if q is None and not zeile_pos:
        return None, False                        # Satzmitte-Form zaehlt nur mit woertlichem Zitat dahinter
    for um in list(_UEBERNAHME.finditer(bereinigt)) + list(_ANTWORT_AUF_TICKET.finditer(bereinigt)):
        if int(um.group(1)) != ticket_nr:
            return None, True                     # Uebernahme aus dem Chat eines anderen Tickets
    d = _DATUM.search(bereinigt[pos:pos + 80])
    zeit = (kommentar or {}).get("createdAt")
    if d and zeit:
        try:
            tag = datetime(int(d.group(1)), int(d.group(2)), int(d.group(3))).date()
        except ValueError:
            tag = None
        if tag is not None and abs((tag - _tag(zeit)).days) > DATUM_TOLERANZ_TAGE:
            return None, False
    return {"zitat": _zitat_aus(q), "form": "zeile" if zeile_pos else "satz"}, False


def _skala_in(frage):
    return bool(frage and _SKALA.search(frage))


_KENNUNG = re.compile(r"(?i)(?<![\w-])(?:[ewz]\d+[a-z]?|#\d+|w-[a-z]+-\d+[a-z]?)(?![\w-])")


def _kennungen(text):
    """Kennungen einer Frage (Etappe E6, Welle W1/W-ABBAU-11, Ziel Z1, Ticket #1363), kleingeschrieben."""
    return {k.lower() for k in _KENNUNG.findall(text or "")}


def _inhaltswoerter(text):
    """Inhaltswoerter fuer den Frage-Abgleich: ganze Woerter ab 4 Zeichen oder mit Ziffer ab 2 Zeichen, klein."""
    return {w for w in re.findall(r"[\wäöüß#]+", (text or "").lower())
            if len(w) >= 4 or (len(w) >= 2 and any(c.isdigit() for c in w))}


def _genannte_frage(body, m):
    """Der Frage-Text, den ein M1-Treffer nennt: das Zitat (im Treffer oder gleich dahinter), sonst der Satzrest bis
    Klammer oder Zeilenende (hoechstens 160 Zeichen)."""
    g = m.group(0)
    q = re.search(r"[„\"“]([^„\"“”]*)|(?<!\w)'([^'\n]*)", g)
    if q:
        return q.group(1) if q.group(1) is not None else q.group(2)
    rest = body[m.end():]
    q = re.match(r"\s*[:,]?\s*(?:[„\"“]([^„\"“”]*)[“”\"]|(?<!\w)'([^'\n]*)'(?!\w))", rest)
    if q:
        return q.group(1) if q.group(1) is not None else q.group(2)
    return re.split(r"[)\n]", rest.lstrip(" :,"), 1)[0][:160]


def frage_passt(genannt, frage):
    """Passt der genannte Frage-Text zur offenen Wartet-Zeile? Tragen beide eine Kennung, muss jede Kennung der
    genannten Frage in der Zeile stehen. Dazu: Anteil der Inhaltswoerter des genannten Textes, die in der Zeile stehen,
    mindestens PASST_MIN. Ohne Inhaltswoerter im genannten Text passt nichts."""
    k1, k2 = _kennungen(genannt), _kennungen(frage)
    if k1 and k2 and not k1 <= k2:
        return False                  # beide tragen eine Kennung, aber nicht dieselbe (Go fuer E6 gegen Go fuer E7)
    a = _inhaltswoerter(genannt)
    return bool(a) and len(a & _inhaltswoerter(frage)) / len(a) >= PASST_MIN


def _m1_urteil(body, frage):
    """None = der Kommentar nennt keine Frage (M1-Muster fehlt) . True = M1 gilt . False = er nennt eine Frage, die zur
    Wartet-Zeile `frage` dieses Halts nicht passt. Ist die Zeile unbekannt (leer oder None), gibt es nichts zu
    vergleichen: dann gilt das blosse Nennen wie bisher."""
    treffer = list(_M1.finditer(body or ""))
    if not treffer:
        return None
    if not frage:
        return True
    return any(frage_passt(_genannte_frage(body, m), frage) for m in treffer)


def bezug_merkmal(body, ticket_nr, zitat, skala, frage=None):
    """M1 . M2 . M4 oder "keins" (Karte Punkt 3, "Bezug zur offenen Frage"). `frage` = die offene Wartet-Zeile dieses
    Halts (M1 verlangt, dass die genannte Frage dazu passt)."""
    m1 = _m1_urteil(body, frage)
    if m1:
        return "M1"
    if _M2.search(body or ""):
        return "M2"               # wer die Zeile im selben Kommentar mit "Nichts" schliesst, zeigt seinen Bezug (Beispiel 1)
    if m1 is False:
        return "keins"            # der Kommentar sagt selbst, auf welche Frage er antwortet, und es ist nicht diese
    if zitat is not None and not skala:
        if _rein(zitat) in ("ja", "go", "1", "a"):
            fremd = {int(x) for x in _FREMD.findall(body or "")} - {ticket_nr}
            if not fremd:
                return "M4"
    return "keins"


def erkenner_kennzeichen():
    """Erste 12 Zeichen eines SHA-256 ueber Muster, Wortlisten und Fassung."""
    teile = [FASSUNG, str(ZITAT_MAX), str(WORT_MAX), str(DATUM_TOLERANZ_TAGE), str(ANTWORT_FENSTER_S), str(PASST_MIN),
             _HANS_ANTWORT.pattern]
    teile += [r.pattern for r in (_Z_FORM, _S_FORM, _OPTION, _QU, _FRAGE_ZITAT, _UEBERNAHME, _S_ZITAT, START, NEG,
                                  _RAND, _ZIFFER, _SKALA, _M1, _M2)]
    return hashlib.sha256("\n".join(teile).encode("utf-8")).hexdigest()[:12]


# ------------------------------------------------------------------ Halte aus dem Verlauf (Punkt 2)

def _norm_zeile(text):
    t = re.sub(r"\s+", " ", (text or "").lower()).strip()
    return t.strip(" \t.,;:!?*_-\"'„“”()")


def _jetzt():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Ticket:
    """Aufbereitete Sicht auf ein Ticket bis zum Mess-Ende."""

    def __init__(self, t, seit, ende):
        self.nr = t["number"]
        self.body = t.get("body") or ""
        self.seit, self.ende_zeit = seit, ende
        kom = [_ohne_bilanz(k) for k in (t.get("comments") or []) if (k.get("createdAt") or "") <= ende]
        self.kom = sorted(kom, key=lambda k: k.get("createdAt") or "")
        ev = [e for e in (t.get("events") or []) if (e.get("createdAt") or "") <= ende]
        self.ev = sorted(ev, key=lambda e: e["createdAt"])
        self.closed = (t.get("closedAt") if str(t.get("state", "")).upper() == "CLOSED" else None)
        if self.closed and self.closed > ende:
            self.closed = None
        self.labels = list(t.get("labels") or [])
        self.zeile = []          # je Kommentar: (inhalt, zustand) oder None
        self.eintrag = []        # je Kommentar: antwort_eintrag oder None
        self.uebernahme = []     # je Kommentar: Antwort aus dem Chat eines anderen Tickets (kein Eintrag)
        for k in self.kom:
            inhalt = wartet_marke._kommentar_zeile([k])
            self.zeile.append(None if inhalt is None else (inhalt, wartet_marke._zustand(inhalt)))
            e, uebernahme = _pruefe_eintrag(k, self.nr)
            self.eintrag.append(e)
            self.uebernahme.append(uebernahme)
        self.ignoriert = set()   # Indizes von UNLABELED-Ereignissen, die kein Halt-Ende waren (Marke wieder gesetzt)
        self._frage_cache = {}

    def frage_vor(self, i):
        """Offene Frage vor Kommentar i: juengste offene Wartet-Zeile, sonst Abschnitt im Ticket-Text, sonst None."""
        if i not in self._frage_cache:
            frage = None
            for j in range(i - 1, -1, -1):
                z = self.zeile[j]
                if z is not None and z[1] == wartet_marke.OFFEN:
                    frage = z[0]
                    break
            if frage is None:
                ab = wartet_marke._abschnitt(self.body)
                if ab is not None and wartet_marke._zustand(ab) == wartet_marke.OFFEN:
                    frage = ab
            self._frage_cache[i] = frage
        return self._frage_cache[i]

    def zeile_bis(self, zeit):
        """(zustand, inhalt) der juengsten Wartet-Zeile bis `zeit` (Kommentare, sonst Abschnitt) oder (None, None)."""
        z, _ort, inhalt = wartet_marke.wartet_zeile(
            self.body, [k for k in self.kom if (k.get("createdAt") or "") <= zeit])
        return z, inhalt

    def marke_bei(self, zeit):
        if self.ev:
            zustand = False
            for e in self.ev:
                if e["createdAt"] <= zeit:
                    zustand = e["typ"] == "LABELED"
            return zustand
        return MARKE in self.labels

    def eintrags_info(self, i, halt_text=None):
        """Wortlaut-Klasse, Grund, Bezug-Merkmal, Skala-Flag des Antwort-Eintrags in Kommentar i. `halt_text` = Wartet-
        Zeile des Halts, gegen den M1 geprueft wird (None: die juengste offene Zeile vor dem Kommentar)."""
        e = self.eintrag[i]
        skala = _skala_in(self.frage_vor(i))
        kl, grund = klassifiziere(e["zitat"], skala)
        frage = self.frage_vor(i) if halt_text is None else halt_text
        merkmal = bezug_merkmal(self.kom[i].get("body"), self.nr, e["zitat"], skala, frage)
        reine_1a = e["zitat"] is not None and _rein(e["zitat"]) in ("1", "a")
        skala_wirkt = bool(skala and reine_1a)
        # reines "1"/"a" als Wortlaut: die Klasse "durchgewinkt" beruht allein auf Hans' Wort, dass es wie "Ja" zaehlt
        nur_wegen_1a = bool(kl == "a" and reine_1a)
        return {"wortlaut": kl, "grund": grund, "merkmal": merkmal, "zitat": e["zitat"], "skala": skala_wirkt,
                "nur_1a": nur_wegen_1a}


def _schluessel_nach(h, key):
    return key > h["anker_key"]


def _ist_nichts(z):
    """Ist `z` (inhalt, zustand) eine Zeile "Wartet auf Hans: Nichts" im Sinn eines Endes?"""
    return z is not None and z[1] == wartet_marke.NICHTS and not _NICHTS_NEUES.match(z[0])


def _sekunden(zeit):
    return datetime.strptime(zeit, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def _ende_von(tk, h):
    """Ende eines Halts: dict(art, zeit, klasse, grund, zitat, link, body, merkmal, ub, ender, skala, nur_1a)."""
    items = []
    for i, k in enumerate(tk.kom):
        items.append(((k.get("createdAt") or "", 0, i), "komm", i))
    for j, e in enumerate(tk.ev):
        if e["typ"] == "UNLABELED" and j not in tk.ignoriert:
            items.append(((e["createdAt"], 1, j), "unl", j))
    if tk.closed:
        items.append(((tk.closed, 2, 0), "zu", 0))
    items.sort(key=lambda x: x[0])
    erster_u = None
    text = h.get("text") or ""

    def antwort(idx, info, key):
        klasse = {"a": DURCH, "b": GEAENDERT, "u": UNSICHER}[info["wortlaut"]]
        return {"art": "antwort", "zeit": key[0], "key": key, "klasse": klasse,
                "grund": info["grund"] if klasse == UNSICHER else "", "zitat": info["zitat"],
                "link": tk.kom[idx].get("url") or "", "body": tk.kom[idx].get("body") or "",
                "merkmal": info["merkmal"], "ub": False, "ender": idx, "skala": info["skala"],
                "nur_1a": info["nur_1a"]}

    def bezug_unsicher(art, key, idx, info):
        return {"art": art, "zeit": key[0], "key": key, "klasse": UNSICHER, "grund": GRUND_BEZUG,
                "zitat": info["zitat"], "link": tk.kom[idx].get("url") or "", "body": tk.kom[idx].get("body") or "",
                "merkmal": "keins", "ub": False, "ender": None, "skala": info["skala"], "nur_1a": False}

    def ohne(art, key, link):
        if erster_u is not None:
            return bezug_unsicher(art, key, erster_u, tk.eintrags_info(erster_u, text))
        return {"art": art, "zeit": key[0], "key": key, "klasse": UNSICHER, "grund": GRUND_OHNE_WORTLAUT,
                "zitat": None,
                "link": link, "body": "", "merkmal": "keins", "ub": False, "ender": None, "skala": False,
                "nur_1a": False}

    def nach_marken_ende(key):
        """Antwort-Eintrag hoechstens ANTWORT_FENSTER_S nach dem Entfernen der Marke (der Router entfernt die Marke
        wenige Sekunden vor dem Kommentar, der Hans' Antwort festhaelt)."""
        for key2, art2, idx2 in items:
            if key2 <= key:
                continue
            if _sekunden(key2[0]) - _sekunden(key[0]) > ANTWORT_FENSTER_S:
                break
            if art2 == "komm" and tk.eintrag[idx2] is not None:
                return key2, idx2
        return None

    for key, art, idx in items:
        if not _schluessel_nach(h, key):
            continue
        if art == "komm":
            if tk.eintrag[idx] is not None:
                info = tk.eintrags_info(idx, text)
                if info["merkmal"] != "keins":
                    return antwort(idx, info, key)
                if erster_u is None:
                    erster_u = idx
            if _ist_nichts(tk.zeile[idx]):
                return ohne("nichts", key, tk.kom[idx].get("url") or "")
        else:
            if art == "unl" and erster_u is None:
                nah = nach_marken_ende(key)
                if nah is not None:
                    key2, idx2 = nah
                    info = tk.eintrags_info(idx2, text)
                    if info["merkmal"] != "keins":
                        return antwort(idx2, info, key2)
                    return bezug_unsicher("marke_entfernt_antwort", key2, idx2, info)
            return ohne("marke_entfernt" if art == "unl" else "geschlossen", key, "")
    if erster_u is not None:
        e = bezug_unsicher("bezug_unsicher", (None,), erster_u, tk.eintrags_info(erster_u, text))
        e.update({"zeit": None, "key": None, "ub": True})
        return e
    return {"art": "offen", "zeit": None, "key": None, "klasse": OFFEN, "grund": "", "zitat": None, "link": "", "body": "",
            "merkmal": "keins", "ub": False, "ender": None, "skala": False, "nur_1a": False}


def _offen_bei(h, key):
    if not key > h["anker_key"]:
        return False
    return h["ende_key"] is None or h["ende_key"] > key


def _offene_kommentar_zeile(tk, zeit):
    """Inhalt der Wartet-Zeile, die zur Zeit `zeit` in einem Kommentar offen steht, sonst None. Der Ticket-Text zaehlt
    nicht: er liegt nur in seinem heutigen Stand vor und kann nach der Marke umgeschrieben worden sein. "Nichts neues
    ..." ist keine Schliessung (die Zeile davor steht weiter)."""
    for i in range(len(tk.kom) - 1, -1, -1):
        z = tk.zeile[i]
        if z is None or (tk.kom[i].get("createdAt") or "") > zeit:
            continue
        if _ist_nichts(z):
            return None
        if z[1] == wartet_marke.OFFEN:
            return z[0]
    return None


def _setze_ende(tk, h):
    e = _ende_von(tk, h)
    h["e"] = e
    h["ende_key"] = e["key"]


def _neuer_halt(tk, quelle, anker, anker_key, ci, text):
    # zeile_komm: die Frage des Halts steht als Wartet-Zeile in einem Kommentar (nur dann kann eine neu gesetzte Marke
    # "dieselbe Zeile weiter offen" sein)
    h = {"ticket": tk.nr, "anker": anker, "anker_key": anker_key, "ci": ci, "quelle": quelle, "text": text,
         "zeile_komm": quelle == "zeile"}
    _setze_ende(tk, h)
    return h


def _setze_text(tk, h, text):
    """Ein Halt ohne bekannte Frage uebernimmt die Zeile; sein Ende haengt am Text (M1 prueft gegen ihn), also neu."""
    h["text"] = text
    h["zeile_komm"] = True
    _setze_ende(tk, h)


def _marke_wieder_gesetzt(tk, halte, j):
    """Die Marke wurde (Ereignis j) gesetzt, waehrend die Wartet-Zeile eines Kommentars weiter offen ist (keine neue
    Zeile, kein "Nichts", kein Hans-Wort seit dem Entfernen): derselbe Halt wie zuvor. Ein reines Marken-Paar ohne Zeile
    gehoert nicht dazu (Karte Punkt 2: jedes Paar ist ein Halt-Intervall). Gibt (Index des Entfernen-Ereignisses, Halte,
    die dieses Entfernen beendet hatte) zurueck, sonst None."""
    vorher = [u for u in range(j) if tk.ev[u]["typ"] == "UNLABELED" and u not in tk.ignoriert]
    if not vorher:
        return None
    u = vorher[-1]
    von, bis = tk.ev[u]["createdAt"], tk.ev[j]["createdAt"]
    for i, k in enumerate(tk.kom):
        if von <= (k.get("createdAt") or "") <= bis and (tk.eintrag[i] is not None or tk.zeile[i] is not None):
            return None                               # dazwischen steht ein Hans-Wort oder eine Zeile
    inhalt = _offene_kommentar_zeile(tk, bis)
    if inhalt is None:
        return None
    beendet = [h for h in halte if h["e"]["art"] == "marke_entfernt" and h["e"]["zeit"] == von
               and h["zeile_komm"] and _norm_zeile(h["text"]) == _norm_zeile(inhalt)]
    return (u, beendet) if beendet else None


def _halte_eines_tickets(t, ist_start, seit, ende):
    tk = _Ticket(t, seit, ende)
    halte = []
    marke_ohne_zeile = 0
    start_frage_unbekannt = False
    if ist_start:
        z, inhalt = tk.zeile_bis(seit)
        start_frage_unbekannt = z is None
        text0 = inhalt if z == wartet_marke.OFFEN else ""
        if z == wartet_marke.NICHTS and tk.marke_bei(seit):
            marke_ohne_zeile = 1
        halte.append(_neuer_halt(tk, "start", seit, (seit, 9, 9), -1, text0))
    schritte = []
    for i, k in enumerate(tk.kom):
        if (k.get("createdAt") or "") > seit and tk.zeile[i] is not None and tk.zeile[i][1] == wartet_marke.OFFEN:
            schritte.append(((k["createdAt"], 0, i), "zeile", i))
    for j, e in enumerate(tk.ev):
        if e["typ"] == "LABELED" and e["createdAt"] > seit:
            schritte.append(((e["createdAt"], 1, j), "marke", j))
    schritte.sort(key=lambda s: s[0])
    for key, art, idx in schritte:
        offene = [h for h in halte if _offen_bei(h, key)]
        if art == "zeile":
            text = tk.zeile[idx][0]
            if any(_norm_zeile(h["text"]) == _norm_zeile(text) for h in offene):
                continue                          # wortgleich wiederholte Zeile = derselbe Halt
            # Ein offener Halt ohne bekannte Frage uebernimmt die erste Zeile: ein Start-Halt nur bei fehlender
            # Start-Historie (eine belegte Nichts-Zeile ist keine unbekannte Frage: die spaetere offene Zeile
            # eroeffnet dort einen eigenen Halt), ein Marken-Halt immer (Marke und Zeile zur selben Frage ergeben
            # einen Halt, in beiden Reihenfolgen).
            leer = next((h for h in offene if not h["text"] and (
                h["quelle"] == "marke" or (h["quelle"] == "start" and start_frage_unbekannt))), None)
            if leer is not None:
                _setze_text(tk, leer, text)
                continue
            halte.append(_neuer_halt(tk, "zeile", tk.kom[idx]["createdAt"], key, idx, text))
        else:
            if offene:
                continue                          # die Marke gehoert zu einem offenen Halt
            alt = _marke_wieder_gesetzt(tk, halte, idx)
            if alt is not None:
                tk.ignoriert.add(alt[0])          # das Entfernen war kein Ende: derselbe Halt wie zuvor
                for h in alt[1]:
                    _setze_ende(tk, h)
                continue
            text = _offene_kommentar_zeile(tk, tk.ev[idx]["createdAt"]) or ""
            if text and any(_norm_zeile(h2["text"]) == _norm_zeile(text) and h2["ende_key"] is not None
                            and h2["ende_key"] <= key for h2 in halte):
                text = ""                         # diese Zeile ist schon beantwortet: Marke ohne neue Zeile
            halte.append(_neuer_halt(tk, "marke", tk.ev[idx]["createdAt"], key, -1, text))
    _traeger_waehlen(halte)
    return tk, halte, marke_ohne_zeile


def _traeger_waehlen(halte):
    """Beendet ein Antwort-Kommentar mehrere offene Halte, belegt sein Bezug nur die Zeile, auf die er sich bezieht: bei
    M1 die Halte, zu deren Zeile die genannte Frage passt (nur dann, wenn nicht alle passen), sonst bei M2 die juengste
    Zeile. Dieser Halt traegt die Klasse des Wortlauts; die anderen gelten als beendet, aber unsicher ("Bezug unsicher",
    zaehlen in ub mit)."""
    je = {}
    for h in halte:
        e = h["e"]
        if e["art"] == "antwort" and e["ender"] is not None:
            je.setdefault(e["ender"], []).append(h)
    for gruppe in je.values():
        if len(gruppe) < 2:
            continue
        m1 = [h for h in gruppe if h["e"]["merkmal"] == "M1"]
        kandidaten = m1 if 0 < len(m1) < len(gruppe) else gruppe
        traeger = max(kandidaten, key=lambda h: h["anker_key"])
        for h in gruppe:
            if h is traeger:
                continue
            h["e"].update({"klasse": UNSICHER, "grund": GRUND_BEZUG, "merkmal": "keins", "ub": True, "ender": None,
                           "nur_1a": False})


def _halt_record(tk, h, kennzeichen):
    e = h["e"]
    return {"ticket": h["ticket"], "anker": h["anker"], "ende": e["zeit"], "klasse": e["klasse"],
            "grund": e["grund"], "zitat": e["zitat"], "link": e["link"], "quelle": h["quelle"],
            "wartet_zeile": h["text"], "antwort_kommentar": e["body"], "bezug_merkmal": e["merkmal"],
            "erkenner": kennzeichen, "hans_korrektur": "", "ub": bool(e["ub"]), "skala": bool(e["skala"]),
            "nur_1a": bool(e["nur_1a"]), "art": e["art"]}


def eintrag_info(t, index, seit=MESSBEGINN, mess_ende=None):
    """Beurteilung des Kommentars `index` (Reihenfolge alt -> neu) als Antwort-Eintrag: None (keine Antwort) oder
    {"wortlaut": a|b|u, "grund", "merkmal": M1|M2|M4|keins, "zitat", "skala", "nur_1a"}."""
    tk = _Ticket(t, seit, mess_ende or _jetzt())
    return tk.eintrags_info(index) if tk.eintrag[index] is not None else None


def zaehle(tickets, start_halte=(), seit=MESSBEGINN, mess_ende=None, korrektur=None):
    """Zaehlung ueber alle Tickets. `start_halte` = Ticket-Nummern der Start-Halte (Anker = seit); jedes fehlt in
    `tickets` -> der Halt gilt als offen (kein Kommentar, kein Ereignis). `korrektur` = {(ticket, anker): Wert}
    aus Hans' `hans_korrektur`. Ergebnis siehe `_summe`; zusaetzlich die Mess-Zahlen des Berichts."""
    ende = mess_ende or _jetzt()
    start = {int(n) for n in start_halte}
    kennzeichen = erkenner_kennzeichen()
    halte, st = [], Counter()
    gesehen = set()
    konten = Counter()
    ender_je = Counter()
    for t in tickets:
        nr = t["number"]
        gesehen.add(nr)
        tk, hs, mo = _halte_eines_tickets(t, nr in start, seit, ende)
        st["marke_ohne_zeile"] += mo
        recs = [_halt_record(tk, h, kennzeichen) for h in hs]
        halte += recs
        for h in hs:
            if h["e"]["ender"] is not None:
                ender_je[(nr, h["e"]["ender"])] += 1
        # Kommentar-Statistik
        for i, k in enumerate(tk.kom):
            st["kommentare"] += 1
            if k.get("author"):
                konten[k["author"]] += 1
                st["kommentare_mit_konto"] += 1
            body = k.get("body") or ""
            if _WARTET_IRGENDWO.search(body) and tk.zeile[i] is None:
                st["satzmitte"] += 1
            # Antwort-Eintraege (wie die Karte), die als Quelle den Chat eines anderen Tickets nennen
            if (tk.eintrag[i] is not None or tk.uebernahme[i]) and (
                    tk.uebernahme[i] or any(int(x) != nr for x in _ANDERER_CHAT.findall(body))):
                st["anderer_chat"] += 1
        if nr in start and not any((k.get("createdAt") or "") > seit for k in tk.kom):
            st["start_ohne_kommentar"] += 1
        for i, k in enumerate(tk.kom):
            if tk.eintrag[i] is None or (k.get("createdAt") or "") <= seit:
                continue
            st["eintraege"] += 1
            key = (k["createdAt"], 0, i)
            offene = [h for h in hs if h["anker_key"] < key and (h["ende_key"] is None or h["ende_key"] >= key)]
            if not offene:
                st["eintraege_ohne_halt"] += 1
                continue
            st["eintraege_mit_halt"] += 1
            # Bezug je offenem Halt (M1 prueft gegen dessen Zeile): sicher, wenn er fuer irgendeinen offenen Halt belegt ist
            infos = [tk.eintrags_info(i, h["text"]) for h in offene]
            kein_bezug = all(x["merkmal"] == "keins" for x in infos)
            if infos[0]["wortlaut"] == "u" or kein_bezug:
                st["eintraege_unsicher"] += 1
            if kein_bezug:
                st["eintraege_bezug_unsicher"] += 1
    for nr in sorted(start - gesehen):
        halte.append({"ticket": nr, "anker": seit, "ende": None, "klasse": OFFEN, "grund": "", "zitat": None,
                      "link": "", "quelle": "start", "wartet_zeile": "", "antwort_kommentar": "",
                      "bezug_merkmal": "keins", "erkenner": kennzeichen, "hans_korrektur": "", "ub": False,
                      "skala": False, "nur_1a": False, "art": "nicht_bewegt"})
        st["start_nicht_in_abfrage"] += 1
        st["start_ohne_kommentar"] += 1
    halte.sort(key=lambda h: (h["ticket"], h["anker"]))
    erg = {"halte": halte, "seit": seit, "mess_ende": ende, "erkenner": kennzeichen,
           "mehrfach": sum(1 for v in ender_je.values() if v > 1),
           "stat": dict(st), "konten": len(konten), "start_halte": len(start)}
    if korrektur:
        _wende_korrektur(erg, korrektur)
    _summe(erg)
    return erg


def _summe(erg):
    """Zaehler aus den Halten (nach jeder Aenderung der Klassen neu)."""
    k = Counter(h["klasse"] for h in erg["halte"])
    erg["N"] = len(erg["halte"])
    erg["a"], erg["b"], erg["u"], erg["o"] = k[DURCH], k[GEAENDERT], k[UNSICHER], k[OFFEN]
    erg["ub"] = sum(1 for h in erg["halte"] if h["klasse"] == UNSICHER and h.get("ub"))
    erg["ohne_wortlaut"] = sum(1 for h in erg["halte"]
                               if h["klasse"] == UNSICHER and h["grund"] == GRUND_OHNE_WORTLAUT)
    return erg


def _wende_korrektur(erg, korrektur):
    index = {(h["ticket"], h["anker"]): h for h in erg["halte"]}
    fehlt = [k for k in korrektur if k not in index]
    if fehlt:
        raise ValueError("hans_korrektur ohne passenden Halt: %s" % ", ".join("#%s %s" % k for k in sorted(fehlt)))
    for k, wert in korrektur.items():
        h = index[k]
        h["klasse"] = KORREKTUR_WERTE[wert]
        h["grund"] = ""
        h["ub"] = False
        h["hans_korrektur"] = wert


def lies_korrektur(pfad):
    """Liest `faelle_<Datum>.jsonl`; liefert {(ticket, halt_anker): Wert} nur fuer gesetzte Felder. Ein Wert
    ausser durch/geaendert/offen ist ein lauter Fehler (ValueError)."""
    korr, fehler = {}, []
    with open(pfad, encoding="utf-8") as f:
        for n, zeile in enumerate(f, 1):
            if not zeile.strip():
                continue
            try:
                d = json.loads(zeile)
            except json.JSONDecodeError as exc:
                raise ValueError("Zeile %d in %s nicht lesbar: %s" % (n, pfad, exc))
            if not isinstance(d, dict):
                raise ValueError("Zeile %d in %s ist kein Objekt" % (n, pfad))
            wert = d.get("hans_korrektur")
            wert = wert.strip() if isinstance(wert, str) else wert
            if wert in (None, ""):
                continue
            if wert not in KORREKTUR_WERTE:
                fehler.append("Zeile %d (#%s): hans_korrektur=%r (erlaubt: durch, geaendert, offen)"
                              % (n, d.get("ticket"), wert))
                continue
            if "ticket" not in d or "halt_anker" not in d:
                fehler.append("Zeile %d: Feld ticket oder halt_anker fehlt" % n)
                continue
            korr[(d["ticket"], d["halt_anker"])] = wert
    if fehler:
        raise ValueError("hans_korrektur ungueltig: " + "; ".join(fehler))
    return korr


# ------------------------------------------------------------------ Zahlen und Spannen (Punkt 4)

def spannen(erg):
    """Anteile 0..1: {"durchgewinkt": (a/N, (a+u)/N), "offen": (o/N, (o+ub)/N),
    "je_beantwortet": (a/(a+b+u), (a+u)/(a+b+u)) oder None bei a+b+u = 0}. N = 0 -> alle None (nie 0 %)."""
    n, a, b, u, o, ub = (erg[k] for k in ("N", "a", "b", "u", "o", "ub"))
    erg_n = {"durchgewinkt": None, "offen": None, "je_beantwortet": None}
    if n:
        erg_n["durchgewinkt"] = (a / n, (a + u) / n)
        erg_n["offen"] = (o / n, (o + ub) / n)
    if a + b + u:
        erg_n["je_beantwortet"] = (a / (a + b + u), (a + u) / (a + b + u))
    return erg_n


def _pct(x):
    return "%.1f %%" % (x * 100)


def _spanne_text(s, von_bis=""):
    if s is None:
        return "nicht berechenbar"
    return "%s bis %s%s" % (_pct(s[0]), _pct(s[1]), von_bis)


def _tabellen_zitat(z):
    if z is None:
        return "(kein Zitat)"
    z = z.replace("|", "/").replace("\n", " ").replace("\r", " ")
    return z if len(z) <= TABELLE_ZITAT_MAX else z[:TABELLE_ZITAT_MAX - 1] + "…"


PUNKTE = ("Antwort an anderer Stelle", "„Wartet auf Hans:“ in Satzmitte", "Antwort nur im Chat ohne Kommentar",
          "Erkennung am Wortlaut unter einem Konto", "Marke ohne offene Zeile", "Breite der Spanne",
          "Zustimmung durch „1“/„a“")
KOPF_NICHT_ERFASST = "## Was diese Zahl nicht erfasst"
KOPF_KENNZAHLEN = "## Kennzahlen"


def nicht_erfasst_absatz(erg):
    st = erg["stat"]
    mit = st.get("eintraege_mit_halt", 0)
    unsicher = st.get("eintraege_unsicher", 0)
    bezug_u = st.get("eintraege_bezug_unsicher", 0)
    nur1a = sum(1 for h in erg["halte"] if h["klasse"] == DURCH and h.get("nur_1a"))
    skala = sum(1 for h in erg["halte"] if h.get("skala"))
    k = st.get("kommentare", 0)
    if erg.get("konten", 0) and st.get("kommentare_mit_konto", 0):
        konto = ("%d von %d Kommentaren laufen unter nur %d Konto(s); es gibt keine Hans-Signatur"
                 % (st["kommentare_mit_konto"], k, erg["konten"]))
    else:
        konto = "Konto der Kommentare in den Daten nicht angegeben, nicht prüfbar"
    zeilen = [
        KOPF_NICHT_ERFASST, "",
        "1. *%s* — %d Kommentare nennen den Chat eines anderen Tickets (Näherung: Planer-/Chat-Verweise auf `#<andere Nr>`, einschließlich historischer Rollennamen); "
        "eine Antwort an anderer Stelle wird nie einem Halt zugeordnet. Halte mit dem Ende „beantwortet ohne "
        "Wortlaut“ (Marke entfernt, Zeile „Nichts“ oder Ticket geschlossen, am Ticket kein Wort von Hans): %d."
        % (PUNKTE[0], st.get("anderer_chat", 0), erg["ohne_wortlaut"]),
        "2. *%s* — %d von %d Kommentaren tragen „Wartet auf Hans:“ nur in Satzmitte; der Leser erkennt sie nicht als "
        "Zeile, sie eröffnen keinen Halt über die Zeile (nur über die Marke)."
        % (PUNKTE[1], st.get("satzmitte", 0), k),
        "3. *%s* — nicht zählbar. Näherung: %d von %d Start-Halten haben seit Messbeginn keinen Kommentar; wie viele "
        "davon im Chat beantwortet wurden, ist nicht belegt."
        % (PUNKTE[2], st.get("start_ohne_kommentar", 0), erg["start_halte"]),
        "4. *%s* — %s. Der Bericht sieht nur, was ein Router aufgeschrieben hat: von %d Antwort-Einträgen mit "
        "offenem Halt haben %d einen unsicheren Wortlaut oder Bezug, davon %d wegen unsicheren Bezugs; "
        "Antwort-Einträge ohne offene Frage: %d."
        % (PUNKTE[3], konto, mit, unsicher, bezug_u, st.get("eintraege_ohne_halt", 0)),
        "5. *%s* — %d Start-Halte tragen die Marke, ihre jüngste Zeile lautet aber „Nichts“; ein Ende zählt nur "
        "nach dem Anker, sie zählen offen, solange kein späteres Ende („beantwortet ohne Wortlaut“) eintritt." % (PUNKTE[4], st.get("marke_ohne_zeile", 0)),
        "6. *%s* — von %d Antwort-Einträgen mit offenem Halt sind %d mit belegtem Bezug (M1, M2, M4) sicher "
        "zuordenbar; Halte: a = %d, b = %d, u = %d. Eine weitere Bezugs-Fassung (die weite M4-Fassung) "
        "wurde gemessen (7 von 17 falsch, 41 %%) und nicht übernommen. Die Spanne wird nur durch "
        "Hans' Korrektur (`hans_korrektur`) enger." % (PUNKTE[5], mit, mit - bezug_u, erg["a"], erg["b"], erg["u"]),
        "7. *%s* — gilt nach Hans' Wort (2026-11-06), ist aus den Daten nicht bewiesen (die Optionen-Box liegt im "
        "Chat). %d Halte zählen nur wegen „1“/„a“ als durchgewinkt; bei Skalenfrage („1 = …, 2 = …“) ist „1“/„a“ "
        "unsicher (%d Halte)." % (PUNKTE[6], nur1a, skala),
    ]
    return "\n".join(zeilen)


def bericht_text(erg):
    """Markdown-Bericht: zuerst der feste Absatz "Was diese Zahl nicht erfasst", dann Kennzahlen, dann Beleg-Tabelle."""
    s = spannen(erg)
    n = erg["N"]
    teile = [
        nicht_erfasst_absatz(erg), "",
        "# Zählung „unverändert durchgewinkt“ (Ticket #1348, W-RG-3b)", "",
        "Messbeginn %s · Mess-Ende %s · Erkenner %s" % (erg["seit"], erg["mess_ende"], erg["erkenner"]), "",
        KOPF_KENNZAHLEN, "",
        "Halte insgesamt N = %d: durchgewinkt a = %d · geändert b = %d · unsicher u = %d · offen o = %d "
        "(davon nur wegen unsicheren Bezugs möglicherweise noch offen: ub = %d) · Mehrfach-Antworten: %d"
        % (n, erg["a"], erg["b"], erg["u"], erg["o"], erg["ub"], erg["mehrfach"]), "",
        "- **Anteil unverändert durchgewinkt, über alle Halte:** %s (a bis a+u von N = %d)"
        % (_spanne_text(s["durchgewinkt"]), n),
        "- **offen, über alle Halte:** %s (o bis o+ub von N = %d)" % (_spanne_text(s["offen"]), n),
        "- **Anteil unverändert durchgewinkt, je beantworteten Halt:** %s (a bis a+u von a+b+u = %d)"
        % (_spanne_text(s["je_beantwortet"]), erg["a"] + erg["b"] + erg["u"]), "",
        "## Beleg-Tabelle", "",
        "| Ticket | Anker | Ende | Klasse | Sicherheit | Bezug | Beleg-Satz | Link |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for h in erg["halte"]:
        sicherheit = ("unsicher: " + h["grund"]) if h["klasse"] == UNSICHER else (
            "offen" if h["klasse"] == OFFEN else "sicher")
        teile.append("| #%s | %s | %s | %s | %s | %s | %s | %s |" % (
            h["ticket"], h["anker"], h["ende"] or "—", h["klasse"], sicherheit, h["bezug_merkmal"],
            _tabellen_zitat(h["zitat"]), h["link"] or "—"))
    return "\n".join(teile) + "\n"


def pruefe_bericht(text):
    """Liste der Maengel; leer = vollstaendig. Der Absatz "Was diese Zahl nicht erfasst" steht vor jeder Kennzahl
    und traegt alle sieben Punkte, jeder mit einer Zahl oder "nicht zählbar" (Testfall 26)."""
    maengel = []
    i = text.find(KOPF_NICHT_ERFASST)
    if i < 0:
        return ["Bericht unvollständig: Absatz „Was diese Zahl nicht erfasst“ fehlt"]
    k = text.find(KOPF_KENNZAHLEN)
    if 0 <= k < i:
        maengel.append("Bericht unvollständig: der Absatz steht nach den Kennzahlen")
    ende = text.find("\n## ", i + len(KOPF_NICHT_ERFASST))
    absatz = text[i:ende if ende >= 0 else len(text)]
    for nr, name in enumerate(PUNKTE, 1):
        m = re.search(r"(?m)^%d\. .*$" % nr, absatz)
        if not m:
            maengel.append("Bericht unvollständig: Punkt %d (%s) fehlt" % (nr, name))
        elif not (re.search(r"\d", m.group(0).split("—", 1)[-1]) or "nicht zählbar" in m.group(0)):
            maengel.append("Bericht unvollständig: Punkt %d (%s) ohne Zahl oder „nicht zählbar“" % (nr, name))
    return maengel


# ------------------------------------------------------------------ Ablage (Punkt 6)

FALL_FELDER = ("ticket", "halt_anker", "wartet_zeile", "antwort_kommentar", "zitat", "link", "klasse",
               "bezug_merkmal", "unsicher_grund", "erkenner", "hans_korrektur")


def fall_zeile(h):
    """Datensatz je Halt fuer `faelle_<Datum>.jsonl`; Wortlaut ungekuerzt (jede Kuerzung waere ein stilles Limit)."""
    return {"ticket": h["ticket"], "halt_anker": h["anker"], "wartet_zeile": h["wartet_zeile"],
            "antwort_kommentar": h["antwort_kommentar"], "zitat": h["zitat"] or "", "link": h["link"],
            "klasse": h["klasse"], "bezug_merkmal": h["bezug_merkmal"], "unsicher_grund": h["grund"],
            "erkenner": h["erkenner"], "hans_korrektur": h["hans_korrektur"]}


def ablage_pfade(bericht_pfad, erg):
    """(bericht.md, bericht.json, faelle_<Datum>.jsonl); Datum aus `zaehlung_<Datum>` im Dateinamen, sonst Mess-Ende."""
    p = Path(bericht_pfad)
    m = re.fullmatch(r"zaehlung_(.+)", p.stem)
    datum = m.group(1) if m else erg["mess_ende"][:10]
    return p, p.with_suffix(".json"), p.with_name("faelle_%s.jsonl" % datum)


def schreibe_ablage(erg, bericht_pfad):
    """Schreibt Bericht, .json und Faelle-Datei (UTF-8, ensure_ascii=False). Gibt die drei Pfade zurueck."""
    md, js, fa = ablage_pfade(bericht_pfad, erg)
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(bericht_text(erg), encoding="utf-8", newline="\n")
    daten = {k: erg[k] for k in ("seit", "mess_ende", "erkenner", "N", "a", "b", "u", "o", "ub", "mehrfach",
                                 "ohne_wortlaut", "stat", "start_halte")}
    daten["spannen"] = spannen(erg)
    daten["halte"] = [{k: v for k, v in h.items()} for h in erg["halte"]]
    js.write_text(json.dumps(daten, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    with open(fa, "w", encoding="utf-8", newline="\n") as f:
        for h in erg["halte"]:
            f.write(json.dumps(fall_zeile(h), ensure_ascii=False) + "\n")
    return md, js, fa


def pruefe_ablage(bericht_pfad, erg):
    """Maengel der Ablage ("Ablage unvollständig"); leer = vollstaendig."""
    md, js, fa = ablage_pfade(bericht_pfad, erg)
    maengel = []
    for p in (md, js, fa):
        if not p.is_file():
            maengel.append("Ablage unvollständig: %s fehlt" % p.name)
    if fa.is_file():
        zeilen = [z for z in fa.read_text(encoding="utf-8").splitlines() if z.strip()]
        if len(zeilen) != len(erg["halte"]):
            maengel.append("Ablage unvollständig: %s hat %d Zeilen, erwartet %d"
                           % (fa.name, len(zeilen), len(erg["halte"])))
        for n, z in enumerate(zeilen, 1):
            try:
                d = json.loads(z)
            except json.JSONDecodeError:
                maengel.append("Ablage unvollständig: %s Zeile %d nicht lesbar" % (fa.name, n))
                continue
            fehlt = [f for f in FALL_FELDER if f not in d]
            if fehlt:
                maengel.append("Ablage unvollständig: %s Zeile %d ohne %s" % (fa.name, n, ", ".join(fehlt)))
    return maengel


# ------------------------------------------------------------------ Wartestunden je Woche und Grund (SYS-REVIEWBOT-01 B1, #4978)

# Woche = ISO-Woche in Europe/Berlin | Quelle: Plan E7 (`BAUPLAN_SYS-REVIEWBOT-01.md`) | Folge: die Wochengrenze liegt
# bei Montag 00:00 Berliner Ortszeit, Sommerzeit ueber ZoneInfo abgebildet (nicht fest verdrahtet).
STUNDEN_ZONE = "Europe/Berlin"
# Stunden-Genauigkeit 2 Nachkommastellen | Quelle: eigene Wahl (1 s = 0,000278 h) | Folge: Anzeige in 0,01-h-Schritten;
# verteilt wird vorher exakt in Sekunden, jede Zeile ist gerundet, die Zeilensumme kann um Rundungsreste abweichen.
STUNDEN_RUNDUNG = 2
STUNDEN_GRUND_ZIELKARTE, STUNDEN_GRUND_ADMIN, STUNDEN_GRUND_SONST = "zielkarte", "admin", "sonst"
STUNDEN_GRUENDE = (STUNDEN_GRUND_ZIELKARTE, STUNDEN_GRUND_ADMIN, STUNDEN_GRUND_SONST)

# Zuordnung Kennung -> Grund | Quelle: E1-Leselauf 2026-12-19 ueber das Fenster ab MESSBEGINN (856 Tickets, 1370
# Halte; 370 mit Kennung, 1000 ohne). Gefundene Kennungen mit Halt-Zahl:
#   zielkarte 6: zielkarte 1, zielkarte-4125 1, zielkarte-4565 1, zielkarte-4767 1, zielkarte-final-4125 1,
#     w6-zielkarte 1
#   handgriff 4 (Handgriff-Ablage, `halte_tafel.cmd_handgriff`): handgriff-4829 2, handgriff-4086 1, handgriff-4894 1
#   halt-<Stempel> 322 (Abbruch-Halt aus `graph_prototype_w_graph2.py`) -> sonst
#   schliessen 17 (schliessen 4 + schliessen-<nr> 13; Halt 8, Schliessen von Tickets) -> sonst
#   uebrige 21: richtung-* 4, e9-regelfrage 2, je 1 g-loeschen-4125, g-los-4125, sectoken, umzug-4125,
#     mini-offline-20261215, b0-ineinander, e5c, fremdloesung-b4, halt-3360-audit-r8, halteprotokolle-4632,
#     landung-4894, probe-4614, w8-abschluss, w8-e5-abnahme, w8-vortest-blocker -> sonst
# Folge: die zwei Muster unten sind die ganze Zuordnung; jede andere Kennung und jede Zeile ohne Kennung zaehlt "sonst"
# und wird nie weggelassen (Plan B1 Beispiel 3). "schliessen" bleibt "sonst", weil Schliessen von Tickets ein Halt bei
# Hans' Wort ist und nicht zum Bot-Weg gehoert (Plan B3); "handgriff" ist die Ablage des Handgriffs (Administrator-Weg).
STUNDEN_ZUORDNUNG = (
    (re.compile(r"zielkarte", re.IGNORECASE), STUNDEN_GRUND_ZIELKARTE),
    (re.compile(r"^handgriff(?:-|$)", re.IGNORECASE), STUNDEN_GRUND_ADMIN),
)


def kennung_von(text):
    """Kennung einer Wartet-Zeile (`[kennung] ...`, Muster `wartet_marke._GRUND`) oder None."""
    m = wartet_marke._GRUND.match((text or "").strip())
    return m.group(1) if m else None


def grund_von(kennung):
    """Grund zu einer Kennung: zielkarte | admin | sonst (unbekannte Kennung und keine Kennung -> sonst)."""
    for muster, grund in STUNDEN_ZUORDNUNG:
        if kennung and muster.search(kennung):
            return grund
    return STUNDEN_GRUND_SONST


def _utc(zeit):
    return datetime.strptime(zeit, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _wochen_schnitte(von, bis, zone):
    """(woche, sekunden) fuer [von, bis) (datetime, UTC), geteilt an jedem Montag 00:00 Ortszeit `zone`.
    `bis` <= `von` (Dauer 0) ergibt einen Schnitt von 0 s in der Woche von `von`: der Halt bleibt als Fall sichtbar."""
    if bis <= von:
        j, w = von.astimezone(zone).isocalendar()[:2]
        return [("%04d-W%02d" % (j, w), 0.0)]
    schnitte = []
    while von < bis:
        lokal = von.astimezone(zone)
        montag = lokal.date() + timedelta(days=7 - lokal.weekday())
        grenze = datetime(montag.year, montag.month, montag.day, 0, 0, tzinfo=zone).astimezone(timezone.utc)
        ende = min(bis, grenze)
        j, w = lokal.isocalendar()[:2]
        schnitte.append(("%04d-W%02d" % (j, w), (ende - von).total_seconds()))
        von = ende
    return schnitte


def stunden_je_woche(halte, jetzt=None):
    """Wartestunden je ISO-Woche (Europe/Berlin) und Grund; reine Funktion, kein Netz, kein gh.

    `halte` = Liste der Halte aus `zaehle()` (Anker = Setzen der Marke `wartet-auf-hans`, Ende laut `_ende_von()`
    oder None = offen). `jetzt` = Zaehlzeitpunkt (ISO UTC "...Z", Vorgabe = aktuelle Zeit); ein offener Halt zaehlt
    von seinem Anker bis `jetzt` und ist in seiner Zeile als offen gezaehlt (`offen`). Grund aus der Kennung der
    Wartet-Zeile (`kennung_von`/`grund_von`, unbekannt -> sonst). Ein Halt ueber eine Wochengrenze wird anteilig
    nach Sekunden auf beide Wochen verteilt. `faelle` = Zahl der Halte mit Anteil in dieser Woche (ein Halt ueber
    zwei Wochen zaehlt in beiden), `offen` = davon die noch offenen. Rueckgabe: Zeilen mit genau den Schluesseln
    woche, grund, stunden, faelle, offen; sortiert nach Woche, dann Grund (zielkarte, admin, sonst).
    """
    zone = ZoneInfo(STUNDEN_ZONE)
    ende_jetzt = _utc(jetzt or _jetzt())
    sekunden, faelle, offen = {}, {}, {}
    for nr, h in enumerate(halte):
        von = _utc(h["anker"])
        ist_offen = h.get("ende") is None
        bis = ende_jetzt if ist_offen else _utc(h["ende"])
        grund = grund_von(kennung_von(h.get("wartet_zeile")))
        for woche, sek in _wochen_schnitte(von, bis, zone):
            k = (woche, grund)
            sekunden[k] = sekunden.get(k, 0.0) + sek
            faelle.setdefault(k, set()).add(nr)
            if ist_offen:
                offen[k] = offen.get(k, 0) + 1
    zeilen = []
    for k in sorted(sekunden, key=lambda x: (x[0], STUNDEN_GRUENDE.index(x[1]))):
        zeilen.append({"woche": k[0], "grund": k[1], "stunden": round(sekunden[k] / 3600.0, STUNDEN_RUNDUNG),
                       "faelle": len(faelle[k]), "offen": offen.get(k, 0)})
    return zeilen
