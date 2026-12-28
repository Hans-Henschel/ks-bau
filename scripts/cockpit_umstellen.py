"""E16: beide Cockpit-Aufgaben transaktional aus dieser ks-bau-Kopie starten.

Nur Hans ruft den schreibenden Modus auf. --pruefen liest ausschliesslich.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import ks_ort_abgleich as abgleich
import wurzeln
from start_hilfe import verborgen_kwargs

from utils import atomic_write_text

NAMEN = ("KS_cockpit_takt", "KS_cockpit_tafel")
SKRIPTE = ("cockpit_takt_start.py", "cockpit_erzeuger.py", "cockpit_quellen.py")
NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
schtasks = abgleich._schtasks
warten = time.sleep
uhr = time.monotonic  # Nur Lebenszeichen planen, niemals einen Abbruch.
# Auftrag: kurze Suche, Lebenszeichen alle zehn Sekunden; keine Gesamtdauer.
SUCHABSTAND = 0.5
MELDEABSTAND = 10


def _run(args, **kw):
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       stdin=subprocess.DEVNULL, check=True, **verborgen_kwargs(), **kw)
    return p.stdout


def git(args, ordner):
    return _run(["git", "-C", str(ordner), *args])


def _powershell(code):
    return _run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "$ErrorActionPreference='Stop'; [Console]::OutputEncoding="
                 "[System.Text.UTF8Encoding]::new(); " + code])


def prozessliste():
    # CIM liefert auch Prozesse ausserhalb dieser Kopie. Kein Prozess wird beendet.
    return json.loads(_powershell(
        "$jetzt=Get-Date; $p=@(Get-CimInstance Win32_Process | "
        "Where-Object {$_.CommandLine -match 'cockpit_(takt_start|erzeuger|quellen)\\.py'} | ForEach-Object {"
        "[pscustomobject]@{name=$_.Name;pid=$_.ProcessId;befehlszeile=[string]$_.CommandLine;"
        "sekunden=[int]($jetzt-$_.CreationDate).TotalSeconds}});"
        "ConvertTo-Json -InputObject $p -Compress"))


def _aufgabe_info(name):
    if name not in NAMEN:
        raise ValueError(f"Unbekannte Aufgabe: {name}")
    d = json.loads(_powershell(
        f"$t=Get-ScheduledTask -TaskName '{name}'; "
        "$i=$t | Get-ScheduledTaskInfo; "
        "@{laeuft=($t.State -eq 'Running');exit=[long]$i.LastTaskResult;"
        "start=[long]$i.LastRunTime.Ticks} | ConvertTo-Json -Compress"))
    return d


def aufgabe_startzeit(name):
    return _aufgabe_info(name)["start"]


def aufgabe_ergebnis(name, nach):
    d = _aufgabe_info(name)
    return None if d["start"] <= nach or d["laeuft"] else d["exit"]


def _norm(text):
    return str(text).replace("\\", "/").lower().rstrip("/")


def _xml_kern(text, *, ort_ignorieren=False):
    """Semantischer Ruecklesevergleich; Enabled wird separat per /change gesetzt."""
    root = ET.fromstring(text)

    def kern(e):
        return (e.tag, sorted(e.attrib.items()),
                None if (e.tag.endswith("}Enabled") or (ort_ignorieren and e.tag in
                         {f"{{{NS['t']}}}Arguments", f"{{{NS['t']}}}WorkingDirectory"}))
                else (e.text or "").strip(),
                tuple(kern(k) for k in e))
    return kern(root)


def _aus_kopie(text, kopie):
    root = ET.fromstring(text)
    args = root.findtext("t:Actions/t:Exec/t:Arguments", namespaces=NS)
    cwd = root.findtext("t:Actions/t:Exec/t:WorkingDirectory", namespaces=NS)
    return (args is not None and cwd is not None and _norm(cwd) == _norm(kopie)
            and _norm(kopie / "scripts/cockpit_takt_start.py") in _norm(args))


def _schreiben(pfad, text):
    # Plan C: Aufgaben-Dateien ausschliesslich UTF-16 mit BOM, atomar.
    atomic_write_text(pfad, text, encoding="utf-16", caller_hint="cockpit-umstellen")
    if pfad.read_text(encoding="utf-16") != text:
        raise ValueError(f"Sicherung/Ruecklesung verschieden: {pfad}")
    _xml_kern(text)


def _lesen(name):
    return schtasks(["/query", "/tn", name, "/xml"])


def _anlegen(name, pfad, text):
    schtasks(["/create", "/tn", name, "/xml", str(pfad), "/f"])
    if _xml_kern(_lesen(name)) != _xml_kern(text):
        raise ValueError(f"Ruecklesung verschieden: {name}")


def _ruhig():
    while True:
        laufend = [p for p in prozessliste()
                   if any(s in p["befehlszeile"].lower() for s in SKRIPTE)]
        if not laufend:
            return
        for p in laufend:
            skript = next(s for s in SKRIPTE if s in p["befehlszeile"].lower())
            print(f"Warten: {skript} PID {p['pid']} Laufzeit {p['sekunden']} s", flush=True)
        warten(10)  # Plan C2: Lebenszeichen, keine Zeitgrenze.


def _deaktivieren():
    for name in NAMEN:
        schtasks(["/change", "/tn", name, "/disable"])
    _ruhig()


def _aktivieren():
    for name in NAMEN:
        schtasks(["/change", "/tn", name, "/enable"])


def _vorpruefung(kopie):
    ort = os.environ.get("KS_SYSTEM_ORT")
    if not ort or not Path(ort).is_dir():
        raise ValueError("KS_SYSTEM_ORT fehlt oder ist kein Ordner")
    haupt = Path(wurzeln.systemorte().hauptordner)
    papier = Path(os.environ["KS_PAPIER_ROOT"]) if "KS_PAPIER_ROOT" in os.environ else haupt
    for p in (haupt, papier / "docs/vorhaben", papier / "docs/worker"):
        if not p.is_dir():
            raise ValueError(f"Papier-/System-Ort fehlt: {p}")
    if git(["rev-parse", "--abbrev-ref", "HEAD"], kopie).strip() != "main":
        raise ValueError("Kopie steht nicht auf main")
    if git(["status", "--porcelain"], kopie).strip():
        raise ValueError("Kopie ist nicht sauber")
    if git(["rev-parse", "HEAD"], kopie).strip() != git(["rev-parse", "origin/main"], kopie).strip():
        raise ValueError("Kopie ist nicht gleich origin/main")
    return haupt


def _starten(kopie):
    for name in NAMEN:
        vorher = aufgabe_startzeit(name)
        schtasks(["/run", "/tn", name])
        gesehen = False
        letzte_meldung = None  # Auch einen noch ausstehenden Start sofort zeigen.
        while True:
            # --tafel trennt die beiden ansonsten gleichnamigen Takt-Prozesse.
            for p in prozessliste():
                zeile = p["befehlszeile"]
                if ("cockpit_takt_start.py" not in zeile.lower()
                        or ("--tafel" in zeile.lower()) != name.endswith("tafel")):
                    continue
                if _norm(kopie / "scripts/cockpit_takt_start.py") not in _norm(zeile):
                    raise ValueError(f"{name}: Prozess-Pfad der Kopie nicht belegt: {zeile}")
                if not gesehen:
                    print(f"{name}: Prozess {zeile}", flush=True)
                gesehen = True
            code = aufgabe_ergebnis(name, vorher)
            if code is not None:
                if code != 0:
                    raise ValueError(f"{name}: exit={code}")
                if not gesehen:
                    if not _aus_kopie(_lesen(name), kopie):
                        raise ValueError(f"{name}: Aufgaben-Definition zeigt nicht auf {kopie}")
                    print(f"{name}: Kein Prozess gesehen; Aufgaben-Definition aus {kopie}, "
                          "neue Startzeit und exit=0 belegt", flush=True)
                break
            jetzt = uhr()
            if letzte_meldung is None or jetzt - letzte_meldung >= MELDEABSTAND:
                stand = ("noch nicht neu gestartet" if aufgabe_startzeit(name) <= vorher
                         else "neuer Lauf noch nicht beendet")
                print(f"{name}: Warten: {stand}; Prozess-Pfad "
                      f"{'gesehen' if gesehen else 'noch nicht gesehen'}", flush=True)
                letzte_meldung = jetzt
            warten(SUCHABSTAND)
        print(f"{name}: {kopie}, exit=0", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    gruppe = parser.add_mutually_exclusive_group()
    gruppe.add_argument("--pruefen", action="store_true")
    gruppe.add_argument("--zurueck", action="store_true")
    args = parser.parse_args(argv)
    kopie = Path(__file__).resolve().parents[1]
    geaendert = False
    umgeschrieben = False
    schritt = 0
    try:
        haupt = _vorpruefung(kopie)
        basis = Path(os.environ["LOCALAPPDATA"]) / "ks-bau/cockpit_umstellung"
        sicherungen = {n: basis / abgleich.SICHERUNG_REL / f"{n}.xml" for n in NAMEN}
        registriert = abgleich.registrierte_abfragen()
        vorher = {n: registriert[n] for n in NAMEN}
        for text in vorher.values():
            _xml_kern(text)
        rueck = {}
        if args.zurueck:
            rueck = {n: p.read_text(encoding="utf-16") for n, p in sicherungen.items()}
            for text in rueck.values():
                _xml_kern(text)
        else:
            for n, text in vorher.items():
                if _aus_kopie(text, kopie) and not sicherungen[n].is_file():
                    raise ValueError(f"Alte Sicherung fehlt: {sicherungen[n]}")
        if args.pruefen:
            print(f"bereit: {kopie}")
            return 0
        schritt = 1
        if not args.zurueck:
            for n, text in vorher.items():
                if not _aus_kopie(text, kopie):
                    sicherungen[n].parent.mkdir(parents=True, exist_ok=True)
                    if not sicherungen[n].exists():
                        _schreiben(sicherungen[n], text)
                _xml_kern(sicherungen[n].read_text(encoding="utf-16"))
        if not args.zurueck and all(_aus_kopie(text, kopie) for text in vorher.values()):
            # Erneuter Aufruf: keine Definition/Sicherung erneut schreiben, nur Laufbeleg.
            schritt = 4
            _starten(kopie)
            print("Beide Aufgaben unveraendert aktiv: " + ", ".join(NAMEN))
            return 0
        # Aufruf-Snapshots sind NICHT die dauerhafte Sicherung: zweiter Aufruf und
        # fehlgeschlagener Rueckweg stellen den Stand vor DIESEM Aufruf wieder her.
        with tempfile.TemporaryDirectory(prefix="ks-cockpit-umstellen-") as temp:
            rollback = {n: Path(temp) / f"alt-{n}.xml" for n in NAMEN}
            for n in NAMEN:
                _schreiben(rollback[n], vorher[n])
            try:
                schritt = 2
                geaendert = True
                _deaktivieren()
                schritt = 3
                for n in NAMEN:
                    if args.zurueck:
                        text = rueck[n]
                    else:
                        # Aktuell deaktivierte Definition: kein aktivierter Zwischentakt.
                        text, _ = abgleich.ort_ersetzen(_lesen(n), [str(haupt)], str(kopie))
                        if not _aus_kopie(text, kopie):
                            raise ValueError(f"{n}: alter Ort nicht ersetzbar")
                        # Alle anderen Felder (insbesondere Konto, Programm, Takt) unveraendert.
                        if _xml_kern(vorher[n], ort_ignorieren=True) != _xml_kern(text, ort_ignorieren=True):
                            raise ValueError(f"{n}: Aenderung ausserhalb Argument/Arbeitsordner")
                    ziel = Path(temp) / f"neu-{n}.xml"
                    _schreiben(ziel, text)
                    umgeschrieben = True
                    _anlegen(n, ziel, text)
                schritt = 4
                _aktivieren()
                if not args.zurueck:
                    _starten(kopie)
                print("Beide Aufgaben aktiv: " + ", ".join(NAMEN))
                if args.zurueck:
                    for n in NAMEN:
                        print(abgleich.rueckweg_aufgabe(n, str(basis)))
                return 0
            except (Exception, KeyboardInterrupt):  # jede Ausnahme muss zurueckrollen
                if geaendert:
                    if umgeschrieben:
                        _deaktivieren()
                        for n in NAMEN:
                            _anlegen(n, rollback[n], vorher[n])
                    _aktivieren()
                    print("Stand vor dem Aufruf wiederhergestellt; beide Aufgaben wieder aktiv.", flush=True)
                raise
    except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - CLI meldet jeden Abbruch, kein Ersatz-Erfolg
        grund = "Strg+C" if isinstance(exc, KeyboardInterrupt) else str(exc)
        if isinstance(exc, subprocess.CalledProcessError):
            fehlertext = "\n".join(str(t).strip() for t in (exc.stderr, exc.stdout) if t)
            if fehlertext:
                grund += f": {fehlertext}"
        print(f"Abbruch Schritt {schritt}: {grund}.", file=sys.stderr)
        print(f'Rueckweg: python "{Path(__file__).resolve()}" --zurueck', file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
