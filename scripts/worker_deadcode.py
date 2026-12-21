#!/usr/bin/env python3
"""Worker-Routine `deadcode` (SYS-WORKER-01 W9-E1/E1b): toten Code und Refactor-Kandidaten in `scripts/` finden.

Das Skript LIEST nur und meldet. Es aendert nichts im Repo, legt nichts an und raeumt nichts weg
(Loeschen und Umbauen entscheidet allein Hans, Bauplan W9 "Grenzen").

Vier Fremdaufrufe, alle nur lesend, alle ueber die einspritzbare Funktion `prozess` (Argumentliste, nie ueber eine Shell):
  1. vulture ueber `scripts/` (alle Treffer)              -> Liste A + B
  2. vulture ueber `scripts/ tests/` (Aufrufer aus Tests)  -> Liste A (nirgends gefunden) gegen B (Name nur in Tests)
  3. dead im Wurzelordner ohne docs/ (zweite Stimme)     -> `stimmen`/`stufe`, Zusatztreffer als `dead_zusatz`
  4. radon cc (Komplexitaet)                               -> getrennte Refactor-Liste ab Rang E
Dazu je Fund eine Gegenprobe mit `git grep` ueber Dateien, die vulture nicht liest (Workflow, Shell, JSON ...).

Aufruf: python scripts/worker_deadcode.py [--json] [--nur-pruefen] [--ohne-liste-b] [--rang E|D] [--root <D>]
`--nur-pruefen` wird angenommen (der Starter reicht es im Probelauf durch) und aendert nichts, weil das Skript ohnehin nur liest.
Exit 0 = Lauf durchgelaufen (auch mit Warnungen oder null Funden); Exit 1 = lauter Abbruch (`ABBRUCH: ...` auf stderr,
kein JSON, kein zweiter Versuch, kein Teilbericht). Mit --json genau ein JSON-Objekt auf stdout.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
import wurzeln  # noqa: E402  (Papier-Namen)

INSTALLATION = "python -m pip install -r requirements-worker.txt"
GEMELDETE_WURZEL = "scripts/"
TOP_ARCHIV = wurzeln.ARCHIV_ORDNER + "/"   # repo-relativ (git)
AUSGESCHLOSSEN = ("scripts/" + TOP_ARCHIV, "scripts/bench/", "scripts/po_auszaehlung/")
VULTURE_ARGS = ["--min-confidence", "60", "--ignore-names", "visit_*,test_*",
                "--ignore-decorators", "@field_validator,@validator,@property"]
FUND_ARTEN = ("function", "method", "class")
ZAEHL_ARTEN = {"variable": "variablen", "attribute": "attribute", "property": "attribute", "import": "importe"}
RAENGE = "ABCDEF"
STANDARD_RANG = "E"
HINWEIS_LISTE_B = "Name nur in Tests gefunden, Aufruf nicht geprüft"
GREP_DATEIEN = ("*.yml", "*.yaml", "*.sh", "*.cmd", "*.ps1", "*.json", "*.xml", "*.toml", ".claude/")
# dead --exclude (#4456): Regex auf repo-relative Pfade; schliesst docs/ und tests/fixtures/ (Pfad-Anfang) und den
# Archiv-Ordner (jede Tiefe) aus. Quelle: Befund #4456 (SyntaxWarning aus docs/-Dateien kippte den Lauf). Konsequenz:
# Symbole, die nur dort definiert oder benutzt werden, zaehlen fuer dead nicht (gleicher Geltungsbereich wie GREP_AUSNAHMEN).
DEAD_EXCLUDE = r"^(docs|tests/fixtures)/|(^|/)" + re.escape(wurzeln.ARCHIV_ORDNER) + "/"
GREP_AUSNAHMEN = (":(exclude)tests/fixtures", ":(exclude)plan", ":(exclude)docs", ":(exclude,glob)**/" + TOP_ARCHIV + "**")

VULTURE_ZEILE = re.compile(r"^(?P<datei>.+?):(?P<zeile>\d+): unused (?P<art>[a-z]+) '(?P<name>.+)' "
                           r"\((?P<n>\d+)% confidence\)$")
PY_WARNUNG = re.compile(r"^\S.*:\d+: \w*Warning: ")
ANDERE_ZEILE = re.compile(r"^(?P<datei>.+?):(?P<zeile>\d+): (?P<text>(?:unreachable code|unsatisfiable) .*"
                          r"\(\d+% confidence\))$")
DEAD_ZEILE = re.compile(r"^(?P<name>\S+) is (?:never read|only referenced in tests), defined in (?P<orte>.+)$")
DEAD_ORT = re.compile(r"^(?P<datei>.+):(?P<zeile>\d+)$")
RADON_DATEI = re.compile(r"^(?P<datei>\S.*)$")
RADON_BLOCK = re.compile(r"^\s+(?P<k>[FMC]) (?P<zeile>\d+):\d+ (?P<name>.+) - (?P<rang>[A-F]) \((?P<zahl>\d+)\)$")
RADON_FEHLER = re.compile(r"^\s+ERROR: (?P<text>.*)$")
GREP_TREFFER = re.compile(r"^(?P<datei>.+?):(?P<zeile>\d+):")


class Abbruch(Exception):
    """Lauter Abbruch: `ABBRUCH: <Text>` auf stderr, Exit 1, kein JSON."""


# --------------------------------------------------------------------------- #
# Aussenaufruf (einspritzbar)
# --------------------------------------------------------------------------- #
def prozess_standard(argv, cwd):
    """Ein Kindprozess mit Argumentliste (nie ueber eine Shell); Rueckgabe (returncode, stdout, stderr)."""
    try:
        p = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", stdin=subprocess.DEVNULL)
    except OSError as exc:
        raise Abbruch("Programm %s nicht startbar: %s" % (argv[0], exc)) from exc
    return p.returncode, p.stdout, p.stderr


def _norm(pfad):
    return pfad.replace("\\", "/")


def _zeilen(text):
    return [z.rstrip("\r") for z in (text or "").split("\n") if z.strip()]


def _letzte(err, out=""):
    z = _zeilen(err) or _zeilen(out)
    return z[-1].strip() if z else "keine Ausgabe"


def _modul_pruefen(modul, rc, err):
    if rc != 0 and ("No module named %s" % modul) in (err or ""):
        raise Abbruch("%s nicht installiert. Installation: %s" % (modul, INSTALLATION))


def ausgeschlossen(datei):
    return datei.startswith(AUSGESCHLOSSEN)


# --------------------------------------------------------------------------- #
# vulture
# --------------------------------------------------------------------------- #
def vulture_lauf(prozess, root, ziele, auslassung=None):
    """(Treffer, andere Pruefungen von vulture (Datei-Liste), Warnungen). Exit 0 oder 3 ist normal, jeder andere
    Exit endet laut. `andere` = bekannte Fundklassen ohne Namen (`unreachable code`, `unsatisfiable ...`): nur gezaehlt."""
    argv = [sys.executable, "-m", "vulture", *ziele, *VULTURE_ARGS]
    rc, out, err = prozess(argv, root)
    _modul_pruefen("vulture", rc, err)
    if rc not in (0, 3):
        raise Abbruch("vulture endete mit Exit %s: %s" % (rc, _letzte(err, out)))
    treffer, andere, warnungen = [], [], []
    for z in _zeilen(out):
        m = VULTURE_ZEILE.match(z)
        if not m:
            a = ANDERE_ZEILE.match(z)
            if a:
                andere.append(_norm(a["datei"]))
            else:
                warnungen.append(z)
                if auslassung is not None:
                    auslassung("vulture", "Ausgabezeile nicht ausgewertet", z)
            continue
        treffer.append({"datei": _norm(m["datei"]), "zeile": int(m["zeile"]), "art": m["art"],
                        "name": m["name"], "vertrauen": int(m["n"])})
    warnungen.extend(_zeilen(err))
    return treffer, andere, warnungen


# --------------------------------------------------------------------------- #
# dead
# --------------------------------------------------------------------------- #
def _stderr_ohne_warnungen(err):
    """(Python-Warnungen samt eingerueckter Quelltext-Folgezeile, uebrige stderr-Zeilen)."""
    warn, rest, zeilen, i = [], [], _zeilen(err), 0
    while i < len(zeilen):
        ist_warnung = bool(PY_WARNUNG.match(zeilen[i]))
        (warn if ist_warnung else rest).append(zeilen[i])
        i += 1
        if ist_warnung and i < len(zeilen) and zeilen[i][:1].isspace():
            warn.append(zeilen[i])
            i += 1
    return warn, rest


def dead_lauf(prozess, root, auslassung=None):
    """(Orte [(datei, name, zeile)], Warnungen). Exit 1 = Funde; Python-Warnungen auf stderr sind Warnungen,
    uebriger stderr bei Exit 1 = Absturz."""
    rc, out, err = prozess([sys.executable, "-m", "dead", "--exclude", DEAD_EXCLUDE], root)
    _modul_pruefen("dead", rc, err)
    py_warn, rest = _stderr_ohne_warnungen(err)
    if rc not in (0, 1) or (rc == 1 and rest):
        raise Abbruch("dead endete mit Exit %s: %s" % (rc, _letzte(err, out)))
    orte, warnungen = [], py_warn + rest     # stderr woertlich als Warnung (Exit 1 mit Rest-stderr ist schon Abbruch)
    for z in _zeilen(out):
        m = DEAD_ZEILE.match(z)
        if not m:
            warnungen.append(z)
            if auslassung is not None:
                auslassung("dead", "Ausgabezeile nicht ausgewertet", z)
            continue
        for ort in m["orte"].split(", "):
            o = DEAD_ORT.match(ort.strip())
            if not o:
                warnungen.append(z)
                if auslassung is not None:
                    auslassung("dead", "Ausgabezeile nicht ausgewertet", z)
                break
            orte.append((_norm(o["datei"]), m["name"], int(o["zeile"])))
    return orte, warnungen


# --------------------------------------------------------------------------- #
# radon
# --------------------------------------------------------------------------- #
def radon_lauf(prozess, root, auslassung=None):
    """(Bloecke [{datei, zeile, name, rang, zahl}], Warnungen); immer ab Rang D (Rang D wird nur gezaehlt)."""
    rc, out, err = prozess([sys.executable, "-m", "radon", "cc", "scripts", "-s", "-n", "D"], root)
    _modul_pruefen("radon", rc, err)
    if rc != 0:
        raise Abbruch("radon endete mit Exit %s: %s" % (rc, _letzte(err, out)))
    bloecke, warnungen, datei = [], [], None
    warnungen.extend(_zeilen(err))     # stderr bei Exit 0: wortlich als Warnung, nie als Dateiname lesen
    for z in _zeilen(out):
        b, f = RADON_BLOCK.match(z), RADON_FEHLER.match(z)
        if b and datei is None:
            warnungen.append("radon: Block ohne Dateiueberschrift verworfen: " + z.strip())
            if auslassung is not None:
                auslassung("radon", "Block nicht ausgewertet", z.strip())
        elif b:
            bloecke.append({"datei": datei, "zeile": int(b["zeile"]), "name": b["name"],
                            "rang": b["rang"], "zahl": int(b["zahl"])})
        elif f:
            warnungen.append("radon %s: %s" % (datei, f["text"]))
            if auslassung is not None:
                auslassung("radon", "1 Datei nicht ausgewertet", f["text"])
        elif RADON_DATEI.match(z) and not z[0].isspace() and z.strip().endswith(".py"):
            datei = _norm(z.strip())
        else:
            warnungen.append(z)
            if auslassung is not None:
                auslassung("radon", "Ausgabezeile nicht ausgewertet", z)
            if not z[0].isspace():
                datei = None      # Folgebloecke gehoeren nicht mehr zur Datei davor
    return bloecke, warnungen


# --------------------------------------------------------------------------- #
# Gegenprobe Fremdaufruf
# --------------------------------------------------------------------------- #
def fremdaufruf(prozess, root, fund, auslassung=None):
    """(Fundstelle `datei:zeile` eines Aufrufs in Dateien, die vulture nicht liest, sonst None; Warnungen).
    Exit 0 und 1 sind normal, jeder andere Exit endet laut; jede stderr-Zeile und jede unlesbare Trefferzeile
    steht woertlich in den Warnungen."""
    argv = ["git", "grep", "-n", "-w", "-I", "-F", "-e", fund["name"], "--", *GREP_DATEIEN, *GREP_AUSNAHMEN]
    rc, out, err = prozess(argv, root)
    if rc not in (0, 1):
        raise Abbruch("git grep endete mit Exit %s: %s" % (rc, _letzte(err, out)))
    warnungen = ["git grep %s: %s" % (fund["name"], z) for z in _zeilen(err)]
    stelle = None
    for z in _zeilen(out):
        m = GREP_TREFFER.match(z)
        if not m:
            warnungen.append("git grep %s: unlesbare Zeile: %s" % (fund["name"], z))
            if auslassung is not None:
                auslassung("git grep", "Ausgabezeile nicht ausgewertet", z)
            continue
        datei = _norm(m["datei"])
        if datei == fund["datei"] and int(m["zeile"]) == fund["zeile"]:
            continue          # die Definition selbst
        stelle = stelle or "%s:%s" % (datei, m["zeile"])
    return stelle, warnungen


# --------------------------------------------------------------------------- #
# Lauf
# --------------------------------------------------------------------------- #
def _kurz(sha):
    return (sha or "").strip()[:9] or "unbekannt"


def _stand(prozess, root, warnungen):
    rc, out, err = prozess(["git", "rev-parse", "HEAD"], root)
    if rc != 0:
        raise Abbruch("git rev-parse HEAD fehlgeschlagen: %s" % _letzte(err, out))
    head = _kurz(out)
    _sammle(warnungen, ["git rev-parse HEAD: " + z for z in _zeilen(err)])
    rc2, out2, err2 = prozess(["git", "rev-parse", "origin/main"], root)
    _sammle(warnungen, ["git rev-parse origin/main: " + z for z in _zeilen(err2)])
    if rc2 != 0:
        warnungen.append({"text": "origin/main nicht lesbar, Stand %s nicht gegen origin/main geprueft" % head})
    elif _kurz(out2) != head:
        warnungen.append({"text": "Stand %s ≠ origin/main %s" % (head, _kurz(out2))})
    return head


def _sammle(warnungen, texte):
    for t in texte:
        if {"text": t} not in warnungen:
            warnungen.append({"text": t})


def lauf(root, prozess=prozess_standard, nur_pruefen=False, liste_b=True, rang=STANDARD_RANG):
    root = Path(root)
    warnungen = []
    stand = _stand(prozess, root, warnungen)
    z = {"roh": 0, "ausgeschlossen": 0, "funktionen_methoden": 0, "liste_a": 0, "liste_b": 0, "fremdaufruf": 0,
         "variablen": 0, "attribute": 0, "importe": 0, "sonstige": 0, "dead_zusatz": 0, "dead_ausserhalb": 0,
         "refactor": 0, "refactor_rang_d": 0, "nicht_ausgewertet": 0}
    verluste = {}

    def auslassung(quelle, grund, auswirkung):
        z["nicht_ausgewertet"] += 1
        verluste.setdefault(quelle, []).append((grund, auswirkung))

    # 1/2 vulture
    t1, a1, w1 = vulture_lauf(prozess, root, ["scripts/"], auslassung)
    t2, _a2, w2 = vulture_lauf(prozess, root, ["scripts/", "tests/"], auslassung)
    _sammle(warnungen, w1 + w2)
    z["roh"] = len(t1)
    z["sonstige"] = len(a1)
    in_lauf2 = {(t["datei"], t["name"]) for t in t2 if t["datei"].startswith(GEMELDETE_WURZEL)}
    in_lauf1 = {(t["datei"], t["name"]) for t in t1}
    for datei, name in sorted(in_lauf2 - in_lauf1):
        warnungen.append({"text": "vulture Lauf 2 nennt %s::%s, Lauf 1 nicht (nicht eingeordnet)" % (datei, name)})
    funde = []
    for t in t1:
        if ausgeschlossen(t["datei"]):
            z["ausgeschlossen"] += 1
        elif t["art"] in FUND_ARTEN:
            funde.append(t)
        elif t["art"] in ZAEHL_ARTEN:
            z[ZAEHL_ARTEN[t["art"]]] += 1
        else:
            warnungen.append({"text": "unbekannte vulture-Art %r: %s:%s %s" % (t["art"], t["datei"], t["zeile"], t["name"])})
            auslassung("vulture", "unbekannte Art nicht bewertet", t["art"])
    z["funktionen_methoden"] = len(funde)

    # 3 dead
    orte, w3 = dead_lauf(prozess, root, auslassung)
    _sammle(warnungen, w3)
    dead_namen = {(d, n) for d, n, _z in orte}
    vulture_namen = {(t["datei"], t["name"]) for t in funde}
    dead_zusatz, gesehen = [], set()
    for datei, name, zeile in orte:
        if (datei, name) in vulture_namen or name.strip("_") == "" or (datei, name, zeile) in gesehen:
            continue
        gesehen.add((datei, name, zeile))
        if ausgeschlossen(datei) or datei.startswith(TOP_ARCHIV):
            z["ausgeschlossen"] += 1
        elif datei.startswith(GEMELDETE_WURZEL):
            dead_zusatz.append({"name": name, "datei": datei, "zeile": zeile})
        else:
            z["dead_ausserhalb"] += 1
    dead_zusatz.sort(key=lambda e: (e["datei"], e["zeile"], e["name"]))
    z["dead_zusatz"] = len(dead_zusatz)

    # Einteilung A/B, Gegenprobe, Ausgabe
    melden, uebersprungen = [], []
    for t in sorted(funde, key=lambda e: (e["datei"], e["zeile"], e["name"])):
        ist_a = (t["datei"], t["name"]) in in_lauf2
        z["liste_a" if ist_a else "liste_b"] += 1
        if not ist_a and not liste_b:
            continue
        detail = "%s::%s" % (t["datei"], t["name"])
        stelle, wg = fremdaufruf(prozess, root, t, auslassung)
        _sammle(warnungen, wg)
        if stelle:
            z["fremdaufruf"] += 1
            uebersprungen.append({"nr": 0, "grund": "fremdaufruf", "detail": detail, "fundstelle": stelle})
            continue
        bestaetigt = (t["datei"], t["name"]) in dead_namen
        eintrag = {"nr": 0, "grund": "toter-code" if ist_a else "name-in-tests", "detail": detail,
                   "zeile": t["zeile"], "vertrauen": t["vertrauen"], "art": t["art"],
                   "stimmen": 2 if bestaetigt else 1, "stufe": "bestaetigt" if bestaetigt else "einzeln"}
        if not ist_a:
            eintrag["hinweis"] = HINWEIS_LISTE_B
        melden.append(eintrag)

    # 4 radon (getrennt vom toten Code)
    bloecke, w4 = radon_lauf(prozess, root, auslassung)
    _sammle(warnungen, w4)
    refactor = []
    for b in bloecke:
        if ausgeschlossen(b["datei"]) or b["datei"].startswith(TOP_ARCHIV):
            z["ausgeschlossen"] += 1
        elif RAENGE.index(b["rang"]) >= RAENGE.index(rang):
            refactor.append({"nr": 0, "grund": "refactor", "detail": "%s::%s" % (b["datei"], b["name"]),
                             "zeile": b["zeile"], "zahl": b["zahl"], "rang": b["rang"]})
        elif b["rang"] == "D":
            z["refactor_rang_d"] += 1
    refactor.sort(key=lambda e: (-e["zahl"], e["detail"]))
    z["refactor"] = len(refactor)

    return {"routine": "deadcode", "stand": stand, "nur_pruefen": nur_pruefen, "zaehlung": z,
            "dead_zusatz": dead_zusatz, "geraeumt": [], "uebersprungen": uebersprungen,
            "melden": melden + refactor, "warnungen": warnungen,
            "eingeschraenkt": [{"quelle": q,
                "grund": teile[0][0] if len(teile) == 1 else "%d Auswertungen ausgelassen" % len(teile),
                "auswirkung": "; ".join(t[1] for t in teile)} for q, teile in verluste.items()]}


def klartext(b):
    z = b["zaehlung"]
    zeilen = ["Toter Code und Refactor-Kandidaten (Stand %s)" % b["stand"],
              "Zaehlung: " + ", ".join("%s %s" % (k, v) for k, v in z.items())]
    for e in b["uebersprungen"]:
        zeilen.append("Uebersprungen: %s (%s, %s)" % (e["detail"], e["grund"], e["fundstelle"]))
    for e in b["melden"]:
        if e["grund"] == "refactor":
            zeilen.append("REFACTOR: %s:%s Rang %s (%s)" % (e["detail"], e["zeile"], e["rang"], e["zahl"]))
        else:
            zeilen.append("%s: %s:%s [%s]" % (e["grund"].upper(), e["detail"], e["zeile"], e["stufe"]))
    zeilen += ["WARNUNG: " + w["text"] for w in b["warnungen"]]
    return "\n".join(zeilen)


def main(argv=None, prozess=prozess_standard):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true", help="genau ein JSON-Objekt auf stdout")
    ap.add_argument("--nur-pruefen", action="store_true", help="wird angenommen; das Skript liest ohnehin nur")
    ap.add_argument("--ohne-liste-b", action="store_true", help="Liste B (Name nur in Tests) nicht melden")
    ap.add_argument("--rang", choices=("E", "D"), default=STANDARD_RANG, help="Schwelle der Refactor-Liste")
    ap.add_argument("--root", help="Wurzelordner des Repos (Standard: das Repo dieses Skripts)")
    args = ap.parse_args(argv)
    root = Path(args.root) if args.root else ROOT
    sys.stdout.reconfigure(errors="replace")
    try:
        bericht = lauf(root, prozess, args.nur_pruefen, not args.ohne_liste_b, args.rang)
    except Abbruch as exc:
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        return 1
    except Exception as exc:     # Lauf-Grenze: unerwartete Ausnahme endet laut mit Exit 1, nie mit falschem Bericht
        print("ABBRUCH: unerwartete Ausnahme %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    print(json.dumps(bericht, ensure_ascii=True) if args.json else klartext(bericht))
    return 0


if __name__ == "__main__":
    sys.exit(main())
