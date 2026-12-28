"""LEITUNG-NEU E0b: Bestand (extrahierte E0a-Einheiten) wiederholbar auswerten.

notwendigkeit: muss; Router-Auftrag #4729, Runde 3: deterministisch einordnen.
Keine Modelle, kein Live-Abruf, keine Texte in Ausgaben, keine Stoppuhr.
Werte/Muster + Quelle + Konsequenz (Vorschrift v1, vor A/B-Prüfung fixiert):
* Fenster [2026-12-02T23:00Z, 2026-12-16T23:00Z), UTC+1: E0a §2,
  14 Tage (Länge BAUCH); Abweichung/Falschdatum -> Fehler statt Wegfiltern.
* Drei Chat-JSONL + Kommentar-JSONL: E0a §2/§4a. Vor jedem Lesen SHA256
  aller vier Dateien; andere Pfade für E6 explizit per Argument. Kein Extraktor.
* Rohdaten-Vorgabe ohne `--extern`: Orts-Liste, `orte.zweck_ordner("mess", anlegen=False)` /
  `Mess_LEITUNG-NEU` / `vorher`; kein fester Pfad, fehlt der Ort -> `FEHLER:` und Exit 2.
* Nichtleer, nicht Sidechain, nicht an_hans=False: E0a §1.2; sonst kein Textzug.
* UUID gleich -> technische Kopie; ganzer Text nach Whitespace/casefold gleich
  bei gleichem Ticket und anderem Kanal -> Chat behalten (E0a §1.2).
  Reine Planer-Weiterleitung nur bei '#Originalticket meldet/berichtet:' oder
  '#Originalticket:' plus identischem GANZEM Originaltext abziehen. Keine
  Ähnlichkeits-Schwelle, kein Zeitabstand, keine Teiltext-/Themen-Zuordnung.
* 17 eingefrorene Kommentar-Dubletten: E0a §3 + Metadaten-CSV, nur bei
  an_hans_frage_oder_vorlage=ja UND dublette_im_chat=ja; Handbeleg importieren,
  keine Zeitnähe als semantischen Beweis ausgeben. E6 braucht neue Metadaten.
* Wirkung: Priorität exakte Wiederholung (innerhalb Ticket, ganzes Fenster),
  explizit alte Frage, Quittung, neue Frage/Vorlage, FERTIG/BLOCKER/ENTSCHEIDUNG,
  Endergebnis, laufende Arbeit, ZWISCHENSTAND, Auslöser, Rest. Quelle E0a §1.1,
  Eichung NUR A2/B2/T/T2 (10/10/20/20), nicht A/B. Alle Regex unten sind
  offen lesbare Wortvarianten dieser Kategorien; keine Längen-/Score-Grenzen.
* 'Meine/Deine Frage bleibt', 'weiter offen', 'Bitte von vorhin' -> Wiederholung
  nur ohne Neu-Signal (jetzt/neu/angepasst/dazu). Neue Vorlagen schlagen Marke
  ZWISCHENSTAND; interner Fortschritt schlägt 'fertig und committet'.
* Unmarkierter Rest bei sdk/Hans-Eingabe -> erbetene Antwort (PROXY! sdk ist
  kein Nachweis echter Hans-Eingabe); system/task-notification/From -> nichts.
  Fehlender/anderer Anlass -> nichts, als fehlende Grundlage gezählt. Der echte
  Prompt fehlt: Menge dieses Proxys wird gesondert ausgewiesen, nicht versteckt.
* A/B je 10 mit k=N//10, k//2+i*k (E0a §4); Vergleich Grenze 1 (Beispiel 2,
  BAUCH). Auswahlvalidierung gegen UUIDs; Handurteile NUR als Prüfmaßstab.
* Ausgabe nach bewiesenen Dubletten-Abzügen; unbewiesene Weiterleitungen bleiben
  enthalten. Kandidat = Planer/Manager mit fremder #Ticketnummer und Berichtwort
  FERTIG/BLOCKER/ENTSCHEIDUNG/meldet/berichtet. Menge ist KEINE Dublettenzahl.
"""
import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from scripts import orte
except ImportError:                     # Aufruf als `python scripts/zaehlweg_leitung.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts import orte

START = "2026-12-02T23:00:00Z"
ENDE = "2026-12-16T23:00:00Z"
BASIS_REL = "docs/vorhaben/bau-system/1839-sys-worker-01/messungen_LEITUNG-NEU"  # Vorgabewert


def basis():
    """Mess-Ordner im Papier-Ort (`KS_PAPIER_ROOT`, sonst Vorgabe der Wurzel-Kette), nie neben dieser Datei."""
    import wurzeln
    return Path(wurzeln.papier_basis(workspace_root=str(Path(__file__).resolve().parents[1]))) / BASIS_REL

DATEIEN = ("zug_ende_texte_1839.jsonl", "zug_ende_texte_867.jsonl",
           "zug_ende_texte_ticketsitzungen.jsonl", "kommentare_an_hans.jsonl")
MARKE = re.compile(r"^\W*(FERTIG|BLOCKER|ENTSCHEIDUNG|ZWISCHENSTAND)\s*:", re.I)
ALT = re.compile(r"(?:(?:meine|deine|die|offene)\s+frage\s+bleibt|weiter offen|bitte von vorhin)", re.I)
NEU = re.compile(r"\b(jetzt|neu|angepasst|dazu)\b", re.I)
VORLAGE = re.compile(
    r"\?|\bsoll(?:en)?\s+(?:ich|wir)\b|\bbitte\s+(?:schreib|sag|antwort|entscheide)|"
    r"\b(?:braucht|brauche|brauchen)\b.*\b(?:dir|dich|dein)|"
    r"\b(?:vorlage|ziel-karten-vorschlag|offene fragen)\b|"
    r"\b(?:entscheidungen?|abnahme)\s+(?:bei dir|von dir)|"
    r"\b(?:auf dein wort|nur du entscheiden|du dir eine variante)", re.I | re.S)
ERGEBNIS = re.compile(
    r"\b(?:ist|sind)\s+(?:jetzt\s+)?(?:geschlossen|gelandet|freigegeben|umzugsbereit)|"
    r"\b(?:recherche|ergebnis)\s+ist\s+fertig|\bis merged into main\b", re.I)
ARBEIT = re.compile(
    r"\b(?:läuft|laufen|arbeitet|arbeiten|sucht gerade|suche gerade|kläre gerade|"
    r"schließe jetzt|baut|behebt|entwirft|danach folgt|danach wird|danach schließe)\b", re.I)
BOILERPLATE = re.compile(r"wenn du nichts sagst[^\n]*", re.I)


def normal(text):
    return " ".join(text.casefold().split())


def zeit(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def lese_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def pruefe_hashes(manifest, extern):
    checked = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        # Relokation nur des explizit gewählten Datenordners, nicht beliebige Pfade.
        path = extern / Path(name.replace("\\", "/")).name
        if path.name in checked:
            raise ValueError("Doppelter SHA256-Dateiname")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"SHA256-Abweichung: {path.name}")
        checked.add(path.name)
    return checked


def pruefe_einheit(row, start, ende):
    stamp = zeit(row["ts_utc"])
    if not start <= stamp < ende:
        raise ValueError("Einheit außerhalb Fenster")
    tag = stamp.astimezone(timezone(timedelta(hours=1))).date().isoformat()
    if row.get("tag", tag) != tag:
        raise ValueError("Falsches Ortsdatum")
    if not row.get("uuid") or not str(row.get("ticket", "")).isdigit():
        raise ValueError("UUID/Ticket fehlt")


def einordnen(row, wiederholung=False):
    text = row["text"]
    if wiederholung:
        return True, "wiederholung_wortgleich"
    if ALT.search(text) and not NEU.search(text):
        return True, "wiederholung_explizit"
    if "eigener kommentar, herzschlag-quittung" in text.casefold():
        return True, "quittung"
    clean = BOILERPLATE.sub("", text)
    if VORLAGE.search(clean):
        return False, "frage_vorlage"
    match = MARKE.match(text)
    marke = match.group(1).upper() if match else row.get("marke", "")
    if marke in ("FERTIG", "BLOCKER", "ENTSCHEIDUNG"):
        return False, "marke_handlung"
    if ERGEBNIS.search(clean):
        return False, "endergebnis"
    if ARBEIT.search(clean):
        return True, "arbeit_laeuft"
    if marke == "ZWISCHENSTAND":
        return True, "zwischenstand"
    src = row.get("prompt_src", "")
    if src in ("sdk", "hans"):
        return False, "antwort_proxy"
    if src in ("system", "task-notification", "From:"):
        return True, "fremd_oder_helfer"
    return True, "anlass_fehlt"


def entdoppeln(rows):
    # Erst Ticket-Originale, dann Planer, dann Kommentare; keine Textausgabe.
    ordered = sorted(rows, key=lambda r: (r.get("kanal") == "kommentar",
                     r.get("rolle") in ("planer", "manager"), r["ts_utc"], r["uuid"]))
    kept, uuids, channels, originals = [], set(), defaultdict(set), defaultdict(set)
    removed = Counter()
    for row in ordered:
        if not row["text"].strip() or row.get("isSidechain") or row.get("an_hans") is False:
            continue
        ticket, text = str(row["ticket"]), normal(row["text"])
        channel = row.get("kanal", "chat")
        duplicate = row["uuid"] in uuids
        if channels[ticket, text] - {channel}:
            duplicate = True
        if row.get("rolle") in ("planer", "manager"):
            forward = re.fullmatch(r"#(\d+)\s*(?:(?:meldet|berichtet)\s*)?:\s*(.+)", text)
            if forward and forward[2] in originals[forward[1]]:
                duplicate = True
        if duplicate:
            removed[ticket] += 1
            continue
        uuids.add(row["uuid"])
        channels[ticket, text].add(channel)
        originals[ticket].add(text)
        kept.append(row)
    return sorted(kept, key=lambda r: (r["ts_utc"], r["uuid"])), dict(removed)


def klassifizieren(rows):
    seen, out = defaultdict(set), []
    for row in sorted(rows, key=lambda r: (r["ts_utc"], r["uuid"])):
        ticket, text = str(row["ticket"]), normal(row["text"])
        nothing, reason = einordnen(row, text in seen[ticket])
        seen[ticket].add(text)
        out.append(dict(row, nichts=nothing, grund=reason))
    return out


def kandidat(row):
    return (row.get("rolle") in ("planer", "manager")
            and any(t != str(row["ticket"]) for t in re.findall(r"#(\d+)", row["text"]))
            and bool(re.search(r"\b(FERTIG|BLOCKER|ENTSCHEIDUNG|meldet|berichtet)\b", row["text"], re.I)))


def schreibe_tickets(path, rows, fundorte, doppelt, kommentare):
    grouped = defaultdict(list)
    for row in klassifizieren(rows):
        grouped[str(row["ticket"])].append(row)
    fields = ["ticket", "nachrichten_chat_brutto", "nachrichten_gesamt", "davon_aendert_nichts",
              "dubletten_abgezogen", "kommentar_dubletten_e0a", "weiterleitung_kandidaten_ungeklaert",
              "antwort_proxy", "anlass_fehlt", "rohdatei"]
    result = []
    for ticket in sorted(fundorte, key=int):
        values = grouped[ticket]
        result.append(dict(ticket=ticket,
            nachrichten_chat_brutto=sum(r.get("kanal", "chat") == "chat" for r in values) + doppelt.get(ticket, 0),
            nachrichten_gesamt=len(values), davon_aendert_nichts=sum(r["nichts"] for r in values),
            dubletten_abgezogen=doppelt.get(ticket, 0), kommentar_dubletten_e0a=kommentare.get(ticket, 0),
            weiterleitung_kandidaten_ungeklaert=sum(kandidat(r) for r in values),
            antwort_proxy=sum(r["grund"] == "antwort_proxy" for r in values),
            anlass_fehlt=sum(r["grund"] == "anlass_fehlt" for r in values),
            rohdatei=";".join(sorted(fundorte[ticket]))))
    schreibe_csv(path, fields, result)
    return result


def schreibe_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def stichproben(path, hand, rows):
    # Wichtig: Wirkung auf ALLEN Originalen, nicht Netto-Teilmenge; sonst würde
    # eine Dubletten-Entfernung die Einordnungs-Güte mit anderer Auswahl vermischen.
    classified = {r["uuid"]: r for r in klassifizieren(rows)}
    out = []
    for probe in ("A2", "B2", "T", "T2", "A", "B"):
        sample = [r for r in hand if r["stichprobe"] == probe]
        for h in sample:
            if h["uuid"] not in classified or str(classified[h["uuid"]]["ticket"]) != h["ticket"]:
                raise ValueError("Stichproben-Zuordnung fehlt")
        if probe in ("A", "B"):
            series = sorted((r for r in rows if str(r["ticket"]) == sample[0]["ticket"]),
                            key=lambda r: (r["ts_utc"], r["uuid"]))
            k = len(series) // 10
            if k == 0 or {series[k//2+i*k]["uuid"] for i in range(10)} != {r["uuid"] for r in sample}:
                raise ValueError("A/B-Auswahl weicht von E0a ab")
        human = sum(r["urteil"] == "aendert_nichts" for r in sample)
        auto = sum(classified[r["uuid"]]["nichts"] for r in sample)
        out.append(dict(stichprobe=probe, verwendung="pruefung" if probe in ("A", "B") else "eichung",
                        n=len(sample), hand_nichts=human, zaehlweg_nichts=auto,
                        abweichung=auto-human,
                        einzelabweichungen=sum(classified[r["uuid"]]["nichts"] != (r["urteil"] == "aendert_nichts") for r in sample)))
    schreibe_csv(path, list(out[0]), out)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eingang", type=Path)
    parser.add_argument("--extern", type=Path, default=None)
    parser.add_argument("--ausgang", type=Path)
    parser.add_argument("--start", default=START)
    parser.add_argument("--ende", default=ENDE)
    args = parser.parse_args()
    if args.eingang is None or args.ausgang is None:      # Vorgabe nur, wenn kein Pfad uebergeben ist (Sammel-Nachbesserung 7, cr-3)
        import wurzeln
        try:
            ort = basis()
        except wurzeln.WurzelFehler as exc:
            print(f"FEHLER: Mess-Ordner nicht bestimmbar (KS_PAPIER_ROOT/Wurzel-Kette): {exc}", file=sys.stderr)
            sys.exit(2)
        args.eingang = args.eingang or ort / "vorher"
        args.ausgang = args.ausgang or ort / "e0b"
    if args.extern is None:                               # Orts-Liste nur fragen, wenn kein Pfad uebergeben ist
        try:
            args.extern = Path(orte.zweck_ordner("mess", anlegen=False)) / "Mess_LEITUNG-NEU" / "vorher"
        except orte.OrteFehler as exc:
            print(f"FEHLER: Mess-Ort nicht bestimmbar (Orts-Liste, Zweck mess): {exc}", file=sys.stderr)
            sys.exit(2)
        if not args.extern.is_dir():                      # Orts-Liste prueft nur das Laufwerk, nicht den Unterordner
            print(f"FEHLER: Mess-Ordner fehlt (Orts-Liste, Zweck mess): {args.extern}", file=sys.stderr)
            sys.exit(2)
    checked = pruefe_hashes(args.eingang / "SHA256SUMS.txt", args.extern)
    if checked != set(DATEIEN):
        raise ValueError("SHA256-Dateiliste unvollständig")
    print("SHA256: 4/4 OK; Vorschrift v1")
    start, ende = zeit(args.start), zeit(args.ende)
    rows, comments, fundorte = [], [], defaultdict(set)
    for name in DATEIEN:
        with (args.extern / name).open(encoding="utf-8") as stream:
            raw = [json.loads(line) for line in stream]
        print(name, len(raw))
        for line, row in enumerate(raw, 1):
            if name == "kommentare_an_hans.jsonl":
                row = dict(row, text=row["body"], ts_utc=row["created_at"],
                           uuid="comment:" + str(row["id"]), kanal="kommentar")
                comments.append(row)
            else:
                row = dict(row, kanal="chat", rolle="planer" if name.endswith("1839.jsonl") else
                           "manager" if name.endswith("867.jsonl") else "ticket")
                rows.append(row)
            pruefe_einheit(row, start, ende)
            fundorte[str(row["ticket"])].add((args.extern / name).as_posix())
            row["fundort"] = f"{name}:{line}"
    metadata = {r["comment_id"]: r for r in lese_csv(args.eingang / "gh_kommentare_metadaten_vorher.csv")}
    comment_dups, extra = Counter(), []
    for row in comments:
        meta = metadata.get(str(row["id"]), {})
        if meta.get("an_hans_frage_oder_vorlage") == "ja" and meta.get("dublette_im_chat") == "ja":
            if meta["ticket"] != str(row["ticket"]):
                raise ValueError("Kommentar-Ticket widerspricht Metadaten")
            comment_dups[str(row["ticket"])] += 1
        elif meta.get("an_hans_frage_oder_vorlage") == "ja":
            extra.append(row)
        else:
            raise ValueError("Kommentar-Adressat nicht belegt")
    actual = Counter((str(r["ticket"]), r["tag"]) for r in rows)
    expected = Counter()
    for row in lese_csv(args.eingang / "zaehlwerte_vorher.csv"):
        if row["ticket"] in fundorte and row["kanal"].startswith("chat_"):
            expected[row["ticket"], row["tag_ortszeit"]] += int(row["nachrichten"])
    if actual != expected:
        raise ValueError("Abweichung E0a Ticket/Tag")
    if len({r["uuid"] for r in rows}) != len(rows):
        raise ValueError("Eingefrorene Extraktion enthält UUID-Kopien")
    kept, removed = entdoppeln(rows + extra)
    args.ausgang.mkdir(parents=True, exist_ok=True)
    totals = schreibe_tickets(args.ausgang / "je_ticket_E0b.csv", kept, fundorte, removed, comment_dups)
    samples = stichproben(args.ausgang / "stichproben_abgleich_E0b.csv",
                         lese_csv(args.eingang / "stichproben_E0a.csv"), rows)
    print("E0a Ticket/Tag: Abweichung 0")
    print(json.dumps({"ticketzeilen": len(totals), **{key: sum(r[key] for r in totals) for key in
                      ("nachrichten_chat_brutto", "nachrichten_gesamt", "davon_aendert_nichts",
                       "dubletten_abgezogen", "kommentar_dubletten_e0a",
                       "weiterleitung_kandidaten_ungeklaert", "antwort_proxy", "anlass_fehlt")}}, ensure_ascii=True))
    for sample in samples:
        print(json.dumps(sample, ensure_ascii=True))
    passed = all(abs(s["abweichung"]) <= 1 for s in samples if s["verwendung"] == "pruefung")
    print("Beispiel 2:", "erfüllt (Anzahl)" if passed else "NICHT erfüllt; keine Nachjustierung an A/B")
    # Nicht-Erfüllung der Prüfschwelle ist Ergebnis, kein technischer Laufabbruch.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
