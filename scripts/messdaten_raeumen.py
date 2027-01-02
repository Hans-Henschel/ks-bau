#!/usr/bin/env python3
"""B10-E3a/b. Kein ticket_sitzung-Import. Werte: Bauplan B10, keine Zeitgrenze."""
import argparse
import hashlib
import html
import json
import ntpath
import os
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import time
from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import chain
from pathlib import Path
from urllib.parse import quote, unquote

if __package__:
    from . import wurzeln
    from .cockpit_erzeuger import lauf_sperre
    from .lastwaechter import belegter_platz
else:
    import wurzeln
    from cockpit_erzeuger import lauf_sperre
    from lastwaechter import belegter_platz

STEMPEL = re.compile(r"20\d{6}T\d{4,9}", re.IGNORECASE)
ZEIT = re.compile(r"20\d{6}T\d{6}(?:[.,]\d+)?Z?", re.IGNORECASE)
HEX = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{12,64}(?![0-9a-fA-F])")
SCHUTZ = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".tga", ".exr", ".gif", ".webp",
    ".tif", ".tiff", ".svg", ".mp4", ".webm", ".mov", ".avi", ".mkv", ".m4v", ".wmv",
    ".cs", ".cpp", ".h", ".py", ".ts", ".js", ".mjs", ".blend", ".fbx", ".glb",
    ".uasset", ".umap", ".unity", ".prefab"})
TAG = 86400
MB = 10_000_000
BLOCK = 1 << 20
# 160 normalisierte Zeichen: Prototyp schluessel_mess.py; laengere
# Projektschluessel sind nicht pruefbar, also geschuetzt. Kein Rohtext-Cut:
# beliebig viele Satzzeichen duerfen zwischen den Zeichen eines Pfades stehen.
SCHLUESSEL_LAENGE = 160
TEXT_UEBERLAPPUNG = 512  # > 2*160 Zeichen samt je einem kompakten Trenner.
CACHE_FORMAT = 11  # Signaturkorrektur: zuvor als Medium verkannter Text neu lesen.
UNITY_CACHE = frozenset({"Library", "Temp", "obj"})
UNREAL_CACHE = frozenset({"Intermediate", "DerivedDataCache"})
BUILD_SCHUTZ = SCHUTZ | {".json", ".jsonl", ".txt", ".md", ".log"}


def ascii_text(text):
    """Eine Lesung fuer Git-Bytes, Arbeitsdateien und GitHub-Texte."""
    if isinstance(text, bytes):
        # Latin-1 erhaelt jeden Bytewert; keine Kodierungserkennung.
        text = text.decode("latin-1")
    while True:
        # Erst Nicht-ASCII trennen, dann NUL: auch UTF-16-Gedankenstriche
        # duerfen die ASCII-Werte links und rechts nicht verschmelzen.
        text = re.sub(r"[^\x00-\x7f]+|\x00{2,}", " ", text)
        text = re.sub(r"(?<=[^\x00])\x00(?=[^\x00])", "", text)
        text = text.replace("\x00", " ")
        neu = unquote(text)
        if neu == text:
            return text
        text = neu


def text_lesarten(text):
    """Vereinigung: NUL weg/Trenner, Escapes unveraendert/dekodiert/Trenner.

    Auch verschachtelte Escapes bis zum stabilen Stand lesen, nie eine
    Kodierung raten. Keine Lesart darf die Funde einer anderen verdraengen.
    """
    if isinstance(text, bytes):
        text = text.decode("latin-1")
    offen, gesehen = [text], set()
    escape = r"\\u[0-9a-fA-F]{4}|%[0-9a-fA-F]{2}|&(?:#[xX][0-9a-fA-F]+|#\d+|[a-zA-Z]+);"
    while offen:
        roh = offen.pop()
        kennung = hashlib.sha256(roh.encode("utf-8", "surrogatepass")).digest()
        if kennung in gesehen:
            continue
        gesehen.add(kennung)  # Keine vollstaendigen Lesarten aufbewahren.
        yield ascii_text(roh)
        yield re.sub(r"[^\x00-\x7f]+", " ", roh).replace("\x00", " ")
        varianten = (roh.replace("\x00", ""), roh.replace("\x00", " "),
            unquote(roh), html.unescape(roh), re.sub(escape, " ", roh),
            re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), roh))
        offen.extend(v for v in varianten
                     if hashlib.sha256(v.encode("utf-8", "surrogatepass")).digest() not in gesehen)


def text_schluessel(text):
    text = ascii_text(text)
    while True:
        neu = html.unescape(re.sub(r"\\u([0-9a-fA-F]{4})",
            lambda m: chr(int(m[1], 16)), unquote(text)))
        if neu == text:
            return re.sub(r"[^a-z0-9]", "", ascii_text(text).lower())
        text = neu


def projekt_schluessel(projekt):
    """Jeder echte Teilpfad ab _runtime/ oder messprotokoll/."""
    teile = Path(projekt).as_posix().split("/")
    pfade = ["/".join(teile[i:]) for i, t in enumerate(teile)
             if t.lower() in ("_runtime", "messprotokoll")]
    if any(not p.isascii() for p in pfade):
        raise NichtPruefbar("Sonderzeichen im Pfad")
    return [text_schluessel(p) for p in pfade]


def projekt_art(ort, namen):
    """Nur Marker lesen (nie Inhalte); Aufrufer hat Links ausgeschlossen."""
    if not any(t.lower() in ("_runtime", "messprotokoll") for t in ort.parts):
        return None
    def echt(rel, modus):
        try:
            info = _messdaten_ort(ort, rel, nachweis=True)
        except FileNotFoundError:
            return False
        return info is not None and modus(info.st_mode)
    if ({"Assets", "ProjectSettings"} <= namen and echt("Assets", stat.S_ISDIR)
            and echt("ProjectSettings/ProjectVersion.txt", stat.S_ISREG)):
        return "unity"
    if any(n.lower().endswith(".uproject") and echt(n, stat.S_ISREG) for n in namen):
        return "unreal"
    return None


@dataclass
class Projekt:
    pfad: Path
    art: str
    einheiten: set
    neu: float = 0
    fehler: str | None = None


class NichtPruefbar(RuntimeError):
    """Fehlende Pruefung ist nie Erlaubnis."""


class LinkzielNichtPruefbar(NichtPruefbar):
    def __init__(self, pfad, ursache):
        super().__init__(f"Linkziel nicht aufloesbar (Ticket-Ziel moeglich): {pfad}: {ursache}")
        try:
            self.ziel = _rohes_linkziel(Path(pfad))
        except (OSError, ValueError, TypeError, RuntimeError):
            self.ziel = None


LX_SYMLINK = 0xA000001D


def _reparse_puffer_lesen(pfad):
    """Win32-Systemgrenze; Handle auch bei DeviceIoControl-Fehler schliessen."""
    if os.name != "nt":
        raise OSError("Reparse-Puffer nur unter Windows lesbar")
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.DeviceIoControl.argtypes = (wintypes.HANDLE, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID)
    kernel.DeviceIoControl.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    # Microsoft CreateFileW: OPEN_EXISTING, OPEN_REPARSE_POINT | BACKUP_SEMANTICS;
    # share read/write/delete, keine Inhaltsrechte. FSCTL_GET_REPARSE_POINT:
    # CTL_CODE(FILE_DEVICE_FILE_SYSTEM=9,42,METHOD_BUFFERED=0,FILE_ANY_ACCESS=0).
    handle = kernel.CreateFileW(str(pfad), 0, 7, None, 3, 0x02200000, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        # Windows MAXIMUM_REPARSE_DATA_BUFFER_SIZE: 16 KiB, kein Abschneiden;
        # zu grosse/defekte Puffer liefern einen sperrenden Betriebssystemfehler.
        puffer = ctypes.create_string_buffer(16 * 1024)
        gelesen = wintypes.DWORD()
        if not kernel.DeviceIoControl(handle, 0x000900A8, None, 0,
                puffer, len(puffer), ctypes.byref(gelesen), None):
            raise ctypes.WinError(ctypes.get_last_error())
        return puffer.raw[:gelesen.value]
    finally:
        kernel.CloseHandle(handle)


def _rohes_linkziel(pfad):
    tag = getattr(pfad.lstat(), "st_reparse_tag", 0)
    if tag == LX_SYMLINK:
        import struct
        puffer = _reparse_puffer_lesen(pfad)
        if len(puffer) < 12:
            raise ValueError("LX-Reparse-Puffer zu kurz")
        kennung, laenge, _ = struct.unpack_from("<IHH", puffer)
        if kennung != tag or laenge < 5 or len(puffer) != 8 + laenge:
            raise ValueError("LX-Reparse-Puffer mit ungueltigem Kopf/Laenge")
        # LX: vier Byte Versionsfeld, danach UTF-8 (kein Windows-WCHAR).
        roh = puffer[12:].decode("utf-8")
        if not roh or "\x00" in roh:
            raise ValueError("LX-Linkziel leer oder mit NUL")
        roh = posixpath.normpath(roh)
        if roh.startswith("/"):
            roh = "/" + roh.lstrip("/")
        if m := re.match(r"^/mnt/([a-zA-Z])(?:/|$)", roh):
            roh = m[1].upper() + ":/" + roh[m.end():]
        elif roh.startswith("/"):
            return None  # Absolutes Linux-Ziel liegt ausserhalb der Windows-Orte.
    elif tag not in (0, 0xA0000003, 0xA000000C):
        raise ValueError(f"Unbekannte Reparse-Kennung 0x{tag:08X}")
    else:
        roh = os.readlink(pfad)
        if roh.startswith("\\\\?\\UNC\\"):
            roh = "\\\\" + roh[8:]
        elif roh.startswith("\\\\?\\"):
            if not re.match(r"^[a-zA-Z]:[\\/]", roh[4:]):
                raise ValueError(f"Unbekannte Windows-Zielform: {roh}")
            roh = roh[4:]
    ziel = Path(roh)
    return Path(os.path.abspath(ziel if ziel.is_absolute() else pfad.parent / ziel))


def _linkziel(pfad, *, ziele=None):
    start, gesehen, tag = pfad, set(), None
    try:
        while True:
            try:
                tag = getattr(pfad.lstat(), "st_reparse_tag", 0)
                if pfad != start and ziele is not None:
                    ziele.add(pfad)
            except OSError:
                tag = None  # resolve prueft auch nicht direkt lesbare Komponenten.
            punkt = pfad
            if tag != LX_SYMLINK:
                try:
                    return pfad.resolve(strict=True)
                except FileNotFoundError:
                    return None
                except (OSError, RuntimeError, ValueError, TypeError):
                    # Nur nach resolve-Fehler schrittweise bis zum naechsten Link.
                    for punkt in (*reversed(pfad.parents), pfad):
                        info = punkt.lstat()
                        if verknuepfung(info):
                            tag = getattr(info, "st_reparse_tag", 0)
                            break
                    else:
                        raise ValueError(f"Kein lesbarer Link in {pfad}")
                    if tag == LX_SYMLINK and punkt != pfad:
                        raise ValueError(f"Linux-Verknuepfung mitten im Pfad: {punkt}")
            # 40 schrittweise gelesene Links laut Auftrag; Zwischenziele zaehlen.
            if pfad in gesehen or len(gesehen) >= 40:
                raise ValueError(f"Link-Schleife oder mehr als 40 Schritte: {pfad}")
            gesehen.add(pfad)
            ziel = _rohes_linkziel(punkt)
            if ziel is None:
                return None
            pfad = ziel / pfad.relative_to(punkt)
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        kennung = "unlesbar" if tag is None else f"0x{tag:08X}"
        raise LinkzielNichtPruefbar(pfad, f"Reparse-Kennung {kennung}: {exc}") from exc


def geheim(pfad):
    return any(t.startswith("." + "env") or t.endswith("." + "key")
               or t in tuple("." + n for n in ("ssh", "aws", "azure"))
               for t in Path(pfad).as_posix().lower().split("/"))


def verknuepfung(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _messdaten_ort(ordner, rel, *, nachweis=False, gruende=None):
    """lstat jedes Wegpunkts, einschliesslich Eltern der Wurzel."""
    ordner = Path(ordner).absolute()
    if Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise ValueError("kein relativer Unterpfad")
    ziel = ordner / rel
    for p in (*reversed(ziel.parents), ziel):
        info = p.lstat()
        grund = None
        if verknuepfung(info):
            grund = "Verknuepfung"
        elif stat.S_ISDIR(info.st_mode) and not nachweis:
            try:
                (p / "BEHALTEN").lstat()
            except FileNotFoundError:
                pass
            else:
                grund = "BEHALTEN"
        if grund:
            if gruende is not None:
                gruende.append(grund)
            return None
    return info


def lauf_kennung(rel):
    teile = Path(rel).as_posix().split("/")
    klein = [t.lower() for t in teile]
    if "messprotokoll" not in klein:
        return None
    for i in range(klein.index("messprotokoll") + 1, len(teile)):
        name = teile[i].removesuffix(".raeumen")
        if m := ZEIT.search(name):
            try:
                stempel_zeit(m[0])
            except ValueError:
                return None  # Unmoeglicher Stempel ist kein Lauf.
            art = "/".join(teile[:i] + [re.sub(r"-[0-9a-fA-F]{12}$", "", ZEIT.sub("*", name))])
            return "/".join(teile[:i+1]), art, m[0][:15].upper()
    return None


def stempel_zeit(stempel):
    return datetime.strptime(stempel[:15].upper(), "%Y%m%dT%H%M%S").replace(tzinfo=UTC).timestamp()


def geschuetzt(pfad):
    p = Path(pfad)
    return geheim(p) or p.suffix.lower() in SCHUTZ or p.name.lower().startswith(("ergebnis", "beleg", "lauf.json"))


def signatur(info):
    return (info.st_size, info.st_mtime_ns, info.st_dev, info.st_ino)


@dataclass
class Datei:
    pfad: Path
    rel: str
    info: object
    bytes: int
    lauf: str | None
    kopie: bool = False
    schutz: str | None = None
    projekt: Projekt | None = None


@dataclass
class Lauf:
    pfad: Path
    art: str
    stempel: str
    kennungen: set = field(default_factory=set)
    neu: float = 0
    fehler: str | None = None


def inventar(wurzel):
    """Reine Ordner-Lesung. Lesefehler wirft statt Teilvollstaendigkeit."""
    wurzel = Path(wurzel).absolute()
    dateien, laeufe, schutz = [], {}, []
    gruende = []
    info = _messdaten_ort(wurzel, ".", nachweis=True, gruende=gruende)
    if info is None:
        return [], {}, [{"pfad": str(wurzel), "grund": gruende[0]}]
    behalten = _messdaten_ort(wurzel, ".") is None
    if behalten:
        schutz.append({"pfad": str(wurzel), "grund": "BEHALTEN"})

    def besuchen(ort, rel, info, behalten, kopie, projekt=None):
        if verknuepfung(info):
            eintrag = {"pfad": str(ort), "grund": "Verknuepfung"}
            ziel = _linkziel(ort)
            if ziel is not None:
                eintrag["ziel"] = str(ziel)
            schutz.append(eintrag)
            return
        ordner = stat.S_ISDIR(info.st_mode)
        ordner_rel = rel if ordner else Path(rel).parent.as_posix()
        r = lauf_kennung(ordner_rel)
        if r and r[0] not in laeufe:
            laeufe[r[0]] = Lauf(wurzel / r[0], r[1], r[2], set(), stempel_zeit(r[2]))
        if r:
            laeufe[r[0]].kennungen.update(STEMPEL.findall(ordner_rel))
        if ordner:
            try:
                with os.scandir(ort) as it:
                    kinder = list(it)
            except FileNotFoundError:
                if r:
                    laeufe[r[0]].fehler = f"Beim Inventar verschwunden: {ort}"
                if projekt:
                    projekt.fehler = f"Beim Inventar verschwunden: {ort}"
                return
            originale = {k.name for k in kinder}
            arbeitsprojekt = (wurzel.name.lower() != "_runtime" and
                              rel.lower() in ("engine_unity", "engine_unreal"))
            art = projekt_art(ort, originale) if projekt is None and not arbeitsprojekt else None
            if art:
                einheiten = set(UNITY_CACHE if art == "unity" else UNREAL_CACHE) | {"Builds"}
                if art == "unreal" and "Source" in originale:
                    source_info = _messdaten_ort(ort, "Source", nachweis=True)
                    if source_info is not None and stat.S_ISDIR(source_info.st_mode):
                        einheiten.add("Binaries")
                projekt = Projekt(ort, art, einheiten)
            namen = {k.name.lower() for k in kinder}
            if not behalten and "behalten" in namen:
                schutz.append({"pfad": str(ort), "grund": "BEHALTEN"})
            behalten = behalten or "behalten" in namen
            kopie = kopie or bool(r and rel != r[0] and ("unityplayer.dll" in namen or
                (any(k.name.lower() == "engine" and k.is_dir(follow_symlinks=False)
                     and not verknuepfung(os.stat(k.path, follow_symlinks=False)) for k in kinder)
                 and any(n.endswith(".exe") for n in namen))))
            for kind in kinder:
                if kind.name == ".git" and projekt is None:
                    continue  # Im Probe-Projekt gilt das Alter fuer wirklich alle Dateien.
                kind_rel = kind.name if rel == "." else rel + "/" + kind.name
                try:
                    # Windows DirEntry.stat liefert st_dev/st_ino=0; fuer
                    # Dateistand und Hardlinks brauchen wir die echte Identitaet.
                    kind_info = (os.stat(kind.path, follow_symlinks=False) if os.name == "nt"
                                 else kind.stat(follow_symlinks=False))
                except FileNotFoundError:
                    if r:
                        laeufe[r[0]].fehler = f"Beim Inventar verschwunden: {kind.path}"
                    if projekt:
                        projekt.fehler = f"Beim Inventar verschwunden: {kind.path}"
                    continue
                besuchen(Path(kind.path), kind_rel, kind_info, behalten, kopie, projekt)
        elif stat.S_ISREG(info.st_mode):
            if r:
                l = laeufe[r[0]]
                l.neu = max(l.neu, info.st_mtime, getattr(info, "st_birthtime", info.st_ctime))
            if projekt:
                projekt.neu = max(projekt.neu, info.st_mtime, getattr(info, "st_birthtime", info.st_ctime))
            platz = belegter_platz(ort, info) if info.st_size >= MB or kopie or projekt else info.st_size
            dateien.append(Datei(ort, rel, info, platz, r[0] if r else None,
                                 kopie, "BEHALTEN" if behalten else None, projekt))
        elif projekt:
            schutz.append({"pfad": str(ort), "grund": "kein regulaerer Projektinhalt"})
    besuchen(wurzel, ".", info, behalten, False)
    return dateien, laeufe, schutz


def zwei_juengste(laeufe):
    arten = {}
    for pfad, l in laeufe.items():
        arten.setdefault(l.art, []).append((l.stempel, pfad))
    return {p for gruppe in arten.values() for _, p in sorted(gruppe)[-2:]}


@dataclass
class Belege:
    kennungen: set = field(default_factory=set)
    summen: set = field(default_factory=set)
    stand: float | None = None
    quellen: list = field(default_factory=list)
    arbeitsfehler: dict = field(default_factory=dict)
    linkziele: set = field(default_factory=set)
    schluessel: set = field(default_factory=set)
    _sortiert: list | None = field(default=None, init=False, repr=False)

    def lesen(self, text):
        for lesart in text_lesarten(text):
            self.kennungen.update(s.upper() for s in STEMPEL.findall(lesart))
            self.summen.update(h.lower() for h in HEX.findall(lesart))
            key = re.sub(r"[^a-z0-9]", "", lesart.lower())
            for m in re.finditer(r"runtime|messprotokoll", key):
                self.schluessel.add(key[m.start():m.start() + SCHLUESSEL_LAENGE])
        self._sortiert = None

    def ergaenzen(self, andere):
        self.kennungen.update(andere.kennungen)
        self.summen.update(andere.summen)
        self.schluessel.update(andere.schluessel)
        self._sortiert = None

    def projekt_genannt(self, projekt):
        keys = projekt_schluessel(projekt)
        if not keys or any(len(k) > SCHLUESSEL_LAENGE for k in keys):
            raise NichtPruefbar(f"Projekt-Schluessel nicht pruefbar: {projekt}")
        if self._sortiert is None:
            self._sortiert = sorted(self.schluessel)
        for key in keys:
            i = bisect_left(self._sortiert, key)
            if i < len(self._sortiert) and self._sortiert[i].startswith(key):
                return True
        return False

    def genannt(self, kennungen):
        return any(s.upper().startswith(k.upper()) for s in kennungen for k in self.kennungen)

    def hash_genannt(self, sha):
        return any(sha[:n].lower() in self.summen for n in range(12, 65))

    def daten(self):
        return {"kennungen": sorted({s.upper() for s in self.kennungen}),
                "summen": sorted({s.lower() for s in self.summen}),
                "stand": self.stand, "quellen": self.quellen,
                "arbeitsfehler": self.arbeitsfehler, "linkziele": sorted(map(str, self.linkziele)),
                "schluessel": sorted(self.schluessel)}

    @classmethod
    def aus_daten(cls, d):
        return cls({s.upper() for s in d["kennungen"]}, {s.lower() for s in d["summen"]}, d["stand"], d["quellen"],
                   dict(d.get("arbeitsfehler", {})), {Path(p) for p in d.get("linkziele", [])},
                   set(d["schluessel"]))


def _kommando(argv):
    p = subprocess.run(argv, capture_output=True, stdin=subprocess.DEVNULL, check=False,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if p.returncode:
        raise NichtPruefbar(f"{argv}: Exit {p.returncode}: {p.stderr.decode('utf-8', 'replace')}")
    return p.stdout


def git(repo, *args):
    # status darf den Index nicht auffrischen (Trockenlauf nur Cache-Schreiben).
    return _kommando(["git", "--no-optional-locks", "-C", str(repo), *args])


def gh_lesen(endpoint):
    # Externe Netzgrenze: am 2026-12-27 brach ein Lauf nach 76 Minuten
    # an einem einzigen TLS-Fehler ab (Auftrag #5401). Drei Wiederholungen,
    # 5/15/45 s = 65 s zusaetzliche Pausen; kein neues Abruf-Zeitlimit.
    pausen = (5, 15, 45)
    for versuch in range(len(pausen) + 1):
        try:
            roh = _kommando(["gh", "api", endpoint])
        except NichtPruefbar as exc:
            # Nur stderr klassifizieren, nicht einen zufaelligen URL-Teil.
            fehler = re.split(r": Exit \d+: ", str(exc), maxsplit=1)[-1].lower()
            status = re.findall(r"\bhttp\s+(\d{3})\b", fehler)
            dauerhaft = ("rate limit" in fehler or "rate-limit" in fehler
                         or any(s not in ("500", "502", "503", "504") for s in status))
            netzfehler = bool(status) or bool(re.search(
                r"\btimeout\b|\btimed out\b|\bdeadline exceeded\b|"
                r"\bconnection (?:was )?(?:reset|aborted|refused)\b|"
                r"\bconnection attempt failed\b|\berror connecting to\b|"
                r"\btls: handshake failure\b|"
                r"\bconnection was forcibly closed\b|\bactively refused it\b|"
                r"\bno such host\b|\bname resolution\b|\bname or service not known\b|"
                r"\bcould not resolve host\b|\beof\b|"
                r"\bgetaddrinfo\b|\bhost is unknown\b", fehler))
            if dauerhaft or not netzfehler or versuch == len(pausen):
                raise
            print(f"[FALLBACK_GH_RETRY] Wiederholung {versuch + 1}/3 "
                  f"nach {pausen[versuch]} s: {exc}", file=sys.stderr)
            time.sleep(pausen[versuch])
        else:
            # JSON-Fehler werden nicht wiederholt, auch bei Netzfehler-Worten.
            return json.loads(roh)


def _cache_lesen(pfad):
    # Cache ist nur Beschleunigung, niemals Voraussetzung einer Erlaubnis.
    try:
        d = json.loads(Path(pfad).read_text(encoding="utf-8"))
        if not isinstance(d, dict) or d.get("format") != CACHE_FORMAT:
            return {}
        for k in ("blobs", "kommentare", "pruefsummen"):
            if k in d and not isinstance(d[k], dict):
                return {}
        werte = [*d.get("blobs", {}).values(), *d.get("kommentare", {}).values()]
        if "belege" in d:
            werte.append(d["belege"])
        for b in werte:
            if (not isinstance(b, dict) or not isinstance(b.get("arbeitsfehler", {}), dict)
                    or any(not isinstance(k, str) or not isinstance(v, str)
                           for k, v in b.get("arbeitsfehler", {}).items())
                    or not isinstance(b.get("linkziele", []), list)
                    or any(not isinstance(p, str) or not Path(p).is_absolute() for p in b.get("linkziele", []))
                    or not isinstance(b["schluessel"], list)
                    or any(not isinstance(p, str) or not re.fullmatch(r"[a-z0-9]{1,160}", p)
                           for p in b["schluessel"])
                    or not isinstance(b["kennungen"], list)
                    or not isinstance(b["summen"], list) or not isinstance(b["quellen"], list)
                    or any(not isinstance(s, str) or not STEMPEL.fullmatch(s) for s in b["kennungen"])
                    or any(not isinstance(s, str) or not HEX.fullmatch(s) for s in b["summen"])
                    or (b["stand"] is not None and not isinstance(b["stand"], (int, float)))):
                return {}
        for key, b in d.get("kommentare", {}).items():
            if (not isinstance(b.get("vollstaendig"), bool)
                    or not isinstance(b.get("eintraege"), int) or b["eintraege"] < 0
                    or "fortsetzung" not in b):
                return {}  # Alter/defekter Quellcache: vollstaendig neu lesen.
            if b["vollstaendig"]:
                if (b["fortsetzung"] is not None
                        or (b["eintraege"] > 0 and b["stand"] is None)
                        or (b["eintraege"] == 0 and
                            (b.get("leer_geprueft") is not True or _nie_leer(key)))):
                    return {}
            elif (b["stand"] is not None or (b["fortsetzung"] is not None and
                    (not isinstance(b["fortsetzung"], str) or not re.fullmatch(
                        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", b["fortsetzung"])))):
                return {}
        if "belege" in d and any(not b["vollstaendig"] for b in d.get("kommentare", {}).values()):
            d.pop("belege")
        if any(not isinstance(h, str) or not re.fullmatch(r"[0-9a-f]{64}", h)
               for h in d.get("pruefsummen", {}).values()):
            return {}
        return d
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _nie_leer(key):
    """Gemessen nicht leere Quellen laut Nachbesserungsauftrag Punkt 5."""
    return key.endswith(("/kalter-stern/issues?state=all&",
                         "/kalter-stern/issues/comments?", "/RTS-BR/issues?state=all&"))


def _cache_schreiben(pfad, daten):
    if __package__:
        from .cockpit_erzeuger import json_schreiben
    else:
        from cockpit_erzeuger import json_schreiben
    json_schreiben(pfad, daten)


def _blobs(repo, kennungen):
    """Ein cat-file-Prozess; keine Shell, keine Groessen- oder Zeitabschneidung."""
    if not kennungen:
        return
    p = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL,
                         creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    try:
        for oid in kennungen:
            p.stdin.write(oid.encode("ascii") + b"\n")
            p.stdin.flush()
            kopf = p.stdout.readline().split()
            if len(kopf) != 3 or kopf[1] != b"blob" or kopf[0].decode() != oid:
                raise NichtPruefbar(f"Blob {oid} nicht lesbar: {kopf}")
            laenge = int(kopf[2])
            def bloecke(laenge=laenge, oid=oid):
                rest = laenge
                while rest:
                    data = p.stdout.read(min(BLOCK, rest))
                    if not data:
                        raise NichtPruefbar(f"Blob {oid} unvollstaendig")
                    rest -= len(data)
                    yield data
            # Der Konsument liest diesen Strom vollstaendig, bevor die
            # naechste Blob-Kopfzeile angefordert wird.
            yield oid, _text_bloecke(bloecke())
            if p.stdout.read(1) != b"\n":
                raise NichtPruefbar(f"Blob {oid} unvollstaendig")
        p.stdin.close()
        if p.wait() != 0:
            raise NichtPruefbar("cat-file fehlgeschlagen")
    finally:
        if not p.stdin.closed:
            p.stdin.close()
        p.stdout.close()
        if p.poll() is None:
            p.terminate()
            p.wait()


def _text_datei(pfad):
    if geheim(pfad):
        raise NichtPruefbar("Schluessel-Datei darf nicht gelesen werden")
    p = Path(pfad).absolute()
    if _messdaten_ort(p.parent, p.name, nachweis=True) is None:
        raise NichtPruefbar(f"Nachweis ist Verknuepfung: {p}")
    with p.open("rb") as f:
        yield from _text_bloecke(iter(lambda: f.read(BLOCK), b""))


def _medien_signatur(kopf):
    """Nur Inhalt, niemals Endung; nicht erkannte Daten bleiben Rohtext."""
    # GIF bleibt Rohtext; RIFF nur mit binaerem hoechstem Groessen-Byte.
    return (kopf.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"\x1a\x45\xdf\xa3"))
            or (len(kopf) >= 10 and kopf[:3] == b"ID3" and 2 <= kopf[3] <= 4
                and kopf[4] < 0xFF and kopf[5] & 0x0F == 0
                and all(b < 0x80 for b in kopf[6:10]))
            or (len(kopf) >= 8 and kopf[4:8] == b"ftyp" and kopf[0] == 0
                and int.from_bytes(kopf[:4], "big") >= 8)
            or (len(kopf) >= 14 and kopf[:6] == b"OggS\x00\x02" and kopf[6:14] == bytes(8))
            or (len(kopf) >= 12 and kopf[:4] == b"RIFF" and kopf[7] < 9
                and kopf[8:12] in (b"WAVE", b"WEBP"))
            or (len(kopf) >= 5 and kopf[:4] == b"fLaC" and kopf[4] & 0x7F == 0)
            or (len(kopf) >= 4 and kopf[0] == 0xFF and kopf[1] & 0xE0 == 0xE0
                and kopf[1] & 0x18 != 0x08 and kopf[1] & 0x06 == 0x02
                and kopf[2] & 0xF0 not in (0, 0xF0) and kopf[2] & 0x0C != 0x0C))


def _medien_text(bloecke):
    # 7 statt 12: kuerzester Schluessel-Anfang 'runtime' in Belege.lesen;
    # STEMPEL >=13 und HEX >=12. Stuecke niemals miteinander verschmelzen.
    muster = ((re.compile(rb"[ -~]+"), "ascii", 1),
              (re.compile(rb"(?:[ -~]\x00)+"), "utf-16-le", 2),
              (re.compile(rb"(?:\x00[ -~])+"), "utf-16-be", 2))
    reste = [b"", b"", b""]
    for block in bloecke:
        for i, (regex, encoding, breite) in enumerate(muster):
            daten = reste[i] + block
            reste[i] = b""
            for m in regex.finditer(daten):
                # Ein unvollstaendiges UTF-16-Zeichen kann am Rand folgen.
                if m.end() >= len(daten) - (breite - 1):
                    reste[i] = daten[m.start():]
                    break
                if len(m[0]) >= 7 * breite:
                    yield m[0].decode(encoding)
            else:
                # Moegliche erste Haelfte einer UTF-16-Code-Unit erhalten.
                if breite == 2:
                    reste[i] = daten[-1:]
    for daten, (regex, encoding, breite) in zip(reste, muster):
        for m in regex.finditer(daten):
            if len(m[0]) >= 7 * breite:
                yield m[0].decode(encoding)


def _text_bloecke(bloecke):
    """Git und Arbeitsdateien: Medien-Stuecke, sonst unveraenderter Rohkontext."""
    iterator = iter(bloecke)
    anfang, laenge = [], 0
    # 16 Bytes: alle Signaturen inkl. RIFF-Unterart; auch bei kurzen Reads.
    while laenge < 16:
        block = next(iterator, None)
        if block is None:
            break
        anfang.append(block)
        laenge += len(block)
    strom = chain(anfang, iterator)
    if _medien_signatur(b"".join(anfang)[:16]):
        yield from _medien_text(strom)
        return
    rest = ""
    for block in strom:
        roh = rest + block.decode("latin-1")
        yield roh  # Lesarten sofort je Block auswerten, nicht sammeln.
        # 2*512 Rohzeichen erhalten auch UTF-16 und Escapes am Blockrand.
        kompakt = re.sub(r"\x00{2,}", "\x00\x00", roh)
        rest = re.sub(r"[^a-zA-Z0-9%\\&#;\x00]+", "/", kompakt)[-2 * TEXT_UEBERLAPPUNG:]


def _fetch(repo):
    # Auftrag 4: hoechstens drei Wiederholungen, 0,2 s kurze Pause (BAUCH).
    # Nur konkurrierende Ref-Sperren; alle anderen Fehler sperren sofort.
    for versuch in range(4):
        try:
            return git(repo, "fetch", "origin")
        except NichtPruefbar as exc:
            text = str(exc).lower()
            ref_sperre = "cannot lock ref" in text and (
                "file exists" in text or ("is at" in text and "expected" in text)
                or "another git process" in text)
            if not ref_sperre or versuch == 3:
                raise
            time.sleep(0.2)


def belege_bauen(repos, arbeitsordner, cache, *, gh=gh_lesen, jetzt=None, speichern=None):
    """Auch direkte/Nachlese-Abbrueche sichern den unvollstaendigen Stand."""
    try:
        return _belege_bauen(repos, arbeitsordner, cache, gh=gh, jetzt=jetzt, speichern=speichern)
    except (OSError, ValueError, TypeError, KeyError, NichtPruefbar, KeyboardInterrupt, SystemExit):
        if speichern is not None:
            speichern()
        raise


def _belege_bauen(repos, arbeitsordner, cache, *, gh, jetzt, speichern):
    """Frische Quellen beider Repos. Jede gescheiterte Seite/Ref sperrt global.

    repos: [(lokaler Pfad, owner/repo)], arbeitsordner: betroffene Ticket-Repos.
    Aufrufer haelt lauf_sperre, auch fuer reine Cache-Schreiblaeufe.
    """
    jetzt = time.time() if jetzt is None else jetzt
    belege = Belege(stand=jetzt)
    cache.pop("belege", None)  # Ein abgebrochener Neuaufbau ist niemals vollstaendig.
    cache["format"] = CACHE_FORMAT
    blobcache = cache.setdefault("blobs", {})
    pfadnamen = {}
    def repo_lesen(repo, github):
        gesehen = pfadnamen.setdefault(Path(repo).absolute(), set())
        _fetch(repo)
        main = git(repo, "rev-parse", "--verify", "origin/main^{commit}").decode().strip()
        refs = {main, *git(repo, "for-each-ref", "--format=%(objectname)",
                          "--no-merged", main, "refs/heads", "refs/remotes/origin").decode().splitlines()}
        # Auch losgeloeste Arbeitsstaende und aeltere Stashes sind Belege.
        # Erst alle beweglichen Quellen als Commit-OIDs einfrieren, dann lesen.
        zusaetzlich = {zeile[5:].decode("ascii") for zeile in
                       git(repo, "worktree", "list", "--porcelain").splitlines()
                       if zeile.startswith(b"HEAD ")}
        if "refs/stash" in git(repo, "for-each-ref", "--format=%(refname)",
                               "refs/stash").decode().splitlines():
            stash = git(repo, "reflog", "show", "--format=%H", "refs/stash").decode().splitlines()
            if not stash:
                raise NichtPruefbar(f"Stash-Reflog nicht pruefbar: {repo}")
            zusaetzlich.update(stash)
            for oid in stash:
                # rev-list liefert nur vorhandene Eltern: ^2 ist der Index,
                # ^3 der Baum der unversionierten Dateien (stash -u/-a).
                eltern = git(repo, "rev-list", "--parents", "-n", "1", oid).decode().split()
                if not eltern or eltern[0] != oid or not 3 <= len(eltern) <= 4:
                    raise NichtPruefbar(f"Stash-Eltern nicht pruefbar: {repo}: {oid}")
                zusaetzlich.update(eltern[2:])
        for oid in sorted(zusaetzlich):
            if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", oid):
                raise NichtPruefbar(f"Ungueltige Commit-Kennung: {repo}: {oid!r}")
            if not oid.strip("0"):
                continue  # Ungeborener Worktree-HEAD enthaelt keinen Commit.
            commit = git(repo, "rev-parse", "--verify", f"{oid}^{{commit}}").decode().strip()
            if commit not in refs and git(repo, "rev-list", "-1", commit, "--not", main).strip():
                refs.add(commit)
        erlaubt = set()
        for ref in sorted(refs):
            for zeile in git(repo, "ls-tree", "-r", "-z", ref).split(b"\0"):
                if not zeile:
                    continue
                meta, name = zeile.split(b"\t", 1)
                _modus, art, oid = meta.decode().split()
                if art != "blob":
                    if art != "commit":
                        raise NichtPruefbar(f"Unbekannter Baum-Eintrag {ref}: {name!r}")
                    continue
                name = name.decode("utf-8", "surrogateescape")
                if not geheim(name):
                    erlaubt.add(oid)
                    if name not in gesehen:
                        gesehen.add(name)
                        # Pfadnamen belegen nur Laeufe, nie Projekt-Schluessel:
                        # versionierte Projektquellen schuetzen ihren Cache nicht.
                        belege.kennungen.update(s.upper() for s in STEMPEL.findall(name))
        # Ein erlaubter Name berechtigt zum Lesen dieses Inhalts. Blobs, die
        # ausschliesslich Schluessel-Namen tragen, werden niemals angefordert.
        fehlend = sorted(oid for oid in erlaubt if oid not in blobcache)
        for oid, bloecke in (_blobs(repo, fehlend) if fehlend else ()):
            b = Belege()
            for text in bloecke:
                b.lesen(text)
            blobcache[oid] = b.daten()
        for oid in erlaubt:
            b = Belege.aus_daten(blobcache[oid])
            belege.ergaenzen(b)
        belege.quellen.append({"repo": github, "refs": sorted(refs), "blobs": len(erlaubt)})
        if speichern is not None:
            speichern()
        cc = cache.setdefault("kommentare", {})
        for endpoint in ("issues/comments?", "pulls/comments?", "issues?state=all&"):
            key = github + "/" + endpoint
            alt = cc.get(key)
            b = Belege() if alt is None else Belege.aus_daten(alt)
            if alt is None:
                cursor = None  # Erstlesung ausdruecklich OHNE since.
            elif not alt["vollstaendig"]:
                cursor = alt["fortsetzung"]
            else:
                cursor = (None if alt["stand"] is None else
                          datetime.fromtimestamp(alt["stand"], UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
            anzahl = 0 if alt is None else alt["eintraege"]
            hoechster = None if alt is None else alt["stand"]
            # Unvollstaendige Quellen haben keinen stand, aber einen sicheren
            # Fortsetzungs-Cursor aus bereits gelesenen GitHub-Zeitstempeln.
            if cursor is not None and hoechster is None:
                hoechster = datetime.strptime(cursor, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).timestamp()
            # Schon vor dem ersten Aufruf unvollstaendig markieren. Ein Fehler
            # mitten im Abschnitt setzt beim letzten gesicherten Cursor fort.
            b.stand = None
            cc[key] = {**b.daten(), "vollstaendig": False,
                       "fortsetzung": cursor, "eintraege": anzahl}
            seiten, seite = 0, 1
            gesehen = set()
            while True:
                # Nie Offset-Pagination ueber verschiedene updated_at-Sekunden:
                # ein schon gelesener, geaenderter Eintrag verschiebt sonst Luecken.
                since = ""
                if cursor is not None:
                    seit = datetime.strptime(cursor, "%Y-%m-%dT%H:%M:%SZ") - timedelta(seconds=1)
                    since = "since=" + seit.strftime("%Y-%m-%dT%H:%M:%SZ") + "&"
                url = f"repos/{github}/{endpoint}{since}sort=updated&direction=asc&per_page=100&page={seite}"
                daten = gh(url)
                seiten += 1
                if not isinstance(daten, list) or any(not isinstance(x, dict) for x in daten):
                    raise NichtPruefbar(f"gh Seite unlesbar: {url}")
                anzahl += len(daten)
                for x in daten:
                    wert = x.get("updated_at")
                    if not isinstance(wert, str) or not re.fullmatch(
                            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", wert):
                        raise NichtPruefbar(f"gh updated_at fehlt/ungueltig: {url}")
                    try:
                        zeit = datetime.strptime(wert, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).timestamp()
                    except ValueError as exc:
                        raise NichtPruefbar(f"gh updated_at unlesbar: {url}: {wert}") from exc
                    hoechster = zeit if hoechster is None else max(hoechster, zeit)
                    b.lesen((x.get("title") or "") + "\n" + (x.get("body") or ""))
                fertig = len(daten) < 100
                if fertig:
                    if anzahl == 0:
                        # Auch nach gescheitertem Erstversuch und bei erlaubten
                        # leeren Folgelaeufen fehlt weiterhin ein Eintrags-Beweis.
                        gegen = gh(f"repos/{github}/{endpoint}per_page=100&page=1")
                        if not isinstance(gegen, list) or gegen:
                            raise NichtPruefbar(f"Erstlesung {github}: widerspruechlich leer ({endpoint})")
                        if _nie_leer(key):
                            raise NichtPruefbar(f"Issues/Kommentare Erstlesung {github}: 0 Eintraege ({endpoint})")
                    b.stand = hoechster
                    cc[key] = {**b.daten(), "vollstaendig": True, "fortsetzung": None,
                               "eintraege": anzahl, "leer_geprueft": anzahl == 0}
                else:
                    letzter = daten[-1].get("updated_at")
                    if (not isinstance(letzter, str) or not re.fullmatch(
                            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", letzter)):
                        raise NichtPruefbar(f"gh Abschnitt kommt nicht voran: {key}")
                    if cursor is None or letzter > cursor:
                        cursor, seite = letzter, 1
                        gesehen.clear()
                    else:
                        # Gleiche Sekunde oder volle Sekunden-Ueberlappung:
                        # Cursor behalten, bis eine Seite ihn ueberholt.
                        finger = json.dumps(daten, sort_keys=True)
                        if finger in gesehen:
                            raise NichtPruefbar(f"gh Abschnitt kommt nicht voran: {key}")
                        gesehen.add(finger)
                        seite += 1
                    cc[key] = {**b.daten(), "vollstaendig": False,
                               "fortsetzung": cursor, "eintraege": anzahl}
                if speichern is not None and (fertig or seiten % 20 == 0):
                    speichern()  # Auftrag: 20 Seiten, Quellenende; lauf sichert Abbruch.
                if fertig:
                    break
            belege.ergaenzen(b)
            belege.quellen.append({"quelle": key, "seiten": seiten, "stand": jetzt})
    for repo, github in repos:
        try:
            repo_lesen(repo, github)
        except (OSError, ValueError, NichtPruefbar) as exc:
            raise NichtPruefbar(f"Projekt/Repo {github}: Repo/Zugriff/Grundkopie pruefen: {exc}") from exc
    for repo in arbeitsordner:
        try:
            arbeitsbelege_lesen(repo, belege, pfadnamen=pfadnamen)
        except (OSError, ValueError, TypeError, NichtPruefbar) as exc:
            if not _quelle_vorhanden(repo):
                continue
            meldung = f"Arbeitsordner {repo}: {exc}"
            belege.arbeitsfehler[str(Path(repo).absolute())] = meldung
            belege.quellen.append({"arbeitsordner": str(repo), "status": meldung})
    cache["belege"] = belege.daten()
    return belege


def _quelle_vorhanden(pfad):
    """Fehlen nur nach frischer Elternliste glauben, nie bei Zugriffsausfall.

    Auch ein entfernter Ticket-Elternordner (_runtime als Quelle) kann fehlen.
    Eine Verknuepfung gilt als vorhanden; ihre Pruefung darf nicht entfallen.
    """
    p = Path(pfad).absolute()
    try:
        p.lstat()
        return True
    except FileNotFoundError:
        try:
            with os.scandir(p.parent) as it:
                vorhanden = any(k.name == p.name for k in it)
        except FileNotFoundError:
            if p.parent == p or _quelle_vorhanden(p.parent):
                raise NichtPruefbar(f"Eltern-Liste nicht pruefbar: {p}") from None
            return False
        if vorhanden:
            raise NichtPruefbar(f"Quelle nach Neulistung nicht lesbar: {p}") from None
        return False


def arbeitsbelege_lesen(repo, belege, *, alle=False, pfadnamen=None):
    """Status einmal neu lesen; Unter-Repos vollstaendig und rekursiv lesen.

    alle: versionierte UND nicht ignorierte unversionierte Dateien eines
    Unter-Repos, nicht nur dessen geaenderte Dateien.
    """
    repo = Path(repo).absolute()
    if not _quelle_vorhanden(repo):
        return
    if _messdaten_ort(repo.parent, repo.name, nachweis=True) is None:
        raise NichtPruefbar(f"Ticket-Wurzel ist Verknuepfung: {repo}")
    # Ein verwaister Steuerordner ist eine einfache Textquelle. Nur das
    # belegte Fehlen einer Git-Verbindung erlaubt diesen Weg, kein Git-Fehler.
    if not any(os.path.lexists(p / ".git") for p in (repo, *repo.parents)):
        def lesen(ort):
            for p in sorted(ort.iterdir()):
                if p.name in ("_runtime", ".git") or geheim(p):
                    continue
                info = _messdaten_ort(repo, p.relative_to(repo), nachweis=True)
                if info is None:
                    continue  # Linkziele prueft die globale Link-Lesung.
                if stat.S_ISDIR(info.st_mode):
                    lesen(p)
                elif stat.S_ISREG(info.st_mode):
                    for text in _text_datei(p):
                        belege.lesen(text)
                else:
                    raise NichtPruefbar(f"Arbeitsdatei kein lesbarer Text: {p}")
        if repo.name != "_runtime":
            lesen(repo)
        belege.quellen.append({"arbeitsordner": str(repo), "status": "ohne Git gelesen"})
        return
    arbeitswurzel = Path(git(repo, "rev-parse", "--show-toplevel").decode("utf-8").strip())
    pfadnamen = {} if pfadnamen is None else pfadnamen
    gesehen = pfadnamen.setdefault(arbeitswurzel.absolute(), set())
    for versuch in range(2):  # Auftrag: genau einmal frischen Status lesen.
        if alle:
            namen = git(repo, "ls-files", "-co", "--exclude-standard", "-z").split(b"\0")
            geloescht = set(git(repo, "ls-files", "-d", "-z").split(b"\0"))
            versioniert = set(git(repo, "ls-files", "--cached", "-z").decode("utf-8", "surrogateescape").split("\0"))
            status = [(b" D " if name in geloescht else b"?? ") + name
                      for name in dict.fromkeys(namen) if name]
        else:
            status = git(repo, "--no-optional-locks", "status", "--porcelain=v1", "-z", "--untracked-files=all").split(b"\0")
        i = 0
        try:
            ignorierte_reste = _restbelege_ignoriert(arbeitswurzel, status)
            while i < len(status):
                z = status[i]
                i += 1
                if not z:
                    continue
                code, name = z[:2].decode(), z[3:].decode("utf-8", "surrogateescape")
                if "R" in code or "C" in code:
                    i += 1
                # Lesbare Konflikt-Dateien sind Textquellen. Nur echte
                # Loeschungen (nicht UD/DU-Konflikte) haben keinen Inhalt.
                if geheim(name) or name in ignorierte_reste:
                    continue
                if (name not in gesehen and
                        (name in versioniert if alle else code[0] not in ("?", "!", " "))):
                    gesehen.add(name)
                    belege.kennungen.update(s.upper() for s in STEMPEL.findall(name))
                if code == "D " or (code[1] == "D" and code != "UD"):
                    continue  # Index-Pfad ist auch ohne Arbeitsdatei ein Beleg.
                p = arbeitswurzel / name.rstrip("/")
                if code in ("UD", "DU"):
                    try:
                        p.lstat()
                    except FileNotFoundError:
                        continue  # Konflikt ohne Arbeitsinhalt ist kein Lesefehler.
                info = _messdaten_ort(arbeitswurzel, p.relative_to(arbeitswurzel), nachweis=True)
                if info is None:
                    continue  # Kein Link-Inhalt; Ziel schuetzt die Link-Lesung.
                if stat.S_ISDIR(info.st_mode):
                    arbeitsbelege_lesen(p, belege, alle=True, pfadnamen=pfadnamen)
                elif stat.S_ISREG(info.st_mode):
                    for text in _text_datei(p):
                        belege.lesen(text)
                else:
                    raise NichtPruefbar(f"Arbeitsdatei kein lesbarer Text: {p}")
            break
        except FileNotFoundError as exc:
            if versuch:
                raise NichtPruefbar(f"Arbeitsdatei verschwunden nach Status-Neulesung: {exc}") from exc
    belege.quellen.append({"arbeitsordner": str(repo), "status": "gelesen"})


def linkziele_lesen(wurzeln, *, ziele=None, fehler=None):
    """Ziele sofort sammeln; Fehler je Pfad, danach Geschwister weiterlesen."""
    ziele = set() if ziele is None else ziele
    meldungen = [] if fehler is None else fehler
    def besuchen(p, erneut=False):
        try:
            info = p.lstat()
            if verknuepfung(info):
                ziel = _linkziel(p, ziele=ziele)
                if ziel is not None:
                    ziele.add(ziel)
            elif stat.S_ISDIR(info.st_mode) and p.name != ".git":
                with os.scandir(p) as it:
                    for k in it:
                        besuchen(Path(k.path))
        except (OSError, ValueError, TypeError, NichtPruefbar) as exc:
            if isinstance(exc, FileNotFoundError) and not erneut:
                # Ein Wettlauf ist kein bleibender Lesefehler. Nur eine
                # frische Eltern-Liste darf das Verschwinden bestaetigen.
                try:
                    if not _quelle_vorhanden(p):
                        return
                    besuchen(p, erneut=True)
                    return
                except (OSError, ValueError, TypeError, NichtPruefbar) as neu:
                    exc = neu
            # Rohes Ziel schuetzt auch ohne strikte Aufloesung bekannte Pfade.
            if isinstance(exc, LinkzielNichtPruefbar) and exc.ziel is not None:
                ziele.add(exc.ziel)
            # Auch ein verschwundener Ordner kann zuvor Links enthalten haben.
            meldungen.append(f"Link-Lesung unvollstaendig: {p}: {exc}")
    for wurzel in wurzeln:
        p = Path(wurzel)
        besuchen(p)
        try:
            if not _quelle_vorhanden(p):
                continue
            if _messdaten_ort(p.parent, p.name, nachweis=True) is None:
                meldungen.append(f"Link-Lesung unvollstaendig: Ticket-Wurzel ist Verknuepfung: {p}")
        except (OSError, ValueError, TypeError, NichtPruefbar) as exc:
            meldungen.append(f"Link-Lesung unvollstaendig: {p}: {exc}")
    if fehler is None and meldungen:
        raise NichtPruefbar("; ".join(meldungen))
    return ziele


def pruefsumme(pfad, info, cache, *, nur_cache=False):
    if geheim(pfad):
        raise NichtPruefbar("Schluessel-Datei nie lesen")
    key = json.dumps([str(Path(pfad).absolute()), *signatur(info)])
    summen = cache.get("pruefsummen", {}) if nur_cache else cache.setdefault("pruefsummen", {})
    if key in summen:
        return summen[key]
    if nur_cache:
        return None
    if _messdaten_ort(Path(pfad).parent, Path(pfad).name) is None:
        raise NichtPruefbar(f"Pfad gesperrt: {pfad}")
    h = hashlib.sha256()
    with Path(pfad).open("rb") as f:
        if signatur(os.fstat(f.fileno())) != signatur(info):
            raise NichtPruefbar(f"Datei vor Hash geaendert: {pfad}")
        while block := f.read(BLOCK):
            h.update(block)
        if signatur(os.fstat(f.fileno())) != signatur(info):
            raise NichtPruefbar(f"Datei beim Hash geaendert: {pfad}")
    summen[key] = h.hexdigest()
    return h.hexdigest()


def prozess_schnappschuss():
    """Feldrechte zaehlen; offene Dateien sichert das Umbenennen ab."""
    import psutil
    result = []
    try:
        for p in psutil.process_iter():
            try:
                name = p.name()
                pfade, nicht_lesbar = [], False
                arbeitsordner = None
                for index, feld in enumerate((p.cwd, p.exe, p.cmdline)):
                    try:
                        wert = feld()
                        if index == 0:
                            arbeitsordner = wert
                        pfade.extend(wert if isinstance(wert, list) else [wert])
                    except psutil.AccessDenied:
                        nicht_lesbar = True
                result.append({"name": name, "pfade": pfade, "arbeitsordner": arbeitsordner,
                               "nicht_lesbar": nicht_lesbar})
            except (psutil.NoSuchProcess, psutil.ZombieProcess):
                continue
            except (psutil.Error, OSError) as exc:
                raise NichtPruefbar(f"Prozess-Liste PID {p.pid}: {exc}") from exc
    except (psutil.Error, OSError) as exc:
        raise NichtPruefbar(f"Prozess-Liste unlesbar: {exc}") from exc
    return result


def _nennt(prozess, pfad):
    # Auch Pfade in --output=... und in gequoteten Argumenten erkennen.
    basis = str(Path(pfad).absolute()).replace("\\", "/").casefold().rstrip("/")
    muster = re.compile(re.escape(basis) + r"(?=$|[^\w.\-\u0080-\uffff])")
    for arg in prozess["pfade"]:
        text = str(arg).replace("\\", "/")
        if muster.search(text.casefold()):
            return True
        cwd = prozess.get("arbeitsordner")
        if cwd is not None:
            # Ein cmdline-Element ist ein Argument, kein Shell-Befehl. Auch
            # --output=relativ und gequotete Werte gegen das echte cwd lesen.
            relativ = text.partition("=")[2] if "=" in text else text
            relativ = relativ.strip("\"'")
            if relativ and not Path(relativ).is_absolute():
                absolut = os.path.abspath(Path(cwd) / relativ).replace("\\", "/")
                if muster.search(absolut.casefold()):
                    return True
    return False


def _projektname(ws):
    try:
        fremd = Path(wurzeln.systemorte().fremd_ordner).absolute()
        namen = {Path(w).parent.name for w in ws
                 if Path(w).absolute().parent.parent == fremd}
    except (OSError, ValueError, TypeError, AttributeError, wurzeln.WurzelFehler):
        return None
    if len(namen) == 1:
        return namen.pop()
    return None


def engine_haelt(prozesse, wurzeln, projekt=None):
    projekt = _projektname(wurzeln) if projekt is None else projekt
    namen = () if projekt is None else (projekt.casefold(), projekt.replace("-", "").casefold())
    return any((p["name"].casefold().startswith(namen)
                or re.match(r"(?i)^(unity\.exe$|unrealeditor|unrealbuildtool|rts-br|rtsbr)", p["name"])
                or (re.fullmatch(r"(?i)dotnet(?:\.exe)?", p["name"])
                    and (p.get("nicht_lesbar", False) or any(
                        re.search(r"(?i)(?:unrealbuildtool|automationtool)\.dll", str(a))
                        for a in p["pfade"]))))
               and (p.get("nicht_lesbar", False) or any(_nennt(p, w) for w in wurzeln)) for p in prozesse)


def _snapshot(wurzel):
    """Alle Eintraege ohne Linkziel; neue Dateien/BEHALTEN werden dadurch sichtbar."""
    wurzel = Path(wurzel).absolute()
    wurzel_info = _messdaten_ort(wurzel, ".", nachweis=True)
    if wurzel_info is None:
        raise NichtPruefbar(f"Snapshot-Wurzel hinter Verknuepfung: {wurzel}")
    result = {}
    def besuchen(p, info):
        rel = p.relative_to(wurzel).as_posix()
        if verknuepfung(info):
            result[rel] = ("link",)
            return
        if stat.S_ISDIR(info.st_mode):
            result[rel] = ("dir", info.st_mtime_ns, info.st_ino)
            for k in sorted(p.iterdir()):
                besuchen(k, k.lstat())
        else:
            result[rel] = signatur(info)
    besuchen(wurzel, wurzel_info)
    return result


def ignorierte_dateien(wurzel):
    ignoriert = set(git(wurzel, "ls-files", "--others", "--ignored", "--exclude-standard", "-z").decode("utf-8", "surrogateescape").split("\0"))
    versioniert = set(git(wurzel, "ls-files", "--cached", "-z").decode("utf-8", "surrogateescape").split("\0"))
    return ignoriert - versioniert - {""}


def _restbelege_ignoriert(wurzel, status):
    """Erkannte Probe-Einheiten schuetzen sich nicht durch ignorierte Reste.

    Ignore gebuendelt je Einheit pruefen; unbekannte/nicht ignorierte und
    versionierte Inhalte bleiben Belegquellen. Fehler sind keine Erlaubnis.
    """
    einheiten = {}
    i = 0
    while i < len(status):
        z = status[i]
        i += 1
        if len(z) < 4:
            continue
        code, name = z[:2].decode(), z[3:].decode("utf-8", "surrogateescape")
        if "R" in code or "C" in code:
            i += 1
        if geheim(name) or code == "D " or (code[1] == "D" and code != "UD"):
            continue
        p = wurzel / name.rstrip("/")
        for einheit in p.parents:
            if einheit == wurzel:
                break
            if einheit.suffix not in (".weg", ".raeumen"):
                continue
            info = _messdaten_ort(wurzel, einheit.relative_to(wurzel), nachweis=True)
            if info is None or not stat.S_ISDIR(info.st_mode):
                continue
            projekt = einheit.parent
            namen = {k.name for k in projekt.iterdir()}
            art = projekt_art(projekt, namen)
            erlaubt = set(UNITY_CACHE if art == "unity" else UNREAL_CACHE) | {"Builds"}
            if art == "unreal" and "Source" in namen:
                source = _messdaten_ort(projekt, "Source", nachweis=True)
                if source is not None and stat.S_ISDIR(source.st_mode):
                    erlaubt.add("Binaries")
            if art and einheit.stem in erlaubt:
                einheiten.setdefault(einheit, []).append(name)
            break
    return set().union(*(_weg_ignoriert(wurzel, e, rels) for e, rels in einheiten.items()))


def _weg_ignoriert(wurzel, einheit, rels):
    """Nur erkannte Reste: Ignore am Originalnamen, Index an beiden Namen."""
    if einheit.suffix not in (".weg", ".raeumen") or not rels:
        return set()
    original = einheit.with_name(einheit.stem)
    paare = {str((original / (wurzel / rel).relative_to(einheit)).relative_to(wurzel).as_posix()): rel
             for rel in rels}
    p = subprocess.run(["git", "--no-optional-locks", "-C", str(wurzel),
                        "check-ignore", "--no-index", "-z", "--stdin"],
                       input=("\0".join(paare) + "\0").encode("utf-8", "surrogateescape"),
                       capture_output=True, check=False,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if p.returncode not in (0, 1):
        raise NichtPruefbar(f"Ignore-Pruefung Restcache: {p.stderr!r}")
    versioniert = set(git(wurzel, "ls-files", "--cached", "-z").decode("utf-8", "surrogateescape").split("\0"))
    return {paare[n] for n in p.stdout.decode("utf-8", "surrogateescape").split("\0")
            if n and n not in versioniert and paare[n] not in versioniert}


def _projekt_snapshot(projekt, *, alt=None, neu=None):
    """E3a-Snapshot, Rename-Pfad normalisiert. Verzeichniszeiten aendern wir
    selbst; Eintragsnamen und Identitaeten sowie alle Dateistaende bleiben strikt.
    """
    result = {}
    for rel, wert in _snapshot(Path(projekt)).items():
        if neu is not None:
            nr = Path(neu).relative_to(projekt).as_posix()
            ar = Path(alt).relative_to(projekt).as_posix()
            if rel == nr or rel.startswith(nr + "/"):
                rel = ar + rel[len(nr):]
        result[rel] = ("dir", wert[2]) if wert[0] == "dir" else wert
    return result


def _unity_lock_pruefen(projekt, *, alt=None, neu=None):
    p = Path(projekt) / "Temp/UnityLockfile"
    if alt is not None and p.is_relative_to(alt):
        p = Path(neu) / p.relative_to(alt)
    try:
        info = _messdaten_ort(p.parent.parent, p.relative_to(p.parent.parent), nachweis=True)
    except FileNotFoundError:
        return
    if info is None or not stat.S_ISREG(info.st_mode):
        raise NichtPruefbar("UnityLockfile nicht pruefbar")
    # Bestehende Datei nur lesend oeffnen, nie anlegen oder Inhalt lesen.
    # Windows-Sharing-Verletzung und jede fehlende Sperrpruefung sperren.
    with p.open("rb") as f:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBRLCK, 1)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _e3b_auswahl(result, wurzel, ds, ls, schutz, ignoriert, belege, cache,
                  *, jetzt, prozesse, nur_cache, pfade, zaehlen):
    gruppen = {}
    for d in ds:
        if d.projekt:
            gruppen.setdefault(d.projekt.pfad, []).append(d)
    juengste = zwei_juengste(ls)
    versioniert = set(git(wurzel, "ls-files", "--cached", "-z").decode("utf-8", "surrogateescape").split("\0")) if gruppen else set()
    for projekt, alle in gruppen.items():
        pr = alle[0].projekt
        grund = pr.fehler
        try:
            if belege.projekt_genannt(projekt):
                grund = "Projekt genannt"
        except NichtPruefbar as exc:
            grund = str(exc)
        if jetzt - pr.neu <= TAG:
            grund = "Projekt unter 24 h"
        if any(_nennt(p, projekt) for p in prozesse):
            grund = "Projekt-Halter"
        laeufe = {d.lauf for d in alle if d.lauf is not None}
        for name in laeufe:
            l = ls[name]
            if (l.fehler or jetzt - l.neu <= TAG or name in juengste or belege.genannt(l.kennungen)
                    or any(_nennt(p, l.pfad) for p in prozesse)):
                grund = "Projekt in geschuetztem Lauf"
        projektstand = {}
        if grund is None:
            try:
                _unity_lock_pruefen(projekt)
                projektstand = _projekt_snapshot(projekt)
            except (OSError, NichtPruefbar) as exc:
                grund = f"Projekt nicht pruefbar: {exc}"
        einheiten = {}
        for d in alle:
            rel = d.pfad.relative_to(projekt)
            name = rel.parts[0]
            # .weg ist ausschliesslich ein begonnener reiner Cache, nie Builds.
            basis = name.removesuffix(".weg")
            if len(rel.parts) > 1 and (name in pr.einheiten or
                    (name.endswith(".weg") and basis in pr.einheiten and basis != "Builds")):
                einheiten.setdefault(projekt / name, []).append(d)
        # Auch nach Abbruch zwischen letzter unlink-Datei und rmdir muss ein
        # leerer .weg-Rest im naechsten freigegebenen Lauf zu Ende gehen.
        for name in pr.einheiten - {"Builds"}:
            rest = projekt / (name + ".weg")
            if os.path.lexists(rest):
                einheiten.setdefault(rest, [])
        for einheit, dateien in einheiten.items():
            rein = einheit.name != "Builds"
            if einheit.name.endswith(".weg"):
                ignoriert.difference_update(d.rel for d in dateien)
                ignoriert.update(_weg_ignoriert(wurzel, einheit, [d.rel for d in dateien]))
            g = grund
            if pfade is not None and wurzel.name != "_runtime" and not any(
                    einheit.relative_to(wurzel).as_posix().casefold() == p.casefold() or
                    einheit.relative_to(wurzel).as_posix().casefold().startswith(p.casefold() + "/") for p in pfade):
                g = "ausserhalb Auswahl"
            if einheit.name.endswith(".raeumen") or os.path.lexists(einheit.with_name(einheit.name + ".raeumen")):
                g = "Wiederanlauf-Konflikt"
            if any((Path(s["pfad"]) == einheit or Path(s["pfad"]).is_relative_to(einheit)
                    or einheit.is_relative_to(Path(s["pfad"]))) for s in schutz):
                g = "BEHALTEN/Verknuepfung"
            if any(z == einheit or z.is_relative_to(einheit) or einheit.is_relative_to(z) for z in belege.linkziele):
                g = "Verknuepfungsziel"
            if rein and (any(d.rel not in ignoriert or d.schutz or geheim(d.pfad) for d in dateien)
                         or any(n and (wurzel / n).is_relative_to(einheit) for n in versioniert)):
                g = "nicht ignoriert/versioniert/BEHALTEN"
            if g:
                for d in dateien:
                    zaehlen(g, d)
                continue
            key = str(einheit)
            try:
                snapshot = _snapshot(einheit)
                result["einheiten"][key] = {"snapshot": snapshot, "wurzel": str(wurzel),
                    "projekt": str(projekt), "projektstand": projektstand, "rein": rein,
                    "kennungen": {k for name in laeufe for k in ls[name].kennungen}}
                for d in dateien:
                    if (not rein and (d.rel not in ignoriert or d.schutz or geheim(d.pfad)
                            or geschuetzt(d.pfad) or d.pfad.suffix.lower() in BUILD_SCHUTZ)):
                        zaehlen("Build-Dateischutz", d)
                        continue
                    if signatur(d.pfad.lstat()) != signatur(d.info):
                        raise NichtPruefbar(f"Dateistand seit Inventar geaendert: {d.pfad}")
                    sha = None if rein else (hashlib.sha256(b"").hexdigest() if d.info.st_size == 0 else
                        pruefsumme(d.pfad, d.info, cache, nur_cache=nur_cache))
                    if d.info.st_size and sha and belege.hash_genannt(sha):
                        zaehlen("Pruefsumme genannt", d)
                        continue
                    result["entfernbar"].append({"pfad": str(d.pfad), "rel": d.rel, "einheit": key,
                        "bytes": d.bytes, "logische_bytes": d.info.st_size, "sha256": sha,
                        "signatur": signatur(d.info), "grund": "c Zwischenspeicher" if rein else "c Build"})
            except (OSError, ValueError, NichtPruefbar) as exc:
                result["fehler"].append(f"Einheit {key}: {exc}")
                result["einheiten"][key] = {"gesperrt": True}


def _mengen(result):
    """E3b je Einheit statt je Datei, E3a getrennt; Protokoll bleibt dateiweise."""
    gruppen = {}
    for d in result["entfernbar"]:
        if d["grund"].startswith("c "):
            g = gruppen.setdefault(d["einheit"], {"pfad": d["einheit"], "grund": d["grund"],
                "anzahl": 0, "bytes": 0, "logische_bytes": 0})
            g["anzahl"] += 1
            g["bytes"] += d["bytes"]
            g["logische_bytes"] += d["logische_bytes"]
    result["e3b"] = list(gruppen.values())
    result["e3a"] = {"anzahl": sum(not d["grund"].startswith("c ") for d in result["entfernbar"]),
                     "bytes": sum(d["bytes"] for d in result["entfernbar"] if not d["grund"].startswith("c "))}


def auswahl(nr, wurzeln, belege, cache, *, jetzt=None, prozesse=None, nur_cache=False, pfade=None,
            projekt=None):
    """Eine feste Liste je Projekt-Ticket; nur_cache hasht und schreibt niemals."""
    if not str(nr).isdigit():
        raise ValueError("Ticket braucht Nummer, nie _haupt")
    jetzt = time.time() if jetzt is None else jetzt
    wurzeln = [Path(w).absolute() for w in wurzeln]
    projekt = _projektname(wurzeln) if projekt is None else projekt
    result = {"projekt": projekt, "nr": str(nr), "entfernbar": [], "schutz": {}, "fehler": [], "einheiten": {},
              "uebersprungen": [], "obergrenze": nur_cache, "beleg_stand": belege.stand,
              "wurzeln": [str(w) for w in wurzeln], "anzahl": 0, "bytes": 0,
              "prozess_nicht_lesbar": 0, "e3b": [], "e3a": {"anzahl": 0, "bytes": 0}}
    def zaehlen(grund, d):
        gruppe = result["schutz"].setdefault(grund, {"anzahl": 0, "bytes": 0, "logische_bytes": 0})
        gruppe["anzahl"] += 1
        gruppe["bytes"] += d.bytes
        gruppe["logische_bytes"] += d.info.st_size
    try:
        prozesse = prozess_schnappschuss() if prozesse is None else prozesse
        result["prozess_nicht_lesbar"] = sum(bool(p.get("nicht_lesbar", False)) for p in prozesse)
        fehler = [f"Arbeitsdateien {w}: {grund}" for w, grund in belege.arbeitsfehler.items()]
        if fehler:
            result["fehler"].extend(fehler)
            return result
        if engine_haelt(prozesse, wurzeln, projekt):
            result["uebersprungen"].append("Engine im Ticket")
            return result
        inventare = []
        for wurzel in wurzeln:
            if not _quelle_vorhanden(wurzel):
                continue
            # Nur belegtes Fehlen der Git-Verbindung ueberspringen. Ein
            # vorhandenes, aber defektes Git bleibt ein Prueffehler.
            if not any(os.path.lexists(p / ".git") for p in (wurzel, *wurzel.parents)):
                result["uebersprungen"].append({"pfad": str(wurzel), "grund": "ohne Git-Verbindung"})
                continue
            # Git-Auswahl vor Inventar; alle Linkziele vor Dateiauswahl kennen.
            try:
                ignoriert = ignorierte_dateien(wurzel)
                ds, ls, schutz = inventar(wurzel)
            except (OSError, ValueError, TypeError, NichtPruefbar) as exc:
                # Auch ValueError/TypeError nur bei bestaetigtem Fehlen
                # uebergehen; vorhandene, unlesbare Ordner sperren weiterhin.
                if not _quelle_vorhanden(wurzel):
                    continue
                raise NichtPruefbar(f"Ticket-/Steuer-Ordner {wurzel}: {exc}") from exc
            inventare.append((wurzel, ignoriert, ds, ls, schutz))
            belege.linkziele.update(Path(s["ziel"]) for s in schutz if "ziel" in s)
        for wurzel, ignoriert, ds, ls, schutz in inventare:
            # Oeffentlicher Listen-Vertrag bleibt pfad/grund; Ziel-Metadaten
            # sind bereits ticketuebergreifend im Beleg-Schutz enthalten.
            result["uebersprungen"].extend({k: v for k, v in s.items() if k != "ziel"} for s in schutz)
            juengste = zwei_juengste(ls)
            def grund(d, ignoriert=ignoriert, ls=ls, juengste=juengste, wurzel=wurzel):
                if any(d.pfad == ziel or d.pfad.is_relative_to(ziel) for ziel in belege.linkziele):
                    return "Verknuepfungsziel"
                if pfade is not None and wurzel.name != "_runtime" and not any(d.rel.casefold() == p.casefold() or d.rel.casefold().startswith(p.casefold() + "/") for p in pfade):
                    return "ausserhalb Auswahl"
                if d.rel not in ignoriert:
                    return "nicht ignoriert/versioniert"
                if d.info.st_size < MB and not d.kopie:
                    return "unter 10 MB"
                if d.schutz:
                    return d.schutz
                if d.lauf is None:
                    return "in keinem Lauf"
                l = ls[d.lauf]
                if l.pfad.name.endswith(".raeumen") or os.path.lexists(l.pfad.with_name(l.pfad.name + ".raeumen")):
                    return "Wiederanlauf-Konflikt"
                if jetzt - l.neu <= TAG:
                    return "unter 24 h"
                if d.lauf in juengste:
                    return "zwei juengste je Art"
                if belege.genannt(l.kennungen):
                    return "Lauf-Kennung genannt"
                if any(_nennt(p, l.pfad) for p in prozesse):
                    return "Halter"
                if geschuetzt(d.pfad):
                    return "Ergebnis/Bild/Quelle"
                return None
            for lauf in ls.values():
                if lauf.fehler:
                    result["fehler"].append(lauf.fehler)
                    result["einheiten"][str(lauf.pfad)] = {"gesperrt": True}
            _e3b_auswahl(result, wurzel, ds, ls, schutz, ignoriert, belege, cache,
                jetzt=jetzt, prozesse=prozesse, nur_cache=nur_cache, pfade=pfade, zaehlen=zaehlen)
            for d in ds:
                if d.projekt:
                    continue  # E3b hat abschliessende Einheiten; Projektquellen bleiben.
                g = grund(d)
                if g:
                    zaehlen(g, d)
                    continue
                l = ls[d.lauf]
                key = str(l.pfad)
                if result["einheiten"].get(key, {}).get("gesperrt", False):
                    continue
                try:
                    if signatur(d.pfad.lstat()) != signatur(d.info):
                        raise NichtPruefbar(f"Dateistand seit Inventar geaendert: {d.pfad}")
                    sha = pruefsumme(d.pfad, d.info, cache, nur_cache=nur_cache)
                    if sha is not None and belege.hash_genannt(sha):
                        zaehlen("Pruefsumme genannt", d)
                        continue
                    if key not in result["einheiten"]:
                        result["einheiten"][key] = {"snapshot": _snapshot(l.pfad), "wurzel": str(wurzel),
                                                     "kennungen": set(l.kennungen)}
                    result["entfernbar"].append({"pfad": str(d.pfad), "rel": d.rel, "einheit": key,
                        "bytes": d.bytes, "logische_bytes": d.info.st_size, "sha256": sha,
                        "signatur": signatur(d.info), "grund": "b Spielkopie" if d.kopie else "a Rohdatei"})
                except (OSError, ValueError, NichtPruefbar) as exc:
                    result["fehler"].append(f"Einheit {key}: {exc}")
                    result["einheiten"][key] = {"gesperrt": True}
            # Ein unlesbarer Hash sperrt die gesamte Einheit, nicht nur diese Datei.
            result["entfernbar"] = [d for d in result["entfernbar"]
                                    if not result["einheiten"][d["einheit"]].get("gesperrt", False)]
    except (OSError, ValueError, TypeError, NichtPruefbar) as exc:
        result["fehler"].append(f"Ticket-/Steuer-Ordner {', '.join(map(str, wurzeln))}: {exc}")
        result["entfernbar"] = []
    # Frei wird ein Datei-Inhalt erst mit dem letzten Hardlink. Nur die feste
    # Auswahl zaehlt; ein Link in einem geschuetzten Lauf gibt keinen Platz frei.
    links = {}
    for d in result["entfernbar"]:
        ident = tuple(d["signatur"][2:])
        links.setdefault(ident, []).append(d)
    for gruppe in links.values():
        try:
            for d in gruppe:
                info = Path(d["pfad"]).lstat()
                if signatur(info) != tuple(d["signatur"]):
                    raise NichtPruefbar("Hardlink-Dateistand seit Auswahl geaendert")
            if info.st_nlink > len(gruppe):
                for d in gruppe:
                    d["bytes"] = 0
            else:
                for d in gruppe[1:]:
                    d["bytes"] = 0
        except (OSError, NichtPruefbar) as exc:
            result["fehler"].append(str(exc))
            for d in gruppe:
                result["einheiten"][d["einheit"]] = {"gesperrt": True}
    result["entfernbar"] = [d for d in result["entfernbar"]
                            if not result["einheiten"][d["einheit"]].get("gesperrt", False)]
    result["anzahl"] = len(result["entfernbar"])
    result["bytes"] = sum(d["bytes"] for d in result["entfernbar"])
    _mengen(result)
    return result


def freigabe_ort_fehler(orte):
    """Ein gemeinsamer Orts-Guard fuer Loeschen, Wiederanlauf und Landung."""
    m1 = next((o for o in orte if o["id"] == "M1"), None)
    if m1 is None:
        return None
    freigegeben = m1.get("wurzel")
    ziel, dach = "nicht pruefbar", "nicht pruefbar"
    solldach = "<Elternordner von fremd_ordner>/Bau_System.worktrees (nicht pruefbar)"
    def normal(p):
        p = os.fspath(p).replace("\\", "/")
        if not p or not ntpath.isabs(p):
            raise ValueError("kein absoluter Ort")
        return ntpath.normpath(p).casefold()
    try:
        orte_system = wurzeln.systemorte()
        fremd = ntpath.normpath(os.fspath(orte_system.fremd_ordner))
        ziel = ntpath.join(fremd, "RTS-BR")
        dach = os.fspath(orte_system.arbeitsordner_dach)
        solldach = ntpath.join(ntpath.dirname(fremd), "Bau_System.worktrees")
        if normal(freigegeben) in (normal(ziel), normal(fremd)) and normal(dach) == normal(solldach):
            return None
        ursache = "Abweichung"
    except (OSError, ValueError, TypeError, AttributeError, wurzeln.WurzelFehler) as exc:
        ursache = str(exc)
    return (f"M1-Wurzel: {freigegeben}; Ziel: {ziel}; "
            f"Steuer-Dach: {dach}; freigegebenes Dach: {solldach}; {ursache}")


def freigegeben(orte, kern):
    return (kern and any(o["id"] == "M1" and o["stellung"] == "raeumen"
                        and isinstance(o.get("go"), str) and o["go"].strip()
                        and o["mechanik"] == "messdaten" for o in orte)
            and freigabe_ort_fehler(orte) is None)


def projekt_freigegeben(orte, kern, projekt):
    """Ein Umfangsentscheid fuer jeden Loesch-/Rename-/Startweg."""
    if not freigegeben(orte, kern) or projekt is None or projekt.casefold() == "kalter-stern":
        return False
    try:
        m1 = next(o for o in orte if o["id"] == "M1")
        fremd = os.fspath(wurzeln.systemorte().fremd_ordner)
        def normal(p):
            return ntpath.normpath(os.fspath(p)).casefold()
        return (normal(m1["wurzel"]) == normal(fremd)
                or (projekt.casefold() == "rts-br"
                    and normal(m1["wurzel"]) == normal(ntpath.join(fremd, "RTS-BR"))))
    except (OSError, ValueError, TypeError, AttributeError, wurzeln.WurzelFehler):
        return False


class ProtokollFehler(RuntimeError):
    """Pflichtprotokoll ausgefallen: ganze Loeschphase sofort beenden."""


class Protokoll:
    def __init__(self, runtime, jetzt, warnungen=None):
        self.warnungen = [] if warnungen is None else warnungen
        name = datetime.fromtimestamp(jetzt, UTC).strftime("%Y%m%dT%H%M%S.%fZ")
        nummer = 0
        while True:
            zusatz = f"_{nummer}" if nummer else ""
            self.pfad = Path(runtime) / (name + zusatz + ".jsonl")
            try:
                self.f = self.pfad.open("x", encoding="utf-8", newline="\n")
                break
            except FileExistsError:
                nummer += 1

    def zeile(self, **daten):
        if ("ergebnis" in daten and daten["ergebnis"] not in ("geloescht", "zurueckbenannt")):
            self.warnungen.append(f"{daten['phase']}: {daten.get('pfad', '')}: {daten['ergebnis']}")
        try:
            self.f.write(json.dumps(daten, ensure_ascii=True) + "\n")
            self.f.flush()
            os.fsync(self.f.fileno())
        except OSError as exc:
            raise ProtokollFehler(f"Protokoll nicht schreibbar: {exc}") from exc

    def close(self):
        self.f.close()


def wiederanlauf(wurzeln, protokoll):
    """Nur unter Sperre und Freigabe aufrufen, vor jeder neuen Auswahl."""
    def besuchen(p):
        try:
            _besuchen(p)
        except (OSError, NichtPruefbar) as exc:
            protokoll.zeile(phase="wiederanlauf", pfad=str(p), ergebnis=str(exc))

    def _besuchen(p):
        if _messdaten_ort(p.parent, p.name, nachweis=True) is None:
            return
        if not p.is_dir() or p.name == ".git":
            return
        if p.name.endswith(".raeumen"):
            alt = p.with_name(p.name.removesuffix(".raeumen"))
            # Auch ein leerer neuer Ordner darf unter POSIX nicht ersetzt werden.
            if os.path.lexists(alt):
                protokoll.zeile(phase="wiederanlauf", pfad=str(p), ergebnis="alter Name belegt")
                return
            erkannt = lauf_kennung(p.as_posix())
            art = projekt_art(p.parent, {k.name for k in p.parent.iterdir()})
            caches = (UNITY_CACHE if art == "unity" else UNREAL_CACHE) | {"Builds"}
            if art == "unreal" and (p.parent / "Source").is_dir():
                caches = caches | {"Binaries"}
            projekt_einheit = art is not None and alt.name in caches
            if not projekt_einheit and (erkannt is None or erkannt[0] != p.as_posix()):
                protokoll.zeile(phase="wiederanlauf", pfad=str(p), ergebnis="keine Lauf-Einheit")
                return
            try:
                p.rename(alt)
            except OSError as exc:
                protokoll.zeile(phase="wiederanlauf", pfad=str(p), ergebnis=str(exc))
                return
            protokoll.zeile(phase="wiederanlauf", pfad=str(p), ergebnis="zurueckbenannt")
            p = alt
        for k in sorted(p.iterdir()):
            besuchen(k)
    for w in wurzeln:
        besuchen(Path(w))


def _eigene_aenderung(liste, einheit, original, aktuell):
    """Nur belegte eigene Entfernungen in umschliessenden Einheiten nachziehen."""
    for key, meta in liste["einheiten"].items():
        basis = Path(key)
        if (meta.get("gesperrt", False) or key == einheit or basis == original
                or not original.is_relative_to(basis)):
            continue
        rel = original.relative_to(basis).as_posix()
        meta["snapshot"].pop(rel, None)
        parent = original.parent.relative_to(basis).as_posix()
        if parent in meta["snapshot"]:
            wert = meta["snapshot"][parent]
            if wert[0] == "dir":
                meta["snapshot"][parent] = ("dir", aktuell.parent.stat().st_mtime_ns, wert[2])


def _eigene_elternzeit(liste, original):
    """Rename/Rueckrename aendert nur die Zeit des unmittelbaren Elternorts."""
    parent = original.parent
    info = parent.stat()
    for key, meta in liste["einheiten"].items():
        basis = Path(key)
        if meta.get("gesperrt", False) or not parent.is_relative_to(basis):
            continue
        rel = parent.relative_to(basis).as_posix()
        wert = meta["snapshot"].get(rel)
        if wert is not None and wert[0] == "dir" and wert[2] == info.st_ino:
            meta["snapshot"][rel] = ("dir", info.st_mtime_ns, wert[2])


def _eigene_umbenennung(liste, alt, neu):
    """Nur den eigenen Rename auf erwartete Rest-Eintraege anwenden."""
    gesehen = set()
    for key, meta in liste["einheiten"].items():
        if meta.get("gesperrt", False):
            continue
        staende = [(Path(key), meta["snapshot"])]
        if "projekt" in meta:
            staende.append((Path(meta["projekt"]), meta["projektstand"]))
        for basis, stand in staende:
            if id(stand) in gesehen or not alt.is_relative_to(basis) or alt == basis:
                continue
            gesehen.add(id(stand))
            ar, nr = alt.relative_to(basis).as_posix(), neu.relative_to(basis).as_posix()
            for rel in list(stand):
                if rel == ar or rel.startswith(ar + "/"):
                    stand[nr + rel[len(ar):]] = stand.pop(rel)


def _datei_loeschen(p, neu, erwartet):
    """Windows-Readonly: genau ein Retry, niemals fuer einen neuen Dateistand."""
    try:
        p.unlink()
    except PermissionError as exc:
        info = _messdaten_ort(neu, p.relative_to(neu))
        if info is None or signatur(info) != tuple(erwartet):
            raise NichtPruefbar(f"{exc}; Stand vor Readonly-Retry geaendert") from exc
        if info.st_mode & stat.S_IWRITE:
            raise  # Kein Schreibschutz-Attribut: Zugriffsfehler nicht umgehen.
        modus = stat.S_IMODE(info.st_mode)
        try:
            os.chmod(p, stat.S_IWRITE)
            aktuell = _messdaten_ort(neu, p.relative_to(neu))
            if aktuell is None or signatur(aktuell) != tuple(erwartet):
                raise NichtPruefbar("Stand nach Readonly-Freigabe geaendert")
            p.unlink()
        except (OSError, NichtPruefbar) as fehler:
            # Keine neue/ersetzte Datei anfassen. Fehlgeschlagene Wiederherstellung
            # darf den urspruenglichen Fehler nicht verdecken.
            aktuell = _messdaten_ort(neu, p.relative_to(neu), nachweis=True)
            if aktuell is not None and signatur(aktuell) == tuple(erwartet):
                try:
                    os.chmod(p, modus)
                except OSError as rueck:
                    raise NichtPruefbar(f"{fehler}; Readonly wiederherstellen: {rueck}") from rueck
            raise


def _raeumen_unter_sperre(auswahlen, protokoll, *, schnappschuss, jetzt, ergebnisse=None):
    # Der Aufrufer behaelt Teilerfolge auch bei einer Exception.
    ergebnisse = [] if ergebnisse is None else ergebnisse
    for liste in auswahlen:
        # Tiefe Einheiten zuerst: eigene E3b-Loeschungen werden im Snapshot
        # des umschliessenden E3a-Laufs nachgefuehrt, nie fremde Aenderungen.
        gruppen = {}
        for d in liste["entfernbar"]:
            gruppen.setdefault(d["einheit"], []).append(d)
        for einheit in sorted(liste["einheiten"], key=lambda k: len(Path(k).parts), reverse=True):
            daten = liste["einheiten"][einheit]
            if daten.get("gesperrt", False):
                continue
            dateien = gruppen.get(einheit, [])
            if not dateien and not (daten.get("rein", False) and einheit.endswith(".weg")):
                continue
            alt = Path(einheit)
            restcache = daten.get("rein", False) and alt.name.endswith(".weg")
            neu = alt if restcache else alt.with_name(alt.name + ".raeumen")
            projekt = Path(daten["projekt"]) if "projekt" in daten else None
            geloescht = []
            halterort = alt if projekt is None else projekt
            try:
                ps = schnappschuss()
                if engine_haelt(ps, liste["wurzeln"], liste["projekt"]) or any(_nennt(p, halterort) for p in ps):
                    raise NichtPruefbar("Halter/Engine vor Umbenennen")
                if _snapshot(alt) != daten["snapshot"]:
                    raise NichtPruefbar("Stand seit Liste geaendert")
                if projekt is not None:
                    _unity_lock_pruefen(projekt)
                    if _projekt_snapshot(projekt) != daten["projektstand"]:
                        raise NichtPruefbar("Projektstand seit Liste geaendert")
                if not restcache and os.path.lexists(neu):
                    raise NichtPruefbar("Raeum-Name schon belegt")
                ignoriert = ignorierte_dateien(Path(daten["wurzel"]))
                if restcache:
                    ignoriert.difference_update(d["rel"] for d in dateien)
                    ignoriert.update(_weg_ignoriert(Path(daten["wurzel"]), alt, [d["rel"] for d in dateien]))
                if any(d["rel"] not in ignoriert for d in dateien):
                    raise NichtPruefbar("Git-Stand seit Liste geaendert")
                if daten.get("rein", False):
                    versioniert = git(Path(daten["wurzel"]), "ls-files", "--cached", "-z").decode("utf-8", "surrogateescape").split("\0")
                    if any(n and (Path(daten["wurzel"]) / n).is_relative_to(alt) for n in versioniert):
                        raise NichtPruefbar("Zwischenspeicher inzwischen versioniert")
                if not restcache:
                    alt.rename(neu)
            except (OSError, NichtPruefbar) as exc:
                protokoll.zeile(phase="einheit", pfad=einheit, ergebnis=str(exc))
                continue
            try:
                ps = schnappschuss()
                if engine_haelt(ps, liste["wurzeln"], liste["projekt"]) or any(_nennt(p, halterort) or _nennt(p, neu) for p in ps):
                    raise NichtPruefbar("Halter/Engine nach Umbenennen")
                if projekt is not None:
                    _unity_lock_pruefen(projekt, alt=alt, neu=neu)
                    if _projekt_snapshot(projekt, alt=alt, neu=neu) != daten["projektstand"]:
                        raise NichtPruefbar("Projektstand nach Umbenennen geaendert")
                if (not restcache and os.path.lexists(alt)) or _snapshot(neu) != daten["snapshot"]:
                    raise NichtPruefbar("Stand nach Umbenennen geaendert")
                # Gesamte Einheit muss weiterhin alt sein; keine neue Datei wird nachgezogen.
                for rel in daten["snapshot"]:
                    info = _messdaten_ort(neu, rel, nachweis=True)
                    if (info is not None and stat.S_ISREG(info.st_mode)
                            and jetzt - max(info.st_mtime, getattr(info, "st_birthtime", info.st_ctime)) <= TAG):
                        raise NichtPruefbar("Einheit unter 24 h")
                if daten.get("rein", False) and not restcache:
                    weg = alt.with_name(alt.name + ".weg")
                    if os.path.lexists(weg):
                        raise NichtPruefbar("Weg-Name schon belegt")
                    # Ab hier darf dieser Cache nie seinen alten Namen erhalten,
                    # selbst bei Prozessabbruch vor/nach der ersten unlink-Datei.
                    neu.rename(weg)
                    neu = weg
                    restcache = True
                # Spielkopie-Marker zuletzt: ein Abbruch/Loeschfehler darf
                # die Erkennung der verbliebenen kleinen Dateien nicht nehmen.
                def marker(d, projekt=projekt, alt=alt):
                    if projekt is not None:
                        return 0
                    p = Path(d["pfad"])
                    if p.name.lower() == "unityplayer.dll" or p.suffix.lower() == ".exe":
                        return 2
                    return int("engine" in [t.lower() for t in p.relative_to(alt).parts])
                unvollstaendig = False
                for d in sorted(dateien, key=marker):
                    if marker(d) and unvollstaendig:
                        continue
                    p = neu / Path(d["pfad"]).relative_to(alt)
                    info = _messdaten_ort(neu, p.relative_to(neu))
                    rein = daten.get("rein", False)
                    endschutz = (geschuetzt(p) if projekt is None else
                                 not rein and (geschuetzt(p) or p.suffix.lower() in BUILD_SCHUTZ))
                    if info is None or signatur(info) != tuple(d["signatur"]) or endschutz:
                        protokoll.zeile(phase="datei", pfad=d["pfad"], ergebnis="Stand/Schutz geaendert")
                        unvollstaendig = True
                        continue
                    if d["sha256"] is None and not rein:
                        raise NichtPruefbar("Keine Loeschung aus Obergrenzen-Liste")
                    protokoll.zeile(phase="vor_loeschen", **d)
                    try:
                        # Das Schreiben des Pflicht-Protokolls liegt zwischen
                        # Pruefung und unlink: den Stand unmittelbar danach neu lesen.
                        info = _messdaten_ort(neu, p.relative_to(neu))
                        if info is None or signatur(info) != tuple(d["signatur"]):
                            raise NichtPruefbar("Dateistand direkt vor Loeschen geaendert")
                        _datei_loeschen(p, neu, d["signatur"])
                    except (OSError, NichtPruefbar) as exc:
                        unvollstaendig = True
                        protokoll.zeile(phase="ergebnis", pfad=d["pfad"], ergebnis=str(exc))
                    else:
                        ergebnisse.append(d)
                        geloescht.append(d)
                        protokoll.zeile(phase="ergebnis", pfad=d["pfad"], ergebnis="geloescht")
                        _eigene_aenderung(liste, einheit, Path(d["pfad"]), p)
                        if projekt is not None:
                            daten["projektstand"].pop(Path(d["pfad"]).relative_to(projekt).as_posix(), None)
                # Nur Eltern geloeschter Kandidaten, keine fremden leeren Ordner.
                eltern = {p for d in geloescht
                          for p in (neu / Path(d["pfad"]).relative_to(alt)).parents
                          if p != neu and p.is_relative_to(neu)}
                if projekt is not None:
                    eltern.update(neu / rel for rel, wert in daten["snapshot"].items() if wert[0] == "dir")
                for p in sorted(eltern, key=lambda p: len(p.parts), reverse=True):
                    if _messdaten_ort(neu, p.relative_to(neu)) is not None:
                        try:
                            p.rmdir()
                            original = alt / p.relative_to(neu)
                            _eigene_aenderung(liste, einheit, original, p)
                            if projekt is not None:
                                daten["projektstand"].pop(original.relative_to(projekt).as_posix(), None)
                        except OSError:
                            pass  # nichtleer/gesperrt bleibt stehen
            except (OSError, NichtPruefbar) as exc:
                protokoll.zeile(phase="einheit", pfad=einheit, ergebnis=str(exc))
            finally:
                if restcache:
                    # Reste bleiben als .weg erkennbar. Kein halber Cache unter
                    # dem Originalnamen, auch nicht bei KeyboardInterrupt.
                    protokoll.zeile(phase="cache_rest", pfad=str(neu),
                        **({"ergebnis": "Rest bleibt .weg"} if neu.exists() else {}))
                elif os.path.lexists(alt):
                    protokoll.zeile(phase="zurueck", pfad=str(neu), ergebnis="alter Name belegt")
                elif neu.exists():
                    try:
                        neu.rename(alt)
                    except OSError as exc:
                        protokoll.zeile(phase="zurueck", pfad=str(neu), ergebnis=str(exc))
                # Auch ein zurueckbenanntes Builds oder ein verbliebenes .weg
                # hat den Elternort durch eigenes Rename/Loeschen veraendert.
                if neu != alt and os.path.lexists(neu) and not os.path.lexists(alt):
                    _eigene_umbenennung(liste, alt, neu)
                _eigene_elternzeit(liste, alt)
    return ergebnisse


def raeumen(auswahlen, runtime, orte, kern, *, ausfuehren=False, warten=True,
            schnappschuss=prozess_schnappschuss, jetzt=None):
    """Eigenstaendiger Ausfuehrungsweg fuer eine feste Auswahl, OS-gesperrt."""
    if (not ausfuehren or not freigegeben(orte, kern)
            or any(s["obergrenze"] for s in auswahlen)):
        return []
    auswahlen = [s for s in auswahlen if projekt_freigegeben(orte, kern, s["projekt"])]
    if not auswahlen:
        return []
    jetzt = time.time() if jetzt is None else jetzt
    Path(runtime).mkdir(parents=True, exist_ok=True)
    with lauf_sperre(runtime, "raeumen.lock", warten=warten):
        p = Protokoll(runtime, jetzt)
        try:
            p.zeile(phase="start", frei_vorher=shutil.disk_usage(runtime).free,
                    quellen=[s["beleg_stand"] for s in auswahlen])
            result = _raeumen_unter_sperre(auswahlen, p, schnappschuss=schnappschuss, jetzt=jetzt)
            p.zeile(phase="ende", frei_nachher=shutil.disk_usage(runtime).free)
            return result
        finally:
            p.close()


def messdaten_liste(nr, wurzeln, runtime, *, jetzt=None, schnappschuss=None, pfade=None):
    """Streng lesend: kein fetch/gh/Hash/Schreiben, selbst nach Freigabe.

    Vorhandene lokale Zweige werden nicht aktualisiert; Belege kommen aus dem
    letzten vollstaendigen Verzeichnis. Fehlender Stand ist sichtbar ungeprueft.
    """
    jetzt = time.time() if jetzt is None else jetzt
    schnappschuss = prozess_schnappschuss if schnappschuss is None else schnappschuss
    cache = _cache_lesen(Path(runtime) / "cache.json")
    b = Belege.aus_daten(cache["belege"]) if "belege" in cache else Belege()
    # Historischer Fehler ist kein aktueller Befund; die reine Liste bleibt
    # ungepruefte Obergrenze und fuehrt keine Arbeitsdatei-Pruefung aus.
    b.arbeitsfehler.clear()
    try:
        ps = schnappschuss()
        s = auswahl(nr, wurzeln, b, cache, jetzt=jetzt, prozesse=ps, nur_cache=True, pfade=pfade)
    except (OSError, NichtPruefbar) as exc:
        s = {"nr": str(nr), "entfernbar": [], "fehler": [str(exc)], "obergrenze": True,
             "schutz": {}, "uebersprungen": [], "anzahl": 0, "bytes": 0}
    s["belege_geprueft"] = b.stand is not None
    s["beleg_alter_s"] = None if b.stand is None else jetzt - b.stand
    _listen_auswahl(s)
    return s


def _listen_auswahl(s):
    """An Systemgrenzen E3b dateiweise Arbeitsliste durch Einheiten ersetzen.
    Die Obergrenze ist ohnehin nie ausfuehrbar; geloescht/protokolliert wurde
    bereits mit der unverkuerzten festen Dateiliste.
    """
    s.pop("einheiten", None)  # interne Snapshots gehoeren nie in --json
    s["entfernbar"] = [d for d in s["entfernbar"] if not d["grund"].startswith("c ")] + s.get("e3b", [])


def _ablage_eintraege(ablage, *, nummern=False):
    """Fehlen belegen; Projekte pruefen, Nummern ungefiltert weiterreichen."""
    ablage = Path(ablage)
    try:
        if not _quelle_vorhanden(ablage):
            return []
        info = ablage.lstat()
        if verknuepfung(info) or not stat.S_ISDIR(info.st_mode):
            raise NichtPruefbar("Ablage ist kein gewoehnlicher Ordner")
        eintraege = sorted(ablage.iterdir())
        if nummern:
            return [p for p in eintraege if p.name.isdigit()]
        projekte = []
        for p in eintraege:
            try:
                info = p.lstat()
                if verknuepfung(info):
                    raise NichtPruefbar("Projekt ist verknuepft")
                if stat.S_ISREG(info.st_mode):
                    continue
                if not stat.S_ISDIR(info.st_mode):
                    raise NichtPruefbar("Projekt ist kein gewoehnlicher Ordner")
            except (OSError, NichtPruefbar) as exc:
                raise NichtPruefbar(f"Projekt {p}: Zugriff/Verknuepfung pruefen und reparieren: {exc}") from exc
            projekte.append(p)
        return projekte
    except (OSError, NichtPruefbar) as exc:
        raise NichtPruefbar(f"Ablage {ablage}: Zugriff pruefen und reparieren: {exc}") from exc


def _quellen_namen(fremd, dach):
    """Nur Namen, kein Git/GitHub; gleicher Entdeckungsweg vor/nach Warten."""
    projekte = _ablage_eintraege(fremd)
    namen = set(projekte)
    for projekt in projekte:
        namen.update(_ablage_eintraege(projekt, nummern=True))
    namen.update(_ablage_eintraege(Path(fremd) / "kalter-stern", nummern=True))
    namen.update(_ablage_eintraege(dach, nummern=True))
    for projekt, altes_dach in ((wurzeln.PAPIER_ORDNERNAME, fremd), (wurzeln.CODE_ORDNERNAME, dach)):
        neu = _neues_quellen_dach(projekt, altes_dach)
        if neu is not None:
            namen.update(_ablage_eintraege(neu, nummern=True))
    return namen


def _neues_quellen_dach(projekt, altes_dach):
    """`<Ort>/<projekt>` zum abgeleiteten alten Dach, sonst None (eigene Basis). Nur Quelle, nie Raeumziel."""
    try:
        neu = wurzeln.ticket_orte(projekt, "0", str(altes_dach))[1]
    except wurzeln.WurzelFehler as exc:
        raise NichtPruefbar(f"Quellen-Orte unlesbar: {exc}") from exc
    return None if neu is None else Path(neu).parent


def _umbenannter_rest(projekt, fremd):
    """Leerer alter Ordner der umbenannten ks-bau-Grundkopie: weder Quelle noch Halt.
    Belegt, unlesbar oder ohne umbenannte Grundkopie: False, es gilt die Grundkopie-Pruefung."""
    if projekt.name != wurzeln.CODE_ORDNERNAME:
        return False
    try:
        if any(projekt.iterdir()):
            return False
        neu = wurzeln.code_grundkopie(str(fremd))
    except (OSError, wurzeln.WurzelFehler):
        return False
    return os.path.normcase(os.path.abspath(neu)) != os.path.normcase(os.path.abspath(projekt / "_haupt"))


def zusatzquellen(tickets, repos):
    """Orte aus den hineingereichten Werkstuecken, kein ticket_sitzung-Import.

    Papiere sind nur Quellen, niemals Raeumwurzeln. Alle Projekt-Grundkopien
    werden unabhaengig von Zielmarken und Projekteinstellungen gelesen.
    Stehen Papiere am alten UND am neuen Ort, zaehlen beide; ebenso eine umbenannte
    ks-bau-Grundkopie.
    """
    papiere, result = {}, list(repos)
    # Nur die vom Aufrufer eingespeisten Projekt-Ablagen erweitern: umgebung()
    # liefert alle Grundkopien. Synthetische/lokale Listen greifen nie nebenbei
    # auf den echten Bestand zu, wenn sie keine Projekt-Ablage enthalten.
    # `<Ort>/kalter-stern/_haupt` ist die umbenannte Papier-Grundkopie, ihr Ort keine Projekt-Ablage.
    ablagen = {Path(p).parent.parent for p, _ in repos
               if Path(p).name == "_haupt" and Path(p).parent.name != wurzeln.PAPIER_ORDNERNAME}
    try:
        fremd = Path(wurzeln.systemorte().fremd_ordner).absolute()
    except (OSError, ValueError, TypeError, AttributeError, wurzeln.WurzelFehler):
        fremd = None
    if fremd is not None and any(Path(w).absolute().parent.parent == fremd
                                for ws in tickets.values() for w in ws):
        ablagen.add(fremd)
    for fremd in ablagen:
        papierwurzel = fremd / "kalter-stern"
        for papier in _ablage_eintraege(papierwurzel, nummern=True):
            papiere.setdefault(papier.name, []).append(papier)
        for projekt in _ablage_eintraege(fremd):
            if projekt.name == "kalter-stern":
                continue
            klon = projekt / "_haupt"
            if not os.path.lexists(klon) and (projekt / "AUFGEGEBEN").is_file():
                continue
            if _umbenannter_rest(projekt, fremd):
                continue  # die umbenannte Grundkopie kommt unten als Quelle dazu
            if not any(Path(p).absolute() == klon.absolute() for p, _ in result):
                result.append((klon, _repo_name(klon)))
        papier_neu = _neues_quellen_dach(wurzeln.PAPIER_ORDNERNAME, fremd)
        if papier_neu is not None:
            try:
                klon = Path(wurzeln.code_grundkopie(str(fremd)))
            except wurzeln.WurzelFehler as exc:
                raise NichtPruefbar(f"Quellen-Orte unlesbar: {exc}") from exc
            for papier in _ablage_eintraege(papier_neu, nummern=True):
                papiere.setdefault(papier.name, []).append(papier)
            if klon.parent.parent != fremd and not any(Path(p).absolute() == klon.absolute() for p, _ in result):
                result.append((klon, _repo_name(klon)))
    return papiere, result


def _quellschutz(tickets, papiere, b):
    """Unvollstaendige Link-Lesung sperrt alle Ziele, auch fremde Tickets."""
    fehler = []
    for nr in tickets.keys() | papiere.keys():
        gesehen = set()
        for w in [*tickets.get(nr, []), *papiere.get(str(nr), [])]:
            key = os.path.normcase(os.path.abspath(w))
            if key in gesehen:
                continue
            gesehen.add(key)
            lokal = []
            linkziele_lesen([w], ziele=b.linkziele, fehler=lokal)
            if lokal:
                b.arbeitsfehler[str(Path(w).absolute())] = "; ".join(lokal)
                fehler.extend(lokal)
    return fehler


def lauf(tickets, repos, runtime, *, ausfuehren=False, orte=(), kern=False,
         gh=gh_lesen, schnappschuss=None, jetzt=None, warten=True, pfade=None,
         papierordner=None, raeum_nr=None):
    """Produktionsweg: Quellen komplett, alle Auswahlen fertig, dann Wirkung.

    tickets={Nummer: [Werkstueck, Steuer/_runtime]}; TicketOrte aus umgebung.
    Runtime muss vom Aufrufer im Hauptordner oder im Wegwerf-Ort liegen.
    """
    jetzt = time.time() if jetzt is None else jetzt
    runtime = Path(runtime)
    quellenstand = getattr(tickets, "quellenstand", None)
    steuerquellen = {str(nr): list(ws) for nr, ws in getattr(tickets, "quellen", {}).items()}
    projekte = getattr(tickets, "projekte", {})
    ziele = getattr(tickets, "ziele", tickets)
    projekt_repos = getattr(tickets, "projekt_repos", {})
    projekt_fehler = dict(getattr(tickets, "projekt_fehler", {}))
    aufgegeben = getattr(tickets, "aufgegeben", set())
    startwarnungen = getattr(tickets, "wiederanlauf_warnungen", [])
    raeum_nummern = getattr(tickets, "raeum_nummern", None)
    tickets = {str(nr): ws for nr, ws in tickets.items()}
    schnappschuss = prozess_schnappschuss if schnappschuss is None else schnappschuss
    raeumtickets = {str(nr): ws for nr, ws in ziele.items()
                   if (raeum_nr is None or nr == str(raeum_nr))
                   and (raeum_nummern is None or nr in raeum_nummern)}
    result = {"routine": "orte-raeumen", "ausfuehren": ausfuehren, "eintraege": {},
              "geraeumt": [], "uebersprungen": [], "melden": [], "warnungen": []}
    protokoll = None
    papiere, repos = zusatzquellen(tickets, repos)
    if papierordner is not None:
        papiere = {str(nr): list(ws) for nr, ws in papierordner.items()}
    for nr, ws in tickets.items():
        for w in ws:
            if Path(w).name == "_runtime":
                quellen = steuerquellen.setdefault(nr, [])
                if Path(w).parent not in quellen:
                    quellen.append(Path(w).parent)
    for nr, ws in steuerquellen.items():
        papiere.setdefault(nr, []).extend(ws)
    result["warnungen"].extend(startwarnungen)
    result["summen"] = []
    arbeitsordner = list(dict.fromkeys(p for nr in tickets.keys() | papiere.keys()
        for p in [*tickets.get(nr, []), *papiere.get(nr, [])]))
    try:
        runtime.mkdir(parents=True, exist_ok=True)
        with lauf_sperre(runtime, "raeumen.lock", warten=warten):
            if quellenstand is not None:
                fremd, dach, namen = quellenstand
                if _quellen_namen(fremd, dach) - namen:
                    raise BlockingIOError("Quelle während des Wartens dazugekommen, nächster Lauf räumt")
            cache = _cache_lesen(runtime / "cache.json")
            erlaubt = ausfuehren and freigegeben(orte, kern)
            if erlaubt:
                protokoll = Protokoll(runtime, jetzt, result["warnungen"])
                protokoll.zeile(phase="start", frei_vorher=shutil.disk_usage(runtime).free)
                # Wiederanlauf muss auch bei nachfolgend unerreichbarem GitHub
                # funktionieren, unter Freigabe/Sperre und ohne laufende Engine.
                for nr, ws in raeumtickets.items():
                    try:
                        name = projekte[nr] if nr in projekte else _projektname(ws)
                        if (projekt_freigegeben(orte, kern, name)
                                and not engine_haelt(schnappschuss(), ws, name)):
                            wiederanlauf(ws, protokoll)
                    except (OSError, NichtPruefbar) as exc:
                        result["warnungen"].append(f"Wiederanlauf {nr}: {exc}")
            _quellen_historie(runtime, repos, aufgegeben)
            def speichern():
                try:
                    _cache_schreiben(runtime / "cache.json", cache)
                except OSError as exc:
                    result["warnungen"].append(f"Zwischenspeicher nicht schreibbar: {exc}")
            try:
                b = belege_bauen(repos, arbeitsordner, cache,
                                 gh=gh, jetzt=jetzt, speichern=speichern)
            finally:
                # Auch ein spaeterer Quellenfehler darf Fortschritt behalten,
                # aber niemals den alten Vollstaendigkeits-Nachweis.
                speichern()
            linkfehler = _quellschutz(tickets, papiere, b)
            result["warnungen"].extend(linkfehler)
            if erlaubt:
                protokoll.zeile(phase="quellen", quellen=b.quellen)
            einstellungen = {}
            for name, repo in projekt_repos.items():
                try:
                    einstellungen[name] = _tageseinstellung(repo)
                except ValueError as exc:
                    projekt_fehler[name] = f"Projekt {name}: {exc}; ks-projekt.json auf main korrigieren"
            for name, grund in projekt_fehler.items():
                result["warnungen"].append(grund)
                result["uebersprungen"].append({"nr": name, "grund": "Projekt gesperrt", "detail": grund})
            for name, aktiv in einstellungen.items():
                if not aktiv:
                    result["uebersprungen"].append({"nr": name, "grund": "abgeschaltet", "detail": f"Projekt {name}: origin/main"})
            auswahlen = []
            for nr, ws in raeumtickets.items():
                name = projekte[nr] if nr in projekte else _projektname(ws)
                if name in projekt_fehler:
                    continue
                try:
                    ps = schnappschuss()
                    s = auswahl(nr, ws, b, cache, jetzt=jetzt, prozesse=ps, pfade=pfade, projekt=name)
                    s["loeschen_erlaubt"] = projekt_freigegeben(orte, kern, name)
                    s["abgeschaltet"] = name in einstellungen and not einstellungen[name]
                except (OSError, NichtPruefbar) as exc:
                    result["warnungen"].append(str(exc))
                    continue
                if not any(_quelle_vorhanden(w) for w in ws):
                    continue  # Ticket wurde waehrend des Laufs geschlossen.
                auswahlen.append(s)
                result["eintraege"][str(nr)] = s
                result["warnungen"].extend(s["fehler"])
                for grund in s["uebersprungen"]:
                    result["uebersprungen"].append({"nr": str(nr),
                        "grund": grund["grund"] if isinstance(grund, dict) else grund,
                        "detail": grund["pfad"] if isinstance(grund, dict) else ""})
                result["summen"].append({"nr": str(nr), "grund": "Auswahl",
                    "detail": (f"{s['anzahl']} Dateien, {s['bytes']} Byte belegt; "
                               f"{s['prozess_nicht_lesbar']} Prozesse mit unlesbaren Feldern")})
            try:
                _cache_schreiben(runtime / "cache.json", cache)
            except OSError as exc:
                # Quellen wurden vollstaendig neu gelesen. Cache-Ausfall spart
                # keine Pruefung und ist sichtbar, sperrt aber nicht die Erlaubnis.
                result["warnungen"].append(f"Zwischenspeicher nicht schreibbar: {exc}")
            if erlaubt:
                if linkfehler or b.arbeitsfehler:
                    raise NichtPruefbar("Keine Loeschung: Quellen-Lesung unvollstaendig: " + "; ".join(
                        [*linkfehler, *(f"{w}: {g}" for w, g in b.arbeitsfehler.items())]))
                # Nach allen Pruefsummen, direkt vor dem ersten Umbenennen:
                # frische Refs/Kommentare/Arbeitsdateien, keine neue Auswahl.
                frisch = belege_bauen(repos, arbeitsordner, cache, gh=gh,
                                      jetzt=time.time(), speichern=speichern)
                # Auch ein gerade gelandetes Abschalten gilt nach dem zweiten fetch.
                for name, repo in projekt_repos.items():
                    if name in projekt_fehler:
                        continue  # Erste Stoerung bleibt fuer diesen Lauf bindend.
                    try:
                        aktiv = _tageseinstellung(repo)
                        if einstellungen[name] and not aktiv:
                            result["uebersprungen"].append({"nr": name, "grund": "abgeschaltet",
                                "detail": f"Projekt {name}: origin/main nach Nachlesung"})
                        einstellungen[name] = aktiv
                    except ValueError as exc:
                        projekt_fehler[name] = f"Projekt {name}: {exc}; ks-projekt.json auf main korrigieren"
                        result["warnungen"].append(projekt_fehler[name])
                linkfehler = _quellschutz(tickets, papiere, frisch)
                if linkfehler or frisch.arbeitsfehler:
                    raise NichtPruefbar("Keine Loeschung: " + "; ".join(
                        [*linkfehler, *(f"{w}: {g}" for w, g in frisch.arbeitsfehler.items())]))
                for s in auswahlen:
                    behalten = []
                    einheitsschutz = {}
                    for key, meta in s["einheiten"].items():
                        if meta.get("gesperrt", False):
                            continue
                        kennungen = meta["kennungen"]
                        rein = meta.get("rein", False)
                        ort = Path(key)
                        projektschutz = False
                        if "projekt" in meta:
                            try:
                                projektschutz = frisch.projekt_genannt(Path(meta["projekt"]))
                            except NichtPruefbar as exc:
                                projektschutz = True
                                s["uebersprungen"].append({"pfad": key, "grund": str(exc)})
                        einheitsschutz[key] = (frisch.genannt(kennungen) or projektschutz or
                            (rein and any(ort == z or ort.is_relative_to(z) or z.is_relative_to(ort)
                                         for z in frisch.linkziele)))
                        if einheitsschutz[key]:
                            meta["gesperrt"] = True  # auch leere .weg-Reste behalten
                    for d in s["entfernbar"]:
                        p = Path(d["pfad"])
                        meta = s["einheiten"][d["einheit"]]
                        rein = meta.get("rein", False)
                        zielort = Path(d["einheit"]) if rein else p
                        linkschutz = not rein and any(zielort == z or zielort.is_relative_to(z)
                            for z in frisch.linkziele)
                        if (einheitsschutz[d["einheit"]] or linkschutz
                                or (d["logische_bytes"] and d["sha256"] and not rein and frisch.hash_genannt(d["sha256"]))):
                            s["uebersprungen"].append({"pfad": d["pfad"], "grund": "Nachgelesener Beleg/Quellschutz"})
                            result["uebersprungen"].append({"nr": s["nr"], "grund": "Nachgelesener Beleg/Quellschutz", "detail": d["pfad"]})
                        else:
                            behalten.append(d)
                    s["entfernbar"] = behalten
                    s["anzahl"], s["bytes"] = len(behalten), sum(d["bytes"] for d in behalten)
                    _mengen(s)
                cache["belege"] = frisch.daten()
                speichern()
                _quellen_historie(runtime, repos, aufgegeben)
                loeschlisten = []
                for s in auswahlen:
                    if not s["loeschen_erlaubt"] or s["projekt"] in projekt_fehler:
                        continue
                    s["abgeschaltet"] = s["projekt"] in einstellungen and not einstellungen[s["projekt"]]
                    if s["abgeschaltet"]:
                        # Begonnene reine Caches (.weg) bleiben ein erteilter Auftrag.
                        s = dict(s, entfernbar=[d for d in s["entfernbar"]
                            if d["einheit"].endswith(".weg")], einheiten={k: v for k, v in s["einheiten"].items()
                            if k.endswith(".weg")})
                    loeschlisten.append(s)
                ticket_von_datei = {id(d): s["nr"] for s in loeschlisten for d in s["entfernbar"]}
                ds = []
                try:
                    _raeumen_unter_sperre(loeschlisten, protokoll, schnappschuss=schnappschuss,
                                          jetzt=jetzt, ergebnisse=ds)
                finally:
                    gruppen = {}
                    for d in ds:
                        nr = ticket_von_datei[id(d)]
                        key = (nr, d["einheit"])
                        e = gruppen.setdefault(key, {"nr": nr, "einheit": d["einheit"],
                            "grund": "geraeumt", "detail": d["einheit"], "anzahl": 0, "bytes": 0})
                        e["anzahl"] += 1
                        e["bytes"] += d["bytes"]
                    result["geraeumt"].extend(gruppen.values())
                protokoll.zeile(phase="ende", frei_nachher=shutil.disk_usage(runtime).free)
            elif ausfuehren:
                ortfehler = freigabe_ort_fehler(orte)
                result["uebersprungen"].append({"nr": "M1",
                    "grund": "anderer Ort als freigegeben" if ortfehler else "Freigabe fehlt",
                    "detail": ortfehler if ortfehler else "M1/go/Kern nicht freigegeben"})
            cache["belege"] = b.daten() if not erlaubt else frisch.daten()
            speichern()
            freigegebene = {name for name in projekt_repos
                             if projekt_freigegeben(orte, kern, name)}
            result["geprueft"] = (not freigegebene
                                  or any(name not in projekt_fehler for name in freigegebene))
    except BlockingIOError as exc:
        result["uebersprungen"].append({"nr": "M1", "grund": "belegt", "detail": str(exc)})
    except (OSError, ValueError, KeyError, TypeError, NichtPruefbar, ProtokollFehler) as exc:
        result["geprueft"] = False
        result["warnungen"].append(str(exc))
    finally:
        if protokoll is not None:
            try:
                protokoll.close()
            except OSError as exc:
                result["geprueft"] = False
                result["warnungen"].append(f"Protokoll nicht schliessbar: {exc}")
    gruppen = {}
    for eintrag in result["uebersprungen"]:
        key = (eintrag["nr"], eintrag["grund"])
        gruppe = gruppen.setdefault(key, {"nr": key[0], "grund": key[1],
            "anzahl": 0, "beispiele": [], "detail": ""})
        gruppe["anzahl"] += 1
        if eintrag["detail"] and len(gruppe["beispiele"]) < 3:
            gruppe["beispiele"].append(eintrag["detail"])
    for gruppe in gruppen.values():
        gruppe["detail"] = f"{gruppe['anzahl']} uebersprungen: " + "; ".join(gruppe["beispiele"])
    result["uebersprungen"] = list(gruppen.values())
    for s in result["eintraege"].values():
        _listen_auswahl(s)
    return result


def _repo_name(klon):
    projekt = Path(klon).parent.name
    handgriff = f"Projekt {projekt}: Grundkopie/Repo pruefen (gh repo clone nach {klon}) oder bewusst AUFGEGEBEN setzen"
    try:
        if not Path(klon).is_dir() or _messdaten_ort(Path(klon).parent, "_haupt", nachweis=True) is None:
            raise NichtPruefbar("Grundkopie fehlt oder ist verknuepft")
        remote = git(klon, "remote", "get-url", "origin").decode("utf-8").strip()
        m = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([^/\s:]+)/([^/\s]+?)(?:\.git)?/?", remote)
        if m is None:
            raise NichtPruefbar("keine GitHub-Adresse")
        git(klon, "rev-parse", "--verify", "HEAD^{commit}")
        return m[1] + "/" + m[2]
    except (OSError, UnicodeError, NichtPruefbar) as exc:
        raise NichtPruefbar(f"{handgriff}: {exc}") from exc


def _name_passt(projekt, repo):
    """Herkunft `<Eigentuemer>/<Repo>` zum Projektordner. Das Code-Projekt nimmt beide Namen an, beide nur
    unter dem Eigentuemer des Code-Repos (#6506); andere Projekte vergleichen wie bisher den Repo-Namen."""
    if projekt == wurzeln.CODE_ORDNERNAME:
        return wurzeln.repo_passt(repo, wurzeln.CODE_REPO)
    return repo.split("/")[1] == projekt


def _quellen_historie(runtime, repos, aufgegeben=()):
    """Nie vom wegwerfbaren Cache abhaengig; auch kaputte Protokolle sperren."""
    heute = {repo.split("/")[1].casefold() for _, repo in repos}
    # #6506: Ist das Code-Repo noch da (oder sein Projekt aufgegeben), gilt es unter beiden Namen.
    code_da = (wurzeln.CODE_ORDNERNAME in aufgegeben
               or any(wurzeln.repo_passt(repo, wurzeln.CODE_REPO) for _, repo in repos))
    try:
        if not _quelle_vorhanden(runtime):
            return
        # glob kann Zugriffsfehler beim Auflisten verschlucken.
        protokolle = sorted(p for p in Path(runtime).iterdir() if p.suffix == ".jsonl")
    except (OSError, NichtPruefbar) as exc:
        raise NichtPruefbar(f"Loesch-Protokolle {runtime} unlesbar: pruefen und reparieren, nicht loeschen: {exc}") from exc
    for pfad in protokolle:
        try:
            with pfad.open("rb") as f:
                for zeile in f:
                    if not zeile.endswith(b"\n"):
                        continue  # Letzte Zeile ohne Abschluss ist nicht geschrieben.
                    d = json.loads(zeile.decode("utf-8"))
                    if not isinstance(d, dict):
                        raise ValueError("Zeile ist kein Objekt")
                    if d.get("phase") == "quellen":
                        if not isinstance(d["quellen"], list):
                            raise ValueError("Quellen sind keine Liste")
                        for q in d["quellen"]:
                            if not isinstance(q, dict):
                                raise ValueError("Quelle ist kein Objekt")  # noqa: TRY004 -- externes Protokollschema
                            # Belege.quellen enthaelt auch GH-Cursor und lokale
                            # Arbeitsstaende; nur Repo-Zeilen tragen die Identitaet.
                            if "repo" not in q:
                                if "quelle" in q or "arbeitsordner" in q:
                                    continue
                                raise ValueError("unbekannte Quellen-Zeile")
                            repo = q["repo"]
                            if not isinstance(repo, str) or len(repo.split("/")) != 2:
                                raise ValueError("ungueltige Repo-Quelle")
                            name = repo.split("/")[1]
                            if (name.casefold() not in heute and name.casefold() not in aufgegeben
                                    and not (code_da and wurzeln.repo_passt(repo, wurzeln.CODE_REPO))):
                                raise NichtPruefbar(f"Projekt/Repo {repo} fehlt: zuruecklegen oder Ordner mit dem alten Namen {name} und der Datei AUFGEGEBEN ohne _haupt anlegen")
        except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
            raise NichtPruefbar(f"Loesch-Protokoll {pfad} unlesbar: pruefen und reparieren, nicht loeschen: {exc}") from exc


def _tageseinstellung(repo):
    # Erst nach belege_bauen/fetch: nur gelandeter Stand, nie Arbeitsdatei.
    if not git(repo, "ls-tree", "--name-only", "origin/main", "--", "ks-projekt.json").strip():
        return True
    try:
        daten = json.loads(git(repo, "show", "origin/main:ks-projekt.json"))
        if not isinstance(daten, dict):
            raise ValueError("Projekt-Datei ist kein Objekt")
        if "nach_landen_raeumen" not in daten:
            return True
        feld = daten["nach_landen_raeumen"]
        if feld is False:
            return False
        if isinstance(feld, dict):
            return True
        raise ValueError("nach_landen_raeumen muss false oder Objekt sein")
    except (ValueError, UnicodeError) as exc:
        raise ValueError(f"Einstellung ungueltig: {exc}") from exc


class TicketOrte(dict):
    """Raeumwurzeln plus getrennte, niemals geraeumte Steuer-Belegquellen."""
    def __init__(self):
        super().__init__()
        self.quellen = {}
        self.ziele = {}
        self.projekte = {}
        self.projekt_repos = {}
        self.projekt_fehler = {}
        self.aufgegeben = set()
        self.raeum_nummern = None  # Nur umgebung setzt die frische Marken-Auswahl.
        self.wiederanlauf_warnungen = []


def _tickets_orte(nummern, fremd, dach):
    tickets = TicketOrte()
    for n in sorted(nummern):
        if not n.isdigit():
            raise NichtPruefbar("Ticketliste enthaelt Nicht-Nummer")
        steuer = Path(dach) / n
        ws = [Path(fremd) / n, steuer / "_runtime"]
        vorhanden = []
        for p in ws:
            try:
                _messdaten_ort(p.parent, p.name, nachweis=True)
            except FileNotFoundError:
                continue
            except OSError:
                pass  # Quelle bleibt sichtbar unpruefbar, niemals still wegfiltern.
            vorhanden.append(p)
        # Der Steuer-Ordner am neuen Ort ist nur Beleg-Quelle, nie Raeumwurzel.
        try:
            neu = wurzeln.ticket_orte(wurzeln.CODE_ORDNERNAME, n, str(dach))[1]
            quellen = [p for p in (steuer, None if neu is None else Path(neu))
                       if p is not None and wurzeln.pfad_steht(p)]
        except wurzeln.WurzelFehler as exc:
            raise NichtPruefbar(f"Steuer-Orte unlesbar: {exc}") from exc
        if vorhanden or quellen:
            tickets[n] = vorhanden
            if quellen:
                tickets.quellen[n] = quellen
    return tickets


def _lokaler_wiederanlauf(tickets, runtime, orte, kern, nr=None, *, schnappschuss, jetzt,
                          projekt=None, projekt_tickets=None):
    """Vor JEDEM GitHub-Zugriff, nur oertlich belegte und freigegebene Projekte."""
    if not freigegeben(orte, kern):
        return []
    gruppen = [(projekt, tickets)] if projekt_tickets is None else projekt_tickets.items()
    freigegebene = []
    for name, lokale in gruppen:
        for n, ws in lokale.items():
            projektname = _projektname(ws) if name is None else name
            if (nr is None or n == str(nr)) and projekt_freigegeben(orte, kern, projektname):
                freigegebene.append((projektname, ws))
    if not freigegebene:
        return []
    warnungen = []
    Path(runtime).mkdir(parents=True, exist_ok=True)
    with lauf_sperre(runtime, "raeumen.lock"):
        p = Protokoll(runtime, jetzt, warnungen)
        try:
            p.zeile(phase="start", frei_vorher=shutil.disk_usage(runtime).free)
            for name, ws in freigegebene:
                if not engine_haelt(schnappschuss(), ws, name):
                    wiederanlauf(ws, p)
            p.zeile(phase="ende", frei_nachher=shutil.disk_usage(runtime).free)
        finally:
            p.close()
    return warnungen


def umgebung(nr=None, *, lesend=False, gh=gh_lesen, wiederherstellen=False,
             schnappschuss=None, jetzt=None):
    """Produktionsorte nur ueber wurzeln; alle Projekte unter Bau_System.fremd
    ausser kalter-stern, Ticketzuordnung aus frischen vollstaendigen
    projekt:<name>-Issue-Listen (auch geschlossene).
    """
    if __package__:
        from . import wurzeln
        from .orca_ticket import Abbruch, kern_raeum_orte_eingebaut, raeum_liste_lesen
    else:
        import wurzeln
        from orca_ticket import Abbruch, kern_raeum_orte_eingebaut, raeum_liste_lesen
    try:
        orte = wurzeln.systemorte()
    except wurzeln.WurzelFehler as exc:
        raise NichtPruefbar(f"Systemorte unlesbar: {exc}") from exc
    fremd = Path(orte.fremd_ordner)
    runtime = Path(orte.hauptordner) / "_runtime/messdaten_raeumen"
    try:
        raeumorte = [] if lesend else raeum_liste_lesen()
        kern = False if lesend else kern_raeum_orte_eingebaut()
    except Abbruch as exc:
        raise NichtPruefbar(f"Raeum-Liste unlesbar: {exc}") from exc
    tickets = TicketOrte()
    tickets.raeum_nummern = set()
    repos = [(Path(orte.hauptordner), "Hans-Henschel/kalter-stern")]
    tickets.quellenstand = (fremd, Path(orte.arbeitsordner_dach),
                           _quellen_namen(fremd, orte.arbeitsordner_dach))
    projektordner = _ablage_eintraege(fremd)
    if not lesend and wiederherstellen:
        # Erst oertlich zurueckbenennen, auch wenn spaeter ein fremdes Repo
        # oder die Historie sperrt. Feststellbare eigene Fehlzuordnung auslassen.
        projekt_tickets = {}
        for projekt in projektordner:
            if projekt.name == "kalter-stern" or not projekt_freigegeben(raeumorte, kern, projekt.name):
                continue
            klon = projekt / "_haupt"
            if not os.path.lexists(klon) and (projekt / "AUFGEGEBEN").is_file():
                continue
            try:
                remote = git(klon, "remote", "get-url", "origin").decode("utf-8").strip()
                name = re.search(r"([^/:]*)[:/]([^/:]+?)(?:\.git)?/?$", remote)
                if name is not None and not _name_passt(projekt.name, name[1] + "/" + name[2]):
                    continue
            except (OSError, UnicodeError, NichtPruefbar):
                pass  # Spaetere Repo-Pruefung sperrt neue Loeschungen weiterhin.
            lokal = {p.name for p in _ablage_eintraege(projekt, nummern=True)}
            projekt_tickets[projekt.name] = _tickets_orte(lokal, projekt, orte.arbeitsordner_dach)
        tickets.wiederanlauf_warnungen.extend(_lokaler_wiederanlauf(
            {}, runtime, raeumorte, kern, nr, projekt_tickets=projekt_tickets,
            schnappschuss=prozess_schnappschuss if schnappschuss is None else schnappschuss,
            jetzt=time.time() if jetzt is None else jetzt))
    for projekt in projektordner:
        if projekt.name == "kalter-stern":
            continue
        klon = projekt / "_haupt"
        if not os.path.lexists(klon) and (projekt / "AUFGEGEBEN").is_file():
            tickets.aufgegeben.add(projekt.name.casefold())
            continue
        if _umbenannter_rest(projekt, fremd):
            continue  # wie ein fehlender Ordner: keine Tickets, nichts zu raeumen
        # Die reine Obergrenzen-Liste braucht weder fetch noch Metadaten.
        if not lesend:
            repo = _repo_name(klon)
            repos.append((klon, repo))
            tickets.projekt_repos[projekt.name] = klon
            if not _name_passt(projekt.name, repo):
                tickets.projekt_fehler[projekt.name] = f"Projekt {projekt.name}: Name passt nicht zum Repo {repo}; Ordner/Repo-Zuordnung pruefen"
        lokal = {p.name for p in _ablage_eintraege(projekt, nummern=True)}
        lokale_tickets = _tickets_orte(lokal, projekt, orte.arbeitsordner_dach)
        for n, ws in lokale_tickets.items():
            tickets.setdefault(n, []).extend(w for w in ws if w not in tickets.get(n, []))
            tickets.quellen.setdefault(n, []).extend(lokale_tickets.quellen.get(n, []))
        if lesend:
            for n, ws in lokale_tickets.items():
                if nr is None or n == str(nr):
                    tickets.ziele.setdefault(n, []).extend(w for w in ws if w not in tickets.ziele[n])
                    tickets.projekte[n] = projekt.name
                    tickets.raeum_nummern.add(n)
    if not lesend:
        mehrdeutig, marken = set(), {}
        for name in tickets.projekt_repos:
            if name in tickets.projekt_fehler:
                continue
            markiert = set()
            try:
                seite = 1
                while True:
                    daten = gh("repos/Hans-Henschel/kalter-stern/issues?state=all&"
                               f"labels=projekt%3A{quote(name, safe='')}&per_page=100&page={seite}")
                    if not isinstance(daten, list) or any(not isinstance(d, dict) for d in daten):
                        raise NichtPruefbar("Ticketliste unlesbar")
                    for d in daten:
                        if "pull_request" not in d:
                            n = str(d["number"])
                            if not n.isdigit():
                                raise NichtPruefbar("Ticketliste enthaelt Nicht-Nummer")
                            labels = d["labels"]
                            if not isinstance(labels, list) or any(
                                    not isinstance(label, dict) or not isinstance(label.get("name"), str)
                                    for label in labels):
                                raise NichtPruefbar("Ticket-Marken unlesbar")
                            if sum(label["name"].startswith("projekt:") for label in labels) > 1:
                                mehrdeutig.add(n)
                                tickets.ziele.pop(n, None)
                                tickets.projekte.pop(n, None)
                                tickets.raeum_nummern.discard(n)
                                tickets.wiederanlauf_warnungen.append(
                                    f"Ticket {n}: mehrdeutige Projekt-Marken; Zuordnung pruefen; Ticket bleibt liegen")
                            markiert.add(n)
                    if len(daten) < 100:
                        break
                    seite += 1
            except (OSError, ValueError, KeyError, TypeError, NichtPruefbar) as exc:
                tickets.projekt_fehler[name] = f"Projekt {name}: Ticketliste unlesbar; Zugriff pruefen: {exc}"
                continue
            ziele = _tickets_orte(markiert, fremd / name, orte.arbeitsordner_dach)
            for n in sorted(markiert):
                if n in ziele:
                    tickets.setdefault(n, []).extend(w for w in ziele[n] if w not in tickets.get(n, []))
                if n in mehrdeutig:
                    continue
                if n in marken and marken[n] != name:
                    mehrdeutig.add(n)
                    tickets.ziele.pop(n, None)
                    tickets.projekte.pop(n, None)
                    tickets.raeum_nummern.discard(n)
                    tickets.wiederanlauf_warnungen.append(
                        f"Ticket {n}: mehrdeutige Projekt-Marken; Zuordnung pruefen; Ticket bleibt liegen")
                    continue
                marken[n] = name
                if n not in ziele:
                    continue
                tickets.ziele[n] = ziele[n]
                tickets.projekte[n] = name
                tickets.raeum_nummern.add(n)
    # Auch Steuer-/Papierordner ohne Marke enthalten projektuebergreifende Belege.
    dach = Path(orte.arbeitsordner_dach)
    neu_dach = _neues_quellen_dach(wurzeln.CODE_ORDNERNAME, dach)
    for wurzel in (dach, *([] if neu_dach is None else [neu_dach])):
        for steuer in _ablage_eintraege(wurzel, nummern=True):
            tickets.quellen.setdefault(steuer.name, []).append(steuer)
    for n, quellen in tickets.quellen.items():
        tickets.quellen[n] = list({os.path.normcase(os.path.abspath(p)): p for p in quellen}.values())
    if lesend:
        tickets = {n: ws for n, ws in tickets.ziele.items()}
    return tickets, repos, runtime, raeumorte, kern


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nr", type=int)
    parser.add_argument("--ausfuehren", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--messdaten-liste", action="store_true", help="streng lesende Obergrenze")
    args = parser.parse_args(argv)
    try:
        tickets, repos, runtime, orte, kern = umgebung(args.nr, lesend=args.messdaten_liste,
                                                    wiederherstellen=args.ausfuehren)
        if args.messdaten_liste:
            result = {"routine": "orte-raeumen", "ausfuehren": False, "eintraege": {},
                      "geraeumt": [], "uebersprungen": [], "melden": [], "warnungen": []}
            for nr, ws in tickets.items():
                s = messdaten_liste(nr, ws, runtime)
                result["eintraege"][nr] = s
                result["warnungen"].extend(s["fehler"])
                result.setdefault("summen", []).append({"nr": nr, "grund": "Obergrenze",
                    "detail": "Belege nicht geprueft" if not s.get("belege_geprueft", False)
                    else f"Beleg-Alter {s['beleg_alter_s']} s"})
        else:
            result = lauf(tickets, repos, runtime, ausfuehren=args.ausfuehren, orte=orte, kern=kern,
                          raeum_nr=args.nr)
    except Exception as exc:  # noqa: BLE001 - letzte CLI-Grenze, Auftrag 6
        # CLI-Systemgrenze: auch Speicher-/Programmierfehler melden und
        # nicht in den Raeumpfad zurueckkehren. Kein Weiterarbeiten/Fallback.
        result = {"routine": "orte-raeumen", "ausfuehren": args.ausfuehren, "eintraege": {},
                  "geraeumt": [], "uebersprungen": [], "melden": [],
                  "warnungen": [f"{type(exc).__name__}: {exc}"]}
    if args.json:
        print(json.dumps(result, ensure_ascii=True))
    else:
        print("Messdaten: " + ("Ausfuehren" if result["ausfuehren"] else "Trockenlauf/Obergrenze"))
        for nr, s in result["eintraege"].items():
            for g in s.get("e3b", []):
                print(f"#{nr} {g['grund']}: {g['pfad']}: {g['anzahl']} Dateien, {g['bytes']} Byte belegt")
        for gruppe in ("summen", "melden", "geraeumt", "uebersprungen", "warnungen"):
            for e in result.get(gruppe, []):
                print(f"{gruppe}: {e}")
    return 0 if result.get("geprueft", bool(result["eintraege"]) or not result["warnungen"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
