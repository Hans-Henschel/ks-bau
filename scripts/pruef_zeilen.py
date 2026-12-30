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
from collections import Counter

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


# #3236 E9.4: ein Inventar im vorhandenen Antwort-Block, kein zweites Register.
AUDIT_INVENTAR_MARKE = "E9-AUDIT-INVENTAR v1"
AUDIT_INVENTAR_ENDE = "E9-AUDIT-INVENTAR ENDE"
AUDIT_BAUM_VERTRAG = "E9-TICKET-PATCH-v4"


def audit_inventar_pruefen(daten, ticket=None):
    """Strenger Datenvertrag; ein kaputtes Inventar ist nie eine leere Menge."""
    def fehler(grund):
        raise PruefZeilenFehler("Audit-Inventar: " + grund)

    if not isinstance(daten, dict):
        fehler("kein Objekt")
    if daten.get("schema") != 1:
        fehler("Schema fehlt oder unbekannt")
    # Historische Inventare ohne Kennung bleiben fuer die Fund-Sollmenge
    # lesbar; als Aktualitaetsnachweis akzeptiert landen nur die neue Fassung.
    if "baum_vertrag" in daten and (
            not isinstance(daten["baum_vertrag"], str) or not daten["baum_vertrag"].strip()):
        fehler("Abdruckvertrag unlesbar")
    for feld in ("ticket", "lauf", "basis", "kopf", "baum"):
        if not isinstance(daten.get(feld), str) or not daten[feld].strip():
            fehler("Pflichtfeld %s fehlt" % feld)
    if not daten["ticket"].isdigit() or (ticket is not None and daten["ticket"] != str(ticket)):
        fehler("fremdes oder ungueltiges Ticket")
    for feld in ("basis", "kopf", "baum"):
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", daten[feld]):
            fehler("ungueltiger %s" % feld)
    bereich = daten.get("bereich")
    if not isinstance(bereich, list) or not bereich or not all(
            isinstance(p, str) and p.strip() for p in bereich):
        fehler("Quellbereich fehlt")
    if not isinstance(daten.get("abgeschlossen"), bool):
        fehler("Abschlussstatus fehlt")
    quellen = daten.get("quellen")
    if not isinstance(quellen, dict) or not quellen:
        fehler("Quellen fehlen")
    for quelle, q in quellen.items():
        if not isinstance(quelle, str) or not quelle.strip() or not isinstance(q, dict):
            fehler("Quell-Eintrag unlesbar")
        if q.get("status") not in ("erfolgreich", "ausfall", "nicht anwendbar"):
            fehler("Quellenstatus fehlt: " + quelle)
        if not isinstance(q.get("bericht"), str) or not q["bericht"].strip():
            fehler("Bericht-Fundstelle fehlt: " + quelle)
        ids = q.get("fund_ids")
        if not isinstance(ids, list) or not all(
                isinstance(i, str) and i.strip() and daten["lauf"] in i for i in ids):
            fehler("Fund-IDs fehlen oder tragen keine Laufkennung: " + quelle)
        if len(set(ids)) != len(ids):
            fehler("doppelte Fund-ID: " + quelle)
        # #3236 E9.4/F1: ein ausgefallener Pruefer kann zuvor Funde liefern.
        # Nur ein ausdruecklich nicht anwendbarer Lauf hat keine Fundliste.
        if q["status"] == "nicht anwendbar" and ids:
            fehler("nicht anwendbar ist keine Fundliste: " + quelle)
        if q["status"] == "ausfall" and (
                not isinstance(q.get("akte"), str) or not q["akte"].strip()):
            fehler("Aktenstatus fehlt: " + quelle)
        if q["status"] != "erfolgreich" and (
                not isinstance(q.get("grund"), str) or not q["grund"].strip()):
            fehler("Grund fehlt: " + quelle)
    return daten


def audit_inventar_text(daten):
    audit_inventar_pruefen(daten)
    return "\n".join((AUDIT_INVENTAR_MARKE,
                      # JSON-Escapes schuetzen @ vor der Zitat-Entschaerfung,
                      # ohne irgendeinen Wert beim Ein-/Auslesen zu veraendern.
                      json.dumps(daten, ensure_ascii=True, sort_keys=True).replace("@", r"\u0040"),
                      AUDIT_INVENTAR_ENDE))


def audit_inventar_lesen(body, ticket=None):
    """None ohne Inventar; vorhandene kaputte Pflichtdaten werfen laut."""
    if AUDIT_INVENTAR_MARKE not in str(body):
        return None
    gelesen = lies_kommentar(body)
    if gelesen is None or gelesen["station"] != "audit":
        return None
    zeilen = [z.removeprefix(ZITAT) for z in gelesen["antwort"]]
    if AUDIT_INVENTAR_MARKE not in zeilen:
        return None
    if zeilen.count(AUDIT_INVENTAR_MARKE) != 1 or zeilen.count(AUDIT_INVENTAR_ENDE) != 1:
        raise PruefZeilenFehler("Audit-Inventar: Block fehlt oder doppelt")
    start, ende = zeilen.index(AUDIT_INVENTAR_MARKE), zeilen.index(AUDIT_INVENTAR_ENDE)
    try:
        daten = json.loads("\n".join(zeilen[start + 1:ende]))
    except ValueError as exc:
        raise PruefZeilenFehler("Audit-Inventar: JSON unlesbar") from exc
    audit_inventar_pruefen(daten, ticket)
    if daten["lauf"] != gelesen["pruefung"]:
        raise PruefZeilenFehler("Audit-Inventar: Lauf passt nicht zum Kommentar")
    return daten


def audit_inventar_ergaenzen(body, daten):
    """Quellen nur additiv; Resume behaelt IDs, Abschluss darf nichts verlieren."""
    alt = audit_inventar_lesen(body, daten["ticket"])
    audit_inventar_pruefen(daten)
    if alt is not None:
        if alt.get("baum_vertrag") != daten.get("baum_vertrag"):
            raise PruefZeilenFehler("Audit-Inventar: widerspruechlicher Abdruckvertrag")
        for feld in ("ticket", "lauf", "basis", "kopf", "baum", "bereich"):
            if alt[feld] != daten[feld]:
                raise PruefZeilenFehler("Audit-Inventar: widerspruechlicher Nachtrag " + feld)
        if alt["abgeschlossen"] and alt != daten:
            raise PruefZeilenFehler("Audit-Inventar: abgeschlossenen Lauf nicht ersetzen")
        for quelle, q in alt["quellen"].items():
            if quelle not in daten["quellen"]:
                raise PruefZeilenFehler("Audit-Inventar: gesicherte Quelle entfernt/geaendert")
            neu = daten["quellen"][quelle]
            if neu == q:
                continue
            # #3236 E9.4: ein weiterer Versuch desselben Pflichtpruefers
            # ergaenzt die Quelle, statt einen zweiten Quellnamen zu erfinden.
            # Nur mit NEUEM Rohbeleg; alte IDs und Berichtpfade bleiben in
            # ihrer Reihenfolge erhalten. Abschluss bleibt oben unveraenderlich.
            vorher = q["bericht"].split("; ")
            nachher = neu["bericht"].split("; ")
            if (neu["fund_ids"][:len(q["fund_ids"])] != q["fund_ids"]
                    or nachher[:len(vorher)] != vorher
                    or len(nachher) <= len(vorher)
                    or len(set(nachher)) != len(nachher)):
                raise PruefZeilenFehler("Audit-Inventar: gesicherte Quelle entfernt/geaendert")
    gelesen = lies_kommentar(body)
    antwort = [z.removeprefix(ZITAT) for z in gelesen["antwort"]]
    if alt is not None:
        start = antwort.index(AUDIT_INVENTAR_MARKE)
        ende = antwort.index(AUDIT_INVENTAR_ENDE)
        del antwort[start:ende + 1]
    # ersetze_antwort behaelt alte Inventare; hier ersetzen wir bewusst nur
    # den vorab auf Monotonie geprueften Block.
    zeilen = _zeilen(body)
    start = zeilen.index("Antwort:")
    text = "\n".join(zeilen[:start + 1] + _zitat(
        antwort + [audit_inventar_text(daten)], "offen"))
    marke = _SITZUNGSMARKE_RE.search(str(body))
    if marke is not None:
        text += marke.group(0)
    return text


def audit_fund_abgleich(kommentare, ticket, abschnitt):
    """Vereinigung ALLER gelieferten Inventare, getrennt von Bau-Aktualitaet.

    Rueckgabe (Maengel, Inventare); nie Modelle oder Netz aus diesem Modul.
    Die Belege werden formal, nicht auf inhaltliche Wahrheit geprueft.
    Ohne Inventar muss der Aufrufer zusaetzlich den eigenen Ticket-Patch
    als codefrei nachweisen; dieser reine Parser hat keinen Git-Zugriff.
    """
    maengel, inventare, _ = audit_fund_zeilen(kommentare, ticket, abschnitt)
    return maengel, inventare


def audit_fund_zeilen(kommentare, ticket, abschnitt):
    """Ein Parser fuer Abgleich UND Schreiber: (Maengel, Inventare, gueltige Zeilen).

    Jede Zeile traegt ihre Inventar- und Quell-Daten; keine erneute Zuordnung
    anhand einer geratenen Laufkennung. Bei Maengeln darf nicht gelandet werden.
    """
    if not isinstance(kommentare, list) or not all(
            isinstance(k, dict) and isinstance(k.get("body"), str) for k in kommentare):
        raise PruefZeilenFehler("Audit: Kommentar-Liste nicht lesbar")
    soll, inventare, laeufe = {}, [], set()
    hat_audit = False
    for kommentar in kommentare:
        gelesen = lies_kommentar(kommentar["body"])
        if gelesen is not None and gelesen["station"] == "audit":
            hat_audit = True
        inventar = audit_inventar_lesen(kommentar["body"], ticket)
        if inventar is None:
            continue
        if inventar["lauf"] in laeufe:
            raise PruefZeilenFehler("Audit: mehrere Inventare fuer dieselbe Laufkennung")
        laeufe.add(inventar["lauf"])
        inventare.append(inventar)
        for quelle, q in inventar["quellen"].items():
            for fund in q["fund_ids"]:
                schluessel = (quelle, fund)
                if schluessel in soll:
                    raise PruefZeilenFehler("Audit: Fund in mehreren Inventaren")
                soll[schluessel] = (inventar, q)
    maengel, gesehen, zeilen = [], set(), []
    auditfrei_begruendet = False
    for zeile in abschnitt.splitlines():
        z = zeile.strip()
        if not z or z.startswith("<!--"):
            continue
        if z == "keine Funde":
            if soll:
                maengel.append("Pruef-Funde: keine Funde widerspricht dem Ticket-Inventar")
            continue
        if z.casefold().startswith(("entfällt, weil ", "entfaellt, weil ")):
            if hat_audit:
                maengel.append("Audit-Pruefung vorhanden: entfaellt ersetzt keine Einordnungen")
            elif z.split(" ", 2)[2].strip():
                auditfrei_begruendet = True
            else:
                maengel.append("Pruef-Funde: entfaellt ohne Grund")
            continue
        teile = [t.strip() for t in zeile.lstrip().split(" · ", 3)]
        if (len(teile) != 4 or teile[2] not in ("A", "B", "C", "D", "G")
                or (not teile[3] and teile[2] != "G")):
            maengel.append("Pruef-Funde: unlesbare Zeile " + z)
            continue
        schluessel = tuple(teile[:2])
        vorher = len(maengel)
        if schluessel not in soll:
            maengel.append("Pruef-Funde: unbekannter Fund " + repr(schluessel))
        if schluessel in gesehen:
            maengel.append("Pruef-Funde: doppelte Einordnung " + repr(schluessel))
        gesehen.add(schluessel)
        beleg = teile[3].casefold()
        if teile[2] == "A" and (re.search(r"\boffen\b", beleg) or not any(
                w in beleg for w in ("behoben", "commit", "prüf", "pruef"))):
            maengel.append("Pruef-Funde: A ohne Behebungsbeleg " + repr(schluessel))
        if teile[2] == "B" and not all(w in beleg for w in (
                "park", "grund", "nutzen", "risiko", "trigger", "review")):
            maengel.append("Pruef-Funde: B ohne vollstaendigen Parkbeleg " + repr(schluessel))
        if teile[2] == "G" and not re.search(
                r"(?:[^\s:]+\.[A-Za-z0-9_+-]+:[1-9][0-9]*\b|\b[0-9a-fA-F]{7,40}\b|"
                r"https://github\.com/[^\s/]+/[^\s/]+/[^\s]+)", teile[3]):
            maengel.append("Pruef-Funde: G ohne Beleg der Gegenposition " + repr(schluessel))
        if len(maengel) == vorher:
            inventar, q = soll[schluessel]
            zeilen.append(dict(quelle=teile[0], fund_id=teile[1], einordnung=teile[2],
                               inventar=inventar, quell_daten=q))
    maengel.extend("Pruef-Funde: fehlende Einordnung " + repr(k)
                   for k in sorted(soll.keys() - gesehen))
    if not inventare and not auditfrei_begruendet:
        maengel.append("Audit: kein Inventar und kein begruendeter auditfreier Stand-Nachzug")
    return maengel, inventare, zeilen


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


def inhalt_hash(text) -> str:
    """sha256 EINES Plan-Texts mit normierten Zeilenenden: der Wert je `Plan-Pfad:`-Zeile."""
    import plan_fingerprint  # noqa: E402
    return hashlib.sha256(
        plan_fingerprint._ZEILENENDE_RE.sub("\n", text).encode("utf-8")).hexdigest()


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
        paare.append([schluessel, inhalt_hash(text), _rel(str(roh), wurzel)])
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
    fp, paare, _bauteile = plan_stand_mit_bauteilen(wurzel, docs)
    return fp, paare


def plan_stand_mit_bauteilen(wurzel, docs) -> tuple:
    """(fp, paare, {repo-relativer Pfad: [Bauteil-Schluessel]}) aus denselben EINMAL
    gelesenen Texten (#5625): Fingerabdruck und Bauteil-Liste laufen nicht auseinander."""
    docs = list(docs or [])
    if not docs:
        raise PruefZeilenFehler("keine Plan-Dokumente angegeben")
    texte = [_lies_plan(d if os.path.isabs(d) else os.path.join(str(wurzel), d))
             for d in docs]
    paare, grund = _paare_aus_texten(wurzel, docs, texte)
    if paare is None:
        raise PruefZeilenFehler("Fingerabdruck nicht berechenbar: %s" % grund)
    bauteile = {_rel(str(d), wurzel): [
                    s for s, _k in bauteile_aus_text(text, os.path.basename(str(d)))]
                for d, text in zip(docs, texte)}
    return (_wert_aus_paaren(paare), [(anzeige, wert) for _k, wert, anzeige in paare],
            bauteile)


# --------------------------------------------------------------------------- #
# Pflicht-Bauteile eines Bauplans (#5625 W12-C1)
# --------------------------------------------------------------------------- #

BAUTEIL_MARKE = "KS-BAUTEILE"
_BAUTEIL_RE = re.compile(
    r"^" + re.escape(ZITAT) + BAUTEIL_MARKE + r" (?P<pfad>[^·]+?) ·(?: (?P<liste>.*))?$")
# Kennung: Grossbuchstabe und Ziffer (E1, W12-E4, B′7.5a). Ohne verschachtelte
# Wiederholung, damit lange Grossbuchstaben-Woerter nicht zuruecksetzen.
_KENNUNG = r"[A-ZÄÖÜ][A-ZÄÖÜ′’'\-]*\d[0-9A-Za-z.′’'\-]*"
_KENNUNG_KLAMMER_RE = re.compile(r"\(\s*(%s)\s*\)" % _KENNUNG)
_KENNUNG_ANFANG_RE = re.compile(r"\W*(%s)(?![0-9A-Za-zÄÖÜäöüß])" % _KENNUNG)
_PLAN_DATEI_RE = re.compile(r"^BAUPLAN_[^/]*\.md$")
# Wert der Spalte `notwendigkeit`: `muss`, auch `✅ muss`, `_muss_`, `notwendigkeit: muss`.
_MUSS_RE = re.compile(r"[\W_]*(?:notwendigkeit\s*:[\W_]*)?muss(?![^\W_]|-)")
_LINK_ZIEL_RE = re.compile(r"\]\(\s*<?([^)\s>#]*)")


# Backtick-Zaun nur ohne weitere Backticks in der Zeile (sonst ist es Code im Satz).
_ZAUN_AUF_RE = re.compile(r"(`{3,})[^`]*$|(~{3,})")
# Code im Satz bleibt stehen (ein `<!--` darin oeffnet nichts), geschlossene Kommentare fallen weg.
_KOMMENTAR_RE = re.compile(r"(`+)(?:(?!\1).)*\1|<!--.*?-->")
_NOTWENDIGKEIT_RE = re.compile(r"notwendigkeit(?![\wäöüß])")
_OHNE_NAMEN = "(Zeile ohne Namen)"
_NUMMER_RE = re.compile(r"[\d.#]+")                  # Nummernspalte, nie der Name
_ZITAT_ZEICHEN_RE = re.compile(r"(?:>\s*)*")
_LISTEN_ZEICHEN_RE = re.compile(r"(?:(?:[-*+]|\d{1,9}[.)])\s+)*")


def _sichtbare_zeilen(text) -> list:
    """Die Zeilen ohne Code-Zaeune (je eine Leerzeile), ohne HTML-Kommentare und ohne
    Zitat-Zeichen `>`. Ein Zaun im Zitat endet spaetestens mit dem Zitat. Eine reine
    Kommentarzeile faellt weg und beendet so keine Tabelle. Ueber mehrere Zeilen geht ein
    Kommentar nur, wenn `<!--` am Zeilenanfang steht (so zeigt es auch GitHub)."""
    sichtbar, zaun, tiefe, kommentar = [], None, 0, False
    for roh in str(text).lstrip("\ufeff").splitlines():
        roh = roh.strip()
        zitat = _ZITAT_ZEICHEN_RE.match(roh).group(0)
        if zaun and zitat.count(">") < tiefe:
            zaun = None
        if zaun:
            # Nur die Zitat-Zeichen des Anfangs zaehlen: `> ```` schliesst keinen Zaun ohne Zitat.
            rest = re.sub(r"^(?:>\s*){%d}" % tiefe, "", roh)
            if re.fullmatch("%s{%d,}" % (zaun[0], len(zaun)), rest):
                zaun = None
            sichtbar.append("")
            continue
        zeile = roh = roh[len(zitat):]
        if kommentar:
            _davor, ende, zeile = zeile.partition("-->")
            if not ende:
                continue
            kommentar, zeile = False, zeile.strip()
        auf = _ZAUN_AUF_RE.match(zeile, _LISTEN_ZEICHEN_RE.match(zeile).end())
        if auf:
            zaun, tiefe = auf.group(1) or auf.group(2), zitat.count(">")
            sichtbar.append("")
            continue
        zeile = _KOMMENTAR_RE.sub(lambda t: t.group(0) if t.group(1) else "", zeile).strip()
        if zeile.startswith("<!--"):
            kommentar = True
        elif zeile or not roh:
            sichtbar.append(zeile)
    return sichtbar


def _tabellen_zellen(zeile) -> list:
    """Zellen einer Tabellenzeile, mit oder ohne aeussere Striche."""
    teile = [t.strip() for t in re.split(r"(?<!\\)\|", zeile)]
    if len(teile) > 1 and not teile[0]:
        del teile[0]
    if len(teile) > 1 and not teile[-1]:
        del teile[-1]
    return teile


def _ohne_markup(zelle) -> str:
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", zelle)
    return " ".join(text.replace("*", "").replace("`", "").replace("~~", "").split())


def bauteile_aus_text(text, eigener_name="") -> list:
    """[(Schluessel, hat_Kennung)] je `muss`-Zeile aller Tabellen mit Spalte
    `notwendigkeit`, ausserhalb von Code-Zaeunen und HTML-Kommentaren. Eine Kennung steht
    so oft in der Liste wie in der Tabelle mit den meisten Zeilen dazu (Uebersicht plus
    Detail zaehlt einmal). Namens-Zelle ist die erste nicht leere, die keine blosse Nummer
    ist; verlinkt sie auf eine andere `BAUPLAN_*.md` als `eigener_name`, zaehlt die Zeile
    nicht (jener Plan wird selbst geprueft)."""
    zeilen = _sichtbare_zeilen(text)
    teile, gezaehlt, i = [], Counter(), 0
    selbst = eigener_name.casefold()
    while i < len(zeilen):
        kopf = _tabellen_zellen(zeilen[i]) if "|" in zeilen[i] else []
        notw = next((j for j, c in enumerate(kopf)
                     if _NOTWENDIGKEIT_RE.match(_ohne_markup(c).lower())), None)
        trenn = zeilen[i + 1] if i + 1 < len(zeilen) else ""
        if (notw is None or "|" not in trenn
                or not all(re.fullmatch(r":?-+:?", c) for c in _tabellen_zellen(trenn))):
            i += 1
            continue
        i += 2
        in_tabelle = Counter()
        while i < len(zeilen) and zeilen[i] and not zeilen[i].startswith("#"):
            zellen = _tabellen_zellen(zeilen[i])
            i += 1
            if len(zellen) <= max(notw, 1):
                continue
            # Durchgestrichen ist abgeloest: faellt samt Inhalt weg.
            if not _MUSS_RE.match(_ohne_markup(re.sub(r"~~.*?~~", "", zellen[notw])).lower()):
                continue
            gefuellt = [c for j, c in enumerate(zellen) if j != notw and _ohne_markup(c)]
            roh = next((c for c in gefuellt if not _NUMMER_RE.fullmatch(_ohne_markup(c))),
                       gefuellt[0] if gefuellt else "")
            ziele = [z.replace("\\", "/").rsplit("/", 1)[-1] for z in _LINK_ZIEL_RE.findall(roh)]
            if any(_PLAN_DATEI_RE.match(z) and z.casefold() != selbst for z in ziele):
                continue
            name = _ohne_markup(roh) or _OHNE_NAMEN
            klammern = _KENNUNG_KLAMMER_RE.findall(name)
            anfang = _KENNUNG_ANFANG_RE.match(name)
            kennung = klammern[-1] if klammern else (anfang.group(1) if anfang else None)
            if not kennung:
                teile.append((name, False))
                continue
            kennung = kennung.rstrip(".-")
            in_tabelle[kennung] += 1
            if in_tabelle[kennung] > gezaehlt[kennung]:
                gezaehlt[kennung] += 1
                teile.append((kennung, True))
    return teile


def bauteil_zuwachs(alt, neu) -> tuple:
    """(ausloesende Schluessel, Namenstausch) zwischen zwei `bauteile_aus_text`-Listen.
    Kennungen zaehlen, wenn ihre Anzahl steigt (auch von 0); Namen ohne Kennung nur bei
    steigender Gesamtzahl.
    Namenstausch = (alte, neue Namen) bei anderem Namen ohne Netto-Zuwachs, sonst None."""
    zuwachs = list(Counter(s for s, kennung in neu if kennung)
                   - Counter(s for s, kennung in alt if kennung))
    alte_namen = Counter(s for s, kennung in alt if not kennung)
    neue_namen = Counter(s for s, kennung in neu if not kennung)
    dazu = list(neue_namen - alte_namen)
    if sum(neue_namen.values()) > sum(alte_namen.values()):
        return zuwachs + dazu, None
    return zuwachs, ((list(alte_namen - neue_namen), dazu) if dazu else None)


def _feld_kodiert(text) -> str:
    # `;` trennt die Schluessel, `·` die Felder der Zeile.
    return str(text).replace("%", "%25").replace(";", "%3B").replace("·", "%B7")


def _feld_gelesen(text) -> str:
    return (text.replace("@\u200b", "@").replace("%3B", ";").replace("%B7", "·")
            .replace("%25", "%"))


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
                   fuellstand=None, bauteile=None) -> str:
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
    if bauteile is not None:        # auch die leere Liste steht da: "Liste vorhanden"
        for pfad, _wert in plan_paare:
            zeilen += _zitat(["%s %s · %s" % (BAUTEIL_MARKE, _feld_kodiert(pfad), "; ".join(
                _feld_kodiert(s) for s in bauteile[pfad]))], "keine")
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
    # Bauteil-Liste (#5625): nur die ersten Zeilen des Blocks, je Plan-Pfad einmal -
    # ein spaeterer Pruefer-Text mit derselben Marke bleibt ein Einwand.
    pfade = {pfad for pfad, _wert in daten["plan_pfade"]}
    daten["bauteile"] = {}
    while daten["einwaende"]:
        t = _BAUTEIL_RE.match(daten["einwaende"][0])
        pfad = _feld_gelesen(t.group("pfad")) if t else None
        if pfad not in pfade or pfad in daten["bauteile"]:
            break
        daten["bauteile"][pfad] = [_feld_gelesen(s)
                                   for s in (t.group("liste") or "").split("; ") if s]
        del daten["einwaende"][0]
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
    inventar = audit_inventar_lesen(body)
    lies_kommentar(body)
    if not any(str(t).strip() for t in antwort):
        raise PruefZeilenFehler("leerer Antwort-Text")
    zeilen = _zeilen(body)
    start = zeilen.index("Antwort:")
    antwort = list(antwort)
    if inventar is not None:
        if any(AUDIT_INVENTAR_MARKE in str(t) for t in antwort):
            raise PruefZeilenFehler("Antwortnachtrag darf das Audit-Inventar nicht ersetzen")
        antwort.append(audit_inventar_text(inventar))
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


def urteil_mit_ersatz(urteil, befund):
    """Optionalen Einsatz-Grund anhaengen; ohne Einsatz zeichengleich."""
    if befund.get("ersatz_grund"):
        return urteil + " · nur als Ersatz: " + befund["ersatz_grund"]
    return urteil


def _kontra_teil(state):
    kreport = state.get("kontra_report")
    if not isinstance(kreport, dict):
        return None
    kf = _findings(kreport.get("gegencheck"))
    angriffe = state.get("kontra_angriffe")
    return {"station": "kontra", "pruef_kennung": _kennung(_pruef_ids(kf), "kontra"),
            "urteile": [(_modell_name(f), urteil_mit_ersatz(_kontra_urteil(f), f)) for f in kf],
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
        urteile.append((_modell_name(p), urteil_mit_ersatz(
            "%s; geprüft von %s" % (einzel, stand), p)))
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
        reihenfolge, verdikt, befunde = [], {}, {}
        for v in (lauf, lauf.get("wiederholung")):
            if not isinstance(v, dict):
                continue
            fs = _findings(v.get("report"))
            zahl = {}
            for f in fs:
                name = _modell_name(f)
                # #6085: familien=aus laesst dasselbe Modell zweimal pruefen.
                zahl[name] = zahl.get(name, 0) + 1
                platz = (name, zahl[name])
                if platz not in verdikt:
                    befunde[platz] = f
                if platz not in reihenfolge:
                    reihenfolge.append(platz)
                if f.get("verdict") in ("GO", "NO-GO") \
                        and f.get("adapter_exit") == 0 and f.get("returncode") == 0:
                    verdikt[platz] = f["verdict"]
                    befunde[platz] = f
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
        urteile += [(p[0], urteil_mit_ersatz(
            verdikt.get(p, "fehlt: kein auswertbares Urteil") + zusatz, befunde[p]))
                    for p in reihenfolge]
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
    fp, paare, bauteile = plan_stand_mit_bauteilen(wurzel, state.get("plan_docs"))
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
            fingerabdruck=fp, plan_paare=paare, bauteile=bauteile, graph_lauf=lauf_id,
            fuellstand=state.get("fuellstand"), **teil)))
    return kommentare
