#!/usr/bin/env python3
"""Worker-Routine orte-raeumen (SYS-ENTRUEMPELN-01 B3/B8).

Aufruf: python scripts/worker_orte_raeumen.py [--ausfuehren] [--json]
Standard ist Trockenlauf; Wirkung nur bei Stellung raeumen und nach Kern-Einbau.
JSON-Vertrag: {routine, ausfuehren, eintraege, geraeumt, uebersprungen, melden, warnungen}.
Die zusammengefuehrten Listeneintraege tragen ort; eintraege enthaelt die Kind-Objekte.
ps1-kindprozess meldet Probelauf als melden; -Ausfuehren nur mit --ausfuehren,
Stellung raeumen und Kern-Einbau.
Mit --ausfuehren laeuft am Ende kommentar_sperre.py (Kommentar-Sperre von ks-bau);
sein Objekt steht unter eintraege["kommentar-sperre"].
Exit 0 = Lauf durchgelaufen, auch mit Vorschlaegen oder einzelnen gesperrten Temp-Dateien.
Exit 1 = Skript kann nicht arbeiten (Liste ungueltig, Kindfehler oder unlesbares
Kind-Ausgabe) oder die Kommentar-Sperre scheitert; FEHLER auf stderr, Ursachen zusaetzlich in warnungen.
Keine eigene Zeitgrenze: das Kind meldet Lebenszeichen und endet mit seinem Ergebnis.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from start_hilfe import verborgen_kwargs
import wurzeln

if __package__:
    from .orca_ticket import Abbruch, kern_raeum_orte_eingebaut, raeum_liste_lesen
else:
    from orca_ticket import Abbruch, kern_raeum_orte_eingebaut, raeum_liste_lesen

MECHANIKEN = frozenset(("orca-worktree-rm", "ps1-kindprozess", "messdaten"))
ROOT = Path(__file__).resolve().parents[1]
LISTEN = ("geraeumt", "uebersprungen", "melden", "warnungen")


def _kind(argv):
    """Prozess-Naht; kein Shell-Aufruf und kein interaktives stdin."""
    try:
        p = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs())
    except OSError as exc:
        return 1, "", str(exc)
    return p.returncode, p.stdout, p.stderr


def _kind_json(stdout):
    teil = json.loads(stdout)
    if not isinstance(teil, dict) or teil.get("routine") != "orte-raeumen":
        raise ValueError("Kind-JSON ist kein orte-raeumen-Objekt")
    for name in LISTEN:
        if not isinstance(teil.get(name), list):
            raise ValueError(f"Kind-JSON: {name} ist keine Liste")
        if name != "warnungen" and any(not isinstance(e, dict) or not {"nr", "grund", "detail"} <= e.keys()
                                       for e in teil[name]):
            raise ValueError(f"Kind-JSON: {name} enthaelt ungueltigen Eintrag")
        if name == "warnungen" and any(not isinstance(e, (dict, str)) for e in teil[name]):
            raise ValueError("Kind-JSON: ungueltige Warnung")
    return teil


def _ps1_argv(ort, ausfuehren):
    """Explizite Temp-Wurzel; ohne PowerShell oder bei Laufwerkskonflikt kein Kind."""
    wurzel = ort["wurzel"]
    if wurzel[:2].upper() != ort["laufwerk"]:
        raise ValueError("Temp-Wurzel passt nicht zum Laufwerk")
    ps = shutil.which("pwsh") or shutil.which("powershell")
    if not ps:
        raise ValueError("Kein PowerShell gefunden (pwsh oder powershell)")
    argv = [ps, "-NoProfile", "-NonInteractive"]
    if Path(ps.replace("\\", "/")).name.lower().startswith("powershell"):
        argv.extend(["-ExecutionPolicy", "Bypass"])
    argv.extend(["-File", str(ROOT / "scripts" / "temp_aufraeumen.ps1"),
                 "-TempRoot", wurzel.replace("/", "\\")])
    kern_wartet = False
    if ausfuehren and ort["stellung"] == "raeumen":
        if kern_raeum_orte_eingebaut():
            argv.append("-Ausfuehren")
        else:
            kern_wartet = True
    return argv, kern_wartet


def _ps1_teil(stdout, kennung, ausfuehren, kern_wartet):
    """Log-Vertrag der geprueften ps1; GB bleibt kulturabhaengiger Text."""
    if "Probe SUMME" not in stdout or (ausfuehren and "Nachpruefung vor dem Loeschen" not in stdout):
        raise ValueError("unlesbare Kind-Ausgabe")
    teil = {"routine": "orte-raeumen", "ausfuehren": ausfuehren,
            **{name: [] for name in LISTEN}}
    for name, einheiten, dateien, gb in re.findall(
            r"Probe (E1[abcd]-[\w-]+): Einheiten=(\d+) Dateien=(\d+) GB=(\S+)", stdout):
        teil["melden"].append({"nr": kennung, "grund": name,
                               "detail": f"Einheiten={einheiten} Dateien={dateien} GB={gb}"})
    if ausfuehren:
        for name, einheiten, dateien, gb, fehler in re.findall(
                r"ECHT (E1[abcd]-[\w-]+): Einheiten=(\d+) Dateien geloescht=(\d+) GB=(\S+) fehlgeschlagen=(\d+)",
                stdout):
            detail = f"Einheiten={einheiten} Dateien geloescht={dateien} GB={gb}"
            teil["geraeumt"].append({"nr": kennung, "grund": name, "detail": detail})
            if int(fehler) > 0:
                teil["warnungen"].append({"nr": kennung, "grund": name,
                                          "detail": f"{detail} fehlgeschlagen={fehler}"})
    if kern_wartet:
        teil["uebersprungen"].append({"nr": kennung, "grund": "kern-wartet",
                                      "detail": "Raeumen wartet auf Kern-Einbau (B1)"})
    return teil


def _kommentar_sperre(gesamt):
    """Kommentar-Sperre von ks-bau pruefen und erneuern (FS-6); False bei jedem Fehlschlag."""
    name = "kommentar-sperre"
    kind_rc, stdout, stderr = _kind([sys.executable, str(ROOT / "scripts" / "kommentar_sperre.py"),
                                     "--ausfuehren", "--json"])
    try:
        teil = json.loads(stdout)
        if not isinstance(teil, dict) or teil.get("routine") != name or not isinstance(teil.get("text"), str):
            raise ValueError("Kind-JSON ist kein kommentar-sperre-Objekt")
    except ValueError as exc:
        teil = None
        text = f"Kind-Exit {kind_rc}: {exc}: {stderr.strip()}"
    else:
        gesamt["eintraege"][name] = teil
        if kind_rc == 0:
            return True
        # stderr bleibt ganz erhalten; der Text des Kindes steht darin schon im Regelfall.
        detail = stderr.strip()
        if teil["text"] not in detail:
            detail = f"{teil['text']}: {detail}"
        text = f"Kind-Exit {kind_rc}: {detail}"
    print(f"FEHLER: {name}: {text}", file=sys.stderr)
    gesamt["warnungen"].append({"ort": name, "text": text})
    return False


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ausfuehren", action="store_true", help="Raeumen nach Kern-Einbau erlauben")
    parser.add_argument("--json", action="store_true", help="Worker-Vertrag als JSON ausgeben")
    args = parser.parse_args(argv)
    gesamt = {"routine": "orte-raeumen", "ausfuehren": args.ausfuehren, "eintraege": {},
              "geraeumt": [], "uebersprungen": [], "melden": [], "warnungen": []}
    rc = 0  # 0/1 · Worker-Vertrag B3 · Befund ist Erfolg, Lauf-Fehler ist Exit 1.
    try:
        # Vor dem ersten Kind: aus der Werkzeug-Kopie ohne brauchbaren Hauptordner wird nichts gestartet.
        wurzeln.loesch_schutz(ROOT)
        orte = raeum_liste_lesen()
    except (Abbruch, wurzeln.WurzelFehler) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        gesamt["warnungen"].append({"text": str(exc)})
        rc = 1
    else:
        for ort in orte:
            kennung = ort["id"]
            stderr = ""
            try:
                if ort["mechanik"] == "ps1-kindprozess":
                    argv_kind, kern_wartet = _ps1_argv(ort, args.ausfuehren)
                elif ort["mechanik"] == "messdaten":
                    argv_kind = [sys.executable, str(ROOT / "scripts" / "messdaten_raeumen.py"), "--json"]
                    if args.ausfuehren and ort["stellung"] == "raeumen":
                        argv_kind.append("--ausfuehren")
                elif ort["mechanik"] == "orca-worktree-rm":
                    argv_kind = [sys.executable, str(ROOT / "scripts" / "orca_ticket.py"), "wegwerf", "--json"]
                    if args.ausfuehren and ort["stellung"] == "raeumen":
                        argv_kind.append("--ausfuehren")
                else:
                    raise ValueError(f"Unbekannte Mechanik: {ort['mechanik']}")
                kind_rc, stdout, stderr = _kind(argv_kind)
                if kind_rc != 0 and ort["mechanik"] != "messdaten":
                    raise ValueError(f"Kind-Exit {kind_rc}")
                if ort["mechanik"] == "ps1-kindprozess":
                    teil = _ps1_teil(stdout, kennung, "-Ausfuehren" in argv_kind, kern_wartet)
                else:
                    teil = _kind_json(stdout)
                    if kind_rc != 0:
                        rc = 1
                        print(f"FEHLER: {kennung}: Kind-Exit {kind_rc}: {teil['warnungen']}", file=sys.stderr)
                        if not teil["warnungen"]:
                            teil["warnungen"].append(f"Kind-Exit {kind_rc}: {stderr.strip()}")
            except (ValueError, TypeError) as exc:
                # Gesamtes stderr statt eines stillen Zeilenlimits: letzte Zeilen bleiben enthalten.
                text = f"{exc}: {stderr.strip()}"
                print(f"FEHLER: {kennung}: {text}", file=sys.stderr)
                warnung = {"ort": kennung, "text": text}
                gesamt["warnungen"].append(warnung)
                gesamt["eintraege"][kennung] = {"warnungen": [warnung]}
                rc = 1
                continue
            gesamt["eintraege"][kennung] = teil
            for name in LISTEN:
                for e in teil[name]:
                    eintrag = {"text": e} if isinstance(e, str) else dict(e)
                    eintrag["ort"] = kennung
                    gesamt[name].append(eintrag)
        # Am Ende, auch nach einem gescheiterten Raeum-Ort; der Trockenlauf ruft nicht.
        if args.ausfuehren and not _kommentar_sperre(gesamt):
            rc = 1
    if args.json:
        print(json.dumps(gesamt, ensure_ascii=True))
    else:
        print("Orte-Raeumen: " + ("Ausfuehren" if args.ausfuehren else "Trockenlauf"))
        for name in LISTEN:
            for e in gesamt[name]:
                print(f"{name}: {e}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
