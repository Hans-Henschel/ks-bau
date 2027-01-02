#!/usr/bin/env python3
"""Auswertung der Zugriffs-Messung (Process Monitor, CSV) je Ordner auf C:.

Liest die CSV-Dateien (eine je Aufzeichnungsteil `roh.pml`, `roh-1.pml`, ...), die
`ks_zugriffe_messen.ps1` aus der Procmon-Aufzeichnung exportiert (Spalten `Process Name`,
`Operation`, `Path`, `Result`, `Detail`; dazu `PID`, `Parent PID` und `Duration`), summiert
Lese- und Schreibzugriffe (Anzahl und Bytes) je Ordner und je Prozess und schreibt Ranglisten
als Markdown und CSV. Mit `Parent PID` werden Kind-Prozesse (git, python, bash, ...) dem
Werkzeug-Vorfahren (Orca, claude, ...) zugeordnet; `Duration` ergibt die Wartezeit.
Fehlt zu einer gegebenen CSV ein Aufzeichnungsteil (`roh-1.pml` ohne `roh-1.csv`), endet die
Auswertung mit Exit 2 (`--teilweise` erlaubt das ausdruecklich).

Nur Auswertung: liest die CSVs, schreibt sieben Ausgabedateien (`auswertung.md`,
`auswertung_ordner.csv`, `auswertung_prozesse.csv`, `auswertung_werkzeug_ordner.csv`,
`auswertung_werkzeug_dateien.csv`, `auswertung_werkzeug_orte.csv`,
`auswertung_werkzeug_kinder.csv`), oeffnet keine
Datei aus den Zugriffspfaden und verwendet nur die Pfad-Texte. Anmeldedatei-
Namen (Muster aus BAUPLAN_SYS-PCLAST-01_GL-19, Ebene B E5) erscheinen nie in
der Ausgabe: Pfad-Bestandteile, die zum Muster passen, werden durch
`<maskiert>` ersetzt.

Grenze: Procmon sieht Anfragen an das Dateisystem (ReadFile/WriteFile),
nicht die physischen Platten-Vorgaenge; Lese-Treffer im Dateicache sind
enthalten. Die Rangliste zeigt, wo viel Verkehr ist, nicht die exakte
Platten-Last.
"""
from __future__ import annotations

import argparse
import csv
import fnmatch
import functools
import re
import sys
from pathlib import Path, PureWindowsPath

# Ebene 1 = C:\Users\<name>; ausgewertet werden die Ebenen 2 bis 5 (Wert und Quelle:
# Brief GL-19 "Zugriffe messen", Konsequenz: tiefere Ordner gehen in Ebene 5 auf).
EBENE_MIN = 2
EBENE_MAX = 5

# Anmeldedatei-Muster (Plan E5, "Ausschlussliste Anmeldedateien"), kleingeschrieben.
ANMELDE_MUSTER = (
    "*credential*",
    "auth*.json",
    "mcp-auth.json",
    "*oauth*",
    "*token*",
    "*.key",
    "*.pem",
    "*secret*",
    "cookies*",
    "network trust tokens*",
    "local storage",
    "indexeddb",
    # Anmeldespeicher der Browser-/Electron-Programme (Sitzungs-Token), auf jeder Pfadebene erkannt:
    "session storage",
    "login data*",
    "local state",
    "network",
)
MASKE = "<maskiert>"

# E5-Kandidaten: Name -> Wurzel relativ zum Benutzerordner (kleingeschrieben).
KANDIDATEN = {
    "Orca": r"appdata\roaming\orca",
    "claude": r".claude",
    "codex": r".codex",
    "opencode": r".local\share\opencode",
    "opencode-archiv": r".local\share\opencode-archiv",
    "opencode-cache": r".cache\opencode",
    "Notion": r"appdata\roaming\notion",
    "gemini/Antigravity": r".gemini",
    "Antigravity-App": r"appdata\roaming\antigravity",
    "pi": r".pi",
    "pi-App": r"appdata\roaming\pi",
}

# Prozesse der Chat-Werkzeuge (Hans 12.12.: "Orca, Claude und die restlichen CLIs sind das Hauptding";
# Docker bleibt ausdruecklich auf C:). Namensanfang, kleingeschrieben, ohne ".exe". `node` laeuft u. a. pi
# und andere CLIs (Name allein unscharf, deshalb mitgezaehlt und im Bericht so benannt).
WERKZEUG_PROZESSE = ("orca", "claude", "codex", "opencode", "agy", "antigravity", "gemini", "node", "notion", "pi")
# Schwelle fuer "nennenswerten Verkehr": Anteil an den Zugriffen aller Werkzeug-Prozesse.
# Wert 1 % - Quelle: Bauch (keine Messung vorhanden); Konsequenz: Ordner darunter werden nicht als
# Umzugsposten vorgeschlagen, Parameter --schwelle aenderbar, Rangliste zeigt trotzdem alle.
SCHWELLE_PROZENT = 1.0
DOCKER_TEILE = ("docker", "wsl", "docker_data")

# Wurzeln, die laut Plan (Ausschlussliste Anmeldedateien) nie Posten sind, relativ zum Benutzerordner.
NIE_POSTEN = {
    ".claude", ".codex", r".local\share\opencode", ".gemini", r".gemini\antigravity-cli", ".pi",
    r"appdata\roaming\orca", r"appdata\roaming\notion", r"appdata\roaming\notion\partitions\notion",
}

# Orte ausserhalb der Datenordner, auf die die Werkzeuge warten koennen (nach Pfad-Bestandteilen).
KATEGORIEN = (
    ("Temp-Ordner", lambda t, r: r.startswith((r"appdata\local\temp", r"windows\temp"))),
    ("node_modules", lambda t, r: "node_modules" in t),
    ("Python-Umgebung", lambda t, r: any(x in t for x in (".venv", "venv", "site-packages", "__pycache__"))
        or r.startswith((r"appdata\local\programs\python", r"appdata\local\pip"))),
    ("Git-Objekte", lambda t, r: ".git" in t),
    ("Programm-Ordner", lambda t, r: r.startswith((r"appdata\local\programs", "program files"))),
)

LESEN = {"readfile"}
SCHREIBEN = {"writefile"}


def ist_anmeldename(name: str) -> bool:
    """True, wenn der Datei-/Ordnername zu einem Anmeldedatei-Muster passt."""
    n = name.lower()
    return any(fnmatch.fnmatchcase(n, m) for m in ANMELDE_MUSTER)


def maskiere_teile(teile: list[str]) -> list[str]:
    """Ersetzt Namen, die zu Anmeldedatei-Mustern passen, durch MASKE."""
    return [MASKE if ist_anmeldename(t) else t for t in teile]


def parse_laenge(detail: str) -> int:
    """`Length: 4,096` aus der Procmon-Detailspalte; 0, wenn nicht vorhanden."""
    m = re.search(r"Length:\s*([\d.,]+)", detail or "")
    if not m:
        return 0
    ziffern = re.sub(r"[.,]", "", m.group(1))
    return int(ziffern) if ziffern else 0


def parse_dauer(text: str) -> float:
    """Procmon-Spalte `Duration` (Sekunden, z. B. `0.0000123`); 0.0 bei Leer/Unlesbar."""
    try:
        return float((text or "").strip().replace(",", ".")) if (text or "").strip() else 0.0
    except ValueError:
        return 0.0


def zerlege_pfad(pfad: str) -> list[str] | None:
    """Teile eines Laufwerk-C:-Pfads ohne Laufwerk, sonst None."""
    p = PureWindowsPath(pfad.strip())
    if not p.drive or p.drive.upper() != "C:":
        return None
    return [t for t in p.parts[1:] if t not in ("\\", "/")]


def ordner_schluessel(teile: list[str]) -> list[str]:
    """Ordner-Schluessel (Ordnerpfade ohne Dateiname), in die ein Zugriff faellt.

    `C:\\Users\\<n>\\...`: Ebenen EBENE_MIN..EBENE_MAX, Ebene 1 ist der Benutzerordner.
    `C:\\ProgramData`, `C:\\Windows`: die Ordner selbst plus ihr erster Unterordner (grob).
    Sonst: der erste Ordner unter C:\\.
    """
    ordner = teile[:-1]  # die letzte Stelle ist die Datei
    if not ordner:
        return ["C:\\"]
    wurzel = ordner[0].lower()
    if wurzel == "users" and len(ordner) >= 2:
        schluessel = []
        # ordner = ["Users", name, a, b, ...]; Ebene k = ordner[1 : k + 1]
        for ebene in range(EBENE_MIN, EBENE_MAX + 1):
            if len(ordner) < ebene + 1:
                break
            schluessel.append("C:\\Users\\" + "\\".join(maskiere_teile(ordner[1 : ebene + 1])))
        if not schluessel:  # Datei direkt im Benutzerordner: Ebene 1
            schluessel.append("C:\\Users\\" + "\\".join(maskiere_teile(ordner[1:2])))
        return schluessel
    if wurzel in ("programdata", "windows"):
        res = ["C:\\" + maskiere_teile(ordner[:1])[0]]
        if len(ordner) >= 2:
            res.append("C:\\" + "\\".join(maskiere_teile(ordner[:2])))
        return res
    return ["C:\\" + maskiere_teile(ordner[:1])[0]]


@functools.lru_cache(maxsize=None)
def ist_werkzeug(prozess: str) -> bool:
    """True, wenn der Prozessname zu den Chat-Werkzeugen (Orca, Claude, CLIs) gehoert."""
    n = prozess.lower()
    if n.endswith(".exe"):
        n = n[:-4]
    return any(n == w or n.startswith(w + "-") or n.startswith(w + "_") or n.startswith(w + ".") for w in WERKZEUG_PROZESSE)


def kategorie_von(teile: list[str]) -> str:
    """Ort ausserhalb der Datenordner (Temp, node_modules, Python, Git, Programme) oder ''."""
    t = {x.lower() for x in teile[:-1]}
    if len(teile) >= 3 and teile[0].lower() == "users":
        rel = "\\".join(x.lower() for x in teile[2:])
    else:
        rel = "\\".join(x.lower() for x in teile)
    for name, test in KATEGORIEN:
        if test(t, rel):
            return name
    return ""


def kandidat_von(schluessel: str) -> str:
    """Name des E5-Kandidaten, zu dem der Ordner gehoert (oder Unterordner ist), sonst ''."""
    s = schluessel.lower()
    m = re.match(r"c:\\users\\[^\\]+\\?(.*)$", s)
    if not m:
        return ""
    rel = m.group(1)
    for name, wurzel in KANDIDATEN.items():
        if rel == wurzel or rel.startswith(wurzel + "\\"):
            return name
    return ""


class Zaehler:
    __slots__ = ("lesen", "schreiben", "lese_bytes", "schreib_bytes", "dauer")

    def __init__(self) -> None:
        self.lesen = 0
        self.schreiben = 0
        self.lese_bytes = 0
        self.schreib_bytes = 0
        self.dauer = 0.0  # Summe der Procmon-Dauer in Sekunden (nur, wenn die Spalte "Duration" in der CSV steht)

    def add(self, art: str, laenge: int, dauer: float = 0.0) -> None:
        self.dauer += dauer
        if art == "lesen":
            self.lesen += 1
            self.lese_bytes += laenge
        else:
            self.schreiben += 1
            self.schreib_bytes += laenge

    def merge(self, o: "Zaehler") -> None:
        self.lesen += o.lesen
        self.schreiben += o.schreiben
        self.lese_bytes += o.lese_bytes
        self.schreib_bytes += o.schreib_bytes
        self.dauer += o.dauer

    @property
    def zugriffe(self) -> int:
        return self.lesen + self.schreiben

    @property
    def bytes_gesamt(self) -> int:
        return self.lese_bytes + self.schreib_bytes


class KindZ:
    """Zugriffe eines Nicht-Werkzeug-Prozesses (nach PID), bis der Vorfahr bekannt ist (am Ende der Auswertung)."""
    __slots__ = ("gesamt", "ordner", "kat")

    def __init__(self) -> None:
        self.gesamt = Zaehler()
        self.ordner: dict[str, Zaehler] = {}
        self.kat: dict[str, Zaehler] = {}


QUELLE_DIREKT = "Werkzeug direkt"
QUELLE_KIND = "Kind-Prozess eines Werkzeugs"
QUELLE_FREMD = "ohne Werkzeug-Vorfahr"
MAX_TIEFE = 16  # Obergrenze der Eltern-Kette (Schutz vor Schleifen durch wiederverwendete PIDs)


class Ergebnis:
    def __init__(self) -> None:
        self.ordner: dict[str, Zaehler] = {}
        self.prozesse: dict[str, Zaehler] = {}
        self.anmelde_dateien: dict[str, set[str]] = {}
        self.werkzeug_ordner: dict[str, Zaehler] = {}
        self.werkzeug_dateien: dict[str, Zaehler] = {}
        self.kategorien: dict[str, Zaehler] = {}
        self.zeilen_gesamt = 0
        self.zeilen_gezaehlt = 0
        self.docker_gefiltert = 0  # Zugriffe der Werkzeug-Prozesse auf Docker/WSL-Pfade, vor der Aggregation entfernt
        self.dauer_vorhanden = False
        self.eltern_vorhanden = False
        self.dateien: list[dict] = []  # je CSV: name, zeilen, erste/letzte Uhrzeit (Spalte Time of Day)
        self.pid_info: dict[int, tuple[str, int]] = {}  # PID -> (Prozessname, Parent PID); wiederverwendete PIDs: erster Treffer gilt
        self.kinder: dict[int, KindZ] = {}
        self.kinder_ordner: dict[str, Zaehler] = {}  # Zugriffe der Kind-Prozesse von Werkzeugen je Ordner
        self.kinder_gruppen: dict[str, Zaehler] = {}  # je Werkzeug-Vorfahr (Name ohne .exe), nur Kinder
        self.kinder_herkunft: dict[tuple[str, str], Zaehler] = {}  # (Ort, Quelle) -> Zaehler, alle Orte
        self.kinder_prozess_ort: dict[tuple[str, str], Zaehler] = {}  # (Kind-Prozessname, Ort) -> Zaehler
        self.kinder_docker = 0
        self._kanon: dict[str, str] = {}

    def kanon(self, schluessel: str) -> str:
        """Gross-/Kleinschreibung vereinheitlichen: der erste gesehene Schreibweise gilt fuer alle (Windows ist unempfindlich)."""
        return self._kanon.setdefault(schluessel.casefold(), schluessel)

    def vorhandener_schluessel(self, schluessel: str) -> str | None:
        return self._kanon.get(schluessel.casefold())

    def werkzeug_vorfahr(self, pid: int) -> str | None:
        """Name (ohne .exe, klein) des nahesten Werkzeug-Vorfahren eines Prozesses, sonst None."""
        gesehen = {pid}
        cur = self.pid_info.get(pid, ("", 0))[1]
        for _ in range(MAX_TIEFE):
            if cur in gesehen or cur not in self.pid_info:
                return None
            gesehen.add(cur)
            name, eltern = self.pid_info[cur]
            if ist_werkzeug(name):
                n = name.lower()
                return n[:-4] if n.endswith(".exe") else n
            cur = eltern
        return None

    def finalisiere(self) -> None:
        """Ordnet die gemerkten Zugriffe der Nicht-Werkzeug-Prozesse ihrem Werkzeug-Vorfahren zu."""
        # Direkte Werkzeug-Zugriffe je Ort gehoeren auch in die Herkunfts-Tabelle.
        for kat, z in self.kategorien.items():
            self.kinder_herkunft.setdefault((kat, QUELLE_DIREKT), Zaehler()).merge(z)
        for pid, k in self.kinder.items():
            vorfahr = self.werkzeug_vorfahr(pid) if self.eltern_vorhanden else None
            name = self.pid_info.get(pid, ("?", 0))[0]
            for kat, z in k.kat.items():
                quelle = QUELLE_KIND if vorfahr else QUELLE_FREMD
                self.kinder_herkunft.setdefault((kat, quelle), Zaehler()).merge(z)
                if vorfahr:
                    self.kinder_prozess_ort.setdefault((name, kat), Zaehler()).merge(z)
            if not vorfahr:
                continue
            self.kinder_gruppen.setdefault(vorfahr, Zaehler()).merge(k.gesamt)
            for o, z in k.ordner.items():
                self.kinder_ordner.setdefault(o, Zaehler()).merge(z)
        self.kinder.clear()

    def zugriff(self, prozess: str, pfad: str, art: str, laenge: int, dauer: float = 0.0, pid: int | None = None) -> None:
        teile = zerlege_pfad(pfad)
        if not teile:
            return
        self.zeilen_gezaehlt += 1
        self.prozesse.setdefault(self.kanon("proz:" + prozess)[5:], Zaehler()).add(art, laenge, dauer)
        schluessel = [self.kanon(k) for k in ordner_schluessel(teile)]
        for k in schluessel:
            self.ordner.setdefault(k, Zaehler()).add(art, laenge, dauer)
        if ist_werkzeug(prozess) and any(t.lower() in DOCKER_TEILE for t in teile):
            # Docker bleibt auf C: (Hans): nicht markieren, sondern vor jeder Werkzeug-Aggregation entfernen,
            # damit auch Eltern-Ordner (AppData, AppData\Local) keinen Docker-Verkehr tragen.
            self.docker_gefiltert += 1
        elif ist_werkzeug(prozess):
            for k in schluessel:
                self.werkzeug_ordner.setdefault(k, Zaehler()).add(art, laenge, dauer)
            datei = self.kanon("C:\\" + "\\".join(maskiere_teile(teile)))
            self.werkzeug_dateien.setdefault(datei, Zaehler()).add(art, laenge, dauer)
            kat = kategorie_von(teile)
            if kat:
                self.kategorien.setdefault(kat, Zaehler()).add(art, laenge, dauer)
        elif pid is not None:
            # Nicht-Werkzeug-Prozess: Zuordnung zum Vorfahren erst am Ende (der Eltern-Prozess kann spaeter in der CSV stehen).
            if any(t.lower() in DOCKER_TEILE for t in teile):
                self.kinder_docker += 1
            else:
                k = self.kinder.setdefault(pid, KindZ())
                k.gesamt.add(art, laenge, dauer)
                for key in schluessel:
                    k.ordner.setdefault(key, Zaehler()).add(art, laenge, dauer)
                kat = kategorie_von(teile)
                if kat:
                    k.kat.setdefault(kat, Zaehler()).add(art, laenge, dauer)
        if any(ist_anmeldename(t) for t in teile):
            # Anmeldedatei ODER Anmeldespeicher-Ordner (Local Storage, IndexedDB, Cookies, Network ...) auf irgendeiner
            # Pfadebene: alle Eltern-Ordner sind damit nie Posten. Gemerkt wird nur die Anzahl verschiedener Pfade, nie der Name.
            for k in schluessel:
                self.anmelde_dateien.setdefault(k, set()).add(pfad.lower())


def _spalten(kopf: list[str]) -> dict[str, int]:
    idx = {c.strip().lower(): i for i, c in enumerate(kopf)}
    fehlt = [c for c in ("process name", "operation", "path", "result", "detail") if c not in idx]
    if fehlt:
        raise ValueError("CSV ohne Spalten: " + ", ".join(fehlt))
    return idx


def _zahl(text: str) -> int | None:
    t = (text or "").strip()
    return int(t) if t.isdigit() else None


def lese_csv(pfade: "Path | list[Path]", erg: Ergebnis | None = None) -> Ergebnis:
    """Liest eine oder mehrere Procmon-CSVs (Aufzeichnungsteile) in ein gemeinsames Ergebnis.

    Spalten `PID`/`Parent PID` (Kind-Prozesse) und `Duration` (Wartezeit) sind optional und gelten
    nur, wenn sie in allen CSVs stehen; sonst nennt der Bericht, was nicht gemessen ist.
    """
    if isinstance(pfade, (str, Path)):
        pfade = [Path(pfade)]
    erg = erg or Ergebnis()
    dauer_alle = eltern_alle = True
    for pfad in pfade:
        with open(pfad, newline="", encoding="utf-8-sig", errors="replace") as f:
            leser = csv.reader(f)
            kopf = next(leser, None)
            if kopf is None:
                raise ValueError(f"CSV ist leer: {pfad}")
            idx = _spalten(kopf)
            i_proz, i_op, i_pfad, i_res, i_det = (
                idx["process name"], idx["operation"], idx["path"], idx["result"], idx["detail"],
            )
            i_dauer = idx.get("duration")
            i_pid = idx.get("pid")
            i_ppid = idx.get("parent pid")
            i_zeit = idx.get("time of day")
            dauer_alle = dauer_alle and i_dauer is not None
            eltern_alle = eltern_alle and i_pid is not None and i_ppid is not None
            breite = max(i_proz, i_op, i_pfad, i_res, i_det)
            info = {"name": Path(pfad).name, "zeilen": 0, "erste": "", "letzte": ""}
            for z in leser:
                erg.zeilen_gesamt += 1
                info["zeilen"] += 1
                if len(z) <= breite:
                    continue
                if i_zeit is not None and i_zeit < len(z):
                    if not info["erste"]:
                        info["erste"] = z[i_zeit]
                    info["letzte"] = z[i_zeit]
                pid = None
                if i_pid is not None and i_ppid is not None and i_ppid < len(z) and i_pid < len(z):
                    pid = _zahl(z[i_pid])
                    ppid = _zahl(z[i_ppid])
                    if pid is not None and ppid is not None and pid not in erg.pid_info:
                        erg.pid_info[pid] = (z[i_proz].strip() or "?", ppid)
                op = z[i_op].strip().lower()
                if op in LESEN:
                    art = "lesen"
                elif op in SCHREIBEN:
                    art = "schreiben"
                else:
                    continue
                if z[i_res].strip().upper() != "SUCCESS":
                    continue
                dauer = parse_dauer(z[i_dauer]) if i_dauer is not None and i_dauer < len(z) else 0.0
                erg.zugriff(z[i_proz].strip() or "?", z[i_pfad], art, parse_laenge(z[i_det]), dauer, pid)
            erg.dateien.append(info)
    erg.dauer_vorhanden = dauer_alle
    erg.eltern_vorhanden = eltern_alle
    erg.finalisiere()
    return erg


def ueberlappungen(dateien: list[dict]) -> list[str]:
    """Paare von CSVs, deren Zeitspannen (Time of Day, gleicher Tag) sich ueberlappen: dieselben Ereignisse waeren doppelt gezaehlt.

    Anlass 12.12.2026: `/OpenLog roh-1.pml` exportierte dieselben Ereignisse wie `roh.pml`; zwei CSVs mit gleichem Inhalt
    verdoppeln jede Summe, ohne dass ein Fehler sichtbar wird.
    """
    res = []
    for i, a in enumerate(dateien):
        for b in dateien[i + 1:]:
            if a["erste"] and b["erste"] and a["erste"] <= b["letzte"] and b["erste"] <= a["letzte"]:
                res.append(f"{a['name']} ({a['erste']} bis {a['letzte']}) und {b['name']} ({b['erste']} bis {b['letzte']})")
    return res


def fehlende_teile(csvs: list[Path]) -> list[str]:
    """Aufzeichnungsteile (`<name>.pml`, `<name>-N.pml`) neben den CSVs, zu denen keine CSV gegeben wurde.

    Gesucht wird im Ordner der CSV und eine Ebene darueber (Nachexport liegt im Unterordner export2).
    """
    basis = {re.sub(r"-\d+$", "", c.stem) for c in csvs}
    gegeben = {c.stem.lower() for c in csvs}
    orte = {c.resolve().parent for c in csvs} | {c.resolve().parent.parent for c in csvs}
    fehlt = []
    for ort in sorted(orte):
        for pml in sorted(ort.glob("*.pml")):
            if re.sub(r"-\d+$", "", pml.stem) in basis and pml.stem.lower() not in gegeben:
                fehlt.append(pml.name)
    return sorted(set(fehlt))


def sortiert(zaehler: dict[str, Zaehler]) -> list[tuple[str, Zaehler]]:
    """Absteigend nach Zugriffen gesamt, dann Bytes gesamt, dann Name."""
    return sorted(zaehler.items(), key=lambda kv: (-kv[1].zugriffe, -kv[1].bytes_gesamt, kv[0].lower()))


def zeilen_ordner(erg: Ergebnis) -> list[dict]:
    res = []
    for rang, (name, z) in enumerate(sortiert(erg.ordner), 1):
        res.append(
            {
                "rang": rang,
                "ordner": name,
                "kandidat": kandidat_von(name),
                "lesen": z.lesen,
                "schreiben": z.schreiben,
                "zugriffe": z.zugriffe,
                "lese_bytes": z.lese_bytes,
                "schreib_bytes": z.schreib_bytes,
                "anmeldedateien": len(erg.anmelde_dateien.get(name, ())),
            }
        )
    return res


def ebene_von(schluessel: str) -> int:
    """Tiefe des Ordner-Schluessels (Anzahl Pfadteile); Anteile werden nur innerhalb einer Tiefe gebildet."""
    return len(schluessel.split("\\"))


def _rel_users(schluessel: str) -> str:
    m = re.match(r"c:\\users\\[^\\]+\\?(.*)$", schluessel.lower())
    return m.group(1) if m else ""


def posten_grund(erg: Ergebnis, schluessel: str) -> str:
    """'' wenn der Ordner als Umzugsposten in Frage kommt, sonst der Grund, warum nicht."""
    if MASKE in schluessel:
        return "kein Posten (Anmeldedatei-Name im Pfad)"
    if not kandidat_von(schluessel):
        return "kein Posten (kein Kandidaten-Programm; Eltern-Ordner wie AppData)"
    if _rel_users(schluessel) in NIE_POSTEN:
        return "kein Posten (Wurzel, nie Posten laut Plan)"
    if erg.anmelde_dateien.get(schluessel):
        return "kein Posten (Anmeldedatei im Ordner)"
    return ""


def ist_oberster_posten(erg: Ergebnis, schluessel: str) -> bool:
    """True, wenn kein Eltern-Ordner (unter den gemessenen) selbst Posten waere: Posten-Ebene = oberster freier Ordner."""
    teile = schluessel.split("\\")
    for n in range(len(teile) - 1, 2, -1):
        eltern = erg.vorhandener_schluessel("\\".join(teile[:n]))
        if eltern in erg.werkzeug_ordner and not posten_grund(erg, eltern):
            return False
    return True


def zeilen_werkzeug(erg: Ergebnis, schwelle: float = SCHWELLE_PROZENT) -> list[dict]:
    """Verkehr nur der Chat-Werkzeug-Prozesse je Ordner (Docker vorab ausgefiltert).

    Anteil nur innerhalb derselben Ordner-Tiefe (Spalte `ebene`): Summe der Zugriffe aller Ordner dieser Tiefe.
    `umzugsposten` nur fuer den obersten Ordner ohne Anmeldedatei unterhalb einer Wurzel: `ja` ab Schwelle, sonst `nein`;
    alle anderen Zeilen tragen `kein Posten (...)` mit Grund.
    """
    summe_ebene: dict[int, int] = {}
    for name, z in erg.werkzeug_ordner.items():
        e = ebene_von(name)
        summe_ebene[e] = summe_ebene.get(e, 0) + z.zugriffe
    res = []
    for rang, (name, z) in enumerate(sortiert(erg.werkzeug_ordner), 1):
        e = ebene_von(name)
        anteil = 100.0 * z.zugriffe / (summe_ebene[e] or 1)
        grund = posten_grund(erg, name)
        kz = erg.kinder_ordner.get(name)
        if grund:
            posten = grund
        elif not ist_oberster_posten(erg, name):
            posten = "kein Posten (enthalten im Posten eines Eltern-Ordners)"
        elif anteil >= schwelle:
            posten = "ja"
        else:
            posten = "nein"
        res.append(
            {
                "rang": rang, "ordner": name, "ebene": e, "kandidat": kandidat_von(name),
                "lesen": z.lesen, "schreiben": z.schreiben, "zugriffe": z.zugriffe,
                "lese_bytes": z.lese_bytes, "schreib_bytes": z.schreib_bytes,
                "dauer_s": round(z.dauer, 6) if erg.dauer_vorhanden else "",
                "kinder_zugriffe": (kz.zugriffe if kz else 0) if erg.eltern_vorhanden else "",
                "kinder_dauer_s": (round(kz.dauer, 6) if kz else 0.0) if erg.eltern_vorhanden and erg.dauer_vorhanden else "",
                "gesamt_dauer_s": round(z.dauer + (kz.dauer if kz else 0.0), 6) if erg.dauer_vorhanden else "",
                "anteil_ebene_prozent": round(anteil, 2), "umzugsposten": posten,
                "anmeldedateien": len(erg.anmelde_dateien.get(name, ())),
            }
        )
    return res


def zeilen_kategorien(erg: Ergebnis) -> list[dict]:
    return [
        {"rang": r, "ort": n, "lesen": z.lesen, "schreiben": z.schreiben, "zugriffe": z.zugriffe,
         "lese_bytes": z.lese_bytes, "schreib_bytes": z.schreib_bytes}
        for r, (n, z) in enumerate(sortiert(erg.kategorien), 1)
    ]


def zeilen_dateien(erg: Ergebnis, top: int | None = None) -> list[dict]:
    return [
        {"rang": r, "datei": n, "lesen": z.lesen, "schreiben": z.schreiben, "zugriffe": z.zugriffe,
         "lese_bytes": z.lese_bytes, "schreib_bytes": z.schreib_bytes,
         "dauer_s": round(z.dauer, 6) if erg.dauer_vorhanden else ""}
        for r, (n, z) in enumerate(sortiert(erg.werkzeug_dateien)[:top], 1)
    ]


def zeilen_kinder(erg: Ergebnis) -> list[dict]:
    """Eine Tabelle: Werkzeug-Gruppen (Kinder je Vorfahr), Herkunft je Ort, Kind-Prozess je Ort (nur Orte ausserhalb der Datenordner)."""
    def zeile(art: str, schluessel: str, ort: str, z: Zaehler) -> dict:
        return {"art": art, "schluessel": schluessel, "ort": ort, "lesen": z.lesen, "schreiben": z.schreiben,
                "zugriffe": z.zugriffe, "lese_bytes": z.lese_bytes, "schreib_bytes": z.schreib_bytes,
                "dauer_s": round(z.dauer, 6) if erg.dauer_vorhanden else ""}
    res = [zeile("gruppe", n, "", z) for n, z in sortiert(erg.kinder_gruppen)]
    res += [zeile("herkunft", q, o, z) for (o, q), z in
            sorted(erg.kinder_herkunft.items(), key=lambda kv: (kv[0][0], -kv[1].zugriffe))]
    res += [zeile("prozess", n, o, z) for (n, o), z in
            sorted(erg.kinder_prozess_ort.items(), key=lambda kv: (-kv[1].schreib_bytes, -kv[1].zugriffe, kv[0]))]
    return res


def zeilen_prozesse(erg: Ergebnis) -> list[dict]:
    return [
        {
            "rang": rang, "prozess": name, "lesen": z.lesen, "schreiben": z.schreiben,
            "zugriffe": z.zugriffe, "lese_bytes": z.lese_bytes, "schreib_bytes": z.schreib_bytes,
            "dauer_s": round(z.dauer, 6) if erg.dauer_vorhanden else "",
            "werkzeug": "ja" if ist_werkzeug(name) else "nein",
        }
        for rang, (name, z) in enumerate(sortiert(erg.prozesse), 1)
    ]


def mb(b: int) -> str:
    return f"{b / 1024 / 1024:,.1f}"


def markdown_kinder(erg: Ergebnis, top: int) -> list[str]:
    if not erg.eltern_vorhanden:
        return ["", "### Kind-Prozesse der Werkzeuge", "",
                "Nicht gemessen: Spalte `PID`/`Parent PID` fehlt in mindestens einer CSV; Zugriffe von git, python, bash "
                "usw. lassen sich keinem Werkzeug zuordnen."]
    direkt: dict[str, Zaehler] = {}
    for n, z in erg.prozesse.items():
        if ist_werkzeug(n):
            k = n.lower()
            direkt.setdefault(k[:-4] if k.endswith(".exe") else k, Zaehler()).merge(z)
    namen = sorted(set(direkt) | set(erg.kinder_gruppen), key=lambda n: -(direkt.get(n, Zaehler()).zugriffe + erg.kinder_gruppen.get(n, Zaehler()).zugriffe))
    out = ["", "### Kind-Prozesse der Werkzeuge (Parent PID bis zum Werkzeug-Vorfahren)", "",
           "Zugriffe von Prozessen, die selbst kein Werkzeug sind (git, python, bash, ...), aber von einem Werkzeug gestartet wurden "
           "(Eltern-Kette bis `MAX_TIEFE` Stufen; wiederverwendete PIDs: der erste gesehene Prozess einer PID gilt). Docker/WSL "
           f"vorab entfernt ({erg.kinder_docker}).", "",
           "| Werkzeug | direkt: Zugriffe | direkt: Dauer s | Kinder: Zugriffe | Kinder: Schreiben | Kinder: Schreib-MB | Kinder: Dauer s | Gesamt Dauer s |",
           "|---|---|---|---|---|---|---|---|"]
    for n in namen[:top]:
        d, k = direkt.get(n, Zaehler()), erg.kinder_gruppen.get(n, Zaehler())
        gesamt = round(d.dauer + k.dauer, 3) if erg.dauer_vorhanden else "-"
        out.append(f"| {n} | {d.zugriffe} | {round(d.dauer, 3) if erg.dauer_vorhanden else '-'} | {k.zugriffe} | {k.schreiben} | "
                   f"{mb(k.schreib_bytes)} | {round(k.dauer, 3) if erg.dauer_vorhanden else '-'} | {gesamt} |")
    out += ["", "#### Woher kommen die Zugriffe auf Orte ausserhalb der Datenordner (Temp, Git, node_modules, ...)", "",
            "| Ort | Quelle | Lesen | Schreiben | Zugriffe | Lese-MB | Schreib-MB | Dauer s |", "|---|---|---|---|---|---|---|---|"]
    for (o, q), z in sorted(erg.kinder_herkunft.items(), key=lambda kv: (kv[0][0], -kv[1].zugriffe)):
        out.append(f"| {o} | {q} | {z.lesen} | {z.schreiben} | {z.zugriffe} | {mb(z.lese_bytes)} | {mb(z.schreib_bytes)} | "
                   f"{round(z.dauer, 3) if erg.dauer_vorhanden else '-'} |")
    p = sorted(erg.kinder_prozess_ort.items(), key=lambda kv: (-kv[1].schreib_bytes, -kv[1].zugriffe))
    out += ["", f"#### Kind-Prozesse je Ort (Top {top} nach Schreib-MB)", "",
            "| Prozess | Ort | Schreiben | Lesen | Schreib-MB | Dauer s |", "|---|---|---|---|---|---|"]
    for (n, o), z in p[:top]:
        out.append(f"| {n} | {o} | {z.schreiben} | {z.lesen} | {mb(z.schreib_bytes)} | {round(z.dauer, 3) if erg.dauer_vorhanden else '-'} |")
    return out


def markdown_werkzeug(erg: Ergebnis, top: int, schwelle: float) -> list[str]:
    w = zeilen_werkzeug(erg, schwelle)
    anzahl = sum(z.zugriffe for n, z in erg.prozesse.items() if ist_werkzeug(n))
    out = [
        "## Chat-Werkzeuge: Verkehr je Ordner (Orca, claude, codex, opencode, agy/gemini, pi, Notion; `node` unscharf)",
        "",
        f"Zugriffe dieser Prozesse auf C: gesamt: {anzahl}. Rangliste nach Zugriffen der Werkzeug-Prozesse allein, "
        f"nicht nach Anteil an der Last von C: (Hans 12.12.: die Werkzeuge sollen nicht auf C: warten; Docker bleibt auf C:). "
        f"Docker/WSL-Zugriffe dieser Prozesse ({erg.docker_gefiltert}) sind vor der Aggregation entfernt (Docker bleibt auf C:). "
        "**Anteil % nur innerhalb derselben Ordner-Tiefe (Spalte Ebene = Anzahl Pfadteile): Summe der Zugriffe aller Ordner dieser Tiefe = 100 %; "
        "Anteile verschiedener Tiefen sind nicht addierbar (Eltern enthalten ihre Kinder).** "
        f"Umzugsposten = oberster Ordner eines Kandidaten-Programms ohne Anmeldedatei im Ordner (nie Wurzeln wie `.claude`, nie AppData oder AppData\\Local), "
        f"`ja` ab {schwelle} % Anteil in seiner Tiefe (Wert: Bauch, keine Messung; "
        "Konsequenz: darunter kein Vorschlag, per `--schwelle` aenderbar); alle anderen Zeilen nennen den Grund `kein Posten (...)`. "
        + ("Spalte Dauer: Summe der Procmon-Dauer in Sekunden." if erg.dauer_vorhanden
           else "Dauer je Zugriff: in dieser CSV nicht enthalten (Spalte `Duration` fehlt) - Wartezeit nicht gemessen."),
        "",
        "| Rang | Ordner | Ebene | Kandidat | Lesen | Schreiben | Zugriffe | Anteil % | Lese-MB | Schreib-MB | Dauer s | Umzugsposten | Anmeldedateien |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in w[:top]:
        out.append(
            f"| {r['rang']} | `{r['ordner']}` | {r['ebene']} | {r['kandidat'] or '-'} | {r['lesen']} | {r['schreiben']} | {r['zugriffe']} | "
            f"{r['anteil_ebene_prozent']} | {mb(r['lese_bytes'])} | {mb(r['schreib_bytes'])} | {r['dauer_s'] if r['dauer_s'] != '' else '-'} | "
            f"{r['umzugsposten']} | {r['anmeldedateien'] or '-'} |"
        )
    k = zeilen_kategorien(erg)
    out += ["", "### Orte ausserhalb der Datenordner, auf die die Werkzeuge zugreifen", "",
            "| Ort | Lesen | Schreiben | Zugriffe | Lese-MB | Schreib-MB |", "|---|---|---|---|---|---|"]
    for r in k:
        out.append(f"| {r['ort']} | {r['lesen']} | {r['schreiben']} | {r['zugriffe']} | {mb(r['lese_bytes'])} | {mb(r['schreib_bytes'])} |")
    if not k:
        out.append("| keine Zugriffe in Temp, node_modules, Python-Umgebungen, Git-Objekten, Programm-Ordnern | | | | | |")
    out += markdown_kinder(erg, top)
    d = zeilen_dateien(erg, top)
    out += ["", f"### Dateien der Werkzeuge (Top {top} von {len(erg.werkzeug_dateien)}; vollstaendig in `auswertung_werkzeug_dateien.csv`; Anmeldedatei-Namen maskiert)", "",
            "| Rang | Datei | Lesen | Schreiben | Zugriffe | Lese-MB | Schreib-MB |", "|---|---|---|---|---|---|---|"]
    for r in d:
        out.append(f"| {r['rang']} | `{r['datei']}` | {r['lesen']} | {r['schreiben']} | {r['zugriffe']} | {mb(r['lese_bytes'])} | {mb(r['schreib_bytes'])} |")
    return out + [""]


def markdown(erg: Ergebnis, top: int, schwelle: float = SCHWELLE_PROZENT) -> str:
    o = zeilen_ordner(erg)
    p = zeilen_prozesse(erg)
    kand = [r for r in o if r["kandidat"]]
    out = [
        "# Zugriffs-Messung C: je Ordner",
        "",
        f"CSV-Zeilen: {erg.zeilen_gesamt}; gezaehlte Lese-/Schreibzugriffe auf C: (Ergebnis SUCCESS): {erg.zeilen_gezaehlt}.",
        "CSV-Dateien (Zeitspanne = erste/letzte Zeile, Spalte Time of Day): "
        + "; ".join(f"`{d['name']}` {d['zeilen']} Zeilen {d['erste']} bis {d['letzte']}" for d in erg.dateien) + ".",
        f"Spalte Duration: {'ja' if erg.dauer_vorhanden else 'NEIN (Wartezeit nicht gemessen)'}; "
        f"Spalten PID/Parent PID: {'ja' if erg.eltern_vorhanden else 'NEIN (Kind-Prozesse nicht zugeordnet)'}.",
        "Grenze: Dateisystem-Anfragen laut Procmon, nicht die physischen Platten-Vorgaenge "
        "(Cache-Treffer beim Lesen sind enthalten); Ordner-Ebenen 2 bis 5 unter `C:\\Users\\<name>` "
        "(Ebene 1 = Benutzerordner). Anmeldedatei-Namen sind durch `<maskiert>` ersetzt; "
        "die Spalte Anmeldedateien zaehlt nur beobachtete Dateien.",
        "",
        *markdown_werkzeug(erg, top, schwelle),
        f"## Ordner (Top {top} nach Zugriffen gesamt, alle Prozesse)",
        "",
        "| Rang | Ordner | E5-Kandidat | Lesen | Schreiben | Zugriffe | Lese-MB | Schreib-MB | Anmeldedateien |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in o[:top]:
        out.append(
            f"| {r['rang']} | `{r['ordner']}` | {r['kandidat'] or '-'} | {r['lesen']} | {r['schreiben']} | "
            f"{r['zugriffe']} | {mb(r['lese_bytes'])} | {mb(r['schreib_bytes'])} | {r['anmeldedateien'] or '-'} |"
        )
    out += [
        "",
        "## E5-Kandidaten (alle gemessenen Ordner der Kandidaten-Programme, nach Zugriffen)",
        "",
        "| Rang gesamt | Ordner | Kandidat | Zugriffe | Lese-MB | Schreib-MB | Anmeldedateien |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in kand:
        out.append(
            f"| {r['rang']} | `{r['ordner']}` | {r['kandidat']} | {r['zugriffe']} | "
            f"{mb(r['lese_bytes'])} | {mb(r['schreib_bytes'])} | {r['anmeldedateien'] or '-'} |"
        )
    if not kand:
        out.append("| - | keine Zugriffe der Kandidaten-Programme gemessen | | | | | |")
    out += [
        "",
        f"## Prozesse (Top {top})",
        "",
        "| Rang | Prozess | Lesen | Schreiben | Zugriffe | Lese-MB | Schreib-MB | Dauer s |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in p[:top]:
        out.append(
            f"| {r['rang']} | {r['prozess']} | {r['lesen']} | {r['schreiben']} | {r['zugriffe']} | "
            f"{mb(r['lese_bytes'])} | {mb(r['schreib_bytes'])} | {r['dauer_s'] if r['dauer_s'] != '' else '-'} |"
        )
    return "\n".join(out) + "\n"


def schreibe_csv(zeilen: list[dict], ziel: Path) -> None:
    if not zeilen:
        ziel.write_text("", encoding="utf-8")
        return
    with open(ziel, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(zeilen[0]))
        w.writeheader()
        w.writerows(zeilen)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("csv", type=Path, nargs="+", help="Procmon-CSV-Export(e), eine je Aufzeichnungsteil (roh.csv roh-1.csv ...)")
    ap.add_argument("--teilweise", action="store_true",
                    help="auch auswerten, wenn zu einem Aufzeichnungsteil (roh-1.pml) keine CSV gegeben ist (Ergebnis deckt dann nur einen Teil der Zeit)")
    ap.add_argument("--out", type=Path, default=None, help="Ausgabeordner (Standard: Ordner der CSV)")
    ap.add_argument("--top", type=int, default=40, help="Zeilen je Rangliste im Markdown")
    ap.add_argument("--schwelle", type=float, default=SCHWELLE_PROZENT,
                    help="Umzugsposten ab diesem Anteil (Prozent) an den Zugriffen der Werkzeug-Prozesse")
    ap.add_argument("--ueberlappung", action="store_true", help="auch auswerten, wenn sich die Zeitspannen der CSVs ueberlappen")
    a = ap.parse_args(argv)
    fehlt = fehlende_teile(a.csv)
    if fehlt and not a.teilweise:
        print("FEHLER: zu diesen Aufzeichnungsteilen fehlt die CSV: " + ", ".join(fehlt)
              + " (die Auswertung wuerde nur einen Teil der Zeit decken; --teilweise erlaubt das ausdruecklich).", file=sys.stderr)
        return 2
    erg = lese_csv(a.csv)
    doppelt = ueberlappungen(erg.dateien)
    if doppelt and not a.ueberlappung:
        print("FEHLER: Zeitspannen ueberlappen, Ereignisse waeren doppelt gezaehlt: " + "; ".join(doppelt)
              + " (--ueberlappung erlaubt das ausdruecklich).", file=sys.stderr)
        return 2
    out = a.out or a.csv[0].parent
    out.mkdir(parents=True, exist_ok=True)
    (out / "auswertung.md").write_text(markdown(erg, a.top, a.schwelle), encoding="utf-8")
    schreibe_csv(zeilen_ordner(erg), out / "auswertung_ordner.csv")
    schreibe_csv(zeilen_prozesse(erg), out / "auswertung_prozesse.csv")
    schreibe_csv(zeilen_werkzeug(erg, a.schwelle), out / "auswertung_werkzeug_ordner.csv")
    schreibe_csv(zeilen_dateien(erg), out / "auswertung_werkzeug_dateien.csv")
    schreibe_csv(zeilen_kategorien(erg), out / "auswertung_werkzeug_orte.csv")
    schreibe_csv(zeilen_kinder(erg), out / "auswertung_werkzeug_kinder.csv")
    print(f"Auswertung: {out / 'auswertung.md'} ({erg.zeilen_gezaehlt} Zugriffe auf C:)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
