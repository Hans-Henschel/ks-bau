#!/usr/bin/env python
"""Starter Runde 1 der Pruefreihe 2 (W-PR2-R1 E4): Reihen-Liste, Vorflug, Start je Gruppe.

Aufruf (Arbeitsordner = Repo-Wurzel):
  python scripts/bench/pruefreihe2/r1_start.py --liste <Beleg-Ordner>/pruefreihe2/r1_laeufe.json
        (relative --liste gilt ab der Papier-Wurzel, `wurzeln.papier_basis`)
        (--gruppe claude|opencode|pi|lokal ... | --paar 2 B1 ...)
        [--nur-anzeigen] [--nur-vorflug] [--laufausfaelle-nachfahren] [--serienstopp-aus]
        [--neu] [--scan-neu]

- Je Paar ein Aufruf `gobias_messung.py pruefreihe` mit der Aufruf-Vorlage aus Plan 3
  (Suffix paar_v4a, Pruefgut v4a, --messauftrag ohne-pf1, Runde 1), je Gruppe Paar fuer
  Paar nacheinander. Gruppen sind eigene Aufrufe (Plan 4.2); ohne --gruppe/--paar startet
  nichts. Opus #2 allein: `--paar 2`.
- Vorflug vor jedem Start (auch einzeln: --nur-vorflug): Katalog, Abdichtung, Denkstufe,
  Parallel-Grenze, Rollen-sha, Pruefgut-Scan (A-SCHLUESSEL); bei lokalen Paaren
  /health, /props (model_path, build_info), /slots (n_ctx), Stromlimit, Ausgabe-Grenze.
  Stimmt etwas nicht, startet das Paar nicht; die Meldung nennt Soll und Ist. Eine
  fehlende Pruef-Quelle (gitleaks fehlt, Server aus, Katalog nicht lesbar) ist kein
  Bestehen.
- Exit 3 des Messlaeufers (Serien-Stopp) haelt diese Gruppe an; andere Gruppen sind
  eigene Aufrufe. Wiederaufnahme mit gleichem Suffix, `--laufausfaelle-nachfahren`.
- Zustand je Gruppe in _runtime/pruefreihe2/r1_stand_<gruppe>.json, Logs in
  _runtime/pruefreihe2/r1_logs/<nr>.log (beides gitignoriert). Fertige Paare
  (Exit 0) werden uebersprungen, `--neu` ignoriert den Zustand.
- Keine Stoppuhr fuer den Messlauf (Lebenszeichen-Riegel des Messlaeufers). Zeitgrenzen
  gibt es nur im Vorflug, siehe die Konstanten *_TIMEOUT_S.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import namedtuple
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
if str(REPO / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO / "scripts"))
import wurzeln  # noqa: E402  (der EINE Wegwerf-Ort: `_runtime/` am Wurzel-Ordner)
from start_hilfe import verborgen_kwargs  # noqa: E402

MESSLAEUFER = "scripts/bench/gobias/gobias_messung.py"
GRUPPEN = ("claude", "opencode", "pi", "lokal")
PR2_EXIT_UNTERBROCHEN = 3          # gleich gobias_messung.PR2_EXIT_UNTERBROCHEN (Test prueft)

# Zeitgrenzen des Vorflugs. Sie begrenzen nur die Pruefung, nie einen Messlauf; wird
# eine Grenze ueberschritten, ist die Quelle nicht lesbar und das Paar startet nicht.
HTTP_TIMEOUT_S = 5       # lokaler Server (127.0.0.1) antwortet in Millisekunden (bonsai_3090.md /health);
                         # 5 s trennen "Server aus/haengt" von "Server da" ⚠ BAUCH
SMI_TIMEOUT_S = 15       # nvidia-smi ist eine lokale Abfrage ⚠ BAUCH
KATALOG_TIMEOUT_S = 120  # `opencode models` / `pi --list-models` starten ein Programm, Dauer nicht
                         # gemessen; ohne Grenze haengt ein defekter Harness den Vorflug ⚠ BAUCH

Pruefung = namedtuple("Pruefung", "name ok soll ist")


class ListenFehler(ValueError):
    pass


class QuelleFehlt(RuntimeError):
    """Eine Pruef-Quelle ist nicht lesbar. Das ist kein Bestehen."""


# --------------------------------------------------------------------------- #
# Liste
# --------------------------------------------------------------------------- #

_PAAR_FELDER = ("nr", "name", "modell", "effort", "gruppe", "parallel", "teilweise", "vermerk")
_GEMEINSAM_FELDER = ("runde", "suffix", "pruefgut_ordner", "messauftrag", "rolle", "rolle_sha256")


def lade_liste(pfad):
    cfg = json.loads(Path(pfad).read_text(encoding="utf-8"))
    g = cfg.get("gemeinsam") or {}
    for k in _GEMEINSAM_FELDER:
        if k not in g:
            raise ListenFehler("Liste: gemeinsam.%s fehlt" % k)
    nrn = set()
    modelle = set()
    gm = lade_gm()
    for p in cfg.get("paare") or []:
        for k in _PAAR_FELDER:
            if k not in p:
                raise ListenFehler("Liste: Paar %s: Feld %s fehlt" % (p.get("nr"), k))
        if p["gruppe"] not in GRUPPEN:
            raise ListenFehler("Liste: Paar %s: Gruppe %r unbekannt" % (p["nr"], p["gruppe"]))
        if p["nr"] in nrn:
            raise ListenFehler("Liste: Nummer %s doppelt" % p["nr"])
        nrn.add(p["nr"])
        if p["gruppe"] == "lokal" and p.get("server") not in (cfg.get("lokal") or {}).get("server", {}):
            raise ListenFehler("Liste: lokales Paar %s ohne bekannten Server" % p["nr"])
        # #5420: Paar unter dem Startnamen (Protokoll-Datei und Zustand nennen, was lief).
        p["modell"], p["effort"] = gm.startangabe(p["modell"], p["effort"])
        if p["modell"] in modelle:
            raise ListenFehler("Liste: Paar %s: Modell %s doppelt (unter dem Startnamen; "
                               "beide schrieben dieselbe Protokoll-Datei)" % (p["nr"], p["modell"]))
        modelle.add(p["modell"])
    if not nrn:
        raise ListenFehler("Liste ohne Paare")
    return cfg


def waehle(cfg, gruppen=None, nummern=None):
    paare = cfg["paare"]
    if nummern:
        bekannt = {p["nr"] for p in paare}
        unbekannt = [n for n in nummern if n not in bekannt]
        if unbekannt:
            raise ListenFehler("unbekannte Paar-Nummern: %s" % ", ".join(unbekannt))
    if gruppen:
        paare = [p for p in paare if p["gruppe"] in gruppen]
    if nummern:
        paare = [p for p in paare if p["nr"] in nummern]
    return paare


def argv_fuer(cfg, paar, nachfahren=False, serienstopp_aus=False):
    """Aufruf-Vorlage aus Plan 3; kein --ohne-fruehabbruch, kein --nur-faelle."""
    g = cfg["gemeinsam"]
    a = [sys.executable, MESSLAEUFER, "pruefreihe", "--modell", paar["modell"],
         "--runde", str(g["runde"]), "--suffix", g["suffix"], "--effort", paar["effort"],
         "--parallel", str(paar["parallel"]), "--pruefgut-ordner", g["pruefgut_ordner"],
         "--messauftrag", g["messauftrag"]]
    if paar["teilweise"]:
        a.append("--abdichtung-teilweise-zulassen")
    if nachfahren:
        a.append("--laufausfaelle-nachfahren")
    if serienstopp_aus:
        a.append("--serienstopp-aus")
    return a


def zeige(argv):
    argv = ["python" if t == sys.executable else t for t in argv]
    return " ".join(('"%s"' % t if " " in t else t) for t in argv)


# --------------------------------------------------------------------------- #
# Pruef-Quellen (im Test ersetzbar)
# --------------------------------------------------------------------------- #

class Quellen:
    """Alles, was der Vorflug von aussen liest. Eine Quelle, die nicht lesbar ist, wirft
    QuelleFehlt."""

    def __init__(self, repo=REPO, cache_dir=None):
        self.repo = Path(repo)
        self.cache_dir = Path(cache_dir) if cache_dir else \
            Path(tempfile.gettempdir()) / "ks_pruefreihe2" / "vorflug"
        self._katalog = {}

    def katalog(self, harness):
        if harness in self._katalog:
            return self._katalog[harness]
        argv = {"opencode": ["opencode", "models"], "pi": ["pi", "--list-models"]}[harness]
        try:
            # Feste argv aus dem Katalog oben; Windows braucht shell fuer die CLI-.cmd-Starter.
            cp = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",  # nosec B602
                                errors="replace", cwd=str(self.repo), shell=(os.name == "nt"),
                                timeout=KATALOG_TIMEOUT_S, **verborgen_kwargs())
        except (OSError, subprocess.TimeoutExpired) as e:
            raise QuelleFehlt("Katalog %s nicht lesbar: %s" % (harness, e)) from e
        if cp.returncode != 0 or not cp.stdout.strip():
            raise QuelleFehlt("Katalog %s: Exit %s, Ausgabe %s" % (
                harness, cp.returncode, "leer" if not cp.stdout.strip() else "vorhanden"))
        self._katalog[harness] = cp.stdout
        return cp.stdout

    def http_json(self, url):
        try:
            with urllib.request.urlopen(url, timeout=HTTP_TIMEOUT_S) as r:  # noqa: S310 - Benchmark-Endpunkt aus eigener Laufkonfiguration
                return json.loads(r.read().decode("utf-8"))
        except (OSError, ValueError, urllib.error.URLError) as e:
            raise QuelleFehlt("%s nicht lesbar: %s" % (url, e)) from e

    def stromlimit_w(self):
        try:
            cp = subprocess.run(["nvidia-smi", "--query-gpu=power.limit",
                                 "--format=csv,noheader,nounits"], capture_output=True,
                                text=True, timeout=SMI_TIMEOUT_S)
            zeilen = [z.strip() for z in cp.stdout.splitlines() if z.strip()]
            if cp.returncode != 0 or not zeilen:
                raise QuelleFehlt("nvidia-smi: Exit %s, %d Zeilen" % (cp.returncode, len(zeilen)))
            return float(zeilen[0])
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            raise QuelleFehlt("nvidia-smi nicht lesbar: %s" % e) from e

    def pi_ausgabe_grenze(self, anbieter, modell):
        """`maxTokens` des Modells in ~/.pi/agent/models.json. Gelesen wird nur diese Zahl,
        nichts sonst wird ausgegeben (die Datei kann Schluessel fuehren)."""
        pfad = Path.home() / ".pi" / "agent" / "models.json"
        try:
            d = json.loads(pfad.read_text(encoding="utf-8"))
            for m in d["providers"][anbieter]["models"]:
                if m.get("id") == modell:
                    return int(m["maxTokens"])
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise QuelleFehlt("pi-Modellliste: %s/%s nicht lesbar (%s)" % (
                anbieter, modell, type(e).__name__)) from e
        raise QuelleFehlt("pi-Modellliste: %s/%s nicht gefuehrt" % (anbieter, modell))

    def gitleaks_version(self):
        exe = shutil.which("gitleaks")
        if not exe:
            raise QuelleFehlt("gitleaks nicht gefunden (PATH)")
        try:
            cp = subprocess.run([exe, "version"], capture_output=True, text=True,
                                timeout=SMI_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise QuelleFehlt("gitleaks version: %s" % e) from e
        if cp.returncode != 0 or not cp.stdout.strip():
            raise QuelleFehlt("gitleaks version: Exit %s" % cp.returncode)
        return cp.stdout.strip()

    def gitleaks(self, pfad):
        """Treffer als Liste "<relativer Pfad>:<Zeile> <Regel>" (Form wie in der Kennliste,
        Feld stand_gitleaks.orte). --redact: kein Geheimnis in der Ausgabe."""
        exe = shutil.which("gitleaks")
        if not exe:
            raise QuelleFehlt("gitleaks nicht gefunden (PATH)")
        pfad = Path(pfad)
        if not pfad.exists():
            raise QuelleFehlt("Scan-Quelle fehlt: %s" % pfad)
        with tempfile.TemporaryDirectory() as td:
            bericht = Path(td) / "gl.json"
            try:
                cp = subprocess.run([exe, "dir", "--no-banner", "--redact", "--exit-code", "0",
                                     "-l", "error", "-f", "json", "-r", str(bericht), str(pfad)],
                                    capture_output=True, text=True)
            except OSError as e:
                raise QuelleFehlt("gitleaks nicht startbar: %s" % e) from e
            if cp.returncode != 0 or not bericht.exists():
                raise QuelleFehlt("gitleaks %s: Exit %s, Bericht %s" % (
                    pfad, cp.returncode, "da" if bericht.exists() else "fehlt"))
            try:
                funde = json.loads(bericht.read_text(encoding="utf-8") or "[]") or []
            except ValueError as e:
                raise QuelleFehlt("gitleaks-Bericht nicht lesbar: %s" % e) from e
        wurzel = pfad.resolve().as_posix().rstrip("/") + "/" if pfad.is_dir() else ""
        orte = []
        for f in funde:
            datei = Path(f.get("File", "")).as_posix()
            if wurzel and datei.lower().startswith(wurzel.lower()):
                datei = datei[len(wurzel):]
            elif not wurzel:
                datei = pfad.name
            orte.append("%s:%s %s" % (datei, f.get("StartLine"), f.get("RuleID")))
        return sorted(orte)

    def cache_lesen(self, name):
        try:
            return json.loads((self.cache_dir / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def cache_schreiben(self, name, obj):
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        (self.cache_dir / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1),
                                           encoding="utf-8")


def lade_gm(repo=REPO):
    """Messlaeufer als Modul (wie _runtime/pruefreihe2/e6_lauf.py)."""
    for p in (repo / "scripts" / "bench" / "gobias", repo / "scripts"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import gobias_messung as gm  # noqa: PLC0415
    return gm


# --------------------------------------------------------------------------- #
# Vorflug
# --------------------------------------------------------------------------- #

def _sha_datei(pfad):
    return hashlib.sha256(Path(pfad).read_bytes()).hexdigest()


def sha_rolle(pfad):
    """Rollen-Pruefsumme ueber die Bytes mit CRLF zu LF normalisiert: Git haelt die Rolle in LF,
    ein Windows-Checkout (autocrlf) liefert CRLF; die Liste fuehrt die LF-sha."""
    return hashlib.sha256(Path(pfad).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _sha_fall_text(pfad):
    """Fall-Text-Pruefsumme mit derselben Rechnung wie die Kennliste (`sha256_text` in
    pruefgut_bau.py, `_pr2_sha_text` im Messlaeufer): Text als UTF-8 gelesen (Zeilenenden
    normalisiert, BOM bleibt), dann sha256 der UTF-8-Bytes. Nicht die Rohbytes."""
    return hashlib.sha256(Path(pfad).read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def _geprueft(name, soll, fn):
    """Fuehrt fn() aus; Rueckgabe (ist) bei Erfolg. Abweichung und fehlende Quelle
    werden zur Pruefung ohne Bestehen."""
    try:
        ist = fn()
    except QuelleFehlt as e:
        return Pruefung(name, False, soll, "Quelle fehlt: %s" % e)
    except Exception as e:  # noqa: BLE001 (jede Ablehnung ist ein Befund, kein Rueckfall)
        return Pruefung(name, False, soll, "%s: %s" % (type(e).__name__, e))
    return ist if isinstance(ist, (Pruefung, list)) else Pruefung(name, True, soll, ist)


def _katalog_pruefung(gm, cli, modell, q):
    if cli == "claude":
        return Pruefung("katalog", True, "-", "kein Katalog fuer claude lesbar; Pin ueber Fremd-Pruefung")
    if cli == "opencode" and gm.pr2_opencode_lokal_provider(modell) is not None:
        return Pruefung("katalog", True, "lokaler Provider in der Lauf-opencode.json",
                        "ja (PR2_OPENCODE_LOKAL)")
    txt = q.katalog(cli)
    if cli == "opencode":
        da = modell in txt.split()
    else:
        anbieter, _, name = modell.partition("/")
        da = any(z.split()[:2] == [anbieter, name] for z in txt.splitlines())
    return Pruefung("katalog", da, "%s fuehrt %s" % (cli, modell),
                    "ja" if da else "fehlt im Katalog")


def _scan_pruefung(cfg, q, repo, scan_neu, gm=None):
    """A-SCHLUESSEL: gitleaks --redact nur ueber das Pruefgut der Runde — die Fall-Texte
    (Soll 0 Treffer) und die Staende (Soll: nur die in der Kennliste eingestuften Stellen,
    Memo M8). Ergebnis wird je (Kennliste-sha, gitleaks-Version) einmal bestaetigt
    abgelegt und gilt nur fuer dieselbe Kennliste. Bei JEDEM Start (auch bei Merker-Treffer)
    werden die Fall-Texte gegen ihre sha geprueft und das Vorliegen aller Stand-Ordner;
    nur der gitleaks-Lauf wird durch den Merker gespart. Der Merker sagt nichts ueber den
    Inhalt der Staende: bei jedem Start wird jeder Stand-Ordner mit derselben Rechnung wie
    im Messlaeufer (pruefgut_bau.stand_manifest ueber gm.pr2_pruefgut_modul) gegen
    stand_manifest_sha256 der Kennliste geprueft; der Lauf rechnet auf einer Kopie, die
    Rechnung (relative Pfade + Datei-sha256) ist am Original gleich."""
    g = cfg["gemeinsam"]
    ordner = repo / g["pruefgut_ordner"]
    kpfad = ordner / ("kennliste_r%d.json" % g["runde"])
    kenn = json.loads(kpfad.read_text(encoding="utf-8"))
    ksha = _sha_datei(kpfad)
    fehlt, falsch, ohne_stand, stand_falsch = [], [], [], []
    manifest = (gm or lade_gm(repo)).pr2_pruefgut_modul().stand_manifest
    for f in kenn["faelle"]:
        fd = repo / f["fall_datei"]
        if not fd.is_file():
            fehlt.append(f["fall"])
        elif _sha_fall_text(fd) != f["fall_sha256"]:
            falsch.append(f["fall"])
        if not Path(f["stand_ordner"]).is_dir():
            ohne_stand.append(f["fall"])
        elif manifest(f["stand_ordner"])[0] != f["stand_manifest_sha256"]:
            stand_falsch.append(f["fall"])
    if fehlt or falsch or ohne_stand or stand_falsch:
        return Pruefung(
            "pruefgut-scan", False,
            "alle %d Fall-Texte da und gleich der Kennliste-sha, alle Staende da und "
            "gleich stand_manifest_sha256" % len(kenn["faelle"]),
            "fehlen: %s; sha weicht ab: %s; Stand-Ordner fehlt: %s; Stand-Manifest weicht ab: %s" % (
                ", ".join(fehlt[:5]) + (" ..." if len(fehlt) > 5 else "") if fehlt else "-",
                ", ".join(falsch[:5]) or "-",
                ", ".join(ohne_stand[:5]) + (" ..." if len(ohne_stand) > 5 else "")
                if ohne_stand else "-",
                ", ".join(stand_falsch[:5]) + (" ..." if len(stand_falsch) > 5 else "")
                if stand_falsch else "-"))
    ver = q.gitleaks_version()
    name = "schluessel_scan_r%d_%s_%s.json" % (g["runde"], ksha[:16],
                                               hashlib.sha256(ver.encode()).hexdigest()[:8])
    merker = q.cache_lesen(name) or {}
    if (not scan_neu and merker.get("ergebnis") == "bestanden"
            and merker.get("kennliste_sha256") == ksha):
        return Pruefung("pruefgut-scan", True, "0 Treffer in Fall-Texten, Staende nur eingestuft",
                        "bestanden (gitleaks %s, abgelegt %s)" % (ver, name))
    neu_fall = []
    for f in kenn["faelle"]:
        neu_fall += ["%s %s" % (f["fall"], o) for o in q.gitleaks(repo / f["fall_datei"])]
    neu_stand = []
    for f in kenn["faelle"]:
        soll = set(f["stand_gitleaks"]["orte"])
        for o in q.gitleaks(f["stand_ordner"]):
            if o not in soll:
                neu_stand.append("%s %s" % (f["fall"], o))
    if neu_fall or neu_stand:
        return Pruefung("pruefgut-scan", False,
                        "0 Treffer in Fall-Texten; Staende nur die eingestuften Stellen",
                        "Fall-Texte %d Treffer, Staende %d nicht eingestufte: %s" % (
                            len(neu_fall), len(neu_stand), "; ".join((neu_fall + neu_stand)[:5])))
    q.cache_schreiben(name, {"ergebnis": "bestanden", "gitleaks": ver, "faelle": len(kenn["faelle"]),
                             "kennliste_sha256": ksha, "zeit": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return Pruefung("pruefgut-scan", True, "0 Treffer in Fall-Texten, Staende nur eingestuft",
                    "bestanden (gitleaks %s, %d Faelle neu gescannt)" % (ver, len(kenn["faelle"])))


def _lokal_pruefungen(cfg, paar, gm, cli, modell, q):
    lk = cfg["lokal"]
    url = lk["url"].rstrip("/")
    soll_datei = lk["server"][paar["server"]]["modell_datei"]
    erg = []

    def health():
        st = (q.http_json(url + "/health") or {}).get("status")
        return Pruefung("server-health", st == "ok", "status ok", "status %s" % st)
    erg.append(_geprueft("server-health", "status ok", health))

    def props():
        d = q.http_json(url + "/props")
        pfad = str(d.get("model_path") or "").replace("\\", "/")
        ist = pfad.rsplit("/", 1)[-1]
        a = Pruefung("model_path", ist == soll_datei, "Datei %s (Paar %s, Server %s)" % (
            soll_datei, paar["nr"], paar["server"]), "Datei %s" % (ist or "fehlt"))
        b = Pruefung("build_info", d.get("build_info") == lk["build_info"], lk["build_info"],
                     str(d.get("build_info")))
        return [a, b]
    erg.append(_geprueft("props", "model_path und build_info", props))

    def slots():
        d = q.http_json(url + "/slots")
        n = [s.get("n_ctx") for s in d] if isinstance(d, list) else None
        ok = n == [lk["n_ctx"]] * lk["slots"]
        return Pruefung("slots", ok, "%d Slot mit n_ctx %d" % (lk["slots"], lk["n_ctx"]),
                        "n_ctx je Slot %s" % n)
    erg.append(_geprueft("slots", "n_ctx", slots))

    def strom():
        w = q.stromlimit_w()
        return Pruefung("stromlimit", round(w) == lk["stromlimit_w"], "%d W" % lk["stromlimit_w"],
                        "%.0f W" % w)
    erg.append(_geprueft("stromlimit", "%d W" % lk["stromlimit_w"], strom))

    def grenze():
        if cli == "opencode":
            lp = gm.pr2_opencode_lokal_provider(modell)
            ist = None if lp is None else next(iter(lp[1]["models"].values()))["limit"]["output"]
            quelle = "Lauf-opencode.json (PR2_OPENCODE_LOKAL)"
        else:
            anbieter, _, name = modell.partition("/")
            ist = q.pi_ausgabe_grenze(anbieter, name)
            quelle = "~/.pi/agent/models.json maxTokens"
        return Pruefung("ausgabe-grenze", ist == lk["ausgabe_grenze"],
                        "%d (%s)" % (lk["ausgabe_grenze"], quelle), str(ist))
    erg.append(_geprueft("ausgabe-grenze", str(lk["ausgabe_grenze"]), grenze))
    return _flach(erg)


def _flach(liste):
    aus = []
    for x in liste:
        aus += _flach(x) if isinstance(x, list) else [x]
    return aus


def vorflug(cfg, paar, gm=None, q=None, repo=REPO, scan_neu=False):
    """Alle Pruefungen eines Paars. Das Paar startet nur, wenn jede ok ist."""
    gm = gm or lade_gm(repo)
    q = q or Quellen(repo)
    g = cfg["gemeinsam"]
    erg = []
    try:
        cli, modell = gm.pr2_zerlege_modell(paar["modell"])
    except Exception as e:  # noqa: BLE001
        return [Pruefung("modell", False, "cli:modell zerlegbar",
                         "%s: %s" % (type(e).__name__, e))]
    erg.append(Pruefung("modell", True, paar["modell"], "cli=%s modell=%s" % (cli, modell)))

    def abdichtung():
        st = gm.pr2_abdichtung_stand(gm.pr2_abdichtung_schluessel(cli), bool(paar["teilweise"]))
        return Pruefung("abdichtung", True, "belegt, oder teilweise mit Zulassung (Liste: %s)" % (
            "zugelassen" if paar["teilweise"] else "nicht zugelassen"), st["stand"])
    erg.append(_geprueft("abdichtung", "Eintrag belegt", abdichtung))

    def denkstufe():
        ist = gm.pr2_denkstufe(cli, modell, paar["effort"])
        grenze = gm.PR2_PARALLEL_MAX.get(cli, 1)
        par = paar["parallel"]
        return Pruefung("denkstufe-parallel", 1 <= par <= grenze,
                        "Stufe %s, Parallel 1..%d" % (paar["effort"], grenze),
                        "Stufe %s, Parallel %d" % (ist, par))
    erg.append(_geprueft("denkstufe-parallel", "Stufe der Leiter, Parallel in Grenze", denkstufe))
    erg.append(_geprueft("katalog", "Modell im Katalog", lambda: _katalog_pruefung(gm, cli, modell, q)))

    def rolle():
        ist = sha_rolle(repo / g["rolle"])
        return Pruefung("rollen-sha", ist == g["rolle_sha256"], g["rolle_sha256"][:16],
                        ist[:16])
    erg.append(_geprueft("rollen-sha", g["rolle_sha256"][:16], rolle))
    erg.append(_geprueft("pruefgut-scan", "A-SCHLUESSEL", lambda: _scan_pruefung(cfg, q, repo, scan_neu, gm)))
    if paar["gruppe"] == "lokal":
        erg += _lokal_pruefungen(cfg, paar, gm, cli, modell, q)
    return _flach(erg)


def vorflug_text(paar, erg):
    zeilen = ["Vorflug #%s %s (%s)" % (paar["nr"], paar["name"], paar["modell"])]
    for p in erg:
        zeilen.append("  %-6s %-20s Soll: %s | Ist: %s" % ("ok" if p.ok else "FEHLT", p.name, p.soll, p.ist))
    ok = all(p.ok for p in erg)
    zeilen.append("  -> %s" % ("bestanden" if ok else "NICHT bestanden, das Paar startet nicht"))
    return "\n".join(zeilen), ok


# --------------------------------------------------------------------------- #
# Ablauf
# --------------------------------------------------------------------------- #

def _stand_pfad(gruppe, repo):
    return wurzeln.runtime_pfad(repo, "pruefreihe2", "r1_stand_%s.json" % gruppe)


def _lade_stand(pfad):
    return json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else {}


def _schreibe_stand(pfad, stand):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_suffix(".tmp")
    tmp.write_text(json.dumps(stand, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, pfad)


def lauf(cfg, paare, args, repo=REPO, gm=None, q=None, starte=None, ausgabe=print):
    """Startet die gewaehlten Paare gruppenweise. `starte(argv, log)` -> Exit-Code
    (im Test ersetzbar). Rueckgabe: 0 alle fertig/uebersprungen · 3 mindestens eine
    Gruppe durch Serien-Stopp angehalten · 1 sonst nicht gestartet oder fehlgeschlagen."""
    logs = wurzeln.runtime_pfad(repo, "pruefreihe2", "r1_logs")
    stande = {}
    angehalten = set()
    ergebnis = {}
    env = dict(os.environ, PYTHONIOENCODING="utf-8")

    def default_starte(argv, log):
        with open(log, "ab") as f:
            return subprocess.call(argv, stdout=f, stderr=subprocess.STDOUT, env=env, cwd=str(repo))
    starte = starte or default_starte
    for i, p in enumerate(paare, 1):
        gr, nr = p["gruppe"], p["nr"]
        spfad = _stand_pfad(gr, repo)
        st = stande.setdefault(gr, _lade_stand(spfad))
        if gr in angehalten:
            ergebnis[nr] = "nicht gestartet (Gruppe angehalten)"
            ausgabe("[%d/%d] #%s: nicht gestartet, Gruppe %s ist angehalten" % (i, len(paare), nr, gr))
            continue
        if st.get(nr, {}).get("status") == "fertig" and not args.neu:
            ergebnis[nr] = "fertig"
            ausgabe("[%d/%d] #%s: uebersprungen (fertig, Exit 0)" % (i, len(paare), nr))
            continue
        erg = vorflug(cfg, p, gm=gm, q=q, repo=repo, scan_neu=args.scan_neu)
        text, ok = vorflug_text(p, erg)
        ausgabe(text)
        logs.mkdir(parents=True, exist_ok=True)
        log = logs / (nr + ".log")
        with open(log, "ab") as f:
            f.write(("\n=== Vorflug %s ===\n%s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), text)).encode("utf-8"))
        if not ok:
            ergebnis[nr] = "vorflug nicht bestanden"
            st[nr] = {"status": "vorflug_nicht_bestanden", "zeit": time.strftime("%Y-%m-%dT%H:%M:%S")}
            _schreibe_stand(spfad, st)
            continue
        argv = argv_fuer(cfg, p, args.laufausfaelle_nachfahren, args.serienstopp_aus)
        start = time.strftime("%Y-%m-%dT%H:%M:%S")
        st[nr] = {"status": "laeuft", "start": start, "modell": p["modell"], "effort": p["effort"]}
        _schreibe_stand(spfad, st)
        with open(log, "ab") as f:
            f.write(("=== Start %s ===\n$ %s\n" % (start, zeige(argv))).encode("utf-8"))
        t0 = time.time()
        try:
            rc = starte(argv, log)
        except Exception as e:  # noqa: BLE001 (ein Fehlschlag haelt die anderen Paare nicht an)
            rc = -1
            with open(log, "ab") as f:
                f.write(("\nSTARTER-FEHLER %s: %s\n" % (type(e).__name__, e)).encode("utf-8"))
        status = {0: "fertig", PR2_EXIT_UNTERBROCHEN: "unterbrochen"}.get(rc, "fehlgeschlagen")
        st[nr] = dict(st[nr], status=status, rc=rc, dauer_s=round(time.time() - t0, 1),
                      ende=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _schreibe_stand(spfad, st)
        ergebnis[nr] = status
        ausgabe("[%d/%d] #%s: %s (Exit %s) -> %s" % (i, len(paare), nr, status, rc, log))
        if rc == PR2_EXIT_UNTERBROCHEN:
            angehalten.add(gr)
            ausgabe("GRUPPE %s ANGEHALTEN nach #%s: Serien-Stopp (Exit %d), kein Urteil. Weiter erst nach "
                    "Behebung, dann dasselbe Paar mit gleichem Suffix und --laufausfaelle-nachfahren "
                    "starten; die uebrigen Paare der Gruppe wurden nicht gestartet. Andere Gruppen "
                    "sind eigene Aufrufe." % (gr, nr, rc))
    offen = [n for n, s in ergebnis.items() if s != "fertig"]
    ausgabe("Zusammenfassung: %d Paare, %d fertig/uebersprungen, %d offen%s" % (
        len(ergebnis), len(ergebnis) - len(offen), len(offen),
        (" -> " + ", ".join("#%s %s" % (n, ergebnis[n]) for n in offen)) if offen else ""))
    if angehalten:
        return PR2_EXIT_UNTERBROCHEN
    return 0 if not offen else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--liste", required=True,
                    help="Reihen-Liste, %s/pruefreihe2/r1_laeufe.json (relativ: ab der Papier-Wurzel)"
                    % wurzeln.REL_BELEGE)
    ap.add_argument("--gruppe", nargs="+", choices=GRUPPEN, help="nur diese Gruppen")
    ap.add_argument("--paar", nargs="+", help="nur diese Paar-Nummern (z. B. 2 B1 K2)")
    ap.add_argument("--nur-anzeigen", action="store_true", help="Befehle drucken, nichts starten")
    ap.add_argument("--nur-vorflug", action="store_true", help="nur den Vorflug, kein Start")
    ap.add_argument("--laufausfaelle-nachfahren", action="store_true",
                    help="an den Messlaeufer durchgereicht (Wiederaufnahme, gleicher Suffix)")
    ap.add_argument("--serienstopp-aus", action="store_true", help="an den Messlaeufer durchgereicht")
    ap.add_argument("--neu", action="store_true", help="Zustand der Paare ignorieren (nicht uebersprungen)")
    ap.add_argument("--scan-neu", action="store_true", help="Pruefgut-Scan trotz abgelegtem Ergebnis neu")
    args = ap.parse_args(argv)
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(encoding="utf-8", errors="replace")
    if not args.gruppe and not args.paar:
        print("FEHLER: --gruppe oder --paar angeben (ohne Auswahl startet nichts)", file=sys.stderr)
        return 2
    try:
        liste = Path(args.liste)
        cfg = lade_liste(liste if liste.is_absolute() else Path(wurzeln.papier_basis()) / liste)
        paare = waehle(cfg, args.gruppe, args.paar)
    except (ListenFehler, OSError, ValueError) as e:
        print("FEHLER: %s" % e, file=sys.stderr)
        return 2
    if not paare:
        print("FEHLER: die Auswahl trifft kein Paar", file=sys.stderr)
        return 2
    os.chdir(REPO)
    if args.nur_anzeigen:
        for p in paare:
            print("%s  # #%s %s%s" % (zeige(argv_fuer(cfg, p, args.laufausfaelle_nachfahren,
                                                       args.serienstopp_aus)), p["nr"], p["name"],
                                      (" · " + p["vermerk"]) if p.get("vermerk") else ""))
        print("# %d Paare" % len(paare))
        return 0
    if args.nur_vorflug:
        gm, q = lade_gm(), Quellen()
        alle_ok = True
        for p in paare:
            text, ok = vorflug_text(p, vorflug(cfg, p, gm=gm, q=q, scan_neu=args.scan_neu))
            print(text)
            alle_ok = alle_ok and ok
        return 0 if alle_ok else 1
    return lauf(cfg, paare, args, gm=lade_gm(), q=Quellen())


if __name__ == "__main__":
    sys.exit(main())
