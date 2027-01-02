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
Fremd-Host (z. B. razer) nicht erreichbar oder nennt Orca fuer ihn keinen Selektor (am mini: die
beiden anderen Rechner), kommt die Liste laut unvollstaendig: Tickets ohne lokalen Ordner =
`unbekannt (Host ... nicht erreichbar/nicht eingesehen ...)`, Kopf-/Fusszeile UNVOLLSTAENDIG,
WARNUNG auf stderr und Exit 3 (nie 0, damit niemand die Liste als vollstaendig liest).

`ruhen` (#4649): Ticket bleibt offen; nach belegtem Stand (Stand-Notiz am Ticket, Zweig auf origin)
nimmt es die Marke `laeuft` ab und raeumt Ordner, lokalen Zweig und Orca-Eintrag; `auf` holt danach den
gesicherten Zweig `origin/ticket/<nr>-*` in einen neuen Ordner zurueck. Nur auf Hans' Wort (`--hans-wort`).
`ende --verworfen` (#6092) sichert alle Seiten (Papier, Projekt, Code), schliesst erst
nach deren Beleg und raeumt Code zuletzt; derselbe Kern gilt ohne Ordner und mit --rechner.
`ruhen` und `ende --verworfen` schliessen nach der lesenden Vorpruefung eine nach L0-L3
belegt unbenutzte Start-PowerShell selbst (nur nach der Sitzungs-Pruefung). Fehlende Belege
halten sie offen. W3 schliesst nie; ein dort neu lebendes Terminal verhindert das Raeumen.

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
import functools
import importlib.util
import io
import itertools
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sitzung_rolle import ROLLE_MANAGER, ROLLE_PLANER, ROLLEN, ROLLEN_DELEGATOR, rolle_normalisieren
from start_hilfe import verborgen_kwargs
from runner_namen import lade_rechner
import wurzeln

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
# 0.5 s Lesepause: Router-Auftrag #3202 (Lebenszeichen), technische Wahl;
# Konsequenz: hoechstens zwei Terminal-Abfragen je Sekunde, kein Busy-Polling.
FERN_LESEPAUSE_S = 0.5
ORCA_BEFEHL = ("orca",)    # eine Stelle fuer den Programmnamen; der Test setzt sein haengendes Ersatz-Programm
# 100000: Orca 1.4.329 nahm den Wert am 2027-01-02 lokal und fern an;
# Konsequenz: darueber greift weiter der Abbruch bei truncated.
ORCA_LISTEN_GRENZE = 100000


def orca_listen_args(args):
    """Nur Worktree-Listen ohne eigene Grenze vollstaendig anfordern."""
    if args[:2] == ("worktree", "list") and not any(
            a == "--limit" or a.startswith("--limit=") for a in args):
        return (*args, "--limit", str(ORCA_LISTEN_GRENZE))
    return args


UNBEKANNT_BLEIBT = "Ordner bleibt stehen (unbekannte ignorierte Dateien)"
# GL-39 (#4343) N2: Urteil fuer einen halb geleerten, noch registrierten Rest-Ordner eines gelandeten,
# geschlossenen Tickets (nur ` D` und bekannte `??`); `ende` stellt ihn im Wirkpfad wieder her und fuehrt
# dann den bestehenden Loeschweg aus.
REST_URTEIL = "rest-zustand"
# GL-39 (#4343) N6: Rest-Ordner eines gelandeten, geschlossenen Tickets, dessen `.git`-Datei fehlt, obwohl die
# Registrierung im Hauptrepo steht (Fall #4399). `ende` stellt im Wirkpfad nur `<ordner>/.git` her (kein
# `git worktree repair`, kein `prune`) und fuehrt dann den Rest-Weg (REST_URTEIL) aus.
VERKNUEPFUNG_URTEIL = "verknuepfung-fehlt"
# Scharf-Gate fuer `ende` ohne Wort bei geschlossenem Ticket (Tafel an/semi), Ticket #4340 B2.
# Wurzel der Steuer-Aufrufe, solange `wegwerf()` aus der Werkzeug-Kopie laeuft; sonst None = ROOT.
_STEUER_WURZEL = None


def steuer_wurzel():
    return ROOT if _STEUER_WURZEL is None else _STEUER_WURZEL


KERN_PFAD = ROOT / "AGENTS.md"
KERN_WARTET = "raeumbar, wartet auf Kern-Einbau (B1)"
LISTE_BLOCKT = "raeumbar, Raeum-Liste fehlt/unlesbar oder O1 nicht auf raeumen"
RAEUM_LISTE_PFAD = ROOT / "scripts" / "raeum_orte.json"
# 4125 · Vorgabe B3 / Sammel-Ticket · hoechstens ein Sammel-Kommentar je Lauf.
WEGWERF_KOMMENTAR_TICKET = "4125"
# 5000 · Vorgabe B3, gh-Vorfilter · ab dieser Trefferzahl laut abbrechen statt abschneiden.
WEGWERF_VORFILTER_LIMIT = 5000
# #4649 E13 L3, BAUPLAN_ruhen.md: 31 Messwerte bis 4.0 s, Obergrenze x 2.5;
# spaetere Ausgabe bedeutet benutzt, das Fenster bleibt offen.
SHELL_FRISCH_S = 10
# E13 L3: Setzung fuer Rundung/Uhrversatz (kein negativer Messwert);
# fruehere Ausgabe und Sekunden statt Millisekunden gelten als lebend.
SHELL_FRUEH_S = -1


def kern_raeum_orte_eingebaut(pfad=None) -> bool:
    """True genau dann, wenn die Kern-Zeile `- (2) nicht rückholbarer Wirkung` die Regel
    `regel_raeum_orte` nennt (B1, Kern-Draft MEMO_SYS-ENTRUEMPELN-01_dauerweg-d-kern-draft.md,
    Wortlaut neu Zeile 17). Vorher raeumt `ende` ohne Wort bei an/semi nichts (nur Trockenlauf).
    Fail-closed: Datei fehlt/unlesbar oder Zeile fehlt -> False."""
    try:
        text = Path(KERN_PFAD if pfad is None else pfad).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    for zeile in text.splitlines():
        if zeile.lstrip().startswith("- (2) nicht rückholbarer Wirkung"):
            return "regel_raeum_orte" in zeile
    return False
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


class Abbruch(RuntimeError):
    """Lauter Fehler, vor Wirkung ohne Aenderung, danach mit Zwischenstand.

    `code` (#4033, E1): maschinenlesbarer Grund; `main()` druckt ihn bei `neustart --selbst`
    als letzte Zeile `NACHFOLGE-GRUND: <code>`. Vorgabe `sonstig`."""

    def __init__(self, *args, code="sonstig"):
        super().__init__(*args)
        self.code = code


class TreffersucheAusfall(Abbruch):
    """Nur eine Luecke der offenen Titel-Liste; die Anlage meldet sie und laeuft weiter."""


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

    def __init__(self, nr, pfade, rolle=None):
        self.pfade = ", ".join(str(p) for p in pfade)
        self.rolle = rolle
        aufgabe = f"Aufgabe {rolle}: " if rolle else ""
        super().__init__(f"Mehrere Werkstuecke zu #{nr} ({aufgabe}{self.pfade}); nichts geraeumt")


class OrcaAusfall(Abbruch):
    """Orca antwortet nicht; `lage` nennt den Grund statt einer leeren Liste (E7.11e)."""

    def __init__(self, *args, code="orca-ausfall"):
        super().__init__(*args, code=code)


class SelbstStartUnklar(Abbruch):
    """Ein WMI-Auftrag kann schon ausgefuehrt sein; keine automatische Wiederholung."""


class RuheAbgebrochen(Abbruch):
    """#4649 E12: der Delegator hat das Warten von `ruhen` mit Strg+C beendet (Marke bereits zurueck)."""


class LesungUnvollstaendig(Abbruch):
    """stderr einer Beleg-Lesung meldet eine Warnung oder einen Fehler (E3/I10): kein Beleg."""


class PfadUnlesbar(Abbruch):
    """Ein Ticket-Pfad ist nicht lesbar; betrifft nur dieses Ticket (Sammel-Lauf listet es)."""


# E3 (I10): Muster der unvollstaendigen Lesung. Quelle M1/M2 (BAUPLAN_SYS-FIXDIENST-01,
# "warning: could not open directory ...: Filename too long"); weitere Wortlaute sind Git-
# Meldungen derselben Stelle, ungemessen. Konsequenz: jeder unbekannte Wortlaut wird ueber
# die zusaetzliche `warning:`/`error:`-Regel fail-closed erfasst; Ausnahmen: heute leer.
LESUNG_UNVOLLSTAENDIG_MUSTER = ("warning: could not open directory", "Filename too long",
                                "Permission denied", "unable to access")
LESUNG_AUSNAHMEN: tuple = ()


def lesung_vollstaendig(ergebnis, ort=""):
    """None = Beleg-Lesung vollstaendig; sonst die erste auffaellige stderr-Zeile (E3)."""
    for zeile in (getattr(ergebnis, "stderr", "") or "").splitlines():
        text = zeile.strip()
        if not text:
            continue
        if any(m in text for m in LESUNG_UNVOLLSTAENDIG_MUSTER):
            return text
        if text.startswith(("warning:", "error:")) and text not in LESUNG_AUSNAHMEN:
            return text
    return None


def langpfad(pfad):
    """Langpfad-Helfer (E1/E2): Windows-Praefix fuer Pfade ueber 260 Zeichen (\"\\?\\" in
    Windows-Schreibweise; Quelle: Windows-API-Grenze MAX_PATH, M1/M2/M4; Konsequenz:
    unabhaengig von `LongPathsEnabled`, kein eigener Laengengrenzwert). UNC-Pfade
    (`\\\\server\\freigabe`) bekommen `\\\\?\\UNC\\server\\freigabe` (Quelle: Windows-Langpfad-/UNC-Regel;
    Konsequenz: Lesung/Loeschung auf Freigaben); bereits praefixierte Pfade bleiben unveraendert.
    POSIX unveraendert."""
    text = os.path.abspath(str(pfad))
    praefix = chr(92) * 2 + "?" + chr(92)
    if os.name != "nt" or text.startswith(praefix):
        return text
    if text.startswith(chr(92) * 2):
        return praefix + "UNC" + text[1:]
    return praefix + text

def _longpaths_umgebung(env):
    """GIT_CONFIG_*-Zusatz fuer `core.longpaths=true`; vorhandenes GIT_CONFIG_COUNT wird
    fortgezaehlt, ein unlesbarer Wert bricht ab (E1, fail-closed)."""
    roh = env.get("GIT_CONFIG_COUNT")
    if roh is None:
        anzahl = 0
    else:
        try:
            anzahl = int(roh)
        except (TypeError, ValueError) as exc:
            raise Abbruch(f"GIT_CONFIG_COUNT={roh!r} unlesbar; nichts ausgefuehrt") from exc
        if anzahl < 0:
            raise Abbruch(f"GIT_CONFIG_COUNT={roh!r} ungueltig; nichts ausgefuehrt")
    return {"GIT_CONFIG_COUNT": str(anzahl + 1),
            f"GIT_CONFIG_KEY_{anzahl}": "core.longpaths",
            f"GIT_CONFIG_VALUE_{anzahl}": "true"}


def _schreibschutz_onexc(func, pfad, exc):
    """Lösch-Fehlerbehandlung fuer schreibgeschuetzte Dateien (M4): nur PermissionError
    bekommt Schreibrecht und einen erneuten Versuch; jeder andere Fehler bleibt Fehler."""
    if isinstance(exc, PermissionError):
        os.chmod(pfad, stat.S_IWRITE)
        func(pfad)
        return
    raise exc


class KindArbeitet(Abbruch):
    """Im Ordner arbeitet wieder eine Sitzung (E7.12f): ein eigener Fall, damit der Sammel-Lauf
    dieses Ticket ueberspringt, statt den ganzen Lauf zu beenden (Plan E7.12f (i), Vorgabe (a)).

    `kern` ist die Zeile ohne den `ergebnis()`-Vorspann (Sitzung, Zustand, ehrlicher Stand);
    der Sammel-Lauf druckt sie als `#<nr>: übersprungen: <kern>` (Vorgabe (b))."""

    def __init__(self, text, *, kern=None, sitzung=None):
        super().__init__(text)
        self.kern = kern or str(text)
        self.sitzung = sitzung      # #4649 E12: die gelesene Sitzung (Vorpruefung), sonst None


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


@contextmanager
def _orts_fehler():
    """Orts-Fehler enden als `Abbruch`, nie als Traceback."""
    try:
        yield
    except wurzeln.WurzelFehler as exc:
        raise Abbruch(str(exc)) from exc


def _ticket_orte(projekt, nr, altes_dach):
    """[alter Ort, ggf. neuer Ort] eines Ticket-Ordners (`wurzeln.ticket_orte`)."""
    with _orts_fehler():
        return [Path(p) for p in wurzeln.ticket_orte(projekt, nr, str(altes_dach)) if p]


def _ticket_orte_papier(nr):
    """Beide Papier-Orte des Tickets (`ticket_sitzung._papier_orte`), ohne Auswahl."""
    from ticket_sitzung import _papier_orte
    with _orts_fehler():
        return _papier_orte(nr)


def _pfad_steht(pfad):
    """`wurzeln.pfad_steht()`: ein nicht lesbarer Pfad ist ein `Abbruch`, nie "fehlt"."""
    with _orts_fehler():
        return wurzeln.pfad_steht(pfad)


def _pfad_belegt_weg(pfad):
    """True nur, wenn der Pfad belegt fehlt: unlesbar ist kein Beleg, weder fuer eine Raeum-Wirkung noch zum
    Ausblenden eines Orca-Eintrags."""
    try:
        return not wurzeln.pfad_steht(pfad)
    except wurzeln.WurzelFehler:
        return False


def zweiter_code_ordner(naht, nr):
    """Abbruch-Text, wenn an beiden Code-Orten ein Ordner der Nummer steht (Git-gefuehrt oder lose), sonst None."""
    from ticket_sitzung import basis
    with _orts_fehler():
        if wurzeln.neues_dach(wurzeln.CODE_ORDNERNAME) is None:      # ohne Ort-Einstellung gibt es keinen zweiten Ort
            return None
        dach = basis(SimpleNamespace(worktrees_dir=None))           # dieselbe Quelle wie `Naht.basis()`
    orte = _ticket_orte(wurzeln.CODE_ORDNERNAME, nr, dach)
    try:
        stehen = [p for p in orte if wurzeln.pfad_steht(p)]
    except wurzeln.WurzelFehler as exc:
        raise PfadUnlesbar(str(exc)) from exc
    if len(stehen) < 2:
        return None
    return (f"Ticket #{nr}: Code-Ordner steht an beiden Orten: {stehen[0]} UND {stehen[1]} - "
            "von Hand klaeren; nichts geaendert")


def soll_ordner(nr, weg, altes_dach):
    """Soll-Ort eines NEU angelegten Code-Ordners: Weg `alt` immer am alten Ort, `ks-bau` nach Schalter."""
    orte = _ticket_orte(wurzeln.CODE_ORDNERNAME, nr, altes_dach)
    if weg == "ks-bau" and len(orte) > 1:
        with _orts_fehler():
            if wurzeln.umzug_aktiv(wurzeln.CODE_ORDNERNAME):
                return orte[1]
    return orte[0]


def ort_falsch(ordner, nr, altes_dach, soll_neu):
    """Liegt `ordner` falsch? Neu angelegt gilt allein `soll_neu`; beim Bestand (`soll_neu` None) jeder
    der beiden Orte, unabhaengig vom Schalter."""
    erlaubt = [soll_neu] if soll_neu is not None else _ticket_orte(wurzeln.CODE_ORDNERNAME, nr, altes_dach)
    return norm(ordner) not in {norm(p) for p in erlaubt}


def orca_repos(naht, selektor=(), zeit=None):
    """Repo-Liste an der Orca-Grenze vollstaendig pruefen, bevor ein Verbraucher sie nutzt."""
    daten = naht.orca("repo", "list", *selektor, **({} if zeit is None else {"zeit": zeit}))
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
        ergebnis = naht.git("rev-parse", "--path-format=absolute", "--git-common-dir",
                            cwd=pfad)
    except Abbruch:
        return None
    # E3/I10 (Audit R7): eine unvollstaendige Lesung ist kein Repo-Beleg; fail-closed wie
    # ein fehlendes Git-Verzeichnis (Aufrufer brechen ab oder verwerfen den Kandidaten).
    if lesung_vollstaendig(ergebnis, f"rev-parse --git-common-dir {pfad}"):
        return None
    return ergebnis.stdout.strip()


def orca_repo_wurzeln(naht):
    """norm-Pfad -> Orca-Repo-Id je Repo aus `orca repo list`; Grundlage des ende-Schutzes."""
    return {norm(r["path"]): r["id"] for r in orca_repos(naht)}


def _terminal_tot(eintrag):
    """#4649 E12 (a): ein von Orca als beendet gefuehrter Terminal-Reiter. Nur die gemessenen Formen
    gelten als tot (siehe `Naht.terminale_im`); alles andere, auch fehlende Felder, bleibt lebend."""
    if eintrag.get("connected") is not False:
        return False
    return eintrag.get("orphaned") is True or (
        eintrag.get("verdict") == "exited" and "ptyId" in eintrag and eintrag["ptyId"] is None)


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

    def prozess(self, argv, cwd, erlaubt=(0,), zeit=None, umgebung=None):
        """`zeit` (Sekunden) gibt nur der Aufrufer vor; dann geht die Ausgabe ueber Dateien statt
        Leitungen: ein Kind-Prozess des Programms haelt sonst die Leitung offen, und `run` kehrt
        trotz abgelaufener Zeit nicht zurueck (`subprocess.TimeoutExpired`).

        E1 (#4614): jeder `git`-Aufruf traegt `core.longpaths=true` ueber die Prozess-Umgebung
        (Quelle: `BAUPLAN_SYS-FIXDIENST-01_ende-langpfad.md`, #4614
        E1/M1/M2, Vorbild `_GIT_LONGPATHS_ENV` in `scripts/papier_umzug.py`; Konsequenz: Git
        liest und loescht Pfade ueber 260 Zeichen, bestehende `GIT_CONFIG_COUNT`-Eintraege
        bleiben erhalten und werden fortgezaehlt; `argv` bleibt unveraendert). `umgebung` ist
        der Zusatz fuer den Wegwerf-Index des Rest-Wegs (E2, I9: nur Temp-Datei)."""
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}
        if argv and argv[0] == "git":
            env.update(_longpaths_umgebung(env))
        if umgebung:
            env.update(umgebung)
        if argv and argv[0] == "git":
            env.update(LC_ALL="C", LANGUAGE="C")
        kw = {"cwd": cwd, "check": False, "stdin": subprocess.DEVNULL,
              "env": env, **verborgen_kwargs()}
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

    def git(self, *args, cwd=None, erlaubt=(0,), zeit=None, umgebung=None):
        """`zeit` gibt nur das Schliessen-Angebot vor (E7.12f (ii)); `ende` ruft ohne.
        Ohne `cwd` gilt die Steuer-Wurzel (`steuer_wurzel()`)."""
        cwd = steuer_wurzel() if cwd is None else cwd
        if zeit is None and umgebung is None:
            return self.prozess(["git", *args], cwd, erlaubt)
        if zeit is None:
            return self.prozess(["git", *args], cwd, erlaubt, umgebung=umgebung)
        if umgebung is None:
            return self.prozess(["git", *args], cwd, erlaubt, zeit=zeit)
        return self.prozess(["git", *args], cwd, erlaubt, zeit=zeit, umgebung=umgebung)

    def bau_repo(self):
        """Ticket-Repo fest an der gh-Naht, unabhaengig vom cwd (B′3 E15)."""
        from welle_merge import TICKET_REPO
        return TICKET_REPO

    def gh(self, *args, zeit=None):
        try:
            if args[0] in ("issue", "label") and "--repo" not in args:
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
        ein Abbruch. `zeit`: Zeitgrenze des Aufrufers (u. a. `wieder` und Fremd-Markenlisten); ueberschritten ist
        das ebenfalls `OrcaAusfall`."""
        args = orca_listen_args(args)
        grenze = {} if zeit is None else {"zeit": zeit}
        try:
            daten = json.loads(self.prozess([*getattr(self, "orca_befehl", ORCA_BEFEHL), *args, "--json"], steuer_wurzel(), **grenze).stdout)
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

    def rolle_veraltet(self, cwd):
        return self.nachzug._veraltet(cwd)

    @staticmethod
    def halter_messen(pfad):
        """GL-39 N1, nur lesend: wer haelt den Ordner? V3 = Prozesse mit cwd/exe/cmdline unter dem Pfad plus
        Nachfahren (`open_files()` je bekannter PID) und der Restart Manager ueber alle noch vorhandenen
        Dateien (ohne `.git`). Jeder Messfehler landet in `fehler` (= "nicht bestimmbar"), nie als
        Entwarnung; eigene Prozesse (`os.getpid()` samt Eltern) werden nicht genannt."""
        pfad = Path(pfad)
        h = HalterBefund()
        eigene = {os.getpid()}
        try:
            import psutil
        except ImportError as exc:
            h.fehler.append(f"psutil nicht ladbar: {exc}")
            psutil = None
        if psutil is not None:
            try:
                eigene.update(p.pid for p in psutil.Process().parents())
            except (psutil.Error, OSError) as exc:
                h.fehler.append(f"eigene Prozess-Eltern nicht lesbar: {exc}")
            prozess_halter(pfad, psutil, eigene, h)
        dateien = halter_dateien(pfad, h.fehler)
        h.dateien = len(dateien)
        if os.name != "nt":
            h.fehler.append("Restart Manager nur unter Windows verfuegbar")
            return h
        # Lebenszeichen statt Stoppuhr: der Restart Manager braucht je nach Dateizahl Sekunden bis Minuten.
        print(f"prüfe Halter in {len(dateien)} Dateien", file=sys.stderr, flush=True)
        try:
            for pid, name in restart_manager_halter(_RmWindows(), dateien):
                if pid is None or (pid not in eigene and pid not in {t[0] for t in h.treffer}):
                    h.treffer.append((pid, name))
        except (HalterFehler, OSError, ValueError, AttributeError) as exc:
            h.fehler.append(f"Restart Manager: {exc}")
        return h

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

    def claude_pfad(self):
        """Modell-Programm des Treue-Abgleichs; anders als orca_pfad nie ein Abbruch. None: der
        Warte-Prozess sucht selbst und meldet sonst "nicht gelaufen"."""
        try:
            from ereignis import ABGLEICH_BIN_ENV
            from weck_weiche import _programm
            return _programm(ABGLEICH_BIN_ENV)[0]
        except Exception:  # Systemgrenze Programmsuche: die Anmeldung haengt nicht daran.
            return None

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
        return (p == "einordnung_waechter_protokoll.jsonl"
                or p in ERZEUGNISSE or self.legacy._weg_ist_wegwerf(p)
                or opencode_module
                or bool(CACHE_KOMPONENTEN.intersection(teile))
                or p.endswith(CACHE_ENDUNGEN))

    def stellung(self, nr, *, planer=False):
        return self.halte_stellung(nr, "abschluss", planer=planer)

    def halte_stellung(self, nr, schluessel, *, planer=False):
        """Stellung einer Halte-Tafel-Zeile; `abschluss` fuer `ende`, `h7` fuer `neustart`
        (E7.11h). Dieselbe Lesung und dieselben Meldungen wie bisher. `planer=True` (#6418 AB-3) liest bei
        `abschluss` auch die Zeile am Planer; ihre nicht sperrenden Warnungen stoppen den Lauf nicht."""
        zusatz, warnungen = {}, []
        if schluessel == "abschluss":
            zusatz = {"planer": True, "warnungen": warnungen} if planer else {"planer": False}
        with self.gebunden():
            st, herkunft, meldungen = self.tafel.stellung(str(nr), schluessel, **zusatz)
        # Erst nach `gebunden()`: darin ist jede stderr-Ausgabe ein Abbruch.
        for warnung in warnungen:
            print(warnung, file=sys.stderr)
        if meldungen:
            raise Abbruch("Halte-Tafel: " + "; ".join(meldungen))
        if st not in ("an", "semi", "aus"):
            raise Abbruch("Halte-Tafel: unbekannte Stellung " + str(st))
        return st, herkunft

    def abnahme_eintrag(self, nr):
        """Eintrag von Ticket `nr` auf den Abnahme-Seiten (nur lesend); None = steht nirgends."""
        import abnahme_seite
        return abnahme_seite.fertig_eintrag(int(nr))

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

    def handgriffe_offen(self, nr, entscheid=None):
        """Lesender Vorab-Plan unter derselben gh-Bindung wie protokoll."""
        try:
            with self.gebunden():
                entscheid = entscheid or self.tafel.entscheid_lesen(standard=True)
                if entscheid.get("abschluss_stellung") == "semi":
                    wert = entscheid.get("protokolle")
                    if not wert or not wert.startswith("weiter:"):
                        raise ValueError("abschluss semi: --protokolle weiter:<Z> erforderlich; nichts geaendert")
                    self.tafel._ziel_pruefen(nr, wert.split(":")[1])
                arten = entscheid.get("_arten", self.tafel.ARTEN_ALLE)
                offen, grund = self.tafel.offene_zeilen(nr, arten)
                if offen is None:
                    raise Abbruch("Handgriffe nicht lesbar: " + str(grund))
                if entscheid.get("_protokolle_aussetzen"):
                    # Unbenannte Protokolle warten; Handgriffe brauchen weiterhin
                    # eine vollstaendige Wahl, auch bei der frischen Wirkung.
                    einzel = entscheid.get("zeilen", {})
                    if einzel:
                        bekannt = self.tafel._quellzeilen(nr, self.tafel.ARTEN_ALLE)
                        for kid in einzel:
                            if kid not in bekannt:
                                raise ValueError(f"Zeile {kid} ist an #{nr} keine Handgriff-/Protokoll-Zeile")
                    offen = [z for z in offen if z["art"] == "handgriff" or z["id"] in einzel]
                if not offen:
                    return entscheid if entscheid.get("protokolle") is not None else None
                self.tafel.entscheide_pruefen(nr, offen, entscheid, arten=arten)
            return entscheid
        except (ValueError, RuntimeError) as exc:
            raise Abbruch(str(exc)) from exc

    def handgriffe_wirken(self, nr, plan):
        try:
            with self.gebunden():
                if plan.get("_protokolle_aussetzen"):
                    protokolle = self.tafel._quellzeilen(nr, ("protokoll",))
                    einzel = plan.get("zeilen", {})
                    griffe = {**plan, "zeilen": {k: v for k, v in einzel.items() if k not in protokolle}}
                    gewaehlt = {**plan, "zeilen": {k: v for k, v in einzel.items() if k in protokolle},
                                 "nur_genannte": True}
                    return (self.tafel.handgriffe_erledigen(nr, griffe, arten=("handgriff",))
                            + self.tafel.handgriffe_erledigen(nr, gewaehlt, arten=("protokoll",)))
                return self.tafel.handgriffe_erledigen(nr, plan, arten=plan.get("_arten", self.tafel.ARTEN_ALLE))
        except (ValueError, RuntimeError, Abbruch) as exc:
            raise Abbruch("Handgriffe teilweise erledigt; erneut versuchen: " + str(exc)) from exc

    def marke(self, nr):
        warnungen = []
        with self.gebunden(warnungen):
            self.legacy._laeuft_marke(nr, False)
        return "; ".join(warnungen)

    def board(self):
        warnungen = []
        try:
            zeilen, luecken = marken_abgleich(self, wirken=True, kurz=True)
            for zeile in zeilen:
                print(zeile)
            warnungen.extend(luecken)
        except (Exception, SystemExit) as exc:
            warnungen.append("WARNUNG: Laeuft-Nachzug nicht gelaufen: " + str(exc))
        with self.gebunden(warnungen):
            self.legacy._board_abgleich()
        return "; ".join(warnungen)

    # --- nur fuer `auf` (E7.10d): duenne Huellen um Legacy-Bibliotheksfunktionen ---

    def treue_abgleich(self, nr, body):
        """KO-4b: (Warnungen, Stand-Zusatz). Liest die Vorfahren selbst; ohne Eltern kein Modell."""
        import ereignis
        from ticket_sitzung import GH_ZEITLIMIT
        return ereignis.treue_abgleich_kind_start(nr, body, zeitlimit=GH_ZEITLIMIT,
                                                  programm=getattr(self, "claude_programm", None))

    def marke_setzen(self, nr):
        from ticket_sitzung import LaeuftNachleseFehler, laeuft_setzen_geprueft
        try:
            if not laeuft_setzen_geprueft(nr, gh=self.gh):
                return "inzwischen geschlossen; laeuft wieder abgenommen"
        except LaeuftNachleseFehler as exc:
            # Das Edit gelang: nur die Nachlesung ist unbekannt, kein falscher Setz-Abbruch.
            print(f"WARNUNG: #{nr}: laeuft gesetzt, Gegenlesung unlesbar: {exc}", file=sys.stderr)
        except (Abbruch, SystemExit, OSError, ValueError, KeyError, TypeError) as exc:
            return str(exc)
        return ""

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
        haupt_pfad = (_STEUER_WURZEL or self.legacy.wurzeln.DEFAULT_MAIN_ROOT) if pfad is None else pfad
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
        return self.legacy.grundkopie_von(projekt)

    def werkstueck_pfad(self, projekt, nr):
        """Ordner `<Ablage>/<projekt>/<nr>` ueber die Naht (Weg-Erkennung: Papier-Ordner, nie am echten Rechner vorbei)."""
        with _orts_fehler():
            return self.legacy._werkstueck_pfad(projekt, nr)

    def papier_soll(self, nr):
        """Runde 3 (gc-s1-v0-1, cr-3): SOLL-Pfad des Papier-Ordners eines `ks-bau`-Tickets, ohne Existenz zu verlangen.
        Regel (Sammel-Nachbesserung 6, cr-4): `KS_PAPIER_ROOT` (absolut, nicht leer) gilt NUR fuer diese Nummer, wenn der Ordner da
        ist und auf `ticket/<nr>-*` steht; ist die Variable gesetzt, gehoert aber nicht nachweislich zur Nummer (Ordner noch nicht
        angelegt, fremder Zweig), gilt die Standard-Ablage `<Ablage>/kalter-stern/<nr>` MIT lauter Hinweiszeile auf stderr, nie still;
        ohne Variable gilt die Standard-Ablage. Suchen, Ruhen und Raeumen: der Umzugs-Schalter wird nicht gelesen
        (`ticket_sitzung.papier_bestand`); nur `auf` legt am Soll-Ort nach Schalter an."""

        def bestand():
            def git_lesen(*args, cwd=None, check=True):
                return self.git(*args, cwd=Path(cwd), erlaubt=(0, 1, 128))
            with _orts_fehler():
                return Path(self.legacy.papier_bestand(nr, git_fn=git_lesen,
                                                       papier_repo=self.grundkopie_pfad(PAPIER_PROJEKT)))

        from ticket_sitzung import PAPIER_PROJEKT
        for name in self.legacy.wurzeln.ENV_PAPIER_ROOT:
            wert = os.environ.get(name, "").strip()
            if wert:
                if not os.path.isabs(wert):
                    raise Abbruch(f"Papier-Ordner zu Ticket #{nr}: {name}={wert!r} ist nicht absolut")
                # Sammel-Nachbesserung 2 (cr-3): die Variable nennt EINEN Ordner, nicht jeden; sie gilt nur fuer das Ticket,
                # dessen Zweig dort nachweislich steht, sonst Standard-Ort (nie ein fremder Ordner).
                if os.path.lexists(wert):
                    try:
                        zweig = self.git("rev-parse", "--abbrev-ref", "HEAD", cwd=Path(wert), erlaubt=(0, 1, 128)).stdout.strip()
                    except (Abbruch, OSError):
                        zweig = ""
                    if re.fullmatch(r"ticket/%s-.+" % re.escape(str(nr)), zweig):
                        return Path(wert)
                # Sammel-Nachbesserung 6 (cr-4): gesetzt, aber nicht nachweislich dieses Tickets (Ordner fehlt, fremder Zweig,
                # unlesbar) - Standard-Ort, aber nie still: eine laute Hinweiszeile nennt Variable, Wert und Ersatz.
                standard = bestand()
                print(f"HINWEIS: {name}={wert} gehoert nicht nachweislich zu Ticket #{nr} (Ordner fehlt oder Zweig ist nicht "
                      f"ticket/{nr}-*); es gilt der Standard-Ort {standard}", file=sys.stderr)
                return standard
        return bestand()

    def papier_vorhanden(self, nr, code_ordner=None):
        """Runde 3 (gc-s1-v0-1): der VORHANDENE Papier-Ordner (Existenz geprueft) oder `None`. Mit vorhandenem Code-Ordner gilt
        der Vertrag `papier_ordner_von()` (falscher Zweig/Repo endet als `Abbruch`, nie still); ohne Code-Ordner gilt der Soll-Pfad."""
        soll = self.papier_soll(nr)
        with _orts_fehler():
            if not wurzeln.pfad_steht(soll):
                return None
            if code_ordner is None or not wurzeln.pfad_steht(code_ordner):
                return soll
        # Sammel-Nachbesserung 7 (gc-r0-s1-v0-1): dieselbe Entscheidung wie `papier_soll()`. Ist `KS_PAPIER_ROOT` gesetzt, hat
        # `papier_soll()` aber den Standard-Ort gewaehlt (Variable gehoert nicht nachweislich zu `<nr>`), darf der Vertrag
        # `papier_ordner_von()` (liest dieselbe Variable) nicht hart abbrechen; der gewaehlte Standard-Ort gilt.
        for name in self.legacy.wurzeln.ENV_PAPIER_ROOT:
            wert = os.environ.get(name, "").strip()
            if wert and norm(wert) != norm(soll):
                return soll
        try:
            return Path(self.legacy.papier_ordner_von(code_ordner))
        except SystemExit as exc:
            raise Abbruch(str(exc.code)) from exc

    def legacy_git(self, *args, cwd=None, check=True):
        """Legacy-`git` auf der Naht: die Bibliothek oeffnet keinen zweiten Prozess-Weg, und ein
        Test ersetzt einen Prozess statt jeder Legacy-Funktion. `check=False` fragt nur nach
        einem Bestand; Legacy deutet den Exit selbst, deshalb darf er hier jeder sein."""
        return self.git(*args, cwd=cwd or steuer_wurzel(), erlaubt=(0,) if check else (0, 1, 128))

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
            with (_orts_fehler(), self.gebunden(), patch.object(self.legacy, "git", self.legacy_git),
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
        with _orts_fehler():
            return self.legacy._werkstuecke(nr)

    def rolle_von(self, nr, pfad):
        """Aufgabe eines Fundes (`papier` oder `werkstueck`); EINE Quelle in `ticket_sitzung.rolle_von_pfad`."""
        with _orts_fehler():
            return self.legacy.rolle_von_pfad(nr, pfad)

    def werkstueck_eintragen(self, ordner, issue, projekt, pfad, *, titel="Werkstück", textblock=None):
        """Nur den Werkstueck-Abschnitt ersetzen, dessen Text bleibt aus der Bibliothek.

        Deren Pfadgeber ist eine Bibliotheksnaht: fuer diesen Aufruf liefert er Orcas
        gemessenen Pfad statt des alten Ablage-Pfads. Keine globale Legacy-Aenderung.
        """
        if textblock is None:
            with self.gebunden(), patch.object(self.legacy, "_werkstueck_pfad", return_value=Path(pfad)):
                block = self.legacy._werkstueck_abschnitt(
                    projekt, issue["number"], f"Ticket #{issue['number']} · {issue['url']}")
        else:
            block = textblock
        datei = Path(ordner) / "Auftrag.md"
        text = datei.read_text(encoding="utf-8")
        # Der Abschnitt endet auch vor den Zeilen am Dateiende (`Starter:`, `Starter-Ticket:`,
        # `Planer:`, `Alt-Chat:`, `Meldeweg:`): steht er zuletzt, bleiben sie beim Ersetzen erhalten.
        muster = r"^## " + re.escape(titel) + r"\n.*?(?=^## |^Starter: |^Starter-Ticket:|^Planer:|^Alt-Chat: |^Meldeweg:|\Z)"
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
        try:
            return self.legacy._auftrag_offen(Path(ordner), nr)
        except SystemExit as exc:
            raise Abbruch(str(exc.code)) from exc

    def starter_setzen(self, datei, sitzung):
        """Einwand 1 (Runde 5): die Starter-Zeile liegt in Schritt (3) zusammen mit Auftrag.md,
        VOR Marke/Board/Launch - der Reihenfolge-Log der Tests liest sie an dieser Naht."""
        starter_setzen(datei, sitzung)

    def starter_ticket_setzen(self, datei, nummer):
        """E7.11k: die Zeile `Starter-Ticket:` direkt nach der Starter-Zeile, in Schritt (3)."""
        starter_ticket_setzen(datei, nummer)

    def sitzungen_im(self, ordner, selektor=(), zeit=None, *, lokaler_beleg=None):
        """Einwand 2: lesende Sitzungs-Pruefung vor jedem Launch. Feldnamen live geprueft
        2026-11-24 (`orca agent list --worktree path:<pfad> --json`): result.agents mit
        orcaSessionId, state, worktreeId; der path:-Selektor filtert auf den Ordner.
        Die Liste fuehrt beendete Sitzungen als `done` weiter - sie ist trotzdem der beste
        Beleg (siehe ERREICHBARE_ZUSTAENDE), hier wird deshalb nichts nach Zustand verworfen.
        `zeit` gibt nur der Hook-Aufrufer des Schliessen-Angebots vor (E7.12f (ii), M47).
        Mit Rechner-Selektor (`lage_eines`) zaehlt die Selbstsicht des gefragten Rechners:
        ist hostScope.hostIds genau ["local"], sind ausgelassene Rechner nur Spiegel-Sicht.
        Ein vorhandenes hostIds mit anderem Wert macht die Liste auch ohne ausgelassene
        Rechner unlesbar. Fehlt hostIds, bleibt sie bei ausgelassenen Rechnern unlesbar;
        ohne Selektor bleibt die lokale Beleg-Pruefung unveraendert. Fuehren zwei Repos den Pfad
        (umgezogenes Projekt), findet die ungefilterte Nachlese die Chats am alten (`_am_alten_eintrag`).

        M1 (#4614): traegt der Aufrufer einen begruendeten lokalen Beleg (`lokaler_beleg`, der
        Loesch-Weg von `ende` reicht `werk_beleg` durch) und kennt Orca den `path:`-Selektor
        nicht (`error.code: selector_not_found`, gemessen 2026-12-21 an
        `Bau_System.fremd/ks-fremd-probe/4859` und `.../4934`: Orca traegt den Werkstück-Eintrag
        nach einem Git-Teil-Abbruch selbst aus), wird OHNE Selektor neu gelesen und auf den
        Ordner gefiltert (Pfadteil von `worktreeId`, gleich oder darunter). Die ungefilterte
        Liste muss vollstaendig sein (`truncated` false, Form wie heute); ausgelassene
        Fremdhosts werden nur mit dem Beleg uebergangen, jeder andere Fehler bleibt Abbruch.
        Ohne Beleg behalten `auf`, `neustart`, Schliessen-Angebot und `fern_*` ihr Verhalten."""
        grenze = {} if zeit is None else {"zeit": zeit}

        def pruefen(daten):
            if selektor:
                scope = daten.get("hostScope") if isinstance(daten, dict) else None
                host_ids = scope.get("hostIds") if isinstance(scope, dict) else None
                if isinstance(scope, dict) and "hostIds" in scope and host_ids != ["local"]:
                    raise Abbruch("orca agent list: hostScope.hostIds ist nicht genau ['local']; "
                                  "Sitzungsliste nicht auf den gefragten Rechner begrenzt")
                return agenten_aus(daten, "kein Launch auf ungepruefter Grundlage",
                                   lokal=host_ids == ["local"])
            if lokaler_beleg is None:
                return start_agenten(self, daten, "kein Launch auf ungepruefter Grundlage", ordner=ordner)
            agenten = agenten_aus(daten, "kein Launch auf ungepruefter Grundlage", lokal=bool(lokaler_beleg))
            # Filter (M1): nur Eintraege im Ordner; nicht lesbare Pfadteile bleiben stehen.
            return [a for a in agenten
                    if im_orca_ordner(worktree_pfad_teil(a.get("worktreeId")) if isinstance(a, dict) else None,
                                      ordner) is not False]

        try:
            daten = self.orca("agent", "list", *selektor, "--worktree", "path:" + str(ordner), **grenze)
        except OrcaAusfall as exc:
            if lokaler_beleg is None or orca_fehler_code(str(exc)) != "selector_not_found":
                raise
            return pruefen(self.orca("agent", "list", **grenze))    # schon ungefiltert
        gelesen = pruefen(daten)
        # Ohne Selektor: steht hier kein Ordner, wuerde nichts geraeumt.
        if not ((selektor or os.path.isdir(ordner)) and _pfad_doppelt(self, ordner, selektor, zeit)):
            return gelesen
        return _am_alten_eintrag(gelesen, pruefen(self.orca("agent", "list", *selektor, **grenze)),
                                 ordner, selektor, "orcaSessionId")

    def terminale_im(self, ordner, *, lokaler_beleg=None):
        """GL-39 E2, nur lesend: lebende Orca-Terminals im Ordner (`orca terminal list --worktree path:<ordner>`;
        Form `result.terminals[]`). Unlesbare Form oder gekuerzte Liste ist ein `Abbruch` (fail-closed).

        Lebend-Regel (#4649 E12 (a)): TOT genau dann, wenn `connected is False` und (`orphaned is True`
        oder (`verdict == "exited"` und `ptyId is None`)); jeder andere Eintrag ist lebend, auch bei
        fehlendem Feld oder unbekanntem `verdict` (fail-closed). Messbeleg: `orca terminal list --json`,
        Orca 1.4.313, 2026-12-18, 52 Eintraege: 43x `connected: false, orphaned: false, verdict: "exited",
        ptyId: null` (beendete Reiter, die Liste fuehrt sie trotz Hilfetext "live" weiter) und 9x
        `connected: true, verdict: "live"`; aeltere Form ohne `verdict`: `connected: true, orphaned: true`
        (Altbeleg aus Ticket #3119 W7 vom 2026-12-02) bleibt lebend.

        M1 (#4614): wie `sitzungen_im` - bei begruendetem lokalem Beleg und
        `error.code: selector_not_found` wird ohne Selektor neu gelesen und auf den Ordner
        gefiltert (`worktreePath` bzw. Pfadteil von `worktreeId`); der Beleg ersetzt auch die
        `lokal_belegt`-Abfrage am hostScope, die bei fehlendem Ordner an `is_dir` scheitert."""
        def pruefen(daten):
            if not isinstance(daten, dict) or not isinstance(daten.get("terminals"), list):
                raise Abbruch("orca terminal list: unerwartete JSON-Form (keine Terminal-Liste)")
            if "truncated" in daten and not isinstance(daten["truncated"], bool):
                raise Abbruch("orca terminal list: truncated ist kein Boolean")
            if daten.get("truncated") is True:
                raise Abbruch("orca terminal list: Liste gekuerzt (truncated)")
            if "hostScope" in daten:
                scope = daten["hostScope"]
                if not isinstance(scope, dict) or not isinstance(scope.get("omittedHostIds", []), list):
                    raise Abbruch("orca terminal list: hostScope.omittedHostIds unlesbar")
                if scope.get("omittedHostIds"):
                    lokal = (lokal_belegt(orca_liste_lokal(self), ordner=ordner)
                             if lokaler_beleg is None else bool(lokaler_beleg))
                    if not lokal:
                        raise Abbruch("orca terminal list: Hosts ausgelassen (hostScope.omittedHostIds nicht leer) "
                                      "und Ordner nicht lokal belegt")
            if not all(isinstance(t, dict) for t in daten["terminals"]):
                raise Abbruch("orca terminal list: Terminal-Liste enthaelt keine Objekte")
            return daten["terminals"]

        try:
            daten = self.orca("terminal", "list", "--worktree", "path:" + str(ordner))
        except OrcaAusfall as exc:
            if lokaler_beleg is None or orca_fehler_code(str(exc)) != "selector_not_found":
                raise
            terminale = pruefen(self.orca("terminal", "list"))      # schon ungefiltert
        else:
            terminale = pruefen(daten)
            if os.path.isdir(ordner):
                terminale = _am_alten_eintrag(terminale, pruefen(self.orca("terminal", "list")),
                                              ordner, (), "handle")
        if lokaler_beleg is not None:
            terminale = [t for t in terminale
                         if im_orca_ordner(t.get("worktreePath")
                                           or worktree_pfad_teil(t.get("worktreeId")), ordner)
                         is not False]
        return [t for t in terminale if not _terminal_tot(t)]

    @staticmethod
    def terminal_prozess(pid):
        """E13 L1: nur die zugeordnete PID lesen, nie process_iter.

        Systemgrenze psutil: jede fehlgeschlagene Messung sperrt. Die Kindprozesse werden
        zuletzt gelesen; der Aufrufer liest davor den Bildschirm (auch direkt vor close).
        """
        if type(pid) is not int or pid <= 0:
            raise Abbruch("L1: unlesbare Shell-PID")
        try:
            import psutil
        except ImportError as exc:
            raise Abbruch(f"L1: psutil nicht ladbar: {exc}") from exc
        try:
            prozess = psutil.Process(pid)
            name = prozess.name()
            start = prozess.create_time()
            kinder = prozess.children(recursive=True)
        except (psutil.Error, OSError) as exc:
            raise Abbruch(f"L1: Shell-Prozess nicht lesbar: {exc}") from exc
        return name, start, kinder

    @staticmethod
    def terminal_schreibzahl(pid):
        """#5326: fehlender OS-Beleg ist nie ein unveraenderter Zaehler."""
        try:
            import psutil
            wert = psutil.Process(pid).io_counters().write_count
            if type(wert) is not int or wert < 0:
                raise ValueError("ungueltiger Schreibzaehler")
            return wert
        except Exception as exc:
            raise Abbruch("L3: Shell-Schreibzaehler nicht lesbar") from exc

    def start_anfang_datei(self, ordner):
        pfad = self.git("rev-parse", "--path-format=absolute", "--git-path",
                        "ks-start-terminal.json", cwd=ordner).stdout.strip()
        if not pfad or not Path(pfad).is_absolute():
            raise Abbruch("Anfangswert: Git-Verwaltungsordner nicht lesbar")
        return Path(pfad)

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
            try:
                return self.gh(*args, zeit=zeit), None
            except Abbruch as exc:
                # Nur der lesende Tafel-Weg darf den begrenzten Neuversuch steuern.
                if (args[0] == "api" and eingabe is None
                        and type(exc.__cause__) is self.legacy.GitHubZeitueberschreitung):
                    return None, self.tafel._GH_ZEITUEBERSCHREITUNG % zeit
                # #6418: diese eine 404 heisst "kein Eltern-Ticket", in der Form von `halte_tafel._gh`.
                if (args[0] == "api" and eingabe is None and args[-1].endswith("/parent")
                        and "No parent issue found (HTTP 404)" in str(exc)):
                    return None, self.tafel.GhGrund(str(exc), "404")
                raise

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
    prunable: bool = False         # GL-39 N6: `git worktree list --porcelain` traegt eine `prunable`-Zeile
    repo: Path | None = None       # B'2 E7: Ticket-Ordner aus dem Werkzeug-Klon

    @property
    def nr(self):
        treffer = TICKET_ZWEIG.fullmatch(self.zweig or "")
        return treffer.group(1) if treffer else None


def steuer_cwd(ziel):
    """B'5: Steuer-Refs im Klon; alter Weg behaelt sein Aufruf-Protokoll."""
    return {"cwd": ziel.repo} if ziel.repo is not None else {}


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
    rest_dateien: int = 0          # nur beim Urteil REST_URTEIL: Zahl der ` D`-Eintraege
    rest_zusatz: str = ""          # nur REST_URTEIL: Zusatz der Halter-Lesung (unlesbare Prozesse jedes Kontos, nur ueber Restart Manager geprueft)
    verknuepfung: Path | None = None   # nur VERKNUEPFUNG_URTEIL: Registrierung `<haupt>/.git/worktrees/<name>`
    sicherung: str = ""            # --verworfen: gesicherter origin-Zweig
    sicherung_sha: str = ""        # V5-Kopf fuer die Teil-Loeschungs-Pruefung vor rm
    geschlossen_hier: bool = False
    papier_schon_weg: bool = False  # B'5: kein Papier-Fund und keine Git-Reste
    zweige: list = field(default_factory=list)  # [(Name, ungelandet)]
    rest_werkstueck: bool = False   # E2: Werkstueck-Rest ohne Git-Verknuepfung erkannt (Vorschau-Text)
    werkstueck_zweig: str = ""     # E2 (#4859): Werkstueck-Zweig ohne Ordner und Orca-Eintrag (Vorschau-Text)


class HalterFehler(Exception):
    """Messfehler der Halter-Lesung (GL-39): wird nie zur Entwarnung, sondern zu "Halter nicht bestimmbar"."""


@dataclass
class HalterBefund:
    treffer: list = field(default_factory=list)   # [(pid, name)]
    fehler: list = field(default_factory=list)    # jeder Eintrag = Messfehler -> "nicht bestimmbar"
    nicht_lesbar: int = 0                         # fremde Prozesse ohne Leserecht (AccessDenied); nur genannt
    nicht_lesbar_eigen: int = 0                   # eigene Prozesse ohne Leserecht (AccessDenied); nur genannt
    dateien: int = 0


@dataclass
class Werkstueck:
    ziel: Ziel
    grundkopie: Path
    eintrag: dict | None
    ignoriert: list = field(default_factory=list)
    rolle: str = "werkstueck"       # `papier` oder `werkstueck`; `werkstuecke_finden` setzt sie immer ausdruecklich
    rest: bool = False              # E2: Rest ohne Git-Verknuepfung (Wegwerf-Index-Beleg)
    ordner_weg: bool = False        # E2: Ordner fehlt, Orca-Eintrag/Zweig stehen (I11a/I11b)
    nur_orca: bool = False          # E2: Ordner und lokaler Zweig fehlen, nur Orca-Eintrag (I11b)
    nur_zweig: bool = False         # E2 (#4859): nur ueber `ticket/<nr>-*` in der Grundkopie gefunden
    hinweis: str = ""               # E2b: Hinweis auf ungelandete origin/ticket/<nr>-* (kein Halt)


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


def unter_ticket_kind(eintrag, steuer, ablage, altes_dach=None):
    """#5329 E6: Geschwister-Ticket aus dem Werkzeug-Klon, kein Werkstueck.

    Nur nach der beidseitigen Orca-Kettenpruefung aufrufen. Gleiches Eltern-Dach, oder beide Daecher
    sind altes Dach (`altes_dach()`, erst bei Bedarf gelesen) bzw. neues ks-bau-Dach. Jede Schema- oder
    Form-Luecke bleibt False und damit im bisherigen Fremd-Kind-Abbruchpfad.
    """
    for e in (eintrag, steuer):
        if (not isinstance(e.get("repoId"), str) or not e["repoId"].strip()
                or not isinstance(e.get("path"), str) or not e["path"].strip()):
            return False
    kind_zweig, steuer_zweig = eintrag.get("branch"), steuer.get("branch")
    kind = TICKET_ZWEIG.fullmatch(kind_zweig.removeprefix("refs/heads/")) if isinstance(kind_zweig, str) else None
    oben = TICKET_ZWEIG.fullmatch(steuer_zweig.removeprefix("refs/heads/")) if isinstance(steuer_zweig, str) else None
    if kind is None or oben is None or kind.group(1) == oben.group(1):
        return False
    pfad = Path(eintrag["path"])
    if pfad.name != kind.group(1) or Path(norm(pfad)).is_relative_to(Path(norm(ablage))):
        return False
    with _orts_fehler():
        neu_code = wurzeln.neues_dach(wurzeln.CODE_ORDNERNAME)
        neu_papier = wurzeln.neues_dach(wurzeln.PAPIER_ORDNERNAME)
    if neu_papier is not None and norm(pfad.parent) == norm(neu_papier):
        return False                        # Papier am neuen Ort ist nie ein Unter-Ticket
    eltern = {norm(pfad.parent), norm(Path(steuer["path"]).parent)}
    if len(eltern) == 1:
        return True
    if neu_code is None or altes_dach is None or norm(neu_code) not in eltern:
        return False                        # ohne neues ks-bau-Dach unter den Eltern: `altes_dach` bleibt ungelesen
    daecher = {norm(p.parent) for p in _ticket_orte(wurzeln.CODE_ORDNERNAME, kind.group(1), altes_dach())}
    return len(daecher) == 2 and eltern <= daecher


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


ROLLEN_REIHENFOLGE = ("papier", "werkstueck")


def zweig_werkstuecke(naht, nr, bekannt=(), *, repo_wurzeln=None, steuer_repo=None):
    """Dritte Fundquelle (Konsumenten-Befund #4859): `ticket/<nr>-*` in den Grundkopien der
    Ablage (`<Ablage>/<projekt>/_haupt`) lesen - auch wenn der Werkstueck-Ordner UND der
    Orca-Eintrag schon weg sind. Rueckgabe {normierter Pfad: (Pfad, Zweig, Grundkopie)};
    Pfade aus `bekannt` (schon ueber Orca-Kinder oder Platte gefunden) bleiben aussen vor.
    Kandidaten sind die Grundkopien, die Orca als Repo fuehrt (`orca_repo_wurzeln`, im
    ende-Lauf schon gelesen), mit eigenem gemeinsamen Git-Verzeichnis (I5: nicht das des
    Steuer-Ordners). Die Grundkopie des Werkzeug-Projekts (`WERKZEUG_PROJEKT`, `<Ablage>/ks-bau/_haupt`)
    ist keine Quelle: dort liegen eigene `ticket/*`-Zweige des Werkzeugs, keine Werkstuecke
    dieses Tickets (Code-Review cr-2c354024f71b-81fe178-3). Auch das Papier-Projekt wird
    uebersprungen: seine Grundkopie liegt im Hauptordner, nicht in der Ablage. Ein uebriger
    Papier-Zweig wird separat als „Papier fehlt, Zweig steht“ fail-closed gemeldet.
    Mehr als ein Werkstueck-Zweig -> `MehrereWerkstuecke`."""
    from ticket_sitzung import GRUNDKOPIE, PAPIER_PROJEKT, WERKZEUG_PROJEKT, _ablage, _ist_reserviert
    ablage = _ablage()
    if not ablage.is_dir():
        return {}
    if repo_wurzeln is None:
        repo_wurzeln = orca_repo_wurzeln(naht)
    kandidaten = []
    for projekt in sorted(p for p in ablage.iterdir() if p.is_dir()):
        if (_ist_reserviert(projekt.name, WERKZEUG_PROJEKT)
                or _ist_reserviert(projekt.name, PAPIER_PROJEKT)):
            continue
        haupt = projekt / GRUNDKOPIE
        if not haupt.is_dir() or norm(haupt) not in repo_wurzeln:
            continue
        p = projekt / nr
        if norm(p) in bekannt:
            continue
        kandidaten.append((p, haupt))
    if not kandidaten:
        return {}
    steuer_common = git_common_dir(naht, steuer_repo)
    treffer = []
    for p, haupt in kandidaten:
        common = git_common_dir(naht, haupt)
        if common is None:
            raise Abbruch(f"Grundkopie {haupt} unlesbar; Werkstueck-Zweig nicht pruefbar; "
                          "nichts geraeumt")
        if steuer_common is not None and norm(common) == norm(steuer_common):
            continue
        ergebnis = naht.git("branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)",
                            cwd=haupt)
        warn = lesung_vollstaendig(ergebnis, f"branch --list ticket/{nr}-* {haupt}")
        if warn:
            raise LesungUnvollstaendig(f"Grundkopie {haupt}: Lesung unvollstaendig: {warn}")
        registrierung = naht.git("worktree", "list", "--porcelain", "-z", cwd=haupt)
        warn = lesung_vollstaendig(registrierung, f"worktree list --porcelain -z {haupt}")
        if warn:
            raise LesungUnvollstaendig(f"Grundkopie {haupt}: Lesung unvollstaendig: {warn}")
        bekannte_zweige = set()
        for block in registrierung.stdout.split("\0\0"):
            felder = dict(feld.split(" ", 1) for feld in block.split("\0") if " " in feld)
            if norm(felder.get("worktree", "")) in bekannt:
                bekannte_zweige.add(felder.get("branch", "").removeprefix("refs/heads/"))
        treffer.extend((p, z.strip(), haupt)
                       for z in ergebnis.stdout.splitlines()
                       if z.strip() and z.strip() not in bekannte_zweige)
    if len(treffer) > 1:
        # Audit Runde 3 (#4614): Papier- und Werkstueck-Funde NICHT gemeinsam zaehlen; die
        # Zulaessigkeit gilt je Aufgabe, dieselbe Zaehlung wie in `werkstuecke_finden`
        # (`naht.rolle_von`). Nur innerhalb EINER Aufgabe ist mehr als ein Fund Mehrdeutigkeit.
        je_aufgabe = {}
        for p, z, _haupt in treffer:
            je_aufgabe.setdefault(naht.rolle_von(nr, p), []).append((p, z))
        for r, funde_r in je_aufgabe.items():
            if len(funde_r) > 1:
                raise MehrereWerkstuecke(nr, [f"{p} ({z})" for p, z in funde_r], r)
    return {norm(p): (p, z, haupt) for p, z, haupt in treffer}


def werkstuecke_finden(naht, ziel, eintraege, rolle=None, rest_erlaubt=False, repo_wurzeln=None):
    """M21/Ausgang B: Orca-Kinder UND Alt-Ablage, nach normiertem Pfad zusammengefuehrt.

    W-KSBAU-6 B'1.2: Jeder Fund traegt seine Aufgabe (`naht.rolle_von`, allein aus dem normierten Pfad):
    `papier` (`<Ablage>/kalter-stern/<nr>`) oder `werkstueck`. Ohne `rolle` kommen alle Funde, Papier
    zuerst (feste Reihenfolge); mit `rolle` nur die Funde dieser Aufgabe. Abgebrochen wird nur, wenn
    innerhalb EINER (gefragten) Aufgabe mehr als ein Fund steht.

    Je Quelle zaehlt die Zahl erst nach dem Zusammenfuehren; derselbe Pfad aus beiden Quellen
    ist EIN Werkstueck. Fremde Kinder werden nie anhand eines Namens geraten (`werkstueck_eltern`),
    und ein fremdes Kind mit anderer Ticket-Nummer ist kein Werkstueck dieses Tickets.
    """
    # Vor eintrag_finden()/Path(): unlesbare Orca-Pfade sind Abbruch, nie TypeError
    # und nie still aus der Kind-Pruefung zu entfernen (#5329 T20e).
    if any(not isinstance(e, dict) or not isinstance(e.get("path"), str)
           or not e["path"].strip() for e in eintraege):
        raise Abbruch("Orca-Worktree ohne lesbaren Pfad; nichts geraeumt")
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
                or any(not isinstance(e.get("id"), str) for e in rueck)
                or {e["id"] for e in aus_ids} != {e["id"] for e in rueck}):
            raise Abbruch("Orca-Eltern-Kette unvollstaendig oder widerspruechlich; nichts geraeumt")
        fremd = [e for e in rueck if e.get("repoId") != steuer.get("repoId")]
        if any(not isinstance(e.get("id"), str) for e in fremd):
            raise Abbruch("Fremdes Orca-Kind ohne Id; kein Raeumen auf unlesbarer Grundlage")
        from ticket_sitzung import _ablage
        ablage = _ablage()
        # Unter-Tickets bleiben wie gleich-Repo-Kinder stehen: kein Fund, kein
        # Warten, kein Raeumen, kein Aendern der Eltern-Verweise (#5327).
        fremd = [e for e in fremd if not unter_ticket_kind(e, steuer, ablage, lambda: naht.basis())]
        kinder = [e for e in fremd if werkstueck_eltern(nach_id, e) is steuer]
        if len(kinder) != len(fremd):
            raise Abbruch("Fremdes Orca-Kind gehoert nicht zum Ticket; nichts geraeumt")
        if any(not isinstance(e.get("path"), str) or not e["path"].strip() for e in kinder):
            raise Abbruch("Fremdes Orca-Kind ohne Pfad; kein Raeumen auf unlesbarer Grundlage")
    funde = {norm(e["path"]): (Path(e["path"]), e) for e in kinder}
    for schluessel, p in platten_werkstuecke(naht.werkstuecke, ziel.nr).items():
        if schluessel not in funde:
            funde[schluessel] = (p, eintrag_finden(eintraege, p))
    # Dritte Quelle (Konsumenten-Befund #4859): ein stehender `ticket/<nr>-*` in einer
    # Grundkopie der Ablage, ohne Ordner und ohne Orca-Eintrag. Ordner- und Orca-Funde
    # behalten Vorrang (`bekannt`); ein Orca-Eintrag zu diesem Pfad bleibt beim alten Weg.
    # M2 (#4614): die Zweig-Quelle wird nur im Loesch-Weg (`rest_erlaubt`) abgefragt;
    # `auf`/`verworfen` (I8: ein Rest-ORDNER ist kein Arbeitsort) lassen einen uebrigen
    # Ticket-Zweig ohne Ordner und ohne Orca-Eintrag den Lauf weitergehen, wie vor #4859.
    if rest_erlaubt:
        zweig_funde = zweig_werkstuecke(naht, ziel.nr, set(funde), repo_wurzeln=repo_wurzeln,
                                        steuer_repo=ziel.repo if ziel.repo is not None else ziel.pfad)
        for schluessel, (p, _zweig, _haupt) in zweig_funde.items():
            if schluessel not in funde:
                funde[schluessel] = (p, eintrag_finden(eintraege, p))
    if rolle is not None and rolle not in ROLLEN_REIHENFOLGE:
        raise Abbruch(f"Unbekannte Aufgabe {rolle!r} der Werkstuecke; nichts geraeumt")
    je_rolle = {r: [] for r in ROLLEN_REIHENFOLGE}
    for fund in funde.values():
        je_rolle[naht.rolle_von(ziel.nr, fund[0])].append(fund)
    gefragt = ROLLEN_REIHENFOLGE if rolle is None else (rolle,)
    for r in gefragt:
        if len(je_rolle[r]) > 1:
            raise MehrereWerkstuecke(ziel.nr, [p for p, _ in je_rolle[r]], r)
    ergebnis = []
    ausgewaehlt = [(p, e, r) for r in gefragt for p, e in je_rolle[r]]      # Papier zuerst
    steuer_common = None
    if ausgewaehlt:
        # B'5/F1: Repo-Identitaet aus dem Steuer-Repo lesen, auch bevor eine
        # fehlende .git-Verknuepfung im prunable-Ordner wiederhergestellt ist.
        steuer_repo = ziel.repo if ziel.repo is not None else ziel.pfad
        steuer_common = git_common_dir(naht, steuer_repo)
        if steuer_common is None:
            raise Abbruch("Git-Verzeichnis des Steuer-Ordners nicht lesbar; nichts geraeumt")
    for p, eintrag, fund_rolle in ausgewaehlt:
        if norm(p) == norm(ziel.pfad) or norm(p) == norm(Path.cwd()):
            raise Abbruch("Werkstueck ist Steuer- oder eigener Ordner; nichts geraeumt")
        # Audit 16e680328530 (Runde 4): die Platten-Suche uebernimmt einen vorhandenen Orca-Eintrag;
        # dessen Eltern-Verweis ist gegen den AKTUELLEN Steuer-Ordner zu pruefen - die Pruefung der
        # Orca-Kinder oben deckt nur deren bereits zugeordnete Kinder. Dieselbe E5-Regel wie beim
        # Einhaengen (`werkstueck_starten`), eine gemeinsame Prueffunktion.
        fremd = eltern_konflikt(eintrag, steuer["id"] if steuer is not None else None)
        if fremd is not None:
            raise ElternKonflikt(p, fremd, ziel.pfad, steuer)
        # E2 (#4614): Rest ohne Git-Verknuepfung oder fehlender Ordner. Die Erkennung laeuft
        # VOR dem normalen Worktree-Weg; bei vorhandenem Ordner ohne .git-Datei entscheidet die
        # echte Git-Antwort (`symbolic-ref` scheitert), nicht die blosse Dateilage (Fake-Naht).
        rest_fall = False
        if not os.path.isdir(p):
            rest_fall = True
        elif not os.path.lexists(p / ".git"):
            try:
                probe_ergebnis = naht.git("symbolic-ref", "--short", "HEAD", cwd=p)
            except (Abbruch, OSError):
                rest_fall = True
            else:
                warn = lesung_vollstaendig(probe_ergebnis, f"symbolic-ref --short HEAD {p}")
                if warn:
                    raise LesungUnvollstaendig(f"Werkstueck {p}: Lesung unvollständig: {warn}; "
                                               "nichts geraeumt")
                probe_zweig = probe_ergebnis.stdout.strip()
                rest_fall = False
        if rest_fall:
            if not rest_erlaubt:
                raise Abbruch(f"Werkstueck {p}: Rest ohne Git-Verknuepfung oder fehlender Ordner "
                              "ist kein Arbeitsort; nichts geaendert")
            fund = werkstueck_rest_pruefen(naht, ziel, p, eintrag, steuer_common, fund_rolle)
            if norm(p) in zweig_funde:
                fund.nur_zweig = True
            ergebnis.append(fund)
            continue
        # Beide Quellen muessen echte Worktrees sein; das Ziel-Repo wird aus Git gelesen.
        if os.path.isdir(p) and os.path.lexists(p / ".git"):
            zweig_ergebnis = naht.git("symbolic-ref", "--short", "HEAD", cwd=p)
            warn = lesung_vollstaendig(zweig_ergebnis, f"symbolic-ref --short HEAD {p}")
            if warn:
                raise LesungUnvollstaendig(f"Werkstueck {p}: Lesung unvollständig: {warn}; "
                                           "nichts geraeumt")
            zweig = zweig_ergebnis.stdout.strip()
        else:
            zweig = probe_zweig
        z = Ziel(p, zweig)
        if z.nr != ziel.nr:
            raise Abbruch(f"Werkstueck {p}: kein passender Ticket-Zweig; nichts geraeumt")
        common_ergebnis = naht.git("rev-parse", "--path-format=absolute", "--git-common-dir",
                                   cwd=p)
        warn = lesung_vollstaendig(common_ergebnis, f"rev-parse --git-common-dir {p}")
        if warn:
            raise LesungUnvollstaendig(f"Werkstueck {p}: Lesung unvollständig: {warn}; "
                                       "nichts geraeumt")
        common = common_ergebnis.stdout.strip()
        if not common:
            raise Abbruch(f"Werkstueck {p}: Git-Verzeichnis fehlt; nichts geraeumt")
        if norm(common) == norm(steuer_common):
            raise Abbruch(f"Werkstueck {p} liegt im Bau-System-Repo statt im Ziel-Repo; nichts geraeumt")
        if fund_rolle == "papier":
            from ticket_sitzung import PAPIER_PROJEKT
            papier_common = git_common_dir(naht, naht.grundkopie_pfad(PAPIER_PROJEKT))
            if papier_common is None or norm(common) != norm(papier_common):
                raise Abbruch(f"Papier-Ordner {p} gehört nicht zum Papier-Repo; nichts geraeumt")
        haupt = Path(common).parent
        if norm(haupt) == norm(p):
            raise Abbruch(f"Werkstueck {p} ist Grundkopie; nichts geraeumt")
        registriert_ergebnis = naht.git("worktree", "list", "--porcelain", "-z", cwd=haupt)
        warn = lesung_vollstaendig(registriert_ergebnis, f"worktree list --porcelain {haupt}")
        if warn:
            raise LesungUnvollstaendig(f"Werkstueck {p}: Lesung unvollständig: {warn}; "
                                       "nichts geraeumt")
        registriert = registriert_ergebnis.stdout
        saetze = registriert.split("\0\0")
        passend = [s for s in saetze if any(z.startswith("worktree ") and norm(z[9:]) == norm(p)
                                          for z in s.split("\0"))
                   and "branch refs/heads/" + zweig in s.split("\0")]
        if len(passend) != 1:
            raise Abbruch(f"Werkstueck {p}: kein eindeutig registrierter Worktree; nichts geraeumt")
        ergebnis.append(Werkstueck(z, haupt, eintrag, rolle=fund_rolle))
    return ergebnis


def _ignorierte_liste(naht, pfad, roh):
    """Eintraege [(rel, Groesse, bekannt)] aus der NUL-Liste; Groesse ueber den Langpfad-Helfer
    (E1: `lstat` mit Windows-Praefix, unabhaengig von LongPathsEnabled, M4)."""
    return [(rel, os.lstat(langpfad(pfad / rel)).st_size, naht.bekannt(rel))
            for rel in sorted(roh.split("\0")) if rel]


def _worktree_gelistet(roh, p):
    return any(z.startswith("worktree ") and norm(z[9:]) == norm(p)
               for satz in roh.split("\0\0") for z in satz.split("\0"))


def _worktree_registriert(naht, haupt, p):
    ergebnis = naht.git("worktree", "list", "--porcelain", "-z", cwd=haupt)
    warn = lesung_vollstaendig(ergebnis, f"worktree list --porcelain {haupt}")
    if warn:
        raise LesungUnvollstaendig(f"worktree list --porcelain {haupt}: Lesung unvollständig: {warn}")
    return _worktree_gelistet(ergebnis.stdout, p)


def _zweig_ausgecheckt_pfad(roh, zweig):
    """Pfad des Worktrees, der `refs/heads/<zweig>` auscheckt, aus der NUL-porcelain-Form; None,
    wenn kein Worktree den Zweig fuehrt. Bloecke wie in `_worktree_gelistet`."""
    markierung = "branch refs/heads/" + zweig
    for satz in roh.split("\0\0"):
        felder = satz.split("\0")
        if markierung not in felder:
            continue
        for z in felder:
            if z.startswith("worktree "):
                return z[9:]
    return None


def _zweig_anderer_worktree(naht, haupt, zweig, p):
    """Code-Review 2 (#4614): Ist der Werkstueck-Zweig an einem ANDEREN Pfad ausgecheckt,
    scheitert das spaetere `git branch -D` (Git verweigert fuer ausgecheckte Zweige); vorher
    meldete die Vorschau „raeumbar“, der Wirklauf schloss das Ticket und brach erst beim
    `branch -D` ab. Die Pruefung liest `worktree list --porcelain` der Grundkopie und bricht
    in Vorschau und Wirklauf vor jeder Wirkung ab."""
    ergebnis = naht.git("worktree", "list", "--porcelain", "-z", cwd=haupt)
    warn = lesung_vollstaendig(ergebnis, f"worktree list --porcelain {haupt}")
    if warn:
        raise LesungUnvollstaendig(f"worktree list --porcelain {haupt}: Lesung unvollständig: {warn}")
    ort = _zweig_ausgecheckt_pfad(ergebnis.stdout, zweig)
    if ort is not None and norm(ort) != norm(p):
        raise Abbruch(f"Werkstueck-Zweig {zweig} in anderem Worktree ausgecheckt ({ort}); "
                      "nichts geaendert")


def _ticket_zweige_lokal(naht, haupt, nr):
    ergebnis = naht.git("branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)",
                        cwd=haupt)
    warn = lesung_vollstaendig(ergebnis, f"branch --list ticket/{nr}-* {haupt}")
    if warn:
        raise LesungUnvollstaendig(f"branch --list ticket/{nr}-* {haupt}: Lesung unvollständig: {warn}")
    return [z.strip() for z in ergebnis.stdout.splitlines() if z.strip()]


def _ist_neues_papier(p, nr, ablage):
    """Ist `p` der Papier-Ordner am neuen Ort (nur bei abgeleiteter Ablage vorhanden)?"""
    return any(norm(p) == norm(n) for n in _ticket_orte(wurzeln.PAPIER_ORDNERNAME, nr, ablage)[1:])


def werkstueck_rest_pruefen(naht, ziel, p, eintrag, steuer_common, fund_rolle="werkstueck"):
    """E2/I5: Rest-Werkstueck ohne Git-Verknuepfung oder fehlender Ordner pruefen (nur lesend).

    Pfad = `<Ablage>/<projekt>/<nr>` oder Papier am neuen Ort `<Ort>/kalter-stern/<nr>`, Grundkopie `<Ablage>/<projekt>/_haupt` ist ein Git-Repo
    mit anderem gemeinsamen Git-Verzeichnis als der Steuer-Ordner, `git worktree list` der
    Grundkopie fuehrt den Pfad nicht, Zweig aus Orca-Eintrag und `branch --list ticket/<nr>-*`
    stimmen ueberein (genau einer). Ordner weg mit Zweig: I1/I5 ohne Ordner-Lesung. Ordner weg
    ohne lokalen Zweig: nur I11b (kein I1, I5-Zweigteil gilt nicht)."""
    from ticket_sitzung import GRUNDKOPIE, PAPIER_PROJEKT, _ablage
    ablage = _ablage()
    if p.name != ziel.nr or (norm(p.parent.parent) != norm(ablage) and not _ist_neues_papier(p, ziel.nr, ablage)):
        raise Abbruch(f"Rest-Ordner {p} liegt nicht unter <Ablage>/<projekt>/<nr>; "
                      "Handgriff; nichts geraeumt")
    projekt = p.parent.name
    if projekt == PAPIER_PROJEKT:
        haupt = Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
    else:
        haupt = p.parent / GRUNDKOPIE
    common = git_common_dir(naht, haupt)
    if not haupt.is_dir() or common is None:
        raise Abbruch(f"Rest-Ordner {p}: Grundkopie {haupt} ist kein Git-Repo; Handgriff; nichts geraeumt")
    if steuer_common is None or norm(common) == norm(steuer_common):
        raise Abbruch(f"Rest-Ordner {p} liegt im Bau-System-Repo statt im Ziel-Repo; nichts geraeumt")
    if norm(haupt) == norm(p):
        raise Abbruch(f"Werkstueck {p} ist Grundkopie; nichts geraeumt")
    if _worktree_registriert(naht, haupt, p):
        raise Abbruch(f"Rest-Ordner {p} ist noch als Worktree registriert; Handgriff: "
                      "Registrierung pruefen; nichts geraeumt")
    eintrag_branch = None
    if isinstance(eintrag, dict) and isinstance(eintrag.get("branch"), str):
        eintrag_branch = eintrag["branch"].removeprefix("refs/heads/")
    if isinstance(eintrag, dict):
        # Fail-closed (Audit 356a4e644ddd-e6-0 #4614): liefert `orca repo list` keine Id fuer
        # die Grundkopie, ist die Zuordnung unbelegt. `None == None` wuerde einen Eintrag ohne
        # `repoId` durchlassen; erst der spaetere Orca-Nachweis wuerde abbrechen - nach der
        # Loeschung von Rest-Ordner und Zweig. `werkstueck_orca_nachweis` prueft genauso.
        erwartet_repo = orca_repo_wurzeln(naht).get(norm(haupt))
        if erwartet_repo is None or eintrag.get("repoId") != erwartet_repo:
            raise Abbruch(f"Rest-Ordner {p}: Orca-Eintrag {eintrag.get('repoId')!r} passt nicht "
                          f"zur Grundkopie-Repo {erwartet_repo!r}; nichts geraeumt")
        steuer = eintrag_finden(orca_liste_lokal(naht)["worktrees"], ziel.pfad)
        if eintrag.get("hostId") != "local":
            raise Abbruch(f"Rest-Ordner {p}: Orca-Eintrag nicht nachweislich lokal; nichts geraeumt")
        if (steuer is None or eintrag.get("parentWorktreeId") != steuer.get("id")
                or not eintrag.get("parentWorktreeId")):
            raise Abbruch(f"Rest-Ordner {p}: Orca-Eltern-Verweis fehlt; nichts geraeumt")
        if eintrag.get("childWorktreeIds"):
            raise Abbruch(f"Rest-Ordner {p}: Orca-Eintrag hat Kinder; kein kaskadierendes Raeumen")
        if not isinstance(eintrag.get("path"), str) or norm(eintrag["path"]) != norm(p):
            raise Abbruch(f"Rest-Ordner {p}: Orca-Eintrag-Pfad weicht ab; nichts geraeumt")
    ordner_weg = not os.path.lexists(p)
    if not ordner_weg and not os.path.isdir(p):
        raise Abbruch(f"Rest-Ordner {p} ist kein Ordner; nichts geraeumt")
    zweige = _ticket_zweige_lokal(naht, haupt, ziel.nr)
    if ordner_weg:
        if len(zweige) > 1:
            raise Abbruch(f"Rest-Ordner {p}: mehrere Ticket-Zweige {zweige}; nichts geraeumt")
        if len(zweige) == 1:
            zweig = zweige[0]
            if eintrag_branch is not None and eintrag_branch != zweig:
                raise Abbruch(f"Rest-Ordner {p}: Orca-Zweig {eintrag_branch} weicht von {zweig} ab; "
                              "nichts geraeumt")
            z = Ziel(p, zweig)
            if z.nr != ziel.nr:
                raise Abbruch(f"Rest-Ordner {p}: kein passender Ticket-Zweig; nichts geraeumt")
            _zweig_anderer_worktree(naht, haupt, zweig, p)
            return Werkstueck(z, haupt, eintrag, rolle=fund_rolle, rest=True, ordner_weg=True)
        # I11b: Wiederholung, nur noch der Orca-Eintrag; kein I1, I5-Zweigteil gilt nicht.
        if isinstance(eintrag, dict) and eintrag.get("hostId") != "local":
            raise Abbruch(f"Rest-Ordner {p}: Orca-Eintrag nicht lokal belegt "
                          f"(hostId {eintrag.get('hostId')!r}); nichts geraeumt")
        zweig = eintrag_branch or f"ticket/{ziel.nr}-nur-orca"
        z = Ziel(p, zweig)
        if z.nr != ziel.nr:
            raise Abbruch(f"Rest-Ordner {p}: kein passender Ticket-Zweig; nichts geraeumt")
        grund = _ordner_ohne_sitzung(
            naht, p, beleg=isinstance(eintrag, dict) and eintrag.get("hostId") == "local"
            and haupt.is_dir() and common is not None)
        if grund is not None:
            raise Abbruch(f"Rest-Ordner {p}: {grund}; nichts geraeumt")
        return Werkstueck(z, haupt, eintrag, rolle=fund_rolle, rest=True,
                          ordner_weg=True, nur_orca=True)
    if not zweige:
        raise Abbruch(f"Rest-Ordner {p}: kein Beleg: Zweig fehlt in der Grundkopie; "
                      "Handgriff; nichts geraeumt")
    if len(zweige) != 1:
        raise Abbruch(f"Rest-Ordner {p}: mehrere Ticket-Zweige {zweige}; nichts geraeumt")
    zweig = zweige[0]
    if eintrag_branch is not None and eintrag_branch != zweig:
        raise Abbruch(f"Rest-Ordner {p}: Orca-Zweig {eintrag_branch} weicht von {zweig} ab; "
                      "nichts geraeumt")
    z = Ziel(p, zweig)
    if z.nr != ziel.nr:
        raise Abbruch(f"Rest-Ordner {p}: kein passender Ticket-Zweig; nichts geraeumt")
    _zweig_anderer_worktree(naht, haupt, zweig, p)
    return Werkstueck(z, haupt, eintrag, rolle=fund_rolle, rest=True)


def _diff_files_eintraege(roh):
    """`diff-files --name-status -z` -> [(xy, pfad)] in der Form der Aufrufer: `D` wird ` D`
    (fehlend durch Teil-Abbruch), jede andere Abweichung ` <status>` (haelt an), Leerfelder
    (NUL-Rahmen) fallen weg."""
    felder = [f for f in roh.split("\0") if f]
    eintraege = []
    for i in range(0, len(felder) - 1, 2):
        status, pfad = felder[i][:1], felder[i + 1]
        eintraege.append((" D" if status == "D" else " " + (status or "M"), pfad))
    return eintraege


def rest_werkstueck_lesen(naht, w):
    """E2/I9/I2: Wegwerf-Index-Abgleich fuer den Rest, rein lesend gegenueber dem Werkstueck
    (Quelle M3/M5: `GIT_INDEX_FILE` im Temp-Ordner, `read-tree <zweig>`, `skip-worktree` nur
    fuer im Ordner fehlende `.gitignore`-Eintraege). Rueckgabe (status_eintraege, ignorierte);
    jede stderr-Warnung ist `LesungUnvollstaendig` (E3/I10).

    Audit R4: verglichen wird ausschliesslich Arbeitsbaum gegen Wegwerf-Index (`update-index
    --refresh`, `diff-files --name-status -z`, `ls-files --others --exclude-standard -z`).
    `status` verglich den Wegwerf-Index zusaetzlich mit HEAD der Grundkopie und erzeugte bei
    abweichendem Baum des Ticket-Zweigs Schein-Aenderungen."""
    p = w.ziel.pfad
    common = git_common_dir(naht, w.grundkopie)
    if common is None:
        raise Abbruch(f"Rest-Ordner {p}: Git-Verzeichnis der Grundkopie nicht lesbar")
    tempdir = tempfile.mkdtemp(prefix="orca_rest_")
    umg = {"GIT_DIR": common, "GIT_WORK_TREE": str(p),
           "GIT_INDEX_FILE": str(Path(tempdir) / "index")}
    try:
        r = naht.git("read-tree", w.ziel.zweig, cwd=p, umgebung=umg)
        warn = lesung_vollstaendig(r, f"read-tree {p}")
        if warn:
            raise LesungUnvollstaendig(f"read-tree: {warn}")
        # Code-Review cr-037af0480bd4-81fe178-8: NUL-getrennt lesen, sonst quotet Git Pfade mit
        # Nicht-ASCII (`"d\303\244/.gitignore"`), `.gitignore` wird nicht als solches erkannt,
        # skip-worktree fehlt und der Rest gilt faelschlich als ungesichert.
        r = naht.git("ls-files", "--deleted", "-z", cwd=p, umgebung=umg)
        warn = lesung_vollstaendig(r, f"ls-files --deleted {p}")
        if warn:
            raise LesungUnvollstaendig(f"ls-files --deleted: {warn}")
        fehlend = [z for z in r.stdout.split("\0") if z]
        gitignores = [z for z in fehlend if Path(z).name == ".gitignore"]
        if gitignores:
            r = naht.git("update-index", "--skip-worktree", "--", *gitignores, cwd=p, umgebung=umg)
            warn = lesung_vollstaendig(r, f"update-index {p}")
            if warn:
                raise LesungUnvollstaendig(f"update-index: {warn}")
        # `--refresh` schreibt nur in den Wegwerf-Index; Exit 1 heisst "needs update" (Doku), kein
        # Fehler, stderr geht durch `lesung_vollstaendig`. Danach traegt der Index die Stat-Daten
        # des Arbeitsbaums, und `diff-files` meldet nur echte Inhalts-/Loesch-Abweichungen.
        r = naht.git("update-index", "--refresh", cwd=p, umgebung=umg, erlaubt=(0, 1))
        warn = lesung_vollstaendig(r, f"update-index --refresh {p}")
        if warn:
            raise LesungUnvollstaendig(f"update-index --refresh: {warn}")
        rf = naht.git("diff-files", "--name-status", "-z", cwd=p, umgebung=umg)
        warn = lesung_vollstaendig(rf, f"diff-files {p}")
        if warn:
            raise LesungUnvollstaendig(f"diff-files: {warn}")
        ro = naht.git("ls-files", "--others", "--exclude-standard", "-z", cwd=p, umgebung=umg)
        warn = lesung_vollstaendig(ro, f"ls-files --others --exclude-standard {p}")
        if warn:
            raise LesungUnvollstaendig(f"ls-files --others --exclude-standard: {warn}")
        ri = naht.git("ls-files", "--others", "--ignored", "--exclude-standard", "-z",
                      cwd=p, umgebung=umg)
        warn = lesung_vollstaendig(ri, f"ls-files --others --ignored {p}")
        if warn:
            raise LesungUnvollstaendig(f"ls-files --others --ignored: {warn}")
        eintraege = _diff_files_eintraege(rf.stdout) + [("??", pfad)
                                                        for pfad in ro.stdout.split("\0") if pfad]
        eintraege.sort(key=lambda e: e[1])
        ign = _ignorierte_liste(naht, p, ri.stdout)
        return eintraege, ign
    finally:
        shutil.rmtree(tempdir, ignore_errors=True)


def rest_remote_hinweis(naht, w, nr):
    """E2b/I11b: Hinweis (kein Halt) auf ungelandete `origin/ticket/<nr>-*`; Quelle: Plan E2b,
    Entscheidung I11b (Remote-Zweig wird nie geloescht, bleibt sichtbar)."""
    if not w.grundkopie.is_dir():
        return ""
    ergebnis = naht.git("branch", "--remotes", "--list", f"origin/ticket/{nr}-*",
                        "--format=%(refname:short)", cwd=w.grundkopie)
    warn = lesung_vollstaendig(ergebnis, f"branch --remotes --list origin/ticket/{nr}-* {w.grundkopie}")
    if warn:
        raise LesungUnvollstaendig(f"branch --remotes --list: Lesung unvollständig: {warn}")
    roh = ergebnis.stdout
    teile = []
    for name in roh.splitlines():
        name = name.strip()
        if not name:
            continue
        beleg = naht.git("merge-base", "--is-ancestor", name, "origin/main",
                         cwd=w.grundkopie, erlaubt=(0, 1))
        warn = lesung_vollstaendig(beleg, f"merge-base --is-ancestor {name} origin/main {w.grundkopie}")
        if warn:
            raise LesungUnvollstaendig(f"merge-base --is-ancestor {name}: Lesung unvollständig: {warn}")
        if beleg.returncode == 1:
            teile.append(f"Hinweis: {name} ungelandet, bleibt auf origin")
    return "; ".join(teile)


def _ignorierte_freigabestand(eintraege):
    """I6: Pfad, bereits gelesene Groesse und Bekannt-Status der Freigabe vergleichen."""
    return [(str(pfad), groesse, bool(bekannt)) for pfad, groesse, bekannt in eintraege]


def _einordnung_protokoll_sichern(pfad, nr, seite):
    """Nur die direkte Protokolldatei vor der Ordner-Entfernung exklusiv kopieren."""
    quelle = Path(pfad) / "einordnung_waechter_protokoll.jsonl"
    if not os.path.lexists(quelle):
        return
    from orte import OrteFehler, zweck_ordner
    try:
        ziel = Path(zweck_ordner("sicherung")) / "einordnung_waechter"
        ziel.mkdir(parents=True, exist_ok=True)
        zeit = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        with quelle.open("rb") as eingang, (ziel / f"{nr}_{seite}_{zeit}.jsonl").open("xb") as ausgang:
            shutil.copyfileobj(eingang, ausgang)
    except (OSError, ValueError, OrteFehler) as exc:
        raise Abbruch(f"Einordnungs-Protokoll {quelle}: Sicherung gescheitert ({exc}); Ordner nicht entfernt") from exc


def rest_ordner_loeschen(naht, w, lokaler_beleg=None):
    """E2/I6/I4: unmittelbar vor der Loeschung I1-I5 frisch lesen, Sitzung/Halter pruefen,
    dann mit Python und Windows-Langpfad-Praefix loeschen (Quelle R2/M4/M6: `shutil.rmtree`
    meldet jede nicht geloeschte Datei als Fehler, `cmd rd` nicht; Schreibschutz-Handler
    `_schreibschutz_onexc`). Keine neue Zeitgrenze."""
    p = w.ziel.pfad
    if not p.is_dir() or os.path.lexists(p / ".git"):
        raise Abbruch(f"Rest-Ordner {p}: Zustand vor Loeschung geaendert (Ordner oder .git)")
    if _worktree_registriert(naht, w.grundkopie, p):
        raise Abbruch(f"Rest-Ordner {p}: Registrierung steht wieder; Handgriff; nichts geloescht")
    zweige = _ticket_zweige_lokal(naht, w.grundkopie, w.ziel.nr)
    if zweige != [w.ziel.zweig]:
        raise Abbruch(f"Rest-Ordner {p}: Zweig-Lage geaendert ({zweige}); nichts geloescht")
    landungs_beleg = naht.git("merge-base", "--is-ancestor", w.ziel.zweig, "origin/main",
                              cwd=w.grundkopie, erlaubt=(0, 1))
    warn = lesung_vollstaendig(landungs_beleg, f"merge-base --is-ancestor {w.ziel.zweig} origin/main {w.grundkopie}")
    if warn:
        raise LesungUnvollstaendig(f"Rest-Ordner {p}: Lesung unvollständig: {warn}; nichts geloescht")
    if landungs_beleg.returncode:
        raise Abbruch(f"Rest-Ordner {p}: nicht mehr in origin/main belegt; nichts geloescht")
    grund = _ordner_ohne_sitzung(naht, p, beleg=lokaler_beleg)
    if grund is not None:
        raise Abbruch(f"Rest-Ordner {p}: {grund}; nichts geloescht")
    h = halter_lesen(naht, p)
    if h.treffer or h.fehler:
        raise Abbruch(f"Rest-Ordner {p}: {halter_text(h)}; nichts geloescht")
    try:
        eintraege, ign = rest_werkstueck_lesen(naht, w)
    except LesungUnvollstaendig as exc:
        raise Abbruch(f"Rest-Ordner {p}: Lesung unvollständig: {exc}; nichts geloescht") from exc
    # I2 (Nachbesserung Runde 1): ein leeres Status-Ergebnis ist ein sauberer Abgleich; nur
    # andere Eintraege als ` D` (und `.gitignore`-Eintraege, die skip-worktree ausblendet) halten an.
    ausser = [f"{xy} {pf}" for xy, pf in eintraege if xy != " D"]
    if ausser:
        raise Abbruch(f"Rest-Ordner {p}: Zustand vor Loeschung geaendert; nichts geloescht"
                      + "\n" + "\n".join(ausser))
    if _ignorierte_freigabestand(ign) != _ignorierte_freigabestand(w.ignoriert):
        raise Abbruch(f"Rest-Ordner {p}: ignorierte Dateien vor Loeschung geaendert; nichts geloescht")
    _einordnung_protokoll_sichern(p, w.ziel.nr, w.rolle)
    try:
        shutil.rmtree(langpfad(p), onexc=_schreibschutz_onexc)
    except OSError as exc:
        h = halter_lesen(naht, p) if os.path.exists(p) else None
        raise Abbruch(f"Rest-Ordner {p}: Loeschen gescheitert ({exc})"
                      + (f"; {halter_text(h)}" if h is not None else "")
                      + "; nichts vollstaendig geloescht") from exc
    if os.path.exists(p):
        raise Abbruch(f"Rest-Ordner {p}: Pfad nach Raeumung noch da")


def werkstueck_orca_nachweis(naht, w, eintrag, beleg, steuer_id):
    """E2b/I11: Nachweis vor `orca worktree rm` fuer den Werkstueck-Eintrag. None = belegt;
    sonst der fehlende Teil (Aufrufer bricht ohne rm ab)."""
    p = w.ziel.pfad
    if os.path.lexists(p):
        return "Ordner ist noch da"
    if w.ziel.zweig:
        zweig_ergebnis = naht.git("branch", "--list", w.ziel.zweig, cwd=w.grundkopie)
        warn = lesung_vollstaendig(zweig_ergebnis, f"branch --list {w.ziel.zweig} {w.grundkopie}")
        if warn:
            return f"Lesung unvollständig: {warn}"
        if zweig_ergebnis.stdout.strip():
            return f"Zweig {w.ziel.zweig} ist noch da"
    if not isinstance(eintrag.get("path"), str) or not eintrag["path"] \
            or norm(eintrag["path"]) != norm(p):
        return "Eintrag-Pfad weicht ab"
    if not isinstance(eintrag.get("id"), str) or not eintrag["id"]:
        return "Id fehlt"
    if w.eintrag is not None and eintrag["id"] != w.eintrag.get("id"):
        return f"Id gewechselt ({w.eintrag.get('id')} -> {eintrag['id']})"
    if eintrag.get("childWorktreeIds"):
        return "Eintrag hat Kinder"
    if eintrag.get("hostId") != "local":
        return f"lokal nicht belegt (hostId {eintrag.get('hostId')!r})"
    erwartet_repo = orca_repo_wurzeln(naht).get(norm(w.grundkopie))
    if erwartet_repo is None or eintrag.get("repoId") != erwartet_repo:
        return f"repoId {eintrag.get('repoId')!r} statt {erwartet_repo!r}"
    # I11b/I11 (Nachbesserung Runde 2): der Eltern-Verweis muss ausdruecklich der Steuer-Eintrag
    # sein; `eltern_konflikt()` allein akzeptiert auch einen fehlenden Verweis (None).
    eltern = eintrag.get("parentWorktreeId")
    if not isinstance(steuer_id, str) or not steuer_id or eltern != steuer_id:
        return f"Eltern-Verweis fehlt/fremd (parentWorktreeId {eltern!r} statt {steuer_id!r})"
    if not beleg and not w.ordner_weg:
        return "lokal nicht belegt (Orca-Liste ohne lokalen Beleg)"
    grund = _ordner_ohne_sitzung(naht, p, beleg=beleg)
    if grund is not None:
        return grund
    # Audit Runde 5: direkt vor dem Austrag zwei frische Lesungen in der Grundkopie - ein
    # zwischenzeitlich entstandener weiterer ticket/<nr>-*-Zweig oder eine wieder stehende
    # Worktree-Registrierung des Pfads darf nicht in `orca worktree rm` laufen. E3: eine
    # unvollstaendige Lesung ist kein Austrag.
    nr = w.ziel.nr
    zweige_ergebnis = naht.git("branch", "--list", f"ticket/{nr}-*",
                               "--format=%(refname:short)", cwd=w.grundkopie)
    warn = lesung_vollstaendig(zweige_ergebnis, f"branch --list ticket/{nr}-* {w.grundkopie}")
    if warn:
        return f"Lesung unvollständig: {warn}"
    ticket_zweige = [z.strip() for z in zweige_ergebnis.stdout.splitlines() if z.strip()]
    if ticket_zweige:
        return f"Ticket-Zweig {ticket_zweige[0]} ist noch da"
    worktree_ergebnis = naht.git("worktree", "list", "--porcelain", "-z", cwd=w.grundkopie)
    warn = lesung_vollstaendig(worktree_ergebnis, f"worktree list --porcelain {w.grundkopie}")
    if warn:
        return f"Lesung unvollständig: {warn}"
    if _worktree_gelistet(worktree_ergebnis.stdout, p):
        return "Grundkopie fuehrt den Pfad noch als Worktree"
    return None


def werkstuecke_pruefen(naht, b, wort, lesend, sammel, repo_wurzeln):
    # Lokaler Beleg fuer den zu raeumenden Steuer-Ordner dieses Befunds (Nachzug 2026-11-29,
    # je Ordner ein eigener Beleg); unvollstaendige Liste/Orca-Ausfall gilt dem ganzen Lauf.
    daten = orca_liste(naht, lokaler_pfad=b.ziel.pfad)
    eintraege = daten["worktrees"]
    try:
        funde = werkstuecke_finden(naht, b.ziel, eintraege, None, True, repo_wurzeln)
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
    zweig_nur = [f"Werkstueck-Zweig {w.ziel.zweig} in {w.grundkopie}, Ordner weg"
                 for w in funde if w.nur_zweig]
    if zweig_nur:
        b.werkstueck_zweig = "; ".join(zweig_nur)
    if b.ziel.repo is not None and not any(w.rolle == "papier" for w in funde):
        from ticket_sitzung import PAPIER_PROJEKT, _papier_orte
        # Raeumen liest keinen Umzugs-Schalter: die Meldung nennt beide Papier-Orte.
        with _orts_fehler():
            papier_orte = _papier_orte(b.ziel.nr)
        orte_text = " oder ".join(map(str, papier_orte))
        haupt = naht.grundkopie_pfad(PAPIER_PROJEKT)
        zweige_ergebnis = naht.git("branch", "--list", f"ticket/{b.ziel.nr}-*", cwd=haupt)
        registriert_ergebnis = naht.git("worktree", "list", "--porcelain", "-z", cwd=haupt)
        warn = (lesung_vollstaendig(zweige_ergebnis, f"branch --list ticket/{b.ziel.nr}-* {haupt}")
                or lesung_vollstaendig(registriert_ergebnis,
                                       f"worktree list --porcelain {haupt}"))
        if warn:
            text = (f"Papier-Zweig/Registrierung nicht lesbar (Lesung unvollständig: {warn}): {orte_text}; "
                    "Handgriff: Papier-Zweig und Worktree-Registrierung im Papier-Repo pruefen; nichts geraeumt")
            if not lesend and not sammel:
                raise Abbruch(text)
            b.urteil, b.unsauber = "Papier fehlt, Zweig steht", text
            return b
        zweige = zweige_ergebnis.stdout.strip()
        registriert = registriert_ergebnis.stdout
        orte = {norm(o) for o in papier_orte}
        steht = any(z.startswith("worktree ") and norm(z[9:]) in orte
                    for z in registriert.split("\0"))
        if zweige or steht:
            text = (f"Papier fehlt, Zweig steht oder Registrierung vorhanden: {orte_text}; "
                    "Handgriff: Papier-Zweig und Worktree-Registrierung im Papier-Repo pruefen; nichts geraeumt")
            if not lesend and not sammel:
                raise Abbruch(text)
            b.urteil, b.unsauber = "Papier fehlt, Zweig steht", text
            return b
        b.papier_schon_weg = True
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
        if w.rest:
            b.rest_werkstueck = True
            grund = _ordner_ohne_sitzung(
                naht, p, beleg=werkstueck_lokal_belegt(naht, w, daten))
            if grund is not None:
                b.urteil = "Werkstueck ungesichert"
                b.unsauber = f"{p}: {grund}; nichts geloescht, Steuer-Ordner bleibt stehen\n"
                return b
            if not w.ordner_weg:
                h = halter_lesen(naht, p)
                if h.treffer or h.fehler:
                    b.urteil = "Werkstueck ungesichert"
                    b.unsauber = f"{p}: {halter_text(h)}; nichts geloescht, Steuer-Ordner bleibt stehen\n"
                    return b
            if w.nur_orca:
                # E2b/I11b: kein I1 (kein lokaler Zweig), Hinweis auf ungelandetes origin/ticket/*.
                if not lesend:
                    naht.git("fetch", "origin", cwd=w.grundkopie)
                try:
                    w.hinweis = rest_remote_hinweis(naht, w, b.ziel.nr)
                except LesungUnvollstaendig as exc:
                    b.urteil = "Werkstueck ungesichert"
                    b.unsauber = (f"{p}: Werkstueck ungesichert (Lesung unvollständig: {exc}); "
                                  "nichts geloescht, Steuer-Ordner bleibt stehen\n")
                    return b
                w.ignoriert = []
                continue
            if not lesend:
                naht.git("fetch", "origin", cwd=w.grundkopie)
            beleg = naht.git("merge-base", "--is-ancestor", w.ziel.zweig, "origin/main",
                             cwd=w.grundkopie, erlaubt=(0, 1))
            warn = lesung_vollstaendig(
                beleg, f"merge-base --is-ancestor {w.ziel.zweig} origin/main {w.grundkopie}")
            if warn:
                b.urteil = "Werkstueck ungesichert"
                b.unsauber = (f"{p}: Werkstueck ungesichert (Lesung unvollständig: {warn}); "
                              "nichts geloescht, Steuer-Ordner bleibt stehen\n")
                return b
            if beleg.returncode:
                b.urteil = "Werkstueck ungelandet"
                b.unsauber = (f"{p}: Werkstueck ungelandet (Rest ohne Git-Verknuepfung); "
                              "Werkstueck und Steuer-Ordner bleiben stehen\n")
                return b
            if w.ordner_weg:
                w.ignoriert = []
                continue
            try:
                rest_eintraege, ign = rest_werkstueck_lesen(naht, w)
            except LesungUnvollstaendig as exc:
                b.urteil = "Werkstueck ungesichert"
                b.unsauber = (f"{p}: Werkstueck ungesichert (Lesung unvollständig: {exc}); "
                              "nichts geloescht, Steuer-Ordner bleibt stehen\n")
                return b
            ausser = [f"{xy} {pfad}" for xy, pfad in rest_eintraege if xy != " D"]
            if ausser:
                b.urteil = "Werkstueck ungesichert (Rest ohne Git-Verknüpfung)"
                b.unsauber = (f"{p}: Werkstueck ungesichert (Rest ohne Git-Verknüpfung); "
                              "nichts geloescht, Steuer-Ordner bleibt stehen\n" + "\n".join(ausser))
                return b
            w.ignoriert = ign
            if (b.urteil == "raeumbar"
                    and ignorierte_halten(b.stellung, w.ignoriert, wort, sammel, b.zustand)):
                b.urteil = UNBEKANNT_BLEIBT
            continue
        try:
            weitere_zweige = [z for z in _ticket_zweige_lokal(naht, w.grundkopie, w.ziel.nr)
                              if z != w.ziel.zweig]
        except LesungUnvollstaendig as exc:
            b.urteil = "Werkstueck ungesichert"
            b.unsauber = (f"{p}: Werkstueck ungesichert (Lesung unvollständig: {exc}); "
                          "nichts geloescht, Steuer-Ordner bleibt stehen\n")
            return b
        if weitere_zweige:
            b.urteil = "Werkstueck ungesichert"
            b.unsauber = (f"{p}: weitere Ticket-Zweige: {', '.join(weitere_zweige)}; "
                          "nichts geloescht, Steuer-Ordner bleibt stehen\n")
            return b
        if not lesend:
            naht.git("fetch", "origin", cwd=w.grundkopie)
        beleg = naht.git("merge-base", "--is-ancestor", w.ziel.zweig, "origin/main",
                         cwd=w.grundkopie, erlaubt=(0, 1))
        warn = lesung_vollstaendig(
            beleg, f"merge-base --is-ancestor {w.ziel.zweig} origin/main {w.grundkopie}")
        if warn:
            b.urteil = "Werkstueck ungesichert"
            b.unsauber = (f"{p}: Werkstueck ungesichert (Lesung unvollständig: {warn}); "
                          "nichts geloescht, Steuer-Ordner bleibt stehen\n")
            return b
        if beleg.returncode:
            b.urteil = "Werkstueck ungelandet"
            b.unsauber = f"{p}: Werkstueck und Steuer-Ordner bleiben stehen\n"
            return b
        status_ergebnis = naht.git("status", "--porcelain", "--untracked-files=all", cwd=p)
        warn = lesung_vollstaendig(status_ergebnis, f"status {p}")
        if warn:
            b.urteil = "Werkstueck ungesichert"
            b.unsauber = (f"{p}: Werkstueck ungesichert (Lesung unvollständig: {warn}); "
                          "nichts geloescht, Steuer-Ordner bleibt stehen\n" + status_ergebnis.stdout)
            return b
        status = status_ergebnis.stdout
        if status.strip():
            b.urteil = "Werkstueck ungesichert"
            b.unsauber = f"{p}: Werkstueck und Steuer-Ordner bleiben stehen\n{status}"
            return b
        try:
            w.ignoriert = ignorierte_dateien(naht, p)
        except LesungUnvollstaendig as exc:
            b.urteil = "Werkstueck ungesichert"
            b.unsauber = (f"{p}: Werkstueck ungesichert (Lesung unvollständig: {exc}); "
                          "nichts geloescht, Steuer-Ordner bleibt stehen\n")
            return b
        if (b.urteil == "raeumbar"
                and ignorierte_halten(b.stellung, w.ignoriert, wort, sammel, b.zustand)):
            # Dasselbe Urteil wie beim Steuer-Ordner (S4); mit Wort bei an/semi haelt `beenden`
            # das Loeschen nicht an. Dasselbe Halt-2-Muster fuer BEIDE Ordner, kein halb geraeumtes Paar.
            b.urteil = UNBEKANNT_BLEIBT
    return b


def werkstueck_raeumen(naht, w, beleg, *, steuer_id=None, gesichert=None, nach_rm=None, vor_rm=None,
                       vor_wirkung=None):
    """Ausgang B: das Werkstueck ist ein Legacy-Git-Worktree, geraeumt wird wie beim
    Steuer-Ordner ueber Git in seiner Grundkopie (Halt-2-Muster; Sicherung beim Aufrufer).

    `gesichert` ersetzt beim Verwerfen alle drei origin/main-Vorfahr-Belege durch
    den zuvor auf origin belegten Stand (auch in den Fehlertexten); None behaelt den Normalweg
    unveraendert. `nach_rm` merkt beim Verwerfen den Git-Austrag unmittelbar nach
    `git worktree remove`, vor jeder Gegenlesung. `vor_rm` merkt beim Verwerfen den Versuch
    unmittelbar davor (ein gescheiterter Aufruf kann den Ordner schon angegriffen haben).
    `beleg` ist der vor jeder Wirkung begruendete lokale Beleg des Werkstueck-Ordners
    (`lokal_belegt`, Nachzug 2026-11-29); nach dem Raeumen (Ordner dann weg) traegt die
    Nachpruefung denselben Beleg weiter.
    `vor_wirkung` laeuft beim Verwerfen unmittelbar vor `git worktree remove` (vor `vor_rm`),
    `git branch -D` und dem Orca-Austrag; sein `_TicketNichtZu` geht unverpackt nach aussen.

    E2 (#4614): ein Rest ohne Git-Verknuepfung wird ueber `rest_ordner_loeschen` geraeumt
    (Wegwerf-Index-Beleg, I6-Frischlesung, I4-Halter, Python-Langpfad-Loeschung, R2/M4/M6);
    Ordner-weg-Faelle haben keine Ordner-Wirkung mehr. E2b (#4614, I11a/I11b): fuehrt Orca den
    Eintrag nach dem Raeumen weiter, wird er nach geprueftem Nachweis ueber
    `_orca_rest_raeumen()` ausgetragen (`orca worktree rm` ohne `--force`/`--delete-branch`);
    fehlt ein Nachweis-Teil, bleibt der Eintrag stehen (Abbruch ohne rm).
    """
    p, zweig, haupt = w.ziel.pfad, w.ziel.zweig, w.grundkopie
    # Beim Verwerfen ist der belegte Sicherungsstand das Ziel; Vorgabe bleibt origin/main.
    gegen = "origin/main" if gesichert is None else gesichert
    nr = w.ziel.nr
    if steuer_id is None:
        steuer_id = getattr(w, "steuer_id", None)
    try:
        if w.rest:
            if not w.ordner_weg:
                # M1 (#4614): der begruendete lokale Beleg (`werk_beleg`) geht an die
                # Sitzungs-/Terminal-Lesungen vor der Loeschung durch.
                rest_ordner_loeschen(naht, w, lokaler_beleg=beleg)
            elif os.path.lexists(p):
                raise Abbruch(f"Pfad {p} ist inzwischen vorhanden; nichts geloescht")
        else:
            # I6/I2/I3 (Nachbesserung Runde 1): unmittelbar vor `git worktree remove` Status und
            # ignorierte Dateien frisch lesen (wie `rest_ordner_loeschen`). Status muss leer sein,
            # die ignorierte Liste der von `loeschfreigabe()` in `_beenden()` freigegebenen
            # entsprechen (I7); jede Abweichung oder unvollstaendige Lesung (E3/I10) bricht ab.
            status_ergebnis = naht.git("status", "--porcelain", "--untracked-files=all", cwd=p)
            warn = lesung_vollstaendig(status_ergebnis, f"status {p}")
            if warn:
                raise Abbruch(f"Werkstueck {p}: Werkstueck ungesichert (Lesung unvollständig: {warn}); "
                              "nichts geloescht")
            if status_ergebnis.stdout.strip():
                raise Abbruch(f"Werkstueck {p}: Werkstueck ungesichert; nichts geloescht\n"
                              + status_ergebnis.stdout)
            try:
                ign = ignorierte_dateien(naht, p)
            except LesungUnvollstaendig as exc:
                raise Abbruch(f"Werkstueck {p}: Werkstueck ungesichert (Lesung unvollständig: {exc}); "
                              "nichts geloescht") from exc
            if _ignorierte_freigabestand(ign) != _ignorierte_freigabestand(w.ignoriert):
                raise Abbruch(f"Werkstueck {p}: ignorierte Dateien vor Loeschung geaendert; nichts geloescht")
            # I1/I6 (Nachbesserung Runde 2): der Vorfahr-Beleg gegen origin/main wird FRISCH vor
            # `git worktree remove` gelesen; vorher stand er erst bei der Zweig-Loeschung danach.
            beleg_vorher = naht.git("merge-base", "--is-ancestor", zweig, gegen,
                                    cwd=haupt, erlaubt=(0, 1))
            warn = lesung_vollstaendig(beleg_vorher, f"merge-base --is-ancestor {zweig} {gegen} {haupt}")
            if warn:
                raise Abbruch(f"Werkstueck {p}: Werkstueck ungesichert (Lesung unvollständig: {warn}); "
                              "nichts geloescht")
            if beleg_vorher.returncode:
                raise Abbruch(f"Werkstueck {p}: Werkstueck ungelandet; nichts geloescht")
            # Audit Runde 3: HEAD und Zweigzuordnung des Werkstuecks frisch gegenlesen und den
            # Landungsbeleg auf DIESEN HEAD fuehren; ein zwischenzeitlicher Wechsel auf einen
            # sauberen, ungelandeten Detached-HEAD bestuende Status-/Ignoriert-Pruefung und den
            # alten Zweig-Beleg (der Ticket-Zweig bliebe gelandet), `worktree remove` liefe trotzdem.
            kopf_ref = naht.git("symbolic-ref", "-q", "HEAD", cwd=p, erlaubt=(0, 1))
            warn = lesung_vollstaendig(kopf_ref, f"symbolic-ref -q HEAD {p}")
            if warn:
                raise Abbruch(f"Werkstueck {p}: Werkstueck ungesichert (Lesung unvollständig: {warn}); "
                              "nichts geloescht")
            if kopf_ref.stdout.strip() != f"refs/heads/{zweig}":
                raise Abbruch(f"Werkstueck {p}: Werkstueck ungelandet: HEAD nicht auf {zweig}; "
                              "nichts geloescht")
            # Nachbesserung Audit-Runde 3 (#4614): die Lesung laeuft als `git -C <werkstueck>`
            # OHNE `cwd`-Argument - sie ist frisch und atomar am Werkstueck, und am alten Weg
            # entsteht kein neues cwd-Argument (`test_b5_alt_weg_aufrufe_unveraendert`, F1).
            kopf_beleg = naht.git("-C", str(p), "merge-base", "--is-ancestor", "HEAD",
                                  gegen, erlaubt=(0, 1))
            warn = lesung_vollstaendig(kopf_beleg, f"merge-base --is-ancestor HEAD {gegen} {p}")
            if warn:
                raise Abbruch(f"Werkstueck {p}: Werkstueck ungesichert (Lesung unvollständig: {warn}); "
                              "nichts geloescht")
            if kopf_beleg.returncode:
                raise Abbruch(f"Werkstueck {p}: Werkstueck ungelandet; nichts geloescht")
            # #5329 E3: fresh workpiece session AND terminal check after Git reads,
            # immediately before removal. No new wait/timeout, no --force.
            for sitzung in arbeitende_sitzungen(naht, p, beleg=beleg):
                raise KindArbeitet(f"Kind arbeitet (Sitzung {sitzung.get('orcaSessionId')}); "
                                  "Werkstueck bleibt stehen", sitzung=sitzung)
            if naht.terminale_im(p, lokaler_beleg=beleg):
                raise Abbruch("Lebendes Terminal im Werkstueck; nichts entfernt")
            _einordnung_protokoll_sichern(p, w.ziel.nr, w.rolle)
            if vor_wirkung is not None:
                vor_wirkung()
            if vor_rm is not None:
                vor_rm()
            naht.git("worktree", "remove", str(p), cwd=haupt)
            if nach_rm is not None:
                nach_rm()
        if (os.path.exists(p) if gesichert is None else _pfad_steht(p)):
            raise Abbruch("Pfad nach Raeumung noch da")
        zweig_ergebnis = naht.git("branch", "--list", zweig, cwd=haupt)
        warn = lesung_vollstaendig(zweig_ergebnis, f"branch --list {zweig} {haupt}")
        if warn:
            raise Abbruch(f"Werkstueck {p}: Zweig-Lesung unvollständig: {warn}; nichts geloescht")
        if zweig_ergebnis.stdout.strip():
            if w.nur_orca:
                raise Abbruch(f"Zweig {zweig} steht entgegen dem Orca-Nachweis; nichts geloescht")
            beleg_zweig = naht.git("merge-base", "--is-ancestor", zweig, gegen, cwd=haupt, erlaubt=(0, 1))
            warn = lesung_vollstaendig(beleg_zweig, f"merge-base --is-ancestor {zweig} {gegen} {haupt}")
            if warn:
                raise Abbruch(f"Werkstueck {p}: Zweig-Lesung unvollständig: {warn}; nichts geloescht")
            if beleg_zweig.returncode:
                raise Abbruch(f"Restzweig ohne erneuten {gegen}-Beleg")
            if vor_wirkung is not None:
                vor_wirkung()
            naht.git("branch", "-D", zweig, cwd=haupt)
        nach_zweig = naht.git("branch", "--list", zweig, cwd=haupt)
        warn = lesung_vollstaendig(nach_zweig, f"branch --list {zweig} {haupt}")
        if warn:
            raise Abbruch(f"Werkstueck {p}: Zweig-Lesung unvollständig: {warn}; nichts geloescht")
        if nach_zweig.stdout.strip():
            raise Abbruch("Zweig nach Raeumung noch da")
        rest = eintrag_finden(orca_eintraege(
            naht, f"Orca-Liste unvollstaendig; Raeum-Ergebnis von {p} nicht belegbar",
            lokaler_pfad=p, beleg=beleg), p)
        if rest is not None:
            fehlt = werkstueck_orca_nachweis(naht, w, rest, beleg, steuer_id)
            if fehlt is not None:
                raise Abbruch(f"Orca fuehrt den Eintrag {rest['id']} weiter; Handgriff in Orca noetig "
                              f"(Nachweis fehlt: {fehlt})")
            if vor_wirkung is not None:
                vor_wirkung()
            _orca_rest_raeumen(naht, nr, rest, vorbereitet="Werkstück-Ordner und Zweig geräumt",
                               tafel_nach_rm=True)
    except KindArbeitet:
        raise  # Sitzungs-Befund samt Kennung fuer die W5-Rueckkehr erhalten.
    except _TicketNichtZu:
        raise  # Der Untertyp entscheidet beim Verwerfen ueber Wiederoeffnen und Meldung.
    except (Abbruch, OSError) as exc:
        raise Abbruch(f"Werkstueck {p}: Raeum-Zustand unklar ({exc}); Steuer-Ordner bleibt stehen") from exc


def _skript_weg(naht):
    """Herkunft der Steuer-Wurzel (sonst Skript-Repo), nicht des Tickets oder des aktuellen Terminals."""
    from ticket_sitzung import _weg_herkunft
    return _weg_herkunft(naht.git("remote", "get-url", "origin", cwd=steuer_wurzel()).stdout)


def _alt_aufruf(naht, befehl, nr=None, titel=None, *, verworfen=False, lesend=False):
    """U6 F3: Handlauf fuer nicht umleitbare Alt-Faelle; --pruefen bleibt lesend.

    Ende und ruhen mit altem Ordner laufen aus ks-bau, ruhen beim Weg `alt` auch ordnerlos (#6533);
    ordnerlose Ende-Alt-Faelle und ruhen ohne erkannten Weg oder bei unlesbarem Klon behalten diesen Hinweis.

    Pfad/Titel sind woertliche Argumente; <WORT> bleibt ein nicht ausfuehrbarer Platzhalter.
    """
    from ticket_sitzung import PAPIER_PROJEKT
    skript = Path(naht.grundkopie_pfad(PAPIER_PROJEKT)) / "scripts" / "orca_ticket.py"

    def ps_quote(text):
        return "'" + str(text).replace("'", "''") + "'"

    args = ["python", ps_quote(skript), befehl]
    if titel is not None:
        args += ["--titel", ps_quote(titel)]
    elif befehl == "auf":
        args += [str(nr)]
    else:
        args += ["--ticket", str(nr)]
    if befehl == "ende" and lesend:
        args += ["--pruefen"]
    elif befehl in ("ende", "ruhen"):
        args += ["--hans-wort", "<WORT>"]
    if befehl == "ende" and verworfen:
        args += ["--verworfen"]
    aufruf = " ".join(args)
    if befehl == "auf":
        aufruf = "$env:KS_TICKET_WEG = 'alt'; " + aufruf
    return ("Alt-Ticket aus einem ks-bau-Baum: Herkunft ist ks-bau, kalter-stern-Ordner sind hier nicht sichtbar; "
            f"nichts geaendert. Aufruf im kalter-stern-Hauptordner: `{aufruf}`; "
            "übrige Schalter wie im abgebrochenen Aufruf anhängen")


class _AltEndeNaht:
    """#6049: implizite Git-/PR-Aufrufe ans Papier-Repo; explizite Orte bleiben erhalten.

    Ende und (#6533) ruhen aus ks-bau nutzen ihren vorhandenen Kern fuer alte Ordner.
    Ende-Marken werden an der inneren Naht gebunden, auch fuer deren Methoden.
    """
    def __init__(self, naht):
        self._naht = naht

    def __getattr__(self, name):
        return getattr(self._naht, name)

    @property
    def antrags_repo(self):
        """#6506: Repo der PR-Suche ohne Code-Seite, ausdruecklich statt ueber den Arbeitsordner."""
        from welle_merge import TICKET_REPO
        return TICKET_REPO

    def git(self, *args, **kw):
        from ticket_sitzung import PAPIER_PROJEKT
        if "cwd" not in kw:
            kw["cwd"] = Path(self._naht.grundkopie_pfad(PAPIER_PROJEKT))
        return self._naht.git(*args, **kw)

    def repo_id(self, pfad=None, *, anlegen=False):
        from ticket_sitzung import PAPIER_PROJEKT
        if pfad is None:
            pfad = Path(self._naht.grundkopie_pfad(PAPIER_PROJEKT))
        return self._naht.repo_id(pfad, anlegen=anlegen)

    def gh(self, *args, **kw):
        from welle_merge import TICKET_REPO
        if args[:2] == ("pr", "list") and "--repo" not in args:
            args = (*args, "--repo", TICKET_REPO)
        return self._naht.gh(*args, **kw)


def weg_erkennen(naht, nr, ordner=None):
    """Weg eines bestehenden Tickets (`ticket_sitzung.weg_von`) ueber die Prozess-Naht: `"ks-bau"`, `"alt"` oder
    `None` (Ticket ohne Weg); ein unklarer Fall endet als `Abbruch` vor jeder Wirkung (W-KSBAU-6 B'7.3b (b))."""
    from ticket_sitzung import weg_von, WERKZEUG_PROJEKT, PAPIER_PROJEKT

    def git_lesen(*args, cwd=None, check=True):
        try:
            return naht.git(*args, cwd=Path(cwd) if cwd is not None else steuer_wurzel(), erlaubt=(0, 1, 128))
        except Abbruch as exc:
            return SimpleNamespace(stdout="", stderr=str(exc), returncode=255)

    try:
        if ordner is not None:
            return weg_von(nr, ordner, git_fn=git_lesen, gh_fn=naht.gh)
        # Orte der Grundkopien und des Papier-Ordners ueber dieselbe Naht wie `worktrees()`, nie am echten Rechner
        # (KS_SYSTEM_ORT, Ablage, Hauptordner) vorbei (cr-4)
        return weg_von(nr, ordner, git_fn=git_lesen, gh_fn=naht.gh, klon=naht.grundkopie_pfad(WERKZEUG_PROJEKT),
                       papier_repo=naht.grundkopie_pfad(PAPIER_PROJEKT),
                       papier_ordner=naht.papier_soll(nr))
    except SystemExit as exc:
        raise Abbruch(str(exc.code)) from exc


def _ks_bau_ticket_belegt(naht, nr):
    """Ticket-Metadaten fuer ks-bau: Marke `projekt:ks-bau`, `ks-bau:`-Paar im Ruhe- oder Verworfen-Vermerk
    oder eigene Landestand-Zeile. Die Kommentare werden hoechstens einmal gelesen.

    Unlesbare Marken enden als `Abbruch`, nie als "nicht gesetzt" (Audit 8b8145886679 cr-1/cr-2).
    """
    from ticket_sitzung import WERKZEUG_PROJEKT
    marke = _ks_bau_marke_gesetzt(naht, nr)
    if marke is None:
        raise Abbruch("Ticket-Marken unlesbar; nichts geaendert")
    if marke:
        return True
    kommentare = _verworfen_kommentare(naht, nr)
    if any(p.startswith(WERKZEUG_PROJEKT + ":")
           for m in _ruht_marken(kommentare, nr) + _verworfen_marken(kommentare, nr) for p in m):
        return True
    return any(k["body"].startswith(f"LANDE-TELEMETRIE Ticket #{nr}:")
               and any(z.startswith("Landestand: code=") for z in k["body"].splitlines())
               for k in kommentare)


def _ordnerlos_weg_befund(naht, nr, *, sperren=None, vermerk_ersetzt_erkennung=False):
    """Ordnerlose Ende-/Ruhe-Wege behalten ks-bau auch nach vollstaendiger Raeumung bei.

    Ein Verworfen-Vermerk mit ks-bau:-Paar ergaenzt None (statt des Ticket-Belegs). Einen Erkennungs-Abbruch
    ersetzt er nur mit `vermerk_ersetzt_erkennung` (allein die Verwerfen-Aufrufer); sonst bleibt es beim Abbruch.
    Liefert `(weg, ohne_zweig)`: `None` aus `weg_erkennen()` belegt Zweigfreiheit nur bei vorhandenem
    Code-Klon oder lesbar leerem Code-origin. `sperren` nimmt fuer `ende` den Fern-Befund auf, damit
    Treffer/unlesbare Antworten auch mit vorhandener Praxis-Marke sperren, ohne doppelte Fern-Abfrage.
    """
    # Der Verworfen-Vermerk haelt auch nach Teil-/Vollraeumung den Weg lesbar.
    def verworfen_belegt():
        try:
            return any(p.startswith("ks-bau:") for m in _verworfen_marken(
                _verworfen_kommentare(naht, nr), nr) for p in m)
        except (Abbruch, OSError, ValueError, KeyError, TypeError):
            return False
    try:
        weg = weg_erkennen(naht, nr)
    except Abbruch:
        if vermerk_ersetzt_erkennung and verworfen_belegt():
            return "ks-bau", False
        raise
    if weg is not None:
        return weg, False
    # Der Vermerk ersetzt nur den Ticket-Beleg; die Klon-/Zweig-Pruefung laeuft wie ohne ihn.
    if not _ks_bau_ticket_belegt(naht, nr):
        return None, True
    from ticket_sitzung import WERKZEUG_PROJEKT
    if not Path(naht.grundkopie_pfad(WERKZEUG_PROJEKT)).is_dir():
        try:
            fern = _code_origin_ohne_klon(naht, nr)
            grund = f"Code-origin traegt Ticket-Zweige: {fern.strip()}" if fern.strip() else None
        except (Abbruch, OSError) as exc:
            grund = f"Code-origin ohne Klon nicht lesbar: {exc}"
        if grund is not None:
            if sperren is not None:
                sperren.append(f"{grund}; nichts geschlossen oder geraeumt; "
                               f"Code-Klon wiederherstellen und `python scripts/orca_ticket.py ende --ticket {nr} --pruefen`")
            return "ks-bau", False
    return "ks-bau", True


def _ordnerlos_weg(naht, nr, *, vermerk_ersetzt_erkennung=False):
    """Ordnerlose Ende-/Ruhe-Wege behalten ks-bau auch nach vollstaendiger Raeumung bei.

    Nur `None` wird durch Ticket-Belege ergaenzt; Alt-Befund und Erkennungs-Abbruch bleiben erhalten.
    `auf` verwendet weiter die unveraenderte Weg-Erkennung.
    """
    return _ordnerlos_weg_befund(naht, nr, vermerk_ersetzt_erkennung=vermerk_ersetzt_erkennung)[0]


def _weg_schon_alt(naht, nr, ziele):
    """Runde 2, cr-7: ein unlesbarer ks-bau-Klon ist nur fatal, wenn das Ticket auf dem `ks-bau`-Weg liegt oder sein Weg erst
    ueber den Klon bestimmt werden muss. Eindeutig `alt` ist: ein eigener Ordner mit Herkunft `kalter-stern` (er steht schon in
    `ziele`; der Papier-Ordner eines ks-bau-Tickets wird dort nie gefuehrt) oder ein Ruhe-Vermerk ohne `ks-bau:`-Paar — nie bei
    vorhandenem Papier-Ordner (`papier_soll()`; Beleg fuer `ks-bau`, auch bei leerem `ziele`)."""
    from ticket_sitzung import WERKZEUG_PROJEKT
    if nr is None:
        return False
    try:
        marken = _ruht_marken(_verworfen_kommentare(naht, str(nr)), str(nr))
    except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError):
        marken = None
    ks_bau_vermerk = bool(marken) and any(p.startswith(WERKZEUG_PROJEKT + ":") for m in marken for p in m)
    if ks_bau_vermerk:
        return False
    # Sammel-Nachbesserung 14 (gc-bf134d1961cf-r0-s0-v0-1): der Papier-Ordner eines ks-bau-Tickets wird beim Einlesen nie in
    # `ziele` gefuehrt, und zwei Aufrufer uebergeben `[]`; darum prueft der vorhandene Papier-Ordner (`papier_soll()`) selbst,
    # fuer jeden Aufruf. Unlesbarer Papier-Ort: kein Alt-Beleg (fail-closed).
    try:
        soll = Path(naht.papier_soll(str(nr)))
    except (Abbruch, OSError):
        return False
    if os.path.lexists(soll):
        return False
    eigene = [z for z in ziele if z.nr == str(nr)]
    if any(norm(z.pfad) == norm(soll) for z in eigene):
        return False
    # Sammel-Nachbesserung 8 (gc-r0-s1-v0-1): ein Worktree der Nummer im Hauptordner-Repo ist nur dann Alt-Beleg, wenn das Ticket
    # NACHWEISLICH kein `ks-bau`-Ticket ist (Marke `projekt:ks-bau` lesbar und nicht gesetzt, kein `ks-bau:`-Paar im Vermerk).
    # Sammel-Nachbesserung 13 (gc-r0-s0-v0-2): gemischte Lage (Ordner der Nummer plus Papier-Ordner) gilt kein Alt-Beleg.
    if eigene:
        return _ks_bau_marke_gesetzt(naht, str(nr)) is False
    # Sammel-Nachbesserung 9 (gc-r0-s0-v0-1): ein Alt-Vermerk allein ist kein Beleg; Marke `projekt:ks-bau` gesetzt oder
    # unlesbar (gemischte Lage) ⇒ kein Alt-Beleg (gleiche Regel wie `weg_von()` 2c/2d).
    return bool(marken) and _ks_bau_marke_gesetzt(naht, str(nr)) is False


def _ks_bau_marke_gesetzt(naht, nr):
    """`True`/`False`: Marke `projekt:ks-bau` am Ticket gesetzt oder nachweislich nicht; `None`: Marken nicht lesbar."""
    from ticket_sitzung import MARKE_PROJEKT, WERKZEUG_PROJEKT
    try:
        namen = {m["name"] for m in json.loads(naht.gh("issue", "view", nr, "--json", "labels"))["labels"]}
    except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return MARKE_PROJEKT + WERKZEUG_PROJEKT in namen


def worktrees(naht, zeit=None, lesend=False, nr=None, sammel=False):
    """NUL-Form der porcelain-Ausgabe: auch Leerzeichen/Zeilenumbrueche sicher.

    `zeit` (Sekunden) gibt nur das Schliessen-Angebot vor (E7.12f (ii), Wirkende Werte:
    0,12 bis 0,16 s je Lauf, [G] 2026-12-02; Zeitgrenze aus M47 im Hook); `ende` ruft ohne.
    Folge beim Ueberschreiten: Zielordner nicht bestimmbar, kein Angebot (fail-closed).

    B'7.3b (V5): die Ordner des ks-bau-Klons sind eine zweite Quelle, sobald der Klon ein Git-Ordner ist,
    unabhaengig vom Schalter; fehlt der Klon, gibt es keine zweite Quelle und keinen Abbruch (die Anlage selbst
    prueft den Klon streng, `ks_bau_klon()`).
    Ist der Klon ein Git-Ordner, aber `git worktree list` scheitert dort, endet es auf Schreibwegen (Standard)
    laut vor jeder Wirkung (fail-closed, Klon-Pfad und Fehler in der Meldung); nur `lesend=True` (Hook-Angebot,
    reine Anzeige) laeuft mit einer lauten Hinweiszeile ohne zweite Quelle weiter (Runde 6, cr-2).
    Runde 3 (cr-4): ein ausdruecklicher Sammellauf (`sammel=True`, kein einzelnes Ticket) nimmt die Klon-Ordner bei unlesbarem Klon
    aus der Liste (laute Hinweiszeile, in diesem Lauf wird kein Klon-Ordner geraeumt); Alt-Ordner laufen weiter. Jeder andere
    Aufruf ohne `nr` bleibt fail-closed.
    """
    from ticket_sitzung import WERKZEUG_PROJEKT, rolle_von_pfad
    quellen = [None]
    klon = naht.grundkopie_pfad(WERKZEUG_PROJEKT)      # ueber die Naht (wie `ohne_ordner_beenden`), nie am echten Rechner vorbei
    # #6466: umgeleitet ist ein nicht lesbarer Klon ein Abbruch, nie "fehlt"
    if (_pfad_steht if isinstance(naht, _AltEndeNaht) else Path.exists)(klon / ".git"):
        quellen.append(klon)
    ziele = {}
    beginn = None if zeit is None else time.monotonic()    # Uhr nur mit Frist (Fern-Anlage lebt ohne Stoppuhr)
    for repo in quellen:
        pfad, zweig, prunable = None, None, False
        rest = None if zeit is None else zeit - (time.monotonic() - beginn)    # eine Grenze fuer beide Aufrufe (cr-5)
        if rest is not None and rest <= 0:
            raise Abbruch(f"git worktree list: Zeitgrenze {zeit} s")
        try:
            liste = naht.git("worktree", "list", "--porcelain", "-z",
                             **({} if repo is None else {"cwd": repo}),
                             **({} if rest is None else {"zeit": rest}))
            if isinstance(naht, _AltEndeNaht) and (warn := lesung_vollstaendig(liste)):
                raise LesungUnvollstaendig(warn)    # #6466: Exit 0 mit Lesewarnung ist keine Liste
            roh = liste.stdout
        except subprocess.TimeoutExpired as exc:          # nur mit `zeit` moeglich
            raise Abbruch(f"git worktree list: Zeitgrenze {zeit} s") from exc
        except (Abbruch, OSError) as exc:
            if repo is None:
                raise
            if not lesend and not sammel and (isinstance(naht, _AltEndeNaht)
                                             or not _weg_schon_alt(naht, nr, ziele.values())):
                raise Abbruch(f"ks-bau-Klon {repo} nicht lesbar (git worktree list: {exc}); "
                              "nichts geaendert") from exc
            # reiner Lese-Weg, Ticket mit eindeutigem Alt-Weg (Runde 2, cr-7) oder Sammellauf ohne `nr` (Runde 3, cr-4): keine
            # zweite Quelle, kein Abbruch, aber laut. Ein Sammellauf raeumt in diesem Lauf keinen Klon-Ordner (er steht nicht in
            # der Liste); Alt-Ordner laufen weiter.
            print(f"HINWEIS: ks-bau-Klon {repo} nicht lesbar (git worktree list: {exc}); "
                  "seine Ordner fehlen in dieser Liste" + ("; kein Klon-Ordner wird in diesem Lauf geraeumt" if sammel else ""),
                  file=sys.stderr)
            continue
        for zeile in roh.split("\0"):
            if zeile.startswith("worktree "):
                pfad = Path(zeile[9:])
            elif zeile.startswith("branch refs/heads/"):
                zweig = zeile[len("branch refs/heads/"):]
            elif zeile == "prunable" or zeile.startswith("prunable "):
                prunable = True
            elif not zeile and pfad is not None:
                ziel = Ziel(pfad, zweig, prunable, repo)
                if ziel.nr is None or rolle_von_pfad(ziel.nr, pfad) != "papier":
                    ziele[norm(pfad)] = ziel
                pfad, zweig, prunable = None, None, False
    return list(ziele.values())


def _ks_bau_zweige_gelandet(naht, nr):
    """Vertrag 8 (#6466): ungelandete oder unlesbare ks-bau-Zweige der Nummer sind ein `Abbruch`."""
    from ticket_sitzung import WERKZEUG_PROJEKT
    klon = Path(naht.grundkopie_pfad(WERKZEUG_PROJEKT))
    ort = f"lokal/origin ticket/{nr}-*"
    try:
        lokal = naht.git("for-each-ref", "--format=%(refname:short) %(objectname)",
                         f"refs/heads/ticket/{nr}-*", cwd=klon)
        warn = lesung_vollstaendig(lokal, f"Ticket-Zweige {klon}")
        if warn:
            raise Abbruch(warn)
        zweige = [(name, sha, "lokal") for name, sha in
                  (zeile.split() for zeile in lokal.stdout.splitlines())]
        zweige += [(name, sha, "origin") for name, sha in _remote_ticket_zweige(naht, nr, klon, streng=True)]
        for name, sha, quelle in zweige:
            ort = f"{quelle} {name} ({sha})"
            beleg = naht.git("merge-base", "--is-ancestor", sha, "origin/main",
                             cwd=klon, erlaubt=(0, 1, 128))
            warn = lesung_vollstaendig(beleg, f"Vorfahren-Test {ort}")
            if warn or beleg.returncode != 0:
                raise Abbruch(warn or "nicht in origin/main belegt")
    except (Abbruch, OSError, ValueError) as exc:
        nachlesen = subprocess.list2cmdline(["git", "-C", str(klon), "fetch", "origin"])
        raise Abbruch(f"ks-bau-Klon {klon}: {ort} nicht als gelandet lesbar: {exc}; "
                      f"origin/main kann veraltet sein: {nachlesen} (git fetch), dann wiederholen; "
                      "nichts geaendert") from exc


def ende_naht(naht, nr, *, lesend=False):
    """#6466: alte Ordner sichtbar machen (ende, #6533 ruhen); Abschluss-Entscheide bleiben im Kern."""
    from ticket_sitzung import PAPIER_PROJEKT
    from welle_merge import TICKET_REPO
    haupt = Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
    if not _pfad_steht(haupt / ".git"):
        return naht            # ohne kalter-stern-Hauptordner kein zusaetzlicher Git-Aufruf
    if _skript_weg(naht) != "ks-bau":
        return naht
    umleitung = _AltEndeNaht(naht)
    ziele = [z for z in worktrees(umleitung, lesend=lesend, nr=str(nr)) if z.nr == str(nr)
             # ks-bau-Ordner <nr> ohne Ticket-Zweig (HEAD los, fremder Zweig) zaehlt mit
             or (z.repo is not None and z.pfad.name == str(nr) and _pfad_steht(z.pfad))]
    alte = [z for z in ziele if z.repo is None]
    if not alte:
        return naht
    if not any(_pfad_steht(z.pfad) for z in alte):
        print(f"HINWEIS: Ticket #{nr}: alte Registrierung ohne Ordner; ks-bau-Weg unveraendert",
              file=sys.stderr)
        return naht
    if any(z.repo is not None for z in ziele):
        raise Abbruch(f"Ticket #{nr}: {len(ziele)} passende Worktrees; Ziel nicht eindeutig: "
                      + ", ".join(str(z.pfad) for z in ziele))
    _herkunft_pruefen(naht, haupt, TICKET_REPO)
    _ks_bau_zweige_gelandet(naht, nr)
    return umleitung


def ignorierte_dateien(naht, pfad):
    ergebnis = naht.git("ls-files", "--others", "--ignored", "--exclude-standard", "-z", cwd=pfad)
    warn = lesung_vollstaendig(ergebnis, f"ls-files --others --ignored {pfad}")
    if warn:
        raise LesungUnvollstaendig(warn)
    # ls-files liefert einzelne Dateien, keine eingeklappten Verzeichnisse.
    return _ignorierte_liste(naht, pfad, ergebnis.stdout)


def zu_ohne_wort(zustand, wort):
    """S1: Ticket war beim Lesen schon CLOSED und es gibt kein Hans-Wort (Pfad ohne Wort)."""
    return zustand == "CLOSED" and not wort


def ignorierte_halten(stellung, ignoriert, wort, sammel, zustand):
    """S4: eine unbekannte ignorierte Datei laesst den Ordner stehen (Urteil UNBEKANNT_BLEIBT).

    Gilt bei `aus` (Bestand, Entscheidung 9) und auf dem Pfad ohne Wort bei geschlossenem
    Ticket unabhaengig von der Tafel (B2); mit Wort bei an/semi gilt das Wort."""
    if stellung == "aus":
        return not loeschfreigabe(stellung, ignoriert, wort, sammel, zustand)
    return zu_ohne_wort(zustand, wort) and any(not bekannt for _, _, bekannt in ignoriert)


def loeschfreigabe(stellung, ignoriert, wort, sammel, zustand="OPEN"):
    """Bei an/semi gilt das Wort fuer die explizit gelisteten Sammel-Ziele.

    Ein Sammel-Wort ersetzt bei aus/unbekannt niemals das Einzelwort.

    Ohne Wort bei schon geschlossenem Ticket (S1) und Tafel an/semi: nur wenn alle ignorierten
    Dateien bekannt sind (S4), der Kern-Einbau B1 steht und O1 in der lesbaren Raeum-Liste
    auf raeumen steht; bei `aus` bleibt der Bestand ohne Gate.

    Dieselbe Entscheidung traegt Vorschau und Wirkung, damit eine Liste keine
    Loeschung verspricht, die Entscheidung 9 ohne Einzelwort nicht erlaubt.
    """
    if stellung != "aus" and zu_ohne_wort(zustand, wort):
        return (all(bekannt for _, _, bekannt in ignoriert) and kern_raeum_orte_eingebaut()
                and o1_raeumen_freigegeben())
    if stellung == "aus" and any(not bekannt for _, _, bekannt in ignoriert):
        return bool(wort) and not sammel
    return bool(wort) or stellung == "aus"


def halter_dateien(pfad, fehler):
    """Alle noch vorhandenen Dateien unter `pfad` ohne `.git` an der Wurzel; Lesefehler -> `fehler`."""
    wurzel = os.path.abspath(pfad)
    dateien = []
    for ordner, unter, namen in os.walk(langpfad(wurzel), onerror=lambda exc: fehler.append(f"Dateiliste: {exc}")):
        ordner = normalpfad(ordner)
        if norm(ordner) == norm(wurzel):
            unter[:] = [u for u in unter if u != ".git"]
            namen = [n for n in namen if n != ".git"]
        dateien.extend(os.path.join(ordner, n) for n in namen)
    return dateien


def prozess_halter(pfad, ps, eigene, h):
    """V3 (Messung `varianten_S1-S4.txt`): Prozesse mit cwd/exe unter dem Pfad sind Halter; cmdline-Treffer und
    alle Nachfahren eines Treffers zaehlen, wenn `open_files()` eine Datei unter dem Pfad nennt.

    Fehlerklassen: ein verschwundener Prozess (NoSuchProcess/Zombie) ist kein Halter und kein Messfehler;
    `AccessDenied` auf cwd/exe/cmdline (Router-Urteil Runde 2, E1): bei einem Prozess des EIGENEN Benutzers
    (gleicher `username()` wie `ende`, oder nicht lesbar) wird es als `h.nicht_lesbar_eigen`, bei einem
    ANDEREN Benutzer als `h.nicht_lesbar` gezaehlt; beides ist kein Messfehler (Halt-Protokoll #4343
    issuecomment-7688575678), die Meldung nennt beide Zahlen als "nur ueber Restart Manager geprueft" (der
    deckt offene Dateien systemweit ab, nicht aber ein Prozess-cwd). Jeder andere Fehler und jedes
    `AccessDenied` bei `open_files()` ist ein Messfehler."""
    basis = os.path.normcase(os.path.abspath(pfad)) + os.sep
    eigener_benutzer = []                       # [name] oder [None] (nicht lesbar); lazy, einmal gelesen
    eigen_ohne_recht = []

    def gleicher_benutzer(p):
        if not eigener_benutzer:
            try:
                eigener_benutzer.append(os.path.normcase(ps.Process(os.getpid()).username()))
            except (ps.Error, OSError):
                eigener_benutzer.append(None)
        try:
            name = os.path.normcase(p.username())
        except (ps.Error, OSError):
            return True                         # Benutzer nicht lesbar -> wie eigener Benutzer (zaehlt als nicht_lesbar_eigen, kein Messfehler)
        return eigener_benutzer[0] is None or name == eigener_benutzer[0]

    def unter(p):
        return bool(p) and (os.path.normcase(os.path.abspath(p)) + os.sep).startswith(basis)

    def name_von(pid):
        try:
            return ps.Process(pid).name()
        except (ps.Error, OSError):
            return "?"

    direkt, kandidaten = {}, set()
    for p in ps.process_iter():
        pid = None
        try:
            pid = p.pid
            if pid in eigene:
                continue
            nicht_lesbar = treffer_direkt = treffer_cmd = False
            for was, lesen in (("cwd", p.cwd), ("exe", p.exe), ("cmdline", p.cmdline)):
                try:
                    wert = lesen()
                except ps.AccessDenied:
                    nicht_lesbar = True
                    continue
                if was == "cmdline":
                    treffer_cmd = any(unter(a) for a in wert if a and (":" in a or a.startswith("/")))
                elif unter(wert):
                    treffer_direkt = True
            if nicht_lesbar:
                if gleicher_benutzer(p):
                    eigen_ohne_recht.append(pid)
                else:
                    h.nicht_lesbar += 1
            if treffer_direkt:
                direkt[pid] = name_von(pid)
            if treffer_direkt or treffer_cmd:
                kandidaten.add(pid)
                kandidaten.update(k.pid for k in p.children(recursive=True) if k.pid not in eigene)
        except (ps.NoSuchProcess, ps.ZombieProcess):
            continue
        except (ps.Error, OSError) as exc:
            h.fehler.append(f"Prozess {pid}: {exc}")
    h.nicht_lesbar_eigen += len(eigen_ohne_recht)
    for pid in sorted(kandidaten - eigene):
        try:
            if any(unter(f.path) for f in ps.Process(pid).open_files()):
                direkt[pid] = name_von(pid)
        except (ps.NoSuchProcess, ps.ZombieProcess):
            continue
        except (ps.Error, OSError) as exc:
            h.fehler.append(f"open_files PID {pid}: {exc}")
    h.treffer.extend(sorted(direkt.items()))


# Messung #4614, 2026-12-21, ks-fremd-probe/4934: RmRegisterResources ab 260
# Zeichen rc=29 (auch mit Praefix). Nur diese Dateien werden exklusiv lesend geprueft.
RESTART_MANAGER_PFADGRENZE = 260


def normalpfad(pfad):
    text = os.fspath(pfad)
    praefix = chr(92) * 2 + '?' + chr(92)
    if text.startswith(praefix + 'UNC' + chr(92)):
        return chr(92) * 2 + text[len(praefix) + 4:]
    return text.removeprefix(praefix)


def _langdatei_halter(pfad):
    """Exklusiv GENERIC_READ, nie Schreib-/Loeschzugriff; Handle sofort schliessen."""
    import ctypes
    from ctypes import wintypes
    dll = ctypes.WinDLL('kernel32', use_last_error=True)
    oeffnen = dll.CreateFileW
    oeffnen.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    oeffnen.restype = wintypes.HANDLE
    schliessen = dll.CloseHandle
    schliessen.argtypes = [wintypes.HANDLE]
    schliessen.restype = wintypes.BOOL
    handle = oeffnen(langpfad(pfad), 0x80000000, 0, None, 3, 0, None)
    if handle == ctypes.c_void_p(-1).value:
        fehler = ctypes.get_last_error()
        if fehler in (32, 33):
            return [(None, f'Prozess unbekannt: {pfad}')]
        if fehler in (2, 3):
            return []
        raise HalterFehler(f'Exklusiv-Lesung {pfad}: Windows-Fehler {fehler}')
    if not schliessen(handle):
        raise HalterFehler(f'CloseHandle {pfad}: Windows-Fehler {ctypes.get_last_error()}')
    return []


def restart_manager_halter(api, dateien):
    """Restart-Manager-Lesung ueber `dateien`, Rueckgabe [(pid, name)].

    Rueckgabewerte (Messung `rm_tree.py`): `RmGetList` 0 = kein Halter; 234 (`ERROR_MORE_DATA`) -> mit dem
    gemeldeten Bedarf nachfassen und den ZWEITEN Rueckgabewert pruefen (muss 0 sein); jeder andere Wert,
    auch bei der Registrierung, ist `HalterFehler` (= "nicht bestimmbar"). Die Sitzung wird immer beendet."""
    treffer_lang = []
    kurz = []
    for datei in dateien:
        datei = normalpfad(datei)
        if len(datei) >= RESTART_MANAGER_PFADGRENZE:
            treffer_lang.extend(_langdatei_halter(datei))
        else:
            kurz.append(datei)
    dateien = kurz
    if not dateien:
        return treffer_lang
    sitzung = api.start()
    try:
        rc = api.registrieren(sitzung, dateien)
        if rc != 0:
            raise HalterFehler(f"Registrierung rc={rc}")
        rc, bedarf, _ = api.liste(sitzung, 0)
        if rc == 0:
            return treffer_lang
        if rc != 234:
            raise HalterFehler(f"RmGetList rc={rc}")
        rc, _, treffer = api.liste(sitzung, bedarf)
        if rc != 0:
            raise HalterFehler(f"RmGetList (Nachfassen) rc={rc}")
        return treffer_lang + list(treffer)
    finally:
        api.ende(sitzung)


class _RmWindows:
    """Windows-Restart-Manager (rstrtmgr.dll) per ctypes; Struktur wie in `rm_tree.py` gemessen."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._c, self._w = ctypes, wintypes
        self._dll = ctypes.WinDLL("rstrtmgr")

        class FT(ctypes.Structure):
            _fields_ = [("l", wintypes.DWORD), ("h", wintypes.DWORD)]

        class UP(ctypes.Structure):
            _fields_ = [("dwProcessId", wintypes.DWORD), ("ProcessStartTime", FT)]

        class RPI(ctypes.Structure):
            _fields_ = [("Process", UP), ("strAppName", ctypes.c_wchar * 256),
                        ("strServiceShortName", ctypes.c_wchar * 64), ("ApplicationType", ctypes.c_int),
                        ("AppStatus", wintypes.ULONG), ("TSSessionId", wintypes.DWORD),
                        ("bRestartable", wintypes.BOOL)]
        self._rpi = RPI

    def start(self):
        sitzung, schluessel = self._w.DWORD(), self._c.create_unicode_buffer(33)
        rc = self._dll.RmStartSession(self._c.byref(sitzung), 0, schluessel)
        if rc != 0:
            raise HalterFehler(f"RmStartSession rc={rc}")
        return sitzung

    def registrieren(self, sitzung, dateien):
        feld = (self._c.c_wchar_p * len(dateien))(*dateien)
        return self._dll.RmRegisterResources(sitzung, len(dateien), feld, 0, None, 0, None)

    def liste(self, sitzung, kapazitaet):
        c, w = self._c, self._w
        bedarf, n, grund = w.UINT(), w.UINT(kapazitaet), w.DWORD()
        puffer = (self._rpi * kapazitaet)() if kapazitaet else None
        rc = self._dll.RmGetList(sitzung, c.byref(bedarf), c.byref(n), puffer, c.byref(grund))
        treffer = [(puffer[i].Process.dwProcessId, puffer[i].strAppName) for i in range(n.value)] if puffer else []
        return rc, bedarf.value, treffer

    def ende(self, sitzung):
        self._dll.RmEndSession(sitzung)


def halter_lesen(naht, pfad):
    """Nur lesend. Ein unerwarteter Fehler der Messung ist ein Messfehler (kein Abbruch von `ende`, keine
    Entwarnung): er steht im Befund als "nicht bestimmbar"."""
    try:
        return naht.halter_messen(pfad)
    except Exception as exc:  # noqa: BLE001 - Systemgrenze; der Fehler wird Befund, nie still verschluckt
        return HalterBefund(fehler=[f"Messung abgebrochen: {type(exc).__name__}: {exc}"])


def halter_text(h):
    teile = []
    if h.treffer:
        teile.append("Halter: " + ", ".join(f"PID {pid} {name}" for pid, name in h.treffer))
    if h.fehler:
        teile.append("Halter nicht bestimmbar (" + "; ".join(h.fehler) + ")")
    if not teile:
        teile.append("kein Halter gefunden")
    if halter_zusatz(h):
        teile.append(halter_zusatz(h))
    return " · ".join(teile)


def halter_zusatz(h):
    """Zahlen der Prozesse ohne Leserecht (eigene und fremde), die nur der Restart Manager prueft."""
    if h.nicht_lesbar_eigen and h.nicht_lesbar:
        return (f"{h.nicht_lesbar_eigen} eigene und {h.nicht_lesbar} fremde Prozesse ohne Leserecht "
                f"nur ueber Restart Manager geprueft")
    if h.nicht_lesbar_eigen:
        return f"{h.nicht_lesbar_eigen} eigene Prozesse ohne Leserecht nur ueber Restart Manager geprueft"
    if h.nicht_lesbar:
        return f"{h.nicht_lesbar} Prozesse anderer Benutzer nur ueber Restart Manager geprueft"
    return ""


def halter_nach_fehler(naht, nr, pfad, fehlertext):
    """Meldung nach gescheitertem `rm` bei noch vorhandenem Ordner (beide Wege: Exit 0 und Ordner noch da,
    Exit!=0). Je nach Git-Registrierung nach dem Fehlschlag (`git worktree list`)."""
    h = halter_lesen(naht, pfad)
    try:
        registriert = any(norm(z.pfad) == norm(pfad) for z in worktrees(naht, nr=str(nr)))   # `nr`: Alt-Ticket bricht bei unlesbarem Klon nicht ab (cr-4)
    except (Abbruch, OSError) as exc:
        registriert, h.fehler = None, [*h.fehler, f"Registrierung nicht lesbar: {exc}"]
    if registriert is not True:
        zusatz = "" if registriert is False else " (Registrierung nicht bestimmbar)"
        return (f"Rest ohne Registrierung (GL39-P1 geparkt): die Sitzung prueft den Ordner selbst{zusatz}; "
                f"{halter_text(h)} · Handgriff nur, wenn geloescht werden muss: "
                f"python scripts/halte_tafel.py handgriff --ticket {nr} "
                '--handgriff "Loeschen freigeben: <Ordner>" --vorbereitet "<Pruefergebnis>" '
                '--warum "Rest ohne Registrierung" --fester-halt loeschung')
    if h.treffer:
        return f"Rest-Ordner, {halter_text(h)} · erneut `ende`, sobald die Halter weg sind"
    if h.fehler:
        return f"Rest-Ordner, {halter_text(h)} · nichts geaendert; Die Sitzung prueft selbst; Handgriff nur zum Loeschen"
    return (f"Rest-Ordner, {halter_text(h)}, `rm` scheitert erneut ({fehlertext}) · wiederholtes `ende` aendert "
            "nichts: Befund ueber `scripts/befunde.py`, Die Sitzung prueft selbst; Handgriff nur zum Loeschen")


def ursache_text(b):
    """GL-39 E4: die in `b.unsauber` gespeicherte Ursache fuer den Fernweg (Vorschau und ablehnender Wirkpfad):
    bei verweigerter Rest-Erkennung die Zeile "Rest-Zustand nicht angenommen: <Grund>", sonst die ersten Zeilen."""
    zeilen = (b.unsauber or "").rstrip().splitlines()
    grund = [z for z in zeilen if z.startswith("Rest-Zustand nicht angenommen:")]
    return (" · " + " | ".join(grund or zeilen[:5])) if zeilen else ""


def rest_klassifizieren(naht, ziel, eintraege):
    """GL-39 N2, nur lesend: `eintraege` = [(XY, Pfad)] aus `git status --porcelain`. None = kein Rest-Kandidat
    (ein Eintrag ist weder ` D` noch ein bekanntes, im Zweig fehlendes `??`); ("ungesichert", Grund) = Kandidat,
    aber unbelegt (unbekannte ignorierte Datei, A1); ("rest", [` D`-Pfade], ignorierte) = Rest-Zustand."""
    geloescht, unversioniert = [], []
    for xy, pfad in eintraege:
        if xy == " D":
            geloescht.append(pfad)
        elif xy == "??" and not pfad.startswith('"'):
            unversioniert.append(pfad.rstrip("/"))
        else:
            return None
    if not geloescht:
        return None
    for p in unversioniert:
        if not naht.bekannt(p):
            return None
        if naht.git("ls-tree", "-r", "--name-only", ziel.zweig, "--", p, cwd=ziel.pfad).stdout.strip():
            return None
    # A1: ignorierte Dateien sind in `git status` unsichtbar; eine unbekannte verhindert die Erkennung.
    ign = ignorierte_dateien(naht, ziel.pfad)
    unbekannt = [p for p, _, bekannt in ign if not bekannt]
    if unbekannt:
        return "ungesichert", f"unbekannte ignorierte Datei(en): {', '.join(unbekannt[:5])}"
    return "rest", geloescht, ign


def rest_frisch_lesen(naht, ziel):
    """GL-39 E3: unmittelbar vor `git restore` den Status NEU lesen (`-z`: echte Pfade, ohne Quoting) und die volle
    Rest-Bedingung erneut pruefen. Rueckgabe ([` D`-Pfade], None) oder (None, Grund); jeder Lesefehler oder jede
    Abweichung = kein Restore. E3 (#4614): stderr-Warnung der Beleg-Lesung ist "Lesung unvollständig"."""
    try:
        ergebnis = naht.git("status", "--porcelain", "--untracked-files=all", "-z", cwd=ziel.pfad)
        warn = lesung_vollstaendig(ergebnis, f"status {ziel.pfad}")
        if warn:
            return None, f"Lesung unvollständig: {warn}"
        roh = ergebnis.stdout
        felder = [f for f in roh.split("\0") if f]
        klass = rest_klassifizieren(naht, ziel, [(f[:2], f[3:]) for f in felder])
    except LesungUnvollstaendig as exc:
        return None, f"Lesung unvollständig: {exc}"
    except (Abbruch, OSError) as exc:
        return None, f"Status nicht lesbar ({exc})"
    if klass is None:
        return None, "Status hat sich seit der Erkennung geaendert (kein reiner Rest mehr)"
    if klass[0] != "rest":
        return None, klass[1]
    return klass[1], None


def rest_wiederherstellen(naht, ziel, pfade):
    """Nur die frisch gelesenen ` D`-Pfade (NUL-getrennt ueber eine Wegwerf-Datei im Temp-Ordner, keine
    Kommandozeilen-Laenge; `--literal-pathspecs`: kein Glob/Magic). Loescht nichts, schreibt Commit-Inhalt zurueck."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pathspec") as datei:
        datei.write("\0".join(pfade).encode("utf-8") + b"\0")
        name = datei.name
    try:
        naht.git("--literal-pathspecs", "restore", "--source=HEAD", "--worktree",
                 f"--pathspec-from-file={name}", "--pathspec-file-nul", cwd=ziel.pfad)
    finally:
        os.unlink(name)


def _ordner_ohne_sitzung(naht, pfad, beleg=None):
    """Nur lesend: None = keine arbeitende Sitzung und kein lebendes Terminal im Ordner; sonst der Grund (Sitzung,
    Terminal oder "nicht lesbar" = fail-closed). Gemeinsam fuer Rest-Erkennung (N2) und Verknuepfungs-Erkennung (N6).
    `beleg` (M1, #4614) ist der begruendete lokale Beleg des Ordners aus dem Loesch-Weg von
    `ende`; ohne ihn behalten die anderen Aufrufer ihr Verhalten (kein Selektor-Fallback)."""
    sitzung, lese_grund = _stand_im_ordner(naht, [pfad],
                                           belege=None if beleg is None else {norm(pfad): beleg})
    if lese_grund is not None:
        return f"Sitzungs-Lesung nicht moeglich ({lese_grund})"
    if sitzung is not None:
        return f"Sitzung {sitzung.get('orcaSessionId')} arbeitet (Zustand {sitzung.get('state')})"
    terminal_lesen = getattr(naht, "terminale_im", None)
    if terminal_lesen is None:
        return "Terminal-Lesung nicht moeglich (Naht ohne Terminal-Lesung)"
    try:
        terminale = (terminal_lesen(pfad) if beleg is None
                     else terminal_lesen(pfad, lokaler_beleg=beleg))
    except (Abbruch, OSError) as exc:
        return f"Terminal-Lesung nicht moeglich ({exc})"
    if terminale:
        return f"{len(terminale)} lebendes Terminal im Ordner"
    return None


def rest_pruefen(naht, ziel, zustand, status):
    """GL-39 N2, nur lesend: ist `status` ein Rest-Zustand? Rueckgabe None = kein Rest-Kandidat (Urteil bleibt
    "ungesichert" wie bisher); (REST_URTEIL, n, ignorierte, zusatz) = Rest, n = Zahl der ` D`-Eintraege, zusatz = Hinweis auf nur ueber den Restart Manager gepruefte, unlesbare Prozesse (eigene und fremde Benutzer) (oder ""); ("ungesichert",
    grund, []) = Kandidat, aber nicht belegbar (fail-closed, Grund wird genannt).

    Kandidat nur, wenn das Ticket CLOSED ist und JEDER Eintrag ` D` (mindestens einer) oder ein `??` ist, das
    `naht.bekannt()` bejaht und im Zweig nicht vorkommt. Gelandet (Vorfahr von origin/main) und registriert
    sind die Aufrufer-Bedingungen: `pruefen` kommt nach dem Vorfahr-Beleg, `ziel` stammt aus `git worktree
    list`. Reihenfolge (billig vor teuer): Status/ls-tree, ignorierte Dateien (A1), Sitzungen, Halter."""
    if zustand != "CLOSED":
        return None
    eintraege = [(z[:2], z[3:]) for z in status.splitlines() if z.strip()]
    try:
        klass = rest_klassifizieren(naht, ziel, eintraege)
        if klass is None:
            return None
        if klass[0] == "ungesichert":
            return "ungesichert", klass[1], [], ""
        geloescht, ign = len(klass[1]), klass[2]
        # Sitzungs-/Terminal-Lesung auch im Lesepfad (Vorschau): nicht lesbar -> nicht erkannt (fail-closed).
        grund = _ordner_ohne_sitzung(naht, ziel.pfad)
        if grund is not None:
            return "ungesichert", grund, [], ""
    except LesungUnvollstaendig as exc:
        return "ungesichert", f"Lesung unvollständig: {exc}", [], ""
    except (Abbruch, OSError) as exc:
        return "ungesichert", f"Lesung nicht moeglich ({exc})", [], ""
    h = halter_lesen(naht, ziel.pfad)
    if h.treffer or h.fehler:
        return "ungesichert", halter_text(h), [], ""
    zusatz = halter_zusatz(h)
    return REST_URTEIL, geloescht, ign, zusatz


def ordner_fehlt_text(nr):
    """GL-39 N6: benannter Abbruch statt rohem OSError, wenn die Registrierung steht (prunable) und der Ordner fehlt."""
    return ("Ordner fehlt auf der Platte, Registrierung steht noch (prunable); nichts geändert · "
            "Registrierung selbst prüfen (git worktree list, Ordner ansehen); Handgriff nur zum Löschen: "
            f"python scripts/halte_tafel.py handgriff --ticket {nr} "
            '--handgriff "Loeschen freigeben: <Ordner>" --vorbereitet "<Pruefergebnis>" '
            '--warum "Ordner fehlt, Registrierung steht" --fester-halt loeschung')


def verknuepfung_registrierung(naht, ziel):
    """GL-39 N6, nur lesend: die Registrierung `<haupt>/.git/worktrees/<name>`, deren `gitdir` (relativ gegen die
    Registrierung aufgeloest, normiert) EXAKT auf `<ordner>/.git` zeigt. Rueckgabe (Pfad, None) oder (None, Grund);
    kein Treffer, mehrere Treffer oder ein Lesefehler = fail-closed. Gesucht wird ueber alle Registrierungen statt
    ueber den Ordnernamen (Git haengt bei gleichen Namen Zahlen an); ein gleicher Name mit anderem Pfad trifft nicht."""
    try:
        common = naht.git("rev-parse", "--path-format=absolute", "--git-common-dir", **steuer_cwd(ziel)).stdout.strip()
        if not common:
            return None, "Git-Verzeichnis nicht lesbar (leere Antwort)"
        erwartet = norm(ziel.pfad / ".git")
        treffer = []
        wurzel = Path(common) / "worktrees"
        for eintrag in sorted(wurzel.iterdir()):
            datei = eintrag / "gitdir"
            if not datei.is_file():
                continue
            zeile = datei.read_text(encoding="utf-8").strip()
            if zeile and norm(eintrag / zeile) == erwartet:   # absolute `zeile` ersetzt den Anfang beim `/`-Operator
                treffer.append(eintrag)
    except (Abbruch, OSError) as exc:
        return None, f"Registrierung nicht lesbar ({exc})"
    if len(treffer) != 1:
        return None, (f"keine eindeutige Registrierung fuer {ziel.pfad / '.git'} "
                      f"({len(treffer)} Treffer; fremder oder fehlender Eintrag)")
    return treffer[0], None


def verknuepfung_pruefen(naht, ziel, zustand):
    """GL-39 N6, nur lesend, VOR jedem `git status` im Ordner. Rueckgabe None = kein Fall (Ordner nicht prunable);
    ("ungesichert", Grund, "") = Kandidat, aber nicht belegbar; (VERKNUEPFUNG_URTEIL, Registrierung, Halter-Zusatz).

    Fall nur, wenn alle gelten: `prunable` + Ordner da + `<ordner>/.git` fehlt + gitdir der Registrierung passt exakt
    + Ticket CLOSED (Zweig gelandet ist Bedingung des Aufrufers) + keine Sitzung/Terminal + kein Halter. `prunable`
    trennt "Ordner weg" und "Verknuepfung weg" nicht; deshalb wird der Ordner hier eigens geprueft."""
    if not ziel.prunable:
        return None
    if not ziel.pfad.is_dir():
        raise Abbruch(ordner_fehlt_text(ziel.nr))
    if (ziel.pfad / ".git").exists():
        return "ungesichert", ".git-Datei existiert schon, Registrierung gilt trotzdem als prunable; nichts geschrieben", ""
    registrierung, grund = verknuepfung_registrierung(naht, ziel)
    if grund is not None:
        return "ungesichert", grund, ""
    if zustand != "CLOSED":
        return "ungesichert", "Ticket nicht geschlossen; Verknuepfung wird nicht hergestellt", ""
    try:
        grund = _ordner_ohne_sitzung(naht, ziel.pfad)
    except (Abbruch, OSError) as exc:
        grund = f"Lesung nicht moeglich ({exc})"
    if grund is not None:
        return "ungesichert", grund, ""
    h = halter_lesen(naht, ziel.pfad)
    if h.treffer or h.fehler:
        return "ungesichert", halter_text(h), ""
    return VERKNUEPFUNG_URTEIL, registrierung, halter_zusatz(h)


def _eigene_git_datei_entfernen(git_datei):
    """Rueckbau der von `verknuepfung_herstellen` selbst und eben angelegten, nicht versionierten Datei."""
    try:
        git_datei.unlink()
        return ""
    except OSError as exc:
        return f" · Handgriff: {git_datei} von Hand entfernen ({exc})"


def verknuepfung_herstellen(naht, ziel, registrierung):
    """GL-39 N6, einzige Schreibstelle: gezielt NUR `<ordner>/.git` (eine Zeile `gitdir: <Registrierung>`), kein
    `git worktree repair`, kein `prune`, kein Ueberschreiben (exklusives Anlegen). Pfadform wie von Git angelegt:
    relativ vom Ordner zur Registrierung bei `worktree.useRelativePaths=true`, sonst absolut (Quelle: Plan GL39-N6,
    gemessen an einem bestehenden Ticket-Ordner; Fall 21 belegt beide Formen am echten Git). Danach frische
    Nachpruefung (`rev-parse --show-toplevel` = Ordner und `status --porcelain` Exit 0); schlaegt sie fehl, wird die
    eigene Datei wieder entfernt. Jede Abweichung wirft `Abbruch`; es folgt weder `restore` noch `rm`."""
    ordner = ziel.pfad
    git_datei = ordner / ".git"
    if not ordner.is_dir():
        raise Abbruch(ordner_fehlt_text(ziel.nr))
    try:
        einstellung = naht.git("config", "--get", "worktree.useRelativePaths", erlaubt=(0, 1), **steuer_cwd(ziel)).stdout.strip().lower()
    except (Abbruch, OSError) as exc:
        raise Abbruch(f"Verknüpfung nicht hergestellt: Git-Einstellung worktree.useRelativePaths nicht lesbar "
                      f"({exc}); nichts geschrieben") from exc
    ziel_text = registrierung.as_posix()
    if einstellung == "true":
        try:
            ziel_text = Path(os.path.relpath(registrierung, ordner)).as_posix()
        except ValueError:
            pass        # anderes Laufwerk: relativ gibt es nicht, Git selbst schreibt dort absolut
    angelegt = False
    try:
        with open(git_datei, "x", encoding="utf-8", newline="\n") as datei:
            angelegt = True
            datei.write(f"gitdir: {ziel_text}\n")
    except FileExistsError as exc:
        raise Abbruch(".git-Datei ist inzwischen da; nichts geschrieben, nichts überschrieben") from exc
    except OSError as exc:
        rest = _eigene_git_datei_entfernen(git_datei) if angelegt else ""
        raise Abbruch(f"Verknüpfung nicht geschrieben ({exc}); nichts wiederhergestellt, nichts gelöscht{rest}") from exc
    fehler = None
    try:
        oben = naht.git("rev-parse", "--show-toplevel", cwd=ordner).stdout.strip()
        if norm(oben) != norm(ordner):
            fehler = f"rev-parse --show-toplevel liefert {oben}, erwartet {ordner}"
        else:
            naht.git("status", "--porcelain", cwd=ordner)
    except (Abbruch, OSError) as exc:
        fehler = str(exc)
    if fehler is not None:
        rest = _eigene_git_datei_entfernen(git_datei)
        raise Abbruch(f"Verknüpfung nach dem Schreiben nicht bestätigt ({fehler}); Verknüpfung wieder entfernt; "
                      f"nichts wiederhergestellt, nichts gelöscht{rest}")


def urteil_text(b):
    if b.urteil == VERKNUEPFUNG_URTEIL:
        text = ("Verknüpfung fehlt, wird beim Wirklauf hergestellt (`.git`-Datei im Ordner); "
                "danach Rest-Weg (Wiederherstellung, dann Löschung)")
        text = f"{text} · {b.rest_zusatz}" if b.rest_zusatz else text
    elif b.urteil == REST_URTEIL:
        text = f"Rest-Zustand erkannt, Wiederherstellung von {b.rest_dateien} Dateien beim Wirklauf"
        text = f"{text} · {b.rest_zusatz}" if b.rest_zusatz else text
    elif b.rest_werkstueck and b.urteil == "raeumbar":
        text = "Rest ohne Git-Verknüpfung, räumbar beim Wirklauf"
        text = f"{text} · {b.rest_zusatz}" if b.rest_zusatz else text
    else:
        text = b.urteil
    return f"{text} · {b.werkstueck_zweig}" if b.werkstueck_zweig else text


def hauptplan_gelandet(naht, nr):
    """Pfad eines Hauptplans im Vorhaben-Ordner `<bereich>/<nr>-…/` auf `origin/main` des Papier-Repos, sonst None.

    Hauptplan: `BAUPLAN_*.md` ohne Kopf-Feld `Hauptplan:` und ohne "entfällt, Stufe klein" in der Ziel-Karte.
    Gelesen nach frischem Abruf; Abruf, Liste oder Datei nicht lesbar: Abbruch."""
    import gate_vorflug
    from papier_pfade import VORHABEN_ROOT
    from ticket_sitzung import PAPIER_PROJEKT
    papier = Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
    naht.git("fetch", "origin", cwd=papier)
    liste = naht.git("ls-tree", "-r", "-z", "--name-only", "origin/main", "--", VORHABEN_ROOT, cwd=papier)
    warn = lesung_vollstaendig(liste, "ls-tree origin/main " + VORHABEN_ROOT)
    pfade = [p for p in liste.stdout.split("\0") if p]
    if warn or not pfade:
        raise Abbruch(f"Plan-Ordner {VORHABEN_ROOT} auf origin/main nicht lesbar: {warn or 'keine Dateien'}")
    muster = re.compile(re.escape(VORHABEN_ROOT) + r"/[^/]+/%d-[^/]*/(?:[^/]+/)*BAUPLAN_[^/]*\.md" % int(nr))
    for pfad in pfade:
        if not muster.fullmatch(pfad):
            continue
        datei = naht.git("show", "origin/main:" + pfad, cwd=papier)
        warn = lesung_vollstaendig(datei, "show origin/main:" + pfad)
        if warn or not datei.stdout.strip():
            raise Abbruch(f"Bauplan {pfad} nicht lesbar: {warn or 'leer'}")
        sauber = gate_vorflug._HTML_KOMMENTAR_RE.sub("", gate_vorflug._text_ohne_code_fences(datei.stdout))
        kopf = sauber.split("\n## ", 1)[0]
        if any("**Hauptplan:**" in z and not z.lstrip().startswith(">") for z in kopf.split("\n")):
            continue
        karte = gate_vorflug._ziel_karte_block(sauber)
        if karte is not None and gate_vorflug._STUFE_KLEIN_RE.search(karte):
            continue
        return pfad
    return None


def initiative_grund(naht, nr):
    """Warum Ticket `nr` eine Initiative ist (dann braucht Schliessen immer Hans' Wort), sonst None.
    (a) traegt `rolle:planer`; direkt unter einem Planer: (b) hat Unter-Tickets, (c) Hauptplan ist gelandet."""
    repo = naht.bau_repo().casefold()

    def lesen(nummer):
        daten = json.loads(naht.gh("issue", "view", str(nummer), "--json", "number,state,parent,labels,subIssues"))
        if daten["number"] != nummer:
            raise ValueError(f"Ticket #{nummer}: Antwort nennt eine andere Nummer")
        return daten

    ticket = lesen(int(nr))
    if "rolle:planer" in _github_labels(ticket):
        return "es ist ein Planer (Marke rolle:planer)"
    if ticket["parent"] is None:
        return None
    eltern = _github_verweis(ticket["parent"], repo)
    if "rolle:planer" not in _github_labels(lesen(eltern)):
        return None
    kinder = ticket["subIssues"]["totalCount"]
    if type(kinder) is not int or kinder < 0:
        raise ValueError(f"Ticket #{nr}: Zahl der Unter-Tickets unlesbar")
    if kinder:
        return f"direkt unter Planer #{eltern}, mit {kinder} Unter-Ticket(s)"
    plan = hauptplan_gelandet(naht, nr)
    return None if plan is None else f"direkt unter Planer #{eltern}, Hauptplan gelandet: {plan}"


def ohne_wort_pruefen(naht, nr, herkunft):
    """#6418 AB-3: darf ein offenes Ticket ohne Hans' Einzelwort geschlossen werden? Sonst Abbruch vor jeder Wirkung.

    Aufruf NUR bei wirkendem Lauf, Ticket OPEN, ohne Hans-Wort, Stellung nicht `an`. Erst Initiative (gilt vor jeder
    Stellung), dann - ausser bei einer Zeile am Ticket selbst - der Eintrag auf einer Abnahme-Seite."""
    mit_wort = f'`ende --ticket {nr} --hans-wort "<Wortlaut>"`'
    try:
        grund = initiative_grund(naht, nr)
        eintrag = None if grund is not None or herkunft == "Ticket" else naht.abnahme_eintrag(nr)
    except Exception as exc:  # jeder Lesefehler haelt das Ticket offen, nie "keine Initiative"/"eingetragen"
        raise Abbruch(f"#{nr}: Schließen ohne Hans' Wort nicht prüfbar ({exc}); nichts geschlossen oder geraeumt. "
                      f"Nächster Schritt: Lesefehler beheben und wiederholen, oder mit Hans' Wort {mit_wort}") from exc
    if grund is not None:
        raise Abbruch(f"#{nr} ist eine Initiative: {grund}. Schließen braucht Hans' Wort; nichts geschlossen oder "
                      f"geraeumt. Nächster Schritt: {mit_wort}")
    if herkunft == "Ticket" or (eintrag is not None and eintrag["herkunft_aktuell"] and eintrag["bilanz_gleich"]):
        return
    seite = herkunft.removeprefix("Planer #") if herkunft.startswith("Planer #") else "<seite>"
    lage = ("steht auf keiner Abnahme-Seite als „neu“ oder „abgenommen“" if eintrag is None else
            f"steht auf Seite {eintrag['seite']}.md nicht mit dem jüngsten Abschluss-Stand")
    raise Abbruch(f"#{nr} {lage}; ohne Hans' Wort wird nicht geschlossen oder geraeumt. Nächster Schritt: "
                  f'`python scripts/abnahme_seite.py eintragen {nr} --seite {seite} --bereich "<Name>" '
                  '--satz "<Satz>" --ziel "ja|teils · <Grund>|nicht geprüft"`, dann `ende` wiederholen')


def abschluss_stellung(naht, nr, zustand):
    """(stellung, herkunft) von `abschluss` MIT der Planer-Stufe (#6418 AB-3) fuer einen wirkenden Lauf ohne Hans' Wort,
    offen wie geschlossen: Fortsetzen gilt dieselbe Stellung wie Schliessen. Alle anderen Wege (`naht.stellung`) lesen
    wie zuvor Ticket und Tafel; ein Lesefehler der Eltern-Kette haelt sie nicht auf. Hier haelt er alles an.

    Ein schon GESCHLOSSENES Ticket unter Planer `aus` kommt als `an` zurueck: Ohne Wort ist dann nur noch das Loeschen
    offen, und dafuer gilt die O1-Schranke (`loeschfreigabe`). `aus` vom Ticket oder von der Tafel bleibt `aus`."""
    try:
        st, herkunft = naht.stellung(nr, planer=True)
    except Abbruch as exc:
        raise Abbruch(f"#{nr}: {exc}; nichts geschlossen oder geraeumt. Nächster Schritt: Lesefehler beheben und "
                      f'wiederholen, oder mit Hans\' Wort `ende --ticket {nr} --hans-wort "<Wortlaut>"`') from exc
    if zustand == "CLOSED" and st == "aus" and herkunft.startswith("Planer #"):
        st = "an"
    return st, herkunft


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
    # Nur ein solcher Lauf kann ohne Hans' Wort schliessen oder fortsetzen (Sammel-Laeufe ueberspringen offene Tickets
    # in `beenden`). Nur er liest die Planer-Stufe, nach dem Zustand; alle anderen Wege in der bisherigen Reihenfolge.
    kann_ohne_wort = not lesend and not wort and not sammel
    if not kann_ohne_wort:
        st, herkunft = naht.stellung(nr)
    zustand = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
    if zustand not in ("OPEN", "CLOSED"):
        raise Abbruch(f"Ticket #{nr}: ungueltiger Zustand {zustand}")
    ohne_wort = kann_ohne_wort and zustand == "OPEN"
    if kann_ohne_wort:
        st, herkunft = abschluss_stellung(naht, nr, zustand)
    try:
        doppelt = zweiter_code_ordner(naht, nr)
    except PfadUnlesbar as exc:
        if not sammel:
            raise
        doppelt = str(exc)
    if doppelt:
        if not sammel:
            raise Abbruch(doppelt)
        # Sammel-Lauf: nur dieses Ticket ist unklar - listen, nie raeumen, uebrige weiter pruefen.
        return Befund(ziel, "ungesichert", zustand, st, herkunft, unsauber=doppelt + "\n")
    # Halt 8: nur ein OPEN-Ticket wird geschlossen; ein schon geschlossenes braucht kein Wort (B2).
    if not lesend and st == "an" and not wort and zustand == "OPEN":
        raise Abbruch("Schließen braucht Hans' Wort")
    if ohne_wort and st != "an":
        ohne_wort_pruefen(naht, nr, herkunft)
    if not lesend:
        naht.git("fetch", "origin", **steuer_cwd(ziel))
    ancestor = naht.git("merge-base", "--is-ancestor", ziel.zweig, "origin/main", erlaubt=(0, 1), **steuer_cwd(ziel))
    warn = lesung_vollstaendig(ancestor, f"merge-base --is-ancestor {ziel.zweig} origin/main")
    if warn:
        return Befund(ziel, "ungesichert", zustand, st, herkunft,
                      unsauber=f"Lesung unvollständig: {warn}\n")
    if ancestor.returncode == 1:
        return Befund(ziel, "ungelandet", zustand, st, herkunft)
    # GL-39 N6: fehlt dem registrierten Rest-Ordner die `.git`-Datei, wuerde `git status` hier mit Exit 128 sterben;
    # die Erkennung kommt deshalb davor und liest den Ordner nicht mit Git.
    verknuepfung = verknuepfung_pruefen(naht, ziel, zustand)
    if verknuepfung is not None:
        art, wert, zusatz = verknuepfung
        if art == VERKNUEPFUNG_URTEIL:
            if nr == "1831" and (lesend or not wort):
                return werkstuecke_pruefen(
                    naht, Befund(ziel, "Fremd-Werkstueck", zustand, st, herkunft),
                    wort, lesend, sammel, repo_wurzeln)
            b = Befund(ziel, VERKNUEPFUNG_URTEIL, zustand, st, herkunft, rest_zusatz=zusatz, verknuepfung=wert)
            return werkstuecke_pruefen(naht, b, wort, lesend, sammel, repo_wurzeln)
        return Befund(ziel, "ungesichert", zustand, st, herkunft, unsauber=f"Verknüpfung nicht belegt: {wert}\n")
    status_ergebnis = naht.git("status", "--porcelain", "--untracked-files=all", cwd=ziel.pfad)
    warn = lesung_vollstaendig(status_ergebnis, f"status {ziel.pfad}")
    if warn:
        return Befund(ziel, "ungesichert", zustand, st, herkunft,
                      unsauber=f"Lesung unvollständig: {warn}\n")
    status = status_ergebnis.stdout
    if status.strip():
        rest = rest_pruefen(naht, ziel, zustand, status)
        if rest is None:
            return Befund(ziel, "ungesichert", zustand, st, herkunft, unsauber=status)
        art, wert, rest_ign, rest_zusatz = rest
        if art == REST_URTEIL:
            # Schutzregeln (Fremd-Werkstueck 1831, Werkstuecke) gelten vor dem Rest-Urteil, nie dahinter.
            if nr == "1831" and (lesend or not wort):
                return werkstuecke_pruefen(
                    naht, Befund(ziel, "Fremd-Werkstueck", zustand, st, herkunft, rest_ign),
                    wort, lesend, sammel, repo_wurzeln)
            b = Befund(ziel, REST_URTEIL, zustand, st, herkunft, rest_ign, rest_dateien=wert,
                       rest_zusatz=rest_zusatz)
            b = werkstuecke_pruefen(naht, b, wort, lesend, sammel, repo_wurzeln)
            return b
        return Befund(ziel, "ungesichert", zustand, st, herkunft,
                      unsauber=f"{status.rstrip()}\nRest-Zustand nicht angenommen: {wert}\n")
    try:
        ign = ignorierte_dateien(naht, ziel.pfad)
    except LesungUnvollstaendig as exc:
        return Befund(ziel, "ungesichert", zustand, st, herkunft,
                      unsauber=f"Lesung unvollständig: {exc}\n")
    # Fremd-Werkstueck 1831 bleibt ausdruecklich Einzel-Entscheid, nie Sammel-Raeumung.
    urteil = "Fremd-Werkstueck" if nr == "1831" and (lesend or not wort) else "raeumbar"
    if urteil == "raeumbar" and sammel and zustand == "OPEN":
        urteil = "raeumbar-offen"
    if urteil == "raeumbar" and ignorierte_halten(st, ign, wort, sammel, zustand):
        urteil = UNBEKANNT_BLEIBT
    b = Befund(ziel, urteil, zustand, st, herkunft, ign)
    return werkstuecke_pruefen(naht, b, wort, lesend, sammel, repo_wurzeln)


def orca_listen_zahlen(daten):
    """Diagnose an der Orca-JSON-Grenze; auch kaputte Metadaten werfen nie."""
    try:
        geliefert = len(daten["worktrees"]) if isinstance(daten.get("worktrees"), list) else "unbekannt"
        gesamt = daten.get("totalCount")
        if type(gesamt) not in (int, float):
            gesamt = "unbekannt"
        return f" ({geliefert} von {gesamt} Ordnern geliefert)"
    except Exception:  # Reine Diagnose darf den eigentlichen Abbruch nie verdecken.
        return " (unbekannt von unbekannt Ordnern geliefert)"


# --- Doppelte Eintraege eines umgezogenen Projekts (W-KSBAU-6 B'8.2b) ------------------------------
# Nach `repo add <neu>` und `repo hide <alt>` fuehrt `orca worktree list` jeden Baum doppelt: unter dem neuen
# und unter dem ausgeblendeten alten Repo (gemessen 2027-01-01, Orca 1.4.328). Der alte Eintrag nennt keinen Zweig
# (`branch` und `head` leer, gemessen 2027-01-02). `orca project setup-delete` entfernt einen Projekt-Eintrag
# (verweigert bei offenen Terminals oder gespeicherten Angaben); die Skripte nutzen ihn nicht: Loeschung, eigener
# Schritt mit Hans' Wort.
def _eintrag_repo(eintrag):
    """Repo eines Eintrags (`repoId`, sonst der Vorspann der Id `<repoId>::<pfad>`); None ohne solche Id."""
    kennung = eintrag.get("id")
    if not isinstance(kennung, str) or "::" not in kennung:
        return None
    repo = eintrag.get("repoId")
    return repo if isinstance(repo, str) and repo else kennung.partition("::")[0]


def _zwei_repos(eintraege):
    """Nur dann kann ein umgezogenes Projekt beteiligt sein."""
    return len({_eintrag_repo(e) for e in eintraege} - {None}) > 1


def _eintrag_pfad(eintrag):
    pfad = eintrag.get("path") if isinstance(eintrag, dict) else None
    return norm(pfad) if isinstance(pfad, str) else None


def _pfad_und_zweig(eintrag):
    """(Pfad, Zweig); None an der Stelle, die der Eintrag nicht nennt."""
    zweig = eintrag.get("branch")
    return _eintrag_pfad(eintrag), zweig if isinstance(zweig, str) and zweig else None


def _ohne_eintraege(eintraege, fallen):
    """`eintraege` ohne `fallen`; deren Ids fallen auch aus `childWorktreeIds` der bleibenden (an einer Kopie),
    sonst geht die Eltern-Kette in `werkstuecke_finden` nicht auf. `parentWorktreeId` bleibt, wie Orca ihn
    nennt: ein Verweis auf eine weggefallene Id gilt weiter als fremd und haelt die Aufrufer an."""
    weg = {id(e) for e in fallen}
    ids = [e["id"] for e in fallen]
    erg = []
    for e in eintraege:
        if id(e) in weg:
            continue
        kinder = e.get("childWorktreeIds") if isinstance(e, dict) else None
        if isinstance(kinder, list) and any(k in ids for k in kinder):
            e = {**e, "childWorktreeIds": [k for k in kinder if k not in ids]}
        erg.append(e)
    return erg


def _repos_oder_keine(naht, selektor=(), zeit=None):
    """{Repo-Id: Repo}. None bei unlesbarer Repo-Liste: dann bleibt alles stehen und die Aufrufer brechen ab."""
    try:
        return {r["id"]: r for r in orca_repos(naht, selektor, zeit)}
    except Abbruch as exc:
        print(f"Hinweis: Orca-Repo-Liste unlesbar, alle Eintraege bleiben stehen: {exc}", file=sys.stderr)
        return None


def _ordner_belegt_weg(eintrag):
    pfad = eintrag.get("path")
    return isinstance(pfad, str) and bool(pfad) and _pfad_belegt_weg(pfad)


def _ohne_umgezogene_lokal(naht, eintraege, nur_doppelte=False):
    """Dieser Rechner: ein Eintrag eines ausgeblendeten Repos, dessen Klon nicht mehr steht, faellt weg, wenn
    ein bleibender Eintrag denselben Pfad fuehrt und der alte keinen Zweig oder denselben nennt, oder wenn sein
    Ordner belegt fehlt. Fuehrt nur das alte Repo einen vorhandenen Ordner oder einen anderen Zweig, bleibt er
    sichtbar. `orca repo list` wird nur bei doppeltem Pfad oder einem Eintrag
    ohne Ordner gefragt, letzteres nur, wenn die Liste zwei Repos fuehrt: das neue Projekt steht nach
    `repo add` immer mit seiner Grundkopie darin. `nur_doppelte` (`verschieben`, `umstellen`, `zurueck`):
    nur der doppelte Pfad loest die Frage aus; ein fehlender Ordner haelt dort weiter auf."""
    lokale = [e for e in eintraege if isinstance(e, dict) and e.get("hostId") == "local"]
    pfade = [p for p in map(_eintrag_pfad, lokale) if p is not None]
    if not _zwei_repos(lokale) or (len(pfade) == len(set(pfade)) and (nur_doppelte or not any(
            _eintrag_repo(e) is not None and _ordner_belegt_weg(e) for e in lokale))):
        return eintraege
    repos = _repos_oder_keine(naht)
    if repos is None:
        return eintraege
    weg = {k for k, r in repos.items()
           if r.get("hiddenAt") and _pfad_belegt_weg(os.path.join(r["path"], ".git"))}
    bleibend = {_pfad_und_zweig(e) for e in lokale if _eintrag_repo(e) not in weg}
    pfade_bleibend = {pfad for pfad, _ in bleibend if pfad is not None}

    def doppelt(e):
        pfad, zweig = _pfad_und_zweig(e)
        return pfad in pfade_bleibend and (zweig is None or (pfad, zweig) in bleibend)

    fallen = [e for e in lokale if _eintrag_repo(e) in weg and (doppelt(e) or _ordner_belegt_weg(e))]
    return _ohne_eintraege(eintraege, fallen)


def _pfad_doppelt(naht, ordner, selektor=(), zeit=None):
    """Fuehren zwei Repos den Pfad (umgezogenes Projekt)? Gelesen wird die ungefilterte Liste; eine unlesbare
    oder gekuerzte ist ein Abbruch, nie "nicht doppelt"."""
    daten = naht.orca("worktree", "list", *selektor, **({} if zeit is None else {"zeit": zeit}))
    if (not isinstance(daten, dict) or not isinstance(daten.get("worktrees"), list)
            or daten.get("truncated") is True):
        raise Abbruch("orca worktree list: Liste unlesbar oder gekuerzt; Chats am Ordner nicht vollstaendig "
                      "pruefbar")
    gesucht = norm(str(ordner))
    return _zwei_repos([e for e in daten["worktrees"] if _eintrag_pfad(e) == gesucht])


def _am_alten_eintrag(gelesen, alle, ordner, selektor, kennung):
    """`gelesen` (Antwort auf `path:<ordner>`), ergaenzt um die Eintraege aus der ungefilterten Liste `alle`, die
    am selben Pfad haengen. Nach dem Umzug eines Projekts fuehren zwei Repos den Pfad; `path:` trifft dann nur den
    sichtbaren Eintrag, was vorher geoeffnet wurde haengt am alten (gemessen 2027-01-02). Zugeordnet wird ueber den
    Pfadteil, ohne Rechner-Selektor nur was dieser Rechner fuehrt. `kennung` erkennt schon Gelesenes wieder."""
    gesucht = norm(str(ordner))
    bekannt = [x.get(kennung) or x for x in gelesen if isinstance(x, dict)]
    neu = []
    for x in alle:
        if not isinstance(x, dict) or (not selektor and x.get("hostId") not in (None, "local")):
            continue
        pfad = x.get("worktreePath") or worktree_pfad_teil(x.get("worktreeId"))
        if isinstance(pfad, str) and norm(pfad) == gesucht and (x.get(kennung) or x) not in bekannt:
            neu.append(x)
    return gelesen + neu


def orca_liste_lokal(naht, nur_doppelte=False):
    """`orca worktree list` dieses Rechners ohne die Rest-Eintraege eines umgezogenen Projekts, fuer jeden
    Leser, der ueber Pfad oder Ticket-Nummer sucht. Die Pruefungen bleiben beim Aufrufer: eine gekuerzte oder
    unlesbare Antwort geht unveraendert zurueck."""
    daten = naht.orca("worktree", "list")
    if (isinstance(daten, dict) and daten.get("truncated") is False
            and isinstance(daten.get("worktrees"), list)):
        daten = {**daten, "worktrees": _ohne_umgezogene_lokal(naht, daten["worktrees"], nur_doppelte)}
    return daten


def _ohne_umgezogene_fern(naht, eintraege, selektor, zeit=None):
    """Anderer Rechner (Platte nicht pruefbar): ein Eintrag faellt nur weg, wenn sein Repo ausgeblendet ist,
    ein sichtbares Repo mit derselben `canonicalKey` denselben Pfad fuehrt und er keinen Zweig oder denselben
    nennt. Ohne Doppelung zweier
    Repos, oder wenn jede ein erlaubter Arbeitsbereich ist, kein zusaetzlicher Aufruf. `zeit`: Zeitgrenze der
    Liste, zu der dieser Aufruf gehoert."""
    gruppen = {}
    for e in eintraege:
        if _eintrag_pfad(e) is not None:
            gruppen.setdefault(_eintrag_pfad(e), []).append(e)
    if all(not _zwei_repos(g) or _arbeitsbereich_doppel_erlaubt(g) for g in gruppen.values()):
        return eintraege
    repos = _repos_oder_keine(naht, selektor, zeit)
    if repos is None:
        return eintraege

    def kennung(e):
        return (repos.get(_eintrag_repo(e), {}).get("gitRemoteIdentity") or {}).get("canonicalKey")

    def versteckt(e):
        return bool(repos.get(_eintrag_repo(e), {}).get("hiddenAt"))

    sichtbar = {(*_pfad_und_zweig(e), kennung(e)) for e in eintraege
                if _eintrag_repo(e) in repos and not versteckt(e) and kennung(e) and _eintrag_pfad(e) is not None}
    pfade = {(pfad, k) for pfad, _, k in sichtbar}

    def doppelt(e):
        pfad, zweig = _pfad_und_zweig(e)
        return ((pfad, kennung(e)) in pfade if zweig is None
                else (pfad, zweig, kennung(e)) in sichtbar)

    return _ohne_eintraege(eintraege, [e for e in eintraege if versteckt(e) and doppelt(e)])


def orca_liste(naht, bei_luecke="Orca-Liste unvollstaendig; keine Loeschung auf unvollstaendiger Grundlage",
               *, lokaler_pfad=None, lokale_id=None, beleg=False, nur_doppelte=False):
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
    # Gefiltert vor dem Beleg (`lokal_belegt` verlangt genau einen Eintrag je Ordner). Wer nach der Id
    # sucht (`lokale_id`), liest ungefiltert: die Sitzung kann unter der alten Repo-Id gefuehrt sein.
    daten = (naht.orca("worktree", "list") if lokale_id is not None
             else orca_liste_lokal(naht, nur_doppelte))
    if daten["truncated"] or (daten["hostScope"]["omittedHostIds"]
                              and not (beleg or lokal_belegt(daten, ordner=lokaler_pfad,
                                                             worktree_id=lokale_id))):
        exc = Abbruch(bei_luecke + (orca_listen_zahlen(daten) if daten["truncated"] else ""))
        exc.omitted_hosts = bool(daten["hostScope"]["omittedHostIds"])
        exc.omitted_rechner = ausgelassene_rechner(daten["hostScope"])
        exc.omitted_host_ids = [str(h) for h in daten["hostScope"]["omittedHostIds"]]
        raise exc
    return daten


def orca_eintraege(naht, bei_luecke="Orca-Liste unvollstaendig; keine Loeschung auf unvollstaendiger Grundlage",
                   *, lokaler_pfad=None, lokale_id=None, beleg=False, nur_doppelte=False):
    """Nur die Worktree-Eintraege der vollstaendigen Liste (`orca_liste`)."""
    return orca_liste(naht, bei_luecke, lokaler_pfad=lokaler_pfad, lokale_id=lokale_id,
                      beleg=beleg, nur_doppelte=nur_doppelte)["worktrees"]


def orca_fehler_code(text):
    """M1 (#4614): Fehler-Code aus der JSON-Antwort in einer OrcaAusfall-Meldung lesen - KEIN
    Textvergleich auf der Meldung. Orca antwortet bei unbekanntem Selektor mit Exit 1 und JSON
    auf stdout (`"error": {"code": "selector_not_found", ...}`, gemessen 2026-12-21 an
    `Bau_System.fremd/ks-fremd-probe/4934`); `Naht.orca` legt dieselbe JSON-Form an, wenn
    `ok` nicht true ist. Rueckgabe None = kein lesbarer Code."""
    if not isinstance(text, str) or "{" not in text or "}" not in text:
        return None
    start = 0
    while True:
        i = text.find("{", start)
        if i < 0:
            return None
        j = text.rfind("}", i)
        if j <= i:
            return None
        try:
            daten = json.loads(text[i:j + 1])
        except ValueError:
            start = i + 1
            continue
        fehler = daten.get("error") if isinstance(daten, dict) else None
        if isinstance(fehler, dict) and isinstance(fehler.get("code"), str):
            return fehler["code"]
        return None


def worktree_pfad_teil(wert):
    """M1 (#4614): Pfadteil aus einer Orca-`worktreeId` (`<repoId>::<pfad>`, gemessene echte
    Form); ohne `::` kein lesbarer Pfadteil (None) - solche Eintraege bleiben in der Filterung
    stehen (Schutzrichtung: ein moeglicher Blocker wird nie weggefiltert)."""
    if isinstance(wert, str) and "::" in wert:
        return wert.rsplit("::", 1)[1]
    return None


def im_orca_ordner(wert, ordner):
    """M1 (#4614): normierter Pfadvergleich - True = der Eintrag liegt gleich dem Ordner oder
    darunter, False = er liegt lesbar woanders (darf weggefiltert werden), None = Pfadteil
    nicht lesbar (bleibt stehen, fail-closed in Schutzrichtung)."""
    if not isinstance(wert, str) or not wert.strip():
        return None
    try:
        kandidat = norm(wert)
    except (OSError, ValueError):
        return None
    ziel = norm(str(ordner))
    return kandidat == ziel or kandidat.startswith(ziel + os.sep)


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


def lokal_belegt_ohne_eintrag(naht, w, daten):
    """Lokaler Beleg fuer ein WERKSTUECK-REST, das die (unvollstaendige) Orca-Liste fuer seinen
    Pfad gar nicht fuehrt (Code-Review cr-037af0480bd4-81fe178-6): `lokal_belegt` verlangt
    einen Orca-Eintrag mit `hostId: local`; Orca traegt Werkstueck-Eintraege nach einem
    Teil-Abbruch aber selbst aus (Messung an Probe-Ticket #4934, Kommentar 7843703539).
    Quelle: #2678-Tor schuetzt vor Loeschung eines Ordners, den ein Fremdhost fuehrt; ein
    Pfad ohne jeden Eintrag und mit lokaler Grundkopie ist nur hier gefuehrt.

    Nur Rest-Funde qualifizieren: Rest ohne Git-Verknuepfung, Ordner weg oder nur-Zweig-Fund
    (`w.rest`/`w.ordner_weg`/`w.nur_zweig`; Code-Review 2 #4614). Ein normaler, registrierter
    Worktree ohne Eintrag bekommt keinen Beleg - die Liste ist unvollstaendig, also bleibt es
    beim Abbruch „nicht nachweislich lokal“ (#2678-Tor).

    Die Lokalitaet folgt aus dem eigenen Dateisystem und der eigenen Grundkopie: Pfad liegt
    unter der lokalen Ablage (`<Ablage>/<projekt>/<nr>`), Ordner ist hier vorhanden (Rest)
    oder fehlt (Ordner weg), Grundkopie liegt lokal und ist frisch lesbar (`git rev-parse
    --git-common-dir` mit `lesung_vollstaendig`; blosse `os.access` beweist unter Windows
    kaum etwas). Fuehrt die Liste fuer diesen Pfad einen Eintrag mit fremder `hostId`, bleibt
    es beim bisherigen Abbruch. Ein STEHENDER Eintrag mit `hostId: local` belegt dagegen den
    Ordner-weg-Fund, wenn der Ordner auf dieser Platte fehlt (Audit 20261221T032252-35a9ed9f
    #4614, Einwand zu `ende` :3875): `lokal_belegt` scheitert dort an `is_dir`, der Eintrag
    aber traegt ausdruecklich `hostId: local` - genau wie vor dem Loeschen."""
    from ticket_sitzung import GRUNDKOPIE, PAPIER_PROJEKT, _ablage, _ist_reserviert
    if not (w.rest or w.ordner_weg or w.nur_zweig):
        return False
    p = w.ziel.pfad
    if p.name != w.ziel.nr or (norm(p.parent.parent) != norm(_ablage())
                               and not _ist_neues_papier(p, w.ziel.nr, _ablage())):
        return False
    eintrag = eintrag_finden(daten["worktrees"], p)
    if eintrag is not None:
        # Nur der Ordner-weg-Fund mit lokalem Eintrag bekommt einen Beleg; ein Rest mit
        # vorhandener Ordner-Lesung oder ein Eintrag mit fremder hostId bleibt Abbruch.
        if eintrag.get("hostId") != "local" or not w.ordner_weg or os.path.lexists(p):
            return False
    elif w.ordner_weg:
        if os.path.lexists(p):
            return False
    elif not os.path.isdir(p):
        return False
    haupt = (Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
             if _ist_reserviert(p.parent.name, PAPIER_PROJEKT) else p.parent / GRUNDKOPIE)
    return (norm(haupt) == norm(w.grundkopie) and haupt.is_dir()
            and git_common_dir(naht, haupt) is not None)


def werkstueck_lokal_belegt(naht, w, daten):
    """Derselbe lokale Beleg fuer Rest-Vorschau und Wirklauf, nie ein Git-Prozessergebnis."""
    return (lokal_belegt(daten, ordner=w.ziel.pfad)
            or (bool(daten["hostScope"]["omittedHostIds"])
                and lokal_belegt_ohne_eintrag(naht, w, daten)))


def start_agenten(naht, daten, folge, *, ordner=None, sitzung=None, lokaler_beleg=None):
    """Gemeinsame, gezielt lokale Vollstaendigkeits-Ausnahme fuer auf/neustart. `lokaler_beleg`
    (M1, #4614) ist der im Loesch-Weg von `ende` schon begruendete Beleg - er ersetzt die
    erneute `lokal_belegt`-Abfrage, die bei fehlendem Ordner an `is_dir` scheitert."""
    lokal = False
    if isinstance(daten, dict) and isinstance(daten.get("hostScope"), dict) \
            and daten["hostScope"].get("omittedHostIds"):
        if lokaler_beleg is not None:
            lokal = bool(lokaler_beleg)
        else:
            wt_id = None
            if sitzung is not None and isinstance(daten.get("agents"), list):
                starter = [a for a in daten["agents"] if isinstance(a, dict)
                           and a.get("orcaSessionId") == sitzung]
                if len(starter) == 1:
                    wt_id = starter[0].get("worktreeId")
            liste = orca_liste_lokal(naht) if wt_id is None else naht.orca("worktree", "list")
            lokal = lokal_belegt(liste, ordner=ordner, worktree_id=wt_id)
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


def modell_aufloesen(werkzeug, modell, *, melde_grund=True):
    """Start-Modell fuer `auf` und `neustart` bestimmen, vor jeder Aenderung (#2982).
    Gemeinsam genutzt, nicht kopiert.

    `opencode` ohne `--model` bekommt `OPENCODE_VORGABE_MODELL`; jedes andere Werkzeug ohne
    `--model` bekommt keines (None, die Karte wird nicht gelesen). Ein feststehendes Modell muss
    als (Werkzeug, Modell) in `modellkarte.routing_freigegebene()` stehen; heisst das Werkzeug in
    der Karte anders als in Orca, gilt `MODELLKARTE_CLI_ALIAS`. Fuehrt die Karte fuer das
    Werkzeug ein Praefix (`MODELLKARTE_MODELL_PRAEFIX`), wird mit und ohne Praefix angenommen,
    zurueckgegeben und in der Ablehnung genannt wird die ID ohne Praefix. Eine unlesbare Karte
    bricht als Lese-Ausfall ab, nicht als "keines freigegeben". Bei `antigravity` wird zuerst
    auf den Startnamen (`model_registry.STARTNAMEN`, #5420) umgeschrieben und dessen
    Freigabe geprueft."""
    if modell is None:
        if werkzeug != "opencode":
            import modellkarte
            if melde_grund:
                print(modellkarte.wahl_grund("hauptsitzung", werkzeug, "Vorgabe", "Vorgabe", None,
                                            freigabe="Vorgabe des Kontos", platz=1, gesamt=1,
                                            ausgeschlossen=()), file=sys.stderr)
            return None
        modell = OPENCODE_VORGABE_MODELL
    hier = str(Path(__file__).resolve().parent)
    if hier not in sys.path:
        sys.path.insert(0, hier)
    import modellkarte_tabellen
    karten_cli = MODELLKARTE_CLI_ALIAS.get(werkzeug, werkzeug)
    try:
        if werkzeug == "antigravity":
            import model_registry
            start: str = model_registry.startname(modell)
            if start != modell:
                print(f"HINWEIS (Startname): {modell} startet als {start}", file=sys.stderr)
                modell = start
        import modellkarte
        if karten_cli == "claude":
            modell = modellkarte.agent_alias(modell)
        freigegeben = [m for cli, m in modellkarte.routing_freigegebene() if cli == karten_cli]
    except (modellkarte_tabellen.ModellkarteError, OSError, UnicodeError) as exc:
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
    pruef_name = (MODELLKARTE_MODELL_PRAEFIX[werkzeug] + ziel
                  if werkzeug in MODELLKARTE_MODELL_PRAEFIX else ziel)
    try:
        urteil = modellkarte.darf_starten("hauptsitzung", karten_cli, pruef_name)
        if not urteil.erlaubt:
            raise Abbruch(urteil.meldung + "; nichts geaendert")
        zweck = "fester Wunsch, Freigabe routing"
        if werkzeug == "opencode" and ziel == OPENCODE_VORGABE_MODELL:
            zwecke = [e["zweck"] for e in modellkarte.einzweck_modelle()
                       if e["fundstelle"] == "scripts/orca_ticket.py:OPENCODE_VORGABE_MODELL"]
            if not zwecke:
                raise Abbruch("Tabelle C: Zweck der OpenCode-Vorgabe fehlt; nichts geaendert")
            zweck = zwecke[0]
        import model_registry
        if melde_grund:
            print(modellkarte.wahl_grund("hauptsitzung", werkzeug, ziel,
                                        model_registry.konto(pruef_name, cli=karten_cli), None,
                                        freigabe=zweck, platz=1, gesamt=1, ausgeschlossen=()), file=sys.stderr)
    except (modellkarte_tabellen.ModellkarteError, OSError, UnicodeError) as exc:
        raise Abbruch(f"Modellkarte nicht lesbar ({exc}); nichts geaendert") from exc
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
    # Fern-Vorbereitung startet kein Modell; der Aufrufer meldet beim Launch.
    modell = modell_aufloesen(werkzeug, model, melde_grund=not plan.get("fremder_starter"))
    plan["wahl"]["modell"] = modell
    quelle = ("--agent" if agent is not None
              else f"alter Chat {', '.join(sid for sid, _ in paare)}")
    return {"werkzeug": werkzeug, "modell": modell, "werkzeug_quelle": quelle,
            "werkzeug_abweichung": agent is not None and any(w != agent for w in alte),
            "alt_agent": ", ".join(alte)}


def launch_sitzungs_id(antwort):
    """Sitzungs-Id aus der Antwort von `orca agent launch` (GL-31, ein Lesepunkt fuer Haupt-PC und
    Fern-Start). Gemessen 2026-12-10 (Probe P1, Ticket #4046): `result.outcome.sessionId`; zuerst dort,
    dann wie bisher `sessionId`/`id` direkt unter `result`. Keine Id: None (Aufrufer entscheidet laut)."""
    if not isinstance(antwort, dict):
        return None
    outcome = antwort.get("outcome")
    sid = outcome.get("sessionId") if isinstance(outcome, dict) else None
    sid = sid or antwort.get("sessionId") or antwort.get("id")
    return sid if isinstance(sid, str) and sid.strip() else None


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


def github_eltern_ordner(eltern_nr, eintraege, basis):
    """Oertlicher Ticket-Beleg: Pfad, Platte, Host und Zweig; Repo unabhaengig. Gesucht am alten und
    am neuen Ort, zwei Treffer brechen ab. Ein Eintrag ohne Ordner zaehlt nicht gegen den lebenden
    am anderen Ort; ohne lebenden bricht er ab."""
    treffer, reste = [], []
    for pfad in _ticket_orte(wurzeln.CODE_ORDNERNAME, eltern_nr, basis):
        eintrag = eintrag_finden(eintraege, pfad)
        with _orts_fehler():
            vorhanden = wurzeln.pfad_steht(pfad)
        if eintrag is None:
            if vorhanden:
                raise Abbruch(f"Ticket #{eltern_nr}: {pfad} steht ohne Orca-Eintrag; nichts gesetzt")
            continue
        if not vorhanden:
            reste.append(pfad)
            continue
        if eintrag.get("hostId") != "local":
            raise Abbruch(f"Ticket #{eltern_nr}: {pfad} hat hostId {eintrag.get('hostId')!r} statt local; nichts gesetzt")
        zweig = eintrag.get("branch")
        ticket = TICKET_ZWEIG.fullmatch(zweig.removeprefix("refs/heads/")) if isinstance(zweig, str) else None
        if ticket is None or ticket[1] != str(eltern_nr):
            raise Abbruch(f"Ticket #{eltern_nr}: {pfad} hat keinen passenden Ticket-Zweig ({zweig!r}); nichts gesetzt")
        treffer.append(eintrag)
    if len(treffer) > 1:
        raise Abbruch(f"Ticket #{eltern_nr} steht an beiden Orten: {treffer[0]['path']} UND "
                      f"{treffer[1]['path']}; nichts gesetzt")
    if reste and not treffer:
        raise Abbruch(f"Ticket #{eltern_nr}: oertlicher Eintrag ohne Ordner auf der Platte: {reste[0]}; nichts gesetzt")
    return "id:" + treffer[0]["id"] if treffer else None


@dataclass
class ElternWahl:
    """Vier belegte Ausgaenge; Warntexte steuern niemals den Kontrollfluss."""
    zustand: str  # belegt, kein, fehlt, unklar
    nummer: int | None = None
    ziel: tuple | None = None
    grund: str = ""
    handgriff: str = ""  # Nur parent:null: Starter statt GitHub-Eltern reparieren.

    def warnung(self, nr, bestand):
        if self.zustand in ("belegt", "kein") and not self.grund:
            return ""
        stand = "Eintrag unveraendert" if bestand else "ohne Eltern-Eintrag"
        if self.zustand == "kein":
            return (f"WARNUNG: Kind #{nr} {stand}; kein Eltern-Ticket auf GitHub (parent:null belegt); "
                    f"Starter nicht eingehaengt: {self.grund}"
                    + (f"; Handgriff: {self.handgriff}" if self.handgriff else ""))
        bezug = (f"Eltern-Ticket #{self.nummer}" if self.nummer is not None
                 else f"Eltern-Ticket nicht lesbar: {self.grund}")
        heilung = ("; haengt sich beim Start des Eltern-Tickets selbst ein"
                   if self.zustand == "fehlt" else "")
        return (f"WARNUNG: Kind #{nr} {stand}; {bezug}; Grund: {self.grund}{heilung}; "
                f"python scripts/orca_ticket.py einhaengen {nr}")


def _vorfahr_lesen(naht, nr):
    """(traegt rolle:planer, Eltern-Nummer im eigenen Repo oder None) eines Tickets."""
    from urllib.parse import urlsplit
    daten = json.loads(naht.gh("issue", "view", str(nr), "--json", "number,parent,labels"))
    if not isinstance(daten, dict) or daten["number"] != nr:
        raise ValueError("Nummer unlesbar oder widerspruechlich")
    planer, parent = "rolle:planer" in _github_labels(daten), daten["parent"]
    if parent is None:
        return planer, None
    repo = "/".join(urlsplit(parent["url"]).path.strip("/").split("/")[:2]).casefold()
    nummer = _github_verweis(parent, repo)
    return planer, nummer if repo == naht.bau_repo().casefold() else None


def eltern_ordner_waehlen(naht, nummer, suche, warnungen):
    """#6593: Ordner des Eltern-Tickets, sonst des naechsten Vorfahren bis zum Planer.

    Ohne Ordner bis zur Grenze (Planer, keine Eltern, anderes Repo, Kreis) oder bei
    fester Sichtgrenze bleibt das `fehlt` des direkten Eltern-Tickets.
    """
    wahl = suche.eltern(nummer, warnungen)
    if wahl.zustand != "fehlt" or suche.sichtgrenzen:
        return wahl
    ohne = [nummer]  # Tickets ohne Ordner, vom direkten Eltern-Ticket aufwaerts.
    while True:
        try:
            planer, vorfahr = _vorfahr_lesen(naht, ohne[-1])
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            return ElternWahl("unklar", nummer,
                              grund=f"Vorfahr #{ohne[-1]} auf GitHub nicht lesbar: {ascii_grund(exc)}")
        if planer or vorfahr is None or vorfahr in ohne:
            return wahl
        oben = suche.eltern(vorfahr, warnungen)
        if oben.zustand == "belegt":
            warnungen.append("HINWEIS: ohne Ticket-Ordner: " + ", ".join(f"#{n}" for n in ohne)
                             + f"; genommen wird der Ordner des Vorfahren #{vorfahr}")
            return oben
        if oben.zustand != "fehlt":
            return ElternWahl("unklar", nummer, grund=f"Vorfahr #{vorfahr}: {oben.grund}")
        ohne.append(vorfahr)


def vorige_eltern(naht, nr, suche, melden):
    """#6593: alle belegten Ordner ueber #nr bis einschliesslich des ersten Planers.

    Unter ihnen durfte ein Kind haengen, solange #nr oder ein Vorfahr keinen Ordner hatte.
    Ist #nr selbst Planer, ist die Liste leer; ist ein Vorfahr unklar oder nicht lesbar
    ebenso, dann mit Grund an `melden`.
    """
    ordner, kette = [], [nr]
    try:
        while True:
            planer, oben = _vorfahr_lesen(naht, kette[-1])
            if planer or oben is None or oben in kette:
                return ordner
            kette.append(oben)
            wahl = suche.eltern(oben, [])
            if wahl.zustand == "unklar":
                grund = f"Vorfahr #{oben}: {wahl.grund}"
                break
            if wahl.zustand == "belegt":
                ordner.append(wahl.ziel)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        grund = f"#{kette[-1]} auf GitHub nicht lesbar: {ascii_grund(exc)}"
    melden(f"Vorfahren-Ordner ueber #{nr} nicht bestimmt: {grund}")
    return []


def eltern_aufloesen(naht, nr, suche, warnungen):
    """GitHub-Fehler sind nicht parent:null; alle Ordnerwege teilen dieselbe Suche."""
    try:
        nummer, _ = github_eltern_nummer(naht, nr)
    except Abbruch as exc:
        return ElternWahl("unklar", grund=ascii_grund(exc))
    return (ElternWahl("kein") if nummer is None
            else eltern_ordner_waehlen(naht, nummer, suche, warnungen))


def starter_handgriff(umgebung, ordner, selektor):
    ziel = () if umgebung is None else ("--environment", umgebung)
    befehl = ["orca", "worktree", "set", *ziel, "--worktree", "path:" + str(ordner),
              "--parent-worktree", selektor if selektor is not None else "<Starter-Selektor>"]
    if umgebung is not None:
        befehl += ["--parent-environment", "local"]
    return subprocess.list2cmdline([*befehl, "--json"])


def eltern_nachlauf(naht, nr, wahl, bestand, umgebung, ordner, sitzung, *, klon=None):
    """V-3: einmal frisch Eltern aufloesen, das gestartete Kind ist bereits bekannt."""
    if wahl is None:
        return ""
    if wahl.zustand == "unklar":
        try:
            suche = TicketOrdnerSuche(naht)
            warnungen = []
            wahl = eltern_aufloesen(naht, nr, suche, warnungen)
            return eltern_einhaengen(naht, nr, umgebung, ordner, suche, wahl, warnungen,
                                     sitzung=sitzung, angelegt=not bestand, klon=klon)
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            if isinstance(exc, ElternWahlFehler):
                wahl = exc.wahl
            else:
                wahl.grund = ascii_grund(exc)
    return wahl.warnung(nr, bestand)


class ElternWahlFehler(Abbruch):
    def __init__(self, text, wahl):
        super().__init__(text)
        self.wahl = wahl


def github_eltern_nummer(naht, nr):
    """gh-Systemgrenze: (Nummer, Lesung belegt); unbekannt ist nicht parent:null."""
    try:
        roh = naht.gh("issue", "view", str(nr), "--json", "number,parent")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        quelle = str(exc)
    else:
        try:
            daten = json.loads(roh)
            if not isinstance(daten, dict) or "parent" not in daten:
                raise ValueError("parent-Feld unlesbar")
            eltern = daten["parent"]
            if eltern is None:
                return None, True
            if not isinstance(eltern, dict) or type(eltern.get("number")) is not int:
                raise ValueError("parent-Feld unlesbar")
            if "url" in eltern:  # Fremdes Repo: dieselbe Nummer waere hier ein anderes Ticket.
                from urllib.parse import urlsplit
                repo = "/".join(urlsplit(eltern["url"]).path.strip("/").split("/")[:2])
                if repo.casefold() != naht.bau_repo().casefold():
                    raise Abbruch(ascii_grund(
                        f"Eltern-Ticket #{eltern['number']} liegt in anderem Repo ({repo})"))
            return eltern["number"], True
        except (ValueError, TypeError):
            quelle = "parent-Feld unlesbar"
    # Ein Lesefehler liefert niemals den belegten Zustand parent:null.
    raise Abbruch(ascii_grund(quelle))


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


@dataclass(frozen=True)
class Sicherung:
    sha: str
    zweig: str
    praefix: str = ""
    cwd: Path | None = None


def _cw(cwd):
    """B'7.3b (e): `cwd` nur mitgeben, wenn ein Repo ausdruecklich gemeint ist; ohne bleibt das Aufruf-Protokoll des Alt-Wegs."""
    return {} if cwd is None or cwd == steuer_wurzel() else {"cwd": cwd}


def _remote_kopf(naht, zweig, cwd=None):
    zeilen = naht.git("ls-remote", "origin", "refs/heads/" + zweig, **_cw(cwd)).stdout.splitlines()
    if not zeilen:
        return ""
    if len(zeilen) != 1:
        raise Abbruch(f"Remote-Kopf nicht eindeutig: {zweig}")
    sha, ref = zeilen[0].split()
    if ref != "refs/heads/" + zweig or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha) is None:
        raise Abbruch(f"Remote-Kopf unlesbar: {zweig}")
    return sha


def _remote_holen(naht, zweig, sha, cwd=None):
    naht.git("fetch", "origin", "refs/heads/" + zweig, **_cw(cwd))
    if naht.git("rev-parse", "FETCH_HEAD", **_cw(cwd)).stdout.strip() != sha:
        raise Abbruch(f"origin bewegt sich: {zweig}")


def _remote_abgleich(naht, zweig, cwd=None):
    """Lesend: (lokaler Kopf, Remote-Kopf oder ""); `origin` weiter oder abweichend ist ein Abbruch (kein Push moeglich)."""
    kw = _cw(cwd)
    kopf = naht.git("rev-parse", zweig, **kw).stdout.strip()
    remote = _remote_kopf(naht, zweig, cwd)
    if remote:
        _remote_holen(naht, zweig, remote, cwd)
    if remote and remote != kopf:
        if naht.git("merge-base", "--is-ancestor", kopf, remote, erlaubt=(0, 1), **kw).returncode == 0:
            raise Abbruch(f"origin ist weiter als lokal ({remote} statt {kopf}); "
                          "erst lokal nachziehen oder Stand klaeren")
        if naht.git("merge-base", "--is-ancestor", remote, kopf, erlaubt=(0, 1), **kw).returncode:
            raise Abbruch(f"origin weicht ab: {zweig}")
    return kopf, remote


def sicherung_belegen(naht, zweig, cwd=None):
    """V5: Kopf-Gleichheit am echten Remote, nie nur am lokalen Tracking-Ref. `cwd`: das Repo des Zweigs (B'7.3b (e))."""
    kw = _cw(cwd)
    try:
        kopf, remote = _remote_abgleich(naht, zweig, cwd)
        if remote != kopf:
            naht.git("push", "origin", f"{zweig}:refs/heads/{zweig}", **kw)
            remote = _remote_kopf(naht, zweig, cwd)
            if not remote:
                raise Abbruch(f"Remote-Zweig fehlt nach Push: {zweig}")
            _remote_holen(naht, zweig, remote, cwd)
        if remote != kopf:
            raise Abbruch(f"Remote-Kopf ungleich lokal: {remote} statt {kopf}")
        return Sicherung(remote, zweig)
    except (Abbruch, OSError) as exc:
        raise Abbruch(f"Sicherung nicht belegt; nichts geschlossen, nichts geräumt: {exc}; "
                      "ein bereits angelegter origin-Zweig bleibt erhalten") from exc


def ordner_sauber_pruefen(naht, ziel, sicherung_sha=None):
    """V3/V7: nur reine Arbeitskopie-Loeschungen sind wiederholbar.

    Die erste Lesung erlaubt reine ` D` vorlaeufig; vor rm muss HEAD exakt
    dem frisch gesicherten Kopf entsprechen.
    """
    status_ergebnis = naht.git("status", "--porcelain", "--untracked-files=all", cwd=ziel.pfad)
    warn = lesung_vollstaendig(status_ergebnis, f"status {ziel.pfad}")
    if warn:
        raise Abbruch(f"Ordner unsauber: Lesung unvollständig: {warn}; nichts geaendert")
    status = status_ergebnis.stdout
    ign = ignorierte_dateien(naht, ziel.pfad)
    unbekannt = [str(p) for p, _, bekannt in ign if not bekannt]
    zeilen = status.splitlines()
    teilloeschen = bool(zeilen) and all(z.startswith(" D ") for z in zeilen)
    if unbekannt or (zeilen and not teilloeschen):
        raise Abbruch(f"Ordner unsauber: {status.rstrip()}; "
                      f"unbekannte ignorierte Dateien: {', '.join(unbekannt)}; "
                      "erst einchecken und wiederholen; nichts geaendert")
    if teilloeschen and sicherung_sha is not None:
        kopf_ergebnis = naht.git("rev-parse", "HEAD", cwd=ziel.pfad)
        warn = lesung_vollstaendig(kopf_ergebnis, f"rev-parse HEAD {ziel.pfad}")
        if warn:
            raise Abbruch(f"Teil-Loeschung: Lesung unvollständig: {warn}; nichts geraeumt")
        if kopf_ergebnis.stdout.strip() != sicherung_sha:
            raise Abbruch("Teil-Loeschung: HEAD nicht im gesicherten Stand; nichts geraeumt")
    return ign, (f"Teil-Loeschung: {len(zeilen)} Dateien, im Commit enthalten" if teilloeschen else "")


def _ticket_zweige(naht, nr, cwd=None):
    kw = _cw(cwd)
    namen = naht.git("branch", "--list", f"ticket/{nr}-*",
                     "--format=%(refname:short)", **kw).stdout.split()
    return [(z, naht.git("merge-base", "--is-ancestor", z, "origin/main",
                        erlaubt=(0, 1), **kw).returncode == 1) for z in namen]


def zweige_raeumen(naht, nr, zweige):
    for zweig, ungelandet in zweige:
        if naht.git("branch", "--list", zweig).stdout.strip():
            restzweig_entfernen(naht, zweig, remote_zweig=zweig if ungelandet else None)
    rest = naht.git("branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)").stdout.split()
    if rest:
        raise Abbruch("Zweige noch da: " + ", ".join(rest))


def _verworfen_kommentare(naht, nr):
    daten = json.loads(naht.gh("issue", "view", nr, "--json", "comments"))
    if not isinstance(daten["comments"], list):
        raise Abbruch("Issue-Kommentare unlesbar")
    return daten["comments"]


def _verworfen_marken(kommentare, nr):
    """Nur die erste Zeile mit der festen Marke zaehlt, kein Teilstring im Fliesstext."""
    muster = rf"<!-- ks-verworfen #{re.escape(nr)} (.+) -->"
    return [set(m.group(1).split()) for k in kommentare
            if (m := re.fullmatch(muster, k["body"].split("\n", 1)[0].rstrip("\r")))]


def handgriffe_vorab(naht, nr, entscheid=None, stellung=None, *, protokolle_aussetzen=False):
    if protokolle_aussetzen:
        # Interne Auswahl, kein CLI-Schalter: nur ungenannte Protokolle warten.
        entscheid = {**entscheid, "_protokolle_aussetzen": True}
    if stellung == "semi":
        import halte_tafel
        entscheid = {**(entscheid or halte_tafel.entscheid_lesen(standard=True)),
                      "abschluss_stellung": stellung}
    return naht.handgriffe_offen(nr, entscheid)


def handgriffe_wirken(naht, nr, plan, erzwingen=False):
    if plan is not None or erzwingen:
        import halte_tafel
        plan = plan or halte_tafel.entscheid_lesen(standard=True)
        ergebnisse = naht.handgriffe_wirken(nr, plan)
        for kid, zustand, link in ergebnisse:
            print("#%s Zeile %s: %s %s" % (nr, kid, zustand, link or ""))
        if ergebnisse:
            print("#%s: %s Zeilen mitgeschlossen, %s weitergereicht" %
                  (nr, sum(z == "mitgeschlossen" for _, z, _ in ergebnisse),
                   sum(z.startswith("weitergereicht") for _, z, _ in ergebnisse)))


def verworfen_ablegen(naht, nr, zweige, wort, tor, *, remote_only=False, handgriff_plan=None,
                      stellung="an", herkunft=""):
    """Alle Sicherungen vor genau einem Verweis/Schliessen, beide wiederholbar."""
    hinweise = [z for z in tor.splitlines() if z.startswith("Hinweis:")]
    if hinweise:
        print("\n".join(hinweise), flush=True)
    if remote_only:
        sicherungen = []
        zeilen = naht.git("ls-remote", "--heads", "origin", f"ticket/{nr}-*").stdout.splitlines()
        for zeile in zeilen:
            sha, ref = zeile.split()
            zweig = ref.removeprefix("refs/heads/")
            if not re.fullmatch(rf"ticket/{re.escape(nr)}-.+", zweig):
                raise Abbruch("Remote-Ticket-Zweig unlesbar")
            frisch = _remote_kopf(naht, zweig)
            if not frisch or frisch != sha:
                raise Abbruch("Sicherung nicht belegt: origin bewegt sich")
            _remote_holen(naht, zweig, frisch)
            sicherungen.append(Sicherung(frisch, zweig))
    else:
        sicherungen = [sicherung_belegen(naht, z) for z, ungelandet in zweige if ungelandet]
    if not sicherungen:
        return [], False
    return _verworfen_abschliessen(naht, nr, sicherungen, wort, tor, handgriff_plan=handgriff_plan,
                                   stellung=stellung, herkunft=herkunft)


def _verworfen_abschliessen(naht, nr, sicherungen, wort, tor, *, handgriff_plan=None,
                            stellung="an", herkunft="", kein_code=False, beim_schliessen=None, war_zu=False):
    """Gemeinsamer Abschluss nach vollstaendig belegter Sicherung; Alt-Text unveraendert.

    Mit `beim_schliessen` (Mehrseiten-Verwerfen) liest diese Funktion den Zustand unmittelbar vor
    `gh issue close` nochmals; fremdes Schliessen bleibt fremd. Der Merker `beim_schliessen` wird
    direkt vor dem eigenen Aufruf gerufen. `war_zu` (nur Mehrseiten-Verwerfen): das Ticket war beim ersten
    Lesen zu, Abnahme-Sperre und Handgriff-Plan sind darum nicht gelaufen; ist es jetzt offen, bricht der
    Lauf ab.
    """
    paare = {f"{s.praefix}{s.zweig}@{s.sha}" for s in sicherungen}
    if kein_code:
        paare.add("ks-bau:kein-zweig")
    try:
        zustand = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
        if zustand not in ("OPEN", "CLOSED"):
            raise Abbruch(f"Ticket-Zustand unlesbar: {zustand}")
        geschlossen = zustand == "OPEN"
        wieder_offen = "Ticket inzwischen wieder geöffnet; denselben Befehl wiederholen"
        if war_zu and geschlossen:
            raise Abbruch(wieder_offen)
        if geschlossen:
            if stellung in ("semi", "aus"):
                naht.protokoll(nr, stellung, herkunft)
            handgriffe_wirken(naht, nr, handgriff_plan, erzwingen=stellung in ("semi", "aus"))
        kommentare = _verworfen_kommentare(naht, nr)
        if not any(paare <= m for m in _verworfen_marken(kommentare, nr)):
            text = f"<!-- ks-verworfen #{nr} {' '.join(sorted(paare))} -->\n"
            text += f"Verworfen auf Hans' Wort: {wort}\n{tor}\n"
            for s in sicherungen:
                anzahl = naht.git("rev-list", "--count", f"origin/main..{s.sha}", **_cw(s.cwd)).stdout.strip()
                text += (f"\nGesichert: {s.praefix}{s.zweig}@{s.sha}; {anzahl} Commits vor origin/main.\n"
                         f"Wiederherstellung: git fetch origin {s.zweig}\n"
                         f"git worktree add <ordner> -b {s.zweig} origin/{s.zweig}\n")
            naht.gh("issue", "comment", nr, "--body", text)
        if (geschlossen or war_zu) and beim_schliessen is not None:
            geschlossen = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"] == "OPEN"
            if war_zu and geschlossen:
                raise Abbruch(wieder_offen)
        if geschlossen:
            if beim_schliessen is not None:
                beim_schliessen()
            hinweise = [z for z in tor.splitlines() if z.startswith("Hinweis:")]
            naht.gh("issue", "close", nr, "--reason", "not planned",
                    *(("--comment", "\n".join(hinweise)) if hinweise else ()))
        nach = json.loads(naht.gh("issue", "view", nr, "--json", "state,stateReason"))
        if nach["state"] != "CLOSED":
            raise Abbruch("Ticket nicht CLOSED")
        if not any(paare <= m for m in _verworfen_marken(_verworfen_kommentare(naht, nr), nr)):
            raise Abbruch("Verweis-Marke nicht belegt")
        # Auch ein von Hand gesetzter anderer Schliessgrund wird offen ausgewiesen.
        print(f"#{nr}: Schliessgrund {nach['stateReason']}")
        return sicherungen, geschlossen
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        raise Abbruch(f"Zweige gesichert, nichts geraeumt: {exc}") from exc


def orca_eintrag_ohne_ordner(naht, daten, nr):
    """Nachweis fuer genau einen lokalen, repo-eigenen Eintrag ohne Pfad."""
    if daten["truncated"] is not False:
        raise Abbruch("Orca-Liste unvollstaendig; nichts geaendert")
    reste = [e for e in daten["worktrees"] if e["branch"] is not None
             and re.fullmatch(rf"refs/heads/ticket/{re.escape(nr)}-.+", e["branch"])]
    if not reste:
        return None
    if len(reste) != 1:
        raise Abbruch("Orca-Eintrag ohne Ordner mehrdeutig; nichts geaendert")
    e = reste[0]
    if (e["hostId"] != "local" or e["repoId"] != naht.repo_id()
            or not isinstance(e["path"], str) or not e["path"]
            or os.path.lexists(e["path"])):
        raise Abbruch("Orca-Eintrag ohne Ordner nicht belegt (Host, Repo oder Pfad); nichts geaendert")
    return e


def _terminal_sperrt(terminal, grund):
    raise Abbruch("Lebendes Terminal im Ordner; nichts geaendert "
                  f"({terminal.get('handle')!r}: {grund})")


def _start_terminal_bild(naht, terminal, ordner):
    """L2 an der Orca-Systemgrenze; fehlende Pflicht-Belege sind keine Leere."""
    try:
        antwort = naht.orca("terminal", "read", "--terminal", terminal["handle"])
    except (Abbruch, OSError) as exc:
        _terminal_sperrt(terminal, f"L2: read nicht lesbar: {exc}")
    if not isinstance(antwort, dict) or not isinstance(antwort.get("terminal"), dict):
        _terminal_sperrt(terminal, "L2: terminal-Huelle fehlt oder weicht ab")
    bild = antwort["terminal"]
    if (bild.get("status") != "running"
            or bild.get("truncated") is not False or bild.get("limited") is not False
            or bild.get("latestCursor") != "0"
            or bild.get("draft") not in ("", None)
            or not isinstance(bild.get("tail"), list)
            or len(bild["tail"]) != 1 or not isinstance(bild["tail"][0], str)):
        _terminal_sperrt(terminal, "L2: Bildschirm-Belege fehlen oder weichen ab")
    zeilen = bild["tail"]
    preview = terminal.get("preview")
    prompt = f"PS {ordner}>".casefold()
    preview_passt = (isinstance(preview, str) and (
        preview.rstrip().casefold() == prompt
        or ("lastOutputAt" in terminal and terminal["lastOutputAt"] is None
            and preview.rstrip().casefold() == zeilen[0].rstrip().casefold())))
    if (not preview_passt
            or len(zeilen) != 1 or not zeilen[0].rstrip()
            or not prompt.startswith(zeilen[0].rstrip().casefold())):
        _terminal_sperrt(terminal, "L2: nicht ausschliesslich der Start-Prompt")


def _start_anfang_lesen(naht, ordner, *, streng=False):
    """Vergleich: Fehler sind kein Beleg; Festhalten: nur fehlende Datei ist leer."""
    try:
        datei = naht.start_anfang_datei(ordner)
        try:
            text = datei.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        daten = json.loads(text)
        if not isinstance(daten, dict):
            raise ValueError("Anfangswert: ungueltige Datei-Form")
        for pty, eintrag in daten.items():
            if (not isinstance(pty, str) or not pty.strip() or not isinstance(eintrag, dict)
                    or type(eintrag.get("pid")) is not int or eintrag["pid"] <= 0
                    or type(eintrag.get("start")) not in (int, float)
                    or not 0 < eintrag["start"] < float("inf")
                    or type(eintrag.get("write_count")) is not int or eintrag["write_count"] < 0):
                raise ValueError("Anfangswert: ungueltige Eintrag-Form")
        return daten
    except Exception:
        if streng:
            raise
        return {}


def _start_terminal_prozess(naht, terminal, pid, ordner, *, nur_pwsh=False):
    """L1 nach dem Bildschirm lesen; L3 wird gegen dieselbe Shell-Startzeit belegt."""
    try:
        name, start, kinder = naht.terminal_prozess(pid)
    except (Abbruch, OSError) as exc:
        _terminal_sperrt(terminal, f"L1: Prozess-Lesung gescheitert: {exc}")
    if name not in (("pwsh.exe",) if nur_pwsh else ("pwsh.exe", "powershell.exe")) or kinder:
        _terminal_sperrt(terminal, "L1: keine unbenutzte PowerShell (Name/Kindprozess)")
    ausgabe = terminal.get("lastOutputAt")
    if "lastOutputAt" in terminal and ausgabe is None:
        anfang = _start_anfang_lesen(naht, ordner).get(terminal.get("ptyId"))
        if (name != "pwsh.exe" or type(start) not in (int, float)
                or anfang is None or anfang["pid"] != pid or anfang["start"] != start):
            _terminal_sperrt(terminal, "L3: kein passender Anfangswert")
        try:
            zahl = naht.terminal_schreibzahl(pid)
        except Exception as exc:
            _terminal_sperrt(terminal, f"L3: Schreibzaehler nicht lesbar ({type(exc).__name__})")
        if type(zahl) is not int or zahl != anfang["write_count"]:
            _terminal_sperrt(terminal, "L3: Schreibzaehler weicht vom Anfangswert ab")
        return start
    if (isinstance(ausgabe, bool) or not isinstance(ausgabe, (int, float))
            or isinstance(start, bool) or not isinstance(start, (int, float))):
        _terminal_sperrt(terminal, "L3: Ausgabe-/Startzeit fehlt oder ist keine Zahl")
    try:
        frisch = SHELL_FRUEH_S <= ausgabe / 1000 - start <= SHELL_FRISCH_S
    except OverflowError:
        frisch = False  # Externe Zahl ausserhalb des Float-Bereichs, kein Zeit-Beleg.
    if not frisch:
        _terminal_sperrt(terminal, "L3: Ausgabe ausserhalb des Shell-Startfensters")
    return start


def _start_terminal_lokal_pruefen(terminal):
    if (terminal.get("connected") is not True or terminal.get("orphaned") is not False
            or terminal.get("verdict") != "live" or terminal.get("executionHostId") != "local"
            or not isinstance(terminal.get("handle"), str) or not terminal["handle"].strip()
            or not isinstance(terminal.get("ptyId"), str) or not terminal["ptyId"].strip()):
        _terminal_sperrt(terminal, "L0: kein belegtes lokales Start-Terminal")


def _start_terminal_sitzungen(naht, terminal):
    try:
        memory = naht.orca("diagnostics", "memory")
    except (Abbruch, OSError) as exc:
        _terminal_sperrt(terminal, f"L1: diagnostics memory gescheitert: {exc}")
    if not isinstance(memory, dict) or not isinstance(memory.get("worktrees"), list):
        _terminal_sperrt(terminal, "L1: diagnostics worktrees nicht lesbar")
    sitzungen = []
    for worktree in memory["worktrees"]:
        if not isinstance(worktree, dict) or not isinstance(worktree.get("sessions"), list):
            _terminal_sperrt(terminal, "L1: diagnostics sessions nicht lesbar")
        for sitzung in worktree["sessions"]:
            if not isinstance(sitzung, dict) or not isinstance(sitzung.get("sessionId"), str):
                _terminal_sperrt(terminal, "L1: diagnostics sessionId nicht lesbar")
            sitzungen.append(sitzung)
    return sitzungen


def _start_terminal_pid(terminal, sitzungen):
    passend = [s for s in sitzungen if s["sessionId"] == terminal["ptyId"]]
    if len(passend) != 1 or type(passend[0].get("pid")) is not int or passend[0]["pid"] <= 0:
        _terminal_sperrt(terminal, "L1: keine eindeutige Shell-PID")
    return passend[0]["pid"]


def _start_anfang_festhalten(naht, ordner):
    """Nur auf, nach Sitzungsstart. Best effort, nie close, nie eine Wiederholung."""
    warnungen = []

    def warnen(exc):
        try:
            grund = str(exc)
        except Exception:
            grund = type(exc).__name__  # Auch ein defektes Fehler-Log darf auf nicht abbrechen.
        warnungen.append(f"Anfangswert nicht festgehalten ({grund})")

    try:
        terminale = naht.terminale_im(ordner)
        if not terminale:
            return []
        sitzungen = _start_terminal_sitzungen(naht, terminale[0])
        daten = _start_anfang_lesen(naht, ordner, streng=True)
        neue = {}
        belegt = False
        nicht_leer = []
        for terminal in terminale:
            try:
                _start_terminal_lokal_pruefen(terminal)
                pid = _start_terminal_pid(terminal, sitzungen)
                anfang = daten.get(terminal["ptyId"])
                if anfang is not None:
                    _, start, _ = naht.terminal_prozess(pid)
                    if (anfang["pid"] == pid and type(start) in (int, float)
                            and anfang["start"] == start):
                        belegt = True
                        continue  # Derselbe Prozess: urspruenglichen Zaehler nie anheben.
                w1 = naht.terminal_schreibzahl(pid)
                frisch = naht.terminale_im(ordner)
                passend = [t for t in frisch if t.get("handle") == terminal["handle"]]
                if len(passend) != 1 or passend[0].get("ptyId") != terminal["ptyId"]:
                    _terminal_sperrt(terminal, "L0: Terminal inzwischen ausgetauscht")
                terminal = passend[0]
                _start_terminal_lokal_pruefen(terminal)
                if type(terminal.get("lastOutputAt")) not in (int, float):
                    _terminal_sperrt(terminal, "L3: kein gemessener Start mit Ausgabezeit")
                _start_terminal_bild(naht, terminal, ordner)
                start = _start_terminal_prozess(naht, terminal, pid, ordner, nur_pwsh=True)
                w2 = naht.terminal_schreibzahl(pid)
                if type(w1) is not int or type(w2) is not int or w1 < 0 or w1 != w2:
                    _terminal_sperrt(terminal, "L3: Schreibzaehler beim Festhalten geaendert")
                neue[terminal["ptyId"]] = {"pid": pid, "start": start, "write_count": w2}
                belegt = True
            except Abbruch as exc:
                if str(exc).startswith("Lebendes Terminal im Ordner; nichts geaendert"):
                    nicht_leer.append(exc)
                else:
                    warnen(exc)
            except Exception as exc:
                warnen(exc)
        if not belegt:
            for exc in nicht_leer:
                warnen(exc)
            if not warnungen:
                warnungen.append("Anfangswert: Fenster vorhanden, keines festgehalten")
        if neue:
            daten.update(neue)
            ziel = naht.start_anfang_datei(ordner)
            temp = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                                 dir=ziel.parent, prefix=ziel.name + ".",
                                                 suffix=".tmp", delete=False) as datei:
                    temp = Path(datei.name)
                    json.dump(daten, datei)
                os.replace(temp, ziel)
            finally:
                if temp is not None:
                    temp.unlink(missing_ok=True)
    except Exception as exc:
        warnen(exc)
    return warnungen


def _leere_terminals_schliessen(naht, ordner, nur_pruefen=False, *, lokaler_beleg=None):
    """E13: alles oder nichts einordnen, je Fenster frisch pruefen, genau ein close.

    Nur die gemeinsame Vorpruefung darf das aufrufen. Mit nur_pruefen=True:
    L0-L3 fuer alle Eintraege, dann ohne close zurueck. Sonst mit frischer
    Zweitpruefung schliessen. Rueckgabe: danach noch lebende Eintraege.
    Kein Warten/Timeout und kein Schliessen im spaeteren W3.
    `lokaler_beleg`: bereits fuer denselben Pfad gepruefter Host-/Repo-Beleg,
    insbesondere bei Orca-Resten ohne Ordner. Ohne Angabe bleiben die Aufrufe gleich.
    """
    lokal = {} if lokaler_beleg is None else {"lokaler_beleg": lokaler_beleg}
    terminale = naht.terminale_im(ordner, **lokal)
    if not terminale:
        return []

    for terminal in terminale:
        _start_terminal_lokal_pruefen(terminal)
    # diagnostics memory: result.worktrees[].sessions[].sessionId/pid (E13).
    sitzungen = _start_terminal_sitzungen(naht, terminale[0])

    def einordnen(terminal):
        pid = _start_terminal_pid(terminal, sitzungen)
        _start_terminal_bild(naht, terminal, ordner)
        start = _start_terminal_prozess(naht, terminal, pid, ordner)
        return terminal, pid, start

    eingeordnet = [einordnen(terminal) for terminal in terminale]
    if nur_pruefen:
        return []  # alle Eintraege als leere Start-Shell belegt; keine Wirkung
    for vorher, pid, start in eingeordnet:
        try:
            frisch = naht.terminale_im(ordner, **lokal)
        except (Abbruch, OSError) as exc:
            _terminal_sperrt(vorher, f"L0: frische Terminal-Liste nicht lesbar: {exc}")
        passend = [t for t in frisch if t.get("handle") == vorher["handle"]]
        if len(passend) != 1:
            _terminal_sperrt(vorher, "L0: Terminal beim Zweitlesen nicht eindeutig vorhanden")
        _start_terminal_lokal_pruefen(passend[0])
        terminal, neuer_pid, neuer_start = einordnen(passend[0])
        if (terminal["ptyId"] != vorher["ptyId"] or neuer_pid != pid or neuer_start != start):
            _terminal_sperrt(terminal, "L1: Shell-Prozess inzwischen ausgetauscht")
        try:
            naht.orca("terminal", "close", "--terminal", terminal["handle"])
        except (Abbruch, OSError) as exc:
            raise Abbruch(f"Leeres Terminal nicht geschlossen ({exc}); nichts geraeumt") from exc
        print(f"Leeres Start-Terminal geschlossen: {terminal['handle']}", file=sys.stderr, flush=True)
    return naht.terminale_im(ordner, **lokal)


def verworfen_vorpruefung(naht, ziel, nr, *, daten=None, praxis=True, rang=False,
                          werkstueck_erlaubt=False, belege=None, abnahme=True):
    """Gemeinsame Vorpruefung von `ende --verworfen`, `ruhen` und Orca-Resten bei `ende`.
    `praxis=False` laesst hier das Praxis-Tor weg: ruhen schliesst kein Ticket (#4649 R5),
    normales ende prueft das Tor selbst (#5329). Vorgabe True = bisheriges Verhalten.
    Mehrseiten-Verwerfen prueft seine Seiten im eigenen Kern; diese Vorpruefung bleibt
    fuer Alt-Verwerfen, ruhen und normales Ende unveraendert.
    `belege` traegt im ordnerlosen Ende den frischen Host-/Repo-/Fehlpfad-Nachweis
    aus `orca_eintrag_ohne_ordner`, nicht bloss die Fern-Freigabe des Aufrufers."""
    if daten is None:
        daten = orca_liste(naht, lokaler_pfad=ziel.pfad)
    if ziel.pfad is not None and os.path.lexists(ziel.pfad):
        if eintrag_finden(daten["worktrees"], ziel.pfad) is None:
            raise Abbruch(f"Orca-Eintrag fehlt fuer {ziel.pfad}; nichts geaendert")
    werk = (werkstuecke_finden(naht, ziel, daten["worktrees"]) if ziel.pfad is not None
            else naht.werkstuecke(nr))
    if werk and not werkstueck_erlaubt:
        raise Abbruch("Werkstueck vorhanden; nichts geaendert")
    pfade = [ziel.pfad] if ziel.pfad is not None else []
    if werkstueck_erlaubt:
        pfade += [w.ziel.pfad for w in werk]
        belege = {norm(ziel.pfad): lokal_belegt(daten, ordner=ziel.pfad)}
        belege.update({norm(w.ziel.pfad): werkstueck_lokal_belegt(naht, w, daten) for w in werk})
    sitzung, grund = _stand_im_ordner(naht, pfade, rang, belege=belege)
    if grund is not None:
        raise Abbruch(f"Orca-Zustand nicht bestimmbar: {grund}; nichts geaendert")
    if sitzung is not None:
        raise KindArbeitet("Kind arbeitet wieder; nichts geschlossen, nichts geraeumt", sitzung=sitzung)
    for pfad in pfade:
        if os.path.lexists(pfad):
            rest = _leere_terminals_schliessen(naht, pfad)
            if rest:
                _terminal_sperrt(rest[0], "nach close noch lebend")
    # Auch ohne Pfad die Vollstaendigkeit der globalen Sitzungsliste belegen.
    agenten_aus(naht.orca("agent", "list"), "nichts geschlossen oder geraeumt", lokal=True)
    if not praxis:
        return "Praxis-Tor entfaellt: ruhen schliesst das Ticket nicht"
    # W17-1: nur bei einem geschlossenen Ticket schaltet der Verworfen-Weg die Abnahme ab.
    frei, tor = praxis_freigabe(naht, nr, ohne_ordner=True, verworfen=True,
                                **({} if abnahme else {"abnahme": False}))
    if not frei:
        raise Abbruch(f"{tor}; nichts geschlossen, nichts geraeumt")
    return tor


def _orca_rest_raeumen(naht, nr, eintrag, vorbereitet="Ticket zu, Zweig gesichert",
                       arbeitet=None, *, tafel_nach_rm=False, nach_rm=None):
    """Orca-Rest-Eintrag nach geprueftem Nachweis austragen (`orca worktree rm` ohne `--force`)
    und gegenlesen. Die Tafel-Handgriff-Zeile fuer „Orca verweigert rm“ bleibt in allen Wegen
    (Stand origin/main); die fuer „Eintrag nach rm noch da oder Gegenlesung unvollstaendig“
    ist nur im Werkstück-Weg (`tafel_nach_rm=True`, Code-Review 2 #4614) - die anderen
    Aufrufer (`_verworfen_ohne_ordner`, `ruhen`) brechen ohne Zeile ab („derselbe Befehl
    setzt fort“, Stand origin/main).
    `nach_rm`: optionaler Wirkungs-Merker unmittelbar nach erfolgreichem rm,
    noch vor der fehleranfaelligen Gegenlesung (Mehrseiten-Verwerfen).
    Meldet rm `selector_not_found`, ist der Ordner weg und der Eintrag von diesem Rechner, ist das
    keine Verweigerung: erst die Gegenlesung entscheidet, `nach_rm` folgt dann nach ihr.
    `arbeitet`: optional, liefert bei verweigertem `rm` die Kennung einer wieder arbeitenden Sitzung;
    dann `_ErneutWarten` statt Handgriff (nur `ruhen`, #4649 E12 W5)."""
    if eintrag is None:
        return
    env = None
    if getattr(naht, "_ende_ticket", None) == str(nr):
        from absender_vormerkung import SESSION_ENV, ende_kennung
        env = dict(os.environ, **{SESSION_ENV: ende_kennung(nr)})
    unbekannt = False
    try:
        naht.orca("worktree", "rm", "--worktree", "id:" + eintrag["id"])
    except (Abbruch, OSError) as exc:
        kennung = arbeitet() if arbeitet is not None else None
        if kennung:
            raise _ErneutWarten(kennung) from exc
        unbekannt = (orca_fehler_code(str(exc)) == "selector_not_found" and eintrag.get("hostId") == "local"
                     and bool(eintrag.get("path")) and _pfad_belegt_weg(eintrag["path"]))
        if not unbekannt:
            versuch = f"orca worktree rm --worktree id:{eintrag['id']}"
            handgriff = f"Arbeitsordner-Eintrag id:{eintrag['id']} in der Orca-App entfernen"
            p = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "halte_tafel.py"), "handgriff",
                 "--ticket", nr, "--handgriff", handgriff, "--vorbereitet",
                 vorbereitet, "--warum", "Orca verweigert rm", f"--versuch={versuch}",
                 "--fehler=" + (str(exc).strip() or type(exc).__name__)],
                env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                **verborgen_kwargs())
            raise Abbruch(f"Handgriff: {handgriff}; Orca verweigert rm: {exc}; "
                          f"Handgriff-Zeile Exit {p.returncode}: {p.stderr.strip()}") from exc
    if nach_rm is not None and not unbekannt:
        nach_rm()
    nach = naht.orca("worktree", "list")
    if nach["truncated"] is not False or any(e["id"] == eintrag["id"] for e in nach["worktrees"]):
        if not tafel_nach_rm:
            raise Abbruch("Orca-Eintrag nach rm noch da oder Gegenlesung unvollstaendig")
        versuch = f"orca worktree rm --worktree id:{eintrag['id']}"
        handgriff = f"Arbeitsordner-Eintrag id:{eintrag['id']} in der Orca-App entfernen"
        p = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "halte_tafel.py"), "handgriff",
             "--ticket", nr, "--handgriff", handgriff, "--vorbereitet",
             vorbereitet, "--warum", "Orca-Eintrag nach rm noch da", f"--versuch={versuch}",
             "--fehler=Orca-Eintrag nach rm noch da oder Gegenlesung unvollstaendig"],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
            check=False, **verborgen_kwargs())
        raise Abbruch(f"Handgriff: {handgriff}; Orca-Eintrag nach rm noch da oder Gegenlesung "
                      f"unvollstaendig; Handgriff-Zeile Exit {p.returncode}: {p.stderr.strip()}")
    if nach_rm is not None and unbekannt:
        nach_rm()


def _herkunft_pruefen(naht, haupt, repo):
    """GitHub-Host UND erwarteter Eigentuemer/Repo vor jedem Mehrseiten-Push."""
    herkunft = naht.git("remote", "get-url", "origin", cwd=haupt).stdout.strip()
    namen = "|".join(re.escape(r) for r in wurzeln.code_repo_varianten(repo))
    if re.fullmatch(rf"(?:https://(?:[^/@]+@)?|ssh://git@|git@)github\.com[/:](?:{namen})(?:\.git)?/?",
                    herkunft, re.IGNORECASE) is None:
        raise Abbruch(f"Repo {haupt}: Herkunft nicht {repo}; nichts geaendert")


def _verwerfen_ordner_handgriff(pfad):
    """Der Handgriff zu einem Ordner ohne brauchbare Git-Verknuepfung, etwa nach halbem Raeumen."""
    return (f"Handgriff: Ordner {pfad} pruefen, Arbeit darin sichern und ihn entfernen, "
            "dann denselben Befehl wiederholen")


def _verwerfen_repo_pruefen(naht, s, folge):
    """Der zu raeumende Ordner teilt das Git-Verzeichnis mit `s.haupt`: nur dort wird gesichert.

    Ein Worktree eines anderen Klons oder ein nicht lesbares Verzeichnis ist ein `Abbruch`."""
    ordner, haupt = git_common_dir(naht, s.ordner), git_common_dir(naht, s.haupt)
    if ordner is None or haupt is None or norm(ordner) != norm(haupt):
        kaputt = ordner is None or not _pfad_steht(Path(s.ordner) / ".git")
        hilfe = _verwerfen_ordner_handgriff(s.ordner) + "; " if kaputt else ""
        raise Abbruch(f"{hilfe}{s.art}: Ordner {s.ordner} gehoert nicht zum Repo {s.haupt} "
                      f"(Git-Verzeichnis {ordner or 'nicht lesbar'}); {folge}")


def _repo_id_oder_keine(naht, haupt):
    """Wie `naht.repo_id(haupt)`, aber None, wenn Orca kein Git-Repo mit diesem Git-Verzeichnis fuehrt.

    Mehrere Treffer und ein nicht lesbares Verzeichnis des Hauptordners bleiben dessen `Abbruch`."""
    verz = git_common_dir(naht, haupt)
    if verz is not None:
        andere = (git_common_dir(naht, r["path"]) for r in orca_repos(naht) if r.get("kind") == "git")
        if not any(a is not None and norm(a) == norm(verz) for a in andere):
            return None
    return naht.repo_id(haupt)


def _ohne_reservierte_marken(daten, ts):
    """Die Ticket-Daten ohne `projekt:<Werkzeug>` und `projekt:<Papier>`: beide nennen kein Fremd-Projekt."""
    reserviert = (f"projekt:{ts.WERKZEUG_PROJEKT}", f"projekt:{ts.PAPIER_PROJEKT}")
    return dict(daten, labels=[m for m in daten["labels"] if m["name"] not in reserviert])


def _projekt_eintrag_handgriff(eintrag):
    """Der eine Handgriff zum Projekt-Eintrag ohne Ordner, mit Id und Pfad."""
    return (f"Handgriff: Projekt-Eintrag id:{eintrag['id']} (Ordner {eintrag['path']} fehlt) in Orca entfernen, "
            "danach denselben Befehl wiederholen")


def _verwerfen_seiten(naht, nr, ziel):
    """Papier, hoechstens ein Projekt, Code; lokale Belege folgen je Ordner/Rest.

    Wie ruhen_ks_bau ist eine gekuerzte Liste hart gesperrt. Ausgelassene
    Fremdhosts sind kein globaler Fehler: jede benutzte Zuordnung wird danach
    einzeln lokal belegt, ohne Ordner gegen Host, Repo und fehlenden Pfad.
    """
    from ticket_sitzung import PAPIER_PROJEKT, WERKZEUG_PROJEKT
    papier, code = _ruhe_seiten(naht, nr, ziel)
    seiten = [papier, code]
    daten = orca_liste_lokal(naht)
    if daten["truncated"] is not False or not isinstance(daten["hostScope"]["omittedHostIds"], list):
        raise Abbruch("Orca-Liste unvollstaendig; nichts geaendert")
    import ticket_sitzung
    projekt = naht.projekt(_ohne_reservierte_marken(
        json.loads(naht.gh("issue", "view", nr, "--json", "number,labels")), ticket_sitzung))
    werk = []
    if projekt not in (None, PAPIER_PROJEKT, WERKZEUG_PROJEKT):
        # Ordner weg, Eintrag noch da: hier setzt kein Lauf fort, nur der Handgriff in Orca.
        soll = norm(naht.werkstueck_pfad(projekt, nr))
        for e in daten["worktrees"]:
            if (e["branch"] is not None and re.fullmatch(rf"refs/heads/ticket/{re.escape(nr)}-.+", e["branch"])
                    and e["hostId"] == "local" and isinstance(e["path"], str) and e["path"]
                    and norm(e["path"]) == soll and not _pfad_steht(e["path"])):
                raise Abbruch(_projekt_eintrag_handgriff(e) + "; nichts geaendert")
    if code.ordner is not None:
        if projekt not in (None, PAPIER_PROJEKT, WERKZEUG_PROJEKT):
            # Vor der Suche: sie meldet einen angegriffenen Ordner ohne Handgriff.
            ort = Path(naht.werkstueck_pfad(projekt, nr))
            if _pfad_steht(ort) and (not _pfad_steht(ort / ".git") or git_common_dir(naht, ort) is None):
                raise Abbruch(_verwerfen_ordner_handgriff(ort)
                              + "; Projekt-Ordner: Rest ohne Git-Verknuepfung; nichts geaendert")
        werk = werkstuecke_finden(naht, ziel, daten["worktrees"], "werkstueck", rest_erlaubt=False)
    else:
        fremd = [p for p in naht.werkstuecke(nr) if norm(p) != norm(papier.soll)]
        if fremd:
            raise Abbruch(f"Handgriff: auf {nr}, dann wiederholen; Projekt-Ordner ohne Code-Ordner; nichts geaendert")
    if werk:
        w = werk[0]
        if projekt in (None, PAPIER_PROJEKT, WERKZEUG_PROJEKT):
            raise Abbruch("Projekt-Werkstueck ohne Projekt-Marke; nichts geaendert")
        if norm(w.grundkopie) != norm(naht.grundkopie_pfad(projekt)):
            raise Abbruch("Projekt-Werkstueck gehoert nicht zur Grundkopie; nichts geaendert")
        seiten.insert(1, _RuheSeite("projekt", projekt + ":", w.grundkopie, w.ziel.pfad, w.ziel.pfad))
    elif projekt not in (None, PAPIER_PROJEKT, WERKZEUG_PROJEKT):
        haupt = Path(naht.grundkopie_pfad(projekt))
        seiten.insert(1, _RuheSeite("projekt", projekt + ":", haupt, None,
                                    Path(naht.werkstueck_pfad(projekt, nr))))
    return seiten, code, projekt, werk, daten


def _verwerfen_fremdordner_pruefen(naht, nr):
    """Fehlt hier Papier-, Code- oder Projekt-Ordner: kein anderer Rechner darf einen Ordner des Tickets fuehren.

    Der Aufrufer ruft nur, wenn hier selbst ein Ordner steht; `--rechner` wuerde dann im Kreis verweisen,
    darum nennt der Abbruch den Handgriff am anderen Rechner.
    Ein nicht einsehbarer Rechner ist ein lauter Hinweis, kein Abbruch."""
    eintraege, selektoren, luecken = lage_eintraege(
        naht, "Orca-Liste unvollstaendig; nichts geaendert", spiegel_hinweis=False)
    for eintrag in eintraege:
        if re.fullmatch(rf"refs/heads/ticket/{re.escape(nr)}-.+", eintrag.get("branch") or "") is None:
            continue
        sel = selektoren.selektor(eintrag)
        if sel or eintrag.get("hostId") not in (None, "local"):
            rechner = sel[1] if sel else eintrag["hostId"]
            raise Abbruch(f"Ordner von #{nr} liegen hier und am Rechner {rechner}; Handgriff: den Ordner auf "
                          f"{rechner} dort sichern (pushen) und entfernen, dann denselben Befehl wiederholen; "
                          "nichts geaendert")
    for host, selektor, grund, _ in luecken:
        print(f"Hinweis: Rechner {selektor_umgebung(selektor) or host} ({host}) nicht einsehbar, ein Ordner von "
              f"#{nr} dort ist nicht ausgeschlossen: {grund}", file=sys.stderr, flush=True)


def _verwerfen_vermerk_pruefen(naht, seiten, marken):
    """Alle Staende aller bisherigen Vermerke muessen frisch auf origin belegt sein.

    Beleg ist der Zweig auf origin oder, wenn er fehlt oder den Stand nicht enthaelt, origin/main
    derselben Seite (der Aufrufer hat unmittelbar davor `fetch origin` gefahren).
    """
    for paar in set().union(*marken):
        if paar == "ks-bau:kein-zweig":
            continue
        name, sha = paar.rsplit("@", 1)
        passend = [s for s in seiten if (name.startswith(s.praefix) if s.praefix else ":" not in name)]
        if len(passend) != 1:
            raise Abbruch("Vermerk: Seite nicht bestimmbar; nichts geraeumt")
        s = passend[0]
        name = name.removeprefix(s.praefix)
        remote = _remote_kopf(naht, name, s.haupt)
        if remote:
            _remote_holen(naht, name, remote, s.haupt)
            # 128 (Commit hier unbekannt) entscheidet erst die Pruefung gegen origin/main mit klarem Grund.
            if not naht.git("merge-base", "--is-ancestor", sha, remote, erlaubt=(0, 1, 128),
                            cwd=s.haupt).returncode:
                continue
        beleg = naht.git("merge-base", "--is-ancestor", sha, "origin/main", erlaubt=(0, 1, 128),
                         cwd=s.haupt).returncode
        if beleg == 128:
            raise Abbruch(f"Vermerk: Commit hier unbekannt oder origin/main nicht pruefbar: {paar}; nichts geraeumt")
        if beleg:
            lage = "nicht auf origin enthalten" if remote else "nicht auf origin"
            raise Abbruch(f"Vermerk: Stand {lage}, auch nicht in origin/main: {paar}; nichts geraeumt")


def _verwerfen_seite_raeumen(naht, nr, s, struktur, werk, kopf, zweige, sicherungen, reste, wirkungen,
                             *, ruhe_pruefen, frisch_pruefen, versucht, ausgetragen):
    """Eine frisch gepruefte Seite raeumen und jede einzelne Wirkung festhalten.

    `ruhe_pruefen(pfade)` liest Sitzungen und Terminals der Seite unmittelbar vor ihrer ersten Wirkung.
    `frisch_pruefen()` liest Sauberkeit, Zweigname und HEAD des Ordners nach dem Austrag der Reste erneut.
    Bei Papier und Code liegt zwischen ihm und `orca worktree rm` nur die Sitzungs- und Terminal-Lesung.
    Beim Projekt folgt er auf die Loeschung der weiteren Zweige, unmittelbar vor `werkstueck_raeumen()`;
    dieses liest vor `git worktree remove` Status, ignorierte Dateien, HEAD-Zweig, Sitzungen und
    Terminals selbst, den HEAD aber nur als Vorfahr des gesicherten Stands. Den Ticket-Zustand liest es
    ueber `vor_wirkung` vor jeder seiner Wirkungen.
    Orca-Reste der Seite (samt Git-Registrierung) gehen vor ihrem Ordner; ein Projekt wird erst nach
    frischem Beleg seines Stands auf origin (schon gelandet: origin/main) geraeumt.
    Merker werden nach erfolgreichem Eingriff VOR dessen Gegenlesung gesetzt: `wirkungen` fuer belegte
    Wirkungen, `ausgetragen` (Art, Pfad) fuer einen Orca-/Git-Austrag, dessen Ordner noch zu belegen ist.
    `versucht` (Art, Pfad) steht VOR dem Raeum-Aufruf eines Ordners: scheitert er, prueft der Aufrufer,
    ob die Seite unveraendert ist.
    Entfernte Ordner erkennt der Aufrufer auch bei fehlgeschlagener rm-Antwort.
    Vor jeder einzelnen Wirkung wird der Ticket-Zustand frisch gelesen (`zu_pruefen`, je ein gh-Aufruf).
    """
    zu_pruefen = functools.partial(_verwerfen_ticket_zu_pruefen, naht, nr)

    def wirkt():
        wirkungen.append(s.art)

    def ausgetragen_merken():
        ausgetragen.append((s.art, s.ordner))

    def versuch_merken():
        versucht.append((s.art, s.ordner))

    namen = {l: n for l, n, _ in sicherungen if l}
    eigene_reste = [e for rs, e in reste if rs.art == s.art]
    if eigene_reste and s.ordner is not None:
        # Alle Orte der Seite vor ihrer ersten Wirkung, auch der Ordner neben einem Rest.
        ruhe_pruefen([s.ordner, *(e["path"] for e in eigene_reste)])
    # Reste zuerst: solange der Code-Ordner steht, findet ihn die Wiederholung als Ziel (D3).
    for e in eigene_reste:
        ruhe_pruefen([e["path"]])
        if _pfad_steht(e["path"]):
            raise Abbruch(f"Pfad inzwischen vorhanden: {e['path']}; nichts geraeumt")
        # Kinder frisch unmittelbar vor dem Austrag: die erlaubten sind jetzt weg, jedes uebrige sperrt.
        daten = naht.orca("worktree", "list")
        if daten["truncated"] is not False or any(
                x.get("parentWorktreeId") == e["id"] or (x["id"] == e["id"] and x["childWorktreeIds"])
                for x in daten["worktrees"]):
            raise Abbruch(f"Orca-Kinder am Eintrag {e['id']} oder Orca-Liste unvollstaendig; nichts geraeumt")
        zu_pruefen()
        _orca_rest_raeumen(naht, nr, e, nach_rm=wirkt)
        zu_pruefen()
        _ruhe_registrierung_austragen(naht, replace(s, soll=Path(e["path"])), nach_rm=wirkt)
    if s.ordner is not None:
        _, eintrag, beleg, _ = struktur[s.art]
        if s.art == "projekt":
            # Der einzige benannte Stand: frisch auf origin lesen; schon gelandet zaehlt origin/main.
            gegen, zweig = "origin/main", werk[0].ziel.zweig
            if zweig in namen:
                try:
                    gegen = _remote_kopf(naht, namen[zweig], s.haupt)
                    if not gegen:
                        raise Abbruch("Remote-Zweig fehlt")
                    _remote_holen(naht, namen[zweig], gegen, s.haupt)
                    if naht.git("merge-base", "--is-ancestor", kopf, gegen, erlaubt=(0, 1),
                                cwd=s.haupt).returncode:
                        raise Abbruch("Stand nicht im frisch gelesenen Remote-Stand")
                except (Abbruch, OSError) as exc:
                    raise Abbruch(f"Projekt-Ordner und Zweig behalten, Remote-Sicherung fehlt auf origin: "
                                  f"{namen[zweig]} ({exc})") from exc
            ruhe_pruefen([s.ordner])
            # Orca-Rest-Nachweis verlangt ALLE Projekt-Zweige weg.
            for z, ungelandet in zweige:
                if z != werk[0].ziel.zweig:
                    zu_pruefen()
                    restzweig_entfernen(naht, z, namen.get(z, z) if ungelandet else None,
                                        cwd=s.haupt, nach_loeschen=wirkt)
            # Nach dem Loeschen: `werkstueck_raeumen()` belegt den HEAD nur als Vorfahr, nicht als gleich.
            frisch_pruefen()
            werkstueck_raeumen(naht, werk[0], beleg, steuer_id=struktur["code"][1]["id"],
                               gesichert=gegen, nach_rm=ausgetragen_merken, vor_rm=versuch_merken,
                               vor_wirkung=zu_pruefen)
            wirkt()
        else:
            _einordnung_protokoll_sichern(s.ordner, nr, s.art)
            zu_pruefen()
            frisch_pruefen()
            ruhe_pruefen([s.ordner])
            versuch_merken()
            naht.orca("worktree", "rm", "--worktree", "id:" + eintrag["id"])
            ausgetragen_merken()
            if _pfad_steht(s.ordner):
                raise Abbruch("rm Exit 0, Ordner noch da")
            wirkt()
            if eintrag_finden(orca_eintraege(naht, lokaler_pfad=s.ordner, beleg=beleg), s.ordner):
                raise Abbruch("Orca-Eintrag nach rm noch da")
    else:
        zu_pruefen()
        _ruhe_registrierung_austragen(naht, s, nach_rm=wirkt)
    _ruhe_zweige_raeumen(naht, nr, zweige, namen, s.haupt, vor_loeschen=zu_pruefen, nach_loeschen=wirkt)


def _verwerfen_seite_unveraendert(naht, s, kopf, beleg):
    """Nach gescheitertem Raeum-Aufruf: True nur bei vollem Beleg, dass nichts weggenommen wurde.

    Verlangt Git-Registrierung, Git-Verzeichnis, lesbaren und leeren Status, denselben HEAD und den
    Orca-Eintrag. Jede unlesbare Antwort ist False."""
    try:
        liste = naht.git("worktree", "list", "--porcelain", "-z", cwd=s.haupt)
        if lesung_vollstaendig(liste, f"worktree list --porcelain {s.haupt}"):
            return False
        if not any(z.startswith("worktree ") and norm(z[9:]) == norm(s.ordner) for z in liste.stdout.split("\0")):
            return False
        _verwerfen_repo_pruefen(naht, s, "nach Raeum-Fehler")
        status = naht.git("--no-optional-locks", "status", "--porcelain", "--untracked-files=all", cwd=s.ordner)
        if lesung_vollstaendig(status, f"status {s.ordner}") or status.stdout.strip():
            return False
        if naht.git("rev-parse", "HEAD", cwd=s.ordner).stdout.strip() != kopf:
            return False
        eintraege = orca_eintraege(naht, lokaler_pfad=s.ordner, beleg=beleg)
        return eintrag_finden(eintraege, s.ordner) is not None
    except (Abbruch, OSError, ValueError, KeyError, TypeError):
        return False


def _liegt_in(naht, haupt, kopf, staende, erlaubt=(0, 1)):
    """True, wenn `kopf` Vorfahr (oder gleich) eines der `staende` im Repo `haupt` ist."""
    return any(naht.git("merge-base", "--is-ancestor", kopf, stand, erlaubt=erlaubt, cwd=haupt).returncode == 0
               for stand in staende)


def _verwerfen_lose_koepfe_pruefen(naht, nr, s, roh, wege, plan):
    """Registrierungen von Hand geloeschter Ordner, die der Lauf austraegt: ihr HEAD muss gesichert sein.

    `roh` = `worktree list --porcelain -z` im Repo der Seite, `wege` = normierte Pfade, die der Lauf austragen wuerde,
    `plan` = Sicherungsplan der Seite. Ein HEAD auf einem Ticket-Zweig haengt an diesem Zweig. Jeder andere ist nach
    dem Austrag unter Umstaenden unerreichbar; unlesbar zaehlt wie nicht gesichert."""
    staende = [*(sha for _, _, sha in plan[0]), *(sha for _, sha in plan[1]), "origin/main"]
    for eintrag in roh.split("\0\0"):
        zeilen = eintrag.split("\0")
        if not zeilen[0].startswith("worktree ") or norm(zeilen[0][9:]) not in wege or _pfad_steht(zeilen[0][9:]):
            continue
        if any(z.startswith(f"branch refs/heads/ticket/{nr}-") for z in zeilen):
            continue
        kopf = next((z[5:] for z in zeilen if z.startswith("HEAD ")), "")
        if kopf and _liegt_in(naht, s.haupt, kopf, staende, erlaubt=(0, 1, 128)):
            continue
        raise Abbruch(f"{s.art}: Ordner {zeilen[0][9:]} fehlt, sein Commit {kopf or 'unlesbar'} liegt in keinem "
                      f"gesicherten Stand und nicht in origin/main; Handgriff: `git branch ticket/{nr}-rest "
                      f"{kopf or '<commit>'}` im Repo {s.haupt}, danach denselben Befehl wiederholen; nichts geaendert")


class _TicketNichtZu(Abbruch):
    """Waehrend des Raeumens ist das Ticket nicht belegt zu: keine weitere Raeum-Wirkung."""


class _TicketOffen(_TicketNichtZu):
    """Belegt wieder offen: auch am Ticket nichts mehr, weder schliessen noch oeffnen."""


def _verwerfen_ticket_zu_pruefen(naht, nr):
    try:
        zustand = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        raise _TicketNichtZu(f"Ticket-Zustand unlesbar: {exc}") from exc
    if zustand == "OPEN":
        raise _TicketOffen("Ticket inzwischen wieder geoeffnet")
    if zustand != "CLOSED":
        raise _TicketNichtZu(f"Ticket-Zustand unlesbar: {zustand}")


def _verwerfen_projekt_rest(naht, struktur, seiten):
    """Orca-Eintrag des Projekts, dessen Ordner schon weg ist, sonst None.

    Nur fuer die Meldung nach dem Schliessen: eine unlesbare Liste nennt den Eintrag vorsorglich."""
    ordner = next((s.ordner for s in seiten if s.art == "projekt"), None)
    if ordner is None or not _pfad_belegt_weg(ordner):
        return None
    eintrag = struktur["projekt"][1]
    try:
        noch_da = any(e["id"] == eintrag["id"] for e in naht.orca("worktree", "list")["worktrees"])
    except (Abbruch, OSError, ValueError, KeyError, TypeError):
        noch_da = True      # die Ursache des Abbruchs steht schon in der Meldung
    return eintrag if noch_da else None


def _verwerfen_ruecknahme(naht, nr, text):
    """Lesefehler verdecken weder Ursache noch den Versuch des Wiederoeffnens."""
    try:
        jetzt = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
        if jetzt not in ("OPEN", "CLOSED"):
            raise Abbruch(f"Ticket-Zustand unlesbar: {jetzt}")
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        text += f"; Ticket-Zustand nach Abbruch nicht lesbar: {exc}"
        jetzt = None  # Externe Lesung ausgefallen: reopen trotzdem versuchen.
    if jetzt == "OPEN":
        # `gh issue close` gescheitert oder schon fremd wieder geoeffnet: nichts zurueckzunehmen.
        return text + "; Ticket ist offen"
    hinweis = _wieder_oeffnen(naht, nr, "ende --verworfen abgebrochen: " + text)
    if hinweis:
        return text + "; in diesem Lauf geschlossen; Wiederoeffnen gescheitert" + hinweis
    return text + "; Ticket in diesem Lauf geschlossen und wieder geoeffnet"


def verwerfen_ks_bau(naht, nr, wort, ziel=None, *, handgriffe=None, ordnerlos_erlaubt=False):
    """B'5.5: alle Seiten lesen, sichern, schliessen, Papier/Projekt/Code raeumen.

    Kein Warten, kein Praxis-Ausfall-Bypass. Nach Schliessen sperrt jedes lebende
    Terminal, auch eine leere Start-Shell. Vor erster Raeumwirkung wird nur ein
    hier geschlossenes Ticket zurueckgenommen; danach bleibt es geschlossen.
    Zweig-Loeschung und Orca-/Git-Austrag sind bereits Raeumwirkungen, ebenso ein gescheiterter
    Raeum-Aufruf, nach dem der Ordner nicht nachweislich unveraendert ist. Auch Strg+C
    und `SystemExit` nach dem Sichern laufen ueber dieselbe Ruecknahme und Meldung.
    Vor jeder Seite wird das Ticket gelesen: offen oder unlesbar beendet den Lauf ohne
    weitere Raeum-Wirkung. Ein belegt offenes Ticket wird weder geschlossen noch geoeffnet; ist es
    nur unlesbar und noch nichts geraeumt, wird ein hier geschlossenes wieder geoeffnet.
    Nach der letzten Seite wird es nochmals gelesen: offen ist ein Fehler, unlesbar nur ein Hinweis.
    Jeder stehende Ordner muss einen leeren Status haben; sonst Handgriff, nie Loeschung der Reste.

    Vor jeder Wirkung teilt jeder vorhandene Ordner Git-Verzeichnis und Orca-Repo mit seinem Hauptklon;
    vor dem Schliessen liegt sein HEAD in einem gesicherten Stand der Seite oder in ihrem origin/main.
    Fehlt ein Ordner, den der Lauf austragen wuerde, und liegt sein HEAD weder auf einem Ticket-Zweig noch in
    einem Stand des Sicherungsplans oder in origin/main, endet der Lauf vor jeder Wirkung mit dem Handgriff.
    Orca-Eintraege fremder Repos zaehlen nicht, mit oder ohne Ordner. Ein Projekt-Eintrag ohne Ordner
    ist ein Handgriff in Orca, kein Fortsetzen.

    Ein stehender Ordner ausserhalb der geprueften Seiten sperrt vor jeder Wirkung: ohne Code-Ziel an
    beiden Code-Orten, sonst bei lokalem Orca-Eintrag des Tickets in einem Repo der Seiten. War das
    Ticket beim ersten Lesen zu und ist es vor dem Schliessen offen, endet der Lauf.
    "Bereits verworfen und geraeumt" gilt nur, wenn die Vermerke jeden ungelandeten origin-Stand nennen.
    """
    from ticket_sitzung import WERKZEUG_PROJEKT, _projekt_repo
    from welle_merge import TICKET_REPO
    if not wort or not wort.strip():
        raise Abbruch("--hans-wort Pflicht")
    doppelt = zweiter_code_ordner(naht, nr)
    if doppelt:
        raise Abbruch(doppelt)
    seiten, code, projekt, werk, daten = _verwerfen_seiten(naht, nr, ziel)
    repo_wurzeln = orca_repo_wurzeln(naht)
    vorhanden = [s for s in seiten if s.ordner is not None]
    if not vorhanden and not ordnerlos_erlaubt:
        ordnerlos_pruefen(naht, nr, "ende")

    def handgriff(pfad, grund):
        return Abbruch(f"Handgriff: Ordner {pfad} pruefen, Arbeit darin sichern und ihn entfernen "
                       f"(oder wieder in Orca eintragen), dann denselben Befehl wiederholen; {grund}; "
                       "nichts geaendert")

    if code.ordner is None:
        # Fuehrt Git den Code-Ordner nicht mehr, zaehlt die Platte: beide moeglichen Orte des Tickets.
        from ticket_sitzung import basis
        with _orts_fehler():
            dach = basis(SimpleNamespace(worktrees_dir=None))
        for ort in _ticket_orte(wurzeln.CODE_ORDNERNAME, nr, dach):
            if _pfad_steht(ort):
                raise handgriff(ort, "Code-Ordner ohne Git-Registrierung")
    for s in seiten:
        # Ein gescheitertes Raeumen kann die Registrierung schon ausgetragen haben.
        if s.art == "papier" and s.ordner is None and s.soll is not None and _pfad_steht(s.soll):
            raise handgriff(s.soll, "Papier-Ordner ohne Git-Registrierung")
    struktur, belege, repo_ids = {}, {}, {}
    for s in seiten:
        if not (s.haupt / ".git").exists():
            raise Abbruch(f"{s.art}: Repo {s.haupt} ist kein Git-Ordner; nichts geaendert")
        _herkunft_pruefen(naht, s.haupt, TICKET_REPO if s.art == "papier" else
                          _projekt_repo(WERKZEUG_PROJEKT if s.art == "code" else projekt))
        # Ein Projekt ohne eigenen Ordner darf in Orca fehlen (dann keine Zuordnung).
        repo_ids[s.art] = (_repo_id_oder_keine(naht, s.haupt) if s.art == "projekt" and s.ordner is None
                           else naht.repo_id(s.haupt))
        if s.ordner is not None:
            # Etwa nach einem rm, das den Eintrag austrug und den Ordner stehen liess: nie selbst loeschen.
            if eintrag_finden(daten["worktrees"], s.ordner) is None:
                raise handgriff(s.ordner, "Orca-Eintrag fehlt")
            _verwerfen_repo_pruefen(naht, s, "nichts geaendert")
            b = _ruhe_seite_vorpruefen(naht, nr, s, repo_wurzeln)
            if b[1]["repoId"] != repo_ids[s.art]:
                raise Abbruch(f"{s.art}: Orca-Eintrag von {s.ordner} gehoert nicht zum Repo {s.haupt}; "
                              "nichts geaendert")
            struktur[s.art] = b
            belege[norm(s.ordner)] = b[2]
            if s.art != "code" and b[1]["childWorktreeIds"]:
                raise Abbruch(f"{s.art}: Orca-Kinder vorhanden; nichts geaendert")
    # Jeder fehlende Orca-Pfad wird einer geprueften Seite zugeordnet, nie blind dem Code.
    reste = []
    for e in daten["worktrees"]:
        if e["branch"] is None or re.fullmatch(rf"refs/heads/ticket/{re.escape(nr)}-.+", e["branch"]) is None:
            continue
        if not isinstance(e["path"], str) or not e["path"]:
            raise Abbruch("Orca-Rest ohne lesbaren Pfad")
        if _pfad_steht(e["path"]):
            # Ein stehender lokaler Ordner neben den geprueften wird nie still uebergangen; fremde Repos zaehlen nicht.
            if (e["hostId"] == "local" and norm(e["path"]) not in {norm(s.ordner) for s in vorhanden}
                    and e["repoId"] in repo_ids.values()):
                raise handgriff(e["path"], "Orca-Eintrag ausserhalb der geprueften Ordner")
            continue
        passend = [s for s in seiten if e["repoId"] == repo_ids[s.art]]
        if e["hostId"] == "local" and not passend:
            continue    # fremdes Repo: wie beim stehenden Pfad weder pruefen noch anfassen
        if e["hostId"] != "local" or len(passend) != 1:
            raise Abbruch(f"Orca-Rest id:{e['id']} (Pfad {e['path']}): Host oder Repo nicht belegt; "
                          "nichts geaendert")
        if passend[0].art == "projekt":
            raise Abbruch(_projekt_eintrag_handgriff(e) + "; nichts geaendert")
        reste.append((passend[0], e))
        belege[norm(e["path"])] = True
    # Nur der Code-Eintrag darf Kinder haben, und nur solche, die vor ihm geraeumt werden (Papier, Projekt).
    davor = {b[1]["id"] for art, b in struktur.items() if art != "code"}
    davor.update(e["id"] for s, e in reste if s.art != "code")
    for s, e in reste:
        kinder = e["childWorktreeIds"]
        if not isinstance(kinder, list) or any(k not in (davor if s.art == "code" else ()) for k in kinder):
            raise Abbruch("Orca-Rest: Kinder nicht belegt; nichts geaendert")
    pfade = [s.ordner for s in vorhanden] + [e["path"] for _, e in reste]

    def ruhe_pruefen(nur=None, *, nach_schliessen=False):
        orte = pfade if nur is None else nur
        agenten_aus(naht.orca("agent", "list"), "nichts geraeumt", lokal=True)
        sitzung, grund = _stand_im_ordner(naht, orte, rang=True, belege=belege)
        if grund is not None:
            raise Abbruch(f"Orca-Zustand nicht bestimmbar: {grund}; nichts geraeumt")
        if sitzung is not None:
            raise KindArbeitet("Kind arbeitet wieder; nichts geraeumt", sitzung=sitzung)
        for p in orte:
            if nach_schliessen or not _pfad_steht(p):
                if naht.terminale_im(p, lokaler_beleg=belege[norm(p)]):
                    raise Abbruch("Lebendes Terminal im Ordner; nichts geraeumt")
            else:
                _leere_terminals_schliessen(naht, p, nur_pruefen=True,
                                           lokaler_beleg=belege[norm(p)])

    def frisch(s, koepfe):
        if s.ordner is None:
            if s.soll is not None and _pfad_steht(s.soll):
                raise Abbruch("Pfad inzwischen vorhanden; nichts geraeumt")
            return
        _verwerfen_repo_pruefen(naht, s, "nichts geraeumt")
        zweig, _, _, z = struktur[s.art]
        ign, _ = ordner_sauber_pruefen(naht, z, koepfe[s.art])
        if s.art == "projekt":
            werk[0].ignoriert = ign      # `werkstueck_raeumen()` vergleicht gegen diesen Stand
        # Auch reine Loeschungen halten an: ohne `--force` raeumt sie niemand, und sie koennen der Rest
        # eines gescheiterten Raeumens sein.
        status = naht.git("--no-optional-locks", "status", "--porcelain", "--untracked-files=all",
                          cwd=s.ordner).stdout.strip()
        if status:
            name = "Projekt-Werkstueck" if s.art == "projekt" else f"{s.art}-Ordner"
            raise Abbruch(f"Handgriff: Ordner {s.ordner} pruefen, Arbeit darin sichern und ihn entfernen, "
                          f"dann denselben Befehl wiederholen; {name} unsauber: {status}; nichts geraeumt")
        if naht.git("rev-parse", "--abbrev-ref", "HEAD", cwd=s.ordner).stdout.strip() != zweig:
            raise Abbruch("Zweigname seit Sicherung bewegt; nichts geraeumt")
        if naht.git("rev-parse", "HEAD", cwd=s.ordner).stdout.strip() != koepfe[s.art]:
            raise Abbruch("HEAD seit der Sicherung bewegt; nichts geraeumt")

    ruhe_pruefen()
    koepfe = {s.art: naht.git("rev-parse", "HEAD", cwd=s.ordner).stdout.strip() for s in vorhanden}
    for s in vorhanden:
        frisch(s, koepfe)
    zustand = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
    if zustand not in ("OPEN", "CLOSED"):
        raise Abbruch("Ticket-Zustand unlesbar")
    # Nur ein offenes Ticket braucht die Abnahme; geschlossen = nur noch raeumen (wie der Alt-Weg).
    frei, tor = praxis_freigabe(naht, nr, verworfen=True, code=code_seite(naht, code.ordner),
                                abnahme=zustand == "OPEN")
    if not frei:
        raise Abbruch(tor + "; nichts geschlossen, nichts geraeumt")
    hinweise = [z for z in tor.splitlines() if z.startswith("Hinweis:")]
    if hinweise:        # wie `verworfen_ablegen()`: vor dem ersten Push, nicht in der Ergebniszeile
        print("\n".join(hinweise), flush=True)
    for s in seiten:
        naht.git("fetch", "origin", cwd=s.haupt)
    zweige = {s.art: _ticket_zweige(naht, nr, s.haupt) for s in seiten}
    # Ein anderswo ausgecheckter Ticket-Zweig liesse spaeter `git branch -D` nach dem Schliessen scheitern.
    listen = {}
    for s in seiten:
        liste = naht.git("worktree", "list", "--porcelain", "-z", cwd=s.haupt)
        listen[s.art] = liste.stdout
        warn = lesung_vollstaendig(liste, f"worktree list --porcelain {s.haupt}")
        if warn:
            raise Abbruch(f"worktree list --porcelain {s.haupt}: Lesung unvollständig: {warn}; nichts geaendert")
        eigene = {norm(p) for p in (s.ordner, s.soll) if p is not None}
        eigene.update(norm(e["path"]) for rs, e in reste if rs.art == s.art)
        for z, _ in zweige[s.art]:
            ort = _zweig_ausgecheckt_pfad(liste.stdout, z)
            if ort is not None and norm(ort) not in eigene:
                raise Abbruch(f"Ticket-Zweig {z} in anderem Worktree ausgecheckt ({ort}); nichts geaendert")
    plaene = {s.art: _ruhe_sichern_planen(naht, nr, zweige[s.art], None, s.haupt, ks_bau=True,
                                          alle_origin=True) for s in seiten}
    for s in seiten:
        wege = {norm(e["path"]) for rs, e in reste if rs.art == s.art}
        if s.ordner is None and s.soll is not None:
            wege.add(norm(s.soll))
        _verwerfen_lose_koepfe_pruefen(naht, nr, s, listen[s.art], wege, plaene[s.art])
    marken = _verworfen_marken(_verworfen_kommentare(naht, nr), nr)
    fortsetzung = zustand == "CLOSED" and bool(marken)
    if fortsetzung:
        _verwerfen_vermerk_pruefen(naht, seiten, marken)
    if (not fortsetzung and not ordnerlos_erlaubt and vorhanden
            and any(s.ordner is None for s in seiten)):
        _verwerfen_fremdordner_pruefen(naht, nr)
    if not any(a or b for a, b in plaene.values()) and not fortsetzung:
        raise Abbruch("kein ungelandeter Zweig; normales ende benutzen")
    genannt = set().union(*marken)
    if (fortsetzung and not vorhanden and not reste and not any(zweige.values())
            and all(f"{s.praefix}{name}@{sha}" in genannt for s in seiten for _, name, sha in plaene[s.art][0])):
        # Ein frueherer Lauf kann nach der letzten Raeumung abgebrochen sein. Nur eine belegt fehlende
        # Marke `laeuft` laesst den Nachzug aus; unlesbar zieht nach (nur warnend).
        from ticket_sitzung import LABEL_LAEUFT
        try:
            labels = json.loads(naht.gh("issue", "view", nr, "--json", "labels"))["labels"]
            nachziehen = any(le["name"] == LABEL_LAEUFT for le in labels)
        except (Abbruch, OSError, ValueError, KeyError, TypeError):
            nachziehen = True
        return ergebnis(nr, "zu", "weg", "weg", "weg", 0, "; ".join(filter(None, (
            "bereits verworfen und geraeumt", abschluss_nachziehen(naht, nr) if nachziehen else ""))))
    st, herkunft = naht.stellung(nr)
    handgriff_plan = handgriffe_vorab(naht, nr, handgriffe, st) if zustand == "OPEN" else None
    ruhe_pruefen()
    for s in vorhanden:
        rest = _leere_terminals_schliessen(naht, s.ordner, lokaler_beleg=belege[norm(s.ordner)])
        if rest:
            _terminal_sperrt(rest[0], "nach close noch lebend")
    # Je Zweigname genau ein Stand: die Push-Ergebnisse stehen hinten und loesen den Stand davor ab.
    je_name, sich, schon = {}, {}, []
    try:
        for s in seiten:
            def melden(e, praefix=s.praefix):
                schon.append(f"{praefix}{e[1]}@{e[2]}")
            sich[s.art] = _ruhe_sichern_ausfuehren(naht, plaene[s.art], s.haupt, melden=melden)
            je_name.update({s.praefix + n: Sicherung(sha, n, s.praefix, s.haupt) for _, n, sha in sich[s.art]})
        # Geraeumt wird der Ordner: sein festgehaltener Stand muss in einem gesicherten liegen.
        for s in vorhanden:
            staende = [*(sha for _, _, sha in sich[s.art]), "origin/main"]
            if not _liegt_in(naht, s.haupt, koepfe[s.art], staende):
                raise Abbruch(f"{s.art}: Stand {koepfe[s.art]} im Ordner {s.ordner} liegt in keinem gesicherten "
                              "Stand und nicht in origin/main")
    except (Abbruch, OSError, KeyboardInterrupt, SystemExit) as exc:
        text = str(exc)
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            text = f"abgebrochen ({type(exc).__name__}) {text}".rstrip()
        stand = ", ".join(dict.fromkeys(schon)) or "nichts"
        raise Abbruch(f"{text}; schon gesichert: {stand}; nichts geschlossen oder geraeumt") from exc
    sicherungen = list(je_name.values())
    wirkungen, versucht, ausgetragen, abgesetzt = [], [], [], []
    try:
        # Merker unmittelbar vor `gh issue close`: auch eine gescheiterte Gegenlesung danach wird
        # zurueckgenommen, ein fremdes Schliessen oder ein Abbruch davor nie.
        _verworfen_abschliessen(
            naht, nr, sicherungen, wort, tor, handgriff_plan=handgriff_plan, stellung=st,
            herkunft=herkunft, kein_code=not sich["code"], beim_schliessen=lambda: abgesetzt.append(True),
            war_zu=zustand == "CLOSED")
        ruhe_pruefen(nach_schliessen=True)
        for s in seiten:
            ruhe_pruefen(nach_schliessen=True)
            frisch(s, koepfe)
            _verwerfen_ticket_zu_pruefen(naht, nr)
            _verwerfen_seite_raeumen(naht, nr, s, struktur, werk, koepfe.get(s.art),
                                     zweige[s.art], sich[s.art], reste, wirkungen,
                                     ruhe_pruefen=functools.partial(ruhe_pruefen, nach_schliessen=True),
                                     frisch_pruefen=functools.partial(frisch, s, koepfe),
                                     versucht=versucht, ausgetragen=ausgetragen)
            # Entfernte Pfade nicht erneut als aktive Arbeitsorte befragen.
            pfade[:] = [p for p in pfade if not (s.ordner is not None and norm(p) == norm(s.ordner))
                        and not any(rs.art == s.art and norm(p) == norm(e["path"]) for rs, e in reste)]
    except (Abbruch, OSError, ValueError, KeyError, TypeError, KeyboardInterrupt, SystemExit) as exc:
        entfernte = [s.art for s in vorhanden if _pfad_belegt_weg(s.ordner)]
        ordner = {s.art: s for s in vorhanden}
        # Gescheiterter Raeum-Aufruf, Ordner steht noch: ohne vollen Beleg gilt er als angegriffen.
        teilweise = [p for art, p in versucht
                     if (art, p) not in ausgetragen and not _pfad_belegt_weg(p)
                     and not _verwerfen_seite_unveraendert(naht, ordner[art], koepfe[art], struktur[art][2])]
        wirkung = bool(wirkungen or ausgetragen or entfernte or teilweise)
        nicht_zu = isinstance(exc, _TicketNichtZu)
        text = str(exc)
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            text = f"abgebrochen ({type(exc).__name__}) {text}".rstrip()
        stand = list(dict.fromkeys(wirkungen + entfernte))
        if nicht_zu and not stand and not ausgetragen:
            text += "; nichts geraeumt"
        if not wirkung and abgesetzt and not isinstance(exc, _TicketOffen):
            text = _verwerfen_ruecknahme(naht, nr, text)
        if wirkung:
            if not nicht_zu:
                text += "; Ticket zu"
            if stand:
                text += "; bereits geraeumt: " + ", ".join(stand)
            for art, pfad in ausgetragen:
                if not _pfad_belegt_weg(pfad):
                    text += (f"; {'Git' if art == 'projekt' else 'Orca'}-Eintrag ausgetragen, "
                             f"Ordner steht oder nicht lesbar: {pfad}")
            for pfad in teilweise:
                text += (f"; teilweise geraeumt oder nicht pruefbar: {pfad}; Handgriff: den Ordner pruefen, "
                         "Arbeit darin sichern und ihn entfernen, dann denselben Befehl wiederholen")
            if not nicht_zu:
                rest = _verwerfen_projekt_rest(naht, struktur, seiten)
                if rest:
                    text += "; " + _projekt_eintrag_handgriff(rest)
                elif not teilweise:
                    text += "; derselbe Befehl setzt fort"
        if isinstance(exc, KindArbeitet):
            raise KindArbeitet(text, sitzung=exc.sitzung) from exc
        raise Abbruch(text) from exc
    # Ein Wiederoeffnen waehrend der letzten Seite faellt keiner Lesung vor einer Seite mehr auf.
    try:
        _verwerfen_ticket_zu_pruefen(naht, nr)
    except _TicketOffen as exc:
        stand = ", ".join(dict.fromkeys(wirkungen)) or "nichts"
        raise Abbruch(f"{exc}; bereits geraeumt: {stand}") from exc
    except _TicketNichtZu as exc:
        print(f"Hinweis: {exc} (Lesung nach dem Raeumen)", flush=True)
    beleg = ", ".join(f"{s.praefix}{s.zweig} @ {s.sha}" for s in sicherungen)
    return ergebnis(nr, "zu", "weg", "weg", "weg", 0,
                    "; ".join(filter(None, ("verworfen, gesichert: " + beleg, tor.split("\nHinweis:", 1)[0],
                                            abschluss_nachziehen(naht, nr)))))


def _code_origin_ohne_klon(naht, nr):
    """Ticket-Zweige direkt per Code-Adresse lesen; unvollstaendige Lesung ist nie leer."""
    fern = naht.git("ls-remote", "--heads", f"https://github.com/{code_seite(naht).repo}.git",
                    f"ticket/{nr}-*")
    warn = lesung_vollstaendig(fern, "Code-origin ohne Klon")
    if fern.returncode != 0 or warn:
        raise Abbruch(warn or f"Code-origin ohne Klon: git Exit {fern.returncode}")
    return fern.stdout


def _verworfen_alt_belegt(naht, nr):
    """U6 F2: unklarer Papier-Zweig bleibt nur bei vollstaendig ausgeschlossenem Code der Alt-Weg."""
    from ticket_sitzung import WERKZEUG_PROJEKT
    try:
        if _ks_bau_ticket_belegt(naht, nr):
            return False
        if os.path.lexists(naht.papier_soll(nr)):
            return False
        klon = Path(naht.grundkopie_pfad(WERKZEUG_PROJEKT))
        if not klon.exists():
            return not _code_origin_ohne_klon(naht, nr).strip()
        lokal = naht.git("branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)", cwd=klon).stdout.split()
        return not lokal and not _remote_ticket_zweige(naht, nr, klon)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def _verworfen_ohne_ordner(naht, nr, wort, *, ziel=None, handgriffe=None, ordnerlos_erlaubt=False):
    with ende_kommentare(naht, nr):
        return _verworfen_ohne_ordner_markiert(naht, nr, wort, ziel=ziel, handgriffe=handgriffe,
                                              ordnerlos_erlaubt=ordnerlos_erlaubt)


def _verworfen_ohne_ordner_markiert(naht, nr, wort, *, ziel=None, handgriffe=None, ordnerlos_erlaubt=False):
    try:
        weg = _ordnerlos_weg(naht, nr, vermerk_ersetzt_erkennung=True)
    except Abbruch as exc:
        if _skript_weg(naht) == "ks-bau":
            raise
        # Audit 4690378f6faf (cr-2): wie in `_ruhe_ks_bau_ordnerlos()` sperrt ein unlesbarer ks-bau-Klon
        # aus kalter-stern kein am Alt-Vermerk eindeutig altes Ticket.
        if "nicht bestimmbar" in str(exc) and _weg_schon_alt(naht, nr, []):
            print(f"HINWEIS: ks-bau-Klon unlesbar, Weg von #{nr} ist am Alt-Vermerk eindeutig alt; "
                  f"--verworfen laeuft auf dem Alt-Weg: {exc}", file=sys.stderr)
            weg = "alt"
        elif _verworfen_alt_belegt(naht, nr):
            weg = "alt"
        else:
            raise
    if weg == "ks-bau":
        return verwerfen_ks_bau(naht, nr, wort, ziel, handgriffe=handgriffe,
                                ordnerlos_erlaubt=ordnerlos_erlaubt)
    naht.git("fetch", "origin")
    daten = orca_liste_lokal(naht)
    if (daten["truncated"] is not False
            or not isinstance(daten["hostScope"]["omittedHostIds"], list)):
        raise Abbruch("Orca-Liste unvollstaendig; nichts geaendert")
    registriert = [z for z in worktrees(naht, nr=nr) if z.nr == nr]
    if registriert and (ziel is None or len(registriert) != 1
                         or norm(registriert[0].pfad) != norm(ziel.pfad)
                         or os.path.lexists(ziel.pfad)):
        raise Abbruch("Git-Worktree vorhanden; nichts geaendert")
    eintrag = orca_eintrag_ohne_ordner(naht, daten, nr)
    zweige = _ticket_zweige(naht, nr)
    zustand = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
    marken = _verworfen_marken(_verworfen_kommentare(naht, nr), nr)
    fortsetzung = zustand == "CLOSED" and bool(marken)
    if zweige and not any(u for _, u in zweige) and not fortsetzung:
        raise Abbruch("kein ungelandeter Zweig; --verworfen nicht anwendbar; normales ende benutzen")
    pruefziel = ziel
    if pruefziel is None:
        pruefziel = Ziel(Path(eintrag["path"]) if eintrag else None,
                         zweige[0][0] if zweige else f"ticket/{nr}-ordnerlos")
    # W17-1: nur ein offenes Ticket braucht die Abnahme; geschlossen = nur noch raeumen.
    tor = verworfen_vorpruefung(naht, pruefziel, nr, daten=daten, abnahme=zustand == "OPEN")
    st, herkunft = naht.stellung(nr)
    handgriff_plan = handgriffe_vorab(naht, nr, handgriffe, st) if zustand == "OPEN" else None
    sicherungen, geschlossen = verworfen_ablegen(naht, nr, zweige, wort, tor,
                                                 remote_only=not zweige, handgriff_plan=handgriff_plan,
                                                 stellung=st, herkunft=herkunft)
    if not sicherungen and not fortsetzung:
        raise Abbruch("kein Zweig, kein Ordner: nichts zu sichern; --verworfen schliesst nicht blind")
    if not sicherungen and not zweige and eintrag is None:
        return ergebnis(nr, "zu", "weg", "weg", "weg", 0, "bereits verworfen und geraeumt")
    # Frische Sitzungslage nach V6. Nur in diesem Lauf geschlossene Tickets wieder oeffnen.
    sitzung, grund = _stand_im_ordner(naht, [pruefziel.pfad] if pruefziel.pfad is not None else [])
    if sitzung is not None or grund is not None:
        text = "Kind arbeitet wieder" if sitzung is not None else f"Orca-Zustand nicht bestimmbar: {grund}"
        if geschlossen:
            text += "; in diesem Lauf geschlossen und wieder geoeffnet"
            text += _wieder_oeffnen(naht, nr, text)
        raise KindArbeitet(text)
    if ziel is not None:
        if os.path.lexists(ziel.pfad):
            raise Abbruch("Pfad inzwischen vorhanden; nichts geraeumt")
        naht.git("worktree", "remove", "--force", str(ziel.pfad))
    _orca_rest_raeumen(naht, nr, eintrag)
    zweige_raeumen(naht, nr, zweige)
    beleg = ", ".join(f"{s.zweig} @ {s.sha}" for s in sicherungen)
    return ergebnis(nr, "zu", "weg", "weg", "weg", 0,
                    "; ".join(filter(None, ("Fortsetzung" if fortsetzung else "",
                                            "verworfen, gesichert: " + beleg, tor.split("\nHinweis:", 1)[0],
                                            abschluss_nachziehen(naht, nr)))))


def verwerfen(naht, ziel, wort, repo_wurzeln, handgriffe=None, *, ordnerlos_erlaubt=False):
    with ende_kommentare(naht, ziel.nr):
        return _verwerfen_markiert(naht, ziel, wort, repo_wurzeln, handgriffe,
                                   ordnerlos_erlaubt=ordnerlos_erlaubt)


def _verwerfen_markiert(naht, ziel, wort, repo_wurzeln, handgriffe=None, *, ordnerlos_erlaubt=False):
    if ziel.repo is not None:
        return verwerfen_ks_bau(naht, ziel.nr, wort, ziel, handgriffe=handgriffe,
                                ordnerlos_erlaubt=ordnerlos_erlaubt)
    if not wort or not wort.strip():
        raise Abbruch("--hans-wort Pflicht")
    if norm(ziel.pfad) in repo_wurzeln:
        raise Abbruch("Orca-Repo-Wurzel; --verworfen nicht anwendbar")
    if not os.path.lexists(ziel.pfad):
        return _verworfen_ohne_ordner(naht, ziel.nr, wort, ziel=ziel, handgriffe=handgriffe,
                                      ordnerlos_erlaubt=ordnerlos_erlaubt)
    b = pruefen(naht, ziel, wort, lesend=False, repo_wurzeln=repo_wurzeln)
    if b.urteil != "ungelandet":
        raise Abbruch(f"kein ungelandeter Zweig (Urteil {b.urteil}); --verworfen nicht anwendbar")
    tor = verworfen_vorpruefung(naht, ziel, ziel.nr, abnahme=b.zustand == "OPEN")
    ign, teil = ordner_sauber_pruefen(naht, ziel)
    zweige = _ticket_zweige(naht, ziel.nr)
    handgriff_plan = handgriffe_vorab(naht, ziel.nr, handgriffe, b.stellung) if b.zustand == "OPEN" else None
    sicherungen, geschlossen = verworfen_ablegen(naht, ziel.nr, zweige, wort, tor,
                                                handgriff_plan=handgriff_plan,
                                                stellung=b.stellung, herkunft=b.herkunft)
    if not sicherungen:
        raise Abbruch("Sicherung nicht belegt; nichts geraeumt")
    kopf = next(s.sha for s in sicherungen if s.zweig == ziel.zweig)
    b = Befund(ziel, "raeumbar", "CLOSED", "an", "Hans-Wort --verworfen", ign,
               sicherung=ziel.zweig, sicherung_sha=kopf, geschlossen_hier=geschlossen, zweige=zweige)
    text = beenden(naht, b, wort)
    return text + "; " + "; ".join(filter(None, (
        "verworfen, gesichert: " + ", ".join(f"{s.zweig} @ {s.sha}" for s in sicherungen),
        tor.split("\nHinweis:", 1)[0], teil)))


def restzweig_entfernen(naht, zweig, remote_zweig=None, *, cwd=None, nach_loeschen=None):
    """Sicherung 1 erneut belegen, erst dann den lokalen Rest entfernen.

    `nach_loeschen` merkt beim Mehrseiten-Verwerfen die Wirkung vor der Gegenlesung.
    """
    gegen = "origin/main"
    if remote_zweig is not None:
        try:
            sha = _remote_kopf(naht, remote_zweig, cwd)
            if not sha:
                raise Abbruch("Remote-Zweig fehlt")
            _remote_holen(naht, remote_zweig, sha, cwd)
            gegen = sha
        except (Abbruch, OSError) as exc:
            raise Abbruch(f"lokaler Zweig behalten, Remote-Sicherung fehlt: {zweig} ({exc})") from exc
    git_cwd = _cw(cwd)
    beleg = naht.git("merge-base", "--is-ancestor", zweig, gegen, erlaubt=(0, 1), **git_cwd)
    if beleg.returncode != 0:
        if remote_zweig is not None:
            raise Abbruch(f"lokaler Zweig behalten, Remote-Sicherung fehlt: {zweig} "
                          "nicht im frisch gelesenen Remote-Stand")
        raise Abbruch(f"Zweig {zweig} noch da; kein Beleg 'in origin/main', nichts geloescht. "
                      f"Handgriff: git merge-base --is-ancestor {zweig} origin/main; "
                      f"nur nach Exit 0: git branch -D {zweig}")
    naht.git("branch", "-D", zweig, **git_cwd)
    if nach_loeschen is not None:
        nach_loeschen()
    if naht.git("branch", "--list", zweig, **git_cwd).stdout.strip():
        raise Abbruch(f"Zweig {zweig} nach git branch -D noch da; "
                      f"Handgriff: git branch --list {zweig}; git branch -D {zweig}")


# --- #4649 RV-7: `ruhen` (Ticket bleibt offen; Marke ab, Ordner in Orca geraeumt, Stand gesichert) ---------------
RUHE_KEIN_ZWEIG = "kein-zweig"   # Paar im Ruhe-Vermerk, wenn nichts zu sichern war (kein ungelandeter Zweig)


def _ruht_marken(kommentare, nr):
    """Nur die erste Zeile `<!-- ks-ruht #<nr> <paar> ... -->` zaehlt (wie `_verworfen_marken`)."""
    muster = rf"<!-- ks-ruht #{re.escape(str(nr))} (.+) -->"
    return [set(m.group(1).split()) for k in kommentare
            if (m := re.fullmatch(muster, k["body"].split("\n", 1)[0].rstrip("\r")))]


def _remote_ticket_zweige(naht, nr, cwd=None, *, streng=False):
    """Frisch gelesen: [(Name, SHA)] aller `ticket/<nr>-*` auf origin (nur lesend)."""
    ergebnis = naht.git("ls-remote", "--heads", "origin", f"ticket/{nr}-*", **_cw(cwd))
    if streng and (warn := lesung_vollstaendig(ergebnis)):
        raise LesungUnvollstaendig(f"ls-remote origin ticket/{nr}-*: {warn}")
    treffer = []
    for zeile in ergebnis.stdout.splitlines():
        sha, ref = zeile.split()
        name = ref.removeprefix("refs/heads/")
        if (re.fullmatch(rf"ticket/{re.escape(str(nr))}-.+", name) is None
                or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha) is None):
            raise Abbruch("Remote-Ticket-Zweig unlesbar")
        treffer.append((name, sha))
    return treffer


@dataclass(frozen=True)
class RuheLage:
    hat_marke: bool
    kommentare: list
    notiz: dict | None       # juengster Kommentar mit `Stand`-Kopf (R4), None wenn keiner
    epoche: float | None


def _ruhe_ticket(naht, nr):
    """P3: Ticket OPEN. Liest Marke und Kommentare mit EINEM `gh`-Aufruf; P4: Stand-Notiz suchen."""
    from ticket_sitzung import _STAND_ZEILE, LABEL_LAEUFT, _epoche, _erste_zeile
    daten = json.loads(naht.gh("issue", "view", nr, "--json", "state,labels,comments"))
    if daten["state"] == "CLOSED":
        raise Abbruch("Ticket zu; ruhen nur für offene Tickets (Abschluss: ende); nichts geändert")
    if daten["state"] != "OPEN":
        raise Abbruch(f"Ticket-Zustand unlesbar: {daten['state']}; nichts geändert")
    kommentare, labels = daten["comments"], daten["labels"]
    if not isinstance(kommentare, list) or not isinstance(labels, list):
        raise Abbruch("Issue-Daten unlesbar; nichts geändert")
    treffer = []
    for index, k in enumerate(kommentare):
        if _STAND_ZEILE.match(_erste_zeile(k["body"])):
            epoche = _epoche(k["createdAt"])
            if epoche is None:
                raise Abbruch("Stand-Notiz: Zeitpunkt unlesbar; nichts geändert")
            treffer.append((epoche, index, k))
    notiz = max(treffer, key=lambda t: t[:2]) if treffer else None
    return RuheLage(any(le["name"] == LABEL_LAEUFT for le in labels), kommentare,
                    notiz[2] if notiz else None, notiz[0] if notiz else None)


def _ruhe_notiz_pflicht(lage):
    if lage.notiz is None:
        raise Abbruch("keine Stand-Notiz am Ticket; erst Ruhen-Nachricht an die Sitzung oder "
                      "Ersatznotiz des Delegators; nichts geändert")


def _commits_nach_notiz(naht, kopf, epoche, cwd=None):
    """P8: Zahl der Commits in `origin/main..<kopf>` mit Committer-Zeit (`%ct`) nach der Notiz.
    Wie `_commits_nach()` in ticket_sitzung.py, aber ueber die Naht und fuer einen benannten Kopf
    (laeuft auch ohne Ordner). Nicht lesbar ist ein Abbruch, nie `0`."""
    try:
        roh = naht.git("log", f"origin/main..{kopf}", "--format=%ct", **_cw(cwd)).stdout.split()
    except (Abbruch, OSError) as exc:
        raise Abbruch(f"Frische nicht prüfbar: {exc}; nichts geändert") from exc
    if any(not z.isdigit() for z in roh):
        raise Abbruch("Frische nicht prüfbar: Commit-Zeiten unlesbar; nichts geändert")
    return sum(1 for z in roh if int(z) > epoche)


def _ruhe_sichern_planen(naht, nr, zweige, epoche, cwd=None, ks_bau=False, *, alle_origin=False):
    """P8 + P9 (mit P9a), nur lesend. Rueckgabe: (gesichert, offen) mit offen = [(lokaler Zweig, Kopf)].

    P9a (lesend): ist ein ungelandeter lokaler Kopf gleich einem origin-Kopf `ticket/<nr>-*` oder dessen
    Vorfahr, gilt er als gesichert unter dessen Namen (kein Push; P8 laeuft gegen den Remote-Kopf).
    Kein lokaler Zweig, aber origin-Zweige: Form "Remote-Zweig existiert" (kein Push). `cwd`: das Repo der Zweige
    (B'7.3b (e), je Repo). `ks_bau` (Runde 2): (gc-s1-v0-1) jeder noch zu pushende Zweig wird vorab gegen `origin`
    abgeglichen und mit `git push --dry-run` geprueft; so scheitert eine Seite, bevor die andere etwas veroeffentlicht;
    (cr-3) ein origin-Zweig, der schon in `origin/main` liegt, ist nichts zu Sicherndes und kommt nie in den Vermerk.
    `epoche=None` beim Verwerfen deaktiviert nur die Notiz-Frische, nie Abgleich oder Trockenlauf.
    `alle_origin` (nur Verwerfen): jeder ungelandete origin-Zweig steht in der Sicherung, auch neben lokalen Zweigen."""
    kw = _cw(cwd)
    try:
        remote = _remote_ticket_zweige(naht, nr, cwd)
        gesichert, offen = [], []
        for zweig, ungelandet in zweige:
            if not ungelandet:
                continue
            kopf = naht.git("rev-parse", zweig, **kw).stdout.strip()
            treffer = None
            for name, sha in sorted(remote, key=lambda r: r[0] != zweig):
                _remote_holen(naht, name, sha, cwd)
                if sha == kopf or naht.git("merge-base", "--is-ancestor", kopf, sha,
                                           erlaubt=(0, 1), **kw).returncode == 0:
                    treffer = (name, sha)
                    break
            if treffer:
                gesichert.append((zweig, treffer[0], treffer[1]))
            else:
                offen.append((zweig, kopf))
        if alle_origin or not zweige:
            for name, sha in remote:
                # Ein noch zu pushender Zweig steht mit dem Stand nach dem Push in der Sicherung, nicht mit dem alten.
                if any(name == n for _, n, _ in gesichert) or any(name == z for z, _ in offen):
                    continue
                _remote_holen(naht, name, sha, cwd)
                if ks_bau and naht.git("merge-base", "--is-ancestor", sha, "origin/main", erlaubt=(0, 1), **kw).returncode == 0:
                    continue
                gesichert.append((None, name, sha))
        if ks_bau:
            for zweig, _ in offen:
                _remote_abgleich(naht, zweig, cwd)
                naht.git("push", "--dry-run", "origin", f"{zweig}:refs/heads/{zweig}", **kw)
    except (Abbruch, OSError) as exc:
        raise Abbruch(f"Sicherung nicht belegt; nichts geschlossen, nichts geräumt: {exc}") from exc
    pruefkoepfe = [sha for _, _, sha in gesichert] + [kopf for _, kopf in offen]
    if pruefkoepfe and epoche is not None:
        spaeter = max(_commits_nach_notiz(naht, kopf, epoche, cwd) for kopf in pruefkoepfe)
        if spaeter:
            raise Abbruch(f"Stand-Notiz älter als {spaeter} Commits; neue Stand-Notiz nötig; nichts geändert")
    return gesichert, offen


def _ruhe_sichern_ausfuehren(naht, plan, cwd=None, *, melden=None):
    """Die erste Wirkung: noch nicht gesicherte Koepfe pushen (nur fast-forward, `sicherung_belegen()`).

    `melden` erhaelt jede belegte Sicherung sofort, damit ein Abbruch dazwischen sie nennen kann."""
    gesichert, offen = list(plan[0]), plan[1]
    if melden is not None:
        for eintrag in gesichert:
            melden(eintrag)
    for zweig, _ in offen:
        sicherung = sicherung_belegen(naht, zweig, cwd)
        gesichert.append((zweig, sicherung.zweig, sicherung.sha))
        if melden is not None:
            melden(gesichert[-1])
    return gesichert


def _ruhe_sichern(naht, nr, zweige, epoche, cwd=None):
    """P8 + P9: planen, dann sichern. Rueckgabe: [(lokaler Zweig | None, Remote-Name, SHA)], alles belegt."""
    return _ruhe_sichern_ausfuehren(naht, _ruhe_sichern_planen(naht, nr, zweige, epoche, cwd), cwd)


def _ruhe_vermerk(naht, nr, lage, sicherungen, wort):
    """W1: Ruhe-Vermerk nur, wenn kein vorhandener Kommentar alle Paare traegt. True = war schon da."""
    # `sha is None`: reine Marke ohne Kopf (B'7.3b (e): `ks-bau:kein-zweig` haelt den Weg `ks-bau` lesbar, auch wenn die
    # Code-Seite nichts Ungelandetes trug)
    paare = {name if sha is None else f"{name}@{sha}" for _, name, sha in sicherungen} or {RUHE_KEIN_ZWEIG}
    alt = isinstance(naht, _AltEndeNaht)        # #6533: dann zaehlt nur ein Vermerk mit `--weg ks-bau`
    passend = [k for k in lage.kommentare if not alt or "--weg ks-bau" in k["body"]]
    if any(paare <= m for m in _ruht_marken(passend, nr)):
        return True
    try:
        text = f"<!-- ks-ruht #{nr} {' '.join(sorted(paare))} -->\n"
        text += f"Ruhen auf Hans' Wort: {wort}\n"
        text += f"Stand-Notiz: {lage.notiz.get('url') or '(ohne Link)'}\n"
        for _, name, sha in sicherungen:
            if sha is not None:
                text += f"Gesichert: {name}@{sha}\n"
        if not sicherungen:
            text += "Kein ungelandeter Zweig, nichts zu sichern.\n"
        weg = " --weg ks-bau" if alt else ""
        text += f"Wiederaufnahme: python scripts/orca_ticket.py auf {nr}{weg}\n"
        import absender_vormerkung
        naht.gh("issue", "comment", nr, "--body", absender_vormerkung.mit_sitzungsmarke(text))
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        raise Abbruch(f"Zweig gesichert, nichts geräumt: {exc}") from exc
    return False


class _RuheMarkeUngeklaert(Abbruch):
    """Abnahme angefordert, aber Marken-Gegenlesung nicht auswertbar."""


def _ruhe_marke_ab(naht, nr, lage):
    """W2: `gh issue edit --remove-label laeuft` direkt (nicht das nur warnende `naht.marke`), dann
    Gegenlesung. Fehlt die Marke schon (Altbestand), kein Aufruf. True = in diesem Lauf abgenommen."""
    from ticket_sitzung import LABEL_LAEUFT
    if not lage.hat_marke:
        return False
    try:
        naht.gh("issue", "edit", nr, "--remove-label", LABEL_LAEUFT)
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        raise Abbruch(f"Marke nicht abgenommen: {exc}") from exc
    try:
        nach = json.loads(naht.gh("issue", "view", nr, "--json", "labels"))["labels"]
        if not isinstance(nach, list) or not all(isinstance(le, dict) and isinstance(le.get("name"), str)
                                                for le in nach):
            raise Abbruch("Marken-Gegenlesung unlesbar")
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        raise _RuheMarkeUngeklaert(f"Marke nicht abgenommen: {exc}") from exc
    if any(le["name"] == LABEL_LAEUFT for le in nach):
        raise Abbruch("Marke nicht abgenommen: Marke noch am Ticket")
    return True


def _ruhe_lesen(naht, pfade, belege=None):
    """Eine Lesung je Pfad: Liste (Sitzungs-Id, Zustand, updatedAt). Fehlender/unbekannter Zustand und
    Orca-Ausfall sind ein `Abbruch` (kein Raeumen auf ungepruefter Grundlage, wie `arbeitende_sitzungen`)."""
    lesung = []
    for pfad in pfade:
        kwargs = {} if belege is None else {"lokaler_beleg": belege[norm(pfad)]}
        for sitzung in naht.sitzungen_im(pfad, **kwargs):
            sid = sitzung.get("orcaSessionId") if isinstance(sitzung, dict) else None
            zustand = sitzung.get("state") if isinstance(sitzung, dict) else None
            if not isinstance(zustand, str) or not zustand:
                raise Abbruch(f"Orca-Sitzung {sid!r}: Zustand fehlt; kein Raeumen auf ungepruefter Grundlage")
            if zustand not in ERREICHBARE_ZUSTAENDE and zustand != "done":
                raise Abbruch(f"Orca-Sitzung {sid}: unbekannter Zustand {zustand!r}; "
                              "kein Raeumen auf ungepruefter Grundlage")
            lesung.append((sid, zustand, sitzung.get("updatedAt")))
    return lesung


class _ZustandAbbruch(Abbruch):
    """Abbruch nach W2, dessen Text schon vollstaendig ist (Marke zurueck oder bewusst ab, Stand genannt):
    laeuft unveraendert nach aussen, kein Handgriff, kein "Marke ab"-Umbau durch die umschliessenden `except`."""


def _ruhe_stand(naht, nr, marke_ab, stand, kopf):
    """Text eines Abbruchs nach W2 (D5: Grund und zuletzt belegter Stand). `stand()` liefert `(Fakten,
    ordner_weg)`: Fakten = schon Geraeumtes (Ordner weg, Git-Eintrag ausgetragen). Ohne Fakten: Marke zurueck
    (wenn W2 sie abnahm) und "nichts geraeumt". Mit Fakten: nur der Stand, "derselbe Befehl setzt fort"; ist
    im Ordner-Weg der Ordner schon weg, bleibt die Marke ab. Rueckgabe: (Text, Marke bleibt ab)."""
    fakten, ordner_weg = stand() if stand is not None else ([], False)
    if ordner_weg:
        return f"{kopf}; Marke bleibt ab; bereits: {', '.join(fakten)}; derselbe Befehl setzt fort", True
    zusatz = _ruhe_marke_zurueck(naht, nr, marke_ab)
    if fakten:
        return f"{kopf}{zusatz}; bereits: {', '.join(fakten)}; derselbe Befehl setzt fort", False
    return f"{kopf}{zusatz}; nichts ger\u00e4umt", False


def _ruhe_abbrechen(naht, nr, marke_ab, stand, kopf, klasse, ursache=None):
    """Wirft den Abbruch nach W2: `klasse` (KindArbeitet, `_ZustandAbbruch`, `RuheAbgebrochen`); steht die Marke
    bewusst ab, immer `_ZustandAbbruch` (ausser Strg+C)."""
    text, ohne_marke = _ruhe_stand(naht, nr, marke_ab, stand, kopf)
    if ohne_marke and klasse is KindArbeitet:
        klasse = _ZustandAbbruch
    raise klasse(text) from ursache


def _ruhe_w5_lesen(naht, nr, pfade, marke_ab, stand=None, *, belege=None):
    """W5 nach verweigertem `rm`: frische Lesung, alle Zustaende unterschieden (D5). `blocked`/`waiting`
    (Vorrang vor `working`): Abbruch `Kind arbeitet wieder`; unlesbar: Abbruch `Orca-Zustand nicht bestimmbar`
    (beide ueber `_ruhe_abbrechen`: Marke zurueck bzw. Stand genannt); `working`: Kennung (zurueck zu W3);
    nur `done`: None (Handgriff wie heute)."""
    try:
        lesung = _ruhe_lesen(naht, pfade, belege)
    except (Abbruch, OSError) as exc:
        _ruhe_abbrechen(naht, nr, marke_ab, stand, f"Orca-Zustand nicht bestimmbar: {exc}",
                        _ZustandAbbruch, exc)
    if any(zustand in ("blocked", "waiting") for _, zustand, _ in lesung):
        _ruhe_abbrechen(naht, nr, marke_ab, stand, "Kind arbeitet wieder", KindArbeitet)
    for sid, zustand, _ in lesung:
        if zustand == "working":
            return sid or "ohne Id"
    return None


class _ErneutWarten(Exception):
    """Orca verweigerte das Raeumen, waehrend die Sitzung wieder arbeitet: zurueck zu W3 (Kennung dabei)."""


class _WarteMerker:
    """Zuletzt gemeldete Sitzungs-Id ueber den ganzen `ruhen`-Lauf (P2a, W3, W5-Rueckkehr): neue Zeile
    `ruhen wartet` nur bei anderer Id (Plan E12 (b) Schritt 3)."""

    def __init__(self):
        self.sid = None


def _ruhe_abwarten(naht, pfade, vorab=None, merker=None, *, belege=None):
    """#4649 E12 (b): wartet, solange Orca eine Sitzung in `pfade` als `working` fuehrt, bis sie stabil
    `done` ist (`SELBST_DONE_LESUNGEN` Lesungen mit gleicher Signatur nach dem letzten `working`, Takt
    `naht.pause()` = `SELBST_TAKT_S`). Lebenszeichen statt Stoppuhr: keine Obergrenze; abbrechen kann nur
    der Delegator (KeyboardInterrupt geht an den Aufrufer). Rueckgabe `(Id der Sitzung, auf die gewartet
    wurde, oder None; Person gebraucht)`. `blocked`/`waiting` beendet das Warten sofort (Person
    gebraucht = True): kein Lebenszeichen eines Endes, der Aufrufer bricht ab. Wurde nie `working`
    gesehen, kehrt der Aufruf nach der ersten Lesung zurueck (kein Zusatzwarten)."""
    merker = merker if merker is not None else _WarteMerker()
    gewartet = vorab
    gesehen = vorab is not None          # `vorab`: Aufrufer sah `working` selbst; dann zaehlen sechs stabile Lesungen
    if vorab is not None and vorab != merker.sid:       # dieselbe Id nicht zweimal melden (Plan E12 (b) Schritt 3)
        merker.sid = vorab
        print(f"ruhen wartet: Sitzung {vorab} arbeitet (working); weiter, sobald Orca sie "
              "ruhig führt; Abbruch mit Strg+C", file=sys.stderr)
    ruhig, vorher = 0, None
    while True:
        lesung = _ruhe_lesen(naht, pfade, belege)
        if any(zustand in ("blocked", "waiting") for _, zustand, _ in lesung):
            return gewartet, True
        arbeitend = [sid or "ohne Id" for sid, zustand, _ in lesung if zustand == "working"]
        if arbeitend:
            gesehen = True
            gewartet = gewartet or arbeitend[0]
            if arbeitend[0] != merker.sid:
                merker.sid = arbeitend[0]
                print(f"ruhen wartet: Sitzung {merker.sid} arbeitet (working); weiter, sobald Orca sie "
                      "ruhig führt; Abbruch mit Strg+C", file=sys.stderr)
            ruhig, vorher = 0, None
        elif not gesehen:
            return None, False
        else:
            signatur = frozenset((sid, zustand, str(update)) for sid, zustand, update in lesung)
            ruhig = ruhig + 1 if signatur == vorher else 1
            vorher = signatur
            if ruhig >= SELBST_DONE_LESUNGEN:
                return gewartet, False
        naht.pause()


def _ruhe_marke_zurueck(naht, nr, marke_ab):
    """Marke `laeuft` zurueck, wenn W2 sie in diesem Lauf abnahm; Rueckgabe: Textzusatz."""
    if not marke_ab:
        return ""
    warnung = naht.marke_setzen(nr)
    return "; Marke wieder gesetzt" + (f" (WARNUNG: {warnung})" if warnung else "")


def _ruhe_arbeit_pruefen(naht, nr, pfade, marke_ab, ordner=None, vorab=None, merker=None, stand=None, *, belege=None):
    """W3: unmittelbar vor `rm` frisch lesen. Arbeitet die Sitzung (`working`), wartet `ruhen` bis sie stabil
    `done` ist und liest neu (#4649 E12 (b)); `vorab` = Kennung einer Sitzung, die der Aufrufer eben selbst
    als `working` sah (W5-Rueckkehr): auch dann zaehlen die stabilen Lesungen. `blocked`/`waiting`, lebendes
    Terminal oder unlesbarer Zustand: Marke zurueck, nichts raeumen. Rueckgabe: Kennung der Sitzung, auf
    die gewartet wurde (oder None). Strg+C faengt der Aufrufer (`ruhen`, `ruhen_ohne_ordner`): nur er kennt den
    Raeum-Stand."""
    gewartet = None
    while True:
        sitzung, grund = _stand_im_ordner(naht, pfade, True, belege=belege)
        if sitzung is None and grund is not None:      # unlesbar: sofort Abbruch, auch mit `vorab` (Audit f6623de9baa1)
            break
        if sitzung is not None and sitzung.get("state") != "working":   # blocked/waiting: sofort Abbruch, auch mit `vorab`
            break
        if sitzung is not None:
            vorab = vorab or sitzung.get("orcaSessionId") or "ohne Id"
        if vorab is None:
            break
        try:
            sid, person = _ruhe_abwarten(naht, pfade, vorab, merker, belege=belege)
        except (Abbruch, OSError) as exc:
            sitzung, grund = None, str(exc)
            break
        vorab = None
        gewartet = gewartet or sid
        if person:
            sitzung = sitzung or {"state": "blocked"}
            break
    try:
        terminal = False
        if ordner is not None:
            for pfad in pfade:
                kwargs = {} if belege is None else {"lokaler_beleg": belege[norm(pfad)]}
                if os.path.lexists(pfad) and naht.terminale_im(pfad, **kwargs):
                    terminal = True
    except (Abbruch, OSError) as exc:                  # Lesung nach W2 unlesbar: Marke zurueck, nichts raeumen
        terminal = False
        grund = grund or f"Terminal-Lesung: {exc}"
    if sitzung is None and grund is None and not terminal:
        return gewartet
    ursache = ("Kind arbeitet wieder" if sitzung is not None
               else "Lebendes Terminal im Ordner" if terminal
               else f"Orca-Zustand nicht bestimmbar: {grund}")
    _ruhe_abbrechen(naht, nr, marke_ab, stand, ursache,
                    KindArbeitet if sitzung is not None else _ZustandAbbruch)


def _ruhe_zweige_raeumen(naht, nr, zweige, remote_namen, cwd=None, *, vor_loeschen=None, nach_loeschen=None):
    """W6: wie `zweige_raeumen()`, aber ein ungelandeter Zweig darf unter einem anderen Remote-Namen
    gesichert sein (P9a); der Beleg laeuft immer ueber `restzweig_entfernen()` (frisch gelesen).
    `cwd`: das Repo der Zweige (B'7.3b (e), je Repo). `vor_loeschen`: Sperre vor jedem einzelnen Zweig."""
    kw = _cw(cwd)
    for zweig, ungelandet in zweige:
        if naht.git("branch", "--list", zweig, **kw).stdout.strip():
            if vor_loeschen is not None:
                vor_loeschen()
            restzweig_entfernen(naht, zweig,
                                remote_zweig=remote_namen.get(zweig, zweig) if ungelandet else None,
                                **({"cwd": cwd} if kw else {}),
                                **({"nach_loeschen": nach_loeschen} if nach_loeschen is not None else {}))
    rest = naht.git("branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)", **kw).stdout.split()
    if rest:
        raise Abbruch("Zweige noch da: " + ", ".join(rest))


def _handgriff_ablegen(nr, handgriff, vorbereitet, warum, nachweis):
    p = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "halte_tafel.py"), "handgriff",
         "--ticket", nr, "--handgriff", handgriff, "--vorbereitet", vorbereitet, "--warum", warum, *nachweis],
        check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
        **verborgen_kwargs())
    return f"Handgriff-Zeile Exit {p.returncode}: {p.stderr.strip()}"


def _ruhe_board_warnung(naht):
    """W7: Board-Abgleich nur warnend (wie `abschluss_nachziehen()`)."""
    err = io.StringIO()
    try:
        with redirect_stderr(err):
            meldung = naht.board()
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        meldung = str(exc)
    meldung = "; ".join(filter(None, (meldung, err.getvalue().strip())))
    return f"WARNUNG: Board-Abgleich: {meldung}" if meldung else ""


def _ruhe_ergebnis(naht, nr, lage, sicherungen, fortsetzung, gewartet=None):
    # W-FD-6 T-E2-23: nach erfolgreichem Raeumen die eigene Marke frisch lesen.
    # Wie W2 berechtigt der eigene Raeum-Erfolg; keine Ausnahme im Fremd-Ticket-Nachzug.
    erneut_ab, marken_warnung = False, ""
    markenstand = "Marke laeuft ungeklärt"
    try:
        labels = json.loads(naht.gh("issue", "view", nr, "--json", "labels"))["labels"]
        if not isinstance(labels, list) or not all(isinstance(le, dict) and isinstance(le.get("name"), str)
                                                  for le in labels):
            raise Abbruch("Marken-Nachlesung unlesbar")
        frisch = RuheLage(any(le["name"] == "laeuft" for le in labels), [], None, None)
        markenstand = "Marke laeuft noch am Ticket" if frisch.hat_marke else "Marke laeuft ab"
        try:
            erneut_ab = _ruhe_marke_ab(naht, nr, frisch)
        except _RuheMarkeUngeklaert:
            markenstand = "Marke laeuft ungeklärt"
            raise
        markenstand = "Marke laeuft ab"
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        marken_warnung = f"WARNUNG: Raeumen erfolgreich; abschliessende Marken-Pruefung fehlgeschlagen: {exc}"
    belegt = [(n, s) for _, n, s in sicherungen if s is not None]
    zweig = ("Zweig lokal weg, origin " + ", ".join(f"{n}@{s[:12]}" for n, s in belegt)
             if belegt else "kein ungelandeter Zweig, nichts gesichert")
    text = (f"#{nr}: ruht · Ticket offen · {markenstand} · Ordner weg · {zweig} · Orca-Eintrag weg"
            f" · Stand-Notiz {lage.notiz.get('url') or '(ohne Link)'}")
    return " · ".join(filter(None, (text, "laeuft nach Raeumen erneut abgenommen" if erneut_ab else "",
                                    f"gewartet auf Sitzung {gewartet}" if gewartet else "",
                                    "Fortsetzung" if fortsetzung else "", marken_warnung, _ruhe_board_warnung(naht))))


def ordnerlos_pruefen(naht, nr, befehl, *, rest_rechner=None, abwesend=frozenset(), verworfen=False):
    """Ordnerlos nur nach vollstaendiger Fernsicht, nie aufgrund eines Zweig-Rests.

    #5325: Herkunft je Eintrag trennt gleiche Pfade auf verschiedenen Rechnern.
    Ein lokaler Orca-Rest ist kein physischer Ordner; nur der lokale Kern darf ihn
    nachpruefen. Ein Fern-Wiederlauf auf einem anderen Rechner darf ihn nicht uebergehen.
    """
    eintraege, selektoren, luecken = lage_eintraege(
        naht, "Orca-Liste unvollstaendig: nicht belegbar, dass auf allen Rechnern kein Ordner liegt; nichts geaendert",
        spiegel_hinweis=False)
    if luecken:
        host, selektor, grund, _ = luecken[0]
        if selektor is None:
            raise Abbruch(f"Orca-Liste unvollstaendig: nicht belegbar, dass am Host {host} kein Ordner liegt; "
                          f"nichts geaendert ({grund}). Rechner nicht bestimmbar: `orca host list` "
                          "zeigt die gekoppelten Rechner; danach mit --rechner <name> wiederholen")
        rechner = selektor_umgebung(selektor)
        raise Abbruch(f"Orca-Liste unvollstaendig: nicht belegbar, dass am Rechner {rechner} kein Ordner liegt; "
                      f"nichts geaendert ({grund})")
    muster = re.compile(rf"refs/heads/ticket/{re.escape(nr)}-.+")
    ticket_arg = str(nr) if befehl == "neustart" else "--ticket " + str(nr)
    for eintrag in eintraege:
        if not isinstance(eintrag, dict) or not isinstance(eintrag.get("path"), str):
            raise Abbruch("nicht belegbar: Orca-Eintrag ohne Pfad; nichts geaendert")
        branch = eintrag.get("branch")
        if branch is not None and not isinstance(branch, str):
            raise Abbruch("nicht belegbar: Orca-Eintrag mit unlesbarem Zweig; nichts geaendert")
        if not branch or not muster.fullmatch(branch):
            continue
        sel = selektoren.selektor(eintrag)
        # Ein fern gefuehrter Pfad ist von hier nicht als geloescht belegbar.
        if sel:
            rechner = sel[1]
            if rechner == rest_rechner and norm(eintrag["path"]) in abwesend:
                continue  # Frischer Dateisystem-Beleg vom Rest-Rechner, nicht vom Zweig geraten.
            if verworfen and rechner == rest_rechner:
                # Der Fern-Weg war schon dort: ein zweites `--rechner` fuehrt nur im Kreis.
                raise Abbruch(f"Ordner liegt am Rechner {rechner}; `{befehl} {ticket_arg} --verworfen --hans-wort "
                              f"<WORT>` ohne `--rechner` auf dem Rechner {rechner} selbst ausführen; nichts geaendert")
            raise Abbruch(f"Ordner liegt am Rechner {rechner}; "
                          f"`{befehl} {ticket_arg} --rechner {rechner}`; nichts geaendert")
        host = eintrag.get("hostId")
        # Alte lokale Antworten ohne hostId brauchen einen unabhaengigen lokalen
        # Git-Registrierungsbeleg. Ein expliziter Fremdhost bleibt immer gesperrt.
        lokal_registriert = host is None and any(
            norm(z.pfad) == norm(eintrag["path"]) for z in worktrees(naht))
        if host != "local" and not lokal_registriert:
            raise Abbruch(f"nicht belegbar, dass am Host {eintrag.get('hostId')} kein Ordner liegt: "
                          f"{eintrag['path']}; nichts geaendert")
        if rest_rechner is not None:
            raise Abbruch(f"Orca-Rest liegt am Rechner local: {eintrag['path']}; "
                          f"`{befehl} {ticket_arg}` ohne --rechner aufrufen; nichts geaendert")
        if os.path.lexists(eintrag["path"]):
            raise Abbruch(f"Ordner liegt am Rechner local: {eintrag['path']}; nichts geaendert")


def fern_ruhen_vor_ort(naht, nr, wort, ort, *, ordnerlos_erlaubt=False):
    """Ohne Rollen-Umgehungsschalter: Rolle am Aufrufer, unveraenderter Kern am Ziel."""
    return ruhen_kern(naht, nr, wort, fern_ort=ort, ordnerlos_erlaubt=ordnerlos_erlaubt)


def fern_ruhen(naht, args):
    nr, ort = str(args.ticket), ort_name(args.rechner)

    def lauf(erlaubt):
        aufruf = (f"fern_ruhen_vor_ort(Naht(), {nr!r}, {args.hans_wort!r}, {ort!r}, "
                  f"ordnerlos_erlaubt={erlaubt!r})")
        return fern_lauf(naht, args.rechner, nr, (fern_ruhen_vor_ort,), aufruf, ort, befehl="ruhen", repo="ks-bau")
    try:
        return lauf(False)
    except _FernOrdnerFehlt as exc:
        ordnerlos_pruefen(naht, nr, "ruhen", rest_rechner=exc.umgebung, abwesend=exc.abwesend)
        weg, hinweis = _ruhe_ordnerlos_weg(naht, nr)    # unklarer Weg bricht hier ab, vor dem zweiten Terminal
        if weg is None and _skript_weg(naht) == "ks-bau":
            raise Abbruch(_alt_aufruf(naht, "ruhen", nr))
        if hinweis is not None:
            print(hinweis, file=sys.stderr)
        return lauf(True)


def ruhen(naht, args):
    """`ruhen --ticket <nr> --hans-wort <Zitat>` (#4649): Ticket bleibt OFFEN; erst Stand belegen
    (Stand-Notiz, Zweig auf origin), dann Ruhe-Vermerk, Marke `laeuft` ab, Ordner/Zweig/Orca-Eintrag
    weg. Reihenfolge P1-P9, W1-W7 laut Plan; nie `--force`/`--delete-branch`/`prune`; `_beenden()`
    bleibt unberuehrt (es schliesst das Ticket). Derselbe Befehl setzt eine halbe Raeumung fort."""
    nr, wort = str(args.ticket), args.hans_wort
    if naht.rolle(Path.cwd()) not in ROLLEN_DELEGATOR:                              # P1
        hinweis = naht.rolle_veraltet(Path.cwd())
        raise Abbruch("nur Manager oder Planer" + ("\n" + hinweis if hinweis else ""))
    if getattr(args, "rechner", None) is not None:
        return fern_ruhen(naht, args)
    return ruhen_kern(naht, nr, wort)


def ruhen_kern(naht, nr, wort, *, fern_ort=None, ordnerlos_erlaubt=False):
    """P2-W7 am Ordner-Rechner; die Rollen-Pruefung bleibt ausschliesslich am Aufrufer."""
    naht = ende_naht(naht, nr)              # #6533: stehender kalter-stern-Ordner wird sichtbar, samt Sperren
    ziele = [z for z in worktrees(naht, nr=nr) if z.nr == nr]                       # P2
    if len(ziele) > 1:
        raise Abbruch(f"Ticket #{nr}: {len(ziele)} passende Worktrees; Ziel nicht eindeutig")
    ziel = ziele[0] if ziele else None
    doppelt = zweiter_code_ordner(naht, nr)
    if doppelt:
        raise Abbruch(doppelt)
    if ziel is not None and ziel.repo is not None:                                  # P2: Ordner aus ks-bau (B'7.3b (e))
        return ruhen_ks_bau(naht, nr, wort, ziel, ordnerlos_erlaubt=ordnerlos_erlaubt,
                            fern_ort=fern_ort)
    if ziel is None or not os.path.lexists(ziel.pfad):
        if fern_ort is not None and not ordnerlos_erlaubt:
            raise Abbruch(f"am Rechner {fern_ort} kein Ordner zu #{nr}; nichts geaendert")
        return ruhen_ohne_ordner(naht, nr, wort, ziel, ordnerlos_erlaubt=ordnerlos_erlaubt)
    if norm(ziel.pfad) == norm(Path.cwd()) or norm(Path.cwd()).startswith(norm(ziel.pfad) + os.sep):
        raise Abbruch("eigener Ordner als Ziel; nichts geändert")
    if norm(ziel.pfad) in orca_repo_wurzeln(naht):
        raise Abbruch("Orca-Repo-Wurzel; ruhen nicht anwendbar; nichts geändert")
    pfad = ziel.pfad
    gewartet, vorab, merker = None, None, _WarteMerker()
    while True:
        daten = orca_liste(naht, lokaler_pfad=pfad)
        werk = werkstuecke_finden(naht, ziel, daten["worktrees"])
        pfade = [pfad, *(w.ziel.pfad for w in werk)]
        belege = {norm(pfad): lokal_belegt(daten, ordner=pfad)}
        belege.update({norm(w.ziel.pfad): werkstueck_lokal_belegt(naht, w, daten) for w in werk})
        try:                                                                        # P2a: vor P3, vor jeder Wirkung
            sid, person = _ruhe_abwarten(naht, pfade, vorab, merker, belege=belege)
        except KeyboardInterrupt:
            raise RuheAbgebrochen("ruhen beim Warten abgebrochen; nichts ge\u00e4ndert") from None
        if person:                                                                  # blocked/waiting: nie weiterlaufen
            raise KindArbeitet("Kind arbeitet wieder; nichts geschlossen, nichts geraeumt")
        gewartet, vorab = sid or gewartet, None
        lage = _ruhe_ticket(naht, nr)                                               # P3
        _ruhe_notiz_pflicht(lage)                                                   # P4
        naht.git("fetch", "origin")                                                 # P5
        daten = orca_liste(naht, lokaler_pfad=pfad)
        try:
            verworfen_vorpruefung(naht, ziel, nr, daten=daten, praxis=False, rang=True,
                                  werkstueck_erlaubt=True)                         # P6
            frisch = werkstuecke_finden(naht, ziel, daten["worktrees"])
            if {norm(w.ziel.pfad) for w in frisch} != {norm(w.ziel.pfad) for w in werk}:
                raise Abbruch("Werkstueck-Liste seit P2a geaendert; nichts geaendert")
        except KindArbeitet as exc:                 # die P6-Lesung selbst entscheidet, keine zweite Lesung
            lesung = exc.sitzung
            if isinstance(lesung, dict) and lesung.get("state") == "working":
                vorab = lesung.get("orcaSessionId") or "ohne Id"                    # arbeitet: zurueck zu P2a
                continue
            raise                                                                   # blocked/waiting: Abbruch wie heute
        break
    try:                                                                            # P7
        ordner_sauber_pruefen(naht, ziel)
    except Abbruch:
        unbekannt = [str(p) for p, _, bekannt in ignorierte_dateien(naht, pfad) if not bekannt]
        if unbekannt:
            hinweis = _handgriff_ablegen(
                nr, f"Löschen von {', '.join(unbekannt)} freigeben (Einchecken macht die Sitzung selbst, dann ist diese Zeile hinfällig)",
                "Stand-Notiz da, nichts geraeumt", "unbekannte Dateien im Ordner (Halt 2)",
                ["--fester-halt", "loeschung"])
            print("Handgriff: " + hinweis, file=sys.stderr)
        raise
    for w in werk:                                                                # P7: vor W1, Halt 2
        if norm(w.ziel.pfad) in orca_repo_wurzeln(naht):
            raise Abbruch(f"Werkstueck {w.ziel.pfad} ist Orca-Repo-Wurzel; nichts geaendert")
        if w.eintrag is not None and w.eintrag.get("childWorktreeIds"):
            raise Abbruch("Werkstueck hat selbst Orca-Kinder; kein kaskadierendes Raeumen")
        try:
            w.ignoriert, loeschungen = ordner_sauber_pruefen(naht, w.ziel)
            if loeschungen:
                raise Abbruch(f"Werkstueck {w.ziel.pfad}: Werkstueck ungesichert; "
                              "Arbeitskopie-Loeschungen vorhanden; nichts geaendert")
        except Abbruch:
            unbekannt = [str(p) for p, _, bekannt in ignorierte_dateien(naht, w.ziel.pfad) if not bekannt]
            if unbekannt:
                hinweis = _handgriff_ablegen(
                    nr, f"Löschen von {', '.join(unbekannt)} freigeben (Einchecken macht die Sitzung selbst, dann ist diese Zeile hinfällig)",
                    "Stand-Notiz da, nichts geraeumt", "unbekannte Dateien im Werkstueck (Halt 2)",
                    ["--fester-halt", "loeschung"])
                print("Handgriff: " + hinweis, file=sys.stderr)
            raise
        weitere = [z for z in _ticket_zweige_lokal(naht, w.grundkopie, nr) if z != w.ziel.zweig]
        if weitere:
            raise Abbruch(f"Werkstueck hat weitere Ticket-Zweige: {weitere}; nichts geaendert")
        naht.git("fetch", "origin", cwd=w.grundkopie)
        vorfahr = naht.git("-C", str(w.ziel.pfad), "merge-base", "--is-ancestor", "HEAD",
                            "origin/main", erlaubt=(0, 1))
        warn = lesung_vollstaendig(vorfahr, f"merge-base HEAD origin/main {w.ziel.pfad}")
        if warn or vorfahr.returncode:
            raise Abbruch(f"Werkstueck hat ungelandete Arbeit; nichts geaendert ({warn})")
    zweige = _ticket_zweige(naht, nr)
    kopf = naht.git("rev-parse", "HEAD", cwd=pfad).stdout.strip()   # Kopf VOR der Sicherung (W4-Bindung)
    sicherungen = _ruhe_sichern(naht, nr, zweige, lage.epoche)                      # P8, P9
    remote_namen = {lokal: name for lokal, name, _ in sicherungen if lokal}
    fertig = _ruhe_vermerk(naht, nr, lage, sicherungen, wort)                       # W1
    try:                                                                         # W2
        marke_ab = _ruhe_marke_ab(naht, nr, lage)
    except Abbruch as exc:
        raise Abbruch(f"nichts geräumt: {exc}") from exc
    fortsetzung = fertig and not lage.hat_marke
    eintrag = eintrag_finden(daten["worktrees"], pfad)
    beleg = lokal_belegt(daten, ordner=pfad)
    vorab = None
    werk_fertig = set()

    def stand():                                    # zuletzt belegter Raeum-Stand (D5)
        weg = not os.path.lexists(pfad)
        fakten = [f"Werkstueck weg: {w.ziel.pfad}" for w in werk if not os.path.lexists(w.ziel.pfad)]
        if weg:
            fakten.append("Ordner weg")
        return fakten, weg
    try:
        while True:
            gewartet = _ruhe_arbeit_pruefen(naht, nr, pfade, marke_ab, ordner=pfad, vorab=vorab,
                                           merker=merker, stand=stand, belege=belege) or gewartet  # W3
            vorab = None
            ordner_sauber_pruefen(naht, ziel, kopf)                                 # W4
            if naht.git("rev-parse", "HEAD", cwd=pfad).stdout.strip() != kopf:
                raise Abbruch("HEAD seit der Sicherung bewegt; nichts geraeumt")    # W4: Kopfbindung auch bei sauberem Ordner
            try:                                                                    # W5 Werkstuecke zuerst
                for w in werk:
                    if norm(w.ziel.pfad) not in werk_fertig:
                        werkstueck_raeumen(naht, w, belege[norm(w.ziel.pfad)], steuer_id=eintrag["id"])
                        werk_fertig.add(norm(w.ziel.pfad))
            except (Abbruch, OSError) as exc:
                vorab = _ruhe_w5_lesen(naht, nr, pfade, marke_ab, stand, belege=belege)
                if vorab:
                    continue
                # Kein Steuer-rm versucht: Werkstueck-Ursache melden, keinen falschen
                # Loesch-Handgriff erzeugen. Marke nach belegtem Raeum-Stand zurueck.
                _ruhe_abbrechen(naht, nr, marke_ab, stand, str(exc),
                                KindArbeitet if isinstance(exc, KindArbeitet) else _ZustandAbbruch, exc)
            _einordnung_protokoll_sichern(pfad, nr, "steuer")
            try:                                                                    # W5 Steuer-Ordner
                naht.orca("worktree", "rm", "--worktree", "id:" + eintrag["id"])
            except (Abbruch, OSError) as exc:
                vorab = _ruhe_w5_lesen(naht, nr, pfade, marke_ab, stand, belege=belege)
                if vorab:                                                           # Orca verweigert, Sitzung arbeitet: zurueck zu W3
                    continue
                versuch = f"orca worktree rm --worktree id:{eintrag['id']}"
                handgriff = f"Arbeitsordner-Eintrag id:{eintrag['id']} in der Orca-App entfernen"
                hinweis = _handgriff_ablegen(nr, handgriff, "Marke ab, Zweig gesichert", "Orca verweigert rm",
                                            [f"--versuch={versuch}",
                                             "--fehler=" + (str(exc).strip() or type(exc).__name__)])
                raise Abbruch(f"Handgriff: {handgriff}; Orca verweigert rm: {exc}; {hinweis}") from exc
            break
        if os.path.isdir(pfad):
            raise Abbruch("rm Exit 0, Ordner noch da")
        if eintrag_finden(orca_eintraege(
                naht, "Orca-Liste unvollstaendig; Raeum-Ergebnis nicht belegbar",
                lokaler_pfad=pfad, beleg=beleg), pfad):
            raise Abbruch("Orca-Eintrag nach rm noch da")
        _ruhe_zweige_raeumen(naht, nr, zweige, remote_namen)                        # W6
    except KeyboardInterrupt:                       # Strg+C in W3 bis W5: Marke und Text nach dem Stand (D5)
        _ruhe_abbrechen(naht, nr, marke_ab, stand, "ruhen beim Warten abgebrochen", RuheAbgebrochen)
    except (KindArbeitet, RuheAbgebrochen, _ZustandAbbruch):
        raise
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        text = f"Marke ab · {exc}"
        if os.path.isdir(pfad):
            text += " · " + halter_nach_fehler(naht, nr, pfad, text)
        raise Abbruch(text + "; derselbe Befehl setzt fort") from exc
    return _ruhe_ergebnis(naht, nr, lage, sicherungen, fortsetzung, gewartet)       # W7


def ruhen_ohne_ordner(naht, nr, wort, ziel=None, *, ordnerlos_erlaubt=False):
    """E3: ordnerloser Weg und Wiederholung. `ziel` = in Git registrierter Ordner, dessen Pfad fehlt
    (von Hand geloescht): nur genau dieser Pfad wird mit `git worktree remove --force` ausgetragen."""
    # Erst den Zwei-Seiten-Weg bestimmen: ohne Code kann der Papier-Ordner noch vorhanden sein.
    # Der ks-bau-Kern prueft vollstaendige Fernsicht selbst, sobald BEIDE Seiten ordnerlos sind.
    if _ruhe_ks_bau_ordnerlos(naht, nr):
        return ruhen_ks_bau(naht, nr, wort, ziel, ordnerlos_erlaubt=ordnerlos_erlaubt)
    if _skript_weg(naht) == "ks-bau":           # #6533: Weg `alt` aus ks-bau, die Reste liegen in kalter-stern
        from ticket_sitzung import PAPIER_PROJEKT
        from welle_merge import TICKET_REPO
        haupt = Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
        _herkunft_pruefen(naht, haupt, TICKET_REPO)
        naht = _AltEndeNaht(naht)
        ziele = [z for z in worktrees(naht, nr=nr) if z.nr == nr]    # bricht auch bei Lesewarnung ab
        for z in _git_eintraege(naht, haupt):    # HEAD los oder fremder Zweig: in `ziele` unsichtbar
            if (z.pfad.name == nr or z.nr == nr) and _pfad_steht(z.pfad):
                raise Abbruch(f"Ticket #{nr}: {z.pfad} steht ohne Ticket-Zweig; nichts geaendert")
        if len(ziele) > 1:
            raise Abbruch(f"Ticket #{nr}: {len(ziele)} passende Worktrees; Ziel nicht eindeutig")
        ziel = ziele[0] if ziele else None
    if not ordnerlos_erlaubt:
        ordnerlos_pruefen(naht, nr, "ruhen")
    merker, gewartet = _WarteMerker(), None
    while True:       # P3-P6; wurde in P6 gewartet, alles neu lesen (Plan Z.348/Z.351, #4649 R9-2)
        lage = _ruhe_ticket(naht, nr)                                               # P3
        naht.git("fetch", "origin")
        daten = orca_liste_lokal(naht)
        if (daten["truncated"] is not False
                or not isinstance(daten["hostScope"]["omittedHostIds"], list)):
            raise Abbruch("Orca-Liste unvollstaendig; nichts geändert")
        if naht.werkstuecke(nr):
            raise Abbruch("Werkstueck vorhanden; nichts geändert")
        agenten_aus(naht.orca("agent", "list"), "nichts geraeumt", lokal=True)
        eintrag = orca_eintrag_ohne_ordner(naht, daten, nr)
        zweige = _ticket_zweige(naht, nr)
        if not zweige and not eintrag and ziel is None and not lage.hat_marke:
            paare = {f"{n}@{s}" for n, s in _remote_ticket_zweige(naht, nr)}
            marken = _ruht_marken(lage.kommentare, nr)
            # Remote-Zweig inzwischen gelandet und entfernt: ein vorhandener Vermerk genuegt (nichts mehr zu sichern).
            if marken if not paare else any(paare <= m for m in marken):
                return f"#{nr}: ruht schon"
        _ruhe_notiz_pflicht(lage)                                                   # P4
        rest_pfad = Path(eintrag["path"]) if eintrag else None
        arbeit_pfade = [p for p in (rest_pfad, ziel.pfad if ziel is not None else None) if p]
        # Der lokale Orca-Rest ist gerade gegen Host, Repo und fehlenden Pfad
        # belegt worden. is_dir kann nach Teilraeumung keinen Beleg mehr liefern.
        belege = ({norm(p): norm(p) == norm(rest_pfad) or lokal_belegt(daten, ordner=p)
                   for p in arbeit_pfade} if eintrag is not None else None)
        try:
            neu = _ruhe_arbeit_pruefen(naht, nr, arbeit_pfade, False, merker=merker, belege=belege)  # P6: vor jeder Wirkung
        except KeyboardInterrupt:
            raise RuheAbgebrochen("ruhen beim Warten abgebrochen; nichts ger\u00e4umt") from None
        gewartet = neu or gewartet
        if neu is None:
            break
    sicherungen = _ruhe_sichern(naht, nr, zweige, lage.epoche)                      # P8, P9
    remote_namen = {lokal: name for lokal, name, _ in sicherungen if lokal}
    fertig = _ruhe_vermerk(naht, nr, lage, sicherungen, wort)                       # W1
    try:                                                                         # W2
        marke_ab = _ruhe_marke_ab(naht, nr, lage)
    except Abbruch as exc:
        raise Abbruch(f"nichts geräumt: {exc}") from exc
    fortsetzung = fertig and not lage.hat_marke
    vorab, ziel_weg = None, []

    def stand():                                    # zuletzt belegter Raeum-Stand (D5); Marke wird hier immer zurueckgesetzt
        return (["Git-Eintrag ausgetragen"] if ziel_weg else []), False
    try:
        while True:
            gewartet = _ruhe_arbeit_pruefen(naht, nr, arbeit_pfade, marke_ab, vorab=vorab,
                                           merker=merker, stand=stand, belege=belege) or gewartet   # W3
            if ziel is not None and not ziel_weg:
                if os.path.lexists(ziel.pfad):
                    raise Abbruch("Pfad inzwischen vorhanden; nichts geräumt")
                naht.git("worktree", "remove", "--force", str(ziel.pfad))
                ziel_weg.append(True)
            try:                                                                    # W5: Orca verweigert, Sitzung arbeitet
                _orca_rest_raeumen(naht, nr, eintrag, vorbereitet="Marke ab, Zweig gesichert",
                                   arbeitet=lambda: _ruhe_w5_lesen(naht, nr, arbeit_pfade, marke_ab,
                                                                   stand, belege=belege))
            except _ErneutWarten as erneut:
                vorab = str(erneut)
                continue
            break
        _ruhe_zweige_raeumen(naht, nr, zweige, remote_namen)                        # W6
    except KeyboardInterrupt:                       # Strg+C in W3 bis W5: Marke und Text nach dem Stand (D5)
        _ruhe_abbrechen(naht, nr, marke_ab, stand, "ruhen beim Warten abgebrochen", RuheAbgebrochen)
    except (KindArbeitet, RuheAbgebrochen, _ZustandAbbruch):
        raise
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        raise Abbruch(f"Marke ab · {exc}; derselbe Befehl setzt fort") from exc
    return _ruhe_ergebnis(naht, nr, lage, sicherungen, fortsetzung, gewartet)       # W7


@dataclass(frozen=True)
class _RuheSeite:
    """B'7.3b (e): eine der zwei Seiten eines `ks-bau`-Tickets. `haupt` = Repo-Ordner (Papier-Grundkopie, ks-bau-Klon):
    `cwd` jeder Zweig-Lesung, jedes Pushs und jeder Zweig-Loeschung; `ordner` = Ticket-Ordner, `None` wenn er fehlt."""
    art: str                 # "papier" | "code"
    praefix: str             # Paar im Ruhe-Vermerk: Papier wie im Alt-Weg ohne Praefix, Code `ks-bau:` (das liest `weg_von`)
    haupt: Path
    ordner: Path | None
    soll: Path | None = None  # erwarteter Ordner-Pfad, auch wenn er fehlt (ordnet einen Orca-Rest ohne Ordner der Seite zu)


def _ruhe_seiten(naht, nr, ziel):
    """Papier zuerst, dann Code (B'5-Muster). Papier-Ordner ueber `naht.papier_soll()`/`papier_vorhanden()`: in Produktion der Vertrag
    `papier_ordner_von()` (`KS_PAPIER_ROOT`/`papier_root`), im Test ein Fake (Runde 2, gc-s1-v0-3)."""
    from ticket_sitzung import PAPIER_PROJEKT, WERKZEUG_PROJEKT
    klon = Path(ziel.repo) if ziel is not None and ziel.repo is not None else Path(naht.grundkopie_pfad(WERKZEUG_PROJEKT))
    code = Path(ziel.pfad) if ziel is not None and ziel.pfad is not None and ziel.repo is not None else None
    soll = Path(naht.papier_soll(nr))
    if ziel is not None and ziel.repo is None and ziel.pfad is not None and norm(ziel.pfad) != norm(soll):
        # Audit 45755a55a9b6 (cr-6): eine Hauptordner-Registrierung (Repo `kalter-stern`, Ordner fehlt) ist die Papier-Seite am Soll-Pfad
        # oder am anderen Papier-Ort; sonst ist sie bei einem ks-bau-Ticket unerklaerlich: nie als Code-Seite im Klon suchen,
        # Abbruch vor jeder Wirkung. Der registrierte Pfad gilt weiter, solange am Soll-Pfad nichts steht.
        papier_orte = {norm(p) for p in _ticket_orte_papier(nr)}
        with _orts_fehler():
            soll_steht = wurzeln.pfad_steht(soll)
        if norm(ziel.pfad) not in papier_orte or soll_steht:
            raise Abbruch(f"Registrierung {ziel.pfad} (Hauptordner) bei einem ks-bau-Ticket nicht erklaerbar "
                          f"(Papier-Ordner waere {soll}); nichts geändert")
        soll = Path(ziel.pfad)
    papier = naht.papier_vorhanden(nr, code)
    with _orts_fehler():
        code_steht = code is not None and wurzeln.pfad_steht(code)
    return (_RuheSeite("papier", "", Path(naht.grundkopie_pfad(PAPIER_PROJEKT)),
                       None if papier is None else Path(papier), soll),
            _RuheSeite("code", WERKZEUG_PROJEKT + ":", klon, code if code_steht else None, code))


def _ruhe_ks_bau_ordnerlos(naht, nr):
    """True = Weg `ks-bau`, False = Weg `alt` (oder ohne Beleg aus dem kalter-stern-Skript).

    Ordnerloses Ticket: `ks-bau` nach derselben Erkennung wie `ende` (`_ordnerlos_weg()`): Klon-Zweig,
    Papier-Ordner und Ruhe-Vermerk zusammen, nicht nur der Klon-Zweig (ein Vermerk mit `ks-bau:`-Paar haelt den Weg auch dann, wenn der
    Klon-Zweig schon geraeumt ist).

    Nach Raeumung erhalten Marke, Ruhe-Paar oder Zwei-Seiten-Landetelemetrie den ks-bau-Weg.
    Runde 3 (gc-s1-v0-2 / cr-2): fail-closed. `alt` fuehrt auf den Alt-Weg (aus ks-bau ueber `_AltEndeNaht`, #6533), unbelegtes
    `None` nur aus dem kalter-stern-Skript (aus ks-bau: Abbruch); jeder `Abbruch` der Erkennung (Klon unlesbar,
    `ls-remote` scheitert, Vermerk widerspricht dem Fundort, nur ein Papier-Zweig ohne Vermerk und Marke) endet hier vor jeder Wirkung
    mit dem Handgriff-Text der Weg-Erkennung (Router-Entscheid A, wie `auf` und `ende`). Einzige Ausnahme, nur aus dem
    kalter-stern-Skript, ist der eindeutige Alt-Befund (`_weg_schon_alt`: Alt-Vermerk ohne `ks-bau:`-Paar bei unlesbarem Klon);
    aus ks-bau bricht auch er ab (Sperre wie `ende_naht()`: ein ungelandeter ks-bau-Zweig ist nicht auszuschliessen)."""
    weg, hinweis = _ruhe_ordnerlos_weg(naht, nr)
    if (weg is None or hinweis is not None) and _skript_weg(naht) == "ks-bau":    # Hinweis = Klon unlesbar
        raise Abbruch(_alt_aufruf(naht, "ruhen", nr))
    if hinweis is not None:
        print(hinweis, file=sys.stderr)
    return weg == "ks-bau"


def _ruhe_ordnerlos_weg(naht, nr):
    """Gemeinsame lokale/ferne Weg-Wahl samt eindeutigem Alt-Vermerk bei unlesbarem Klon."""
    hinweis = None
    try:
        weg = _ordnerlos_weg(naht, nr)
    except Abbruch as exc:
        from ticket_sitzung import WegGemischt
        # #6533: gelandeter ks-bau-Zweig neben den kalter-stern-Resten; ungelandet oder unlesbar bleibt beim Abbruch unten
        if (isinstance(exc.__cause__, WegGemischt) and _skript_weg(naht) == "ks-bau"
                and _weg_schon_alt(naht, nr, [])):
            try:
                _ks_bau_zweige_gelandet(naht, nr)
            except Abbruch:
                raise exc
            return "alt", None
        # Sammel-Nachbesserung 2 (cr-3): ein unlesbarer Klon sperrt kein eindeutig altes Ticket (Alt-Vermerk ohne `ks-bau:`-Paar);
        # ein Widerspruch ("nicht eindeutig") und jedes andere Ticket bleiben Abbruch.
        if "nicht bestimmbar" in str(exc) and _weg_schon_alt(naht, nr, []):
            hinweis = (f"HINWEIS: ks-bau-Klon unlesbar, Weg von #{nr} ist am Alt-Vermerk eindeutig alt; "
                       f"ruhen laeuft auf dem Alt-Weg: {exc}")
            weg = "alt"
        else:
            raise
    # #6533: fertig geruht ohne jeden Zweig, dann belegt allein der Ruhe-Vermerk den Alt-Weg
    if weg is None and _skript_weg(naht) == "ks-bau" and _weg_schon_alt(naht, nr, []):
        weg = "alt"
    return weg, hinweis


def _ruhe_seite_vorpruefen(naht, nr, s, repo_wurzeln):
    """T7-82/83: Phase A (Struktur und Zweig lesend), fuer jeden vorhandenen Ordner.
    Aufrufer: A alle Strukturen/Zweige -> B gemeinsamer Sitzungsstand (working wartet)
    -> C alle Terminals L0-L3 lesend -> D alle Zweige frisch, dann alle Sauberkeiten,
    erst danach Handgriffe und Abbruch -> E fetch/Zweige/Teilzustand/Reste/Sicherungsplan
    -> letzte Sitzungs-Lesung (working wartet) -> F close/Push/Vermerk/Marke/Raeumen.
    Rueckgabe: (Zweig, Orca-Eintrag, Orca-Beleg, Ziel); keine Datei-Pruefung oder Wirkung.
    """
    pfad = s.ordner
    if norm(pfad) == norm(Path.cwd()) or norm(Path.cwd()).startswith(norm(pfad) + os.sep):
        raise Abbruch("eigener Ordner als Ziel; nichts geändert")
    if norm(pfad) in repo_wurzeln:
        raise Abbruch("Orca-Repo-Wurzel; ruhen nicht anwendbar; nichts geändert")
    daten = orca_liste(naht, lokaler_pfad=pfad)
    eintrag = eintrag_finden(daten["worktrees"], pfad)
    if eintrag is None:
        raise Abbruch(f"Orca-Eintrag fehlt fuer {pfad}; nichts geändert")
    beleg = lokal_belegt(daten, ordner=pfad)
    zweig = naht.git("rev-parse", "--abbrev-ref", "HEAD", cwd=pfad).stdout.strip()
    ziel = Ziel(pfad, zweig, repo=s.haupt if s.art == "code" else None)
    if ziel.nr != nr:
        raise Abbruch(f"Ordner {pfad}: kein Ticket-Zweig von #{nr} ({zweig}); nichts geändert")
    return zweig, eintrag, beleg, ziel


def _ruhe_registrierung_austragen(naht, s, *, nach_rm=None):
    """Runde 2, cr-2: Git fuehrt den erwarteten Ordner der Seite noch, er fehlt auf der Platte (von Hand geloescht): genau dieser
    Eintrag wird mit `git worktree remove --force <pfad>` im Repo der Seite ausgetragen (wie `ruhen_ohne_ordner`, nie `prune`);
    sonst scheitert das Loeschen des Zweigs, weil er noch ausgecheckt gilt. Nur Eintraege, deren Ordner fehlt."""
    if s.soll is None:
        return
    roh = naht.git("worktree", "list", "--porcelain", "-z", cwd=s.haupt).stdout
    for zeile in roh.split("\0"):
        if zeile.startswith("worktree ") and norm(zeile[9:]) == norm(s.soll):
            with _orts_fehler():
                steht = wurzeln.pfad_steht(zeile[9:])
            if not steht:
                naht.git("worktree", "remove", "--force", zeile[9:], cwd=s.haupt)
                if nach_rm is not None:
                    nach_rm()


def _ruhe_paare_ungelandet(naht, s, remote_paare):
    """Paare `<Praefix><Zweig>@<sha>` der `origin`-Zweige einer Seite, die der erste Lauf sichern musste (ungelandet, nicht in
    `origin/main`); ein gelandeter Zweig steht nie im Vermerk. EIN Filter fuer den Teilzustand und fuer "ruht schon" (Runde 3)."""
    return {s.praefix + f"{n}@{sha}" for n, sha in remote_paare
            if naht.git("merge-base", "--is-ancestor", sha, "origin/main", erlaubt=(0, 1), cwd=s.haupt).returncode == 1}


def ruhen_ks_bau(naht, nr, wort, ziel=None, *, ordnerlos_erlaubt=False, fern_ort=None):
    """B'7.3b (e) (V2, E7-20): `ruhen` fuer ein Ticket aus `ks-bau` (Papier-Ordner in `kalter-stern` und Code-Ordner im
    ks-bau-Klon). Gleiche Folge wie `ruhen()`, aber je Seite: (1) Vorpruefungen BEIDER Ordner vor jeder Wirkung,
    (2) sichern Papier zuerst, dann Code, `cwd` je Repo, (3) EIN Ruhe-Vermerk mit den Paaren beider Repos (Code-Paare
    `ks-bau:<Zweig>@<sha>`), (4) Marke ab, (5) raeumen Papier zuerst, dann Code. Ein belegter Teilzustand (Seite schon
    geraeumt, ihr Zweig auf origin, Vermerk traegt beide Seiten) setzt fort; ohne diesen Beleg endet es vor jeder Wirkung.
    T7-82/83, je Durchlauf zuerst fuer ALLE vorhandenen Ordner:
    A Struktur/Zweige lesend -> B gemeinsamer Sitzungsstand (working wartet)
    -> C Terminals L0-L3 lesend -> D alle Zweige frisch, dann alle Sauberkeiten,
    danach Handgriffe nur aus Sauberkeits-Fehlern und Abbruch (auch bei Diagnosefehler
    bleibt der urspruengliche Sauberkeits-Fehler sichtbar)
    -> E fetch/Zweige/Teilzustand/Orca-Reste/Sicherungsplan (P8/P9 lesend)
    -> letzte Sitzungs-Lesung (working wartet) -> F Start-Shells frisch pruefen/schliessen,
    Push, Vermerk, Marke, Raeumen. Ruecksprung nur aus B und letzter Sitzungs-Lesung;
    dabei noch kein close oder Handgriff. Ordnerlos bleiben Zweige, Orca-Reste und Vermerk."""
    papier, code = seiten = _ruhe_seiten(naht, nr, ziel)
    for s in seiten:
        if not (s.haupt / ".git").exists():
            raise Abbruch(f"{s.art}: Repo {s.haupt} ist kein Git-Ordner; nichts geändert")
    vorhanden = [s for s in seiten if s.ordner is not None]
    if not vorhanden and not ordnerlos_erlaubt:
        if fern_ort is not None:
            # fern_lauf erkennt diesen Wortlaut und meldet _FernOrdnerFehlt
            # an den Koordinator; nur er darf die Ordnerlos-Freigabe erteilen.
            raise Abbruch(f"am Rechner {fern_ort} kein Ordner zu #{nr}; nichts geaendert")
        ordnerlos_pruefen(naht, nr, "ruhen")
    merker, gewartet, vorab = _WarteMerker(), None, None
    while True:
        belege = {}
        for s in vorhanden:
            daten = orca_liste(naht, lokaler_pfad=s.ordner)
            belege[norm(s.ordner)] = lokal_belegt(daten, ordner=s.ordner)
        try:
            sid, person = _ruhe_abwarten(naht, [s.ordner for s in vorhanden], vorab, merker, belege=belege)
        except KeyboardInterrupt:
            raise RuheAbgebrochen("ruhen beim Warten abgebrochen; nichts geaendert") from None
        if person:
            raise KindArbeitet("Kind arbeitet wieder; nichts geschlossen, nichts geraeumt")
        gewartet, vorab = sid or gewartet, None
        lage = _ruhe_ticket(naht, nr)                                                   # P3
        _ruhe_notiz_pflicht(lage)                                                       # P4
        repo_wurzeln = orca_repo_wurzeln(naht) if vorhanden else {}
        fremd = [p for p in naht.werkstuecke(nr) if norm(p) != norm(papier.ordner or "")]
        if fremd:
            raise Abbruch("Werkstueck vorhanden; nichts geändert")
        agenten_aus(naht.orca("agent", "list"), "nichts geraeumt", lokal=True)
        try:
            struktur = {s.art: _ruhe_seite_vorpruefen(naht, nr, s, repo_wurzeln) for s in vorhanden}  # A
            belege.update({norm(s.ordner): struktur[s.art][2] for s in vorhanden})  # B/P6
            sitzung, grund = _stand_im_ordner(naht, [s.ordner for s in vorhanden], True, belege=belege)
            if grund is not None:
                raise Abbruch(f"Orca-Zustand nicht bestimmbar: {grund}; nichts geaendert")
            if sitzung is not None:
                raise KindArbeitet("Kind arbeitet wieder; nichts geschlossen, nichts geraeumt", sitzung=sitzung)
        except KindArbeitet as exc:
            if isinstance(exc.sitzung, dict) and exc.sitzung.get("state") == "working":
                vorab = exc.sitzung.get("orcaSessionId") or "ohne Id"
                continue
            raise
        for s in vorhanden:  # C: erst ALLE Terminals einordnen, noch keines schliessen
            _leere_terminals_schliessen(naht, s.ordner, nur_pruefen=True)
        befund, fehler, handgriffe = {}, [], []
        for s in vorhanden:  # D: ALLE Zweige vor P7 frisch lesen; W4 bindet nur HEAD, nicht den Zweignamen.
            zweig = naht.git("rev-parse", "--abbrev-ref", "HEAD", cwd=s.ordner).stdout.strip()
            z = Ziel(s.ordner, zweig, repo=s.haupt if s.art == "code" else None)
            if z.nr != nr:
                raise Abbruch(f"Ordner {s.ordner}: kein Ticket-Zweig von #{nr} ({zweig}); nichts geändert")
            vorher, eintrag, beleg, _ = struktur[s.art]
            if zweig != vorher:
                raise Abbruch(f"Ordner {s.ordner}: Zweig seit der Vorpruefung geaendert "
                              f"({vorher} -> {zweig}); nichts geändert")
            befund[s.art] = zweig, eintrag, beleg, z
        for s in vorhanden:  # D/P7: alle Ordner pruefen, Handgriffe nur sammeln
            z = befund[s.art][3]
            try:
                ordner_sauber_pruefen(naht, z)
            except Abbruch as exc:
                fehler.append(exc)
                try:
                    unbekannt = [str(p) for p, _, bekannt in ignorierte_dateien(naht, s.ordner) if not bekannt]
                except (Abbruch, OSError):
                    raise exc from None  # Diagnose an der Git-Grenze darf P7 nicht verdecken.
                if unbekannt:
                    handgriffe.append(unbekannt)
        for unbekannt in handgriffe:
            hinweis = _handgriff_ablegen(
                nr, f"Löschen von {', '.join(unbekannt)} freigeben (Einchecken macht die Sitzung selbst, dann ist diese Zeile hinfällig)",
                "Stand-Notiz da, nichts geraeumt", "unbekannte Dateien im Ordner (Halt 2)",
                ["--fester-halt", "loeschung"])
            print("Handgriff: " + hinweis, file=sys.stderr)
        if fehler:
            raise fehler[0]
        for s in seiten:                                                                # E/P5
            naht.git("fetch", "origin", cwd=s.haupt)
        zweige = {s.art: _ticket_zweige(naht, nr, s.haupt) for s in seiten}
        remote = {s.art: _remote_ticket_zweige(naht, nr, s.haupt) for s in seiten}
        marken = _ruht_marken(lage.kommentare, nr)
        if vorhanden:
            for s in seiten:
                if s.ordner is None:     # Teilzustand: nur belegt, wenn Zweig auf origin UND ein Vermerk beide Seiten traegt
                    # Runde 2, cr-3: nur Zweige, die der erste Lauf sichern musste (ungelandet); ein gelandeter Zweig steht nie im Vermerk
                    paare = _ruhe_paare_ungelandet(naht, s, remote[s.art])
                    if not paare and not any(ungelandet for _, ungelandet in zweige[s.art]):
                        continue         # Sammel-Nachbesserung 2 (cr-2): "Seite leer" (nichts Ungelandetes lokal oder auf origin) ist kein Teilzustand
                    lokal_offen = [z for z, ungelandet in zweige[s.art] if ungelandet
                                   and not any(naht.git("merge-base", "--is-ancestor", z, sha, erlaubt=(0, 1),
                                                        cwd=s.haupt).returncode == 0 for _, sha in remote[s.art])]
                    if lokal_offen or not any(paare <= m and any(p.startswith(code.praefix) for p in m) for m in marken):
                        raise Abbruch(f"Teilzustand nicht belegt: der {s.art}-Ordner fehlt, aber sein Zweig steht nicht auf "
                                      "origin oder der Ruhe-Vermerk trägt nicht die Paare beider Repos; nichts geräumt")
        daten = orca_liste_lokal(naht)
        if daten["truncated"] is not False or not isinstance(daten["hostScope"]["omittedHostIds"], list):
            raise Abbruch("Orca-Liste unvollstaendig; nichts geändert")
        reste =[e for e in daten["worktrees"] if e["branch"] is not None and e.get("hostId", "local") == "local"
                 and re.fullmatch(rf"refs/heads/ticket/{re.escape(nr)}-.+", e["branch"])
                 and isinstance(e["path"], str) and e["path"] and not os.path.lexists(e["path"])]
        rest_pfade = [e["path"] for e in reste]
        belege.update({norm(p): True for p in rest_pfade})  # frischer lokaler Orca-Rest mit fehlendem Pfad
        arbeit_pfade = [s.ordner for s in vorhanden] + rest_pfade
        kopf = {a: naht.git("rev-parse", "HEAD", cwd=b[3].pfad).stdout.strip() for a, b in befund.items()}  # W4
        plaene = {s.art: _ruhe_sichern_planen(naht, nr, zweige[s.art], lage.epoche, s.haupt, ks_bau=True)
                  for s in seiten}  # E/P8/P9 beide Seiten vor der letzten Sitzungs-Lesung
        try:
            # Letzte Sitzungs-Lesung nach ganz E, vor dem ersten close.
            # Ruecksprung ins Warten hat noch keine Shell/Handgriff-Wirkung.
            neu = _ruhe_arbeit_pruefen(naht, nr, arbeit_pfade, False,
                                       ordner=None, merker=merker, belege=belege)
        except KeyboardInterrupt:
            raise RuheAbgebrochen("ruhen beim Warten abgebrochen; nichts geraeumt") from None
        if neu:
            gewartet = neu or gewartet
            continue  # Notiz, Koepfe und beide Seiten nach dem Warten neu lesen
        if any(naht.terminale_im(p, lokaler_beleg=belege[norm(p)]) for p in rest_pfade):
            raise Abbruch("Lebendes Terminal im Orca-Rest ohne Ordner; nichts geaendert")
        if not vorhanden and not reste and not any(zweige.values()) and not lage.hat_marke:
            paare = set().union(*(_ruhe_paare_ungelandet(naht, s, remote[s.art]) for s in seiten))   # Runde 3 (gc-s0-v0-1): wie der Teilzustand
            if marken if not paare else any(paare <= m for m in marken):
                return f"#{nr}: ruht schon"
        break
    for s in vorhanden:  # F: erst jetzt wirken, frische Zweitpruefung vor jedem close
        rest = _leere_terminals_schliessen(naht, s.ordner)
        if rest:
            _terminal_sperrt(rest[0], "nach close noch lebend")
    sich = {s.art: _ruhe_sichern_ausfuehren(naht, plaene[s.art], s.haupt) for s in seiten}   # Papier zuerst
    vermerk = [(l, s.praefix + n, sha) for s in seiten for l, n, sha in sich[s.art]]
    if not sich["code"]:
        vermerk.append((None, code.praefix + RUHE_KEIN_ZWEIG, None))                # haelt den Weg `ks-bau` lesbar
    fertig = _ruhe_vermerk(naht, nr, lage, vermerk, wort)                           # W1
    marke_ab = _ruhe_marke_ab(naht, nr, lage)                                       # W2
    fortsetzung = fertig and not lage.hat_marke
    vorab, geraeumt, registrierungen = None, set(), []
    entfernte_reste = set()  # W5 kann mitten in einer Seite erneut warten.

    def stand():
        weg = [s for s in vorhanden if not os.path.lexists(s.ordner)]
        fakten = [f"{s.art}-Ordner weg" for s in weg] + list(registrierungen)
        return fakten, bool(weg)

    try:
        while True:
            gewartet = _ruhe_arbeit_pruefen(
                naht, nr, arbeit_pfade, marke_ab, ordner=[s.ordner for s in vorhanden],
                vorab=vorab, merker=merker, stand=stand, belege=belege) or gewartet  # W3
            vorab = None
            try:
                for s in seiten:  # W4 bis W6: Papier zuerst, fertige Seiten beim W5-Wiederlauf nicht doppelt raeumen
                    if s.art in geraeumt:
                        continue
                    namen = {l: n for l, n, _ in sich[s.art] if l}
                    if s.ordner is None:
                        for e in reste:
                            if e["id"] in entfernte_reste:
                                continue
                            ist_papier = norm(e["path"]) in {norm(p) for p in (papier.soll, *_ticket_orte_papier(nr))}
                            if ist_papier == (s.art == "papier"):
                                _orca_rest_raeumen(
                                    naht, nr, e, vorbereitet="Marke ab, Zweig gesichert",
                                    arbeitet=lambda: _ruhe_w5_lesen(
                                        naht, nr, arbeit_pfade, marke_ab, stand, belege=belege))
                                entfernte_reste.add(e["id"])
                        _ruhe_registrierung_austragen(naht, s)
                        registrierungen.append(f"{s.art}-Git-Eintrag geprueft/ausgetragen")
                    else:
                        _, eintrag, beleg, z = befund[s.art]
                        ordner_sauber_pruefen(naht, z, kopf[s.art])  # W4
                        if naht.git("rev-parse", "HEAD", cwd=s.ordner).stdout.strip() != kopf[s.art]:
                            raise Abbruch("HEAD seit der Sicherung bewegt; nichts geraeumt")
                        _einordnung_protokoll_sichern(s.ordner, nr, s.art)
                        try:
                            naht.orca("worktree", "rm", "--worktree", "id:" + eintrag["id"])
                        except (Abbruch, OSError) as exc:
                            sid = _ruhe_w5_lesen(naht, nr, arbeit_pfade, marke_ab, stand, belege=belege)
                            if sid:
                                raise _ErneutWarten(sid) from exc
                            versuch = f"orca worktree rm --worktree id:{eintrag['id']}"
                            handgriff = f"Arbeitsordner-Eintrag id:{eintrag['id']} in der Orca-App entfernen"
                            hinweis = _handgriff_ablegen(nr, handgriff, "Marke ab, Zweig gesichert", "Orca verweigert rm",
                                                        [f"--versuch={versuch}",
                                                         "--fehler=" + (str(exc).strip() or type(exc).__name__)])
                            raise Abbruch(f"Handgriff: {handgriff}; Orca verweigert rm: {exc}; {hinweis}") from exc
                        if os.path.isdir(s.ordner):
                            raise Abbruch("rm Exit 0, Ordner noch da")
                        if eintrag_finden(orca_eintraege(
                                naht, "Orca-Liste unvollstaendig; Raeum-Ergebnis nicht belegbar",
                                lokaler_pfad=s.ordner, beleg=beleg), s.ordner):
                            raise Abbruch("Orca-Eintrag nach rm noch da")
                    _ruhe_zweige_raeumen(naht, nr, zweige[s.art], namen, s.haupt)
                    geraeumt.add(s.art)
            except _ErneutWarten as erneut:
                vorab = str(erneut)
                continue
            break
    except KeyboardInterrupt:
        _ruhe_abbrechen(naht, nr, marke_ab, stand, "ruhen beim Warten abgebrochen", RuheAbgebrochen)
    except (KindArbeitet, RuheAbgebrochen, _ZustandAbbruch):
        raise
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        text = f"Marke ab · {exc}"
        fakten, _ = stand()
        if fakten:
            text += " · bereits: " + ", ".join(fakten)
        stehen = [s.ordner for s in vorhanden if os.path.isdir(s.ordner)]
        if stehen:
            text += " · " + halter_nach_fehler(naht, nr, stehen[0], text)
        raise Abbruch(text + "; derselbe Befehl setzt fort") from exc
    return _ruhe_ergebnis(naht, nr, lage, vermerk, fortsetzung, gewartet)  # W7


def _stand_im_ordner(naht, ordner_liste, rang=False, *, belege=None):
    """E7.12f: (arbeitende Sitzung, None) · (None, None) bei Ruhe · (None, Grund) wenn nicht bestimmbar.

    `arbeitende_sitzungen` liefert je Ordner die Sitzungen mit `working`/`blocked`/`waiting`;
    ein fehlender/unbekannter Zustand oder ein Orca-Ausfall kommt als Ausnahme und wird hier zu
    einem Grund - der Aufrufer entscheidet nach Lesung (vor jeder Wirkung: Abbruch; bei der
    zweiten/dritten Lesung: wie "arbeitet", Vorgabe (d)).

    Vorgabe (`rang=False`): wie 3ecfa0e717 - erster Treffer oder erster Lesefehler, in Pfad-Reihenfolge
    (`ende`, `ende --alle-pruefen`, Rest-Pruefung: ein Lesefehler wird dort als "uebersprungen" behandelt).
    Nur `ruhen` (P6, W3) setzt `rang=True` (#4649 E12, Audit Runden 4, 6 und 9): `blocked`/`waiting` in
    irgendeinem lesbaren Pfad > irgendein Pfad unlesbar > erste `working`-Sitzung > Ruhe. Ein Lesefehler
    in einem Pfad verdeckt keine Person-Sitzung eines anderen; eine `working`-Sitzung keinen Lesefehler.

    `belege` (M1, #4614) ordnet je normiertem Ordner den begruendeten lokalen Beleg zu und wird an die Lesungen
    durchgereicht; ohne Zuordnung gilt der Ordner als ohne Beleg (altes Verhalten)."""
    if not rang:
        try:
            for ordner in ordner_liste:
                treffer = arbeitende_sitzungen(naht, ordner, beleg=None if belege is None else belege.get(norm(ordner)))
                if treffer:
                    return treffer[0], None
            return None, None
        except (Abbruch, OSError) as exc:          # OrcaAusfall ist ein Abbruch
            return None, str(exc)
    erster, grund = None, None
    for ordner in ordner_liste:
        try:
            treffer = arbeitende_sitzungen(naht, ordner, beleg=None if belege is None else belege.get(norm(ordner)))
        except (Abbruch, OSError) as exc:
            grund = grund or str(exc)
            continue
        for t in treffer:
            if t.get("state") in ("blocked", "waiting"):
                return t, None
        if treffer and erster is None:
            erster = treffer[0]
    if grund is not None:
        return None, grund
    return erster, None


def _wieder_oeffnen(naht, nr, kommentar):
    """Ein in diesem Lauf geschlossenes Ticket wieder oeffnen (E7.12f (i), Vorgabe (c)).

    Leer bei Erfolg, sonst der Handgriff-Satz; der urspruengliche Befund bleibt die Meldung."""
    try:
        naht.gh("issue", "reopen", nr, "--comment", kommentar)
        return ""
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        return f"; Handgriff: `gh issue reopen {nr}` ({exc})"


class PraxisFetchNoetig(ValueError):
    """Lokal fehlendes Objekt ist ohne Fetch noch kein belegter Fund."""


_PRAXIS_FETCH_VORSCHAU = "Ohne Fetch nicht belegbar; der wirkende Lauf holt zuerst: "


def _praxis_vorfahre(naht, von, bis, *, lesend=False, **kw):
    """0/1: Vorfahrenbeleg; 128: belegbar unbekannter Commit, sonst Ausfall.

    Erst bei gescheiterter Vorfahrenfrage die Objekte einzeln lesen, nie Fehlertexte deuten.
    `cat-file -e <ref>^{commit}` meldet ein fehlendes Commit-Objekt mit Exit 1/128.
    """
    beleg = naht.git("merge-base", "--is-ancestor", von, bis, erlaubt=(0, 1, 128), **kw)
    if beleg.returncode in (0, 1):
        if lesend and beleg.returncode == 1 and "origin/main" in (von, bis):
            raise PraxisFetchNoetig("Stand nicht in lokalem origin/main, ohne Fetch nicht belegbar")
        return beleg.returncode
    if beleg.returncode == 128:
        # Ein fehlendes Objekt ist erst bei lesbarem Repository ein Fund.
        # Eine einzige Zusatz-Lesung prueft zugleich origin/main, wo beteiligt.
        refs = ("origin/main^{commit}",) if "origin/main" in (von, bis) else ()
        repo = naht.git("rev-parse", "--git-dir", *refs, **kw)
        if repo.returncode != 0:
            raise ValueError(f"Repository oder origin/main nicht lesbar (git Exit {repo.returncode})")
        for ref in (von, bis):
            if ref == "origin/main":
                continue
            objekt = naht.git("cat-file", "-e", f"{ref}^{{commit}}", erlaubt=(0, 1, 128), **kw)
            if objekt.returncode in (1, 128):
                if lesend:
                    raise PraxisFetchNoetig("Commit lokal unbekannt, ohne Fetch nicht belegbar")
                return 128
            if objekt.returncode != 0:
                raise ValueError(f"Commit-Objekt nicht lesbar (git Exit {objekt.returncode})")
    raise ValueError(f"Commit-Pruefung nicht lesbar (git Exit {beleg.returncode})")


def _ohne_pr_freigabe(naht, nr, marke_commit, handgriff, *, lesend, verworfen=False, teile):
    """#5826 E1: gueltige Marke wie bisher, sonst lokaler Zweig direkt auf main."""
    fehlt = _PRAXIS_UNLESBAR
    frisch = True if lesend else teile.einmal("Code-fetch", lambda: naht.git("fetch", "origin", "main"))
    if verworfen:
        if marke_commit is not None and not teile.hinweise and not teile.fehler:
            return True, f"Praxis-Lauf: gruen {marke_commit[:12]}, Landungsbeleg; Restzweig verworfen"
        return True, "Praxis-Lauf: Restzweige verworfen; keine Zweig-Landung geprueft"
    if marke_commit is None or teile.ersetzt_halt:
        # Den direkten Landungsbeleg vervollstaendigt die zentrale Pflichtliste.
        return True, "Praxis-Lauf: Ticket-Zweige auf origin/main geprueft"
    zweige = teile.einmal("Code-Zweige", lambda: naht.git(
        "branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)").stdout.split())
    if zweige is not fehlt:
        for zweig in zweige:
            ziel = marke_commit if marke_commit is not None and not teile.ersetzt_halt else "origin/main"
            beleg = teile.lesen(f"Code-Zweig {zweig}", lambda: _praxis_vorfahre(
                naht, zweig, ziel, lesend=lesend or frisch is fehlt))
            if beleg == 128:
                teile.fund(f"Praxis-Lauf: Zweig- oder Marken-Commit unbekannt ({zweig}); {handgriff}")
            elif beleg == 1:
                landung = teile.lesen(f"Code-Zweig {zweig} auf main", lambda: _praxis_vorfahre(
                    naht, zweig, "origin/main", lesend=lesend or frisch is fehlt))
                if landung == 0:
                    teile.hinweis(f"Praxis-Lauf: Zweig {zweig} nicht im Marken-Stand "
                                  f"{marke_commit[:12]}, aber auf origin/main; {handgriff}", ersetzt_halt=True)
                elif landung in (1, 128):
                    teile.fund(f"Praxis-Lauf: kein gemergter Ticket-PR und Zweig {zweig} nicht im "
                               f"Marken-Stand {marke_commit[:12]} und nicht auf origin/main; {handgriff}")
    if teile.hinweise or teile.fehler:
        return True, "Praxis-Lauf: Ticket-Zweige auf origin/main geprueft"
    if zweige == []:
        return True, "Praxis-Lauf: gruene Marke auf origin/main, nichts gelandet, kein Ticket-Zweig"
    return True, (f"Praxis-Lauf: gruen {marke_commit[:12]}, kein gemergter Ticket-PR, "
                  f"Ticket-Zweige enthalten")


def _kommentar_zeit(kommentar):
    zeit = kommentar["createdAt"]
    if not isinstance(zeit, str) or not zeit.endswith("Z"):
        raise ValueError("Kommentar ohne gueltiges createdAt")
    return datetime.fromisoformat(zeit[:-1] + "+00:00")


def _letzte_landung(kommentare, nr, seite=None):
    """Neueste LANDE-TELEMETRIE-Zeile. `seite` (Sammel-Nachbesserung 7, gc-r0-s1-v0-2): `papier` = nur Zeilen mit `Seite papier`,
    `code` = alle anderen (Code-Seite oder Alt-Zeile ohne Seite); `landen` schreibt erst Code (Landung, Marke), dann Papier
    (Landung, Marke): jede Marke zaehlt nur gegen die Landung ihrer eigenen Seite."""
    landungen = []
    for index, kommentar in enumerate(kommentare):
        kopf = kommentar["body"].split("\n")
        if kopf[0].startswith(f"LANDE-TELEMETRIE Ticket #{nr}:"):
            ist_papier = len(kopf) > 1 and kopf[1].strip() == "Seite papier"
            if seite is None or (seite == "papier") == ist_papier:
                landungen.append((_kommentar_zeit(kommentar), index, kommentar["createdAt"]))
    return max(landungen, default=None)


def _gemergte_ticket_prs(naht, nr, repo=None):
    """Gemergte PRs mit Kopf `ticket/<nr>-*`.

    `repo` (B'7.3b (c)): ausdruecklich `--repo <Eigentuemer>/<Repo>`; ohne ihn loest `gh` am `cwd` auf (Alt-Weg).

    gh liefert standardmaessig 30 PRs: bei voller Seite die Abrufmenge verdoppeln,
    bis die Antwort nachweislich vollstaendig ist (keine feste Treffer-Kappe).
    """
    limit = 30
    # #6506: auch ohne `repo` den aktuellen Code-Repo-Namen nennen, sonst sucht gh unter dem origin-Namen.
    name = wurzeln.repo_name_aktuell(repo or None, lambda args: naht.gh(*args), fehler=Abbruch)
    if repo or len(wurzeln.code_repo_varianten(name)) > 1:      # andere Repos ohne `repo`: wie bisher am cwd
        repo = name
    while True:
        prs = json.loads(naht.gh("pr", "list", "--state", "merged", "--search",
            f"head:ticket/{nr}-", "--limit", str(limit), "--json",
            "headRefName,mergeCommit,mergedAt", *(("--repo", repo) if repo else ())))
        if not isinstance(prs, list):
            raise ValueError("PR-Antwort ist keine Liste")
        if len(prs) < limit:
            break
        limit *= 2
    return [pr for pr in prs if pr["headRefName"].startswith(f"ticket/{nr}-")]


@dataclass(frozen=True)
class CodeSeite:
    """B'7.3b (c): Code-Seite eines `ks-bau`-Tickets: Repo `<Eigentuemer>/ks-bau` und Ordner (Ticket-Ordner, ordnerlos der Klon)."""
    repo: str
    cwd: Path
    ticket_ordner: bool = True


def code_seite(naht, ordner=None):
    from ticket_sitzung import _projekt_repo, WERKZEUG_PROJEKT
    return CodeSeite(_projekt_repo(WERKZEUG_PROJEKT),
                     Path(ordner) if ordner is not None else Path(naht.grundkopie_pfad(WERKZEUG_PROJEKT)))


_LANDESTAND_LEER = re.compile(r"^Landestand: code=LEER papier=GELANDET(?: \(PR #\d+\))?\s*$", re.MULTILINE)


def _letzter_landestand(kommentare, nr):
    """Nur Landestand im eigenen Telemetrie-Kommentar ist ein Beleg, nie ein Zitat."""
    zeilen = [k for k in kommentare if re.search(r"^Landestand:", k["body"], re.MULTILINE)]
    stand = _letzte_landung(zeilen, nr)
    return zeilen[stand[1]] if stand is not None else None


def _leer_fall(naht, nr, code, kommentare, landung, marke, handgriff, lesend, marke_zeit,
               *, code_prs, papier_prs, papier_grund, teile, kommentare_vollstaendig, nie_ordnerlos=False):
    """Code-Leerbeleg, wenn LEER moeglich ist; Quellen je einmal, Zweige einzeln.

    Der Aufrufer prueft Papier-Marke und Papier-Seite an ihrer einzigen Stelle.
    Eine ausgefallene PR-Liste belegt kein LEER; ihr Ausfall bleibt in `teile`.
    """
    fehlt = _PRAXIS_UNLESBAR
    nie_gelandet = landung is None and papier_prs == []
    stand = _letzter_landestand(kommentare, nr)
    if not nie_gelandet and stand is not None and not _LANDESTAND_LEER.search(stand["body"]):
        return None
    if code_prs is not fehlt and code_prs:
        return None
    ts = teile.lesen("Import ticket_sitzung", lambda: _praxis_import("ticket_sitzung"))
    ordnerlos = (not code.ticket_ordner or (ts is not fehlt and norm(code.cwd) == norm(
        naht.grundkopie_pfad(ts.WERKZEUG_PROJEKT))))
    frisch = True if lesend else teile.einmal("Code-fetch", lambda: naht.git("fetch", "origin", "main", cwd=code.cwd))
    zweige = teile.einmal("Code-Zweige", lambda: naht.git(
        "branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)", cwd=code.cwd).stdout.split())
    if frisch is not fehlt:
        for zweig in ([] if ordnerlos else ["HEAD"]) + ([] if zweige is fehlt else zweige):
            def zaehlen():
                zahl = naht.git("rev-list", "--count", f"origin/main..{zweig}", cwd=code.cwd).stdout.strip()
                if re.fullmatch(r"\d+", zahl) is None:
                    raise ValueError(f"rev-list nicht lesbar ({zweig}): {zahl!r}")
                if int(zahl) != 0:
                    if lesend:
                        raise PraxisFetchNoetig(f"Zweig {zweig} vor lokalem origin/main, ohne Fetch nicht belegbar")
                    return (f"Praxis-Lauf: Code-Seite: Zweig {zweig} traegt {zahl} Commit(s) "
                            f"vor origin/main; {handgriff}")
                return None
            teile.fund(teile.lesen(f"Code-Zweig {zweig}", zaehlen))
    remote = teile.lesen("Code-origin-Zweige", lambda: naht.git(
        "ls-remote", "--heads", "origin", f"ticket/{nr}-*", cwd=code.cwd).stdout.splitlines())
    if remote is not fehlt:
        for zeile in remote:
            def remote_pruefen():
                t = zeile.split()
                if (len(t) != 2 or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", t[0]) is None
                        or not t[1].startswith("refs/heads/ticket/")):
                    raise ValueError(f"ls-remote nicht lesbar: {zeile!r}")
                if frisch is not fehlt:
                    beleg = _praxis_vorfahre(naht, t[0], "origin/main", lesend=lesend, cwd=code.cwd)
                    if beleg != 0:
                        if landung is None and code_prs is fehlt:
                            return (f"Praxis-Lauf: Code-Zweig {t[1].removeprefix('refs/heads/')} "
                                    f"{'hat einen unbekannten Commit' if beleg == 128 else 'ungelandet'}; {handgriff}")
                        return (f"Praxis-Lauf: Landestand meldet code=LEER, aber der Zweig {t[1].removeprefix('refs/heads/')} "
                                f"auf origin ist nicht in origin/main belegt; {handgriff}")
                return None
            teile.fund(teile.lesen("Code-origin-Zweig", remote_pruefen))
    teile.seiten["Code"] = frisch
    # Am eigenen Ordner bleibt der alte Lese-Anlass (Marke) hart. Ohne
    # Marke ersetzt der Status nur bei vollstaendigen Kommentaren einen
    # Marken-Halt. Fremder Klon-Status belegt bei unbekannter Landung nichts,
    # auch wenn eine einzelne Marke noch gelesen werden konnte.
    if (code.ticket_ordner and not nie_ordnerlos
            and (not ordnerlos or landung is not fehlt)
            and (marke is not None or kommentare_vollstaendig)):
        status = teile.lesen("Code-Status", lambda: naht.git(
            "status", "--porcelain", "--untracked-files=all", cwd=code.cwd).stdout.strip())
        if status is not fehlt and status:
            teile.fund(f"Praxis-Lauf: Code-Seite leer, aber Ordner {code.cwd} nicht sauber; {handgriff}")
    projekt_gemergt = _projekt_seiten_pruefen(naht, nr, handgriff, lesend, marke, marke_zeit, teile=teile)
    if nie_gelandet and projekt_gemergt is False:
        if not teile.funde and not teile.fehler and (teile.hinweise or nie_ordnerlos):
            teile.tor_entfallen = True
            return True, "Praxis-Tor entfaellt: auf keiner Seite etwas gelandet oder begonnen"
        return True, "Praxis-Lauf: gruen, auf keiner Seite etwas gelandet oder begonnen"
    if code_prs == [] and landung is not fehlt and (
            landung is not None or (papier_prs is not fehlt and papier_prs) or projekt_gemergt is True):
        if marke is None or marke.get("art") != "papier":
            teile.hinweis(f"Praxis-Lauf: keine Marke art=papier fuer die Papier-Seite; {handgriff}", ersetzt_halt=True)
        teile.hinweis(papier_grund, ersetzt_halt=True)
    if landung is not fehlt and code_prs == [] and papier_prs == [] and projekt_gemergt is False:
        repo = teile.lesen("Import TICKET_REPO", lambda: _praxis_import("welle_merge").TICKET_REPO)
        if repo is not fehlt:
            teile.fund(f"Praxis-Lauf: kein gemergter Papier-/Projekt-Antrag (Papier: {repo}); {handgriff}")
    return True, ("Praxis-Lauf: Code-Seite nachweislich leer, "
                  "Papier-/Projekt-Antrag gemergt")


def _merge_zeit(pr):
    """gh-Merge-Zeit fuer beide Seiten: nur ein lesbarer UTC-Zeitstempel mit Z."""
    zeit = pr.get("mergedAt")
    if not isinstance(zeit, str) or not zeit.endswith("Z"):
        raise ValueError(f"Merge-Zeit nicht lesbar: ohne UTC-Zeitstempel ({zeit!r})")
    return datetime.fromisoformat(zeit[:-1] + "+00:00")


def _papier_merge_marke(papier_prs, marke, marke_zeit, handgriff, repo=None, *, teile=None):
    """Jeder Merge ist ein eigener Teil: alte Marke und unlesbare Zeit bleiben sichtbar."""
    eigen = teile is None
    if eigen:
        teile = _PraxisTeile()
    if repo is None:
        repo = teile.lesen("Import TICKET_REPO", lambda: _praxis_import("welle_merge").TICKET_REPO)
    seite = "Papier" if repo is _PRAXIS_UNLESBAR or repo.endswith("/kalter-stern") else "Projekt"
    for p in papier_prs:
        zeit = teile.lesen(f"{seite}-Merge-Zeit in {repo}", lambda: _merge_zeit(p))
        if marke is not None and zeit is not _PRAXIS_UNLESBAR and marke_zeit < zeit:
            teile.hinweis(f"Praxis-Lauf: die Marke ({marke['commit'][:12]}) ist aelter als der Merge des "
                       f"{seite}-Antrags in {repo} ({zeit.isoformat()}); {handgriff}", ersetzt_halt=True)
    if eigen:
        if teile.funde:
            return teile.funde[0] + ("; zusaetzlicher Ausfall: " + "; ".join(teile.fehler) if teile.fehler else "")
        if teile.fehler:
            raise ValueError("; ".join(teile.fehler))
    return None


def _projekt_seiten_pruefen(naht, nr, handgriff, lesend, marke, marke_zeit, *, teile):
    """Projekt-Seiten je Lauf genau einmal, auch beim zentralen Nachholen."""
    if "Projekt" not in teile.seiten:
        teile.seiten["Projekt"] = _projekt_seiten_lesen(
            naht, nr, handgriff, lesend, marke, marke_zeit, teile=teile)
    return teile.seiten["Projekt"]


def _projekt_seiten_lesen(naht, nr, handgriff, lesend, marke, marke_zeit, *, teile):
    """Projekt-Marken, Werkstuecke, Antraege und Git bleiben unabhaengige Teile."""
    fehlt = _PRAXIS_UNLESBAR
    ts = teile.lesen("Import ticket_sitzung", lambda: _praxis_import("ticket_sitzung"))
    if ts is fehlt:
        return fehlt

    def marken_lesen():
        daten = json.loads(naht.gh("issue", "view", nr, "--json", "labels"))
        if not isinstance(daten["labels"], list) or not all(isinstance(m["name"], str) for m in daten["labels"]):
            raise ValueError("Ticket-Marken nicht lesbar: labels ist keine Marken-Liste")
        daten = _ohne_reservierte_marken(daten, ts)
        return naht.projekt(dict(daten, number=nr)) if any(
            m["name"].startswith("projekt:") for m in daten["labels"]) else None

    projekt = teile.lesen("Ticket-Marken", marken_lesen)
    projekte = {} if projekt is fehlt or projekt is None else {projekt: []}
    werkstuecke = teile.lesen("Werkstuecke", lambda: naht.werkstuecke(nr))
    vollstaendig = projekt is not fehlt and werkstuecke is not fehlt
    if werkstuecke is not fehlt:
        for pfad in werkstuecke:
            rolle = teile.lesen(f"Werkstueck-Rolle {pfad}", lambda: naht.rolle_von(nr, pfad))
            vollstaendig &= rolle is not fehlt
            if rolle == "werkstueck":
                projekte.setdefault(Path(pfad).parent.name, []).append(Path(pfad))
    gemergt = False
    for projekt, ordner in sorted(projekte.items()):
        repo = teile.lesen(f"Projekt-Repo {projekt}", lambda: ts._projekt_repo(projekt))
        if repo is fehlt:
            vollstaendig = False
            continue
        prs = teile.lesen(f"Projekt-Antraege {repo}", lambda: _gemergte_ticket_prs(naht, nr, repo))
        vollstaendig &= prs is not fehlt
        gemergt |= prs is not fehlt and bool(prs)
        if prs is not fehlt:
            _papier_merge_marke(prs, marke, marke_zeit, handgriff, repo, teile=teile)

        def grundkopie():
            haupt = Path(naht.grundkopie_pfad(projekt))
            if not haupt.is_dir():
                raise ValueError(f"Grundkopie fehlt: {haupt}")
            return haupt
        haupt = teile.lesen(f"Projekt-Grundkopie {repo}", grundkopie)
        frisch = fehlt
        if haupt is not fehlt:
            frisch = _seiten_zweige_pruefen(naht, nr, haupt, handgriff, lesend,
                        gemergt=prs is not fehlt and bool(prs), repo=repo, seite=f"Projekt {repo}", teile=teile)
        for pfad in ordner:
            # Ohne Verknuepfung kein Git im Eltern-Repo. Restschutz bleibt beim Aufrufer.
            if not (pfad / ".git").exists():
                continue
            if frisch is not fehlt:
                def kopf_pruefen():
                    zahl = naht.git("rev-list", "--count", "origin/main..HEAD", cwd=pfad).stdout.strip()
                    if re.fullmatch(r"\d+", zahl) is None:
                        raise ValueError(f"Projekt-Ordner {pfad}: rev-list unlesbar ({zahl!r})")
                    if int(zahl) != 0:
                        if lesend:
                            raise PraxisFetchNoetig(f"Projekt-HEAD {pfad} ohne Fetch nicht belegbar")
                        return f"Praxis-Lauf: Projekt-Ordner {pfad}: HEAD vor origin/main ({zahl}); {handgriff}"
                    return None
                teile.fund(teile.lesen(f"Projekt-HEAD {repo} {pfad}", kopf_pruefen))
            status = teile.lesen(f"Projekt-Status {repo} {pfad}", lambda: naht.git(
                "status", "--porcelain", "--untracked-files=all", cwd=pfad).stdout.strip())
            if status is not fehlt and status:
                teile.fund(f"Praxis-Lauf: Projekt-Ordner {pfad} nicht sauber; {handgriff}")
    return True if gemergt else False if vollstaendig else fehlt


def _seiten_zweige_pruefen(naht, nr, haupt, handgriff, lesend, *, gemergt, repo, seite="Papier", teile,
                          frisch=None, namen=None):
    """Lokale und origin-Zweige jeder Seite; einen vorhandenen Fetch wiederverwenden."""
    if seite in teile.seiten:
        return teile.seiten[seite]
    fehlt = _PRAXIS_UNLESBAR
    git_kw = {"cwd": haupt} if haupt is not None else {}
    if frisch is None:
        frisch = True if lesend else teile.einmal(f"{seite}-fetch", lambda: naht.git("fetch", "origin", "main", **git_kw))
    if namen is None:
        namen = teile.einmal(f"{seite}-Zweige", lambda: naht.git(
            "branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)", **git_kw).stdout.split())
    remote = teile.lesen(f"{seite}-origin-Zweige", lambda: naht.git(
        "ls-remote", "--heads", "origin", f"ticket/{nr}-*", **git_kw).stdout.splitlines())
    bezuege = [(z, z) for z in sorted(set(namen))] if namen is not fehlt else []
    if remote is not fehlt:
        for zeile in remote:
            def remote_lesen():
                t = zeile.split()
                if (len(t) != 2 or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", t[0]) is None
                        or not t[1].startswith("refs/heads/ticket/")):
                    raise ValueError(f"ls-remote ({seite}) nicht lesbar: {zeile!r}")
                return t[0], t[1].removeprefix("refs/heads/")
            bezug = teile.lesen(f"{seite}-origin-Zweig", remote_lesen)
            if bezug is not fehlt:
                bezuege.append(bezug)
    if frisch is not fehlt:
        for bezug, name in bezuege:
            def zweig_pruefen():
                beleg = _praxis_vorfahre(naht, bezug, "origin/main", lesend=lesend, **git_kw)
                if beleg == 128:
                    return f"Praxis-Lauf: {seite}-Zweig {name} hat einen unbekannten Commit; {handgriff}"
                if beleg == 1:
                    return (f"Praxis-Lauf: {f'{seite}-Antrag gemergt, aber' if gemergt else f'kein gemergter {seite}-Antrag in {repo} und'} "
                            f"der {seite}-Zweig {name} traegt einen ungelandeten Commit; {handgriff}")
                return None
            teile.fund(teile.lesen(f"{seite}-Zweig {name}", zweig_pruefen))
    teile.seiten[seite] = frisch
    return frisch


def _papier_seite_pruefen(naht, nr, code, handgriff, lesend, *, papier_prs=None, leer=False, teile=None):
    """Papier-Seite einmal pruefen, Quellen und jeden Zweig einzeln absichern.

    Direkter Aufruf: None oder Fund-Zeile, bei Ausfall Ausnahme. Im gemeinsamen
    Praxis-Lauf werden Funde/Ausfaelle direkt in dessen `teile` gesammelt.
    """
    eigen = teile is None
    if eigen:
        teile = _PraxisTeile()
    elif "Papier-Seite" in teile.seiten:
        return None
    teile.seiten["Papier-Seite"] = True
    fehlt = _PRAXIS_UNLESBAR
    repo = teile.lesen("Import TICKET_REPO", lambda: _praxis_import("welle_merge").TICKET_REPO)
    projekte = teile.lesen("Import ticket_sitzung", lambda: (
        _praxis_import("ticket_sitzung").PAPIER_PROJEKT,
        _praxis_import("ticket_sitzung").WERKZEUG_PROJEKT))
    if repo is fehlt or projekte is fehlt:
        if eigen:
            raise ValueError("; ".join(teile.fehler))
        return None
    TICKET_REPO = repo
    PAPIER_PROJEKT, WERKZEUG_PROJEKT = projekte
    if papier_prs is None:
        papier_prs = teile.lesen("Papier-Antraege", lambda: _gemergte_ticket_prs(naht, nr, TICKET_REPO))
    gemergt = papier_prs is not fehlt and bool(papier_prs)
    frisch = fehlt
    haupt = teile.einmal("Papier-Grundkopie", lambda: Path(naht.grundkopie_pfad(PAPIER_PROJEKT)))
    if haupt is not fehlt:
        frisch = _seiten_zweige_pruefen(naht, nr, haupt, handgriff, lesend,
                    gemergt=gemergt, repo=TICKET_REPO, teile=teile)
    if (papier_prs is not fehlt and not gemergt) or leer:
        def papier_ordner():
            if gemergt:
                soll = Path(naht.papier_soll(nr))
                if soll.is_dir() and not (soll / ".git").exists():
                    return None
            ordnerlos = norm(code.cwd) == norm(naht.grundkopie_pfad(WERKZEUG_PROJEKT))
            return naht.papier_vorhanden(nr, None if ordnerlos else code.cwd)
        papier = teile.lesen("Papier-Ordner", papier_ordner)
        if papier is not fehlt and papier is not None:
            if leer and frisch is not fehlt:
                def kopf_pruefen():
                    zahl = naht.git("rev-list", "--count", "origin/main..HEAD", cwd=papier).stdout.strip()
                    if re.fullmatch(r"\d+", zahl) is None:
                        raise ValueError(f"rev-list (Papier) nicht lesbar: {zahl!r}")
                    if int(zahl) != 0:
                        if lesend:
                            raise PraxisFetchNoetig("Papier-HEAD vor lokalem origin/main, ohne Fetch nicht belegbar")
                        return f"Praxis-Lauf: Papier-Ordner {papier} traegt {zahl} Commit(s) vor origin/main; {handgriff}"
                    return None
                teile.fund(teile.lesen("Papier-HEAD", kopf_pruefen))
            status = teile.lesen("Papier-Status", lambda: naht.git(
                "status", "--porcelain", "--untracked-files=all", cwd=papier).stdout.strip())
            if status is not fehlt and status:
                teile.fund(f"Praxis-Lauf: {'Papier-Antrag gemergt' if gemergt else 'Papier-Seite leer'}, aber Papier-Ordner {papier} nicht sauber; {handgriff}")
    if eigen:
        if teile.funde:
            return teile.funde[0]
        if teile.fehler:
            raise ValueError("; ".join(teile.fehler))
    return None


_PRAXIS_UNLESBAR = object()
_PRAXIS_FEHLER = (ImportError, Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError, SystemExit)


def _praxis_import(name):
    """Nur Modul-Laden breit absichern; Pruef-Code behaelt seine Fehlerklassen."""
    try:
        return __import__(name, fromlist=["*"])
    except Exception as exc:
        raise ImportError(f"{name}: {exc}") from exc


class _PraxisTeile:
    """Ein Lauf aus abgesicherten Teilen; UNLESBAR ist weder leer noch ein Fund."""

    def __init__(self):
        self.funde = []
        self.hinweise = []
        self.ersetzt_halt = False
        self.keine_marke = None
        self.tor_entfallen = False
        self.fehler = []
        self.fetch_noetig = False
        self.nur_fetch_ausfaelle = True
        self.seiten = {}
        self.quellen = {}

    def einmal(self, name, fn):
        """Auch ein ausgefallener Quellen-Versuch wird nicht wiederholt."""
        if name not in self.quellen:
            self.quellen[name] = self.lesen(name, fn)
        if self.quellen[name] is _PRAXIS_UNLESBAR and not any(
                fehler.startswith(name + ":") for fehler in self.fehler):
            # Ein weicher Erstverbrauch nimmt dem spaeteren harten Verbraucher
            # nicht den Ausfall. Den Quellenversuch trotzdem nie wiederholen.
            self.fehler.append(f"{name}: bereits bei Hinweis-Lesung nicht lesbar")
            self.nur_fetch_ausfaelle = self.fetch_noetig = False
        return self.quellen[name]

    def lesen(self, name, fn):
        try:
            return fn()
        except _PRAXIS_FEHLER as exc:
            self.fehler.append(f"{name}: {exc}")
            self.nur_fetch_ausfaelle &= isinstance(exc, PraxisFetchNoetig)
            self.fetch_noetig = self.nur_fetch_ausfaelle and isinstance(exc, PraxisFetchNoetig)
            return _PRAXIS_UNLESBAR

    def fund(self, grund):
        if grund is not None and grund is not _PRAXIS_UNLESBAR:
            self.funde.append(grund)

    def hinweis_lesen(self, name, fn, handgriff):
        """Nur fuer E1-Meldungen hinzugefuegte Quellen duerfen nicht sperren."""
        try:
            return fn()
        except _PRAXIS_FEHLER as exc:
            lokal = " Marke lokal nicht pruefbar;" if isinstance(exc, PraxisFetchNoetig) else ""
            self.hinweis(f"Praxis-Lauf: Marken-Stand nicht lesbar ({name}: {exc});{lokal} {handgriff}")
            return _PRAXIS_UNLESBAR

    def hinweis(self, grund, *, ersetzt_halt=False):
        if grund is not None and grund is not _PRAXIS_UNLESBAR:
            self.ersetzt_halt |= ersetzt_halt
            zeile = "Hinweis: " + " ".join(grund.splitlines())
            if zeile not in self.hinweise:
                self.hinweise.append(zeile)

    def entfaellt(self, grund):
        self.tor_entfallen = True
        return self.urteil(grund)

    def urteil(self, grund):
        if not self.tor_entfallen or self.funde or self.fehler:
            self.hinweis(self.keine_marke)
            if self.tor_entfallen:
                grund = "Praxis-Lauf: Landungsbelege nicht vollstaendig"
        ausfall = "; ".join(self.fehler)
        if self.funde:
            text = self.funde[0] + (f"; zusaetzlicher Ausfall: {ausfall}" if ausfall else "")
        elif ausfall:
            text = f"Praxis-Lauf nicht belegbar: {ausfall}; {grund}"
        else:
            text = grund
            if self.hinweise:
                text = text.replace("gruen, ", "").replace("gruen ", "")
        if self.hinweise:
            text += "\n" + "\n".join(self.hinweise)
        return PraxisLage(not self.funde and not ausfall, text,
                          bool(ausfall) and not self.funde,
                          self.fetch_noetig and not self.funde,
                          list(self.hinweise),
                          self.tor_entfallen and not self.funde and not ausfall)


def _praxis_markenzeile(text):
    """Nur beim ausgefallenen praxis_lauf-Import: dessen erste Protokollzeile lesen.

    Keine Pruef-Kopie: das Urteil bleibt im gemeinsamen Lauf, nie frei bei Import-Ausfall.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    m = re.fullmatch(r"PRAXIS-LAUF (GRUEN|ROT|NICHT-PRUEFBAR) commit=([0-9a-f]{40}|[0-9a-f]{64}) "
                     r"datum=(\d{4}-\d{2}-\d{2}) art=(code|papier)", text.splitlines()[0])
    if m is None:
        return None
    status, commit, datum, art = m.groups()
    try:
        datetime.fromisoformat(datum)
    except ValueError:
        return None
    return {"gruen": status == "GRUEN", "commit": commit, "datum": datum, "art": art,
            "nicht_pruefbar": status == "NICHT-PRUEFBAR"}


@dataclass(frozen=True)
class PraxisLage:
    frei: bool
    grund: str
    ausfall: bool = False
    fetch_noetig: bool = False
    hinweise: list[str] = field(default_factory=list)
    tor_entfallen: bool = False

    @property
    def ohne_hinweise(self):
        """Nach vorgezogener Ausgabe die Hinweise nicht erneut ausgeben."""
        return "\n".join(z for z in self.grund.splitlines() if z not in self.hinweise)


def praxis_lage(naht, nr, *, lesend=False, ohne_ordner=False, verworfen=False, code=None, ohne_zweig=False,
                abnahme=True):
    """E3: ein Urteil aus unabhaengigen Teilen; Fund vor Ausfall vor Freigabe."""
    return _praxis_pruefung(naht, nr, lesend=lesend, ohne_ordner=ohne_ordner,
                           verworfen=verworfen, code=code, ohne_zweig=ohne_zweig, abnahme=abnahme)


def praxis_freigabe(naht, nr, *, lesend=False, ohne_ordner=False, verworfen=False, code=None, ohne_zweig=False,
                    abnahme=True):
    """Bestehender Zwei-Werte-Vertrag: Fund UND Ausfall geben nicht frei."""
    lage = praxis_lage(naht, nr, lesend=lesend, ohne_ordner=ohne_ordner,
                       verworfen=verworfen, code=code, ohne_zweig=ohne_zweig, abnahme=abnahme)
    return lage.frei, lage.grund


def _nur_seite(kommentare, art):
    """Fremde Seiten leeren statt ausfiltern: die Stelle bleibt die der ganzen Kommentarliste."""
    return [k if len(z := k["body"].splitlines()) > 1 and z[1].strip() == "Seite " + art else {"body": ""}
            for k in kommentare]


def _praxis_pruefung(naht, nr, *, lesend=False, ohne_ordner=False, verworfen=False, code=None, ohne_zweig=False,
                     abnahme=True):
    """#3236/#5826: eine Pruefung; Quellen und Teilpruefungen fallen einzeln aus.

    Reihenfolge und Meldungen des Normalwegs bleiben erhalten. Nur die genau
    abhaengigen Teile entfallen bei UNLESBAR. #4324, LEER und P-B'7m brauchen
    belegte leere Antrags-Listen, nicht bloss eine ausgefallene Abfrage.
    """
    teile = _PraxisTeile()
    fehlt = _PRAXIS_UNLESBAR
    handgriff = (f"im Ticket-Ordner: python scripts/praxis_lauf.py {nr}"
                 f" (bei Papier: im Ticket-Ordner: python scripts/praxis_lauf.py {nr} --art papier)")
    if ohne_ordner and code is not None:
        handgriff = f"Ticket-Ordner fehlt: zuerst python scripts/orca_ticket.py auf {nr}, dann " + handgriff

    markenstand_geprueft = False

    def markenstand_pruefen():
        nonlocal markenstand_geprueft
        if markenstand_geprueft:
            return
        markenstand_geprueft = True
        # Nur benoetigte Marken. E1-Zusatzlesungen melden Ausfaelle, waehrend
        # bereits vor E1 benoetigte Quellen im harten Ausfall-Vertrag bleiben.
        if not teile.tor_entfallen:
            git_kw = {"cwd": code.cwd} if code is not None else {}
            stand_ohne_pr = code is None and code_prs == []
            stand_leer = (leer is not None and not (nie and teile.seiten.get("Projekt") is False)
                          and _letzter_landestand(kommentare, nr) is None)
            pflicht = stand_ohne_pr or stand_leer
            # Ohne Landestand las LEER schon vor E1 die neueste Marke beider
            # Arten. Diese Pflichtlesung (auch Code) darf nicht weich werden.
            stand_marken = ([max(eigene, key=lambda m: m[:2])
                             for art in ("code", "papier")
                             if (eigene := [m for m in marken if m[2]["art"] == art])]
                            if stand_leer else relevante_marken)
            # Die Papier-Marke kann aus einem der beiden Steuer-Repos stammen.
            # Zusatzlese-Hinweise erst ausgeben, wenn auch dort kein Beleg liegt.
            zusatz = _PraxisTeile()
            frisch = True
            if stand_marken and not lesend:
                if "Code-fetch" in teile.quellen:
                    frisch = teile.quellen["Code-fetch"]
                elif pflicht or teile.ersetzt_halt or teile.fehler:
                    frisch = teile.einmal("Code-fetch", lambda: naht.git("fetch", "origin", "main", **git_kw))
                else:
                    frisch = zusatz.hinweis_lesen("Code-fetch", lambda: naht.git(
                        "fetch", "origin", "main", **git_kw), handgriff)
                    teile.quellen["Code-fetch"] = frisch
            for eintrag in stand_marken:
                art, commit = eintrag[2]["art"], eintrag[2]["commit"]
                meldungen = _PraxisTeile()
                def lesen():
                    return _praxis_vorfahre(naht, commit, "origin/main", lesend=lesend, **git_kw)
                beleg = (fehlt if frisch is fehlt else
                         teile.lesen(f"{art}-Marken-Stand", lesen) if pflicht else
                         meldungen.hinweis_lesen(f"{art}-Marken-Stand", lesen, handgriff))
                # Die alte Pflicht bleibt unabhaengig vom zweiten Beleg-Ort:
                # ein dort gueltiger Commit beseitigt nur den Marken-Hinweis.
                if pflicht and beleg in (1, 128):
                    teile.ersetzt_halt = True
                if art == "papier" and code is not None and beleg != 0:
                    def papier_beleg():
                        if "Papier-Grundkopie" not in teile.quellen:
                            ts = _praxis_import("ticket_sitzung")
                            teile.quellen["Papier-Grundkopie"] = Path(naht.grundkopie_pfad(ts.PAPIER_PROJEKT))
                        haupt = teile.quellen["Papier-Grundkopie"]
                        if haupt is fehlt:
                            raise ValueError("Papier-Grundkopie nicht lesbar")
                        if not lesend:
                            if "Papier-fetch" not in teile.quellen:
                                teile.quellen["Papier-fetch"] = meldungen.hinweis_lesen(
                                    "Papier-fetch", lambda: naht.git("fetch", "origin", "main", cwd=haupt), handgriff)
                            if teile.quellen["Papier-fetch"] is fehlt:
                                raise ValueError("Papier-fetch nicht lesbar")
                        return _praxis_vorfahre(naht, commit, "origin/main", lesend=lesend, cwd=haupt)
                    papier_belegt = meldungen.hinweis_lesen("Papier-Marken-Suche", papier_beleg, handgriff)
                    if papier_belegt == 0:
                        if pflicht and beleg in (1, 128):
                            # G4: Der Papier-Ort ersetzt den alten Marken-Halt,
                            # nicht dessen Meldung ueber den fehlenden Code-Beleg.
                            unbekannt = " (Commit unbekannt)" if beleg == 128 else ""
                            teile.hinweis(f"Praxis-Lauf: papier-Marken-Commit {commit[:12]} im Code-Repo "
                                          f"nicht auf origin/main belegt{unbekannt}; im Papier-Repo belegt; "
                                          f"{handgriff}", ersetzt_halt=True)
                        continue
                if frisch is fehlt:
                    teile.hinweise.extend(h for h in zusatz.hinweise if h not in teile.hinweise)
                teile.hinweise.extend(h for h in meldungen.hinweise if h not in teile.hinweise)
                if beleg in (1, 128):
                    stand = f"{art}-Marken-Stand" if beleg == 1 else f"{art}-Marken-Commit"
                    unbekannt = " (Commit unbekannt)" if beleg == 128 else ""
                    teile.hinweis(f"Praxis-Lauf: {stand} {commit[:12]} nicht auf origin/main belegt{unbekannt}; {handgriff}",
                                  ersetzt_halt=pflicht)

    def urteil(grund):
        markenstand_pruefen()
        # Eine Pflichtliste fuer jeden Rueckweg, nicht weitere Weg-Sonderfaelle.
        # Alt: Code und Papier liegen im selben Repo und teilen ihren Zweigbeleg.
        if not verworfen and not teile.tor_entfallen and (
                teile.ersetzt_halt or teile.fehler):
            _seiten_zweige_pruefen(
                naht, nr, code.cwd if code is not None else None, handgriff, lesend,
                gemergt=code_prs is not fehlt and bool(code_prs),
                repo=code.repo if code is not None else "origin", seite="Code", teile=teile)
            if code is None:
                teile.seiten["Papier-Seite"] = teile.seiten["Code"]
            else:
                _papier_seite_pruefen(naht, nr, code, handgriff, lesend,
                                     papier_prs=papier_prs, leer=code_prs == [], teile=teile)
            m = papier if papier is not None else neueste
            _projekt_seiten_pruefen(naht, nr, handgriff, lesend,
                                   m[2] if m else None, m[0] if m else None, teile=teile)
        # G1/f: Die alte LEER-Gruenmeldung nur mit vollstaendigem Marken-Beleg
        # erhalten. Bei Hinweisen bleibt der neutrale Landungsgrund unveraendert.
        if (leer is not None and grund == leer[1] and papier is not None
                and papier[2]["gruen"] and not teile.hinweise and not teile.fehler
                and grund.startswith("Praxis-Lauf: Code-Seite nachweislich leer")):
            grund = grund.replace("Praxis-Lauf: ", f"Praxis-Lauf: gruen {papier[2]['commit'][:12]}, ", 1)
        return teile.urteil(handgriff if teile.fehler else grund)

    def kommentare_lesen():
        k = json.loads(naht.gh("issue", "view", nr, "--json", "comments"))["comments"]
        if not isinstance(k, list):
            raise ValueError("Issue-Kommentare sind keine Liste")
        return k

    roh = teile.lesen("Kommentare", kommentare_lesen)
    praxis_modul = teile.lesen("Import marke_lesen", lambda: _praxis_import("praxis_lauf"))
    parser = _praxis_markenzeile if praxis_modul is fehlt else praxis_modul.marke_lesen
    kommentare, marken = [], []
    if roh is not fehlt:
        for k in roh:
            def eintrag():
                if not isinstance(k["body"], str):
                    raise ValueError("Issue-Kommentar ohne lesbaren Text")
                m = parser(k["body"])
                if m is not None or k["body"].startswith(f"LANDE-TELEMETRIE Ticket #{nr}:"):
                    _kommentar_zeit(k)
                return m
            m = teile.lesen("Kommentar", eintrag)
            if m is fehlt:
                continue
            index = len(kommentare)
            kommentare.append(k)
            if m is not None:
                marken.append((_kommentar_zeit(k), index, m, k["createdAt"]))
    vollstaendig = roh is not fehlt and len(kommentare) == len(roh)

    def abnahme_fund():
        from ticket_sitzung import WERKZEUG_PROJEKT
        modul, cwd = _praxis_import("abnahme_sicht"), Path(naht.grundkopie_pfad(WERKZEUG_PROJEKT))
        fetch_fehler = None
        if not lesend:
            try:
                naht.git("fetch", "origin", "main", cwd=cwd)
            except _PRAXIS_FEHLER as exc:  # erst lokal pruefen: ein belegter Fund sperrt auch so.
                fetch_fehler = exc
        # Unlesbare Kommentare: kommentare_lesen wirft erneut bzw. liefert die frische Antwort.
        fund = modul.pruefen(nr, lambda *a: naht.git(*a, cwd=cwd).stdout,
                             kommentare_lesen if roh is fehlt else lambda: roh)
        if fund is None and fetch_fehler:
            raise fetch_fehler
        return fund

    if abnahme:
        teile.fund(teile.lesen("Abnahme", abnahme_fund))
    landung = _letzte_landung(kommentare, nr)
    if landung is None and not vollstaendig:
        # Eine gelesene Landung ist ein positiver Beleg. Ihr Fehlen ist nur
        # bei vollstaendigen Kommentaren belegt, sonst koennte sie im Ausfall liegen.
        landung = fehlt
    # #6506: Ohne Code-Seite gilt `antrags_repo` der Naht (Alt-Ende aus ks-bau: das Ticket-Repo). Ohne Angabe
    # fragte die Namensabfrage am Code-Repo, und die Umleitung in `_AltEndeNaht.gh` griffe nicht mehr.
    code_prs = teile.lesen("Code-Antraege", lambda: _gemergte_ticket_prs(
        naht, nr, code.repo if code else getattr(naht, "antrags_repo", None)))
    papier_prs = fehlt
    if code is not None:
        TICKET_REPO = teile.lesen("Import TICKET_REPO", lambda: _praxis_import("welle_merge").TICKET_REPO)
        if TICKET_REPO is not fehlt:
            papier_prs = teile.lesen("Papier-Antraege", lambda: _gemergte_ticket_prs(naht, nr, TICKET_REPO))

    if (code is not None and code_prs == [] and (not ohne_ordner or landung is not None
            or (papier_prs is not fehlt and papier_prs))):
        handgriff = f"kein gemergter Code-Antrag in {code.repo}; {handgriff}"

    if not marken and vollstaendig:
        teile.keine_marke = f"Praxis-Lauf: keine Marke; {handgriff}"
        if code is None and ohne_ordner and code_prs == [] and not (verworfen and landung is None):
            return teile.entfaellt("Praxis-Tor entfaellt: kein Ticket-Ordner, kein gemergter Ticket-PR (#4324)")
        if (code is not None and ohne_ordner and ohne_zweig and landung is None
                and code_prs == [] and papier_prs == []):
            return teile.entfaellt(f"Praxis-Tor entfaellt: kein Ticket-Ordner, kein Zweig, keine Landung, "
                               f"kein gemergter Antrag in {code.repo} und {TICKET_REPO}; "
                               "auf keiner Seite etwas gelandet oder begonnen (#4324)")

    def marke_tor(eintrag, alle_seiten=False, nur_seite=False):
        m = eintrag[2]
        if m.get("nicht_pruefbar"):
            muster = fehlt if praxis_modul is fehlt else praxis_modul.MELDUNG_NICHT_PRUEFBAR
            konten = ""
            if muster is not fehlt:
                zeilen = kommentare[eintrag[1]]["body"].splitlines()
                konten = "".join(t.group(1) for t in map(muster.fullmatch, zeilen) if t)
            return (f"Praxis-Lauf nicht pruefbar (Kontingent) ({m['commit'][:12]}){konten} — Lauf wiederholen, sobald ein "
                    f"Pruefer-Kontingent frei ist; {handgriff}")
        if not m["gruen"]:
            return f"Praxis-Lauf: Marke rot ({m['commit'][:12]}); {handgriff}"
        gegen = landung
        if code is not None and not alle_seiten:
            quelle = kommentare
            if nur_seite:
                quelle = _nur_seite(kommentare, m["art"])
            gegen = _letzte_landung(quelle, nr, m["art"])
        if gegen is not fehlt and gegen is not None and eintrag[:2] <= gegen[:2]:
            return (f"Praxis-Lauf: Marke ({eintrag[3]}) aelter als letzte "
                    f"Landung ({gegen[2]}); {handgriff}")
        return None

    if verworfen and code is not None:
        # Verwerfen sichert ungelandete Seiten, statt sie als Praxis-Fund zu behandeln. Marken-Maengel
        # melden seit #5826 nur noch; hart bleiben unlesbare Quelle, Abnahme und Merge nicht auf origin/main.
        papier_marke = any(m[2]["art"] == "papier" for m in marken)
        if not lesend and (papier_marke or (papier_prs is not fehlt and papier_prs)):
            # Marken gelten gegen den Stand auf origin: nicht abrufbar = unlesbare Quelle (der Kern braeche ebenso ab).
            teile.einmal("Papier-fetch", lambda: naht.git("fetch", "origin", "main", cwd=Path(
                naht.grundkopie_pfad(_praxis_import("ticket_sitzung").PAPIER_PROJEKT))))
        # Jede gelandete Seite meldet ihre fehlende Marke unten selbst, ohne Landung fehlt nichts.
        teile.keine_marke = None
        if vollstaendig and not marken and landung is None and code_prs == [] and papier_prs == []:
            return teile.entfaellt("Praxis-Tor entfaellt: verworfen, auf keiner Seite etwas gelandet, keine Marke")
        for art, prs in (("papier", papier_prs), ("code", code_prs)):
            gelandet = _letzte_landung(_nur_seite(kommentare, art), nr)
            kandidaten = [m for m in marken if m[2]["art"] == art]
            if gelandet is None and (prs is fehlt or not prs):
                # Nichts gelandet: nur eine VORHANDENE rote oder nicht pruefbare Marke melden.
                if kandidaten:
                    teile.hinweis(marke_tor(max(kandidaten, key=lambda m: m[:2]), nur_seite=True))
                continue
            m = max(kandidaten, key=lambda m: m[:2], default=None)
            if m is not None:
                teile.hinweis(marke_tor(m, nur_seite=True), ersetzt_halt=True)
            elif vollstaendig:
                teile.hinweis(f"Praxis-Lauf: keine Marke art={art}; {handgriff}", ersetzt_halt=True)
            if prs is fehlt or not prs:
                continue
            # Der Merge-Beleg ist hart und haengt an keiner Marke; der Marken-Vergleich bleibt ein Hinweis.
            lesbar = _verwerfen_merge_beleg(naht, prs, art.capitalize(), handgriff, lesend, code, teile=teile)
            if m is None or not lesbar:
                continue
            if art == "papier":
                _papier_merge_marke(lesbar, m[2], m[0], handgriff, teile=teile)
            else:
                teile.lesen("Code-Merge in Marke", lambda: _praxis_merge_freigabe(
                    naht, nr, lesbar[-1:], m[2], handgriff, lesend, code, nur_marke=True, teile=teile))
        projekt_landungen = [k for k in kommentare if k["body"].startswith(f"LANDE-TELEMETRIE Ticket #{nr}:")
                             and not any(z.strip() in ("Seite papier", "Seite code") for z in k["body"].splitlines())]
        if projekt_landungen:
            if marken:
                teile.hinweis(marke_tor(max(marken, key=lambda m: m[:2]), alle_seiten=True), ersetzt_halt=True)
            elif vollstaendig:
                teile.hinweis(f"Praxis-Lauf: keine Marke fuer Projekt-Landung; {handgriff}", ersetzt_halt=True)
        return teile.urteil("Praxis-Tor: verworfen; gelandete Seiten geprueft, offene Seiten werden gesichert")

    neueste = max(marken, key=lambda m: m[:2]) if marken else None
    papier_marken = [m for m in marken if m[2]["art"] == "papier"]
    papier = max(papier_marken, key=lambda m: m[:2]) if papier_marken else None
    code_marken = [m for m in marken if m[2]["art"] == "code"]
    code_landung = _letzte_landung(
        [k for k in kommentare if not _LANDESTAND_LEER.search(k["body"])], nr, "code")
    papier_noetig = code is not None and (
        _letzte_landung(kommentare, nr, "papier") is not None
        or (papier_prs is not fehlt and bool(papier_prs)) or code_prs == [])
    code_noetig = code is not None and (
        (code_prs is not fehlt and bool(code_prs)) or code_landung is not None)
    relevante_marken = ([neueste] if code is None and neueste is not None else
                        ([max(code_marken, key=lambda m: m[:2])] if code_noetig and code_marken else [])
                        + ([papier] if papier_noetig and papier is not None else []))
    # Vor der Ausnahme #4324 zaehlt die vorhandene Marke, aber keine Git-Lesung.
    if code is not None and landung is None and code_prs == [] and papier_prs == []:
        relevante_marken = [neueste] if neueste is not None else []
    if code is not None and code_prs is fehlt and not relevante_marken and neueste is not None:
        relevante_marken = [neueste]
    # Status und Alter der insgesamt neuesten Marke gegen die letzte Landung
    # aller Seiten pruefen. Der fruehere Marken-Halt bleibt als Hinweis mit
    # Pflichtliste erhalten; daraus folgt keine neue Git-Stand-Lesung.
    if neueste is not None:
        teile.hinweis(marke_tor(neueste, alle_seiten=True), ersetzt_halt=True)
    for eintrag in relevante_marken:
        teile.hinweis(marke_tor(eintrag), ersetzt_halt=True)
    if not marken and vollstaendig:
        teile.ersetzt_halt = True
    if code is None and verworfen and code_prs == [] and landung is None:
        return teile.entfaellt("Praxis-Tor entfaellt: verworfen, kein Landungsbeleg, "
                           + ("weder Marke noch gemergter PR" if not marken
                              else "kein gemergter PR; Marke ohne Ticket-Landung"))
    if code is not None:
        if _letzte_landung(kommentare, nr, "papier") is not None or (papier_prs is not fehlt and papier_prs):
            if papier is None and vollstaendig:
                teile.hinweis(f"Praxis-Lauf: keine Marke art=papier fuer die Papier-Seite; {handgriff}", ersetzt_halt=True)
            elif papier is not None:
                teile.hinweis(marke_tor(papier), ersetzt_halt=True)
                if papier_prs is not fehlt:
                    _papier_merge_marke(papier_prs, papier[2], papier[0], handgriff, teile=teile)

    nie = code is not None and landung is None and code_prs == [] and papier_prs == []
    if nie and ohne_ordner and ohne_zweig and not teile.ersetzt_halt and not teile.fehler:
        return teile.entfaellt("Praxis-Tor entfaellt: kein Ticket-Ordner, kein Zweig; "
                           "auf keiner Seite etwas gelandet oder begonnen (#4324)")
    # Unbekannte Listen sind keine leeren Seiten; fehlende Marken verhindern
    # weder den LEER-Beweis noch die Projekt-Pruefung.
    leer_moeglich = (code is not None and (code_prs is fehlt or not code_prs)
                     and ((nie and marken and ohne_zweig) or not ohne_ordner or landung is not None
                          or (papier_prs is not fehlt and papier_prs)))
    leer = None
    if leer_moeglich:
        m = papier if papier is not None else neueste
        leer = _leer_fall(naht, nr, code, kommentare, landung, m[2] if m else None, handgriff,
                          lesend, m[0] if m else None, code_prs=code_prs, papier_prs=papier_prs,
                          papier_grund=marke_tor(m, alle_seiten=True) if m else None, teile=teile,
                          kommentare_vollstaendig=vollstaendig, nie_ordnerlos=nie and ohne_ordner and ohne_zweig)
    if code is not None:
        _papier_seite_pruefen(naht, nr, code, handgriff, lesend,
                             papier_prs=papier_prs, leer=code_prs == [], teile=teile)
    # Eine gelesene Code-Landung verlangt ihre eigene Marke auch dann, wenn
    # die Antrags-Liste ausfaellt. LEER-Telemetrie allein belegt keine Code-Landung.
    if code is not None and code_prs is fehlt and code_landung is not None:
        code_marken = [m for m in marken if m[2]["art"] == "code"]
        if code_marken:
            teile.hinweis(marke_tor(max(code_marken, key=lambda m: m[:2])), ersetzt_halt=True)
        elif vollstaendig:
            teile.hinweis(f"Praxis-Lauf: keine Marke art=code fuer die Code-Seite; {handgriff}", ersetzt_halt=True)
    ordnerlos_offen = (code is not None and ohne_ordner and landung is None
                       and code_prs == [] and papier_prs is fehlt)
    if leer is not None or (leer_moeglich and code_prs is fehlt) or ordnerlos_offen:
        return urteil(leer[1] if leer is not None and not teile.fehler else handgriff)

    if vollstaendig and code_prs is not fehlt and not code_prs and code is not None:
        teile.fund(f"Praxis-Lauf: kein gemergter Code-Antrag in {code.repo} und die Code-Seite ist "
                   f"nicht als leer belegt; {handgriff}")
    if code is not None:
        code_marken = [m for m in marken if m[2]["art"] == "code"]
        if not code_marken:
            if vollstaendig and not (landung is None and code_prs is fehlt):
                teile.hinweis(f"Praxis-Lauf: keine Marke art=code fuer die Code-Seite; {handgriff}", ersetzt_halt=True)
            neueste = None
        else:
            neueste = max(code_marken, key=lambda m: m[:2])
            teile.hinweis(marke_tor(neueste), ersetzt_halt=True)
    ergebnis = None
    if code is None and code_prs == []:
        markenstand_pruefen()
    if code_prs is not fehlt and (code is None or code_prs):
        if not code_prs:
            ergebnis = teile.lesen("Marken-Stand ohne PR", lambda: _ohne_pr_freigabe(
                naht, nr, neueste[2]["commit"] if neueste else None, handgriff,
                lesend=lesend, verworfen=verworfen, teile=teile))
        else:
            ergebnis = teile.lesen("Code-Merge in Marke", lambda: _praxis_merge_freigabe(
                naht, nr, code_prs, neueste[2] if neueste else None, handgriff, lesend, code,
                verworfen=verworfen, teile=teile))
        if ergebnis is not fehlt and not ergebnis[0]:
            teile.fund(ergebnis[1])
    return urteil(ergebnis[1] if ergebnis is not None and ergebnis is not fehlt and not teile.fehler else handgriff)


def _merge_commit(pr):
    """Commit-Id des Merges aus der gh-Antwort; fehlend oder ungueltig ist nicht lesbar."""
    if pr.get("mergeCommit") is None:
        raise ValueError("Merge-Commit fehlt")
    merge = pr["mergeCommit"]["oid"]
    if not isinstance(merge, str) or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", merge) is None:
        raise ValueError("Merge-Commit ist ungueltig")
    return merge


def _verwerfen_merge_beleg(naht, prs, seite, handgriff, lesend, code, *, teile):
    """Verwerfen: der Merge des juengsten gemergten Antrags liegt auf dem frisch geholten origin/main.

    `seite` ist "Papier" oder "Code". Merge nicht auf main ist ein Fund, Unlesbares ein Ausfall.
    Rueckgabe: die Antraege mit lesbarer Merge-Zeit (juengster zuletzt), leer ohne lesbare Merge-Angabe.
    """
    fehlt = _PRAXIS_UNLESBAR
    lesbare = []
    for pr in prs:
        zeit = teile.lesen(f"{seite}-Merge-Zeit", lambda: _merge_zeit(pr))
        if zeit is not fehlt:
            lesbare.append((zeit, pr))
    if not lesbare:
        return []
    antraege = [pr for _, pr in sorted(lesbare, key=lambda eintrag: eintrag[0])]
    merge = teile.lesen(f"{seite}-Merge-Angabe", lambda: _merge_commit(antraege[-1]))
    if merge is fehlt:
        return []
    cwd = teile.lesen(f"{seite}-Grundkopie", lambda: code.cwd if seite == "Code" else Path(
        naht.grundkopie_pfad(_praxis_import("ticket_sitzung").PAPIER_PROJEKT)))
    if cwd is fehlt or (not lesend and teile.einmal(
            f"{seite}-fetch", lambda: naht.git("fetch", "origin", "main", cwd=cwd)) is fehlt):
        return antraege

    def auf_main():
        beleg = _praxis_vorfahre(naht, merge, "origin/main", lesend=lesend, cwd=cwd)
        if beleg == 128:
            raise ValueError(f"Merge-Commit unbekannt ({merge[:12]})")
        return beleg

    if teile.lesen(f"{seite}-Merge auf main", auf_main) == 1:
        teile.fund(f"Praxis-Lauf: Merge {merge[:12]} nicht auf origin/main ({seite}); {handgriff}")
    return antraege


def _praxis_merge_freigabe(naht, nr, passend, marke, handgriff, lesend, code, *, verworfen=False,
                           nur_marke=False, teile):
    """Code-Merge und Landung unabhaengig von einer brauchbaren Marke.

    `nur_marke` (Verwerfen): nur der Marken-Vergleich; den Beleg auf main fuehrt `_verwerfen_merge_beleg()`.
    """
    lesbare = []
    for pr in passend:
        zeit = teile.lesen("Code-Merge-Zeit", lambda: _merge_zeit(pr))
        if zeit is not _PRAXIS_UNLESBAR:
            lesbare.append((zeit, pr))
    def merge_lesen():
        return _merge_commit(max(lesbare, key=lambda eintrag: eintrag[0])[1])

    merge = teile.lesen("Code-Merge in Marke", merge_lesen) if lesbare else _PRAXIS_UNLESBAR
    git_kw = {"cwd": code.cwd} if code is not None else {}
    frisch = True if lesend else teile.einmal("Code-fetch", lambda: naht.git("fetch", "origin", "main", **git_kw))
    if merge is _PRAXIS_UNLESBAR:
        return True, handgriff
    if marke is not None:
        beleg = teile.lesen("Code-Merge in Marke", lambda: _praxis_vorfahre(
            naht, merge, marke["commit"], lesend=lesend or frisch is _PRAXIS_UNLESBAR, **git_kw))
        if beleg == 128:
            # Die Vorfahrenfrage kann allein am Merge-Objekt scheitern.
            # Nur der eigene Objektbeleg rechtfertigt den Marken-Hinweis;
            # diese Zusatzlesung bleibt bei Ausfall weich (G3).
            objekt = teile.hinweis_lesen("Code-Marken-Objekt", lambda: naht.git(
                "cat-file", "-e", f"{marke['commit']}^{{commit}}", erlaubt=(0, 1, 128),
                **git_kw).returncode, handgriff)
            if objekt in (1, 128):
                teile.hinweis(f"Praxis-Lauf: Marken-Commit unbekannt ({marke['commit'][:12]}); {handgriff}", ersetzt_halt=True)
        elif beleg == 1:
            teile.hinweis(f"Praxis-Lauf: Marke aelter als Merge oder anderer Verlauf "
                          f"({marke['commit'][:12]} / {merge[:12]}); {handgriff}", ersetzt_halt=True)
        if beleg == 0 and not teile.hinweise and not teile.keine_marke and not teile.fehler:
            return True, f"Praxis-Lauf: gruen {marke['commit'][:12]}, Merge {merge[:12]} enthalten"
    if nur_marke:
        return True, handgriff
    landung = teile.lesen("Code-Merge auf main", lambda: _praxis_vorfahre(
        naht, merge, "origin/main", lesend=lesend or frisch is _PRAXIS_UNLESBAR, **git_kw))
    if frisch is not _PRAXIS_UNLESBAR:
        if landung == 128:
            teile.fund(f"Praxis-Lauf: Merge-Commit unbekannt ({merge[:12]}); {handgriff}")
        elif landung == 1:
            teile.fund(f"Praxis-Lauf: Merge {merge[:12]} nicht auf origin/main; {handgriff}")
    return True, "Praxis-Lauf: Landungsbelege geprueft"


def _praxis_ausfall_marken(kommentare, nr):
    """Nur die vollstaendige erste Zeile ist eine Ausfall-Marke, nie ein Textzitat."""
    muster = rf"<!-- ks-praxis-ausfall #{re.escape(str(nr))} ([0-9a-f]{{32}}) -->"
    marken = []
    for k in kommentare:
        if not isinstance(k, dict) or not isinstance(k.get("body"), str):
            raise ValueError("Issue-Kommentar ohne lesbaren Text")
        m = re.fullmatch(muster, k["body"].split("\n", 1)[0].rstrip("\r"))
        if m is not None:
            marken.append(m.group(1))
    return marken


def praxis_raeum_vorpruefung(naht, nr, *, lesend=False, code=None, ohne_ordner=False, verworfen=False,
                            frueher=None, klon_alt=False, hinweise_ausgegeben=None,
                            hinweise_sammeln=False):
    """Vor jeder Raeumwirkung am geschlossenen Ticket; kein Vermerk = Bestandsweg.

    Kosten: ein frisches gh issue view je Ticket ohne Vermerk (W13-D4).
    Mit Vermerk gibt erst eine freie Praxis-Pruefung das Raeumen frei."""
    try:
        marken = _praxis_ausfall_marken(_verworfen_kommentare(naht, nr), nr)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError, SystemExit) as exc:
        return f"Räumen ausgesetzt: Kommentare nicht lesbar ({exc})"
    if not marken:
        return None
    ohne_zweig = False
    if ohne_ordner:
        try:
            if klon_alt:
                weg, ohne_zweig = "alt", False
            elif frueher is not None:
                weg, ohne_zweig = frueher
            else:
                weg, ohne_zweig = _ordnerlos_weg_befund(naht, nr, vermerk_ersetzt_erkennung=verworfen)
            if weg == "ks-bau":
                code = code_seite(naht)
        except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError, SystemExit) as exc:
            return f"Räumen ausgesetzt: Ticket-Weg nicht belegbar ({exc})"
    lage = praxis_lage(naht, nr, lesend=lesend, code=code,
                       verworfen=verworfen, ohne_ordner=ohne_ordner or verworfen, ohne_zweig=ohne_zweig)
    neue_hinweise = [z for z in lage.hinweise
                     if hinweise_ausgegeben is None or z not in hinweise_ausgegeben]
    if neue_hinweise:
        if not hinweise_sammeln:
            print("\n".join(neue_hinweise), flush=True)
        if hinweise_ausgegeben is not None:
            hinweise_ausgegeben.update(neue_hinweise)
    if lage.frei:
        return None
    if lesend and lage.fetch_noetig:
        return _PRAXIS_FETCH_VORSCHAU + lage.ohne_hinweise
    return f"Räumen ausgesetzt: {_praxis_rueckweg(nr, ohne_ordner)} {lage.ohne_hinweise}"


def _praxis_rueckweg(nr, ohne_ordner):
    """Ausfall braucht nur Wiederholung; eine neue Marke erst bei echtem Bedarf."""
    neuer_ordner = (f"zuerst gh issue reopen {nr}; bei vorhandenem lokalem Zweig vorher "
                    f"python scripts/orca_ticket.py ruhen --ticket {nr} --hans-wort <WORT>, "
                    f"dann python scripts/orca_ticket.py auf {nr}; " if ohne_ordner else "")
    return (f"Bei reinem Ausfall zuerst nur ende erneut aufrufen "
            f"(python scripts/orca_ticket.py ende --ticket {nr}, mit den bisherigen Freigaben). "
            f"Nur wenn wirklich eine neue Marke noetig ist: {neuer_ordner}"
            f"im Ticket-Ordner: python scripts/praxis_lauf.py {nr} (Papier: --art papier), "
            "danach ende erneut. Erst eine freie Praxis-Prüfung gibt das Räumen frei.")


def _praxis_ausfall_ablegen(naht, nr, grund, *, ohne_ordner=False):
    """Erst schreiben, dann eigene Kennung frisch belegen; Wiederholung ohne Doppelkommentar."""
    import absender_vormerkung
    try:
        kommentare = _verworfen_kommentare(naht, nr)
        for kommentar in kommentare:
            if (_praxis_ausfall_marken([kommentar], nr)
                    and f"\nPraxis-Prüfung ausgefallen: {grund}\nDas Ticket wird geschlossen,"
                    in kommentar["body"]):
                return  # gleicher Grund und Kennung gerade frisch gegengelesen
        kennung = uuid.uuid4().hex
        text = (f"<!-- ks-praxis-ausfall #{nr} {kennung} -->\n"
                f"{_praxis_rueckweg(nr, ohne_ordner)}\n"
                f"Praxis-Prüfung ausgefallen: {grund}\n"
                "Das Ticket wird geschlossen, aber nichts wird geräumt.")
        naht.gh("issue", "comment", nr, "--body", absender_vormerkung.mit_sitzungsmarke(text))
        if kennung not in _praxis_ausfall_marken(_verworfen_kommentare(naht, nr), nr):
            raise Abbruch("eigene Kennung beim Gegenlesen nicht gefunden")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError, SystemExit) as exc:
        raise Abbruch(f"Praxis-Ausfall-Vermerk nicht belegt ({exc}); nichts geschlossen, nichts geraeumt") from exc


def praxis_code_seite(naht, befund):
    """Praxis liest Rest-/Verknuepfungs-Urteile im intakten Klon, auch lesend."""
    ziel = befund.ziel
    if ziel.repo is None:
        return None
    ordner = ziel.repo if befund.urteil in (REST_URTEIL, VERKNUEPFUNG_URTEIL) else ziel.pfad
    seite = code_seite(naht, ordner)
    return CodeSeite(seite.repo, seite.cwd,
                     ticket_ordner=befund.urteil not in (REST_URTEIL, VERKNUEPFUNG_URTEIL))


def praxis_vorschau(naht, nr, zustand, *, code=None):
    """Rein lesende Aussage fuer lokalen und fernen ende --pruefen-Weg."""
    if zustand == "CLOSED":
        return praxis_raeum_vorpruefung(naht, nr, lesend=True, code=code) or ""
    lage = praxis_lage(naht, nr, lesend=True, code=code)
    if lage.fetch_noetig:
        return _PRAXIS_FETCH_VORSCHAU + lage.grund
    if lage.ausfall:
        return f"Schließen ginge mit Vermerk, Räumen wäre ausgesetzt: {lage.grund}"
    return lage.grund


@contextmanager
def ende_kommentare(naht, nr):
    """Nur Kommentare dieses Abschluss-Tickets markieren, auch ueber gebunden()."""
    from absender_vormerkung import mit_endemarke
    if isinstance(naht, _AltEndeNaht):
        naht = naht._naht
    gh = naht.gh

    def markiert(*args, **kwargs):
        if (len(args) >= 3 and args[0] == "issue"
                and args[1] in ("comment", "close", "reopen") and str(args[2]) == str(nr)):
            neu = list(args)
            i = 3
            while i < len(args) - 1:
                if args[i] in ("--body", "--comment"):
                    neu[i + 1] = mit_endemarke(args[i + 1], nr)
                    i += 2
                else:
                    i += 1
            args = tuple(neu)
        return gh(*args, **kwargs)

    with patch.object(naht, "gh", markiert), patch.object(naht, "_ende_ticket", str(nr), create=True):
        yield


def beenden(naht, b, wort, *, sammel=False, handgriffe=None, hinweise_ausgegeben=None):
    """Ein Abschluss, auch bei erneutem Eintritt nach der Rest-Wiederherstellung."""
    if hinweise_ausgegeben is None:
        hinweise_ausgegeben = set()
    vorher = set(hinweise_ausgegeben)
    with ende_kommentare(naht, b.ziel.nr):
        try:
            ergebnis = _beenden_mit_ruecknahme(naht, b, wort, sammel=sammel, handgriffe=handgriffe,
                                             hinweise_ausgegeben=hinweise_ausgegeben)
        except Abbruch as exc:
            if sammel and hinweise_ausgegeben - vorher:
                zusatz = "\n" + "\n".join(sorted(hinweise_ausgegeben - vorher))
                exc.args = (str(exc) + zusatz, *exc.args[1:])
                if isinstance(exc, KindArbeitet):
                    exc.kern += zusatz
            raise
    if sammel and hinweise_ausgegeben - vorher:
        ergebnis += "\n" + "\n".join(sorted(hinweise_ausgegeben - vorher))
    return ergebnis


def _beenden_mit_ruecknahme(naht, b, wort, *, hinweise_ausgegeben, sammel=False, handgriffe=None):
    """Der V6-Abschluss gehoert auch bei fruehen Fehlern zum selben Lauf.

    Nur vor der ersten Raeumanforderung darf ein V6-Abschluss zurueckgenommen
    werden. Danach bleibt das Ticket fuer die Fortsetzung geschlossen.
    """
    raeumwirkungen = []
    try:
        return _beenden(naht, b, wort, raeumwirkungen=raeumwirkungen, sammel=sammel,
                        handgriffe=handgriffe, hinweise_ausgegeben=hinweise_ausgegeben)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        if raeumwirkungen or (not b.sicherung and not b.geschlossen_hier):
            raise
        text = str(exc).replace("nichts geaendert", "Zweige gesichert; Raeumen abgebrochen")
        if b.geschlossen_hier:
            hinweis = _wieder_oeffnen(naht, b.ziel.nr, "ende --verworfen abgebrochen: " + text)
            if hinweis:
                text += "; in diesem Lauf geschlossen; Wiederoeffnen gescheitert" + hinweis
            else:
                text = text.replace("Ticket zu", "Ticket wieder offen")
                text += "; Ticket in diesem Lauf geschlossen und wieder geoeffnet"
        if isinstance(exc, KindArbeitet):
            raise KindArbeitet(text) from exc
        raise Abbruch(text) from exc


def _beenden(naht, b, wort, *, raeumwirkungen, hinweise_ausgegeben, sammel=False, handgriffe=None):
    """Ab Schritt 4: jeder Fehler nennt den zuletzt belegten Zwischenstand.

    E7.12f: Lesen 1 vor jeder Wirkung, Lesen 2 vor der ersten Raeum-Wirkung, Lesen 3 unmittelbar
    vor `orca worktree rm`. Ein `KindArbeitet` (arbeitet wieder) wird vor dem pauschalen `except`
    durchgereicht (Vorgabe (a)); das Wiederoeffnen steht an der Entstehungsstelle (Vorgabe (c)).

    GL-39 N6 (#4343): Urteil `VERKNUEPFUNG_URTEIL` (Rest-Ordner ohne `.git`-Datei, Registrierung steht): nach Lesen 1
    und nur bei Freigabe durch `loeschfreigabe` schreibt `verknuepfung_herstellen` gezielt nur `<ordner>/.git`
    (exklusiv, ohne `git worktree repair`/`prune`), prueft frisch nach (bei Fehler Rueckbau der eigenen Datei, Abbruch)
    und geht danach den unveraenderten Rest-Weg (`pruefen` frisch, dann `REST_URTEIL`/`raeumbar`).

    GL-39 (#4343): Urteil `REST_URTEIL` (halb geleerter, noch registrierter Ordner eines gelandeten, geschlossenen
    Tickets) wird nach Lesen 1 und nur bei Freigabe durch `loeschfreigabe` wiederhergestellt (einzige Stelle):
    unmittelbar vorher frische Status-Lesung und volle Rest-Pruefung (`rest_frisch_lesen`), dann `git restore`
    nur der frisch gelesenen ` D`-Pfade (`rest_wiederherstellen`, nie pauschal `.`); danach der bestehende Weg. Scheitert `rm` und der
    Ordner steht noch (Exit 0 oder `OrcaAusfall`), nennt die Meldung lesend die Halter (`halter_nach_fehler`).
    """
    nr, pfad = b.ziel.nr, b.ziel.pfad
    if sammel and b.zustand != "CLOSED":
        return offen_uebersprungen(nr)
    # Bereits CLOSED: ohne Weitergabeziel bleibt die neue semi-Zeile fuer Hans offen.
    # Das bisherige Nachzug-/Sammel-Raeumen wird dadurch nicht gesperrt (Router Runde 5).
    semi_wartet = (b.zustand == "CLOSED" and b.stellung == "semi"
                   and not ((handgriffe or {}).get("protokolle") or "").startswith("weiter:"))
    # Rest-/Verknuepfungs-Urteile entstehen auch mit ziel.repo (pruefen()).
    # Deren eigener Schutz bleibt; die Praxis-Git-Lesung braucht den intakten Klon.
    code = praxis_code_seite(naht, b)
    praxis = None
    sperre = None
    if b.zustand == "CLOSED":
        sperre = praxis_raeum_vorpruefung(naht, nr, code=code, verworfen=bool(b.sicherung),
                                         hinweise_ausgegeben=hinweise_ausgegeben,
                                         hinweise_sammeln=sammel)
        if sperre and b.geschlossen_hier:
            # Verwerfen muss vor jeder Raeumwirkung ueber beenden() zurueckrollen.
            raise Abbruch(f"#{nr}: Ticket zu, {sperre}")
    elif b.zustand != "CLOSED":
        praxis = praxis_lage(naht, nr, code=code)
        neue_hinweise = [z for z in praxis.hinweise if z not in hinweise_ausgegeben]
        if neue_hinweise:
            print("\n".join(neue_hinweise), flush=True)
            hinweise_ausgegeben.update(neue_hinweise)
        if not praxis.frei and not praxis.ausfall:
            raise Abbruch(f"{praxis.ohne_hinweise}; nichts geschlossen, nichts geraeumt")
    unbekannt = any(not bekannt for _, _, bekannt in b.ignoriert)
    loeschen = (not sperre and not (praxis is not None and praxis.ausfall)
                and loeschfreigabe(b.stellung, b.ignoriert, wort, sammel, b.zustand)
                and all(loeschfreigabe(b.stellung, w.ignoriert, wort, sammel, b.zustand)
                        for w in b.werkstuecke))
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
    werk_beleg = {norm(w.ziel.pfad): werkstueck_lokal_belegt(naht, w, daten)
                  for w in b.werkstuecke}
    if loeschen and daten["hostScope"]["omittedHostIds"]:
        fehlend = [str(w.ziel.pfad) for w in b.werkstuecke if not werk_beleg[norm(w.ziel.pfad)]]
        if fehlend:
            raise Abbruch("Orca-Liste unvollstaendig; Werkstueck " + ", ".join(fehlend)
                          + " nicht nachweislich lokal; nichts geaendert")
    pruef_ordner = [pfad, *(w.ziel.pfad for w in b.werkstuecke)]
    # M1 (#4614): die schon begruendeten lokalen Belege je Ordner gehen an alle Lesungen
    # (Lesen 1/2/3) durch; ausgelassene Fremdhosts werden damit nur mit Beleg uebergangen.
    belege = {norm(pfad): beleg_steuer}
    for w in b.werkstuecke:
        belege.setdefault(norm(w.ziel.pfad), werk_beleg[norm(w.ziel.pfad)])
    # Lesen 1 vor jeder Wirkung (auch vor der Protokoll-Zeile und vor `gh issue close`): vor
    # Lesen 1 liegt keine Wirkung, deshalb stimmt hier "nichts geschlossen, nichts geraeumt".
    sitzung, lese_grund = _stand_im_ordner(naht, pruef_ordner, belege=belege)
    if lese_grund is not None:
        raise Abbruch(f"Orca-Zustand nicht bestimmbar ({lese_grund}); nichts geschlossen, nichts geraeumt")
    if sitzung is not None:
        text = (f"Kind arbeitet wieder (Sitzung {sitzung.get('orcaSessionId')}, "
                f"Zustand {sitzung.get('state')}); nichts geschlossen, nichts geräumt")
        if not sammel:
            text += "; erst fertig werden lassen, dann `ende` erneut"
        raise KindArbeitet(text)
    if sperre:
        # Nur ausdrueckliche Entscheide wirken nach Lesen 1; ohne sie keine neue
        # Protokoll-Zeile, damit wiederholte ausgesetzte Laeufe keine Kommentare haeufen.
        if handgriffe is not None:
            plan = handgriffe_vorab(naht, nr, handgriffe, None if semi_wartet else b.stellung,
                                    protokolle_aussetzen=semi_wartet)
            if not semi_wartet and b.stellung in ("semi", "aus"):
                naht.protokoll(nr, b.stellung, b.herkunft)
            handgriffe_wirken(naht, nr, plan, erzwingen=not semi_wartet and b.stellung in ("semi", "aus"))
        return "; ".join(filter(None, (f"#{nr}: Ticket zu, {sperre}", abschluss_nachziehen(naht, nr))))
    handgriff_plan = (handgriffe_vorab(naht, nr, handgriffe, b.stellung)
                     if not semi_wartet and ((b.zustand != "CLOSED" and not sammel)
                                             or b.stellung in ("semi", "aus"))
                     else None)
    if praxis is not None and praxis.ausfall:
        _praxis_ausfall_ablegen(naht, nr, praxis.grund)
    if b.urteil == VERKNUEPFUNG_URTEIL and not (praxis is not None and praxis.ausfall):
        # GL-39 N6: einzige Stelle, die `<ordner>/.git` schreibt. Nur wenn die folgende Loeschung freigegeben waere
        # (dieselbe `loeschfreigabe`, keine neue Freigabe); das Schreiben ist rueckholbar und loescht nichts.
        if not loeschen:
            return ergebnis(nr, "zu", "noch da", "noch da", "noch da", len(b.ignoriert),
                            "Verknüpfung fehlt; Herstellung und Löschung erst mit Hans' Wort bzw. Scharf-Gate; "
                            "nichts geändert" + (f" · {b.rest_zusatz}" if b.rest_zusatz else ""))
        try:
            verknuepfung_herstellen(naht, b.ziel, b.verknuepfung)
        except Abbruch as exc:
            raise Abbruch(ergebnis(nr, "zu", "noch da", "noch da", "noch da", len(b.ignoriert), str(exc))) from exc
        # Frisch lesen (auch das Ziel: Git darf die Registrierung nicht mehr als prunable fuehren), dann der
        # bestehende Weg unveraendert (Rest-Erkennung, restore, rm, Nachpruefung).
        frisch = [z for z in worktrees(naht, nr=str(nr)) if norm(z.pfad) == norm(pfad)]
        if len(frisch) != 1 or frisch[0].prunable:
            raise Abbruch(ergebnis(nr, "zu", "noch da", "noch da", "noch da", len(b.ignoriert),
                                   "Verknüpfung hergestellt, Registrierung gilt aber weiter als prunable; "
                                   "nichts wiederhergestellt, nichts geloescht"))
        nach = pruefen(naht, frisch[0], wort, False, sammel=sammel)
        if nach.urteil not in ("raeumbar", UNBEKANNT_BLEIBT, REST_URTEIL):
            raise Abbruch(ergebnis(nr, "zu", "noch da", "noch da", "noch da", len(b.ignoriert),
                                   f"Verknüpfung hergestellt, danach: {urteil_text(nach)}; nichts geloescht"))
        fertig = beenden(naht, nach, wort, sammel=sammel, handgriffe=handgriffe,
                          hinweise_ausgegeben=hinweise_ausgegeben)
        if b.rest_zusatz and isinstance(fertig, str):
            fertig += f" · {b.rest_zusatz}"
        return fertig
    if b.urteil == REST_URTEIL and not (praxis is not None and praxis.ausfall):
        # GL-39 N2: einzige Stelle fuer `git restore`. Nur wenn die folgende Loeschung freigegeben waere
        # (dieselbe `loeschfreigabe`, keine neue Freigabe); die Wiederherstellung loescht nichts.
        if not loeschen:
            return ergebnis(nr, "zu", "noch da", "noch da", "noch da", len(b.ignoriert),
                            "Rest-Zustand erkannt; Wiederherstellung und Loeschung erst mit Hans' Wort bzw. "
                            "Scharf-Gate; nichts geaendert" + (f" · {b.rest_zusatz}" if b.rest_zusatz else ""))
        # E3: unmittelbar vor der Wirkung frisch lesen und die volle Rest-Bedingung neu pruefen; nur die frisch
        # gelesenen ` D`-Pfade werden wiederhergestellt, nie pauschal `.`.
        frisch, abweichung = rest_frisch_lesen(naht, b.ziel)
        if frisch is None:
            raise Abbruch(ergebnis(nr, "zu", "noch da", "noch da", "noch da", len(b.ignoriert),
                                   f"ungesichert: Rest-Zustand nicht mehr belegt ({abweichung}); "
                                   "nichts wiederhergestellt, nichts geloescht"))
        try:
            rest_wiederherstellen(naht, b.ziel, frisch)
        except (Abbruch, OSError) as exc:
            raise Abbruch(ergebnis(nr, "zu", "noch da", "noch da", "noch da", len(b.ignoriert),
                                   f"Rest-Zustand: Wiederherstellung (git restore) fehlgeschlagen ({exc}); "
                                   "nichts geloescht")) from exc
        nach = pruefen(naht, b.ziel, wort, False, sammel=sammel)
        if nach.urteil not in ("raeumbar", UNBEKANNT_BLEIBT):
            raise Abbruch(ergebnis(nr, "zu", "noch da", "noch da", "noch da", len(b.ignoriert),
                                   f"Rest-Zustand nach Wiederherstellung: {urteil_text(nach)}; nichts geloescht"))
        fertig = beenden(naht, nach, wort, sammel=sammel, handgriffe=handgriffe,
                          hinweise_ausgegeben=hinweise_ausgegeben)
        if b.rest_zusatz and isinstance(fertig, str):
            fertig += f" · {b.rest_zusatz}"
        return fertig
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
    geschlossen_hier = b.geschlossen_hier
    rm_angefordert = False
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
        if geschlossen_hier and not b.geschlossen_hier:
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
        if semi_wartet:
            print(f"semi-Zeile an #{nr} wartet auf Abhaken")
        else:
            handgriffe_wirken(naht, nr, handgriff_plan, erzwingen=b.stellung in ("semi", "aus"))
        if zustand != "zu":
            beleg = wort if wort else f"Halte-Tafel abschluss={b.stellung} ({b.herkunft})"
            zustand = "unklar (Schliessen angefordert)"
            if praxis is not None and praxis.hinweise:
                beleg += "\n" + "\n".join(praxis.hinweise)
            naht.gh("issue", "close", nr, "--comment", beleg)
            zustand = "zu"
            geschlossen_hier = True
        if praxis is not None and praxis.ausfall:
            return "; ".join(filter(None, (f"#{nr}: Ticket zu, Räumen ausgesetzt: {praxis.ohne_hinweise}",
                                           abschluss_nachziehen(naht, nr))))
        grund = ""
        if loeschen:
            # Lesen 2 unmittelbar vor der ersten Raeum-Wirkung (Steuer- und Werkstueck-Ordner).
            # Ohne Werkstuecke ist die erste Raeum-Wirkung `worktree rm`; dann faellt Lesen 2 mit
            # Lesen 3 zu einer Lesung zusammen (Plan: 2 Abfragen je Ordner ohne Werkstueck).
            if b.werkstuecke:
                sitzung, lese_grund = _stand_im_ordner(naht, pruef_ordner, belege=belege)
                if sitzung is not None or lese_grund is not None:
                    spaeterer_stopp(sitzung, lese_grund)
                for w in b.werkstuecke:
                    raeumwirkungen.append(w.ziel.pfad)
                    w.steuer_id = eintrag["id"] if eintrag else None
                    werkstueck_raeumen(naht, w, werk_beleg[norm(w.ziel.pfad)])
                    geraeumt.append(str(w.ziel.pfad))
            # Lesen 3 unmittelbar vor `orca worktree rm` (Steuer-Ordner; Werkstuecke sind geraeumt).
            sitzung, lese_grund = _stand_im_ordner(naht, [pfad], belege=belege)
            if sitzung is not None or lese_grund is not None:
                spaeterer_stopp(sitzung, lese_grund)
            if b.sicherung:
                ordner_sauber_pruefen(naht, b.ziel, b.sicherung_sha)
            _einordnung_protokoll_sichern(pfad, nr, "code" if b.ziel.repo is not None else "steuer")
            ordner, zweig, orca = "unklar (Loeschung angefordert)", "unklar", "unklar"
            rm_angefordert = True
            rm_args = ("worktree", "rm", "--worktree", "id:" + eintrag["id"])
            if not b.sicherung:
                rm_args += ("--delete-branch",)
            raeumwirkungen.append(pfad)
            naht.orca(*rm_args)
            ordner = "noch da" if os.path.isdir(pfad) else "weg"
            zweig_ergebnis = naht.git("branch", "--list", b.ziel.zweig, **steuer_cwd(b.ziel))
            warn = lesung_vollstaendig(zweig_ergebnis, f"branch --list {b.ziel.zweig}")
            if warn:
                raise Abbruch(f"Zweig-Lesung unvollständig: {warn}; nichts als geraeumt belegt")
            zweig = "noch da" if zweig_ergebnis.stdout.strip() else "weg"
            rest = eintrag_finden(orca_eintraege(
                naht, "Orca-Liste unvollstaendig; Raeum-Ergebnis nicht belegbar",
                lokaler_pfad=pfad, beleg=beleg_steuer), pfad)
            orca = "noch da" if rest else "weg"
            if ordner == "weg" and b.sicherung:
                zweige_raeumen(naht, nr, b.zweige)
                zweig = "weg"
            elif ordner == "weg" and zweig == "noch da":
                restzweig_entfernen(naht, b.ziel.zweig, **steuer_cwd(b.ziel))
                zweig = "weg"
            if (ordner, zweig, orca) != ("weg", "weg", "weg"):
                # Ordner noch da: den Halter nennt der `except`-Zweig unten (GL-39 N1, beide Fehlerwege).
                raise Abbruch("Loeschung nicht vollstaendig belegt (rm Exit 0, Ordner noch da)" if ordner == "noch da"
                              else "Loeschung nicht vollstaendig belegt; M1/M2/M3 pruefen, erneut ende aufrufen")
            if b.werkstuecke:
                teile = ["Werkstuecke weg (Pfad, Zweig, Orca-Eintrag): " + ", ".join(
                    str(w.ziel.pfad) for w in b.werkstuecke)]
                if any(w.rest and not w.ordner_weg for w in b.werkstuecke):
                    teile.append("Rest ohne Git-Verknüpfung geräumt")
                teile.extend(w.hinweis for w in b.werkstuecke if w.hinweis)
                grund = "; ".join(teile)
        else:
            if unbekannt:
                grund = "Unbekannte ignorierte Dateien; Liste an Hans, Loeschen erst mit --hans-wort"
            elif b.stellung != "aus" and zu_ohne_wort(b.zustand, wort):
                warte = KERN_WARTET if not kern_raeum_orte_eingebaut() else LISTE_BLOCKT
                grund = f"{warte}; Loeschen erst danach oder mit --hans-wort"
            else:
                grund = "semi: Loeschen braucht --hans-wort; Hans muss abhaken"
            kommentar = f"Ticket zu, Ordner noch da. {grund}\n{liste(b)}{werk_liste}"
            import absender_vormerkung
            naht.gh("issue", "comment", nr, "--body", absender_vormerkung.mit_sitzungsmarke(kommentar))
            print(kommentar, file=sys.stderr)
    except KindArbeitet as exc:
        # Vorgabe (a): den Untertyp durch den pauschalen Fang tragen, den ehrlichen Stand anhaengen.
        raise KindArbeitet(ergebnis(nr, zustand, ordner, zweig, orca, len(b.ignoriert), str(exc)),
                           kern=exc.kern) from exc
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        text = str(exc)
        if rm_angefordert and os.path.isdir(pfad):
            # GL-39 N1: `rm` ist gescheitert (Exit 0 mit Ordner noch da ODER Exit!=0 als OrcaAusfall, dann ist die
            # "noch da"-Pruefung uebersprungen) und der Ordner steht noch: nur lesend, wer ihn haelt.
            text += " · " + halter_nach_fehler(naht, nr, pfad, text)
        elif rm_angefordert and not os.path.lexists(pfad) and isinstance(naht, _AltEndeNaht):
            # #6466: nach Ordner-Verlust keinen neuen Raeum-Entscheid treffen;
            # nur einen belegten Rest im richtigen Repo als ausfuehrbaren Handgriff nennen.
            from ticket_sitzung import PAPIER_PROJEKT
            try:
                haupt = Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
                rest = naht.git("branch", "--list", b.ziel.zweig, cwd=haupt)
                if rest.returncode == 0 and not lesung_vollstaendig(rest) and rest.stdout.strip():
                    text += " · Rest-Befehl: " + subprocess.list2cmdline(
                        ["git", "-C", str(haupt), "branch", "-d", b.ziel.zweig])
            except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit, subprocess.SubprocessError):
                pass  # Fehler-Nachlese an der Git-Grenze darf den urspruenglichen Abbruch nicht ersetzen.
        raise Abbruch(ergebnis(nr, zustand, ordner, zweig, orca, len(b.ignoriert), text)) from exc
    grund = "; ".join(filter(None, (grund, "Papier: schon weg" if b.papier_schon_weg else "",
                                   abschluss_nachziehen(naht, nr))))
    return ergebnis(nr, zustand, ordner, zweig, orca, len(b.ignoriert), grund)


def nachzug_ohne_worktree(naht, nr, wort, lesend, verworfen=False, handgriffe=None):
    """Lokaler Einstieg; CLOSED behaelt seine Abschluss-Nachzug-Semantik."""
    return ohne_ordner_beenden(naht, nr, wort, lesend, verworfen=verworfen, handgriffe=handgriffe)


def _ordnerlose_zweige_pruefen(naht, nr, zweige, klon_zweige, klon, klon_alt, zustand, weg, *, ausfall,
                               papier_alt=False, lesend=False):
    """Harte Zweig-Funde vor Schliessen, auch bei ausgefallener Praxis-Quelle.

    Nur an der Git-Grenze darf bei Ausfall lokal ohne Fetch verglichen werden.
    Jede verbleibende Leseluecke geht in den Vermerk; sie gibt niemals Raeumen frei.
    #6049: `papier_alt` belegt auch fuer Alt-Tickets aus ks-bau die Papier-Zweige auf origin;
    `lesend` (mit `ausfall=True`) vergleicht ohne Fetch und liefert jede Luecke als Text, nie als Fund.
    """
    fehler = []

    def lesen(text, *args, **kw):
        try:
            ergebnis = naht.git(*args, **kw)
            # Fetch, Vorfahrenfrage und Remote-Liste werten wie vor W13-D4
            # den Exit-Code aus; harmlose stderr-Warnungen sperren sie nicht.
            warn = (None if args[0] in ("fetch", "merge-base", "ls-remote")
                    else lesung_vollstaendig(ergebnis, text))
            if warn:
                raise Abbruch(warn)
            if ergebnis.returncode not in kw.get("erlaubt", (0,)):
                raise Abbruch(f"{text}: Exit {ergebnis.returncode}")
            return ergebnis
        except (Abbruch, OSError) as exc:
            if not ausfall:
                raise
            fehler.append(f"{text}: {exc}")
            return None

    def vergleichen(ref, text, cwd, frisch):
        ergebnis = lesen(text, "merge-base", "--is-ancestor", ref, "origin/main", erlaubt=(0, 1), **cwd)
        if ergebnis is not None and ergebnis.returncode == 1:
            if not frisch:
                fehler.append(f"Zweig {text}: ohne erfolgreichen Fetch nicht in origin/main belegbar")
                return
            raise Abbruch(f"Zweig {text} ungelandet; nichts geschlossen oder geraeumt")

    for namen, cwd, zusatz in ((klon_zweige, {"cwd": klon}, " im ks-bau-Klon"), (zweige, {}, "")):
        if namen:
            fetch = None if lesend else lesen("Zweig-fetch" + zusatz, "fetch", "origin", **cwd)
            if zustand == "OPEN" or zusatz:
                for zweig in namen:
                    vergleichen(zweig, zweig + zusatz, cwd, fetch is not None)
    if zustand == "OPEN" and (weg == "ks-bau" or papier_alt):
        from ticket_sitzung import PAPIER_PROJEKT
        seiten = [("Papier", Path(naht.grundkopie_pfad(PAPIER_PROJEKT)))]
        if weg == "ks-bau" and klon.is_dir() and not klon_alt:
            seiten.append(("Code", klon))
        for seite, ordner in seiten:
            fetch = None if lesend else lesen(f"{seite}-Zweig-fetch", "fetch", "origin", cwd=ordner)
            remote = lesen(f"{seite}-Zweige auf origin", "ls-remote", "--heads", "origin", f"ticket/{nr}-*", cwd=ordner)
            lokal_noetig = fetch is None or remote is None

            def remote_vergleichen(antwort, *, lokal=False):
                unlesbar = False
                if antwort is None:
                    return True
                for zeile in antwort.stdout.splitlines():
                    teile = zeile.split()
                    if (len(teile) != 2 or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", teile[0]) is None
                            or re.fullmatch(rf"refs/(?:heads|remotes/origin)/ticket/{re.escape(nr)}-.+", teile[1]) is None):
                        grund = f"{seite}-Zweige auf origin nicht lesbar: {zeile!r}"
                        if not ausfall:
                            raise Abbruch(grund + "; nichts geschlossen oder geraeumt")
                        fehler.append(grund)
                        unlesbar = True
                        continue
                    vorher = len(fehler)
                    vergleichen(teile[0], f"{teile[1]} auf origin ({seite})", {"cwd": ordner},
                                fetch is not None and not lokal)
                    unlesbar = unlesbar or len(fehler) != vorher
                return unlesbar

            lokal_noetig = remote_vergleichen(remote) or lokal_noetig
            if lokal_noetig and not lesend:
                # Lokale Remote-Refs koennen auch nach Fetch veraltet sein (kein
                # prune). Ihr negativer Vergleich bleibt immer eine Leseluecke.
                lokal = lesen(f"{seite}-Zweige lokal ohne fetch", "for-each-ref", "--format=%(objectname) %(refname)",
                              f"refs/remotes/origin/ticket/{nr}-*", cwd=ordner)
                remote_vergleichen(lokal, lokal=True)
    return fehler


def ohne_ordner_beenden(naht, nr, wort, lesend, ort=None, verworfen=False, handgriffe=None, *, ordnerlos_erlaubt=False):
    with ende_kommentare(naht, nr):
        return _ohne_ordner_beenden_markiert(naht, nr, wort, lesend, ort, verworfen, handgriffe,
                                            ordnerlos_erlaubt=ordnerlos_erlaubt)


def _ohne_ordner_beenden_markiert(naht, nr, wort, lesend, ort=None, verworfen=False, handgriffe=None, *, ordnerlos_erlaubt=False):
    """Gemeinsamer Abschluss ohne registrierten Steuer-Ordner oder Werkstueck.

    Kein Ordner wird geraten oder geloescht. Vor jeder Wirkung belegt der Aufrufer
    die vollstaendige Fernsicht; ein CLOSED-Nachzug behauptet keinen unbekannten Pfad.
    #6049: Alt aus ks-bau ohne Papier-Worktree laeuft im belegten Papier-Repo weiter.
    """
    papier_alt = False
    frueher = None
    fern_sperren = []
    if _skript_weg(naht) == "ks-bau":
        try:
            frueher = _ordnerlos_weg_befund(naht, nr, sperren=fern_sperren, vermerk_ersetzt_erkennung=verworfen)
            if fern_sperren:
                raise Abbruch(fern_sperren[0])
        except Abbruch as exc:
            if not fern_sperren and _weg_schon_alt(naht, nr, []):
                tor = _alt_aufruf(naht, "ende", nr, verworfen=verworfen, lesend=lesend)
                if lesend:
                    return f"#{nr}: nur geprueft · Tor gesperrt: {tor}"
                raise Abbruch(tor) from exc
            if lesend:
                return f"#{nr}: nur geprueft · Tor gesperrt: {exc}"
            raise
        else:
            if frueher[0] != "ks-bau":
                from ticket_sitzung import PAPIER_PROJEKT, WERKZEUG_PROJEKT
                from welle_merge import TICKET_REPO
                haupt = Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
                try:
                    # Host und Eigentuemer zaehlen mit: dorthin wird gesichert, und die Antrags-Frage geht an TICKET_REPO.
                    herkunft = naht.git("remote", "get-url", "origin", cwd=haupt).stdout.strip()
                    if re.fullmatch(rf"(?:https://(?:[^/@]+@)?|ssh://git@|git@)github\.com[/:]{re.escape(TICKET_REPO)}(?:\.git)?/?",
                                    herkunft, re.IGNORECASE) is None:
                        raise Abbruch(f"Papier-Hauptordner {haupt}: Herkunft nicht {TICKET_REPO}; nichts geaendert")
                    roh = naht.git("worktree", "list", "--porcelain", "-z", cwd=haupt).stdout
                    zeilen = roh.split("\0")
                    if any(re.fullmatch(rf"branch refs/heads/ticket/{re.escape(nr)}-.+", z) for z in zeilen):
                        raise Abbruch(_alt_aufruf(naht, "ende", nr, verworfen=verworfen, lesend=lesend))
                    # Kein Verweis: der Lauf aus kalter-stern erkennt Worktrees nur am Zweig und wuerde diesen uebersehen.
                    lose = [z.removeprefix("worktree ") for z in zeilen
                            if z.startswith("worktree ") and Path(z.removeprefix("worktree ")).name == nr]
                    if lose:
                        raise Abbruch(f"Papier-Worktree ohne Ticket-Zweig: {lose[0]}; Arbeit dort von Hand "
                                      "sichern und den Worktree austragen, dann denselben Befehl wiederholen; nichts geaendert")
                    klon = Path(naht.grundkopie_pfad(WERKZEUG_PROJEKT))
                    if klon.is_dir() and (naht.git("branch", "--list", f"ticket/{nr}-*", cwd=klon).stdout.strip()
                                          or _remote_ticket_zweige(naht, nr, klon)):
                        raise Abbruch("Alt-Ticket traegt Zweige im ks-bau-Klon; nichts geaendert")
                    if not klon.is_dir() and _code_origin_ohne_klon(naht, nr).strip():
                        raise Abbruch("Alt-Ticket traegt Zweige auf Code-origin; nichts geaendert")
                    if _gemergte_ticket_prs(naht, nr, code_seite(naht).repo):
                        if frueher[0] == "alt":
                            hinweis = "Ruhe-Vermerk und gemergter Code-Antrag widersprechen sich; Ticket von Hand klaeren"
                        else:
                            hinweis = "Marke setzen, danach nimmt derselbe Befehl den Code-Weg"
                        raise Abbruch("Gemergter Ticket-Antrag in ks-bau: Marke projekt:ks-bau fehlt am Ticket; "
                                      f"{hinweis}; nichts geaendert")
                except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                    if lesend:
                        return f"#{nr}: nur geprueft · Tor gesperrt: {exc}"
                    raise Abbruch(str(exc)) from exc
                papier_alt, naht = True, _AltEndeNaht(naht)
    weg_verwerfen = frueher[0] if frueher is not None else None
    if verworfen and frueher is None:
        try:
            weg_verwerfen = _ordnerlos_weg(naht, nr, vermerk_ersetzt_erkennung=True)
        except Abbruch:
            # Nur der neue Kern braucht den fruehen Beleg. Alt prueft nach
            # ordnerlos_pruefen seine bisherigen Belege und Meldungen selbst.
            pass
    if verworfen and weg_verwerfen == "ks-bau":
        if lesend or not wort or not wort.strip():
            raise Abbruch("--verworfen braucht --hans-wort und einen wirkenden Lauf")
        return verwerfen_ks_bau(naht, nr, wort, handgriffe=handgriffe,
                                ordnerlos_erlaubt=ordnerlos_erlaubt)
    if not ordnerlos_erlaubt:
        ordnerlos_pruefen(naht, nr, "ende")
    if verworfen:
        if lesend or not wort or not wort.strip():
            raise Abbruch("--verworfen braucht --hans-wort und einen wirkenden Lauf")
        return _verworfen_ohne_ordner(naht, nr, wort, handgriffe=handgriffe,
                                      ordnerlos_erlaubt=ordnerlos_erlaubt)
    daten = orca_liste_lokal(naht)
    if (not isinstance(daten, dict) or daten.get("truncated") is not False
            or not isinstance(daten.get("hostScope"), dict)
            or not isinstance(daten["hostScope"].get("omittedHostIds"), list)
            or not isinstance(daten.get("worktrees"), list)):
        raise Abbruch("Orca-Worktree-Liste unvollstaendig; nichts geschlossen oder geraeumt")
    from ticket_sitzung import WERKZEUG_PROJEKT
    klon = naht.grundkopie_pfad(WERKZEUG_PROJEKT)
    klon_zweige = []
    klon_alt = False       # Schluss-Audit 36dd6fb250e6 (cr-2): Klon unlesbar UND Weg am Ruhe-Vermerk eindeutig alt: der Klon wird nicht mehr gelesen
    if klon.is_dir():
        # Sammel-Nachbesserung 2 (gc-s1-v0-1): ein unlesbarer Klon ist nur fuer den ks-bau-Weg oder einen unbestimmbaren Weg
        # fatal (Schreib-Modus); der Lese-Modus berichtet ihn, ein eindeutig altes Ticket laeuft weiter (wie in `worktrees()`).
        try:
            roh = naht.git("worktree", "list", "--porcelain", "-z", cwd=klon).stdout
            klon_ordner = any(re.fullmatch(rf"branch refs/heads/ticket/{re.escape(nr)}-.+", z)
                             for z in roh.split("\0"))
            klon_zweige = naht.git("branch", "--list", f"ticket/{nr}-*",
                                   "--format=%(refname:short)", cwd=klon).stdout.splitlines()
        except (Abbruch, OSError) as exc:
            klon_ordner, klon_zweige = False, []
            klon_alt = _weg_schon_alt(naht, nr, [])
            if not lesend and not klon_alt:
                raise Abbruch(f"ks-bau-Klon {klon} nicht lesbar ({exc}); Weg des Tickets #{nr} nicht als alt belegt; "
                              "nichts geaendert") from exc
            print(f"HINWEIS: ks-bau-Klon {klon} nicht lesbar ({exc}); seine Zweige und Ordner fehlen in dieser Pruefung",
                  file=sys.stderr)
        if klon_ordner:
            raise Abbruch(f"Ticket #{nr}: Git-Worktree im ks-bau-Klon vorhanden; nichts geaendert")
    if any(z.nr == nr for z in worktrees(naht, lesend=lesend, nr=str(nr))):
        raise Abbruch(f"Ticket #{nr}: Git-Worktree vorhanden; nichts geaendert")
    if naht.werkstuecke(nr):
        raise Abbruch(f"Ticket #{nr}: Werkstueck auf Platte, aber kein Steuer-Ordner; nichts geraeumt")
    kann_ohne_wort = not lesend and not wort
    if not kann_ohne_wort:
        st, herkunft = naht.stellung(nr)
    zustand = json.loads(naht.gh("issue", "view", nr, "--json", "state"))["state"]
    if zustand not in ("OPEN", "CLOSED"):
        raise Abbruch(f"Ticket #{nr}: ungueltiger Zustand {zustand}")
    ohne_wort = kann_ohne_wort and zustand == "OPEN"
    if kann_ohne_wort:
        st, herkunft = abschluss_stellung(naht, nr, zustand)
        # Wie in `pruefen()`: nur ein offenes Ticket braucht bei `an` das Wort; ein geschlossenes wird fortgesetzt.
        if st == "an" and zustand == "OPEN":
            raise Abbruch("Schliessen braucht Hans' Wort")
    if ohne_wort and st != "an":
        ohne_wort_pruefen(naht, nr, herkunft)
    sperre = None
    if zustand == "CLOSED":
        sperre = praxis_raeum_vorpruefung(naht, nr, lesend=lesend, ohne_ordner=True,
                                          code=code_seite(naht) if frueher and frueher[0] == "ks-bau" else None,
                                          frueher=frueher, klon_alt=klon_alt)
        if sperre and lesend:
            return f"#{nr}: Ticket zu, {sperre}; nur geprueft"
    zweige = naht.git("branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)").stdout.splitlines()
    gleiches_git = False
    if zweige and klon_zweige:
        try:
            root_git = git_common_dir(naht, steuer_wurzel())
            klon_git = git_common_dir(naht, klon)
        except OSError as exc:
            grund = f"Git-Verzeichnis nicht lesbar ({exc}); nichts geschlossen oder geraeumt"
            if lesend:
                return f"#{nr}: nur geprueft · Tor gesperrt: {grund}"
            raise Abbruch(grund) from exc
        if not root_git or not klon_git:
            grund = "Git-Verzeichnis nicht lesbar; Identitaet unbelegt; nichts geschlossen oder geraeumt"
            if lesend:
                return f"#{nr}: nur geprueft · Tor gesperrt: {grund}"
            raise Abbruch(grund)
        gleiches_git = norm(root_git) == norm(klon_git)
    eintrag = orca_eintrag_ohne_ordner(naht, daten, nr)
    if eintrag is not None:
        # E5: Die Fernsicht erlaubt nur den ordnerlosen Einstieg. Host, Repo,
        # fehlender Pfad, Sitzungen und Terminals werden am Rest-Rechner belegt.
        verworfen_vorpruefung(naht, Ziel(Path(eintrag["path"]),
                                        eintrag["branch"].removeprefix("refs/heads/")), nr,
                              daten=daten, praxis=False, belege={norm(eintrag["path"]): True})
        if naht.terminale_im(eintrag["path"], lokaler_beleg=True):
            raise Abbruch("Lebendes Terminal im Orca-Rest; nichts geschlossen oder geraeumt")
    sitzungen = naht.orca("agent", "list")
    # Kein Ordner und keine Ordner-Loeschung: nur hier duerfen fremde Hosts ohne
    # lokal_belegt fehlen. Der Ordner-Weg behaelt seinen Beleg vor jeder Wirkung.
    agenten_aus(sitzungen, "nichts geschlossen oder geraeumt", lokal=True)
    hosts = list(dict.fromkeys(str(h) for h in [*daten["hostScope"]["omittedHostIds"],
                                               *sitzungen["hostScope"]["omittedHostIds"]]))
    hinweis = "nicht eingesehen: " + ", ".join(hosts) if hosts else ""
    if sperre:
        # Wie im Ordner-Weg: nur explizite Entscheide, nach der Sitzungs-Pruefung;
        # ohne sie keine neue Protokoll-Zeile bei wiederholtem ausgesetztem Raeumen.
        if handgriffe is not None:
            semi_wartet = (st == "semi" and not (handgriffe.get("protokolle") or "").startswith("weiter:"))
            plan = handgriffe_vorab(naht, nr, handgriffe, None if semi_wartet else st,
                                    protokolle_aussetzen=semi_wartet)
            if not semi_wartet and st in ("semi", "aus"):
                naht.protokoll(nr, st, herkunft)
            handgriffe_wirken(naht, nr, plan, erzwingen=not semi_wartet and st in ("semi", "aus"))
        return "; ".join(filter(None, (f"#{nr}: Ticket zu, {sperre}", hinweis,
                                      abschluss_nachziehen(naht, nr))))
    # Dieselbe Loeschfreigabe wie im Ordner-Weg (#6418): ohne sie bleiben Orca-Rest und lokale Zweige stehen.
    bleibt = ""
    if not lesend and (zweige or klon_zweige or eintrag is not None) and not loeschfreigabe(st, [], wort, False, zustand):
        if st == "semi" and zustand == "OPEN":
            grund = f"{herkunft} semi: Loeschen braucht --hans-wort"
        else:
            warte = KERN_WARTET if not kern_raeum_orte_eingebaut() else LISTE_BLOCKT
            grund = f"{warte}; Loeschen erst danach oder mit --hans-wort"
        bleibt = f"#{nr}: Ticket zu; {grund}; nichts geraeumt"
    if bleibt and zustand == "CLOSED":
        return "; ".join(filter(None, (bleibt, hinweis, abschluss_nachziehen(naht, nr))))
    tor = ""
    weg = None
    praxis = None
    if zustand == "OPEN":
        # B'7.3b (V3): das Ticket entscheidet (Zweig im Klon, Papier-Ordner, Ruhe-Vermerk), nicht der Schalter;
        # Nur `None` ohne Zwei-Seiten-Ticket-Beleg zaehlt als Alt; ein unklarer Fall endet vor jeder Wirkung.
        try:
            if klon_alt:
                weg, ohne_zweig = "alt", False
            elif frueher is not None:
                weg, ohne_zweig = frueher
            else:
                weg, ohne_zweig = _ordnerlos_weg_befund(naht, nr, sperren=fern_sperren,
                                                        vermerk_ersetzt_erkennung=verworfen)
            if fern_sperren:
                raise Abbruch(fern_sperren[0])
        except Abbruch as exc:
            if not lesend:
                if zweige:
                    ungelandet = None
                    try:
                        # Lokaler Stand ohne Fetch: Abbruch vor jeder Wirkung.
                        for zweig in zweige:
                            if naht.git("merge-base", "--is-ancestor", zweig, "origin/main", erlaubt=(0, 1)).returncode:
                                ungelandet = zweig
                                break
                    except (Abbruch, OSError):
                        ungelandet = None
                    if ungelandet is not None:
                        raise Abbruch(
                            f"Zweig {ungelandet} ungelandet; {exc}; nichts geschlossen oder geraeumt"
                        ) from exc
                raise
            # Lese-Modus (`ende --pruefen`, Runde 8 cr-4): der unklare Weg wird als gesperrtes Tor berichtet
            weg, frei, tor = None, False, f"Weg nicht bestimmbar/eindeutig: {exc}; nichts geaendert"
        else:
            extra = {"ohne_zweig": True} if weg == "ks-bau" and ohne_zweig else {}
            praxis = praxis_lage(naht, nr, lesend=lesend, ohne_ordner=True,
                                 code=code_seite(naht) if weg == "ks-bau" else None, **extra)
            frei, tor = praxis.frei, praxis.grund
            if not lesend and praxis.hinweise and (praxis.frei or praxis.ausfall):
                print("\n".join(praxis.hinweise), flush=True)
                tor = praxis.ohne_hinweise
            if lesend and praxis.fetch_noetig:
                tor = _PRAXIS_FETCH_VORSCHAU + tor
            elif praxis.ausfall and lesend:
                tor = f"Schließen ginge mit Vermerk, Räumen wäre ausgesetzt: {tor}"
        if not frei and not lesend and not (praxis is not None and praxis.ausfall):
            raise Abbruch(f"{tor}; nichts geschlossen, nichts geraeumt")
    if lesend and papier_alt and zustand == "OPEN":
        # #6049: ohne Fetch ist "nicht in origin/main" nur eine Leseluecke (#5826), kein Fund.
        luecken = _ordnerlose_zweige_pruefen(naht, nr, zweige, klon_zweige, klon, klon_alt, zustand, weg,
                                             ausfall=True, papier_alt=True, lesend=True)
        if luecken:
            tor = "; ".join((_PRAXIS_FETCH_VORSCHAU + "; ".join(dict.fromkeys(luecken)), tor))
    if lesend and zustand == "OPEN":
        ort_text = f" am {ort}" if ort is not None else ""
        return "; ".join(filter(None, (
            f"#{nr}: kein registrierter Ticket-Worktree{ort_text}; Ticket OPEN; nur geprueft", tor, hinweis)))
    warnung = ""
    handgriff_plan = handgriffe_vorab(naht, nr, handgriffe, st) if not lesend and zustand == "OPEN" else None
    if not lesend:
        raeumen = not (praxis is not None and praxis.ausfall)
        zweig_ausfaelle = _ordnerlose_zweige_pruefen(
            naht, nr, zweige, klon_zweige, klon, klon_alt, zustand, weg, ausfall=not raeumen,
            papier_alt=papier_alt)
        if zweig_ausfaelle:
            grund = praxis.ohne_hinweise + "; " + "; ".join(zweig_ausfaelle)
            if praxis.hinweise:
                grund += "\n" + "\n".join(praxis.hinweise)
            praxis = PraxisLage(False, grund, ausfall=True, hinweise=praxis.hinweise)
        if zustand == "OPEN":
            if praxis is not None and praxis.ausfall:
                _praxis_ausfall_ablegen(naht, nr, praxis.grund, ohne_ordner=True)
            if st in ("semi", "aus"):
                naht.protokoll(nr, st, herkunft)
            beleg = wort if wort else f"Halte-Tafel abschluss={st} ({herkunft})"
            handgriffe_wirken(naht, nr, handgriff_plan, erzwingen=st in ("semi", "aus"))
            if praxis is not None and praxis.hinweise:
                beleg += "\n" + "\n".join(praxis.hinweise)
            naht.gh("issue", "close", nr, "--comment", beleg)
            if praxis is not None and praxis.ausfall:
                return "; ".join(filter(None, (f"#{nr}: Ticket zu, Räumen ausgesetzt: {praxis.ohne_hinweise}",
                                               abschluss_nachziehen(naht, nr))))
            if bleibt:
                return "; ".join(filter(None, (bleibt, hinweis, abschluss_nachziehen(naht, nr))))
        if eintrag is not None:
            # Nach dem Schliessen frisch lesen: ein inzwischen angelegter Pfad
            # oder eine wieder arbeitende Sitzung darf nicht mitgeraeumt werden.
            # Derselbe zuvor lokal belegte Rest; truncated bleibt hart gesperrt.
            # Anschliessend Host/Repo/Fehlpfad erneut pruefen, bevor rm wirken darf.
            frisch = orca_liste(naht, beleg=True)
            rest = orca_eintrag_ohne_ordner(naht, frisch, nr)
            if rest is not None and (rest["id"], rest["path"]) != (eintrag["id"], eintrag["path"]):
                raise Abbruch("Orca-Rest inzwischen geaendert; nichts geraeumt")
            if os.path.lexists(eintrag["path"]):
                raise Abbruch("Pfad inzwischen vorhanden; nichts geraeumt")
            verworfen_vorpruefung(naht, Ziel(Path(eintrag["path"]),
                                            eintrag["branch"].removeprefix("refs/heads/")), nr,
                                  daten=frisch, praxis=False, belege={norm(eintrag["path"]): True})
            if naht.terminale_im(eintrag["path"], lokaler_beleg=True):
                raise Abbruch("Lebendes Terminal im Orca-Rest; nichts geraeumt; derselbe Befehl setzt fort")
            _orca_rest_raeumen(naht, nr, rest)
        for zweig in zweige:
            restzweig_entfernen(naht, zweig)
        if not gleiches_git:
            for zweig in klon_zweige:
                restzweig_entfernen(naht, zweig, cwd=klon)
        warnung = abschluss_nachziehen(naht, nr)
    nachzug = "Nur Abschluss-Nachzug; alter physischer Pfad nicht mehr feststellbar" if zustand == "CLOSED" else ""
    tor_hinweis = tor if praxis is not None and praxis.tor_entfallen else ""  # #4324: eigener Zustand
    return ergebnis(nr, "zu", "nicht registriert", "noch da" if lesend and (zweige or klon_zweige) else "weg",
                    "noch da" if lesend and eintrag is not None else "weg", "unbekannt",
                    "; ".join(filter(None, (nachzug, tor_hinweis, warnung, hinweis))))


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


def meldeweg_setzen(datei, weg):
    """Nur Steuerzeilen hinter dem letzten Erster-Schritt-Kopf bearbeiten, nie das Ziel.

    `weg`: `None` entfernt die Fern-Zeilen (`worker` und `kommentar`, lokales `auf`/`neustart`);
    `kommentar` (GL-31, Fern-Anlage) oder `worker` (Altbestand) setzt genau diese eine Zeile.
    Wie beim Leser in nachzug: alte Kurz-Auftraege ohne diesen Kopf sind ganz Steuertext.
    """
    text = datei.read_text(encoding="utf-8")
    davor, kopf, steuer = text.rpartition("## Erster Schritt\n")
    if not kopf:
        steuer = text
    muster = r"^Meldeweg:.*\n?" if weg else r"^Meldeweg: (?:worker|kommentar)\r?\n?"
    neu = davor + kopf + re.sub(muster, "", steuer, flags=re.MULTILINE)
    if weg:
        neu = neu.rstrip("\n") + f"\nMeldeweg: {weg}\n"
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


def starter_rolle_lesen(naht, selektor):
    """Rolle aus genau dem Ordner, aus dem starter_nummer() die Nummer liest.
    Eine unlesbare Starter-Rolle belegt keinen Planer; dann gilt die Eltern-Kette.
    """
    pfad = selektor.partition("::")[2]
    if not pfad:
        return None
    try:
        return naht.rolle(Path(pfad))
    except (Abbruch, OSError, ValueError, SystemExit):
        return None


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


def _github_verweis(daten, repo):
    """gh 2.106.1: Issue-Verweis mit positiver Nummer, Zustand und Repo-URL."""
    from urllib.parse import urlsplit
    if not isinstance(daten, dict) or type(daten["number"]) is not int or daten["number"] <= 0:
        raise ValueError("GitHub-Ticket-Verweis ohne positive Nummer")
    nummer = daten["number"]
    if daten["state"] not in ("OPEN", "CLOSED") or not isinstance(daten["url"], str):
        raise ValueError(f"Ticket-Verweis #{nummer}: Zustand/URL unlesbar")
    url = urlsplit(daten["url"])
    teile = url.path.strip("/").split("/")
    if (url.scheme != "https" or url.netloc.casefold() != "github.com" or len(teile) != 4
            or "/".join(teile[:2]).casefold() != repo or teile[2:] != ["issues", str(nummer)]):
        raise ValueError(f"Ticket-Verweis #{nummer}: anderes Repo oder unlesbare URL ({daten['url']})")
    return nummer


def _github_labels(daten):
    labels = daten["labels"]
    if (not isinstance(labels, list)
            or any(not isinstance(le, dict) or not isinstance(le["name"], str) for le in labels)):
        raise ValueError("ungueltige Rollenlabels")
    return {le["name"] for le in labels}


def planer_rolle_pruefen(naht, nr, *, eltern_selbst=False):
    """Nur lesen: keine Planer ober-/unterhalb, Geschwister und Ziel selbst erlaubt.

    Eine Label-Liste (alle Zustaende), je Nummer hoechstens ein issue view; keine
    Tiefengrenze. LAGE_TICKET_LIMIT ist die bestehende Listengrenze, ihr Erreichen
    liefert keinen Vollstaendigkeitsbeleg und verweigert deshalb die Rollensetzung.
    eltern_selbst prueft vor --titel das kuenftige Eltern-Ticket als Vorfahren.
    """
    from ticket_sitzung import LAGE_TICKET_LIMIT
    from urllib.parse import urlsplit
    cache = {}
    try:
        repo = naht.bau_repo().casefold()
        ziel = int(nr)

        def lesen(nummer):
            if nummer not in cache:
                daten = json.loads(naht.gh("issue", "view", str(nummer), "--json", "number,parent,labels"))
                if (not isinstance(daten, dict) or type(daten["number"]) is not int
                        or daten["number"] != nummer):
                    raise ValueError(f"Ticket #{nummer}: Nummer unlesbar oder widerspruechlich")
                parent = daten["parent"]
                parent_repo = repo
                if parent is not None:
                    # Die URL wird auch bei fremdem Repo voll validiert; nur eine
                    # belegte andere Repo-Kante beendet fremde Planer-Ketten.
                    parent_repo = "/".join(urlsplit(parent["url"]).path.strip("/").split("/")[:2]).casefold()
                    parent = _github_verweis(parent, parent_repo)
                cache[nummer] = (_github_labels(daten), parent, parent_repo != repo)
            return cache[nummer]

        def kette(start, *, streng=True):
            weg = []
            nummer = start
            while nummer is not None:
                if nummer in weg:
                    if not streng:
                        return  # Ziel kam nicht vor: dieser Planer liegt nicht darunter.
                    raise ValueError(f"Kreis in GitHub-Eltern: {' -> '.join('#' + str(n) for n in [*weg, nummer])}")
                weg.append(nummer)
                labels, parent, fremdes_repo = lesen(nummer)
                yield nummer, labels, list(weg)
                if fremdes_repo:
                    if streng:
                        raise ValueError(f"Ticket #{nummer}: Eltern in anderem Repo; nichts geaendert")
                    return
                nummer = parent

        for nummer, labels, weg in kette(ziel):
            if (eltern_selbst or nummer != ziel) and "rolle:planer" in labels:
                raise ValueError(f"Planer #{nummer} ueber dem Ziel; Weg: " + " -> ".join(f"#{n}" for n in weg))
        liste = json.loads(naht.gh("issue", "list", "--state", "all", "--label", "rolle:planer",
                                   "--limit", str(LAGE_TICKET_LIMIT), "--json", "number"))
        if not isinstance(liste, list) or len(liste) >= LAGE_TICKET_LIMIT:
            raise ValueError("Planer-Liste unlesbar oder Grenze LAGE_TICKET_LIMIT erreicht")
        for eintrag in liste:
            if not isinstance(eintrag, dict) or type(eintrag["number"]) is not int or eintrag["number"] <= 0:
                raise ValueError("Planer-Liste ohne positive Ticketnummer")
            planer = eintrag["number"]
            if planer == ziel or eltern_selbst:
                continue
            for nummer, _, weg in kette(planer, streng=False):
                if nummer == ziel:
                    raise ValueError(f"Planer #{planer} unter dem Ziel; Weg: " + " -> ".join(f"#{n}" for n in weg))
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        raise Abbruch(f"Planer-Rolle abgelehnt: {ascii_grund(exc)}; nichts geaendert") from exc


def _planer_label_angleichen(naht, nr, rolle, labels=None):
    """V-1: Rollenmarke setzen/abnehmen, auch ohne Zuständigkeits-Schreibung.

    `labels=None` liest den aktuellen Bestand; planer_zuordnen reicht seine frische Lesung ein.
    Fehler bleiben Warnungen und ändern nicht den Beleg einer erfolgreichen Rollen-Schreibung.
    """
    try:
        if labels is None:
            daten = json.loads(naht.gh("issue", "view", str(nr), "--json", "labels"))
            if (not isinstance(daten, dict) or not isinstance(daten.get("labels"), list)
                    or not all(isinstance(le, dict) and isinstance(le.get("name"), str)
                               for le in daten["labels"])):
                raise ValueError("ungueltige Rollenlabels")
            labels = {le["name"] for le in daten["labels"]}
        if rolle == "planer":
            if "rolle:planer" in labels:
                return []
            if getattr(naht, "_planer_geprueft", None) != int(nr):
                planer_rolle_pruefen(naht, nr)
            naht.gh("label", "create", "rolle:planer", "--force")
            naht.gh("issue", "edit", str(nr), "--add-label", "rolle:planer")
        elif "rolle:planer" in labels:
            naht.gh("issue", "edit", str(nr), "--remove-label", "rolle:planer")
    except (Abbruch, OSError, ValueError, SystemExit) as exc:
        aktion = "gesetzt" if rolle == "planer" else "abgenommen"
        return [f"Planer-Label nicht {aktion}: {exc}"]
    return []


def _planer_quelle_pruefen(naht, nr, nummer):
    """Belegzustand statt eines gemeinsamen Widerlegt-Flags; Lesefehler werfen."""
    if int(nummer) == int(nr):
        return "ungueltig", f"ungueltige Planer-Zeile: Ticket #{nr} ist sein eigener Planer"
    zustand = json.loads(naht.gh("issue", "view", nummer, "--json", "state"))
    if not isinstance(zustand, dict) or zustand.get("state") not in ("OPEN", "CLOSED"):
        raise ValueError(f"Planer #{nummer}: Zustand unlesbar")
    if zustand["state"] == "CLOSED":
        return "geschlossen", f"Planer #{nummer} geschlossen"
    return "offen", None


def _planer_quelle_waehlen(naht, nr, issue_planer, issue_zustand, issue_grund,
                          oertlich_lesen, oertlich_entfernen, starter, starter_rolle,
                          warnungen, *, worker=False):
    """Issue, eigener Ordner, Starter; Eltern folgen nur bei Fehlen.

    Nur ein widerlegter oertlicher Beleg loest dessen Entfernung aus. Lesefehler
    und Fehler einer anderen Quelle veraendern ihn nicht.
    """
    import nachzug
    if issue_zustand == "offen":
        return issue_planer
    oertlich = None
    if oertlich_lesen is not None:
        oertlich, grund = nachzug.planer_lesen(oertlich_lesen())
        zustand = "ungueltig" if grund else "fehlt"
        if oertlich is not None and not grund:
            zustand, grund = _planer_quelle_pruefen(naht, nr, oertlich)
        if zustand in ("ungueltig", "geschlossen"):
            if oertlich_entfernen is not None:
                oertlich_entfernen()
                warnungen.append(f"oertliche {grund}; widerlegte örtliche Planer-Zeile entfernt; nächste Quelle wird versucht")
            else:
                warnungen.append(f"oertliche {grund}; nächste Quelle wird versucht")
            oertlich = None
    if issue_zustand == "ungueltig":
        raise ValueError(issue_grund)
    if oertlich is not None:
        return oertlich
    if not worker and starter_rolle == "planer" and starter is not None and int(starter) != int(nr):
        zustand, grund = _planer_quelle_pruefen(naht, nr, str(starter))
        if zustand == "offen":
            return str(starter)
        warnungen.append(grund)
    if issue_zustand == "geschlossen":
        raise ValueError(f"{issue_grund}; Handgriff: Zeile Planer: #<nr> im Ticket-Text ändern "
                         "oder aus der neuen Planer-Sitzung neu starten")
    return None


def planer_zuordnen(naht, nr, *, ordner=None, rolle=None, rolle_angegeben=False,
                    starter=None, starter_rolle=None, worker=False,
                    bestand_lesen=None, starter_behalten=False):
    """V-1, gemeinsamer Start-/Neustart-Kern, auch vor Fernaufrufen.

    Frisches Issue ist massgeblich; Fehler sind Warnungen, nie geratene Zuordnung.
    `ordner=None` ist die Aufrufer-Seite ohne Zielordner. Ohne explizite Rolle
    erkennt sie bestehende Planer ausschliesslich am GitHub-Label.
    """
    import nachzug
    warnungen = []

    def oertlich_setzen(nummer):
        datei = Path(ordner) / "Auftrag.md"
        text = datei.read_text(encoding="utf-8")
        kopf, trenn, steuer = text.rpartition("## Erster Schritt\n")
        steuer = nachzug.planer_steuerzeilen_entfernen(steuer)
        if nummer is not None:
            # Derselbe Fence-Zustand wie beim Leser: Starter-Beispiele sind keine Anker.
            anker = next((m for m in re.finditer(r"^Starter:", steuer, re.MULTILINE)
                          if not nachzug._planer_steuerstellen(steuer[:m.start()])[1]), None)
            if anker is None:
                if nachzug._planer_steuerstellen(steuer)[1]:
                    raise ValueError("Auftrag.md-Steuertext endet in offenem Codeblock; Planer-Zeile nicht geschrieben")
                steuer = steuer.rstrip("\n") + f"\nPlaner: #{nummer}\n"
            else:
                steuer = steuer[:anker.start()] + f"Planer: #{nummer}\n" + steuer[anker.start():]
        datei.write_text(kopf + trenn + steuer, encoding="utf-8")

    def planer_pruefen(nummer):
        zustand, grund = _planer_quelle_pruefen(naht, nr, nummer)
        if zustand != "offen":
            raise ValueError(grund)

    try:
        if ordner is not None and rolle not in ROLLEN:
            raise ValueError(f"wirksame Ordner-Rolle unlesbar: {rolle!r}; keine Zuordnung")
        daten = json.loads(naht.gh("issue", "view", str(nr), "--json", "body,parent,labels,state"))
        def pruefen(d):
            if (not isinstance(d, dict) or not isinstance(d.get("body"), str)
                    or not isinstance(d.get("labels"), list) or "parent" not in d
                    or d.get("state") not in ("OPEN", "CLOSED")):
                raise ValueError("unvollstaendige Issue-Antwort (body,parent,labels,state)")
            if not all(isinstance(le, dict) and isinstance(le.get("name"), str) for le in d["labels"]):
                raise ValueError("ungueltige Rollenlabels")
        pruefen(daten)
        labels = {le["name"] for le in daten["labels"]}
        if rolle is None and "rolle:planer" in labels:
            rolle = "planer"
        if rolle == "ticket" and "rolle:planer" in labels and not rolle_angegeben:
            warnungen.append(f"Planer-Label passt nicht zur Ordner-Rolle ticket; "
                             f"Handgriff: neustart {nr} --rolle planer; keine Planer-Zeile geschrieben, Label unveraendert")
            return warnungen
        planer, grund = nachzug.planer_lesen(daten["body"])
        issue_planer = planer
        issue_zustand = "ungueltig" if grund else "fehlt"
        issue_grund = grund
        if planer is not None and not grund and rolle not in ROLLEN_DELEGATOR:
            issue_zustand, issue_grund = _planer_quelle_pruefen(naht, nr, planer)
        oertlich_lesen = None
        if ordner is not None:
            oertlich_lesen = lambda: nachzug._steuertext(
                (Path(ordner) / "Auftrag.md").read_text(encoding="utf-8"))
        elif (bestand_lesen is not None and rolle not in ROLLEN_DELEGATOR
              and issue_zustand in ("fehlt", "geschlossen")):
            fern_rolle, fern_text = bestand_lesen()
            if fern_rolle not in ROLLEN or not isinstance(fern_text, str):
                raise ValueError(f"wirksamer Fern-Bestand unlesbar: {fern_rolle!r}")
            if rolle is None:
                rolle = fern_rolle
            oertlich_lesen = lambda: fern_text
        if ordner is not None and (rolle == "planer" or rolle_angegeben or rolle == "manager"):
            warnungen.extend(_planer_label_angleichen(naht, nr, rolle, labels))
        if rolle in ROLLEN_DELEGATOR:
            oertlich = (nachzug.planer_lesen(nachzug._steuertext(
                (Path(ordner) / "Auftrag.md").read_text(encoding="utf-8"))) if ordner is not None else (None, None))
            if planer is not None or grund or oertlich != (None, None):
                warnungen.append(f"Rolle {rolle} traegt bereits eine Planer-Zeile; unveraendert")
            return warnungen
        planer = _planer_quelle_waehlen(
            naht, nr, issue_planer, issue_zustand, issue_grund, oertlich_lesen,
            (lambda: oertlich_setzen(None)) if ordner is not None else None,
            starter, starter_rolle, warnungen, worker=worker)
        ersetzen = issue_planer if issue_zustand == "geschlossen" and planer is not None else None
        if worker:
            # Die Fern-Seite kennt den Starter nicht; nur vorhandene Belege uebernehmen.
            if planer is None:
                warnungen.append("Planer fehlt auf der Fern-Seite; Handgriff: Start vom Aufrufer wiederholen")
                return warnungen
            oertlich_setzen(planer)
            return warnungen
        if starter_behalten and planer is None:
            warnungen.append("Planer fehlt beim Selbst-Neustart: keine Issue- oder örtliche Zeile; "
                             "Starter unbekannt, keine Zuordnung aus der Eltern-Kette")
            return warnungen
        besucht = {str(nr)}
        eltern = daten["parent"]
        while planer is None and eltern is not None:
            if (not isinstance(eltern, dict) or type(eltern.get("number")) is not int
                    or eltern["number"] <= 0):
                raise ValueError("ungueltige GitHub-Eltern")
            if "url" in eltern:
                from urllib.parse import urlsplit
                url = urlsplit(eltern["url"])
                teile = url.path.strip("/").split("/")
                repo = naht.bau_repo()
                if (url.netloc.lower() != "github.com" or len(teile) != 4
                        or "/".join(teile[:2]).lower() != repo.lower()
                        or teile[2] != "issues" or teile[3] != str(eltern["number"])):
                    raise ValueError(f"GitHub-Eltern: anderes Repo oder unlesbare URL ({eltern['url']})")
            nummer = str(eltern["number"])
            if nummer in besucht:
                raise ValueError(f"Kreis in GitHub-Eltern bei #{nummer}")
            besucht.add(nummer)
            vorfahr = json.loads(naht.gh("issue", "view", nummer, "--json", "body,parent,labels,state"))
            pruefen(vorfahr)
            if any(le["name"] == "rolle:planer" for le in vorfahr["labels"]):
                planer = nummer
            else:
                planer, grund = nachzug.planer_lesen(vorfahr["body"])
                if grund:
                    raise ValueError(f"Vorfahre #{nummer}: {grund}")
            eltern = vorfahr["parent"]
            if planer is not None:
                zustand, grund = _planer_quelle_pruefen(naht, nr, planer)
                if zustand == "geschlossen":
                    warnungen.append(f"Vorfahre #{nummer}: {grund}; Suche geht weiter nach oben")
                    planer = None
                elif zustand != "offen":
                    raise ValueError(grund)
        if planer is None:
            warnungen.append("Planer nicht gefunden: Eltern-Kette ohne Planer-Rolle oder Zuständigkeitszeile")
            return warnungen
        vorhanden, _ = nachzug.planer_lesen(daten["body"])
        if vorhanden is None or ersetzen is not None:
            # Direkt vor dem Edit frisch lesen: fremde Aenderungen seit der Start-Lesung erhalten.
            frisch = json.loads(naht.gh("issue", "view", str(nr), "--json", "body"))
            if not isinstance(frisch, dict) or not isinstance(frisch.get("body"), str):
                raise ValueError("Issue-Text vor Schreiben unlesbar")
            vorhanden, grund = nachzug.planer_lesen(frisch["body"])
            if grund:
                raise ValueError(grund)
            if vorhanden is not None and vorhanden != ersetzen:
                if vorhanden != planer:
                    planer_pruefen(vorhanden)
                planer = vorhanden
            else:
                text = frisch["body"]
                if vorhanden is not None:
                    # Genau die frisch bestaetigte alte Steuerzeile ersetzen, keine anderen Daten.
                    stellen, _ = nachzug._planer_steuerstellen(text)
                    zeilen = text.splitlines(keepends=True)
                    index = stellen[0][0]
                    ende = "\r\n" if zeilen[index].endswith("\r\n") else "\n" if zeilen[index].endswith("\n") else ""
                    zeilen[index] = f"Planer: #{planer}" + ende
                    text = "".join(zeilen)
                else:
                    # Nur Ueberschriften ausserhalb Fences zaehlen; dieselbe Fence-Grammatik wie der Leser.
                    kopf = next((m.start() for m in re.finditer(r"^ {0,3}#{1,6}(?:[ \t]|$)", text, re.MULTILINE)
                                 if not nachzug._planer_steuerzeilen(text[:m.start()])[1]), None)
                    if kopf is not None:
                        text = text[:kopf] + f"Planer: #{planer}\n\n" + text[kopf:]
                    else:
                        if nachzug._planer_steuerzeilen(text)[1]:
                            raise ValueError("Issue-Text endet in offenem Codeblock; Planer-Zeile nicht geschrieben")
                        text += ("" if not text or text.endswith("\n") else "\n") + f"Planer: #{planer}\n"
                # Datei statt Kommandozeilen-Body: Windows hat eine 32767-Zeichen-Grenze.
                with tempfile.TemporaryDirectory(prefix="ks_planer_") as tmp:
                    pfad = Path(tmp) / "body.md"
                    pfad.write_text(text, encoding="utf-8", newline="")
                    naht.gh("issue", "edit", str(nr), "--body-file", str(pfad))
                if ersetzen is not None:
                    print(f"HINWEIS: geschlossener Planer #{ersetzen} an #{nr} durch #{planer} ersetzt")
                else:
                    print(f"HINWEIS: Planer #{planer} an #{nr} eingetragen")
                gegen = json.loads(naht.gh("issue", "view", str(nr), "--json", "body"))
                if not isinstance(gegen, dict) or gegen.get("body") != text or nachzug.planer_lesen(gegen["body"]) != (planer, None):
                    raise ValueError("geschriebene Planer-Zeile beim Gegenlesen nicht bestaetigt")
        if starter_rolle == "planer" and starter is not None and str(starter) != planer:
            warnungen.append(f"Planer #{planer} bleibt zustaendig; startender Planer #{starter} wechselt ihn nicht")
        if ordner is not None:
            oertlich_setzen(planer)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        warnungen.append(f"Planer-Zuordnung nicht gelesen/geschrieben: {exc}")
    return warnungen


def sitzungs_prompt(rolle, nr, titel, ordner):
    """Lesepflicht wie die Legacy-Start-Meldung (`wieder`-Ausloeser) plus Verweis auf Auftrag.md."""
    import ticket_sitzung as ts
    from absender_marke import mit_absender_marke
    pflicht = ts.LESEPFLICHT_TICKET if rolle == "ticket" else ts.LESEPFLICHT
    return mit_absender_marke(f"#{nr} {titel}\n"
            f"{pflicht}{ts.LESEPFLICHT_WIEDER}. Danach {Path(ordner) / ts.AUFTRAG} lesen und Ticket #{nr} "
            f"abarbeiten: {titel}")


# --- E7.12f: arbeitet im Ordner wieder eine Sitzung? ---------------------------------------------------------
def arbeitende_sitzungen(naht, ordner, *, zeit=None, beleg=None):
    """Sitzungen in `ordner`, deren Orca-Zustand "arbeitet" heisst (E7.12f (i)).

    Wert: `working`, `blocked`, `waiting` = arbeitet - dieselbe Deutung wie `lage` und
    `neustart` (`ERREICHBARE_ZUSTAENDE`, Quelle `orca agent list --help`, oben). Folge: auch ein
    Kind, das auf eine Person wartet, wird nicht geraeumt (es ist nicht fertig).

    Fehlt `state` oder ist er unbekannt, ist das ein `Abbruch` - "kein Raeumen auf ungepruefter
    Grundlage" (wie `sitzungen_teilen`); ein Orca-Ausfall kommt als `OrcaAusfall` und bleibt ein
    `Abbruch`. `zeit` (nur der Hook des Schliessen-Angebots) geht an die eine Abfrage
    (`naht.sitzungen_im`; Wert aus M47: 0,51 bis 0,62 s je Aufruf, [G] 2026-12-02). `beleg`
    (M1, #4614) ist der begruendete lokale Beleg des Ordners aus dem Loesch-Weg; ohne ihn
    behalten die anderen Aufrufer ihr Verhalten (kein Selektor-Fallback).
    """
    # M1 (#4614): der Beleg geht nur durchgereicht an die Lesung; ohne Beleg bleibt die alte
    # Aufrufform (auch Fakes ohne den kw-Parameter antworten wie bisher).
    zusatz = {} if beleg is None else {"lokaler_beleg": beleg}
    sitzungen = (naht.sitzungen_im(ordner, **zusatz) if zeit is None
                 else naht.sitzungen_im(ordner, zeit=zeit, **zusatz))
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


def sitzungen_teilen(naht, ordner, ignorieren=(), *, lokaler_beleg=None):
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
    eintraege = naht.sitzungen_im(ordner, **({} if lokaler_beleg is None else {"lokaler_beleg": lokaler_beleg}))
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
    return {nr: funde[0]["path"] if len(funde) == 1 else [e["path"] for e in funde]
            for nr, funde in _ticket_eintraege(eintraege, werkstuecke).items()}


def _ticket_eintraege(eintraege, werkstuecke, selektoren=None):
    """Gemeinsame Steuer-Auswahl, mit Original-Eintraegen und Host-getrennten Eltern-Ids."""
    ordner, nach_host = {}, {}
    for e in eintraege:
        if isinstance(e, dict) and isinstance(e.get("id"), str):
            sel = selektoren.selektor(e) if selektoren is not None else ()
            nach_host.setdefault(sel, {})[e["id"]] = e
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
        sel = selektoren.selektor(eintrag) if selektoren is not None else ()
        nach_id = nach_host.get(sel, {})
        if (werkstueck_eltern(nach_id, eintrag) is not None
                or norm(pfad) in platten_werkstuecke(werkstuecke, treffer.group(1))):
            continue
        ordner.setdefault(treffer.group(1), []).append(eintrag)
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
    """Offene Titel; jede Luecke wirft TreffersucheAusfall, nie eine scheinbar leere Lage.

    Bestehende Werte: LAGE_TICKET_LIMIT=1000 (ticket_sitzung.py), GH_ZEITLIMIT=60 s.
    Eine volle oder unlesbare Liste meldet der Aufrufer als Such-Ausfall, ohne Wiederholung."""
    grund = "Treffersuche ausgefallen"
    try:
        roh = naht.gh("issue", "list", "--state", "open", "--limit", str(limit),
                      "--json", "number,title,parent,subIssuesSummary")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        # Befund 7: der gh-Text kommt schon fertig formuliert an (`ABBRUCH: … Nichts angelegt.`) - sonst
        # stuenden beide Teile doppelt in der Meldung.
        raise TreffersucheAusfall(f"{grund}: {fehlertext_ohne_wiederholung(str(exc)) or type(exc).__name__}") from exc
    try:
        liste = json.loads(roh)
    except (ValueError, TypeError) as exc:
        raise TreffersucheAusfall(f"{grund}: `gh issue list` lieferte kein JSON ({exc}).") from exc
    if not isinstance(liste, list):
        raise TreffersucheAusfall(f"{grund}: `gh issue list` lieferte keine Liste.")
    tickets = []
    for i, t in enumerate(liste, 1):
        if (not isinstance(t, dict) or not isinstance(t.get("number"), int)
                or not isinstance(t.get("title"), str)):
            raise TreffersucheAusfall(f"{grund}: `gh issue list`-Eintrag {i} ohne Nummer oder Titel.")
        eltern = t.get("parent")
        if eltern is not None and not (isinstance(eltern, dict) and isinstance(eltern.get("number"), int)):
            raise TreffersucheAusfall(f"{grund}: Eltern-Feld von #{t['number']} nicht lesbar.")
        summe = t.get("subIssuesSummary")
        if summe is not None and not (isinstance(summe, dict) and isinstance(summe.get("total"), int)):
            raise TreffersucheAusfall(f"{grund}: Unter-Tickets-Feld von #{t['number']} nicht lesbar.")
        summe = summe or {}
        tickets.append({"number": t["number"], "title": t["title"], "parent": eltern,
                        "subIssuesSummary": {"total": summe.get("total", 0),
                                             "completed": summe.get("completed")
                                             if isinstance(summe.get("completed"), int) else 0}})
    if len(liste) >= limit:
        raise TreffersucheAusfall(f"{grund}: `gh issue list` lieferte genau {limit} Tickets (Grenze LAGE_TICKET_LIMIT), die "
                                 "Liste ist unvollständig.")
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


def treffer_zeilen(gruppen, *, gesehen=()):
    """Anzeige der Gruppen (Bauplan E1): je Gruppe bis `ANZEIGE_GRUPPEN` eine Kopfzeile mit Nummer und
    Titel (hoechstens `TITEL_ANZEIGE_MAX` Zeichen) und darunter Initiative, Treffer darunter, gemeinsam
    und Wert; der Rest steht als Nummernliste da, nichts geht verloren. Ein Treffer nennt seinen Weg nach
    oben (`treffer_weg`, Befund 6); `gemeinsam` blendet haeufige Woerter aus (`anzeige_gemeinsam`)."""
    zeilen = []
    for g in gruppen[:ANZEIGE_GRUPPEN]:
        if g["wurzel"] in gesehen:
            zeilen.append(f"  Neue Treffer unter bereits gesehenem #{g['wurzel']}: "
                          + ", ".join(treffer_weg(g, nr) for _, nr in g["treffer"]))
            continue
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
    """E2: Treffer und Such-Ausfall melden, nie andere Abbrueche abfangen.

    --trotz markiert gesehene Treffer. Ohne Eltern-Wahl entsteht ein eigenes Ticket.
    eltern_pruefen und Argument-Pruefungen bleiben beim Aufrufer hart."""
    from ticket_sitzung import LAGE_TICKET_LIMIT
    eigener_weg = args.eigenstaendig or args.eltern_ticket is not None
    if not eigener_weg:
        print("Hinweis: --eltern/--eigenstaendig fehlt; Anlage als eigenes Ticket. "
              "Eltern nachtragen: gh issue edit <neu> --parent <nr>", file=sys.stderr)
    try:
        offene = offene_titel(naht, LAGE_TICKET_LIMIT)
    except TreffersucheAusfall as exc:
        print(str(exc), file=sys.stderr)
        return []
    gruppen = aehnliche_tickets(args.titel, offene)
    treffer = sorted({nr for g in gruppen for _, nr in g["treffer"]})
    angegeben = [int(n) for n in args.trotz.split(",")] if args.trotz else []
    fehlt = [n for n in treffer if n not in angegeben]
    if fehlt:
        # Bereits gesehene Treffer aus jeder Gruppe ausnehmen, auch bei Geschwistern.
        ungesehen = []
        for g in gruppen:
            neu = [(w, n) for w, n in g["treffer"] if n in fehlt]
            if neu:
                ungesehen.append({**g, "treffer": neu})
        print("\n".join(["Ähnliche offene Tickets gefunden (Hinweis, Anlage läuft weiter).",
                         *treffer_zeilen(ungesehen, gesehen=angegeben),
                         "In --trotz fehlt: " + ", ".join(f"#{n}" for n in fehlt),
                         "Eltern nachtragen: gh issue edit <neu> --parent <nr>"]), file=sys.stderr)
    veraltet = [n for n in angegeben if n not in treffer]
    if veraltet:
        print("Hinweis: veraltet: " + ", ".join(f"#{n}" for n in veraltet)
              + " (kein aktueller Treffer; kein Halt)", file=sys.stderr)
    return treffer


class _EintragHerkunft:
    """Vollstaendige Herkunft der gehaltenen Eintraege; unbekannt ist niemals lokal."""

    def __init__(self):
        self._eintraege = {}

    def eintragen(self, eintrag, selektor):
        self._eintraege[id(eintrag)] = (eintrag, selektor)

    def selektor(self, eintrag):
        try:
            original, selektor = self._eintraege[id(eintrag)]
        except KeyError as exc:
            raise Abbruch("Herkunft des Orca-Eintrags unbekannt; nicht als lokal verwendbar") from exc
        assert original is eintrag  # Referenz halten: keine Wiederverwendung einer Objekt-Id.
        return selektor

    def uebernehmen(self, original, kopie):
        self.eintragen(kopie, self.selektor(original))


def _arbeitsbereich_doppel_erlaubt(eintraege):
    """Nur Arbeitsbereiche desselben Nicht-Ticket-Ordners duerfen den Pfad teilen."""
    repo = eintraege[0].get("repoId")
    if not isinstance(repo, str) or not repo:
        return False
    ohne_kennung = 0
    for e in eintraege:
        if e.get("repoId") != repo:
            return False
        kennung = e.get("id")
        if kennung is not None and not isinstance(kennung, str):
            return False
        if not isinstance(kennung, str) or "::workspace:" not in kennung:
            ohne_kennung += 1
        zweig = e.get("branch")
        if zweig is not None and not isinstance(zweig, str):
            return False
        if isinstance(zweig, str) and TICKET_ZWEIG.fullmatch(zweig.removeprefix("refs/heads/")):
            return False
        name = norm(e["path"]).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        if name.isdigit():
            return False
    return ohne_kennung <= 1


def lage_eintraege(naht, bei_luecke, *, spiegel_hinweis=True):
    """Worktree-Eintraege fuer `lage` samt Host-Selektor je Eintrag (nur lesend).

    Ausgelassene Hosts (`hostScope.omittedHostIds`, Normalfall bei gekoppeltem Zweitrechner) brechen
    `lage` nicht mehr ab: ihr Selektor aus `omittedHostSelectors` (z. B. `--environment razer`) laedt
    ihre Liste nach (`orca worktree list <selektor>`); der Sitzungszustand ihrer Ordner wird ueber
    denselben Selektor gefragt. Die nachgeladene Antwort wird voll geprueft (truncated false, Schema
    lesbar); vorhandenes hostScope.hostIds muss genau ["local"] sein, sonst lauter Abbruch
    mit Host-Id (fehlendes hostIds bleibt als aeltere Form erlaubt). Zwei ausgelassene Host-Ids
    mit demselben Selektor brechen erst nach einer zweiten geladenen Liste mit beiden Host-Ids ab.
    Fuehrt die Liste selbst ausgelassene Hosts, ist das die Spiegel-Sicht dieses Rechners (sie
    sieht die anderen Hosts, die sie nicht sieht) - sie wird hingenommen und mit einer Hinweis-Zeile
    auf stderr genannt, weil die Ids je Perspektive verschieden sind. Unlesbarer Selektor, gekuerzte
    oder schema-kaputte Nachlade-Liste: lauter Abbruch mit Host-Id. Pfad-Doppelungen innerhalb
    einer Nachlade-Liste sind nur fuer Arbeitsbereiche mit derselben nichtleeren Text-repoId,
    hoechstens einer Id ohne ::workspace: und ohne Ticket-Zweig oder Ziffern-Ordner erlaubt;
    sonst lauter Abbruch mit Host-Id. Alle Eintraege samt Herkunft bleiben erhalten.
    Gleiche Pfade auf verschiedenen Rechnern sind dagegen erlaubt.
    Ohne nutzbaren Selektor ist ein ausgelassener Host von hier wirklich nicht einsehbar, ebenso ein
    Fremd-Host bei `OrcaAusfall` beim Nachladen; beides wird in der dritten Rueckgabe gemeldet statt
    `lage` abzubrechen (lokaler Orca-Ausfall bleibt harter Abbruch).
    Rueckgabe: (Eintraege, _EintragHerkunft,
    [(Host-Id, Selektor-Text, Grund, Art)]) mit Art `unerreichbar` oder `kein-selektor`.
    Jeder Eintrag hat ausdrueckliche Herkunft (leerer Selektor = lokal); unbekannte Eintraege
    brechen laut ab. Kopien muessen die Herkunft ausdruecklich uebernehmen. Die Zuordnung nutzt
    Objekt-Identitaet, nicht Orcas perspektivabhaengige `hostId` oder Worktree-Id.
    Loesch-/Startpfade nutzen weiter `orca_liste` unveraendert."""
    daten = orca_liste_lokal(naht)
    if daten["truncated"]:
        raise Abbruch(bei_luecke + orca_listen_zahlen(daten))
    omitted = daten["hostScope"]["omittedHostIds"]
    selektoren = _EintragHerkunft()
    for e in daten["worktrees"]:
        selektoren.eintragen(e, ())
    if not omitted:
        return daten["worktrees"], selektoren, []
    eintraege, nicht_eingesehen = list(daten["worktrees"]), []
    roh = daten["hostScope"].get("omittedHostSelectors")
    fuer = {}
    host_je_selektor = {}
    for s in roh if isinstance(roh, list) else []:
        if isinstance(s, dict) and isinstance(s.get("hostId"), str):
            fuer[s["hostId"]] = s.get("selector")
    for host in omitted:
        text = fuer.get(host)
        umgebung = selektor_umgebung(text)
        if text is not None and umgebung is None:
            # Audit d614afe8b1dc: ein vorhandener, aber unlesbarer Selektor ist kein stiller
            # "kein-selektor"-Fall - die Nachlade-Basis ist beschädigt und bricht laut ab.
            raise Abbruch(f"{bei_luecke}: Unlesbarer Selektor von Host {host}: {text!r}")
        if umgebung is None:
            # #867: am mini nennt Orca die beiden anderen Rechner ohne Selektor - von hier sind sie
            # wirklich nicht einsehbar. Wie ein unerreichbarer Host: nur dieser Teil der Lage fehlt.
            nicht_eingesehen.append((host, text, f"omittedHostSelectors: {text!r}", "kein-selektor"))
            continue
        sel = ("--environment", umgebung)
        try:
            fremd = naht.orca("worktree", "list", *sel)
        except OrcaAusfall as exc:
            nicht_eingesehen.append((host, text, str(exc), "unerreichbar"))
            continue
        if sel in host_je_selektor:
            raise Abbruch(f"{bei_luecke}: Hosts {host_je_selektor[sel]} und {host} fuehren "
                          f"denselben Selektor {text}; Zuordnung nicht eindeutig")
        host_je_selektor[sel] = host
        scope = fremd.get("hostScope") if isinstance(fremd, dict) else None
        if (not isinstance(fremd, dict) or fremd.get("truncated") is not False
                or not isinstance(scope, dict) or not isinstance(fremd.get("worktrees"), list)
                or not isinstance(scope.get("omittedHostIds"), list)):
            raise Abbruch(f"{bei_luecke}: Nachlade-Liste von Host {host} ({text}) gekuerzt oder "
                          "unvollstaendig" + (orca_listen_zahlen(fremd) if isinstance(fremd, dict)
                                               and fremd.get("truncated") else ""))
        if "hostIds" in scope and scope["hostIds"] != ["local"]:
            raise Abbruch(f"{bei_luecke}: Nachlade-Liste von Host {host} ({text}): "
                          "hostScope.hostIds ist nicht genau ['local']; "
                          "Liste nicht auf den gefragten Rechner begrenzt")
        spiegel = scope["omittedHostIds"]
        if spiegel and spiegel_hinweis:
            print(f"Hinweis: Host {host} ({text}) fuehrt ausgelassene Hosts "
                  f"{', '.join(str(h) for h in spiegel)}; als Spiegel-Sicht hingenommen",
                  file=sys.stderr)
        fremd = {**fremd, "worktrees": _ohne_umgezogene_fern(naht, fremd["worktrees"], sel)}
        pfade = {}
        for e in fremd["worktrees"]:
            pfad = norm(e["path"]) if isinstance(e, dict) and isinstance(e.get("path"), str) else None
            if pfad is None:
                raise Abbruch(f"{bei_luecke}: Eintrag ohne Pfad in der Liste von Host {host}")
            pfade.setdefault(pfad, []).append(e)
            selektoren.eintragen(e, sel)
        for gruppe in pfade.values():
            if len(gruppe) > 1 and not _arbeitsbereich_doppel_erlaubt(gruppe):
                raise Abbruch(f"{bei_luecke}: Pfad {gruppe[-1]['path']} steht doppelt in der Liste von Host "
                              f"{host}; Zuordnung nicht eindeutig")
        eintraege += fremd["worktrees"]
    return eintraege, selektoren, nicht_eingesehen


# 60 min: Plan W-FD-4, BAUCH nach gemessenem Host-Fehler (12,9 s).
# Folge: bis zum Ablauf keine Abnahme bei fehlendem Ordner, auch wenn der Host schon zurueck ist.
MARKEN_AUSFALL_S = 60 * 60
# 20 s: Router W-FD-6; Messung 2026-12-19: razer scheitert nach 12,9 s,
# hans-mini antwortet in 1,0 s. Abstand erhaelt den echten Fehlertext.
# Ablauf = OrcaAusfall, Ausfall-Merker 60 min, nichts abnehmen;
# Meldung nennt Rechner und Zeitgrenze. Fremd-Markenlisten und TicketOrdnerSuche
# verwenden diese Grenze; bei auf gilt der Rechner danach als nicht einsehbar.
# Keine Grenze fuer lokale Listen/lage.
MARKEN_FREMD_ZEIT_S = 20
MARKEN_AUSFALL_DATEI = "marken_host_ausfall.json"


class _MarkenListen:
    """Nur Listen-Grenze um lage_eintraege; dessen unveraenderter Weg bleibt fuer lage erhalten."""

    def __init__(self, naht):
        import ablage_zustand
        self.naht = naht
        self.ausfaelle = ablage_zustand.lies(MARKEN_AUSFALL_DATEI)
        self.uebersprungen = set()
        self.neu_ausgefallen = set()

    def orca(self, *args):
        import ablage_zustand
        if len(args) == 2:
            return self.naht.orca(*args)  # lokal nie aus einem alten Schnappschuss
        umgebung = args[-1]
        jetzt = time.time()
        seit = self.ausfaelle.get(umgebung)
        if isinstance(seit, (int, float)) and 0 <= jetzt - seit < MARKEN_AUSFALL_S:
            self.uebersprungen.add(umgebung)
            raise OrcaAusfall(f"Ausfall-Merker fuer {umgebung} (60 min)")
        try:
            return self.naht.orca(*args, zeit=MARKEN_FREMD_ZEIT_S)
        except OrcaAusfall:
            if args[0] == "repo":
                raise           # nur der Zusatz-Aufruf zum Filtern: der Rechner hat seine Liste geliefert
            self.neu_ausgefallen.add(umgebung)
            self.ausfaelle[umgebung] = jetzt
            ablage_zustand.aendere(MARKEN_AUSFALL_DATEI,
                                   lambda d: {**d, umgebung: jetzt})
            raise


def _marken_ordnersicht(listen):
    """Frische Vollsicht: Steuer-Ordner, defekte Eintraege je Ticket, nicht gelesene Hosts."""
    eintraege, selektoren, luecken = lage_eintraege(
        listen, "Orca-Liste unvollstaendig; Marken-Abgleich abgebrochen", spiegel_hinweis=False)
    # Numerische Steuer-Ordner bleiben auch bei Detached HEAD oder fremdem Zweig sichtbar.
    # Nur hier ergaenzen; lage/ticket_ordner behalten ihren Vertrag und Werkstueck-Filter.
    zuordnung, fremde_zweige = [], {}
    for e in eintraege:
        original = e
        name = e["path"].replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        zweig = e.get("branch")
        if re.fullmatch(r"[0-9]+", name):
            treffer = TICKET_ZWEIG.fullmatch(zweig.removeprefix("refs/heads/")) if isinstance(zweig, str) else None
            if zweig is not None and (treffer is None or treffer.group(1) != name):
                fremde_zweige[id(e)] = zweig
                # Der ausgecheckte Ticket-Zweig bleibt ebenfalls Eigentuemer dieses
                # uneindeutigen Ordners; keine Marke einer der beiden Nummern aendern.
                if treffer is not None:
                    zuordnung.append(e)
                e = dict(e, branch=f"ticket/{name}-fremdzweig")
            elif zweig is None:
                e = dict(e, branch=f"ticket/{name}-detached")
        if e is not original:
            selektoren.uebernehmen(original, e)
            if id(original) in fremde_zweige:
                fremde_zweige[id(e)] = fremde_zweige[id(original)]
        zuordnung.append(e)
    ordner = _ticket_eintraege(zuordnung, listen.naht.werkstuecke, selektoren)
    steht, defekt, fremdzweig = set(), {}, {}
    for nr, funde in ordner.items():
        for eintrag in funde:
            sel = selektoren.selektor(eintrag)
            host = sel[-1] if sel else "lokal"
            fehlt = eintrag.get("prunable") is True if sel else not os.path.lexists(eintrag["path"])
            if fehlt:
                defekt.setdefault(nr, []).append(host)
            elif id(eintrag) in fremde_zweige:
                fremdzweig.setdefault(nr, []).append(f"Host {host}: {fremde_zweige[id(eintrag)]}")
            else:
                steht.add(nr)
    return steht, defekt, luecken, fremdzweig


def marken_abgleich(naht, wirken=False, *, kurz=False):
    """W-FD-4: laeuft aus Ordnern; nie Sitzungen lesen oder fremde Marken bei Unklarheit abnehmen.

    Jede Korrektur hat Gegenlesung und frische Listen direkt vorher und nachher.
    Setzen benutzt denselben zustandsgeprueften Pfad wie auf/start/ruhen; fehlt danach
    der Ordner bei unklarer Sicht, wird nur die eigene Setzung zurueckgenommen.
    Rueckgabe wie lage: (Zeilen, Host-Warnungen); keine Mengen-Grenze fuer Korrekturen.
    kurz unterdrueckt nur ok und initial unklare Tickets ohne laeuft im Board-Nachzug.
    """
    from ticket_sitzung import (LABEL_LAEUFT, LAGE_TICKET_LIMIT,
                               _laeuft_aendern_geprueft, laeuft_setzen_geprueft)
    listen = _MarkenListen(naht)
    sicht = _marken_ordnersicht(listen)
    tickets = offene_tickets(naht, LAGE_TICKET_LIMIT)
    zeilen, warnungen = [], []
    unklar_je_host = {}

    def bewerten(nr, stand):
        steht, defekt, luecken, fremdzweig = stand
        for h, t, g, art in luecken:
            unklar_je_host.setdefault(h, (t, art, set()))
            text = f"WARNUNG: {nicht_eingesehen_text(h, t, art)}: {g}; Marken-Liste unvollstaendig"
            umgebung = selektor_umgebung(t)
            bekannt = umgebung in listen.uebersprungen and umgebung not in listen.neu_ausgefallen
            if text not in warnungen and not (kurz and bekannt):
                warnungen.append(text)
        if nr in defekt:
            return "defekt", "Eintrag ohne Ordner (Host " + ", ".join(defekt[nr]) + ")"
        if nr in fremdzweig:
            return "fremdzweig", "Ordner mit fremdem Zweig (" + "; ".join(fremdzweig[nr]) + ")"
        if nr in steht:
            return "steht", ""
        if luecken:
            if nr:
                for h, t, _g, art in luecken:
                    unklar_je_host[h][2].add(nr)
            return "unklar", "unklar (" + "; ".join(
                nicht_eingesehen_text(h, t, art) for h, t, _g, art in luecken) + ")"
        return "leer", ""

    # Auch ohne offene Tickets muessen Host-Ausfaelle den Exit-Code bestimmen.
    bewerten("", sicht)
    fehlerfolge = 0  # Reissleine W-FD-6: zwei aufeinanderfolgende Ticket-Fehler, keine Wiederholung.
    for nummer, marken in sorted(tickets):
        nr = str(nummer)
        hat = anfangsmarke = LABEL_LAEUFT in marken
        zustand, grund = bewerten(nr, sicht)
        if zustand in ("defekt", "unklar", "fremdzweig"):
            fehlerfolge = 0
            nur_bekannte = all(selektor_umgebung(t) in listen.uebersprungen
                               and selektor_umgebung(t) not in listen.neu_ausgefallen
                               for _h, t, _g, _art in sicht[2])
            if not kurz or zustand in ("defekt", "fremdzweig") or (hat and not nur_bekannte):
                zeilen.append(f"#{nr}: {grund}")
            continue
        soll = zustand == "steht"
        if hat == soll:
            fehlerfolge = 0
            if not kurz:
                zeilen.append(f"#{nr}: ok")
            continue
        if not wirken:
            zeilen.append(f"Ordner ohne laeuft: #{nr}" if soll else f"laeuft ohne Ordner: #{nr}")
            continue
        ruecknahmen = {True: 0, False: 0}
        letzte_richtung = None

        def gh_mit_spur(*args):
            antwort = naht.gh(*args)
            if args[:2] == ("issue", "edit"):
                richtung = "gesetzt" if "--add-label" in args else "abgenommen"
                # Sofort festhalten, auch wenn Gegenlesung/Zustand/Ordner-Liste danach ausfaellt.
                zeilen.append(f"#{nr}: laeuft {richtung} (Edit ausgefuehrt; Gegenlesung folgt)")
            return antwort

        try:
            while hat != soll:
                # In beiden Richtungen nie auf Grundlage des Vergleichs-Schnappschusses editieren.
                zustand, grund = bewerten(nr, _marken_ordnersicht(listen))
                if zustand in ("defekt", "unklar", "fremdzweig"):
                    zeilen.append(f"#{nr}: {grund}; keine weitere Korrektur")
                    break
                if (zustand == "steht") != soll:
                    zeilen.append(f"#{nr}: Ordnerlage inzwischen geaendert; keine weitere Korrektur")
                    break
                if letzte_richtung is not None:
                    ruecknahmen[letzte_richtung] += 1
                if soll:
                    hat = laeuft_setzen_geprueft(nr, gh=gh_mit_spur)
                    if not hat:
                        zeilen.append(f"#{nr}: inzwischen geschlossen; laeuft wieder abgenommen")
                        break
                    zeilen[-1] = f"#{nr}: laeuft " + ("wieder gesetzt" if letzte_richtung is False else "gesetzt")
                else:
                    _laeuft_aendern_geprueft(nr, False, gh_mit_spur)
                    hat = False
                    zeilen[-1] = f"#{nr}: laeuft abgenommen"
                letzte_richtung = soll
                zustand, grund = bewerten(nr, _marken_ordnersicht(listen))
                if zustand in ("defekt", "unklar", "fremdzweig"):
                    zeilen.append(f"#{nr}: {grund}; keine weitere Korrektur")
                    if zustand == "unklar" and letzte_richtung is True and not anfangsmarke:
                        # Wiederherstellen einer anfangs vorhandenen Marke ist kein eigener
                        # Neueingriff: bei Unklarheit nur erstmals selbst gesetzte abnehmen.
                        _laeuft_aendern_geprueft(nr, False, gh_mit_spur)
                        hat = False
                        zeilen[-1] = f"#{nr}: laeuft abgenommen (eigene Setzung zurueckgenommen; {grund})"
                    break
                soll = zustand == "steht"
                if 2 in ruecknahmen.values():
                    zeilen.append(f"WARNUNG: #{nr}: Ping-Pong; dieselbe Korrektur zweimal "
                                  "rueckgaengig gemacht; keine weitere Korrektur in diesem Lauf")
                    break
        except (Exception, SystemExit) as exc:  # Ticket-Grenze: bereits erfolgte Edits bleiben sichtbar.
            warnungen.append(f"WARNUNG: #{nr}: Laeuft-Nachzug fehlgeschlagen: {exc}")
            fehlerfolge += 1
            if fehlerfolge > 1:
                warnungen.append("WARNUNG: Laeuft-Nachzug abgebrochen: Fehler an zwei Tickets "
                                  "hintereinander; keine Wiederholung.")
                break
        else:
            fehlerfolge = 0
    sammel = []
    for host, (selektor, art, nummern) in unklar_je_host.items():
        name = selektor_umgebung(selektor) or host
        grund = "nicht eingesehen (kein nutzbarer Selektor)" if art == "kein-selektor" else "nicht erreichbar"
        sammel.append(f"{name} {grund}, {len(nummern)} Tickets unklar")
    return sammel + zeilen, warnungen


def nicht_eingesehen_text(host, selektor, art):
    """Textbaustein fuer ein Ticket ohne Ordner, wenn ein Fremd-Host von hier nicht einsehbar war:
    ohne nutzbaren Selektor `nicht eingesehen`, bei Orca-Ausfall `nicht erreichbar` (#867)."""
    if art == "kein-selektor":
        return f"Host {host} nicht eingesehen (kein nutzbarer Selektor)"
    return f"Host {host} ({selektor}) nicht erreichbar"


# Auftrag #5325: hoechstens 200 Zeichen Fehlertext in der Ticket-Zeile (inklusive Ellipse).
# Der volle Fremd-Fehler bleibt ausschliesslich in der Warnung auf stderr.
LAGE_FEHLER_ZEICHEN = 200


def _lage_fehler_kurz(text):
    text = " ".join(text.split())
    return text if len(text) <= LAGE_FEHLER_ZEICHEN else text[:LAGE_FEHLER_ZEICHEN - 1] + "…"


def lage(naht):
    """`lage` (E7.11e): je offenem Ticket eine Zeile Nummer · Zustand · Meldungs-Marke, verbunden mit
    der Ticket-Marke `laeuft`. Nur lesend: `orca worktree list`, je Ordner `orca agent list`/
    `orca agent show`, `gh issue list`. Ein lokaler Orca-Ausfall bricht den Lauf mit
    "Orca nicht erreichbar: <Grund>" ab (nie eine leere Liste). Ein OrcaAusfall bei agent list/show
    eines fremden Ordners zeigt "unbekannt" mit Rechner und kurzem einzeiligem Grund,
    WARNUNG mit vollem Grund, Exit EXIT_LAGE_UNVOLLSTAENDIG beim Aufrufer samt UNVOLLSTAENDIG-Zeilen.
    remote_runtime_unavailable sperrt weitere Abfragen desselben Selektors
    nur in diesem Lauf; eine Warnung sammelt dessen Ticket-Nummern. Andere Fehler und unlesbare
    Felder betreffen weiter nur ihr Ticket.

    Rueckgabe: (Zeilen, Warnungen). Ist ein Fremd-Host nicht erreichbar oder ohne nutzbaren Selektor,
    steht jedes Ticket ohne Ordner in der zusammengefuehrten Liste als `unbekannt (Host ... nicht
    erreichbar/nicht eingesehen ...)`; die Warnungen nennen Host und Grund (der Aufrufer meldet sie und
    setzt Exit-Code `EXIT_LAGE_UNVOLLSTAENDIG`)."""
    from ticket_sitzung import LABEL_LAEUFT, LAGE_TICKET_LIMIT
    eintraege, selektoren, nicht_eingesehen = lage_eintraege(
        naht, "Orca-Liste unvollständig; die Lage je Ticket wäre unvollständig")
    ordner = _ticket_eintraege(eintraege, naht.werkstuecke, selektoren)
    tickets = offene_tickets(naht, LAGE_TICKET_LIMIT)
    zeilen = []
    warnungen = [f"WARNUNG: {nicht_eingesehen_text(h, t, art)}: {g}; Lage unvollstaendig"
                 for h, t, g, art in nicht_eingesehen]
    fremd_unbekannt = "unbekannt (" + "; ".join(
        nicht_eingesehen_text(h, t, art) for h, t, _g, art in nicht_eingesehen
    ) + "; Ordner kann dort liegen)"
    ausgefallen = {}  # Selektor -> (voller Fehlertext, betroffene Ticket-Nummern), nur dieser Lauf.
    for nr, marken in sorted(tickets):
        hat_marke = LABEL_LAEUFT in marken
        funde = ordner.get(str(nr), [])
        eintrag = (funde[0]["path"] if len(funde) == 1 else
                   [e["path"] for e in funde] if funde else None)
        if eintrag is None and nicht_eingesehen:
            zeilen.append(f"#{nr} · {fremd_unbekannt} · -")
            continue
        selektor = selektoren.selektor(funde[0]) if len(funde) == 1 else ()
        if selektor in ausgefallen:
            grund, nummern = ausgefallen[selektor]
            nummern.append(nr)
            zustand, marke = f"unbekannt (Host {selektor[-1]}: {_lage_fehler_kurz(grund)})", "-"
        else:
            try:
                zustand, marke = lage_eines(naht, eintrag, selektor) if selektor else lage_eines(naht, eintrag)
            except OrcaAusfall as exc:
                if not selektor:
                    raise
                host, grund = selektor[-1], str(exc)
                zustand, marke = f"unbekannt (Host {host}: {_lage_fehler_kurz(grund)})", "-"
                if orca_fehler_code(grund) == "remote_runtime_unavailable":
                    ausgefallen[selektor] = (grund, [nr])
                else:
                    warnungen.append(f"WARNUNG: Host {host}, Ticket #{nr}: {grund}; Lage unvollstaendig")
            else:
                if selektor and zustand.startswith("unbekannt ("):
                    kurz = _lage_fehler_kurz(zustand)
                    # Mit Selektor liegt genau ein Fremdordner vor. Nur eine leere
                    # Sitzungsliste ist dann ein regulaerer unbekannt-Zustand, kein Lesefehler.
                    if zustand != "unbekannt (keine Sitzung gelistet)":
                        warnungen.append(f"WARNUNG: Host {selektor[-1]}, Ticket #{nr}: "
                                         f"{zustand}; Lage unvollstaendig")
                    zustand = kurz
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
    for selektor, (grund, nummern) in ausgefallen.items():
        tickets_text = ", ".join(f"#{nr}" for nr in nummern)
        warnungen.append(f"WARNUNG: Host {selektor[-1]}, Ticket {tickets_text}: "
                         f"{grund}; Lage unvollstaendig")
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
    from ticket_sitzung import PAPIER_PROJEKT, WERKZEUG_PROJEKT, _ist_reserviert
    if _ist_reserviert(projekt, WERKZEUG_PROJEKT):
        # W-KSBAU-6 B'1.3 (Festlegung c): bei `ks-bau`-Tickets sind Werkzeug und Werkstueck derselbe Ordner;
        # kein dritter Ordner `<Ablage>/ks-bau/<nr>`, auch nicht mit `pruefen`.
        return steuer.pfad
    rolle = "papier" if _ist_reserviert(projekt, PAPIER_PROJEKT) else "werkstueck"
    haupt = naht.grundkopie_pfad(projekt)
    eintraege = orca_eintraege(
        naht, "Orca-Liste unvollstaendig; Werkstueck nicht pruefbar", lokaler_pfad=steuer.pfad)
    eltern = eintrag_finden(eintraege, steuer.pfad)
    if eltern is None:
        raise Abbruch(f"Steuer-Ordner {steuer.pfad} ohne Orca-Eintrag; kein Werkstueck angelegt")
    funde = werkstuecke_finden(naht, steuer, eintraege, rolle=rolle)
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
                    starter_behalten=False, starter_ticket=None, eltern_nachsetzen=False,
                    ordner_eltern=None, ordner_suche=None, erreichbare_rolle_setzen=False, vor_launch=None,
                    eltern_fehler=None, ordner_vorige=None):
    """Schritte (3) bis (5) aus `auf`, gemeinsam mit `neustart` genutzt (E7.11h).

    Herausgeloest, nicht kopiert: `auf` und `neustart` laufen nach demselben Kern (Auftrag.md samt
    Starter-Zeilen, Sitzungs-Pruefung, Marke `laeuft`, Board). `angelegt` ist
    die Herkunft des Ordners fuer die Ausgabe. `eltern_nachsetzen` erlaubt nur bei lokalem `auf`
    auf einem Bestandsordner ohne laufende Sitzung die belegte Eltern-Ergaenzung; `neustart`
    behaelt die Vorgabe False. `ignorieren` nennt Sitzungs-Ids, die als nicht
    erreichbar gelten - beim Neustart der Ziel-Chat und eingetragene Alt-Chats mit frischem
    done (E7.11h 5d); bei `auf` leer. `erreichbare_rolle_setzen` erlaubt ausschliesslich
    `auf --ohne-start` die Rollen-Schreibung bei erreichbarer Sitzung, nie `neustart`.
    Rueckgabe: (Stand/Abbruchtext, Warnungen, startbereit).
    """
    datei = Path(ordner) / "Auftrag.md"
    try:
        alt_text = datei.read_text(encoding="utf-8") if datei.is_file() else ""
    except UnicodeDecodeError:
        # auftrag_offen repariert unlesbare Auftraege durch Neuschreiben wie vor V-1.
        alt_text = ""
    starter_zeilen = ([z for z in alt_text.splitlines(keepends=True)
                       if z.startswith(("Starter:", "Starter-Ticket:"))] if starter_behalten else [])
    import nachzug
    planer_alt = (nachzug._planer_steuerzeilen(nachzug._steuertext(alt_text))[0]
                  if "## Erster Schritt\n" in alt_text.replace("\r\n", "\n") else [])
    if datei.is_file() and not rolle_angegeben:
        alt_rolle = naht.rolle(ordner)
        if alt_rolle is not None:
            rolle = alt_rolle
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
                # Maschinenlesbarer Beleg fuer den Koordinator von auf --rechner.
                # Nur die ausdrueckliche Rolle aendern, nie Auftrag/Starter nachholen oder starten.
                # Der Koordinator prueft den Rollen-Beleg vor dem Nachhaengen der Kinder.
                beleg = {"ordner": str(ordner), "sitzungen": gefunden}
                rollen_stand = ""
                if erreichbare_rolle_setzen and rolle_angegeben:
                    try:
                        if not datei.is_file():
                            raise Abbruch("Auftrag.md fehlt")
                        if naht.auftrag_offen(ordner, nr):
                            raise Abbruch("Auftrag.md ist unvollständig")
                        naht.rolle_setzen(ordner, nr, rolle)
                    except (Abbruch, OSError, ValueError) as exc:
                        beleg["rolle"] = None
                        beleg["rolle_fehler"] = str(exc)
                        rollen_stand = f"; Rolle nicht gesetzt: {exc}"
                    else:
                        beleg["rolle"] = rolle
                        rollen_stand = "; Rolle gesetzt, Auftrag.md blieb sonst unverändert"
                        warnungen.extend(_planer_label_angleichen(naht, nr, rolle))
                print("KS_AUF_ERREICHBAR " + json.dumps(beleg))
                raise Abbruch(f"#{nr}: Ordner {ordner} · {gefunden}{rollen_stand}; nichts gestartet")
        if vor_launch is not None:
            if not worker:
                laufend, beendet = sitzungen_teilen(naht, ordner, ignorieren)
                if laufend:
                    gefunden = ", ".join(
                        f"Sitzung {a.get('orcaSessionId')} ist erreichbar ({a.get('state')})"
                        for a in laufend)
                    rollen_stand = ""
                    if rolle_angegeben:
                        if not datei.is_file():
                            rollen_stand = " · Rolle nicht gesetzt: Auftrag.md fehlt"
                        elif naht.auftrag_offen(ordner, nr):
                            rollen_stand = " · Rolle nicht gesetzt: Auftrag.md ist unvollständig"
                        else:
                            naht.rolle_setzen(ordner, nr, rolle)
                            rollen_stand = " · Rolle gesetzt, Auftrag.md blieb sonst unverändert"
                            warnungen.extend(_planer_label_angleichen(naht, nr, rolle))
                    return f"#{nr}: Ordner {ordner}{rollen_stand} · {gefunden}; nichts gestartet", warnungen, False
            # Ort-Sperre: nach Sitzungslesung, vor Papier/Auftrag/Starter/Marke/Board.
            vor_launch(stand, warnungen, True)
        from ticket_sitzung import PAPIER_PROJEKT, _papier_abschnitt
        papier = None
        if weg_erkennen(naht, nr, ordner) == "ks-bau":      # B'7.3b (V8): ein Alt-Ordner bekommt kein Papier-Werkstueck
            stand = f"{ordner_stand} ({ordner}); Papier-Anlage unklar; nichts wird geloescht"
            papier = werkstueck_starten(naht, PAPIER_PROJEKT, Ziel(Path(ordner), zweig))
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
                # Auch ein Abbruch der Auftrag-Schreibung darf den alten Beleg nicht verlieren.
                if planer_alt:
                    text = datei.read_text(encoding="utf-8")
                    if not nachzug._planer_steuerzeilen(nachzug._steuertext(text))[0]:
                        datei.write_text(text.rstrip("\n") + "\n" + "\n".join(planer_alt) + "\n", encoding="utf-8")
            stand = f"{ordner_stand}, Auftrag.md geschrieben"
        if papier is not None:
            naht.werkstueck_eintragen(ordner, issue, PAPIER_PROJEKT, papier,
                                     titel="Papier", textblock=_papier_abschnitt(nr, zweig, papier))
            stand += f", Papier {papier} eingetragen"
        if werkstueck is not None:
            naht.werkstueck_eintragen(ordner, issue, projekt, werkstueck)
            stand += f", Werkstueck {werkstueck} eingetragen"
        # Beim Neuschreiben und beim Werkstueck-Nachzug darf eine belegte lokale Zeile nicht verloren gehen.
        text = datei.read_text(encoding="utf-8")
        if planer_alt and not nachzug._planer_steuerzeilen(nachzug._steuertext(text))[0]:
            datei.write_text(text.rstrip("\n") + "\n" + "\n".join(planer_alt) + "\n", encoding="utf-8")
        wirksame_rolle = naht.rolle(ordner)
        starter_nr, starter_rolle = None, None
        # Beim normalen auf/neustart bleibt die historische Starter-Reihenfolge erhalten.
        if not starter_behalten:
            naht.starter_setzen(datei, sitzung)
            stand += ", Starter-Zeile gesetzt"
        # E7.11k: die Nummer des Starters fuer `wieder`. Bei vorhandenem Ordner ohne `--titel` ist
        # der Selektor noch offen und wird nur dafuer lesend bestimmt - kein neuer Start-Abbruch.
        if starter_behalten:
            stand += ", Starter-Zeilen des urspruenglichen Starters unveraendert"
        elif worker:
            # GL-31/V-1: Starter-Nummer vom Haupt-PC fuer den Altweg ohne Planer;
            # die gesonderte Zuständigkeit wird aus dem Issue gelesen.
            naht.starter_ticket_setzen(datei, starter_ticket)
            meldeweg_setzen(datei, "kommentar")
        else:
            meldeweg_setzen(datei, None)
            starter_nr, grund = None, None
            try:
                selektor = eltern or eltern_selektor(naht, sitzung, folge="Starter-Nummer nicht bestimmbar")
                starter_nr, grund = starter_nummer(selektor)
                starter_rolle = starter_rolle_lesen(naht, selektor)
            except Abbruch as exc:
                grund = str(exc)
            naht.starter_ticket_setzen(datei, starter_nr)
            if grund is not None:
                warnungen.append(f"Starter-Ticket nicht eingetragen: {grund}")
        warnungen.extend(planer_zuordnen(
            naht, nr, ordner=ordner, rolle=wirksame_rolle, rolle_angegeben=rolle_angegeben,
            starter=starter_nr, starter_rolle=starter_rolle, worker=worker,
            starter_behalten=starter_behalten))
        if not worker and vor_launch is None:
            laufend, beendet = sitzungen_teilen(naht, ordner, ignorieren)                   # (4)
        if laufend:
            return nichts_gestartet_text(nr, ordner, stand, laufend), warnungen, False
        if eltern_nachsetzen and not worker and not angelegt:
            # Orca-Grenze: fehlende Eltern nur beim echten Wiederholungs-Start ergaenzen.
            # Ein vorhandener Verweis (auch crossStoreLineage) wird nicht ueberschrieben, ausser er
            # zeigt auf einen Vorfahren-Ordner ueber dem Ziel (#6593).
            # Erst das Ergebnis einer erfolgreichen Wahl darf ein Reparatur-Ziel sein.
            selektor = None
            ziel = ("--worktree", f"path:{ordner}")

            def warnung(grund):
                if selektor is None:
                    grund = str(grund).encode("ascii", errors="backslashreplace").decode("ascii")
                    warnungen.append(
                        f"Eltern-Ziel nicht bestimmbar ({grund}); "
                        "vorhandener Verweis unveraendert; nichts gesetzt")
                    return
                handgriff = subprocess.list2cmdline([
                    "orca", "worktree", "set", *ziel, "--parent-worktree", selektor, "--json"])
                warnungen.append(f"Kind nicht eingehaengt ({ordner}): {grund}. Handgriff: {handgriff}")

            try:
                # Vorhandene und fehlende Verweise brauchen dieselbe belegte Soll-Wahl.
                vorige = None
                if ordner_eltern is not None:
                    selektor = ordner_eltern(ordner, warnungen)
                    if ordner_vorige is not None:
                        vorige = ordner_vorige(warnungen)
                else:
                    selektor = eltern or eltern_selektor(
                        naht, sitzung, folge="Kind wird nicht eingehaengt; Start laeuft weiter")
                # Ohne belegtes Soll-Ziel weder setzen noch als fremd bewerten.
                if selektor is not None:
                    eltern_umgebung = None
                    if isinstance(selektor, tuple):
                        eltern_umgebung, eintrag = selektor
                        selektor = "id:" + eintrag["id"]
                    status, freigabe = [], []
                    meldung = kind_einhaengen(naht, None, ordner, selektor, vorige=vorige,
                                             eltern_umgebung=eltern_umgebung, ergebnis=status,
                                             handgriff_freigabe=freigabe, suche=ordner_suche)
                    if meldung:
                        if eltern_fehler is not None:
                            meldung = eltern_fehler(meldung, status[0], freigabe[0])
                        if meldung:
                            warnungen.append(meldung)
                    elif status == ["gesetzt"]:
                        stand += f", Eltern nachgesetzt: {selektor}, geprueft"
            except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
                warnung(f"Eltern-Verweis nicht belegt: {exc}")
        if beendet:
            alten = ", ".join(f"{a.get('orcaSessionId')} ({a.get('state')})" for a in beendet)
            stand += f", alte Sitzung {alten} beendet und geschlossen"
        # KO-4a: Ticket zuerst; ein kaputtes Auftragsziel verliert keine Ticket-Funde.
        hinweise = []
        try:
            import ereignis
            from ticket_sitzung import _ziel_text, GH_ZEITLIMIT
            # Wert/Quelle: GH_ZEITLIMIT (derzeit 60 s) aus ticket_sitzung.
            # Folge: nur der erste haengende Abruf wartet; Ticket und Ziel teilen den Fehler.
            nachschlag = ereignis.ereignis_nachschlag(nr, zeitlimit=GH_ZEITLIMIT)
            ticket_funde = collections.Counter()
            ticket_geprueft = False
            try:
                body = issue['body']
                if body is None:  # GitHub erlaubt nullable body.
                    body = ''
                funde = ereignis.etiketten_pruefen(body, nachschlagen=nachschlag)
                ticket_zeilen = [z.rstrip('\r') for z in body.split('\n')]
                ticket_funde = collections.Counter(
                    (f['etikett'], ticket_zeilen[f['zeile'] - 1], f['fehlend']) for f in funde)
                for fund in funde:
                    hinweis = ereignis.etikett_hinweis(fund, f'Ticket #{nr}')
                    hinweise.append(hinweis)
                    warnungen.append(hinweis)
                ticket_geprueft = True
            except (Exception, SystemExit) as exc:
                # Ticket-Grenze: Ziel bleibt unabhaengig pruefbar, auch ohne body.
                try:
                    grund = str(exc)
                except Exception:
                    grund = type(exc).__name__
                warnungen.append('Etikett-Prüfung nicht gelaufen: ' + ' '.join(grund.splitlines()))
            try:
                auftrag = datei.read_text(encoding='utf-8')
                ziel_kopf = re.search(r'(?m)^## Ziel[ \t]*$', auftrag)
                if ziel_kopf is None:
                    raise ValueError('Auftrag.md: Abschnitt Ziel fehlt')
                # Nur die erzeugte Verweis-Zeile begrenzt das Ziel; "Kontext" darf
                # eine Ueberschrift im Ticket-Text sein. Der Rahmen ist kein Beleg.
                verweis = re.search(
                    r'(?m)^\(Ticket #' + re.escape(str(nr)) + r' · ' +
                    re.escape(issue['url']) + r'\)[ \t]*$', auftrag[ziel_kopf.end():])
                if verweis is None:
                    raise ValueError('Auftrag.md: Ziel-Verweis-Zeile fehlt')
                ziel = auftrag[ziel_kopf.end():ziel_kopf.end() + verweis.start()]
                # Exakte erzeugte Kopie ist schon geprueft. Bei Aenderung werden
                # volle Zeilen verglichen, nie die gekuerzten Anzeige-Ausschnitte.
                if not ticket_geprueft or ziel.strip() != _ziel_text(body):
                    ziel_zeilen = [z.rstrip('\r') for z in ziel.split('\n')]
                    versatz = auftrag.count('\n', 0, ziel_kopf.end())
                    for fund in ereignis.etiketten_pruefen(ziel, nachschlagen=nachschlag):
                        kennung = (fund['etikett'], ziel_zeilen[fund['zeile'] - 1], fund['fehlend'])
                        if ticket_funde[kennung]:
                            ticket_funde[kennung] -= 1
                            continue
                        fund = {**fund, 'zeile': fund['zeile'] + versatz}
                        hinweis = ereignis.etikett_hinweis(fund, 'Auftrag.md Ziel')
                        hinweise.append(hinweis)
                        warnungen.append(hinweis)
            except (Exception, SystemExit) as exc:
                # Dateigrenze: nur der Ziel-Teil ist ausgefallen, Ticket bleibt stehen.
                try:
                    grund = str(exc)
                except Exception:
                    grund = type(exc).__name__
                warnungen.append('Etikett-Prüfung Auftrag.md Ziel nicht gelaufen: ' + ' '.join(grund.splitlines()))
        except (Exception, SystemExit) as exc:
            # Jeder Prueffehler ist laut, aber niemals eine Start-Sperre.
            try:
                grund = str(exc)
            except Exception:
                grund = type(exc).__name__
            warnungen.append('Etikett-Prüfung nicht gelaufen: ' + ' '.join(grund.splitlines()))
        if hinweise:
            stand += f', Etiketten ohne Beleg: {len(hinweise)}'
        meldung = naht.marke_setzen(nr)                                                    # (5) Einwand 1
        if meldung:
            raise Abbruch(f"Marke laeuft nicht gesetzt: {meldung}")
        stand += ", Marke laeuft gesetzt"
        meldung = naht.board()
        if meldung:
            warnungen.append(f"Board-Abgleich: {meldung}")
        # KO-4b: Treue-Abgleich beim Kind-Start, Hinweis-Betrieb, nie eine Start-Sperre.
        # Erst nach marke_setzen(): Modell-Laufzeit verzoegert die Marke nicht.
        try:
            # GitHub-/Modell-Grenze der Naht (wie marke_setzen/board): Naht-Attrappen ohne sie
            # gleichen nicht ab.
            abgleich = getattr(naht, 'treue_abgleich', None)
            if abgleich is not None:
                meldungen, zusatz = abgleich(nr, issue['body'])
                warnungen.extend(meldungen)
                stand += zusatz
        except (Exception, SystemExit) as exc:
            try:
                grund = str(exc)
            except Exception:
                grund = type(exc).__name__
            warnungen.append('Treue-Abgleich nicht gelaufen: ' + ' '.join(grund.splitlines()))
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        if isinstance(exc, Abbruch) and exc.code == "ort-falsch":
            raise
        hinweis = "\nWARNUNG: " + "; ".join(warnungen) if warnungen else ""
        raise Abbruch(f"{exc}\nZwischenstand: {stand}, Sitzung nicht gestartet. {wiederholung}{hinweis}") from exc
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
        # Die Vorbereitung kann eine bestehende Rolle erhalten oder Auftrag.md neu schreiben.
        gelesen = naht.rolle(ordner)
        if gelesen in ROLLEN:
            rolle = gelesen
        else:
            warnungen.append(f"wirksame Ordner-Rolle unlesbar: {gelesen!r}; Start mit übergebener Rolle {rolle}")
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
        if werkzeug == "opencode":
            # #575 E4: Orca's direct host bypasses cli_adapter.cmd_run.
            # Check the target installation, not this caller's checkout.
            import opencode_gate_canary
            if opencode_gate_canary.main(["--root", str(ordner)]) != 0:
                raise Abbruch("KS_GATE_CANARY_BLOCK: OpenCode-Start verweigert; Gate nicht ladbar")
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
    sid = launch_sitzungs_id(antwort)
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


def sitzungen_text(laufend):
    return ", ".join(
        (f"Sitzung {a.get('orcaSessionId')} ist erreichbar ({a.get('state')})" if a.get("orcaSessionId")
         else f"Sitzung ohne Id ist erreichbar ({a.get('state')}; Chat-Zustand nicht prüfbar)")
        for a in laufend)


def nichts_gestartet_text(nr, ordner, stand, laufend):
    return (f"#{nr}: Ordner {ordner} · {stand} · {sitzungen_text(laufend)}; nichts gestartet — "
            f"Nachricht per `orca orchestration send` oder Hans öffnet sie")


def sitzung_erneut_pruefen(naht, stand, warnungen, parameter):
    """Nach der Vorbereitung: Meldung, falls inzwischen eine Sitzung laeuft, sonst None.

    Worker-Anlage: wie bei der ersten Pruefung Beleg fuer den Koordinator und Abbruch.
    """
    nr, ordner = parameter["nr"], parameter["ordner"]
    try:
        laufend, _beendet = sitzungen_teilen(naht, ordner, parameter.get("ignorieren", ()))
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        hinweis = "\nWARNUNG: " + "; ".join(warnungen) if warnungen else ""
        raise Abbruch(f"{exc}\nZwischenstand: {stand}, Sitzung nicht gestartet. "
                      f"{parameter['wiederholung']}{hinweis}") from exc
    if not laufend:
        return None
    if not parameter.get("worker"):
        return nichts_gestartet_text(nr, ordner, stand, laufend)
    gefunden = sitzungen_text(laufend)
    beleg = {"ordner": str(ordner), "sitzungen": gefunden}
    if parameter.get("rolle_angegeben"):
        # Die Vorbereitung hat die Rolle schon geschrieben; ohne Feld meldet der Koordinator "veralteter Klon".
        beleg["rolle"] = parameter["rolle"]
    print("KS_AUF_ERREICHBAR " + json.dumps(beleg))
    hinweis = "\nWARNUNG: " + "; ".join(warnungen) if warnungen else ""
    raise Abbruch(f"#{nr}: Ordner {ordner} · {gefunden}; nichts gestartet{hinweis}")


def sitzung_starten(naht, *, modell=None, vor_launch=None, **parameter):
    """auf bereitet vor und startet nur bei freiem Ordner; Worker-Anlage startet keinen Agenten.

    `vor_launch` (Vorgabe None) laeuft in der Vorbereitung nach der Sitzungspruefung,
    aber vor jeder Schreibung; eine bereits erreichbare Sitzung bleibt erreichbar.
    """
    stand, warnungen, bereit = sitzung_vorbereiten(naht, vor_launch=vor_launch, **parameter)
    # KO-4b: der Treue-Abgleich dauert; in der Zeit kann eine Sitzung entstanden sein. Nur `auf`
    # laeuft hier durch, `neustart` prueft selbst (`neustart_frisch()`).
    if bereit and getattr(naht, "treue_abgleich", None) is not None:
        belegt = sitzung_erneut_pruefen(naht, stand, warnungen, parameter)
        if belegt is not None:
            return belegt, warnungen
    if parameter.get("worker"):
        if not bereit:
            raise Abbruch(stand)
        return stand + f"\nTicket-Ordner: {Path(parameter['ordner']).resolve()}", warnungen
    if not bereit:
        return stand, warnungen
    try:
        return sitzung_launchen(naht, **{k: parameter[k] for k in
                                ("nr", "titel", "ordner", "zweig", "rolle", "werkzeug", "wiederholung")},
                                stand=stand, warnungen=warnungen, modell=modell)
    except Abbruch as exc:
        if warnungen:
            raise Abbruch(f"{exc}\nWARNUNG: " + "; ".join(warnungen)) from exc
        raise


def fern_beenden_vor_ort(naht, nr, wort, lesend, ort=None, handgriffe=None, *, ordnerlos_erlaubt=False,
                         verworfen=False):
    """Laeuft im Ziel-Klon: dieselben Git-/Datei-/Werkstueck-Sicherungen wie lokal.

    Am Ziel lokal, deshalb ohne --environment. Die Funktion wird als Quelltext
    geschickt; die bestehende Bibliothek am Ziel liefert pruefen/beenden.
    Keine neue Import-Abhaengigkeit und keine Annahme ueber ein lokal gemountetes Dateisystem.
    """
    if ort is None:
        ort = "Fern-Rechner"
    urspruengliche_naht = naht
    original = naht.orca

    def gezielt(*args, **kwargs):
        daten = original(*args, **kwargs)
        if args[:2] == ("worktree", "list"):  # noqa: SIM102 - Bestandspruefung
            if (not isinstance(daten, dict) or daten.get("truncated") is not False
                    or not isinstance(daten.get("hostScope"), dict)
                    or not isinstance(daten["hostScope"].get("omittedHostIds"), list)
                    or not isinstance(daten.get("worktrees"), list)):
                raise Abbruch(f"{ort}-Worktree-Liste unvollstaendig; nichts geschlossen oder geraeumt")
        if args[:2] == ("agent", "list"):
            # `lokal=True` nur hier: ausgelassene Fremdhosts sind am gekoppelten Rechner der
            # Normalfall (am mini gemessen), und diese Antwort wird an mehreren Stellen gelesen
            # (Vorpruefung, `arbeitende_sitzungen`/`sitzungen_im`). Der Ordner-Beleg folgt vor
            # jeder Wirkung: `start_agenten` fuehrt ihn je Ordner ueber `lokal_belegt`, und die
            # Vorpruefung des Fern-Laufs bindet ihn an den Ziel-Ordner. Schema und `truncated`
            # bleiben hart.
            agenten_aus(daten, "nichts geschlossen oder geraeumt", lokal=True)
        return daten

    naht.orca = gezielt
    try:
        naht = ende_naht(naht, nr, lesend=lesend)
        # Erst das Ziel bestimmen, dann je Ordner lokal belegen: ausgelassene Fremdhosts
        # (`hostScope.omittedHostIds`) werden nur uebergangen, wenn der bezogene Ordner
        # nachweislich lokal ist (`lokal_belegt`, wie `orca_liste`/`beenden` es lokal tun).
        naht.orca("worktree", "list")  # Schema auch ohne registriertes Git-Ziel pruefen.
        ziele = [z for z in worktrees(naht, nr=str(nr), lesend=lesend) if z.nr == nr]
        if len(ziele) > 1:
            raise Abbruch(f"Ticket #{nr}: {len(ziele)} passende Worktrees; Ziel nicht eindeutig")
        if (not ziele or not os.path.lexists(ziele[0].pfad)) and not ordnerlos_erlaubt:
            raise Abbruch(f"am Rechner {ort} kein Ordner zu #{nr}; nichts geaendert")
        if not ziele:
            if verworfen:
                return ohne_ordner_beenden(naht, nr, wort, lesend, ort=ort, handgriffe=handgriffe,
                                          ordnerlos_erlaubt=True, verworfen=True)
            return ohne_ordner_beenden(naht, nr, wort, lesend, ort=ort, handgriffe=handgriffe,
                                      ordnerlos_erlaubt=True)
        # Verwerfen bei geloeschtem, noch registriertem Ordner: der Kern belegt selbst; die beiden
        # Lesungen darunter verlangen bei ausgelassenen Fremdrechnern einen vorhandenen Ordner.
        if verworfen and not os.path.lexists(ziele[0].pfad):
            return verwerfen(naht, ziele[0], wort, orca_repo_wurzeln(naht), handgriffe,
                             ordnerlos_erlaubt=ordnerlos_erlaubt)
        orca_eintraege(naht, lokaler_pfad=ziele[0].pfad)
        # Mit Ordner bleibt auch die Sitzungslesung an dessen lokalen Beleg gebunden.
        start_agenten(naht, naht.orca("agent", "list"), "nichts geschlossen oder geraeumt",
                      ordner=ziele[0].pfad)
        ziel = ziele[0]
        if norm(ziel.pfad) == norm(Path.cwd()) or norm(Path.cwd()).startswith(norm(ziel.pfad) + os.sep):
            raise Abbruch("eigener Ordner als Ziel; nichts geaendert")
        if verworfen:
            return verwerfen(naht, ziel, wort, orca_repo_wurzeln(naht), handgriffe,
                              ordnerlos_erlaubt=ordnerlos_erlaubt)
        b = pruefen(naht, ziel, wort, lesend, repo_wurzeln=orca_repo_wurzeln(naht))
        # Sitzungs-Schutz wie lokal: liegt in beenden() (arbeitende Sitzungen sperren, done nicht;
        # ein offener Chat nach worker_done ist am Razer der Normalfall). Fuer --pruefen dieselbe
        # Lesung ohne Wirkung, damit es nicht gruener meldet als ende.
        if lesend:
            # (`from orca_ticket import *` fuehrt Unterstrich-Namen wie _stand_im_ordner nicht mit.)
            tor = praxis_vorschau(naht, nr, b.zustand,
                                  code=praxis_code_seite(naht, b))
            if tor:
                print(tor)
            daten = orca_liste(naht, lokaler_pfad=ziel.pfad)
            belege = {norm(ziel.pfad): lokal_belegt(daten, ordner=ziel.pfad)}
            for w in b.werkstuecke:
                belege.setdefault(norm(w.ziel.pfad), werkstueck_lokal_belegt(naht, w, daten))
            for p in [ziel.pfad, *(w.ziel.pfad for w in b.werkstuecke)]:
                for sitzung in arbeitende_sitzungen(naht, p, beleg=belege[norm(p)]):
                    raise Abbruch(f"Kind arbeitet (Sitzung {sitzung.get('orcaSessionId')}, "
                                  f"Zustand {sitzung.get('state')}); nur geprueft")
            return f"{ziel.pfad}: {urteil_text(b)} · Ticket {b.zustand}{ursache_text(b)}; nur geprueft"
        if b.urteil not in ("raeumbar", UNBEKANNT_BLEIBT, REST_URTEIL, VERKNUEPFUNG_URTEIL):
            raise Abbruch(f"{ziel.pfad}: {b.urteil}{ursache_text(b)}; nichts geschlossen oder geraeumt")
        return beenden(naht, b, wort, handgriffe=handgriffe)
    finally:
        urspruengliche_naht.orca = original


# B'7.5a (b): Der Fern-Weg (`--rechner`) laeuft auch fuer `ks-bau`-Tickets; die Sperr-Tafel von B'7.3 (b) (E7-7,
# Park P-B′3b) ist gefallen. `auf --rechner` traegt den geprueften Schalter als Zuweisung an den Zielrechner
# (`fern_weg_zuweisung()`), `ende`/`ruhen`/`neustart` tragen keinen Schalter: dort erkennt der Zielrechner den Weg
# am eigenen Ticket-Ordner (`weg_von()`). Abweichung zwischen lokalem Beleg und Schalter bricht `starten()` laut ab.


def fern_weg_zuweisung():
    """PowerShell-Zuweisung des geprueften Wertes von `KS_TICKET_WEG` fuer den Fern-Rechner (R2-Fund: dort ist kuenftig
    `ks-bau` die Vorgabe; ohne ausdrueckliche Weitergabe laeuft ein Fern-Ticket bei `alt` am Fern-Rechner als `ks-bau`).
    Der Wert kommt nur aus `ticket_weg()`, dem einzigen Leser der Umgebung (Test T7-5)."""
    return "$env:KS_TICKET_WEG = '" + fern_weg_wert() + "'; "


def fern_weg_wert():
    """Der gepruefte Wert von `KS_TICKET_WEG` (nur aus `ticket_weg()`, Test T7-5), fuer jede Schreibweise der Zuweisung."""
    from ticket_sitzung import ticket_weg
    try:
        return ticket_weg()
    except SystemExit as exc:
        raise Abbruch(str(exc.code)) from exc
class _FernOrdnerFehlt(Abbruch):
    """Ziel ohne Ordner: nur der Aufrufer darf nach vollstaendiger Fernsicht freigeben."""

    def __init__(self, text, umgebung, abwesend):
        super().__init__(text)
        self.umgebung, self.abwesend = umgebung, abwesend


def fern_beenden(naht, args, handgriffe=None):
    nr, ort = str(args.ticket), ort_name(args.rechner)
    funktionen = (fern_beenden_vor_ort,)

    def lauf(erlaubt):
        aufruf = (f"fern_beenden_vor_ort(Naht(), {nr!r}, {args.hans_wort!r}, "
                  f"{args.pruefen!r}, {ort!r}, {handgriffe!r}, ordnerlos_erlaubt={erlaubt!r}"
                  + (", verworfen=True" if getattr(args, "verworfen", False) else "") + ")")
        return fern_lauf(naht, args.rechner, nr, funktionen, aufruf, ort, nur_lesen=args.pruefen,
                         repo="ks-bau")
    try:
        return lauf(False)
    except _FernOrdnerFehlt as exc:
        ordnerlos_pruefen(naht, nr, "ende", rest_rechner=exc.umgebung, abwesend=exc.abwesend,
                          verworfen=getattr(args, "verworfen", False))
        return lauf(True)


def fern_lauf(naht, umgebung, nr, funktionen, aufruf, ort, *, befehl="ende", nur_lesen=False,
              mitgeschickt=(), vorfahr_pruefen=True, repo=None):
    """Fern-Code nach Ordnerliste; eine Repo-Vorgabe zaehlt allein, auch bei verwaisten Eintraegen.

    Terminal-Schema und Lebenszeichen wie bei fern_starten.

    Wert: FERN_LESEPAUSE_S=0.5 s, Quelle: bestehender #3202-Fernweg; Konsequenz:
    maximal zwei Leseabfragen/s, keine Laufzeitkappe und kein lokaler Ersatzpfad.
    Nur reine Bestands-/Rollenleser setzen `vorfahr_pruefen=False`; schreibende
    Fern-Laeufe behalten das Vorfahr-Tor unveraendert.
    """
    # B'7.5a (b): keine Zuweisung im Fern-Befehl und im Ersatz-Text; der Zielrechner erkennt den Weg am Ordner.
    try:
        daten = naht.orca("worktree", "list", "--environment", umgebung)
        if (not isinstance(daten, dict) or daten.get("truncated") is not False
                or not isinstance(daten.get("hostScope"), dict)
                or not isinstance(daten["hostScope"].get("omittedHostIds"), list)
                or not isinstance(daten.get("worktrees"), list)):
            raise Abbruch(f"{ort}-Worktree-Liste unvollstaendig; nichts geschlossen oder geraeumt")
        daten = {**daten, "worktrees": _ohne_umgezogene_fern(naht, daten["worktrees"],
                                                            ("--environment", umgebung))}
        klon, repo = fern_code_klon(naht, umgebung, nr, daten["worktrees"], repo=repo)
    except Abbruch as exc:
        raise Abbruch(f"{exc}\nErsatz: am {ort} Orca-Verbindung und Repo-Anmeldung pruefen; "
                      "keinen Code-Klon raten; vor Terminal-Anlage, nichts geaendert") from exc
    # #6080: klon_pfad waehlt nach Kennung; Code und Vergleich stammen aus demselben Repo.
    sha = ""
    if vorfahr_pruefen:
        skript_repo = "ks-bau" if _skript_weg(naht) == "ks-bau" else "kalter-stern"
        commit_cwd = {"cwd": ROOT if skript_repo == repo else Path(naht.grundkopie_pfad(repo))}
        sha = naht.git("merge-base", "HEAD", "origin/main", **commit_cwd).stdout.strip()
        if not sha:
            raise Abbruch("Commit des Aufrufers nicht bestimmbar; nichts geaendert")
    namen = [f.__name__ for f in funktionen]
    # Reine Bestandsleser muessen auch auf einem alten Klon ohne neuen API-Namen laufen.
    import inspect
    lesecode = "\n".join(inspect.getsource(f) for f in mitgeschickt)
    veraltet = f"Klon am Rechner {ort} veraltet: dort git pull --ff-only"
    rechner_daten = lade_rechner()
    passende = [eintrag for name, eintrag in rechner_daten.items()
                if name.strip().lower() == umgebung.strip().lower()]
    vorspulen = bool(passende) and all(e.get("vorspulen", True) is not False for e in passende)
    rueckhalt = ("Vorspulen fuer diesen Rechner zurueckgehalten" if passende
                 else "Rechner nicht in config/rechner.json")
    if nur_lesen and vorspulen:
        rueckhalt = "--pruefen liest nur; ohne --pruefen wird vorgespult"
        vorspulen = False
    ticket_arg = str(nr) if befehl == "neustart" else "--ticket " + str(nr)
    wort = "" if befehl == "neustart" else " mit demselben Hans-Wort"
    ersatz = (f'Ersatz: am {ort} im Klon {klon} als Planer/Manager '
              f'`python scripts/orca_ticket.py {befehl} {ticket_arg}`'
              f' (PowerShell){wort} '
              'ausfuehren; zuvor Orca dort starten bzw. Verbindung pruefen')
    handle, ausgabe, ergebnis_text, fehler, fehlergrund, vorher = None, [], None, None, None, None
    fernzustand = None
    ort_falsch = False
    start_gescheitert = False
    fehlt_text = f"am Rechner {ort} kein Ordner zu #{nr}; nichts geaendert"
    try:
        # Vor Terminal-Anlage: Erreichbarkeit und Vollstaendigkeit ohne jede Wirkung belegen.
        # Ausgelassene Fremdhosts (`hostScope.omittedHostIds`) sind hier noch ohne Ordner-Bezug -
        # die Naht prueft sie deshalb nur im Schema; der Ordner-Beleg folgt am Fern-Rechner vor
        # jeder Wirkung (`fern_beenden_vor_ort`).
        muster = re.compile(rf"refs/heads/ticket/{re.escape(nr)}-.+")
        vorher = {(norm(e["path"]), e["branch"]) for e in daten["worktrees"]
                  if isinstance(e, dict) and isinstance(e.get("path"), str)
                  and isinstance(e.get("branch"), str) and muster.fullmatch(e["branch"])}
        agenten_aus(naht.orca("agent", "list", "--environment", umgebung),
                    "nichts geschlossen oder geraeumt", lokal=True)
        # E7: Nur Einstiegsnamen transportieren; alle Funktionen binden an den Ziel-Klon.
        # Die Zeile waechst damit nicht mehr mit dem Quelltext der Funktionen.
        # #867 Befund 2: jede Ausnahme vor Ort wird als KS_ENDE_FEHLER-Zeile (JSON) auf stdout
        # gemeldet; stdout kommt im Terminal-tail an, ein Traceback auf stderr nicht sicher -
        # deshalb traegt nur diese Zeile den Grund des Exit 1 zurueck.
        # Zusatz-Code benutzt ausschliesslich die Standardbibliothek, auch beim Importfehler
        # eines alten Ziel-Klons. Vorherige Git-Pfade bleiben fuer die Existenz-Nachlese erhalten.
        code = ("import sys, json, subprocess, os\nfrom pathlib import Path\n"
                "sys.path.insert(0, 'scripts')\n"
                "_ks_env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never', GIT_HTTP_LOW_SPEED_LIMIT='1000', GIT_HTTP_LOW_SPEED_TIME='20')\n"
                "_ks_count = int(_ks_env.get('GIT_CONFIG_COUNT', '0'))\n"
                "_ks_env.update({'GIT_CONFIG_COUNT': str(_ks_count + 1), 'GIT_CONFIG_KEY_' + str(_ks_count): 'advice.diverging', 'GIT_CONFIG_VALUE_' + str(_ks_count): 'false'})\n"
                + "_ks_klon = " + repr(klon) + "\n_ks_nr = " + repr(nr) + "\n"
                + '''def _ks_git(*args):
    return subprocess.run(['git', *args], cwd=_ks_klon, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, encoding='utf-8', errors='replace', env=_ks_env).stdout

def _ks_ticket_pfade():
    pfade = set()
    for block in _ks_git('worktree', 'list', '--porcelain').strip().split('\\n\\n'):
        pfad = None
        zweig = None
        for zeile in block.splitlines():
            if zeile.startswith('worktree '):
                roh = zeile[len('worktree '):]
                pfad = json.loads(roh) if roh.startswith('"') else roh
            if zeile.startswith('branch '):
                zweig = zeile[len('branch '):]
        if zweig is not None and zweig.startswith('refs/heads/ticket/' + _ks_nr + '-'):
            if pfad is None:
                raise ValueError('Git-Worktree ohne Pfad')
            pfade.add(pfad)
    return pfade

_ks_pfade = set()
_ks_fehler = None
try:
'''
                # Erste Zeile im try: nur lesender Vorfahr-Test; Exit 1 UND 128 sperren.
                # Reine Bestandsleser (V-1) laufen auch auf einem aelteren Klon: weder pruefen noch vorspulen.
                + ("" if not vorfahr_pruefen else ""
                   + "    try: _ks_git('merge-base', '--is-ancestor', " + repr(sha) + ", 'HEAD')\n"
                   + "    except (OSError, subprocess.SubprocessError):\n"
                   + ("        raise RuntimeError(" + repr(veraltet + "; " + rueckhalt) + ")\n" if not vorspulen else
                      "        _ks_gruende = []\n"
                      "        for _ks_versuch in range(2):\n"
                      "            try:\n"
                      "                _ks_git('fetch', 'origin', 'main')\n"
                      "                break\n"
                      "            except (OSError, subprocess.SubprocessError) as _ks_e: _ks_gruende.append(getattr(_ks_e, 'stderr', None) or str(_ks_e))\n"
                      "        try:\n"
                      "            _ks_n = subprocess.run([sys.executable, '-X', 'utf8', 'scripts/worker_automationen.py', 'nachziehen-kind', '--wurzel', _ks_klon], cwd=_ks_klon, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, encoding='utf-8', errors='replace', env=_ks_env)\n"
                      "            _ks_gruende.append(_ks_n.stdout)\n"
                      "        except (OSError, subprocess.SubprocessError) as _ks_e: _ks_gruende.append(str(_ks_e))\n"
                      "        try: _ks_git('merge-base', '--is-ancestor', " + repr(sha) + ", 'HEAD')\n"
                      "        except (OSError, subprocess.SubprocessError) as _ks_e:\n"
                      "            _ks_gruende.append(getattr(_ks_e, 'stderr', None) or str(_ks_e))\n"
                      "            raise RuntimeError(" + repr(veraltet) + " + ': ' + ' '.join(' '.join(g.split()) for g in _ks_gruende if g)) from None\n"
                      "        print('Klon vorgespult')\n"))
                + "    try:\n"
                + "        import orca_ticket as _ks_modul\n"
                + "        for _ks_name in " + repr(namen) + ": getattr(_ks_modul, _ks_name)\n"
                + "    except (ImportError, AttributeError) as _ks_import: raise RuntimeError(" + repr(veraltet) + " + ': ' + str(_ks_import)) from None\n"
                + "    globals().update(vars(_ks_modul))\n"
                + ("    _ks_grundkopie = Naht().grundkopie_pfad('ks-bau')\n"
                   "    if norm(_ks_grundkopie) != norm(_ks_klon):\n"
                   "        print('KS_ENDE_ORT_FALSCH')\n"
                   "        raise RuntimeError(f'ks-bau-Grundkopie {_ks_grundkopie} weicht vom gewaehlten Klon {_ks_klon} ab; Ticket, Ordner und Zweige unveraendert; KS_SYSTEM_ORT am Ziel berichtigen, dann denselben Befehl wiederholen')\n"
                   if repo == "ks-bau" else "")
                + "    exec(" + repr(lesecode) + ", globals())\n"
                + "    _ks_pfade.update(_ks_ticket_pfade())\n"
                + "    ergebnis = " + aufruf + "\n"
                + "    print('KS_ENDE_RESULT ' + json.dumps(ergebnis, ensure_ascii=True))\n"
                + '''except BaseException as exc:
    _ks_fehler = str(exc)
    print('KS_ENDE_FEHLER ' + json.dumps(type(exc).__name__ + ': ' + str(exc), ensure_ascii=True))
    sys.exit(1)
finally:
    zustand = {}
    try:
'''
                + "        if _ks_fehler == " + repr(fehlt_text) + ":\n"
                + "            _ks_daten = Naht().orca('worktree', 'list')\n"
                + "            if (_ks_daten['truncated'] is not False or not isinstance(_ks_daten['hostScope']['omittedHostIds'], list)):\n"
                + "                raise ValueError('Ordnerlos-Nachlese unvollstaendig')\n"
                + "            zustand['ordnerlos'] = []\n"
                + "            for _ks_e in _ks_daten['worktrees']:\n"
                + "                if isinstance(_ks_e.get('branch'), str) and re.fullmatch('refs/heads/ticket/' + re.escape(_ks_nr) + '-.+', _ks_e['branch']):\n"
                # lokal_belegt verlangt einen existierenden Ordner und kann Abwesenheit
                # nicht belegen. Hier beweist hostId den zustaendigen Dateisystem-Rechner.
                + "                    if _ks_e.get('hostId') != 'local':\n"
                + "                        raise ValueError('nicht belegbar: Ordnerlos-Nachlese ohne lokalen Host-Beleg')\n"
                + "                    zustand['ordnerlos'].append({'pfad': _ks_e['path'], 'existiert': os.path.lexists(_ks_e['path'])})\n"
                + '''        zustand['zweige'] = _ks_git('branch', '--list', 'ticket/' + _ks_nr + '-*',
                                    '--format=%(refname:short)').splitlines()
        _ks_pfade.update(_ks_ticket_pfade())
        zustand['ordner'] = [
            {'pfad': p, 'existiert': Path(p).exists()} for p in sorted(_ks_pfade)]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        zustand['fehler'] = type(exc).__name__ + ': ' + str(exc)
    print('KS_ENDE_ZUSTAND ' + json.dumps(zustand, ensure_ascii=True))
''')
        kodiert = base64.b64encode(code.encode("utf-8")).decode("ascii")
        python = "import base64;exec(base64.b64decode('" + kodiert + "'))"

        def ps(text):
            return "'" + str(text).replace("'", "''") + "'"

        befehl = ("& { $ksExit = 1; try { "
                  f"Set-Location -LiteralPath {ps(klon)} -ErrorAction Stop; "
                  f"python -c {ps(python)}; $ksExit = $LASTEXITCODE "
                  "} catch { Write-Output $_; $ksExit = 1 } "
                  'finally { Write-Output ("KS_ENDE_EXIT " + $ksExit) } }')
        try:
            antwort = naht.orca("terminal", "create", "--environment", umgebung,
                                "--worktree", "path:" + klon, "--shell", "powershell.exe",
                                "--command", befehl)
        except OrcaAusfall as exc:
            # Nur der lokale OSError beim Prozessstart belegt: kein Terminal entstanden.
            # Exit-/JSON-/Zeitfehler koennen nach einer Wirkung am Server eintreten.
            start_gescheitert = isinstance(exc.__cause__, OSError)
            raise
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
                if zeile == "KS_ENDE_ORT_FALSCH":
                    ort_falsch = True
                if zeile.startswith("KS_ENDE_FEHLER "):
                    # Grund der Gegenseite (Ticket-Kommentar 7661277935): JSON-Text, sonst die
                    # rohe Zeile (eine unlesbare FEHLER-Zeile wird laut benannt, nicht geworfen).
                    roh = zeile[len("KS_ENDE_FEHLER "):]
                    try:
                        gelesen = json.loads(roh)
                    except ValueError:
                        gelesen = None
                    fehlergrund = gelesen if isinstance(gelesen, str) else roh
                if zeile.startswith("KS_ENDE_ZUSTAND "):
                    roh = zeile[len("KS_ENDE_ZUSTAND "):]
                    try:
                        fernzustand = json.loads(roh)
                    except ValueError:
                        fernzustand = {"fehler": "KS_ENDE_ZUSTAND unlesbar: " + roh}
                if zeile.startswith("KS_ENDE_RESULT "):
                    ergebnis_text = json.loads(zeile[len("KS_ENDE_RESULT "):])
                    if not isinstance(ergebnis_text, str):
                        raise Abbruch("Fern-Ergebnis ist kein Text")
                if re.fullmatch(r"KS_ENDE_EXIT -?\d+", zeile):
                    ende = int(zeile.split()[1])
            if ende is not None:
                if ende != 0 or ergebnis_text is None:
                    if fehlergrund:
                        raise Abbruch(f"Grund der Gegenseite: {fehlergrund}; Fern-Befehl "
                                      f"beendet (Exit {ende}), kein belegter Abschluss")
                    rest = [z for z in ausgabe
                            if not re.fullmatch(r"KS_ENDE_(EXIT|RESULT|FEHLER|ZUSTAND) .+", z)][-4:]
                    if rest:
                        raise Abbruch(f"Fern-Befehl beendet (Exit {ende}), kein belegter "
                                      "Abschluss; letzte Ausgabe-Zeilen der Gegenseite: "
                                      + " | ".join(rest))
                    raise Abbruch(f"Fern-Befehl beendet (Exit {ende}), kein belegter "
                                  "Abschluss; Gegenseite hat keine Ausgabe hinterlassen")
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
        teil = ""
        if handle is not None and vorher is not None:
            # Ticket-Kommentar 7661277935: "teilweise geaendert" wird geprueft statt vermutet -
            # Orca-Registrierung/Issue nachlesen; Git/Pfade nur aus dem Fern-Beleg benennen.
            teil = fern_teilzustand(naht, umgebung, nr, vorher, fernzustand, repo=repo) + "\n"
        lage = ("vor Terminal-Anlage; nichts geaendert" if start_gescheitert else
                "nach Terminal-Anlage Zustand ggf. teilweise geaendert")
        text = (f"Fern-Abschluss fehlgeschlagen; {lage}: {fehler}\n{teil}{ort}-Ausgabe:\n"
                + "\n".join(ausgabe) + ("" if ort_falsch else "\n" + ersatz))
        if fehlergrund == "Abbruch: " + fehlt_text:
            if (not isinstance(fernzustand, dict) or "fehler" in fernzustand
                    or not isinstance(fernzustand.get("ordnerlos"), list)
                    or any(not isinstance(e, dict) or not isinstance(e.get("pfad"), str)
                           or not isinstance(e.get("existiert"), bool) for e in fernzustand["ordnerlos"])):
                raise Abbruch(text + "\nOrdnerlos-Nachweis nicht belegbar; nichts fortgesetzt")
            abwesend = {norm(e["pfad"]) for e in fernzustand["ordnerlos"] if not e["existiert"]}
            raise _FernOrdnerFehlt(text, umgebung, abwesend)
        raise Abbruch(text)
    # Die bestehenden Datei-Listen und Hinweise aus beenden bleiben auch fern sichtbar.
    for zeile in ausgabe:
        if not zeile.startswith(("KS_ENDE_RESULT ", "KS_ENDE_EXIT ", "KS_ENDE_ZUSTAND ")):
            print(zeile, file=sys.stderr)
    return ergebnis_text


def fern_teilzustand(naht, umgebung, nr, vorher, fernzustand=None, *, repo="kalter-stern"):
    """Lesender Ist-Zustand nach Fern-Fehler (Ticket-Kommentar 7661277935).

    Vergleicht nur die Orca-Registrierung (`worktree list --environment`) mit `vorher`
    und liest den Issue-Zustand lokal (`gh issue view <nr> --json state`). Git-Zweige und
    Existenz bekannter Git-Worktree-Pfade stammen ausschliesslich aus KS_ENDE_ZUSTAND
    des ausgewaehlten Code-Repos; dieses steht bei Zweigen und Ordnern dabei.
    Nicht registrierte, unbekannte physische Pfade werden damit nicht ausgeschlossen.
    Nur lesend, keine Wirkung; fehlende/fehlerhafte Lesungen bleiben ausdruecklich offen."""
    muster = re.compile(rf"refs/heads/ticket/{re.escape(nr)}-.+")
    teile = []
    try:
        daten = naht.orca("worktree", "list", "--environment", umgebung)
        if (not isinstance(daten, dict) or daten.get("truncated") is not False
                or not isinstance(daten.get("hostScope"), dict)
                or not isinstance(daten["hostScope"].get("omittedHostIds"), list)
                or not isinstance(daten.get("worktrees"), list)):
            raise ValueError("Worktree-Liste unvollstaendig (truncated/hostScope/worktrees)")
        # Wie `vorher` in `fern_lauf` gefiltert.
        liste = _ohne_umgezogene_fern(naht, daten["worktrees"], ("--environment", umgebung))
        jetzt = {(norm(e["path"]), e["branch"]) for e in liste
                 if isinstance(e, dict) and isinstance(e.get("path"), str)
                 and isinstance(e.get("branch"), str) and muster.fullmatch(e["branch"])}
        if jetzt == vorher:
            teile.append("unveraendert: Orca-Registrierung " + repr(sorted(jetzt)))
        else:
            teile.append("geaendert: Orca-Registrierung vorher " + repr(sorted(vorher))
                         + ", jetzt " + repr(sorted(jetzt)))
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        teile.append(f"Orca-Teilzustand nicht pruefbar: {exc}")
    try:
        zustand = json.loads(naht.gh("issue", "view", str(nr), "--json", "state"))["state"]
        teile.append({"OPEN": "Ticket offen", "CLOSED": "Ticket zu"}.get(zustand,
                                                                       f"Ticket-Zustand {zustand}"))
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        teile.append(f"Issue-Zustand nicht pruefbar: {exc}")
    ort = ort_name(umgebung) + f" (Repo {repo})"
    if fernzustand is None:
        teile.append(f"Zweige/Ordner am {ort} nicht gelesen")
    else:
        try:
            if not isinstance(fernzustand, dict):
                raise ValueError("KS_ENDE_ZUSTAND ist kein Objekt")
            if "zweige" in fernzustand:
                zweige = fernzustand["zweige"]
                if not isinstance(zweige, list) or not all(isinstance(z, str) for z in zweige):
                    raise ValueError("KS_ENDE_ZUSTAND unlesbar")
                teile.append(f"Zweige am {ort}: " + repr(zweige))
            if "fehler" in fernzustand:
                raise ValueError(fernzustand["fehler"])
            if "zweige" not in fernzustand:
                raise ValueError("KS_ENDE_ZUSTAND unlesbar")
            ordner = fernzustand["ordner"]
            if not isinstance(ordner, list) or not all(
                    isinstance(p, dict) and isinstance(p.get("pfad"), str)
                    and isinstance(p.get("existiert"), bool) for p in ordner):
                raise ValueError("KS_ENDE_ZUSTAND unlesbar")
            teile.append("Ordner (Git-Worktree-Pfade gelesen) am " + ort + ": " + repr(ordner))
        except (ValueError, KeyError, TypeError) as exc:
            teile.append(f"Zweige/Ordner am {ort} nicht pruefbar: {exc}")
    return "Teilzustand: " + "; ".join(teile)


KS_KENNUNG = "github.com/Hans-Henschel/kalter-stern"
KS_BAU_KENNUNG = "github.com/" + wurzeln.CODE_REPO
# #6506: Orca meldet den Klon unter dem Namen seiner origin-Adresse.
KS_BAU_KENNUNGEN = tuple("github.com/" + r for r in wurzeln.code_repo_varianten(wurzeln.CODE_REPO))
KS_BAU_KLON_HANDGRIFFE = (
    f'Am Ziel klonen: gh repo clone {wurzeln.CODE_REPO} "<Ablage>/ks-bau/_haupt"\n'
    'Vorhandenen Klon in Orca anmelden: orca repo add --path "<Ablage>/ks-bau/_haupt"')


def fern_code_klon(naht, rechner, nr, worktrees, *, klon=None, repo=None, start=False):
    """#6080/#6466/#6533: ende und ruhen geben ks-bau vor; neustart behaelt die Repo-Wahl.

    Fuer deren belegte Alt-Tickets zaehlt jedes Dach.

    Eine Repo-Vorgabe zaehlt allein. Beim Start ohne Ordner entscheidet ein erkannter
    Alt-Weg vor dem Schalter; unlesbare Listen/Wege prueft der Ziel-Code selbst.
    Ordner zaehlen allein am Pfad <Dach>.worktrees/<nr> oder <Ort>/ks-bau/<nr> (nicht unter
    einem Dach auf `.fremd`: Werkstueck); lebt die Nummer in beiden Formen, Abbruch (`prunable`-Eintraege
    zaehlen dabei nicht, wenn die andere Form lebt; sind alle verwaist, entscheidet die Herkunft). Fehlender/passfremder
    Zweig, unbekannte/gemischte Herkunft oder fehlender lokaler Host-Beleg sperrt.
    """
    ks_bau_fehlt = False
    try:
        repos = naht.orca("repo", "list", "--environment", rechner)["repos"]
        if not isinstance(repos, list):
            raise ValueError("repo list ohne Liste")
        herkunft = {}
        for r in repos:
            kennung = (r.get("gitRemoteIdentity") or {}).get("canonicalKey")
            if r["id"] in herkunft and herkunft[r["id"]] != kennung:
                raise ValueError("Repo-Id mit mehreren Herkuenften")
            herkunft[r["id"]] = kennung
        ks_bau_fehlt = not set(KS_BAU_KENNUNGEN).intersection(herkunft.values())
        alte, neue = [], []
        for e in (worktrees if worktrees is not None else []):
            pfad = e["path"].replace("\\", "/").rstrip("/")
            if re.fullmatch(r".*\.worktrees/" + re.escape(str(nr)), pfad):
                alte.append(e)
            elif (re.fullmatch(r"(?:.*/)?" + re.escape(wurzeln.CODE_ORDNERNAME) + "/" + re.escape(str(nr)), pfad)
                  and not pfad.rsplit("/", 2)[0].endswith(wurzeln.FREMD_ENDUNG)):
                neue.append(e)
        # Verwaiste Anmeldung (`prunable`) zaehlt nicht neben einem lebenden Eintrag der anderen Form.
        lebt_alt, lebt_neu = ([e for e in form if e.get("prunable") is not True] for form in (alte, neue))
        if lebt_neu:
            alte = lebt_alt
        if lebt_alt:
            neue = lebt_neu
        if lebt_alt and lebt_neu:          # nur verwaiste Eintraege: es entscheiden die Herkunfts-Sperren unten
            raise ValueError(f"Ticket-Ordner in beiden Formen: {alte[0]['path']} UND {neue[0]['path']}; "
                             "von Hand klaeren")
        ordner = alte + neue
        if any(e.get("hostId") != "local" for e in ordner):
            raise ValueError("Ticket-Ordner ohne lokalen Host-Beleg")
        for e in ordner:
            zweig = e.get("branch")
            if not isinstance(zweig, str) or not re.fullmatch(
                    r"(?:refs/heads/)?ticket/" + re.escape(str(nr)) + r"-.+", zweig):
                raise ValueError(f"Ticket-Ordner {e['path']}: Zweig fehlt, ist unlesbar oder passt nicht zu #{nr}; "
                                 "Ordner am Ziel ansehen (laufender Rebase, falscher Zweig)")
        gefunden = {KS_BAU_KENNUNG if k in KS_BAU_KENNUNGEN else k
                    for k in (herkunft.get(e.get("repoId")) for e in ordner)}
        if not gefunden.issubset({KS_KENNUNG, KS_BAU_KENNUNG}) or len(gefunden) > 1:
            raise ValueError("Ticket-Herkunft unbekannt oder aus beiden Repos")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        handgriffe = "\n" + KS_BAU_KLON_HANDGRIFFE if ks_bau_fehlt else ""
        raise Abbruch(f"Code-Klon: Herkunft am Rechner {rechner} nicht belegbar: {exc}; nichts geaendert{handgriffe}") from exc
    if start:
        repo = "kalter-stern" if fern_weg_wert() == "alt" else None
        if not ordner and worktrees is not None and repo is None and nr is not None:
            try:
                repo = "kalter-stern" if weg_erkennen(naht, nr) == "alt" else None
            except Abbruch:
                pass  # Nur Start: der Ziel-Code prueft den am Aufrufer unbestimmbaren Weg selbst.
    if repo == "kalter-stern" or (repo is None and KS_KENNUNG in gefunden):
        try:
            klon = klon or klon_pfad(naht, rechner, KS_KENNUNG, repos)
        except Abbruch as exc:
            handgriffe = "\n" + KS_BAU_KLON_HANDGRIFFE if ks_bau_fehlt else ""
            raise Abbruch(f"{exc}{handgriffe}") from exc
        print(f"HINWEIS: Ticket #{nr} am Rechner {rechner}: Code aus kalter-stern ({klon})", file=sys.stderr)
        return klon, "kalter-stern"
    return klon_pfad(naht, rechner, KS_BAU_KENNUNG, repos), "ks-bau"


def ort_name(umgebung):
    """Orca-Umgebungsname unveraendert anzeigen."""
    return umgebung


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
    # Ohne Selektor keinen Rechnernamen raten; nur belegte Host-Ids nennen.
    return (f" Ausgelassene Hosts: {hosts}. Rechner nicht bestimmbar: `orca host list` zeigt die gekoppelten "
            "Rechner; dann `ende --ticket <nr> --rechner <name>`.")


def klon_pfad(naht, rechner, kennung=KS_KENNUNG, _repos=None, *, leer_erlaubt=False):
    """Klon nach Repo-Kennung; Rechner-Daten gelten nur fuer kalter-stern.
    Pfade unter `*.worktrees` und `kalter-stern/<Ziffern>`, `ks-bau/<Ziffern>` sind Ticket-Ordner, kein Klon.

    _repos uebernimmt einen bereits gelesenen Repo-Snapshot des Fern-Aufrufers.

    Genau ein Nicht-Ticket-Repo-Pfad ist der Klon; ein ausgeblendeter (`hiddenAt`, umgezogenes altes
    Projekt) zaehlt nicht, wenn ein sichtbarer mit derselben Kennung da ist. Ist nur ein Ticket-Ordner
    angemeldet, bestimmt dessen repoId den einen isMainWorktree am Ziel (E0).
    Mehrdeutigkeit bleibt Abbruch; die lokale Naht.repo_id() bleibt unveraendert.
    """
    daten = lade_rechner()
    if kennung == KS_KENNUNG and rechner in daten and "klon" in daten[rechner]:
        return daten[rechner]["klon"]
    hinweis = f"Orca-Anmeldung berichtigen (Rechner {rechner}); nichts geaendert"
    kandidaten = []
    kennungen = KS_BAU_KENNUNGEN if kennung == KS_BAU_KENNUNG else (kennung,)
    try:
        repos = naht.orca("repo", "list", "--environment", rechner)["repos"] if _repos is None else _repos
        if not isinstance(repos, list):
            raise TypeError("repo list ohne Liste")
        treffer, ticket_repos, sichtbar = [], [], []
        for repo in repos:
            identitaet = repo.get("gitRemoteIdentity") or {}
            if identitaet.get("canonicalKey") not in kennungen:
                continue
            pfad = repo["path"]
            if not isinstance(pfad, str) or not pfad.strip():
                raise Abbruch("repo list ohne lesbaren Pfad")
            kandidaten.append(pfad)
            teile = [t for t in re.split(r"[\\/]", pfad) if t]
            neuer_ort = teile[-2:-1] in ([wurzeln.PAPIER_ORDNERNAME], [wurzeln.CODE_ORDNERNAME]) and teile[-1].isdigit()
            if neuer_ort or any(teil.endswith(".worktrees") for teil in teile):
                ticket_repos.append(repo)
            else:
                treffer.append(pfad)
                if not repo.get("hiddenAt"):
                    sichtbar.append(pfad)
        treffer = sichtbar or treffer
        if not treffer and len(ticket_repos) == 1:
            repo_id = ticket_repos[0]["id"]
            if not isinstance(repo_id, str) or not repo_id.strip():
                raise Abbruch("repo list ohne Repo-Id")
            daten = naht.orca("worktree", "list", "--environment", rechner)
            if daten.get("truncated") is True:
                raise Abbruch("worktree list gekuerzt (truncated); Haupt-Worktree nicht eindeutig belegbar")
            worktrees = daten["worktrees"]
            if not isinstance(worktrees, list):
                raise Abbruch("worktree list ohne Liste")
            for e in worktrees:
                if not isinstance(e, dict) or not isinstance(e.get("isMainWorktree"), bool):
                    raise Abbruch("worktree list ohne isMainWorktree-Feld (Boolean)")
                if e["isMainWorktree"] and e.get("repoId") == repo_id:
                    pfad = e["path"]
                    if not isinstance(pfad, str) or not pfad.strip():
                        raise Abbruch("Haupt-Worktree ohne lesbaren Pfad")
                    kandidaten.append(pfad)
                    treffer.append(pfad)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise Abbruch(f"Klon-Abfrage in Orca ({rechner}) fehlgeschlagen: {exc}\n"
                      f"Kandidaten: {', '.join(kandidaten) if kandidaten else 'keiner'}\n{hinweis}") from exc
    if not kandidaten and leer_erlaubt:
        return None  # Lesbare Repo-Liste ohne KS-Klon: kein Suchtreffer, kein Ausfall.
    if not treffer and kennung == KS_BAU_KENNUNG:
        raise Abbruch(f"ks-bau-Klon fehlt oder ist in Orca nicht angemeldet (Rechner {rechner}); nichts geaendert.\n"
                      + KS_BAU_KLON_HANDGRIFFE)
    if len(treffer) != 1:
        raise Abbruch(f"Klon am Rechner {rechner} nicht eindeutig ({len(treffer)} Treffer fuer {kennung}); "
                      f"Kandidaten: {', '.join(kandidaten) if kandidaten else 'keiner'}\n{hinweis}")
    return treffer[0]


def fern_ersatz(nr, sitzung, rolle=None, rechner=None, klon=None, starter_ticket=None):
    """Handweg: optionaler ssh-Zugang aus Daten, sonst lokale Anmeldung am Ziel."""
    if not rechner or not klon:
        raise ValueError("fern_ersatz braucht Rechner und Klon des Ziel-Aufrufs")
    daten = lade_rechner()
    # E1e: Rollenwert am Draht unveraendert; ein veralteter Klon scheitert laut.
    rollen_arg = f" --rolle {rolle}" if rolle else ""
    ticket_arg = f" --starter-ticket {starter_ticket}" if starter_ticket else ""
    danach = f"danach `orca agent launch --environment {rechner} --surface chat ...` von Hand"
    if rolle != ROLLE_MANAGER:                     # #6243: ein Manager wird nie eingehaengt
        danach += f"; bei Eltern-Ticket auf GitHub danach `python scripts/orca_ticket.py einhaengen {nr}`"
    # Schalter wie im Fern-Befehl (R3-Fund: ohne ihn legte der Ersatz am Fern-Rechner ein Ticket nach dessen Vorgabe an).
    # ssh: Windows-OpenSSH-Standard-Shell cmd.exe (`set X=v&& ...`, kein Leerzeichen vor `&&`); lokal angemeldet: PowerShell.
    if rechner in daten and "fern_zugang" in daten[rechner]:
        zugang = daten[rechner]["fern_zugang"]
        return (f'Ersatz: ssh {zugang} "set KS_TICKET_WEG={fern_weg_wert()}&& cd {klon} && python scripts/orca_ticket.py '
                f'auf {nr} --starter orca_session_id:{sitzung} --ohne-start{rollen_arg}{ticket_arg}" '
                f'und {danach}')
    return (f'Ersatz: am Rechner {rechner} lokal angemeldet (PowerShell) im Klon {klon} '
            f'`{fern_weg_zuweisung()}python scripts/orca_ticket.py auf {nr} --starter orca_session_id:{sitzung} '
            f'--ohne-start{rollen_arg}{ticket_arg}` ausfuehren und {danach}')


def fern_start_klon(naht, rechner, nr, worktrees, klon, sitzung, rolle, starter_ticket):
    """Nur bei Orca-Ausfall den Handlauf behalten, nie bei einer Herkunfts-Sperre."""
    try:
        return fern_code_klon(naht, rechner, nr, worktrees, klon=klon, start=True)
    except Abbruch as exc:
        fern_start_ausfall(exc, rechner, nr, klon, sitzung, rolle, starter_ticket)
        raise


def fern_start_ausfall(exc, rechner, nr, klon, sitzung, rolle, starter_ticket):
    """#6080: Auch vor der Code-Wahl bleibt bei Orca-Ausfall ein Handlauf."""
    ursache = exc
    while ursache is not None:
        if isinstance(ursache, OrcaAusfall):
            ziel = (klon or "<kalter-stern-Hauptordner>") if fern_weg_wert() == "alt" else "<Ablage>/ks-bau/_haupt"
            raise Abbruch(f"{exc}\n{fern_ersatz(nr, sitzung, rolle, rechner, ziel, starter_ticket)}") from exc
        ursache = ursache.__cause__


def fern_chat_pruefen(naht, umgebung, ordner, sid, ort):
    """GL-31 E1 Punkt 4: einmal `agent list --environment <host> --worktree path:<Ordner>` lesen (kein
    Warten, keine Schleife). Rueckgabe: `state` der Sitzung. Kein Chat (`kind` != chat), keine Antwort
    oder Sitzung nicht gelistet: `Abbruch` - `agent send` lehnt Terminal-Agenten ab, ein stiller Erfolg
    waere falsch. Die Sitzung laeuft dann schon und wird NICHT beendet (Hilfe kennt dafuer keinen Befehl)."""
    lage = (f"Die Fern-Sitzung {sid} (Host {umgebung}) laeuft schon und wurde nicht beendet; Hans muss "
            f"sie schliessen, sonst blockt die Wiederholung von `auf --rechner` mit \"Sitzung erreichbar\"")
    pruefen = f"pruefe mit `orca agent list --environment {umgebung} --worktree path:{ordner}`"
    try:
        daten = naht.orca("agent", "list", "--environment", umgebung, "--worktree", "path:" + ordner)
        agenten = daten.get("agents") if isinstance(daten, dict) else None
        if not isinstance(agenten, list):
            raise Abbruch("Antwort ohne agents-Liste")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        raise Abbruch(f"Start-Zustand unklar: Sitzungsart nicht lesbar ({exc}); {pruefen}. {lage}") from exc
    treffer = [a for a in agenten if isinstance(a, dict) and a.get("orcaSessionId") == sid]
    if len(treffer) != 1:
        raise Abbruch(f"Start-Zustand unklar: Sitzung {sid} steht {len(treffer)}-mal in `agent list`; "
                      f"{pruefen}. {lage}")
    if treffer[0].get("kind") != "chat":
        raise Abbruch(f"Fern-Sitzung nicht als Chat gestartet (kind={treffer[0].get('kind')!r}); "
                      f"`agent send` lehnt Terminal-Agenten ab, kein Folgeauftrag moeglich; {pruefen}. {lage}")
    return treffer[0].get("state")


class TicketOrdnerSuche:
    """Lese-Snapshot je Rechner, nie nach Pfad ueber Rechner hinweg vereinigen (#5327).

    Ausgelassene Hosts sind hier Suchraum, kein Vollstaendigkeits-Beleg fuer Raeumen.
    Der Guard in orca_liste bleibt unveraendert. Fehler an der Orca-Systemgrenze
    werden aufbewahrt; der Aufrufer entscheidet zwischen Starter und Nicht-Setzen.
    """

    def __init__(self, naht):
        self.naht = naht
        self.listen = {}
        self.ungefiltert = {}     # dieselben Listen samt alter Eintraege, fuer die Suche nach der Id
        self.klone = {}
        self.nicht_einsehbar = []
        self.sichtgrenzen = []  # Hosts ohne Selektor sind grundsaetzlich nicht abfragbar.

    def liste(self, umgebung):
        if umgebung in self.listen:
            return self.listen[umgebung]
        # Auch eine gescheiterte Abfrage wird in diesem Lauf nicht wiederholt.
        self.listen[umgebung] = None
        try:
            flags = () if umgebung is None else ("--environment", umgebung)
            zeit = {} if umgebung is None else {"zeit": MARKEN_FREMD_ZEIT_S}
            daten = self.naht.orca("worktree", "list", *flags, **zeit)
            if (daten["truncated"] is not False or not isinstance(daten["worktrees"], list)
                    or not isinstance(daten["hostScope"]["omittedHostIds"], list)):
                raise ValueError("Worktree-Liste unvollstaendig/unlesbar")
            if not all(isinstance(h, str) for h in daten["hostScope"]["omittedHostIds"]):
                raise ValueError("Host-Ids unlesbar")
            for e in daten["worktrees"]:
                if not isinstance(e, dict) or not all(isinstance(e[k], str) for k in ("path", "id")):
                    raise ValueError("Worktree-Eintrag unlesbar")
            self.ungefiltert[umgebung] = daten["worktrees"]
            daten = {**daten, "worktrees": _ohne_umgezogene_lokal(self.naht, daten["worktrees"])
                     if umgebung is None
                     else _ohne_umgezogene_fern(self.naht, daten["worktrees"], flags, **zeit)}
            self.listen[umgebung] = daten
            return daten
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            ort = "local" if umgebung is None else umgebung
            self.nicht_einsehbar.append(f"nicht einsehbar ({ort}: {ascii_grund(exc)})")
            return None

    def rechner(self):
        daten = self.liste(None)
        if daten is None:
            return []
        scope = daten["hostScope"]
        roh = scope.get("omittedHostSelectors")
        selektoren = {s["hostId"]: s.get("selector")
                      for s in (roh if isinstance(roh, list) else [])
                      if isinstance(s, dict) and isinstance(s.get("hostId"), str)}
        namen = []
        for host in scope["omittedHostIds"]:
            try:
                name = selektor_umgebung(selektoren.get(host))
            except ValueError as exc:
                meldung = f"nicht einsehbar ({host}: {ascii_grund(exc)})"
                if meldung not in self.nicht_einsehbar:
                    self.nicht_einsehbar.append(meldung)
                continue
            if name is None:
                meldung = f"nicht einsehbar ({host}: kein Umgebungs-Selektor)"
                if meldung not in self.sichtgrenzen:
                    self.sichtgrenzen.append(meldung)
            elif name not in namen:
                namen.append(name)
        return namen

    @staticmethod
    def ist_fern_ticket(e, nr, klon):
        """Ticket-Weg statt Papier: Repo-unabhaengig, aber unter dem Worktree-Dach oder direkt unter
        `<Ort des Klons>/ks-bau`. Klon-Formen: `<Ort>/Bau_System` und `<Ort>/kalter-stern/_haupt`."""
        zweig = e.get("branch")
        ticket = TICKET_ZWEIG.fullmatch(zweig.removeprefix("refs/heads/")) if isinstance(zweig, str) else None
        pfad = norm(e["path"]).replace("\\", "/")
        daecher = [klon + ".worktrees"]
        teile = klon.replace("\\", "/").rstrip("/").split("/")
        ort = None
        if [t.casefold() for t in teile[-2:]] == [wurzeln.PAPIER_ORDNERNAME, wurzeln.KLON_PAAR[1]]:
            ort = "/".join(teile[:-2])
            daecher.append(f"{ort}/{wurzeln.HAUPTORDNER_NAME}{wurzeln.DACH_ENDUNG}")   # Bestand bleibt
        elif teile[-1].casefold() == wurzeln.HAUPTORDNER_NAME.casefold():
            ort = "/".join(teile[:-1])
        unter_dach = any(pfad.startswith(norm(d).replace("\\", "/") + "/") for d in daecher)
        neu = ort is not None and pfad == norm(f"{ort}/{wurzeln.CODE_ORDNERNAME}/{nr}").replace("\\", "/")
        return (ticket is not None and ticket[1] == str(nr) and e.get("hostId") == "local"
                and e.get("prunable") is not True and (unter_dach or neu) and pfad.rsplit("/", 1)[-1] == str(nr))

    def finden(self, nr, *, fern=True, ortsreste=None):
        # Nur Kinder-Nachhaengen darf ungueltige Ortsreste melden und fern weitersuchen.
        # Handweg und Eltern-Wahl bleiben bei jedem ungueltigen Ortsbeleg streng.
        treffer = []
        daten = self.liste(None)
        if daten is not None:
            try:
                selektor = github_eltern_ordner(nr, daten["worktrees"], self.naht.basis())
            except Abbruch as exc:
                if ortsreste is None:
                    raise
                ortsreste.append(ascii_grund(exc))
            else:
                if selektor is not None:
                    treffer.append((None, next(e for e in daten["worktrees"] if "id:" + e["id"] == selektor)))
        if not fern:
            return treffer
        for umgebung in self.rechner():
            daten = self.liste(umgebung)
            if daten is None:
                continue
            try:
                if umgebung not in self.klone:
                    self.klone[umgebung] = klon_pfad(self.naht, umgebung, leer_erlaubt=True)
                klon = self.klone[umgebung]
                if klon is None:
                    continue  # Liste fuer die Vorfahren-Suche erhalten, auch ohne KS-Klon.
                haupt = eintrag_finden(daten["worktrees"], klon)
                if haupt is None:
                    continue  # Lesbare Liste ohne passenden Klon: kein Treffer.
                if haupt.get("hostId") != "local":
                    raise ValueError("Klon nicht auf diesem Rechner belegt")
                treffer.extend((umgebung, e) for e in daten["worktrees"]
                               if self.ist_fern_ticket(e, nr, klon))
            except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
                self.listen[umgebung] = None
                meldung = f"nicht einsehbar ({umgebung}: {ascii_grund(exc)})"
                if meldung not in self.nicht_einsehbar:
                    self.nicht_einsehbar.append(meldung)
        return treffer

    def eltern(self, nr, warnungen):
        try:
            lokal = self.finden(nr, fern=False)
            if lokal:
                return ElternWahl("belegt", nr, lokal[0])
            treffer = self.finden(nr)
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            return ElternWahl("unklar", nr, grund=ascii_grund(exc))
        grenzen = self.nicht_einsehbar + self.sichtgrenzen
        if len(treffer) == 1:
            if grenzen:
                warnungen.append("HINWEIS: einziger belegter Eltern-Ordner wird verwendet; "
                                 "Quelle: " + "; ".join(grenzen)
                                 + "; Konsequenz: dortige weitere Treffer nicht pruefbar")
            return ElternWahl("belegt", nr, treffer[0])
        if not treffer and not self.nicht_einsehbar:
            grund = "Eltern-Ordner fehlt im einsehbaren Bestand"
            if self.sichtgrenzen:
                grund += "; feste Sichtgrenze: " + "; ".join(self.sichtgrenzen)
            return ElternWahl("fehlt", nr, grund=grund)
        gruende = list(grenzen)
        if len(treffer) > 1:
            gruende.append("mehrere Eltern-Ordner: " + ", ".join(
                f"{'local' if u is None else u}: {e['id']}" for u, e in treffer))
        return ElternWahl("unklar", nr, grund="; ".join(gruende))


    def zeigen(self, umgebung, selektor):
        flags = () if umgebung is None else ("--environment", umgebung)
        wt = self.naht.orca("worktree", "show", *flags, "--worktree", selektor)["worktree"]
        if not isinstance(wt, dict):
            raise ValueError("worktree show unlesbar")
        return wt

    def vorfahren(self, umgebung, eltern, kind):
        """Vor JEDEM Set beide Verweisarten verfolgen; unbekannt ist nicht kreisfrei.

        Kein Tiefenlimit und kein Show-Cache: frische Eltern nach vorherigen Sets lesen.
        Listen fuer die Rechner-Zuordnung bleiben dagegen je Lauf einmalig.
        """
        besucht = set()
        offen = [(umgebung, eltern)]
        while offen:
            u, wt = offen.pop()
            paar = (u, wt["id"])
            if paar in besucht:
                continue
            besucht.add(paar)
            if paar == kind:
                return besucht
            pid = wt.get("parentWorktreeId")
            if pid is not None:
                if not isinstance(pid, str) or not pid:
                    raise ValueError("Vorfahr: parentWorktreeId unlesbar")
                if (u, pid) == kind:
                    besucht.add(kind)
                    return besucht
                if (u, pid) not in besucht:
                    offen.append((u, self.zeigen(u, "id:" + pid)))
            lineage = wt.get("crossStoreLineage")
            if lineage is not None:
                if not isinstance(lineage, dict):
                    raise ValueError("Vorfahr: crossStoreLineage unlesbar")
                parent = lineage.get("parent")
                if parent is not None:
                    if not isinstance(parent, dict):
                        raise ValueError("Vorfahr: crossStoreLineage.parent unlesbar")
                    key = parent.get("workspaceKey")
                    if key is None or key == "":
                        continue  # Orca: fehlender/null/leerer workspaceKey ist keine Kante.
                    if not isinstance(key, str) or not key.startswith("worktree:"):
                        raise ValueError("Vorfahr: workspaceKey unlesbar")
                    kennung = key[len("worktree:"):]
                    hosts = [None, *self.rechner()]
                    treffer = {}
                    # Die gerade gelesene Kind-Id bleibt auch bei einem Snapshot vor
                    # der Neuanlage bekannt. Rechner und Id werden stets zusammen verglichen.
                    if kennung == kind[1]:
                        treffer[kind] = {"id": kind[1]}
                    for host in hosts:
                        daten = self.liste(host)
                        if daten is not None:
                            treffer.update({(host, e["id"]): e
                                            for e in self.ungefiltert.get(host, daten["worktrees"])
                                            if e["id"] == kennung})
                    if not treffer and self.sichtgrenzen and not self.nicht_einsehbar:
                        # Auf dem Mini endet die belegbare Kette am Haupt-PC ohne Selektor.
                        # Alle abfragbaren Rechner wurden oben gelesen; ein Ausfall erlaubt dies nie.
                        continue
                    if len(treffer) != 1:
                        raise ValueError(f"Vorfahr {key}: {len(treffer)} belegte Rechner; "
                                         + "; ".join(self.nicht_einsehbar))
                    (host, kennung), e = next(iter(treffer.items()))
                    if (host, kennung) == kind:
                        besucht.add(kind)
                        return besucht
                    if (host, kennung) not in besucht:
                        offen.append((host, self.zeigen(host, "id:" + e["id"])))
        return besucht


def ascii_grund(grund):
    """Externe CLI-Texte an der Windows-Ausgabegrenze darstellbar halten."""
    return str(grund).encode("ascii", errors="backslashreplace").decode("ascii")


def eltern_verweise(wt):
    """(parentWorktreeId, crossStore-workspaceKey) eines `worktree show`; unlesbar ist ValueError."""
    if not isinstance(wt, dict):
        raise ValueError("worktree show ohne Worktree-Objekt")
    pid = wt.get("parentWorktreeId")
    if pid is not None and not isinstance(pid, str):
        raise ValueError("parentWorktreeId ist kein Text")
    lineage = wt.get("crossStoreLineage")
    key = None
    if lineage is not None:
        if not isinstance(lineage, dict):
            raise ValueError("crossStoreLineage ist kein Objekt")
        parent = lineage.get("parent")
        if parent is not None:
            if not isinstance(parent, dict):
                raise ValueError("crossStoreLineage.parent unlesbar")
            key = parent.get("workspaceKey")
            if key is not None and not isinstance(key, str):
                raise ValueError("crossStoreLineage.parent.workspaceKey unlesbar")
            if key == "":
                key = None
    return pid, key


def manager_widersprueche(naht, nr, *, eltern_ticket=None, github_lesen=True, umgebung=None, ordner=None):
    """#6243: ein Manager hat keine Eltern. Meldet vorhandene Eltern-Belege, aendert und haengt nichts um.

    `github_lesen=False`: `eltern_ticket` ist der belegte Stand (neues Ticket). `ordner` ist der zu
    pruefende Ordner; fern auch ein neu angelegter (alter Ziel-Klon). Rueckgabe: Warnungen ohne
    Vorsatz `WARNUNG:`.
    """
    warnungen = []
    handgriff = f"Handgriff: gh issue edit {nr} --repo {naht.bau_repo()} --remove-parent"
    if github_lesen:
        try:
            eltern_ticket, _ = github_eltern_nummer(naht, nr)
        except Abbruch as exc:
            warnungen.append(f"Manager #{nr}: Eltern-Ticket auf GitHub unlesbar ({exc}); "
                             f"falls eines besteht, {handgriff}")
    if eltern_ticket is not None:
        warnungen.append(f"Manager #{nr} hat auf GitHub das Eltern-Ticket #{eltern_ticket}; {handgriff}")
    if ordner is None:
        return warnungen
    ziel = (() if umgebung is None else ("--environment", umgebung)) + ("--worktree", "path:" + str(ordner))
    loesen = subprocess.list2cmdline(["orca", "worktree", "set", *ziel, "--no-parent", "--json"])
    try:
        pid, key = eltern_verweise(naht.orca("worktree", "show", *ziel)["worktree"])
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        warnungen.append(f"Manager #{nr}: Eltern-Eintrag am Ordner {ordner} unlesbar ({ascii_grund(exc)}); "
                         f"falls einer besteht, Handgriff: {loesen}")
    else:
        if pid or key:
            warnungen.append(f"Manager #{nr}: Ordner {ordner} traegt einen Eltern-Eintrag "
                             f"({ascii_grund(key or pid)}); Handgriff: {loesen}")
    return warnungen


def kind_einhaengen(naht, umgebung, ordner, eltern, *, eltern_umgebung=None, klon=None,
                    ergebnis=None, suche=None, angelegt=False, handgriff_freigabe=None, vorige=None):
    """Ein einziger Set-/Show-Weg fuer alle Rechnerpaare; bestehende Eltern bleiben.

    Ersetzt werden nur der belegte Klon-Platzhalter der Fern-Anlage --ohne-start und
    Verweise auf die Ordner, die `vorige()` liefert (#6593, Vorfahren ueber dem Ziel).
    Optionales ergebnis sammelt genau einen Status fuer die Kinder-Bilanz.
    handgriff_freigabe gibt die Sicherheitsentscheidung unabhaengig vom Text weiter.
    """
    ziel = (() if umgebung is None else ("--environment", umgebung)) + ("--worktree", "path:" + str(ordner))
    quer = umgebung != eltern_umgebung
    setzen = ("worktree", "set", *ziel, "--parent-worktree", eltern)
    if quer:
        setzen += ("--parent-environment", "local" if eltern_umgebung is None else eltern_umgebung)
    handgriff = subprocess.list2cmdline(["orca", *setzen, "--json"])

    def ende(status, grund=None, *, handgriff_erlaubt=True):
        if ergebnis is not None:
            ergebnis.append(status)
        if handgriff_freigabe is not None:
            handgriff_freigabe.append(handgriff_erlaubt)
        if grund is None:
            return ""
        meldung = f"Kind nicht eingehaengt ({ordner}): {ascii_grund(grund)}."
        if handgriff_erlaubt:
            meldung += f" Handgriff: {handgriff}"
        return meldung

    suche = TicketOrdnerSuche(naht) if suche is None else suche
    kind_wt = None
    setzen_versucht = False

    def lesen():
        nonlocal kind_wt
        wt = naht.orca("worktree", "show", *ziel)["worktree"]
        verweise = eltern_verweise(wt)
        kind_wt = wt
        return verweise

    def passend(ist, soll):
        if not isinstance(ist, str):
            return False
        repo, trenner, pfad = ist.partition("::")
        soll_repo, soll_trenner, soll_pfad = soll.partition("::")
        return bool(trenner and soll_trenner and pfad and soll_pfad
                    and repo == soll_repo and norm(pfad) == norm(soll_pfad))

    def klon_verweis(pid):
        if umgebung is None or klon is None or not pid:
            return False
        daten = suche.liste(umgebung)
        if daten is None:
            raise ValueError("Klon-Platzhalter nicht pruefbar: Rechner-Liste nicht einsehbar")
        haupt = eintrag_finden(daten["worktrees"], klon)
        return haupt is not None and haupt.get("hostId") == "local" and passend(pid, haupt["id"])

    def richtig(pid, key):
        # Historischer lokaler crossStore-Beleg bleibt gueltig (#5165).
        return ((key is not None and passend(key, "worktree:" + eltern[3:]))
                or (not quer and passend(pid, eltern[3:])))

    try:
        pid, key = lesen()
        if not quer and kind_wt.get("id") == eltern[3:]:
            return ende("kreis", "Kreis vermieden; Kind ist selbst Eltern; nichts gesetzt",
                        handgriff_erlaubt=False)
        # Jeder abweichende Eintrag hat Vorrang, auch neben einem passenden Verweis.
        fremder_key = key if key is not None and not passend(key, "worktree:" + eltern[3:]) else None
        fremde_pid = pid if pid and not passend(pid, eltern[3:]) and not klon_verweis(pid) else None
        konflikt = fremde_pid if fremde_pid is not None else fremder_key
        alt = vorige() if konflikt is not None and vorige is not None else []
        # Jeder abweichende Verweis muss passen; parentWorktreeId gilt nur auf dem Rechner des Kindes.
        umhaengen = (konflikt is not None
                     and (fremder_key is None
                          or any(passend(fremder_key, "worktree:" + e["id"]) for _, e in alt))
                     and (fremde_pid is None
                          or any(u == umgebung and passend(fremde_pid, e["id"]) for u, e in alt)))
        if konflikt is not None and not umhaengen:
            return ende("fremd", f"fremder Eltern-Verweis {konflikt!r}; nicht ueberschrieben; "
                        "vor dem Handgriff Bestand pruefen")
        if not umhaengen and richtig(pid, key):
            return ende("richtig")
        try:
            # Ein gerade angelegter Ordner hat keine Kinder: er kann nicht Vorfahr sein.
            # Orca erlaubt Eltern aus einem anderen Repo; Kreispruefung bleibt.
            if not angelegt:
                eltern_wt = suche.zeigen(eltern_umgebung, eltern)
                kind_paar = (umgebung, kind_wt["id"])
                vorfahren = suche.vorfahren(eltern_umgebung, eltern_wt, kind_paar)
                if kind_paar in vorfahren:
                    return ende("kreis", "Kreis vermieden; Kind ist Vorfahr der Eltern; nichts gesetzt",
                                handgriff_erlaubt=False)
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            return ende("fehler", f"Vorfahren-Kette unbekannt: {ascii_grund(exc)}; nichts gesetzt",
                        handgriff_erlaubt=False)
        setzen_versucht = True
        naht.orca(*setzen)
        pid, key = lesen()
        belegt = passend(key, "worktree:" + eltern[3:]) if quer else passend(pid, eltern[3:])
        if (not belegt
                or (key is not None and not passend(key, "worktree:" + eltern[3:]))
                or (pid and not passend(pid, eltern[3:]) and not klon_verweis(pid))):
            return ende("fehler", "Eltern-Verweis nach worktree set nicht belegt")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        return ende("fehler", f"Eltern-Verweis nicht belegt: {ascii_grund(exc)}",
                    handgriff_erlaubt=setzen_versucht)
    return ende("gesetzt")


def einhaengen(naht, nr):
    """Vorhandenes Kind von Hand einhaengen; nur frische Lesungen und hoechstens ein Set."""
    try:
        eltern_nr, _ = github_eltern_nummer(naht, nr)
    except Abbruch as exc:
        wahl = ElternWahl("unklar", grund=ascii_grund(exc))
        raise ElternWahlFehler(f"Eltern-Ticket nicht lesbar: {exc}", wahl) from exc
    if eltern_nr is None:
        raise Abbruch(f"Kind #{nr}: kein Eltern-Ticket auf GitHub; nichts gesetzt")

    suche = TicketOrdnerSuche(naht)
    lokal = suche.liste(None)
    if lokal is None:
        raise Abbruch("; ".join(suche.nicht_einsehbar))
    # Beide oertlichen Pfade aus demselben Snapshot belegen, unabhaengig vom Repo.
    # Ein ungueltiger Bestand darf auch durch einen Fern-Treffer nicht verschwinden.
    for nummer in (nr, eltern_nr):
        github_eltern_ordner(nummer, lokal["worktrees"], naht.basis())
    kinder = suche.finden(nr)
    if not kinder:
        grenzen = suche.nicht_einsehbar + suche.sichtgrenzen
        raise Abbruch(f"Kind-Ordner #{nr} fehlt im einsehbaren Bestand; nichts gesetzt"
                      + ("; " + "; ".join(grenzen) if grenzen else ""))
    if len(kinder) > 1:
        raise Abbruch(f"mehrere Kind-Ordner fuer #{nr}: " + ", ".join(
            f"{'local' if u is None else u}: {e['id']}" for u, e in kinder)
            + "; nichts gesetzt")
    kind_umgebung, kind = kinder[0]
    warnungen = []
    wahl = eltern_ordner_waehlen(naht, eltern_nr, suche, warnungen)
    return eltern_einhaengen(naht, nr, kind_umgebung, kind["path"], suche, wahl, warnungen)


def eltern_einhaengen(naht, nr, kind_umgebung, ordner, suche, wahl, warnungen,
                      *, sitzung=None, angelegt=False, klon=None):
    """Gemeinsamer Eltern-/Set-Kern; Handweg sucht Kind, Nachlauf kennt es schon.

    Die Wahl und der Snapshot stammen stets aus der frischen Eltern-Lesung des
    Aufrufers. Nur der Start-Nachlauf darf bei parent:null seinen Starter nehmen.
    Der Fernstart reicht seinen bereits belegten Klon auch ohne Fern-Eltern-Suche durch.
    """
    if klon is None:
        klon = suche.klone.get(kind_umgebung)
    if wahl.zustand == "kein":
        if sitzung is None:
            raise Abbruch(f"Kind #{nr}: kein Eltern-Ticket auf GitHub; nichts gesetzt")
        selektor = None
        wahl.handgriff = starter_handgriff(kind_umgebung, ordner, selektor)
        try:
            selektor = eltern_selektor(naht, sitzung, folge="Kind wird nicht eingehaengt; Start laeuft weiter")
            wahl.handgriff = starter_handgriff(kind_umgebung, ordner, selektor)
            status, freigabe = [], []
            meldung = kind_einhaengen(
                naht, kind_umgebung, ordner, selektor, suche=suche,
                klon=klon, ergebnis=status, angelegt=angelegt, handgriff_freigabe=freigabe)
            if not freigabe[0]:
                wahl.handgriff = ""
            if status[0] not in ("gesetzt", "richtig"):
                if status[0] in ("fremd", "kreis"):
                    return "WARNUNG: " + meldung
                wahl.grund = ascii_grund(meldung)
                raise ElternWahlFehler(meldung, wahl)
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            wahl.grund = ascii_grund(exc)
            raise ElternWahlFehler(str(exc), wahl) from exc
        ausgang = "eingehaengt" if status[0] == "gesetzt" else "schon richtig"
        return f"Kind #{nr} unter Starter {selektor}: {ausgang}"
    eltern_nr = wahl.nummer
    if wahl.zustand != "belegt":
        if wahl.zustand == "fehlt":
            text = (f"Eltern-Ordner #{eltern_nr} fehlt im einsehbaren Bestand; nichts gesetzt; "
                    f"{wahl.grund}; Kind #{nr} wird beim Start des Eltern-Tickets #{eltern_nr}"
                    " von selbst nachgehaengt, sofern es dann keinen anderen Eltern-Eintrag traegt")
        else:
            text = f"Kind #{nr}, Eltern-Ticket #{eltern_nr}: {wahl.grund}; nichts gesetzt"
        raise ElternWahlFehler(text, wahl)
    eltern = wahl.ziel
    grenzen = list(dict.fromkeys(suche.nicht_einsehbar + suche.sichtgrenzen))
    kind_folge = f"weitere Ordner desselben Kindes #{nr} dort nicht pruefbar"
    for warnung in warnungen:
        # Eltern-Hinweise nennen dieselben Quellen bereits: nur die Kind-Folge ergaenzen.
        if any(grenze in warnung for grenze in grenzen):
            warnung += "; " + kind_folge
        print(warnung, file=sys.stderr)
    ungenannt = [grenze for grenze in grenzen
                if not any(grenze in warnung for warnung in warnungen)]
    if ungenannt:
        print("HINWEIS: einziger belegter Kind-Ordner wird verwendet; Quelle: "
              + "; ".join(ungenannt) + "; Konsequenz: " + kind_folge, file=sys.stderr)
    eltern_umgebung, eltern_ordner = eltern
    status = []
    meldung = kind_einhaengen(
        naht, kind_umgebung, ordner, "id:" + eltern_ordner["id"],
        eltern_umgebung=eltern_umgebung, ergebnis=status, suche=suche,
        klon=klon, angelegt=angelegt, vorige=functools.cache(functools.partial(
            vorige_eltern, naht, eltern_nr, suche,
            lambda grund: print("WARNUNG: " + grund, file=sys.stderr))))
    if status[0] not in ("gesetzt", "richtig"):
        if sitzung is not None and status[0] in ("fremd", "kreis"):
            return "WARNUNG: " + meldung
        raise Abbruch(meldung)
    ausgang = "eingehaengt" if status[0] == "gesetzt" else "schon richtig"
    return f"Kind #{nr} unter Eltern-Ticket #{eltern_nr}: {ausgang}"


def kinder_nachhaengen(naht, nr, umgebung, ordner, suche):
    """Nach erfolgreichem auf: Unter-Tickets lesen; Fehler nehmen den Start nicht zurueck."""
    meldungen, gesetzt, fremd, kreise = [], [], [], []
    richtig = 0
    try:
        antwort = json.loads(naht.gh("issue", "view", str(nr), "--json", "subIssues,url"))
        daten = antwort["subIssues"]
        if daten is None or daten["nodes"] is None:
            return ""
        nodes, gesamt = daten["nodes"], daten["totalCount"]
        if not isinstance(nodes, list) or type(gesamt) is not int:
            raise ValueError("subIssues unlesbar")
        if len(nodes) < gesamt:
            meldungen.append(f"WARNUNG: Unter-Ticket-Liste unvollstaendig: {len(nodes)} nodes von {gesamt}")
        if not nodes:
            return "\n".join(meldungen)
        # Der Eltern-Ordner muss im aktuellen Lauf belegt sein, bevor irgendein Kind gesetzt wird.
        if umgebung is None:
            liste = suche.liste(None)
            if liste is None:
                raise ValueError("lokaler Eltern-Ordner nicht lesbar")
            eltern = eintrag_finden(liste["worktrees"], ordner)
        else:
            eltern = naht.orca("worktree", "show", "--environment", umgebung,
                               "--worktree", "path:" + str(ordner))["worktree"]
        if not isinstance(eltern, dict) or not isinstance(eltern.get("id"), str):
            raise ValueError("gestarteter Eltern-Ordner ohne belegte Id")
        eltern_url = antwort["url"]
        if not isinstance(eltern_url, str) or "/issues/" not in eltern_url:
            raise ValueError("GitHub-Eltern-URL unlesbar")
        github_repo = eltern_url.rsplit("/issues/", 1)[0].casefold()
        fehlt_offen = False
        # Erst beim ersten abweichenden Eintrag bestimmt, hoechstens einmal je Start.
        vorige = functools.cache(functools.partial(
            vorige_eltern, naht, int(nr), suche, lambda grund: meldungen.append("WARNUNG: " + grund)))

        for node in nodes:
            try:
                url = node["url"]
                if not isinstance(url, str) or "/issues/" not in url:
                    raise ValueError("Unter-Ticket-URL unlesbar")
                if url.rsplit("/issues/", 1)[0].casefold() != github_repo:
                    continue
                kind_nr = node["number"]
                if type(kind_nr) is not int:
                    raise ValueError("Unter-Ticket-Nummer unlesbar")
                ortsreste = []
                treffer = suche.finden(kind_nr, ortsreste=ortsreste)
                if node["state"] == "OPEN":
                    meldungen.extend("WARNUNG: Unter-Ticket: " + rest for rest in ortsreste)
                if not treffer and node["state"] == "OPEN":
                    fehlt_offen = True
                for kind_umgebung, e in treffer:
                    status = []
                    warnung = kind_einhaengen(
                        naht, kind_umgebung, e["path"], "id:" + eltern["id"],
                        eltern_umgebung=umgebung, klon=suche.klone.get(kind_umgebung), ergebnis=status,
                        suche=suche, vorige=vorige)
                    if status[0] == "gesetzt":
                        gesetzt.append(f"#{kind_nr}")
                    elif status[0] == "richtig":
                        richtig += 1
                    elif status[0] == "fremd":
                        fremd.append(f"#{kind_nr}")
                    elif status[0] == "kreis":
                        kreise.append(f"#{kind_nr}")
                    if warnung:
                        meldungen.append("WARNUNG: " + warnung)
            except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
                meldungen.append(f"WARNUNG: Unter-Ticket nicht eingehaengt: {ascii_grund(exc)}")
        if fehlt_offen and (suche.nicht_einsehbar or suche.sichtgrenzen):
            meldungen.append("WARNUNG: " + "; ".join(suche.nicht_einsehbar + suche.sichtgrenzen))
        bilanz = []
        if gesetzt:
            bilanz.append("Kinder eingehaengt: " + ", ".join(gesetzt))
        if richtig:
            bilanz.append(f"schon richtig: {richtig}")
        if fremd:
            bilanz.append("anderer Verweis unveraendert: " + ", ".join(fremd))
        if kreise:
            bilanz.append("Kreis vermieden, unveraendert: " + ", ".join(kreise))
        if bilanz:
            meldungen.append("; ".join(bilanz))
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        meldungen.append(f"WARNUNG: Kinder nicht nachgehaengt: {ascii_grund(exc)}; Start bleibt erfolgt")
    return "\n".join(meldungen)


def fern_bestand_vor_ort(nr):
    """Reine Bestandslesung, als Funktion an alte Klone mitgeschickt.

    Nur bestehende Klon-APIs; nur der letzte Steuertext wird transportiert, die
    Planer-Grammatik bleibt beim Aufrufer. Unlesbare Dateien sind keine leeren Belege.
    """
    naht = Naht()
    ziele = [z for z in worktrees(naht) if z.nr == str(nr)]
    if len(ziele) != 1:
        raise ValueError(f"Fern-Bestand nicht eindeutig: {len(ziele)} Ordner zu #{nr}")
    ordner = ziele[0].pfad
    text = (Path(ordner) / "Auftrag.md").read_text(encoding="utf-8")
    return [naht.rolle(ordner), text.rpartition("## Erster Schritt\n")[2]
            if "## Erster Schritt\n" in text else ""]


def fern_bestand_lesen(naht, nr, umgebung):
    """Rolle und oertliche Planer-Quelle in genau einem lesenden Fern-Lauf."""
    import nachzug
    aufruf = f"json.dumps(fern_bestand_vor_ort({str(nr)!r}))"
    roh = fern_lauf(naht, umgebung, str(nr), (), aufruf,
                    ort_name(umgebung), befehl="neustart", mitgeschickt=(fern_bestand_vor_ort,),
                    vorfahr_pruefen=False)
    daten = json.loads(roh)
    if (not isinstance(daten, list) or len(daten) != 2 or daten[0] not in ROLLEN
            or not isinstance(daten[1], str)):
        raise ValueError(f"wirksamer Fern-Bestand unlesbar: {daten!r}")
    return daten[0], nachzug._steuertext(daten[1])


def fern_rolle_lesen(naht, nr, umgebung):
    """Reine Rollenlesung nach der Vorbereitung, falls deren Rollenbeleg fehlt.
    Vor der Zuordnung liest fern_bestand_lesen() Rolle und Planer-Quelle gemeinsam.
    Die Ausdrucks-APIs gibt es bereits im alten Klon.
    """
    aufruf = f"json.dumps([Naht().rolle(z.pfad) for z in worktrees(Naht()) if z.nr == {str(nr)!r}])"
    roh = fern_lauf(naht, umgebung, str(nr), (), aufruf, ort_name(umgebung), befehl="neustart",
                    vorfahr_pruefen=False)
    rollen = json.loads(roh)
    if not isinstance(rollen, list) or len(rollen) != 1 or rollen[0] not in ROLLEN:
        raise ValueError(f"wirksame Fern-Rolle nicht eindeutig: {rollen!r}")
    return rollen[0]


def fern_starten(naht, args, sitzung, rolle, klon=None):
    """Koordinator: Code aus ks-bau, bei Schalter/Ordner/erkanntem Weg alt aus kalter-stern.

    Das Ordner-Dach und Einhaengen behalten den kalter-stern-Klon. Am Ziel werden
    erst Dateien angelegt, dann die Sitzung als Chat gestartet (`agent launch`).

    Jede erfolgreiche running-Antwort des Razers ist ein Lebenszeichen, auch ohne neue Zeile.
    Ein haengender Python-Prozess wird vom Mini/Hans per Abbruch beendet, nicht per Stoppuhr.
    """
    umgebung = args.rechner
    starter = "orca_session_id:" + sitzung
    ort = ort_name(umgebung)
    warnungen = []
    eltern = None
    eltern_fehler = None
    try:
        eltern = eltern_selektor(naht, sitzung, folge="Kind wird nicht eingehaengt; Fern-Start laeuft weiter")
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        eltern_fehler = str(exc)
    # GL-31 E2: Nummer des Starter-Tickets am Haupt-PC bestimmen (aus demselben Eltern-Selektor wie das
    # Einhaengen, #4029); der entfernte `auf` schreibt sie, damit die Fern-Sitzung per Kommentar an dieses
    # Ticket melden kann, wenn kein Planer belegt ist. Nicht bestimmbar: laut, kein Abbruch.
    if eltern is not None:
        starter_ticket, grund = starter_nummer(eltern)
    else:
        starter_ticket, grund = None, eltern_fehler
    if starter_ticket is None:
        warnungen.append(f"Starter-Ticket nicht eingetragen (kein Weckruf des Starters bei FERTIG): {grund}")
    suche = TicketOrdnerSuche(naht)
    # Herkunft vor der Anlage lesen, ohne Repo-Grenze fuer Eltern oder Kinder.
    try:
        try:
            klon = klon or klon_pfad(naht, umgebung)
        except Abbruch as exc:
            fern_start_ausfall(exc, umgebung, args.nr, klon, sitzung, args.rolle, starter_ticket)
            raise
        ziel_liste = suche.liste(umgebung)
        code_klon, _ = fern_start_klon(naht, umgebung, args.nr,
                                       ziel_liste["worktrees"] if ziel_liste is not None else None,
                                       klon, sitzung, args.rolle, starter_ticket)
    except Abbruch as exc:
        raise Abbruch("\n".join([*(f"WARNUNG: {w}" for w in warnungen), str(exc)])) from exc
    bestand = ziel_liste is None or any(suche.ist_fern_ticket(e, args.nr, klon)
                                         for e in ziel_liste["worktrees"])
    fern_belege = []

    def bestand_beleg():
        fern_belege.append(fern_bestand_lesen(naht, args.nr, umgebung))
        return fern_belege[-1]

    planer_warnungen = planer_zuordnen(
        naht, args.nr, rolle=args.rolle if bestand else rolle, rolle_angegeben=args.rolle is not None,
        starter=starter_ticket, starter_rolle=starter_rolle_lesen(naht, eltern) if eltern is not None else None,
        bestand_lesen=bestand_beleg if bestand else None)
    warnungen.extend(planer_warnungen)
    for warnung in planer_warnungen:
        print(f"WARNUNG: {warnung}", file=sys.stderr)
    ersatz = fern_ersatz(args.nr, sitzung, args.rolle, umgebung, code_klon, starter_ticket)
    # PowerShell-Literale: keine Interpolation von Sitzung/Benutzerargumenten im Fern-Terminal.
    def ps(text):
        return "'" + str(text).replace("'", "''") + "'"

    argumente = ["auf", args.nr, "--starter", starter, "--ohne-start"]
    if args.rolle:
        argumente += ["--rolle", args.rolle]
    if starter_ticket is not None:
        argumente += ["--starter-ticket", str(starter_ticket)]
    befehl = ("& { $ksExit = 1; try { "
              f"Set-Location -LiteralPath {ps(code_klon)} -ErrorAction Stop; "
              + fern_weg_zuweisung()
              + "python scripts/orca_ticket.py " + " ".join(ps(a) for a in argumente)
              + "; $ksExit = $LASTEXITCODE } catch { Write-Output $_; $ksExit = 1 } "
              'finally { Write-Output ("KS_AUF_ENDE " + $ksExit) } }')
    handle = None
    ausgabe = []
    fehler = None
    ordner = None
    angelegt = False
    ordner_angelegt = None  # Alter Ziel-Klon ohne Marker: Vorab-Liste, sonst konservativ Bestand.
    erreichbar = None
    ort_falsch = None
    try:
        antwort = naht.orca("terminal", "create", "--environment", umgebung,
                            "--worktree", "path:" + code_klon, "--shell", "powershell.exe",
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
                if zeile.startswith("KS_AUF_ORDNER "):
                    beleg = json.loads(zeile[len("KS_AUF_ORDNER "):])
                    if not isinstance(beleg, dict) or type(beleg.get("angelegt")) is not bool:
                        raise ValueError("Ordner-Herkunftsbeleg unlesbar")
                    ordner_angelegt = beleg["angelegt"]
                if zeile.startswith("KS_AUF_ERREICHBAR "):
                    beleg = json.loads(zeile[len("KS_AUF_ERREICHBAR "):])
                    if (not isinstance(beleg, dict) or not isinstance(beleg.get("ordner"), str)
                            or not beleg["ordner"] or not isinstance(beleg.get("sitzungen"), str)
                            or ("rolle" in beleg and beleg["rolle"] is not None
                                and not isinstance(beleg["rolle"], str))
                            or ("rolle_fehler" in beleg and not isinstance(beleg["rolle_fehler"], str))):
                        raise ValueError("Erreichbarkeits-Beleg unlesbar")
                    erreichbar = beleg
                if zeile.startswith("KS_AUF_ORT_FALSCH "):
                    beleg = json.loads(zeile[len("KS_AUF_ORT_FALSCH "):])
                    if (not isinstance(beleg, dict) or not isinstance(beleg.get("ist"), str)
                            or not isinstance(beleg.get("soll"), str)
                            or not beleg["ist"] or not beleg["soll"]):
                        raise ValueError("Ort-Falsch-Beleg unlesbar")
                    ort_falsch = beleg
                if re.fullmatch(r"KS_AUF_ENDE -?\d+", zeile):
                    ende = int(zeile.split()[1])
            if ende is not None:
                if erreichbar is not None:
                    ordner = erreichbar["ordner"]
                elif ende != 0 or not ordner:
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
        if ort_falsch is not None:
            # Fund 12: falscher Ort am Ziel - kein Handstart-Ersatztext, der genau dorthin fuehrt.
            zusatz = (f"Code-Ordner liegt am falschen Ort: Ist {ort_falsch['ist']}, "
                      f"Soll {ort_falsch['soll']}. " + _ort_ausweg(args.nr, _auf_wiederholungsbefehl(args.nr, args), umgebung))
        else:
            zusatz = ersatz
        raise Abbruch(f"Fern-Anlage fehlgeschlagen: {fehler}\n{ort}-Ausgabe:\n"
                      + "\n".join("    " + z for z in ausgabe) + "\n" + zusatz)
    # Erfolgreiche Fern-Anlage belegt Erreichbarkeit: den gescheiterten
    # Ziel-Snapshot genau einmal erneuern (Bestand vor #5444, kein Eltern-Versuch).
    if ziel_liste is None:
        suche.listen.pop(umgebung, None)
        suche.nicht_einsehbar = [g for g in suche.nicht_einsehbar
                                if not g.startswith(f"nicht einsehbar ({umgebung}:")]
        suche.liste(umgebung)
    if ordner_angelegt is not None:
        bestand = not ordner_angelegt

    def wirksame_rolle():
        """#6243: --rolle, sonst der gelesene Beleg, sonst bei Bestand genau eine Fern-Lesung."""
        if args.rolle or not bestand:
            return rolle
        if fern_belege:
            return fern_belege[-1][0]
        try:
            gelesen = fern_rolle_lesen(naht, args.nr, umgebung)
            if gelesen not in ROLLEN:
                raise ValueError(f"unbekannte Rolle: {gelesen!r}")
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            folge = "Start mit" if erreichbar is None else "nichts gestartet,"
            warnungen.append(f"Fern-Rolle nicht gelesen: {exc}; {folge} bisheriger Rolle {rolle}")
            return rolle
        return gelesen

    if erreichbar is not None:
        text = f"#{args.nr}: Ticket-Ordner: {ordner}; {erreichbar['sitzungen']}; nichts gestartet"
        if args.rolle:
            if erreichbar.get("rolle") != args.rolle:
                if "rolle" not in erreichbar:
                    grund = ("Rollen-Beleg fehlt; vermutlich veralteter Klon am Ziel "
                             f"({umgebung}, {code_klon}); dort git pull --ff-only ausführen")
                else:
                    grund = f"Rollen-Beleg {erreichbar['rolle']!r} stimmt nicht mit {args.rolle!r} überein"
                    if "rolle_fehler" in erreichbar:
                        grund += ": " + erreichbar["rolle_fehler"]
                raise Abbruch("\n".join([*(w if w.startswith("HINWEIS:") else "WARNUNG: " + w
                                          for w in warnungen),
                                        text + f"; Rolle {args.rolle} nicht gesetzt: {grund}"]))
            text += (f"; Rolle {args.rolle} gesetzt, Auftrag.md blieb sonst unverändert; "
                     "der offene Chat liest die neue Rolle erst nach einer Nachricht oder `wieder`")
        # Hier wird nichts eingehaengt; ein Manager mit Eltern-Belegen wird trotzdem gemeldet.
        if wirksame_rolle() == ROLLE_MANAGER:
            warnungen.extend(manager_widersprueche(naht, args.nr, umgebung=umgebung, ordner=ordner))
        print("\n".join([*(w if w.startswith("HINWEIS:") else "WARNUNG: " + w
                            for w in warnungen), text]), flush=True)
        return kinder_nachhaengen(naht, args.nr, umgebung, ordner, suche)
    # Die wirksame Rolle eines Bestands steht vor der Eltern-Wahl fest (#6243: Manager ohne Eltern).
    rolle = wirksame_rolle()
    # Erst jetzt Eltern bestimmen: eine bereits erreichbare Sitzung wird gar nicht
    # umgehaengt und bekommt deshalb auch keine Warnung ueber eine fiktive Einhaengung.
    wahl = None
    eltern_umgebung = None
    if rolle == ROLLE_MANAGER:
        warnungen.extend(manager_widersprueche(naht, args.nr, umgebung=umgebung, ordner=ordner))
        eltern = None
    else:
        wahl = eltern_aufloesen(naht, args.nr, suche, warnungen)
        if wahl.zustand == "belegt":
            eltern_umgebung, eintrag = wahl.ziel
            eltern = "id:" + eintrag["id"]
        elif wahl.zustand == "kein":
            wahl.handgriff = starter_handgriff(umgebung, ordner, eltern)
            if eltern_fehler is not None:
                wahl.grund = ascii_grund(eltern_fehler)
        else:
            eltern = None
    if eltern is not None and not wahl.grund:
        status, freigabe = [], []
        vorige = None  # Starter-Ersatz (parent:null) ersetzt nichts.
        if wahl.zustand == "belegt":
            vorige = functools.cache(functools.partial(
                vorige_eltern, naht, wahl.nummer, suche, warnungen.append))
        warnung = kind_einhaengen(naht, umgebung, ordner, eltern, vorige=vorige,
                                 eltern_umgebung=eltern_umgebung, klon=klon, suche=suche,
                                 angelegt=not bestand, ergebnis=status, handgriff_freigabe=freigabe)
        if not freigabe[0]:
            wahl.handgriff = ""
        if warnung:
            if status[0] in ("fremd", "kreis"):
                warnungen.append(warnung)
            else:
                wahl.grund = ascii_grund(warnung)
    # Erst die Start-Meldung zeigen, dann nachhaengen (#5327); nur `auf`, nie `neustart`.
    try:
        print(fern_launchen(naht, umgebung, args.nr, ordner, rolle, None,
                            ersatz=ersatz, warnungen=warnungen), flush=True)
    except Abbruch as exc:
        laut = wahl.warnung(args.nr, bestand) if wahl is not None else ""
        raise Abbruch(str(exc) + ("\n" + laut if laut else "")) from exc
    nachlauf = eltern_nachlauf(naht, args.nr, wahl, bestand, umgebung, ordner, sitzung, klon=klon)
    return "\n".join(z for z in (nachlauf, kinder_nachhaengen(naht, args.nr, umgebung, ordner, suche)) if z)


def fern_launchen(naht, umgebung, nr, ordner, rolle, titel, *, ersatz="", warnungen=(), start_beleg=None):
    """Gemeinsamer Chat-Start fuer auf/neustart; genau ein Launch, nie Rueckbenennen."""
    ort = ort_name(umgebung)
    warnungen = list(warnungen)
    modell_aufloesen("claude", None)  # Fern-Start ohne Modell: derselbe Kontogrund.
    # GL-31 E1: derselbe Aufruf wie am Haupt-PC (`sitzung_launchen`) plus `--environment`; kein
    # `--keep-open`, kein `--spec`, kein `worker-start`. Scheitert er, bricht `auf --rechner` laut ab
    # (kein stiller Rueckfall auf den Worker-Weg, der Orca-Fehlertext wird durchgereicht).
    launch_befehl = None
    try:
        if titel is None:  # auf behaelt seine bisherige Ticket-Lesung innerhalb der Fehlergrenze
            issue = naht.ticket_holen(nr, None, None, None, None)
            titel = issue["title"]
        launch_befehl = ("agent", "launch", "--environment", umgebung, "--agent", "claude",
                         "--surface", "chat", "--worktree", "path:" + ordner,
                         "--prompt", sitzungs_prompt(rolle, nr, titel, ordner))
        antwort = naht.orca(*launch_befehl)
        sid = launch_sitzungs_id(antwort)
        if not sid:
            raise Abbruch(f"Start ohne Sitzungs-Id in der Antwort: {antwort}")
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        handgriff = (subprocess.list2cmdline(["orca", *launch_befehl, "--json"])
                     if launch_befehl is not None else ersatz)
        raise Abbruch(f"Start-Zustand unklar: {exc}\n"
                      f"Angelegter {ort}-Ordner: {ordner}; nichts geloescht; kein zweiter Start. Vor "
                      f"Wiederholung pruefen: `orca agent list --environment {umgebung} "
                      f"--worktree path:{ordner}` (bei Fehlertext mit operationId: `--retry-launch`).\n"
                      f"Start von Hand: {handgriff}\n{ersatz}"
                      + "".join("\nWARNUNG: " + w for w in warnungen)) from exc
    try:
        naht.orca("chat", "rename", "--environment", umgebung, "--session", sid,
                  "--name", f"#{nr} {titel}")
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        warnungen.append(f"Chat-Name nicht gesetzt: {exc}")
    try:
        state = fern_chat_pruefen(naht, umgebung, ordner, sid, ort)
    except Abbruch as exc:
        raise Abbruch(str(exc) + "".join("\nWARNUNG: " + w for w in warnungen)) from exc
    if start_beleg is not None:
        start_beleg["neue_sitzung"] = sid
    text = (f"#{nr}: Ticket-Ordner: {ordner} · Sitzung: {sid} · Host: {umgebung} · "
            f"{oberflaeche_text(antwort)}")
    if state == "blocked":
        text += f"\nwartet auf Bestätigung am {ort} (state={state})"
    text += f'\nFolgeauftrag: orca agent send --environment {umgebung} orca_session_id:{sid} "<Text>"'
    return "\n".join([*(w if w.startswith("HINWEIS:") else "WARNUNG: " + w
                        for w in warnungen), text])


def anlage_wiederaufnahme():
    """Orca-Hilfe create: retry ist nur Beitritt/Replay, nie automatische Neuanlage.

    Die Form der Kennung im runtime_timeout ist ungemessen; volle Antwort beibehalten.
    """
    return ("Zur Wiederaufnahme: `orca worktree create ... --retry-request "
            "<id aus der urspruenglichen Fehlermeldung>` (greift nur, solange Orca das Anlegen "
            "noch fuehrt; sonst meldet Orca `retry_not_replayable`). "
            "Der Besitzer prueft den Ordner und sichert erhaltenswerte Aenderungen; "
            "danach reparieren oder neu anlegen.")


def _zweig_steht(naht, name, sha, cwd=None):
    """Steht der lokale Zweig `name` im Repo `cwd` genau auf `sha`?"""
    return naht.git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}", erlaubt=(0, 1),
                    **_cw(cwd)).stdout.strip() == sha


def _zweig_ausgecheckt(naht, name, cwd=None):
    """Fuehrt ein Arbeitsordner des Repos (auch ein verwaister Eintrag) den Zweig `name`?"""
    liste = naht.git("worktree", "list", "--porcelain", "-z", **_cw(cwd)).stdout
    return f"branch refs/heads/{name}" in liste.split("\0")


def ruhe_zweig_suchen(naht, nr, weiter, cwd=None):
    """E4 (a), (b), U6 F4: vor `orca worktree create` den gesicherten Ticket-Zweig suchen (auch ohne Ruhe-Vermerk).

    Lokaler Zweig `ticket/<nr>-*` ohne Ordner ist kein Hindernis, wenn er der einzige ist, Name und Kopf dem
    einzigen Zweig auf origin gleichen und kein Arbeitsordner ihn ausgecheckt hat; er gilt dann als gesichert.
    Sonst Abbruch: Er kann Arbeit tragen, die auf origin fehlt. Kein Remote-Zweig: None (heutiger Weg).
    Genau einer: frisch geholt, (Name, Kopf). Mehrere: Abbruch. Keine eigenen Zeitgrenzen (Quelle: Kopf-Text).
    `cwd` (B'7.3b (e)): das Repo, in dem gesucht wird (ks-bau-Klon oder Papier-Grundkopie)."""
    kw = _cw(cwd)
    lokal = naht.git("branch", "--list", f"ticket/{nr}-*", "--format=%(refname:short)", **kw).stdout.split()
    remote = _remote_ticket_zweige(naht, nr, cwd)
    if lokal and not (len(remote) == 1 and lokal == [remote[0][0]] and _zweig_steht(naht, *remote[0], cwd)
                      and not _zweig_ausgecheckt(naht, remote[0][0], cwd)):
        raise Abbruch(f"Ticket #{nr}: lokaler Zweig ohne Ordner ({', '.join(lokal)}): erst "
                      f"`python scripts/orca_ticket.py ruhen --ticket {nr} --hans-wort ...` (sichert und "
                      f"räumt ihn); nichts angelegt{weiter('Ordner nicht')}")
    if not remote:
        return None
    if len(remote) > 1:
        raise Abbruch(f"Ticket #{nr}: mehrere gesicherte Zweige auf origin: "
                      f"{', '.join(f'{n}@{s[:12]}' for n, s in remote)}; nichts angelegt{weiter('Ordner nicht')}")
    name, sha = remote[0]
    naht.git("fetch", "origin", f"refs/heads/{name}:refs/remotes/origin/{name}", **kw)
    if naht.git("rev-parse", f"origin/{name}", **kw).stdout.strip() != sha:
        raise Abbruch(f"Ticket #{nr}: origin bewegt sich ({name}); nichts angelegt{weiter('Ordner nicht')}")
    return name, sha


def ruhe_ordner_pruefen(naht, nr, ordner, zweig, weiter):
    """E4 (d): ein VORHANDENER Ordner eines geruhten Tickets (Ruhe-Vermerk am Ticket) startet nur, wenn
    sein Zweig der gesicherte origin-Zweig ist und sein Kopf den frisch gelesenen Remote-Kopf enthaelt
    (gleich oder voraus). Verglichen wird mit dem Remote-Kopf, nicht mit der SHA im Vermerk: der Vermerk
    veraltet nach weiterer Arbeit. Ohne Vermerk oder ohne Remote-Zweig bleibt alles wie heute."""
    if not _ruht_marken(_verworfen_kommentare(naht, nr), nr):
        return
    remote = _remote_ticket_zweige(naht, nr)
    if not remote:
        return
    ist = f"{zweig}@{naht.git('rev-parse', 'HEAD', cwd=ordner).stdout.strip()[:12]}"
    soll = ", ".join(f"{n}@{s[:12]}" for n, s in remote)
    if len(remote) == 1:
        name, sha = remote[0]
        _remote_holen(naht, name, sha)
        if zweig == name and naht.git("merge-base", "--is-ancestor", sha, "HEAD", cwd=ordner,
                                      erlaubt=(0, 1)).returncode == 0:
            return
    raise Abbruch(f"Ticket #{nr} ruht: Ordner {ordner} weicht vom gesicherten Zweig ab ({ist} statt {soll}); "
                  f"Sitzung nicht gestartet; erst `python scripts/orca_ticket.py ruhen --ticket {nr} "
                  f"--hans-wort ...` (räumt den Ordner, origin/{remote[0][0]} bleibt){weiter('Ordner steht')}")


def _papier_gesichert_suchen(naht, nr, weiter, code_ordner=None):
    """Gesicherter Papier-Zweig eines `ks-bau`-Tickets, unabhaengig von Ruhe-Vermerk und Code-Ordner.
    `None`, wenn der Papier-Ordner schon steht oder kein Zweig auf origin liegt."""
    from ticket_sitzung import PAPIER_PROJEKT
    if os.path.lexists(naht.papier_soll(nr)):                  # Runde 3 (cr-3): derselbe Soll-Pfad, an dem `auf` unten anlegt
        return None
    return ruhe_zweig_suchen(naht, nr, weiter, cwd=Path(naht.grundkopie_pfad(PAPIER_PROJEKT)))


def _git_eintraege(naht, repo):
    """[Ziel] aller Eintraege von `git worktree list` in `repo`, auch verwaiste und Papier-Ordner; fehlt die
    Grundkopie, leer. Eine unlesbare Liste endet als `Abbruch`."""
    if not (repo / ".git").exists():
        return []
    ziele, pfad, zweig, prunable = [], None, None, False
    for zeile in naht.git("worktree", "list", "--porcelain", "-z", cwd=repo).stdout.split("\0"):
        if zeile.startswith("worktree "):
            pfad = Path(zeile[9:])
        elif zeile.startswith("branch refs/heads/"):
            zweig = zeile[len("branch refs/heads/"):]
        elif zeile == "prunable" or zeile.startswith("prunable "):
            prunable = True
        elif not zeile and pfad is not None:
            ziele.append(Ziel(pfad, zweig, prunable, repo))
            pfad, zweig, prunable = None, None, False
    return ziele


@dataclass(frozen=True)
class WegWechsel:
    """Vor jeder Wirkung gelesener Stand des Wechsels: je Seite `(Zweig, Zielkopf)` und schon stehende Ordner."""
    code: tuple | None
    code_lokal: bool
    code_ordner: Path | None
    papier: tuple | None
    papier_lokal: bool
    papier_ordner: Path | None


def weg_wechsel_pruefen(naht, args):
    """`auf --weg ks-bau`: fuer ein bestehendes Ticket ohne Ordner oder zum Zu-Ende-Fuehren eines halben Wechsels.
    Zielzweig und Zielkopf beider Seiten kommen aus lokal und origin (weiterer Stand); auseinandergelaufen,
    verschieden benannt oder mehrere Namen: Abbruch. Stehen darf nur ein Code-Ordner am `ks-bau`-Weg bzw. ein
    Papier-Ordner, je auf dem Zielzweig; jeder andere stehende oder bei Git gefuehrte Ordner: Abbruch.
    Veraendert keinen Zweig und keinen Ordner."""
    from ticket_sitzung import PAPIER_PROJEKT, WERKZEUG_PROJEKT
    if args.titel or args.rechner or args.nr is None:
        raise Abbruch("--weg gilt nur fuer `auf <nr>` eines bestehenden Tickets, nicht mit --titel oder --rechner; "
                      "nichts geaendert")
    nr = str(args.nr)
    klon = Path(naht.grundkopie_pfad(WERKZEUG_PROJEKT))
    haupt = Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
    code_orte = _ticket_orte(wurzeln.CODE_ORDNERNAME, nr, naht.basis())
    papier_orte = [*_ticket_orte_papier(nr), Path(naht.papier_soll(nr))]
    code_norm, papier_norm = ({norm(p) for p in orte} for orte in (code_orte, papier_orte))

    def weiter(_stand):
        return ""                                 # `--titel` ist oben abgewiesen: kein neu angelegtes Ticket zu nennen

    papier, papier_lokal = _papier_zweig_wechsel(naht, nr, weiter, haupt)
    code, code_lokal = (_papier_zweig_wechsel(naht, nr, weiter, klon, "Code") if (klon / ".git").exists()
                        else (None, False))
    if code is not None and papier is not None and code[0] != papier[0]:
        raise Abbruch(f"Ticket #{nr}: Code-Zweig {code[0]} und Papier-Zweig {papier[0]} heissen verschieden; "
                      "nichts angelegt")
    name = (papier or code or (None,))[0]
    # Beide Grundkopien, unabhaengig davon, aus welchem Repo das Skript laeuft (`worktrees()` fuehrt kein Papier).
    code_liste, papier_liste = (
        {norm(z.pfad): z for z in _git_eintraege(naht, repo)
         if z.nr == nr or norm(z.pfad) in code_norm | papier_norm} for repo in (klon, haupt))
    funde = {norm(z.pfad): z.pfad for z in worktrees(naht, nr=nr) if z.nr == nr}
    funde.update({k: z.pfad for liste in (code_liste, papier_liste) for k, z in liste.items()})
    with _orts_fehler():
        funde.update({norm(p): p for p in (*code_orte, *papier_orte) if wurzeln.pfad_steht(p)})

    def passt(z):
        return name is not None and z is not None and not z.prunable and z.zweig == name and z.pfad.is_dir()

    def verwaist(k):
        """Grundkopie, wenn `k` ein von Hand geloeschter Ordner am eigenen Ort auf dem Zielzweig ist."""
        for orte, liste, repo in ((code_norm, code_liste, klon), (papier_norm, papier_liste, haupt)):
            z = liste.get(k)
            if k in orte and z is not None and z.prunable and z.zweig == name and not os.path.lexists(z.pfad):
                return repo
        return None

    code_ordner, papier_ordner = None, None
    fremd, austragen = [], []
    for k, pfad in funde.items():
        if k in code_norm and passt(code_liste.get(k)) and weg_erkennen(naht, nr, pfad) == "ks-bau":
            code_ordner = Path(pfad)
        elif k in papier_norm and passt(papier_liste.get(k)):
            papier_ordner = Path(pfad)
        else:
            fremd.append(str(pfad))
            repo = verwaist(k)
            if repo is not None:
                austragen.append(f'`git -C "{repo}" worktree remove "{pfad}"`')
    if fremd and len(austragen) == len(fremd):     # nur dann fuehrt genau diese Folge weiter
        raise Abbruch(f"Ticket #{nr}: Ordner von Hand geloescht, Git fuehrt ihn noch. Weiter mit "
                      f"{', '.join(austragen)}, danach `{_auf_wiederholungsbefehl(args.nr, args)}`; nichts geaendert")
    if fremd:
        raise Abbruch(f"Ticket #{nr}: --weg gilt nur ohne Ordner des Tickets oder zum Zu-Ende-Fuehren eines halben "
                      f"Wechsels; es steht oder ist bei Git noch gefuehrt: {', '.join(sorted(fremd))}. Denselben "
                      f"Befehl ohne --weg wiederholen oder zuerst "
                      f"`python scripts/orca_ticket.py ruhen --ticket {nr} --hans-wort ...`; nichts geaendert")
    return WegWechsel(code, code_lokal, code_ordner, papier, papier_lokal, papier_ordner)


class SitzungUnlesbar(Abbruch):
    """Der Sitzungs-Stand eines stehenden Ordners ist nicht lesbar: nie dasselbe wie "keine Sitzung"."""


def _wechsel_belegt(naht, nr, stand):
    """Erreichbare Sitzungen (Einordnung wie beim Start) als `(im_weg, nur_papier)`: `im_weg` stehen dem noch
    offenen Wechsel im Weg; `nur_papier` sind die bei fertigem Endzustand allein im Papier-Ordner erreichbaren
    (die Sitzungs-Pruefung beim Start liest sie nicht). Kennt Orca einen stehenden Ordner noch nicht
    (`selector_not_found`), entscheidet die vollstaendige, auf den Ordner gefilterte Liste (`lokaler_beleg`:
    der Ordner steht hier)."""
    seiten = [(ordner, seite) for ordner, seite in ((stand.code_ordner, stand.code),
                                                    (stand.papier_ordner, stand.papier)) if ordner is not None]
    gefunden, im_code = [], False
    for ordner, _seite in seiten:
        try:
            try:
                erreichbar, _beendet = sitzungen_teilen(naht, ordner)
            except OrcaAusfall as exc:
                if orca_fehler_code(str(exc)) != "selector_not_found":
                    raise
                erreichbar, _beendet = sitzungen_teilen(naht, ordner, lokaler_beleg=True)
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            raise SitzungUnlesbar(f"Ticket #{nr}: Sitzungs-Stand im Ordner {ordner} nicht lesbar; nichts angelegt, "
                                  f"nichts vorgezogen: {exc}") from exc
        gefunden += [f"Sitzung {a.get('orcaSessionId') or 'ohne Id'} ({a.get('state')}) im Ordner {ordner}"
                     for a in erreichbar]
        im_code = im_code or (ordner == stand.code_ordner and bool(erreichbar))
    if not gefunden:
        return [], []
    fertig = (stand.code_ordner is not None                  # Endzustand: ohne Papier-Zweig der Code-Ordner allein
              and (stand.papier is None or stand.papier_ordner is not None)
              and all(seite is None or naht.git("merge-base", "--is-ancestor", seite[1], "HEAD", cwd=ordner,
                                                erlaubt=(0, 1)).returncode == 0
                      for ordner, seite in seiten))
    if not fertig:
        return gefunden, []
    return [], [] if im_code else gefunden


def _wechsel_vorpruefung(naht, args, gilt=lambda stand: True):
    """Die EINE lesende Vorpruefung des Wechsels (Ordner, Zweige, Sitzungen) fuer den Befehl mit `--weg` und
    jeden Hinweis, der ihn nennt. Rueckgabe `(Stand, im_weg, nur_papier)` wie `_wechsel_belegt`; passt der
    Stand nicht zu `gilt`, ohne Sitzungs-Lesung `(Stand, None, None)`."""
    stand = weg_wechsel_pruefen(naht, args)
    return (stand, *(_wechsel_belegt(naht, args.nr, stand) if gilt(stand) else (None, None)))


def _hinweis_vorpruefung(naht, args, exc, gilt, unlesbar=lambda exc, grund: Abbruch(f"{exc}\n{grund}")):
    """Fuer einen Hinweis ohne `--weg`: `(Stand, Wegweisung, None)`, wenn der Befehl hier weiterfuehrt (ggf.
    erst nach dem Beenden einer Sitzung), sonst `(None, None, Meldung)` mit dem urspruenglichen Abbruch, bei
    unlesbarem Sitzungs-Stand mit `unlesbar(exc, grund)`."""
    mit_weg = SimpleNamespace(**{**vars(args), "weg": "ks-bau"})
    try:
        stand, belegt, _nur_papier = _wechsel_vorpruefung(naht, mit_weg, gilt)
    except SitzungUnlesbar as grund:
        return None, None, unlesbar(exc, grund)
    except (Abbruch, OSError):
        return None, None, exc                   # der urspruengliche Abbruch bleibt, nur ohne Zusatz
    if belegt is None:
        return None, None, exc
    weiter = f"weiter mit `{_auf_wiederholungsbefehl(args.nr, mit_weg)}`"
    if belegt:
        weiter = f"erreichbar: {'; '.join(belegt)}; Sitzung beenden, dann {weiter}"
    if args.ohne_start:                          # `--weg` geht nicht mit `--rechner`: nur an diesem Rechner
        weiter += f" (an diesem Rechner ausfuehren: {socket.gethostname()})"
    return stand, weiter, None


def _papier_wechsel_hinweis(naht, args, exc):
    """Halber Wechsel ohne `--weg`, der Papier-Zweig steht lokal ohne Ordner: `ruhen` fuehrt hier nicht weiter.
    Fuehrt `--weg` weiter (dieselbe Vorpruefung), nennt die Meldung diesen Befehl; sonst bleibt `exc`. Bei
    unlesbarem Sitzungs-Stand faellt `exc` weg: auch `ruhen` braeche daran ab."""
    stand, weiter, meldung = _hinweis_vorpruefung(
        naht, args, exc, lambda s: s.code_ordner is not None and s.papier_lokal and s.papier_ordner is None,
        unlesbar=lambda _exc, grund: Abbruch(f"{grund}\nErst muss der Sitzungs-Stand lesbar sein, dann denselben "
                                             "Befehl wiederholen."))
    if meldung is not None:
        return meldung
    return Abbruch(f"Ticket #{args.nr}: halber Wechsel, Papier-Zweig {stand.papier[0]} steht lokal ohne Ordner; "
                   f"nichts angelegt; {weiter}")


def _weg_wechsel_hinweis(naht, args, exc):
    """Gemischte Lage ohne `--weg`: die Meldung nennt den Wechsel als Weg weiter, wenn er hier auch weiterfuehrt
    (dieselbe Vorpruefung wie mit `--weg`)."""
    from ticket_sitzung import WegGemischt
    if not isinstance(exc.__cause__, WegGemischt):
        return exc
    _stand, weiter, meldung = _hinweis_vorpruefung(
        naht, args, exc, lambda s: s.code is not None and s.papier is not None)
    if meldung is not None:
        return meldung
    return Abbruch(f"{exc}\nSoll das Ticket auf den ks-bau-Weg: {weiter}")


def _wechsel_code_ordner(naht, nr, bau_klon, stand):
    """Orca kennt und zeigt den Klon, BEVOR ein Ordner per Git entsteht (auch bei schon stehendem Code-Ordner).
    Steht der Code-Zweig lokal ohne Ordner, entsteht der Ordner auf genau diesem Zweig (`orca worktree create`
    legte einen zweiten Zweig mit Zahl-Suffix an); sonst legt ihn der gewohnte Weg ueber Orca an."""
    naht.repo_sichtbar(naht.repo_id(bau_klon, anlegen=True))
    if stand.code_lokal and stand.code_ordner is None:
        naht.git("worktree", "add", str(soll_ordner(nr, "ks-bau", naht.basis())), stand.code[0], cwd=bau_klon)


def _wechsel_endzustand(naht, nr, code_ordner, stand, weiter):
    """Papier-Ordner herstellen, beide Ordner nur vorwaerts auf den Zielkopf ziehen (auch schon stehende; eigene
    neuere Commits bleiben) und pruefen, dass beide Koepfe ihn enthalten. Nichts wird verworfen."""
    from ticket_sitzung import PAPIER_PROJEKT
    seiten = [(Path(code_ordner), stand.code)]
    if stand.papier is not None:
        name = stand.papier[0]
        ziel = stand.papier_ordner
        if ziel is None:
            ziel = Path(naht.papier_soll(nr))
            if norm(ziel) in {norm(p) for p in _ticket_orte_papier(nr)}:
                ziel = Path(naht.werkstueck_pfad(PAPIER_PROJEKT, nr))             # Anlage: Soll-Ort nach Schalter
            neu = (str(ziel), name) if stand.papier_lokal else ("-b", name, str(ziel), "origin/" + name)
            naht.git("worktree", "add", *neu, cwd=Path(naht.grundkopie_pfad(PAPIER_PROJEKT)))
        seiten.append((ziel, stand.papier))
    seiten = [(ordner, seite[1]) for ordner, seite in seiten if seite is not None]
    for ordner, kopf in seiten:
        try:
            naht.git("merge", "--ff-only", kopf, cwd=ordner)
        except Abbruch as exc:
            raise Abbruch(f"Ticket #{nr}: Ordner {ordner} laesst sich nicht auf {kopf[:12]} vorziehen; nichts "
                          f"verworfen, Sitzung nicht gestartet: {exc}{weiter('Ordner steht')}") from exc
    for ordner, kopf in seiten:
        if naht.git("merge-base", "--is-ancestor", kopf, "HEAD", cwd=ordner, erlaubt=(0, 1)).returncode:
            raise Abbruch(f"Ticket #{nr}: Ordner {ordner} enthaelt den Stand {kopf[:12]} nicht; Sitzung nicht "
                          f"gestartet{weiter('Ordner steht')}")


def _papier_zweig_wechsel(naht, nr, weiter, haupt=None, art="Papier"):
    """`auf --weg`: der vorhandene Zweig (Vorgabe: Papier-Repo), lokal oder auf origin, samt ungelandeten Commits.

    Rueckgabe `((Name, Kopf), lokal vorhanden)`, ohne Zweig `(None, False)`. Kopf ist der weitere der beiden
    Staende. Mehrere Namen oder auseinandergelaufene Staende: Abbruch vor jeder Wirkung; nichts wird geloescht."""
    from ticket_sitzung import PAPIER_PROJEKT
    if haupt is None:
        haupt = Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
    lokal = _ticket_zweige_lokal(naht, haupt, nr)
    remote = dict(_remote_ticket_zweige(naht, nr, haupt))
    namen = sorted({*lokal, *remote})
    if len(namen) > 1:
        raise Abbruch(f"Ticket #{nr}: mehrere {art}-Zweige ({', '.join(namen)}); nichts angelegt"
                      f"{weiter('Ordner nicht')}")
    if not lokal:
        return ruhe_zweig_suchen(naht, nr, weiter, cwd=haupt), False
    name = namen[0]
    kopf = naht.git("rev-parse", "refs/heads/" + name, cwd=haupt).stdout.strip()
    fern = remote.get(name)
    if fern is None or fern == kopf:
        return (name, kopf), True
    _remote_holen(naht, name, fern, haupt)

    def enthalten(alt, neu):
        return naht.git("merge-base", "--is-ancestor", alt, neu, cwd=haupt, erlaubt=(0, 1)).returncode == 0

    if enthalten(fern, kopf):
        return (name, kopf), True
    if enthalten(kopf, fern):
        return (name, fern), True
    raise Abbruch(f"Ticket #{nr}: {art}-Zweig {name} lokal ({kopf[:12]}) und auf origin ({fern[:12]}) sind "
                  f"auseinandergelaufen; nichts angelegt{weiter('Ordner nicht')}")


def _auf_wiederholungsbefehl(nr, args):
    """Ein Aufbau fuer Wiederholung und Ort-Ausweg, nur mit gesetzten Start-Angaben."""
    return (f"python scripts/orca_ticket.py auf {nr}"
            + (f" --weg {args.weg}" if getattr(args, "weg", None) else "")
            + (f" --rolle {args.rolle}" if args.rolle else "")
            + (f" --agent {args.agent}" if args.agent != "claude" else "")
            + (f" --model {args.model}" if args.model is not None else "")
            + (f" --rechner {shlex.quote(str(args.rechner))}" if args.rechner else ""))


def _ort_ausweg(nr, befehl, rechner=None):
    """Ein Einstellungs-/Ausweg-Text fuer lokalen Start und Fern-Koordinator."""
    fern = f" --rechner {shlex.quote(str(rechner))}" if rechner else ""
    return ("Am Rechner die Einstellungen pruefen und berichtigen: Workspaces-Ordner in Orca, "
            "Orca-Schalter nestWorkspaces (aus) sowie KS_TICKET_WORKTREES/KS_SYSTEM_ORT. "
            "ruhen verlangt eine Stand-Notiz am Ticket; diese zuerst festhalten; danach "
            f'`python scripts/orca_ticket.py ruhen --ticket {nr} --hans-wort "<Hans\' Wort>"{fern}` und dann '
            f"`{befehl}`")


def manager_anlage_sperre(naht):
    """Abbruch-Meldung, wenn der Manager per `--titel` ein Arbeits-Ticket anlegen will (#6042). Die offenen
    Planer werden nur hier gelesen; ist die Liste nicht lesbar, leer oder an der Grenze LAGE_TICKET_LIMIT,
    steht das in der Meldung."""
    from ticket_sitzung import LAGE_TICKET_LIMIT
    try:
        liste = json.loads(naht.gh("issue", "list", "--state", "open", "--label", "rolle:planer",
                                   "--limit", str(LAGE_TICKET_LIMIT), "--json", "number,title"))
        if not isinstance(liste, list):
            raise ValueError(f"Antwort ist keine Liste, sondern {type(liste).__name__}")
        zeilen = [f"  #{p['number']} {p['title']}" for p in liste]
        if not zeilen:
            zeilen = ["  gh nennt keinen offenen Planer (Marke rolle:planer)."]
        elif len(liste) >= LAGE_TICKET_LIMIT:
            zeilen.append(f"  Liste an der Grenze LAGE_TICKET_LIMIT ({LAGE_TICKET_LIMIT}), evtl. unvollstaendig.")
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        zeilen = [f"  Planer-Liste nicht lesbar: {exc}"]
    return "\n".join([
        "Der Manager legt keine Arbeits-Tickets an; nichts angelegt. Den Auftrag woertlich als Kommentar an den "
        "zustaendigen Planer geben, er legt das Ticket an. Offene Planer:",
        *zeilen,
        f"Laeuft der passende Planer nicht: auf Hans' Ja zuerst `auf <nr> --rolle {ROLLE_PLANER}`, danach den "
        "Auftrag weitergeben.",
        f"Passt keiner: auf Hans' Ja einen neuen Planer anlegen (`--rolle {ROLLE_PLANER} --ziel "
        f"\"<Auftrag woertlich>\"`). Oberstes Ticket eines neuen Projekts: `--rolle {ROLLE_MANAGER}` "
        "ohne `--eltern`."])


def starten(naht, args):
    """`auf`: Reihenfolge fest (1) Ticket (2) Orca-Ordner ohne Sitzung, ausdruecklich unter dem
    belegten GitHub-Eltern-Ordner, ohne solchen ohne Eltern-Eintrag; nur parent:null nimmt den Starter;
    wirksame Rolle `manager` steht immer ohne Eltern-Eintrag, Widersprueche nur als WARNUNG, #6243) (3) Auftrag.md samt
    Rollen-Zeile (bei vorhandenem Auftrag nur diese) und Starter (4) Sitzungs-Pruefung in Orca
    (vor jedem Launch, kein Raten). Nur die Worker-Anlage prueft vor dem Schreiben von Auftrag,
    Starter und Meldeweg: eine laufende Sitzung behaelt dort ihren Rueckweg.
    (5) Marke `laeuft` (Einwand 1: Fehler bricht vor dem Launch ab), Board-Abgleich
    (Einwand 1: Fehler nur WARNUNG), dann Launch. Vor (2) aendert ein Abbruch
    nichts (ausser einem per --titel neu angelegten Ticket); nach einem Launch-Aufruf bleibt die
    Starter-Zeile stehen und die Meldung heisst `Start-Zustand unklar` - die Wiederholung prueft
    selbst auf laufende Sitzung, statt die Zeile als Raten zurueckzunehmen. Aus einem Manager-Ordner
    legt `--titel` nur mit `--rolle planer` an, `manager` nur ohne `--eltern` (#6042).

    SYS-TICKET-DOPPEL-01: bei `--titel` sucht der Lauf unmittelbar vor (1) nach offenen Tickets mit
    aehnlichem Titel und meldet Treffer oder Such-Ausfall. Ohne Eltern-Wahl entsteht ein eigenes Ticket;
    angegebene Eltern und alle anderen Start-Pruefungen bleiben hart.

    E7.12-0: das Werkzeug (`--agent`, Vorgabe `claude`) wird direkt nach der Rollen-Pruefung und
    VOR `eltern_selektor`/`ticket_holen` gegen `orca agent installed` geprueft - ein unbekannter
    oder nicht installierter Wert bricht mit der Liste der installierten Werkzeuge ab, ohne eine
    Aenderung. `claude` behaelt `--surface chat`; jedes andere Werkzeug startet ohne `--surface`
    (Orca entscheidet nach Hans' Chat|CLI-Einstellung, M25), die Ausgabe nennt Werkzeug und
    Oberflaeche.

    #2982: direkt danach, ebenfalls vor jeder Aenderung, steht das Modell fest
    (`modell_aufloesen`: `opencode` ohne `--model` bekommt `OPENCODE_VORGABE_MODELL`; erlaubt ist
    nur die Freigabe `routing` der Modellkarte); die Ausgabe nennt das Modell."""
    from ticket_sitzung import ticket_weg, ks_bau_klon, ticket_projekt_pruefen, papier_pfad, _ticket_ordner_zweig
    worker = args.ohne_start
    naht._planer_geprueft = None  # Nur dieser Aufruf, nie ein Beleg aus einem frueheren Lauf.
    sitzung = args.starter[len("orca_session_id:"):] if worker else os.environ.get(SESSION_VAR, "").strip()
    if not worker:
        if not sitzung:
            raise Abbruch(f"{SESSION_VAR} fehlt: der Start laeuft nur aus einer Orca-Planer-Sitzung; nichts geaendert")
        ordner_rolle = naht.rolle(Path.cwd())
        if ordner_rolle not in ROLLEN_DELEGATOR:
            hinweis = naht.rolle_veraltet(Path.cwd())
            raise Abbruch("nur Manager oder Planer" + ("\n" + hinweis if hinweis else ""))
        if ordner_rolle == ROLLE_MANAGER and args.titel and not (
                args.rolle == ROLLE_PLANER or (args.rolle == ROLLE_MANAGER and args.eltern_ticket is None)):
            raise Abbruch(manager_anlage_sperre(naht))
    wechsel = getattr(args, "weg", None)         # nur `auf` kennt `--weg`; andere Aufrufer bauen `args` ohne
    # B'8.2p: vor der Weg-Erkennung und jeder Wirkung; bei jedem Aufruf mit `--weg`, ohne Abkuerzung "fertig".
    # Unter einer erreichbaren Sitzung wird nichts angelegt und nichts vorgezogen; steht der Endzustand schon,
    # meldet der gewohnte Weg die Sitzung im Code-Ordner. Eine Sitzung allein im Papier-Ordner saehe er nicht
    # und startete eine zweite: sie wird hier gemeldet.
    wstand, belegt, nur_papier = _wechsel_vorpruefung(naht, args) if wechsel else (None, [], [])
    if nur_papier:
        meldung = (f"Ticket #{args.nr}: erreichbar: {'; '.join(nur_papier)}; nichts gestartet"
                   + (", Rolle nicht geaendert" if args.rolle else ""))
        if worker:                                   # wie im Code-Ordner: Exit 1, niemand startet danach
            raise Abbruch(meldung)
        return meldung
    if belegt:
        raise Abbruch(f"Ticket #{args.nr}: erreichbar: {'; '.join(belegt)}; der Wechsel ist noch nicht fertig, "
                      "nichts angelegt, nichts vorgezogen. Sitzung beenden, dann denselben Befehl wiederholen: "
                      f"`{_auf_wiederholungsbefehl(args.nr, args)}`")
    # B'7.3b (V4): ein bestehendes Ticket traegt seinen Weg (Ordner-Herkunft, Zweig, Ruhe-Vermerk); nur ein neues
    # (`--titel`) oder wegloses Ticket nimmt den Schalter. Ein unklarer Fall endet laut vor jeder Wirkung.
    weg = None
    if args.rechner and args.nr is not None and not args.titel:
        # B'7.5a (b) Punkt 2 (statt der Sperre von B'7.3 (b)): bei `auf --rechner` liegt der Ordner am anderen
        # Rechner; die lokale Weg-Erkennung (Klon, Vermerk, Papier-Ordner) sagt dort nichts. Weicht ein eindeutiger
        # lokaler Beleg vom Schalter ab, bricht der Start vor jeder Wirkung ab und nennt den passenden Aufruf
        # (Sonst legte am Ziel ein zweites Ticket im falschen Repo an). Ohne eindeutigen Beleg gilt der Schalter.
        for z in worktrees(naht, lesend=True, nr=str(args.nr)):
            if z.nr != str(args.nr) or z.prunable or z.pfad is None or not Path(z.pfad).is_dir():
                continue
            try:
                beleg = weg_erkennen(naht, args.nr, z.pfad)
            except Abbruch:
                continue                         # kein eindeutiger Beleg: es gilt der Schalter
            try:
                schalter = ticket_weg()
            except SystemExit as exc:
                raise Abbruch(str(exc.code)) from exc
            if beleg != schalter:
                raise Abbruch(
                    f"Ticket #{args.nr} liegt im Ordner {z.pfad} am Weg `{beleg}`, der Schalter KS_TICKET_WEG "
                    f"steht aber auf `{schalter}`; nichts geaendert. Aufruf mit dem Ordner-Weg: "
                    f"`$env:KS_TICKET_WEG = '{beleg}'; python scripts/orca_ticket.py auf {args.nr} "
                    f"--rechner {args.rechner}` (KS_TICKET_WEG={beleg})")
    elif args.nr is not None and not args.titel:
        vorhandene = [z for z in worktrees(naht, nr=str(args.nr)) if z.nr == str(args.nr)]
        if len(vorhandene) > 1:                  # Runde 8 cr-5: kein stilles `[0]`, Abbruch vor der Weg-Erkennung
            raise Abbruch(f"Ticket #{args.nr}: {len(vorhandene)} passende Worktrees; Ziel nicht eindeutig; "
                          "nichts geaendert")
        # cr-2: fehlt der Ordner auf der Platte (`prunable`), gilt der Weg ohne Ordner; der E4-(0)-Hinweis kommt danach
        bestehend = [z for z in vorhandene if not z.prunable and Path(z.pfad).is_dir()]
        # gc-s1-v0-2: fehlt der Ordner, entscheidet die Herkunft des Repos, das den Eintrag fuehrt (Klon oder Papier-Repo)
        quelle = bestehend[0].pfad if bestehend else ((vorhandene[0].repo or ROOT) if len(vorhandene) == 1 else None)
        # Liegen beide Zweige vor, ist der Weg "nicht eindeutig" (alter Vermerk): genau das fuehrt `--weg` weiter.
        if wstand is None or wstand.code is None or wstand.papier is None:
            try:
                weg = weg_erkennen(naht, args.nr, quelle)
            except Abbruch as exc:
                raise (exc if wechsel else _weg_wechsel_hinweis(naht, args, exc))
    try:
        # `--weg` hebt "alt" und "kein Weg" auf den genannten Weg (ohne die Umgebung zu lesen); ein nicht
        # eindeutiger Weg ist oben schon abgebrochen.
        weg = wechsel or weg or ticket_weg()
        if weg == "alt" and not args.rechner and _skript_weg(naht) == "ks-bau":
            raise Abbruch(_alt_aufruf(naht, "auf", args.nr, args.titel))
        bau_klon = ks_bau_klon() if weg == "ks-bau" else None
        ticket_projekt_pruefen(args.projekt, weg)
    except SystemExit as exc:
        raise Abbruch(str(exc.code)) from exc
    # E7.12-0: das gewuenschte Werkzeug gegen die installierten pruefen, VOR jeder Aenderung -
    # ein Weg fuer alle Werte, auch fuer die Vorgabe `claude` (kein stiller Rueckfall).
    werkzeug = args.agent
    klon = None
    try:
        klon = klon_pfad(naht, args.rechner) if args.rechner else None  # GL25-E1: vor jeder Aenderung
        werkzeug_installiert(naht, werkzeug)
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        if args.rechner:
            # Auch der fruehe Ersatz-Handgriff muss den GL-31-Weckruf erhalten.
            starter_ticket, grund = None, None
            try:
                starter_ticket, grund = starter_nummer(eltern_selektor(
                    naht, sitzung, folge="Starter-Nummer nicht bestimmbar"))
            except Abbruch as starter_fehler:
                grund = str(starter_fehler)
            warnung = (f"WARNUNG: Starter-Ticket nicht eingetragen (kein Weckruf des Starters bei FERTIG): {grund}\n"
                       if starter_ticket is None else "")
            suche = TicketOrdnerSuche(naht)
            ziel_liste = suche.liste(args.rechner)
            try:
                if klon is None:
                    fern_start_ausfall(exc, args.rechner, args.nr, klon, sitzung, args.rolle, starter_ticket)
                    raise exc
                code_klon, _ = fern_start_klon(naht, args.rechner, args.nr,
                                               ziel_liste["worktrees"] if ziel_liste is not None else None,
                                               klon, sitzung, args.rolle, starter_ticket)
            except Abbruch as klon_fehler:
                raise Abbruch(f"{exc}; nichts geaendert\n{warnung}Ersatz-Code-Klon nicht bestimmbar: {klon_fehler}") from exc
            ersatz = fern_ersatz(args.nr, sitzung, args.rolle, args.rechner, code_klon, starter_ticket)
            if starter_ticket is None:
                ersatz = ("WARNUNG: Starter-Ticket nicht eingetragen "
                          f"(kein Weckruf des Starters bei FERTIG): {grund}\n{ersatz}")
            raise Abbruch(f"{exc}; nichts geaendert\n{ersatz}") from exc
        raise
    # Fern-Starts melden am gemeinsamen Launch-Punkt (auch neustart).
    modell = modell_aufloesen(werkzeug, args.model) if not args.rechner else None
    rolle = args.rolle or "ticket"
    if args.rolle == "planer":
        pruef_nr = args.eltern_ticket if args.titel else args.nr
        if pruef_nr is not None:
            planer_rolle_pruefen(naht, pruef_nr, eltern_selbst=bool(args.titel))
        if not args.titel:
            naht._planer_geprueft = int(args.nr)
    if args.rechner:
        return fern_starten(naht, args, sitzung, rolle, klon)
    # W-KSBAU-6 B'8.1: zwei Code-Ordner einer genannten Nummer brechen auf jedem Weg ab, vor jeder Wirkung.
    if args.nr is not None and not args.titel:
        doppelt = zweiter_code_ordner(naht, args.nr)
        if doppelt:
            raise Abbruch(doppelt)
    # E7.11a: bei `--titel` ist (1) schon eine Aenderung und der Ordner sicher neu - Eltern vorher.
    if worker:
        starter_selektor = "path:" + naht.git("rev-parse", "--show-toplevel", cwd=Path.cwd()).stdout.strip()
    else:
        starter_selektor = eltern_selektor(naht, sitzung) if args.titel else None
    # SYS-TICKET-DOPPEL-01: erst nach den reinen Lese-Pruefungen (Werkzeug, Eltern-Worktree) und
    # unmittelbar vor der ersten Wirkung `ticket_holen`; nur bei `--titel` (`auf <nr>` unveraendert).
    # Die Treffersuche und die Eltern-Pruefung sind rein lesend; ein Fehler dabei legt nichts an.
    if weg == "ks-bau":
        # W-KSBAU-6 B'8.1: beide Schalter lesen, solange noch kein Ticket angelegt ist - nur wo es neue Orte gibt.
        from ticket_sitzung import _ablage
        for projekt_ordner, dach in ((wurzeln.CODE_ORDNERNAME, naht.basis), (wurzeln.PAPIER_ORDNERNAME, _ablage)):
            if len(_ticket_orte(projekt_ordner, "1", dach())) > 1:
                with _orts_fehler():
                    wurzeln.umzug_aktiv(projekt_ordner)
    treffer = titel_pruefung(naht, args) if args.titel else []
    eltern_ticket = args.eltern_ticket if args.titel else None
    if eltern_ticket is not None:
        eltern_pruefen(naht, eltern_ticket)
    issue = naht.ticket_holen(args.nr, args.titel, args.ziel, args.dringlichkeit, args.projekt,
                              eltern=eltern_ticket)  # (1)
    if treffer:
        print("Treffer: " + " ".join(f"#{n}" for n in treffer))
    nr, titel = issue["number"], issue["title"]
    if args.rolle == "planer":
        naht._planer_geprueft = int(nr)
    # Wiederholungsbefehl traegt die urspruengliche Rolle mit (sonst wuerde `ticket` greifen);
    # das Werkzeug nur, wenn es nicht die Vorgabe ist (E7.12-0), das Modell nur, wenn gesetzt.
    befehl = _auf_wiederholungsbefehl(nr, args)

    def weiter(ordner_stand):
        """Einwand 2: bei `--titel` ist das Ticket seit (1) da - jede Abbruch-Meldung danach nennt es
        und den Weg weiter; `ordner_stand` sagt, was ueber den Ordner belegt ist."""
        if not args.titel:
            return ""
        return (f"\nTicket #{nr} angelegt, {ordner_stand}; "
                f"weiter mit `{befehl}`")

    def eintraege(ordner_stand, lokaler_pfad=None, *, lokale_id=None):
        """Einwand 4: `orca_eintraege` bricht sonst mit der Loesch-Meldung der unvollstaendigen
        Grundlage ab - im Start ist der Zwischenstand der richtige Satz (Einwand 2: bei `--titel`
        samt angelegtem Ticket)."""
        bezug = f"Ticket #{nr} angelegt, " if args.titel else ""
        return orca_eintraege(
            naht, f"Orca-Liste unvollständig; {bezug}{ordner_stand} — prüfen, dann "
                  f"`{befehl}` wiederholen", lokaler_pfad=lokaler_pfad, lokale_id=lokale_id)

    projekt = naht.projekt(issue)
    try:
        ticket_projekt_pruefen(projekt, weg)
    except SystemExit as exc:
        raise Abbruch(f"{exc.code}{weiter('Ordner nicht')}") from exc
    if weg == "ks-bau":
        try:
            with _orts_fehler():
                papier = papier_pfad(nr)
        except Abbruch as exc:
            raise Abbruch(f"{exc}{weiter('Ordner nicht')}") from exc
        if papier.exists() and not _ticket_ordner_zweig(papier, nr):
            raise Abbruch(f"Unbrauchbarer Rest statt Papier: {papier}; nichts angelegt"
                          f"{weiter('Ordner nicht')}")
    if projekt is not None:
        # Lesend vor der ersten Aenderung: Repo-Liste-Schema und Alt-Werkstuecke auf der Platte.
        # Orca-Kinder lassen sich erst zuordnen, wenn der Steuer-Ordner steht; die volle
        # Mehrfachtreffer-Pruefung beider Quellen macht `werkstueck_starten` vor Auftrag/Launch.
        # Audit 2918db6ca856/146201867a05: bei `--titel` ist das Ticket seit (1) da - ein Fehler
        # dieses lesenden Vorlaufs nennt Nummer und Fortsetzung statt nur `orca: ...`.
        try:
            orca_repos(naht)
            alt = {norm(p): naht.rolle_von(nr, p) for p in naht.werkstuecke(nr)}
        except Abbruch as exc:
            raise Abbruch(f"{exc}{weiter('Ordner nicht')}") from exc
        # B'1.2: die Zaehlung gilt je Aufgabe (Papier und Werkstueck duerfen nebeneinander stehen).
        for aufgabe in ROLLEN_REIHENFOLGE:
            gleiche = sorted(p for p, r in alt.items() if r == aufgabe)
            if len(gleiche) > 1:
                raise Abbruch(f"Mehrere Werkstuecke zu #{nr} (Aufgabe {aufgabe}: {', '.join(gleiche)}); "
                              f"nichts angelegt{weiter('Ordner nicht')}")
    zweig = f"ticket/{nr}-{naht.kurzname(titel)}"
    if wstand is not None:
        _wechsel_code_ordner(naht, str(nr), bau_klon, wstand)    # danach ggf. der Weg "Ordner steht schon"
    vorhanden = [z for z in worktrees(naht, nr=str(nr)) if z.nr == str(nr)]
    if len(vorhanden) > 1:
        raise Abbruch(f"Ticket #{nr}: {len(vorhanden)} passende Worktrees; Ziel nicht eindeutig."
                      f"{weiter('Ordner nicht')}")
    start_warnungen = []
    suche = TicketOrdnerSuche(naht)

    eltern_wahl = None

    def ordner_eltern(ordner, warnungen):
        nonlocal eltern_wahl
        if args.titel:
            eltern_wahl = (ElternWahl("kein") if eltern_ticket is None
                           else eltern_ordner_waehlen(naht, int(eltern_ticket), suche, warnungen))
        else:
            eltern_wahl = eltern_aufloesen(naht, nr, suche, warnungen)
        if eltern_wahl.zustand == "belegt":
            return eltern_wahl.ziel
        if eltern_wahl.zustand == "kein":
            eltern_wahl.handgriff = starter_handgriff(None, ordner, starter_selektor)
            try:
                selektor = starter_selektor if starter_selektor is not None else eltern_selektor(naht, sitzung)
            except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
                eltern_wahl.grund = ascii_grund(exc)
                return None
            eltern_wahl.handgriff = starter_handgriff(None, ordner, selektor)
            return selektor
        return None

    def ordner_vorige(warnungen):
        if eltern_wahl.zustand != "belegt":
            return None  # Starter-Ersatz (parent:null) ersetzt nichts.
        return functools.cache(functools.partial(
            vorige_eltern, naht, eltern_wahl.nummer, suche, warnungen.append))

    def eltern_set_fehler(meldung, status, handgriff_erlaubt):
        if not handgriff_erlaubt:
            eltern_wahl.handgriff = ""
        if status in ("fremd", "kreis"):
            eltern_wahl.grund = ""
            return meldung
        eltern_wahl.grund = ascii_grund(meldung)
        return ""

    # #4649 E4 (0): Git fuehrt den Ordner noch, er fehlt auf der Platte (von Hand geloescht, `prunable`):
    # benannter Abbruch statt "steht ohne Orca-Eintrag"/`rev-parse` mit fehlendem cwd. Kein Raeum-Schritt
    # in `auf`: dahinter steht ein lokaler Zweig mit moeglicherweise ungesicherten Commits; `ruhen`
    # sichert ihn und traegt genau diesen Pfad aus (`git worktree remove --force <pfad>`, nie `prune`).
    if (len(vorhanden) == 1 and weg != "ks-bau"
            and (vorhanden[0].prunable or not os.path.lexists(vorhanden[0].pfad))):
        raise Abbruch(f"Ticket #{nr}: Git führt den Ordner {vorhanden[0].pfad} noch, er fehlt auf der "
                      f"Platte; erst `python scripts/orca_ticket.py ruhen --ticket {nr} --hans-wort ...` "
                      f"(sichert den Zweig und entfernt genau diesen Eintrag); nichts angelegt"
                      f"{weiter('Ordner nicht')}")
    # #6243: wirksame Rolle `manager` (Angabe, sonst vorhandener Ordner) - nie ein Eltern-Ordner.
    manager = (args.rolle or (naht.rolle(vorhanden[0].pfad) if vorhanden else None)) == ROLLE_MANAGER
    if manager and not worker:                       # Fern: der Koordinator meldet, nicht der Worker
        start_warnungen.extend(manager_widersprueche(
            naht, nr, eltern_ticket=eltern_ticket, github_lesen=not args.titel,
            ordner=vorhanden[0].pfad if vorhanden else None))
    ruhe_weg = weg != "ks-bau"                       # E4 (a)-(c): nicht bei ks-bau (auch Worker prueft)
    ruhe_vorhanden = ruhe_weg and not worker         # E4 (d): zusaetzlich nicht bei Worker (Plan)
    gesichert = None                                 # (b): (Zweig, Kopf) des gesicherten origin-Zweigs
    papier_gesichert = None                          # gesicherter Papier-Zweig (auch ohne Ruhe-Vermerk)
    angelegt = False
    anlage_versucht = False
    anlage_belegt = False
    try:
        if vorhanden:
            # Wiederholung: Orca-Eintrag und vollstaendiger Checkout vor jeder Sitzungs-Anlage.
            ordner, zweig = vorhanden[0].pfad, vorhanden[0].zweig
            eintrag = eintrag_finden(eintraege("Ordner stand schon", ordner), ordner)
            if eintrag is None:
                raise Abbruch(f"Ticket #{nr}: Ordner {ordner} steht ohne Orca-Eintrag."
                              f"{weiter('Ordner stand schon, ohne Orca-Eintrag')}")
            if not worker:
                index = naht.git("rev-parse", "--path-format=absolute", "--git-path", "index",
                                 cwd=ordner).stdout.strip()
                if not index or not Path(index).is_file():
                    raise Abbruch(f"Ticket #{nr}: Ordner {ordner} halbfertig: Index-Datei fehlt; "
                                  f"Sitzung nicht gestartet. {anlage_wiederaufnahme()}")
                sperre = eintrag.get("lockReason")
                if sperre:
                    grund = "liegengebliebene Orca-Sperre" if sperre == "initializing" else "Orca-Sperre"
                    start_warnungen.append(f"{grund}: {sperre}; Index vorhanden, Start laeuft weiter")
            if ruhe_vorhanden:
                ruhe_ordner_pruefen(naht, str(nr), ordner, zweig, weiter)     # E4 (d)
            if weg == "ks-bau" and wstand is None:                            # Runde 2 (gc-s1-v0-2): Papier-Seite unabhaengig vom Code-Ordner
                try:
                    papier_gesichert = _papier_gesichert_suchen(naht, str(nr), weiter, ordner)
                except Abbruch as exc:
                    raise _papier_wechsel_hinweis(naht, args, exc)
                if papier_gesichert is not None and papier_gesichert[0] != zweig:
                    raise Abbruch(f"Ticket #{nr}: der gesicherte Papier-Zweig {papier_gesichert[0]} heisst anders als der "
                                  f"Zweig des Code-Ordners ({zweig}); nichts angelegt{weiter('Ordner stand schon')}")
        else:
            if starter_selektor is None:
                starter_selektor = eltern_selektor(naht, sitzung)
            basis_ref = "origin/main"
            try:
                if weg == "ks-bau":                                      # beide Suchen bleiben vor fetch/repo_id
                    gesichert = ruhe_zweig_suchen(naht, str(nr), weiter, cwd=bau_klon)
                    papier_gesichert = (wstand.papier if wstand is not None
                                        else _papier_gesichert_suchen(naht, str(nr), weiter))
                    if gesichert is not None and papier_gesichert is not None and gesichert[0] != papier_gesichert[0]:
                        raise Abbruch(f"Ticket #{nr}: die gesicherten Zweige heissen verschieden ({gesichert[0]} in ks-bau, "
                                      f"{papier_gesichert[0]} im Papier-Repo); nichts angelegt{weiter('Ordner nicht')}")
                    if gesichert is not None:
                        zweig, basis_ref = gesichert[0], "origin/" + gesichert[0]
                    elif papier_gesichert is not None:
                        zweig = papier_gesichert[0]
                        start_warnungen.append(f"HINWEIS: Papier-Zweig {zweig} gesichert; Code-Ordner ab origin/main")
                if weg == "ks-bau":
                    naht.git("fetch", "origin", cwd=bau_klon)
                    repo = naht.repo_id(bau_klon, anlegen=True)
                else:
                    repo = naht.repo_id()
            except Abbruch as exc:                    # Such-/Anlagefehler nennen das angelegte Ticket genau einmal.
                zusatz = weiter('Ordner nicht')
                raise Abbruch(str(exc) if zusatz in str(exc) else f"{exc}{zusatz}") from exc
            if ruhe_weg:                                                          # E4 (a), (b)
                gesichert = ruhe_zweig_suchen(naht, str(nr), weiter)
                if gesichert is not None:
                    zweig, basis_ref = gesichert[0], "origin/" + gesichert[0]
            try:                                     # vor der Ordner-Anlage (Ticket, fetch, Repo sind schon durch)
                soll_neu = soll_ordner(nr, weg, naht.basis())
                with _orts_fehler():
                    andere = [p for p in _ticket_orte(wurzeln.CODE_ORDNERNAME, nr, naht.basis())
                              if norm(p) != norm(soll_neu) and wurzeln.pfad_steht(p)]
            except Abbruch as exc:
                raise Abbruch(f"{exc}{weiter('Ordner nicht')}") from exc
            if andere:
                raise Abbruch(f"Ticket #{nr}: am anderen Ort steht schon ein Ordner: {andere[0]} (neu entstuende "
                              f"{soll_neu}); von Hand klaeren; nichts angelegt{weiter('Ordner nicht')}")
            eltern = None if worker or manager else ordner_eltern(soll_neu, start_warnungen)
            ferne_eltern = eltern if isinstance(eltern, tuple) and eltern[0] is not None else None
            if ferne_eltern is not None:
                # Belegtes Ziel ist erst nach dem Set ein belegter Eltern-Eintrag.
                eltern_wahl.grund = "noch nicht eingehaengt"
            if isinstance(eltern, tuple) and eltern[0] is None:
                eltern = "id:" + eltern[1]["id"]
            eltern_flags = (("--no-parent",) if eltern is None or ferne_eltern is not None
                            else ("--parent-worktree", eltern))
            # M9: Mit vorhandenem Pull-Request nimmt Orca den naechsten Zweig-Namen, ausser der Zweig steht schon
            # lokal auf dem Basis-Commit. Ohne `--force`; nach einem Orca-Fehler bleibt er stehen (nichts loeschen).
            if gesichert is not None:
                such_repo = bau_klon if weg == "ks-bau" else None
                try:
                    if not _zweig_steht(naht, *gesichert, such_repo):
                        naht.git("branch", *gesichert, **_cw(such_repo))
                except Abbruch as exc:
                    raise Abbruch(f"{exc}{weiter('Ordner nicht')}") from exc
            # (2) Flags aus dem Plan; bewusst ohne --agent/--prompt/--activate: Ordner ja, Sitzung noch nicht.
            anlage_versucht = True
            try:
                antwort = naht.orca("worktree", "create", "--name", nr, "--repo", "id:" + repo, "--branch", zweig,
                                    "--base-branch", basis_ref, "--issue", nr, "--setup", "skip",
                                    *eltern_flags)
            except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
                # Orca kann den Ordner trotz Fehler angelegt haben - das wird nicht behauptet.
                raise Abbruch(f"{exc}{weiter('Ordner unklar (Orca-Fehler) — prüfen')}\n"
                              f"{anlage_wiederaufnahme()}") from exc
            anlage_belegt = True
            pfad = (antwort.get("worktree", antwort) if isinstance(antwort, dict) else {}).get("path")
            if not pfad:
                treffer = [e for e in eintraege("Ordner angelegt") if e.get("branch") == "refs/heads/" + zweig]
                if len(treffer) != 1:
                    raise Abbruch(f"Ordner angelegt, Pfad nicht lesbar aus Orca; Sitzung nicht gestartet."
                                  f"{weiter('Ordner angelegt')}")
                pfad = treffer[0]["path"]
            ordner, angelegt = Path(pfad), True
            if ferne_eltern is not None:
                eltern_umgebung, eintrag = ferne_eltern
                warnung = kind_einhaengen(naht, None, ordner, "id:" + eintrag["id"],
                                         eltern_umgebung=eltern_umgebung, suche=suche, angelegt=True,
                                         ergebnis=(status := []), handgriff_freigabe=(freigabe := []))
                if status[0] in ("gesetzt", "richtig"):
                    eltern_wahl.grund = ""
                if warnung:
                    meldung = eltern_set_fehler(warnung, status[0], freigabe[0])
                    if meldung:
                        start_warnungen.append(meldung)
            if gesichert is not None:                                             # E4 (c)
                ist_zweig = naht.git("rev-parse", "--abbrev-ref", "HEAD", cwd=ordner).stdout.strip()
                ist_kopf = naht.git("rev-parse", "HEAD", cwd=ordner).stdout.strip()
                if ist_zweig != gesichert[0] or ist_kopf != gesichert[1]:
                    raise Abbruch(f"Ordner angelegt, Zweig oder Kopf weicht ab ({ist_zweig}@{ist_kopf[:12]} statt "
                                  f"{gesichert[0]}@{gesichert[1][:12]}); Sitzung nicht gestartet; "
                                  f"origin/{gesichert[0]} unberührt{weiter('Ordner angelegt')}")
        erwartet = soll_neu if angelegt else naht.basis() / nr
        if worker:
            # Vor der Sitzungspruefung und vor einem M5-Abbruch ausgeben: auch ein bereits erreichbarer
            # oder wegen falschem Ort abgebrochener Worker meldet Bestand/Neuanlage.
            print("KS_AUF_ORDNER " + json.dumps({"angelegt": angelegt}), flush=True)
        falscher_ort = ort_falsch(ordner, nr, naht.basis(), soll_neu if angelegt else None)
        if falscher_ort:
            print(f"WARNUNG M5: Ordner liegt nicht unter {erwartet.parent}/{nr}: {ordner}",
                  file=sys.stderr, flush=True)

        ort_sperre = falscher_ort and (
            angelegt or weg == "ks-bau" or not (Path(ordner) / "Auftrag.md").is_file()
            or naht.auftrag_offen(ordner, nr))

        def vor_launch(stand, warnungen, bereit):
            """M5-Sperre erst nach der Sitzungspruefung: eine bereits erreichbare Sitzung bleibt
            erreichbar (auch am falschen Ort). Abgebrochen wird nur, wenn sonst eine neue Sitzung
            gestartet wuerde; der Worker-Weg (`--ohne-start`) bricht ebenso ab, weil der Koordinator
            danach startet."""
            if worker:
                # Maschinenlesbarer Beleg fuer den Koordinator von `auf --rechner` (Fund 12):
                # er haengt dann nicht den Handstart-Ersatztext an.
                print("KS_AUF_ORT_FALSCH " + json.dumps({"ist": str(ordner), "soll": str(erwartet)}),
                      flush=True)
            bezug = (f"Ticket #{nr} angelegt, {'Ordner angelegt' if angelegt else 'Ordner stand schon'}; "
                     if args.titel else f"Ticket #{nr}: ")
            meldung = (f"{bezug}Code-Ordner liegt am falschen Ort ({ordner}, erwartet {erwartet}); "
                       f"Sitzung nicht gestartet; Ordner bleibt stehen, nichts gelöscht. "
                       + _ort_ausweg(nr, befehl))
            if warnungen:
                meldung = f"{meldung}\nWARNUNG: " + "; ".join(warnungen)
            raise Abbruch(meldung, code="ort-falsch")

        if wstand is not None:
            if not ort_sperre:
                _wechsel_endzustand(naht, str(nr), ordner, wstand, weiter)
        elif papier_gesichert is not None and not ort_sperre:                     # B'7.3b (e): Papier auf dem gesicherten Zweig
            from ticket_sitzung import PAPIER_PROJEKT
            papier_ziel = Path(naht.papier_soll(str(nr)))                         # Runde 3 (cr-3): Soll-Pfad, auch wenn er fehlt
            if os.path.lexists(papier_ziel):
                papier_ziel = Path(naht.papier_vorhanden(str(nr), ordner))        # Vertrag `papier_ordner_von`: falscher Ordner laut
            else:
                if norm(papier_ziel) in {norm(p) for p in _ticket_orte_papier(str(nr))}:
                    papier_ziel = Path(naht.werkstueck_pfad(PAPIER_PROJEKT, str(nr)))   # Anlage: Soll-Ort nach Schalter
                haupt = Path(naht.grundkopie_pfad(PAPIER_PROJEKT))
                if _zweig_steht(naht, *papier_gesichert, haupt):      # Rest eines abgebrochenen Laufs: auschecken
                    naht.git("worktree", "add", str(papier_ziel), papier_gesichert[0], cwd=haupt)
                else:
                    naht.git("worktree", "add", "-b", papier_gesichert[0], str(papier_ziel),
                             "origin/" + papier_gesichert[0], cwd=haupt)
            ist = naht.git("rev-parse", "HEAD", cwd=papier_ziel).stdout.strip()
            if ist != papier_gesichert[1]:
                raise Abbruch(f"Papier-Ordner angelegt, Kopf weicht ab ({ist[:12]} statt {papier_gesichert[1][:12]}); "
                              f"Sitzung nicht gestartet; origin/{papier_gesichert[0]} unberührt"
                              f"{weiter('Ordner angelegt')}")

        text, warnungen = sitzung_starten(
            naht, sitzung=sitzung, nr=nr, titel=titel, ordner=ordner, zweig=zweig,
            issue=issue, projekt=projekt, rolle=rolle, rolle_angegeben=args.rolle is not None,
            werkzeug=werkzeug, modell=modell, eltern=starter_selektor, angelegt=angelegt,
            eltern_nachsetzen=bool(vorhanden) and not worker and not manager,
            ordner_eltern=ordner_eltern, ordner_suche=suche, eltern_fehler=eltern_set_fehler,
            ordner_vorige=ordner_vorige,
            vor_launch=vor_launch if ort_sperre else None,
            wiederholung=f"Wiederholen: {befehl}",
            **({"worker": True, "starter_ticket": args.starter_ticket,
                "erreichbare_rolle_setzen": True} if worker else {}))
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        # Eine Stelle fuer alle Abbrueche ab Anlageversuch, auch Pfad-/Kopf-/Papierfehler.
        if eltern_wahl is not None and (vorhanden or anlage_versucht):
            laut = eltern_wahl.warnung(nr, bool(vorhanden))
            if laut:
                if anlage_versucht and not anlage_belegt:
                    laut += "; falls der Ordner steht"
                start_warnungen.append(laut)
        if start_warnungen:
            zusatz = "\n".join(w if w.startswith(("WARNUNG:", "HINWEIS:")) else "WARNUNG: " + w
                               for w in start_warnungen)
            raise Abbruch(f"{exc}\n{zusatz}", code=exc.code if isinstance(exc, Abbruch) else "sonstig") from exc
        raise
    if not worker:
        warnungen.extend(_start_anfang_festhalten(naht, ordner))
    hinweise = [w for w in start_warnungen + warnungen if w.startswith("HINWEIS:")]
    warnungen = [w for w in start_warnungen + warnungen if not w.startswith("HINWEIS:")]
    if warnungen:
        if worker:
            stand, letzte = text.rsplit("\n", 1)
            text = stand + " · WARNUNG: " + "; ".join(warnungen) + "\n" + letzte
        else:
            text += " · WARNUNG: " + "; ".join(warnungen)
    if hinweise:
        text += "\n" + "\n".join(hinweise)
    if not worker:
        print(text, flush=True)
        # Lokalen Snapshot nach Anlage erneuern; Fern-Listen bleiben je Lauf einmalig.
        suche.listen.pop(None, None)
        nachlauf = eltern_nachlauf(naht, nr, eltern_wahl, not angelegt, None, ordner, sitzung)
        # Die frische Eltern-Aufloesung wird nicht durch einen dritten Suchlauf ersetzt.
        return "\n".join(z for z in (nachlauf, kinder_nachhaengen(naht, nr, None, ordner, suche)) if z)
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
    if plan.get("fremder_starter"):
        alle = start_agenten(naht, naht.orca("agent", "list"),
                            "Sitzungsliste unvollstaendig; Neustart nicht pruefbar", ordner=plan["ordner"])
        if any(a.get("orcaSessionId") == plan["starter"] for a in alle):
            raise Abbruch("Selbst-Neustart ueber --rechner gesperrt; ohne --rechner aufrufen")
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
            raise Abbruch(f"Sitzung {sid} auf fremder oder unklarer hostId", code="fremde-host")
        if a.get("state") != "done" and not (eigener_arbeitet and sid == plan["starter"]
                                                and a.get("state") in ERREICHBARE_ZUSTAENDE):
            raise Abbruch(f"Sitzung {sid} laeuft noch (state: {a.get('state')}); erst Zug beenden",
                         code="sitzung-laeuft")
        if sid in markiert:
            if a.get("kind") != "chat":
                raise Abbruch(f"Alt-Chat {sid} ist kein Chat")
            continue
        if not naht.sitzung_offen(sid):
            geschlossen.append(sid)
        elif a.get("kind") == "chat":
            kandidaten.append(a)
        else:
            raise Abbruch(f"Terminal-Sitzung {sid} ist erreichbar; Tab schließen", code="terminal-offen")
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


def plan_fehler(plan, text, code="sonstig"):
    """Fehler und Grund-Code bleiben gleich lang (#4033, E1): `selbst_anmelden()` reicht den Code
    des ersten Fehlers bis `main()` durch (`NACHFOLGE-GRUND:`)."""
    plan["fehler"].append(text)
    plan["fehler_codes"].append(code)


def neustart_plan(naht, nr, sitzung, agent=None, model=None, *, selbst=False, eigener_arbeitet=False,
                  fremder_starter=False):
    """E7.11h 5a/5b lesend: genau ein erreichbarer done-Chat - oder, wenn es keinen gibt, allein
    eingetragene Alt-Chats mit frischem done (Fortsetzung ohne Umbenennen); keine Prozess-Annahmen.
    Start-Werkzeug/-Modell kommen aus dem Feld `agent` des alten Chats bzw. `--agent`/`--model`
    (Befund #1123); fehlerhafte Wahl bricht vor jeder Wirkung ab."""
    plan = {"nr": str(nr), "startbar": False, "fehler": [], "starter": sitzung,
            "h7": None, "ignorieren": set(), "alt_chats": set(),
            "wahl": {"werkzeug": agent, "modell": model}, "selbst": selbst,
            "fremder_starter": fremder_starter,
            "fehler_codes": []}
    ziele = [z for z in worktrees(naht, nr=str(nr)) if z.nr == str(nr)]
    if len(ziele) != 1:
        plan_fehler(plan, f"{len(ziele)} Ticket-Worktrees zu #{nr} (erwartet: 1)", "worktree-anzahl")
        return plan
    ordner, zweig = ziele[0].pfad, ziele[0].zweig
    plan.update(ordner=ordner, zweig=zweig)
    try:
        plan["alt_chats"] = alt_chats_lesen(ordner)
        plan["auftrag_lesbar"] = True
    except OSError as exc:
        plan["auftrag_lesbar"] = False
        plan_fehler(plan, f"Auftrag.md nicht lesbar ({exc})")
    try:
        plan["h7"], plan["h7_herkunft"] = naht.halte_stellung(nr, "h7")
    except (Abbruch, OrcaAusfall) as exc:
        plan["h7"] = None
        plan_fehler(plan, f"Tafel h7 nicht lesbar ({exc})", "h7-unlesbar")
    if not sitzung:
        plan_fehler(plan, f"{SESSION_VAR} fehlt: Starter-Sitzung nicht bestimmbar "
                          "(Schutz vor dem Neustart der eigenen Sitzung)", "orca-sitzungs-id-fehlt")
    orca_eintraege(naht, "Orca-Worktree-Liste unvollstaendig; Neustart nicht pruefbar",
                   lokaler_pfad=ordner)
    alle = start_agenten(naht, naht.orca("agent", "list"),
                         "Sitzungsliste unvollstaendig; Neustart nicht pruefbar", ordner=ordner)
    starter = [a for a in alle if isinstance(a, dict) and a.get("orcaSessionId") == sitzung]
    starter_eintrag = starter[0] if len(starter) == 1 else None
    if fremder_starter:
        plan["starter_host"] = "local"
        if starter:
            plan_fehler(plan, "Selbst-Neustart ueber --rechner gesperrt; ohne --rechner aufrufen")
    else:
        plan["starter_host"] = starter_eintrag.get("hostId") if starter_eintrag else None
        if starter_eintrag is None:
            plan_fehler(plan, "Starter-Sitzung fehlt oder ist mehrdeutig in Orca-Liste")
        if not isinstance(plan["starter_host"], str) or not plan["starter_host"].strip():
            plan_fehler(plan, "Starter-Sitzung ohne lesbare hostId")
    try:
        kandidaten, geschlossen = neustart_eintraege(naht, plan, eigener_arbeitet=eigener_arbeitet)
        plan["geschlossen"] = geschlossen
        vermerkt = plan["alt_chats"] & plan["bekannte_ids"]
        if not kandidaten and vermerkt:
            # Zweiter Lauf nach unklarem oder erfolglosem Start: neben geschlossenen Eintraegen
            # nur eingetragene Alt-Chats mit frischem done - frisch starten, nichts umbenennen.
            plan["ignorieren"] = vermerkt
        elif len(kandidaten) != 1:
            raise Abbruch(f"{len(kandidaten)} erreichbare Chat-Sitzungen im Ordner (erwartet: 1)",
                         code="chats-anzahl")
        else:
            ziel = kandidaten[0]
            alt = ziel["orcaSessionId"]
            if alt == sitzung and not selbst:
                raise Abbruch("die Chat-Sitzung ist die Starter-Sitzung selbst")
            if selbst and alt != sitzung:
                raise Abbruch("--selbst: eigener Chat ist nicht der eine erreichbare Chat",
                         code="eigener-chat-nicht-einziger")
            titel = ziel.get("title")
            if not isinstance(titel, str) or not titel.strip():
                raise Abbruch(f"Chat {alt} ohne lesbaren alten Titel; Rueckbenennen nicht moeglich")
            plan.update(alt_sitzung=alt, alt_titel=titel, alt_eintrag=ziel)
            plan["ignorieren"] = vermerkt | {alt}
        if selbst and plan.get("alt_sitzung") != sitzung:
            raise Abbruch("--selbst: eigene Sitzung fehlt als unvermerkter Chat", code="eigene-sitzung-fehlt")
    except Abbruch as exc:
        plan_fehler(plan, str(exc), exc.code)
    # E7.11h (Befund #1123): Start-Werkzeug aus dem Feld `agent` des alten Chats (bei der
    # Fortsetzung aller vermerkten Alt-Chats, einheitlich); `--agent` ueberschreibt. Lesend vor jeder
    # Wirkung; ein Fehlbefund bricht den echten Lauf vor dem Umbenennen ab.
    if plan["ignorieren"]:
        try:
            plan.update(neustart_werkzeug(naht, plan, alle, agent, model))
        except Abbruch as exc:
            plan_fehler(plan, str(exc), exc.code)
    try:
        plan["issue"] = naht.ticket_holen(str(nr), None, None, None, None)
        plan["projekt"] = naht.projekt(plan["issue"])
        from ticket_sitzung import PAPIER_PROJEKT
        if weg_erkennen(naht, nr, ordner) == "ks-bau":      # B'7.3b (V8)
            werkstueck_starten(naht, PAPIER_PROJEKT, Ziel(ordner, zweig), pruefen=True)
            plan["werkstueck_ungeprueft"] = (
                "Papier: Bestand lesend geprueft; Anlage, Repo-Anmeldung, Sicht und "
                "Einhaengen nicht geprueft (schreibend)")
        if plan["projekt"] is not None:
            werkstueck_starten(naht, plan["projekt"], Ziel(ordner, zweig), pruefen=True)
            plan["werkstueck_ungeprueft"] = (
                "Werkstueck: Bestand lesend geprueft; Anlage, Repo-Anmeldung, Sicht und "
                "Einhaengen nicht geprueft (schreibend)")
    except Abbruch as exc:
        plan_fehler(plan, f"Ticket #{nr} nicht lesbar ({exc})", exc.code)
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
        zeilen.append("Echter Lauf: verweigert sich bei Tafel h7 = an (Halt wie bisher; bei `an` haelt "
                      "die Sitzung an, meldet den Fuellstand mit `ZWISCHENSTAND:` und Hans waehlt)")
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
            raise Abbruch("Merker gesperrt, spaeter wiederholen", code="merker-gesperrt") from exc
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
            raise Abbruch(selbst_blocktext(vorher),
                          code="merker-gesperrt" if vorher["zustand"] in SELBST_GESPERRT else "merker-aktiv")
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


def fern_neustart_vor_ort(naht, nr, sitzung, agent, rolle, starter_ticket, pruefen, ort):
    """E4: lokale Vorbereitung am Ordner-Rechner, niemals Launch aus dem Fernterminal."""
    ziele = [z for z in worktrees(naht) if z.nr == str(nr)]
    if not ziele:
        raise Abbruch(f"am Rechner {ort} kein Ordner zu #{nr}; nichts geaendert")
    plan = neustart_plan(naht, nr, sitzung, agent=agent, fremder_starter=True)
    pfad = selbst_pfad(ziele[0].pfad, nr)
    werkzeug_ok = plan.get("werkzeug") == "claude" and plan.get("alt_agent") == "claude"
    if pruefen:
        daten = selbst_snapshot(pfad)
        frei = selbst_starter_frei(naht, daten, plan)
        bericht = (neustart_bericht(plan) + "\n" + selbst_bericht(naht, pfad, freigabe=False)
                   + "\nStarter-Weg frei: " + ("ja" if frei else "nein"))
        if plan["startbar"] and not werkzeug_ok:
            bericht += f"\nWerkzeug des Alt-Chats ist {plan['alt_agent']}; fern nur claude; nichts geaendert"
        return json.dumps({"bericht": bericht,
                           "status": 0 if plan["h7"] != "an" and plan["startbar"] and frei and werkzeug_ok else 1},
                          ensure_ascii=True)
    if plan["h7"] == "an":
        raise Abbruch("Tafel h7 steht auf an: neustart verweigert sich", code="h7-an")
    if not plan["startbar"]:
        raise Abbruch("Neustart nicht moeglich: " + "; ".join(plan["fehler"]))
    if not werkzeug_ok:
        raise Abbruch(f"Werkzeug des Alt-Chats ist {plan['alt_agent']}; fern nur claude; nichts geaendert")
    daten, vorher = selbst_reservieren(naht, pfad, "starter")
    vorbereitet = False
    try:
        if selbst_doppelstart(vorher, plan, False):
            raise Abbruch("Nachfolge ist schon gestartet; Starter-Weg nicht noetig")
        args = argparse.Namespace(rolle=rolle)
        ergebnis = json.loads(neustart_ausfuehren(naht, plan, args, fern=True, starter_ticket=starter_ticket))
        # Der Terminal-Prozess endet vor dem Launch beim Aufrufer. Deshalb kein
        # prozessgebundener `starter` und keine Freigabe im Versand/Launch-Spalt:
        # `unklar` sperrt auch bei totem Eigner, Verbindungsabbruch und Launch-Fehler.
        # Erst der bestaetigte neue Chat darf mit dem Besitzzeichen abschliessen.
        if selbst_wechsel(pfad, daten["zeichen"], {"starter"}, "unklar",
                          grund="Fern-Vorbereitung beendet; Launch noch nicht bestaetigt",
                          handgriff=selbst_handgriff()) is None:
            raise Abbruch("Fern-Reservierung verloren; kein Launch, in Orca pruefen")
        vorbereitet = True
        ergebnis["reservierung"] = daten["zeichen"]
        return json.dumps(ergebnis, ensure_ascii=True)
    finally:
        # Vor dem Launch bleibt bei behandeltem Vorbereitungsfehler der bisherige
        # Rueckweg erhalten; nach erfolgreicher Vorbereitung bleibt die Sperre stehen.
        if not vorbereitet and selbst_erledigt(vorher):
            with selbst_sperre(pfad):
                aktuell = selbst_lesen(pfad)
                if aktuell and aktuell["zeichen"] == daten["zeichen"]:
                    selbst_schreiben(pfad, vorher)
        elif not vorbereitet:
            selbst_wechsel(pfad, daten["zeichen"], {"starter"}, "zurueckgezogen",
                           grund="Fern-Vorbereitung gescheitert; kein Launch")


def fern_neustart_abschliessen(naht, nr, ordner, zeichen, sid):
    """Nur der Besitzer darf nach bestaetigtem Fern-Launch die Ziel-Sperre abschliessen."""
    pfad = selbst_pfad(Path(ordner), nr)
    if selbst_wechsel(pfad, zeichen, {"unklar"}, "erledigt", neue_sitzung=sid,
                      grund="Fern-Chat bestaetigt", handgriff="") is None:
        raise Abbruch("Neuer Chat gestartet, Abschlussmerker nicht im eigenen Besitz; "
                      "in Orca pruefen, kein zweiter Start")
    return "Fern-Neustart abgeschlossen"


def fern_neustart(naht, args, sitzung):
    """E4: Rollen-Pruefung hier, alle Ordner-Pruefungen ausschliesslich am Ziel."""
    naht._planer_geprueft = None
    if args.rolle == "planer":
        planer_rolle_pruefen(naht, args.nr)
        naht._planer_geprueft = int(args.nr)
    if args.rechner.casefold() == "local":
        raise Abbruch("Selbst-Neustart ueber --rechner gesperrt; ohne --rechner aufrufen")
    if (args.agent not in (None, "claude") or args.model is not None
            or args.selbst or args.abbrechen or args.geprueft or args.trotzdem
            or args.selbst_lauf or args.zeichen):
        raise Abbruch("neustart --rechner: nur claude, kein --model, --selbst, --abbrechen, "
                      "--geprueft oder --trotzdem; nichts geaendert")
    if not sitzung:
        raise Abbruch(f"{SESSION_VAR} fehlt: Starter-Sitzung nicht bestimmbar; nichts geaendert")
    if not args.pruefen and naht.rolle(Path.cwd()) not in ROLLEN_DELEGATOR:
        hinweis = naht.rolle_veraltet(Path.cwd())
        raise Abbruch("nur Manager oder Planer" + ("\n" + hinweis if hinweis else ""))
    starter_ticket, starter_rolle = None, None
    try:
        selektor = eltern_selektor(
            naht, sitzung, folge="Starter-Nummer nicht bestimmbar; Fern-Neustart laeuft weiter")
        starter_ticket, grund = starter_nummer(selektor)
        starter_rolle = starter_rolle_lesen(naht, selektor)
    except Abbruch as exc:
        grund = str(exc)
    if starter_ticket is None:
        print(f"WARNUNG: Starter-Ticket nicht eingetragen: {grund}", file=sys.stderr)
    if not args.pruefen:
        for warnung in planer_zuordnen(
                naht, args.nr, rolle=args.rolle, rolle_angegeben=args.rolle is not None,
                starter=starter_ticket, starter_rolle=starter_rolle,
                bestand_lesen=lambda: fern_bestand_lesen(naht, args.nr, args.rechner)):
            print(f"WARNUNG: {warnung}", file=sys.stderr)
    ort = ort_name(args.rechner)
    aufruf = (f"fern_neustart_vor_ort(Naht(), {args.nr!r}, {sitzung!r}, {args.agent!r}, "
              f"{args.rolle!r}, {starter_ticket!r}, {args.pruefen!r}, {ort!r})")
    try:
        text = fern_lauf(naht, args.rechner, args.nr,
                         [fern_neustart_vor_ort],
                         aufruf, ort, befehl="neustart", nur_lesen=args.pruefen)
    except _FernOrdnerFehlt as exc:
        # E5: nur der Aufrufer liest die volle Fernsicht. Neustart hat keinen ordnerlosen Kern.
        ordnerlos_pruefen(naht, args.nr, "neustart", rest_rechner=exc.umgebung, abwesend=exc.abwesend)
        raise Abbruch(str(exc)) from exc
    ergebnis = json.loads(text)
    if args.pruefen:
        print(ergebnis["bericht"])
        return ergebnis["status"]
    if ergebnis["werkzeug"] != "claude":
        raise Abbruch("Fern-Vorbereitung ohne Claude-Beleg; kein Launch")
    beleg = {}
    # Alte Klone liefern noch kein Rollenfeld; deren vorhandene Lese-API bleibt nutzbar.
    rolle = args.rolle or "ticket"
    try:
        gelesen = (ergebnis["rolle"] if "rolle" in ergebnis else
                   fern_rolle_lesen(naht, args.nr, args.rechner))
        if gelesen not in ROLLEN:
            raise ValueError(f"unbekannte Rolle: {gelesen!r}")
        rolle = gelesen
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        ergebnis["warnungen"].append(f"Fern-Rolle nicht gelesen: {exc}; Start mit bisheriger Rolle {rolle}")
    text = fern_launchen(naht, args.rechner, args.nr, ergebnis["ordner"], rolle,
                         ergebnis["titel"], warnungen=ergebnis["warnungen"], start_beleg=beleg,
                         ersatz=f"Am Rechner {ort} Ordner {ergebnis['ordner']} und agent list pruefen; "
                                "alter Chat bleibt markiert; kein zweiter Start")
    # Ein zusaetzlicher Fern-Abschnitt ist fuer die Ziel-Sperre notwendig: erst nach
    # fern_chat_pruefen, nie nach einer blossen Launch-Antwort. Kein neuer Wartewert.
    aufruf = (f"fern_neustart_abschliessen(Naht(), {args.nr!r}, {ergebnis['ordner']!r}, "
              f"{ergebnis['reservierung']!r}, {beleg['neue_sitzung']!r})")
    try:
        fern_lauf(naht, args.rechner, args.nr, [fern_neustart_abschliessen], aufruf, ort,
                  befehl="neustart", nur_lesen=args.pruefen)
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        raise Abbruch(f"Neuer Chat gestartet, Abschluss am Ziel nicht bestaetigt: {exc}; "
                      "in Orca und Nachfolge-Merker pruefen, kein zweiter Start") from exc
    return text


def neustart(naht, args):
    """`neustart` (E7.11h): markieren und frisch starten, niemals einen Prozess beenden."""
    sitzung = os.environ.get(SESSION_VAR, "").strip()
    if args.rechner:
        return fern_neustart(naht, args, sitzung)
    if args.selbst_lauf:
        return selbst_warten(naht, Path(args.selbst_lauf), args.zeichen)
    ziele = [z for z in worktrees(naht, nr=str(args.nr)) if z.nr == str(args.nr)]
    if not ziele and not args.selbst:
        ordnerlos_pruefen(naht, str(args.nr), "neustart")
    if len(ziele) != 1:
        if args.selbst and not args.pruefen and not args.abbrechen:
            # #4033 Audit: auch diese Verweigerung zaehlt fuer die Erfolgsquote. Ohne eindeutigen Ticket-Worktree
            # liegt die Protokolldatei im aktuellen Ordner (`_runtime/<nr>/`); ohne Ticketnummer ginge sie nur laut.
            selbst_protokoll(selbst_pfad(Path.cwd(), args.nr), args.nr, sitzung, "verweigert", "worktree-anzahl")
        raise Abbruch(f"{len(ziele)} Ticket-Worktrees zu #{args.nr} (erwartet: 1)", code="worktree-anzahl")
    pfad = selbst_pfad(ziele[0].pfad, args.nr)
    if args.pruefen:
        # Lokal zuerst: der Befund bleibt auch bei einem Orca-Ausfall sichtbar.
        print(selbst_bericht(naht, pfad, freigabe=False), flush=True)
    if args.selbst and not args.pruefen:
        if args.abbrechen:
            return selbst_abbrechen(naht, pfad, args.geprueft)
        return selbst_anmelden(naht, args, pfad, sitzung)
    naht._planer_geprueft = None
    if args.rolle == "planer" and not args.selbst:
        planer_rolle_pruefen(naht, args.nr)
        naht._planer_geprueft = int(args.nr)
    if not args.pruefen:
        if not sitzung:
            raise Abbruch(f"{SESSION_VAR} fehlt: der Neustart laeuft nur aus einer Orca-Planer-Sitzung; "
                          "nichts geaendert")
        if naht.rolle(Path.cwd()) not in ROLLEN_DELEGATOR:
            hinweis = naht.rolle_veraltet(Path.cwd())
            raise Abbruch("nur Manager oder Planer" + ("\n" + hinweis if hinweis else ""))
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
        raise Abbruch("Tafel h7 steht auf an: neustart verweigert sich; bei `an` haelt die Sitzung an, "
                      "meldet den Fuellstand mit `ZWISCHENSTAND:` und Hans waehlt. "
                      f"{neustart_handgriff(args.nr, plan['wahl'])}", code="h7-an")
    if not plan["startbar"]:
        raise Abbruch("Neustart nicht moeglich: " + "; ".join(plan["fehler"])
                      + f". {neustart_handgriff(args.nr, plan['wahl'])}")
    return neustart_ausfuehren(naht, plan, args)


def selbst_h7(naht, nr):
    """#4033, E1: `an` und `nicht lesbar` sind zwei Gruende (`h7-an`, `h7-unlesbar`); beide Texte
    ohne Bitte. Eine unlesbare Tafel gilt weiter nicht als `semi`/`aus` (Kern S2)."""
    try:
        st, _ = naht.halte_stellung(nr, "h7")
    except Abbruch as exc:
        raise Abbruch(f"Tafel h7 nicht lesbar ({exc}): --selbst verweigert sich; Tafel unlesbar, lies "
                      f"`python scripts/halte_tafel.py zeigen {nr} h7` selbst", code="h7-unlesbar") from exc
    if st not in ("semi", "aus"):
        raise Abbruch("Tafel h7 steht auf an: --selbst verweigert sich; Halt, die Sitzung meldet den "
                      "Fuellstand mit `ZWISCHENSTAND:` und Hans waehlt", code="h7-an")


def selbst_protokoll(pfad, nr, sitzung, art, code=None):
    """#4033, E1: eine angehaengte JSON-Zeile je Anmeldung (`angemeldet`) und je Verweigerung
    (`verweigert` + Code) in `neustart_selbst_protokoll.jsonl` neben dem Merker (Wegwerf-Ordner,
    nie versioniert). Der Merker wird ueberschrieben, diese Datei nie. Schreibfehler: laute
    stderr-Zeile, nie ein Abbruch der Anmeldung (Messspur, kein Teil des Ablaufs)."""
    zeile = {"zeit": datetime.now(UTC).isoformat(), "ticket": str(nr), "sitzung": sitzung, "art": art}
    if code is not None:
        zeile["code"] = code
    try:
        datei = pfad.with_name("neustart_selbst_protokoll.jsonl")
        datei.parent.mkdir(parents=True, exist_ok=True)
        with datei.open("a", encoding="utf-8") as f:
            f.write(json.dumps(zeile, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"Nachfolge-Protokoll nicht geschrieben: {exc}", file=sys.stderr)


def selbst_anmelden(naht, args, pfad, sitzung):
    """Eine Verweigerung wird mit ihrem Code protokolliert (E1) und dann unveraendert weitergereicht."""
    try:
        return selbst_anmelden_kern(naht, args, pfad, sitzung)
    except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
        code = exc.code if isinstance(exc, Abbruch) else "sonstig"
        selbst_protokoll(pfad, args.nr, sitzung, "verweigert", code)
        raise


def selbst_anmelden_kern(naht, args, pfad, sitzung):
    """Teil A: zuerst reservieren, dann nur lesen; erst der Warte-Prozess benennt um."""
    daten, vorher = selbst_reservieren(naht, pfad, "anmeldung")
    zeichen = daten["zeichen"]
    try:
        selbst_h7(naht, args.nr)
        if not naht.windows():
            raise Abbruch("--selbst braucht den Windows-Start ueber WMI", code="kein-windows-start")
        rolle = naht.rolle(Path.cwd())
        if rolle not in ROLLEN:
            raise Abbruch("--selbst: eigene Rolle aus Auftrag.md nicht lesbar", code="rolle-unlesbar")
        ordner = pfad.parents[2]
        wurzel = naht.git("rev-parse", "--show-toplevel", cwd=Path.cwd()).stdout.strip()
        if norm(Path.cwd()) != norm(ordner) or norm(wurzel) != norm(ordner):
            raise Abbruch("--selbst nur im eigenen Ticket-Ordner (Git-Wurzel gleich Ticket-Ordner)",
                         code="ordner-abweichend")
        text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
        starter = re.findall(r"^Starter: orca_session_id:([^\s]+)$", text, re.MULTILINE)
        # #4033, E1: keine Zeile = von Hand geoeffnete Sitzung, zulaessig (`starter = None`);
        # mehr als eine Zeile bleibt mehrdeutig.
        if len(starter) > 1:
            raise Abbruch("--selbst: mehrere Zeilen Starter: orca_session_id:<id> in Auftrag.md (mehrdeutig)",
                          code="starter-mehrdeutig")
        plan = neustart_plan(naht, args.nr, sitzung, agent=args.agent, model=args.model,
                             selbst=True, eigener_arbeitet=True)
        if not plan["startbar"]:
            raise Abbruch("--selbst: " + "; ".join(plan["fehler"]), code=plan["fehler_codes"][0])
        selbst_h7(naht, args.nr)
        daten = selbst_wechsel(pfad, zeichen, {"anmeldung"}, "anmeldung", nr=str(args.nr),
                               ordner=str(ordner), alt=sitzung, starter=starter[0] if starter else None,
                               rolle=rolle,
                               agent=args.agent, model=args.model, orca_pfad=naht.orca_pfad(),
                               claude_pfad=naht.claude_pfad())
        if daten is None:
            raise Abbruch("Anmeldung zurueckgezogen; kein Warte-Prozess gestartet", code="anmeldung-zurueckgezogen")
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
                      handgriff=selbst_handgriff() if unklar else "",
                      code="start-unklar" if unklar else "start-fehlgeschlagen")
        # #4033 Audit: der Grund-Code bleibt erhalten (sonst `NACHFOLGE-GRUND: sonstig`).
        raise Abbruch(str(exc), code="start-unklar" if unklar else "start-fehlgeschlagen") from exc
    # Kein Deckel: erster Herzschlag oder nachgewiesener Tod, nie ein Dateialter.
    warte_eigner = None
    while True:
        try:
            aktuell = selbst_snapshot(pfad)
        except Abbruch:
            naht.pause()
            continue
        if aktuell is None or aktuell["zeichen"] != zeichen:
            raise Abbruch("Anmeldung zurueckgezogen", code="anmeldung-zurueckgezogen")
        if aktuell["zustand"] not in ("anmeldung", "wartet", "startet", "erledigt"):
            raise Abbruch(f"Nachfolge {aktuell['zustand']}: {aktuell.get('grund', '')}", code="warteprozess-tot")
        if aktuell.get("erster_herzschlag"):
            # #4033 Audit: `angemeldet` erst nach bestaetigtem Start (erster Herzschlag), nie davor.
            selbst_protokoll(pfad, args.nr, sitzung, "angemeldet")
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
            selbst_melden(naht, pfad, zeichen, "fehler", "Warte-Prozess vor erstem Herzschlag gestorben",
                          code="warteprozess-tot")
            raise Abbruch("Warte-Prozess vor erstem Herzschlag gestorben", code="warteprozess-tot")
        naht.pause()


def nachfolge_grund(args, exc):
    """#4033, E1: bei `neustart --selbst` (Anmeldung) ist die letzte Zeile jeder Verweigerung
    `NACHFOLGE-GRUND: <code>`, maschinenlesbar (die Sitzung meldet ihn mit `ZWISCHENSTAND:`)."""
    if args.selbst and not args.pruefen and not args.abbrechen and not args.selbst_lauf:
        code = exc.code if isinstance(exc, Abbruch) else "sonstig"
        print("NACHFOLGE-GRUND: " + code, file=sys.stderr)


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


def selbst_melden(naht, pfad, zeichen, zustand, grund, *, handgriff="", orca_erreichbar=True,
                  code="sonstig"):
    daten = selbst_wechsel(pfad, zeichen, SELBST_AKTIV, zustand, grund=grund, handgriff=handgriff)
    if daten is None:
        return
    if zustand in ("chat_geschlossen", "zurueckgezogen"):
        return
    text = f"Neustart ticket-{daten['nr']} nicht ausgefuehrt: {grund} {handgriff}"
    if zustand in SELBST_FEHLER:
        # #4033, E1: Fehlermeldung mit dem konkreten Grund; keine Bitte, kein Tafel-Rueckfall.
        text += f"\nNACHFOLGE-GRUND: {code}"
    fehler = []
    # V-1/#4281: dieselbe Planer-Quellenfolge wie im Stop-Hook, erst dann der Altweg.
    # Die Nachfolge-Bitte an die eigene alte Sitzung bleibt unveraendert.
    import nachzug
    starter_ticket = None
    kommentar_weg = False
    planer_defekt = False
    planer_netzfehler = False
    if zustand == "fehler":
        try:
            ordner = Path(daten["ordner"])
            def lesen(nummer, feld):
                nonlocal planer_netzfehler
                try:
                    roh = naht.gh("issue", "view", nummer, "--json", feld)
                except (Abbruch, OSError, SystemExit) as exc:
                    # Fehlgeschlagener Netz-/CLI-Aufruf, keine widerlegte Zuständigkeit.
                    planer_netzfehler = True
                    raise ValueError(str(exc)) from exc
                return json.loads(roh)
            planer, quelle, hinweis = nachzug.planer_melde_ziel(ordner, ordner, lesen=lesen)
            if quelle == "Lesefehler":
                planer_defekt = True
                fehler.append(hinweis)
            elif planer is not None:
                starter_ticket, kommentar_weg = planer, True
            else:
                weg = nachzug._meldeweg(ordner)
                starter_ticket = nachzug._starter_ticket(ordner)
                kommentar_weg = nachzug._kommentar_meldeweg(ordner, weg, starter_ticket)
        except (OSError, UnicodeDecodeError, ValueError, KeyError) as exc:
            fehler.append(f"Meldeweg nicht lesbar: {exc}")
    eigen = text
    if fehler:
        # Nur eine defekte Planer-Quelle sperrt Orca; andere Meldewegfehler behalten den Altweg.
        kommentar_weg = planer_defekt
        kein_weckruf = planer_defekt or not orca_erreichbar
        eigen += "\n" + ("kein Weckruf: " if kein_weckruf else "") + "; ".join(fehler)
    elif kommentar_weg and zustand == "fehler" and starter_ticket is None:
        eigen = text + "\nkein Weckruf: Starter-Ticket unbekannt"
    # Ein Versuch je Meldeweg (Plan Punkt 7), Fehler bleiben lokal sichtbar.
    try:
        import absender_vormerkung
        naht.gh("issue", "comment", daten["nr"], "--body", absender_vormerkung.mit_sitzungsmarke(eigen))
    except (Abbruch, OSError, ValueError, SystemExit) as exc:
        fehler.append(f"Ticket-Kommentar gescheitert: {exc}")
        if planer_defekt and planer_netzfehler:
            # Systemgrenze GitHub: nur wenn auch der eigene Kommentar nicht ankam,
            # den bisherigen Orca-Weckruf mit dem konkreten Lesefehler erhalten.
            kommentar_weg = False
            text += "\n" + "; ".join(fehler)
    if kommentar_weg and zustand == "fehler":
        if starter_ticket is not None:
            kopf = nachzug._uebergabe_kopf(daten["nr"], starter_ticket, "NEUSTART",
                                                f"Neustart ticket-{daten['nr']} nicht ausgefuehrt")
            try:
                naht.gh("issue", "comment", starter_ticket, "--body",
                        absender_vormerkung.mit_sitzungsmarke(kopf + "\n\n" + text))
            except (Abbruch, OSError, ValueError, SystemExit) as exc:
                fehler.append(f"Starter-Kommentar gescheitert: {exc}")
    elif orca_erreichbar:
        # #4033, E1: ohne Starter-Zeile (von Hand geoeffnete Sitzung) geht auch `fehler` an die alte Sitzung.
        ziel = daten["starter"] if zustand == "fehler" and daten.get("starter") else daten["alt"]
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
    naht.claude_programm = daten.get("claude_pfad")  # fehlt bei alten Anmeldungen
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
                              orca_erreichbar=False, code="orca-ausfall")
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
            selbst_melden(naht, pfad, zeichen, "abgebrochen", str(exc), code=exc.code)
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
                selbst_melden(naht, pfad, zeichen, "abgebrochen", "Tafel h7 nicht mehr semi/aus",
                              code="h7-unlesbar" if plan["h7"] is None else "h7-an")
                return 1
            if not plan["startbar"]:
                raise Abbruch("; ".join(plan["fehler"]), code=plan["fehler_codes"][0])
            # Einlese-Grenze Wechsel-Datei (E1e): alter oder unbekannter Wert -> ValueError
            # -> bestehender Fehlerweg (laut, Nachfolge nicht gestartet).
            # `null` ist keine gueltige Rolle der Datei (die Anmeldung schreibt immer einen Wert): laut, nie "ticket".
            if daten["rolle"] is None:
                raise ValueError("Wechsel-Datei traegt keine Rolle (null)")
            args = SimpleNamespace(rolle=rolle_normalisieren(daten["rolle"]))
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
            selbst_melden(naht, pfad, zeichen, zustand, str(exc), handgriff=handgriff,
                          code=exc.code if isinstance(exc, Abbruch) else "sonstig")
            return 1


def neustart_ausfuehren(naht, plan, args, *, fern=False, starter_ticket=None):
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
            starter_behalten=plan["selbst"], worker=fern, starter_ticket=starter_ticket)
        if not bereit:
            raise Abbruch(stand)
        neustart_frisch(naht, plan, markiert=True)
        if fern:
            # Ergebnis bleibt Text im bestehenden KS_ENDE_RESULT-Vertrag.
            return json.dumps({"ordner": str(ordner), "titel": plan["issue"]["title"],
                               "werkzeug": plan["werkzeug"], "warnungen": warnungen,
                               "rolle": naht.rolle(ordner)}, ensure_ascii=True)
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
                f"{', '.join(sorted(plan['ignorieren']))}) · {text} · alte Tabs bleiben "
                "(Titel „alt – nicht benutzen“, nichts zu tun)")
    else:
        text = (f"#{nr}: alter Chat umbenannt (Sitzung {alt}; alter Titel: {plan['alt_titel']!r}) · "
                f"{text} · alter Tab bleibt (Titel „alt – nicht benutzen“, nichts zu tun)")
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
                f"{bleibt}; {tabs} (Titel „alt – nicht benutzen“, nichts zu tun)")
    grund = "neuer Chat nicht gefunden" if not neu else f"{len(neu)} neue Chats gefunden"
    raise Abbruch(f"{bleibt}; Start unklar: {meldung}; {grund}; "
                  f"kein zweiter Start. {neustart_unklar_handgriff(nr, plan['wahl'])}")


def ausgabe_utf8():
    """stdout/stderr auf UTF-8 stellen (`lage` und `auf`): der Leser liest die Ausgabe als UTF-8
    ("Ähnliche", "·", "…"); bei umgeleiteter Ausgabe schriebe Python sonst cp1252 (Befund 8). Ein
    Mechanismus fuer beide Befehle, kein Ersatzweg."""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


class ArgumentFehler(SystemExit):
    """Exit 2 wie `parser.error`, aber `str()` traegt den Text (lesbar fuer Aufrufer und Tests)."""

    def __init__(self, text):
        super().__init__(2)
        self.text = text

    def __str__(self):
        return self.text


def argumentfehler(parser, text):
    """Wie `parser.error` (Usage und Text auf stderr, Exit 2), mit lesbarem Text im Ausnahmewert."""
    parser.print_usage(sys.stderr)
    print(f"{parser.prog}: error: {text}", file=sys.stderr)
    raise ArgumentFehler(text)


def raeum_liste_lesen(pfad=None):
    """Raeum-Liste vollstaendig validieren, bevor irgendeine Wirkung erlaubt ist."""
    try:
        daten = json.loads(Path(RAEUM_LISTE_PFAD if pfad is None else pfad).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise Abbruch(f"Raeum-Liste nicht lesbar: {exc}") from exc
    # Version 1 · Vorgabe B3 Neu 1 · unbekannte Vertraege nie ausfuehren.
    if (not isinstance(daten, dict) or type(daten.get("version")) is not int
            or daten["version"] != 1 or not isinstance(daten.get("orte"), list)):
        raise Abbruch("Raeum-Liste: version/orte ungueltig")
    enums = {"laufwerk": ("C:", "D:"), "einheit": ("ordner", "datei", "worktree"),
             "mechanik": ("orca-worktree-rm", "ps1-kindprozess", "messdaten"), "stellung": ("zaehlen", "raeumen")}
    felder = ("id", "laufwerk", "wurzel", "einheit", "mechanik", "alter_tage", "schutz", "nie",
              "quelle", "stellung", "go")
    ids = set()
    for e in daten["orte"]:
        if not isinstance(e, dict):
            raise Abbruch("Raeum-Liste: Eintrag ist kein Objekt")
        for feld in felder:
            if feld not in e:
                raise Abbruch(f"Raeum-Liste: Pflichtfeld {feld} fehlt")
            v = e[feld]
            if feld in enums:
                gueltig = isinstance(v, str) and v in enums[feld]
            elif feld in ("schutz", "nie"):
                gueltig = isinstance(v, list) and all(isinstance(s, str) for s in v)
            elif feld == "alter_tage":
                gueltig = v is None or type(v) in (int, float)
            elif feld == "go":
                gueltig = v is None or isinstance(v, str)
            else:
                gueltig = isinstance(v, str) and bool(v.strip())
            if not gueltig:
                raise Abbruch(f"Raeum-Liste: Feld {feld} ungueltig")
        if e["id"] in ids:
            raise Abbruch(f"Raeum-Liste: doppelte id {e['id']}")
        ids.add(e["id"])
        if e["stellung"] == "raeumen" and (not e["go"] or not e["go"].strip()):
            raise Abbruch(f"Raeum-Liste {e['id']}: raeumen ohne go")
    return daten["orte"]


def o1_raeumen_freigegeben(pfad=None) -> bool:
    """Ohne lesbare Liste und passend freigegebenes O1 keine Freigabe."""
    try:
        orte = raeum_liste_lesen(pfad)
    except Abbruch:
        return False
    o1 = next((e for e in orte if e["id"] == "O1" and e["mechanik"] == "orca-worktree-rm"), None)
    return o1 is not None and o1["stellung"] == "raeumen"


def wegwerf_grund(urteil):
    """Stabile ASCII-Kennungen fuer die vorhandenen Urteile."""
    if urteil == UNBEKANNT_BLEIBT:
        return "unbekannt"
    if urteil == KERN_WARTET:
        return "kern-wartet"
    if urteil == LISTE_BLOCKT:
        return "liste-blockt"
    if "Werkstueck" in urteil:
        return "werkstueck"
    if urteil == REST_URTEIL:
        return "rest"
    if urteil == VERKNUEPFUNG_URTEIL:
        return "verknuepfung"
    return {"ungesichert": "ungesichert", "ungelandet": "ungelandet",
            "orca-repo-wurzel": "repo-wurzel", "kein Ticket-Zweig": "kein-zweig"}.get(urteil, "sonstig")


def wegwerf_groesse(pfad):
    """Bytes vor einer moeglichen Raeumung erheben; Lesefehler nie als Null ausgeben."""
    def fehler(exc):
        raise exc
    try:
        if pfad.is_symlink():
            return f"{pfad.lstat().st_size} Bytes (Verweis)"
        if pfad.is_file():
            return f"{pfad.stat().st_size} Bytes"
        return str(sum((Path(w) / name).lstat().st_size
                       for w, _, namen in os.walk(pfad, onerror=fehler) for name in namen)) + " Bytes"
    except OSError:
        return "Größe unbekannt"


@contextmanager
def steuer_auf_hauptordner():
    """Lauf aus der Werkzeug-Kopie: Steuer-Aufrufe (git, Orca, `gh` ohne genanntes Repo, auch in Kind-Prozessen)
    laufen wie beim Start aus dem Hauptordner; Liste und Freigabe bleiben die der Kopie. Sonst bleibt `ROOT`."""
    global _STEUER_WURZEL
    import wurzeln
    from welle_merge import GH_ORDNER_ENV
    try:
        wurzeln.loesch_schutz(ROOT)      # zuerst: bricht auch bei nicht feststellbarer Herkunft ab
        haupt = Path(wurzeln.hauptordner_ort()) if wurzeln.ist_werkzeug_klon(ROOT) else None
    except wurzeln.WurzelFehler as exc:
        raise Abbruch(str(exc)) from exc
    if haupt is None:
        yield
        return
    vorher, _STEUER_WURZEL = _STEUER_WURZEL, haupt
    try:
        with patch.dict(os.environ, {GH_ORDNER_ENV: str(haupt)}):
            yield
    finally:
        _STEUER_WURZEL = vorher


def wegwerf(naht, ausfuehren=False):
    """O1: ausschliesslich die bestehende Sammel-Pruef-/Raeum-Kette verwenden."""
    with steuer_auf_hauptordner():
        return _wegwerf(naht, ausfuehren)


def _raeum_einzeilig(text):
    """Kommentar-Felder einzeilig serialisieren; JSON behaelt den Originaltext."""
    return " / ".join(text.splitlines())


def _wegwerf(naht, ausfuehren):
    orte = raeum_liste_lesen()
    o1 = next((e for e in orte if e["id"] == "O1" and e["mechanik"] == "orca-worktree-rm"), None)
    if o1 is None:
        raise Abbruch("Raeum-Liste: O1 mit Mechanik orca-worktree-rm fehlt")
    scharf = ausfuehren and o1["stellung"] == "raeumen"
    teil = {"routine": "orte-raeumen", "ausfuehren": scharf, "eintrag": "O1", "geraeumt": [],
            "uebersprungen": [], "melden": [], "warnungen": [], "zusatzzahl": 0,
            "kandidaten": 0, "kommentar_entwurf": None}
    if ausfuehren and not scharf:
        teil["warnungen"].append("O1 steht auf zaehlen: --ausfuehren bleibt Trockenlauf")
    geschlossen = json.loads(naht.gh("issue", "list", "--state", "closed", "--limit",
                                    str(WEGWERF_VORFILTER_LIMIT), "--json", "number"))
    if not isinstance(geschlossen, list) or any(not isinstance(e, dict) or type(e.get("number")) is not int
                                                for e in geschlossen):
        raise Abbruch("gh issue list: ungueltige Nummernliste")
    if len(geschlossen) >= WEGWERF_VORFILTER_LIMIT:
        raise Abbruch(f"gh issue list: Limit {WEGWERF_VORFILTER_LIMIT} erreicht; Liste moeglicherweise gekuerzt")
    nummern = {str(e["number"]) for e in geschlossen}
    wurzel = Path(o1["wurzel"])
    ziele = worktrees(naht, sammel=True)
    repo_wurzeln = orca_repo_wurzeln(naht)
    kandidaten = [z for z in ziele if norm(z.pfad.parent) == norm(wurzel) and z.zweig != "main"
                  and z.nr in nummern and norm(z.pfad) != norm(Path.cwd())
                  and not norm(Path.cwd()).startswith(norm(z.pfad) + os.sep)]
    teil["kandidaten"] = len(kandidaten)
    vorschlaege = []
    geraeumte = []

    def vorschlag(nr, grund, detail, groesse, rest=False):
        e = {"nr": nr, "grund": grund, "detail": detail}
        teil["uebersprungen"].append(e)
        kennung = f"KS-RAEUMEN rest {nr}" if rest else f"KS-RAEUMEN {nr} {grund}"
        if not rest and "Räumen ausgesetzt: " in detail:
            rueckweg = _raeum_einzeilig(detail.split("Räumen ausgesetzt: ", 1)[1])
        else:
            rueckweg = "Einzelpruefung mit Hans-Wort" if rest else f"ende --ticket {nr} mit Hans-Wort"
        # JSON vollstaendig; Kommentar: Urteil + 20 Detailzeilen (Router-Wahl, BAUCH),
        # damit lange Dateilisten den Sammel-Kommentar nicht sprengen.
        zeilen = detail.splitlines()
        kommentar_detail = _raeum_einzeilig("\n".join(zeilen[:21]))
        if len(zeilen) > 21:
            kommentar_detail += f" / … (+{len(zeilen) - 21} weitere Zeilen)"
        vorschlaege.append((kennung, f"{kennung} | {groesse} | {kommentar_detail} | Rueckweg: {rueckweg}"))

    for i, ziel in enumerate(kandidaten, 1):
        beginn = time.monotonic()
        print(f"[{i}/{len(kandidaten)}] pruefe {ziel.pfad} ...", file=sys.stderr, flush=True)
        groesse = wegwerf_groesse(ziel.pfad)
        try:
            # Lesende Erstpruefung wie ende --alle-pruefen: Repo-Wurzeln liefern ein Urteil,
            # keine Wirkung. Vor beenden folgt immer die frische wirkende Pruefung.
            b = pruefen(naht, ziel, None, lesend=True, sammel=True, repo_wurzeln=repo_wurzeln)
            if scharf and b.urteil in ("raeumbar", REST_URTEIL, VERKNUEPFUNG_URTEIL):
                b = pruefen(naht, ziel, None, lesend=False, sammel=True, repo_wurzeln=repo_wurzeln)
            detail = b.urteil + ("\n" + b.unsauber if b.unsauber else "")
            if b.ignoriert:
                detail += "\n" + liste(b)
            if scharf and b.urteil in ("raeumbar", REST_URTEIL, VERKNUEPFUNG_URTEIL):
                detail = beenden(naht, b, None, sammel=True)
                if "Ordner weg" in detail:
                    teil["geraeumt"].append({"nr": int(ziel.nr), "grund": "geraeumt", "detail": detail})
                    geraeumte.append(f"KS-RAEUMEN {ziel.nr} geraeumt | {groesse} | {_raeum_einzeilig(detail)} | Rueckweg: Ticket-Zweig aus origin/main")
                    continue
            grund = wegwerf_grund(
                KERN_WARTET if KERN_WARTET in detail else LISTE_BLOCKT if LISTE_BLOCKT in detail else b.urteil)
            vorschlag(int(ziel.nr), grund, detail, groesse)
        except KindArbeitet as exc:
            vorschlag(int(ziel.nr), "arbeitet", str(exc), groesse)
        except Abbruch as exc:
            if "Orca-Liste unvollstaendig" in str(exc):
                raise
            vorschlag(int(ziel.nr), "sonstig", str(exc), groesse)
        finally:
            print(f"    {teil['geraeumt'][-1]['detail'] if teil['geraeumt'] and str(teil['geraeumt'][-1]['nr']) == ziel.nr else teil['uebersprungen'][-1]['detail'] if teil['uebersprungen'] and str(teil['uebersprungen'][-1]['nr']) == ziel.nr else 'Abbruch'} ({time.monotonic() - beginn:.1f} s)",
                  file=sys.stderr, flush=True)
    bekannte = {norm(z.pfad) for z in ziele}
    with os.scandir(wurzel) as eintraege:
        for e in sorted(eintraege, key=lambda e: e.name):
            if e.name.isdecimal() or norm(e.path) in bekannte:
                continue
            if e.name != "_gesichert":
                teil["zusatzzahl"] += 1
            vorschlag(e.name, "rest", "Loser Eintrag bleibt unberuehrt", wegwerf_groesse(Path(e.path)), rest=True)
    try:
        kommentare = json.loads(naht.gh("issue", "view", WEGWERF_KOMMENTAR_TICKET, "--json", "comments"))
        alt = "\n".join(e["body"] for e in kommentare["comments"])
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        teil["warnungen"].append(f"Kommentare nicht lesbar; kein Kommentar: {exc}")
    else:
        # Wort-/Zeilenende verhindert Kollisionen etwa zwischen Rest 'x' und 'x.log'.
        neu = [zeile for kennung, zeile in vorschlaege
               if not re.search(re.escape(kennung) + r"(?=$|[\s|—])", alt)]
        text = "\n".join(geraeumte + neu)
        if text:
            teil["kommentar_entwurf"] = text
            if scharf:
                try:
                    import absender_vormerkung
                    with tempfile.TemporaryDirectory(prefix="ks_raeumen_kommentar_") as tmp:
                        pfad = Path(tmp) / "kommentar.md"
                        pfad.write_text(absender_vormerkung.mit_sitzungsmarke(text), encoding="utf-8")
                        naht.gh("issue", "comment", WEGWERF_KOMMENTAR_TICKET, "--body-file", str(pfad))
                except (Abbruch, OSError) as exc:
                    teil["warnungen"].append(f"Kommentar nicht geschrieben: {exc}")
    return teil


def abschluss_hinweis(naht, nr):
    """Nur lesen: erste Initiative ueber nr und ihren vollstaendigen Teilbaum pruefen.

    gh 2.106.1: parent ist null/Issue-Verweis, subIssues hat nodes/totalCount.
    Ein Cache gilt nur fuer diesen Nachlauf; Listen-Zustaende ersetzen nie die
    frische Ticket-Lesung. Iterative Suche ohne Tiefen- oder Kinderzahlgrenze.
    """
    cache = {}
    repo = naht.bau_repo().casefold()

    def lesen(nummer):
        if nummer not in cache:
            daten = json.loads(naht.gh("issue", "view", str(nummer), "--json",
                                      "number,state,parent,labels,subIssues"))
            if (not isinstance(daten, dict) or type(daten["number"]) is not int
                    or daten["number"] != nummer or daten["state"] not in ("OPEN", "CLOSED")):
                raise ValueError(f"Ticket #{nummer}: Nummer/Zustand unlesbar oder widerspruechlich")
            cache[nummer] = daten
        return cache[nummer]

    def verweis(daten):
        return _github_verweis(daten, repo)

    def struktur(daten):
        labels, parent, kinder = daten["labels"], daten["parent"], daten["subIssues"]
        _github_labels(daten)
        if (not isinstance(kinder, dict) or not isinstance(kinder["nodes"], list)
                or type(kinder["totalCount"]) is not int or kinder["totalCount"] < 0):
            raise ValueError(f"Ticket #{daten['number']}: labels/subIssues unlesbar")
        eltern = None if parent is None else verweis(parent)
        return any(le["name"] == "rolle:planer" for le in labels), eltern, kinder

    def vollstaendig(nummer, kinder):
        if len(kinder["nodes"]) != kinder["totalCount"]:
            raise ValueError(f"Ticket #{nummer}: subIssues unvollstaendig/widerspruechlich: "
                             f"{len(kinder['nodes'])} nodes von {kinder['totalCount']}")

    try:
        nummer = int(nr)
        geschlossen = lesen(nummer)
        if geschlossen["state"] != "CLOSED":
            return None
        _, eltern, _ = struktur(geschlossen)
        kette = {nummer}
        initiative = None
        while eltern is not None:
            if eltern in kette:
                raise ValueError(f"Kreis in GitHub-Eltern bei #{eltern}")
            kette.add(eltern)
            vorfahr = lesen(eltern)
            planer, oben, kinder = struktur(vorfahr)
            if planer:
                break
            if oben is None:
                break
            if oben in kette:
                raise ValueError(f"Kreis in GitHub-Eltern bei #{oben}")
            oberer = lesen(oben)
            oberer_planer, _, _ = struktur(oberer)
            if oberer_planer and kinder["totalCount"] > 0:
                initiative = eltern
                break
            eltern = oben
        if initiative is None or cache[initiative]["state"] == "CLOSED":
            return None

        def kinder_zuerst_offen(kinder):
            # Listenzustand steuert nur die Reihenfolge; frisch gelesen wird unten.
            # Ungueltige Verweise bleiben fuer die laute Pruefung durch verweis().
            return iter(sorted(kinder["nodes"], key=lambda node: not (
                isinstance(node, dict) and "state" in node and node["state"] == "OPEN")))

        # Vollstaendigkeit zaehlt nur im Teilbaum und erst ohne offenen Beleg.
        # Pro Kinderliste OPEN vor CLOSED; ein offenes Ticket beendet die Lesung.
        besucht = {initiative}
        stapel = [(initiative, kinder_zuerst_offen(cache[initiative]["subIssues"]))]
        while stapel:
            parent, iterator = stapel[-1]
            try:
                node = next(iterator)
            except StopIteration:
                vollstaendig(parent, cache[parent]["subIssues"])
                stapel.pop()
                continue
            kind = verweis(node)
            if kind in besucht:
                raise ValueError(f"Kreis/mehrfaches Unter-Ticket bei #{kind}")
            besucht.add(kind)
            daten = lesen(kind)
            if daten["state"] == "OPEN":
                return None
            _, oben, kinder = struktur(daten)
            if oben != parent:
                raise ValueError(f"Unter-Ticket #{kind}: widerspruechliche Eltern (erwartet #{parent})")
            stapel.append((kind, kinder_zuerst_offen(kinder)))
        if nummer not in besucht:
            raise ValueError(f"Geschlossenes Ticket #{nummer} fehlt im Teilbaum von #{initiative}")
        return f"Alles unter #{initiative} ist zu: Ziel prüfen, dann Hans das Schließen anbieten."
    except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        raise Abbruch(" ".join(str(exc).splitlines())) from exc


def main(argv=None, *, naht=None):
    try:
        return _befehl_ausfuehren(argv, naht)
    except wurzeln.WurzelFehler as exc:                 # wie `ticket_sitzung.main`: nie als Traceback
        print("ABBRUCH: " + str(exc), file=sys.stderr)
        return 1


def _befehl_ausfuehren(argv, naht):
    from ticket_sitzung import (
        DRINGLICHKEIT_WERTE,
        MARKE_PROJEKT,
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
                     help="neues Ticket als Unter-Ticket an <nr> haengen (nur mit --titel)")
    auf.add_argument("--eigenstaendig", action="store_true",
                     help="bewusst eigenes Ticket trotz aehnlicher offener Tickets (nur mit --titel)")
    auf.add_argument("--trotz", metavar="<nr>[,<nr>...]",
                     help="bereits gesehene Treffer-Tickets nennen (nur mit "
                          "--eltern/--eigenstaendig)")
    auf.add_argument("--rolle", choices=ROLLEN,
                     help="Rolle des Ordners (Vorgabe: ticket; aus dem Manager-Ordner legt --titel nur "
                          "mit planer an, manager nur ohne --eltern)")
    auf.add_argument("--rechner", help="Orca-Umgebung fuer die Fern-Sitzung als Chat (z.B. razer)")
    auf.add_argument("--weg", choices=("ks-bau",),
                     help="ein geruhtes Ticket ohne Ordner auf diesen Weg heben (nicht mit --titel/--rechner)")
    auf.add_argument("--starter", help="Fern-Starter orca_session_id:<id>, nur mit --ohne-start")
    auf.add_argument("--starter-ticket", dest="starter_ticket", metavar="<nr>",
                     help="Nummer des Starter-Tickets fuer die Fern-Meldung ohne Planer per Kommentar "
                          "(nur zusammen mit --starter und --ohne-start)")
    auf.add_argument("--ohne-start", action="store_true", help="Nur Fern-Anlage, kein Sitzungsstart")
    auf.add_argument("--agent", default="claude",
                     help="Werkzeug der Sitzung (Vorgabe: claude); die erlaubten Werte liest der Lauf "
                          "aus `orca agent installed` - kein unbekannter oder nicht installierter Wert")
    auf.add_argument("--model", default=None,
                     help=f"Modell der Sitzung (Vorgabe: bei --agent opencode {OPENCODE_VORGABE_MODELL}, "
                          "sonst keines); erlaubt sind nur Modelle mit Freigabe `routing` der "
                          "Modellkarte fuer dieses Werkzeug")
    wegwerf_parser = sub.add_parser("wegwerf", help="geschlossene Ticket-Ordner pruefen; Standard: Trockenlauf")
    wegwerf_parser.add_argument("--ausfuehren", action="store_true", help="Raeumen nach Kern-Einbau erlauben")
    wegwerf_parser.add_argument("--json", action="store_true", help="Worker-Vertrag als JSON ausgeben")
    ende = sub.add_parser("ende", help="Ticket schliessen und Orca-Ordner raeumen")
    auswahl = ende.add_mutually_exclusive_group(required=True)
    auswahl.add_argument("--ticket", type=int)
    auswahl.add_argument("--alle-pruefen", action="store_true")
    ende.add_argument("--rechner", help="Orca-Umgebung des zu schliessenden Tickets (z.B. razer)")
    ende.add_argument("--hans-wort", help="Hans' Wortlaut oder Verweis auf sein Sammel-Wort")
    ende.add_argument("--handgriffe", help="mit oder weiter:<Z> fuer alle offenen Handgriffe")
    ende.add_argument("--handgriff", action="append", default=[], help="K=mit|weiter:<Z>, wiederholbar")
    ende.add_argument("--handgriffe-grund", default="", help="Grund beim Mitschliessen")
    ende.add_argument("--protokolle", help="mit (nur aus) oder weiter:<Z> (semi)")
    ende.add_argument("--protokoll", action="append", default=[], help="K=mit|weiter:<Z>, wiederholbar")
    ende.add_argument("--sammel-wort", help="raeumt nur bereits geschlossene, gelandete, saubere Listeneintraege; "
                      "aus mit unbekannten Dateien bleibt ohne Einzelwort stehen")
    ende.add_argument("--tickets", help="freigegebene Nummern aus der Vorschau, kommagetrennt")
    ende.add_argument("--pruefen", action="store_true", help="nur lesen, kein fetch; lokaler origin/main-Stand")
    ende.add_argument("--verworfen", action="store_true",
                      help="ungelandete Arbeit auf origin sichern und raeumen; --hans-wort Pflicht")
    ruhen_parser = sub.add_parser(
        "ruhen", help="Ticket ruhen lassen (bleibt offen): Stand belegen, Marke laeuft ab, Orca-Ordner raeumen")
    ruhen_parser.add_argument("--ticket", type=int, required=True)
    ruhen_parser.add_argument("--rechner", help="Orca-Umgebung des Ordner-Rechners")
    ruhen_parser.add_argument("--hans-wort", dest="hans_wort", required=True,
                              help="Hans' Wortlaut (traegt das Raeumen der bekannten Wegwerf-Dateien)")
    sub.add_parser("lage", help="je offenem Ticket eine Zeile: Nummer, Orca-Sitzungszustand, Meldungs-Marke "
                                "(Exit 0 vollstaendig, 1 Abbruch, 3 unvollstaendig: Fremd-Host nicht erreichbar)")
    einhaengen_parser = sub.add_parser(
        "einhaengen", help="vorhandenen Kind-Ordner unter sein GitHub-Eltern-Ticket haengen")
    einhaengen_parser.add_argument("kind", help="positive Ticket-Nummer des Kindes")
    marken_parser = sub.add_parser("marken", help="laeuft gegen Ordner aller Rechner pruefen (ohne Sitzungen)")
    marken_parser.add_argument("--wirken", action="store_true", help="eindeutige Abweichungen korrigieren")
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
    neustart_parser.add_argument("--rechner", help="Neustart am gekoppelten Orca-Rechner (nur claude)")
    neustart_parser.add_argument("--pruefen", action="store_true",
                                 help="nur lesen: zeigt die Schritte 5a bis 5c, beendet und startet nichts")
    neustart_parser.add_argument("--selbst", action="store_true", help="eigene Nachfolge bei h7 semi/aus anmelden")
    neustart_parser.add_argument("--abbrechen", action="store_true", help="nur mit --selbst: Anmeldung zurueckziehen")
    neustart_parser.add_argument("--geprueft", action="store_true", help="unklaren Start nach Handpruefung quittieren")
    neustart_parser.add_argument("--trotzdem", action="store_true", help="Nachfolge ausdruecklich erneut starten")
    neustart_parser.add_argument("--selbst-lauf", help=argparse.SUPPRESS)
    neustart_parser.add_argument("--zeichen", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.befehl == "einhaengen":
        ausgabe_utf8()
        if re.fullmatch(r"[1-9][0-9]*", args.kind) is None:
            parser.error("einhaengen: Kind-Nummer muss eine positive Zahl sein")
        try:
            print(einhaengen(Naht() if naht is None else naht, args.kind))
            return 0
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            print("ABBRUCH: " + (str(exc.code) if isinstance(exc, SystemExit) else str(exc)), file=sys.stderr)
            return 1
    if args.befehl == "wegwerf":
        ausgabe_utf8()
        try:
            teil = wegwerf(Naht() if naht is None else naht, args.ausfuehren)
            if args.json:
                print(json.dumps(teil, ensure_ascii=True))
            else:
                print(f"O1: Kandidaten {teil['kandidaten']}, lose Eintraege {teil['zusatzzahl']}")
                for name in ("geraeumt", "uebersprungen", "melden", "warnungen"):
                    for e in teil[name]:
                        print(f"{name}: {e}")
                if teil["kommentar_entwurf"]:
                    print(teil["kommentar_entwurf"])
            return 0
        except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
            print("ABBRUCH: " + str(exc), file=sys.stderr)
            return 1
    if args.befehl == "marken":
        ausgabe_utf8()
        try:
            zeilen, warnungen = marken_abgleich(Naht() if naht is None else naht, args.wirken)
            print("\n".join(zeilen))
            for warnung in warnungen:
                print(warnung, file=sys.stderr)
            return EXIT_LAGE_UNVOLLSTAENDIG if warnungen else 0
        except OrcaAusfall as exc:
            print("Orca nicht erreichbar: " + str(exc), file=sys.stderr)
            return 1
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            print("ABBRUCH: " + str(exc), file=sys.stderr)
            return 1
    if args.befehl == "lage":
        # Wie `ticket_sitzung.py lage`: der Mini liest die Ausgabe als UTF-8 ("·"; ein Orca-Grund kann
        # Zeichen ausserhalb cp1252 tragen).
        ausgabe_utf8()
        try:
            zeilen, warnungen = lage(Naht() if naht is None else naht)
            if warnungen:
                zeilen = ([("UNVOLLSTAENDIG: mindestens ein Host nicht eingesehen (Exit "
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
        if args.rechner is not None and not args.rechner.strip():
            parser.error("--rechner braucht eine nicht-leere Orca-Umgebung")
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
            nachfolge_grund(args, exc)
            return 1
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            print("ABBRUCH: " + (str(exc.code) if isinstance(exc, SystemExit) else str(exc)), file=sys.stderr)
            nachfolge_grund(args, exc)
            return 1
    if args.befehl == "auf":
        # Befund 8: auch `auf` schreibt "Ähnliche", "·" und "…" - bei umgeleiteter Ausgabe sonst cp1252.
        ausgabe_utf8()
        if args.starter_ticket is not None:
            if args.starter is None or not args.ohne_start:
                argumentfehler(parser, "--starter-ticket nur zusammen mit --starter und --ohne-start")
            if re.fullmatch(r"[1-9][0-9]*", args.starter_ticket) is None:
                argumentfehler(parser, "--starter-ticket braucht eine positive Ticket-Nummer")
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
            parser.error("--rechner braucht eine Ticket-Nummer und startet eine Claude-Sitzung ohne --model")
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
            text = starten(Naht() if naht is None else naht, args)
            if text:
                print(text)
            return 0
        except (Abbruch, OSError, ValueError, KeyError, TypeError, SystemExit) as exc:
            print("ABBRUCH: " + (str(exc.code) if isinstance(exc, SystemExit) else str(exc)), file=sys.stderr)
            return 1
    if args.befehl == "ruhen":
        if args.rechner is not None and not args.rechner.strip():
            parser.error("--rechner braucht eine nicht-leere Orca-Umgebung")
        if args.ticket <= 0:
            parser.error("--ticket muss positiv sein")
        if not args.hans_wort.strip():
            parser.error("Hans' Wort darf nicht leer sein")
        ausgabe_utf8()
        try:
            print(ruhen(Naht() if naht is None else naht, args))
            return 0
        except (Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
            print("ABBRUCH: " + str(exc), file=sys.stderr)
            return 1
    handgriff_entscheid = None
    if (args.handgriffe is not None or args.handgriff or args.handgriffe_grund
            or args.protokolle is not None or args.protokoll):
        if (args.ticket is None or args.alle_pruefen or args.sammel_wort is not None
                or args.tickets is not None or args.pruefen):
            parser.error("Handgriff-/Protokoll-Schalter nur mit --ticket, nicht mit Sammel-/Pruef-Weg")
    if args.ticket is not None and (args.handgriffe is not None or args.handgriff or args.handgriffe_grund
                                    or args.protokolle is not None or args.protokoll):
        import halte_tafel
        try:
            handgriff_entscheid = halte_tafel.entscheid_lesen(
                args.handgriffe, [*args.handgriff, *args.protokoll], args.handgriffe_grund,
                protokolle=args.protokolle, standard=True)
        except ValueError as exc:
            parser.error(str(exc))
    if args.verworfen:
        if args.ticket is None or not args.hans_wort or not args.hans_wort.strip():
            parser.error("--verworfen: --ticket und --hans-wort Pflicht")
        if (args.alle_pruefen or args.sammel_wort is not None or args.tickets is not None
                or args.pruefen):
            parser.error("--verworfen nicht mit --alle-pruefen, --sammel-wort, --tickets oder --pruefen")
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
        rolle = n.rolle(Path.cwd())
        if rolle not in ROLLEN_DELEGATOR:
            hinweis = n.rolle_veraltet(Path.cwd())
            raise Abbruch("nur Manager oder Planer" + ("\n" + hinweis if hinweis else ""))
        def abschluss_ausgeben():
            if rolle != "planer" or args.pruefen or args.alle_pruefen:
                return
            try:
                text = abschluss_hinweis(n, args.ticket)
                if text is not None:
                    print(text)
            except Abbruch as exc:
                print(f"WARNUNG: Abschluss-Hinweis nicht möglich: {exc}", file=sys.stderr)

        if args.rechner is not None:
            print(fern_beenden(n, args, handgriffe=handgriff_entscheid))
            abschluss_ausgeben()
            return 0
        wort = args.sammel_wort if args.alle_pruefen else args.hans_wort
        lesend = args.pruefen or (args.alle_pruefen and not wort)
        if args.ticket is not None and not args.alle_pruefen:
            # Sammel-Nachbesserung 2 (gc-s1-v0-2): ein Einzel-Ticket liest den Klon fail-closed (`nr`, `lesend`), nie als
            # Sammellauf; sonst gilt ein ks-bau-Ticket bei unlesbarem Klon faelschlich als ordnerlos.
            n = ende_naht(n, str(args.ticket), lesend=lesend)
            ziele = worktrees(n, lesend=lesend, nr=str(args.ticket))
        else:
            ziele = worktrees(n, sammel=True)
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
                if args.verworfen:
                    print(nachzug_ohne_worktree(n, str(args.ticket), wort, lesend, verworfen=True,
                                                  handgriffe=handgriff_entscheid))
                else:
                    print(nachzug_ohne_worktree(n, str(args.ticket), wort, lesend, handgriffe=handgriff_entscheid))
                abschluss_ausgeben()
                return 0
            if len(ziele) != 1:
                raise Abbruch(f"Ticket #{args.ticket}: {len(ziele)} passende Worktrees; Ziel nicht eindeutig")
            if not os.path.lexists(ziele[0].pfad) and not (args.verworfen and ziele[0].repo is not None):
                ordnerlos_pruefen(n, str(args.ticket), "ende")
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
            if args.verworfen:
                print(verwerfen(n, ziel, wort, repo_wurzeln, handgriffe=handgriff_entscheid))
                abschluss_ausgeben()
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
            praxis_text = (praxis_vorschau(n, ziel.nr, b.zustand,
                                           code=praxis_code_seite(n, b))
                           if lesend and b.zustand in ("OPEN", "CLOSED") else "")
            if (args.alle_pruefen and lesend and not (b.zustand == "CLOSED" and praxis_text
                                                       and not praxis_text.startswith(_PRAXIS_FETCH_VORSCHAU))
                    and b.urteil in ("raeumbar", REST_URTEIL, VERKNUEPFUNG_URTEIL)):
                raeumbare.append(ziel.nr)
            if args.alle_pruefen and b.urteil == "raeumbar-offen":
                raeumbar_offen.append(ziel.nr)
            if args.alle_pruefen and not lesend and b.zustand == "OPEN":
                print(offen_uebersprungen(ziel.nr))
                continue
            # A2 (GL-39): das Rest-Urteil gehoert zu den Urteilen, die der Wirklauf weiterfuehrt.
            if lesend or b.urteil not in ("raeumbar", UNBEKANNT_BLEIBT, REST_URTEIL, VERKNUEPFUNG_URTEIL):
                if praxis_text:
                    print(praxis_text)
                print(f"{ziel.pfad}: {urteil_text(b)} · Ticket {b.zustand} · {len(b.ignoriert)} ignorierte Dateien"
                      + (" · Arbeit in main, Ticket offen" if b.urteil == "raeumbar-offen" else "")
                      + (f"\n{b.unsauber.rstrip()}" if b.unsauber else "")
                      + (f"\n{liste(b)}" if b.ignoriert else ""))
                if b.urteil == "ungelandet":
                    print(f"Verwerfen auf Hans' Wort: ende --ticket {ziel.nr} --verworfen --hans-wort ...")
                if not args.alle_pruefen and not lesend:
                    return 1
                continue
            if args.alle_pruefen:
                # Nach Sammel-Vorschau alles frisch pruefen (fetch + Status), kein alter Befund als Go.
                b = pruefen(n, ziel, wort, lesend=False, sammel=True, repo_wurzeln=repo_wurzeln)
                if b.zustand == "OPEN":
                    print(offen_uebersprungen(ziel.nr))
                    continue
                if b.urteil not in ("raeumbar", UNBEKANNT_BLEIBT, REST_URTEIL, VERKNUEPFUNG_URTEIL):
                    print(f"{ziel.pfad}: {b.urteil}; bleibt stehen")
                    continue
            try:
                print(beenden(n, b, wort, sammel=args.alle_pruefen, handgriffe=handgriff_entscheid))
                abschluss_ausgeben()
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
