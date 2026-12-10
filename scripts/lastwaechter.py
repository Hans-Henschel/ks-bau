"""GL-17C: CPU-Last ohne passenden Halter melden, niemals eingreifen."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import ntpath
import os
from pathlib import Path
import re
import sys
import time

try:
    import psutil
except ImportError as exc:
    raise SystemExit("lastwaechter: psutil fehlt; keine Messung moeglich") from exc

import startkoordination
from lastsicht import _MODELL_CLIS, art_aus_befehl

# Werte/Quelle/Folge: gepruefter GL-17C-Plan, Pipeline-Werte (BAUCH).
TAKT = 60.0  # Kandidaten-Scan 0,5..8 s; keine Ueberlappung.
SCHWELLE = 1.0  # Kerne, zweimal hintereinander; darunter nicht meldbar.
MELDE_ABSTAND = 7200.0  # hoechstens 12 Wecker/Tag und Ticket.
VERALTET = 300.0  # Plan: Lebenszeichen aelter als 5 min ist veraltet.
KIND_KREIS = ("ci", "graph_pytest", "landen")
ZUSATZ = ("llama-server", "ffmpeg")
EXECNET = "import sys;exec(eval(sys.stdin.readline()))"
ZIELE = (1321, 867)


def name_normal(name):
    name = ntpath.basename(name).lower()
    return name[:-4] if name.endswith(".exe") else name


def kandidat(name):
    name = name_normal(name)
    return (name.startswith("python") or name in ("pytest", "py.test")
            or name in _MODELL_CLIS or name in ZUSATZ)


def art_nachgeschaerft(cmdline, vorfahren=()):
    """Nur der exakte execnet-Bootstrap oder ein pytest-Vorfahr schaerft nach."""
    if cmdline and name_normal(cmdline[0]) in ("pytest", "py.test"):
        return "pytest"
    bootstrap = (len(cmdline) == 4 and name_normal(cmdline[0]).startswith("python")
                 and list(cmdline[1:]) == ["-u", "-c", EXECNET])
    if bootstrap or any(art_nachgeschaerft(v) == "pytest" for v in vorfahren):
        return "pytest"
    return art_aus_befehl(cmdline)


def skript_aus_befehl(cmdline):
    """ks_skript-Regel der Prometheus-Vorlage auf psutils bereits getrennten Tokens.

    Nur Interpreter-Optionen ueberspringen; -c/sonstige Optionen niemals als
    Skript suchen. Keine Befehlszeile oder Pfade ausserhalb dieses Stacks.
    """
    if not cmdline or not re.fullmatch(r"python(?:3|w)?", name_normal(cmdline[0])):
        return ""
    i = 1
    while i < len(cmdline):
        token = cmdline[i]
        if re.fullmatch(r"-[bBdEhiIOqsSuvVx]+", token):
            i += 1
        elif token in ("-X", "-W"):
            if i + 1 >= len(cmdline) or not re.fullmatch(r"\S+", cmdline[i + 1]):
                return ""
            i += 2
        elif token == "-m":
            if i + 1 < len(cmdline) and re.fullmatch(r"[A-Za-z0-9_.]+", cmdline[i + 1]):
                return cmdline[i + 1]
            return ""
        else:
            if token.startswith("-"):
                return ""
            name = ntpath.basename(token)
            return name if re.fullmatch(r"[A-Za-z0-9_.-]+\.py", name) else ""
    return ""


def geregelt(art, stellen):
    return any(s in KIND_KREIS for s in stellen) if art == "pytest" else bool(stellen)


@dataclass(frozen=True)
class Messung:
    ident: tuple[int, float]
    programm: str
    art: str
    cpu: float
    zeit: float
    eltern: tuple[tuple[int, float], ...]
    container: str
    geregelt: bool
    skript: str


class _ProzessSicht:
    """Taktlokaler Cache, auch fuer die oeffentliche Halter-Pruefung.

    psutil.parents() baut unter Windows je Aufruf erneut die systemweite
    PID/PPID-Tabelle. parent() folgt stattdessen nur den benoetigten Kanten und
    prueft selbst die Startzeit gegen wiedervergebene Eltern-PIDs.
    """
    def __init__(self, prozess, sicht):
        self.prozess, self.sicht = prozess, sicht
        self.pid = prozess.pid
        self.cache = {}

    def _lesen(self, feld):
        if feld not in self.cache:
            self.cache[feld] = getattr(self.prozess, feld)()
        return self.cache[feld]

    def create_time(self):
        return self._lesen("create_time")

    def name(self):
        return self._lesen("name")

    def cmdline(self):
        return self._lesen("cmdline")

    def parents(self):
        eltern, gesehen = [], {self.pid}
        aktuell = self
        while True:
            p = aktuell._lesen("parent")
            if p is None or p.pid in gesehen:
                return eltern
            aktuell = self.sicht(p)
            gesehen.add(p.pid)
            eltern.append(aktuell)


def scan(*, prozesse=psutil, halter=startkoordination.vorfahr_halter_stellen,
         uhr=time.monotonic):
    """Namen zuerst; nur Kandidaten teuer lesen. Unlesbare Ketten nie freigeben.

    OSError der Halter-Quelle verwirft den GANZEN Takt, psutil.Error nur den
    betroffenen Prozess. Befehle bleiben ausschliesslich lokal im Stack.
    """
    fehler = []
    messungen = {}
    sichten = {}
    def sicht(p):
        ident = (p.pid, p.create_time())
        if ident not in sichten:
            sichten[ident] = _ProzessSicht(p, sicht)
        return sichten[ident]
    try:
        if prozesse is psutil:
            # psutil >=6 prueft beim Iterieren keine PID-Wiedervergabe mehr.
            # Neue Process-Objekte pro Takt verhindern alte create_time-Caches.
            psutil.process_iter.cache_clear()
        selbst = sicht(prozesse.Process())
        ausnahmen = {p.pid for p in [selbst, *selbst.parents()]}
        halter(selbst)  # Auch ohne Kandidaten: kaputte Nummern-Datei erkennen.
        for p in prozesse.process_iter(["pid", "name"]):
            try:
                name = p.info["name"]
                if name is None:
                    raise prozesse.AccessDenied(p.pid)
                if p.pid in ausnahmen or not kandidat(name):
                    continue
                with p.oneshot():
                    v = sicht(p)
                    start = v.create_time()
                    cpu = p.cpu_times()
                    p.ppid()
                    befehl = v.cmdline()
                    eltern = v.parents()
                    ident_eltern = tuple((v.pid, v.create_time()) for v in eltern)
                    vorfahren = [v.cmdline() for v in eltern if kandidat(v.name())
                                 and name_normal(v.name()) != "claude"]
                    art = art_nachgeschaerft(befehl, vorfahren)
                    stellen = halter(v)
                    container = next((name_normal(v.name()) for v in eltern
                                      if not kandidat(v.name())
                                      or name_normal(v.name()) == "claude"), "unbekannt")
                if name_normal(name) == "claude" or art == "git":
                    continue
                if art == "andere":
                    if name_normal(name) not in ZUSATZ:
                        continue
                    art = name_normal(name)
                m = Messung((p.pid, start), name_normal(name), art,
                            cpu.user + cpu.system, uhr(), ident_eltern,
                            container, geregelt(art, stellen), skript_aus_befehl(befehl))
                messungen[m.ident] = m
            except prozesse.Error as exc:
                fehler.append({"ereignis": "unlesbar", "pid": p.pid,
                               "typ": type(exc).__name__})
    except prozesse.Error as exc:
        return {}, [{"ereignis": "unlesbar", "typ": type(exc).__name__, "takt": True}]
    except (OSError, ValueError) as exc:
        return {}, [{"ereignis": "fehler", "quelle": "halter", "typ": type(exc).__name__,
                     "takt": True}]
    return messungen, fehler


def gruppieren(messungen, vorher):
    """CPU-Deltas je Identitaet, nicht nach PID; Container trennen Baeume."""
    gruppen = {}
    for ident, m in messungen.items():
        if m.geregelt:
            continue
        wurzel = m
        for eltern_ident in m.eltern:
            v = messungen.get(eltern_ident)
            if v is None or v.geregelt:
                break
            wurzel = v
        g = gruppen.setdefault(wurzel.ident, {
            "pid": wurzel.ident[0], "start": wurzel.ident[1],
            "programm": wurzel.programm, "art": wurzel.art, "skript": wurzel.skript,
            "herkunft": wurzel.container, "kerne": 0.0})
        alt = vorher.get(ident)
        if alt is not None and m.zeit > alt.zeit:
            g["kerne"] += max(0.0, m.cpu - alt.cpu) / (m.zeit - alt.zeit)
    return gruppen


def _laut(text):
    try:
        print(text, file=sys.stderr, flush=True)
    except Exception:
        pass  # Aeussere Log-Grenze; kein weiterer Ausgabekanal verfuegbar.


def protokoll(ordner, **daten):
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        with (ordner / "lastwaechter.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(daten, ensure_ascii=True) + "\n")
        return True
    except Exception as exc:
        _laut("lastwaechter: Protokoll NICHT geschrieben: " + type(exc).__name__)
        return False


def _kommentar_senden(nr, text, *, ordner=None, uhr=time.time):
    """Einzige Versandgrenze. _gh darf weder Schleife noch Fehlerlog toeten."""
    try:
        import absender_vormerkung
        import ticket_sitzung
        absender_vormerkung.vormerken(nr, text)
        ticket_sitzung._gh("issue", "comment", str(nr), "--body", text)
        return True
    except (SystemExit, Exception) as exc:
        # _gh haengt fremdes stderr an SystemExit an: kann Befehl/Secrets
        # enthalten. Nur seinen festen Fehler-Kopf uebernehmen, nie Fremdtext.
        try:
            meldung = "Ausnahmetext unterdrueckt (moegliche Befehle/Zugangsdaten)"
            if isinstance(exc, SystemExit) and isinstance(exc.code, str):
                # Nur bekannte, feste _gh-Fehlerkoepfe; nie fremdes stderr.
                if exc.code.startswith("ABBRUCH: `gh issue comment` fehlgeschlagen:"):
                    meldung = "ABBRUCH: `gh issue comment` fehlgeschlagen"
                elif exc.code.startswith("ABBRUCH: `gh` nicht gefunden"):
                    meldung = "ABBRUCH: `gh` nicht gefunden"
                elif exc.code.startswith("ABBRUCH: `gh issue comment` ohne Antwort"):
                    meldung = "ABBRUCH: `gh issue comment` ohne Antwort (Netzgrenze)"
            protokoll(Path(ordner) if ordner is not None else startkoordination.ordner(),
                      zeit=uhr(), ereignis="fehler", ticket=nr,
                      typ=type(exc).__name__, meldung=meldung[:200])
        except (SystemExit, Exception):
            _laut("lastwaechter: Versandfehler; Fehlerprotokoll NICHT geschrieben")
        return False


def kommentar(nr, gruppen):
    zeilen = [f"Übergabe von lastwaechter (#3458) an ticket-{nr}: {len(gruppen)} schwere "
              "Prozesse ohne Platz in der Startkoordination; erwartet: Ursache klären "
              "(Startstelle anschließen oder mit Grund ausnehmen, Welle GL-17B)."]
    for g in gruppen:
        zeilen.append(f"{g['programm']}, Art {g['art']}, Skript {g['skript']}, {g['kerne']:.2f} Kerne, "
                      f"Dauer {g['dauer']:.1f} s, Herkunft {g['herkunft']}")
    return "\n".join(zeilen)


class Waechter:
    def __init__(self, *, ordner=None, scanner=scan, uhr=time.time,
                 monoton=time.monotonic, eigen_cpu=time.process_time,
                 sender=_kommentar_senden, schwelle=SCHWELLE):
        self.ordner = Path(ordner) if ordner is not None else startkoordination.ordner()
        self.scanner, self.uhr, self.monoton = scanner, uhr, monoton
        self.eigen_cpu, self.sender, self.schwelle = eigen_cpu, sender, schwelle
        self.vorher, self.folge, self.erste, self.offen = {}, {}, {}, {}
        self.gemeldet = {nr: set() for nr in ZIELE}
        self.letzte = {nr: float("-inf") for nr in ZIELE}
        self.versuch_ab = {nr: 0 for nr in ZIELE}
        self.takt = 0
        self.messbar = False
        self._nachladen()

    def _nachladen(self):
        """Entprellung auch nach Neustart, ohne zusaetzliche Zustandsdatei."""
        try:
            with (self.ordner / "lastwaechter.jsonl").open(encoding="utf-8") as f:
                for zeile in f:
                    eintrag = json.loads(zeile)
                    if eintrag.get("ereignis") == "gemeldet":
                        nr = eintrag["ticket"]
                        self.letzte[nr] = max(self.letzte[nr], eintrag["zeit"])
                        self.gemeldet[nr].update(tuple(i) for i in eintrag["wurzeln"])
        except FileNotFoundError:
            return  # Noch kein Protokoll ist beim ersten Start normal.
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise RuntimeError("lastwaechter: Meldehistorie unlesbar") from exc

    def schritt(self):
        beginn, cpu = self.monoton(), self.eigen_cpu()
        jetzt = self.uhr()
        messungen, fehler = self.scanner()
        scan_dauer = self.monoton() - beginn
        scan_cpu = self.eigen_cpu() - cpu
        self.messbar = not any(f.get("takt") for f in fehler)
        self.takt += 1
        for f in fehler:
            protokoll(self.ordner, zeit=jetzt, **f)
        gruppen = gruppieren(messungen, self.vorher)
        folge = {}
        for ident, g in gruppen.items():
            self.erste.setdefault(ident, jetzt)
            g["dauer"] = max(0, jetzt - self.erste[ident])
            folge[ident] = self.folge.get(ident, 0) + 1 if g["kerne"] >= self.schwelle else 0
            g["schwer"] = folge[ident] >= 2
            protokoll(self.ordner, zeit=jetzt, ereignis="gruppe", **g)
            if g["schwer"]:
                self.offen[ident] = dict(g)
        self.folge, self.vorher = folge, messungen
        self.erste = {i: self.erste[i] for i in gruppen}
        # Halterquelle kaputt: auch alte wartende Verdachte nicht senden.
        if self.messbar:
            self._melden(jetzt)
        self.offen = {i: g for i, g in self.offen.items()
                      if not all(i in self.gemeldet[nr] for nr in ZIELE)}
        lebenszeichen = {"zeit": self.uhr(), "scan_dauer": scan_dauer,
                        "eigen_cpu": scan_cpu, "fehler": len(fehler), "messbar": self.messbar,
                        "gruppen": len(gruppen)}
        try:
            self.ordner.mkdir(parents=True, exist_ok=True)
            tmp = self.ordner / f"lastwaechter_lauf.{os.getpid()}.tmp"
            tmp.write_text(json.dumps(lebenszeichen), encoding="utf-8")
            os.replace(tmp, self.ordner / "lastwaechter_lauf.json")
        except OSError as exc:
            _laut("lastwaechter: Lebenszeichen NICHT geschrieben: " + type(exc).__name__)
        return list(gruppen.values())

    def _melden(self, jetzt):
        for nr in ZIELE:
            neu = {i: g for i, g in self.offen.items() if i not in self.gemeldet[nr]}
            if (not neu or jetzt - self.letzte[nr] < MELDE_ABSTAND
                    or self.takt < self.versuch_ab[nr]):
                continue
            if self.sender(nr, kommentar(nr, list(neu.values())),
                           ordner=self.ordner, uhr=self.uhr):
                self.gemeldet[nr].update(neu)
                self.letzte[nr] = jetzt
                protokoll(self.ordner, zeit=jetzt, ereignis="gemeldet", ticket=nr,
                          wurzeln=list(neu))
            else:
                self.versuch_ab[nr] = self.takt + 2


def schleife(waechter=None, *, takt=TAKT, schlafen=time.sleep, weiter=lambda: True):
    waechter = Waechter() if waechter is None else waechter
    while weiter():
        start = waechter.monoton()
        waechter.schritt()
        schlafen(max(0, takt - (waechter.monoton() - start)))


def status(ordner=None, *, uhr=time.time):
    ordner = Path(ordner) if ordner is not None else startkoordination.ordner()
    try:
        daten = json.loads((ordner / "lastwaechter_lauf.json").read_text(encoding="utf-8"))
        alter = uhr() - float(daten["zeit"])
        if not 0 <= alter <= VERALTET:
            print("lastwaechter: veraltet (oder Uhrabweichung)")
            return 1
        if not daten["messbar"]:
            print("lastwaechter: frisch, aber Takt NICHT messbar")
            return 1
        print(f"lastwaechter: frisch, Alter {alter:.1f} s, Scan {daten['scan_dauer']:.3f} s")
        return 0
    except (OSError, ValueError, KeyError, TypeError):
        print("lastwaechter: Lebenszeichen fehlt/unlesbar")
        return 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modus", choices=("lauf", "schleife", "status"))
    args = parser.parse_args(argv)
    if args.modus == "status":
        return status()
    if args.modus == "schleife":
        schleife()
    else:
        waechter = Waechter()
        gruppen = waechter.schritt()
        print(json.dumps({"gruppen": gruppen}, ensure_ascii=True), flush=True)
        return 0 if waechter.messbar else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
