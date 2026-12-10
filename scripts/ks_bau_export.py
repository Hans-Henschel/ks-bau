#!/usr/bin/env python3
"""W-KSBAU-3.2: Probe-Export aus der Positiv-Liste, ohne Quell-Historie.

Betroffene Stellen und Abhaengigkeiten: ks_bau_sortierung (Leser), Git,
start_hilfe, gitleaks (Prozessgrenzen), neue Export-Tests und Skript-Katalog.
Schreiber nur Ziel/.git und optional Quell-_runtime; Hooks/Settings/Regeln: leer.
notwendigkeit: muss (Etappe 3.2); keine Bereinigung der Produkt-Treffer.
"""
from __future__ import annotations

import argparse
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

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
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
            for m in BENUTZERPFAD.finditer(text):
                n = m.group("name")
                if n.startswith(("<", "{")) or n.casefold() in PLATZHALTER or n.startswith(("$", "%")):
                    continue
                treffer.append({"datei": name, "zeile": zeile, "pfad": m.group(0)})
    return treffer, nicht_utf8, binaer


def export(wurzel, ziel, *, revision="HEAD", erwartet=None, scanner="gitleaks",
           bericht=None, stueckgroesse=STUECKGROESSE, uhr=time.monotonic):
    """Export bleibt bei Befund/Fehler liegen; keine Loeschung, kein Timeout."""
    if Path(ziel).is_symlink():
        raise ValueError("Ziel darf kein Symlink sein")
    wurzel, ziel = Path(wurzel).resolve(), Path(ziel).resolve()
    if (ziel == wurzel or ziel in wurzel.parents or
            (ziel.is_relative_to(wurzel) and not ziel.is_relative_to(wurzel / "_runtime"))):
        raise ValueError("Ziel darf nicht Quelle/Quell-Vorfahr oder im Quellbaum ausserhalb _runtime liegen")
    if ziel.exists() and (not ziel.is_dir() or any(ziel.iterdir())):
        raise ValueError("Ziel ist nicht leer")
    scanner_pfad = shutil.which(str(scanner))
    if scanner_pfad is None:
        raise ValueError("Scanner fehlt: gitleaks erforderlich")
    scanner_pfad = str(Path(scanner_pfad).resolve())
    bericht = Path(bericht).resolve() if bericht else ziel / ".git/ks-bau-export/bericht.json"
    if ((bericht.is_relative_to(ziel) and not bericht.is_relative_to(ziel / ".git")) or
            not (bericht.is_relative_to(wurzel / "_runtime") or bericht.is_relative_to(ziel / ".git"))):
        raise ValueError("Bericht muss unter Quell-_runtime oder Ziel/.git liegen, nie im Ziel-Arbeitsbaum")
    if erwartet is not None and erwartet < 0:
        raise ValueError("Erwartete Dateizahl darf nicht negativ sein")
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
    daten["liste_dateizahl"] = len(pfade)
    if erwartet is not None:
        daten["erwartet"] = erwartet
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

    schritt("archiv", archiv)
    _export_ignore(ziel, pfade)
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
    scan_ordner = ziel / ".git/ks-bau-export"
    scan_ordner.mkdir(parents=True, exist_ok=True)
    for modus in ("dir", "git"):
        def scan():
            rohbericht = scan_ordner / (modus + ".json")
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
    return code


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
    try:
        a = parser.parse_args(argv)
        wurzel = Path(_git(["rev-parse", "--show-toplevel"], Path.cwd()).decode("utf-8").strip())
        return export(wurzel, a.ziel, revision=a.revision, erwartet=a.erwartet,
                      scanner=a.scanner, bericht=a.bericht)
    except (OSError, ValueError, UnicodeError, tarfile.TarError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8", newline="\n")
    raise SystemExit(main())
