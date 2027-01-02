"""Runner-Metadaten melden, niemals die Warteschlange sperren (#3127 E5).

30 s je endlicher Metadaten-Abfrage: E1-Startprobe als Quelle; ein Haenger
wird als nicht messbar gemeldet. Keine Installation, kein Lesen von Profilen.
Nur GITHUB_STEP_SUMMARY wird als Ausgabeziel aus der Umgebung gelesen.
"""

import argparse
import csv
import importlib.metadata
import json
import locale
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Modul-Bindung fuer fenster_pruefung erhalten; Ladefehler gehoeren zum
# Beobachter-Vertrag und werden erst in main() gemeldet, ohne Messung zu starten.
_LADEFEHLER = None
try:
    from scripts.start_hilfe import verborgen_kwargs
    from scripts import wurzeln
except (Exception, SystemExit) as exc:
    _LADEFEHLER = exc


NACHTRAGEN = "im ersten Lauf nachzutragen"
ZEITGRENZE_S = 30
PROGRAMME = {
    "git": ("--version",), "gh": ("--version",),
    "powershell": ("-NoProfile", "-NonInteractive", "-Command", "$PSVersionTable.PSVersion.ToString()"),
    "pwsh": ("-NoProfile", "-NonInteractive", "-Command", "$PSVersionTable.PSVersion.ToString()"),
    "node": ("--version",), "npm": ("--version",),
    "bash": ("--version",), "gitleaks": ("version",), "pi": ("--version",),
}
PFLICHT_PAKETE = ("pytest", "pytest-xdist", "pytest-timeout", "langsmith",
                  "langfuse", "filelock", "tenacity")


def _abfrage(argv, *, encoding="utf-8"):
    """Externe Metadaten-Grenze; Fehlerdetails enthalten keine Fremdausgabe."""
    try:
        lauf = subprocess.run(argv, capture_output=True, text=True, encoding=encoding,
                              errors="strict", stdin=subprocess.DEVNULL,
                              timeout=ZEITGRENZE_S, **verborgen_kwargs())
        if lauf.returncode != 0:
            return None, f"nicht startbar: Exit {lauf.returncode}"
        return lauf.stdout.strip(), "ok"
    except subprocess.TimeoutExpired:
        return None, f"Zeitgrenze {ZEITGRENZE_S} s"
    except UnicodeError:
        return None, "nicht dekodierbar"
    except OSError as exc:
        return None, f"nicht startbar: {type(exc).__name__}"


def _programm(name, args):
    pfad = shutil.which(name)
    if pfad is None:
        return {"pfad": None, "version": None, "zustand": "nicht gefunden"}
    ausgabe, zustand = _abfrage([pfad, *args])
    version = None
    if ausgabe is not None:
        # Nur die Versionsnummer ausgeben, niemals beliebige CLI-Ausgaben.
        treffer = re.search(r"(?<!\w)[vV]?(\d+(?:\.\d+)+(?:[-+][\w.]+)?)", ausgabe)
        if treffer:
            version = treffer.group(1)
        else:
            zustand = "Version nicht messbar"
    return {"pfad": pfad, "version": version, "zustand": zustand}


def _pfad_zustand(pfad):
    try:
        Path(pfad).stat()
        return "vorhanden"
    except FileNotFoundError:
        return "fehlt"
    except PermissionError:
        return "nicht lesbar"
    except OSError as exc:
        return f"nicht messbar: {type(exc).__name__}"


def _probe_pfade():
    """Der System-Ort (KS_SYSTEM_ORT, sonst Lage des Hauptordners) als Probe-Pfad."""
    try:
        ort = wurzeln.systemorte().system_ort
    except RuntimeError as exc:  # WurzelFehler: sichtbar im Bericht, nie ein Ersatzort.
        return {"system_ort": f"nicht messbar: {type(exc).__name__}"}
    return {ort: _pfad_zustand(ort)}


def ist():
    """Feste Werkzeug-Auswahl, Paketnamen/-versionen und OS-Konto, keine Env-Liste."""
    # whoami verwendet unter Windows die OEM-Codepage, auch bei Python -X utf8.
    text, grund = _abfrage(["whoami", "/user", "/fo", "csv", "/nh"],
                           encoding="oem" if sys.platform == "win32" else locale.getencoding())
    if text is None:
        konto = konto_sid = f"nicht messbar: {grund}"
    else:
        konto, konto_sid = next(csv.reader([text], strict=True))
        if not re.fullmatch(r"S-1-\d+(?:-\d+)+", konto_sid):
            raise ValueError("whoami liefert keine SID")
    dienstzahl = "nicht messbar: kein Windows"
    if sys.platform == "win32":
        text, grund = _abfrage([
            "powershell", "-NoProfile", "-NonInteractive", "-Command",
            "@(Get-Service -Name 'actions.runner.*' -ErrorAction SilentlyContinue).Count",
        ])
        dienstzahl = int(text) if text is not None and text.isdecimal() else f"nicht messbar: {grund}"
    programme = {name: _programm(name, args) for name, args in PROGRAMME.items()}
    programme["python"] = {"pfad": sys.executable, "version": sys.version.split()[0], "zustand": "ok"}
    pakete = {}
    for name in PFLICHT_PAKETE:
        try:
            pakete[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            pakete[name] = "nicht gefunden"
    return {"konto": konto, "konto_sid": konto_sid, "dienstzahl": dienstzahl, "programme": programme,
            "pakete": dict(sorted(pakete.items())),
            "schreibsperre": "aktive Probe im Schritt Umgebung pruefen",
            "probe_pfade": _probe_pfade()}


def _vergleichen(soll, stand, prefix=""):
    """Soll ist eine Teilmenge; fehlende Bootstrap-Werte bleiben laut unbekannt."""
    meldungen = []
    if isinstance(soll, dict):
        if not isinstance(stand, dict):
            return [f"{prefix}: Zustand hat falsche Form"]
        for key, wert in soll.items():
            if not prefix and key in {"schreibsperre", "konto"}:
                # Schreibprobe ist ein Verweis; der Anzeigename ist nur Info.
                # Identitaet wird ausschliesslich ueber konto_sid verglichen.
                continue
            feld = f"{prefix}.{key}".lstrip(".")
            if key not in stand:
                meldungen.append(f"{feld}: fehlt im Ist")
            else:
                meldungen.extend(_vergleichen(wert, stand[key], feld))
    elif soll == NACHTRAGEN:
        meldungen.append(f"Soll unvollstaendig: {prefix} ({NACHTRAGEN})")
    elif soll != stand:
        meldungen.append(f"{prefix}: Soll {json.dumps(soll, ensure_ascii=True)}, Ist {json.dumps(stand, ensure_ascii=True)}")
    return meldungen


def _warnung(text):
    # GitHub-Annotationen gegen Zeilen-/Befehlseinschleusung sichern.
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::warning::Runner-Zustand: {text}")


def _ausgeben(text):
    print(text)
    ziel = os.environ.get("GITHUB_STEP_SUMMARY")
    if ziel:
        with Path(ziel).open("a", encoding="utf-8") as datei:
            datei.write(text + "\n")


def abgleich(weg, soll_datei):
    """Ist immer zuerst melden; Bootstrap und Abweichungen sind nur Warnungen."""
    stand = ist()
    _ausgeben("## Runner-Zustand\n```json\n" + json.dumps(stand, ensure_ascii=True, indent=2) + "\n```")
    quelle = Path(soll_datei).read_text(encoding="utf-8")
    bloecke = re.findall(r"^```runner-zustand\s*\n(.*?)^```\s*$", quelle, re.M | re.S)
    if len(bloecke) != 1:
        raise ValueError("Genau ein runner-zustand-Block erforderlich")
    soll = json.loads(bloecke[0])[weg]
    # Das Soll ist die Einstellung der erwarteten Probe-Pfade: was ist() nicht schon
    # gemessen hat (Job-Checkout liegt anderswo), wird hier zusaetzlich gemessen.
    for pfad in soll.get("probe_pfade", {}):
        if pfad not in stand["probe_pfade"]:
            stand["probe_pfade"][pfad] = _pfad_zustand(pfad)
    meldungen = _vergleichen(soll, stand)
    for name, daten in stand["programme"].items():
        if name not in soll["programme"] and daten["pfad"] is not None:
            meldungen.append(f"Zusatz-Programm: {name}")
        if daten["pfad"] is not None and daten["zustand"] != "ok":
            meldungen.append(f"{name}: {daten['zustand']}")
    for meldung in meldungen:
        _warnung(meldung)
    _ausgeben("\n".join("- Warnung Runner-Zustand: " + m for m in meldungen)
              if meldungen else "Runner-Zustand: keine Abweichung im beschriebenen Umfang.")
    return 0


def main(argv=None):
    """Die aeussere Beobachter-Grenze faengt auch eigene Fehler, immer Exit 0."""
    try:
        if _LADEFEHLER is not None:
            raise _LADEFEHLER
        parser = argparse.ArgumentParser(description=__doc__)
        sub = parser.add_subparsers(dest="befehl", required=True)
        sub.add_parser("ist")
        vergleich = sub.add_parser("abgleich")
        vergleich.add_argument("--weg", choices=("lokal", "github"), required=True)
        vergleich.add_argument("--soll", required=True)
        args = parser.parse_args(argv)
        if args.befehl == "ist":
            print(json.dumps(ist(), ensure_ascii=True, indent=2))
        else:
            abgleich(args.weg, args.soll)
    except (Exception, SystemExit) as exc:  # Vertrag: selbst der Beobachter darf nie rot faerben.
        # Keine Exception-Nachricht: koennte Dateiinhalte oder Fremdausgaben enthalten.
        meldung = f"eigener Fehler ({type(exc).__name__}); Abgleich nicht vollstaendig"
        try:
            _warnung(meldung)
            _ausgeben("Warnung Runner-Zustand: " + meldung)
        except Exception:  # Auch eine defekte Summary darf den Beobachter nicht rot faerben.
            try:
                _warnung("Fehlerbericht nicht vollstaendig schreibbar")
            except Exception:
                pass  # Defekter Ausgabekanal; kein zweiter Kanal mit vertraulichen Daten.
    return 0


if __name__ == "__main__":
    sys.exit(main())
