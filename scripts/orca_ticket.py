"""Orca-only Ticket-Start `auf` (E7.10d), Ticket-Ende `ende` (E7.10a), Lage `lage` (E7.11e)
und Neustart `neustart` (E7.11h).

Legacy (`ticket_sitzung.py`) bleibt Bibliothek, kein Desktop-Weg, und unveraendert.
`auf`: Ticket finden/anlegen, Orca legt Ordner+Zweig an (ohne Sitzung), Auftrag.md mit
Zeile `Starter:`, Marke `laeuft`, erst dann startet die Sitzung (`orca agent launch`).
`neustart`: markiert genau einen ruhenden Chat und startet im selben Ordner einen frischen
Chat ueber denselben Start-Kern wie `auf`; das Werkzeug kommt aus dem Feld `agent` des alten
Chats (`--agent` ueberschreibt ausdruecklich), das Modell nach derselben Regel wie bei `auf`;
nichts wird beendet.
`lage`: je offenem Ticket eine Zeile Nummer · Sitzungszustand · Meldungs-Marke; antwortet
Orca nicht, steht "Orca nicht erreichbar: <Grund>" statt einer leeren Liste (Exit 1). Ist nur ein
Fremd-Host (z. B. razer) nicht erreichbar, kommt die Liste laut unvollstaendig: Tickets ohne lokalen
Ordner = `unbekannt (Host ... nicht erreichbar ...)`, Kopf-/Fusszeile UNVOLLSTAENDIG, WARNUNG auf
stderr und Exit 3 (nie 0, damit niemand die Liste als vollstaendig liest).

Die lesenden Modi benutzen den vorhandenen origin/main-Stand OHNE fetch
(fetch veraendert Git-Metadaten). Der wirkende Lauf holt origin vor der Pruefung.
Keine eigenen Zeitgrenzen: Git/Orca enden mit ihrem Ergebnis; die importierte
gh-Naht behaelt ihre dokumentierten 60 s, die Tafel ihre 8/60 s. Einzige Orca-Grenze ist
die, die `wieder` fuer seine Starter-Abfrage mitgibt (`ticket_sitzung.STARTER_ABFRAGE_ZEIT`).
"""

import argparse
import ast
import base64
import collections
import importlib.util
import inspect
import io
import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
ERZEUGNISSE = frozenset((
    "regeln/MEMORY.md", "docs/referenz/REFERENZ_Regelkarte-Uebersicht.md",
    "scripts/regeln_lagen.json",
))
# Wiederherstellbare Zwischenspeicher (Messung 2026-11-24). Legacy kennt
# __pycache__, .pytest_cache und .ruff_cache bereits. node_modules gilt nur am
# .opencode-Praefix als bekannt (Einwand 2, Runde 5): allein das vom Werkzeug
# erzeugte Verzeichnis ist gemessen (2026-11-24: 3668 Dateien je Ordner, von
# OpenCode beim Start installiert); eigene Arbeit in einem beliebigen anderen
# node_modules bleibt unbekannt und wird ohne Einzelwort nicht geloescht.
# Hier nur die fehlenden Komponenten/Endungen ergaenzen.
CACHE_KOMPONENTEN = frozenset((".mypy_cache",))
CACHE_ENDUNGEN = (".pyc",)
TICKET_ZWEIG = re.compile(r"^ticket/([1-9][0-9]*)-.+$")
# Razer-Klon als registrierter Arbeitsbereich: gemessen 2026-12-01, selector_not_found
# fuer den Home-Ordner (gl11_e6_orca_json_roh.txt Z.181-190); Fern-Anlage startet im Klon.
RAZER_KLON = r"C:\ks\Bau_System"
# 0.5 s Lesepause: Router-Auftrag #3202 (Lebenszeichen), technische Wahl;
# Konsequenz: hoechstens zwei Terminal-Abfragen je Sekunde, kein Busy-Polling.
FERN_LESEPAUSE_S = 0.5
ORCA_BEFEHL = ("orca",)    # eine Stelle fuer den Programmnamen; der Test setzt sein haengendes Ersatz-Programm
UNBEKANNT_BLEIBT = "Ordner bleibt stehen (unbekannte ignorierte Dateien)"
# Einordnung einer Orca-Sitzung fuer den Start (Einwand 1): diese Zustaende heissen "der Zug
# laeuft noch" (`orca agent list --help`: working, blocked, waiting oder done). NUR `done`
# heisst "Zug zu Ende"; erreichbar bleibt eine fertige Sitzung mit offenem Chat (Messung M14
# 2026-11-21: `orca orchestration send` stellt an `done` mit offenem Chat zu; M15: an
# geschlossenem Chat `session_caller_not_live`).
ERREICHBARE_ZUSTAENDE = frozenset(("working", "blocked", "waiting"))
# E7.11h (Befund #1123, 2026-11-29): `neustart` uebernimmt das Werkzeug aus dem Feld `agent`
# des alten Chats (bei der Fortsetzung der juengste vermerkte Alt-Chat); `--agent` ueberschreibt
# ausdruecklich. Die Installationspruefung laeuft vor jeder Aenderung ueber `werkzeug_installiert`
# (Einwand 1, Audit 15cc51d520d6); es gibt keinen stillen Rueckfall auf `claude`.
# Handgriff, wenn das Start-Werkzeug nicht bestimmbar oder nicht installiert ist.
NEUSTART_AGENT_HANDGRIFF = "`--agent <Werkzeug>` angeben"
# #2982 (E7.12b-Nachtrag): Wert = festes Start-Modell fuer `auf`/`neustart --agent opencode`
# ohne `--model`.
# Quelle: Router-Entscheid 2026-11-29 (Ticket-Sitzung ist Steuer-Rolle), Freigabe `routing` in der
# Modellkarte. Konsequenz: OpenCode nimmt nicht mehr seinen wechselnden Zustands-Standard
# (gemessen 2026-11-29: `opencode/big-pickle`, APIError 403); entzieht die Karte dem Modell die
# Freigabe, bricht der Start vor jeder Aenderung ab; `--model` ueberschreibt den Wert.
OPENCODE_VORGABE_MODELL = "openai/gpt-6.1-terra"
# SYS-OPENHANDS-01 E7.12d: Orca-Name des Werkzeugs -> Name der CLI in der Modellkarte (Tabelle B).
# Konsequenz: `--agent antigravity --model <m>` wird gegen die `routing`-Freigaben von `agy` geprueft.
MODELLKARTE_CLI_ALIAS = {"antigravity": "agy"}
# E7.12d: synthetisches Praefix, das nur die Modellkarte/das Register fuehrt (`agy/<modell>`,
# Quelle: `scripts/model_registry.py:864-889`; `scripts/cli_adapter.py:1634` streift es vor
# `agy --model` ab). Konsequenz: `--model` nimmt rohe ID oder Karten-Namen, an Orca geht immer
# die rohe CLI-ID.
MODELLKARTE_MODELL_PRAEFIX = {"antigravity": "agy/"}
ALT_CHAT_ZEILE = re.compile(r"^Alt-Chat: orca_session_id:([^\s]+)$", re.MULTILINE)
# E7.12i: 2 s Pause, M52 [G] 2026-12-03 (Median Abfrage 0,74–0,80 s):
# rund 2,8 s zwischen Lesungen, kein Busy-Polling; keine Wartezeit-Obergrenze.
SELBST_TAKT_S = 2
# 6 unveraenderte done-Lesungen, M52: Flackern 3,0/5,4 s; BAUCH, n=2.
# Konsequenz: rund 14 s stabile Ruhe vor Start, Reset bei working/updatedAt-Wechsel.
SELBST_DONE_LESUNGEN = 6
# Genau eine Wiederholung: Kern Halt (5), zweiter Ausfall beendet ohne Start.
SELBST_WIEDERHOLUNGEN = 1
SELBST_AKTIV = frozenset(("anmeldung", "wartet", "startet", "starter"))
SELBST_GESPERRT = frozenset(("unklar", "ruecknahme_offen"))
SELBST_ENDE = frozenset(("fehler", "abgebrochen", "chat_geschlossen", "zurueckgezogen", "erledigt"))
SELBST_FEHLER = frozenset(("fehler", "abgebrochen", "unklar", "ruecknahme_offen"))


EXIT_LAGE_UNVOLLSTAENDIG = 3  # `lage`: Fremd-Host nicht erreichbar, Liste laut unvollstaendig
# Exit 4 ist frei (1 Abbruch, 2 argparse, 3 EXIT_LAGE_UNVOLLSTAENDIG): `auf --titel` haelt damit an,
# wenn die Entscheidung bei Hans liegt - bei aehnlichen offenen Tickets fehlt `--eltern`/`--eigenstaendig`
# oder ein Treffer in `--trotz`, bei 0 Treffern fehlt `--eltern`/`--eigenstaendig` (beides Exit 4, nichts
# angelegt).
EXIT_ENTSCHEIDUNG = 4


class Abbruch(RuntimeError):
    """Lauter Fehler, vor Wirkung ohne Aenderung, danach mit Zwischenstand."""


class EntscheidungFehlt(Abbruch):
    """`auf --titel` haelt an, weil die Entscheidung bei Hans liegt: aehnliche offene Tickets ohne
    `--eltern`/`--eigenstaendig`, ein Treffer ohne oder mit unvollstaendigem `--trotz`, und 0 Treffer
    ohne `--eltern`/`--eigenstaendig` (hier entscheidet der Aufrufer den Weg, nicht das Set); Exit
    `EXIT_ENTSCHEIDUNG`, nichts angelegt."""


def fehlertext_ohne_wiederholung(text):
    """Fehlertext ohne die Fassung, die die aufrufende Meldung schon selbst traegt (Befund 7): `Naht.gh`
    reicht den gh-Text fertig formuliert weiter (`ABBRUCH: … Nichts angelegt.`), deshalb stuende beides
    sonst doppelt in der Meldung - einmal reicht."""
    text = text.strip()
    if text.startswith("ABBRUCH:"):
        text = text[len("ABBRUCH:"):].strip()
    for schluss in ("Nichts angelegt.", "Nichts angelegt"):
        if text.endswith(schluss):
            text = text[: -len(schluss)].rstrip()
            break
    return text


def reparaturtext_unterticket(fehler, titel, eltern):
    """Meldung, wenn die Anlage mit `--parent` scheitert (SYS-TICKET-DOPPEL-01): die Verknuepfung ist ein
    eigener Schritt auf GitHub, der Reparaturweg nennt sie ausdruecklich. EINE Stelle - `Naht.ticket_holen`
    haengt den Text im echten Weg an den gh-Fehler; `_issue_anlegen()` reicht nur noch durch."""
    return (f"{fehlertext_ohne_wiederholung(fehler)}\nUnter-Ticket ungewiss: Nummer am Issue ermitteln "
            "(neuestes Ticket mit diesem Titel: "
            f"gh issue list --search \"{titel} in:title\" --state open), dann gh issue edit <neu> "
            f"--parent {eltern}")


class MehrereWerkstuecke(Abbruch):
    """Mehr als ein Werkstueck je Ticket; der Sammel-Lauf listet die Pfade statt abzubrechen."""

    def __init__(self, nr, pfade):
        self.pfade = ", ".join(str(p) for p in pfade)
        super().__init__(f"Mehrere Werkstuecke zu #{nr} ({self.pfade}); nichts geraeumt")


class OrcaAusfall(Abbruch):
    """Orca antwortet nicht; `lage` nennt den Grund statt einer leeren Liste (E7.11e)."""


class SelbstStartUnklar(Abbruch):
    """Ein WMI-Auftrag kann schon ausgefuehrt sein; keine automatische Wiederholung."""


class KindArbeitet(Abbruch):
    """Im Ordner arbeitet wieder eine Sitzung (E7.12f): ein eigener Fall, damit der Sammel-Lauf
    dieses Ticket ueberspringt, statt den ganzen Lauf zu beenden (Plan E7.12f (i), Vorgabe (a)).

    `kern` ist die Zeile ohne den `ergebnis()`-Vorspann (Sitzung, Zustand, ehrlicher Stand);
    der Sammel-Lauf druckt sie als `#<nr>: übersprungen: <kern>` (Vorgabe (b))."""

    def __init__(self, text, *, kern=None):
        super().__init__(text)
        self.kern = kern or str(text)


class ElternKonflikt(Abbruch):
    """Der Orca-Eintrag eines Werkstuecks haengt in Orca unter einem anderen Eltern-Eintrag
    (E5-Regel, `eltern_konflikt`); der Sammel-Lauf listet das statt abzubrechen."""

    def __init__(self, pfad, fremd, steuer_pfad, steuer):
        self.pfad = str(pfad)
        self.fremd = str(fremd)
        erwartet = (f"{steuer_pfad} ({steuer['id']})" if isinstance(steuer, dict)
                    else f"{steuer_pfad} ohne Orca-Eintrag")
        super().__init__(f"Werkstueck {pfad}: Eltern-Konflikt - haengt in Orca unter {fremd!r} "
                         f"statt unter dem Steuer-Ordner {erwartet}; nichts geraeumt")


def norm(pfad):
    return os.path.normcase(os.path.realpath(pfad))


def orca_repos(naht):
    """Repo-Liste an der Orca-Grenze vollstaendig pruefen, bevor ein Verbraucher sie nutzt."""
    daten = naht.orca("repo", "list")
    repos = daten.get("repos") if isinstance(daten, dict) else daten
    if not isinstance(repos, list):
        raise Abbruch("Orca-Repo-Liste unlesbar: repos ist keine Liste")
    for i, repo in enumerate(repos, 1):
        if not isinstance(repo, dict):
            raise Abbruch(f"Orca-Repo-Liste unlesbar: Eintrag {i} ist kein Objekt")
        for feld in ("path", "id"):
            if not isinstance(repo.get(feld), str) or not repo[feld].strip():
                raise Abbruch(f"Orca-Repo-Liste unlesbar: Eintrag {i} ohne gueltiges {feld}")
    return repos


def git_common_dir(naht, pfad):
    """Gemeinsames Git-Verzeichnis (git-common-dir) eines Pfads; None, wenn der Ordner fehlt
    oder kein Git-Repository ist. Der Pfadvergleich laeuft ueber dieses Verzeichnis, nicht
    ueber den Anmelde-Ordner (Befund Chef #867, 2026-11-26)."""
    if not pfad or not os.path.isdir(pfad):
        return None
    try:
        return naht.git("rev-parse", "--path-format=absolute", "--git-common-dir",
                        cwd=pfad).stdout.strip()
    except Abbruch:
        return None


def orca_repo_wurzeln(naht):
    """norm-Pfad -> Orca-Repo-Id je Repo aus `orca repo list`; Grundlage des ende-Schutzes."""
    return {norm(r["path"]): r["id"] for r in orca_repos(naht)}


class Naht:
    """Ein ersetzbarer Adapter fuer Prozesse UND importierte Legacy-Effekte.

    Scoped Bindung der alten gh-Helfer: feste Repo-Bindung fuer Issue-Befehle
    (auch Marken und Tafel). GraphQL bindet sein Project ueber Query-Variablen,
    nicht ueber das dort ungueltige --repo. Kein Legacy-Dateitouch. Vor Wirkung
    sind Warnungen Fehler; Abschluss-Nachzug gibt sie an die Ergebnis-Zeile weiter.
    """

    def __init__(self):
        import halte_tafel
        import nachzug
        import ticket_sitzung
        self.legacy = ticket_sitzung
        self.tafel = halte_tafel
        self.nachzug = nachzug
        self._gh_original = ticket_sitzung._gh
        self.repo = None

    def prozess(self, argv, cwd, erlaubt=(0,), zeit=None):
        """`zeit` (Sekunden) gibt nur der Aufrufer vor; dann geht die Ausgabe ueber Dateien statt
        Leitungen: ein Kind-Prozess des Programms haelt sonst die Leitung offen, und `run` kehrt
        trotz abgelaufener Zeit nicht zurueck (`subprocess.TimeoutExpired`)."""
        kw = {"cwd": cwd, "check": False, "stdin": subprocess.DEVNULL,
              "env": {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"},
              **verborgen_kwargs()}
        if zeit is None:
            p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", **kw)  # noqa: PLW1510 - check=False in kw
        else:
            with tempfile.TemporaryFile() as aus, tempfile.TemporaryFile() as fehler:
                p = subprocess.run(argv, stdout=aus, stderr=fehler, timeout=zeit, **kw)  # noqa: PLW1510 - check=False in kw
                aus.seek(0)
                fehler.seek(0)
                p.stdout = aus.read().decode("utf-8", errors="replace")
                p.stderr = fehler.read().decode("utf-8", errors="replace")
        if p.returncode not in erlaubt:
            raise Abbruch(f"{' '.join(argv)}: Exit {p.returncode}: {p.stderr.strip()} {p.stdout.strip()}")
        return p

    def git(self, *args, cwd=ROOT, erlaubt=(0,), zeit=None):
        """`zeit` gibt nur das Schliessen-Angebot vor (E7.12f (ii)); `ende` ruft ohne."""
        if zeit is None:
            return self.prozess(["git", *args], cwd, erlaubt)
        return self.prozess(["git", *args], cwd, erlaubt, zeit=zeit)

    def bau_repo(self):
        """`<owner>/<name>` des Bau-Systems: einmal je Lauf aus `gh repo view` (cwd der Legacy-
        gh-Naht = Bau-System-Skripte), nie fest eingetragen."""
        if self.repo is None:
            try:
                roh = self._gh_original("repo", "view", "--json", "nameWithOwner")
            except SystemExit as exc:
                raise Abbruch(str(exc)) from exc
            self.repo = json.loads(roh)["nameWithOwner"]
        return self.repo

    def gh(self, *args, zeit=None):
        try:
            if args[0] == "issue" and "--repo" not in args:
                args = (*args, "--repo", self.bau_repo())
            if zeit is None:
                return self._gh_original(*args)
            return self._gh_original(*args, zeit=zeit)
        except SystemExit as exc:
            raise Abbruch(str(exc)) from exc

    def orca(self, *args, zeit=None):
        """Orca-Antwort an der Systemgrenze. Antwortet Orca nicht (Programm nicht startbar, Exit, kein
        JSON, `ok` fehlt oder ist nicht true), ist das `OrcaAusfall` - `lage` nennt dann "Orca nicht
        erreichbar: <Grund>" statt einer leeren Liste (E7.11e). Ein Schema-Fehler IN einer gelieferten
        Antwort bleibt `Abbruch` (Einwand 2, Audit 5b9f6030a67d): `ok:true` ohne `result` oder mit
        unbrauchbarem `result`-Typ bricht benannt ab, statt ein stilles `KeyError` zu werfen -
        je Ticket zaehlt das fuer `lage` als "unbekannt (<Ursache>)", fuer `auf`/`ende` bleibt es
        ein Abbruch. `zeit`: Zeitgrenze des Aufrufers (nur `wieder`, E7.11k); ueberschritten ist
        das ebenfalls `OrcaAusfall`."""
        grenze = {} if zeit is None else {"zeit": zeit}
        try:
            daten = json.loads(self.prozess([*getattr(self, "orca_befehl", ORCA_BEFEHL), *args, "--json"], ROOT, **grenze).stdout)
        except subprocess.TimeoutExpired as exc:
            raise OrcaAusfall(f"Zeitgrenze {zeit} s") from exc
        except (Abbruch, OSError, json.JSONDecodeError) as exc:
            raise OrcaAusfall(str(exc)) from exc
        if not isinstance(daten, dict) or daten.get("ok") is not True:
            raise OrcaAusfall("orca: " + json.dumps(daten, ensure_ascii=False))
        if "result" not in daten:
            raise Abbruch(f"orca {' '.join(args)}: ok:true, aber result fehlt; "
                          "Orca-Antwort-Schema pruefen")
        if not isinstance(daten["result"], (dict, list)):
            raise Abbruch(f"orca {' '.join(args)}: ok:true, aber result ist "
                          f"{type(daten['result']).__name__}, weder Objekt noch Liste; "
                          "Orca-Antwort-Schema pruefen")
        return daten["result"]

    def rolle(self, cwd):
        return self.nachzug._rolle(cwd)

    def windows(self):
        return os.name == "nt"

    def kennung(self, pid=None):
        import prozess_kennung as pk
        pid = os.getpid() if pid is None else pid
        start = pk._pid_start_time_iso(pid)
        if start is None:
            raise Abbruch(f"Prozess {pid}: Startzeit nicht bestimmbar")
        return {"pid": pid, "startzeit": start}

    def prozess_lebt(self, eigner):
        """Drei Zustaende: unbekannt sperrt, eine wiedervergebene PID ist nicht der Eigner."""
        import prozess_kennung as pk
        if not isinstance(eigner, dict) or not isinstance(eigner.get("pid"), int):
            return None
        lebt = pk._pid_alive(eigner["pid"])
        if lebt is not True:
            return lebt
        start = pk._pid_start_time_iso(eigner["pid"])
        if start is None or not eigner.get("startzeit"):
            return None
        return start == eigner["startzeit"]

    def pause(self):
        time.sleep(SELBST_TAKT_S)

    def prozess_beenden(self, eigner):
        """Nur den identischen Warte-Prozess am gehaltenen Windows-Handle beenden."""
        import prozess_kennung as pk
        if self.prozess_lebt(eigner) is False:
            return
        # Windows SDK: PROCESS_TERMINATE | QUERY_LIMITED_INFORMATION | SYNCHRONIZE.
        # Der Griff haelt das Objekt fest; kein taskkill gegen eine nackte PID.
        rechte = pk._PROCESS_TERMINATE | pk._PROCESS_QUERY_LIMITED_INFORMATION | pk._SYNCHRONIZE
        handle = pk._win_handle(eigner["pid"], rechte)
        if not handle:
            raise Abbruch("Warte-Prozess nicht sicher beendbar: Prozess-Griff fehlt")
        k = pk._win_api()["k"]
        try:
            ticks = pk._win_start_filetime(handle)
            if ticks is None:
                raise Abbruch("Warte-Prozess nicht sicher beendbar: Startzeit am Griff fehlt")
            start = (pk._FILETIME_EPOCHE + pk.timedelta(microseconds=ticks // 10)).isoformat()
            if start != eigner["startzeit"]:
                raise Abbruch("Warte-Prozess nicht sicher beendbar: andere Startzeit, kein Kill")
            zustand = k.WaitForSingleObject(handle, 0)
            if zustand == pk._WAIT_OBJECT_0:
                return
            if zustand != pk._WAIT_TIMEOUT or not k.TerminateProcess(handle, 1):
                raise Abbruch("Warte-Prozess beenden verweigert; kein Tod zugesichert")
            # INFINITE (Windows SDK), keine Zeitgrenze: erst Tod bestaetigt den Stopp.
            if k.WaitForSingleObject(handle, 0xFFFFFFFF) != pk._WAIT_OBJECT_0:
                raise Abbruch("Warte-Prozess: Tod am Griff nicht bestaetigt")
        finally:
            k.CloseHandle(handle)

    def orca_pfad(self):
        pfad = shutil.which(ORCA_BEFEHL[0])
        if not pfad:
            raise Abbruch("orca im Sitzungs-PATH nicht auffindbar; kein Warte-Prozess gestartet")
        return pfad

    def abgekoppelt_starten(self, argv, cwd):
        """WMI F33 (M55 Zug-Ende bestanden). Unbestimmte Antwort ist niemals ein Fehlstart."""
        # graph_starter setzt beim Import stdout/sys.path um. Seine Vorlage daher
        # lesend laden (Plan Import-Risiko (v)), nicht ausfuehren oder kopieren.
        quelle = importlib.util.find_spec("graph_starter").loader.get_source("graph_starter")
        werte = {}
        for knoten in ast.parse(quelle).body:
            if isinstance(knoten, ast.Assign) and len(knoten.targets) == 1:
                ziel = knoten.targets[0]
                if isinstance(ziel, ast.Name) and ziel.id in ("_WMI_START_PS1", "_WMI_SHOW_WINDOW"):
                    werte[ziel.id] = ast.literal_eval(knoten.value)
                elif isinstance(ziel, ast.Name) and ziel.id == "_WMI_ANTWORT_RE":
                    werte[ziel.id] = re.compile(ast.literal_eval(knoten.value.args[0]))
        if not self.windows():
            raise Abbruch("--selbst braucht den Windows-Start ueber WMI")
        with tempfile.TemporaryDirectory(prefix="ks_neustart_") as tmp:
            ps1, param = Path(tmp) / "start.ps1", Path(tmp) / "param.json"
            ps1.write_text(werte["_WMI_START_PS1"], encoding="utf-8-sig")
            param.write_text(json.dumps({"commandline": subprocess.list2cmdline(argv),
                                         "cwd": str(cwd), "show_window": werte["_WMI_SHOW_WINDOW"]}),
                             encoding="utf-8")
            try:
                # 60 s aus graph_starter._starte_lauf: haengender WMI-Aufruf wird
                # unklar (gesperrt), nie als sicher gescheitert freigegeben.
                r = self.prozess(["powershell.exe", "-NoProfile", "-NonInteractive",
                                  "-ExecutionPolicy", "Bypass", "-File", str(ps1), str(param)],
                                 cwd, erlaubt=(0, 1), zeit=60)
            except (OSError, Abbruch, subprocess.TimeoutExpired) as exc:
                raise SelbstStartUnklar(f"WMI-Start nicht sicher bestimmbar: {exc}") from exc
        antwort = werte["_WMI_ANTWORT_RE"].search(r.stdout or "")
        if antwort and antwort.group(1) != "0":
            raise Abbruch(f"WMI-Start fehlgeschlagen: {r.stdout.strip()} {r.stderr.strip()}")
        if r.returncode != 0 or not antwort or int(antwort.group(2)) <= 0:
            raise SelbstStartUnklar(f"WMI-Start nicht sicher bestimmbar: {r.stdout} {r.stderr}")
        return int(antwort.group(2))

    def bekannt(self, pfad):
        # plan/_runtime ist absichtlich NICHT aufgenommen (M9 noch offen) - und zwar vor jeder
        # Bekannt-Regel: sonst machten die Zusatz-Ausnahmen (node_modules, .pyc u. a.) eine Datei
        # darunter "bekannt", und Tafel `abschluss=aus` loeschte sie ohne Einzelwort.
        p = pfad.replace("\\", "/").rstrip("/")
        if p == "plan/_runtime" or p.startswith("plan/_runtime/"):
            return False
        teile = p.split("/")
        # Einwand 2 (Runde 5): nur das gemessene, vom Werkzeug erzeugte `.opencode/node_modules`
        # ist bekannt; jedes andere node_modules bleibt unbekannt.
        opencode_module = any(a == ".opencode" and b == "node_modules"
                              for a, b in itertools.pairwise(teile))
        return (p in ERZEUGNISSE or self.legacy._weg_ist_wegwerf(p)
                or opencode_module
                or bool(CACHE_KOMPONENTEN.intersection(teile))
                or p.endswith(CACHE_ENDUNGEN))

    def stellung(self, nr):
        return self.halte_stellung(nr, "abschluss")

    def halte_stellung(self, nr, schluessel):
        """Stellung einer Halte-Tafel-Zeile; `abschluss` fuer `ende`, `h7` fuer `neustart`
        (E7.11h). Dieselbe Lesung und dieselben Meldungen wie bisher."""
        with self.gebunden():
            st, herkunft, meldungen = self.tafel.stellung(str(nr), schluessel)
        if meldungen:
            raise Abbruch("Halte-Tafel: " + "; ".join(meldungen))
        if st not in ("an", "semi", "aus"):
            raise Abbruch("Halte-Tafel: unbekannte Stellung " + str(st))
        return st, herkunft

    def protokoll(self, nr, stellung, herkunft):
        with self.gebunden():
            rc = self.tafel.protokoll_schreiben(
                str(nr), "abschluss", stellung,
                frage=f"Ticket #{nr} schliessen und Ordner raeumen?",
                wahl="vorlaeufig schliessen; Loeschen nur mit Hans' Wort" if stellung == "semi"
                else "schliessen; nur bekannte Hilfsdateien ohne Einzelwort loeschen",
                grund=f"Gelandet und sauber; abschluss={stellung} ({herkunft}); Entscheidung 9 #2678",
                rueckholweg="Ticket wieder oeffnen; Loeschung ist nicht rueckholbar",
                gegencheck=self.tafel.GEGENCHECK_ENTFAELLT)
        if rc != 0:
            raise Abbruch(f"Halt-Protokoll: Exit {rc}; nicht weiter geschlossen/geloescht")

    def marke(self, nr):
        warnungen = []
        with self.gebunden(warnungen):
            self.legacy._laeuft_marke(nr, False)
        return "; ".join(warnungen)

    def board(self):
        warnungen = []
        with self.gebunden(warnungen):
            self.legacy._board_abgleich()
        return "; ".join(warnungen)

    # --- nur fuer `auf` (E7.10d): duenne Huellen um Legacy-Bibliotheksfunktionen ---

    def marke_setzen(self, nr):
        warnungen = []
        with self.gebunden(warnungen):
            self.legacy._laeuft_marke(nr, True)
        return "; ".join(warnungen)

    def ticket_holen(self, nr, titel, ziel, dringlichkeit, projekt, eltern=None):
        """Ticket finden (nr) oder anlegen (titel); Legacy-sys.exit wird zu Abbruch. `eltern` haengt das
        neue Ticket in EINEM Schritt als Unter-Ticket an (`gh issue create --parent <nr>`).

        Scheitert die Anlage mit `eltern`, traegt die Meldung den Reparaturweg fuer die Verknuepfung.
        Das steht hier und nicht in `_issue_anlegen()` (Befund 1): `gebunden()` ersetzt dort `_gh` und
        macht aus dem gh-`SystemExit` einen `Abbruch`, der im alten `except SystemExit` nie ankam -
        EINE Stelle, die beide Formen faengt."""
        try:
            with self.gebunden():
                if nr is not None:
                    return self.legacy._issue_finden(self.legacy.nr_pruefen(nr))
                try:
                    return self.legacy._issue_anlegen(titel, ziel, dringlichkeit, projekt, eltern=eltern)
                except SystemExit as exc:
                    if eltern is None or titel is None:
                        raise
                    raise Abbruch(reparaturtext_unterticket(str(exc.code), titel, eltern)) from exc
                except Abbruch as exc:
                    if eltern is None or titel is None:
                        raise
                    raise Abbruch(reparaturtext_unterticket(str(exc), titel, eltern)) from exc
        except SystemExit as exc:
            raise Abbruch(str(exc.code)) from exc

    def projekt(self, issue):
        try:
            return self.legacy._issue_projekt(issue)
        except SystemExit as exc:
            raise Abbruch(str(exc.code)) from exc

    def kurzname(self, titel):
        return self.legacy.kurzname(titel)

    def basis(self):
        """Ticket-Wurzel aus ticket_sitzung.basis(): KS_TICKET_WORKTREES oder STANDARD_BASIS."""
        return Path(self.legacy.basis(SimpleNamespace(worktrees_dir=None)))

    def repo_id(self, pfad=None, *, anlegen=False):
        """Orca-Repo-Id des Hauptordners, bestimmt über das gemeinsame Git-Verzeichnis (Befund
        Chef #867, 2026-11-26): Orca führt das Repo unter dem Pfad, an dem es angemeldet wurde
        (Chef-Worktree 867), nicht unter dem Hauptordner — aber `git rev-parse
        --git-common-dir` liefert für den Hauptordner und jeden Worktree desselben Repos
        dasselbe Verzeichnis. Eine unlesbare Repo-Liste bricht ab; nicht vorhandene Ordner
        werden übersprungen und im Zuordnungsfehler genannt. Kein geratener Treffer."""
        haupt_pfad = self.legacy.wurzeln.DEFAULT_MAIN_ROOT if pfad is None else pfad
        haupt_verz = git_common_dir(self, haupt_pfad)
        if haupt_verz is None:
            raise Abbruch(f"Gemeinsames Git-Verzeichnis des Hauptordners {norm(haupt_pfad)} "
                          "nicht feststellbar; Orca-Zuordnung unmoeglich")
        haupt_verz = norm(haupt_verz)
        zeilen, treffer = [], []
        for r in orca_repos(self):
            pfad = r.get("path", "")
            if r.get("kind") != "git":
                zeilen.append(f"- id={r.get('id')} · path={pfad} · git-common-dir="
                              f"nicht betrachtet (kind: {r.get('kind')!r})")
                continue
            verz = git_common_dir(self, pfad)
            if verz is None:
                zeilen.append(f"- id={r.get('id')} · path={pfad} · git-common-dir="
                              "nicht feststellbar (Ordner fehlt oder kein Git-Repository); übersprungen")
                continue
            verz = norm(verz)
            zeilen.append(f"- id={r.get('id')} · path={pfad} · git-common-dir={verz}")
            if verz == haupt_verz:
                treffer.append(r.get("id"))
        if not treffer and anlegen:
            self.orca("repo", "add", "--path", str(haupt_pfad))
            # Nicht die Antwortform von add raten: dieselbe Zuordnung erneut lesen.
            return Naht.repo_id(self, haupt_pfad)
        if len(treffer) != 1:
            raise Abbruch(
                f"Orca-Repo des Hauptordners nicht eindeutig über das Git-Verzeichnis: "
                f"{len(treffer)} Treffer (erwartet: 1); Hauptordner {norm(haupt_pfad)} · "
                f"git-common-dir {haupt_verz}\n" + "\n".join(zeilen))
        return treffer[0]

    def grundkopie_pfad(self, projekt):
        return self.legacy._ablage() / projekt / self.legacy.GRUNDKOPIE

    def legacy_git(self, *args, cwd=None, check=True):
        """Legacy-`git` auf der Naht: die Bibliothek oeffnet keinen zweiten Prozess-Weg, und ein
        Test ersetzt einen Prozess statt jeder Legacy-Funktion. `check=False` fragt nur nach
        einem Bestand; Legacy deutet den Exit selbst, deshalb darf er hier jeder sein."""
        return self.git(*args, cwd=cwd or ROOT, erlaubt=(0,) if check else (0, 1, 128))

    def werkstueck_anlegen(self, nr, projekt, zweig):
        """Ausgang B (M21b): Legacy legt Grundkopie und Werkstueck an - der einzige Anlageweg.

        Es gibt keinen `orca worktree create`-Zweig fuer Werkstuecke (kein zweiter Weg); der
        Ordnername bleibt `<nr>`, damit der Bau-Graph den Ordner findet. Prozesse und gh laufen
        ueber diese Naht (dieselbe Bindung wie Marke/Board). Das Kind laeuft in der Fremd-
        Grundkopie und setzt Marke/Board selbst; es erbt deshalb `GH_REPO=<Bau-System-Repo>`
        (gh liest die Variable), damit nie ein gleich nummeriertes Fremd-Issue gemeint ist.
        Das Kind (Legacy-`start`) meldet
        `Ticket-Ordner:`/`Zweig:` auf stdout und setzt Marke wie Board noch einmal - idempotent
        und unschaedlich; seine Ausgabe wird eingefangen, damit `auf` genau eine Ergebniszeile
        ausgibt statt die Kind-Zeile als zweiten Steuer-Ordner zu lesen. Ein `sys.exit` wird
        zum Abbruch; die Kind-Ausgabe steht dann im Text.
        """
        aus = io.StringIO()

        def unterlauf(ordner, *argumente):
            p = subprocess.run([sys.executable, str(self.legacy.__file__), *argumente],
                               cwd=str(ordner), capture_output=True, text=True, check=False,
                               encoding="utf-8", stdin=subprocess.DEVNULL,
                               env={**os.environ, "GH_REPO": self.bau_repo()},
                               **verborgen_kwargs())
            aus.write(p.stdout)
            if p.returncode != 0:
                raise Abbruch(f"Legacy `{' '.join(argumente)}` in {ordner}: Exit {p.returncode}\n"
                              f"stderr: {p.stderr.strip()}\nstdout: {p.stdout.strip()}")
            return 0

        try:
            with (self.gebunden(), patch.object(self.legacy, "git", self.legacy_git),
                  patch.object(self.legacy, "_unterlauf", unterlauf), redirect_stdout(aus)):
                pfad = self.legacy._werkstueck_anlegen(nr, projekt, zweig)
        except SystemExit as exc:
            raise Abbruch(str(exc.code)) from exc
        return Path(pfad)

    def repo_sichtbar(self, repo_id):
        """M21b-Bedingung: `orca repo add` meldet das Repo mit `externalWorktreeVisibility: hide`
        an; ein vom Legacy-Weg angelegter Ordner bleibt dort unsichtbar. Umgestellt wird nur,
        wenn die gemeldete Sicht nicht schon `show` ist. Rueckgabe: ob umgestellt wurde."""
        rep = next((r for r in orca_repos(self) if r["id"] == repo_id), None)
        if rep is None:
            raise Abbruch(f"Orca-Repo {repo_id} nach der Anmeldung nicht in `orca repo list`; "
                          "Werkstueck-Anlage unklar")
        if rep.get("externalWorktreeVisibility") == "show":
            return False
        self.orca("repo", "set", "--repo", "id:" + repo_id, "--external-worktree-visibility", "show")
        return True

    def werkstuecke(self, nr):
        return self.legacy._werkstuecke(nr)

    def werkstueck_eintragen(self, ordner, issue, projekt, pfad):
        """Nur den Werkstueck-Abschnitt ersetzen, dessen Text bleibt aus der Bibliothek.

        Deren Pfadgeber ist eine Bibliotheksnaht: fuer diesen Aufruf liefert er Orcas
        gemessenen Pfad statt des alten Ablage-Pfads. Keine globale Legacy-Aenderung.
        """
        with self.gebunden(), patch.object(self.legacy, "_werkstueck_pfad", return_value=Path(pfad)):
            block = self.legacy._werkstueck_abschnitt(
                projekt, issue["number"], f"Ticket #{issue['number']} · {issue['url']}")
        datei = Path(ordner) / "Auftrag.md"
        text = datei.read_text(encoding="utf-8")
        # Der Abschnitt endet auch vor den Zeilen am Dateiende (`Starter:`, `Starter-Ticket:`,
        # `Alt-Chat:`, `Meldeweg:`): steht er zuletzt, bleiben sie beim Ersetzen erhalten.
        muster = r"^## Werkstück\n.*?(?=^## |^Starter: |^Starter-Ticket:|^Alt-Chat: |^Meldeweg:|\Z)"
        if re.search(muster, text, re.MULTILINE | re.DOTALL):
            text = re.sub(muster, lambda _: block, text, flags=re.MULTILINE | re.DOTALL)
        else:
            text += "\n" + block
        datei.write_text(text, encoding="utf-8", newline="\n")

    def auftrag_schreiben(self, ordner, issue, rolle):
        """Legacy-Auftragstext samt Rolle und info/exclude-Eintrag; kein Vertrauens-Haken."""
        try:
            self.legacy._auftrag_schreiben(Path(ordner), issue, SimpleNamespace(worktrees_dir=None, rolle=rolle))
        except SystemExit as exc:
            raise Abbruch(str(exc.code)) from exc

    def rolle_setzen(self, ordner, nr, rolle):
        """Einwand 3: Legacy-Form - ersetzt NUR den Abschnitt `## Rolle` der Auftragsdatei."""
        try:
            self.legacy._rolle_setzen(Path(ordner), nr, rolle)
        except SystemExit as exc:
            raise Abbruch(str(exc.code)) from exc

    def auftrag_offen(self, ordner, nr):
        """Legacy-Pruefung: Auftragsdatei fehlt oder ist unvollstaendig (dann nachholen, wie Legacy)."""
        return self.legacy._auftrag_offen(Path(ordner), nr)

    def starter_setzen(self, datei, sitzung):
        """Einwand 1 (Runde 5): die Starter-Zeile liegt in Schritt (3) zusammen mit Auftrag.md,
        VOR Marke/Board/Launch - der Reihenfolge-Log der Tests liest sie an dieser Naht."""
        starter_setzen(datei, sitzung)

    def starter_ticket_setzen(self, datei, nummer):
        """E7.11k: die Zeile `Starter-Ticket:` direkt nach der Starter-Zeile, in Schritt (3)."""
        starter_ticket_setzen(datei, nummer)

    def sitzungen_im(self, ordner, selektor=(), zeit=None):
        """Einwand 2: lesende Sitzungs-Pruefung vor jedem Launch. Feldnamen live geprueft
        2026-11-24 (`orca agent list --worktree path:<pfad> --json`): result.agents mit
        orcaSessionId, state, worktreeId; der path:-Selektor filtert auf den Ordner.
        Die Liste fuehrt beendete Sitzungen als `done` weiter - sie ist trotzdem der beste
        Beleg (siehe ERREICHBARE_ZUSTAENDE), hier wird deshalb nichts nach Zustand verworfen.
        `zeit` gibt nur der Hook-Aufrufer des Schliessen-Angebots vor (E7.12f (ii), M47)."""
        daten = self.orca("agent", "list", *selektor, "--worktree", "path:" + str(ordner),
                          **({} if zeit is None else {"zeit": zeit}))
        return start_agenten(self, daten, "kein Launch auf ungepruefter Grundlage", ordner=ordner)

    def sitzung_offen(self, sitzung, selektor=()):
        """Nimmt diese Sitzung noch Nachrichten an? `orca agent show` nennt die Orte, an denen sie
        offen ist. Gemessen 2026-11-24: die 32 von `agent list` gefuehrten Sitzungen zeigen genau
        einen Ort, 19 im Chat-Datensatz geschlossene Sitzungen `places: []`. Quelle der Deutung:
        Messung M14/M15 (Befund `e7_10_messung_weck`, openhands_leistungstest): an `done`
        mit offenem Chat stellt `orca orchestration send` zu, an geschlossenem Chat nicht."""
        return chat_offen(self.orca("agent", "show", *selektor, "orca_session_id:" + str(sitzung)),
                          sitzung)

    @contextmanager
    def gebunden(self, warnungen=None):
        def legacy_gh(*args, **kwargs):
            try:
                return self.gh(*args, **kwargs)
            except Abbruch as exc:
                if warnungen is None:
                    raise
                # Die Legacy-Nachzuege behandeln gh-SystemExit ausdruecklich
                # warnend und setzen danach ihre weiteren Abgleiche fort.
                raise SystemExit(str(exc)) from exc

        def tafel_gh(args, zeit, eingabe=None):
            if eingabe is not None:
                # halte_tafel._schreiben_mit_marke liefert --body-file - plus stdin;
                # die importierte ticket_sitzung._gh akzeptiert nur Argumente.
                # Gleicher Kommentartext, explizite Umsetzung am Naht-Adapter.
                if args[-2:] != ["--body-file", "-"]:
                    raise Abbruch("Tafel-stdin ohne --body-file -; Naht-Vertrag pruefen")
                args = [*args[:-2], "--body", eingabe]
            return self.gh(*args, zeit=zeit), None

        out, err = io.StringIO(), io.StringIO()
        with (patch.object(self.legacy, "_gh", legacy_gh), patch.object(self.tafel, "_gh", tafel_gh),
              redirect_stdout(out), redirect_stderr(err)):
            yield
        if err.getvalue().strip():
            if warnungen is None:
                raise Abbruch(err.getvalue().strip())
            warnungen.append(err.getvalue().strip())


@dataclass
class Ziel:
    pfad: Path | None
    zweig: str | None

    @property
    def nr(self):
        treffer = TICKET_ZWEIG.fullmatch(self.zweig or "")
        return treffer.group(1) if treffer else None


@dataclass
class Befund:
    ziel: Ziel
    urteil: str
    zustand: str
    stellung: str
    herkunft: str
    ignoriert: list = field(default_factory=list)
    unsauber: str = ""
    werkstuecke: list = field(default_factory=list)


@dataclass
class Werkstueck:
    ziel: Ziel
    grundkopie: Path
    eintrag: dict | None
    ignoriert: list = field(default_factory=list)


def werkstueck_eltern(nach_id, eintrag):
    """E7.11b, EINE Erkennung fuer `lage` und `ende`: Ist `eintrag` ein Werkstueck?

    Ja, wenn er einen Eltern-Eintrag hat, der in einem ANDEREN Repo liegt, den Verweis in
    beiden Richtungen fuehrt (`parentWorktreeId` und `childWorktreeIds`) und denselben
    Ticket-Zweig traegt. Dann kommt der Eltern-Eintrag zurueck, sonst None. Kein Namensraten,
    keine Nummer aus dem Pfad. `lage` ueberspringt damit dasselbe, was `ende` als Werkstueck
    raeumt - kein zweiter Erkennungsweg.
    """
    if not isinstance(eintrag, dict):
        return None
    eltern = nach_id.get(eintrag.get("parentWorktreeId"))
    kennung = eintrag.get("id")
    if eltern is None or kennung is None:
        return None
    ids = eltern.get("childWorktreeIds")
    if not isinstance(ids, list) or kennung not in ids:
        return None
    if not isinstance(eintrag.get("repoId"), str) or not isinstance(eltern.get("repoId"), str):
        return None
    if eintrag["repoId"] == eltern["repoId"]:
        return None                 # gleiches Repo = Sitzungs-/Geschwister-Ordner, kein Werkstueck
    kind_zweig, eltern_zweig = eintrag.get("branch"), eltern.get("branch")
    kind = TICKET_ZWEIG.fullmatch(kind_zweig.removeprefix("refs/heads/")) if isinstance(kind_zweig, str) else None
    oben = TICKET_ZWEIG.fullmatch(eltern_zweig.removeprefix("refs/heads/")) if isinstance(eltern_zweig, str) else None
    if kind is None or oben is None or kind.group(1) != oben.group(1):
        return None
    return eltern


def eltern_konflikt(eintrag, eltern_id):
    """E5-Regel, EINE Pruefung beim Einhaengen (`werkstueck_starten`) wie beim Raeumen
    (`werkstuecke_finden`): Hat der Orca-Eintrag eines Werkstuecks einen nicht leeren
    `parentWorktreeId`, der nicht zur erwarteten Eltern-Id passt, ist der Bestand
    widerspruechlich; die widerspruechliche Id kommt zurueck, sonst None. Ohne erwartete
    Eltern-Id (`eltern_id` None, Steuer-Ordner nicht in Orca) gilt jeder nicht leere Verweis
    als Konflikt - der Eintrag gehoert dann nachweislich zu einem anderen Eltern-Eintrag."""
    if not isinstance(eintrag, dict):
        return None
    bisher = eintrag.get("parentWorktreeId")
    return bisher if bisher and bisher != eltern_id else None


def platten_werkstuecke(werkstuecke, nr):
    """Platten-Quelle der Werkstueck-Erkennung (`<Ablage>/*/<nr>`): normierter Pfad -> Pfad.
    `ende` und `lage` vergleichen beide ueber diese Funktion."""
    return {norm(p): Path(p) for p in werkstuecke(nr)}


def werkstuecke_finden(naht, ziel, eintraege):
    """M21/Ausgang B: Orca-Kinder UND Alt-Ablage, nach normiertem Pfad zusammengefuehrt.

    Je Quelle zaehlt die Zahl erst nach dem Zusammenfuehren; derselbe Pfad aus beiden Quellen
    ist EIN Werkstueck. Fremde Kinder werden nie anhand eines Namens geraten (`werkstueck_eltern`),
    und ein fremdes Kind mit anderer Ticket-Nummer ist kein Werkstueck dieses Tickets.
    """
    steuer = eintrag_finden(eintraege, ziel.pfad)
    kinder = []
    nach_id = {e["id"]: e for e in eintraege
               if isinstance(e, dict) and isinstance(e.get("id"), str)}
    if steuer is not None:
        ids = steuer.get("childWorktreeIds")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise Abbruch("Orca-Kinder unlesbar; nichts geraeumt")
        aus_ids = [e for e in eintraege if isinstance(e, dict) and e.get("id") in ids]
        rueck = [e for e in eintraege if isinstance(e, dict) and e.get("parentWorktreeId") == steuer["id"]]
        if (len(aus_ids) != len(ids)
                or {e["id"] for e in aus_ids} != {e["id"] for e in rueck}):
            raise Abbruch("Orca-Eltern-Kette unvollstaendig oder widerspruechlich; nichts geraeumt")
        fremd = [e for e in rueck if e.get("repoId") != steuer.get("repoId")]
        if any(not isinstance(e.get("id"), str) for e in fremd):
            raise Abbruch("Fremdes Orca-Kind ohne Id; kein Raeumen auf unlesbarer Grundlage")
        kinder = [e for e in fremd if werkstueck_eltern(nach_id, e) is steuer]
        if len(kinder) != len(fremd):
            raise Abbruch("Fremdes Orca-Kind gehoert nicht zum Ticket; nichts geraeumt")
        if any(not isinstance(e.get("path"), str) or not e["path"].strip() for e in kinder):
            raise Abbruch("Fremdes Orca-Kind ohne Pfad; kein Raeumen auf unlesbarer Grundlage")
    funde = {norm(e["path"]): (Path(e["path"]), e) for e in kinder}
    for schluessel, p in platten_werkstuecke(naht.werkstuecke, ziel.nr).items():
        if schluessel not in funde:
            funde[schluessel] = (p, eintrag_finden(eintraege, p))
    if len(funde) > 1:
        raise MehrereWerkstuecke(ziel.nr, [p for p, _ in funde.values()])
    ergebnis = []
    steuer_common = None
    if funde:
        steuer_common = git_common_dir(naht, ziel.pfad)
        if steuer_common is None:
            raise Abbruch("Git-Verzeichnis des Steuer-Ordners nicht lesbar; nichts geraeumt")
    for p, eintrag in funde.values():
        if norm(p) == norm(ziel.pfad) or norm(p) == norm(Path.cwd()):
            raise Abbruch("Werkstueck ist Steuer- oder eigener Ordner; nichts geraeumt")
        # Audit 16e680328530 (Runde 4): die Platten-Suche uebernimmt einen vorhandenen Orca-Eintrag;
        # dessen Eltern-Verweis ist gegen den AKTUELLEN Steuer-Ordner zu pruefen - die Pruefung der
        # Orca-Kinder oben deckt nur deren bereits zugeordnete Kinder. Dieselbe E5-Regel wie beim
        # Einhaengen (`werkstueck_starten`), eine gemeinsame Prueffunktion.
        fremd = eltern_konflikt(eintrag, steuer["id"] if steuer is not None else None)
        if fremd is not None:
            raise ElternKonflikt(p, fremd, ziel.pfad, steuer)
        # Beide Quellen muessen echte Worktrees sein; das Ziel-Repo wird aus Git gelesen.
        zweig = naht.git("symbolic-ref", "--short", "HEAD", cwd=p).stdout.strip()
        z = Ziel(p, zweig)
        if z.nr != ziel.nr:
            raise Abbruch(f"Werkstueck {p}: kein passender Ticket-Zweig; nichts geraeumt")
        common = naht.git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=p).stdout.strip()
        if not common:
            raise Abbruch(f"Werkstueck {p}: Git-Verzeichnis fehlt; nichts geraeumt")
        if norm(common) == norm(steuer_common):
            raise Abbruch(f"Werkstueck {p} liegt im Bau-System-Repo statt im Ziel-Repo; nichts geraeumt")
        haupt = Path(common).parent
        if norm(haupt) == norm(p):
            raise Abbruch(f"Werkstueck {p} ist Grundkopie; nichts geraeumt")
        registriert = naht.git("worktree", "list", "--porcelain", "-z", cwd=haupt).stdout
        saetze = registriert.split("\0\0")
        passend = [s for s in saetze if any(z.startswith("worktree ") and norm(z[9:]) == norm(p)
                                          for z in s.split("\0"))
                   and "branch refs/heads/" + zweig in s.split("\0")]
        if len(passend) != 1:
            raise Abbruch(f"Werkstueck {p}: kein eindeutig registrierter Worktree; nichts geraeumt")
        ergebnis.append(Werkstueck(z, haupt, eintrag))
    return ergebnis


def werkstuecke_pruefen(naht, b, wort, lesend, sammel, repo_wurzeln):
    # Lokaler Beleg fuer den zu raeumenden Steuer-Ordner dieses Befunds (Nachzug 2026-11-29,
    # je Ordner ein eigener Beleg); unvollstaendige Liste/Orca-Ausfall gilt dem ganzen Lauf.
    eintraege = orca_liste(naht, lokaler_pfad=b.ziel.pfad)["worktrees"]
    try:
        funde = werkstuecke_finden(naht, b.ziel, eintraege)
    except (Abbruch, OSError) as exc:
        if not sammel:
            raise
        # Sammel-Lauf: nur dieses Ticket ist unklar - listen, nie raeumen, uebrige weiter pruefen.
        b.urteil = "Fremd-Werkstueck"
        b.unsauber = (f"Fremd-Werkstueck mehrdeutig: {exc.pfade}" if isinstance(exc, MehrereWerkstuecke)
                      else f"Fremd-Werkstueck mit Eltern-Konflikt: {exc}" if isinstance(exc, ElternKonflikt)
                      else f"Fremd-Werkstueck unlesbar: {exc}")
        return b
    b.werkstuecke = funde
    if funde and sammel:
        b.urteil = "Fremd-Werkstueck"
        b.unsauber = "Werkstuecke (nur Einzel-Lauf): " + ", ".join(str(w.ziel.pfad) for w in funde)
        return b
    for w in funde:
        p = w.ziel.pfad
        if norm(p) in repo_wurzeln:
            raise Abbruch(f"Werkstueck {p} ist Orca-Repo-Wurzel; nichts geraeumt")
        if w.eintrag is not None and w.eintrag.get("childWorktreeIds"):
            raise Abbruch(f"Werkstueck {p} hat selbst Orca-Kinder; kein kaskadierendes Raeumen")
        if not lesend:
            naht.git("fetch", "origin", cwd=w.grundkopie)
        beleg = naht.git("merge-base", "--is-ancestor", w.ziel.zweig, "origin/main",
                         cwd=w.grundkopie, erlaubt=(0, 1))
        status = naht.git("status", "--porcelain", cwd=p).stdout
        if beleg.returncode or status.strip():
            b.urteil = "Werkstueck ungelandet" if beleg.returncode else "Werkstueck ungesichert"
            b.unsauber = f"{p}: Werkstueck und Steuer-Ordner bleiben stehen\n{status}"
            return b
        w.ignoriert = ignorierte_dateien(naht, p)
        if (b.urteil == "raeumbar" and b.stellung == "aus"
                and not loeschfreigabe(b.stellung, w.ignoriert, wort, sammel)):
            # Dasselbe Urteil wie beim Steuer-Ordner; bei an/semi haelt `beenden` das Loeschen an.
            # Dasselbe Halt-2-Muster fuer BEIDE Ordner, kein halb geraeumtes Paar.
            b.urteil = UNBEKANNT_BLEIBT
    return b


def werkstueck_raeumen(naht, w, beleg):
    """Ausgang B: das Werkstueck ist ein Legacy-Git-Worktree, geraeumt wird wie beim
    Steuer-Ordner ueber Git in seiner Grundkopie (Halt-2-Muster; Sicherung beim Aufrufer).

    `beleg` ist der vor jeder Wirkung begruendete lokale Beleg des Werkstueck-Ordners
    (`lokal_belegt`, Nachzug 2026-11-29); nach dem Raeumen (Ordner dann weg) traegt die
    Nachpruefung denselben Beleg weiter.

    Reihenfolge: `git worktree remove` im Fremd-Repo, Zweig nur nach erneutem Vorfahr-Beleg
    gegen DESSEN `origin/main` mit `git branch -D`, danach muss `orca worktree list --json` den
    Eintrag nicht mehr fuehren. Fuehrt Orca ihn weiter, wird das laut gemeldet (Handgriff) und
    der Steuer-Ordner bleibt stehen - kein `orca worktree rm` auf Vorrat. Wert/Quelle:
    `orca worktree rm --help` (2026-11-27) belegt "Remove a Git worktree ... from Orca and git",
    also dasselbe Ziel; fuer den blossen Nachtrag eines bereits geraeumten Eintrags ist weder
    Erfolg noch Datenverlustfreiheit belegt. Konsequenz: getrennte Wege bleiben getrennt.
    """
    p, zweig, haupt = w.ziel.pfad, w.ziel.zweig, w.grundkopie
    try:
        naht.git("worktree", "remove", str(p), cwd=haupt)
        if os.path.exists(p):
            raise Abbruch("Pfad nach Raeumung noch da")
        if naht.git("branch", "--list", zweig, cwd=haupt).stdout.strip():
            beleg_zweig = naht.git("merge-base", "--is-ancestor", zweig, "origin/main", cwd=haupt, erlaubt=(0, 1))
            if beleg_zweig.returncode:
                raise Abbruch("Restzweig ohne erneuten origin/main-Beleg")
            naht.git("branch", "-D", zweig, cwd=haupt)
        if naht.git("branch", "--list", zweig, cwd=haupt).stdout.strip():
            raise Abbruch("Zweig nach Raeumung noch da")
        rest = eintrag_finden(orca_eintraege(
            naht, f"Orca-Liste unvollstaendig; Raeum-Ergebnis von {p} nicht belegbar",
            lokaler_pfad=p, beleg=beleg), p)
        if rest is not None:
            raise Abbruch(f"Orca fuehrt den Eintrag {rest['id']} weiter; Handgriff in Orca noetig")
    except (Abbruch, OSError) as exc:
        raise Abbruch(f"Werkstueck {p}: Raeum-Zustand unklar ({exc}); Steuer-Ordner bleibt stehen") from exc


def worktrees(naht, zeit=None):
    """NUL-Form der porcelain-Ausgabe: auch Leerzeichen/Zeilenumbrueche sicher.

    `zeit` (Sekunden) gibt nur das Schliessen-Angebot vor (E7.12f (ii), Wirkende Werte:
    0,12 bis 0,16 s je Lauf, [G] 2026-12-02; Zeitgrenze aus M47 im Hook); `ende` ruft ohne.
    Folge beim Ueberschreiten: Zielordner nicht bestimmbar, kein Angebot (fail-closed).
    """
    ziele = []
    pfad, zweig = None, None
    try:
        roh = naht.git("worktree", "list", "--porcelain", "-z",
                       **({} if zeit is None else {"zeit": zeit})).stdout
    except subprocess.TimeoutExpired as exc:          # nur mit `zeit` moeglich
        raise Abbruch(f"git worktree list: Zeitgrenze {zeit} s") from exc
    for zeile in roh.split("\0"):
        if zeile.startswith("worktree "):
            pfad = Path(zeile[9:])
        elif zeile.startswith("branch refs/heads/"):
            zweig = zeile[len("branch refs/heads/"):]
        elif not zeile and pfad is not None:
            ziele.append(Ziel(pfad, zweig))
            pfad, zweig = None, None
    return ziele


def ignorierte_dateien(naht, pfad):
    roh = naht.git("ls-files", "--others", "--ignored", "--exclude-standard", "-z", cwd=pfad).stdout
    # ls-files liefert einzelne Dateien, keine eingeklappten Verzeichnisse.
    return [(p, (pfad / p).lstat().st_size, naht.bekannt(p))
            for p in sorted(roh.split("\0")) if p]


def loeschfreigabe(stellung, ignoriert, wort, sammel):
    """Bei an/semi gilt das Wort fuer die explizit gelisteten Sammel-Ziele.

    Ein Sammel-Wort ersetzt bei aus/unbekannt niemals das Einzelwort.

    Dieselbe Entscheidung traegt Vorschau und Wirkung, damit eine Liste keine
    Loeschung verspricht, die Entscheidung 9 ohne Einzelwort nicht erlaubt.
    """
    if stellung == "aus" and any(not bekannt for _, _, bekannt in ignoriert):
        return bool(wort) and not sammel
    return bool(wort) or stellung == "aus"


def pruefen(naht, ziel, wort, lesend, *, sammel=False, repo_wurzeln=None):
    if repo_wurzeln is None:
        repo_wurzeln = orca_repo_wurzeln(naht)
    repo_id = repo_wurzeln.get(norm(ziel.pfad))
    if repo_id is not None:
        # Befund Chef #867 (2026-11-26): der Zielordner ist der Pfad, an dem Orca ein Repo
        # angemeldet hat - ende darf hier weder schliessen noch loeschen.
        if lesend:
            return Befund(ziel, "orca-repo-wurzel", "nicht zugeordnet", "an", "Orca-Repo-Wurzel")
        raise Abbruch(f"Ordner ist in Orca als Repo-Wurzel angemeldet ({repo_id}); "
                      "erst in Orca die Repo-Anmeldung umstellen (Handgriff), dann ende wiederholen")
    nr = ziel.nr
    if nr is None:
        return Befund(ziel, "kein Ticket-Zweig", "nicht zugeordnet", "an", "kein Ticket")
    st, herkunft = naht.stellung(nr)
    if not lesend and st == "an" and not wort:
        raise Abbruch("Schließen braucht Hans' Wort")
    zustand = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
    if zustand not in ("OPEN", "CLOSED"):
        raise Abbruch(f"Ticket #{nr}: ungueltiger Zustand {zustand}")
    if not lesend:
        naht.git("fetch", "origin")
    ancestor = naht.git("merge-base", "--is-ancestor", ziel.zweig, "origin/main", erlaubt=(0, 1))
    if ancestor.returncode == 1:
        return Befund(ziel, "ungelandet", zustand, st, herkunft)
    status = naht.git("status", "--porcelain", cwd=ziel.pfad).stdout
    if status.strip():
        return Befund(ziel, "ungesichert", zustand, st, herkunft, unsauber=status)
    ign = ignorierte_dateien(naht, ziel.pfad)
    # Fremd-Werkstueck 1831 bleibt ausdruecklich Einzel-Entscheid, nie Sammel-Raeumung.
    urteil = "Fremd-Werkstueck" if nr == "1831" and (lesend or not wort) else "raeumbar"
    if urteil == "raeumbar" and sammel and zustand == "OPEN":
        urteil = "raeumbar-offen"
    if urteil == "raeumbar" and st == "aus" and not loeschfreigabe(st, ign, wort, sammel):
        urteil = UNBEKANNT_BLEIBT
    b = Befund(ziel, urteil, zustand, st, herkunft, ign)
    return werkstuecke_pruefen(naht, b, wort, lesend, sammel, repo_wurzeln)


def orca_liste(naht, bei_luecke="Orca-Liste unvollstaendig; keine Loeschung auf unvollstaendiger Grundlage",
               *, lokaler_pfad=None, lokale_id=None, beleg=False):
    """Vollstaendige Orca-Worktree-Antwort samt Metadaten, nach dem Vollstaendigkeits-Guard
    (`orca_eintraege` gibt nur die Eintraege weiter). Eine gekuerzte Liste (`truncated`) ist
    je Zweck ein eigener Abbruch (Einwand 4: Loeschen und Start haben verschiedene
    Zwischenstaende zu nennen). Ausgelassene Fremdhosts (`hostScope.omittedHostIds`, laut
    `orca agent list --help` der Normalfall bei gekoppeltem Rechner) werden nur uebergangen,
    wenn der bezogene Ordner nachweislich lokal ist: `lokaler_pfad` (Ordner, wie bei Start)
    oder `lokale_id` (Worktree-Id der startenden Sitzung) gegen `lokal_belegt`. `beleg`
    traegt einen frueher im selben Lauf so begruendeten Beleg fuer denselben Ordner nach -
    nur fuer die Nachpruefung nach dem Raeumen (Ordner dann geloescht, dort nicht mehr
    pruefbar), nie als Ersatz fuer eine eigene Pruefung vor einer Wirkung. Ein gescheiterter
    Orca-Aufruf kommt als `OrcaAusfall` von der Naht."""
    daten = naht.orca("worktree", "list")
    if daten["truncated"] or (daten["hostScope"]["omittedHostIds"]
                              and not (beleg or lokal_belegt(daten, ordner=lokaler_pfad,
                                                             worktree_id=lokale_id))):
        exc = Abbruch(bei_luecke)
        exc.omitted_hosts = bool(daten["hostScope"]["omittedHostIds"])
        exc.omitted_rechner = ausgelassene_rechner(daten["hostScope"])
        exc.omitted_host_ids = [str(h) for h in daten["hostScope"]["omittedHostIds"]]
        raise exc
    return daten


def orca_eintraege(naht, bei_luecke="Orca-Liste unvollstaendig; keine Loeschung auf unvollstaendiger Grundlage",
                   *, lokaler_pfad=None, lokale_id=None, beleg=False):
    """Nur die Worktree-Eintraege der vollstaendigen Liste (`orca_liste`)."""
    return orca_liste(naht, bei_luecke, lokaler_pfad=lokaler_pfad, lokale_id=lokale_id,
                      beleg=beleg)["worktrees"]


def lokal_belegt(daten, *, ordner=None, worktree_id=None):
    """Lokaler Beleg gegen ausgelassene Fremdhosts, fuer Start (`auf`/`neustart`) und den
    Loesch-Pfad von `ende` (Nachzug 2026-11-29): genau ein Eintrag der Liste traegt fuer den
    Ordner `hostId: local` (Ist-Schema 2026-11-29) und der Ordner existiert hier auf der Platte.
    Existenz allein reicht nicht; trunkierte Listen und doppelte Zuordnungen liefern keinen
    Beweis. Nach dem Raeumen (Ordner dann weg, nicht mehr pruefbar) traegt die Nachpruefung
    den begruendeten Beleg weiter (`orca_eintraege(..., beleg=...)`)."""
    if (not isinstance(daten, dict) or daten.get("truncated") is not False
            or not isinstance(daten.get("worktrees"), list)):
        return False
    treffer = [e for e in daten["worktrees"] if isinstance(e, dict) and (
               (ordner is not None and norm(e["path"]) == norm(ordner)) or
               (worktree_id is not None and e["id"] == worktree_id))]
    return (len(treffer) == 1 and treffer[0].get("hostId") == "local"
            and Path(treffer[0]["path"]).is_dir())


def start_agenten(naht, daten, folge, *, ordner=None, sitzung=None):
    """Gemeinsame, gezielt lokale Vollstaendigkeits-Ausnahme fuer auf/neustart."""
    lokal = False
    if isinstance(daten, dict) and isinstance(daten.get("hostScope"), dict) \
            and daten["hostScope"].get("omittedHostIds"):
        wt_id = None
        if sitzung is not None and isinstance(daten.get("agents"), list):
            starter = [a for a in daten["agents"] if isinstance(a, dict)
                       and a.get("orcaSessionId") == sitzung]
            if len(starter) == 1:
                wt_id = starter[0].get("worktreeId")
        lokal = lokal_belegt(naht.orca("worktree", "list"), ordner=ordner, worktree_id=wt_id)
    return agenten_aus(daten, folge, lokal=lokal)


def agenten_aus(daten, folge, *, lokal=False):
    """Antwort von `orca agent list` an der Orca-Grenze: nur eine vollstaendige agents-Liste
    zaehlt; `folge` nennt, was ohne sie unterbleibt."""
    if not isinstance(daten, dict) or not isinstance(daten.get("agents"), list):
        raise Abbruch(f"Orca-Sitzungsliste ohne agents-Liste (Sitzungszustand nicht lesbar); {folge}")
    if "truncated" not in daten or not isinstance(daten["truncated"], bool):
        raise Abbruch(f"Orca-Sitzungsliste unvollstaendig: truncated fehlt oder ist kein Boolean; {folge}")
    if daten["truncated"]:
        raise Abbruch(f"Orca-Sitzungsliste unvollstaendig: truncated ist true; {folge}")
    if "hostScope" not in daten or not isinstance(daten["hostScope"], dict):
        raise Abbruch(f"Orca-Sitzungsliste unvollstaendig: hostScope fehlt oder ist kein Objekt; {folge}")
    scope = daten["hostScope"]
    if "omittedHostIds" not in scope or not isinstance(scope["omittedHostIds"], list):
        raise Abbruch(f"Orca-Sitzungsliste unvollstaendig: hostScope.omittedHostIds fehlt "
                      f"oder ist keine Liste; {folge}")
    if scope["omittedHostIds"] and not lokal:
        raise Abbruch(f"Orca-Sitzungsliste unvollstaendig: hostScope.omittedHostIds ist nicht leer; {folge}")
    return daten["agents"]


def installierte_werkzeuge(naht):
    """Werkzeug-IDs aus `orca agent installed` (M25, 2026-11-28: `result.agents[*].id`).

    Die Liste kommt aus Orca, nie aus einer festen Liste im Code. Eine Antwort ohne `agents`-Liste
    oder mit einem Eintrag ohne nichtleere `id` ist ein Schema-Fehler: `Abbruch` statt Raten oder
    Rueckfall auf `claude` - der Aufrufer bricht damit vor jeder Aenderung ab."""
    daten = naht.orca("agent", "installed")
    agenten = daten.get("agents") if isinstance(daten, dict) else None
    if not isinstance(agenten, list):
        raise Abbruch("orca agent installed: agents fehlt oder ist keine Liste; "
                      "installierte Werkzeuge nicht lesbar, nichts geaendert")
    ids = []
    for i, eintrag in enumerate(agenten, 1):
        if not isinstance(eintrag, dict) or not isinstance(eintrag.get("id"), str) \
                or not eintrag["id"].strip():
            raise Abbruch(f"orca agent installed: Eintrag {i} ohne gueltige id; "
                          "installierte Werkzeuge nicht lesbar, nichts geaendert")
        ids.append(eintrag["id"])
    return ids


def werkzeug_installiert(naht, werkzeug):
    """Das vorgesehene Start-Werkzeug gegen `orca agent installed` pruefen, vor jeder Aenderung.

    Gemeinsam fuer `auf` und `neustart` (E7.12-0/M25, E7.11h): eine fehlende oder unlesbare
    Liste bricht laut ab, statt spaeter einen alten Chat umzubenennen, der nicht ersetzt werden kann.
    """
    installiert = installierte_werkzeuge(naht)
    if werkzeug not in installiert:
        raise Abbruch(f"Werkzeug {werkzeug!r} ist in Orca nicht installiert; "
                      f"installiert: {', '.join(installiert)}; nichts geaendert")


def modell_aufloesen(werkzeug, modell):
    """Start-Modell fuer `auf` und `neustart` bestimmen, vor jeder Aenderung (#2982).
    Gemeinsam genutzt, nicht kopiert.

    `opencode` ohne `--model` bekommt `OPENCODE_VORGABE_MODELL`; jedes andere Werkzeug ohne
    `--model` bekommt keines (None, die Karte wird nicht gelesen). Ein feststehendes Modell muss
    als (Werkzeug, Modell) in `modellkarte.routing_freigegebene()` stehen; heisst das Werkzeug in
    der Karte anders als in Orca, gilt `MODELLKARTE_CLI_ALIAS`. Fuehrt die Karte fuer das
    Werkzeug ein Praefix (`MODELLKARTE_MODELL_PRAEFIX`), wird mit und ohne Praefix angenommen,
    zurueckgegeben und in der Ablehnung genannt wird die ID ohne Praefix. Eine unlesbare Karte
    bricht als Lese-Ausfall ab, nicht als "keines freigegeben"."""
    if modell is None:
        if werkzeug != "opencode":
            return None
        modell = OPENCODE_VORGABE_MODELL
    import modellkarte
    karten_cli = MODELLKARTE_CLI_ALIAS.get(werkzeug, werkzeug)
    try:
        freigegeben = [m for cli, m in modellkarte.routing_freigegebene() if cli == karten_cli]
    except (modellkarte.ModellkarteError, OSError, UnicodeError) as exc:
        raise Abbruch(f"Modellkarte nicht lesbar ({exc}); Modell {modell!r} nicht pruefbar, "
                      "nichts geaendert") from exc
    if not freigegeben:
        raise Abbruch(f"Modell {modell!r} abgelehnt: die Modellkarte fuehrt fuer das Werkzeug "
                      f"{werkzeug!r} kein Modell mit Freigabe `routing`; nichts geaendert")
    ziel = modell
    if werkzeug in MODELLKARTE_MODELL_PRAEFIX:
        praefix = MODELLKARTE_MODELL_PRAEFIX[werkzeug]
        freigegeben = list(dict.fromkeys(m.removeprefix(praefix) for m in freigegeben))
        ziel = modell.removeprefix(praefix)
    if ziel not in freigegeben:
        raise Abbruch(f"Modell {modell!r} ist fuer das Werkzeug {werkzeug!r} nicht freigegeben "
                      f"(Freigabe `routing`); freigegeben: {', '.join(freigegeben)}; nichts geaendert")
    return ziel


def neustart_alte_chats(alle, plan):
    """Die alten Chats, die das Start-Werkzeug nennen (E7.11h, Befund #1123), als Paare
    (Sitzungs-Id, Werkzeug oder None): beim Umbenennen genau der Ziel-Chat, bei der Fortsetzung
    ohne Umbenennen alle vermerkten Alt-Chats (`plan['ignorieren']`). Ein Chat, den die
    Orca-Liste nicht oder ohne lesbares Feld `agent` fuehrt, zaehlt als None; kein Chat wird
    bevorzugt."""
    if "alt_sitzung" in plan:
        gruppen = [(plan["alt_sitzung"], [plan["alt_eintrag"]])]
    else:
        gruppen = [(sid, [a for a in alle if isinstance(a, dict) and a.get("orcaSessionId") == sid])
                   for sid in sorted(plan["ignorieren"])]
    paare = []
    for sid, treffer in gruppen:
        werte = [a.get("agent") for a in treffer]
        if werte and all(isinstance(w, str) and w.strip() for w in werte):
            paare += [(sid, w) for w in sorted(set(werte))]
        else:
            paare.append((sid, None))
    return paare


def neustart_werkzeug(naht, plan, alle, agent, model):
    """Start-Werkzeug und -Modell fuer `neustart` bestimmen, vor jeder Wirkung (E7.11h,
    Befund #1123, 2026-11-29).

    Quelle ist das Feld `agent` des alten Chats - beim Umbenennen genau der Ziel-Chat, bei der
    Fortsetzung alle vermerkten Alt-Chats: nennen sie alle dasselbe Werkzeug, gilt dieses;
    weichen sie ab oder fehlt es bei einem, bricht der Lauf ab (Handgriff: `--agent` angeben).
    `--agent` ueberschreibt ausdruecklich; weicht es von einem Werkzeug der alten Chats ab,
    nennt die Ausgabe das spaeter ausdruecklich. Ein nicht installierter Wert bricht ebenso ab,
    alles vor jeder Wirkung. Das Modell folgt derselben Regel wie bei `auf`
    (`modell_aufloesen`, gemeinsam genutzt). `plan['wahl']` haelt fuer die Handgriffe fest,
    was nicht abgelehnt ist. Rueckgabe: dict mit werkzeug, modell, werkzeug_quelle,
    werkzeug_abweichung, alt_agent."""
    paare = neustart_alte_chats(alle, plan)
    alte = sorted({w for _, w in paare if w is not None})
    if agent is not None:
        werkzeug = agent
    else:
        ohne = [sid for sid, w in paare if w is None]
        if ohne:
            raise Abbruch(f"Start-Werkzeug nicht bestimmbar: der Chat {', '.join(ohne)} nennt kein "
                          f"Werkzeug (Feld `agent` fehlt oder ist unlesbar). Handgriff: "
                          f"{NEUSTART_AGENT_HANDGRIFF}")
        if len(alte) != 1:
            genannt = ", ".join(f"{sid}: {w}" for sid, w in paare)
            raise Abbruch(f"Start-Werkzeug nicht bestimmbar: die alten Chats nennen verschiedene "
                          f"Werkzeuge ({genannt}). Handgriff: {NEUSTART_AGENT_HANDGRIFF}")
        werkzeug = alte[0]
    try:
        werkzeug_installiert(naht, werkzeug)
    except Abbruch as exc:
        plan["wahl"]["werkzeug"] = None
        raise Abbruch(f"{exc} · Handgriff: {NEUSTART_AGENT_HANDGRIFF}") from exc
    plan["wahl"] = {"werkzeug": werkzeug, "modell": None}
    modell = modell_aufloesen(werkzeug, model)
    plan["wahl"]["modell"] = modell
    quelle = ("--agent" if agent is not None
              else f"alter Chat {', '.join(sid for sid, _ in paare)}")
    return {"werkzeug": werkzeug, "modell": modell, "werkzeug_quelle": quelle,
            "werkzeug_abweichung": agent is not None and any(w != agent for w in alte),
            "alt_agent": ", ".join(alte)}


def oberflaeche_text(antwort):
    """Erfolgs-Ausgabe nennt die gewaehlte Oberflaeche (E7.12-0), defensiv nur hier an der
    Orca-Grenze: `outcome.kind` aus der Launch-Antwort (M25: "The result says which
    (`outcome.kind`) and why (`receipt.detail`)"), bei fehlendem Feld ausdruecklich
    "Oberfläche nicht gemeldet" - nie eine geratene Oberflaeche."""
    daten = antwort if isinstance(antwort, dict) else {}
    outcome = daten.get("outcome")
    kind = outcome.get("kind") if isinstance(outcome, dict) else None
    text = f"Oberfläche {kind}" if isinstance(kind, str) and kind.strip() else "Oberfläche nicht gemeldet"
    receipt = daten.get("receipt")
    detail = receipt.get("detail") if isinstance(receipt, dict) else None
    if isinstance(detail, str) and detail.strip():
        text += f" ({detail})"
    return text


def chat_offen(daten, sitzung):
    """Chat-Zustand aus der Antwort von `orca agent show` (`places`): nur eine echte Liste sagt
    "offen" (mindestens ein Ort) oder "geschlossen" (leer); fehlt das Feld, ist es null oder ein
    anderer Typ, ist der Zustand nicht lesbar (kein stilles "geschlossen")."""
    if not isinstance(daten, dict) or not isinstance(daten.get("places"), list):
        raise Abbruch(f"Orca-Sitzung {sitzung}: Sitzungszustand nicht lesbar (places fehlt/kein Feld "
                      f"oder kein Array); kein Start auf ungepruefter Grundlage")
    return bool(daten["places"])


def eltern_selektor(naht, sitzung, folge="Eltern-Worktree nicht bestimmbar, nichts geaendert"):
    """E7.11a: Selektor des Worktrees der startenden Sitzung fuer `--parent-worktree`.

    Quelle ist die Sitzung selbst, nicht das Arbeitsverzeichnis: `orca agent list` nennt je
    `orcaSessionId` die `worktreeId` (`<repo-id>::<pfad>`; Beleg
    `e7_10_f9_pull_probe.json`, openhands_leistungstest); genau diese Id muss
    `orca worktree list` einmal als `id` fuehren. Selektor-Form `id:<repo-id>::<pfad>`
    (`orca worktree create --help`, Mitschrift `belege/e6_hilfe_orca.txt`). Nicht eindeutig heisst
    Abbruch: kein `--no-parent`, keine Ableitung durch Orca."""
    treffer = [a for a in start_agenten(naht, naht.orca("agent", "list"), folge, sitzung=sitzung)
               if isinstance(a, dict) and a.get("orcaSessionId") == sitzung]
    if not treffer:
        raise Abbruch(f"Orca fuehrt die startende Sitzung {sitzung} nicht (`orca agent list`); {folge}")
    ids = [a.get("worktreeId") for a in treffer]
    if not all(isinstance(i, str) and i.strip() for i in ids):
        raise Abbruch(f"Startende Sitzung {sitzung} ohne gueltige worktreeId; {folge}")
    if len(set(ids)) != 1:
        raise Abbruch(f"Startende Sitzung {sitzung} steht in mehreren Worktrees "
                      f"({', '.join(sorted(set(ids)))}); {folge}")
    eintraege = orca_eintraege(naht, f"Orca-Worktree-Liste unvollstaendig; {folge}",
                              lokale_id=ids[0])
    anzahl = sum(isinstance(e, dict) and e.get("id") == ids[0] for e in eintraege)
    if anzahl != 1:
        raise Abbruch(f"Worktree {ids[0]} der startenden Sitzung {anzahl}-mal in `orca worktree list` "
                      f"(erwartet: 1); {folge}")
    return "id:" + ids[0]


def eintrag_finden(eintraege, pfad):
    treffer = [e for e in eintraege if norm(e["path"]) == norm(pfad)]
    if len(treffer) > 1:
        raise Abbruch(f"Mehrere Orca-Eintraege fuer {pfad}; nichts geloescht")
    return treffer[0] if treffer else None


def unbekannte_gruppen(ignoriert):
    """Je Ordner: erste zwei Verzeichnisebenen; Wurzeldateien unter `.`.

    Wert: acht Gruppen plus uebrige, MB = 1_000_000 Bytes; Quelle: Auftrag
    E7.10a-Nachzug 2026-11-24; nur die Uebersicht ist begrenzt, nie die Dateiliste.
    """
    gruppen = {}
    for pfad, size, bekannt in ignoriert:
        if bekannt:
            continue
        ordner = "/".join(pfad.replace("\\", "/").split("/")[:-1][:2]) or "."
        anzahl, groesse = gruppen.get(ordner, (0, 0))
        gruppen[ordner] = (anzahl + 1, groesse + size)
    sortiert = sorted(gruppen.items(), key=lambda g: (-g[1][1], g[0]))
    sichtbar = sortiert[:8]
    if len(sortiert) > 8:
        rest = sortiert[8:]
        sichtbar.append(("übrige", (sum(g[1][0] for g in rest), sum(g[1][1] for g in rest))))
    return "\n".join(f"{ordner}: {anzahl} Dateien, {size / 1_000_000:.3f} MB"
                     for ordner, (anzahl, size) in sichtbar)


def liste(b):
    gruppen = unbekannte_gruppen(b.ignoriert)
    dateien = "\n".join(f"{p} ({size} Bytes; {'bekannt' if bekannt else 'unbekannt'})"
                         for p, size, bekannt in b.ignoriert)
    return (f"Unbekannte ignorierte Dateien nach Ordner (MB = 1 000 000 Bytes):\n{gruppen}\n"
            if gruppen else "") + dateien


def offen_uebersprungen(nr):
    return (f'#{nr}: übersprungen: Ticket offen — Einzel-Wort nötig: '
            f'python scripts/orca_ticket.py ende --ticket {nr} --hans-wort "…"')


def ergebnis(nr, zustand, ordner, zweig, orca, anzahl, grund=""):
    text = (f"#{nr}: Ticket {zustand} · Ordner {ordner} · Zweig {zweig} · "
            f"Orca-Eintrag {orca} · {anzahl} ignorierte Dateien")
    if grund:
        text += " · " + " ".join(grund.splitlines())
    return text


def abschluss_nachziehen(naht, nr):
    """Nur Anzeige an der GitHub-Systemgrenze, niemals Schliessen/Loeschen."""
    warnungen = []
    for name, aufruf in (("Marke ab", lambda: naht.marke(nr)), ("Board-Abgleich", naht.board)):
        err = io.StringIO()
        try:
            with redirect_stderr(err):
                meldung = aufruf()
            if meldung:
                warnungen.append(f"{name}: {meldung}")
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            warnungen.append(f"{name}: {exc}")
        if err.getvalue().strip():
            warnungen.append(f"{name}: {err.getvalue().strip()}")
    if not warnungen:
        return ""
    return ("WARNUNG: Nachzug nur warnend (Wert: Exit 0; Quelle: Legacy-Abschluss-Nachzug "
            "an der GitHub-Systemgrenze; Konsequenz: Schliessen/Loeschen bleibt wirksam, "
            "Sammel-Lauf geht weiter): " + "; ".join(warnungen))


def restzweig_entfernen(naht, zweig):
    """Sicherung 1 erneut belegen, erst dann den lokalen Rest entfernen."""
    beleg = naht.git("merge-base", "--is-ancestor", zweig, "origin/main", erlaubt=(0, 1))
    if beleg.returncode != 0:
        raise Abbruch(f"Zweig {zweig} noch da; kein Beleg 'in origin/main', nichts geloescht. "
                      f"Handgriff: git merge-base --is-ancestor {zweig} origin/main; "
                      f"nur nach Exit 0: git branch -D {zweig}")
    naht.git("branch", "-D", zweig)
    if naht.git("branch", "--list", zweig).stdout.strip():
        raise Abbruch(f"Zweig {zweig} nach git branch -D noch da; "
                      f"Handgriff: git branch --list {zweig}; git branch -D {zweig}")


def _stand_im_ordner(naht, ordner_liste):
    """E7.12f: (arbeitende Sitzung, None) · (None, None) bei Ruhe · (None, Grund) wenn nicht bestimmbar.

    `arbeitende_sitzungen` liefert je Ordner die Sitzungen mit `working`/`blocked`/`waiting`;
    ein fehlender/unbekannter Zustand oder ein Orca-Ausfall kommt als Ausnahme und wird hier zu
    einem Grund - der Aufrufer entscheidet nach Lesung (vor jeder Wirkung: Abbruch; bei der
    zweiten/dritten Lesung: wie "arbeitet", Vorgabe (d))."""
    try:
        for ordner in ordner_liste:
            treffer = arbeitende_sitzungen(naht, ordner)
            if treffer:
                return treffer[0], None
        return None, None
    except (Abbruch, OSError) as exc:          # OrcaAusfall ist ein Abbruch
        return None, str(exc)


def _wieder_oeffnen(naht, nr, kommentar):
    """Ein in diesem Lauf geschlossenes Ticket wieder oeffnen (E7.12f (i), Vorgabe (c)).

    Leer bei Erfolg, sonst der Handgriff-Satz; der urspruengliche Befund bleibt die Meldung."""
    try:
        naht.gh("issue", "reopen", nr, "--comment", kommentar)
        return ""
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        return f"; Handgriff: `gh issue reopen {nr}` ({exc})"


def _ohne_pr_freigabe(naht, nr, marke_commit, handgriff, *, lesend):
    """#3236: ohne gemergten Ticket-PR muss der Marken-Stand belegt sein.

    Immer zuerst: der Marken-Commit muss Vorfahre von `origin/main` sein (der Praxis-Lauf
    laeuft gegen frischen `origin/main`; ein unbekannter oder fremder Commit ist kein Beleg).
    Danach muss jeder lokale Ticket-Zweig im Marken-Stand liegen; kein Zweig: nichts gelandet,
    die gruene Marke traegt. Ein Stand ausserhalb oder eine unlesbare Pruefung ist keine
    Freigabe (Fehler gehen an den Aufrufer, der sie als "nicht belegbar" meldet).
    """
    if not lesend:
        naht.git("fetch", "origin", "main")
    auf_main = naht.git("merge-base", "--is-ancestor", marke_commit, "origin/main", erlaubt=(0, 1))
    if auf_main.returncode == 1:
        return False, (f"Praxis-Lauf: kein gemergter Ticket-PR und Marken-Stand "
                       f"{marke_commit[:12]} nicht auf origin/main; {handgriff}")
    if auf_main.returncode != 0:
        raise ValueError(f"Marken-Stand-Pruefung nicht lesbar ({marke_commit[:12]}, "
                         f"git Exit {auf_main.returncode})")
    zweige = naht.git("branch", "--list", f"ticket/{nr}-*",
                      "--format=%(refname:short)").stdout.split()
    if not zweige:
        return True, "Praxis-Lauf: gruene Marke auf origin/main, nichts gelandet, kein Ticket-Zweig"
    for zweig in zweige:
        beleg = naht.git("merge-base", "--is-ancestor", zweig, marke_commit, erlaubt=(0, 1))
        if beleg.returncode == 1:
            return False, (f"Praxis-Lauf: kein gemergter Ticket-PR und Zweig {zweig} nicht im "
                           f"Marken-Stand {marke_commit[:12]}; {handgriff}")
        if beleg.returncode != 0:
            raise ValueError(f"Zweig-Pruefung nicht lesbar ({zweig}, git Exit {beleg.returncode})")
    return True, (f"Praxis-Lauf: gruen {marke_commit[:12]}, kein gemergter Ticket-PR, "
                  f"Ticket-Zweige enthalten")


def _kommentar_zeit(kommentar):
    zeit = kommentar["createdAt"]
    if not isinstance(zeit, str) or not zeit.endswith("Z"):
        raise ValueError("Kommentar ohne gueltiges createdAt")
    return datetime.fromisoformat(zeit[:-1] + "+00:00")


def _letzte_landung(kommentare, nr):
    landungen = []
    for index, kommentar in enumerate(kommentare):
        if kommentar["body"].split("\n", 1)[0].startswith(f"LANDE-TELEMETRIE Ticket #{nr}:"):
            landungen.append((_kommentar_zeit(kommentar), index, kommentar["createdAt"]))
    return max(landungen, default=None)


def praxis_freigabe(naht, nr, *, lesend=False):
    """#3236: neueste gueltige Marke und juengsten Ticket-Merge belegen.

    Lesend bleibt fetch aus; ein lokal unbekannter Stand ist keine Freigabe.
    gh liefert standardmaessig 30 PRs: bei voller Seite die Abrufmenge verdoppeln,
    bis die Antwort nachweislich vollstaendig ist (keine feste Treffer-Kappe).
    """
    from praxis_lauf import marke_lesen

    handgriff = (f"im Ticket-Ordner: python scripts/praxis_lauf.py {nr}"
                 f" (bei Papier: im Ticket-Ordner: python scripts/praxis_lauf.py {nr} --art papier)")
    try:
        daten = json.loads(naht.gh("issue", "view", nr, "--json", "comments"))
        kommentare = daten["comments"]
        if not isinstance(kommentare, list):
            raise ValueError("Issue-Kommentare sind keine Liste")
        marken = []
        for index, kommentar in enumerate(kommentare):
            marke = marke_lesen(kommentar["body"])
            if marke is not None:
                zeit = _kommentar_zeit(kommentar)
                marken.append((zeit, index, marke, kommentar["createdAt"]))
        if not marken:
            return False, f"Praxis-Lauf: keine Marke; {handgriff}"
        marken_eintrag = max(marken, key=lambda m: (m[0], m[1]))
        marke = marken_eintrag[2]
        if not marke["gruen"]:
            return False, f"Praxis-Lauf: Marke rot ({marke['commit'][:12]}); {handgriff}"
        landung = _letzte_landung(kommentare, nr)
        if landung is not None and marken_eintrag[:2] <= landung[:2]:
            return False, (f"Praxis-Lauf: Marke ({marken_eintrag[3]}) aelter als letzte "
                           f"Landung ({landung[2]}); {handgriff}")
        limit = 30
        while True:
            prs = json.loads(naht.gh("pr", "list", "--state", "merged", "--search",
                f"head:ticket/{nr}-", "--limit", str(limit), "--json",
                "headRefName,mergeCommit,mergedAt"))
            if not isinstance(prs, list):
                raise ValueError("PR-Antwort ist keine Liste")
            if len(prs) < limit:
                break
            limit *= 2
        passend = [pr for pr in prs if pr["headRefName"].startswith(f"ticket/{nr}-")]
        if not passend:
            return _ohne_pr_freigabe(naht, nr, marke["commit"], handgriff, lesend=lesend)
        pr = max(passend, key=lambda p: p["mergedAt"])
        merge = pr["mergeCommit"]["oid"]
        if not isinstance(merge, str) or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", merge) is None:
            raise ValueError("Merge-Commit fehlt oder ist ungueltig")
        if not lesend:
            naht.git("fetch", "origin", "main")
        beleg = naht.git("merge-base", "--is-ancestor", merge, marke["commit"], erlaubt=(0, 1))
        if beleg.returncode == 0:
            return True, f"Praxis-Lauf: gruen {marke['commit'][:12]}, Merge {merge[:12]} enthalten"
        if beleg.returncode == 1:
            return False, (f"Praxis-Lauf: Marke aelter als Merge oder anderer Verlauf "
                           f"({marke['commit'][:12]} / {merge[:12]}); {handgriff}")
        raise ValueError(f"Commit-Pruefung nicht lesbar (git Exit {beleg.returncode})")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError, SystemExit) as exc:
        return False, f"Praxis-Lauf nicht belegbar: {exc}; {handgriff}"


def beenden(naht, b, wort, *, sammel=False):
    """Ab Schritt 4: jeder Fehler nennt den zuletzt belegten Zwischenstand.

    E7.12f: Lesen 1 vor jeder Wirkung, Lesen 2 vor der ersten Raeum-Wirkung, Lesen 3 unmittelbar
    vor `orca worktree rm`. Ein `KindArbeitet` (arbeitet wieder) wird vor dem pauschalen `except`
    durchgereicht (Vorgabe (a)); das Wiederoeffnen steht an der Entstehungsstelle (Vorgabe (c)).
    """
    nr, pfad = b.ziel.nr, b.ziel.pfad
    if sammel and b.zustand != "CLOSED":
        return offen_uebersprungen(nr)
    if b.zustand != "CLOSED":
        frei, grund = praxis_freigabe(naht, nr)
        if not frei:
            raise Abbruch(f"{grund}; nichts geschlossen, nichts geraeumt")
    unbekannt = any(not bekannt for _, _, bekannt in b.ignoriert)
    loeschen = (loeschfreigabe(b.stellung, b.ignoriert, wort, sammel)
                and all(loeschfreigabe(b.stellung, w.ignoriert, wort, sammel) for w in b.werkstuecke))
    unbekannt = unbekannt or any(not bekannt for w in b.werkstuecke for _, _, bekannt in w.ignoriert)
    # Selektor VOR Wirkung aufloesen: Schema-/Mehrdeutigkeitsfehler schliessen nichts.
    # Lokaler Beleg je zu raeumendem Ordner (Nachzug 2026-11-29): ein ausgelassener Fremdhost
    # (`hostScope.omittedHostIds`) wird nur uebergangen, wenn der jeweilige Ordner nachweislich
    # lokal ist (`lokal_belegt`); die Nachpruefung nach dem Raeumen (Ordner dann weg, dort
    # nicht mehr pruefbar) traegt denselben Beleg weiter. Gekuerzte Listen und fehlender Beleg
    # brechen vor jeder Wirkung ab.
    daten = orca_liste(naht, lokaler_pfad=pfad)
    eintrag = eintrag_finden(daten["worktrees"], pfad)
    if loeschen and eintrag is None:
        raise Abbruch(f"Orca-Eintrag fehlt fuer {pfad}; nichts geaendert")
    beleg_steuer = lokal_belegt(daten, ordner=pfad)
    werk_beleg = {norm(w.ziel.pfad): lokal_belegt(daten, ordner=w.ziel.pfad) for w in b.werkstuecke}
    if loeschen and daten["hostScope"]["omittedHostIds"]:
        fehlend = [str(w.ziel.pfad) for w in b.werkstuecke if not werk_beleg[norm(w.ziel.pfad)]]
        if fehlend:
            raise Abbruch("Orca-Liste unvollstaendig; Werkstueck " + ", ".join(fehlend)
                          + " nicht nachweislich lokal; nichts geaendert")
    pruef_ordner = [pfad, *(w.ziel.pfad for w in b.werkstuecke)]
    # Lesen 1 vor jeder Wirkung (auch vor der Protokoll-Zeile und vor `gh issue close`): vor
    # Lesen 1 liegt keine Wirkung, deshalb stimmt hier "nichts geschlossen, nichts geraeumt".
    sitzung, lese_grund = _stand_im_ordner(naht, pruef_ordner)
    if lese_grund is not None:
        raise Abbruch(f"Orca-Zustand nicht bestimmbar ({lese_grund}); nichts geschlossen, nichts geraeumt")
    if sitzung is not None:
        text = (f"Kind arbeitet wieder (Sitzung {sitzung.get('orcaSessionId')}, "
                f"Zustand {sitzung.get('state')}); nichts geschlossen, nichts geräumt")
        if not sammel:
            text += "; erst fertig werden lassen, dann `ende` erneut"
        raise KindArbeitet(text)
    if b.ignoriert:
        print(f"#{nr}: Ignorierte Dateien vor dem Loeschen/Stehenlassen:\n{liste(b)}", file=sys.stderr)
    werk_liste = ""
    for w in b.werkstuecke:
        if w.ignoriert:
            wb = Befund(w.ziel, "raeumbar", b.zustand, b.stellung, b.herkunft, w.ignoriert)
            werk_liste += f"\nWerkstueck {w.ziel.pfad}:\n{liste(wb)}"
    if werk_liste:
        print(werk_liste, file=sys.stderr)
    zustand = "zu" if b.zustand == "CLOSED" else "offen"
    ordner, zweig, orca = "noch da", "noch da", "noch da" if eintrag else "weg"
    geschlossen_hier = False
    geraeumt = []

    def spaeterer_stopp(sitzung, lese_grund):
        """Bei Lesen 2/3: kein weiteres Raeumen, ehrlicher Stand, Wiederoeffnen nur wenn dieser
        Lauf das Ticket geschlossen hat (Vorgaben (c) und (d)). Wirft immer."""
        nonlocal zustand
        stand = (f"Ticket {'in diesem Lauf geschlossen und wieder geöffnet' if geschlossen_hier else 'war schon zu'}; "
                 f"Werkstücke schon geräumt: {', '.join(geraeumt) or 'keine'}")
        if sitzung is not None:
            kern = (f"Kind arbeitet wieder (Sitzung {sitzung.get('orcaSessionId')}, "
                    f"Zustand {sitzung.get('state')}); Räumen abgebrochen; {stand}")
            kommentar = f"ende abgebrochen: Kind arbeitet wieder (Sitzung {sitzung.get('orcaSessionId')})"
        else:
            kern = f"Orca-Zustand nicht bestimmbar ({lese_grund}); Räumen abgebrochen; {stand}"
            kommentar = f"ende abgebrochen: Orca-Zustand nicht bestimmbar ({lese_grund})"
        hinweis = ""
        if geschlossen_hier:
            hinweis = _wieder_oeffnen(naht, nr, kommentar)
            if not hinweis:
                zustand = "wieder offen"
            else:
                zustand = "zu (Wiederöffnen gescheitert)"
        if sitzung is not None:
            raise KindArbeitet(kern + hinweis)
        raise Abbruch(kern + hinweis)

    try:
        if b.stellung in ("semi", "aus"):
            naht.protokoll(nr, b.stellung, b.herkunft)
        if zustand != "zu":
            beleg = wort if wort else f"Halte-Tafel abschluss={b.stellung} ({b.herkunft})"
            zustand = "unklar (Schliessen angefordert)"
            naht.gh("issue", "close", nr, "--comment", beleg)
            zustand = "zu"
            geschlossen_hier = True
        grund = ""
        if loeschen:
            # Lesen 2 unmittelbar vor der ersten Raeum-Wirkung (Steuer- und Werkstueck-Ordner).
            # Ohne Werkstuecke ist die erste Raeum-Wirkung `worktree rm`; dann faellt Lesen 2 mit
            # Lesen 3 zu einer Lesung zusammen (Plan: 2 Abfragen je Ordner ohne Werkstueck).
            if b.werkstuecke:
                sitzung, lese_grund = _stand_im_ordner(naht, pruef_ordner)
                if sitzung is not None or lese_grund is not None:
                    spaeterer_stopp(sitzung, lese_grund)
                for w in b.werkstuecke:
                    werkstueck_raeumen(naht, w, werk_beleg[norm(w.ziel.pfad)])
                    geraeumt.append(str(w.ziel.pfad))
            # Lesen 3 unmittelbar vor `orca worktree rm` (Steuer-Ordner; Werkstuecke sind geraeumt).
            sitzung, lese_grund = _stand_im_ordner(naht, [pfad])
            if sitzung is not None or lese_grund is not None:
                spaeterer_stopp(sitzung, lese_grund)
            ordner, zweig, orca = "unklar (Loeschung angefordert)", "unklar", "unklar"
            naht.orca("worktree", "rm", "--worktree", "id:" + eintrag["id"], "--delete-branch")
            ordner = "noch da" if os.path.isdir(pfad) else "weg"
            zweig = "noch da" if naht.git("branch", "--list", b.ziel.zweig).stdout.strip() else "weg"
            rest = eintrag_finden(orca_eintraege(
                naht, "Orca-Liste unvollstaendig; Raeum-Ergebnis nicht belegbar",
                lokaler_pfad=pfad, beleg=beleg_steuer), pfad)
            orca = "noch da" if rest else "weg"
            if ordner == "weg" and zweig == "noch da":
                restzweig_entfernen(naht, b.ziel.zweig)
                zweig = "weg"
            if (ordner, zweig, orca) != ("weg", "weg", "weg"):
                raise Abbruch("Loeschung nicht vollstaendig belegt; M1/M2/M3 pruefen, erneut ende aufrufen")
            if b.werkstuecke:
                grund = "Werkstuecke weg (Pfad, Zweig, Orca-Eintrag): " + ", ".join(
                    str(w.ziel.pfad) for w in b.werkstuecke)
        else:
            grund = ("Unbekannte ignorierte Dateien; Liste an Hans, Loeschen erst mit --hans-wort"
                     if unbekannt else "semi: Loeschen braucht --hans-wort; Hans muss abhaken")
            kommentar = f"Ticket zu, Ordner noch da. {grund}\n{liste(b)}{werk_liste}"
            import absender_vormerkung
            absender_vormerkung.vormerken(nr, kommentar)
            naht.gh("issue", "comment", nr, "--body", kommentar)
            print(kommentar, file=sys.stderr)
    except KindArbeitet as exc:
        # Vorgabe (a): den Untertyp durch den pauschalen Fang tragen, den ehrlichen Stand anhaengen.
        raise KindArbeitet(ergebnis(nr, zustand, ordner, zweig, orca, len(b.ignoriert), str(exc)),
                           kern=exc.kern) from exc
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        raise Abbruch(ergebnis(nr, zustand, ordner, zweig, orca, len(b.ignoriert), str(exc))) from exc
    grund = "; ".join(filter(None, (grund, abschluss_nachziehen(naht, nr))))
    return ergebnis(nr, zustand, ordner, zweig, orca, len(b.ignoriert), grund)


def nachzug_ohne_worktree(naht, nr, wort, lesend):
    """Wiederholung nach erfolgreichem rm, aber gescheiterter Marke/Board.

    Kein Pfad wird geraten. Ein lokaler Zweig-Rest wird nur nach frischem
    origin/main-Beleg entfernt, wenn Ticket zu und kein Orca-Eintrag mehr da ist.
    Die physische Abwesenheit eines unbekannten alten Pfads wird NICHT behauptet.
    """
    if naht.werkstuecke(nr):
        raise Abbruch(f"Ticket #{nr}: Werkstueck auf Platte, aber kein Steuer-Ordner; nichts geraeumt")
    st, _ = naht.stellung(nr)
    if not lesend and st == "an" and not wort:
        raise Abbruch("Schließen braucht Hans' Wort")
    zustand = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
    zweige = naht.git("branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)").stdout.splitlines()
    reste = [e for e in orca_eintraege(naht)
             if e["branch"] is not None
             and re.fullmatch(rf"refs/heads/ticket/{re.escape(nr)}-.+", e["branch"])]
    if reste or zustand != "CLOSED":
        raise Abbruch(f"Ticket #{nr}: kein Git-Worktree, aber Zustand {zustand}, "
                      f"Zweige {zweige!r}, {len(reste)} Orca-Reste; nichts geaendert")
    warnung = ""
    if not lesend:
        if zweige:
            naht.git("fetch", "origin")
            for zweig in zweige:
                restzweig_entfernen(naht, zweig)
        warnung = abschluss_nachziehen(naht, nr)
    return ergebnis(nr, "zu", "nicht registriert", "noch da" if lesend and zweige else "weg", "weg", "unbekannt",
                    "; ".join(filter(None, ("Nur Abschluss-Nachzug; alter physischer Pfad nicht mehr feststellbar",
                                           warnung))))


SESSION_VAR = "ORCA_AGENT_SESSION_ID"
STARTER_PRAEFIX = "Starter: orca_session_id:"


def starter_setzen(datei, sitzung):
    """Setzt genau eine Zeile `Starter: orca_session_id:<id>`. Einwand 1 (Runde 5): sie liegt
    zusammen mit Auftrag.md in Schritt (3), VOR Marke/Board/Launch - abbricht der Lauf spaeter
    (etwa an der Marke), traegt Auftrag.md die Zeile schon; der Neustart-Schutz bleibt die
    Sitzungs-Pruefung (4), nicht die Zeile. Bei vorhandenem Auftrag wird die Zeile auf die
    aktuelle Sitzung gesetzt: eine alte Zeile eines frueheren Laufs wird ersetzt, genau eine
    Zeile, nicht doppelt."""
    text = datei.read_text(encoding="utf-8") if datei.is_file() else ""
    rest = "".join(z for z in text.splitlines(keepends=True) if not z.startswith(STARTER_PRAEFIX))
    if rest and not rest.endswith("\n"):
        rest += "\n"
    datei.write_text(rest + f"{STARTER_PRAEFIX}{sitzung}\n", encoding="utf-8")


def meldeweg_setzen(datei, worker):
    """Nur Steuerzeilen hinter dem letzten Erster-Schritt-Kopf bearbeiten, nie das Ziel.

    Wie beim Leser in nachzug: alte Kurz-Auftraege ohne diesen Kopf sind ganz Steuertext.
    """
    text = datei.read_text(encoding="utf-8")
    davor, kopf, steuer = text.rpartition("## Erster Schritt\n")
    if not kopf:
        steuer = text
    muster = r"^Meldeweg:.*\n?" if worker else r"^Meldeweg: worker\r?\n?"
    neu = davor + kopf + re.sub(muster, "", steuer, flags=re.MULTILINE)
    if worker:
        neu = neu.rstrip("\n") + "\nMeldeweg: worker\n"
    if neu != text:
        datei.write_text(neu, encoding="utf-8")


def starter_nummer(selektor):
    """E7.11k: (Nummer, None) aus dem Selektor `id:<repo-id>::<pfad>` der startenden Sitzung,
    sonst (None, Grund). Gelesen mit der einen Pfad-Kennung `ticket_kennung_aus_cwd`."""
    import set_schalter
    pfad = selektor.partition("::")[2]
    kennung = set_schalter.ticket_kennung_aus_cwd(pfad) if pfad else None
    if kennung is None:
        return None, f"Pfad der startenden Sitzung ist kein Ticket-Ordner ({pfad or selektor})"
    return kennung.removeprefix("ticket-"), None


def starter_ticket_setzen(datei, nummer):
    """E7.11k: genau eine Zeile `Starter-Ticket: #<nr>`; ohne Nummer (None) steht keine da,
    eine alte wird entfernt. Eigener Ersatz: `starter_setzen` fasst diese Zeile nicht an."""
    from ticket_sitzung import STARTER_TICKET_PRAEFIX
    text = datei.read_text(encoding="utf-8")
    rest = "".join(z for z in text.splitlines(keepends=True) if not z.startswith(STARTER_TICKET_PRAEFIX))
    if rest and not rest.endswith("\n"):
        rest += "\n"
    if nummer is not None:
        rest += f"{STARTER_TICKET_PRAEFIX} #{nummer}\n"
    datei.write_text(rest, encoding="utf-8")


def sitzungs_prompt(rolle, nr, titel, ordner):
    """Lesepflicht wie die Legacy-Start-Meldung (`wieder`-Ausloeser) plus Verweis auf Auftrag.md."""
    import ticket_sitzung as ts
    pflicht = ts.LESEPFLICHT_TICKET if rolle == "ticket" else ts.LESEPFLICHT
    return (f"#{nr} {titel}\n"
            f"{pflicht}{ts.LESEPFLICHT_WIEDER}. Danach {Path(ordner) / ts.AUFTRAG} lesen und Ticket #{nr} "
            f"abarbeiten: {titel}")


# --- E7.12f: arbeitet im Ordner wieder eine Sitzung? ---------------------------------------------------------
def arbeitende_sitzungen(naht, ordner, *, zeit=None):
    """Sitzungen in `ordner`, deren Orca-Zustand "arbeitet" heisst (E7.12f (i)).

    Wert: `working`, `blocked`, `waiting` = arbeitet - dieselbe Deutung wie `lage` und
    `neustart` (`ERREICHBARE_ZUSTAENDE`, Quelle `orca agent list --help`, oben). Folge: auch ein
    Kind, das auf eine Person wartet, wird nicht geraeumt (es ist nicht fertig).

    Fehlt `state` oder ist er unbekannt, ist das ein `Abbruch` - "kein Raeumen auf ungepruefter
    Grundlage" (wie `sitzungen_teilen`); ein Orca-Ausfall kommt als `OrcaAusfall` und bleibt ein
    `Abbruch`. `zeit` (nur der Hook des Schliessen-Angebots) geht an die eine Abfrage
    (`naht.sitzungen_im`; Wert aus M47: 0,51 bis 0,62 s je Aufruf, [G] 2026-12-02).
    """
    sitzungen = (naht.sitzungen_im(ordner) if zeit is None
                 else naht.sitzungen_im(ordner, zeit=zeit))
    arbeitend = []
    for sitzung in sitzungen:
        sid = sitzung.get("orcaSessionId") if isinstance(sitzung, dict) else None
        zustand = sitzung.get("state") if isinstance(sitzung, dict) else None
        if not isinstance(zustand, str) or not zustand:
            raise Abbruch(f"Orca-Sitzung {sid!r}: Zustand fehlt; kein Raeumen auf ungepruefter Grundlage")
        if zustand in ERREICHBARE_ZUSTAENDE:
            arbeitend.append(sitzung)
        elif zustand != "done":
            raise Abbruch(f"Orca-Sitzung {sid}: unbekannter Zustand {zustand!r}; "
                          "kein Raeumen auf ungepruefter Grundlage")
    return arbeitend


def sitzungen_teilen(naht, ordner, ignorieren=()):
    """Einwand 1: `orca agent list` fuehrt beendete Sitzungen als `done` weiter (gemessen
    2026-11-21, Befund `e7_10_durchsicht_lebenszyklus`); jede
    gelistete Sitzung als "laeuft" zu lesen sperrt den Ordner fuer immer.

    Geteilt wird nach "nimmt noch Nachrichten an" (`erreichbar`) und "beendet und nicht mehr
    erreichbar" (`beendet`): ein laufender Zug ist erreichbar; `done` ist es nur mit offenem
    Chat (Messung M14: Zustellung an `done` mit offenem Chat; M15: geschlossener Chat ->
    `session_caller_not_live`). Die Grenze zwischen beiden ist der Ort aus `orca agent show`:
    ein offener Chat fuehrt dort einen Ort, ein geschlossener keinen (live gemessen 2026-11-24:
    32 gelistete Sitzungen mit genau einem Ort, 19 im Chat-Datensatz geschlossene mit
    `places: []`). Fehlt die Sitzungs-Id, ist der Chat-Zustand nicht pruefbar (`agent show`
    braucht sie; `orca agent list --help`: ein Terminal-Agent hat keine Id, bis er sich meldet);
    dann gilt die Sitzung als erreichbar, damit nie doppelt gestartet wird, und die Meldung
    nennt den Grund. Unbekannter Zustand ist ein Schema-Fehler: kein Start auf ungepruefter
    Grundlage statt einer geratenen Einordnung."""
    eintraege = naht.sitzungen_im(ordner)
    neustart_done_pruefen(eintraege, ignorieren)
    erreichbar, beendet = [], []
    for sitzung in eintraege:
        if sitzung.get("orcaSessionId") in ignorieren:
            continue
        zustand, sid = sitzung.get("state"), sitzung.get("orcaSessionId")
        if not zustand:
            raise Abbruch(f"Orca-Sitzung {sid!r} ohne Zustand; kein Start auf ungepruefter Grundlage")
        if zustand in ERREICHBARE_ZUSTAENDE:
            erreichbar.append(sitzung)
        elif zustand != "done":
            raise Abbruch(f"Orca-Sitzung {sid}: unbekannter Zustand {zustand!r}; "
                          f"kein Start auf ungepruefter Grundlage")
        elif not sid or naht.sitzung_offen(sid):
            erreichbar.append(sitzung)
        else:
            beendet.append(sitzung)
    return erreichbar, beendet


# --- E7.11e: `lage` - je offenem Ticket eine Zeile mit Orca-Sitzungszustand --------------------------------
# Dieselbe Ticket-Grenze wie `ticket_sitzung.py lage` (LAGE_TICKET_LIMIT, dort 1000); ein Lauf an der
# Grenze meldet das laut als WARNUNG (nie ein stilles Limit). Reihenfolge der Zustaende, wenn ein Ordner
# mehrere Sitzungen fuehrt: die lebendigste gewinnt (arbeitet vor fertig vor geschlossen). Die
# Meldungs-Marke kommt dagegen aus der juengsten Meldung ueber ALLE Sitzungen (Einwand 1,
# Audit 5b9f6030a67d; `lage_eines`).
LAGE_RANG = {"arbeitet": 0, "fertig": 1, "geschlossen": 2}


def sitzungs_zustand(naht, sitzung, selektor=()):
    """Einordnung EINER gelisteten Sitzung fuer `lage`: working/blocked/waiting = arbeitet, `done` mit
    offenem Chat = fertig, `done` mit `places: []` = geschlossen. Dieselbe Deutung wie
    `sitzungen_teilen` (Messung M14/M15); ein Schema-Fehler ist `Abbruch` (der Aufrufer zeigt nur
    dieses Ticket als "unbekannt"), ein Transportausfall ist `OrcaAusfall`."""
    sid = sitzung.get("orcaSessionId")
    zustand = sitzung.get("state")
    # Plan E7.11e nennt die fehlende Sitzungs-Id ausdruecklich als Grund fuer "unbekannt" - und
    # `agent list --help`: ein Terminal-Agent hat keine Id, bis er sich meldet.
    if not isinstance(sid, str) or not sid.strip():
        raise Abbruch("Sitzung ohne Id: Sitzungs-Id fehlt, Chat-Zustand nicht pruefbar")
    if not isinstance(zustand, str) or not zustand:
        raise Abbruch(f"Sitzung {sid}: Zustand fehlt")
    if zustand in ERREICHBARE_ZUSTAENDE:
        return "arbeitet"
    if zustand != "done":
        raise Abbruch(f"Sitzung {sid}: unbekannter Zustand {zustand!r}")
    try:
        offen = naht.sitzung_offen(sid, selektor) if selektor else naht.sitzung_offen(sid)
    except OrcaAusfall:
        raise
    except Abbruch as exc:
        raise Abbruch(f"Sitzung {sid}: Chat-Zustand nicht lesbar ({exc})") from exc
    return "fertig" if offen else "geschlossen"


def lage_eines(naht, ordner, selektor=()):
    """Zustand und Meldungs-Marke eines Ticket-Ordners.

    `ordner=None` heisst "kein Ticket-Ordner in Orca"; eine Liste heisst "mehrere Ordner". Kein
    Listeneintrag ist ausdruecklich NICHT "geschlossen" - die Sitzungsliste fuehrt beendete Sitzungen
    als `done` weiter (M22). Rueckgabe: (Zustandstext, Marke).

    Einwand 1 (Audit 5b9f6030a67d): der Zustand folgt weiter dem Rang (die lebendigste gewinnt); die
    Meldungs-Marke kommt aber vom Anfang der letzten Meldung ueber ALLE Sitzungen des Ordners
    (`lastAssistantMessage`, F9), nicht nur aus dem ranghoechsten Zustand. Zeitfeld `updatedAt` in
    Millisekunden, belegt an der echten `orca agent list --json`-Antwort (31 Eintraege, alle mit
    `lastAssistantMessage` und `updatedAt`; Beleg
    `e7_10_f9_pull_probe.json`, openhands_leistungstest). Fuehren mehrere
    Sitzungen ohne lesbares `updatedAt` ist die juengste Meldung nicht bestimmbar - die Marke wird
    dann ausdruecklich "mehrdeutig" ausgewiesen, nicht geraten."""
    if ordner is None:
        return "unbekannt (kein Ticket-Ordner in Orca)", "-"
    if isinstance(ordner, list):
        return f"unbekannt ({len(ordner)} Ticket-Ordner in Orca, nicht eindeutig)", "-"
    try:
        sitzungen = naht.sitzungen_im(ordner, selektor) if selektor else naht.sitzungen_im(ordner)
    except OrcaAusfall:
        raise
    except Abbruch as exc:
        return f"unbekannt (Sitzungsliste unlesbar: {exc})", "-"
    if not sitzungen:
        return "unbekannt (keine Sitzung gelistet)", "-"
    einordnungen = []
    for sitzung in sitzungen:
        if not isinstance(sitzung, dict):
            return "unbekannt (Sitzungseintrag unlesbar: kein Objekt)", "-"
        try:
            einordnungen.append((sitzungs_zustand(naht, sitzung, selektor) if selektor
                                 else sitzungs_zustand(naht, sitzung), sitzung))
        except OrcaAusfall:
            raise
        except Abbruch as exc:
            return f"unbekannt ({exc})", "-"
    rang = min(LAGE_RANG[z] for z, _ in einordnungen)
    zustand = next(z for z, _ in einordnungen if LAGE_RANG[z] == rang)
    # Einwand 1: juengste Meldung ueber ALLE Sitzungen; nur bei mehreren Kandidaten entscheidet
    # `updatedAt`, und nur dann wird bei unlesbarem Zeitfeld nicht geraten ("mehrdeutig").
    sitzung = einordnungen[0][1]
    if len(einordnungen) > 1:
        if not all(isinstance(s.get("updatedAt"), int) for _, s in einordnungen):
            return zustand, "mehrdeutig (juengste Meldung nicht bestimmbar: updatedAt unlesbar)"
        sitzung = max((s for _, s in einordnungen), key=lambda s: s["updatedAt"])
    text = sitzung.get("lastAssistantMessage")
    if text is None:
        return zustand, "-"
    if not isinstance(text, str):
        return f"unbekannt (letzte Meldung unlesbar: {type(text).__name__})", "-"
    from ruhe import marke_von
    return zustand, (marke_von(text) or "-")


def ticket_ordner(eintraege, werkstuecke):
    """Ticket-Nummer -> Ordner aus `orca worktree list` (Zweig `ticket/<nr>-…`): je Nummer ein Pfad,
    eine Liste (mehrere Ordner) oder gar kein Eintrag (Schluessel fehlt).

    Werkstuecke (E7.11b, Ausgang B) zaehlen nicht als Steuer-Ordner: dieselben zwei Quellen wie
    `ende` - Orca-Kind (`werkstueck_eltern`) oder Platten-Suche (`werkstuecke`, Vergleich ueber den
    normierten Pfad; Alt-Werkstuecke ohne Eltern-Verweis). Andere Mehrfachtreffer bleiben mehrdeutig.
    """
    ordner = {}
    nach_id = {e["id"]: e for e in eintraege if isinstance(e, dict) and isinstance(e.get("id"), str)}
    for eintrag in eintraege:
        if not isinstance(eintrag, dict) or not isinstance(eintrag.get("path"), str):
            raise Abbruch("Orca-Worktree-Liste unlesbar: Eintrag ohne Pfad")
        zweig = eintrag.get("branch")
        if zweig is None:
            continue
        if not isinstance(zweig, str):
            raise Abbruch(f"Orca-Worktree-Liste unlesbar: Zweig von {eintrag['path']} kein Text")
        treffer = TICKET_ZWEIG.fullmatch(zweig.removeprefix("refs/heads/"))
        if not treffer:
            continue
        pfad = eintrag["path"]
        if (werkstueck_eltern(nach_id, eintrag) is not None
                or norm(pfad) in platten_werkstuecke(werkstuecke, treffer.group(1))):
            continue
        if treffer.group(1) in ordner:
            vorher = ordner[treffer.group(1)]
            ordner[treffer.group(1)] = (vorher if isinstance(vorher, list) else [vorher]) + [pfad]
        else:
            ordner[treffer.group(1)] = pfad
    return ordner


def offene_tickets(naht, limit):
    """Offene Tickets samt Marken ueber den vorhandenen lesenden gh-Weg; unlesbare Antwort ist ein
    lauter Abbruch (nie eine leere Lage)."""
    roh = naht.gh("issue", "list", "--state", "open", "--limit", str(limit), "--json", "number,labels")
    try:
        liste = json.loads(roh)
    except json.JSONDecodeError as exc:
        raise Abbruch(f"`gh issue list` lieferte kein JSON: {exc}") from exc
    if not isinstance(liste, list):
        raise Abbruch("`gh issue list` lieferte keine Liste")
    tickets = []
    for i, t in enumerate(liste, 1):
        if not isinstance(t, dict) or not isinstance(t.get("number"), int):
            raise Abbruch(f"`gh issue list`-Eintrag {i} ohne Nummer")
        marken = t.get("labels")
        if marken is not None and not (isinstance(marken, list)
                                       and all(isinstance(m, dict) and isinstance(m.get("name"), str)
                                               for m in marken)):
            raise Abbruch(f"Ticket #{t['number']}: Marken nicht lesbar")
        tickets.append((t["number"], [m["name"] for m in marken or []]))
    if len(liste) >= limit:
        print(f"WARNUNG: `gh issue list` lieferte genau {limit} Tickets (Grenze wie "
              f"`ticket_sitzung.py lage`); die Liste kann abgeschnitten sein.", file=sys.stderr)
    return tickets


# --- SYS-TICKET-DOPPEL-01: `auf --titel` sucht vor dem Anlegen aehnliche offene Tickets ----------------------
# Wert 0,5: Quelle eingestellt an der echten Ticket-Liste vom 2026-12-04 (Beleg
# 3667-titel-aehnlichkeit), Fall #3639 gegen #3236 hat 1,09; Folge: zu hoch laesst Doppel durch,
# zu niedrig zeigt falsche Treffer. Die Schwelle ist die einzige Stellschraube.
TREFFER_SCHWELLE = 0.5
# Wert 8: Quelle gemessen tiefste Kette im Repo 2 Ebenen, GitHub-Obergrenze nicht belegt; Folge: die Kette
# endet beim letzten erreichten Ticket, kein Abbruch.
KETTEN_MAX = 8
# Wert 5: Quelle gemessen Leave-one-out ueber 173 Titel (Median 2, groesste 7 Gruppen); Folge: der Rest steht
# als Nummernliste, nichts geht verloren.
ANZEIGE_GRUPPEN = 5
# Wert 90: Quelle Beispiel-Meldung des Bauplans (Initiativ-Titel bleibt lesbar); Folge: laengere Titel werden
# mit "..." gekuerzt, die Nummer steht davor.
TITEL_ANZEIGE_MAX = 90
# Wert 5 als Mindest-Wortlaenge: Quelle ⚠ BAUCH-Einstellung aus dem Vergleichslauf gegen die offene
# Ticket-Liste vom 2026-12-04 (Beleg 3667-titel-aehnlichkeit); Folge: kuerzere Woerter stehen in
# ueber der Haelfte aller offenen Titel (`sys` 132 von 171) und tragen keine Aehnlichkeit - sie zaehlen
# weder fuer den Wert noch fuer df.
WORT_MIN_LAENGE = 5
# Wert 5 als Stammlaenge (`renov` aus "renovieren"/"Renovierung"): Quelle derselbe Vergleichslauf,
# ⚠ BAUCH-Einstellung; Folge: Wortfamilien treffen sich, laengere Staemme trennten sie wieder.
WORT_STAMM = 5
# Wert 3 gemeinsame Woerter in der Anzeige: Quelle derselbe Vergleichslauf, ⚠ BAUCH-Einstellung (mehr als
# drei macht die Zeile unlesbar, weniger verschweigt den Grund des Treffers); Folge: die Zeile
# `gemeinsam:` nennt hoechstens drei der seltensten gemeinsamen Woerter, der Wert bleibt unberuehrt.
GEMEINSAM_ANZEIGE_MAX = 3
# Wert 100: Quelle `UNTER_TICKETS_MAX` in scripts/worker_ideen.py (GitHub-Doku: hoechstens 100 Unter-Tickets
# je Ticket); Folge: Abbruch vor der Anlage mit der Zahl.
UNTER_TICKETS_MAX = 100
# Kennung am Titelanfang (`SYS-TICKET-DOPPEL-01`); ihre Teile ohne reine Ziffern werden Woerter.
KENNUNG_ANFANG = re.compile(r"^\s*([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)")
# Feste Stoppwoerter: Fuellwoerter tragen keine Aehnlichkeit (Bauplan E1).
STOPPWOERTER = frozenset((
    "nach", "dem", "auf", "der", "die", "das", "und", "mit", "von", "für", "fuer", "ein", "einen",
    "einer", "eine", "zum", "zur", "vor", "bei", "aus", "ohne", "nicht", "als", "wird", "werden",
    "den", "des", "im", "in", "an", "zu", "ist", "sind", "nur", "noch", "auch"))


def titel_woerter(titel):
    """Woerter eines Titels fuer die Aehnlichkeit (Bauplan E1): die Teile der Kennung am Titelanfang ohne
    reine Ziffern und jedes Titelwort mit mindestens `WORT_MIN_LAENGE` Buchstaben - umlaut-umschrieben
    (ZUSATZ_UMLAUTE), klein, ohne Stoppwoerter, auf die ersten `WORT_STAMM` Buchstaben gekuerzt
    ("renovieren" und "Renovierung" werden beide `renov`). Wert, Quelle und Folge beider Zahlen stehen
    bei den Konstanten."""
    from ticket_sitzung import ZUSATZ_UMLAUTE
    kennung = KENNUNG_ANFANG.match(titel)
    teile = kennung.group(1).lower().split("-") if kennung else []
    rest = KENNUNG_ANFANG.sub("", titel).lower()
    for zeichen, ersatz in ZUSATZ_UMLAUTE.items():
        rest = rest.replace(zeichen, ersatz)
    return ({p for p in teile if not p.isdigit()}
            | {w[:WORT_STAMM] for w in re.findall(rf"[a-z]{{{WORT_MIN_LAENGE},}}", rest)
               if w not in STOPPWOERTER})


def offene_titel(naht, limit):
    """Offene Tickets samt Titel und Eltern-Feld fuer die Treffersuche; jede Luecke ist ein lauter Abbruch
    (nie eine leere Lage): gh-Fehler/Zeitlimit, kein JSON, Eintrag ohne Nummer oder Titel, unlesbares
    Eltern-/Unter-Tickets-Feld und genau `limit` Eintraege (Liste moeglicherweise abgeschnitten). Kein
    Ersatzweg, keine Wiederholung.

    Wert 1000: Quelle `LAGE_TICKET_LIMIT` in scripts/ticket_sitzung.py (gemessen 173 offene am 2026-12-04);
    Folge: genau 1000 Eintraege -> Abbruch. gh-Zeitlimit 60 s aus `GH_ZEITLIMIT`: Folge lauter Abbruch, keine
    Wiederholung. Neuer Abbruchfall vor der Anlage, bewusst hingenommen."""
    grund = "Treffersuche nicht möglich"
    try:
        roh = naht.gh("issue", "list", "--state", "open", "--limit", str(limit),
                      "--json", "number,title,parent,subIssuesSummary")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        # Befund 7: der gh-Text kommt schon fertig formuliert an (`ABBRUCH: … Nichts angelegt.`) - sonst
        # stuenden beide Teile doppelt in der Meldung.
        raise Abbruch(f"{grund}: {fehlertext_ohne_wiederholung(str(exc)) or type(exc).__name__}. "
                      "Nichts angelegt.") from exc
    try:
        liste = json.loads(roh)
    except json.JSONDecodeError as exc:
        raise Abbruch(f"{grund}: `gh issue list` lieferte kein JSON ({exc}). Nichts angelegt.") from exc
    if not isinstance(liste, list):
        raise Abbruch(f"{grund}: `gh issue list` lieferte keine Liste. Nichts angelegt.")
    tickets = []
    for i, t in enumerate(liste, 1):
        if (not isinstance(t, dict) or not isinstance(t.get("number"), int)
                or not isinstance(t.get("title"), str)):
            raise Abbruch(f"{grund}: `gh issue list`-Eintrag {i} ohne Nummer oder Titel. Nichts angelegt.")
        eltern = t.get("parent")
        if eltern is not None and not (isinstance(eltern, dict) and isinstance(eltern.get("number"), int)):
            raise Abbruch(f"{grund}: Eltern-Feld von #{t['number']} nicht lesbar. Nichts angelegt.")
        summe = t.get("subIssuesSummary")
        if summe is not None and not (isinstance(summe, dict) and isinstance(summe.get("total"), int)):
            raise Abbruch(f"{grund}: Unter-Tickets-Feld von #{t['number']} nicht lesbar. Nichts angelegt.")
        summe = summe or {}
        tickets.append({"number": t["number"], "title": t["title"], "parent": eltern,
                        "subIssuesSummary": {"total": summe.get("total", 0),
                                             "completed": summe.get("completed")
                                             if isinstance(summe.get("completed"), int) else 0}})
    if len(liste) >= limit:
        raise Abbruch(f"{grund}: `gh issue list` lieferte genau {limit} Tickets (Grenze LAGE_TICKET_LIMIT), die "
                      f"Liste ist unvollständig. Nichts angelegt.")
    return tickets


def kette_nach_oben(nr, eltern, titel_von, eltern_titel):
    """Kette eines Treffers nach oben (Bauplan E1, Befund 4): Rueckgabe `{"wurzel", "titel", "offen",
    "kette"}` - die echte Wurzel (vom Treffer bis zu einem Ticket ohne Eltern, Zyklusschutz, hoechstens
    `KETTEN_MAX` Schritte), ihr Titel, die oberste Ebene der Kette, die noch in der offenen Liste steht
    (`offen`; `None`, wenn keine Ebene offen ist - dann gibt es keinen `--eltern`-Vorschlag), und der Weg
    `[treffer, …, wurzel]` fuer die Anzeige (Befund 6). Steht das Eltern-Ticket nicht in der Liste
    (geschlossen), ist es die Wurzel mit Titel aus dem Eltern-Feld, aber NICHT der `--eltern`-Vorschlag."""
    if nr not in titel_von:
        return {"wurzel": None, "titel": "", "offen": None, "kette": [nr]}
    besucht, weg, aktuell, schritte = {nr}, [nr], nr, 0
    while schritte < KETTEN_MAX:
        p = eltern.get(aktuell)
        if p is None:
            return {"wurzel": aktuell, "titel": titel_von.get(aktuell, ""), "offen": aktuell, "kette": weg}
        if p not in titel_von:      # Eltern-Ticket geschlossen: es ist die Wurzel, Titel aus dem Feld
            return {"wurzel": p, "titel": eltern_titel.get(aktuell) or titel_von.get(aktuell, ""),
                    "offen": aktuell, "kette": [*weg, p]}
        if p in besucht:            # Zyklus: die Kette endet beim ersten wiederkehrenden Ticket
            return {"wurzel": p, "titel": titel_von.get(p, ""), "offen": aktuell, "kette": [*weg, p]}
        besucht.add(p)
        weg.append(p)
        aktuell = p
        schritte += 1
    return {"wurzel": aktuell, "titel": titel_von.get(aktuell, ""), "offen": aktuell, "kette": weg}


def anzeige_gemeinsam(gemeinsam, df, anzahl_titel):
    """Woerter fuer die Anzeige `gemeinsam: …` (Befund 3): Woerter, die in mehr als der Haelfte aller
    offenen Titel stehen, sagen nichts ueber die Aehnlichkeit (Beispiel `sys` in 132 von 171) und werden
    hier ausgeblendet - die Bewertung (`wert`) bleibt unberuehrt. Grenze `2 * df > Titel` heisst "mehr als
    die Haelfte"; genau die Haelfte bleibt sichtbar. Hoechstens `GEMEINSAM_ANZEIGE_MAX` Woerter, die
    seltensten zuerst."""
    selten = [w for w in gemeinsam if 2 * df[w] <= anzahl_titel]
    return sorted(selten, key=lambda w: (df[w], w))[:GEMEINSAM_ANZEIGE_MAX]


def aehnliche_tickets(titel, offene):
    """Treffer offener Tickets mit aehnlichem Titel, gruppiert nach echter Wurzel (Bauplan E1).

    Woerter siehe `titel_woerter`; df = Zahl der offenen Titel (ohne den neuen) je Wort, ein gemeinsames
    Wort zaehlt 1/df. Treffer = offenes Ticket mit Summe >= `TREFFER_SCHWELLE`, gruppiert nach der echten
    Wurzel (`kette_nach_oben`: vom Treffer nach oben bis zu einem Ticket ohne Eltern; steht ein
    Eltern-Ticket nicht in der Liste, gilt es als Wurzel mit seinem Titel aus dem Eltern-Feld),
    Zyklusschutz und Obergrenze `KETTEN_MAX` Schritte. Rueckgabe: Gruppen, hoechster Wert zuerst, je
    Gruppe `wurzel`, `titel`, `wert`, `treffer` [(Wert, Nummer)...], `gemeinsam` (bis
    `GEMEINSAM_ANZEIGE_MAX` Woerter, seltenste zuerst, haeufige ausgeblendet), `eltern` (oberste offene
    Ebene als `--eltern`-Vorschlag), `kette` (Weg je Treffer), `total`, `completed`."""
    woerter = {t["number"]: titel_woerter(t["title"]) for t in offene}
    df = collections.Counter(w for s in woerter.values() for w in s)
    neu = titel_woerter(titel)
    treffer = [(sum(1 / df[w] for w in woerter[n] & neu), n) for n in woerter]
    treffer = sorted(((w, n) for w, n in treffer if w >= TREFFER_SCHWELLE), key=lambda p: (-p[0], p[1]))
    if not treffer:
        return []
    eltern = {t["number"]: (t["parent"] or {}).get("number") for t in offene}
    titel_von = {t["number"]: t["title"] for t in offene}
    eltern_titel = {t["number"]: (t["parent"] or {}).get("title") for t in offene}
    summen = {t["number"]: (t.get("subIssuesSummary") or {}) for t in offene}

    gruppen = {}
    for wert, nr in treffer:
        k = kette_nach_oben(nr, eltern, titel_von, eltern_titel)
        g = gruppen.setdefault(k["wurzel"], {"wurzel": k["wurzel"], "titel": k["titel"], "wert": 0.0,
                                             "treffer": [], "gemeinsam": [], "eltern": k["offen"],
                                             "kette": {},
                                             "total": summen.get(k["wurzel"], {}).get("total") or 0,
                                             "completed": summen.get(k["wurzel"], {}).get("completed") or 0})
        g["treffer"].append((wert, nr))
        g["kette"][nr] = k["kette"]
        g["wert"] = max(g["wert"], wert)
    for g in gruppen.values():
        gemeinsam = set()
        for _, nr in g["treffer"]:
            gemeinsam |= woerter[nr] & neu
        g["gemeinsam"] = anzeige_gemeinsam(gemeinsam, df, len(woerter))
    return sorted(gruppen.values(), key=lambda g: (-g["wert"], g["wurzel"]))


def treffer_weg(g, nr):
    """Ein Treffer in der Anzeige (Befund 6): ohne Zwischenebene nur `#nr` (Beispiel #3639 unter #3236),
    mit Zwischenebene der ganze Weg `#treffer < #mitte < #wurzel`."""
    kette = (g.get("kette") or {}).get(nr) or [nr]
    return " < ".join(f"#{n}" for n in kette) if len(kette) > 2 else f"#{nr}"


def treffer_zeilen(gruppen):
    """Anzeige der Gruppen (Bauplan E1): je Gruppe bis `ANZEIGE_GRUPPEN` eine Kopfzeile mit Nummer und
    Titel (hoechstens `TITEL_ANZEIGE_MAX` Zeichen) und darunter Initiative, Treffer darunter, gemeinsam
    und Wert; der Rest steht als Nummernliste da, nichts geht verloren. Ein Treffer nennt seinen Weg nach
    oben (`treffer_weg`, Befund 6); `gemeinsam` blendet haeufige Woerter aus (`anzeige_gemeinsam`)."""
    zeilen = []
    for g in gruppen[:ANZEIGE_GRUPPEN]:
        titel = g["titel"] if len(g["titel"]) <= TITEL_ANZEIGE_MAX else g["titel"][:TITEL_ANZEIGE_MAX - 1] + "…"
        zeilen.append(f"  #{g['wurzel']} {titel}")
        teile = []
        if g["total"] > 0:
            teile.append(f"Initiative mit {g['total']} Unter-Tickets ({g['completed']} erledigt)")
        kinder = [nr for _, nr in g["treffer"] if nr != g["wurzel"]]
        if kinder:
            teile.append("Treffer darunter: " + ", ".join(treffer_weg(g, nr) for nr in kinder))
        if g["gemeinsam"]:
            teile.append("gemeinsam: " + ", ".join(g["gemeinsam"]))
        teile.append(f"Wert {g['wert']:.2f}")
        zeilen.append("        " + " · ".join(teile))
    if len(gruppen) > ANZEIGE_GRUPPEN:
        rest = [g["wurzel"] for g in gruppen[ANZEIGE_GRUPPEN:]]
        zeilen.append("  weitere Gruppen: " + ", ".join(f"#{n}" for n in rest))
    return zeilen


def trotz_liste(nummern):
    """Kopierbare `--trotz`-Zeile mit allen Treffer-Nummern, aufsteigend und kommagetrennt."""
    return "--trotz " + ",".join(str(n) for n in sorted(set(nummern)))


def eltern_pruefen(naht, nr):
    """Liest das Eltern-Ticket vor der Anlage (Bauplan E2): unbekannt/gh-Fehler, nicht offen oder
    `UNTER_TICKETS_MAX` erreicht -> Abbruch (Exit 1), nichts angelegt. Nur lesend."""
    try:
        roh = naht.gh("issue", "view", str(nr), "--json", "number,state,title,subIssuesSummary")
        daten = json.loads(roh)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        raise Abbruch(f"Eltern-Ticket #{nr} nicht lesbar ({str(exc) or type(exc).__name__}); "
                      "nichts angelegt") from exc
    if not isinstance(daten, dict) or str(daten.get("number")) != str(nr):
        raise Abbruch(f"Eltern-Ticket #{nr} nicht lesbar (gh lieferte kein Ticket #{nr}); nichts angelegt")
    if str(daten.get("state") or "").upper() != "OPEN":
        raise Abbruch(f"Eltern-Ticket #{nr} ist nicht offen ({daten.get('state')}); nichts angelegt")
    summe = daten.get("subIssuesSummary")
    gesamt = summe.get("total") if isinstance(summe, dict) else None
    if not isinstance(gesamt, int):
        raise Abbruch(f"Eltern-Ticket #{nr}: Unter-Tickets nicht lesbar (subIssuesSummary); nichts angelegt")
    if gesamt >= UNTER_TICKETS_MAX:
        raise Abbruch(f"Eltern-Ticket #{nr} hat schon {gesamt} Unter-Tickets (Grenze {UNTER_TICKETS_MAX} laut "
                      "GitHub-Doku); nichts angelegt")


def titel_pruefung(naht, args):
    """Halt vor dem Anlegen (Bauplan E2): liest offene Tickets, sucht aehnliche und entscheidet ueber
    `--eltern`/`--eigenstaendig`/`--trotz`. Rueckgabe: die Treffer-Nummern (leer = kein Treffer).
    `EntscheidungFehlt` (Exit 4) heisst: hier entscheidet Hans, nichts angelegt."""
    from ticket_sitzung import LAGE_TICKET_LIMIT
    offene = offene_titel(naht, LAGE_TICKET_LIMIT)
    gruppen = aehnliche_tickets(args.titel, offene)
    treffer = sorted({nr for g in gruppen for _, nr in g["treffer"]})
    angegeben = [int(n) for n in args.trotz.split(",")] if args.trotz else []
    eigener_weg = args.eigenstaendig or args.eltern_ticket is not None
    if not treffer:
        if not eigener_weg:
            raise EntscheidungFehlt(
                f"Keine ähnlichen offenen Tickets gefunden (gesucht in {len(offene)} offenen Tickets). "
                "Nichts angelegt. Weiter mit --eigenstaendig (bewusst eigenes Ticket) oder --eltern <nr> "
                "(ohne --trotz).")
        if angegeben:
            print("Hinweis: veraltet: " + ", ".join(f"#{n}" for n in angegeben)
                  + " (kein aktueller Treffer; kein Halt)", file=sys.stderr)
        return []
    zeilen = ["Ähnliche offene Tickets gefunden, nichts angelegt (Exit 4).", *treffer_zeilen(gruppen)]
    liste = trotz_liste(treffer)
    if not eigener_weg:
        # Befund 4: nur eine offene Wurzel aus der Liste ist ein brauchbarer `--eltern`-Vorschlag; liegt
        # sie ausserhalb (geschlossen), nennt der Vorschlag die oberste offene Ebene, sonst faellt er weg.
        vorschlag = gruppen[0].get("eltern")
        if vorschlag is not None:
            wege = [f"Weiter mit  --eltern <nr>   (als Unter-Ticket einhaengen, z. B. --eltern {vorschlag})",
                    "       oder --eigenstaendig  (bewusst eigenes Ticket), jeweils zusammen mit"]
        else:
            wege = ["Weiter mit  --eigenstaendig  (bewusst eigenes Ticket), zusammen mit"]
        raise EntscheidungFehlt("\n".join([*zeilen, *wege, liste]))
    if not angegeben:
        raise EntscheidungFehlt("\n".join([
            *zeilen,
            "Bei Treffern braucht jede Anlage --trotz <nr>[,<nr>…] mit allen gezeigten Treffer-Tickets",
            liste]))
    fehlt = [n for n in treffer if n not in angegeben]
    if fehlt:
        raise EntscheidungFehlt("\n".join([
            *zeilen,
            "fehlt: " + ", ".join(f"#{n}" for n in fehlt),
            liste]))
    veraltet = [n for n in angegeben if n not in treffer]
    if veraltet:
        print("Hinweis: veraltet: " + ", ".join(f"#{n}" for n in veraltet)
              + " (kein aktueller Treffer; kein Halt)", file=sys.stderr)
    return treffer


def lage_eintraege(naht, bei_luecke):
    """Worktree-Eintraege fuer `lage` samt Host-Selektor je Fremd-Host-Pfad (nur lesend).

    Ausgelassene Hosts (`hostScope.omittedHostIds`, Normalfall bei gekoppeltem Zweitrechner) brechen
    `lage` nicht mehr ab: ihr Selektor aus `omittedHostSelectors` (z. B. `--environment razer`) laedt
    ihre Liste nach (`orca worktree list <selektor>`); der Sitzungszustand ihrer Ordner wird ueber
    denselben Selektor gefragt. Die nachgeladene Antwort wird voll geprueft (truncated false, keine
    weiteren ausgelassenen Hosts). Kein Selektor fuer einen ausgelassenen Host, unlesbarer Selektor,
    gekuerzte oder unvollstaendige Nachlade-Liste, Pfad-Doppelung zwischen Hosts: lauter Abbruch mit
    Host-Id. Ist ein Fremd-Host nicht erreichbar (`OrcaAusfall` beim Nachladen), ist nur dessen Teil
    unbekannt: er wird in der dritten Rueckgabe gemeldet statt `lage` abzubrechen (lokaler Orca-Ausfall
    bleibt harter Abbruch).
    Rueckgabe: (Eintraege, {normierter Pfad: Selektor-Argumente}, [(Host-Id, Selektor-Text, Grund)]).
    Loesch-/Startpfade nutzen weiter `orca_liste` unveraendert."""
    daten = naht.orca("worktree", "list")
    if daten["truncated"]:
        raise Abbruch(bei_luecke)
    omitted = daten["hostScope"]["omittedHostIds"]
    if not omitted:
        return daten["worktrees"], {}, []
    eintraege, selektoren, unerreichbar = list(daten["worktrees"]), {}, []
    lokal = {norm(e["path"]) for e in eintraege if isinstance(e, dict) and isinstance(e.get("path"), str)}
    roh = daten["hostScope"].get("omittedHostSelectors")
    fuer = {}
    for s in roh if isinstance(roh, list) else []:
        if isinstance(s, dict) and isinstance(s.get("hostId"), str):
            fuer[s["hostId"]] = s.get("selector")
    for host in omitted:
        text = fuer.get(host)
        umgebung = selektor_umgebung(text)
        if umgebung is None:
            raise Abbruch(f"{bei_luecke}: ausgelassener Host {host} ohne nutzbaren Selektor "
                          f"(omittedHostSelectors: {text!r})")
        sel = ("--environment", umgebung)
        try:
            fremd = naht.orca("worktree", "list", *sel)
        except OrcaAusfall as exc:
            unerreichbar.append((host, text, str(exc)))
            continue
        scope = fremd.get("hostScope") if isinstance(fremd, dict) else None
        if (fremd.get("truncated") is not False or not isinstance(scope, dict)
                or scope.get("omittedHostIds") != [] or not isinstance(fremd.get("worktrees"), list)):
            raise Abbruch(f"{bei_luecke}: Nachlade-Liste von Host {host} ({text}) gekuerzt oder "
                          "unvollstaendig")
        for e in fremd["worktrees"]:
            pfad = norm(e["path"]) if isinstance(e, dict) and isinstance(e.get("path"), str) else None
            if pfad is None:
                raise Abbruch(f"{bei_luecke}: Eintrag ohne Pfad in der Liste von Host {host}")
            if pfad in lokal or pfad in selektoren:
                raise Abbruch(f"{bei_luecke}: Pfad {e['path']} kommt auf mehreren Hosts vor "
                              f"(Host {host}); Zuordnung nicht eindeutig")
            selektoren[pfad] = sel
        eintraege += fremd["worktrees"]
    return eintraege, selektoren, unerreichbar


def lage(naht):
    """`lage` (E7.11e): je offenem Ticket eine Zeile Nummer · Zustand · Meldungs-Marke, verbunden mit
    der Ticket-Marke `laeuft`. Nur lesend: `orca worktree list`, je Ordner `orca agent list`/
    `orca agent show`, `gh issue list`. Antwortet Orca nicht, bricht der Lauf mit
    "Orca nicht erreichbar: <Grund>" ab (nie eine leere Liste); ein unlesbares Feld zeigt nur
    dieses Ticket als "unbekannt".

    Rueckgabe: (Zeilen, Warnungen). Ist ein Fremd-Host nicht erreichbar, steht jedes Ticket ohne Ordner
    in der zusammengefuehrten Liste als `unbekannt (Host ... nicht erreichbar; Ordner kann dort
    liegen)`; die Warnungen nennen Host und Grund (der Aufrufer meldet sie und setzt Exit-Code
    `EXIT_LAGE_UNVOLLSTAENDIG`)."""
    from ticket_sitzung import LABEL_LAEUFT, LAGE_TICKET_LIMIT
    eintraege, selektoren, unerreichbar = lage_eintraege(
        naht, "Orca-Liste unvollständig; die Lage je Ticket wäre unvollständig")
    ordner = ticket_ordner(eintraege, naht.werkstuecke)
    tickets = offene_tickets(naht, LAGE_TICKET_LIMIT)
    zeilen = []
    fremd_unbekannt = "unbekannt (" + "; ".join(
        f"Host {h} ({t}) nicht erreichbar" for h, t, _ in unerreichbar) + "; Ordner kann dort liegen)"
    for nr, marken in sorted(tickets):
        hat_marke = LABEL_LAEUFT in marken
        eintrag = ordner.get(str(nr))
        if eintrag is None and unerreichbar:
            zeilen.append(f"#{nr} · {fremd_unbekannt} · -")
            continue
        selektor = selektoren.get(norm(eintrag), ()) if isinstance(eintrag, str) else ()
        zustand, marke = lage_eines(naht, eintrag, selektor) if selektor else lage_eines(naht, eintrag)
        zeile = f"#{nr} · {zustand} · {marke}"
        if eintrag is not None and not hat_marke:
            zeile += f" · Marke {LABEL_LAEUFT} fehlt"
        if eintrag is None and hat_marke:
            zeile += f" · Marke {LABEL_LAEUFT} ohne Ticket-Ordner"
        if isinstance(eintrag, str) and not selektor:
            nachfolge = selbst_snapshot(selbst_pfad(eintrag, nr))
            if nachfolge:
                zustand_nachfolge = nachfolge["zustand"]
                lebt = naht.prozess_lebt(nachfolge["eigner"]) if zustand_nachfolge in SELBST_AKTIV else None
                if zustand_nachfolge in ("startet", "starter") and lebt is False:
                    zustand_nachfolge = "unklar"
                if zustand_nachfolge in SELBST_FEHLER or (
                        zustand_nachfolge in ("anmeldung", "wartet") and lebt is False):
                    zeile += f" · Nachfolge: {zustand_nachfolge}"
        zeilen.append(zeile)
    warnungen = [f"WARNUNG: Host {h} ({t}) nicht erreichbar: {g}; Lage unvollstaendig"
                 for h, t, g in unerreichbar]
    return zeilen, warnungen


def werkstueck_starten(naht, projekt, steuer, *, pruefen=False):
    """Ausgang B (M21b): Legacy legt das Werkstueck an, Orca bekommt es danach.

    Der Ordnername bleibt `<nr>` (Bau-Graph liest ihn), der Zweig ist der des Steuer-Ordners,
    die Grundkopie liegt unter `Bau_System.fremd/<projekt>/_haupt`. Kein
    `orca worktree create` fuer Werkstuecke - das ist der zweite Weg, den M21b widerlegt hat.
    Wiederholung findet ein vorhandenes Werkstueck ueber dieselbe Erkennung wie `ende`
    (`werkstuecke_finden`) und haengt es nur nach; Anlage ist Legacy-`_werkstueck_anlegen`
    (idempotent). Danach: Repo der Grundkopie anmelden (nur wenn unbekannt), Sicht auf `show`
    (sonst bleibt der Ordner unsichtbar), Eintrag ueber den normierten Pfad finden und als Kind
    des Steuer-Ordners einhaengen. Fehlt der Eintrag, bricht der Lauf laut ab statt still ohne
    Orca-Eintrag weiterzubauen; angelegte Ordner/Zweige werden nicht zurueckgenommen.
    """
    haupt = naht.grundkopie_pfad(projekt)
    eintraege = orca_eintraege(
        naht, "Orca-Liste unvollstaendig; Werkstueck nicht pruefbar", lokaler_pfad=steuer.pfad)
    eltern = eintrag_finden(eintraege, steuer.pfad)
    if eltern is None:
        raise Abbruch(f"Steuer-Ordner {steuer.pfad} ohne Orca-Eintrag; kein Werkstueck angelegt")
    funde = werkstuecke_finden(naht, steuer, eintraege)
    if funde:
        pfad = funde[0].ziel.pfad
        if norm(pfad) == norm(haupt):
            raise Abbruch(f"Werkstueck {pfad} ist die Grundkopie; nichts umgehaengt")
        erwartet, gefunden = git_common_dir(naht, haupt), git_common_dir(naht, pfad)
        if erwartet is None or gefunden is None or norm(erwartet) != norm(gefunden):
            raise Abbruch(f"Vorhandenes Werkstueck {pfad} gehoert nicht zur Projekt-Grundkopie {haupt}")
    elif not pruefen:
        pfad = naht.werkstueck_anlegen(steuer.nr, projekt, steuer.zweig)
    # Derselbe lesende Teil fuer --pruefen; Anlage, Anmeldung, Sicht und Einhaengen sind
    # schreibend und werden dort ausdruecklich als ungeprueft ausgewiesen.
    if pruefen:
        return funde[0].ziel.pfad if funde else None
    repo = naht.repo_id(haupt, anlegen=True)
    naht.repo_sichtbar(repo)
    eintrag = eintrag_finden(
        orca_eintraege(naht, "Orca-Liste unvollstaendig; Werkstueck-Eintrag nicht pruefbar",
                       lokaler_pfad=pfad), pfad)
    if eintrag is None:
        raise Abbruch(f"Werkstueck {pfad} liegt auf der Platte, Orca fuehrt es aber nicht "
                      f"(`external-worktree-visibility` am Repo {repo} oder Pfadangabe pruefen); "
                      "kein stiller Weiterbau ohne Orca-Eintrag")
    if eintrag.get("repoId") != repo:
        raise Abbruch(f"Werkstueck-Eintrag {pfad} gehoert zu Repo {eintrag.get('repoId')!r} "
                      f"statt {repo!r}; nichts umgehaengt")
    fremd = eltern_konflikt(eintrag, eltern["id"])
    if fremd is not None:
        raise Abbruch(f"Werkstueck {pfad} haengt in Orca schon unter {fremd!r} statt unter "
                      f"{eltern['id']!r} ({steuer.pfad}); widerspruechlicher Bestand, nichts umgehaengt")
    if not eintrag.get("parentWorktreeId"):
        naht.orca("worktree", "set", "--worktree", "id:" + eintrag["id"],
                  "--parent-worktree", "id:" + eltern["id"])
        eintrag = eintrag_finden(
            orca_eintraege(naht, "Orca-Liste unvollstaendig; Werkstueck-Elternschaft nicht belegt",
                           lokaler_pfad=pfad), pfad)
        if eintrag is None or eintrag.get("parentWorktreeId") != eltern["id"]:
            raise Abbruch(f"Werkstueck {pfad} ist nach `worktree set` kein Kind von {steuer.pfad}; "
                          "Eltern-Verweis nicht belegt")
    return pfad


def neustart_done_pruefen(eintraege, sitzungen):
    """Ausnahmen gelten nur fuer frisch eindeutig gelistete done-Sitzungen, nie fuer einen Zug."""
    for sid in sitzungen:
        treffer = [a for a in eintraege if isinstance(a, dict) and a.get("orcaSessionId") == sid]
        if len(treffer) != 1 or treffer[0].get("state") != "done":
            if any(a.get("state") in ERREICHBARE_ZUSTAENDE for a in treffer):
                raise Abbruch(f"alter Chat {sid} arbeitet wieder; Handgriff: Chat in Orca ansehen "
                              "und fertig werden lassen oder schließen, danach `neustart` erneut")
            raise Abbruch(f"Sitzung {sid}: state: done nicht frisch eindeutig bestaetigt; "
                          "nichts gestartet")


def sitzung_vorbereiten(naht, *, sitzung, nr, titel, ordner, zweig, issue, projekt, rolle,
                    rolle_angegeben, werkzeug, eltern, angelegt, wiederholung, ignorieren=(), worker=False,
                    starter_behalten=False):
    """Schritte (3) bis (5) aus `auf`, gemeinsam mit `neustart` genutzt (E7.11h).

    Herausgeloest, nicht kopiert: `auf` und `neustart` laufen nach demselben Kern (Auftrag.md samt
    Starter-Zeilen, Sitzungs-Pruefung, Marke `laeuft`, Board). `angelegt` ist
    nur die Herkunft des Ordners fuer die Ausgabe. `ignorieren` nennt Sitzungs-Ids, die als nicht
    erreichbar gelten - beim Neustart der Ziel-Chat und eingetragene Alt-Chats mit frischem
    done (E7.11h 5d); bei `auf` leer. Rueckgabe: (Stand/Abbruchtext, Warnungen, startbereit).
    """
    datei = Path(ordner) / "Auftrag.md"
    starter_zeilen = ([z for z in datei.read_text(encoding="utf-8").splitlines(keepends=True)
                       if z.startswith(("Starter:", "Starter-Ticket:"))] if starter_behalten else [])
    warnungen = []
    ordner_stand = "Ordner angelegt" if angelegt else "Ordner stand schon"
    # Einwand 2: `stand` steht vor dem try, damit die Fehlerbehandlung auch dann einen echten
    # Zwischenstand nennt, wenn schon die Pruefung/Schreibung von Auftrag.md scheitert.
    stand = f"{ordner_stand}, Auftrag.md unklar (Prüfung oder Schreiben nicht abgeschlossen)"
    try:
        if ignorieren:
            neustart_done_pruefen(naht.sitzungen_im(ordner), ignorieren)
        if worker:
            # Nur die Fern-Anlage prueft vor jeder Auftrag-/Starter-Schreibung.
            laufend, beendet = sitzungen_teilen(naht, ordner, ignorieren)
            if laufend:
                gefunden = ", ".join(
                    f"Sitzung {a.get('orcaSessionId')} ist erreichbar ({a.get('state')})"
                    for a in laufend)
                raise Abbruch(f"#{nr}: Ordner {ordner} · {gefunden}; nichts gestartet")
        werkstueck = None
        if projekt is not None:
            stand = f"{ordner_stand} ({ordner}); Werkstueck-Anlage unklar; nichts wird geloescht"
            werkstueck = werkstueck_starten(naht, projekt, Ziel(Path(ordner), zweig))
            stand = f"{ordner_stand}, Werkstueck {werkstueck}"
        if datei.is_file() and not naht.auftrag_offen(ordner, nr):                         # (3)
            if rolle_angegeben:
                # Einwand 3: Bestandsordner mit voller Auftragsdatei - `--rolle` ersetzt NUR den
                # Rollen-Abschnitt (Legacy-Form), der Auftrag bleibt sonst Zeichen fuer Zeichen.
                naht.rolle_setzen(ordner, nr, rolle)
                stand = f"{ordner_stand}, Rolle gesetzt, Auftrag.md blieb sonst unverändert"
            else:
                stand = f"{ordner_stand}, Auftrag.md stand schon, unverändert"
        else:
            # Beim Neustart steht die Alt-Chat-Zeile des eben umbenannten Chats schon da; das
            # Nachholen einer unvollstaendigen Auftragsdatei darf diese Belege nicht verwerfen.
            vermerkt = alt_chats_lesen(ordner) if ignorieren else set()
            try:
                naht.auftrag_schreiben(ordner, issue, rolle)
            finally:
                for alt in sorted(vermerkt):
                    alt_chat_setzen(ordner, alt)
                if starter_behalten:
                    text = datei.read_text(encoding="utf-8")
                    text = "".join(z for z in text.splitlines(keepends=True)
                                   if not z.startswith(("Starter:", "Starter-Ticket:")))
                    datei.write_text(text.rstrip("\n") + "\n" + "".join(starter_zeilen), encoding="utf-8")
            stand = f"{ordner_stand}, Auftrag.md geschrieben"
        if werkstueck is not None:
            naht.werkstueck_eintragen(ordner, issue, projekt, werkstueck)
            stand += f", Werkstueck {werkstueck} eingetragen"
        # Beim normalen auf/neustart bleibt die historische Starter-Reihenfolge erhalten.
        if not starter_behalten:
            naht.starter_setzen(datei, sitzung)
            stand += ", Starter-Zeile gesetzt"
        # E7.11k: die Nummer des Starters fuer `wieder`. Bei vorhandenem Ordner ohne `--titel` ist
        # der Selektor noch offen und wird nur dafuer lesend bestimmt - kein neuer Start-Abbruch.
        if starter_behalten:
            stand += ", Starter-Zeilen des urspruenglichen Starters unveraendert"
        elif worker:
            naht.starter_ticket_setzen(datei, None)
            meldeweg_setzen(datei, True)
        else:
            meldeweg_setzen(datei, False)
            starter_nr, grund = None, None
            try:
                starter_nr, grund = starter_nummer(eltern or eltern_selektor(
                    naht, sitzung, folge="Starter-Nummer nicht bestimmbar"))
            except Abbruch as exc:
                grund = str(exc)
            naht.starter_ticket_setzen(datei, starter_nr)
            if grund is not None:
                warnungen.append(f"Starter-Ticket nicht eingetragen: {grund}")
        if not worker:
            laufend, beendet = sitzungen_teilen(naht, ordner, ignorieren)                   # (4)
        if laufend:
            gefunden = ", ".join(
                (f"Sitzung {a.get('orcaSessionId')} ist erreichbar ({a.get('state')})" if a.get("orcaSessionId")
                 else f"Sitzung ohne Id ist erreichbar ({a.get('state')}; Chat-Zustand nicht prüfbar)")
                for a in laufend)
            return ((f"#{nr}: Ordner {ordner} · {stand} · {gefunden}; nichts gestartet — "
                     f"Nachricht per `orca orchestration send` oder Hans öffnet sie"), warnungen, False)
        if beendet:
            alten = ", ".join(f"{a.get('orcaSessionId')} ({a.get('state')})" for a in beendet)
            stand += f", alte Sitzung {alten} beendet und geschlossen"
        meldung = naht.marke_setzen(nr)                                                    # (5) Einwand 1
        if meldung:
            raise Abbruch(f"Marke laeuft nicht gesetzt: {meldung}")
        stand += ", Marke laeuft gesetzt"
        meldung = naht.board()
        if meldung:
            warnungen.append(f"Board-Abgleich: {meldung}")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        raise Abbruch(f"{exc}\nZwischenstand: {stand}, Sitzung nicht gestartet. {wiederholung}") from exc
    return stand, warnungen, True


def sitzung_launchen(naht, *, nr, titel, ordner, zweig, rolle, werkzeug, stand, warnungen, wiederholung,
                     neustart_lauf=False, modell=None, start_beleg=None):
    """Nur Launch nach erfolgreicher Vorbereitung; keine Datei-/Marken-Schreibung hier.

    `neustart_lauf` gilt nur fuer `neustart` (E7.11h 7(iv)): meldet Orca Erfolg, liefert aber keine
    Sitzungs-Id, ist der Start unklar und wird nachgeprueft statt als "Sitzung gestartet" gemeldet;
    bei unklarem Start verweist die Meldung nur auf die Pruefung in Orca und den Handgriff.
    `auf` behaelt sein bisheriges Verhalten (`neustart_lauf=False`).
    `modell` (Vorgabe None) geht als `--model` an Orca; None uebergibt kein `--model`.
    """
    launch = False
    try:
        prompt = sitzungs_prompt(rolle, nr, titel, ordner)
        # Oberflaeche (E7.12-0): `claude` startet als Chat (`--surface chat`, gemessen E7.2). Fuer
        # jedes andere Werkzeug wird KEIN `--surface` uebergeben, damit Orca nach Hans' Chat|CLI-
        # Einstellung entscheidet und seinen dokumentierten Terminal-Rueckfall nutzen kann (Quelle:
        # `orca agent launch --help`, Notes 2026-11-28, M25: "--surface chat is refused when Orca can
        # establish before starting anything that this agent cannot open as a chat there. If support
        # cannot be checked, the launch can fall back to a terminal."). Konsequenz: ein erzwungenes
        # `--surface chat` wuerde bei Werkzeugen ohne Chat vorab abgewiesen und landete hier als
        # "Start-Zustand unklar".
        oberflaeche = ("--surface", "chat") if werkzeug == "claude" else ()
        modell_wahl = ("--model", modell) if modell is not None else ()
        launch = True
        antwort = naht.orca("agent", "launch", "--agent", werkzeug, *oberflaeche, *modell_wahl,  # (6)
                            "--worktree", f"path:{ordner}",
                            "--prompt", prompt)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        if launch:
            # Einwand 2: nach einem Launch-Aufruf ist der Zustand unklar (auch eine unlesbare oder
            # ok:false-Antwort kann eine gestartete Sitzung meinen); die Starter-Zeile bleibt stehen.
            # Nur `auf` darf auf die Sitzungs-Pruefung der Wiederholung verweisen; beim Neustart
            # sind eingetragene Alt-Chats ausgenommen, dort gilt der Handgriff.
            selbst = "." if neustart_lauf else ", Wiederholung prueft selbst auf laufende Sitzung."
            raise Abbruch(f"Start-Zustand unklar: {exc}; pruefe in Orca (`orca agent list`)"
                          f"{selbst} {wiederholung}") from exc
        # Vor dem Launch gescheitert: kein Launch-Aufruf ging raus, die Sitzung startete nicht.
        raise Abbruch(f"{exc}\nZwischenstand: {stand}, Sitzung nicht gestartet. {wiederholung}") from exc
    sid = (antwort.get("sessionId") or antwort.get("id")) if isinstance(antwort, dict) else None
    if neustart_lauf and not sid:
        # Einwand 3 (Audit 26e6992ab0ee): ok:true ohne Sitzungs-Id belegt keinen Start. Der Weg
        # "Start-Zustand unklar" fuehrt in `neustart_start_unklar` (Nachpruefung ueber die Liste,
        # kein zweiter Start); `auf` ruft diese Pflicht nicht auf.
        raise Abbruch("Start-Zustand unklar: `orca agent launch` meldete Erfolg, aber ohne "
                      f"Sitzungs-Id ({oberflaeche_text(antwort)}); kein zweiter Start. {wiederholung}")
    if start_beleg is not None:
        start_beleg["neue_sitzung"] = sid
    if sid:
        try:
            naht.orca("chat", "rename", "--session", sid, "--name", f"#{nr} {titel}")
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            warnungen.append(f"Chat-Name nicht gesetzt: {exc}")
    else:
        warnungen.append("Chat-Name nicht gesetzt: Launch-Antwort ohne Sitzungs-Id")
    text = (f"#{nr}: Ticket offen · Ordner {ordner} · Zweig {zweig} · {stand} · Sitzung gestartet"
            + (f" ({sid})" if sid else "")
            + f" · Werkzeug {werkzeug}" + (f" · Modell {modell}" if modell is not None else "")
            + f" · {oberflaeche_text(antwort)}")
    return text, warnungen


def sitzung_starten(naht, *, modell=None, **parameter):
    """auf bereitet vor und startet nur bei freiem Ordner; Worker-Anlage startet keinen Agenten."""
    stand, warnungen, bereit = sitzung_vorbereiten(naht, **parameter)
    if parameter.get("worker"):
        if not bereit:
            raise Abbruch(stand)
        return stand + f"\nTicket-Ordner: {Path(parameter['ordner']).resolve()}", warnungen
    if not bereit:
        return stand, warnungen
    return sitzung_launchen(naht, **{k: parameter[k] for k in
                            ("nr", "titel", "ordner", "zweig", "rolle", "werkzeug", "wiederholung")},
                            stand=stand, warnungen=warnungen, modell=modell)


def fern_beenden_vor_ort(naht, nr, wort, lesend, ort="Razer"):
    """Laeuft im Razer-Klon: dieselben Git-/Datei-/Werkstueck-Sicherungen wie lokal.

    Laeuft lokal am Razer, deshalb ohne --environment (dort ist razer kein gekoppelter Server).

    Die Funktion wird als Quelltext geschickt; die bestehende Bibliothek am Ziel liefert
    pruefen/beenden. Keine Annahme ueber ein lokal gemountetes Razer-Dateisystem.
    """
    original = naht.orca

    def gezielt(*args, **kwargs):
        daten = original(*args, **kwargs)
        if args[:2] == ("worktree", "list"):  # noqa: SIM102 - Bestandspruefung
            if (not isinstance(daten, dict) or daten.get("truncated") is not False
                    or not isinstance(daten.get("hostScope"), dict)
                    or daten["hostScope"].get("omittedHostIds") != []
                    or not isinstance(daten.get("worktrees"), list)):
                raise Abbruch(f"{ort}-Worktree-Liste unvollstaendig; nichts geschlossen oder geraeumt")
        if args[:2] == ("agent", "list"):
            agenten_aus(daten, "nichts geschlossen oder geraeumt")
        return daten

    naht.orca = gezielt
    try:
        # Auch ohne Ordner keine Freigabe auf unvollstaendiger Sitzungsgrundlage.
        eintraege = orca_eintraege(naht)
        agenten_aus(naht.orca("agent", "list"), "nichts geschlossen oder geraeumt")
        ziele = [z for z in worktrees(naht) if z.nr == nr]
        if len(ziele) > 1:
            raise Abbruch(f"Ticket #{nr}: {len(ziele)} passende Worktrees; Ziel nicht eindeutig")
        if not ziele:
            # Fehlender Ordner ist nur dann belegt, wenn BEIDE Registrierungen leer sind.
            # Kein geratenes Verzeichnis, kein rm zum blossen Abmelden eines Orca-Restes.
            reste = [e for e in eintraege if e.get("branch") is not None
                     and re.fullmatch(rf"refs/heads/ticket/{re.escape(nr)}-.+", e["branch"])]
            if reste or naht.werkstuecke(nr):
                raise Abbruch(f"Ticket #{nr}: Orca-Rest oder Werkstueck ohne Steuer-Ordner; nichts geaendert")
            st, herkunft = naht.stellung(nr)
            if not lesend and st == "an" and not wort:
                raise Abbruch("Schließen braucht Hans' Wort")
            zustand = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
            if zustand not in ("OPEN", "CLOSED"):
                raise Abbruch(f"Ticket #{nr}: ungueltiger Zustand {zustand}")
            tor = ""
            if zustand != "CLOSED":
                frei, tor = praxis_freigabe(naht, nr, lesend=lesend)
                if not frei and not lesend:
                    raise Abbruch(f"{tor}; nichts geschlossen, nichts geraeumt")
            zweige = naht.git("branch", "--list", f"ticket/{nr}-*",
                              "--format=%(refname:short)").stdout.splitlines()
            if not lesend and zweige:
                naht.git("fetch", "origin")
                for zweig in zweige:
                    if naht.git("merge-base", "--is-ancestor", zweig, "origin/main",
                                erlaubt=(0, 1)).returncode:
                        raise Abbruch(f"Zweig {zweig} ungelandet; nichts geschlossen oder geraeumt")
            if lesend:
                return (f"#{nr}: kein registrierter Ticket-Worktree am {ort}; Ticket {zustand}; nur geprueft"
                        + (f"; {tor}" if tor else ""))
            if st in ("semi", "aus"):
                naht.protokoll(nr, st, herkunft)
            if zustand != "CLOSED":
                beleg = wort if wort else f"Halte-Tafel abschluss={st} ({herkunft})"
                naht.gh("issue", "close", nr, "--comment", beleg)
            for zweig in zweige:
                restzweig_entfernen(naht, zweig)
            return ergebnis(nr, "zu", "nicht registriert", "weg", "weg", "unbekannt",
                            abschluss_nachziehen(naht, nr))
        ziel = ziele[0]
        if norm(ziel.pfad) == norm(Path.cwd()) or norm(Path.cwd()).startswith(norm(ziel.pfad) + os.sep):
            raise Abbruch("eigener Ordner als Ziel; nichts geaendert")
        b = pruefen(naht, ziel, wort, lesend, repo_wurzeln=orca_repo_wurzeln(naht))
        # Sitzungs-Schutz wie lokal: liegt in beenden() (arbeitende Sitzungen sperren, done nicht;
        # ein offener Chat nach worker_done ist am Razer der Normalfall). Fuer --pruefen dieselbe
        # Lesung ohne Wirkung, damit es nicht gruener meldet als ende.
        if lesend:
            # (`from orca_ticket import *` fuehrt Unterstrich-Namen wie _stand_im_ordner nicht mit.)
            if b.zustand != "CLOSED":
                _, tor = praxis_freigabe(naht, nr, lesend=True)
                print(tor)
            for p in [ziel.pfad, *(w.ziel.pfad for w in b.werkstuecke)]:
                for sitzung in arbeitende_sitzungen(naht, p):
                    raise Abbruch(f"Kind arbeitet (Sitzung {sitzung.get('orcaSessionId')}, "
                                  f"Zustand {sitzung.get('state')}); nur geprueft")
            return f"{ziel.pfad}: {b.urteil} · Ticket {b.zustand}; nur geprueft"
        if b.urteil not in ("raeumbar", UNBEKANNT_BLEIBT):
            raise Abbruch(f"{ziel.pfad}: {b.urteil}; nichts geschlossen oder geraeumt")
        return beenden(naht, b, wort)
    finally:
        naht.orca = original


def fern_beenden(naht, args):
    """Expliziter Fernweg; Terminal-Schema und Lebenszeichen wie bei fern_starten.

    Wert: FERN_LESEPAUSE_S=0.5 s, Quelle: bestehender #3202-Fernweg; Konsequenz:
    maximal zwei Leseabfragen/s, keine Laufzeitkappe und kein lokaler Ersatzpfad.
    """
    umgebung, nr = args.rechner, str(args.ticket)
    klon = klon_pfad(naht, umgebung)  # vor jeder Aenderung; bei Zweifel lauter Abbruch
    ort = ort_name(umgebung)
    ersatz = (f'Ersatz: am {ort} im Klon {klon} als Mini/Chef '
              f'`python scripts/orca_ticket.py ende --ticket {nr}` mit demselben Hans-Wort '
              'ausfuehren; zuvor Orca dort starten bzw. Verbindung pruefen')
    handle, ausgabe, ergebnis_text, fehler = None, [], None, None
    try:
        # Vor Terminal-Anlage: Erreichbarkeit und Vollstaendigkeit ohne jede Wirkung belegen.
        daten = naht.orca("worktree", "list", "--environment", umgebung)
        if (not isinstance(daten, dict) or daten.get("truncated") is not False
                or not isinstance(daten.get("hostScope"), dict)
                or daten["hostScope"].get("omittedHostIds") != []
                or not isinstance(daten.get("worktrees"), list)):
            raise Abbruch(f"{ort}-Worktree-Liste unvollstaendig; nichts geschlossen oder geraeumt")
        agenten_aus(naht.orca("agent", "list", "--environment", umgebung),
                    "nichts geschlossen oder geraeumt")
        # Nur die neue Funktion transportieren, nicht das Repository oder Zugangsdaten.
        # Bestehende Bibliotheksfunktionen werden direkt aus dem Razer-Klon importiert.
        code = ("import sys; sys.path.insert(0, 'scripts')\nfrom orca_ticket import *\n"
                + inspect.getsource(fern_beenden_vor_ort)
                + "\nprint('KS_ENDE_RESULT ' + json.dumps(fern_beenden_vor_ort("
                + "Naht(), " + repr(nr) + ", " + repr(args.hans_wort) + ", "
                + repr(args.pruefen) + ", " + repr(ort) + "), ensure_ascii=True))\n")
        kodiert = base64.b64encode(code.encode("utf-8")).decode("ascii")
        python = "import base64;exec(base64.b64decode('" + kodiert + "'))"

        def ps(text):
            return "'" + str(text).replace("'", "''") + "'"

        befehl = ("& { $ksExit = 1; try { "
                  f"Set-Location -LiteralPath {ps(klon)} -ErrorAction Stop; "
                  f"python -c {ps(python)}; $ksExit = $LASTEXITCODE "
                  "} catch { Write-Output $_; $ksExit = 1 } "
                  'finally { Write-Output ("KS_ENDE_EXIT " + $ksExit) } }')
        antwort = naht.orca("terminal", "create", "--environment", umgebung,
                            "--worktree", "path:" + klon, "--shell", "powershell.exe",
                            "--command", befehl)
        handle = antwort["terminal"]["handle"]
        if not isinstance(handle, str) or not handle:
            raise Abbruch("Terminal-Anlage ohne handle")
        cursor = 0
        while True:
            terminal = naht.orca("terminal", "read", "--environment", umgebung,
                                 "--terminal", handle, "--cursor", str(cursor))["terminal"]
            tail = terminal["tail"]
            if not isinstance(tail, list) or not all(isinstance(z, str) for z in tail):
                raise Abbruch("Terminal-Ausgabe ohne lesbare tail-Zeilen")
            cursor = terminal["nextCursor"]
            if cursor is None:
                raise Abbruch("Terminal-Ausgabe ohne nextCursor")
            ende = None
            for zeile in tail:
                if zeile.startswith("PS ") or "& { $ksExit = 1; try { " in zeile:
                    continue
                ausgabe.append(zeile)
                if zeile.startswith("KS_ENDE_RESULT "):
                    ergebnis_text = json.loads(zeile[len("KS_ENDE_RESULT "):])
                    if not isinstance(ergebnis_text, str):
                        raise Abbruch("Fern-Ergebnis ist kein Text")
                if re.fullmatch(r"KS_ENDE_EXIT -?\d+", zeile):
                    ende = int(zeile.split()[1])
            if ende is not None:
                if ende != 0 or ergebnis_text is None:
                    raise Abbruch(f"Fern-Befehl beendet (Exit {ende}), kein belegter Abschluss")
                break
            if terminal["status"] != "running":
                raise Abbruch("Terminal ohne erfolgreiches Endsignal beendet")
            time.sleep(FERN_LESEPAUSE_S)
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        fehler = str(exc)
    finally:
        if handle:
            try:
                naht.orca("terminal", "close", "--environment", umgebung, "--terminal", handle)
            except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
                fehler = f"{fehler or 'Fern-Abschluss erfolgt'}; Terminal-Schliessen fehlgeschlagen: {exc}"
    if fehler:
        raise Abbruch("Fern-Abschluss fehlgeschlagen; nach Terminal-Anlage Zustand ggf. teilweise "
                      f"geaendert: {fehler}\n{ort}-Ausgabe:\n" + "\n".join(ausgabe) + "\n" + ersatz)
    # Die bestehenden Datei-Listen und Hinweise aus beenden bleiben auch fern sichtbar.
    for zeile in ausgabe:
        if not zeile.startswith(("KS_ENDE_RESULT ", "KS_ENDE_EXIT ")):
            print(zeile, file=sys.stderr)
    return ergebnis_text


KS_KENNUNG = "github.com/Hans-Henschel/kalter-stern"


def ort_name(umgebung):
    """Name des Rechners in Fern-Meldungen: `razer` bleibt `Razer` (Wortlaut unveraendert), sonst der Name."""
    return "Razer" if umgebung == "razer" else umgebung


def selektor_umgebung(text):
    """Umgebungsname aus einem Host-Selektor (`--environment <name>`), sonst None."""
    teile = shlex.split(text) if isinstance(text, str) else []
    if len(teile) != 2 or teile[0] != "--environment" or not teile[1] or teile[1].startswith("-"):
        return None
    return teile[1]


def ausgelassene_rechner(scope):
    """Rechnernamen der ausgelassenen Hosts aus `omittedHostSelectors`; None, wenn einer nicht bestimmbar ist."""
    roh = scope.get("omittedHostSelectors") if isinstance(scope, dict) else None
    fuer = {s["hostId"]: s.get("selector") for s in (roh if isinstance(roh, list) else [])
            if isinstance(s, dict) and isinstance(s.get("hostId"), str)}
    namen = [selektor_umgebung(fuer.get(h)) for h in scope.get("omittedHostIds") or []]
    return None if not namen or None in namen else list(dict.fromkeys(namen))


def ausgelassen_hinweis(exc):
    """Hinweis in `ende` bei ausgelassenem Fremdhost: nennt den Rechner aus den Host-Selektoren; ist er nicht
    bestimmbar, nennt er die ausgelassenen Host-Ids und verweist auf `orca host list` statt auf einen
    geratenen Namen (keine feste Rechnerliste neben Orca)."""
    namen = getattr(exc, "omitted_rechner", None)
    if namen:
        return "".join(f" Liegt der Ordner am {ort_name(n)}? Dann `ende --ticket <nr> --rechner {n}`."
                       for n in namen)
    hosts = ", ".join(getattr(exc, "omitted_host_ids", None) or []) or "unbekannt"
    # Alter Razer-Satz bleibt Wort fuer Wort (Razer bleibt gleich, tests :1135); er ist kein geratener
    # Rechnername neben Orca, sondern der bisherige Hinweis. Der neue Satz sagt laut, dass der Rechner offen ist.
    return (f" Liegt der Ordner am {ort_name('razer')}? Dann `ende --ticket <nr> --rechner razer`."
            f" Ausgelassene Hosts: {hosts}. Rechner nicht bestimmbar: `orca host list` zeigt die gekoppelten "
            "Rechner; dann `ende --ticket <nr> --rechner <name>`.")


def klon_pfad(naht, rechner):
    """Klon des Repos am Rechner. `razer`: Festwert `RAZER_KLON`, keine Abfrage (Razer bleibt gleich).

    Sonst fragt es Orca (`repo list --environment <rechner>`), filtert auf die Repo-Kennung und
    schliesst Ticket-Ordner-Repos (Pfad-Segment `*.worktrees`) aus; genau ein Treffer ist der Klon,
    sonst lauter Abbruch mit allen Kandidaten. Keine Uebersteuerung (GL25-E1)."""
    if rechner == "razer":
        return RAZER_KLON
    hinweis = (f"Registrierung in Orca berichtigen (`orca repo add/remove --environment {rechner}`); "
               "nichts geaendert")
    try:
        daten = naht.orca("repo", "list", "--environment", rechner)
        repos = daten["repos"]
        if not isinstance(repos, list):
            raise TypeError("repo list ohne Liste")
        treffer = []
        for repo in repos:
            identitaet = repo.get("gitRemoteIdentity") or {}
            if identitaet.get("canonicalKey") != KS_KENNUNG:
                continue
            pfad = str(repo["path"])
            if any(teil.endswith(".worktrees") for teil in re.split(r"[\\/]", pfad)):
                continue
            treffer.append(pfad)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise Abbruch(f"Klon-Abfrage in Orca ({rechner}) fehlgeschlagen: {exc}\n{hinweis}") from exc
    if len(treffer) != 1:
        kandidaten = ", ".join(treffer) if treffer else "keiner"
        raise Abbruch(f"Klon am Rechner {rechner} nicht eindeutig ({len(treffer)} Treffer fuer {KS_KENNUNG}); "
                      f"Kandidaten: {kandidaten}\n{hinweis}")
    return treffer[0]


def fern_ersatz(nr, sitzung, rolle=None, rechner="razer", klon=RAZER_KLON):
    rollen_arg = f" --rolle {rolle}" if rolle else ""
    if rechner == "razer":
        return (f'Ersatz: ssh hansh@razer "cd {klon} && python scripts/orca_ticket.py '
                f'auf {nr} --starter orca_session_id:{sitzung} --ohne-start{rollen_arg}" '
                'und danach worker-start von Hand')
    return (f'Ersatz: am Rechner {rechner} lokal angemeldet im Klon {klon} '
            f'`python scripts/orca_ticket.py auf {nr} --starter orca_session_id:{sitzung} '
            f'--ohne-start{rollen_arg}` ausfuehren und danach worker-start von Hand')


def fern_starten(naht, args, sitzung, rolle, klon=None):
    """Mini bleibt Koordinator; am Ziel werden erst Dateien angelegt, dann ein Worker gestartet.

    Jede erfolgreiche running-Antwort des Razers ist ein Lebenszeichen, auch ohne neue Zeile.
    Ein haengender Python-Prozess wird vom Mini/Hans per Abbruch beendet, nicht per Stoppuhr.
    """
    umgebung = args.rechner
    klon = klon or klon_pfad(naht, umgebung)
    starter = "orca_session_id:" + sitzung
    ort = ort_name(umgebung)
    ersatz = fern_ersatz(args.nr, sitzung, args.rolle, umgebung, klon)
    # PowerShell-Literale: keine Interpolation von Sitzung/Benutzerargumenten im Fern-Terminal.
    def ps(text):
        return "'" + str(text).replace("'", "''") + "'"

    argumente = ["auf", args.nr, "--starter", starter, "--ohne-start"]
    if args.rolle:
        argumente += ["--rolle", args.rolle]
    befehl = ("& { $ksExit = 1; try { "
              f"Set-Location -LiteralPath {ps(klon)} -ErrorAction Stop; "
              "python scripts/orca_ticket.py " + " ".join(ps(a) for a in argumente)
              + "; $ksExit = $LASTEXITCODE } catch { Write-Output $_; $ksExit = 1 } "
              'finally { Write-Output ("KS_AUF_ENDE " + $ksExit) } }')
    handle = None
    ausgabe = []
    fehler = None
    ordner = None
    angelegt = False
    warnungen = []
    try:
        antwort = naht.orca("terminal", "create", "--environment", umgebung,
                            "--worktree", "path:" + klon, "--shell", "powershell.exe",
                            "--command", befehl)
        handle = antwort["terminal"]["handle"]
        if not isinstance(handle, str) or not handle:
            raise Abbruch(f"Terminal-Anlage ohne handle: {antwort}")
        cursor = 0
        while True:
            try:
                antwort = naht.orca("terminal", "read", "--environment", umgebung,
                                    "--terminal", handle, "--cursor", str(cursor))["terminal"]
            except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
                raise Abbruch(f"{ort}-Stand unklar (Anlage evtl. teilweise erfolgt): {exc}") from exc
            # Gemessenes Schema: gl11_e6_orca_json_roh.txt, result.terminal.
            tail = antwort["tail"]
            if not isinstance(tail, list) or not all(isinstance(z, str) for z in tail):
                raise Abbruch(f"Terminal-Ausgabe ohne lesbare tail-Zeilen: {antwort}")
            cursor = antwort["nextCursor"]
            if cursor is None:
                raise Abbruch("Terminal-Ausgabe ohne nextCursor")
            # Stream statt Screen ab Cursor 0: Warnungen bleiben unumbrochen.
            # PSReadLine zeichnet die eigene Befehlszeile teils mehrfach in einer Zeile neu
            # (gemessen am Razer 2026-12-01, gl11_e6_orca_json_roh.txt Z.121-150).
            tail = [z for z in tail if not z.startswith("PS ")
                    and "& { $ksExit = 1; try { " not in z]
            ausgabe.extend(tail)
            for zeile in tail:
                if "WARNUNG" in zeile:
                    print(zeile, file=sys.stderr)
            ende = None
            for zeile in tail:
                if zeile.startswith("Ticket-Ordner: "):
                    ordner = zeile[len("Ticket-Ordner: "):].strip()
                if re.fullmatch(r"KS_AUF_ENDE -?\d+", zeile):
                    ende = int(zeile.split()[1])
            if ende is not None:
                if ende != 0 or not ordner:
                    raise Abbruch(f"Fern-Befehl beendet (Exit {ende}), keine erfolgreiche Anlage")
                angelegt = True
                break
            if antwort["status"] != "running":
                raise Abbruch("Terminal ohne erfolgreiches Endsignal beendet")
            # Auch ohne neue Zeilen ist die erfolgreiche running-Antwort ein Lebenszeichen.
            # Router-Urteil Runde 2, #3202: keine Zeitgrenze; nur Endsignal/Status/Orca-Fehler.
            time.sleep(FERN_LESEPAUSE_S)
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        fehler = str(exc)
    finally:
        if handle:
            try:
                naht.orca("terminal", "close", "--environment", umgebung, "--terminal", handle)
            except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
                if angelegt:
                    warnungen.append(f"Anlage am {ort} erfolgt (Ordner {ordner}), "
                                     f"Terminal-Schließen fehlgeschlagen: {exc}")
                else:
                    schliessfehler = f"Terminal {handle} nicht geschlossen: {exc}"
                    fehler = f"{fehler}; {schliessfehler}" if fehler else schliessfehler
    if fehler:
        raise Abbruch(f"Fern-Anlage fehlgeschlagen: {fehler}\n{ort}-Ausgabe:\n"
                      + "\n".join("    " + z for z in ausgabe) + "\n" + ersatz)
    worker_befehl = None
    try:
        issue = naht.ticket_holen(args.nr, None, None, None, None)
        worker_befehl = ("orchestration", "worker-start", "--on", umgebung,
                         "--worktree", "path:" + ordner, "--agent", "claude", "--keep-open",
                         "--task-title", f"ticket-{args.nr}", "--spec",
                         sitzungs_prompt(rolle, args.nr, issue["title"], ordner))
        antwort = naht.orca(*worker_befehl)
        dispatch = antwort.get("dispatchId")
        if not isinstance(dispatch, str) or not dispatch:
            raise Abbruch(f"Worker-Start ohne Dispatch-Id, Start-Zustand unklar: {antwort}")
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        handgriff = (subprocess.list2cmdline(["orca", *worker_befehl, "--json"])
                     if worker_befehl is not None else ersatz)
        raise Abbruch(f"Worker-Start fehlgeschlagen (Start-Zustand unklar): {exc}\n"
                      f"Angelegter {ort}-Ordner: {ordner}; nichts geloescht; vor Wiederholung Worker pruefen.\n"
                      f"Worker-Start von Hand: {handgriff}\n{ersatz}") from exc
    state = antwort.get("state")
    text = f"#{args.nr}: Ticket-Ordner: {ordner} · Dispatch-Id: {dispatch} · state={state}"
    if antwort.get("blockedReason") is not None:
        text += f" · blockedReason={antwort['blockedReason']}"
    if state != "ready":
        text += f"\nwartet auf Bestätigung am {ort} (state={state})"
    return "\n".join([*("WARNUNG: " + w for w in warnungen), text])


def starten(naht, args):
    """`auf`: Reihenfolge fest (1) Ticket (2) Orca-Ordner ohne Sitzung, ausdruecklich unter dem
    Worktree der startenden Sitzung (E7.11a; bestimmt vor der ersten Aenderung) (3) Auftrag.md samt
    Rollen-Zeile (bei vorhandenem Auftrag nur diese) und Starter (4) Sitzungs-Pruefung in Orca
    (vor jedem Launch, kein Raten). Nur die Worker-Anlage prueft vor dem Schreiben von Auftrag,
    Starter und Meldeweg: eine laufende Sitzung behaelt dort ihren Rueckweg.
    (5) Marke `laeuft` (Einwand 1: Fehler bricht vor dem Launch ab), Board-Abgleich
    (Einwand 1: Fehler nur WARNUNG), dann Launch. Vor (2) aendert ein Abbruch
    nichts (ausser einem per --titel neu angelegten Ticket); nach einem Launch-Aufruf bleibt die
    Starter-Zeile stehen und die Meldung heisst `Start-Zustand unklar` - die Wiederholung prueft
    selbst auf laufende Sitzung, statt die Zeile als Raten zurueckzunehmen.

    SYS-TICKET-DOPPEL-01: bei `--titel` sucht der Lauf unmittelbar vor (1) nach offenen Tickets mit
    aehnlichem Titel und haelt an (`EntscheidungFehlt`, Exit 4), solange die Wahl `--eltern` /
    `--eigenstaendig` und bei Treffern `--trotz` fehlt; erst danach entsteht ein Ticket.

    E7.12-0: das Werkzeug (`--agent`, Vorgabe `claude`) wird direkt nach der Rollen-Pruefung und
    VOR `eltern_selektor`/`ticket_holen` gegen `orca agent installed` geprueft - ein unbekannter
    oder nicht installierter Wert bricht mit der Liste der installierten Werkzeuge ab, ohne eine
    Aenderung. `claude` behaelt `--surface chat`; jedes andere Werkzeug startet ohne `--surface`
    (Orca entscheidet nach Hans' Chat|CLI-Einstellung, M25), die Ausgabe nennt Werkzeug und
    Oberflaeche.

    #2982: direkt danach, ebenfalls vor jeder Aenderung, steht das Modell fest
    (`modell_aufloesen`: `opencode` ohne `--model` bekommt `OPENCODE_VORGABE_MODELL`; erlaubt ist
    nur die Freigabe `routing` der Modellkarte); die Ausgabe nennt das Modell."""
    worker = args.ohne_start
    sitzung = args.starter[len("orca_session_id:"):] if worker else os.environ.get(SESSION_VAR, "").strip()
    if not worker:
        if not sitzung:
            raise Abbruch(f"{SESSION_VAR} fehlt: der Start laeuft nur aus einer Orca-Mini-Sitzung; nichts geaendert")
        if naht.rolle(Path.cwd()) not in ("chef", "mini"):
            raise Abbruch("nur Chef oder Mini")
    # E7.12-0: das gewuenschte Werkzeug gegen die installierten pruefen, VOR jeder Aenderung -
    # ein Weg fuer alle Werte, auch fuer die Vorgabe `claude` (kein stiller Rueckfall).
    werkzeug = args.agent
    klon = klon_pfad(naht, args.rechner) if args.rechner else None  # GL25-E1: vor jeder Aenderung
    try:
        werkzeug_installiert(naht, werkzeug)
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        if args.rechner:
            raise Abbruch(f"{exc}; nichts geaendert\n"
                          f"{fern_ersatz(args.nr, sitzung, args.rolle, args.rechner, klon)}") from exc
        raise
    modell = modell_aufloesen(werkzeug, args.model)
    rolle = args.rolle or "ticket"
    if args.rechner:
        return fern_starten(naht, args, sitzung, rolle, klon)
    # E7.11a: bei `--titel` ist (1) schon eine Aenderung und der Ordner sicher neu - Eltern vorher.
    if worker:
        eltern = "path:" + naht.git("rev-parse", "--show-toplevel", cwd=Path.cwd()).stdout.strip()
    else:
        eltern = eltern_selektor(naht, sitzung) if args.titel else None
    # SYS-TICKET-DOPPEL-01: erst nach den reinen Lese-Pruefungen (Werkzeug, Eltern-Worktree) und
    # unmittelbar vor der ersten Wirkung `ticket_holen`; nur bei `--titel` (`auf <nr>` unveraendert).
    # Die Treffersuche und die Eltern-Pruefung sind rein lesend; ein Fehler dabei legt nichts an.
    treffer = titel_pruefung(naht, args) if args.titel else []
    eltern_ticket = args.eltern_ticket if args.titel else None
    if eltern_ticket is not None:
        eltern_pruefen(naht, eltern_ticket)
    issue = naht.ticket_holen(args.nr, args.titel, args.ziel, args.dringlichkeit, args.projekt,
                              eltern=eltern_ticket)  # (1)
    if treffer:
        print("Treffer: " + " ".join(f"#{n}" for n in treffer))
    nr, titel = issue["number"], issue["title"]
    # Wiederholungsbefehl traegt die urspruengliche Rolle mit (sonst wuerde `ticket` greifen);
    # das Werkzeug nur, wenn es nicht die Vorgabe ist (E7.12-0), das Modell nur, wenn gesetzt.
    befehl = (f"python scripts/orca_ticket.py auf {nr}"
              + (f" --rolle {args.rolle}" if args.rolle else "")
              + (f" --agent {werkzeug}" if werkzeug != "claude" else "")
              + (f" --model {args.model}" if args.model is not None else ""))

    def weiter(ordner_stand):
        """Einwand 2: bei `--titel` ist das Ticket seit (1) da - jede Abbruch-Meldung danach nennt es
        und den Weg weiter; `ordner_stand` sagt, was ueber den Ordner belegt ist."""
        if not args.titel:
            return ""
        return (f"\nTicket #{nr} angelegt, {ordner_stand}; "
                f"weiter mit `{befehl}`")

    def eintraege(ordner_stand, lokaler_pfad=None):
        """Einwand 4: `orca_eintraege` bricht sonst mit der Loesch-Meldung der unvollstaendigen
        Grundlage ab - im Start ist der Zwischenstand der richtige Satz (Einwand 2: bei `--titel`
        samt angelegtem Ticket)."""
        bezug = f"Ticket #{nr} angelegt, " if args.titel else ""
        return orca_eintraege(
            naht, f"Orca-Liste unvollständig; {bezug}{ordner_stand} — prüfen, dann "
                  f"`{befehl}` wiederholen", lokaler_pfad=lokaler_pfad)

    projekt = naht.projekt(issue)
    if projekt is not None:
        # Lesend vor der ersten Aenderung: Repo-Liste-Schema und Alt-Werkstuecke auf der Platte.
        # Orca-Kinder lassen sich erst zuordnen, wenn der Steuer-Ordner steht; die volle
        # Mehrfachtreffer-Pruefung beider Quellen macht `werkstueck_starten` vor Auftrag/Launch.
        # Audit 2918db6ca856/146201867a05: bei `--titel` ist das Ticket seit (1) da - ein Fehler
        # dieses lesenden Vorlaufs nennt Nummer und Fortsetzung statt nur `orca: ...`.
        try:
            orca_repos(naht)
            alt = {norm(p) for p in naht.werkstuecke(nr)}
        except Abbruch as exc:
            raise Abbruch(f"{exc}{weiter('Ordner nicht')}") from exc
        if len(alt) > 1:
            raise Abbruch(f"Mehrere Werkstuecke zu #{nr} ({', '.join(sorted(alt))}); nichts angelegt"
                          f"{weiter('Ordner nicht')}")
    zweig = f"ticket/{nr}-{naht.kurzname(titel)}"
    vorhanden = [z for z in worktrees(naht) if z.nr == str(nr)]
    if len(vorhanden) > 1:
        raise Abbruch(f"Ticket #{nr}: {len(vorhanden)} passende Worktrees; Ziel nicht eindeutig."
                      f"{weiter('Ordner nicht')}")
    if vorhanden:
        # Wiederholung: nichts doppelt anlegen, aber nur ein Ordner mit Orca-Eintrag zaehlt.
        ordner, zweig = vorhanden[0].pfad, vorhanden[0].zweig
        if eintrag_finden(eintraege("Ordner stand schon", ordner), ordner) is None:
            raise Abbruch(f"Ticket #{nr}: Ordner {ordner} steht ohne Orca-Eintrag."
                          f"{weiter('Ordner stand schon, ohne Orca-Eintrag')}")
        angelegt = False
    else:
        if eltern is None:
            eltern = eltern_selektor(naht, sitzung)
        try:
            repo = naht.repo_id()
        except Abbruch as exc:                    # Einwand 4: die Meldung nennt das angelegte Ticket.
            raise Abbruch(f"{exc}{weiter('Ordner nicht')}") from exc
        # (2) Flags aus dem Plan; bewusst ohne --agent/--prompt/--activate: Ordner ja, Sitzung noch nicht.
        try:
            antwort = naht.orca("worktree", "create", "--name", nr, "--repo", "id:" + repo, "--branch", zweig,
                                "--base-branch", "origin/main", "--issue", nr, "--setup", "skip",
                                "--parent-worktree", eltern)
        except Abbruch as exc:
            # Einwand 2: der create-Fehler liegt ausserhalb des try/hinweis-Pfads; ohne diese Meldung
            # bliebe bei `--titel` ein blosses `orca: ...` ohne Ticket-Nummer stehen. Orca kann den
            # Ordner trotz Fehler angelegt haben - das wird nicht behauptet.
            raise Abbruch(f"{exc}{weiter('Ordner unklar (Orca-Fehler) — prüfen')}") from exc
        pfad = (antwort.get("worktree", antwort) if isinstance(antwort, dict) else {}).get("path")
        if not pfad:
            treffer = [e for e in eintraege("Ordner angelegt") if e.get("branch") == "refs/heads/" + zweig]
            if len(treffer) != 1:
                raise Abbruch(f"Ordner angelegt, Pfad nicht lesbar aus Orca; Sitzung nicht gestartet."
                              f"{weiter('Ordner angelegt')}")
            pfad = treffer[0]["path"]
        ordner, angelegt = Path(pfad), True
    erwartet = naht.basis() / nr
    if norm(ordner) != norm(erwartet):
        print(f"WARNUNG M5: Ordner liegt nicht unter {erwartet.parent}/{nr}: {ordner}", file=sys.stderr)
    text, warnungen = sitzung_starten(
        naht, sitzung=sitzung, nr=nr, titel=titel, ordner=ordner, zweig=zweig,
        issue=issue, projekt=projekt, rolle=rolle, rolle_angegeben=args.rolle is not None,
        werkzeug=werkzeug, modell=modell, eltern=eltern, angelegt=angelegt,
        wiederholung=f"Wiederholen: {befehl}", **({"worker": True} if worker else {}))
    if warnungen:
        if worker:
            stand, letzte = text.rsplit("\n", 1)
            text = stand + " · WARNUNG: " + "; ".join(warnungen) + "\n" + letzte
        else:
            text += " · WARNUNG: " + "; ".join(warnungen)
    return text


def neustart_wahl_argumente(wahl):
    """`--agent`/`--model` fuer den empfohlenen Befehl. `--agent` steht immer da, auch bei
    `claude`: ohne die Angabe startete `auf` still `claude`. Ist kein Werkzeug bestimmt, steht
    der auszufuellende Platzhalter `<Werkzeug>`."""
    werkzeug = wahl["werkzeug"] if wahl["werkzeug"] is not None else "<Werkzeug>"
    modell = f" --model {wahl['modell']}" if wahl["modell"] is not None else ""
    return f" --agent {werkzeug}{modell}"


def neustart_handgriff(nr, wahl):
    """Der Handgriff vor einem Launch; nicht fuer einen unklaren Start."""
    return (f"Handgriff: Chat der Sitzung ticket-{nr} in Orca schließen, danach "
            f"`python scripts/orca_ticket.py auf {nr}{neustart_wahl_argumente(wahl)}`")


def neustart_unklar_handgriff(nr, wahl):
    """Erst den unklaren Launch klaeren, nie unbesehen erneut starten."""
    return ("Handgriff: in Orca pruefen, ob ein neuer Chat im Ordner "
            f"ticket-{nr} laeuft; erst wenn keiner laeuft, "
            f"`python scripts/orca_ticket.py neustart {nr}{neustart_wahl_argumente(wahl)}` erneut")


def alt_chats_lesen(ordner):
    """Nur die vereinbarte Zeile ist Herkunftsbeleg; ein Titel ist kein Beleg."""
    text = (Path(ordner) / "Auftrag.md").read_text(encoding="utf-8")
    return set(ALT_CHAT_ZEILE.findall(text))


def alt_chat_setzen(ordner, sid, *, entfernen=False):
    """Genau die eigene Zeile ergaenzen/entfernen, alle anderen Auftragszeilen erhalten.
    Schreibweg wie `starter_setzen`: keine Nebendatei im Ticket-Ordner (`ende` wertete sie als
    unbekannte ignorierte Datei)."""
    datei = Path(ordner) / "Auftrag.md"
    text = datei.read_text(encoding="utf-8")
    zeile = f"Alt-Chat: orca_session_id:{sid}"
    rest = "".join(z for z in text.splitlines(keepends=True) if z.rstrip("\r\n") != zeile)
    if not entfernen:
        if rest and not rest.endswith("\n"):
            rest += "\n"
        rest += zeile + "\n"
    datei.write_text(rest, encoding="utf-8")


def neustart_eintraege(naht, plan, *, eigener_arbeitet=False):
    """Ein frischer Snapshot: nur eingetragene done-Chats und geschlossene Eintraege ausnehmen.
    Eine eingetragene Id, die Orca nicht mehr listet (Tab geschlossen), gehoert nicht zur
    Ausnahme-Menge und sperrt nichts; verschwindet sie erst waehrend des Laufs, bricht der
    Vergleich mit `bekannte_ids` ab."""
    eintraege = naht.sitzungen_im(plan["ordner"])
    markiert = alt_chats_lesen(plan["ordner"])
    if markiert != plan["alt_chats"]:
        raise Abbruch("Alt-Chat-Zeilen haben sich seit der Vorbereitung geaendert")
    gelistet = {a.get("orcaSessionId") for a in eintraege if isinstance(a, dict)}
    neustart_done_pruefen(eintraege, markiert & gelistet)
    kandidaten, geschlossen, ids = [], [], set()
    for a in eintraege:
        if not isinstance(a, dict):
            raise Abbruch("Sitzungs-Eintrag unlesbar")
        sid = a.get("orcaSessionId")
        if not isinstance(sid, str) or not sid.strip() or sid in ids:
            raise Abbruch("Sitzungs-Id fehlt oder ist mehrdeutig")
        ids.add(sid)
        if not plan["starter_host"] or a.get("hostId") != plan["starter_host"]:
            raise Abbruch(f"Sitzung {sid} auf fremder oder unklarer hostId")
        if a.get("state") != "done" and not (eigener_arbeitet and sid == plan["starter"]
                                                and a.get("state") in ERREICHBARE_ZUSTAENDE):
            raise Abbruch(f"Sitzung {sid} laeuft noch (state: {a.get('state')}); erst Zug beenden")
        if sid in markiert:
            if a.get("kind") != "chat":
                raise Abbruch(f"Alt-Chat {sid} ist kein Chat")
            continue
        if not naht.sitzung_offen(sid):
            geschlossen.append(sid)
        elif a.get("kind") == "chat":
            kandidaten.append(a)
        else:
            raise Abbruch(f"Terminal-Sitzung {sid} ist erreichbar; Tab schließen")
    if "bekannte_ids" in plan and ids != plan["bekannte_ids"]:
        raise Abbruch("weitere oder verschwundene Sitzung im Zielordner seit der Vorbereitung")
    plan["bekannte_ids"] = ids
    return kandidaten, geschlossen


def neustart_frisch(naht, plan, *, markiert=False):
    """Unmittelbar vor Umbenennen bzw. Launch erneut Zustand und Identitaet pruefen."""
    kandidaten, _ = neustart_eintraege(naht, plan)
    if markiert:
        if kandidaten:
            raise Abbruch("weiterer erreichbarer Chat im Zielordner")
    elif (len(kandidaten) != 1 or kandidaten[0]["orcaSessionId"] != plan["alt_sitzung"]
          or kandidaten[0].get("title") != plan["alt_titel"]):
        raise Abbruch("alter Chat direkt vor dem Umbenennen nicht unveraendert bestaetigt")


def neustart_plan(naht, nr, sitzung, agent=None, model=None, *, selbst=False, eigener_arbeitet=False):
    """E7.11h 5a/5b lesend: genau ein erreichbarer done-Chat - oder, wenn es keinen gibt, allein
    eingetragene Alt-Chats mit frischem done (Fortsetzung ohne Umbenennen); keine Prozess-Annahmen.
    Start-Werkzeug/-Modell kommen aus dem Feld `agent` des alten Chats bzw. `--agent`/`--model`
    (Befund #1123); fehlerhafte Wahl bricht vor jeder Wirkung ab."""
    plan = {"nr": str(nr), "startbar": False, "fehler": [], "starter": sitzung,
            "h7": None, "ignorieren": set(), "alt_chats": set(),
            "wahl": {"werkzeug": agent, "modell": model}, "selbst": selbst}
    ziele = [z for z in worktrees(naht) if z.nr == str(nr)]
    if len(ziele) != 1:
        plan["fehler"].append(f"{len(ziele)} Ticket-Worktrees zu #{nr} (erwartet: 1)")
        return plan
    ordner, zweig = ziele[0].pfad, ziele[0].zweig
    plan.update(ordner=ordner, zweig=zweig)
    try:
        plan["alt_chats"] = alt_chats_lesen(ordner)
        plan["auftrag_lesbar"] = True
    except OSError as exc:
        plan["auftrag_lesbar"] = False
        plan["fehler"].append(f"Auftrag.md nicht lesbar ({exc})")
    try:
        plan["h7"], plan["h7_herkunft"] = naht.halte_stellung(nr, "h7")
    except (Abbruch, OrcaAusfall) as exc:
        plan["h7"] = None
        plan["fehler"].append(f"Tafel h7 nicht lesbar ({exc})")
    if not sitzung:
        plan["fehler"].append(f"{SESSION_VAR} fehlt: Starter-Sitzung nicht bestimmbar "
                              "(Schutz vor dem Neustart der eigenen Sitzung)")
    orca_eintraege(naht, "Orca-Worktree-Liste unvollstaendig; Neustart nicht pruefbar",
                   lokaler_pfad=ordner)
    alle = start_agenten(naht, naht.orca("agent", "list"),
                         "Sitzungsliste unvollstaendig; Neustart nicht pruefbar", ordner=ordner)
    starter = [a for a in alle if isinstance(a, dict) and a.get("orcaSessionId") == sitzung]
    starter_eintrag = starter[0] if len(starter) == 1 else None
    plan["starter_host"] = starter_eintrag.get("hostId") if starter_eintrag else None
    if starter_eintrag is None:
        plan["fehler"].append("Starter-Sitzung fehlt oder ist mehrdeutig in Orca-Liste")
    if not isinstance(plan["starter_host"], str) or not plan["starter_host"].strip():
        plan["fehler"].append("Starter-Sitzung ohne lesbare hostId")
    try:
        kandidaten, geschlossen = neustart_eintraege(naht, plan, eigener_arbeitet=eigener_arbeitet)
        plan["geschlossen"] = geschlossen
        vermerkt = plan["alt_chats"] & plan["bekannte_ids"]
        if not kandidaten and vermerkt:
            # Zweiter Lauf nach unklarem oder erfolglosem Start: neben geschlossenen Eintraegen
            # nur eingetragene Alt-Chats mit frischem done - frisch starten, nichts umbenennen.
            plan["ignorieren"] = vermerkt
        elif len(kandidaten) != 1:
            raise Abbruch(f"{len(kandidaten)} erreichbare Chat-Sitzungen im Ordner (erwartet: 1)")
        else:
            ziel = kandidaten[0]
            alt = ziel["orcaSessionId"]
            if alt == sitzung and not selbst:
                raise Abbruch("die Chat-Sitzung ist die Starter-Sitzung selbst")
            if selbst and alt != sitzung:
                raise Abbruch("--selbst: eigener Chat ist nicht der eine erreichbare Chat")
            titel = ziel.get("title")
            if not isinstance(titel, str) or not titel.strip():
                raise Abbruch(f"Chat {alt} ohne lesbaren alten Titel; Rueckbenennen nicht moeglich")
            plan.update(alt_sitzung=alt, alt_titel=titel, alt_eintrag=ziel)
            plan["ignorieren"] = vermerkt | {alt}
        if selbst and plan.get("alt_sitzung") != sitzung:
            raise Abbruch("--selbst: eigene Sitzung fehlt als unvermerkter Chat")
    except Abbruch as exc:
        plan["fehler"].append(str(exc))
    # E7.11h (Befund #1123): Start-Werkzeug aus dem Feld `agent` des alten Chats (bei der
    # Fortsetzung aller vermerkten Alt-Chats, einheitlich); `--agent` ueberschreibt. Lesend vor jeder
    # Wirkung; ein Fehlbefund bricht den echten Lauf vor dem Umbenennen ab.
    if plan["ignorieren"]:
        try:
            plan.update(neustart_werkzeug(naht, plan, alle, agent, model))
        except Abbruch as exc:
            plan["fehler"].append(str(exc))
    try:
        plan["issue"] = naht.ticket_holen(str(nr), None, None, None, None)
        plan["projekt"] = naht.projekt(plan["issue"])
        if plan["projekt"] is not None:
            werkstueck_starten(naht, plan["projekt"], Ziel(ordner, zweig), pruefen=True)
            plan["werkstueck_ungeprueft"] = (
                "Werkstueck: Bestand lesend geprueft; Anlage, Repo-Anmeldung, Sicht und "
                "Einhaengen nicht geprueft (schreibend)")
    except Abbruch as exc:
        plan["fehler"].append(f"Ticket #{nr} nicht lesbar ({exc})")
    plan["startbar"] = not plan["fehler"]
    return plan


def neustart_bericht(plan):
    """Lesbare Fassung des Trockenlaufs: derselbe Befund, den der echte Lauf als Vorbedingung nutzt."""
    zeilen = [f"Trockenlauf neustart #{plan['nr']}: benennt und startet nichts; nichts wird beendet"]
    if "ordner" in plan:
        zeilen.append(f"Ordner · Zweig: {plan['ordner']} · {plan['zweig']}")
    if plan.get("h7") is not None:
        zeilen.append(f"Tafel h7: {plan['h7']} ({plan.get('h7_herkunft')})")
    if "auftrag_lesbar" in plan:
        zeilen.append(f"Start-Vorbereitung: Auftrag.md lesbar: {'ja' if plan['auftrag_lesbar'] else 'nein'}"
                      " · Worktree- und Sitzungslisten gelesen; Schreib-Vorbereitung nicht ausgefuehrt")
    if "alt_sitzung" in plan:
        zeilen.append(f"ruhender Chat: {plan['alt_sitzung']} · alter Titel: {plan['alt_titel']!r}")
    if "werkzeug" in plan:
        # E7.11h (Befund #1123): --pruefen nennt das gewaehlte Werkzeug/Modell und dessen Quelle.
        zeile = f"Start-Werkzeug: {plan['werkzeug']} · Quelle: {plan['werkzeug_quelle']}"
        if plan.get("modell") is not None:
            zeile += f" · Modell: {plan['modell']}"
        zeilen.append(zeile)
    if plan["alt_chats"]:
        zeilen.append("eingetragene Alt-Chats: " + ", ".join(sorted(plan["alt_chats"])))
    if "werkstueck_ungeprueft" in plan:
        zeilen.append(plan["werkstueck_ungeprueft"])
    if plan["h7"] == "an":
        zeilen.append("Echter Lauf: verweigert sich bei Tafel h7 = an (Halt wie bisher; "
                      "Hans waehlt `/compact` oder neuen Chat)")
    elif plan["startbar"] and "werkstueck_ungeprueft" in plan:
        zeilen.append("Echter Lauf: Startfaehigkeit nicht vollstaendig geprueft; "
                      "kein Neustart zugesichert")
    elif plan["startbar"] and "alt_sitzung" in plan:
        zeilen.append("Echter Lauf: wuerde den einen Chat umbenennen, als Alt-Chat eintragen "
                      "und im selben Ordner neu starten; alter Tab bleibt")
    elif plan["startbar"]:
        zeilen.append("Echter Lauf: wuerde ohne erneutes Umbenennen im selben Ordner neu starten "
                      "(nur eingetragene Alt-Chats ruhen); alte Tabs bleiben")
    else:
        zeilen.append("Echter Lauf: wuerde vor jeder Aenderung abbrechen: " + "; ".join(plan["fehler"]))
        zeilen.append(neustart_handgriff(plan["nr"], plan["wahl"]))
    return "\n".join(zeilen)


def selbst_pfad(ordner, nr):
    from wurzeln import runtime_pfad
    return runtime_pfad(ordner, str(nr), "neustart_selbst.json")


@contextmanager
def selbst_sperre(pfad):
    """Eine kurze, nicht blockierende OS-Sperre fuer Lesen/Entscheiden/Schreiben.

    Ein Byte (msvcrt.locking-Vertrag), keine Wartefrist; Tod gibt den Griff frei.
    Nie einen Orca-Aufruf unter dieser Sperre ausfuehren.
    """
    try:
        import msvcrt
    except ImportError:
        # Nur die gemeinsame Sperre ist portabel: der bestehende Starter-Weg
        # bleibt nutzbar; der Selbst-Prozessstart bleibt ausschliesslich WMI.
        import fcntl
        msvcrt = None
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with pfad.with_name("neustart.lock").open("a+b") as f:
        if f.tell() == 0:
            f.write(b"\0")
            f.flush()
        f.seek(0)
        try:
            if msvcrt is not None:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Abbruch("Merker gesperrt, spaeter wiederholen") from exc
        try:
            yield
        finally:
            f.seek(0)
            if msvcrt is not None:
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def selbst_lesen(pfad):
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        if (not isinstance(daten, dict)
                or daten.get("zustand") not in SELBST_AKTIV | SELBST_ENDE | SELBST_GESPERRT
                or not isinstance(daten.get("zeichen"), str)
                or not isinstance(daten.get("eigner"), dict)):
            raise ValueError("Merker-Schema unlesbar")
        return daten
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        return {"zustand": "unklar", "grund": f"Merker nicht lesbar: {exc}",
                "zeichen": "unlesbar", "eigner": {}, "handgriff": selbst_handgriff()}


def selbst_handgriff():
    return ("Start unklar: in Orca pruefen, kein zweiter Start; Sitzungsliste in Orca und "
            "Prozessliste pruefen, danach --selbst --abbrechen --geprueft")


def selbst_snapshot(pfad):
    # Ohne Merker gibt es nichts zu lesen; lesende Aufrufe legen keinen Ordner an.
    if not pfad.exists():
        return None
    with selbst_sperre(pfad):
        return selbst_lesen(pfad)


def selbst_schreiben(pfad, daten):
    """Nur unter selbst_sperre. Log eine Zeile je Wechsel, nie je Abfrage."""
    daten["zeit"] = datetime.now(UTC).isoformat()
    pfad.write_text(json.dumps(daten, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with pfad.with_suffix(".log").open("a", encoding="utf-8") as log:
        text = json.dumps({k: daten[k] for k in ("grund", "handgriff", "meldefehler") if k in daten},
                          ensure_ascii=False)
        log.write(f"{daten['zeit']} {daten['zustand']}: {text}\n")


def selbst_frei(naht, daten):
    if daten is None or daten["zustand"] in SELBST_ENDE:
        return True
    return (daten["zustand"] in ("anmeldung", "wartet")
            and naht.prozess_lebt(daten["eigner"]) is False)


def selbst_blocktext(daten):
    if daten["zustand"] in SELBST_GESPERRT:
        return daten.get("handgriff") or selbst_handgriff()
    if daten["zustand"] in ("anmeldung", "wartet"):
        return (f"Nachfolge ist schon angemeldet, Prozess {daten['eigner'].get('pid')}; "
                "Kind startet seine Nachfolge selbst; nichts tun")
    return "Neustart laeuft schon; " + selbst_handgriff()


def selbst_erledigt(daten):
    return bool(daten and daten["zustand"] == "erledigt" and daten.get("art") == "selbst")


def selbst_doppelstart(daten, plan, trotzdem):
    return (selbst_erledigt(daten) and not trotzdem
            and plan.get("alt_sitzung") == daten.get("neue_sitzung"))


def selbst_starter_frei(naht, daten, plan=None, trotzdem=False):
    if not selbst_frei(naht, daten):
        return False
    if selbst_erledigt(daten) and not trotzdem:
        # Ohne Orca-Befund ist der Selbststart belegt, seine Ablösung aber nicht.
        return bool(plan and plan["startbar"] and not selbst_doppelstart(daten, plan, trotzdem))
    return True


def selbst_reservieren(naht, pfad, zustand):
    eigner = naht.kennung()
    with selbst_sperre(pfad):
        vorher = selbst_lesen(pfad)
        if (vorher and vorher["zustand"] in ("startet", "starter")
                and naht.prozess_lebt(vorher["eigner"]) is False):
            vorher.update(zustand="unklar", handgriff=selbst_handgriff())
            selbst_schreiben(pfad, vorher)
        if not selbst_frei(naht, vorher):
            raise Abbruch(selbst_blocktext(vorher))
        daten = {"zustand": zustand, "zeichen": uuid.uuid4().hex, "eigner": eigner,
                 "art": "starter" if zustand == "starter" else "selbst"}
        selbst_schreiben(pfad, daten)
    return daten, vorher


def selbst_wechsel(pfad, zeichen, von, zustand, **werte):
    with selbst_sperre(pfad):
        daten = selbst_lesen(pfad)
        if daten is None or daten["zeichen"] != zeichen or daten["zustand"] not in von:
            return None
        daten.update(werte, zustand=zustand)
        selbst_schreiben(pfad, daten)
        return daten


def selbst_bericht(naht, pfad, *, freigabe=True):
    daten = selbst_snapshot(pfad)
    zeilen = [f"Nachfolge-Merker: {pfad}"]
    if daten is None:
        zeilen.append("Nachfolge: kein Merker")
    else:
        lebt = naht.prozess_lebt(daten["eigner"])
        zustand = daten["zustand"]
        if zustand in ("startet", "starter") and lebt is False:
            zustand = "unklar (Eigner tot)"
        zeilen += [f"Nachfolge: {zustand}",
                   (f"Eigner: PID {daten['eigner'].get('pid')}, Startzeit "
                    f"{daten['eigner'].get('startzeit')}, lebt: {lebt}")]
        for feld in ("erster_herzschlag", "grund", "handgriff", "meldefehler", "neue_sitzung"):
            if feld in daten:
                zeilen.append(f"{feld}: {daten[feld]}")
        zeilen.append(f"Log: {pfad.with_suffix('.log')}")
    if freigabe:
        zeilen.append("Starter-Weg frei: " + ("ja" if selbst_starter_frei(naht, daten) else "nein"))
    return "\n".join(zeilen)


def neustart(naht, args):
    """`neustart` (E7.11h): markieren und frisch starten, niemals einen Prozess beenden."""
    sitzung = os.environ.get(SESSION_VAR, "").strip()
    if args.selbst_lauf:
        return selbst_warten(naht, Path(args.selbst_lauf), args.zeichen)
    ziele = [z for z in worktrees(naht) if z.nr == str(args.nr)]
    if len(ziele) != 1:
        raise Abbruch(f"{len(ziele)} Ticket-Worktrees zu #{args.nr} (erwartet: 1)")
    pfad = selbst_pfad(ziele[0].pfad, args.nr)
    if args.pruefen:
        # Lokal zuerst: der Befund bleibt auch bei einem Orca-Ausfall sichtbar.
        print(selbst_bericht(naht, pfad, freigabe=False), flush=True)
    if args.selbst and not args.pruefen:
        if args.abbrechen:
            return selbst_abbrechen(naht, pfad, args.geprueft)
        return selbst_anmelden(naht, args, pfad, sitzung)
    if not args.pruefen:
        if not sitzung:
            raise Abbruch(f"{SESSION_VAR} fehlt: der Neustart laeuft nur aus einer Orca-Mini-Sitzung; "
                          "nichts geaendert")
        if naht.rolle(Path.cwd()) not in ("chef", "mini"):
            raise Abbruch("nur Chef oder Mini")
    if args.pruefen:
        plan = None
        try:
            plan = neustart_plan(naht, args.nr, sitzung, agent=args.agent, model=args.model,
                                 selbst=args.selbst, eigener_arbeitet=args.selbst)
        finally:
            daten = selbst_snapshot(pfad)
            frei = selbst_starter_frei(naht, daten, plan, args.trotzdem)
            print("Starter-Weg frei: " + ("ja" if frei else "nein"), flush=True)
        print(neustart_bericht(plan))
        if selbst_doppelstart(daten, plan, args.trotzdem):
            zeit = daten.get("selbststart_zeit", daten["zeit"])
            print(f"Nachfolge ist schon gestartet (Selbststart {zeit}), Starter-Weg nicht noetig; "
                  "nur mit --trotzdem")
        return 0 if plan["h7"] != "an" and plan["startbar"] and frei else 1
    daten, vorher = selbst_reservieren(naht, pfad, "starter")
    plan = None
    doppelstart, grund, abgearbeitet = False, "", False
    try:
        plan = neustart_plan(naht, args.nr, sitzung, agent=args.agent, model=args.model)
        if selbst_doppelstart(vorher, plan, args.trotzdem):
            doppelstart = True
            zeit = vorher.get("selbststart_zeit", vorher["zeit"])
            raise Abbruch(f"Nachfolge ist schon gestartet (Selbststart {zeit}), "
                          "Starter-Weg nicht noetig; nur mit --trotzdem")
        ergebnis = neustart_starter_ausfuehren(naht, args, plan)
        abgearbeitet = True
        return ergebnis
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        grund = str(exc)
        abgearbeitet = True
        raise
    finally:
        # `starter` reserviert NUR den laufenden Legacy-Aufruf. Dessen behandelter
        # Ausgang behaelt den bisherigen Handgriff-/Wiederholungsweg (E7.12i Test l).
        # Nicht mit dem streng gesperrten unklaren SELBST-Start vermischen!
        # Stirbt/unterbricht der Aufrufer dagegen ohne behandelten Ausgang, bleibt
        # `starter` stehen: der naechste Aufruf macht ihn nach Todesnachweis unklar.
        zustand = "zurueckgezogen"
        if plan and plan.get("neue_sitzung"):
            zustand = "erledigt"
        if doppelstart or (abgearbeitet and selbst_erledigt(vorher)
                           and not (plan and (plan.get("neue_sitzung") or plan.get("start_unklar")))):
            # Ein behandelter Abbruch ohne neuen/unklaren Launch verbraucht den
            # Selbststart-Nachweis nicht (auch nicht bei working, h7 oder Lesefehlern).
            with selbst_sperre(pfad):
                aktuell = selbst_lesen(pfad)
                if aktuell and aktuell["zeichen"] == daten["zeichen"]:
                    selbst_schreiben(pfad, vorher)
        elif abgearbeitet:
            selbst_wechsel(pfad, daten["zeichen"], {"starter"}, zustand,
                           neue_sitzung=plan.get("neue_sitzung") if plan else None,
                           grund=grund or "Starter-Lauf abgeschlossen; bisheriger Handgriff gilt")


def neustart_starter_ausfuehren(naht, args, plan):
    if plan["h7"] == "an":
        raise Abbruch("Tafel h7 steht auf an: neustart verweigert sich; bei an haelt die Sitzung an "
                      "und Hans waehlt `/compact` oder neuen Chat. "
                      f"{neustart_handgriff(args.nr, plan['wahl'])}")
    if not plan["startbar"]:
        raise Abbruch("Neustart nicht moeglich: " + "; ".join(plan["fehler"])
                      + f". {neustart_handgriff(args.nr, plan['wahl'])}")
    return neustart_ausfuehren(naht, plan, args)


def selbst_h7(naht, nr):
    try:
        st, _ = naht.halte_stellung(nr, "h7")
    except Abbruch:
        st = "an"
    if st not in ("semi", "aus"):
        raise Abbruch("Tafel h7 steht auf an (oder ist nicht lesbar): --selbst verweigert sich; "
                      "Halt, Hans waehlt `/compact` oder neuen Chat")


def selbst_anmelden(naht, args, pfad, sitzung):
    """Teil A: zuerst reservieren, dann nur lesen; erst der Warte-Prozess benennt um."""
    daten, vorher = selbst_reservieren(naht, pfad, "anmeldung")
    zeichen = daten["zeichen"]
    try:
        selbst_h7(naht, args.nr)
        if not naht.windows():
            raise Abbruch("--selbst braucht den Windows-Start ueber WMI")
        rolle = naht.rolle(Path.cwd())
        if rolle not in ("ticket", "mini", "chef"):
            raise Abbruch("--selbst: eigene Rolle aus Auftrag.md nicht lesbar")
        ordner = pfad.parents[2]
        wurzel = naht.git("rev-parse", "--show-toplevel", cwd=Path.cwd()).stdout.strip()
        if norm(Path.cwd()) != norm(ordner) or norm(wurzel) != norm(ordner):
            raise Abbruch("--selbst nur im eigenen Ticket-Ordner (Git-Wurzel gleich Ticket-Ordner)")
        text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
        starter = re.findall(r"^Starter: orca_session_id:([^\s]+)$", text, re.MULTILINE)
        if len(starter) != 1:
            raise Abbruch("--selbst braucht genau eine Zeile Starter: orca_session_id:<id> in Auftrag.md")
        plan = neustart_plan(naht, args.nr, sitzung, agent=args.agent, model=args.model,
                             selbst=True, eigener_arbeitet=True)
        if not plan["startbar"]:
            raise Abbruch("--selbst: " + "; ".join(plan["fehler"]))
        selbst_h7(naht, args.nr)
        daten = selbst_wechsel(pfad, zeichen, {"anmeldung"}, "anmeldung", nr=str(args.nr),
                               ordner=str(ordner), alt=sitzung, starter=starter[0], rolle=rolle,
                               agent=args.agent, model=args.model, orca_pfad=naht.orca_pfad())
        if daten is None:
            raise Abbruch("Anmeldung zurueckgezogen; kein Warte-Prozess gestartet")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit):
        with selbst_sperre(pfad):
            aktuell = selbst_lesen(pfad)
            if aktuell and aktuell["zeichen"] == zeichen and aktuell["zustand"] == "anmeldung":
                if selbst_erledigt(vorher):
                    # Eine gescheiterte Vorpruefung verbraucht den Nachweis der
                    # schon gestarteten Nachfolge nicht (wie beim Starter-Weg).
                    selbst_schreiben(pfad, vorher)
                else:
                    # Eigene, nie versionierte Wegwerf-Datei; keine fremde Anmeldung entfernen.
                    pfad.unlink()
        raise
    argv = [sys.executable, str(ROOT / "scripts" / "orca_ticket.py"), "neustart", str(args.nr),
            "--selbst-lauf", str(pfad), "--zeichen", zeichen]
    try:
        pid = naht.abgekoppelt_starten(argv, ordner)
    except (Abbruch, OSError, subprocess.TimeoutExpired) as exc:
        unklar = isinstance(exc, (SelbstStartUnklar, subprocess.TimeoutExpired))
        selbst_melden(naht, pfad, zeichen, "unklar" if unklar else "fehler", str(exc),
                      handgriff=selbst_handgriff() if unklar else "")
        raise Abbruch(str(exc)) from exc
    # Kein Deckel: erster Herzschlag oder nachgewiesener Tod, nie ein Dateialter.
    warte_eigner = None
    while True:
        try:
            aktuell = selbst_snapshot(pfad)
        except Abbruch:
            naht.pause()
            continue
        if aktuell is None or aktuell["zeichen"] != zeichen:
            raise Abbruch("Anmeldung zurueckgezogen")
        if aktuell["zustand"] not in ("anmeldung", "wartet", "startet", "erledigt"):
            raise Abbruch(f"Nachfolge {aktuell['zustand']}: {aktuell.get('grund', '')}")
        if aktuell.get("erster_herzschlag"):
            werkzeug = f"Werkzeug {plan['werkzeug']} (Quelle: {plan['werkzeug_quelle']})"
            if plan.get("werkzeug_abweichung"):
                werkzeug += f" statt {plan['alt_agent']} aus dem alten Chat"
            return (f"Nachfolge angemeldet: Warte-Prozess {aktuell['eigner']['pid']}, "
                    f"Zustand {aktuell['zustand']}, Merker {pfad}, Log {pfad.with_suffix('.log')}; "
                    f"{werkzeug}, Modell {plan.get('modell')} aus --model/Startvorgabe "
                    "(Modell des alten Chats nicht lesbar, Abweichung hingenommen); "
                    "beende jetzt Deinen Zug (ZWISCHENSTAND:), nichts weiter tun")
        # WMI kann die Nummer melden, bevor der Prozess seine Kennung ablegt.
        if warte_eigner is None:
            try:
                warte_eigner = naht.kennung(pid)
            except Abbruch:
                warte_eigner = {"pid": pid, "startzeit": None}
        if naht.prozess_lebt(warte_eigner) is False:
            selbst_melden(naht, pfad, zeichen, "fehler", "Warte-Prozess vor erstem Herzschlag gestorben")
            raise Abbruch("Warte-Prozess vor erstem Herzschlag gestorben")
        naht.pause()


def selbst_abbrechen(naht, pfad, geprueft):
    with selbst_sperre(pfad):
        daten = selbst_lesen(pfad)
        if daten is None:
            return "Keine Nachfolge angemeldet"
        zustand = daten["zustand"]
        lebt = naht.prozess_lebt(daten["eigner"])
        if zustand in ("startet", "starter"):
            if lebt is not False:
                raise Abbruch("Neustart laeuft schon: ab startet nicht abbrechbar; " + selbst_handgriff())
            daten.update(zustand="unklar", handgriff=selbst_handgriff())
            selbst_schreiben(pfad, daten)
            zustand = "unklar"
        if zustand in SELBST_GESPERRT and not geprueft:
            raise Abbruch(selbst_blocktext(daten))
        daten.update(zustand="zurueckgezogen", grund="Anmeldung ausdruecklich zurueckgezogen")
        selbst_schreiben(pfad, daten)
    # Erst Zustand zurueckziehen (ein verspaetetes Kind darf nichts starten), dann
    # den identischen Prozess beenden, auch wenn gerade seine Orca-Abfrage haengt.
    # Bei anmeldung gehoert eigner dem Aufrufer, NICHT dem Warte-Prozess.
    # Zurueckziehen genuegt: ein spaet gestartetes WMI-Kind darf nicht uebernehmen.
    if zustand == "wartet":
        naht.prozess_beenden(daten["eigner"])
    return "Nachfolge zurueckgezogen; Starter-Weg frei"


def selbst_melden(naht, pfad, zeichen, zustand, grund, *, handgriff="", orca_erreichbar=True):
    daten = selbst_wechsel(pfad, zeichen, SELBST_AKTIV, zustand, grund=grund, handgriff=handgriff)
    if daten is None:
        return
    if zustand in ("chat_geschlossen", "zurueckgezogen"):
        return
    text = f"Neustart ticket-{daten['nr']} nicht ausgefuehrt: {grund} {handgriff}"
    fehler = []
    # Ein Versuch je Meldeweg (Plan Punkt 7), Fehler bleiben lokal sichtbar.
    try:
        naht.gh("issue", "comment", daten["nr"], "--body", text)
    except (Abbruch, OSError, ValueError, SystemExit) as exc:
        fehler.append(f"Ticket-Kommentar gescheitert: {exc}")
    if orca_erreichbar:
        ziel = daten["starter"] if zustand == "fehler" else daten["alt"]
        try:
            naht.orca("orchestration", "send", "--to", "orca_session_id:" + ziel,
                      "--subject", f"Neustart ticket-{daten['nr']} nicht ausgefuehrt", "--body", text)
        except (Abbruch, OSError, ValueError, SystemExit) as exc:
            fehler.append(f"Orca-Nachricht gescheitert: {exc}")
    if fehler:
        selbst_wechsel(pfad, zeichen, {zustand}, zustand, meldefehler="; ".join(fehler))


def selbst_warten(naht, pfad, zeichen):
    """Teil B: nur Lebenszeichen. Nach sechs stabilen done-Lesungen genau ein Start."""
    eigner = naht.kennung()
    while True:
        try:
            daten = selbst_wechsel(pfad, zeichen, {"anmeldung"}, "wartet", eigner=eigner,
                                   erster_herzschlag=datetime.now(UTC).isoformat())
            break
        except Abbruch:
            naht.pause()
    if daten is None:
        return 0
    # M53: im WMI-Kind fehlt orca im PATH. Nur dieser aufgeloeste Pfad,
    # keine Abhaengigkeit von ORCA_*/CLAUDE* oder dem Benutzer-PATH des Kindes.
    naht.orca_befehl = (daten["orca_pfad"],)
    ruhig, vorher, ausfaelle = 0, None, 0
    while True:
        try:
            aktuell = selbst_snapshot(pfad)
        except Abbruch:
            naht.pause()
            continue
        if (aktuell is None or aktuell["zeichen"] != zeichen or aktuell["zustand"] != "wartet"
                or aktuell["eigner"] != eigner):
            return 0
        try:
            # Zwei lesende Orca-Aufrufe je Durchgang: Liste plus Offen-Pruefung.
            # M52 mass nur die Liste (Median 0,74 s); die dortige Viertel-Last
            # gilt daher nicht fuer diesen Ablauf. Pause bleibt 2 s NACH beiden.
            eintraege = naht.sitzungen_im(daten["ordner"])
            eigene = [a for a in eintraege if isinstance(a, dict) and a.get("orcaSessionId") == daten["alt"]]
            if not eigene or not naht.sitzung_offen(daten["alt"]):
                selbst_melden(naht, pfad, zeichen, "chat_geschlossen", "Alter Chat geschlossen")
                return 0
            if len(eigene) != 1:
                raise Abbruch("Eigene Sitzung mehrdeutig")
            ausfaelle = 0
            eintrag = eigene[0]
        except OrcaAusfall as exc:
            ausfaelle += 1
            ruhig, vorher = 0, None
            if ausfaelle > SELBST_WIEDERHOLUNGEN:
                selbst_melden(naht, pfad, zeichen, "fehler", f"Orca nicht erreichbar: {exc}",
                              orca_erreichbar=False)
                return 1
            naht.pause()
            continue
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            selbst_melden(naht, pfad, zeichen, "fehler", str(exc))
            return 1
        update = eintrag.get("updatedAt")
        # Orca liefert `updatedAt` als Zahl (gemessen 2026-12-09: 1796785780966, 42 von 52
        # Lesungen done); Text oder Zahl (kein bool) gilt als Zeitstempel, leer/None/bool nicht.
        gueltig = (bool(update) if isinstance(update, str)
                   else isinstance(update, int) and not isinstance(update, bool))
        if eintrag.get("state") == "done" and gueltig:
            ruhig = ruhig + 1 if update == vorher else 1
            vorher = update
        else:
            ruhig, vorher = 0, None
        if ruhig < SELBST_DONE_LESUNGEN:
            naht.pause()
            continue
        try:
            selbst_h7(naht, daten["nr"])
        except Abbruch as exc:
            selbst_melden(naht, pfad, zeichen, "abgebrochen", str(exc))
            return 1
        try:
            uebergang = selbst_wechsel(pfad, zeichen, {"wartet"}, "startet")
        except Abbruch:
            # OS-Sperre belegt: naechster Durchgang, niemals ein Start ohne Reservierung.
            naht.pause()
            continue
        if uebergang is None:
            return 0
        plan = None
        try:
            plan = neustart_plan(naht, daten["nr"], daten["alt"], agent=daten["agent"],
                                 model=daten["model"], selbst=True)
            if plan["h7"] not in ("semi", "aus"):
                selbst_melden(naht, pfad, zeichen, "abgebrochen", "Tafel h7 nicht mehr semi/aus")
                return 1
            if not plan["startbar"]:
                raise Abbruch("; ".join(plan["fehler"]))
            args = SimpleNamespace(rolle=daten["rolle"])
            ergebnis = neustart_ausfuehren(naht, plan, args)
            fertig = selbst_wechsel(pfad, zeichen, {"startet"}, "erledigt", neue_sitzung=plan["neue_sitzung"],
                                    selbststart_zeit=datetime.now(UTC).isoformat(), grund=ergebnis)
            if fertig is None:
                raise SelbstStartUnklar("Neuer Chat gestartet, Abschlussmerker nicht mehr im eigenen Besitz; "
                                       "in Orca pruefen, kein zweiter Start")
            return 0
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            zustand, handgriff = "fehler", ""
            if plan and (plan.get("start_unklar") or plan.get("neue_sitzung")):
                zustand, handgriff = "unklar", selbst_handgriff()
            elif plan and plan.get("ruecknahme_ok") is False:
                zustand, handgriff = "ruecknahme_offen", plan["ruecknahme_text"]
            selbst_melden(naht, pfad, zeichen, zustand, str(exc), handgriff=handgriff)
            return 1


def neustart_ausfuehren(naht, plan, args):
    """Frisch pruefen, kennzeichnen, vorbereiten, frisch pruefen, einmal starten (5a-5d).

    Umbenennen samt `Alt-Chat:`-Zeile ist die erste schreibende Wirkung: scheitert das Umbenennen,
    ist nichts geschrieben. Ohne unvermerkten alten Chat (Fortsetzung) entfaellt dieser Schritt."""
    nr, ordner, alt = plan["nr"], plan["ordner"], plan.get("alt_sitzung")
    if alt is not None:
        try:
            neustart_frisch(naht, plan)
            naht.orca("chat", "rename", "--session", alt,
                      "--name", "alt – nicht benutzen · " + plan["alt_titel"])
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            raise Abbruch(f"Umbenennen nicht erfolgreich: {exc}; nichts gestartet, Auftrag.md und Marke "
                          f"nicht angefasst. Handgriff: alten Chat {alt} von Hand umbenennen oder "
                          f"schließen; alter Titel: {plan['alt_titel']!r}") from exc
    try:
        if alt is not None:
            alt_chat_setzen(ordner, alt)
            plan["alt_chats"].add(alt)
        stand, warnungen, bereit = sitzung_vorbereiten(
            naht, sitzung=plan["starter"], nr=nr, titel=plan["issue"]["title"], ordner=ordner,
            zweig=plan["zweig"], issue=plan["issue"], projekt=plan["projekt"],
            rolle=args.rolle or "ticket", rolle_angegeben=args.rolle is not None and not plan["selbst"],
            werkzeug=plan["werkzeug"], eltern=None, angelegt=False,
            wiederholung=neustart_handgriff(nr, plan["wahl"]), ignorieren=plan["ignorieren"],
            starter_behalten=plan["selbst"])
        if not bereit:
            raise Abbruch(stand)
        neustart_frisch(naht, plan, markiert=True)
        text, warnungen = sitzung_launchen(
            naht, nr=nr, titel=plan["issue"]["title"], ordner=ordner, zweig=plan["zweig"],
            rolle=args.rolle or "ticket", werkzeug=plan["werkzeug"], stand=stand, warnungen=warnungen,
            wiederholung=neustart_unklar_handgriff(nr, plan["wahl"]), neustart_lauf=True,
            modell=plan.get("modell"), start_beleg=plan,
        )
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        if str(exc).startswith("Start-Zustand unklar") or (plan["selbst"] and plan.get("neue_sitzung")):
            plan["start_unklar"] = True
            if plan["selbst"]:
                raise
            return neustart_start_unklar(naht, plan, str(exc))
        rueckweg = "nichts umbenannt" if alt is None else neustart_zurueck(naht, plan)
        raise Abbruch(f"Start vor Launch gescheitert: {exc}; {rueckweg}; nichts gestartet. "
                      f"{neustart_handgriff(nr, plan['wahl'])}") from exc
    if alt is None:
        text = (f"#{nr}: kein erneutes Umbenennen (eingetragene Alt-Chats: "
                f"{', '.join(sorted(plan['ignorieren']))}) · {text} · alte Tabs bleiben, "
                "bitte bei Gelegenheit schließen")
    else:
        text = (f"#{nr}: alter Chat umbenannt (Sitzung {alt}; alter Titel: {plan['alt_titel']!r}) · "
                f"{text} · alter Tab bleibt, bitte bei Gelegenheit schließen")
    if plan.get("werkzeug_abweichung"):
        # E7.11h (Befund #1123): `--agent` weicht vom Werkzeug des alten Chats ab - laut benannt,
        # keine stille Aenderung.
        text += (f" · Start-Werkzeug {plan['werkzeug']} per --agent statt "
                 f"{plan['alt_agent']} aus dem alten Chat")
    if warnungen:
        text += " · WARNUNG: " + "; ".join(warnungen)
    return text


def neustart_zurueck(naht, plan):
    """Ein Versuch je Rueckschritt; auch bei einem Fehler den anderen Schritt ausfuehren."""
    ergebnisse = []
    plan["ruecknahme_titel"] = plan["ruecknahme_zeile"] = False
    alt, titel = plan["alt_sitzung"], plan["alt_titel"]
    try:
        naht.orca("chat", "rename", "--session", alt, "--name", titel)
        ergebnisse.append("alter Titel wiederhergestellt")
        plan["ruecknahme_titel"] = True
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        ergebnisse.append(f"Zurueckbenennen gescheitert ({exc}); Handgriff: "
                          f"orca chat rename --session {alt} --name {json.dumps(titel, ensure_ascii=False)} --json")
    try:
        alt_chat_setzen(plan["ordner"], alt, entfernen=True)
        ergebnisse.append("Alt-Chat-Zeile entfernt")
        plan["ruecknahme_zeile"] = True
    except (OSError, ValueError, TypeError) as exc:
        ergebnisse.append(f"Alt-Chat-Zeile entfernen gescheitert ({exc}); Handgriff: in "
                          f"{Path(plan['ordner']) / 'Auftrag.md'} genau die Zeile "
                          f"Alt-Chat: orca_session_id:{alt} entfernen")
    plan["ruecknahme_ok"] = plan["ruecknahme_titel"] and plan["ruecknahme_zeile"]
    plan["ruecknahme_text"] = "; ".join(ergebnisse)
    return plan["ruecknahme_text"]


def neustart_start_unklar(naht, plan, meldung):
    """Start unklar (E7.11h 7(iv)): erst nach einem neuen Chat in Orca sehen, dann
    melden; nie einen zweiten Chat starten."""
    nr, alt = plan["nr"], plan.get("alt_sitzung")
    if alt is None:
        ids = ", ".join(sorted(plan["ignorieren"]))
        bleibt, tabs = f"eingetragene Alt-Chats bleiben markiert (Sitzungen {ids})", "alte Tabs bleiben"
    else:
        bleibt, tabs = f"alter Chat bleibt markiert (Sitzung {alt})", "alter Tab bleibt"
    try:
        eintraege = naht.sitzungen_im(plan["ordner"])
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        raise Abbruch(f"{bleibt}; Start unklar: {meldung}; "
                      f"Nachpruefung gescheitert ({exc}); kein zweiter Start. "
                      f"{neustart_unklar_handgriff(nr, plan['wahl'])}") from exc
    neu = []
    for eintrag in eintraege:
        if not isinstance(eintrag, dict) or eintrag.get("kind") != "chat":
            continue
        sid = eintrag.get("orcaSessionId")
        if not isinstance(sid, str) or sid in plan["bekannte_ids"]:
            continue
        neu.append(sid)
    if len(neu) == 1:
        return (f"#{nr}: Start unklar: neuer Chat gefunden ({neu[0]}); kein zweiter Start. "
                f"{bleibt}; {tabs}, bitte bei Gelegenheit schließen")
    grund = "neuer Chat nicht gefunden" if not neu else f"{len(neu)} neue Chats gefunden"
    raise Abbruch(f"{bleibt}; Start unklar: {meldung}; {grund}; "
                  f"kein zweiter Start. {neustart_unklar_handgriff(nr, plan['wahl'])}")


def ausgabe_utf8():
    """stdout/stderr auf UTF-8 stellen (`lage` und `auf`): der Leser liest die Ausgabe als UTF-8
    ("Ähnliche", "·", "…"); bei umgeleiteter Ausgabe schriebe Python sonst cp1252 (Befund 8). Ein
    Mechanismus fuer beide Befehle, kein Ersatzweg."""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def main(argv=None, *, naht=None):
    from ticket_sitzung import (
        DRINGLICHKEIT_WERTE,
        MARKE_PROJEKT,
        ROLLEN,
        _projekt_aus_marken,
    )
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="befehl", required=True)
    auf = sub.add_parser("auf", help="Ticket starten: Orca legt Ordner+Zweig an, dann startet die Sitzung")
    auf.add_argument("nr", nargs="?", help="Nummer eines bestehenden Tickets")
    auf.add_argument("--titel", help="Titel eines neu anzulegenden Tickets")
    auf.add_argument("--ziel", help="Ziel-Text des neuen Tickets (nur mit --titel)")
    auf.add_argument("--dringlichkeit", choices=DRINGLICHKEIT_WERTE, help="nur mit --titel")
    auf.add_argument("--projekt", help="Marke projekt:<name> am neuen Ticket: fremdes Projekt-Repo (nur mit --titel)")
    auf.add_argument("--eltern", dest="eltern_ticket", metavar="<nr>",
                     help="neues Ticket als Unter-Ticket an <nr> haengen (nur mit --titel; bei Treffern mit --trotz)")
    auf.add_argument("--eigenstaendig", action="store_true",
                     help="bewusst eigenes Ticket trotz aehnlicher offener Tickets (nur mit --titel)")
    auf.add_argument("--trotz", metavar="<nr>[,<nr>...]",
                     help="alle gezeigten Treffer-Tickets nennen, die uebergangen werden (nur mit "
                          "--eltern/--eigenstaendig)")
    auf.add_argument("--rolle", choices=ROLLEN, help="Rolle des Ordners (Vorgabe: ticket; Chef startet mini)")
    auf.add_argument("--rechner", help="Orca-Umgebung fuer den Worker (z.B. razer)")
    auf.add_argument("--starter", help="Fern-Starter orca_session_id:<id>, nur mit --ohne-start")
    auf.add_argument("--ohne-start", action="store_true", help="Nur Fern-Anlage, kein Sitzungsstart")
    auf.add_argument("--agent", default="claude",
                     help="Werkzeug der Sitzung (Vorgabe: claude); die erlaubten Werte liest der Lauf "
                          "aus `orca agent installed` - kein unbekannter oder nicht installierter Wert")
    auf.add_argument("--model", default=None,
                     help=f"Modell der Sitzung (Vorgabe: bei --agent opencode {OPENCODE_VORGABE_MODELL}, "
                          "sonst keines); erlaubt sind nur Modelle mit Freigabe `routing` der "
                          "Modellkarte fuer dieses Werkzeug")
    ende = sub.add_parser("ende", help="Ticket schliessen und Orca-Ordner raeumen")
    auswahl = ende.add_mutually_exclusive_group(required=True)
    auswahl.add_argument("--ticket", type=int)
    auswahl.add_argument("--alle-pruefen", action="store_true")
    ende.add_argument("--rechner", help="Orca-Umgebung des zu schliessenden Tickets (z.B. razer)")
    ende.add_argument("--hans-wort", help="Hans' Wortlaut oder Verweis auf sein Sammel-Wort")
    ende.add_argument("--sammel-wort", help="raeumt nur bereits geschlossene, gelandete, saubere Listeneintraege; "
                      "aus mit unbekannten Dateien bleibt ohne Einzelwort stehen")
    ende.add_argument("--tickets", help="freigegebene Nummern aus der Vorschau, kommagetrennt")
    ende.add_argument("--pruefen", action="store_true", help="nur lesen, kein fetch; lokaler origin/main-Stand")
    sub.add_parser("lage", help="je offenem Ticket eine Zeile: Nummer, Orca-Sitzungszustand, Meldungs-Marke "
                                "(Exit 0 vollstaendig, 1 Abbruch, 3 unvollstaendig: Fremd-Host nicht erreichbar)")
    neustart_parser = sub.add_parser(
        "neustart", help="ruhenden Chat markieren und im selben Ordner frisch starten (E7.11h)")
    neustart_parser.add_argument("nr", help="Ticket-Nummer")
    neustart_parser.add_argument("--rolle", choices=ROLLEN,
                                 help="Rolle des Ordners (Vorgabe: ticket; wie bei auf)")
    neustart_parser.add_argument("--agent", default=None,
                                 help="Werkzeug der neuen Sitzung (Vorgabe: das Feld `agent` des "
                                      "alten Chats); die erlaubten Werte liest der Lauf aus "
                                      "`orca agent installed` - kein unbekannter oder nicht "
                                      "installierter Wert")
    neustart_parser.add_argument("--model", default=None,
                                 help=f"Modell der Sitzung (Vorgabe: bei Werkzeug opencode "
                                      f"{OPENCODE_VORGABE_MODELL}, sonst keines; wie bei auf); "
                                      "erlaubt sind nur Modelle mit Freigabe `routing` der "
                                      "Modellkarte fuer dieses Werkzeug")
    neustart_parser.add_argument("--pruefen", action="store_true",
                                 help="nur lesen: zeigt die Schritte 5a bis 5c, beendet und startet nichts")
    neustart_parser.add_argument("--selbst", action="store_true", help="eigene Nachfolge bei h7 semi/aus anmelden")
    neustart_parser.add_argument("--abbrechen", action="store_true", help="nur mit --selbst: Anmeldung zurueckziehen")
    neustart_parser.add_argument("--geprueft", action="store_true", help="unklaren Start nach Handpruefung quittieren")
    neustart_parser.add_argument("--trotzdem", action="store_true", help="Nachfolge ausdruecklich erneut starten")
    neustart_parser.add_argument("--selbst-lauf", help=argparse.SUPPRESS)
    neustart_parser.add_argument("--zeichen", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.befehl == "lage":
        # Wie `ticket_sitzung.py lage`: der Mini liest die Ausgabe als UTF-8 ("·"; ein Orca-Grund kann
        # Zeichen ausserhalb cp1252 tragen).
        ausgabe_utf8()
        try:
            zeilen, warnungen = lage(Naht() if naht is None else naht)
            if warnungen:
                zeilen = ([("UNVOLLSTAENDIG: mindestens ein Host nicht erreichbar (Exit "
                            f"{EXIT_LAGE_UNVOLLSTAENDIG}), siehe WARNUNG")] + zeilen
                          + ["UNVOLLSTAENDIG: Tickets ohne lokalen Ordner sind unbekannt, nicht ohne Ordner"])
            print("\n".join(zeilen))
            for w in warnungen:
                print(w, file=sys.stderr)
            return EXIT_LAGE_UNVOLLSTAENDIG if warnungen else 0
        except OrcaAusfall as exc:
            print("Orca nicht erreichbar: " + str(exc), file=sys.stderr)
            return 1
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            print("ABBRUCH: " + (str(exc.code) if isinstance(exc, SystemExit) else str(exc)), file=sys.stderr)
            return 1
    if args.befehl == "neustart":
        if args.selbst and args.rolle is not None:
            parser.error("--rolle entfaellt bei --selbst; Rolle kommt aus Auftrag.md")
        if args.abbrechen and (not args.selbst or args.pruefen):
            parser.error("--abbrechen nur mit --selbst, nicht mit --pruefen")
        if args.geprueft and not args.abbrechen:
            parser.error("--geprueft nur mit --selbst --abbrechen")
        if bool(args.selbst_lauf) != bool(args.zeichen):
            parser.error("interner Warte-Lauf braucht Merker und Anmelde-Zeichen")
        if not args.nr.isdigit() or int(args.nr) <= 0:
            parser.error("neustart: Ticket-Nummer muss eine positive Zahl sein")
        try:
            ergebnis = neustart(Naht() if naht is None else naht, args)
            if isinstance(ergebnis, str):
                print(ergebnis)
                return 0
            return ergebnis
        except OrcaAusfall as exc:
            print("Orca nicht erreichbar: " + str(exc), file=sys.stderr)
            return 1
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            print("ABBRUCH: " + (str(exc.code) if isinstance(exc, SystemExit) else str(exc)), file=sys.stderr)
            return 1
    if args.befehl == "auf":
        # Befund 8: auch `auf` schreibt "Ähnliche", "·" und "…" - bei umgeleiteter Ausgabe sonst cp1252.
        ausgabe_utf8()
        if (args.starter is not None) != args.ohne_start:
            parser.error("--starter und --ohne-start nur zusammen")
        if args.starter is not None and re.fullmatch(r"orca_session_id:[A-Za-z0-9_-]+", args.starter) is None:
            parser.error("--starter braucht orca_session_id:<id>")
        if args.rechner is not None and not args.rechner.strip():
            parser.error("--rechner braucht eine nicht-leere Orca-Umgebung")
        if args.rechner is not None and (args.starter is not None or args.ohne_start):
            parser.error("--rechner nicht mit --starter/--ohne-start")
        if args.rechner is not None and (not args.nr or args.titel is not None
                                         or args.agent != "claude" or args.model is not None):
            parser.error("--rechner braucht eine Ticket-Nummer und startet einen Claude-Worker ohne --model")
        # SYS-TICKET-DOPPEL-01: alle Argument-Regeln vor jedem Aufruf (Exit 2).
        if (args.eltern_ticket or args.eigenstaendig or args.trotz) and not args.titel:
            parser.error("auf: --eltern, --eigenstaendig und --trotz gehoeren nur zu --titel")
        if args.eltern_ticket and args.eigenstaendig:
            parser.error("auf: --eltern und --eigenstaendig schliessen sich aus")
        if args.trotz and not (args.eltern_ticket or args.eigenstaendig):
            parser.error("auf: --trotz nur mit --eltern oder --eigenstaendig")
        if (args.eltern_ticket is not None
                and re.fullmatch(r"[1-9][0-9]*", args.eltern_ticket) is None):
            parser.error("auf: --eltern braucht eine positive Ticket-Nummer")
        if (args.trotz is not None
                and re.fullmatch(r"[1-9][0-9]*(,[1-9][0-9]*)*", args.trotz) is None):
            parser.error("auf: --trotz braucht positive Nummern im Format nr,nr,...")
        if bool(args.nr) == bool(args.titel):
            parser.error("auf: genau eins von <nr> (Ticket finden) oder --titel (Ticket anlegen) angeben")
        if (args.ziel or args.dringlichkeit) and not args.titel:
            parser.error("auf: --ziel/--dringlichkeit gehoeren nur zu --titel")
        if args.projekt is not None:
            if not args.titel:
                parser.error("auf: --projekt gehoert nur zu --titel")
            try:
                _projekt_aus_marken([MARKE_PROJEKT + args.projekt], "neu")
            except ValueError as exc:
                parser.error(str(exc))
        if args.nr and not args.nr.isdigit():
            parser.error("auf: Ticket-Nummer muss eine Zahl sein")
        try:
            print(starten(Naht() if naht is None else naht, args))
            return 0
        except EntscheidungFehlt as exc:
            print("ABBRUCH: " + str(exc), file=sys.stderr)
            return EXIT_ENTSCHEIDUNG
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            print("ABBRUCH: " + (str(exc.code) if isinstance(exc, SystemExit) else str(exc)), file=sys.stderr)
            return 1
    if args.rechner is not None:
        if not args.rechner.strip():
            parser.error("--rechner braucht eine nicht-leere Orca-Umgebung")
        if args.ticket is None:
            parser.error("ende --rechner nur mit --ticket")
    if args.ticket is not None and args.ticket <= 0:
        parser.error("--ticket muss positiv sein")
    if args.sammel_wort is not None and not args.alle_pruefen:
        parser.error("--sammel-wort nur mit --alle-pruefen")
    if args.sammel_wort is not None and args.tickets is None:
        parser.error("--sammel-wort verlangt --tickets aus der vorher gezeigten Vorschau")
    if args.tickets is not None:
        if not args.alle_pruefen or args.sammel_wort is None:
            parser.error("--tickets nur mit --alle-pruefen --sammel-wort")
        if re.fullmatch(r"[1-9][0-9]*(,[1-9][0-9]*)*", args.tickets) is None:
            parser.error("--tickets braucht positive Nummern im Format nr,nr,...")
    if args.alle_pruefen and (args.pruefen or args.hans_wort is not None):
        parser.error("--alle-pruefen nicht mit --pruefen/--hans-wort kombinieren")
    for wert in (args.hans_wort, args.sammel_wort):
        if wert is not None and not wert.strip():
            parser.error("Hans' Wort darf nicht leer sein")
    if args.pruefen and args.sammel_wort:
        parser.error("--pruefen veraendert nichts")
    try:
        n = Naht() if naht is None else naht
        if n.rolle(Path.cwd()) not in ("chef", "mini"):
            raise Abbruch("nur Chef oder Mini")
        if args.rechner is not None:
            print(fern_beenden(n, args))
            return 0
        ziele = worktrees(n)
        wort = args.sammel_wort if args.alle_pruefen else args.hans_wort
        lesend = args.pruefen or (args.alle_pruefen and not wort)
        if args.tickets is not None:
            nummern = list(dict.fromkeys(args.tickets.split(",")))
            ziele = [z for z in ziele if z.nr in nummern]
            for nr in nummern:
                anzahl = sum(z.nr == nr for z in ziele)
                if anzahl > 1:
                    raise Abbruch(f"Ticket #{nr}: {anzahl} passende Worktrees; Ziel nicht eindeutig")
                if anzahl == 0:
                    print(f"#{nr}: kein registrierter Ticket-Worktree; uebersprungen")
        if not args.alle_pruefen:
            ziele = [z for z in ziele if z.nr == str(args.ticket)]
            if not ziele:
                print(nachzug_ohne_worktree(n, str(args.ticket), wort, lesend))
                return 0
            if len(ziele) != 1:
                raise Abbruch(f"Ticket #{args.ticket}: {len(ziele)} passende Worktrees; Ziel nicht eindeutig")
        # Befund Chef #867 (2026-11-26): der Zielordner kann der Pfad sein, an dem Orca das Repo
        # angemeldet hat - die Repo-Wurzeln werden einmal je Lauf gelesen und je Ziel geprueft.
        repo_wurzeln = orca_repo_wurzeln(n)
        raeumbare = []
        raeumbar_offen = []
        # Einwand 5: Nummerierung ueber die tatsaechlich geprueften Ordner; der Hauptordner ist nie
        # ein Raeum-Ziel und zaehlt nicht mit.
        pruef_ziele = [z for z in ziele if z.zweig != "main"]
        for i, ziel in enumerate(pruef_ziele, 1):
            # Lebenszeichen statt Stoppuhr: je Ordner dauert die Pruefung Sekunden (zwei gh-Aufrufe,
            # kalte Plattenlesung); bei vielen Ordnern sieht der Aufrufer so, dass der Lauf lebt.
            # Auch der wirkende Sammel-Lauf bekommt dieselben Lebenszeichen (Einwand 5).
            beginn = time.monotonic() if args.alle_pruefen else None
            if args.alle_pruefen:
                print(f"[{i}/{len(pruef_ziele)}] pruefe {ziel.pfad} ...", file=sys.stderr, flush=True)
            if norm(ziel.pfad) == norm(Path.cwd()) or norm(Path.cwd()).startswith(norm(ziel.pfad) + os.sep):
                if not lesend and not args.alle_pruefen:
                    raise Abbruch("eigener Ordner als Ziel; nichts geaendert")
                if args.alle_pruefen:
                    print(f"    eigener Ordner, bleibt stehen ({time.monotonic() - beginn:.1f} s)",
                          file=sys.stderr, flush=True)
                print(f"{ziel.pfad}: eigener Ordner, bleibt stehen")
                continue
            b = pruefen(n, ziel, wort, lesend=True if args.alle_pruefen else lesend,
                        sammel=args.alle_pruefen, repo_wurzeln=repo_wurzeln)
            if args.alle_pruefen:
                print(f"    {b.urteil} ({time.monotonic() - beginn:.1f} s)", file=sys.stderr, flush=True)
            if args.alle_pruefen and not lesend and b.urteil == "orca-repo-wurzel":
                print(f"#{ziel.nr}: übersprungen: Ordner ist in Orca als Repo-Wurzel angemeldet "
                      f"({repo_wurzeln[norm(ziel.pfad)]}); Handgriff: erst in Orca die "
                      "Repo-Anmeldung umstellen, dann ende wiederholen")
                continue
            if args.alle_pruefen and lesend and b.urteil == "raeumbar":
                raeumbare.append(ziel.nr)
            if args.alle_pruefen and b.urteil == "raeumbar-offen":
                raeumbar_offen.append(ziel.nr)
            if args.alle_pruefen and not lesend and b.zustand == "OPEN":
                print(offen_uebersprungen(ziel.nr))
                continue
            if lesend or b.urteil not in ("raeumbar", UNBEKANNT_BLEIBT):
                if lesend and b.zustand == "OPEN":
                    _, tor = praxis_freigabe(n, ziel.nr, lesend=True)
                    print(tor)
                print(f"{ziel.pfad}: {b.urteil} · Ticket {b.zustand} · {len(b.ignoriert)} ignorierte Dateien"
                      + (" · Arbeit in main, Ticket offen" if b.urteil == "raeumbar-offen" else "")
                      + (f"\n{b.unsauber.rstrip()}" if b.unsauber else "")
                      + (f"\n{liste(b)}" if b.ignoriert else ""))
                if not args.alle_pruefen and not lesend:
                    return 1
                continue
            if args.alle_pruefen:
                # Nach Sammel-Vorschau alles frisch pruefen (fetch + Status), kein alter Befund als Go.
                b = pruefen(n, ziel, wort, lesend=False, sammel=True, repo_wurzeln=repo_wurzeln)
                if b.zustand == "OPEN":
                    print(offen_uebersprungen(ziel.nr))
                    continue
                if b.urteil not in ("raeumbar", UNBEKANNT_BLEIBT):
                    print(f"{ziel.pfad}: {b.urteil}; bleibt stehen")
                    continue
            try:
                print(beenden(n, b, wort, sammel=args.alle_pruefen))
            except KindArbeitet as exc:
                # Vorgabe (b): im Sammel-Lauf nur dieses Ticket ueberspringen; Einzel-Lauf bleibt
                # ein Abbruch (Exit 1), jeder andere Fehler faellt in den Fang um die ganze
                # Schleife (Exit 1, fail-closed).
                if not args.alle_pruefen:
                    raise
                print(f"#{ziel.nr}: übersprungen: {exc.kern}")
                continue
        if args.alle_pruefen and lesend:
            print(f"Zusammenfassung: raeumbar {len(raeumbare)} · raeumbar-offen {len(raeumbar_offen)}")
            if raeumbare:
                print("--tickets " + ",".join(dict.fromkeys(raeumbare)))
            else:
                print("Keine Tickets zur Raeumung; keine --tickets-Zeile")
        return 0
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        hinweis = (ausgelassen_hinweis(exc)
                   if args.rechner is None and getattr(exc, "omitted_hosts", False) else "")
        print("ABBRUCH: " + str(exc) + hinweis, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
