"""Mutations-Trend: poodle-Berichte als Verlaufszeilen fortschreiben und anzeigen (#3399, E16 von #3236).

Laeuft im woechentlichen Workflow .github/workflows/ks-mutation-trend.yml auf GitHub-hosted Runnern; lokal nur fuer
Tests mit Wegwerf-Dateien. Kein Tor, kein Zielwert, keine Ampel: das Skript zaehlt und zeigt, es urteilt nicht.

Unterbefehle:
  eintragen      --ziel <n> --bericht <poodle-json> [--dauer-s <zahl>] --commit <sha> --verlauf <jsonl>
                 haengt genau eine Zeile an <jsonl> an. Fehlt der Bericht -> status "kein_bericht", ist er
                 unlesbar -> status "unlesbar"; die Zahlen sind dann leer (null) und stderr sagt es laut.
                 Ohne --dauer-s ist dauer_s null (der poodle-Schritt hat keine Startzeit hinterlassen), laut.
  zusammenfuehren --verlauf <jsonl> --neu <jsonl>...
                 haengt die neuen Zeilen an den alten Verlauf an; gleiche datum+ziel+commit nur einmal.
  eintragen      --ziel <n> --budget-gesperrt --commit <sha> --verlauf <jsonl>
                 haengt statt einer Messung die Zeile status "budget_gesperrt" an (Zahlen leer): die Budget-Sperre
                 hat die Messung dieses Laufs verhindert (kein lokaler Ausweichweg, Chef #867).
  eintragen      --ziel <n> --job-ausgefallen --commit <sha> --verlauf <jsonl>
                 haengt die Zeile status "job_ausgefallen" an (Zahlen leer): der Mess-Job des Ziels hat keine
                 Zeilen-Datei hinterlassen (Runner verloren, Job abgebrochen). Der Workflow ruft das im Job trend je
                 geplantem Ziel ohne angekommene Zeilen-Datei auf; sonst bliebe die Luecke im Verlauf unsichtbar.
  zeigen         --verlauf <jsonl> [--md <datei>]
                 Markdown-Tabelle je Ziel, letzte 30 Eintraege, Spalte "Δ Quote zum Vorlauf".
  budget         [--budget-usd <zahl>] --arbeit <ordner> --ausgabe <GITHUB_OUTPUT> [--summary <datei>]
                 liest Sperr- und Budgetstand ueber scripts/ci_testweg.py (stand-summe, sperre-gegenprobe,
                 sperre_zustand, waehle) und schreibt messen=ja|nein und grund=<text>. Entscheidung wie
                 ks-tests-pc.yml mit Weg "github": nein heisst gesperrt, Budget >= 90 %, Stand mit Budget nicht lesbar.
  kosten         --repo <o/r> --lauf <id> [--md <datei>]
                 Roh-Minuten und Kosten je Job dieses Laufs (Satz ci_testweg.SATZ_USD_JE_MIN) plus
                 Hochrechnung je Monat bei 4,35 Laeufen; Lesefehler laut in der Summary, Exit 0.

Format des poodle-1.4.0-JSON-Berichts (installierte Quelle, Abruf #3399): oberste Ebene {"mutant_trials": [...],
"summary": {...}} (poodle/data_types/data.py:206-227, TestingResults); summary-Felder trials, tested, found,
not_found, timeout, errors, success_rate, coverage_display (data.py:151-203, TestingSummary). Verwendet werden
trials/found/not_found/timeout/errors; die Quote rechnet das Skript selbst (found/trials) statt der formatierten
Anzeige coverage_display zu folgen (Anzeigeabweichung in der E15-Akte belegt).

Exit: 0 Erfolg (auch bei Zeile "kein_bericht"/"unlesbar"/"job_ausgefallen"); 2 Aufruffehler, unlesbarer Verlauf oder
Schreibfehler (OSError mit Pfad und Grund auf stderr).
Nur Standardbibliothek (und scripts/ci_testweg.py, ebenfalls nur Standardbibliothek); `gh` nur fuer budget/kosten.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# Haus-Muster wie ci_testweg.py: direkter Skriptstart und Paket-Import.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.start_hilfe import verborgen_kwargs

FELDER = ("datum", "commit", "ziel", "mutanten", "getoetet", "ueberlebt", "zeitueberschreitung", "fehler",
          "quote", "dauer_s", "status")
ZAHL_FELDER = ("mutanten", "getoetet", "ueberlebt", "zeitueberschreitung", "fehler")
# poodle-Summary-Feld -> Verlaufsfeld (data.py:155-160)
SUMMARY_FELDER = {"trials": "mutanten", "found": "getoetet", "not_found": "ueberlebt",
                  "timeout": "zeitueberschreitung", "errors": "fehler"}
STATUS_WERTE = ("ok", "kein_bericht", "unlesbar", "budget_gesperrt", "job_ausgefallen")
# Anzeigefenster: letzte 30 Eintraege je Ziel | Quelle: Auftrag #3399 ("letzte 30 Laeufe") | Folge: aeltere
# Zeilen bleiben im Verlauf, erscheinen nur nicht in der Tabelle.
FENSTER = 30
ZIEL_MUSTER = re.compile(r"^[a-z0-9_]+$")
# Hochrechnung "je Monat": 4,35 Laeufe | Wert 52,14 Wochen je Jahr / 12 Monate, gerundet | Quelle: Entscheid Mini #3236 (2026-12-04, woechentlich) | Folge: Anzeige ist Lauf-Kosten x 4,35,
# kein Abrechnungswert; ein Hand-Start mit langen Zielen verzerrt sie nach oben.
LAEUFE_JE_MONAT = 4.35
# Stand-Quelle der Budget-Sperre: Workflow, dessen fehlgeschlagener Lauf die Ablehnung zeigt (wie ks-tests-pc.yml).
SPERR_WORKFLOW = "ks-tests-pc.yml"


class VerlaufFehler(Exception):
    """Verlaufsdatei fehlt oder enthaelt eine Zeile, die kein Verlaufs-Eintrag ist."""


def _laut(text: str) -> None:
    print("[mutation_trend] " + text, file=sys.stderr)


def _warnung(text: str) -> None:
    """GitHub-Annotation (muss am Zeilenanfang auf stdout stehen); lokal ein normaler Text."""
    print("::warning::" + " ".join(text.split()))


def _jetzt_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _ist_zahl(wert) -> bool:
    return isinstance(wert, int) and not isinstance(wert, bool)


def bericht_lesen(pfad: Path) -> tuple[str, dict]:
    """Liest den poodle-Bericht. Rueckgabe (status, zahlen); zahlen nur bei status "ok" gefuellt."""
    if not pfad.is_file():
        _laut(f"kein poodle-Bericht unter {pfad} - Zeile mit status kein_bericht, Zahlen leer")
        return "kein_bericht", {}
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as fehler:
        _laut(f"poodle-Bericht {pfad} unlesbar ({type(fehler).__name__}: {fehler}) - status unlesbar, Zahlen leer")
        return "unlesbar", {}
    summary = daten.get("summary") if isinstance(daten, dict) else None
    if not isinstance(summary, dict):
        _laut(f"poodle-Bericht {pfad} ohne Objekt 'summary' - status unlesbar, Zahlen leer")
        return "unlesbar", {}
    fehlend = [feld for feld in SUMMARY_FELDER if not _ist_zahl(summary.get(feld))]
    if fehlend:
        _laut(f"poodle-Bericht {pfad}: summary-Felder fehlen oder sind keine ganzen Zahlen: {fehlend} - status unlesbar")
        return "unlesbar", {}
    if summary["trials"] < 1:
        _laut(f"poodle-Bericht {pfad}: summary.trials = {summary['trials']} (poodle bricht ohne Mutanten vor dem "
              "Bericht ab, core.py:33-34) - status unlesbar")
        return "unlesbar", {}
    if _ist_zahl(summary.get("tested")) and summary["tested"] < summary["trials"]:
        _laut(f"poodle-Bericht {pfad}: nur {summary['tested']} von {summary['trials']} Mutanten geprueft - "
              "Quote bezieht sich auf alle Mutanten")
    return "ok", {ziel: summary[quelle] for quelle, ziel in SUMMARY_FELDER.items()}


def zeile_bilden(ziel: str, bericht: Path, dauer_s: float | None, commit: str, datum: str) -> dict:
    status, zahlen = bericht_lesen(bericht)
    zeile = {"datum": datum, "commit": commit, "ziel": ziel}
    for feld in ZAHL_FELDER:
        zeile[feld] = zahlen.get(feld) if status == "ok" else None
    zeile["quote"] = zahlen["getoetet"] / zahlen["mutanten"] if status == "ok" else None
    zeile["dauer_s"] = dauer_s
    zeile["status"] = status
    return zeile


def leer_zeile(ziel: str, commit: str, datum: str, status: str) -> dict:
    """Zeile ohne Messung (Budget-Sperre, ausgefallener Job): Zahlen und Dauer leer."""
    zeile = {"datum": datum, "commit": commit, "ziel": ziel}
    for feld in ZAHL_FELDER:
        zeile[feld] = None
    zeile.update(quote=None, dauer_s=None, status=status)
    return zeile


def sperr_zeile(ziel: str, commit: str, datum: str) -> dict:
    """Zeile fuer eine durch die Budget-Sperre ausgefallene Messung: Zahlen und Dauer leer."""
    return leer_zeile(ziel, commit, datum, "budget_gesperrt")


def verlauf_lesen(pfad: Path) -> list[dict]:
    if not pfad.is_file():
        raise VerlaufFehler(f"Verlauf {pfad} fehlt")
    zeilen = []
    try:
        text = pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as fehler:
        raise VerlaufFehler(f"Verlauf {pfad} unlesbar: {fehler}") from fehler
    for nr, roh in enumerate(text.splitlines(), 1):
        if not roh.strip():
            continue
        try:
            eintrag = json.loads(roh)
        except json.JSONDecodeError as fehler:
            raise VerlaufFehler(f"{pfad}:{nr}: keine JSON-Zeile ({fehler})") from fehler
        if not isinstance(eintrag, dict) or set(eintrag) != set(FELDER):
            raise VerlaufFehler(f"{pfad}:{nr}: Felder {sorted(eintrag) if isinstance(eintrag, dict) else eintrag!r} "
                                f"statt {sorted(FELDER)}")
        if eintrag["status"] not in STATUS_WERTE:
            raise VerlaufFehler(f"{pfad}:{nr}: unbekannter status {eintrag['status']!r}")
        for feld, grund in _typverstoesse(eintrag):
            raise VerlaufFehler(f"{pfad}:{nr}: Feld {feld} {grund} (Wert {eintrag[feld]!r})")
        zeilen.append(eintrag)
    return zeilen


def _typverstoesse(eintrag: dict):
    """Liefert (feld, grund) je Typverstoss: Texte str, Zahlen int/float (ohne bool), bei status != ok null."""
    ok = eintrag["status"] == "ok"
    for feld in ("datum", "commit", "ziel"):
        if not isinstance(eintrag[feld], str):
            yield feld, "ist kein Text"
    for feld in ZAHL_FELDER:
        if not (_ist_zahl(eintrag[feld]) if ok else eintrag[feld] is None):
            yield feld, "ist keine ganze Zahl" if ok else "ist nicht null bei status != ok"
    wert = eintrag["quote"]
    if not ((isinstance(wert, (int, float)) and not isinstance(wert, bool)) if ok else wert is None):
        yield "quote", "ist keine Zahl" if ok else "ist nicht null bei status != ok"
    dauer = eintrag["dauer_s"]
    if dauer is not None and (isinstance(dauer, bool) or not isinstance(dauer, (int, float))):
        yield "dauer_s", "ist weder Zahl noch null"


def _zeile_text(eintrag: dict) -> str:
    return json.dumps({feld: eintrag[feld] for feld in FELDER}, ensure_ascii=False) + "\n"


def _schluessel(eintrag: dict) -> tuple:
    return (eintrag["datum"], eintrag["ziel"], eintrag["commit"])


def _schreiben(pfad: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(pfad.parent), prefix=pfad.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as datei:
            datei.write(text)
        os.replace(tmp, pfad)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def befehl_eintragen(args) -> int:
    if not ZIEL_MUSTER.match(args.ziel):
        _laut(f"--ziel {args.ziel!r} passt nicht auf {ZIEL_MUSTER.pattern}")
        return 2
    if args.budget_gesperrt and args.job_ausgefallen:
        _laut("--budget-gesperrt und --job-ausgefallen schliessen sich aus")
        return 2
    if args.job_ausgefallen:
        _laut(f"Ziel {args.ziel}: Mess-Job ausgefallen (keine Zeilen-Datei angekommen) - Zeile mit status "
              "job_ausgefallen, Zahlen leer")
        zeile = leer_zeile(args.ziel, args.commit, _jetzt_utc(), "job_ausgefallen")
    elif args.budget_gesperrt:
        _laut(f"Ziel {args.ziel}: Budget-Sperre, Messung ausgefallen - Zeile mit status budget_gesperrt, Zahlen leer")
        zeile = sperr_zeile(args.ziel, args.commit, _jetzt_utc())
    else:
        if not args.bericht:
            _laut("--bericht fehlt (nur mit --budget-gesperrt oder --job-ausgefallen darf er fehlen)")
            return 2
        if args.dauer_s is None:
            _laut("kein --dauer-s: dauer_s bleibt leer (poodle-Schritt ohne Startzeit)")
        elif args.dauer_s < 0:
            _laut(f"--dauer-s {args.dauer_s} ist negativ")
            return 2
        zeile = zeile_bilden(args.ziel, Path(args.bericht), args.dauer_s, args.commit, _jetzt_utc())
    try:
        with open(args.verlauf, "a", encoding="utf-8", newline="\n") as datei:
            datei.write(_zeile_text(zeile))
    except OSError as fehler:
        _laut(f"Schreiben nach {args.verlauf} fehlgeschlagen: {fehler}")
        return 2
    print(_zeile_text(zeile), end="")
    return 0


def befehl_zusammenfuehren(args) -> int:
    ziel = Path(args.verlauf)
    try:
        alt = verlauf_lesen(ziel)
        neu = [eintrag for pfad in args.neu for eintrag in verlauf_lesen(Path(pfad))]
    except VerlaufFehler as fehler:
        _laut(str(fehler))
        return 2
    gesehen = {_schluessel(e) for e in alt}
    angehaengt = []
    for eintrag in neu:
        if _schluessel(eintrag) in gesehen:
            _laut(f"Duplikat uebersprungen: datum={eintrag['datum']} ziel={eintrag['ziel']} commit={eintrag['commit']}")
            continue
        gesehen.add(_schluessel(eintrag))
        angehaengt.append(eintrag)
    try:
        _schreiben(ziel, "".join(_zeile_text(e) for e in alt + angehaengt))
    except OSError as fehler:
        _laut(f"Schreiben nach {ziel} fehlgeschlagen: {fehler}")
        return 2
    print(f"{len(angehaengt)} Zeile(n) angehaengt, Verlauf jetzt {len(alt) + len(angehaengt)} Zeile(n)")
    return 0


def _prozent(quote: float | None) -> str:
    return "–" if quote is None else f"{quote * 100:.2f} %"


def _delta(jetzt: float | None, vorher: float | None) -> str:
    if jetzt is None or vorher is None:
        return "–"
    return f"{(jetzt - vorher) * 100:+.2f} pp"


def _feld(wert) -> str:
    return "–" if wert is None else str(wert)


def tabelle(eintraege: list[dict]) -> str:
    teile = ["# Mutations-Trend", "",
             "Kein Tor, kein Zielwert: Zahlen je Lauf, Quote = getötet / Mutanten; "
             "Δ zum Vorlauf in Prozentpunkten zum vorigen Eintrag desselben Ziels; – = keine Zahl.", ""]
    if not eintraege:
        teile += ["Verlauf leer.", ""]
        return "\n".join(teile)
    ziele = sorted({e["ziel"] for e in eintraege})
    for ziel in ziele:
        reihe = sorted((e for e in eintraege if e["ziel"] == ziel), key=lambda e: e["datum"])
        teile += [f"## {ziel}", "",
                  "| Datum (UTC) | Commit | Status | Mutanten | getötet | überlebt | Zeitüberschreitung | Fehler "
                  "| Quote | Δ Quote zum Vorlauf | Dauer (s) |",
                  "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        start = max(0, len(reihe) - FENSTER)
        for i in range(start, len(reihe)):
            e = reihe[i]
            vorher = reihe[i - 1]["quote"] if i > 0 else None
            dauer = "–" if e["dauer_s"] is None else f"{e['dauer_s']:.0f}"
            teile.append(f"| {e['datum']} | `{e['commit'][:10]}` | {e['status']} | {_feld(e['mutanten'])} "
                         f"| {_feld(e['getoetet'])} | {_feld(e['ueberlebt'])} | {_feld(e['zeitueberschreitung'])} "
                         f"| {_feld(e['fehler'])} | {_prozent(e['quote'])} | {_delta(e['quote'], vorher)} | {dauer} |")
        if start:
            teile.append(f"\n{start} ältere Einträge im Verlauf, hier nicht gezeigt.")
        teile.append("")
    return "\n".join(teile)


def befehl_zeigen(args) -> int:
    try:
        eintraege = verlauf_lesen(Path(args.verlauf))
    except VerlaufFehler as fehler:
        _laut(str(fehler))
        return 2
    text = tabelle(eintraege)
    if args.md:
        try:
            with open(args.md, "a", encoding="utf-8", newline="\n") as datei:
                datei.write(text + "\n")
        except OSError as fehler:
            _laut(f"Schreiben nach {args.md} fehlgeschlagen: {fehler}")
            return 2
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0


# ------------------------------------------------------------------ Budget-Sperre und Kosten (#3399, Mini #1321)


class GhFehler(Exception):
    """gh-Aufruf oder seine Antwort unbrauchbar."""


def _gh(argumente: list[str]) -> str:
    try:
        lauf = subprocess.run(["gh", *argumente], capture_output=True, text=True, encoding="utf-8",
                              **verborgen_kwargs())
    except OSError as fehler:
        raise GhFehler(f"gh (GitHub-CLI) nicht startbar: {fehler}") from fehler
    if lauf.returncode != 0:
        letzte = (lauf.stderr or "").strip().splitlines()[-1:] or [""]
        raise GhFehler(f"gh {' '.join(argumente[:2])} Exit {lauf.returncode}: {letzte[0]}")
    return lauf.stdout


def _json(text: str, was: str):
    try:
        return json.loads(text)
    except (ValueError, TypeError) as fehler:
        raise GhFehler(f"{was} nicht auswertbar ({fehler})") from fehler


def _ci_testweg():
    """scripts/ci_testweg.py: einzige Quelle fuer Sperre, Schwelle (BUDGET_SCHWELLE) und Satz (SATZ_USD_JE_MIN)."""
    skripte = str(Path(__file__).resolve().parent)
    if skripte not in sys.path:
        sys.path.insert(0, skripte)
    import ci_testweg
    return ci_testweg


def _jobs_alle(repo: str, lauf) -> dict:
    """Alle Jobs aller Versuche eines Laufs (filter=all, seitenweise), Form {total_count, jobs} wie bei ks-tests-pc."""
    alle: list = []
    seite = 1
    while True:
        antwort = _json(_gh(["api", f"repos/{repo}/actions/runs/{lauf}/jobs?filter=all&per_page=100&page={seite}"]),
                        "Jobs-Antwort")
        jobs = antwort.get("jobs") if isinstance(antwort, dict) else None
        if not isinstance(jobs, list):
            raise GhFehler("Jobs-Antwort ohne Array jobs")
        gesamt = antwort.get("total_count")
        if not _ist_zahl(gesamt) or gesamt < 1:
            raise GhFehler("Jobs-Antwort ohne positive total_count")
        alle.extend(jobs)
        if len(alle) >= gesamt:
            break
        if not jobs:
            raise GhFehler("Jobs-Antwort unvollstaendig")
        seite += 1
    if len(alle) != gesamt:
        raise GhFehler("Jobs-Antwort widerspricht total_count")
    return {"total_count": gesamt, "jobs": alle}


def _stand_holen(ci, repo: str, arbeit: Path) -> tuple[Path, str, str]:
    """Hosted-Stand wie "Hosted-Stand holen" in ks-tests-pc.yml. Rueckgabe (summe_datei, stand_sperre, fehler)."""
    alt = arbeit / "stand-alt"
    alt.mkdir(parents=True, exist_ok=True)
    summe = arbeit / "stand-summe.txt"
    sperre_datei = arbeit / "stand-sperre.txt"
    for datei in (summe, sperre_datei):
        if datei.exists():
            datei.unlink()
    try:
        antwort = _json(_gh(["api", f"repos/{repo}/actions/artifacts?name=ks-hosted-stand&per_page=100"]),
                        "Antwort der Hosted-Stand-Liste")
        if not isinstance(antwort, dict) or not isinstance(antwort.get("artifacts"), list) \
                or "total_count" not in antwort:
            raise GhFehler("Antwort der Hosted-Stand-Liste ohne Feld artifacts/total_count")
        kandidaten = sorted((a for a in antwort["artifacts"]
                             if a.get("name") == "ks-hosted-stand" and a.get("expired") is False),
                            key=lambda a: a["created_at"], reverse=True)[:ci.STAND_FENSTER]
        for kandidat in kandidaten:
            _gh(["run", "download", str(kandidat["workflow_run"]["id"]), "--name", "ks-hosted-stand",
                "--dir", str(alt / str(kandidat["id"])), "--repo", repo])
        rc = ci.main(["stand-summe", "--artefakte", str(alt), "--ausgabe", str(summe),
                      "--sperre-ausgabe", str(sperre_datei)])
        if rc != 0:
            return summe, "", f"Hosted-Stand nicht summierbar (Exit {rc})"
        stand_sperre = sperre_datei.read_text(encoding="utf-8").strip() if sperre_datei.is_file() else ""
        return summe, stand_sperre, ""
    except (GhFehler, KeyError, TypeError, OSError) as fehler:
        return summe, "", f"Hosted-Stand nicht lesbar ({type(fehler).__name__}: {fehler})"


def _gegenprobe(ci, repo: str, arbeit: Path) -> str:
    """Juengster roter ks-tests-pc-Lauf auf Ablehnung pruefen. Rueckgabe frei/gesperrt.../'' (= nicht lesbar, laut)."""
    try:
        laeufe = _json(_gh(["api", f"repos/{repo}/actions/workflows/{SPERR_WORKFLOW}/runs?status=failure&per_page=1"]),
                       "Laufliste")
        liste = laeufe.get("workflow_runs") if isinstance(laeufe, dict) else None
        if not isinstance(liste, list) or laeufe.get("total_count") is None:
            raise GhFehler("Laufliste ohne workflow_runs/total_count")
        if not liste:
            if laeufe["total_count"] != 0:
                raise GhFehler("Laufliste unvollstaendig")
            return "frei"
        lauf_id = liste[0].get("id")
        if not lauf_id:
            raise GhFehler("Lauf ohne id")
        jobs_datei = arbeit / "gegenprobe-jobs.json"
        jobs_datei.write_text(json.dumps(_jobs_alle(repo, lauf_id)), encoding="utf-8")
        probe = arbeit / "gegenprobe.txt"
        if probe.exists():
            probe.unlink()
        rc = ci.main(["sperre-gegenprobe", "--jobs", str(jobs_datei), "--ausgabe", str(probe)])
        if rc != 0:
            raise GhFehler(f"sperre-gegenprobe gescheitert (Exit {rc})")
        return probe.read_text(encoding="utf-8").strip()
    except (GhFehler, OSError) as fehler:
        _warnung(f"Hosted-Sperr-Gegenprobe nicht lesbar: {fehler}")
        return ""


def budget_entscheiden(budget_roh: str, repo: str, arbeit: Path) -> dict:
    """Messen oder nicht. Entscheidung ueber ci_testweg.waehle mit Weg "github": kommt "lokal" zurueck
    (gesperrt, Summe >= BUDGET_SCHWELLE x Budget, Budget ungueltig, mit Budget Stand nicht lesbar), wird NICHT gemessen:
    ein lokaler Ausweichweg ist verboten (Chef #867). Ohne Budget-Variable oder bei unbekanntem Sperrstand bleibt
    "github" mit Warnung - dasselbe wie ks-tests-pc.yml."""
    ci = _ci_testweg()
    arbeit.mkdir(parents=True, exist_ok=True)
    summe_datei, stand_sperre, fehler = _stand_holen(ci, repo, arbeit)
    probe = "" if (stand_sperre.startswith("gesperrt") and not fehler) else _gegenprobe(ci, repo, arbeit)
    sperre = ci.sperre_zustand(None if fehler else stand_sperre, probe)
    wahl = ci.waehle("github", None, budget_roh, str(summe_datei), fehler or None, sperre=sperre)
    messen = wahl["weg"] == "github"
    summe = ci._stand_summe_lesen(str(summe_datei))
    return {"messen": messen, "grund": (wahl["warnung"] or wahl["grund"]).strip(), "sperre": wahl["sperre"],
            "stand_fehler": fehler, "warnung": wahl["warnung"].strip(), "summe_usd": summe, "budget": (budget_roh or "").strip(),
            "schwelle": ci.BUDGET_SCHWELLE}


def _warnfall(e: dict) -> bool:
    """Echter Warnfall: nicht messen, Warnung aus ci_testweg.waehle (Stand/Sperre unbekannt) oder kein Budget gesetzt."""
    return (not e["messen"]) or bool(e.get("warnung")) or not e["budget"]


def _budget_zeile(e: dict) -> str:
    stand = "Stand unbekannt" if e["summe_usd"] is None else f"Stand {e['summe_usd']:.2f} $"
    budget = f"Budget {e['budget']} $ (Sperre ab {e['schwelle'] * 100:.0f} %)" if e["budget"] else "kein Budget gesetzt"
    if not e["messen"]:
        return (f"**Mutations-Messung in diesem Lauf ausgefallen (Budget-Sperre):** {e['grund']} | {stand} | {budget}. "
                "Kein lokaler Ausweichweg (Mutationslaeufe lokal verboten, Chef #867); je Ziel steht eine Zeile "
                "`budget_gesperrt` im Verlauf.")
    hinweis = f" Hinweis: {e['grund']}" if e["grund"] and _warnfall(e) else ""
    return f"Budget-Pruefung: Messung laeuft ({e['sperre']}; {stand}; {budget}).{hinweis}"


def befehl_budget(args) -> int:
    e = budget_entscheiden(args.budget_usd or "", args.repo or "", Path(args.arbeit))
    zeile = _budget_zeile(e)
    print(zeile)
    if _warnfall(e):
        _warnung(zeile)
    ausgabe = [f"messen={'ja' if e['messen'] else 'nein'}", "grund=" + " ".join(e["grund"].split())]
    try:
        if args.summary:
            with open(args.summary, "a", encoding="utf-8", newline="\n") as datei:
                datei.write(zeile + "\n\n")
        with open(args.ausgabe, "a", encoding="utf-8", newline="\n") as datei:
            datei.write("\n".join(ausgabe) + "\n")
    except OSError as fehler:
        _laut(f"Schreiben der Budget-Ausgabe fehlgeschlagen: {fehler}")
        return 2
    return 0


def kosten_text(jobs_json: dict, jetzt: datetime | None = None) -> str:
    """Markdown: Roh-Minuten und Kosten je Job (Satz = ci_testweg.SATZ_USD_JE_MIN), Summe, Monats-Hochrechnung."""
    ci = _ci_testweg()
    jetzt = jetzt or datetime.now(timezone.utc)
    zeilen = []
    summe_min = 0
    unbekannt = 0
    for job in jobs_json.get("jobs", []):
        name = job.get("name") or "<ohne Name>"
        kopie = dict(job)
        laeuft = bool(kopie.get("started_at")) and not kopie.get("completed_at")
        if laeuft:
            kopie["completed_at"] = jetzt.isoformat().replace("+00:00", "Z")
        try:
            minuten = ci.rohminuten({"jobs": [kopie]})
        except ci.WegFehler as fehler:
            unbekannt += 1
            zeilen.append(f"| {name} | nicht bestimmbar | – | {fehler} |")
            continue
        summe_min += minuten
        zeilen.append(f"| {name} | {minuten} | {minuten * ci.SATZ_USD_JE_MIN:.2f} | "
                      f"{'läuft noch, bis jetzt gemessen' if laeuft else ''} |")
    kosten = summe_min * ci.SATZ_USD_JE_MIN
    teile = ["## Kosten dieses Laufs", "",
             f"Rechnung aus Job-Laufzeiten, keine Abrechnung: volle Minuten je Job (aufgerundet), Satz "
             f"{ci.SATZ_USD_JE_MIN:.3f} $/min (`ci_testweg.SATZ_USD_JE_MIN`, ein Satz für alle Jobs - "
             "Linux-Jobs werden bei GitHub niedriger berechnet, die Summe ist eine Obergrenze).", "",
             "| Job | Minuten | Kosten ($) | Anmerkung |", "|---|---:|---:|---|"]
    teile += zeilen or ["| (keine Jobs gelesen) | – | – | |"]
    teile.append(f"| **Summe** | **{summe_min}** | **{kosten:.2f}** | "
                 f"{f'ohne {unbekannt} nicht bestimmbare(n) Job(s)' if unbekannt else ''} |")
    teile += ["", f"Hochrechnung je Monat bei {LAEUFE_JE_MONAT} Läufen: **{kosten * LAEUFE_JE_MONAT:.2f} $** "
              f"(diese Lauf-Kosten x {LAEUFE_JE_MONAT}; bei Hand-Start mit langen Zielen nicht aussagekräftig; "
              "die Minuten dieses Workflows fließen nicht in die Kette `ks-hosted-stand` und damit nicht in den "
              "Budgetstand der Sperre).", ""]
    return "\n".join(teile)


def befehl_kosten(args) -> int:
    try:
        text = kosten_text(_jobs_alle(args.repo, args.lauf))
    except GhFehler as fehler:
        text = f"## Kosten dieses Laufs\n\n**Kosten nicht lesbar:** {fehler}\n"
        _warnung(f"Kosten nicht lesbar: {fehler}")
    if args.md:
        try:
            with open(args.md, "a", encoding="utf-8", newline="\n") as datei:
                datei.write(text + "\n")
        except OSError as fehler:
            _laut(f"Schreiben nach {args.md} fehlgeschlagen: {fehler}")
            return 2
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0


def parser_bauen() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    unter = parser.add_subparsers(dest="befehl", required=True)
    p = unter.add_parser("eintragen", help="eine Verlaufszeile aus einem poodle-Bericht anhaengen")
    p.add_argument("--ziel", required=True)
    p.add_argument("--bericht")
    p.add_argument("--budget-gesperrt", dest="budget_gesperrt", action="store_true",
                   help="Zeile status budget_gesperrt statt einer Messung (ohne --bericht)")
    p.add_argument("--job-ausgefallen", dest="job_ausgefallen", action="store_true",
                   help="Zeile status job_ausgefallen statt einer Messung (ohne --bericht)")
    p.add_argument("--dauer-s", dest="dauer_s", type=float)
    p.add_argument("--commit", required=True)
    p.add_argument("--verlauf", required=True)
    p.set_defaults(funktion=befehl_eintragen)
    p = unter.add_parser("zusammenfuehren", help="neue Zeilen an den Verlauf anhaengen, Duplikate einmal")
    p.add_argument("--verlauf", required=True)
    p.add_argument("--neu", required=True, nargs="+")
    p.set_defaults(funktion=befehl_zusammenfuehren)
    p = unter.add_parser("zeigen", help="Markdown-Tabelle je Ziel")
    p.add_argument("--verlauf", required=True)
    p.add_argument("--md", help="Datei, an die die Tabelle angehaengt wird (z. B. $GITHUB_STEP_SUMMARY)")
    p.set_defaults(funktion=befehl_zeigen)
    p = unter.add_parser("budget", help="Sperr-/Budgetstand lesen und entscheiden, ob gemessen wird")
    p.add_argument("--budget-usd", dest="budget_usd", default=os.environ.get("KS_HOSTED_BUDGET_USD", ""))
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    p.add_argument("--arbeit", required=True, help="Wegwerf-Ordner fuer Stand-Artefakte und Zwischendateien")
    p.add_argument("--ausgabe", required=True, help="GITHUB_OUTPUT: messen=ja|nein, grund=<text>")
    p.add_argument("--summary", help="Datei, an die die Zeile angehaengt wird (z. B. $GITHUB_STEP_SUMMARY)")
    p.set_defaults(funktion=befehl_budget)
    p = unter.add_parser("kosten", help="Roh-Minuten und Kosten je Job dieses Laufs")
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    p.add_argument("--lauf", default=os.environ.get("GITHUB_RUN_ID", ""))
    p.add_argument("--md", help="Datei, an die der Abschnitt angehaengt wird (z. B. $GITHUB_STEP_SUMMARY)")
    p.set_defaults(funktion=befehl_kosten)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = parser_bauen().parse_args(argv)
    return args.funktion(args)


if __name__ == "__main__":
    sys.exit(main())
