#!/usr/bin/env python3
"""SYS-NACHZUG-02 - Nachzug von main fuer Manager und Planer.

Aufrufe (Details: docs/tech/SCRIPTS.md):
  nachzug.py           meldet nur Rueckstand (UserPromptSubmit), zieht nie;
                       Hook-Eingabe von stdin, Ausgabe hookSpecificOutput.additionalContext
  nachzug.py --stop    Weg des Stop-Hooks: aktualisiert nur ruhig/helfer, zieht nie, gibt nichts aus
  nachzug.py --zug     Handbefehl (Pi): zieht ohne Helfer-Pruefung, nur ohne eigene Commits und ohne offene
                       Aenderung (= geaenderte versionierte Dateien; unversionierte sperren nicht); wer ihn ruft, verantwortet die Helfer-Frage
  nachzug.py --abruf   nur `git fetch origin main` (Hintergrund-Eintrag, async)
  nachzug.py --start   startup/resume/fork -> ruhig; clear -> zug (helfer bleibt); stumm
  nachzug.py --werkzeug jede Aktivitaet, auch von Helfern, erneuert zug samt Uhr; helfer bleibt
  nachzug.py --bericht Stop-Hook fuer Ticket-Sitzungen (SYS-RUHE-01 E4): Bericht muss mit einer Marke beginnen;
                       FERTIG/BLOCKER/ENTSCHEIDUNG gehen an den Planer; ohne Zuordnung bleibt der Starter-/Eltern-Weg.
                       Helfer- und Probelaeufe bleiben still (#5594, `_helferlauf`)
  nachzug.py --herkunft nur lesend: wertet die Messzeilen `ereignis=herkunft` aus (#5594 L1a)
Funktion fuer den Melder: pruefe(cwd, session_id, erinnern=False) -> Text oder None.

Wer: nur Ordner, deren Auftrag.md unter `## Rolle` Manager oder Planer traegt. Es schweigt ohne diese Rolle, bei
KS_SELBSTLAUF_STILL=1 und bei agent_id (ausser --werkzeug). Die Rolle liest nur Auftrag.md (eigene Leseroutine, kein Import von ticket_sitzung); eine
Ticket-Sitzung zahlt damit kein Git.

Nur Antigravity (ohne hook_event_name) holt bei ruhiger Eingabe und fehlender oder > 30 min alter
Abruf-Marke synchron (15 s). Claude/Codex holen getrennt mit --abruf. Kein Haken checkt Dateien aus.
--zug holt immer zuerst ab; nach Fetch-Fehlern gilt der bekannte Verweis origin/main, mit Hinweis.
Zustaende je Sitzung: ruhig, helfer (altert nie), zug mit Uhr; sie steuern nur die Erinnerung.
Handlungszeile bei neuem Stand und einmal je ruhigem Zug, solange main voraus ist. Messspur: nachzug_messung.jsonl
im Merk-Ordner (SessionStart-Quelle, Stop-Helferzahl). Jeder Fehler: Exit 0.

Grenzen (Plan B8): --abruf 30 s (ABRUF_SEKUNDEN); Dateiliste 10 Namen (DATEIEN_MAX). Der Eingabe-Hook laeuft mit dem
Grundwert 30 s der App (kein eigenes timeout-Feld), der Stop-Hook ohne eigenen Wert; Start/Werkzeug je 10 s.
Restrisiken R1-R4 (Supervisor, clear, stille/losgeloeste Befehle) und Quellen: Bauplan 2406 B8/B11.
"""
import datetime
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import math
from collections import Counter
from time import monotonic as _uhr_monotonic
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oc_sitzung_art  # SYS-FIXDIENST-01: eine Quelle der Maschinen-Rollen
import ruhe  # noqa: E402  (SYS-RUHE-01: Marken-Leser)
from sitzung_rolle import (ROLLE_PLANER, ROLLEN_DELEGATOR, rolle_aus_auftragstext,
                          rolle_veraltet_aus_auftragstext, veraltet_zeile)  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
try:
    import git_lesen
    _GIT_LESEN_FEHLER = None
except ImportError as exc:
    git_lesen = None
    _GIT_LESEN_FEHLER = str(exc)


STILL_ENV = "KS_SELBSTLAUF_STILL"
MERK_ORDNER_ENV = "KS_NACHZUG_MERK_ORDNER"
# Test-Naht fuer den Orca-Aufruf (Bauart wie `KS_GH_BIN`): ein Programmpfad ODER eine JSON-Liste.
ORCA_BIN_ENV = "KS_ORCA_BIN"
MERK_ORDNER_NAME = "ks_nachzug_merk"
ORIGIN_REF = "refs/remotes/origin/main"

# Wert: 30 s · Quelle: Plan B8 (viermal der Hoechstwert 7,1 s aus I13) · Konsequenz: ein haengendes `git fetch`
# wird beendet (auf Async-Hooks setzt die App keine Grenze); der Abruf endet stumm, es gilt der letzte Stand.
ABRUF_SEKUNDEN = 30
# Wert: 10 Namen, dann "+n weitere" · Quelle: Plan B8 (Eigenwert; I14: 14 Dateien im Grossfall) · Konsequenz:
# der Rest bleibt als Zahl sichtbar, die Zeile bleibt eine Zeile.
DATEIEN_MAX = 10

# Wert 15 s; Quelle: Plan 2406 B8, 2 x gemessene 7,1 s (891 I13), halbe Hook-Grenze 30 s.
# Konsequenz: haengender Fetch endet, danach gilt der bekannte origin/main-Stand.
ABRUF_SYNC_SEKUNDEN = 15
# Wert 1800 s; Quelle: Plan 2406 B8, Eigenwert BAUCH. Konsequenz: synchron nur nach > 30 min Pause;
# darunter gilt der letzte Abruf, darueber normalerweise 1,5-3 s Wartezeit (I12).
ABRUF_ALTER_SEKUNDEN = 1800
# Wert .abruf.ok; Quelle: Plan B5 E3/I11. Konsequenz: eigene mtime je Auftrag-Ordner statt FETCH_HEAD.
ABRUF_MARKE_ENDUNG = ".abruf.ok"
# Wert 3600 s; Quelle: Plan B8/I18, Eigenwert; 11/1145 Starts mit deklarierter Grenze 60 min (keine Laufzeit).
# Konsequenz: alter zug gilt als ruhig; ein > 60 min stiller Befehl kann ueberzogen werden (R3/R4).
AKTIV_ALTER_SEKUNDEN = 3600
# Wert 60 s; Quelle: Plan B8, Eigenwert zur Schreib-Entlastung. Konsequenz: Uhr bis 60 s (1,7 % von N) nach.
AKTIV_SCHREIB_ABSTAND = 60
# Wert Dateiname; Quelle: Plan B9/B11 Messspur. Konsequenz: je Start/alter Entscheidung/Stop eine JSON-Zeile,
# ohne Rotation oder stille Kappung, keine Prompt- oder Aufgaben-Inhalte; Zuordnung ueber Sitzung und Ordner.
MESS_LOG = "nachzug_messung.jsonl"

PFADE = ("AGENTS.md", "regeln/", "scripts/", ".claude/", ".pi/", ".opencode/", ".codex/")

# E7.10c: nur diese Marken gehen als Meldung an den Mini; ZWISCHENSTAND bleibt im Chat (Plan, Weg 2).
MELDE_MARKEN = ("FERTIG", "BLOCKER", "ENTSCHEIDUNG")
# Die Mini-Kennung schreibt `scripts/orca_ticket.py auf` als genau eine Zeile in die Auftrag.md (E7.10d).
STARTER_PRAEFIX = "Starter: orca_session_id:"
MELDUNG_KEINE_ANTWORT = " — Meldung, keine Antwort nötig"   # M14: jede Antwort weckt die sendende Sitzung
# Merker-Stand nach gescheitertem Versand MIT geschriebenem Kommentar; dahinter steht der Grund.
MELDUNG_SPERRE = "kommentiert: "
# Wert 400 Zeichen; Quelle: Plan E7.10c und `.opencode/agent/ks-ticket.md` (die App schickte dem Mini die
# ersten 400 Zeichen des Berichts). Konsequenz: der Betreff traegt Marke und Ticket, der Koerper die ersten
# 400 Zeichen des Berichts; mehr Text bleibt am Ticket statt in der Nachricht.
MELDUNG_ZEICHEN = 400
# Wert 100 Zeichen; Quelle: scripts/herzschlag.py VORSCHAU_ZEICHEN = 100 (die Herzschlag-Vorschau zeigt
# ohnehin nur die ersten 100 Zeichen der Kopfzeile). Konsequenz: laengerer Kurztext wird in der
# Uebergabe-Kopfzeile sichtbar mit „…“ gekuerzt (nie still, Kern „keine stillen Limits“); der volle Bericht
# steht im Kommentar-Rumpf.
UEBERGABE_KOPF_ZEICHEN = 100
# Wert 3 s; Quelle: der --bericht-Hook hat 10 s (`.claude/settings.json`), M14 antwortete in < 20 s.
# Konsequenz: haengt `orca`, endet der Versand mit gemeldetem Grund, und der Hook bleibt in seiner Grenze.
ORCA_SEKUNDEN = 3
ORCA_UNGEWISS = "orca ohne Antwort nach %d s" % ORCA_SEKUNDEN
KOMMENTAR_UNGEWISS = "Kommentar-Zustellung ungewiss (Zeit)"
# E7.12g/F29: 3 s Versand plus Merker-I/O; 0,63 + 4 + 3 < 10 s Hook-Fenster.
# Nicht erhalten: Messpunkt ausgelassen, laut, kein Versand. _Schloss taktet nur ausserhalb von Windows mit 0,05 s; Windows wartet in der OS-Schlange.
SPERRE_SEKUNDEN = 4
KONTEXT_WIEDERHOLUNG = "(Wiederholung, Zustellung des ersten Versuchs ungewiss) "
# Wert 3 s je gh-Aufruf; Quelle: bisheriger GH-Wert (Repo-Namen, Kommentar).
# Konsequenz: Obergrenze je Aufruf; die gemeinsame 9-s-Hook-Frist kappt zusaetzlich samt Folgeanteil.
GH_SEKUNDEN = 3

ZEILE_EIGENE_COMMITS = ("%d Commits hinter main, zieh nach, sobald kein Helfer läuft: `git merge origin/main`; "
                        "bei einem Konflikt melde ihn.")
ZEILE_OFFEN = ("%d Commits hinter main: erst committen, dann nachziehen mit `git merge origin/main`; "
               "bei einem Konflikt melde ihn.")
ZEILE_FREI = ("%d Commits hinter main, Ordner sauber und ohne eigene Commits: zieh nach, sobald kein Helfer läuft, "
              "allein ohne gleichzeitige andere Werkzeug-Aufrufe: `python scripts/nachzug.py --zug` "
              "(Arbeitsverzeichnis: Ordner der Sitzung); bei einem Konflikt melde ihn.")
ZEILE_NACHGEZOGEN = "Ordner nachgezogen"
SATZ_DATEIEN = "Diese Sitzung kennt sie noch nicht; bei Regeln und Kern die Datei lesen."


class _GitFehler(Exception):
    """Ein lesender Git-Aufruf scheiterte: nichts melden und nichts merken, der naechste Aufruf versucht neu."""


# --- Git an der Systemgrenze -------------------------------------------------------------------------------

def _git(wo, *args, timeout=None):
    """Git-Ausgabe oder None bei jedem Fehler (nie ein Wurf)."""
    if git_lesen is None:
        print("nachzug: git_lesen nicht ladbar (%s), kein Git-Aufruf" % _GIT_LESEN_FEHLER,
              file=sys.stderr)
        return None
    try:
        p = subprocess.run(["git", *args], cwd=str(wo), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=git_lesen.lese_umgebung(), **verborgen_kwargs())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return p.stdout if p.returncode == 0 else None


# --- Wer ---------------------------------------------------------------------------------------------------

def _auftrag_ordner(cwd):
    """Ordner mit Auftrag.md: vom cwd nach oben, hoechstens bis zur ersten Git-Wurzel. None wenn keiner."""
    try:
        ordner = Path(cwd).resolve()
    except (OSError, ValueError):
        return None
    for kandidat in (ordner, *ordner.parents):
        if (kandidat / "Auftrag.md").is_file():
            return kandidat
        if (kandidat / ".git").exists():
            return None
    return None


def _rolle(cwd):
    """'manager'|'planer'|'ticket'|None aus dem Abschnitt `## Rolle` der Auftrag.md.
    Bewusst ohne `import ticket_sitzung`:
    dessen Import ruft Git auf (wurzeln), eine Ticket-Sitzung zahlt aber kein Git (Plan B7 E8)."""
    ordner = _auftrag_ordner(cwd)
    if ordner is None:
        return None
    try:
        text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return rolle_aus_auftragstext(text)


def _veraltet(cwd):
    """Meldezeile fuer eine alte Auftrag.md, nie ein Rollenwert."""
    ordner = _auftrag_ordner(cwd)
    if ordner is None:
        return None
    datei = ordner / "Auftrag.md"
    try:
        alt = rolle_veraltet_aus_auftragstext(datei.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    return veraltet_zeile(*alt, datei) if alt else None


def _aktiv(cwd):
    if os.environ.get(STILL_ENV) == "1":
        return False
    return _rolle(cwd) in ROLLEN_DELEGATOR


# --- Merk-Datei (Muster scripts/hooks/selbstlauf_melder.py: Hash im Dateinamen, Merken nur bei Erfolg) -------

def merk_ordner():
    umgelenkt = (os.environ.get(MERK_ORDNER_ENV) or "").strip()
    return umgelenkt or os.path.join(tempfile.gettempdir(), MERK_ORDNER_NAME)


def _merk_pfad(verzeichnis, session_id):
    digest = hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:16]
    return os.path.join(verzeichnis, digest + ".json")


def _merk_lesen(pfad):
    try:
        with open(pfad, encoding="utf-8") as fh:
            daten = json.load(fh)
    except (OSError, ValueError):
        return None
    stand = daten.get("stand") if isinstance(daten, dict) else None
    return stand if isinstance(stand, str) and stand else None


def _merk_schreiben(verzeichnis, pfad, stand):
    """Atomar (Tempname + os.replace); True nur bei vollem Erfolg."""
    tmp = pfad + ".tmp"
    try:
        os.makedirs(verzeichnis, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"stand": stand}, ensure_ascii=True))
        os.replace(tmp, pfad)
        return True
    except OSError:
        return False


# --- Zug-Zustand und Abruf-Marke (Plan 2406 E1/E3/E8/E9) ---------------------------------------------------

def _ruhe_pfad(verzeichnis, session_id):
    return _merk_pfad(verzeichnis, session_id)[:-len(".json")] + ".ruhe.json"


def _ruhe_lesen(session_id):
    """Dateigrenze: unlesbarer Zustand oder ungueltige Uhr erlaubt keinen Zug."""
    try:
        with open(_ruhe_pfad(merk_ordner(), session_id), encoding="utf-8") as fh:
            daten = json.load(fh)
        zustand = daten["zustand"]
        zeit = daten["zeit"]
        if zustand not in ("ruhig", "helfer", "zug"):
            return None, None
        if isinstance(zeit, bool) or not isinstance(zeit, (int, float)) or not math.isfinite(zeit) or zeit <= 0:
            return None, None
        return zustand, zeit
    except (OSError, ValueError, KeyError, TypeError):
        return None, None


def _ruhe_schreiben(session_id, zustand):
    """Atomarer Ersatz; eigener Tempname je parallelem Werkzeug-Hook, True nur bei Erfolg."""
    tmp = None
    try:
        verzeichnis = merk_ordner()
        os.makedirs(verzeichnis, exist_ok=True)
        pfad = _ruhe_pfad(verzeichnis, session_id)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=verzeichnis, delete=False) as fh:
            tmp = fh.name
            json.dump({"zustand": zustand, "zeit": time.time()}, fh)
        os.replace(tmp, pfad)
        return True
    except OSError:
        return False
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass  # nur eigene, nie versionierte Tempdatei; nach replace existiert sie nicht mehr


def _war_ruhig(zustand, zeit):
    return zustand == "ruhig" or (zustand == "zug" and zeit is not None
                                  and time.time() - zeit > AKTIV_ALTER_SEKUNDEN)


def _zug_beginnt(session_id, zustand, zeit):
    if zustand == "helfer":
        return True
    if zustand == "zug" and zeit is not None and abs(time.time() - zeit) < AKTIV_SCHREIB_ABSTAND:
        return True
    return _ruhe_schreiben(session_id, "zug")


def _messung(cwd, session_id, ereignis, **werte):
    """Dateigrenze, nur Messdaten: Log-Ausfall darf den Hook nicht stoeren (Total-Guard ohne Fehler-Log)."""
    try:
        os.makedirs(merk_ordner(), exist_ok=True)
        daten = dict(zeit=time.time(), cwd=str(_auftrag_ordner(cwd)), session_id=session_id,
                     ereignis=ereignis, **werte)
        with open(os.path.join(merk_ordner(), MESS_LOG), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(daten, ensure_ascii=True) + "\n")
    except (OSError, ValueError, TypeError):
        pass


def _abruf_pfad(cwd):
    ordner = _auftrag_ordner(cwd)
    if ordner is None:
        return None
    # Wert 16 Hexzeichen; Quelle: bestehendes _merk_pfad/Plan E3. Konsequenz: gleicher kompakter Hash-Namensraum.
    digest = hashlib.sha256(str(ordner).encode("utf-8")).hexdigest()[:16]
    return os.path.join(merk_ordner(), digest + ABRUF_MARKE_ENDUNG)


def _zug_marke_pfad(cwd):
    pfad = _abruf_pfad(cwd)
    return None if pfad is None else pfad[:-len(ABRUF_MARKE_ENDUNG)] + ".zug.json"


def _zug_marke_schreiben(cwd, stand):
    """`--zug` hat keine session_id: der Ordner merkt den Stand, den der eigene Zug erreicht hat."""
    pfad = _zug_marke_pfad(cwd)
    if pfad is not None:
        _merk_schreiben(os.path.dirname(pfad), pfad, stand)


def _eigener_zug(cwd, ziel):
    """True, wenn der Ordner-HEAD durch den eigenen `--zug` auf `ziel` stand (kein fremder Zug)."""
    pfad = _zug_marke_pfad(cwd)
    return pfad is not None and _merk_lesen(pfad) == ziel


def _abruf_alter(cwd):
    try:
        return max(0.0, time.time() - os.path.getmtime(_abruf_pfad(cwd)))
    except (OSError, TypeError):
        return None


def _abruf_holen(cwd, sekunden):
    """Fetch-Systemgrenze: kein Wurf; Rueckgabewert entscheidet nicht ueber Zug (Ref-Lock-Race, I13)."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        p = subprocess.run(["git", "fetch", "--quiet", "origin", "main"], cwd=cwd, env=env,
                           capture_output=True, timeout=sekunden, **verborgen_kwargs())
        if p.returncode != 0:
            return False
        os.makedirs(merk_ordner(), exist_ok=True)
        with open(_abruf_pfad(cwd), "w", encoding="utf-8") as fh:
            fh.write("ok")
        return True
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return False


# --- Lage ------------------------------------------------------------------------------------------------

def _stand(cwd):
    """(HEAD, origin/main) als Hashes oder None. Ein einziger Git-Aufruf (der Normalfall ohne Neuigkeit)."""
    aus = _git(cwd, "rev-parse", "HEAD", ORIGIN_REF)
    teile = (aus or "").split()
    return (teile[0], teile[1]) if len(teile) == 2 else None


def _vor_hinter(cwd):
    """(vor, hinter): eigene Commits vor main, Commits hinter main. None bei Fehler."""
    aus = _git(cwd, "rev-list", "--left-right", "--count", "HEAD..." + ORIGIN_REF)
    teile = (aus or "").split()
    try:
        return int(teile[0]), int(teile[1])
    except (IndexError, ValueError):
        return None


def _offen(cwd):
    """True bei geaenderten versionierten Dateien (unversionierte zaehlen nicht; kollidiert eine unversionierte,
    nicht ignorierte Datei mit einer eingehenden, bricht `git merge --ff-only` ab und laesst alles unveraendert;
    git-ignorierte Dateien am selben Pfad ueberschreibt Git ohne Abbruch, wie schon vor W2); None bei Fehler."""
    aus = _git(cwd, "status", "--porcelain", "--untracked-files=no")
    return None if aus is None else bool(aus.strip())


def _dateien(cwd, bereich):
    """Geaenderte Pfade unter PFADE im Bereich (`a..b` oder `a...b`); wirft _GitFehler, wenn git scheitert."""
    aus = _git(cwd, "diff", "--name-only", bereich)
    if aus is None:
        raise _GitFehler(bereich)
    namen = [z.strip() for z in aus.splitlines() if z.strip()]
    return [n for n in namen if n == "AGENTS.md" or n.startswith(PFADE[1:])]


def _dateizeile(namen):
    if not namen:
        return ""
    sichtbar = namen[:DATEIEN_MAX]
    rest = len(namen) - len(sichtbar)
    liste = ", ".join(sichtbar) + (" +%d weitere" % rest if rest > 0 else "")
    return " Geänderte Dateien: %s. %s" % (liste, SATZ_DATEIEN)


# --- Lesen und melden --------------------------------------------------------------------------------------

def _ziehe(cwd):
    """`git merge --ff-only origin/main` nach den Bedingungen ohne Helfer-Pruefung (die prueft der Aufrufer).
    Rueckgabe: ('nachgezogen'|'nichts'|'eigene Commits'|'offene Aenderung'|'gescheitert')."""
    stand = _stand(cwd)
    if stand is None or stand[0] == stand[1]:
        return "nichts"
    zahlen = _vor_hinter(cwd)
    if zahlen is None or zahlen[1] == 0:
        return "nichts"
    if zahlen[0] > 0:
        return "eigene Commits"
    offen = _offen(cwd)
    if offen is None:
        return "gescheitert"
    if offen:
        return "offene Änderung"
    return "nachgezogen" if _git(cwd, "merge", "--ff-only", "origin/main") is not None else "gescheitert"


def pruefe(cwd, session_id, erinnern=False):
    """Text der Zeile (mit geaenderten Dateien) oder None. Zieht nie. Meldet bei neuem origin/main
    oder einmal je ruhigem Zug (erinnern=True), nur wenn Merken gelang."""
    try:
        if not isinstance(session_id, str) or not session_id or not _aktiv(cwd):
            return None
        stand = _stand(cwd)
        if stand is None:
            return None
        ziel = stand[1]
        verzeichnis = merk_ordner()
        pfad = _merk_pfad(verzeichnis, session_id)
        gemerkt = _merk_lesen(pfad)
        if gemerkt == ziel and not erinnern:
            return None                                 # gleicher Stand: keine Ausgabe
        else:
            text = _text_bei_neuem_stand(cwd, ziel, gemerkt, wiederholung=(gemerkt == ziel))
        if not _merk_schreiben(verzeichnis, pfad, ziel):
            return None                                 # ohne Merken kaeme die Zeile bei jeder Nachricht
        return text
    except Exception:                                   # Systemgrenze: nie stoeren
        return None


def _text_bei_neuem_stand(cwd, ziel, gemerkt, wiederholung=False):
    """Zeile fuer den neuen Stand oder None (sachlich nichts zu melden, z. B. erster Blick der Sitzung). Wirft
    _GitFehler bei Git-Fehler - dann merkt pruefe() nicht."""
    zahlen = _vor_hinter(cwd)
    if zahlen is None:
        raise _GitFehler("rev-list")
    vor, hinter = zahlen
    if gemerkt is not None and _git(cwd, "cat-file", "-e", gemerkt + "^{commit}") is None:
        gemerkt = None
    if hinter == 0:
        if gemerkt is None or wiederholung or _eigener_zug(cwd, ziel):
            return None                                 # erster Blick / eigener --zug (Ordner-Marke): Ausgangsstand merken, nichts zu melden
        namen = _dateien(cwd, gemerkt + ".." + ziel)
        return (ZEILE_NACHGEZOGEN + _dateizeile(namen)) if namen else None
    offen = _offen(cwd)
    if offen is None:
        raise _GitFehler("status")
    if offen:
        zeile = ZEILE_OFFEN % hinter
    elif vor > 0:
        zeile = ZEILE_EIGENE_COMMITS % hinter
    else:
        zeile = ZEILE_FREI % hinter
    namen = _dateien(cwd, (gemerkt + ".." + ziel) if gemerkt and not wiederholung else ("HEAD..." + ORIGIN_REF))
    return zeile + _dateizeile(namen)


# --- Aufrufe ---------------------------------------------------------------------------------------------

def _eingabe_lesen(*, streng=False):
    """Hook-Eingabe als dict; --bericht meldet kaputtes JSON/Nicht-Objekt statt stiller Leere."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return {}
        roh = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        daten = json.loads(roh) if streng or roh.strip() else {}
    except (OSError, ValueError):
        if streng:
            raise
        return {}
    if streng and not isinstance(daten, dict):
        raise ValueError("Eingabe ist kein JSON-Objekt")
    return daten if isinstance(daten, dict) else {}


def _ausgabe_hook(text, ereignis="UserPromptSubmit"):
    zeile = json.dumps({"hookSpecificOutput": {"hookEventName": ereignis, "additionalContext": text}},
                       ensure_ascii=True, separators=(",", ":"))
    sys.stdout.write(zeile + "\n")


def _cwd(daten):
    cwd = daten.get("cwd")
    return cwd if isinstance(cwd, str) and cwd else os.getcwd()


# --- Angebote beim Orca-Post (SYS-ANGEBOT-01 E3) ---------------------------------------------------------

ANGEBOTE_LOG = "angebote_lauf.log"            # Start, Schritte und Ende je Lauf unter _runtime/


# E7.10c / DK 1.7: Orca stellt eine Nachricht als eigene Nutzer-Nachricht zu, mit diesem Kopf zuerst
# (gemessen M14: Befund `e7_10_messung_weck`, openhands_leistungstest). Er ist der Anlass fuer
# `angebote_zeile`. Der frueher dafuer gelesene Claude-Desktop-Weckruf ist mit E7.11d (#2678) abgehaengt
# (`nachzug_weckruf_auszug.py` im Archiv): in Orca kommt er nicht an.
ORCA_KOPF = "\u2500\u2500\u2500\u2500 From: ORCA_SESSION_ID:"


def ist_orca_post(prompt):
    """True, wenn der eingehende Zug mit der Orca-Nachrichten-Kopfzeile beginnt. Nur der Kopf und nur am
    Anfang zaehlt: eine gewoehnliche Eingabe, die den Text irgendwo nennt (auch eingerueckt), loest nichts aus
    (M8(b)). Ein BOM davor bleibt erlaubt."""
    return isinstance(prompt, str) and prompt.lstrip("\ufeff").startswith(ORCA_KOPF)


def _runtime_ordner():
    umgelenkt = (os.environ.get("KS_ANGEBOTE_MERK_ORDNER") or "").strip()
    if umgelenkt:
        return Path(umgelenkt)
    # Erst zur Aufrufzeit geladen: dieser Hook darf selbst kein `git` starten
    # (`tests/test_nachzug.py::test_ticket_sitzung_zahlt_kein_git_ueber_den_anlasser`),
    # und `wurzeln` bestimmt seinen Ort beim Import per `git`.
    import wurzeln  # noqa: PLC0415
    return wurzeln.runtime_pfad(Path(__file__).resolve().parent.parent)


def _angebote_log(nr, ergebnis):
    """Eine Zeile (Zeitstempel, Ticket, Ergebnis). Kann sie nicht geschrieben werden, steht das im Kontext."""
    zeit = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        ordner = _runtime_ordner()
        ordner.mkdir(parents=True, exist_ok=True)
        with open(ordner / ANGEBOTE_LOG, "a", encoding="utf-8") as fh:
            fh.write("%s · Ticket #%s · %s\n" % (zeit, nr, ergebnis))
    except OSError as exc:
        return "Angebote: Lauf-Log nicht geschrieben (%s)" % exc
    return None


def _abbruch_meldung(nr):
    """Abbruch-Zeile bei letztem `Start` oder `Schritt:` zu Ticket <nr>, mit zugehoeriger Startzeit
    und letztem Schritt samt Zeit. Sonst None. Lesefehler: laute Zeile, nie still."""
    try:
        pfad = _runtime_ordner() / ANGEBOTE_LOG
        if not pfad.exists():
            return None
        letzte = start = None
        for z in pfad.read_text(encoding="utf-8").splitlines():
            teile = z.split(" · ")
            if len(teile) == 3 and teile[1] == "Ticket #%s" % nr:
                letzte = teile
                if teile[2] == "Start":
                    start = teile[0]
                elif not teile[2].startswith("Schritt: "):
                    start = None
    except (OSError, UnicodeError) as exc:
        return "Angebote: Lauf-Log nicht lesbar (%s)" % exc
    if letzte and letzte[2] == "Start":
        return "Angebote: letzter Angebots-Lauf abgebrochen (Start %s, kein Ende)" % letzte[0]
    if letzte and letzte[2].startswith("Schritt: "):
        return (f"Angebote: letzter Angebots-Lauf abgebrochen (Start {start or 'unbekannt'}, "
                f"letzter Schritt {letzte[2][len('Schritt: '):]} um {letzte[0]}, kein Ende)")
    return None


def angebote_zeile(cwd, nachmerken=None, *, abschluss=None):
    """Kontext-Text fuer den Mini beim Orca-Post: faellige Angebote (`lage <nr> --angebote`, im selben Prozess), eine
    Fehlerzeile oder None (nichts faellig). Jeder Fehler wird laut als Zeile gemeldet, nie verschluckt.
    `nachmerken` (Liste): `lage` legt dort den Merk-Aufruf ab; der Hook fuehrt ihn erst nach der echten Ausgabe aus.
    `abschluss` (Liste oder None): mit Liste wird (spur, ende) angehaengt und KEIN Ende geschrieben.
    Der Aufrufer ruft spur(schritt) vor Ausgabe/Merken und ende() erst nach deren Erfolg auf; beide liefern
    ggf. eine laut zu meldende Log-Fehlerzeile. Ohne Liste schreibt diese Funktion selbst das Ende (Default).
    Spur (SYS-ANGEBOT-SPUR-01): Start, Zwischen-Zeilen vor den Schritten und End-Zeile. Endete der vorige Lauf
    auf Start oder einem Schritt, wird der Abbruch gemeldet. Spur-Schreibfehler werden einmal je Lauf gemeldet."""
    nr = "?"
    abbruch = start_fehler = None
    spur_fehler = None

    def spur(schritt):
        nonlocal spur_fehler
        try:
            fehler = _angebote_log(nr, "Schritt: " + schritt)
        except (OSError, UnicodeError) as exc:        # Systemgrenze Log-Datei: der Angebots-Lauf geht weiter
            fehler = f"Angebote: Lauf-Log nicht geschrieben ({exc})"
        if fehler and spur_fehler is None:
            spur_fehler = fehler
            return fehler
        return None

    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import ticket_sitzung
        nr = ticket_sitzung._ticket_nr_aus_ordner(cwd)
        if not nr:
            nr = "?"
            text, grund = None, "keine Ticket-Nummer im Ordnerpfad %s" % cwd
        else:
            abbruch = _abbruch_meldung(nr)
            start_fehler = _angebote_log(nr, "Start")
            text, grund = ticket_sitzung._lage_text(nr, angebote=True, nachmerken=nachmerken, spur=spur)
    except (Exception, SystemExit) as exc:         # Systemgrenze zum Hook: laut als Kontextzeile
        grund, text = "%s: %s" % (type(exc).__name__, exc), None
    ergebnis = "Fehler" if grund else ("nicht leer" if text else "leer")

    def ende():
        return _angebote_log(nr, ergebnis)

    if abschluss is None:
        log_fehler = ende()
    else:
        abschluss.append((spur, ende))
        log_fehler = None
    zeilen = [z for z in (abbruch, start_fehler, spur_fehler) if z]
    if grund:
        zeilen.append("Angebote: nicht gelesen (%s)" % grund)
    elif text:
        zeilen.append(text)
    if log_fehler:
        zeilen.append(log_fehler)
    return "\n".join(zeilen) or None


def _weck_liste(cwd):
    """#6007: (abgelegte Kommentare dieses Tickets oder None, Merk-Aufruf). Gilt in jeder Rolle."""
    try:
        nr = _ticket_nr(_auftrag_ordner(cwd), cwd)
        if nr is None:
            return None, None
        import weck_weiche
        if weck_weiche.alt_chat(cwd):
            return None, None
        block, ids = weck_weiche.ausgabe(nr)
    except Exception:  # Hook-Grenze (HF32): stumm, nichts wird als gelesen markiert.
        return None, None
    return block, lambda: weck_weiche.gelesen_markieren(nr, ids)


# #5594 L2: Hinweis zu Zugbeginn einer Ticket-Sitzung, gemessener Wortlaut (ohne den Quittungs-Fall, den
# `herzschlag.py` mit einer festen Zeile verlangt).
STILLER_HINWEIS = (
    "Marke zuerst. Weckt Dich nur ein Helfer-R\u00fccklauf und \u00e4ndert sich f\u00fcr Hans nichts, ist die richtige "
    "Antwort eine leere Antwort: beende den Zug sofort, ohne ein einziges Zeichen Text. Auch kein `ZWISCHENSTAND:`, "
    "kein `noch kein Ergebnis`, kein `Du musst nichts tun`.")


def _lesen_und_melden(daten):
    if "agent_id" in daten:
        return
    cwd = _cwd(daten)
    prompt = daten.get("prompt")
    sid = daten.get("session_id")
    erinnern = False
    if _aktiv(cwd) and isinstance(sid, str) and sid:
        zustand, zeit = _ruhe_lesen(sid)
        war_ruhig = _war_ruhig(zustand, zeit)
        erinnern = _zug_beginnt(sid, zustand, zeit) and war_ruhig
        if erinnern and "hook_event_name" not in daten:
            alter = _abruf_alter(cwd)
            if alter is None or alter > ABRUF_ALTER_SEKUNDEN:
                _abruf_holen(cwd, ABRUF_SYNC_SEKUNDEN)
    teile = []
    if os.environ.get(STILL_ENV) != "1":
        teile.append(_veraltet(cwd))
    teile.append(pruefe(cwd, sid, erinnern=erinnern))
    nachmerken = []
    abschluss = []
    if _aktiv(cwd) and _rolle(cwd) == ROLLE_PLANER and ist_orca_post(prompt):
        teile.append(angebote_zeile(cwd, nachmerken, abschluss=abschluss))
    if any(teile):
        for spur, _ in abschluss:
            teile.append(spur("Hook-Ausgabe"))
    weck_gelesen = None
    if os.environ.get(STILL_ENV) != "1":
        block, weck_gelesen = _weck_liste(cwd)
        teile.append(block)
    # OpenCode ruft diesen Weg nicht auf (seine Anschluesse kennen nur `--bericht`/`--fuellstand`).
    # Ohne lesbare Hook-Eingabe (`daten` leer) gibt es keinen Zugbeginn; kaputtes JSON bleibt stumm.
    if daten and _rolle(cwd) == "ticket" and not _helferlauf(daten, protokoll=False).helfer:
        teile.append(STILLER_HINWEIS)
    text = "\n".join(t for t in teile if t)
    if text:
        _ausgabe_hook(text)
        sys.stdout.flush()                         # scheitert das Leeren, wird nicht gemerkt (Fehler steigt laut)
    if weck_gelesen:
        weck_gelesen()                             # erst nach der echten Ausgabe
    if nachmerken:
        for spur, _ in abschluss:
            if fehler := spur("Merken"):
                # Die Hook-Ausgabe ist bereits zugestellt; spaete Log-Fehler laut auf stderr, kein zweites JSON.
                print(fehler, file=sys.stderr)
    for merken in nachmerken:                      # erst nach der echten Ausgabe: gescheitert = nicht zugestellt
        merken()
    for _, ende in abschluss:                     # kein finally: Ausgabe-/Merk-Ausnahmen lassen das Ende offen
        if fehler := ende():
            print(fehler, file=sys.stderr)


def _stop(daten):
    """Zug-Ende: leere Liste setzt ruhig; Aufgaben setzen helfer; fehlende Liste bleibt unberuehrt. Kein Zug."""
    if "agent_id" in daten:
        return
    cwd = _cwd(daten)
    if not _aktiv(cwd):
        return
    aufgaben = daten.get("background_tasks")
    sid = daten.get("session_id")
    if not isinstance(aufgaben, list):
        return
    if isinstance(sid, str) and sid:
        _messung(cwd, sid, "stop", background_tasks=len(aufgaben))
    if aufgaben:
        if isinstance(sid, str) and sid:
            _ruhe_schreiben(sid, "helfer")
        return
    if isinstance(sid, str) and sid:
        _ruhe_schreiben(sid, "ruhig")


def _start(daten):
    """SessionStart: neuer Prozess ruhig; clear setzt zug mit frischer Uhr (helfer bleibt). Kein Git."""
    sid = daten.get("session_id")
    cwd = _cwd(daten)
    if "agent_id" in daten or not (isinstance(sid, str) and sid) or not _aktiv(cwd):
        return
    quelle = daten.get("source")
    _messung(cwd, sid, "SessionStart", source=quelle)
    if quelle in ("startup", "resume", "fork"):
        _ruhe_schreiben(sid, "ruhig")
    elif quelle == "clear" and _ruhe_lesen(sid)[0] != "helfer":
        _ruhe_schreiben(sid, "zug")


def _werkzeug(daten):
    """PreToolUse .*: auch Helfer erneuern die Uhr. Kein Git, keine Ausgabe, helfer bleibt."""
    sid = daten.get("session_id")
    if isinstance(sid, str) and sid and _aktiv(_cwd(daten)):
        zustand, zeit = _ruhe_lesen(sid)
        _zug_beginnt(sid, zustand, zeit)


# Pro Hook eine Frist und ein Repo-Name, niemals ein Eltern-Cache.
from contextvars import ContextVar
from functools import cache, partial, wraps

_HOOK = ContextVar("nachzug_hook", default=None)
MIN_AUFRUF_SEKUNDEN = 1.0  # gh 0,66 s / Orca 0,46–0,65 s gemessen, rund 50 % Spielraum
ELTERN_SEKUNDEN = 2       # rund dreimal gemessene 0,66 s


def _hook_frist(funktion):
    @wraps(funktion)
    def aufruf(*args, **kwargs):
        start = kwargs.get("start")
        if start is None and len(args) > 2:
            start = args[2]
        token = _HOOK.set({"ende": (_monotonic() if start is None else start) + HOOK_FRIST_SEKUNDEN,
                           "repo": None, "beleg": cache(_beleg_pruefen),
                           "beleg_unbestaetigt": set(), "beleg_folge": 3})
        try:
            return funktion(*args, **kwargs)
        finally:
            _HOOK.reset(token)
    return aufruf


def _zeit(eigen, folge=0):
    kontext = _HOOK.get()
    zeit = eigen if kontext is None else min(eigen, kontext["ende"] - _monotonic()
                                            - folge * MIN_AUFRUF_SEKUNDEN)
    if zeit < MIN_AUFRUF_SEKUNDEN:
        raise TimeoutError("Zeit: Hook-Frist reicht nicht fuer den Aufruf")
    return zeit


def _kindlauf(daten):
    """20 Kopfzeilen: alle 477 gemessenen subprocess-Eintraege lagen in Zeile 1–5.
    Andere Werkzeuge ohne Feld bleiben unveraendert; Lesefehler sind laut fail-open.
    """
    if "transcript_path" not in daten:
        return False
    try:
        with open(daten["transcript_path"], encoding="utf-8") as datei:
            gelesen = False
            for _, zeile in zip(range(20), datei):
                gelesen = True
                eintrag = json.loads(zeile)
                if not isinstance(eintrag, dict):
                    raise TypeError("Transcript-Eintrag ist kein Objekt")
                if eintrag.get("type") == "derived-from":
                    for sitzung in eintrag["sessions"]:
                        if sitzung.get("via") == "subprocess":
                            _protokoll_zeile(f"Kindlauf, abgeleitet von {sitzung.get('id')}: keine Meldung")
                            return True
            if not gelesen:
                raise ValueError("Transcript ist leer")
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        _protokoll_zeile(f"Herkunft nicht lesbar: {exc}")
    return False


# --- #5594 L1a: Helfer- oder echter Chat ------------------------------------------------------------------------

AGY_PRUEFER_ENV = "KS_AGY_PRUEFER"          # `cli_adapter.AGY_PRUEFER_ENV`
HAKEN_WERKZEUG_ENV = "KS_HAKEN_WERKZEUG"    # setzt `hooks/codex_user_einstieg.py`, nur fuer die Messzeile
# Wert 80 Zeilen; Quelle: Messung 02.01.2027 (Plan L1a: Herkunft in den ersten 80 Zeilen gesucht). Konsequenz: eine
# spaetere Angabe wird nicht gesehen, der Lauf meldet wie ohne Angabe.
HERKUNFT_ZEILEN = 80


class _Herkunft(NamedTuple):
    schritt: int            # 1 bis 6, der zuerst getroffene; 5 heisst "haette" (L1a wendet ihn nicht an)
    orca: str               # bekannt | unbekannt | unlesbar
    orca_anbieter: str
    umgebungs_chat: str     # gleich | anders | fehlt

    @property
    def helfer(self):
        return self.schritt in (1, 3, 4)


def _orca_frage(sitzung, env_chat):
    """(orca, anbieter, umgebungs_chat, grund): fuehrt Orca `sitzung` als jetziges oder frueheres Gespraech eines
    Chats? Nur lesend (`mode=ro`, ohne Warten auf Sperren); jeder Fehler ist `unlesbar`, nie `unbekannt`."""
    try:
        import sqlite3
        import ereignis
        pfad = ereignis.journal_pfad().resolve()
        if not pfad.is_file():
            return "unlesbar", "", "fehlt", "Datei fehlt"
        db = sqlite3.connect(pfad.as_uri() + "?mode=ro", uri=True, timeout=0)
        try:
            if db.execute("PRAGMA user_version").fetchone()[0] != 2:       # wie `ereignis.journal_lesen`
                return "unlesbar", "", "fehlt", "unbekanntes user_version"
            treffer = sitzung and (db.execute(
                "SELECT CASE WHEN json_valid(record_json) THEN json_extract(record_json, '$.provider') END "
                "FROM agent_session_records WHERE adopted_native_id = ?", (sitzung,)).fetchone() or db.execute(
                "SELECT provider FROM agent_session_past_conversations WHERE native_id = ?", (sitzung,)).fetchone())
            umgebung = "fehlt"
            jetzt = env_chat and db.execute(
                "SELECT adopted_native_id FROM agent_session_records WHERE session_id = ?", (env_chat,)).fetchone()
            if jetzt and jetzt[0]:
                frueher = db.execute("SELECT 1 FROM agent_session_past_conversations WHERE session_id = ? "
                                     "AND native_id = ?", (env_chat, sitzung)).fetchone()
                umgebung = "gleich" if jetzt[0] == sitzung or frueher else "anders"
        finally:
            db.close()
    except Exception as exc:                  # Systemgrenze fremde Datenbank: im Zweifel melden, nur die Fehlerart
        return "unlesbar", "", "fehlt", type(exc).__name__
    if treffer:
        return "bekannt", str(treffer[0] or ""), umgebung, None
    return "unbekannt", "", umgebung, None


def _stille_marke(daten):
    """Name der Marke eines Helfer-Laufs oder None. Werkzeug-Marken zaehlen nur als Feld des eigenen Anschlusses
    (`agy_pruefer`: `hooks/agy_stop_adapter.py`, `oc_sitzung_art`: `ks_bericht/index.js`): geerbt sagt die
    Umgebungs-Variable in einem fremden Werkzeug nichts aus."""
    if os.environ.get(STILL_ENV) == "1":
        return STILL_ENV
    if daten.get("agy_pruefer") is True:
        return AGY_PRUEFER_ENV
    schluessel, wert = next(iter(oc_sitzung_art.OC_SUB_ENV.items()))
    if daten.get("oc_sitzung_art") == wert:
        return schluessel
    return None


def _transkript_herkunft(daten):
    """Helfer-Herkunft laut Transkript (Claude `entrypoint`, Codex `session_meta.payload.source`) oder None.
    Nicht lesbar ist None; die Zeile dazu schreibt schon `_kindlauf()`."""
    try:
        with open(daten["transcript_path"], encoding="utf-8") as datei:
            for _, zeile in zip(range(HERKUNFT_ZEILEN), datei):
                eintrag = json.loads(zeile)
                if eintrag.get("type") == "session_meta":
                    quelle = eintrag["payload"].get("source")
                    if quelle in ("exec", "subagent"):
                        return "Codex source %s" % quelle
                    return "Codex source subagent" if isinstance(quelle, dict) and "subagent" in quelle else None
                if "entrypoint" in eintrag:
                    if eintrag["entrypoint"] != "sdk-cli":
                        return None
                    # `Meldeweg: worker`: diese Sitzung laeuft gewollt ueber die Kommandozeile.
                    if _meldeweg(_auftrag_ordner(_cwd(daten))) == "worker":
                        return None
                    return "Claude entrypoint sdk-cli"
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
    return None


def _helferlauf(daten, *, protokoll=True):
    """Reihenfolge (Plan #5594 L1a), erster Treffer gilt: 1 sichere Zeichen des Gespraechs, 2 Orca kennt es
    (echter Chat), 3 Marke, 4 Herkunft im Transkript, 5 Orca fuehrt den Chat der Umgebung mit einem anderen
    Gespraech (nur gemessen), 6 melden. Helfer sind 1, 3 und 4.
    `protokoll=False` (`--fuellstand`): keine eigene stderr-Zeile, die Kontext-Melder werten jede als
    Versandfehler; die Zeilen aus `_kindlauf()` standen dort schon vorher."""
    orca, anbieter, umgebung, grund = _orca_frage(
        _sitzung(daten), (os.environ.get(ORCA_SESSION_ENV) or "").strip())

    def urteil(schritt):
        return _Herkunft(schritt, orca, anbieter, umgebung)

    def zeile(inhalt):
        if protokoll:
            _protokoll_zeile(inhalt)

    ausfall = "; Orca-Datenbank nicht lesbar (%s)" % grund if orca == "unlesbar" else ""

    if "agent_id" in daten or _kindlauf(daten):
        return urteil(1)
    rolle = daten.get("agent_name")
    if isinstance(rolle, str) and rolle in oc_sitzung_art.OC_MASCHINEN_ROLLEN:
        zeile(f"Maschinen-Rolle {rolle}: keine Meldung{ausfall}")
        return urteil(1)
    if orca == "bekannt":
        return urteil(2)
    marke = _stille_marke(daten)
    if marke:
        zeile(f"Helfer-Lauf (Marke {marke}): keine Meldung{ausfall}")
        return urteil(3)
    quelle = _transkript_herkunft(daten)
    if quelle:
        zeile(f"Helfer-Lauf (Transkript: {quelle}): keine Meldung{ausfall}")
        return urteil(4)
    if umgebung == "anders":
        return urteil(5)
    if orca == "unlesbar":
        zeile(f"Herkunft: Orca-Datenbank nicht lesbar ({grund}), Meldung wie bisher")
    return urteil(6)


def _herkunft_auswerten():
    """`--herkunft`: nur lesende Auswertung der Messzeilen `ereignis=herkunft`. Jede Kennung der Schritte 3, 4 und
    5 wird Orca erneut vorgelegt: inzwischen bekannt heisst, das Urteil "Helfer" war (5: waere) falsch."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    pfad = os.path.join(merk_ordner(), MESS_LOG)
    zeilen, kaputt = [], 0
    try:
        with open(pfad, encoding="utf-8", errors="replace") as fh:
            for roh in fh:
                try:
                    z = json.loads(roh)
                    if z["ereignis"] == "herkunft":
                        zeilen.append(z)
                except (ValueError, TypeError, KeyError):
                    kaputt += 1
    except FileNotFoundError:
        pass
    except OSError as exc:
        print("nachzug --herkunft: Messprotokoll nicht lesbar (%s)" % type(exc).__name__)
        return
    if kaputt:
        print("Unlesbare Protokollzeilen: %d" % kaputt)
    if not zeilen:
        print("nachzug --herkunft: keine Messung (%s)" % pfad)
        return
    zeit = lambda wert: datetime.datetime.fromtimestamp(wert).isoformat(sep=" ", timespec="minutes")
    anbieter = Counter(z.get("orca_anbieter") or z.get("werkzeug") or "unbekannt" for z in zeilen)
    codex = [z for z in zeilen if "codex" in (z.get("werkzeug"), z.get("orca_anbieter"))]
    feld = Counter(z.get("transcript_feld") for z in codex)
    print("Zeitraum: %s bis %s" % (zeit(min(z["zeit"] for z in zeilen)), zeit(max(z["zeit"] for z in zeilen))))
    print("Zeilen je Anbieter: " + ", ".join("%s %d" % paar for paar in sorted(anbieter.items())))
    orca = {}                                  # je Kennung eine Abfrage
    for schritt in (3, 4, 5):
        jetzt = Counter()
        for z in (z for z in zeilen if z.get("schritt") == schritt):
            sid = z.get("session_id")
            if sid not in orca:
                orca[sid] = _orca_frage(sid, "")[0]
            jetzt[orca[sid]] += 1
        print("Schritt-%d-Treffer: %d, davon falsch: %d, nicht prüfbar: %d"
              % (schritt, sum(jetzt.values()), jetzt["bekannt"], jetzt["unlesbar"]))
    print("Codex-Zeilen: transcript_feld ja %d, leer %d, nein %d" % (feld["ja"], feld["leer"], feld["nein"]))


# --- #5594 L3: Marke nachreichen ----------------------------------------------------------------------------------
HALT_MARKE = ("Deine Antwort steht schon im Chat, nur die Marke fehlt. Schreibe sie nicht neu. Antworte mit genau "
              "einer Zeile, die mit der Marke beginnt: FERTIG: siehe oben, ebenso BLOCKER:, ENTSCHEIDUNG: oder "
              "ZWISCHENSTAND:.")
HALT_MARKE_FEHLT = " Meldest Du FERTIG, h\u00e4nge nur an, was oben fehlt: %s."
TRENNER = "\n\n---\n\n"
# Was nach dem Marken-Wort noch zur Marke gehoert: Auszeichnung, Ticket-Zusatz oder Klammer vor dem Doppelpunkt,
# Doppelpunkt oder Punkt.
_MARKEN_REST = re.compile(r"[*_]*(?:[ \t]*(?:(?:#|ticket-)\d+|\([^\r\n)]*\))(?=[*_]*[ \t]*:))?[*_]*"
                          r"(?:[ \t]*[:.](?:[*_]+(?=\s|$))?)?")
# Trennraum hinter der Marke samt ganz leeren Zeilen; die Einrueckung der ersten Inhaltszeile bleibt.
_VORLAUF = re.compile(r"\A(?:\s*\Z|\s*\n|[ \t]+)")
_NUR_OBEN = re.compile(r"[*_]*siehe[ \t]+oben[*_]*\.?[*_]*", re.I)


def _oben_pfad(session):
    return _merk_pfad(merk_ordner(), session)[:-len(".json")] + ".oben.json"


# Wert 0,1 s; Quelle: keine Messung (BAUCH, eine voruebergehende Dateisperre soll vorbei sein). Folge: ein nicht
# lesbarer Merker kostet einmal 0,1 s der Hook-Frist, danach gilt er als nicht lesbar.
OBEN_LESE_PAUSE = 0.1


def _oben_sperre(pfad):
    """Sperr-Datei neben dem Merker: solange sie da ist, gilt sein Inhalt nicht."""
    return pfad + ".sperre"


def _oben_zurueck_pfad(pfad):
    """Nur nach `_oben_zurueck`: die Nachreichung, mit der der Text auch im naechsten Zug noch gilt."""
    return pfad + ".zurueck"


def _oben_zurueck_loesen(pfad):
    try:
        os.remove(_oben_zurueck_pfad(pfad))
    except (FileNotFoundError, NotADirectoryError):
        pass
    except OSError:
        _merk_schreiben(merk_ordner(), _oben_zurueck_pfad(pfad), "")


def _oben_merken(daten, text):
    """Legt den Text ab, der ohne Marke schon im Chat steht. False ohne Sitzungs-Kennung, bei Schreibfehler oder
    stehender Sperre: dann verlangt der Halt die volle Neufassung."""
    sid = _sitzung(daten)
    if not sid:
        return False
    pfad = _oben_pfad(sid)
    _oben_zurueck_loesen(pfad)
    if not _merk_schreiben(merk_ordner(), pfad, text):
        return False
    try:
        os.remove(_oben_sperre(pfad))                      # erst der neue Text hebt die Sperre auf
    except (FileNotFoundError, NotADirectoryError):
        pass
    except OSError:
        return False
    return True


def _oben_verwerfen(daten):
    """True, wenn kein alter Text mehr gelten kann: geloescht, geleert oder gesperrt."""
    sid = _sitzung(daten)
    if not sid:
        return True
    pfad = _oben_pfad(sid)
    _oben_zurueck_loesen(pfad)
    if os.path.isdir(pfad):                                # kein Merker, dort wurde nie ein Text abgelegt
        return True
    try:
        os.remove(pfad)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return (_merk_schreiben(merk_ordner(), pfad, "")
                or _merk_schreiben(merk_ordner(), _oben_sperre(pfad), "gesperrt"))
    return True


def _oben_lesen(pfad):
    """(Text oder None, Fehlerart oder None). "Kein Merker" (auch gesperrt oder geleert) ist (None, None); ein
    vorhandener, nicht lesbarer Merker wird einmal erneut gelesen."""
    if os.path.exists(_oben_sperre(pfad)) or os.path.isdir(pfad):
        return None, None
    for versuch in (1, 2):
        try:
            with open(pfad, encoding="utf-8") as fh:
                daten = json.load(fh)
            stand = daten.get("stand") if isinstance(daten, dict) else None
            if not isinstance(stand, str):
                raise ValueError("kein Text")
            return stand or None, None
        except (FileNotFoundError, NotADirectoryError):
            return None, None
        except (OSError, ValueError) as exc:
            fehler = type(exc).__name__
            if versuch == 1:
                time.sleep(OBEN_LESE_PAUSE)
    return None, fehler


def _oben_holen(daten):
    """(Text oder None, Warnung oder None); der Text gilt genau einmal. Nicht lesbar: der Merker bleibt liegen.
    Nicht entwertbar: er wird nicht benutzt, sonst koennte er spaeter noch einmal gelten."""
    sid = _sitzung(daten)
    if not sid:
        return None, None
    text, fehler = _oben_lesen(_oben_pfad(sid))
    if fehler:
        return None, "Merker der vorigen Antwort nicht lesbar (%s), nicht angehaengt." % fehler
    if not _oben_verwerfen(daten) and text is not None:
        return None, "Merker der vorigen Antwort nicht entwertbar, nicht angehaengt."
    return text, None


def _oben_zurueck(daten):
    """Nach sicher gescheiterter Zustellung oder sicher fehlendem Abschluss-Stand: den verbrauchten oberen Text
    wieder ablegen, sonst fehlt er beim Wiederholen. Nie nach Erfolg oder ungewissem Ergebnis (Doppelstand)."""
    if "ks_oben" not in daten:
        return
    if not _oben_merken(daten, daten["ks_oben"]):
        _bericht_warnen("Oberer Text nicht wieder abgelegt: die Antwort ganz neu schreiben.")
        return
    nachricht = daten.get("ks_nachgereicht")
    if isinstance(nachricht, str) and not _merk_schreiben(
            merk_ordner(), _oben_zurueck_pfad(_oben_pfad(_sitzung(daten))), nachricht):
        _bericht_warnen("Oberer Text gilt nicht ueber das Zug-Ende hinaus: die Antwort ganz neu schreiben.")


def _oben_gilt_noch(daten):
    """True: ein zurueckgelegter Text, und die Antwort ist dieselbe Nachreichung wie beim gescheiterten Versuch."""
    sid, text = _sitzung(daten), daten.get("last_assistant_message")
    if not sid or not isinstance(text, str):
        return False
    nachricht = _merk_lesen(_oben_zurueck_pfad(_oben_pfad(sid)))
    return nachricht is not None and nachricht.strip() == text.strip()


def _ohne_marke(text):
    """(Marke oder None, Text hinter der fuehrenden Marke)."""
    m = ruhe.ANFANG.match(text)
    if m:
        text = text[_MARKEN_REST.match(text, m.end()).end():]
    return m and m.group("marke"), _VORLAUF.sub("", text)


def _nur_verweis(neu):
    """Die Antwort traegt ausser Marke und "siehe oben" nichts."""
    marke, rest = _ohne_marke(neu)
    rest = rest.strip()
    return bool(_NUR_OBEN.fullmatch(rest)) or (marke is not None and not rest)


def _zusammensetzen(oben, neu):
    """Der Bericht aus dem gemerkten Text `oben` (ohne Marke) und der nachgereichten Antwort `neu`, die die Marke
    liefert. `oben` steht zuerst, darum gewinnen in `_bericht_feld()` seine Felder."""
    marke, rest = _ohne_marke(neu)
    if marke is None:                                          # keiner traegt eine Marke: nichts geht hinaus
        return oben
    bericht = marke + ":\n" + oben
    if _nur_verweis(neu) or rest.strip() == oben.strip():      # nichts Neues: nur die Marke davor
        return bericht
    return bericht + TRENNER + rest


@_hook_frist
def _bericht(daten, *, start=None):
    """SYS-RUHE-01 E4: Zug-Ende einer Ticket-Sitzung. Der Bericht muss mit einer Marke beginnen; sonst einmal
    zurueck (`stop_hook_active` laesst durch). H19/H21/H22 blocken einmal; H20 meldet fehlende Zeilen.
    Kein Empfaenger ist kein Versandfehler; Ersatz am eigenen Ticket ist keine Zustellung ans Ziel.
    Feldnamen gelten nur ohne Auszeichnung am Zeilenanfang; Rohtext bleibt unveraendert.
    Nur bei fehlenden Pflichtzeilen braucht die FERTIG-Marke direkt einen Doppelpunkt (Ticket/Klammer erlaubt).
    Sichere Versandfehler blocken einmal; nur ungewisse Zielversuche werden nichtblockend gemerkt.
    Eigene Fehler ausserhalb des Versandwegs werden durch main() laut durchgelassen.
    #5594 L1a: Helfer (`_helferlauf`) bekommen weder Versand noch Rueckweisung.
    #5594 L3: fehlt nur die Marke, merkt der erste Durchlauf den Text, und der zweite setzt ihn mit der
    nachgereichten Zeile zusammen; alle Pruefungen und der Versand sehen beide. Scheitern Zustellung oder
    Abschluss-Stand sicher, liegt der Text danach wieder bereit (`_oben_zurueck`).
    E4-0: das Stop-Hook-Eingabefeld trennt Hans' getippte Zuege nicht von selbst ausgeloesten (nicht bestaetigt),
    darum traegt jeder Zug einer Ticket-Sitzung eine Marke.

    Nach bestandener Marken-Pruefung geht FERTIG/BLOCKER/ENTSCHEIDUNG als Kommentar an den Planer;
    zuerst örtlicher Steuertext, nur bei fehlender Zeile frischer Issue-Text. Fehlt die Zuordnung auch
    dort, bleibt der Starter-/Eltern-Weg. Lesefehler/Zeit sind laut (V-1, #5442).
    `Meldeweg: worker` bleibt nur ohne Planer und ohne ersatzweise GitHub-Eltern eine Beleg-Kopie. Der
    Versand laeuft auch im zweiten Durchlauf (`stop_hook_active`): der erste kann nur der Marken-Block gewesen
    sein (oder der eines anderen Stop-Hooks). Ein gescheiterter Versuch wird in jedem Durchlauf laut: als Block,
    im zweiten Durchlauf als stderr-Zeile. ZWISCHENSTAND sendet nichts."""
    cwd = _cwd(daten)
    if _rolle(cwd) != "ticket":
        return
    herkunft = _helferlauf(daten)
    _messung(cwd, _sitzung(daten), "herkunft", **herkunft._asdict(),    # vor jedem Ausstieg; keine Inhalte
             transcript_feld=("nein" if "transcript_path" not in daten else
                              "ja" if daten["transcript_path"] else "leer"),
             werkzeug="codex" if os.environ.get(HAKEN_WERKZEUG_ENV) == "codex" else "")
    if herkunft.helfer:
        return
    oben = warnung = None
    neue_kette = daten.get("stop_hook_active") is not True
    if neue_kette:
        _sperre_loesen(daten, cwd)
    if not neue_kette or _oben_gilt_noch(daten):
        oben, warnung = _oben_holen(daten)
        if warnung:
            _bericht_warnen(warnung)
    elif not _oben_verwerfen(daten):                           # neue Kette: ein alter Merker gilt nie
        _bericht_warnen("Merker der vorigen Antwort nicht verworfen und nicht gesperrt.")
    text = daten.get("last_assistant_message")
    if warnung and isinstance(text, str) and _nur_verweis(text):
        _bericht_warnen("Die Antwort verweist nur nach oben: nichts gesendet.")
        return
    if oben is not None:
        # `ks_nachgereicht`: kommt sie ohne `oben` wieder, ist sie nicht neu. `ks_oben`: fuer `_oben_zurueck`.
        daten = dict(daten, ks_nachgereicht=text, ks_oben=oben)
        text = _zusammensetzen(oben, text if isinstance(text, str) else "")
    if not isinstance(text, str) or not text.strip():          # kein Text: nichts zu pruefen
        return
    if text.lstrip().startswith("Wieder:"):                    # Wiedereinstieg (ticket_sitzung wieder)
        return
    m = ruhe.marke_von(text)
    if m is None:
        grund = "Der Bericht beginnt nicht mit FERTIG:, BLOCKER:, ENTSCHEIDUNG: oder ZWISCHENSTAND:."
        if oben is not None:
            _bericht_hinweis("Bericht ohne Marke auch nach der Nachfrage, nichts gesendet.")
        elif daten.get("stop_hook_active") is not True and _oben_merken(daten, text):
            fehlt = [z + ":" for z in ("Ergebnis", "Befunde", "Belege") if not re.search(r"^%s:" % z, text, re.M)]
            _bericht_block(daten, HALT_MARKE + (HALT_MARKE_FEHLT % ", ".join(fehlt) if fehlt else ""), auftrag="")
        else:
            _bericht_formfehler(daten, cwd, m, text, grund)
        return
    ticket = None
    if m == "FERTIG":                                          # W17-1: vor allen weiteren FERTIG-Ausstiegen
        fund, ticket = _abnahme_pruefen(cwd)
        if fund:
            if daten.get("stop_hook_active") is not True:
                _bericht_block(daten, fund + (". Melde `ENTSCHEIDUNG:` Abnahme offen."
                                              if fund.startswith("Abnahme fehlt") else ". FERTIG erneut melden."))
            else:
                _bericht_hinweis(fund + "; FERTIG nicht zugestellt, kein Abschluss-Stand")
            return
    fehlend = [z + ":" for z in ("Ergebnis", "Befunde", "Belege")
               if not re.search(r"^%s:" % z, text, re.M)]
    if m == "FERTIG" and fehlend and not re.match(
            r"[*_]*[ \t]*(?:(?:#|ticket-)\d+|\([^\r\n)]*\))?[*_]*[ \t]*:",
            text[ruhe.ANFANG.match(text).end():]):
        _bericht_formfehler(daten, cwd, m, text,
                            "FERTIG: Doppelpunkt in der Marken-Zeile fehlt; fehlende Zeilen %s."
                            % ", ".join(fehlend))
        return
    # H21/H22 bleiben vorrangig: eine vorhandene Belege-Zeile wird weiterhin geprueft.
    if m == "FERTIG" and "Belege:" not in fehlend:
        try:
            belegt = False
            belege = _beleg_eintraege(_bericht_feld(text, "Belege"))
            geprueft = set()
            kontext = _HOOK.get()
            for i, beleg in enumerate(belege):
                try:
                    if belegt:
                        # Audit 38e7c9d61bdf: vier Folge-Aufrufe fuer den Versand freihalten.
                        kontext["beleg_folge"] = 4
                        _zeit(GH_SEKUNDEN, 4)
                    belegt = _beleg_gueltig(cwd, beleg) or belegt
                    geprueft.add(beleg)
                except TimeoutError:
                    if not belegt:
                        raise
                    kontext["beleg_unbestaetigt"].update(b for b in belege[i:] if b not in geprueft)
                    _protokoll_zeile("FERTIG: Zeit fuer weitere Belege fehlt; nicht bestaetigt: "
                                     + ", ".join(belege[i:]) + "; Meldung geht hinaus")
                    break
        except TimeoutError as exc:
            # Die Frist kann schon VOR dem Versand enden; nie an mains stummen Guard verlieren.
            _oben_zurueck(daten)
            _bericht_fehler_ausgeben(daten, f"FERTIG: Beleg-Pruefung nicht abgeschlossen ({exc}), "
                                     "Meldung noch nicht zugestellt")
            return
        if not belegt:
            grund = "FERTIG: Belege: braucht mindestens einen dauerhaften Link oder Pfad auf origin/main."
            if fehlend:
                grund += " FERTIG: fehlende Zeilen %s." % ", ".join(fehlend)
            _bericht_formfehler(daten, cwd, m, text, grund)
            return
    if m == "FERTIG" and fehlend:
        grund = ("FERTIG: fehlende Zeilen %s; Feldnamen muessen ohne Auszeichnung am Zeilenanfang stehen; "
                 "kein Abschluss-Stand geschrieben.") % ", ".join(fehlend)
        try:
            zugestellt, versand = _formfehler_melden(daten, cwd, m, text, grund, protokoll=False, h20=True)
        except Exception as exc:  # HF33: Versandfehler bleibt einmal blockend, nie ein zweites JSON.
            zugestellt = False
            versand = "Formfehler-Meldung NICHT ZUGESTELLT (Hook-Fehler %s)" % type(exc).__name__
        if zugestellt is not False:  # None: kein Empfaenger oder ungewisser Versuch, kein Versandfehler.
            _bericht_hinweis(grund + " " + versand)
        else:
            _oben_zurueck(daten)
            _bericht_fehler_ausgeben(daten, versand + "; " + grund)
        return
    if m == "FERTIG":
        if _fertig_vorabprobe(daten, cwd, text, ticket):
            return
        for hinweis in _geklaert_hinweise(text):      # Resthinweise nach Vorabprobe/Lesefehler bleiben laut
            _protokoll_zeile(_einzeilig("Hinweis Geklärt-Zeile im FERTIG-Bericht: %s; Gegenprobe wuerde sperren" % hinweis))
    if m in MELDE_MARKEN:
        try:
            _bericht_melden(daten, cwd, m, text)
        except Exception as exc:                         # Systemgrenze: der Mini-Fehler bleibt sichtbar, nie still
            _bericht_hook_fehler(daten, cwd, m, text, exc)


# 5 s | Quelle: 2,4 s bei 205 KB gemessen (28.12.2026) | Folge: bei Ueberschreitung laut ohne Vorabprobe senden.
PROBE_SEKUNDEN = 5


def _gh_lesen(cwd, *args, folge=5):
    import welle_merge as wm
    p = subprocess.run([*wm._gh_befehl(), *args], cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                       # Vier Folge-Aufrufe: Ticket-Text, Planer-Zustand, Uebergabe, Abschluss-Stand; einer Spielraum.
                       timeout=_zeit(PROBE_SEKUNDEN, folge=folge), env=wm.gh_umgebung(args), **verborgen_kwargs())
    if p.returncode:
        raise ValueError("gh: " + (p.stderr or p.stdout))
    return p.stdout


def _ticket_lesen(cwd, nr, folge=5):
    import welle_merge as wm
    return json.loads(_gh_lesen(cwd, "issue", "view", nr, "--repo", wm.TICKET_REPO,
                                "--json", "number,title,body,comments,labels,state", folge=folge))


# W17-1: die Ticket-Lesung reserviert einen Folge-Aufruf weniger als die Vorabprobe, weil sie deren Lesung
# ersetzt. Die Git-Abfrage reserviert fuenf, damit nach ihrem Ausfall die Beleg-Pruefung noch in die Frist passt.
ABNAHME_FOLGE = 4


def _abnahme_pruefen(cwd):
    """W17-1: (Fund oder None, gelesenes Ticket oder None). Nicht lesbare Historie ist ein lauter Ausfall:
    die Meldung geht mit der Vorzeile `Abnahme ungeprüft:` hinaus."""
    gelesen = []
    try:
        import abnahme_sicht
        from ticket_sitzung import WERKZEUG_PROJEKT, grundkopie_von
        nr = _ticket_nr(_auftrag_ordner(cwd), cwd)
        if not nr:
            raise ValueError("keine Ticket-Nummer erkennbar")
        klon = str(grundkopie_von(WERKZEUG_PROJEKT))

        def git(*args):
            p = subprocess.run(["git", *args], cwd=klon, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", stdin=subprocess.DEVNULL, env=git_lesen.lese_umgebung(),
                               timeout=_zeit(PROBE_SEKUNDEN, folge=5), **verborgen_kwargs())
            if p.returncode:
                raise ValueError("git: " + p.stderr)
            return p.stdout

        def kommentare():
            gelesen.append(_ticket_lesen(cwd, nr, folge=ABNAHME_FOLGE))
            return gelesen[0]["comments"]

        return abnahme_sicht.pruefen(nr, git, kommentare), (gelesen[0] if gelesen else None)
    except (Exception, SystemExit) as exc:  # Systemgrenze: nie still, nie ein Absturz des Hooks.
        # In die Meldung nur die Ausnahmeart (ohne wechselnde Zahlen), der volle Text nur ins Protokoll.
        vorzeile = "Abnahme ungeprüft: %s" % type(exc).__name__
        kontext = _HOOK.get()
        if kontext is not None:
            kontext["vorzeile"] = vorzeile
        _protokoll_zeile(_einzeilig("%s: %s" % (vorzeile, exc)))
        return None, None


def _fertig_vorabprobe(daten, cwd, text, ticket=None):
    """Vor FERTIG-Versand; nur der erste Hook-Durchlauf darf blocken."""
    try:
        import schliessen_gegenprobe as sg
        import wartet_marke
        ordner = _auftrag_ordner(cwd)
        stand = _abschluss_stand_text(ordner, cwd, text)
        merk = _meldung_merk_pfad(_sitzung(daten), cwd)
        if _abschluss_gemerkt(merk[:-len(".meldung.json")] + ".autostand.json", stand, text):
            return False
        nr = _ticket_nr(ordner, cwd)
        lesen = partial(_gh_lesen, cwd)
        if ticket is None:
            ticket = _ticket_lesen(cwd, nr)
        if sg._eigene_nummer(ticket) != int(nr):
            raise ValueError("falsche Ticket-Nummer")
        sg._lesen(ticket)
        historie = wartet_marke.historie_fuer(lesen, ticket["number"], ticket["body"], ticket["comments"])
        if historie is None and wartet_marke.widerspruch(ticket["body"], ticket["comments"]):
            raise ValueError("Wartet-Historie nicht lesbar")
        maengel = sg.stand_maengel(ticket, stand, historie=historie)
        if maengel:
            grund = "FERTIG-Vorabprobe: Mängel vor dem Schreiben; Offenes nie umformulieren, sondern klären oder als offen melden:\n" + "\n".join(
                "%d. %s" % (i, m) for i, m in enumerate(maengel, 1))
            if daten.get("stop_hook_active") is not True:
                _bericht_block(daten, grund)
                return True
            _protokoll_zeile(_einzeilig(grund + "; zweiter Durchlauf, Meldung geht hinaus"))
    except Exception as exc:  # Systemgrenze: auch Programmfehler duerfen den Versand nie verhindern.
        try:
            _protokoll_zeile(_einzeilig("FERTIG-Vorabprobe nicht abgeschlossen (Fehler %s: %s)" % (type(exc).__name__, exc)))
        except Exception:
            _bericht_hinweis("FERTIG-Vorabprobe nicht abgeschlossen (Fehler beim Protokoll)", nur_stderr=True)
    return False


def _geklaert_hinweise(text):
    """Resthinweise zur Form nach der Vorabprobe (etwa bei Lesefehler); [] = in Ordnung."""
    import schliessen_gegenprobe
    return schliessen_gegenprobe.geklaert_form_hinweise("\n".join(_uebernommene_zeilen(text, ("Geklärt",))))


_BERICHT_JSON_GESCHRIEBEN = False
_BERICHT_WARNUNGEN = []


def _bericht_warnen(text):
    """Laute Warnung, die den Lauf nicht beendet: sofort ins Protokoll, als `systemMessage` mit dem JSON."""
    _BERICHT_WARNUNGEN.append(text)
    _protokoll_zeile(text)


def _bericht_json(daten):
    """Genau ein JSON pro --bericht-Lauf, auch bei Fehler nach bereits erfolgter Ausgabe."""
    global _BERICHT_JSON_GESCHRIEBEN
    _BERICHT_JSON_GESCHRIEBEN = True
    if _BERICHT_WARNUNGEN:                                     # reisen mit dem einen JSON des Laufs
        teile = _BERICHT_WARNUNGEN + [daten.get("systemMessage")]
        daten = {**daten, "systemMessage": " ".join(t for t in teile if t)}
        _BERICHT_WARNUNGEN.clear()
    sys.stdout.write(json.dumps(daten, ensure_ascii=True) + "\n")
    sys.stdout.flush()


def _bericht_hinweis(text, *, nur_stderr=False):
    """Absturzsichere Systemgrenze; Stop bekommt nie additionalContext."""
    if not nur_stderr:
        try:
            _bericht_json({"systemMessage": text})
        except Exception:
            pass
    try:
        _protokoll_zeile(_einzeilig(text))
    except Exception:
        pass


def _bericht_block(daten, grund, *, auftrag=" Schreibe die Antwort neu, die Marke zuerst."):
    """Block, Vorgabe mit Neuschreib-Auftrag; nur im ersten Durchlauf gerufen (Schleifen-Schutz).
    Blockt er nach einem weitergeltenden oberen Text, bleibt dieser fuer die neue Antwort liegen."""
    _oben_zurueck(daten)
    _bericht_json({"decision": "block", "reason": grund + auftrag})


def _bericht_formfehler(daten, cwd, marke, text, grund):
    """H19/H21: fehlende Marke/ungueltiger Beleg. Erster Durchlauf: Block. Zweiter Durchlauf: nie still und
    kein weiterer Block (Schleifen-Schutz) - die Meldung wird mit Warnvermerk trotzdem zugestellt (#3349)."""
    if daten.get("stop_hook_active") is not True:
        _bericht_block(daten, grund)
        return
    try:
        _formfehler_melden(daten, cwd, marke, text, grund)
    except Exception as exc:                             # Systemgrenze: auch der Ausweg scheitert laut
        _protokoll_zeile(_einzeilig("Formfehler-Meldung nicht zugestellt: Hook-Fehler %s: %s; Formfehler: %s"
                                    % (type(exc).__name__, exc, grund)))


# Belegte Fuehrung (Quelle aus _melde_ziel) geht dem alten Worker-Belegweg vor; gilt fuer Bericht und Formfehler.
ZIEL_VOR_WORKER = ("GitHub-Eltern", "Planer (örtlich)", "Planer (GitHub)")


def _formfehler_melden(daten, cwd, marke, text, grund, *, protokoll=True, h20=False):
    """Formfehler zustellen, ohne Abschluss-Stand; liefert (Zustellung, Protokolltext).
    H20 sofort: True nur am vorgesehenen Ziel, False bei sicherem Versandfehler,
    None ohne Empfaenger oder nach ungewissem Zielversuch (nicht erneut senden).
    Ersatz-Kommentare haben eigene Merker, gelten nie als Zustellung ans Ziel und
    aendern dessen sicheren Fehler nicht in ungewiss; ihr Merker verhindert nur den zweiten Ersatz.
    H19/H21 behalten ihren zweiten Durchlauf; protokoll=False buendelt H20 auf eine stderr-Zeile."""
    if marke is None:
        zeile = "Bericht ohne Marke im zweiten Durchlauf, nichts gesendet: " + grund
        if protokoll:
            _protokoll_zeile(zeile)
        return False, zeile
    ordner = _auftrag_ordner(cwd)
    starter, starter_grund = _starter(ordner)
    voll = text.strip()
    roh = voll
    if len(roh) > MELDUNG_ZEICHEN:                       # nur die Orca-Nachricht (Melde-Grenze), sichtbar gekuerzt
        roh = roh[:MELDUNG_ZEICHEN] + " ... [gekuerzt auf %d Zeichen, voller Text im Ticket-Kommentar]" % MELDUNG_ZEICHEN
    kopf_text = "WARNUNG Formfehler, Bericht ungeprueft: %s\nRohtext:\n" % grund
    koerper = kopf_text + roh                            # Orca
    koerper_voll = kopf_text + voll                      # Ticket-Kommentar: voller Rohtext
    betreff = "%s ticket-%s FORMFEHLER%s" % (marke, _ticket_nr(ordner, cwd) or "?", MELDUNG_KEINE_ANTWORT)
    merk = _meldung_merk_pfad(_sitzung(daten), cwd)
    merk_orca, merk_komm = merk[:-len(".json")] + ".ff-orca.json", merk[:-len(".json")] + ".ff-komm.json"
    stand = hashlib.sha256((betreff + "\n" + koerper_voll).encode("utf-8")).hexdigest()   # aus dem Volltext
    vorzeile = (_HOOK.get() or {}).get("vorzeile")
    if vorzeile:                             # W17-1: erst nach dem Merker-Stand, wie in _mini_melden()
        koerper, koerper_voll = vorzeile + "\n" + koerper, vorzeile + "\n" + koerper_voll
    try:
        weg = _meldeweg(ordner)
        ziel_info = _melde_ziel(ordner, cwd)
        kommentar_weg = ziel_info[1] == "Lesefehler" or _kommentar_meldeweg(ordner, weg, ziel_info[0])
        if h20 and weg == "worker" and ziel_info[1] not in (*ZIEL_VOR_WORKER, "Lesefehler"):
            kommentar_weg = False  # Der Worker-Bericht hat das eigene Ticket als vorgesehenes Ziel.
        weg_fehler = None
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        weg, weg_fehler = None, "Meldeweg nicht lesbar: %s" % exc
        kommentar_weg = False
    # Erst nach der Zielwahl ist klar, ob ueberhaupt ein Orca-Starter benoetigt wird.
    worker = weg == "worker" and not kommentar_weg
    if not kommentar_weg and not weg_fehler and starter is None and starter_grund is None and not (h20 and worker):
        zeile = "kein Starter: — Formfehler-Meldung nicht gesendet (%s: %s)" % (marke, grund)
        if protokoll:
            _protokoll_zeile(zeile)
        return (None if h20 else False), zeile
    ziel_fehler = ziel_info[2] if not weg_fehler and ziel_info[1] == "Lesefehler" else None
    if h20 and (ziel_fehler or (not worker and not kommentar_weg)):
        # Eigener Beleg/Ersatz ist nicht der Kommentar ans Ziel; ein spaeter lesbares Eltern
        # bekommt seinen eigenen Versand, ohne den Ersatz erneut zu schreiben.
        merk_komm = merk[:-len(".json")] + ".ff-ersatz.json"
    orca_noetig = not worker and not kommentar_weg and starter is not None and not weg_fehler
    orca_stand = _merk_lesen(merk_orca) or ""
    komm_stand = _merk_lesen(merk_komm) or ""
    kommentar_ziel = not weg_fehler and not ziel_fehler and (worker or kommentar_weg)
    if h20 and ((orca_noetig and orca_stand == "ungewiss:" + stand)
                or (kommentar_ziel and komm_stand == "ungewiss:" + stand)):
        zeile = "Formfehler-Meldung: Zustellung ungewiss; Versuch gemerkt, kein zweiter Versand"
        if protokoll:
            _protokoll_zeile(zeile)
        return None, zeile
    orca_fertig = orca_stand == stand
    komm_fertig = komm_stand == stand
    ziel_erreicht = (not ziel_fehler
                     and (orca_fertig if orca_noetig else komm_fertig if worker or kommentar_weg else False))
    if komm_fertig and (orca_fertig or not orca_noetig) and not weg_fehler and (not h20 or ziel_erreicht):
        zeile = "Formfehler-Meldung (%s) schon zugestellt, kein zweiter Versand" % marke
        if protokoll:
            _protokoll_zeile(zeile)
        return True, zeile
    merker_fehler = ""
    ungewiss = False
    if worker:
        orca = "nicht gesendet (Meldeweg worker, der Kommentar ist der Bericht)"
    elif kommentar_weg:
        orca = "nicht gesendet (Meldeweg kommentar, der Kommentar am ermittelten Ziel ist der Bericht)"
    elif not orca_noetig:
        orca = "nicht gesendet (%s)" % (weg_fehler or starter_grund)
    elif orca_fertig:
        orca = "schon gesendet"
    else:
        fehler = _orca_senden(starter, betreff, koerper)
        if fehler is None or (h20 and fehler == ORCA_UNGEWISS):
            ungewiss = fehler == ORCA_UNGEWISS
            orca = "Zustellung ungewiss" if ungewiss else "gesendet"
            orca_fertig = not ungewiss
            if not _merk_schreiben(os.path.dirname(merk_orca), merk_orca,
                                   "ungewiss:" + stand if ungewiss else stand):
                merker_fehler += " | Orca-Merker nicht geschrieben (Doppelsendung moeglich)"
        else:
            orca = "NICHT gesendet (%s)" % fehler
    if komm_fertig:
        kommentar = "schon geschrieben"
    elif h20 and komm_stand == "ungewiss:" + stand:
        kommentar = "Ersatz-Zustellung ungewiss, kein zweiter Ersatz-Kommentar"
    else:
        if kommentar_weg:                                # Uebergabe ans ermittelte Ziel, Lesefehler ans eigene Ticket
            kommentar, hinweis = _uebergabe_kommentar(
                ordner, cwd, marke + " FORMFEHLER", betreff, koerper_voll,
                "Bericht mit Formfehler (%s)" % grund, ziel_info)
            if hinweis:
                merker_fehler += " | %s" % hinweis
        else:
            kommentar = _ticket_kommentar(ordner, cwd, betreff, koerper_voll,
                                          kopf="WARNUNG: Bericht mit Formfehler (%s)" % grund)
        if kommentar == "geschrieben" or (h20 and kommentar == KOMMENTAR_UNGEWISS):
            komm_fertig = kommentar == "geschrieben"
            ungewiss = ungewiss or (kommentar_ziel and kommentar == KOMMENTAR_UNGEWISS)
            if not _merk_schreiben(os.path.dirname(merk_komm), merk_komm,
                                   stand if komm_fertig else "ungewiss:" + stand):
                merker_fehler += " | Kommentar-Merker nicht geschrieben (Doppelsendung moeglich)"
    ok = orca_fertig or komm_fertig
    if h20:
        ok = (not weg_fehler and not ziel_fehler
              and (orca_fertig if orca_noetig else komm_fertig if worker or kommentar_weg else False))
        if ungewiss:
            ok = None
    zeile = "Formfehler-Meldung %s (%s): %s | Orca: %s | Kommentar am Ticket: %s%s" % (
        "Zustellung ungewiss" if ok is None else "zugestellt" if ok else "NICHT ZUGESTELLT",
        marke, grund, orca, kommentar, merker_fehler)
    if protokoll:
        _protokoll_zeile(_einzeilig(zeile))
    return ok, _einzeilig(zeile)


def _protokoll_zeile(inhalt):
    """Eine Zeile im Hook-Protokoll (stderr), nicht in stdout - der Stop-Hook traegt sonst Text in den Zug, und
    die Marken-Pruefung der Legacy-Ordner bleibt unveraendert (test_ruhe)."""
    sys.stderr.write(inhalt + "\n")
    sys.stderr.flush()


def _sitzung(daten):
    session = daten.get("session_id")
    return session if isinstance(session, str) else ""


def _sperre_loesen(daten, cwd):
    """Ein Zug-Ende ohne `stop_hook_active` beginnt eine neue Kette: die Fehler-Sperre der vorigen verfaellt,
    sonst bliebe eine spaetere neue Meldung liegen, wenn ihr erst ein Marken-Block vorausgeht."""
    try:
        merk = _meldung_merk_pfad(_sitzung(daten), cwd)
        if (_merk_lesen(merk) or "").startswith(MELDUNG_SPERRE):
            _merk_schreiben_oder_melden(merk, "frei")
    except Exception as exc:                             # Systemgrenze: die Marken-Pruefung laeuft weiter
        _protokoll_zeile("Meldungs-Sperre nicht geloest: %s: %s" % (type(exc).__name__, exc))


def _bericht_melden(daten, cwd, marke, text):
    """Sendet die Meldung und schreibt ihre Folge (Log-Zeile oder Block-Text) auf die Ausgabe."""
    zweiter = daten.get("stop_hook_active") is True
    ergebnis = _mini_melden(cwd, _sitzung(daten), marke, text, zweiter, daten.get("ks_nachgereicht"),
                            partial(_oben_zurueck, daten))
    if ergebnis is None:
        return
    art, inhalt = ergebnis
    if art == "zeile":
        _protokoll_zeile(inhalt)
        return
    _bericht_fehler_ausgeben(daten, inhalt)


def _bericht_fehler_ausgeben(daten, inhalt):
    """Ein in diesem Durchlauf gescheiterter Versuch ist immer laut: Block; im zweiten Durchlauf kein erneuter
    Block (sonst Schleife), sondern die Zeile im Hook-Protokoll."""
    if daten.get("stop_hook_active") is True:
        _protokoll_zeile(inhalt)
        return
    _bericht_json({"decision": "block", "reason": inhalt})


def _bericht_hook_fehler(daten, cwd, marke, text, exc):
    """Unerwarteter Fehler im Versandweg: derselbe Ausweg wie beim gescheiterten Versand (Kommentar am Ticket).
    Auch der Ausweg selbst darf den Grund nicht verschlucken."""
    grund = _einzeilig("Hook-Fehler %s: %s" % (type(exc).__name__, exc))
    try:
        ordner = _auftrag_ordner(cwd)
        merk = _meldung_merk_pfad(_sitzung(daten), cwd)
        if (_merk_lesen(merk) or "").startswith(MELDUNG_SPERRE):       # in dieser Kette schon kommentiert
            inhalt = "Meldung an Planer nicht gesendet: %s; Kommentar am Ticket steht schon" % grund
        else:
            inhalt = _versand_gescheitert(ordner, cwd, merk, *_meldung_teile(ordner, cwd, marke, text), grund)
    except Exception as zweit:
        inhalt = _einzeilig("Meldung an Planer nicht gesendet: %s; Kommentar am Ticket: nicht geschrieben (%s: %s)"
                            % (grund, type(zweit).__name__, zweit))
    _oben_zurueck(daten)
    _bericht_fehler_ausgeben(daten, inhalt)


def _einzeilig(text):
    return " ".join(text.split())


def _meldung_teile(ordner, cwd, marke, text, voll=False, ohne_vorzeile=False):
    """(Betreff, Koerper) der Meldung. `voll=True` (Meldeweg `kommentar`, GL-31): voller Bericht ohne
    Kuerzung auf MELDUNG_ZEICHEN (die Grenze gilt nur fuer Orca-Nachrichten). `ohne_vorzeile`: Fassung fuer
    den Merker gegen Doppelversand (W17-1)."""
    nr = _ticket_nr(ordner, cwd)
    koerper = text.strip() if voll else text.strip()[:MELDUNG_ZEICHEN]
    if marke == "FERTIG":
        vorzeile = None if ohne_vorzeile else (_HOOK.get() or {}).get("vorzeile")  # W17-1: Ausfall steht vorn
        ergebnis = _bericht_feld(text, "Ergebnis")
        befunde = _bericht_feld(text, "Befunde")
        belege = _beleg_eintraege(_bericht_feld(text, "Belege"))
        gueltig = [_beleg_gueltig(cwd, b) for b in belege]
        if not any(gueltig):
            raise ValueError("FERTIG: kein dauerhafter Beleg")

        def bauen(mit_befunden=False):
            aus = "Ergebnis: %s\nBelege: %s" % (ergebnis, ", ".join(belege))
            if vorzeile:
                aus = vorzeile + "\n" + aus
            return aus + ("\nBefunde: " + befunde if mit_befunden else "")

        koerper = bauen(True)
        if len(koerper) > MELDUNG_ZEICHEN and not voll:
            # Befunde entfallen zuerst; jede Kuerzung bleibt sichtbar.
            ergebnis += "…"
            koerper = bauen()
            if len(koerper) > MELDUNG_ZEICHEN:
                platz = MELDUNG_ZEICHEN - len(bauen()) + len(ergebnis)
                ergebnis = ergebnis[:max(0, platz - 1)] + "…"
                koerper = bauen()
            while len(koerper) > MELDUNG_ZEICHEN and len(belege) > 1:
                ungueltig = [i for i, g in enumerate(gueltig) if not g]
                i = ungueltig[-1] if ungueltig else len(belege) - 1
                belege.pop(i)
                gueltig.pop(i)
                koerper = bauen()
    return "%s ticket-%s%s" % (marke, nr or "?", MELDUNG_KEINE_ANTWORT), koerper


def _bericht_feld(text, name):
    """Pflichtfeld, kein Rueckfall auf den alten Fliesstext."""
    zeilen = text.splitlines()
    for i, zeile in enumerate(zeilen):
        m = re.match(r"%s:[ \t]*(.*)$" % name, zeile)
        if m:
            break
    else:
        raise ValueError("FERTIG: Pflichtzeile %s: fehlt" % name)
    teile = [m.group(1).strip()] if m.group(1).strip() else []
    for folge in (zeilen[i + 1:] if name == "Belege" else []):           # Liste in Folgezeilen; Ende: Leerzeile, Nicht-Listenzeile, naechstes Feld
        punkt = re.match(r"\s*[-*+][ \t]+(\S.*?)\s*$", folge)
        if punkt is None:
            break
        teile.append(punkt.group(1))
    return "; ".join(teile)


def _beleg_eintraege(text):
    return [b.strip("`<>\"'()[]") for b in re.split(r"[\s,;]+", text) if b]


def _beleg_gueltig(cwd, beleg):
    kontext = _HOOK.get()
    if kontext is not None and beleg in kontext["beleg_unbestaetigt"]:
        return False
    return (kontext["beleg"] if kontext is not None else _beleg_pruefen)(cwd, beleg)


def _beleg_pruefen(cwd, beleg):
    """Nur dauerhafte GitHub-Verweise oder lokal bestaetigte origin/main-Dateien; kein Netz.

    cat-file: 3 s wie GH_SEKUNDEN/ORCA_SEKUNDEN; Fehler/Timeout = nicht bestaetigt,
    damit blockt _bericht sichtbar. Der lokale Abrufstand entscheidet.
    """
    if re.fullmatch(r"https://github\.com/[^/\s]+/[^/\s]+/(?:issues|pull)/[0-9]+(?:#issuecomment-[0-9]+)?", beleg):
        return True
    blob = re.fullmatch(r"https://github\.com/[^/\s]+/[^/\s]+/blob/[^/]+/(.+)", beleg)
    if beleg.startswith("https://") and blob is None:
        return False
    pfad = blob.group(1) if blob else beleg
    teile = pfad.replace("\\", "/").split("/")
    if (pfad.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", pfad)
            or any(t.lower() in ("_runtime", "tmp", "temp", "..") for t in teile)
            or not pfad or ":" in pfad):
        return False
    # -e allein akzeptiert auch Baeume; ein Beleg muss eine Datei (blob) sein.
    folge = _HOOK.get()["beleg_folge"] if _HOOK.get() is not None else 3
    typ = _git(cwd, "cat-file", "-t", "origin/main:" + pfad, timeout=_zeit(GH_SEKUNDEN, folge))
    return typ is not None and typ.strip() == "blob"


def _versand_gescheitert(ordner, cwd, merk, betreff, koerper, fehler):
    """Kommentar am eigenen Ticket; die Sperre wird nur gemerkt, wenn er steht. Rueckgabe: der laute Text."""
    kommentar = _ticket_kommentar(ordner, cwd, betreff, koerper, fehler)
    if kommentar == "geschrieben":
        _merk_schreiben_oder_melden(merk, MELDUNG_SPERRE + fehler)
    return _einzeilig("Meldung an Planer nicht gesendet: %s — Planer nicht erreichbar; Meldung als Kommentar am "
                      "Ticket: %s" % (fehler, kommentar))


def _mini_melden(cwd, session, marke, text, zweiter, nachgereicht=None, wieder=lambda: None):
    """E7.10c: Meldung an den Mini. Rueckgabe (art, inhalt) oder None (schon gesendet):
      ("zeile", text)   eine Zeile ohne Block (Legacy ohne Eltern/Kommentar-Ziel/`Starter:`; Fehlersperre)
      ("fehler", text)  der Versand scheiterte in diesem Durchlauf
    Die Sperre gilt je Sitzung und Ergebnis: steht nach einem Fehlschlag der Kommentar, wird im zweiten
    Durchlauf (`zweiter`) weder gesendet noch kommentiert, auch nicht bei neuem Text.
    Grenzen: Body erste MELDUNG_ZEICHEN Zeichen (Plan), Versand ORCA_SEKUNDEN, Ausweg-Kommentar GH_SEKUNDEN.
    Jeder Fehler wird gemeldet, nie still (Kern: keine Pflaster, niemals still).
    `wieder` wird gerufen, wenn Zustellung oder Abschluss-Stand sicher gescheitert sind."""
    ordner = _auftrag_ordner(cwd)
    starter, grund = _starter(ordner)
    betreff, koerper = _meldung_teile(ordner, cwd, marke, text)
    merk = _meldung_merk_pfad(session, cwd)
    gemerkt = _merk_lesen(merk) or ""
    if zweiter and gemerkt.startswith(MELDUNG_SPERRE):
        return "zeile", _einzeilig("Meldung an Planer nicht gesendet: %s — Planer nicht erreichbar; Kommentar am "
                                   "Ticket steht schon, kein zweiter Versuch" % gemerkt[len(MELDUNG_SPERRE):])
    # Merker ohne Ausfall-Vorzeile: ein wechselnder Ausfall darf keinen zweiten Versand ausloesen.
    fuer_merker = _meldung_teile(ordner, cwd, marke, text, ohne_vorzeile=True)[1]
    stand = hashlib.sha256((betreff + "\n" + fuer_merker).encode("utf-8")).hexdigest()
    if gemerkt == stand:                         # derselbe Bericht war schon beim Mini
        return _abschluss_stand(ordner, cwd, merk, text, nachgereicht, wieder) if marke == "FERTIG" else None
    try:
        weg = _meldeweg(ordner)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        wieder()
        return "fehler", _versand_gescheitert(
            ordner, cwd, merk, betreff, koerper, "Meldeweg nicht lesbar: %s" % exc)
    ziel_info = _melde_ziel(ordner, cwd)
    ziel, quelle, ziel_hinweis = ziel_info
    if quelle == "Lesefehler":
        wieder()
        if not zweiter:
            return "fehler", ziel_hinweis
        return "fehler", _versand_gescheitert(ordner, cwd, merk, betreff, koerper, ziel_hinweis)
    # Belegte Fuehrung geht vor dem alten Worker-Belegweg.
    worker = weg == "worker" and quelle not in ZIEL_VOR_WORKER
    kommentar_weg = not worker and _kommentar_meldeweg(ordner, weg, ziel)
    if not kommentar_weg and starter is None:
        if grund is None:  # Kein Eltern und kein lokaler Kommentar-Weg: Legacy wie bisher.
            return "zeile", "kein Starter: — Meldung nicht gesendet"
        wieder()
        return "fehler", _versand_gescheitert(ordner, cwd, merk, betreff, koerper, grund)
    hinweis = None
    if kommentar_weg:
        # Voller Bericht ans ermittelte Ziel; Repo-Name wird innerhalb des Hooks geteilt.
        _, voll = _meldung_teile(ordner, cwd, marke, text, voll=True)
        kurz = (_bericht_feld(text, "Ergebnis") if marke == "FERTIG" else text.strip().partition(":")[2])
        status, hinweis = _uebergabe_kommentar(ordner, cwd, marke, betreff, voll, kurz, ziel_info)
        if status != "geschrieben":
            if status != KOMMENTAR_UNGEWISS:
                wieder()
            return "fehler", _versand_gescheitert(
                ordner, cwd, merk, betreff, koerper, "Übergabe-Kommentar %s" % status)
    elif worker:
        kommentar = _ticket_kommentar(
            ordner, cwd, betreff, koerper, kopf="Meldung als Worker-Bericht an den Planer (Beleg-Kopie)")
        if kommentar != "geschrieben":
            if kommentar != KOMMENTAR_UNGEWISS:
                wieder()
            return "fehler", "Worker-Bericht: Beleg-Kopie %s" % kommentar
    else:
        fehler = _orca_senden(starter, betreff, koerper)
        if fehler is not None:
            if fehler != ORCA_UNGEWISS:
                wieder()
            return "fehler", _versand_gescheitert(ordner, cwd, merk, betreff, koerper, fehler)
    rueck = None
    if not _merk_schreiben(os.path.dirname(merk), merk, stand):
        if weg == "kommentar":
            rueck = "zeile", "Übergabe-Kommentar geschrieben, Merker nicht geschrieben (Doppelkommentar möglich)"
        elif worker:
            rueck = "zeile", "Worker-Beleg geschrieben, Merker nicht geschrieben (Doppelkommentar möglich)"
        else:
            rueck = "zeile", "Meldung an Planer gesendet, Merker nicht geschrieben (Doppelsendung möglich)"
    elif hinweis:
        rueck = "zeile", "Meldung als Kommentar am Ticket #%s geschrieben, %s" % (ziel or _ticket_nr(ordner, cwd), hinweis)
    if marke != "FERTIG":
        return rueck
    auto = _abschluss_stand(ordner, cwd, merk, text, nachgereicht, wieder)   # #5107 E1: erst nach Zustellung
    if auto is None or rueck is None:
        return auto or rueck
    return ("fehler" if "fehler" in (auto[0], rueck[0]) else "zeile"), rueck[1] + " | " + auto[1]


# --- #5107 E1: Auto-Stand bei FERTIG -----------------------------------------------------------------------------
# Kopf und Quellzeile des Abschluss-Stands am eigenen Ticket; die Gegenprobe (`schliessen_gegenprobe`) und die
# Wartet-Marke (`wartet_marke.ist_auto_stand`) erkennen ihn nur an genau dieser Form (Vertragstest test_5107_t15).
AUTO_STAND_KOPF = "## Stand %s (ticket-%s) — fertig gemeldet"
AUTO_STAND_QUELLE = "Quelle: FERTIG-Meldung (nachzug)"
# AB-1: Wert 65536 Zeichen; Quelle: Bauplan AB-1 (Laengengrenze eines GitHub-Kommentars); Folge: passt Stand samt
# Bilanz und Sitzungs-Endmarke nicht hinein, geht der Stand ohne Bilanz mit Hinweiszeile hinaus, nichts wird gekuerzt.
# Gezaehlt wird mit `ticket_sitzung._github_text_laenge()` (UTF-16-Einheiten, je LF eine Reserve-Einheit).
KOMMENTAR_OBERGRENZE = 65536
BILANZ_FEHLT = "Bilanz: fehlt hier, %d Zeichen, eigene Obergrenze %d"
# Zeilen, die der Bericht der Sitzung selbst traegt und die wörtlich in den Auto-Stand gehen: die Gegenprobe prueft
# sie (Geklaert/Erledigt klaeren Anker und Luecke, Offen/Als Naechstes muessen S3/S4 sehen koennen, R3-H2).
_UEBERNAHME = re.compile(r"^(?:Geklärt|Erledigt|Offen|Als Nächstes):")
_FOLGE = re.compile(r"^\s+\S|^\s*[-*+][ \t]+\S")


def _uebernommene_zeilen(text, namen):
    """Zeilen des Berichts, die mit einem der `namen` (`Geklärt:`...) beginnen, wörtlich; bei `Offen:`/`Als Nächstes:`
    samt eingerueckten oder Listen-Folgezeilen (sonst saehe die Gegenprobe nur den Kopf)."""
    zeilen, aus = text.replace("\r\n", "\n").split("\n"), []
    i = 0
    while i < len(zeilen):
        z = zeilen[i].rstrip()
        m = _UEBERNAHME.match(z)
        if m and m.group(0)[:-1] in namen:
            aus.append(z)
            while m.group(0) in ("Offen:", "Als Nächstes:") and i + 1 < len(zeilen) and _FOLGE.match(zeilen[i + 1]):
                i += 1
                aus.append(zeilen[i].rstrip())
        i += 1
    return aus


def _ohne_surrogate(text):
    """(Text, Zahl der ersetzten Zeichen): einzelne Surrogate lassen sich nicht als UTF-8 schreiben und stehen
    danach sichtbar als `\\udXXX` da. Gueltiger Text bleibt zeichengleich."""
    return re.subn("[\ud800-\udfff]", lambda m: "\\u%04x" % ord(m.group(0)), text)


def _surrogate_melden(anzahl):
    if anzahl:
        sys.stderr.write("Surrogat-Zeichen ersetzt: %d (als \\udXXX in Kommentar und Merker)\n" % anzahl)
        sys.stderr.flush()


def _abschluss_stand_text(ordner, cwd, text):
    """Kommentartext des Auto-Stands aus dem FERTIG-Bericht, darunter der ganze Bericht als Bilanz (AB-1); ueber
    `KOMMENTAR_OBERGRENZE` nur der Stand mit Hinweiszeile. ValueError bei fehlender Ticket-Nummer/Pflichtzeile."""
    import absender_vormerkung
    import wartet_marke
    from ticket_sitzung import _github_text_laenge  # eine Quelle fuer die GitHub-Laenge; Import ca. 0,12 s
    nr = _ticket_nr(ordner, cwd)
    if not nr:
        raise ValueError("keine Ticket-Nummer erkennbar")
    text = _ohne_surrogate(text)[0]
    belege = _beleg_eintraege(_bericht_feld(text, "Belege"))
    zeilen = [AUTO_STAND_KOPF % (datetime.date.today().isoformat(), nr), AUTO_STAND_QUELLE,
              "Fertig: " + _bericht_feld(text, "Ergebnis"),
              "Belege: " + ", ".join(belege),
              "Befunde: " + _bericht_feld(text, "Befunde")]
    zeilen += _uebernommene_zeilen(text, ("Geklärt", "Erledigt", "Offen", "Als Nächstes"))
    zeilen.append("Wartet auf Hans: Nichts")
    stand = "\n".join(zeilen)
    voll = wartet_marke.bilanz_anhaengen(stand, nr, text)
    laenge = _github_text_laenge(voll + absender_vormerkung.sitzungsmarke())
    if laenge <= KOMMENTAR_OBERGRENZE:
        return voll
    return stand + "\n" + BILANZ_FEHLT % (laenge, KOMMENTAR_OBERGRENZE)


def _abschluss_schluessel(koerper, text):
    """Merker gegen Doppel-Kommentare ueber Stand UND Bilanz, auch wenn die Bilanz nicht in den Kommentar passt."""
    inhalt = koerper + "\n" + _ohne_surrogate(text)[0].replace("\r\n", "\n")
    return hashlib.sha256(inhalt.encode("utf-8")).hexdigest()


def _abschluss_gemerkt(merk_auto, koerper, text):
    """Der Merker traegt den Schluessel aus Stand und Bilanz, nach einer nachgereichten Marke auch den der
    nachgereichten Antwort allein: ihr fehlt beim Wiederholen der obere Text, sie ist trotzdem nicht neu."""
    gemerkt = (_merk_lesen(merk_auto) or "").split()
    return _abschluss_schluessel(koerper, text) in gemerkt or _abschluss_schluessel("", text) in gemerkt


def _abschluss_stand(ordner, cwd, merk, text, nachgereicht=None, wieder=lambda: None):
    """Schreibt den Auto-Stand ans EIGENE Ticket (ein gh-Schreibaufruf, `GH_SEKUNDEN` in der Hook-Frist). Nur FERTIG,
    nur nach erfolgreicher Zustellung. Rueckgabe None (geschrieben oder schon da) oder ("fehler", Satz) — laut, nie
    still; ohne Stand bleibt die Gegenprobe bei S5 (fail-closed). Merker gegen Doppel: je Bericht-Hash eine Datei;
    nach ungewisser Zustellung kein zweiter Versuch (sonst Doppelkommentar)."""
    try:
        koerper = _abschluss_stand_text(ordner, cwd, text)
    except Exception as exc:  # AB-2: nach der Zustellung darf auch ein Importfehler nicht "nicht gesendet" melden
        ursache = exc if isinstance(exc, ValueError) else "%s: %s" % (type(exc).__name__, exc)
        wieder()
        return "fehler", "FERTIG zugestellt, aber Abschluss-Stand am Ticket nicht geschrieben (%s); Gegenprobe bleibt S5" % ursache
    merk_auto = merk[:-len(".meldung.json")] + ".autostand.json"
    schluessel = _abschluss_schluessel(koerper, text)
    if _abschluss_gemerkt(merk_auto, koerper, text):
        return None
    if isinstance(nachgereicht, str):
        schluessel += " " + _abschluss_schluessel("", nachgereicht)
    _surrogate_melden(_ohne_surrogate(text)[1])
    status = _ticket_kommentar(ordner, cwd, "", koerper, kopf="")
    import wartet_marke
    zu_lang = wartet_marke.bilanz_abtrennen(koerper)[1] is None
    if status == "geschrieben" or status == KOMMENTAR_UNGEWISS:
        gemerkt = _merk_schreiben(os.path.dirname(merk_auto), merk_auto, schluessel)
        if status == KOMMENTAR_UNGEWISS:
            return "fehler", ("FERTIG zugestellt, Abschluss-Stand am Ticket: %s; `gh issue view` prüfen, bei Fehlen "
                              "den Stand von Hand nachtragen, sonst bleibt die Gegenprobe S5" % status)
        if zu_lang:
            return "fehler", ("Abschluss-Stand ohne Bilanz geschrieben: über der Obergrenze %d Zeichen, nichts gekürzt; "
                              "die Bilanz steht nur im Chat%s" % (KOMMENTAR_OBERGRENZE,
                              "" if gemerkt else "; Merker nicht geschrieben (Doppelkommentar möglich)"))
        if not gemerkt:
            return "zeile", "Abschluss-Stand geschrieben, Merker nicht geschrieben (Doppelkommentar möglich)"
        return None
    wieder()
    return "fehler", ("FERTIG zugestellt, aber Abschluss-Stand am Ticket %s; Gegenprobe bleibt S5 "
                      "(Stand von Hand nachtragen: Kopf `%s` + Zeile `%s`)" % (status, AUTO_STAND_KOPF % ("<Datum>", "<nr>"),
                                                                              AUTO_STAND_QUELLE))


def _merk_schreiben_oder_melden(merk, stand):
    """Schreibt die Fehler-Sperre (Kommentar steht) oder loest sie. Scheitert das Merken, ist die Doppelsendung
    moeglich - das steht als Zeile im Hook-Protokoll."""
    if not _merk_schreiben(os.path.dirname(merk), merk, stand):
        sys.stderr.write("Meldung behandelt, Merker nicht geschrieben (Doppelsendung möglich)\n")
        sys.stderr.flush()


def _steuertext(text):
    """Steuerbereich nach dem letzten Erster-Schritt-Kopf; Ziel/Issue-Text bleibt Daten.

    Alte Kurz-Auftraege ohne diesen Kopf bestehen nur aus Steuertext.
    Gleiche Grenze wie meldeweg_setzen in orca_ticket.py.
    """
    return text.replace("\r\n", "\n").rpartition("## Erster Schritt\n")[2]


def _planer_steuerstellen(text):
    """(Zeilenindex, Steuerzeile) ausserhalb Zitaten/Fences, plus offener Fence.
    Leser und Schreiber teilen dieselbe Grammatik, auch beim Entfernen.
    """
    zeilen, fence = [], None
    for index, zeile in enumerate(text.splitlines()):
        treffer = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", zeile)
        if fence is not None:
            if treffer and treffer[1][0] == fence[0] and len(treffer[1]) >= fence[1] and not treffer[2].strip():
                fence = None
            continue
        if treffer:
            if treffer[1][0] != "`" or "`" not in treffer[2]:
                fence = (treffer[1][0], len(treffer[1]))
            continue
        if re.match(r"^Planer:[ \t]*#", zeile):
            zeilen.append((index, zeile))
    return zeilen, fence is not None


def _planer_steuerzeilen(text):
    stellen, offen = _planer_steuerstellen(text)
    return [zeile for _, zeile in stellen], offen


def planer_steuerzeilen_entfernen(text, *, leerzeile_danach=False):
    """Nur echte Steuerzeilen entfernen; Beispiele und uebriger Text bleiben unveraendert."""
    stellen, _ = _planer_steuerstellen(text)
    indizes = {index for index, _ in stellen}
    zeilen = text.splitlines(keepends=True)
    if leerzeile_danach:
        indizes.update(index + 1 for index, _ in stellen
                       if index + 1 < len(zeilen) and not zeilen[index + 1].strip())
    return "".join(z for index, z in enumerate(zeilen) if index not in indizes)


def planer_lesen(text):
    """Gemeinsamer reiner V-1/V-7-Leser: (Nummer, Grund); (None, None) heisst fehlt.
    Nur genau eine nicht eingerueckte Zeile `Planer: #<positive Zahl>` gilt.
    """
    zeilen, _ = _planer_steuerzeilen(text)
    if not zeilen:
        return None, None
    if len(zeilen) != 1:
        return None, "mehrfache Planer-Zeile (%s)" % len(zeilen)
    treffer = re.fullmatch(r"Planer:[ \t]*#([0-9]+)[ \t]*", zeilen[0])
    if treffer is None or not treffer[1].lstrip("0"):
        return None, "ungueltige Planer-Zeile: %s" % zeilen[0]
    return treffer[1].lstrip("0"), None


def _meldeweg(ordner):
    """Lokale Transport-Wahl ohne Netz; ein belegtes Planer-/Eltern-Ziel erzwingt den Kommentar."""
    if ordner is None:
        return None
    try:
        text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    zeilen = [z[len("Meldeweg:"):].strip() for z in _steuertext(text).splitlines() if z.startswith("Meldeweg:")]
    if not zeilen:
        return "kommentar" if _kommentar_meldeweg(ordner, None) else None
    if zeilen[-1] not in ("worker", "kommentar"):    # worker: Altbestand; kommentar: GL-31 Fern-Sitzung
        raise ValueError("unbekannter Meldeweg: %s" % zeilen[-1])
    return zeilen[-1]


def _kommentar_meldeweg(ordner, weg, eltern=None):
    """Eltern als uebergebener Wert erzwingt die Uebergabe, sonst gilt die lokale Wahl.
    Ohne eltern bleibt der Konsument der Nachfolge-Bitte in orca_ticket unveraendert.
    """
    return eltern is not None or weg == "kommentar" or _starter_ticket(ordner) is not None


def _starter_ticket(ordner):
    """Nummer aus der Zeile `Starter-Ticket: #<nr>` der Auftrag.md (Steuertext, juengste Zeile), sonst None.
    Eine Regex-Zeile wie `ticket_sitzung._wieder_starter_zeile` (nicht importiert: `ticket_sitzung` ist gross
    und laedt `nachzug` selbst nach)."""
    if ordner is None:
        return None
    try:
        text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    zeilen = [z for z in _steuertext(text).splitlines() if z.startswith("Starter-Ticket:")]
    treffer = re.fullmatch(r"Starter-Ticket: #([0-9]+)\s*", zeilen[-1]) if zeilen else None
    return treffer.group(1) if treffer else None


def _uebergabe_kurz(kurz):
    """Kurztext der Uebergabe-Kopfzeile: sichtbar gekuerzt auf UEBERGABE_KOPF_ZEICHEN (inkl. „…“, damit der
    Vermerk innerhalb der Herzschlag-Vorschau bleibt); nie still geschnitten (Kern „keine stillen Limits“)."""
    einzeilig = _einzeilig(kurz)
    if len(einzeilig) <= UEBERGABE_KOPF_ZEICHEN:
        return einzeilig
    return einzeilig[:UEBERGABE_KOPF_ZEICHEN - 1] + "…"


def _uebergabe_kopf(eigene_nr, ziel_nr, marke, kurz):
    """Erste Zeile der Uebergabe an das ermittelte Ziel (Planer, sonst Starter/Eltern).
    Der Herzschlag stellt an laufende Sitzungen zu (Uebergabe zwischen Tickets, AGENTS.md)."""
    return "Übergabe von ticket-%s (%s) an ticket-%s: %s — %s" % (
        eigene_nr, socket.gethostname(), ziel_nr, marke, _uebergabe_kurz(kurz))


def planer_melde_ziel(ordner, cwd, lesen=None):
    """Gemeinsame Planer-Quellenfolge fuer Hook und Selbstmeldung.

    (None, None, None) bedeutet: kein Planer, Altweg weiterverwenden.
    Lokale Dateifehler bleiben Ausnahmen (Selbstmeldung behaelt dafuer Orca);
    defekte Angaben und GitHub-Lesefehler ergeben explizit Lesefehler ohne Rueckfall.
    `lesen(nummer, feld)` ist die gh-Grenze; ohne Vorgabe gilt die Hook-Restfrist.
    """
    if ordner is None or _rolle(cwd) in ROLLEN_DELEGATOR:
        return None, None, None
    try:
        text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        text = ""
    planer, grund = planer_lesen(_steuertext(text))
    nr = _ticket_nr(ordner, cwd)
    if planer is not None and nr is not None and int(planer) == int(nr):
        grund = f"Ticket #{nr} ist sein eigener Planer"
    if grund:
        return None, "Lesefehler", f"Planer-Zeile nicht lesbar: {grund}"
    if planer is not None:
        return planer, "Planer (örtlich)", None
    if nr is None:
        return None, None, None
    try:
        if lesen is None:
            import welle_merge as wm
            gh = wm._gh_befehl()
            def lesen(nummer, feld):
                p = subprocess.run([*gh, "issue", "view", nummer, "--repo", _bau_repo(gh, cwd), "--json", feld],
                                   cwd=str(cwd), check=False, capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", stdin=subprocess.DEVNULL,
                                   timeout=_zeit(ELTERN_SEKUNDEN, 1), **verborgen_kwargs())
                if p.returncode != 0:
                    raise ValueError("GitHub-%s-Lesung Exit %s: %s" % (feld, p.returncode, p.stdout[:200]))
                return json.loads(p.stdout)
        def feld_lesen(nummer, feld):
            daten = lesen(nummer, feld)
            if not isinstance(daten, dict) or not isinstance(daten.get(feld), str):
                raise ValueError("ungueltige GitHub-%s-Antwort" % feld)
            return daten[feld]
        planer, grund = planer_lesen(feld_lesen(nr, "body"))
        if grund:
            raise ValueError(grund)
        if planer is not None:
            if int(planer) == int(nr):
                raise ValueError(f"Ticket #{nr} ist sein eigener Planer")
            zustand = feld_lesen(planer, "state")
            if zustand != "OPEN":
                raise ValueError("Planer #%s geschlossen" % planer if zustand == "CLOSED" else
                                 "ungueltiger Planer-Zustand: %s" % zustand)
            return planer, "Planer (GitHub)", None
    except (OSError, subprocess.SubprocessError, ValueError, ImportError, AttributeError) as exc:
        return None, "Lesefehler", f"Planer nicht lesbar ({type(exc).__name__}: {exc}), Meldung noch nicht zugestellt"
    return None, None, None


def _melde_ziel(ordner, cwd):
    """Planer vor Starter/Eltern, (Nummer, Quelle, Hinweis). Delegatoren behalten den Altweg.
    Oertlicher Steuertext vermeidet Netz; fehlende Zeile liest das eigene Issue nach.
    Jede gh-Lesung bleibt innerhalb ELTERN_SEKUNDEN und der gesamten Hook-Frist.
    """
    lesestelle = "Eltern-Ticket"
    try:
        lesestelle = "Planer"
        ziel_info = planer_melde_ziel(ordner, cwd)
        if ziel_info[1] is not None:
            return ziel_info
        lesestelle = "Eltern-Ticket"
        starter = _starter_ticket(ordner)
        if starter is not None:
            return starter, "Starter-Ticket", None
        nr = _ticket_nr(ordner, cwd)
        if nr is None:
            raise ValueError("keine Ticket-Nummer")
        import welle_merge as wm
        gh = wm._gh_befehl()
        repo = _bau_repo(gh, cwd)
        p = subprocess.run([*gh, "api", f"repos/{repo}/issues/{nr}/parent"],
                           cwd=str(cwd), check=False, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=_zeit(ELTERN_SEKUNDEN, 1), **verborgen_kwargs())
        antwort = json.loads(p.stdout)
        if p.returncode == 0 and type(antwort.get("number")) is int and antwort["number"] > 0 and antwort.get("state") in ("open", "closed"):
            ziel = str(antwort["number"])
            hinweis = f"Eltern #{ziel} geschlossen, kein Weckruf" if antwort["state"] == "closed" else None
            return ziel, "GitHub-Eltern", hinweis
        if p.returncode != 0 and antwort.get("status") == "404" and antwort.get("message") == "No parent issue found":
            return None, "kein GitHub-Eltern", None
        raise ValueError(f"ungueltige Eltern-Antwort (Exit {p.returncode}): {p.stdout[:200]}")
    except (OSError, subprocess.SubprocessError, ValueError, ImportError, AttributeError) as exc:
        return None, "Lesefehler", f"{lesestelle} nicht lesbar ({type(exc).__name__}: {exc}), Meldung noch nicht zugestellt"


def _uebergabe_kommentar(ordner, cwd, marke, betreff, koerper_voll, kurz, ziel_info=None):
    """Voller Bericht an den Planer, sonst Starter-Ticket/GitHub-Eltern.
    Lesefehler im zweiten Stop: eigenes Ticket mit lautem Hinweis, nie Starter.
    """
    eigene = _ticket_nr(ordner, cwd) or "?"
    ziel, quelle, hinweis = _melde_ziel(ordner, cwd) if ziel_info is None else ziel_info
    if quelle == "Lesefehler":
        status = _ticket_kommentar(ordner, cwd, betreff, koerper_voll, kopf=hinweis)
        return status, hinweis
    if ziel is not None:
        kopf = _uebergabe_kopf(eigene, ziel, marke, kurz)
        if hinweis:
            # Kurzfassung bleibt am Kopf-Ende; ihre sichtbare Kuerzung bleibt separat lesbar.
            kopf = kopf.replace(" — ", " — " + hinweis + " — ", 1)
        return _ticket_kommentar(ordner, cwd, betreff, koerper_voll, kopf=kopf, nr=ziel), hinweis
    hinweis = "kein Weckruf: Starter-Ticket unbekannt (Meldung steht am eigenen Ticket)"
    kopf = (f"Übergabe von ticket-{eigene} ({socket.gethostname()}) an den Starter: "
            f"{hinweis} — {marke} — {_uebergabe_kurz(kurz)}")
    return _ticket_kommentar(ordner, cwd, betreff, koerper_voll, kopf=kopf), hinweis


def _starter(ordner):
    """(Kennung, None) aus der Zeile `Starter: orca_session_id:<id>` der Auftrag.md; (None, None) wenn keine
    `Starter:`-Zeile dasteht (Legacy-Ordner); (None, Grund) wenn sie unbrauchbar ist."""
    if ordner is None:
        return None, None
    try:
        text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, None
    except (OSError, UnicodeDecodeError) as exc:
        return None, "Auftrag.md nicht lesbar (%s)" % exc
    zeilen = [z for z in _steuertext(text).splitlines() if z.startswith("Starter:")]
    if not zeilen:
        return None, None
    letzte = zeilen[-1]                      # genau eine Zeile; bei Altlasten gilt die juengste
    if not letzte.startswith(STARTER_PRAEFIX):
        return None, "Starter: ohne Kennung in Auftrag.md"
    kennung = letzte[len(STARTER_PRAEFIX):].strip()
    return (kennung, None) if kennung else (None, "Starter: ohne Kennung in Auftrag.md")


def _ticket_nr(ordner, cwd):
    """Ticket-Nummer ohne Git: Ordnername (Ticket-Ordner ist `<nr>` oder `<nr>-<kurz>`), sonst Ticket-Kopf der
    Auftrag.md. None bleibt None: der Betreff traegt dann `ticket-?`."""
    for quelle in ((ordner.name if ordner is not None else ""), Path(cwd).name):
        m = re.match(r"(\d+)(?:-|$)", quelle or "")
        if m:
            return m.group(1)
    if ordner is not None:
        try:
            m = re.search(r"^# Auftrag zu Ticket #(\d+):", (ordner / "Auftrag.md").read_text(encoding="utf-8"),
                          re.MULTILINE)
        except (OSError, UnicodeDecodeError):
            return None
        if m:
            return m.group(1)
    return None


def _orca_befehl():
    """Der `orca`-Aufruf; `KS_ORCA_BIN` ist die Test-Naht derselben Bauart wie `KS_GH_BIN` in `welle_merge`
    (ein Programmpfad ODER eine JSON-Liste), damit kein Test einen echten Versand ausloest. Fehlt sie, gilt
    `orca` aus dem PATH; steht `orca` dort nicht, meldet der Fehler das laut."""
    roh = (os.environ.get(ORCA_BIN_ENV) or "").strip()
    if not roh:
        return ["orca"]
    if roh.startswith("["):
        liste = json.loads(roh)
        if not isinstance(liste, list) or not liste or not all(isinstance(x, str) and x for x in liste):
            raise ValueError("%s ist keine nicht-leere JSON-Liste aus Texten" % ORCA_BIN_ENV)
        return liste
    return [roh]


def _orca_senden(starter, betreff, koerper):
    """`orca orchestration send` (Systemgrenze). None bei Erfolg, sonst der Grund als ein Satz."""
    try:
        befehl = [*_orca_befehl(), "orchestration", "send", "--to", "orca_session_id:" + starter,
                  "--subject", betreff, "--body", koerper]
        p = subprocess.run(befehl, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=_zeit(ORCA_SEKUNDEN, 2), **verborgen_kwargs())
    except FileNotFoundError:
        return "`orca` nicht gefunden"
    except subprocess.TimeoutExpired:
        return ORCA_UNGEWISS
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return "%s: %s" % (type(exc).__name__, exc)
    if p.returncode == 0:
        return None
    meldung = (p.stderr or p.stdout or "").strip().splitlines()
    return meldung[0][:300] if meldung else "orca endet mit %d" % p.returncode


def _ticket_kommentar(ordner, cwd, betreff, koerper, fehler=None, *, kopf=None, nr=None):
    """M15-Ausweg an der Systemgrenze: der ohnehin vorgesehene Beleg als Kommentar am eigenen Ticket
    (`nr`: ein anderes Ticket, Uebergabe an Planer, sonst Starter-Ticket/Eltern).
    Rueckgabe: 'geschrieben' oder der Grund, warum nicht. Nie ein stiller Zweitweg: der Fehler steht im Block."""
    nr = nr or _ticket_nr(ordner, cwd)
    if not nr:
        return "nicht geschrieben (keine Ticket-Nummer erkennbar)"
    try:
        import welle_merge as wm              # EINE gh-Naht (KS_GH_BIN), erst zur Aufrufzeit geladen
        gh = wm._gh_befehl()
        repo = _bau_repo(gh, cwd)
        if kopf is None:
            kopf = "Meldung an Planer nicht gesendet: %s" % fehler
        # kopf="" und betreff="": der Koerper IST der Kommentar (Auto-Stand muss mit `## Stand` beginnen, #5107).
        kommentar = koerper if (kopf == "" and betreff == "") else "%s\n\n%s\n\n%s" % (kopf, betreff, koerper)
        import absender_vormerkung
        if repo.casefold() == absender_vormerkung.HERZSCHLAG_REPO.casefold():
            kommentar = absender_vormerkung.mit_sitzungsmarke(kommentar)
        kommentar, ersetzt = _ohne_surrogate(kommentar)
        _surrogate_melden(ersetzt)
        try:
            # Standard-Eingabe statt Argument (AB-1: Windows-Befehlszeile zu kurz); Bytes, damit `\n` nicht zu `\r\n` wird.
            p = subprocess.run([*gh, "issue", "comment", nr, "--repo", repo, "--body-file", "-"],
                               cwd=str(cwd), capture_output=True, input=kommentar.encode("utf-8"),
                               timeout=_zeit(GH_SEKUNDEN), **verborgen_kwargs())
        except subprocess.TimeoutExpired:
            # Nur der gestartete Schreib-Aufruf kann trotz ausbleibender Antwort zugestellt haben.
            return KOMMENTAR_UNGEWISS
    except (OSError, subprocess.SubprocessError, ValueError, ImportError) as exc:
        return "nicht geschrieben (%s: %s)" % (type(exc).__name__, exc)
    if p.returncode != 0:
        zeilen = (p.stderr or p.stdout or b"").decode("utf-8", "replace").strip().splitlines()
        return "nicht geschrieben (%s)" % (zeilen[0][:200] if zeilen else "gh endet mit %d" % p.returncode)
    return "geschrieben"


def _bau_repo(gh, cwd):
    """Ticket-Repo fest; Signatur fuer Kommentar- und Eltern-Aufrufer unveraendert (B′3 E15)."""
    from welle_merge import TICKET_REPO
    return TICKET_REPO


def _meldung_merk_pfad(session, cwd):
    """Merk-Datei gegen Doppelsendung (Muster der uebrigen Merk-Dateien: Hash im Dateinamen). Ohne
    Sitzungs-Id traegt der Ordner den Schluessel, damit auch dann keine Doppelsendung entsteht."""
    schluessel = session or ("ordner:" + str(Path(cwd).resolve()))
    return _merk_pfad(merk_ordner(), schluessel)[:-len(".json")] + ".meldung.json"


def _zug(daten):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    cwd = _cwd(daten)
    if not _aktiv(cwd):
        grund = "Fremd-CLI-Lauf" if os.environ.get(STILL_ENV) == "1" else (_rolle(cwd) or "nicht eingetragen")
        sys.stdout.write("nachzug --zug: nicht zuständig (Rolle %s)" % grund + chr(10))
        if os.environ.get(STILL_ENV) != "1" and (hinweis := _veraltet(cwd)):
            sys.stdout.write(hinweis + "\n")
        return
    if not _abruf_holen(cwd, ABRUF_SYNC_SEKUNDEN):
        sys.stdout.write("Abruf gescheitert; es gilt der bekannte Stand origin/main.\n")
    vorher = _stand(cwd)
    ergebnis = _ziehe(cwd)
    nachher = _stand(cwd)
    if ergebnis == "nachgezogen":
        if nachher is not None:
            _zug_marke_schreiben(cwd, nachher[0])
        sys.stdout.write(ZEILE_NACHGEZOGEN)
        try:
            if vorher is None or nachher is None:
                raise _GitFehler("Stand vor/nach --zug nicht lesbar")
            sys.stdout.write(_dateizeile(_dateien(cwd, vorher[0] + ".." + nachher[0])))
        except _GitFehler:
            sys.stdout.write("; geänderte Dateien nicht lesbar, `git diff --name-only ORIG_HEAD..HEAD` prüfen.")
        sys.stdout.write("\n")
        return
    sys.stdout.write({"nichts": "Nichts nachzuziehen.",
                      "eigene Commits": "Nicht nachgezogen: eigene Commits; `git merge origin/main`, bei einem "
                                        "Konflikt melden.",
                      "offene Änderung": "Nicht nachgezogen: offene Änderung; erst committen, dann "
                                         "`git merge origin/main`.",
                      "gescheitert": "Nachziehen gescheitert; `git merge origin/main` von Hand, bei einem "
                                     "Konflikt melden."}[ergebnis] + "\n")


def _abruf(daten):
    if "agent_id" in daten:
        return
    cwd = _cwd(daten)
    if not _aktiv(cwd):
        return
    _abruf_holen(cwd, ABRUF_SEKUNDEN)


def _fuellstand_pfad(sid, cwd):
    return _meldung_merk_pfad(sid, cwd)[:-len(".meldung.json")] + ".fuellstand.json"


def _fuellstand_schreiben(pfad, zustand):
    # Unter OS-Sperre; eigener Merker, nicht der Berichts-/Chat-Merker. Nie rotiert.
    tmp = pfad + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(zustand, fh)
    os.replace(tmp, pfad)


def _bezug_kurz(quelle):
    if quelle.startswith("Schwelle geschaetzt"):
        return "Schwelle geschätzt"
    if quelle == "aus der Umgebung":
        return "Schwelle aus der Umgebung"
    if quelle == "eingetippt":
        return "Schwelle eingetippt"
    if quelle == "Fenster des Werkzeugs":
        return quelle
    raise ValueError("Bezugsquelle unbekannt")


def _fuellstand_text(nr, prozent, tokens, fenster, quelle):
    from kontext_fuellstand import HALTEN
    kurz = _bezug_kurz(quelle)
    # E7.12g: feste Kurzvorlage statt stiller Kappung. #4033 (Hans 2026-12-10): die Stellung zuerst, keine Bitte:
    # semi/aus startet das Kind selbst, bei an haelt die Sitzung an und Hans waehlt.
    text = (f"Halte-Schwelle {HALTEN} % erreicht. Starter: h7 lesen (python scripts/halte_tafel.py zeigen {nr} h7). "
            "semi/aus: das Kind startet selbst (neustart --selbst), nichts tun. an: Halt, Hans wählt. "
            f"Füllstand {prozent:g} % ({tokens:.0f} von {fenster:.0f} Tokens; {kurz}).")
    if len(KONTEXT_WIEDERHOLUNG + text) > MELDUNG_ZEICHEN:
        raise ValueError("Kontext-Nachricht passt nicht in 400 Zeichen")
    return text


# --- Anweisung an die Sitzung selbst (#4033, E2) --------------------------------------------------------------
# Drei Zweige, eine Textquelle (auch OpenCode/Pi lesen sie ueber stdout, E7). Stellung zuerst, danach der
# Fuellstand; keine Bitte an Hans (Hans 2026-12-10), keine der Zeichenfolgen, die T1.6/T2.10 verbieten.
FUELLSTAND_ANGABE = "Füllstand: {prozent:g} % ({tokens:.0f} von {fenster:.0f} Tokens; Bezug: {kurz})."
HINWEIS_AN = ("`h7` steht auf `an`: Halt. Hans wählt, wie es weitergeht; melde ihm den Füllstand mit "
              "`ZWISCHENSTAND:` und schlage nichts vor. " + FUELLSTAND_ANGABE)
HINWEIS_SELBST = ("`h7` steht auf `{stellung}`: starte Deine Nachfolge selbst und bitte Hans um nichts. "
                  + FUELLSTAND_ANGABE + " Beende laufende Arbeit, ziehe Stand-Notiz und Protokoll-Zeile (bei `semi` "
                  "bleibt sie bis zu Hans' Abhaken offen) nach (Regel "
                  "`regel_ticket_start_auftrag_mini`, „Halt 7 über Clear“, Schritt 1 bis 3), rufe "
                  "`python scripts/orca_ticket.py neustart {nr} --selbst` und beende den Zug mit `ZWISCHENSTAND:`. "
                  "Verweigert er sich, melde mit `ZWISCHENSTAND:` den konkreten Grund aus seiner Ausgabe "
                  "(Zeile `NACHFOLGE-GRUND:`).")
HINWEIS_UNLESBAR = ("Tafel unlesbar: lies `python scripts/halte_tafel.py zeigen {nr} h7` selbst. Steht sie auf "
                    "`semi` oder `aus`, starte Deine Nachfolge selbst (`neustart {nr} --selbst`) und bitte Hans um "
                    "nichts; steht sie auf `an`, Halt, melde den Füllstand mit `ZWISCHENSTAND:`, Hans wählt. "
                    + FUELLSTAND_ANGABE)

# Wert 9 s; Quelle: Hook-Timeout 10 s (`.claude/settings.json`) minus 1 s Reserve fuers Prozessende (ungemessen).
# Konsequenz: ohne Frist addierten sich SPERRE_SEKUNDEN 4 + h7 5 + ORCA_SEKUNDEN 3 + ~1 = 13 s; mit Frist endet der
# Hook in jedem Fall innerhalb 9 s, Reihenfolge nach Wichtigkeit (Messen, h7, Sperre+Hinweis, Starter-Meldung).
HOOK_FRIST_SEKUNDEN = 9
# Wert 5 s als EINE Gesamt-Grenze fuer beide gh-Lesungen der h7-Ermittlung; Quelle: Messung 2026-12-10 (2,34/2,55/
# 3,96 s je ganzem Aufruf). Konsequenz: dauert sie laenger, gilt Text (c) "Tafel unlesbar", nie ein Raten.
H7_LESE_SEKUNDEN = 5
# Wert 30 min; Quelle: Router-Entscheid (Plan, Ziel-Karte, Messgroesse); BAUCH, ungemessen. Konsequenz: zu kurz
# zaehlt eine spaete Anmeldung nicht mit, zu lang kann eine spaetere Ueberschreitung desselben Tickets mitzaehlen.
SELBST_QUOTE_FENSTER_MIN = 30
# Kopie der Mengen aus `orca_ticket.py` (Test T2.9 bindet sie dort an): kein Import, weil dessen Import teuer ist.
SELBST_AKTIV = frozenset(("anmeldung", "wartet", "startet", "starter"))
SELBST_GESPERRT = frozenset(("unklar", "ruecknahme_offen"))
SELBST_ENDE = frozenset(("fehler", "abgebrochen", "chat_geschlossen", "zurueckgezogen", "erledigt"))
ORCA_SESSION_ENV = "ORCA_AGENT_SESSION_ID"   # `orca_ticket.SESSION_VAR`


def _monotonic():
    # Eigener Name statt `time.monotonic`: Tests ersetzen `nachzug.time` durch eine Uhr nur fuer `time.time`.
    return _uhr_monotonic()


def _hinweis_text(nr, stellung, prozent, tokens, fenster, quelle):
    angabe = dict(prozent=prozent, tokens=tokens, fenster=fenster, kurz=_bezug_kurz(quelle))
    if stellung == "an":
        return HINWEIS_AN.format(**angabe)
    if stellung in ("semi", "aus"):
        return HINWEIS_SELBST.format(stellung=stellung, nr=nr, **angabe)
    return HINWEIS_UNLESBAR.format(nr=nr, **angabe)


def _h7_lesen(nr, zeit):
    """(stellung, None) bei sauberer Lesung, sonst (None, Grund). Eine Gesamt-Grenze `zeit` fuer beide Lesungen
    (`halte_tafel.stellung(..., zeit=)`); Meldungen, Ausnahme oder Zeitablauf gelten als nicht gelesen, nie als `an`."""
    if zeit <= 0:
        return None, "Zeitgrenze erreicht"
    try:
        import halte_tafel
        stellung, _herkunft, meldungen = halte_tafel.stellung(str(nr), "h7", zeit=zeit)
    except Exception as exc:                       # Systemgrenze: gh/Netz; laut ueber den Grund, nie ein Wurf
        return None, "%s: %s" % (type(exc).__name__, exc)
    if meldungen:
        return None, _einzeilig("; ".join(meldungen))[:200]
    if stellung not in ("an", "semi", "aus"):
        return None, "unbekannte Stellung"
    return stellung, None


def _nachfolge_pfad(ordner, nr):
    """`<Ordner>/_runtime/<nr>/neustart_selbst.json` als reiner Pfad-Join (kein `wurzeln`-Import: Git-Kosten);
    Test T2.8 bindet ihn an `wurzeln.runtime_pfad()`."""
    return Path(ordner) / "_runtime" / str(nr) / "neustart_selbst.json"


def _nachfolge_laeuft(ordner, nr):
    """True nur bei laufendem oder gesperrtem Nachfolge-Merker DER EIGENEN Sitzung. Beendete Zustaende und
    fremde `alt` unterdruecken nichts (zwei Abloesungen hintereinander); ist die eigene Orca-Id nicht lesbar,
    schweigt ein laufender Zustand. Unlesbarer Merker: Protokollzeile, der Hinweis geht hinaus."""
    pfad = _nachfolge_pfad(ordner, nr)
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        if not isinstance(daten, dict):
            raise ValueError("kein Objekt")
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as exc:
        _protokoll_zeile("Füllstand: Nachfolge-Merker nicht lesbar (%s), Hinweis geht hinaus" % _einzeilig(str(exc)))
        return False
    if daten.get("zustand") not in SELBST_AKTIV | SELBST_GESPERRT:
        return False
    eigene = (os.environ.get(ORCA_SESSION_ENV) or "").strip()
    return not eigene or daten.get("alt") == eigene


def _hinweis_entscheiden(zustand, lesung, alt_ueber):
    """Zaehler `selbst` (offen -> erledigt -> wiederholt): (art, stellung) oder None; setzt `selbst`/`h7_gelesen`.
    Schleifenschutz ist allein dieser Zaehler (`stop_hook_active` schaltet nichts). Ein Wechsel der gelesenen
    Stellung bei erschoepftem Zaehler setzt ihn zurueck (hoechstens zwei neue Hinweise, Art `wechsel`)."""
    gelesen, _ = lesung
    stellung = gelesen or "unbekannt"
    stand = zustand["selbst"]
    if stand == "wiederholt":
        bisher = zustand.get("h7_gelesen")
        if gelesen is None:
            return None                           # unlesbar oder zu langsam: kein Hinweis, Feld unveraendert
        if bisher is None:
            zustand["h7_gelesen"] = stellung      # alter Merker ohne Feld: nur speichern
            return None
        if bisher == stellung:
            return None
        zustand.update(selbst="erledigt", h7_gelesen=stellung)
        return "wechsel", stellung
    if gelesen is not None or zustand.get("h7_gelesen") is None:
        zustand["h7_gelesen"] = stellung      # eine gescheiterte Lesung ueberschreibt keine gelesene Stellung
    if stand == "offen":
        zustand["selbst"] = "erledigt"
        return "erst", stellung
    zustand["selbst"] = "wiederholt"
    return "wiederholung", stellung


def _hinweis_ausgeben(text, werte):
    """Claude: Stop-Hook-Antwort `additionalContext`; OpenCode/Pi (`werte` gesetzt): reiner Text auf stdout."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if werte is None:
        _ausgabe_hook(text, "Stop")
    else:
        sys.stdout.write(text + "\n")
    sys.stdout.flush()


@_hook_frist
def _fuellstand_verarbeiten(daten, werte, start=None):
    import kontext_fuellstand
    from pruefer_rotation import _Schloss

    ende = (_monotonic() if start is None else start) + HOOK_FRIST_SEKUNDEN
    if "agent_id" in daten:
        _protokoll_zeile("Füllstand: Unter-Agent, kein Versand")
        return
    if _helferlauf(daten, protokoll=False).helfer:
        return
    cwd = _cwd(daten)
    ordner = _auftrag_ordner(cwd)
    # Schranke (#4033, E2): Ticket-, Manager- oder Planer-Ordner (`## Rolle` lesbar).
    # Nicht die Schranke von `_bericht()` (nur `ticket`). Hauptordner-Chats: kein Merker.
    if ordner is not None and (hinweis := _veraltet(cwd)):
        _hinweis_ausgeben(hinweis, werte)
        return
    if ordner is None or _rolle(cwd) is None:
        _protokoll_zeile("Füllstand: kein Ordner mit lesbarer Rolle — kein Hinweis, keine Messung")
        return
    starter, grund = _starter(ordner)               # optional: ohne Starter-Zeile nur kein Orca-Versand
    if grund:
        _protokoll_zeile("Füllstand: " + grund + " — kein Versand an den Starter")
    if ruhe.marke_von(daten.get("last_assistant_message") or "") == "FERTIG":
        return                                      # fertige Sitzung braucht keine Nachfolge (#4033)
    sid = _sitzung(daten)
    if not sid:
        raise ValueError("Sitzungs-Kennung fehlt")
    if werte is None:
        import ks_paths
        gemessen = time.time() * 1000  # E7.12g: vor dem Lesen, gleiche Einheit wie JS Date.now().
        tokens, fenster, quelle, _, _, _ = kontext_fuellstand.claude(
            Path(ks_paths.claude_projects_dir()), sid, None, os.environ, cwd=cwd)
        if fenster is None:
            raise ValueError("Bezugsgröße unbekannt")
        prozent = tokens / fenster * 100
    else:
        tokens, fenster, prozent, gemessen = werte
        quelle = "Fenster des Werkzeugs"
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in (tokens, fenster, prozent, gemessen)):
        raise ValueError("ungültige Messwerte")
    if tokens < 0 or fenster <= 0 or prozent < 0 or gemessen <= 0:
        raise ValueError("ungültige Messwerte")
    if not math.isclose(prozent, tokens / fenster * 100):
        raise ValueError("Prozent und Tokens/Fenster widersprechen sich")
    ticket = _ticket_nr(ordner, cwd)
    nr = ticket or "?"
    pfad = _fuellstand_pfad(sid, cwd)
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    entscheidung = ""
    gesendet = []                                   # (art, stellung) je ausgegebenem Hinweis
    try:
        ueber = prozent >= kontext_fuellstand.HALTEN
        lesung = (None, "nicht gelesen")
        if ueber and ticket is None:
            _protokoll_zeile("Füllstand: Ticket-Nummer nicht bestimmbar — kein Hinweis an die Sitzung")
        elif ueber and not _nachfolge_laeuft(ordner, ticket):
            # Lesung ausserhalb der Sperre (rein lesend), mit der Restfrist, hoechstens H7_LESE_SEKUNDEN.
            lesung = _h7_lesen(ticket, max(0.0, min(H7_LESE_SEKUNDEN, ende - _monotonic() - 3 * MIN_AUFRUF_SEKUNDEN)))
            if lesung[0] is None:
                _protokoll_zeile("Füllstand: h7 nicht lesbar (%s) — Text „Tafel unlesbar“" % lesung[1])
        # Die Sperre dient zuerst dem lokalen Halt-7-Hinweis. Versand darf dessen Zeit nicht reservieren.
        # Ohne Sperre geht in diesem Zug nichts hinaus.
        with _Schloss(pfad, timeout=max(0.0, min(SPERRE_SEKUNDEN, ende - _monotonic()))) as schloss:
            if not schloss.hat:
                entscheidung = "Sperre nicht erhalten"
                _protokoll_zeile("Füllstand: " + entscheidung)
                return
            try:
                with open(pfad, encoding="utf-8") as fh:
                    alt = json.load(fh)
            except FileNotFoundError:
                alt = None
            # Gleichstand (gleiche Millisekunde aus Date.now()) zaehlt als nicht neuer: der zuerst
            # verarbeitete Messwert gewinnt, sonst koennte eine frueher gemessene Messung den Merker
            # nach der spaeteren zuruecksetzen. Folge: keine Zustandsaenderung, Zeile im Protokoll.
            if alt is not None and gemessen <= alt["gemessen"]:
                entscheidung = "älterer Messwert verworfen"
                _protokoll_zeile("Füllstand: " + entscheidung)
                return
            zustand = dict(lage="unter", versand="erledigt", gemessen=gemessen, wiederholt="nein", selbst="offen")
            if not ueber:
                entscheidung = "unter Schwelle" if alt is None or alt["lage"] != "unter" else ""
                _fuellstand_schreiben(pfad, zustand)
                return
            zustand["lage"] = "ueber"
            alt_ueber = alt is not None and alt["lage"] == "ueber"
            if alt_ueber:
                zustand.update(versand=alt["versand"], wiederholt=alt["wiederholt"], selbst=alt.get("selbst", "offen"))
                if "h7_gelesen" in alt:
                    zustand["h7_gelesen"] = alt["h7_gelesen"]
            # Hinweis an die Sitzung selbst: der Zaehler entscheidet; ein laufender Merker der eigenen Sitzung
            # (jetzt unter der Sperre erneut gelesen) schweigt von Anfang an.
            hinweis = None
            if ticket is not None and not _nachfolge_laeuft(ordner, ticket):
                hinweis = _hinweis_entscheiden(zustand, lesung, alt_ueber)
            # Planer zuerst; ohne Zuständigkeit bleibt der Starter-/Eltern-Weg.
            sende = not (alt_ueber and (alt["versand"] == "erledigt" or alt["wiederholt"] == "ja"))
            wiederholung = sende and zustand["versand"] == "ungewiss"
            text = _fuellstand_text(nr, prozent, tokens, fenster, quelle) if sende else ""
            if sende:
                # Vor Versand konservativ ungewiss merken: ein abgebrochener Hook kann zugestellt haben.
                zustand["versand"] = "ungewiss"
                if wiederholung:
                    zustand["wiederholt"] = "ja"  # vor Versand; auch Prozess-Abbruch erlaubt keinen dritten Versuch
            _fuellstand_schreiben(pfad, zustand)
            # Zuerst der Hinweis an die Sitzung (Zaehler und Merker stehen schon), dann die Starter-Meldung.
            if hinweis is not None:
                art, stellung = hinweis
                _hinweis_ausgeben(_hinweis_text(ticket, stellung, prozent, tokens, fenster, quelle), werte)
                gesendet.append(hinweis)
                entscheidung = "Hinweis"
            if sende and ende - _monotonic() < 3 * MIN_AUFRUF_SEKUNDEN:
                # Restfrist reicht fuer keinen Orca-Aufruf: laut uebersprungen; das naechste Zug-Ende versucht es.
                _protokoll_zeile("Füllstand: Starter-Meldung übersprungen, Zeit")
                if not wiederholung:
                    zustand["versand"] = "offen"
                    _fuellstand_schreiben(pfad, zustand)
                entscheidung = entscheidung or "Starter-Meldung übersprungen"
            elif sende:
                betreff = f"KONTEXT ticket-{nr}{MELDUNG_KEINE_ANTWORT}"
                koerper = (KONTEXT_WIEDERHOLUNG if wiederholung else "") + text
                try:
                    weg = _meldeweg(ordner)
                    ziel_info = _melde_ziel(ordner, cwd)
                    kommentar_weg = _kommentar_meldeweg(ordner, weg, ziel_info[0])
                    weg_fehler = ziel_info[2] if ziel_info[1] == "Lesefehler" else None
                except (OSError, UnicodeDecodeError, ValueError) as exc:
                    weg, weg_fehler = None, "Meldeweg nicht lesbar: %s" % exc
                    kommentar_weg = False
                if weg_fehler:                               # laut, kein stiller Versand
                    fehler = weg_fehler
                elif kommentar_weg:
                    # Dieselbe Planer-/Starter-/Eltern-Wahl wie bei Bericht und Formfehler.
                    status, _ = _uebergabe_kommentar(ordner, cwd, "KONTEXT", betreff, koerper, text, ziel_info)
                    fehler = (None if status == "geschrieben" else KOMMENTAR_UNGEWISS
                              if status == KOMMENTAR_UNGEWISS else "Übergabe-Kommentar %s" % status)
                elif starter is not None:
                    fehler = _orca_senden(starter, betreff, koerper)
                else:
                    # Erst nach belegtem Fehlen des Eltern gilt der bisherige Weg ohne Empfaenger.
                    _protokoll_zeile("Füllstand: kein GitHub-Eltern und kein Starter — kein Versand")
                    fehler = grund
                ungewiss = fehler in (ORCA_UNGEWISS, KOMMENTAR_UNGEWISS)
                zustand["versand"] = ("erledigt" if wiederholung or fehler is None else
                                       "ungewiss" if ungewiss else "offen")
                _fuellstand_schreiben(pfad, zustand)
                entscheidung = entscheidung or ("Versand" if fehler is None else "Versandfehler")
                if fehler is not None:
                    if wiederholung:
                        meldung = ("Zustellung ungewiss, kein weiterer Versuch" if ungewiss
                                   else "Wiederholung gescheitert, kein weiterer Versuch")
                    else:
                        meldung = "Zustellung ungewiss" if ungewiss else "Versand gescheitert"
                    _protokoll_zeile("Füllstand: " + meldung + " (" + fehler + ")")
    finally:
        # Claude: jede Messung; Werte-Weg nur Zustandswechsel/Fehler, keine Zeile je Modell-Anfrage.
        if werte is None or entscheidung:
            _messung(cwd, sid, "fuellstand", tokens=tokens, bezug=fenster, bezug_quelle=quelle,
                     prozent=prozent, gemessen=gemessen, entscheidung=entscheidung or "schon gemeldet",
                     stop_hook_active=daten.get("stop_hook_active") is True)
        # Messgroesse (#4033): eine Zeile je Hinweis, bei Claude auch die Zustellung (Weg `stop-hook`).
        for art, stellung in gesendet:
            _messung(cwd, sid, "hinweis", ticket=ticket, stellung=stellung, art=art)
            if werte is None:
                _messung(cwd, sid, "zugestellt", ticket=ticket, weg="stop-hook")


def _parser_werkzeug(zugestellt=False):
    import argparse
    parser = argparse.ArgumentParser(exit_on_error=False)
    parser.add_argument("--zugestellt" if zugestellt else "--fuellstand", action="store_true")
    parser.add_argument("--werkzeug", choices=("opencode", "pi"), required=True)
    parser.add_argument("--sitzung", required=True)
    parser.add_argument("--cwd", required=True)
    return parser


def _zugestellt(argv):
    """`--zugestellt --werkzeug opencode|pi --sitzung <id> --cwd <ordner> --weg vor-anfrage|zug-ende`: nur die
    Messzeile `ereignis=zugestellt` (E7/E7b); keine Zaehlerlogik, die bleibt in `_fuellstand_verarbeiten()`."""
    try:
        parser = _parser_werkzeug(zugestellt=True)
        parser.add_argument("--weg", choices=("vor-anfrage", "zug-ende"), required=True)
        args = parser.parse_args(argv)
        ordner = _auftrag_ordner(args.cwd)
        _messung(args.cwd, args.sitzung, "zugestellt", ticket=_ticket_nr(ordner, args.cwd), weg=args.weg,
                 werkzeug=args.werkzeug)
    except (Exception, SystemExit) as exc:          # laut, nie ein Wurf an der Hook-Grenze
        _protokoll_zeile(_einzeilig("Zustellung: nicht protokolliert (%s: %s)" % (type(exc).__name__, exc)))


def _epoch(wert):
    """Sekunden seit Epoche aus einer Zahl (Messprotokoll) oder einer ISO-Zeit (Nachfolge-Protokoll)."""
    if isinstance(wert, (int, float)):
        return float(wert)
    return datetime.datetime.fromisoformat(str(wert)).timestamp()


def selbst_quote(messzeilen, protokollzeilen, fenster_min=SELBST_QUOTE_FENSTER_MIN):
    """Messgroesse #4033, lesend: Anteil der Hinweise bei h7 `semi`/`aus` (Art `erst`, eine je Ueberschreitung), auf die
    binnen `fenster_min` Minuten eine Zeile des Nachfolge-Protokolls (Anmeldung oder Verweigerung) desselben Tickets
    folgt. `messzeilen`: Zeilen von `nachzug_messung.jsonl`; `protokollzeilen`: Zeilen von
    `_runtime/<nr>/neustart_selbst_protokoll.jsonl` (mit `ticket`; die Datei liegt je Ticket). Dazu die
    Zustellung je Weg (`ereignis=zugestellt`): Anteil aller Hinweise, die ueber den Weg zugestellt wurden.
    Rueckgabe: dict mit `hinweise`, `mit_folge`, `quote` (None ohne Nenner), `zustellung` {weg: Anteil}."""
    hinweise = [z for z in messzeilen if z.get("ereignis") == "hinweis"]
    nenner = [z for z in hinweise if z.get("art") == "erst" and z.get("stellung") in ("semi", "aus")]
    folgen = {}
    for z in protokollzeilen:
        folgen.setdefault(str(z.get("ticket")), []).append(_epoch(z["zeit"]))
    mit = 0
    for z in nenner:
        t0 = _epoch(z["zeit"])
        if any(0 <= t - t0 <= fenster_min * 60 for t in folgen.get(str(z.get("ticket")), [])):
            mit += 1
    je_weg = {}
    offen = list(hinweise)
    for z in sorted((x for x in messzeilen if x.get("ereignis") == "zugestellt"), key=lambda x: _epoch(x["zeit"])):
        passend = next((h for h in offen if str(h.get("ticket")) == str(z.get("ticket"))
                        and h.get("session_id") == z.get("session_id") and _epoch(h["zeit"]) <= _epoch(z["zeit"])),
                       None)
        if passend is not None:
            offen.remove(passend)
            je_weg[z.get("weg")] = je_weg.get(z.get("weg"), 0) + 1
    return {"hinweise": len(nenner), "mit_folge": mit, "quote": (mit / len(nenner)) if nenner else None,
            "zustellung": {weg: n / len(hinweise) for weg, n in je_weg.items()}}


def _fuellstand(daten, argv=(), start=None):
    """Eigene laute Systemgrenze, Exit 0; kein Berichts-Block. Die h7-Lesung ist Teil von
    `_fuellstand_verarbeiten()` (Gesamt-Frist 9 s ab `start`)."""
    try:
        werte = None
        if "--werkzeug" in argv:
            parser = _parser_werkzeug()
            for name in ("prozent", "tokens", "fenster", "gemessen"):
                parser.add_argument("--" + name, type=float, required=True)
            args = parser.parse_args(argv)
            daten = dict(daten, cwd=args.cwd, session_id=args.sitzung)
            werte = (args.tokens, args.fenster, args.prozent, args.gemessen)
        _fuellstand_verarbeiten(daten, werte, start)
    except (Exception, SystemExit) as exc:
        try:
            _protokoll_zeile(_einzeilig("Füllstand: nicht verarbeitet (%s: %s)" % (type(exc).__name__, exc)))
        except Exception:
            pass  # stderr selbst unbenutzbar: Total-Guard an der Hook-Grenze


def main(argv=None):
    global _BERICHT_JSON_GESCHRIEBEN
    _BERICHT_JSON_GESCHRIEBEN = False
    _BERICHT_WARNUNGEN.clear()
    argv = sys.argv[1:] if argv is None else argv
    try:
        start = _monotonic()  # bestehende Hook-Frist, keine zusaetzliche Zeitgrenze
        if "--bericht" in argv:
            daten = _eingabe_lesen(streng=True)
        else:
            daten = {} if "--zug" in argv or "--herkunft" in argv else _eingabe_lesen()
        if "--herkunft" in argv:
            _herkunft_auswerten()
        elif "--zugestellt" in argv:
            _zugestellt(argv)
        elif "--fuellstand" in argv:
            _fuellstand(daten, argv, start)
        elif "--bericht" in argv:
            _bericht(daten, start=start)
        elif "--stop" in argv:
            _stop(daten)
        elif "--start" in argv:
            _start(daten)
        elif "--werkzeug" in argv:
            _werkzeug(daten)
        elif "--zug" in argv:
            _zug(daten)
        elif "--abruf" in argv:
            _abruf(daten)
        else:
            _lesen_und_melden(daten)
    except Exception as exc:  # HF32: nur --bericht laut; alle anderen Aufrufe bleiben stumm.
        if "--bericht" in argv:
            try:
                _bericht_hinweis("Nachzug-Bericht: Pruefung nicht gelaufen (%s)" % type(exc).__name__,
                                 nur_stderr=_BERICHT_JSON_GESCHRIEBEN)
            except Exception:
                pass
    if _BERICHT_WARNUNGEN:                                     # sonst gab der Lauf kein JSON aus
        try:
            _bericht_json({})
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
