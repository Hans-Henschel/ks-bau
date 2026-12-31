"""GL-17C: CPU-Last ohne passenden Halter melden, niemals eingreifen."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
import ntpath
import os
from pathlib import Path
from queue import Empty, Queue
import re
import shutil
import socket
import sys
import threading
import time
import zlib

try:
    import psutil
except ImportError as exc:
    raise SystemExit("lastwaechter: psutil fehlt; keine Messung moeglich") from exc

import startkoordination
from lastsicht import _MODELL_CLIS, _cpu_wert, art_aus_befehl, ressourcen_lesen

# Werte/Quelle/Folge: gepruefter GL-17C-Plan, Pipeline-Werte (BAUCH).
TAKT = 60.0  # Kandidaten-Scan 0,5..8 s; keine Ueberlappung.
SCHWELLE = 1.0  # Kerne, zweimal hintereinander; darunter nicht meldbar.
MELDE_ABSTAND = 7200.0  # hoechstens 12 Wecker/Tag und Ticket.
VERALTET = 300.0  # Plan: Lebenszeichen aelter als 5 min ist veraltet.
KIND_KREIS = ("ci", "graph_pytest", "landen")
ZUSATZ = ("llama-server", "ffmpeg")
EXECNET = "import sys;exec(eval(sys.stdin.readline()))"
# GL-43: 45-Prozess-Stichprobe, 43 mit Tiefe <=6; Grenze/24-Zeichen-Puffer BAUCH.
VORFAHREN_TIEFE = 6
FUND_FELDER = ("vorfahren", "gesamtlast", "testdateien")
# GL-43: 2^16 Bytes ~851 Zeilen, BAUCH; aeltere Laeufe bleiben unbekannt.
LAEUFE_FENSTER = 65536
ZIELE = (4101,)  # Sammel-Ticket fuer Funde; Quelle: #4102 (Uebergabe vom Chef #867).
# GL-45 (#4951): Namen der Engine-Prozesse, exakt (nicht Praefix: "unityhub", "clang" zaehlen nicht).
# Quelle: RTS-BR w0.py :1593 unity, :325 unrealeditor, :2848 unrealeditor-cmd, :2904 shadercompileworker,
# :2906 cl/link/lib/rc/mt/ispc (nicht live gemessen; unbekannte Namen wie UBT/UnrealTraceServer sind
# Nachtrag nach dem ersten echten Lauf). Konsequenz: mehr teure Lesungen je Takt (Plan N3; Reissleine 30 s ist NICHT gebaut, nur Reaktion nach dem ersten echten Engine-Lauf, siehe 11s).
ENGINE_NAMEN = ("unity", "unrealeditor", "unrealeditor-cmd", "shadercompileworker", "unrealpak",
                "cl", "link", "lib", "rc", "mt", "ispc")
# Editor ohne diese Batch-Marke = Hans' interaktive Arbeit (Ziel-Karte Rang 1): nur Protokoll, nie Kommentar.
# Quelle: w0.py :1615 (-batchmode bei Unity), :2909 (-unattended bei Unreal).
EDITOR_BATCH_MARKE = {"unity": "-batchmode", "unrealeditor": "-unattended"}
GIB = 1024 ** 3  # Anzeige des Speichers im Fund-Kommentar
# B10-E1: BAUPLAN_SYS-ENTRUEMPELN-01_B10, Gewaehlte Werte (GB dezimal).
# 268 GB Schwund/24 h -> 300; 156 GB/6 h -> 150; Rueckrechnung -> +100 Erholung.
# Konsequenz: je Stufe einmal bis Erholung, CPU-Ziel und 60-s-Takt unveraendert.
PLATTE_ZIEL = 867
PLATTE_STUFEN = (300, 150)
PLATTE_ERHOLUNG = 100
GB = 10**9
_NT = os.name == "nt"
_WIN_GROESSE = None


def belegter_platz(pfad, info=None):
    """Belegter Platz einer Datei in Bytes (B10-E2/E3, #5401).

    Windows: `GetCompressedFileSizeW`, Fehler ueber `GetLastError`; sonst
    `st_blocks * 512`. `info` erspart den zweiten stat-Aufruf auf POSIX.
    """
    global _WIN_GROESSE
    if _NT:
        if _WIN_GROESSE is None:
            import ctypes
            from ctypes import wintypes
            api = ctypes.WinDLL("kernel32", use_last_error=True).GetCompressedFileSizeW
            api.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
            api.restype = wintypes.DWORD
            _WIN_GROESSE = (ctypes, wintypes.DWORD, api)
        ctypes, dword, api = _WIN_GROESSE
        hoch = dword()
        ctypes.set_last_error(0)
        niedrig = api(os.fspath(pfad), ctypes.byref(hoch))
        fehler = ctypes.get_last_error()
        if niedrig == 0xFFFFFFFF and fehler:
            raise ctypes.WinError(fehler)
        return (hoch.value << 32) + niedrig
    if info is None:
        info = os.stat(pfad)
    return info.st_blocks * 512


def platz_lesen():
    """Ein Hardware-Abruf je Takt, nur lesend (0,026 ms laut E1-Auftrag)."""
    return shutil.disk_usage("D:/")


def _messverzeichnis(pfad):
    # Path.is_junction gibt es seit Python 3.12 (Projekt-Interpreter).
    return not pfad.is_symlink() and not pfad.is_junction() and pfad.is_dir()


class MessordnerGroessen(list):
    """Top-3-Liste mit Zahl unlesbarer Stellen; einfache Listen bleiben Zaehler-Naht."""
    def __init__(self):
        super().__init__()
        self.unlesbar = 0

    def lesefehler(self, exc):
        if not isinstance(exc, FileNotFoundError):
            self.unlesbar += 1


def _lesbare_eintraege(pfad, ergebnis):
    """Ein defekter Verzeichnisstrom beendet nur diesen Ordner, nicht seine Nachbarn."""
    try:
        with os.scandir(pfad) as eintraege:
            yield from eintraege
    except OSError as exc:
        ergebnis.lesefehler(exc)


def _messverzeichnis_lesbar(pfad, ergebnis):
    try:
        return _messverzeichnis(pfad)
    except OSError as exc:
        ergebnis.lesefehler(exc)
        return False


def _ordner_bytes(pfad, ergebnis):
    """Belegter Platz ohne Links/Junctions; Hardlinks je Messordner einmal.

    Fehler lassen Teilbytes und vorgemerkte Nachbarn stehen. DirEntry.stat()
    liefert unter Windows st_nlink/st_ino als 0; deshalb os.stat fuer die
    Datei-Kennung, nur bei st_nlink > 1 gemerkt.
    """
    gesamt, offen, gesehen = 0, [pfad], set()
    while offen:
        for e in _lesbare_eintraege(offen.pop(), ergebnis):
            try:
                if e.is_symlink() or Path(e.path).is_junction():
                    continue
                if e.is_dir(follow_symlinks=False):
                    offen.append(e.path)
                elif e.is_file(follow_symlinks=False):
                    info = os.stat(e.path, follow_symlinks=False)
                    if info.st_nlink > 1:
                        kennung = (info.st_dev, info.st_ino)
                        if kennung in gesehen:
                            continue
                        gesehen.add(kennung)
                    gesamt += belegter_platz(e.path, info)
            except OSError as exc:
                ergebnis.lesefehler(exc)
    return gesamt


def messordner_zaehlen(wurzel=None):
    """Groesste drei */*/messprotokoll, relativ mit Ticket-Ort und Bytes.

    Wurzel-Aufloesung und alle teuren Lesungen erst im Hintergrund, nie im Takt.
    Andere Verbraucher auf D: sind absichtlich nicht enthalten. Keine Writes.
    """
    if wurzel is None:
        import wurzeln
        orte = wurzeln.systemorte()
        for meldung in orte.meldungen:
            _laut("lastwaechter: " + meldung)
        wurzel = orte.fremd_ordner
    wurzel = Path(wurzel)
    groessen = MessordnerGroessen()
    if not _messverzeichnis_lesbar(wurzel, groessen):
        return groessen
    for projekt in _lesbare_eintraege(wurzel, groessen):
        if not _messverzeichnis_lesbar(Path(projekt.path), groessen):
            continue
        for ticket in _lesbare_eintraege(projekt.path, groessen):
            if not _messverzeichnis_lesbar(Path(ticket.path), groessen):
                continue
            ort = Path(ticket.path) / "messprotokoll"
            if _messverzeichnis_lesbar(ort, groessen):
                groessen.append((ort.relative_to(wurzel).as_posix(), _ordner_bytes(ort, groessen)))
    groessen.sort(key=lambda g: (-g[1], g[0]))
    del groessen[3:]
    return groessen


def platte_kommentar(frei, gesamt, stufe):
    wort = "dringend" if stufe == 150 else "Warnung"
    return (f"Übergabe von lastwaechter (#3458) an ticket-{PLATTE_ZIEL} "
            f"(Rechner {rechner()}): Platte D: {frei / GB:.1f} GB frei, "
            f"{gesamt / GB:.1f} GB gesamt ({wort}); "
            "vor dem nächsten großen Messlauf räumen.")


def platte_nachtrag(groessen):
    kopf = (f"Übergabe von lastwaechter (#3458) an ticket-{PLATTE_ZIEL} "
            f"(Rechner {rechner()}): Platte D: Nachtrag — größte drei Messordner "
            "unter Bau_System.fremd (andere Verbraucher nicht erfasst).")
    if isinstance(groessen, MessordnerGroessen) and groessen.unlesbar:
        kopf += f" unvollständig, {groessen.unlesbar} Stellen nicht lesbar."
    return kopf + "\n" + ("\n".join(f"{ort}: {byte / GB:.1f} GB belegt" for ort, byte in groessen)
                           if groessen else "Keine Messordner gefunden.")


def name_normal(name):
    name = ntpath.basename(name).lower()
    return name[:-4] if name.endswith(".exe") else name


def kandidat(name):
    name = name_normal(name)
    return (name.startswith("python") or name in ("pytest", "py.test")
            or name in _MODELL_CLIS or name in ZUSATZ or name in ENGINE_NAMEN)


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
    vorfahren: tuple[str, ...] = ()
    # GL-45: Speicher (Bytes) nur fuer Engine-Namen gelesen, sonst None; rss = Arbeitssatz, vms = privater Commit.
    rss: int | None = None
    vms: int | None = None
    engine: bool = False
    interaktiv: bool = False  # Editor (unity/unrealeditor) ohne Batch-Marke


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
                    engine = name_normal(name) in ENGINE_NAMEN
                    speicher = p.memory_info() if engine else None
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
                    if name_normal(name) not in ZUSATZ and not engine:
                        continue
                    art = name_normal(name)
                marke = EDITOR_BATCH_MARKE.get(name_normal(name))
                interaktiv = bool(marke) and marke not in [str(t).lower() for t in befehl]
                namen = tuple(name_normal(v.name()) for v in eltern[:VORFAHREN_TIEFE])
                namen = tuple(n if re.fullmatch(r"[a-z0-9_.-]{1,24}", n) else "?"
                              for n in namen)
                m = Messung((p.pid, start), name_normal(name), art,
                            cpu.user + cpu.system, uhr(), ident_eltern,
                            container, geregelt(art, stellen), skript_aus_befehl(befehl), namen,
                            speicher.rss if engine else None, speicher.vms if engine else None,
                            engine, interaktiv)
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


def laeufe_lesen(ordner):
    """Begrenztes Dateiende: nur vier Zahlen mit stimmender CRC uebernehmen."""
    try:
        with (ordner / "pytest_laeufe.jsonl").open("rb") as f:
            ende = f.seek(0, os.SEEK_END)
            anfang = max(0, ende - LAEUFE_FENSTER)
            f.seek(anfang)
            zeilen = f.read(LAEUFE_FENSTER).splitlines()
        if anfang:
            zeilen = zeilen[1:]  # Anschnitt nie als kaputte Zeile zaehlen.
    except FileNotFoundError:
        return {}, 0
    except OSError as exc:
        protokoll(ordner, ereignis="fehler", quelle="pytest_laeufe", typ=type(exc).__name__)
        return {}, 0
    laeufe, unlesbar = {}, 0
    for zeile in zeilen:
        try:
            z = json.loads(zeile.decode("utf-8"))
            if not isinstance(z, dict) or set(z) != {"pid", "start", "dateien", "crc"}:
                raise ValueError("Aufbau")
            if (any(type(z[k]) is not int for k in ("pid", "dateien", "crc"))
                    or type(z["start"]) not in (int, float) or z["dateien"] < 0
                    or not math.isfinite(z["start"])):
                raise ValueError("Zahl")
            crc = zlib.crc32(f"{z['pid']}:{z['start']!r}:{z['dateien']}".encode("ascii"))
            if z["crc"] != crc:
                raise ValueError("Pruefsumme")
            laeufe[(z["pid"], z["start"])] = z["dateien"]
        except (ValueError, UnicodeError, OverflowError):
            unlesbar += 1
    return laeufe, unlesbar


def gesamtlast_lesen(oeffner=None):
    """Eine vorhandene Prometheus-Lesung, keine Grundlinie/eigene Zeitgrenze."""
    befund = ressourcen_lesen(oeffner=oeffner)
    if befund["zustand"] != "gelesen":
        raise OSError(befund["grund"])
    wert, grund = _cpu_wert(befund["werte"].get("host_cpu_prozent"))
    if wert is None:
        raise OSError(grund)
    return wert


def gruppieren(messungen, vorher, laeufe=None):
    """CPU-Deltas je Identitaet, nicht nach PID; Container trennen Baeume."""
    gruppen = {}
    for ident, m in messungen.items():
        # GL-45: geregelte Engine-Prozesse bleiben in der Speicher-Sicht (nur Protokoll, kein Fund).
        if m.geregelt and not m.engine:
            continue
        wurzel = m
        for eltern_ident in m.eltern:
            v = messungen.get(eltern_ident)
            if v is None or (v.geregelt and not v.engine):
                break
            wurzel = v
        g = gruppen.setdefault(wurzel.ident, {
            "pid": wurzel.ident[0], "start": wurzel.ident[1],
            "programm": wurzel.programm, "art": wurzel.art, "skript": wurzel.skript,
            "herkunft": wurzel.container, "vorfahren": list(wurzel.vorfahren), "kerne": 0.0,
            "geregelt": wurzel.geregelt, "interaktiv": wurzel.interaktiv, "mitglieder": []})
        g["mitglieder"].append(ident)
        if m.engine:
            g["rss_summe"] = g.get("rss_summe", 0) + m.rss
            g["vms_summe"] = g.get("vms_summe", 0) + m.vms
        if laeufe is not None and g["art"] == "pytest":
            zahlen = [n for (pid, start), n in laeufe.items()
                      if pid == ident[0]
                      and abs(start - ident[1]) < startkoordination.START_TOLERANZ]
            if zahlen:
                g["testdateien"] = max(g.get("testdateien", 0), *zahlen)
        alt = vorher.get(ident)
        if alt is not None and m.zeit > alt.zeit:
            g["kerne"] += max(0.0, m.cpu - alt.cpu) / (m.zeit - alt.zeit)
    return gruppen


def fund_gueltig(fund, messungen):
    """GL-45: Darf ein vorgemerkter Engine-Fund noch gesendet werden? (False = verwerfen)

    Prueft gegen die aktuellen Prozesse, nicht gegen die Gruppen-Wurzel allein: erwirbt eine
    Python-Wurzel einen Platz, verschwindet ihre Gruppe, die Engine-Kinder bilden andere Gruppen.
    ``interaktiv`` zaehlt nur an der Gruppenwurzel, ``geregelt`` an jeder gespeicherten Identitaet
    (pid, create_time). Eine Identitaet, die nicht mehr gelesen wird, entscheidet nichts. Funde ohne
    Engine-Mitglied (kein ``rss_summe``) bleiben unveraendert gueltig (Nicht-Engine: altes Verhalten).
    """
    if "rss_summe" not in fund:
        return True
    lebend = [messungen[i] for i in map(tuple, fund.get("mitglieder", ())) if i in messungen]
    wurzel = messungen.get((fund["pid"], fund["start"]))
    if wurzel is not None and wurzel.interaktiv:
        return False
    return not any(m.geregelt for m in lebend)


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
        # Platten-Uebergabe ohne Sitzungsmarke: Herzschlag weckt die Manager-Sitzung.
        body = text if nr == PLATTE_ZIEL else absender_vormerkung.mit_sitzungsmarke(text)
        ticket_sitzung._gh("issue", "comment", str(nr), "--body", body)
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


def rechner():
    """Hostname des Rechners; nie Befehl, Umgebung oder Zugangsdatum."""
    try:
        return socket.gethostname().strip() or "unbekannt"
    except Exception:
        return "unbekannt"


def _gib(byte):
    return f"{byte / GIB:.1f}".replace(".", ",")


def kommentar(nr, gruppen):
    zeilen = [f"Übergabe von lastwaechter (#3458) an ticket-{nr} (Rechner {rechner()}): "
              f"{len(gruppen)} schwere "
              "Prozesse ohne Platz in der Startkoordination; erwartet: Ursache klären "
              "(Startstelle anschließen oder mit Grund ausnehmen, Welle GL-17B)."]
    for g in gruppen:
        last = "?" if g.get("gesamtlast") is None else f"{g['gesamtlast']:.1f} %"
        tests = f", Testdateien {g.get('testdateien', '?')}" if g["art"] == "pytest" else ""
        zeilen.append(f"{g['programm']}, Art {g['art']}, Skript {g['skript']}, {g['kerne']:.2f} Kerne, "
                      f"Dauer {g['dauer']:.1f} s, Herkunft {g['herkunft']}, "
                      f"Vorfahren {'>'.join(g.get('vorfahren', ())) or '-'}, Gesamtlast {last}{tests}"
                      + (f", Speicher privat {_gib(g['vms_summe'])} GiB, Arbeitssatz {_gib(g['rss_summe'])} GiB"
                         if "rss_summe" in g else ""))
    return "\n".join(zeilen)


class Waechter:
    def __init__(self, *, ordner=None, scanner=scan, uhr=time.time,
                 monoton=time.monotonic, eigen_cpu=time.process_time,
                 sender=_kommentar_senden, schwelle=SCHWELLE, last=None,
                 platz=None, zaehler=messordner_zaehlen, messwurzel=None,
                 platte_pruefung=True):
        self.ordner = Path(ordner) if ordner is not None else startkoordination.ordner()
        self.scanner, self.uhr, self.monoton = scanner, uhr, monoton
        self.eigen_cpu, self.sender, self.schwelle = eigen_cpu, sender, schwelle
        self.last = last
        self.platte_pruefung = platte_pruefung
        self.platz = platz_lesen if platz is None else platz
        self.zaehler, self.messwurzel = zaehler, messwurzel
        self.platte_gemeldet = set()
        self._platte_nummer = 0
        self._platte_offen = {}  # Warnungsnummer -> None (zaehlen) oder fertige Liste
        self._platte_faden = None
        self._platte_aktiv = None  # bis zur Ergebnisabholung, nicht nur bis Faden-Ende
        self._platte_ergebnisse = Queue()
        self._platte_versuch_ab = 0
        self._platte_nachtrag_ab = 0
        self.vorher, self.folge, self.erste, self.offen = {}, {}, {}, {}
        self.gemeldet = {nr: set() for nr in ZIELE}
        self.letzte = {nr: float("-inf") for nr in ZIELE}
        self.versuch_ab = {nr: 0 for nr in ZIELE}
        self.takt = 0
        self.messbar = False
        self._nachladen()

    def _nachladen(self):
        """Entprellung auch nach Neustart, ohne zusaetzliche Zustandsdatei."""
        nullzeilen = 0
        try:
            with (self.ordner / "lastwaechter.jsonl").open(encoding="utf-8") as f:
                for zeile in f:
                    if "\0" in zeile:
                        # Absturz: Windows fuellt nicht Geschriebenes mit Nullzeichen.
                        nullzeilen += 1
                        zeile = zeile.rsplit("\0", 1)[1]
                        if not zeile.strip():
                            continue
                    eintrag = json.loads(zeile)
                    ereignis = eintrag.get("ereignis")
                    if ereignis == "platte_gemeldet":
                        self.platte_gemeldet.update(eintrag["stufen"])
                        self._platte_nummer = max(self._platte_nummer, eintrag["warnung"])
                        self._platte_offen[eintrag["warnung"]] = None
                    elif ereignis == "platte_erholt":
                        self.platte_gemeldet.discard(eintrag["stufe"])
                    elif ereignis in ("platte_nachtrag", "platte_zaehlfehler"):
                        self._platte_offen.pop(eintrag["warnung"], None)
                    elif ereignis == "gemeldet":
                        nr = eintrag["ticket"]
                        if nr not in ZIELE:
                            continue  # Alt-Ziele (#1321/#867) sind kein Fehler.
                        self.letzte[nr] = max(self.letzte[nr], eintrag["zeit"])
                        self.gemeldet[nr].update(tuple(i) for i in eintrag["wurzeln"])
        except FileNotFoundError:
            return  # Noch kein Protokoll ist beim ersten Start normal.
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise RuntimeError("lastwaechter: Meldehistorie unlesbar") from exc
        if nullzeilen:
            _laut(f"lastwaechter: Nullzeichen in {nullzeilen} Zeile(n) der Meldehistorie "
                  "uebergangen; Eintraege vor dem Absturz koennen fehlen")

    def _platte_zaehlen(self, nummer):
        # Systemgrenze Dateisystem/Zaehler: auch unerwarteter Fehler darf den
        # Faden nicht lautlos beenden. Nur Ausnahmetyp, niemals fremder Text.
        try:
            ergebnis = self.zaehler(self.messwurzel)
        except Exception as exc:
            self._platte_ergebnisse.put((nummer, None, type(exc).__name__))
        else:
            self._platte_ergebnisse.put((nummer, ergebnis, None))

    def _platte_pruefen(self, jetzt):
        # Warnung zuerst; ein noch laufender CPU-Scan oder Zaehler haelt sie nicht auf.
        try:
            platz = self.platz()
        except (OSError, ValueError) as exc:
            protokoll(self.ordner, zeit=jetzt, ereignis="fehler", quelle="platte",
                      typ=type(exc).__name__)
        else:
            for stufe in PLATTE_STUFEN:
                if stufe in self.platte_gemeldet and platz.free >= (stufe + PLATTE_ERHOLUNG) * GB:
                    self.platte_gemeldet.remove(stufe)
                    protokoll(self.ordner, zeit=jetzt, ereignis="platte_erholt", stufe=stufe)
            neu = [s for s in PLATTE_STUFEN if platz.free < s * GB and s not in self.platte_gemeldet]
            if neu and self.takt >= self._platte_versuch_ab:
                if self.sender(PLATTE_ZIEL, platte_kommentar(platz.free, platz.total, min(neu)),
                               ordner=self.ordner, uhr=self.uhr):
                    self.platte_gemeldet.update(neu)
                    self._platte_nummer += 1
                    nummer = self._platte_nummer
                    protokoll(self.ordner, zeit=jetzt, ereignis="platte_gemeldet",
                              warnung=nummer, stufen=neu, frei=platz.free, gesamt=platz.total)
                    self._platte_offen[nummer] = None
                else:
                    protokoll(self.ordner, zeit=jetzt, ereignis="fehler", quelle="platte_versand")
                    self._platte_versuch_ab = self.takt + 2

        try:
            nummer, ergebnis, fehler = self._platte_ergebnisse.get_nowait()
        except Empty:
            pass
        else:
            self._platte_aktiv = None
            if fehler is not None:
                protokoll(self.ordner, zeit=jetzt, ereignis="platte_zaehlfehler",
                          warnung=nummer, typ=fehler)
                self._platte_offen.pop(nummer)
            else:
                if isinstance(ergebnis, MessordnerGroessen) and ergebnis.unlesbar:
                    protokoll(self.ordner, zeit=jetzt, ereignis="unlesbar", quelle="messordner",
                              warnung=nummer, anzahl=ergebnis.unlesbar)
                self._platte_offen[nummer] = ergebnis
        if self.takt >= self._platte_nachtrag_ab:
            for nummer, ergebnis in list(self._platte_offen.items()):
                if ergebnis is None:
                    continue
                if self.sender(PLATTE_ZIEL, platte_nachtrag(ergebnis),
                               ordner=self.ordner, uhr=self.uhr):
                    protokoll(self.ordner, zeit=jetzt, ereignis="platte_nachtrag", warnung=nummer)
                    del self._platte_offen[nummer]
                else:
                    protokoll(self.ordner, zeit=jetzt, ereignis="fehler", quelle="platte_nachtrag_versand")
                    self._platte_nachtrag_ab = self.takt + 2
                    break
        if self._platte_aktiv is None:
            for nummer, ergebnis in self._platte_offen.items():
                if ergebnis is None:
                    self._platte_faden = threading.Thread(target=self._platte_zaehlen,
                                                         args=(nummer,), daemon=True,
                                                         name="lastwaechter-platte")
                    try:
                        self._platte_aktiv = nummer
                        self._platte_faden.start()
                    except RuntimeError as exc:
                        self._platte_aktiv = None
                        protokoll(self.ordner, zeit=jetzt, ereignis="platte_zaehlfehler",
                                  warnung=nummer, typ=type(exc).__name__)
                        del self._platte_offen[nummer]
                    break

    def schritt(self):
        jetzt = self.uhr()
        self.takt += 1
        if self.platte_pruefung:
            self._platte_pruefen(jetzt)
        beginn, cpu = self.monoton(), self.eigen_cpu()
        messungen, fehler = self.scanner()
        scan_dauer = self.monoton() - beginn
        scan_cpu = self.eigen_cpu() - cpu
        self.messbar = not any(f.get("takt") for f in fehler)
        for f in fehler:
            protokoll(self.ordner, zeit=jetzt, **f)
        laeufe = None
        if any(m.art == "pytest" for m in messungen.values()):
            laeufe, unlesbar = laeufe_lesen(self.ordner)
            if unlesbar:
                protokoll(self.ordner, ereignis="unlesbar", quelle="pytest_laeufe",
                          anzahl=unlesbar)
        gruppen = gruppieren(messungen, self.vorher, laeufe)
        folge = {}
        for ident, g in gruppen.items():
            self.erste.setdefault(ident, jetzt)
            g["dauer"] = max(0, jetzt - self.erste[ident])
            folge[ident] = self.folge.get(ident, 0) + 1 if g["kerne"] >= self.schwelle else 0
            g["schwer"] = folge[ident] >= 2
        last_gelesen = self.last is not None and any(g["schwer"] for g in gruppen.values())
        if last_gelesen:
            try:
                gesamtlast = round(self.last(), 1)
            except (OSError, ValueError) as exc:
                gesamtlast = None
                protokoll(self.ordner, ereignis="fehler", quelle="gesamtlast",
                          typ=type(exc).__name__)
        for ident, g in gruppen.items():
            if last_gelesen:
                g["gesamtlast"] = gesamtlast
            # "mitglieder" nur im Speicher von offen (fund_gueltig), nie im Protokoll.
            eintrag = {k: v for k, v in g.items() if k != "mitglieder"
                       and (g["schwer"] or k not in FUND_FELDER)}
            protokoll(self.ordner, zeit=jetzt, ereignis="gruppe", **eintrag)
            # GL-45: geregelte Engine-Gruppen und Editor-Wurzeln unter Hans' Hand: nur Protokoll.
            if g["schwer"] and not g["geregelt"] and not g["interaktiv"]:
                self.offen[ident] = dict(g)
        self.folge, self.vorher = folge, messungen
        self.erste = {i: self.erste[i] for i in gruppen}
        # Halterquelle kaputt: auch alte wartende Verdachte nicht senden.
        if self.messbar:
            # GL-45: vorgemerkte Funde gegen die aktuellen Prozesse pruefen, im selben Takt wie das Senden.
            self.offen = {i: g for i, g in self.offen.items() if fund_gueltig(g, messungen)}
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
    waechter = Waechter(last=gesamtlast_lesen) if waechter is None else waechter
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
        # Diagnose-Einzelaufruf: kein Plattenversand, kein Zaehlfaden und keine
        # Aenderung der Stufenhistorie neben dem bereits laufenden Dauerwaechter.
        waechter = Waechter(last=gesamtlast_lesen, platte_pruefung=False)
        gruppen = waechter.schritt()
        print(json.dumps({"gruppen": gruppen}, ensure_ascii=True), flush=True)
        return 0 if waechter.messbar else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
