"""E16: beide Cockpit-Aufgaben transaktional aus dieser ks-bau-Kopie starten.

Nur Hans ruft den schreibenden Modus auf. --pruefen liest ausschliesslich.
"""
import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime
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


def _run(args):
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       stdin=subprocess.DEVNULL, check=True, **verborgen_kwargs())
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
    return (None if d["start"] <= nach or d["laeuft"]
            or (d["exit"] & 0xFFFFFFFF) in (267009, 267011, 0x800710E0) else d["exit"])


def _norm(text):
    return str(text).replace("\\", "/").lower().rstrip("/")


def _xml_kern(text, *, ort_ignorieren=False):
    """Semantischer Ruecklesevergleich; Enabled wird separat per /change gesetzt."""
    if '\ufffd' in text:
        raise ValueError("Aufgaben-XML enthaelt U+FFFD: verlustbehaftete Lesung")
    root = ET.fromstring(text)  # noqa: S314 - XML des eigenen Aufgabenplaners bzw. seiner eigenen Sicherung

    def kern(e):
        return (e.tag, sorted(e.attrib.items()),
                None if (ort_ignorieren and e.tag in
                         {f"{{{NS['t']}}}Arguments", f"{{{NS['t']}}}WorkingDirectory"})
                else (e.text or "").strip(),
                tuple(kern(k) for k in e
                      if not (e.tag == f"{{{NS['t']}}}Settings"
                              and k.tag == f"{{{NS['t']}}}Enabled")))
    return kern(root)


def _aus_kopie(text, kopie):
    root = ET.fromstring(text)  # noqa: S314 - XML des eigenen Aufgabenplaners
    args = root.findtext("t:Actions/t:Exec/t:Arguments", namespaces=NS)
    cwd = root.findtext("t:Actions/t:Exec/t:WorkingDirectory", namespaces=NS)
    return (args is not None and cwd is not None and _norm(cwd) == _norm(kopie)
            and _norm(kopie / "scripts/cockpit_takt_start.py") in _norm(args))


def _quell_orte(haupt, kopie):
    """Alte und neue Orte von Hauptordner und Werkzeug-Kopie, ohne das Ziel `kopie`."""
    orte = wurzeln.grundkopien()
    return [o for o in dict.fromkeys((str(haupt), *orte.haupt_orte, *orte.kopie_orte)) if _norm(o) != _norm(kopie)]


def _fehlt_fuer_rueckweg(text):
    """Skript und Arbeitsordner einer gesicherten Aufgabe, die es nicht (mehr) gibt."""
    root = ET.fromstring(text)  # noqa: S314 - XML der eigenen Sicherung
    argumente = root.findtext("t:Actions/t:Exec/t:Arguments", default="", namespaces=NS)
    ordner = os.path.expandvars(root.findtext("t:Actions/t:Exec/t:WorkingDirectory", default="", namespaces=NS))

    def pfad(roh):
        return Path(os.path.expandvars(roh.strip('"')).replace("\\", "/"))

    skripte = [pfad(t) for t in shlex.split(argumente, posix=False) if t.strip('"').lower().endswith(".py")]
    fehlt = [f"Skript {s}" for s in skripte[:1] if not (pfad(ordner) / s).is_file()]
    if not skripte:
        fehlt.append(f"ein Skript in den Argumenten: {argumente}")
    if not ordner or not pfad(ordner).is_dir():
        fehlt.append(f"Arbeitsordner {ordner}")
    return fehlt


def _schreiben(pfad, text):
    # Plan C: Aufgaben-Dateien ausschliesslich UTF-16 mit BOM, atomar.
    _xml_kern(text)
    atomic_write_text(pfad, text, encoding="utf-16", caller_hint="cockpit-umstellen")
    if pfad.read_text(encoding="utf-16") != text:
        raise ValueError(f"Sicherung/Ruecklesung verschieden: {pfad}")


def _lesen(name):
    if name not in NAMEN:
        raise ValueError(f"Unbekannte Aufgabe: {name}")
    text = _powershell(f"Export-ScheduledTask -TaskName '{name}'")
    _xml_kern(text)
    return text


def _anlegen(name, pfad, text):
    schtasks(["/create", "/tn", name, "/xml", str(pfad), "/f"])
    if _xml_kern(_lesen(name)) != _xml_kern(text):
        raise ValueError(f"Ruecklesung verschieden: {name}")


def _prozess_argumente(p):
    """Nur Python mit einem der drei Skripte als Skript-Argument, nicht als Text."""
    if not re.fullmatch(r"pythonw?(?:\d+(?:\.\d+)*)?(?:\.exe)?", p["name"], re.I):
        return []
    try:
        teile = [t.strip('"') for t in shlex.split(p["befehlszeile"], posix=False)]
    except ValueError:
        # Fremde Befehlszeilen sind keine zugesicherte Python-Syntax.
        return []
    i = 1  # Programm, dann Python-Optionen, dann genau das Skript.
    while i < len(teile) and teile[i].startswith('-'):
        if teile[i] in ('-c', '-m'):
            return []
        i += 2 if teile[i] in ('-W', '-X') else 1
    if i >= len(teile) or _norm(teile[i]).rsplit('/', 1)[-1] not in SKRIPTE:
        return []
    return teile[i:]


def _ruhig():
    while True:
        laufend = [p for p in prozessliste() if _prozess_argumente(p)]
        if not laufend:
            return
        for p in laufend:
            skript = _norm(_prozess_argumente(p)[0]).rsplit('/', 1)[-1]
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
    if 'KS_COCKPIT_ORDNER' in os.environ:
        raise ValueError('KS_COCKPIT_ORDNER entfernen: sonst wird der Probe-Ordner mit sich selbst verglichen')
    ort = os.environ.get("KS_SYSTEM_ORT")
    if not ort or not Path(ort).is_dir():
        raise ValueError("KS_SYSTEM_ORT fehlt oder ist kein Ordner")
    haupt = Path(wurzeln.grundkopien().hauptordner)
    from cockpit_quellen import papier_ort
    papier = papier_ort()
    for p in (haupt, papier / "docs/vorhaben", papier / "docs/worker"):
        if not p.is_dir():
            raise ValueError(f"Papier-/System-Ort fehlt: {p}")
    if git(["rev-parse", "--abbrev-ref", "HEAD"], kopie).strip() != "main":
        raise ValueError("Kopie steht nicht auf main")
    if git(["--no-optional-locks", "status", "--porcelain"], kopie).strip():
        raise ValueError("Kopie ist nicht sauber")
    if git(["rev-parse", "HEAD"], kopie).strip() != git(["rev-parse", "origin/main"], kopie).strip():
        raise ValueError("Kopie ist nicht gleich origin/main")
    return haupt


def _quellenstand():
    from cockpit_erzeuger import QUELLEN, ausgabeort
    ordner = ausgabeort() / 'assets/daten'
    # Nur der Takt: tafel hat einen eigenen Lauf, index ist keine Quelle.
    pfade = sorted(p for p in ordner.glob('*.json') if p.stem in QUELLEN)
    return {p.stem: json.loads(p.read_text(encoding='utf-8'))['zustand'] for p in pfade}


def _quellen_vergleichen(vorher):
    nachher = _quellenstand()
    verloren = [n for n, z in vorher.items() if z == 'ok' and nachher.get(n) != 'ok']
    if not verloren:
        print(f"Quellen ok: {sum(z == 'ok' for z in nachher.values())}", flush=True)
    return verloren


def _start_abgelehnt(ergebnis):
    """Nur ERROR_REQUEST_REFUSED: der planmaessige Lauf gewinnt /run."""
    texte = [str(ergebnis)]
    if isinstance(ergebnis, subprocess.CalledProcessError):
        texte.extend(str(t) for t in (ergebnis.returncode, ergebnis.stdout, ergebnis.stderr) if t is not None)
    return bool(re.search(r'(?<![\w-])(?:0x800710e0|2147946720|-2147020576)(?!\w)',
                          '\n'.join(texte), re.I))


def _tafelstand():
    from cockpit_erzeuger import ausgabeort
    pfad = ausgabeort() / 'assets/daten/tafel.json'
    try:
        daten = json.loads(pfad.read_text(encoding='utf-8'))
        if not isinstance(daten, dict):
            raise TypeError('Huelle ist kein Objekt')
        return daten
    except (OSError, ValueError, TypeError) as exc:
        return {'zustand': 'nicht lesbar', 'versuch_um': None, 'fehler': str(exc)}


def _starten(kopie, quellen, tafel_ok):
    ausstehend = list(NAMEN)
    takt_aussetzer = False
    while ausstehend:
        name = ausstehend.pop(0)
        tafel_vor = _tafelstand() if name == NAMEN[1] else None
        vorher = aufgabe_startzeit(name)
        aussetzer = False
        # Aktivieren kann bereits einen planmaessigen Lauf ausloesen. Erst dessen
        # Ende abwarten; ein NEUER Lauf nach vorher gilt auch ohne eigenes /run.
        info = _aufgabe_info(name)
        letzte_meldung = None
        while info['laeuft']:
            jetzt = uhr()
            if letzte_meldung is None or jetzt - letzte_meldung >= MELDEABSTAND:
                print(f'{name}: Warten: Aufgabe laeuft bereits', flush=True)
                letzte_meldung = jetzt
            warten(SUCHABSTAND)
            info = _aufgabe_info(name)
        if info['start'] <= vorher:
            try:
                ergebnis = schtasks(["/run", "/tn", name])
            except (abgleich.AbgleichFehler, subprocess.CalledProcessError) as exc:
                info = _aufgabe_info(name)
                if info['laeuft'] or info['start'] > vorher:
                    print(f'{name}: /run fehlgeschlagen: {exc}; '
                          'laufende oder neu gestartete Aufgabe abwarten', flush=True)
                elif not _start_abgelehnt(exc):
                    raise
                ergebnis = exc
            if _start_abgelehnt(ergebnis):
                print(f'{name}: /run abgelehnt (0x800710E0); planmaessigen Lauf abwarten', flush=True)
        gesehen = False
        letzte_meldung = None  # Auch einen noch ausstehenden Start sofort zeigen.
        while True:
            # --tafel trennt die beiden ansonsten gleichnamigen Takt-Prozesse.
            for p in prozessliste():
                zeile = p["befehlszeile"]
                argumente = _prozess_argumente(p)
                if (not argumente or _norm(argumente[0]).rsplit('/', 1)[-1] != 'cockpit_takt_start.py'
                        or ('--tafel' in argumente[1:]) != name.endswith("tafel")):
                    continue
                if _norm(kopie / "scripts/cockpit_takt_start.py") != _norm(argumente[0]):
                    raise ValueError(f"{name}: Prozess-Pfad der Kopie nicht belegt: {zeile}")
                if not gesehen:
                    print(f"{name}: Prozess {zeile}", flush=True)
                gesehen = True
            code = aufgabe_ergebnis(name, vorher)
            if code is not None:
                if code != 0 and not name.endswith('tafel'):
                    raise ValueError(f"{name}: exit={code}")
                if not gesehen:
                    if not _aus_kopie(_lesen(name), kopie):
                        raise ValueError(f"{name}: Aufgaben-Definition zeigt nicht auf {kopie}")
                    print(f"{name}: Kein Prozess gesehen; Aufgaben-Definition aus {kopie}, "
                          f"neue Startzeit und exit={code} belegt", flush=True)
                if name == NAMEN[1]:
                    tafel = _tafelstand()
                    versuch = tafel.get('versuch_um')
                    frisch = bool(versuch) and versuch != tafel_vor.get('versuch_um')
                    gelungen = frisch and (not tafel_ok or (code == 0 and tafel.get('zustand') == 'ok'))
                    detail = (f"exit={code}, zustand={tafel.get('zustand', 'fehlt')}, "
                              f"{'frisch' if frisch else 'nicht frisch'}, "
                              f"Fehlertext: {tafel.get('fehler')}")
                    print(f'{name}: {detail}', flush=True)
                    if not gelungen:
                        if aussetzer:
                            raise ValueError(f'{name}: zweiter Lauf misslungen: {detail}')
                        print(f'{name}: Aussetzer; naechsten planmaessigen Lauf abwarten, '
                              'ohne weiteres /run.', flush=True)
                        aussetzer = True
                        # Gemeinsam vor dem naechsten Lauf lesen, kein erneutes /run.
                        tafel_vor = _tafelstand()
                        vorher = aufgabe_startzeit(name)
                        gesehen = False
                        letzte_meldung = None
                        continue
                break
            jetzt = uhr()
            if letzte_meldung is None or jetzt - letzte_meldung >= MELDEABSTAND:
                stand = ("noch nicht neu gestartet" if aufgabe_startzeit(name) <= vorher
                         else "neuer Lauf noch nicht beendet")
                print(f"{name}: Warten: {stand}; Prozess-Pfad "
                      f"{'gesehen' if gesehen else 'noch nicht gesehen'}", flush=True)
                letzte_meldung = jetzt
            warten(SUCHABSTAND)
        print(f"{name}: {kopie}, exit={code}", flush=True)
        if name == NAMEN[0]:
            verloren = _quellen_vergleichen(quellen)
            if verloren:
                if takt_aussetzer:
                    raise ValueError('Quellen nach Umstellung ausgefallen: ' + ', '.join(verloren))
                print('Quellen-Aussetzer: ' + ', '.join(verloren)
                      + '; Takt genau einmal erneut starten.', flush=True)
                takt_aussetzer = True
                ausstehend.insert(0, name)


def _rueckweg(name, basis, sicherung):
    text = abgleich.rueckweg_aufgabe(name, str(basis)).replace(
        f'{basis}\\{abgleich.SICHERUNG_REL}\\{name}.xml', str(sicherung))
    # Windows cmd interpretiert den bisherigen Klammertext als Teil des Befehls.
    befehl, erklaerung = text.rsplit(' /f (', 1)
    return befehl + ' /f\n(' + erklaerung


def _rueckrollen(rollback, vorher, umgeschrieben, basis, sicherungen):
    # Kein Ruhe-Warten: jede Aufgabe bekommt unabhaengig ihre Aktivierung.
    # Ein weiteres echtes Strg+C darf diese Sicherheitsarbeit nicht unterbrechen.
    handler = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        for n in NAMEN:
            fehler = []
            if umgeschrieben:
                try:
                    _anlegen(n, rollback[n], vorher[n])
                except (Exception, KeyboardInterrupt) as exc:
                    fehler.append('Einspielen: ' + (str(exc) or 'Strg+C'))
            try:
                schtasks(['/change', '/tn', n, '/enable'])
            except (Exception, KeyboardInterrupt) as exc:
                fehler.append('Aktivieren: ' + (str(exc) or 'Strg+C'))
            try:
                text = _lesen(n)
                root = ET.fromstring(text)  # noqa: S314 - XML des eigenen Aufgabenplaners nach dem Rueckrollen
                aktiv = root.findtext('t:Settings/t:Enabled', default='true', namespaces=NS) == 'true'
                ort = root.findtext('t:Actions/t:Exec/t:WorkingDirectory', namespaces=NS)
                print(f"{n}: {'aktiv' if aktiv else 'nicht aktiv'}, Ordner: {ort}", flush=True)
                if not aktiv or _xml_kern(text) != _xml_kern(vorher[n]):
                    fehler.append('Zustand weicht vom Stand vor dem Aufruf ab')
            except (Exception, KeyboardInterrupt) as exc:
                fehler.append('Zustand nicht lesbar: ' + (str(exc) or 'Strg+C'))
            if fehler:
                print(f"{n}: Rueckrollen unvollstaendig: {'; '.join(fehler)}", flush=True)
                print(_rueckweg(n, basis, sicherungen[n]), flush=True)
            else:
                print(f'{n}: Stand vor dem Aufruf wiederhergestellt und aktiv.', flush=True)
    finally:
        signal.signal(signal.SIGINT, handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    gruppe = parser.add_mutually_exclusive_group()
    gruppe.add_argument("--pruefen", action="store_true")
    gruppe.add_argument("--zurueck", action="store_true")
    args = parser.parse_args(argv)
    kopie = Path(__file__).resolve().parents[1]
    umgeschrieben = False
    schritt = 0
    try:
        haupt = None if args.zurueck else _vorpruefung(kopie)
        basis = Path(os.environ["LOCALAPPDATA"]) / "ks-bau/cockpit_umstellung"
        ordner = basis / abgleich.SICHERUNG_REL
        sicherungen = {}
        for n in NAMEN:
            kandidaten = list(ordner.glob(f"{n}.*.xml"))
            original = ordner / f"{n}.xml"
            if original.is_file():
                kandidaten.append(original)
            sicherungen[n] = max(kandidaten, key=lambda p: (p.stat().st_mtime_ns, p.name)) if kandidaten else original
        vorher = {n: _lesen(n) for n in NAMEN}
        for text in vorher.values():
            _xml_kern(text)
        rueck = {}
        if args.zurueck:
            rueck = {n: p.read_text(encoding="utf-16") for n, p in sicherungen.items()}
            for text in rueck.values():
                _xml_kern(text)
            # Vor dem Deaktivieren: ein Rueckweg auf verlassene Orte liefe bei jedem Takt ins Leere.
            fehlt = [f"{n}: {was}" for n, text in rueck.items() for was in _fehlt_fuer_rueckweg(text)]
            if fehlt:
                raise ValueError("Rueckweg nicht moeglich, nichts geaendert; es fehlt: " + "; ".join(fehlt))
        else:
            for n, text in vorher.items():
                if _aus_kopie(text, kopie) and not sicherungen[n].is_file():
                    raise ValueError(f"Alte Sicherung fehlt: {sicherungen[n]}")
        if args.pruefen:
            print(f"bereit: {kopie}")
            return 0
        # Vor JEDEM Aktivieren merken: der Aufgabenplaner darf sofort einen
        # eigenen Takt ausloesen, der sonst den gesunden Vorzustand ueberschreibt.
        quellen = None if args.zurueck else _quellenstand()
        if quellen == {}:
            raise ValueError('Keine Quellen-Huellen vor der Umstellung vorhanden')
        tafel_ok = False
        if not args.zurueck:
            tafel = _tafelstand()
            tafel_ok = tafel.get('zustand') == 'ok'
            if not tafel_ok:
                print(f"Tafel vorher nicht ok: zustand={tafel.get('zustand', 'fehlt')}, "
                      f"Fehlertext: {tafel.get('fehler')}", flush=True)
        schritt = 1
        if not args.zurueck:
            for n, text in vorher.items():
                if not _aus_kopie(text, kopie):
                    sicherungen[n].parent.mkdir(parents=True, exist_ok=True)
                    if sicherungen[n].exists() and _xml_kern(sicherungen[n].read_text(encoding='utf-16')) != _xml_kern(text):
                        sicherungen[n] = ordner / f"{n}.{datetime.now():%Y%m%dT%H%M%S%f}.xml"
                    if not sicherungen[n].exists():
                        _schreiben(sicherungen[n], text)
                _xml_kern(sicherungen[n].read_text(encoding="utf-16"))
        if not args.zurueck and all(_aus_kopie(text, kopie) for text in vorher.values()):
            # Erneuter Aufruf: keine Definition/Sicherung erneut schreiben, nur Laufbeleg.
            schritt = 4
            try:
                _aktivieren()
                _starten(kopie, quellen, tafel_ok)
            except (Exception, KeyboardInterrupt):
                _rueckrollen({}, vorher, False, basis, sicherungen)
                raise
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
                _deaktivieren()
                schritt = 3
                for n in NAMEN:
                    if args.zurueck:
                        text = rueck[n]
                    else:
                        # Aktuell deaktivierte Definition: kein aktivierter Zwischentakt.
                        text, _ = abgleich.ort_ersetzen(_lesen(n), _quell_orte(haupt, kopie), str(kopie))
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
                    _starten(kopie, quellen, tafel_ok)
                print("Beide Aufgaben aktiv: " + ", ".join(NAMEN))
                if args.zurueck:
                    for n in NAMEN:
                        print(_rueckweg(n, basis, sicherungen[n]))
                return 0
            except (Exception, KeyboardInterrupt):  # jede Ausnahme muss zurueckrollen
                _rueckrollen(rollback, vorher, umgeschrieben, basis, sicherungen)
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
