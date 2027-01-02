#!/usr/bin/env python3
"""vortest_zeiten - Dauer je Pruefung der Vortest-Pruefreihe (GL-5 Landung 3, E8; Maesse B2/B4, Probe E11).

Klebecode ohne neue Faehigkeit: liest die Zeiten, die `pre-commit run -v` je Hook ausgibt, und die Jobs-Schnittstelle.

  python scripts/vortest_zeiten.py weich --log <Datei>
      Rote weiche Haken als Warnung und Job-Zusammenfassung; fehlt ein Fund im Log: nicht gelaufen. Exit 0.
  python scripts/vortest_zeiten.py summe --log <Datei> [--log-weich <Datei>]
      Tabelle `Pruefung | Ergebnis | Sekunden` und die Summe aus der Ausgabe von `pre-commit run -v`;
      haengt sie an GITHUB_STEP_SUMMARY, wenn die Variable gesetzt ist (Job-Zusammenfassung).
      Hartes Log fehlt oder ohne Pruefung: Exit 1. Weiches Log nicht lesbar: Warnung, harte Summe bleibt.
      Die Summe ueber der Grenze ist nur ein Hinweis,
      kein Fehler: die Grenze steht im Plan (Summe der Pruefschritte <= 60 s), eine Job-Stoppuhr gibt es nicht.
  python scripts/vortest_zeiten.py zeiten --laeufe 20 [--workflow ks-vortest.yml]
      Die letzten N abgeschlossenen Laeufe: Median der Summe, Median und Maximum je Pruefung, Wartezeit des
      Jobs (`started_at` minus `created_at`) und Dauer der Pruefreihe aus der Jobs-Schnittstelle (`gh api`).

Werte (Wert | Quelle | Folge):
  GRENZE_S = 60 | Hans 2026-11-24 "Wenn das mehr als ne Minute dauert dann nein" | Hinweis in der Ausgabe.
  Seitengroesse 100 | GitHub-Grenze `per_page` der Jobs-Schnittstelle | mehr Jobs je Lauf gibt es hier nicht.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SKRIPTE = Path(__file__).resolve().parent
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

from start_hilfe import verborgen_kwargs  # noqa: E402

GRENZE_S = 60.0
# Ausloeser-Pruefer (nur bei Ausloeser aktiv: AGENTS.md geaendert bzw. Test entfernt/umbenannt; dann bewusst ueber der
# Grenze, Messwerte im Bauplan GL-5 E14): sie zaehlen NICHT in die Summe gegen GRENZE_S, werden aber ausgewiesen.
AUSLOESER_PRUEFER = ("vortest-kerntest", "vortest-testliste")
KOPF = re.compile(r"^(?P<name>[^.\s\[].*?)\.{2,}"
                  r"(?P<rest>(?:\(no files to check\))?(?:Passed|Failed|Skipped)\s*|\[.*|)$")
ERGEBNIS = re.compile(r"^(?:\(no files to check\))?(Passed|Failed|Skipped)\s*$")
HOOK_ID = re.compile(r"^- hook id: (?P<id>\S+)\s*$")
DAUER = re.compile(r"^- duration: (?P<s>[0-9]+(?:\.[0-9]+)?)s\s*$")
ZEITSTEMPEL = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z ")


def lies_pruefungen(text):
    """[(id, name, ergebnis, sekunden|None)] aus der Ausgabe von `pre-commit run -v` (auch aus Job-Logs mit Zeitstempel)."""
    ergebnis, aktuell = [], None
    for roh in text.splitlines():
        zeile = ZEITSTEMPEL.sub("", roh).rstrip("\r")
        m = KOPF.match(zeile)
        if m:
            ende = ERGEBNIS.fullmatch(m.group("rest"))
            # #5578: blosse Punkt-Ausgabe darf einen noch offenen Hook nicht ersetzen.
            if aktuell is not None and aktuell["ergebnis"] is None and not m.group("rest"):
                continue
            aktuell = {"name": m.group("name").strip(), "ergebnis": ende[1] if ende else None, "id": None, "s": None}
            ergebnis.append(aktuell)
            continue
        if aktuell is None:
            continue
        m = ERGEBNIS.fullmatch(zeile)
        if m and aktuell["ergebnis"] is None:
            aktuell["ergebnis"] = m[1]
            continue
        m = HOOK_ID.match(zeile)
        if m and aktuell["id"] is None:
            aktuell["id"] = m.group("id")
            continue
        m = DAUER.match(zeile)
        if m and aktuell["s"] is None:
            aktuell["s"] = float(m.group("s"))
    # Punkte in Nutz-Ausgaben (z.B. Bereich A..B oder Python-`...`) sind allein noch kein Hook.
    # Skipped hat oft keine hook id; beide Ruff-Haken teilen die id `ruff`.
    # Der angezeigte Name identifiziert daher denselben Haken in beiden Aufrufen.
    eindeutig = {}
    for p in ergebnis:
        if p["id"] is None and p["ergebnis"] is None and p["s"] is None:
            continue
        alt = eindeutig.get(p["name"])
        if alt is None or alt[2] == "Skipped":
            eindeutig[p["name"]] = (p["id"] or p["name"], p["name"], p["ergebnis"], p["s"])
    return list(eindeutig.values())


def tabelle(pruefungen):
    """(Markdown-Zeilen, Summe in Sekunden). Uebersprungene Hooks haben keine Dauer und zaehlen 0."""
    zeilen = ["| Pruefung | Ergebnis | Sekunden |", "|---|---|---|"]
    summe = 0.0
    ausloeser = 0.0
    for _id, name, ergebnis, s in pruefungen:
        if _id in AUSLOESER_PRUEFER:
            ausloeser += s or 0.0
            name += " (Ausloeser, nicht in der Summe)"
        else:
            summe += s or 0.0
        zeilen.append("| %s | %s | %s |" % (name, ergebnis, "%.2f" % s if s is not None else "-"))
    zeilen.append("| **Summe der Pruefschritte** | | **%.2f** |" % summe)
    if ausloeser:
        zeilen.append("| **Ausloeser-Pruefer (nur bei Ausloeser)** | | **%.2f** |" % ausloeser)
    return zeilen, summe


def cmd_weich(log):
    try:
        pruefungen = lies_pruefungen(Path(log).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        pruefungen = []
    meldungen = ["%s: haelt nicht an" % name for _id, name, erg, _s in pruefungen if erg == "Failed"]
    if not meldungen:
        meldungen = ["Weiche Pruefungen nicht gelaufen; haelt nicht an"]
    for text in meldungen:
        # GitHub-Annotationen: Prozent und Zeilenumbrueche sind Steuerzeichen.
        text = text.encode("ascii", "backslashreplace").decode("ascii")
        print("::warning::" + text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A"))
    ziel = os.environ.get("GITHUB_STEP_SUMMARY")
    if ziel:
        try:
            with open(ziel, "a", encoding="utf-8") as f:
                f.write("### Weiche Pruefungen\n\n" + "\n".join("- " + t for t in meldungen) + "\n\n")
        except OSError:
            print("Job-Zusammenfassung nicht beschreibbar", file=sys.stderr)
    return 0


def cmd_summe(log, log_weich=None):
    try:
        text = Path(log).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print("vortest_zeiten: Log nicht lesbar: %s" % exc, file=sys.stderr)
        return 1
    pruefungen = lies_pruefungen(text)
    if not pruefungen:
        print("vortest_zeiten: keine Pruefung in %s gefunden (kein `pre-commit run -v`-Log?)" % log, file=sys.stderr)
        return 1
    if log_weich is not None:
        try:
            weich = Path(log_weich).read_text(encoding="utf-8", errors="replace")
        except OSError:
            print("::warning::Weiches Log nicht lesbar; Summe nur aus hartem Log, haelt nicht an")
        else:
            pruefungen = lies_pruefungen(text + "\n" + weich)
    zeilen, summe = tabelle(pruefungen)
    zeilen.append("")
    zeilen.append("Grenze laut Plan: Summe <= %d s (ohne Checkout, Einrichtung und Einlass-Wartezeit)%s"
                  % (GRENZE_S, "; UEBER DER GRENZE" if summe > GRENZE_S else ""))
    ausgabe = "\n".join(zeilen)
    print(ausgabe)
    ziel = os.environ.get("GITHUB_STEP_SUMMARY")
    if ziel:
        try:
            with open(ziel, "a", encoding="utf-8") as f:
                f.write("### Vortest-Pruefreihe\n\n%s\n" % ausgabe)
        except OSError as exc:
            print("WARNUNG: Job-Zusammenfassung nicht beschreibbar: %s" % exc, file=sys.stderr)
    return 0


def _gh(args):
    """`gh api <args>`; Rueckgabe = Text. Fehler: RuntimeError (laut, kein Rueckfall)."""
    p = subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL, **verborgen_kwargs())
    if p.returncode != 0:
        raise RuntimeError("gh api %s Exit %d: %s" % (" ".join(args), p.returncode, p.stderr.strip()))
    return p.stdout


def _zeit(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")


def sammle(laeufe, workflow, gh=_gh, leer=None):
    """Je abgeschlossenem Lauf: Wartezeit und Dauer der Prueffreihe, Pruefungen aus dem Job-Log.
    Jeder abgeschlossene Lauf ohne verwertbare Pruefzeilen (abgebrochen, uebersprungen, kein Pruef-Job, keine
    Pruefzeilen im Log) bleibt aus der Auswertung; seine Kennung geht in die Liste `leer`."""
    antwort = json.loads(gh(["repos/{owner}/{repo}/actions/workflows/%s/runs?status=completed&per_page=%d"
                             % (workflow, laeufe)]))
    ergebnisse = []
    for lauf in antwort.get("workflow_runs", [])[:laeufe]:
        jobs = json.loads(gh(["repos/{owner}/{repo}/actions/runs/%s/jobs?per_page=100" % lauf["id"]]))["jobs"]
        # Mit `ks-vortest-test` (kalter-stern) ist `ks-vortest` nur der Ergebnis-Job; sonst prueft er selbst (ks-bau).
        pruefjob = "ks-vortest-test" if any(j["name"] == "ks-vortest-test" for j in jobs) else "ks-vortest"
        test = next((j for j in jobs if j["name"] == pruefjob and j.get("conclusion") in ("success", "failure")), None)
        pruefungen = [] if test is None else lies_pruefungen(
            gh(["repos/{owner}/{repo}/actions/jobs/%s/logs" % test["id"]]))
        if not pruefungen:
            if leer is not None:
                leer.append(lauf["id"])
            continue
        ergebnisse.append({
            "lauf": lauf["id"], "ergebnis": test["conclusion"], "runner": test.get("runner_name"),
            "wartezeit_s": (_zeit(test["started_at"]) - _zeit(test["created_at"])).total_seconds(),
            "pruefungen": pruefungen,
            "summe_s": sum(s or 0.0 for *_x, s in pruefungen),
        })
    return ergebnisse


def auswerten(ergebnisse, uebersprungen=0):
    """Zeilen der Auswertung: Median der Summe, je Pruefung Median/Maximum, Wartezeit."""
    hinweis = ["Ohne verwertbare Pruefzeilen uebersprungen: %d" % uebersprungen] if uebersprungen else []
    if not ergebnisse:
        return ["keine auswertbaren Laeufe (Job `ks-vortest-test` bzw. `ks-vortest` abgeschlossen)", *hinweis]
    je = {}
    for e in ergebnisse:
        for _id, name, _erg, s in e["pruefungen"]:
            if s is not None:
                je.setdefault(name + (" (Ausloeser)" if _id in AUSLOESER_PRUEFER else ""), []).append(s)
    zeilen = ["Laeufe: %d" % len(ergebnisse), *hinweis,
              "Summe der Pruefschritte: Median %.2f s, Maximum %.2f s (Grenze %d s)" % (
                  statistics.median(e["summe_s"] for e in ergebnisse), max(e["summe_s"] for e in ergebnisse), GRENZE_S),
              "Wartezeit des Jobs (started_at - created_at): Median %.1f s, Maximum %.1f s" % (
                  statistics.median(e["wartezeit_s"] for e in ergebnisse), max(e["wartezeit_s"] for e in ergebnisse)),
              "Je Pruefung (Median / Maximum, Sekunden):"]
    summe_median = 0.0
    for name, werte in sorted(je.items()):
        median = statistics.median(werte)
        if not name.endswith("(Ausloeser)"):
            summe_median += median
        zeilen.append("  %-60s %6.2f / %6.2f  (n=%d)" % (name, median, max(werte), len(werte)))
    zeilen.append("Summe der Mediane je Pruefung: %.2f s" % summe_median)
    return zeilen


def cmd_zeiten(laeufe, workflow):
    leer = []
    try:
        ergebnisse = sammle(laeufe, workflow, leer=leer)
    except (RuntimeError, ValueError, KeyError) as exc:
        print("vortest_zeiten: %s" % exc, file=sys.stderr)
        return 1
    print("\n".join(auswerten(ergebnisse, len(leer))))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("summe", help="Tabelle und Summe aus einem `pre-commit run -v`-Log")
    s.add_argument("--log", required=True)
    s.add_argument("--log-weich", help="Optionales Log der weichen Pruefungen; Lesefehler warnen nur")
    w = sub.add_parser("weich", help="Weiche Pruefungen als Warnung melden")
    w.add_argument("--log", required=True)
    z = sub.add_parser("zeiten", help="Auswertung der letzten Laeufe ueber die Jobs-Schnittstelle")
    z.add_argument("--laeufe", type=int, default=20)
    z.add_argument("--workflow", default="ks-vortest.yml")
    a = p.parse_args(argv)
    if a.cmd == "summe":
        return cmd_summe(a.log, a.log_weich)
    if a.cmd == "weich":
        return cmd_weich(a.log)
    return cmd_zeiten(a.laeufe, a.workflow)


if __name__ == "__main__":
    sys.exit(main())
