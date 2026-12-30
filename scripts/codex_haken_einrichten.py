#!/usr/bin/env python3
"""SYS-OPENHANDS-01 E7.12a-2 - KS-Haken in Codex' Benutzer-Datei `~/.codex/hooks.json` einrichten.

WARUM: Codex 0.172 fuehrt Projekt-Haken nur nach Freigabe aus, und die Freigabe haengt am absoluten
Pfad der hooks.json; Ticket-Ordner unter `Bau_System.worktrees/<nr>` sind nie freigegeben. Ein Eintrag
in der Benutzer-Datei deckt alle Ordner ab; das Einstiegs-Skript
`scripts/hooks/codex_user_einstieg.py` laesst sich ausserhalb des Bau-Systems still durchfallen.
Die Projekt-Datei `.codex/hooks.json` ist leer (Doppellauf vermeiden, Codex-Doku 2026-11-29:
"Matching hooks from multiple files all run").

REGELN DIESES SKRIPTS:
  - Vorgabe Trockenlauf: zeigt die Zieldatei als Diff gegen den Ist-Stand, schreibt nichts.
    `--ohne-diff` (nur Trockenlauf): statt des Diffs nur Dateiname, Positionen und Pfad des
    KS-Einstiegs, keine Zeile aus der Benutzer-Datei (Ausgabe fuer Belege).
  - `--schreiben`: Sicherungskopie `hooks.json.ks-sicherung-<JJJJMMTT-HHMMSS>` daneben, dann schreiben.
  - `--datei <pfad>`: genau diese Zieldatei (leer oder nur Leerraum: Exit 2, nichts gelesen).
    Ohne `--datei` alle Dateien aus `codex_dateien()`:
    `~/.codex` (Pflicht) und jeder benutzte Orca-Ordner (mit `config.toml` oder `hooks.json`);
    Orca-Orte erscheinen in der Ausgabe nur als Gattung, nie mit Pfad oder Konto-Kennung.
    Ein gesperrter Orca-Ordner wird mit Gattung und Typname gemeldet; die anderen laufen weiter, Exit 2.
  - Baut die KS-Eintraege aus der kanonischen Liste (unten) und entfernt vorhandene KS-Eintraege
    (Marke: der Befehl zeigt auf `scripts/hooks/codex_user_einstieg.py`); alle fremden Eintraege -
    auch leere Gruppen - bleiben unveraendert (idempotent).
  - Setzt die KS-Gruppen je Ereignis VOR die erste Gruppe mit `orca/agent-hooks` bzw.
    `orca\\agent-hooks` im Befehl, sonst ans Ende. Grund (Messung M26b): Orcas Installer entfernt nur
    eigene Eintraege und haengt sie ans Ende; stuenden die KS-Eintraege dahinter, verschob jedes
    Orca-Neuschreiben ihren Gruppen-Index und ihre Freigabe verfiele.
  - Fehlt die Zieldatei, legt `--schreiben` sie an. Unlesbar, kein JSON oder fremde Form: diese Datei
    bleibt unberuehrt, die anderen laufen weiter, Exit 2 (Meldung nur mit Typnamen).
  - Scheitert das Schreiben, nennt die Meldung Sicherung und `.broken_`-Datei; fehlt die Zieldatei
    danach, kommt der alte Inhalt aus der Sicherung zurueck.
  - Steht schon alles richtig: nichts schreiben, keine Sicherung.
  - `--schreiben` nur, wenn der Hauptordner der Werkzeug-Klon ist (`KLON_PAAR`), sonst Exit 2 mit
    dem richtigen Aufruf; der Trockenlauf laeuft ueberall. Ohne `KS_SYSTEM_ORT` gilt `<X>` neben
    `<X>.fremd/ks-bau/_haupt` als Hauptordner.
  - `--schreiben` bricht ebenfalls mit Exit 2 ab, wenn `<Hauptordner>/scripts/hooks/codex_user_einstieg.py`
    fehlt: die Eintraege wuerden sonst in jeder Codex-Sitzung mit `python`-Exit 2 enden. Der
    Trockenlauf nennt das als Warnung.

BEFEHL je KS-Haken: `python "<Hauptordner>/scripts/hooks/codex_user_einstieg.py" <ziel>`.
Hauptordner = Elternordner von `git rev-parse --git-common-dir` am Skript-Ort (Worktree-fest).
`statusMessage` steht nur an den beiden PreToolUse-Haken und zwar wortgleich wie in der bisherigen
`.codex/hooks.json`; alle anderen bleiben meldungslos (keine neue sichtbare Meldung).

Eigene Texte sind ASCII (Windows cp1252, feedback_helper_skript_encoding_konvention); Zeichen aus der
Benutzer-Datei, die die Konsole nicht kennt, werden in der Ausgabe ersetzt.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import difflib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

PROJEKT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJEKT))

from utils import atomic_write_text  # noqa: E402

KS_MARKE = "scripts/hooks/codex_user_einstieg.py"
MARKEN_ADAPTER = "scripts/hooks/absender_marke_adapter.py"
ORCA_MUSTER = ("orca/agent-hooks", "orca\\agent-hooks")
VORGABE_DATEI = "~/.codex/hooks.json"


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
            {"hooks": [haken("nachzug"), haken("nachzug-abruf", asynchron=True)]},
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


def _haupt_neben_klon(repo):
    """`<X>`, wenn `repo` unter `<X>.fremd/ks-bau/_haupt` liegt und `<X>` ein Repo ist; sonst None."""
    from scripts.hooks.codex_user_einstieg import KLON_PAAR
    repo = Path(repo).resolve()
    if len(repo.parents) < 2 or tuple(t.casefold() for t in repo.parts[-2:]) != KLON_PAAR:
        return None
    ablage = repo.parents[1]
    if not ablage.name.casefold().endswith(".fremd") or len(ablage.name) == len(".fremd"):
        return None
    haupt = ablage.with_name(ablage.name[:-len(".fremd")])
    return haupt if haupt.is_dir() and (haupt / ".git").exists() else None


def _werkzeug_klon(repo):
    """`<Fremd-Ordner>/ks-bau/_haupt` dieses Rechners; None, wenn der Ort nicht bestimmbar ist.

    `repo` ist der eigene Hauptordner: ohne gesetzten Ort leitet `wurzeln` aus dem Werkzeug-Klon
    selbst falsch ab, dann gilt der Nachbar `<X>` seiner Fremd-Ablage."""
    try:
        from scripts import wurzeln
        from scripts.hooks.codex_user_einstieg import KLON_PAAR
        if not (os.environ.get("KS_SYSTEM_ORT") or os.environ.get("KS_FREMD_ABLAGE")):
            haupt = _haupt_neben_klon(repo)
            if haupt is not None:
                return Path(str(haupt) + ".fremd").joinpath(*KLON_PAAR)
        return Path(wurzeln.systemorte().fremd_ordner).joinpath(*KLON_PAAR)
    except Exception:  # jede Ursache heisst: Ort unbekannt, --schreiben bricht ab
        return None


def _gleicher_ordner(a, b):
    """Aufgeloeste Pfade, Gross/Klein und Schraegstriche egal."""
    formen = [_pfad_mit_schraegstrichen(Path(p).resolve()).casefold() for p in (a, b)]
    return formen[0] == formen[1]


def _klon_aufruf(klon):
    """Der richtige Aufruf; ohne bestimmbaren Klon mit Platzhalter."""
    basis = _pfad_mit_schraegstrichen(klon) if klon else "<Fremd-Ablage>/ks-bau/_haupt"
    return 'python "%s/scripts/%s" --schreiben' % (basis, Path(__file__).name)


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


def _richte_ein(pfad, gattung, einstieg_text, schreiben, ohne_diff=False):
    """Eine Zieldatei; Exit-Code 0 oder 2. Bei gesetzter `gattung` nennt keine Zeile den Pfad."""
    name = "%s (%s)" % (gattung, pfad.name) if gattung else str(pfad)
    fehlt = not os.path.lexists(pfad)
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
    daten.setdefault("hooks", {})
    entferne_ks(daten)
    positionen = setze_ks(daten, ks_gruppen(einstieg_text))
    neu = _neuer_text(daten)

    print("Zieldatei: %s%s" % (name, " (fehlt)" if fehlt else ""))
    for ereignis, stellen in positionen.items():
        print("%s: KS-Gruppen an Position %s" % (ereignis, ", ".join(str(s) for s in stellen)))
    if ohne_diff:
        print("KS-Einstieg: %s" % einstieg_text)

    if daten == vorher:
        print("Keine Aenderung: die KS-Gruppen stehen bereits so in der Datei.")
    elif not schreiben:
        if not ohne_diff:  # der Diff zeigt auch fremde Zeilen der Benutzer-Datei
            print(_diff(alt, neu, name), end="")
    else:
        sicherung, vorher_kaputt = None, set()
        try:
            neu.encode("utf-8")  # einzelnes Surrogat: scheitern, bevor eine Sicherung entsteht
            vorher_kaputt = _kaputt_dateien(pfad)
            if not fehlt:
                ziel = _sicherung(pfad)
                ziel.write_bytes(pfad.read_bytes())
                sicherung = ziel
            # Das Schreib-Protokoll nennt im Fehlerfall den ganzen Pfad (Konto-Kennung).
            with contextlib.redirect_stdout(io.StringIO()):
                atomic_write_text(pfad, neu, caller_hint="codex haken einrichten")
        except (OSError, ValueError) as fehler:
            sys.stderr.write("Abbruch: Schreiben fehlgeschlagen: %s (%s)\n"
                             % (name, type(fehler).__name__))
            _nach_fehlschlag(pfad, gattung, sicherung, vorher_kaputt)
            return 2
        if not fehlt:
            print("Sicherung: %s" % (sicherung.name if gattung else sicherung))
        print("Geschrieben: %s" % name)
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


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="KS-Codex-Haken in die Benutzer-Datei einrichten (Vorgabe: Trockenlauf).")
    parser.add_argument("--schreiben", action="store_true",
                        help="wirklich schreiben (vorher Sicherungskopie daneben)")
    parser.add_argument("--datei", default=None,
                        help="nur diese Zieldatei (Vorgabe: %s und benutzte Orca-Ordner)" % VORGABE_DATEI)
    parser.add_argument("--ohne-diff", action="store_true",
                        help="nur Trockenlauf: keine Zeile der Benutzer-Datei ausgeben")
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
        klon = _werkzeug_klon(ordner)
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

    gesperrt = []
    dateien = ([(Path(args.datei).expanduser(), None)] if args.datei is not None
               else codex_dateien(gesperrt=gesperrt))
    schlechtester = max([_richte_ein(pfad, gattung, einstieg_text, args.schreiben, args.ohne_diff)
                         for pfad, gattung in dateien] + ([2] if gesperrt else []))
    if not args.schreiben:
        print("Trockenlauf: nichts geschrieben. Mit --schreiben anwenden.")
    print("Hans gibt diese Haken in Codex einmal ueber /hooks frei (Hash an den Eintrag gebunden).")
    return schlechtester


if __name__ == "__main__":
    sys.exit(main())
