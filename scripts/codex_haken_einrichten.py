#!/usr/bin/env python3
"""SYS-OPENHANDS-01 E7.12a-2, T6109 E5/E9 - KS-Haken in Codex' System-Datei
`%ProgramData%/OpenAI/Codex/hooks.json` einrichten und die Fenstergroesse in
`%ProgramData%/OpenAI/Codex/config.toml` setzen.

WARUM: Codex 0.172 fuehrt Projekt-Haken nur nach Freigabe aus, und die Freigabe haengt am absoluten
Pfad der hooks.json; Ticket-Ordner unter `Bau_System.worktrees/<nr>` sind nie freigegeben. Ein Eintrag
ausserhalb der Projekte deckt alle Ordner ab (seit E5 in der System-Datei); das Einstiegs-Skript
`scripts/hooks/codex_user_einstieg.py` laesst sich ausserhalb des Bau-Systems still durchfallen.
Die Projekt-Datei `.codex/hooks.json` ist leer (Doppellauf vermeiden, Codex-Doku 2026-11-29:
"Matching hooks from multiple files all run").

REGELN DIESES SKRIPTS:
  - Vorgabe Trockenlauf: zeigt die Zieldatei als Diff gegen den Ist-Stand, schreibt nichts.
    `--ohne-diff` (nur Trockenlauf): statt des Diffs nur Dateiname, Positionen und Pfad des
    KS-Einstiegs, keine Zeile aus der Zieldatei (Ausgabe fuer Belege). Je Datei steht "Aenderung
    noetig" oder "Keine Aenderung".
  - `--schreiben`: Sicherungskopie `hooks.json.ks-sicherung-<JJJJMMTT-HHMMSS>` daneben, dann schreiben.
  - `--datei <pfad>`: genau diese Zieldatei (leer oder nur Leerraum: Exit 2, nichts gelesen).
    Ohne `--datei` drei Schritte in einem Lauf: (1) die System-Datei setzen und nachlesen; scheitert
    das (auch: `ProgramData` leer, kein Schreibrecht), Exit 2, keine Benutzer-Datei angefasst und kein
    Schritt 3. (2) aus jeder Datei von `codex_dateien()` nur die KS-Eintraege nehmen; fehlende Dateien
    werden nicht angelegt. (3) die Fenstergroesse in die System-`config.toml` setzen (unten); Fehler in
    Schritt 2 halten ihn nicht auf, Exit = schlechtester Code.
    `codex_dateien()` = `~/.codex` und jeder benutzte Orca-Ordner (mit
    `config.toml` oder `hooks.json`);
    Orca-Orte erscheinen in der Ausgabe nur als Gattung, nie mit Pfad oder Konto-Kennung;
    fuer Orca-Dateien zeigt der Trockenlauf deshalb keinen Diff (wie `--ohne-diff`).
    Ein gesperrter Orca-Ordner wird mit Gattung und Typname gemeldet; die anderen laufen weiter, Exit 2.
  - Baut die KS-Eintraege aus der kanonischen Liste (unten) und entfernt vorhandene KS-Eintraege
    (Marke: der Befehl zeigt auf `scripts/hooks/codex_user_einstieg.py`); alle fremden Eintraege -
    auch leere Gruppen - bleiben unveraendert (idempotent).
  - Setzt die KS-Gruppen je Ereignis VOR die erste Gruppe mit `orca/agent-hooks` bzw.
    `orca\\agent-hooks` im Befehl, sonst ans Ende. Grund (Messung M26b): Orcas Installer entfernt nur
    eigene Eintraege und haengt sie ans Ende; stuenden die KS-Eintraege dahinter, verschob jedes
    Orca-Neuschreiben ihren Gruppen-Index und ihre Freigabe verfiele.
  - Die Freigabe ueber `/hooks` nennt die Schlusszeile fuer andere Ziele als die System-Datei und, wenn
    in Schritt 2 fremde Haken einer Benutzer-Datei ihre Stelle wechseln (die Freigabe haengt daran).
  - Vor dem Schreiben eine Probe-Datei im Zielordner: `tempfile.mkstemp()` wiederholt unter Windows einen
    PermissionError bis `TMP_MAX` und haengt.
  - Fehlt das Recht fuer die System-Datei, nennt die Meldung zwei Aufrufe: als Administrator nur die
    System-Datei (`--datei`), danach in der normalen Konsole ohne `--datei`.
  - Fehlt die Zieldatei (Schritt 1 oder `--datei`), legt `--schreiben` sie an. Unlesbar, kein JSON oder fremde Form: diese Datei
    bleibt unberuehrt, die anderen laufen weiter, Exit 2 (Meldung nur mit Typnamen).
  - Scheitert das Schreiben, nennt die Meldung Sicherung und `.broken_`-Datei; fehlt die Zieldatei
    danach, kommt der alte Inhalt aus der Sicherung zurueck.
  - Steht schon alles richtig: nichts schreiben, keine Sicherung.
  - `--schreiben` nur, wenn der Hauptordner der Werkzeug-Klon ist (`KLON_PAAR`), sonst Exit 2 mit
    dem richtigen Aufruf; der Trockenlauf laeuft ueberall.
  - `--schreiben` bricht mit Exit 2 ab, wenn `KS_SYSTEM_ORT` nicht gesetzt ist: ohne die Variable
    findet der Einstieg den Hauptordner nicht, die Haken taeten dort nichts.
  - `--schreiben` bricht ebenfalls mit Exit 2 ab, wenn `<Hauptordner>/scripts/hooks/codex_user_einstieg.py`
    fehlt: die Eintraege wuerden sonst in jeder Codex-Sitzung mit `python`-Exit 2 enden. Der
    Trockenlauf nennt das als Warnung.

SCHRITT 3 (`config.toml`, T6109 E9): Schluessel und Zahlen sind die `einstellung:`-Zeilen aus
`config/rechner_soll.json` mit `ort` = `SYSTEM_EINSTELLUNGEN` (zwei Ganzzahlen, sonst Exit 2; gar keine
Zeile: nichts vorgegeben, nichts schreiben, Exit 0).
Fehlt die Datei, wird sie angelegt; stimmen beide, nichts tun; ein fehlender Schluessel kommt an den
Anfang (vor jede Tabelle), eine abweichende einfache Zahl-Zeile oberster Ebene wird ersetzt (Kommentar
bleibt), sonst Abbruch. Vor dem Schreiben wird mit `tomllib` gegengelesen (nur die zwei Schluessel
aendern sich). BOM und Zeilenende der Datei bleiben, eine neue Datei ist UTF-8 ohne BOM mit LF.
Unlesbar, kein TOML oder nicht UTF-8: unberuehrt, Exit 2. Nie ein Diff und nie eine Zeile der Datei.
Sicherung, Schreibprobe und Nachlesen wie bei `hooks.json`; Benutzer-`config.toml` werden nie
geschrieben. `--datei` hat keinen Schritt 3.

BEFEHL je KS-Haken: `python "<Hauptordner>/scripts/hooks/codex_user_einstieg.py" <ziel>`.
Hauptordner = Elternordner von `git rev-parse --git-common-dir` am Skript-Ort (Worktree-fest).
`statusMessage` steht nur an den beiden PreToolUse-Haken und zwar wortgleich wie in der bisherigen
`.codex/hooks.json`; alle anderen bleiben meldungslos (keine neue sichtbare Meldung).

Eigene Texte sind ASCII (Windows cp1252, feedback_helper_skript_encoding_konvention); Zeichen aus der
Zieldatei, die die Konsole nicht kennt, werden in der Ausgabe ersetzt.
"""
from __future__ import annotations

import argparse
import codecs
import contextlib
import datetime
import difflib
import io
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

PROJEKT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJEKT))

KS_MARKE = "scripts/hooks/codex_user_einstieg.py"
MARKEN_ADAPTER = "scripts/hooks/absender_marke_adapter.py"
ORCA_MUSTER = ("orca/agent-hooks", "orca\\agent-hooks")
VORGABE_DATEI = "~/.codex/hooks.json"   # Benutzer-Datei von `codex_dateien()`
SYSTEM_DATEI = "%ProgramData%/OpenAI/Codex/hooks.json"   # Vorgabe-Ziel; = `haken:codex.ort` im Soll
SYSTEM_EINSTELLUNGEN = "%ProgramData%/OpenAI/Codex/config.toml"   # = `ort` der Fenster-Zeilen im Soll
SOLL_DATEI = PROJEKT / "config" / "rechner_soll.json"


def atomic_write_text(pfad, text, **kw):
    """`utils.atomic_write_text`, erst beim Schreiben geladen: wer nur `system_datei()` braucht, laedt weder
    `utils` noch dessen PyYAML-Warnung (sie stuende vor der JSON-Ausgabe des Aussen-Zaehlers)."""
    from utils import atomic_write_text as schreibe
    return schreibe(pfad, text, **kw)


def system_datei(env=None, vorlage=SYSTEM_DATEI):
    """`vorlage` mit `%ProgramData%` aus der Umgebung (auf jedem Betriebssystem gleich); None, wenn
    die Variable fehlt oder leer ist."""
    env = os.environ if env is None else env
    basis = env.get("ProgramData", "")
    if not basis.strip():
        return None
    return Path(vorlage.replace("%ProgramData%", basis))


def hauptordner():
    """Elternordner des gemeinsamen Git-Verzeichnisses; None, wenn git nicht antwortet.

    Test-Naht `KS_CODEX_HAUPTORDNER` (wie `KS_TEST_BASH` in den Repo-Tests): die Tests laufen in einem
    Ticket-Worktree, waehrend der Hauptordner den Einstieg erst nach der Landung traegt.
    """
    naht = os.environ.get("KS_CODEX_HAUPTORDNER")
    if naht:
        return Path(naht)
    try:
        p = subprocess.run(["git", "-C", str(PROJEKT), "rev-parse", "--git-common-dir"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    except Exception:
        return None
    wert = p.stdout.strip() if p.returncode == 0 else ""
    if not wert:
        return None
    gitdir = Path(wert)
    if not gitdir.is_absolute():
        gitdir = PROJEKT / gitdir
    return gitdir.resolve().parent


def _pfad_mit_schraegstrichen(pfad):
    return str(pfad).replace("\\", "/")


def ks_gruppen(einstieg_pfad):
    """Kanonische KS-Liste als Ereignis -> Gruppen (Ereignisse/Reihenfolge/Zeitgrenzen exakt wie
    .codex/hooks.json vor E7.12a-2; `statusMessage` nur und wortgleich an den beiden PreToolUse-
    Eintraegen, alle uebrigen bleiben meldungslos)."""

    def haken(ziel, timeout=None, asynchron=False, status=None):
        if ziel == "marke":
            # W11.3.2 (19): gemessen 241,2 ms fuer Einstieg + drei git +
            # Adapter. Direktweg mit eigener Repo-Bedingung statt Grenze heben.
            adapter = Path(einstieg_pfad).with_name("absender_marke_adapter.py")
            befehl = f'python "{_pfad_mit_schraegstrichen(adapter)}" --werkzeug codex --bau-system'
        else:
            befehl = f'python "{einstieg_pfad}" {ziel}'
        d = {"type": "command", "command": befehl}
        if timeout is not None:
            d["timeout"] = timeout
        if asynchron:
            d["async"] = True
        if status is not None:
            d["statusMessage"] = status
        return d

    return {
        "PreToolUse": [
            {"matcher": "^(Bash|apply_patch)$",
             "hooks": [haken("gate", timeout=10, status="KS-Gate: Hauptordner-Schutz pruefen")]},
            {"matcher": "spawn_agent|Agent",
             "hooks": [haken("helferstart", timeout=600,
                             status="Helfer wartet auf Einlass (Last ab 80 %)")]},
            {"matcher": "^(Bash)$", "hooks": [haken("marke", timeout=10)]},
        ],
        "SessionStart": [
            {"matcher": "startup|resume|clear|compact", "hooks": [haken("wieder", timeout=15)]},
            {"matcher": "startup|resume|clear|fork", "hooks": [haken("nachzug-start", timeout=10)]},
        ],
        "UserPromptSubmit": [
            {"hooks": [haken("nachzug"), haken("nachzug-abruf", asynchron=True),
                       haken("disziplin", timeout=5)]},
        ],
        "Stop": [
            {"hooks": [haken("nachzug-stop")]},
            {"hooks": [haken("nachzug-bericht", timeout=10)]},
            {"hooks": [haken("selbstanklage", timeout=10)]},
        ],
    }


def _ist_ks_haken(haken):
    """KS-Haken erkennt man am Befehl (nicht an `statusMessage`: die Meldungen bleiben wortgleich)."""
    if not isinstance(haken, dict):
        return False
    befehl = str(haken.get("command", "")).replace("\\", "/")
    return KS_MARKE in befehl or MARKEN_ADAPTER in befehl


def _gruppen_befehle(gruppe):
    if not isinstance(gruppe, dict):
        return []
    return [h.get("command", "") for h in gruppe.get("hooks", []) if isinstance(h, dict)]


def _ist_orca_gruppe(gruppe):
    for befehl in _gruppen_befehle(gruppe):
        text = str(befehl).lower()
        if any(muster in text for muster in ORCA_MUSTER):
            return True
    return False


def entferne_ks(daten):
    """Loescht nur KS-Haken (Befehl zeigt auf den Einstieg). Eine Gruppe, die nur dadurch leer wird,
    verschwindet; fremde Gruppen - auch leere oder ohne `hooks` - bleiben unveraendert."""
    for ereignis in list(daten["hooks"]):
        behalten = []
        for gruppe in daten["hooks"][ereignis]:
            if not isinstance(gruppe, dict) or not isinstance(gruppe.get("hooks"), list) \
                    or not gruppe["hooks"]:
                behalten.append(gruppe)  # fremd oder leer: unveraendert
                continue
            haken = [h for h in gruppe["hooks"] if not _ist_ks_haken(h)]
            if len(haken) == len(gruppe["hooks"]):
                behalten.append(gruppe)  # kein KS-Haken darin: unveraendert
                continue
            if not haken:
                continue  # nur KS-Haken: Gruppe entfaellt
            neue_gruppe = dict(gruppe)
            neue_gruppe["hooks"] = haken
            behalten.append(neue_gruppe)
        daten["hooks"][ereignis] = behalten


def setze_ks(daten, gruppen):
    """Setzt die KS-Gruppen je Ereignis und liefert die 1-basierten Gruppen-Positionen."""
    positionen = {}
    for ereignis, neue in gruppen.items():
        ziel = daten["hooks"].setdefault(ereignis, [])
        index = len(ziel)
        for i, gruppe in enumerate(ziel):
            if _ist_orca_gruppe(gruppe):
                index = i
                break
        ziel[index:index] = neue
        positionen[ereignis] = list(range(index + 1, index + len(neue) + 1))
    return positionen


def _neuer_text(daten):
    return json.dumps(daten, indent=2, ensure_ascii=False) + "\n"


def _diff(alt, neu, pfad):
    zeilen = difflib.unified_diff(alt.splitlines(keepends=True), neu.splitlines(keepends=True),
                                  fromfile=str(pfad) + " (Ist)", tofile=str(pfad) + " (Neu)")
    return "".join(zeilen)


def _sicherung(pfad):
    stempel = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    ziel = pfad.with_name(pfad.name + ".ks-sicherung-" + stempel)
    nummer = 0
    while ziel.exists():
        nummer += 1
        ziel = pfad.with_name(pfad.name + ".ks-sicherung-" + stempel + "-" + str(nummer))
    return ziel


def _vorhanden(pfad):
    """Wie `exists()`, aber eine Sperre wirft (`exists()` kann sie als "fehlt" verschlucken)."""
    try:
        os.stat(pfad)
    except (FileNotFoundError, NotADirectoryError):
        return False
    return True


def codex_dateien(env=None, gesperrt=None):
    """[(pfad, gattung)] aller zu versorgenden Dateien; `gattung` ist None fuer `~/.codex` (Pflicht),
    sonst der Name in der Meldung. Orca-Ordner zaehlen nur, wenn Codex sie benutzt.

    Ein gesperrter Orca-Ordner wird nur mit Gattung und Typname gemeldet (der Pfad traegt die
    Konto-Kennung) und, falls `gesperrt` eine Liste ist, dort als (gattung, typname) vermerkt."""
    env = os.environ if env is None else env
    dateien = [(Path(VORGABE_DATEI).expanduser(), None)]
    appdata = env.get("APPDATA")
    if not appdata:
        return dateien
    orca = Path(appdata) / "orca"
    kandidaten = [(orca / "codex-runtime-home" / "home", "Orca-Laufordner")]
    konten = orca / "codex-accounts"

    def melde(gattung, fehler):
        sys.stderr.write("Abbruch: Ordner nicht lesbar: %s (%s)\n" % (gattung, type(fehler).__name__))
        if gesperrt is not None:
            gesperrt.append((gattung, type(fehler).__name__))

    try:
        namen = sorted(os.listdir(konten))
    except (FileNotFoundError, NotADirectoryError):
        namen = []
    except OSError as fehler:
        namen = []
        melde("Orca-Profil", fehler)
    kandidaten += [(konten / name / "home", "Orca-Profil") for name in namen]
    for heim, gattung in kandidaten:
        try:
            benutzt = _vorhanden(heim / "config.toml") or _vorhanden(heim / "hooks.json")
        except OSError as fehler:
            melde(gattung, fehler)
            continue
        if benutzt:
            dateien.append((heim / "hooks.json", gattung))
    return dateien


def _werkzeug_klon():
    """ks-bau-Grundkopie dieses Rechners (alt oder umbenannt); None, wenn der Ort nicht bestimmbar ist."""
    try:
        from scripts import wurzeln
        return Path(wurzeln.code_grundkopie(wurzeln.systemorte().fremd_ordner))
    except Exception:  # jede Ursache heisst: Ort unbekannt, --schreiben bricht ab
        return None


def _gleicher_ordner(a, b):
    """Aufgeloeste Pfade, Gross/Klein und Schraegstriche egal."""
    formen = [_pfad_mit_schraegstrichen(Path(p).resolve()).casefold() for p in (a, b)]
    return formen[0] == formen[1]


def _klon_aufruf(klon, datei=None):
    """Der richtige Aufruf; ohne bestimmbaren Klon mit Platzhalter."""
    basis = _pfad_mit_schraegstrichen(klon) if klon else "<Fremd-Ablage>/ks-bau/_haupt"
    ziel = ' --datei "%s"' % _pfad_mit_schraegstrichen(datei) if datei else ""
    return 'python "%s/scripts/%s"%s --schreiben' % (basis, Path(__file__).name, ziel)


def _fremde_stellen(hooks):
    """(Ereignis, Gruppe, Stelle, Haken) aller fremden Haken: daran haengt ihre Freigabe in Codex."""
    return [(ereignis, g, h, haken)
            for ereignis, gruppen in hooks.items()
            for g, gruppe in enumerate(gruppen)
            for h, haken in enumerate(gruppe.get("hooks", []))
            if not _ist_ks_haken(haken)]


def _schreibprobe(ordner):
    """Wirft sofort, wenn in `ordner` nichts angelegt werden darf; entfernt nur die eigene Probe-Datei."""
    ordner.mkdir(parents=True, exist_ok=True)
    probe = ordner / (".ks-schreibprobe-" + uuid.uuid4().hex)
    with open(probe, "xb"):
        pass
    probe.unlink()


def _form_ok(hooks):
    """True, wenn `entferne_ks()` und `setze_ks()` mit der Form umgehen koennen."""
    if not isinstance(hooks, dict):
        return False
    for gruppen in hooks.values():
        if not isinstance(gruppen, list):
            return False
        for gruppe in gruppen:
            if not isinstance(gruppe, dict):
                return False
            haken = gruppe.get("hooks", [])
            if not isinstance(haken, list) or not all(isinstance(h, dict) for h in haken):
                return False
    return True


def _richte_ein(pfad, gattung, einstieg_text, schreiben, ohne_diff=False, setzen=True, system=False,
                gerueckt=None):
    """Eine Zieldatei; Exit-Code 0 oder 2. Bei gesetzter `gattung` nennt keine Zeile den Pfad.

    `setzen=False`: nur die KS-Eintraege herausnehmen; eine fehlende Datei wird nicht angelegt.
    `system=True` (Vorgabe-Ziel): nach dem Schreiben nachlesen und bei fehlendem Recht den Weg nennen.
    `gerueckt` (Liste): bekommt einen Eintrag, wenn fremde Haken ihre Stelle wechseln (oder wuerden)."""
    name = "%s (%s)" % (gattung, pfad.name) if gattung else str(pfad)
    # Nicht `lexists()`: das meldet bei jedem Zugriffsfehler "fehlt".
    try:
        os.lstat(pfad)
        fehlt = False
    except (FileNotFoundError, NotADirectoryError):
        fehlt = True
    except OSError as fehler:
        sys.stderr.write("Abbruch: Datei nicht lesbar: %s (%s)\n" % (name, type(fehler).__name__))
        return 2
    if fehlt and not setzen:
        print("Zieldatei: %s (fehlt)" % name)
        print("Keine Aenderung: die Datei wird nicht angelegt.")
        return 0
    alt, daten = "", {}
    try:
        if not fehlt:
            alt = pfad.read_text(encoding="utf-8")
            daten = json.loads(alt)
    except (OSError, ValueError) as fehler:
        sys.stderr.write("Abbruch: Datei nicht lesbar oder kein JSON: %s (%s)\n"
                         % (name, type(fehler).__name__))
        return 2
    hooks = daten.get("hooks", {}) if isinstance(daten, dict) else None
    if not _form_ok(hooks):
        sys.stderr.write("Abbruch: unerwartete Form in %s (nichts geschrieben)\n" % name)
        return 2

    vorher = None if fehlt else json.loads(alt)
    positionen = {}
    if setzen:
        daten.setdefault("hooks", {})
        entferne_ks(daten)
        positionen = setze_ks(daten, ks_gruppen(einstieg_text))
    elif "hooks" in daten:
        entferne_ks(daten)
    neu = _neuer_text(daten)

    print("Zieldatei: %s%s" % (name, " (fehlt)" if fehlt else ""))
    for ereignis, stellen in positionen.items():
        print("%s: KS-Gruppen an Position %s" % (ereignis, ", ".join(str(s) for s in stellen)))
    # Der Diff zeigt auch fremde Zeilen; in Orca-Dateien koennen sie die Konto-Kennung tragen.
    ohne_diff = ohne_diff or bool(gattung)
    if ohne_diff and setzen:
        print("KS-Einstieg: %s" % einstieg_text)

    if daten == vorher:
        print("Keine Aenderung: die KS-Gruppen stehen bereits so in der Datei." if setzen
              else "Keine Aenderung: keine KS-Eintraege in der Datei.")
    elif not schreiben:
        print("Aenderung noetig: KS-Gruppen werden gesetzt." if setzen
              else "Aenderung noetig: KS-Eintraege werden entfernt.")
        if not ohne_diff:
            print(_diff(alt, neu, name), end="")
    else:
        sicherung, vorher_kaputt = None, set()
        try:
            neu.encode("utf-8")  # einzelnes Surrogat: scheitern, bevor eine Sicherung entsteht
            vorher_kaputt = _kaputt_dateien(pfad)
            _schreibprobe(pfad.parent)   # vor Sicherung und atomic_write_text
            if not fehlt:
                ziel = _sicherung(pfad)
                ziel.write_bytes(pfad.read_bytes())
                sicherung = ziel
            # Das Schreib-Protokoll nennt im Fehlerfall den ganzen Pfad (Konto-Kennung).
            with contextlib.redirect_stdout(io.StringIO()):
                atomic_write_text(pfad, neu, caller_hint="codex haken einrichten")
            if system and pfad.read_text(encoding="utf-8") != neu:
                raise ValueError("Nachlesen weicht vom Soll ab")
        except (OSError, ValueError) as fehler:
            sys.stderr.write("Abbruch: Schreiben fehlgeschlagen: %s (%s)\n"
                             % (name, type(fehler).__name__))
            if system and isinstance(fehler, PermissionError):
                klon = _werkzeug_klon()
                sys.stderr.write("Kein Schreibrecht fuer die System-Datei. Erst in einer Konsole als "
                                 "Administrator nur die System-Datei setzen:\n%s\n"
                                 "Danach in der normalen Konsole fuer die Benutzer-Dateien:\n%s\n"
                                 % (_klon_aufruf(klon, pfad), _klon_aufruf(klon)))
            _nach_fehlschlag(pfad, gattung, sicherung, vorher_kaputt)
            return 2
        if not fehlt:
            print("Sicherung: %s" % (sicherung.name if gattung else sicherung))
        print("Geschrieben: %s" % name)
    if gerueckt is not None and vorher is not None \
            and _fremde_stellen(vorher.get("hooks", {})) != _fremde_stellen(daten.get("hooks", {})):
        gerueckt.append(name)
    return 0


def _kaputt_dateien(pfad):
    """`.broken_*`-Geschwister, die `atomic_write_text()` neben der Zieldatei ablegt."""
    try:
        return set(pfad.parent.glob(pfad.stem + ".broken_*" + pfad.suffix))
    except OSError:
        return set()


def _nach_fehlschlag(pfad, gattung, sicherung, vorher_kaputt):
    """Nennt Sicherung und `.broken_`-Datei (Orca: nur Dateinamen) und legt eine fehlende Zieldatei
    aus der Sicherung zurueck."""
    def zeige(p):
        return p.name if gattung else str(p)

    if sicherung is not None:
        sys.stderr.write("Sicherung: %s\n" % zeige(sicherung))
    for kaputt in sorted(_kaputt_dateien(pfad) - vorher_kaputt):
        sys.stderr.write("Beschaedigte Datei abgelegt als: %s\n" % zeige(kaputt))
    if sicherung is None or os.path.lexists(pfad):
        return
    try:
        pfad.write_bytes(sicherung.read_bytes())
    except OSError as fehler:
        sys.stderr.write("Zieldatei fehlt, Zuruecklegen fehlgeschlagen (%s)\n" % type(fehler).__name__)
        return
    sys.stderr.write("Zieldatei fehlte: alter Inhalt aus der Sicherung zurueckgelegt\n")


def _fenster_soll():
    """{Schluessel: Zahl} aus der Soll-Datei; {} ohne jede Zeile (keine Vorgabe); None, wenn die Datei unlesbar
    ist oder nicht genau zwei Ganzzahl-Zeilen da sind."""
    try:
        daten = json.loads(SOLL_DATEI.read_text(encoding="utf-8"))
        werte = {z["id"].split(":", 1)[1]: z["soll"]
                 for schicht in daten["schichten"].values() for z in schicht.get("einstellungen", [])
                 if z.get("ort") == SYSTEM_EINSTELLUNGEN and z["id"].startswith("einstellung:")}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    if werte and (len(werte) != 2 or not all(type(w) is int for w in werte.values())):
        return None
    return werte


def _setze_werte(text, daten, werte):
    """Neuer Datei-Text (ohne BOM) mit den Werten; None, wenn das nicht sicher geht. `daten` ist `text`
    als TOML gelesen."""
    import tomllib
    zeilen = text.split("\n")
    ende = next((i for i, z in enumerate(zeilen) if z.lstrip().startswith("[")), len(zeilen))
    cr = "\r" if "\r\n" in text else ""
    davor = []
    for schluessel, zahl in werte.items():
        if schluessel not in daten:
            davor.append("%s = %d%s\n" % (schluessel, zahl, cr))
            continue
        if type(daten[schluessel]) is int and daten[schluessel] == zahl:
            continue
        muster = re.compile(r"([ \t]*%s[ \t]*=[ \t]*)[+-]?[0-9][0-9_]*([ \t]*(?:#[^\r]*)?\r?)"
                            % re.escape(schluessel))
        treffer = [(i, m) for i in range(ende) for m in [muster.fullmatch(zeilen[i])] if m]
        if len(treffer) != 1:
            return None
        i, m = treffer[0]
        zeilen[i] = m.group(1) + str(zahl) + m.group(2)
    neu = "".join(davor) + "\n".join(zeilen)
    try:
        gegen = tomllib.loads(neu)
    except (ValueError, RuntimeError):
        return None
    # Nur die zwei Schluessel duerfen sich aendern (etwa nicht eine gleich aussehende Zeile in einem Text).
    return neu if gegen == {**daten, **werte} else None


def _fenster_einrichten(schreiben):
    """Schritt 3: die Fenstergroesse in der System-`config.toml`; Exit 0 oder 2. Gibt nie Datei-Inhalt aus."""
    pfad = system_datei(vorlage=SYSTEM_EINSTELLUNGEN)
    werte = _fenster_soll()
    if werte is None:
        sys.stderr.write("Abbruch: die zwei Soll-Zeilen fuer %s fehlen oder sind keine Ganzzahlen "
                         "(nichts geschrieben)\n" % SYSTEM_EINSTELLUNGEN)
        return 2
    if not werte:
        print("Keine Aenderung: keine Fensterwerte vorgegeben.")
        return 0
    soll_zeilen = "".join("%s = %d\n" % paar for paar in werte.items())
    try:
        os.lstat(pfad)
        fehlt = False
    except (FileNotFoundError, NotADirectoryError):
        fehlt = True
    except OSError as fehler:
        sys.stderr.write("Abbruch: Datei nicht lesbar: %s (%s)\n" % (pfad, type(fehler).__name__))
        return 2
    try:
        import tomllib
        roh = b"" if fehlt else pfad.read_bytes()
        text = roh.decode("utf-8-sig")
        daten = tomllib.loads(text)
    except (ImportError, OSError, ValueError, RuntimeError) as fehler:   # nie Parser-Text oder Inhalt
        sys.stderr.write("Abbruch: Datei nicht lesbar oder kein TOML: %s (%s)\n" % (pfad, type(fehler).__name__))
        return 2
    print("Zieldatei: %s%s" % (pfad, " (fehlt)" if fehlt else ""))
    print(soll_zeilen, end="")
    if all(type(daten.get(k)) is int and daten[k] == w for k, w in werte.items()):
        print("Keine Aenderung: beide Werte sind schon richtig.")
        return 0
    neu = _setze_werte(text, daten, werte)
    if neu is None:
        sys.stderr.write("Abbruch: ein Wert steht nicht als einfache Zahl-Zeile oberster Ebene da (nichts "
                         "geschrieben): %s\nVon Hand auf diese Zeilen bringen:\n%s" % (pfad, soll_zeilen))
        return 2
    if not schreiben:
        print("Aenderung noetig: die zwei Werte werden gesetzt.")
        return 0
    if roh.startswith(codecs.BOM_UTF8):
        neu = "\ufeff" + neu
    sicherung, vorher_kaputt = None, set()
    try:
        vorher_kaputt = _kaputt_dateien(pfad)
        _schreibprobe(pfad.parent)
        if not fehlt:
            ziel = _sicherung(pfad)
            ziel.write_bytes(roh)
            sicherung = ziel
        with contextlib.redirect_stdout(io.StringIO()):
            atomic_write_text(pfad, neu, caller_hint="codex haken einrichten")
        if pfad.read_bytes() != neu.encode("utf-8"):
            raise ValueError("Nachlesen weicht vom Soll ab")
    except (OSError, ValueError) as fehler:
        sys.stderr.write("Abbruch: Schreiben fehlgeschlagen: %s (%s)\n" % (pfad, type(fehler).__name__))
        if isinstance(fehler, PermissionError):
            sys.stderr.write("Kein Schreibrecht. Als Administrator die Datei auf diese Werte bringen: steht ein "
                             "Schluessel oben (vor der ersten Tabelle) schon da, dort nur die Zahl ersetzen "
                             "(nicht doppelt eintragen); nur fehlende Zeilen oben vor der ersten Tabelle "
                             "ergaenzen:\n%s" % soll_zeilen)
        _nach_fehlschlag(pfad, None, sicherung, vorher_kaputt)
        return 2
    if sicherung is not None:
        print("Sicherung: %s" % sicherung)
    print("Geschrieben: %s" % pfad)
    return 0


def _system_und_benutzer(einstieg_text, schreiben, ohne_diff, gerueckt):
    """Vorgabe ohne `--datei`: erst die System-Datei setzen, dann die KS-Eintraege aus den
    Benutzer-Dateien nehmen, dann die Fenstergroesse. Scheitert Schritt 1, bleibt alles Weitere aus."""
    ziel = system_datei()
    if ziel is None:
        sys.stderr.write("Abbruch: System-Ort nicht bestimmbar, die Variable ProgramData ist leer "
                         "(nichts geschrieben)\n")
        return 2
    print("Schritt 1: KS-Haken in die System-Datei setzen")
    code = _richte_ein(ziel, None, einstieg_text, schreiben, ohne_diff, system=True)
    if code:
        sys.stderr.write("Abbruch: Benutzer-Dateien nicht angefasst.\n")
        return code
    print("Schritt 2: KS-Eintraege aus den Benutzer-Dateien nehmen")
    gesperrt = []
    codes = [_richte_ein(pfad, gattung, einstieg_text, schreiben, ohne_diff, setzen=False, gerueckt=gerueckt)
             for pfad, gattung in codex_dateien(gesperrt=gesperrt)]
    print("Schritt 3: Codex-Fenstergroesse in die System-config.toml setzen")
    codes.append(_fenster_einrichten(schreiben))
    return max(codes + ([2] if gesperrt else []))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="KS-Codex-Haken und Fenstergroesse in die System-Dateien einrichten (Vorgabe: Trockenlauf).")
    parser.add_argument("--schreiben", action="store_true",
                        help="wirklich schreiben (vorher Sicherungskopie daneben)")
    parser.add_argument("--datei", default=None,
                        help="nur in diese hooks.json setzen, ohne Fenstergroesse (Vorgabe: System-Datei unter "
                             "ProgramData, danach KS-Eintraege aus den Benutzer-Dateien nehmen und die "
                             "System-config.toml setzen)")
    parser.add_argument("--ohne-diff", action="store_true",
                        help="nur Trockenlauf: keine Zeile der Zieldateien ausgeben")
    args = parser.parse_args(argv)
    if args.schreiben and args.ohne_diff:
        parser.error("--ohne-diff gilt nur fuer den Trockenlauf")
    if args.datei is not None and not args.datei.strip():
        sys.stderr.write("Abbruch: --datei ist leer (nichts gelesen, nichts geschrieben)\n")
        return 2
    # Zeichen ausserhalb der Konsolen-Kodierung (Diff, Pfade) ersetzen statt abbrechen.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    ordner = hauptordner()
    if ordner is None:
        sys.stderr.write("Abbruch: Hauptordner nicht bestimmbar (git rev-parse --git-common-dir)\n")
        return 2
    if args.schreiben:
        if not os.environ.get("KS_SYSTEM_ORT", "").strip():
            sys.stderr.write("Abbruch: KS_SYSTEM_ORT ist nicht gesetzt (nichts geschrieben)\n"
                             "Ohne diese Variable finden die Haken den Hauptordner nicht.\n")
            return 2
        klon = _werkzeug_klon()
        if klon is None or not _gleicher_ordner(ordner, klon):
            grund = ("Ort des Werkzeug-Klons nicht bestimmbar" if klon is None
                     else "%s ist nicht der Werkzeug-Klon" % ordner)
            sys.stderr.write("Abbruch: %s (nichts geschrieben)\nRichtiger Aufruf: %s\n"
                             % (grund, _klon_aufruf(klon)))
            return 2
    einstieg = ordner / "scripts" / "hooks" / "codex_user_einstieg.py"
    einstieg_text = _pfad_mit_schraegstrichen(einstieg)
    if not einstieg.is_file():
        if args.schreiben:
            sys.stderr.write("Abbruch: Einstiegs-Skript fehlt: %s (nichts geschrieben)\n"
                             "Ohne diese Datei wuerde `python` in jeder Codex-Sitzung mit Exit 2 enden.\n"
                             % einstieg)
            return 2
        print("WARNUNG: Einstiegs-Skript fehlt: %s - --schreiben wuerde abbrechen." % einstieg)

    gerueckt = []
    if args.datei is None:
        system_ziel = True
        code = _system_und_benutzer(einstieg_text, args.schreiben, args.ohne_diff, gerueckt)
    else:
        pfad = Path(args.datei).expanduser()
        system = system_datei()
        system_ziel = system is not None and _gleicher_ordner(pfad, system)
        code = _richte_ein(pfad, None, einstieg_text, args.schreiben, args.ohne_diff)
    if not args.schreiben:
        print("Trockenlauf: nichts geschrieben. Mit --schreiben anwenden.")
    if not system_ziel:   # nur Benutzer-Dateien brauchen die Freigabe in Codex
        print("Hans gibt diese Haken in Codex einmal ueber /hooks frei (Hash an den Eintrag gebunden).")
    if gerueckt:
        print("Fremde Haken in Benutzer-Dateien sind gerueckt: ihre Freigabe in Codex ueber /hooks ansehen, "
              "sie haengt an der Stelle." if args.schreiben else
              "Fremde Haken in Benutzer-Dateien wuerden ruecken: dann waere ihre Freigabe in Codex ueber "
              "/hooks anzusehen, sie haengt an der Stelle.")
    return code


if __name__ == "__main__":
    sys.exit(main())
