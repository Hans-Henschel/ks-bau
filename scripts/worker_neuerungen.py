#!/usr/bin/env python3
"""SYS-WORKER-01 W10: Release-Zeilen holen und mit dem lokalen Bestand abgleichen.

Nur lesend, keine Zustandsdatei. gh verwendet dieselbe Naht wie worker_start.
Pipeline-Vertrag: alle Versionen in (installiert, neueste des Kanals]; nur bei
unlesbarer Installation Rückfall auf 2 im Erstlauf / danach 10 je Quelle;
300 Zeichen Zitat, 5 Auszuege a 200 Zeichen, 30 Treffer/Version (kein Lauf-Deckel:
jedes Programm wird in jedem Lauf abgefragt, ausser die GitHub-Grenze greift).
Diese Plan-Werte sind keine Zeitgrenzen. Uebergaenge/Verluste werden ausgegeben;
alles, was die Abdeckung des Laufs mindert, steht zusaetzlich in `eingeschraenkt`.
"""
import argparse
import ast
import builtins
import hashlib
import importlib.metadata
import json
import keyword
import os
import re
import sys
from datetime import date
from pathlib import Path
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.error import URLError
from urllib.parse import quote

from packaging.version import Version, InvalidVersion
import wurzeln  # (Papier-Namen)
from programm_liste import Register, _orte, saubere_zeilen, unsicher

from worker_start import Aussen, WorkerFehler

WERKZEUGE = ("claude-code", "codex", "opencode", "pi", "agy")
REPOS = {"claude-code": "anthropics/claude-code", "codex": "openai/codex",
         "opencode": "anomalyco/opencode", "pi": "earendil-works/pi",
         "agy": "google-antigravity/antigravity-cli"}
STICHWORTE = ("hook", "permission", "deny", "allow", "settings", "worktree", "subagent",
              "instructions", "AGENTS", "sandbox", "trust", "compact", "stash")
ERSTLAUF_VERSIONEN = 2
VERSIONEN_PRO_LAUF = 10
# Wert 20 · Quelle: W10-Rückfall-Vertrag, Plan T2667 E2.5 · Konsequenz:
# nur OHNE Installations-Anker höchstens 20 Commit-Betreffzeilen, laut ausgewiesen.
PROTOKOLL_RUECKFALL = 20
# Wert 2 · Quelle: Marktplatz-Messung 2026-11-19, Plan E1.6a · Konsequenz:
# ein marketplace.json plus höchstens ein plugin.json je Plugin, budgetiert via _api.
PLUGIN_MANIFEST_ABRUFE = 2
# Wert 30 · Quelle: Pipeline-Vertrag W10 (docs/worker/neuerungen.md) · Konsequenz: Treffer ueber 30 je
# Version werden nicht beurteilt, stehen aber mit Anzahl in `ueber_deckel` (kein stiller Verlust).
TREFFER_PRO_VERSION = 30
ZITAT_ZEICHEN = 300
AUSZUG_ZEICHEN = 200
# Wert 5 · Quelle: Pipeline-Vertrag W10 · Konsequenz: Zitat-Umfang je Treffer, kein Verlust an Treffern.
FUNDSTELLEN_PRO_TREFFER = 5
# Wert 5 · Quelle: bestehender Wert (W10-E4) · Konsequenz: kuerzere Namen (`Path`, `run`) liefern nie
# einen Treffer; die Zahl der verworfenen Kurznamen steht in `zaehler.kurznamen_verworfen`.
BEZEICHNER_MINDESTLAENGE = 5
# Wert 5000 Abrufe · Quelle: GitHub REST, angemeldet 5000/Stunde (abgerufen 2026-11-20):
# https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
# Konsequenz: zusätzliche absolute Höchstzahl; tatsächlich gilt die gelesene
# rate_limit-Restgrenze minus Sicherheitsabstand, offene Seiten werden laut gemeldet.
GITHUB_ABRUFE_JE_LAUF = 5000
# Wert 200 · Quelle: wie oben (Sicherheitsabstand zur stuendlichen GitHub-Grenze) · Konsequenz: wie oben.
GITHUB_RESTGRENZE_MIN = 200
# Wert 100 · Quelle: GitHub-API-Hoechstwert je Seite · Konsequenz: wenige Abrufe je Programm.
SEITE_GROSS = 100
# Wert 30 · Quelle: Messung 2026-11-19 (openai/codex: per_page=100 -> HTTP 504, 30 und 50 -> ok) ·
# Auch im Registerdatum-Weg: W10b-Auftrag Runde 9 / docs/worker/neuerungen.md.
# Konsequenz: Listen nach HTTP 5xx einmal wiederholt, since direkt mit 30 je Seite;
# dabei etwa 3,3-mal so viele Abrufe wie bei 100 fuer das betroffene
# Programm (der Lauf zaehlt sie in `zaehler.github_abrufe`).
SEITE_KLEIN = 30
# Ordner, die kein Bestand sind (eingefroren, Messungen abgeschlossen): Wert Belege-Ordner · Quelle: Hans 2026-11-19
# (Dauer-Hinweis auf 7 Alt-Belege ist ein Fehler), Ticket #2586 · Konsequenz: neue Dateien dort zaehlen nie als
# Quelle; Archive (`_archive` an jeder Stelle des Pfades) sind ebenfalls kein Bestand.
AUSGENOMMENE_ORTE = (wurzeln.REL_BELEGE + "/",)   # repo-relativ (git)
# Wert 4 · Quelle: aus Bau Runde 1 uebernommen (dort `range(4)`), BAUCH, nicht gemessen · Konsequenz: eine Ableitungskette
# `s2 = s1; s3 = s2; ...` tiefer als 4 wird nicht verfolgt, dort entsteht kein Treffer (kein falscher, aber ein
# moeglicherweise fehlender echter); Messweg: `zaehler.bindung_tiefe_erreicht` zaehlt die abgeschnittenen Ableitungen.
BINDUNG_ABLEITUNG_TIEFE = 4
# Schluessel im Stand (`staende`), der die je Programm bereits gemeldeten unlesbaren Tags merkt, damit ein
# Folgelauf nur neu hinzugekommene meldet. Form: `__unlesbar:<Stand-Schluessel des Programms>` -> Tags, durch
# Leerzeichen getrennt (Git-Tags enthalten keine Leerzeichen); fehlt der Schluessel, gilt alles als neu.
# Wert: kein Zahlenwert · Quelle: Echt-Lauf Runde 3 (ca. 35 Dauer-Warnungen je Lauf) · Konsequenz: der Stand waechst um die
# Tags der wenigen Programme mit unlesbaren Tags (heute rund 35 Namen), bekannte Tags werden nur gezaehlt
# (`zaehler.unlesbar_bekannt`), nicht still verworfen.
UNLESBAR_SCHLUESSEL = "__unlesbar:"
# Stand-Schluessel fuer Dauer-Einschraenkungen eines Programms (gleiches Prinzip): Fingerabdruecke (12 Hex-Zeichen
# aus Quelle+Grund, durch Leerzeichen getrennt). Nur Eintraege mit der Auswirkung `DAUER_AUSWIRKUNG` (Programm gar
# nicht abgleichbar: Quelle 404, nur Vorab-/Fremd-Tags) werden gemerkt; die Warnung bleibt immer sichtbar, nur der
# `eingeschraenkt`-Eintrag kommt erst wieder bei Neuem oder Geaendertem. Wert: 12 Zeichen je Eintrag · Quelle: Messung
# Echt-Lauf Runde 5 (2 solche Eintraege) · Konsequenz: bekannte werden gezaehlt (`zaehler.einschraenkung_bekannt`),
# nie still verworfen; ein voruebergehender Fehler (z. B. HTTP 504) im zweiten Lauf in Folge erscheint nicht erneut in
# `eingeschraenkt` (seine Warnung schon). Nach einem Lauf mit GitHub-Grenze werden die nicht abgefragten wieder gemeldet.
EINSCHR_SCHLUESSEL = "__einschr"
DAUER_AUSWIRKUNG = "Neuerungen dieses Programms nicht abgeglichen"
# Praefix-Woerter, die kein Paket sind (`nightly-20251119`, `latest-1.2.3`): solche Tags sind nie "Tag eines anderen
# Teilpakets", sondern bleiben laut unlesbar. Wert: 12 Woerter · Quelle: Echt-Lauf Runde 2 (`nightly-20251119`) und
# gaengige Release-Kanal-Namen (Plan-Wissen, nicht abgerufen) · Konsequenz: ein Teilpaket, das wirklich so hiesse,
# wuerde laut als unlesbar gemeldet (nicht still verworfen). Zusaetzlich zaehlt ein Fremd-Tag nur mit punktierter Version.
ALLGEMEINE_TAG_WOERTER = {"nightly", "latest", "release", "stable", "beta", "alpha", "dev", "snapshot", "canary",
                          "hotfix", "patch", "preview"}
# Konfig-Formate (E6b) und Skript-Formate; nur diese Endungen werden aus `.codex/`, `.opencode/`, `config/` gelesen
# (Markdown dort bleibt draussen: Prosa ist keine Gebrauchs-Evidenz).
CONFIG_SUFFIXE = {".json", ".toml", ".yaml", ".yml"}
SKRIPT_SUFFIXE = {".sh", ".ps1"}
CONFIG_ORDNER = (".codex", ".opencode", "config")
# Befehlsname eines Werkzeug-CLI, wenn er vom Programmnamen abweicht (Quelle: installierte Programme; Konsequenz:
# ohne Eintrag wird nur der Programmname als Befehl erkannt).
CLI_BEFEHLE = {"claude-code": ("claude",)}
# Konfig-Orte der drei Werkzeug-CLIs mit eigener Konfiguration (Plan E6b Regel 2); jedes andere Programm zaehlt
# nur Konfig-Dateien, die seinen Namen als ganzes Wort nennen.
CLI_KONFIG = {"claude-code": (".claude/",), "codex": (".codex/",), "opencode": ("opencode.json", ".opencode/")}
# Orte, an denen eine .json/.yaml-Datei Daten oder Messung ist, keine Konfiguration (Plan E6b Regel 2 nennt nur
# Konfig-Dateien): Wert `docs/` `tests/` `regeln/` · Quelle: Stichprobe des Echt-Laufs Runde 1/2 (Messprotokolle
# Befund-Ordner `*.json`, Testdaten) · Konsequenz: eine Konfig-Datei, die dort laege, wird nicht gelesen.
KEIN_KONFIG_ORT = ("docs/", "tests/", "regeln/")


class QuelleFehler(Exception):
    """Eine Quelle ist nicht vollstaendig lesbar; ihr Stand darf nicht vorruecken.

    `ursache` ist der Berichtstext; echte Netz-/HTTP-Fehler und Fehler ohne
    eigene Ursache heissen "nicht erreichbar".
    """

    def __init__(self, text="", ursache="nicht erreichbar", http=None, voruebergehend=False):
        super().__init__(text)
        self.ursache = ursache
        self.http = http
        self.voruebergehend = voruebergehend    # Zeitueberschreitung/Abbruch ohne Statuscode: einmal neu versuchen


class GrenzeErreicht(QuelleFehler):
    """Abfragen beenden, bereits geleisteten Fortschritt aber berichten."""


def versionszahl(version):
    v = Version(version)
    if v.is_prerelease or v.is_devrelease:
        raise ValueError("keine stabile Version: %r" % version)
    return v


def version_ohne_praefix(tag):
    return re.sub(r"^(?:rust-v|v)", "", tag)


def _pep440(text):
    try:
        Version(text)
    except (InvalidVersion, TypeError):
        return False
    return True


# Rang bei gleicher Version aus mehreren Tags: kleiner gewinnt (Tag ohne Anhang vor dem mit Anhang).
_VERSION_RANG = {"direkt": 0, "praefix": 1, "build": 1, "rust": 2, "meilenstein": 2, "laufzeit": 3,
                 "test": 4, "preview": 4}


def _vorab_text(text):
    try:
        v = Version(text)
    except (InvalidVersion, TypeError):
        return False
    return v.is_prerelease or v.is_devrelease


def version_lesen(tag, programm_name, build_nummer=False, bibliothek=False):
    """Tag regelbasiert lesen (W10-Fix2 E8b); Messstand je Regel: BAUPLAN_T2586_W10-FIX2.md (Vorhaben-Ordner).

    Liefert (art, version, vorab). Arten: "direkt" (PEP 440 nach Abzug von `v`/`rust-v`), "laufzeit"
    (`-node<Zahl>`/`-cli` abgetrennt), "test" (`-test<Zahl>`, Vorab), "meilenstein" (`8.0-m01` -> `8.0a1`),
    "build" (`b311` -> `311`, nur mit `build_nummer`, wenn alle Tags des Programms so aussehen), "rust"
    (`...-rust-v0.2.0-alpha.2`), "preview" (`v4.51.3-Name-preview`, Vorab), "praefix" (eigener Paketname oder
    `release`/`rel`/`version` als Praefix), "fremd" (Praefix eines anderen Pakets im selben Repo) oder
    "unlesbar". Bei "fremd" und "unlesbar" ist version None. `vorab` setzt die Regel selbst, unabhaengig vom
    Release-Flag von GitHub. Keine Ausnahme-Listen je Programm.
    """
    if not isinstance(tag, str):
        return ("unlesbar", None, False)
    v = version_ohne_praefix(tag)
    if _pep440(v):
        return ("direkt", v, False)
    m = re.fullmatch(r"(.+?)-(?:node\d+|cli)", v)
    if m and _pep440(m[1]):
        return ("laufzeit", m[1], False)
    m = re.fullmatch(r"(.+?)-test\d+", v)
    if m and _pep440(m[1]):
        return ("test", m[1], True)
    m = re.fullmatch(r"(\d+(?:\.\d+)*)-m(\d+)", v)
    if m:
        return ("meilenstein", "%sa%d" % (m[1], int(m[2])), True)
    if build_nummer:
        m = re.fullmatch(r"b(\d+)", tag)
        if m:
            return ("build", m[1], False)
    m = re.fullmatch(r".+-[0-9a-f]{40}-\d+-rust-v(.+)", tag)
    if m and _pep440(m[1]):
        return ("rust", m[1], _vorab_text(m[1]))
    m = re.fullmatch(r"(\d+(?:\.\d+)+)-[\w.]+(?:-[\w.]+)*-preview", v)
    if m and _pep440(m[1]):
        return ("preview", m[1], True)
    name = programm_name.split("/")[-1].replace("_", "-")
    eigen = re.escape(name).replace(r"\-", "[-_.]")
    # Bei einer Bibliothek ist `python-`/`py-`/`python/` die eigene Linie (PyPI-Paket im gemischten Repo, z. B. magika).
    praefixe = eigen + r"|release|rel|version" + (r"|python|py" if bibliothek else "")
    rest = re.sub(r"^(?:" + praefixe + r")[-_=. /]*[vV]?(?=\d)", "", tag, flags=re.I)
    if rest != tag:
        # `rel_2_0_44b1` (sqlalchemy): Unterstriche zwischen den Zahlen, danach Vorab-Anhang `b1`/`rc2`.
        m = re.fullmatch(r"(\d+(?:_\d+)+)((?:a|b|rc|alpha|beta)\d+)?", rest)
        if m:
            rest = m[1].replace("_", ".") + (m[2] or "")
        # `lxml-6.1.3-1`: PEP 440 liest `-1` als Nachveroeffentlichung (6.1.3.post1), das ist gueltig und stabil.
        if _pep440(rest):
            return ("praefix", rest, _vorab_text(rest))     # `rel_2_0_44b1`/`...rc2` setzen `vorab` selbst
    # Mit dem eigenen Namen beginnend und danach ein weiteres Wort vor der Version (`google-auth-httplib2-v0.4.4`
    # bei `google-auth`): Tag eines anderen Teilpakets. Die Regel mit dem eigenen Namen als Praefix steht davor.
    m = re.match(r"^(?![vV]?\d)([A-Za-z][\w.\-]*?)[-_=/]+[vV]?\d+(?:\.\d+)+", tag)
    if m and m[1].lower() not in ALLGEMEINE_TAG_WOERTER:
        return ("fremd", None, False)
    return ("unlesbar", None, False)


def _versionsordnung(v):
    # Keep malformed tags in the result so the consumer can warn, rather than losing a source.
    try:
        return (True, Version(v["version"]))
    except InvalidVersion:
        return (False, Version("0"))


def _changelog(text):
    versionen = []
    for zeile in text.splitlines():
        m = re.match(r"^##\s+\[?v?(\d[\w.+-]*)\]?(?:\s|$)", zeile)
        if m:
            versionen.append({"version": m[1], "vorab": False, "zeilen": []})
            try:
                parsed = Version(m[1])
                versionen[-1]["vorab"] = parsed.is_prerelease or parsed.is_devrelease
            except InvalidVersion:
                pass  # Consumer emits the malformed-version warning.
        elif versionen:
            versionen[-1]["zeilen"].append(zeile)
    return versionen


def stand_pruefen(stand, inventar=None):
    if not isinstance(stand, dict):
        raise ValueError("Stand ist kein JSON-Objekt")
    for werkzeug, version in stand.items():
        if not isinstance(werkzeug, str) or not werkzeug:
            raise ValueError("ungültiger Programmname im Stand")
        if werkzeug == "__zeiger":
            if not isinstance(version, str):
                raise ValueError("Zeiger ist kein Text")
            continue
        if werkzeug == EINSCHR_SCHLUESSEL or werkzeug.startswith(UNLESBAR_SCHLUESSEL):
            if not isinstance(version, str) or not version:
                raise ValueError("gemerkte unlesbare Tags sind kein Text")
            continue
        if inventar is None and werkzeug not in WERKZEUGE:
            raise ValueError("unbekanntes Werkzeug im Stand: %s" % werkzeug)
        if version is not None:
            if not isinstance(version, str) or not version:
                raise ValueError("Stand ist kein Versionstext")
            # Commit IDs are valid state for changelog sources; per-program validation below.
            if inventar is None:
                versionszahl(version)
    return stand


class Quellen:
    """GitHub-API, ueber Aussen.gh_lesen injizierbar; kein zweiter Netzweg."""

    def __init__(self, root, aussen=None, inventar=None):
        self.aussen = aussen or Aussen(root)
        self.programme = None if inventar is None else {p["name"]: p for p in inventar["programme"]}
        self.abrufe = 0
        self.rest = None
        self.protokoll_quellen = set()
        # Ein fehlgeschlagener Release-Abruf belegt keinen Quellentyp. Bis eine
        # Release-Antwort vorliegt, darf kein Versionswert einen Commit ersetzen.
        self.release_quellen = set()
        self.erste_runde = False
        self.tiefen_luecken = {}
        self.aktiver_name = None

    def vorbereiten(self, programme, stand, key):
        """Versionsurteile zuerst, dann für alle Textquellen die erste Seite.

        Antwort-Cache nur für diesen Lauf: die zweite Runde setzt dieselben
        Listen/Compare-Köpfe fort, ohne erste Seiten oder Manifeste erneut abzurufen.
        Auch Fehler werden nicht durch mehrfaches Lesen versteckt.
        """
        if not hasattr(self, "_ursprungs_api"):
            self._ursprungs_api = self._api
        api = self._ursprungs_api
        cache = {}
        self.tiefen_luecken.clear()

        def einmal(endpoint, raw=False):
            key = (endpoint, raw)
            if key not in cache:
                try:
                    cache[key] = api(endpoint, raw=raw)
                except (QuelleFehler, OSError, ValueError, KeyError, TypeError) as exc:
                    cache[key] = exc
            value = cache[key]
            if isinstance(value, Exception):
                raise value
            return value

        self._api = einmal
        for p in programme:
            self.programme[p["name"]] = p
            if p["quelle"] and p["quelle"]["art"] == "github":
                basis = p["quelle"]["adresse"] + ":"
                typ = stand.get(QUELLENTYP_SCHLUESSEL + key(p))
                if typ == basis + "release":
                    self.release_quellen.add(p["name"])
                elif typ == basis + "protokoll":
                    self.protokoll_quellen.add(p["name"])
            alt = stand.get(key(p))
            if (p["quelle"] and p["quelle"]["art"] == "github"
                    and p["name"] not in self.release_quellen and isinstance(alt, str)
                    and re.fullmatch(r"[0-9a-fA-F]{40}", alt)):
                self.protokoll_quellen.add(p["name"])
            try:
                if p["art"] == "plugin" and "marktplatz_repo" in p:
                    self.plugin_neueste(p)
                elif (p["quelle"] and p["quelle"]["art"] == "github"
                      and not p.get("neueste") and not p.get("neueste_fehler")):
                    r = self._api("repos/%s/releases/latest" % p["quelle"]["adresse"])
                    self.release_quellen.add(p["name"])
                    art, version, vorab = version_lesen(r["tag_name"], p["name"], bibliothek=p["art"] == "bibliothek")
                    if version is not None and not vorab and not r.get("prerelease") and not r.get("draft"):
                        p.update(neueste=("v" + version if p["art"] == "action" else version),
                                 neueste_quelle="GitHub releases/latest")
            except (QuelleFehler, OSError, ValueError, KeyError, TypeError) as exc:
                # Die Release-Liste bleibt ein eigener Textweg (auch bei latest=404).
                if p["art"] == "plugin":
                    p["neueste_fehler"] = getattr(exc, "ursache", "Versionsquelle nicht lesbar")
        self.erste_runde = True
        try:
            for p in programme:
                if not p["quelle"] or p["quelle"]["art"] not in {"github", "aenderungsprotokoll"}:
                    continue
                self.programme[p["name"]] = p
                self.aktiver_name = p["name"]
                try:
                    protokoll = (p["quelle"]["art"] == "aenderungsprotokoll"
                                 or p["name"] in self.protokoll_quellen)
                    if not protokoll:
                        self.holen(p["name"])
                        protokoll = p["name"] in self.protokoll_quellen
                    if protokoll:
                        anker = self.protokoll_ab_installiert(p["name"])
                        if anker is None:
                            seit = stand.get(key(p))
                            if seit is not None and _pep440(seit) and not re.fullmatch(r"[0-9a-fA-F]{40}", seit):
                                seit = None
                            self.protokoll(p["name"], seit)
                except (QuelleFehler, OSError, ValueError, KeyError, TypeError):
                    pass  # Der Auswertungsweg meldet den gespeicherten Quellenfehler.
        finally:
            self.erste_runde = False

    def _tiefe(self, page, abruf):
        """Budgetende auf Folgeseiten erhält bereits gelesene Daten."""
        try:
            return abruf()
        except GrenzeErreicht:
            if page == 1:
                raise
            self.tiefen_luecken[self.aktiver_name] = page
            return None

    def _api(self, endpoint, raw=False):
        if self.rest is None:
            try:
                self.rest = json.loads(self.aussen.gh_lesen("api", "rate_limit"))["resources"]["core"]["remaining"]
            except (WorkerFehler, ValueError, KeyError, TypeError) as exc:
                raise QuelleFehler("GitHub-Restgrenze nicht lesbar", "GitHub-Restgrenze nicht lesbar") from exc
        if self.abrufe >= GITHUB_ABRUFE_JE_LAUF or self.rest <= GITHUB_RESTGRENZE_MIN:
            raise GrenzeErreicht("GitHub-Grenze erreicht")
        try:
            self.abrufe += 1
            self.rest -= 1
            args = ("api", endpoint, "-H", "Accept: application/vnd.github.raw+json") if raw else ("api", endpoint)
            response = self.aussen.gh_lesen(*args)
            return response if raw else json.loads(response)
        except WorkerFehler as exc:
            if re.search(r"rate.limit|Grenze erreicht|HTTP 429", str(exc), re.I):
                raise GrenzeErreicht("GitHub-Grenze erreicht") from None
            # Ursache nicht verwerfen: HTTP-Nummer und Repo stehen im Bericht (E8a); sonst "nicht erreichbar".
            code = re.search(r"HTTP (\d{3})", str(exc))
            repo = re.match(r"repos/([^/?]+/[^/?]+)", endpoint)
            if code:
                raise QuelleFehler("GitHub nicht erreichbar", "GitHub HTTP %s%s" % (
                    code[1], " (%s)" % repo[1] if repo else ""), int(code[1])) from None
            # Kein Statuscode (Abbruch, Zeitueberschreitung, Verbindung): die Meldung von gh gehoert in den Bericht,
            # samt Endpunkt-Art und Repo, nie nur "nicht erreichbar".
            art = re.match(r"repos/[^/?]+/[^/?]+/(\w+)", endpoint)
            meldung = " ".join(str(exc).split()).split("fehlgeschlagen:", 1)[-1].strip()[-140:]
            if unsicher(meldung):
                meldung = "Meldung enthielt ein Schlüssel-Muster, nicht übernommen"
            vorueber = bool(re.search(r"time.?out|timed out|deadline|\bEOF\b|reset|stream error|gateway|unavailable|"
                                      r"temporar", meldung, re.I))
            raise QuelleFehler("GitHub nicht erreichbar", "GitHub nicht erreichbar (%s%s): %s" % (
                art[1] if art else "gh", " " + repo[1] if repo else "", meldung or "ohne Meldung"),
                None, vorueber) from None
        except ValueError as exc:
            raise QuelleFehler("GitHub-Antwort nicht lesbar", "Antwort nicht lesbar") from exc

    def _seiten(self, endpoint, je_seite=SEITE_GROSS):
        page = 1
        while True:
            rows = self._tiefe(page, lambda: self._api(endpoint + ("&" if "?" in endpoint else "?") + "per_page=%d&page=%d" % (je_seite, page)))
            if rows is None:
                break
            if not isinstance(rows, list):
                raise QuelleFehler("GitHub-Liste nicht lesbar", "Antwort nicht lesbar")
            yield from rows
            if len(rows) < je_seite:
                break
            if self.erste_runde:
                break
            page += 1

    def _liste(self, endpoint):
        """Ganze Liste eines Endpunkts; bei HTTP 5xx genau einmal von vorn mit kleinerer Seite (E8c).

        Die erste, halb gesammelte Liste wird verworfen: so entstehen durch die geaenderte Seitengroesse
        weder Doppelte noch Luecken. Scheitert auch der zweite Durchlauf, ist es ein lauter Teilausfall.
        """
        try:
            return list(self._seiten(endpoint, SEITE_GROSS))
        except QuelleFehler as exc:
            if not exc.voruebergehend and (exc.http is None or not 500 <= exc.http <= 599):
                raise
        return list(self._seiten(endpoint, SEITE_KLEIN))

    def protokoll(self, name, seit):
        self.aktiver_name = name
        if seit is not None and _pep440(seit) and not re.fullmatch(r"[0-9a-fA-F]{40}", seit):
            raise QuelleFehler("Programmversion ist keine Commit-ID", "Programmversion ist keine Commit-ID")
        repo = self.programme[name]["quelle"]["adresse"]
        # Erstlauf braucht nur die 20 neuesten Betreffzeilen, keine Historie.
        if seit is None:
            commits = self._api("repos/%s/commits?per_page=%d&page=1" % (repo, PROTOKOLL_RUECKFALL))
            if not isinstance(commits, list):
                raise QuelleFehler("GitHub-Liste nicht lesbar", "Antwort nicht lesbar")
            return [{"id": c["sha"], "betreff": c["commit"]["message"].splitlines()[0]}
                    for c in commits[:PROTOKOLL_RUECKFALL]]
        rows = []
        gefunden = seit is None
        for c in self._seiten("repos/%s/commits" % repo):
            if c["sha"] == seit:
                gefunden = True
                break
            rows.append({"id": c["sha"], "betreff": c["commit"]["message"].splitlines()[0]})
        if not gefunden:
            if self.aktiver_name in self.tiefen_luecken or self.erste_runde:
                # Ohne den alten Commit ist der Anschluss nicht belegt. Niemals
                # mit einer Teilhistorie den Rückfall-Merkpunkt überspringen.
                return []
            raise QuelleFehler("gemerkte Änderung nicht mehr im Änderungsprotokoll",
                              "gemerkte Änderung fehlt im Änderungsprotokoll")
        return rows

    def _tag(self, repo, version, muster=None):
        if not version:
            return None
        version = version.removeprefix("v")
        kandidaten = ["v" + version, version]
        if muster:
            teile = version.split(".")
            if len(teile) >= 2:
                kandidaten.insert(0, muster.replace("<major>", teile[0]).replace("<minor>", teile[1]))
        for tag in kandidaten:
            try:
                data = self._api("repos/%s/git/ref/tags/%s" % (repo, quote(tag, safe="")))
                if not isinstance(data, dict) or "object" not in data:
                    raise QuelleFehler("Tag-Antwort nicht lesbar", "Tag-Antwort nicht lesbar")
                return tag
            except QuelleFehler as exc:
                if exc.http != 404:
                    raise
        return None

    def protokoll_ab_installiert(self, name):
        """None = kein Anker; sonst (Commits neueste zuerst, Merkpunkt-ID, Hinweis).

        compare liefert chronologisch, commits dagegen rückwärts. Beide Wege
        fixieren den Kopf, damit neue Commits keine Seiten verschieben. Bei einer
        compare-Teilhistorie bleibt der Merkpunkt am aufgelösten Anker-Commit;
        since hat keinen Commit-Anker und liefert bei Teilhistorien None (alten
        Merkpunkt erhalten). Erst nach allen Seiten ist der Kopf belegt.
        """
        self.aktiver_name = name
        p = self.programme[name]
        q = p["quelle"]
        repo, installiert = q["adresse"], p.get("installiert")
        if not installiert or p.get("installiert_art") == "sperrdatei":
            return None
        anker = self._tag(repo, installiert, q.get("tag_muster"))
        datum = p.get("register_datum")
        if not anker and not datum and p.get("npm_register_paket"):
            # /latest enthält kein historisches Veröffentlichungsdatum. Erst
            # wenn der Tag fehlt, die npm-Metadaten lesen, kein zweiter GitHub-Weg.
            try:
                data = Register.json("https://registry.npmjs.org/" + quote(p["npm_register_paket"], safe=""))
            except OSError:
                data = None  # Ohne lesbares Register-Datum gilt der laute Anker-Rückfall.
            if data:
                datum = data.get("time", {}).get(installiert)
        if not anker and not datum:
            return None
        oben = self._tag(repo, p.get("neueste"), q.get("tag_muster"))
        if oben is None:
            oben = self._api("repos/" + repo)["default_branch"]
        kopf = self._api("repos/%s/commits/%s" % (repo, quote(oben, safe="")))["sha"]
        if not anker:
            endpoint = "repos/%s/commits?sha=%s&since=%s" % (
                repo, quote(kopf, safe=""), quote(datum, safe=""))
            rows, page = [], 1
            vollstaendig = False
            while True:
                data = self._tiefe(page, lambda: self._api(
                    endpoint + "&per_page=%d&page=%d" % (SEITE_KLEIN, page)))
                if data is None:
                    break
                if not isinstance(data, list):
                    raise QuelleFehler("GitHub-Liste nicht lesbar", "Antwort nicht lesbar")
                rows.extend(data)
                if len(data) < SEITE_KLEIN:
                    vollstaendig = True
                    break
                if self.erste_runde:
                    break
                page += 1
            if not vollstaendig:
                # Ein Datum ist keine Commit-ID. Ohne belegtes Listenende weder
                # den Kopf noch eine der nur teilweise gelesenen IDs merken.
                kopf = None
            hinweis = "%s: Abgleich ab Register-Datum %s; Commits zwischen Bau und Upload können fehlen" % (name, datum)
        else:
            rows, page = [], 1
            vollstaendig = False
            basis = None
            while True:
                data = self._tiefe(page, lambda: self._api("repos/%s/compare/%s...%s?per_page=%d&page=%d" % (
                    repo, quote(anker, safe=""), quote(kopf, safe=""), SEITE_GROSS, page)))
                if data is None:
                    break
                rows.extend(data["commits"])
                if len(rows) >= data["total_commits"]:
                    vollstaendig = True
                    break
                if page == 1:
                    basis = data["base_commit"]["sha"]
                if not data["commits"]:
                    raise QuelleFehler("Vergleich unvollständig", "Vergleich unvollständig")
                if self.erste_runde:
                    break
                page += 1
            if not vollstaendig:
                # Die erste Runde ist nur Vorlesen; auch eine Budget-Lücke in
                # Runde zwei belegt nicht den Kopf. Nie Tag/Version als Commit
                # merken, sondern die von compare gelieferte Basis-Commit-ID.
                kopf = basis
            rows.reverse()
            hinweis = None
        return ([{"id": c["sha"], "betreff": c["commit"]["message"].splitlines()[0]} for c in rows], kopf, hinweis)

    def plugin_neueste(self, p):
        if "marktplatz_repo" not in p:
            return
        repo = p["marktplatz_repo"]
        data = json.loads(self._api("repos/%s/contents/.claude-plugin/marketplace.json" % repo, raw=True))
        name = p["name"].rsplit("@", 1)[0]
        plugin = next((r for r in data["plugins"] if r["name"] == name), None)
        if plugin is None:
            raise QuelleFehler("Plugin fehlt im Marktplatz", "Plugin fehlt im Marktplatz")
        version = plugin.get("version")
        if not version:
            source = plugin.get("source")
            if not isinstance(source, str) or not source.startswith("./") or ".." in source.split("/"):
                raise QuelleFehler("Plugin-Quelle nicht lesbar", "Plugin-Quelle nicht lesbar")
            # Insgesamt PLUGIN_MANIFEST_ABRUFE = 2, kein weiterer Suchweg.
            data = json.loads(self._api("repos/%s/contents/%s/.claude-plugin/plugin.json" % (
                repo, source.removeprefix("./")), raw=True))
            version = data["version"]
        p.update(neueste=version, neueste_quelle="Marktplatz " + repo)

    def holen(self, werkzeug):
        if self.programme is not None:
            return self._inventar_holen(werkzeug)
        try:
            repo = REPOS[werkzeug]
            if werkzeug == "claude-code":
                text = self.aussen.gh_lesen("api", "repos/%s/contents/CHANGELOG.md" % repo,
                                           "-H", "Accept: application/vnd.github.raw+json")
                versionen = _changelog(text)
            else:
                # Alle Seiten: viele Alpha-Releases duerfen stabile Versionen nicht verdecken.
                seiten = json.loads(self.aussen.gh_lesen(
                    "api", "--paginate", "--slurp", "repos/%s/releases?per_page=100" % repo))
                versionen = []
                for seite in seiten:
                    for release in seite:
                        if release.get("draft"):
                            continue
                        v = version_ohne_praefix(release["tag_name"])
                        versionen.append({"version": v, "vorab": bool(release["prerelease"]),
                                          "zeilen": (release.get("body") or "").splitlines()})
            if not versionen:
                raise ValueError("keine Versionen in der Quelle")
            return sorted(versionen, key=_versionsordnung, reverse=True)
        except (WorkerFehler, ValueError, KeyError, TypeError) as exc:
            raise QuelleFehler("%s: %s" % (werkzeug, exc)) from exc

    def _inventar_holen(self, name):
        self.aktiver_name = name
        p = self.programme[name]
        q = p["quelle"]
        if p["art"] == "werkzeug-cli" and name == "claude-code":
            # CHANGELOG.md hat ausdrücklich Versionsabschnitte, keine Commit-IDs.
            self.release_quellen.add(name)
            rows = _changelog(self._api("repos/%s/contents/CHANGELOG.md" % q["adresse"], raw=True))
            if not rows:
                raise QuelleFehler("keine Versionen in der Quelle", "keine Versionen in der Quelle")
            return rows
        if q["art"] == "endoflife":
            if "hinweise" not in q:
                raise QuelleFehler("keine maschinenlesbaren Änderungshinweise",
                              "keine maschinenlesbaren Änderungshinweise")
            try:
                request = Request(q["hinweise"], headers={  # noqa: S310 - Hinweis-URL aus eigenem Programm-Inventar
                    "User-Agent": "Mozilla/5.0 (compatible; KS-Neuerungen/1.0)"})
                with urlopen(request) as response:  # noqa: S310 - Hinweis-URL aus eigenem Programm-Inventar
                    parser = _HinweisHTML()
                    parser.feed(response.read().decode("utf-8"))
                return [{"version": q["neueste"], "vorab": False, "zeilen": parser.zeilen}]
            except (OSError, URLError, UnicodeError) as exc:
                raise QuelleFehler("Anwendungshinweise nicht erreichbar") from exc
        if q["art"] != "github":
            raise QuelleFehler("nicht unterstützte Quellenart: " + q["art"], "nicht unterstützte Quellenart")
        try:
            rows = self._liste("repos/%s/releases" % q["adresse"])
            if not rows:
                self.protokoll_quellen.add(name)
                self.release_quellen.discard(name)
                return []
            self.release_quellen.add(name)
            self.protokoll_quellen.discard(name)
            # Roher Tag: die Versionsregeln (version_lesen) laufen im Aufrufer, damit jede Quelle gleich gelesen wird.
            return [{"version": r["tag_name"],
                     "vorab": bool(r["prerelease"]), "zeilen": (r.get("body") or "").splitlines()}
                    for r in rows if not r.get("draft")]
        except (KeyError, TypeError) as exc:
            raise QuelleFehler("Release-Antwort nicht lesbar", "Antwort nicht lesbar") from exc


class _HinweisHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.zeilen, self.teile = [], []
        self.tiefe = 0

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            self.tiefe += 1

    def handle_data(self, text):
        if self.tiefe:
            self.teile.append(text)

    def handle_endtag(self, tag):
        if tag == "li" and self.tiefe:
            self.tiefe -= 1
            if not self.tiefe:
                self.zeilen.append(" ".join("".join(self.teile).split()))
                self.teile = []


def entschaerfen(text, grenze):
    text = text.replace("```", "` ` `").replace('@', '@\u200b')
    return text if len(text) <= grenze else text[:grenze - 1] + "…"


class _Bestand(list):
    """Zeilenliste (pfad, nr, text) mit einmal berechneten Kleinschreib-Texten (Suchlauf je Treffer)."""

    def __init__(self, zeilen=()):
        super().__init__(zeilen)
        self.nicht_utf8 = []
        self.python = {}            # pfad -> ganzer Quelltext (nur `_bestand_e4`; Syntaxbaum-Nachweis)

    @property
    def klein(self):
        if getattr(self, "_klein", None) is None or len(self._klein) != len(self):
            self._klein = [t.lower() for _, _, t in self]
        return self._klein

    def _gruppen(self):
        if getattr(self, "_dateien_n", None) != len(self):
            dateien = {}
            for pfad, nr, text in self:
                dateien.setdefault(pfad, []).append((nr, text))
            self._dateien = dateien
            self._dateien_n = len(self)
            self._datei_text = {p: "\n".join(t for _, t in z) for p, z in dateien.items()}
            self._datei_klein = {p: t.lower() for p, t in self._datei_text.items()}
            self._je_zeile = {}
        return self._dateien

    @property
    def dateien(self):
        """pfad -> [(nr, text)] in Dateireihenfolge."""
        return self._gruppen()

    @property
    def datei_text(self):
        self._gruppen()
        return self._datei_text

    @property
    def datei_klein(self):
        self._gruppen()
        return self._datei_klein

    def zeile(self, pfad, nr):
        """Text einer Zeile oder None (Zeile fehlt, z. B. als Schluessel-Muster verworfen)."""
        self._gruppen()
        je = self._je_zeile.get(pfad)
        if je is None:
            je = self._je_zeile[pfad] = dict(self._dateien.get(pfad, ()))
        return je.get(nr)


def _lese_utf8(pfad):
    """Nur vollstaendig dekodierte Texte als Bestand uebernehmen."""
    try:
        # Python-Dateien mit BOM (`utf-8-sig`) sind gueltig; ein BOM ist kein Fehler (sonst scheitert ast.parse).
        return pfad.read_text(encoding="utf-8-sig" if pfad.suffix.lower() == ".py" else "utf-8")
    except UnicodeDecodeError:
        return None


def repo_zeilen(root):
    """Nur vereinbarte Repo-Stellen, keine Home-/Zugangsdaten und keine Symlink-Flucht."""
    root = Path(root).resolve()
    dateien = {root / p for p in (".claude/settings.json", ".codex/config.toml",
                                 ".codex/hooks.json", "opencode.json", "AGENTS.md")}
    for muster in (".claude/skills/**/*", "scripts/hooks/**/*", "scripts/*.py"):
        dateien.update(root.glob(muster))
    zeilen = _Bestand()
    for pfad in sorted(dateien):
        # Quelltexte statt generierter Binaerdateien (insbesondere __pycache__).
        if pfad.suffix.lower() not in {".md", ".py", ".json", ".toml", ".js", ".ts",
                                       ".sh", ".ps1", ".yaml", ".yml", ".txt"}:
            continue
        if not pfad.is_file() or not pfad.resolve().is_relative_to(root):
            continue
        text = _lese_utf8(pfad)
        rel = pfad.relative_to(root).as_posix()
        if text is None:
            zeilen.nicht_utf8.append(rel)
            continue
        for nr, zeile in enumerate(text.splitlines(), 1):
            if unsicher(zeile):
                continue
            zeilen.append((rel, nr, zeile))
    return zeilen


def suchbegriffe(zeile, stichworte):
    begriffe = re.findall(r"(?<!`)`([^`\n]+)`(?!`)", zeile)
    if not begriffe:
        return stichworte
    for begriff in list(begriffe):
        for innen in re.findall(r"\(([^()]+)\)", begriff):
            begriffe.append(innen.removeprefix("./"))
    return begriffe


def fundstellen(zeile, stichworte, bestand):
    begriffe = [b.lower() for b in suchbegriffe(zeile, stichworte)]
    aus = []
    if not isinstance(bestand, _Bestand):
        # Ein Generator/Iterator wuerde von zip() und der Kleinschreib-Ableitung doppelt verbraucht.
        bestand = _Bestand(bestand)
    kleine = bestand.klein
    for (pfad, nr, text), klein in zip(bestand, kleine):
        if any(b in klein for b in begriffe):
            aus.append("%s:%d: %s" % (pfad, nr, entschaerfen(text.strip(), AUSZUG_ZEICHEN)))
            if len(aus) == FUNDSTELLEN_PRO_TREFFER:
                break
    return aus


def _einschraenkung(res, quelle, grund, auswirkung):
    """Eintrag in `eingeschraenkt` (Quelle, Grund, Auswirkung); Schluessel-Muster werden nie uebernommen."""
    eintrag = {"quelle": quelle, "grund": grund, "auswirkung": auswirkung}
    if unsicher(json.dumps(eintrag, ensure_ascii=False)):
        eintrag = {"quelle": "unbekannt", "grund": "Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen",
                   "auswirkung": "Eintrag nicht übernommen"}
    if eintrag not in res["eingeschraenkt"]:
        res["eingeschraenkt"].append(eintrag)


def verarbeite(quellen, stand, root, inventar=None):
    if inventar is not None:
        return _verarbeite_inventar(quellen, stand, root, inventar)
    stand = stand_pruefen(stand) if stand is not None else {}
    res = {"routine": "neuerungen", "melden": [], "uebersprungen": [], "warnungen": [],
           "staende": {w: stand.get(w) for w in WERKZEUGE}, "ueber_deckel": [], "eingeschraenkt": [],
           "zaehler": {"gelesen": 0, "nach_stichwort": 0, "nach_gegencheck": 0,
                       "vorab_verworfen": 0}}
    bestand = repo_zeilen(root)
    nicht_utf8 = sorted(set(bestand.nicht_utf8))
    res["zaehler"]["nicht_utf8"] = len(nicht_utf8)
    if nicht_utf8:
        res["warnungen"].append({"text": "%d Dateien nicht als UTF-8 lesbar, übersprungen: %s" %
                                 (len(nicht_utf8), ", ".join(nicht_utf8)), "hinweis": True})
        _einschraenkung(res, "Bestand", "%d Dateien nicht als UTF-8 lesbar" % len(nicht_utf8),
                        "Fundstellen in diesen Dateien fehlen: " + ", ".join(nicht_utf8))
    ausfaelle = 0
    for werkzeug in WERKZEUGE:
        try:
            versionen = []
            for v in quellen.holen(werkzeug):
                if unsicher(str(v["version"])):
                    res["warnungen"].append({"text": "Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen"})
                    continue
                try:
                    parsed = Version(v["version"])
                except (InvalidVersion, TypeError):
                    res["warnungen"].append({"text": "keine lesbare Version: %s %s" % (werkzeug, v["version"])})
                    _einschraenkung(res, werkzeug, "keine lesbare Version: %s" % v["version"],
                                    "Diese Version nicht abgeglichen; die übrigen laufen weiter")
                    continue
                if not v["vorab"] and not parsed.is_prerelease and not parsed.is_devrelease:
                    versionen.append(v)
            versionen.sort(key=_versionsordnung, reverse=True)
            alt = stand.get(werkzeug)
            if alt is None:
                versionen = versionen[:ERSTLAUF_VERSIONEN]
            else:
                versionen = [v for v in versionen if versionszahl(v["version"]) > versionszahl(alt)]
                if len(versionen) > VERSIONEN_PRO_LAUF:
                    res["uebersprungen"].append({"werkzeug": werkzeug,
                        "anzahl": len(versionen) - VERSIONEN_PRO_LAUF,
                        "grund": "aelteste Versionen ueber dem Versionsdeckel, nicht gelesen"})
                    versionen = versionen[:VERSIONEN_PRO_LAUF]
        except QuelleFehler as exc:
            ausfaelle += 1
            res["warnungen"].append({"werkzeug": werkzeug, "text": str(exc)})
            _einschraenkung(res, werkzeug, exc.ursache, "Neuerungen dieses Werkzeugs nicht abgeglichen")
            continue
        for v in reversed(versionen):
            treffer = []
            for nr, zeile in enumerate(v["zeilen"], 1):
                res["zaehler"]["gelesen"] += 1
                stichworte = [s for s in STICHWORTE if s.lower() in zeile.lower()]
                if not stichworte:
                    continue
                res["zaehler"]["nach_stichwort"] += 1
                aus = fundstellen(zeile, stichworte, bestand)
                if not aus:
                    res["zaehler"]["vorab_verworfen"] += 1
                    continue
                res["zaehler"]["nach_gegencheck"] += 1
                treffer.append({"kennung": "%s@%s#%d" % (werkzeug, v["version"], nr),
                                "werkzeug": werkzeug, "version": v["version"],
                                "zitat": entschaerfen(zeile, ZITAT_ZEICHEN), "fundstellen": aus})
            res["melden"].extend(treffer[:TREFFER_PRO_VERSION])
            if len(treffer) > TREFFER_PRO_VERSION:
                res["ueber_deckel"].append({"werkzeug": werkzeug, "version": v["version"],
                                          "anzahl": len(treffer) - TREFFER_PRO_VERSION})
            if not treffer:
                res["uebersprungen"].append({"werkzeug": werkzeug, "version": v["version"],
                                             "grund": "Version ohne Treffer"})
            res["staende"][werkzeug] = v["version"]
    if ausfaelle == len(WERKZEUGE):
        raise QuelleFehler("alle Quellen unerreichbar: " + json.dumps(res["warnungen"], ensure_ascii=False))
    return res


def _dateien_unter(root, ordner, nur_suffixe=None):
    """Alle Dateien unter `ordner`; `node_modules` und `__pycache__` werden nicht betreten."""
    gefunden = []
    start = root / ordner
    if not start.is_dir():
        return gefunden
    for pfad, namen, dateien in os.walk(start):
        namen[:] = [n for n in namen if n not in {"node_modules", "__pycache__", ".git"}]
        for d in dateien:
            if nur_suffixe is None or Path(d).suffix.lower() in nur_suffixe:
                gefunden.append(Path(pfad) / d)
    return gefunden


BESTANDS_ORDNER = ("scripts", "tests", ".claude", "regeln", "docs", ".github/workflows", ".github/actions")


def _ist_bestandsdatei(root, p):
    """Eine Regel fuer Vollbestand und vorgegebene repo-relative Dateien; kein Baum-Lauf."""
    if not p.is_relative_to(root):
        return False
    rel = p.relative_to(root).as_posix()
    gehoert_dazu = (rel in {"opencode.json", "AGENTS.md"}
                   or rel.startswith(tuple(o + "/" for o in BESTANDS_ORDNER))
                   or (rel.startswith(tuple(o + "/" for o in CONFIG_ORDNER)) and p.suffix.lower() in CONFIG_SUFFIXE))
    return (gehoert_dazu and p.is_file() and p.resolve().is_relative_to(root)
            and wurzeln.ARCHIV_ORDNER not in rel.split("/")[:-1]
            and not rel.startswith(AUSGENOMMENE_ORTE)
            and not {"node_modules", "__pycache__", ".git", ".."}.intersection(p.relative_to(root).parts[:-1])
            and "__pycache__" not in p.parts
            and p.suffix.lower() in {".py", ".md", ".json", ".js", ".ts", ".yml", ".yaml", ".txt", ".toml",
                                     ".sh", ".ps1"})


def _bestandsdateien(root, dateien=None):
    """Gemeinsame Dateiauswahl; mit Vorgabe ohne vollstaendigen Baum-Lauf (#5578)."""
    root = Path(root).resolve()
    if dateien is None:
        files = {root / "opencode.json", root / "AGENTS.md"}
        for directory in BESTANDS_ORDNER:
            files.update(_dateien_unter(root, directory))
        for directory in CONFIG_ORDNER:              # E6b: nur Konfig-Formate, kein Markdown
            files.update(_dateien_unter(root, directory, CONFIG_SUFFIXE))
    else:
        files = {root / p for p in dateien}
    for p in sorted(files):
        if _ist_bestandsdatei(root, p):
            yield p


def nicht_utf8_dateien(root, dateien=None):
    """Dieselben Dateien wie _bestand_e4 an `root`; optional nur die genannten repo-relativen Dateien."""
    root = Path(root).resolve()
    return [p.relative_to(root).as_posix() for p in _bestandsdateien(root, dateien) if _lese_utf8(p) is None]


# Kennzeichnet Pfade vom Auftrags-Ort, wenn er vom Werkzeug-Ort abweicht; Pfad-Regeln sehen `_ohne_ort`.
ZWEITER_ORT = "auftrag:"


def _ohne_ort(pfad):
    return pfad.removeprefix(ZWEITER_ORT)


def _bestand_e4(root):
    """Beleg-Bestand beider Orte wie beim Inventar: Werkzeug-Ort (`root`), dazu der Auftrags-Ort."""
    import worker_tafel
    root = Path(root).resolve()
    auftrag = Path(worker_tafel.auftrag_ort_statt(root)).resolve()
    rows = _Bestand()
    for ort in _orte(root, [auftrag])[::-1]:
        for p in _bestandsdateien(ort):
            rel = ("" if ort == root else ZWEITER_ORT) + p.relative_to(ort).as_posix()
            inhalt = _lese_utf8(p)
            if inhalt is None:
                rows.nicht_utf8.append(rel)
                continue
            if p.suffix.lower() == ".py":
                rows.python[rel] = inhalt
            # No suspect text is passed to a model, including repo excerpts.
            for nr, line in saubere_zeilen(inhalt, []):
                rows.append((rel, nr, line))
    return rows


# --------------------------------------------------------------------------- #
# Gebrauchs-Nachweis (W10-Fix2 E6/E6b): Treffer = Datei benutzt das Programm UND der ganze, unterscheidbare
# Bezeichner kommt dort als Gebrauch vor. Ein gleiches Wort irgendwo im Bestand belegt nichts.
# --------------------------------------------------------------------------- #
_NICHT_BEZEICHNER = set(keyword.kwlist) | set(keyword.softkwlist) | set(dir(builtins))
_TOKEN = re.compile(r"[A-Za-z0-9_@][\w.@/-]*")
_SCHALTER = re.compile(r"--?[A-Za-z0-9][\w.-]*")


def unterscheidbar(name):
    """Ein Name, der ein Programm von Fliesstext unterscheidet (E6b Regel 1): Kommandozeilen-Flag `--name`,
    Innenzeichen `.`/`_`/`-`/`/` zwischen Buchstaben/Ziffern, oder CamelCase. Reine Kleinwoerter nie."""
    if not re.search(r"[A-Za-z]", name) or re.fullmatch(r"__\w+__", name):
        return False                        # Dunder-Namen (`__cause__`, `__slots__`) sagen nichts ueber ein Programm
    if name.startswith("--"):
        return True
    if re.search(r"(?<=[A-Za-z0-9])[._/\-](?=[A-Za-z0-9])", name):
        return True
    return bool(re.search(r"[a-z][A-Z]", name))


def bezeichner(zeile, verworfen=None, streng=False, unscharf=None):
    """Ganze Backtick-Ausdruecke einer Neuerungs-Zeile; nie in Teilwoerter zerlegt.

    Gilt nur ein einzelnes Token ohne Leerzeichen (Buchstaben, Ziffern, `_ . - / @` oder Schalter `--name`),
    nach Abzug von Aufruf-Klammern (`foo(...)` -> `foo`). Schluesselwoerter, eingebaute Namen und Namen unter
    BEZEICHNER_MINDESTLAENGE zaehlen nicht; letztere werden in `verworfen` (Liste) gesammelt. Mit `streng`
    (alle Arten ausser Bibliothek und Action) zaehlen nur unterscheidbare Namen (`unterscheidbar`); die
    uebrigen werden in `unscharf` (Liste) gesammelt.
    """
    aus = []
    for ausdruck in re.findall(r"`([^`\n]+)`", zeile):
        a = ausdruck.strip()
        m = re.fullmatch(r"([^\s()]+)\(.*\)", a)
        if m:
            a = m[1]
        if not (_TOKEN.fullmatch(a) or _SCHALTER.fullmatch(a)) or a in _NICHT_BEZEICHNER:
            continue
        if len(a) < BEZEICHNER_MINDESTLAENGE:
            if verworfen is not None:
                verworfen.append(a)
            continue
        if re.fullmatch(r"__\w+__", a):
            if unscharf is not None:
                unscharf.append(a)          # Dunder-Namen sagen nichts ueber ein Programm (alle Arten, auch Action)
            continue
        if streng and not unterscheidbar(a):
            if unscharf is not None:
                unscharf.append(a)
            continue
        if a not in aus:
            aus.append(a)
    return aus


def _kette(knoten):
    """Namens-Kette eines Ausdrucks (`a.b(c).d` -> ('a','b','d')); Aufruf, Index und await sind durchsichtig."""
    teile = []
    while True:
        if isinstance(knoten, ast.Attribute):
            teile.append(knoten.attr)
            knoten = knoten.value
        elif isinstance(knoten, ast.Call):
            knoten = knoten.func
        elif isinstance(knoten, (ast.Subscript, ast.Await)):
            knoten = knoten.value
        elif isinstance(knoten, ast.Name):
            teile.append(knoten.id)
            return tuple(reversed(teile))
        else:
            return None


STD_MARKE = "<std>"
_START_MODULE = {"subprocess", "os", "shutil", "asyncio"}

# Echte Start-Funktionen (voller Importpfad); nicht jede `.run()`-Methode startet ein Programm.
_START_FUNKTIONEN = {("subprocess", "run"), ("subprocess", "Popen"), ("subprocess", "call"),
                     ("subprocess", "check_call"), ("subprocess", "check_output"), ("os", "system"),
                     ("os", "popen"), ("shutil", "which"), ("asyncio", "create_subprocess_exec"),
                     ("asyncio", "create_subprocess_shell")}
_BEREICH_KNOTEN = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                   ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def _befehl_name(text):
    """Erstes Wort einer Befehlszeichenkette ohne Pfad und `.exe`/`.cmd`/`.bat` (kleingeschrieben)."""
    woerter = text.split()
    wort = re.split(r"[\\/]", woerter[0])[-1].lower() if woerter else ""
    return re.sub(r"\.(?:exe|cmd|bat)$", "", wort)


class _Bereich:
    """Ein Gueltigkeitsbereich (Modul, Funktion/Lambda, Klasse, Comprehension) mit seinen Bindungen."""

    __slots__ = ("art", "eltern", "bindungen", "lokale", "globale", "nichtlokale", "globalbindungen")

    def __init__(self, art, eltern, lokale=(), globale=(), nichtlokale=()):
        self.art, self.eltern = art, eltern
        self.bindungen = {}                 # Name -> [_Bindung], in Quelltext-Reihenfolge; die letzte gilt
        self.lokale, self.globale, self.nichtlokale = set(lokale), set(globale), set(nichtlokale)
        # Zuweisungen/Imports an `global`-Namen im Rumpf: nur innerhalb dieser Funktion sichtbar. Fuer Modul-Code
        # aendern sie die Bindung nicht (statische Analyse kennt keine Aufruf-Reihenfolge; Modulebene ist massgeblich).
        self.globalbindungen = {}


class _Bindung:
    """Was ein Name an einer Stelle bedeutet: Ketten (Import-Herkunft), ggf. die Befehlsliste und ihre Ergaenzungen."""

    __slots__ = ("ketten", "liste", "erg", "zeile")

    def __init__(self, ketten=(), liste=None, zeile=0):
        self.ketten, self.liste, self.erg = list(ketten), liste, []
        self.zeile = zeile                      # Zeile des Imports (nur fuer Import-Bindungen)


def _vorscan(koerper, parameter=()):
    """Namen, die im Rumpf (ohne verschachtelte Bereiche) gebunden werden, sowie `global`/`nonlocal`."""
    lokale, globale, nichtlokale = set(parameter), set(), set()
    stapel = list(koerper)
    while stapel:
        n = stapel.pop()
        art = type(n)
        if art is ast.Name:
            if type(n.ctx) is not ast.Load:
                lokale.add(n.id)
        elif art is ast.Import:
            lokale.update(a.asname or a.name.split(".")[0] for a in n.names)
        elif art is ast.ImportFrom:
            lokale.update(a.asname or a.name for a in n.names if a.name != "*")
        elif art is ast.Global:
            globale.update(n.names)
        elif art is ast.Nonlocal:
            nichtlokale.update(n.names)
        elif art in (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef):
            lokale.add(n.name)
            continue
        elif art in _BEREICH_KNOTEN:
            continue
        elif art is ast.ExceptHandler:
            if n.name:
                lokale.add(n.name)
        elif art in (ast.MatchAs, ast.MatchStar):
            if n.name:
                lokale.add(n.name)
        elif art is ast.MatchMapping:
            if n.rest:
                lokale.add(n.rest)
        stapel.extend(ast.iter_child_nodes(n))
    return lokale - globale - nichtlokale, globale, nichtlokale


def _parameter(args):
    """Alle Parameternamen einer Funktion oder eines Lambdas."""
    namen = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
    namen += [a.arg for a in (args.vararg, args.kwarg) if a is not None]
    return namen


def _ziel_namen(ziel):
    """Alle Namen eines Zuweisungsziels (auch Entpacken `a, (b, *c) = ...`)."""
    if isinstance(ziel, ast.Name):
        yield ziel.id
    elif isinstance(ziel, (ast.Tuple, ast.List)):
        for e in ziel.elts:
            yield from _ziel_namen(e.value if isinstance(e, ast.Starred) else e)


class _Analyse:
    """EINE Namensaufloesung fuer alle Bindungsarten (Zuweisung, AnnAssign, AugAssign, Parameter, for/with/Entpack-
    Ziel, Comprehension-Ziel, except-as, import, def/class, global/nonlocal, Walross) ueber einen Bereichsstapel
    (Modul/Funktion/Lambda/Klasse/Comprehension). Darauf setzen auf: (a) Bibliotheks-Ketten, (b) Start-Funktionen,
    (c) Befehlsvariablen. Ein Durchlauf in Quelltext-Reihenfolge; massgeblich ist die letzte sichtbare Bindung.
    """

    def __init__(self, tiefe_erreicht):
        self.modul = self.bereich = _Bereich("modul", None)
        self.tiefe_erreicht = tiefe_erreicht
        self.nutzung, self.aufrufe = [], []
        self.h = {
            ast.Name: self.n_name, ast.Attribute: self.n_attribut, ast.Call: self.n_aufruf,
            ast.Assign: self.n_zuweisung, ast.AnnAssign: self.n_annzuweisung, ast.AugAssign: self.n_augzuweisung,
            ast.NamedExpr: self.n_walross, ast.For: self.n_for, ast.AsyncFor: self.n_for,
            ast.With: self.n_with, ast.AsyncWith: self.n_with, ast.Import: self.n_import,
            ast.ImportFrom: self.n_importfrom, ast.FunctionDef: self.n_funktion,
            ast.AsyncFunctionDef: self.n_funktion, ast.Lambda: self.n_lambda, ast.ClassDef: self.n_klasse,
            ast.ExceptHandler: self.n_handler, ast.ListComp: self.n_comp, ast.SetComp: self.n_comp,
            ast.GeneratorExp: self.n_comp, ast.DictComp: self.n_comp, ast.MatchAs: self.n_match,
            ast.MatchStar: self.n_match, ast.MatchMapping: self.n_match, ast.Global: self.nichts,
            ast.Nonlocal: self.nichts}

    # --- Besuchen ---------------------------------------------------------------------------------------------
    def besuche(self, k):
        f = self.h.get(type(k))
        if f is None:
            self.kinder(k)
        else:
            f(k)

    def kinder(self, k):
        for c in ast.iter_child_nodes(k):
            self.besuche(c)

    def nichts(self, k):
        pass

    # --- Aufloesung -------------------------------------------------------------------------------------------
    def nachschlagen(self, name):
        """Die an dieser Stelle sichtbare Bindung des Namens (oder None: ungebunden/unbekannt)."""
        b = self.bereich
        while b is not None:
            if b.art != "modul" and name in b.globale:
                eigene = b.globalbindungen.get(name)
                if eigene:
                    return eigene[-1]
                b = self.modul
                continue
            if b.art != "modul" and name in b.nichtlokale:
                b = b.eltern
                continue
            if b.art == "klasse" and b is not self.bereich:
                b = b.eltern                    # Klassenrumpf ist fuer darin liegende Funktionen nicht sichtbar
                continue
            liste = b.bindungen.get(name)
            if liste:
                return liste[-1]
            if name in b.lokale and b.art in ("funktion", "comp"):
                return None                     # lokal, aber noch nicht gebunden: verdeckt alles ausserhalb
            b = b.eltern
        return None

    def bindungsliste(self, name, walross=False):
        """Die Liste, in die eine neue Bindung des Namens gehoert (je nach global/nonlocal/Walross)."""
        b = self.bereich
        if walross:
            while b.art == "comp":
                b = b.eltern
        if b.art != "modul" and name in b.globale:
            return b.globalbindungen.setdefault(name, [])
        if b.art != "modul" and name in b.nichtlokale:
            t = b.eltern
            while t is not None and t.art != "funktion":
                t = t.eltern
            b = t or self.modul
        return b.bindungen.setdefault(name, [])

    def binden(self, name, bindung, walross=False):
        self.bindungsliste(name, walross).append(bindung)
        return bindung

    def ableiten(self, ausdruck):
        """Ketten, die ein Ausdruck liefert, wenn seine Wurzel an einen Import gebunden ist (Ableitungstiefe begrenzt)."""
        kette = _kette(ausdruck)
        if not kette:
            return []
        b = self.nachschlagen(kette[0])
        neu = []
        for vorn, tiefe in (b.ketten if b else ()):
            if tiefe + 1 > BINDUNG_ABLEITUNG_TIEFE:
                if self.tiefe_erreicht is not None:
                    self.tiefe_erreicht.append(1)
                continue
            neu.append((vorn + kette[1:], tiefe + 1))
        return neu

    def binde_ziel(self, ziel, ketten, liste=None, walross=False):
        if isinstance(ziel, ast.Name):
            self.binden(ziel.id, _Bindung(ketten, liste), walross)
        elif isinstance(ziel, (ast.Tuple, ast.List)):
            for e in ziel.elts:
                self.binde_ziel(e.value if isinstance(e, ast.Starred) else e, ketten, None, walross)
        else:
            self.besuche(ziel)                  # `self.x = ...`, `d[k] = ...`: die Namen darin werden gelesen

    # --- Gebrauch ---------------------------------------------------------------------------------------------
    def melde(self, zeile, kette, nackt):
        b = self.nachschlagen(kette[0])
        for vorn, tiefe in (b.ketten if b else ()):
            if vorn[0] == STD_MARKE or (nackt and tiefe):
                continue                        # Start-Module sind kein Programm; abgeleiteter Name ohne Attribut kein Gebrauch
            # (Zeile, Kette, lokaler Name, wie viele Kettenglieder der Alias selbst abdeckt, Import-Zeile)
            self.nutzung.append((zeile, vorn + kette[1:], kette[0], len(vorn) if tiefe == 0 else 0,
                                 b.zeile if tiefe == 0 else 0))

    def n_name(self, k):
        if type(k.ctx) is ast.Load:
            self.melde(k.lineno, (k.id,), True)
        else:
            self.binden(k.id, _Bindung())       # Store/Del ausserhalb einer erkannten Zuweisung: Bindung aufgehoben

    def unterausdruecke(self, k):
        """Alles in einer Kette ausser der Kette selbst: Aufrufe (mit Argumenten) und Indizes."""
        while True:
            if isinstance(k, ast.Attribute):
                k = k.value
            elif isinstance(k, ast.Call):
                self.besuche(k)
                return
            elif isinstance(k, ast.Subscript):
                self.besuche(k.slice)
                k = k.value
            elif isinstance(k, ast.Await):
                k = k.value
            else:
                return

    def n_attribut(self, k):
        kette = _kette(k)
        if kette:
            self.melde(k.end_lineno, kette, False)
            self.unterausdruecke(k)
        else:
            self.kinder(k)

    def n_aufruf(self, k):
        f = k.func
        if isinstance(f, (ast.Name, ast.Attribute)):
            self.besuche(f)
            kf = _kette(f)
        else:
            self.besuche(f)
            kf = None
        for a in k.args:
            self.besuche(a)
        for kw in k.keywords:
            self.besuche(kw.value)
        if not kf:
            return
        if (isinstance(f, ast.Attribute) and f.attr in ("append", "extend") and isinstance(f.value, ast.Name)
                and k.args):                    # `cmd.append("x")` erweitert die sichtbare Befehlsliste
            b = self.nachschlagen(f.value.id)
            if b is not None and b.liste is not None:
                a0 = k.args[0]
                b.erg.append((self.bereich, a0.elts if isinstance(a0, (ast.List, ast.Tuple)) else [a0]))
        b = self.nachschlagen(kf[0])
        pfad = None
        for vorn, _ in (b.ketten if b else ()):
            if vorn[0] == STD_MARKE:
                pfad = (vorn + kf[1:])[1:]
                break
        if pfad in _START_FUNKTIONEN:
            self.start(k, pfad)

    def start(self, k, pfad):
        quelle = k.args[0] if k.args else next((kw.value for kw in k.keywords if kw.arg == "args"), None)
        if quelle is None:
            return
        elemente = None
        if isinstance(quelle, ast.Name):
            b = self.nachschlagen(quelle.id)    # nur wenn die sichtbare Bindung genau diese Listen-Zuweisung ist
            if b is not None and b.liste is not None:
                elemente = list(b.liste.elts)
                for bereich, mehr in b.erg:
                    if bereich is self.bereich:
                        elemente += list(mehr)
        elif isinstance(quelle, (ast.List, ast.Tuple)):
            elemente = list(quelle.elts)
        elif pfad[-1] == "create_subprocess_exec":
            elemente = list(k.args)
        if elemente is None:
            if isinstance(quelle, ast.Constant) and isinstance(quelle.value, str) and quelle.value.split():
                woerter = quelle.value.split()
                self.aufrufe.append((_befehl_name(woerter[0]), [(quelle.lineno, w) for w in woerter[1:]]))
            return
        if not elemente or not (isinstance(elemente[0], ast.Constant) and isinstance(elemente[0].value, str)):
            return
        self.aufrufe.append((_befehl_name(elemente[0].value),
                             [(e.lineno, e.value) for e in elemente[1:]
                              if isinstance(e, ast.Constant) and isinstance(e.value, str)]))

    # --- Bindungsarten ----------------------------------------------------------------------------------------
    def n_zuweisung(self, k):
        self.besuche(k.value)
        ketten = self.ableiten(k.value)
        einzeln = len(k.targets) == 1 and isinstance(k.targets[0], ast.Name)
        liste = k.value if einzeln and isinstance(k.value, (ast.List, ast.Tuple)) else None
        for t in k.targets:
            self.binde_ziel(t, ketten, liste)

    def n_annzuweisung(self, k):
        self.besuche(k.annotation)
        if k.value is None:
            return
        self.besuche(k.value)
        liste = k.value if isinstance(k.value, (ast.List, ast.Tuple)) else None
        self.binde_ziel(k.target, self.ableiten(k.value), liste)

    def n_augzuweisung(self, k):
        self.besuche(k.value)
        if isinstance(k.target, ast.Name):
            b = self.nachschlagen(k.target.id)
            if (isinstance(k.op, ast.Add) and isinstance(k.value, (ast.List, ast.Tuple))
                    and b is not None and b.liste is not None):
                b.erg.append((self.bereich, k.value.elts))          # `cmd += [...]` erweitert die Befehlsliste
                return
            self.binden(k.target.id, _Bindung(self.ableiten(k.value)))
        else:
            self.besuche(k.target)

    def n_walross(self, k):
        self.besuche(k.value)
        self.binde_ziel(k.target, self.ableiten(k.value), None, walross=True)

    def n_for(self, k):
        self.besuche(k.iter)
        self.binde_ziel(k.target, self.ableiten(k.iter))
        for s in k.body + k.orelse:
            self.besuche(s)

    def n_with(self, k):
        for item in k.items:
            self.besuche(item.context_expr)
            if item.optional_vars is not None:
                self.binde_ziel(item.optional_vars, self.ableiten(item.context_expr))
        for s in k.body:
            self.besuche(s)

    def n_import(self, k):
        for a in k.names:
            wurzel = a.name.split(".")[0]
            name = a.asname or wurzel
            kette = tuple(a.name.split(".")) if a.asname else (wurzel,)
            if wurzel in sys.stdlib_module_names:
                # Standardbibliothek ist kein Programm der Liste; nur die Start-Module werden fuer den Aufruf-Nachweis
                # gebunden (Marke "<std>"), mit derselben Bereichs-Bindung wie Bibliotheken.
                self.binden(name, _Bindung([((STD_MARKE,) + kette, 0)] if wurzel in _START_MODULE else ()))
            else:
                self.binden(name, _Bindung([(kette, 0)], zeile=k.lineno))

    def n_importfrom(self, k):
        if k.level or not k.module:
            for a in k.names:                   # relativer Import: der Name gehoert dem Repo, nicht einem Programm
                if a.name != "*":
                    self.binden(a.asname or a.name, _Bindung())
            return
        std = k.module.split(".")[0] in sys.stdlib_module_names
        for a in k.names:
            if a.name == "*":
                continue
            kette = tuple(k.module.split(".")) + (a.name,)
            if std:
                self.binden(a.asname or a.name, _Bindung(
                    [((STD_MARKE,) + kette, 0)] if k.module.split(".")[0] in _START_MODULE else ()))
            else:
                self.binden(a.asname or a.name, _Bindung([(kette, 0)], zeile=k.lineno))

    def n_handler(self, k):
        if k.type is not None:
            self.besuche(k.type)
        b = self.binden(k.name, _Bindung()) if k.name else None     # nur im Handler-Block gebunden
        for s in k.body:
            self.besuche(s)
        if b is not None:
            liste = self.bindungsliste(k.name)
            if b in liste:
                liste.remove(b)

    def n_match(self, k):
        name = k.rest if isinstance(k, ast.MatchMapping) else k.name
        self.kinder(k)
        if name:
            self.binden(name, _Bindung())

    def neuer_bereich(self, art, koerper, parameter=()):
        if art == "funktion":
            lokale, globale, nichtlokale = _vorscan(koerper, parameter)
        else:
            lokale, globale, nichtlokale = set(parameter), (), ()
        eltern = self.bereich
        self.bereich = _Bereich(art, eltern, lokale, globale, nichtlokale)
        for p in parameter:
            self.bereich.bindungen[p] = [_Bindung()]
        return eltern

    def annotationen(self, k):
        """Parameter- und Rueckgabe-Annotationen (echte Ausdruecke, keine Zeichenketten) im umgebenden Bereich."""
        a = k.args
        for p in a.posonlyargs + a.args + a.kwonlyargs + [x for x in (a.vararg, a.kwarg) if x is not None]:
            if p.annotation is not None:
                self.besuche(p.annotation)
        if getattr(k, "returns", None) is not None:
            self.besuche(k.returns)

    def n_funktion(self, k):
        for d in k.decorator_list:
            self.besuche(d)
        for d in k.args.defaults + [x for x in k.args.kw_defaults if x is not None]:
            self.besuche(d)
        self.annotationen(k)
        self.binden(k.name, _Bindung())         # der Name wird im umgebenden Bereich neu gebunden
        eltern = self.neuer_bereich("funktion", k.body, _parameter(k.args))
        for s in k.body:
            self.besuche(s)
        self.bereich = eltern

    def n_lambda(self, k):
        for d in k.args.defaults + [x for x in k.args.kw_defaults if x is not None]:
            self.besuche(d)
        eltern = self.neuer_bereich("funktion", [], _parameter(k.args))
        self.besuche(k.body)
        self.bereich = eltern

    def n_klasse(self, k):
        for d in k.decorator_list + k.bases + [kw.value for kw in k.keywords]:
            self.besuche(d)
        self.binden(k.name, _Bindung())
        eltern = self.neuer_bereich("klasse", k.body)
        for s in k.body:
            self.besuche(s)
        self.bereich = eltern

    def n_comp(self, k):
        erste = k.generators[0]
        self.besuche(erste.iter)                # der erste Iterator wird im umgebenden Bereich ausgewertet
        ketten = self.ableiten(erste.iter)
        ziele = [n for g in k.generators for n in _ziel_namen(g.target)]
        eltern = self.neuer_bereich("comp", [], ziele)
        for i, g in enumerate(k.generators):
            if i:
                self.besuche(g.iter)
                ketten = self.ableiten(g.iter)
            self.binde_ziel(g.target, ketten)
            for bedingung in g.ifs:
                self.besuche(bedingung)
        if isinstance(k, ast.DictComp):
            self.besuche(k.key)
            self.besuche(k.value)
        else:
            self.besuche(k.elt)
        self.bereich = eltern


def python_nutzung(baum, tiefe_erreicht=None):
    """Nur die Gebrauchs-Ketten von `python_analyse`."""
    return python_analyse(baum, tiefe_erreicht)[0]


def python_analyse(baum, tiefe_erreicht=None):
    """Ein Durchlauf in Quelltext-Reihenfolge: (Gebrauchs-Ketten [(zeile, kette)], Aufruf-Nachweis).

    Ketten: Wurzel an einen Import gebunden (`import anyio as a`; `a.to_thread.run_sync` ->
    ('anyio','to_thread','run_sync')); auch Namen, die aus so einem Ausdruck zugewiesen werden
    (`soup = BeautifulSoup(...)`, Ableitung hoechstens BINDUNG_ABLEITUNG_TIEFE Schritte). Es gilt die letzte
    SICHTBARE Bindung des Namens im Bereichsstapel (`_Analyse`): jede andere Bindungsart (Parameter, for-/with-Ziel,
    Comprehension, except-as, def/class, Walross, Neuzuweisung) loest die Import-Bindung in ihrem Bereich ab. Ein
    abgeleiteter Name zaehlt nur mit Attribut (`soup.find_all`), nie nackt; ein direkt importierter auch nackt.
    Schluesselwort-Argumente zaehlen nie. Rest-Luecken: Gebrauch ueber Zeichenketten (`getattr`, `import_module`);
    Gebrauch vor der Bindung im Text (Funktion vor dem Modul-Import).
    Aufruf-Nachweis: [(Befehl, [(zeile, text)])] je Start-Aufruf; die Befehlsliste zaehlt nur, wenn die an der
    Aufrufstelle sichtbare Bindung der Variablen genau diese Listen-/Tupel-Zuweisung ist (plus `append/extend/+=`
    im selben Bereich davor).
    """
    a = _Analyse(tiefe_erreicht)
    for k in baum.body:
        a.besuche(k)
    return a.nutzung, a.aufrufe


def python_aufrufe(baum):
    """Nur der Aufruf-Nachweis von `python_analyse`: [(Befehl, [(zeile, text)])]."""
    return python_analyse(baum)[1]


_DIST = {}


def _dist_module():
    """Normalisierter Paketname -> Modulnamen der installierten Pakete; None, wenn nicht lesbar."""
    if "karte" not in _DIST:
        try:
            karte = {}
            for modul, dists in importlib.metadata.packages_distributions().items():
                for d in dists:
                    karte.setdefault(re.sub(r"[-_.]+", "-", d).lower(), set()).add(modul)
            _DIST["karte"] = karte
        except (OSError, ValueError, UnicodeError):
            _DIST["karte"] = None
    return _DIST["karte"]


def importnamen(paketname):
    """Modulnamen eines Pakets: installierte Zuordnung, sonst Paketname mit `-` -> `_`."""
    karte = _dist_module() or {}
    norm = re.sub(r"[-_.]+", "-", paketname).lower()
    return set(karte.get(norm, ())) | {norm.replace("-", "_")}


_MODULPFADE = {}
_DATEIMODULE = {}


def modulpfade(paketname):
    """Alle Modul- und Unterpaket-Pfade (`scipy.stats`) der installierten Dateien eines Pakets (E6b Regel 4).

    Quelle: die Dateiliste des installierten Pakets (`importlib.metadata`), nichts wird importiert. Nicht
    installiert oder nicht lesbar: leere Menge (dann ist kein Pfad als reiner Modulpfad bekannt).
    """
    norm = re.sub(r"[-_.]+", "-", paketname).lower()
    if norm not in _MODULPFADE:
        pfade = set()
        try:
            dateien = importlib.metadata.distribution(paketname).files or ()
        except (importlib.metadata.PackageNotFoundError, OSError, ValueError, UnicodeError):
            dateien = ()
        for f in dateien:
            teile = f.parts
            if (not teile or "__pycache__" in teile or teile[0].endswith((".dist-info", ".data", ".egg-info"))
                    or not re.search(r"\.(?:py|pyd|so)$", teile[-1])):
                continue
            stamm = teile[-1].split(".")[0]
            modul = list(teile[:-1]) + ([] if stamm == "__init__" else [stamm])
            for n in range(1, len(modul) + 1):
                pfade.add(".".join(modul[:n]))
        _MODULPFADE[norm] = frozenset(pfade)
    return _MODULPFADE[norm]


def dateimodule(paketname):
    """Module, die als Datei zu DIESEM Paket gehoeren (`a/b/__init__.py` -> `a.b`, `a/b/c.py` -> `a.b.c`).

    Anders als `modulpfade` ohne reine Verzeichnis-Vorfahren: ein Namespace-Ordner `langgraph/`, den sich
    `langgraph` und `langgraph-prebuilt` teilen, gehoert keinem von beiden allein. Leere Menge = nicht
    installiert oder Dateiliste nicht lesbar (dann ist die Zuordnung nicht pruefbar).
    """
    norm = re.sub(r"[-_.]+", "-", paketname).lower()
    if norm not in _DATEIMODULE:
        module = set()
        try:
            dateien = importlib.metadata.distribution(paketname).files or ()
        except (importlib.metadata.PackageNotFoundError, OSError, ValueError, UnicodeError):
            dateien = ()
        for f in dateien:
            teile = f.parts
            if (not teile or "__pycache__" in teile or teile[0].endswith((".dist-info", ".data", ".egg-info"))
                    or not re.search(r"\.(?:py|pyd|so)$", teile[-1])):
                continue
            stamm = teile[-1].split(".")[0]
            module.add(".".join(list(teile[:-1]) + ([] if stamm == "__init__" else [stamm])))
        module.discard("")
        _DATEIMODULE[norm] = frozenset(module)
    return _DATEIMODULE[norm]


class _Gebrauch:
    """Einmal je Lauf gebaute Nachweis-Indizes ueber den Bestand (Syntaxbaum je .py, Workflow-Schritte)."""

    def __init__(self, bestand):
        self.bestand = bestand
        self._py = None
        self._py_aufrufe = {}
        self._schritte = None
        self.py_fehler = []
        self.dist_fehler = False
        self.tiefe_erreicht = []

    def python(self):
        """Modul-Wurzel -> letztes Kettenglied -> [(pfad, zeile, kette, position)]; nur Positionen ab 1."""
        if self._py is None:
            self._py = {}
            self.dist_fehler = _dist_module() is None
            for pfad, text in sorted(self.bestand.python.items()):
                try:
                    baum = ast.parse(text)
                except (SyntaxError, ValueError, RecursionError):
                    self.py_fehler.append(pfad)
                    continue
                try:
                    nutzung, self._py_aufrufe[pfad] = python_analyse(baum, self.tiefe_erreicht)
                except RecursionError:
                    self.py_fehler.append(pfad)
                    continue
                for zeile, kette, lokal, abdeckt, importzeile in nutzung:
                    for i in range(1, len(kette)):
                        self._py.setdefault(kette[0], {}).setdefault(kette[i], []).append(
                            (pfad, zeile, kette, i, lokal, abdeckt, importzeile))
        return self._py

    def aufrufe(self):
        """pfad -> (Befehle, Konstanten) je .py-Datei (E6b: Aufruf-Dateien)."""
        self.python()
        return self._py_aufrufe

    def workflow_schritte(self):
        """Liste (pfad, action, {schluessel: [(nr, text)]}) aller Schritte mit `uses:` und `with:`."""
        if self._schritte is None:
            self._schritte = []
            for pfad, zeilen in self.bestand.dateien.items():
                if _ohne_ort(pfad).startswith((".github/workflows/", ".github/actions/")):
                    self._schritte.extend((pfad, a, k) for a, k in _workflow_schritte(zeilen))
        return self._schritte


def _workflow_schritte(zeilen):
    """Zeilenautomat (nur so stimmt die Zeilennummer der Fundstelle): [(action, {with-Schluessel: [(nr, text)]})]."""
    schritte, akt, mit = [], None, None
    for nr, text in zeilen:
        roh = text.lstrip(" ")
        if not roh or roh.startswith("#"):
            continue
        einzug = len(text) - len(roh)
        if akt is not None and einzug <= akt["einzug"]:
            akt, mit = None, None
        strich = roh == "-" or roh.startswith("- ")
        if akt is None and strich:
            akt = {"einzug": einzug, "uses": None, "keys": {}}
            schritte.append(akt)
        if akt is None:
            continue
        if strich and einzug == akt["einzug"]:
            roh = roh[1:].lstrip()
            einzug = len(text) - len(roh)
            akt["schluessel"] = einzug
        if einzug == akt.get("schluessel"):
            m = re.match(r"uses:\s*['\"]?([^\s'\"#@]+)", roh)
            if m:
                akt["uses"] = "/".join(m[1].split("/")[:2]).lower()
            mit = {"einzug": einzug, "kind": None} if re.match(r"with:\s*(#.*)?$", roh) else None
            fluss = re.match(r"with:\s*\{(.*)\}\s*(#.*)?$", roh)         # Flow-Stil: with: {mirror-token: abc}
            if fluss:
                for teil in fluss[1].split(","):
                    m = re.match(r"\s*['\"]?([\w.-]+)['\"]?\s*:", teil)
                    if m:
                        akt["keys"].setdefault(m[1], []).append((nr, text))
            continue
        if mit is not None:
            if einzug <= mit["einzug"]:
                mit = None
            else:
                if mit["kind"] is None:
                    mit["kind"] = einzug
                if einzug == mit["kind"]:
                    m = re.match(r"([\w.-]+)\s*:", roh)
                    if m:
                        akt["keys"].setdefault(m[1], []).append((nr, text))
    return [(a["uses"], a["keys"]) for a in schritte if a["uses"] and a["keys"]]


class _BasisZeilen:
    """Zeilenliste; Treffer = ganzer, unterscheidbarer Bezeichner als ganzes Wort (Prosa- und Dokument-Arten)."""

    streng = True

    def __init__(self, zeilen):
        self.zeilen = zeilen

    def suche(self, ids):
        muster = [re.compile(r"(?<!\w)" + re.escape(b) + r"(?!\w)") for b in ids]
        aus = []
        for pfad, nr, text in self.zeilen:
            if any(m.search(text) for m in muster):
                aus.append("%s:%d: %s" % (pfad, nr, entschaerfen(text.strip(), AUSZUG_ZEICHEN)))
                if len(aus) == FUNDSTELLEN_PRO_TREFFER:
                    break
        return aus


class _BasisPython:
    """Bibliothek: Treffer nur, wenn eine .py-Datei das Paket importiert und der Bezeichner an die Bindung gekoppelt ist."""

    streng = False

    def __init__(self, programm, gebrauch):
        self.gebrauch = gebrauch
        self.name = programm["name"]
        self.module = None          # erst bei der ersten Suche: die Paketzuordnung zu lesen ist teuer (einmal je Lauf)

    def _gehoert_zur_distribution(self, pfad):
        """Liegt ein Praefix der Kette in einem Modul, das DIESES Paket mitbringt (nicht nur die Import-Wurzel teilt)?

        Namespace-/Geschwister-Pakete (`langgraph-prebuilt` neben `langgraph`) teilen die Wurzel `langgraph`; ein
        Treffer fuer `StateGraph` aus `langgraph.graph` gehoert nur zu `langgraph`. Nicht pruefbar (nicht
        installiert): wie bisher angenommen.
        """
        eigene = dateimodule(self.name)
        return not eigene or any(".".join(pfad[:j]) in eigene for j in range(1, len(pfad) + 1))

    def suche(self, ids):
        if self.module is None:
            self.module = importnamen(self.name)
        index = self.gebrauch.python()
        treffer = set()
        for b in ids:
            teile = tuple(b.split("."))
            if not all(t.isidentifier() for t in teile):
                continue
            for modul in self.module:
                for pfad, zeile, kette, i, lokal, abdeckt, importzeile in index.get(modul, {}).get(teile[-1], ()):
                    if i >= len(teile) - 1 and kette[i - len(teile) + 1:i + 1] == teile:
                        # Ein reiner Modul- oder Unterpaket-Pfad (`scipy.stats`) ist kein Mitglied (E6b Regel 4).
                        if (".".join(kette[:i + 1]) not in modulpfade(self.name)
                                and self._gehoert_zur_distribution(kette[:i + 1])):
                            treffer.add((pfad, zeile, teile[-1], lokal, i < abdeckt, importzeile))
        aus = []
        for pfad, zeile, letzter, lokal, alias_deckt, importzeile in sorted(treffer):
            text = self.gebrauch.bestand.zeile(pfad, zeile)
            if text is None:
                continue
            # Die Fundstelle muss den gesuchten Bezeichner selbst tragen (`soup.find_all`), oder, wenn ihn der Import-Alias
            # selbst benennt (`from langsmith import trace as _ls_trace` -> `_ls_trace(...)`), den Alias; dann zeigt die
            # Fundstelle zusaetzlich die Import-Zeile, damit der Bezeichner sichtbar ist.
            wort = lambda w: re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text)
            zusatz = ""
            if not wort(letzter):
                if not (alias_deckt and wort(lokal)):
                    continue
                imp = self.gebrauch.bestand.zeile(pfad, importzeile) if importzeile else None
                if imp is not None:
                    zusatz = " [Import Zeile %d: %s]" % (importzeile, entschaerfen(imp.strip(), 100))
            aus.append("%s:%d: %s%s" % (pfad, zeile, entschaerfen(text.strip(), max(40, AUSZUG_ZEICHEN - len(zusatz))), zusatz))
            if len(aus) == FUNDSTELLEN_PRO_TREFFER:
                break
        return aus


class _BasisAction:
    """Action: Treffer nur, wenn der Bezeichner ein Schluessel unter `with:` des Schritts ist, der die Action benutzt."""

    streng = False

    def __init__(self, programm, gebrauch):
        self.name = programm["name"].lower()
        self.gebrauch = gebrauch

    def suche(self, ids):
        aus = []
        for pfad, action, schluessel in self.gebrauch.workflow_schritte():
            if action != self.name:
                continue
            for b in ids:
                for nr, text in schluessel.get(b, ()):
                    aus.append((pfad, nr, "%s:%d: %s" % (pfad, nr, entschaerfen(text.strip(), AUSZUG_ZEICHEN))))
        return [f for _, _, f in sorted(set(aus))[:FUNDSTELLEN_PRO_TREFFER]]


def _code_teil(text, suffix):
    """Zeile ohne Zeilenende-Kommentar (`# ...` ausserhalb von Anfuehrungszeichen); JSON kennt keine Kommentare."""
    if suffix == ".json":
        return text
    quote = None
    for i, c in enumerate(text):
        if quote:
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "#" and (i == 0 or text[i - 1].isspace()):
            return text[:i]
    return text


def _shell_befehle(zeile):
    """[(Befehlsname, Argumente)] einer Shell-/PowerShell-Zeile.

    Zeichenketten-Inhalt (einfache/doppelte Anfuehrungszeichen) und Kommentare (`#` am Wortanfang) sind kein
    Befehlsanfang: `echo "(opencode write)"` ruft nichts auf. Befehle trennen `;`, `&&`, `||`, `|`, `&`, `(`, `)` und
    Backticks ausserhalb von Anfuehrungszeichen; ein fuehrendes `&` (PowerShell-Aufruf), `$`, Zuweisungen `X=1` und
    `sudo` werden uebersprungen. Die Argumente behalten ihre Anfuehrungszeichen. Rest-Luecke: Befehle in
    Anfuehrungszeichen (`"$(opencode x)"`) und Here-Strings werden nicht erkannt.
    """
    segmente, akt, quote, i = [], [], None, 0
    while i < len(zeile):
        c = zeile[i]
        if quote:
            akt.append(c)
            if c == "\\" and quote == '"' and i + 1 < len(zeile):
                akt.append(zeile[i + 1])
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
            akt.append(c)
        elif c == "#" and (not akt or akt[-1].isspace()):
            break
        elif c in ";|&()`":
            segmente.append("".join(akt))
            akt = []
        else:
            akt.append(c)
        i += 1
    segmente.append("".join(akt))
    aus = []
    for seg in segmente:
        woerter = seg.strip().lstrip("$").split()
        while woerter and (re.fullmatch(r"\w+=\S*", woerter[0]) or woerter[0] in ("sudo", "env", "exec", "time")):
            woerter = woerter[1:]
        if not woerter:
            continue
        name = re.split(r"[\\/]", woerter[0].strip("\"'"))[-1].lower()
        name = re.sub(r"\.(?:exe|cmd|bat|ps1)$", "", name)
        aus.append((name, " ".join(woerter[1:])))
    return aus


def _wort(name):
    return re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.I)


class _BasisKonfig:
    """npm-Paket, Programm, Abbild, Werkzeug-CLI: Treffer nur in Konfig- und Aufruf-Dateien des Programms (E6b).

    Konfig-Datei = .json/.toml/.yaml/.yml, dem Programm zugeordnet (CLI_KONFIG) oder den Programmnamen als ganzes
    Wort nennend; der Bezeichner muss dort Schluessel oder ganzer Wert-Eintrag sein. Aufruf-Datei = .py (Aufruf per
    subprocess/shutil.which, Bezeichner als Zeichenketten-Konstante) oder .sh/.ps1 (Programm als Befehl, Bezeichner
    als ganzes Wort ausserhalb von Kommentaren). Nie Prosa-Dateien, nie Kommentare, nie Docstrings.
    """

    streng = True

    def __init__(self, programm, bestand, gebrauch):
        self.name = programm["name"]
        self.art = programm["art"]
        self.bestand = bestand
        self.gebrauch = gebrauch
        klein = self.name.lower()
        self.befehle = set(CLI_BEFEHLE.get(klein, ())) | {klein, klein.split("/")[-1]}
        self._konfig = self._skripte = None
        self._skript_aufrufe = None

    def konfig_dateien(self):
        if self._konfig is None:
            klein, wort = self.name.lower(), _wort(self.name)
            festes = CLI_KONFIG.get(klein, ())
            self._konfig = []
            for pfad in self.bestand.dateien:
                if Path(pfad).suffix.lower() not in CONFIG_SUFFIXE:
                    continue
                if festes or self.art == "werkzeug-cli":   # Werkzeug-CLIs: nur feste Orte, nie die Namens-Regel
                    if any(_ohne_ort(pfad) == f or (f.endswith("/") and _ohne_ort(pfad).startswith(f)) for f in festes):
                        self._konfig.append(pfad)
                elif (not _ohne_ort(pfad).startswith(KEIN_KONFIG_ORT) and klein in self.bestand.datei_klein[pfad]
                        and wort.search(self.bestand.datei_text[pfad])):
                    self._konfig.append(pfad)
        return self._konfig

    def skript_aufrufe(self):
        """pfad -> [(Zeilennummer, Zeilentext, Argumente)] fuer jeden Befehl dieses Programms in .sh/.ps1-Dateien."""
        if self._skript_aufrufe is None:
            self._skript_aufrufe = {}
            for pfad, zeilen in self.bestand.dateien.items():
                if Path(pfad).suffix.lower() not in SKRIPT_SUFFIXE:
                    continue
                treffer = [(nr, text, args) for nr, text in zeilen
                           for befehl, args in _shell_befehle(text) if befehl in self.befehle]
                if treffer:
                    self._skript_aufrufe[pfad] = treffer
        return self._skript_aufrufe

    def skript_dateien(self):
        return list(self.skript_aufrufe())

    def suche(self, ids):
        treffer = []                # (pfad, nr, text)
        schluessel = [re.compile(r"(?<![\w.\-/])[\"']?%s[\"']?\s*[:=]|(?<![\w.\-])[\"']%s[\"']|^\s*-\s+[\"']?%s[\"']?\s*(?:#.*)?$"
                                 r"|^\s*\[+%s\]+\s*$" % ((re.escape(b),) * 4)) for b in ids]
        wort = [re.compile(r"(?<![\w.\-/])%s(?![\w.\-/])" % re.escape(b)) for b in ids]
        for pfad in self.konfig_dateien():
            for nr, text in self.bestand.dateien[pfad]:
                code = _code_teil(text, Path(pfad).suffix.lower())
                if not code.lstrip().startswith(("//", ";")) and any(m.search(code) for m in schluessel):
                    treffer.append((pfad, nr, text))
        for pfad, aufrufe in self.skript_aufrufe().items():
            for nr, text, args in aufrufe:      # nur Argumente DIESES Befehls, nicht beliebige Zeilen der Datei
                if any(m.search(args) for m in wort):
                    treffer.append((pfad, nr, text))
        for pfad, aufrufe in self.gebrauch.aufrufe().items():
            for befehl, konstanten in aufrufe:
                if befehl not in self.befehle:
                    continue
                for zeile, wert in konstanten:
                    if any(wert == b or wert.startswith(b + "=") for b in ids):
                        text = self.bestand.zeile(pfad, zeile)
                        if text is not None:
                            treffer.append((pfad, zeile, text))
        aus, gesehen = [], set()
        for pfad, nr, text in sorted(treffer, key=lambda t: (t[0], t[1])):
            if (pfad, nr) not in gesehen:
                gesehen.add((pfad, nr))
                aus.append("%s:%d: %s" % (pfad, nr, entschaerfen(text.strip(), AUSZUG_ZEICHEN)))
                if len(aus) == FUNDSTELLEN_PRO_TREFFER:
                    break
        return aus


_PROSA_ARTEN = {"mcp-server", "plugin", "skill", "agent"}


def _basis(programm, bestand, gebrauch=None):
    """Nachweis-Objekt je Programm (`.suche(ids)` -> Fundstellen); Regeln je Art: Plan T2586 E6/E6b."""
    def regeln(path):
        path = _ohne_ort(path)
        return (path.startswith((".claude/skills/", ".claude/agents/", "regeln/"))
                or path in {"AGENTS.md", "opencode.json"})

    art = programm["art"]
    if gebrauch is None:
        gebrauch = _Gebrauch(bestand)
    if art == "bibliothek":
        return _BasisPython(programm, gebrauch)
    if art == "action":
        return _BasisAction(programm, gebrauch)
    if art == "anwendung":
        # Whole documents mentioning the application, plus its MCP tool names.
        name = programm["name"].lower()
        docs = {p for p, _, t in bestand if p.endswith(".md") and name in t.lower()}
        tools = programm.get("tool_namen", [])
        return _BasisZeilen([r for r in bestand if r[0] in docs or any(t in r[2] for t in tools)])
    if art in _PROSA_ARTEN:
        # Prosa-Dateien sind hier die Quelle; die Datei muss den Namen als ganzes Wort nennen.
        wort = _wort(programm["name"])
        klein = programm["name"].lower()
        benutzt = [pfad for pfad in bestand.dateien if regeln(pfad)
                   and klein in bestand.datei_klein[pfad] and wort.search(bestand.datei_text[pfad])]
        return _BasisZeilen([(pfad, nr, t) for pfad in benutzt for nr, t in bestand.dateien[pfad]])
    return _BasisKonfig(programm, bestand, gebrauch)


def _bezeichner_fundstellen(zeile, basis, verworfen=None, unscharf=None):
    ids = bezeichner(zeile, verworfen, getattr(basis, "streng", False), unscharf)
    return basis.suche(ids) if ids else []


def _versionen_lesen(name, versionen, text, einschraenkung, bekannt=frozenset(), bibliothek=False):
    """Rohe Versionen eines Programms regelbasiert lesen (E8b); liefert die stabilen Versionen (neueste zuerst).

    Lauter Befund bleibt: unlesbare Tags erzeugen Warnung und Eintrag in `eingeschraenkt`; Tags anderer
    Teilpakete und doppelte Versionen werden gezaehlt (`uebersprungen`), nie still verworfen. Hat das Programm
    am Ende keine einzige stabile lesbare Version, steht das als eigener Eintrag in `eingeschraenkt` (Regel 7).
    """
    stabil, fremd, unlesbar, vorab_zahl, verworfen = {}, 0, [], 0, 0
    doppelt, unlesbar_bekannt, unlesbar_alle = 0, 0, []
    # Regel 3a: Build-Nummern (`b311`) nur, wenn alle Tags des Programms so aussehen.
    build = bool(versionen) and all(re.fullmatch(r"b\d+", str(v["version"])) for v in versionen)
    for v in versionen:
        if unsicher(str(v["version"])):
            text("Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen")
            verworfen += 1
            continue
        art, vers, vorab_regel = version_lesen(v["version"], name, build, bibliothek)
        if art == "fremd":
            fremd += 1
            continue
        if art == "unlesbar":
            unlesbar_alle.append(str(v["version"]))
            if str(v["version"]) in bekannt:        # schon gemeldet: nur gezaehlt (Folgelauf meldet nur Neues)
                unlesbar_bekannt += 1
                continue
            unlesbar.append(str(v["version"]))
            text("keine lesbare Version: %s %s" % (name, v["version"]))
            continue
        if v["vorab"] or vorab_regel or _vorab_text(vers):
            vorab_zahl += 1
            continue
        rang = _VERSION_RANG[art]
        eintrag = dict(v, version=vers)
        schluessel = Version(vers)          # `1.0` und `1.0.0` sind dieselbe Version
        if schluessel in stabil:
            doppelt += 1
            if rang < stabil[schluessel][0]:
                stabil[schluessel] = (rang, eintrag)
        else:
            stabil[schluessel] = (rang, eintrag)
    uebersprungen = []
    if fremd:
        uebersprungen.append(dict(werkzeug=name, anzahl=fremd,
                                  grund="Tags anderer Teilpakete im selben Repo"))
    if doppelt:
        uebersprungen.append(dict(werkzeug=name, anzahl=doppelt, grund="gleiche Version mehrfach"))
    if verworfen:
        einschraenkung(name, "%d Versionen mit Schlüssel-Muster, nicht übernommen" % verworfen, "nicht abgeglichen")
    if unlesbar:
        einschraenkung(name, "keine lesbare Version: %d Tags (%s)" % (len(unlesbar), ", ".join(unlesbar)),
                       "Diese Versionen nicht abgeglichen; die übrigen Versionen des Programms laufen weiter")
    if versionen and not stabil:
        grund = "alle %d Tags nicht abgleichbar (Vorab %d, Tags anderer Teilpakete %d, unlesbar %d)" % (
            len(versionen), vorab_zahl, fremd, len(unlesbar_alle))
        # Die Warnung bleibt in jedem Lauf sichtbar (der Starter gibt nur `warnungen` aus); nur der
        # `eingeschraenkt`-Eintrag wird als bekannte Dauer-Einschraenkung unterdrueckt.
        text("%s: %s" % (name, grund))
        einschraenkung(name, grund, DAUER_AUSWIRKUNG)
    return [e for _, e in stabil.values()], uebersprungen, unlesbar_alle, unlesbar_bekannt


def _eintraege(zeilen):
    """Zeilen eines Release-Textes zu Eintraegen: [(Nummer der ersten Zeile, Text)].

    Eine Fortsetzungszeile (eingerueckt, oder ohne Aufzaehlungszeichen direkt unter einem Aufzaehlungspunkt)
    gehoert zum Eintrag davor; eine Leerzeile, ein neuer Punkt oder eine Ueberschrift beendet ihn. Ein Eintrag ist
    hoechstens ein Treffer. Einzeln gelieferte Zeilen ohne Aufzaehlung bleiben je eine Zeile.
    """
    aus, offen, punkt = [], False, False
    for nr, zeile in enumerate(zeilen, 1):
        if not zeile.strip():
            offen = False
            continue
        neuer_punkt = re.match(r"\s*(?:[-*+]|\d+[.)])\s", zeile) is not None
        kopf = zeile.lstrip().startswith("#")
        if offen and not neuer_punkt and not kopf and (zeile[:1] in (" ", "\t") or punkt):
            aus[-1] = (aus[-1][0], aus[-1][1].rstrip() + " " + zeile.strip())
            continue
        aus.append((nr, zeile))
        offen, punkt = True, neuer_punkt
    return aus


def _oberhalb_installiert(version, p):
    installiert = Version(p["installiert"])
    if p.get("installiert_art") == "linie":
        n = len(installiert.release)
        return Version(version).release[:n] > installiert.release
    return Version(version) > installiert


def _veraltet_bericht(res, programme, text, einschraenkung):
    """Urteile erst nach den Quellen, aber auch für nach Budgetende unbefragte Einträge.

    pip/npm-Urteile sind unabhängig von GitHub. Ausfälle werden nie als aktuell
    gezählt, und diese Warnungen werden bewusst nicht über Dauer-Fingerabdrücke unterdrückt.
    """
    veraltet, festgelegt, fehler = {}, {}, {}
    bilder_unlesbar = 0
    pip_ausfaelle = [p for p in programme if p["art"] == "bibliothek"
                    and p.get("neueste_quelle") == "pip list --outdated" and p.get("neueste_fehler")]
    if pip_ausfaelle:
        gruende = "; ".join(sorted({p["neueste_fehler"] for p in pip_ausfaelle}))
        auswirkung = "%d Bibliotheken ohne neueste; veraltet-Urteil nicht möglich" % len(pip_ausfaelle)
        einschraenkung("pip list --outdated", gruende, auswirkung)
        fehler.setdefault("bibliothek", []).append("pip list --outdated: %s; %s" % (gruende, auswirkung))
    for p in programme:
        art, name = p["art"], p["name"]
        counts = res["zaehler_arten"][art]
        alt, neu = p.get("installiert"), p.get("neueste")
        grund = None
        if p.get("protokoll_hinweis"):
            fehler.setdefault(art, []).append(p["protokoll_hinweis"])
        if p.get("kanal_hinweis"):
            text(name + ": " + p["kanal_hinweis"], True)
        if p.get("dienst"):
            text(name + ": Dienst, Version liegt beim Anbieter, nicht prüfbar", True)
            continue
        # Ohne Text- UND Versionsquelle gibt es nichts, dessen Ausfall wir melden
        # könnten. Register-/Marktplatz-Ausfälle bleiben dagegen echte Einschränkungen.
        if (art in {"programm", "abbild"} and not p["quelle"]
                and not p.get("neueste_quelle") and not p.get("neueste_fehler") and not neu):
            if not alt:
                counts["installiert_unbekannt"] += 1
                if art == "abbild":
                    bilder_unlesbar += 1
            else:
                counts["neueste_unbekannt"] += 1
            continue
        if not alt:
            counts["installiert_unbekannt"] += 1
            grund = "installierte Version nicht lesbar (%s)" % (p.get("installiert_fehler") or "Installation nicht belegt")
            if art == "abbild":
                bilder_unlesbar += 1
        elif not neu or p.get("neueste_fehler"):
            counts["neueste_unbekannt"] += 1
            if p in pip_ausfaelle:
                continue  # Ein ausgefallener Aufruf, nicht ein Ausfall je Bibliothek.
            grund = "neueste nicht lesbar: " + (p.get("neueste_fehler") or "keine Versionsquelle / nicht abgefragt")
        else:
            try:
                a, n = Version(alt), Version(neu)
                if (n.is_prerelease or n.is_devrelease) and not (a.is_prerelease or a.is_devrelease):
                    raise ValueError("neueste ist Vorab-Version")
                if p.get("installiert_art") == "sperrdatei":
                    counts["festgelegt"] += 1
                    festgelegt.setdefault(art, []).append("%s: festgelegt %s (Sperrdatei, Installation nicht belegt), neueste %s" % (name, alt, neu))
                    continue
                if _oberhalb_installiert(neu, p):
                    counts["veraltet"] += 1
                    item = {k: p.get(k) for k in ("art", "name", "installiert", "installiert_quelle", "neueste", "neueste_quelle")}
                    for k in ("neueste_der_linie", "jenseits_kanal"):
                        if p.get(k):
                            item[k] = p[k]
                    res["veraltet"].append(item)
                    quelle = " (opencode-Paket-Cache)" if p.get("installiert_quelle") == "opencode-Paket-Cache" else ""
                    zeile = "%s: veraltet: installiert %s%s, neueste %s" % (name, alt, quelle, neu)
                    if p.get("neueste_der_linie"):
                        zeile += " (der Linie %s: %s)" % (p["linie"], p["neueste_der_linie"])
                    veraltet.setdefault(art, []).append(zeile)
                else:
                    counts["aktuell"] += 1
                    if a > n and p.get("installiert_art") != "linie":
                        text("%s: installiert neuer als neueste: %s > %s" % (name, alt, neu), True)
                if p.get("jenseits_kanal"):
                    text("%s: GitHub kennt neuere Version %s (nicht im Kanal)" % (name, p["jenseits_kanal"]), True)
            except (InvalidVersion, ValueError, TypeError):
                counts["neueste_unbekannt"] += 1
                grund = "Version nicht vergleichbar: installiert %s, neueste %s" % (alt, neu)
        if grund:
            auswirkung = ("Abgleich ab letzter gesehener Version, kein veraltet-Urteil"
                          if not alt else "veraltet-Urteil nicht möglich")
            einschraenkung(name, grund, auswirkung)
            fehler.setdefault(art, []).append(name + ": " + grund)
    if bilder_unlesbar:
        text("Abbilder ohne lesbare Version: %d" % bilder_unlesbar)
    for art, counts in res["zaehler_arten"].items():
        if art in veraltet:
            text("veraltet · %s (%d von %d): %s" % (art, counts["veraltet"], counts["programme"], "; ".join(veraltet[art])), True)
        if art in festgelegt:
            text("festgelegt · %s: %s" % (art, "; ".join(festgelegt[art])), True)
        if art in fehler:
            text("veraltet-Prüfung eingeschränkt · %s: %s" % (art, "; ".join(fehler[art])))
        text("veraltet-Prüfung · %s: geprüft %d · veraltet %d · aktuell %d · installiert nicht lesbar %d · neueste nicht lesbar %d · festgelegt %d" % (
            art, counts["veraltet"] + counts["aktuell"], counts["veraltet"], counts["aktuell"],
            counts["installiert_unbekannt"], counts["neueste_unbekannt"], counts["festgelegt"]), True)


# Bestandsmerkpunkt, ausdrücklich kein Installationsmerkpunkt (Beispiel 9b).
# Runde 8: Sperrdateien müssen beim Wiederholen als bereits gesehen zählen.
FESTGELEGT_SCHLUESSEL = "__festgelegt/"
# Bestätigte Quellentypen sind an die Adresse gebunden, nicht an Abruf-Erfolg
# im nächsten Lauf. Altstände ohne Typ bleiben bis zum ersten Beleg unbestimmt.
QUELLENTYP_SCHLUESSEL = "__quellentyp/"


def _verarbeite_inventar(quellen, stand, root, inv):
    from collections import Counter
    from programm_liste import quellen_art
    programme = sorted((dict(p) for p in inv["programme"]), key=lambda p: (p["art"], p["name"]))
    if not programme:
        raise QuelleFehler("leeres Inventar: Bestand nicht lesbar")
    stand = stand_pruefen(stand, inv) if stand is not None else {}
    namen = Counter(p["name"] for p in programme)

    def key(p):
        if p["art"] == "werkzeug-cli":
            return p["name"]
        return p["art"] + "/" + p["name"] if namen[p["name"]] > 1 else p["name"]

    keys = [key(p) for p in programme]
    res = {"routine": "neuerungen", "melden": [], "uebersprungen": [], "warnungen": [], "veraltet": [],
           "staende": {k: stand.get(k) for k in keys}, "ueber_deckel": [], "eingeschraenkt": [],
           "zaehler": {"gelesen": 0, "nach_stichwort": 0, "nach_gegencheck": 0, "vorab_verworfen": 0},
           "zaehler_arten": {p["art"]: dict(programme=0, neu=0, nicht_mehr_im_bestand=0,
                                ohne_quelle=0, nur_versionsquelle=0, nicht_abgefragt=0, veraltet=0, aktuell=0, festgelegt=0,
                               installiert_unbekannt=0, neueste_unbekannt=0) for p in programme}}
    kurznamen, unscharf = [], []
    # Je-Programm-Zeilen werden gebuendelt (eine Zeile mit Anzahl und allen Namen): sonst fressen 560 Hinweiszeilen das
    # Berichts-Budget des Starters (65 536 Zeichen, `worker_start.py`), und die Treffer werden nicht beurteilt.
    neu_namen, ohne_namen, versions_namen, protokoll_namen, ohne_bezug = [], [], [], [], []

    def text(message, hinweis=False, **extra):
        if unsicher(message):
            message = "Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen"
            hinweis, extra = False, {}
        if not any(w.get("text") == message for w in res["warnungen"]):
            w = dict(text=message, **extra)
            if hinweis:
                w["hinweis"] = True
            res["warnungen"].append(w)

    bekannte_einschr = frozenset((stand.get(EINSCHR_SCHLUESSEL) or "").split())
    gemerkte_einschr, einschr_bekannt = set(), [0]

    def einschraenkung(quelle, grund, auswirkung):
        if auswirkung == DAUER_AUSWIRKUNG:
            fp = hashlib.sha1((quelle + "\0" + grund).encode("utf-8")).hexdigest()[:12]  # noqa: S324 - Gespeicherter Fingerabdruck bekannter Einschraenkungen, keine Sicherheit
            gemerkte_einschr.add(fp)
            if fp in bekannte_einschr:          # unveraenderte Dauer-Einschraenkung: gezaehlt, nicht erneut eingetragen
                einschr_bekannt[0] += 1
                return
        _einschraenkung(res, quelle, grund, auswirkung)

    for w in inv["warnungen"]:
        message = w["text"]
        if w.get("quellenstatus") and message.startswith(("ohne Quelle: ", "nur Versionsquelle: ")):
            # Nach der Installations-Stufe verbindlich aus den Programmen zählen
            # und bündeln, nicht vorläufige Quellen-Hinweise doppelt ausgeben.
            continue
        info = message.startswith(("installiert ", "neuere Linie:", "Dienst ohne Versionsquelle:"))
        gebuendelt = re.fullmatch(r"ohne Quelle: (.+)", message)
        if gebuendelt and not unsicher(message):
            ohne_namen.append(gebuendelt[1])
            continue
        if unsicher(message):
            einschraenkung("Inventar", "Eine Inventar-Warnung enthielt ein Schlüssel-Muster, nicht übernommen",
                           "Zeile nicht abgeglichen")
        elif not info and re.search(r"nicht erreichbar|nicht lesbar|nicht gelesen|nicht ausgewertet", message):
            # Ausfall-Charakter (Fundweg, Register, Quellenaufloesung, Versionslinie): mindert die Abdeckung.
            # "ohne Quelle" und "keine maschinenlesbare ..." sind dauerhafte Eigenschaften, kein Ausfall.
            name, _, rest = message.partition(": ")
            if rest.startswith("Quellenauflösung"):
                einschraenkung(name, rest, "Neuerungen dieses Programms nicht abgeglichen")
            else:
                einschraenkung("Inventar", message, "Programme oder Fundstellen dieses Fundwegs fehlen im Abgleich")
        text(message, info)
    if "messung_sekunden" in inv:
        res["inventar_sekunden"] = inv["messung_sekunden"]
    for p in programme:
        counts = res["zaehler_arten"][p["art"]]
        counts["programme"] += 1
        if key(p) not in stand and FESTGELEGT_SCHLUESSEL + key(p) not in stand:
            counts["neu"] += 1
            neu_namen.append(p["name"])
        status = quellen_art(p)
        if status == "nur_versionsquelle":
            counts["nur_versionsquelle"] += 1
            versions_namen.append(p["name"])
        elif status == "ohne_quelle":
            counts["ohne_quelle"] += 1
            if p["name"] not in ohne_namen and not any(
                    p["name"] in w["text"] and "keine maschinenlesbare" in w["text"] for w in res["warnungen"]):
                ohne_namen.append(p["name"])
    for k in stand:
        if k.startswith(QUELLENTYP_SCHLUESSEL):
            continue  # Quellen-Metadaten sind keine zusätzlichen Programme.
        if k.startswith(FESTGELEGT_SCHLUESSEL):
            k = k.removeprefix(FESTGELEGT_SCHLUESSEL)
            if k in stand:  # Historische Doppelmarke nicht als zwei Programme zählen.
                continue
        if k not in ("__zeiger", EINSCHR_SCHLUESSEL) and not k.startswith(UNLESBAR_SCHLUESSEL) and k not in keys:
            art = k.split("/", 1)[0] if "/" in k else "unbekannt"
            counts = res["zaehler_arten"].setdefault(art, dict(programme=0, neu=0,
                nicht_mehr_im_bestand=0, ohne_quelle=0, nur_versionsquelle=0, nicht_abgefragt=0, veraltet=0, aktuell=0,
                festgelegt=0, installiert_unbekannt=0, neueste_unbekannt=0))
            counts["nicht_mehr_im_bestand"] += 1
            text("nicht mehr im Bestand: " + k, True)
    for k in keys:                      # gemerkte unlesbare Tags bleiben stehen, auch wenn die Quelle ausfaellt
        if UNLESBAR_SCHLUESSEL + k in stand:
            res["staende"][UNLESBAR_SCHLUESSEL + k] = stand[UNLESBAR_SCHLUESSEL + k]
    unlesbar_bekannt_gesamt = 0
    vorher = stand.get("__zeiger")
    if vorher in keys:
        start = keys.index(vorher) + 1
        programme = programme[start:] + programme[:start]
    res["staende"]["__zeiger"] = vorher if vorher in keys else key(programme[-1])
    if isinstance(quellen, Quellen):
        quellen.vorbereiten(programme, stand, key)
    for p in programme:
        k = key(p)
        protokoll = bool(p["quelle"] and (
            p["quelle"]["art"] == "aenderungsprotokoll"
            or (p["quelle"]["art"] == "github"
                and p["name"] in getattr(quellen, "protokoll_quellen", set()))
            or (isinstance(quellen, Quellen) and p["quelle"]["art"] == "github"
                and p.get("installiert") and _pep440(p["installiert"])
                and p["name"] not in quellen.release_quellen)))
        if p.get("installiert_art") == "sperrdatei":
            res["staende"].pop(k, None)
            if p.get("installiert") and _pep440(p["installiert"]):
                res["staende"][FESTGELEGT_SCHLUESSEL + k] = p["installiert"]
        elif protokoll:
            # Ein Fehler belegt keinen neuen Kopf: alten Commit erhalten, aber
            # historische Programmversionen nie als Commit-Merkpunkt übernehmen.
            # Das gilt auch bei noch unbestimmtem GitHub-Typ: Ausfall != Release.
            alt = stand.get(k)
            if alt is not None and _pep440(alt) and not re.fullmatch(r"[0-9a-fA-F]{40}", alt):
                alt = None
            res["staende"][k] = alt
        elif p.get("installiert") and _pep440(p["installiert"]):
            # E2.4: Installation ist unabhängig vom Erfolg des Textabrufs.
            # Vor der Schleife setzen, auch für nach Budget-Abbruch übersprungene.
            res["staende"][k] = p["installiert"]
    bestand = _bestand_e4(root)
    gebrauch = _Gebrauch(bestand)
    nicht_utf8 = set(bestand.nicht_utf8)
    erfolgreich = versucht = 0

    def nicht_abgefragt(rest, grund):
        rest = [p for p in rest if p["quelle"]]
        for p in rest:
            res["zaehler_arten"][p["art"]]["nicht_abgefragt"] += 1
        if rest:
            text("%d Programme nicht abgefragt (%s): %s" % (len(rest), grund, ", ".join(p["name"] for p in rest)))
            einschraenkung("GitHub", "Grenze erreicht (höchstens %d Abrufe je Lauf, Restgrenze unter %d)" % (
                GITHUB_ABRUFE_JE_LAUF, GITHUB_RESTGRENZE_MIN),
                "%d Programme nicht abgefragt: %s" % (len(rest), ", ".join(p["name"] for p in rest)))

    for index, p in enumerate(programme):
        name, k = p["name"], key(p)
        if not p["quelle"]:
            res["staende"]["__zeiger"] = k
            continue
        # Real source reader needs the full identity when two kinds share a name.
        if isinstance(quellen, Quellen):
            quellen.programme[name] = p
        alt = stand.get(k)
        installiert = p.get("installiert")
        installiert_lesbar = bool(installiert and _pep440(installiert))
        protokoll = p["quelle"]["art"] == "aenderungsprotokoll"
        anker = None
        kopf = None
        versucht += 1
        try:
            versionen = [] if protokoll else quellen.holen(name)
            # Gleichnamige Einträge können verschiedene Quellen haben (blender
            # als MCP und Anwendung). Nur GitHub wird dynamisch zum Protokoll;
            # die endoflife-Anwendung behält ihren Installations-Merkpunkt.
            if p["quelle"]["art"] == "github" and name in getattr(quellen, "protokoll_quellen", set()):
                protokoll = True
            offen = False
            if protokoll:
                protokoll_namen.append(name)
                # Historische Versions-Merkpunkte niemals in die Commit-Suche geben.
                if alt is not None and _pep440(alt) and not re.fullmatch(r"[0-9a-fA-F]{40}", alt):
                    alt = None
                res["staende"][k] = alt
                anker = quellen.protokoll_ab_installiert(name) if isinstance(quellen, Quellen) else None
                if anker is not None:
                    changes, kopf, hinweis = anker
                    selected = list(reversed(changes))
                    if hinweis:
                        text(hinweis, True)
                        einschraenkung(name, hinweis, "Commits zwischen Bau und Upload können fehlen")
                else:
                    grund = "Abgleich nur ab Lauf %s, nicht ab installiert: %s (kein Tag zu %s, kein Register-Datum)" % (
                        date.today().isoformat(), name, installiert if installiert else "unbekannt")
                    p["protokoll_hinweis"] = grund
                    einschraenkung(name, grund, "Abgleich nur ab Lauf, höchstens 20 Änderungen")
                    changes = quellen.protokoll(name, alt)
                    selected = changes[:PROTOKOLL_RUECKFALL] if alt is None else list(reversed(changes))[:PROTOKOLL_RUECKFALL]
                    if alt is None:
                        selected = list(reversed(selected))
                    if alt is not None and len(changes) > PROTOKOLL_RUECKFALL:
                        offen = True
                        text("%s: %d weitere Änderungen folgen im nächsten Lauf" % (name, len(changes) - PROTOKOLL_RUECKFALL),
                             True, werkzeug=name, anzahl=len(changes) - PROTOKOLL_RUECKFALL)
                        einschraenkung(name, "%d weitere Änderungen (höchstens 20 je Lauf)" % (len(changes) - PROTOKOLL_RUECKFALL),
                                       "folgt im nächsten Lauf")
                versionen = [{"version": c["id"], "zeilen": [c["betreff"]]} for c in selected]
            else:
                bekannt = frozenset((stand.get(UNLESBAR_SCHLUESSEL + k) or "").split())
                stable, uebersprungen, unlesbar_alle, bekannt_zahl = _versionen_lesen(
                    name, versionen, text, einschraenkung, bekannt, p["art"] == "bibliothek")
                unlesbar_bekannt_gesamt += bekannt_zahl
                if unlesbar_alle:
                    res["staende"][UNLESBAR_SCHLUESSEL + k] = " ".join(sorted(set(unlesbar_alle)))
                else:
                    res["staende"].pop(UNLESBAR_SCHLUESSEL + k, None)
                res["uebersprungen"].extend(uebersprungen)
                if p["quelle"]["art"] == "endoflife" and not installiert_lesbar:
                    linie = tuple(int(n) for n in p["quelle"]["linie"].split("."))
                    stable = [v for v in stable if Version(v["version"]).release[:len(linie)] == linie]
                stable.sort(key=lambda v: Version(v["version"]), reverse=True)
                if stable:
                    github_neueste = stable[0]["version"]
                    if p.get("neueste") and _pep440(p["neueste"]) and Version(github_neueste) > Version(p["neueste"]):
                        p["jenseits_kanal"] = github_neueste
                    if not p.get("neueste") and not p.get("neueste_fehler"):
                        p.update(neueste=("v" + github_neueste if p["art"] == "action" else github_neueste),
                                 neueste_quelle="GitHub Releases")
                if installiert_lesbar:
                    if p.get("neueste_fehler") or not p.get("neueste"):
                        text("%s: Kanal-neueste nicht lesbar; Abgleich-Obergrenze neueste stabile GitHub-Release" % name)
                    oben = p.get("neueste") if not p.get("neueste_fehler") else None
                    stable = [v for v in stable if _oberhalb_installiert(v["version"], p)
                              and (oben is None or Version(v["version"]) <= Version(oben))]
                    versionen = list(reversed(stable))
                    erfolgreich += 1
                else:
                    grund = "installierte Version nicht lesbar (%s)" % (p.get("installiert_fehler") or "Installation nicht belegt")
                    einschraenkung(name, grund, "Abgleich ab letzter gesehener Version, kein veraltet-Urteil")
                    versionen = None
                if not installiert_lesbar and alt is not None:
                    try:
                        altzahl = versionszahl(alt)
                    except (ValueError, TypeError):
                        text("keine lesbare Version: %s %s" % (name, alt))
                        einschraenkung(name, "keine lesbare Version: %s (gemerkter Stand)" % alt,
                                       "Stand nicht vergleichbar; Erstlauf-Regel für dieses Programm")
                        res["staende"][k] = None
                        alt = None
                if not installiert_lesbar and alt is None:
                    stable = stable[:ERSTLAUF_VERSIONEN]
                elif not installiert_lesbar:
                    stable = [v for v in stable if Version(v["version"]) > altzahl]
                    if len(stable) > VERSIONEN_PRO_LAUF:
                        res["uebersprungen"].append(dict(werkzeug=name,
                            anzahl=len(stable) - VERSIONEN_PRO_LAUF,
                            grund="aelteste Versionen ueber dem Versionsdeckel, nicht gelesen"))
                        einschraenkung(name, "%d Versionen über dem Versionsdeckel (höchstens %d je Lauf)" % (
                            len(stable) - VERSIONEN_PRO_LAUF, VERSIONEN_PRO_LAUF), "älteste Versionen nicht abgeglichen")
                        stable = stable[:VERSIONEN_PRO_LAUF]
                if not installiert_lesbar:
                    versionen = list(reversed(stable))
            erfolgreich += 1
        except GrenzeErreicht:
            nicht_abgefragt(programme[index:], "Grenze")
            if not erfolgreich and not any(p.get("neueste") for p in programme):
                raise QuelleFehler("kein Programm abgefragt (Grenze)") from None
            break
        except (QuelleFehler, OSError, KeyError, ValueError, TypeError) as exc:
            ursache = getattr(exc, "ursache", "nicht erreichbar")
            text("%s: %s" % (name, ursache))
            einschraenkung(name, ursache, "Neuerungen dieses Programms nicht abgeglichen")
            if not p.get("neueste"):
                p["neueste_fehler"] = "neueste nicht lesbar: " + ursache
            continue
        basis = None
        gelesen = bezug = muster = 0
        for v in versionen:
            treffer = []
            for nr, zeile in _eintraege(v["zeilen"]):
                if unsicher(zeile):
                    text("Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen")
                    muster += 1
                    continue
                gelesen += 1
                res["zaehler"]["gelesen"] += 1
                # E6b: auch die Werkzeug-CLIs gehen ueber den Gebrauchs-Nachweis; die Stichwort-Regel aus E1
                # (STICHWORTE) gilt nur noch im alten Zweig ohne Inventar.
                if basis is None:
                    basis = _basis(p, bestand, gebrauch)
                aus = _bezeichner_fundstellen(zeile, basis, kurznamen, unscharf)
                if not aus:
                    res["zaehler"]["vorab_verworfen"] += 1
                    continue
                bezug += 1
                res["zaehler"]["nach_gegencheck"] += 1
                treffer.append(dict(kennung="%s@%s#%d" % (k, v["version"], nr),
                    werkzeug=name, version=v["version"], zitat=entschaerfen(zeile, ZITAT_ZEICHEN), fundstellen=aus))
            res["melden"].extend(treffer[:TREFFER_PRO_VERSION])
            if len(treffer) > TREFFER_PRO_VERSION:
                res["ueber_deckel"].append(dict(werkzeug=name, version=v["version"],
                                                anzahl=len(treffer) - TREFFER_PRO_VERSION))
            # Anker-Wege setzen den Merkpunkt ausschließlich über ihren
            # Vollständigkeitsnachweis (kopf), nicht über einzelne Treffer.
            if (p.get("installiert_art") != "sperrdatei"
                    and ((protokoll and anker is None) or (not protokoll and not installiert_lesbar))):
                res["staende"][k] = v["version"]
        if kopf is not None and p.get("installiert_art") != "sperrdatei":
            res["staende"][k] = kopf
        if muster:
            einschraenkung(name, "%d Zeilen mit Schlüssel-Muster, nicht übernommen" % muster, "Zeile nicht abgeglichen")
        if not bezug and gelesen:
            ohne_bezug.append("%s (%d)" % (name, gelesen))
        if isinstance(quellen, Quellen) and name in quellen.tiefen_luecken:
            offen = True
        if not offen:
            res["staende"]["__zeiger"] = k
    if versucht and not erfolgreich and not any(p.get("installiert") or p.get("neueste") for p in programme):
        raise QuelleFehler("alle Quellen unerreichbar")
    if isinstance(quellen, Quellen):
        for p in programme:
            if p["quelle"] and p["quelle"]["art"] == "github":
                typ = ("protokoll" if p["name"] in quellen.protokoll_quellen else
                       "release" if p["name"] in quellen.release_quellen else None)
                if typ is not None:
                    res["staende"][QUELLENTYP_SCHLUESSEL + key(p)] = p["quelle"]["adresse"] + ":" + typ
        for name, page in quellen.tiefen_luecken.items():
            grund = "Tiefe nicht gelesen ab Seite %d" % page
            text(name + ": " + grund)
            einschraenkung(name, grund, "Neuerungen dieses Programms nur teilweise abgeglichen")
    _veraltet_bericht(res, programme, text, einschraenkung)
    for zeile_text, namen_liste, hinweis in (
            ("neu im Bestand: %d Programme: %s", neu_namen, True),
            ("Quelle: Änderungsprotokoll, keine Releases: %d Programme: %s", protokoll_namen, True),
            ("nur Versionsquelle: %d Programme (keine Textquelle für Neuerungen): %s", versions_namen, True),
            ("%d Programme ohne KS-Bezug in ihren Änderungen (Zahl in Klammern = gelesene Änderungen): %s",
             ohne_bezug, True),
            ("ohne Quelle: %d Programme: %s", ohne_namen, False)):
        if namen_liste:
            text(zeile_text % (len(namen_liste), ", ".join(namen_liste)), hinweis)
    res["zaehler"]["nicht_utf8"] = len(nicht_utf8)
    res["zaehler"]["kurznamen_verworfen"] = len(kurznamen)
    res["zaehler"]["nicht_unterscheidbar_verworfen"] = len(unscharf)
    res["zaehler"]["unlesbar_bekannt"] = unlesbar_bekannt_gesamt
    res["zaehler"]["einschraenkung_bekannt"] = einschr_bekannt[0]
    if gemerkte_einschr:
        res["staende"][EINSCHR_SCHLUESSEL] = " ".join(sorted(gemerkte_einschr))
    else:
        res["staende"].pop(EINSCHR_SCHLUESSEL, None)
    gebrauch.python()                   # Syntaxbaum-Lauf auch ohne Bibliothek: py_fehler/dist_fehler gehoeren zum Bestand
    res["zaehler"]["bindung_tiefe_erreicht"] = len(gebrauch.tiefe_erreicht)
    if hasattr(quellen, "abrufe"):
        # Zaehlt jeden `gh api`-Aufruf der Quellen-Klasse; die einmalige rate_limit-Probe zaehlt nicht mit.
        res["zaehler"]["github_abrufe"] = quellen.abrufe
    res["zaehler"]["docker_hub_abrufe"] = inv.get("docker_hub_abrufe", 0)
    res["zaehler"]["abbild_id_doppel"] = inv.get("abbild_id_doppel", 0)
    res["zaehler"]["abbild_label_verworfen"] = sum(p.get("abbild_label_verworfen", 0) for p in programme)
    if nicht_utf8:
        text("%d Dateien nicht als UTF-8 lesbar, übersprungen: %s" %
             (len(nicht_utf8), ", ".join(sorted(nicht_utf8))), True)
        einschraenkung("Bestand", "%d Dateien nicht als UTF-8 lesbar" % len(nicht_utf8),
                       "Fundstellen in diesen Dateien fehlen: " + ", ".join(sorted(nicht_utf8)))
    if gebrauch.py_fehler or gebrauch.dist_fehler:
        # Der Starter gibt nur `warnungen` aus: dieselben Ausfaelle stehen zusaetzlich als EINE gebuendelte Warnung.
        teile = []
        if gebrauch.py_fehler:
            teile.append("%d Python-Dateien nicht lesbar (%s)" % (len(gebrauch.py_fehler), ", ".join(gebrauch.py_fehler)))
        if gebrauch.dist_fehler:
            teile.append("Paketzuordnung der installierten Pakete nicht lesbar")
        text("Bestand unvollständig gelesen: " + "; ".join(teile))
    if gebrauch.py_fehler:
        einschraenkung("Bestand", "Python-Datei nicht lesbar (%d)" % len(gebrauch.py_fehler),
                       "Importe und Namen dieser Dateien nicht erkannt: " + ", ".join(gebrauch.py_fehler))
    if gebrauch.dist_fehler:
        einschraenkung("Python-Pakete", "Paketzuordnung der installierten Pakete nicht lesbar",
                        "Importnamen nur aus dem Paketnamen abgeleitet (`-` zu `_`)")
    if isinstance(quellen, Quellen):
        quellen._api = quellen._ursprungs_api
    return res


def main(argv=None, quellen=None, root=None, inventar=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--nur-pruefen", action="store_true", help="nur lesend (gilt immer)")
    ap.add_argument("--stand", help="JSON-Objekt aus dem letzten Bericht; fehlt = Erstlauf")
    args = ap.parse_args(argv)
    root_vorgegeben = root is not None
    root = Path(root) if root_vorgegeben else Path(__file__).resolve().parents[1]
    try:
        # Injected E1 sources keep their historical contract; the real entry path always inventories.
        if inventar is None and quellen is None:
            from programm_liste import sammeln
            from worker_tafel import werkstatt_wurzel
            from worker_werte import text_wurzel
            inventar = sammeln(root) if root_vorgegeben else sammeln(root, werkstatt=text_wurzel(werkstatt_wurzel()))
        stand = stand_pruefen(json.loads(args.stand), inventar) if args.stand is not None else None
        res = verarbeite(quellen if quellen is not None else Quellen(root, inventar=inventar),
                         stand, root, inventar=inventar)
        print(json.dumps(res, ensure_ascii=False, indent=None if args.json else 2))
        return 0
    except (QuelleFehler, WorkerFehler, ValueError, OSError, TypeError) as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
