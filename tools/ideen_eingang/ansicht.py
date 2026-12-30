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
STAENDE = ("neu", "ausprobieren", "merken", "erledigt", "weg")  # "erledigt" setzt nur der Mensch, nie die KI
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
:root{--bg:#0a0e14;--panel:#121820;--panel2:#161e28;--line:#243040;--line-soft:#1b2531;--text:#d5dde7;--muted:#8394a8;--link:#6cb0ff;--info:#5aa9ff;--ok:#3fcf6e;--warn:#f0b43c;--bad:#ff5d57;--info-bg:rgba(90,169,255,.12);--dash:#4a5a6e}
*{box-sizing:border-box}html{background:var(--bg);scroll-behavior:smooth}
body{margin:0;font-family:Inter,"Segoe UI",system-ui,sans-serif;font-variant-numeric:tabular-nums;background:radial-gradient(1200px 500px at 10% -10%,#14203a 0,transparent 60%),var(--bg);color:var(--text);font-size:13px;line-height:1.45;overflow-wrap:anywhere}
a{color:var(--link);text-decoration:none}a:hover{text-decoration:underline}
a:focus-visible,button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--info);outline-offset:2px}
[hidden]{display:none!important}.muted{color:var(--muted)}
main{max-width:1500px;margin:0 auto;padding:14px}
.kopf{background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--info);border-radius:10px;padding:12px 14px;display:flex;flex-direction:column;gap:10px}
.zeile{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
h1{margin:0;font-size:17px}
input,select{font:inherit;color:var(--text);background:var(--panel2);border:1px solid var(--line);border-radius:7px;padding:6px 10px;max-width:100%}
input{flex:1;min-width:170px}
.was{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);width:44px}
button{font:inherit;font-size:12px;font-weight:600;color:var(--text);background:var(--panel2);border:1px solid var(--line);border-radius:999px;padding:4px 11px;cursor:pointer}
button[aria-pressed=true]{background:var(--info-bg);border-color:var(--info);color:var(--info)}
button span{color:var(--muted);margin-left:6px}.sortier button span{margin:0}
.raster{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr));gap:14px;margin-top:14px;align-items:start}
.karte{background:var(--panel);border:1px solid var(--line);border-radius:10px;box-shadow:0 6px 18px rgba(0,0,0,.35);min-width:0;overflow:hidden;scroll-margin-top:12px}
.karte.ziel{border-color:var(--info);box-shadow:0 0 0 2px var(--info)}
.karte.abgelegt .bild,.karte.abgelegt h2,.karte.abgelegt .nutzen{opacity:.45}
.bild{display:flex;justify-content:center;align-items:center;height:340px;background:#0e141b;border-bottom:1px solid var(--line)}
.bild img{width:100%;height:100%;object-fit:contain}
.bild.fehlt{color:var(--muted);height:90px}
.pb{padding:12px 14px;display:flex;flex-direction:column;gap:10px}
.konto{font-size:11px;color:var(--muted);margin-bottom:-6px}
h2{margin:0;font-size:15.5px;line-height:1.3}p{margin:0}
.block{border-left:2px solid var(--line);padding-left:10px}
.block b,.aehnlich b{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}
.haken{border-color:var(--warn)}.haken b{color:var(--warn)}
.nutzen{border-color:var(--info)}.nutzen b{color:var(--info)}
.unsicher{border-left-style:dashed;border-color:var(--dash)}
.namen{display:flex;gap:5px;flex-wrap:wrap}
.pill{font-size:11.5px;padding:1px 8px;border:1px solid var(--line);border-radius:999px}
.aehnlich ul{margin:2px 0 0;padding-left:16px}
.fuss{display:grid;grid-template-columns:1fr 1fr;gap:8px;align-items:end;border-top:1px solid var(--line-soft);padding-top:10px}
.fuss label{display:grid;gap:3px;font-size:11px;color:var(--muted);min-width:0}
.fuss select{width:100%;min-width:0}
.fuss .l-thema,.fuss .vorschlag{grid-column:1/-1}
.btn{font-size:12px;font-weight:600;background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:4px 11px;align-self:flex-start;justify-self:start}
.vorschlag{font-size:12px;color:var(--muted)}
.vorschlag b{color:var(--text)}.vorschlag .v-ausprobieren{color:var(--ok)}.vorschlag .v-merken{color:var(--info)}.vorschlag .v-weg{color:var(--bad)}
.thema-filter{background:none;border:0;border-radius:4px;padding:0;color:var(--link);font-weight:400}
.vorschlag b{margin-right:10px}
.meldung,.rueckmeldung{color:var(--bad);font-weight:600}.rueckmeldung:empty{display:none}
.titel{font:inherit;color:inherit;background:none;border:0;border-radius:4px;padding:0;text-align:left;max-width:100%;overflow-wrap:anywhere}
.titel:hover{color:var(--link)}.datum{display:none}
summary{cursor:pointer;color:var(--link);font-weight:600;font-size:12px}
details[open] summary{margin-bottom:10px}
.inhalt{display:flex;flex-direction:column;gap:10px}
.inhalt video,.inhalt img{max-width:100%;max-height:70vh;align-self:flex-start;border-radius:7px}
.umschalter{display:flex}.umschalter button{border-radius:0;padding:7px 12px}
.umschalter button:first-child{border-radius:7px 0 0 7px}.umschalter button:last-child{border-radius:0 7px 7px 0}
.sortier{display:none}
.liste .sortier,.liste .karte{display:grid;grid-template-columns:44px minmax(0,1fr) 150px 215px 135px 80px;grid-template-areas:"bild titel konto thema stand datum";column-gap:10px;align-items:center}
.liste .sortier{margin-top:14px;padding:0 9px;font-size:11px;text-transform:uppercase;color:var(--muted)}
.sortier button{justify-self:start;border-radius:6px;text-transform:uppercase;font-size:11px}
.sortier [data-sort=titel]{grid-area:titel}.sortier .s-konto{grid-area:konto}.sortier [data-sort=thema]{grid-area:thema}.sortier [data-sort=stand]{grid-area:stand}.sortier [data-sort=datum]{grid-area:datum}
.raster.liste{display:flex;flex-direction:column;align-items:stretch;gap:4px;margin-top:6px}
.liste .karte{grid-template-areas:"bild titel konto thema stand datum" "nutzen nutzen nutzen nutzen nutzen nutzen" "vorschlag vorschlag vorschlag vorschlag vorschlag vorschlag" "mehr mehr mehr mehr mehr mehr";padding:4px 8px;border-radius:8px;box-shadow:none;flex:none}
.liste .karte.ziel{box-shadow:0 0 0 2px var(--info)}
.liste .pb,.liste .fuss{display:contents}
.liste .bild{grid-area:bild;width:44px;height:44px;border:0;border-radius:5px;overflow:hidden;font-size:9px;text-align:center}
.liste .bild img{object-fit:cover}
.liste h2{grid-area:titel;font-size:13px;min-width:0}
.liste h2 .titel{display:block;width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer}
.liste .karte:has(details[open]) h2 .titel{white-space:normal}
.liste .konto{grid-area:konto;margin:0;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.liste .l-thema{grid-area:thema;min-width:0}.liste .l-stand{grid-area:stand;min-width:0}
.liste .fuss label>span{display:none}.liste .fuss select{padding:3px 4px}
.liste .datum{display:block;grid-area:datum;color:var(--muted);font-size:11.5px;white-space:nowrap}
.datum .kurz{display:none}
.liste .nutzen{grid-area:nutzen;margin-top:10px}.liste .vorschlag{grid-area:vorschlag;margin-top:8px}
.liste details{grid-area:mehr;margin:10px 0 6px}.liste summary{display:none}
.liste .karte .meldung,.liste .karte .rueckmeldung{grid-column:1/-1}
.liste .karte:not(:has(details[open])) :is(.nutzen,.vorschlag,details){display:none}
@media (max-width:900px){
.liste .sortier{display:flex;gap:6px;flex-wrap:wrap;padding:0}.sortier .s-konto{display:none}
.liste .karte{grid-template-columns:40px minmax(0,1fr) 92px 82px 34px;column-gap:6px;row-gap:0;grid-template-areas:"bild titel titel titel titel" "bild konto thema stand datum" "nutzen nutzen nutzen nutzen nutzen" "vorschlag vorschlag vorschlag vorschlag vorschlag" "mehr mehr mehr mehr mehr"}
.liste .bild{width:40px;height:44px}
.liste .konto{font-size:11px}.liste .fuss select{font-size:11px;padding:1px 2px}
.datum .lang{display:none}.datum .kurz{display:inline}
}
.leer{border:1.5px dashed var(--dash);border-radius:8px;padding:14px;color:var(--muted);margin-top:14px}
"""

JS = """
"use strict";
const karten = [...document.querySelectorAll(".karte")];
const raster = document.querySelector(".raster");
const suche = document.getElementById("suche");
const staende = [...document.querySelectorAll('button[data-wahl="stand"]')].map(k => k.value);
const wahl = {thema: "", stand: ""};
let ansicht = "karten", sortNach = "", richtung = 1;

function passtText(k) {
  // dieselbe Umformung wie suchform() auf der Server-Seite
  return suche.value.toLowerCase().replaceAll("ß", "ss").split(/\\s+/).every(w => k.dataset.suche.includes(w));
}

// gefiltert, gezaehlt und sortiert wird nach dem gespeicherten Stand (dataset), nicht nach der offenen Auswahl
function zeige() {
  let zahl = 0;
  for (const k of karten) {
    const passt = passtText(k) && ["thema", "stand"].every(f => !wahl[f] || k.dataset[f] === wahl[f]);
    k.hidden = !passt;
    zahl += passt ? 1 : 0;
    k.classList.toggle("abgelegt", k.dataset.stand === "weg" || k.dataset.stand === "erledigt");
  }
  for (const knopf of document.querySelectorAll("button[data-wahl]")) {
    const feld = knopf.dataset.wahl, anderes = feld === "thema" ? "stand" : "thema";
    knopf.querySelector("span").textContent = karten.filter(k => passtText(k)
      && (!wahl[anderes] || k.dataset[anderes] === wahl[anderes])
      && (!knopf.value || k.dataset[feld] === knopf.value)).length;
    knopf.setAttribute("aria-pressed", String(wahl[feld] === knopf.value));
  }
  document.getElementById("anzahl").textContent = zahl + " von " + karten.length + " Beiträgen";
  document.getElementById("nichts").hidden = zahl > 0;
}

function sortWert(k) {
  return sortNach === "stand" ? String(staende.indexOf(k.dataset.stand)) : k.dataset[sortNach];
}

function ordne() {
  const reihe = [...karten];
  if (ansicht === "liste" && sortNach) {
    reihe.sort((a, b) => richtung * sortWert(a).localeCompare(sortWert(b), "de", {numeric: true}));
  }
  raster.append(...reihe);
  for (const knopf of document.querySelectorAll("button[data-sort]")) {
    const an = knopf.dataset.sort === sortNach;
    knopf.setAttribute("aria-pressed", String(an));
    knopf.querySelector("span").textContent = an ? (richtung > 0 ? "▲" : "▼") : "";
  }
}

function zeigeAnsicht() {
  raster.classList.toggle("liste", ansicht === "liste");
  document.querySelector(".sortierung").classList.toggle("liste", ansicht === "liste");
  for (const knopf of document.querySelectorAll("button[data-ansicht]")) {
    knopf.setAttribute("aria-pressed", String(knopf.dataset.ansicht === ansicht));
  }
  ordne();
}

async function speichere(auswahl) {
  const b = auswahl.closest(".karte");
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
  if (feld === "thema") {
    const knopf = b.querySelector(".thema-filter");
    knopf.hidden = false;
    knopf.dataset.filter = auswahl.value;
    knopf.textContent = "alle zum Thema " + auswahl.value;
  }
  zeige();
}

for (const k of karten) {
  for (const auswahl of k.querySelectorAll("select[data-feld]")) {
    auswahl.dataset.alt = auswahl.value;
    auswahl.addEventListener("change", () => speichere(auswahl));
  }
  const einzel = k.querySelector("details"), titel = k.querySelector(".titel");
  titel.addEventListener("click", () => { einzel.open = !einzel.open; });
  einzel.addEventListener("toggle", () => {
    titel.setAttribute("aria-expanded", String(einzel.open));
    einzel.querySelector("summary").textContent = einzel.open ? "Weniger" : "Mehr";
  });
}
for (const knopf of document.querySelectorAll("button[data-ansicht]")) {
  knopf.addEventListener("click", () => {
    ansicht = knopf.dataset.ansicht;
    try { localStorage.setItem("ansicht", ansicht); } catch (grund) { /* gesperrter Speicher: gilt bis zum Neuladen */ }
    zeigeAnsicht();
  });
}
for (const knopf of document.querySelectorAll("button[data-sort]")) {
  knopf.addEventListener("click", () => {
    if (sortNach === knopf.dataset.sort) {
      richtung = -richtung;
    } else {
      sortNach = knopf.dataset.sort;
      richtung = sortNach === "datum" ? -1 : 1;
    }
    ordne();
  });
}
for (const knopf of document.querySelectorAll("button[data-wahl]")) {
  knopf.addEventListener("click", () => { wahl[knopf.dataset.wahl] = knopf.value; zeige(); });
}
suche.addEventListener("input", zeige);
raster.addEventListener("click", ereignis => {
  const knopf = ereignis.target.closest(".thema-filter");
  if (knopf) {
    wahl.thema = knopf.dataset.filter;
    zeige();
    return;
  }
  const verweis = ereignis.target.closest(".aehnlich a");
  if (verweis) {
    ereignis.preventDefault();
    const ziel = document.querySelector(verweis.getAttribute("href"));
    if (ziel.hidden) {
      wahl.thema = "";
      wahl.stand = "";
      suche.value = "";
      zeige();
    }
    karten.forEach(k => k.classList.toggle("ziel", k === ziel));
    ziel.querySelector("details").open = true;
    ziel.querySelector(".titel").focus({preventScroll: true});
    ziel.scrollIntoView({block: "start"});
  }
});
try { ansicht = localStorage.getItem("ansicht") === "liste" ? "liste" : "karten"; } catch (grund) { /* s. oben */ }
zeigeAnsicht();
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


def lies_themen(lokal: Path) -> tuple:
    """(Themen, "") oder (["Sonstiges"], Meldung); profil.json pflegt der Mensch, sie wird nur gelesen."""
    try:
        try:
            profil = json.loads((lokal / "profil.json").read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            pass  # dann gilt die Vorgabe des Auswerters
        else:
            themen = profil.get("themen") if isinstance(profil, dict) else None
            if not (isinstance(themen, list) and all(isinstance(t, str) for t in themen)):
                raise ValueError("Aufbau unbekannt")
        return aw.lies_profil(lokal)[1], ""
    except (OSError, ValueError, KeyError):
        return ["Sonstiges"], ("Die Datei profil.json mit Deinen Themen ist nicht lesbar. Sie bleibt unverändert. "
                               "Bis sie repariert ist, lässt sich als neues Thema nur „Sonstiges“ wählen.")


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


def suchform(text: str) -> str:
    """Wie passtText() im Skript die Eingabe umformt: klein, "ß" als "ss"."""
    return text.lower().replace("ß", "ss")


def auswahl(feld: str, werte: list, gewaehlt: str, leer: str, gesperrt: bool) -> str:
    if gewaehlt not in werte:
        werte = [gewaehlt, *werte]
    optionen = "".join(
        f'<option value="{escape(w)}"{" selected" if w == gewaehlt else ""}{"" if w else " disabled"}>'
        f"{escape(w or leer)}</option>" for w in werte)
    return (f'<select class="w-{feld}" data-feld="{feld}" aria-label="{feld.title()}" autocomplete="off"'
            f'{" disabled" if gesperrt else ""}>{optionen}</select>')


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

    titel, konto, datum = titel_von(beitrag), kopf.get("Konto", ""), kopf.get("Ablage-Datum", "")
    tag = re.match(r"(\d{4})-(\d{2})-(\d{2})", datum)
    lang, kurz = (f"{tag[3]}.{tag[2]}.{tag[1]}", f"{tag[3]}.{tag[2]}.") if tag else ("?", "?")

    if vorschau:
        adr = adresse(vorschau)
        bild = (f'<a class="bild" href="{adr}" target="_blank" rel="noopener" title="Bild groß ansehen">'
                f'<img loading="lazy" alt="Bild zu: {escape(titel)}" src="{adr}"></a>')
    else:
        bild = '<div class="bild fehlt">Bild fehlt</div>'
    if felder:
        nutzen = f"<b>Für Dich</b>{escape(felder['fuer_dich'])}"
    else:
        nutzen = (f"<b>noch nicht ausgewertet</b>{escape(kopf.get('Kurztext', ''))}<br>"
                  f'<span class="muted">{escape(beitrag["grund"] or "kommt von selbst")}</span>')
    meldungen = "".join(f'<p class="meldung">{escape(m)}</p>' for m in beitrag["meldungen"])
    vorschlag = escape(ki.get("vorschlag", ""))

    einzel = []
    if felder:
        einzel.append(f"<p>{escape(felder['kern'])}</p>")
        for art, name, feld in (("haken", "Haken", "haken"), ("unsicher", "Nicht sicher erkannt", "unsicher")):
            if felder[feld]:
                einzel.append(f'<div class="block {art}"><b>{name}</b>{escape(felder[feld])}</div>')
        if felder["namen"]:
            pillen = "".join(f'<span class="pill">{escape(n)}</span>' for n in felder["namen"])
            einzel.append(f'<div class="namen">{pillen}</div>')
    if paare:
        verweise = "".join(f'<li><a href="#b-{p}">{escape(titel_von(alle[p]))}</a></li>' for p in paare)
        einzel.append(f'<div class="aehnlich"><b>Ähnliche</b><ul>{verweise}</ul></div>')
    link = kopf.get("Link", "")
    if urlsplit_sicher(link) == "https":
        einzel.append(f'<a class="btn" href="{escape(link)}" target="_blank" rel="noopener noreferrer">'
                      "Original ↗</a>")
    else:
        einzel.append('<span class="muted">Kein Original-Link</span>')

    # ohne Thema: dafuer gibt es den Filter, und der Suchtext wird beim Speichern nicht neu gebaut
    suche = suchform(" ".join([titel, datum, konto, kopf.get("Kurztext", ""),
                               *(ki.get(n, "") for n in ("kern", "haken", "fuer_dich", "unsicher")),
                               *ki.get("namen", ())]))
    daten = {"ordner": ordner, "datum": datum, "titel": titel, "thema": thema, "stand": wahl, "suche": suche}
    attribute = "".join(f' data-{n}="{escape(w)}"' for n, w in daten.items())
    themen_wahl = auswahl("thema", themen if thema else ["", *themen], thema, "– offen –", gesperrt)
    stand_wahl = auswahl("stand", list(STAENDE), wahl, "– unklar –", gesperrt)
    return (
        f'<article class="karte" id="b-{nr}"{attribute}>{bild}<div class="pb">'
        f'<div class="konto">{escape(konto)}</div>'
        f'<h2><button type="button" class="titel" aria-expanded="false" aria-controls="m-{nr}" '
        f'title="{escape(titel)}">{escape(titel)}</button></h2>'
        f'<span class="datum"><span class="lang">{lang}</span><span class="kurz">{kurz}</span></span>'
        f'<div class="block nutzen">{nutzen}</div>{meldungen}'
        f'<div class="fuss"><label class="l-thema"><span>Thema</span>{themen_wahl}</label>'
        f'<label class="l-stand"><span>Stand</span>{stand_wahl}</label>'
        f'<span class="vorschlag">KI-Vorschlag: <b class="v-{vorschlag}">{vorschlag or "keiner"}</b>'
        f'<button type="button" class="thema-filter" data-filter="{escape(thema)}"{"" if thema else " hidden"}>'
        f"alle zum Thema {escape(thema)}</button></span></div>"
        '<p class="rueckmeldung" role="status"></p>'
        f'<details id="m-{nr}"><summary>Mehr</summary><div class="inhalt">{"".join(einzel + medien)}</div>'
        "</details></div></article>")


def urlsplit_sicher(link: str) -> str:
    """Das Protokoll der Adresse; "" bei einer, die sich nicht zerlegen laesst."""
    try:
        return urlsplit(link).scheme
    except ValueError:
        return ""


def baue_seite(einst: dict, sperre) -> str:
    lokal = ie.lokal_pfad(einst)
    eingang = Path(einst.get("drive", "")) / "Ideen-Eingang"
    themen, profil_meldung = lies_themen(lokal)
    # nur lesen: aw.lies_zustand benennt eine kaputte Datei um, das bleibt Sache des Auswerters
    try:
        gruende = json.loads((lokal / "auswertung_zustand.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        gruende = {}
    if einst.get("drive") and eingang.is_dir():
        beitraege, meldungen = lies_beitraege(eingang, sperre, gruende)
    else:
        beitraege, meldungen = [], ["Der Drive-Ordner ist nicht erreichbar. Läuft Google Drive?"]
    if profil_meldung:
        meldungen = [profil_meldung, *meldungen]
    paare = aehnliche(beitraege, einst["aehnlich_hoechstens"])
    karten = "".join(karte(nr, b, themen, paare[nr], beitraege) for nr, b in enumerate(beitraege))
    genutzt = {(b["stand"] or {}).get("thema") or (b["felder"] or {}).get("thema", "") for b in beitraege}
    alle_themen = [*themen, *sorted(genutzt - set(themen) - {""})]

    def knoepfe(name: str, feld: str, werte) -> str:
        alle = "".join(f'<button type="button" data-wahl="{feld}" value="{escape(w)}">{escape(w or "alle")}'
                       "<span></span></button>" for w in ("", *werte))
        return f'<div class="zeile"><div class="was">{name}</div>{alle}</div>'

    return (
        '<!doctype html><html lang="de"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Ideen</title><link rel="stylesheet" href="/seite.css">'
        '<script src="/seite.js" defer></script></head><body><main>'
        '<header class="kopf"><div class="zeile"><h1>Ideen</h1><span class="muted" id="anzahl"></span></div>'
        + "".join(f'<p class="meldung">{escape(m)}</p>' for m in meldungen)
        + '<div class="zeile"><input id="suche" type="search" placeholder="Suchen …" aria-label="Suchen">'
        '<div class="umschalter" role="group" aria-label="Ansicht">'
        '<button type="button" data-ansicht="karten">Karten</button>'
        '<button type="button" data-ansicht="liste">Liste</button></div></div>'
        + knoepfe("Thema", "thema", alle_themen) + knoepfe("Stand", "stand", STAENDE)
        + '</header><div class="sortierung"><div class="sortier">'
        '<button type="button" data-sort="titel">Titel <span></span></button>'
        '<div class="s-konto">Konto</div>'
        '<button type="button" data-sort="thema">Thema <span></span></button>'
        '<button type="button" data-sort="stand">Stand <span></span></button>'
        '<button type="button" data-sort="datum">Datum <span></span></button>'
        f'</div></div><div class="raster">{karten}</div>'
        '<div class="leer" id="nichts" hidden>Kein Beitrag passt zu Suche und Filter.</div>'
        "</main></body></html>")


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
    werte = {"stand": STAENDE, "thema": lies_themen(ie.lokal_pfad(einst))[0]}.get(daten["feld"])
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

    def aktuelle_einst(self) -> dict:
        """Je Abruf: ein neuer Drive-Ordner aus ort.json gilt ohne Neustart."""
        return {**self.einst, **ie.oertlicher_drive(self.einst)}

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
                seite = baue_seite(self.server.aktuelle_einst(), self.server.sperre)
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
        ordner = finde_beitrag(Path(self.server.aktuelle_einst().get("drive", "")) / "Ideen-Eingang", ordner_name)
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
                status, meldung = speichere_wahl(self.server.aktuelle_einst(), self.server.sperre, roh)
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
