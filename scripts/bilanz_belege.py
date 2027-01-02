#!/usr/bin/env python3
"""
Kalter Stern - bilanz_belege (neutrale git-Beleg-Helfer fuer die Welle-Bilanz).

Blatt-Modul: IO-arm (nur git-Lese-Aufrufe), KEIN argparse, KEINE Orchestrierung.
Traegt die zwei reinen git-Belege, die JEDER Bilanz-Adapter braucht — der
Abschluss-Weg des Tickets wie der fruehere Dirigent (`welle_abschluss_engine.py`).
Ein-Werkzeug-Prinzip (SYS-ABSCHLUSS-DIRIGENT-01 D3, Hans 2026-08-26): EINE
Wahrheit fuer „Zeilen-Delta" und „Commit-Anzahl" statt zwei driftender Kopien.

Herkunft: wortgleich aus einem frueheren Abschluss-Modul (`_bilanz_zeilen_delta`,
`_bilanz_commit_anzahl`) ausgelagert; die Helfer-Kopie ist mit Welle
D3b (2026-09-05) geloescht — alle Adapter rufen dieses Modul.

Invariante „None nie als 0" (Kern-P0 „keine stillen Limits"):
  * git-Fehler (`returncode != 0`) -> None (nicht messbar).
  * nur Binaer-Zeilen im Diff -> None (unzaehlbar, NICHT null).
  * unparsbare Commit-Anzahl -> None.
  Nur ein ECHTER Leer-Diff (gar keine Zeile) ist `(0, 0)` / `0`.

NICHT nach `welle_bilanz.py` (der D2-Erzeuger bleibt IO-frei — kein git dort).
"""
from __future__ import annotations

import re
import subprocess
import json
import sys
from pathlib import Path

import wurzeln

# Verbatim aus dem frueheren Abschluss-Modul: git-Ausgabe robust auf
# UTF-8 lesen, undekodierbare Bytes ersetzen (Windows cp1252-Falle) statt werfen.
_SUBPROZESS_KODIERUNG = {"encoding": "utf-8", "errors": "replace"}


def _git(args, cwd=None):
    """Kleiner git-Aufruf (CompletedProcess). Im Test monkeypatch-bar — die
    Adapter patchen `bilanz_belege._git`."""
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True,
                          text=True, **_SUBPROZESS_KODIERUNG)


def zeilen_delta(base, head, cwd):
    """(plus, minus) aus `git diff --numstat base..head`, summiert. Vier Faelle,
    bewusst getrennt (Kern-P0 „keine stillen Limits"):
      * git-Fehler (`returncode != 0`) -> `None` (nicht messbar).
      * mindestens eine ZAEHLBARE Zeile -> `(plus, minus)`.
      * keine zaehlbare, aber mindestens eine BINAER-Zeile (`-`) -> `None`
        (unzaehlbar, NICHT null — das waere ein gelesenes Null-Delta).
      * gar keine Zeile (leerer Diff, echt keine Aenderung) -> `(0, 0)` zulaessig.
    """
    r = _git(["-C", cwd, "diff", "--numstat", f"{base}..{head}"])
    if r.returncode != 0:
        return None
    plus = minus = 0
    gezaehlt = 0
    binaer_gesehen = False
    for zeile in (r.stdout or "").splitlines():
        teile = zeile.split("\t")
        if len(teile) < 2:
            continue
        p, m = teile[0], teile[1]
        if p == "-" or m == "-":
            binaer_gesehen = True
            continue
        try:
            plus += int(p)
            minus += int(m)
        except ValueError:
            continue
        gezaehlt += 1
    if gezaehlt == 0 and binaer_gesehen:
        return None   # nur Binaerdateien: unzaehlbar, nie als (0, 0) lesen
    return (plus, minus)


def commit_anzahl(base, head, cwd):
    """Commit-Anzahl aus `git rev-list --count base..head`. `None` bei git-Fehler
    oder unparsbarer Ausgabe — NIE `0` (Kern-P0 „keine stillen Limits")."""
    r = _git(["-C", cwd, "rev-list", "--count", f"{base}..{head}"])
    if r.returncode != 0:
        return None
    try:
        return int((r.stdout or "").strip())
    except ValueError:
        return None


# --------------------------------------------------------------------------- #
# Nativer Claude-Bau -> Modell-IDs aus dem Commit-Trailer (SYS-BILANZ-MODELLE-01)
#
# Der native Claude-Bau (Router/Subagent-Edit ueber Claude Codes eigenes
# Task-/Edit-Werkzeug, nicht ueber build.py/cli_adapter.py) hinterlaesst keinen
# `anlass=bau`-Lauf in der Mitschrift, deshalb steht im Modelle-je-Rolle-Fuss „gebaut 0".
# Diese Funktion liest die Bau-Commit(s) der Welle (`base..head`) und zieht das
# Modell aus dem `Co-Authored-By: Claude …`-Trailer — belegt, kein Hardcode
# (Memory feedback_modellkarte_einzige_faehigkeits_quelle). Rein LESEND: kein
# Schreibweg an den Anbieter, nur git-Log + Regex.
# --------------------------------------------------------------------------- #

# Trailer wie in diesem Repo gesetzt: „Co-Authored-By: Claude Opus 4.8 <…>".
# Gruppe 1 = der Modell-Teil zwischen „Claude" und der Mail-Klammer (kann leer
# sein — dann kein Eintrag, fail-soft).
_CLAUDE_TRAILER = re.compile(r"(?im)^Co-Authored-By:\s*Claude\b\s*(.*?)\s*<")

# Bau-Commit-Kriterium (B6.2): „gebaut" nur bei Beruehrung einer Nicht-Doku-
# Datei. `claimed_files` taugt dazu NICHT (enthaelt bei Doku-Wellen die Regel-
# Docs selbst) — der Datei-Test trennt echten Code/Asset von Doku/PROT.
_DOKU_PRAEFIX = ("docs/", "regeln/")

# Steuerzeichen als Trenner im git-log-Format — kommen in Commit-Body/Dateinamen
# real nicht vor, daher robuster als Newline-/NUL-Heuristiken.
_COMMIT_SOH = "\x01"   # Satz-Start je Commit
_FELD_STX = "\x02"     # nach der SHA
_FELD_ETX = "\x03"     # nach dem Body (vor der Datei-Liste)


def _modell_id(trailer_name: str) -> str:
    """„Opus 4.8" -> „claude-opus-4-8". Leerer/trivialer Name -> "" (fail-soft:
    kein erfundenes `claude-unbekannt`). Keine feste Modellversion im Code —
    der Versions-Wert stammt aus dem Commit."""
    kern = (trailer_name or "").strip().lower()
    kern = re.sub(r"[\s.]+", "-", kern).strip("-")
    return "claude-" + kern if kern else ""


def _ist_code_touch(dateien) -> bool:
    """Bau-Kriterium (1): mindestens EINE Nicht-Doku-Datei beruehrt."""
    for d in dateien:
        p = (d or "").replace("\\", "/").strip()
        if not p:
            continue
        if p.endswith(".md"):
            continue                       # reine Doku
        if p.startswith(_DOKU_PRAEFIX):
            continue                       # docs/ regeln/
        return True                        # echter Code/Asset
    return False


def _split_commits(stdout):
    """git-log-Ausgabe (Format `%x01%H%x02%B%x03` + --name-only) in
    (sha, body, [dateien]) zerlegen. Robust gegen Newlines im Body."""
    for block in (stdout or "").split(_COMMIT_SOH):
        if not block.strip():
            continue
        sha, _, rest = block.partition(_FELD_STX)
        body, _, dateiteil = rest.partition(_FELD_ETX)
        dateien = [z.strip() for z in dateiteil.splitlines() if z.strip()]
        yield sha.strip(), body, dateien


def bau_berichte(welle_id, cwd):
    """SYS-BILANZ-BAUER-01 §3.3: successful (model, cli) and repo paths.

    Missing file is an expected external artifact boundary, not a reason to
    invent a build. Broken records are reported, never counted as success.
    """
    path = wurzeln.runtime_pfad(cwd, "bau_berichte") / (welle_id + ".jsonl")
    models, paths = [], set()
    try:
        with path.open(encoding="utf-8") as stream:
            for number, line in enumerate(stream, 1):
                try:
                    item = json.loads(line)
                    if item["welle_id"] != welle_id or item["erfolg"] is not True \
                            or item["quittung"] is not True or not item["gemeldet"]:
                        continue
                    model, cli = item["model"], item["cli"]
                    if not isinstance(model, str) or not model or not isinstance(cli, str) or not cli:
                        raise ValueError("ungueltiges Modell/CLI")
                    if not isinstance(item["gemeldet"], list) or not all(
                            isinstance(p, str) and p and not Path(p).is_absolute()
                            and ".." not in Path(p).parts for p in item["gemeldet"]):
                        raise ValueError("ungueltige Pfadliste")
                    if (model, cli) not in models:
                        models.append((model, cli))
                    paths.update(p.replace("\\", "/") for p in item["gemeldet"])
                except (ValueError, KeyError, TypeError) as exc:
                    print("[bilanz] WARNUNG: Bau-Bericht Zeile %d ungueltig: %s" % (number, exc),
                          file=sys.stderr)
    except FileNotFoundError:
        print("[bilanz] WARNUNG: Bau-Bericht fehlt: %s; kein Bau erfunden" % path,
              file=sys.stderr)
    except OSError as exc:
        print("[bilanz] WARNUNG: Bau-Bericht nicht lesbar: %s" % exc, file=sys.stderr)
    return models, paths


def _code_dateien(dateien):
    return {p.replace("\\", "/") for p in dateien if _ist_code_touch([p])}


def bau_modelle(base, head, cwd, gemeldete_pfade=None):
    """Modell-IDs der nativen Bau-Commits in `base..head` aus dem Claude-Trailer.

    Bau-Commit = (1) beruehrt >=1 Nicht-Doku-Datei UND (2) traegt einen
    `Co-Authored-By: Claude …`-Trailer (B6.2). Rueckgabe: Liste normalisierter
    Modell-IDs (z. B. `["claude-opus-4-8"]`), duplikatfrei in Fund-Reihenfolge.
    Optional `gemeldete_pfade`: SYS-BILANZ-BAUER-01 §3.3 D3 — suppress
    a router trailer only if ALL code files in THAT commit are covered by
    successful build receipts. None retains the old caller contract.

    Fail-soft (gleiche Haltung wie `commit_anzahl` → None): `[]` bei git-Fehler,
    fehlendem base/head, keinem Bau-Commit, keinem/unparsbarem Trailer — NIE ein
    erfundener Eintrag. Monkeypatch-bar ueber `bilanz_belege._git`."""
    if not base or not head:
        return []
    r = _git(["-C", cwd, "log", "--no-merges", "--name-only",
              "--format=%x01%H%x02%B%x03", f"{base}..{head}"])
    if r.returncode != 0:
        return []
    modelle = []
    for _sha, body, dateien in _split_commits(r.stdout):
        code = _code_dateien(dateien)
        if not code:                           # Kriterium (1): Nicht-Doku-Touch
            continue
        if gemeldete_pfade is not None and code <= gemeldete_pfade:
            continue
        m = _CLAUDE_TRAILER.search(body or "")  # Kriterium (2): Claude-Trailer
        if not m:
            continue
        mid = _modell_id(m.group(1))
        if mid and mid not in modelle:
            modelle.append(mid)
    return modelle
