"""RV-4-W2-1 (#4646): Lader und Pruefer fuer die Rechner-Soll-Daten.

Laien-Ebene: Zwei Listen sagen, wie jeder Rechner sein soll und wo einer mit Grund anders ist.
Dieser Befehl liest beide Listen und meldet jede kaputte, doppelte oder unbegruendete Zeile schon
beim Laden. Der Befehl `pruefen` misst nichts an einem Rechner und vergleicht nichts. Seit W2-2 gibt es
dazu die Ist-Erhebung am eigenen Rechner (ist_lokal(), sammle(), sammler_quelltext()), seit W2-3 der Fern-Weg
zu einem anderen Rechner ueber Orca (ist_fern(): Erreichbarkeit, Klon, Fern-Terminal mit mitgesendetem Sammler)
und seit W2-4 der Befehl `abgleich`: er haelt Soll und Ist je Zeile gegeneinander, ordnet jede Abweichung einem
Eintrag der Abweichungs-Liste zu und meldet je Rechner ein Urteil. Eine unbegruendete Abweichung endet mit Fehler-Code.

Technik: lade_soll(), lade_abweichungen() und pruefe() liefern strukturierte Fehler
(Art, Datei, Rechner, id, Text), nie einen KeyError und nie einen Traceback fuer Datenfehler.
abgleich(): Reihenfolge argparse, pruefe() (Exit 5, nichts wird gemessen), "ich bin" (COMPUTERNAME oder --ich),
Messen je Rechner (eigener ist_lokal(), jeder andere ist_fern()), Vergleich im Speicher, Ausgabe. Soll-Datei,
Abweichungs-Liste und config/rechner.json werden vor der ersten Messung je einmal gelesen und durchgereicht. Strg-C an
jeder Stelle (Laden bis Ausgabe): fertig beurteilte Rechner bleiben, die uebrigen stehen als nicht messbar "abgebrochen", Exit 4.

Aufruf: python scripts/ks_abgleich_rechner.py pruefen [--soll DATEI] [--abweichungen DATEI]
        python scripts/ks_abgleich_rechner.py abgleich [--rechner NAME ... | --nur-ich] [--ich NAME]
                [--soll DATEI] [--abweichungen DATEI] [--json]
Exit (abgleich; bei mehreren Rechnern gilt die Rangfolge 5 vor 1 vor 4 vor 3 vor 0):
  0 gleich oder nur begruendete Abweichungen (Gruende und offene Anmeldungen stehen in der Ausgabe)
  1 unbegruendete Abweichung (ohne passenden Eintrag, oder Eintrag mit anderem ist)
  2 Bedienfehler (argparse, "ich bin" nicht erkennbar, unbekannter Rechner)
  3 nicht erreichbar (Orca meldet remote_runtime_unavailable)
  4 nicht messbar (Werkzeug-Fehler, kein Ergebnis, Soll ungemessen, Strg-C, Ausgabe nicht schreibbar)
  5 Daten ungueltig (es wird nichts gemessen)
`pruefen`: 0 Daten gueltig, 5 Daten ungueltig, 2 Bedienfehler (argparse).
Nur lesend: schreibt keine Datei. `pruefen` startet kein Fremdprogramm; die Ist-Erhebung (W2-2) startet lesend
winget, powershell, gh, die Anmelde-Befehle der sieben Programme (RV-6-W4: gh, claude, codex, opencode, pi, agy,
tailscale) und orca und misst autoCompactWindow zuerst aus CLAUDE_CODE_AUTO_COMPACT_WINDOW (Prozess-Umgebung),
sonst aus dem Schluessel der Einstellungs-Datei; den env-Block der Datei liest sie nicht. Eine fehlende
Einstellungs-Datei gilt als "fehlt"; andere Lesefehler und ungueltiges JSON bleiben nicht messbar. Ein gefragtes Programm
kann beim Status-Befehl seinen Zugang selbst erneuern.
model_context_window und model_auto_compact_token_limit (T6109 E9) liest sie mit tomllib aus der System-`config.toml`
unter ProgramData. Weicht der System-Wert vom Soll ab, ist er das Ist; stimmt er, gelten die abweichenden Werte der
benutzten Benutzer-`config.toml`. Ausgegeben werden nur Ganzzahlen und Typnamen.
Soll-Art `haken` (T6109): liest die Haken-Dateien und meldet je Haken "fehlt" oder "anders (Grund)", bei Codex dazu
aus den `config.toml` daneben "anders: Haken abgeschaltet"; Claude-Zeilen werden wortgleich verglichen (Grund
"Wortlaut"); ausgegeben werden nur Haken-Namen, nie ein Befehl oder
Datei-Inhalt. Die Zeile mit `ort` claude_dateien prueft so die persoenlichen Claude-Einstellungen (Ordnerliste aus
claude_haken_einrichten.ziele), nur mit Gattung und Profil-Zahl. Der Fern-Befehl traegt den Quelltext zlib-gepackt.
"""
from __future__ import annotations

import argparse
import base64
import inspect
import json
import os
import re
import sys
import time
import zlib
from dataclasses import dataclass
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
if str(WURZEL / "scripts") not in sys.path:  # plain-Import wie worker_systemzustand und ticket_sitzung
    sys.path.insert(0, str(WURZEL / "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402  (einzige Bindung; der Fenster-Pruefer verlangt sie auf Modul-Ebene)
# T6109: Haken-Liste, Marken und Benutzer-Dateien kommen aus dem Einrichter (keine zweite Liste).
from codex_haken_einrichten import (KS_MARKE, MARKEN_ADAPTER, VORGABE_DATEI, _vorhanden,  # noqa: E402
                                    codex_dateien, ks_gruppen)
from claude_haken_einrichten import (_BEKANNTE_ZEILE, _WORT, SKRIPT_MARKE,  # noqa: E402
                                     _ist_melder, ziele)  # persoenliche Claude-Dateien, Melder-Erkennung
from wurzeln import KLON_PAAR  # noqa: E402
SOLL_DATEI = WURZEL / "config" / "rechner_soll.json"
ABW_DATEI = WURZEL / "config" / "rechner_abweichungen.json"
RECHNER_DATEI = WURZEL / "config" / "rechner.json"

SOLL_AUS_KLON = "config/rechner.json:klon"
SOLL_AUS_OTELCOL = "scripts/otel_collector.py:_exe"
PFAD_ARTEN = ("ordner", "datei")
PFAD_MUSTER = re.compile(r"^[A-Za-z]:[\\/]")
UNGEMESSEN = "ungemessen:"
SCHICHTEN = ("grund", "verbund", "server")
ROLLEN = ("server", "worker")
# Bekannte Bloecke in Schichten und Rechner-Eintraegen; jeder andere Name ist ein Fehler.
# Keine Notiz-Schluessel mit fuehrendem _ (die echten Dateien haben in Schichten/Bloecken keine).
BLOECKE = ("programme", "pfade", "mcp", "routinen", "einstellungen", "anmeldungen", "ablage_ort", "zusaetze", "haken")
HAKEN_AUS_EINRICHTER = "scripts/codex_haken_einrichten.py:ks_gruppen"
HAKEN_AUS_PROJEKT = ".claude/settings.json:"
HAKEN_BENUTZER = "codex_dateien"
# Claude-Ort -> Ordner, gegen den er aufgeloest wird (papier = Hauptordner, klon = wurzeln.code_grundkopie)
HAKEN_CLAUDE_ORTE = {".claude/settings.json": "papier", "werkzeug:.claude/settings.json": "klon"}
HAKEN_GRUENDE = ("Filter", "doppelt", "Zeitgrenze", "Ort", "Skript fehlt", "Wortlaut")
HAKEN_GATTUNGEN = ("Orca-Laufordner", "Orca-Profil")
HAKEN_CLAUDE_DATEIEN = "claude_dateien"  # persoenliche Claude-Dateien (claude_haken_einrichten.ziele)
PERSOENLICH_MUSTER = re.compile(r"(Claude-Benutzer|Orca-Profil(?: [1-9][0-9]*)?): (fehlt|anders): (.+)")
FESTE_STELLEN_FELDER = ("fundstelle", "art", "grund", "quelle", "stand")

EXIT_OK = 0
EXIT_UNBEGRUENDET = 1
EXIT_BEDIENUNG = 2
EXIT_NICHT_ERREICHBAR = 3
EXIT_NICHT_MESSBAR = 4
EXIT_DATEN = 5
# Rangfolge ueber mehrere Rechner: 5 vor 1 vor 4 vor 3 vor 0 (nicht der hoehere Zahlenwert)
EXIT_RANGFOLGE = (EXIT_DATEN, EXIT_UNBEGRUENDET, EXIT_NICHT_MESSBAR, EXIT_NICHT_ERREICHBAR, EXIT_OK)

# Fehlerarten (feste Namen, damit Aufrufer und Tests nie den Text lesen muessen)
ART_DATEI = "datei"
ART_KOPF_ZWECK = "kopf_zweck"
ART_KOPF_SCHEMA = "kopf_schema"
ART_SCHICHT = "schicht"
ART_RECHNER = "rechner"
ART_RECHNER_UNBEKANNT = "rechner_unbekannt"
ART_ZEILE = "zeile"
ART_ID_DOPPELT = "id_doppelt"
ART_QUELLE = "quelle"
ART_GRUND = "grund"
ART_IST = "ist"
ART_SOLL = "soll"
ART_SOLL_NULL = "soll_null"
ART_PFAD = "pfad"
ART_FELD_FEHLT = "feld_fehlt"
ART_ABW_ID = "abweichung_id"
ART_FESTE_STELLEN = "feste_stellen"
ART_FUNDSTELLE_DOPPELT = "fundstelle_doppelt"
ART_SCHICHT_UNBEKANNT = "schicht_unbekannt"
ART_BLOCK_UNBEKANNT = "block_unbekannt"
ART_SCHLUESSEL_DOPPELT = "schluessel_doppelt"
ART_BIS = "bis"
ART_RECHNER_FEHLT = "rechner_fehlt"
ART_RECHNER_OHNE_ZEILE = "rechner_ohne_zeile"
ART_ROLLEN = "rollen"
ART_HAKEN = "haken"


@dataclass(frozen=True)
class Fehler:
    art: str
    datei: str
    rechner: str | None
    id: str | None
    text: str

    def __str__(self) -> str:
        ort = "/".join(str(t) for t in (self.rechner, self.id) if t)
        return "[%s] %s%s: %s" % (self.art, self.datei, " " + ort if ort else "", self.text)


def _text(wert) -> bool:
    """Nur ein nicht leerer String zaehlt als Angabe (null, Zahl, Leerzeichen nicht)."""
    return isinstance(wert, str) and bool(wert.strip())


def _paare_ohne_doppelte(doppelt: list):
    """object_pairs_hook: merkt doppelte Schluessel (json nimmt sonst still den letzten)."""
    def hook(paare):
        objekt: dict = {}
        for schluessel, wert in paare:
            if schluessel in objekt:
                doppelt.append(schluessel)
            objekt[schluessel] = wert
        return objekt
    return hook


def _lese(pfad, fehler: list):
    name = Path(pfad).name
    doppelt: list = []
    try:
        daten = json.loads(Path(pfad).read_text(encoding="utf-8"), object_pairs_hook=_paare_ohne_doppelte(doppelt))
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:  # RecursionError: tief verschachteltes JSON darf nicht als Traceback (Exit 1, "unbegruendet") enden
        fehler.append(Fehler(ART_DATEI, name, None, None, "nicht lesbar: " + type(exc).__name__))
        return None
    for schluessel in doppelt:
        fehler.append(Fehler(ART_SCHLUESSEL_DOPPELT, name, None, schluessel, "JSON-Schluessel doppelt"))
    if not isinstance(daten, dict):
        fehler.append(Fehler(ART_DATEI, name, None, None, "Wurzel ist kein Objekt"))
        return None
    return daten


def _kopf(daten: dict, name: str, fehler: list) -> None:
    if not _text(daten.get("_zweck")):
        fehler.append(Fehler(ART_KOPF_ZWECK, name, None, None, "_zweck fehlt oder ist leer"))
    schema = daten.get("_schema")
    if type(schema) is not int or schema != 1:
        fehler.append(Fehler(ART_KOPF_SCHEMA, name, None, None, "_schema muss die Zahl 1 sein"))


def _bloecke(teil):
    """Zeilen aus Block-Listen, nie Rollen-Metadaten; fehlerhafte Formen werden uebersprungen."""
    if isinstance(teil, dict):
        for block, liste in teil.items():
            if block != "rollen" and isinstance(liste, list):
                yield from liste


def soll_zeilen(soll: dict, rechner: str) -> list:
    """Grund + verbund + (nur mit Server-Rolle) server + eigene Rechner-Bloecke."""
    schichten = soll.get("schichten")
    alle = soll.get("rechner")
    eintrag = alle.get(rechner) if isinstance(alle, dict) else None
    rollen = eintrag.get("rollen", []) if isinstance(eintrag, dict) else []
    zeilen = []
    if isinstance(schichten, dict):
        for schicht in SCHICHTEN:
            if schicht == "server" and not (isinstance(rollen, list) and "server" in rollen):
                continue
            zeilen += list(_bloecke(schichten.get(schicht)))
    zeilen += list(_bloecke(eintrag))
    return [z for z in zeilen if isinstance(z, dict)]


class _RechnerDaten:
    """config/rechner.json, erst beim ersten Bedarf gelesen; ein Lesefehler wird einmal gemeldet."""

    def __init__(self, pfad, fehler: list):
        self.pfad = pfad
        self.fehler = fehler
        self.geladen = False
        self.daten = None

    def holen(self):
        if not self.geladen:
            self.geladen = True
            try:
                try:
                    from scripts.runner_namen import lade_rechner
                except ImportError:  # Aufruf als `python scripts/ks_abgleich_rechner.py`
                    sys.path.insert(0, str(WURZEL))
                    from scripts.runner_namen import lade_rechner
                self.daten = lade_rechner(self.pfad)
            except ValueError as exc:
                self.fehler.append(Fehler(ART_DATEI, Path(self.pfad).name, None, None, str(exc)))
            except RecursionError:  # tief verschachteltes JSON: lade_rechner() faengt es nicht; nur der feste Text, kein Traceback
                self.fehler.append(Fehler(ART_DATEI, Path(self.pfad).name, None, None, "nicht lesbar: RecursionError"))
        return self.daten


def _soll_null(z: dict, name: str, rechner, fehler: list) -> None:
    quelle = z.get("quelle")
    if _text(quelle) and not quelle.startswith(UNGEMESSEN):
        fehler.append(Fehler(ART_SOLL_NULL, name, rechner, z["id"],
                             "Wert null ohne 'ungemessen:' in quelle"))


def _pfad_zeile(z: dict, name: str, rechner, rd: _RechnerDaten, fehler: list) -> None:
    zid = z["id"]

    def melde(text):
        fehler.append(Fehler(ART_PFAD, name, rechner, zid, text))

    if not zid.startswith("pfad:"):
        melde("id beginnt nicht mit 'pfad:'")
    if z.get("art") not in PFAD_ARTEN:
        melde("art muss ordner oder datei sein")
    hat_soll, hat_aus = "soll" in z, "soll_aus" in z
    if hat_soll and hat_aus:
        melde("soll und soll_aus zugleich")
    elif not hat_soll and not hat_aus:
        melde("weder soll noch soll_aus")
    elif hat_aus:
        if z["soll_aus"] == SOLL_AUS_OTELCOL:
            pass  # zweiter erlaubter Wert; braucht keinen Rechner (scripts/otel_collector.py:_exe)
        elif z["soll_aus"] != SOLL_AUS_KLON:
            melde("soll_aus nur '%s' oder '%s' erlaubt" % (SOLL_AUS_KLON, SOLL_AUS_OTELCOL))
        elif rechner is None:
            melde("soll_aus braucht einen Rechner")
        else:
            daten = rd.holen()
            if daten is not None:
                klon = daten.get(rechner, {}).get("klon") if isinstance(daten.get(rechner), dict) else None
                if not _text(klon):
                    melde("soll_aus: kein klon fuer diesen Rechner in config/rechner.json")
                elif not PFAD_MUSTER.match(klon):
                    melde("soll_aus: klon ist kein Pfad mit Laufwerksbuchstabe")
    elif z["soll"] is None:
        _soll_null(z, name, rechner, fehler)
    elif not (_text(z["soll"]) and PFAD_MUSTER.match(z["soll"])):
        melde("soll muss ein Pfad mit Laufwerksbuchstabe sein")


def _haken_teile(befehl, marken):
    """(Name, Skript-Pfad, Argumente) eines Haken-Befehls: das erste Wort (auch in Anfuehrungszeichen), das eine der
    `marken` traegt, ist das Skript, dahinter die Argumente; was davor steht (Programm, Optionen) zaehlt nicht.
    None, wenn sich der Befehl nicht so zerlegen laesst.
    Name: Marken-Adapter = "marke", Einstieg (.py) = erstes Argument (Ziel), sonst Skript-Name ohne Endung.
    Der Quelltext wird mitgesendet (sammler_quelltext()): nur Standardbibliothek."""
    import re
    text = str(befehl).replace("\\", "/")
    if text.count('"') % 2:
        return None
    for wort in re.finditer(r'(?:"[^"]*"|[^\s"])+', text):
        pfad = wort.group().replace('"', "")
        if any(m in pfad for m in marken):
            break
    else:
        return None
    argumente = text[wort.end():].strip()
    datei = pfad.rsplit("/", 1)[-1]
    if datei == "absender_marke_adapter.py":
        name = "marke"
    elif datei.endswith(".py"):
        name = argumente.split()[0] if argumente else ""
    else:
        name = datei.rsplit(".", 1)[0]
    return name, pfad, argumente


def _haken_erwartet(gruppen, marken):
    """Erwartete Haken aus Ereignis -> Gruppen; nur Eintraege, deren Befehl eine der `marken` traegt."""
    erwartet = []
    for ereignis, liste in gruppen.items():
        for gruppe in liste:
            for h in gruppe.get("hooks", []):
                befehl = str(h.get("command", "")).replace("\\", "/")
                teile = _haken_teile(befehl, marken) if any(m in befehl for m in marken) else None
                if teile is None:
                    continue
                name, pfad, argumente = teile
                erwartet.append({"name": name, "ereignis": ereignis, "filter": gruppe.get("matcher"), "pfad": pfad,
                                 "argumente": argumente, "zeitgrenze": h.get("timeout")})
    return erwartet


def _haken_frage(z):
    """Frage fuer sammle() aus einer Haken-Zeile. Rueckgabe (Frage, None) oder (None, Fehlertext ohne Datei-Inhalt).
    Die Erwartung kommt beim Aufruf aus `erwartet_aus`: Codex aus ks_gruppen(), Claude aus der eigenen
    Projekt-Datei (nur die Eintraege mit diesem Skript)."""
    quelle, ort = z.get("erwartet_aus"), z.get("ort")
    if not (_text(quelle) and _text(ort)):
        return None, "ort und erwartet_aus muessen Text sein"
    if z.get("soll") != "vorhanden":
        return None, "soll muss 'vorhanden' sein"
    if quelle == HAKEN_AUS_EINRICHTER:
        if z.get("auch_suchen_in") != HAKEN_BENUTZER:
            return None, "auch_suchen_in muss '%s' sein" % HAKEN_BENUTZER
        marken = [KS_MARKE, MARKEN_ADAPTER]
        erwartet = _haken_erwartet(ks_gruppen("x/" + KS_MARKE), marken)
        for e in erwartet:  # der Pfad entsteht erst am Zielgeraet: nur der Skript-Name geht mit
            e["skript"], e["pfad"] = e["pfad"].rsplit("/", 1)[-1], None
        basis = "klon"
    elif quelle.startswith(HAKEN_AUS_PROJEKT):
        skript = quelle[len(HAKEN_AUS_PROJEKT):]
        if ort not in (*HAKEN_CLAUDE_ORTE, HAKEN_CLAUDE_DATEIEN) or "auch_suchen_in" in z or not skript:
            return None, "Claude-Haken: unbekannter ort, auch_suchen_in oder leeres Skript"
        marken = ["scripts/hooks/" + skript]
        try:
            daten = json.loads((WURZEL / ".claude" / "settings.json").read_text(encoding="utf-8"))
            erwartet = _haken_erwartet(daten["hooks"], marken)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:  # Lesegrenze
            return None, "Projekt-Datei nicht lesbar (%s)" % type(exc).__name__
        # Claude fuehrt zwei Zeilen nur bei gleichem Wortlaut einmal aus: der rohe Text reist als Erwartung mit.
        roh = [(ereignis, h["command"]) for ereignis, gruppen in daten["hooks"].items()
               for gruppe in gruppen for h in gruppe.get("hooks", [])
               if any(m in str(h.get("command", "")).replace("\\", "/") for m in marken)]
        for e in erwartet:
            e["skript"] = skript
            e["wortlaut"] = [befehl for ereignis, befehl in roh if ereignis == e["ereignis"]]
        basis, ort = HAKEN_CLAUDE_ORTE.get(ort, "persoenlich"), None
    else:
        return None, "erwartet_aus unbekannt"
    if not erwartet:
        return None, "kein erwarteter Haken in %s" % quelle
    return {"id": z["id"], "ort": ort, "basis": basis, "benutzer": quelle == HAKEN_AUS_EINRICHTER,
            "klon": list(KLON_PAAR), "marken": marken, "erwartet": erwartet}, None


def _soll_zeile(z, block: str, name: str, rechner, rd: _RechnerDaten, fehler: list) -> None:
    if not isinstance(z, dict):
        fehler.append(Fehler(ART_ZEILE, name, rechner, None, "Zeile in %s ist kein Objekt" % block))
        return
    zid = z.get("id")
    if not _text(zid):
        fehler.append(Fehler(ART_ZEILE, name, rechner, None, "id fehlt oder ist leer in %s" % block))
        return
    if not _text(z.get("quelle")):
        fehler.append(Fehler(ART_QUELLE, name, rechner, zid, "quelle fehlt oder ist leer"))
    if block == "pfade":
        _pfad_zeile(z, name, rechner, rd, fehler)
        return
    if zid.startswith("pfad:"):
        fehler.append(Fehler(ART_PFAD, name, rechner, zid, "id 'pfad:' nur im Block pfade"))
    if zid.startswith("haken:") != (block == "haken"):
        fehler.append(Fehler(ART_HAKEN, name, rechner, zid, "id 'haken:' und Block haken gehoeren zusammen"))
    elif block == "haken":
        hinweis = _haken_frage(z)[1]
        if hinweis is not None:
            fehler.append(Fehler(ART_HAKEN, name, rechner, zid, hinweis))
    if "soll_aus" in z:
        fehler.append(Fehler(ART_SOLL, name, rechner, zid, "soll_aus nur in Pfad-Zeilen"))
    if "soll" not in z:
        fehler.append(Fehler(ART_SOLL, name, rechner, zid, "Feld soll fehlt"))
    elif z["soll"] is None:
        _soll_null(z, name, rechner, fehler)
    elif not (_text(z["soll"]) or type(z["soll"]) is int):
        fehler.append(Fehler(ART_SOLL, name, rechner, zid, "soll muss nicht leerer Text oder ganze Zahl sein"))


def lade_soll(pfad=SOLL_DATEI, rechner_pfad=RECHNER_DATEI):
    """Liest die Soll-Datei; Rueckgabe (Daten oder None, Liste von Fehler)."""
    soll, fehler, _ = _lade_soll(pfad, _RechnerDaten(rechner_pfad, []))
    return soll, fehler


def _lade_soll(pfad, rd: _RechnerDaten):
    """Wie lade_soll, dazu ob die Soll-Datei selbst strukturell kaputt ist (nicht config/rechner.json).
    `rd` (config/rechner.json, einmal gelesen und gemerkt) wird vom Aufrufer gestellt, damit abgleich() die Datei
    nur einmal liest; ein Lesefehler der rechner.json landet in den Fehlern dieses Aufrufs."""
    fehler: list = []
    name = Path(pfad).name
    soll = _lese(pfad, fehler)
    if soll is None:
        return None, fehler, True
    _kopf(soll, name, fehler)
    rd.fehler = fehler
    schichten = soll.get("schichten")
    rechner = soll.get("rechner")
    braucht_server = isinstance(rechner, dict) and any(
        isinstance(eintrag, dict) and isinstance(eintrag.get("rollen"), list)
        and "server" in eintrag["rollen"] for eintrag in rechner.values()
    )
    if isinstance(schichten, dict):
        for schicht in schichten:
            if schicht not in SCHICHTEN:
                fehler.append(Fehler(ART_SCHICHT_UNBEKANNT, name, None, str(schicht), "unbekannte Schicht"))
    for schicht in SCHICHTEN:
        if schicht == "server" and not braucht_server and (not isinstance(schichten, dict) or schicht not in schichten):
            continue  # optional, solange kein Rechner die Server-Rolle traegt
        teil = schichten.get(schicht) if isinstance(schichten, dict) else None
        if not isinstance(teil, dict):
            fehler.append(Fehler(ART_SCHICHT, name, None, schicht, "Schicht fehlt oder ist kein Objekt"))
            continue
        for block, liste in teil.items():
            if block not in BLOECKE:
                fehler.append(Fehler(ART_BLOCK_UNBEKANNT, name, None, str(block), "unbekannter Block in " + schicht))
                continue
            if not isinstance(liste, list):
                fehler.append(Fehler(ART_ZEILE, name, None, None, "%s/%s ist keine Liste" % (schicht, block)))
                continue
            for z in liste:
                _soll_zeile(z, block, name, None, rd, fehler)
    if not isinstance(rechner, dict) or not rechner:
        fehler.append(Fehler(ART_RECHNER, name, None, None, "rechner fehlt oder ist leer"))
        return soll, fehler, True
    for rname, bloecke in rechner.items():
        if not isinstance(bloecke, dict):
            fehler.append(Fehler(ART_RECHNER, name, rname, None, "Rechner-Eintrag ist kein Objekt"))
            continue
        for block, liste in bloecke.items():
            if block == "rollen":
                if (not isinstance(liste, list) or not liste
                        or any(not isinstance(rolle, str) or rolle not in ROLLEN for rolle in liste)
                        or len(set(liste)) != len(liste)):
                    fehler.append(Fehler(ART_ROLLEN, name, rname, "rollen",
                                         "rollen muss eine nicht leere Liste aus server und worker ohne Doppelte sein"))
                continue
            if block not in BLOECKE:
                fehler.append(Fehler(ART_BLOCK_UNBEKANNT, name, rname, str(block), "unbekannter Block"))
                continue
            if not isinstance(liste, list):
                fehler.append(Fehler(ART_ZEILE, name, rname, None, "%s ist keine Liste" % block))
                continue
            for z in liste:
                _soll_zeile(z, block, name, rname, rd, fehler)
        gesehen: set = set()
        doppelt: set = set()
        for z in soll_zeilen(soll, rname):
            if _text(z.get("id")):
                (doppelt if z["id"] in gesehen else gesehen).add(z["id"])
        for zid in sorted(doppelt):
            fehler.append(Fehler(ART_ID_DOPPELT, name, rname, zid, "id doppelt"))
        if not soll_zeilen(soll, rname):  # ein Rechner ohne jede Soll-Zeile waere "gleich" aus Leere (Messfehler ist nie Urteil)
            fehler.append(Fehler(ART_RECHNER_OHNE_ZEILE, name, rname, None, "Rechner ohne Soll-Zeile"))
    # Nur Fehler, die dieser Lader selbst an Schichten und Rechnern fand; Lesefehler der rechner.json sind ART_DATEI.
    return soll, fehler, any(f.art in (ART_SCHICHT, ART_RECHNER) for f in fehler)


def _abweichung(e, rname: str, name: str, soll_ids, gesehen: set, fehler: list) -> None:
    if not isinstance(e, dict):
        fehler.append(Fehler(ART_ZEILE, name, rname, None, "Eintrag ist kein Objekt"))
        return
    eid = e.get("id")
    for feld in ("id", "ist", "grund", "quelle", "bis"):
        if feld not in e:
            fehler.append(Fehler(ART_FELD_FEHLT, name, rname, eid if _text(eid) else None, "Feld %s fehlt" % feld))
    if "id" in e and not _text(eid):
        fehler.append(Fehler(ART_ABW_ID, name, rname, None, "id leer oder kein Text"))
    for feld, art in (("ist", ART_IST), ("grund", ART_GRUND), ("quelle", ART_QUELLE)):
        if feld in e and not _text(e[feld]):
            fehler.append(Fehler(art, name, rname, eid if _text(eid) else None, "%s leer oder kein Text" % feld))
    if "bis" in e and e["bis"] is not None and not _text(e["bis"]):
        fehler.append(Fehler(ART_BIS, name, rname, eid if _text(eid) else None, "bis muss null oder nicht leerer Text sein"))
    if not _text(eid):
        return
    if eid in gesehen:
        fehler.append(Fehler(ART_ID_DOPPELT, name, rname, eid, "Abweichung doppelt"))
    gesehen.add(eid)
    if soll_ids is not None and eid not in soll_ids:
        fehler.append(Fehler(ART_ABW_ID, name, rname, eid, "zeigt auf keine Soll-Zeile"))


def _feste_stellen(daten: dict, name: str, fehler: list) -> None:
    stellen = daten.get("feste_stellen")
    if not isinstance(stellen, list):
        fehler.append(Fehler(ART_FESTE_STELLEN, name, None, None, "feste_stellen fehlt oder ist keine Liste"))
        return
    gesehen: set = set()
    for i, s in enumerate(stellen):
        if not isinstance(s, dict):
            fehler.append(Fehler(ART_FESTE_STELLEN, name, None, "#%d" % i, "Eintrag ist kein Objekt"))
            continue
        fund = s.get("fundstelle")
        kennung = fund if _text(fund) else "#%d" % i
        for feld in FESTE_STELLEN_FELDER:
            if not _text(s.get(feld)):
                fehler.append(Fehler("fs_" + feld, name, None, kennung, "%s fehlt oder ist leer" % feld))
        if _text(fund):
            if fund in gesehen:
                fehler.append(Fehler(ART_FUNDSTELLE_DOPPELT, name, None, fund, "fundstelle doppelt"))
            gesehen.add(fund)


def lade_abweichungen(pfad=ABW_DATEI, soll=None):
    """Liest die Abweichungs-Liste; mit `soll` (geladene Soll-Daten) auch Rechner und id gegenpruefen."""
    fehler: list = []
    name = Path(pfad).name
    abw = _lese(pfad, fehler)
    if abw is None:
        return None, fehler
    _kopf(abw, name, fehler)
    rechner = abw.get("rechner")
    if not isinstance(rechner, dict):
        fehler.append(Fehler(ART_RECHNER, name, None, None, "rechner fehlt oder ist kein Objekt"))
    else:
        soll_rechner = soll.get("rechner") if isinstance(soll, dict) else None
        namen = set(soll_rechner) if isinstance(soll_rechner, dict) else None
        for rname, eintraege in rechner.items():
            if namen is not None and rname not in namen:
                fehler.append(Fehler(ART_RECHNER_UNBEKANNT, name, rname, None, "Rechner steht nicht in der Soll-Datei"))
                continue
            if not isinstance(eintraege, list):
                fehler.append(Fehler(ART_ZEILE, name, rname, None, "Eintraege sind keine Liste"))
                continue
            soll_ids = None
            if namen is not None:
                soll_ids = {z["id"] for z in soll_zeilen(soll, rname) if _text(z.get("id"))}
            gesehen: set = set()
            for e in eintraege:
                _abweichung(e, rname, name, soll_ids, gesehen, fehler)
        for rname in sorted(namen or ()):
            if rname not in rechner:
                fehler.append(Fehler(ART_RECHNER_FEHLT, name, rname, None, "Rechner steht nicht in der Abweichungs-Liste"))
    _feste_stellen(abw, name, fehler)
    return abw, fehler


def _lade_alles(soll_pfad, abw_pfad, rd: _RechnerDaten, rechner_json_pflicht: bool = False):
    """Beide Dateien und (bei Bedarf) config/rechner.json je genau einmal lesen. Rueckgabe (Soll, Abweichungen, Fehler);
    Soll und Abweichungen sind None, wenn die Datei nicht lesbar war; Fehler leer = Daten gueltig.
    `rechner_json_pflicht` (abgleich, W2-4 Nachtrag g): config/rechner.json wird immer vor der ersten Messung gelesen und
    geprueft, nicht erst bei einer soll_aus-Zeile; fehlt oder ist sie kaputt, ist das ein Datenfehler."""
    soll, fehler_soll, kaputt = _lade_soll(soll_pfad, rd)
    if rechner_json_pflicht and soll is not None:
        rd.fehler = fehler_soll  # derselbe Fehler-Behaelter wie beim Lesen in _pfad_zeile (einmal gelesen, einmal gemeldet)
        rd.holen()
    # Ohne lesbare Schichten und Rechner waeren die Gegenpruefungen der Abweichungen nur Folgefehler.
    # Eine unlesbare config/rechner.json schaltet sie nicht ab; die Herkunft haengt nicht am Dateinamen.
    abw, fehler_abw = lade_abweichungen(abw_pfad, None if kaputt else soll)
    return soll, abw, fehler_soll + fehler_abw


def pruefe(soll_pfad=SOLL_DATEI, abw_pfad=ABW_DATEI, rechner_pfad=RECHNER_DATEI) -> list:
    """Alle Fehler beider Dateien (und der gebrauchten config/rechner.json); leer = Daten gueltig."""
    return _lade_alles(soll_pfad, abw_pfad, _RechnerDaten(rechner_pfad, []))[2]


# --------------------------------------------------------------------------- #
# RV-4-W2-2: Ist-Erhebung am eigenen Rechner (nur lesend, kein Vergleich, kein Urteil)
# --------------------------------------------------------------------------- #
def orca_befehl_bestand():
    """Befehl fuer `orca` ueber den Suchweg des Bestands: KS_ORCA_BIN, dann PATH, dann
    %LOCALAPPDATA%/Programs/orca/resources/bin/orca.exe (herzschlag._orca_weg @ scripts/herzschlag.py:129-150,
    Gegenstueck cockpit_takt_start.orca_fuer_kind). Wirft bei kaputtem KS_ORCA_BIN; der Aufrufer macht daraus
    "nicht messbar"."""
    import herzschlag
    return list(herzschlag._orca_weg())
IST_MARKE = "KS_ABGLEICH_IST"


# Ein Kindprogramm starten, ohne Zeitkappe, aber mit Strg-C unterbrechbar. Rueckgabe (Exit-Code, stdout als Text; ""
# ohne Ausgabe). subprocess.run blockiert unter Windows im Lesen und Warten, Strg-C kaeme erst an, wenn das Kind endet
# (gemessen 2026-12-23). Hier liest und wartet ein Daemon-Faden, der Hauptfaden schaut alle 0,1 s nach (nur Takt, kein
# Abbruch nach Zeit). Bei jeder Ausnahme im Hauptfaden (auch Strg-C) wird das Kind beendet; unter Windows beendet
# vorher `taskkill /T` den ganzen Baum (auch Enkel hinter `.cmd`-Startern), und fehlt `taskkill` oder kommt ein zweites
# Strg-C, endet das direkte Kind trotzdem. Kein with und kein
# stdout.close() im Abbruch: haelt ein Enkel-Prozess das Rohr, wuerde das Schliessen neben dem lesenden Faden blockieren.
# `umgebung` geht als env an das Kind (None = wie heute geerbt); `mit_fehlerstrom=True` lenkt stderr in stdout (beide
# Stroeme zusammen im Speicher), sonst bleibt stderr DEVNULL.
# Der Quelltext dieser Funktion wird mitgesendet (sammler_quelltext()): nur Standardbibliothek und verborgen_kwargs.
def _kind(argv, mit_ausgabe, umgebung=None, mit_fehlerstrom=False):
    import os
    import subprocess
    import threading
    p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if mit_ausgabe else subprocess.DEVNULL,
                         stderr=subprocess.STDOUT if mit_fehlerstrom else subprocess.DEVNULL,
                         env=umgebung, **verborgen_kwargs())
    roh, fehl = [b""], []

    def lies():
        try:
            if mit_ausgabe:
                roh[0] = p.stdout.read()
            p.wait()
        except BaseException as e:
            fehl.append(e)

    f = threading.Thread(target=lies, daemon=True)
    try:
        f.start()
        while f.is_alive():
            f.join(0.1)
        if fehl:
            raise fehl[0]
    except BaseException:
        try:
            if os.name == "nt":
                try:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, **verborgen_kwargs())
                except OSError:
                    pass
        finally:
            p.kill()
            p.wait()
        raise
    return p.returncode, roh[0].decode("utf-8", "replace")


# Ist-Sammler fuer zehn Soll-Arten (Programme, Befehle, Aufgaben, Einstellung, Ablage-Ort, Pfade, Anmeldungen fuer
# sieben Programme, Pakete, Runner-Dienste, Haken).
#
# Laien-Ebene: Fragt den Rechner, auf dem er laeuft, was dort wirklich da ist, und schreibt nur auf, was er
# sieht; er urteilt nicht.
# Technik: Der Quelltext dieser Funktion wird im Fern-Weg (ist_fern(), W2-3) mitgesendet, davor der von _kind();
# sie darf deshalb nur Namen aus dem Klon (`wurzel`, Vorgabe: Arbeitsverzeichnis) und der Standardbibliothek benutzen,
# nie Namen dieser Datei ausser `verborgen_kwargs`, `_kind`, `_haken_teile`, `_vorhanden`, `codex_dateien` (samt
# `VORGABE_DATEI` und `Path`), `ziele` und den HINWEIS-Konstanten, die sammler_quelltext() vor die Funktion setzt.
# `fragen` kommt vom Aufrufer (`fragen_aus_soll()`): programme [ID], befehle [Name], aufgaben [Name],
# pfade [{id, art, pfad}], einstellungen [{id, ort, schluessel}], ablage (bool), anmeldung [Programm-Name],
# pakete [{id, pakete: [{name, pin}]}] (RV-6-W2 E4), runner [{id, namen}] (RV-6-W2 E5; fehlt der Schluessel, wird
# keine Runner-Zeile gemessen; eine leere Namen-Liste ergibt "vorhanden" ohne Aufruf).
# Befehle: `shutil.which(name)` (Standardbibliothek, kein Unterprozess) ergibt "vorhanden" oder "fehlt".
# Pakete (RV-6-W2 E4): erst die Interpreter-Pruefung (`shutil.which("python")`; leer oder nach normcase(realpath())
# eine andere Datei als `sys.executable`: nicht messbar mit festem Hinweis), dann je Paket
# `importlib.metadata.version()` (Standardbibliothek, kein Unterprozess). Ist "vorhanden" oder "fehlt: a, b;
# anders: c 1.2, d" (erst fehlt, dann anders, je in Frage-Reihenfolge; eine Version erscheint nur, wenn sie aus
# [0-9A-Za-z.+!-] besteht). "Paket nicht gefunden" heisst fehlt; jeder andere Fehler und eine Version, die kein Text
# ist, machen die Zeile nicht messbar, nur mit dem Typnamen. Ein Fehler bleibt auf diese Zeile begrenzt.
# Pfad `pfad:otelcol` (Frage mit soll_aus = scripts/otel_collector.py:_exe): `otel_collector` aus dem Klon importieren,
# `_exe()` rufen, Pfad mit `os.stat` pruefen; fehlt `config/otel_collector.yaml` im Klon, wird ohne Import nicht messbar
# gemeldet. Fuer den Import steht `KS_MAIN_ROOT` auf dem Klon und wird danach exakt wiederhergestellt (vorheriger Wert,
# oder wieder nicht gesetzt); Ladefehler (auch SystemExit) sind nicht messbar, nur der Typname im Hinweis.
# Einstellung: CLAUDE_CODE_AUTO_COMPACT_WINDOW aus der Prozess-Umgebung gewinnt (gesetzt und nicht leer, dort
# ueber lese_schwelle() aus kontext_fuellstand gelesen; ungueltige Form ist nicht messbar); sonst der Schluessel
# autoCompactWindow der Einstellungs-Datei unveraendert als Ist (int, Text, bool; nur andere Typen sind nicht
# messbar; der env-Block der Datei wird nie gelesen). Der Leser wird erst im Umgebungs-Zweig importiert, damit ein
# alter Klon ohne ihn die Datei weiter misst. Eine fehlende Einstellungs-Datei gilt als "fehlt";
# andere Lesefehler und ungueltiges JSON bleiben nicht messbar. Erlaubt sind nur die drei fest genannten Schluessel.
# Codex-Fenstergroesse (T6109 E9; model_context_window, model_auto_compact_token_limit; Frage mit `soll`): TOML aus
# `ort` (%ProgramData%) und aus der `config.toml` neben jeder Datei aus codex_dateien(), mit oder ohne BOM. Ist = Wert
# der System-Datei, ohne ihn "fehlt"; weicht er von `soll` ab, bleibt er das Ist. Stimmt er, ist ein einziger
# abweichender Benutzer-Wert das Ist, mehrere verschiedene sind ein Text (als Text sortiert, ", "). Nur Ganzzahlen
# und Typnamen. Unlesbar, kein TOML, gesperrter Ordner, Python ohne tomllib und leeres ProgramData: nicht messbar.
# Rueckgabe: Liste je Frage genau ein Eintrag {id, ist, lage, hinweis}: lage "gemessen" (ist ist der Wert)
# oder "nicht_messbar" (ist None, hinweis nennt die Ursache ohne Fremdinhalt). Ein Messfehler ist nie
# "fehlt". Auf stderr steht je Schritt eine Zeile KS_ABGLEICH_SCHRITT. Keine Zeitkappe, stdin geschlossen,
# Kindprogramme ueber _kind() (mit Strg-C unterbrechbar).
# Runner (RV-6-W2 E5): ein `powershell.exe`-Aufruf ueber _kind (ohne Fenster), Kommando ohne Daten aus der Frage:
# Get-Service -Name 'actions.runner.*', Vergleich mit dem Namensteil nach dem letzten Punkt, ohne Gross/klein.
# Gemessen nur bei Exit 0, Schlussmarke KS_RUNNER_ENDE als letzter Zeile und davor nur Zeilen mit `actions.runner.`;
# sonst nicht messbar, nie "fehlt" und nie "vorhanden". Ist "vorhanden" oder "fehlt: <Namen sortiert>"; Dienste
# ausserhalb der Frage werden nicht gemeldet; kein Laufzustand, kein Programmausgabe-Text im Hinweis.
# Eine leere Namensliste (RV-6-W2 E5b: Rechner mit bewusst keinen Runnern) ist ohne Aufruf "vorhanden" mit Lage
# gemessen, lokal wie fern.
# Haken (T6109; `haken` [{id, ort, basis, benutzer, klon, marken, erwartet}], fehlt der Schluessel: keine Zeile):
# liest die Soll-Datei (Codex: System-Datei aus `ort`; Claude: `.claude/settings.json` im Hauptordner oder im
# Werkzeug-Klon) und bei `benutzer` die Dateien aus codex_dateien(), in denen kein KS-Haken stehen darf. Ist
# "vorhanden" oder Teile "fehlt: a, b[ (Datei fehlt)]", "anders: a (Grund)" und "anders: unbekannter KS-Haken"
# (KS-Eintrag mit nicht erwartetem Namen), bei Orca-Dateien mit Gattung davor. Claude (nicht `benutzer`): statt `Ort`
# zaehlt der rohe Befehlstext gegen `wortlaut` der Erwartung (jede Abweichung: `Wortlaut`, auch eine nicht zerlegbare
# Zeile); der Befehlstext wird nie ausgegeben. Nur Codex (`benutzer`): ist je
# Benutzer-Ordner die Tabelle `[features]` aus System- und Benutzer-`config.toml` gemischt (der Benutzer-Wert
# ersetzt denselben Schluessel), darin `hooks` vor `codex_hooks`, sonst an; ist der Wert false, kommt
# "anders: Haken abgeschaltet" dazu (je Gattung einmal); eine unlesbare `config.toml` dort ist nicht messbar.
# Lesefehler, fremde Form (auch `command` ohne Text; Codex: nicht zerlegbarer KS-Befehl), gesperrter Ordner und
# unbestimmbarer Ort (auch: Hauptordner waere der Werkzeug-Klon) sind nicht messbar, nie "fehlt".
# Klon-Orte (T6109 E6; ohne `ticket_sitzung`, das `psutil` verlangt): KS_FREMD_ABLAGE gilt zuerst, sonst Vorrang wie
# wurzeln.grundkopie_ort (der Einrichter): der Klon in der abgeleiteten Ablage; `<KS_SYSTEM_ORT>/ks-bau/_haupt` nur,
# wenn allein er ein Klon ist. Hauptordner ebenso: `<KS_SYSTEM_ORT>/kalter-stern/_haupt` nur ohne Klon in
# `<KS_SYSTEM_ORT>/Bau_System`, sonst wurzeln.systemorte() (KS_MAIN_ROOT/MAIN_ROOT gehen vor).
# Persoenliche Claude-Dateien (`basis` persoenlich): je Datei aus ziele() wie Claude, Skript im Werkzeug-Klon; Ist
# "vorhanden" oder je Datei "<Gattung>[ <Zahl>]: fehlt: ...[ (Datei fehlt)]" bzw. "...: anders: ... (Grund)". Als
# Eintrag zaehlt nur, was _ist_melder() des Einrichters als Melder erkennt.
def sammle(fragen, wurzel=None):
    import json
    import os
    import shutil
    import stat
    import sys
    import types

    wurzel = os.getcwd() if wurzel is None else str(wurzel)
    scripts = os.path.join(wurzel, "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    # Beleg: docs/belege/rechnerverbund/rv4_w2/bau_schritt0.md (a): `winget list` ohne Treffer = Exit 0x8A150014
    NICHTS_GEFUNDEN = 0x8A150014
    ergebnis = []

    def schritt(text):
        s = sys.stderr  # fehlt (None) oder zu: nichts schreiben (print mit file=None schriebe nach stdout)
        if s is None or getattr(s, "closed", False):
            return
        try:
            print("KS_ABGLEICH_SCHRITT " + text, file=s, flush=True)
        except Exception:  # Anzeige-Grenze: ein Schreibfehler stoert das Messen nie; Strg-C geht durch
            pass

    def zeile(zid, ist, hinweis=None):
        ergebnis.append({"id": zid, "ist": ist, "lage": "gemessen" if ist is not None else "nicht_messbar",
                         "hinweis": hinweis})

    def nicht_messbar(ids, hinweis):
        for zid in ids:
            zeile(zid, None, hinweis)

    programme = list(fragen["programme"])
    if programme:
        ids = ["programm:" + p for p in programme]
        try:
            teil = []
            for pid in programme:
                schritt("winget list " + pid)
                code, text = _kind(["winget", "list", "--id", pid, "--exact", "--accept-source-agreements",
                                   "--disable-interactivity"], True)
                if code == 0:
                    spalten = [t.casefold() for z in text.splitlines() for t in z.split()]
                    if pid.casefold() not in spalten:
                        raise ValueError("winget Exit 0 ohne die ID als eigene Spalte")
                    teil.append(("programm:" + pid, "vorhanden"))
                elif (code & 0xFFFFFFFF) == NICHTS_GEFUNDEN:
                    teil.append(("programm:" + pid, "fehlt"))
                else:
                    raise ValueError("winget Exit %d unbekannt" % code)
            for zid, ist in teil:
                zeile(zid, ist)
        except OSError:
            nicht_messbar(ids, "winget nicht startbar")
        except ValueError as exc:
            nicht_messbar(ids, str(exc))

    for name in fragen.get("befehle", []):
        zid = "befehl:" + name
        schritt("Befehl " + name)
        try:
            gefunden = shutil.which(name)  # Standardbibliothek, kein Unterprozess
        except (OSError, ValueError) as exc:
            zeile(zid, None, "Befehl nicht pruefbar (%s)" % type(exc).__name__)
            continue
        zeile(zid, "fehlt" if gefunden is None else "vorhanden")

    pakete = fragen.get("pakete", [])
    if pakete:
        import importlib.metadata  # Standardbibliothek, kein Unterprozess
        import re
    for f in pakete:
        zid = f["id"]
        schritt("Pakete " + zid)
        try:
            im_path = shutil.which("python")
        except (OSError, ValueError) as exc:
            zeile(zid, None, "Interpreter nicht pruefbar (%s)" % type(exc).__name__)
            continue
        if im_path is None or (os.path.normcase(os.path.realpath(im_path))
                               != os.path.normcase(os.path.realpath(sys.executable))):
            zeile(zid, None, "laufender Interpreter ist nicht das python im PATH")
            continue
        fehlt, anders, fehler = [], [], None
        for paket in f["pakete"]:
            name, pin = paket["name"], paket.get("pin")
            try:
                version = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                fehlt.append(name)
                continue
            except (Exception, SystemExit) as exc:  # Abfrage-Grenze: nur diese Zeile, nur der Typname
                fehler = "Paketabfrage nicht messbar (%s)" % type(exc).__name__
                break
            if not isinstance(version, str):
                fehler = "Paketabfrage nicht messbar (%s)" % type(version).__name__
                break
            if pin is None or version == pin:
                continue
            anders.append("%s %s" % (name, version) if re.fullmatch(r"[0-9A-Za-z.+!-]+", version) else name)
        if fehler is not None:
            zeile(zid, None, fehler)
            continue
        if not fehlt and not anders:
            zeile(zid, "vorhanden")
            continue
        teile = []
        if fehlt:
            teile.append("fehlt: " + ", ".join(fehlt))
        if anders:
            teile.append("anders: " + ", ".join(anders))
        zeile(zid, "; ".join(teile))

    for f in fragen.get("runner", []):
        zid = f["id"]
        schritt("Runner " + zid)
        namen = f["namen"]
        if not namen:
            zeile(zid, "vorhanden")
            continue
        try:
            code, text = _kind(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                                "$ErrorActionPreference='Stop'; @(Get-Service -Name 'actions.runner.*') | "
                                "ForEach-Object { $_.Name }; 'KS_RUNNER_ENDE'"], True)
            zeilen = text.splitlines()
            if code != 0 or not zeilen or zeilen[-1] != "KS_RUNNER_ENDE" or any(
                    not z.startswith("actions.runner.") for z in zeilen[:-1]):
                raise ValueError("Runner-Antwort ausserhalb des Vertrags")
            gefunden = {z.rsplit(".", 1)[-1].casefold() for z in zeilen[:-1]}
        except (OSError, ValueError):
            zeile(zid, None, "Runner-Dienste nicht messbar")
            continue
        fehlt = sorted(n for n in namen if n.casefold() not in gefunden)
        zeile(zid, "vorhanden" if not fehlt else "fehlt: " + ", ".join(fehlt))

    aufgaben = list(fragen["aufgaben"])
    if aufgaben:
        ids = ["routine:" + n for n in aufgaben]
        try:
            import worker_systemzustand as wz
        except (Exception, SystemExit) as exc:  # Import-Grenze: das Modul des Klons kann beim Laden mit SystemExit enden; nur der Typname wird genannt
            wz = None
            nicht_messbar(ids, "worker_systemzustand im Klon nicht ladbar (%s)" % type(exc).__name__)
    if aufgaben and wz is not None:
        try:
            schritt("powershell Get-ScheduledTask (%d Namen)" % len(aufgaben))
            code, text = _kind(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", wz.abfrage_text(aufgaben)], True)
            if code != 0:
                raise ValueError("powershell Exit %d" % code)
            _, eintraege = wz.aufgaben_aus_json(text, aufgaben)
            for n in aufgaben:
                status = eintraege[n]["status"]
                if status == "ok":
                    zeile("routine:" + n, "vorhanden")
                elif status == "fehlt":
                    zeile("routine:" + n, "fehlt")
                else:
                    zeile("routine:" + n, None, "Abfrage der Aufgabe meldete einen Fehler")
        except OSError:
            nicht_messbar(ids, "powershell nicht startbar")
        except ValueError as exc:
            nicht_messbar(ids, str(exc))
        except wz.NichtMessbar:  # Ausgabe ausserhalb des Vertrags (der Text der Ursache wird nie weitergegeben)
            nicht_messbar(ids, "Aufgaben-Ausgabe ausserhalb des Vertrags")

    def toml_lesen(pfad):
        """Codex-`config.toml`; None, wenn sie fehlt. Ein BOM wird ueberlesen."""
        try:
            with open(pfad, encoding="utf-8-sig") as datei:
                text = datei.read()
        except (FileNotFoundError, NotADirectoryError):
            return None
        import tomllib  # erst bei vorhandener Datei: Python vor 3.11 verliert nur diese Zeilen
        return tomllib.loads(text)

    def codex_wert(zid, ort, schluessel, soll):
        """Ist = Wert der System-Datei; stimmt er, gelten die abweichenden Benutzer-Werte."""
        if "%ProgramData%" in ort and os.environ.get("ProgramData", "").strip():
            ort = ort.replace("%ProgramData%", os.environ["ProgramData"])
        elif "%ProgramData%" in ort:
            zeile(zid, None, "Ort der Einstellungs-Datei nicht aufloesbar")
            return
        ort = os.path.expandvars(ort)
        if "%" in ort:
            zeile(zid, None, "Ort der Einstellungs-Datei nicht aufloesbar")
            return
        gesperrt = []
        try:
            __import__("tomllib")  # Messvoraussetzung: fehlt sie, auch ohne jede Datei nicht messbar
            system = toml_lesen(ort)
            benutzer = [toml_lesen(pfad.with_name("config.toml")) for pfad, _ in codex_dateien(gesperrt=gesperrt)]
        except ImportError as exc:
            zeile(zid, None, "tomllib fehlt (%s)" % type(exc).__name__)
            return
        except (OSError, ValueError, RuntimeError):  # nie den Parser-Text oder Inhalt weitergeben
            zeile(zid, None, "Datei nicht lesbar")
            return
        if gesperrt:
            zeile(zid, None, "Benutzer-Ordner gesperrt")
            return
        if system is None or schluessel not in system:
            zeile(zid, "fehlt")
            return

        def stimmt(wert):
            return type(wert) is int and wert == soll

        def form(wert):
            return wert if type(wert) is int else type(wert).__name__  # sonst nur der Typname

        wert = form(system[schluessel])
        if stimmt(system[schluessel]):
            falsch = {form(d[schluessel]) for d in benutzer
                      if d is not None and schluessel in d and not stimmt(d[schluessel])}
            if falsch:  # mehrere als ein Text: eine Begruendung deckt nur genau diesen Stand
                wert = falsch.pop() if len(falsch) == 1 else ", ".join(sorted(map(str, falsch)))
        zeile(zid, wert)

    for f in fragen["einstellungen"]:
        schluessel = f["schluessel"]
        # feste Erlaubnis-Menge (Bau-Auflage settings.json): nie ein anderer Schluessel aus der Frage
        if schluessel not in ("autoCompactWindow", "model_context_window", "model_auto_compact_token_limit"):
            zeile(f["id"], None, "Schluessel nicht erlaubt")
            continue
        schritt("Einstellung " + schluessel)
        if schluessel != "autoCompactWindow":
            codex_wert(f["id"], f["ort"], schluessel, f.get("soll"))
            continue
        umgebung = os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW")
        if umgebung is not None and umgebung != "":
            quelle = "Umgebung"
            herkunft = "CLAUDE_CODE_AUTO_COMPACT_WINDOW"
            try:
                # Erst hier (Fern-Weg: alter Klon ohne den Leser verliert nur diese Zeile); kein Unterprozess.
                from kontext_fuellstand import lese_schwelle
            except (Exception, SystemExit) as exc:  # Import-Grenze: alter Klon kann das Modul nicht laden; nur der Typname
                zeile(f["id"], None, quelle + ": kontext_fuellstand im Klon nicht ladbar (%s)" % type(exc).__name__)
                continue
            try:
                zahl, _ = lese_schwelle(umgebung, herkunft, quelle)
            except ValueError as exc:  # ungueltige Form oder ueber der Obergrenze: nicht messbar, nie "fehlt"
                zeile(f["id"], None, quelle + ": " + str(exc))
                continue
            zeile(f["id"], zahl)
            continue
        ort = os.path.expandvars(f["ort"])
        if "%" in ort:
            zeile(f["id"], None, "Ort der Einstellungs-Datei nicht aufloesbar")
            continue
        try:
            with open(ort, encoding="utf-8") as datei:
                daten = json.load(datei)
        except FileNotFoundError:
            zeile(f["id"], "fehlt")
            continue
        except (OSError, ValueError):  # nie den Parser-Text oder Inhalt weitergeben
            zeile(f["id"], None, "Datei nicht lesbar")
            continue
        if not isinstance(daten, dict):
            zeile(f["id"], None, "Datei ist kein Objekt")
            continue
        if schluessel not in daten:
            zeile(f["id"], "fehlt")
            continue
        wert = daten[schluessel]
        if isinstance(wert, (bool, int, str)):  # unveraendert; bool bleibt bool (der Vergleich urteilt nach Typ und Wert)
            zeile(f["id"], wert)
        else:
            zeile(f["id"], None, "Datei: Wert ist kein einfacher Wert")

    if fragen["ablage"]:
        schritt("Ablage-Ort (basis, _ablage)")
        try:
            import ticket_sitzung
            zeile("ablage:worktrees", ticket_sitzung.basis(types.SimpleNamespace(worktrees_dir=None)).as_posix())
            zeile("ablage:fremd", ticket_sitzung._ablage().as_posix())
        except (Exception, SystemExit) as exc:  # Import-Grenze: ticket_sitzung kann beim Laden/Aufloesen mit SystemExit enden; nur der Typname wird genannt
            ergebnis[:] = [z for z in ergebnis if not z["id"].startswith("ablage:")]
            nicht_messbar(["ablage:worktrees", "ablage:fremd"], "Ablage-Ort nicht bestimmbar (%s)" % type(exc).__name__)

    for f in fragen["pfade"]:
        schritt("Pfad " + f["id"])
        pfad = f["pfad"]
        if f.get("soll_aus") == "scripts/otel_collector.py:_exe":
            if not os.path.isfile(os.path.join(wurzel, "config", "otel_collector.yaml")):
                zeile(f["id"], None, "config/otel_collector.yaml im Klon fehlt")
                continue
            vorher = os.environ.get("KS_MAIN_ROOT")
            try:
                os.environ["KS_MAIN_ROOT"] = wurzel
                try:
                    import otel_collector
                except (Exception, SystemExit) as exc:  # Import-Grenze: Modul des Klons kann beim Laden mit SystemExit enden; nur der Typname
                    zeile(f["id"], None, "otel_collector im Klon nicht ladbar (%s)" % type(exc).__name__)
                    continue
            finally:
                if vorher is None:
                    os.environ.pop("KS_MAIN_ROOT", None)
                else:
                    os.environ["KS_MAIN_ROOT"] = vorher
            try:
                pfad = otel_collector._exe()
            except (Exception, SystemExit) as exc:  # Aufruf-Grenze: auch _exe() endet nie in "fehlt"; nur der Typname
                zeile(f["id"], None, "otel_collector nicht messbar (%s)" % type(exc).__name__)
                continue
            if not isinstance(pfad, str) or not pfad:
                zeile(f["id"], None, "otel_collector lieferte keinen Pfad")
                continue
        # os.stat statt Path.is_dir/is_file: die schlucken OSError und machten aus "nicht pruefbar" ein "fehlt".
        try:
            modus = os.stat(pfad).st_mode
        except (FileNotFoundError, NotADirectoryError):
            zeile(f["id"], "fehlt")
            continue
        except (OSError, ValueError):
            zeile(f["id"], None, "Pfad nicht pruefbar")
            continue
        if stat.S_ISDIR(modus):
            zeile(f["id"], "vorhanden" if f["art"] == "ordner" else "ist ordner")
        elif stat.S_ISREG(modus):
            zeile(f["id"], "vorhanden" if f["art"] == "datei" else "ist datei")
        else:
            zeile(f["id"], None, "Pfad ist weder Datei noch Ordner")

    ANMELDUNG = {
        "gh": (["gh", "auth", "status"], True, {}, ("GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR")),
        "claude": (["claude", "auth", "status"], False, {"DISABLE_AUTOUPDATER": "1"},
                   ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")),
        "codex": (["codex", "login", "status"], True, {}, ()),
        "opencode": (["opencode", "auth", "list", "--format", "json", "--standalone"], False, {}, ("XDG_CONFIG_HOME", "XDG_DATA_HOME")),
        "pi": (["pi", "auth", "check", "--provider", "openai-codex", "--json", "--no-refresh"], False, {"PI_OFFLINE": "1"}, ()),
        "agy": (["agy", "login", "--status"], True, {}, ()),
        "tailscale": (["tailscale", "status", "--json"], False, {}, ()),
    }

    def lies_json(text):
        try:
            return json.loads(text)
        except (ValueError, RecursionError):
            return None

    for name in fragen["anmeldung"]:
        zid = "anmeldung:" + name
        schritt("Anmeldung " + name)
        if name not in ANMELDUNG:
            zeile(zid, None, HINWEIS_PROGRAMM_UNBEKANNT)
            continue
        argv, fehlerstrom, zusatz, weg = ANMELDUNG[name]
        argv = list(argv)
        try:
            if name != "gh":
                pfad = shutil.which(name)  # findet auch .cmd-Starter, die ein blanker Aufruf uebersieht
                if pfad is None:
                    zeile(zid, None, HINWEIS_PROGRAMM_FEHLT)
                    continue
                argv[0] = pfad
            umgebung = dict(os.environ)  # Kopie: die eigene Umgebung bleibt unveraendert
            for k in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "PI_CODING_AGENT_DIR") + weg:
                umgebung.pop(k, None)
            umgebung.update(zusatz)
            code, text = _kind(argv, True, umgebung, fehlerstrom)
        except OSError:
            zeile(zid, None, HINWEIS_NICHT_STARTBAR)
            continue
        ist, hinweis = None, HINWEIS_ANTWORT_UNPASSEND
        if name == "gh":
            if code == 0:
                ist, hinweis = "vorhanden", None
            elif code == 1 and any(z.startswith("You are not logged into any GitHub hosts") for z in text.splitlines()):
                ist, hinweis = "Anmeldung offen", HINWEIS_GH_OFFEN
        elif name == "claude":
            daten = lies_json(text) if code in (0, 1) else None
            if isinstance(daten, dict) and daten.get("loggedIn") is False:
                ist, hinweis = "Anmeldung offen", HINWEIS_GH_OFFEN
            elif code == 0:
                ist, hinweis = "vorhanden", None
        elif name == "codex":
            if code == 0:
                ist, hinweis = "vorhanden", None
            elif code == 1 and "Not logged in" in text.splitlines():
                ist, hinweis = "Anmeldung offen", HINWEIS_GH_OFFEN
        elif name == "opencode":
            if code == 0:
                daten = lies_json(text)
                if isinstance(daten, list) and all(
                        isinstance(e, dict) and isinstance(e.get("connections"), list)
                        and all(isinstance(c, dict) for c in e["connections"]) for e in daten):
                    if any(c.get("type") == "credential" for e in daten for c in e["connections"]):
                        ist, hinweis = "vorhanden", None
                    else:
                        ist, hinweis = "Anmeldung offen", HINWEIS_GH_OFFEN
        elif name == "pi":
            daten = lies_json(text) if code in (0, 1) else None
            if isinstance(daten, dict) and daten.get("status") == "not_ready":
                ist, hinweis = "Anmeldung offen", HINWEIS_GH_OFFEN
            elif code == 0:
                ist, hinweis = "vorhanden", None
        elif name == "agy":
            if code == 0:
                ist, hinweis = "vorhanden", None
            elif code == 1 and any(z.startswith("Error: not signed in") for z in text.splitlines()):
                ist, hinweis = "Anmeldung offen", HINWEIS_GH_OFFEN
        elif name == "tailscale":
            daten = lies_json(text)
            if isinstance(daten, dict):
                if daten.get("BackendState") == "Running":
                    ist, hinweis = "vorhanden", None
                elif daten.get("BackendState") == "NeedsLogin":
                    ist, hinweis = "Anmeldung offen", HINWEIS_GH_OFFEN
        zeile(zid, ist, hinweis)

    def haken_lesen(pfad, marken, wortlaut=False):
        """KS-Haken einer Datei; None, wenn sie fehlt. Fremde Form wirft ValueError (nie "fehlt").
        `wortlaut` (Claude): Marke ohne Gross/Klein, und eine nicht zerlegbare Zeile bleibt als Fund stehen."""
        try:
            with open(pfad, encoding="utf-8-sig" if wortlaut else "utf-8") as datei:  # Claude-Dateien auch mit BOM
                daten = json.load(datei)
        except (FileNotFoundError, NotADirectoryError):
            return None
        hooks = daten.get("hooks", {}) if isinstance(daten, dict) else None
        if not isinstance(hooks, dict):
            raise ValueError("Form")
        gefunden = []
        for ereignis, gruppen in hooks.items():
            if not isinstance(gruppen, list):
                raise ValueError("Form")
            for gruppe in gruppen:
                eintraege = gruppe.get("hooks", []) if isinstance(gruppe, dict) else None
                if not isinstance(eintraege, list) or not all(isinstance(h, dict) for h in eintraege):
                    raise ValueError("Form")
                for h in eintraege:
                    befehl = h.get("command", "")
                    if not isinstance(befehl, str):
                        raise ValueError("Form")
                    roh, befehl = befehl, befehl.replace("\\", "/")
                    suche = befehl.casefold() if wortlaut else befehl
                    if not any((m.casefold() if wortlaut else m) in suche for m in marken):
                        continue
                    teile = _haken_teile(befehl, marken)
                    if teile is None:
                        if not wortlaut:
                            raise ValueError("Form")
                        teile = (marken[0].rsplit("/", 1)[-1].rsplit(".", 1)[0], "", "")
                    gefunden.append({"name": teile[0], "ereignis": ereignis, "filter": gruppe.get("matcher"),
                                     "pfad": teile[1], "argumente": teile[2], "zeitgrenze": h.get("timeout"),
                                     "roh": roh})
        return gefunden

    def neuer_klon(ordner, alt):
        """`<KS_SYSTEM_ORT>/<ordner>/_haupt`, wenn nur dort ein Klon steht und nicht in `alt`, sonst None
        (Regel wie wurzeln.grundkopie_ort, das im Klon des Zielgeraets fehlen kann)."""
        ort = os.environ.get("KS_SYSTEM_ORT", "").strip().replace("\\", "/").rstrip("/")
        pfad = "%s/%s/_haupt" % (ort, ordner)
        try:
            return pfad if ort and not _vorhanden(alt + "/.git") and _vorhanden(pfad + "/.git") else None
        except OSError:  # unlesbares `.git`: es bleibt beim alten Ort
            return None

    def persoenlich(f, basis):
        """(Ist, None) oder (None, Hinweis) ueber alle persoenlichen Claude-Dateien; `basis` ist der Werkzeug-Klon."""
        gesperrt = []
        dateien = ziele(os.environ, gesperrt)
        if gesperrt:
            return None, "Benutzer-Ordner gesperrt"
        profile = sum(gattung == "Orca-Profil" for _, gattung in dateien)
        teile, nummer = [], 0
        for pfad, gattung in dateien:
            if gattung == "Orca-Profil" and profile > 1:
                nummer += 1
                gattung = "%s %d" % (gattung, nummer)
            try:
                funde = haken_lesen(pfad, f["marken"], wortlaut=True)
                if funde is not None:  # ein fremder Befehl, der den Pfad nur nennt, ist kein Melder
                    funde = [g for g in funde if _ist_melder({"command": g["roh"]})]
            except (OSError, ValueError, RuntimeError):  # nie Parser-Text, Inhalt oder Pfad
                return None, "Haken-Datei nicht lesbar"
            for e in f["erwartet"]:
                if not funde:
                    teile.append("%s: fehlt: %s%s" % (gattung, e["name"], " (Datei fehlt)" if funde is None else ""))
                    continue
                gruende = ["doppelt"] if len(funde) > 1 else []
                for g in funde:
                    if g["ereignis"] != e["ereignis"]:
                        gruende.append("Ort")
                    if g["filter"] != e["filter"]:
                        gruende.append("Filter")
                    grenze, ist_grenze = e["zeitgrenze"], g["zeitgrenze"]
                    if grenze is not None and (type(ist_grenze) not in (int, float) or ist_grenze < grenze):
                        gruende.append("Zeitgrenze")
                    if g["roh"] not in e["wortlaut"]:
                        gruende.append("Wortlaut")
                if not gruende and not os.path.isfile(os.path.join(basis, "scripts", "hooks", e["skript"])):
                    gruende.append("Skript fehlt")
                if gruende:
                    teile.append(gattung + ": anders: "
                                 + ", ".join("%s (%s)" % (e["name"], grund) for grund in dict.fromkeys(gruende)))
        return "; ".join(teile) or "vorhanden", None

    for f in fragen.get("haken", []):
        zid = f["id"]
        schritt("Haken " + zid)
        try:
            import wurzeln
            if f["basis"] == "papier":  # ausdruecklich der Hauptordner, nicht `wurzel` (lokal ist das der Code-Klon)
                vorrang = any(os.environ.get(n, "").strip() for n in ("KS_MAIN_ROOT", "MAIN_ROOT"))
                system = os.environ.get("KS_SYSTEM_ORT", "").strip()
                neu = None if vorrang else neuer_klon("kalter-stern", system + "/Bau_System")
                haupt = basis = neu or str(wurzeln.systemorte().hauptordner)
            else:
                ablage = os.environ.get("KS_FREMD_ABLAGE")
                if ablage:  # Regel wie wurzeln.code_grundkopie, das im Klon des Zielgeraets fehlen kann
                    ablage = str(Path(ablage).resolve())
                    alt = ablage + "/ks-bau/_haupt"
                    system = os.environ.get("KS_SYSTEM_ORT", "").strip()
                    form = [os.path.normcase(os.path.normpath(p)) for p in (ablage, system + "/Bau_System.fremd")]
                    # der neue Ort gilt nur zur abgeleiteten Ablage
                    basis = (neuer_klon("ks-bau", alt) if system and form[0] == form[1] else None) or alt
                else:  # ohne ticket_sitzung: der Klon am alten Ort, der neue nur, wenn allein er steht
                    alt = str(Path(wurzeln.systemorte().fremd_ordner)) + "/ks-bau/_haupt"
                    basis = neuer_klon("ks-bau", alt) or alt.replace("\\", "/")
                basis = str(Path(basis).resolve()).replace("\\", "/")  # wie der Einrichter (Verknuepfungen)
                haupt = None  # mit KS_FREMD_ABLAGE wird nichts aus dem Hauptordner abgeleitet
                if not os.environ.get("KS_FREMD_ABLAGE"):
                    env = {k: v for k, v in os.environ.items() if k in wurzeln.ENV_SYSTEM_ORT}
                    haupt = wurzeln.systemorte(env=env).hauptordner
        except (Exception, SystemExit) as exc:  # Import-/Aufloese-Grenze: nur der Typname
            zeile(zid, None, "Haken-Ort nicht bestimmbar (%s)" % type(exc).__name__)
            continue
        # Ohne KS_SYSTEM_ORT gilt aus dem Werkzeug-Klon (und seinen Ticket-Ordnern) der Klon selbst als Hauptordner.
        ende = str(haupt).replace("\\", "/").rstrip("/").casefold().split("/")[-len(f["klon"]):]
        if ende == [teil.casefold() for teil in f["klon"]]:
            zeile(zid, None, "Haken-Ort nicht bestimmbar")
            continue
        if f["basis"] == "persoenlich":
            zeile(zid, *persoenlich(f, basis))
            continue
        if f["ort"] is None:
            ort = os.path.join(basis, ".claude", "settings.json")
        else:
            ort = os.path.expandvars(f["ort"])
            if "%" in ort:
                zeile(zid, None, "Ort der Haken-Datei nicht aufloesbar")
                continue
        try:
            system = haken_lesen(ort, f["marken"], wortlaut=not f["benutzer"])
            benutzer, gesperrt, abgeschaltet = [], [], set()
            if f["benutzer"]:  # nur die Codex-Zeile
                dateien = codex_dateien(gesperrt=gesperrt)
                for pfad, gattung in dateien:
                    benutzer.append((gattung, haken_lesen(pfad, f["marken"]) or []))
                # `[features] hooks = false` (alt: codex_hooks) schaltet auch die System-Haken ab.
                tabellen = []  # [System, dann je Benutzer-Ordner]
                for pfad, _ in [(ort, None)] + dateien:
                    merkmale = (toml_lesen(os.path.join(os.path.dirname(str(pfad)), "config.toml")) or {}).get("features")
                    tabellen.append(merkmale if isinstance(merkmale, dict) else {})
                for (_, g), eigene in zip(dateien, tabellen[1:]):  # wie Codex: erst mischen, `hooks` gilt zuletzt
                    misch = {**tabellen[0], **eigene}
                    if next((misch[k] for k in ("hooks", "codex_hooks") if type(misch.get(k)) is bool), True) is False:
                        abgeschaltet.add(g)
        except ImportError as exc:
            zeile(zid, None, "tomllib fehlt (%s)" % type(exc).__name__)
            continue
        except (OSError, ValueError, RuntimeError):  # RecursionError ist RuntimeError; nie Parser-Text oder Inhalt
            zeile(zid, None, "Haken-Datei nicht lesbar")
            continue
        if gesperrt:
            zeile(zid, None, "Benutzer-Ordner gesperrt")
            continue
        fehlt, anders = [], {}
        for e in f["erwartet"]:
            name = e["name"]
            gleiche = [x for x in f["erwartet"] if x["name"] == name and x["ereignis"] == e["ereignis"]]
            ereignisse = {x["ereignis"] for x in f["erwartet"] if x["name"] == name}
            da = [g for g in system or [] if g["name"] == name and g["ereignis"] == e["ereignis"]]
            auch = [gattung for gattung, funde in benutzer if any(g["name"] == name for g in funde)]
            if not da:
                if not auch:
                    fehlt.append(name)
                for gattung in auch:
                    anders.setdefault(gattung, []).append((name, "Ort"))
                continue
            for gattung in auch:
                anders.setdefault(gattung, []).append((name, "doppelt"))
            gruende = []
            if len(da) > len(gleiche) or any(g["name"] == name and g["ereignis"] not in ereignisse for g in system):
                gruende.append("doppelt")
            for g in da:
                soll = next((x for x in gleiche if x["argumente"] == g["argumente"]), e)
                pfad = soll["pfad"] or basis + "/scripts/hooks/" + soll["skript"]
                if g["filter"] != soll["filter"]:
                    gruende.append("Filter")
                grenze, ist_grenze = soll["zeitgrenze"], g["zeitgrenze"]
                if grenze is not None and (type(ist_grenze) not in (int, float) or ist_grenze < grenze):
                    gruende.append("Zeitgrenze")
                if "wortlaut" in soll:  # Claude: Zeichen fuer Zeichen, statt des zerlegten Ort-Vergleichs
                    abweichung = None if any(g["roh"] in x["wortlaut"] for x in gleiche) else "Wortlaut"
                elif g["pfad"].casefold() != pfad.casefold() or g["argumente"] != soll["argumente"]:
                    abweichung = "Ort"
                else:
                    abweichung = None
                if abweichung:
                    gruende.append(abweichung)
                elif not os.path.isfile(os.path.join(basis, "scripts", "hooks", soll["skript"])):
                    gruende.append("Skript fehlt")
            anders.setdefault(None, []).extend((name, grund) for grund in gruende)
        teile = []
        if fehlt:
            teile.append("fehlt: " + ", ".join(dict.fromkeys(fehlt)) + (" (Datei fehlt)" if system is None else ""))
        for gattung in sorted(anders, key=lambda g: g or ""):
            if anders[gattung]:
                teile.append(("" if gattung is None else gattung + ": ") + "anders: "
                             + ", ".join(dict.fromkeys("%s (%s)" % paar for paar in anders[gattung])))
        bekannt = {e["name"] for e in f["erwartet"]}  # der fremde Name selbst wird nie ausgegeben
        fremd = {g for g, funde in [(None, system or [])] + benutzer if any(x["name"] not in bekannt for x in funde)}
        for gattung in sorted(fremd, key=lambda g: g or ""):
            teile.append(("" if gattung is None else gattung + ": ") + "anders: unbekannter KS-Haken")
        for gattung in sorted(abgeschaltet, key=lambda g: g or ""):
            teile.append(("" if gattung is None else gattung + ": ") + "anders: Haken abgeschaltet")
        zeile(zid,"; ".join(teile) or "vorhanden")
    return ergebnis


def sammler_quelltext(fragen):
    """Fertiger Text fuer `python -c` im Klon: Quelltext von sammle() plus Aufruf; schreibt genau eine Zeile
    `KS_ABGLEICH_IST {json}` auf stdout. Verpacken (base64) und Senden macht ist_fern() (W2-3).
    sammle() laeuft fern allein aus diesem Text: die HINWEIS-Konstanten, die es braucht, stehen hier vorweg."""
    kopf = ("import os, re, sys\nfrom pathlib import Path\nsys.path.insert(0, os.path.join(os.getcwd(), 'scripts'))\n"
            "from start_hilfe import verborgen_kwargs\n")
    for name in ("HINWEIS_GH_OFFEN", "HINWEIS_PROGRAMM_FEHLT", "HINWEIS_NICHT_STARTBAR",
                 "HINWEIS_ANTWORT_UNPASSEND", "HINWEIS_PROGRAMM_UNBEKANNT"):
        kopf += "%s = %r\n" % (name, globals()[name])
    kopf += "VORGABE_DATEI = %r\n" % VORGABE_DATEI
    kopf += "SKRIPT_MARKE = %r\n" % SKRIPT_MARKE
    for name, muster in (("_BEKANNTE_ZEILE", _BEKANNTE_ZEILE), ("_WORT", _WORT)):
        kopf += "%s = re.compile(%r)\n" % (name, muster.pattern)
    kopf += "\n"
    helfer = "\n\n".join(inspect.getsource(f) for f in (_kind, _haken_teile, _vorhanden, codex_dateien, ziele,
                                                          _ist_melder, sammle))
    return (kopf + helfer + "\nimport json as _json\nprint(" + repr(IST_MARKE + " ")
            + " + _json.dumps(sammle(" + repr(fragen) + "), ensure_ascii=True))\n")


def _pakete_aus_datei(ordner: Path, dateiname: str):
    """Paket-Liste aus requirements-*.txt im Wurzelordner (RV-6-W2 E4): Rueckgabe (Liste [{name, pin}], None) oder
    (None, fester Hinweis ohne Datei-Inhalt). Nur ganze Kommentarzeilen und Leerzeilen; jede Paketzeile heisst
    `name` oder `name==version`, alles andere ist fremde Form."""
    if "/" in dateiname or "\\" in dateiname or not REQUIREMENTS_MUSTER.match(dateiname):
        return None, "Dateiname nicht requirements-*.txt im Wurzelordner"
    try:
        text = (Path(ordner) / dateiname).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, "Anforderungs-Datei fehlt"
    except (OSError, UnicodeError) as exc:  # Lesegrenze: nur der Typname, nie der Datei-Inhalt
        return None, "Anforderungs-Datei nicht lesbar (%s)" % type(exc).__name__
    pakete = []
    for zeile in text.splitlines():
        roh = zeile.strip()
        if not roh or roh.startswith("#"):
            continue
        treffer = REQUIREMENTS_ZEILE.match(roh)
        if treffer is None:
            return None, "Anforderungs-Datei hat fremde Form"
        pakete.append({"name": treffer.group(1), "pin": treffer.group(2)})
    if not pakete:
        return None, "Anforderungs-Datei ohne Paket-Zeile"
    return pakete, None


def fragen_aus_soll(soll, rechner, rechner_pfad=RECHNER_DATEI, rechner_daten=None):
    """Fragen fuer sammle() aus den Soll-Zeilen eines Rechners (zehn Arten; MCP fragt der Aufrufer zentral).

    Rueckgabe (fragen, vorab): vorab = {id: Hinweis} fuer Zeilen, zu denen keine Frage formulierbar ist
    (kein Soll-Pfad, kein Ort, unbekannte Art); sie werden in ist_lokal() zu "nicht messbar".
    `soll_aus` einer Pfad-Zeile wird ueber config/rechner.json aufgeloest (Lader-Weg); `rechner_daten` (ein vom Lader
    gemerktes _RechnerDaten) ersetzt `rechner_pfad`, damit abgleich() die Datei nicht noch einmal liest.
    Der zweite Wert scripts/otel_collector.py:_exe braucht keinen Rechner und bekommt in fragen["pfade"] einen
    Eintrag mit Anzeigetext scripts/otel_collector.py:_exe() und dem Merkmal soll_aus.
    Die Art `pypaket:<datei>` liest die Datei beim Aufruf aus WURZEL (`requirements-*.txt` im Wurzelordner, nur `name`
    oder `name==version`, ganze Kommentarzeilen und Leerzeilen) und legt in fragen["pakete"] einen Eintrag
    {id, pakete: [{name, pin}]} an; falscher Name, fehlende oder unlesbare Datei, fremde Form und eine Datei ohne
    Paket-Zeile ergeben vorab[zid] mit festem Text ohne Datei-Inhalt.
    Die Art `runner:namen` liest die Namen aus `config/rechner.json` ueber die gemerkten Rechner-Daten (`rd.holen()`,
    kein zweites Lesen): runner_test, runner_vortest, runner_gate, runner_org in dieser Reihenfolge; fehlt der Rechner,
    ergibt das vorab[zid] mit festem Text. Sind alle Listen leer (ein fehlendes `runner_org` zaehlt als leer), entsteht
    eine Frage mit leerer Namen-Liste; der Sammler meldet sie ohne Aufruf als "vorhanden"."""
    fragen = {"programme": [], "befehle": [], "aufgaben": [], "pfade": [], "einstellungen": [], "ablage": False,
              "anmeldung": [], "pakete": [], "runner": [], "haken": []}
    vorab: dict = {}
    rd = _RechnerDaten(rechner_pfad, []) if rechner_daten is None else rechner_daten
    for z in soll_zeilen(soll, rechner):
        zid = z.get("id")
        if not _text(zid):
            continue
        art, _, name = zid.partition(":")
        if art == "programm":
            if name not in fragen["programme"]:
                fragen["programme"].append(name)
        elif art == "befehl":
            if name not in fragen["befehle"]:
                fragen["befehle"].append(name)
        elif art == "routine":
            if name not in fragen["aufgaben"]:
                fragen["aufgaben"].append(name)
        elif art == "pfad":
            if z.get("soll_aus") == SOLL_AUS_OTELCOL:
                if z.get("art") in PFAD_ARTEN:
                    fragen["pfade"].append({"id": zid, "art": z["art"], "pfad": SOLL_AUS_OTELCOL + "()",
                                            "soll_aus": SOLL_AUS_OTELCOL})
                else:
                    vorab[zid] = "kein Soll-Pfad zum Pruefen"
                continue
            pfad = z.get("soll")
            if "soll_aus" in z:
                daten = rd.holen()
                eintrag = daten.get(rechner) if isinstance(daten, dict) else None
                pfad = eintrag.get("klon") if isinstance(eintrag, dict) else None
            if _text(pfad) and z.get("art") in PFAD_ARTEN:
                fragen["pfade"].append({"id": zid, "art": z["art"], "pfad": pfad})
            else:
                vorab[zid] = "kein Soll-Pfad zum Pruefen"
        elif art == "einstellung":
            if _text(z.get("ort")) and _text(name):
                frage = {"id": zid, "ort": z["ort"], "schluessel": name}
                if name != "autoCompactWindow":
                    frage["soll"] = z["soll"]  # die Codex-Werte waehlen ihr Ist gegen das Soll
                fragen["einstellungen"].append(frage)
            else:
                vorab[zid] = "kein Ort der Einstellungs-Datei"
        elif art == "ablage":
            fragen["ablage"] = True
        elif art == "anmeldung":
            if name in ANMELDE_PROGRAMME:
                if name not in fragen["anmeldung"]:
                    fragen["anmeldung"].append(name)
            else:
                vorab[zid] = HINWEIS_PROGRAMM_UNBEKANNT
        elif art == "pypaket":
            pakete, hinweis = _pakete_aus_datei(WURZEL, name)
            if hinweis is not None:
                vorab[zid] = hinweis
            elif pakete is not None:
                fragen["pakete"].append({"id": zid, "pakete": pakete})
        elif art == "runner":
            daten = rd.holen()
            eintrag = daten.get(rechner) if isinstance(daten, dict) else None
            if not isinstance(eintrag, dict):
                vorab[zid] = "keine Runner-Namen in config/rechner.json"
                continue
            namen: list = []
            for feld in ("runner_test", "runner_vortest", "runner_gate", "runner_org"):
                werte = eintrag.get(feld)
                if isinstance(werte, list):
                    namen += [w for w in werte if _text(w)]
            fragen["runner"].append({"id": zid, "namen": namen})
        elif art == "haken":
            frage, hinweis = _haken_frage(z)
            if frage is None:
                vorab[zid] = hinweis
            else:
                fragen["haken"].append(frage)
        elif art != "mcp":
            vorab[zid] = "Soll-Art unbekannt"
    return fragen, vorab


def _auf_devnull(strom) -> None:
    """Lenkt den Dateideskriptor von `strom` auf os.devnull um (os.dup2), nachdem das Schreiben scheiterte: Python
    versucht beim Beenden, den Puffer noch einmal zu leeren, und endete sonst mit Exit 120 statt mit dem Urteil
    (Nachtrag j). Hat der Strom keinen Deskriptor (ersetzt, etwa im Test) oder scheitert das Umlenken, geschieht nichts."""
    try:
        fd = strom.fileno()
    except (OSError, ValueError, AttributeError):  # kein Deskriptor: nichts umzulenken
        return
    try:
        ziel = os.open(os.devnull, os.O_WRONLY)
    except OSError:  # Umlenk-Grenze: ohne devnull bleibt der Strom, wie er ist
        return
    try:
        os.dup2(ziel, fd)
    except OSError:  # Umlenk-Grenze, siehe oben
        pass
    finally:
        os.close(ziel)


def _auf_stderr(text) -> None:
    """Einziger Schreibweg fuer Meldungen auf stderr. Fehlt stderr (None) oder ist er geschlossen, wird nichts geschrieben:
    print(..., file=None) schriebe nach stdout und braeche --json. Die Faenge sind die der Fortschrittszeile."""
    strom = sys.stderr
    if strom is None or getattr(strom, "closed", False):
        return
    try:
        print(text, file=strom, flush=True)
    except OSError:  # stderr zu (Pipe geschlossen): umlenken, damit auch das Beenden nicht mehr scheitert
        _auf_devnull(strom)
    except Exception:  # Aufraeum-Grenze stderr (Strom ersetzt oder werfend): die Meldung darf Messen und Schliessen nie stoeren; nur Strg-C geht durch, kein Fremdtext
        pass


def _schritt(text):
    _auf_stderr("KS_ABGLEICH_SCHRITT " + text)


def _orca_suchweg(orca_befehl):
    """Befehl fuer orca: der uebergebene oder der Suchweg des Bestands. Rueckgabe (Befehl oder None, Hinweis)."""
    if orca_befehl is not None:
        return orca_befehl, None
    try:
        return orca_befehl_bestand(), None
    except Exception:  # Import-Grenze: herzschlag._orca_weg wirft bei kaputtem KS_ORCA_BIN beliebige Typen; Fehlertext nie weitergeben
        return None, "orca-Suchweg nicht bestimmbar"


def _orca_json(orca_befehl, argumente):
    """Ein orca-Aufruf mit --json. Rueckgabe (result, fehlercode, hinweis): bei ok:true und Exit 0 (result, None, None),
    sonst (None, error.code oder None, Ursache ohne Fremdtext). Der Code wird aus der geparsten Antwort gelesen,
    auch bei Exit != 0, nie aus dem Text."""
    try:
        returncode, text = _kind([*orca_befehl, *argumente, "--json"], True)
        antwort = json.loads(text)
    except OSError:
        return None, None, "orca nicht startbar"
    except ValueError:
        return None, None, "orca-Antwort kein JSON"
    if not isinstance(antwort, dict):
        return None, None, "orca-Antwort kein Objekt"
    fehler = antwort.get("error")
    code = fehler.get("code") if isinstance(fehler, dict) and isinstance(fehler.get("code"), str) else None
    if returncode != 0:
        return None, code, "orca Exit %d" % returncode
    if antwort.get("ok") is not True:
        return None, code, "orca-Antwort ohne ok"
    return antwort.get("result"), None, None


def _mcp_namen(orca_befehl=None, umgebung="local"):
    """Dienst-Namen aus `orca mcp list --environment <umgebung> --json`; Rueckgabe (Menge oder None, Hinweis, Fehlercode
    oder None). Aus der Antwort wird nur result.servers[].name gelesen; alles andere wird nie uebernommen.
    orca_befehl None = Suchweg des Bestands (orca_befehl_bestand())."""
    orca_befehl, hinweis = _orca_suchweg(orca_befehl)
    if orca_befehl is None:
        return None, hinweis, None
    _schritt("orca mcp list")
    ergebnis, code, hinweis = _orca_json(orca_befehl, ["mcp", "list", "--environment", umgebung])
    if hinweis is not None:
        return None, hinweis, code
    server = ergebnis.get("servers") if isinstance(ergebnis, dict) else None
    if not isinstance(server, list):
        return None, "orca-Antwort ohne ok und servers", None
    if not all(isinstance(s, dict) and isinstance(s.get("name"), str) for s in server):
        return None, "orca-Antwort: Dienst ohne Namen", None
    return {s["name"] for s in server}, None, None


def _ist_zeilen(zeilen, vorab, namen, mcp_hinweis, roh, ohne_roh, nicht_erreichbar=None):
    """Zusammenbau der Ist-Zeilen (geteilt von ist_lokal() und ist_fern()): je Soll-Zeile genau ein Eintrag
    {"id","ist","lage","hinweis"}. Vorrang: MCP (namen), vorab, Sammler-Antwort `roh` (Dict id -> Eintrag), sonst
    "nicht erhoben"; ist `roh` None, steht `ohne_roh` als Hinweis. `nicht_erreichbar` (Hinweis) setzt jede Zeile auf
    lage "nicht_erreichbar" mit ist None."""
    ist = []
    gesehen: set = set()
    for z in zeilen:
        zid = z["id"]
        if zid in gesehen:
            continue
        gesehen.add(zid)
        if nicht_erreichbar is not None:
            ist.append({"id": zid, "ist": None, "lage": "nicht_erreichbar", "hinweis": nicht_erreichbar})
            continue
        if zid.startswith("mcp:"):
            e = {"id": zid, "ist": None if namen is None else ("vorhanden" if zid[4:] in namen else "fehlt"),
                 "hinweis": mcp_hinweis}
        elif zid in vorab:
            e = {"id": zid, "ist": None, "hinweis": vorab[zid]}
        elif roh is None:
            e = {"id": zid, "ist": None, "hinweis": ohne_roh}
        elif zid in roh:
            e = roh[zid]
        else:
            e = {"id": zid, "ist": None, "hinweis": "nicht erhoben"}
        ist.append({"id": zid, "ist": e["ist"], "lage": "gemessen" if e["ist"] is not None else "nicht_messbar",
                    "hinweis": e.get("hinweis")})
    return ist


def ist_lokal(soll, rechner, rechner_pfad=RECHNER_DATEI, orca_befehl=None, wurzel=None, rechner_daten=None):
    """Ist-Stand dieses Rechners zu jeder Soll-Zeile von `rechner` (elf Soll-Arten), nur lesend.

    Laien-Ebene: Schaut nach, was auf diesem Rechner wirklich da ist, ohne zu bewerten.
    Technik, Ergebnisform (W2-3 und W2-4 setzen darauf auf): Liste in der Reihenfolge von soll_zeilen(), je Soll-Zeile
    genau ein Eintrag {"id", "ist", "lage", "hinweis"}. lage "gemessen": ist ist der gemessene Wert (Programme,
    Befehle, Aufgaben, MCP: "vorhanden" | "fehlt"; Pakete (RV-6-W2 E4): "vorhanden" | "fehlt: ...; anders: ...";
    Pfade: "vorhanden" | "fehlt" | "ist datei" | "ist ordner"; Einstellung:
    die Zahl aus CLAUDE_CODE_AUTO_COMPACT_WINDOW oder der unveraenderte Datei-Wert (int, Text, bool), sonst "fehlt"; Ablage-Ort: Pfad mit Schraegstrichen; Anmeldung (anmeldung:<Programm>): "vorhanden" | "Anmeldung offen").
    lage "nicht_messbar": ist None, hinweis nennt die Ursache (nie Fremdinhalt); nie "fehlt", nie "gleich".
    Das Soll wird nicht gelesen oder verglichen; ein Soll-Wert null aendert die Messung nicht.
    `rechner_daten`: gemerkte config/rechner.json des Laders (siehe fragen_aus_soll)."""
    zeilen = [z for z in soll_zeilen(soll, rechner) if _text(z.get("id"))]
    fragen, vorab = fragen_aus_soll(soll, rechner, rechner_pfad, rechner_daten)
    roh = {e["id"]: e for e in sammle(fragen, WURZEL if wurzel is None else wurzel)}
    namen, mcp_hinweis = (None, None)
    if any(z["id"].startswith("mcp:") for z in zeilen):
        namen, mcp_hinweis, _ = _mcp_namen(orca_befehl)
    return _ist_zeilen(zeilen, vorab, namen, mcp_hinweis, roh, None)


# --------------------------------------------------------------------------- #
# RV-4-W2-3: Ist-Erhebung an einem anderen Rechner ueber Orca (nur lesend, kein Vergleich, kein Urteil)
# --------------------------------------------------------------------------- #
# Wert 0,5 s, Quelle: FERN_LESEPAUSE_S in scripts/orca_ticket.py:76 (#3202-Fernweg); Konsequenz: hoechstens zwei
# Leseabfragen je Sekunde, keine Laufzeitkappe (Lebenszeichen vor Stoppuhr).
FERN_LESEPAUSE_S = 0.5
FERN_NICHT_ERREICHBAR = "remote_runtime_unavailable"
ENDE_MARKE = "KS_ABGLEICH_EXIT"
ENDE_MUSTER = re.compile(r"KS_ABGLEICH_EXIT -?\d+")
HUELLEN_ANFANG = "& { $ksExit = 1; try { "
HINWEIS_NICHT_MESSBAR = "am Rechner nicht messbar"  # fester Text: der Hinweis der Ist-Zeile des Zielrechners wird nie uebernommen
# Wert 30 Lesungen (bei FERN_LESEPAUSE_S etwa alle 15 s), Quelle: Plan "je Schritt eine Fortschrittszeile, damit ein
# Haenger sichtbar ist"; Konsequenz: nur eine Anzeige auf stderr, keine Grenze und kein Abbruch.
FERN_FORTSCHRITT_LESUNGEN = 30
HINWEIS_GEKUERZT = "Orca meldet gekuerzte Terminal-Ausgabe (truncated); Messung womoeglich unvollstaendig"
HINWEIS_GH_OFFEN = "nicht angemeldet"  # fester Text fuer alle sieben; Name bleibt (Bestandstests)
HINWEIS_PROGRAMM_FEHLT = "Programm nicht gefunden"
HINWEIS_NICHT_STARTBAR = "Programm nicht startbar"
HINWEIS_ANTWORT_UNPASSEND = "Antwort passt nicht"
HINWEIS_PROGRAMM_UNBEKANNT = "Anmelde-Programm unbekannt"
ANMELDE_PROGRAMME = ("gh", "claude", "codex", "opencode", "pi", "agy", "tailscale")
# RV-6-W2 E4: Anforderungs-Dateien im Wurzelordner und erlaubte Form ihrer Zeilen (Paketname oder Paketname==Version).
REQUIREMENTS_MUSTER = re.compile(r"^requirements-[A-Za-z0-9._-]+\.txt$")
REQUIREMENTS_ZEILE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:==([A-Za-z0-9.+!-]+))?$")
SATZ_VORHANDEN = "vorhanden = Zugang liegt da, Gültigkeit nicht geprüft"
ZEILE_NICHT_GEMESSEN = "Nicht gemessen, von Hand prüfen: Runner-Anmeldung, claude-swap (Installation und Konten), Anmeldungen in Orca-Profilen, weitere pi-Anbieter, Berechtigungen, Claude-Start im Unterordner: die anderen Projekt-Haken laufen dort nicht, die Regeln kommen über die persönliche Datei"
ERHOBEN, NICHT_ERREICHBAR, NICHT_MESSBAR = "erhoben", "nicht_erreichbar", "nicht_messbar"


class _FernOrcaFehler(ValueError):
    """Orca-Fehler am Fern-Weg; `code` ist error.code der geparsten Antwort. ValueError, damit klon_pfad() ihn faengt
    und mit `from` weiterreicht."""

    def __init__(self, code, hinweis):
        super().__init__(hinweis)
        self.code = code


class _FernNaht:
    """Nur die Methode orca(), die klon_pfad() braucht; liefert result, bei Fehler _FernOrcaFehler mit Code."""

    def __init__(self, orca_befehl):
        self.orca_befehl = orca_befehl

    def orca(self, *args):
        from orca_ticket import orca_listen_args
        ergebnis, code, hinweis = _orca_json(self.orca_befehl, list(orca_listen_args(args)))
        if hinweis is not None:
            raise _FernOrcaFehler(code, hinweis)
        if not isinstance(ergebnis, (dict, list)):
            raise _FernOrcaFehler(None, "orca-Antwort ohne result")
        return ergebnis


def _ursache_code(exc):
    """error.code aus der Ursachenkette einer Ausnahme (klon_pfad() wirft Abbruch `from` der Orca-Ursache)."""
    for _ in range(10):
        if exc is None:
            return None
        if isinstance(exc, _FernOrcaFehler):
            return exc.code
        exc = exc.__cause__
    return None


def _ps(text):
    return "'" + str(text).replace("'", "''") + "'"


def _fern_befehl(klon, fragen):
    """Huelle nach dem Vorbild fern_beenden(): Sammler-Quelltext zlib-gepackt als base64 mit python -c (Windows-Grenze
    32766 Zeichen je Befehl); die Endmarke schreibt die Huelle im finally, nicht der Sammler."""
    kodiert = base64.b64encode(zlib.compress(sammler_quelltext(fragen).encode("utf-8"), 9)).decode("ascii")
    python = "import base64,zlib;exec(zlib.decompress(base64.b64decode('" + kodiert + "')))"
    return (HUELLEN_ANFANG
            + "Set-Location -LiteralPath " + _ps(klon) + " -ErrorAction Stop; "
            + "python -c " + _ps(python) + "; $ksExit = $LASTEXITCODE "
            + "} catch { Write-Output $_; $ksExit = 1 } "
            + 'finally { Write-Output ("' + ENDE_MARKE + ' " + $ksExit) } }')


def _haken_ist_ok(ist, namen, persoenlich=False) -> bool:
    """Nur die Formen, die sammle() erzeugt, mit Namen aus der Frage: sonst kaeme Fremdtext in die Ausgabe."""
    if ist == "vorhanden":
        return True
    if not isinstance(ist, str):
        return False
    gruende = {"%s (%s)" % (n, g) for n in namen for g in HAKEN_GRUENDE}
    if persoenlich:  # je Datei "<Gattung>: fehlt|anders: ..."
        for teil in ist.split("; "):
            treffer = PERSOENLICH_MUSTER.fullmatch(teil)
            if treffer is None:
                return False
            art, rest = treffer.group(2), treffer.group(3)
            if art == "fehlt":
                if rest.removesuffix(" (Datei fehlt)") not in namen:
                    return False
            elif not all(stueck in gruende for stueck in rest.split(", ")):
                return False
        return True
    for teil in ist.split("; "):
        gattung = next((g for g in HAKEN_GATTUNGEN if teil.startswith(g + ": ")), None)
        if gattung is not None:
            teil = teil[len(gattung) + 2:]
        if teil in ("anders: unbekannter KS-Haken", "anders: Haken abgeschaltet"):
            continue
        if teil.startswith("fehlt: ") and gattung is None:
            erlaubt, teil = set(namen), teil[7:].removesuffix(" (Datei fehlt)")
        elif teil.startswith("anders: "):
            erlaubt, teil = gruende, teil[8:]
        else:
            return False
        if not all(stueck in erlaubt for stueck in teil.split(", ")):
            return False
    return True


def _fern_ist_form(daten, haken_namen=None, persoenlich=()):
    """Antwort des Zielrechners ist Systemgrenze: Liste von Objekten mit id, ist, lage, hinweis; nur diese Felder
    werden uebernommen. Rueckgabe Dict id -> {"id","ist","hinweis"} oder None bei falscher Form."""
    if not isinstance(daten, list):
        return None
    roh: dict = {}
    for e in daten:
        if not isinstance(e, dict) or not all(k in e for k in ("id", "ist", "lage", "hinweis")):
            return None
        zid, ist, lage, hinweis = e["id"], e["ist"], e["lage"], e["hinweis"]
        if not isinstance(zid, str) or zid in roh:
            return None
        if ist is not None and type(ist) not in (str, int, bool):
            return None
        if lage not in ("gemessen", "nicht_messbar") or (ist is None) != (lage == "nicht_messbar"):
            return None
        if hinweis is not None and not isinstance(hinweis, str):
            return None
        if zid.startswith("haken:") and ist is not None and not _haken_ist_ok(
                ist, (haken_namen or {}).get(zid, ()), zid in persoenlich):
            return None
        # Fremdtext-Verbot: der Hinweis des Zielrechners wird nur auf seine Form geprueft und dann verworfen; der Text
        # entsteht neu aus dem bekannten Zustand. "Programm nicht gefunden" bleibt nur bei wortgleicher Meldung.
        if ist is None:
            neu = HINWEIS_PROGRAMM_FEHLT if zid.startswith("anmeldung:") and hinweis == HINWEIS_PROGRAMM_FEHLT else HINWEIS_NICHT_MESSBAR
        elif zid.startswith("anmeldung:") and ist == "Anmeldung offen":
            neu = HINWEIS_GH_OFFEN
        else:
            neu = None
        roh[zid] = {"id": zid, "ist": ist, "hinweis": neu}
    return roh


def _cursor_zahl(cursor):
    """Cursor sind Text (Bau-Schritt 0); als Zahl gelesen nur, wenn er aus ASCII-Ziffern besteht, sonst None."""
    return int(cursor) if cursor.isascii() and cursor.isdigit() else None


def _fern_lesen(orca_befehl, rechner, handle, befehl, warnungen):
    """Leseschleife mit Cursor und Pause. Rueckgabe (ende, ist_zeilen, ausgabe, fehler): fehler None oder
    (Zustand, Hinweis); `ausgabe` sind die Zeilen ohne Echo und ohne Marken (nur ihre Zahl geht in den Hinweis).
    Je Lesung mit neuer Ausgabe eine Fortschrittszeile auf stderr, ohne neue Ausgabe hoechstens eine je
    FERN_FORTSCHRITT_LESUNGEN Lesungen (fester Text mit Zahl, kein Fremdtext; kein Zeitwert). `warnungen` bekommt
    einen festen Text, wenn Orca `truncated` meldet; `limited` heisst nur "weiterlesen mit nextCursor", keine Warnung.
    Ende des Terminals ist nur `status` `exited` (Bau-Schritt 0 W2-4: running | exited | unknown); `unknown`, ein
    fehlender oder ein fremder Wert wird wie `running` mit Pause weitergelesen."""
    cursor = "0"
    hoechster = 0  # hoechster bisher gesehener Cursor als Zahl (die erste Anfrage liest ab "0")
    ende = None
    lesungen = 0
    ist_zeilen: list = []
    ausgabe: list = []
    while True:
        ergebnis, code, hinweis = _orca_json(orca_befehl, ["terminal", "read", "--environment", rechner,
                                                           "--terminal", handle, "--cursor", cursor])
        if hinweis is not None:
            zustand = NICHT_ERREICHBAR if code == FERN_NICHT_ERREICHBAR else NICHT_MESSBAR
            return None, ist_zeilen, ausgabe, (zustand, "Terminal lesen: " + hinweis)
        terminal = ergebnis.get("terminal") if isinstance(ergebnis, dict) else None
        tail = terminal.get("tail") if isinstance(terminal, dict) else None
        if not isinstance(tail, list) or not all(isinstance(z, str) for z in tail):
            return None, ist_zeilen, ausgabe, (NICHT_MESSBAR, "Terminal-Ausgabe ohne lesbare Zeilen")
        weiter = terminal.get("nextCursor")
        if isinstance(weiter, bool) or not isinstance(weiter, (str, int)) or str(weiter) == "":
            return None, ist_zeilen, ausgabe, (NICHT_MESSBAR, "Terminal-Ausgabe ohne nextCursor")
        cursor = str(weiter)
        zahl = _cursor_zahl(cursor)
        waechst = zahl is not None and zahl > hoechster
        if waechst:
            hoechster = zahl
        lesungen += 1
        if tail:
            _schritt("orca terminal read: Lesung %d, neue Ausgabe" % lesungen)
        elif lesungen % FERN_FORTSCHRITT_LESUNGEN == 0:
            _schritt("orca terminal read: Lesung %d, noch keine neue Ausgabe" % lesungen)
        if terminal.get("truncated") is True and HINWEIS_GEKUERZT not in warnungen:
            warnungen.append(HINWEIS_GEKUERZT)
        for zeile in tail:
            # Echo des eingegebenen Befehls zaehlt nicht (Vorbild); Orca kuerzt ein langes Echo vorne (Bau-Schritt 0),
            # darum zaehlt auch jedes Teilstueck des gesendeten Befehls als Echo.
            ist_echo = HUELLEN_ANFANG in zeile or (zeile != "" and zeile in befehl)
            if ist_echo or zeile.startswith("PS "):
                # Eine blanke Eingabeaufforderung kann vor Ergebnis und Endmarke stehen (Vorbild: tests/test_orca_ticket.py
                # :2274-2276); sie zaehlt nicht, die Schleife endet nur an Marke, Terminal-Ende, Lesefehler oder Strg-C.
                continue
            if ENDE_MUSTER.fullmatch(zeile):
                ende = int(zeile.split()[1])
            elif zeile.startswith(IST_MARKE + " "):
                ist_zeilen.append(zeile[len(IST_MARKE) + 1:])
            else:
                ausgabe.append(zeile)
        if ende is not None:
            return ende, ist_zeilen, ausgabe, None
        if terminal.get("status") == "exited":
            # Zu Ende lesen (Audit q): Ist der Terminal beendet, kann die Marke noch im ungelesenen Rest stehen. Gelesen
            # ist alles erst, wenn nextCursor gleich latestCursor ist (Bau-Schritt 0 W2-4: "keep paging with nextCursor
            # while limited is true and nextCursor differs from latestCursor"; latestCursor darf fehlen). Ohne Pause wird
            # nur weitergelesen, solange nextCursor als Zahl groesser ist als jeder fruehere Wert (sonst endet die
            # Schleife: kein Endlos-Lesen bei springendem Cursor). Mit lesbarem latestCursor muss er von nextCursor
            # abweichen; fehlt er (oder ist unlesbar), wird weitergelesen, bis eine Lesung ohne neue Zeilen kommt.
            letzter = terminal.get("latestCursor")
            hat_letzten = isinstance(letzter, (str, int)) and not isinstance(letzter, bool)
            if waechst and (str(letzter) != cursor if hat_letzten else bool(tail)):
                continue
            return None, ist_zeilen, ausgabe, (NICHT_MESSBAR, "Terminal ohne Endmarke beendet")
        time.sleep(FERN_LESEPAUSE_S)


def _fern_terminal(orca_befehl, rechner, klon, fragen, huelle):
    """Terminal anlegen, lesen, auswerten. `huelle` (Dict mit "handle", "befehl_laenge") wird gefuellt, damit der
    Aufrufer im finally schliessen kann. Rueckgabe (Zustand, Hinweis, roh)."""
    befehl = _fern_befehl(klon, fragen)
    huelle["befehl_laenge"] = len(befehl)
    _schritt("orca terminal create")
    huelle["create_gesendet"] = True  # ab hier kann am Zielrechner ein Tab entstanden sein, auch wenn die Antwort fehlt
    ergebnis, code, hinweis = _orca_json(orca_befehl, ["terminal", "create", "--environment", rechner,
                                                       "--worktree", "path:" + klon, "--shell", "powershell.exe",
                                                       "--command", befehl])
    if hinweis is not None:
        return (NICHT_ERREICHBAR if code == FERN_NICHT_ERREICHBAR else NICHT_MESSBAR), "Terminal anlegen: " + hinweis, None
    terminal = ergebnis.get("terminal") if isinstance(ergebnis, dict) else None
    handle = terminal.get("handle") if isinstance(terminal, dict) else None
    if not isinstance(handle, str) or not handle:
        return NICHT_MESSBAR, "Terminal-Anlage ohne handle", None
    huelle["handle"] = handle
    _schritt("orca terminal read")
    ende, ist_zeilen, ausgabe, fehler = _fern_lesen(orca_befehl, rechner, handle, befehl, huelle["warnungen"])
    if fehler is not None:
        return fehler[0], fehler[1], None
    # Fremdtext-Verbot: der Hinweis nennt nur Fall, Exit-Code und Zahl der Ausgabe-Zeilen, nie eine Zeile daraus.
    if ende != 0:
        return NICHT_MESSBAR, "Sammler ohne Ergebnis (Exit %d, %d Zeilen Ausgabe)" % (ende, len(ausgabe)), None
    if len(ist_zeilen) != 1:
        return NICHT_MESSBAR, "Sammler ohne Ergebnis (%d Ist-Zeilen, %d Zeilen Ausgabe)" % (len(ist_zeilen), len(ausgabe)), None
    try:
        daten = json.loads(ist_zeilen[0])
    except ValueError:
        return NICHT_MESSBAR, "Ist-Zeile unlesbar", None
    haken = fragen.get("haken", [])
    roh = _fern_ist_form(daten, {f["id"]: [e["name"] for e in f["erwartet"]] for f in haken},
                         {f["id"] for f in haken if f["basis"] == "persoenlich"})
    if roh is None:
        return NICHT_MESSBAR, "Ist-Zeile hat falsche Form", None
    return ERHOBEN, None, roh


def ist_fern(soll, rechner, rechner_pfad=RECHNER_DATEI, orca_befehl=None, rechner_daten=None):
    """Ist-Stand eines anderen Rechners ueber Orca (`--environment <rechner>`), nur lesend.

    Laien-Ebene: Fragt Orca, ob der Rechner antwortet, oeffnet dort kurz ein Terminal-Fenster, laesst den Sammler
    lesen, was dort ist, und schliesst das Fenster wieder. Antwortet der Rechner nicht, steht er als "nicht erreichbar"
    da, nie als "gleich". Technik: Ablauf des Plans "Fern-Weg": (1) orca mcp list, (2) klon_pfad() @
    scripts/orca_ticket.py, (3) Huelle nach fern_beenden() mit dem Sammler-Quelltext (base64, python -c), (4) Lesen mit
    Cursor und FERN_LESEPAUSE_S bis zur Endmarke KS_ABGLEICH_EXIT, (5) terminal close im finally. Gueltig ist ein
    Ergebnis nur mit Marke Exit 0 und genau einer Ist-Zeile KS_ABGLEICH_IST. Kein Zeitwert, kein Schreiben am Ziel.
    Rueckgabe: {"rechner", "zustand": erhoben | nicht_erreichbar | nicht_messbar, "hinweis" (Text oder None),
    "ist" (je Soll-Zeile genau ein Eintrag wie bei ist_lokal(); bei nicht_erreichbar lage "nicht_erreichbar" und ist
    None; scheitert erst der Terminal-Teil, bleiben die MCP-Zeilen gemessen), "warnungen" (Liste Text),
    "befehl_laenge" (len des gesendeten Befehls oder None)}.
    Die Leseschleife endet nur an der Marke, am Ende des Terminals (`exited`) ohne Marke (erst nach dem Lesen des Rests
    bis latestCursor), an einem Lesefehler oder an Strg-C; eine
    blanke Eingabeaufforderung "PS ..." zaehlt nicht. Strg-C schliesst das Terminal und ergibt nicht_messbar mit
    Hinweis "abgebrochen"; ein Strg-C beim Schliessen laesst ein vollstaendiges Ist stehen. In beiden Faellen ist das
    Feld "abgebrochen" (bool, sonst False) wahr; den Exit-Code 4 setzt abgleich() (W2-4). Jede andere Ausnahme beim
    Schliessen oder bei der Fortschrittszeile behaelt Ergebnis und Handgriff-Warnung.
    `rechner_daten`: gemerkte config/rechner.json des Laders (siehe fragen_aus_soll). Der Klon des Zielrechners kommt
    weiter aus orca_ticket.klon_pfad(), das config/rechner.json selbst liest (Fundstelle im Bericht)."""
    zeilen = [z for z in soll_zeilen(soll, rechner) if _text(z.get("id"))]
    fragen, vorab = fragen_aus_soll(soll, rechner, rechner_pfad, rechner_daten)
    warnungen: list = []
    huelle: dict = {"handle": None, "befehl_laenge": None, "create_gesendet": False, "warnungen": warnungen}
    namen, mcp_hinweis = None, None
    zustand, hinweis, roh = NICHT_MESSBAR, None, None
    abgebrochen = False
    try:
        orca_befehl, hinweis = _orca_suchweg(orca_befehl)
        if orca_befehl is not None:
            namen, mcp_hinweis, code = _mcp_namen(orca_befehl, rechner)
            if code == FERN_NICHT_ERREICHBAR:
                zustand, hinweis = NICHT_ERREICHBAR, "Orca meldet den Rechner als nicht erreichbar"
            elif namen is None:  # anderer Fehler oder kein JSON: nicht messbar, Schluss fuer diesen Rechner
                zustand, hinweis = NICHT_MESSBAR, "mcp list: " + mcp_hinweis
            else:
                try:
                    import orca_ticket
                except (Exception, SystemExit):  # Import-Grenze: orca_ticket kann beim Laden scheitern; Fehlertext nie weitergeben
                    orca_ticket = None
                    hinweis = "orca_ticket nicht ladbar"
                if orca_ticket is not None:
                    klon = None
                    try:
                        _schritt("klon_pfad")
                        klon = orca_ticket.klon_pfad(_FernNaht(orca_befehl), rechner)
                    except (orca_ticket.Abbruch, ValueError, OSError) as exc:
                        if _ursache_code(exc) == FERN_NICHT_ERREICHBAR:
                            zustand, hinweis = NICHT_ERREICHBAR, "Orca meldet den Rechner als nicht erreichbar"
                        else:
                            hinweis = "Klon am Rechner nicht bestimmbar"
                    else:
                        if not isinstance(klon, str) or not klon.strip():
                            klon, hinweis = None, "Klon am Rechner nicht bestimmbar"
                    if klon is not None:
                        zustand, hinweis, roh = _fern_terminal(orca_befehl, rechner, klon, fragen, huelle)
    except KeyboardInterrupt:
        zustand, hinweis, roh = NICHT_MESSBAR, "abgebrochen", None
        abgebrochen = True
    finally:
        if huelle["handle"] is not None:
            # Der Schliessversuch kommt vor jeder Ausgabe (Audit p): keine Fortschrittszeile kann ihn oder die Warnung
            # mit dem Handgriff ueberspringen.
            fehler = None
            try:
                _, _, fehler = _orca_json(orca_befehl, ["terminal", "close", "--environment", rechner,
                                                        "--terminal", huelle["handle"]])
            except KeyboardInterrupt:  # Strg-C beim Schliessen: kein Traceback; ein vollstaendiges Ist bleibt, sonst "abgebrochen"
                fehler = "abgebrochen"
                abgebrochen = True
                if zustand != ERHOBEN:
                    zustand, hinweis, roh = NICHT_MESSBAR, "abgebrochen", None
            except Exception as exc:  # Aufraeum-Grenze (W2-4): jede andere Ausnahme (auch RecursionError aus der Antwort) ist ein gescheiterter Schliessversuch; Ergebnis und Handgriff bleiben, nur der Typname wird genannt, kein Fremdtext
                fehler = "Schliessen warf " + type(exc).__name__
            if fehler is not None:
                warnungen.append("Terminal nicht geschlossen; von Hand: orca terminal close --environment %s "
                                 "--terminal %s" % (rechner, huelle["handle"]))
            try:
                _schritt("orca terminal close")
            except KeyboardInterrupt:  # Strg-C bei der Fortschrittszeile nach dem Schliessen: das Terminal ist schon zu
                abgebrochen = True
                if zustand != ERHOBEN:
                    zustand, hinweis, roh = NICHT_MESSBAR, "abgebrochen", None
        elif huelle["create_gesendet"]:
            warnungen.append("Terminal am %s womoeglich offen; von Hand pruefen: orca terminal list --environment %s"
                             % (rechner, rechner))
    if zustand == NICHT_ERREICHBAR:
        ist = _ist_zeilen(zeilen, vorab, None, None, None, None, nicht_erreichbar=hinweis)
    else:
        # Ohne eigenen MCP-Hinweis (Fehler vor `mcp list`) traegt die MCP-Zeile den Gesamt-Hinweis als Grund.
        ist = _ist_zeilen(zeilen, vorab, namen, mcp_hinweis or (hinweis if namen is None else None), roh,
                          hinweis or "nicht erhoben")
    return {"rechner": rechner, "zustand": zustand, "hinweis": hinweis, "ist": ist, "warnungen": warnungen,
            "befehl_laenge": huelle["befehl_laenge"], "abgebrochen": abgebrochen}


# --------------------------------------------------------------------------- #
# RV-4-W2-4: Vergleichen, urteilen, melden (nur Speicher: weder Prozess noch Netz; gemessen wird in ist_lokal/ist_fern)
# --------------------------------------------------------------------------- #
# Zeilen-Status und Urteile (feste Namen); NICHT_ERREICHBAR und NICHT_MESSBAR stehen oben (Fern-Weg) und gelten hier mit.
GLEICH, BEGRUENDET, UNBEGRUENDET, ANMELDUNG_OFFEN = "gleich", "begruendet", "unbegruendet", "anmeldung_offen"
URTEIL_EXIT = {GLEICH: EXIT_OK, BEGRUENDET: EXIT_OK, UNBEGRUENDET: EXIT_UNBEGRUENDET,
               NICHT_MESSBAR: EXIT_NICHT_MESSBAR, NICHT_ERREICHBAR: EXIT_NICHT_ERREICHBAR}
GRUND_SOLL_UNGEMESSEN = "Soll ungemessen"
GRUND_IST_FEHLT = "Ist-Zeile fehlt"
HINWEIS_ABGEBROCHEN = "abgebrochen"
HINWEIS_MESSUNG_AUSNAHME = "Messung warf eine Ausnahme: "  # dahinter nur der Typname


def _norm_pfad(text: str) -> str:
    """Normalform fuer Pfade: Schraegstriche, ohne Schluss-Strich, ohne Gross-/Kleinschreibung, getrimmt."""
    return text.strip().replace("\\", "/").rstrip("/").casefold()


def _als_text(wert) -> str:
    return ("true" if wert else "false") if isinstance(wert, bool) else str(wert)


def _norm_wert(zid: str, wert) -> str:
    """Text getrimmt ohne Gross-/Kleinschreibung; beim Ablage-Ort in Pfad-Normalform."""
    return _norm_pfad(_als_text(wert)) if zid.startswith("ablage:") else _als_text(wert).strip().casefold()


def _ist_gleich(zid: str, soll, ist) -> bool:
    """"gleich" je Art: Pfad `ist` ist "vorhanden"; Ablage-Ort beide in Normalform; Einstellung gleicher Typ und Wert
    (True ist nicht 1, Text "1" ist nicht 1); uebrige Text getrimmt ohne Gross-/Kleinschreibung."""
    if zid.startswith("pfad:"):
        return _norm_wert(zid, ist) == "vorhanden"
    if zid.startswith("einstellung:"):
        return type(soll) is type(ist) and soll == ist
    return _norm_wert(zid, soll) == _norm_wert(zid, ist)


def _text_oder_leer(wert) -> str:
    return "" if wert is None else wert


def _vergleiche(zeilen, ist_zeilen, eintraege, pfade):
    """Soll gegen Ist je Zeile. `ist_zeilen` kommt aus ist_lokal()/ist_fern() (je Zeile {"id","ist","lage","hinweis"}),
    `eintraege` ist Dict id -> Eintrag der Abweichungs-Liste dieses Rechners, `pfade` Dict id -> aufgeloester Soll-Pfad
    (fragen_aus_soll). Rueckgabe (Zeilen, Hinweise, offene Anmeldungen); Zeilen je {"id","soll","ist","status","grund"}.
    Reihenfolge der Entscheidung: nicht erreichbar, Soll null, Ist nicht messbar, Anmeldung offen, gleich, passender
    Eintrag, sonst unbegruendet. Ein Messfehler wird nie gleich und nie "fehlt"."""
    nach_id = {e["id"]: e for e in ist_zeilen}
    ergebnis: list = []
    hinweise: list = []
    anmeldungen: list = []
    gesehen: set = set()
    for z in zeilen:
        zid = z["id"]
        if zid in gesehen:  # doppelte id meldet der Lader als Datenfehler (Exit 5); hier nie zweimal beurteilen
            continue
        gesehen.add(zid)
        soll = pfade[zid] if "soll_aus" in z else z["soll"]
        e = nach_id.get(zid)
        eintrag = eintraege.get(zid)
        ist = None if e is None else e["ist"]
        if e is None:
            status, grund = NICHT_MESSBAR, GRUND_IST_FEHLT
        elif e["lage"] == NICHT_ERREICHBAR:
            status, grund = NICHT_ERREICHBAR, _text_oder_leer(e["hinweis"])
        elif soll is None:
            status, grund = NICHT_MESSBAR, GRUND_SOLL_UNGEMESSEN
        elif e["lage"] == NICHT_MESSBAR:
            status, grund = NICHT_MESSBAR, _text_oder_leer(e["hinweis"])
        elif zid.startswith("anmeldung:") and ist == "Anmeldung offen":
            status, grund = ANMELDUNG_OFFEN, _text_oder_leer(e["hinweis"])
            anmeldungen.append(zid)
        elif _ist_gleich(zid, soll, ist):
            status, grund = GLEICH, ""
            if eintrag is not None:
                hinweise.append("Eintrag ohne Abweichung: " + zid)
        elif eintrag is not None and _norm_wert(zid, eintrag["ist"]) == _norm_wert(zid, ist):
            status, grund = BEGRUENDET, eintrag["grund"]
        else:
            status, grund = UNBEGRUENDET, ""
            if eintrag is not None:
                hinweise.append("Eintrag mit anderem ist: %s (Eintrag: %s)" % (zid, eintrag["ist"]))
        ergebnis.append({"id": zid, "soll": soll, "ist": ist, "status": status, "grund": grund})
    return ergebnis, hinweise, anmeldungen


def _rechner_urteil(zustand: str, zeilen) -> str:
    """nicht erreichbar, sonst unbegruendet vor nicht messbar vor begruendet vor gleich."""
    if zustand == NICHT_ERREICHBAR:
        return NICHT_ERREICHBAR
    stati = {z["status"] for z in zeilen}
    if UNBEGRUENDET in stati:
        return UNBEGRUENDET
    if zustand == NICHT_MESSBAR or NICHT_MESSBAR in stati:
        return NICHT_MESSBAR
    return BEGRUENDET if BEGRUENDET in stati else GLEICH


def _gesamt_exit(urteile, abgebrochen: bool) -> int:
    if abgebrochen:  # Strg-C ist immer Exit 4, auch neben einer unbegruendeten Abweichung
        return EXIT_NICHT_MESSBAR
    codes = {URTEIL_EXIT[u] for u in urteile}
    return next(c for c in EXIT_RANGFOLGE if c in codes or c == EXIT_OK)


def _zeilen_eines_rechners(soll, name):
    return [z for z in soll_zeilen(soll, name) if _text(z.get("id"))]


def _ohne_messung(soll, name, hinweis, abgebrochen=False, warnungen=()):
    """Messergebnis ohne Messung: jede Zeile nicht messbar mit festem Grund (Messfehler ist nie ein Urteil).
    `warnungen`: schon vorliegende Warnungen dieses Rechners (Nachtrag i, etwa der Handgriff zum offenen Terminal)."""
    ist = _ist_zeilen(_zeilen_eines_rechners(soll, name), {}, None, hinweis, None, hinweis)
    return {"rechner": name, "zustand": NICHT_MESSBAR, "hinweis": hinweis, "ist": ist, "warnungen": list(warnungen),
            "abgebrochen": abgebrochen}


def _messe(soll, name, ich, rd: _RechnerDaten):
    """Der eigene Rechner ueber ist_lokal(), jeder andere ueber ist_fern(); gleiche Ergebnisform. `rd` ist die einmal
    gelesene config/rechner.json des Laders."""
    if name == ich:
        ist = ist_lokal(soll, name, rechner_pfad=rd.pfad, rechner_daten=rd)
        return {"rechner": name, "zustand": ERHOBEN, "hinweis": None, "ist": ist, "warnungen": [], "abgebrochen": False}
    return ist_fern(soll, name, rechner_pfad=rd.pfad, rechner_daten=rd)


def _bewerte(soll, abw, name, mess, rd: _RechnerDaten):
    zeilen = _zeilen_eines_rechners(soll, name)
    eintraege = {e["id"]: e for e in abw["rechner"][name]}
    fragen, _ = fragen_aus_soll(soll, name, rd.pfad, rd)
    pfade = {p["id"]: p["pfad"] for p in fragen["pfade"]}
    rows, hinweise, anmeldungen = _vergleiche(zeilen, mess["ist"], eintraege, pfade)
    eintrag = soll["rechner"].get(name) if isinstance(soll.get("rechner"), dict) else None
    rolle = eintrag.get("rollen") if isinstance(eintrag, dict) else None
    rollen = list(rolle) if isinstance(rolle, list) else []
    return {"rechner": name, "rollen": rollen, "urteil": _rechner_urteil(mess["zustand"], rows), "hinweis": mess["hinweis"],
            "zeilen": rows, "anmeldungen_offen": anmeldungen, "hinweise": hinweise, "warnungen": list(mess["warnungen"])}


def _finde_rechner(name, namen):
    """Kanonischer Rechner-Name aus der Soll-Datei, ohne Gross-/Kleinschreibung; None wenn unbekannt."""
    return next((n for n in namen if n.casefold() == name.strip().casefold()), None)


def _anzeige(wert) -> str:
    return "-" if wert is None else str(wert)


def _ausgabe_text(ergebnisse, exit_code: int, abgebrochen: bool) -> None:
    for r in ergebnisse:
        print("Rechner %s: Urteil %s%s" % (r["rechner"], r["urteil"], "" if r["hinweis"] is None else " (%s)" % r["hinweis"]))
        for z in r["zeilen"]:
            print("  %s | soll %s | ist %s | %s%s" % (z["id"], _anzeige(z["soll"]), _anzeige(z["ist"]), z["status"],
                                                   " | Grund: " + z["grund"] if z["grund"] != "" else ""))
        for h in r["hinweise"]:
            print("  Hinweis: " + h)
        for w in r["warnungen"]:
            print("  Warnung: " + w)
    if abgebrochen:
        print("nicht messbar: abgebrochen")
    print(SATZ_VORHANDEN)
    for r in ergebnisse:
        for a in r["anmeldungen_offen"]:
            print("Anmeldung offen: %s (%s)" % (a, r["rechner"]))
        for z in r["zeilen"]:
            if z["id"].startswith("anmeldung:") and z["status"] == NICHT_MESSBAR:
                print("Anmeldung nicht messbar: %s (%s)" % (z["id"], r["rechner"]))
        if any(z["id"].startswith("anmeldung:") and z["status"] == NICHT_ERREICHBAR for z in r["zeilen"]):
            print("Anmeldungen nicht erhoben: %s (nicht erreichbar)" % r["rechner"])
    print(ZEILE_NICHT_GEMESSEN)
    print("Exit %d" % exit_code)


def _ausgabe_json(ergebnisse, exit_code: int) -> None:
    print(json.dumps({"exit": exit_code, "rechner": ergebnisse}, ensure_ascii=True))


def _ausgabe_fehler(args, fehler) -> None:
    if args.json:
        print(json.dumps({"exit": EXIT_DATEN, "fehler": [str(f) for f in fehler]}, ensure_ascii=True))
    else:
        for f in fehler:
            print(f)
        print("Daten ungueltig: %d Fehler" % len(fehler))


def _schreibe_aus(schreibe) -> bool:
    """Fuehrt die Ausgabe aus und leert stdout. Rueckgabe False, wenn stdout fehlt (None) oder geschlossen ist, oder wenn
    Schreiben oder Leeren mit OSError scheiterte (zu geschlossene Pipe, Platte voll): kein Traceback; nur ein fester Text
    auf stderr, soweit stderr noch geht. Ein anderer Fehler aus `schreibe()` bei offenem stdout bleibt sichtbar."""
    ziel = sys.stdout
    if ziel is not None and not getattr(ziel, "closed", False):
        try:
            schreibe()
            sys.stdout.flush()
            return True
        except OSError:  # Ausgabe-Grenze: die Fehlerursache steht nicht im Ergebnis, nur der feste Text
            pass
    _auf_devnull(ziel)  # Nachtrag j: sonst scheitert das Leeren beim Beenden noch einmal (Exit 120 statt 4 oder 5)
    _auf_stderr("Ausgabe nicht schreibbar")
    return False


def _gib_aus(args, ergebnisse, exit_code: int, abgebrochen: bool) -> bool:
    """Gibt das Ergebnis aus; False, wenn die Ausgabe scheiterte (siehe _schreibe_aus)."""
    if args.json:
        return _schreibe_aus(lambda: _ausgabe_json(ergebnisse, exit_code))
    return _schreibe_aus(lambda: _ausgabe_text(ergebnisse, exit_code, abgebrochen))


class _Lauf:
    """Zwischenstand eines abgleich()-Laufs: Strg-C an jeder Stelle findet hier, was schon beurteilt ist."""

    def __init__(self):
        self.rd = None            # config/rechner.json, einmal gelesen und gemerkt
        self.soll = None
        self.abw = None
        self.auswahl = None       # Rechner-Namen in Ausgabe-Reihenfolge; None, solange sie nicht feststehen
        self.ergebnisse: list = []
        self.messungen: dict = {}  # Rechner -> Messergebnis, sobald es vorliegt (seine Warnungen bleiben bei Strg-C)
        self.ausgabe_begonnen = False


def _abbruch(args, lauf: _Lauf) -> int:
    """Strg-C irgendwo im Ablauf: fertig beurteilte Rechner bleiben, jeder weitere ausgewaehlte steht als nicht messbar
    mit "abgebrochen"; Exit 4. Kam Strg-C schon waehrend der Ausgabe, wird nicht noch einmal ausgegeben. Ein zweites
    Strg-C im Aufraeumen endet ebenfalls ohne Traceback mit Exit 4."""
    try:
        if not lauf.ausgabe_begonnen:
            fertig = {r["rechner"] for r in lauf.ergebnisse}
            for name in lauf.auswahl or []:
                if name not in fertig:
                    warnungen = lauf.messungen[name]["warnungen"] if name in lauf.messungen else ()
                    mess = _ohne_messung(lauf.soll, name, HINWEIS_ABGEBROCHEN, True, warnungen)
                    lauf.ergebnisse.append(_bewerte(lauf.soll, lauf.abw, name, mess, lauf.rd))
            lauf.ausgabe_begonnen = True
            _gib_aus(args, lauf.ergebnisse, EXIT_NICHT_MESSBAR, True)
    except KeyboardInterrupt:
        pass
    return EXIT_NICHT_MESSBAR


def abgleich(args) -> int:
    """Soll gegen Ist je Zeile und Rechner, Zuordnung zu den Eintraegen der Abweichungs-Liste, Urteil je Rechner.

    Laien-Ebene: Schaut nach, ob jeder Rechner so ist wie vorgesehen, und nennt jede Abweichung mit Grund oder als
    unbegruendet; eine unbegruendete Abweichung endet mit Fehler-Code. Technik: siehe Modul-Docstring (Exit-Codes).
    Der ganze Ablauf vom Laden bis nach der Ausgabe steht unter der Behandlung von Strg-C (Exit 4)."""
    lauf = _Lauf()
    try:
        return _abgleich(args, lauf)
    except KeyboardInterrupt:
        return _abbruch(args, lauf)


def _abgleich(args, lauf: _Lauf) -> int:
    lauf.rd = rd = _RechnerDaten(RECHNER_DATEI, [])
    # Soll-Datei, Abweichungs-Liste und config/rechner.json werden hier je genau einmal gelesen; alles Weitere
    # (Messen, Bewerten) arbeitet mit diesen Daten und liest keine der drei Dateien noch einmal.
    soll, abw, fehler = _lade_alles(args.soll, args.abweichungen, rd, rechner_json_pflicht=True)
    if fehler:
        lauf.ausgabe_begonnen = True
        _schreibe_aus(lambda: _ausgabe_fehler(args, fehler))  # scheitert die Ausgabe, bleibt der Daten-Befund Exit 5
        return EXIT_DATEN
    lauf.soll, lauf.abw = soll, abw
    namen = list(soll["rechner"])
    ich_name = args.ich if args.ich is not None else os.environ.get("COMPUTERNAME")  # Systemgrenze: Umgebung
    ich = None if ich_name is None else _finde_rechner(ich_name, namen)
    if ich is None:
        _auf_stderr("Rechner nicht erkennbar; mit --ich <name> nennen (bekannt: %s)" % ", ".join(namen))
        return EXIT_BEDIENUNG
    if args.nur_ich:
        auswahl = [ich]
    elif args.rechner:
        gewaehlt = {_finde_rechner(n, namen) for n in args.rechner}
        if None in gewaehlt:
            _auf_stderr("Rechner unbekannt bei --rechner (bekannt: %s)" % ", ".join(namen))
            return EXIT_BEDIENUNG
        auswahl = [n for n in namen if n in gewaehlt]
    else:
        auswahl = namen
    lauf.auswahl = auswahl
    abgebrochen = False
    for name in auswahl:
        if abgebrochen:
            mess = _ohne_messung(soll, name, HINWEIS_ABGEBROCHEN, True)
        else:
            _schritt("Abgleich Rechner " + name)  # Strg-C hier geht an den Abbruch von abgleich()
            try:
                mess = _messe(soll, name, ich, rd)
            except KeyboardInterrupt:
                mess = _ohne_messung(soll, name, HINWEIS_ABGEBROCHEN, True)
            except Exception as exc:  # Mess-Grenze: eine unerwartete Ausnahme macht diesen Rechner nicht messbar (ein Traceback endete mit Exit 1 und laese sich als "unbegruendet"); nur der Typname wird genannt, die uebrigen Rechner werden gemessen
                mess = _ohne_messung(soll, name, HINWEIS_MESSUNG_AUSNAHME + type(exc).__name__)
            abgebrochen = mess["abgebrochen"]
        lauf.messungen[name] = mess
        lauf.ergebnisse.append(_bewerte(soll, abw, name, mess, rd))
    code = _gesamt_exit([r["urteil"] for r in lauf.ergebnisse], abgebrochen)
    lauf.ausgabe_begonnen = True
    if not _gib_aus(args, lauf.ergebnisse, code, abgebrochen):
        return EXIT_NICHT_MESSBAR  # das Urteil wurde nicht ausgeliefert: nicht messbar, nie Exit 1 (Nachtrag h)
    return code


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Rechner-Soll-Daten laden, pruefen und gegen den Ist-Stand der Rechner "
                                                 "abgleichen (nur lesend).")
    sub = parser.add_subparsers(dest="befehl", required=True)
    pr = sub.add_parser("pruefen", help="Soll-Datei und Abweichungs-Liste pruefen; Exit 0 oder 5")
    pr.add_argument("--soll", default=str(SOLL_DATEI), help="Soll-Datei (Vorgabe config/rechner_soll.json)")
    pr.add_argument("--abweichungen", default=str(ABW_DATEI),
                    help="Abweichungs-Liste (Vorgabe config/rechner_abweichungen.json)")
    ab = sub.add_parser("abgleich", help="Soll gegen Ist je Rechner vergleichen; Exit 0 bis 5 (siehe Modul-Docstring)")
    ab.add_argument("--soll", default=str(SOLL_DATEI), help="Soll-Datei (Vorgabe config/rechner_soll.json)")
    ab.add_argument("--abweichungen", default=str(ABW_DATEI),
                    help="Abweichungs-Liste (Vorgabe config/rechner_abweichungen.json)")
    wahl = ab.add_mutually_exclusive_group()
    wahl.add_argument("--rechner", action="append", metavar="NAME",
                      help="nur diesen Rechner abgleichen (wiederholbar); Vorgabe: alle Rechner der Soll-Datei")
    wahl.add_argument("--nur-ich", action="store_true", help="nur den eigenen Rechner abgleichen")
    ab.add_argument("--ich", metavar="NAME", help="Name dieses Rechners (Vorgabe: Umgebungswert COMPUTERNAME)")
    ab.add_argument("--json", action="store_true", help="genau ein JSON-Objekt auf stdout")
    args = parser.parse_args(argv)
    # Fehlertexte nennen Ids und Pfade; ein Zeichen ausserhalb der Konsolen-Kodierung darf nicht abstuerzen.
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure") and not strom.closed:  # None und geschlossene Stroeme ueberspringen
            strom.reconfigure(encoding="utf-8", errors="backslashreplace")
    if args.befehl == "abgleich":
        return abgleich(args)
    fehler = pruefe(soll_pfad=args.soll, abw_pfad=args.abweichungen)
    if fehler:
        for f in fehler:
            print(f)
        print("Daten ungueltig: %d Fehler" % len(fehler))
        return EXIT_DATEN
    print("Daten gueltig")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
