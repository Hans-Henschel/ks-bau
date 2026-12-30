#!/usr/bin/env python3
"""link_fuer_hans.py — jeder Link, den eine Sitzung Hans nennt, oeffnet sich bei ihm mit einem Klick (RV-10, Z7, #4930).

Aufruf:
    link_fuer_hans.py <pfad|url>           genau eine Zeile Link auf stdout; Gruende/Warnungen auf stderr
    link_fuer_hans.py --eigener-port <url> Klasse (iii) ohne Pfad-Praefix-Faehigkeit: eigener https-Port
    link_fuer_hans.py --stand              Groesse und Dateizahl des Schaufensters (nur lesen)
    link_fuer_hans.py dienst start|status|stop|einrichten [--ja]
Exit: 0 Link, 2 abgelehnt (Sperrliste, Scan, Kollision, funnel, fremde Knoten), 1 Fehler.

Klassen: (i) https-Link: unveraendert · (ii) Datei: GitHub-`blob`-Link oder geprueft kopiertes Schaufenster ·
(iii) localhost-Dienst: `tailscale serve` · (iv) `file:///`: abgelehnt.
Nie: Loeschen, `tailscale serve reset`, `--https=443 off`, `funnel`. Fail-closed bei unlesbarer Tailscale-Ausgabe.
Bauplan: docs/vorhaben/bau-system/3964-rechner-verbund/BAUPLAN_SYS-RECHNERVERBUND-01.md, Abschnitt RV-10.
"""
import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
from html.parser import HTMLParser
from xml.sax.saxutils import escape

_SKRIPTE_DIR = os.path.dirname(os.path.abspath(__file__))
if _SKRIPTE_DIR not in sys.path:
    sys.path.insert(0, _SKRIPTE_DIR)
from secret_scan import scan_text
from start_hilfe import flags_verborgen, verborgen_kwargs

# --- Feste Werte: Wert · Quelle · Konsequenz ------------------------------------------------------------------
# Port des Datei-Dienstes: 47930 · Praxistest `_runtime/4930/praxis_serve.md` (Proxy auf 47930 ohne Admin belegt) ·
# ist er belegt, scheitert `dienst start` mit Meldung; der Wert aendert sich nur hier.
PORT_DATEI_DIENST = 47930
# Pfad des Datei-Dienstes im Tailnet: Bauplan RV-10 · fremd belegt = Abbruch, nichts wird geaendert.
SERVE_PFAD = "/ks-links"
# Zeitstempel-Ordner: Jahr-Monat-Tag-Stunde-Minute-Sekunde, Ortszeit · eigene Wahl (sortierbar, eindeutig je Lauf) ·
# gleicher Stempel im selben Ticket bekommt ein Zaehler-Suffix (-1, -2 ...), nie ein Ueberschreiben.
ZEIT_FORMAT = "%Y%m%d-%H%M%S"
# Anzeige "Kopie, Stand <Zeit>" · eigene Wahl · nur Anzeige.
ANZEIGE_FORMAT = "%Y-%m-%d %H:%M:%S"
# Wartezeit je tailscale-/git-Aufruf: 15 s · eigene Wahl (⚠ BAUCH; Tailscale antwortet lokal in <1 s; ein Schaden ohne
# Grenze ist nicht gemessen, nur zu erwarten: die Sitzung blockiert) · ein haengender Aufruf endet als Fehler (Exit 1).
AUFRUF_SEKUNDEN = 15
# Hoechstgroesse einer zu kopierenden Datei: 100 MB · eigene Wahl (⚠ BAUCH; Datei wird zum Scannen ganz gelesen) ·
# groessere Dateien werden nicht kopiert (Exit 2 mit Meldung); anderer Weg: Link auf Repo-Stand nach Push.
DATEI_MAX_BYTES = 100 * 1024 * 1024
# Hoechstzahl HTML-Nachbardateien je Seite: 500 · eigene Wahl (⚠ BAUCH; Schutz vor Ordner-Schleifen) · weitere
# Nachbarn werden als LUECKE gemeldet, nicht still weggelassen.
NACHBARN_MAX = 500
# Bereitschaftswartezeit des gestarteten Servers: 5 s · eigene Wahl (⚠ BAUCH; Python-Start gemessen 0,6 s,
# `_runtime/4930/bau1_messung.md`) · danach Abbruch ohne Serve-Eintrag.
SERVER_START_SEKUNDEN = 5
# Raeum-Trigger fuer das Schaufenster: 500 MB oder 1000 Dateien · Bauplan RV-10 (Park-Welle P-RV-10b) ·
# nur Anzeige in `--stand`; RV-10 loescht nichts.
TRIGGER_MB = 500
TRIGGER_DATEIEN = 1000
AUTOSTART_NAME = "KS-Links-Dienst"
# Kennungs-Datei im Schaufenster · eigene Wahl · je Dienst-Start eine Zufalls-Kennung (secrets.token_hex(16), 128 Bit);
# dieselbe Kennung steht in der Dienst-Zustandsdatei (<Schaufenster>.pid, ausserhalb des ausgelieferten Baums). Ein Server gilt
# nur als unserer, wenn er genau diese Kennung liefert UND seine PID-Befehlszeile zu uns passt (Port, bind, --directory).
# Folge: die oeffentlich lesbare Datei allein genuegt einem fremden Listener nicht.
KENNUNG_DATEI = "ks-links-kennung.txt"
KENNUNG_MUSTER = re.compile(r"^ks-links-dienst [0-9a-f]{32}\n$")


def kennung_text(token):
    return "ks-links-dienst %s\n" % token
# Vom Skript angelegte Ordnernamen im Schaufenster (Ticket-Ordner; Zeitstempel-Ordner nach ZEIT_FORMAT + Zaehler-Suffix) ·
# `dienst start` liefert nur ein Schaufenster aus, das ausschliesslich solche Ordner (plus index.html und Kennungs-Datei)
# enthaelt; alles andere = Abbruch (kein ungeprueftes Verzeichnis im Tailnet).
TICKET_MUSTER = re.compile(r"^[A-Za-z0-9_-]+$")
STEMPEL_MUSTER = re.compile(r"^\d{8}-\d{6}(-\d+)?$")
ZIEL_DATEI_DIENST = "http://127.0.0.1:%d" % PORT_DATEI_DIENST

BILD_ENDUNGEN = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico")
# Dateikoepfe echter Bilder (PNG, JPEG, GIF, WEBP/RIFF, BMP, ICO) · Format-Standards · ein Treffer fehlt = kein Bild,
# die Datei wird dann als Text/Binaer behandelt (Scan bzw. Ablehnung).
MANIFEST_DATEI = "ks-links-manifest.json"   # Wert: eigene Wahl; Folge: Schaufenster-Pruefung vergleicht den ganzen Baum damit
BMP_DIB_GROESSEN = (12, 40, 52, 56, 64, 108, 124)   # Quelle: BMP-Spezifikation (DIB-Kopfgroessen); sonst kein Bild
HTML_ENDUNGEN = (".html", ".htm")
# Sperrliste (Namen, klein geschrieben, fnmatch): Vorbild `scripts/hooks/deny_policy.json`, nicht kopiert.
# Zusaetzlich: jeder Name mit fuehrendem Punkt (.git, .env, .ssh ...).
SPERR_MUSTER = ("*.key", "*.pem", "*.pfx", "*.p12", "*.ppk", "*.kdbx", "*.jks", "*.keystore",
                "*credential*", "*password*", "secret.*", "secrets.*", "config.txt",
                "id_rsa*", "id_ed25519*", "id_ecdsa*", "id_dsa*", "*.env")
HALT2 = "einen solchen Link zu nennen hiesse, Zugangsdaten weiterzugeben (Halt 2)"


class Abbruch(Exception):
    """Ende mit Exit-Code `rc` und Text fuer stderr."""

    def __init__(self, rc, text):
        super().__init__(text)
        self.rc = rc
        self.text = text


class Abgelehnt(Exception):
    """Eine Datei darf nicht kopiert werden (Grund im Text)."""


def aufruf(args, cwd=None):
    """Duenne Aufruf-Funktion fuer tailscale und git; die Tests ersetzen sie. Rueckgabe (rc, stdout, stderr)."""
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=AUFRUF_SEKUNDEN, **verborgen_kwargs())
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", str(e)
    return r.returncode, r.stdout, r.stderr


def jetzt():
    return datetime.datetime.now()


def info(text):
    print(text, file=sys.stderr)


# ------------------------------------------------------------------------------------------ Tailscale
def tailnet_pruefen():
    """Rechnername aus `tailscale status --json` (Self.DNSName); Abbruch bei unlesbar (1), geteilten/fremden Knoten (2)."""
    rc, out, err = aufruf(["tailscale", "status", "--json"])
    if rc != 0:
        raise Abbruch(1, "tailscale status --json scheitert (%s); nichts geaendert." % (err.strip() or rc))
    try:
        d = json.loads(out)
        selbst = d["Self"]
        dns = selbst["DNSName"].rstrip(".")
        uid = selbst["UserID"]
        # `Peer` muss als Feld vorhanden sein (leere Map/null = keine Peers ist zulaessig, fehlendes Feld nicht):
        # sonst ist die Pruefung auf fremde/geteilte Knoten nicht belegt (fail-closed).
        if "Peer" not in d:
            raise ValueError("Peer fehlt")
        peers = d["Peer"]
        if peers is None:
            peers = {}
        # nur dict oder null: `[]`, `""`, `0`, `false` o. ae. sind falsch typisiert und gelten nicht als "keine Peers".
        if not dns or not isinstance(peers, dict):
            raise ValueError("leer")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Abbruch(1, "tailscale status --json ist nicht lesbar; nichts geaendert.")
    if selbst.get("ShareeNode"):
        raise Abbruch(2, "Dieser Rechner ist ein geteilter Knoten; kein Link (fail-closed).")
    for name, p in peers.items():
        if not isinstance(p, dict):
            raise Abbruch(1, "tailscale status --json ist nicht lesbar (Peer %s); nichts geaendert." % name)
        if p.get("ShareeNode") or p.get("UserID") != uid:
            raise Abbruch(2, "Das Tailnet enthaelt einen geteilten oder fremden Knoten (%s); Auslieferung "
                             "abgelehnt (fail-closed)." % (p.get("DNSName") or name))
    return dns


def _finde(obj, schluessel):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == schluessel:
                yield v
            yield from _finde(v, schluessel)
    elif isinstance(obj, list):
        for v in obj:
            yield from _finde(v, schluessel)


def _funnel_pruefen(d):
    # Quelle: Go-Typ `ipn.ServeConfig` (tailscale.com/ipn/serve.go), Feld `AllowFunnel map[HostPort]bool` mit
    # `json:",omitempty"`: fehlt das Feld, ist kein funnel aktiv. Die lokale Ausgabe (v1.104.7) zeigt es nur, wenn
    # funnel an ist (Messung der Pruefung: Felder `TCP`/`Web`); der Wert wird deshalb als Wahrheitswert gelesen.
    for wert in _finde(d, "AllowFunnel"):
        if isinstance(wert, dict) and any(wert.values()) or wert is True:
            raise Abbruch(2, "funnel ist aktiv (AllowFunnel); Auslieferung abgelehnt, nichts geaendert.")


def serve_lesen():
    """`tailscale serve status --json`; unlesbar = Abbruch 1 (nichts geaendert), aktives funnel = Abbruch 2."""
    rc, out, err = aufruf(["tailscale", "serve", "status", "--json"])
    if rc != 0:
        raise Abbruch(1, "tailscale serve status --json scheitert (%s); nichts geaendert." % (err.strip() or rc))
    try:
        d = json.loads(out)
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise Abbruch(1, "tailscale serve status --json ist nicht lesbar; nichts geaendert.")
    _funnel_pruefen(d)
    # Zusatzprobe, falls der Client sie kennt: `tailscale funnel status --json` (nicht verfuegbar = rc != 0 oder kein JSON,
    # dann gilt allein die Serve-Konfiguration).
    rc2, out2, _ = aufruf(["tailscale", "funnel", "status", "--json"])
    if rc2 == 0:
        try:
            d2 = json.loads(out2)
        except ValueError:
            d2 = None
        if isinstance(d2, dict):
            _funnel_pruefen(d2)
    return d


def _norm_proxy(p):
    return re.sub(r"/+$", "", str(p).strip().lower().replace("localhost", "127.0.0.1"))


def _handler_liste(serve, port):
    """Alle (pfad, proxy|None) der Web-Eintraege auf dem https-Port `port`."""
    for hostport, web in (serve.get("Web") or {}).items():
        if str(hostport).rsplit(":", 1)[-1] != str(port) or not isinstance(web, dict):
            continue
        for pfad, h in (web.get("Handlers") or {}).items():
            yield pfad, (h.get("Proxy") if isinstance(h, dict) else None)


def pfad_zustand(serve, pfad, ziel):
    """Port 443: 'frei' | 'eigen' (gleicher Pfad, gleiches Ziel) | 'fremd' (nur genau dieser Pfad zaehlt)."""
    for p, proxy in _handler_liste(serve, 443):
        if p == pfad:
            return "eigen" if proxy and _norm_proxy(proxy) == _norm_proxy(ziel) else "fremd"
    return "frei"


def port_zustand(serve, port, ziel):
    """Eigener https-Port: 'frei' | 'eigen' | 'fremd' (genau dieser Port mit anderem Ziel)."""
    handler = list(_handler_liste(serve, port))
    tcp_belegt = str(port) in (serve.get("TCP") or {})
    if not handler:
        return "fremd" if tcp_belegt else "frei"
    ok = all(p == "/" and proxy and _norm_proxy(proxy) == _norm_proxy(ziel) for p, proxy in handler)
    return "eigen" if ok else "fremd"


# ---------------------------------------------------------------------------------------------- Dateien
def quellbereich_ok(real, bereich):
    """True, wenn der aufgeloeste Pfad `real` im aufgeloesten Quellbereich `bereich` liegt (Symlink-/..-Schutz)."""
    try:
        r, b = os.path.normcase(real), os.path.normcase(bereich)
        return os.path.commonpath([r, b]) == b
    except ValueError:
        return False


def sperrliste_treffer(teile):
    for t in teile:
        n = t.lower()
        if n in ("", ".", ".."):
            continue
        if n.startswith("."):
            return t
        if any(fnmatch.fnmatch(n, m) for m in SPERR_MUSTER):
            return t
    return None


def pdf_text(pfad):
    """Text aller Seiten (pypdf). Jede Ausnahme gilt dem Aufrufer als gescheiterte Extraktion (fail-closed)."""
    from pypdf import PdfReader
    leser = PdfReader(pfad)
    if leser.is_encrypted:
        raise RuntimeError("PDF ist verschluesselt")
    return "\n".join((s.extract_text() or "") for s in leser.pages)


def _ist_bild(d):
    """Genaue Magie je Format: PNG, JPEG, GIF87a/89a, WEBP (RIFF....WEBP), ICO, BMP (BM + plausibler Kopf)."""
    if d.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a", b"\x00\x00\x01\x00")):
        return True
    if d[:4] == b"RIFF" and d[8:12] == b"WEBP":
        return True
    if d[:2] == b"BM" and len(d) >= 26:
        dib = int.from_bytes(d[14:18], "little")
        start = int.from_bytes(d[10:14], "little")
        return dib in BMP_DIB_GROESSEN and 14 + dib <= start <= len(d)
    return False


def _als_text(daten):
    """Text nur, wenn strikt UTF-8, UTF-16 mit BOM, oder CP1252 ohne Steuerzeichen (ausser Tab/LF/CR/FF); sonst None (Binaer)."""
    bom16 = daten.startswith((b"\xff\xfe", b"\xfe\xff"))
    if b"\x00" in daten and not bom16:
        return None
    text = None
    for kodierung in (("utf-8",) + (("utf-16",) if bom16 else ("cp1252",))):
        try:
            text = daten.decode(kodierung)
            break
        except UnicodeDecodeError:
            if kodierung == "utf-16":
                return None
    if text is None:
        return None
    # Steuerzeichen (ausser Tab/LF/CR/FF) in JEDEM Text-Zweig = Binaerdatei (auch gueltiges UTF-8 wie 01 02 03).
    if any((ord(c) < 32 and c not in "\t\n\r\f") or ord(c) == 127 for c in text):
        return None
    return text


def pruefe_datei(pfad, teile):
    """Sperrliste, Typ und Inhalts-Scan. Rueckgabe (bytes, art, text|None) oder Abgelehnt."""
    t = sperrliste_treffer(teile)
    if t:
        raise Abgelehnt("Name steht auf der Sperrliste (%s)" % t)
    if os.path.getsize(pfad) > DATEI_MAX_BYTES:
        raise Abgelehnt("Datei ist groesser als %d MB" % (DATEI_MAX_BYTES // (1024 * 1024)))
    with open(pfad, "rb") as f:
        daten = f.read()
    endung = os.path.splitext(pfad)[1].lower()
    # Bild nur, wenn der Dateikopf zum Bildtyp passt; sonst Text-Scan bzw. Binaer-Sperre (WAVE unter `.png` = Binaerdatei).
    if endung in BILD_ENDUNGEN and _ist_bild(daten):
        # Ein Bildkopf allein umgeht den Scan nicht: die Bytes laufen als latin-1-Text durch scan_text() (angehaengte Zugangsdaten).
        funde = scan_text(daten.decode("latin-1"), os.path.basename(pfad), immer_fenster=True)
        if funde:
            namen = sorted({f[2] for f in funde})
            raise Abgelehnt("Geheimnis-Muster in den Bytes des Bildes (%s, erste Zeile %d)" % (
                ", ".join(namen), min(f[1] for f in funde)))
        return daten, "bild", None
    if endung == ".pdf":
        try:
            text = pdf_text(pfad)
        except Exception as e:  # jede Ursache: nicht scanbar = nicht kopieren
            raise Abgelehnt("PDF-Text nicht auslesbar, nicht scanbar (%s)" % (str(e) or type(e).__name__))
        art = "pdf"
    else:
        text = _als_text(daten)
        if text is None:
            raise Abgelehnt("Binaerdatei (ausser Bild und PDF) ist nicht scanbar")
        art = "text"
    funde = scan_text(text, os.path.basename(pfad), immer_fenster=True)
    if funde:
        namen = sorted({f[2] for f in funde})
        raise Abgelehnt("Geheimnis-Muster im Inhalt (%s, erste Zeile %d)" % (", ".join(namen), min(f[1] for f in funde)))
    return daten, art, text


class _Verweise(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = []

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k in ("src", "href", "poster") and v and v.strip():
                self.refs.append(v.strip())


def _nachbar_aufloesen(ref, aktuell_dir, wurzel):
    """Rueckgabe None (kein Nachbar, z. B. Web-Link), ('luecke', Grund) oder ('datei', abspfad)."""
    if ref.startswith("#"):
        return None
    m = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*):", ref)
    if m:
        schema = m.group(1).lower()
        if len(schema) == 1 or schema == "file":
            return ("luecke", "absoluter oder file:-Pfad wird nicht mitgeliefert")
        return None   # http(s), mailto, data, javascript ...: kein lokaler Nachbar
    if ref.startswith("//"):
        return None
    if ref.startswith("/") or ref.startswith("\\"):
        return ("luecke", "absoluter Pfad wird nicht mitgeliefert")
    sauber = urllib.parse.unquote(re.split(r"[?#]", ref, 1)[0]).replace("\\", "/")
    if not sauber:
        return None
    ziel = os.path.normpath(os.path.join(aktuell_dir, sauber))
    if not quellbereich_ok(os.path.realpath(ziel), os.path.realpath(wurzel)):
        return ("luecke", "liegt ausserhalb des Quell-Ordners")
    if os.path.isdir(ziel):
        return ("luecke", "ist ein Ordner")
    if not os.path.isfile(ziel):
        return ("luecke", "fehlt")
    return ("datei", ziel)


def plane_kopie(real, abspfad, teile_rel):
    """Prueft die Datei (und bei HTML ihre Nachbarn). Rueckgabe (plan {rel: bytes}, hinweise, luecken, name)."""
    daten, art, text = pruefe_datei(abspfad, teile_rel)
    name = os.path.basename(abspfad)
    plan = {name: daten}
    hinweise, luecken = [], []
    if art == "bild":
        hinweise.append("Hinweis: Bild-Inhalt wird nur als Bytes nach Geheimnis-Mustern gescannt; ein nur im Bildinhalt "
                        "sichtbares Geheimnis wird nicht erkannt (Grenze; Auslieferung nur im eigenen Tailnet).")
    if art == "pdf":
        hinweise.append("Hinweis: PDF-Text wurde gescannt; Bilder im PDF nicht.")
    if os.path.splitext(name)[1].lower() in HTML_ENDUNGEN:
        wurzel = os.path.dirname(abspfad)
        warte = [(abspfad, text)]
        gesehen = {os.path.normcase(name)}   # Dedupe nur nach Zielname: je Verweisname eine eigene Kopie
        while warte:
            aktuell, atext = warte.pop(0)
            leser = _Verweise()
            leser.feed(atext or "")
            for ref in leser.refs:
                erg = _nachbar_aufloesen(ref, os.path.dirname(aktuell), wurzel)
                if erg is None:
                    continue
                if erg[0] == "luecke":
                    luecken.append("LÜCKE: %s (%s)" % (ref, erg[1]))
                    continue
                ziel = erg[1]
                rel = os.path.relpath(ziel, wurzel).replace(os.sep, "/")
                schluessel = os.path.normcase(rel)
                if schluessel in gesehen:
                    continue
                gesehen.add(schluessel)
                if len(plan) - 1 >= NACHBARN_MAX:
                    luecken.append("LÜCKE: %s (Obergrenze %d Nachbardateien erreicht)" % (ref, NACHBARN_MAX))
                    continue
                # Sperrliste auf den genannten Namen UND das aufgeloeste Ziel (Symlink mit harmlosem Namen auf Gesperrtes).
                real_rel = os.path.relpath(os.path.realpath(ziel), os.path.realpath(wurzel)).replace(os.sep, "/")
                try:
                    nd, nart, ntext = pruefe_datei(ziel, rel.split("/") + real_rel.split("/"))
                except Abgelehnt as e:
                    luecken.append("LÜCKE: %s (%s)" % (ref, e))
                    continue
                plan[rel] = nd
                if os.path.splitext(ziel)[1].lower() in HTML_ENDUNGEN:
                    warte.append((ziel, ntext))
    return plan, hinweise, luecken, name


def _blob_link(real, toplevel):
    """GitHub-blob-Link, wenn die Datei versioniert, unveraendert und ihr Stand auf dem Server ist; sonst None."""
    if not toplevel:
        return None
    rel = os.path.relpath(real, os.path.realpath(toplevel)).replace(os.sep, "/")
    if rel.startswith("..") or any(t.lower() in ("_runtime", "tmp", "temp") for t in rel.split("/")):
        return None
    # HTML: GitHub zeigt unter /blob/ den Quelltext, nicht die Seite -> immer Kopie (Bilder zeigt GitHub an: blob bleibt).
    if os.path.splitext(rel)[1].lower() in HTML_ENDUNGEN:
        return None
    if aufruf(["git", "ls-files", "--error-unmatch", "--", rel], cwd=toplevel)[0] != 0:
        return None
    rc, out, _ = aufruf(["git", "--no-optional-locks", "status", "--porcelain", "--", rel], cwd=toplevel)
    if rc != 0 or out.strip():
        return None
    rc, sha, _ = aufruf(["git", "rev-parse", "HEAD"], cwd=toplevel)
    sha = sha.strip()
    if rc != 0 or not re.fullmatch(r"[0-9a-f]{40}", sha):
        return None
    rc, zweige, _ = aufruf(["git", "branch", "-r", "--contains", sha], cwd=toplevel)
    # Nur `origin/...` zaehlt als Push-Nachweis (der Link zeigt auf origin); der Alias `origin/HEAD -> ...` nicht.
    if rc != 0 or not any(z.strip().startswith("origin/") and "->" not in z for z in zweige.splitlines()):
        return None
    rc, url, _ = aufruf(["git", "remote", "get-url", "origin"], cwd=toplevel)
    m = re.match(r"^(?:https://(?:[^@/]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)"
                 r"([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url.strip())
    if rc != 0 or not m:
        return None
    return "https://github.com/%s/%s/blob/%s/%s" % (m.group(1), m.group(2), sha, urllib.parse.quote(rel, safe="/"))


def schaufenster_ort(args):
    if args.schaufenster:
        return os.path.abspath(args.schaufenster)
    import wurzeln  # erst hier: das Laden fragt git
    return os.path.join(wurzeln.systemorte().arbeitsordner_dach, "_schaufenster")


def _index_anlegen(ordner):
    """Leere index.html, damit `http.server` kein Verzeichnis-Listing zeigt (Listing nicht abschaltbar)."""
    ziel = os.path.join(ordner, "index.html")
    if not os.path.exists(ziel):
        with open(ziel, "w", encoding="utf-8"):
            pass


def _ticket(args):
    if args.ticket:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", args.ticket):
            raise Abbruch(1, "Ticket-Angabe ungueltig: %r" % args.ticket)
        return args.ticket
    rc, out, _ = aufruf(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=os.getcwd())
    m = re.match(r"ticket/(\d+)", out.strip()) if rc == 0 else None
    return m.group(1) if m else "ohne-ticket"


def datei_link(args, roh):
    teile_roh = re.split(r"[\\/]", roh)
    if ".." in teile_roh:
        raise Abbruch(2, "Pfad mit '..' wird abgelehnt: %s" % roh)
    abspfad = os.path.abspath(roh)
    if not os.path.isfile(abspfad):
        raise Abbruch(1, "Datei nicht gefunden: %s" % roh)
    real = os.path.realpath(abspfad)
    rc, out, _ = aufruf(["git", "rev-parse", "--show-toplevel"], cwd=os.path.dirname(abspfad))
    toplevel = out.strip() if rc == 0 and out.strip() else None
    bereich = os.path.realpath(toplevel) if toplevel else os.path.realpath(os.path.dirname(abspfad))
    if not quellbereich_ok(real, bereich):
        raise Abbruch(2, "Pfad fuehrt (z. B. ueber einen Symlink) aus dem Quellbereich hinaus: %s" % roh)
    # Sperrliste vor jedem Link (auch dem blob-Link): Namen des aufgeloesten Ziels UND des angegebenen Pfads
    # (Symlink mit gesperrtem Namen); ausserhalb eines Repos zaehlt der ganze Pfad (z. B. Ordner `.ssh`).
    teile = os.path.relpath(real, bereich).replace(os.sep, "/").split("/")
    namen = list(teile) + [os.path.basename(abspfad)]
    if toplevel:
        try:
            namen += os.path.relpath(abspfad, os.path.abspath(toplevel)).replace(os.sep, "/").split("/")
        except ValueError:   # anderes Laufwerk: dann gilt der ganze Pfad
            namen += [t for t in re.split(r"[\\/]", abspfad) if t]
    else:
        namen += [t for t in re.split(r"[\\/]", real) if t] + [t for t in re.split(r"[\\/]", abspfad) if t]
    treffer = sperrliste_treffer(namen)
    if treffer:
        raise Abbruch(2, "Name steht auf der Sperrliste (%s). Keine Kopie, kein Link: %s." % (treffer, HALT2))
    blob = _blob_link(real, toplevel)
    if blob:
        # Auch der blob-Link geht erst nach dem Inhalts-Scan hinaus (Sperrliste + scan_text); die Datei liegt dann aber
        # schon auf GitHub: die Meldung sagt das.
        try:
            pruefe_datei(real, teile)
        except Abgelehnt as e:
            raise Abbruch(2, "%s. Kein Link: %s. Die Datei ist versioniert und liegt schon auf GitHub - dort "
                             "pruefen und bereinigen." % (e, HALT2))
        return blob
    try:
        plan, hinweise, luecken, name = plane_kopie(real, abspfad, teile)
    except Abgelehnt as e:
        raise Abbruch(2, "%s. Keine Kopie, kein Link: %s." % (e, HALT2))
    # Zuerst nur lesen und pruefen (Tailnet, Kollision, Fremd-Port); erst danach wird irgendetwas angelegt.
    schau = schaufenster_ort(args)
    dns, zustand, lauscht = _dienst_vorab(schau)
    ticket = _ticket(args)
    zeit = jetzt()
    schaufenster_bereit(schau)
    basis = os.path.join(schau, ticket)
    os.makedirs(basis, exist_ok=True)
    stempel, zaehler = zeit.strftime(ZEIT_FORMAT), 0
    while True:
        stempel_n = stempel if zaehler == 0 else "%s-%d" % (stempel, zaehler)
        ordner = os.path.join(basis, stempel_n)
        try:
            os.mkdir(ordner)
            break
        except FileExistsError:
            zaehler += 1
    # Kopien entstehen zuerst in einer Zwischenablage ausserhalb des Baums; erst unter der Manifest-Sperre wandern sie
    # nach dem Manifest-Eintrag in den Baum (nie eine ausgelieferte Datei ohne Eintrag).
    os.makedirs(staging_wurzel(schau), exist_ok=True)
    stg = tempfile.mkdtemp(prefix="k", dir=staging_wurzel(schau))
    hilfe = tempfile.mkdtemp(prefix="h", dir=staging_wurzel(schau))   # eigene Hilfsdateien: nie im Nutzdatei-Baum `stg`
    try:
        quellen = {}
        ordnerliste = {""}
        for rel, daten in plan.items():
            ziel = os.path.join(stg, *rel.split("/"))
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            with open(ziel, "wb") as f:
                f.write(daten)
            teile_r = rel.split("/")[:-1]
            for i in range(1, len(teile_r) + 1):
                ordnerliste.add("/".join(teile_r[:i]))
            quellen["%s/%s" % (os.path.relpath(ordner, schau).replace(os.sep, "/"), rel)] = ziel
        ordner_rel = os.path.relpath(ordner, schau).replace(os.sep, "/")
        for o in sorted(ordnerliste):
            idx = os.path.join(stg, *(o.split("/") if o else []), "index.html")
            os.makedirs(os.path.dirname(idx), exist_ok=True)
            if not os.path.exists(idx):
                open(idx, "w", encoding="utf-8").close()
            quellen["/".join(x for x in (ordner_rel, o, "index.html") if x)] = idx
        if not os.path.exists(os.path.join(basis, "index.html")):
            bs = os.path.join(hilfe, "basis_index.html")
            open(bs, "w", encoding="utf-8").close()
            quellen["%s/index.html" % os.path.relpath(basis, schau).replace(os.sep, "/")] = bs
        manifest_eintragen(schau, sorted(quellen), quellen)
    finally:
        shutil.rmtree(stg, ignore_errors=True)
        shutil.rmtree(hilfe, ignore_errors=True)
    info("Kopie, Stand %s (nicht die lebende Datei); Quelle: %s" % (zeit.strftime(ANZEIGE_FORMAT), real))
    for h in hinweise:
        info(h)
    for lk in luecken:
        info(lk)
    # Ein Link ohne laufenden Dienst waere tot: der Dienst wird hier gestartet; scheitert das, gibt es keinen Link (Exit 1).
    try:
        _dienst_hochfahren(schau, zustand, lauscht)
    except Abbruch as e:
        raise Abbruch(e.rc, "%s Die gepruefte Kopie liegt in %s, aber es gibt keinen Link." % (e.text, ordner))
    # Vor der Ausgabe erneut der ganze Baum gegen das Manifest (der laufende Server liefert zur Laufzeit ungeprueft aus;
    # ins Schaufenster schreibt nur dieses Skript). Fund: Dienst stoppen, Abbruch, Meldung.
    sperre = _sperre_nehmen(schau)
    try:
        _schaufenster_pruefen(schau)
    except Abbruch as e:
        try:
            _dienst_stoppen(schau)   # die Sperre wird schon gehalten
        except Abbruch as e2:
            info("Dienst konnte nicht gestoppt werden: %s" % e2.text)
        raise Abbruch(e.rc, "%s Dienst gestoppt, kein Link." % e.text)
    finally:
        os.remove(sperre)
    teile_link = [urllib.parse.quote(t, safe="") for t in (ticket, stempel_n, *name.split("/"))]
    return "https://%s%s/%s" % (dns, SERVE_PFAD, "/".join(teile_link))


# ---------------------------------------------------------------------------- Klassen (i), (iii), (iv)
def klassifiziere(ziel):
    z = ziel.strip()
    if z.lower().startswith("file:"):
        return "iv"
    if re.match(r"(?i)^https?://(localhost|127\.0\.0\.1|\[::1\])(:|/|\?|#|$)", z):
        return "iii"
    if re.match(r"(?i)^(localhost|127\.0\.0\.1|\[::1\]):\d+([/?#]|$)", z):   # ohne Schema, mit Port: lokaler Dienst
        return "iii"
    if re.match(r"(?i)^https?://", z):
        return "i"
    return "ii"


def dienst_link(args, ziel):
    ziel = ziel.strip()
    if not re.match(r"(?i)^https?://", ziel):
        ziel = "http://" + ziel
    sp = urllib.parse.urlsplit(ziel)
    try:
        port = sp.port
    except ValueError:
        port = None
    if sp.scheme.lower() != "http" or not port or not 1 <= port <= 65535:
        raise Abbruch(1, "Lokaler Dienst: erwartet http://localhost:<port>/... mit Port, bekam: %s" % ziel)
    dns = tailnet_pruefen()
    serve = serve_lesen()
    ziel_url = "http://127.0.0.1:%d" % port
    rest = urllib.parse.urlunsplit(("", "", sp.path or "/", sp.query, sp.fragment))
    if args.eigener_port:
        zustand = port_zustand(serve, port, ziel_url)
        kennung = "https-Port %d" % port
        befehl = ["tailscale", "serve", "--bg", "--https=%d" % port, ziel_url]
        link = "https://%s:%d%s" % (dns, port, rest)
    else:
        zustand = pfad_zustand(serve, "/p%d" % port, ziel_url)
        kennung = "Pfad /p%d" % port
        befehl = ["tailscale", "serve", "--bg", "--set-path", "/p%d" % port, ziel_url]
        link = "https://%s/p%d%s" % (dns, port, rest)
    if zustand == "fremd":
        raise Abbruch(2, "%s ist im Tailnet mit fremdem Ziel belegt; nichts geaendert." % kennung)
    if zustand == "frei":
        rc, _, err = aufruf(befehl)
        if rc != 0:
            raise Abbruch(1, "tailscale serve scheitert (%s): %s" % (rc, err.strip()))
    return link


# ---------------------------------------------------------------------------------------------- Dienst
def _port_lauscht(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def _eigener_server(port, schau):
    """True, wenn auf `port` unser Datei-Server laeuft: liefert genau die Kennung der Zustandsdatei (Schleife, kein Netz)
    UND die gespeicherte PID gehoert per Befehlszeile zu unserem Server mit diesem Schaufenster."""
    import urllib.request
    pid, kennung = _zustand_lesen(schau)
    if not kennung or not isinstance(pid, int) or pid <= 0:
        return False
    soll = kennung_text(kennung)
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/%s" % (port, KENNUNG_DATEI), timeout=2) as r:  # noqa: S310 - Fester Loopback-Host und feste Kennungsdatei
            if r.read(len(soll) + 8).decode("utf-8", "replace").strip() != soll.strip():
                return False
    except (OSError, ValueError):
        return False
    return _ist_unser_server(_prozess_befehlszeile(pid) or [], schau)


def _pid_datei(schau):
    return schau.rstrip("\\/") + ".pid"


def _zustand_lesen(schau):
    """(pid, kennung) aus der Dienst-Zustandsdatei; fehlt oder kaputt = (None, None)."""
    try:
        with open(_pid_datei(schau), encoding="utf-8") as f:
            d = json.load(f)
        kennung = d.get("kennung")
        return d.get("pid"), kennung if isinstance(kennung, str) and re.fullmatch(r"[0-9a-f]{32}", kennung) else None
    except (OSError, ValueError, AttributeError):
        return None, None


def _zustand_schreiben(schau, pid, kennung):
    ziel = _pid_datei(schau)
    tmp = ziel + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        json.dump({"pid": pid, "kennung": kennung}, f)
    os.replace(tmp, ziel)   # atomar: nie eine halb geschriebene Zustandsdatei


def _kennung_schreiben(schau, token):
    with open(os.path.join(schau, KENNUNG_DATEI), "w", encoding="utf-8", newline="") as f:
        f.write(kennung_text(token))


def _sha(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _manifest_lesen(schau):
    try:
        with open(os.path.join(schau, MANIFEST_DATEI), encoding="utf-8") as f:
            d = json.load(f)
        return d["dateien"] if isinstance(d["dateien"], dict) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


# Sperrdatei neben dem Manifest · gegenseitiger Ausschluss fuer Lesen-Aendern-Schreiben (parallele Sitzungen).
# Wartestufe 0,05 s (eigene Wahl; Folge: kurze Wartezeit, kein Dauerpolling) mit Lebenszeichen auf stderr alle 5 s;
# keine Stoppuhr: ein Wartender gibt nur auf, wenn die Sperre verwaist ist (aelter als SPERRE_VERWAIST_SEKUNDEN).
SPERR_DATEI = MANIFEST_DATEI + ".lock"
SPERRE_SCHRITT_SEKUNDEN = 0.05
SPERRE_LEBENSZEICHEN_SEKUNDEN = 5
# Verwaist = Sperre aelter als 120 s · Quelle: eigene Wahl (Eintragen dauert Sekunden: ein Lesen je Datei) ·
# Folge: Abbruch Exit 1 mit Meldung; die fremde Sperre wird NICHT still geloescht (Hans/Router entscheidet).
SPERRE_VERWAIST_SEKUNDEN = 120


def sperr_pfad(schau):
    """Die Sperrdatei liegt NEBEN dem Schaufenster, nicht darin: sie ist so nie ein Fremdeintrag im ausgelieferten Baum."""
    return schau.rstrip("\\/") + "." + SPERR_DATEI


def staging_wurzel(schau):
    """Zwischenablage fuer Kopien vor dem Manifest-Eintrag: neben dem Schaufenster, nie im ausgelieferten Baum."""
    return schau.rstrip("\\/") + "_staging"


def _sperre_nehmen(schau):
    """Legt die Sperrdatei exklusiv an (O_CREAT|O_EXCL); wartet in kleinen Schritten, meldet Lebenszeichen."""
    pfad = sperr_pfad(schau)
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    letzte_meldung = time.monotonic()
    while True:
        try:
            fd = os.open(pfad, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                alter = time.time() - os.path.getmtime(pfad)
            except OSError:
                continue   # Sperre eben freigegeben: sofort neu versuchen
            if alter > SPERRE_VERWAIST_SEKUNDEN:
                raise Abbruch(1, "verwaiste Sperre %s (aelter als %d s) - nicht geloescht; "
                                 "Sperrdatei pruefen und von Hand entfernen" % (pfad, SPERRE_VERWAIST_SEKUNDEN))
            if time.monotonic() - letzte_meldung >= SPERRE_LEBENSZEICHEN_SEKUNDEN:
                print("warte auf Manifest-Sperre (andere Sitzung schreibt) ...", file=sys.stderr)
                letzte_meldung = time.monotonic()
            time.sleep(SPERRE_SCHRITT_SEKUNDEN)
            continue
        os.close(fd)
        return pfad


def manifest_eintragen(schau, rels, quellen=None, gesperrt=False):
    """Traegt jede vom Skript angelegte Datei (relativer Pfad, Groesse, SHA-256) ins Manifest ein.

    `quellen` {rel: Staging-Pfad}: diese Dateien liegen noch ausserhalb des Baums; sie werden unter der Sperre
    zuerst ins Manifest eingetragen und danach per os.replace in den Baum verschoben.

    Lesen-Aendern-Schreiben laeuft unter Sperrdatei; Schreiben atomar (temporaere Datei + os.replace).
    `gesperrt=True`: der Aufrufer haelt die Sperre schon (sie ist nicht wiedereintrittsfaehig).
    Kosten: ein Lesen je Datei."""
    sperre = None if gesperrt else _sperre_nehmen(schau)
    try:
        d = _manifest_lesen(schau) or {}
        quellen = quellen or {}
        for rel in rels:
            pfad = quellen.get(rel) or os.path.join(schau, *rel.split("/"))
            d[rel] = {"groesse": os.path.getsize(pfad), "sha256": _sha(pfad)}
        ziel = os.path.join(schau, MANIFEST_DATEI)
        # Temp-Datei neben der Sperrdatei (gleicher Ordner, gleiches Laufwerk), nie im ausgelieferten Baum.
        tmp = sperr_pfad(schau) + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            json.dump({"dateien": d}, f, indent=1, sort_keys=True)
        os.replace(tmp, ziel)
        for rel, quelle in quellen.items():
            dest = os.path.join(schau, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.replace(quelle, dest)
    finally:
        if sperre:
            os.remove(sperre)   # nur die eigene Sperre


def _ist_verweis(p):
    """Symlink oder (Windows) Junction: zaehlt als fremd."""
    return os.path.islink(p) or bool(getattr(os.path, "isjunction", lambda _: False)(p))


def _schaufenster_pruefen(schau):
    """True = vorhanden und unversehrt als unseres erkannt; False = fehlt oder leer; sonst Abbruch 2 (nichts geaendert).

    Der ganze Baum wird gegen das Manifest verglichen: jede Datei muss eingetragen sein (Groesse + SHA-256),
    kein Symlink/Junction, Ebene 1 = Ticket-Ordner, Ebene 2 = Zeitstempel-Ordner."""
    # Das Schaufenster selbst und sein Elternordner (Worktree-Dach) duerfen kein Symlink/keine Junction sein.
    dach = os.path.dirname(schau.rstrip("\\/"))
    for p in (schau, dach):
        if os.path.lexists(p) and _ist_verweis(p):
            raise Abbruch(2, "Schaufenster %s liegt hinter einem Symlink/einer Junction (%s); nichts ausgeliefert, nichts "
                             "angelegt." % (schau, p))
    if not os.path.exists(schau):
        return False
    if not os.path.isdir(schau):
        raise Abbruch(2, "Schaufenster %s ist kein Ordner; nichts angelegt." % schau)
    if not os.listdir(schau):
        return False

    def fremd(was):
        return Abbruch(2, "Schaufenster %s ist nicht von diesem Skript angelegt (%s); nichts ausgeliefert, nichts "
                          "angelegt." % (schau, was))
    for meta in (KENNUNG_DATEI, MANIFEST_DATEI):
        if _ist_verweis(os.path.join(schau, meta)):
            raise fremd("%s ist ein Symlink/Junction" % meta)
    try:
        with open(os.path.join(schau, KENNUNG_DATEI), encoding="utf-8") as f:
            ok = bool(KENNUNG_MUSTER.match(f.read()))
    except OSError:
        ok = False
    if not ok:
        raise fremd("Kennungs-Datei fehlt")
    manifest = _manifest_lesen(schau)
    if manifest is None:
        raise fremd("Manifest fehlt oder ist unlesbar")
    for wurzel, ordner, namen in os.walk(schau):
        tiefe = 0 if os.path.normcase(wurzel) == os.path.normcase(schau) else \
            len(os.path.relpath(wurzel, schau).replace(os.sep, "/").split("/"))
        for n in ordner:
            p = os.path.join(wurzel, n)
            muster = {0: TICKET_MUSTER, 1: STEMPEL_MUSTER}.get(tiefe)
            if _ist_verweis(p) or (muster and not muster.match(n)):
                raise fremd("fremder Eintrag %s" % os.path.relpath(p, schau).replace(os.sep, "/"))
        for n in namen:
            p = os.path.join(wurzel, n)
            rel = os.path.relpath(p, schau).replace(os.sep, "/")
            if rel in (KENNUNG_DATEI, MANIFEST_DATEI) and tiefe == 0:
                continue
            e = manifest.get(rel)
            if _ist_verweis(p) or not isinstance(e, dict):
                raise fremd("fremder Eintrag %s" % rel)
            if os.path.getsize(p) != e.get("groesse") or _sha(p) != e.get("sha256"):
                raise fremd("veraenderter Eintrag %s" % rel)
    return True


def schaufenster_bereit(schau):
    """Prueft ein vorhandenes Schaufenster und legt es (mit Kennungs-Datei, Manifest und leerer index.html) an, falls noetig."""
    # Pruefung, Platzhalter-Kennung, index.html und Manifest laufen unter derselben Sperre wie Manifest und Server-Start.
    sperre = _sperre_nehmen(schau)
    try:
        vorhanden = _schaufenster_pruefen(schau)
        os.makedirs(schau, exist_ok=True)
        if not vorhanden:
            _kennung_schreiben(schau, secrets.token_hex(16))   # Platzhalter; der Server-Start setzt die Kennung des Laufs
        _index_anlegen(schau)
        manifest_eintragen(schau, ["index.html"], gesperrt=True)
    finally:
        os.remove(sperre)


def _dienst_vorab(schau):
    """Nur lesen: Tailnet, Serve-Pfad, Dienstport. Rueckgabe (dns, zustand, lauscht); legt nichts an."""
    dns = tailnet_pruefen()
    serve = serve_lesen()
    zustand = pfad_zustand(serve, SERVE_PFAD, ZIEL_DATEI_DIENST)
    if zustand == "fremd":
        raise Abbruch(2, "%s ist im Tailnet mit fremdem Ziel belegt; nichts angelegt, nichts geaendert." % SERVE_PFAD)
    lauscht = _port_lauscht(PORT_DATEI_DIENST)
    if lauscht and not _eigener_server(PORT_DATEI_DIENST, schau):
        raise Abbruch(2, "Port %d ist von einem fremden Prozess belegt (kein Datei-Dienst von uns); nichts angelegt, "
                         "nichts freigegeben." % PORT_DATEI_DIENST)
    return dns, zustand, lauscht


def _server_starten(schau):
    """Startet `python -m http.server` losgeloest auf 127.0.0.1 und wartet auf den Port (Abbruch 1 sonst)."""
    token = secrets.token_hex(16)
    # Der ganze Start laeuft unter derselben Sperre wie das Manifest (Kennungs-, Zustandsdatei und Port-Eigentum).
    sperre = _sperre_nehmen(schau)
    try:
        if _port_lauscht(PORT_DATEI_DIENST):   # erneute Portpruefung unter der Sperre: ein anderer Start war schneller
            if _eigener_server(PORT_DATEI_DIENST, schau):
                return
            raise Abbruch(2, "Port %d ist von einem fremden Prozess belegt (kein Datei-Dienst von uns); nichts "
                             "gestartet." % PORT_DATEI_DIENST)
        if os.path.isdir(schau):
            _kennung_schreiben(schau, token)
        # cwd ist das Dach des Schaufensters (dauerhaft), nicht das Schaufenster selbst und nicht der
        # Ticket-Ordner des Aufrufers: Windows sperrt das Loeschen eines Arbeitsordners (#5245).
        p = subprocess.Popen(
            [sys.executable, "-m", "http.server", str(PORT_DATEI_DIENST), "--bind", "127.0.0.1", "--directory", schau],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            cwd=os.path.dirname(os.path.abspath(schau)),
            creationflags=flags_verborgen(subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0,
            start_new_session=(os.name != "nt"))
        _zustand_schreiben(schau, p.pid, token)
        ende = time.monotonic() + SERVER_START_SEKUNDEN
        # Bereit erst, wenn der antwortende Server die eben geschriebene Kennung liefert UND die gespeicherte PID zu ihm
        # gehoert (nicht schon, wenn irgendein Prozess den Port belegt).
        while not (_port_lauscht(PORT_DATEI_DIENST) and _eigener_server(PORT_DATEI_DIENST, schau)):
            if time.monotonic() > ende:
                raise Abbruch(1, "Datei-Server lauscht nach %d s nicht auf Port %d oder liefert die Kennung nicht; kein "
                                 "Serve-Eintrag angelegt." % (SERVER_START_SEKUNDEN, PORT_DATEI_DIENST))
            time.sleep(0.2)
    finally:
        os.remove(sperre)


def _dienst_hochfahren(schau, zustand, lauscht):
    """Server starten, falls er nicht laeuft; Serve-Eintrag /ks-links anlegen, falls er fehlt."""
    if not lauscht:
        _server_starten(schau)
    if zustand == "frei":
        rc, _, err = aufruf(["tailscale", "serve", "--bg", "--set-path", SERVE_PFAD, ZIEL_DATEI_DIENST])
        if rc != 0:
            raise Abbruch(1, "tailscale serve scheitert (%s): %s" % (rc, err.strip()))


def _zerlege_windows(zeile):
    """Windows-Befehlszeile mit CommandLineToArgvW in Argumente zerlegen (Argumentgrenzen bleiben erhalten)."""
    import ctypes
    from ctypes import wintypes
    fn = ctypes.windll.shell32.CommandLineToArgvW
    fn.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    fn.restype = ctypes.POINTER(wintypes.LPWSTR)
    n = ctypes.c_int(0)
    ptr = fn(zeile, ctypes.byref(n))
    if not ptr:
        return None
    try:
        return [ptr[i] for i in range(n.value)]
    finally:
        ctypes.windll.kernel32.LocalFree(ptr)


def _zerlege(zeile):
    """Befehlszeile (Text) -> Argumentliste; None = nicht zerlegbar."""
    try:
        if os.name == "nt":
            return _zerlege_windows(zeile)
        return shlex.split(zeile)
    except (ValueError, OSError, AttributeError):
        return None


def _prozess_befehlszeile(pid):
    """Argumentliste des Prozesses `pid` (psutil direkt; sonst Windows-Befehlszeile per CommandLineToArgvW, /proc, ps);
    None = nicht ermittelbar."""
    try:
        import psutil
        return list(psutil.Process(pid).cmdline())
    except ImportError:
        pass
    except Exception:  # Prozess gibt es nicht (mehr) oder kein Zugriff
        return None
    if os.name == "nt":
        rc, out, _ = aufruf(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                             "(Get-CimInstance Win32_Process -Filter 'ProcessId=%d').CommandLine" % pid])
        return _zerlege(out.strip()) if rc == 0 and out.strip() else None
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            teile = [t.decode("utf-8", "replace") for t in f.read().split(b"\0") if t]
        if teile:
            return teile
    except OSError:
        pass
    rc, out, _ = aufruf(["ps", "-p", str(pid), "-o", "args="])
    return _zerlege(out.strip()) if rc == 0 and out.strip() else None


def _norm_pfad(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def _ist_unser_server(cmd, schau):
    """`cmd` = Argumentliste (Text wird zerlegt). Argument-genau: `-m http.server <unser Port>`, `--bind 127.0.0.1` und `--directory` = unser (normalisiertes) Schaufenster;
    ein Port-Text oder Pfad irgendwo sonst zaehlt nicht."""
    a = _zerlege(cmd) if isinstance(cmd, str) else cmd
    if not isinstance(a, (list, tuple)) or not all(isinstance(t, str) for t in a):
        return False
    for i in range(len(a) - 2):
        if a[i] == "-m" and a[i + 1] == "http.server" and a[i + 2] == str(PORT_DATEI_DIENST):
            bind = any(a[j] == "--bind" and a[j + 1] == "127.0.0.1" for j in range(len(a) - 1))
            verz = any(a[j] == "--directory" and _norm_pfad(a[j + 1]) == _norm_pfad(schau) for j in range(len(a) - 1))
            return bind and verz
    return False


def _prozess_beenden(pid):
    if os.name == "nt":
        aufruf(["taskkill", "/PID", str(pid), "/T", "/F"])
    else:
        try:
            os.kill(pid, 15)
        except OSError:
            pass


def _dienst_stoppen(schau):
    """Schaltet Serve-Eintrag und eigenen Server ab. Der Aufrufer haelt die Sperre (nicht wiedereintrittsfaehig)."""
    zustand = pfad_zustand(serve_lesen(), SERVE_PFAD, ZIEL_DATEI_DIENST)
    if zustand == "fremd":
        raise Abbruch(2, "%s gehoert nicht uns; nichts abgeschaltet." % SERVE_PFAD)
    if zustand == "eigen":
        # Pfad und Ziel allein genuegen nicht: auf dem Ziel-Port muss genau unsere gespeicherte Kennung antworten.
        if not _eigener_server(PORT_DATEI_DIENST, schau):
            raise Abbruch(2, "%s zeigt auf Port %d, dort liefert aber kein Server unsere Kennung; nichts "
                             "abgeschaltet." % (SERVE_PFAD, PORT_DATEI_DIENST))
        rc, _, err = aufruf(["tailscale", "serve", "--set-path", SERVE_PFAD, "off"])
        if rc != 0:
            raise Abbruch(1, "tailscale serve off scheitert (%s): %s" % (rc, err.strip()))
    pid, _ = _zustand_lesen(schau)
    if isinstance(pid, int) and pid > 0:
        # PID-Wiederverwendung: beendet wird nur, wenn die Argumente `-m http.server <unser Port>` (Port unmittelbar
        # danach), `--bind 127.0.0.1` und `--directory <unser Schaufenster>` enthalten.
        if _ist_unser_server(_prozess_befehlszeile(pid) or [], schau):
            _prozess_beenden(pid)
            _zustand_schreiben(schau, None, None)   # ueberschreiben, nicht loeschen
        else:
            info("PID %s gehoert nicht (mehr) zu unserem Datei-Server; nichts beendet." % pid)
    return "Datei-Dienst abgeschaltet (Serve-Eintrag %s: %s)" % (SERVE_PFAD, zustand)


def dienst(args, befehl):
    schau = schaufenster_ort(args)
    ziel_url = ZIEL_DATEI_DIENST
    if befehl == "start":
        dns, zustand, lauscht = _dienst_vorab(schau)
        schaufenster_bereit(schau)
        _dienst_hochfahren(schau, zustand, lauscht)
        return "https://%s%s/" % (dns, SERVE_PFAD)
    if befehl == "status":
        try:
            zustand = pfad_zustand(serve_lesen(), SERVE_PFAD, ziel_url)
        except Abbruch as e:
            zustand = "unlesbar (%s)" % e.text
        return "Datei-Server %s; Serve-Eintrag %s: %s" % (
            "lauscht" if _port_lauscht(PORT_DATEI_DIENST) else "steht", SERVE_PFAD, zustand)
    if befehl == "stop":
        sperre = _sperre_nehmen(schau)   # Serve-Eintrag, Prozess und Zustandsdatei ganz unter der Sperre
        try:
            return _dienst_stoppen(schau)
        finally:
            os.remove(sperre)
    if befehl == "einrichten":
        skript = os.path.abspath(__file__)
        def anzeigen(pfad):
            profil = os.environ.get("USERPROFILE", "").rstrip("\\/")
            namen = [n for n in (os.environ.get("USERNAME", ""), os.environ.get("USERDOMAIN", "")) if n]
            muster = ([profil] if profil else []) + namen
            if not muster:
                return pfad
            return re.sub("|".join(re.escape(n) for n in muster),
                          lambda m: "%USERPROFILE%" if profil and m.group().lower() == profil.lower() else "<Konto>",
                          pfad, flags=re.IGNORECASE)
        kommando = ["schtasks", "/Create", "/TN", AUTOSTART_NAME, "/XML", "<Datei>", "/F"]
        if not args.ja:
            info("Vorbereitet, NICHT ausgefuehrt (Anmeldung des eigenen Benutzers, ohne erhoehte Rechte): "
                 + " ".join(kommando))
            info('Start: "%s" "%s" dienst start' % (anzeigen(sys.executable), anzeigen(skript)))
            info("Ausfuehren mit: dienst einrichten --ja")
            return "Autostart vorbereitet, nicht eingerichtet"
        benutzer = os.environ.get("USERNAME", "")
        if not benutzer:
            raise Abbruch(1, "USERNAME fehlt; keine Aufgabe angelegt.")
        domaene = os.environ.get("USERDOMAIN", "")
        konto = escape((domaene + "\\" if domaene else "") + benutzer)
        xml = (
            '<?xml version="1.0" encoding="UTF-16"?>'
            '<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">'
            "<Triggers><LogonTrigger><Enabled>true</Enabled><UserId>%s</UserId></LogonTrigger></Triggers>"
            '<Principals><Principal id="Author"><UserId>%s</UserId>'
            "<LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>"
            "<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"
            "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
            "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>"
            "<ExecutionTimeLimit>PT10M</ExecutionTimeLimit><Enabled>true</Enabled></Settings>"
            '<Actions Context="Author"><Exec><Command>%s</Command><Arguments>%s</Arguments></Exec></Actions></Task>'
        ) % (konto, konto, escape(sys.executable), escape('"%s" dienst start' % skript))
        pfad = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-16", suffix=".xml", delete=False) as datei:
                pfad = datei.name
                datei.write(xml)
            kommando[5] = pfad
            rc, stdout, stderr = aufruf(kommando)
        except OSError as e:
            text = str(e)
            if pfad:
                text = text.replace(pfad, "<Datei>")
            raise Abbruch(1, "Zwischendatei: %s: %s" % (type(e).__name__, anzeigen(text))) from e
        finally:
            if pfad is not None:
                for versuch in range(3):
                    try:
                        os.remove(pfad)
                        break
                    except OSError:
                        if versuch < 2:
                            time.sleep(0.2)
                        else:
                            info("Warnung: Zwischendatei im Temp-Ordner verblieben: %s" %
                                 anzeigen(os.path.basename(pfad)))
        if rc != 0:
            grund = anzeigen((stderr + "\n" + stdout).replace(pfad, "<Datei>").strip())
            raise Abbruch(1, "schtasks scheitert (Exit %s); Aufgabe nicht eingerichtet. %s" % (rc, grund))
        return "Autostart eingerichtet: %s" % AUTOSTART_NAME
    raise Abbruch(1, "dienst: start | status | stop | einrichten")


def stand(args):
    schau = schaufenster_ort(args)
    n = gesamt = 0
    for wurzel, _, namen in os.walk(schau):
        for name in namen:
            try:
                gesamt += os.path.getsize(os.path.join(wurzel, name))
                n += 1
            except OSError:
                pass
    mb = gesamt / (1024 * 1024)
    marke = " — TRIGGER erreicht: Schaufenster als Raeum-Ort aufnehmen (P-RV-10b)" if (
        mb > TRIGGER_MB or n > TRIGGER_DATEIEN) else ""
    return "Schaufenster %s: %d Dateien, %d Bytes (%.1f MB); Trigger > %d MB oder > %d Dateien%s" % (
        schau, n, gesamt, mb, TRIGGER_MB, TRIGGER_DATEIEN, marke)


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="link_fuer_hans.py", description="Link fuer Hans: eine Zeile Link auf stdout, Gruende auf stderr.")
    ap.add_argument("ziel", nargs="*", help="Dateipfad, URL, oder: dienst start|status|stop|einrichten")
    ap.add_argument("--eigener-port", action="store_true", help="Klasse (iii) ohne Pfad-Praefix: eigener https-Port")
    ap.add_argument("--stand", action="store_true", help="Groesse und Dateizahl des Schaufensters (nur lesen)")
    ap.add_argument("--ja", action="store_true", help="bei `dienst einrichten`: wirklich ausfuehren")
    ap.add_argument("--ticket", help="Ticket-Nummer fuer den Schaufenster-Ordner (Vorgabe: aus dem Zweig)")
    ap.add_argument("--schaufenster", help=argparse.SUPPRESS)   # nur fuer Tests; Vorgabe: <Worktree-Dach>/_schaufenster
    args = ap.parse_args(argv)
    try:
        if args.stand:
            zeile = stand(args)
        elif args.ziel[:1] == ["dienst"]:
            zeile = dienst(args, args.ziel[1] if len(args.ziel) > 1 else "")
        elif len(args.ziel) != 1:
            info("Aufruf: link_fuer_hans.py <pfad|url> | --stand | dienst start|status|stop|einrichten")
            return 1
        else:
            ziel = args.ziel[0]
            klasse = klassifiziere(ziel)
            if klasse == "i":
                zeile = ziel.strip()
            elif klasse == "iii":
                zeile = dienst_link(args, ziel)
            elif klasse == "iv":
                raise Abbruch(2, "file:/// und C:\\-Pfade oeffnen sich an Hans' Rechner nicht (Klasse iv). "
                                 "Stattdessen den Pfad uebergeben: link_fuer_hans.py <pfad>")
            else:
                zeile = datei_link(args, ziel)
    except Abbruch as e:
        info("link_fuer_hans: " + e.text)
        return e.rc
    except Exception as e:  # nie still: jeder unerwartete Fehler wird gemeldet
        info("link_fuer_hans: Fehler: %s: %s" % (type(e).__name__, e))
        return 1
    print(zeile)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8")
    sys.exit(main())
