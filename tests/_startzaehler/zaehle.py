# -*- coding: utf-8 -*-
"""Startzaehler-Treiber (SYS-PCLAST-01 W5, P1).

    python tests/_startzaehler/zaehle.py messen  --aus <Befund-Ablage>/W5_startzahlen_basis.json
    python tests/_startzaehler/zaehle.py tabelle --basis A.json [--nachher B.json]

`messen`: je Datei aus `dateien.txt` ein eigener pytest-Lauf (eigener --basetemp, ohne
xdist), mit dem Zaehler aus `sitecustomize.py` (PYTHONPATH + KS_STARTZAEHLER_DIR).
Zaehlt git, python und sonstige Programme getrennt (Grenze: siehe sitecustomize.py).
`tabelle`: rendert Markdown aus der JSON; Zahlen werden nie von Hand getippt.

Werte (Wert · Quelle · Folge):
  --parallel 4  · Vorgabe der fruehren M2c-Messung (Auftrag W5) · vier Dateien gleichzeitig,
                  Startzahlen sind davon unabhaengig, nur die Laufzeit schwankt.
  Zeitgrenze    · keine Stoppuhr; ein Lauf endet mit pytest (Lebenszeichen-Regel).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parents[1]
ARTEN = ("git", "python", "sonst")


def dateien_lesen(pfad=None):
    pfad = Path(pfad) if pfad else HIER / "dateien.txt"
    return [z.strip() for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]


def eine_datei(datei, arbeit, pytest_args, ganz=None):
    ordner = Path(tempfile.mkdtemp(prefix="sz_", dir=arbeit))
    zaehl = ordner / "z"
    zaehl.mkdir()
    env = dict(os.environ, KS_STARTZAEHLER_DIR=str(zaehl),
               PYTHONPATH=os.pathsep.join([str(HIER)] + ([os.environ["PYTHONPATH"]]
                                                          if os.environ.get("PYTHONPATH") else [])))
    t0 = time.time()
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        "--basetemp", str(ordner / "bt"), *[str(Path("tests") / d) for d in (ganz or [datei])], *pytest_args],
                       cwd=str(WURZEL), env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    dauer = round(time.time() - t0, 1)
    arten, sonst, git_namen, py_namen = Counter(), Counter(), Counter(), Counter()
    for log in zaehl.glob("*.log"):
        for zeile in log.read_text(encoding="utf-8", errors="replace").splitlines():
            art, _, name = zeile.partition("\t")
            arten[art] += 1
            {"sonst": sonst, "git": git_namen, "python": py_namen}.get(art, Counter())[name] += 1
    schluss = (p.stdout.strip().splitlines() or [""])[-1]
    zahlen = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|error|errors|skipped)", schluss)}
    shutil.rmtree(ordner, ignore_errors=True)
    return {"datei": datei, "git": arten["git"], "python": arten["python"], "sonst": arten["sonst"],
            "gesamt": sum(arten.values()), "sonst_namen": dict(sonst.most_common(8)),
            "git_namen": dict(git_namen.most_common(12)), "python_namen": dict(py_namen.most_common(8)),
            "exit": p.returncode, "pytest_schluss": schluss, "tests": zahlen, "sekunden": dauer}


def messen(args):
    dateien = args.nur.split(",") if args.nur else dateien_lesen(args.dateien)
    arbeit = Path(args.arbeit) if args.arbeit else Path(tempfile.mkdtemp(prefix="sz_arbeit_"))
    arbeit.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        ergebnis = list(pool.map(lambda d: eine_datei(d, arbeit, args.pytest_args), dateien))
    summe = {k: sum(r[k] for r in ergebnis) for k in (*ARTEN, "gesamt")}
    doc = {"etikett": args.etikett, "stand": time.strftime("%Y-%m-%d %H:%M"), "parallel": args.parallel,
           "zaehler": "tests/_startzaehler/sitecustomize.py (Popen + os.system; git-interne Starts nicht gezaehlt)",
           "summe": summe, "dateien": ergebnis}
    Path(args.aus).parent.mkdir(parents=True, exist_ok=True)
    Path(args.aus).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(tabelle_text(doc, None))
    return 0 if all(r["exit"] == 0 for r in ergebnis) else 1


def gesamt(args):
    """Alle Dateien in EINEM pytest-Lauf mit xdist (`-n N`): zaehlt, was prozessuebergreifend geteilte
    Vorlagen (E3) bewirken. Eine Zeile Ergebnis, keine Aufteilung nach Datei."""
    dateien = dateien_lesen(args.dateien)
    arbeit = Path(args.arbeit) if args.arbeit else Path(tempfile.mkdtemp(prefix="sz_arbeit_"))
    arbeit.mkdir(parents=True, exist_ok=True)
    r = eine_datei("alle %d Dateien (xdist -n %d)" % (len(dateien), args.arbeiter), arbeit,
                   ["-p", "xdist", "-n", str(args.arbeiter)], ganz=dateien)
    doc = {"etikett": args.etikett, "stand": time.strftime("%Y-%m-%d %H:%M"), "arbeiter": args.arbeiter,
           "zaehler": "tests/_startzaehler/sitecustomize.py", "summe": {k: r[k] for k in (*ARTEN, "gesamt")},
           "dateien": [r]}
    Path(args.aus).parent.mkdir(parents=True, exist_ok=True)
    Path(args.aus).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(tabelle_text(doc, None))
    return r["exit"]


def sammeln(args):
    """Testnamen aller Dateien (sortiert, eine Zeile je Test) - fuer den Vorher/Nachher-Vergleich."""
    pfade = [str(Path("tests") / d) for d in dateien_lesen(args.dateien)]
    p = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *pfade],
                       cwd=str(WURZEL), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", stdin=subprocess.DEVNULL)
    ids = sorted(z.strip() for z in p.stdout.splitlines() if "::" in z)
    Path(args.aus).parent.mkdir(parents=True, exist_ok=True)
    Path(args.aus).write_text("\n".join(ids) + "\n", encoding="utf-8")
    print("%d Tests gesammelt, pytest-Exit %d -> %s" % (len(ids), p.returncode, args.aus))
    if p.returncode != 0:
        print(p.stdout[-2000:], p.stderr[-2000:])
    return p.returncode


def tabelle_text(basis, nachher):
    zeilen = []
    if nachher is None:
        zeilen += ["| Datei | git | python | sonst | gesamt | Tests |", "|---|---:|---:|---:|---:|---|"]
        for r in basis["dateien"]:
            zeilen.append("| %s | %d | %d | %d | %d | %s |" % (
                r["datei"], r["git"], r["python"], r["sonst"], r["gesamt"], r["pytest_schluss"]))
        s = basis["summe"]
        zeilen.append("| **Summe** | %d | %d | %d | %d | |" % (s["git"], s["python"], s["sonst"], s["gesamt"]))
        return "\n".join(zeilen)
    n_je = {r["datei"]: r for r in nachher["dateien"]}
    zeilen += ["| Datei | git vorher→nachher | python vorher→nachher | gesamt vorher→nachher |", "|---|---:|---:|---:|"]
    for r in basis["dateien"]:
        n = n_je[r["datei"]]
        zeilen.append("| %s | %d→%d | %d→%d | %d→%d |" % (
            r["datei"], r["git"], n["git"], r["python"], n["python"], r["gesamt"], n["gesamt"]))
    a, b = basis["summe"], nachher["summe"]
    zeilen.append("| **Summe** | %d→%d | %d→%d | %d→%d |" % (
        a["git"], b["git"], a["python"], b["python"], a["gesamt"], b["gesamt"]))
    return "\n".join(zeilen)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="befehl", required=True)
    m = sub.add_parser("messen")
    m.add_argument("--aus", required=True)
    m.add_argument("--etikett", default="")
    m.add_argument("--dateien", help="Liste (eine Datei je Zeile); Vorgabe: dateien.txt")
    m.add_argument("--nur", help="nur diese Dateien (Komma-getrennt), statt der Liste")
    m.add_argument("--parallel", type=int, default=4)
    m.add_argument("--arbeit", help="Ordner fuer die Wegwerf-basetemps (Vorgabe: neuer Temp-Ordner)")
    m.add_argument("pytest_args", nargs="*")
    c = sub.add_parser("sammeln")
    c.add_argument("--aus", required=True)
    c.add_argument("--dateien")
    g = sub.add_parser("gesamt")
    g.add_argument("--aus", required=True)
    g.add_argument("--etikett", default="")
    g.add_argument("--dateien")
    g.add_argument("--arbeiter", type=int, default=4)
    g.add_argument("--arbeit")
    t = sub.add_parser("tabelle")
    t.add_argument("--basis", required=True)
    t.add_argument("--nachher")
    a = ap.parse_args(argv)
    if a.befehl == "messen":
        return messen(a)
    if a.befehl == "gesamt":
        return gesamt(a)
    if a.befehl == "sammeln":
        return sammeln(a)
    basis = json.loads(Path(a.basis).read_text(encoding="utf-8"))
    nachher = json.loads(Path(a.nachher).read_text(encoding="utf-8")) if a.nachher else None
    print(tabelle_text(basis, nachher))
    return 0


if __name__ == "__main__":
    sys.exit(main())
