"""E5 (#2224): der Graph schreibt die mechanisch bekannten Angaben der Uebergabe selbst.

Rein: importiert den Graphen nicht. Haengt nur an (nie ueberschreiben): Modelle je Rolle,
NO-GO-Vermerke mit Marke `Router-Urteil: offen`, Kontext-Fuellstand. Was nur der Router urteilen
oder messen kann, steht als Marke da; `ticket_sitzung.py landen` meldet jede Marke als Mangel.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import eskalation
import pruef_zeilen

UEBERGABE = "Uebergabe.md"
PFLICHT = (
    "Was und warum", "Abweichungen vom Plan", "Werkzeug-Funde",
    "Offen bei Hans + nächste Schritte", "⚠ SCOPE-ÄNDERUNG",
    "Modelle je Rolle", "NO-GO-Vermerke", "Folge von", "Kontext-Füllstand",
    "Prüf-Funde",
)
NO_GO_KOPF = "NO-GO-Vermerke"
MODELLE_KOPF = "Modelle je Rolle"
FUELLSTAND_KOPF = "Kontext-Füllstand"
NO_GO_KEINE = "keine no-go"
GRAPH_KENNUNG = "<!-- graph -->"
NO_GO_KEINE_GRAPH = NO_GO_KEINE + GRAPH_KENNUNG   # ohne Leerzeichen: nach dem Kommentar-Strip exakt `keine no-go`
MARKE_URTEIL = "Router-Urteil: offen"
MARKE_FUELLSTAND = "Füllstand: offen (Router misst am Stopp)"
TRENNER = " · "


class UebergabeFehler(Exception):
    """Uebergabe nicht lesbar, anlegbar oder schreibbar."""


# --- NO-GOs -------------------------------------------------------------------------------

_UNBELEGT_GEMELDET = set()


def _ist_nogo(f) -> bool:
    """Begruendetes NO-GO unabhaengig von Bindung; unbelegte werden laut gemeldet."""
    if not (isinstance(f, dict) and f.get("verdict") == "NO-GO" and not f.get("pruefblockade")):
        return False
    if eskalation.einwand_belegt(f):
        return True
    schluessel = _schluessel(f)
    if schluessel not in _UNBELEGT_GEMELDET:
        _UNBELEGT_GEMELDET.add(schluessel)
        sys.stderr.write("[UEBERGABE] NO-GO ohne Begruendung (Pruefung %s) nicht als offener "
                         "Vermerk geschrieben - Router prueft den Befund.\n"
                         % "/".join(str(x) for x in schluessel))
    return False


def _platz(f):
    """Platz 0/1 aus `pruef_platz` (int oder Text `"0"`/`"1"`), sonst None."""
    p = f.get("pruef_platz")
    if isinstance(p, bool):
        return None
    if isinstance(p, int) and p in (0, 1):
        return p
    if isinstance(p, str) and p.strip() in ("0", "1"):
        return int(p.strip())
    return None


def _pruefungs_kennung(f):
    """Abgeloeste Versuche behalten eine eigene, nicht bewertbare Kennung."""
    pid = f.get("pruefung_id")
    pid = pid.strip() if isinstance(pid, str) and pid.strip() else "fehlt:pruefung_id"
    if f.get("herkunft") == "ersetzt":
        versuch = f.get("pruef_versuch")
        pid += "~v%s" % (versuch if versuch is not None else "fehlt")
    return pid


def _schluessel(f):
    """Doppel-Schluessel eines NO-GO-Findings. Mit Pruefungs-ID entscheidet (ID, Platz); ohne ID
    kollidieren zwei verschiedene NO-GOs (Runde 6) — dann entscheidet der ganze Wortlaut."""
    pid = f.get("pruefung_id")
    if isinstance(pid, str) and pid.strip():
        return (_pruefungs_kennung(f), _platz(f))
    return ("fehlt:pruefung_id", _platz(f),
            _einzeilig(eskalation.nogo_begruendung_aus_rohtext(f)))


def nogos_fortschreiben(alt, report) -> list:
    """Haengt die Audit-NO-GOs eines `pruefen_report` an `alt` (je Pruefung+Platz einmal).
    Fehlt `pruef_platz` am Finding, gilt die Reihenfolge der Findings im Bericht (Slot 0/1)."""
    neu = [f for f in (alt or []) if isinstance(f, dict)]
    gesehen = {_schluessel(f) for f in neu}
    if not isinstance(report, dict):
        return neu
    for feld, herkunft in (("findings", "aktiv"), ("verworfene_befunde", "ersetzt")):
        findings = report.get(feld)
        for slot, f in enumerate(findings if isinstance(findings, list) else []):
            if not isinstance(f, dict):
                continue
            f = dict(f, herkunft=herkunft, pruef_stufe=report.get("pruef_stufe"),
                     pruef_versuch=f.get("pruef_versuch"))
            if herkunft == "aktiv" and _platz(f) is None and slot in (0, 1):
                f["pruef_platz"] = slot
            if not _ist_nogo(f):
                continue
            if herkunft == "ersetzt":
                wertungen = eskalation.pruef_einwand_wertungen(f, report.get("pruef_stufe"))
                f["bindend"] = any(w["bindend"] for w in wertungen) if wertungen else True
            if _schluessel(f) not in gesehen:
                gesehen.add(_schluessel(f))
                neu.append(f)
    return neu


def _alle_nogos(state) -> list:
    stand = nogos_fortschreiben(state.get("audit_nogos") or [], {"findings": []})
    return nogos_fortschreiben(stand, state.get("pruefen_report"))


MARKE_GLEICHE_FAMILIE = " — gleiche Familie (familien=aus)"


def _gelockert(report) -> bool:
    return isinstance(report, dict) and bool(report.get("familien_gelockert"))


def modelle_fortschreiben(alt, report) -> list:
    """Haengt die Pruefer-Modelle einer Audit-Runde additiv an `alt` (Runde 6: `pruefen_report`
    wird je Runde ersetzt, die Modelle frueherer GO-Runden gehen sonst verloren). Je Finding mit
    `cli` und `model` ein Eintrag {"cli": ..., "model": ...}; Reihenfolge = Auftreten.
    Hat die Runde mit derselben Familie geprueft (#6085), traegt jeder Eintrag die Marke."""
    neu = [m for m in (alt or []) if isinstance(m, dict)]
    findings = report.get("findings") if isinstance(report, dict) else None
    for f in (findings if isinstance(findings, list) else []):
        if isinstance(f, dict) and f.get("cli") and f.get("model"):
            eintrag = {"cli": f["cli"], "model": f["model"]}
            if _gelockert(report):
                eintrag["gleiche_familie"] = True
            neu.append(eintrag)
    return neu


def _einzeilig(text) -> str:
    return " ".join(str(text).split())


def _nogo_zeile(f, lauf_id, log_pfad) -> str:
    pid = _pruefungs_kennung(f)
    platz = _platz(f)
    platz = str(platz) if platz is not None else "fehlt:platz"
    quelle = f
    volle_antwort_fehlt = False
    if f.get("raw_output_truncated"):
        if isinstance(f.get("raw_output_voll"), str) and f["raw_output_voll"]:
            quelle = dict(f, raw_output=f["raw_output_voll"])
        else:
            volle_antwort_fehlt = True
    wortlaut = _einzeilig(eskalation.nogo_begruendung_aus_rohtext(quelle)) or "fehlt: kein Prüfer-Wortlaut"
    if volle_antwort_fehlt:
        wortlaut += " (Rohtext gekürzt, volle Antwort fehlt)"
    if f.get("herkunft") == "ersetzt":
        wortlaut = "ersetzt%s | %s" % (
            " (%s)" % _einzeilig(f["run_status"]) if f.get("run_status") else "", wortlaut)
    urteil = MARKE_URTEIL
    gestrichen = [e for e in (f.get("unter_schwelle") or [])
                  if isinstance(e, dict) and "Gegenprüfung:" in str(e.get("grund", ""))]
    if f.get("bindend") is not False and gestrichen:
        # W-AR-8: der Prüfer bindet weiter, die einzelne Streichung bleibt benannt.
        wortlaut += " | Gestrichen, nicht umsetzen: " + _einzeilig("; ".join(
            "%s (%s)" % (e.get("einwand"), e["grund"]) for e in gestrichen))
    if f.get("bindend") is False:
        if gestrichen:
            urteil = "beobachtung | nicht bindend (%s)" % _einzeilig(
                "; ".join(str(e["grund"]) for e in gestrichen))
        else:
            klassen = []
            for k in f.get("einwand_klassen", []):
                if k.get("klasse") and k["klasse"] not in klassen:
                    klassen.append(k["klasse"])
            urteil = "beobachtung | nicht bindend (Klasse %s, Stufe %s)" % (
                ", ".join(klassen) or "keine", f.get("pruef_stufe"))
    return "%s %s %s | Lauf %s | Log %s | %s" % (
        pid, platz, urteil,
        lauf_id or "fehlt: Lauf-ID", log_pfad or "fehlt: Log-Pfad", wortlaut)


def _zeilen_kern(zeile) -> str:
    """Doppel-Schluessel einer NO-GO-Zeile ohne ID: Zeilentext OHNE Lauf-ID, Log-Pfad und
    Offen-Marke (Runde 7: Lauf-ID/Log aendern sich beim Fortsetzen)."""
    teile = str(zeile).split(" | ")
    if len(teile) >= 4 and teile[1].startswith("Lauf ") and teile[2].startswith("Log "):
        teile = [teile[0]] + teile[3:]
    text = re.sub(r"\s*%s\s*" % re.escape(MARKE_URTEIL), " ", " | ".join(teile))
    return " ".join(text.split())


def _id_schluessel(zeile):
    """(ID, Platz) einer NO-GO-Zeile, wenn sie eine Pruefungs-ID traegt, sonst None."""
    teile = re.sub(r"^\s*[-*+]\s+", "", str(zeile)).split(None, 2)
    if len(teile) >= 2 and teile[0] != "fehlt:pruefung_id":
        return (teile[0], teile[1])
    return None



# --- Modelle ------------------------------------------------------------------------------

def _namen(findings) -> str:
    namen = []
    for f in findings:
        if isinstance(f, dict):
            n = pruef_zeilen._modell_name(f)
            if n not in namen:
                namen.append(n)
    return TRENNER.join(namen)


def _findings(report) -> list:
    teil = report.get("findings") if isinstance(report, dict) else None
    return [f for f in (teil or []) if isinstance(f, dict)]


def _rollen(state) -> dict:
    rollen = {}
    bau = state.get("bau_modell_override") or state.get("build_model")
    if isinstance(bau, str) and bau.strip():
        rollen["Bau"] = bau.strip()
    # Audit: die Pruefer-Modelle ALLER Runden des Laufs (additiv gesammelt, Runde 6) plus die
    # des aktuellen Berichts und die der gesammelten NO-GOs.
    namen = []
    for quelle in (list(state.get("audit_modelle") or []),
                   _findings(state.get("pruefen_report")),
                   list(state.get("audit_nogos") or [])):
        for f in quelle:
            if not isinstance(f, dict):
                continue
            n = pruef_zeilen._modell_name(f)
            if n not in namen:
                namen.append(n)
    if namen:
        rollen["Audit"] = TRENNER.join(namen)
        if (_gelockert(state.get("pruefen_report"))
                or any(isinstance(m, dict) and m.get("gleiche_familie")
                       for m in (state.get("audit_modelle") or []))):
            rollen["Audit"] += MARKE_GLEICHE_FAMILIE
    kontra = state.get("kontra_report")
    if isinstance(kontra, dict):
        n = _namen(_findings(kontra.get("gegencheck")))
        if n:
            rollen["Kontra"] = n + (MARKE_GLEICHE_FAMILIE
                                    if _gelockert(kontra.get("gegencheck")) else "")
    treue = state.get("treue_report")
    if isinstance(treue, dict):
        n = _namen([p for p in (treue.get("pruefer") or [])])
        if n:
            rollen["Treue"] = n + (MARKE_GLEICHE_FAMILIE if _gelockert(treue) else "")
    fs, gelockert = [], False
    for lauf in state.get("plan_gc_report", {}).get("laeufe", []) \
            if isinstance(state.get("plan_gc_report"), dict) else []:
        if not isinstance(lauf, dict):
            continue
        for v in (lauf, lauf.get("wiederholung")):
            if isinstance(v, dict):
                fs += _findings(v.get("report"))
                gelockert = gelockert or _gelockert(v.get("report"))
    n = _namen(fs)
    if n:
        rollen["Plan-Gegencheck"] = n + (MARKE_GLEICHE_FAMILIE if gelockert else "")
    return rollen


def _fuellstand(state):
    """(wert, quelle) bzw. (Marke, None)."""
    roh = state.get("fuellstand")
    if not (isinstance(roh, str) and roh.strip()):
        return MARKE_FUELLSTAND, None
    wert, trenner, quelle = roh.strip().partition(TRENNER)
    quelle = quelle.strip() if trenner else ""
    return wert.strip(), quelle or "fehlt: Quelle nicht angegeben"


# --- Datei --------------------------------------------------------------------------------

def _kommentar_zeilen(zeilen) -> list:
    """True je Zeile, deren Anfang in einem HTML-Kommentar liegt."""
    text = "".join(zeilen)
    spannen = [(m.start(), m.end()) for m in re.finditer(r"<!--.*?-->", text, flags=re.DOTALL)]
    flags, pos = [], 0
    for z in zeilen:
        flags.append(any(a <= pos < e for a, e in spannen))
        pos += len(z)
    return flags


class _Datei:
    def __init__(self, text):
        # Vorhandene Bytes bleiben Byte fuer Byte (Nachbesserung Pruefung): endet die Datei ohne
        # Zeilenende, kommt das `\n` nur als ANHANG dazu, nie als Aenderung der alten Zeile.
        self.zeilen = text.splitlines(keepends=True)
        self.einfuegen = []        # (index, [zeilen])
        self.ersetzen = {}         # index -> neue Zeile
        self.neu = []

    def abschnitt(self, kopf):
        """(Index der Ueberschrift, Ende exklusiv, [(Index, Zeile ohne Zeilenende)] ohne Kommentar)."""
        flags = _kommentar_zeilen(self.zeilen)
        start = None
        for i, z in enumerate(self.zeilen):
            m = None if flags[i] else re.match(r"^##[ \t]+(.+?)\s*$", z)
            if m:
                if start is not None:
                    return start, i, self._inhalt(start, i, flags)
                if m.group(1) == kopf:
                    start = i
        if start is None:
            return None
        return start, len(self.zeilen), self._inhalt(start, len(self.zeilen), flags)

    def _inhalt(self, a, e, flags):
        return [(i, self.zeilen[i].rstrip("\r\n")) for i in range(a + 1, e) if not flags[i]]

    def ende_index(self, kopf):
        """Einfuegestelle: hinter der letzten nicht leeren Zeile des Abschnitts."""
        a, e, _ = self.abschnitt(kopf)
        i = e
        while i > a + 1 and not self.zeilen[i - 1].strip():
            i -= 1
        return i

    def anhaengen(self, kopf, zeilen):
        index = self.ende_index(kopf)
        neu = [z + "\n" for z in zeilen]
        if (index == len(self.zeilen) and self.zeilen
                and not self.zeilen[-1].endswith(("\n", "\r"))):
            neu[0] = "\n" + neu[0]        # nur das Zeilenende des Anhangs, die alten Bytes bleiben
        self.einfuegen.append((index, neu))
        self.neu += zeilen

    def text(self):
        zeilen = list(self.zeilen)
        for i, z in self.ersetzen.items():
            zeilen[i] = z
        for (index, _), neu in sorted(((( i, n), z) for n, (i, z) in enumerate(self.einfuegen)),
                                      key=lambda t: t[0], reverse=True):
            zeilen[index:index] = neu
        return "".join(zeilen)


def _schluessel_zeile(zeilen, schluessel):
    """(Index, Wert) der Zeile `- <schluessel>: <wert>` oder None."""
    erste = None
    for i, z in zeilen:
        m = re.match(r"^(\s*[-*+]\s+)%s:[ \t]*(.*)$" % re.escape(schluessel), z)
        if m:
            treffer = (i, m.group(2).strip(), m.group(1))
            if treffer[1]:
                return treffer      # eine gefuellte Zeile geht vor einer leeren Geruestzeile
            erste = erste or treffer
    return erste


def _setze_schluessel(d, kopf, schluessel, wert, markiert=False):
    """Leere Geruestzeile an Ort und Stelle fuellen, fehlende anhaengen, gefuellte lassen.
    `markiert=True` (Rollen-Zeilen): die Zeile traegt `<!-- graph -->`; NUR eine so gekennzeichnete
    Zeile darf spaeter mit dem neuen Stand ueberschrieben werden (Router-Zeilen bleiben)."""
    gefunden = _schluessel_zeile(d.abschnitt(kopf)[2], schluessel)
    text = wert + GRAPH_KENNUNG if markiert else wert
    zeile = "- %s: %s" % (schluessel, text)
    if gefunden is None:
        d.anhaengen(kopf, [zeile])
        return
    i, alt, praefix = gefunden
    eol = d.zeilen[i][len(d.zeilen[i].rstrip("\r\n")):]
    if not alt:
        d.ersetzen[i] = "%s%s: %s%s" % (praefix, schluessel, text, eol)
        d.neu.append(zeile)
    elif markiert and alt.endswith(GRAPH_KENNUNG) and alt != text:
        d.ersetzen[i] = "%s%s: %s%s" % (praefix, schluessel, text, eol)
        d.neu.append(zeile)


def _vorlage_text(ordner, vorlage):
    pfad = Path(vorlage) if vorlage else Path(ordner) / ".github" / "pull_request_template.md"
    try:
        with pfad.open(encoding="utf-8", newline="") as fh:
            return "".join(fh.read().splitlines(keepends=True)[1:])
    except (OSError, UnicodeError) as exc:
        raise UebergabeFehler("Vorlage %s nicht lesbar: %s" % (pfad, exc)) from exc


def _ausschliessen(ordner):
    try:
        import ticket_sitzung
        ticket_sitzung._datei_ausschliessen(ordner, UEBERGABE)
    except (Exception, SystemExit) as exc:
        raise UebergabeFehler("info/exclude fuer %s nicht schreibbar: %s: %s"
                              % (UEBERGABE, type(exc).__name__, exc)) from exc


def schreibe_uebergabe(state, ordner, *, lauf_id=None, log_pfad=None, vorlage=None,
                       audit_gelaufen=True) -> list:
    """Legt `<ordner>/Uebergabe.md` an bzw. ergaenzt sie; nur anhaengen. Liefert die neuen Zeilen."""
    pfad = Path(ordner) / UEBERGABE
    try:
        neu_angelegt = not pfad.exists()
        if neu_angelegt:
            text = _vorlage_text(ordner, vorlage)
        else:
            with pfad.open(encoding="utf-8", newline="") as fh:
                text = fh.read()
    except (OSError, UnicodeError) as exc:
        raise UebergabeFehler("Uebergabe %s nicht lesbar: %s" % (pfad, exc)) from exc
    d = _Datei(text)
    for kopf in PFLICHT:                      # fehlende Pflicht-Ueberschriften ans Ende
        if d.abschnitt(kopf) is None:
            if d.zeilen and not d.zeilen[-1].endswith(("\n", "\r")):
                d.zeilen.append("\n")         # nur das Zeilenende des Anhangs, die alten Bytes bleiben
            elif d.zeilen and d.zeilen[-1].strip():
                d.zeilen.append("\n")
            d.zeilen += ["## %s\n" % kopf]
    # Rollen
    rollen = _rollen(state)
    for rolle in ("Bau", "Kontra", "Treue", "Plan-Gegencheck", "Audit"):
        if rolle in rollen:
            _setze_schluessel(d, MODELLE_KOPF, rolle, rollen[rolle], markiert=True)
    # NO-GO-Vermerke
    inhalt = [z for _, z in d.abschnitt(NO_GO_KOPF)[2] if z.strip()]
    vorhanden_ids = set()   # (ID, Platz) einer vorhandenen Zeile (offen oder beurteilt): nie neu anhaengen
    offen_kerne = set()     # ohne ID: Zeilentext ohne Lauf-ID, Log-Pfad und Offen-Marke
    for z in inhalt:
        k = _id_schluessel(z)
        if k is not None:
            vorhanden_ids.add(k)
        elif MARKE_URTEIL in z:
            offen_kerne.add(_zeilen_kern(z))
    nogos = _alle_nogos(state)
    if nogos:
        neue, neue_kerne = [], set()
        for f in nogos:
            zeile = _nogo_zeile(f, lauf_id, log_pfad)
            k = _id_schluessel(zeile)
            kern = k if k is not None else _zeilen_kern(zeile)
            if (k is not None and k in vorhanden_ids) or kern in offen_kerne or kern in neue_kerne:
                continue
            neue.append(zeile)
            neue_kerne.add(kern)
        if neue:
            eigene = [(i, z) for i, z in d.abschnitt(NO_GO_KOPF)[2] if z.strip()]
            if len(eigene) == 1 and eigene[0][1].strip() == NO_GO_KEINE_GRAPH:
                # nur die als Graph-eigen gekennzeichnete Zeile weicht dem NO-GO (Router-Zeilen bleiben)
                i = eigene[0][0]
                eol = d.zeilen[i][len(d.zeilen[i].rstrip("\r\n")):]
                d.ersetzen[i] = neue[0] + eol
                d.neu.append(neue[0])
                neue = neue[1:]
            if neue:
                d.anhaengen(NO_GO_KOPF, neue)
    elif not inhalt and audit_gelaufen:   # `keine no-go` gilt erst nach einem Audit
        d.anhaengen(NO_GO_KOPF, [NO_GO_KEINE_GRAPH])
    # Fuellstand: ein vom Router gefuellter Wert bleibt, auch samt Quelle
    wert, quelle = _fuellstand(state)
    gefunden = _schluessel_zeile(d.abschnitt(FUELLSTAND_KOPF)[2], "Wert")
    if gefunden is not None and gefunden[1] == MARKE_FUELLSTAND and quelle is not None:
        # die (alte, ungekennzeichnete) Graph-Marke `offen` weicht einem nachgereichten Wert
        i, _, praefix = gefunden
        eol = d.zeilen[i][len(d.zeilen[i].rstrip("\r\n")):]
        d.ersetzen[i] = "%sWert: %s%s%s" % (praefix, wert, GRAPH_KENNUNG, eol)
        d.neu.append("- Wert: %s%s" % (wert, GRAPH_KENNUNG))
        q = _schluessel_zeile(d.abschnitt(FUELLSTAND_KOPF)[2], "Quelle")
        if q is None or not q[1]:
            _setze_schluessel(d, FUELLSTAND_KOPF, "Quelle", quelle, markiert=True)
    elif quelle is not None or gefunden is None or not gefunden[1]:
        # Wert und Quelle tragen das Kennzeichen; nur so gekennzeichnete Zeilen werden
        # bei neuem Wert ersetzt, Router-Zeilen (ohne Kennzeichen) bleiben.
        _setze_schluessel(d, FUELLSTAND_KOPF, "Wert", wert, markiert=quelle is not None)
        if quelle is not None:
            _setze_schluessel(d, FUELLSTAND_KOPF, "Quelle", quelle, markiert=True)
    neu_text = d.text()
    if neu_text == text and not neu_angelegt and not d.neu:
        _ausschliessen(ordner)
        return []
    try:
        with pfad.open("w", encoding="utf-8", newline="") as fh:
            fh.write(neu_text)
    except OSError as exc:
        raise UebergabeFehler("Uebergabe %s nicht schreibbar: %s" % (pfad, exc)) from exc
    _ausschliessen(ordner)
    return list(d.neu)
