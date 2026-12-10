#!/usr/bin/env python3
"""Echte Ticket-Kette nach dem Merge pruefen (#3236), ohne Tickets zu schliessen.

Keine Gesamtlaufzeit-Grenze: STILLE_MAX aus adapter_puls (900 s) beendet
nur Schritte ohne neue stdout/stderr-Bytes. Roh-Ausgaben bleiben im Laufordner.
"""
from __future__ import annotations

import argparse
import codecs
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.adapter_puls import STILLE_MAX, kill_baum, prozessgruppe_kwargs
else:
    from .adapter_puls import STILLE_MAX, kill_baum, prozessgruppe_kwargs

from scripts import wurzeln
from scripts.start_hilfe import flags_verborgen
from utils import atomic_write_text, validate_code_write

MARKE = "PRAXIS-LAUF"
# 500 Zeichen inklusive sichtbarem …: eigene Darstellungswahl fuer den
# Runde-5-Auftrag (#3236); nur grund wird gekuerzt, Volltext bleibt in ausgabe.log.
GRUND_MAX_ZEICHEN = 500
# Reiner Verweis in der Ausgabe (relativ zur Papier-Wurzel), wird nie gelesen.
ADAPTER_SMOKE_BELEG = wurzeln.REL_BELEGE + "/sys-test-reno-01/praxislauf_adapter_smoke_d6_2026-12-02.md"
GEGENCHECK_PROMPT = (
    "Pruefe diese triviale Funktion: def add(a,b): return a+b. Ist sie korrekt? "
    "Antworte mit GO oder NO-GO."
)
PONG_PROMPT = "Antworte nur mit dem Wort PONG."

# Echter CLI-Entry-Point, kein Mock. Tee erhaelt Lebenszeichen und prueft danach
# den JSON-Vertrag (adapter_smoke._step_cli_run), statt Exit 0 blind zu glauben.
_PONG_PRUEFER = '''import io, json, runpy, sys
from contextlib import redirect_stdout
class Tee(io.StringIO):
    def write(self, text):
        sys.__stdout__.write(text)
        sys.__stdout__.flush()
        return super().write(text)
    def flush(self):
        sys.__stdout__.flush()
sys.argv = sys.argv[1:]
sys.path.insert(0, str(__import__('pathlib').Path(sys.argv[0]).parent))
out = Tee()
with redirect_stdout(out):
    try:
        runpy.run_path(sys.argv[0], run_name='__main__')
    except SystemExit as exc:
        if exc.code not in (0, None):
            raise
data = json.loads(out.getvalue())
if not isinstance(data, dict) or not isinstance(data.get('raw_output'), str) or data['raw_output'].strip().upper() != 'PONG':
    raise ValueError('cli_pong: raw_output muss nach strip() genau PONG sein (Gross/klein egal)')
if not isinstance(data.get('meta'), dict) or data['meta'].get('returncode') != 0:
    raise ValueError('cli_pong: innerer CLI-Lauf nicht erfolgreich')
'''


@dataclass
class Schritt:
    name: str
    argv: list[str]
    erwartete_exits: frozenset[int] = frozenset({0})
    cwd: str | None = None
    wegwerf_landen: bool = False
    abwahl: str = ""


@dataclass
class SchrittErgebnis:
    name: str
    exit_code: int
    dauer_s: float
    gruen: bool
    grund: str

    def __post_init__(self):
        # Ein Ergebnis ist eine Protokollzeile, auch bei Start-/Abbruchfehlern.
        self.grund = " ".join(self.grund.splitlines())
        if len(self.grund) > GRUND_MAX_ZEICHEN:
            self.grund = self.grund[:GRUND_MAX_ZEICHEN - 1] + "…"


@dataclass
class Ergebnis:
    gruen: bool
    protokoll: str
    schritte: list[SchrittErgebnis]


def fuehre_schritt(schritt, *, stille_max: float = STILLE_MAX) -> SchrittErgebnis:
    """Byteweise Lebenszeichen auch ohne Zeilenumbruch; beide Stroeme zaehlen."""
    if stille_max <= 0:
        raise ValueError("stille_max muss positiv sein")
    start = time.monotonic()
    if schritt.abwahl:
        return SchrittErgebnis(schritt.name, 0, 0, True, schritt.abwahl)
    gruppe = prozessgruppe_kwargs()
    gruppenflags = gruppe.pop("creationflags", 0)
    try:
        proc = subprocess.Popen(
            schritt.argv, cwd=schritt.cwd, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            **gruppe, creationflags=flags_verborgen(gruppenflags),
        )
    except OSError as exc:
        return SchrittErgebnis(schritt.name, -1, time.monotonic() - start, False,
                               f"Startfehler: {exc}")
    ereignisse = queue.Queue()
    letzte = [start]
    sperre = threading.Lock()

    def lesen(rohr, nummer):
        try:
            while block := os.read(rohr.fileno(), 4096):
                with sperre:
                    letzte[0] = time.monotonic()
                ereignisse.put((nummer, block))
        finally:
            rohr.close()
            ereignisse.put((nummer, None))

    threads = [threading.Thread(target=lesen, args=(rohr, i), daemon=True)
               for i, rohr in enumerate((proc.stdout, proc.stderr))]
    for thread in threads:
        thread.start()
    decoder = [codecs.getincrementaldecoder("utf-8")("replace") for _ in threads]
    ende = set()
    reste = ["", ""]
    traceback = False
    still = False
    kill_grund = ""
    ausgabe = [[], []]
    weiterleitung = queue.Queue()
    weiter_fertig = threading.Event()
    weiter_aktiv = threading.Event()
    weiter_fehler = []
    # Die Systemgrenze stdout darf die Lebenszeichen-Pruefung nicht blockieren.
    ziel = sys.stdout

    def weiterleiten():
        try:
            while (text := weiterleitung.get()) is not None:
                weiter_aktiv.set()
                ziel.write(text)
                ziel.flush()
                weiter_aktiv.clear()
        except Exception as exc:  # noqa: BLE001 -- stdout-Systemgrenze; Fehler wird ROT
            weiter_fehler.append(f"Ausgabe: {type(exc).__name__}: {exc}")
        finally:
            weiter_fertig.set()

    threading.Thread(target=weiterleiten, daemon=True).start()
    try:
        while len(ende) < 2 or proc.poll() is None or not weiter_fertig.is_set():
            with sperre:
                rest = stille_max - (time.monotonic() - letzte[0])
            try:
                nummer, block = ereignisse.get(timeout=max(0, min(rest, 0.1)))
            except queue.Empty:
                with sperre:
                    still = time.monotonic() - letzte[0] >= stille_max
                if still:
                    if proc.poll() is None or len(ende) < 2:
                        quittung = kill_baum(proc)
                        if not quittung.voll_bestaetigt:
                            kill_grund = f"; Prozessbaum-Ende unbestaetigt: {quittung.grund}"
                    if weiter_aktiv.is_set():
                        kill_grund += "; Ausgabe-Weiterleitung nicht abgeschlossen"
                    break
                continue
            text = decoder[nummer].decode(b"" if block is None else block,
                                          final=block is None)
            prueftext = reste[nummer] + text
            traceback |= "Traceback (most recent call last)" in prueftext
            # Nur der Such-Ueberhang wird begrenzt, nie die protokollierte Ausgabe.
            reste[nummer] = prueftext[-len("Traceback (most recent call last)"):]
            ausgabe[nummer].append(text)
            weiterleitung.put(text)
            if block is None:
                ende.add(nummer)
                if len(ende) == 2:
                    weiterleitung.put(None)
        if not still:
            proc.wait()
    except BaseException as exc:
        quittung = kill_baum(proc)
        if not quittung.voll_bestaetigt:
            raise RuntimeError(f"{exc}; Prozessbaum-Ende unbestaetigt: {quittung.grund}") from exc
        raise
    finally:
        weiterleitung.put(None)
        # Bei gescheitertem Baum-Kill keine blockierenden join/close auf fremden
        # Rohr-Haltern. Ergebnis nennt die fehlende Quittung ausdruecklich.
        if len(ende) == 2:
            for thread in threads:
                thread.join()
            proc.stdout.close()
            proc.stderr.close()
    code = proc.poll()
    if code is None:
        code = -1  # Start/Abbruch ohne Exit-Quittung, immer rot.
    grund = ""
    if still:
        grund = f"still seit {stille_max:g} s{kill_grund}"
    elif traceback:
        grund = "Traceback"
    elif weiter_fehler:
        grund = "; ".join(weiter_fehler)
    elif schritt.wegwerf_landen and code == 2:
        stdout, stderr = ("".join(strom).replace("\r\n", "\n") for strom in ausgabe)
        # Vertrag ticket_sitzung._uebergabe_lesen / landen --nur-pruefen:
        # genau ein gezaehlter Mangel UND genau die fehlende Uebergabe.
        erwartet = (f"Uebergabe fehlt: {Path(schritt.cwd) / 'Uebergabe.md'}"
                    " - `landen <nr>` legt sie an")
        meldungen = stdout.splitlines()
        summen = re.findall(r"^Mangel gefunden: (\d+) - nichts geaendert, keine Landung\.$",
                            stderr, re.MULTILINE)
        if summen != ["1"] or meldungen.count(erwartet) != 1:
            grund = f"landen exit 2, unerwartete Maengel: {stdout.strip()} | {stderr.strip()}"
    elif code not in schritt.erwartete_exits:
        grund = f"exit {code}"
    return SchrittErgebnis(schritt.name, code, time.monotonic() - start,
                           not grund, grund)


def marke_lesen(text) -> dict | None:
    """Nur eine vollstaendige, erste Protokollzeile ist ein Abschluss-Beleg."""
    if not isinstance(text, str) or not text.strip():
        return None
    treffer = re.fullmatch(
        rf"{MARKE} (GRUEN|ROT) commit=([0-9a-f]{{40}}|[0-9a-f]{{64}}) "
        r"datum=(\d{4}-\d{2}-\d{2}) art=(code|papier)", text.splitlines()[0])
    if treffer is None:
        return None
    status, commit, datum, art = treffer.groups()
    try:
        date.fromisoformat(datum)
    except ValueError:
        return None
    return {"gruen": status == "GRUEN", "commit": commit, "datum": datum, "art": art}


def praxis_lauf(nr: int, schritte: list[Schritt], *, commit: str, art: str,
                kommentar_fn, befund_fn, heute: str | None = None) -> Ergebnis:
    datum = date.today().isoformat() if heute is None else heute
    if marke_lesen(f"{MARKE} ROT commit={commit} datum={datum} art={art}") is None:
        raise ValueError("Ungueltiger Commit, Datum oder Art fuer die Protokoll-Marke")
    if not schritte:
        raise ValueError("Praxis-Lauf ohne Schritte ist kein Beleg")
    ergebnisse = []
    for schritt in schritte:
        print(f"\n=== {schritt.name} ===", flush=True)
        start = time.monotonic()
        try:
            ergebnisse.append(fuehre_schritt(schritt))
        except BaseException as exc:  # noqa: BLE001 -- Lauf-Abbruch muss ein rotes Protokoll ergeben
            # Lauf-Grenze: auch SystemExit/KeyboardInterrupt liefern eine Marke.
            ergebnisse.append(SchrittErgebnis(schritt.name, -1,
                time.monotonic() - start, False, f"{type(exc).__name__}: {exc}"))
            break
    gruen = all(e.gruen for e in ergebnisse)
    status = "GRUEN" if gruen else "ROT"
    zeilen = [f"{MARKE} {status} commit={commit} datum={datum} art={art}"]
    for e in ergebnisse:
        urteil = (e.grund or "gruen") if e.gruen else f"ROT: {e.grund}"
        zeilen.append(f"- {e.name} · exit {e.exit_code} · {e.dauer_s:.3f} s · {urteil}")
    zeilen.append(f"Gesamtdauer: {sum(e.dauer_s for e in ergebnisse):.3f} s")
    text = "\n".join(zeilen)
    # Beide Systemgrenzen genau einmal versuchen, auch wenn eine ausfaellt.
    try:
        if not gruen:
            befund_fn(nr, text)
    finally:
        kommentar_fn(nr, text)
    return Ergebnis(gruen, text, ergebnisse)


def schritte_fuer(art: str, nr: int, klon: Path, basis: Path, *,
                  mit_adapter_smoke: bool = True) -> list[Schritt]:
    """Reine Befehlsauswahl; Prompt-Dateien legt ausschliesslich die CLI an."""
    if art not in {"papier", "code"}:
        raise ValueError(f"Unbekannte art: {art}")
    python = [sys.executable, "-X", "utf8", "-u"]
    ticket = str(klon / "scripts" / "ticket_sitzung.py")
    landen = [*python, ticket, "landen", str(nr), "--nur-pruefen",
              "--worktrees-dir", str(klon.parent)]
    if art == "papier":
        landen.append("--papier")
    schritte = [
        Schritt("wieder", [*python, ticket, "wieder"], cwd=str(klon)),
        Schritt("lage", [*python, ticket, "lage", str(nr)], cwd=str(klon)),
        # Exit 2 braucht den exakten Nachweis des einzigen Wegwerf-Mangels.
        Schritt("landen", landen, cwd=str(klon), wegwerf_landen=True),
    ]
    if art == "code":
        schritte.extend([
            Schritt("gegencheck", [*python, str(klon / "scripts/gegencheck.py"),
                                   "--native", "opencode:glm-5.2", "--prompt-file",
                                    str(wurzeln.runtime_pfad(klon, "gegencheck.txt")), "--pruef-art", "smoke",
                                   "--timeout", "0"], cwd=str(klon)),
            Schritt("cli_pong", [*python, "-c", _PONG_PRUEFER,
                                 str(klon / "scripts/cli_adapter.py"), "run",
                                 "--cli", "claude", "--model", "claude-haiku-5-5",
                                 "--prompt-file", str(basis / "pong.txt"),
                                 "--anlass", "smoke", "--timeout", "0"], cwd=str(klon)),
        ])
        if mit_adapter_smoke:
            schritte.append(Schritt("adapter_smoke", [*python,
                str(klon / "scripts/adapter_smoke.py"), "--dry"], cwd=str(klon)))
        else:
            schritte.append(Schritt("adapter_smoke", [],
                abwahl="ABGEWAEHLT: --ohne-adapter-smoke"))
    return schritte


def _schreiben(pfad, text):
    atomic_write_text(pfad, text, caller_hint="praxis-lauf")
    pruefung = validate_code_write(pfad)
    if not pruefung["ok"]:
        raise OSError(f"Schreibvalidierung fehlgeschlagen: {pruefung}")


def _git(repo, *args):
    # Kurze technische Aufrufe: bestehende Git-Frist der Ticket-Kette.
    from scripts.ticket_sitzung import git
    import git_lesen
    p = git(*args, cwd=str(repo), check=False, env=git_lesen.lese_umgebung())
    if p.returncode != 0:
        raise ValueError(f"git {args[0]} fehlgeschlagen: {p.stderr}")
    return p.stdout.strip()


def _klon_anlegen(ticket: Path, nr: int, *, stand=None):
    if re.fullmatch(rf"{nr}(?:-\d+)?", ticket.name) is None or not _git(ticket, "branch", "--show-current").startswith(f"ticket/{nr}-"):
        raise ValueError("CWD muss der eigene Ticket-Ordner auf ticket/-Zweig sein")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    basis = wurzeln.runtime_pfad(ticket, "praxis_lauf", stamp).resolve()
    haupt = basis / "haupt"
    dach = basis / "haupt.worktrees"
    klon = dach / str(nr)
    echter_haupt = Path(_git(ticket, "rev-parse", "--path-format=absolute",
                              "--git-common-dir")).resolve().parent
    if not basis.is_relative_to(ticket.resolve()) or basis.is_relative_to(echter_haupt):
        raise ValueError("Wegwerf-Standort muss im eigenen Ticket, ausserhalb des Hauptordners liegen")
    basis.mkdir(parents=True, exist_ok=False)
    # Nur ein gepruefter, angelegter Ort darf nach einem Aufbaufehler versenden.
    if stand is not None:
        stand["basis"] = basis
    remote = _git(ticket, "remote", "get-url", "origin")
    if not re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)[\w.-]+/[\w.-]+/?", remote):
        raise ValueError("origin ist keine GitHub-Repo-URL (URL wird nicht ausgegeben)")
    _git(ticket, "clone", "-c", "core.longpaths=true", "--local", "--no-checkout",
         str(ticket), str(haupt))
    _git(haupt, "remote", "set-url", "origin", remote)
    # Auch FETCH_HEAD und Remote-Refs duerfen nur den Wegwerf-Standort beruehren.
    _git(haupt, "fetch", "origin", "main")
    commit = _git(haupt, "rev-parse", "refs/remotes/origin/main")
    if stand is not None:
        stand["commit"] = commit
    _git(haupt, "worktree", "add", str(klon), "-b", f"ticket/{nr}-praxis", commit)
    if _git(klon, "rev-parse", "HEAD") != commit:
        raise ValueError("Klon steht nicht auf dem frisch geholten origin/main")
    status = _git(klon, "status", "--porcelain")
    if status:
        raise ValueError(f"Frischer Worktree ist nicht sauber:\n{status}")
    return klon, basis, commit


def _kommentar(nr, text):
    from scripts.ticket_sitzung import _gh_mit_datei
    _gh_mit_datei(text, "--body-file", "issue", "comment", str(nr))


def _befund(nr, text, *, ticket, basis):
    koerper = basis / "befund.md"
    _schreiben(koerper, "**Befund (Technik):** Praxis-Lauf rot; kein PR genannt. "
               f"Roh-Ausgabe: {basis / 'ausgabe.log'}.\n"
               "**Befund (Laie):** Mindestens ein echtes Werkzeug der Ticket-Kette "
               "lief nach dem Merge nicht fehlerfrei. Das Ticket wird hier nicht geschlossen.\n\n" + text + "\n")
    schritt = Schritt("befund", [sys.executable, "-X", "utf8", "-u",
        str(ticket / "scripts/befunde.py"), "add-befund", "--akte", "ticketweg",
        "--datum", date.today().isoformat(), "--set", f"ticket-{nr}",
        # Register-Typ P: echter Nach-Merge-Lauf rot; B waere ein CI-Durchrutscher.
        "--welle", f"#{nr}", "--typ", "P", "--titel", "Praxis-Lauf nach Merge rot",
        "--koerper-datei", str(koerper)], cwd=str(ticket))
    ergebnis = fuehre_schritt(schritt)
    if not ergebnis.gruen:
        raise OSError(f"Befund nicht angelegt: {ergebnis.grund}")


class _Tee:
    def __init__(self, ausgabe, log):
        self.ausgabe, self.log = ausgabe, log

    def write(self, text):
        self.log.write(text)
        return self.ausgabe.write(text)

    def flush(self):
        self.log.flush()
        self.ausgabe.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nr", type=int)
    parser.add_argument("--art", choices=("code", "papier"), default="code")
    smoke = parser.add_mutually_exclusive_group()
    smoke.add_argument("--mit-adapter-smoke", dest="adapter_smoke", action="store_true")
    smoke.add_argument("--ohne-adapter-smoke", dest="adapter_smoke", action="store_false")
    parser.set_defaults(adapter_smoke=True)
    parser.add_argument("--kein-kommentar", action="store_true")
    parser.add_argument("--kein-befund", action="store_true")
    args = parser.parse_args(argv)
    ticket = Path.cwd().resolve()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if Path(_git(ticket, "rev-parse", "--show-toplevel")).resolve() != ticket:
            raise ValueError("CWD ist nicht die Ticket-Wurzel")
        if re.fullmatch(rf"{args.nr}(?:-\d+)?", ticket.name) is None or not _git(ticket, "branch", "--show-current").startswith(f"ticket/{args.nr}-"):
            raise ValueError("CWD muss der eigene Ticket-Ordner auf ticket/-Zweig sein")
        commit = _git(ticket, "rev-parse", "refs/remotes/origin/main")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"ABBRUCH: {exc}", file=sys.stderr)
        return 2
    stand = {"commit": commit, "basis": None}
    ergebnis = None
    phase = "aufbau"
    start = time.monotonic()
    altes_signal = signal.getsignal(signal.SIGTERM)

    def terminieren(nummer, frame):
        raise SystemExit(f"Signal {nummer}")

    signal.signal(signal.SIGTERM, terminieren)
    try:
        klon, basis, commit = _klon_anlegen(ticket, args.nr, stand=stand)
        stand.update(basis=basis, commit=commit)
        _schreiben(wurzeln.runtime_pfad(klon, "gegencheck.txt"), GEGENCHECK_PROMPT)
        _schreiben(basis / "pong.txt", PONG_PROMPT)
        if args.art == "papier":
            adapter_wahl = "nicht im Papier-Grundlauf"
        elif args.adapter_smoke:
            adapter_wahl = "Standard"
        else:
            adapter_wahl = "ABGEWAEHLT: --ohne-adapter-smoke"
        print(f"CWD: {ticket}\nKlon bleibt liegen: {klon}\n"
              f"Stille-Grenze: {STILLE_MAX:g} s (adapter_puls.STILLE_MAX); danach rot.\n"
              f"adapter_smoke --dry: {adapter_wahl}; Beleg: {ADAPTER_SMOKE_BELEG}", flush=True)
        schritte = schritte_fuer(args.art, args.nr, klon, basis,
                                mit_adapter_smoke=args.adapter_smoke)
        from contextlib import redirect_stderr, redirect_stdout
        with (
            (basis / "ausgabe.log").open("w", encoding="utf-8") as log,
            redirect_stdout(_Tee(sys.stdout, log)), redirect_stderr(_Tee(sys.stderr, log)),
        ):
            phase = "lauf"
            ergebnis = praxis_lauf(args.nr, schritte, commit=commit, art=args.art,
                kommentar_fn=lambda *a: None, befund_fn=lambda *a: None)
    except BaseException as exc:  # noqa: BLE001 -- aeusseres Lauf-Tor inklusive Signal/Abbruch
        # Anwendungstor, nicht Fehler-Verdeckung: jeder Fehler bleibt ROT mit Typ/Grund.
        dauer = time.monotonic() - start
        e = SchrittErgebnis(phase, -1, dauer, False,
                            f"{type(exc).__name__}: {exc}")
        text = (f"{MARKE} ROT commit={stand['commit']} datum={date.today().isoformat()} art={args.art}\n"
                f"- {e.name} · exit -1 · {dauer:.3f} s · ROT: {e.grund}\nGesamtdauer: {dauer:.3f} s")
        ergebnis = Ergebnis(False, text, [e])
    finally:
        signal.signal(signal.SIGTERM, altes_signal)
    text = ergebnis.protokoll
    basis = stand["basis"]
    if basis is None:
        # Kein Not-Schreiben durch eine abgewiesene Verknuepfung, auch nicht
        # fuer den Befund-Koerper. Der Aufbaufehler bleibt auf beiden Kanaelen laut.
        print("\n" + text, flush=True)
        print("ROT: Kein sicherer Laufordner; Protokoll-Datei und Befund nicht angelegt.",
              file=sys.stderr, flush=True)
        return 1
    lauf_rot = not ergebnis.gruen  # Werkzeug-Urteil vor den Versand-Systemgrenzen festhalten.
    versand_fehler = []
    # Unabhaengige Systemgrenzen: kein fehlgeschlagener Kanal verhindert die anderen.
    for name, aktion in (
        ("Protokoll", lambda payload: _schreiben(basis / "protokoll.txt", payload + "\n")),
        ("Befund", lambda payload: _befund(args.nr, payload, ticket=ticket, basis=basis)
         if lauf_rot and not args.kein_befund else None),
        ("Kommentar", lambda payload: _kommentar(args.nr, payload) if not args.kein_kommentar else None),
    ):
        try:
            aktion(text)
        except BaseException as exc:  # noqa: BLE001 -- unabhaengige Versand-Systemgrenzen
            versand_fehler.append(f"{name}: {type(exc).__name__}: {exc}")
            ergebnis.gruen = False
            kopf, dauerzeile = text.rsplit("\n", 1)
            text = (kopf.replace(f"{MARKE} GRUEN", f"{MARKE} ROT", 1) +
                    f"\n- versand_{name.lower()} · exit -1 · ROT: {versand_fehler[-1]}\n" + dauerzeile)
    if versand_fehler:
        try:
            _schreiben(basis / "protokoll.txt", text + "\n")
        except BaseException as exc:  # noqa: BLE001 -- Fehler-Protokoll ist ebenfalls Systemgrenze
            text += f"\nROT: Protokoll-Nachtrag: {type(exc).__name__}: {exc}"
    print("\n" + text, flush=True)
    for fehler in versand_fehler:
        print(f"ROT: {fehler}", file=sys.stderr, flush=True)
    return 0 if ergebnis.gruen and not versand_fehler else 1


if __name__ == "__main__":
    raise SystemExit(main())
