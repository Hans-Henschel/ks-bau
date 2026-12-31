#!/usr/bin/env python3
"""#5840: zieht den Klon, aus dem der Herzschlag laeuft, ff-only nach.

Erste Aktion der Anmelde-Aufgabe, vor `anmelden`; laeuft unter pythonw.exe (stderr
kann None sein). Endet immer mit 0, damit ein Fehler hier `anmelden` nicht aufhaelt.
Der Klon leitet sich aus `__file__` ab. Zeilen in `herzschlag_runner.jsonl`:
`nachzug_start`, dann `nachzug_neu`, `nachzug_unveraendert` oder `nachzug_fehler`.
Danach (#5849) `otel_collector.abgleichen()`; nur bei Anlass folgt eine Zeile
`dienst_gestartet`, `dienst_ersetzt` oder `dienst_fehler`, dazu `dienst_hinweis`, wenn ohne
`LANGFUSE_BASE_URL` gestartet wurde. Ein laufender Dienst wird ohne sie nur ersetzt, wenn am
Vorgabewert aus der Einstellung jemand antwortet, sonst `dienst_fehler`.

Oben nur Standardbibliothek: Ein kaputtes Repo-Modul muss als `nachzug_fehler` im
Protokoll landen, nicht als Absturz beim Laden.
"""
import datetime
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading

# Ablage wie `ablage_zustand.ordner()`, hier ohne Import (siehe Modulkopf).
ORDNER_ENV = "KS_ABLAGE_ORDNER"
PROTOKOLL_NAME = "herzschlag_runner.jsonl"
# 170 s Gesamtfrist fuer den Dienst-Abgleich samt Import: 156 s Summe der Einzelgrenzen (siehe
# docs/tech/scripts/16_herzschlag.md) + 5 s `git worktree list` beim Import (GIT_WORKTREE_TIMEOUT)
# + 9 s Reserve (BAUCH). Folge bei Ablauf: `dienst_fehler`, `anmelden` laeuft, naechster Takt prueft neu.
DIENST_FRIST_S = 170
# 240 s, Plan #5840 a (BAUCH). Grenze des ersten Abrufs: ohne sie koennte das Limit
# der Aufgabe (PT20M = 1200 s) mitten in den Merge fallen oder `anmelden` (bis 504 s)
# abschneiden. 20 + 240 + 504 s, dazu bis DIENST_FRIST_S (170 s)
# `abgleichen`, lassen dem zweiten Abruf und Merge rund 266 s.
# Folge bei Ablauf: kein Merge in diesem Takt.
ABRUF_S = 240
# 20 s, `PRECHECK_SPERRE_S` in worker_automationen. Folge: Sperre belegt -> naechster Takt.
SPERRE_S = 20
# 10 s, `AUFRAEUM_SEKUNDEN` in herzschlag (BAUCH). Folge: Aufraeumen wartet nicht beliebig.
AUFRAEUM_S = 10
# Werte aus `nachziehen_kind()` in worker_automationen: unter 1000 B/s ueber 20 s bricht
# git selbst ab; kein Passwort-Dialog, auch nicht vom Git Credential Manager (GCM_INTERACTIVE
# wie in orca_ticket). Gilt geerbt auch fuer den zweiten Abruf.
GIT_UMGEBUNG = {"GIT_HTTP_LOW_SPEED_LIMIT": "1000", "GIT_HTTP_LOW_SPEED_TIME": "20",
                "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
# CREATE_NO_WINDOW (Microsoft "Process Creation Flags"): sonst blitzt je Takt ein Fenster.
OHNE_FENSTER = 0x08000000 if os.name == "nt" else 0
GIT = ["git"]  # Test-Naht fuer die Programmgrenze.


def _protokoll(ereignis, **felder):
    """Eine Zeile; ein Schreibfehler geht auf stderr (falls vorhanden), Exit bleibt 0."""
    try:
        ordner = os.environ.get(ORDNER_ENV)
        if not ordner:
            basis = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
            ordner = os.path.join(basis, "ks-bau")
        os.makedirs(ordner, exist_ok=True)
        zeile = dict(zeit=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                     ereignis=ereignis, **felder)
        with open(os.path.join(ordner, PROTOKOLL_NAME), "a", encoding="utf-8") as f:
            f.write(json.dumps(zeile, ensure_ascii=True) + "\n")
    except OSError as exc:
        if sys.stderr is not None:
            print("%s: %s nicht geschrieben: %s" % (PROTOKOLL_NAME, ereignis, exc), file=sys.stderr)


def _warten(prozess, sekunden):
    prozess.wait(timeout=sekunden)


def _baum_beenden(prozess):
    """Nur dieser Abruf samt Kindern (git-remote-https). Liefert '' oder den Befund."""
    try:
        if os.name == "nt":
            ende = subprocess.run(["taskkill", "/PID", str(prozess.pid), "/T", "/F"],
                                  stdin=subprocess.DEVNULL, capture_output=True,
                                  timeout=AUFRAEUM_S, creationflags=OHNE_FENSTER)
            befund = "" if ende.returncode == 0 else "taskkill endet mit %d" % ende.returncode
        else:
            os.killpg(prozess.pid, signal.SIGKILL)
            befund = ""
        prozess.wait(timeout=AUFRAEUM_S)
        return befund
    except (OSError, subprocess.TimeoutExpired) as exc:
        prozess.kill()  # Notweg: wenigstens der direkte Prozess; der Befund bleibt laut.
        return "Prozessbaum-Abbruch scheitert: %s" % exc


def _git(klon, argumente, sekunden=None):
    """Ausgabe in Dateien statt Rohre: ein Enkel kann die Rueckkehr nicht aufhalten."""
    with tempfile.TemporaryFile() as aus, tempfile.TemporaryFile() as fehl:
        prozess = subprocess.Popen(
            [*GIT, "-C", klon, *argumente], stdin=subprocess.DEVNULL, stdout=aus, stderr=fehl,
            creationflags=OHNE_FENSTER, start_new_session=os.name != "nt")
        try:
            _warten(prozess, sekunden)
        except subprocess.TimeoutExpired:
            befund = _baum_beenden(prozess)
            raise RuntimeError("git %s ohne Ende nach %d s%s" % (
                argumente[0], sekunden, "; " + befund if befund else "")) from None
        aus.seek(0)
        fehl.seek(0)
        if prozess.returncode:
            raise RuntimeError("git %s endet mit %d: %s" % (
                argumente[0], prozess.returncode, fehl.read().decode("utf-8", "replace").strip()))
        return aus.read().decode("utf-8", "replace").strip()


def nachziehen(klon):
    """Erst eigener begrenzter Abruf, dann `_hauptordner_nachziehen()`. Immer 0.

    Der erste Abruf laeuft ohne Sperre und mit ABRUF_S. `_hauptordner_nachziehen()` ruft
    unter der Sperre ein zweites Mal ab; diesen begrenzt nur die Langsam-Grenze aus
    GIT_UMGEBUNG. Unter der Sperre laufen also Abruf und Vorspulen.
    """
    _protokoll("nachzug_start")
    try:
        os.environ.update(GIT_UMGEBUNG)
        skripte = os.path.dirname(os.path.abspath(__file__))
        if skripte not in sys.path:
            sys.path.insert(0, skripte)
        from welle_merge import MainTxnLock, _hauptordner_nachziehen

        _git(klon, ["fetch", "origin", "main"], ABRUF_S)
        with MainTxnLock(klon, timeout=SPERRE_S):
            # alt/neu unter der Sperre: die Zeile nennt nur, was dieser Lauf bewegt hat.
            alt = _git(klon, ["rev-parse", "HEAD"])
            erfolg, grund = _hauptordner_nachziehen(klon)
            neu = _git(klon, ["rev-parse", "HEAD"])
        if not erfolg:
            _protokoll("nachzug_fehler", grund=grund)
        elif alt != neu:
            _protokoll("nachzug_neu", grund=grund, alt=alt, neu=neu)
        else:
            _protokoll("nachzug_unveraendert", stand=neu)
    except Exception as exc:  # noqa: BLE001 - Aufgaben-Grenze: Grund protokollieren, Exit 0
        _protokoll("nachzug_fehler", grund="%s: %s" % (type(exc).__name__, exc))
    # Eigener Block: auch ohne Netz soll der Sammel-Dienst zur vorhandenen Kopie passen.
    # Daemon-Faden mit Frist wie `ensure_dienst()`: ein blockiertes Laufwerk (schon beim Import)
    # haelt weder den Takt noch das Prozess-Ende auf.
    try:
        faden = threading.Thread(target=_dienst_abgleichen, daemon=True)
        faden.start()
        faden.join(DIENST_FRIST_S)
        if faden.is_alive():
            _protokoll("dienst_fehler", grund=f"Abgleich ueberschritt die Frist ({DIENST_FRIST_S} s); "
                                              "nicht abgewartet, naechster Takt prueft neu")
    except Exception as exc:  # noqa: BLE001 - auch ein Faden, der nicht startet, haelt `anmelden` nicht auf
        _protokoll("dienst_fehler", grund=f"{type(exc).__name__}: {exc}")
    return 0


def _dienst_abgleichen():
    try:
        from otel_collector import abgleichen
        abgleichen()
    except Exception as exc:  # noqa: BLE001 - Aufgaben-Grenze: Grund protokollieren, `anmelden` laeuft danach
        _protokoll("dienst_fehler", grund="%s: %s" % (type(exc).__name__, exc))


def main():
    return nachziehen(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


if __name__ == "__main__":
    raise SystemExit(main())
