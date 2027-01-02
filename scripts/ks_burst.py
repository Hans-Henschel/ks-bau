"""SYS-PCLAST-01 W4: Burst auf Hans' Wort an/aus; --dry-run bleibt offline.

IO ist die injizierbare gh/git-Grenze. Kein Checkout, Index oder Worktree wird
geaendert: Konfig-Commit per Git-Objekten aus main. welle_merge.pr_landen verlangt
einen main-Worktree und zieht ihn nach; daher hier nicht verwendbar.

`an --ort github|auto` (Vorgabe auto, #3643): setzt die Repo-Variable KS_BURST_ORT;
`github` laesst im Burst die Testteile immer auf GitHub-Rechnern laufen, `auto` behaelt
die Wahl nach Kette und Last. `aus` setzt KS_BURST_ORT auf `auto` zurueck.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# Haus-Muster wie schlank_messung.py: direkter Skriptstart und Paket-Import.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import welle_merge
from scripts.start_hilfe import verborgen_kwargs

# 10 s | Set, BAUCH: kein Busy-Loop | bis 10 s Beobachtungsverzug, KEIN Zeitlimit.
# P3a-e (66 s) war eine Einzelmessung, keine Obergrenze der Wartezeit.
POLL_SEKUNDEN = 10
# RUHE_N 1 | Hans 2026-12-18 #4914 („stell mal wieder auf 1“; vorher 2 seit 2026-12-11 #4128),
# Mergify-Doku merge-queue/parallel-checks | ein Pruefzweig zugleich im Ruhezustand (2 Test-Runner).
# Dieser Wert und `max_parallel_checks` in .mergify.yml aendern nur GEMEINSAM.
# BURST_N 2 | Hans 2026-12-18 #4914 („spitzenwert von 3 auf 2“; vorher 3, Burst-Proben P2/P3a
# #1438/#1743) | zwei Pruefzweige im Burst (4 Test-Runner).
# Nur diese zwei Werte sind in .mergify.yml gueltig; jeder andere bricht (kein stilles Raten).
RUHE_N = 1
BURST_N = 2
PRUEFWEG_GRUND = "Burst-Schaltung: ks_burst.py stellt max_parallel_checks in .mergify.yml um"
NORMALWERTE = {"auto", "lokal", "kombi", "github"}
ORTE = ("github", "auto")


class BurstFehler(RuntimeError):
    """Externer Aufruf oder Rueckleseprobe fehlgeschlagen."""


class IO:
    """Injizierbare Systemgrenze; keine CLI-Stoppuhr."""

    def run(self, args, *, input=None):
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_PAGER="cat",
                   GIT_EDITOR="true", GIT_SEQUENCE_EDITOR="true", GH_PROMPT_DISABLED="1")
        # Binaere Pipes | Git-Objektprotokoll, Audit Windows-CRLF-Befund |
        # keine TextIO-Newline-Uebersetzung: Blob und Baumnamen bleiben bytegenau.
        # surrogateescape erhaelt auch nicht-UTF-8-Pfade aus ls-tree -z.
        kwargs = ({"input": input.encode("utf-8", errors="surrogateescape")}
                  if input is not None else {"stdin": subprocess.DEVNULL})
        p = subprocess.run(args, check=False, capture_output=True, env=env,
                           **kwargs, **verborgen_kwargs())
        if p.returncode:
            stderr = p.stderr.decode("utf-8", errors="replace").strip()
            raise BurstFehler(f"{args[0]} {args[1]} Exit {p.returncode}: {stderr}")
        return p.stdout.decode("utf-8", errors="surrogateescape")

    def pause(self):
        time.sleep(POLL_SEKUNDEN)

    def say(self, text):
        print(text, flush=True)


def variable(io, name):
    # Fehlende Variable ist leer nach E1d. Netz-/CLI-Fehler sind KEIN leerer Vorwert.
    names = json.loads(io.run(["gh", "variable", "list", "--json", "name"]))
    if not any(v["name"] == name for v in names):
        return ""
    return io.run(["gh", "variable", "get", name]).strip()


def setzen(io, name, value):
    io.run(["gh", "variable", "set", name, "--body", value])


def ort_setzen(io, ort):
    """KS_BURST_ORT setzen und zuruecklesen; Abweichung bricht ab."""
    setzen(io, "KS_BURST_ORT", ort)
    if variable(io, "KS_BURST_ORT") != ort:
        raise BurstFehler(f"Rueckleseprobe KS_BURST_ORT ist nicht {ort}")


def main_stand(io):
    io.run(["git", "fetch", "origin", "+refs/heads/main:refs/remotes/origin/main"])
    main = io.run(["git", "rev-parse", "origin/main"]).strip()
    text = io.run(["git", "show", f"{main}:.mergify.yml"])
    if re.search(r"""(?m)^(["']?)scopes\1[ \t]*:""", text):
        raise BurstFehler(
            "Papierspur aktiv (scopes: in main:.mergify.yml, #6072): Der Code-Platz ist ueber die "
            "Kapazitaet begrenzt, Burst wirkt nicht. Falls ein Burst offen ist, von Hand: "
            "alle offenen ks-burst/-Antraege (an und aus) schliessen; KS_TEST_WEG auf den Wert aus "
            "KS_TEST_WEG_VORHER setzen (sonst lokal); KS_BURST_ORT auf auto setzen. "
            "max_parallel_checks bleibt mit scopes: so, wie es in main steht.")
    match = re.search(rf"(?m)^  max_parallel_checks: ({RUHE_N}|{BURST_N})$", text)
    if match is None or len(re.findall(r"(?m)^  max_parallel_checks:", text)) != 1:
        raise BurstFehler(f"main: genau ein max_parallel_checks {RUHE_N} oder {BURST_N} erwartet")
    return main, text, int(match[1])


def nur_umstellung_pruefen(io, main, kopf, ziel):
    """Das Pruefweg-Label bekommt nur ein Antrag, der gegenueber der gemeinsamen Basis mit `main` allein die Zeile
    max_parallel_checks in .mergify.yml auf `ziel` stellt; sonst BurstFehler mit Dateiliste."""
    basis = io.run(["git", "merge-base", main, kopf]).strip()
    namen = io.run(["git", "--no-optional-locks", "diff", "--name-only", "--no-renames", "-z",
                    basis, kopf]).split("\0")
    dateien = [n for n in namen if n]
    if dateien == [".mergify.yml"]:
        soll = re.sub(rf"(?m)^  max_parallel_checks: ({RUHE_N}|{BURST_N})$",
                      f"  max_parallel_checks: {ziel}", io.run(["git", "show", f"{basis}:.mergify.yml"]))
        if io.run(["git", "show", f"{kopf}:.mergify.yml"]) == soll:
            return
    raise BurstFehler(f"Konfig-PR darf nur die Zeile max_parallel_checks in .mergify.yml auf {ziel} stellen; "
                      f"geaenderte Dateien: {', '.join(dateien) or 'keine'}")


def konfig_pr(io, ziel):
    main, text, n = main_stand(io)
    if n == ziel:
        io.say(f"main: N={n}, Konfig-PR bereits wirksam")
        return
    richtung = "an" if ziel == BURST_N else "aus"
    # Volle main-ID, keine Kuerzung. Wiederholung desselben main findet den PR.
    branch = f"ks-burst/{richtung}-{main}"
    # 100 je Seite | GitHub-REST-Maximum | --paginate/--slurp liest ALLE
    # Seiten. Auch nach zwischenzeitlichen main-Merges denselben PR fortsetzen.
    pages = json.loads(io.run(["gh", "api", "--paginate", "--slurp",
                              "repos/{owner}/{repo}/pulls?state=open&base=main&per_page=100"]))
    prs = [p for page in pages for p in page
           if (p["head"]["ref"].startswith(f"ks-burst/{richtung}-")
               and any(label["name"] == "ks-burst" for label in p["labels"]))]
    if len(prs) > 1:
        raise BurstFehler(f"Mehrere offene Burst-{richtung}-PRs; keine weitere Anlage")
    if prs:
        pr = prs[0]["html_url"]
    else:
        neu = re.sub(rf"(?m)^  max_parallel_checks: ({RUHE_N}|{BURST_N})$",
                     f"  max_parallel_checks: {ziel}", text)
        blob = io.run(["git", "hash-object", "-w", "--stdin"], input=neu).strip()
        # NUL-Trennung (-z) | git ls-tree/mktree-Protokoll | auch Pfade mit
        # Tabs/Zeilenumbruechen unveraendert uebernehmen; keine quotierten Kopien.
        tree_lines = io.run(["git", "ls-tree", "-z", main]).removesuffix("\0").split("\0")
        entries = [line for line in tree_lines if not line.endswith("\t.mergify.yml")]
        if len(entries) != len(tree_lines) - 1:
            raise BurstFehler("main-Baum ohne eindeutige .mergify.yml")
        entries.append(f"100644 blob {blob}\t.mergify.yml")
        tree = io.run(["git", "mktree", "-z"], input="\0".join(entries) + "\0").strip()
        remote = io.run(["git", "ls-remote", "--heads", "origin", branch])
        if remote:
            # Push erfolgreich, PR-Anlage fehlgeschlagen: vorhandenen Kopf nur
            # nach Baum-Gleichheit wiederverwenden, nie force-pushen.
            io.run(["git", "fetch", "--no-tags", "origin", branch])
            if io.run(["git", "rev-parse", "FETCH_HEAD^{tree}"]).strip() != tree:
                raise BurstFehler(f"Remote-Zweig {branch} hat fremden Inhalt")
        else:
            commit = io.run(["git", "commit-tree", tree, "-p", main, "-m",
                             f"Ticket 1438: Burst {richtung} (N={ziel})"]).strip()
            io.run(["git", "push", "origin", f"{commit}:refs/heads/{branch}"])
        pr = io.run(["gh", "pr", "create", "--base", "main", "--head", branch,
                     "--title", f"Ticket 1438: Burst {richtung} (N={ziel})",
                     "--body", f"SYS-PCLAST-01 W4: max_parallel_checks auf {ziel}.",
                     "--label", "ks-burst"]).strip()
    io.run(["gh", "pr", "edit", pr, "--add-label", "ks-burst"])
    repo = io.run(["git", "rev-parse", "--show-toplevel"]).strip()
    pr_daten = json.loads(io.run(["gh", "pr", "view", pr, "--json", "number,headRefOid"]))
    # Der Antrag aendert .mergify.yml und braucht vor dem Einreihen das Pruefweg-Label. Ein vorhandener Antrag
    # liegt nicht sicher oertlich vor, darum den Kopf holen und zuerst seinen Inhalt pruefen.
    io.run(["git", "fetch", "--no-tags", "origin", f"refs/pull/{pr_daten['number']}/head"])
    nur_umstellung_pruefen(io, main, pr_daten["headRefOid"], ziel)
    # gh liefert number als JSON-int; welle_merge reicht es unveraendert in die
    # subprocess-Argumentliste (`gh pr edit <nummer>`) -> an der Quelle zu str.
    grund = welle_merge._vortest_vorpruefung(repo, str(pr_daten["number"]),
                                             pr_daten["headRefOid"])
    if grund:
        raise BurstFehler(grund)
    grund = welle_merge.pruefweg_freigeben(repo, str(pr_daten["number"]), pr_daten["headRefOid"], PRUEFWEG_GRUND)
    if grund:
        raise BurstFehler(grund)
    io.run(["gh", "pr", "comment", pr, "--body", "@mergifyio queue"])
    while True:
        state = json.loads(io.run(["gh", "pr", "view", pr, "--json", "state"]))["state"]
        io.say(f"Konfig-PR {pr}: {state}; Ziel N={ziel}")
        if state == "MERGED":
            break
        if state != "OPEN":
            raise BurstFehler(f"Konfig-PR {pr} nicht gemergt: {state}")
        io.pause()
    if main_stand(io)[2] != ziel:
        raise BurstFehler(f"Rueckleseprobe main: N ist nicht {ziel}")


def offene_an_prs_schliessen(io):
    """Kein noch scharfer Burst-PR (N=BURST_N) darf die spaetere Ruecksetzung ueberholen."""
    # 100 je Seite | GitHub-REST-Maximum wie konfig_pr | ALLE Seiten lesen.
    pages = json.loads(io.run(["gh", "api", "--paginate", "--slurp",
                              "repos/{owner}/{repo}/pulls?state=open&base=main&per_page=100"]))
    for page in pages:
        for pr in page:
            if (not pr["head"]["ref"].startswith("ks-burst/an-")
                    or not any(label["name"] == "ks-burst" for label in pr["labels"])):
                continue
            url = pr["html_url"]
            io.run(["gh", "pr", "close", url])
            state = json.loads(io.run(["gh", "pr", "view", url, "--json", "state"]))["state"]
            io.say(f"An-PR {url}: {state}")
            if state not in ("CLOSED", "MERGED"):
                raise BurstFehler(f"An-PR {url} weiterhin scharf: {state}")
            # Bei Merge im Rennen liest konfig_pr main frisch und baut N=RUHE_N.
            # Bei CLI-Fehler bleibt burst stehen, nie unbewiesen normalisieren.


def zweige_abwarten(io):
    while True:
        text = io.run(["git", "ls-remote", "--heads", "origin", "mergify/merge-queue/*"]).strip()
        lines = text.splitlines() if text else []
        if any(not re.fullmatch(r"[0-9a-f]{40,64}\s+refs/heads/mergify/merge-queue/\S+", z)
               for z in lines):
            raise BurstFehler("Zweigliste unlesbar, Ruecksetzen bleibt offen")
        io.say(f"Pruefzweige: {len(lines)} (warte auf hoechstens {RUHE_N})")
        if len(lines) <= RUHE_N:
            return
        io.pause()


def schalten(richtung, io, ort="auto"):
    zwischenstand = "Vorbereitung, keine bestaetigte Schaltung"
    try:
        main_stand(io)  # bricht bei Papierspur vor der ersten Schreibaktion ab
        if richtung == "an":
            vorher = variable(io, "KS_TEST_WEG")
            # Ort ZUERST setzen und zuruecklesen: ein Lauf zwischen den Schritten
            # sieht nie burst mit altem Ort; scheitert die Probe, bleibt burst ungesetzt.
            ort_setzen(io, ort)
            if vorher != "burst":
                setzen(io, "KS_TEST_WEG_VORHER", vorher)
            setzen(io, "KS_TEST_WEG", "burst")
            zwischenstand = f"burst, N={RUHE_N}"
            konfig_pr(io, BURST_N)
            zwischenstand = f"burst, N={BURST_N}"
            if variable(io, "KS_TEST_WEG") != "burst":
                raise BurstFehler("Rueckleseprobe KS_TEST_WEG ist nicht burst")
        else:
            aktuell = variable(io, "KS_TEST_WEG")
            n = main_stand(io)[2]
            zwischenstand = f"{aktuell!r}, N={n}"
            if aktuell != "burst":
                if n != RUHE_N:
                    raise BurstFehler(f"N={BURST_N} ohne burst: inkonsistenter Ausgangsstand")
                if variable(io, "KS_BURST_ORT") not in ("", "auto"):
                    zwischenstand = f"{aktuell!r}, N={RUHE_N}, Ort aufraeumen offen"
                    ort_setzen(io, "auto")
                    io.say("Bereits aus: KS_BURST_ORT auf auto zurueckgesetzt")
                io.say(f"Bereits aus: KS_TEST_WEG={aktuell!r}, N={RUHE_N}")
                return 0
            zwischenstand = f"burst, N={n}"
            offene_an_prs_schliessen(io)
            konfig_pr(io, RUHE_N)
            zwischenstand = f"burst, N={RUHE_N}, Rücksetzen offen"
            zweige_abwarten(io)
            vorher = variable(io, "KS_TEST_WEG_VORHER")
            if vorher not in NORMALWERTE:
                # lokal | E1d/E-A: leer/unbekannt | keine ungewaehlten hosted Kosten.
                io.say(f"::warning::Vorwert {vorher!r} leer/unbekannt; Rueckfall lokal")
                vorher = "lokal"
            # Frisches main VOR der Schreibwirkung: ein inzwischen gemergter
            # An-PR darf nicht mit dem normalen Testweg kombiniert werden.
            n = main_stand(io)[2]
            zwischenstand = f"burst, N={n}, Rücksetzen offen"
            if n != RUHE_N:
                raise BurstFehler(f"main vor Ruecksetzen nicht N={RUHE_N}; burst bleibt gesetzt")
            # Ort zuerst (zuruecksetzen, nicht loeschen); scheitert das, bleibt burst
            # gesetzt und ein erneutes aus laeuft den vollen Weg.
            zwischenstand = f"burst, N={n}, Ort-Ruecksetzen offen"
            ort_setzen(io, "auto")
            zwischenstand = f"burst, Ort auto, N={n}, Rücksetzen offen"
            setzen(io, "KS_TEST_WEG", vorher)
            zwischenstand = f"{vorher}, N={RUHE_N} (Rueckleseprobe offen)"
            if variable(io, "KS_TEST_WEG") != vorher or main_stand(io)[2] != RUHE_N:
                raise BurstFehler("Rueckleseprobe nach aus fehlgeschlagen")
        io.say(f"Burst {richtung}: Rueckleseprobe bestaetigt")
        return 0
    except (BurstFehler, OSError, ValueError, KeyError, TypeError, KeyboardInterrupt) as exc:
        # Systemgrenze: nie normal zurueckrollen, solange N=BURST_N moeglich ist.
        io.say(f"FEHLER: {type(exc).__name__}: {exc}")
        io.say("Zwischenstand: " + zwischenstand)
        return 1


def main(argv=None, *, io=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("richtung", choices=("an", "aus"))
    parser.add_argument("--ort", choices=ORTE, default="auto",
                        help="nur bei an: github = Testteile im Burst immer auf GitHub; "
                             "auto (Vorgabe) = Wahl nach Kette und Last")
    parser.add_argument("--dry-run", action="store_true", help="nur Schritte, kein git/gh")
    args = parser.parse_args(argv)
    if args.ort != "auto" and args.richtung != "an":
        parser.error("--ort gilt nur bei an")
    if io is None:
        io = IO()
    if args.dry_run:
        io.say("Dry-run: keine Aufrufe, keine Schreibwirkung, kein Netz")
        if args.richtung == "an":
            io.say(f"1. gh variable set KS_BURST_ORT --body {args.ort}, zuruecklesen (vor burst)")
            io.say("2. KS_TEST_WEG lesen; sofern nicht burst: KS_TEST_WEG_VORHER merken; gh variable set KS_TEST_WEG --body burst")
            io.say(f"3. Konfig-PR N={BURST_N}, Label ks-burst, Kommentar @mergifyio queue")
            io.say("4. gh pr view --json state bis MERGED; KS_TEST_WEG, KS_BURST_ORT und main ruecklesen")
        else:
            io.say(f"1. Offene An-PRs (ks-burst/an-, Label ks-burst) schliessen und Status pruefen; dann Konfig-PR N={RUHE_N}, Label ks-burst, Kommentar @mergifyio queue; bis MERGED warten")
            io.say(f"2. git ls-remote --heads origin 'mergify/merge-queue/*' bis hoechstens {RUHE_N} Zweige")
            io.say(f"3. KS_TEST_WEG_VORHER lesen; leer/unbekannt => lokal; main erneut auf N={RUHE_N} pruefen; zuerst KS_BURST_ORT auf auto setzen (nicht loeschen) und zuruecklesen, dann KS_TEST_WEG zuruecksetzen")
            io.say("4. Variablen und main ruecklesen")
        io.say(f"Polling: {POLL_SEKUNDEN} s (Set, BAUCH), Lebenszeichen je Abfrage, kein Zeitlimit")
        return 0
    from wurzeln import ist_produktions_main_root
    root = Path(io.run(["git", "rev-parse", "--show-toplevel"]).strip())
    if ist_produktions_main_root(root):
        io.say("FEHLER: Hauptordner ist kein zulaessiger Bedien-Ort")
        return 1
    return schalten(args.richtung, io, args.ort)


if __name__ == "__main__":
    raise SystemExit(main())
