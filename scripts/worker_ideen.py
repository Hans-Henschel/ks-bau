#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W12 (#2621): Ideen-Vorschlaege der Worker-Routinen — sammeln, annehmen, ablehnen.

Die Worker-Routinen legen kein Ticket an. Sie schlagen Hans Ideen in der lokalen
Liste `ideen_vorschlaege` vor (`worker_ablage`); erst `idee-annehmen` legt ein
Unter-Ticket von #2618 an (`gh issue create --parent`).

Schluessel (Identitaet eines Vorschlags, sieht Hans nie):
  newsfeed:<normalisierte URL> · neuerungen:<Kennung> · pakete:<paket>==<version> ·
  deadcode:<datei>::<name>
`ideen_sammeln` ist rein (kein Netz, keine Ablage); `annehmen`/`ablehnen` arbeiten
auf der Ablage und gehen fuer GitHub ueber `ticket_sitzung._gh` (die eine gh-Naht).
Alle Werte in "Pipeline-Werte" des W12-Plans: Anzeige 10, Titel 120 Zeichen, Text
4000 Zeichen, Kurz-Zeile 200 Zeichen, hoechstens 100 Unter-Tickets (GitHub-Doku,
abgerufen 2026-11-20), Sperre ohne Wartezeit (timeout=0).
"""
import datetime
import hashlib
from pathlib import Path
import json
import re
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

import ablage_zustand
import worker_ablage as ablage
from worker_ablage import WorkerFehler

# 120 Zeichen: lesbarer GitHub-Titel, laengere Saetze enden mit "…" (W12-Plan,
# ⚠ BAUCH; die Sichtung liest den Titel in einer Zeile).
TITEL_MAX = 120
# 4000 Zeichen: Ticket-Text bleibt erfassbar, der ganze Lauf-Bericht steht daneben
# in der Ablage (W12-Plan, ⚠ BAUCH).
TEXT_MAX = 4000
# 200 Zeichen: Kurz-Zeile in `worker_tafel.py ideen` (W12-Plan, ⚠ BAUCH).
KURZ_MAX = 200
# 10 offene Vorschlaege je `ideen`-Aufruf: gleiche Groesse wie die Sichtungs-Schwelle
# "10 offene Ideen" der Regel; der Rest steht als "… und n weitere" (W12-Plan).
ANZEIGE = 10
# 5 Kennungen im Text, danach "… und n weitere": haelt die Zeile lesbar (W12-Plan
# nennt die Kuerzung, nicht die Zahl; ⚠ BAUCH).
KENNUNGEN_MAX = 5
# GitHub: hoechstens 100 Unter-Tickets je Eltern-Ticket
# (https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/adding-sub-issues,
# Abruf 2026-11-20). Folge: darueber legt `gh` laut nicht an, der Vorschlag bleibt
# auf `in_annahme` und die Wiederholung prueft zuerst den vollen Marker.
UNTER_TICKETS_MAX = 100
# GitHub-Doku: `gh issue list` liefert hoechstens 1000 Treffer je Suche; ein
# voller Trefferhaufen ist kein Beweis fuer "Marker fehlt" (W12-Plan).
SUCHE_LIMIT = 1000

SAMMEL_TICKET = 2618
MARKEN = ("idee", "notwendigkeit:kann")
# Der Schluessel kann Leerzeichen tragen (deadcode-Pfad, z. B.
# `deadcode:scripts/mit leerzeichen.py::alt`); `<`, `>` und Zeilenumbrueche sind
# ausgeschlossen, damit ein fremder Body die Marker-Leser nicht aufbricht (W12 E-C).
MARKER_RE = re.compile(r"<!-- worker-idee: ([^<>\r\n]+) -->")
# npm nennt bei `fixAvailable: true` keinen Ziel-Versionsstand; der Vorschlag sagt
# das offen statt eine Version zu erfinden (W12-Plan: Fix bekannt reicht).
NPM_FIX_OHNE_VERSION = "neuere Fassung (npm nennt keine Version)"
TRACKING = ("fbclid", "gclid", "mc_cid", "mc_eid")
# @ ist nur direkt nach einem Wortzeichen und vor einer Ziffer harmlos
# (Kennung werkzeug@1.2.3); alles andere wird unlesbar gemacht (W12 E-E).
AT_RE = re.compile(r"(?<!\w)@(?=[A-Za-z0-9_])|(?<=\w)@(?=[A-Za-z_])")


# --------------------------------------------------------------------------- #
# Titel, Text, Entschaerfung
# --------------------------------------------------------------------------- #
def at_entschaerfen(text):
    """Jedes @ vor einem Namenszeichen unlesbar machen — ausser "wort@123".

    Die Bestandsfunktion `worker_start.erwaehnungen_entschaerfen` laesst
    `-@name`, `/@name` und `.@name` stehen; das Ideen-Modul braucht die strengere
    Form (W12 E-E). Rueckgabe ist immer eine Zeichenkette.
    """
    return AT_RE.sub("@\u200b", str(text))


def _entferne_urls(text):
    """URL-artige Woerter vollstaendig durch "[Link entfernt]" ersetzen.

    Erkannt wird mit `worker_start.URL_IM_TEXT` (dieselbe Quelle, keine zweite
    Erkennung); entfernt wird das ganze Wort, damit keine halbe Adresse stehen
    bleibt. Nackte Domains ohne Schema bleiben stehen (benannte Luecke, W12-Plan).
    """
    from worker_start import URL_IM_TEXT
    teile, pos = [], 0
    for treffer in URL_IM_TEXT.finditer(text):
        if treffer.start() < pos:
            continue
        teile.append(text[pos:treffer.start()])
        ende = treffer.end()
        while ende < len(text) and not text[ende].isspace():
            ende += 1
        teile.append("[Link entfernt]")
        pos = ende
    teile.append(text[pos:])
    return "".join(teile)


def _url_zitat(url):
    """Kandidaten-URL als Quelle: bleibt lesbar, kann aber kein Merkmal faelschen.

    Die URL stammt aus dem Kandidaten (nicht aus dem Modelltext), wird aber als
    Fremdtext behandelt: ein eingebettetes `<!-- worker-idee: … -->` darf nach
    Hans' Annahme nicht als echter Marker im Ticket-Body landen (`_klar` bricht
    den Kommentar-Anfang, `merkmale_entschaerfen` deckt die Restform ab).
    """
    from worker_start import _klar, merkmale_entschaerfen
    return merkmale_entschaerfen(_klar(url))


def _fremdtext(text):
    """Fremdtext einzeilig, ohne URL, ohne Worker-Merkmal, ohne Erwaehnung."""
    from worker_start import _klar, merkmale_entschaerfen
    return at_entschaerfen(merkmale_entschaerfen(_entferne_urls(_klar(text))))


def _kuerzen(text, grenze):
    text = " ".join(str(text).split())
    if len(text) <= grenze:
        return text
    return text[:max(0, grenze - 1)].rstrip() + "…"


def _titel(routine, schluessel, satz):
    """`WORKER-<ROUTINE>-<6 Hex aus sha1(Schluessel)>-01: <Satz>` (W12 E-D).

    Der Kurz-Hash ist nur Anzeige; die Identitaet ist der volle Marker im Ticket.
    """
    kurz = hashlib.sha1(schluessel.encode("utf-8")).hexdigest()[:6]  # noqa: S324 - Anzeige-Kurzkennung im Titel, voller Marker bleibt Identitaet
    kopf = "WORKER-%s-%s-01: " % (routine.upper(), kurz)
    return kopf + _kuerzen(satz, max(1, TITEL_MAX - len(kopf)))


def _text(zeilen):
    text = "\n\n".join(z for z in zeilen if z)
    if len(text) <= TEXT_MAX:
        return text
    return text[:TEXT_MAX - 1].rstrip() + "…"


def _vorschlag(routine, schluessel, satz, zeilen, lauf_datum):
    return {"schluessel": schluessel, "routine": routine,
            "titel": _titel(routine, schluessel, satz),
            "text": _text(zeilen), "lauf_datum": lauf_datum}


def _lauf_datum(heute):
    return str(heute)


# --------------------------------------------------------------------------- #
# URL-Schluessel (newsfeed)
# --------------------------------------------------------------------------- #
def _tracking(name):
    return name.lower().startswith("utm_") or name.lower() in TRACKING


def url_schluessel(url):
    """Derselbe Artikel aus zwei Feeds ergibt denselben Schluessel.

    Schema und Host klein, Fragment weg, Tracking-Parameter weg
    (`utm_*`, `fbclid`, `gclid`, `mc_cid`, `mc_eid`; Liste ⚠ BAUCH im W12-Plan),
    Pfad und uebrige Parameter unveraendert. `<`/`>` werden kodiert, damit kein
    Vorschlags-Schluessel einen HTML-Kommentar aufbrechen kann.
    """
    if not isinstance(url, str) or not url.strip():
        raise WorkerFehler("Ideen-Vorschlag: newsfeed-URL fehlt")
    teile = urlsplit(url.strip())
    if not teile.scheme or not teile.netloc:
        raise WorkerFehler("Ideen-Vorschlag: newsfeed-URL unbrauchbar: %r" % url)
    pfad = quote(teile.path, safe="/%:@!$&'()*+,;=-._~")
    paare = [(k, v) for k, v in parse_qsl(teile.query, keep_blank_values=True) if not _tracking(k)]
    query = urlencode(paare) if paare else ""
    return "%s://%s%s%s" % (teile.scheme.lower(), teile.netloc.lower(), pfad,
                            "?" + query if query else "")


# --------------------------------------------------------------------------- #
# Extraktoren je Routine (rein, ohne Netz)
# --------------------------------------------------------------------------- #
def _melden(daten):
    if not isinstance(daten.get("melden"), list):
        raise WorkerFehler("Ideen-Vorschlaege: melden-Liste fehlt")
    return daten["melden"]


def _versions_max(werte):
    """Hoechste Version nach PEP-440-Ordnung (1.2 > 1.2rc1); unlesbare Version = lauter Fehler."""
    from packaging.version import InvalidVersion, Version

    def schluessel(wert):
        try:
            return Version(wert)
        except (InvalidVersion, TypeError) as exc:
            raise WorkerFehler("Ideen-Vorschlaege: Version nicht lesbar: %r" % (wert,)) from exc
    return max(werte, key=schluessel)


def _haupt(version):
    """Erste Zahl eines Versionstexts (Hauptversion) oder None, wenn nicht lesbar."""
    if not isinstance(version, str):
        return None
    m = re.match(r"\s*v?(\d+)", version)
    return int(m.group(1)) if m else None


def _fix_ziel(eintrag):
    """Bekannter Fix als Ziel-Text, sonst None.

    pip-audit nennt die behobene Version (`behoben_ab`); npm reicht
    `fixAvailable` unveraendert durch (`scripts/worker_pakete.py:527`):
    `true` = Fix vorhanden ohne Versionsangabe, Objekt = Ziel mit `version`.
    Nur ein bekannter Fix macht einen Vorschlag (W12-Plan).
    """
    behoben = eintrag.get("behoben_ab")
    if isinstance(behoben, list) and behoben:
        from packaging.version import InvalidVersion, Version

        haupt = _haupt(eintrag.get("version"))
        if haupt is not None:
            # W13 E1: die KLEINSTE behebende Version in der Hauptversion des Pins; gibt es keine, die hoechste (Hauptsprung).
            passend = []
            for b in behoben:
                try:
                    v = Version(b)
                except (InvalidVersion, TypeError):
                    continue                  # nicht ordenbar: kommt nicht als "kleinste" in Frage
                if v.major == haupt:
                    passend.append((v, b))
            if passend:
                return min(passend, key=lambda p: p[0])[1]
        return _versions_max(behoben)
    fix = eintrag.get("fix_verfuegbar")
    if fix is None or fix is False:
        return None
    if fix is True:
        return NPM_FIX_OHNE_VERSION
    if isinstance(fix, dict):
        version = fix.get("version")
        if isinstance(version, str) and version.strip():
            return version
        return NPM_FIX_OHNE_VERSION
    raise WorkerFehler("Ideen-Vorschlaege: fix_verfuegbar unbrauchbar: %r" % (fix,))


def _pakete(daten, lauf_datum):
    gruppen = {}
    for eintrag in _melden(daten):
        if not isinstance(eintrag, dict):
            raise WorkerFehler("Ideen-Vorschlaege: melden-Eintrag ist kein Objekt")
        fix = _fix_ziel(eintrag)
        if fix is None:
            continue                      # ohne bekannten Fix kein Vorschlag (W12-Plan)
        paket, version = eintrag.get("paket"), eintrag.get("version")
        if not isinstance(paket, str) or not isinstance(version, str) or not paket or not version:
            raise WorkerFehler("Ideen-Vorschlaege: pakete-Eintrag ohne paket/version")
        gruppe = gruppen.setdefault((paket, version), {"fix": set(), "ids": [], "listen": set()})
        gruppe["fix"].add(fix)
        gruppe["ids"].append(_fremdtext(eintrag.get("id", eintrag.get("detail", ""))))
        gruppe["listen"].update(_fremdtext(x) for x in eintrag.get("listen") or [])
    ergebnis = []
    for (paket, version), gruppe in sorted(gruppen.items()):
        # Der Platzhalter "npm nennt keine Version" ist keine Version und nimmt nicht an der Ordnung teil.
        echte = sorted(gruppe["fix"] - {NPM_FIX_OHNE_VERSION})
        fix = _fremdtext(_versions_max(echte) if echte else NPM_FIX_OHNE_VERSION)
        sprung = (_haupt(fix) is not None and _haupt(version) is not None and _haupt(fix) != _haupt(version))
        paket, version = _fremdtext(paket), _fremdtext(version)
        anzahl = len(gruppe["ids"])
        satz = "%s %s auf %s heben%s (%d bekannte Sicherheitslücke%s)" % (
            paket, version, fix, " (Hauptsprung)" if sprung else "", anzahl, "" if anzahl == 1 else "n")
        kennungen = ", ".join(gruppe["ids"][:KENNUNGEN_MAX])
        if anzahl > KENNUNGEN_MAX:
            kennungen += " … und %d weitere" % (anzahl - KENNUNGEN_MAX)
        listen_teil = ""
        if gruppe["listen"]:
            listen_teil = " (Liste: %s)" % ", ".join(sorted(gruppe["listen"]))
        zeilen = ["Paket %s ist in Version %s eingetragen%s." % (paket, version, listen_teil),
                  "Bekannte Sicherheitslücken: %d (%s)." % (anzahl, kennungen),
                  "Fix: auf %s heben." % fix]
        ergebnis.append(_vorschlag("pakete", "pakete:%s==%s" % (paket, version), satz,
                                   zeilen, lauf_datum))
    return ergebnis


def _deadcode(daten, lauf_datum):
    ergebnis = []
    for eintrag in _melden(daten):
        if not isinstance(eintrag, dict):
            raise WorkerFehler("Ideen-Vorschlaege: melden-Eintrag ist kein Objekt")
        if eintrag.get("grund") != "toter-code" or eintrag.get("stufe") != "bestaetigt":
            continue                      # nur bestaetigter toter Code (W12-Plan)
        detail = str(eintrag.get("detail", ""))
        datei, trenner, name = detail.partition("::")
        if not trenner or not datei or not name:
            raise WorkerFehler("Ideen-Vorschlaege: deadcode-detail ohne datei::name: %r" % detail)
        datei, name = _fremdtext(datei), _fremdtext(name)
        zeilen = ["%s::%s (Zeile %s) wird nicht aufgerufen." % (datei, name, eintrag.get("zeile", "?")),
                  "Belege: %s Stimme(n), Vertrauen %s, Art %s." % (
                      eintrag.get("stimmen", "?"), eintrag.get("vertrauen", "?"), eintrag.get("art", "?"))]
        ergebnis.append(_vorschlag("deadcode", "deadcode:" + detail,
                                   "%s in %s wird nicht aufgerufen" % (name, datei), zeilen, lauf_datum))
    return ergebnis


NEUERUNGEN_SATZ = {"überflüssig": "ist für KS überflüssig",
                   "gebrochen": "bricht den KS-Code",
                   "einfacher": "macht den KS-Code einfacher"}


def _neuerungen(daten, lauf_datum):
    urteile = daten.get("vorschlaege")
    if urteile is None:
        return []                          # festes Skript ohne Modell-Urteil: keine Vorschlaege
    if type(urteile) is not list:
        raise WorkerFehler("Ideen-Vorschlaege: vorschlaege ist keine Liste")
    treffer = {str(m.get("kennung")): m for m in _melden(daten) if isinstance(m, dict)}
    ergebnis = []
    for urteil in urteile:
        if not isinstance(urteil, dict) or not isinstance(urteil.get("kennung"), str):
            raise WorkerFehler("Ideen-Vorschlaege: neuerungen-Urteil ohne Kennung")
        kennung = urteil["kennung"]
        eintrag = treffer.get(kennung)
        if eintrag is None:
            raise WorkerFehler("Ideen-Vorschlaege: Urteil zu unbekannter Kennung %r" % kennung)
        wort = urteil.get("urteil")
        if wort not in NEUERUNGEN_SATZ:
            raise WorkerFehler("Ideen-Vorschlaege: neuerungen-Urteil ungueltig: %r" % (wort,))
        werkzeug, version = eintrag.get("werkzeug"), eintrag.get("version")
        zeile = kennung.rsplit("#", 1)[-1]
        if not isinstance(werkzeug, str) or not isinstance(version, str):
            raise WorkerFehler("Ideen-Vorschlaege: neuerungen-Treffer ohne werkzeug/version")
        werkzeug, version = _fremdtext(werkzeug), _fremdtext(version)
        zitat = _fremdtext(eintrag.get("zitat", ""))
        fundstellen = ", ".join(_fremdtext(f) for f in eintrag.get("fundstellen") or [])
        zeilen = ["Werkzeug %s, Version %s, Zeile %s (Kennung %s)." % (
                      werkzeug, version, zeile, _fremdtext(kennung)),
                  "Urteil: %s — die Änderung %s." % (wort, NEUERUNGEN_SATZ[wort]),
                  "Zitat: " + zitat]
        if fundstellen:
            zeilen.append("Fundstellen: " + fundstellen)
        ergebnis.append(_vorschlag("neuerungen", "neuerungen:" + kennung,
                                   "%s %s, Zeile %s: Änderung %s" % (werkzeug, version, zeile,
                                                                    NEUERUNGEN_SATZ[wort]),
                                   zeilen, lauf_datum))
    return ergebnis


def _newsfeed_ideen(daten):
    """Die Ideen-Meldungen: aus dem Renderer (`ideen_neu`) oder der geprueften Antwort.

    `ideen_neu` setzt `render_textbericht` (nur gueltige Quelle und tragender Bezug);
    die Schreiber-Antwort ist die zweite, gleich gepruefte Form (Tests und Aufrufe
    ohne Renderer, siehe W12-Abnahme). Genau eine der beiden Quellen wird gelesen.
    """
    if "ideen_neu" in daten:
        return daten["ideen_neu"]
    antwort = daten.get("antwort")
    if antwort is None:
        return []
    if not isinstance(antwort, dict) or not isinstance(antwort.get("meldungen"), list):
        raise WorkerFehler("Ideen-Vorschlaege: newsfeed-Antwort ohne meldungen")
    liste = daten.get("kandidaten")
    if not isinstance(liste, list):
        raise WorkerFehler("Ideen-Vorschlaege: newsfeed-Kandidatenliste fehlt")
    kandidaten = {k["id"]: k for k in liste if isinstance(k, dict) and "id" in k}
    ergebnis = []
    for meldung in antwort["meldungen"]:
        if not isinstance(meldung, dict) or meldung.get("block") != "idee":
            continue
        kandidat = kandidaten.get(meldung.get("id"))
        if kandidat is None:
            raise WorkerFehler("Ideen-Vorschlaege: Idee zu unbekannter Kandidaten-Kennung %r"
                               % (meldung.get("id"),))
        if not isinstance(kandidat.get("url"), str):
            raise WorkerFehler("Ideen-Vorschlaege: Idee ohne Kandidaten-URL")
        ergebnis.append({"id": meldung["id"], "headline": meldung.get("headline"),
                         "zusammenfassung": meldung.get("zusammenfassung"),
                         "bezug": meldung.get("bezug"), "url": kandidat["url"]})
    return ergebnis


def _newsfeed(daten, lauf_datum):
    """E12: `bezug` bleibt Pflichtfeld (Text), darf aber leer sein; dann keine Bezugszeile.

    main erlaubt newsfeed-Ideen ohne tragenden Bezug (Block `idee`). Ein leerer oder
    nur aus Leerraum bestehender Bezug ergibt keine Zeile `Bezug: ...`; der Schluessel
    haengt allein an der URL. `headline` und `zusammenfassung` bleiben Pflicht, ein
    Nicht-Text als `bezug` endet laut.
    """
    ergebnis, gesehen = [], set()
    for eintrag in _newsfeed_ideen(daten):
        if not isinstance(eintrag, dict):
            raise WorkerFehler("Ideen-Vorschlaege: newsfeed-Idee ist kein Objekt")
        for feld in ("headline", "zusammenfassung"):
            if not isinstance(eintrag.get(feld), str) or not eintrag[feld].strip():
                raise WorkerFehler("Ideen-Vorschlaege: newsfeed-Idee ohne %s" % feld)
        bezug = eintrag.get("bezug")
        if not isinstance(bezug, str):
            raise WorkerFehler("Ideen-Vorschlaege: newsfeed-Idee ohne bezug als Text")
        schluessel = "newsfeed:" + url_schluessel(eintrag["url"])
        if schluessel in gesehen:
            continue                       # derselbe Artikel aus zwei Feeds: ein Vorschlag
        gesehen.add(schluessel)
        zeilen = [_fremdtext(eintrag["zusammenfassung"])]
        if bezug.strip():
            zeilen.append("Bezug: " + _fremdtext(bezug))
        zeilen.append("Quelle: " + _url_zitat(eintrag["url"]))
        ergebnis.append(_vorschlag("newsfeed", schluessel, _fremdtext(eintrag["headline"]),
                                   zeilen, lauf_datum))
    return ergebnis


EXTRAKTOREN = {"pakete": _pakete, "deadcode": _deadcode, "neuerungen": _neuerungen,
               "newsfeed": _newsfeed}
# Nur diese vier Routinen schlagen vor; alle anderen Routinen liefern leer
# (Aktionen zu bestehenden Tickets und Befunde stehen schon als Faelle auf der Tafel).
VORSCHLAGS_ROUTINEN = tuple(EXTRAKTOREN)


def ideen_sammeln(routine, daten, heute):
    """Vorschlaege einer Routine als Liste (rein: kein Netz, keine Ablage).

    Jeder Eintrag traegt schluessel/routine/titel/text/lauf_datum. Sortiert nach
    Routine und Schluessel, damit zwei Laeufe dieselbe Reihenfolge liefern.
    """
    extraktor = EXTRAKTOREN.get(routine)
    if extraktor is None:
        return []
    lauf_datum = _lauf_datum(heute)
    return sorted(extraktor(daten, lauf_datum), key=lambda v: (v["routine"], v["schluessel"]))


def neue_vorschlaege(vorschlaege):
    """Die Vorschlaege, deren Schluessel in KEINEM Zustand bekannt ist."""
    bekannt = {v["schluessel"] for status in ablage.STATUS for v in ablage.vorschlaege_lesen(status)}
    return [v for v in vorschlaege if v["schluessel"] not in bekannt]


# --------------------------------------------------------------------------- #
# Annehmen / Ablehnen
# --------------------------------------------------------------------------- #
def _marker(schluessel):
    if any(zeichen in schluessel for zeichen in ("<", ">", "\n", "\r")):
        raise WorkerFehler("Ideen-Vorschlag: Schluessel enthaelt Kommentar-Zeichen: %r" % schluessel)
    return "<!-- worker-idee: %s -->" % schluessel


def _sperrpfad():
    return str(Path(ablage_zustand.pfad("worker.sqlite")).with_name("ideen-annahme.sperre"))


def _dateisperre(pfad, *, timeout):
    """Betriebssystem-Sperre ohne Warten; belegt = lauter Fehler, kein Ersatzweg.

    `filelock` wird erst hier geladen (W12-Plan): die uebrigen Worker-Wege brauchen
    das Paket nicht. Fehlt es, endet der Befehl laut mit dem Installations-Hinweis.
    Die Sperre endet mit dem Prozess (kein Zeitwert, keine Stoppuhr).
    """
    try:
        import filelock
    except ModuleNotFoundError as exc:
        raise WorkerFehler("Annehmen: Paket filelock fehlt; python -m pip install -r "
                           "requirements-worker.txt") from exc
    return _Sperre(filelock, filelock.FileLock(pfad, timeout=timeout,
                                               thread_local=False, is_singleton=False))


class _Sperre:
    """Duenne Huelle: filelock.Timeout wird zur lauten Worker-Meldung."""

    def __init__(self, modul, lock):
        self._modul, self._lock = modul, lock

    def __enter__(self):
        try:
            self._lock.__enter__()
        except self._modul.Timeout as exc:
            raise WorkerFehler("Eine andere Annahme läuft; nichts angelegt.") from exc
        return self._lock

    def __exit__(self, *args):
        return self._lock.__exit__(*args)


def _gh_json(gh, *args):
    """Ein lesender gh-Aufruf, dessen JSON-Liste; jeder Ausfall endet laut."""
    try:
        antwort = gh(*args)
    except SystemExit as exc:
        raise WorkerFehler("Annehmen: gh %s fehlgeschlagen (%s); nichts angelegt."
                           % (" ".join(args[:2]), exc.code)) from exc
    except OSError as exc:
        raise WorkerFehler("Annehmen: gh %s nicht startbar (%s); nichts angelegt."
                           % (" ".join(args[:2]), exc)) from exc
    try:
        daten = json.loads(antwort or "")
    except ValueError as exc:
        raise WorkerFehler("Annehmen: gh %s lieferte kein JSON; nichts angelegt."
                           % " ".join(args[:2])) from exc
    if not isinstance(daten, list):
        raise WorkerFehler("Annehmen: gh %s lieferte keine Liste; nichts angelegt."
                           % " ".join(args[:2]))
    return daten


def _marker_index(gh):
    """(bekannte Schluessel -> Ticket-Nummer, Zahl der Unter-Tickets).

    Zwei Quellen, beide Pflicht (W12 E-C): (a) alle Unter-Tickets von #2618 in allen
    Zustaenden, (b) die Marker-Suche ueber alle Tickets und Zustaende (deckt
    umgewidmete Tickets, deren Bindung geloest ist). Faellt eine Quelle aus oder
    trifft die Suche das Limit, bricht der Befehl laut ab.
    """
    from welle_merge import TICKET_REPO     # ausdruecklich, nie aus dem Arbeitsordner
    kinder = _gh_json(gh, "api", "repos/%s/issues/%d/sub_issues?per_page=100"
                      % (TICKET_REPO, SAMMEL_TICKET))
    suche = _gh_json(gh, "issue", "list", "--state", "all", "--search", '"worker-idee" in:body',
                     "--limit", str(SUCHE_LIMIT), "--json", "number,body,state")
    if len(suche) >= SUCHE_LIMIT:
        raise WorkerFehler("Annehmen: Marker-Suche trifft das Limit %d; nichts angelegt."
                           % SUCHE_LIMIT)
    index = {}
    for ticket in [*kinder, *suche]:
        if not isinstance(ticket, dict) or not isinstance(ticket.get("number"), int):
            raise WorkerFehler("Annehmen: gh lieferte ein Ticket ohne Nummer; nichts angelegt.")
        body = str(ticket.get("body") or "")
        for schluessel in MARKER_RE.findall(body):
            if _marker(schluessel) in body:
                index.setdefault(schluessel, ticket["number"])
    return index, len(kinder)


def _ticket_text(vorschlag, heute):
    herkunft = ("Herkunft: Routine %s, Lauf %s. Vorschlag eines Workers, von Hans angenommen am %s."
                % (vorschlag["routine"], vorschlag["lauf_datum"], heute))
    ist_stand = ("Ist-Stand: Der Vorschlag stammt aus dem Lauf vom %s; der vollständige Bericht "
                 "liegt in der lokalen Worker-Ablage." % vorschlag["lauf_datum"])
    return "\n\n".join([herkunft, "Kerninhalt: " + vorschlag["text"], ist_stand,
                        _marker(vorschlag["schluessel"])])


def _nummer_aus_url(antwort):
    m = re.search(r"/issues/(\d+)\s*$", antwort or "")
    return int(m.group(1)) if m else None


def _annehmen_unter_sperre(ids, gh, ausgabe):
    bekannt = {v["id"]: v for status in ("offen", "in_annahme")
               for v in ablage.vorschlaege_lesen(status)}
    for id in ids:
        vorschlag = bekannt.get(id)
        if vorschlag is None:
            raise WorkerFehler("Annehmen: Vorschlag %d ist nicht offen; nichts angelegt." % id)
        if vorschlag["status"] == "offen":
            ablage.vorschlag_entscheiden(id, "in_annahme")
        # schon `in_annahme`: der Vorgaenger ist tot (Sperre und Prozess enden
        # zusammen), der Aufruf macht ohne Zusatzschalter weiter (W12 E-C).
    index, unter_tickets = _marker_index(gh)
    heute = datetime.date.today().isoformat()
    aktuell = {v["id"]: v for v in ablage.vorschlaege_lesen("in_annahme")}
    for id in ids:
        vorschlag = aktuell.get(id)
        if vorschlag is None:
            raise WorkerFehler("Annehmen: Vorschlag %d ist nicht mehr in Annahme; nichts angelegt." % id)
        nummer = index.get(vorschlag["schluessel"])
        if nummer is not None:
            ablage.vorschlag_entscheiden(id, "angenommen", ticket_nr=nummer)
            ausgabe("Vorschlag %d existiert schon als #%d; nichts angelegt." % (id, nummer))
            continue
        if unter_tickets >= UNTER_TICKETS_MAX:
            raise WorkerFehler("Annehmen: #%d traegt schon %d Unter-Tickets (GitHub-Grenze %d); "
                               "nichts angelegt, Vorschlag %d bleibt auf in_annahme."
                               % (SAMMEL_TICKET, unter_tickets, UNTER_TICKETS_MAX, id))
        try:
            antwort = gh("issue", "create", "--parent", str(SAMMEL_TICKET),
                         "--label", MARKEN[0], "--label", MARKEN[1],
                         "--title", vorschlag["titel"], "--body", _ticket_text(vorschlag, heute))
        except SystemExit as exc:
            raise WorkerFehler("Annehmen: gh issue create fehlgeschlagen (%s); auf GitHub "
                               "nachsehen, ob ein Ticket entstand. Vorschlag %d bleibt auf "
                               "in_annahme." % (exc.code, id)) from exc
        except OSError as exc:
            raise WorkerFehler("Annehmen: gh issue create nicht startbar (%s); auf GitHub "
                               "nachsehen, ob ein Ticket entstand. Vorschlag %d bleibt auf "
                               "in_annahme." % (exc, id)) from exc
        nummer = _nummer_aus_url(antwort)
        if nummer is None:
            raise WorkerFehler("Annehmen: gh issue create nannte keine lesbare Ticket-URL (%r); "
                               "auf GitHub nachsehen. Vorschlag %d bleibt auf in_annahme."
                               % (" ".join(str(antwort or "").split())[:120], id))
        ablage.vorschlag_entscheiden(id, "angenommen", ticket_nr=nummer)
        index[vorschlag["schluessel"]] = nummer
        unter_tickets += 1
        ausgabe("Vorschlag %d angenommen als #%d. Sammel-Ticket trägt jetzt %d von %d."
                % (id, nummer, unter_tickets, UNTER_TICKETS_MAX))


def _als_nummern(ids):
    ergebnis = []
    for wert in ids:
        try:
            nummer = int(wert)
        except (TypeError, ValueError) as exc:
            raise WorkerFehler("Annehmen: keine Vorschlags-Nummer: %r" % (wert,)) from exc
        if nummer <= 0:
            raise WorkerFehler("Annehmen: keine Vorschlags-Nummer: %r" % (wert,))
        ergebnis.append(nummer)
    if not ergebnis:
        raise WorkerFehler("Annehmen: keine Vorschlags-Nummer angegeben")
    return ergebnis


def annehmen(ids, *, gh=None, sperre=None, ausgabe=print):
    """Vorschlaege annehmen: Sperre, Status, voller Marker, dann erst anlegen.

    `gh` und `sperre` sind die Naht fuer Tests; ohne Angabe gelten
    `ticket_sitzung._gh` und die Betriebssystem-Sperre neben `worker.sqlite`.
    """
    ids = _als_nummern(ids)
    if gh is None:
        import ticket_sitzung
        gh = ticket_sitzung._gh
    sperre = _dateisperre if sperre is None else sperre
    pfad = _sperrpfad()
    Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    with sperre(pfad, timeout=0):
        _annehmen_unter_sperre(ids, gh, ausgabe)


def ablehnen(ids):
    """Vorschlaege ablehnen (nur `offen` -> `abgelehnt`); Rueckgabe = Zeilen fuer die Ausgabe."""
    zeilen = []
    for id in _als_nummern(ids):
        ablage.vorschlag_entscheiden(id, "abgelehnt")
        zeilen.append("Vorschlag %d abgelehnt · kommt bei denselben Daten nicht wieder, "
                      "solange die Ablage besteht." % id)
    return zeilen
