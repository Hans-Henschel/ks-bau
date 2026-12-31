#!/usr/bin/env python3
"""
Kalter Stern - welle_merge (Landen per Pull-Request)

Seit W-ABBAU-4C (SYS-SCHLANK-01) traegt die Datei nur noch den PR-Weg:
`pr_landen` (Push des Ticket-Zweigs, PR anlegen, Einreihen in die
Mergify-Warteschlange, Warten, Nachzug des Hauptordners), dazu `labels_setzen`,
die eine gh-Aufrufstelle `_gh`/`_gh_befehl` und die zwei kurzen Schloesser
`MainTxnLock` (Hauptordner-Nachzug, „Sperre G") und `_zweig_schloss` (Push und
PR-Anlage je Zweig). Aufrufer: `scripts/ticket_sitzung.py` (landen) und #722.

Der lokale Schreibweg (publish_candidate, Schalter `landeweg`, Warte-Schleuse,
die Kommandos pull-main/refresh-branch/tiered-sync/loesch-konflikt/
select-strategy/merge/delete-branch/push-github/selftest) ist entfernt; `main()`
meldet einen alten Kommando-Aufruf laut (Exit 2).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Sequence


if hasattr(sys.stdout, "reconfigure"):
    # B10a (SYS-PUBLISHLOCK-01 W4): line_buffering=True — jede Zeile kommt
    # sofort an, auch wenn ein Werkzeug die Ausgabe mitschneidet. Unter Pipe
    # puffert Python stdout blockweise; die Warte-Meldung des Publish-Warters
    # (Report :441-472, erster Report sofort, `next_report = start`) kam gemessen
    # erst am Prozessende an und ließ Warten wie Hängen aussehen (Befund 10).
    # `reconfigure` steht auf Modul-Ebene und wirkt prozessweit — jeder
    # Abschluss-Prozess importiert `welle_merge`, bevor er wartet. Nicht
    # genannte Parameter behalten ihren Wert (io.TextIOWrapper.reconfigure),
    # späteres reconfigure(encoding=...) ohne line_buffering setzt nichts zurück.
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)

# Eigener Ordner in sys.path, damit `lastsicht` (gleicher Ordner) auch bei
# Aufruf aus einem anderen Arbeitsordner gefunden wird.
_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
import lastsicht  # noqa: E402  (W-TESTGATE-LASTSICHT-1: Prozessstart-Zaehlstelle, gleicher Ordner)
from start_hilfe import verborgen_kwargs  # noqa: E402


def gekappt(text: str, n: int) -> str:
    """W-KAPPUNG-1: verhaelt sich wie text[:n], macht den Schnitt aber SICHTBAR.
      - text is None            -> None (unveraendert; Aufrufer-Sicherheit)
      - len(text) <= n          -> text UNVERAENDERT (Kurzpfad bit-identisch)
      - len(text) >  n          -> text[:n] + Marker mit exakter Rest-Zeichenzahl
    W-ABBAU-4C: aus dem frueheren Hilfsmodul hierher uebernommen (gleicher Text)."""
    if text is None:
        return text
    if len(text) <= n:
        return text
    return f"{text[:n]}… [+{len(text) - n} Zeichen gekappt (nicht angezeigt)]"


def _git(args_list, cwd=None) -> subprocess.CompletedProcess:
    # W-TESTGATE-LASTSICHT-1: genau eine Zaehlstelle je Git-Start (run-Vertrag
    # unveraendert ueber der Popen-Fabrik; Startspanne bis Handle, Laufzeit
    # getrennt, siehe lastsicht.run).
    import git_lesen
    return lastsicht.run(subprocess.Popen, ["git", *args_list], art="git", capture_output=True,
                         text=True, encoding="utf-8", errors="replace", cwd=cwd,
                         env=git_lesen.lese_umgebung(), **verborgen_kwargs())


# ---------------------------------------------------------------------------
# Main-Transaktions-Schloss (W-SKILLS-4 Delta 2 + Delta-1-Atomarität)
#
# Prozess-übergreifendes OS-File-Lock um main-berührende Sequenzen, damit die
# Worktrees NICHT gleichzeitig den Hauptordner nachziehen. Im Nachzug von
# `pr_landen` und im Hintergrund-Nachzug `chef_lage.py nachziehen` (Sperre G).
# Lock-Datei liegt im GEMEINSAMEN git-common-dir (git rev-parse --git-common-dir),
# NICHT im per-Worktree .git — nur so kontendieren alle Worktrees auf DERSELBEN
# Datei. KEIN Zeit-TTL: Freigabe erst beim Kontext-Ende.
# ---------------------------------------------------------------------------

MAIN_TXN_LOCK_BASENAME = "ks_main_txn.lock"

try:
    import msvcrt

    def _os_lock_try(fh) -> bool:
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _os_unlock(fh) -> None:
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
except ImportError:  # Nicht-Windows
    import fcntl

    def _os_lock_try(fh) -> bool:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def _os_unlock(fh) -> None:
        try:
            fcntl.flock(fh, fcntl.LOCK_UN)
        except OSError:
            pass


def _git_common_dir(ref_dir: str) -> str | None:
    """Absoluter Pfad des GEMEINSAMEN git-dir (Haupt-.git, von allen Worktrees
    geteilt). --git-common-dir kann relativ zum -C-Ziel zuruecklaufen -> gegen
    ref_dir aufloesen."""
    out = _git(["-C", ref_dir, "rev-parse", "--git-common-dir"])
    if out.returncode != 0:
        return None
    p = out.stdout.strip()
    if not p:
        return None
    if not os.path.isabs(p):
        p = os.path.join(ref_dir, p)
    return os.path.normpath(p).replace("\\", "/")


class MainTxnLock:
    """Exklusives Transaktions-Schloss im gemeinsamen git-common-dir. Kein TTL —
    Freigabe erst beim __exit__. `timeout` ist nur die ERWERBS-Wartezeit."""

    def __init__(self, ref_dir: str, timeout: float = 180.0):
        self.ref_dir = ref_dir
        self.timeout = timeout
        self.path = None
        self.fh = None

    def __enter__(self):
        common = _git_common_dir(self.ref_dir)
        if not common:
            raise RuntimeError(
                f"git-common-dir aus {self.ref_dir} nicht aufloesbar — kein Repo?")
        self.path = f"{common}/{MAIN_TXN_LOCK_BASENAME}"
        self.fh = open(self.path, "a+")
        if self.fh.tell() == 0:
            self.fh.write("L")  # msvcrt braucht mind. 1 Byte zum Sperren
            self.fh.flush()
        deadline = time.monotonic() + self.timeout
        while not _os_lock_try(self.fh):
            if time.monotonic() >= deadline:
                self.fh.close()
                self.fh = None
                raise TimeoutError(
                    f"Main-Transaktions-Schloss {self.path} nach {self.timeout}s "
                    f"nicht frei — paralleler Merge/Push eines anderen Sets?")
            time.sleep(0.2)
        return self

    def __exit__(self, *exc):
        if self.fh is not None:
            _os_unlock(self.fh)
            self.fh.close()
            self.fh = None
        return False


# W-SCHLANK-W6-DOPPELPR E1 — Versuchs-Abstand des Zweig-Schlosses.
# WERT: 0.2 s. QUELLE: MainTxnLock (kurz gehaltene Sperre, gleicher Takt).
# KONSEQUENZ: wenig Last; zaehlt nur, wenn zwei Laeufe denselben Zweig landen.
ZWEIG_LOCK_VERSUCH_SECONDS = 0.2


class ZweigSchlossFehler(RuntimeError):
    """Zweig-Schloss nicht anlegbar. Eigene Klasse, damit `pr_landen` nur diesen
    Fall faengt und kein RuntimeError aus dem Rumpf als Schloss-Fehler gilt."""


@contextmanager
def _zweig_schloss(repo: str, zweig: str, *, schlafen: Callable[[float], None] = time.sleep,
                   uhr: Callable[[], float] = time.monotonic):
    """W-SCHLANK-W6-DOPPELPR E1 — kurzes Schloss je Zweig um fetch, Push und
    PR-Anlage in `pr_landen`, liefert den Pfad der Schloss-Datei.

    Datei `<git-common-dir>/ks_zweig_<sha256(zweig)[:16]>.lock` (Zweig-Namen
    enthalten `/`), gemeinsam fuer alle Worktrees eines Repos. Sperre am
    Betriebssystem-Griff wie MainTxnLock: stirbt der Halter, ist sie frei; die
    Datei bleibt liegen (Loeschen waere auf POSIX ein Rennen, auf Windows bei
    offener Datei unmoeglich). Keine Wartefrist: besetzt -> eine Zeile, danach
    Versuch alle ZWEIG_LOCK_VERSUCH_SECONDS, Lebenszeichen je
    KS_GATE_LEBENSZEICHEN_SECONDS; haengt der Halter, ist der Rueckweg, ihn zu
    beenden. Nie zusammen mit G gehalten. Nicht anlegbar -> ZweigSchlossFehler,
    nie ein Weiterlaufen ohne Schloss."""
    common = _git_common_dir(repo)
    if not common:
        raise ZweigSchlossFehler(f"git-common-dir aus {repo} nicht aufloesbar")
    name = hashlib.sha256(zweig.encode("utf-8")).hexdigest()[:16]
    pfad = f"{common}/ks_zweig_{name}.lock"
    try:
        fh = open(pfad, "a+")
        try:
            if fh.tell() == 0:
                fh.write("L")  # msvcrt braucht mind. 1 Byte zum Sperren
                fh.flush()
        except OSError:
            fh.close()
            raise
    except OSError as exc:
        raise ZweigSchlossFehler(f"{pfad}: {exc}") from exc
    try:
        beginn = uhr()
        naechste_zeile = beginn + KS_GATE_LEBENSZEICHEN_SECONDS
        gemeldet = False
        while not _os_lock_try(fh):
            if not gemeldet:
                print(f"[pr-landen] Zweig {zweig} wird gerade von einem anderen Lauf "
                      f"gelandet — warte auf dessen PR-Anlage", flush=True)
                gemeldet = True
            jetzt = uhr()
            if jetzt >= naechste_zeile:
                print(f"[pr-landen] Zweig {zweig}: warte seit {jetzt - beginn:.0f}s auf den "
                      f"anderen Lauf; haengt er, diesen Lauf beenden", flush=True)
                naechste_zeile = jetzt + KS_GATE_LEBENSZEICHEN_SECONDS
            schlafen(ZWEIG_LOCK_VERSUCH_SECONDS)
        try:
            yield pfad
        finally:
            _os_unlock(fh)
    finally:
        fh.close()


def _oid(root: str, expression: str) -> str:
    out = _git(["-C", root, "rev-parse", "--verify", expression])
    return out.stdout.strip() if out.returncode == 0 else ""


# ---------------------------------------------------------------------------
# Landen per Pull-Request (SYS-SCHLANK-01 E2.1, W6 Mergify-Warteschlange)
# ---------------------------------------------------------------------------

# Test-Naht / Betriebs-Naht: die EINE gh-Aufrufstelle `_gh` liest den Befehl aus
# dieser Umgebungsvariable — ein Programmpfad ODER eine JSON-Liste
# (z. B. ["C:/py/python.exe", "fake_gh.py"]); fehlt sie: `gh` aus PATH.
GH_BIN_ENV = "KS_GH_BIN"
# WERT: 300 s Obergrenze je gh-Aufruf. QUELLE: keine Messung (⚠ BAUCH) — ein
# einzelner gh-Aufruf (Lesen, Einreih-Kommentar) dauert im Normalfall
# Sekunden; 300 s lassen Netz-Haenger und langsame API-Antworten zu.
# KONSEQUENZ: Ueberschreitung = der Aufruf gilt als gescheitert; vor dem
# Einreihen -> BLOCKED (main unberuehrt); beim Warten zaehlt er als
# Fehlabfrage (KS_GATE_FEHLABFRAGEN). Gilt je Einzel-Aufruf, nie fuer das
# Warten auf die Warteschlange (das hat keine Frist).
GH_TIMEOUT_SECONDS = 300.0
# SYS-SCHLANK-01 W6 B3 (strikte Warteschlange): kein Pruef-Warten am PR —
# sofort einreihen; die Pruefungen (Job-Namen in .github/workflows/ks-gate-push.yml,
# ks-papier.yml, ks-tests-pc.yml) laufen genau einmal im Mergify-Pruefzweig
# mergify/merge-queue/*, Pflicht ist die Merge-Bedingung in .mergify.yml. W6 E5b:
# zusammengefuehrt wird nicht per `gh pr merge`, sondern von Mergify nach dem
# Einreih-Kommentar (MERGIFY_EINREIHEN); einen spaeteren FREMDEN Push erkennt das
# Warten als „Stand ueberschrieben". Bricht Mergify die Einreihung wegen des
# EIGENEN Pushs ab (MERGIFY_ABBRUCH + MERGIFY_ABBRUCH_PUSH, EINREIH-FIX-2), reiht
# das Warten einmal neu ein (MERGIFY_NEU_EINREIHEN_MAX), beim zweiten Mal laut.
# W6 E5b/E6 — Mergify-Warteschlange (Zeichen gemessen in E5.0, Bericht
# plan/_runtime/W-SCHLANK-W6-E5-0_sub_bericht.md, Probe-Repo ks-mergify-probe):
#   - Einreihen: PR-Kommentar MERGIFY_EINREIHEN (Mergify-Doku „queue").
#   - Check-Run MERGIFY_CHECK_RUN am PR-Kopf: in_progress solange eingereiht
#     („In merge queue"/„Waiting for queue conditions"); completed/success
#     „Merged via merge queue"; completed/neutral mit Titel-Praefix
#     MERGIFY_AUSTRITT_PRAEFIX („Dequeued — checks failed") = Austritt. Ein
#     neutral OHNE dieses Praefix („Merge queue is ready") ist KEIN Austritt.
#   - Label `dequeued` kommt ~30 s nach dem Check-Run; ein Label aelter als
#     der eigene Einreih-Kommentar ist veraltet (Datum nur aus
#     issues/<nr>/events, `labels` traegt keins).
#   - Bot-Autor: REST `mergify[bot]`; GraphQL (`gh pr view --json comments`)
#     ohne Gegenstueck gemessen -> beide Formen gelten (MERGIFY_BOT_LOGINS).
MERGIFY_EINREIHEN = "@mergifyio queue"
MERGIFY_AUSREIHEN = "@mergifyio dequeue"
VORTEST_CHECK = "ks-vortest"
NOTWEG_LABEL = "ks-notweg"
# Aenderungen an den Pruefungen brauchen dieses Label; die Dateimuster stehen in .mergify.yml.
PRUEFWEG_LABEL = "ks-pruefweg"
PRUEFWEG_PLATZHALTER = "<Grund>"
# Nur Meldetext (kein Tor): Hinweis auf Pannenhilfe, Regel regel_pannenhilfe (#1729).
VORTEST_ROT_HINWEIS = " - fremder Test, klein? Pannenhilfe: Ursache beheben, nicht den Test (regel_pannenhilfe, Besitzer-Check zuerst)"
VORTEST_WORKFLOW = "ks-vortest.yml"
MERGIFY_CHECK_RUN = "Mergify Merge Queue"
MERGIFY_AUSTRITT_PRAEFIX = "Dequeued"
MERGIFY_AUSTRITT_LABEL = "dequeued"
MERGIFY_BOT_LOGINS = frozenset({"mergify", "mergify[bot]", "app/mergify"})
# Antwort-Form aus Lauf 1 (W-SCHLANK-W6-E3-1_sub_bericht.md, Rohdaten Zeile 4).
MERGIFY_ABLEHNUNG = "Cannot use the command"
# W-SCHLANK-W6-EINREIH-FIX-2 E1 — Abbruch der Einreihung durch Mergify.
# WERT: Kommentar-Text „The queue request has been cancelled". QUELLE: Mergify-Doku
# https://docs.mergify.com/commands/queue.md (Push waehrend der Befehl wartet ->
# „cancels the command and replies that new commits were pushed"); Bot-Kommentar
# woertlich in PR #568/#596/#589 (4 von 4, 2026-10-29). KONSEQUENZ: erkennt jeden
# Abbruch; aendert Mergify den Wortlaut, faellt das Warten ins alte sichtbare
# Warten mit Rueckweg-Zeile zurueck, nicht in ein falsches Ende.
MERGIFY_ABBRUCH = "The queue request has been cancelled"
# WERT: Grund „new commits were pushed". QUELLE: wie MERGIFY_ABBRUCH (4/4 woertlich,
# Doku K1). KONSEQUENZ: NUR dieser Grund erlaubt das Neu-Einreihen (die neuen
# Commits sind der eigene, geprueft hochgeladene Kopf — die Kopf-Pruefung laeuft je
# Takt vorher); jeder andere Abbruch-Grund endet sofort laut ('raus').
MERGIFY_ABBRUCH_PUSH = "new commits were pushed"
# WERT: hoechstens 1 Neu-Einreihen je Warten. QUELLE: Bauplan-Richtung W6
# („einmal neu einreihen, beim zweiten Mal laut abbrechen"); Belege: 4 von 4
# Hand-Neueinreihen nach Abbruch angenommen (#568, #596, #589 zweimal).
# KONSEQUENZ: ein zweiter Abbruch nach dem Neu-Einreihen -> 'raus' „Mergify
# verwirft die Einreihung erneut" (BLOCKED, PR offen, main unberuehrt) statt
# einer Kommentar-Schleife. Zaehlgrenze an einem Ereignis, keine Stoppuhr. Das
# Neu-Einreihen selbst wartet ohne Zeitwert, bis Mergify am Kopf einen Check-Run
# seit dem Abbruch angelegt hat (Beleg: 1–3 s nach dem Abbruch, 4 von 4); kommt
# er nie, bleibt das Warten mit Lebenszeichen sichtbar (keine Frist).
MERGIFY_NEU_EINREIHEN_MAX = 1
# KEINE Gesamt-Frist (E3b.4a; Regel regeln/feedback_lebenszeichen_vor_
# stoppuhr_2026-10-23_set-r-2.md, Hans 2026-10-27). Das Warten auf Mergify
# (`_warteschlange_abwarten`, W6 E5b) endet nur ueber ein Ende-Zeichen (gemergt,
# herausgenommen) oder ein belegtes Todeszeichen (Stand ueberschrieben, PR
# geschlossen, GitHub nicht erreichbar); Mergifys eigene Frist (`checks_timeout`
# „auto") endet dort als Austritt. Waehrend des Wartens haelt der Lauf G nicht
# (`pr_landen`).
#
# WERT: 15 s zwischen zwei Abfragen. QUELLE: ⚠ BAUCH. Der fruehere Beleg
# (`gh api rate_limit`: REST 5000/h) zeigt den Zaehler des Vortest-Abrufs nicht:
# GitHub fuehrt zwei core-Zaehler; `rate_limit` zeigt A, die Abrufe auf
# `repos/{owner}/{repo}`, check-runs, actions/runs und issues liegen in B
# (gemessen 2026-12-17, docs/vorhaben/bau-system/4767-sys-fixdienst-01/MEMO_SYS-FIXDIENST-01_diagnose-abruflimit.md; B mit `gh api -i repos/{owner}/{repo}`
# messen).
# W6 E5b (Warten auf Mergify, derselbe Takt): je Takt `gh pr view` + Check-Run
# MERGIFY_CHECK_RUN am Kopf (der Titel steht nicht in `statusCheckRollup`) =
# 480/h je wartendem Set; solange ein Label `dequeued` steht, dazu die
# Ereignis-Liste (+240/h). KONSEQUENZ: ein Merge oder Austritt wird mit bis zu
# 15 s Verzug erkannt.
KS_GATE_TAKT_SECONDS = 15.0
# WERT: 3 aufeinanderfolgend gescheiterte Abfragen (jede bis GH_TIMEOUT_SECONDS).
# QUELLE: Systemgrenze HTTP (Regel Punkt 3a); die Zahl selbst ⚠ BAUCH.
# KONSEQUENZ: Todeszeichen „GitHub nicht erreichbar" -> BLOCKED, kein Merge,
# PR bleibt offen; der naechste Abschluss wartet neu. Ein erschoepftes
# API-Kontingent (HTTP 403/429) endet ebenso. Ein Netz-Aussetzer ueber drei
# Takte kostet einen neuen Anlauf, zerstoert nichts.
KS_GATE_FEHLABFRAGEN = 3
# WERT: 180 s zwischen zwei Lebenszeichen-Zeilen im Lauf-Log. QUELLE: Betriebs-
# Ableitung, der fruehere Warter-Report SYS-PUBLISHLOCK-01 W1.
# KONSEQUENZ: nur Anzeige; ein Warten, das nie endet, bleibt sichtbar.
KS_GATE_LEBENSZEICHEN_SECONDS = 180.0
# WERT: 60 s Schlafabstand zwischen zwei Versuchen, solange gh eine Limit-Meldung
# liefert (`_vortest_vorpruefung`). QUELLE: ⚠ BAUCH (Fenster des Limits ungemessen).
# KONSEQUENZ: Wiederaufnahme nach dem Reset = Restfenster + bis 60 s + Abrufdauer;
# hoechstens 60 Wiederholungs-Abrufe/h je wartender Landung; keine Frist, kein
# Abbruch am Limit (Lebenszeichen-Zeile je Takt zeigt die Dauer).
KS_LIMIT_TAKT_SECONDS = 60
_LIMIT_MUSTER = re.compile(r"rate limit (already )?exceeded|secondary rate limit", re.I)


# WERT: Hans-Henschel/kalter-stern. QUELLE: SYS-KSBAU-01 B′3 E11,
# HERZSCHLAG_REPO/BAUSYSTEM_REPO/REPO_VOLL/KS_KENNUNG und Herzschlag-Workflow.
# KONSEQUENZ: Ticket-Repo unabhaengig vom cwd; bei Repo-Umzug hier aendern.
TICKET_REPO = "Hans-Henschel/kalter-stern"


# Steuer-Kontext (`orca_ticket.steuer_auf_hauptordner`): Ordner, aus dem `gh` das Repo ableitet. Als
# Umgebungswert, damit ihn auch Kind-Prozesse erben. Ohne ihn gilt der Ordner des Skripts (Landen).
GH_ORDNER_ENV = "KS_GH_ORDNER"


def gh_ordner(vorgabe) -> str:
    """Arbeitsordner der `gh`-Aufrufe, deren Repo nicht ausdruecklich genannt ist."""
    return os.environ.get(GH_ORDNER_ENV) or str(vorgabe)


def gh_umgebung(args) -> dict[str, str]:
    """Tickets fest binden; PR, CI und repo folgen ohne geerbte GH_REPO dem cwd."""
    env = dict(os.environ)
    if args and args[0] == "issue":
        env["GH_REPO"] = TICKET_REPO
    else:
        env.pop("GH_REPO", None)
    return env


def _gh_befehl() -> list[str]:
    roh = (os.environ.get(GH_BIN_ENV) or "").strip()
    if not roh:
        return ["gh"]
    if roh.startswith("["):
        liste = json.loads(roh)
        if not isinstance(liste, list) or not liste or not all(
                isinstance(x, str) and x for x in liste):
            raise ValueError(f"{GH_BIN_ENV} ist keine nicht-leere JSON-Liste aus Texten")
        return liste
    return [roh]


def _gh(args_list: list[str], cwd: str) -> subprocess.CompletedProcess:
    """Einzige gh-Aufrufstelle (E2.1). Fehler beim Start oder Zeitueberschreitung
    werden als rc 127/124 mit Grund in stderr zurueckgegeben (nie still).

    --body geht stets per stdin: vermeidet den Windows-Fehler „Dateiname zu lang“ (Befehlszeile ≤ 32 767 Zeichen)
    von 32 767 Zeichen inklusive Nullzeichen (CreateProcessW, lpCommandLine).
    Quelle: https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw
    """
    args_list = list(args_list)
    eingabe = None
    if "--body" in args_list:
        index = args_list.index("--body")
        eingabe = args_list[index + 1]
        args_list[index:index + 2] = ["--body-file", "-"]
    befehl = _gh_befehl() + list(args_list)
    try:
        return subprocess.run(befehl, cwd=cwd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              timeout=GH_TIMEOUT_SECONDS, input=eingabe,
                              env=gh_umgebung(args_list), **verborgen_kwargs())
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            befehl, 124, "", f"gh-Aufruf nach {GH_TIMEOUT_SECONDS:.0f}s abgebrochen")
    except OSError as exc:
        return subprocess.CompletedProcess(befehl, 127, "", f"gh nicht startbar: {exc}")


def _gh_ueber(gh, args, repo):
    """gh ist hier _gh oder die _mit_limit_warten-Huelle um _gh.

    _gh versteckt das Prozessfenster mit verborgen_kwargs() beim subprocess.run.
    Die Huelle wiederholt nur denselben Aufruf und startet keinen eigenen Prozess.
    """
    return gh(args, repo)


def _limit_erkannt(text: str) -> bool:
    """GitHub-Abruflimit-Meldung (REST „rate limit exceeded“, GraphQL „already
    exceeded“, Sekundaerlimit). Nur auf den rohen gh-Fehler anwenden."""
    return bool(_LIMIT_MUSTER.search(text or ""))


def _mit_limit_warten(aufruf: Callable, schlafen: Callable, uhr: Callable,
                      takt: float = KS_LIMIT_TAKT_SECONDS):
    """Ruft `aufruf()` (liefert ein gh-Ergebnis) und wiederholt ihn im festen Takt,
    solange rc≠0 und dessen stderr/stdout eine Limit-Meldung traegt. Jeder andere
    Ausgang (rc 0, anderer Fehler) geht unveraendert zurueck. Keine Frist."""
    beginn = None
    while True:
        out = aufruf()
        if out.returncode == 0:
            return out
        text = f"{out.stderr or ''}\n{out.stdout or ''}".strip()
        if not _limit_erkannt(text):
            return out
        jetzt = uhr()
        beginn = jetzt if beginn is None else beginn
        print(f"[pr-landen] GitHub-Abruflimit: wartet seit {jetzt - beginn:.0f} s, "
              f"Takt {takt:.0f} s, letzter Grund: {gekappt(text, 200)}", flush=True)
        schlafen(takt)


def _gh_wartend(schlafen: Callable[[float], None], uhr: Callable[[], float],
                takt: float | None = None) -> Callable:
    """SYS-FIXDIENST-01 W2 E1 — wartender gh-Aufrufer: wiederholt den Aufruf im
    festen Takt (KS_LIMIT_TAKT_SECONDS), solange rc≠0 und stderr/stdout eine
    Limit-Meldung traegt; jeder andere Ausgang geht roh zurueck. Herausgezogen
    aus dem Lambda in `_vortest_vorpruefung` (Verhalten unveraendert); `wm._gh`
    wird zur Laufzeit nachgeschlagen (kein Modul-Tausch)."""

    def wartend(args_list: list[str], cwd: str) -> subprocess.CompletedProcess:
        return _mit_limit_warten(lambda: _gh(args_list, cwd), schlafen, uhr,
                                 KS_LIMIT_TAKT_SECONDS if takt is None else takt)

    return wartend


@dataclass
class PrLandung:
    """Ergebnis von `pr_landen`/`pr_vorhaben`. status: LANDED | BLOCKED
    (main/origin-main unberuehrt) | NACHZUG_OFFEN (auf origin gelandet,
    Hauptordner nicht nachgezogen) | INDETERMINATE (Merge-Ausgang unklar)
    | GESAMMELT (W2 Teil B: im Vorhabens-Zweig, Entwurfs-PR, main unveraendert)."""
    status: str
    message: str
    pr: str = ""
    origin_main: str = ""
    merge_gestartet: bool = False
    kopf: str = ""          # gepushter Kopf des PR-Zweigs (Vorhabens-Zweig)
    # SYS-FIXDIENST-01 W2 E2: die Warteschlangen-Beobachtung konnte nach 3
    # anderen Fehlern in Folge den PR-Stand nicht lesen — das ist nicht "tot"
    # (Merge unmöglich) und nicht "raus" (Mergify hat ihn entfernt): der PR
    # bleibt in der Schlange, der Aufrufer reiht nicht aus.
    stand_unbekannt: bool = False



def _gh_json(args_list: list[str], cwd: str, gh=None) -> tuple[object | None, str]:
    """Ein lesender gh-Aufruf mit JSON-Antwort: (Daten, '') oder (None, Grund).
    `gh` ist der gh-Aufrufer (Vorgabe: Modul-`_gh`, zur Laufzeit nachgeschlagen)."""
    out = _gh_ueber(_gh if gh is None else gh, args_list, cwd)
    if out.returncode != 0:
        return None, f"gh {' '.join(args_list[:2])} gescheitert: {gekappt(out.stderr.strip(), 200)}"
    try:
        return json.loads(out.stdout or ""), ""
    except ValueError:
        return None, f"gh {' '.join(args_list[:2])}: Antwort unlesbar"


_HTTP_304 = re.compile(r"^(?:gh: HTTP 304|HTTP/\S+ 304)(?:\s|$)")


def _ist_304(out):
    if out.returncode == 0:
        return bool(_HTTP_304.match(out.stdout) and out.stdout.startswith("HTTP/"))
    return out.returncode == 1 and (
        any(_HTTP_304.match(zeile) for zeile in out.stderr.splitlines()) or
        any(zeile.startswith("HTTP/") and _HTTP_304.match(zeile)
            for zeile in out.stdout.replace("\r\n", "\n").partition("\n\n")[0].splitlines()))


def _gh_bedingt(url, merker, gh=None, *, cwd=".") -> tuple[object | None, bool, str]:
    """Ein bedingter REST-Abruf; merker gilt nur fuer die aktuelle Schleife.

    gh hat wie _gh den Vertrag (Argumente, Arbeitsordner). Der optionale
    Arbeitsordner erhaelt die gh-Platzhalter-Aufloesung im Ziel-Repository.
    """
    etag, daten = merker.get(url, (None, None))
    args = ["api", "-i"]
    if etag:
        args += ["-H", f"If-None-Match: {etag}"]
    args.append(url)
    out = _gh_ueber(_gh if gh is None else gh, args, cwd)
    if _ist_304(out):
        if not etag:
            return None, False, "304 ohne bedingte Abfrage"
        return daten, False, ""
    if out.returncode != 0:
        return None, False, f"gh api {url} gescheitert: {gekappt(out.stderr.strip(), 200)}"
    roh = out.stdout.replace("\r\n", "\n")
    kopf, trenn, koerper = roh.partition("\n\n")
    status = kopf.splitlines()[0].split() if kopf else []
    if not trenn or len(status) < 2 or not status[0].startswith("HTTP/"):
        return None, False, "gh api: HTTP-Kopf fehlt"
    if status[1] != "200":
        return None, False, f"gh api: unerwarteter HTTP-Status {status[1]}"
    try:
        daten = json.loads(koerper)
    except ValueError:
        return None, False, "gh api: Antwort unlesbar"
    etag = next((zeile.split(":", 1)[1].strip() for zeile in kopf.splitlines()[1:]
                 if ":" in zeile and zeile.split(":", 1)[0].lower() == "etag"), None)
    merker[url] = etag, daten
    return daten, True, ""


class _Abrufe:
    """Pro Schleife: Antworten je Art, unabhaengig von Log-Drosselung.

    Die Huelle sitzt ueber dem Limit-Warten: dessen Wiederholungen sind weder
    volle (200) noch unveraenderte (304) Antworten und gehen nicht in diese
    Messgroessen ein. Ereignis-Liste zaehlt Befehle, nicht einzelne Seiten.
    """

    def __init__(self, gh, kontext):
        self.gh = gh
        self.kontext = kontext
        self.bedingt = {name: [0, 0] for name in (
            "Vortest-Check-Run", "Mergify-Check-Run", "Vortest-Lauf", "Unbekannte Art")}
        self.events = 0
        self.pr = 0

    def __call__(self, args, cwd):
        if args[:2] == ["pr", "view"]:
            self.pr += 1
        if args[0] == "api" and "/events?" in args[-1]:
            self.events += 1
        out = self.gh(args, cwd)
        if args[0] == "api" and "-i" in args:
            url = args[-1]
            art = ("Vortest-Lauf" if "/runs?" in url else
                   "Vortest-Check-Run" if f"check_name={VORTEST_CHECK}" in url else
                   "Mergify-Check-Run" if f"check_name={MERGIFY_CHECK_RUN.replace(' ', '%20')}" in url else
                   "Unbekannte Art")
            if out.returncode == 0 and re.match(r"^HTTP/\S+ 200(?:\s|$)", out.stdout):
                self.bedingt[art][0] += 1
            elif "-H" in args and _ist_304(out):
                self.bedingt[art][1] += 1
        return out

    def __str__(self):
        teile = [f"{name} {voll} voll / {gleich} unverändert"
                 for name, (voll, gleich) in self.bedingt.items() if name != "Unbekannte Art"]
        teile += [f"Ereignis-Liste {self.events}", f"pr view {self.pr}"]
        voll, gleich = self.bedingt["Unbekannte Art"]
        if voll + gleich:
            teile.append(f"Unbekannte Art {voll} voll / {gleich} unverändert")
        return "Abrufe seit Start: " + " · ".join(teile)

    def schluss(self, ergebnis=None):
        print(f"[pr-landen] {self.kontext}: {self}", flush=True)
        return ergebnis


def _ls_remote_begrenzt(repo: str, zweig: str) -> subprocess.CompletedProcess:
    """`git ls-remote origin refs/heads/<zweig>` fuer das Todeszeichen „Stand
    ueberschrieben" — mit Systemgrenze (Audit R1). WERT: GH_TIMEOUT_SECONDS
    (300 s), dieselbe Grenze wie je gh-Aufruf. QUELLE: Systemgrenze Netz/Auth
    (Regel Punkt 3a), Wert ⚠ BAUCH wie bei GH_TIMEOUT_SECONDS. KONSEQUENZ: ein
    haengender Git-/Auth-Prozess endet als rc 124 = gescheiterte Abfrage
    (zaehlt zu KS_GATE_FEHLABFRAGEN), nie als „Stand ueberschrieben". Der
    gemeinsame `_git` bleibt ohne Grenze (andere Aufrufer unberuehrt); Zaehlung
    ueber dieselbe lastsicht-Stelle."""
    befehl = ["git", "-C", repo, "ls-remote", "origin", f"refs/heads/{zweig}"]
    try:
        return lastsicht.run(subprocess.Popen, befehl, art="git", capture_output=True,
                             text=True, encoding="utf-8", errors="replace",
                             stdin=subprocess.DEVNULL, timeout=GH_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            befehl, 124, "", f"git ls-remote nach {GH_TIMEOUT_SECONDS:.0f}s abgebrochen")
    except OSError as exc:
        return subprocess.CompletedProcess(befehl, 127, "", f"git nicht startbar: {exc}")


def _gh_pr_lesen(cwd: str, auswahl: str) -> dict | None:
    out = _gh(["pr", "view", auswahl, "--json",
               "number,state,isDraft,mergeable,headRefName"], cwd)
    if out.returncode != 0:
        return None
    try:
        daten = json.loads(out.stdout or "{}")
    except ValueError:
        return None
    return daten if isinstance(daten, dict) else None


# W14: 2000 ms Git-eigene Ref-Sperrwartezeit. Quelle:
# _runtime/t2304/w14/MESSNOTIZ.md, Punkte 4/6/8 (Median 2 ms, max. 24 ms).
# Bei Ueberschreitung bleibt der Fetch-Fehler laut: Nachzug offen, Exit 4.
HAUPTORDNER_REF_LOCK_TIMEOUT_MS = 2000


def _haupt_kern_schalter(hauptordner: str) -> str:
    """SYS-FIXDIENST-01 E1 (#4768): Block-Grund, wenn die gemeinsame Config des Hauptordners
    `core.worktree` gesetzt oder `core.bare` ungleich false hat (oder nicht lesbar/bestimmbar ist);
    leer = in Ordnung. Wortlaut M5 im Bauplan. Der Hauptordner ist per Definition ein Repository:
    jede Nicht-Bestimmbarkeit blockiert. Kein Selbst-Heilen, kein Schreiben."""
    try:
        try:
            from scripts import ks_ort_git
        except ImportError:  # Aufruf als scripts/welle_merge.py: Wurzel nicht auf sys.path
            import ks_ort_git
        return "; ".join(ks_ort_git.kern_blockgruende(hauptordner))
    except Exception as exc:  # noqa: BLE001 — Unbestimmbar heisst Block, nie Durchlass
        return (f"Kern-Schalter nicht bestimmbar: {type(exc).__name__}: "
                f"{gekappt(str(exc), 200)} — Änderungsstand unbekannt, nichts überschrieben")


def _hauptordner_nachziehen(hauptordner: str) -> tuple[bool, str]:
    """fetch origin + merge --ff-only origin/main im Hauptordner. Getrackt dirty
    oder nicht vorspulbar -> (False, Grund), nichts ueberschrieben.

    SYS-FIXDIENST-01 E1: die Kern-Schalter-Pruefung laeuft AM EINGANG, vor Fetch und jeder
    fruehen Rueckgabe, unabhaengig vom Status-Exit (Beleg K7neu: bei einem sauberen falschen
    Arbeitsbaum meldete der alte Code Erfolg und schrieb in den falschen Ordner)."""
    schalter = _haupt_kern_schalter(hauptordner)
    if schalter:
        return False, schalter

    def ref_lesen() -> subprocess.CompletedProcess:
        return lastsicht.run(
            subprocess.Popen,
            ["git", "-C", hauptordner, "rev-parse", "--verify", "refs/remotes/origin/main"],
            art="git", capture_output=True, text=True, encoding="utf-8",
            errors="replace", stdin=subprocess.DEVNULL, **verborgen_kwargs())

    versuch = 1
    while True:
        vorher = ref_lesen()
        fetch = _git(["-C", hauptordner, "-c",
                      f"core.filesRefLockTimeout={HAUPTORDNER_REF_LOCK_TIMEOUT_MS}",
                      "fetch", "origin", "main"])
        if fetch.returncode == 0:
            break
        grund = f"fetch origin main gescheitert: {gekappt(fetch.stderr.strip(), 200)}"
        if not re.search(
                r"cannot lock ref 'refs/remotes/origin/main': is at [0-9a-f]+ but expected [0-9a-f]+",
                fetch.stderr):
            return False, grund
        nachher = ref_lesen()
        if vorher.returncode != 0 or nachher.returncode != 0:
            return False, grund + "; Ref-Stand nicht lesbar, Bewegung nicht nachweisbar"
        if vorher.stdout.strip() == nachher.stdout.strip():
            return False, grund + "; gleiche Meldung bei unverändertem Stand"
        # Git-Systemgrenze: nur belegte Bewegung erlaubt einen neuen Versuch.
        # Kein Versuchsdeckel, keine Pause: der Ref-Wert ist das Lebenszeichen.
        versuch += 1
        print(f"Stand verschoben — Hauptordner-Nachzug: Versuch {versuch}")
    status = _git(["-C", hauptordner, "status", "--porcelain", "--untracked-files=no"])
    if status.returncode != 0:
        return False, ("git status nicht lesbar: "
                       f"{gekappt(status.stderr.strip(), 200)} — Änderungsstand unbekannt, "
                       "nichts überschrieben")
    if status.stdout.strip():
        return False, ("Hauptordner hat getrackte lokale Aenderungen — nicht "
                       "vorspulbar, nichts ueberschrieben")
    if _current_branch(hauptordner) != "main":
        return False, "Hauptordner steht nicht auf main — nicht vorspulbar"
    ff = _git(["-C", hauptordner, "merge", "--ff-only", "refs/remotes/origin/main"])
    if ff.returncode != 0:
        return False, f"nicht vorspulbar: {gekappt(ff.stderr.strip(), 200)}"
    return True, "nachgezogen"


def _mergify_lauf(repo: str, kopf: str, gh=None, merker=None) -> tuple[dict | None, str]:
    """W6 E5b — juengster Check-Run MERGIFY_CHECK_RUN am Kopf `kopf`.
    Liefert (Lauf, '') | (None, '') = keiner vorhanden | (None, Grund) =
    Lesefehler. Der Titel (`output.title`) steht nur hier, nicht im
    `statusCheckRollup` von `gh pr view` (E5.0: Austritt nur am Titel-Praefix
    MERGIFY_AUSTRITT_PRAEFIX erkennbar, `conclusion` allein reicht nicht).
    SYS-FIXDIENST-01 W2 E1: `gh` ist der wartende gh-Aufrufer (None = Modul-
    `_gh`), damit die Beobachtung am Limit wartet statt zu scheitern."""
    name = MERGIFY_CHECK_RUN.replace(" ", "%20")
    url = f"repos/{{owner}}/{{repo}}/commits/{kopf}/check-runs?check_name={name}"
    if merker is None:
        daten, grund = _gh_json(["api", url], repo, gh)
    else:
        daten, _, grund = _gh_bedingt(url, merker, gh, cwd=repo)
    if daten is None:
        return None, grund
    if not isinstance(daten, dict) or not isinstance(daten.get("check_runs"), list):
        return None, "Check-Runs: Antwort ist kein Objekt mit check_runs"
    laeufe = [lauf for lauf in daten["check_runs"]
              if isinstance(lauf, dict) and lauf.get("name") == MERGIFY_CHECK_RUN]
    if not laeufe:
        return None, ""
    return max(laeufe, key=lambda lauf: (str(lauf.get("started_at") or ""),
                                         int(lauf.get("id") or 0))), ""


def _mergify_titel(lauf: dict | None) -> str:
    if not isinstance(lauf, dict):
        return ""
    ausgabe = lauf.get("output")
    return str(ausgabe.get("title") or "") if isinstance(ausgabe, dict) else ""


def _ist_mergify(kommentar: dict) -> bool:
    autor = kommentar.get("author")
    login = str(autor.get("login") or "") if isinstance(autor, dict) else ""
    return login in MERGIFY_BOT_LOGINS


def _einreih_zeit(kommentare: list) -> str:
    """`createdAt` des juengsten eigenen Einreih-Kommentars (Text genau
    MERGIFY_EINREIHEN, nicht vom Bot); '' = keiner sichtbar."""
    zeiten = [str(k.get("createdAt") or "") for k in kommentare
              if str(k.get("body") or "").strip() == MERGIFY_EINREIHEN and not _ist_mergify(k)]
    return max(zeiten, default="")


def _austritt_text(lauf: dict) -> str:
    """E6 — Grund-Text eines Austritts laut Check-Run (ohne „main unberuehrt",
    das haengt `pr_landen` an). Konflikt -> „rebase noetig" (Schluesselwoerter
    fuer `_grund_aus_meldung`, scripts/ticket_sitzung.py); rote Pruefung ->
    „<Pruefung> rot in der Warteschlange (<Titel>)" mit den Namen aus der
    Zusammenfassung („`ks-tests` fails …", Form aus E5.0 (i))."""
    titel = _mergify_titel(lauf)
    ausgabe = lauf.get("output")
    zusammen = str(ausgabe.get("summary") or "") if isinstance(ausgabe, dict) else ""
    if "conflict" in titel.lower():
        return f"rebase noetig: Mergify meldet Konflikt ({titel})"
    namen = list(dict.fromkeys(re.findall(r"`([^`]+)` fails", zusammen)))
    if namen or "checks failed" in titel.lower():
        return (f"{', '.join(namen) or 'eine Pflicht-Pruefung'} rot in der "
                f"Warteschlange ({titel})")
    schluss = str(lauf.get("conclusion") or "").lower() or "ohne Ergebnis"
    return f"Mergify hat den PR aus der Warteschlange genommen ({titel or schluss})"


def _dequeued_zeiten(repo: str, nummer: str,
                     gh=None) -> tuple[list[str] | None, str]:
    """W6 E6 — `created_at` aller Ereignisse `labeled dequeued` des PR (alle
    Seiten, `issues/<nr>/events`): (Zeiten, '') oder (None, Grund).
    SYS-FIXDIENST-01 W2 E1: `gh` ist der wartende gh-Aufrufer (None = Modul-
    `_gh`), damit die Beobachtung am Limit wartet statt zu scheitern."""
    seiten, grund = _gh_json(["api", "--paginate", "--slurp",
                              f"repos/{{owner}}/{{repo}}/issues/{nummer}/events"
                              f"?per_page=100"], repo, gh)
    if not isinstance(seiten, list):
        return None, grund or "Ereignis-Liste: Antwort ist keine Liste"
    return [str(e.get("created_at") or "") for seite in seiten if isinstance(seite, list)
            for e in seite if isinstance(e, dict) and e.get("event") == "labeled"
            and (e.get("label") or {}).get("name") == MERGIFY_AUSTRITT_LABEL], ""


def _lauf_veraltet(lauf: dict, dequeued: list[str]) -> bool:
    """Audit R1 (gpt): ein NICHT beendeter Check-Run ist veraltet, wenn nach
    seinem Beginn ein Austritt (`labeled dequeued`) kam — bei Konflikt bleibt
    der Lauf `in_progress` stehen (I9/I10), obwohl der PR draussen ist."""
    beginn = str(lauf.get("started_at") or "")
    return any(z > beginn for z in dequeued)


def _pr_einreihen(repo: str, nummer: str, commit: str, gh=None) -> str:
    """W6 E5b (1) — Einreihen ohne G. Der Befehl wird IMMER gepostet (Fix
    W-SCHLANK-W6-EINREIH-FIX-1): Mergify ignoriert einen zweiten Einreih-Befehl
    (Doku), ein doppelter Kommentar ist harmlos. Die fruehere Erkennung „schon
    eingereiht" ueber einen offenen Check-Run „Mergify Merge Queue" war nicht
    zuverlaessig: Mergify legt diesen Check-Run beim Oeffnen jedes PR selbst an
    („under evaluation" / „ready", neutral), ohne dass der PR eingereiht ist
    (PR #537: es wurde nie kommentiert, `pr_landen` wartete endlos).
    `_lauf_veraltet`/`_dequeued_zeiten` bleiben fuer das Warten. Kein
    Gegenstueck zu `--match-head-commit`: seit W6 B3 wird am PR nicht mehr
    geprueft; Mergify prueft den Kopf im Pruefzweig. Ein spaeterer fremder Push
    bricht den Befehl ab (Doku) und das Warten meldet „Stand ueberschrieben";
    bricht Mergify den Befehl wegen des EIGENEN Pushs ab (Kommentar „… cancelled:
    new commits were pushed", PR #568/#596/#589), erkennt `_warteschlange_abwarten`
    das und reiht einmal neu ein (EINREIH-FIX-2). Leer = eingereiht, sonst der
    Grund. SYS-FIXDIENST-01 W2 E1: `gh` ist der wartende gh-Aufrufer (None =
    Modul-`_gh`), damit das Neu-Einreihen in der Beobachtung am Limit wartet
    statt zu scheitern; das ERSTE Einreihen in `pr_landen` bleibt roh (F3)."""
    out = _gh_ueber(_gh if gh is None else gh,
                    ["pr", "comment", nummer, "--body", MERGIFY_EINREIHEN], repo)
    if out.returncode != 0:
        return f"Einreihen gescheitert (gh pr comment): {gekappt(out.stderr.strip(), 300)}"
    print(f"[pr-landen] PR #{nummer} eingereiht ({MERGIFY_EINREIHEN}) fuer "
          f"{commit[:12]}", flush=True)
    return ""


# L8 (B'4.1, Befund 17-t4422): Zustaende eines Eintrags im `statusCheckRollup`
# von `gh pr view` (Quelle: GitHub-Doku check-run conclusion/status, gehalten an
# den Fake-Datensaetzen der Tests 29/30 und Beispiel 5). Wert/Rolle: nur
# `_ROLLUP_ROT` beendet das Warten als rot; erfolgreiche oder laufende Laeufe
# gleichen Namens halten es offen (Wiederholung); `CANCELLED` und fehlende
# Eintraege warten mit Lebenszeichen weiter (ein ueberholter Kopf wird durch
# `cancel-in-progress` abgebrochen, .github/workflows/ks-bau-pruefung.yml:46-47).
_ROLLUP_ROT = ("FAILURE", "TIMED_OUT", "STARTUP_FAILURE")
_ROLLUP_ERFOLG_ODER_LAUFEND = ("SUCCESS", "NEUTRAL", "SKIPPED", "PENDING",
                               "EXPECTED", "IN_PROGRESS", "QUEUED", "REQUESTED", "WAITING")


def _rollup_rot(daten: dict, name: str) -> bool:
    """L8: Pflicht-Check `name` ist rot, wenn ein Lauf gleichen Namens
    FAILURE/TIMED_OUT/STARTUP_FAILURE meldet und KEIN Lauf gleichen Namens
    erfolgreich oder laufend ist (Wiederholung wartet weiter)."""
    rot = False
    erfolg_oder_laufend = False
    for eintrag in daten.get("statusCheckRollup") or []:
        if not isinstance(eintrag, dict):
            continue
        eintrag_name = str(eintrag.get("name") or eintrag.get("context") or "")
        if eintrag_name != name:
            continue
        zustand = str(eintrag.get("conclusion") or eintrag.get("status")
                      or eintrag.get("state") or "").upper()
        if zustand in _ROLLUP_ROT:
            rot = True
        elif zustand in _ROLLUP_ERFOLG_ODER_LAUFEND:
            erfolg_oder_laufend = True
    return rot and not erfolg_oder_laufend


def _warteschlange_abwarten(repo: str, nummer: str, kopf: str, *, zweig: str = "",
                            takt: float | None = None,
                            schlafen: Callable[[float], None] = time.sleep,
                            uhr: Callable[[], float] = time.monotonic) -> tuple[str, str]:
    """W6 E5b (2) / E6 — wartet ohne G und OHNE Gesamt-Frist, bis Mergify den
    PR zusammenfuehrt oder herausnimmt. Liefert ('merged'|'raus'|'tot'|'unbekannt',
    Grund).

    Je Takt (KS_GATE_TAKT_SECONDS): `gh pr view` (state, mergeable,
    headRefOid, labels, comments), dann der Check-Run MERGIFY_CHECK_RUN am
    Kopf, nur bei gesetztem Label `dequeued` zusaetzlich die Ereignis-Liste.
    Reihenfolge der Ende-Zeichen:
      - `state == MERGED` -> 'merged', IMMER zuerst (egal wer gemergt hat;
        regulaer Mergify — an der Schlange vorbei nur, wenn Hans die Regel
        „Restrict updates“ selbst lockert);
      - `state == CLOSED` -> 'tot';
      - PR-Kopf != `kopf` und `origin/<zweig>` != `kopf` -> 'tot' „Stand
        ueberschrieben" (nur nachhinkender PR-Kopf wartet weiter);
      - Bot-Kommentar MERGIFY_ABLEHNUNG nach dem eigenen Einreih-Kommentar ->
        'raus' „Mergify lehnt Einreihen ab";
      - Bot-Kommentar MERGIFY_ABBRUCH nach dem eigenen Einreih-Kommentar
        (EINREIH-FIX-2; Entscheidung nach dem Lesen des Check-Runs):
        ohne MERGIFY_ABBRUCH_PUSH -> 'raus' mit dem Kommentar-Text; mit Grund
        Push und noch nicht neu eingereiht -> warten, bis am Kopf ein Check-Run
        MERGIFY_CHECK_RUN seit dem Abbruch steht, dann einmal `_pr_einreihen`
        (scheitert es -> 'tot' mit dessen Grund) und weiter warten; nach
        MERGIFY_NEU_EINREIHEN_MAX Neu-Einreihen -> 'raus' „Mergify verwirft die
        Einreihung erneut … PR #n bleibt offen, main unberuehrt";
      - `mergeable == CONFLICTING` -> 'raus' „rebase noetig: Mergify meldet
        Konflikt" (E5.0/I9: der Check-Run endet bei Konflikt NICHT);
      - Check-Run `completed` nach dem Einreih-Kommentar mit Titel-Praefix
        MERGIFY_AUSTRITT_PRAEFIX (oder conclusion weder success noch neutral)
        -> 'raus' mit `_austritt_text`;
      - Ereignis `labeled dequeued` NEUER als der Einreih-Kommentar -> 'raus'
        (ein aelteres Label ist veraltet, E5.0 (v));
      - KS_GATE_FEHLABFRAGEN Fehlabfragen in Folge -> 'unbekannt' „GitHub nicht
        erreichbar" — der PR war zuletzt eingereiht und ist NICHT ausgereiht
        worden (Stand seitdem unbekannt); der Aufrufer laesst ihn in der
        Schlange und reiht nicht aus (SYS-FIXDIENST-01 W2 E2).
    Alle gh-Abrufe laufen über einen wartenden Aufrufer (`_gh_wartend`): eine
    Limit-Meldung wartet im Takt KS_LIMIT_TAKT_SECONDS und verbraucht keinen
    Fehlabfragen-Zaehler; jeder andere Fehler zaehlt weiter gegen
    KS_GATE_FEHLABFRAGEN (SYS-FIXDIENST-01 W2 E1).
    Bei rotem Vortest veranlasst der Aufrufer das Ausreihen. Fehlt eine
    Mergify-Rueckmeldung, ist das KEIN Todeszeichen: die Lebenszeichen-Zeile
    nennt Dauer und Rueckweg. Lebenszeichen alle KS_GATE_LEBENSZEICHEN_SECONDS.
    L8 (B'4.1, Befund 17-t4422): `statusCheckRollup` wird im selben `gh pr
    view` mitgelesen (kein zusaetzlicher Aufruf je Takt); ist ein Pflicht-Check
    aus den `queue_conditions` (`_queue_pflicht_checks`) rot, endet das Warten
    mit `('raus', „Pflicht-Check <Name> rot am Kopf <12>“)` — keine neue Frist,
    kein Timeout (Kern „Keine stillen Limits“, Lebenszeichen vor Stoppuhr)."""
    takt = KS_GATE_TAKT_SECONDS if takt is None else takt
    start = uhr()
    naechste_zeile = start
    fehlschlaege = 0
    letzter = "noch kein Stand gelesen"
    # EINREIH-FIX-2: Zahl der Neu-Einreihen nach Abbruch und `createdAt` des
    # zuletzt behandelten Abbruch-Kommentars (ist der neue eigene Einreih-
    # Kommentar im naechsten Takt noch nicht sichtbar, zaehlt derselbe Abbruch
    # nicht ein zweites Mal).
    neu_eingereiht = 0
    behandelt = ""
    merker = {}
    abrufe = _Abrufe(_gh_wartend(schlafen, uhr), f"Warteschlange PR #{nummer} ({kopf[:12]})")
    wartend = abrufe

    def _lebenszeichen(text: str, *, zwischen: bool = False) -> None:
        # Eine Pruefstelle fuer alle Lebenszeichen-Zeilen (Audit R2 E3b.4a).
        nonlocal naechste_zeile
        jetzt = uhr()
        if jetzt >= naechste_zeile + (KS_GATE_TAKT_SECONDS if zwischen else 0.0):
            print(f"[pr-landen] Warteschlange PR #{nummer} ({kopf[:12]}), wartet seit "
                  f"{jetzt - start:.0f}s: {text}; {abrufe}", flush=True)
            naechste_zeile = jetzt + KS_GATE_LEBENSZEICHEN_SECONDS

    def _fehlschlag(text: str) -> tuple[str, str] | None:
        nonlocal fehlschlaege
        fehlschlaege += 1
        _lebenszeichen(f"Abfrage gescheitert ({fehlschlaege}/"
                       f"{KS_GATE_FEHLABFRAGEN} in Folge): {text}")
        if fehlschlaege >= KS_GATE_FEHLABFRAGEN:
            # SYS-FIXDIENST-01 W2 E2: der Zustand ist unbekannt, nicht tot —
            # der PR bleibt in der Schlange, kein Ausreihen, keine falsche
            # „ist eingereiht"-Meldung.
            return "unbekannt", (f"GitHub nicht erreichbar: {fehlschlaege} Abfragen in Folge "
                                 f"gescheitert (zuletzt: {text}) — PR #{nummer} war zuletzt "
                                 f"eingereiht und ist nicht ausgereiht worden (Stand seitdem "
                                 f"unbekannt); kann spaeter ohne Nachzug landen (dann "
                                 f"Hauptordner nachziehen, NACHZUG_OFFEN-Fall)")
        return None

    try:
        while True:
            daten, grund = _gh_json(["pr", "view", nummer, "--json",
                                     "state,mergeable,headRefOid,labels,comments,"
                                     "statusCheckRollup"], repo, wartend)
            if not isinstance(daten, dict):
                ende = _fehlschlag(grund or "gh pr view: Antwort ist kein Objekt")
                if ende:
                    return ende
                schlafen(takt)
                continue
            _lebenszeichen(f"PR-Zustand gelesen (zuletzt: {letzter})", zwischen=True)
            zustand = str(daten.get("state") or "").upper()
            if zustand == "MERGED":
                return ("merged", f"PR #{nummer} ist MERGED")
            if zustand == "CLOSED":
                return ("tot", (f"PR geschlossen: PR #{nummer} wurde waehrend des Wartens auf "
                                               f"die Warteschlange geschlossen"))
            if daten.get("headRefOid") != kopf:
                if zweig:
                    ls = _ls_remote_begrenzt(repo, zweig)
                    if ls.returncode != 0:
                        ende = _fehlschlag(f"ls-remote origin gescheitert: "
                                           f"{gekappt(ls.stderr.strip(), 200)}")
                        if ende:
                            return ende
                        schlafen(takt)
                        continue
                    fern = (ls.stdout.split() or [""])[0]
                    if fern != kopf:
                        return ("tot", (f"Stand ueberschrieben: origin/{zweig} steht auf "
                                                       f"{fern[:12] or 'nichts (Zweig geloescht)'}, eingereihter "
                                                       f"Stand {kopf[:12]}"))
                fehlschlaege = 0
                letzter = (f"PR-Kopf {str(daten.get('headRefOid'))[:12]} hinkt dem "
                           f"eingereihten Stand {kopf[:12]} nach")
                _lebenszeichen(letzter)
                schlafen(takt)
                continue
            namen = {str(lab.get("name")) for lab in daten.get("labels") or []
                     if isinstance(lab, dict)}
            if _vortest_pflicht(repo) and NOTWEG_LABEL not in namen:
                vortest, vgrund = _vortest_zustand(repo, kopf, wartend, merker)
                if vgrund:
                    _lebenszeichen(f"Vortest nicht lesbar: {vgrund}")
                elif vortest in ("failure", "cancelled"):
                    return ("raus", f"ks-vortest rot nach dem Einreihen am Kopf {kopf[:12]}{VORTEST_ROT_HINWEIS}")
            # L8 (B'4.1): jeder Pflicht-Check aus den queue_conditions, nicht nur
            # ks-vortest; rot ohne erfolgreichen/laufenden Lauf gleichen Namens beendet
            # das Warten mit Namen und Kopf (Befund 17-t4422). Das Notweg-Label
            # `ks-notweg` wirkt nur, wo die `.mergify.yml` eine Alternative
            # `label = ks-notweg` fuehrt (Form `kalter-stern`) und nur so weit, wie
            # dieser Regelzweig reicht; Form `ks-bau` kennt keinen Notweg fuer
            # `ks-tests` (Nachbesserung Runde 2).
            for pflicht_name in _queue_pflicht_checks(repo,
                                                       notweg_label=NOTWEG_LABEL in namen):
                if _rollup_rot(daten, pflicht_name):
                    return ("raus", f"Pflicht-Check {pflicht_name} rot am Kopf {kopf[:12]}")
            kommentare = [k for k in daten.get("comments") or [] if isinstance(k, dict)]
            bezug = _einreih_zeit(kommentare)
            for k in kommentare:
                text = str(k.get("body") or "")
                if bezug and _ist_mergify(k) and str(k.get("createdAt") or "") > bezug \
                        and MERGIFY_ABLEHNUNG in text:
                    return ("raus", f"Mergify lehnt Einreihen ab: {gekappt(text.strip(), 300)}")
            # EINREIH-FIX-2: aeltester noch nicht behandelter Abbruch-Kommentar des
            # Bots nach dem eigenen Einreihen (Kopf ist hier schon als eigener belegt).
            abbrueche = sorted(
                (k for k in kommentare if bezug and _ist_mergify(k)
                 and str(k.get("createdAt") or "") > max(bezug, behandelt)
                 and MERGIFY_ABBRUCH in str(k.get("body") or "")),
                key=lambda k: str(k.get("createdAt") or ""))
            abbruch = abbrueche[0] if abbrueche else None
            if str(daten.get("mergeable") or "").upper() == "CONFLICTING":
                return ("raus", "rebase noetig: Mergify meldet Konflikt")
            lauf, lgrund = _mergify_lauf(repo, kopf, wartend, merker)
            if lgrund:
                ende = _fehlschlag(lgrund)
                if ende:
                    return ende
                schlafen(takt)
                continue
            _lebenszeichen(f"Check-Run gelesen (zuletzt: {letzter})", zwischen=True)
            if abbruch is not None:
                atext = str(abbruch.get("body") or "")
                kurz = gekappt(" ".join(atext.split()), 200)
                if MERGIFY_ABBRUCH_PUSH not in atext:
                    return ("raus", f"Mergify hat die Einreihung abgebrochen: {kurz}")
                if neu_eingereiht >= MERGIFY_NEU_EINREIHEN_MAX:
                    return ("raus", (f"Mergify verwirft die Einreihung erneut ({kurz}) — nach "
                                                   f"einmaligem Neu-Einreihen abgebrochen, PR #{nummer} bleibt "
                                                   f"offen, main unberuehrt; Rueckweg: neue Commits pruefen und "
                                                   f"von Hand {MERGIFY_EINREIHEN}"))
                seit = str(abbruch.get("createdAt") or "")
                fehlschlaege = 0
                if lauf is None or str(lauf.get("started_at") or "") < seit:
                    # Kein Zeitwert: Mergify legt den Lauf am neuen Kopf belegt 1–3 s
                    # nach dem Abbruch an (4/4); kommt er nie, bleibt es sichtbar.
                    letzter = (f"Mergify hat die Einreihung verworfen — warte, bis Mergify den "
                               f"Kopf {kopf[:12]} verarbeitet hat, dann einmal neu einreihen")
                    _lebenszeichen(letzter)
                    schlafen(takt)
                    continue
                print(f"[pr-landen] Warteschlange PR #{nummer} ({kopf[:12]}): Mergify hat die "
                      f"Einreihung verworfen ({kurz}) — reihe einmal neu ein", flush=True)
                ein_grund = _pr_einreihen(repo, nummer, kopf, wartend)
                if ein_grund:
                    return ("tot", ein_grund)
                neu_eingereiht += 1
                behandelt = seit
                letzter = f"nach Abbruch einmal neu eingereiht ({MERGIFY_EINREIHEN})"
                schlafen(takt)
                continue
            titel = _mergify_titel(lauf)
            status = str((lauf or {}).get("status") or "").lower()
            # Ereignis-Liste nur, wenn noetig: Label `dequeued` gesetzt, oder ein
            # nicht beendeter Lauf aelter als der Einreih-Kommentar (Audit R1:
            # nach Konflikt bleibt er `in_progress` stehen, Austritt nur am Label).
            alt_offen = lauf is not None and status != "completed" and (
                not bezug or str(lauf.get("started_at") or "") < bezug)
            dequeued: list[str] = []
            if (bezug and MERGIFY_AUSTRITT_LABEL in namen) or alt_offen:
                gelesen, egrund = _dequeued_zeiten(repo, nummer, wartend)
                if gelesen is None:
                    ende = _fehlschlag(egrund)
                    if ende:
                        return ende
                    schlafen(takt)
                    continue
                dequeued = gelesen
                _lebenszeichen(f"Ereignis-Liste gelesen (zuletzt: {letzter})", zwischen=True)
            if alt_offen and _lauf_veraltet(lauf, dequeued):
                # Veralteter Lauf einer frueheren Einreihung: weder Bezug noch
                # Rueckmeldung; die Zeile meldet „ohne Rueckmeldung" (nie still).
                lauf, titel, status = None, "", ""
            if lauf is not None and status != "completed" and not bezug:
                # Eingereiht ohne sichtbaren eigenen Kommentar (z. B. per Haken im
                # Bot-Kommentar): Bezugszeit ist der Beginn des laufenden Check-Runs.
                bezug = str(lauf.get("started_at") or "")
            frisch = lauf is not None and bool(bezug) and (
                status != "completed" or str(lauf.get("completed_at") or "") >= bezug)
            if frisch and status == "completed":
                schluss = str(lauf.get("conclusion") or "").lower()
                if titel.startswith(MERGIFY_AUSTRITT_PRAEFIX) or schluss not in ("success", "neutral"):
                    return ("raus", _austritt_text(lauf))
            if bezug and MERGIFY_AUSTRITT_LABEL in namen:
                neu = [z for z in dequeued if z > bezug]
                if neu:
                    return ("raus", (f"Mergify hat den PR aus der Warteschlange genommen (Label "
                                                   f"{MERGIFY_AUSTRITT_LABEL} {max(neu)}, Check-Run: "
                                                   f"{titel or 'keiner'})"))
            fehlschlaege = 0
            if frisch:
                zeile = f"Mergify: {titel or status}"
            else:
                zeile = (f"Mergify ohne Rueckmeldung seit {uhr() - start:.0f}s — Mergify-Status "
                         f"pruefen (Check-Run „{MERGIFY_CHECK_RUN}“, Statuskommentar am PR) und "
                         f"bei Bedarf neu einreihen ({MERGIFY_EINREIHEN}); an der Schlange vorbei "
                         f"nur, wenn Hans die Regel „Restrict updates“ selbst lockert; oder Strg+C")
            if not bezug:
                zeile += " (eigener Einreih-Kommentar noch nicht sichtbar)"
            letzter = zeile
            _lebenszeichen(zeile)
            schlafen(takt)
    finally:
        print(f"[pr-landen] {abrufe.kontext}: Wartedauer {uhr() - start:.0f} s", flush=True)
        abrufe.schluss()


def _pr_nachziehen_und_nachweisen(repo: str, hauptordner: str, nummer: str,
                                  commit: str) -> PrLandung:
    """W6 E5b (3) — nach `MERGED`: ff-Nachzug + is-ancestor-Nachweis. Laeuft
    immer unter der Sperre G (vom Aufrufer gehalten). Nie BLOCKED: main hat
    sich schon bewegt; scheitert der Nachzug (schmutzig, nicht auf main, nicht
    vorspulbar), ist das NACHZUG_OFFEN mit dem Grund aus
    `_hauptordner_nachziehen`. Ohne `nummer` (schon gelandeter Stand, kein PR
    lesbar) nennt die Meldung den Stand statt einer Nummer."""
    bezug = f"PR #{nummer}" if nummer else f"Stand {commit[:12]}"
    ok, grund = _hauptordner_nachziehen(hauptordner)
    origin_main = _oid(hauptordner, "refs/remotes/origin/main^{commit}")
    gelandet = bool(origin_main) and _git(
        ["-C", hauptordner, "merge-base", "--is-ancestor", commit, origin_main]).returncode == 0
    if not gelandet:
        # SYS-FIXDIENST-01 E1 (6b): der Nachzug kann am Kern-Schalter vor dem Fetch geblockt haben,
        # dann fehlt/veraltet origin/main — der Grund reist mit statt unterzugehen.
        zusatz = "" if ok else f" — Hauptordner-Nachzug: {grund}"
        return PrLandung("INDETERMINATE", f"{bezug} gemerged gemeldet, aber "
                         f"{commit[:12]} ist kein Vorfahre von origin/main{zusatz}", nummer,
                         origin_main, merge_gestartet=True)
    if not ok:
        return PrLandung("NACHZUG_OFFEN", f"{bezug} auf origin/main gelandet "
                         f"(is-ancestor ok), Hauptordner-Nachzug abgebrochen: {grund}",
                         nummer, origin_main, merge_gestartet=True)
    if _oid(hauptordner, "refs/heads/main^{commit}") != origin_main:
        return PrLandung("NACHZUG_OFFEN", f"{bezug} gelandet, Hauptordner-main "
                         "steht nach dem Nachzug nicht auf origin/main", nummer,
                         origin_main, merge_gestartet=True)
    return PrLandung("LANDED", f"{bezug} gelandet (is-ancestor {commit[:12]} "
                     f"in origin/main {origin_main[:12]}), Hauptordner nachgezogen",
                     nummer, origin_main, merge_gestartet=True, kopf=commit)


def _pr_nachzug_unter_g(repo: str, hauptordner: str, nummer: str, commit: str, *,
                        lock_timeout: float, sperre: Callable[[], MainTxnLock] | None,
                        beleg: str) -> PrLandung:
    """W6 E5b (3) — G erst jetzt, nur fuer den ff-Nachzug. main hat sich schon
    bewegt: ein G-Fehler ist NACHZUG_OFFEN, nie BLOCKED. `beleg` nennt in der
    Meldung, woran die Landung erkannt wurde."""
    try:
        g = sperre() if sperre is not None else \
            MainTxnLock(hauptordner, timeout=lock_timeout).__enter__()
    except TimeoutError as exc:
        bezug = f"PR #{nummer}" if nummer else f"Stand {commit[:12]}"
        return PrLandung("NACHZUG_OFFEN", f"{bezug} auf origin gelandet ({beleg}), "
                         f"Sperre G nicht erhaeltlich ({exc}) — "
                         f"Hauptordner nicht nachgezogen", nummer,
                         merge_gestartet=True, kopf=commit)
    try:
        return _pr_nachziehen_und_nachweisen(repo, hauptordner, nummer, commit)
    finally:
        g.__exit__(None, None, None)


class PruefwegUnlesbar(RuntimeError):
    """Regel-Datei, Muster oder Dateiliste nicht lesbar: nicht landen."""


def pruefweg_grund_fehler(grund: str) -> str:
    """Leer = Grund brauchbar, sonst die Meldung."""
    if grund.strip() in ("", PRUEFWEG_PLATZHALTER):
        return "--pruefweg braucht einen eigenen Grund, nicht leer und nicht den Platzhalter."
    return ""


def _pruefweg_lesen(repo: str, *args: str) -> str:
    lauf = _git(list(args), cwd=repo)
    if lauf.returncode != 0:
        raise PruefwegUnlesbar(f"git {' '.join(args)} gescheitert: {gekappt(lauf.stderr.strip(), 300)}")
    return lauf.stdout


def _pruefweg_muster(repo: str) -> list[re.Pattern]:
    """Die `-files ~=`-Muster der `.mergify.yml` auf dem oertlichen origin/main. Keine Regel-Datei, keine Bedingung
    `label = ks-pruefweg` oder kein Muster: leer."""
    _pruefweg_lesen(repo, "rev-parse", "--verify", "origin/main^{commit}")
    if not _pruefweg_lesen(repo, "ls-tree", "--name-only", "origin/main", "--", ".mergify.yml").strip():
        return []
    zeilen = [zeile.strip() for zeile in _pruefweg_lesen(repo, "show", "origin/main:.mergify.yml").splitlines()]
    # Ohne die Label-Bedingung sind `-files`-Zeilen eigene Regeln des Repos.
    bedingung = r"""-\s+(['"]?)label\s*=\s*%s\1(?:\s+#.*)?""" % re.escape(PRUEFWEG_LABEL)
    if not any(re.fullmatch(bedingung, inhalt) for inhalt in zeilen):
        return []
    muster = []
    for inhalt in zeilen:
        if not re.match(r"""-\s+['"]?-files\b""", inhalt):
            continue
        treffer = re.fullmatch(r"""-\s+(['"]?)-files\s*~=\s*(\S+?)\1(?:\s+#.*)?""", inhalt)
        if not treffer or treffer.group(2).startswith(("'", '"')):
            raise PruefwegUnlesbar(f"Muster in .mergify.yml nicht lesbar: {inhalt}")
        try:
            muster.append(re.compile(treffer.group(2)))
        except re.error as exc:
            raise PruefwegUnlesbar(f"Muster in .mergify.yml nicht lesbar: {inhalt} ({exc})") from exc
    return muster


def pruefweg_dateien(repo: str, commit: str) -> list[str]:
    """Dateien von `commit` gegenueber origin/main, die eine `-files ~=`-Zeile der `.mergify.yml` auf origin/main
    treffen (dort gilt die Regel). Ohne Muster: leer. Alte Pfade von Umbenennungen und Loeschungen zaehlen mit."""
    muster = _pruefweg_muster(repo)
    if not muster:
        return []
    namen = _pruefweg_lesen(repo, "diff", "--name-only", "--no-renames", "-z", f"origin/main...{commit}").split("\0")
    return sorted(n for n in namen if n and any(m.search(n) for m in muster))


def zweig_steht_auf(repo: str, zweig: str, commit: str) -> bool:
    """True nur, wenn `origin/<zweig>` lesbar ist und auf `commit` steht."""
    ls = _ls_remote_begrenzt(repo, zweig)
    return ls.returncode == 0 and (ls.stdout.split() or [""])[0] == (_oid(repo, f"{commit}^{{commit}}") or commit)


def _pruefweg_kopf_fehler(repo: str, nummer: str, commit: str, gh, zweig: str = "",
                          traegt_label: bool = False) -> tuple[str, bool]:
    """(Grund, unbelegt). Leerer Grund = der Antrag steht auf `commit`. `unbelegt`: der Antrag hat einen anderen Kopf
    und `origin/<zweig>` steht nicht nachweislich auf `commit`. Hinkt nur der PR-Kopf nach (`origin/<zweig>` steht schon
    auf `commit`), wird er im Takt erneut gelesen, mit Lebenszeichen wie beim Warten auf die Warteschlange.
    Das Warten endet mit Grund, sobald der Antrag nicht mehr offen ist. Mit `traegt_label` gilt schon eine gescheiterte
    Zweig-Abfrage als unbelegt und endet sofort; ohne Label wird sie im Takt wiederholt."""
    soll = _oid(repo, f"{commit}^{{commit}}")
    if not soll:
        return f"Commit {commit} nicht lesbar", False
    fehlschlaege, gemeldet = 0, None
    while True:
        out = _gh_ueber(_gh if gh is None else gh, ["pr", "view", nummer, "--json", "headRefOid,state"], repo)
        if out.returncode != 0:
            return f"Kopf von PR #{nummer} nicht lesbar: {gekappt(out.stderr.strip(), 200)}", False
        try:
            antwort = json.loads(out.stdout)
            kopf, zustand = antwort["headRefOid"], antwort["state"]
        except (ValueError, KeyError, TypeError):
            return f"Kopf von PR #{nummer} nicht lesbar: Antwort ohne headRefOid und state", False
        if kopf == soll:
            return "", False
        abweichung = f"PR #{nummer} steht auf {str(kopf)[:12]}, geprueft ist {soll[:12]}"
        if not zweig:
            return abweichung, False
        if zustand != "OPEN":
            unbelegt = traegt_label and not zweig_steht_auf(repo, zweig, commit)
            return f"{abweichung}; der Antrag ist nicht mehr offen ({zustand})", unbelegt
        ls = _ls_remote_begrenzt(repo, zweig)
        if ls.returncode != 0:
            fehlschlaege += 1
            if traegt_label or fehlschlaege >= KS_GATE_FEHLABFRAGEN:
                return f"{abweichung}; ls-remote origin gescheitert: {gekappt(ls.stderr.strip(), 200)}", traegt_label
        elif (ls.stdout.split() or [""])[0] != soll:
            return abweichung, True
        else:
            fehlschlaege = 0
        jetzt = time.monotonic()
        if gemeldet is None or jetzt - gemeldet >= KS_GATE_LEBENSZEICHEN_SECONDS:
            print(f"[landen] wartet: PR-Kopf {str(kopf)[:12]} hinkt dem geprueften Stand {soll[:12]} nach", flush=True)
            gemeldet = jetzt
        time.sleep(KS_GATE_TAKT_SECONDS)


def pruefweg_freigeben(repo: str, nummer: str, commit: str, grund: str | None, *, gh=None, zweig: str = "",
                       behalten: bool = False) -> str:
    """Urteil unmittelbar vor dem Einreihen, gegen das hier geholte origin/main; einzige Stelle, die PRUEFWEG_LABEL
    setzt, und nur, wenn der Antrag vor und nach dem Setzen auf `commit` steht. `grund` ist der bereits vermerkte
    Grund (`landen`: Kommentar am Ticket), None = keiner vermerkt. Repos ohne die Regel bleiben unberuehrt.
    Leer = nichts zu melden, sonst der Grund, nicht einzureihen.
    Ohne `gh` warten die Abrufe an einer Abrufgrenze. Mit `zweig` wird ein nachhinkender PR-Kopf abgewartet.
    Traegt der Antrag das Label (nach dem Setzen oder mit `behalten`), geht es ab, sobald sein Kopf abweicht und
    `origin/<zweig>` nicht nachweislich auf `commit` steht.
    `behalten` (der Antrag wartete schon gueltig): bei einem Fehler nach dem Setzen bleibt das Label nur, wenn
    `origin/<zweig>` nachweislich auf `commit` steht."""
    if gh is None:
        gh = _gh_wartend(time.sleep, time.monotonic)
    try:
        if not _pruefweg_muster(repo):
            return ""
        holen = _git(["fetch", "origin", "main"], cwd=repo)
        if holen.returncode != 0:
            return f"fetch origin main gescheitert: {gekappt(holen.stderr.strip(), 300)}"
        dateien = pruefweg_dateien(repo, commit)
    except PruefwegUnlesbar as exc:
        return str(exc)
    if not dateien:
        return ""
    if pruefweg_grund_fehler(grund or ""):
        return (f"Aenderungen an den Pruefungen brauchen das Label {PRUEFWEG_LABEL} und einen vermerkten Grund "
                f"({', '.join(dateien)}); erneut mit `landen --pruefweg \"{PRUEFWEG_PLATZHALTER}\"`"
                ).encode("cp1252", "backslashreplace").decode("cp1252")
    fehler, unbelegt = _pruefweg_kopf_fehler(repo, nummer, commit, gh, zweig, traegt_label=behalten)
    # Vor dem Setzen geht nur das Label eines wartenden Antrags ab, dessen Kopf unbelegt abweicht.
    abnehmen = behalten and unbelegt
    if not fehler:
        fehler = labels_setzen(repo, nummer, (PRUEFWEG_LABEL,), gh=gh)
        if fehler:
            return fehler
        fehler, unbelegt = _pruefweg_kopf_fehler(repo, nummer, commit, gh, zweig, traegt_label=True)
        abnehmen = bool(fehler) and (not behalten or unbelegt or not zweig_steht_auf(repo, zweig, commit))
    if abnehmen:
        ab = labels_setzen(repo, nummer, (), (PRUEFWEG_LABEL,), gh=gh)
        if ab:
            fehler += f"; Label {PRUEFWEG_LABEL} nicht abgenommen: {ab}"
    return fehler


def labels_setzen(repo: str, nummer: str, add: Sequence[str] = (),
                  entfernen: Sequence[str] = (), *, gh=None) -> str:
    """W3 (E3.2): Labels an einem PR setzen/entfernen — EINE Stelle (`_gh`).
    Fehlende Labels werden vorher mit `gh label create --force` angelegt (sonst
    scheitert `--add-label` auf einem frischen Repo). Leer = ok, sonst der Grund
    (nie still; der Aufrufer meldet ihn). `gh`: gh-Aufrufer (Vorgabe Modul-`_gh`)."""
    gh = _gh if gh is None else gh
    for name in add:
        anl = _gh_ueber(gh, ["label", "create", name, "--force"], repo)
        if anl.returncode != 0:
            return f"gh label create {name} gescheitert: {gekappt(anl.stderr.strip(), 200)}"
    args = ["pr", "edit", nummer]
    for name in add:
        args += ["--add-label", name]
    for name in entfernen:
        args += ["--remove-label", name]
    if len(args) == 3:
        return ""
    out = _gh_ueber(gh, args, repo)
    if out.returncode != 0:
        return f"gh pr edit (Labels) gescheitert: {gekappt(out.stderr.strip(), 200)}"
    return ""


def _queue_conditions_regeln(repo: str) -> list[list[str]]:
    """Liest die direkten Listen-Eintraege jeder `queue_conditions`-Regel der
    `.mergify.yml` des Ordners (eine Regel = ein Block).

    Einfacher Zeilen-Leser wie das fruehere `_vortest_pflicht` (Plan B'4.1,
    Testgrenze Parser): direkte Eintraege mit und ohne Anfuehrungszeichen und
    Zeilen-Kommentar; verschachtelte Bloecke (`or:`/`and:`) werden uebersprungen.
    Fehlende oder unlesbare Datei -> `[]` mit lauter Meldung auf stderr (Pfad,
    Grund, Konsequenz; Audit-Nachbesserung Runde 1, Router-Gegenposition Runde 2:
    Warten laeuft mit ausgewiesener Konsequenz weiter)."""
    pfad = os.path.join(repo, ".mergify.yml")
    try:
        with open(pfad, encoding="utf-8") as datei:
            zeilen = datei.readlines()
    except (OSError, UnicodeError) as exc:
        print(f"[pr-landen] .mergify.yml nicht lesbar: {pfad} ({exc}) — "
              f"Pflicht-Checks nicht ueberwacht (Wert: 0 Pflicht-Check-Namen; "
              f"Quelle: Datei fehlt oder ist nicht lesbar; Konsequenz: ein roter "
              f"Pflicht-Check beendet das Warten nicht, es laeuft mit Lebenszeichen "
              f"ohne Frist weiter)", file=sys.stderr, flush=True)
        return []
    regeln: list[list[str]] = []
    aktuell: list[str] | None = None
    einzug = None
    block_einzug = None
    for zeile in zeilen:
        inhalt = zeile.strip()
        if not inhalt or inhalt.startswith("#"):
            continue
        tiefe = len(zeile) - len(zeile.lstrip())
        if einzug is not None and tiefe <= einzug:
            einzug = None
            block_einzug = None
            aktuell = None
        if einzug is None:
            if re.fullmatch(r"queue_conditions\s*:\s*(?:#.*)?", inhalt):
                einzug = tiefe
                aktuell = []
                regeln.append(aktuell)
            continue
        if block_einzug is not None:
            if tiefe > block_einzug:
                continue
            block_einzug = None
        if inhalt.endswith(":"):
            # Verschachtelter Block (`or:`/`and:` oder ein Mapping-Eintrag):
            # seine tieferen Zeilen sind Bedingungen eigener Art (Testgrenze
            # Parser, L8) und werden uebersprungen.
            block_einzug = tiefe
            continue
        if inhalt.startswith("-"):
            rest = inhalt[1:].strip()
            zitat = re.fullmatch(r"(['\"])(.*?)\1\s*(?:#.*)?", rest)
            if zitat:
                kern = zitat.group(2).strip()
            else:
                kern = re.split(r"\s+#", rest, maxsplit=1)[0].strip()
            if aktuell is not None:
                aktuell.append(kern)
    return regeln


def _wert_entquoten(wert: str) -> str:
    wert = wert.strip()
    if len(wert) >= 2 and wert[0] in "'\"" and wert[-1] == wert[0]:
        return wert[1:-1].strip()
    return wert


def _queue_pflicht_checks(repo: str, *, notweg_label: bool = False) -> list[str]:
    """L8 (B'4.1): Namen aller Pflicht-Checks aus den direkten
    `- check-success = <Name>`-Zeilen der `queue_conditions` der
    `.mergify.yml` des Ordners, in Lesereihenfolge, ohne Doppelte.

    Einfacher Zeilen-Leser (Testgrenze Parser): erfasst `check-success = Name`
    in direkter Liste, mit und ohne Anfuehrungszeichen und Zeilen-Kommentar;
    NICHT ausgewertet werden `or:`-Bloecke, `label = …`-Bedingungen und alles in
    `merge_conditions` (dort wartet `landen` weiter mit Lebenszeichen, kein
    stiller Ausstieg).

    `notweg_label=True` (PR traegt `ks-notweg`): das Label wirkt nur, wenn die
    `queue_conditions` eine Alternative `label = ks-notweg` enthalten (Form
    `kalter-stern`, Nachbesserung Runde 2) — und dann nur so weit, wie dieser
    Regelzweig reicht (die Check-Namen der Notweg-Regel; hat sie keinen, none).
    Ohne diese Alternative (Form `ks-bau`) bleibt die volle Namen-Liste: ein
    Label schaltet dort keinen Pflicht-Check ab.

    Wert `[]` bei fehlender oder unlesbarer Datei (Quelle: Plan-Abschnitt B'4.1
    und Test 33). Das ist NICHT still (Audit-Nachbesserung Runde 1): Pfad und
    Grund gehen auf stderr, und das Warten laeuft nur mit ausgewiesener
    Konsequenz weiter — Wert: 0 Pflicht-Check-Namen; Quelle: `.mergify.yml`
    fehlt oder ist nicht lesbar; Konsequenz: ein roter Pflicht-Check kann das
    Warten nicht beenden, es laeuft mit Lebenszeichen und ohne Frist weiter
    (nie still gruen).

    Ein Name darf Leerzeichen tragen (`check-success = build and test`, bis
    Zeilenende bzw. bis zum schliessenden Anfuehrungszeichen), siehe Test 33."""
    regeln = _queue_conditions_regeln(repo)
    if notweg_label:
        notweg_regeln = [regel for regel in regeln
                         if any(_ist_notweg_label(eintrag) for eintrag in regel)]
        if notweg_regeln:
            regeln = notweg_regeln
    namen: list[str] = []
    for regel in regeln:
        for eintrag in regel:
            treffer = re.fullmatch(r"check-success\s*=\s*(.+)", eintrag)
            if not treffer:
                continue
            name = _wert_entquoten(treffer.group(1))
            if name and name not in namen:
                namen.append(name)
    return namen


def _ist_notweg_label(eintrag: str) -> bool:
    treffer = re.fullmatch(r"label\s*=\s*(.+)", eintrag)
    return bool(treffer) and _wert_entquoten(treffer.group(1)) == NOTWEG_LABEL


def _vortest_pflicht(repo: str) -> bool:
    """Nur Queue-Bedingungen im Arbeitsbaum aktivieren die Vorpruefung (L8:
    Spezialfall von `_queue_pflicht_checks`)."""
    return "ks-vortest" in _queue_pflicht_checks(repo)


def _vortest_schalter(repo: str, gh=None) -> tuple[str | None, str]:
    out = _gh_ueber(_gh if gh is None else gh, ["variable", "get", "KS_VORTEST"], repo)
    if out.returncode:
        # gh variable get meldet: "variable NAME was not found" (Probe #2683).
        fehler = out.stderr.strip()
        if fehler.lower() == "variable ks_vortest was not found":
            return "aus", ""
        return None, f"KS_VORTEST nicht lesbar: {fehler}"
    wert = out.stdout.strip()
    if wert in ("an", "aus"):
        return wert, ""
    return None, f"KS_VORTEST hat ungueltigen Wert: {wert!r}"


def _vortest_zustand(repo: str, kopf: str, gh=None, merker=None) -> tuple[str, str]:
    url = f"repos/{{owner}}/{{repo}}/commits/{kopf}/check-runs?check_name={VORTEST_CHECK}"
    if merker is None:
        daten, grund = _gh_json(["api", url], repo, gh)
    else:
        daten, _, grund = _gh_bedingt(url, merker, gh, cwd=repo)
    if not isinstance(daten, dict) or not isinstance(daten.get("check_runs"), list):
        return "", grund or "Vortest-Check-Runs unlesbar"
    laeufe = [lauf for lauf in daten["check_runs"]
              if isinstance(lauf, dict) and lauf.get("name") == VORTEST_CHECK]
    if not laeufe:
        return "fehlt", ""
    lauf = max(laeufe, key=lambda x: (str(x.get("started_at") or ""), x.get("id", 0)))
    status = lauf.get("status")
    if status in ("queued", "in_progress", "waiting", "pending"):
        return "laufend", ""
    if status == "completed":
        ergebnis = lauf.get("conclusion")
        if ergebnis in ("success", "cancelled"):
            return ergebnis, ""
        if ergebnis in ("failure", "timed_out", "action_required", "startup_failure"):
            return "failure", ""
        if ergebnis in ("skipped", "neutral"):
            return "skipped", ""
    return "", f"Unbekannter Vortest-Zustand: {status!r}, {lauf.get('conclusion')!r}"


def _vortest_vorpruefung(repo, nummer, kopf, *, takt=None, schlafen=time.sleep,
                         uhr=time.monotonic) -> str:
    """Alle gh-Abrufe der Vorpruefung warten bei Limit-Meldung im festen Takt
    (KS_LIMIT_TAKT_SECONDS) statt BLOCKED; jeder andere Fehler bleibt sofort Grund.
    Der wartende gh-Aufrufer wird einmal gebaut und durchgereicht; `wm._gh` bleibt
    unberuehrt (kein Modul-Tausch, Audit Runde 1)."""
    wartend = _gh_wartend(schlafen, uhr)
    return _vortest_vorpruefung_innen(repo, nummer, kopf, takt, schlafen, wartend, uhr=uhr)


def _vortest_vorpruefung_innen(repo, nummer, kopf, takt, schlafen, gh, *, uhr=time.monotonic) -> str:
    merker = {}
    start = uhr()
    abrufe = _Abrufe(gh, f"Vortest {kopf[:12]}")
    gh = abrufe
    if not _vortest_pflicht(repo):
        return ""
    schalter, grund = _vortest_schalter(repo, gh)
    if schalter is None:
        return grund
    if schalter == "aus":
        grund = labels_setzen(repo, nummer, add=[NOTWEG_LABEL], gh=gh)
        if grund:
            return grund
        print("[pr-landen] Vortest-Schalter aus: Notweg-Label gesetzt, Vortest wird nicht ausgewertet", flush=True)
        return ""
    grund = labels_setzen(repo, nummer, entfernen=[NOTWEG_LABEL], gh=gh)
    if grund and not (NOTWEG_LABEL in grund.lower() and "not found" in grund.lower()):
        return grund
    takt = KS_GATE_TAKT_SECONDS if takt is None else takt
    neu = False
    fehlrunden = 0
    lauf_fehlt = False
    anleitung = ('neuen Commit pushen (z. B. leerer Commit „vortest neu“) und erneut landen, '
                 'oder Hans setzt KS_VORTEST=aus (Notweg)')
    try:
        while True:
            zustand, grund = _vortest_zustand(repo, kopf, gh, merker)
            print(f"[pr-landen] Vortest {kopf[:12]}: {zustand or grund}; Takt {takt}s; {abrufe}", flush=True)
            if grund:
                return grund
            if zustand == "success":
                return ""
            if zustand in ("failure", "cancelled"):
                return f"ks-vortest rot am Kopf {kopf[:12]}{VORTEST_ROT_HINWEIS}"
            if zustand in ("skipped", "fehlt"):
                if not neu:
                    daten, _, grund = _gh_bedingt(
                        f"repos/{{owner}}/{{repo}}/actions/workflows/{VORTEST_WORKFLOW}/runs"
                        f"?head_sha={kopf}&per_page=1&exclude_pull_requests=true", merker, gh, cwd=repo)
                    laeufe = daten.get("workflow_runs") if isinstance(daten, dict) else None
                    if isinstance(laeufe, list):
                        laeufe = [{"databaseId": r.get("id"), "status": r.get("status"),
                                   "conclusion": r.get("conclusion")} if isinstance(r, dict) else r
                                  for r in laeufe[:1]]
                    if grund or not isinstance(laeufe, list):
                        return f"Vortest-Lauf nicht lesbar oder fehlt ({grund}): {anleitung}"
                    if not laeufe:
                        if lauf_fehlt:
                            return f"Vortest-Lauf nicht lesbar oder fehlt ({grund}): {anleitung}"
                        lauf_fehlt = True
                        schlafen(takt)
                        continue
                    lauf_fehlt = False
                    lauf = laeufe[0]
                    if not isinstance(lauf, dict) or not lauf.get("databaseId"):
                        return f"Vortest-Lauf nicht lesbar oder fehlt ({grund}): {anleitung}"
                    if lauf.get("status") in ("queued", "in_progress", "waiting", "pending", "requested"):
                        fehlrunden = 0
                        schlafen(takt)
                        continue
                    if lauf.get("status") != "completed":
                        return f"Vortest-Lauf hat unbekannten Status {lauf.get('status')!r}: {anleitung}"
                    out = _gh_ueber(gh, ["run", "rerun", str(laeufe[0]["databaseId"])], repo)
                    if out.returncode:
                        return f"Vortest-Neustart gescheitert ({out.stderr.strip()}): {anleitung}"
                    neu = True
                else:
                    fehlrunden += 1
                    # Wert 2 Runden; Quelle GL-5 Bauplan Grenzwerte, ⚠ BAUCH;
                    # Konsequenz: danach BLOCKED statt endlosem Warten auf den Check.
                    if fehlrunden >= 2:
                        return f"Vortest nach Neustart weiterhin {zustand}: {anleitung}"
            else:
                fehlrunden = 0
            schlafen(takt)
    finally:
        print(f"[pr-landen] {abrufe.kontext}: Wartedauer {uhr() - start:.0f} s", flush=True)
        abrufe.schluss()


def _vortest_ausreihen(repo: str, nummer: str) -> None:
    """L8 (B'4.1): ausreihen bei JEDER `queue_conditions`-Regel mit Check-Namen
    (`_queue_pflicht_checks`), nicht nur bei `ks-vortest` — sonst bleibt ein
    roter, eingereihter Antrag in der Schlange von `ks-bau` stehen."""
    if _queue_pflicht_checks(repo):
        aus = _gh(["pr", "comment", nummer, "--body", MERGIFY_AUSREIHEN], repo)
        if aus.returncode:
            print(f"[pr-landen] Ausreihen gescheitert: {aus.stderr.strip()}", file=sys.stderr, flush=True)


def pr_landen(repo: str, hauptordner: str, branch: str, commit: str, *,
              titel: str, text: str = "",
              lock_timeout: float = 180.0,
              sperre: Callable[[], MainTxnLock] | None = None,
              labels: Sequence[str] = ()) -> PrLandung:
    """E2.1 / W6 E5b — Landen per Pull-Request ueber die Mergify-Warteschlange.

    Ablauf: Vorpruefung Hauptordner (main, getrackt sauber, nicht origin voraus)
    -> fetch origin -> Konflikt-Vorpruefung `merge-tree origin/main commit`
    -> Push `commit` auf `refs/heads/<branch>` mit --force-with-lease gegen den
    per ls-remote gelesenen Stand -> `gh pr create`/`gh pr ready` -> ohne
    Warten sofort Einreihen (`@mergifyio queue`,
    `_pr_einreihen`) -> Warten, bis Mergify zusammenfuehrt oder herausnimmt
    (`_warteschlange_abwarten`) -> unter G fetch + merge --ff-only origin/main
    im Hauptordner -> Nachweis `merge-base --is-ancestor commit origin/main`.
    Konflikt -> BLOCKED „rebase noetig", main unberuehrt.
    W6 B3 (strikte Warteschlange): am PR wird auf KEINE Pruefung gewartet.
    `ks-gate`, `gitleaks`, `ks-papier`, `ks-tests` laufen genau einmal im
    Mergify-Pruefzweig `mergify/merge-queue/*` auf frischem main, bei Bedarf
    gebuendelt (.mergify.yml). Pflicht ist die Merge-Bedingung in .mergify.yml;
    das Ruleset von `main` wird nicht gelesen (W6-W5, Beispiele 17–19).
    W6 E5b/E6: KEIN `gh pr merge` und kein stiller Rueckfall darauf. Nimmt
    Mergify den PR heraus (Konflikt, rote Pruefung in der Warteschlange,
    Ablehnung) -> BLOCKED „… main unberuehrt" (die Aenderung dieses PR ist
    nicht auf main). Antwortet Mergify nicht, wartet das Werkzeug sichtbar;
    Rueckweg: Mergify-Status pruefen (Check-Run „Mergify Merge Queue",
    Statuskommentar am PR) und bei Bedarf neu einreihen; an der Schlange vorbei
    nur, wenn Hans die Regel „Restrict updates“ selbst lockert. `MERGED` gilt
    als gelandet, egal wer zusammengefuehrt hat. `merge_gestartet=True` ab dem
    Einreihen (Mergify kann ab da landen).

    Sperre G nur fuer den Nachzug (W6 E5b (3)): Push, PR, Einreihen und
    Warten auf Mergify laufen OHNE G. Erst nach `MERGED`
    wird G genommen (`sperre()` = vom Aufrufer gelieferter, fristgebundener
    Erwerb, z. B. `_g_nehmen` im publish_candidate; sonst MainTxnLock mit
    `lock_timeout`). Ist G dann nicht erhaeltlich -> NACHZUG_OFFEN („auf
    origin gelandet"), nie BLOCKED: main hat sich schon bewegt.
    SICHERHEIT: G schuetzt das LOKALE main (Hauptordner) und dessen Referenzen.
    Bis zum Nachzug schreibt dieser Weg lokal nichts an main: der Push geht auf
    den eigenen Zweig auf origin (--force-with-lease gegen den gelesenen
    Stand), PR, Einreihen und Warten sind GitHub-Zustand. Mergify ordnet die
    Landungen selbst und prueft jeden PR am kombinierten Stand; der
    Landungs-Nachweis ist `is-ancestor` gegen origin/main. Der einzige lokale
    main-Schreiber (ff-Nachzug, prueft selbst schmutzig/nicht vorspulbar)
    laeuft unter G.

    W-SCHLANK-W6-DOPPELPR: fetch, Push und PR-Anlage laufen unter dem kurzen
    Zweig-Schloss `_zweig_schloss`, ein zweiter Lauf desselben Zweigs wartet
    dort und findet danach den PR des ersten; das Schloss wird nie zusammen mit
    G gehalten. Liegt `commit` schon auf origin/main, endet der Lauf als gelandet
    (kein neuer PR, Nachzug unter G).
    """
    # --- Vorpruefung: nichts geht nach aussen, solange der Nachzug sicher scheitern wuerde.
    if _current_branch(hauptordner) != "main":
        return PrLandung("BLOCKED", f"Hauptordner {hauptordner} steht nicht auf main — kein PR-Landen")
    status = _git(["-C", hauptordner, "status", "--porcelain", "--untracked-files=no"])
    if status.returncode != 0 or status.stdout.strip():
        return PrLandung("BLOCKED", "Hauptordner hat getrackte lokale Aenderungen — "
                                    "nicht vorspulbar, kein PR-Landen, nichts ueberschrieben")
    gelandet = False        # W-SCHLANK-W6-DOPPELPR E1: `commit` liegt schon auf origin/main
    push_erfolgt = False
    try:
        with _zweig_schloss(repo, branch):
            fetch = _git(["-C", hauptordner, "fetch", "origin", "main"])
            if fetch.returncode != 0:
                return PrLandung("BLOCKED", f"fetch origin main gescheitert: {gekappt(fetch.stderr.strip(), 200)}")
            origin_vorher = _oid(hauptordner, "refs/remotes/origin/main^{commit}")
            lokal = _oid(hauptordner, "refs/heads/main^{commit}")
            if not origin_vorher or not lokal:
                return PrLandung("BLOCKED", "main oder origin/main nicht lesbar")
            if _git(["-C", hauptordner, "merge-base", "--is-ancestor", lokal,
                     origin_vorher]).returncode != 0:
                return PrLandung("BLOCKED", "Hauptordner-main hat Commits, die origin/main nicht "
                                            "hat — nicht vorspulbar; zuerst klaeren (zwei Schreiber?)")
            # --- Erkennen „schon gelandet", erste Stelle: am frisch geholten Stand.
            nachweis = _git(["-C", hauptordner, "merge-base", "--is-ancestor", commit,
                             origin_vorher])
            if nachweis.returncode not in (0, 1):
                return PrLandung("BLOCKED", "Nachweis „schon gelandet“ gescheitert: "
                                 f"{gekappt(nachweis.stderr.strip(), 200)} — nichts gepusht, "
                                 "main unberuehrt")
            gelandet = nachweis.returncode == 0
            if not gelandet:
                mt = _git(["-C", repo, "merge-tree", "--write-tree", "--name-only",
                           origin_vorher, commit])
                if mt.returncode == 1:
                    # Ausgabe: Baum-OID, dann die konfliktbehafteten Pfade bis zur Leerzeile.
                    konflikt = []
                    for zeile in mt.stdout.splitlines()[1:]:
                        if not zeile.strip():
                            break
                        konflikt.append(zeile.strip())
                    return PrLandung("BLOCKED", "rebase noetig: Konflikt mit origin/main"
                                     + (f" ({', '.join(konflikt[:5])})" if konflikt else "")
                                     + " — main unberuehrt")
                if mt.returncode != 0:
                    return PrLandung("BLOCKED", f"Konflikt-Vorpruefung gescheitert: {gekappt(mt.stderr.strip(), 200)}")
                # --- Zweig-Push mit Lease gegen den gelesenen Fern-Stand (leer = darf nicht existieren).
                ls = _git(["-C", repo, "ls-remote", "origin", f"refs/heads/{branch}"])
                if ls.returncode != 0:
                    return PrLandung("BLOCKED", f"ls-remote origin gescheitert: {gekappt(ls.stderr.strip(), 200)}")
                alt = (ls.stdout.split() or [""])[0]
                push = _git(["-C", repo, "push", f"--force-with-lease=refs/heads/{branch}:{alt}",
                             "origin", f"{commit}:refs/heads/{branch}"])
                if push.returncode != 0:
                    return PrLandung("BLOCKED", f"Zweig-Push gescheitert: {gekappt(push.stderr.strip(), 300)}")
                push_erfolgt = True
                # --- PR anlegen bzw. offenen PR bereit machen.
                pr = _gh_pr_lesen(repo, branch)
                if pr is not None and pr.get("state") == "MERGED":
                    # Erkennen „schon gelandet", zweite Stelle: der Merge fiel zwischen
                    # fetch und diesem Lesen, oder es ist ein alter PR gleichen Zweignamens.
                    hol = _git(["-C", hauptordner, "fetch", "origin", "main"])
                    if hol.returncode != 0:
                        return PrLandung("BLOCKED", "fetch origin main nach MERGED gescheitert: "
                                         f"{gekappt(hol.stderr.strip(), 200)} — Zweig {branch} "
                                         "ist gepusht, kein PR angelegt")
                    nachweis = _git(["-C", hauptordner, "merge-base", "--is-ancestor", commit,
                                     "refs/remotes/origin/main"])
                    if nachweis.returncode not in (0, 1):
                        return PrLandung("BLOCKED", "Nachweis „schon gelandet“ gescheitert: "
                                         f"{gekappt(nachweis.stderr.strip(), 200)} — Zweig "
                                         f"{branch} ist gepusht, kein PR angelegt")
                    gelandet = nachweis.returncode == 0
                if not gelandet and (pr is None or pr.get("state") != "OPEN"):
                    neu = _gh(["pr", "create", "--base", "main", "--head", branch,
                               "--title", titel, "--body", text or titel], repo)
                    if neu.returncode != 0:
                        return PrLandung("BLOCKED", f"gh pr create gescheitert: {gekappt(neu.stderr.strip(), 300)}")
                    pr = _gh_pr_lesen(repo, branch)
                    if pr is None or pr.get("state") != "OPEN":
                        return PrLandung("BLOCKED", "PR nach gh pr create nicht als offen lesbar")
    except ZweigSchlossFehler as exc:
        return PrLandung("BLOCKED", f"Zweig-Schloss nicht anlegbar ({exc}) — nichts gepusht, "
                                    "main unberuehrt")
    if gelandet:
        daten = _gh_pr_lesen(repo, branch)
        nummer = str(daten.get("number", "")) if daten else ""
        zeile = f"[pr-landen] Stand {commit[:12]} ist schon auf origin/main — kein neuer PR"
        if push_erfolgt:
            zeile += "; der Push dieses Laufs war vorher erfolgt, der Zweig liegt ohne PR auf origin"
        print(zeile, flush=True)
        return _pr_nachzug_unter_g(repo, hauptordner, nummer, commit, lock_timeout=lock_timeout,
                                   sperre=sperre, beleg="is-ancestor gegen origin/main")
    nummer = str(pr.get("number", ""))
    if not nummer:
        return PrLandung("BLOCKED", "PR-Nummer nicht lesbar")
    if labels:      # W3 (E3.2): Labels des Aufrufers (z. B. weg:schlank, rebase:<n>)
        lgrund = labels_setzen(repo, nummer, labels)
        if lgrund:
            return PrLandung("BLOCKED", lgrund, nummer)
    if pr.get("isDraft"):
        bereit = _gh(["pr", "ready", nummer], repo)
        if bereit.returncode != 0:
            return PrLandung("BLOCKED", f"gh pr ready gescheitert: {gekappt(bereit.stderr.strip(), 300)}", nummer)
    # --- W6 B3: KEIN Pruef-Warten am PR (Hans 2026-10-28: „niemals zweimal pruefen");
    # die Pruefungen laufen genau einmal im Mergify-Pruefzweig mergify/merge-queue/*.
    # W6-W5 (Beispiele 17–19): das Ruleset wird nicht gelesen, Pflicht ist die
    # Merge-Bedingung in .mergify.yml.
    print("[pr-landen] kein Pruef-Warten am PR — die Pruefungen laufen einmal im "
          "Pruefzweig der Warteschlange", flush=True)
    # --- W6 E5b (1): Einreihen in die Mergify-Warteschlange (ohne G).
    ein_grund = _pr_einreihen(repo, nummer, commit)
    if ein_grund:
        # Ein abgebrochener Kommentar-Aufruf (Zeitgrenze) kann trotzdem
        # angekommen sein: darum merge_gestartet und der Hinweis im Text.
        return PrLandung("BLOCKED", f"{ein_grund} — PR #{nummer} bleibt offen (kam der "
                         f"Kommentar doch an, kann er spaeter ohne Nachzug landen), "
                         f"main unberuehrt", nummer, merge_gestartet=True, kopf=commit)
    # --- W6 E5b (2): Warten auf Mergify (ohne G, ohne Gesamt-Frist).
    ende, ende_grund = _warteschlange_abwarten(repo, nummer, commit, zweig=branch)
    if ende != "merged":
        if "main unberuehrt" in ende_grund:
            # EINREIH-FIX-2: der Grund nennt PR-Zustand und main schon selbst
            # (Beispiel 23) — kein doppelter Zusatz.
            return PrLandung("BLOCKED", ende_grund, nummer, merge_gestartet=True,
                             kopf=commit)
        pr_rest = ("bleibt geschlossen" if ende_grund.startswith("PR geschlossen")
                   else "bleibt offen")
        return PrLandung("BLOCKED", f"{ende_grund} — PR #{nummer} {pr_rest}, "
                         f"main unberuehrt", nummer, merge_gestartet=True, kopf=commit)
    print(f"[pr-landen] {ende_grund}")
    # --- W6 E5b (3): Nachzug unter G.
    return _pr_nachzug_unter_g(repo, hauptordner, nummer, commit, lock_timeout=lock_timeout,
                               sperre=sperre, beleg="GitHub meldet MERGED")


def _current_branch(worktree: str) -> str:
    return _git(["-C", worktree, "branch", "--show-current"]).stdout.strip()


def main(argv=None) -> int:
    """W-ABBAU-4C: die frueheren Kommandos (pull-main, refresh-branch, tiered-sync,
    loesch-konflikt, select-strategy, merge, delete-branch, push-github, selftest)
    gibt es nicht mehr. Ein alter Aufruf endet laut statt still mit Exit 0."""
    args = list(sys.argv[1:] if argv is None else argv)
    print(f"welle_merge.py: kein Kommando mehr ({' '.join(args) or 'ohne Argument'}). "
          "Der lokale Schreibweg ist entfernt (W-ABBAU-4C); gelandet wird nur per "
          "Pull-Request: python scripts/ticket_sitzung.py landen <nr>.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
