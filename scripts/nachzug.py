#!/usr/bin/env python3
"""SYS-NACHZUG-02 - Nachzug von main fuer Chef und Mini.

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
                       FERTIG/BLOCKER/ENTSCHEIDUNG gehen zusaetzlich als Orca-Nachricht an den Mini (E7.10c)
Funktion fuer den Melder: pruefe(cwd, session_id, erinnern=False) -> Text oder None.

Wer: nur Ordner, deren Auftrag.md unter `## Rolle` Chef oder Mini traegt. Es schweigt ohne diese Rolle, bei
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
import subprocess
import sys
import tempfile
import time
import math
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ruhe  # noqa: E402  (SYS-RUHE-01: Marken-Leser)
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

ROLLEN_AKTIV = ("chef", "mini")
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
# Wert 3 s; Quelle: der --bericht-Hook hat 10 s (`.claude/settings.json`), M14 antwortete in < 20 s.
# Konsequenz: haengt `orca`, endet der Versand mit gemeldetem Grund, und der Hook bleibt in seiner Grenze.
ORCA_SEKUNDEN = 3
ORCA_UNGEWISS = "orca ohne Antwort nach %d s" % ORCA_SEKUNDEN
# E7.12g/F29: 3 s Versand plus Merker-I/O; 0,63 + 4 + 3 < 10 s Hook-Fenster.
# Nicht erhalten: Messpunkt ausgelassen, laut, kein Versand. _Schloss taktet mit 0,05 s.
SPERRE_SEKUNDEN = 4
KONTEXT_WIEDERHOLUNG = "(Wiederholung, Zustellung des ersten Versuchs ungewiss) "
# Wert 3 s je gh-Aufruf; Quelle: ORCA_SEKUNDEN + zwei gh-Aufrufe (Repo-Namen, Kommentar) = 9 s unter den 10 s
# des Hooks; ein gh-Aufruf dauert im Normalfall Sekunden. Konsequenz: der Ausweg-Kommentar endet statt zu haengen.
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


ROLLE_ANFAENGE = (("Chef:", "chef"), ("Mini:", "mini"), ("Ticket-Sitzung:", "ticket"))


def _rolle(cwd):
    """'chef'|'mini'|'ticket'|None aus dem Abschnitt `## Rolle` der Auftrag.md (gleiche Anfaenge wie
    ticket_sitzung.ROLLE_ANFANG_NAME). Bewusst ohne `import ticket_sitzung`: dessen Import ruft Git auf
    (wurzeln), eine Ticket-Sitzung zahlt aber kein Git (Plan B7 E8)."""
    ordner = _auftrag_ordner(cwd)
    if ordner is None:
        return None
    try:
        text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    treffer = re.search(r"^## Rolle\n(.*)$", text.replace("\r\n", "\n"), re.MULTILINE)
    if not treffer:
        return None
    zeile = treffer.group(1).strip()
    for anfang, rolle in ROLLE_ANFAENGE:
        if zeile.startswith(anfang):
            return rolle
    return None


def _aktiv(cwd):
    if os.environ.get(STILL_ENV) == "1":
        return False
    return _rolle(cwd) in ROLLEN_AKTIV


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

def _eingabe_lesen():
    """Hook-Eingabe von stdin als dict; leer bei tty, Fehler oder Nicht-Objekt."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return {}
        roh = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        daten = json.loads(roh) if roh.strip() else {}
    except (OSError, ValueError):
        return {}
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
    teile = [pruefe(cwd, sid, erinnern=erinnern)]
    nachmerken = []
    abschluss = []
    if _aktiv(cwd) and _rolle(cwd) == "mini" and ist_orca_post(prompt):
        teile.append(angebote_zeile(cwd, nachmerken, abschluss=abschluss))
    if any(teile):
        for spur, _ in abschluss:
            teile.append(spur("Hook-Ausgabe"))
    text = "\n".join(t for t in teile if t)
    if text:
        _ausgabe_hook(text)
        sys.stdout.flush()                         # scheitert das Leeren, wird nicht gemerkt (Fehler steigt laut)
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


def _bericht(daten):
    """SYS-RUHE-01 E4: Zug-Ende einer Ticket-Sitzung. Der Bericht muss mit einer Marke beginnen; sonst einmal
    zurueck (`stop_hook_active` laesst durch). Fail-open: nur der bewusste Block bei sicher fehlender Marke.
    E4-0: das Stop-Hook-Eingabefeld trennt Hans' getippte Zuege nicht von selbst ausgeloesten (nicht bestaetigt),
    darum traegt jeder Zug einer Ticket-Sitzung eine Marke.

    E7.10c: Nach bestandener Marken-Pruefung geht FERTIG/BLOCKER/ENTSCHEIDUNG als Orca-Nachricht an den Mini
    (Weg 2 aus der Durchsicht, Befund `e7_10_durchsicht_kommunikation`). Der
    Versand laeuft auch im zweiten Durchlauf (`stop_hook_active`): der erste kann nur der Marken-Block gewesen
    sein (oder der eines anderen Stop-Hooks). Ein gescheiterter Versuch wird in jedem Durchlauf laut: als Block,
    im zweiten Durchlauf als stderr-Zeile. ZWISCHENSTAND sendet nichts."""
    if "agent_id" in daten:
        return
    cwd = _cwd(daten)
    if os.environ.get(STILL_ENV) == "1" or _rolle(cwd) != "ticket":
        return
    if daten.get("stop_hook_active") is not True:
        _sperre_loesen(daten, cwd)
    text = daten.get("last_assistant_message")
    if not isinstance(text, str) or not text.strip():          # kein Text: nichts zu pruefen
        return
    if text.lstrip().startswith("Wieder:"):                    # Wiedereinstieg (ticket_sitzung wieder)
        return
    m = ruhe.marke_von(text)
    if m is None:
        _bericht_formfehler(daten, cwd, m, text,
                            "Der Bericht beginnt nicht mit FERTIG:, BLOCKER:, ENTSCHEIDUNG: oder ZWISCHENSTAND:.")
        return
    if m == "FERTIG" and not all(re.search(r"^%s:" % z, text, re.M) for z in ("Ergebnis", "Befunde", "Belege")):
        _bericht_formfehler(daten, cwd, m, text,
                            "FERTIG: braucht die Zeilen Ergebnis:, Befunde: und Belege: (leer: Befunde: keine).")
        return
    if m == "FERTIG" and not any(_beleg_gueltig(cwd, b) for b in _beleg_eintraege(_bericht_feld(text, "Belege"))):
        _bericht_formfehler(daten, cwd, m, text,
                            "FERTIG: Belege: braucht mindestens einen dauerhaften Link oder Pfad auf origin/main.")
        return
    if m in MELDE_MARKEN:
        try:
            _bericht_melden(daten, cwd, m, text)
        except Exception as exc:                         # Systemgrenze: der Mini-Fehler bleibt sichtbar, nie still
            _bericht_hook_fehler(daten, cwd, m, text, exc)


def _bericht_block(daten, grund):
    """Block mit Neuschreib-Auftrag; nur im ersten Durchlauf gerufen (Schleifen-Schutz in _bericht_formfehler)."""
    sys.stdout.write(json.dumps({"decision": "block", "reason": grund + " Schreibe die Antwort neu, die Marke zuerst."}))
    sys.stdout.flush()


def _bericht_formfehler(daten, cwd, marke, text, grund):
    """Formfehler im Bericht. Erster Durchlauf: Block (Modell schreibt neu). Zweiter Durchlauf: nie still und
    kein weiterer Block (Schleifen-Schutz) - die Meldung wird mit Warnvermerk trotzdem zugestellt (#3349)."""
    if daten.get("stop_hook_active") is not True:
        _bericht_block(daten, grund)
        return
    try:
        _formfehler_melden(daten, cwd, marke, text, grund)
    except Exception as exc:                             # Systemgrenze: auch der Ausweg scheitert laut
        _protokoll_zeile(_einzeilig("Formfehler-Meldung nicht zugestellt: Hook-Fehler %s: %s; Formfehler: %s"
                                    % (type(exc).__name__, exc, grund)))


def _formfehler_melden(daten, cwd, marke, text, grund):
    """Zweiter Durchlauf mit Formfehler: Orca-Nachricht (wo vorgesehen) + Ticket-Kommentar + Protokollzeile.
    Ohne Marke wird nichts gesendet (Absicht unklar), aber die Zeile steht."""
    if marke is None:
        _protokoll_zeile("Bericht ohne Marke im zweiten Durchlauf, nichts gesendet: " + grund)
        return
    ordner = _auftrag_ordner(cwd)
    starter, starter_grund = _starter(ordner)
    if starter is None and starter_grund is None:        # Legacy-Ordner wie in _mini_melden: nur die Zeile
        _protokoll_zeile("kein Starter: — Formfehler-Meldung nicht gesendet (%s: %s)" % (marke, grund))
        return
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
    try:
        worker = _meldeweg(ordner) == "worker"
        weg_fehler = None
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        worker, weg_fehler = False, "Meldeweg nicht lesbar: %s" % exc
    orca_noetig = not worker and starter is not None and not weg_fehler
    orca_fertig = (_merk_lesen(merk_orca) or "") == stand
    komm_fertig = (_merk_lesen(merk_komm) or "") == stand
    if komm_fertig and (orca_fertig or not orca_noetig) and not weg_fehler:
        _protokoll_zeile("Formfehler-Meldung (%s) schon zugestellt, kein zweiter Versand" % marke)
        return
    merker_fehler = ""
    if worker:
        orca = "nicht gesendet (Meldeweg worker, der Kommentar ist der Bericht)"
    elif not orca_noetig:
        orca = "nicht gesendet (%s)" % (weg_fehler or starter_grund)
    elif orca_fertig:
        orca = "schon gesendet"
    else:
        fehler = _orca_senden(starter, betreff, koerper)
        if fehler is None:
            orca = "gesendet"
            orca_fertig = True
            if not _merk_schreiben(os.path.dirname(merk_orca), merk_orca, stand):
                merker_fehler += " | Orca-Merker nicht geschrieben (Doppelsendung moeglich)"
        else:
            orca = "NICHT gesendet (%s)" % fehler
    if komm_fertig:
        kommentar = "schon geschrieben"
    else:
        kommentar = _ticket_kommentar(ordner, cwd, betreff, koerper_voll,
                                      kopf="WARNUNG: Bericht mit Formfehler im zweiten Stop-Durchlauf (%s)" % grund)
        if kommentar == "geschrieben":
            komm_fertig = True
            if not _merk_schreiben(os.path.dirname(merk_komm), merk_komm, stand):
                merker_fehler += " | Kommentar-Merker nicht geschrieben (Doppelsendung moeglich)"
    ok = orca_fertig or komm_fertig
    zeile = "Formfehler-Meldung %s (%s): %s | Orca: %s | Kommentar am Ticket: %s%s" % (
        "zugestellt" if ok else "NICHT ZUGESTELLT", marke, grund, orca, kommentar, merker_fehler)
    _protokoll_zeile(_einzeilig(zeile))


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
    ergebnis = _mini_melden(cwd, _sitzung(daten), marke, text, zweiter)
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
    sys.stdout.write(json.dumps({"decision": "block", "reason": inhalt}))
    sys.stdout.flush()


def _bericht_hook_fehler(daten, cwd, marke, text, exc):
    """Unerwarteter Fehler im Versandweg: derselbe Ausweg wie beim gescheiterten Versand (Kommentar am Ticket).
    Auch der Ausweg selbst darf den Grund nicht verschlucken."""
    grund = _einzeilig("Hook-Fehler %s: %s" % (type(exc).__name__, exc))
    try:
        ordner = _auftrag_ordner(cwd)
        merk = _meldung_merk_pfad(_sitzung(daten), cwd)
        if (_merk_lesen(merk) or "").startswith(MELDUNG_SPERRE):       # in dieser Kette schon kommentiert
            inhalt = "Meldung an Mini nicht gesendet: %s; Kommentar am Ticket steht schon" % grund
        else:
            inhalt = _versand_gescheitert(ordner, cwd, merk, *_meldung_teile(ordner, cwd, marke, text), grund)
    except Exception as zweit:
        inhalt = _einzeilig("Meldung an Mini nicht gesendet: %s; Kommentar am Ticket: nicht geschrieben (%s: %s)"
                            % (grund, type(zweit).__name__, zweit))
    _bericht_fehler_ausgeben(daten, inhalt)


def _einzeilig(text):
    return " ".join(text.split())


def _meldung_teile(ordner, cwd, marke, text):
    """(Betreff, Koerper) der Meldung."""
    nr = _ticket_nr(ordner, cwd)
    koerper = text.strip()[:MELDUNG_ZEICHEN]
    if marke == "FERTIG":
        ergebnis = _bericht_feld(text, "Ergebnis")
        befunde = _bericht_feld(text, "Befunde")
        belege = _beleg_eintraege(_bericht_feld(text, "Belege"))
        gueltig = [_beleg_gueltig(cwd, b) for b in belege]
        if not any(gueltig):
            raise ValueError("FERTIG: kein dauerhafter Beleg")

        def bauen(mit_befunden=False):
            aus = "Ergebnis: %s\nBelege: %s" % (ergebnis, ", ".join(belege))
            return aus + ("\nBefunde: " + befunde if mit_befunden else "")

        koerper = bauen(True)
        if len(koerper) > MELDUNG_ZEICHEN:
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
    typ = _git(cwd, "cat-file", "-t", "origin/main:" + pfad, timeout=GH_SEKUNDEN)
    return typ is not None and typ.strip() == "blob"


def _versand_gescheitert(ordner, cwd, merk, betreff, koerper, fehler):
    """Kommentar am eigenen Ticket; die Sperre wird nur gemerkt, wenn er steht. Rueckgabe: der laute Text."""
    kommentar = _ticket_kommentar(ordner, cwd, betreff, koerper, fehler)
    if kommentar == "geschrieben":
        _merk_schreiben_oder_melden(merk, MELDUNG_SPERRE + fehler)
    return _einzeilig("Meldung an Mini nicht gesendet: %s — Mini nicht erreichbar; Meldung als Kommentar am "
                      "Ticket: %s" % (fehler, kommentar))


def _mini_melden(cwd, session, marke, text, zweiter):
    """E7.10c: Meldung an den Mini. Rueckgabe (art, inhalt) oder None (schon gesendet):
      ("zeile", text)   eine Zeile ohne Block (Legacy-Ordner ohne `Starter:`; Sperre im zweiten Durchlauf)
      ("fehler", text)  der Versand scheiterte in diesem Durchlauf
    Die Sperre gilt je Sitzung und Ergebnis: steht nach einem Fehlschlag der Kommentar, wird im zweiten
    Durchlauf (`zweiter`) weder gesendet noch kommentiert, auch nicht bei neuem Text.
    Grenzen: Body erste MELDUNG_ZEICHEN Zeichen (Plan), Versand ORCA_SEKUNDEN, Ausweg-Kommentar GH_SEKUNDEN.
    Jeder Fehler wird gemeldet, nie still (Kern: keine Pflaster, niemals still)."""
    ordner = _auftrag_ordner(cwd)
    starter, grund = _starter(ordner)
    if starter is None and grund is None:       # Legacy-Ordner: eine Zeile, kein Block
        return "zeile", "kein Starter: — Meldung nicht gesendet"
    betreff, koerper = _meldung_teile(ordner, cwd, marke, text)
    merk = _meldung_merk_pfad(session, cwd)
    gemerkt = _merk_lesen(merk) or ""
    if zweiter and gemerkt.startswith(MELDUNG_SPERRE):
        return "zeile", _einzeilig("Meldung an Mini nicht gesendet: %s — Mini nicht erreichbar; Kommentar am "
                                   "Ticket steht schon, kein zweiter Versuch" % gemerkt[len(MELDUNG_SPERRE):])
    if starter is None:
        return "fehler", _versand_gescheitert(ordner, cwd, merk, betreff, koerper, grund)
    stand = hashlib.sha256((betreff + "\n" + koerper).encode("utf-8")).hexdigest()
    if gemerkt == stand:
        return None                              # derselbe Bericht war schon beim Mini
    try:
        worker = _meldeweg(ordner) == "worker"
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return "fehler", _versand_gescheitert(
            ordner, cwd, merk, betreff, koerper, "Meldeweg nicht lesbar: %s" % exc)
    if worker:
        kommentar = _ticket_kommentar(
            ordner, cwd, betreff, koerper, kopf="Meldung als Worker-Bericht an den Mini (Beleg-Kopie)")
        if kommentar != "geschrieben":
            return "fehler", "Worker-Bericht: Beleg-Kopie %s" % kommentar
    else:
        fehler = _orca_senden(starter, betreff, koerper)
        if fehler is not None:
            return "fehler", _versand_gescheitert(ordner, cwd, merk, betreff, koerper, fehler)
    if not _merk_schreiben(os.path.dirname(merk), merk, stand):
        if worker:
            return "zeile", "Worker-Beleg geschrieben, Merker nicht geschrieben (Doppelkommentar möglich)"
        return "zeile", "Meldung an Mini gesendet, Merker nicht geschrieben (Doppelsendung möglich)"
    return None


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


def _meldeweg(ordner):
    """Expliziter Transport in Auftrag.md; ohne Zeile bleibt der Direktversand unveraendert."""
    if ordner is None:
        return None
    try:
        text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    zeilen = [z[len("Meldeweg:"):].strip() for z in _steuertext(text).splitlines() if z.startswith("Meldeweg:")]
    if not zeilen:
        return None
    if zeilen[-1] != "worker":
        raise ValueError("unbekannter Meldeweg: %s" % zeilen[-1])
    return zeilen[-1]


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
                           stdin=subprocess.DEVNULL, timeout=ORCA_SEKUNDEN, **verborgen_kwargs())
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


def _ticket_kommentar(ordner, cwd, betreff, koerper, fehler=None, *, kopf=None):
    """M15-Ausweg an der Systemgrenze: der ohnehin vorgesehene Beleg als Kommentar am eigenen Ticket.
    Rueckgabe: 'geschrieben' oder der Grund, warum nicht. Nie ein stiller Zweitweg: der Fehler steht im Block."""
    nr = _ticket_nr(ordner, cwd)
    if not nr:
        return "nicht geschrieben (keine Ticket-Nummer erkennbar)"
    try:
        import welle_merge as wm              # EINE gh-Naht (KS_GH_BIN), erst zur Aufrufzeit geladen
        gh = wm._gh_befehl()
        repo = _bau_repo(gh, cwd)
        if kopf is None:
            kopf = "Meldung an Mini nicht gesendet: %s" % fehler
        kommentar = "%s\n\n%s\n\n%s" % (kopf, betreff, koerper)
        import absender_vormerkung
        if repo.casefold() == absender_vormerkung.HERZSCHLAG_REPO.casefold():
            absender_vormerkung.vormerken(nr, kommentar)
        p = subprocess.run([*gh, "issue", "comment", nr, "--repo", repo, "--body", kommentar],
                           cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=GH_SEKUNDEN, **verborgen_kwargs())
    except (OSError, subprocess.SubprocessError, ValueError, ImportError) as exc:
        return "nicht geschrieben (%s: %s)" % (type(exc).__name__, exc)
    if p.returncode != 0:
        zeilen = (p.stderr or p.stdout or "").strip().splitlines()
        return "nicht geschrieben (%s)" % (zeilen[0][:200] if zeilen else "gh endet mit %d" % p.returncode)
    return "geschrieben"


def _bau_repo(gh, cwd):
    """`<owner>/<name>` des Bau-System-Repos ueber die gh-Naht; scheitert der Aufruf, meldet der Kommentar-Weg."""
    p = subprocess.run([*gh, "repo", "view", "--json", "nameWithOwner"],
                       cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL, timeout=GH_SEKUNDEN, **verborgen_kwargs())
    if p.returncode != 0:
        raise ValueError((p.stderr or p.stdout or "gh repo view ohne Ergebnis").strip()[:200])
    name = json.loads(p.stdout).get("nameWithOwner")
    if not isinstance(name, str) or "/" not in name:
        raise ValueError("gh repo view nennt kein Repo (%r)" % (p.stdout.strip()[:120],))
    return name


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


def _fuellstand_text(nr, prozent, tokens, fenster, quelle):
    from kontext_fuellstand import HALTEN
    if quelle.startswith("Schwelle geschaetzt"):
        kurz = "Schwelle geschätzt"
    elif quelle == "aus der Umgebung":
        kurz = "Schwelle aus der Umgebung"
    elif quelle == "eingetippt":
        kurz = "Schwelle eingetippt"
    elif quelle == "Fenster des Werkzeugs":
        kurz = quelle
    else:
        raise ValueError("Bezugsquelle unbekannt")
    # E7.12g: feste Kurzvorlage statt stiller Kappung; beide h7-Faelle (E7.12i: bei semi/aus startet das Kind selbst).
    text = (f"Füllstand {prozent:g} % ({tokens:.0f} von {fenster:.0f} Tokens; {kurz}). "
            f"Halte-Schwelle {HALTEN} % erreicht. Starter: h7 lesen (python scripts/halte_tafel.py zeigen {nr} h7). "
            "an: Hans wählt Compact oder neuen Chat. semi/aus: das Kind startet selbst "
            "(neustart --selbst), nichts tun.")
    if len(KONTEXT_WIEDERHOLUNG + text) > MELDUNG_ZEICHEN:
        raise ValueError("Kontext-Nachricht passt nicht in 400 Zeichen")
    return text


def _fuellstand_verarbeiten(daten, werte):
    import kontext_fuellstand
    from pruefer_rotation import _Schloss

    if "agent_id" in daten:
        _protokoll_zeile("Füllstand: Unter-Agent, kein Versand")
        return
    if os.environ.get(STILL_ENV) == "1":
        return
    cwd = _cwd(daten)
    ordner = _auftrag_ordner(cwd)
    starter, grund = _starter(ordner)
    if starter is None:
        _protokoll_zeile("Füllstand: " + (grund or "kein Starter: — kein Versand"))
        return
    if ruhe.marke_von(daten.get("last_assistant_message") or "") == "FERTIG":
        return
    sid = _sitzung(daten)
    if not sid:
        raise ValueError("Sitzungs-Kennung fehlt")
    if werte is None:
        import ks_paths
        gemessen = time.time() * 1000  # E7.12g: vor dem Lesen, gleiche Einheit wie JS Date.now().
        tokens, fenster, quelle, _, _, _ = kontext_fuellstand.claude(
            Path(ks_paths.claude_projects_dir()), sid, None, os.environ)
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
    nr = _ticket_nr(ordner, cwd) or "?"
    pfad = _fuellstand_pfad(sid, cwd)
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    entscheidung = ""
    try:
        # Bestehendes OS-Idiom direkt wiederverwendet (F29), inklusive Freigabe bei Prozess-Ende.
        # Sidecar bleibt bestehen; Sperre umfasst Lesen, Versand und atomaren Ersatz.
        with _Schloss(pfad, timeout=SPERRE_SEKUNDEN) as schloss:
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
            zustand = dict(lage="unter", versand="erledigt", gemessen=gemessen, wiederholt="nein")
            if prozent < kontext_fuellstand.HALTEN:
                entscheidung = "unter Schwelle" if alt is None or alt["lage"] != "unter" else ""
                _fuellstand_schreiben(pfad, zustand)
                return
            zustand["lage"] = "ueber"
            if alt is not None and alt["lage"] == "ueber":
                zustand.update(versand=alt["versand"], wiederholt=alt["wiederholt"])
                if alt["versand"] == "erledigt" or alt["wiederholt"] == "ja":
                    _fuellstand_schreiben(pfad, zustand)
                    return
            text = _fuellstand_text(nr, prozent, tokens, fenster, quelle)
            wiederholung = zustand["versand"] == "ungewiss"
            # Vor Versand konservativ ungewiss merken: ein abgebrochener Hook kann zugestellt haben.
            zustand["versand"] = "ungewiss"
            if wiederholung:
                zustand["wiederholt"] = "ja"  # vor Versand; auch Prozess-Abbruch erlaubt keinen dritten Versuch
            _fuellstand_schreiben(pfad, zustand)
            fehler = _orca_senden(starter, f"KONTEXT ticket-{nr}{MELDUNG_KEINE_ANTWORT}",
                                  (KONTEXT_WIEDERHOLUNG if wiederholung else "") + text)
            zustand["versand"] = ("erledigt" if wiederholung or fehler is None else
                                   "ungewiss" if fehler == ORCA_UNGEWISS else "offen")
            _fuellstand_schreiben(pfad, zustand)
            entscheidung = "Versand" if fehler is None else "Versandfehler"
            if fehler is not None:
                if wiederholung:
                    meldung = ("Zustellung ungewiss, kein weiterer Versuch" if fehler == ORCA_UNGEWISS
                               else "Wiederholung gescheitert, kein weiterer Versuch")
                else:
                    meldung = "Zustellung ungewiss" if fehler == ORCA_UNGEWISS else "Versand gescheitert"
                _protokoll_zeile("Füllstand: " + meldung + " (" + fehler + ")")
    finally:
        # Claude: jede Messung; Werte-Weg nur Zustandswechsel/Fehler, keine Zeile je Modell-Anfrage.
        if werte is None or entscheidung:
            _messung(cwd, sid, "fuellstand", tokens=tokens, bezug=fenster, bezug_quelle=quelle,
                     prozent=prozent, gemessen=gemessen, entscheidung=entscheidung or "schon gemeldet")


def _fuellstand(daten, argv=()):
    """Eigene laute Systemgrenze, Exit 0; kein Berichts-Block, keine echte Tafel-Lesung im Hook."""
    try:
        werte = None
        if "--werkzeug" in argv:
            import argparse
            parser = argparse.ArgumentParser(exit_on_error=False)
            parser.add_argument("--fuellstand", action="store_true")
            parser.add_argument("--werkzeug", choices=("opencode", "pi"), required=True)
            for name in ("prozent", "tokens", "fenster", "gemessen"):
                parser.add_argument("--" + name, type=float, required=True)
            parser.add_argument("--sitzung", required=True)
            parser.add_argument("--cwd", required=True)
            args = parser.parse_args(argv)
            daten = dict(daten, cwd=args.cwd, session_id=args.sitzung)
            werte = (args.tokens, args.fenster, args.prozent, args.gemessen)
        _fuellstand_verarbeiten(daten, werte)
    except (Exception, SystemExit) as exc:
        try:
            _protokoll_zeile(_einzeilig("Füllstand: nicht verarbeitet (%s: %s)" % (type(exc).__name__, exc)))
        except Exception:
            pass  # stderr selbst unbenutzbar: Total-Guard an der Hook-Grenze


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        daten = {} if "--zug" in argv else _eingabe_lesen()
        if "--fuellstand" in argv:
            _fuellstand(daten, argv)
        elif "--bericht" in argv:
            _bericht(daten)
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
    except Exception:                                   # Systemgrenze: jeder Fehler stumm, Exit 0
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
