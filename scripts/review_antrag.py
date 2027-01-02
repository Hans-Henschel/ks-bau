#!/usr/bin/env python3
"""Antragsweg zum Review-Bot (SYS-REVIEWBOT-01 B3, E1): Formprüfung, `einreichen`, `offen`.

Bauplan S2 (Antrag), S3 (Bot-Entscheid), S5 (Ordner). Nur Stdlib: `review_lage.py` läuft unter dem
Konto `ks-review` und importiert diese Datei aus demselben Ordner (B4 installiert beide nebeneinander).
"""
import argparse
import hashlib
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

WURZEL_ENV = "KS_FREIGABE_WURZEL"
# Quelle: Bauplan S5; Übersteuerung nur über WURZEL_ENV (Tests), kein anderer Ersatzort.
WURZEL_STANDARD = r"C:\ProgramData\KS-Freigabe"
# Quelle: scripts/absender_vormerkung.py HERZSCHLAG_REPO (Repository des Herzschlag-Workflows).
REPO = "Hans-Henschel/kalter-stern"
LABEL = "antrag-an-bot"
ANTRAG_KOPF = "## Antrag an Review-Bot"
ENTSCHEID_KOPF = "## Bot-Entscheid"
# Wert 100 · Quelle: gh-Vorgabe wäre 30 (zu knapp), erwartet sind wenige offene Antrags-Tickets (⚠ BAUCH)
# · Folge: ein 101. Ticket mit Label bliebe unsichtbar (das Label wird nie entfernt; erst das Schließen des Tickets nimmt es aus der Abfrage).
ISSUE_LIMIT = 100
# Wert 100 · Quelle: Messung 2027-01-02 mit gh 2.95.0: issue list liefert höchstens 100 Kommentare,
# issue view alle (118 bei Ticket 4984) · Folge: ab 100 Kommentaren eine zusätzliche Abfrage je Ticket.
KOMMENTAR_SEITE = 100

ARTEN = ("zielkarte", "admin")
KLASSEN_FREIGEBBAR = ("system", "paket", "firewall", "dienst", "aufgabe", "sonst")
# Quelle: Bauplan S2 (gesperrte Klassen, E5b/E5c); die Datei sperrliste.json gehört B4.
KLASSEN_GESPERRT = ("datei-rechte", "konten-rechte", "zugangsdaten", "loeschen", "nachricht", "schutz",
                    "freigabe-dienst")

ANTRAG_FELDER = ("Art", "Antrag-Id", "Gegenstand", "Karte", "Klasse", "Skript", "Abhaengigkeiten", "Hash",
                 "Begründung", "Rückgängig")
ENTSCHEID_FELDER = ("Antrag-Id", "Urteil", "Grund", "Begründung", "Rückgängig", "Beleg-Datei", "Hash",
                    "Abhaengigkeiten", "Protokoll")

ID_RE = re.compile(r"(\d+)-[a-z0-9-]+")
HEX64_RE = re.compile(r"[0-9a-fA-F]{64}")
ABH_RE = re.compile(r"(\S+) sha256:([0-9a-fA-F]{64})")
KARTE_LINK_RE = re.compile(rf"https://github\.com/{re.escape(REPO)}/(?:issues|pull)/(\d+)(?:#issuecomment-(\d+))?",
                           re.IGNORECASE)  # Schema und Host sind nicht groß-/kleinschreibungsempfindlich
LOKALER_PFAD_RE = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/|~|\.\.?[\\/])")


class AntragFehler(Exception):
    def __init__(self, fehler):
        self.fehler = list(fehler)
        super().__init__("; ".join(self.fehler))


class GhFehler(RuntimeError):
    pass


def wurzel() -> Path:
    wert = os.environ.get(WURZEL_ENV)
    return Path(wert) if wert else Path(WURZEL_STANDARD)


def gh_lauf(args, eingabe=None) -> str:
    """Einzige Naht zu GitHub; Tests ersetzen sie. Eingabe und Ausgabe als UTF-8-Bytes (kein CRLF-Umbau)."""
    gh = shutil.which("gh")
    if gh is None:
        raise GhFehler("gh nicht gefunden")
    # Kein Timeout: gh-Abfragen sind kurz, ein belegter Schaden durch Hänger fehlt (Kern „Keine stillen Limits“).
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    p = subprocess.run([gh, *args], check=False, input=None if eingabe is None else eingabe.encode("utf-8"),
                       capture_output=True, **kw)
    if p.returncode != 0:
        raise GhFehler(f"gh {' '.join(args[:2])} Exit {p.returncode}: "
                       f"{p.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return p.stdout.decode("utf-8")


# ---------------------------------------------------------------- Parser und Formprüfung

def kopf_parsen(text, kopf, namen):
    """Felder eines Kommentars mit erster Zeile `kopf`; sonst None. Doppelte Felder landen in `_doppelt`."""
    # Eine Quelle der Markenform: absender_vormerkung (Abtrennen und Erzeugen).
    text = importlib.import_module("absender_vormerkung").marke_abtrennen(text.replace("\r\n", "\n").replace("\r", "\n"))[0]
    zeilen = text.split("\n")
    if zeilen[0].strip() != kopf:
        return None
    felder, doppelt, letztes = {}, [], None
    for zeile in zeilen[1:]:
        name, sep, wert = zeile.partition(":")
        if sep and name in namen:
            if name in felder:
                doppelt.append(name)
                letztes = None
            else:
                felder[name] = wert.strip()
                letztes = name
        elif letztes is not None and zeile.strip():
            felder[letztes] += "\n" + zeile.strip()
    if doppelt:
        felder["_doppelt"] = doppelt
    return felder


def antrag_parsen(text):
    return kopf_parsen(text, ANTRAG_KOPF, ANTRAG_FELDER)


def entscheid_parsen(text):
    return kopf_parsen(text, ENTSCHEID_KOPF, ENTSCHEID_FELDER)


DATEINAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
_RESERVIERT_RE = re.compile(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])")


def dateiname_fehler(name):
    """Router-Entscheid 5k: nur schlichte Dateinamen (Positivliste). None = in Ordnung."""
    if DATEINAME_RE.fullmatch(name) is None:
        return "nicht aus [A-Za-z0-9._-], höchstens 100 Zeichen, erstes Zeichen Buchstabe/Ziffer"
    if ".." in name or name.endswith("."):
        return "enthält `..` oder endet auf Punkt"
    if _RESERVIERT_RE.fullmatch(name.split(".")[0]):
        return "reservierter Windows-Gerätename"
    return None


def abhaengigkeiten_parsen(wert):
    """`keine` oder `<Datei> sha256:<Hex>; …` → ([(Datei, hex_klein)], [Fehler])."""
    if wert == "keine":
        return [], []
    liste, fehler = [], []
    for teil in (t.strip() for t in wert.split(";")):
        m = ABH_RE.fullmatch(teil)
        if m is None:
            fehler.append(f"Abhaengigkeiten: „{teil}“ ist nicht `<Datei> sha256:<64 Hex>`")
        elif dateiname_fehler(m.group(1)) or m.group(1).lower() == "skript.ps1":
            fehler.append(f"Abhaengigkeiten: Dateiname „{m.group(1)}“ ungültig "
                          f"({dateiname_fehler(m.group(1)) or 'gleich dem Skript'})")
        else:
            liste.append((m.group(1), m.group(2).lower()))
    return liste, fehler


def formpruefung(felder, ticket=None):
    """Fehlerliste zu den Antrag-Feldern (S2); leer = formgerecht. `ticket`: Nummer des Ticket-Kommentars."""
    f = [f"Feld doppelt: {n}" for n in felder.get("_doppelt", ())]
    art = felder.get("Art")
    if art not in ARTEN:
        f.append("Art fehlt oder ist nicht zielkarte|admin")
    aid = felder.get("Antrag-Id")
    if not aid:
        f.append("Antrag-Id fehlt")
    else:
        m = ID_RE.fullmatch(aid)
        if m is None:
            f.append("Antrag-Id passt nicht zum Muster <ticket>-<kennung> mit Kennung [a-z0-9-]+")
        elif ticket is not None and int(m.group(1)) != ticket:
            f.append(f"Antrag-Id: Ticket-Nummer {m.group(1)} passt nicht zu Ticket {ticket}")
    if not felder.get("Gegenstand"):
        f.append("Gegenstand fehlt")
    if art == "zielkarte":
        karte = felder.get("Karte")
        if not karte:
            f.append("Karte fehlt (Kommentar-Link oder Ticket-Text)")
        elif LOKALER_PFAD_RE.match(karte):
            f.append("Karte: lokaler Pfad nicht erlaubt, das Bot-Konto liest nur über GitHub")
        elif karte.lower().startswith("http") and KARTE_LINK_RE.fullmatch(karte) is None:
            f.append(f"Karte: Link nicht aus {REPO}")
    elif art == "admin":
        _admin_pruefen(felder, aid, f)
    return f


def _admin_pruefen(felder, aid, f):
    klasse = felder.get("Klasse")
    if klasse not in KLASSEN_FREIGEBBAR + KLASSEN_GESPERRT:
        f.append("Klasse fehlt oder unbekannt")
    skript = felder.get("Skript")
    if not skript:
        f.append("Skript fehlt")
    else:
        ordner = re.escape(aid) if aid and ID_RE.fullmatch(aid) else r"[^\\/]+"
        if re.fullmatch(rf"eingang[\\/]{ordner}[\\/]skript\.ps1", skript) is None:
            f.append("Skript: nur eingang\\<antrag-id>\\skript.ps1 (nur .ps1)")
    if not felder.get("Abhaengigkeiten"):
        f.append("Abhaengigkeiten fehlt (`keine` oder Liste)")
    else:
        f.extend(abhaengigkeiten_parsen(felder["Abhaengigkeiten"])[1])
    if not felder.get("Hash") or HEX64_RE.fullmatch(felder["Hash"]) is None:
        f.append("Hash fehlt oder ist kein SHA-256 (64 Hex)")
    for pflicht in ("Begründung", "Rückgängig"):
        if not felder.get(pflicht):
            f.append(f"{pflicht} fehlt")


# ---------------------------------------------------------------- einreichen

def antrag_text(felder):
    return ANTRAG_KOPF + "\n" + "\n".join(f"{n}: {felder[n]}" for n in ANTRAG_FELDER if n in felder)


def einreichen(*, ticket, art, kennung, gegenstand, karte=None, klasse=None, skript=None, abhaengigkeiten=(),
               begruendung=None, rueckgaengig=None, wurzel_pfad=None):
    """Formprüfung lokal vor jedem Netz-Aufruf, eigener Hash, Eingang anlegen, Label setzen, Kommentar posten."""
    # Auf der Sitzungsseite gebraucht; das gemeinsame Markenmodul liegt auch unter `bot\`.
    mit_sitzungsmarke = importlib.import_module("absender_vormerkung").mit_sitzungsmarke

    w = Path(wurzel_pfad) if wurzel_pfad else wurzel()
    aid = f"{ticket}-{kennung}"
    felder = {"Art": art, "Antrag-Id": aid, "Gegenstand": gegenstand}
    dateien = {}  # Zielname -> Bytes
    fehler = []
    if art == "zielkarte":
        felder["Karte"] = karte
    elif art == "admin":
        felder["Klasse"] = klasse
        if skript is not None:
            quelle = Path(skript)
            if quelle.suffix.lower() != ".ps1":
                fehler.append("Skript: nur .ps1")
            else:
                try:
                    daten = quelle.read_bytes()
                except OSError as e:
                    fehler.append(f"Skript nicht lesbar: {e}")
                else:
                    dateien["skript.ps1"] = daten
                    felder["Skript"] = f"eingang\\{aid}\\skript.ps1"
                    felder["Hash"] = hashlib.sha256(daten).hexdigest()
        abh = []
        for pfad in abhaengigkeiten:
            try:
                daten = Path(pfad).read_bytes()
            except OSError as e:
                fehler.append(f"Abhängigkeit nicht lesbar: {e}")
                continue
            name = Path(pfad).name
            grund = dateiname_fehler(name)
            if grund:
                fehler.append(f"Abhängigkeit „{name}“: Dateiname ungültig ({grund})")
                continue
            if name.lower() in {n.lower() for n in dateien}:
                fehler.append(f"Abhängigkeit doppelt oder gleich dem Skript: {name}")
                continue
            dateien[name] = daten
            abh.append(f"{name} sha256:{hashlib.sha256(daten).hexdigest()}")
        felder["Abhaengigkeiten"] = "; ".join(abh) if abh else "keine"
        felder["Begründung"] = begruendung
        felder["Rückgängig"] = rueckgaengig
    felder = {k: v for k, v in felder.items() if v}
    fehler += formpruefung(felder, ticket)
    ordner = w / "eingang" / aid
    if not fehler and ordner.exists():
        fehler.append(f"Eingang existiert schon: {ordner} (kein Überschreiben)")
    if fehler:
        raise AntragFehler(fehler)
    ordner.mkdir(parents=True, exist_ok=False)
    try:
        for name, daten in dateien.items():
            (ordner / name).write_bytes(daten)
        antwort = gh_lauf(["issue", "comment", str(ticket), "--repo", REPO, "--body-file", "-"],
                          eingabe=mit_sitzungsmarke(antrag_text(felder)))
    except BaseException:
        shutil.rmtree(ordner, ignore_errors=True)  # nur der eben selbst angelegte Ordner
        raise
    url = antwort.strip().splitlines()[-1] if antwort.strip() else ""
    try:  # Label erst nach dem Kommentar (Router-Entscheid 5i): der Bot entfernt es nie
        gh_lauf(["issue", "edit", str(ticket), "--repo", REPO, "--add-label", LABEL])
    except GhFehler as e:  # Der Kommentar steht schon: Eingang bleibt, der Fehler nennt den Rest laut
        raise GhFehler(f"Antrag {aid} gepostet ({url}), aber Label {LABEL} fehlt: {e}") from e
    return {"antrag_id": aid, "url": url}


# ---------------------------------------------------------------- offen

def beleg_vorhanden(antrag_id):
    """Maßgeblich für `freigegeben`: die Beleg-Datei (`abnahmen/<id>.json` oder `freigaben/<id>.json`) liegt da, oder
    der Wrapper hat die Freigabe nach `verbraucht/<id>.json` verschoben (ausgeführt oder endgültig abgelehnt; dort legt
    nur SYSTEM Dateien an). `<id>.abgelehnt.*.json` und `<id>.ergebnis.json` zählen nicht."""
    w = wurzel()
    return any((w / ordner / f"{antrag_id}.json").is_file() for ordner in ("abnahmen", "freigaben", "verbraucht"))


def entscheid_datei(antrag_id, w=None):
    """S5: Spur des Bots `stempel\\entscheide\\<antrag-id>.json` (nur das Bot-Konto schreibt dort)."""
    return (w or wurzel()) / "stempel" / "entscheide" / f"{antrag_id}.json"


def erledigt(antrag_id):
    """Erledigt = Spur des Bots im geschützten Ordner (nie ein Kommentar allein); bei `freigegeben` zusätzlich
    die Beleg-Datei. Unlesbar, fremde Id oder unbekanntes Urteil heißt: nicht erledigt."""
    try:
        spur = json.loads(entscheid_datei(antrag_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(spur, dict) or spur.get("antrag_id") != antrag_id:
        return False
    if spur.get("urteil") == "freigegeben":
        return beleg_vorhanden(antrag_id)
    return spur.get("urteil") in ("liegen-gelassen", "form-rueckweisung")


def offene_antraege():
    """Anträge ohne Spur des Bots zur selben Antrag-Id (`erledigt`); eine Sammel-Abfrage (Issues mit Label samt
    Kommentaren), ab KOMMENTAR_SEITE Kommentaren je Ticket eine vollständige Einzel-Abfrage.
    Ein `## Bot-Entscheid`-Kommentar allein zählt nie; ein `freigegeben` wirkt erst mit Beleg-Datei.

    Jeder Eintrag: ticket, antrag_id (bei fehlender/ungültiger Id abgeleitet `<ticket>-kommentar-<nr>`),
    felder, text, kommentar_url.
    """
    roh = gh_lauf(["issue", "list", "--repo", REPO, "--label", LABEL, "--state", "open",
                   "--limit", str(ISSUE_LIMIT), "--json", "number,comments"])
    try:
        offen = []
        for issue in json.loads(roh):
            nr, comments = int(issue["number"]), issue["comments"]
            if len(comments) >= KOMMENTAR_SEITE:
                antwort = gh_lauf(["issue", "view", str(nr), "--repo", REPO, "--json", "comments"])
                comments = json.loads(antwort)["comments"]
            offen += _offen_im_issue(nr, comments)
    except (ValueError, KeyError, TypeError) as e:
        raise GhFehler(f"Antwort von gh unlesbar: {e}") from e
    return offen


def _offen_im_issue(ticket, kommentare):
    antraege = []
    for kommentar in kommentare:
        text, url = kommentar["body"], kommentar["url"]
        if entscheid_parsen(text) is not None:
            continue
        felder = antrag_parsen(text)
        if felder is None:
            continue
        aid = felder.get("Antrag-Id", "")
        m = ID_RE.fullmatch(aid)
        if m is None or int(m.group(1)) != ticket:
            nr = re.search(r"issuecomment-(\d+)\Z", url)
            if nr is None:
                raise GhFehler(f"Kommentar-Link ohne Nummer: {url}")
            aid = f"{ticket}-kommentar-{nr.group(1)}"
        antraege.append({"ticket": ticket, "antrag_id": aid, "felder": felder, "text": text, "kommentar_url": url})
    return [a for a in antraege if not erledigt(a["antrag_id"])]


# ---------------------------------------------------------------- Befehlszeile

def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Antragsweg zum Review-Bot (SYS-REVIEWBOT-01 B3)")
    sub = parser.add_subparsers(dest="befehl", required=True)
    e = sub.add_parser("einreichen", help="Antrag prüfen, Skript in eingang\\ ablegen, Kommentar posten")
    e.add_argument("--ticket", type=int, required=True)
    e.add_argument("--art", choices=ARTEN, required=True)
    e.add_argument("--kennung", required=True, help="[a-z0-9-]+, ergibt die Antrag-Id <ticket>-<kennung>")
    e.add_argument("--gegenstand", required=True)
    e.add_argument("--karte", help="zielkarte: Kommentar-Link oder Ticket-Text (kein lokaler Pfad)")
    e.add_argument("--klasse", help="admin: " + "|".join(KLASSEN_FREIGEBBAR + KLASSEN_GESPERRT))
    e.add_argument("--skript", help="admin: lokale .ps1-Datei")
    e.add_argument("--abhaengigkeit", action="append", default=[], help="admin: lokale Datei, wiederholbar")
    e.add_argument("--begruendung")
    e.add_argument("--rueckgaengig")
    sub.add_parser("offen", help="offene Anträge ohne Bot-Entscheid auflisten")
    args = parser.parse_args(argv)
    try:
        if args.befehl == "offen":
            offen = offene_antraege()
            for a in offen:
                print(f"{a['ticket']}\t{a['antrag_id']}\t{a['kommentar_url']}")
            if not offen:
                print("keine offenen Anträge")
            return 0
        ergebnis = einreichen(ticket=args.ticket, art=args.art, kennung=args.kennung, gegenstand=args.gegenstand,
                              karte=args.karte, klasse=args.klasse, skript=args.skript,
                              abhaengigkeiten=args.abhaengigkeit, begruendung=args.begruendung,
                              rueckgaengig=args.rueckgaengig)
        print(f"Antrag {ergebnis['antrag_id']} eingereicht: {ergebnis['url']}")
        return 0
    except AntragFehler as e:
        print("Antrag formwidrig, nichts eingereicht:", file=sys.stderr)
        for f in e.fehler:
            print(f"  - {f}", file=sys.stderr)
        return 2
    except GhFehler as e:
        print(f"gh-Fehler: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
