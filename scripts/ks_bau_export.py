#!/usr/bin/env python3
"""W-KSBAU-3.2: Probe-Export aus der Positiv-Liste, ohne Quell-Historie.

Betroffene Stellen und Abhaengigkeiten: ks_bau_sortierung (Leser), Git,
start_hilfe, gitleaks (Prozessgrenzen), neue Export-Tests und Skript-Katalog.
Schreiber nur Ziel/.git und optional Quell-_runtime; Hooks/Settings/Regeln: leer.
notwendigkeit: muss (Etappe 3.2); keine Bereinigung der Produkt-Treffer.
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time
import unicodedata

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import ablage_zustand
from scripts import ks_bau_sortierung as sortierung  # noqa: E402
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402

# 150 Pfade: erfolgreicher Vergleich 3.1a (docs/belege/3545_vergleich_3_1a/README.md).
# Konsequenz: getrennte Archive, jedes einzeln entpackt, niemals Tar-Stroeme verketten.
STUECKGROESSE = 150
# 24000 UTF-16-Zeichen: Windows CreateProcess-Grenze 32767 (Microsoft), Reserve
# fuer exe/revision/Quellpfad und Quoting; kleinere Stuecke bei langen Dateinamen.
KOMMANDO_ZEICHEN = 24000
BENUTZERPFAD = re.compile(
    r"(?i)(?:[a-z]:[\\/]+Users[\\/]+|/[a-z]/Users/|/home/)"
    r"(?P<name><[^>\r\n]+>|\{[^}\r\n]+\}|[^\\/\s\"'`|<>:;,)\]}]+)"
)
PLATZHALTER = {"name", "username", "user", "benutzer", "benutzername", "nutzer", "nutzername"}


def _lauf(argv, cwd, *, env=None):
    p = subprocess.run([str(x) for x in argv], cwd=cwd, stdin=subprocess.DEVNULL,
                       capture_output=True, env=env, **verborgen_kwargs())
    return p


def _git(args, cwd, *, env=None):
    p = _lauf(["git", *args], cwd, env=env)
    if p.returncode:
        # Keine Inhalte aus Fremdprogrammen/Quell-Dateien ins Terminal kopieren.
        raise ValueError(f"git {args[0]} fehlgeschlagen (Exit {p.returncode})")
    return p.stdout


def _stuecke(pfade, groesse):
    if groesse < 1:
        raise ValueError("Stueckgroesse muss positiv sein")
    stueck, zeichen = [], 0
    for p in pfade:
        kosten = len(p.encode("utf-16-le")) // 2 + len(' :(literal)""')
        if kosten > KOMMANDO_ZEICHEN:
            raise ValueError("Einzelpfad sprengt Kommandozeilen-Budget")
        if stueck and (len(stueck) >= groesse or zeichen + kosten > KOMMANDO_ZEICHEN):
            yield stueck
            stueck, zeichen = [], 0
        stueck.append(p)
        zeichen += kosten
    if stueck:
        yield stueck


def _dateien(ziel):
    return sorted(p.relative_to(ziel).as_posix() for p in ziel.rglob("*")
                  if ".git" not in p.relative_to(ziel).parts and (p.is_file() or p.is_symlink()))


def _export_ignore(ziel, dateien):
    """Nur bestaetigte Fingerprints vorhandener Produktpfade, Kommentare gebunden."""
    ignore = ziel / ".gitleaksignore"
    if ".gitleaksignore" not in dateien:
        return
    ausgabe, kommentare = [], []
    for zeile in ignore.read_text(encoding="utf-8").splitlines(keepends=True):
        wert = zeile.strip()
        if not wert or wert.startswith("#"):
            kommentare.append(zeile)
            continue
        # Gitleaks: [commit:]datei:regel:zeile, optionaler 40-stelliger SHA.
        finger = wert.rsplit(":", 2)
        pfad = finger[0]
        if re.match(r"^[0-9a-fA-F]{40}:", pfad):
            pfad = pfad.split(":", 1)[1]
        if len(finger) != 3 or not finger[2].isdigit():
            raise ValueError("Ungueltiger .gitleaksignore-Fingerprint")
        if pfad in dateien:
            ausgabe.extend([*kommentare, zeile])
        kommentare = []
    ignore.write_text("".join(ausgabe), encoding="utf-8", newline="\n")


def _benutzerpfad_treffer(text):
    """Gemeinsame Erkennung samt Platzhalter-Ausnahmen fuer Export und Auszug."""
    for m in BENUTZERPFAD.finditer(text):
        n = m.group('name')
        if n in ('[^', '…') or n.startswith(('<', '{', '$', '%')) or n.casefold() in PLATZHALTER:
            continue
        yield m.group(0)


def _benutzerpfade(ziel, dateien):
    treffer, nicht_utf8, binaer = [], [], 0
    for name in dateien:
        roh = (ziel / name).read_bytes()
        # UTF-16/32-Text mit BOM ist ein Encoding-Befund, kein stummes Binaerbild.
        if roh.startswith((b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff")):
            nicht_utf8.append(name)
            continue
        if b"\x00" in roh:
            binaer += 1
            continue
        try:
            inhalt = roh.decode("utf-8")
        except UnicodeDecodeError:
            nicht_utf8.append(name)
            continue
        for zeile, text in enumerate(inhalt.splitlines(), 1):
            for pfad in _benutzerpfad_treffer(text):
                treffer.append({"datei": name, "zeile": zeile, "pfad": pfad})
    return treffer, nicht_utf8, binaer


def _ziel_pruefen(wurzel, ziel):
    if Path(ziel).is_symlink():
        raise ValueError("Ziel darf kein Symlink sein")
    wurzel, ziel = Path(wurzel).resolve(), Path(ziel).resolve()
    if (ziel == wurzel or ziel in wurzel.parents or
            (ziel.is_relative_to(wurzel) and not ziel.is_relative_to(wurzel / "_runtime"))):
        raise ValueError("Ziel darf nicht Quelle/Quell-Vorfahr oder im Quellbaum ausserhalb _runtime liegen")
    if ziel.exists() and (not ziel.is_dir() or any(ziel.iterdir())):
        raise ValueError("Ziel ist nicht leer")
    return wurzel, ziel


def export(wurzel, ziel, *, revision="HEAD", erwartet=None, scanner="gitleaks",
           bericht=None, stueckgroesse=STUECKGROESSE, uhr=time.monotonic, neutral=False):
    """Export bleibt bei Befund/Fehler liegen; keine Loeschung, kein Timeout."""
    zustand = {"archiv_begonnen": False}
    try:
        return _export(wurzel, ziel, revision=revision, erwartet=erwartet, scanner=scanner,
                       bericht=bericht, stueckgroesse=stueckgroesse, uhr=uhr,
                       neutral=neutral, zustand=zustand)
    except (OSError, ValueError, UnicodeError, tarfile.TarError):
        if neutral and zustand["archiv_begonnen"]:
            print("Ziel ist NICHT neutral, nicht weitergeben; Ordner bleibt liegen", file=sys.stderr)
        raise


def _export(wurzel, ziel, *, revision, erwartet, scanner, bericht, stueckgroesse,
            uhr, neutral, zustand):
    wurzel, ziel = _ziel_pruefen(wurzel, ziel)
    if neutral:
        suchen, ersetzungen = _namen_laden()
    scanner_pfad = shutil.which(str(scanner))
    if scanner_pfad is None:
        raise ValueError("Scanner fehlt: gitleaks erforderlich")
    scanner_pfad = str(Path(scanner_pfad).resolve())
    if neutral:
        bericht = (Path(bericht).resolve() if bericht else
                   wurzel / "_runtime/ks-bau-export/neutral.json")
        if bericht.is_relative_to(ziel) or not bericht.is_relative_to(wurzel / "_runtime"):
            raise ValueError("Neutraler Bericht muss unter Quell-_runtime liegen, nie im Ziel (auch nicht .git)")
    else:
        bericht = Path(bericht).resolve() if bericht else ziel / ".git/ks-bau-export/bericht.json"
        if ((bericht.is_relative_to(ziel) and not bericht.is_relative_to(ziel / ".git")) or
                not (bericht.is_relative_to(wurzel / "_runtime") or bericht.is_relative_to(ziel / ".git"))):
            raise ValueError("Bericht muss unter Quell-_runtime oder Ziel/.git liegen, nie im Ziel-Arbeitsbaum")
    if erwartet is not None and erwartet < 0:
        raise ValueError("Erwartete Dateizahl darf nicht negativ sein")
    if stueckgroesse < 1:
        raise ValueError("Stueckgroesse muss positiv sein")
    daten = {"revision": revision, "ziel": str(ziel), "dauer": {}, "scanner": {}, "befunde": []}

    def schritt(name, funktion):
        print(f"Schritt {name} gestartet", flush=True)
        start = uhr()
        wert = funktion()
        daten["dauer"][name] = round(uhr() - start, 3)
        print(f"Schritt {name} fertig ({daten['dauer'][name]} s)", flush=True)
        return wert

    def liste():
        # Revision fixieren: kein wechselndes HEAD zwischen Archiv-Stuecken.
        if not revision or revision.startswith("-"):
            raise ValueError("Ungueltige Revision")
        commit = _git(["rev-parse", "--verify", revision + "^{commit}"], wurzel).decode().strip()
        daten["quell_commit"] = commit
        regeln = json.loads((wurzel / sortierung.REGEL_DATEI).read_text(encoding="utf-8"))
        alle = sortierung.git_dateien(wurzel, commit)
        befunde = sortierung.pruefen(alle, regeln)
        if befunde:
            raise ValueError("Sortier-Pruefung nicht sauber: " + "; ".join(befunde))
        pfade = [p for p in alle if sortierung.seite(p, regeln) == "produkt"]
        if not pfade:
            raise ValueError("Produkt-Liste ist leer")
        for p in pfade:
            if "_archive" in p.split("/") or p.casefold() == ".claude/settings.local.json" or ".git" in p.split("/"):
                raise ValueError("Verbotener Export-Pfad")
        return pfade

    pfade = schritt("liste", liste)
    if neutral:
        tests = [p for p in pfade if p.startswith("tests/")]
        daten["neutral"] = True
        daten["ausgelassen"] = [
            {"pfad": "tests/", "dateien": len(tests), "grund": "Tests sind an die Quelldaten gebunden"},
            {"pfad": "scripts/ks_bau_export.py", "dateien": int("scripts/ks_bau_export.py" in pfade),
             "grund": "Export-Werkzeug bleibt an den Quellablauf gebunden"}]
        pfade = [p for p in pfade if not p.startswith("tests/") and p != "scripts/ks_bau_export.py"]
        print(f"ausgelassen: tests/ ({len(tests)} Dateien), scripts/ks_bau_export.py")
        for name in NEUTRAL_DATENDATEIEN:
            if name not in pfade:
                raise ValueError(f"Neutrale Daten-Datei fehlt in Produkt-Liste: {name}")
    daten["liste_dateizahl"] = len(pfade)
    if erwartet is not None:
        daten["erwartet"] = erwartet
    if neutral:
        # Erst nach Eingabe-/Listenpruefung, vor dem ersten Schreiben ins Ziel.
        for alt in (bericht, bericht.with_suffix(".dir.json"), bericht.with_suffix(".git.json")):
            if not alt.resolve().is_relative_to(wurzel / "_runtime"):
                raise ValueError("Alter Neutral-Bericht liegt ausserhalb Quell-_runtime")
        for alt in (bericht, bericht.with_suffix(".dir.json"), bericht.with_suffix(".git.json")):
            alt.unlink(missing_ok=True)
    ziel.mkdir(parents=True, exist_ok=True)

    def archiv():
        for nr, teil in enumerate(_stuecke(pfade, stueckgroesse), 1):
            print(f"Archiv-Stueck {nr}: {len(teil)} Pfade", flush=True)
            roh = _git(["archive", "--format=tar", daten["quell_commit"], "--",
                        *[f":(literal){p}" for p in teil]], wurzel)
            with tarfile.open(fileobj=io.BytesIO(roh), mode="r:") as tar:
                for member in tar:
                    if member.isdir():
                        continue
                    # Kein extractall: Archive duerfen weder ausbrechen noch via Links schreiben.
                    if member.name not in teil or not member.isfile():
                        raise ValueError("Unerwarteter Archiv-Eintrag (nur regulaere Listendateien erlaubt)")
                    out = ziel / member.name
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(member) as quelle, out.open("wb") as zieldatei:
                        shutil.copyfileobj(quelle, zieldatei)
                    out.chmod(member.mode)

    zustand["archiv_begonnen"] = True
    schritt("archiv", archiv)
    _export_ignore(ziel, pfade)
    if neutral:
        _neutrale_daten(ziel)
        daten["ersetzt"] = _neutral_ersetzen(ziel, _dateien(ziel), ersetzungen)
        print(f"ersetzt: {daten['ersetzt']['stellen']} Stellen in {daten['ersetzt']['dateien']} Dateien")
    vorhanden = _dateien(ziel)
    daten["dateizahl"] = len(vorhanden)
    if vorhanden != sorted(pfade):
        daten["befunde"].append("Export-Dateimenge weicht von Produkt-Liste ab")
        daten["fehlend"] = sorted(set(pfade) - set(vorhanden))
        daten["zusaetzlich"] = sorted(set(vorhanden) - set(pfade))
    if erwartet is not None and len(vorhanden) != erwartet:
        daten["befunde"].append("Dateizahl weicht von --erwartet ab")

    def anfang():
        _git(["init", "-b", "main"], ziel)
        for teil in _stuecke(vorhanden, stueckgroesse):
            _git(["--literal-pathspecs", "add", "-f", "--", *teil], ziel)
        # Git-Umgebungswerte haben Vorrang vor -c user.*; nur diesen Commit binden.
        commit_env = os.environ.copy()
        commit_env.update(GIT_AUTHOR_NAME="ks-bau-export",
                          GIT_AUTHOR_EMAIL="ks-bau-export@invalid",
                          GIT_COMMITTER_NAME="ks-bau-export",
                          GIT_COMMITTER_EMAIL="ks-bau-export@invalid")
        _git(["-c", "user.name=ks-bau-export", "-c", "user.email=ks-bau-export@invalid",
              "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + str(ziel / ".git/keine-hooks"),
              "commit", "--allow-empty", "-m", "Anfang"], ziel, env=commit_env)
        return int(_git(["rev-list", "--count", "HEAD"], ziel))

    daten["commit_zahl"] = schritt("anfangs_commit", anfang)
    if daten["commit_zahl"] != 1:
        daten["befunde"].append("Nicht genau ein Anfangs-Commit")
    scan_ordner = bericht.parent if neutral else ziel / ".git/ks-bau-export"
    scan_ordner.mkdir(parents=True, exist_ok=True)
    for modus in ("dir", "git"):
        def scan():
            rohbericht = bericht.with_suffix("." + modus + ".json") if neutral else scan_ordner / (modus + ".json")
            # Repo-relative Quelle: dir-Fingerprints muessen zur exportierten .gitleaksignore passen.
            p = _lauf([scanner_pfad, modus, ".", "--redact", "--no-banner",
                       "--report-format", "json", "--report-path", str(rohbericht)], ziel)
            if p.returncode not in (0, 1):
                raise ValueError(f"gitleaks {modus} Werkzeugfehler (Exit {p.returncode})")
            treffer = json.loads(rohbericht.read_text(encoding="utf-8"))
            if not isinstance(treffer, list) or any(not isinstance(t, dict) or
                    not all(k in t for k in ("RuleID", "File", "StartLine")) for t in treffer):
                raise ValueError("Ungueltiger Scanner-Bericht")
            if (p.returncode == 1) != bool(treffer):
                raise ValueError("Scanner-Exit und Trefferzahl widersprechen sich")
            return [{"regel": t["RuleID"], "datei": t["File"], "zeile": t["StartLine"]} for t in treffer]
        daten["scanner"][modus] = schritt("gitleaks_" + modus, scan)
    (daten["benutzerpfade"], daten["nicht_utf8_dateien"], daten["binaerdateien"]) = schritt(
        "benutzerpfade", lambda: _benutzerpfade(ziel, vorhanden))
    for name in daten["nicht_utf8_dateien"]:
        daten["befunde"].append(f"Nicht als UTF-8 durchsuchbar: {name}")
    if daten["binaerdateien"]:
        daten["befunde"].append(f"Nicht durchsuchbare Binaerdateien: {daten['binaerdateien']}")
    code = int(bool(daten["befunde"] or daten["benutzerpfade"] or any(daten["scanner"].values())))
    if neutral:
        daten["hans_begriffe"] = _neutrale_funde(ziel, vorhanden, suchen)
        if not code and daten["hans_begriffe"]:
            code = 3
    daten["exit"] = code
    bericht.parent.mkdir(parents=True, exist_ok=True)
    bericht.write_text(json.dumps(daten, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Dateien: {daten['dateizahl']}; Liste: {len(pfade)}; Commits: {daten['commit_zahl']}; Exit: {code}")
    for modus, treffer in daten["scanner"].items():
        print(f"gitleaks {modus}: {len(treffer)}")
        for t in treffer:
            print(f"  {t['regel']} {t['datei']}:{t['zeile']}")
    print(f"Benutzerpfade: {len(daten['benutzerpfade'])}; Bericht: {bericht}")
    for t in daten["benutzerpfade"]:
        print(f"  {t['datei']}:{t['zeile']} {t['pfad']}")
    for b in daten["befunde"]:
        print(f"Befund: {b}")
    if neutral:
        treffer = daten["hans_begriffe"]
        zeilen = len({(t['datei'], t['zeile']) for t in treffer})
        dateien = len({t['datei'] for t in treffer})
        print(f"Hans-Begriffe: {zeilen} Zeilen in {dateien} Dateien")
        for t in treffer:
            print(f"  {t['datei']}:{t['zeile']} {t['begriff']}")
    return code


NAMEN_DATEI = "export_namen.json"


# RV-5a E1 notwendigkeit: muss. Daten-Dateien nur ableiten und durchsuchen;
# Textersetzung gilt ausschliesslich fuer die uebrigen exportierten Dateien.
NEUTRAL_DATENDATEIEN = ("config/rechner_soll.json", "config/rechner.json",
                       "config/rechner_abweichungen.json", "scripts/raeum_orte.json")
# Escape-Grenze im Rohtext pruefen, bevor Rueckstriche vereinheitlicht werden.
BEGRIFF_ANFANG = r"(?:(?<![a-z0-9])|(?<=[\\`][abfnrtv0]))"
PFADNAME_ZEICHEN = r"[^\\/\s\"'`|<>:;,)\]}(]"
# Ein Doppelpunkt beendet keinen Pfadnamen: etwa Escape gefolgt von Laufwerk.
PFADNAME = PFADNAME_ZEICHEN + r"+(?=$|[\\/\s\"'`|<>;,)\]}(])"
# Doppelte Rueckstriche sind Pfadtrenner; einzelne duerfen kein Escape fressen.
PFAD_TRENNER = r'(?:/|\\\\|\\(?![\\"]|[nrt](?!' + PFADNAME + r')))+'
GIT_BASH_ANFANG = r"(?<![a-z0-9.<\\/*})\]_-])"


def _namen_laden():
    """Externe Liste streng lesen; Fehler nennen nur Pfad und Schema-Stelle."""
    pfad = Path(ablage_zustand.pfad(NAMEN_DATEI)).resolve()

    def ungueltig(stelle):
        return ValueError(f"Namensliste ungueltig: {pfad}: {stelle}")

    class DoppelterSchluessel(ValueError):
        pass

    def eindeutiges_objekt(paare):
        objekt = {}
        for key, wert in paare:
            if key in objekt:
                raise DoppelterSchluessel
            objekt[key] = wert
        return objekt

    try:
        with pfad.open(encoding="utf-8") as datei:
            daten = json.load(datei, object_pairs_hook=eindeutiges_objekt)
    except FileNotFoundError:
        raise ValueError(f"Namensliste fehlt: {pfad}") from None
    except DoppelterSchluessel:
        raise ungueltig("JSON-Objekt (doppelter Schluessel)") from None
    except (OSError, ValueError, UnicodeError):
        raise ungueltig("Datei") from None
    if not isinstance(daten, dict) or set(daten) != {"version", "suchen", "ersetzen"}:
        raise ungueltig("Wurzel")
    if type(daten["version"]) is not int or daten["version"] != 1:
        raise ungueltig("version")
    suchen = daten["suchen"]
    schluessel = ("immer", "git_bash_laufwerke", "ganzes_wort", "teilwort", "wortanfang")
    if not isinstance(suchen, dict) or set(suchen) != set(schluessel):
        raise ungueltig("suchen")
    for key in schluessel:
        werte = suchen[key]
        if (not isinstance(werte, list) or (key == "immer" and not werte) or
                any(not isinstance(w, str) or not w.strip() or w != w.strip() or
                    any(unicodedata.category(c) == "Cc" for c in w) for w in werte)):
            raise ungueltig("suchen." + key)
    if any(re.fullmatch(r"[a-z]", w) is None for w in suchen["git_bash_laufwerke"]):
        raise ungueltig("suchen.git_bash_laufwerke")
    for key in ("immer", "ganzes_wort", "teilwort", "wortanfang"):
        for nummer, begriff in enumerate(suchen[key], 1):
            probe = {k: [] for k in schluessel}
            probe[key] = [begriff]
            for neutral in ((False, True) if key == "immer" else (True,)):
                if list(_hans_begriffe(begriff, probe, neutral=neutral)) != [begriff]:
                    raise ungueltig(f"suchen.{key} Eintrag {nummer}")
    regeln = daten["ersetzen"]
    if not isinstance(regeln, list) or not regeln:
        raise ungueltig("ersetzen")
    marken = {"@ANFANG@": BEGRIFF_ANFANG, "@TRENNER@": PFAD_TRENNER,
              "@BASH@": GIT_BASH_ANFANG, "@NAME@": PFADNAME_ZEICHEN}
    ersetzungen = []
    for nummer, paar in enumerate(regeln, 1):
        stelle = f"ersetzen Zeile {nummer}"
        if (not isinstance(paar, list) or len(paar) != 2 or
                any(not isinstance(w, str) or not w.strip() or
                    any(unicodedata.category(c) == "Cc" for c in w) for w in paar)):
            raise ungueltig(stelle)
        muster, ersatz = paar
        if ersatz != ersatz.strip():
            raise ungueltig(stelle)
        for marke in marken:
            muster = muster.replace(marke, "")
        if "@" in muster:
            raise ungueltig(stelle)
        muster = paar[0]
        for marke, baustein in marken.items():
            muster = muster.replace(marke, baustein)
        try:
            regex = re.compile(muster, re.IGNORECASE)
        except (re.error, ValueError, OverflowError, RecursionError):
            raise ungueltig(stelle) from None
        if (regex.search("") is not None or
                (r"\g<striche>" in ersatz and "striche" not in regex.groupindex)):
            raise ungueltig(stelle)
        ersetzungen.append((regex, ersatz))
    return suchen, tuple(ersetzungen)


def _soll_grund(quelle):
    try:
        return {"_zweck": "Programm-Liste der Grundinstallation", "_schema": quelle["_schema"],
                "schichten": {"grund": quelle["schichten"]["grund"]}}
    except (KeyError, TypeError) as exc:
        raise ValueError("Soll-Datei ohne Schema oder schichten.grund") from exc


def _neutrale_daten(ziel):
    quellen = {name: json.loads((ziel / name).read_text(encoding="utf-8")) for name in NEUTRAL_DATENDATEIEN}
    soll = _soll_grund(quellen[NEUTRAL_DATENDATEIEN[0]])
    soll["schichten"]["verbund"] = {}
    soll["rechner"] = {"mein-rechner": {"rollen": ["worker"]}}
    try:
        daten = (soll, {
            "_zweck": "Rechner-Daten dieser Installation; mein-rechner ist ein Platzhalter",
            "rechner": {"mein-rechner": {"runner_praefix": "mein-rechner-", "runner_test": [],
                                         "runner_vortest": [], "runner_gate": []}}}, {
            "_zweck": "Begründete Abweichungen vom Soll dieser Installation",
            "_schema": quellen[NEUTRAL_DATENDATEIEN[2]]["_schema"],
            "rechner": {"mein-rechner": []}, "feste_stellen": []}, {
            "version": quellen[NEUTRAL_DATENDATEIEN[3]]["version"], "orte": []})
    except (KeyError, TypeError) as exc:
        raise ValueError("Neutrale Daten ohne Schema oder Raeum-Version") from exc
    for name, inhalt in zip(NEUTRAL_DATENDATEIEN, daten):
        (ziel / name).write_bytes((json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _neutral_ersetzen(ziel, dateien, ersetzungen):
    stellen, anzahl_dateien = 0, 0
    for name in dateien:
        if name in NEUTRAL_DATENDATEIEN:
            continue
        pfad = ziel / name
        roh = pfad.read_bytes()
        if b"\x00" in roh:
            continue
        try:
            text = roh.decode("utf-8")
        except UnicodeDecodeError:
            continue  # Der bestehende Benutzerpfad-Scan meldet die Suchluecke laut.
        anzahl = 0
        for muster, ersatz in ersetzungen:
            def ersetzen(match):
                if "striche" in match.groupdict():
                    striche = match.group("striche")
                    if not striche:
                        raise ValueError("Neutral-Ersetzung ohne Striche; Ziel ist NICHT neutral")
                    return ersatz.replace(r"\g<striche>", "/" * len(striche))
                return ersatz
            text, n = muster.subn(ersetzen, text)
            anzahl += n
        if anzahl:
            neu = text.encode("utf-8")
            pruefer = {".json": json.loads, ".py": ast.parse}.get(pfad.suffix.casefold())
            if pruefer is not None:
                try:
                    pruefer(roh)
                except (ValueError, SyntaxError, UnicodeError):
                    pass  # Bereits unlesbare Quelle ist kein neuer Syntax-Rueckschritt.
                else:
                    try:
                        pruefer(neu)
                    except (ValueError, SyntaxError, UnicodeError) as exc:
                        raise ValueError(f"Neutral-Ersetzung beschaedigt Syntax: {name}") from exc
            pfad.write_bytes(neu)
            stellen += anzahl
            anzahl_dateien += 1
    return {"stellen": stellen, "dateien": anzahl_dateien}


def _hans_begriffe(text, suchen, *, neutral=False):
    """Unabhaengig von der Ersetz-Tabelle, auch fuer auszug; keine Inhaltsausgabe."""
    norm = re.sub(r"[\\/]+", "/", text.casefold())
    for begriff in suchen["immer"]:
        suchtext = re.sub(r"[\\/]+", "/", begriff.casefold())
        muster = re.escape(suchtext)
        if re.match(r"^[a-z]:/", suchtext):
            muster = BEGRIFF_ANFANG + muster.replace("/", r"[\\/]+")
            gefunden = re.search(muster, text, re.IGNORECASE)
        elif neutral and re.match(r"^/[a-z]/", suchtext):
            muster = GIT_BASH_ANFANG + muster.replace("/", r"[\\/]+")
            gefunden = re.search(muster, text, re.IGNORECASE)
        else:
            gefunden = re.search(muster, norm)
        if gefunden:
            yield begriff
    if neutral:
        for laufwerk in suchen["git_bash_laufwerke"]:
            if re.search(GIT_BASH_ANFANG + r"/+" + re.escape(laufwerk) +
                         r"/+(?=" + PFADNAME_ZEICHEN + r")", text, re.IGNORECASE):
                yield "/" + laufwerk + "/"
        for name in suchen["ganzes_wort"]:
            if re.search(BEGRIFF_ANFANG + re.escape(name) + r"(?![a-z])", text, re.IGNORECASE):
                yield name
        for name in suchen["teilwort"]:
            if name.casefold() in norm:
                yield name
        for name in suchen["wortanfang"]:
            if re.search(BEGRIFF_ANFANG + re.escape(name), text, re.IGNORECASE):
                yield name


def _neutrale_funde(ziel, dateien, suchen):
    treffer = []
    for name in dateien:
        for begriff in _hans_begriffe(name, suchen, neutral=True):
            treffer.append({"datei": name, "zeile": 0, "begriff": begriff})
        roh = (ziel / name).read_bytes()
        if b"\x00" in roh:
            continue
        try:
            text = roh.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for nummer, zeile in enumerate(text.splitlines(), 1):
            for begriff in _hans_begriffe(zeile, suchen, neutral=True):
                treffer.append({"datei": name, "zeile": nummer, "begriff": begriff})
    return treffer


def auszug(wurzel, ziel):
    """Neutralen Arbeitsstand aus zwei Dateien zusammenstellen und durchsuchen."""
    wurzel, ziel = _ziel_pruefen(wurzel, ziel)
    suchen, _ = _namen_laden()
    befehl = (wurzel / "scripts/ks_einrichten.ps1").read_bytes()
    quelle = json.loads((wurzel / "config/rechner_soll.json").read_text(encoding="utf-8"))
    daten = _soll_grund(quelle)
    json_roh = (json.dumps(daten, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    inhalte = (("scripts/ks_einrichten.ps1", befehl), ("config/rechner_soll.json", json_roh))
    treffer = []
    for name, roh in inhalte:
        for nummer, zeile in enumerate(roh.decode("utf-8").splitlines(), 1):
            norm = re.sub(r"[\\\\/]+", "/", zeile.casefold())
            for pfad in _benutzerpfad_treffer(norm):
                treffer.append((name, nummer, pfad))
            for begriff in _hans_begriffe(zeile, suchen):
                treffer.append((name, nummer, begriff))
    if treffer:
        for datei, zeile, begriff in treffer:
            print(f"Befund: {datei}:{zeile} {begriff}")
        return 1

    geschrieben, ordner = [], []

    def anlegen(pfad):
        if pfad.is_dir():
            return
        if pfad.parent == pfad:
            raise OSError(f"Ziel-Laufwerk oder Wurzel fehlt: {pfad}")
        anlegen(pfad.parent)
        pfad.mkdir()
        ordner.append(pfad)

    try:
        for name, roh in inhalte:
            pfad = ziel / name
            anlegen(pfad.parent)
            datei = pfad.open("xb")
            geschrieben.append(pfad)
            with datei:
                datei.write(roh)
    except BaseException:
        # Jeder eigene Aufraeum-Schritt wird versucht; der Ursprungsfehler bleibt.
        for pfad in reversed(geschrieben):
            try:
                pfad.unlink()
            except OSError as exc:
                print(f"Aufraeum-Fehler: {pfad}: {exc}", file=sys.stderr)
        for pfad in reversed(ordner):
            try:
                pfad.rmdir()
            except OSError as exc:
                print(f"Aufraeum-Fehler: {pfad}: {exc}", file=sys.stderr)
        raise
    return 0


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main(argv=None):
    parser = _Parser(description=__doc__)
    sub = parser.add_subparsers(dest="befehl", required=True, parser_class=_Parser)
    cmd = sub.add_parser("export")
    cmd.add_argument("--ziel", required=True)
    cmd.add_argument("--revision", default="HEAD")
    cmd.add_argument("--erwartet", type=int)
    cmd.add_argument("--scanner", default="gitleaks")
    cmd.add_argument("--bericht")
    cmd.add_argument("--neutral", action="store_true")
    auszug_cmd = sub.add_parser("auszug")
    auszug_cmd.add_argument("--ziel", required=True)
    try:
        a = parser.parse_args(argv)
        wurzel = Path(_git(["rev-parse", "--show-toplevel"], Path.cwd()).decode("utf-8").strip())
        if a.befehl == "auszug":
            return auszug(wurzel, a.ziel)
        return export(wurzel, a.ziel, revision=a.revision, erwartet=a.erwartet,
                      scanner=a.scanner, bericht=a.bericht, neutral=a.neutral)
    except (OSError, ValueError, UnicodeError, tarfile.TarError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8", newline="\n")
    raise SystemExit(main())
