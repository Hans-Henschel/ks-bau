"""Pruef-Kommentare am Ticket (SYS-ZEILENZEIGER-WACHT-01 W5, Ticket #3187).

Je Pruef-Station (`kontra` | `treue` | `plan-gc` | `audit`), Fingerabdruck und
Pruef-Kennung steht genau EIN Kommentar am Ticket (Kopfmarke `KS-PRUEFUNG v1`).
In Plan-Dokumente wird nichts mehr geschrieben. Dieses Modul ist rein (kein
Graph-Import, kein Netz): Kommentartext bauen, lesen und fuer den Nachtrag
aendern; Senden und Lesen am Ticket macht `ticket_sitzung.py`.

Die Freitext-Zeilen stehen immer hinter `> · `, damit die Stopp- und
Wartet-Muster nicht anschlagen; `@` wird entschaerft (GitHub benachrichtigt
sonst). Nichts wird gekuerzt oder geteilt.

Kein stiller Fallback: ein fehlender Wert steht als `fehlt: <Grund>` im Text,
eine fehlende Pruef-Kennung ist ein lauter Fehler.
"""
from __future__ import annotations

import hashlib
import json
import os
import re

from absender_vormerkung import sitzungsmarke

#: Schnittstelle fuer E5 (#2224): die offene Fuellstand-Marke, wie sie in der
#: Fuellstand-Zeile steht: `Füllstand: offen (Router misst am Stopp)`.
FUELLSTAND_OFFEN = "offen (Router misst am Stopp)"
FUELLSTAND_MARKE_PRAEFIX = "Füllstand: "

STATIONEN = ("kontra", "treue", "plan-gc", "audit")
KOPF_WORT = "KS-PRUEFUNG"
ZITAT = "> · "
_KOPF_RE = re.compile(
    r"^KS-PRUEFUNG v1 · station=(?P<station>%s) · pruefung=(?P<pruefung>\S+)"
    r" · fassung=(?P<fassung>[0-9a-f]{12})$" % "|".join(STATIONEN))
# Quelle: absender_vormerkung.sitzungsmarke(); Absatz wie beim Versand zwingend.
_MARKEN_PRAEFIX, _MARKEN_SUFFIX = sitzungsmarke("X").split("X")
_SITZUNGSMARKE_RE = re.compile(
    r"\r?\n\r?\n" + re.escape(_MARKEN_PRAEFIX.removeprefix("\n\n"))
    + r"([^\s<>]+)" + re.escape(_MARKEN_SUFFIX) + r"\s*\Z")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_PLAN_PFAD_RE = re.compile(r"^Plan-Pfad: (?P<pfad>.+) · (?P<hash>[0-9a-f]{64})$")
_URTEIL_RE = re.compile(r"^Prüfer: .+ · Urteil: .+$")

_LOG_STDERR_RE = re.compile(r"\[gegencheck\] Urteil gesichert: (.+)")
_LAUF_LOG_RE = re.compile(r"^(?P<welle>.+?)__(?P<lauf>[^_].*)\.log$")


class PruefZeilenFehler(Exception):
    """Benanntes Ende ohne Bindung (Text steht im Meldungswort)."""


# --------------------------------------------------------------------------- #
# Werte aus Lauf und Befunden
# --------------------------------------------------------------------------- #

def fuellstand_marke(wert=None) -> str:
    """`Füllstand: offen (Router misst am Stopp)` oder `Füllstand: <wert>`."""
    if isinstance(wert, str) and wert.strip():
        return FUELLSTAND_MARKE_PRAEFIX + _einzeilig(wert)
    return FUELLSTAND_MARKE_PRAEFIX + FUELLSTAND_OFFEN


def lauf_aus_stdout(stream) -> tuple:
    """(lauf_id, log_pfad) aus dem Namen der Meldungsdatei des Graph-Laufs.

    Der Starter oeffnet `_runtime/graph_laeufe/<welle>__<lauf-id>.log` und
    biegt `sys.stdout` darauf um. Anderswo (Tests, Direktlauf): (None, None)."""
    name = getattr(stream, "name", None)
    if not isinstance(name, str):
        return None, None
    if os.path.basename(os.path.dirname(os.path.abspath(name))) != "graph_laeufe":
        return None, None
    treffer = _LAUF_LOG_RE.match(os.path.basename(name))
    if not treffer:
        return None, None
    return treffer.group("lauf"), os.path.abspath(name).replace("\\", "/")


def log_pfad_aus_stderr(text):
    """Pfad aus der gegencheck-Zeile `[gegencheck] Urteil gesichert: <pfad>`."""
    if not isinstance(text, str):
        return None
    treffer = _LOG_STDERR_RE.search(text)
    return treffer.group(1).strip() if treffer else None


def _rel(pfad, wurzel):
    if not isinstance(pfad, str) or not pfad:
        return None
    p = pfad.replace("\\", "/")
    if wurzel:
        w = str(wurzel).replace("\\", "/").rstrip("/") + "/"
        if os.path.normcase(p).startswith(os.path.normcase(w)):
            return p[len(w):]
    return p


def _modell_name(f) -> str:
    cli, model = f.get("cli"), f.get("model")
    if cli and model:
        return "%s/%s" % (cli, model)
    return str(model or cli or "fehlt: Modell unbekannt")


def _findings(report) -> list:
    teil = report.get("findings") if isinstance(report, dict) else None
    return [f for f in (teil or []) if isinstance(f, dict)]


def _pruef_ids(findings) -> list:
    ids = []
    for f in findings:
        pid = f.get("pruefung_id")
        if isinstance(pid, str) and pid and pid not in ids:
            ids.append(pid)
    return ids


def _kennung(ids, station) -> str:
    if not ids:
        raise PruefZeilenFehler(
            "Station %s: keine Prüf-Kennung im Befund — ohne sie gibt es keinen "
            "Kommentar-Schlüssel (kein Ersatz-Schlüssel)" % station)
    return "/".join(sorted(ids))


# --------------------------------------------------------------------------- #
# Fingerabdruck der gelesenen Fassung
# --------------------------------------------------------------------------- #

def _lies_plan(pfad) -> str:
    try:
        with open(pfad, "rb") as fh:
            return fh.read().decode("utf-8", errors="strict")
    except (OSError, UnicodeDecodeError) as exc:
        raise PruefZeilenFehler("%s nicht lesbar: %s" % (pfad, exc))


def _paare_aus_texten(wurzel, docs, texte) -> tuple:
    """(paare, grund): je Papier [kanonischer Pfad, sha256 des Texts, Anzeige-Pfad].
    Der kanonische Pfad ist unter Windows kleingeschrieben und dient nur dem
    Fingerabdruck; im Kommentar steht der angegebene Pfad repo-relativ."""
    import plan_fingerprint  # noqa: E402
    paare, gesehen = [], {}
    for roh, text in zip(docs, texte):
        schluessel, _voll, grund = plan_fingerprint._plan_doc_kanonisch(wurzel, roh)
        if schluessel is None:
            return None, grund
        if schluessel in gesehen:
            return None, ("Plan-Doc %r doppelt beansprucht (normalisiert %r) — "
                          "mehrdeutige Plan-Fassung" % (roh, schluessel))
        gesehen[schluessel] = roh
        paare.append([schluessel, hashlib.sha256(
            plan_fingerprint._ZEILENENDE_RE.sub("\n", text).encode("utf-8")
        ).hexdigest(), _rel(str(roh), wurzel)])
    paare.sort(key=lambda pz: pz[0])
    return paare, ""


def _wert_aus_paaren(paare) -> str:
    roh_agg = json.dumps([p[:2] for p in paare], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(roh_agg.encode("utf-8")).hexdigest()


def pruefwert_aus_texten(wurzel, docs, texte) -> tuple:
    """(fp, grund): dieselbe Rechnung wie `plan_fingerprint.plan_fingerprint`,
    aber ueber bereits gelesene Texte — kein zweiter Platten-Lesevorgang.

    Canonisierung und Zeilenende-Normierung kommen direkt aus
    `plan_fingerprint` (nur lesen, nichts kopieren), damit die Pruefwert-
    Rechnung nicht auseinanderlaufen kann."""
    paare, grund = _paare_aus_texten(wurzel, docs, texte)
    if paare is None:
        return None, grund
    return _wert_aus_paaren(paare), ""


def plan_stand(wurzel, docs) -> tuple:
    """(fp, [(repo-relativer Pfad, sha256)]) aus EINMAL gelesenen Texten aller Papiere."""
    docs = list(docs or [])
    if not docs:
        raise PruefZeilenFehler("keine Plan-Dokumente angegeben")
    texte = [_lies_plan(d if os.path.isabs(d) else os.path.join(str(wurzel), d))
             for d in docs]
    paare, grund = _paare_aus_texten(wurzel, docs, texte)
    if paare is None:
        raise PruefZeilenFehler("Fingerabdruck nicht berechenbar: %s" % grund)
    return _wert_aus_paaren(paare), [(anzeige, wert) for _k, wert, anzeige in paare]


# --------------------------------------------------------------------------- #
# Kommentar bauen, lesen, nachtragen
# --------------------------------------------------------------------------- #

def _entschaerft(text) -> str:
    # Breitenloses Leerzeichen hinter `@`: sichtbar gleich, keine Benachrichtigung.
    return str(text).replace("@​", "@").replace("@", "@​")


def _einzeilig(wert) -> str:
    text = " ".join(("" if wert is None else str(wert)).split())
    return _entschaerft(text or "fehlt: leerer Wert")


def _zitat(texte, leer) -> list:
    zeilen = [ZITAT + _entschaerft(z) for t in texte for z in str(t).splitlines()]
    return zeilen or [ZITAT + leer]


def baue_kommentar(*, station, pruef_kennung, fingerabdruck, plan_paare, urteile,
                   fundstelle, einwaende, antwort=(), graph_lauf=None,
                   fuellstand=None) -> str:
    """Der Kommentartext einer Station. `urteile` = [(pruefer, urteil)],
    `plan_paare` = [(repo-relativer Pfad, sha256)]. Ein Text, den der eigene
    Leser nicht lesen kann, ist ein lauter Fehler."""
    if not urteile:
        raise PruefZeilenFehler("Station %s: kein Urteil / kein Prüfer" % station)
    zeilen = ["KS-PRUEFUNG v1 · station=%s · pruefung=%s · fassung=%s"
              % (station, pruef_kennung, str(fingerabdruck)[:12]),
              "Graph-Lauf: %s" % _einzeilig(graph_lauf or "fehlt: Lauf-ID nicht lesbar"),
              "Fingerabdruck: %s" % fingerabdruck]
    zeilen += ["Plan-Pfad: %s · %s" % (pfad, wert) for pfad, wert in plan_paare]
    zeilen += ["Prüfer: %s · Urteil: %s" % (_einzeilig(n), _einzeilig(u))
               for n, u in urteile]
    zeilen.append(fuellstand_marke(fuellstand))
    zeilen.append("Fundstelle: %s" % _einzeilig(fundstelle))
    zeilen.append("Einwände:")
    zeilen += _zitat(einwaende, "keine")
    zeilen.append("Antwort:")
    zeilen += _zitat(antwort, "offen")
    text = "\n".join(zeilen)
    if lies_kommentar(text) is None:
        raise PruefZeilenFehler("Station %s: gebauter Text trägt keine Kopfmarke" % station)
    return text


def _zeilen(body) -> list:
    return str(body or "").replace("\r\n", "\n").rstrip("\n").split("\n")


def hat_gueltigen_kopf(body) -> bool:
    return bool(_KOPF_RE.match(_zeilen(body)[0]))


def lies_kommentar(body):
    """None, wenn die erste Zeile `KS-PRUEFUNG` nicht enthaelt (kein Pruef-
    Kommentar); sonst die Felder. Ein Pruef-Kommentar, der die Form nicht
    erfuellt, ist nicht lesbar: PruefZeilenFehler."""
    body = _SITZUNGSMARKE_RE.sub("", str(body or ""))
    zeilen = _zeilen(body)
    if KOPF_WORT not in zeilen[0]:
        return None

    def kaputt(grund):
        raise PruefZeilenFehler("Prüf-Kommentar nicht lesbar: %s" % grund)

    kopf = _KOPF_RE.match(zeilen[0])
    if not kopf:
        kaputt("Kopfzeile entspricht nicht der Form v1: %r" % zeilen[0])
    einzeln = {"Graph-Lauf: ": [], "Fingerabdruck: ": [],
               FUELLSTAND_MARKE_PRAEFIX: [], "Fundstelle: ": []}
    daten = dict(kopf.groupdict(), plan_pfade=[], urteile=[], einwaende=[], antwort=[])
    block, bloecke = None, []
    for zeile in zeilen[1:]:
        if zeile in ("Einwände:", "Antwort:"):
            bloecke.append(zeile)
            block = "einwaende" if zeile == "Einwände:" else "antwort"
        elif block is not None:
            if not zeile.startswith(ZITAT.rstrip()):
                kaputt("Zeile im Block ohne %r: %r" % (ZITAT, zeile))
            daten[block].append(zeile)
        elif _PLAN_PFAD_RE.match(zeile):
            t = _PLAN_PFAD_RE.match(zeile)
            daten["plan_pfade"].append((t.group("pfad"), t.group("hash")))
        elif _URTEIL_RE.match(zeile):
            daten["urteile"].append(zeile)
        else:
            praefix = next((p for p in einzeln if zeile.startswith(p)), None)
            if praefix is None:
                kaputt("unbekannte Zeile: %r" % zeile)
            einzeln[praefix].append(zeile[len(praefix):].strip())
    for praefix, werte in einzeln.items():
        if len(werte) != 1 or not werte[0]:
            kaputt("Pflichtzeile %r fehlt, ist leer oder doppelt" % praefix.strip())
    if bloecke != ["Einwände:", "Antwort:"] or not daten["einwaende"] or not daten["antwort"]:
        kaputt("Blöcke Einwände/Antwort fehlen, sind leer oder doppelt")
    if not daten["plan_pfade"] or not daten["urteile"]:
        kaputt("keine Plan-Pfad- oder keine Prüfer-Zeile")
    fp = einzeln["Fingerabdruck: "][0]
    if not _HEX64_RE.match(fp) or not fp.startswith(daten["fassung"]):
        kaputt("Fingerabdruck ungültig oder passt nicht zur Fassung im Kopf")
    daten.update(fingerabdruck=fp, graph_lauf=einzeln["Graph-Lauf: "][0],
                 fuellstand=einzeln[FUELLSTAND_MARKE_PRAEFIX][0],
                 fundstelle=einzeln["Fundstelle: "][0])
    return daten


def ersetze_fuellstand(body, wert) -> str:
    """Nachtrag: aendert nur die Fuellstand-Zeile."""
    lies_kommentar(body)
    if not str(wert or "").strip():
        raise PruefZeilenFehler("leerer Füllstand-Wert")
    zeilen = _zeilen(body)
    ende = zeilen.index("Einwände:")
    i = next(i for i, z in enumerate(zeilen[:ende])
             if z.startswith(FUELLSTAND_MARKE_PRAEFIX))
    zeilen[i] = fuellstand_marke(wert)
    return "\n".join(zeilen)


def ersetze_antwort(body, antwort) -> str:
    """Nachtrag: aendert nur den Antwort-Block."""
    lies_kommentar(body)
    if not any(str(t).strip() for t in antwort):
        raise PruefZeilenFehler("leerer Antwort-Text")
    zeilen = _zeilen(body)
    start = zeilen.index("Antwort:")
    return "\n".join(zeilen[:start + 1] + _zitat(antwort, "offen"))


# --------------------------------------------------------------------------- #
# Die Kommentare des Graphen
# --------------------------------------------------------------------------- #

def _kontra_urteil(f) -> str:
    """Urteil EINES Kontra-Pruefers aus seinem eigenen Befund (Kontra wertet kein
    GO/NO-GO): auswertbar nach der Regel von `kontra.py` mit seiner Zahl der
    Angriffs-Zeilen, sonst sichtbar nicht auswertbar mit Lauf-Status und Grund."""
    import kontra  # noqa: E402  (die eine Stelle der Befund-Form)
    if kontra.zaehle_auswertbare_befunde({"findings": [f]}):
        urteil = "auswertbar=ja, Angriffs-Zeilen=%d" % len(
            kontra.angriffs_zeilen(f.get("raw_output")))
    else:
        urteil = "auswertbar=nein, Lauf-Status=%s" % (
            f.get("run_status") or "fehlt: nicht im Befund")
        if f.get("abbruch_grund"):
            urteil += ", Grund=%s" % f["abbruch_grund"]
    if f.get("raw_output_truncated"):
        urteil += " (Rohtext vom Werkzeug gekürzt, der Anfang fehlt)"
    return urteil


def _kontra_teil(state):
    kreport = state.get("kontra_report")
    if not isinstance(kreport, dict):
        return None
    kf = _findings(kreport.get("gegencheck"))
    angriffe = state.get("kontra_angriffe")
    return {"station": "kontra", "pruef_kennung": _kennung(_pruef_ids(kf), "kontra"),
            "urteile": [(_modell_name(f), _kontra_urteil(f)) for f in kf],
            "einwaende": list(angriffe or [])}


def _treue_teil(state, wurzel):
    treport = state.get("treue_report")
    if not isinstance(treport, dict):
        return None
    berichte = state.get("treue_berichte")
    kennung = (os.path.splitext(os.path.basename(berichte))[0]
               if isinstance(berichte, str) else "")
    pruefer = [p for p in (treport.get("pruefer") or []) if isinstance(p, dict)]
    stand = treport.get("geprueft_von") or "fehlt: nicht im Befund"
    urteile, einwaende = [], []
    for p in pruefer:
        # Ein Einzel-Urteil je Platz, wenn der Zustand eines traegt — sonst
        # sichtbar fehlt (kein GO/NO-GO aus `auswertbar` abgeleitet).
        v = p.get("verdikt_motor_nur_anzeige")
        einzel = (v.strip() if isinstance(v, str) and v.strip()
                  else "fehlt: kein Einzel-Urteil im Zustand")
        urteile.append((_modell_name(p), "%s; geprüft von %s" % (einzel, stand)))
        # Der Wortlaut eines Treue-Prüfers steht in `raw_output` (kontra.py,
        # `treue`: je Platz der Rohtext des Motors) — ungekuerzt uebernommen.
        if not p.get("auswertbar"):
            einwaende.append("%s — Ausfall: %s" % (
                _modell_name(p), p.get("abbruch_grund") or "nicht auswertbar"))
        else:
            # Immer der ganze Rohtext: die Treue wertet kein GO/NO-GO, ein
            # Filter nach Urteil liesse Einwaende still weg.
            roh = p.get("raw_output")
            kopf = "%s:" % _modell_name(p)
            if p.get("raw_output_truncated"):
                kopf += " (Rohtext vom Werkzeug gekürzt, der Anfang fehlt)"
            einwaende += [kopf, roh if isinstance(roh, str) and roh.strip()
                          else "fehlt: kein Rohtext im Befund"]
    return {"station": "treue",
            "pruef_kennung": _kennung([kennung] if kennung else [], "treue"),
            "urteile": urteile, "einwaende": einwaende,
            "fundstelle": _rel(berichte, wurzel)}


def _plan_gc_teil(laeufe, wurzel):
    import eskalation  # noqa: E402  (die eine Stelle der Rohtext-Saeuberung)
    laeufe = [l for l in laeufe or [] if isinstance(l, dict)]
    if not laeufe:
        return None
    urteile, ids, logs, einwaende = [], [], [], []
    for lauf in laeufe:
        reihenfolge, verdikt = [], {}
        for v in (lauf, lauf.get("wiederholung")):
            if not isinstance(v, dict):
                continue
            fs = _findings(v.get("report"))
            for f in fs:
                name = _modell_name(f)
                if name not in reihenfolge:
                    reihenfolge.append(name)
                if f.get("verdict") in ("GO", "NO-GO") \
                        and f.get("adapter_exit") == 0 and f.get("returncode") == 0:
                    verdikt[name] = f["verdict"]
                if f.get("verdict") == "NO-GO":
                    # gegencheck._judge bewahrt bei gekuerztem raw_output
                    # die volle Antwort separat auf. Nie aus dem Tail zitieren:
                    # gerade der erste Einwand kann vor der Grenze liegen.
                    voll = f
                    if f.get("raw_output_truncated"):
                        if not isinstance(f.get("raw_output_voll"), str) or not f["raw_output_voll"]:
                            raise PruefZeilenFehler(
                                "Plan-GC %s: vollständige Prüfer-Antwort fehlt; "
                                "gekürzter Rohtext ist keine Prüfspur" % name)
                        voll = dict(f, raw_output=f["raw_output_voll"])
                    text = eskalation.nogo_begruendung_aus_rohtext(voll) or "\n".join(
                        str(t) for t in (list(f.get("einwaende") or [])
                                         or list(f.get("blockers") or [])
                                         or [f.get("note")]) if t)
                    einwaende += ["%s (%s):" % (name, lauf.get("plan_doc")),
                                  text or "NO-GO ohne Begründung im Befund"]
            ids += [i for i in _pruef_ids(fs) if i not in ids]
            lp = _rel(v.get("log_pfad"), wurzel)
            if lp and lp not in logs:
                logs.append(lp)
        zusatz = " (%s)" % lauf.get("plan_doc") if len(laeufe) > 1 else ""
        urteile += [(n, verdikt.get(n, "fehlt: kein auswertbares Urteil") + zusatz)
                    for n in reihenfolge]
    return {"station": "plan-gc", "pruef_kennung": _kennung(ids, "plan-gc"),
            "urteile": urteile, "einwaende": einwaende,
            "fundstelle": " · ".join(logs)}


def baue_kommentare(state, laeufe, *, wurzel, erwarteter_pruefwert, stream=None,
                    stationen=STATIONEN) -> list:
    """[(station, text)] fuer die gelaufenen Stationen (Kontra, Treue, Plan-GC);
    `stationen` waehlt aus (der Graph sendet je Knoten genau seine Station).

    Die Papiere werden EINMAL gelesen; entspricht ihr Fingerabdruck nicht
    `erwarteter_pruefwert`, ist das PruefZeilenFehler (nichts gesendet, keine
    Bindung)."""
    fp, paare = plan_stand(wurzel, state.get("plan_docs"))
    if fp != erwarteter_pruefwert:
        raise PruefZeilenFehler(
            "gelesene Plan-Fassung entspricht nicht dem gebundenen Prüfwert %s "
            "(gelesene Fassung: %s) — zwischen Prüfwert-Vergleich und Lesen hat "
            "sich der Plan geändert; keine Bindung."
            % (str(erwarteter_pruefwert)[:12], fp[:12]))
    lauf_id, graph_log = lauf_aus_stdout(stream)
    ohne_log = "fehlt: kein Log-Pfad im Graph-Zustand und kein Lauf-Log des Graphen"
    kommentare = []
    bauer = (("kontra", lambda: _kontra_teil(state)),
             ("treue", lambda: _treue_teil(state, wurzel)),
             ("plan-gc", lambda: _plan_gc_teil(laeufe, wurzel)))
    # Nur die gewaehlten Stationen werden gebaut: der Befund einer anderen
    # Station darf den Versand dieser Station nicht blockieren.
    for teil in (baue() for name, baue in bauer if name in stationen):
        if teil is None:
            continue
        teil["fundstelle"] = teil.get("fundstelle") or graph_log or ohne_log
        kommentare.append((teil["station"], baue_kommentar(
            fingerabdruck=fp, plan_paare=paare, graph_lauf=lauf_id,
            fuellstand=state.get("fuellstand"), **teil)))
    return kommentare
