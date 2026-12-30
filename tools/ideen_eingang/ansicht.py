"""Ideen-Eingang (Ticket #5795): Seite zum Ansehen und Ordnen der gesicherten Beitraege.

Aufruf: ansicht.py [--einstellung DATEI] [--port N]   laeuft, bis der Prozess endet
Nur 127.0.0.1. Die Seite entsteht je Aufruf aus den Ordnern; geschrieben wird allein stand.json.
Beitragstexte und KI-Texte sind fremde Eingaben: immer maskiert.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import secrets
import sys
import threading
from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import auswerten as aw
import ideen_eingang as ie

PORT = 47931  # neben 47930 (PORT_DATEI_DIENST), Bauplan W3
STAENDE = ("neu", *aw.VORSCHLAEGE)
ARTEN = {".mp4": "video/mp4", ".mkv": "video/x-matroska", ".webm": "video/webm", ".mov": "video/quicktime",
         ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
STUECK = 64 * 1024  # Videos gehen stueckweise raus, nie ganz durch den Speicher
ANFRAGE_MAX = 4096  # Bytes; eine Wahl braucht rund 200
SCHUTZ = (
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Content-Security-Policy",
     "default-src 'none'; img-src 'self'; media-src 'self'; style-src 'self'; script-src 'self'; "
     "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"),
    ("X-Content-Type-Options", "nosniff"),
)

CSS = """
:root { color-scheme: light dark; --rand: #8885; --leise: #888; }
body { font: 15px/1.45 system-ui, sans-serif; margin: 0 auto; max-width: 1400px; padding: 12px; }
h1 { font-size: 1.4rem; margin: 0 0 8px; }
.leiste { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
.leiste input { flex: 1 1 200px; }
input, select, button { font: inherit; padding: 4px 8px; }
button[aria-pressed="true"] { font-weight: bold; text-decoration: underline; }
[hidden] { display: none !important; }
.beitrag { border: 1px solid var(--rand); border-radius: 8px; overflow: hidden; }
summary { cursor: pointer; display: flex; gap: 10px; padding: 8px; }
.kopf { display: flex; flex-direction: column; gap: 2px; min-width: 0; overflow-wrap: anywhere; }
.info, .marken { color: var(--leise); font-size: .85rem; }
.vorschau { width: 84px; height: 112px; object-fit: cover; border-radius: 4px; flex: none; }
.fuer { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.thema-filter { align-self: flex-start; font-size: .85rem; }
.einzel { border-top: 1px solid var(--rand); padding: 8px 12px; overflow-wrap: anywhere; }
.einzel video, .einzel img { max-width: 100%; max-height: 70vh; display: block; margin: 8px 0; }
.meldung, .rueckmeldung { color: #c33; font-weight: bold; }
.karten { display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(min(360px, 100%), 1fr));
  align-items: start; }
.zeilen .beitrag { border-width: 0 0 1px; border-radius: 0; }
.zeilen .vorschau, .zeilen .fuer { display: none; }
.zeilen .kopf { flex-direction: row; flex-wrap: wrap; gap: 4px 12px; align-items: baseline; }
"""

JS = """
"use strict";
const liste = document.getElementById("liste");
const beitraege = Array.from(liste.querySelectorAll(".beitrag"));
const wahl = id => document.getElementById(id);

function zeige() {
  const worte = wahl("suche").value.toLowerCase().split(/\\s+/).filter(Boolean);
  let zahl = 0;
  for (const b of beitraege) {
    const passt = worte.every(w => b.dataset.suche.includes(w))
      && ["thema", "stand", "vorschlag"].every(f => !wahl("f-" + f).value || b.dataset[f] === wahl("f-" + f).value);
    b.hidden = !passt;
    zahl += passt ? 1 : 0;
  }
  wahl("anzahl").textContent = zahl + " von " + beitraege.length;
}

function sortiere() {
  const art = wahl("sortieren").value;
  const nach = art === "titel"
    ? (a, b) => a.dataset.titel.localeCompare(b.dataset.titel, "de")
    : (a, b) => a.dataset.datum.localeCompare(b.dataset.datum) * (art === "neu" ? -1 : 1);
  liste.append(...[...beitraege].sort(nach));
}

function ansicht(name) {
  liste.className = name;
  for (const knopf of document.querySelectorAll("[data-ansicht]")) {
    knopf.setAttribute("aria-pressed", String(knopf.dataset.ansicht === name));
  }
  localStorage.setItem("ansicht", name);
}

async function speichere(auswahl) {
  const b = auswahl.closest(".beitrag");
  const feld = auswahl.dataset.feld;
  const meldung = b.querySelector(".rueckmeldung");
  auswahl.disabled = true;
  meldung.textContent = "";
  let fehler = "";
  try {
    const antwort = await fetch("/speichern", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ordner: b.dataset.ordner, feld: feld, wert: auswahl.value})});
    if (!antwort.ok) {
      fehler = (await antwort.json()).meldung;
    }
  } catch (grund) {
    fehler = "Die Seite antwortet nicht.";
  }
  auswahl.disabled = false;
  if (fehler) {
    auswahl.value = auswahl.dataset.alt;
    meldung.textContent = "Nicht gespeichert: " + fehler;
    return;
  }
  auswahl.dataset.alt = auswahl.value;
  b.dataset[feld] = auswahl.value;
  b.querySelector(".marke-" + feld).textContent = auswahl.value;
  if (feld === "thema") {
    const knopf = b.querySelector(".thema-filter");
    knopf.hidden = false;
    knopf.dataset.filter = auswahl.value;
    knopf.textContent = "alle zum Thema " + auswahl.value;
  }
  meldung.textContent = "";
}

for (const auswahl of liste.querySelectorAll("select[data-feld]")) {
  auswahl.dataset.alt = auswahl.value;
  auswahl.addEventListener("change", () => speichere(auswahl));
}
for (const id of ["suche", "f-thema", "f-stand", "f-vorschlag"]) {
  wahl(id).addEventListener("input", zeige);
}
wahl("sortieren").addEventListener("input", sortiere);
for (const knopf of document.querySelectorAll("[data-ansicht]")) {
  knopf.addEventListener("click", () => ansicht(knopf.dataset.ansicht));
}
liste.addEventListener("click", ereignis => {
  const knopf = ereignis.target.closest(".thema-filter");
  if (knopf) {
    ereignis.preventDefault();
    wahl("f-thema").value = knopf.dataset.filter;
    zeige();
    return;
  }
  const verweis = ereignis.target.closest(".aehnlich a");
  if (verweis) {
    ereignis.preventDefault();
    for (const id of ["suche", "f-thema", "f-stand", "f-vorschlag"]) {
      wahl(id).value = "";
    }
    zeige();
    const ziel = document.querySelector(verweis.getAttribute("href"));
    ziel.open = true;
    ziel.scrollIntoView();
  }
});
ansicht(localStorage.getItem("ansicht") === "zeilen" ? "zeilen" : "karten");
zeige();
"""


# ---------------------------------------------------------------- Lesen

def lies_stand(ordner: Path) -> tuple:
    """(Wahl, "") oder (None, Meldung); "thema" leer heisst: es gilt das Thema der KI."""
    kopien = sorted(p.name for p in ordner.glob("stand*.json") if p.name != "stand.json")
    if kopien:
        return None, (f"Es gibt mehrere Fassungen Deiner Wahl im Ordner ({', '.join(kopien)} neben stand.json). "
                      "Bitte nur die richtige als stand.json behalten.")
    try:
        werte = json.loads((ordner / "stand.json").read_text(encoding="utf-8-sig"))
        if not (isinstance(werte, dict) and isinstance(werte.get("thema"), str) and werte.get("stand") in STAENDE):
            raise ValueError("Aufbau unbekannt")
    except FileNotFoundError:
        return {"thema": "", "stand": "neu"}, ""
    except (OSError, ValueError):
        return None, "Die Datei stand.json ist nicht lesbar. Sie bleibt unverändert."
    return werte, ""


def lies_auswertung(ordner: Path) -> tuple:
    """(Felder oder None, Meldung)."""
    try:
        felder = json.loads((ordner / aw.ERGEBNIS).read_text(encoding="utf-8-sig"))
        if not (isinstance(felder, dict) and all(isinstance(felder.get(n), str) for n in aw.TEXTFELDER)
                and isinstance(felder.get("namen"), list) and all(isinstance(n, str) for n in felder["namen"])):
            raise ValueError("Aufbau unbekannt")
    except FileNotFoundError:
        return None, ""
    except (OSError, ValueError):
        return None, "Die Datei auswertung.json ist nicht lesbar."
    return felder, ""


def medien_und_bilder(ordner: Path) -> list:
    """[(Medium, seine Einzelbilder)]; nur diese Dateien gibt die Seite heraus."""
    return [(m, [] if m.suffix.lower() in ie.BILD_ENDUNGEN else sorted(ordner.glob(f"{m.stem}_bild_*.jpg")))
            for m in ie.medien_in(ordner)]


def finde_beitrag(eingang: Path, name: str):
    """Ordner nur aus der eigenen Liste: der Name wird nie an einen Pfad gehaengt."""
    wurzel = eingang / "fertig"
    if not wurzel.is_dir():
        return None
    return next((o for o in wurzel.iterdir() if o.name == name and (o / "inhalt.md").is_file()), None)


def lies_beitraege(eingang: Path, sperre, gruende: dict) -> tuple:
    """(Beitraege, neueste zuerst; Meldungen zu nicht lesbaren Ordnern)."""
    beitraege, meldungen = [], []
    for bereich, ordner, kopf in ie.beitrags_ordner(eingang):
        if bereich != "fertig":
            continue
        try:
            if "Fehler" in kopf:
                raise OSError(kopf["Fehler"])
            felder, fehler = lies_auswertung(ordner)
            with sperre:  # ein offener Leser liesse unter Windows das Ersetzen scheitern
                stand, stand_fehler = lies_stand(ordner)
            beitraege.append({
                "ordner": ordner.name, "kopf": kopf, "felder": felder, "stand": stand,
                "meldungen": [m for m in (fehler, stand_fehler) if m],
                "grund": gruende.get(kopf.get("Kennung"), {}).get("grund", ""),
                "medien": medien_und_bilder(ordner)})
        except OSError as fehler:
            meldungen.append(f"Ordner nicht lesbar: {ordner.name}: {type(fehler).__name__}")
    beitraege.sort(key=lambda b: (b["kopf"].get("Ablage-Datum", ""), b["ordner"]), reverse=True)
    return beitraege, meldungen


def aehnliche(beitraege: list, hoechstens: int) -> list:
    """Je Beitrag die Nummern der aehnlichen: ein gemeinsamer Name, den hoechstens so viele tragen."""
    traeger: dict = {}
    for nr, beitrag in enumerate(beitraege):
        for name in (beitrag["felder"] or {}).get("namen", ()):
            name = " ".join(name.split()).casefold()
            if name:
                traeger.setdefault(name, set()).add(nr)
    paare: list = [set() for _ in beitraege]
    for gruppe in traeger.values():
        if len(gruppe) <= hoechstens:
            for nr in gruppe:
                paare[nr] |= gruppe - {nr}
    return [sorted(p) for p in paare]


# ---------------------------------------------------------------- Seite

def titel_von(beitrag: dict) -> str:
    if beitrag["felder"]:
        return beitrag["felder"]["titel"]
    return beitrag["kopf"].get("Kurztext") or beitrag["kopf"].get("Konto") or beitrag["ordner"]


def auswahl(feld: str, werte: list, gewaehlt: str, leer: str, gesperrt: bool) -> str:
    if gewaehlt not in werte:
        werte = [gewaehlt, *werte]
    optionen = "".join(
        f'<option value="{escape(w)}"{" selected" if w == gewaehlt else ""}{"" if w else " disabled"}>'
        f"{escape(w or leer)}</option>" for w in werte)
    return (f'<select data-feld="{feld}" autocomplete="off"{" disabled" if gesperrt else ""}>'
            f"{optionen}</select>")


def karte(nr: int, beitrag: dict, themen: list, paare: list, alle: list) -> str:
    felder, kopf, stand = beitrag["felder"], beitrag["kopf"], beitrag["stand"]
    ordner = beitrag["ordner"]
    ki = felder or {}
    gesperrt = stand is None
    thema = "" if gesperrt else stand["thema"] or ki.get("thema", "")
    wahl = "" if gesperrt else stand["stand"]

    def adresse(datei: Path) -> str:
        return f"/m/{quote(ordner)}/{quote(datei.name)}"

    bilder = [d for m, einzel in beitrag["medien"] for d in (einzel or [m])
              if d.suffix.lower() in ie.BILD_ENDUNGEN]
    vorschau = next((d for d in bilder if d.name == ki.get("bild")), bilder[0] if bilder else None)
    medien = []
    for medium, einzel in beitrag["medien"]:
        if medium.suffix.lower() in ie.BILD_ENDUNGEN:
            medien.append(f'<img loading="lazy" alt="Foto" src="{adresse(medium)}">')
        else:
            poster = f' poster="{adresse(einzel[0])}"' if einzel else ""
            medien.append(f'<video controls playsinline preload="none"{poster} src="{adresse(medium)}"></video>')

    info = " · ".join(t for t in (kopf.get("Ablage-Datum", ""), kopf.get("Konto", "")) if t)
    if felder:
        kurz = felder["fuer_dich"]
        texte = [("Kern", felder["kern"]), ("Haken", felder["haken"]), ("Für Dich", felder["fuer_dich"]),
                 ("Namen", ", ".join(felder["namen"])), ("Unsicher", felder["unsicher"])]
    else:
        kurz = f"noch nicht ausgewertet: {kopf.get('Kurztext', '')}"
        texte = [("Erste Textzeile", kopf.get("Kurztext", "")),
                 ("Noch nicht ausgewertet", beitrag["grund"] or "kommt von selbst")]
    einzel = [f'<p class="meldung">{escape(m)}</p>' for m in beitrag["meldungen"]]
    vorschlag = f" KI-Vorschlag: {escape(ki['vorschlag'])}" if felder else ""
    einzel.append(
        f"<p><label>Thema {auswahl('thema', themen if thema else ['', *themen], thema, '– offen –', gesperrt)}"
        f"</label> <label>Stand {auswahl('stand', list(STAENDE), wahl, '– unklar –', gesperrt)}</label>"
        f"{vorschlag}</p>")
    einzel.append('<p class="rueckmeldung" role="status"></p>')
    einzel += [f"<p><b>{n}:</b> {escape(t)}</p>" for n, t in texte if t]
    if paare:
        verweise = ", ".join(f'<a href="#b-{p}">{escape(titel_von(alle[p]))}</a>' for p in paare)
        einzel.append(f'<p class="aehnlich"><b>Ähnliche:</b> {verweise}</p>')
    link = kopf.get("Link", "")
    if urlsplit_sicher(link) == "https":
        einzel.append(f'<p><a href="{escape(link)}" target="_blank" rel="noopener noreferrer">'
                      "Original bei Instagram ↗</a></p>")

    # ohne Thema: dafuer gibt es den Filter, und der Suchtext wird beim Speichern nicht neu gebaut
    suche = " ".join([titel_von(beitrag), info, kopf.get("Kurztext", ""),
                      *(ki.get(n, "") for n in ("kern", "haken", "fuer_dich", "unsicher")),
                      *ki.get("namen", ())]).casefold()
    daten = {"ordner": ordner, "datum": kopf.get("Ablage-Datum", ""), "titel": titel_von(beitrag),
             "thema": thema, "stand": wahl, "vorschlag": ki.get("vorschlag", ""), "suche": suche}
    attribute = "".join(f' data-{n}="{escape(w)}"' for n, w in daten.items())
    bild = f'<img class="vorschau" loading="lazy" alt="" src="{adresse(vorschau)}">' if vorschau else ""
    return (
        f'<details class="beitrag" id="b-{nr}"{attribute}><summary>{bild}<span class="kopf">'
        f'<b class="titel">{escape(titel_von(beitrag))}</b><span class="info">{escape(info)}</span>'
        f'<span class="fuer">{escape(kurz)}</span>'
        f'<span class="marken"><span class="marke-thema">{escape(thema)}</span> · '
        f'<span class="marke-stand">{escape(wahl or "Wahl unklar")}</span></span>'
        f'<button type="button" class="thema-filter" data-filter="{escape(thema)}"{"" if thema else " hidden"}>'
        f"alle zum Thema {escape(thema)}</button></span></summary>"
        f'<div class="einzel">{"".join(einzel + medien)}</div></details>')


def urlsplit_sicher(link: str) -> str:
    """Das Protokoll der Adresse; "" bei einer, die sich nicht zerlegen laesst."""
    try:
        return urlsplit(link).scheme
    except ValueError:
        return ""


def baue_seite(einst: dict, sperre) -> str:
    lokal = ie.lokal_pfad(einst)
    eingang = Path(einst.get("drive", "")) / "Ideen-Eingang"
    themen = aw.lies_profil(lokal)[1]
    # nur lesen: aw.lies_zustand benennt eine kaputte Datei um, das bleibt Sache des Auswerters
    try:
        gruende = json.loads((lokal / "auswertung_zustand.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        gruende = {}
    if einst.get("drive") and eingang.is_dir():
        beitraege, meldungen = lies_beitraege(eingang, sperre, gruende)
    else:
        beitraege, meldungen = [], ["Der Drive-Ordner ist nicht erreichbar. Läuft Google Drive?"]
    paare = aehnliche(beitraege, einst["aehnlich_hoechstens"])
    karten = "".join(karte(nr, b, themen, paare[nr], beitraege) for nr, b in enumerate(beitraege))
    genutzt = {(b["stand"] or {}).get("thema") or (b["felder"] or {}).get("thema", "") for b in beitraege}
    alle_themen = [*themen, *sorted(genutzt - set(themen) - {""})]

    def filter_(kennung: str, name: str, werte) -> str:
        optionen = "".join(f'<option value="{escape(w)}">{escape(w)}</option>' for w in werte)
        return f'<select id="f-{kennung}" aria-label="{name}"><option value="">{name}: alle</option>{optionen}</select>'

    return (
        '<!doctype html><html lang="de"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Ideen-Eingang</title><link rel="stylesheet" href="/seite.css">'
        '<script src="/seite.js" defer></script></head><body><h1>Ideen-Eingang</h1>'
        + "".join(f'<p class="meldung">{escape(m)}</p>' for m in meldungen)
        + '<div class="leiste"><button type="button" data-ansicht="karten">Karten</button>|'
        '<button type="button" data-ansicht="zeilen">Liste</button>'
        '<input id="suche" type="search" placeholder="Suchen" aria-label="Suchen">'
        + filter_("thema", "Thema", alle_themen) + filter_("stand", "Stand", STAENDE)
        + filter_("vorschlag", "KI-Vorschlag", aw.VORSCHLAEGE)
        + '<select id="sortieren" aria-label="Sortieren"><option value="neu">Neueste zuerst</option>'
        '<option value="alt">Älteste zuerst</option><option value="titel">Titel A–Z</option></select>'
        f'<span id="anzahl"></span></div><main id="liste" class="karten">{karten}</main></body></html>')


# ---------------------------------------------------------------- Speichern

def speichere_wahl(einst: dict, sperre, roh: bytes) -> tuple:
    """(Status, Meldung) fuer eine Wahl {"ordner", "feld", "wert"}."""
    try:
        daten = json.loads(roh)
    except ValueError:
        return 400, "Anfrage nicht lesbar."
    if not (isinstance(daten, dict) and set(daten) == {"ordner", "feld", "wert"}
            and all(isinstance(w, str) for w in daten.values())):
        return 400, "Anfrage nicht lesbar."
    werte = {"stand": STAENDE, "thema": aw.lies_profil(ie.lokal_pfad(einst))[1]}.get(daten["feld"])
    if werte is None or daten["wert"] not in werte:
        return 400, "Dieser Wert steht nicht in der Liste."
    with sperre:
        ordner = finde_beitrag(Path(einst["drive"]) / "Ideen-Eingang", daten["ordner"])
        if ordner is None:
            return 400, "Diesen Beitrag gibt es nicht."
        stand, meldung = lies_stand(ordner)
        if meldung:
            return 409, meldung
        stand.update({daten["feld"]: daten["wert"], "zeit": datetime.now().isoformat(timespec="seconds")})
        neu = ordner / f"stand_{secrets.token_hex(8)}.neu"  # passt nie auf stand*.json
        try:
            with open(neu, "w", encoding="utf-8") as strom:
                json.dump(stand, strom, ensure_ascii=False)
                strom.flush()
                os.fsync(strom.fileno())
            os.replace(neu, ordner / "stand.json")
        except OSError:
            neu.unlink(missing_ok=True)  # nur der eigene Zwischenname
            return 500, "Die Datei ließ sich nicht schreiben. Bitte noch einmal versuchen."
    return 200, "Gespeichert."


# ---------------------------------------------------------------- Dienst

def bereich_aus(kopf: str, groesse: int):
    """(erstes, letztes Byte) zu "bytes=a-b", None bei ungueltiger Angabe."""
    treffer = re.fullmatch(r"bytes=(\d*)-(\d*)", kopf.strip())
    if not treffer or not (treffer[1] or treffer[2]):
        return None
    if not treffer[1]:  # die letzten n Bytes
        von, bis = max(0, groesse - int(treffer[2])), groesse - 1
    else:
        von = int(treffer[1])
        bis = min(int(treffer[2]), groesse - 1) if treffer[2] else groesse - 1
    return (von, bis) if von <= bis else None


def protokolliere(einst: dict, sperre, text: str) -> None:
    """Unter pythonw gibt es keine Konsole: Meldungen gehen in <lokal>/ansicht.log."""
    try:
        lokal = ie.lokal_pfad(einst)
        lokal.mkdir(parents=True, exist_ok=True)
        with sperre, open(lokal / "ansicht.log", "a", encoding="utf-8") as strom:
            strom.write(f"{datetime.now().isoformat(timespec='seconds')} {' '.join(text.split())}\n")
    except OSError:
        pass  # ein volles oder gesperrtes Protokoll haelt die Seite nicht an


class Dienst(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # unter Windows koennte sonst ein zweiter Dienst denselben Port nehmen

    def __init__(self, einst: dict, port: int):
        self.einst = einst
        self.sperre = threading.Lock()  # stand.json
        self.protokoll_sperre = threading.Lock()
        super().__init__(("127.0.0.1", port), Anfrage)

    def handle_error(self, request, client_address) -> None:
        fehler = sys.exc_info()[1]
        protokolliere(self.einst, self.protokoll_sperre, f"Fehler: {type(fehler).__name__}: {fehler}")


class Anfrage(BaseHTTPRequestHandler):
    server: Dienst

    def log_message(self, format, *args):  # noqa: A002 -- Name aus der Basisklasse
        protokolliere(self.server.einst, self.server.protokoll_sperre, format % args)

    def end_headers(self):  # auch send_error laeuft hier durch
        for name, wert in SCHUTZ:
            self.send_header(name, wert)
        super().end_headers()

    def antworte(self, status: int, inhalt: bytes, art: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", art)
        self.send_header("Content-Length", str(len(inhalt)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(inhalt)

    def host_erlaubt(self) -> bool:
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self.host_erlaubt():
            return self.send_error(403)
        pfad = urlsplit(self.path).path
        if pfad == "/":
            try:
                seite = baue_seite(self.server.einst, self.server.sperre)
            except Exception as fehler:  # noqa: BLE001 -- sichtbar antworten statt Verbindung kappen
                self.log_message("Seite nicht baubar: %s: %s", type(fehler).__name__, fehler)
                return self.send_error(500)
            return self.antworte(200, seite.encode("utf-8", errors="replace"), "text/html; charset=utf-8")
        if pfad == "/seite.css":
            return self.antworte(200, CSS.encode(), "text/css; charset=utf-8")
        if pfad == "/seite.js":
            return self.antworte(200, JS.encode(), "text/javascript; charset=utf-8")
        teile = [unquote(t) for t in pfad.split("/")]
        if len(teile) == 4 and teile[:2] == ["", "m"]:
            return self.sende_datei(teile[2], teile[3])
        return self.send_error(404)

    def sende_datei(self, ordner_name: str, datei_name: str):
        ordner = finde_beitrag(Path(self.server.einst.get("drive", "")) / "Ideen-Eingang", ordner_name)
        erlaubt = [d for m, einzel in medien_und_bilder(ordner) for d in (m, *einzel)] if ordner else []
        datei = next((d for d in erlaubt if d.name == datei_name), None)
        if datei is None:
            return self.send_error(404)
        with open(datei, "rb") as strom:
            groesse = os.fstat(strom.fileno()).st_size
            von, bis, status = 0, groesse - 1, 200
            if self.headers.get("Range"):
                bereich = bereich_aus(self.headers["Range"], groesse)
                if bereich is None:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{groesse}")
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                (von, bis), status = bereich, 206
            self.send_response(status)
            self.send_header("Content-Type", ARTEN[datei.suffix.lower()])
            self.send_header("Content-Length", str(bis - von + 1))
            self.send_header("Accept-Ranges", "bytes")
            if status == 206:
                self.send_header("Content-Range", f"bytes {von}-{bis}/{groesse}")
            self.end_headers()
            strom.seek(von)
            rest = bis - von + 1
            try:
                while rest > 0 and (stueck := strom.read(min(STUECK, rest))):
                    self.wfile.write(stueck)
                    rest -= len(stueck)
            except ConnectionError:
                pass  # der Browser bricht beim Vorspringen ab

    def do_POST(self):
        laenge = self.headers.get("Content-Length", "")
        laenge = int(laenge) if laenge.isdigit() else 0
        # auch eine abgelehnte Anfrage wird gelesen, sonst kaeme die Antwort unter Windows nicht an
        roh = self.rfile.read(min(laenge, STUECK))
        if not self.host_erlaubt() or self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
            status, meldung = 403, "Fremde Herkunft."
        elif urlsplit(self.path).path != "/speichern":
            status, meldung = 404, "Unbekannt."
        elif self.headers.get_content_type() != "application/json":
            status, meldung = 415, "Falscher Typ."
        elif laenge > ANFRAGE_MAX:
            status, meldung = 413, "Anfrage zu groß."
        else:
            try:
                status, meldung = speichere_wahl(self.server.einst, self.server.sperre, roh)
            except Exception as fehler:  # noqa: BLE001 -- die Seite braucht eine Antwort
                self.log_message("Speichern gescheitert: %s: %s", type(fehler).__name__, fehler)
                status, meldung = 500, "Speichern gelang nicht."
        self.antworte(status, json.dumps({"meldung": meldung}, ensure_ascii=False).encode(), "application/json")


def baue_server(einst: dict, port: int = PORT) -> Dienst:
    return Dienst(einst, port)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--einstellung", default=str(Path(__file__).with_name("einstellung.json")))
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    einst = json.loads(Path(args.einstellung).read_text(encoding="utf-8"))
    if platform.node().lower() != einst["rechner"].lower():
        return 0  # fremder Rechner: nichts tun, nichts schreiben
    sperre = threading.Lock()
    try:
        einst.update(ie.oertlicher_drive(einst))
        dienst = baue_server(einst, args.port)
    except (OSError, ValueError, TypeError) as fehler:
        protokolliere(einst, sperre, f"Seite startet nicht (Port {args.port}): {type(fehler).__name__}: {fehler}")
        return 1
    protokolliere(einst, sperre, f"Seite läuft auf http://127.0.0.1:{dienst.server_address[1]}/")
    with dienst:
        dienst.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
